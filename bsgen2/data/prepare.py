"""Downloads maps, reads them, and stores what training needs: spectrogram, notes, swings, timing and ratings.

The zips are deleted once they are read. One finished song is one .npz plus one .json line, so it can stop and resume.

    python -m bsgen2.data.prepare --maps 1500
"""
import argparse
import io
import json
import os
import re
import time
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from .. import paths
from . import catalog

CDN = ("https://r2cdn.beatsaver.com/{}.zip", "https://cdn.beatsaver.com/{}.zip")
MIN_NOTES = 60
_labeler = None


def _download(h):
    err = None
    for k, url in enumerate(CDN * 2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url.format(h.lower()), headers=catalog.AGENT), timeout=90) as r:
                return r.read()
        except Exception as e:
            err = e
            time.sleep(1 + k)
    raise err


def _swings(notes, bombs, offset):
    global _labeler
    import torch
    from bsgen import hub, labeler
    if _labeler is None:
        torch.set_num_threads(1)
        from safetensors.torch import load_file
        ck = load_file(hub.labeler_model())
        with_bombs = ck["hand.weight"].shape[0] == 3
        layers = 1 + max(int(re.match(r"enc\.layers\.(\d+)", k).group(1)) for k in ck if k.startswith("enc.layers."))
        d = ck["hand.weight"].shape[1]
        _labeler = labeler.Labeler(d=d, layers=layers, heads=d // 64, bombs=with_bombs)
        _labeler.load_state_dict(ck)
        _labeler.eval()
    lab = labeler.label(_labeler, notes, "cpu", bombs=bombs)
    return labeler.to_swings(notes, lab, offset)


def read_song(row, out):
    """Everything about one map; returns its index row."""
    from bsgen import beatmap, labeler, rating, sample
    z = zipfile.ZipFile(io.BytesIO(_download(row["hash"])))
    info = beatmap.read_info(z)
    if abs(info.song_offset) > 1e-3:
        raise ValueError("song offset")
    y, sr = beatmap.read_audio(z, info)
    logmel, fps = sample.song_mel(y, sr)
    dur = len(y) / sr
    save, diffs = dict(logmel=logmel, fps=fps), []
    for meta in info.difficulties:
        if meta["characteristic"].lower() != "standard":
            continue
        name = meta["difficulty"]
        try:
            d = beatmap.read_difficulty(z, info, "Standard", name)
        except Exception:
            continue
        notes = d.notes
        notes = notes[(notes["line"] >= 0) & (notes["line"] < 4) & (notes["layer"] >= 0) & (notes["layer"] < 3)
                      & (notes["cut_dir"] >= 0) & (notes["cut_dir"] <= 8) & (notes["time"] < dur)]
        if len(notes) < MIN_NOTES:
            continue
        notes = notes[labeler.order(notes)]
        offset, _ = beatmap.grid_offset(notes["beat"])
        ticks = (notes["beat"] - offset) * 48
        on_grid = float(np.mean(np.abs(ticks - np.round(ticks)) < 0.1))
        if on_grid < 0.8:
            continue
        est = rating.estimate(notes, d.njs or 16.0, notes["time"])
        if est is None:
            continue
        owner, sw, sw_beat = _swings(notes, d.bombs, offset)
        n_beats = int(d.tempo.to_beats(np.array([dur]))[0])
        bt = d.tempo.to_seconds(np.arange(0, n_beats + 16, dtype=float))
        for k, v in dict(notes=notes, bombs=d.bombs, walls=d.walls, arcs=d.arcs, chains=d.chains, owner=owner, swings=sw,
                         swing_beat=sw_beat, beat_times=bt).items():
            save[f"{name}.{k}"] = v
        secs = notes["time"]
        diffs.append(dict(name=name, offset=offset, n_beats=n_beats, notes=len(notes), stars=round(est[0], 3),
                          tech=round(est[1], 3), pass_rating=round(est[2], 3), njs=d.njs, version=d.version,
                          nps=round(len(notes) / max(float(np.ptp(secs)), 1), 3),
                          hps=round(len(np.unique(np.round(secs, 3))) / max(float(np.ptp(secs)), 1), 3),
                          on_grid=round(on_grid, 3), bombs=len(d.bombs), walls=len(d.walls), arcs=d.n_arcs, chains=d.n_chains))
    if not diffs:
        raise ValueError("no usable difficulty")
    tmp = out / f"{row['id']}.{os.getpid()}.tmp.npz"
    np.savez(tmp, **save)
    tmp.replace(out / f"{row['id']}.npz")
    return dict(row, seconds=round(dur, 2), diffs=diffs)


def _work(args):
    row, out = args
    try:
        return row["id"], read_song(row, out), None
    except Exception as e:
        return row["id"], None, f"{type(e).__name__}: {e}"


def index(folder=paths.DATA):
    p = Path(folder) / "index.jsonl"
    return [json.loads(x) for x in open(p, encoding="utf-8")] if p.exists() else []


def prepare(maps, folder=paths.DATA, workers=None, test=200, log=print):
    folder = Path(folder)
    songs = folder / "songs"
    songs.mkdir(parents=True, exist_ok=True)
    held = catalog.test_rows(test)
    keys = {catalog.song_key(r["song"], r["author"]) for r in held}
    rows = held + catalog.train_rows(folder, maps, keys)
    done = {r["id"] for r in index(folder)}
    bad_path = folder / "skipped.jsonl"
    done |= {json.loads(x)["id"] for x in open(bad_path)} if bad_path.exists() else set()
    todo = [r for r in rows if r["id"] not in done]
    log(f"{len(rows)} maps picked ({len(held)} held out), {len(todo)} to read")
    workers = workers or max(1, min(os.cpu_count() or 4, 8))
    t0, n, bad = time.time(), 0, 0
    with ProcessPoolExecutor(workers) as ex, open(folder / "index.jsonl", "a", encoding="utf-8") as f, open(bad_path, "a") as g:
        for fut in as_completed([ex.submit(_work, (r, songs)) for r in todo]):
            i, got, err = fut.result()
            n += 1
            if got:
                f.write(json.dumps(got, ensure_ascii=False) + "\n")
                f.flush()
            else:
                bad += 1
                g.write(json.dumps(dict(id=i, why=err)) + "\n")
                g.flush()
            if n % 25 == 0 or n == len(todo):
                log(f"{n}/{len(todo)} read, {bad} skipped, {n / (time.time() - t0) * 60:.0f} a minute")
    return index(folder)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--maps", type=int, default=1500)
    ap.add_argument("--test", type=int, default=200)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--workers", type=int)
    a = ap.parse_args()
    prepare(a.maps, a.data, a.workers, a.test)


if __name__ == "__main__":
    main()

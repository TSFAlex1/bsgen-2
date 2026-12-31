"""Downloads maps, reads them, and stores what training needs: spectrogram, notes, swings, timing and ratings.

The zips are deleted once they are read. One finished song is one .npz plus one .json line, so it can stop and resume.

    python -m bsgen2.data.prepare --maps 1500
"""
import argparse
import io
import json
import multiprocessing
import os
import re
import time
import urllib.request
import zipfile
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

import numpy as np

from .. import live, pace, paths
from . import catalog

CDN = ("https://r2cdn.beatsaver.com/{}.zip", "https://cdn.beatsaver.com/{}.zip")
MIN_NOTES = 60
RULES = 1  # goes up when the same filters would pick other maps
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
    import torch
    if _labeler is None:
        torch.set_num_threads(1)
    return swings_for(notes, bombs, offset)


def swings_for(notes, bombs, offset):
    """Which notes are one swing, and which way each swing goes."""
    global _labeler
    from bsgen import hub, labeler
    if _labeler is None:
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


class OutOfRange(ValueError):
    def __init__(self, stars):
        super().__init__("no difficulty with the stars asked for")
        self.stars = stars


def read_song(row, out, stars=None):
    """Everything about one map; returns its index row."""
    from bsgen import beatmap, labeler, rating, sample
    from .. import playtest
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
        diffs.append(dict(name=name, plays=playtest.of_notes(notes, d.bombs), offset=offset, n_beats=n_beats, notes=len(notes), stars=round(est[0], 3),
                          tech=round(est[1], 3), pass_rating=round(est[2], 3), njs=d.njs, version=d.version,
                          nps=round(len(notes) / max(float(np.ptp(secs)), 1), 3),
                          hps=round(len(np.unique(np.round(secs, 3))) / max(float(np.ptp(secs)), 1), 3),
                          on_grid=round(on_grid, 3), bombs=len(d.bombs), walls=len(d.walls), arcs=d.n_arcs, chains=d.n_chains))
    if not diffs:
        raise ValueError("no usable difficulty")
    if stars and not any(stars[0] <= d["stars"] <= stars[1] for d in diffs):
        raise OutOfRange([d["stars"] for d in diffs])
    tmp = out / f"{row['id']}.{os.getpid()}.tmp.npz"
    np.savez(tmp, **save)
    tmp.replace(out / f"{row['id']}.npz")
    return dict(row, seconds=round(dur, 2), diffs=diffs)


def _work(args):
    row, out, stars = args
    try:
        return row["id"], read_song(row, out, stars), None
    except OutOfRange as e:
        return row["id"], None, e.stars
    except Exception as e:
        return row["id"], None, f"{type(e).__name__}: {e}"


def index(folder=paths.DATA):
    p = Path(folder) / "index.jsonl"
    return [json.loads(x) for x in open(p, encoding="utf-8")] if p.exists() else []


def _plays(todo):
    from .. import playtest
    file, names = todo
    try:
        with np.load(file) as z:
            return {n: playtest.of_notes(z[f"{n}.notes"], z[f"{n}.bombs"]) for n in names}
    except Exception:
        return {}


def plays(folder, rows, log=print, look=True):
    """{"id/difficulty": how it plays}, worked out here for maps read before this was stored with them."""
    path = Path(folder) / "plays.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    todo = {}
    for r in rows if look else ():
        names = [d["name"] for d in r["diffs"] if "plays" not in d and f"{r['id']}/{d['name']}" not in old]
        if names and (file := Path(folder) / "songs" / f"{r['id']}.npz").exists():
            todo[r["id"]] = (str(file), names)
    if todo:
        log(f"looking at how {len(todo)} downloaded maps play")
        jobs = list(todo.items())
        with ProcessPoolExecutor(max(1, min(os.cpu_count() or 4, 8)), mp_context=multiprocessing.get_context("spawn")) as ex:
            for (i, (_, names)), got in zip(jobs, ex.map(_plays, [t for _, t in jobs], chunksize=8)):
                old.update({f"{i}/{n}": got.get(n, {}) for n in names})
        tmp = path.with_suffix(".part")
        tmp.write_text(json.dumps(old), encoding="utf-8")
        tmp.replace(path)
    return old | {f"{r['id']}/{d['name']}": d["plays"] for r in rows for d in r["diffs"] if "plays" in d}


def wanted(folder=paths.DATA):
    """The filters last asked for."""
    p = Path(folder) / "filters.json"
    return catalog.check(json.loads(p.read_text(encoding="utf-8")) if p.exists() else {})


def want(folder, filters):
    p = Path(folder) / "filters.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(catalog.check(filters)), encoding="utf-8")


def choose(rows, folder, f, played, fit=None):
    """Of the maps here, {id: difficulties} to learn from. Downloaded maps that no longer pass the filters stay on disk, unused."""
    from .. import playtest
    if not (Path(folder) / "maps.parquet").exists():
        return {r["id"]: [d["name"] for d in r["diffs"]] for r in rows}
    fit = set(catalog.pick(folder, f).id) if fit is None else fit
    top = next(x for x in catalog.FILTERS if x["key"] == "stars")
    lo, hi = f["stars"]
    out = {}
    for r in rows:
        if r["id"] not in fit or [lo, hi] != [top["min"], top["max"]] and not any(lo <= d["stars"] <= hi for d in r["diffs"]):
            continue
        names = [d["name"] for d in r["diffs"] if (not f["levels"] or d["name"] in f["levels"])
                 and not (f["clean"] and playtest.awful(played.get(f"{r['id']}/{d['name']}", {})))]
        if names:
            out[r["id"]] = names
    return out


def chosen(folder=paths.DATA, log=print):
    """What the trainers learn from, by the filters last asked for. Kept in a file, since most steps ask for the same."""
    folder = Path(folder)
    f, path = wanted(folder), folder / "chosen.json"
    listed = folder / "index.jsonl"
    key = [f, listed.stat().st_size if listed.exists() else 0, (folder / "maps.parquet").exists(), RULES]
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old["key"] == key:
            return old["maps"]
    rows = [r for r in index(folder) if r["split"] == "train"]
    got = choose(rows, folder, f, plays(folder, rows, log) if f["clean"] else {})
    tmp = path.with_suffix(f".{os.getpid()}")
    tmp.write_text(json.dumps(dict(key=key, maps=got)), encoding="utf-8")
    tmp.replace(path)
    n = sum(len(r["diffs"]) for r in rows)
    log(f"learning from {len(got)} of the {len(rows)} maps here, {sum(map(len, got.values()))} of {n} difficulties; the filters leave out the rest")
    return got


def skipped(path, stars):
    """Maps not worth downloading again. One without a fitting difficulty is, once the stars asked for change."""
    if not Path(path).exists():
        return set()
    fits = lambda x: stars is None or any(stars[0] <= s <= stars[1] for s in x["stars"])
    with open(path, encoding="utf-8") as f:
        return {x["id"] for x in map(json.loads, f) if "stars" not in x or not fits(x)}


def prepare(maps, folder=paths.DATA, workers=None, test=200, log=print, filters=None):
    f_ = catalog.check(filters or {})
    top = next(x for x in catalog.FILTERS if x["key"] == "stars")
    stars = None if f_["stars"] == [top["min"], top["max"]] else f_["stars"]
    folder = Path(folder)
    songs = folder / "songs"
    songs.mkdir(parents=True, exist_ok=True)
    want(folder, f_)
    held = catalog.test_rows(test)
    keys = {catalog.song_key(r["song"], r["author"]) for r in held}
    pool = catalog.train_rows(folder, None, keys, f_)
    here = {r["id"]: r for r in index(folder)}
    fits = lambda r: stars is None or any(stars[0] <= d["stars"] <= stars[1] for d in r["diffs"])
    bad_path = folder / "skipped.jsonl"
    done = set(here) | skipped(bad_path, stars)
    tests = [r for r in held if r["id"] not in done]
    kept = sum(r["id"] in here and fits(here[r["id"]]) for r in pool)
    log(f"{len(pool)} maps pass the filters, {min(kept, maps)} of the {maps} asked for are here already; {len(tests)} test maps to get")

    def candidates():
        todo = [r for r in pool if r["id"] not in done]
        for i in range(0, len(todo), 50):
            yield from catalog.near_stars(todo[i:i + 50], stars) if stars else todo[i:i + 50]
    more = candidates()
    if tests or kept < maps:
        from bsgen import hub
        hub.labeler_model()  # once here, not by every worker at the same time
    workers = workers or max(1, min(os.cpu_count() or 4, 8))
    t0, n, bad, running, turn = time.time(), 0, 0, {}, True
    # `have` counts the test maps as well, since they take as long
    have, count = 0, pace.Count("maps", len(tests) + min(maps, len(pool)) - min(kept, maps))
    with ProcessPoolExecutor(workers) as ex, open(folder / "index.jsonl", "a", encoding="utf-8") as f, open(bad_path, "a", encoding="utf-8") as g:
        while True:
            while len(running) < workers * 2 and not live.over():
                # by turns, so that there is something of both when it is ended early
                r = None
                if kept + sum(x == "train" for x in running.values()) < maps and (turn or not tests):
                    r = next(more, None)
                if r is None and tests:
                    r = tests.pop()
                turn = not turn
                if r is None:
                    break
                running[ex.submit(_work, (r, songs, stars if r["split"] == "train" else None))] = r["split"]
            if not running:
                break
            for fut in wait(running, return_when=FIRST_COMPLETED).done:
                split = running.pop(fut)
                i, got, err = fut.result()
                n += 1
                have += got is not None
                count.at(have)
                if got:
                    kept += split == "train"
                    f.write(json.dumps(got, ensure_ascii=False) + "\n")
                    f.flush()
                else:
                    bad += 1
                    g.write(json.dumps(dict(id=i, why=err) if isinstance(err, str) else dict(id=i, why="stars", stars=err)) + "\n")
                    g.flush()
                if n % 10 == 0:
                    log(f"{kept} of {maps} maps, {bad} skipped, {n / (time.time() - t0) * 60:.0f} a minute")
    count.done(have)
    log(f"done: {kept} maps to train on" + ("" if kept >= maps else ". Ended early, as you asked" if live.over() else f", which is every one that passes the filters. Loosen them to get {maps}."))
    chosen(folder, log)
    return index(folder)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--maps", type=int, default=1500)
    ap.add_argument("--test", type=int, default=200)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--workers", type=int)
    ap.add_argument("--filters", type=json.loads, default={}, metavar="JSON", help="which maps to take, for example "
                    '\'{"styles": ["tech"], "stars": [7, 12], "ranked": "beatleader"}\'. Keys: ' + ", ".join(x["key"] for x in catalog.FILTERS))
    a = ap.parse_args()
    prepare(a.maps, a.data, a.workers, a.test, filters=a.filters)


if __name__ == "__main__":
    main()

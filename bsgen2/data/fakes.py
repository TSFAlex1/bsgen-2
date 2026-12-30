"""Has the map model map stretches of human-mapped songs, on the human hit times, for the critic to learn from.

    python -m bsgen2.data.fakes --songs 300
"""
import argparse
import os
import time
import zlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from .. import live, pace, paths
from . import sets

WINDOWS, DRAWS = 3, 4
_m = {}


def human_events(z, r):
    from bsgen import tokens
    g = lambda k: z[f"{r['name']}.{k}"]
    ev = tokens.events(g("notes"), g("owner"), g("swings"), g("swing_beat"), r["offset"], g("bombs"), g("walls"), g("arcs"))
    return tokens.add_chains(ev, g("chains"), r["offset"])[0]


def write(r, out, windows=WINDOWS, draws=DRAWS, map_ckpt=None, threads=1, dev=None):
    import torch
    from bsgen import hub, pattern, sample, songstars
    from bsgen.tokens import CONTEXT, TICKS, WINDOW
    if "map" not in _m:
        torch.set_num_threads(threads)
        dev = dev or ("cuda" if torch.cuda.is_available() else "cpu")
        _m.update(map=sample.load_model(map_ckpt or hub.map_model(), dev), plan=pattern.load_plan(hub.pattern_plan()), dev=dev)
    with np.load(r["file"]) as z:
        lm, fps, bt = z["logmel"], float(z["fps"]), z[f"{r['name']}.beat_times"]
        ev = human_events(z, r)
        ticks = sets.hit_ticks(z[f"{r['name']}.notes"], r["offset"])
    seed = zlib.crc32(f"{r['id']}{r['name']}".encode())
    rng = np.random.default_rng(seed)
    pat = pattern.make_plan(_m["plan"], ticks, bt, r["offset"], r["stars"], lm, fps, songstars.features(lm, fps), rng=rng)
    # a stretch from anywhere in the song: move the grid so that beat `lo` becomes beat 0
    span = CONTEXT + 2 + WINDOW * windows
    lo = int(rng.integers(0, max(r["n_beats"] - span, 8)) // 8 * 8)  # whole pattern sections, so bars stay bars
    st, off = r["stars"], r["offset"] + lo
    seen = []

    def judge(prev, got, t0, new0, end):
        seen.append((new0, end, prev[prev["tick"] >= t0 - 4 * TICKS].copy(), [g.copy() for g in got]))
        return rng.random(len(got))
    temp, top_p = sample.map_sampling(st)
    first, lv = pat
    shift = lambda: (first - lo // pattern.SECTION, lv) if lv is not None else (0, None)
    sample.generate(_m["map"], lm, fps, bt, off, min(span, r["n_beats"] - lo), st, 1.5, temp, top_p, dev=_m["dev"], candidates=draws,
                    times=ticks - lo * TICKS, pattern=shift(), copy_notes=4.0, repeat=4.0, dry=1.0, xtc=0.3, controls=dict(njs=r["njs"] or None),
                    gen=torch.Generator().manual_seed(seed), rng=rng, floor=sample.xtc_floor(st), top=sample.top_bias(st), fast=st, judge=judge)
    save = dict(human=ev, lo=lo, draws=draws, bounds=np.array([(a, b) for a, b, *_ in seen]))
    for i, (_, _, prev, got) in enumerate(seen):
        save[f"prev{i}"] = prev
        for j, g in enumerate(got):
            save[f"w{i}_{j}"] = g
    np.savez_compressed(out, **save)
    return out.name


def _work(a):
    r, out, kw = a
    try:
        return write(r, out, **kw), None
    except Exception as e:
        return None, f"{r['id']} {r['name']}: {type(e).__name__}: {e}"


def choose(rows, songs, seed=0):
    """One difficulty per song, the star levels evenly met."""
    rng = np.random.default_rng(seed)
    by = {}
    for r in rows:
        by.setdefault(r["id"], []).append(r)
    ids = sorted(by)
    out = []
    for i in rng.permutation(len(ids))[:songs]:
        c = by[ids[i]]
        w = np.array([1.0 if r["stars"] >= 4 else 0.4 for r in c])
        out.append(c[rng.choice(len(c), p=w / w.sum())])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--songs", type=int, default=300)
    ap.add_argument("--split", default="train")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--map", help="map model checkpoint")
    ap.add_argument("--minutes", type=float, default=1e9)
    a = ap.parse_args()
    import torch
    workers = a.workers or (1 if torch.cuda.is_available() else max((os.cpu_count() or 2), 1))
    out = Path(a.data) / "fakes" / a.split
    out.mkdir(parents=True, exist_ok=True)
    todo = [(r, out / f"{r['id']}_{r['name']}.npz", dict(map_ckpt=a.map)) for r in choose(sets.diffs(a.data, a.split), a.songs)]
    todo = [t for t in todo if not t[1].exists()]
    t0, n, count = time.time(), 0, pace.Count("fakes", len(todo))
    ex = ProcessPoolExecutor(workers)
    for f in as_completed([ex.submit(_work, t) for t in todo]):
        got, err = f.result()
        n += 1
        count.at(n)
        if err:
            print(err, flush=True)
        if n % 10 == 0:
            print(f"{n}/{len(todo)} songs, {n / (time.time() - t0) * 60:.1f} a minute", flush=True)
        if live.over() or time.time() - t0 > a.minutes * 60:
            print("Ended early, as you asked" if live.over() else "time's up")
            ex.shutdown(wait=False, cancel_futures=True)
            break
    count.done(n)


if __name__ == "__main__":
    main()

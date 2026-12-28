"""Has the map model continue human maps from many places, so that training can put its phrase next to the human's.

Both continue the same notes on the same hits, 32 beats each: what differs is only what a person did and what the model did.
"""
import zlib
from pathlib import Path

import numpy as np

from . import sets
from .fakes import _m, human_events

DRAWS = 2


def places(ev, n_beats, rng, n):
    """Beats where a window can start with music and notes on both sides."""
    from bsgen.tokens import CONTEXT, NOTE, TICKS, WINDOW
    t = ev["tick"][ev["kind"] == NOTE] / TICKS
    lo, hi = int(t.min()) - CONTEXT + 4, min(int(t.max()), n_beats) - CONTEXT - WINDOW
    if hi <= lo:
        return []
    grid = np.arange(lo, hi + 1)
    grid = grid[rng.permutation(len(grid))]
    out = []
    for b in grid:
        if len(out) < n and all(abs(b - o) >= WINDOW // 2 for o in out) and np.sum((t >= b + CONTEXT) & (t < b + CONTEXT + WINDOW)) >= 16:
            out.append(int(b))
    return out


def write(r, out, windows=4, draws=DRAWS, map_ckpt=None, threads=1, dev=None, seed=0):
    import torch

    from bsgen import hub, pattern, sample
    from bsgen.tokens import CONTEXT, TICKS, WINDOW

    from .. import playtest
    ckpt = str(map_ckpt or hub.map_model())
    if _m.get("ckpt") != ckpt:
        torch.set_num_threads(threads)
        dev = dev or ("cuda" if torch.cuda.is_available() else "cpu")
        _m.update(map=sample.load_model(ckpt, dev), dev=dev, ckpt=ckpt)
    with np.load(r["file"]) as z:
        lm, fps, bt = z["logmel"], float(z["fps"]), z[f"{r['name']}.beat_times"]
        ev = human_events(z, r)
    seed = zlib.crc32(f"{r['id']}{r['name']}{seed}".encode())
    rng = np.random.default_rng(seed)
    st = r["stars"]
    temp, top_p = sample.map_sampling(st)
    hits, levels = sets.hit_ticks_of(ev), pattern.levels(ev)
    save, n = {}, 0
    for b in places(ev, r["n_beats"], rng, windows):
        seen = []

        def judge(prev, got, t0, new0, end):
            seen.append([g.copy() for g in got])
            return np.zeros(len(got))
        sample.generate(_m["map"], lm, fps, bt, r["offset"], b + CONTEXT + WINDOW + 2, st, 1.5, temp, top_p, dev=_m["dev"], candidates=draws,
                        times=hits, pattern=levels, copy_notes=4.0, repeat=4.0, dry=1.0, xtc=0.3, controls=dict(njs=r["njs"] or None),
                        gen=torch.Generator().manual_seed(seed + b), rng=rng, floor=sample.xtc_floor(st), top=sample.top_bias(st), fast=st,
                        judge=judge, begin=(ev, b))
        if not seen:
            continue
        near = ev[(ev["tick"] >= (b + CONTEXT - 8) * TICKS) & (ev["tick"] < (b + CONTEXT) * TICKS)]
        look = playtest.Picker(bt, r["offset"], r["njs"] or 18.0, st)
        save[f"b{n}"], save[f"bad{n}"] = b, np.array([look.bad(near, g) for g in seen[0]])
        for j, g in enumerate(seen[0]):
            save[f"w{n}_{j}"] = g
        n += 1
    tmp = Path(out).with_suffix(".tmp.npz")
    np.savez_compressed(tmp, n=n, **save)
    tmp.replace(out)
    return n


def _work(a):
    r, out, kw = a
    try:
        return write(r, out, **kw), None
    except Exception as e:
        return 0, f"{r['id']} {r['name']}: {type(e).__name__}: {e}"

"""Measures the human maps, star band by star band, for the app's "against human maps" view.

    python -m bsgen2.data.norms
"""
import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .. import analysis, paths
from . import sets


def one(r):
    from bsgen import rhythm
    try:
        with np.load(r["file"]) as z:
            notes, bombs, walls = (z[f"{r['name']}.{k}"] for k in ("notes", "bombs", "walls"))
            acc = rhythm.accents(z["logmel"], float(z["fps"]))
            bpm = 60 / float(np.median(np.diff(z[f"{r['name']}.beat_times"])))
        m, _, _ = analysis.measure(notes, bombs, walls, r["njs"] or 16.0, bpm, r["name"], acc)
        return r["stars"], m
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--limit", type=int, default=4000)
    a = ap.parse_args()
    rows = sets.diffs(a.data, "train")
    rows = [rows[i] for i in np.random.default_rng(0).permutation(len(rows))[:a.limit]]
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        got = [x for x in ex.map(one, rows, chunksize=16) if x]
    stars = np.array([s for s, _ in got])
    bands = analysis.STAR_BANDS
    out = dict(bands=bands.tolist(), maps=len(got), metrics={})
    for k in analysis.LABELS:
        v = np.array([m.get(k, np.nan) for _, m in got])
        out["metrics"][k] = [[round(float(q), 4) for q in np.nanpercentile(v[(stars >= a_) & (stars < b_)], (10, 50, 90))]
                             if np.sum((stars >= a_) & (stars < b_)) >= 20 else None for a_, b_ in zip(bands[:-1], bands[1:])]
    analysis.NORMS.write_text(json.dumps(out))
    print(f"{len(got)} difficulties measured, per band: {np.histogram(stars, bands)[0].tolist()}")


if __name__ == "__main__":
    main()

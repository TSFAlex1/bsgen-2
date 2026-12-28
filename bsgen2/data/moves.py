"""Counts which hand moves people map, so that playtest.py can tell an odd one.

    python -m bsgen2.data.moves

A move is where and how a hand cuts next, given where and how it cut last and how long ago. Left hands are mirrored onto the right.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from .. import paths, playtest
from . import sets


def count(r):
    from bsgen.data import beat_to_sec
    with np.load(r["file"]) as z:
        n = z[f"{r['name']}.notes"]
        t = beat_to_sec(n["beat"], z[f"{r['name']}.beat_times"])
    notes = np.zeros(len(n), playtest.NOTES)
    for k in ("line", "layer", "color", "cut_dir"):
        notes[k] = n[k]
    notes["time"] = t
    return playtest.moves(np.sort(notes, order=["time", "color"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--out", default=str(playtest.TABLE))
    a = ap.parse_args()
    rows = sets.diffs(a.data, "train")
    one, pair = np.zeros(playtest.ONE, np.int64), np.zeros(playtest.PAIR, np.int64)
    with ProcessPoolExecutor() as ex:
        for m, p in ex.map(count, rows, chunksize=16):
            np.add.at(one, tuple(m[:, :5].astype(int).T), 1)
            np.add.at(pair, tuple(p[:, :4].astype(int).T), 1)
    np.savez_compressed(Path(a.out), one=one.astype(np.int32), pair=pair.astype(np.int32))
    print(f"{one.sum()} moves and {pair.sum()} pairs from {len(rows)} difficulties")


if __name__ == "__main__":
    main()

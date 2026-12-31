"""Counts how cuts follow each other in One Saber maps by people, for bsgen2/modes.py. Only counts are kept, nothing of any map.

    python scripts/one_saber_table.py FOLDER_WITH_MAP_ZIPS
"""
import glob
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bsgen import beatmap
from bsgen2 import modes

turns, moves, used = np.zeros((9, 12, 9)), np.zeros((12, 9, 12)), 0
for p in sorted(glob.glob(sys.argv[1] + "/*.zip")):
    try:
        with beatmap.open_map(p) as z:
            info = beatmap.read_info(z)
            for m in info.difficulties:
                if m["characteristic"] != "OneSaber":
                    continue
                n = beatmap.read_difficulty(z, info, "OneSaber", m["difficulty"]).notes
                if len(n) < 80 or np.mean(n["color"] == 1) < 0.99 or n["cut_dir"].max() > 8:
                    continue
                n = n[np.r_[True, np.diff(n["time"]) > 0.09]]
                used += 1
                cell, d, g = n["line"].clip(0, 3) + 4 * n["layer"].clip(0, 2), n["cut_dir"], np.diff(n["time"])
                for i in np.flatnonzero(g < 1):
                    a, b = int(d[i]), int(d[i + 1])
                    if a in modes.FORE and b in modes.BACK or a in modes.BACK and b in modes.FORE:
                        turns[a, cell[i], b] += 1
                        moves[cell[i], b, cell[i + 1]] += 1
    except Exception as e:
        print(Path(p).name, e)
print(used, "difficulties,", int(turns.sum()), "pairs of cuts")
np.savez_compressed(Path(modes.__file__).with_name("onesaber.npz"), turns=turns.astype(np.int32), moves=moves.astype(np.int32))

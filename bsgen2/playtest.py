"""Finds what makes a map feel bad to play: hands that have to reset, wrists turned the wrong way, tangles and moves people don't map.

No neural network is asked. Most of it is geometry; odd moves are the ones that hardly occur in the human maps counted by data/moves.py.
Rates are per 100 swings, so short and long stretches compare.
"""
import functools
from pathlib import Path

import numpy as np

from bsgen import checks
from bsgen.data import beat_to_sec
from bsgen.tokens import BOMB, NOTE, TICKS

from . import meaning

TABLE = Path(__file__).with_name("moves.npz")
NOTES = [("time", "f8"), ("line", "i4"), ("layer", "i4"), ("color", "i4"), ("cut_dir", "i4")]
FORE = {0: (1, 3, 6, 7), 1: (1, 2, 6, 7)}
FLIP = np.array([0, 1, 3, 2, 5, 4, 7, 6, 8])
GAPS = (0.16, 0.24, 0.36, 0.6)  # seconds between two swings of a hand
ONE, PAIR = (len(GAPS) + 1, 12, 9, 12, 9), (12, 9, 12, 9)
ODD_MOVE, ODD_PAIR = -7.5, -10.5  # log chance under the human counts
# what one of each costs next to the others
COST = dict(reset=3.0, quick_reset=4.0, shown_reset=0.5, ignored=4.0, odd=1.0, odd_pair=1.0, wrist=1.5, hidden=1.0, crash=4.0)
# a difficulty over any of these is no example to learn from: about one and a half times what 99 in 100 ranked difficulties stay under
# (counted without looking at bombs, so a reset that bombs show only makes a map pass more easily)
AWFUL = dict(reset=15.0, quick_reset=16.0, odd=5.5, odd_pair=3.5, wrist=22.0, hidden=4.5, crash=0.3)


def moves(notes, sw=None):
    """([gap, cell, cut, next cell, next cut, time], [left cell, cut, right cell, cut, time]) of a sorted map."""
    sw = sw or checks.swings(notes)
    cell, cut = notes["layer"] * 4 + notes["line"], np.clip(notes["cut_dir"], 0, 8)
    one = []
    first = {}
    for h in (0, 1):
        for k, s in enumerate(sw[h]):
            i = s[0]
            first.setdefault(round(float(notes["time"][i]), 2), {})[h] = i
            if not k:
                continue
            j = sw[h][k - 1][-1]
            dt = notes["time"][i] - notes["time"][j]
            if dt > 3:
                continue
            a, b, c, d = cell[j], cut[j], cell[i], cut[i]
            if h == 0:
                a, b, c, d = a // 4 * 4 + 3 - a % 4, FLIP[b], c // 4 * 4 + 3 - c % 4, FLIP[d]
            one.append((np.searchsorted(GAPS, dt), a, b, c, d, notes["time"][i]))
    two = [(cell[p[0]], cut[p[0]], cell[p[1]], cut[p[1]], t) for t, p in first.items() if len(p) == 2]
    return np.array(one, float).reshape(-1, 6), np.array(two, float).reshape(-1, 5)


@functools.lru_cache(1)
def table():
    """Log chances of every move and pair, each leaning on a coarser count where people left few examples."""
    with np.load(TABLE) as z:
        one, pair = z["one"].astype(float), z["pair"].astype(float)
    one = np.maximum(one, 0)
    flat = one.sum((3, 4), keepdims=True)
    # coarser: the same step and cuts from any place
    step = np.zeros((len(GAPS) + 1, 9, 7, 5, 9))
    c = np.arange(12)
    dx, dy = c[None] % 4 - c[:, None] % 4 + 3, c[None] // 4 - c[:, None] // 4 + 2
    for a in range(12):
        for b in range(12):
            step[:, :, dx[a, b], dy[a, b], :] += one[:, a, :, b, :]
    # each step can start from several places; only the cells that exist count
    back = np.zeros_like(one)
    for a in range(12):
        for b in range(12):
            back[:, a, :, b, :] = step[:, :, dx[a, b], dy[a, b], :] + 0.02
    back /= back.sum((3, 4), keepdims=True)
    single = pair.sum((2, 3)), pair.sum((0, 1))
    pback = (single[0] + 1)[:, :, None, None] * (single[1] + 1)[None, None]
    return np.log((one + 20 * back) / (flat + 20)), np.log((pair + 300 * pback / pback.sum()) / (pair.sum() + 300))


def find(notes, bombs, njs=18.0, difficulty="ExpertPlus"):
    """([(time, hand or None, kind)], swings) for one difficulty. `notes` and `bombs` need times in seconds."""
    notes = np.sort(notes, order=["time", "color"])
    if len(notes) < 2:
        return [], 0
    sw = checks.swings(notes)
    out = []
    for h in (0, 1):
        face, prev, lanes = None, None, set()
        for s in sw[h]:
            t = float(notes["time"][s[0]])
            d = next((int(notes["cut_dir"][k]) for k in s if notes["cut_dir"][k] != 8), 8)
            now = (None if face is None else not face) if d == 8 else d in FORE[h]
            if d != 8 and face is not None and now is not None:
                shown = 0
                if len(bombs):
                    near = bombs[(bombs["time"] > prev + 1e-3) & (bombs["time"] < t - 1e-3)]
                    if len(near):
                        shown = meaning.cue(near["layer"].astype(int) * 4 + near["line"], h, face, {int(notes["line"][k]) for k in s} | lanes)
                if now == face:
                    out.append((t, h, "shown_reset" if shown else "quick_reset" if t - prev < 0.6 else "reset"))
                elif shown == 2:
                    out.append((t, h, "ignored"))
            face, prev, lanes = now, t, {int(notes["line"][k]) for k in s}
    twisted = []
    checks.wrist(notes, bombs, sw, twisted)
    out += [(t, None, "wrist") for t in twisted]
    if TABLE.exists():
        one, two = moves(notes, sw)
        lo, lp = table()
        out += [(t, None, "odd") for t in one[lo[tuple(one[:, :5].astype(int).T)] < ODD_MOVE, 5]]
        out += [(t, None, "odd_pair") for t in two[lp[tuple(two[:, :4].astype(int).T)] < ODD_PAIR, 4]]
    start = float(notes["time"][0])
    out += [(start, None, "hidden")] * int(sum(checks.vision(notes, bombs, difficulty, checks.half_jump(njs or 16.0, 120.0))[:2]))
    out += [(start, None, "crash")] * int(checks.handclap(notes) + sum(checks.hitbox_path(notes, bombs)))
    return sorted(out, key=lambda r: r[0]), sum(map(len, sw.values()))


def rates(notes, bombs, njs=18.0, difficulty="ExpertPlus"):
    got, n = find(notes, bombs, njs, difficulty)
    return {k: 100 * sum(g[2] == k for g in got) / max(n, 1) for k in COST}


def cost(r):
    return sum(COST[k] * v for k, v in r.items())


def of_events(ev, beat_times, offset):
    """(notes, bombs) with times, out of the map model's events."""
    n, b = ev[ev["kind"] == NOTE], ev[ev["kind"] == BOMB]
    notes, bombs = np.zeros(len(n), NOTES), np.zeros(len(b), NOTES[:3])
    for a, e in ((notes, n), (bombs, b)):
        a["time"], a["line"], a["layer"] = beat_to_sec(e["tick"] / TICKS + offset, beat_times), e["cell"] % 4, e["cell"] // 4
    notes["color"], notes["cut_dir"] = n["hand"], n["dir"]
    return notes, bombs


class Picker:
    """Chooses between drafts of the next 32 beats: fewest resets, twists and odd moves, as long as the map keeps looking like people's.

    Stands where the critic can also stand (see critic.Judge), and like it is called by the sampler with the map so far.
    """

    def __init__(self, beat_times, offset, njs, stars, strength=1.0):
        from . import critic
        self.bt, self.offset, self.njs, self.strength = beat_times, offset, njs, strength
        self.limits, self.outside = critic.human_range(stars), critic.outside
        self.log = []

    def bad(self, near, new):
        """What a draft costs per swing, judged together with the seconds before it."""
        notes, bombs = of_events(np.concatenate([near, new]), self.bt, self.offset)
        if len(notes) < 2:
            return 0.0
        fresh = float(beat_to_sec(np.array([new["tick"].min() / TICKS + self.offset]), self.bt)[0]) if len(new) else 0.0
        got, n = find(notes, bombs, self.njs)
        flaws = sum(COST[k] for t, _, k in got if t >= fresh - 1e-6 or k in ("hidden", "crash"))
        n = max(n * len(new) / max(len(near) + len(new), 1), 8)
        soft = 0.0
        if TABLE.exists():
            one, two = moves(np.sort(notes, order=["time", "color"]))
            lo, lp = table()
            one, two = one[one[:, 5] >= fresh - 1e-6], two[two[:, 4] >= fresh - 1e-6]
            soft = np.maximum(-5.5 - lo[tuple(one[:, :5].astype(int).T)], 0).mean() if len(one) else 0.0
            soft += np.maximum(-8.5 - lp[tuple(two[:, :4].astype(int).T)], 0).mean() if len(two) else 0.0
        return 20 * flaws / n + 4 * soft

    def __call__(self, prev, windows, t0, new0, end):
        near = prev[(prev["tick"] >= new0 - 8 * TICKS) & (prev["tick"] < new0)]
        so_far = prev[prev["tick"] < new0]
        counts = np.array([np.sum(w["kind"] == NOTE) for w in windows], float)
        off = np.abs(np.log((counts + 1) / (np.median(counts) + 1)))
        bad = np.array([self.bad(near, w) for w in windows])
        stray = np.array([self.outside(np.concatenate([so_far, w]), self.bt, self.offset, self.limits) for w in windows])
        s = -self.strength * bad - 2.0 * np.maximum(off - 0.2, 0) - stray
        self.log.append(dict(beat=new0 / TICKS, best=float(s.max()), mean=float(s.mean()), n=len(s)))
        return s


def of_notes(notes, bombs):
    """The rates of a human map as data/prepare.py stores it."""
    x, o = np.zeros(len(notes), NOTES), np.zeros(len(bombs), NOTES[:3])
    for k in ("time", "line", "layer", "color", "cut_dir"):
        x[k] = notes[k]
    for k in ("time", "line", "layer"):
        o[k] = bombs[k]
    return {k: round(float(v), 2) for k, v in rates(x, o).items()}


def awful(found):
    """Which of these rates are far beyond what ranked maps have."""
    return [k for k, most in AWFUL.items() if found.get(k, 0) > most]

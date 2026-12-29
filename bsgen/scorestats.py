"""What a replay did, and the pp it would earn if a person had set it.

The statistics are the ones BeatLeader shows, worked out as its ReplayDecoder does (https://github.com/BeatLeader/ReplayDecoder), and the
pp follow its website (https://github.com/BeatLeader/beatleader-website). ScoreSaber's curve is the one the site and its tools use.
"""
import functools

import numpy as np

from . import bsor

# scoring type: most for the centre, least and most before the cut, least and most after it, or a fixed number
TYPES = {0: (15, 0, 70, 0, 30, 0), 1: (0,) * 6, 2: (0,) * 6, 3: (15, 0, 70, 0, 30, 0), 4: (15, 0, 70, 30, 30, 0), 5: (15, 70, 70, 0, 30, 0),
         6: (15, 0, 70, 0, 0, 0), 7: (0, 0, 0, 0, 0, 20), 8: (15, 70, 70, 30, 30, 0), 9: (15, 70, 70, 30, 30, 0), 10: (0, 0, 0, 0, 0, 20),
         11: (15, 0, 70, 30, 30, 0), 12: (15, 70, 70, 30, 30, 0)}
LINKS = (7, 10)
_TABLE = np.array([TYPES[k] for k in range(13)])

BL_CURVE = ((0, 0), (.6, .256), (.65, .296), (.7, .345), (.75, .404), (.8, .473), (.825, .522), (.85, .581), (.875, .65), (.9, .729), (.91, .768),
            (.92, .813), (.93, .867), (.94, .931), (.95, 1), (.955, 1.039), (.96, 1.094), (.965, 1.167), (.97, 1.256), (.9725, 1.315), (.975, 1.392),
            (.9775, 1.49), (.98, 1.618), (.9825, 1.786), (.985, 2.007), (.9875, 2.303), (.99, 2.7), (.9925, 3.241), (.995, 4.01), (.9975, 5.158),
            (.999, 6.241), (1, 7.424))
SS_CURVE = ((0, 0), (.6, .18223233667439062), (.65, .5866010012767576), (.7, .6125565959114954), (.75, .6451808210101443), (.8, .6872268862950283),
            (.825, .7150465663454271), (.85, .7462290664143185), (.875, .7816934560296046), (.9, .825756123560842), (.91, .8488375988124467),
            (.92, .8728710341448851), (.93, .9039994071865736), (.94, .9417362980580238), (.95, 1), (.955, 1.0388633331418984), (.96, 1.0871883573850478),
            (.965, 1.1552120359501035), (.97, 1.2485807759957321), (.9725, 1.3090333065057616), (.975, 1.3807102743105126), (.9775, 1.4664726399289512),
            (.98, 1.5702410055532239), (.9825, 1.697536248647543), (.985, 1.8563887693647105), (.9875, 2.058947159052738), (.99, 2.324506282149922),
            (.99125, 2.4902905794106913), (.9925, 2.685667856592722), (.99375, 2.9190155639254955), (.995, 3.2022017597337955),
            (.99625, 3.5526145337555373), (.9975, 3.996793606763322), (.99825, 4.325027383589547), (.999, 4.715470646416203),
            (.9995, 5.019543595874787), (1, 5.367394282890631))
SS_STAR = 42.117208413

def _ramp(x, points):
    return float(np.interp(x, *zip(*points)))


def _ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# BeatLeader's current formula, from its website (src/utils/beatleader/rebalanced-pp.js, GPL-3.0). The names of what a map brings:
# acc, pass, tech and stars as rated, predicted (the accuracy its model expects), sliders (their share), notes and span (seconds of notes).
NEW_CURVE = ((0, 0), (.6, .297), (.65, .343), (.7, .4), (.75, .469), (.8, .549), (.825, .584), (.85, .627), (.875, .675), (.9, .727), (.91, .76),
             (.92, .804), (.93, .861), (.94, .926), *BL_CURVE[14:-1], (1, 7.2))
_PLAIN = (1.0, 1.0, 4.86, .6, 2.88, 2.46)
_SHAPES = {.955: (1.0, -5.3, 4.86, .6, 2.88, 2.46), .96: (.99, -3.0, 4.3, .66, 4.8, 1.85), .965: (.988, -2.4, 4.5, .64, 4.5, 1.95),
           .97: (.986, -2.2, 4.7, .62, 4.2, 2.05), .975: (.983, 0, 4.86, .6, 3.8, 2.15), .98: (.983, 0, 4.86, .6, 3.35, 2.3),
           .985: (.985, -.6, 4.86, .6, 2.88, 2.46), .99: (.99, 0, 4.86, .6, 2.88, 2.46), .995: (.99, 0, 4.86, .6, 2.88, 2.46)}


@functools.lru_cache
def _smooth():
    from scipy.interpolate import CubicHermiteSpline
    x, y = (np.array(v, float) for v in zip(*NEW_CURVE))
    h, d = np.diff(x), np.diff(y) / np.diff(x)
    w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    slope = np.r_[d[0], (w1 + w2) / (w1 / d[:-1] + w2 / d[1:]), d[-1]]
    return CubicHermiteSpline(x, y, slope)


def _shaped(shape, x):
    """The family of curves BeatLeader bends to each map: a gentle part up to 95%, a steep one, and a straight or bending end after a."""
    a, c, k, w, k2, p2 = shape
    rise = 0.744 / 0.35 * (1 - w + w * k * np.exp(k) / (np.exp(k) - 1))
    if x <= 0.6:
        return 0.256 / 0.6 * x
    if x <= 0.95:
        u = (x - 0.6) / 0.35
        return 0.256 + 0.744 * ((1 - w) * u + w * (np.exp(k * u) - 1) / (np.exp(k) - 1))

    def steep(v):
        return 1 + rise * (v - 0.95) + (6.424 - 0.05 * rise) * (np.exp(k2 * ((v - 0.95) / 0.05) ** p2) - 1) / (np.exp(k2) - 1)
    if x <= a:
        return steep(x)
    u = (a - 0.95) / 0.05
    slope = rise + (6.424 - 0.05 * rise) * np.exp(k2 * u ** p2) / (np.exp(k2) - 1) * k2 * p2 / 0.05 * u ** (p2 - 1)
    first = slope * (1 - c)
    return steep(a) + first * (x - a) + ((slope - first) * (1 - a) * (1 - np.exp(-(x - a) / (1 - a))) if a < 1 - 1e-9 else 0)


def _fewer(value, start, least, at):
    """Short maps and maps with few notes are worth a little less."""
    if not 0 < value < start:
        return 1.0
    return min(max(1 - (1 - at) * np.log(start / value) / np.log(start / least), at), 1.0)


@functools.lru_cache(64)
def map_curve(predicted=0, sliders=0, notes=0, span=0):
    """The accuracy curve of one map: (accuracies, values)."""
    less = _fewer(notes, 115, 20, 0.8031) * _fewer(span, 75, 12, 0.9)
    bent = 0.6 < predicted < 0.9995
    x0, y0 = (np.array(v, float) for v in zip(*NEW_CURVE))
    if not bent:
        return x0, y0 * less
    shape = tuple(float(np.interp(predicted, list(_SHAPES), [v[i] for v in _SHAPES.values()])) for i in range(6))
    a = min(max(shape[0], 0.951), 1.0)
    shape, smooth, tilt = (a, *shape[1:]), _smooth(), 0.2 * sliders
    x = np.unique(np.round(np.r_[x0, 0.6 + np.arange(71) * 0.005, 0.95 + np.arange(101) * 0.0005, a], 6))
    x = x[x <= 1]

    def factor(v):
        plain = _shaped(_PLAIN, v)
        return float(smooth(v)) / plain if plain > 0 else 0.0
    end, step = factor(a), 1e-5
    lean = (end - factor(a - step)) / step
    out = []
    for v in x:
        f = end + lean * (v - a) if a < 0.9995 and v > a else factor(v)
        base = float(smooth(v))
        y = min(base, _shaped(shape, v) * f) if f > 0 else base
        out.append(y * np.exp(tilt * min(max(v - predicted, -0.015), 0.015) * 100))
    return x, np.array(out) * less


def _new_parts(acc, m, curve, stars=None):
    knee = lambda v, at, slope: v if v <= at else at + (v - at) * slope
    through = max(12.3 * np.exp(0.85966 * knee(max(m["pass"], 0), 13, 0.5) ** (1 / 2.62)) - 30, 0)
    if m["predicted"] > 0:
        through *= min(max(np.exp(6 * (acc - (2 * m["predicted"] - 1))), 0.8), 3)
    power = 0.9 if stars is None else _ramp(stars, ((3.478, 1.08), (5.3718, 1), (7.1529, 1), (9.6894, 0.9)))
    value, usual = float(np.interp(acc, *curve)), float(np.interp(0.96, *curve))
    if value > 0 and usual > 0:
        value = usual * (value / usual) ** power
    return np.array([through, value * 34.519 * max(m["acc"], 0), 5.7887 * knee(max(m["tech"], 0), 6.2754, 0.7)])


def _boost(stars):
    return 1 + 0.007593 * max(8.8584 - max(stars, 0), 0) ** 1.98


def new_stars(m, curve=None):
    """BeatLeader's stars from the three ratings: the pp at 96%, with easy maps lifted a little."""
    from scipy.optimize import brentq
    curve = curve or map_curve(m["predicted"], m["sliders"], m["notes"], m["span"])
    raw = float(_new_parts(0.96, m, curve).sum()) / 52
    return brentq(lambda s: raw * _boost(s) - s, 0, 8.8584) if 0 < raw < 8.8584 else raw


def beatleader(acc, m):
    """The pp BeatLeader gives for this accuracy (0 to 1): {total, pass, acc, tech}."""
    if not 0 < acc <= 1:
        return dict.fromkeys(("total", "pass", "acc", "tech"), 0.0)
    if m.get("span") is None:  # not rated anew yet, so the formula from before
        r = max(15.2 * np.exp(max(m["pass"], 0) ** (1 / 2.62)) - 30, 0)
        p = np.array([r, _ramp(acc, BL_CURVE) * m["acc"] * 34, np.exp(1.9 * acc) * 1.08 * m["tech"]])
        total = 650 * (p.sum() / 650) ** 1.3
    else:
        curve = map_curve(m["predicted"], m["sliders"], m["notes"], m["span"])
        stars = new_stars(m, curve)
        p = _new_parts(acc, m, curve, stars)
        near = m["predicted"] - 0.03
        if m["predicted"] > 0 and acc > near and 4.2508 < stars < 10.5:
            bump = min(_ease((stars - 4.2508) / 2.1254), _ease((10.5 - stars) / 2.5))
            p[1] *= 1 + 0.05 * bump * _ease((acc - near) / 0.03)
        total = 1.0128 * p.sum() * _boost(stars)
    share = total / p.sum() if p.sum() else 0
    return dict(zip(("total", "pass", "acc", "tech"), [float(total), *(float(v) for v in p * share)]))


def scoresaber(acc, stars):
    return float(np.interp(acc, *zip(*SS_CURVE)) * stars * SS_STAR) if acc > 0 else 0.0


def _half_even(x):
    return np.rint(x).astype(int)


def cuts(notes):
    """(before, after, centre) points of every cut."""
    t = _TABLE[np.clip(notes["scoring_type"], 0, 12)]
    before = np.clip(_half_even(t[:, 2] * np.nan_to_num(notes["before_rating"].astype(float))), t[:, 1], t[:, 2])
    after = np.clip(_half_even(t[:, 4] * np.nan_to_num(notes["after_rating"].astype(float))), t[:, 3], t[:, 4])
    centre = _half_even(t[:, 0] * (1 - np.clip(np.nan_to_num(notes["cut_dist"].astype(float), nan=0.3) / 0.3, 0, 1)))
    return before, after, np.where(t[:, 5] > 0, t[:, 5], centre)


class _Multiplier:
    def __init__(self):
        self.now, self.got = 1, 0

    def up(self):
        if self.now < 8:
            self.got += 1
            if self.got >= self.now * 2:
                self.now, self.got = self.now * 2, 0

    def down(self):
        self.now, self.got = max(self.now // 2, 1), 0


def _mean(x):
    return float(np.mean(x)) if len(x) else None


def _hand(n, pts, before, after, centre, hand):
    good = n["event_type"] == bsor.EVENT_GOOD
    t = _TABLE[np.clip(n["scoring_type"], 0, 12)]
    mine, by = n["color"] == hand, n["saber_type"] == hand
    a = good & mine & (pts > 0)
    whole = a & (t[:, 0] > 0)  # links have no centre to hit
    b, c = a & (t[:, 1] < t[:, 2]) & (n["before_rating"] < 5), a & (t[:, 3] < t[:, 4]) & (n["after_rating"] < 5)
    miss = n["event_type"] == bsor.EVENT_MISS
    dev = n["time_dev"][good & mine].astype(float)
    dev = dev[np.isfinite(dev)]
    return dict(notes=int((mine & (n["event_type"] != bsor.EVENT_BOMB)).sum()), good=int((good & mine).sum()), missed=int((miss & mine).sum()),
                bad=int(((n["event_type"] == bsor.EVENT_BAD) & by).sum()), bombs=int(((n["event_type"] == bsor.EVENT_BOMB) & mine).sum()),
                score=_mean(pts[whole] + np.where(t[whole, 2] == 0, 70, 0) + np.where(t[whole, 4] == 0, 30, 0)),
                before=_mean(before[b]), after=_mean(after[c]), centre=_mean(centre[whole]), pre_swing=_mean(n["before_rating"][b].astype(float)),
                post_swing=_mean(n["after_rating"][c].astype(float)), time_dependence=_mean(np.abs(n["cut_normal"][whole, 2].astype(float))),
                timing=_mean(dev), timing_spread=float(dev.std()) if len(dev) else None, off_beat=_mean(np.abs(dev)),
                speed=_mean(n["saber_speed"][good & by & np.isfinite(n["saber_speed"])].astype(float)), off_centre=_mean(n["cut_dist"][whole].astype(float)))


def statistics(rep):
    """Everything BeatLeader's score page says about a replay, and a little more."""
    n = rep.notes
    before, after, centre = cuts(n)
    good, block = n["event_type"] == bsor.EVENT_GOOD, n["event_type"] != bsor.EVENT_BOMB
    pts = np.where(good, before + after + centre, -1)
    most = _TABLE[np.clip(n["scoring_type"], 0, 12)]
    whole = good & (most[:, 0] > 0)
    link = np.isin(n["scoring_type"], LINKS)

    of115 = pts + np.where(most[:, 2] == 0, 70, 0) + np.where(most[:, 4] == 0, 30, 0)  # what can't be earned, as at a chain's head, is given

    # notes and walls in the order they happened
    w = rep.walls
    rows = [(float(t), 0, i) for i, t in enumerate(n["event_time"])] + [(float(max(x["time"], x["spawn_time"])), 1, i) for i, x in enumerate(w)]
    rows.sort(key=lambda r: r[0])
    mine, best = _Multiplier(), _Multiplier()
    score = top = perfect = combo = longest = streak = streaks = 0
    energy, fc, lowest, line, slips = 0.5, 1.0, 0.5, [], []
    for t, wall, i in rows:
        ok = not wall and pts[i] > 0
        if not wall and block[i]:
            best.up()
            worth = int(most[i, 0] + most[i, 2] + most[i, 4] + most[i, 5])
            top += best.now * worth
        if ok:
            mine.up()
            combo += 1
            score += mine.now * int(pts[i])
            perfect += best.now * int(pts[i])
            energy = min(energy + (0.002 if link[i] else 0.01), 1.0)
        else:
            mine.down()
            combo = 0
            if wall:
                kind, energy = "wall", min(energy, float(w[i]["energy"]))
            else:
                kind = {bsor.EVENT_BAD: "bad", bsor.EVENT_MISS: "missed", bsor.EVENT_BOMB: "bomb"}.get(int(n["event_type"][i]), "missed")
                if block[i]:
                    perfect += round(best.now * worth * fc)
                energy -= (0.025 if link[i] else 0.1) if kind == "bad" else 0.03 if link[i] else 0.15
            slips.append(dict(time=round(t, 2), kind=kind, hand=None if wall else int(n["color"][i]) if n["color"][i] in (0, 1) else None))
        lowest, longest = min(lowest, energy), max(longest, combo)
        if not wall and not link[i]:
            if pts[i] == 115:
                streak += 1
                streaks = max(streaks, streak)
            elif block[i]:
                streak = 0
        fc = perfect / top if top else 1.0
        if not wall and block[i]:
            line.append((t, score / top, np.nan if ok and link[i] else of115[i] if ok else 0, combo))
    acc = score / top if top else 0.0
    layer, col = np.clip(n["layer"], 0, 2), np.clip(n["line"], 0, 3)
    grid = [[_mean(of115[whole & (layer == y) & (col == x)]) for x in range(4)] for y in (2, 1, 0)]
    count = [[int((whole & (layer == y) & (col == x)).sum()) for x in range(4)] for y in (2, 1, 0)]
    full = whole & (most.sum(1) - most[:, 1] - most[:, 3] == 115)
    ways = [[_mean(pts[full & (n["color"] == h) & (n["cut_dir"] == d)]) for d in range(9)] for h in (0, 1)]
    f = rep.frames
    head, hands = f["pose"][:, 0, :3].astype(float), f["pose"][:, 1:, :3].astype(float)
    dt = np.diff(f["time"].astype(float))
    seconds = float(f["time"][-1]) if len(f) else 0.0
    path = np.linalg.norm(np.diff(hands, axis=0), axis=-1)
    moving = path / np.maximum(dt, 1e-3)[:, None]
    last = float(n["event_time"][-1]) if len(n) else 0.0
    return dict(score=score, most=top, acc=acc, fc_acc=fc, rank=grade(acc), notes=int(block.sum()), good=int(good.sum()),
                missed=int((n["event_type"] == bsor.EVENT_MISS).sum()), bad=int((n["event_type"] == bsor.EVENT_BAD).sum()),
                bombs=int((n["event_type"] == bsor.EVENT_BOMB).sum()), walls=len(w), max_combo=longest, full_combo=not slips, perfect_streak=streaks,
                perfect=int((full & (pts == 115)).sum()), average=_mean(pts[full]), failed=lowest <= 0, lowest_energy=max(lowest, 0.0),
                seconds=seconds, pauses=int(((rep.pauses[:, 1] >= 0) & (rep.pauses[:, 1] <= last)).sum()) if len(rep.pauses) else 0,
                hands=[_hand(n, pts, before, after, centre, h) for h in (0, 1)], grid=grid, grid_count=count, ways=ways,
                spread=np.histogram(pts[full], np.arange(69.5, 116))[0].tolist() if full.any() else [], below=int((pts[full] < 70).sum()),
                timing=np.histogram(1000 * n["time_dev"][good & np.isfinite(n["time_dev"])], np.arange(-82.5, 83, 5))[0].tolist(),
                line=_thin(line), slips=slips[:200],
                body=dict(height=float(rep.heights[:, 0].mean()) if len(rep.heights) else float(rep.info["height"]), head=[_mean(head[:, k]) for k in range(3)],
                          sway=float(head[:, 0].std()) if len(head) else None, distance=[float(path[:, k].sum()) for k in (0, 1)],
                          fastest=[float(np.quantile(moving[:, k], 0.999)) if len(moving) else None for k in (0, 1)],
                          lean=float(np.abs(head[:, 0]).max()) if len(head) else None, lowest=float(head[:, 1].min()) if len(head) else None))


def _thin(line, most=240):
    """The accuracy through the song, once a stretch: time, accuracy so far, average cut of the stretch, combo."""
    if not line:
        return []
    x = np.array(line, float)
    at = np.linspace(x[0, 0], x[-1, 0] + 1e-3, min(most, len(x)) + 1)
    j = np.searchsorted(x[:, 0], at)
    out = []
    for a, b in zip(j, j[1:]):
        if b > a:
            cut = x[a:b, 2][np.isfinite(x[a:b, 2])]  # links have no 115 to reach
            out.append([round(x[b - 1, 0], 2), round(x[b - 1, 1], 5), round(float(cut.mean()), 1) if len(cut) else None, int(x[b - 1, 3])])
    return out


def grade(acc):
    return next((g for least, g in ((0.9, "SS"), (0.8, "S"), (0.65, "A"), (0.5, "B"), (0.35, "C"), (0.2, "D")) if acc >= least), "E")

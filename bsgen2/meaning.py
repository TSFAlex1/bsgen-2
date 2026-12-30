"""What patterns mean: which bombs tell the player to reset, and which patterns BeatLeader and ScoreSaber don't allow.

One definition for everything: training teaches it (`Teacher`), the generator keeps to it while it writes (`Strict`) and afterwards (`settle`),
and the tests and the map page count by it (`faults`).

Counted on 5,700 places where people put bombs between two cuts of a hand: with bombs where the saber rests (the bottom row after a
down swing) in both of that hand's lanes, the hand resets 94 times in 100. With bombs only in another row it is less than 1 in 100. Without
bombs people still reset now and then, about once in 170 swings. Those surprises are what players complain about, and ScoreSaber (G.1.A) and
BeatLeader (R5.C) ask for time or bombs that show a reset. So here a reset needs its bombs, unless the hand has had a long break.
"""
import numpy as np

from bsgen import checks
from bsgen.tokens import BOMB, NOTE, SWING, TICKS, VOCAB, reset_tick

LANES = {0: (0, 1), 1: (2, 3)}
FORE = {0: (1, 3, 6, 7), 1: (1, 2, 6, 7)}
BREAK = 2.0  # seconds after which starting from the same side again surprises nobody
HIDDEN = 0.3  # seconds a note at eye height hides what comes behind it
NAMES = dict(surprise="Resets without bombs", ignored="Bombs that ask for a reset nobody makes", crossing="Handclaps and swings through the other hand's note",
             behind="Notes right behind the other hand's", split="One swing with cuts that don't fit together", hidden="Notes hidden at eye height", bombed="Bombs in the way of a swing")
REFS = dict(surprise="SS G.1.A, BL R5.C", ignored="", crossing="SS R.2.B and G.1.C, BL R3.B and R3.D", behind="SS R.2.B, BL R3.G", split="SS R.2.B, BL R4.B",
            hidden="SS G.1.D, BL R5.A", bombed="SS R.2.D, BL R7")


def cue(cells, h, down, lanes=()):
    """2: these bombs show the hand a reset (both its lanes, in the row its saber rests in). 1: they are in the saber's own lane. 0: they say nothing."""
    row = 0 if down else 2
    cols = {int(c) % 4 for c in cells if int(c) // 4 == row}
    return 2 if cols >= set(LANES[h]) else 1 if cols & set(lanes) else 0


# finished maps, with times in seconds

def _hands(notes, sw):
    """[(hand, down, first note, last note, lanes)] per hand; a dot goes on the way the hand was going."""
    for h in (0, 1):
        face, out = None, []
        for s in sw[h]:
            d = next((int(notes["cut_dir"][i]) for i in s if notes["cut_dir"][i] != 8), 8)
            face = d in FORE[h] if d != 8 else None if face is None else not face
            out.append((face, d == 8, s[0], s[-1], {int(notes["line"][i]) for i in s}))
        yield h, out


def readings(notes, bombs, sw=None):
    """Every pair of cuts of a hand that resets or has reset bombs between: dict(hand, prev, next, time, gap, reset, cue)."""
    sw = sw or checks.swings(notes)
    order = np.argsort(bombs["time"], kind="stable") if len(bombs) else np.zeros(0, int)
    bt = bombs["time"][order] if len(bombs) else np.zeros(0)
    cell = (bombs["layer"].astype(int) * 4 + bombs["line"])[order] if len(bombs) else np.zeros(0, int)
    out = []
    for h, swings in _hands(notes, sw):
        for (f0, _, _, a, l0), (f1, dot, b, _, l1) in zip(swings, swings[1:]):
            if f0 is None or f1 is None:
                continue
            t0, t1 = float(notes["time"][a]), float(notes["time"][b])
            lo, hi = np.searchsorted(bt, [t0 + 1e-3, t1 - 1e-3])
            c = cue(cell[lo:hi], h, f0, l0 | l1) if hi > lo else 0
            if f0 == f1 or c == 2 and not dot:
                out.append(dict(hand=h, prev=int(a), next=int(b), time=t1, gap=t1 - t0, reset=f0 == f1, cue=c, down=bool(f0), bombs=order[lo:hi]))
    return sorted(out, key=lambda r: r["time"])


def surprises(notes, bombs, sw=None):
    return [r for r in readings(notes, bombs, sw) if r["reset"] and not r["cue"] and r["gap"] < BREAK]


def faults(notes, bombs, njs=18.0):
    """({kind: times}, swings): the patterns above, wherever they are in a map."""
    from . import ranked
    notes = np.sort(notes, order=["time", "color"])
    if len(notes) < 2:
        return {k: [] for k in NAMES}, 0
    sw = checks.swings(notes)
    t = notes["time"]
    at = lambda found: sorted({round(float(t[i]), 4) for i in found})
    seen = readings(notes, bombs, sw)
    out = dict(surprise=[r["time"] for r in seen if r["reset"] and not r["cue"] and r["gap"] < BREAK], ignored=[r["time"] for r in seen if not r["reset"]],
               crossing=at([a for a, _ in ranked.claps(notes)] + [a for a, _ in ranked.in_paths(notes)]), behind=at([i for i, _ in ranked.stacked(notes, njs)]),
               split=at([i for i, k in ranked.multi_hits(notes, sw) if k != "uneven"]), hidden=at(_hidden(notes)),
               bombed=at([i for _, i in ranked.bomb_hits(notes, bombs)]))
    return out, len(sw[0]) + len(sw[1])


def _hidden(notes):
    t, out = notes["time"], set()
    for f in np.flatnonzero((notes["layer"] == 1) & ((notes["line"] == 1) | (notes["line"] == 2))):
        a, b = np.searchsorted(t, [t[f] + 0.05, t[f] + HIDDEN])
        out |= {j for j in range(a, b) if (notes["line"][j], notes["layer"][j]) == (notes["line"][f], 1)}
    return out


# events and tokens, for training and while a map is written

def in_order(ev):
    """The same map with every reset written after the first bombs that show it. bsgen puts the empty swing halfway between two cuts, which in two of
    three cases is before the bombs, so a model that reads from left to right never saw that the bombs are the reason."""
    if not (ev["kind"] == BOMB).any() or not ((ev["kind"] == SWING) & ev["air"]).any():
        return ev
    ev = ev.copy()
    bombs, notes = ev[ev["kind"] == BOMB], ev[ev["kind"] == NOTE]
    for h in (0, 1):
        s = np.flatnonzero((ev["kind"] == SWING) & (ev["hand"] == h))
        for k in range(1, len(s) - 1):
            if not ev["air"][s[k]] or ev["air"][s[k - 1]] or ev["air"][s[k + 1]]:
                continue
            a, b = int(ev["tick"][s[k - 1]]), int(ev["tick"][s[k + 1]])
            lanes = {int(c) % 4 for t in (a, b) for c in notes["cell"][(notes["tick"] == t) & (notes["hand"] == h)]}
            near = bombs[(bombs["tick"] > a) & (bombs["tick"] < b)]
            for best in (2, 1):
                t = next((int(x) for x in np.unique(near["tick"]) if cue(near["cell"][near["tick"] <= x], h, ev["forehand"][s[k - 1]], lanes) >= best), None)
                if t is not None:
                    break
            if t is not None and ev["tick"][s[k]] <= t and b - t > 1:
                ev["tick"][s[k]] = reset_tick(t, b)
    return ev[np.lexsort((ev["shape"], ev["cell"], ev["kind"], ev["hand"], ev["tick"]))]


class Hands:
    """What both hands did last and which bombs came since, followed token by token."""

    def __init__(self):
        self.tick = self.need = None
        self.face, self.cut, self.done, self.bombs = [None, None], [None, None], [False, False], [(), ()]
        self.lanes, self.now, self.last = [(), ()], [(), ()], [(), ()]
        self.first = [None, None]  # cut direction of this moment's swing
        self.eye = [None, None]  # when a note last sat at eye height, left and right

    def copy(self):
        new = Hands.__new__(Hands)
        new.__dict__.update({k: list(v) if isinstance(v, list) else v for k, v in self.__dict__.items()})
        return new

    def push(self, k):
        if VOCAB.time0 <= k < VOCAB.swing0:
            for h in (0, 1):
                if self.now[h]:
                    self.last[h] = (self.tick, tuple(n // 9 for n in self.now[h]))
            self.tick, self.need, self.now, self.first = k - VOCAB.time0, None, [(), ()], [None, None]
        elif VOCAB.swing0 <= k < VOCAB.note0:
            h, f, air = (k - VOCAB.swing0) // 4, bool((k - VOCAB.swing0) // 2 % 2), bool((k - VOCAB.swing0) % 2)
            self.face[h], self.bombs[h], self.done[h] = f, (), air
            if not air:
                self.need, self.cut[h] = h, self.tick
        elif VOCAB.note0 <= k < VOCAB.note_end:
            h, n = divmod(k - VOCAB.note0, 108)
            self.need = None
            self.lanes[h] = (self.lanes[h] if self.now[h] else ()) + (n // 9 % 4,)
            self.now[h] += (n,)
            if self.first[h] is None and n % 9 != 8:
                self.first[h] = n % 9
            if n // 9 in (5, 6):
                self.eye[n // 9 - 5] = self.tick
        elif VOCAB.bomb0 <= k < VOCAB.wall0:
            for h in (0, 1):
                self.bombs[h] += (k - VOCAB.bomb0,)

    def cue(self, h):
        return cue(self.bombs[h], h, self.face[h], self.lanes[h]) if self.bombs[h] and self.face[h] is not None and not self.done[h] else 0


def _clash():
    from bsgen.sample import PAIR_BAD
    return np.array(PAIR_BAD, bool).reshape(108, 108)


_t = {}


def _tables():
    if not _t:
        _t["clash"] = _clash()
        d = np.arange(108) % 9
        deg = checks.ARROW_DEG[d]
        turn = np.abs((deg[:, None] - deg[None] + 180) % 360 - 180)
        _t["apart"] = (turn > 46) & (d[:, None] != 8) & (d[None] != 8)
    return _t


def banned(s, sec, njs=18.0):
    """Tokens that would break a rule as the next one. `sec`: seconds a tick takes."""
    if s.tick is None:
        return []
    t, out = _tables(), []
    if s.need is None:
        for h in (0, 1):
            if s.face[h] is None or s.cut[h] is None or s.cut[h] == s.tick:
                continue
            f, c = int(s.face[h]), s.cue(h)
            if not s.done[h]:
                if not c and (s.tick - s.cut[h]) * sec < BREAK:
                    out += [VOCAB.swing(h, 1 - f, 1), VOCAB.swing(h, f, 0)]
                elif c == 2:
                    out.append(VOCAB.swing(h, 1 - f, 0))
    for h in (0, 1) if s.need is None else (s.need,):
        if s.need is None and not s.now[h]:
            continue
        bad = np.zeros(108, bool)
        for o in s.now[1 - h]:
            bad |= t["clash"][:, o]
        for o in s.now[h]:
            bad |= t["apart"][:, o]
        last = s.last[1 - h]
        if last and 0 < (s.tick - last[0]) * sec <= 1.425 / max(njs, 1.0):
            for c in last[1]:
                bad[c * 9:c * 9 + 9] = True
        for side, at in enumerate(s.eye):
            if at is not None and 0.05 <= (s.tick - at) * sec < HIDDEN:
                bad[(5 + side) * 9:(5 + side) * 9 + 9] = True
        out += (VOCAB.note(h, 0, 0) + np.flatnonzero(bad)).tolist()
    return out


def teach(tk, sec, njs=18.0):
    """For the tokens of a window: (positions, tokens) of everything that would have broken a rule as the next token, and where the mapper did so."""
    s, at, what, broke = Hands(), [], [], np.zeros(len(tk), bool)
    for j, k in enumerate(tk):
        if s.tick is not None:
            bad = banned(s, sec, njs)
            at += [j] * len(bad)
            what += bad
            broke[j] = k in bad
        s.push(int(k))
    return np.array(at, np.int64), np.array(what, np.int64), broke


class Strict:
    """Keeps the sampler to the meaning of bombs: a hand only resets once bombs have shown it, and once they have, it does."""
    OUT = -60.0  # not infinite, so that there is always something left to pick

    def __init__(self, sec):
        self.sec, self.rows, self.forcing, self.state = sec, None, set(), []

    def watch(self, rows, n):
        self.rows, self.state, self.forcing = rows, [(0, Hands()) for _ in range(n)], set()

    def _now(self, i):
        row = self.rows[i]
        n, s = self.state[i]
        for k in row[n:-1]:  # the last one can still be taken back
            s.push(k)
        self.state[i] = (max(len(row) - 1, 0), s)
        now = s.copy()
        now.push(row[-1])
        return now

    def __call__(self, lg, rules):
        self.forcing = set()
        for i, r in enumerate(rules):
            if self.rows[i][-1] == VOCAB.EOS:
                continue
            s = self._now(i)
            if s.tick is None or s.need is not None:
                continue
            due = []
            for h in (0, 1):
                if s.face[h] is None or s.done[h] or s.cut[h] is None or s.cut[h] == s.tick:
                    continue
                c, f = s.cue(h), int(s.face[h])
                if c == 2:
                    due.append(h)
                    lg[i, VOCAB.swing(h, 1 - f, 0)] += self.OUT
                elif not c and (s.tick - s.cut[h]) * self.sec < BREAK:
                    lg[i, VOCAB.swing(h, 1 - f, 1)] += self.OUT
                    lg[i, VOCAB.swing(h, f, 0)] += self.OUT
            if not due:
                continue
            way = r.way_on()
            last = self.rows[i][-1]
            if VOCAB.time0 <= last < VOCAB.swing0 and r.between():  # an empty moment made for the reset
                for h in due:
                    lg[i, VOCAB.swing(h, 1 - int(s.face[h]), 1)] += 30.0
            elif way != VOCAB.EOS and way - VOCAB.time0 - s.tick > 1 or way == VOCAB.EOS:
                stop = way if way != VOCAB.EOS else VOCAB.swing0
                if stop > VOCAB.time0 + s.tick + 1:
                    lg[i, stop:VOCAB.swing0] += self.OUT
                    lg[i, VOCAB.EOS] += self.OUT
                    self.forcing.add(i)


# the last word, on a finished difficulty

def _add_bombs(r, notes, bombs, walls, njs):
    """Bombs that show this reset, or None when there is no room for them."""
    from . import ranked
    if r["gap"] < 0.25:
        return None
    line, layer, t = notes["line"], notes["layer"], notes["time"]
    row = 0 if r["down"] else 2
    t0 = r["time"] - r["gap"]
    a, b = notes[r["prev"]], notes[r["next"]]
    for part in (0.5, 0.6, 0.4, 0.66):
        at = t0 + r["gap"] * part
        if at - t0 < 0.1 or r["time"] - at < 0.1:
            continue
        beat = round((a["beat"] + (b["beat"] - a["beat"]) * part) * 24) / 24
        if not a["beat"] < beat < b["beat"]:
            continue
        at = t0 + r["gap"] * (beat - a["beat"]) / (b["beat"] - a["beat"])
        ok = True
        for c in LANES[r["hand"]]:
            ok &= not np.any((line == c) & (layer == row) & (np.abs(t - at) < 0.12))
            ok &= not np.any((notes["color"] != r["hand"]) & (line == c) & (np.abs(t - at) < 0.15))
            if len(walls):
                ok &= not np.any((walls["time"] - 0.05 <= at) & (at <= walls["end"] + 0.05) & (walls["line"] <= c) & (c < walls["line"] + walls["width"]))
        if not ok:
            continue
        new = np.zeros(2, bombs.dtype)
        new["beat"], new["line"], new["layer"], new["time"] = beat, LANES[r["hand"]], row, at
        near = np.sort(notes[(t > at - 0.3) & (t < at + 0.3)], order="time")
        if ranked.bomb_hits(near, new):
            continue
        return new
    return None


def settle(notes, bombs, walls, arcs, chains, sec, njs=18.0, bombs_ok=True):
    """Makes sure of it: every reset left without bombs gets some, or loses the note that caused it, and bombs that ask for a reset nobody makes go.
    Returns the parts and what was done."""
    from . import ranked
    keep_n, keep_b = notes.dtype.names, bombs.dtype
    notes, bombs, walls = ranked._timed(notes, sec), ranked._timed(bombs, sec), ranked.with_end(walls, sec)
    added = cut = gone = 0
    for turn in range(40):
        got = readings(notes, bombs)
        drop = sorted({int(k) for r in got if not r["reset"] for k in r["bombs"] if bombs["layer"][k] == (0 if r["down"] else 2) and bombs["line"][k] in LANES[r["hand"]]})
        if drop:
            bombs, gone = np.delete(bombs, drop), gone + len(drop)
            continue
        bad = [r for r in got if r["reset"] and not r["cue"] and r["gap"] < BREAK]
        if not bad:
            break
        out, new, busy = set(), [], [-9.0, -9.0]
        for r in bad:
            h = r["hand"]
            if r["time"] - r["gap"] < busy[h] + 1e-6:
                continue  # what comes before it changes first
            busy[h] = r["time"]
            more = _add_bombs(r, notes, bombs, walls, njs) if bombs_ok and turn < 3 else None
            if more is not None:
                new.append(more)
                added += 2
                continue
            # one note less puts the hand back in step; best where the other hand plays anyway
            here = [np.flatnonzero((notes["color"] == h) & (np.abs(notes["time"] - notes["time"][r[k]]) < 0.07)) for k in ("prev", "next")]
            both = [np.any((notes["color"] != h) & (np.abs(notes["time"] - notes["time"][r[k]]) < 0.01)) for k in ("prev", "next")]
            pick = here[0] if both[0] and not both[1] else here[1]
            out |= set(pick.tolist())
        cut += len(out)
        if out:
            lost = notes[sorted(out)]
            arcs, chains = _without(arcs, lost, True), _without(chains, lost, False)
            notes = np.delete(notes, sorted(out))
        if new:
            bombs = np.concatenate([bombs, *new])
            bombs = bombs[np.argsort(bombs["beat"], kind="stable")]
    back = np.zeros(len(notes), [(k, notes.dtype[k]) for k in keep_n])
    for k in keep_n:
        back[k] = notes[k]
    b = np.zeros(len(bombs), keep_b)
    for k in keep_b.names:
        b[k] = bombs[k]
    done = [x for n, x in ((added, f"{added} bombs added to show resets"), (cut, f"{cut} notes left out where a hand would reset by surprise"),
                           (gone, f"{gone} bombs removed that asked for a reset nobody makes")) if n]
    return back, b, arcs, chains, done


def _without(x, lost, tail):
    """Arcs or chains that don't hang on one of these notes."""
    if not len(x) or not len(lost):
        return x
    on = lambda b, l, y: np.any((np.abs(x[b][:, None] - lost["beat"][None]) < 1e-3) & (x[l][:, None] == lost["line"][None]) & (x[y][:, None] == lost["layer"][None])
                                & (x["color"][:, None] == lost["color"][None]), 1)
    bad = on("beat", "line", "layer")
    if tail:
        bad |= on("tail_beat", "tail_line", "tail_layer")
    return x[~bad]

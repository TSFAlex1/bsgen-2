"""Writes the weak spots of a finished difficulty again: a few beats around each, and only keeps what plays better.

What counts as weak: a hand that resets by surprise, bombs that ask for a reset nobody makes, hands that hit each other, notes in the
other hand's way, notes hidden behind others, and cuts that run into a bomb. Moves that are only rare are left alone, people map those too.
"""
import numpy as np

from bsgen.data import beat_to_sec
from bsgen.tokens import NOTE, TICKS

from . import meaning, playtest

MOST = 16  # spots in one difficulty
TRIES = 3
AROUND = 8  # beats to both sides whose moves are judged together with the new ones
FEWER = 0.8  # of the notes that were there, at least
COST = dict(surprise=4.0, ignored=4.0, crossing=4.0, behind=2.0, split=3.0, hidden=1.5, bombed=3.0)
NAMES = dict(surprise="surprise resets", ignored="misleading bombs", crossing="hands that meet", behind="hidden notes", hidden="hidden notes",
             split="awkward doubles", bombed="cuts into bombs")


def weak(ev, grid, offset, njs, strict=True):
    """[(tick, kind, cost)] of what should be better, in order."""
    notes, bombs = playtest.of_events(ev, grid, offset)
    if len(notes) < 2:
        return []
    tick = lambda s: int(round((np.interp(s, grid, np.arange(len(grid))) - offset) * TICKS))
    got, _ = meaning.faults(notes, bombs, njs)
    return sorted((tick(t), k, COST[k]) for k, at in got.items() for t in at if strict or k not in ("surprise", "ignored"))


def cost(ev, lo, hi, grid, offset, njs, strict=True):
    """What is wrong in the whole map, since a hand can end up out of step much later, and how rare the moves from tick lo to hi are as a tie-break."""
    near = ev[(ev["tick"] >= lo) & (ev["tick"] < hi)]
    notes, bombs = playtest.of_events(near, grid, offset)
    found, _ = playtest.find(notes, bombs, njs)
    rare = sum(playtest.COST[k] for _, _, k in found if k in ("odd", "odd_pair", "hidden", "crash", "wrist"))
    return sum(c for *_, c in weak(ev, grid, offset, njs, strict)) + rare


def mend(ev, write, grid, offset, njs, n_beats, strict=True, most=MOST, check=lambda: None, progress=None):
    """(events, [(first beat, last beat)] that changed, {kind: how many went}, how many spots stayed).

    `write(before, a, b, judge, turn)` gives the events of beats a to b after the events `before`; judge(prev, drafts, ...) likes drafts as the sampler asks."""
    changed, tried, gone = [], set(), {}
    first = weak(ev, grid, offset, njs, strict)
    for k in range(most):
        check()
        if progress:
            progress(k, max(k + 1, min(len(first), most)))
        spots = [s for s in weak(ev, grid, offset, njs, strict) if s[0] // (2 * TICKS) not in tried]
        if not spots:
            break
        at = spots[0][0]
        tried.add(at // (2 * TICKS))
        for turn in range(TRIES):
            a, b = max(at // TICKS - 1 - turn, 1), min(at // TICKS + 2 + turn, n_beats - 2)
            if b <= a:
                break
            lo, hi = (a - AROUND) * TICKS, (b + AROUND) * TICKS
            before, after = ev[ev["tick"] < a * TICKS], ev[ev["tick"] >= b * TICKS]
            old = ev[(ev["tick"] >= a * TICKS) & (ev["tick"] < b * TICKS)]
            least = FEWER * np.sum(old["kind"] == NOTE)
            def put(new):
                return np.concatenate([before, new[(new["tick"] >= a * TICKS) & (new["tick"] < b * TICKS)], after])

            def value(new):
                return cost(put(new), lo, hi, grid, offset, njs, strict) + 100.0 * (np.sum(new["kind"] == NOTE) < least)
            new = write(before, a, b, lambda prev, drafts, *_: [-value(d) for d in drafts], turn)
            new = new[(new["tick"] >= a * TICKS) & (new["tick"] < b * TICKS)]
            if value(new) < cost(ev, lo, hi, grid, offset, njs, strict) - 0.9:
                ev = put(new)
                changed.append((a, b))
                break
    last = weak(ev, grid, offset, njs, strict)
    for k in {k for _, k, _ in first}:
        n = sum(x[1] == k for x in first) - sum(x[1] == k for x in last)
        if n > 0:
            gone[NAMES[k]] = gone.get(NAMES[k], 0) + n
    return ev, changed, gone, len(last)


def said(changed, gone, left):
    """One line for the log."""
    what = ", ".join(f"{n} {k}" for k, n in gone.items())
    return (f"weak spots: {len(changed)} written again" + (f" ({what} gone)" if what else "") if changed else "weak spots: none got better" if left else "weak spots: none found") + (f", {left} stay" if left and changed else "")

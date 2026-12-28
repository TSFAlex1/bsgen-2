"""ScoreSaber's and BeatLeader's ranking criteria: what a program can measure, and small repairs that make a map follow them.

Every rule has a reference into the site's own document. Only the measurable part of the criteria is here. Whether notes fit the
music, emphasis, variety and lighting quality are judged by people, so a clean list never means a map will be ranked.

Sources, read in December 2026:
  ScoreSaber   github.com/ScoreSaber/wiki, content/docs/ranking/criteria
  BeatLeader   beatleader.wiki/en/ranking/rules/criteria as far as search excerpts show it, and for what they don't show
               github.com/BeatLeader/Ranking-Criteria/wiki, last edited in December 2022
"""
import re

import numpy as np

from bsgen import checks

SITES = dict(
    scoresaber=dict(name="ScoreSaber", url="https://wiki.scoresaber.com/ranking/criteria/mapping-criteria.html", start=1.5, end=2.0,
                    short_wall=0.015, bomb_gap=0.020, notes_span=0.0, max_seconds=600.0, max_stars=13.75, vote_stars=12.0),
    beatleader=dict(name="BeatLeader", url="https://beatleader.wiki/en/ranking/rules/criteria", start=1.5, end=2.0,
                    short_wall=0.0138, bomb_gap=0.030, notes_span=45.0, max_seconds=None, max_stars=None, vote_stars=None),
)
BY_HAND = dict(
    scoresaber=["Every note sits on a clear sound, with no made-up rhythms (R.3.B, R.3.D)", "BPM and offset match the song (R.3.A)",
                "Song, artist and mapper names follow the official metadata (R.4)", "Nothing explicit in the cover or text (R.6.D)",
                "Patterns fit the music's strength, change with it and stay consistent (G.1.E, addendum)"],
    beatleader=["Every note is within 12 ms of a sound chosen for good reason (R2)", "BPM and grid match the song (R1.A)",
                "The song itself isn't AI-generated (BeatLeader doesn't rank those)", "Song, artist and mapper names follow the official metadata (R11)",
                "Resets fit something in the music (R5.C)", "Nothing obscene in the cover, text or objects (R11)"],
)
AI_NOTE = "Neither rulebook has a rule about maps made by a model that I could find. Ask the ranking staff before you submit one, and say how it was made."
DOT = 8
FULL, CROUCH = (0, 5), (2, 3)  # layer and height of the two standard walls
SAME = 0.01


# finding things in a map. `notes` need time and be sorted by it.

def _axis(d):
    x, y = checks.STEP[int(d)]
    return np.array([x, y], float) / np.hypot(x, y)


def multi_hits(notes, sw):
    """Stacks, windows and sliders that break a multi-note rule: [(note index, kind)]."""
    out = []
    for h in (0, 1):
        for s in sw[h]:
            if len(s) < 2:
                continue
            arrows = [i for i in s if notes["cut_dir"][i] != DOT]
            deg = [checks.ARROW_DEG[notes["cut_dir"][i]] for i in arrows]
            if any(checks._turn(a, b) > 46 for k, a in enumerate(deg) for b in deg[k + 1:]):
                out.append((s[0], "angle"))
            t = notes["time"][s]
            for a, i in enumerate(s):
                for j in s[a + 1:]:
                    d = next((notes["cut_dir"][k] for k in (i, j) if notes["cut_dir"][k] != DOT), DOT)
                    if d == DOT or abs(notes["time"][i] - notes["time"][j]) > SAME:
                        continue
                    v = np.array([float(notes["line"][j]) - notes["line"][i], float(notes["layer"][j]) - notes["layer"][i]])
                    if not v.any() or abs(v @ _axis(d)) / np.hypot(*v) < 0.2:
                        out.append((i, "parallel"))
            steps = np.diff(np.unique(np.round(t, 4)))
            if len(steps) > 1 and steps.max() > 1.25 * steps.min() + 0.002:
                out.append((s[0], "uneven"))
    return out


def claps(notes):
    out = []
    t, line, layer, color, d = (notes[k] for k in ("time", "line", "layer", "color", "cut_dir"))
    for a in np.flatnonzero((color == 0) & (d != DOT)):
        lo, hi = np.searchsorted(t, [t[a] - SAME, t[a] + SAME])
        for b in range(lo, hi):
            if color[b] == 1 and checks.clap(line[a], layer[a], d[a], line[b], layer[b], d[b]):
                out.append((int(a), int(b)))
                break
    return out


def in_paths(notes):
    """A note of the other colour in the way of a swing at the same moment."""
    out = []
    t = notes["time"]
    for a in np.flatnonzero(notes["cut_dir"] != DOT):
        lo, hi = np.searchsorted(t, [t[a] - SAME, t[a] + SAME])
        for b in range(lo, hi):
            if notes["color"][b] != notes["color"][a] and checks.in_path(*(notes[k][i] for i in (a, b) for k in ("line", "layer", "cut_dir"))):
                out.append((int(a), int(b)))
                break
    return out


def stacked(notes, njs):
    """A note right behind the other hand's, close enough that the first swing can hit both."""
    lim = 1.425 / max(njs, 1.0)
    t, out = notes["time"], []
    for i in range(len(notes)):
        j = i - 1
        while j >= 0 and t[i] - t[j] <= lim:
            if t[i] - t[j] > 1e-3 and notes["color"][i] != notes["color"][j] and notes["line"][i] == notes["line"][j] and notes["layer"][i] == notes["layer"][j]:
                out.append((i, j))
                break
            j -= 1
    return out


def bomb_hits(notes, bombs):
    """Bombs on a note or in the way of its swing: [(bomb, note)]."""
    out = []
    if not len(bombs) or not len(notes):
        return out
    t = notes["time"]
    for k, b in enumerate(bombs):
        lo, hi = np.searchsorted(t, [b["time"] - 0.075, b["time"] + 0.125])
        for i in range(lo, hi):
            n = notes[i]
            d = np.hypot(float(n["line"]) - b["line"], float(n["layer"]) - b["layer"])
            hit = d == 0 or n["cut_dir"] != DOT and d <= 1.5 and (checks._points_at(n, b["line"], b["layer"], 15) or not checks._points_at(n, b["line"], b["layer"], 165 - 1e-3))
            if hit:
                out.append((k, i))
                break
    return out


def close_bombs(bombs, gap):
    out, last = [], {}
    for k in np.argsort(bombs["time"], kind="stable"):
        c = (int(bombs["line"][k]), int(bombs["layer"][k]))
        if c in last and bombs["time"][k] - last[c] < gap - 1e-4:
            out.append(int(k))
        else:
            last[c] = bombs["time"][k]
    return out


def _covers(w, line, layer):
    return (w["line"] <= line) & (line < w["line"] + w["width"]) & (w["layer"] <= layer) & (layer < w["layer"] + w["height"])


def in_walls(objs, walls):
    out = []
    for k, w in enumerate(walls):
        lo, hi = np.searchsorted(objs["time"], [w["time"] - 1e-3, w["end"] + 1e-3])
        for i in range(lo, hi):
            if _covers(w, objs["line"][i], objs["layer"][i]):
                out.append((k, i))
    return out


def _full(w):
    return (w["layer"] <= 1) & (w["layer"] + w["height"] >= 3)


def squeezes(walls):
    """Walls that leave neither middle lane free, so the player has to step out or get hit."""
    m = np.flatnonzero(_full(walls) & (walls["line"] <= 2) & (walls["line"] + walls["width"] >= 2) & (walls["end"] > walls["time"]))
    out = []
    for i in m:
        a = walls[i]
        cover = [a["line"] <= x < a["line"] + a["width"] for x in (1, 2)]
        for j in m:
            b = walls[j]
            if b["time"] < a["end"] - 1e-3 and a["time"] <= b["time"] + 1e-3 and b["end"] > a["time"] + 1e-3:
                both = [c or b["line"] <= x < b["line"] + b["width"] for c, x in zip(cover, (1, 2))]
                if all(both):
                    out.append(int(j if j != i else i))
                    break
    return sorted(set(out))


def dodges(walls):
    """Times the head has to change sides: [(time, seconds given)]."""
    side, free_at, out = 0, -9.0, []
    use = walls[_full(walls) & (walls["end"] > walls["time"])]
    for w in np.sort(use, order="time"):
        left, right = (w["line"] <= x < w["line"] + w["width"] for x in (1, 2))
        if left == right:
            continue
        go = 1 if left else -1
        if side and go != side:
            out.append((float(w["time"]), float(w["time"] - free_at)))
        side, free_at = go, max(float(w["end"]), free_at if go == side else -9.0)
    return out


def busy_dodges(walls, per_second=2):
    t = np.array([a for a, _ in dodges(walls)])
    return [float(x) for k, x in enumerate(t) if np.sum((t > x - 1.0) & (t <= x)) > per_second]


def speed_runs(notes, sw):
    """Stretches of one hand above 350 effective BPM and whether ScoreSaber's burst rule allows them."""
    out = []
    for h in (0, 1):
        t = np.array([notes["time"][s[0]] for s in sw[h]])
        if len(t) < 2:
            continue
        e = 30 / np.maximum(np.diff(t), 1e-4)
        k = 0
        while k < len(e):
            if e[k] <= 351:
                k += 1
                continue
            j = k
            while j + 1 < len(e) and e[j + 1] > 351:
                j += 1
            top, beats = float(e[k:j + 1].max()), (j - k + 1) / 2
            allowed = 8 if top <= 381 else 6 if top <= 401 else 2 if top <= 426 else 0
            if beats > allowed:
                out.append((float(t[k]), f"{top:.0f} BPM for {beats:g} beats"))
            k = j + 1
    return out


def bad_arcs(arcs, notes):
    out = []
    at = lambda b, x, y, c: np.any((np.abs(notes["beat"] - b) < 0.01) & (notes["line"] == x) & (notes["layer"] == y) & (notes["color"] == c))
    for k, a in enumerate(arcs):
        head, tail = at(a["beat"], a["line"], a["layer"], a["color"]), at(a["tail_beat"], a["tail_line"], a["tail_layer"], a["color"])
        if not head and not tail:
            out.append((k, "joined to no note"))
        elif np.any((notes["color"] == a["color"]) & (notes["beat"] > a["beat"] + 0.13) & (notes["beat"] < a["tail_beat"] - 0.13)):
            out.append((k, "the same hand cuts another note during the arc"))
        elif not (0.1 - 1e-6 <= min(a["mult"], a["tail_mult"]) and max(a["mult"], a["tail_mult"]) <= 1.5 + 1e-6):
            out.append((k, "its curve strength is outside 0.1 to 1.5"))
    return out


def bad_chains(chains, notes):
    out = []
    order = np.sort(notes["beat"])
    for k, c in enumerate(chains):
        first = np.searchsorted(order, c["beat"] - 1e-6)
        later = notes["beat"][(notes["color"] == c["color"]) & (notes["beat"] > c["beat"] + 0.01)]
        if first < 16:
            out.append((k, "among the first 16 notes"))
        elif c["slices"] < 2:
            out.append((k, "has no link"))
        elif not (0 <= c["tail_line"] <= 3 and 0 <= c["tail_layer"] <= 2):
            out.append((k, "leaves the grid"))
        elif len(later) and later.min() - c["tail_beat"] < c["tail_beat"] - c["beat"] - 1e-4:
            out.append((k, "the next note comes sooner than the chain is long"))
    return out


# repairs while the map is made

def with_end(walls, sec):
    from numpy.lib import recfunctions
    walls = walls.copy()
    walls["time"] = sec(walls["beat"])
    end = sec(walls["beat"] + walls["duration"]) if len(walls) else np.zeros(0)
    if "end" in walls.dtype.names:
        walls["end"] = end
        return walls
    return recfunctions.append_fields(walls, "end", end, usemask=False)


def _timed(a, sec):
    from numpy.lib import recfunctions
    a = a.copy()
    if "time" not in a.dtype.names:
        a = recfunctions.append_fields(a, "time", np.zeros(len(a)), usemask=False)
    if len(a):
        a["time"] = sec(a["beat"])
        a = a[np.argsort(a["time"], kind="stable")]
    return a


def _faults(notes, bombs, njs):
    """Broken note rules in a short stretch, weighted, plus how far swings stray from back and forth."""
    sw = checks.swings(notes)
    bad = 10 * (len(claps(notes)) + len(in_paths(notes)) + len(stacked(notes, njs)) + sum(k != "uneven" for _, k in multi_hits(notes, sw)) + len(bomb_hits(notes, bombs)))
    seen = notes["line"].astype(int) + 4 * notes["layer"] + 100 * np.round(notes["time"] / SAME).astype(np.int64)
    bad += 50 * (len(seen) - len(np.unique(seen)))
    strain = 0.0
    for h in (0, 1):
        f = [s[0] for s in sw[h]]
        for a, b in zip(f, f[1:]):
            da, db = notes["cut_dir"][a], notes["cut_dir"][b]
            if da != DOT and db != DOT:
                strain += (180 - checks._turn(checks.ARROW_DEG[da], checks.ARROW_DEG[db])) / 45
            strain += 0.15 * float(np.hypot(float(notes["line"][a]) - notes["line"][b], float(notes["layer"][a]) - notes["layer"][b]))
        strain += 0.8 * sum(1 for i in range(len(notes)) if notes["color"][i] == h and abs(float(notes["line"][i]) - (1 + h)) > 1)
    middle = np.sum((notes["layer"] == 1) & ((notes["line"] == 1) | (notes["line"] == 2)))
    return bad, strain + 0.8 * middle


def repair_notes(notes, bombs, njs, walls):
    """Moves or turns single notes where a rule is broken, picking the smallest change to the flow. Returns (notes, changed, left)."""
    notes = notes.copy()
    ring = [0, 5, 3, 7, 1, 6, 2, 4]  # the eight cuts, 45 degrees apart
    changed = 0
    for _ in range(2):
        sw = checks.swings(notes)
        flagged = sorted({i for p in claps(notes) for i in p} | {i for p in in_paths(notes) for i in p} | {i for i, _ in stacked(notes, njs)}
                         | {i for i, k in multi_hits(notes, sw) if k != "uneven"})
        if not flagged:
            break
        for i in flagged:
            lo, hi = np.searchsorted(notes["time"], [notes["time"][i] - 0.9, notes["time"][i] + 0.9])
            part, me = notes[lo:hi].copy(), i - lo
            near = bombs[np.abs(bombs["time"] - notes["time"][i]) < 1.0] if len(bombs) else bombs
            bad, strain = _faults(part, near, njs)
            if not bad:
                continue
            best, was = (bad, strain, None), part[me].copy()
            mates = np.sum((part["color"] == was["color"]) & (np.abs(part["time"] - was["time"]) < 0.08)) > 1
            around = walls[(walls["time"] <= was["time"] + 0.05) & (walls["end"] >= was["time"] - 0.05)] if len(walls) else walls
            turns = [int(was["cut_dir"])]
            if was["cut_dir"] != DOT:
                k = ring.index(int(was["cut_dir"]))
                turns += [ring[(k + 1) % 8], ring[(k - 1) % 8]]
            for d in turns:
                for cell in range(12):
                    x, y = cell % 4, cell // 4
                    far = np.hypot(x - float(was["line"]), y - float(was["layer"]))
                    if (x, y) in ((1, 1), (2, 1)) or far > (0 if mates else 2.3) or len(around) and np.any(_covers(around, x, y)):
                        continue
                    part[me] = was
                    part["line"][me], part["layer"][me], part["cut_dir"][me] = x, y, d
                    b, s = _faults(part, near, njs)
                    s += 0.4 * far + 0.5 * (d != was["cut_dir"])
                    if b < best[0] or b == best[0] and best[2] and s < best[1]:
                        best = (b, s, (x, y, d))
            if best[2]:
                notes["line"][i], notes["layer"][i], notes["cut_dir"][i] = best[2]
                changed += 1
    left = len(claps(notes)) + len(in_paths(notes)) + len(stacked(notes, njs))
    return notes, changed, left


def repair_walls(walls, notes, bombs, site):
    """Standard shapes inside the grid, long enough, with a free middle lane and time to dodge."""
    s = SITES[site]
    n0 = len(walls)
    walls = walls.copy()
    inside = (walls["line"] < 4) & (walls["line"] + walls["width"] > 0)
    if site == "scoresaber":
        a = np.clip(walls["line"].astype(int), 0, 4)
        b = np.clip(walls["line"].astype(int) + walls["width"], 0, 4)
        walls["line"], walls["width"] = np.where(inside, a, walls["line"]), np.where(inside, b - a, walls["width"])
        low = walls["layer"] < 2
        walls["layer"] = np.where(inside, np.where(low, FULL[0], CROUCH[0]), walls["layer"])
        walls["height"] = np.where(inside, np.where(low, FULL[1], CROUCH[1]), walls["height"])
    keep = (walls["width"] > 0) & (walls["duration"] > 0) & (walls["end"] - walls["time"] >= s["short_wall"])
    walls = walls[keep]
    for objs in (notes, bombs):
        if len(objs) and len(walls):
            walls = np.delete(walls, sorted({k for k, _ in in_walls(objs, walls)}))
    while len(walls) and (q := squeezes(walls)):
        walls = np.delete(walls, q)
    quick = 0.25 if site == "beatleader" else 0.2
    for _ in range(len(walls)):
        bad = busy_dodges(walls) + [t for t, given in dodges(walls) if given < quick]
        if not bad:
            break
        walls = np.delete(walls, np.flatnonzero(np.isin(walls["time"], bad) & _full(walls)))
    return walls, n0 - len(walls)


def repair(site, notes, bombs, walls, arcs, chains, sec, njs, seconds):
    """Makes a freshly generated difficulty follow what can be measured. Returns the parts and a list of what was done."""
    s, done = SITES[site], []
    keep_fields = notes.dtype.names
    notes, bombs = _timed(notes, sec), _timed(bombs, sec)
    walls = with_end(walls, sec)
    first, last = s["start"] + 0.01, seconds - s["end"] - 0.01
    a, b, c = len(notes), len(bombs), len(walls)
    notes = notes[(notes["time"] >= first) & (notes["time"] <= last)]
    bombs = bombs[(bombs["time"] >= first) & (bombs["time"] <= last)]
    walls = walls[(walls["time"] >= first) & (walls["end"] <= last)]
    if (cut := a - len(notes) + b - len(bombs) + c - len(walls)):
        done.append(f"{cut} objects too near the start or end left out")
    if site == "scoresaber" and len(chains):
        done.append(f"{len(chains)} chains turned into plain notes")
        chains = chains[:0]
    walls, gone = repair_walls(walls, notes, bombs, site)
    if gone:
        done.append(f"{gone} walls removed")
    drop = set(close_bombs(bombs, s["bomb_gap"])) | {k for k, _ in in_walls(bombs, walls)}
    drop |= {k for k, _ in bomb_hits(notes, bombs)}
    if drop:
        bombs = np.delete(bombs, sorted(drop))
        done.append(f"{len(drop)} bombs removed")
    before = notes
    notes, moved, left = repair_notes(notes, bombs, njs, walls)
    if moved:
        done.append(f"{moved} notes moved or turned")
    # an arc or chain follows the note it starts or ends on
    same = lambda a: [int(i) for i in np.flatnonzero((np.abs(before["beat"] - a[0]) < 1e-6) & (before["line"] == a[1]) & (before["layer"] == a[2]) & (before["color"] == a[3]))[:1]]
    arcs, chains, lost = arcs.copy(), chains.copy(), []
    for k in range(len(arcs)):
        for beat, line, layer, d in (("beat", "line", "layer", "dir"), ("tail_beat", "tail_line", "tail_layer", "tail_dir")):
            for i in same((arcs[beat][k], arcs[line][k], arcs[layer][k], arcs["color"][k])):
                if arcs[d][k] == before["cut_dir"][i]:
                    arcs[d][k] = notes["cut_dir"][i]
                arcs[line][k], arcs[layer][k] = notes["line"][i], notes["layer"][i]
    for k in range(len(chains)):
        i = same((chains["beat"][k], chains["line"][k], chains["layer"][k], chains["color"][k]))
        if not i or any(before[f][i[0]] != notes[f][i[0]] for f in ("line", "layer", "cut_dir")):
            lost.append(k)
    chains = np.delete(chains, lost)
    arcs = np.delete(arcs, sorted({k for k, _ in bad_arcs(arcs, notes)}))
    if len(chains):
        chains = np.delete(chains, sorted({k for k, _ in bad_chains(chains, notes)}))
    out = np.zeros(len(notes), [(k, notes.dtype[k]) for k in keep_fields])
    for k in keep_fields:
        out[k] = notes[k]
    return out, bombs, walls, arcs, chains, done


# the checklist

def _rule(ref, title, state, found=(), note="", kind="rule"):
    found = sorted(found, key=lambda f: f[0])
    return dict(ref=ref, title=title, state=state, count=len(found), note=note, kind=kind, items=[dict(time=round(float(t), 3), text=x) for t, x in found[:60]])


def check(site, lv):
    """One difficulty against one site. `lv` holds the objects with times, njs, bpm, name, stars, seconds and light times."""
    s = SITES[site]
    ss = site == "scoresaber"
    ref = lambda a, b: a if ss else b
    notes, bombs, walls, arcs, chains, sec = (lv[k] for k in ("notes", "bombs", "walls", "arcs", "chains", "sec"))
    notes = np.sort(notes, order=["time", "color"])
    walls = with_end(walls, sec)
    sw = checks.swings(notes)
    nt, bt = notes["time"], bombs["time"]
    hand = lambda i: "Left" if notes["color"][i] == 0 else "Right"
    got = []
    add = lambda *a, **k: got.append(_rule(*a, **k))
    middle = walls[(walls["line"] <= 2) & (walls["line"] + walls["width"] >= 2)]
    starts = [nt.min()] + ([bt.min()] if len(bt) else []) + ([middle["time"].min()] if len(middle) else [])
    ends = [nt.max()] + ([bt.max()] if len(bt) else []) + ([middle["end"].max()] if len(middle) else [])
    first, last, dur = float(min(starts)), float(max(ends)), lv["seconds"]
    lights = np.sort(np.asarray(lv["lights"], float))

    add(ref("R.6.B", "R1.D"), "At least 1.5 s before the first object", "pass" if first >= s["start"] - 5e-3 else "fail", note=f"{first:.2f} s")
    add(ref("R.6.B", "R1.D"), "At least 2 s after the last object", "pass" if dur - last >= s["end"] - 5e-3 else "fail", note=f"{dur - last:.2f} s")
    if ss:
        tail = dur - max(last, float(lights.max()) if len(lights) else 0)
        add("R.6.B", "Nothing dead for 15 s at the end", "pass" if tail < 15 else "fail", note=f"{max(tail, 0):.1f} s")
        add("R.6.C", "Audio longer than 20 s and at most 10 minutes", "pass" if 20 < dur <= s["max_seconds"] else "fail", note=f"{dur:.0f} s")
        st = lv.get("stars")
        if st:
            add("Limits", "Within the star limit", "pass" if st < s["vote_stars"] else "warn" if st <= s["max_stars"] else "fail",
                note=f"about {st:.1f}★, estimated on BeatLeader's scale" + (". Over 12★ needs extra votes" if st >= s["vote_stars"] else ""))
        runs = speed_runs(notes, sw)
        add("Limits", "No hand above 350 BPM for longer than the burst rules allow", "fail" if runs else "pass", runs)
        add("Limits", "No chains", "fail" if len(chains) else "pass", [(float(sec(c["beat"])), "Chain") for c in chains])
        add("Limits", "Map format before v4", "pass" if not str(lv.get("version", "3")).startswith("4") else "fail", note="v" + str(lv.get("version", "3")))
    else:
        span = float(np.ptp(nt))
        add("R1.F", "At least 45 s from first to last note", "pass" if span >= s["notes_span"] else "fail", note=f"{span:.1f} s")
        c = bad_chains(chains, notes)
        add("R6", "Chains are complete, not too early and leave time after them", "fail" if c else "pass", [(float(sec(chains["beat"][k])), "Chain " + x) for k, x in c])

    m = multi_hits(notes, sw)
    pick = lambda kind, text: [(float(nt[i]), f"{hand(i)} hand: {text}") for i, k in m if k == kind]
    x = pick("angle", "one swing asks for cuts more than 45° apart")
    add(ref("R.2.B", "R4.B"), "Notes in one swing cut within 45° of each other", "fail" if x else "pass", x)
    x = pick("parallel", "two notes side by side in one swing")
    add(ref("R.2.B", "R3.C (2022)"), "Notes in one swing aren't side by side", "fail" if x else "pass", x)
    x = pick("uneven", "uneven spacing in a slider")
    add(ref("G.1.B", "R4.A"), "Sliders are evenly spaced", ("warn" if ss else "fail") if x else "pass", x, kind="guideline" if ss else "rule")
    x = [(float(nt[a]), "The other colour is in the way of this swing") for a, b in in_paths(notes)]
    add(ref("R.2.B", "R3.B"), "No note in the way of the other hand's swing", "fail" if x else "pass", x)
    x = [(float(nt[i]), f"Sits behind the other hand's note, {1000 * (nt[i] - nt[j]):.0f} ms later") for i, j in stacked(notes, lv["njs"])]
    add(ref("R.2.B", "R3.G (2022)"), "No note right behind the other hand's", "warn" if x else "pass", x)
    x = [(float(nt[a]), "The two sabers meet") for a, _ in claps(notes)]
    add(ref("G.1.C", "R3.D (2022)"), "No handclaps", ("warn" if ss else "fail") if x else "pass", x, kind="guideline" if ss else "rule")
    x = [(p["time"], ("Left" if p["hand"] == 0 else "Right") + f" hand cuts the same way twice, {p['gap']:.2f} s apart") for p in lv["parity"]
         if not p["bomb"] and p["gap"] < 1.0]
    add(ref("G.1.A", "R5.C"), "Resets have enough time or bombs to show them", "warn" if x else "pass", x, kind="guideline" if ss else "rule")
    v = hidden(notes, lv)
    add(ref("G.1.D", "R5.A"), "Nothing hidden behind a note at eye height", "warn" if len(v) > 0.03 * len(notes) else "pass", v, kind="guideline" if ss else "rule",
        note=f"{100 * len(v) / len(notes):.1f}% of notes" if v else "")

    x = [(float(bt[k]), "Bomb on a note or in its swing", bool(bombs["line"][k] == notes["line"][i] and bombs["layer"][k] == notes["layer"][i])) for k, i in bomb_hits(notes, bombs)]
    add(ref("R.2.D", "R7"), "No bomb in the way of a swing", ("fail" if any(y[2] for y in x) else "warn") if x else "pass", [y[:2] for y in x])
    x = [(float(bt[k]), "Two bombs in one spot") for k in close_bombs(bombs, s["bomb_gap"])]
    add(ref("R.2.D", "R5.D (2022)"), f"Bombs in one spot at least {1000 * s['bomb_gap']:.0f} ms apart", "fail" if x else "pass", x)
    x = [(float(o["time"][i]), "Inside a wall") for o in (notes, bombs) for _, i in in_walls(o, walls)]
    add(ref("R.2.B, R.2.D", "R3.A"), "No note or bomb inside a wall", "fail" if x else "pass", x)

    dl = walls["end"] - walls["time"]
    short = walls[(walls["width"] <= 0) | (dl <= 0) | (dl < s["short_wall"] - 2e-4) & (walls["line"] <= 2) & (walls["line"] + walls["width"] >= 2)]
    add(ref("R.2.C", "R8"), f"Walls have a real width and last {1000 * s['short_wall']:.4g} ms or more", ("fail" if ss else "warn") if len(short) else "pass", [(float(w["time"]), "Wall too short or thin") for w in short])
    x = [(float(walls["time"][k]), "Both middle lanes are walled") for k in squeezes(walls)]
    add(ref("R.2.C", "R8"), "Walls always leave a middle lane free", "fail" if x else "pass", x)
    if ss:
        inside = (walls["line"] < 4) & (walls["line"] + walls["width"] > 0) & (dl > 0)
        ok = (walls["line"] >= 0) & (walls["line"] + walls["width"] <= 4) & (((walls["layer"] == 0) & (walls["height"] >= 5)) | ((walls["layer"] == 2) & (walls["height"] >= 3)))
        odd = walls[inside & ~ok]
        add("R.2.C", "Walls have one of the two standard heights and stay in the grid", "fail" if len(odd) else "pass", [(float(w["time"]), "Non-standard wall") for w in odd])
    else:
        x = [(t, "More than two dodges within a second") for t in busy_dodges(walls)] + [(t, f"{1000 * g:.0f} ms to change sides") for t, g in dodges(walls) if g < 0.249]
        add("R8", "At most two dodges a second and 250 ms to move", "warn" if x else "pass", x)
    x = [(float(sec(arcs["beat"][k])), "Arc: " + y) for k, y in bad_arcs(arcs, notes) if ss or "no note" in y]
    add(ref("R.2.E", "R6"), "Arcs join notes" + (" and don't overlap the same hand" if ss else ""), ("fail" if ss else "warn") if x else "pass", x)

    beats = max(float(lv["beat"](last) - lv["beat"](first)), 1.0)
    if ss:
        busy = np.concatenate([[first], lights[(lights >= first) & (lights <= last)], [last]])
        gap = np.diff(busy)
        x = [(float(busy[k]), f"No lights for {gap[k]:.0f} s") for k in np.flatnonzero(gap > 8)]
        add("R.6.A", "Lights all through the map", "fail" if len(lights) < 20 else "warn" if x else "pass", x, note=f"{len(lights) / beats:.1f} events a beat")
    else:
        add("R10", "At least one light event a beat on average", "pass" if len(lights) >= beats else "fail", note=f"{len(lights) / beats:.1f} a beat")
    if len(bombs):
        i = np.searchsorted(lights, bt, "right") - 1
        dark = [float(t) for t, k in zip(bt, i) if not len(lights) or k < 0 or t - lights[k] > 5]
        add(ref("R.2.D", "R5.B (2022)"), "Bombs are lit", "warn" if dark else "pass", [(t, "No light event in the 5 s before this bomb") for t in dark])
    return got


def hidden(notes, lv):
    lo, hi = checks.VIS.get(lv["name"], checks.VIS["ExpertPlus"])
    half = checks.half_jump(lv["njs"], lv["bpm"], lv.get("njs_offset", 0.0)) if lv["njs"] else 0.5
    hi, t, out = min(hi, half), notes["time"], {}
    for f in np.flatnonzero((notes["layer"] == 1) & ((notes["line"] == 1) | (notes["line"] == 2))):
        a, b = np.searchsorted(t, [t[f] + lo, t[f] + hi])
        for j in range(a, b):
            if (notes["line"][j] <= 1) == (notes["line"][f] == 1) and (notes["line"][j], notes["layer"][j]) != (0, 2):
                out.setdefault(j, f"Behind a note {1000 * (t[j] - t[f]):.0f} ms earlier")
    return [(float(t[j]), x) for j, x in out.items()]


# difficulties together

def sps(notes, sw=None):
    """Swings per second the way ScoreSaber counts: both hands together over the played part."""
    sw = sw or checks.swings(notes)
    return (len(sw[0]) + len(sw[1])) / max(float(np.ptp(notes["time"])), 1.0)


def spread(site, levels, seconds):
    """Rules about the whole set. `levels` are (label, swings per second, stars)."""
    out = []
    if site == "scoresaber":
        by = sorted(levels, key=lambda x: -x[1])
        low, top = by[-1][1], by[0][1]
        limit = 3.2 if seconds < 120 else 4.2 if seconds < 240 else None
        if seconds >= 360:
            out.append(_rule("Spread", "Songs of 6 minutes or more need no lower difficulty", "pass"))
        elif limit is None:
            ok = top < 5.2 or len(by) > 1
            out.append(_rule("Spread", "A lower difficulty when the top one has 5.2 swings a second or more", "pass" if ok else "fail", note=f"{top:.2f} swings a second"))
        else:
            ok = low < limit or low <= 0.4 * top
            out.append(_rule("Spread", f"Easiest difficulty under {limit:.1f} swings a second", "pass" if ok else "fail",
                             note=f"{by[-1][0]} has {low:.2f}" + ("" if ok else ", add an easier one")))
        if len(by) > 1 and (seconds < 240 or seconds < 360 and top >= 5.2):
            steps = [(a[0], b[0], 100 * (1 - b[1] / a[1])) for a, b in zip(by, by[1:])]
            bad = [x for x in steps if not 9.995 <= x[2] <= 40.005]
            out.append(_rule("Spread", "Each step down has 10 to 40% fewer swings a second", "fail" if bad else "pass",
                             note=", ".join(f"{a} to {b} {p:.0f}%" for a, b, p in steps)))
    else:
        rank = {n: i for i, n in enumerate(("Easy", "Normal", "Hard", "Expert", "Expert+"))}
        by = sorted((x for x in levels if x[2]), key=lambda x: rank.get(x[0], 9))
        bad = [f"{a[0]} {a[2]:.1f}★ above {b[0]} {b[2]:.1f}★" for a, b in zip(by, by[1:]) if a[2] > b[2] + 0.5]
        out.append(_rule("R11.H", "Difficulties get harder in order", "fail" if bad else "pass", note=", ".join(bad)))
    return out


STARS_SPS = ([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.5], [0.9, 1.4, 2.1, 3.0, 3.7, 4.3, 4.9, 5.5, 6.1, 6.7, 7.2, 7.8])  # middle ranked map


def usual_sps(stars):
    return float(np.interp(stars, *STARS_SPS))


def add_lower(stars, seconds):
    """Adds the easier difficulties ScoreSaber asks for at this length, judging swings a second by what the stars usually have."""
    stars = sorted({float(s) for s in stars}, reverse=True)
    if seconds >= 360 or seconds >= 240 and usual_sps(stars[0]) < 5.2:
        return stars
    to_stars = lambda v: round(float(np.interp(v, STARS_SPS[1], STARS_SPS[0])) * 4) / 4
    want = None if seconds >= 240 else (3.2 if seconds < 120 else 4.2) * 0.9
    out = [stars[0]]
    rest = stars[1:]
    while len(out) < 5:
        now = usual_sps(out[-1])
        if rest and usual_sps(rest[0]) >= 0.65 * now:
            out.append(rest.pop(0))
        elif rest or (want is None and len(out) < 2) or (want is not None and now >= want):
            goal = usual_sps(rest[0]) if rest else min(want or now, 0.78 * now)
            n = max(1, int(np.ceil(np.log(max(goal, 0.1) / now) / np.log(0.7) - 1e-6)))
            out.append(to_stars(now * (max(goal, 0.1) / now) ** (1 / n) if n > 1 or not rest else np.sqrt(now * goal)))
        else:
            break
    return out


# names

TAG = re.compile(r"\s*([(\[][^()\[\]]*(?:remix|cover|ver\.?|version|edit|mix|bootleg|tv size|feat\.?|ft\.?)[^()\[\]]*[)\]]|\s(?:feat\.|ft\.)\s.+)\s*$", re.I)


def names(title):
    """Song name and sub name: remix, cover, length and featured-artist tags belong in the sub name on both sites."""
    tags = []
    while (m := TAG.search(title)) and m.start() > 0:
        tags.insert(0, m[1].strip())
        title = title[:m.start()].rstrip()
    return title, " ".join(tags)


# whole map files

def light_beats(z, info, meta):
    """Beats of every light event, in any map version."""
    from bsgen import beatmap
    d = beatmap._json(z, meta["filename"])
    group = lambda src: [e.get("b", 0) for k, v in src.items() if k.endswith("EventBoxGroups") and k != "vfxEventBoxGroups" for e in v]
    if "_events" in d or "_notes" in d:
        return sorted(e["_time"] for e in d.get("_events", []) if e.get("_type") not in (100, 14, 15))
    out = [e.get("b", 0) for e in d.get("basicBeatmapEvents", [])] + group(d)
    if str(d.get("version", "")).startswith("4"):
        raw = beatmap._json(z, "Info.dat")
        b = next((b for b in raw.get("difficultyBeatmaps", []) if b["beatmapDataFilename"] == meta["filename"]), {})
        if b.get("lightshowDataFilename"):
            s = beatmap._json(z, b["lightshowDataFilename"])
            out += [e.get("b", 0) for e in s.get("basicEvents", [])] + [e.get("b", 0) for e in s.get("eventBoxGroups", [])]
    return sorted(out)


def level(z, info, meta, d, seconds, parity, stars):
    """What `check` needs, from a difficulty that was read from a zip."""
    sec = lambda b: d.tempo.to_seconds(np.asarray(b, float))
    return dict(notes=np.sort(d.notes, order=["time", "color"]), bombs=np.sort(d.bombs, order="time"), walls=d.walls, arcs=d.arcs, chains=d.chains, sec=sec,
                beat=lambda t: float(d.tempo.to_beats(np.array([t], float))[0]), njs=d.njs, njs_offset=d.njs_offset, bpm=info.bpm, name=meta["difficulty"],
                version=d.version, stars=stars, seconds=seconds, lights=sec(light_beats(z, info, meta)), parity=parity)


def verdict(rules):
    return {s: sum(r["state"] == s for r in rules) for s in ("pass", "warn", "fail")}

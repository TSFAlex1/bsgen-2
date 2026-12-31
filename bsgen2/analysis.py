"""Reads a map the way a mapper or a playtester would and turns it into numbers the app can draw."""
import functools
import json
import re
import zipfile
from pathlib import Path

import numpy as np

from bsgen import beatmap, checks, labeler, rating

from . import meaning, ranked, shelf

NORMS = Path(__file__).with_name("norms.json")
SHORT = {"Easy": "Easy", "Normal": "Normal", "Hard": "Hard", "Expert": "Expert", "ExpertPlus": "Expert+"}
STAR_BANDS = np.array([0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12.5, 20])


def swings_of(notes):
    """[(time, hand, first note, number of notes)] in order, a slider or stack being one swing."""
    sw = checks.swings(notes)
    out = [(float(notes["time"][s[0]]), h, s[0], len(s)) for h in (0, 1) for s in sw[h]]
    return sorted(out)


def parity(notes, bombs, sw=None):
    """Swing direction tracking per hand. Returns where a hand has to reset (cut the same way twice in a row)."""
    sw = sw or checks.swings(notes)
    down = {0: {1, 6, 7}, 1: {1, 6, 7}}
    up = {0, 4, 5}
    out = []
    for h in (0, 1):
        face = None
        prev = None
        for s in sw[h]:
            t = float(notes["time"][s[0]])
            d = next((int(notes["cut_dir"][i]) for i in s if notes["cut_dir"][i] != 8), 8)
            want = True if d in down[h] else False if d in up else None
            nxt = (not face) if face is not None else True
            if want is None:
                now = nxt
            else:
                now = want
                if face is not None and want == face:
                    gap = t - prev
                    near = bombs[(bombs["time"] > prev) & (bombs["time"] <= t + 1e-3)] if len(bombs) else bombs
                    lanes = {int(notes["line"][i]) for i in s}
                    helped = bool(len(near)) and meaning.cue(near["layer"].astype(int) * 4 + near["line"], h, face, lanes) > 0
                    out.append(dict(time=t, hand=h, gap=round(gap, 3), bomb=helped,
                                    kind="reset" if helped or gap > 0.6 else "double directional"))
            face, prev = now, t
    return sorted(out, key=lambda r: r["time"])


def series(times, end, step=2.0, window=4.0):
    at = np.arange(0, max(end, step) + step, step)
    lo, hi = np.searchsorted(times, at - window / 2), np.searchsorted(times, at + window / 2)
    return (hi - lo) / window


def swing_stats(notes, sw):
    dist, speed, angle = [], [], []
    ang = np.array([90.0, 270.0, 180.0, 0.0, 135.0, 45.0, 225.0, 315.0, np.nan])
    for h in (0, 1):
        f = np.array([s[0] for s in sw[h]], int)
        if len(f) < 2:
            continue
        n = notes[f]
        dt = np.maximum(np.diff(n["time"]), 1e-3)
        dist += np.hypot(np.diff(n["line"].astype(float)), np.diff(n["layer"].astype(float))).tolist()
        speed += (30 / dt).tolist()
        a = ang[np.clip(n["cut_dir"], 0, 8)]
        turn = np.abs((a[1:] - a[:-1] + 180) % 360 - 180)
        angle += (180 - turn[~np.isnan(turn)]).tolist()
    return np.array(dist), np.array(speed), np.array(angle)


def measure(notes, bombs, walls, njs, bpm, difficulty="ExpertPlus", accents=None, njs_offset=0.0):
    """The numbers compared with human maps of the same stars. `notes` need times."""
    notes = np.sort(notes, order=["time", "color"])
    sw = checks.swings(notes)
    span = max(float(np.ptp(notes["time"])), 1.0)
    dist, speed, angle = swing_stats(notes, sw)
    hits = np.unique(np.round(notes["time"], 3))
    c = checks.all_checks(notes, bombs, walls_end(walls, bpm), difficulty, njs, bpm, 60 / bpm, njs_offset)
    n = len(notes)
    par = parity(notes, bombs, sw)
    peak = series(notes["time"], notes["time"].max(), 1.0, 8.0).max()
    row = notes["layer"]
    m = dict(nps=n / span, hps=len(hits) / span, peak_nps=float(peak), doubles=c["double_share"],
             swing_speed=float(np.percentile(speed, 95)) if len(speed) else 0.0,
             travel=float(dist.mean()) if len(dist) else 0.0,
             angle_change=float(angle.mean()) if len(angle) else 0.0,
             dots=float(np.mean(notes["cut_dir"] == 8)), top_row=float(np.mean(row == 2)), middle_row=float(np.mean(row == 1)),
             crossed=float(np.mean(((notes["color"] == 0) & (notes["line"] >= 2)) | ((notes["color"] == 1) & (notes["line"] <= 1)))),
             diagonals=float(np.mean((notes["cut_dir"] >= 4) & (notes["cut_dir"] < 8))),
             sideways=float(np.mean((notes["cut_dir"] == 2) | (notes["cut_dir"] == 3))),
             left_share=float(np.mean(notes["color"] == 0)),
             doubles_dir=100 * sum(p["kind"] != "reset" for p in par) / n,
             resets=100 * sum(p["kind"] == "reset" for p in par) / n,
             hidden=100 * (c["vision_same"] + c["vision_other"]) / n,
             hitbox=100 * (c["hitbox_path"] + c["hitbox_stair"] + c["hitbox_inline"] + c["handclap"]) / n,
             wrist=100 * (c["wrist_error"] + c["wrist_warn"]) / n,
             bombs=len(bombs) / span * 60, walls=len(walls) / span * 60)
    if accents is not None and len(accents):
        from bsgen import rhythm
        m["on_sound"] = rhythm.on_sound(hits, accents)
    return {k: round(float(v), 4) for k, v in m.items()}, par, sw


def walls_end(walls, bpm):
    from numpy.lib import recfunctions
    if "end" in walls.dtype.names:
        return walls
    return recfunctions.append_fields(walls, "end", walls["time"] + walls["duration"] * 60 / bpm, usemask=False)


LABELS = dict(nps="Notes per second", hps="Hits per second", peak_nps="Peak NPS (8 s)", doubles="Doubles",
              swing_speed="Fast swing speed (95%, eBPM)", travel="Hand travel (lanes)", angle_change="Angle change (°)",
              dots="Dot notes", top_row="Top row", middle_row="Middle row", crossed="Crossed notes", diagonals="Diagonal cuts",
              sideways="Sideways cuts", left_share="Left hand share", doubles_dir="Double directionals / 100", resets="Resets / 100",
              hidden="Hidden notes / 100", hitbox="Hitbox risks / 100", wrist="Wrist strain / 100", bombs="Bombs / min", walls="Walls / min",
              on_sound="Hits on a sound")
PERCENT = {"doubles", "dots", "top_row", "middle_row", "crossed", "diagonals", "sideways", "left_share", "on_sound"}


@functools.lru_cache(1)
def norms():
    return json.loads(NORMS.read_text()) if NORMS.exists() else {"bands": [], "metrics": {}}


def against_people(m, stars):
    """Each number next to the middle 80% of human maps in the same star band."""
    nm = norms()
    if not nm["bands"] or stars is None:
        return [dict(key=k, label=LABELS[k], value=v, percent=k in PERCENT) for k, v in m.items() if k in LABELS]
    b = int(np.clip(np.searchsorted(nm["bands"], stars, "right") - 1, 0, len(nm["bands"]) - 2))
    out = []
    for k, v in m.items():
        if k not in LABELS:
            continue
        q = nm["metrics"].get(k, [None] * 99)[b] if k in nm["metrics"] else None
        r = dict(key=k, label=LABELS[k], value=v, percent=k in PERCENT)
        if q:
            r.update(p10=q[0], p50=q[1], p90=q[2], ok=bool(q[0] - 1e-6 <= v <= q[2] + 1e-6))
        out.append(r)
    return out


def human_score(rows):
    """Share of the measured numbers inside the human range, in percent."""
    r = [x["ok"] for x in rows if "ok" in x]
    return round(100 * float(np.mean(r))) if r else None


def problems(notes, bombs, njs):
    """Things a playtester would point at, with the time to jump to."""
    out = []
    for r in meaning.readings(notes, bombs):
        hand, gap = "Left" if r["hand"] == 0 else "Right", f"{r['gap']:.2f} s"
        kind, level, text = (("ignored bombs", "warn", f"Bombs tell the {hand.lower()} hand to reset, but the next cut goes on as usual") if not r["reset"]
                             else ("reset", "info", f"{hand} hand resets where bombs show it, {gap} apart") if r["cue"]
                             else ("surprise reset", "warn", f"{hand} hand has to cut the same way twice, {gap} apart, and no bombs show it"))
        if r["cue"] or r["gap"] < meaning.BREAK:
            out.append(dict(time=round(r["time"], 3), kind=kind, hand="LR"[r["hand"]], level=level, text=text))
    t, line, layer, color, d = (notes[k] for k in ("time", "line", "layer", "color", "cut_dir"))
    lim = 1.425 / max(njs, 1.0)
    for i in range(len(notes)):
        j = i - 1
        while j >= 0 and t[i] - t[j] <= lim:
            if t[i] - t[j] > 1e-3 and color[i] != color[j] and line[i] == line[j] and layer[i] == layer[j]:
                out.append(dict(time=round(float(t[i]), 3), kind="stacked hitbox", hand="LR"[color[i]], level="warn",
                                text=f"Sits right behind the other hand's note, {1000 * (t[i] - t[j]):.0f} ms later"))
                break
            j -= 1
    for a in np.flatnonzero((color == 0) & (d != 8)):
        for b in np.flatnonzero((np.abs(t - t[a]) <= 0.01) & (color == 1)):
            if checks.clap(line[a], layer[a], d[a], line[b], layer[b], d[b]):
                out.append(dict(time=round(float(t[a]), 3), kind="handclap", hand="LR", level="error", text="The two sabers meet head on"))
                break
    for b in bombs:
        near = np.abs(t - b["time"]) < 0.12
        if np.any(near & (line == b["line"]) & (layer == b["layer"])):
            out.append(dict(time=round(float(b["time"]), 3), kind="bomb on note", hand="", level="error", text="A bomb shares a note's spot"))
    return sorted(out, key=lambda x: x["time"])


def _arr(a):
    return [round(float(x), 3) for x in a]


def report(path, wave=True):
    """Everything the map page shows, for one map zip."""
    path = Path(path)
    side = path.with_suffix("") / "details.json"
    details = json.loads(side.read_text()) if side.exists() else {}
    lv_by = {lv["difficulty"]: lv for lv in details.get("levels", [])}
    out = dict(name=path.stem, details={k: v for k, v in details.items() if k != "levels"}, levels=[])
    with beatmap.open_map(path) as z:
        info = beatmap.read_info(z)
        out.update(title=info.song_name, artist=info.song_author, mapper=info.mapper, bpm=round(info.bpm, 3))
        y, sr = beatmap.read_audio(z, info)
        dur = len(y) / sr
        out["seconds"] = round(dur, 2)
        from bsgen import rhythm, sample
        logmel, fps = sample.song_mel(y, sr)
        acc = rhythm.accents(logmel, fps)
        if wave:
            k = 1400
            hop = max(len(y) // k, 1)
            peak = np.abs(y[:hop * (len(y) // hop)]).reshape(-1, hop).max(1)
            out["wave"] = _arr(peak / max(peak.max(), 1e-6))
            lm = np.asarray(logmel, np.float32)
            b = lambda a, c: (10 ** (lm[:, a:c] / 10)).sum(1)
            pos = np.linspace(0, len(lm), 361).astype(int)
            bands = np.stack([[np.sqrt(e[i:max(j, i + 1)].mean()) for i, j in zip(pos, pos[1:])] for e in (b(0, 10), b(10, 40), b(40, 80))])
            out["bands"] = [_arr(r / max(r.max(), 1e-9)) for r in bands]
        from . import modes, redo
        raw = json.loads(z.read(beatmap._member(z, "Info.dat")).decode("utf-8-sig"))
        made = modes.here(raw)
        out["modes"] = [dict(name=m, label=t, there=m in made, mine=made.get(m, True), levels=[x["difficulty"] for x in info.difficulties if x["characteristic"] == m]) for m, t in modes.MODES.items()]
        out["changeable"], out["undo"] = "_difficultyBeatmapSets" in raw, len(redo.steps_back(path))
        for meta in info.difficulties:
            if meta["characteristic"] != "Standard":
                continue
            d = beatmap.read_difficulty(z, info, "Standard", meta["difficulty"])
            notes = d.notes[labeler.order(d.notes)]
            notes = np.sort(notes, order=["time", "color"])
            if len(notes) < 2:
                continue
            m, par, sw = measure(notes, d.bombs, d.walls, d.njs, info.bpm, meta["difficulty"], acc, d.njs_offset)
            est = rating.estimate(notes, d.njs, notes["time"])
            mine = lv_by.get(meta["difficulty"], {})
            rows = against_people(m, est[0] if est else None)
            end = float(notes["time"].max())
            lv = ranked.level(z, info, meta, d, dur, par, est[0] if est else None)
            lv["notes"] = notes
            hands = [notes[notes["color"] == h] for h in (0, 1)]
            starts = np.array([s[0] for s in swings_of(notes)])
            walls = walls_end(d.walls, info.bpm)
            _, speed, angle = swing_stats(notes, sw)
            sec = d.tempo.to_seconds
            half = checks.half_jump(d.njs, info.bpm, d.njs_offset) if d.njs else 0.5
            out["levels"].append(dict(
                name=meta["difficulty"], label=SHORT.get(meta["difficulty"], meta["difficulty"]), njs=d.njs, njs_offset=round(d.njs_offset, 3),
                reaction=round(1000 * half), jump=round(2 * half * d.njs, 1), stars=round(est[0], 2) if est else None,
                tech=round(est[1], 2) if est else None, passing=round(est[2], 2) if est else None, asked=mine.get("asked"),
                counts=dict(notes=len(notes), swings=len(starts), bombs=len(d.bombs), walls=len(d.walls), arcs=d.n_arcs, chains=d.n_chains),
                metrics=rows, score=human_score(rows), problems=problems(notes, d.bombs, d.njs), critic=mine.get("critic") or [],
                rules={s: ranked.check(s, lv) for s in ranked.SITES}, fixes=mine.get("fixes") or [], sps=round(ranked.sps(notes, sw), 3),
                density=[_arr(series(h["time"], end)) for h in hands], step=2.0,
                grid=[[[int(np.sum((h["line"] == x) & (h["layer"] == yy))) for x in range(4)] for yy in range(3)] for h in hands],
                cuts=[[int(np.sum(h["cut_dir"] == k)) for k in range(9)] for h in hands],
                speed=[int(v) for v in np.histogram(speed, np.arange(0, 420, 20))[0]],
                angles=[int(v) for v in np.histogram(angle, [0, 22.5, 67.5, 112.5, 157.5, 181])[0]],
                notes=[[round(float(n["time"]), 4), int(n["line"]), int(n["layer"]), int(n["color"]), int(n["cut_dir"])] for n in notes],
                bombs=[[round(float(b["time"]), 4), int(b["line"]), int(b["layer"])] for b in d.bombs],
                walls=[[round(float(w["time"]), 4), round(float(sec(w["beat"] + w["duration"]) - sec(w["beat"])), 4), int(w["line"]),
                        int(w["layer"]), int(w["width"]), int(w["height"])] for w in walls],
                arcs=[[round(float(sec(a["beat"])), 4), int(a["line"]), int(a["layer"]), int(a["dir"]), round(float(sec(a["tail_beat"])), 4),
                       int(a["tail_line"]), int(a["tail_layer"]), int(a["tail_dir"]), int(a["color"])] for a in d.arcs],
                chains=[[round(float(sec(c["beat"])), 4), int(c["line"]), int(c["layer"]), int(c["dir"]), round(float(sec(c["tail_beat"])), 4),
                         int(c["tail_line"]), int(c["tail_layer"]), int(c["slices"]), int(c["color"])] for c in d.chains]))
            if "beats" not in out:
                nb = int(d.tempo.to_beats(np.array([dur]))[0])
                out["beats"] = _arr(sec(np.arange(0, nb + 1, dtype=float)))
    out["levels"].sort(key=lambda lv: lv["stars"] or 0)
    if out["levels"]:
        both = [(lv["label"], lv["sps"], lv["stars"]) for lv in out["levels"]]
        out["ranked"] = {s: dict(name=v["name"], url=v["url"], set=ranked.spread(s, both, dur), by_hand=ranked.BY_HAND[s]) for s, v in ranked.SITES.items()}
        out["ranked_note"] = ranked.AI_NOTE
    return out


def summary(path):
    """The few facts a library card needs, without decoding the audio."""
    path = Path(path)
    side = path.with_suffix("") / "details.json"
    details = json.loads(side.read_text()) if side.exists() else {}
    with zipfile.ZipFile(path) as z:
        info = beatmap.read_info(z)
    return dict(name=path.stem, title=re.sub(r" \(AI map\)$", "", info.song_name), artist=info.song_author, bpm=round(info.bpm, 3),
                seconds=details.get("seconds"), made=path.stat().st_mtime, size=path.stat().st_size, seed=details.get("seed"),
                levels=[dict(name=d["difficulty"], mode=d["characteristic"], label=SHORT.get(d["difficulty"], d["difficulty"]), njs=d["njs"],
                             est=next((x["est"] for x in details.get("levels", []) if x["difficulty"] == d["difficulty"]), None))
                        for d in info.difficulties],
                replays={k: p.name for k, p in shelf.replays_of(path).items()})

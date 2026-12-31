"""One Saber, No Arrows, 90° and 360° versions of a finished map.

They are made from the Standard difficulties by rules, not by a model: the rhythm and shape stay, and each version keeps what makes it playable.

- One Saber: one hand takes over the hits it can reach in time, the strongest first. Every cut follows the last one, so it never has to reset.
- No Arrows: every note can be cut any way.
- 90° and 360°: the lanes turn with the way the notes swing. Never where bombs, a wall, an arc or a chain would end up across two directions.
"""
import functools
import io
import json
import zipfile
from pathlib import Path

import numpy as np

from bsgen import beatmap, export

MODES = {"OneSaber": "One Saber", "NoArrows": "No Arrows", "90Degree": "90°", "360Degree": "360°"}
MADE = "made from the Standard map by bsgen 2's rules"
STAGE = "GlassDesertEnvironment"  # the only stage the game has for maps that turn
LIGHTS = dict(v2=("_events",), v3=("basicBeatmapEvents", "colorBoostBeatmapEvents", "lightColorEventBoxGroups", "lightRotationEventBoxGroups",
                                   "lightTranslationEventBoxGroups", "vfxEventBoxGroups", "_fxEventsCollection", "basicEventTypesWithKeywords", "useNormalEventsAsCompatibleEvents", "bpmEvents"))

FORE, BACK = (1, 2, 6, 7), (0, 3, 4, 5)  # the right hand's cuts going down and coming back up, as in meaning.py
WAY = {0: (0, 1), 1: (0, -1), 2: (-1, 0), 3: (1, 0), 4: (-.7, .7), 5: (.7, .7), 6: (-.7, -.7), 7: (.7, -.7), 8: (0, 0)}
BREAK = 2.0  # seconds after which a hand starts afresh


# zips

def unpack(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def pack(path, files):
    """Writes the zip in one go, and the same files in the folder next to it if there is one."""
    path = Path(path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            z.writestr(n, data)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(buf.getvalue())
    tmp.replace(path)
    side = path.with_suffix("")
    if side.is_dir():
        for n, data in files.items():
            if n.endswith(".dat") and "/" not in n:
                (side / n).write_bytes(data)
        for old in side.glob("*.dat"):
            if old.name not in files:
                old.unlink()


def info_of(files):
    name = next((n for n in files if n.lower().rsplit("/", 1)[-1] == "info.dat"), None)
    d = json.loads(files[name].decode("utf-8-sig")) if name else {}
    if "_difficultyBeatmapSets" not in d:
        raise ValueError("This map is in the game's newest file format, which can't be changed here yet.")
    return name, d


def dumped(d):
    return json.dumps(d, ensure_ascii=False).encode()


def level_file(source, notes, bombs, walls, arcs, chains, turns=()):
    """A difficulty file with these objects and the lights and tempo of `source`. `turns`: [(beat, degrees)]."""
    v2 = str(source.get("version") or source.get("_version") or "2").startswith("2")
    if v2 and not len(chains) and all((w["layer"] == 0 and w["height"] >= 3) or (w["layer"] == 2 and w["height"] == 3) for w in walls):
        out = export._difficulty(notes, bombs, walls, arcs, (), (), "v2")
        out["_events"] = sorted([e for e in source.get("_events", []) if e.get("_type") not in (14, 15)]
                                + [dict(_time=round(float(b), 5), _type=14, _value={-30: 2, -15: 3, 15: 4, 30: 5}[int(r)], _floatValue=1.0) for b, r in turns], key=lambda e: e["_time"])
        return out
    out = export.v3_difficulty(notes, bombs, walls, arcs, (), (), chains)
    if v2:
        out["bpmEvents"] = [dict(b=e["_time"], m=e.get("_floatValue", 0)) for e in source.get("_events", []) if e.get("_type") == 100]
        out["basicBeatmapEvents"] = [dict(b=e["_time"], et=e["_type"], i=e.get("_value", 0), f=e.get("_floatValue", 1.0)) for e in source.get("_events", []) if e.get("_type") not in (14, 15, 100)]
    else:
        out.update({k: source[k] for k in LIGHTS["v3"] if k in source})
    out["rotationEvents"] = [dict(b=round(float(b), 5), e=0, r=float(r)) for b, r in turns]
    return out


# the modes

def moments(notes, near=0.05):
    """Indexes of the notes that are cut at the same time, one list for each time."""
    out = []
    for i in np.argsort(notes["time"], kind="stable"):
        if out and notes["time"][i] - notes["time"][out[-1][0]] <= near:
            out[-1].append(int(i))
        else:
            out.append([int(i)])
    return out


def one_hand_gap(notes):
    """Seconds one hand needs between two cuts, by what each hand of this map is asked to do."""
    gaps = []
    for h in (0, 1):
        t = np.unique(notes["time"][notes["color"] == h])
        g = np.diff(t)
        gaps += list(g[(g > 0.09) & (g < 1.0)])
    return max(float(np.percentile(gaps, 30)) if gaps else 0.4, 0.16)


def in_wall(walls, beat):
    """The 12 places a wall covers at a beat."""
    out = np.zeros(12, bool)
    for w in walls[(walls["beat"] <= beat + 0.1) & (walls["beat"] + walls["duration"] >= beat - 0.1)]:
        for y in range(max(int(w["layer"]), 0), min(int(w["layer"] + w["height"]), 3)):
            for x in range(max(int(w["line"]), 0), min(int(w["line"] + w["width"]), 4)):
                out[4 * y + x] = True
    return out


def one_saber(d):
    notes = d.notes
    if len(notes) < 2:
        return notes[:0]
    gap, groups = one_hand_gap(notes), moments(notes)
    t = np.array([notes["time"][g[0]] for g in groups])
    beat = np.array([notes["beat"][g[0]] for g in groups])
    part = np.abs(beat[:, None] * np.array([1, 2, 4]) - np.round(beat[:, None] * np.array([1, 2, 4]))) < 0.02
    worth = np.where(part[:, 0], 1.0, np.where(part[:, 1], 0.6, np.where(part[:, 2], 0.3, 0.0)))
    worth += [2.0 * (len(set(notes["color"][g])) == 2) + 0.2 * (1 in notes["color"][g]) for g in groups]
    kept = []
    for i in sorted(range(len(groups)), key=lambda i: (-worth[i], t[i])):
        k = np.searchsorted(kept, i)
        if (k == 0 or t[i] - t[kept[k - 1]] >= gap - 1e-6) and (k == len(kept) or t[kept[k]] - t[i] >= gap - 1e-6):
            kept.insert(k, i)
    # going down and up in turn, drawn from how cuts follow each other in One Saber maps by people, near where the note was
    rng = np.random.default_rng(int(np.abs(t).sum() * 1000) % 2 ** 32)
    x, y, way = np.arange(12) % 4, np.arange(12) // 4, np.array([WAY[k] for k in range(9)])
    turns, moves, first = _follow()
    ways, total, options, down = [np.array(FORE), np.array(BACK)], None, [], True
    for n, i in enumerate(kept):
        fresh = n == 0 or t[i] - t[kept[n - 1]] >= BREAK
        down = True if fresh else not down
        src = next((j for j in groups[i] if notes["color"][j] == 1), groups[i][0])
        c, k = (a.ravel() for a in np.meshgrid(np.arange(12), ways[0 if down else 1], indexing="ij"))
        like = -0.35 * np.hypot(x[c] - notes["line"][src], y[c] - notes["layer"][src])
        if (sd := int(notes["cut_dir"][src])) != 8:
            like -= 0.5 * (1 - np.abs(way[k] @ way[sd]) / max(np.linalg.norm(way[sd]) ** 2, 1e-9))  # its slant
        like -= 50.0 * in_wall(d.walls, beat[i])[c]
        if total is None:
            step = None
            total = like + first[c]
        else:
            pc, pk = options[-1][:2]
            step = turns[pk[:, None], pc[:, None], k] + moves[pc[:, None], k, c]
            if fresh:
                step = 0.3 * step
            else:
                step -= 60.0 * (way[pk] @ way[k].T > 0.01)  # never the same way twice
            all_ = total[:, None] + step
            total = like + np.logaddexp.reduce(all_, 0)
        options.append((c, k, step, total))
    out = notes[[groups[i][0] for i in kept]].copy()
    at = None
    for n in range(len(kept) - 1, -1, -1):
        c, k, _, seen = options[n]
        w = seen if at is None else seen + options[n + 1][2][:, at]
        w = np.exp(1.15 * (w - w.max()))
        at = int(rng.choice(len(w), p=w / w.sum()))
        out["line"][n], out["layer"][n], out["cut_dir"][n] = x[c[at]], y[c[at]], k[at]
    out["color"], out["angle"] = 1, 0
    return out


@functools.lru_cache(None)
def _follow():
    """(log odds of a direction after a direction and place, of a place after a place with a direction, of a place on its own)"""
    with np.load(Path(__file__).with_name("onesaber.npz")) as z:
        turns, moves = z["turns"].astype(float), z["moves"].astype(float)
    first = moves.sum((0, 1)) + 1
    turns += 8 * turns.sum(1, keepdims=True) / max(turns.sum(1).max(), 1) + 0.05
    moves += 4 * moves.sum(0, keepdims=True) / np.maximum(moves.sum((0, 2))[None, :, None], 1) + 0.02
    return np.log(turns / turns.sum(2, keepdims=True)), np.log(moves / moves.sum(2, keepdims=True)), np.log(first / first.sum())


TURN_BEATS = {"Easy": 4, "Normal": 4, "Hard": 2, "Expert": 2, "ExpertPlus": 2}  # people turn the lanes about every other beat


def turning(d, difficulty, limit):
    """[(beat, degrees)] for lanes that turn at most `limit` to either side."""
    notes, out, at, last = d.notes, [], 0, (-1e9, -1e9)
    held = [(a["beat"], a["tail_beat"]) for a in (*d.arcs, *d.chains)]
    held += [(w["beat"] - 1, w["beat"] + w["duration"] + 1) for w in d.walls]
    held = np.array(held, float).reshape(-1, 2)
    for g in moments(notes):
        b, t = float(notes["beat"][g[0]]), float(notes["time"][g[0]])
        if b - last[0] < TURN_BEATS.get(difficulty, 4) - 1e-6 or t - last[1] < 0.6:
            continue
        side = float(np.mean([(notes["line"][j] - 1.5) + 1.5 * WAY[int(notes["cut_dir"][j])][0] for j in g]))
        if abs(side) < 0.75 or np.any((held[:, 0] < b) & (held[:, 1] >= b)) or np.any(np.abs(d.bombs["time"] - t) < 0.4):
            continue
        step = (30 if limit > 45 and abs(side) >= 2 and t - last[1] > 1.2 else 15) * int(np.sign(side))
        if abs(at + step) > limit:
            continue
        at += step
        out.append((b, step))
        last = (b, t)
    return out


def version(d, source, mode, difficulty):
    none = lambda a: a[:0]
    if mode == "NoArrows":
        notes = d.notes.copy()
        notes["cut_dir"], notes["angle"] = 8, 0
        return level_file(source, notes, d.bombs, d.walls, none(d.arcs), none(d.chains))
    if mode == "OneSaber":
        return level_file(source, one_saber(d), none(d.bombs), d.walls, none(d.arcs), none(d.chains))
    return level_file(source, d.notes, d.bombs, d.walls, d.arcs, d.chains, turning(d, difficulty, 45 if mode == "90Degree" else 180))


def here(info):
    """{mode: whether it was made here} of a map's Info.dat."""
    out = {}
    for s in info.get("_difficultyBeatmapSets", []):
        if s["_beatmapCharacteristicName"] in MODES:
            out[s["_beatmapCharacteristicName"]] = all(MADE in str((b.get("_customData") or {}).get("_information")) for b in s["_difficultyBeatmaps"])
    return out


def put(path, modes, log=lambda m: None):
    """Gives a map exactly these extra modes. Ones a person made are never touched. Those that stay are made again, since Standard may have changed."""
    if unknown := set(modes) - set(MODES):
        raise ValueError(f"There is no game mode called {', '.join(sorted(unknown))}.")
    files = unpack(path)
    name, info = info_of(files)
    root = name[:-len("Info.dat")]
    was = here(info)
    sets = [s for s in info["_difficultyBeatmapSets"] if not was.get(s["_beatmapCharacteristicName"])]
    for s in info["_difficultyBeatmapSets"]:
        if was.get(s["_beatmapCharacteristicName"]):
            for b in s["_difficultyBeatmaps"]:
                files.pop(root + b["_beatmapFilename"], None)
    todo = [m for m in MODES if m in modes and was.get(m) is not False]
    standard = next((s for s in sets if s["_beatmapCharacteristicName"] == "Standard"), None)
    if todo and not standard:
        raise ValueError("Other modes are made from the Standard difficulties, and this map has none.")
    with beatmap.open_map(path) as z:
        parsed = beatmap.read_info(z)
        read = {b["_difficulty"]: beatmap.read_difficulty(z, parsed, "Standard", b["_difficulty"]) for b in standard["_difficultyBeatmaps"]} if todo else {}
        texts = {b["_difficulty"]: json.loads(z.read(beatmap._member(z, b["_beatmapFilename"])).decode("utf-8-sig")) for b in standard["_difficultyBeatmaps"]} if todo else {}
    for m in todo:
        maps = []
        for b in standard["_difficultyBeatmaps"]:
            n = b["_difficulty"]
            if not len(read[n].notes):
                continue
            file = f"{n}{m}.dat"
            files[root + file] = dumped(version(read[n], texts[n], m, n))
            label = (b.get("_customData") or {}).get("_difficultyLabel")
            maps.append(dict(b, _beatmapFilename=file, _customData={**({"_difficultyLabel": label} if label and m == "NoArrows" else {}), "_information": [f"{MODES[m]}, {MADE}."]}))
        sets.append(dict(_beatmapCharacteristicName=m, _difficultyBeatmaps=maps))
    if todo:
        log(f"game modes: {', '.join(MODES[m] for m in todo)} added")
    if any(m.endswith("Degree") for m in todo):
        info["_allDirectionsEnvironmentName"] = STAGE
    files[name] = dumped(dict(info, _difficultyBeatmapSets=sets))
    pack(path, files)
    return path

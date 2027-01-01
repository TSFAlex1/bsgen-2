"""Writes one part of a finished map again. What is outside the part keeps every note, and so do the lights.

The map model reads the eight beats before the part and goes on from there, as it does between phrases when it makes a map. Where the new part
meets the old one, a cut of the new part goes if the hand would have to reset for it.
"""
import contextlib
import hashlib
import io
import json
import shutil
import time
import zipfile
from pathlib import Path

import numpy as np

from bsgen import beatmap

from . import meaning, modes, paths

SHORTEST, LONGEST = 1.0, 120.0  # seconds
KEPT = 10  # how many steps back there are for a map


def undo_folder(path):
    return paths.HOME / "undo" / Path(path).stem


def sha(path):
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def steps_back(path):
    """The earlier states of this map, oldest first. None if something else wrote the zip since, such as another map that got the same name."""
    f = undo_folder(path)
    now = f / "now"
    if not now.exists() or now.read_text() != sha(path):
        return []
    return sorted(f.glob("*.zip"), key=lambda p: int(p.stem))


@contextlib.contextmanager
def change(path):
    """Whatever changes the map inside this can be taken back. If it fails, the map is as it was."""
    path = Path(path)
    f, side = undo_folder(path), path.with_suffix("") / "details.json"
    old = steps_back(path)
    if not old:
        shutil.rmtree(f, ignore_errors=True)
        f.mkdir(parents=True)
    kept = f / f"{int(old[-1].stem) + 1 if old else 1}.zip"
    shutil.copyfile(path, kept)
    if side.exists():
        shutil.copyfile(side, kept.with_suffix(".json"))
    try:
        yield
    except BaseException:
        back(path, kept)
        raise
    (f / "now").write_text(sha(path))
    for p in steps_back(path)[:-KEPT]:
        p.unlink()
        p.with_suffix(".json").unlink(missing_ok=True)


def back(path, kept):
    modes.pack(path, modes.unpack(kept))
    if (j := kept.with_suffix(".json")).exists():
        shutil.copyfile(j, Path(path).with_suffix("") / "details.json")
        j.unlink()
    kept.unlink()
    (undo_folder(path) / "now").write_text(sha(path))


def undo(path):
    """Takes the last change back. Returns the difficulties whose notes are different now."""
    old = steps_back(path)
    if not old:
        raise ValueError("There is nothing to take back.")
    now, was = modes.unpack(path), modes.unpack(old[-1])
    back(path, old[-1])
    return changed(now, was)


BIGGEST = 500_000_000  # bytes unpacked


def replace(path, data, log=lambda m: None):
    """Takes a map back from the editor. Returns the Standard difficulties whose notes, bombs, walls, arcs or chains are different now."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if len(z.infolist()) > 500 or sum(i.file_size for i in z.infolist()) > BIGGEST:
                raise ValueError("That's too big for a map.")
            if any(n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/") or ":" in n for n in z.namelist()):
                raise ValueError("That zip has files outside its own folder.")
            new, info = played(z), beatmap.read_info(z)
            beatmap._member(z, info.audio_file)
            files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    except (zipfile.BadZipFile, beatmap.MapError, KeyError, ValueError) as e:
        raise ValueError(f"The edited map couldn't be read, so yours is as it was. {e}") from None
    if not new:
        raise ValueError("The edited map has no Standard difficulty left, so yours is as it was.")
    with beatmap.open_map(path) as z:
        old = played(z)
    levels = [n for n in new | old if new.get(n) != old.get(n)]
    side = Path(path).with_suffix("") / "details.json"
    with change(path):
        extra = [m for m, made in modes.here(modes.info_of(modes.unpack(path))[1]).items() if made] if levels and old else []
        modes.pack(path, files)
        if extra:
            modes.put(path, extra, log)
        if side.exists() and levels:
            details = json.loads(side.read_text(encoding="utf-8"))
            from bsgen import rating
            with beatmap.open_map(path) as z:
                info = beatmap.read_info(z)
                for lv in details.get("levels", []):
                    if lv["difficulty"] in levels and lv["difficulty"] in new:
                        d = beatmap.read_difficulty(z, info, "Standard", lv["difficulty"])
                        est = rating.estimate(d.notes, d.njs, d.notes["time"]) if len(d.notes) > 20 else None
                        lv["est"] = est and round(est[0], 1)
            details.setdefault("edits", []).append(dict(levels=levels, at=round(time.time())))
            side.write_text(json.dumps(details), encoding="utf-8")
    return levels


def played(z):
    """{Standard difficulty: what there is to play in it}, to tell whether two versions of a map differ for a player."""
    info, out = beatmap.read_info(z), {}
    for m in info.difficulties:
        if m["characteristic"].lower() != "standard":
            continue
        d = beatmap.read_difficulty(z, info, "Standard", m["difficulty"])
        rows = [sorted(tuple(round(float(v), 3) for k, v in zip(x.dtype.names, r) if k != "time") for r in x) for x in (d.notes, d.bombs, d.walls, d.arcs, d.chains)]
        out[m["difficulty"]] = (rows, float(d.njs or 0))
    return out


def switch(path, want, log=lambda m: None):
    """Gives a map these extra game modes, and takes away others that were made here."""
    with change(path):
        modes.put(path, want, log)


def changed(a, b):
    return [n for n, f in beatmap_levels(b).items() if a.get(f) != b.get(f)]


def beatmap_levels(files):
    """{difficulty: member of the zip} of the Standard difficulties."""
    name, info = modes.info_of(files)
    root = name[:-len("Info.dat")]
    return {b["_difficulty"]: root + b["_beatmapFilename"] for s in info["_difficultyBeatmapSets"] if s["_beatmapCharacteristicName"] == "Standard" for b in s["_difficultyBeatmaps"]}


def join(notes, new, arcs, chains, bombs, fresh):
    """Takes out what makes a hand reset by surprise in the new part or where it ends. `new`: which notes were just written, `fresh` which bombs.
    Returns the parts and how many notes went."""
    lost = 0
    while True:
        bad = next((r for r in meaning.readings(notes, bombs) if (r["reset"] and not r["cue"] and r["gap"] < meaning.BREAK and (new[r["prev"]] or new[r["next"]]))
                    or (not r["reset"] and any(fresh[int(k)] for k in r["bombs"]))), None)
        if bad is None:
            return notes, new, arcs, chains, bombs, lost
        if not bad["reset"]:
            out = [int(k) for k in bad["bombs"] if fresh[int(k)]]
            bombs, fresh = np.delete(bombs, out), np.delete(fresh, out)
            continue
        at = notes["time"][bad["next"] if new[bad["next"]] else bad["prev"]]
        out = np.flatnonzero(new & (notes["color"] == bad["hand"]) & (np.abs(notes["time"] - at) < 0.07))
        gone = notes[out]
        arcs, chains = meaning._without(arcs, gone, True), meaning._without(chains, gone, False)
        notes, new, lost = np.delete(notes, out), np.delete(new, out), lost + len(out)


def rewrite(path, difficulty, start, end, model, rhythm="keep", variety=1.0, drafts=4, seed=None, dev="cpu", log=print, progress=None, check=lambda: None, spots=False, follow=None):
    """Maps `start` to `end` (seconds) of one Standard difficulty again. `rhythm`: "keep" the hits, or write a "new" one.
    `spots`: only its weak spots, wherever they are (see mend.py). `follow`: the sound a new rhythm is written on (see follow.py), or what the map followed."""
    import torch

    from bsgen import hub, labeler, pattern, rating, sample, songstars, tokens
    from bsgen import rhythm as rhythms
    from bsgen.tokens import CONTEXT, TICKS, WINDOW

    from . import mend, playtest, ranked, style, taste
    from .data.prepare import swings_for
    path = Path(path)
    files = modes.unpack(path)
    levels = beatmap_levels(files)
    if difficulty not in levels:
        raise ValueError("This map has no such Standard difficulty.")
    side = path.with_suffix("") / "details.json"
    details = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
    past = details.get("settings", {})
    mine = next((lv for lv in details.get("levels", []) if lv["difficulty"] == difficulty), {})
    with beatmap.open_map(path) as z:
        info = beatmap.read_info(z)
        d = beatmap.read_difficulty(z, info, "Standard", difficulty)
        source = json.loads(files[levels[difficulty]].decode("utf-8-sig"))
        y, sr = beatmap.read_audio(z, info)
    if np.any((d.notes["line"] < 0) | (d.notes["line"] > 3) | (d.notes["layer"] < 0) | (d.notes["layer"] > 2) | (d.notes["cut_dir"] > 8)) or b"ustomData" in files[levels[difficulty]].replace(b'"customData":{}', b""):
        raise ValueError("This difficulty uses mods, which would be lost. Only plain maps can be rewritten.")
    seconds = len(y) / sr
    if spots:
        start, end, rhythm = 0.0, seconds, "keep"
    start, end = max(float(start), 0.0), min(float(end), seconds)
    if not end - start >= SHORTEST:
        raise ValueError("Pick a part of at least a second.")
    if end - start > LONGEST and not spots:
        raise ValueError("Pick a part of at most two minutes.")
    seed = int(np.random.default_rng().integers(1_000_000)) if seed is None else int(seed)
    log(f"looking for weak spots in {difficulty}, seed {seed}" if spots else f"rewriting {start:.1f}-{end:.1f} s of {difficulty}, seed {seed}")
    # everything on a grid whose beat 0 is on a beat of the song
    d.notes = d.notes[labeler.order(d.notes)]
    offset = beatmap.grid_offset(d.notes["beat"])[0] if len(d.notes) else 0.0
    sec = lambda b: d.tempo.to_seconds(b) + info.song_offset
    beat = lambda s: float(d.tempo.to_beats(np.array([max(s - info.song_offset, 0.0)]))[0]) - offset
    n_beats = int(beat(seconds))
    grid_times = sec(np.arange(0, n_beats + 16, dtype=float) + offset)
    a, b = max(int(np.floor(beat(start) + 1e-3)), 1), min(int(np.ceil(beat(end) - 1e-3)), n_beats - 2)
    if b <= a:
        raise ValueError("Nothing can be mapped there.")
    logmel, fps = sample.song_mel(y, sr)
    owner, swings, swing_beat = swings_for(d.notes, d.bombs, offset) if len(d.notes) > 1 else (np.zeros(len(d.notes), int) - 1, np.zeros(0, [("hand", "i1"), ("forehand", "?")]), np.zeros(0))
    ev = tokens.add_chains(tokens.events(d.notes, owner, swings, swing_beat, offset, d.bombs, d.walls, d.arcs), d.chains, offset)[0]
    est = rating.estimate(d.notes, d.njs, d.notes["time"]) if len(d.notes) > 20 else None
    stars = float(mine.get("asked") or (est[0] if est else 6.0))
    ticks = np.unique(np.round((d.notes["beat"] - offset) * TICKS).astype(np.int64))
    there = (ticks >= a * TICKS) & (ticks < b * TICKS)
    if rhythm == "new" or there.sum() < 3:
        check()
        rmodel = rhythms.loaded(hub.rhythm_model(), dev)
        heard = logmel
        sound = follow or past.get("follow")
        if sound:
            from . import follow as sounds
            heard = sounds.listen(sound, logmel, fps, y, sr, dev, log, check)
        got = rhythms.best_of(rmodel, heard, fps, grid_times, 0.0, n_beats, stars, 4, dev=dev, gen=torch.Generator(device=dev).manual_seed(seed), wanted=stars)
        ticks = np.unique(np.concatenate([ticks[~there], got[(got >= a * TICKS) & (got < b * TICKS)]]))
        log(f"rhythm: {there.sum()} hits before, {np.sum((ticks >= a * TICKS) & (ticks < b * TICKS))} now")
    objects = (tokens.OBJ_WALLS if len(d.walls) else 0) | (tokens.OBJ_BOMBS if len(d.bombs) else 0) | (tokens.OBJ_ARCS if len(d.arcs) else 0)
    styles = {k: float(w or 1) for k, _, w in (p.partition("=") for p in (past.get("style") or "").split(",") if p)} or None
    told, leaning, _ = style.steering(past.get("mapper"), getattr(model, "mappers", ()), past.get("mapper_strength", 1.0), fetch=False)
    hooks = tuple(x for x in (leaning, taste.hook(past.get("taste", 0.0))) if x)
    controls = dict(njs=d.njs or None, objects=objects, mapper=told,
                    amounts=dict(chains=2 if len(d.chains) else 0))
    plan = (0, None)
    if getattr(model, "pattern", False):
        plan = pattern.make_plan(pattern.load_plan(hub.pattern_plan()), ticks, grid_times, 0.0, stars, logmel, fps, songstars.features(logmel, fps),
                                 rng=np.random.default_rng(seed), styles=styles)
    temp, top_p = sample.map_sampling(stars)
    tester = playtest.Picker(grid_times, 0.0, d.njs or 18.0, stars)
    strict = None if past.get("surprise_resets") else meaning.Strict(float(np.median(np.diff(grid_times))) / TICKS)
    gen, rng = torch.Generator(device=dev).manual_seed(seed), np.random.default_rng(seed)

    def write(before, at, to, judge, turn=0):
        """Beats `at` to `to`, at most 32 of them, after the events before."""
        return sample.generate(model, logmel, fps, grid_times, 0.0, to + 2, stars, 1.5, min(temp * variety, 1.4), top_p, dev=dev, candidates=drafts,
                               judge=judge, controls=controls, styles=styles, max_loop=16, dry=1.0, xtc=0.3, turn=2.5, times=ticks, pattern=plan, repeat=4.0,
                               copy_notes=0.0, gen=gen, rng=rng, floor=sample.xtc_floor(stars), top=sample.top_bias(stars), fast=stars, strict=strict, hooks=hooks, begin=(before, at - CONTEXT))[0]
    if spots:
        all_, parts, gone, left = mend.mend(ev, write, grid_times, 0.0, d.njs or 18.0, n_beats, bool(strict), check=check, progress=progress and (lambda i, n: progress(difficulty, i, n)))
        log(mend.said(parts, gone, left))
        if not parts:
            return dict(seed=seed, notes=len(d.notes), spots=0, left=left)
    else:
        before, at, parts = ev[ev["tick"] < a * TICKS], a, [(a, b)]
        while at < b:
            check()
            out = write(before, at, min(b, at + WINDOW), tester)
            before = out[out["tick"] < b * TICKS]
            at += WINDOW
            if progress:
                progress(difficulty, min(at, b) - a, b - a)
        all_ = np.concatenate([before, ev[ev["tick"] >= b * TICKS]])
    some = lambda f: np.logical_or.reduce([f(x + offset - 1e-3, y + offset - 1e-3) for x, y in parts])
    inside = lambda x, k="beat": some(lambda lo, hi: (x[k] >= lo) & (x[k] < hi))
    apart = lambda x: ~some(lambda lo, hi: (x["tail_beat"] >= lo) & (x["beat"] < hi))
    fresh = all_[np.logical_or.reduce([(all_["tick"] >= x * TICKS) & (all_["tick"] < y * TICKS) for x, y in parts])]
    bombs, walls, _ = tokens.to_objects(fresh, offset)
    for x, y in parts:
        here = (walls["beat"] >= x + offset - 1e-3) & (walls["beat"] < y + offset - 1e-3)
        walls["duration"][here] = np.minimum(walls["duration"][here], y + offset - 1e-3 - walls["beat"][here])
    arcs = tokens.to_objects(all_, offset)[2]
    arcs = arcs[inside(arcs, "tail_beat")]
    chains = tokens.to_chains(fresh, offset, d.tempo.to_seconds, bombs, walls, seed) if len(d.chains) else d.chains[:0]
    added = np.zeros(int(np.sum(fresh["kind"] == tokens.NOTE)), d.notes.dtype)
    got = tokens.to_notes(fresh, offset)
    for k in got.dtype.names:
        if k in added.dtype.names:
            added[k] = got[k]
    added["time"], bombs["time"], walls["time"] = sec(added["beat"]), sec(bombs["beat"]), sec(walls["beat"])

    def merge(old, new, away):
        x = np.concatenate([old[away], new.astype(old.dtype)])
        is_new = np.r_[np.zeros(away.sum(), bool), np.ones(len(new), bool)]
        o = np.argsort(x["beat"], kind="stable")
        return x[o], is_new[o]
    notes, new = merge(d.notes, added, ~inside(d.notes))
    bombs, new_b = merge(d.bombs, bombs, ~inside(d.bombs))
    walls = merge(d.walls, walls, ~inside(d.walls))[0]
    arcs = merge(d.arcs, arcs, apart(d.arcs))[0]
    chains = merge(d.chains, chains, apart(d.chains))[0]
    lost = 0
    if strict:
        notes, new, arcs, chains, bombs, lost = join(notes, new, arcs, chains, bombs, new_b)
    if lost:
        log(f"resets: {lost} notes left out where a hand would reset by surprise")
    fixes = []
    if details.get("ranked"):
        notes, bombs, walls, arcs, chains, fixes = ranked.repair(details["ranked"], notes, bombs, walls, arcs, chains, d.tempo.to_seconds, d.njs, seconds)
        if fixes:
            log("ranked rules: " + ", ".join(fixes))
    if len(notes) < 2:
        raise ValueError("Nothing came out of it. Try a longer part, or another time.")
    check()
    extra = [m for m, made in modes.here(modes.info_of(files)[1]).items() if made]
    files[levels[difficulty]] = modes.dumped(modes.level_file(source, notes, bombs, walls, arcs, chains))
    est = rating.estimate(notes, d.njs, sec(notes["beat"]))
    with change(path):
        modes.pack(path, files)
        if extra:
            modes.put(path, extra, log)
        if side.exists():
            details = json.loads(side.read_text(encoding="utf-8"))
            for lv in details.get("levels", []):
                if lv["difficulty"] == difficulty:
                    lv["est"], lv["fixes"] = est and round(est[0], 1), list(dict.fromkeys((lv.get("fixes") or []) + fixes))
            details.setdefault("rewrites", []).append(dict(difficulty=difficulty, start=round(start, 2), end=round(end, 2), rhythm=rhythm, **(dict(spots=len(parts)) if spots else {}), seed=seed, at=round(time.time())))
            side.write_text(json.dumps(details), encoding="utf-8")
    log(f"{difficulty}: {int(new.sum())} notes written where {int(inside(d.notes).sum())} were" + (f", now about {est[0]:.1f}★" if est else ""))
    return dict(seed=seed, notes=len(notes), spots=len(parts), left=left) if spots else path

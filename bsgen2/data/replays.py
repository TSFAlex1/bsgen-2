"""Gets replays of real people playing the maps here from BeatLeader, for training the model that plays finished maps.

    python -m bsgen2.data.replays --replays 800

Of every replay only the movements of head and hands are kept, 60 times a second, with how good the play was. No names or ids are stored.
Which plays count is set by FILTERS. They also hold for replays that are here already: those that don't fit stay on disk, unused.
"""
import argparse
import json
import os
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import numpy as np

from bsgen import bsor
from bsgen.player import DIM, HZ, OBJECT_DTYPE, F, P

from .. import live, pace, paths
from . import catalog, sets

SCORES = "https://api.beatleader.com/v3/scores/{}/{}/Standard/modifiers/global/page?page={}&count=12"
PAGE = 12
CUT = 0.985  # share of the notes
APART = 0.35  # seconds between questions to BeatLeader, which allows about five a second
LONGEST_GAP = 0.1  # seconds without a frame; the player paused or the game hung
SHORTEST = 20  # seconds
PLAYED = np.dtype([("start", "i8"), ("frames", "i4"), ("t0", "f8"), ("map", "i4"), ("height", "f4"), ("njs", "f4"), ("acc", "f4"), ("val", "?")])
FILTERS = [
    catalog.span("accuracy", "Accuracy in %", 70, 100, .5, 90, 100, "Plays with less show more mistakes, plays with more show the cleanest swings.") | dict(group="play"),
    dict(key="slips", group="play", label="Mistakes, at most", type="number", min=0, max=10, step=.5, default=1, unit="%", help="Misses, bad cuts, bombs and walls, as a share of the notes."),
    dict(key="rank", group="play", label="Players", type="select", default="any", help="By their place on BeatLeader when the replay was downloaded.",
         options=catalog.opts({"any": "Everyone", "10000": "Top 10,000", "1000": "Top 1,000", "100": "Top 100"})),
    dict(key="pick", group="play", label="Which plays", type="select", default="best", help="All over shows more kinds of players. It takes longer, since more of each leaderboard is read.",
         options=catalog.opts({"best": "The best scores", "mixed": "From all over the leaderboard"})),
    dict(key="fc", group="play", label="Full combos only", type="switch", default=False, help="Nothing missed and nothing cut badly."),
    dict(key="per_level", group="play", label="Replays of one difficulty", type="number", min=1, max=10, step=1, default=2, unit="at most", help="Fewer means more different maps for the same number of replays."),
    dict(key="levels", group="map", label="Difficulties", type="tags", default=[], help="None picked means all five.", options=catalog.opts(catalog.LEVELS)),
    catalog.span("stars", "Stars", 0, 16, .5, 0, 16, "Of the difficulty that was played.") | dict(group="map"),
    dict(key="ranked", group="map", label="Ranked maps only", type="switch", default=False, help=""),
]
GROUPS = dict(play="The play", map="The map that was played")
OF_MAP = ("levels", "stars", "ranked")
_turn = threading.Lock()
_book = threading.Lock()
_next = [0.0]


class Unreachable(Exception):
    pass


def fetch(url, tries=4, slowly=False):
    for k in range(tries):
        if slowly:
            with _turn:
                time.sleep(max(_next[0] - time.time(), 0))
                _next[0] = time.time() + APART
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=catalog.AGENT), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            wait_for = e.headers.get("Retry-After", "") if e.code == 429 else ""
            err, pause = e, min(float(wait_for), 60) if wait_for.isdigit() else 2 ** (k + 1)
        except (OSError, ValueError) as e:
            err, pause = e, 2 ** (k + 1)
        if k < tries - 1:
            time.sleep(pause)
    raise Unreachable(f"{type(err).__name__}: {err}")


def check(given):
    return catalog.check(given or {}, FILTERS)


def wanted(data=paths.DATA):
    """The filters last asked for."""
    try:
        return check(json.loads((Path(data) / "replay_filters.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return check({})


def want(data, filters):
    Path(data).mkdir(parents=True, exist_ok=True)
    (Path(data) / "replay_filters.json").write_text(json.dumps(check(filters)), encoding="utf-8")


def passes(play, f):
    """Whether a play fits the filters. What isn't known about it (older downloads) only counts when it is asked for."""
    lo, hi = f["accuracy"]
    slips = play.get("slips")
    return (lo <= 100 * play["acc"] <= hi and (0.01 if slips is None else slips) <= f["slips"] / 100 + 1e-9 and (not f["fc"] or bool(play.get("fc")))
            and (f["rank"] == "any" or 0 < (play.get("rank") or 0) <= int(f["rank"])))


def of_map(row, f):
    return (not f["levels"] or row["name"] in f["levels"]) and f["stars"][0] <= row["stars"] <= f["stars"][1] and (not f["ranked"] or bool(row["ranked"]))


def order(plays, f):
    """The ones to take first: the best, or spread evenly from the best to the worst."""
    plays = sorted(plays, key=lambda p: -p["acc"])
    n = f["per_level"]
    if f["pick"] == "best" or len(plays) <= n:
        return plays
    first = list(dict.fromkeys(int(i) for i in np.linspace(0, len(plays) - 1, int(max(n, 2))).round()))
    return [plays[i] for i in first] + [p for i, p in enumerate(plays) if i not in first]


def worth(scores, notes, f=None):
    """The plays that are whole and fit: no modifiers, no pause, no more mistakes than allowed."""
    f, out = f or check({}), []
    for s in scores:
        play = dict(url=str(s.get("replay") or ""), acc=float(s.get("accuracy") or 0), fc=bool(s.get("fullCombo")), rank=int((s.get("player") or {}).get("rank") or 0),
                    slips=sum(int(s.get(k) or 0) for k in ("badCuts", "missedNotes", "bombCuts", "wallsHit")) / max(notes, 1))
        if play["url"] and not s.get("modifiers") and not s.get("pauses") and play["acc"] <= 1 and passes(play, f):
            out.append(play)
    return order(out, f)


def scores_of(row, f):
    """The first page of a leaderboard, and for plays from further down two more, somewhere in it (always the same ones)."""
    ask = lambda page: json.loads(fetch(SCORES.format(row["hash"], row["name"], page), slowly=True) or b"{}")
    got = ask(1)
    out, pages = got.get("data") or [], -(-int((got.get("metadata") or {}).get("total") or 0) // PAGE)
    if pages > 1 and (f["pick"] == "mixed" or f["accuracy"][1] < 100):
        rng = np.random.default_rng(zlib.crc32(f"{row['id']}_{row['name']}".encode()))
        for page in sorted({2 + int((pages - 1) * u) for u in (rng.random() / 2, 0.5 + rng.random() / 2)}):
            out = out + (ask(page).get("data") or [])
    return out


def steady(frames):
    """(movements 60 times a second, song time of the first) of the longest stretch without a gap, or None."""
    from scipy.spatial.transform import Rotation
    t = frames["time"].astype(np.float64)
    ok = np.isfinite(t) & np.isfinite(frames["pose"]).all((1, 2)) & (t >= 0) & (np.abs(frames["pose"][:, :, 3:]).sum((1, 2)) > 0)
    up = np.maximum.accumulate(np.where(ok, t, -1.0))
    ok[1:] &= t[1:] > up[:-1]
    t, pose = t[ok], frames["pose"][ok].astype(np.float64)
    if len(t) < 2:
        return None
    cuts = np.r_[0, np.flatnonzero(np.diff(t) > LONGEST_GAP) + 1, len(t)]
    k = int(np.argmax(t[cuts[1:] - 1] - t[cuts[:-1]]))
    t, pose = t[cuts[k]:cuts[k + 1]], pose[cuts[k]:cuts[k + 1]]
    n0, n1 = int(np.ceil(t[0] * HZ)), int(np.floor(t[-1] * HZ))
    if n1 - n0 < SHORTEST * HZ:
        return None
    at = np.arange(n0, n1 + 1) / HZ
    j = np.clip(np.searchsorted(t, at, "right") - 1, 0, len(t) - 2)
    u = np.clip((at - t[j]) / (t[j + 1] - t[j]), 0, 1)[:, None, None]
    a, b = pose[j], pose[j + 1].copy()
    b[..., 3:] *= np.where((a[..., 3:] * b[..., 3:]).sum(-1, keepdims=True) < 0, -1.0, 1.0)  # both signs are the same turn
    p = (1 - u) * a + u * b
    size = np.linalg.norm(p[..., 3:], axis=-1)
    if (size < 1e-6).any():
        return None
    r = Rotation.from_quat(p[..., 3:].reshape(-1, 4)).as_matrix().reshape(len(p), 3, 3, 3)
    return np.concatenate([p[..., :3], r[..., 0], r[..., 1]], -1).reshape(len(p), DIM).astype(np.float32), n0 / HZ


def height_of(rep, motion):
    h = float(rep.info["height"])
    if not 1.2 < h < 2.2:  # automatic height is saved as zero, so it is read off the head
        h = float(np.clip(np.median(motion[:, 1]) + 0.075, 1.3, 2.1))
    return h


def fits(rep, times):
    """Whether the replay is of this very map: its notes come when the map's do."""
    t = rep.notes["spawn_time"].astype(np.float64)
    t = t[np.isfinite(t)]
    if len(t) < 30 or not len(times):
        return False
    j = np.clip(np.searchsorted(times, t), 1, max(len(times) - 1, 1))
    near = np.minimum(np.abs(times[j - 1] - t), np.abs(times[np.minimum(j, len(times) - 1)] - t))
    return float(np.mean(near < 0.015)) > 0.95


def sane(motion):
    """People stay within reach and don't jump; lost tracking does."""
    hands = motion.reshape(len(motion), 3, 9)[:, 1:, :3]
    speed = np.linalg.norm(np.diff(hands, axis=0), axis=-1) * HZ
    return bool(np.abs(motion.reshape(len(motion), 3, 9)[..., :3]).max() < 4 and (speed > 25).sum() <= 2)


def hits(objects, motion, t0, height, njs, seconds=60, slips=0.0):
    """Whether these movements cut the notes by this app's own rules. Players who moved their room or changed their sabers' grip don't
    seem to, although their score says so, and would teach the model to miss."""
    from bsgen import botplay, judge
    m = botplay.from_song_start(motion, t0)[:int((max(objects["time"][0], t0) + seconds + 1) * HZ)]
    o = objects[(objects["time"] > t0 + 0.5) & (objects["time"] < len(m) / HZ - 0.5)]
    kinds = np.array([e[5] for e in judge.note_events(judge.Notes(o, njs), m, height)])
    return len(kinds) >= 20 and np.mean(kinds == 0) >= CUT - 2 * max(slips - 0.01, 0)  # mistakes come in bunches


def objects_of(row, dev="cpu", plan=True):
    """What there is to hit and to avoid in a downloaded map, as the model sees it."""
    from bsgen.botplay import swing_plan
    from bsgen.player import objects_from_map
    with np.load(row["file"]) as z:
        notes, bombs, walls, chains, bt = (z[f"{row['name']}.{k}"] for k in ("notes", "bombs", "walls", "chains", "beat_times"))
    seconds = lambda b: np.interp(np.asarray(b, float), np.arange(len(bt)), bt)
    return objects_from_map(notes, bombs, walls, bt, swing_plan(notes, dev, bombs) if plan else None, chains, seconds)


def get(row, folder, f=None, here=(), fitting=0):
    """Downloads replays of one difficulty until it has as many as are wanted; returns how many were good. `here`: the plays of it that are
    here already, as {number: accuracy}, of which so many are `fitting`."""
    f = f or check({})
    n, njs, objects, room = 0, float(row["njs"] or 16), None, int(f["per_level"]) - fitting
    here = dict(here)
    if room <= 0:
        return 0
    todo = [p for p in worth(scores_of(row, f), row["notes"], f) if all(abs(p["acc"] - a) > 1e-6 for a in here.values())]
    for play in todo[:2 * room]:
        if n >= room:
            break
        try:
            rep = bsor.read_bsor(fetch(play["url"]) or b"")
        except (ValueError, IndexError, OverflowError):  # struct and bsor errors: a damaged file
            continue
        except Exception as e:
            if isinstance(e, Unreachable):
                raise
            continue
        if objects is None:
            objects = objects_of(row, plan=False)
            times = np.unique(objects["time"][objects["kind"] <= 1])
        if rep.info["left_handed"] or not fits(rep, times) or (x := steady(rep.frames)) is None or not sane(x[0]):
            continue
        motion, t0 = x
        height = height_of(rep, motion)
        if not hits(objects, motion, t0, height, njs, slips=play["slips"]):
            continue
        k = max(here, default=-1) + 1
        tmp = folder / f".{row['id']}_{row['name']}_{k}.npz"
        np.savez(tmp, motion=motion.astype(np.float16), t0=t0, height=height, acc=play["acc"], njs=njs, slips=play["slips"], fc=play["fc"], rank=play["rank"])
        name = f"{row['id']}_{row['name']}_{k}"
        note(folder, [dict(f=name, sec=round(len(motion) / HZ, 1), **{x: play[x] for x in ("acc", "slips", "fc", "rank")})])
        tmp.replace(folder / f"{name}.npz")
        here[k] = play["acc"]
        n += 1
    return n


def note(folder, plays):
    """A list of all replays with what is known about each, so that nothing has to open them to count them."""
    with _book, open(Path(folder) / "plays.jsonl", "a", encoding="utf-8") as out:
        out.write("".join(json.dumps(p) + "\n" for p in plays))


def _look(p):
    """The same for a replay from before there was a list."""
    with np.load(p) as z:
        with z.zip.open("motion.npy") as m:
            np.lib.format.read_magic(m)
            shape = np.lib.format.read_array_header_1_0(m)[0]
        return dict(f=p.stem, sec=round(shape[0] / HZ, 1), acc=float(z["acc"]), slips=float(z["slips"]) if "slips" in z else None, fc=bool(z["fc"]) if "fc" in z else None,
                    rank=int(z["rank"]) if "rank" in z else None)


def listing(data=paths.DATA):
    """{file name without its end: what is known about the play} of all replays here."""
    folder, known = Path(data) / "replays", {}
    if not folder.exists():
        return {}
    try:
        for x in (folder / "plays.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(x)
                known[x["f"]] = x
            except (ValueError, KeyError, TypeError):  # half written when the power went
                pass
    except OSError:
        pass
    out, new = {}, []
    for p in sorted(folder.glob("[!.]*.npz")):
        if p.stem not in known:
            try:
                known[p.stem] = _look(p)
                new.append(known[p.stem])
            except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                continue
        out[p.stem] = known[p.stem]
    if new:
        note(folder, new)
    return out


def usable(data=paths.DATA, f=None, rows=None):
    """{id_difficulty: files of the replays to learn from}: of the maps in use, fitting the filters, no more of one difficulty than asked for."""
    f = f or wanted(data)
    rows = {f"{r['id']}_{r['name']}" for r in (rows_for(data) if rows is None else rows) if of_map(r, f)}
    out = {}
    for name, p in listing(data).items():
        if (k := name.rsplit("_", 1)[0]) in rows and passes(p, f):
            out.setdefault(k, []).append(p)
    return {k: [p["f"] for p in order(ps, f)[:int(f["per_level"])]] for k, ps in out.items()}


def _asked(f):
    """What is added to the names of asked difficulties, so that they are asked again once other plays are wanted."""
    mine, usual = ({k: v for k, v in x.items() if k not in OF_MAP} for x in (f, check({})))
    return "" if mine == usual else f"@{zlib.crc32(json.dumps(mine, sort_keys=True).encode()):08x}"


def rows_for(data, use=None):
    """The difficulties trained on and those held back, in a mixed but fixed order. `use`: as prepare.chosen gives it."""
    from .prepare import index
    hashes = {r["id"]: r["hash"] for r in index(data)}
    rows = [dict(r, hash=hashes[r["id"]], val=split == "val") for split in ("train", "val") for r in sets.diffs(data, split, use=use)]
    rng, seen, order = np.random.default_rng(0), {}, []
    for i in rng.permutation(len(rows)):
        seen[rows[i]["id"]] = turn = seen.get(rows[i]["id"], -1) + 1
        order.append((turn, len(order), int(i)))
    order = [rows[i] for *_, i in sorted(order)]
    val, train = [r for r in order if r["val"]], [r for r in order if not r["val"]]
    # every tenth is one held back, so that a small set has some too
    return [r for i in range(0, len(train), 9) for r in train[i:i + 9] + val[i // 9:i // 9 + 1]] + val[(len(train) + 8) // 9:]


def gather(data=paths.DATA, replays=800, log=print, workers=4, after=0.0):
    """Downloads until there are enough. Goes on where it stopped."""
    folder = Path(data) / "replays"
    folder.mkdir(parents=True, exist_ok=True)
    asked_file = folder / "asked.txt"
    asked = set(asked_file.read_text().split()) if asked_file.exists() else set()
    f, tag = wanted(data), _asked(wanted(data))
    rows = [r for r in rows_for(data) if of_map(r, f)]
    fit, here = usable(data, f, rows), {}
    for name, p in listing(data).items():
        k, n = name.rsplit("_", 1)
        here.setdefault(k, {})[int(n)] = p["acc"]
    have = sum(map(len, fit.values()))
    todo = iter([r for r in rows if f"{r['id']}_{r['name']}{tag}" not in asked])
    start, bad, count = have, 0, pace.Count("replays", max(replays, have), have, after)
    log(f"{have} of {replays} replays are here")
    with ThreadPoolExecutor(workers) as ex, open(asked_file, "a", encoding="utf-8") as done:
        running = {}
        while True:
            while len(running) < workers and have < replays and not live.over() and (r := next(todo, None)) is not None:
                k = f"{r['id']}_{r['name']}"
                running[ex.submit(get, r, folder, f, here.get(k, {}), len(fit.get(k, ())))] = r
            if not running:
                break
            for ran in wait(running, return_when=FIRST_COMPLETED).done:
                r = running.pop(ran)
                try:
                    n = ran.result()
                    bad = 0
                except Exception as e:
                    n, bad = 0, bad + 1
                    print(f"{r['id']}: {type(e).__name__}: {e}", flush=True)
                    if bad >= 5:
                        ex.shutdown(wait=False, cancel_futures=True)
                        if have - start < 20 and have < 40:
                            raise Unreachable("BeatLeader can't be reached right now. Try again later.") from None
                        log(f"BeatLeader stopped answering, so training goes on with {have} replays")
                        return have
                    continue
                done.write(f"{r['id']}_{r['name']}{tag}\n")
                done.flush()
                have += n
                count.at(min(have, replays))
                if n and have % 20 < n:
                    log(f"{have} of {replays} replays")
    count.done(min(have, replays))
    log(f"{have} replays to learn from")
    return have


def pack(data, out, dev="cpu", log=print):
    """Puts the replays of the maps in use into the files bsgen.player.MotionData reads; returns (to train on, held back)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = {f"{r['id']}_{r['name']}": r for r in rows_for(data)}
    files = {k: [Path(data) / "replays" / f"{x}.npz" for x in v] for k, v in usable(data, rows=list(rows.values())).items()}
    maps, objects, played, at, start = [], [], [], 0, 0
    with open(out / "motion.f16", "wb") as f:
        for k, ps in files.items():
            kept = []
            for p in ps:
                with np.load(p) as z:
                    m = z["motion"]
                    if len(m) > P + F + 2:
                        kept.append((m, float(z["t0"]), float(z["height"]), float(z["njs"]), float(z["acc"])))
            if not kept:
                continue
            o = objects_of(rows[k], dev)
            for m, t0, height, njs, acc in kept:
                f.write(m.tobytes())
                played.append((start, len(m), t0, len(maps), height, njs, acc, rows[k]["val"]))
                start += len(m)
            maps.append((at, len(o)))
            objects.append(o)
            at += len(o)
            if len(maps) % 200 == 0:
                log(f"read {len(maps)} of {len(files)} maps with replays")
    played = np.array(played, PLAYED)
    np.save(out / "replays.npy", played)
    np.save(out / "maps.npy", np.array(maps, [("start", "i8"), ("count", "i8")]))
    np.save(out / "objects.npy", np.concatenate(objects) if objects else np.zeros(0, OBJECT_DTYPE))
    return int((~played["val"]).sum()), int(played["val"].sum())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replays", type=int, default=800)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 4))
    ap.add_argument("--filters", type=json.loads, help="which plays, as JSON; those last used if left out")
    a = ap.parse_args()
    if a.filters is not None:
        want(a.data, a.filters)
    try:
        gather(a.data, a.replays, log=lambda m: print(m, flush=True), workers=a.workers)
    except Unreachable as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()

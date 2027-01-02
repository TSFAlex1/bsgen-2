"""Finds out whether a model trained here really writes better than the original, on songs it didn't learn from.

    python -m bsgen2.check            # the models trained on this computer
    python -m bsgen2.check --kinds map --songs 60

A model can get better at guessing a mapper's next note and still write worse songs by itself. So both versions write the same
songs, and what counts is how far each ends up from what the human did there. Only a model that comes out ahead is used by itself.
"""
import argparse
import json
import multiprocessing
import os
import tempfile
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from bsgen import hub
from bsgen.tokens import TICKS

from . import benchmark, meaning, pace, paths

# how much each of benchmark.traits varies between 969 human phrases from 326 training songs. Fixed, because a few test songs can happen to
# be all alike in one of them, which would make the tiniest difference there count for everything
SPREAD = dict(dots=0.0976, diagonals=0.171, sideways=0.0755, top_row=0.115, middle_row=0.0976, outer=0.0943, crossed=0.113, travel=0.319, turn=0.0806,
              repeat=0.0821, resets=0.0394)
FEWEST = 12  # songs; with fewer, luck decides
KINDS = ("rhythm", "map", "player")
NAMES = dict(rhythm="rhythm model", map="map model", player="replay model")
PLAY_SECONDS = 30


VERDICT, CHOOSING = ("test", "val"), ("tune", "val")


def songs_for(data, songs, longest=None, split=VERDICT):
    """One difficulty per song. The songs kept aside for testing are all newer than bsgen 1.5.3. Half of them ("tune") are for choosing
    between models and the other half ("test") only for the last word. Songs held back from training ("val") fill in when those are too few."""
    from .data import sets
    out, seen = [], set()
    for part in split:
        if len(out) >= FEWEST:
            break
        by = {}
        for r in sets.diffs(data, "val" if part == "val" else "test"):
            if part != "val" and part != ("tune" if zlib.crc32(str(r["song"]).encode()) % 2 else "test"):
                continue
            if r["song"] not in seen and (longest is None or r["n_beats"] <= longest):
                by.setdefault(r["song"], []).append(r)
        names = sorted(by)
        for k, i in enumerate(np.random.default_rng(11).permutation(len(names))):
            if len(out) < songs:
                rows = sorted(by[names[i]], key=lambda r: r["stars"])
                out.append(rows[k % len(rows)])
                seen.add(names[i])
    return out


def pool(device):
    # started fresh, because a forked process can't use the graphics card
    n = 1 if device.startswith("cuda") else max(min(os.cpu_count() or 2, 4), 1)
    return ProcessPoolExecutor(n, mp_context=multiprocessing.get_context("spawn"))


def rhythm_far(rows, versions, device, say, tick=lambda n: None):
    """How far each version's rhythm is from the human's, song by song: hits, gaps between them, density, repetition and loudness.
    `versions` is {name: weights, or None for the original}; the first one sets the scale."""
    got, names, seeds = {}, list(versions), (7, 8)  # every song twice, since luck in one draft is most of the difference
    todo = [(n, r, s) for r in rows for n in names for s in seeds]
    each = len(names) * len(seeds)
    with pool(device) as ex:
        for k, ((n, _, _), (i, _, m)) in enumerate(zip(todo, ex.map(benchmark.write_one, [(r, versions[n] and str(versions[n]), 8, None, device, s) for n, r, s in todo]))):
            if m:
                got.setdefault(i, {}).setdefault(n, []).append(m)
            tick((k + 1) / each)
            if (k + 1) % (10 * each) == 0:
                say(f"rhythm model: {(k + 1) // each} of {len(rows)} songs")
    songs = [{n: {k: np.mean([m[k] for m in ms]) for k in ms[0]} for n, ms in g.items()} for g in got.values() if all(g.get(n) for n in names)]
    keys = ("miss", "gaps", "density", "repeats", "loudness")
    table = {n: np.array([[1 - g[n]["match"] if k == "miss" else g[n][k] for k in keys] for g in songs]).reshape(-1, len(keys)) for n in names}
    usual = table[names[0]].mean(0) + 1e-6 if songs else 1
    return "Distance from the human", {n: np.sqrt(t / usual).mean(1) for n, t in table.items()}  # the root, so that one odd song doesn't decide


def apart(human, drafts):
    """How far a model's drafts are from what a person did in the same place: how far each is from the person's, less half of how far they are
    from each other. Without that second part, always writing the same average phrase would look best, and people don't do that."""
    d = np.array([[f[k] / SPREAD[k] for k in SPREAD] for f in drafts])
    h = np.array([human[k] / SPREAD[k] for k in SPREAD])
    n = len(d)
    each = np.abs(d[:, None] - d[None]).sum((0, 1)) / max(n * (n - 1), 1)
    return float(np.mean(np.abs(d - h).mean(0) - each / 2))


def against_rules(path, r):
    """How many patterns that BeatLeader and ScoreSaber don't allow, or that mean something else, there are in 1,000 swings of these drafts."""
    from .playtest import of_events
    with np.load(path) as z, np.load(r["file"]) as s:
        bt, n, bad = s[f"{r['name']}.beat_times"], 0, 0
        for i, (new0, _) in enumerate(z["bounds"]):
            fresh = float(np.interp(new0 / TICKS + r["offset"], np.arange(len(bt)), bt))
            for j in range(int(z["draws"])):
                notes, bombs = of_events(np.concatenate([z[f"prev{i}"], z[f"w{i}_{j}"]]), bt, r["offset"])
                found, swings = meaning.faults(notes, bombs, float(r["njs"] or 16))
                bad += sum(t >= fresh - 1e-3 for v in found.values() for t in v)
                n += swings * np.mean(notes["time"] >= fresh - 1e-3) if len(notes) else 0
    return 1000 * bad / max(n, 1)


def map_far(rows, versions, device, say, tick=lambda n: None, broken=None):
    """How far each version's drafts are from the human's phrase in the same place, by plain counts of directions, lanes, rows,
    travel and repeats. The critic has no say here: it knows the original model's habits, and marked a deliberately broken model up.
    `broken`, a dict, is filled with how many patterns against the rules each version wrote per 1,000 swings, song by song."""
    from .data import fakes
    from .train.critic import load_windows
    found, rules = {}, {}
    with tempfile.TemporaryDirectory() as t:
        for turn, (name, ckpt) in enumerate(versions.items()):
            folder = Path(t) / str(turn) / "fakes" / "check"
            folder.mkdir(parents=True)
            with pool(device) as ex:
                todo = [(r, folder / f"{r['id']}_{r['name']}.npz", dict(map_ckpt=str(ckpt or hub.base_map()), dev=device)) for r in rows]
                for k, (_, err) in enumerate(ex.map(fakes._work, todo)):
                    tick((k + 1 + turn * len(rows)) / len(versions))
                    if err:
                        print(err, flush=True)
                    if k % 5 == 4:
                        say(f"map model: {k + 1} of {len(rows)} songs by the {name} one")
            rules[name] = {r["id"]: against_rules(p, r) for r in rows if (p := folder / f"{r['id']}_{r['name']}.npz").exists()}
            found[name] = {i: [(benchmark.traits(g[0][0]), [benchmark.traits(f) for f in g[0][1]]) for g in gs]
                           for i, gs in load_windows(folder.parent.parent, "check", rows)}
    ids = sorted(set.intersection(*(set(f) for f in found.values())))
    far = lambda gs: np.mean([apart(h, fs) for h, fs in gs])
    if broken is not None:
        broken.update({n: np.array([v[i] for i in ids]) for n, v in rules.items()})
    return "Distance from the human's habits", {n: np.array([far(f[i]) for i in ids]) for n, f in found.items()}


def points_lost(events):
    """Percent of the highest score this play could have had."""
    from bsgen import judge
    best = judge.replay_score([(*e[:5], 0, e[6], e[7], 1.0, 1.0, 0.0, *e[11:]) for e in events])
    return 100 * (1 - judge.replay_score(events) / max(best, 1))


def play_far(rows, versions, device, say, tick=lambda n: None, seconds=PLAY_SECONDS):
    """Percent of the points each version loses on half a minute of human maps, playing with none of the help it gets in the app."""
    import torch

    from bsgen import botplay, judge
    from bsgen.player import play

    from .data import replays
    out = {n: [] for n in versions}
    models = {n: botplay.load_player(p or hub.base_player(), device) for n, p in versions.items()}
    for k, r in enumerate(rows):
        o, lost = replays.objects_of(r, device), {}
        notes = o["time"][o["kind"] <= 1]
        a = float(notes[int(np.random.default_rng(k).integers(0, max(np.searchsorted(notes, notes[-1] - seconds), 1)))])
        o = o[(o["time"] >= a) & (o["time"] < a + seconds)].copy()
        o["time"] -= a - 3
        o["end"] = np.minimum(o["end"] - (a - 3), seconds + 3)
        njs = float(r["njs"] or 16)
        for n, m in models.items():
            motion, t0 = play(m, o, 1.7, njs, seed=k, dev=device)
            motion = botplay.from_song_start(motion, t0)
            lost[n] = points_lost(judge.note_events(judge.Notes(o, njs), motion, botplay.BSOR_HEIGHT))
        for n, v in lost.items():
            out[n].append(v)
        tick(k + 1)
        if k % 5 == 4:
            say(f"replay model: {k + 1} of {len(rows)} songs")
    del models
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
    return "Points lost in percent", {n: np.array(v) for n, v in out.items()}


FAR = dict(rhythm=rhythm_far, map=map_far, player=play_far)


def looks():
    """How often this run checks one model at most. Every look is another chance to be lucky, so each has to clear a higher bar."""
    return max(float(os.environ.get("BSGEN2_LOOKS") or 1), 1.0)


def verdict(name, old, new):
    if len(old) < FEWEST:
        return dict(verdict="unsure", songs=len(old))
    sure = 100 - 5 / looks()
    change = benchmark.spread(new - old, sure=sure)
    word = "better" if change["high"] < 0 else "worse" if change["low"] > 0 else "same"
    return dict(verdict=word, songs=len(old), name=name, old=round(float(old.mean()), 4), new=round(float(new.mean()), 4), change=change, sure=round(sure, 2),
                closer=round(100 * (1 - float(new.mean()) / max(float(old.mean()), 1e-9)), 1))


GIVE = 0.03  # how much further from people's habits a model may be, as a part, when it breaks clearly fewer rules


def with_rules(got, old, new):
    """The verdict of a map model once the pattern rules count as well: clearly fewer broken ones make an otherwise equal model better, and clearly
    more take a win away."""
    if "change" not in got or len(old) != got["songs"]:
        return got
    change = benchmark.spread(new - old, sure=100 - 2.5 / looks())
    got = dict(got, rules=dict(old=round(float(old.mean()), 2), new=round(float(new.mean()), 2), change=change))
    if got["verdict"] == "same" and change["high"] < 0 and got["change"]["high"] < GIVE * got["old"]:
        got.update(verdict="better", by="rules")
    elif got["verdict"] == "better" and change["low"] > 0:
        got.update(verdict="same", by="rules")
    return got


def mixed(kind, path, share, out):
    """Weights that lie between the original's (0) and the trained ones (1)."""
    import torch

    from bsgen import sample

    from .train import common
    if kind == "rhythm":
        from .train import rhythm
        first = rhythm.with_detail(hub.base_rhythm()).state_dict()
    else:
        first = sample.read_checkpoint(hub.base(kind))["model"]
    new = torch.load(path, map_location="cpu", weights_only=False)
    for k, v in new["model"].items():
        if k in first and v.is_floating_point() and first[k].shape == v.shape:
            new["model"][k] = torch.lerp(first[k].float(), v.float(), share)
    common.save(out, **dict(new, mix=share))
    return out


MIXES = (0.2, 0.4, 0.7)  # besides the trained weights as they are


def tuned_on():
    """Songs to choose on."""
    return round(0.4 * pace.songs())


RULE_COST = 0.005  # what one broken rule in 1,000 swings adds to the distance when versions are compared


def best_mix(kind, data, device, say, tick=lambda n: None):
    """Training makes a model better at some things and lets it forget others, and weights between the two are often better than either.
    So a few mixtures and the trained model write new songs, and the closest one is kept. They have to be new: on songs like the ones it
    learned from, a fully trained rhythm model looked 20% closer to people than the original, and on newer songs it was 24% further off."""
    best = hub.trained(kind)
    rows = songs_for(data, tuned_on(), 500 if kind == "rhythm" else None, split=CHOOSING)
    if len(rows) < FEWEST:
        return
    say(f"Looking for the best mixture of the original and the trained {NAMES[kind]}")
    with tempfile.TemporaryDirectory(dir=best.parent) as t:
        files = {f"{round(100 * m)}% trained": mixed(kind, best, m, Path(t) / f"{round(100 * m)}.pt") for m in MIXES}
        broken = {}
        name, far = FAR[kind](rows, {"original": None, **files, "fully trained": best}, device, say, tick, **(dict(broken=broken) if kind == "map" else {}))
        far = {k: float(np.mean(v)) + RULE_COST * float(np.mean(broken.get(k, 0.0))) for k, v in far.items() if len(v)}
        if not far:
            return
        say(f"{name} on songs kept for choosing: " + ", ".join(f"{k} {v:.3f}" for k, v in far.items()))
        win = min((k for k in far if k != "original"), key=far.get)
        if win in files:
            os.replace(files[win], best)
        say(f"Using the {win} one" if win == "fully trained" else f"Using the mixture that is {win}")


SAYS = dict(better="does better than the original, so the app uses it from now on.",
            same="doesn't do clearly better than the original, so the app keeps using the original.",
            worse="does worse than the original, so the app keeps using the original.",
            unsure=f"can't be judged: that takes at least {FEWEST} test songs. Download more maps. Until then the app uses the original.")


def run(kinds=KINDS, songs=pace.CHECKED, data=paths.DATA, device=None, say=lambda m: print(m, flush=True), saved=None, missing=False):
    """Checks the models trained here, only those without a result yet if `missing`, or the one saved model with the id `saved`."""
    import torch

    from . import models
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    pace.checks()
    out = {}
    if saved:
        kinds = [models.card(saved)["kind"]]
        if kinds[0] not in KINDS:
            raise SystemExit("Only rhythm, map and replay models are checked against the original.")
    for turn, kind in enumerate(kinds):
        best = models.weights(saved) if saved else hub.trained(kind)
        if not best.exists() or missing and hub.checked(kind):
            continue
        stamp = hub.stamp(best)
        rows = songs_for(data, songs, 700 if kind == "rhythm" else None)
        say(f"Checking the {NAMES[kind]} on {len(rows)} songs it didn't learn from")
        later = [k for k in kinds[turn + 1:] if hub.trained(k).exists() and not (missing and hub.checked(k))]
        count = pace.Count(f"check_{kind}", len(rows), after=sum(pace.checking(k, songs) for k in later), device=device)
        got = dict(verdict="unsure", songs=len(rows))
        if len(rows) >= FEWEST:
            broken = {}
            name, far = FAR[kind](rows, dict(original=None, new=best), device, say, count.at, **(dict(broken=broken) if kind == "map" else {}))
            got = verdict(name, far["original"], far["new"])
            if broken:
                got = with_rules(got, broken["original"], broken["new"])
        count.done(len(rows))
        out[kind] = got
        if saved:
            models.write_card(models.where(saved), dict(models.card(saved), check=got))
        else:
            best.with_name("check.json").write_text(json.dumps(dict(got, stamp=stamp)))
        if "change" in got:
            c = got["change"]
            say(f"{got['name']}: {got['old']:.3f} before, {got['new']:.3f} now, change {c['mean']:+.3f} ({got['sure']:g}% interval {c['low']:+.3f} to {c['high']:+.3f}). Lower is better.")
        if "rules" in got:
            say(f"Patterns against the rules in 1,000 swings: {got['rules']['old']:.1f} before, {got['rules']['new']:.1f} now.")
        say(f"This {NAMES[kind]} is {got['verdict'] if got['verdict'] in ('better', 'worse') else 'not clearly better or worse'} next to the original."
            if saved and got["verdict"] != "unsure" else f"The {NAMES[kind]} trained here {SAYS[got['verdict']]}")
    return out


def after_training(out, kind, data, device, mix=True, say=lambda m: print(m, flush=True)):
    """The last thing a trainer does, when it trained the model the app would use."""
    if Path(out).resolve() != hub.trained(kind).parent.resolve() or not hub.trained(kind).exists():
        return
    import gc

    import torch
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    if hub.checked(kind):  # this training didn't get past the model that was here before
        return say(f"The {NAMES[kind]} did not improve this time, so nothing changes.")
    if mix:
        mark = hub.trained(kind).with_name("mixed.json")  # an interrupted test that goes on must not mix what is mixed already
        if not mark.exists() or json.loads(mark.read_text()) != hub.stamp(hub.trained(kind)):
            pace.checks()
            count = pace.Count(f"check_{kind}", tuned_on() * (len(MIXES) + 2) / 2, after=pace.checking(kind, pace.songs()), device=device)
            best_mix(kind, data, device, say, lambda n: count.at(n * (len(MIXES) + 2) / 2))
            mark.write_text(json.dumps(hub.stamp(hub.trained(kind))))
    run((kind,), songs=pace.songs(), data=data, device=device, say=say)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--kinds", nargs="+", choices=KINDS, default=KINDS)
    ap.add_argument("--songs", type=int, default=pace.CHECKED)
    ap.add_argument("--device")
    ap.add_argument("--saved", help="id of a model saved under Models")
    ap.add_argument("--missing", action="store_true", help="skip models that were checked already")
    a = ap.parse_args()
    t0 = time.time()
    if not run(a.kinds, a.songs, a.data, a.device, saved=a.saved, missing=a.missing):
        print("Nothing left to check." if a.missing else "Nothing to check yet. Train the rhythm or map model first.")
    print(f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()

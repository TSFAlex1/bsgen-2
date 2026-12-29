"""Finds out whether a model trained here really writes better than the original, on songs it didn't learn from.

    python -m bsgen2.check            # the rhythm and map models trained on this computer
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
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from bsgen import hub

from . import benchmark, pace, paths

# how much each of benchmark.traits varies between 969 human phrases from 326 training songs. Fixed, because a few test songs can happen to
# be all alike in one of them, which would make the tiniest difference there count for everything
SPREAD = dict(dots=0.0976, diagonals=0.171, sideways=0.0755, top_row=0.115, middle_row=0.0976, outer=0.0943, crossed=0.113, travel=0.319, turn=0.0806,
              repeat=0.0821, resets=0.0394)
FEWEST = 12  # songs; with fewer, luck decides
KINDS = ("rhythm", "map")
NAMES = dict(rhythm="rhythm model", map="map model")


def songs_for(data, songs, longest=None, split=("test", "val")):
    """One difficulty per song, from the songs kept aside for testing first and the ones held back from training after them."""
    from .data import sets
    out, seen = [], set()
    for part in split:
        by = {}
        for r in sets.diffs(data, part):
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


def rhythm_far(rows, new, device, say, tick=lambda n: None):
    """How far each version's rhythm is from the human's, song by song: hits, gaps between them, density, repetition and loudness."""
    got = {}
    with pool(device) as ex:
        for k, (i, mine, m) in enumerate(ex.map(benchmark.write_one, [(r, w, 8, None, device) for r in rows for w in (None, new)])):
            got.setdefault(i, {})[mine] = m
            tick((k + 1) / 2)
            if k % 10 == 9:
                say(f"rhythm model: {(k + 1) // 2} of {len(rows)} songs")
    pairs = [g for g in got.values() if g.get(False) and g.get(True)]
    keys = ("miss", "gaps", "density", "repeats", "loudness")
    table = lambda mine: np.array([[1 - g[mine]["match"] if k == "miss" else g[mine][k] for k in keys] for g in pairs]).reshape(-1, len(keys))
    old, mine = table(False), table(True)
    usual = old.mean(0) + 1e-6
    return "Distance from the human", (old / usual).mean(1), (mine / usual).mean(1)


def map_far(rows, new, device, say, tick=lambda n: None, old=None):
    """How far each version's drafts are from the human's phrase in the same place, by plain counts of directions, lanes, rows,
    travel and repeats. The critic has no say here: it knows the original model's habits, and marked a deliberately broken model up."""
    from .data import fakes
    from .train.critic import load_windows
    found = {}
    with tempfile.TemporaryDirectory() as t:
        for mine, ckpt in ((False, str(old or hub.base_map())), (True, str(new))):
            folder = Path(t) / str(mine) / "fakes" / "check"
            folder.mkdir(parents=True)
            with pool(device) as ex:
                todo = [(r, folder / f"{r['id']}_{r['name']}.npz", dict(map_ckpt=ckpt, dev=device)) for r in rows]
                for k, (_, err) in enumerate(ex.map(fakes._work, todo)):
                    tick((k + 1 + mine * len(rows)) / 2)
                    if err:
                        print(err, flush=True)
                    if k % 5 == 4:
                        say(f"map model: {k + 1} of {len(rows)} songs by the {'new' if mine else 'earlier' if old else 'original'} one")
            found[mine] = {i: [(benchmark.traits(g[0][0]), [benchmark.traits(f) for f in g[0][1]]) for g in gs]
                           for i, gs in load_windows(folder.parent.parent, "check", rows)}
    ids = sorted(set(found[False]) & set(found[True]))
    if not ids:
        return "Distance from the human", np.zeros(0), np.zeros(0)
    far = lambda gs: np.mean([np.mean([abs(f[k] - h[k]) / SPREAD[k] for k in SPREAD]) for h, fs in gs for f in fs])
    return "Distance from the human's habits", *(np.array([far(found[m][i]) for i in ids]) for m in (False, True))


def verdict(name, old, new):
    if len(old) < FEWEST:
        return dict(verdict="unsure", songs=len(old))
    change = benchmark.spread(new - old)
    word = "better" if change["high"] < 0 else "worse" if change["low"] > 0 else "same"
    return dict(verdict=word, songs=len(old), name=name, old=round(float(old.mean()), 4), new=round(float(new.mean()), 4), change=change)


SAYS = dict(better="writes better than the original, so the app uses it from now on.",
            same="doesn't write clearly better than the original, so the app keeps using the original.",
            worse="writes worse than the original, so the app keeps using the original.",
            unsure=f"can't be judged: that takes at least {FEWEST} test songs. Download more maps. Until then the app uses the original.")


def run(kinds=KINDS, songs=60, data=paths.DATA, device=None, say=lambda m: print(m, flush=True), saved=None, missing=False):
    """Checks the models trained here, only those without a result yet if `missing`, or the one saved model with the id `saved`."""
    import torch

    from . import models
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    out = {}
    if saved:
        kinds = [models.card(saved)["kind"]]
        if kinds[0] not in KINDS:
            raise SystemExit("Only rhythm and map models are checked against the original.")
    for turn, kind in enumerate(kinds):
        best = models.weights(saved) if saved else hub.trained(kind)
        if not best.exists() or missing and hub.checked(kind):
            continue
        stamp = hub.stamp(best)
        rows = songs_for(data, songs, 700 if kind == "rhythm" else None)
        say(f"Checking the {NAMES[kind]} on {len(rows)} songs it didn't learn from")
        far = dict(rhythm=rhythm_far, map=map_far)[kind]
        later = [k for k in kinds[turn + 1:] if hub.trained(k).exists() and not (missing and hub.checked(k))]
        count = pace.Count(f"check_{kind}", len(rows), after=sum(pace.checking(k, songs) for k in later), device=device)
        got = verdict(*far(rows, str(best), device, say, count.at)) if len(rows) >= FEWEST else dict(verdict="unsure", songs=len(rows))
        count.done(len(rows))
        out[kind] = got
        if saved:
            models.write_card(models.where(saved), dict(models.card(saved), check=got))
        else:
            best.with_name("check.json").write_text(json.dumps(dict(got, stamp=stamp)))
        if "change" in got:
            c = got["change"]
            say(f"{got['name']}: {got['old']:.3f} before, {got['new']:.3f} now, change {c['mean']:+.3f} (95% interval {c['low']:+.3f} to {c['high']:+.3f}). Lower is better.")
        say(f"This {NAMES[kind]} is {got['verdict'] if got['verdict'] in ('better', 'worse') else 'not clearly better or worse'} next to the original."
            if saved and got["verdict"] != "unsure" else f"The {NAMES[kind]} trained here {SAYS[got['verdict']]}")
    return out


def after_training(out, kind, data, device):
    """The last thing a trainer does, when it trained the model the app would use."""
    if Path(out).resolve() == hub.trained(kind).parent.resolve():
        import gc

        import torch
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        run((kind,), data=data, device=device)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--kinds", nargs="+", choices=KINDS, default=KINDS)
    ap.add_argument("--songs", type=int, default=60)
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

"""What you change in the maps made here, and what that says about what you like.

An edit in the map editor, a part written again and an undo all tell two versions of a passage apart: the one you didn't want and the one you kept.
Counted are the moves of each hand (one place and cut after another), as in style.py. Later maps are nudged away from moves that keep getting changed and
towards what took their place. Moves that stay as they are in maps you worked on count too, so that changing one of a hundred says little.

Everything is in taste.json in the app's folder and is never sent anywhere.
"""
import contextlib
import json
import threading
import time
from pathlib import Path

import numpy as np

from . import paths, style

PRIOR = 4  # so many unchanged moves are added to each pair, so a single edit says little
FIRST = 30  # and to each place and cut, whatever came before it
MOST = 1.0  # no move is pushed further than this, as a log ratio. 1.6 was not clearly better or worse on four songs
MAPS, STEPS = 400, 4000  # kept at most
lock = threading.Lock()


def _file():
    return paths.HOME / "taste.json"


def read():
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return dict(steps=list(d["steps"]), seen=dict(d["seen"]))
    except (OSError, ValueError, KeyError, TypeError):
        return dict(steps=[], seen={})


def _write(d):
    paths.HOME.mkdir(parents=True, exist_ok=True)
    tmp = _file().with_suffix(".part")
    tmp.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    tmp.replace(_file())


def forget():
    with lock:
        _file().unlink(missing_ok=True)


def notes_of(path):
    """{Standard difficulty: (counts of its moves, how many notes)}"""
    from bsgen import beatmap
    out = {}
    with beatmap.open_map(path) as z:
        info = beatmap.read_info(z)
        for m in info.difficulties:
            if m["characteristic"].lower() != "standard":
                continue
            n = beatmap.read_difficulty(z, info, "Standard", m["difficulty"]).notes
            if len(n) > 1 and not np.any((n["line"] < 0) | (n["line"] > 3) | (n["layer"] < 0) | (n["layer"] > 2) | (n["cut_dir"] < 0) | (n["cut_dir"] > 8)):
                out[m["difficulty"]] = (style.count(n), len(n))
    return out


def _sparse(x):
    a, b = np.nonzero(x)
    return [[int(i), int(j), int(x[i, j])] for i, j in zip(a, b)]


def _full(rows):
    x = np.zeros((108, 108))
    for a, b, n in rows:
        if 0 <= a < 108 and 0 <= b < 108:
            x[a, b] += n
    return x


@contextlib.contextmanager
def watch(path, kind):
    """Compares a map made here before and after what happens inside. `kind`: "edit", "rewrite" or "undo". Never in the way of the change itself."""
    path, old = Path(path), None
    try:
        if (path.with_suffix("") / "details.json").exists():  # others' maps say nothing about what this app does wrong
            old = notes_of(path)
    except Exception as e:
        print(f"not learned from: {e}")
    yield
    if old is None:
        return
    try:
        note(path.stem, old, notes_of(path), kind)
    except Exception as e:
        print(f"not learned from: {e}")


def note(name, old, new, kind):
    with lock:
        d = read()
        for lv in new.keys() & old.keys():
            diff = new[lv][0] - old[lv][0]
            if kind == "undo":  # of an edit by hand: it never happened. Of a rewrite: the new part wasn't wanted either
                last = next((k for k in range(len(d["steps"]) - 1, -1, -1) if d["steps"][k]["map"] == name and d["steps"][k]["level"] == lv), None)
                was = d["steps"].pop(last) if last is not None and diff.any() else None
                if was is None or was["kind"] != "rewrite":
                    continue
            if not diff.any():
                continue
            d["steps"].append(dict(map=name, level=lv, kind=kind, at=round(time.time()), gone=_sparse(np.maximum(-diff, 0)), came=_sparse(np.maximum(diff, 0)), notes=int(new[lv][1] - old[lv][1])))
            key = f"{name}/{lv}"
            d["seen"].pop(key, None)
            d["seen"][key] = _sparse(np.minimum(new[lv][0], old[lv][0]))
        d["steps"] = d["steps"][-STEPS:]
        d["seen"] = dict(list(d["seen"].items())[-MAPS:])
        _write(d)


def counts(d=None):
    """(moves that went, moves that came, moves that stayed)"""
    d = d or read()
    add = lambda rows: sum((_full(r) for r in rows), np.zeros((108, 108)))
    return add(s["gone"] for s in d["steps"]), add(s["came"] for s in d["steps"]), add(d["seen"].values())


def leaning(gone, came, stay):
    """109 x 108, what to add to the map model's own idea of a note, as style.leaning()."""
    ratio = lambda g, c, s, prior: np.log((s + c + prior) / (s + g + prior))
    first = ratio(gone.sum(0), came.sum(0), stay.sum(0), FIRST)
    then = ratio(gone, came, stay, PRIOR) + first / 2
    return np.clip(np.vstack([then, first]), -MOST, MOST)


def hook(amount=1.0):
    """For the sampler, or None while nothing was learned."""
    if amount <= 0:
        return None
    d = read()
    if not d["steps"]:
        return None
    return style.push(leaning(*counts(d)) * amount)


CUTS = ("up", "down", "left", "right", "up-left", "up-right", "down-left", "down-right", "dot")
ROWS, LANES = ("bottom", "middle", "top"), ("far left", "left", "right", "far right")


def words(k):
    """A place and cut of the right hand in words."""
    cell, cut = k // 9, k % 9
    return f"{CUTS[cut]} at the {ROWS[cell // 4]}, {LANES[cell % 4]}"


def about(most=6):
    """For the app: what was learned so far."""
    d = read()
    if not d["steps"]:
        return dict(steps=0)
    gone, came, stay = counts(d)
    lean = leaning(gone, came, stay)[:108]
    some = gone + came >= 2
    order = np.argsort(np.where(some, lean, 0), axis=None)
    say = lambda k: dict(a=int(k // 108), b=int(k % 108), **{"from": words(k // 108), "to": words(k % 108)}, gone=int(gone.flat[k]), came=int(came.flat[k]), stayed=int(stay.flat[k]))
    kinds = [s["kind"] for s in d["steps"]]
    g, c = gone.sum(0), came.sum(0)
    return dict(steps=len(d["steps"]), edits=kinds.count("edit"), rewrites=kinds.count("rewrite"), undone=kinds.count("undo"), maps=len({s["map"] for s in d["steps"]}), gone=int(gone.sum()), came=int(came.sum()),
                less=[say(int(k)) for k in order[:most] if lean.flat[k] < -0.15 and some.flat[k]], more=[say(int(k)) for k in order[::-1][:most] if lean.flat[k] > 0.15 and some.flat[k]],
                traits=style.stands_out(c / max(c.sum(), 1), g / max(g.sum(), 1)) if min(g.sum(), c.sum()) >= 20 else [], at=d["steps"][-1]["at"])

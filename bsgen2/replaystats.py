"""The statistics of a replay, and what the score would be worth on BeatLeader and ScoreSaber if a person had set it.

A map from BeatSaver has ratings of its own, which are asked for once a week at most. Those of a map made here are estimated from its notes,
and nothing about it is sent anywhere.
"""
import functools
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from bsgen import beatmap, bsor, rating, scorestats

from . import paths
from .data import catalog

WEEK = 7 * 86400
RATED = ("accRating", "passRating", "techRating", "stars", "predictedAcc", "sliderPercentage", "noteSpan", "notes", "status")
_lock = threading.Lock()
# from our own estimate (stars, tech, pass), the notes a second and the note speed to what the sites say; fitted on maps they rated
FIT = json.loads(Path(__file__).with_name("ppfit.json").read_text())


def _book():
    return paths.HOME / "ratings.json"


def _ask(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=catalog.AGENT), timeout=15) as r:
            return json.loads(r.read(8 << 20))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def official(h):
    """What the sites say about the map with this hash: {difficulty: {bl, ss}}, empty if they don't know it. None if they can't be reached."""
    h = h.lower()
    with _lock:
        try:
            book = json.loads(_book().read_text())
        except (OSError, ValueError):
            book = {}
        old = book.get(h)
        if old and time.time() - old["at"] < WEEK:
            return old["levels"]
        try:
            bl, bs = _ask(f"https://api.beatleader.com/leaderboards/hash/{h}"), _ask(f"https://api.beatsaver.com/maps/hash/{h}")
        except (OSError, ValueError):
            return old["levels"] if old else None
        out = {}
        for x in (bl or {}).get("leaderboards") or []:
            d = x.get("difficulty") or {}
            if d.get("modeName") == "Standard" and d.get("accRating"):
                out.setdefault(d["difficultyName"], {})["bl"] = {k: d.get(k) for k in RATED}
        for v in (bs or {}).get("versions") or []:
            for d in v.get("diffs") or []:
                if v.get("hash", "").lower() == h and d.get("characteristic") == "Standard" and d.get("stars"):
                    out.setdefault(d["difficulty"], {})["ss"] = d["stars"]
        book = {k: v for k, v in book.items() if time.time() - v["at"] < 8 * WEEK}
        book[h] = dict(at=time.time(), levels=out)
        tmp = _book().with_suffix(".tmp")
        tmp.write_text(json.dumps(book))
        tmp.replace(_book())
        return out


def _features(stars, tech, through, nps, njs):
    e, t, p, n, j = stars, tech, through, nps, njs
    return np.array([1, e, t, p, n, j, e * e, t * t, p * p, n * n, e * n, e * p, e * t], float)


def estimated(zip_path, difficulty):
    """What both sites would probably rate a map, or None if it has too few notes."""
    with beatmap.open_map(zip_path) as z:
        d = beatmap.read_difficulty(z, beatmap.read_info(z), "Standard", difficulty)
    notes = np.sort(d.notes, order=["time", "color"])
    est = rating.estimate(notes, d.njs, notes["time"])
    if not est:
        return None
    span = float(np.ptp(notes["time"]))
    x = _features(*est, len(notes) / max(span, 1), d.njs or 16.0)
    guess = {k: float(x @ np.array(w)) for k, w in FIT["weights"].items()}
    m = dict(acc=max(guess["acc"], 0.1), tech=max(guess["tech"], 0), predicted=float(np.clip(1 - np.exp(guess["miss"]), 0.8, 0.995)),
             sliders=float(np.clip(guess["sliders"], 0, 1)), notes=len(notes), span=span)
    m["pass"] = max(guess["pass"], 0)
    return dict(bl=m, ss=max(guess["ss"], 0.1))


def rated(bl):
    m = dict(acc=bl["accRating"], tech=bl["techRating"] or 0, predicted=bl["predictedAcc"] or 0, sliders=bl["sliderPercentage"] or 0, notes=bl["notes"] or 0,
             span=bl["noteSpan"])
    m["pass"] = bl["passRating"] or 0
    return m


ACCS = [round(0.6 + 0.002 * i, 4) for i in range(150)] + [round(0.9 + 0.0005 * i, 4) for i in range(201)]


def worth(acc, fc, zip_path, difficulty, known):
    """The pp on both sites. known: what official() gave; {} for a map made here, None if the sites couldn't be asked."""
    here = (known or {}).get(difficulty, {})
    guess = estimated(zip_path, difficulty) if "bl" not in here or "ss" not in here else None
    out = dict(asked=known is not None, accs=ACCS)
    if "bl" in here or guess:
        m = rated(here["bl"]) if "bl" in here else guess["bl"]
        pp = lambda a: scorestats.beatleader(a, m)
        out["bl"] = dict(now=pp(acc), fc=pp(fc)["total"], curve=[round(pp(a)["total"], 1) for a in ACCS], stars=here["bl"]["stars"] if "bl" in here else scorestats.new_stars(m),
                         ratings={k: m[k] for k in ("pass", "acc", "tech")}, predicted=m["predicted"] or None,
                         kind="estimate" if "bl" not in here else "ranked" if here["bl"]["status"] == 3 else "rated", off=FIT["off"]["bl"])
    if "ss" in here or guess:
        stars = here.get("ss") or guess["ss"]
        pp = lambda a: scorestats.scoresaber(a, stars)
        out["ss"] = dict(now=dict(total=pp(acc)), fc=pp(fc), curve=[round(pp(a), 1) for a in ACCS], stars=stars, kind="ranked" if "ss" in here else "estimate",
                         off=FIT["off"]["ss"])
    return out


@functools.lru_cache(16)
def _report(replay, changed, zip_path, difficulty):
    rep = bsor.load_bsor(replay)
    return scorestats.statistics(rep), rep.info["hash"]


def _made_here(zip_path):
    if (Path(zip_path).with_suffix("") / "details.json").exists():
        return True
    with beatmap.open_map(zip_path) as z:
        return "bsgen" in (beatmap.read_info(z).mapper or "").lower()


def report(replay, zip_path, difficulty):
    stats, h = _report(str(replay), Path(replay).stat().st_mtime, str(zip_path), difficulty)
    made_here = _made_here(zip_path)
    known = {} if made_here else official(h)
    return dict(stats=stats, made_here=made_here, pp=worth(stats["acc"], stats["fc_acc"], zip_path, difficulty, known))

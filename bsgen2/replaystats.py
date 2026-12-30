"""The statistics of a replay, and the pp the score would have earned a person where the map is ranked.

The ratings are the sites' own, as they are today: they change them from time to time, and copies elsewhere (BeatSaver's) fall behind.
Nothing is estimated: a site that hasn't ranked the difficulty, or can't be reached, gives no pp. Maps made here are never looked up.
"""
import functools
import json
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from bsgen import beatmap, bsor, scorestats

from . import options, paths
from .data import catalog

FRESH = 6 * 3600
KEEP = 60 * 86400
SS_LEVEL = {"Easy": 1, "Normal": 3, "Hard": 5, "Expert": 7, "ExpertPlus": 9}
ACCS = [round(0.6 + 0.002 * i, 4) for i in range(150)] + [round(0.9 + 0.0005 * i, 4) for i in range(201)]
_lock = threading.Lock()


def _ask(url):
    """The answer, or None if the site doesn't know it."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=catalog.AGENT), timeout=12) as r:
            return json.loads(r.read(8 << 20))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def _beatleader(h, difficulty):
    for x in (_ask(f"https://api.beatleader.com/leaderboards/hash/{h}") or {}).get("leaderboards") or []:
        d = x.get("difficulty") or {}
        if d.get("modeName") == "Standard" and d.get("difficultyName") == difficulty and d.get("status") == 3 and d.get("accRating"):
            return {"stars": d["stars"], "most": d["maxScore"], "acc": d["accRating"], "pass": d["passRating"] or 0, "tech": d["techRating"] or 0,
                    "predicted": d.get("predictedAcc") or 0, "sliders": d.get("sliderPercentage") or 0, "notes": d["notes"], "span": d.get("noteSpan")}
    return None


def _scoresaber(h, difficulty):
    board, level = f"https://scoresaber.com/api/leaderboard/by-hash/{h}", f"difficulty={SS_LEVEL[difficulty]}&gameMode=SoloStandard"
    d = _ask(f"{board}/info?{level}")
    if not d or not d.get("ranked") or not d.get("stars"):
        return None
    # the stars are given to two places; the pp of the best scores tell the rest
    exact = []
    try:
        for s in (_ask(f"{board}/scores?{level}&page=1") or {}).get("scores") or []:
            if s["pp"] and not s["modifiers"]:
                exact.append(s["pp"] / scorestats.scoresaber(s["baseScore"] / d["maxScore"], 1))
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        pass
    best = float(np.median(exact)) if exact else d["stars"]
    return {"stars": best if abs(best - d["stars"]) < 0.0051 else d["stars"], "most": d["maxScore"]}


SITES = dict(bl=_beatleader, ss=_scoresaber)


def _book():
    try:
        return json.loads((paths.HOME / "ratings.json").read_text())
    except (OSError, ValueError):
        return {}


def official(h, difficulty):
    """{site: {state, map, at}}. state: ranked, unranked, or unreachable if the site can't be asked and never was."""
    def one(site):
        key = f"{site} {h.lower()} {difficulty}"
        old = _book().get(key)
        if not old or time.time() - old["at"] > FRESH:
            try:
                old = dict(at=time.time(), map=SITES[site](h.lower(), difficulty))
            except (OSError, ValueError, KeyError, TypeError):  # keep what it said before, if anything
                return dict(state="unreachable") if not old else dict(old, state="ranked" if old["map"] else "unranked", old=True)
            with _lock:
                book = {k: v for k, v in _book().items() if " " in k and time.time() - v["at"] < KEEP}
                book[key] = old
                tmp = paths.HOME / "ratings.tmp"
                tmp.write_text(json.dumps(book))
                tmp.replace(paths.HOME / "ratings.json")
        return dict(old, state="ranked" if old["map"] else "unranked")
    with ThreadPoolExecutor(2) as ex:
        return dict(zip(SITES, ex.map(one, SITES)))


def worth(stats, known):
    """The pp on each site that has ranked the map, with the accuracy as that site counts it."""
    out = dict(accs=ACCS)
    for site, k in known.items():
        out[site] = dict(state=k["state"])
        if k["state"] != "ranked":
            continue
        m = k["map"]
        acc, fc = min(stats["score"] / m["most"], 1.0), min(stats["fc_acc"] * stats["most"] / m["most"], 1.0)
        pp = (lambda a, m=m: scorestats.beatleader(a, m)) if site == "bl" else (lambda a, m=m: dict(total=scorestats.scoresaber(a, m["stars"])))
        out[site].update(now=pp(acc), acc=acc, fc=pp(fc)["total"], curve=[round(pp(a)["total"], 2) for a in ACCS], stars=m["stars"],
                         at=k["at"], old=k.get("old", False))
        if site == "bl":
            out[site].update(ratings={r: m[r] for r in ("pass", "acc", "tech")}, predicted=m["predicted"] or None)
    return out


@functools.lru_cache(16)
def _statistics(replay, changed):
    return scorestats.statistics(bsor.load_bsor(replay))


def report(replay, zip_path, difficulty):
    stats = _statistics(str(replay), Path(replay).stat().st_mtime)
    with beatmap.open_map(zip_path) as z:
        info = beatmap.read_info(z)
    made_here = (Path(zip_path).with_suffix("") / "details.json").exists() or "bsgen" in (info.mapper or "").lower()
    known = dict.fromkeys(SITES, dict(state="unranked")) if made_here else dict.fromkeys(SITES, dict(state="off")) if not options.get()["sites"] else official(bsor.map_hash(zip_path, info), difficulty)
    return dict(stats=stats, made_here=made_here, pp=worth(stats, known))

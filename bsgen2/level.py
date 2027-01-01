"""How hard maps should be for one player, from their ranked scores on BeatLeader. The app's stars are BeatLeader's, so they compare directly."""
import json
import re
import threading
import time
import urllib.error
import urllib.request

import numpy as np

API = "https://api.beatleader.com/player/"
FEWEST = 8  # ranked plays without which there is nothing to go by
BEST = 20  # the plays with the most pp say what somebody can do
GAP = 0.5  # stars between the three at least
kept, lock = {}, threading.Lock()


def player_id(text):
    m = re.fullmatch(r"(?:https?://)?(?:www\.)?(?:beatleader\.(?:com|xyz)/u/)?([\w-]{1,40})/?(?:[?#/].*)?", str(text or "").strip())
    if not m:
        raise ValueError("Use the address of a BeatLeader profile, beatleader.com/u/…, or the number in it.")
    return m[1]


def _get(path):
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, headers={"User-Agent": "bsgen2", "Accept": "application/json"}), timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ValueError("BeatLeader has no such player.") from None
        raise ValueError(f"BeatLeader didn't answer ({e.code}). Try again in a minute.") from None
    except (OSError, ValueError):
        raise ValueError("BeatLeader can't be reached. Check the internet connection.") from None


def half(x):
    return float(np.clip(round(x * 2) / 2, 1, 15))


def judge(plays):
    """{comfortable, challenging, practice} stars from [(stars, accuracy, pp, when)] of maps somebody finished."""
    if len(plays) < FEWEST:
        return None
    p = np.array(sorted(plays, key=lambda x: -x[2]), float)
    stars, acc = p[:, 0], p[:, 1]
    challenge = float(np.median(stars[:BEST]))  # where they earn the most
    easy = (float(np.median(stars[np.argsort(-acc)[:max(len(p) // 4, 4)]])) + challenge) / 2  # between that and where they score best
    top = float(np.percentile(stars, 92))  # the hardest they still finish
    challenge = min(challenge, top)
    easy, top = min(easy, challenge - GAP), max(top + 0.25, challenge + GAP)
    out = [half(easy), half(challenge), half(top)]
    out[1] = max(out[1], out[0] + GAP)
    out[2] = max(out[2], out[1] + GAP)
    near = lambda s: float(np.mean(acc[np.argsort(np.abs(stars - s))[:max(6, len(p) // 10)]]))
    return dict(zip(("comfortable", "challenging", "practice"), (dict(stars=s, acc=round(near(s), 3)) for s in out)))


def of(who):
    """What BeatLeader knows about a player, and the stars that suit them. Kept for ten minutes."""
    who = player_id(who)
    with lock:
        if who in kept and time.time() - kept[who][0] < 600:
            return kept[who][1]
    me = _get(who)
    got = _get(f"{me['id']}/scores?sortBy=pp&order=desc&page=1&count=100&type=ranked").get("data") or []
    plays = []
    for s in got:
        d = (s.get("leaderboard") or {}).get("difficulty") or {}
        if d.get("stars") and d.get("modeName", "Standard") == "Standard" and not {"NF", "SS", "NB", "NO", "NA"} & set(str(s.get("modifiers") or "").split(",")):
            plays.append((d["stars"], s.get("accuracy") or 0, s.get("pp") or 0, s.get("timepost") or 0))
    out = dict(id=str(me["id"]), name=str(me.get("name") or "")[:80], rank=me.get("rank") or None, pp=round(me.get("pp") or 0), plays=len(plays), levels=judge(plays),
               hardest=round(max((p[0] for p in plays), default=0), 2))
    with lock:
        kept[who] = (time.time(), out)
    return out

"""Picks which human maps to learn from.

Train maps come from a public metadata snapshot of BeatSaver. Test maps are curated maps uploaded *after* bsgen 1.5.3
was released, so neither its models nor ours can have seen them.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

SNAPSHOT = "https://huggingface.co/datasets/AfkaraLP/beat-saber-maps/resolve/main/data/maps.parquet"
API = "https://api.beatsaver.com"
AGENT = {"User-Agent": "beatmap-research/1.0"}
UNSEEN_FROM = "2026-11-22T00:00:00Z"
SKIP_TAGS = {"challenge", "accuracy-joke", "joke", "one-saber"}


def get_json(url, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
                return json.load(r)
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2 ** k)


def song_key(name, author=""):
    key = re.sub(r"[^a-z0-9]", "", str(name).lower())
    return key if len(key) > 3 else re.sub(r"\W", "", f"{name}{author}".lower())


def snapshot(folder: Path):
    path = Path(folder) / "maps.parquet"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        with urllib.request.urlopen(urllib.request.Request(SNAPSHOT, headers=AGENT), timeout=300) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        tmp.replace(path)
    return path


def test_rows(limit=200):
    """Curated maps newer than bsgen 1.5.3."""
    rows, page = {}, 0
    while len(rows) < limit:
        q = urllib.parse.urlencode({"sortOrder": "Latest", "from": UNSEEN_FROM, "curated": "true", "pageSize": 100})
        docs = get_json(f"{API}/search/text/{page}?{q}").get("docs", [])
        if not docs:
            break
        for d in docs:
            v = d["versions"][-1]
            diffs = [x for x in v["diffs"] if x["characteristic"] == "Standard"]
            if not diffs or d.get("automapper") or any(x.get("ne") or x.get("me") for x in diffs):
                continue
            m = d["metadata"]
            rows[d["id"]] = dict(id=d["id"], hash=v["hash"], song=m["songName"], author=m["songAuthorName"],
                                 mapper=m["levelAuthorName"], uploaded=d["uploaded"], duration=m["duration"],
                                 ranked=bool(d.get("ranked") or d.get("blRanked")), split="test", quality=1.0)
        page += 1
        time.sleep(0.2)
    return list(rows.values())[:limit]


def train_rows(folder, limit, skip_songs=(), since="2020-06-01", seed=0):
    """The best-rated mod-free human maps, ranked ones first in line, at most two per song."""
    import pandas as pd
    m = pd.read_parquet(snapshot(folder))
    tags = m.tags.map(lambda t: set(t) if t is not None else set())
    ok = (~m.automapper & ~m.has_noodle & ~m.has_mapping_extensions & ~m.has_vivify
          & m.duration_s.between(60, 420) & (m.uploaded.astype(str) >= since) & (m.uploaded.astype(str) < UNSEEN_FROM)
          & ~tags.map(lambda t: bool(t & SKIP_TAGS)))
    m = m[ok].copy()
    ranked = m.scoresaber_ranked | m.beatleader_ranked
    votes = m.upvotes + m.downvotes
    m["quality"] = (m.upvotes + 5) / (votes + 10)
    m = m[ranked | ((m.quality > 0.93) & (votes >= 150))]
    ranked = m.scoresaber_ranked | m.beatleader_ranked
    m["weight"] = m.quality + 0.05 * ranked
    m = m.sample(frac=1, random_state=seed).sort_values("weight", ascending=False, kind="stable")
    out, per_song = [], {}
    skip = set(skip_songs)
    for r in m.itertuples():
        key = song_key(r.song_name, r.song_author)
        if key in skip or per_song.get(key, 0) >= 2:
            continue
        per_song[key] = per_song.get(key, 0) + 1
        out.append(dict(id=r.id, hash=r.hash, song=r.song_name, author=r.song_author, mapper=r.level_author,
                        uploaded=str(r.uploaded), duration=int(r.duration_s),
                        ranked=bool(r.scoresaber_ranked or r.beatleader_ranked), split="train", quality=float(r.quality)))
        if len(out) >= limit:
            break
    return out

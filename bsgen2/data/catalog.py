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


STYLES = {"tech": "Tech", "speed": "Speed", "accuracy": "Accuracy", "balanced": "Balanced", "dance-style": "Dance", "fitness": "Fitness"}
GENRES = {"electronic": "Electronic", "dance": "Dance music", "house": "House", "techno": "Techno", "trance": "Trance", "drum-and-bass": "Drum and bass", "dubstep": "Dubstep",
          "hardcore": "Hardcore", "speedcore": "Speedcore", "nightcore": "Nightcore", "pop": "Pop", "k-pop": "K-pop", "j-pop": "J-pop", "j-rock": "J-rock", "anime": "Anime",
          "vocaloid": "Vocaloid", "rock": "Rock", "metal": "Metal", "punk": "Punk", "alternative": "Alternative", "indie": "Indie", "hip-hop-rap": "Hip hop",
          "rb": "R&B", "soul": "Soul", "funk-disco": "Funk", "jazz": "Jazz", "swing": "Swing", "classical-orchestral": "Classical", "ambient": "Ambient", "instrumental": "Instrumental",
          "folk-acoustic": "Folk", "video-game-soundtrack": "Video games", "tv-movie-soundtrack": "TV and film", "holiday": "Holiday", "kids-family": "Kids", "comedy-meme": "Comedy"}
opts = lambda d: [dict(value=k, label=v) for k, v in d.items()]
span = lambda key, label, lo, hi, step, a, b, help="": dict(key=key, label=label, type="span", min=lo, max=hi, step=step, default=[a, b], help=help)
FILTERS = [
    dict(key="ranked", label="Ranked", type="select", default="any", help="", options=opts({"any": "Ranked or not", "ranked": "Ranked anywhere", "scoresaber": "Ranked on ScoreSaber",
                                                                                        "beatleader": "Ranked on BeatLeader", "unranked": "Not ranked"})),
    dict(key="styles", label="Style", type="tags", default=[], help="Maps with any of these tags. None means every style.", options=opts(STYLES)),
    dict(key="genres", label="Music", type="tags", default=[], help="Maps with any of these tags. None means all music.", options=opts(GENRES)),
    span("stars", "Stars", 0, 16, .5, 0, 16, "At least one difficulty has to be in this range. The map's other difficulties are kept too."),
    span("bpm", "BPM", 0, 400, 5, 0, 400),
    span("minutes", "Length in minutes", .5, 15, .5, 1, 7),
    span("years", "Uploaded in", 2018, 2026, 1, 2020, 2026, "Maps from after bsgen 1.5.3 came out are kept aside for testing."),
    dict(key="likes", label="Liked by at least", type="number", min=0, max=100, step=1, default=93, unit="%", help="Ranked maps are let in whatever their votes."),
    dict(key="votes", label="Votes, at least", type="number", min=0, max=5000, step=10, default=150, unit="", help=""),
    dict(key="per_song", label="Maps of one song", type="number", min=1, max=10, step=1, default=2, unit="", help=""),
    dict(key="mappers", label="Only these mappers", type="text", default="", help="Names with commas between them. Empty means everyone.", placeholder="Everyone"),
]


def check(given):
    """Fills in what is missing and forces the rest into range."""
    out = {}
    for f in FILTERS:
        v = given.get(f["key"], f["default"])
        if f["type"] == "span":
            v = v if isinstance(v, (list, tuple)) and len(v) == 2 else f["default"]
            v = sorted(min(max(float(d if x is None else x), f["min"]), f["max"]) for x, d in zip(v, f["default"]))
        elif f["type"] == "number":
            v = min(max(float(f["default"] if v is None else v), f["min"]), f["max"])
        elif f["type"] == "select":
            v = v if v in [o["value"] for o in f["options"]] else f["default"]
        elif f["type"] == "tags":
            v = [o["value"] for o in f["options"] if o["value"] in v] if isinstance(v, (list, tuple)) else []
        else:
            v = str(v or "")[:1000].strip()
        out[f["key"]] = v
    return out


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


def matching(folder, f):
    """The snapshot's rows that pass the filters, with their quality."""
    import pandas as pd
    m = pd.read_parquet(snapshot(folder), columns=["id", "hash", "song_name", "song_author", "level_author", "uploader_name", "uploaded", "duration_s", "bpm", "automapper", "declared_ai",
                                                   "scoresaber_ranked", "beatleader_ranked", "upvotes", "downvotes", "tags", "has_noodle", "has_mapping_extensions", "has_vivify"])
    tags = m.tags.map(lambda t: set(t) if t is not None else set())
    day = m.uploaded.astype(str)
    lo, hi = f["minutes"]
    ok = (~m.automapper & ~m.has_noodle & ~m.has_mapping_extensions & ~m.has_vivify & m.duration_s.between(lo * 60, hi * 60) & (day < UNSEEN_FROM)
          & ~tags.map(lambda t: bool(t & SKIP_TAGS)) & ~tags.map(lambda t: "ai" in t) & m.declared_ai.astype("string").fillna("None").isin(["None", ""]))
    top = dict((x["key"], x) for x in FILTERS)
    if f["years"][0] > 2018:
        # the default start keeps to June 2020 on, after the game's map format and mapping habits settled
        ok &= day >= (f"{f['years'][0]:.0f}-06-01" if f["years"][0] == 2020 else f"{f['years'][0]:.0f}")
    ok &= day < f"{f['years'][1] + 1:.0f}"
    if f["bpm"] != [top["bpm"]["min"], top["bpm"]["max"]]:
        ok &= m.bpm.between(*f["bpm"])
    for k in ("styles", "genres"):
        if f[k]:
            want = set(f[k])
            ok &= tags.map(lambda t: bool(t & want))
    if f["mappers"]:
        names = {x.strip().lower() for x in f["mappers"].split(",") if x.strip()}
        ok &= m.uploader_name.astype(str).str.lower().isin(names) | m.level_author.astype(str).str.lower().isin(names)
    ss, bl = m.scoresaber_ranked, m.beatleader_ranked
    ok &= {"any": ss | True, "ranked": ss | bl, "scoresaber": ss, "beatleader": bl, "unranked": ~(ss | bl)}[f["ranked"]]
    m = m[ok].copy()
    votes = m.upvotes + m.downvotes
    m["quality"] = (m.upvotes + 5) / (votes + 10)
    m["is_ranked"] = m.scoresaber_ranked | m.beatleader_ranked
    return m[m.is_ranked | ((m.quality > f["likes"] / 100) & (votes >= f["votes"]))]


def count(folder, f):
    m = matching(folder, f)
    keys = [song_key(a, b) for a, b in zip(m.song_name, m.song_author)]
    seen = {}
    for k in keys:
        seen[k] = min(seen.get(k, 0) + 1, int(f["per_song"]))
    return sum(seen.values())


def train_rows(folder, limit, skip_songs=(), filters=None, seed=0):
    """The best-rated mod-free human maps that pass the filters, ranked ones first in line."""
    f = check(filters or {})
    m = matching(folder, f)
    m["weight"] = m.quality + 0.05 * m.is_ranked
    m = m.sample(frac=1, random_state=seed).sort_values("weight", ascending=False, kind="stable")
    out, per_song = [], {}
    skip = set(skip_songs)
    for r in m.itertuples():
        key = song_key(r.song_name, r.song_author)
        if key in skip or per_song.get(key, 0) >= f["per_song"]:
            continue
        per_song[key] = per_song.get(key, 0) + 1
        out.append(dict(id=r.id, hash=r.hash, song=r.song_name, author=r.song_author, mapper=r.level_author,
                        uploaded=str(r.uploaded), duration=int(r.duration_s),
                        ranked=bool(r.is_ranked), split="train", quality=float(r.quality)))
        if limit and len(out) >= limit:
            break
    return out


def near_stars(rows, stars):
    """Of up to 50 maps, those that may have a difficulty in the range, by BeatSaver's numbers. Saves most useless downloads.
    The final word is the estimate made from the notes, so this leaves room around it."""
    try:
        got = get_json(f"{API}/maps/ids/{','.join(r['id'] for r in rows)}", tries=2)
    except Exception:
        return rows

    def may(d):
        if d.get("blStars"):
            return stars[0] - 0.8 <= d["blStars"] <= stars[1] + 0.8
        guess = 1.02 * d["nps"] + 1.13  # fitted on 4,901 difficulties; 98 in 100 are between 1.7 under and 2.6 over
        return guess + 2.6 >= stars[0] and guess - 1.7 <= stars[1]
    out = []
    for r in rows:
        v = next((v for v in (got.get(r["id"]) or {}).get("versions", []) if v["hash"].lower() == r["hash"].lower()), None)
        if v is None or any(d["characteristic"] == "Standard" and may(d) for d in v["diffs"]):
            out.append(r)
    return out

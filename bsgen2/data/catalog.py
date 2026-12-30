"""Picks which human maps to learn from.

Train maps come from a public metadata snapshot of BeatSaver. Test maps are curated maps uploaded *after* bsgen 1.5.3
was released, so neither its models nor ours can have seen them.
"""
import functools
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

SNAPSHOT = "https://huggingface.co/datasets/AfkaraLP/beat-saber-maps/resolve/main/data/maps.parquet"
API = "https://api.beatsaver.com"
AGENT = {"User-Agent": "beatmap-research/1.0"}
UNSEEN_FROM = "2026-11-22T00:00:00Z"
SKIP_TAGS = {"challenge", "accuracy-joke", "joke", "one-saber"}
VOUCHED = Path(__file__).resolve().parent.parent / "vouched.npz"  # made by data/vouched.py
# what joke maps say about themselves in their name or description
JOKES = re.compile(r"\bshit ?-?post(?!er|ing)|\bmap (?:is|was) (?:just )?a (?:joke|meme)|\bjust a (?:joke|meme) ?map|[\[(](?:meme|joke|troll)(?: map)?[\])]|\btroll ?map|\bapril ?fool|\bear ?-?rape\b"
                   r"|\bworst map\b|\bterrible map\b|\b(?:bad|awful) on purpose\b|\bintentionally bad\b", re.I)
LEVELS = {"Easy": "Easy", "Normal": "Normal", "Hard": "Hard", "Expert": "Expert", "ExpertPlus": "Expert+"}

STYLES = {"tech": "Tech", "speed": "Speed", "accuracy": "Accuracy", "balanced": "Balanced", "dance-style": "Dance", "fitness": "Fitness"}
GENRES = {"electronic": "Electronic", "dance": "Dance music", "house": "House", "techno": "Techno", "trance": "Trance", "drum-and-bass": "Drum and bass", "dubstep": "Dubstep",
          "hardcore": "Hardcore", "speedcore": "Speedcore", "nightcore": "Nightcore", "pop": "Pop", "k-pop": "K-pop", "j-pop": "J-pop", "j-rock": "J-rock", "anime": "Anime",
          "vocaloid": "Vocaloid", "rock": "Rock", "metal": "Metal", "punk": "Punk", "alternative": "Alternative", "indie": "Indie", "hip-hop-rap": "Hip hop",
          "rb": "R&B", "soul": "Soul", "funk-disco": "Funk", "jazz": "Jazz", "swing": "Swing", "classical-orchestral": "Classical", "ambient": "Ambient", "instrumental": "Instrumental",
          "folk-acoustic": "Folk", "video-game-soundtrack": "Video games", "tv-movie-soundtrack": "TV and film", "holiday": "Holiday", "kids-family": "Kids", "comedy-meme": "Comedy"}
opts = lambda d: [dict(value=k, label=v) for k, v in d.items()]
span = lambda key, label, lo, hi, step, a, b, help="": dict(key=key, group="kind", label=label, type="span", min=lo, max=hi, step=step, default=[a, b], help=help)
FILTERS = [
    dict(key="vouched", group="quality", label="Trusted maps only", type="select", default="trusted", help="BeatSaver verifies experienced mappers, and its curators pick out good maps.",
         options=opts({"trusted": "Verified, curated or ranked", "verified": "Verified mappers only", "curated": "Curated only", "both": "Verified or curated", "any": "Off, anyone's maps"})),
    dict(key="jokes", group="quality", label="Leave out joke maps", type="switch", default=True, help="Shitposts, memes and troll maps, by their tags, name and description."),
    dict(key="clean", group="quality", label="Leave out badly playing maps", type="switch", default=True, help="Difficulties with far more resets, twisted wrists or odd moves than ranked maps have. Judged from the notes."),
    dict(key="ranked", group="quality", label="Ranked", type="select", default="any", help="", options=opts({"any": "Ranked or not", "ranked": "Ranked anywhere", "scoresaber": "Ranked on ScoreSaber",
                                                                                                          "beatleader": "Ranked on BeatLeader", "unranked": "Not ranked"})),
    dict(key="likes", group="quality", label="Liked by at least", type="number", min=0, max=100, step=1, default=90, unit="%", help="The best liked are taken first. Ranked maps are let in whatever their votes."),
    dict(key="votes", group="quality", label="Votes, at least", type="number", min=0, max=5000, step=10, default=50, unit="", help=""),
    dict(key="levels", group="kind", label="Difficulties", type="tags", default=[], help="Only learns from these. None picked means all five.", options=opts(LEVELS)),
    dict(key="styles", group="kind", label="Style", type="tags", default=[], help="Maps with any of these tags. None means every style.", options=opts(STYLES)),
    span("stars", "Stars", 0, 16, .5, 0, 16, "At least one difficulty has to be in this range. The map's other difficulties are kept too."),
    span("bpm", "BPM", 0, 400, 5, 0, 400),
    span("minutes", "Length in minutes", .5, 15, .5, 1, 7),
    span("years", "Uploaded in", 2018, 2026, 1, 2020, 2026, "Maps from after bsgen 1.5.3 came out are kept aside for testing."),
    dict(key="genres", group="kind", label="Music", type="tags", default=[], against="not_genres", help="Click once to get only that music, twice to leave it out.", options=opts(GENRES)),
    dict(key="not_genres", group="kind", label="Not this music", type="tags", default=[], help="", options=opts(GENRES)),
    dict(key="mappers", group="who", label="Only these mappers", type="text", default="", help="Names with commas between them.", placeholder="Everyone"),
    dict(key="not_mappers", group="who", label="Not these mappers", type="text", default="", help="", placeholder="Nobody"),
    dict(key="words", group="who", label="Not with these words", type="text", default="", help="Leaves out maps with any of them in the name or description. Commas between them.", placeholder="For example: remix, nightcore"),
    dict(key="per_song", group="who", label="Maps of one song", type="number", min=1, max=10, step=1, default=2, unit="at most", help=""),
    dict(key="per_mapper", group="who", label="Maps by one mapper", type="number", min=0, max=1000, step=5, default=0, unit="at most", help="So one busy mapper can't set the style. 0 means no limit."),
]
GROUPS = dict(quality="Quality", kind="Kind of map", who="Mappers and names")


def check(given, filters=FILTERS):
    """Fills in what is missing and forces the rest into range."""
    out = {}
    for f in filters:
        v = given.get(f["key"], f["default"])
        if f["type"] == "span":
            v = v if isinstance(v, (list, tuple)) and len(v) == 2 else f["default"]
            v = sorted(min(max(float(d if x is None else x), f["min"]), f["max"]) for x, d in zip(v, f["default"]))
        elif f["type"] == "number":
            v = min(max(float(f["default"] if v is None else v), f["min"]), f["max"])
        elif f["type"] == "switch":
            v = bool(v)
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
    """Maps newer than bsgen 1.5.3: the curated ones, then well liked ones by verified mappers. More songs show smaller differences between models."""
    rows, page, want = {}, 0, [dict(curated="true"), dict(verified="true", minRating="0.8")]
    while len(rows) < limit and want:
        q = urllib.parse.urlencode({"sortOrder": "Latest", "from": UNSEEN_FROM, **want[0], "pageSize": 100})
        docs = get_json(f"{API}/search/text/{page}?{q}").get("docs", [])
        if not docs:
            want, page = want[1:], 0
            continue
        for d in docs:
            if d["id"] in rows:
                continue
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


@functools.lru_cache(1)
def vouched():
    """(ids of verified mappers, ids of curated maps)"""
    with np.load(VOUCHED) as z:
        return frozenset(z["mappers"].tolist()), frozenset(z["maps"].tolist())


@functools.lru_cache(1)
def table(path, changed):
    """The snapshot without what never fits: other modes, mods, machine-made maps and whatever came out after bsgen 1.5.3."""
    import pandas as pd
    m = pd.read_parquet(path, columns=["id", "hash", "name", "description", "song_name", "song_author", "level_author", "uploader_id", "uploader_name", "uploaded", "duration_s", "bpm", "automapper",
                                       "declared_ai", "scoresaber_ranked", "beatleader_ranked", "upvotes", "downvotes", "tags", "has_noodle", "has_mapping_extensions", "has_vivify"])
    m["tags"] = [frozenset(t) if t is not None else frozenset() for t in m.tags]
    m["day"] = m.uploaded.astype(str)
    m = m[~m.automapper & ~m.has_noodle & ~m.has_mapping_extensions & ~m.has_vivify & (m.day < UNSEEN_FROM) & np.array([not t & SKIP_TAGS and "ai" not in t for t in m.tags], bool)
          & m.declared_ai.astype("string").fillna("None").isin(["None", ""])].copy()
    who, picked = vouched()
    votes = m.upvotes + m.downvotes
    m["votes"], m["quality"] = votes, (m.upvotes + 5) / (votes + 10)
    m["is_ranked"] = m.scoresaber_ranked | m.beatleader_ranked
    m["verified"] = m.uploader_id.isin(who)
    m["curated"] = [int(i, 16) in picked for i in m.id]
    m["text"] = (m.name.fillna("") + " " + m.song_name.fillna("") + " \n" + m.description.fillna("")).astype(str)
    # a ranked map can joke in its description, and a comedy song is no bad map by itself, so the tag only counts when nobody vouched for the map
    m["joke"] = ~m.is_ranked & (m.text.str.contains(JOKES) | (np.array(["comedy-meme" in t for t in m.tags], bool) & ~m.curated))
    m["key"] = [song_key(a, b) for a, b in zip(m.song_name, m.song_author)]
    m["people"] = [frozenset(re.split(r"\s*(?:,|&|\+|/)\s*", str(a).lower())) | {str(a).lower(), str(b).lower()} for a, b in zip(m.level_author, m.uploader_name)]
    return m.drop(columns=["description", "name", "automapper", "has_noodle", "has_mapping_extensions", "has_vivify", "declared_ai"])


def words(s):
    return {x.strip().lower() for x in s.split(",") if x.strip()}


def matching(folder, f):
    """The snapshot's rows that pass the filters, with their quality."""
    path = snapshot(folder)
    m = table(str(path), path.stat().st_mtime)
    lo, hi = f["minutes"]
    ok = m.duration_s.between(lo * 60, hi * 60)
    top = dict((x["key"], x) for x in FILTERS)
    if f["years"][0] > 2018:
        # the default start keeps to June 2020 on, after the game's map format and mapping habits settled
        ok &= m.day >= (f"{f['years'][0]:.0f}-06-01" if f["years"][0] == 2020 else f"{f['years'][0]:.0f}")
    ok &= m.day < f"{f['years'][1] + 1:.0f}"
    if f["bpm"] != [top["bpm"]["min"], top["bpm"]["max"]]:
        ok &= m.bpm.between(*f["bpm"])
    for k in ("styles", "genres"):
        if f[k]:
            ok &= np.array([not t.isdisjoint(f[k]) for t in m.tags], bool)
    if f["not_genres"]:
        ok &= np.array([t.isdisjoint(f["not_genres"]) for t in m.tags], bool)
    if f["mappers"]:
        ok &= np.array([not p.isdisjoint(words(f["mappers"])) for p in m.people], bool)
    if f["not_mappers"]:
        ok &= np.array([p.isdisjoint(words(f["not_mappers"])) for p in m.people], bool)
    if f["words"]:
        ok &= ~m.text.str.contains("|".join(rf"(?<!\w){re.escape(w)}(?!\w)" for w in words(f["words"])) or r"$^", case=False)
    if f["jokes"]:
        ok &= ~m.joke
    ss, bl = m.scoresaber_ranked, m.beatleader_ranked
    ok &= {"any": ss | True, "ranked": ss | bl, "scoresaber": ss, "beatleader": bl, "unranked": ~(ss | bl)}[f["ranked"]]
    ok &= {"any": ss | True, "trusted": m.verified | m.curated | ss | bl, "verified": m.verified, "curated": m.curated, "both": m.verified | m.curated}[f["vouched"]]
    return m[ok & (m.is_ranked | ((m.quality > f["likes"] / 100) & (m.votes >= f["votes"])))].copy()


def pick(folder, f, seed=0, skip=()):
    """The maps that pass, best rated first, with no more of one song or mapper than asked for."""
    m = matching(folder, f)
    m["weight"] = m.quality + 0.05 * m.is_ranked
    m = m.sample(frac=1, random_state=seed).sort_values("weight", ascending=False, kind="stable")
    if skip:
        m = m[~m.key.isin(set(skip))]
    m = m[m.groupby("key").cumcount() < f["per_song"]]
    return m[m.groupby("uploader_id").cumcount() < f["per_mapper"]] if f["per_mapper"] else m


def train_rows(folder, limit, skip_songs=(), filters=None, seed=0):
    """The best-rated mod-free human maps that pass the filters, ranked ones first in line."""
    m = pick(folder, check(filters or {}), seed, skip_songs)
    return [dict(id=r.id, hash=r.hash, song=r.song_name, author=r.song_author, mapper=r.level_author, uploaded=str(r.uploaded), duration=int(r.duration_s),
                 ranked=bool(r.is_ranked), split="train", quality=float(r.quality)) for r in (m[:limit] if limit else m).itertuples()]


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

"""Maps like a mapper from BeatSaver, whoever it is.

Their best liked maps are read (only the note files, not the songs) and counted: which place and cut follows which, how dense, technical and hard they map
at each star level, how many walls, bombs and arcs they use. While a map is written, the map model is nudged by how those counts differ from everyone's.

Measured on maps of four mappers that their counts had not seen, this makes each of them easier to guess for the model (0.006 to 0.025 nats a note), about half
of what the model gains from knowing a mapper by name. Past a strength of about 0.5 it starts to get worse, so that is where the setting's 100% is.
"""
import functools
import io
import json
import re
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import paths, playtest
from .data import catalog

MAPS = 20  # read at most
FEWEST = 2  # maps without which there is no style to speak of
STARS = (3, 5, 7, 9)  # the bands everyone's counts are kept in
FIRST, NEXT = 600, 200  # how many notes the general counts weigh against a mapper's: of any place, and after one place
STRENGTH = 0.5
KNOWN = 0.3  # next to the model's own idea of a mapper it knows by name
FAR = 0.3  # at most this far from usual ratings, as a log ratio
CDN = "https://r2cdn.beatsaver.com/{}.zip"
# a cell and cut as one number, and the same in a mirror: everything is counted as the right hand would play it
MIRROR = np.array([(c // 4 * 4 + 3 - c % 4) * 9 + [0, 1, 3, 2, 5, 4, 7, 6, 8][d] for c in range(12) for d in range(9)])
VALUE = re.compile(r"^(.*?)(?: #(\d{1,9}))?$", re.S)
SHARE = re.compile(r"(.+?) #(\d{1,9}) @(\d{1,3})(?: \+ |$)", re.S)
MIXED = 4  # mappers in one mix at most


def split(value):
    """("Joetastic", 58338) from the setting "Joetastic #58338"; the number is missing for a name only the model knows."""
    name, number = VALUE.match((value or "").strip()).groups()
    return name.strip(), int(number) if number else None


def parts(value):
    """[(name, id, share)] of the setting: one mapper, or a mix such as "Joetastic #58338 @60 + ramenator05 #4232648 @40". The shares add up to 1."""
    value = (value or "").strip()
    got = [(n.strip(), int(i), int(w)) for n, i, w in SHARE.findall(value)]
    if not got or len(SHARE.sub("", value)):
        name, who = split(value)
        return [(name, who, 1.0)] if name else []
    alike = {}
    for n, i, w in got[:MIXED]:
        alike[i] = (n, alike.get(i, (n, 0))[1] + w)
    whole = sum(w for _, w in alike.values())
    return [(n, i, w / whole) for i, (n, w) in alike.items() if w] if whole else []


# mixes somebody saved

def _mixes():
    return paths.HOME / "mappers" / "mixes.json"


def mixes():
    """{name: value}"""
    try:
        return {str(k): str(v) for k, v in json.loads(_mixes().read_text(encoding="utf-8")).items() if parts(v)}
    except (OSError, ValueError, AttributeError):
        return {}


def save_mix(name, value):
    """Keeps a mix under a name; without a value the name is forgotten."""
    name = re.sub(r"[\x00-\x1f]", "", str(name)).strip()[:60]
    have = mixes()
    if not name:
        raise ValueError("Give the mix a name.")
    if value:
        if len(parts(value)) < 2:
            raise ValueError("Pick at least two mappers.")
        if len(have) >= 100 and name not in have:
            raise ValueError("That's a hundred mixes. Delete one first.")
        have[name] = str(value)[:400]
    else:
        have.pop(name, None)
    _mixes().parent.mkdir(parents=True, exist_ok=True)
    tmp = _mixes().with_suffix(".part")
    tmp.write_text(json.dumps(have, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_mixes())
    return have


# the list

def person(d):
    s = d.get("stats") or {}
    pic = str(d.get("avatar") or "")
    return dict(id=int(d["id"]), name=str(d["name"]), pic=pic if pic.startswith("https://cdn.beatsaver.com/") else None, maps=s.get("totalMaps") or 0, likes=s.get("totalUpvotes") or 0, ranked=s.get("rankedMaps") or 0,
                score=s.get("avgScore"), bpm=s.get("avgBpm"), verified=bool(d.get("verifiedMapper")), curator=bool(d.get("curator")), last=(s.get("lastUpload") or "")[:10])


def people(words="", page=0, sort="likes"):
    """Mappers on BeatSaver, the most liked first."""
    q = dict(q=words.strip()[:80], sort={"likes": "UPVOTES", "maps": "MAPS", "ranked": "RANKED_MAPS"}.get(sort, "UPVOTES"), order="DESC", minMaps=FEWEST)
    got = catalog.get_json(f"{catalog.API}/users/search/{max(int(page), 0)}?{urllib.parse.urlencode(q)}", tries=2)
    out = [person(d) for d in got.get("docs", []) if (d.get("stats") or {}).get("totalMaps")]
    return dict(people=out, more=len(got.get("docs", [])) >= 20)


# reading maps

class Remote(io.RawIOBase):
    """A file on a server, read in pieces."""
    PIECE = 1 << 17

    def __init__(self, url):
        self.url, self.at, self.pieces = url, 0, {}
        with self._ask("bytes=0-0") as r:
            self.whole = r.read() if r.status == 200 else None
            self.size = len(self.whole) if self.whole is not None else int(r.headers["Content-Range"].rsplit("/", 1)[1])

    def _ask(self, span):
        return urllib.request.urlopen(urllib.request.Request(self.url, headers=dict(catalog.AGENT, Range=span)), timeout=60)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, to, how=0):
        self.at = to + (0 if how == 0 else self.at if how == 1 else self.size)
        return self.at

    def readinto(self, b):
        k = self.at // self.PIECE
        if self.at >= self.size:
            return 0
        if self.whole is not None:
            part = self.whole[self.at:self.at + len(b)]
        else:
            if k not in self.pieces:
                with self._ask(f"bytes={k * self.PIECE}-{min((k + 1) * self.PIECE, self.size) - 1}") as r:
                    self.pieces[k] = r.read() if r.status == 206 else r.read()[k * self.PIECE:(k + 1) * self.PIECE]
            part = self.pieces[k][self.at - k * self.PIECE:][:len(b)]
        b[:len(part)] = part
        self.at += len(part)
        return len(part)


def good(d, who):
    """Whether a map says something about how this person maps: made by hand, by them, without mods, and not a joke."""
    v, tags = d["versions"][-1], set(d.get("tags") or [])
    return (d["uploader"]["id"] == who and not d.get("automapper") and d.get("declaredAi") in (None, "None") and not tags & catalog.SKIP_TAGS
            and not catalog.JOKES.search(f"{d.get('name')} {d.get('description')}")
            and any(x["characteristic"] == "Standard" and not x.get("ne") and not x.get("me") for x in v["diffs"]))


def best(who, name, most=MAPS):
    """Their best liked maps, one of each song."""
    out, songs = [], set()
    for page in range(3):
        q = urllib.parse.urlencode(dict(q=f"mapper:{name}", order="Rating", pageSize=50))
        docs = catalog.get_json(f"{catalog.API}/search/text/{page}?{q}", tries=2).get("docs", [])
        out += docs
        if len(docs) < 50 or sum(good(d, who) for d in out) >= most:
            break
    if sum(good(d, who) for d in out) < FEWEST:  # names with spaces or signs the search trips over
        for page in range(3):
            docs = catalog.get_json(f"{catalog.API}/maps/uploader/{who}/{page}", tries=2).get("docs", [])
            out += docs
            if not docs:
                break
    keep = []
    for d in out:
        key = catalog.song_key(d["metadata"]["songName"], d["metadata"]["songAuthorName"])
        if good(d, who) and key not in songs:
            songs.add(key)
            keep.append(d)
    return keep[:most]


def count(notes):
    """108 x 108: how often a place and cut follows another, as the right hand sees it."""
    one, _ = playtest.moves(np.sort(notes, order=["time", "color"]))
    one, out = one.astype(int), np.zeros((108, 108))
    np.add.at(out, (one[:, 1] * 9 + one[:, 2], one[:, 3] * 9 + one[:, 4]), 1)
    return out


def read(z):
    """(counts, [what each difficulty is like]) of a map."""
    from bsgen import beatmap, rating
    info, total, rows = beatmap.read_info(z), np.zeros((108, 108)), []
    for m in info.difficulties:
        if m["characteristic"].lower() != "standard":
            continue
        try:
            d = beatmap.read_difficulty(z, info, "Standard", m["difficulty"])
        except Exception:
            continue
        n = d.notes
        if len(n) < 60 or np.any((n["line"] < 0) | (n["line"] > 3) | (n["layer"] < 0) | (n["layer"] > 2) | (n["cut_dir"] < 0) | (n["cut_dir"] > 8)):
            continue
        est = rating.estimate(n, d.njs or 16.0, n["time"])
        if est is None:
            continue
        secs = max(float(np.ptp(n["time"])), 1.0)
        c = count(n)
        total += c
        rows.append(dict(stars=round(est[0], 2), tech=round(est[1], 2), pass_rating=round(est[2], 2), nps=round(len(n) / secs, 2), hps=round(len(np.unique(np.round(n["time"], 3))) / secs, 2),
                         njs=d.njs, notes=len(n), moves=int(c.sum()), version=d.version, bombs=len(d.bombs), walls=len(d.walls), arcs=d.n_arcs, chains=d.n_chains, n_beats=0, seconds=round(secs, 1)))
    return total, rows


def file_of(who):
    return paths.HOME / "mappers" / f"{int(who)}.npz"


def learn(who, name, log=lambda m: None, progress=None, check=lambda: None, fresh=False):
    """Reads a mapper's maps, once. Returns what is known about them."""
    path = file_of(who)
    if path.exists() and not fresh:
        try:
            return about(who)
        except Exception:
            path.unlink()
    log(f"getting to know {name} from their best liked maps")
    try:
        docs = best(who, name)
    except OSError:
        raise ValueError(f"BeatSaver couldn't be asked for the maps of {name}. Check the internet connection, or set Map like to Anyone.") from None
    if len(docs) < FEWEST:
        raise ValueError(f"{name} has too few maps on BeatSaver to learn a style from: only maps made by hand, without mods, with a Standard difficulty count.")
    total, rows, titles, done = np.zeros((108, 108)), [], [], 0

    def one(d):
        check()
        for k in range(2):
            try:
                with zipfile.ZipFile(io.BufferedReader(Remote(CDN.format(d["versions"][-1]["hash"].lower())), 1 << 16)) as z:
                    return read(z)
            except OSError:
                time.sleep(1 + k)
            except Exception:
                break
        return None
    with ThreadPoolExecutor(4) as pool:
        for d, got in zip(docs, pool.map(one, docs)):
            done += 1
            if progress:
                progress(done, len(docs))
            if got and got[1]:
                total += got[0]
                rows += got[1]
                titles.append(d["metadata"]["songName"][:80])
    if len(titles) < FEWEST:
        raise ValueError(f"The maps of {name} couldn't be read. Is the internet connection working?")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part.npz")
    np.savez_compressed(tmp, moves=total.astype(np.int32), about=json.dumps(dict(id=int(who), name=name, rows=rows, titles=titles, at=round(time.time()))))
    tmp.replace(path)
    got = about(who)
    log(f"{name}: {len(titles)} maps, {got['notes']:,} notes" + (", " + ", ".join(got["traits"]) if got["traits"] else ""))
    return got


def load(who):
    with np.load(file_of(who)) as z:
        return z["moves"].astype(float), json.loads(str(z["about"]))


# what it does to a map

@functools.lru_cache(1)
def everyone():
    """(chance of a place and cut by star band, chance after another place and cut)"""
    with np.load(Path(__file__).with_name("styles.npz")) as z:
        bands = z["bands"].astype(float)
    with np.load(playtest.TABLE) as z:
        after = np.maximum(z["one"].astype(float), 0).sum(0).reshape(108, 108) + 1e-4
    bands += 0.02 * bands.sum(1, keepdims=True) / 108
    return bands / bands.sum(1, keepdims=True), (after + 20 * after.sum(0) / after.sum()) / (after.sum(1, keepdims=True) + 20)


def leaning(moves, rows):
    """109 x 108: log of how much likelier this mapper puts a note there than people do, after each place and cut; the last row after nothing."""
    bands, after = everyone()
    usual = sum(r["moves"] * bands[np.searchsorted(STARS, r["stars"])] for r in rows)
    usual = usual / usual.sum()
    mine = moves.sum(0)
    first = np.log((mine + FIRST * usual) / (mine.sum() + FIRST) / usual)
    tilt = after * np.exp(first)
    tilt /= tilt.sum(1, keepdims=True)
    then = np.log((moves + NEXT * tilt) / (moves.sum(1, keepdims=True) + NEXT) / after)
    return np.vstack([then, first])


def push(right):
    """What the sampler calls before it picks a note, from 109 x 108 numbers for the right hand that are added to what the model thinks."""
    import torch

    from bsgen.tokens import VOCAB
    back = np.r_[MIRROR, 108]
    bias = [torch.from_numpy(x.astype(np.float32)) for x in (right[back][:, MIRROR], right)]
    start = [VOCAB.note0, VOCAB.note0 + 108]

    def lean(lg, rules):
        for i, r in enumerate(rules):
            h = r.need_note
            if h is not None:
                lg[i, start[h]:start[h] + 108] += bias[h][int(r.prev_note[h])].to(lg.device)
    return lean


def steering(value, known=(), amount=1.0, log=lambda m: None, check=lambda: None, fetch=True):
    """(name for the model or None, hook or None, what is known about them or None) for the setting "Map like". For a mix, the hook is the mean of
    everyone's by their shares, which makes likely what all of them do and rules out what one of them never does."""
    who = parts(value)
    if not who:
        return None, None, None
    told = who[0][0].lower() if len(who) == 1 and who[0][0].lower() in known else None
    if amount <= 0 or any(i is None or not fetch and not file_of(i).exists() for _, i, _ in who):
        return told, None, None
    lean, got = np.zeros((109, 108)), []
    for name, i, share in who:
        about_them = learn(i, name, log, check=check)
        moves, d = load(i)
        lean += share * leaning(moves, d["rows"])
        got.append(dict(about_them, rows=d["rows"], share=share))
    if len(got) > 1:
        log("a mix of " + ", ".join(f"{g['name']} {g['share']:.0%}" for g in got))
    return told, push(lean * (KNOWN if told else STRENGTH) * amount), got


def near(rows, stars):
    w = np.array([r["notes"] * np.exp(-abs(r["stars"] - stars) / 1.5) for r in rows])
    return w / w.sum() if w.sum() > 0 else np.full(len(rows), 1 / max(len(rows), 1))


def rates_of(got, stars):
    """rates() of everyone in a mix, by their shares."""
    each = [(rates(g["rows"], stars), g["share"]) for g in got]
    return {k: float(np.exp(sum(w * np.log(r[k]) for r, w in each))) for k in each[0][0]}


def amounts_of(got, stars, edges):
    """amounts() of everyone in a mix: the middle one by their shares."""
    each, out = [(amounts(g["rows"], stars, edges), g["share"]) for g in got], {}
    for f in ("walls", "bombs", "arcs"):
        x = sorted((a[f], w) for a, w in each if f in a)
        if sum(w for _, w in x) > 0.5:
            out[f] = next(v for k, (v, _) in enumerate(x) if sum(w for _, w in x[:k + 1]) >= sum(w for _, w in x) / 2)
    return out


def rates(rows, stars):
    """{"hps", "tech", "pass"}: how many times the usual a mapper's maps of about these stars have. Careful with few maps."""
    with np.load(Path(__file__).with_name("styles.npz")) as z:
        at, usual = z["stars"], z["usual"]  # the middle of 1,620 maps on BeatSaver
    w, out = near(rows, stars), {}
    for n, (k, mine) in enumerate((("hps", "nps"), ("tech", "tech"), ("pass", "pass_rating"))):
        x = [np.log(max(r[mine], 0.1) / max(float(np.interp(r["stars"], at, usual[:, n])), 0.1)) for r in rows]
        out[k] = float(np.exp(np.clip(w @ np.array(x) * len(rows) / (len(rows) + 4), -FAR, FAR)))
    return out


def amounts(rows, stars, edges):
    """{"walls", "bombs", "arcs"}: none, rare, normal or lots (0 to 3), as this mapper does at these stars."""
    from bsgen.data import row_amounts
    w, got = near(rows, stars), [row_amounts(r, edges) for r in rows]
    out = {}
    for f in ("walls", "bombs", "arcs"):
        x = [(a[f], v) for a, v in zip(got, w) if a[f] is not None]
        if x:
            level, part = max(((k, sum(v for a, v in x if a == k)) for k in {a for a, _ in x}), key=lambda p: p[1])
            if part > 0.5 * sum(v for _, v in x):
                out[f] = int(level)
    return out


def about(who):
    """For the app: what is known, and what stands out."""
    moves, d = load(who)
    rows = d["rows"]
    bands, _ = everyone()
    usual = sum(r["moves"] * bands[np.searchsorted(STARS, r["stars"])] for r in rows)
    traits = stands_out(moves.sum(0) / max(moves.sum(), 1), usual / usual.sum())
    mid = float(np.average([r["stars"] for r in rows], weights=[r["notes"] for r in rows]))
    for k, word in (("tech", "technical"), ("hps", "dense")):
        v = rates(rows, mid)[k]
        if abs(np.log(v)) > 0.1:
            traits.append(f"{'more' if v > 1 else 'less'} {word}")
    return dict(id=d["id"], name=d["name"], maps=len(d["titles"]), titles=d["titles"], notes=int(sum(r["notes"] for r in rows)), stars=[min(r["stars"] for r in rows), max(r["stars"] for r in rows)],
                traits=traits, at=d["at"])


def stands_out(mine, usual, most=3):
    """["more crossed hands", ...]: where two spreads over the 108 places and cuts differ most."""
    cell, cut = np.arange(108) // 9, np.arange(108) % 9
    at = dict([("top row", cell >= 8), ("middle row", (cell >= 4) & (cell < 8)), ("crossed hands", cell % 4 <= 1), ("outer lanes", cell % 4 == 3), ("diagonal cuts", (cut >= 4) & (cut < 8)),
               ("sideways cuts", (cut == 2) | (cut == 3)), ("dots", cut == 8)])
    traits = sorted(((float(np.log((mine[m].sum() + 0.005) / (usual[m].sum() + 0.005))), k) for k, m in at.items()), key=lambda t: -abs(t[0]))
    return [f"{'more' if v > 0 else 'fewer' if k.endswith(('s', 'hands')) else 'less'} {k}" for v, k in traits if abs(v) > 0.18][:most]


# learning in the background, so it is ready when a map is made

jobs = {}
lock = threading.Lock()


def ready(who, name):
    """Starts reading a mapper's maps if that hasn't happened. Returns dict(state, done, of, about, error)."""
    who = int(who)
    with lock:
        j = jobs.get(who)
        if j and (j["state"] == "working" or j["state"] == "ready" and file_of(who).exists()):
            return j
        if file_of(who).exists():
            try:
                jobs[who] = dict(state="ready", about=about(who))
                return jobs[who]
            except Exception:
                file_of(who).unlink()
        j = jobs[who] = dict(state="working", done=0, of=0)

    def work():
        try:
            jobs[who] = dict(state="ready", about=learn(who, name, progress=lambda a, b: j.update(done=a, of=b)))
        except Exception as e:
            jobs[who] = dict(state="failed", error=str(e) if isinstance(e, ValueError) else f"BeatSaver didn't answer: {e}")
    threading.Thread(target=work, daemon=True).start()
    return j

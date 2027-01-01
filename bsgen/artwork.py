"""Which song a file is, and its cover. Names come from the tags, the file name or the video title (names.py), and are then
looked up in the catalogues of Deezer, Apple and MusicBrainz. Only a match that fits in several ways is used by itself."""
import io
import json
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import Future
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from . import names

HEADERS = {"User-Agent": "bsgen2/1.0"}
MAX_IMAGE = 12 * 1024 * 1024
PATIENCE = 25  # seconds a finished map waits for its cover
_lock = threading.Lock()
_last_request = 0.0


def start(guesses, duration=None, picture=None, offline=False, video=None):
    """Looks for the song while the map is made. `guesses`: [(title, artist)], the likeliest first."""
    job = Future()
    job.set_running_or_notify_cancel()

    def work():
        try:
            job.set_result(dict(identify(guesses, duration, picture, offline, video), looked=not offline))
        except Exception as error:
            job.set_exception(error)

    threading.Thread(target=work, name="cover", daemon=True).start()
    return job


def finish(job, log=print):
    """The cover with the AI mark, and the song that was found or None."""
    try:
        found = job.result(timeout=PATIENCE)
    except Exception:
        log("cover: couldn't look for it; using the plain cover")
        return plain(), None
    hit = found["hit"]
    if found["looked"]:
        log(f"song: found {hit['title']} by {hit['artist']} on {hit['source']}" if hit else "song: not found online for certain; keeping the names it came with")
    if found["cover"]:
        try:
            cover = badge(found["cover"])
            log("cover: " + {"file": "the one that came with the song", "video": "from the video"}.get(found["from"], f"from {found['from']}"))
            return cover, hit
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
    log("cover: none found; using the plain cover")
    return plain(), hit


def _heard(path):
    """(tags, seconds, picture) of an audio file. Only needs ffmpeg itself: the app's own copy comes without ffprobe."""
    run = lambda *a: subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", *a], capture_output=True, timeout=20)
    tags, seconds, picture = {}, None, None
    try:
        told = run("-i", str(path), "-map", "0:a:0", "-c", "copy", "-map_metadata:g", "0:g", "-f", "ffmetadata", "-")
        said = told.stderr.decode("utf-8", "replace")
        # MP3, M4A and FLAC keep their tags with the file, and Ogg with the sound in it
        for part in (run("-i", str(path), "-map_metadata:g", "0:s:a:0", "-f", "ffmetadata", "-"), told):
            text = re.sub(r"\\\n", " ", part.stdout.decode("utf-8", "replace")).split("\n[")[0]
            for line in text.splitlines()[1:]:
                key, _, value = re.sub(r"\\([=;#\\])", lambda m: "\0" + str("=;#\\".index(m[1])), line).partition("=")
                value = re.sub("\0(.)", lambda m: "=;#\\"[int(m[1])], value).strip()
                if value:
                    tags[key.strip().lower()] = value
        if m := re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", said):
            seconds = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
        if re.search(r"Stream #.*Video:.*\(attached pic\)", said):
            picture = run("-v", "error", "-i", str(path), "-map", "0:v:0", "-frames:v", "1", "-vf",
                          "scale='min(1000,iw)':'min(1000,ih)':force_original_aspect_ratio=decrease", "-f", "image2pipe", "-c:v", "png", "-").stdout or None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return tags, seconds, picture


def read(path, name=None):
    """What a file says about itself: dict(guesses, title, artist, seconds, picture). `name`: what the file was called, if `path` was renamed."""
    tags, seconds, picture = _heard(path)
    title = (tags.get("title") or "").strip()
    if names.NOTHING.fullmatch(title):
        title = ""
    file = Path(name or path).stem
    artist = tags.get("artist") or tags.get("album_artist") or ""
    out = names.guesses(title or file, tags.get("channel", ""), artist)
    if title:  # the file name may know better, such as when a tag holds only half of it
        out += [g for g in names.guesses(file) if g[1] and g not in out][:2] if not re.fullmatch(r"youtube_[\w-]{11}", file) else []
    return dict(guesses=out, title=out[0][0], artist=out[0][1], seconds=seconds, picture=picture)


def song_info(path):
    """(title, artist, seconds, picture) as the file has them."""
    r = read(path)
    return r["title"], r["artist"], r["seconds"], r["picture"]


def _get(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=5)


def _json(url, params=None):
    with _get(url, params) as response:
        return json.loads(response.read(MAX_IMAGE))


def _download(url):
    with _get(url) as response:
        data = response.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:
        raise ValueError("Cover image is too large")
    return data


def _quoted(text):
    return '"' + re.sub(r'([+\-!(){}\[\]^"~*?:\\/|&])', r'\\\1', text) + '"'


def _catalog(entity, params):
    global _last_request
    with _lock:
        for attempt in range(2):
            time.sleep(max(0, (2.5 if attempt else 1.1) - (time.monotonic() - _last_request)))
            _last_request = time.monotonic()
            try:
                return _json(f"https://musicbrainz.org/ws/2/{entity}/", {"fmt": "json", **params})
            except urllib.error.HTTPError as error:
                if not attempt and error.code in (429, 503):
                    continue
                raise


def _song(title, artist, seconds, cover, source, small=None, album=""):
    return dict(title=title or "", artist=artist or "", seconds=seconds or None, cover=cover or None, small=small or cover or None, source=source, album=album or "")


def deezer(words):
    data = _json("https://api.deezer.com/search", {"q": words, "limit": 15})
    if data.get("error"):  # too many questions in a few seconds
        time.sleep(2)
        data = _json("https://api.deezer.com/search", {"q": words, "limit": 15})
    return [_song(d.get("title"), d.get("artist", {}).get("name"), d.get("duration"), d.get("album", {}).get("cover_xl"), "Deezer",
                  d.get("album", {}).get("cover_medium"), d.get("album", {}).get("title")) for d in data.get("data", [])]


def apple(words):
    data = _json("https://itunes.apple.com/search", {"term": words, "entity": "song", "limit": 15})
    art = lambda d, size: (d.get("artworkUrl100") or "").replace("100x100bb", f"{size}x{size}bb")
    return [_song(d.get("trackName"), d.get("artistName"), (d.get("trackTimeMillis") or 0) / 1000, art(d, 1000), "Apple Music", art(d, 200), d.get("collectionName"))
            for d in data.get("results", [])]


def musicbrainz(title, artist, seconds):
    """Slower, and knows more small and Japanese artists. Only asked when the others don't know the song."""
    query = f"recording:{_quoted(names.plain(title))}" + (f" AND artist:{_quoted(artist)}" if artist else "")
    if seconds:
        query += f" AND dur:[{max(0, int((seconds - 8) * 1000))} TO {int((seconds + 8) * 1000)}]"
    out = []
    for r in _catalog("recording", {"query": query, "limit": 10}).get("recordings", []):
        who = "".join(c.get("name", c.get("artist", {}).get("name", "")) + c.get("joinphrase", "") for c in r.get("artist-credit", []) if isinstance(c, dict))
        good = [x for x in r.get("releases", []) if x.get("status", "Official") == "Official"
                and not set(x.get("release-group", {}).get("secondary-types", [])) & {"Compilation", "DJ-mix"}]
        good.sort(key=lambda x: (names.alike(title, x.get("title", "")) < .9, x.get("date") or "9999"))
        art = lambda x, size: f"https://coverartarchive.org/release-group/{x['release-group']['id']}/front-{size}" if x.get("release-group", {}).get("id") else None
        if not r.get("video"):
            out.append(_song(r.get("title"), who, (r.get("length") or 0) / 1000, good and art(good[0], 500), "MusicBrainz", good and art(good[0], 250), good and good[0].get("title")))
    return out


LATIN = re.compile(r"[a-z]", re.I)


def fits(song, guess, seconds=None):
    """(how well a catalogue's song fits a guess from 0 to 1, whether that is enough to be sure)"""
    title, artist = guess
    t, a = max(names.alike(names.plain(x), names.plain(title)) for x in (names.title_of(song["title"]), *song["title"].split(" / "))), names.same_people(song["artist"], artist) if artist else None
    off = abs(song["seconds"] - seconds) if seconds and song["seconds"] else None
    words, found = names.normal(title).split(), names.normal(f"{names.plain(names.title_of(song['title']))} {song['artist']}").split()
    if a is None and len(words) > 1 and (who := names.normal(song["artist"]).split()) and set(who) <= set(words) and len(words) > len(who):
        whole = names.alike(" ".join(words), " ".join(found))  # both are in the name, in some order
        if whole >= .88:
            t, a = whole, 1.0
        elif off is not None and off < 2 and len(found) > len(who) and set(found) <= set(words) and 2 * len(set(found)) >= len(words):
            t, a = .9, 1.0  # only one of two artists
    same = names.kinds(song["title"]) == names.kinds(title)
    if same and "remix" in names.kinds(title):  # by the same person
        x, y = (" ".join(names.BRACKET.findall(v)) for v in (song["title"], title))
        same = not (x and y) or names.alike(x, y) > .6
    same = same or names.kinds(song["title"]) ^ names.kinds(title) <= {"cover", "short", "long"} and t >= .95 and (a or 0) >= .95 and off is not None and off <= 1.5  # only called something else, "Rock" and "Rock Cover"
    score = .55 * t + .35 * (.5 if a is None else a) + .1 * (.5 if off is None else max(0, 1 - off / 12)) - (0 if same else .25)
    close = off is not None and off < 2
    if a is None:
        sure = t >= .92 and same and close
    else:
        far = off is not None and off > max(25, .2 * seconds) and not (t >= .95 and a >= .95)  # the same song, cut or looped
        sure = same and not far and (t >= .84 and a >= .84 or t >= .95 and a >= .7 and close or a >= .95 and t >= .7 and close)
        if not sure and same and a >= .9 and off is not None and off <= 1.5 and bool(LATIN.search(song["title"])) != bool(LATIN.search(title)):
            sure, score = True, max(score, .8)  # the same song, written in another script
    return max(0.0, score), bool(sure)


def match(songs, guesses, seconds=None):
    """(the song it surely is or None, every song worth showing, the best first)"""
    rated = []
    for at, song in enumerate(songs):
        if not names.normal(song["title"]) or not names.normal(song["artist"]):
            continue
        best = max((lambda f: (f[1], f[0] - .04 * n, n))(fits(song, g, seconds)) for n, g in enumerate(guesses))
        rated.append((best[0], round(best[1], 2), bool(song["cover"]), -at, song, best[2]))
    rated.sort(key=lambda r: r[:4], reverse=True)
    sure = [r for r in rated if r[0]]
    if sure and not guesses[sure[0][5]][1]:  # only the title was known: several artists with such a song means it could be any of them
        named = [r for r in sure if not guesses[r[5]][1]]
        whole = names.normal(guesses[sure[0][5]][0])
        if any(names.same_people(r[4]["artist"], sure[0][4]["artist"]) < .8 for r in named) and not set(names.normal(sure[0][4]["artist"]).split()) <= set(whole.split()):
            sure = []
    out, seen = [], set()
    for r in rated:
        key = (names.normal(names.title_of(r[4]["title"])), names.normal(r[4]["artist"]))
        if r[1] >= .35 and key not in seen and r[4]["cover"]:
            seen.add(key)
            out.append(r[4])
    return sure[0][4] if sure else None, out[:8]


def search(guesses, seconds=None, patient=True):
    """(the song or None, others it could be). Asks the catalogues about one guess after the other until one surely fits."""
    songs, asked = [], set()
    guesses = [g for g in guesses if names.normal(g[0])]

    def ask(get, *what):
        try:
            return get(*what)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return []

    wider = [(names.plain(guesses[0][0]), "")] if guesses else []  # by anyone: only to have more to pick from
    for title, artist in guesses[:4] + wider:
        words = f"{re.sub(r'[()]', ' ', artist)} {title if names.kinds(title) else names.plain(title)}".strip()
        key = frozenset(names.normal(words).split())
        if key in asked:
            continue
        asked.add(key)
        for get in (deezer, apple):  # Apple answers few questions a minute, so only what Deezer can't tell
            songs += ask(get, words)
            hit, others = match(songs, guesses, seconds)
            if hit:
                return hit, others
    if patient:
        for title, artist in guesses[:2]:
            songs += ask(musicbrainz, title, artist, seconds)
            hit, others = match(songs, guesses, seconds)
            if hit:
                return hit, others
    return match(songs, guesses, seconds)


def spelled(song):
    """A song's (title, artist) for a map: as the catalogue writes it, without notes about the edition or guests."""
    title = re.sub(r"\s+[-–]\s+(?:(?:\d{4}|digital(?:ly)?|new)\s+)*(?:remaster(?:ed)?|single version|album version|mono|stereo|original mix|radio edit)(?:\s+(?:\d{4}|version|mix))*$", "", song["title"], flags=re.I)
    return names.title_of(title), song["artist"]


def _square(picture):
    """If a picture is a real cover rather than a frame of a video or an icon."""
    try:
        with Image.open(io.BytesIO(picture)) as image:
            w, h = image.size
        return min(w, h) >= 250 and max(w, h) / min(w, h) < 1.12
    except (OSError, ValueError, Image.DecompressionBombError):
        return False


def cover_of(song, small=False):
    try:
        picture = _download(song["small" if small else "cover"])
        with Image.open(io.BytesIO(picture)) as image:
            image.verify()
        return picture
    except (OSError, ValueError, SyntaxError, TypeError, Image.DecompressionBombError):
        return None


def identify(guesses, seconds=None, picture=None, offline=False, video=None):
    """dict(hit, options, cover, from). A square cover in the file is its own. Then the one of the song, and only then a frame of the video."""
    hit, options = (None, []) if offline else search(guesses, seconds)
    if picture and _square(picture):
        return dict(hit=hit, options=options, cover=picture, **{"from": "file"})
    if hit:
        others = [o for o in options if o is not hit and names.same_people(o["artist"], hit["artist"]) > .84 and names.alike(o["title"], hit["title"]) > .9]
        for song in [hit, *others][:3]:
            if song["cover"] and (found := cover_of(song)):
                return dict(hit=hit, options=options, cover=found, **{"from": song["source"]})
    if picture:
        return dict(hit=hit, options=options, cover=picture, **{"from": "file"})
    if video and not offline:
        from .youtube import thumbnail
        if found := thumbnail(video):
            return dict(hit=hit, options=options, cover=found, **{"from": "video"})
    return dict(hit=hit, options=options, cover=None, **{"from": None})


def badge(data):
    with Image.open(io.BytesIO(data)) as source:
        source = ImageOps.exif_transpose(source)
        source.thumbnail((1024, 1024))
        image = ImageOps.fit(source.convert("RGB"), (512, 512), method=Image.Resampling.LANCZOS).convert("RGBA")
    with Image.open(Path(__file__).with_name("assets") / "logo.png") as source:
        logo = source.convert("RGBA")
        logo = logo.crop(logo.getbbox())
        logo.thumbnail((180, 54), Image.Resampling.LANCZOS)
    x, y = 30, 512 - 30 - logo.height
    overlay = Image.new("RGBA", image.size)
    ImageDraw.Draw(overlay).rounded_rectangle(
        (x - 14, y - 11, x + logo.width + 14, y + logo.height + 11), radius=11, fill=(0, 0, 0, 180))
    overlay.alpha_composite(logo, (x, y))
    image = Image.alpha_composite(image, overlay).convert("RGB")
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92)
    return out.getvalue()


def plain():
    x = np.linspace(-1, 1, 512)
    xx, yy = np.meshgrid(x, x)
    base = np.array([16, 16, 20], float)
    red = np.exp(-((xx + 0.9) ** 2 + yy ** 2) / 0.5)[..., None] * np.array([90, 10, 20])
    blue = np.exp(-((xx - 0.9) ** 2 + yy ** 2) / 0.5)[..., None] * np.array([10, 30, 100])
    image = Image.fromarray(np.clip(base + red + blue, 0, 255).astype(np.uint8)).convert("RGBA")
    with Image.open(Path(__file__).with_name("assets") / "logo.png") as source:
        logo = source.convert("RGBA")
        logo = logo.crop(logo.getbbox())
        logo.thumbnail((340, 340), Image.Resampling.LANCZOS)
    image.alpha_composite(logo, ((512 - logo.width) // 2, (512 - logo.height) // 2))
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=92)
    return out.getvalue()

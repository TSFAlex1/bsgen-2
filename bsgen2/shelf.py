"""The two folders of map zips: the library, and maps that were only added to have a replay made of them."""
import glob
import json
import re
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import paths
from .data import catalog

LEVELS = ("Easy", "Normal", "Hard", "Expert", "ExpertPlus")
BIGGEST = 1 << 30  # what a zip may hold once unpacked
CDN = ("https://r2cdn.beatsaver.com/{}.zip", "https://cdn.beatsaver.com/{}.zip")
KEY = re.compile(r"(?:!?bsr\s*)?(?:(?:https?://)?(?:www\.)?beatsaver\.com/maps/|beatsaver://)?([0-9a-f]{1,8})(?:[/?#].*)?", re.I)


def folder(shelf):
    return dict(library=paths.LIBRARY, replays=paths.PLAYED)[shelf]


def key_of(text):
    """The BeatSaver key in what somebody typed: 25f, !bsr 25f or the map's address. None if there is none."""
    m = KEY.fullmatch(str(text).strip())
    return m[1].lower().lstrip("0") or None if m else None


def replays_of(zip_path):
    """Which difficulties have a replay: {difficulty: file}. "Song" must not get what belongs to "Song 2"."""
    zip_path, out = Path(zip_path), {}
    for p in sorted(zip_path.parent.glob(f"{glob.escape(zip_path.stem)} *.bsor")):
        m = re.fullmatch(re.escape(zip_path.stem) + rf"( [\d.]+star)? ({'|'.join(LEVELS)})", p.stem)
        if m and not (m[1] and p.with_name(f"{zip_path.stem}{m[1]}.zip").exists()):
            out.setdefault(m[2], p)
    return {k: out[k] for k in LEVELS if k in out}


def playable(path):
    """Raises ValueError unless it is a map the bot can play. Zips come from anywhere, so nothing is unpacked before its size is known."""
    from . import analysis
    try:
        with zipfile.ZipFile(path) as z:
            size = sum(i.file_size for i in z.infolist())
        if size <= BIGGEST:
            m = analysis.summary(path)
    except Exception:
        raise ValueError("That zip doesn't hold a Beat Saber map.") from None
    if size > BIGGEST:
        raise ValueError("That zip is too big to be a Beat Saber map.")
    if not any(x["mode"].lower() == "standard" for x in m["levels"]):
        raise ValueError(f"{m['title']} has no Standard difficulty. The bot can't play one-saber, 360° or lightshow maps.")
    return m


def spare(shelf, name):
    """A name nothing on the shelf has yet."""
    out, k = name, 2
    while (folder(shelf) / f"{out}.zip").exists():
        out, k = f"{name} {k}", k + 1
    return out


def _ask(url, most):
    with urllib.request.urlopen(urllib.request.Request(url, headers=catalog.AGENT), timeout=90) as r:
        raw = r.read(most + 1)
    if len(raw) > most:
        raise ValueError("That map is over 400 MB.")
    return raw


def fetch(text, most=400 << 20):
    """Gets a map from BeatSaver by its key and puts it with the replays. Returns its name there."""
    key = key_of(text)
    if not key:
        raise ValueError("That isn't a BeatSaver key. It looks like 25f or !bsr 25f.")
    if have := next(paths.PLAYED.glob(f"{key} *.zip"), None):
        return have.stem
    try:
        try:
            d = json.loads(_ask(f"https://api.beatsaver.com/maps/id/{key}", 4 << 20))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ValueError(f"BeatSaver has no map with the key {key}.") from None
            raise
        live = [v for v in d.get("versions") or [] if v.get("state") == "Published"]
        if not live or not re.fullmatch("[0-9a-fA-F]{40}", live[-1].get("hash", "")):
            raise ValueError(f"BeatSaver has no published version of {key}.")
        raw = None
        for k, url in enumerate(CDN):
            try:
                raw = _ask(url.format(live[-1]["hash"].lower()), most)
                break
            except OSError:
                if k == len(CDN) - 1:
                    raise
    except OSError as e:
        raise ValueError(f"BeatSaver couldn't be reached ({e}). Check the internet connection, or upload the map's zip instead.") from None
    title = re.sub(r"[^\w .()&'-]", "_", str((d.get("metadata") or {}).get("songName") or d.get("name") or "map"))
    out = paths.PLAYED / f"{key} {title.strip()[:70].strip(' .') or 'map'}.zip"
    tmp = out.with_name(f"{key}.part")
    tmp.write_bytes(raw)
    try:
        playable(tmp)
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    return out.stem


def playlist(names, title):
    """A Beat Saber playlist (.bplist) of maps in the library. The game's playlist mods find them by their hash once the maps are in the game too."""
    import base64
    import io

    from PIL import Image

    from bsgen import beatmap, bsor
    songs, picture = [], None
    for n in names:
        p = paths.LIBRARY / f"{n}.zip"
        with beatmap.open_map(p) as z:
            info = beatmap.read_info(z)
            if picture is None:
                d = json.loads(z.read(beatmap._member(z, "Info.dat")).decode("utf-8-sig"))
                try:
                    im = Image.open(io.BytesIO(z.read(beatmap._member(z, d.get("_coverImageFilename") or d.get("coverImageFilename") or "cover.jpg")))).convert("RGB")
                    im.thumbnail((256, 256))
                    im.save(b := io.BytesIO(), "JPEG", quality=85)
                    picture = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
                except (OSError, KeyError, beatmap.MapError):
                    pass
        h = bsor.map_hash(p, info)
        songs.append(dict(hash=h, levelid=f"custom_level_{h}", songName=info.song_name, levelAuthorName=info.mapper))
    return dict(playlistTitle=title, playlistAuthor="bsgen 2", playlistDescription="", image=picture or "", songs=songs)

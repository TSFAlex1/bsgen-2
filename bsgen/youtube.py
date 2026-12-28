import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

MAX_MINUTES = 90
HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")


class _Silent:
    debug = warning = error = staticmethod(lambda msg: None)


class YouTubeError(Exception):
    pass


def video_url(text):
    text = (text or "").strip()
    if not re.match(r"^https?://", text, re.I):
        text = "https://" + text if re.match(r"^(?:[\w-]+\.)?(?:youtube\.com|youtu\.be)/", text, re.I) else text
    u = urlparse(text)
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or not any(host == h or host.endswith("." + h) for h in HOSTS):
        return None
    return text


def thumbnail(path):
    import io
    import requests
    from PIL import Image
    m = re.fullmatch(r"youtube_([\w-]{11})\.\w+", Path(path).name)
    if not m:
        return None
    for size in ("maxresdefault", "hqdefault"):
        try:
            r = requests.get(f"https://i.ytimg.com/vi/{m.group(1)}/{size}.jpg", timeout=15)
            if r.status_code != 200:
                continue
            with Image.open(io.BytesIO(r.content)) as im:
                im = im.convert("RGB")
                w, h = im.size
                if h > w * 0.7:
                    h = round(w * 9 / 16)
                    im = im.crop((0, (im.size[1] - h) // 2, w, (im.size[1] + h) // 2))
                s = min(w, h)
                im = im.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2))
                out = io.BytesIO()
                im.save(out, "PNG")
                return out.getvalue()
        except (requests.RequestException, OSError):
            continue
    return None


def song_tags(info):
    title = (info.get("track") or info.get("title") or "").strip()
    artist = (info.get("artist") or info.get("creator") or "").split(",")[0].strip()
    if not artist and not info.get("track"):
        channel = re.sub(r"\s*-\s*Topic$|VEVO$", "", info.get("uploader") or info.get("channel") or "").strip()
        title = re.sub(r"^\s*\d{1,3}\s*[-.)]\s*(?=\D)", "", title)
        left, dash, right = title.partition(" - ")
        if dash and right.strip():
            artist, title = left.strip(), right.strip()
        else:
            artist = channel
    title = re.sub(r"[(\[][^()\[\]]*(?:remaster|version|video|audio|lyric|mv|hd|4k|visuali[sz]er)[^()\[\]]*[)\]]", "",
                   title, flags=re.I)
    return " ".join(title.split()).strip(" -"), artist


def _retag(path, info):
    title, artist = song_tags(info)
    if not title:
        return
    tmp = path.with_name("tagged_" + path.name)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vn", "-c:a", "copy", "-map_metadata", "-1",
           "-metadata:s:a:0", f"title={title}"] + (["-metadata:s:a:0", f"artist={artist}"] if artist else []) + [str(tmp)]
    try:
        if subprocess.run(cmd, capture_output=True, timeout=60).returncode == 0:
            tmp.replace(path)
    except (OSError, subprocess.SubprocessError):
        pass
    tmp.unlink(missing_ok=True)


def _fetch(yt_dlp, target, folder, extra):
    why = []

    def reject(info, incomplete=False):
        if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
            why.append("That's a live stream; only finished videos can be used.")
        elif (info.get("duration") or 0) > MAX_MINUTES * 60:
            why.append(f"That video is {info['duration'] / 60:.0f} minutes long; links can be up to {MAX_MINUTES} "
                       "minutes. For a longer song, upload the audio file instead.")
        return why[-1] if why else None

    opts = {
        "format": "bestaudio/best", "noplaylist": True, "logger": _Silent(), "socket_timeout": 20,
        "outtmpl": str(folder / "%(extractor)s_%(id)s.%(ext)s"), "match_filter": reject, "restrictfilenames": True,
        "js_runtimes": {"deno": {}, "node": {}},
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "vorbis", "preferredquality": "6"},
                           {"key": "FFmpegMetadata", "add_metadata": True}],
    } | extra
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=True)
    except yt_dlp.utils.DownloadError as e:
        return None, re.sub(r"\x1b\[[0-9;]*m", "", str(e))
    if why:
        raise YouTubeError(why[-1])
    if info and "entries" in info:
        info = next(iter(info["entries"]), None)
    if not info:
        return None, "rejected: a live stream, or longer than the limit"
    files = sorted(folder.glob(f"*{info['id']}*.ogg"))
    if files:
        _retag(files[0], info)
    return (files[0], info) if files else (None, "no audio file came out")


def download(text, folder, say=None):
    url = video_url(text)
    if url is None:
        raise YouTubeError("That doesn't look like a YouTube link.")
    try:
        import yt_dlp
    except ImportError:
        raise YouTubeError("YouTube links need yt-dlp: pip install yt-dlp") from None
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path, got = _fetch(yt_dlp, url, folder, {})
    if path:
        return path, None
    raise YouTubeError("Couldn't get that video's audio, so add the audio file instead. YouTube said: "
                       + str(got).replace("ERROR: ", "")[:200])

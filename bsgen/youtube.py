import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse

MAX_MINUTES = 90
HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")


class _Silent:
    debug = warning = error = staticmethod(lambda msg: None)


class YouTubeError(Exception):
    pass


BROWSERS = ("firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium", "whale", "safari")
SIGN_IN = r"sign in|not a bot|--cookies|login"
SIGNED_IN = {"SAPISID", "__Secure-3PAPISID"}  # youtube.com has at least one of these in a signed-in browser


def youtube_cookies(text):
    """Only YouTube's lines of a cookies.txt, so that logins to other sites in the same file are never kept."""
    keep, names = [], set()
    for line in text.splitlines():
        parts = line.rstrip("\r").split("\t")
        host = parts[0].removeprefix("#HttpOnly_").lstrip(".").lower()
        if len(parts) == 7 and (host == "youtube.com" or host.endswith(".youtube.com")):
            keep.append("\t".join(parts))
            names.add(parts[5])
    if not keep:
        raise ValueError("That file has no YouTube cookies. Export it on youtube.com, in the Netscape cookies.txt format.")
    if not names & SIGNED_IN:
        raise ValueError("Those YouTube cookies aren't from a signed-in browser. Sign in on youtube.com first, then export again.")
    return "# Netscape HTTP Cookie File\n\n" + "\n".join(keep) + "\n"


NAMES = dict(firefox="Firefox", chrome="Chrome", edge="Edge", brave="Brave", opera="Opera", vivaldi="Vivaldi", chromium="Chromium", whale="Whale", safari="Safari")


def _login_in(db, firefox):
    """"ready", "locked" (signed in, but other programs can't read it) or "out". Only looks at the cookies' names."""
    marks = ",".join("?" * len(SIGNED_IN))
    sql = (f"SELECT name, '' FROM moz_cookies WHERE host LIKE '%youtube.com' AND name IN ({marks})" if firefox else
           f"SELECT name, substr(encrypted_value, 1, 3) FROM cookies WHERE host_key LIKE '%youtube.com' AND name IN ({marks})")
    with tempfile.TemporaryDirectory(prefix="bsgen_login_", ignore_cleanup_errors=True) as t:
        try:
            con = sqlite3.connect(shutil.copy(db, Path(t) / "c.sqlite"))
        except OSError:
            return "locked"  # Windows doesn't let anyone copy it while the browser is open
        try:
            got = con.execute(sql, tuple(SIGNED_IN)).fetchall()
        except sqlite3.Error:
            return "out"
        finally:
            con.close()
    if not got:
        return "out"
    return "locked" if all(bytes(v) == b"v20" if isinstance(v, bytes) else False for _, v in got) else "ready"


def logins():
    """The browsers on this computer, those with a YouTube login first and the last used one before the others."""
    from yt_dlp import cookies
    out = []
    for b in NAMES:
        try:
            if b == "firefox":
                dbs = [(Path(p), str(Path(p).parent)) for p in cookies._firefox_cookie_dbs(list(cookies._firefox_browser_dirs()))]
            elif b == "safari":
                continue  # macOS asks before anyone may read it, so it is only used when picked by hand
            else:
                root = Path(cookies._get_chromium_based_browser_settings(b)["browser_dir"])
                dbs = []
                for at in ("Cookies", "Network/Cookies", "*/Cookies", "*/Network/Cookies"):
                    for p in root.glob(at):
                        folder = p.parent.parent if p.parent.name == "Network" else p.parent
                        dbs.append((p, None if b == "opera" else str(folder)))
            found = [dict(browser=b, profile=folder, state=_login_in(p, b == "firefox"), used=p.stat().st_mtime) for p, folder in dbs]
        except (OSError, AttributeError, KeyError):
            continue
        if found:
            out.append(max(found, key=lambda x: (x["state"] == "ready", x["state"] == "locked", x["used"])))
    return sorted(out, key=lambda x: (x["state"] != "ready", x["state"] != "locked", -x["used"]))


def no_login(found):
    """Why there is no login to use, and what to do about it."""
    names = [NAMES[x["browser"]] for x in found if x["state"] == "locked"]
    if names:
        return (f"{' and '.join(names)} can't be read by other programs on this computer. Sign in to YouTube in Firefox, close it once, "
                "and try again. A cookies.txt file works too.")
    return ("No browser on this computer is signed in to YouTube. Sign in with Firefox, close it once so that it saves the login, and try again. "
            "A cookies.txt file works too.")


def why_not(got, browser=None):
    """What yt-dlp said, as something a person can act on."""
    b = (browser or "the browser").capitalize() if browser else "the browser"
    if re.search(r"DPAPI|copy chrome cookie|decrypt", got, re.I):
        return (f"Windows doesn't let other programs read {b}'s logins. Sign in to YouTube in Firefox and choose Firefox, "
                "or use a cookies.txt file.")
    if re.search(r"could not find .*(cookies|profile)|unsupported platform|unknown browser", got, re.I):
        return f"No {b} logins were found on this computer. Choose the browser you're signed in to YouTube with."
    if re.search(SIGN_IN, got, re.I):
        return ("YouTube still wants a sign-in. Check that youtube.com is signed in and plays this video in that browser. "
                "If you used a cookies.txt file, export a new one, since they expire.")
    return "YouTube said: " + got.replace("ERROR: ", "")[:200]


def video_url(text):
    text = (text or "").strip()
    if not re.match(r"^https?://", text, re.I):
        text = "https://" + text if re.match(r"^(?:[\w-]+\.)?(?:youtube\.com|youtu\.be)/", text, re.I) else text
    u = urlparse(text)
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or not any(host == h or host.endswith("." + h) for h in HOSTS):
        return None
    return text


MOST_LISTED = 200


def listing(text):
    """What is in a playlist: (its name, [{id, title, seconds}]). Nothing is downloaded."""
    url = video_url(text)
    m = re.search(r"[?&]list=([\w-]{2,64})", url or "")
    if not m:
        raise YouTubeError("That link has no playlist in it.")
    if m[1].startswith("RD"):
        raise YouTubeError("That's a mix YouTube makes up for each person, so it can't be read. Use a normal playlist.")
    try:
        import yt_dlp
    except ImportError:
        raise YouTubeError("YouTube links need yt-dlp: pip install yt-dlp[default,deno]") from None
    opts = {"extract_flat": "in_playlist", "skip_download": True, "logger": _Silent(), "socket_timeout": 20, "playlistend": MOST_LISTED}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/playlist?list={m[1]}", download=False)
    except yt_dlp.utils.DownloadError as e:
        raise YouTubeError("That playlist couldn't be read. It has to be public or unlisted. " + why_not(re.sub(r"\x1b\[[0-9;]*m", "", str(e)))) from None
    out = []
    for v in info.get("entries") or []:
        if v and re.fullmatch(r"[\w-]{11}", v.get("id") or "") and v.get("title") not in ("[Private video]", "[Deleted video]") and v["id"] not in {x["id"] for x in out}:
            out.append(dict(id=v["id"], title=str(v.get("title") or v["id"])[:200], seconds=int(v.get("duration") or 0) or None, long=(v.get("duration") or 0) > MAX_MINUTES * 60))
    if not out:
        raise YouTubeError("There is nothing to use in that playlist.")
    return str(info.get("title") or "YouTube playlist")[:120], out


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
    except yt_dlp.cookies.CookieLoadError as e:
        return None, str(e.__cause__ or e.__context__ or e)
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


def download(text, folder, say=None, browser=None, cookies=None):
    """The login (a browser's, or a cookies.txt) is only used when YouTube won't give the audio out without one."""
    url = video_url(text)
    if url is None:
        raise YouTubeError("That doesn't look like a YouTube link.")
    try:
        import yt_dlp
    except ImportError:
        raise YouTubeError("YouTube links need yt-dlp: pip install yt-dlp[default,deno]") from None
    say = say or (lambda msg: None)
    browser = browser or os.environ.get("BSGEN_COOKIES_FROM_BROWSER")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path, got = _fetch(yt_dlp, url, folder, {})
    if path:
        return path, None
    if not re.search(SIGN_IN, got, re.I):
        raise YouTubeError("Couldn't get that video's audio, so add the audio file instead. " + why_not(got))
    routes = [{"cookiefile": str(cookies)}] if cookies else []
    if browser and not cookies:
        found = logins()
        use = [x for x in found if x["state"] == "ready" and browser in ("auto", x["browser"])]
        routes = [{"cookiesfrombrowser": (x["browser"], x["profile"])} for x in use]
        if not routes and browser == "auto":
            raise YouTubeError("YouTube wants a sign-in before it gives out this video. " + no_login(found))
        routes = routes or [{"cookiesfrombrowser": (browser,)}]
    if not routes:
        raise YouTubeError("YouTube wants a sign-in before it gives out this video. Set up the YouTube login and try again, "
                           "or add the audio file instead.")
    say("YouTube wants a sign-in, so trying again with your login")
    for extra in routes:
        used = None if cookies else extra["cookiesfrombrowser"][0]
        say("using the cookies.txt file" if cookies else f"using the login from {NAMES[used]}")
        path, got = _fetch(yt_dlp, url, folder, extra)
        if path:
            return path, None
    raise YouTubeError("The YouTube login didn't work. " + why_not(got, used))

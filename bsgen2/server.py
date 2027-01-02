"""The local web app. It only listens on this computer unless told otherwise.

    python -m bsgen2
"""
import contextlib
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.convertors import StringConvertor, register_url_convertor

from . import __version__, live, options, pace, paths, relay, settings, shelf, whose
from .data import catalog, replays as plays_of
from . import models as kept
from .jobs import CARD, Job, Queue, Rewrite, explain

WEB = Path(__file__).with_name("web")
AUDIO = {".mp3", ".ogg", ".egg", ".wav", ".flac", ".m4a", ".aac", ".opus", ".wma", ".aiff"}
app = FastAPI(title="BSGen 2", docs_url=None, redoc_url=None)


class ShelfName(StringConvertor):
    regex = "library|replays"


register_url_convertor("shelf", ShelfName())
queue = Queue()
songs, reports, train = {}, {}, {}
running = dict(id=uuid.uuid4().hex)  # this start of the app, and whether it was updated since
hosts = {"127.0.0.1", "localhost", "[::1]", "testserver"}
COLAB = re.compile(r"https://[\w.-]+\.(colab\.dev|googleusercontent\.com)")


def same_page(request):
    """Whether a request comes from the app's own page. On Colab, Google's address for the page isn't always the one the app is asked at."""
    origin = request.headers.get("origin")
    if not origin or re.sub(r"^https?://", "", origin) == request.headers.get("host"):
        return True
    return bool(running.get("colab") and request.headers.get("sec-fetch-site", "same-origin") == "same-origin" and COLAB.fullmatch(origin))


@app.middleware("http")
async def only_this_page(request: Request, call_next):
    """Other websites open in the same browser must not be able to drive the app."""
    host = re.sub(r":\d+$", "", request.headers.get("host", ""))
    if hosts and host not in hosts:
        return JSONResponse({"detail": "Unknown host."}, 403)
    path = request.scope["path"]  # request.url cuts names at a "#"
    if request.method not in ("GET", "HEAD") and not same_page(request):
        return JSONResponse({"detail": "Requests from other sites aren't allowed."}, 403)
    if (running.get("updated") or running.get("updating")) and request.method not in ("GET", "HEAD") and not path.startswith(("/api/restart", "/api/update", "/api/options")):
        return JSONResponse({"detail": "The app was updated. Restart it first, under More, About." if running.get("updated") else "The app is updating. Wait a moment."}, 409)  # new files and old ones don't mix
    r = await call_next(request)
    if not path.startswith(("/api/library", "/api/replays", "/player/")):
        r.headers["Cache-Control"] = "no-cache"
    return r


@app.exception_handler(ValueError)
async def bad_value(_, e):
    return JSONResponse({"detail": str(e)}, 400)


def ensure_ffmpeg():
    """ffmpeg from the system if there is one, else the copy that comes with imageio-ffmpeg."""
    if shutil.which("ffmpeg"):
        return
    try:
        import imageio_ffmpeg
        name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        mine = paths.HOME / "bin" / name
        if not mine.exists():
            mine.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), mine)
        os.environ["PATH"] = str(mine.parent) + os.pathsep + os.environ.get("PATH", "")
    except Exception as e:
        print(f"ffmpeg wasn't found and couldn't be added: {e}")


def device_info():
    import torch
    out = dict(torch=torch.__version__, cuda=torch.cuda.is_available(), cpu=os.cpu_count(), ffmpeg=bool(shutil.which("ffmpeg")),
               nvidia=bool(shutil.which("nvidia-smi")))
    if out["cuda"]:
        free, total = torch.cuda.mem_get_info()
        out.update(name=torch.cuda.get_device_name(0), free=free, total=total)
    try:
        d = shutil.disk_usage(paths.HOME)
        out.update(disk_free=d.free)
    except OSError:
        pass
    from bsgen import gpu, sample
    if not out["cuda"] and (chip := gpu.said()):
        out["chip"] = {k: chip.get(k) for k in ("name", "use", "why", "cpu", "gpu", "off", "want", "tested", "broken", "log")}
    out["fast_rules"] = sample.NATIVE is not None
    return out


@app.get("/api/meta")
def meta():
    from bsgen import export
    return dict(version=__version__, groups=settings.GROUPS, presets=settings.PRESETS, difficulties=settings.DIFFICULTIES,
                njs=[export.typical_njs(x / 2) for x in range(0, 33)], device=device_info(), pace=pace.maps(), colab=bool(running.get("colab")))


@app.get("/api/people")
def people(q: str = "", page: int = 0, sort: str = "likes"):
    """Mappers on BeatSaver, for the list."""
    from . import style
    try:
        return style.people(q, page, sort)
    except Exception:
        raise HTTPException(502, "BeatSaver isn't answering. Is the internet connection working?") from None


@app.post("/api/people/{who}")
def know(who: int, what: dict = Body(...)):
    """Reads a mapper's maps in the background. Ask again to hear how far it is."""
    from . import style
    name = str(what.get("name") or "").strip()[:80]
    if not name or not 0 < who < 10 ** 9:
        raise HTTPException(400, "Pick a mapper from the list.")
    return style.ready(who, name)


@app.get("/api/mixes")
def mixes():
    from . import style
    return style.mixes()


@app.post("/api/mixes")
def save_mix(what: dict = Body(...)):
    from . import style
    return style.save_mix(what.get("name") or "", what.get("value"))


@app.get("/api/taste")
def taste_now():
    from . import taste
    return taste.about()


@app.delete("/api/taste")
def forget_taste():
    from . import taste
    taste.forget()
    return dict(ok=True)


@app.get("/api/level")
def level_of(player: str = ""):
    """The stars that suit a player, from their ranked scores. The profile is kept for the next time."""
    from . import level
    who = player or options.get()["level_id"]
    if not who:
        return dict(player=None)
    got = level.of(who)
    if player:
        options.put(dict(level_id=player))
    return dict(player=got)


# songs

def tidy(name):
    return re.sub(r"[^\w .()&'-]", "_", Path(name).name)[:120] or "song"


def no_room(e):
    """What to tell somebody whose disk is full; any other error goes on as it is."""
    if e.errno not in (errno.ENOSPC, getattr(errno, "EDQUOT", None)):
        raise e
    return HTTPException(507, "There isn't enough free disk space for this file.")


async def keep(file: UploadFile, folder, suffixes):
    name = tidy(file.filename or "file")
    if Path(name).suffix.lower() not in suffixes:
        raise HTTPException(400, f"{Path(name).suffix or 'That file'} isn't supported here. Use {', '.join(sorted(suffixes))}.")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / name
    try:
        with open(out, "wb") as f:
            while chunk := await file.read(1 << 20):
                f.write(chunk)
    except OSError as e:
        out.unlink(missing_ok=True)
        raise no_room(e) from None
    return out


@app.post("/api/songs")
async def add_song(file: UploadFile = File(...), look: bool = True):
    """`look`: ask online which song it is."""
    i = uuid.uuid4().hex[:12]
    path = await keep(file, paths.UPLOADS / i, AUDIO)
    # the name is read from what the file was called before it was made safe to save
    songs[i] = dict(id=i, path=str(path), state="reading", name=path.stem, _file=re.split(r"[\\/]", file.filename or "")[-1] or path.name)
    threading.Thread(target=listen, args=(songs[i], look), daemon=True).start()
    return whose.shown(songs[i])


def listen(s, look=True):
    """A first look at the song: tags, tempo, loudness, energy and the stars it suits, so the settings start informed."""
    try:
        import librosa
        import numpy as np
        from bsgen import hub, rhythm, sample, songstars, timing
        whose.read(s, look)
        with tempfile.TemporaryDirectory() as t:
            wav = Path(t) / "a.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-i", s["path"], "-vn", "-ac", "1", "-ar", "44100", str(wav)], check=True, capture_output=True)
            y, sr = librosa.load(wav, sr=None, mono=True)
        if len(y) < sr * 10:
            raise ValueError("That song is shorter than 10 seconds.")
        lm, fps = sample.song_mel(y, sr)
        hop = max(len(y) // 1200, 1)
        peak = np.abs(y[:hop * (len(y) // hop)]).reshape(-1, hop).max(1)
        x = np.asarray(lm, np.float32)
        band = lambda a, b: np.sqrt((10 ** (x[:, a:b] / 10)).mean(1))
        pos = np.linspace(0, len(x), 241).astype(int)
        energy = [[float(e[i:max(j, i + 1)].mean()) for i, j in zip(pos, pos[1:])] for e in (band(0, 10), band(10, 40), band(40, 80))]
        acc = rhythm.accents(lm, fps)
        s.update(seconds=round(len(y) / sr, 1), wave=[round(float(v), 3) for v in peak / max(peak.max(), 1e-6)],
                 energy=[[round(v / max(max(e), 1e-9), 3) for v in e] for e in energy], sounds=round(len(acc) / (len(y) / sr), 2),
                 loud=round(float(20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-9)), 1), state="timing")
        s["stars"] = songstars.stars(lm, fps)
        root = hub.timing_model()
        dev = "cuda" if __import__("torch").cuda.is_available() else "cpu"
        _, _, secs = timing.detect_tempo(lm, fps, root, dev, follow_song=False)
        s.update(bpm=round(float(secs[0][1]), 3), tempos=[dict(at=round(float(a), 1), bpm=round(float(b), 3)) for a, b, *_ in secs],
                 first_beat=round(1000 * float(secs[0][2])), state="ready")
    except Exception as e:
        msg = "That file couldn't be read as audio." if isinstance(e, subprocess.CalledProcessError) else explain(e)
        # the map can still be made if only the extras failed
        s.update(state="partly" if "wave" in s else "failed", error=msg)


def song(i):
    if i not in songs:
        raise HTTPException(404, "That song isn't loaded any more. Add it again.")
    return songs[i]


@app.get("/api/songs/{i}")
def get_song(i: str):
    return whose.shown(song(i))


@app.get("/api/songs/{i}/audio")
def song_audio(i: str):
    return FileResponse(song(i)["path"])


@app.get("/api/songs/{i}/cover")
def song_cover(i: str):
    s = song(i)
    if not s.get("cover"):
        raise HTTPException(404)
    return Response(whose.cover_at(s, s["cover"]).read_bytes(), media_type="image/jpeg")


def typed(r, *keys):
    return [" ".join(str(r.get(k) or "").split())[:200] for k in keys]


@app.post("/api/songs/{i}/find")
def find_song(i: str, r: dict = Body(...)):
    """Songs online that fit what was typed."""
    s, (title, artist) = song(i), typed(r, "title", "artist")
    if not title:
        raise HTTPException(400, "Type the song's name first.")
    return dict(options=whose.again(s, title, artist))


@app.get("/api/songs/{i}/options/{n}")
def option_cover(i: str, n: int):
    from bsgen import artwork
    have = song(i).get("_options") or []
    picture = artwork.cover_of(have[n], small=True) if 0 <= n < len(have) else None
    if not picture:
        raise HTTPException(404)
    return Response(picture, media_type="image/jpeg")


@app.post("/api/songs/{i}/names")
def name_song(i: str, request: str = Form(...), cover: UploadFile | None = File(None)):
    """What the person says the song is. The cover comes from a picture of theirs or one of the songs found."""
    import io
    from PIL import Image
    s, r = song(i), json.loads(request)
    (title, artist), n, picture = typed(r, "title", "artist"), r.get("option"), None
    if not title:
        raise HTTPException(400, "The song needs a name.")
    if n is not None and not (isinstance(n, int) and 0 <= n < len(s.get("_options") or [])):
        raise HTTPException(400, "That song isn't in the list any more. Search again.")
    if cover is not None and cover.filename:
        picture = cover.file.read((20 << 20) + 1)
        try:
            if len(picture) > 20 << 20:
                raise ValueError
            with Image.open(io.BytesIO(picture)) as im:
                im.verify()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise HTTPException(400, "That picture couldn't be read. Use a JPG, PNG or WebP under 20 MB.") from None
    got = whose.choose(s, title, artist, n, picture)
    return dict(whose.shown(s), missed=n is not None and not got)


# YouTube sometimes only gives a video out to someone who is signed in

COOKIES = paths.HOME / "youtube_cookies.txt"


@app.get("/api/youtube")
def youtube_login():
    """Which login is used. The cookies themselves never leave the disk."""
    p = paths.HOME / "youtube.json"
    use = json.loads(p.read_text()).get("use", "auto") if p.exists() else "auto"
    return dict(use="auto" if use == "file" and not COOKIES.exists() else use, file=COOKIES.exists())


@app.get("/api/youtube/browsers")
def youtube_browsers():
    """The browsers on this computer and whether they are signed in to YouTube."""
    from bsgen.youtube import NAMES, logins
    return [dict(id=x["browser"], name=NAMES[x["browser"]], state=x["state"]) for x in logins()]


@app.post("/api/youtube")
async def set_youtube_login(request: Request):
    from bsgen.youtube import BROWSERS
    use = (await request.json()).get("use")
    if use not in ("none", "auto", *BROWSERS):
        raise HTTPException(400, "That browser isn't supported.")
    COOKIES.unlink(missing_ok=True)
    (paths.HOME / "youtube.json").write_text(json.dumps(dict(use=use)))
    return youtube_login()


@app.post("/api/youtube/cookies")
async def add_youtube_cookies(file: UploadFile = File(...)):
    from bsgen.youtube import youtube_cookies
    raw = await file.read((8 << 20) + 1)
    if len(raw) > 8 << 20:
        raise HTTPException(413, "That file is too big to be a cookies.txt.")
    text = youtube_cookies(raw.decode("utf-8-sig", "replace"))
    COOKIES.unlink(missing_ok=True)
    with open(os.open(COOKIES, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    (paths.HOME / "youtube.json").write_text(json.dumps(dict(use="file")))
    return youtube_login()


@app.post("/api/youtube/list")
def youtube_list(what: dict = Body(...)):
    from bsgen.youtube import YouTubeError, listing
    try:
        title, videos = listing(what.get("url"))
    except YouTubeError as e:
        raise HTTPException(400, str(e)) from None
    return dict(title=title, videos=videos)


# maps being made

@app.post("/api/jobs")
async def make(request: str = Form(...), cover: UploadFile | None = File(None)):
    r = json.loads(request)
    picture = None
    if cover is not None and cover.filename:
        picture = str(await keep(cover, paths.UPLOADS / uuid.uuid4().hex[:12], {".jpg", ".jpeg", ".png", ".webp"}))
    audio = youtube = None
    if r.get("song"):
        s = song(r["song"])
        audio, title = s["path"], s.get("title") or s["name"]
    elif r.get("youtube"):
        from bsgen import youtube as yt
        youtube = yt.video_url(r["youtube"])
        if not youtube:
            raise HTTPException(400, "That doesn't look like a YouTube link.")
        title = str(r.get("title") or "YouTube song")[:200]
    else:
        raise HTTPException(400, "Add a song first.")
    levels = r.get("levels") or []
    a = settings.to_args(r.get("settings") or {}, levels, audio, youtube, picture, paths.LIBRARY)
    a.credit = options.get()["credit"]
    if r.get("song"):
        whose.give(s, a)
    a.song_stars = s.get("stars") if r.get("song") else None  # what the page showed for automatic stars
    if youtube:
        use = youtube_login()["use"]
        a.cookies = str(COOKIES) if use == "file" else None
        a.cookies_from_browser = use if use not in ("none", "file") else None
    if a.device.startswith("cuda") and not device_info()["cuda"]:
        raise HTTPException(400, "No CUDA graphics card was found. Set “Run on” to Auto or Processor, or see the System page.")
    if train_running():
        raise HTTPException(409, "Training is using the graphics card. Stop it or wait for it to finish.")
    job = queue.add(Job(a, a.title or title, dict(levels=len(a.stars), names=a.difficulty, stars=a.stars, request=r)))
    return job.view()


def tidy_jobs():
    queue.forget(lambda name: name and not (paths.LIBRARY / f"{name}.zip").exists())


@app.get("/api/jobs")
def jobs():
    tidy_jobs()
    return [{k: v for k, v in queue.jobs[i].view().items() if k != "log"} for i in reversed(queue.order)]


def job(i):
    if i not in queue.jobs:
        raise HTTPException(404, "That map isn't in the list any more.")
    return queue.jobs[i]


@app.get("/api/jobs/{i}")
def one_job(i: str, since: int = 0):
    tidy_jobs()
    return job(i).view(since)


@app.post("/api/jobs/{i}/stop")
def stop_job(i: str):
    job(i)
    return queue.cancel(i).view()


# finished maps

def on_shelf(name, ext=".zip", on="library"):
    if on not in ("library", "replays"):
        raise HTTPException(404)
    p = (shelf.folder(on) / f"{name}{ext}").resolve()
    if p.parent != shelf.folder(on).resolve() or not p.exists():
        raise HTTPException(404, "That map isn't here any more.")
    return p


@app.get("/api/library")
def library():
    from . import analysis
    out = []
    for p in sorted(paths.LIBRARY.glob("*.zip"), key=lambda p: -p.stat().st_mtime):
        try:
            out.append(analysis.summary(p))
        except Exception as e:
            out.append(dict(name=p.stem, title=p.stem, broken=str(e)[:120], made=p.stat().st_mtime, levels=[], size=p.stat().st_size, replays={}))
    return out


@app.post("/api/library")
async def import_map(file: UploadFile = File(...)):
    """Any map zip can be opened, not only the ones made here."""
    from . import analysis
    with tempfile.TemporaryDirectory() as t:
        p = await keep(file, Path(t), {".zip"})
        try:
            analysis.summary(p)
        except Exception:
            raise HTTPException(400, "That zip doesn't hold a Beat Saber map.") from None
        name = shelf.spare("library", p.stem)
        shutil.copyfile(p, paths.LIBRARY / f"{name}.zip")
    return dict(name=name)


@app.get("/api/library/{name}/report")
def map_report(name: str):
    from . import analysis
    p = on_shelf(name)
    key = (name, p.stat().st_mtime)
    if key not in reports:
        try:
            reports[key] = json.dumps(analysis.report(p))
        except Exception as e:
            raise HTTPException(400, f"This map couldn't be read: {e}") from None
        while len(reports) > 12:
            reports.pop(next(iter(reports)))
    return Response(reports[key], media_type="application/json")


def not_changing(name):
    if any(isinstance(j, Rewrite) and j.state in ("queued", "running") and j.path.stem == name for j in queue.jobs.values()):
        raise HTTPException(409, "A part of this map is being rewritten. Wait for it, or stop it in the studio.")


def map_changed(name, levels=()):
    """Replays of difficulties with other notes go. The others are written again, as they carry the map's hash."""
    from bsgen import botplay
    forget_plays(name, "library")
    p = paths.LIBRARY / f"{name}.zip"
    for difficulty, r in shelf.replays_of(p).items():
        try:
            if difficulty not in levels:
                with playing:
                    botplay.refresh(r, p, difficulty)
                continue
        except Exception as e:
            print(f"{r.name} doesn't fit the map any more: {e}")
        r.unlink(missing_ok=True)


@app.post("/api/library/{name}/modes")
def set_modes(name: str, what: dict = Body(...)):
    from . import redo
    p, want = on_shelf(name), what.get("modes")
    not_changing(name)
    if not isinstance(want, list):
        raise HTTPException(400, "Say which game modes.")
    redo.switch(p, [str(m) for m in want])
    map_changed(name)
    return dict(ok=True)


@app.post("/api/library/{name}/rewrite")
def rewrite_part(name: str, what: dict = Body(...)):
    """One part of a difficulty is mapped again, in the queue with the maps."""
    from . import follow, redo
    p = on_shelf(name)
    difficulty, rhythm = what.get("difficulty"), what.get("rhythm", "keep")
    spots = what.get("spots") is True  # only the weak ones, anywhere in the difficulty
    start, end = (0.0, redo.LONGEST) if spots else (float(what.get("start", 0)), float(what.get("end", 0)))
    if difficulty not in shelf.LEVELS or rhythm not in ("keep", "new") or not (0 <= start < 36000 and 0 < end < 36000):
        raise HTTPException(400, "That part can't be rewritten.")
    if not redo.SHORTEST <= end - start <= redo.LONGEST:
        raise HTTPException(400, f"Pick a part between {redo.SHORTEST:.0f} second and {redo.LONGEST / 60:.0f} minutes long.")
    sound = what.get("follow") or None
    if sound and (sound not in follow.SOUNDS and sound != "all" or rhythm != "new"):
        raise HTTPException(400, "Only a new rhythm can follow one sound.")
    if train_running():
        raise HTTPException(409, "Training is using the graphics card. Stop it or wait for it to finish.")
    dev = "cuda" if device_info()["cuda"] else "cpu"
    part = dict(difficulty=difficulty, start=start, end=end, rhythm=rhythm, variety=min(max(float(what.get("variety", 1)), 0.6), 1.5), drafts=4 if dev == "cuda" or spots else 2, dev=dev, spots=spots, follow=sound)
    return queue.add(Rewrite(p, part, map_changed, title=f"Weak spots of {name}" if spots else f"Part of {name}", levels=1, names=[difficulty], stars=[None], kind="rewrite", map=name, start=start, end=end)).view()


@app.post("/api/library/{name}/edited")
async def take_edited(name: str, request: Request):
    """The map as the editor saved it. "Undo" on the map page brings the old one back."""
    from starlette.concurrency import run_in_threadpool

    from . import redo, taste
    p = on_shelf(name)
    not_changing(name)
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > 300_000_000:
            raise HTTPException(413, "That's too big for a map.")

    def save():
        with taste.watch(p, "edit"):
            return redo.replace(p, bytes(data))
    levels = await run_in_threadpool(save)
    await run_in_threadpool(map_changed, name, levels)
    return dict(levels=levels)


@app.post("/api/library/{name}/undo")
def undo_change(name: str):
    from . import redo, taste
    p = on_shelf(name)
    not_changing(name)
    with taste.watch(p, "undo"):
        levels = redo.undo(p)
    map_changed(name, levels)
    return dict(levels=levels)


@app.get("/api/library/{name}/publish")
def publish_check(name: str):
    """What BeatSaver will ask for, and texts to start from."""
    from . import publish
    return publish.check(on_shelf(name), json.loads(map_report(name).body).get("levels", ()))


@app.post("/api/library/{name}/publish")
async def publish_zip(name: str, request: str = Form("{}"), cover: UploadFile | None = File(None)):
    """The zip to upload by hand. The map in the library stays as it is."""
    from starlette.concurrency import run_in_threadpool

    from . import publish
    r = json.loads(request)
    picture = await cover.read(40 << 20) if cover is not None and cover.filename else None
    data = await run_in_threadpool(publish.packed, on_shelf(name), {k: r.get(k) for k in publish.NAMES if r.get(k) is not None}, picture)
    return Response(data, media_type="application/zip")


def picked(what):
    names = what.get("names")
    if not isinstance(names, list) or not 0 < len(names) <= 500:
        raise HTTPException(400, "Pick some maps first.")
    return [on_shelf(str(n)) for n in dict.fromkeys(names)]


def list_title(what):
    return str(what.get("title") or "bsgen 2 maps").strip()[:120] or "bsgen 2 maps"


@app.post("/api/playlist")
def make_playlist(what: dict = Body(...)):
    return Response(json.dumps(shelf.playlist([p.stem for p in picked(what)], list_title(what)), ensure_ascii=False), media_type="application/json")


@app.post("/api/playlist/game")
def playlist_into_game(request: Request, what: dict = Body(...)):
    at_home(request)
    zips = picked(what)
    return dict(file=str(options.playlist_to_game(shelf.playlist([p.stem for p in zips], list_title(what)), zips)))


@app.post("/api/zips")
def many_zips(what: dict = Body(...)):
    """Several maps in one download, each still a zip of its own."""
    import zipfile
    from starlette.background import BackgroundTask
    zips = picked(what)
    f, tmp = tempfile.mkstemp(suffix=".zip")
    os.close(f)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
        for p in zips:
            z.write(p, p.name)
    return FileResponse(tmp, filename="bsgen 2 maps.zip", background=BackgroundTask(Path(tmp).unlink, missing_ok=True))


def member(name, find, on="library"):
    import zipfile
    from bsgen import beatmap
    with zipfile.ZipFile(on_shelf(name, on=on)) as z:
        try:
            return z.read(beatmap._member(z, find(z)))
        except Exception:
            raise HTTPException(404) from None


@app.get("/api/library/{name}/audio")
def map_audio(name: str, request: Request):
    from bsgen import beatmap
    data = member(name, lambda z: beatmap.read_info(z).audio_file)
    kind = {"Cache-Control": "private, max-age=600", "Accept-Ranges": "bytes"}
    m = re.fullmatch(r"bytes=(\d+)-(\d*)", request.headers.get("range", ""))
    if m and int(m[1]) < len(data):
        a, b = int(m[1]), min(int(m[2] or len(data) - 1), len(data) - 1)
        return Response(data[a:b + 1], 206, dict(kind, **{"Content-Range": f"bytes {a}-{b}/{len(data)}"}), "audio/ogg")
    return Response(data, 200, kind, "audio/ogg")


@app.get("/api/{on:shelf}/{name}/cover")
def map_cover(on: str, name: str):
    def cover(z):
        from bsgen import beatmap
        d = json.loads(z.read(beatmap._member(z, "Info.dat")).decode("utf-8-sig"))
        return d.get("_coverImageFilename") or d.get("coverImageFilename") or "cover.jpg"
    return Response(member(name, cover, on), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})


def readable(path):
    """The zip with plain UTF-8 in Info.dat if it holds \\u escapes, which the replayer can't read. Older maps and other tools have them."""
    import io
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            info = next(n for n in z.namelist() if n.lower().endswith("info.dat"))
            raw = z.read(info).decode("utf-8-sig")
            if "\\u" not in raw:
                return None
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as o:
                for n in z.namelist():
                    o.writestr(n, json.dumps(json.loads(raw), ensure_ascii=False).encode() if n == info else z.read(n))
        return out.getvalue()
    except Exception:
        return None


@app.get("/api/{on:shelf}/{name}/zip")
def map_zip(on: str, name: str):
    p = on_shelf(name, on=on)
    return FileResponse(p, filename=p.name)


@app.get("/api/{on:shelf}/{name}/replay/{file}")
def map_replay(on: str, name: str, file: str):
    zip_path = on_shelf(name, on=on)
    for difficulty, p in shelf.replays_of(zip_path).items():
        if p.name == file:
            renew(p, zip_path, difficulty)
            from urllib.parse import quote
            from bsgen import bsor
            return Response(bsor.signed(p.read_bytes(), options.get()["bl_id"]), media_type="application/octet-stream",
                            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(file)}"})
    raise HTTPException(404, "That replay isn't here any more.")


# replays: the bot plays a map from the library, or one that was only added for that

watching, playing = {}, threading.Lock()


def replay_of(name, difficulty, on="library"):
    return shelf.replays_of(shelf.folder(on) / f"{name}.zip").get(difficulty)


def renew(p, zip_path, difficulty):
    """Replays from before 0.0.2 showed every hit late and the last link of a chain as missed. The same play is written again without that."""
    from bsgen import bsor, botplay
    with playing:
        if bsor.outdated(p):
            botplay.refresh(p, zip_path, difficulty)


class Gone(Exception):
    """The map was deleted while the bot played it."""


def play_level(name, difficulty, w, on="library"):
    mine = False
    try:
        from bsgen import botplay, hub
        zip_path = on_shelf(name, on=on)
        if old := replay_of(name, difficulty, on):
            try:
                renew(old, zip_path, difficulty)
                w["state"] = "ready"
                return
            except Exception as e:
                print(f"{old.name} couldn't be written again, so the map is played anew: {e}")
        with playing:
            def tick(done, total):
                if w.get("stop"):
                    raise Gone()
                w.setdefault("began", time.time())
                w["part"] = round(done / max(total, 1), 3)
            tick(0, 1)
            w["waiting"] = False
            # while a map is made or a model trains, the card's memory is spoken for
            mine = __import__("torch").cuda.is_available() and not train_running() and CARD.acquire(blocking=False)
            dev = "cuda" if mine else "cpu"
            model = botplay.load_player(hub.player_model(), dev)
            w["began"] = time.time()
            motion = botplay.play_motion(model, zip_path, difficulty, dev=dev, progress=tick)
            out = old or zip_path.with_name(f"{name} {difficulty}.bsor")
            tmp = out.with_suffix(".tmp")
            try:
                w["about"] = botplay.describe(botplay.save_replay(zip_path, difficulty, motion, tmp))
                tick(1, 1)
                tmp.replace(out)
            finally:
                tmp.unlink(missing_ok=True)
        w["state"] = "ready"
    except Gone:
        w["state"] = "none"
    except Exception as e:
        w.update(state="failed", error=explain(e))
    finally:
        if mine:
            CARD.release()


def watch_view(name, difficulty, on="library"):
    from urllib.parse import quote
    from bsgen import bsor
    p, w = replay_of(name, difficulty, on), watching.get((on, name, difficulty), {})
    port = relay.state["port"] if relay.HERE.exists() else None
    if p and not bsor.outdated(p):
        return dict(state="ready", relay=port, cut_off=relay.state["cut_off"], replay=f"api/{on}/{quote(name, safe='')}/replay/{quote(p.name, safe='')}")
    return dict(state=w.get("state", "none"), relay=port, cut_off=relay.state["cut_off"], error=w.get("error"), **going(w))


def going(w):
    """How far the bot is, and about how long it still needs."""
    part, spent = w.get("part", 0), time.time() - w.get("began", time.time())
    return dict(part=part, waiting=w.get("waiting", False), left=round(spent / part * (1 - part)) if part > 0.03 and spent > 3 else None)


def forget_plays(name, on):
    for k in [k for k in watching if k[:2] == (on, name)]:
        watching.pop(k)["stop"] = True


@app.get("/api/{on:shelf}/{name}/watch/{difficulty}")
def watch(on: str, name: str, difficulty: str):
    on_shelf(name, on=on)
    return watch_view(name, difficulty, on)


@app.post("/api/{on:shelf}/{name}/watch/{difficulty}")
def start_watch(on: str, name: str, difficulty: str):
    on_shelf(name, on=on)
    if difficulty not in shelf.LEVELS:
        raise HTTPException(400, "No such difficulty.")
    now = watch_view(name, difficulty, on)
    if now["state"] in ("ready", "playing"):
        return now
    w = watching[on, name, difficulty] = dict(state="playing", part=0, waiting=True)
    threading.Thread(target=play_level, args=(name, difficulty, w, on), daemon=True).start()
    return watch_view(name, difficulty, on)


@app.get("/api/{on:shelf}/{name}/stats/{difficulty}")
def replay_stats(on: str, name: str, difficulty: str):
    """What the bot did in its replay, and the pp it would be worth if a person had set the score."""
    from . import replaystats
    zip_path = on_shelf(name, on=on)
    p = replay_of(name, difficulty, on) if difficulty in shelf.LEVELS else None
    if p is None:
        raise HTTPException(404, "There is no replay of this difficulty yet.")
    renew(p, zip_path, difficulty)
    try:
        return replaystats.report(p, zip_path, difficulty)
    except (ValueError, IndexError) as e:
        raise HTTPException(400, f"This replay couldn't be read: {e}") from None


@app.get("/api/replays")
def replays():
    """Every map with a replay or added for one, newest first."""
    from . import analysis
    out = []
    for on in ("replays", "library"):
        for p in shelf.folder(on).glob("*.zip"):
            going_on = {k[2]: going(w) for k, w in list(watching.items()) if k[:2] == (on, p.stem) and w["state"] == "playing"}
            have = shelf.replays_of(p)
            if on == "library" and not have and not going_on:
                continue
            try:
                m = analysis.summary(p)
            except Exception:
                continue
            m["levels"] = [x for x in m["levels"] if x["mode"].lower() == "standard"]
            out.append(dict(m, shelf=on, playing=going_on, made=max([m["made"], *(r.stat().st_mtime for r in have.values())])))
    return sorted(out, key=lambda m: -m["made"])


@app.post("/api/replays")
async def add_for_replay(file: UploadFile = File(...)):
    with tempfile.TemporaryDirectory() as t:
        p = await keep(file, Path(t), {".zip"})
        shelf.playable(p)
        name = shelf.spare("replays", p.stem)
        shutil.copyfile(p, paths.PLAYED / f"{name}.zip")
    return dict(name=name)


@app.post("/api/replays/beatsaver")
def add_by_key(what: dict = Body(...)):
    return dict(name=shelf.fetch(what.get("key", "")))


@app.delete("/api/library/{name}/replays")
def remove_replays(name: str):
    """Only the replays; the map stays in the library."""
    p = on_shelf(name)
    forget_plays(name, "library")
    for r in shelf.replays_of(p).values():
        r.unlink(missing_ok=True)
    return dict(ok=True)


@app.delete("/api/{on:shelf}/{name}")
def remove_map(on: str, name: str):
    p = on_shelf(name, on=on)
    if on == "library":
        not_changing(name)
        from . import redo
        shutil.rmtree(redo.undo_folder(p), ignore_errors=True)
    forget_plays(name, on)
    for r in shelf.replays_of(p).values():
        r.unlink(missing_ok=True)
    p.unlink()
    side = p.with_suffix("")
    if side.is_dir():
        shutil.rmtree(side)
    tidy_jobs()
    return dict(ok=True)


# models

ABOUT = dict(map=("Map model", "Places every note, bomb, wall and arc"), rhythm=("Rhythm model", "Decides when notes come, hearing the whole song"),
             player=("Replay model", "Plays finished maps for the replay"),
             critic=("Critic", "Picks between drafts when Critic strength is above 0"))


CHECKS = {"better": "Better than the original on test songs", "same": "Not clearly better than the original on test songs",
          "worse": "Worse than the original on test songs", "unsure": "Too few test songs to judge it", None: "Not checked against the original yet"}


@app.get("/api/models")
def models():
    from bsgen import hub
    out = []
    for kind, (name, does) in ABOUT.items():
        opts = [dict(value="auto", label="Best available")]
        for n, p in hub.options(kind):
            opt = dict(value=n, label={"trained": "Trained here", "shipped": "Comes with the app"}[n], size=p.stat().st_size)
            if n == "trained" and kind in hub.CHECKED:
                opt["note"] = CHECKS[(hub.checked(kind) or {}).get("verdict")]
            opts.append(opt)
        for c in kept.saved(kind):
            say = CHECKS[(c.get("check") or {}).get("verdict")] if kind in hub.CHECKED else None
            if c.get("claim") and not c.get("check"):
                say += ". Its maker's check said " + {"better": "better", "same": "about the same", "worse": "worse", "unsure": "not enough songs"}[c["claim"]]
            opts.append(dict(value=f"saved:{c['id']}", label=c["name"], size=c["size"], note=say, saved=c["id"], when=c["saved"]))
        opts.append(dict(value="base", label="None" if kind == "critic" else "bsgen 1.5 as released"))
        now = hub.pick(kind)
        facts = {}
        mine = now is not None and "models" in now.parts and now.parent.parent == kept.folder()
        for p in (now.with_name("card.json"),) if mine else (paths.RUNS / kind / "result.json",) if now and "runs" in now.parts else (paths.WEIGHTS / f"{kind}.card.json",) if now else ():
            if p.exists():
                facts = json.loads(p.read_text(encoding="utf-8"))
                facts = facts.get("facts", {}) if mine else facts
        out.append(dict(kind=kind, name=name, does=does, options=opts, choice=hub.choice(kind), using=kept.card(now.parent.name)["name"] if mine else str(now.name) if now else "base",
                        now=hub.choice(kind) if mine else "base" if now is None else "trained" if "runs" in now.parts else "shipped",
                        source="saved" if mine else "base" if not now else "trained" if "runs" in now.parts else "shipped",
                        trained=hub.trained(kind).exists(), checks=kind in hub.CHECKED, facts=facts))
    card = paths.WEIGHTS / "benchmark.json"
    return dict(models=out, benchmark=json.loads(card.read_text()) if card.exists() else None)


@app.post("/api/models")
async def choose_models(request: Request):
    want = await request.json()
    if queue.busy():
        raise HTTPException(409, "Wait for the map being made to finish, then switch.")
    ok = {k: str(v) for k, v in want.items() if k in ABOUT and (v in ("auto", "base", "trained", "shipped") or str(v).startswith("saved:") and kept.weights(str(v)[6:]).stem == k)}
    p = paths.HOME / "models.json"
    now = json.loads(p.read_text()) if p.exists() else {}
    p.write_text(json.dumps(dict(now, **ok)))
    queue.forget_models()
    return models()


@app.post("/api/models/save")
async def save_model(request: Request):
    r = await request.json()
    if train_running():
        raise HTTPException(409, "Training is running. Save the model once it has finished or been stopped.")
    from starlette.concurrency import run_in_threadpool
    await run_in_threadpool(kept.save, str(r.get("kind")), r.get("name"))
    return models()


@app.get("/api/models/export")
def export_models(request: Request):
    """Every kind of model in one file. The query says which version of each: map=trained&rhythm=saved:…, or "leave" for none."""
    want = {k: v for k, v in request.query_params.items() if k in kept.KINDS}
    if train_running() and "trained" in want.values():
        raise HTTPException(409, "Training is running. Export once it has finished or been stopped, or pick saved models.")
    return download(lambda f: kept.export_set(want, request.query_params.get("name"), f))


@app.post("/api/models/import")
def import_model(file: UploadFile = File(...)):
    """A .bsmodel file from another computer."""
    paths.HOME.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=paths.HOME) as t:
        p = Path(t) / "model"
        try:  # of any size, as long as the disk has room
            with open(p, "wb") as f:
                shutil.copyfileobj(file.file, f, 1 << 20)
            if (got := kept.bring_in_set(p)) is not None:
                return dict(models(), added_set=got)
            i = kept.bring_in(p, file.filename)
        except OSError as e:
            raise no_room(e) from None
    return dict(models(), added=i)


@app.post("/api/models/saved/{i}")
async def rename_model(i: str, request: Request):
    kept.rename(i, (await request.json()).get("name"))
    return models()


@app.delete("/api/models/saved/{i}")
def remove_model(i: str):
    if queue.busy() or train_running():
        raise HTTPException(409, "Wait for the map or training that is running to finish first.")
    queue.forget_models()  # Windows keeps files that are in use
    kept.remove(i)
    p = paths.HOME / "models.json"
    if p.exists():  # whatever used it goes back to the best available
        now = json.loads(p.read_text())
        p.write_text(json.dumps({k: "auto" if v == f"saved:{i}" else v for k, v in now.items()}))
    queue.forget_models()
    return models()


@app.get("/api/models/saved/{i}/export")
def export_model(i: str):
    kept.where(i)
    return download(lambda f: kept.export(i, f))


def download(write):
    from starlette.background import BackgroundTask
    paths.HOME.mkdir(parents=True, exist_ok=True)
    f = tempfile.NamedTemporaryFile(dir=paths.HOME, suffix=".tmp", delete=False)
    f.close()
    try:
        name = write(f.name)
    except BaseException:
        os.unlink(f.name)
        raise
    return FileResponse(f.name, filename=name, media_type="application/octet-stream", background=BackgroundTask(os.unlink, f.name))


# training

STEPS = [
    dict(id="data", ends=True, name="Get human maps", module="bsgen2.data.prepare", note="Downloads the best-rated maps that pass the filters.",
         options=[dict(key="maps", label="Maps", default=1500, min=20, max=20000)], filters=catalog.FILTERS),
    dict(id="replays", ends=True, name="Get replays of people", module="bsgen2.data.replays", note="Downloads how people on BeatLeader played the maps you have, for the replay model.", serves="player", optional=True,
         options=[dict(key="replays", label="Replays", default=800, min=40, max=20000)], filters=plays_of.FILTERS),
    dict(id="rhythm", ends=True, name="Train the rhythm model", module="bsgen2.train.rhythm", note="Learns when notes come. Checked against the original at the end.",
         options=[dict(key="minutes", label="Minutes", default=60, min=5, max=2880), dict(key="batch", label="Batch", default=8, min=1, max=32)]),
    dict(id="map", ends=True, name="Train the map model", module="bsgen2.train.map", note="Learns where notes go. The biggest model, so give it an evening or a night.",
         options=[dict(key="minutes", label="Minutes", default=240, min=5, max=7200), dict(key="batch", label="Batch", default=8, min=1, max=32)]),
    dict(id="phrases", ends=True, name="Train on whole phrases", module="bsgen2.train.phrases", note="Learns to prefer what people did over its own version. A round is only kept if it helped.",
         options=[dict(key="minutes", label="Minutes", default=240, min=20, max=7200), dict(key="rounds", label="Rounds", default=3, min=1, max=20), dict(key="batch", label="Batch", default=4, min=1, max=16)]),
    dict(id="player", ends=True, name="Train the replay model", module="bsgen2.train.player", note="Learns to play maps from the replays of people. With too few of them here it gets 800 first.", once=True, optional=True,
         options=[dict(key="minutes", label="Minutes", default=60, min=5, max=2880), dict(key="batch", label="Batch", default=32, min=1, max=128)]),
    dict(id="check", name="Check the trained models", module="bsgen2.check", note="Only needed if you stopped a training step early.",
         options=[dict(key="songs", label="Songs", default=100, min=12, max=300)]),
    dict(id="fakes", ends=True, name="Write drafts for the critic", module="bsgen2.data.fakes", note="The map model maps parts of human-mapped songs.",
         options=[dict(key="songs", label="Songs", default=400, min=20, max=4000)]),
    dict(id="critic", ends=True, name="Train the critic", module="bsgen2.train.critic", note="Learns to tell those drafts from human maps. Only used with Critic strength above 0.",
         options=[dict(key="epochs", label="Rounds", default=30, min=2, max=200)]),
]


# how far the "Train everything" button goes. `rules` and `skip`: what it sets on the page besides the options. The others have no time limit
PLANS = [
    dict(id="evening", name="Evening", note="A first try", options=dict(data=dict(maps=1000), rhythm=dict(minutes=30), map=dict(minutes=60), phrases=dict(minutes=80, rounds=1), replays=dict(replays=300), player=dict(minutes=30), check=dict(songs=60), fakes=dict(songs=200), critic=dict(epochs=15))),
    dict(id="night", name="Night", note="A good balance", options=dict(data=dict(maps=3000), rhythm=dict(minutes=90), map=dict(minutes=180), phrases=dict(minutes=240, rounds=3), replays=dict(replays=800), player=dict(minutes=60), check=dict(songs=100), fakes=dict(songs=400), critic=dict(epochs=30))),
    dict(id="weekend", name="2 days", note="The best that fits in 48 hours on a laptop RTX 4060", rules=dict(hours=48), skip=["fakes", "critic"], options=dict(data=dict(maps=8000), rhythm=dict(minutes=120), map=dict(minutes=1140), phrases=dict(minutes=900, rounds=6), replays=dict(replays=2000), player=dict(minutes=120), check=dict(songs=160), fakes=dict(songs=800), critic=dict(epochs=30))),
    dict(id="all", name="All out", note="The strongest this computer can train", options=dict(data=dict(maps=12000), rhythm=dict(minutes=600), map=dict(minutes=2400), phrases=dict(minutes=3600, rounds=12), replays=dict(replays=4000), player=dict(minutes=300), check=dict(songs=200), fakes=dict(songs=1500), critic=dict(epochs=40))),
]


def step_running():
    p = train.get("proc")
    return p is not None and p.poll() is None


def auto_running():
    return (train.get("auto") or {}).get("state") == "running"


def train_running():
    return step_running() or auto_running()


MOST_GOES = 10
MAP_BYTES = 2_800_000  # of disk, for one map to learn from
MOST_HOURS = 240
RESULT = dict(rhythm="rhythm", map="map", phrases="map", player="player")  # which model a step trains and tests


def rules_of(given, old=None):
    """What to do as training goes: extra goes for a model that isn't clearly better, whether to move on once one is, how many tests without
    a gain end a step, after how many hours to wrap up, and what a failed step does. Everything can be changed while it runs."""
    out = dict(old or dict(goes=0, enough=False, patience=0, hours=0, failed="stop"))
    for k, v in (given or {}).items():
        if k == "failed" and v in ("stop", "retry", "skip"):
            out[k] = v
        elif k == "enough":
            out[k] = bool(v)
        elif k in ("goes", "patience", "hours"):
            try:
                v = float(v or 0)
                v = min(max(v, 0), dict(goes=MOST_GOES, patience=50, hours=MOST_HOURS)[k]) if v == v else out[k]
                out[k] = v if k == "hours" else int(v)
            except (TypeError, ValueError, OverflowError):
                pass
    return out


def ask(auto):
    """Tells the running step what is wanted of it (see live.py)."""
    p = paths.RUNS / "ask.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    with asking:
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(pause=auto["paused"], finish=bool(auto["ending"]), more=auto["more"], patience=auto["rules"]["patience"])))
        for turn in range(20):
            try:
                return tmp.replace(p)
            except PermissionError:  # Windows, while the step reads it
                time.sleep(0.05)
        raise HTTPException(503, "The step that is running couldn't be told. Try again.")


asking = threading.Lock()


def used(auto):
    """Seconds a run has been going, without the time the computer slept."""
    return time.time() - auto["began"] - auto.get("slept", 0)


def late(auto):
    return bool(auto["rules"]["hours"]) and used(auto) > auto["rules"]["hours"] * 3600


SHORTEST = dict(rhythm=20, map=30, phrases=45, player=10)  # minutes; an extra go with less isn't worth its test


def fit_in(auto, options, at):
    """The options of the step at `at` once the time for everything is limited. The learning rate falls with the minutes a step is given, so one
    that is cut off half-way is worth much less than one that knew. So when what is left is too little for what is planned, all that is still to
    come gets shorter by the same part. None: there is too little left for an extra go."""
    i, given = auto["steps"][at], options[auto["steps"][at]]
    timed = lambda x: any(o["key"] == "minutes" for o in next(s for s in STEPS if s["id"] == x)["options"])
    if not auto["rules"]["hours"] or not timed(i) or auto.get("alone"):
        return given
    minutes = lambda x: option(next(s for s in STEPS if s["id"] == x), options.get(x) or {}, "minutes")
    later = [x for k, x in enumerate(auto["steps"]) if k > at and k not in auto["skips"]]
    whole = {x: pace.estimate(x, dict(options.get(x) or {}, minutes=minutes(x), songs=tests_on(options)), missing=True) if timed(x) else (train.get("times") or {}).get(x, 0) for x in {i, *later}}
    left = auto["rules"]["hours"] * 3600 - used(auto)
    training = 60 * sum(minutes(x) for x in [i, *later] if timed(x))
    share = (left - sum(whole[x] for x in [i, *later]) + training) / max(training, 1)
    if share >= 1:
        return given
    if at >= auto.get("planned", len(auto["steps"])) and share * minutes(i) < SHORTEST.get(i, 20):
        return None
    low = next(o["min"] for s in STEPS if s["id"] == i for o in s["options"] if o["key"] == "minutes")
    out = dict(given, minutes=max(int(share * minutes(i)), low))
    if i == "phrases":  # fewer rounds rather than short ones
        rounds = option(next(s for s in STEPS if s["id"] == i), given, "rounds")
        out["rounds"] = max(round(rounds * out["minutes"] / minutes(i)), 1)
    return out


def tests_on(options):
    return max(int((options.get("check") or {}).get("songs") or pace.CHECKED), pace.CHECKED)


def write_down(auto, options):
    """Keeps the run on disk, so that it can go on after a crash or a restart of the computer."""
    p = paths.RUNS / "run.json"
    with contextlib.suppress(OSError):
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(auto=auto, options=options, times=train.get("times"), at=time.time())), encoding="utf-8")
        tmp.replace(p)


def broken_off():
    """The last run if something other than its end or the person ended it."""
    try:
        was = json.loads((paths.RUNS / "run.json").read_text(encoding="utf-8"))
        a = was["auto"]
        known = {s["id"] for s in STEPS}
        return was if a["state"] in ("running", "failed") and len(a["done"]) < len(a["steps"]) and set(a["steps"]) <= known else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ready(more=0):
    """What should be right before a long run: [{ok, text}]."""
    import torch
    out = []
    say = lambda ok, text: out.append(dict(ok=ok, text=text))
    if torch.cuda.is_available():
        free, total = torch.cuda.mem_get_info()
        say(True, f"{torch.cuda.get_device_name(0)} can be used")
        say(free > 0.72 * min(total, 8e9), f"{free / 1e9:.1f} of {total / 1e9:.1f} GB graphics memory is free" + ("" if free > 0.72 * min(total, 8e9) else ". Close games and other programs that use the card"))
    else:
        say(False, "No NVIDIA card can be used, so training would take about eight times as long or more")
    need, disk = more * MAP_BYTES + 8e9, shutil.disk_usage(paths.HOME).free
    say(disk > need, f"{disk / 1e9:.0f} GB of disk is free, and about {need / 1e9:.0f} GB is needed")
    plugged = options.plugged_in()
    if plugged is not None:
        say(plugged, "The computer is plugged in" if plugged else "The computer runs on battery. Plug it in, or the card is far slower")
    say(sys.platform == "win32" or None, "The computer stays awake by itself while it trains. Leave the lid open, and pause Windows updates for these days" if sys.platform == "win32" else "Turn off sleep in the system's settings. A closed lid pauses the training")
    return out


def finished(s):
    """Whether "Train everything" can leave a step out because it was done before."""
    from bsgen import hub
    k = s.get("serves", s["id"])  # replays are only for the replay model
    return bool(s.get("once") or s.get("serves")) and hub.trained(k).exists() and hub.checked(k) is not None


def once_done(options):
    return {s["id"] for s in STEPS if finished(s) and not (options.get(s.get("serves", s["id"])) or {}).get("again")}


def option(s, given, key):
    o = next(o for o in s["options"] if o["key"] == key)
    return min(max(int(given.get(key) or o["default"]), o["min"]), o["max"])


def times(options, skip=(), fits=None, all_steps=True, plays=None):
    """{step: about how many seconds}. `fits` is (maps that pass the filters, how many of them are here), `plays` how many fitting replays are."""
    out = {}
    for s in STEPS:
        given = {o["key"]: option(s, options.get(s["id"]) or {}, o["key"]) for o in s["options"]}
        more = None if fits is None else max(min(given["maps"], fits[0]) - fits[1], 0) if s["id"] == "data" else None
        if s["id"] == "replays" and plays is not None:
            more = max(given["replays"] - plays, 0)
        given["songs"] = given.get("songs") or tests_on(options)
        out[s["id"]] = 0 if s["id"] in skip else round(pace.estimate(s["id"], given, more, missing=all_steps))
    return out


def again_with(kind):
    """The step that trains a model further: whole phrases for the map model, once it has been through that."""
    return "phrases" if kind == "map" and (paths.RUNS / "phrases" / "log.jsonl").exists() else kind


def left_now():
    """(seconds left of the running step, of the whole run), as far as it can be told."""
    if not (step_running() or auto_running()):
        return None, None
    asked, i = train.get("times") or {}, train.get("step")
    began = train.get("began") or time.time()
    if auto_running() and train["auto"].get("now") != i:  # between two steps
        i, began = train["auto"].get("now"), time.time()
    step = pace.told(began)
    if step is None:
        step = max(asked.get(i, 0) - (time.time() - began), 5)
    auto = train.get("auto")
    if not auto_running():
        return step, None
    if auto["ending"] and pace.doing(began) == "work":  # only the test is left
        s = next((s for s in STEPS if s["id"] == i), None)
        timed = s and any(o["key"] == "minutes" for o in s["options"])
        step = min(step, max(asked.get(i, 0) - 60 * option(s, train.get("given") or {}, "minutes"), 20) if timed else 20)
    at = len(auto["done"])
    later = [x for k, x in enumerate(auto["steps"]) if k > at and k not in auto["skips"]] if auto["then"] != "stop" else []
    if auto["then"] == "again":
        later.append(i)
    whole = step + sum(asked.get(x, 0) for x in later)
    if auto["rules"]["hours"]:  # nothing new starts after that, and the running step ends
        whole = min(whole, max(3600 * auto["rules"]["hours"] - used(auto), step if auto["ending"] else 0))
    return step, whole


def results(maps=0):
    """How the models trained here did against the original, and how many more tries are worth it for those that didn't win."""
    from bsgen import hub

    from . import advice
    out = {}
    gone = (train.get("auto") or {}).get("go", 0)
    for k in hub.CHECKED:
        if hub.trained(k).exists():
            got = hub.checked(k) or {}
            out[k] = dict(name=ABOUT[k][0], used=hub.pick(k) == hub.trained(k), retry=advice.retries(got, gone, maps), step=again_with(k), **{x: got[x] for x in ("verdict", "closer", "songs", "rules", "by") if x in got})
    return out


@app.get("/api/train")
def train_state():
    from .data.prepare import index
    rows = index()
    levels = [d for r in rows for d in r["diffs"]]
    hist = [0] * 16
    for d in levels:
        hist[min(int(d["stars"]), 15)] += 1
    logs = {}
    for k in ("rhythm", "map", "phrases", "player", "critic"):
        p = paths.RUNS / k / "log.jsonl"
        if p.exists():
            lines = [json.loads(x) for x in p.read_text().splitlines()[-4000:]]
            start = max((i for i, x in enumerate(lines) if x.get("event") == "start"), default=0)
            lines = lines[start:]
            keep_ = [x for x in lines if x.get("event") != "train"]
            steps = [x for x in lines if x.get("event") == "train"]
            logs[k] = keep_ + steps[::max(len(steps) // 300, 1)]
    tail = []
    if train.get("log") and Path(train["log"]).exists():
        tail = Path(train["log"]).read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
    step_left, whole_left = left_now()
    was = None if train_running() else broken_off()
    cut = was and dict(step=was["auto"]["steps"][len(was["auto"]["done"])], at=len(was["auto"]["done"]), of=len(was["auto"]["steps"]), hours=round((was["at"] - was["auto"]["began"]) / 3600, 1), failed=was["auto"]["state"] == "failed")
    return dict(cut=cut, steps=STEPS, replays=replays_here(), replay_groups=plays_of.GROUPS, filter_groups=catalog.GROUPS, step_left=step_left, whole_left=whole_left, times=train.get("times"), maps=len(rows), held=sum(r["split"] == "test" for r in rows), levels=len(levels), hours=round(sum(r["seconds"] for r in rows) / 3600, 1),
                notes=sum(d["notes"] for d in levels), stars=hist, logs=logs, running=train.get("step") if step_running() or auto_running() else None, auto=train.get("auto"), plans=PLANS, once=[s["id"] for s in STEPS if finished(s)], results=results(len(rows)), map_bytes=MAP_BYTES, free=shutil.disk_usage(paths.HOME).free, last=train.get("step"),
                code=None if train.get("proc") is None else train["proc"].poll(), tail=tail, began=train.get("began"), phase=pace.doing(train["began"]) if step_running() else None)


def replays_here():
    here = plays_of.listing()
    accs = [0] * 11  # below 90%, then for each percent
    for p in here.values():
        accs[min(max(int(p["acc"] * 100 + 1e-6) - 89, 0), 10)] += 1
    return dict(count=len(here), levels=len({k.rsplit("_", 1)[0] for k in here}), hours=round(sum(p["sec"] for p in here.values()) / 3600, 1),
                fc=sum(bool(p.get("fc")) for p in here.values()), accs=accs)


def fitting(f, plays):
    """(maps that pass the filters, how many of them are here, how many aren't among the ones here), once the list of all maps is here,
    and how many of the replays here pass theirs."""
    from .data import prepare
    rows = [r for r in prepare.index() if r["split"] == "train"]
    fit = set(catalog.pick(paths.DATA, f).id) if (paths.DATA / "maps.parquet").exists() else None
    good = 0
    if plays_of.listing():
        use = prepare.choose(rows, paths.DATA, f, prepare.plays(paths.DATA, rows, look=False) if f["clean"] else {}, fit)
        good = sum(map(len, plays_of.usable(paths.DATA, plays, plays_of.rows_for(paths.DATA, use)).values()))
    if fit is None:
        return None, good
    mine = sum(r["id"] in fit for r in rows)
    return (len(fit), mine, len(rows) - mine), good


async def fits_of(options):
    from starlette.concurrency import run_in_threadpool
    given = lambda k: (options.get(k) or {}).get("filters") or {}
    return await run_in_threadpool(fitting, catalog.check(given("data")), plays_of.check(given("replays")))


@app.post("/api/train-plan")
async def train_plan(request: Request):
    """What the options and filters come to: how many maps, and about how long each step and plan takes."""
    r = await request.json()
    options, skip = r.get("options") or {}, set(r.get("skip") or ())
    fits, plays = await fits_of(options)
    skip |= once_done(options)
    whole = times(options, skip, fits, plays=plays)
    alone = times(options, (), fits, all_steps=False, plays=plays)
    asked = option(STEPS[0], options.get("data") or {}, "maps")
    more = 0 if "data" in skip else asked if fits is None else max(min(asked, fits[0]) - fits[1], 0)
    leaves = {i for p in PLANS for i in p.get("skip", ())}  # choosing a plan decides these anew
    return dict(ready=ready(more), fit=fits and fits[0], mine=fits and fits[1], left_out=fits and fits[2], replays=plays, steps=alone, whole=sum(whole.values()),
                plans={p["id"]: sum(times({k: dict(options.get(k) or {}, **v) for k, v in p["options"].items()}, skip - leaves | set(p.get("skip", ())), fits, plays=plays).values()) for p in PLANS})


@app.post("/api/train-clear")
def train_clear():
    """Forgets the downloaded maps, so a set with other filters can start from nothing. Trained models stay."""
    if train_running():
        raise HTTPException(409, "Stop the training first.")
    for d in ("songs", "fakes"):
        shutil.rmtree(paths.DATA / d, ignore_errors=True)
    for f in ("index.jsonl", "skipped.jsonl", "chosen.json", "plays.json"):
        (paths.DATA / f).unlink(missing_ok=True)
    return dict(ok=True)


@app.post("/api/train-clear/replays")
def replays_clear():
    """Removes the downloaded replays. The trained replay model stays."""
    if train_running():
        raise HTTPException(409, "Stop the training first.")
    shutil.rmtree(paths.DATA / "replays", ignore_errors=True)
    return dict(ok=True)


def launch(s, given):
    cmd = [sys.executable, "-u", "-m", s["module"]]
    for o in s["options"]:
        cmd += [f"--{o['key']}", str(option(s, given, o["key"]))]
    if s["id"] == "data":
        cmd += ["--filters", json.dumps(catalog.check(given.get("filters") or {}))]
    if s["id"] in ("rhythm", "map", "player"):
        if given.get("resume") and s["id"] != "player":
            cmd.append("--resume")
        kept.keep(s["id"])  # new training writes over the last result
    if given.get("run") and s["id"] in RESULT:
        cmd += ["--run", given["run"]] + (["--workers", str(given["workers"])] if given.get("workers") else [])
    if s["id"] == "check":
        if given.get("saved"):
            cmd += ["--saved", kept.where(given["saved"]).name]
        elif given.get("missing"):
            cmd.append("--missing")
    queue.forget_models()
    import gc
    import torch
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    log = paths.RUNS / f"{s['id']}.out"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a" if given.get("again_") else "w", encoding="utf-8") as f:  # what went wrong stays readable when it is tried again
        more, how = options.for_training()
        proc = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=paths.ROOT, **how, env=dict(os.environ, **more, PYTHONUTF8="1", BSGEN2_TELL=str(paths.RUNS / "progress.json"), BSGEN2_ASK=str(paths.RUNS / "ask.json"), BSGEN2_APP=str(os.getpid()), BSGEN2_LOOKS=str(given.get("looks") or 1), BSGEN2_SONGS=str(given.get("songs") or "")))
    options.step_back(proc)
    train.update(proc=proc, step=s["id"], given=given, log=str(log), began=time.time())
    return " ".join(["python", *cmd[2:]])


def remember_filters(f, plays=None):
    """Every trainer reads them from the training set's folder, so maps and replays that don't pass aren't learned from even when they are here."""
    if plays is not None:
        plays_of.want(paths.DATA, plays)
    if f is not None:
        from .data.prepare import want
        want(paths.DATA, f)


def may_train():
    if train_running():
        raise HTTPException(409, "Something is already training. Stop it first.")
    if queue.busy():
        raise HTTPException(409, "A map is being made. Wait for it to finish first.")


def stay_awake(on):
    """Windows would go to sleep in the middle of the night otherwise."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


def behind(steps):
    """The steps worth another go: those of a model that isn't clearly better than the original yet."""
    from bsgen import hub
    short = lambda kind: (hub.checked(kind) or {}).get("verdict") in ("same", "worse")
    return [s for s, kind in (("rhythm", "rhythm"), ("phrases" if "phrases" in steps else "map", "map")) if s in steps and short(kind)]


def bar(auto, at):
    """How sure this step's test has to be, as one of so many looks. All tests of a model in one run share the same 5% chance of being fooled,
    however often the plan changes on the way, and a little always stays for goes that are added later."""
    kind, rules = RESULT[auto["steps"][at]], auto["rules"]
    left = sum(k >= at and k not in auto["skips"] and RESULT.get(x) == kind for k, x in enumerate(auto["steps"]))
    left += max(rules["goes"] - auto["go"], 0) if kind != "player" else 0
    share = (1 - auto["spent"].get(kind, 0)) / (left + 0.25)
    auto["spent"][kind] = auto["spent"].get(kind, 0) + share
    return round(1 / share, 3)


RETRIES, RETRY_WAIT = 3, 10


def run_steps(auto, options):
    """One step after the other. It lives in the app, not the page, so the page can be closed. `auto` can change on the way (see train_live)."""
    from bsgen import hub
    rules, tried, told, waiting = auto["rules"], {}, 0, 0
    stay_awake(True)
    try:
        while auto["state"] == "running":
            at = len(auto["done"])
            if at and auto["then"] == "stop" or late(auto):
                auto["state"] = "done"
                if at < len(auto["steps"]):
                    auto["ended_by"] = "you" if auto["then"] == "stop" and at else "time"
                break
            if at == len(auto["steps"]):
                more = behind(auto["steps"]) if auto["go"] < rules["goes"] else []
                if not more:
                    auto["state"] = "done"
                    break
                auto["go"] += 1
                auto["steps"] += more
                for i in more:
                    options[i] = {k: v for k, v in options[i].items() if k != "resume"}
            i = auto["steps"][at]
            if rules["enough"] and RESULT.get(i) in auto["won"] and at not in auto["skips"]:
                auto["skips"].append(at)
            if at in auto["skips"]:
                auto["done"].append(i)
                continue
            auto["now"] = i
            if auto["paused"] or time.time() < waiting:
                time.sleep(0.3)
                continue
            s = next(s for s in STEPS if s["id"] == i)
            with stepping:
                if auto["state"] != "running":
                    break
                given = options.setdefault(i, {})
                again = auto.get("doing")  # what this very step was given before something ended it
                if again and again.get("at") == at:
                    given = dict(again["given"], again_=True)
                    if at in tried:
                        given["workers"] = 1  # most failures in the middle of the night are about memory
                else:
                    given = fit_in(auto, options, at)
                    if given is None:
                        auto.update(state="done", ended_by="time")
                        break
                    given = dict(given)
                    if i in RESULT:
                        given.update(looks=bar(auto, at), songs=tests_on(options), run=f"{auto['began']:.0f}-{at}")
                    auto["doing"] = dict(at=at, given=given)
                auto.update(ending=None, more=0, jump=False)
                ask(auto)
                launch(s, given)
                write_down(auto, options)
            wall, awake = time.time(), live.now()
            while True:
                try:
                    code = train["proc"].wait(1)
                    break
                except subprocess.TimeoutExpired:
                    gone = time.time() - wall - (live.now() - awake)
                    if gone > 5:  # it slept
                        auto["slept"] = auto.get("slept", 0) + gone
                    wall, awake = time.time(), live.now()
                    if wall - told > 30:
                        told = wall
                        write_down(auto, options)
                    if late(auto) and not auto["ending"]:
                        auto["ending"] = "time"
                        ask(auto)
            if auto["state"] != "running":
                break
            with stepping:
                if auto["jump"]:
                    auto["skips"].append(at)
                    auto["then"] = "on" if auto["then"] == "again" else auto["then"]
                elif code:
                    if rules["failed"] == "retry" and tried.get(at, 0) < RETRIES:
                        tried[at] = tried.get(at, 0) + 1
                        auto["again"] = auto.get("again", 0) + 1
                        waiting = time.time() + RETRY_WAIT  # a graphics driver that crashed needs a moment
                        continue
                    if rules["failed"] != "skip" and not s.get("optional") and not auto["go"]:
                        auto.update(state="failed", error=i)
                        break
                    auto["missed"].append(at)
                elif i in RESULT and (hub.checked(RESULT[i]) or {}).get("verdict") == "better" and RESULT[i] not in auto["won"]:
                    auto["won"].append(RESULT[i])
                if auto["then"] == "again":
                    auto["steps"].insert(at + 1, i)
                    auto["planned"] = auto.get("planned", len(auto["steps"]) - 1) + 1
                    auto["skips"] = [k + (k > at) for k in auto["skips"]]
                    options[i] = {k: v for k, v in options[i].items() if k != "resume"}
                    auto["then"] = "on"
                auto["done"].append(i)
    except Exception as e:
        auto.update(state="failed", error=auto.get("now"), why=explain(e))
    finally:
        auto.update(now=None, ended=time.time(), paused=False)
        write_down(auto, options)
        queue.forget_models()
        stay_awake(False)


def new_run(steps, rules=None, alone=False):
    return dict(state="running", steps=steps, alone=alone, rules=rules_of(rules), then="on", paused=False, ending=None, more=0, jump=False, skips=[], won=[], spent={},
                go=0, missed=[], done=[], now=steps[0], began=time.time(), planned=len(steps))


def set_going(steps, options, rules, alone=False, spent=()):
    auto = train["auto"] = new_run(steps, rules, alone)
    auto["spent"].update(spent)
    threading.Thread(target=run_steps, args=(auto, options), daemon=True, name="training").start()


stepping = threading.Lock()


@app.post("/api/train-all")
async def train_all(request: Request):
    """Every step in order, from the first map downloaded to the last check."""
    r = await request.json()
    may_train()
    options = {k: dict(v) for k, v in (r.get("options") or {}).items() if isinstance(v, dict)}
    skip = set(r.get("skip") or ()) | once_done(options)
    steps = [s["id"] for s in STEPS if s["id"] not in skip]
    if not steps:
        raise HTTPException(400, "Every step is left out. Turn at least one back on.")
    remember_filters((options.get("data") or {}).get("filters"), (options.get("replays") or {}).get("filters"))
    fits, plays = await fits_of(options)
    train["times"] = times(options, fits=fits, plays=plays)
    options["check"] = dict(options.get("check") or {}, missing=True)  # training checks its own result
    set_going(steps, options, rules_of(r.get("rules")))
    return dict(ok=True)


@app.post("/api/train-on")
def train_on():
    """Goes on with a run that a crash, an error or a restart of the computer broke off. Finished steps stay done, and the one that was
    running goes on from its last save."""
    may_train()
    was = broken_off()
    if not was:
        raise HTTPException(409, "There is no run to go on with.")
    auto, off = was["auto"], time.time() - was["at"]
    auto.update(state="running", paused=False, ending=None, more=0, jump=False, began=auto["began"] + off, now=auto["steps"][len(auto["done"])])
    for k in ("error", "why", "ended", "ended_by"):
        auto.pop(k, None)
    auto["rules"] = rules_of(auto.get("rules"))
    train.update(auto=auto, times=was.get("times"))
    threading.Thread(target=run_steps, args=(auto, was["options"]), daemon=True, name="training").start()
    return dict(ok=True)


@app.get("/api/night")
def night_now():
    from . import night
    return dict(plan=night.view(), waiting=sum(j.state == "queued" for j in queue.jobs.values()), here=not running.get("colab"))


@app.post("/api/night")
async def plan_night(request: Request):
    """Maps that wait start at a time, training follows, then the computer sleeps or turns off. `train`: what /api/train-all takes."""
    import asyncio

    from . import night
    at_home(request)
    r = await request.json()
    what = r.get("train")
    if train_running():
        raise HTTPException(409, "A model is training already. Plan the night once it is done.")
    if r.get("then", "nothing") != "nothing" and running.get("colab"):
        raise HTTPException(400, "Google's computer can't be put to sleep from here.")

    class Asked:
        async def json(self):
            return what
    train_it = (lambda: asyncio.run(train_all(Asked()))) if isinstance(what, dict) else None
    at = r.get("at")
    return dict(plan=night.begin(queue, float(at) if at is not None else None, train_it, r.get("then", "nothing"), train_running, stay_awake))


@app.delete("/api/night")
def no_night(request: Request):
    from . import night
    at_home(request)
    night.cancel(queue)
    return dict(ok=True)


@app.post("/api/train-more")
async def train_more(request: Request):
    """More tries for models that aren't clearly better than the original yet: {tries: {kind: how many}}. A model that wins on the way gets no more."""
    r = await request.json()
    may_train()
    from bsgen import hub
    want = {k: n for k, n in (r.get("tries") or {}).items() if k in hub.CHECKED and isinstance(n, int) and 0 < n <= MOST_GOES}
    if not want:
        raise HTTPException(400, "Pick a model and how many tries.")
    from .data.prepare import index
    if not index():
        raise HTTPException(400, "The maps to learn from aren't here any more. Get them first, with the first step.")
    options = {k: {a: b for a, b in v.items() if a != "resume"} for k, v in (r.get("options") or {}).items() if isinstance(v, dict)}
    remember_filters((options.get("data") or {}).get("filters"), (options.get("replays") or {}).get("filters"))
    train["times"] = times(options, all_steps=False)
    set_going([again_with(k) for k, n in want.items() for _ in range(n)], options, dict(rules_of(r.get("rules")), goes=0, enough=True),
              spent={k: 0.5 for k in want})  # these come on top of a run that didn't win, so luck counts for less
    return dict(ok=True)


@app.post("/api/train-live")
async def train_live(request: Request):
    """Changes the run while it goes on. `at` is the place of the step the page showed, so that nothing meant for one step hits the next."""
    from starlette.concurrency import run_in_threadpool
    await run_in_threadpool(change_run, await request.json())
    return dict(ok=True)


def change_run(r):
    auto = train.get("auto")
    if not auto_running():
        raise HTTPException(409, "Nothing is training any more.")
    with stepping:
        at, step = len(auto["done"]), auto["now"]
        own = [k for k in ("then", "finish", "more", "next") if r.get(k)]
        if own and r.get("at") != at:
            raise HTTPException(409, "That step has just ended. Look again at what is running now.")
        can = next((s for s in STEPS if s["id"] == step), {})
        timed = any(o["key"] == "minutes" for o in can.get("options", ()))
        if (r.get("finish") or r.get("more")) and step_running() and pace.doing(train["began"]) == "check":
            raise HTTPException(400, "The training of this step is over. Its result is being tested now.")
        if r.get("then") and (r["then"] not in ("on", "again", "stop") or r["then"] == "again" and not timed):
            raise HTTPException(400, "Only a step that trains a model for some minutes can be done once more.")
        if r.get("finish") and (not can.get("ends") or not step_running()):
            raise HTTPException(400, "This step can't be ended early. You can skip or stop it.")
        if r.get("more") and (not timed or not step_running()):
            raise HTTPException(400, "This step doesn't go by time.")
        if isinstance(r.get("rules"), dict):
            auto["rules"].update(rules_of(r["rules"], auto["rules"]))
        if r.get("then"):
            auto["then"] = r["then"]
        if "pause" in r:
            auto["paused"] = bool(r["pause"])
        if r.get("finish"):
            auto["ending"] = "you"
        if r.get("more"):
            auto["more"] = min(auto["more"] + (min(max(r["more"], 1), 1440) if isinstance(r["more"], int) else 0), 7200)
        if isinstance(r.get("leave"), int) and at < r["leave"] < len(auto["steps"]):
            auto["skips"] = [k for k in auto["skips"] if k != r["leave"]] + ([r["leave"]] if r.get("out", True) else [])
        ask(auto)
        if r.get("next"):
            auto["jump"] = True
            end_step()


@app.post("/api/train/{step}")
async def train_start(step: str, request: Request):
    s = next((x for x in STEPS if x["id"] == step), None)
    if s is None:
        raise HTTPException(404)
    may_train()
    given = await request.json()
    if given.get("saved"):
        kept.where(given["saved"])
    remember_filters(given.get("filters"), given.get("plays"))
    fits, plays = await fits_of(dict(data=given, replays=dict(filters=given.get("plays")))) if step in ("data", "replays") else (None, None)
    train["times"] = times({step: given}, fits=fits, all_steps=False, plays=plays)
    set_going([step], {step: given}, rules_of(given.pop("rules", None)), alone=True)
    return dict(ok=True)


def end_step():
    if step_running():
        pid = train["proc"].pid
        helpers = live.helpers(pid)
        train["proc"].terminate()
        try:
            train["proc"].wait(10)
        except subprocess.TimeoutExpired:
            train["proc"].kill()
        for x in helpers:
            try:
                os.kill(x, 15)
            except OSError:
                pass


@app.post("/api/train-stop")
def train_stop():
    if auto_running():
        train["auto"].update(state="stopped")
    with stepping:
        end_step()
    return dict(ok=True)


@app.get("/api/system")
def system(sizes: bool = True):
    out = device_info()
    if sizes:  # reads every file's size, which can take seconds
        out.update(library=options.size(paths.LIBRARY), uploads=options.size(paths.UPLOADS), dataset=options.size(paths.DATA), runs=options.size(paths.RUNS))
    out.update(home=str(paths.HOME), python=sys.version.split()[0], platform=sys.platform)
    step, whole = left_now()
    if step is not None:
        out["training"] = dict(name=next((s["name"] for s in STEPS if s["id"] == train.get("step")), "Training"), left=step if whole is None else whole)
    return out


@app.post("/api/gpu")
def test_gpu():
    """Tests the headset's graphics chip again."""
    from bsgen import gpu
    if not gpu.here():
        raise HTTPException(404, "This computer has no such chip.")
    if any(j.state in ("queued", "running") for j in queue.jobs.values()):
        raise HTTPException(409, "A map is being made. Test the GPU when it's done.")
    gpu.again()
    return device_info()


# the app itself

def at_home(request):
    """Folders and settings of this computer aren't for others in the network, when the app was opened to them."""
    if running.get("colab"):  # only its owner gets there, and through Google's servers
        return
    if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "Only the computer the app runs on can do this.")


@app.get("/api/options")
def app_options():
    return dict(options=options.get(), defaults=options.DEFAULTS, cpu=os.cpu_count(), here=options.get()["game_folder"] != "" and Path(options.get()["game_folder"]).is_dir())


@app.post("/api/options")
async def set_options(request: Request):
    at_home(request)
    options.put(await request.json())
    return app_options()


@app.get("/api/viewer-settings")
def viewer_settings():
    own = relay.own_look()
    return dict(name=own["name"], at=own["at"]) if own else dict(name=None)


@app.post("/api/viewer-settings")
async def bring_viewer_settings(request: Request, file: UploadFile = File(...)):
    """A settings file saved by BeatLeader's viewer, for the viewer in this app."""
    at_home(request)
    try:
        relay.bring_look(file.filename, await file.read(2_000_000))
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return viewer_settings()


@app.delete("/api/viewer-settings")
def drop_viewer_settings(request: Request):
    at_home(request)
    relay.drop_look()
    return viewer_settings()


@app.get("/api/phone")
def phone_now(request: Request):
    from . import remote
    at_home(request)
    return dict(remote.view(), can=not running.get("colab"))


@app.post("/api/phone")
async def set_phone(request: Request):
    """Turns the page for phones on or off. `forget`: a device that isn't let in any more, or "all"."""
    from . import remote
    at_home(request)
    if running.get("colab"):
        raise HTTPException(400, "This only works when the app runs on your own computer.")
    r = await request.json()
    if "on" in r:
        options.put(dict(phone=bool(r["on"])))
        remote.start(running.get("port") or options.get()["port"]) if r["on"] else remote.stop()
    if r.get("forget"):
        remote.forget(None if r["forget"] == "all" else str(r["forget"]))
    if r.get("code"):
        remote.code(new=True)
    return phone_now(request)


@app.get("/api/options/game")
def find_game():
    return options.find_game()


@app.post("/api/options/show/{what}")
def show_folder(what: str, request: Request):
    at_home(request)
    if what not in options.FOLDERS:
        raise HTTPException(404)
    options.show(what)
    return dict(ok=True)


@app.post("/api/options/clear-songs")
def clear_songs(request: Request):
    at_home(request)
    if queue.busy():
        raise HTTPException(409, "Wait for the map being made to finish first.")
    freed = options.clear_uploads()
    songs.clear()
    return dict(freed=freed)


@app.post("/api/library/{name}/game")
def map_to_game(name: str, request: Request):
    at_home(request)
    to, new = options.to_game(on_shelf(name))
    return dict(folder=str(to), new=new)


@app.post("/api/update-check")
def update_check():
    return options.update()


def not_now():
    """An update or a restart in the middle of something would break it."""
    if train_running():
        raise HTTPException(409, "A model is training. Wait for it to finish, or stop it on the Train page.")
    if queue.busy():
        raise HTTPException(409, "A map is being made. Wait for it to finish first.")
    if any(w.get("state") == "playing" for w in watching.values()):
        raise HTTPException(409, "The bot is playing a map. Wait for it to finish first.")


@app.post("/api/update")
def update_now(request: Request):
    at_home(request)
    with updating:
        not_now()
        if running.get("updated"):
            return running["updated"]
        running["updating"] = True
        try:
            running["updated"] = got = options.install()
        finally:
            running["updating"] = False
        return got


updating = threading.Lock()


@app.get("/api/alive")
def alive():
    return dict(id=running["id"])


@app.post("/api/restart")
def restart(request: Request):
    """Ends this app and starts it again. `port` is where it will be."""
    at_home(request)
    with updating:
        not_now()
        if "server" not in running:
            raise HTTPException(409, "The app wasn't started by itself, so it can't restart itself. Close it and start it again.")
        if not running.get("again"):
            running["again"] = True
            threading.Timer(0.5, lambda: setattr(running["server"], "should_exit", True)).start()
    return dict(id=running["id"], port=running["port"] or options.get()["port"])


@app.get("/api/about")
def about():
    from . import meaning, ranked
    from .data.prepare import index
    rows = index()
    return dict(version=__version__, updated=bool(running.get("updated")), build=options.build(), settings=sum(len(g["items"]) for g in settings.GROUPS), presets=len(settings.PRESETS),
                maps=len(list(paths.LIBRARY.glob("*.zip"))) if paths.LIBRARY.exists() else 0, learned=len(rows), hours=round(sum(r["seconds"] for r in rows) / 3600, 1),
                patterns=[dict(name=n, ref=meaning.REFS.get(k, "")) for k, n in meaning.NAMES.items()],
                sites=[dict(id=k, name=v["name"], url=v["url"], hand=ranked.BY_HAND[k]) for k, v in ranked.SITES.items()], note=ranked.AI_NOTE)


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")


def wait_for(host, port, seconds=20):
    """After a restart: until the last one has let go of its address."""
    import socket
    for turn in range(seconds * 5):
        with socket.socket() as s:
            if os.name != "nt":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                return s.bind((host, port))
            except OSError:
                time.sleep(0.2)


def on_colab():
    """Google gives every port an address of its own there and lets only the notebook's owner in, so the preview moves into the app's own address."""
    from starlette.routing import Mount
    running["colab"] = True
    hosts.clear()
    if relay.HERE.exists():
        app.router.routes.insert(0, Mount("/player", app=relay.make(None, on_shelf, readable, framed=False)))
        relay.state["port"] = "player"


def main():
    import argparse
    import webbrowser

    import uvicorn
    ap = argparse.ArgumentParser(prog="python -m bsgen2", description="BSGen 2: Beat Saber maps from any song, made on this computer.")
    ap.add_argument("--port", type=int, help="7860, or the one chosen under More, Settings")
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 opens the app to everyone on your network")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--colab", action="store_true", help="for Google Colab, where the page is shown inside a notebook (launch.py adds this there)")
    a = ap.parse_args()
    paths.ensure()
    mine = options.get()
    running["port"] = a.port  # only if it was asked for
    a.port = a.port or mine["port"]
    if mine["uploads_days"]:
        options.clear_uploads(days=mine["uploads_days"])
    ensure_ffmpeg()
    if a.host not in ("127.0.0.1", "localhost"):
        hosts.clear()
    if os.environ.pop("BSGEN2_RESTARTED", None):
        wait_for(a.host, a.port)
    if a.colab:
        on_colab()
    else:
        relay.start(relay.make(hosts, on_shelf, readable), a.host, a.port)
    if mine["phone"] and not a.colab:
        from . import remote
        remote.start(a.port)
    if not a.no_browser and not a.colab and mine["open_browser"]:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{a.port}")).start()
    print(f"BSGen 2 is at http://127.0.0.1:{a.port}  (Ctrl+C stops it)")
    running["server"] = server = uvicorn.Server(uvicorn.Config(app, host=a.host, port=a.port, log_level="warning", timeout_graceful_shutdown=3))
    server.run()
    if not server.started:
        sys.exit(3)
    if running.get("again"):
        print("Starting again...", flush=True)
        options.start_again(["--host", a.host, "--no-browser", *(["--port", str(running["port"])] if running["port"] else [])])
        os._exit(0)  # whatever still runs in the background must not hold the window open

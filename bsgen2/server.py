"""The local web app. It only listens on this computer unless told otherwise.

    python -m bsgen2
"""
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

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, paths, relay, settings
from .data import catalog
from .jobs import Job, Queue

WEB = Path(__file__).with_name("web")
AUDIO = {".mp3", ".ogg", ".egg", ".wav", ".flac", ".m4a", ".aac", ".opus", ".wma", ".aiff"}
MAX_UPLOAD = 400 << 20
app = FastAPI(title="BSGen 2", docs_url=None, redoc_url=None)
queue = Queue()
songs, reports, train = {}, {}, {}
hosts = {"127.0.0.1", "localhost", "[::1]", "testserver"}
REPLAYER = os.environ.get("BSGEN2_REPLAYER", "https://replayer.beatleader.com")  # the only other site that may read maps and replays
SHARED = re.compile(r"/api/library/[^/]+/(zip|replay/[^/]+\.bsor)")


@app.middleware("http")
async def only_this_page(request: Request, call_next):
    """Other websites open in the same browser must not be able to drive the app."""
    host = re.sub(r":\d+$", "", request.headers.get("host", ""))
    if hosts and host not in hosts:
        return JSONResponse({"detail": "Unknown host."}, 403)
    origin = request.headers.get("origin")
    path = request.scope["path"]  # request.url cuts names at a "#"
    share = origin == REPLAYER and SHARED.fullmatch(path)
    allow = {"Access-Control-Allow-Origin": REPLAYER, "Vary": "Origin", "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges"}
    if share and request.method == "OPTIONS":
        return Response(status_code=204, headers=dict(allow, **{"Access-Control-Allow-Methods": "GET, HEAD", "Access-Control-Allow-Headers": "Range",
                                                                "Access-Control-Allow-Private-Network": "true", "Access-Control-Allow-Local-Network": "true", "Access-Control-Max-Age": "600"}))
    if request.method not in ("GET", "HEAD") and origin and re.sub(r"^https?://", "", origin) != request.headers.get("host"):
        return JSONResponse({"detail": "Requests from other sites aren't allowed."}, 403)
    r = await call_next(request)
    if share:
        r.headers.update(allow)
    if not path.startswith("/api/library"):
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
    from bsgen import sample
    out["fast_rules"] = sample.NATIVE is not None
    return out


def mappers():
    from bsgen import hub
    try:
        p = hub.map_model()
        side = p.with_suffix(".json")
        if side.exists():
            return [m for m in json.loads(side.read_text()).get("mappers", []) if m and m != "various mappers"]
        return [m for m in json.loads(hub.base_map().with_suffix(".json").read_text()).get("mappers", []) if m]
    except Exception:
        return []


@app.get("/api/meta")
def meta():
    from bsgen import export
    return dict(version=__version__, groups=settings.GROUPS, presets=settings.PRESETS, difficulties=settings.DIFFICULTIES,
                njs=[export.typical_njs(x / 2) for x in range(0, 33)], device=device_info())


@app.get("/api/mappers")
def mapper_names():
    return mappers()


# songs

def tidy(name):
    return re.sub(r"[^\w .()&'-]", "_", Path(name).name)[:120] or "song"


async def keep(file: UploadFile, folder, suffixes):
    name = tidy(file.filename or "file")
    if Path(name).suffix.lower() not in suffixes:
        raise HTTPException(400, f"{Path(name).suffix or 'That file'} isn't supported here. Use {', '.join(sorted(suffixes))}.")
    folder.mkdir(parents=True, exist_ok=True)
    out, size = folder / name, 0
    with open(out, "wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD:
                f.close(), out.unlink()
                raise HTTPException(413, "That file is over 400 MB.")
            f.write(chunk)
    return out


@app.post("/api/songs")
async def add_song(file: UploadFile = File(...)):
    i = uuid.uuid4().hex[:12]
    path = await keep(file, paths.UPLOADS / i, AUDIO)
    songs[i] = dict(id=i, path=str(path), state="reading", name=path.stem)
    threading.Thread(target=listen, args=(songs[i],), daemon=True).start()
    return public(songs[i])


def public(s):
    return {k: v for k, v in s.items() if k != "path"}


def listen(s):
    """A first look at the song: tags, tempo, loudness, energy and the stars it suits, so the settings start informed."""
    try:
        import librosa
        import numpy as np
        from bsgen import artwork, hub, rhythm, sample, songstars, timing
        title, artist, dur, picture = artwork.song_info(s["path"])
        s.update(title=title, artist=artist or "", cover=bool(picture))
        if picture:
            Path(s["path"]).with_name("cover.bin").write_bytes(picture)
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
        s.update(bpm=round(float(secs[0][1]), 2), tempos=[dict(at=round(float(a), 1), bpm=round(float(b), 2)) for a, b, _ in secs],
                 first_beat=round(1000 * float(secs[0][2])), state="ready")
    except Exception as e:
        from .jobs import explain
        msg = "That file couldn't be read as audio." if isinstance(e, subprocess.CalledProcessError) else explain(e)
        # the map can still be made if only the extras failed
        s.update(state="partly" if "wave" in s else "failed", error=msg)


def song(i):
    if i not in songs:
        raise HTTPException(404, "That song isn't loaded any more. Add it again.")
    return songs[i]


@app.get("/api/songs/{i}")
def get_song(i: str):
    return public(song(i))


@app.get("/api/songs/{i}/audio")
def song_audio(i: str):
    return FileResponse(song(i)["path"])


@app.get("/api/songs/{i}/cover")
def song_cover(i: str):
    p = Path(song(i)["path"]).with_name("cover.bin")
    if not p.exists():
        raise HTTPException(404)
    return Response(p.read_bytes(), media_type="image/jpeg")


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
        title = "YouTube song"
    else:
        raise HTTPException(400, "Add a song first.")
    levels = r.get("levels") or []
    a = settings.to_args(r.get("settings") or {}, levels, audio, youtube, picture, paths.LIBRARY)
    if youtube:
        use = youtube_login()["use"]
        a.cookies = str(COOKIES) if use == "file" else None
        a.cookies_from_browser = use if use not in ("none", "file") else None
    if a.device.startswith("cuda") and not device_info()["cuda"]:
        raise HTTPException(400, "No CUDA graphics card was found. Set “Run on” to Auto or Processor, or see the System page.")
    if train_running():
        raise HTTPException(409, "Training is using the graphics card. Stop it or wait for it to finish.")
    if playing.locked():
        raise HTTPException(409, "A replay is being made. Wait for it to finish first.")
    job = queue.add(Job(a, r.get("settings", {}).get("title") or title, dict(levels=len(a.stars), names=a.difficulty, stars=a.stars, request=r)))
    return job.view()


@app.get("/api/jobs")
def jobs():
    return [{k: v for k, v in queue.jobs[i].view().items() if k != "log"} for i in reversed(queue.order)]


def job(i):
    if i not in queue.jobs:
        raise HTTPException(404, "That map isn't in the list any more.")
    return queue.jobs[i]


@app.get("/api/jobs/{i}")
def one_job(i: str, since: int = 0):
    return job(i).view(since)


@app.post("/api/jobs/{i}/stop")
def stop_job(i: str):
    job(i)
    return queue.cancel(i).view()


# finished maps

def in_library(name, ext=".zip"):
    p = (paths.LIBRARY / f"{name}{ext}").resolve()
    if p.parent != paths.LIBRARY.resolve() or not p.exists():
        raise HTTPException(404, "That map isn't in the library.")
    return p


@app.get("/api/library")
def library():
    from . import analysis
    out = []
    for p in sorted(paths.LIBRARY.glob("*.zip"), key=lambda p: -p.stat().st_mtime):
        try:
            out.append(analysis.summary(p))
        except Exception as e:
            out.append(dict(name=p.stem, title=p.stem, broken=str(e)[:120], made=p.stat().st_mtime, levels=[], size=p.stat().st_size, replays=[]))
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
        name, k = p.stem, 2
        while (paths.LIBRARY / f"{name}.zip").exists():
            name, k = f"{p.stem} {k}", k + 1
        shutil.copyfile(p, paths.LIBRARY / f"{name}.zip")
    return dict(name=name)


@app.get("/api/library/{name}/report")
def map_report(name: str):
    from . import analysis
    p = in_library(name)
    key = (name, p.stat().st_mtime)
    if key not in reports:
        try:
            reports[key] = json.dumps(analysis.report(p))
        except Exception as e:
            raise HTTPException(400, f"This map couldn't be read: {e}") from None
        while len(reports) > 12:
            reports.pop(next(iter(reports)))
    return Response(reports[key], media_type="application/json")


def member(name, find):
    import zipfile
    from bsgen import beatmap
    with zipfile.ZipFile(in_library(name)) as z:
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


@app.get("/api/library/{name}/cover")
def map_cover(name: str):
    def cover(z):
        from bsgen import beatmap
        d = json.loads(z.read(beatmap._member(z, "Info.dat")).decode("utf-8-sig"))
        return d.get("_coverImageFilename") or d.get("coverImageFilename") or "cover.jpg"
    return Response(member(name, cover), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})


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


@app.get("/api/library/{name}/zip")
def map_zip(name: str, request: Request):
    p = in_library(name)
    if request.headers.get("origin") == REPLAYER and (fixed := readable(p)):
        return Response(fixed, media_type="application/zip")
    return FileResponse(p, filename=p.name)


@app.get("/api/library/{name}/replay/{file}")
def map_replay(name: str, file: str):
    in_library(name)
    if not file.startswith(name) or not file.endswith(".bsor"):
        raise HTTPException(404)
    return FileResponse(in_library(file[:-5], ".bsor"), filename=file)


# replays, watched on BeatLeader's site

watching, playing = {}, threading.Lock()


def replay_of(name, difficulty):
    return next((p for p in sorted(paths.LIBRARY.glob(f"{re.sub(r'([][*?])', r'[\1]', name)}*.bsor")) if p.stem.endswith(f" {difficulty}")), None)


def play_level(name, difficulty, w):
    try:
        from bsgen import botplay, hub
        dev = "cuda" if __import__("torch").cuda.is_available() else "cpu"
        zip_path = in_library(name)
        with playing:
            def tick(done, total):
                w["part"] = round(done / max(total, 1), 3)
            model = botplay.load_player(hub.player_model(), dev)
            motion = botplay.play_motion(model, zip_path, difficulty, dev=dev, progress=tick)
            out = zip_path.with_name(f"{name} {difficulty}.bsor")
            tmp = out.with_suffix(".tmp")
            w["about"] = botplay.describe(botplay.save_replay(zip_path, difficulty, motion, tmp))
            tmp.replace(out)
        w["state"] = "ready"
    except Exception as e:
        from .jobs import explain
        w.update(state="failed", error=explain(e))


def watch_view(name, difficulty, agent="Mozilla/5.0"):
    from urllib.parse import quote
    p, w = replay_of(name, difficulty), watching.get((name, difficulty), {})
    if p:
        at = f"api/library/{quote(name, safe='')}"
        return dict(state="ready", site=REPLAYER, relay=relay.ready(REPLAYER, agent), replay=f"{at}/replay/{quote(p.name, safe='')}", zip=f"{at}/zip", about=w.get("about"))
    return dict(state=w.get("state", "none"), part=w.get("part", 0), error=w.get("error"))


@app.get("/api/library/{name}/watch/{difficulty}")
def watch(name: str, difficulty: str, request: Request):
    in_library(name)
    return watch_view(name, difficulty, request.headers.get("user-agent", "Mozilla/5.0"))


@app.post("/api/library/{name}/watch/{difficulty}")
def start_watch(name: str, difficulty: str):
    in_library(name)
    if not re.fullmatch("Easy|Normal|Hard|Expert|ExpertPlus", difficulty):
        raise HTTPException(400, "No such difficulty.")
    now = watch_view(name, difficulty)
    if now["state"] in ("ready", "playing"):
        return now
    if queue.busy() or train_running():
        raise HTTPException(409, "Wait for the map or training that is running to finish, then make the replay.")
    w = watching[name, difficulty] = dict(state="playing", part=0)
    threading.Thread(target=play_level, args=(name, difficulty, w), daemon=True).start()
    return watch_view(name, difficulty)


@app.delete("/api/library/{name}")
def remove_map(name: str):
    from . import analysis
    p = in_library(name)
    try:
        replays = analysis.summary(p)["replays"]
    except Exception:
        replays = []
    for r in replays:
        (paths.LIBRARY / r).unlink(missing_ok=True)
    p.unlink()
    side = p.with_suffix("")
    if side.is_dir():
        shutil.rmtree(side)
    return dict(ok=True)


# models

ABOUT = dict(map=("Map model", "Places every note, bomb, wall and arc"), rhythm=("Rhythm model", "Decides when notes come, hearing the whole song"),
             critic=("Critic", "Picks between drafts when Critic strength is above 0"))


CHECKS = {"better": "Writes better than the original on test songs", "same": "Not clearly better than the original on test songs",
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
        opts.append(dict(value="base", label="None" if kind == "critic" else "bsgen 1.5 as released"))
        now = hub.pick(kind)
        facts = {}
        for p in (paths.RUNS / kind / "result.json",) if now and "runs" in now.parts else (paths.WEIGHTS / f"{kind}.card.json",) if now else ():
            if p.exists():
                facts = json.loads(p.read_text())
        out.append(dict(kind=kind, name=name, does=does, options=opts, choice=hub.choice(kind), using=str(now.name) if now else "base", facts=facts))
    card = paths.WEIGHTS / "benchmark.json"
    return dict(models=out, benchmark=json.loads(card.read_text()) if card.exists() else None)


@app.post("/api/models")
async def choose_models(request: Request):
    want = await request.json()
    if queue.busy():
        raise HTTPException(409, "Wait for the map being made to finish, then switch.")
    ok = {k: str(v) for k, v in want.items() if k in ABOUT and v in ("auto", "base", "trained", "shipped")}
    p = paths.HOME / "models.json"
    now = json.loads(p.read_text()) if p.exists() else {}
    p.write_text(json.dumps(dict(now, **ok)))
    queue.forget_models()
    return models()


# training

STEPS = [
    dict(id="data", name="Get human maps", module="bsgen2.data.prepare", note="Downloads well-rated maps from BeatSaver and reads them. The songs' zips are deleted once read. No account or token is needed.",
         options=[dict(key="maps", label="Maps", default=1500, min=20, max=8000)], filters=catalog.FILTERS),
    dict(id="rhythm", name="Train the rhythm model", module="bsgen2.train.rhythm", note="Continues from the rhythm model in use, then checks whether the result writes better.",
         options=[dict(key="minutes", label="Minutes", default=60, min=5, max=1440), dict(key="batch", label="Batch", default=8, min=1, max=32)]),
    dict(id="map", name="Train the map model", module="bsgen2.train.map", note="The biggest model and the one most helped by a graphics card. An evening or a night suits it. It is checked against the original at the end.",
         options=[dict(key="minutes", label="Minutes", default=240, min=5, max=2880), dict(key="batch", label="Batch", default=8, min=1, max=32)]),
    dict(id="check", name="Check the trained models", module="bsgen2.check", note="Training does this by itself when it runs to the end. Do it here if you stopped it early. The app only uses a model that writes better than the original on songs it hasn't seen.",
         options=[dict(key="songs", label="Songs", default=60, min=12, max=300)]),
    dict(id="fakes", name="Write drafts for the critic", module="bsgen2.data.fakes", note="The map model maps parts of human-mapped songs. Do this again after training the map model.",
         options=[dict(key="songs", label="Songs", default=400, min=20, max=4000)]),
    dict(id="critic", name="Train the critic", module="bsgen2.train.critic", note="Learns to tell those drafts from the human maps. Only matters if you turn Critic strength up.",
         options=[dict(key="epochs", label="Rounds", default=30, min=2, max=200)]),
]


def train_running():
    p = train.get("proc")
    return p is not None and p.poll() is None


@app.get("/api/train")
def train_state():
    from .data.prepare import index
    rows = index()
    levels = [d for r in rows for d in r["diffs"]]
    hist = [0] * 16
    for d in levels:
        hist[min(int(d["stars"]), 15)] += 1
    logs = {}
    for k in ("rhythm", "map", "critic"):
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
    return dict(steps=STEPS, maps=len(rows), held=sum(r["split"] == "test" for r in rows), levels=len(levels), hours=round(sum(r["seconds"] for r in rows) / 3600, 1),
                notes=sum(d["notes"] for d in levels), stars=hist, logs=logs, running=train.get("step") if train_running() else None, last=train.get("step"),
                code=None if train.get("proc") is None else train["proc"].poll(), tail=tail, began=train.get("began"))


@app.post("/api/train-count")
async def train_count(request: Request):
    """How many maps the filters leave, once the list of all maps is here."""
    f = catalog.check(await request.json())
    if not (paths.DATA / "maps.parquet").exists():
        return dict(maps=None)
    from starlette.concurrency import run_in_threadpool
    return dict(maps=await run_in_threadpool(catalog.count, paths.DATA, f))


@app.post("/api/train-clear")
def train_clear():
    """Forgets the downloaded maps, so a set with other filters can start from nothing. Trained models stay."""
    if train_running():
        raise HTTPException(409, "Stop the training first.")
    for d in ("songs", "fakes"):
        shutil.rmtree(paths.DATA / d, ignore_errors=True)
    for f in ("index.jsonl", "skipped.jsonl"):
        (paths.DATA / f).unlink(missing_ok=True)
    return dict(ok=True)


@app.post("/api/train/{step}")
async def train_start(step: str, request: Request):
    s = next((x for x in STEPS if x["id"] == step), None)
    if s is None:
        raise HTTPException(404)
    if train_running():
        raise HTTPException(409, "Something is already training. Stop it first.")
    if queue.busy():
        raise HTTPException(409, "A map is being made. Wait for it to finish first.")
    given = await request.json()
    cmd = [sys.executable, "-u", "-m", s["module"]]
    for o in s["options"]:
        v = min(max(int(given.get(o["key"], o["default"])), o["min"]), o["max"])
        cmd += [f"--{o['key']}", str(v)]
    if s.get("filters"):
        cmd += ["--filters", json.dumps(catalog.check(given.get("filters") or {}))]
    if step in ("rhythm", "map") and given.get("resume"):
        cmd.append("--resume")
    queue.forget_models()
    import gc
    import torch
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    log = paths.RUNS / f"{step}.out"
    with open(log, "w", encoding="utf-8") as f:
        proc = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=paths.ROOT, env=dict(os.environ, PYTHONUTF8="1"))
    train.update(proc=proc, step=step, log=str(log), began=time.time())
    return dict(ok=True, command=" ".join(["python", *cmd[2:]]))


@app.post("/api/train-stop")
def train_stop():
    if train_running():
        train["proc"].terminate()
        try:
            train["proc"].wait(10)
        except subprocess.TimeoutExpired:
            train["proc"].kill()
    return dict(ok=True)


@app.get("/api/system")
def system():
    out = device_info()
    size = lambda p: sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0
    out.update(home=str(paths.HOME), library=size(paths.LIBRARY), uploads=size(paths.UPLOADS), dataset=size(paths.DATA), runs=size(paths.RUNS),
               python=sys.version.split()[0], platform=sys.platform)
    return out


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")


def main():
    import argparse
    import webbrowser

    import uvicorn
    ap = argparse.ArgumentParser(prog="python -m bsgen2", description="BSGen 2: Beat Saber maps from any song, made on this computer.")
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 opens the app to everyone on your network")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    paths.ensure()
    ensure_ffmpeg()
    if a.host not in ("127.0.0.1", "localhost"):
        hosts.clear()
    relay.start(relay.make(REPLAYER, hosts, in_library, readable), a.host, a.port)
    if not a.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{a.port}")).start()
    print(f"BSGen 2 is at http://127.0.0.1:{a.port}  (Ctrl+C stops it)")
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")

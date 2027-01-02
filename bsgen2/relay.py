"""The map preview and the map editor: BeatLeader's replayer (https://replayer.beatleader.com), run from this computer.

web_replayer/ is that site, built from https://github.com/BeatLeader/BeatLeader-Replayer (GPL-3.0-or-later). Running it here means it
can read your maps without asking the browser, and a map that isn't on BeatSaver opens like any other. It has its own port, which keeps
its code away from the app's controls. The game's stages are not part of it: like the site, it loads each one from BeatLeader the first
time it is needed, and they are kept in workspace/stages. That is all it is allowed to load from anywhere else.

web_chroviewer/ is the other viewer one can pick, ChroViewer (https://chroviewer.com, GPL-2.0-only), under /chro/ of the same port. It gets its
stages the same way, from its own repository.
"""
import base64
import hashlib
import json
import mimetypes
import os
import re
import socket
import threading
import time
import urllib.request
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from bsgen import bsor

from . import paths

for kind, ends in (("text/javascript", ".js"), ("application/wasm", ".wasm"), ("text/css", ".css")):
    mimetypes.add_type(kind, ends)  # Windows takes these from its registry, where other programs change them

HERE = Path(__file__).with_name("web_replayer")
CHRO = Path(__file__).with_name("web_chroviewer")
STAGES = "https://cdn.envs.beatleader.com/"
NAME = re.compile(r"[\w-]+\.[0-9a-f]{12}\.(bsenv|bsobj|bssfx)\.gz")
LOCAL = ("default-src 'self' blob: data:; script-src 'self' 'unsafe-inline' 'unsafe-eval' blob:; style-src 'self' 'unsafe-inline'; "
         "worker-src 'self' blob:; connect-src 'self' blob: data:; frame-ancestors 'self' http://{0}:*")
# The replayer asks BeatLeader who set a replay. In the app the bot is player 0 (on the website "bsgen"), and nothing is asked anywhere else, so its name and picture are given here.
BOT = dict(id="", name="BSGen bot", country="", avatar="data:image/svg+xml;base64," + base64.b64encode(Path(__file__).with_name("web").joinpath("icon.svg").read_bytes()).decode())
WHO = ("<style>#playerChip .cardLinks{display:none!important}#playerChip a{pointer-events:none}</style><script>{const ask=window.fetch,bot=" + json.dumps(BOT) + ";window.fetch=(a,...b)=>/\\/player\\/(0|bsgen)$/.test(typeof a==='string'?a:a?.url||'')"
       "?Promise.resolve(new Response(JSON.stringify(bot),{headers:{'Content-Type':'application/json'}})):ask.call(window,a,...b)}</script>")
# Both viewers start with the settings in viewer_settings.json, or the ones the person brought in, put where they keep their own before they look, so nothing is asked or announced.
# What is changed in the viewer afterwards stays. They show what they were asked for and nothing else: no start page and no way to it.
LOOK = json.loads(Path(__file__).with_name("viewer_settings.json").read_text(encoding="utf-8"))
ONLY = ("<title>BSGen 2</title><style>body{margin:0;height:100vh;display:grid;place-items:center;background:#08090c;color:#9aa0ad;font:16px sans-serif}</style>"
        "<p>Open a map or a replay from BSGen 2 to see it here.")


def look(key, values, at=""):
    """A script that gives a viewer its settings once, and again only when other ones are picked (`at` is when)."""
    text = json.dumps(values).replace("<", "\\u003c")
    return (f"<script>try{{const k='{key}',m='bsgen.'+k,v='{hashlib.sha256((text + str(at)).encode()).hexdigest()[:12]}';"
            f"if(localStorage.getItem(m)!==v){{localStorage.setItem(k,JSON.stringify({text}));localStorage.setItem(m,v)}}}}catch{{}}</script>")


def own_look():
    """{name, at, settings} of the settings file the person brought in, or None."""
    try:
        got = json.loads((paths.HOME / "viewer_settings.json").read_text(encoding="utf-8"))
        return got if isinstance(got["settings"], dict) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def bring_look(name, body):
    """Takes a settings file saved by BeatLeader's viewer. ValueError says what is wrong with it."""
    try:
        got = json.loads(body.decode("utf-8-sig"))
    except ValueError:  # also what isn't text
        got = None
    if not isinstance(got, dict) or len(set(got) & set(LOOK)) < 10:
        raise ValueError("That isn’t a settings file from BeatLeader’s viewer. Save one there, in its settings, with “Export”.")
    got = {k: v for k, v in got.items() if not k.startswith("customLevelsFolder")}  # a folder on some computer
    p = paths.HOME / "viewer_settings.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(name=re.sub(r"[\x00-\x1f]", "", name or "")[:80], at=time.time(), settings=got)), encoding="utf-8")
    os.replace(tmp, p)


def drop_look():
    (paths.HOME / "viewer_settings.json").unlink(missing_ok=True)


def for_chro(s):
    """What of BeatLeader's settings ChroViewer has as well: how loud it is, and the colors."""
    def part(k):
        try:
            return min(max(float(s.get(k, LOOK[k])), 0.0), 1.0)
        except (TypeError, ValueError):
            return LOOK[k]

    def color(k):
        return s[k] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(s.get(k))) else LOOK[k]
    return dict(masterVolume=part("volume"), songVolume=part("musicMix"), hitsoundVolume=part("hitSoundMix"), screenDisplacementEffects=s.get("screenDisplacementEffects") is True,
                customColors=s.get("colorOverride") is True, leftColor=color("saberAColor"), rightColor=color("saberBColor"), obstacleColor=color("wallColor"))


def head(own=None):
    return WHO + look("settings", *((own["settings"], own["at"]) if own else (LOOK,))) + "<style>#homeButton,#startPage{display:none!important}</style>"


NOTHING = "<script>if(!/[?&](map|mapLink|bsor)=/.test(location.search)){document.write(" + json.dumps(ONLY) + ");window.stop()}</script>"
# The editor is the same site's. Saving there downloads a zip; inside the app the zip is handed to the page around it instead, which puts it back in the library.
# Its song analysis needs 200 MB of other models that are not part of this copy, so that button is hidden.
EDIT = """<style>#editorRoot :is(.ed-row:has(>[title^="Drums, bass"]),h2:has(+.ed-row>[title^="Drums, bass"])),.inFrame #editorRoot .topbar :is(.autosave,a[href="./"],button[title^="Close this map"],button[title^="Download the map"]){display:none}</style><script>if(parent!==window){
const app=location.ancestorOrigins?.[0]||'*',click=HTMLElement.prototype.click;let was='';
HTMLAnchorElement.prototype.click=function(){if(/\\.zip$/i.test(this.download)&&this.href.startsWith('blob:'))fetch(this.href).then(r=>r.arrayBuffer()).then(zip=>parent.postMessage({type:'bsgen:map',zip},app,[zip]));else click.call(this)};
addEventListener('message',e=>{if(e.source===parent&&e.data?.type==='bsgen:save')window.bsrEditor?.download()});
setInterval(()=>{const s=window.bsrEditor,now={type:'bsgen:editor',open:!!s?.editor,unsaved:!!s?.unsaved,status:String(s?.status||'')},k=JSON.stringify(now);if(k!==was){was=k;parent.postMessage(now,app)}},300)}</script>"""
state = dict(port=None, cut_off=False)  # cut_off: BeatLeader could not be reached the last time it was asked
loading = {}


def stage(name):
    """One of the game's stages, sounds or note shapes; the names hold a hash, so a file never changes."""
    p = paths.HOME / "stages" / name
    with loading.setdefault(name, threading.Lock()):
        if not p.exists():
            q = urllib.request.Request(STAGES + name, headers={"User-Agent": "BeatSaber-Rust-Replays web proxy"})
            with urllib.request.urlopen(q, timeout=60) as r:
                body = r.read()
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(uuid.uuid4().hex)
            tmp.write_bytes(body)
            os.replace(tmp, p)
    return p


def chro_stage(name):
    """A file of ChroViewer's stages, from the commit its copy here was built from. Git's own hash of it says whether it arrived whole."""
    known = json.loads((CHRO / "stages.json").read_text(encoding="utf-8"))
    sha = known["files"][name]
    p = paths.HOME / "stages" / "chro" / (sha + Path(name).suffix)
    with loading.setdefault("chro/" + name, threading.Lock()):
        if not p.exists():
            q = urllib.request.Request(f"https://raw.githubusercontent.com/Umbranoxio/chroviewer/{known['commit']}/public/environments/{name}", headers={"User-Agent": "BSGen 2"})
            with urllib.request.urlopen(q, timeout=60) as r:
                body = r.read()
            if hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest() != sha:
                raise OSError("The stage arrived damaged.")
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(uuid.uuid4().hex)
            tmp.write_bytes(body)
            os.replace(tmp, p)
    return p


def make(hosts, find, readable, framed=True):
    """`framed`: only the app may show it. Not on Colab, where the app is itself inside Google's pages."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def only_here(request: Request, call_next):
        host = re.sub(r":\d+$", "", request.headers.get("host", ""))
        if hosts and host not in hosts or not re.fullmatch(r"[\w.:\[\]-]+", host):
            return JSONResponse({"detail": "Unknown host."}, 403)
        r = await call_next(request)
        r.headers["Content-Security-Policy"] = LOCAL.format(host) if framed else LOCAL.split("; frame-ancestors")[0]
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers.setdefault("Cache-Control", "no-cache")
        return r

    @app.get("/bsgen/{shelf}/{name}/map.zip")
    def map_zip(shelf: str, name: str):
        p = find(name, ".zip", shelf)
        fixed = readable(p)
        return Response(fixed, media_type="application/zip") if fixed else FileResponse(p, media_type="application/zip")

    @app.get("/bsgen/{shelf}/{name}/replay/{file}")
    def replay(shelf: str, name: str, file: str):
        if not file.endswith(".bsor"):
            raise HTTPException(404)
        # in this app the bot is itself, whichever profile its replays name for viewers elsewhere
        return Response(bsor.signed(find(file[:-5], ".bsor", shelf).read_bytes(), 0), media_type="application/octet-stream")

    @app.get("/data/{name}")
    def data(name: str):
        if not NAME.fullmatch(name):
            raise HTTPException(404)
        try:
            p = stage(name)
        except OSError:
            state["cut_off"] = True
            raise HTTPException(502, "BeatLeader can't be reached.") from None
        state["cut_off"] = False
        return FileResponse(p, media_type="application/octet-stream", headers={"Cache-Control": "max-age=31536000, immutable"})

    @app.get("/editor")
    def editor():
        return HTMLResponse((HERE / "editor.html").read_text(encoding="utf-8").replace("<head>", "<head>" + head(own_look()) + EDIT, 1))

    @app.get("/")
    @app.get("/index.html")
    def front():
        return HTMLResponse((HERE / "index.html").read_text(encoding="utf-8").replace("<head>", "<head>" + head(own_look()) + NOTHING, 1))

    @app.get("/chro/environments/{name:path}")
    def chro_environment(name: str):
        try:
            p = chro_stage(name)
        except KeyError:
            raise HTTPException(404) from None
        except OSError:
            raise HTTPException(502, "GitHub can't be reached.") from None
        return FileResponse(p, headers={"Cache-Control": "max-age=31536000, immutable"})

    @app.get("/chro/bsgen.svg")
    def chro_bot():
        return FileResponse(Path(__file__).with_name("web") / "icon.svg")

    @app.get("/chro/")
    @app.get("/chro/index.html")
    def chro(request: Request):
        if not {"map", "replayUrl"} & set(request.query_params):
            return HTMLResponse(ONLY)
        own = own_look()
        return HTMLResponse((CHRO / "index.html").read_text(encoding="utf-8").replace("<head>", "<head>" + look("chroviewer.settings.v11", for_chro(own["settings"] if own else LOOK), own["at"] if own else ""), 1))

    if CHRO.exists():
        app.mount("/chro", StaticFiles(directory=CHRO), name="chroviewer")
    if HERE.exists():
        app.mount("/", StaticFiles(directory=HERE, html=True), name="replayer")
    return app


def only_editor(name):
    """Whether a file or folder of the replayer is there for the map editor alone."""
    return name.startswith("editor") or "_editor_" in name or "_oggenc_" in name


def start(app, host, near):
    """Runs next to the app, on the first free port after it."""
    import uvicorn
    for port in range(near + 1, near + 30):
        with socket.socket() as s:
            try:
                s.bind((host, port))
            except OSError:
                continue
        break
    else:
        return None
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True, name="replayer").start()
    state["port"] = port
    return port

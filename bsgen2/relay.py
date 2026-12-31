"""The map preview: BeatLeader's replayer (https://replayer.beatleader.com), run from this computer.

web_replayer/ is that site, built from https://github.com/BeatLeader/BeatLeader-Replayer (GPL-3.0-or-later). Running it here means it
can read your maps without asking the browser, and a map that isn't on BeatSaver opens like any other. It has its own port, which keeps
its code away from the app's controls. The game's stages are not part of it: like the site, it loads each one from BeatLeader the first
time it is needed, and they are kept in workspace/stages. That is all it is allowed to load from anywhere else.
"""
import base64
import json
import mimetypes
import os
import re
import socket
import threading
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
STAGES = "https://cdn.envs.beatleader.com/"
NAME = re.compile(r"[\w-]+\.[0-9a-f]{12}\.(bsenv|bsobj|bssfx)\.gz")
LOCAL = ("default-src 'self' blob: data:; script-src 'self' 'unsafe-inline' 'unsafe-eval' blob:; style-src 'self' 'unsafe-inline'; "
         "worker-src 'self' blob:; connect-src 'self' blob: data:; frame-ancestors 'self' http://{0}:*")
# The replayer asks BeatLeader who set a replay. In the app the bot is player 0 (on the website "bsgen"), and nothing is asked anywhere else, so its name and picture are given here.
BOT = dict(id="", name="BSGen bot", country="", avatar="data:image/svg+xml;base64," + base64.b64encode(Path(__file__).with_name("web").joinpath("icon.svg").read_bytes()).decode())
WHO = ("<style>#playerChip .cardLinks{display:none!important}#playerChip a{pointer-events:none}</style><script>{const ask=window.fetch,bot=" + json.dumps(BOT) + ";window.fetch=(a,...b)=>/\\/player\\/(0|bsgen)$/.test(typeof a==='string'?a:a?.url||'')"
       "?Promise.resolve(new Response(JSON.stringify(bot),{headers:{'Content-Type':'application/json'}})):ask.call(window,a,...b)}</script>")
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
        return HTMLResponse("<body style='font:16px system-ui;background:#0b0c10;color:#eee;display:grid;place-content:center;height:100vh;margin:0;text-align:center'>"
                            "<p>The map editor isn't part of this copy. It is on <a style='color:#fff' target='_blank' rel='noopener' "
                            "href='https://replayer.beatleader.com/editor'>replayer.beatleader.com</a>, where you can drop the map's zip.</p>"
                            "<a style='color:#fff' href='javascript:history.back()'>Back to the preview</a>")

    @app.get("/")
    def front():
        return HTMLResponse((HERE / "index.html").read_text(encoding="utf-8").replace("<head>", "<head>" + WHO, 1))

    if HERE.exists():
        app.mount("/", StaticFiles(directory=HERE, html=True), name="replayer")
    return app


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

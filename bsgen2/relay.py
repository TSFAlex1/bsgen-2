"""BeatLeader's replayer, opened through this app.

A website may only read files from your computer if the browser allows it, and many browsers refuse. So a second small
server passes the replayer's own pages on and adds the map and the replay next to them. To the browser it is all one
site. It has its own port, which keeps the replayer's code away from the app's controls.
"""
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response

PASS = ("content-type", "cache-control", "etag", "last-modified")
state = dict(port=None, at=0.0, ok=False)


def fetch(site, path, agent, timeout=30):
    """(status, body, headers) of one of the replayer's files. Nothing about the user goes along but the browser's name."""
    q = urllib.request.Request(site + path, headers={"User-Agent": agent, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(q, timeout=timeout) as r:
            return r.status, r.read(), {k: v for k, v in r.headers.items() if k.lower() in PASS}
    except urllib.error.HTTPError as e:
        return e.code, b"", {}


def make(site, hosts, find, readable):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def only_here(request: Request, call_next):
        host = re.sub(r":\d+$", "", request.headers.get("host", ""))
        if hosts and host not in hosts:
            return JSONResponse({"detail": "Unknown host."}, 403)
        return await call_next(request)

    @app.get("/bsgen/{name}/zip")
    def map_zip(name: str):
        p = find(name, ".zip")
        fixed = readable(p)
        return Response(fixed, media_type="application/zip") if fixed else FileResponse(p, media_type="application/zip")

    @app.get("/bsgen/{name}/replay/{file}")
    def replay(name: str, file: str):
        if not file.endswith(".bsor"):
            raise HTTPException(404)
        return FileResponse(find(file[:-5], ".bsor"), media_type="application/octet-stream")

    @app.get("/{path:path}")
    def page(path: str, request: Request):
        at = urllib.parse.quote("/" + path.lstrip("/"), safe="/%:@!$&'()*+,;=~")
        try:
            code, body, headers = fetch(site, at, request.headers.get("user-agent", "Mozilla/5.0"))
        except OSError:
            raise HTTPException(502, "BeatLeader's replayer can't be reached.") from None
        return Response(body, code, headers)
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


def ready(site, agent):
    """The port to open, or None if the replayer doesn't answer this app, in which case the browser goes there itself."""
    if state["port"] is None:
        return None
    if time.time() - state["at"] > (300 if state["ok"] else 20):
        try:
            code, body, _ = fetch(site, "/", agent, 8)
            state["ok"] = code == 200 and b"<a-scene" in body
        except OSError:
            state["ok"] = False
        state["at"] = time.time()
    return state["port"] if state["ok"] else None

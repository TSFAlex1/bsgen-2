"""The app from a phone, a tablet or the browser of a Quest in the same Wi-Fi: add a song, watch it being mapped, download the map.

It is off until it is turned on in the settings. It is a server of its own with only the few things below, so nothing else of the app can be reached through
it: no settings, no folders, no training, no deleting. A device has to be let in once with the code shown on the computer.
"""
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import socket
import threading
import time
from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from . import paths

WEB = Path(__file__).with_name("web")
OPEN = {"/": "phone.html", "/phone.js": "js/phone.js", "/phone.css": "phone.css", "/icon.svg": "icon.svg", "/font.woff2": "fonts/barlow-latin-400-normal.woff2", "/bold.woff2": "fonts/barlow-latin-600-normal.woff2"}
COOKIE = "bsgen2"
DAYS = 90  # how long a device stays let in without being used
TRIES = 8  # wrong codes before there is a new one
PAUSE = 60  # seconds without guesses after that
HARD = dict(relaxed=("Relaxed", ["Easy", "Normal"]), medium=("Medium", ["Normal", "Hard"]), hard=("Hard", ["Hard", "Expert"]), veryhard=("Very hard", ["Expert", "ExpertPlus"]),
            all=("All five", ["Easy", "Normal", "Hard", "Expert", "ExpertPlus"]))
state = dict(code=None, wrong=0, shut=0.0, server=None, port=None, error=None)
lock = threading.Lock()


# who is let in

def _file():
    return paths.HOME / "devices.json"


def devices():
    try:
        now = time.time()
        return {k: v for k, v in json.loads(_file().read_text(encoding="utf-8")).items() if now - v["seen"] < DAYS * 86400}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _keep(have):
    tmp = _file().with_suffix(".part")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(have, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_file())


def forget(which=None):
    with lock:
        _keep({} if which is None else {k: v for k, v in devices().items() if k[:12] != which})


def mark(token):
    return hashlib.sha256(token.encode()).hexdigest()


def known(token):
    if not token:
        return False
    k = mark(token)
    with lock:
        have = devices()
        if k not in have:
            return False
        if time.time() - have[k]["seen"] > 3600:
            have[k]["seen"] = time.time()
            _keep(have)
    return True


def code(new=False):
    with lock:
        if new or not state["code"]:
            state.update(code=f"{secrets.randbelow(10 ** 6):06d}", wrong=0)
        return state["code"]


def kind(agent):
    for word, name in (("Quest", "Quest"), ("OculusBrowser", "Quest"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android device"), ("Windows", "Windows computer"), ("Macintosh", "Mac"), ("Linux", "Linux computer")):
        if word in (agent or ""):
            return name
    return "Device"


def let_in(given, agent):
    """A token for a device that knows the code."""
    with lock:
        if time.time() < state["shut"]:
            raise HTTPException(429, "Too many wrong codes. Wait a minute, then use the new code on the computer.")
        right = state["code"] and hmac.compare_digest(re.sub(r"\D", "", str(given))[:12], state["code"])
        if not right:
            state["wrong"] += 1
            if state["wrong"] >= TRIES:
                state.update(code=None, wrong=0, shut=time.time() + PAUSE)
            raise HTTPException(403, "That isn't the code shown on the computer.")
        token, have = secrets.token_urlsafe(32), devices()
        have[mark(token)] = dict(name=kind(agent), since=time.time(), seen=time.time())
        _keep(dict(sorted(have.items(), key=lambda x: -x[1]["seen"])[:50]))
        state.update(code=None, wrong=0)  # each code lets one device in
    return token


# the server

def literal(host):
    """Whether an address in a request is a plain number or this computer's own name. Anything else could be a website pointing here."""
    host = re.sub(r":\d+$", "", host or "").strip("[]").lower()
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        name = socket.gethostname().lower()
        return host in ("localhost", name, name + ".local", name + ".lan", name + ".home", name + ".fritz.box")


def near(address):
    try:
        ip = ipaddress.ip_address(address)
        ip = getattr(ip, "ipv4_mapped", None) or ip
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        return address == "testclient"


def make():
    from . import server as main
    app = FastAPI(title="BSGen 2 for phones", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_exception_handler(ValueError, main.bad_value)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path, no = request.scope["path"], lambda m, c: JSONResponse({"detail": m}, c)
        if not literal(request.headers.get("host")) or not near(request.client.host if request.client else ""):
            return no("Open this with the address shown on the computer, in the same network.", 403)
        if request.method not in ("GET", "HEAD"):
            origin = request.headers.get("origin")
            if origin and re.sub(r"^https?://", "", origin) != request.headers.get("host"):
                return no("Requests from other sites aren't allowed.", 403)
        if path not in OPEN and path != "/api/pair" and not known(request.cookies.get(COOKIE)):
            return no("This device isn't let in yet.", 401)
        r = await call_next(request)
        r.headers.update({"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                          "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"})
        return r

    for at, file in OPEN.items():
        app.get(at)(lambda file=file: FileResponse(WEB / file))

    @app.post("/api/pair")
    def pair(request: Request, what: dict = Body(...)):
        token = let_in(what.get("code"), request.headers.get("user-agent"))
        r = JSONResponse(dict(ok=True))
        r.set_cookie(COOKIE, token, max_age=DAYS * 86400, httponly=True, samesite="strict")
        return r

    @app.get("/api/state")
    def now():
        from . import analysis, settings
        maps = []
        for p in sorted(paths.LIBRARY.glob("*.zip"), key=lambda p: -p.stat().st_mtime)[:60]:
            try:
                s = analysis.summary(p)
                maps.append(dict({k: s.get(k) for k in ("name", "title", "artist", "seconds", "made", "size")}, levels=[dict(label=lv["label"], est=lv.get("est")) for lv in s["levels"] if lv.get("mode", "Standard") == "Standard"]))
            except Exception:
                continue
        keep = ("id", "title", "state", "stage", "part", "left", "error", "result")
        return dict(jobs=[{k: j[k] for k in keep} for j in main.jobs()[:20] if j["what"].get("kind") != "rewrite"], maps=maps, training=main.train_running(),
                    hard=[dict(id=k, name=v[0]) for k, v in HARD.items()], presets=[dict(id=p["id"], label=p["label"], note=p["note"]) for p in settings.PRESETS])

    @app.post("/api/songs")
    async def song(file: UploadFile = File(...)):
        return brief(await main.add_song(file))

    brief = lambda s: {k: s.get(k) for k in ("id", "name", "title", "artist", "seconds", "bpm", "state", "error", "cover")}

    @app.get("/api/songs/{i}")
    def heard(i: str):
        return brief(main.get_song(i))

    @app.post("/api/make")
    async def begin(what: dict = Body(...)):
        from . import settings
        if what.get("hard") not in HARD:
            raise HTTPException(400, "Pick how hard it should be.")
        preset = next((p for p in settings.PRESETS if p["id"] == what.get("preset")), settings.PRESETS[0])
        ask = dict(song=what.get("song"), youtube=what.get("youtube"), levels=[dict(name=n, stars=None, njs=None, offset=None) for n in HARD[what["hard"]][1]], settings=dict(preset["set"]))
        got = await main.make(json.dumps(ask), None)
        return dict(id=got["id"])

    @app.post("/api/jobs/{i}/stop")
    def stop(i: str):
        main.stop_job(i)
        return dict(ok=True)

    @app.get("/api/maps/{name}/cover")
    def cover(name: str):
        return main.map_cover("library", name)

    @app.get("/api/maps/{name}/zip")
    def zipped(name: str):
        return main.map_zip("library", name)
    return app


def addresses():
    """This computer's addresses in the network, the likeliest first."""
    out = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # sends nothing, it only asks the system which way it would go
            out.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        out += [a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return [a for a in dict.fromkeys(out) if near(a) and not a.startswith(("127.", "169.254."))]


def start(near_port, host="0.0.0.0"):
    import uvicorn
    if state["server"]:
        return
    state["error"] = None
    for port in range(near_port + 40, near_port + 60):  # past the preview's
        with socket.socket() as s:
            try:
                s.bind((host, port))
            except OSError:
                continue
        break
    else:
        state["error"] = "No free port was found for it."
        return
    server = uvicorn.Server(uvicorn.Config(make(), host=host, port=port, log_level="warning", timeout_graceful_shutdown=2))
    threading.Thread(target=server.run, daemon=True, name="phone").start()
    state.update(server=server, port=port)


def stop():
    if state["server"]:
        state["server"].should_exit = True
    state.update(server=None, port=None, code=None)


def view():
    on = state["server"] is not None
    have = devices()
    return dict(on=on, error=state["error"], code=code() if on and time.time() >= state["shut"] else None, urls=[f"http://{a}:{state['port']}/" for a in addresses()] if on else [],
                devices=[dict(id=k[:12], **v) for k, v in sorted(have.items(), key=lambda x: -x[1]["seen"])])

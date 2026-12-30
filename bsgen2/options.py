"""Settings of the app itself: the ones the server acts on. What only changes how the page looks is kept by the browser."""
import json
import os
import re
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from . import paths, shelf

DEFAULTS = dict(game_folder="", game_copy=False, credit="", threads=0, sites=True, polite=False, port=7860, open_browser=True, uploads_days=0)
KEEP_DAYS = (0, 7, 30, 90)
IN_GAME = {".dat", ".json", ".egg", ".ogg", ".wav", ".jpg", ".jpeg", ".png"}
LEVELS = Path("Beat Saber_Data") / "CustomLevels"
lock = threading.Lock()


def _file():
    return paths.HOME / "options.json"


def get():
    try:
        have = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        have = {}
    return {k: have[k] if type(have.get(k)) is type(d) else d for k, d in DEFAULTS.items()}


def put(want):
    """Checks and keeps what is given. ValueError says what is wrong, and then nothing is changed."""
    new = {}
    for k, v in want.items():
        if k not in DEFAULTS:
            continue
        if v is None:
            v = DEFAULTS[k]
        if type(v) is not type(DEFAULTS[k]):
            raise ValueError("That value doesn't fit this setting.")
        if k == "game_folder" and v.strip():
            v = str(levels_folder(v))
        elif k == "credit":
            v = re.sub(r"[\x00-\x1f]", "", v).strip()[:60]
        elif k == "threads" and not 0 <= v <= (os.cpu_count() or 1):
            raise ValueError(f"This processor has {os.cpu_count()} threads.")
        elif k == "port" and not 1024 <= v <= 65000:
            raise ValueError("Use a port from 1024 to 65000.")
        elif k == "uploads_days" and v not in KEEP_DAYS:
            raise ValueError("That value doesn't fit this setting.")
        new[k] = v.strip() if isinstance(v, str) else v
    with lock:
        now = dict(get(), **new)
        if now["game_copy"] and not now["game_folder"]:
            raise ValueError("Choose the game's folder first.")
        paths.HOME.mkdir(parents=True, exist_ok=True)
        part = _file().with_suffix(".part")
        part.write_text(json.dumps(now, indent=1, ensure_ascii=False), encoding="utf-8")
        part.replace(_file())
    return now


# the game

def levels_folder(text):
    """The folder for custom maps, from that folder itself or from the game's own."""
    p = Path(text.strip().strip('"')).expanduser()
    if not p.is_absolute() or not p.is_dir():
        raise ValueError("There is no folder at that place.")
    for q in (p / LEVELS, p / "CustomLevels"):
        if q.is_dir():
            return q
    if p.name not in ("CustomLevels", "CustomWIPLevels"):
        raise ValueError("That isn't Beat Saber's folder. Choose the one named CustomLevels, or the folder the game is in.")
    return p


def find_game():
    """The places Beat Saber is installed at on this computer, as far as Steam and Meta say so."""
    home = Path.home()
    steams = [home / ".steam/steam", home / ".local/share/Steam", home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"]
    games = []
    if os.name == "nt":
        for v in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(v):
                steams.append(Path(os.environ[v]) / "Steam")
                games.append(Path(os.environ[v]) / "Oculus/Software/Software/hyperbolic-magnetism-beat-saber")
    for s in steams:
        try:
            more = re.findall(r'"path"\s+"([^"]+)"', (s / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="replace"))
        except OSError:
            more = []
        games += [Path(x.replace("\\\\", "\\")) / "steamapps/common/Beat Saber" for x in [str(s), *more]]
    out = []
    for g in games:
        try:
            if (g / LEVELS).is_dir() and (r := str((g / LEVELS).resolve())) not in out:
                out.append(r)
        except OSError:
            pass
    return out


def to_game(zip_path, folder=None):
    """Unpacks a map next to the game's others. Nothing that is there is ever written over. -> (folder, whether it is new)"""
    root = Path(folder or get()["game_folder"] or "-")
    if not root.is_dir():
        raise ValueError("Beat Saber's folder isn't there. Choose it under More, Settings.")
    with zipfile.ZipFile(zip_path) as z:
        if sum(i.file_size for i in z.infolist()) > shelf.BIGGEST:
            raise ValueError("That zip is too big to be a Beat Saber map.")
        infos = [i for i in z.infolist() if not i.is_dir() and Path(i.filename).name.lower() == "info.dat"]
        if not infos:
            raise ValueError("That zip doesn't hold a Beat Saber map.")
        inside = infos[0].filename[:-len("info.dat")]
        files = {i.filename[len(inside):]: z.read(i) for i in z.infolist() if i.filename.startswith(inside)
                 and re.fullmatch(r"[^/\\:]+", i.filename[len(inside):]) and Path(i.filename).suffix.lower() in IN_GAME}
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(zip_path).stem).strip(" .") or "map"
    k, out = 1, root / name
    while out.exists():
        try:
            if all((out / n).read_bytes() == b for n, b in files.items()):
                return out, False
        except OSError:
            pass
        k += 1
        out = root / f"{name} {k}"
    out.mkdir()
    for n, b in files.items():
        (out / n).write_bytes(b)
    return out, True


def finished(zip_path):
    """After a map is made. -> a line for its log, or None. A folder that went away mustn't make a good map look failed."""
    o = get()
    if not o["game_copy"]:
        return None
    try:
        return f"copied into the game: {to_game(zip_path)[0]}"
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        return f"couldn't copy it into the game: {e}"


# the computer

_threads = None


def use_threads():
    """For the thread it is called from, and what that starts."""
    global _threads
    import torch
    _threads = _threads or torch.get_num_threads()
    torch.set_num_threads(get()["threads"] or _threads)


def for_training():
    """(environment, options for Popen) for the programs that train."""
    o, env, how = get(), {}, {}
    if o["threads"]:
        env = dict(OMP_NUM_THREADS=str(o["threads"]), MKL_NUM_THREADS=str(o["threads"]))
    if o["polite"]:
        how = dict(creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS) if os.name == "nt" else {}
    return env, how


def step_back(proc):
    """The same outside Windows, where the priority is set once a program runs."""
    if get()["polite"] and os.name != "nt":
        try:
            os.setpriority(os.PRIO_PROCESS, proc.pid, 10)
        except OSError:
            pass


def size(p):
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


def clear_uploads(keep=(), days=0):
    """Deletes copies of songs that were added, but not the ones in `keep` or younger than `days`. -> bytes freed"""
    import shutil
    freed, before = 0, time.time() - days * 86400
    for d in paths.UPLOADS.iterdir() if paths.UPLOADS.exists() else ():
        if d.is_dir() and re.fullmatch(r"[0-9a-f]{12}", d.name) and d.name not in keep and (not days or d.stat().st_mtime < before):
            n = size(d)
            shutil.rmtree(d, ignore_errors=True)
            freed += n - size(d)
    return freed


FOLDERS = dict(home=lambda: paths.HOME, library=lambda: paths.LIBRARY, runs=lambda: paths.RUNS, dataset=lambda: paths.DATA, game=lambda: Path(get()["game_folder"] or "-"))


def show(what):
    """Opens one of the app's folders in the file manager."""
    p = FOLDERS[what]()
    if not p.is_dir():
        raise ValueError("That folder isn't there yet.")
    if os.name == "nt":
        os.startfile(p)
        return
    try:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise ValueError(f"No file manager was found. The folder is {p}") from None


# versions

def _git(*args, wait=8):
    try:
        r = subprocess.run(["git", *args], cwd=paths.ROOT, capture_output=True, text=True, timeout=wait, env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never"))
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def build():
    """Which state of the code this is. Empty when the app wasn't got with git."""
    got = (_git("log", "-1", "--format=%h|%cs|%s") or "").split("|", 2) if (paths.ROOT / ".git").exists() else []
    return dict(commit=got[0], date=got[1], change=got[2], branch=_git("rev-parse", "--abbrev-ref", "HEAD")) if len(got) == 3 else {}


def update():
    """Asks where the code came from whether there is something newer. Nothing is downloaded."""
    b = build()
    if not b:
        return dict(state="unknown", say="This copy wasn't made with git, so it can't be compared. Get the newest one from where you got this.")
    there = _git("ls-remote", "origin", f"refs/heads/{b['branch']}", wait=20)
    if there is None:
        return dict(state="unknown", say="GitHub couldn't be asked. Check the internet connection.")
    if not there:
        return dict(state="unknown", say="This branch isn't on GitHub.")
    there = there.split()[0]
    if there == _git("rev-parse", "HEAD") or _git("merge-base", "--is-ancestor", there, "HEAD") is not None:
        return dict(state="newest", say="You have the newest version.")
    return dict(state="newer", say="There is a newer version. Close the app, run git pull in its folder and start it again.")

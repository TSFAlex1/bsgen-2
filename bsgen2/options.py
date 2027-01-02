"""Settings of the app itself: the ones the server acts on. What only changes how the page looks is kept by the browser."""
import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from bsgen.bsor import OWNER

from . import getapp, paths, shelf

DEFAULTS = dict(game_folder="", game_copy=False, credit="", bl_id=OWNER, threads=0, sites=True, polite=False, port=7860, open_browser=True, uploads_days=0, phone=False, level_id="", chip="auto")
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
        elif k == "bl_id":
            m = re.fullmatch(r"(?:https?://)?(?:www\.)?(?:beatleader\.(?:com|xyz)/u/)?([1-9]\d{0,19})/?", v.strip())
            if v.strip() and not m:
                raise ValueError("Use the number in your BeatLeader profile's address, beatleader.com/u/…")
            v = m[1] if m else OWNER
        elif k == "level_id" and v.strip():
            from .level import player_id
            v = player_id(v)
        elif k == "threads" and not 0 <= v <= (os.cpu_count() or 1):
            raise ValueError(f"This processor has {os.cpu_count()} threads.")
        elif k == "port" and not 1024 <= v <= 65000:
            raise ValueError("Use a port from 1024 to 65000.")
        elif k == "chip" and v not in ("auto", "always", "never"):
            raise ValueError("That value doesn't fit this setting.")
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
    if os.environ.get("BSGEN2_QUEST"):  # in the headset, where the mod SongCore reads them
        with contextlib.suppress(OSError):
            if (there := Path("/sdcard/ModData/com.beatgames.beatsaber/Mods/SongCore/CustomLevels")).is_dir():
                out.append(str(there))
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


def playlist_to_game(what, zips):
    """Puts the maps and a playlist of them into the game. -> its file"""
    root = Path(get()["game_folder"] or "-")
    if not root.is_dir():
        raise ValueError("Beat Saber's folder isn't there. Choose it under More, Settings.")
    for z in zips:
        to_game(z)
    lists = root.parent.parent / "Playlists"  # next to Beat Saber_Data
    if root.parent.name != "Beat Saber_Data":
        raise ValueError("The maps are in the game now, but there is no place for the playlist next to that folder. Download the playlist instead.")
    lists.mkdir(exist_ok=True)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", what["playlistTitle"]).strip(" .")[:80] or "playlist"
    k, out = 1, lists / f"{name}.bplist"
    text = json.dumps(what, ensure_ascii=False)
    while out.exists() and out.read_text(encoding="utf-8", errors="replace") != text:
        k += 1
        out = lists / f"{name} {k}.bplist"
    out.write_text(text, encoding="utf-8")
    return out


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
    """Which state of the code this is. Empty when the app was got neither with git nor with the installer."""
    if not (paths.ROOT / ".git").exists():
        got = getapp.note(paths.ROOT)
        return dict(commit=got["commit"][:7], date=time.strftime("%Y-%m-%d", time.localtime(got.get("at", 0))), change="", branch="") if got.get("commit") else {}
    got = (_git("log", "-1", "--format=%h|%cs|%s") or "").split("|", 2) if (paths.ROOT / ".git").exists() else []
    return dict(commit=got[0], date=got[1], change=got[2], branch=_git("rev-parse", "--abbrev-ref", "HEAD")) if len(got) == 3 else {}


def _said(r):
    return " ".join((r.stderr or r.stdout or "").split())[-400:]


def _git_says(*args, wait=300):
    """For what may go wrong: raises with git's own words."""
    try:
        r = subprocess.run(["git", *args], cwd=paths.ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=wait,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", LC_ALL="C"))
    except OSError:
        raise ValueError("git wasn't found on this computer.") from None
    except subprocess.TimeoutExpired:
        raise ValueError("GitHub took too long to answer. Try again.") from None
    if r.returncode:
        raise ValueError(_said(r) or "git stopped without saying why.")
    return r.stdout.strip()


def news(there):
    """What changed since the version that is here, newest first."""
    return (_git("log", "--no-merges", "-50", "--format=%s", f"HEAD..{there}") or "").splitlines()


def install():
    """Gets the newest version and puts it in place. Only ever moves forward: nothing that was changed or added here is thrown away."""
    now = update()
    if now["state"] != "newer":
        raise ValueError(now["say"])
    if not (paths.ROOT / ".git").exists():
        try:
            getapp.update(paths.ROOT)
        except OSError as e:
            raise ValueError(f"The update couldn't be put in place, so everything is as it was: {e}") from None
        return dict(state="updated", say="Updated. Restart the app to use it.", news=now["news"], build=build())
    _git_says("fetch", "origin", f"refs/heads/{build()['branch']}")
    there = _git_says("rev-parse", "FETCH_HEAD")
    changes = news(there)
    if _git("merge-base", "--is-ancestor", "HEAD", there) is None:
        raise ValueError("This copy has changes of its own that were committed with git, so it can't update by itself. Nothing was changed.")
    try:
        _git_says("merge", "--ff-only", "--no-edit", there)
    except ValueError as e:
        files = re.search(r"overwritten by merge: (.+?) (?:Please|Aborting)", str(e))
        raise ValueError(f"Files that were changed here are in the way: {files[1]}. Nothing was updated." if files else f"The update couldn't be put in place. git says: {e}") from None
    return dict(state="updated", say="Updated. Restart the app to use it.", news=changes, build=build())


def update():
    """Asks where the code came from whether there is something newer. The app stays as it is."""
    b = build()
    if not b:
        return dict(state="unknown", say="This copy came neither from the installer nor from git, so it can't be compared. Get the newest one from where you got this.")
    if not (paths.ROOT / ".git").exists():
        here = getapp.note(paths.ROOT)["commit"]
        try:
            there = getapp.newest()
        except OSError:
            return dict(state="unknown", say="GitHub couldn't be asked. Check the internet connection.")
        if there == here:
            return dict(state="newest", say="You have the newest version.")
        try:
            changes = getapp.news(here, there)
        except (OSError, ValueError, KeyError):
            changes = []
        return dict(state="newer", say="There is a newer version.", news=changes)
    there = _git("ls-remote", "origin", f"refs/heads/{b['branch']}", wait=20)
    if there is None:
        return dict(state="unknown", say="GitHub couldn't be asked. Check the internet connection.")
    if not there:
        return dict(state="unknown", say="This branch isn't on GitHub.")
    there = there.split()[0]
    if there == _git("rev-parse", "HEAD") or _git("merge-base", "--is-ancestor", there, "HEAD") is not None:
        return dict(state="newest", say="You have the newest version.")
    got = _git("fetch", "origin", f"refs/heads/{b['branch']}", wait=120) is not None  # only so that it can say what is new
    return dict(state="newer", say="There is a newer version.", news=news(there) if got else [])


def start_again(args):
    """Starts launch.py once more, which also installs packages an update needs. On Windows that is a window of its own, minimised.
    Elsewhere it goes on in the same terminal, so there this never returns."""
    cmd, env = [sys.executable, str(paths.ROOT / "launch.py"), *args], dict(os.environ, BSGEN2_RESTARTED="1")
    if os.name == "nt":
        how = subprocess.STARTUPINFO()
        how.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        how.wShowWindow = 7  # minimised, without taking the keyboard away from what is in front
        return subprocess.Popen(cmd, cwd=paths.ROOT, env=env, startupinfo=how, creationflags=subprocess.CREATE_NEW_CONSOLE)
    os.chdir(paths.ROOT)
    sys.stdout.flush(), sys.stderr.flush()
    os.execve(sys.executable, cmd, env)


def plugged_in():
    """Whether the computer has power from the wall, or None where that can't be told or it has no battery."""
    if sys.platform == "win32":
        import ctypes
        seen = (ctypes.c_ubyte * 12)()  # SYSTEM_POWER_STATUS; the first byte is 0 on battery, 1 on power, 255 if unknown
        with contextlib.suppress(AttributeError, OSError):
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(seen)) and seen[0] in (0, 1):
                return seen[0] == 1
        return None
    with contextlib.suppress(OSError):
        seen = [p.read_text().strip() for p in Path("/sys/class/power_supply").glob("*/online")]
        return "1" in seen if seen else None
    return None

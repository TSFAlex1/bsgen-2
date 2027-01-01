"""Gets the app, or its newest version, from GitHub without git. The Windows installer runs this file by itself, so it only uses what comes with Python.

    python getapp.py FOLDER     puts the newest version in FOLDER, or updates and repairs what is there

installed.json next to launch.py keeps which version it is and what every file looked like, so an update knows which ones are its own. Maps, models and
settings (workspace/) and the packages (.venv/) are never touched.
"""
import hashlib
import io
import json
import os
import shutil
import ssl
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

REPO = os.environ.get("BSGEN2_REPO", "TSFAlex1/bsgen-2")
NOTE = "installed.json"
MINE = ("workspace", ".venv", ".git", "replaced")  # never written to
NEEDED = ("launch.py", "requirements.txt", "bsgen2/__main__.py")


def _open(url, wait=60, **headers):
    ask = urllib.request.Request(url, headers={"User-Agent": "bsgen2-setup", **headers})
    try:
        return urllib.request.urlopen(ask, timeout=wait)
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLError):
            raise
    from pip._vendor import certifi  # a fresh Windows doesn't always have the certificate yet
    return urllib.request.urlopen(ask, timeout=wait, context=ssl.create_default_context(cafile=certifi.where()))


def note(root):
    p = Path(root) / NOTE
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:
        return {}


def newest():
    """The newest version's commit."""
    with _open(f"https://api.github.com/repos/{REPO}/commits/HEAD", 20, Accept="application/vnd.github.sha") as r:
        return r.read().decode().strip()


def news(old, new):
    """What changed between two commits, newest first."""
    with _open(f"https://api.github.com/repos/{REPO}/compare/{old}...{new}", 20, Accept="application/vnd.github+json") as r:
        got = json.load(r)["commits"]
    return [c["commit"]["message"].splitlines()[0] for c in reversed(got) if len(c["parents"]) < 2][:50]


def download(commit="HEAD", say=lambda m: None):
    """(commit, {file: bytes}) of a version."""
    with _open(f"https://codeload.github.com/{REPO}/zip/{commit}") as r:
        data, told = bytearray(), 0
        while part := r.read(1 << 18):
            data += part
            if len(data) - told > 4_000_000:
                told = len(data)
                say(f"{told // 1_000_000} MB")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = {}
        for i in z.infolist():
            name = i.filename.partition("/")[2]  # everything is in one folder named after the version
            if not name or i.is_dir():
                continue
            if name.startswith("/") or "\\" in name or ":" in name or ".." in name.split("/") or name.split("/")[0] in MINE:
                raise ValueError(f"The download has a file where none should be: {name}")
            files[name] = z.read(i)
        commit = z.comment.decode("ascii", "ignore").strip() or commit  # GitHub writes it there
    if any(n not in files for n in NEEDED):
        raise ValueError("The download isn't the whole app.")
    return commit, files


def digest(data):
    return hashlib.sha256(data).hexdigest()


def changed_here(root):
    """The app's own files that were changed on this computer since they were installed."""
    root = Path(root)
    return [n for n, h in note(root).get("files", {}).items() if (root / n).exists() and digest((root / n).read_bytes()) != h]


def put(root, commit, files):
    """Puts a version in place. If that fails, the old one is put back."""
    root, had = Path(root), note(root)
    root.mkdir(parents=True, exist_ok=True)
    clean(root)
    away, moved, made = root / "replaced", [], []
    gone = [n for n in had.get("files", {}) if n not in files]
    try:
        for n in [*gone, *files]:
            p = root / n
            if p.exists():
                if n in files and p.read_bytes() == files[n]:
                    continue
                (away / n).parent.mkdir(parents=True, exist_ok=True)
                os.replace(p, away / n)  # a file in use can't be overwritten on Windows, but it can be moved
                moved.append(n)
            if n in files:
                p.parent.mkdir(parents=True, exist_ok=True)
                made.append(n)
                p.write_bytes(files[n])
        tmp = root / (NOTE + ".part")
        tmp.write_text(json.dumps(dict(repo=REPO, commit=commit, at=round(time.time()), files={n: digest(d) for n, d in files.items()})), encoding="utf-8")
        os.replace(tmp, root / NOTE)
    except BaseException:
        for n in made:
            (root / n).unlink(missing_ok=True)
        for n in moved:
            os.replace(away / n, root / n)
        raise
    clean(root)


def clean(root):
    """Takes the old files away. Those still in use go the next time."""
    shutil.rmtree(Path(root) / "replaced", ignore_errors=True)


def update(root, say=lambda m: None, repair=False):
    """Returns (old commit, new commit). `repair` also puts back files that were changed or are missing; changed ones are kept in a folder of their own."""
    old, root = note(root).get("commit", ""), Path(root)
    mine = changed_here(root)
    if mine and not repair:
        raise ValueError(f"Files that were changed here are in the way: {', '.join(mine[:5])}. Nothing was updated.")
    commit, files = download(say=say)
    if mine:
        kept = root / "workspace" / time.strftime("changed files %Y-%m-%d %H.%M.%S")
        for n in mine:
            (kept / n).parent.mkdir(parents=True, exist_ok=True)
            (kept / n).write_bytes((root / n).read_bytes())
        say(f"{len(mine)} changed files were kept in {kept}")
    if commit != old or repair:
        put(root, commit, files)
    return old, commit


if __name__ == "__main__":
    where = Path(sys.argv[1])
    print("Downloading BSGen 2 from GitHub", flush=True)
    for turn in range(3):
        try:
            _, now = update(where, lambda m: print(m, flush=True), repair=True)
            print(f"BSGen 2 is in place ({now[:7]})", flush=True)
            break
        except ValueError as e:
            sys.exit(str(e))
        except OSError as e:
            if turn == 2:
                sys.exit(f"The download didn't work: {e}\nCheck the internet connection and run the installer again.")
            time.sleep(3)

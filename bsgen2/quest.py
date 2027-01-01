"""BSGen 2 inside the Android app for Quest headsets (android/). Sets up what is missing, starts the app and says how far it is.

Lines that begin with @@ hold JSON for the loading screen: {step, text, part} while it works, {ready: address}, {error: text} or {busy: true/false}, which
keeps the headset awake. Everything else goes in the log. Only uses what comes with Python, since this runs before anything is installed.
"""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
PY = VENV / "bin/python"
STAMP = VENV / "ready.txt"  # launch.py looks at the same file
PORT = 7860
ROOM = 4_500_000_000  # bytes the first setup needs
WHEELS = 490_000_000  # about what the packages weigh
MODELS = 690_000_000
CPU = "https://download.pytorch.org/whl/cpu"


def tell(**what):
    print("@@" + json.dumps(what), flush=True)


class Sorry(Exception):
    pass


def install(want):
    """pip says how many bytes of each file it has; together they make one bar."""
    site = "lib/python*/site-packages"
    if not PY.exists() or not any(VENV.glob(f"{site}/pip-*.dist-info/RECORD")):  # written last, so it's all there
        tell(step="packages", text="Getting Python ready")
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)], check=True)
    for half in VENV.glob(f"{site}/*.dist-info"):
        if not (half / "RECORD").exists():  # the window was closed while this one was unpacked
            shutil.rmtree(half)
    cmd = [str(PY), "-u", "-m", "pip", "install", "--no-compile", "--no-cache-dir", "--disable-pip-version-check", "--progress-bar", "raw", "--only-binary", ":all:", "--prefer-binary"]
    done, at, last, tail = 0, 0, 0.0, []
    # PyPI's PyTorch for ARM brings several GB for server graphics cards, so it comes from PyTorch's own page
    for what in (["torch>=2.4", "--index-url", os.environ.get("BSGEN2_TORCH_INDEX", CPU)], ["-r", str(ROOT / "requirements.txt")]):
        with subprocess.Popen([*cmd, *what], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace") as p:
            for line in p.stdout:
                if m := re.match(r"\s*Progress (\d+) of (\d+)", line):
                    now, size = int(m[1]), int(m[2])
                    at = now
                    if now >= size:
                        done, at = done + size, 0
                    if time.time() - last > .3:
                        last = time.time()
                        tell(step="packages", text=f"Downloading, {(done + at) // 1_000_000} of about {WHEELS // 1_000_000} MB", part=min(.9, (done + at) / WHEELS * .9))
                    continue
                print(line, end="", flush=True)
                tail = (tail + [line.strip()])[-4:]
                if line.startswith("Installing"):
                    tell(step="packages", text="Unpacking, this takes a few minutes", part=.92)
        if p.returncode:
            why = next((x for x in reversed(tail) if "ERROR" in x), "")
            raise Sorry("Some packages couldn't be installed. Check the headset's Wi-Fi and try again. " + why[:200])
    STAMP.write_text(want)


def setup():
    want = (ROOT / "requirements.txt").read_text()
    if PY.exists() and STAMP.exists() and STAMP.read_text() == want:
        return
    if not STAMP.exists() and (free := shutil.disk_usage(ROOT).free) < ROOM:
        raise Sorry(f"BSGen 2 needs about {ROOM / 1e9:.1f} GB of free space on the headset the first time, and there is {free / 1e9:.1f} GB. Make some room and try again.")
    install(want)


GET = """import sys; from bsgen import hub
for f in (hub.timing_model, hub.song_stars_model, hub.rhythm_model, hub.map_model, hub.critic_model, hub.labeler_model, hub.light_model, hub.lightseq_model, hub.rating_model, hub.pattern_plan, hub.player_model): f()"""


def size(folder):
    try:
        return sum(p.lstat().st_size for p in folder.rglob("*") if p.is_file() and not p.is_symlink())
    except OSError:
        return 0


def models():
    """The bsgen models, while the loading screen is still there. If it fails, the app tries again when it needs them."""
    mark = ROOT / "workspace/models.ready"
    if mark.exists():
        return
    mark.parent.mkdir(exist_ok=True)
    cache, had = Path.home() / ".cache/huggingface", 0
    p = subprocess.Popen([str(PY), "-c", GET], cwd=ROOT, env=dict(os.environ, HF_HUB_DISABLE_PROGRESS_BARS="1"))
    while p.poll() is None:
        had = size(cache)
        tell(step="models", text=f"Downloading the models, {had // 1_000_000} of about {MODELS // 1_000_000} MB", part=min(.98, had / MODELS))
        time.sleep(1)
    if p.returncode == 0:
        mark.write_text("")


def chip():
    """Once: is the headset's graphics chip any faster than its processor? bsgen/gpu.py decides and remembers."""
    if os.path.exists("/dev/kgsl-3d0"):
        tell(step="start", text="Testing the headset's graphics chip", part=0)
        subprocess.run([str(PY), "-c", "from bsgen import gpu; gpu.found()"], cwd=ROOT, timeout=400)


def ask(path, wait=3):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/{path}", timeout=wait) as r:
        return json.load(r)


def watch(app):
    """Says when the page can be shown, and keeps the headset awake while a map is made."""
    began, ready, busy = time.time(), False, False
    while app.poll() is None:
        try:
            if not ready:
                tell(step="start", text="Starting", part=min(.95, (time.time() - began) / 40))
                ask("api/options")
                ready = True
                tell(ready=f"http://127.0.0.1:{PORT}/")
            now = any(j["state"] in ("queued", "running") for j in ask("api/jobs", 20))
            if now != busy:
                busy = now
                tell(busy=busy)
        except (OSError, ValueError):
            pass
        time.sleep(4 if ready else 1)


def main():
    try:
        setup()
        models()
        with contextlib.suppress(subprocess.TimeoutExpired):
            chip()
    except Sorry as e:
        tell(error=str(e))
        return 1
    except (OSError, subprocess.CalledProcessError) as e:
        tell(error=f"The setup stopped: {e}")
        return 1
    tell(step="start", text="Starting", part=0)
    env = dict(os.environ, BSGEN2_QUEST="1", PYTHONUTF8="1", OMP_NUM_THREADS=str(max(1, min(4, (os.cpu_count() or 4) - 1))))
    app = subprocess.Popen([sys.executable, "launch.py", "--no-browser", "--port", str(PORT)], cwd=ROOT, env=env, stdin=subprocess.DEVNULL)
    threading.Thread(target=watch, args=(app,), daemon=True).start()
    code = app.wait()
    tell(error="BSGen 2 stopped by itself. The log says more." if code else "BSGen 2 was stopped.")
    return code


if __name__ == "__main__":
    sys.exit(main())

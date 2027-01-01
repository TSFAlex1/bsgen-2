"""What BSGen2.ipynb runs on Google Colab: it installs what is missing, starts the app and shows it under the cell.

This runs in the notebook itself, not in the app, so it only needs what comes with Python.
"""
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 7860
LOG, NOTE = ROOT.parent / "bsgen2.log", ROOT.parent / "bsgen2.app"  # NOTE: which process the app is and its folder, for when the notebook was restarted and the app was not


def run(drive=False, height=900):
    """The whole app. The cell keeps running so that Colab sees the notebook is in use; stopping it stops the app."""
    install()
    place = home(drive)
    start(place)
    show(place, drive, height)
    try:
        gone = 0
        while gone < 60:  # a restart after an update takes a while
            gone = 0 if alive() else gone + 1
            time.sleep(5)
        print("The app has stopped. Run this cell again to start it.")
    except KeyboardInterrupt:
        stop()
        print("Stopped.")


def install():
    p = subprocess.Popen([sys.executable, "-u", "launch.py", "--setup-only"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    for line in p.stdout:
        print(line, end="", flush=True)
    if p.wait():
        raise SystemExit("The setup didn't finish. The lines above say why. Run the cell again; it carries on from there.")


def home(drive=False):
    """Where maps, models and settings go. What was downloaded to train on is big and quick to get again, so that stays off the Drive."""
    place = ROOT / "workspace"
    if drive:
        from google.colab import drive as google
        google.mount("/content/drive")
        place = Path("/content/drive/MyDrive/BSGen 2")
    place.mkdir(parents=True, exist_ok=True)
    return place


def card():
    try:
        p = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True)
        return p.stdout.strip() if p.returncode == 0 else None
    except OSError:
        return None


def ask(path, post=False):
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/{path}", b"{}" if post else None, {"Content-Type": "application/json"}), timeout=60) as r:
        return r.read()


def alive():
    try:
        return bool(ask("api/alive"))
    except OSError:
        return False


def running():
    """(process, folder) of the app this notebook started, or (None, None)."""
    try:
        pid, place = NOTE.read_text(encoding="utf-8").split("\n")
        return (int(pid), place) if b"launch.py" in Path(f"/proc/{pid}/cmdline").read_bytes() else (None, None)
    except (OSError, ValueError):
        return None, None


def start(place):
    if running()[1] not in (None, str(place)):
        stop()
    if alive():
        return
    print("Starting the app...", flush=True)
    there = dict(os.environ, BSGEN2_HOME=str(place), BSGEN2_DATA=str(ROOT / "workspace" / "dataset"))
    with open(LOG, "ab") as log:
        app = subprocess.Popen([sys.executable, "launch.py", "--colab", "--no-browser", "--port", str(PORT)], cwd=ROOT, env=there, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                               start_new_session=True)  # stopping the cell lets the app end in order
    NOTE.write_text(f"{app.pid}\n{place}", encoding="utf-8")
    for _ in range(600):
        if alive():
            return
        if app.poll() is not None:
            break
        time.sleep(0.5)
    raise SystemExit("The app didn't start. Its last words:\n" + LOG.read_text(errors="replace")[-3000:])


def stop():
    pid = running()[0]
    if not pid:
        return
    try:
        ask("api/train-stop", post=True)
    except OSError:
        pass
    for how in (signal.SIGTERM, signal.SIGKILL):  # launch.py, the app and what the app has started
        try:
            os.killpg(pid, how)
        except ProcessLookupError:
            break
        for _ in range(40):
            if not alive():
                break
            time.sleep(0.25)
    NOTE.unlink(missing_ok=True)


def show(place, drive, height):
    """The app comes last, so that nothing is under it. Google's own function shows it: Colab can leave out what other scripts add late."""
    from google.colab import output
    from IPython.display import clear_output
    try:
        link = output.eval_js(f"google.colab.kernel.proxyPort({PORT})", timeout_sec=30)
    except Exception:
        link = None
    clear_output()
    if not card():
        print("There is no graphics card here, so everything takes many times longer. Choose Runtime, Change runtime type, a GPU, and run this cell again.")
    print(f"Maps and models are kept in {place}" + ("." if drive else ", which Google deletes when the session ends. Download what you want to keep."))
    print("Leave this cell running while you use the app." + (f" If you don't see it here, open it in a tab of its own: {link}" if link else ""), flush=True)
    output.serve_kernel_port_as_iframe(PORT, height=str(height))

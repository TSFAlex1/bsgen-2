"""What BSGen2.ipynb runs on Google Colab. It starts the app there and asks it for maps and training the way the page does, so both give the same.

This runs in the notebook itself, not in the app, so it only needs what comes with Python.
"""
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 7860
LEVELS = ("Easy", "Normal", "Hard", "Expert", "ExpertPlus")
CHOICE = ROOT.parent / "bsgen2.drive"  # there if step 1 was told to use the Drive
LOG, NOTE = ROOT.parent / "bsgen2.log", ROOT.parent / "bsgen2.app"  # NOTE: which process the app is and its folder, for when the notebook was restarted and the app was not


def home(drive=False):
    """Where maps, models and settings go. What was downloaded to train on is big and quick to get again, so that stays off the Drive."""
    place = ROOT / "workspace"
    if drive:
        from google.colab import drive as google
        google.mount("/content/drive")
        place = Path("/content/drive/MyDrive/BSGen 2")
    place.mkdir(parents=True, exist_ok=True)
    if running()[1] not in (None, str(place)):
        stop()
    os.environ.update(BSGEN2_HOME=str(place), BSGEN2_DATA=str(ROOT / "workspace" / "dataset"))
    return place


def ready():
    """What every other cell does first: step 1, if it wasn't run or the notebook was restarted since."""
    if "BSGEN2_HOME" not in os.environ:
        print("Setting up first, as in step 1.", flush=True)
        setup(CHOICE.exists())


def setup(drive=False):
    os.environ.pop("BSGEN2_HOME", None)  # not ready until this has worked
    p = subprocess.Popen([sys.executable, "-u", "launch.py", "--setup-only"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    for line in p.stdout:
        print(line, end="", flush=True)
    if p.wait():
        raise SystemExit("The setup didn't finish. The lines above say why. Run the cell again; it carries on from there.")
    place = home(drive)
    CHOICE.touch() if drive else CHOICE.unlink(missing_ok=True)
    card = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True) if gpu() else None
    print(f"\nGraphics card: {card.stdout.strip()}" if card else "\nThis runtime has no graphics card, so everything would take many times longer. "
          "Choose Runtime, Change runtime type, a GPU, and run this cell again.")
    print(f"Maps and models are kept in {place}" + ("" if drive else ", which is deleted when Colab ends the session. Download what you want to keep."))
    print("Ready.")


def gpu():
    try:
        return subprocess.run(["nvidia-smi"], capture_output=True).returncode == 0
    except OSError:
        return False


def ask(path, body=None, files=None, port=None):
    """One request to the app. `files`: {field: (name, bytes)}, sent with the other fields as a form."""
    head = {}
    if files is not None:
        edge = uuid.uuid4().hex
        parts = [(f'name="{k}"', str(v).encode()) for k, v in (body or {}).items()]
        for k, (name, data) in files.items():
            name = name.replace("\\", "_").replace('"', "_").replace("\r", " ").replace("\n", " ")
            parts.append((f'name="{k}"; filename="{name}"\r\nContent-Type: application/octet-stream', data))
        body = b"".join(f"--{edge}\r\nContent-Disposition: form-data; {h}\r\n\r\n".encode() + d + b"\r\n" for h, d in parts) + f"--{edge}--\r\n".encode()
        head["Content-Type"] = "multipart/form-data; boundary=" + edge
    elif body is not None:
        body, head["Content-Type"] = json.dumps(body).encode(), "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port or PORT}/api/{path}", body, head), timeout=300) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read())["detail"]
        except (ValueError, KeyError):
            why = f"The app answered with error {e.code}."
        raise SystemExit(why) from None


def alive():
    try:
        return bool(ask("alive"))
    except (OSError, SystemExit):
        return False


def running():
    """(process, folder) of the app this notebook started, or (None, None)."""
    try:
        pid, place = NOTE.read_text(encoding="utf-8").split("\n")
        return (int(pid), place) if b"launch.py" in Path(f"/proc/{pid}/cmdline").read_bytes() else (None, None)
    except (OSError, ValueError):
        return None, None


def start():
    """The app, in the background. It stays on between cells."""
    if alive():
        return
    ready()
    print("Starting the app...", flush=True)
    with open(LOG, "ab") as log:
        app = subprocess.Popen([sys.executable, "launch.py", "--colab", "--no-browser", "--port", str(PORT)], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                               start_new_session=True)  # stopping a cell is not meant for the app
    NOTE.write_text(f"{app.pid}\n{os.environ['BSGEN2_HOME']}", encoding="utf-8")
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
    if alive():
        ask("train-stop", {})  # a model that is training saves first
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


def left(s):
    return "" if s is None else f", about {max(1, round(s / 60))} min left" if s < 5400 else f", about {s / 3600:.1f} h left"


def follow(look, over):
    """Prints how far something is, in one line that is written over, until `over` says so."""
    last = ""
    while True:
        now, said = look()
        if said != last:
            print("\r" + said.ljust(len(last)), end="", flush=True)
            last = said
        if over(now):
            print()
            return now
        time.sleep(1)


def make(youtube="", preset="Balanced", levels=("Hard", "Expert", "ExpertPlus"), stars="auto", download=True):
    """A map of an uploaded song or a YouTube link."""
    levels = [x for x in LEVELS if x in levels]
    if not levels:
        raise SystemExit("Tick at least one difficulty.")
    wanted = [None if x.strip().lower() == "auto" else x for x in str(stars or "auto").replace(";", ",").split(",")]
    try:
        wanted = [x and float(x) for x in wanted]
    except ValueError:
        raise SystemExit("Stars are “auto”, one number, or one for each difficulty with commas between them, such as 5, 7.5, 9.") from None
    wanted = wanted * len(levels) if len(wanted) == 1 else wanted
    if len(wanted) != len(levels):
        raise SystemExit(f"You ticked {len(levels)} difficulties but gave {len(wanted)} star numbers.")
    start()
    settings = next((p["set"] for p in ask("meta")["presets"] if p["label"] == preset), {})
    request = dict(levels=[dict(name=n, stars=s) for n, s in zip(levels, wanted)], settings=settings)
    if youtube.strip():
        request["youtube"] = youtube.strip()
    else:
        from google.colab import files
        print("Choose a song: MP3, OGG, WAV, FLAC or M4A.")
        given = files.upload()
        if not given:
            raise SystemExit("No song was chosen.")
        name, data = next(iter(given.items()))
        song = ask("songs", files=dict(file=(Path(name).name, data)))
        request["song"] = song["id"]
        song = follow(lambda: ((s := ask("songs/" + song["id"])), "Listening to the song"), lambda s: s["state"] != "reading")
        if song["state"] == "failed":
            raise SystemExit(song.get("error") or "This file couldn't be read as a song.")
    job = ask("jobs", dict(request=json.dumps(request)), files={})
    try:
        job = follow(lambda: ((j := ask("jobs/" + job["id"])), f"{j['title']}: {round(j['part'] * 100)}%, {j['stage']}{left(j['left'])}"), lambda j: j["state"] not in ("queued", "running"))
    except KeyboardInterrupt:
        ask(f"jobs/{job['id']}/stop", {})
        print("\nStopped.")
        return None
    if job["state"] != "done":
        raise SystemExit(job.get("error") or "The map was stopped.")
    out = Path(os.environ["BSGEN2_HOME"]) / "library" / f"{job['result']}.zip"
    print(f"Done: {out}")
    if download:
        from google.colab import files
        files.download(str(out))
    return out


def train(plan="Evening"):
    """Every training step in order. Stopping the cell stops the training; what a model has learned so far is kept."""
    start()
    plans = ask("train")["plans"]
    ask("train-all", dict(options=next(p["options"] for p in plans if p["name"] == plan)))

    def look():
        t = ask("train")
        a = t.get("auto") or {}
        names = {s["id"]: s["name"] for s in t["steps"]}
        return a, f"Step {min(len(a['done']) + 1, len(a['steps']))} of {len(a['steps'])}: {names.get(a.get('now'), 'finishing')}{left(t.get('whole_left'))}"
    try:
        a = follow(look, lambda a: a["state"] != "running")
    except KeyboardInterrupt:
        ask("train-stop", {})
        print("\nStopped.")
        return None
    if a["state"] == "failed":
        raise SystemExit(f"Training stopped with an error in the step “{a.get('error')}”. {a.get('why') or 'The Train page of the app shows its last lines.'}")
    print("Training is done. The Models page of the app shows whether each model is better than the original; new maps use it if it is.")


def show(height=900):
    """The whole app, inside the notebook. The cell keeps running so that Colab sees the notebook is in use; stopping it stops the app."""
    from IPython.display import Javascript, display
    start()
    display(Javascript("""(async (port, height, out) => {
      if (!google.colab.kernel.accessAllowed) return;
      const url = await google.colab.kernel.proxyPort(port), frame = document.createElement('iframe'), p = document.createElement('p'), a = document.createElement('a');
      frame.src = url; frame.style.width = '100%%'; frame.height = height; frame.style.border = 0;
      frame.allow = 'autoplay; fullscreen; clipboard-read; clipboard-write';
      a.href = url; a.target = '_blank'; a.textContent = 'open it in a tab of its own';
      p.append('If it stays empty, your browser blocks cookies inside other pages. Allow them for this page, or ', a, '.');
      out.append(frame, p);
    })(%d, %d, window.element)""" % (PORT, height)))
    print("The app is below. Leave this cell running while you use it.")
    try:
        gone = 0
        while gone < 60:  # a restart after an update takes a while
            gone = 0 if alive() else gone + 1
            time.sleep(5)
        print("The app has stopped. Run this cell again to start it.")
    except KeyboardInterrupt:
        stop()
        print("Stopped.")


def download_maps():
    """Every finished map in one zip."""
    import zipfile

    from google.colab import files
    maps = sorted((Path(os.environ.get("BSGEN2_HOME", ROOT / "workspace")) / "library").glob("*.zip"))
    if not maps:
        raise SystemExit("There are no finished maps yet.")
    out = ROOT.parent / "bsgen 2 maps.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for p in maps:
            z.write(p, p.name)
    print(f"{len(maps)} maps")
    files.download(str(out))

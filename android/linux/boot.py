"""Starts BSGen 2 inside the Quest app. This file is part of the APK; everything that may change comes from GitHub (bsgen2/quest.py)."""
import json
import os
import runpy
import signal
import sys
import threading
import time
from pathlib import Path

APP = Path.home() / "bsgen-2"


def gone():
    """The Android app holds the other end of our input. When it closes, or Android ends it, everything here ends too."""
    try:
        while os.read(0, 1):
            pass
    finally:
        os.killpg(0, signal.SIGTERM)
        time.sleep(1.5)
        os.killpg(0, signal.SIGKILL)


def tell(**what):
    print("@@" + json.dumps(what), flush=True)


if __name__ == "__main__":
    try:
        os.setpgid(0, 0)
    except OSError:
        pass
    signal.signal(signal.SIGTERM, lambda *_: None)  # for gone(), which has to outlive its own signal; programs started from here don't inherit it
    threading.Thread(target=gone, daemon=True).start()
    from pip._vendor import certifi  # this Linux comes without a list of trusted certificates
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    try:
        # installed.json is written last and replaced/ is taken away after that, so they tell whether the window was closed halfway
        if not (APP / "installed.json").exists() or (APP / "replaced").exists() or not (APP / "bsgen2/quest.py").exists():
            sys.path.insert(0, str(Path(__file__).parent))
            import getapp
            tell(step="app", text="Downloading BSGen 2")
            getapp.update(APP, lambda m: tell(step="app", text=f"Downloading BSGen 2, {m}"), repair=True)
        os.chdir(APP)
        sys.argv = [str(APP / "bsgen2/quest.py")]
        runpy.run_path(sys.argv[0], run_name="__main__")
    except (OSError, ValueError) as e:
        tell(error=f"BSGen 2 couldn't be downloaded. Check the headset's Wi-Fi and try again. ({e})")
        sys.exit(1)

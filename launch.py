"""Sets the app up the first time and starts it. Only needs Python itself; everything goes into .venv next to this file.
Google Colab comes with Python, PyTorch and most packages ready, so there the few that are missing are added to those instead.

    python launch.py                  start the app
    python launch.py --setup-only     install and check, then stop
    python launch.py train map ...    run a training step (data, replays, rhythm, map, phrases, player, check, fakes, critic, norms, moves)
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COLAB = "COLAB_RELEASE_TAG" in os.environ
VENV = ROOT / ".venv"
PY = Path(sys.executable) if COLAB else VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STAMP = ROOT / ".colab-ready" if COLAB else VENV / "ready.txt"
# CUDA builds to try, the one with the widest driver support first
CUDA = ("cu128", "cu126", "cu130", "cu132")
STEPS = dict(data="bsgen2.data.prepare", replays="bsgen2.data.replays", rhythm="bsgen2.train.rhythm", map="bsgen2.train.map", phrases="bsgen2.train.phrases", player="bsgen2.train.player", check="bsgen2.check", fakes="bsgen2.data.fakes",
             critic="bsgen2.train.critic", norms="bsgen2.data.norms", moves="bsgen2.data.moves")


def run(*cmd, check=True):
    return subprocess.run([str(c) for c in cmd], cwd=ROOT, check=check).returncode == 0


def nvidia():
    exe = shutil.which("nvidia-smi")
    return bool(exe) and subprocess.run([exe], capture_output=True).returncode == 0


def sees_card():
    return subprocess.run([str(PY), "-c", "import torch, sys; sys.exit(not torch.cuda.is_available())"], cwd=ROOT).returncode == 0


def has_runtime():
    import ctypes
    try:
        return all(ctypes.WinDLL(f"{n}.dll") for n in ("msvcp140", "vcruntime140_1", "vcruntime140_threads"))
    except OSError:
        return False


def install_runtime():
    """PyTorch needs Microsoft's C++ runtime, which a fresh Windows doesn't have. It goes in .venv, where PyTorch looks for it, so nobody needs admin rights."""
    print("\nAdding Microsoft's C++ runtime, which PyTorch needs.", flush=True)
    there = VENV / "Library/bin"
    if run(PY, "-m", "pip", "install", "msvc-runtime", check=False):
        there.mkdir(parents=True, exist_ok=True)
        for f in (VENV / "Scripts").glob("*140*.dll"):
            (there / f.name).write_bytes(f.read_bytes())
    else:
        print("That didn't work. If PyTorch doesn't start, install it from https://aka.ms/vs/17/release/vc_redist.x64.exe", flush=True)


def install_torch():
    if nvidia():
        for tag in CUDA:
            print(f"\nInstalling PyTorch for NVIDIA cards ({tag}, about 3 GB)...", flush=True)
            if run(PY, "-m", "pip", "install", "--force-reinstall", "torch>=2.4", "--index-url", f"https://download.pytorch.org/whl/{tag}", check=False) and sees_card():
                return
        print("\nPyTorch couldn't use the graphics card. Updating the NVIDIA driver usually fixes this; then delete the .venv folder "
              "and start again. Going on with the processor, which is many times slower.", flush=True)
    else:
        print("\nNo NVIDIA card found, so PyTorch for the processor is installed. Maps will take many times longer.", flush=True)
        # on Linux the usual one brings several GB for graphics cards
        if sys.platform == "linux" and run(PY, "-m", "pip", "install", "torch>=2.4", "--index-url", "https://download.pytorch.org/whl/cpu", check=False):
            return
    run(PY, "-m", "pip", "install", "torch>=2.4")


def setup():
    want = (ROOT / "requirements.txt").read_text()
    if PY.exists() and STAMP.exists() and STAMP.read_text() == want:
        return
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed.")
    print("Installing the packages this update needs." if STAMP.exists() else "Adding the packages Colab doesn't have." if COLAB else "First start: setting things up in .venv. This happens once.", flush=True)
    if not PY.exists():
        run(sys.executable, "-m", "venv", VENV)
        run(PY, "-m", "pip", "install", "--upgrade", "pip")
    if os.name == "nt" and not (VENV / "Library/bin/msvcp140.dll").exists() and not has_runtime():
        install_runtime()
    has = subprocess.run([str(PY), "-c", "import torch"], capture_output=True).returncode == 0
    if not has or (nvidia() and not sees_card()):
        install_torch()
    run(PY, "-m", "pip", "install", *(["-q", "--disable-pip-version-check"] if COLAB else []), "-r", "requirements.txt")
    STAMP.write_text(want)


def main():
    args = sys.argv[1:]
    try:
        setup()
    except subprocess.CalledProcessError as e:
        sys.exit(f"\nSetup stopped: {' '.join(map(str, e.cmd))}\nThe lines above say why. Fix that and start again; it carries on from there.")
    if args[:1] == ["--setup-only"]:
        return
    if args[:1] == ["train"]:
        if len(args) < 2 or args[1] not in STEPS:
            sys.exit(f"Which step? One of: {', '.join(STEPS)}")
        cmd = ["-m", STEPS[args[1]], *args[2:]]
    else:
        cmd = ["-m", "bsgen2", *args, *(["--colab"] if COLAB and "--colab" not in args else [])]
    try:
        sys.exit(subprocess.run([str(PY), *cmd], cwd=ROOT, env=dict(os.environ, PYTHONUTF8="1")).returncode)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code and os.name == "nt" and (os.environ.get("BSGEN2_RESTARTED") or (ROOT / "installed.json").exists()):  # its window would close before anybody could read why
            if isinstance(e.code, str):
                print(e.code)
            input("\nThe app didn't start. Press Enter to close this window.")
        raise

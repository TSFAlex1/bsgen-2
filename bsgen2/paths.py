"""Where things live. Everything the app writes stays under one folder so it is easy to move or delete."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get("BSGEN2_HOME", ROOT / "workspace"))
DATA = Path(os.environ.get("BSGEN2_DATA", HOME / "dataset"))
RUNS = HOME / "runs"
LIBRARY = HOME / "library"
UPLOADS = HOME / "uploads"
PLAYED = HOME / "replays"  # maps added only for a replay
WEIGHTS = ROOT / "weights"


def ensure():
    for p in (HOME, DATA, RUNS, LIBRARY, UPLOADS, PLAYED):
        p.mkdir(parents=True, exist_ok=True)

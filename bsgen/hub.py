"""Finds the weights: ones you trained yourself first, then the ones shipped with this project, then bsgen 1.5's."""
import functools
import json
import os
from pathlib import Path

REPO = "cata121/bsgen-1.0"
REVISION = "v1.5"
ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT / "weights"


def home():
    return Path(os.environ.get("BSGEN2_HOME", ROOT / "workspace"))


def fetch(*names):
    folder = os.environ.get("BSGEN_MODELS")
    if folder:
        return [Path(folder) / n for n in names]
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    import logging
    from huggingface_hub import hf_hub_download
    logging.getLogger("huggingface_hub").setLevel(logging.ERROR)  # it suggests a token, which these public files don't need
    return [Path(hf_hub_download(REPO, n, revision=REVISION, token=False)) for n in names]


CHECKED = ("rhythm", "map", "player")  # trained here, these are only used by themselves once they wrote better than the original


def choice(kind):
    """What the app's Models page was told to use: "auto", "base" (bsgen 1.5 as released) or a path."""
    env = os.environ.get(f"BSGEN2_{kind.upper()}")
    if env:
        return env
    p = home() / "models.json"
    try:
        return json.loads(p.read_text()).get(kind, "auto")
    except (OSError, ValueError):
        return "auto"


def trained(kind):
    return home() / "runs" / kind / "best.pt"


def stamp(path):
    s = Path(path).stat()
    return [s.st_size, s.st_mtime_ns]


def checked(kind):
    """What bsgen2.check found about the model trained here, or None when that model has not been checked."""
    p = trained(kind)
    try:
        got = json.loads(p.with_name("check.json").read_text())
        return got if got["stamp"] == stamp(p) else None
    except (OSError, ValueError, KeyError):
        return None


def options(kind):
    out = []
    mine = trained(kind)
    if mine.exists():
        out.append(("trained", mine))
    if (SHIPPED / f"{kind}.safetensors").exists():
        out.append(("shipped", SHIPPED / f"{kind}.safetensors"))
    return out


def kept(kind, i):
    """The weights of a model saved under Models, or None."""
    p = home() / "models" / i / f"{kind}.safetensors"
    return p if i.isalnum() and p.exists() else None


def pick(kind):
    want = choice(kind)
    have = options(kind)
    if want.startswith("saved:"):
        p = kept(kind, want[6:])
        if p:
            return p
        want = "auto"
    if want == "base":
        return None
    if want != "auto":
        for name, p in have:
            if want == name:
                return p
        if Path(want).exists():
            return Path(want)
    if kind in CHECKED and (checked(kind) or {}).get("verdict") != "better":
        have = [x for x in have if x[0] != "trained"]
    return have[0][1] if have else None


def base(kind):
    return dict(map=base_map, rhythm=base_rhythm, player=base_player)[kind]()


def start(kind):
    """Where more training goes on from: the model trained here once it is ahead, even if that isn't certain yet."""
    got = checked(kind) or {}
    if choice(kind) == "auto" and got.get("verdict") in ("better", "same") and got["change"]["mean"] < 0:
        return trained(kind)
    return pick(kind) or base(kind)


def base_map():
    return fetch("map.safetensors", "map.json")[0]


def base_rhythm():
    return fetch("rhythm.safetensors", "rhythm.json")[0]


def map_model(version=None):
    return pick("map") or base_map()


def rhythm_model():
    return pick("rhythm") or base_rhythm()


def critic_model():
    return pick("critic")


def player_model():
    return pick("player") or base_player()


def base_player():
    return fetch("player.safetensors", "player.json")[0]


def labeler_model():
    return fetch("labeler.safetensors")[0]


def light_model():
    return fetch("lights.safetensors", "lights.json")[0]


def lightseq_model():
    return fetch("lightseq.safetensors", "lightseq.json")[0]


def rating_model():
    return fetch("rating.npz")[0]


def song_stars_model():
    return fetch("song_stars.npz")[0]


def pattern_plan():
    return fetch("pattern_plan.npz")[0]


@functools.lru_cache(1)
def timing_model():
    return fetch("timing.safetensors", "octave.npz")[0].parent

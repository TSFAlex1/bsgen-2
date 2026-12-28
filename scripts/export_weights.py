"""Turns a training run into a small .safetensors that can be shipped in weights/.

    python scripts/export_weights.py rhythm workspace/runs/rhythm/best.pt
"""
import json
import sys
from pathlib import Path

import torch
from safetensors.torch import save_file

ROOT = Path(__file__).resolve().parents[1]


def main():
    kind, path = sys.argv[1:3]
    ck = torch.load(path, map_location="cpu", weights_only=False)
    half = {k: v.half().contiguous() if v.is_floating_point() else v.contiguous() for k, v in ck.pop("model").items()}
    out = ROOT / "weights" / f"{kind}.safetensors"
    save_file(half, out)
    side = {k: v for k, v in ck.items() if k not in ("raw", "opt", "eval", "held", "before", "step", "best")}
    out.with_suffix(".json").write_text(json.dumps(side))
    print(out, f"{out.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()

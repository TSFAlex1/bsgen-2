"""What every trainer shares: device choice, warm-up and cosine schedule, a running average of the weights, resuming."""
import copy
import json
import math
import time
from pathlib import Path

import torch

from bsgen.devices import autocast  # noqa: F401  (used by the trainers)


def device(name=None):
    return name or ("cuda" if torch.cuda.is_available() else "cpu")


def schedule(step, total, warm=0.03, floor=0.05):
    w = max(int(total * warm), 1)
    if step < w:
        return (step + 1) / w
    return floor + (1 - floor) * 0.5 * (1 + math.cos(math.pi * min((step - w) / max(total - w, 1), 1)))


def optimizer(model, lr, wd=0.02, fast=(), fast_lr=None):
    """Weight decay on matrices only; new layers (`fast` name prefixes) may learn faster than the ones already trained."""
    groups = {}
    for n, p in model.named_parameters():
        if not p.requires_grad:
            continue
        new = any(n.startswith(f) for f in fast)
        key = (p.ndim >= 2, new)
        groups.setdefault(key, []).append(p)
    return torch.optim.AdamW([dict(params=v, weight_decay=wd if k[0] else 0.0, base=fast_lr if k[1] and fast_lr else lr,
                                   lr=lr) for k, v in groups.items()], betas=(0.9, 0.98), eps=1e-8)


def descend(model, opt):
    """One step down, unless the gradient isn't a number: one such step would spoil the model for the rest of a long run."""
    good = bool(torch.isfinite(torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)))
    if good:
        opt.step()
    opt.zero_grad(set_to_none=True)
    return good


def unfinished(path, run):
    """What the same run saved here before something ended it, or None. Each step of a run has its own name."""
    if not run or not Path(path).exists():
        return None
    try:
        ck = torch.load(path, map_location="cpu", weights_only=False)
    except Exception as e:  # the computer went off while it was written
        print(f"The last save can't be read ({e}), so this starts again.", flush=True)
        return None
    return ck if ck.get("run") == run else None


class Average:
    """Exponential moving average of the weights; it is what gets evaluated and saved."""

    def __init__(self, model, decay=0.998):
        self.decay, self.n = decay, 0
        self.model = copy.deepcopy(model).eval().requires_grad_(False)

    @torch.no_grad()
    def update(self, model):
        self.n += 1
        d = min(self.decay, (1 + self.n) / (10 + self.n))
        for a, b in zip(self.model.parameters(), model.parameters()):
            a.lerp_(b.detach(), 1 - d)


class Log:
    """Progress as JSON lines, which is also what the app's Train page plots."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "log.jsonl"
        self.t0 = time.time()

    def __call__(self, **row):
        row = {k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()}
        row["at"] = round(time.time() - self.t0, 1)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(" ".join(f"{k}={v}" for k, v in row.items()), flush=True)


class Fit:
    """Backward passes that fit the card: when a batch runs out of memory it is cut in halves and tried again."""

    def __init__(self, log):
        self.parts, self.log = 1, log

    def step(self, loss, batch, accum=1):
        def cut(x, at):
            if isinstance(x, dict):
                return {k: cut(v, at) for k, v in x.items()}
            return type(x)(cut(v, at) for v in x) if isinstance(x, (list, tuple)) else x[at]

        def first(x):
            return x if torch.is_tensor(x) else first(next(iter(x.values())) if isinstance(x, dict) else x[0])
        size = len(first(batch))
        while True:
            try:
                total = seen = 0.0
                for at in torch.arange(size).chunk(min(self.parts, size)):
                    s, n = loss(cut(batch, at))
                    (s / max(float(n), 1.0) * len(at) / size / accum).backward()
                    total, seen = total + float(s.detach()), seen + float(n)
                return total / max(seen, 1.0)
            except torch.cuda.OutOfMemoryError:
                if self.parts >= size:
                    raise
                self.parts *= 2
                torch.cuda.empty_cache()
                self.log(event="note", note=f"not enough graphics memory for {size} at once, now in {self.parts} parts")


def save(path, **what):
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    torch.save(what, tmp)
    for wait in (0.5, 1, 2, 4, 8, None):
        try:
            return tmp.replace(path)
        except PermissionError:  # on Windows a virus scanner can hold a new file for a moment
            if wait is None:
                raise
            time.sleep(wait)

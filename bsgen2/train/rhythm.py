"""Trains the rhythm model further, from the released 1.5 one, with the extra detail input switched on.

    python -m bsgen2.train.rhythm --epochs 3            # on a GPU
    python -m bsgen2.train.rhythm --minutes 60 --batch 4  # stops by itself, schedule included
"""
import argparse
import json
import time

import numpy as np
import torch
import torch.nn.functional as F

from bsgen import hub, rhythm

from .. import check, live, pace, paths
from ..data import sets
from . import common


def with_detail(path):
    """The released model plus the detail input. It starts at zero, so the first step is exactly the released model."""
    base = rhythm.load(path, "cpu")
    if base.config.get("detail"):
        return base
    model = rhythm.RhythmModel(**dict(base.config, detail=rhythm.DETAIL_DIM))
    model.load_state_dict(base.state_dict(), strict=False)
    model.vocab, model.usual, model.temp_add = base.vocab, base.usual, base.temp_add
    return model


def loss_of(model, b, dev, smooth=0.0):
    b = {k: v.to(dev, non_blocking=True) for k, v in b.items()}
    style = torch.full((len(b["stars"]),), rhythm.style_index(None), device=dev)
    with common.autocast(dev):
        lg = model(b["frames"], b["sec"], b["stars"], style, b["prev"], b["pad"], b["level"], b["ratings"])
    ce = F.cross_entropy(lg.float().transpose(1, 2), b["target"], reduction="none", label_smoothing=smooth)
    return (ce * b["weight"]).sum(), b["weight"].sum()


@torch.no_grad()
def evaluate(model, rows, dev, batch=4, detail=True, crop=768):
    """Nats per beat over held-out maps: how surprised the model is by where human mappers put their hits."""
    model.eval()
    ds = sets.Songs(rows, model.vocab, train=False, crop=crop, detail=detail)
    order = np.argsort([r["n_beats"] for r in rows])
    tot = cnt = 0.0
    for i in range(0, len(rows), batch):
        s, n = loss_of(model, sets.collate([ds[int(j)] for j in order[i:i + batch]]), dev)
        tot, cnt = tot + float(s), cnt + float(n)
    return tot / cnt


def pack(model):
    return dict(model={k: v.float().cpu() for k, v in model.state_dict().items()}, config=model.config,
                patterns=[list(p) for p in model.vocab.patterns], usual=model.usual, temp_add=model.temp_add)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--out", default=str(paths.RUNS / "rhythm"))
    ap.add_argument("--init", help="checkpoint to start from (default: the released model)")
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--minutes", type=float, help="stop after this long; the learning rate schedule follows the clock")
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--accum", type=int, default=1)
    ap.add_argument("--crop", type=int, default=512)
    ap.add_argument("--lr", type=float, default=4e-5)
    ap.add_argument("--new-lr", type=float, default=4e-4, help="for the new detail input")
    ap.add_argument("--eval-every", type=float, default=10, help="minutes")
    ap.add_argument("--eval-maps", type=int, default=64)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--device")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    dev = common.device(a.device)
    torch.manual_seed(0)
    model = with_detail(a.init or hub.start("rhythm")).to(dev)
    rows, held = sets.diffs(a.data, "train"), sets.diffs(a.data, "val")
    held = [held[i] for i in np.random.default_rng(0).permutation(len(held))[:a.eval_maps]]
    ds = sets.Songs(rows, model.vocab, crop=a.crop)
    log = common.Log(a.out)
    avg = common.Average(model)
    opt = common.optimizer(model, a.lr, fast=("detail",), fast_lr=a.new_lr)
    step, best = 0, float("inf")
    last = log.folder / "last.pt"
    if a.resume and last.exists():
        ck = torch.load(last, map_location="cpu", weights_only=False)
        model.load_state_dict(ck["raw"]), avg.model.load_state_dict(ck["model"]), opt.load_state_dict(ck["opt"])
        step, best, avg.n = ck["step"], ck["best"], ck["step"]
    total = int(a.epochs * len(rows) / a.batch / a.accum)
    log(event="start", device=dev, train=len(rows), held=len(held), steps=total if not a.minutes else None)
    base = evaluate(model, held, dev)
    log(event="eval", step=step, held=base, note="before training")
    seen, clock, misses = time.time(), live.Clock(a.minutes or 1e9), 0

    def tell(part):
        if a.minutes or part > 0.02:
            pace.tell((clock.left() if a.minutes else clock.spent() / part * (1 - part)) * 60 + pace.checking("rhythm"))
    tell(0)
    fit = common.Fit(log)
    run, k, epoch, done, part = [], 0, 0, False, 0.0
    while not done:
        # one difficulty of each star level is as welcome as another, whatever the set holds
        stars = np.array([r["stars"] for r in rows])
        hist, edges = np.histogram(stars, np.arange(0, 17, 1))
        w = 1 / np.sqrt(hist[np.clip(np.digitize(stars, edges) - 1, 0, len(hist) - 1)])
        sampler = sets.BySize(rows, a.batch, a.crop, seed=step + epoch, weights=w)
        loader = torch.utils.data.DataLoader(ds, batch_sampler=sampler, collate_fn=sets.collate, num_workers=a.workers,
                                             pin_memory=dev.startswith("cuda"), prefetch_factor=4 if a.workers else None)
        for b in loader:
            model.train()
            run.append(fit.step(lambda part: loss_of(model, part, dev), b, a.accum))
            k += 1
            if k % a.accum:
                continue
            now = clock.part(lambda: tell(part))
            part = now if a.minutes or live.over() else step / max(total, 1)
            for g in opt.param_groups:
                g["lr"] = g["base"] * common.schedule(int(part * 10000), 10000)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            opt.zero_grad(set_to_none=True)
            avg.update(model)
            step += 1
            if step % 25 == 0:
                tell(part)
                log(event="train", step=step, loss=float(np.mean(run[-100:])), lr=opt.param_groups[0]["lr"], part=float(part))
            done = part >= 1
            if done or time.time() - seen > a.eval_every * 60:
                v = evaluate(avg.model, held, dev)
                log(event="eval", step=step, held=v, before=base)
                misses = 0 if v < best else misses + 1
                if v < best:
                    best = v
                    common.save(log.folder / "best.pt", **pack(avg.model), step=step, held=v, before=base)
                common.save(last, **pack(avg.model), raw=model.state_dict(), opt=opt.state_dict(), step=step, best=best)
                seen = time.time()
                done = done or live.enough(misses)
            if done:
                break
        epoch += 1
    log(event="done", step=step, best=best, before=base)
    (log.folder / "result.json").write_text(json.dumps(dict(before=base, after=best, steps=step, maps=len(rows))))
    del model, avg, opt
    check.after_training(a.out, "rhythm", a.data, dev)


if __name__ == "__main__":
    main()

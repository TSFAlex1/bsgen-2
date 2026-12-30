"""Trains the map model further from the released 1.5 one. Made to fit an 8 GB laptop card.

    python -m bsgen2.train.map --minutes 240 --batch 8            # an RTX 4060 laptop
    python -m bsgen2.train.map --minutes 240 --batch 4 --accum 2  # if memory runs out

The learning rate follows the clock, so it always finishes its schedule. --resume continues a stopped run.
"""
import argparse
import json
import time

import numpy as np
import torch
import torch.nn.functional as F

from bsgen import hub, sample

from .. import check, live, pace, paths
from ..data import sets, windows
from . import common


def loss_of(model, batch, dev):
    audio, tk, mask = batch
    audio = [a.to(dev, non_blocking=True) for a in audio]
    tk, m = tk.to(dev, non_blocking=True), mask.to(dev, non_blocking=True)[:, 1:]
    with common.autocast(dev):
        lg = model(audio, tk[:, :-1])
    ce = F.cross_entropy(lg.float().transpose(1, 2), tk[:, 1:], reduction="none")
    return (ce * m).sum(), m.sum()


@torch.no_grad()
def evaluate(model, ds, dev, batch=8):
    """Nats per token on held-out maps."""
    model.eval()
    tot = cnt = 0.0
    for a in range(0, len(ds), batch):
        s, n = loss_of(model, windows.collate([ds[i] for i in range(a, min(a + batch, len(ds)))]), dev)
        tot, cnt = tot + float(s), cnt + float(n)
    return tot / cnt


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--out", default=str(paths.RUNS / "map"))
    ap.add_argument("--init")
    ap.add_argument("--minutes", type=float, default=240)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--eval-every", type=float, default=20, help="minutes")
    ap.add_argument("--eval-windows", type=int, default=160)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--device")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    dev = common.device(a.device)
    torch.manual_seed(0)
    start = sample.read_checkpoint(a.init or hub.start("map"))
    keep = {k: v for k, v in start.items() if k != "model"}
    model = sample.load_model(a.init or hub.start("map"), "cpu").float().to(dev)
    model.step_dec = None
    rows, held = sets.diffs(a.data, "train"), sets.diffs(a.data, "val")
    ds = windows.MapWindows(rows, model.mappers, model.amount_edges)
    ev = windows.MapWindows(held, model.mappers, model.amount_edges, train=False, per_map=1)
    ev.items = [ev.items[i] for i in np.random.default_rng(0).permutation(len(ev.items))[:a.eval_windows]]
    avg = common.Average(model, 0.999)
    opt = common.optimizer(model, a.lr)
    log = common.Log(a.out)
    last = log.folder / "last.pt"
    step, best, spent, base = 0, float("inf"), 0.0, None
    if a.resume and last.exists():
        ck = torch.load(last, map_location="cpu", weights_only=False)
        model.load_state_dict(ck["raw"]), avg.model.load_state_dict(ck["model"]), opt.load_state_dict(ck["opt"])
        step, best, spent, base, avg.n = ck["step"], ck["best"], ck["spent"], ck["before"], ck["step"]
    log(event="start", device=dev, train=len(rows), held=len(ev), params=sum(p.numel() for p in model.parameters()))
    if base is None:
        base = evaluate(avg.model, ev, dev)
        log(event="eval", step=step, held=base, note="before training")
        best = base
    w = np.array([1.5 if r["ranked"] else 1.0 for r in rows])[[i for i, *_ in ds.items]]
    pack = lambda: dict(keep, model={k: v.float().cpu() for k, v in avg.model.state_dict().items() if not k.startswith("step_dec")})
    seen, clock, misses = time.time(), live.Clock(a.minutes, spent), 0
    tell = lambda: pace.tell(clock.left() * 60 + pace.checking("map"))
    tell()
    fit = common.Fit(log)
    run, k, done = [], 0, False
    while not done:
        sampler = torch.utils.data.WeightedRandomSampler(torch.as_tensor(w), len(ds))
        for b in torch.utils.data.DataLoader(ds, a.batch, sampler=sampler, drop_last=True, collate_fn=windows.collate, num_workers=a.workers,
                                             pin_memory=dev.startswith("cuda")):
            model.train()
            run.append(fit.step(lambda part: loss_of(model, part, dev), b, a.accum))
            k += 1
            if k % a.accum:
                continue
            part = clock.part(tell)
            for g in opt.param_groups:
                g["lr"] = g["base"] * common.schedule(int(part * 10000), 10000)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(), opt.zero_grad(set_to_none=True)
            avg.update(model)
            step += 1
            if step % 20 == 0:
                tell()
                log(event="train", step=step, loss=float(np.mean(run[-100:])), lr=opt.param_groups[0]["lr"], part=float(part))
            done = part >= 1
            if done or time.time() - seen > a.eval_every * 60:
                v = evaluate(avg.model, ev, dev)
                log(event="eval", step=step, held=v, before=base)
                misses = 0 if v < best else misses + 1
                if v < best:
                    best = v
                    common.save(log.folder / "best.pt", **pack(), step=step, held=v)
                common.save(last, **pack(), raw=model.state_dict(), opt=opt.state_dict(), step=step, best=best, before=base,
                            spent=clock.spent())
                seen = time.time()
                done = done or live.enough(misses)
            if done:
                break
    log(event="done", step=step, best=best, before=base)
    (log.folder / "result.json").write_text(json.dumps(dict(before=base, after=best, steps=step, maps=len(rows))))
    del model, avg, opt
    check.after_training(a.out, "map", a.data, dev)


if __name__ == "__main__":
    main()

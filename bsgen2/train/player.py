"""Trains the replay model, which plays finished maps, further on replays of real people. Made to fit an 8 GB laptop card.

    python -m bsgen2.train.player --minutes 60 --replays 800

It starts from the released 1.5 one and learns from the replays data/replays.py got, or gets some first. In the end both versions play the same unseen maps
without any help, and the new one is used only if it loses fewer points.
"""
import argparse
import json
import shutil
import time

import numpy as np
import torch

from bsgen import botplay, hub
from bsgen.player import MotionData

from .. import check, live, pace, paths
from ..data import replays
from . import common


def loss_of(model, batch, dev, generator=None):
    batch = {k: v.to(dev, non_blocking=True) for k, v in batch.items()}
    n = len(batch["past"])
    with common.autocast(dev):
        return model.loss(batch, generator) * n, torch.tensor(float(n))


@torch.no_grad()
def evaluate(model, ds, dev, batch=16):
    """How far its movements are from people's in moments it hasn't seen, always with the same noise."""
    model.eval()
    tot = cnt = 0.0
    g = torch.Generator(device=dev).manual_seed(0)
    for a in range(0, len(ds), batch):
        s, n = loss_of(model, torch.utils.data.default_collate([ds[i] for i in range(a, min(a + batch, len(ds)))]), dev, g)
        tot, cnt = tot + float(s), cnt + float(n)
    return tot / cnt


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--out", default=str(paths.RUNS / "player"))
    ap.add_argument("--init")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--replays", type=int, default=0, help="get more until there are so many; without it, 800 if there are too few to learn from")
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--accum", type=int, default=1)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--hard", type=float, default=0.3, help="share of moments with sideways notes, dots, walls or a new start after a break")
    ap.add_argument("--eval-every", type=float, default=8, help="minutes")
    ap.add_argument("--eval-moments", type=int, default=256)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--device")
    ap.add_argument("--run", default="", help="name of this run; with the same name again it goes on where it was interrupted")
    a = ap.parse_args()
    dev = common.device(a.device)
    torch.manual_seed(0)
    log = common.Log(a.out)
    ck = common.unfinished(log.folder / "last.pt", a.run)
    if ck and ck.get("over"):  # only its test is missing
        return check.after_training(a.out, "player", a.data, dev)
    after = a.minutes * 60 + pace.checking("player")
    more = a.replays or (800 if sum(map(len, replays.usable(a.data).values())) < 25 else 0)
    try:
        more and replays.gather(a.data, more, log=lambda m: print(m, flush=True), after=after)
    except replays.Unreachable as e:
        raise SystemExit(str(e))
    if live.over():
        return print("Ended before the training began, so nothing changes. The replays are kept.", flush=True)
    packed = log.folder / "motion"
    try:
        train, held = replays.pack(a.data, packed, dev)
        if train < 20 or held < 2:
            raise SystemExit("Too few replays fit. Get more of them, loosen their filters, or download more maps first.")
        fit_model(a, dev, log, packed, train, held, ck)
    finally:
        shutil.rmtree(packed, ignore_errors=True)
    check.after_training(a.out, "player", a.data, dev)


def fit_model(a, dev, log, packed, train, held, ck=None):
    model = botplay.load_player(a.init or hub.start("player"), "cpu").float().to(dev)
    ds, ev = MotionData(packed, hard=a.hard), MotionData(packed, val=True, size=a.eval_moments)
    avg, opt, fit = common.Average(model, 0.999), common.optimizer(model, a.lr), common.Fit(log)
    pack = lambda: dict(config=model.config, model={k: v.float().cpu() for k, v in avg.model.state_dict().items()})
    log(event="start", device=dev, train=train, held=held, params=sum(p.numel() for p in model.parameters()))
    step, spent, made = 0, 0.0, False
    if ck:
        model.load_state_dict(ck["raw"]), avg.model.load_state_dict(ck["model"]), opt.load_state_dict(ck["opt"])
        step, spent, base, best, made, avg.n = ck["step"], ck["spent"], ck["before"], ck["best"], ck["made"], ck["step"]
        torch.manual_seed(step)
    else:
        base = best = evaluate(avg.model, ev, dev)
        log(event="eval", step=0, held=base, note="before training")
    seen, clock, misses, k, run = time.time(), live.Clock(a.minutes, spent), 0, 0, []
    tell = lambda: pace.tell(clock.left() * 60 + pace.checking("player"))
    tell()
    for b in torch.utils.data.DataLoader(ds, a.batch, num_workers=a.workers, pin_memory=dev.startswith("cuda")):
        model.train()
        run.append(fit.step(lambda part: loss_of(model, part, dev), b, a.accum))
        k += 1
        if k % a.accum:
            continue
        part = clock.part(tell)
        for g in opt.param_groups:
            g["lr"] = g["base"] * common.schedule(int(part * 10000), 10000)
        common.descend(model, opt)
        avg.update(model)
        step += 1
        if step % 20 == 0:
            tell()
            log(event="train", step=step, loss=float(np.mean(run[-100:])), lr=opt.param_groups[0]["lr"], part=float(part))
        if part >= 1 or time.time() - seen > a.eval_every * 60:
            v = evaluate(avg.model, ev, dev)
            log(event="eval", step=step, held=v, before=base)
            misses = 0 if v < best else misses + 1
            if v < best:
                best, made = v, True
                common.save(log.folder / "best.pt", **pack(), step=step, held=v)
            seen, over = time.time(), part >= 1 or live.enough(misses)
            common.save(log.folder / "last.pt", **pack(), raw=model.state_dict(), opt=opt.state_dict(), step=step, best=best, before=base, made=made,
                        spent=clock.spent(), run=a.run, over=over)
            if over:
                break
    if not made and not (log.folder / "best.pt").exists():  # so that a finished run always counts as done
        common.save(log.folder / "best.pt", **pack(), step=step, held=v)
    log(event="done", step=step, best=best, before=base)
    (log.folder / "result.json").write_text(json.dumps(dict(before=base, after=best, steps=step, replays=train)))


if __name__ == "__main__":
    main()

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


RULES = 1.0  # how much breaking a rule counts next to guessing the mapper's next token


def broken(lg, bad):
    """The chance the model gives, at every place, to tokens that break a rule there (see bsgen2/meaning.py). (the places' penalty, chance)"""
    row, k = torch.nonzero(bad[..., 0] > 0, as_tuple=True)  # nothing is guessed at place 0
    at, what = bad[row, k, 0] - 1, bad[row, k, 1]
    p = torch.zeros(lg.shape[:2], device=lg.device)
    if len(row):
        # through the log chances of everything else, which stays exact where the forbidden ones are nearly certain
        out = torch.zeros_like(lg, dtype=torch.bool)
        out[row, at, what] = True
        rest = torch.logsumexp(lg.masked_fill(out, -1e4), -1) - torch.logsumexp(lg, -1)
        p = -rest * out.any(-1)
    return p, 1 - torch.exp(-p.detach())


def loss_of(model, batch, dev, rules=0.0, tell=None):
    """Summed surprise at the mapper's tokens, plus `rules` times the penalty for believing in moves that break a rule."""
    audio, tk, mask, *bad = batch
    audio = [a.to(dev, non_blocking=True) for a in audio]
    tk, m = tk.to(dev, non_blocking=True), mask.to(dev, non_blocking=True)[:, 1:]
    with common.autocast(dev):
        lg = model(audio, tk[:, :-1])
    ce = F.cross_entropy(lg.float().transpose(1, 2), tk[:, 1:], reduction="none")
    loss = (ce * m).sum()
    if bad and (rules or tell is not None):
        pen, chance = broken(lg.float(), bad[0].to(dev, non_blocking=True))
        loss = loss + rules * (pen * m).sum()
        if tell is not None:
            tell.append(float((chance * m).sum()))
    return loss, m.sum()


@torch.no_grad()
def evaluate(model, ds, dev, batch=8):
    """(nats per token on held-out maps, how often in 1,000 tokens the model would break a rule there)."""
    model.eval()
    tot, cnt, against = 0.0, 0.0, []
    for a in range(0, len(ds), batch):
        s, n = loss_of(model, windows.collate([ds[i] for i in range(a, min(a + batch, len(ds)))]), dev, tell=against)
        tot, cnt = tot + float(s), cnt + float(n)
    return tot / cnt, 1000 * sum(against) / cnt


def score(held, against):
    """What picks the best step: guessing people's maps well and keeping to the rules."""
    return held + RULES * against / 1000


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--out", default=str(paths.RUNS / "map"))
    ap.add_argument("--init")
    ap.add_argument("--minutes", type=float, default=240)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--rules", type=float, default=RULES, help="how much weight the pattern rules get (0: only learn from the maps)")
    ap.add_argument("--eval-every", type=float, default=20, help="minutes")
    ap.add_argument("--eval-windows", type=int, default=160)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--device")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--run", default="", help="name of this run; with the same name again it goes on where it was interrupted")
    a = ap.parse_args()
    dev = common.device(a.device)
    torch.manual_seed(0)
    start = sample.read_checkpoint(a.init or hub.start("map"))
    keep = {k: v for k, v in start.items() if k not in ("model", "mix")}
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
    step, best, spent, base, shown = 0, float("inf"), 0.0, None, None
    ck = common.unfinished(last, a.run)
    if ck and ck.get("over"):  # only its test is missing
        return check.after_training(a.out, "map", a.data, dev)
    if ck is None and a.resume and last.exists():
        ck = torch.load(last, map_location="cpu", weights_only=False)
        if ck["spent"] >= a.minutes * 0.98:  # it had its time, so it gets that again
            ck["spent"] = 0.0
    if ck:
        model.load_state_dict(ck["raw"]), avg.model.load_state_dict(ck["model"]), opt.load_state_dict(ck["opt"])
        step, best, spent, base, avg.n = ck["step"], ck["best"], ck["spent"], ck["before"], ck["step"]
        shown = ck.get("shown")
        if "shown" not in ck:  # from before the rules were part of the score
            best = score(*evaluate(avg.model, ev, dev))
        torch.manual_seed(step)  # other maps than at the start
    log(event="start", device=dev, train=len(rows), held=len(ev), params=sum(p.numel() for p in model.parameters()))
    if base is None:
        base, against = evaluate(avg.model, ev, dev)
        log(event="eval", step=step, held=base, against=round(against, 3), note="before training")
        best = score(base, against)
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
            run.append(fit.step(lambda part: loss_of(model, part, dev, a.rules), b, a.accum))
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
            done = part >= 1
            if done or time.time() - seen > a.eval_every * 60:
                held_out, against = evaluate(avg.model, ev, dev)
                v = score(held_out, against)
                log(event="eval", step=step, held=held_out, before=base, against=round(against, 3))
                misses = 0 if v < best else misses + 1
                if v < best:
                    best, shown = v, held_out
                    common.save(log.folder / "best.pt", **pack(), step=step, held=held_out)
                done = done or live.enough(misses)
                common.save(last, **pack(), raw=model.state_dict(), opt=opt.state_dict(), step=step, best=best, before=base, shown=shown,
                            spent=clock.spent(), run=a.run, over=bool(done))
                seen = time.time()
            if done:
                break
    shown = base if shown is None else shown
    log(event="done", step=step, best=shown, before=base)
    (log.folder / "result.json").write_text(json.dumps(dict(before=base, after=shown, steps=step, maps=len(rows))))
    del model, avg, opt
    check.after_training(a.out, "map", a.data, dev)


if __name__ == "__main__":
    main()

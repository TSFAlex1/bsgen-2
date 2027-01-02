"""Teaches the map model to prefer what a person mapped over what it would have written itself, whole phrases at a time.

    python -m bsgen2.train.phrases --minutes 240 --rounds 3

Learning to guess a mapper's next note, which train/map.py does, never shows a model its own habits. Here it continues human maps
from thousands of places, and each time its 32 beats are put next to the person's: same song, same hits, same notes before. Training
raises the person's phrase against its own, and the clumsier of its drafts is the one it is moved away from. (This is direct
preference optimisation with the model as its own opponent.) Ordinary training runs along so that nothing already learned is lost.

Each round starts from the best model so far, writes new drafts with it, trains, and compares the result with the best so far on songs
kept back from training. Only a round that comes out ahead is kept, so more time can't make the model worse.
"""
import argparse
import contextlib
import json
import shutil
import time
from concurrent.futures import as_completed
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from bsgen import data as D
from bsgen import hub, sample, tokens
from bsgen.tokens import CONTEXT, TICKS

from .. import check, live, meaning, pace, paths
from ..data import phrases, sets, windows
from ..data.fakes import human_events
from . import common


class Pairs(torch.utils.data.Dataset):
    """The human's phrase and the model's own, after the same notes: (audio, human tokens, mask), (audio, model tokens, mask)."""

    def __init__(self, rows, folder, mappers, edges, train=True):
        self.train, self.items = train, []
        self.make = windows.MapWindows(rows, mappers, edges, train=train, rules=False)
        for i, r in enumerate(rows):
            p = Path(folder) / f"{r['id']}_{r['name']}.npz"
            if p.exists():
                with np.load(p) as z:
                    self.items += [(i, p, k) for k in range(int(z["n"]))]

    def __len__(self):
        return len(self.items)

    def __getitem__(self, j):
        i, p, k = self.items[j]
        r = self.make.rows[i]
        rng = np.random.default_rng() if self.train else np.random.default_rng(j)
        with np.load(r["file"]) as z:
            logmel, fps, bt = z["logmel"], float(z["fps"]), z[f"{r['name']}.beat_times"]
            ev = meaning.in_order(human_events(z, r))
        with np.load(p) as z:
            b, bad = int(z[f"b{k}"]), z[f"bad{k}"]
            own = z[f"w{k}_{int(np.argmax(bad + 1e-6 * rng.random(len(bad))))}"]
        t0, new0 = b * TICKS, (b + CONTEXT) * TICKS
        end = new0 + windows.WINDOW * TICKS
        model = np.concatenate([ev[ev["tick"] < new0], own[own["tick"] < end]])
        if self.train and rng.random() < self.make.mirrored:
            ev, model = windows.mirror(ev), windows.mirror(model)
        cond = self.make.cond(r, rng)
        audio = windows.inputs(ev, r, logmel, fps, bt, b)
        out = []
        for e in (ev, model):
            tk = tokens.encode(e, t0, cond)[:D.MAX_TOKENS]
            out.append((audio, torch.tensor(tk), torch.from_numpy(D.loss_mask(tk, t0))))
        return out


def collate(batch):
    audio, tk, mask = windows.collate([x[0] for x in batch] + [x[1] for x in batch])
    n = len(batch)
    # one row per pair, so that a batch can be cut in halves
    return [a[:n] for a in audio], torch.stack([tk[:n], tk[n:]], 1), torch.stack([mask[:n], mask[n:]], 1)


def likelihood(model, batch, dev):
    """Log-likelihood of both phrases of every pair, and how many tokens each has."""
    audio, tk, mask = batch
    n = len(tk)
    audio = [torch.cat([a, a]).to(dev, non_blocking=True) for a in audio]
    tk = torch.cat([tk[:, 0], tk[:, 1]]).to(dev, non_blocking=True)
    m = torch.cat([mask[:, 0], mask[:, 1]]).to(dev, non_blocking=True)[:, 1:]
    with common.autocast(dev):
        lg = model(audio, tk[:, :-1])
    ll = -(F.cross_entropy(lg.float().transpose(1, 2), tk[:, 1:], reduction="none") * m).sum(1)
    return ll[:n], ll[n:], m.sum(1)[:n]


def loss_of(model, ref, batch, dev, beta, anchor):
    with torch.no_grad():
        rh, ro, _ = likelihood(ref, batch, dev)
    h, o, n = likelihood(model, batch, dev)
    pull = F.softplus(-beta * ((h - rh) - (o - ro)))
    return (pull + anchor * -h / n.clamp(min=1)).sum(), torch.tensor(float(len(h)))


@torch.no_grad()
def evaluate(model, ref, ds, dev, batch=4):
    """(share of unseen pairs where the model moved towards the human's phrase, its surprise at human notes per token)."""
    model.eval()
    moved, nll, n = [], 0.0, 0.0
    for a in range(0, len(ds), batch):
        b = collate([ds[i] for i in range(a, min(a + batch, len(ds)))])
        rh, ro, _ = likelihood(ref, b, dev)
        h, o, c = likelihood(model, b, dev)
        moved += ((h - rh) > (o - ro)).float().tolist()
        nll, n = nll - float(h.sum()), n + float(c.sum())
    return float(np.mean(moved)), nll / max(n, 1)


def draft(rows, folder, ckpt, dev, minutes, seed, log, windows_each=4):
    folder.mkdir(parents=True, exist_ok=True)
    t0, got = live.now(), 0
    ex = check.pool(dev)
    todo = [ex.submit(phrases._work, (r, folder / f"{r['id']}_{r['name']}.npz", dict(map_ckpt=str(ckpt), dev=dev, seed=seed, windows=windows_each))) for r in rows]
    for k, f in enumerate(as_completed(todo)):
        t0 += log.pause()
        n, err = f.result()
        got += n
        if err:
            print(err, flush=True)
        if k % 10 == 9:
            log(event="draft", phrases=got, songs=k + 1, part=round(min((live.now() - t0) / 60 / minutes, 1), 3))
        if live.over() or live.now() - t0 > minutes * 60:
            break
    ex.shutdown(wait=True, cancel_futures=True)
    return got


def train(start, ds, held, a, minutes, out, dev, log, turn, share=1):
    """One round of training; returns the path of the new model."""
    keep = {k: v for k, v in sample.read_checkpoint(start).items() if k != "model"}
    model = sample.load_model(start, "cpu").float().to(dev)
    ref = sample.load_model(start, "cpu").float().to(dev).eval().requires_grad_(False)
    model.step_dec = ref.step_dec = None
    avg, opt, fit = common.Average(model, 0.99), common.optimizer(model, a.lr), common.Fit(log)
    clock, seen, step, k, run, done = live.Clock(minutes, share=share), time.time(), 0, 0, [], False
    while not done:
        for b in torch.utils.data.DataLoader(ds, a.batch, shuffle=True, drop_last=len(ds) >= a.batch, collate_fn=collate, num_workers=a.workers, pin_memory=dev.startswith("cuda")):
            model.eval()  # no dropout, so that both models are compared like for like
            run.append(fit.step(lambda part: loss_of(model, ref, part, dev, a.beta, a.anchor), b, a.accum))
            k += 1
            if k % a.accum:
                continue
            clock.t0 += log.pause()
            part = min(max(clock.part(), k / a.accum / a.steps if a.steps else 0), 1.0)
            for g in opt.param_groups:
                g["lr"] = g["base"] * common.schedule(int(part * 10000), 10000)
            common.descend(model, opt)
            avg.update(model)
            step += 1
            done = part >= 1
            if step % 10 == 0:
                log(event="train", round=turn, step=step, loss=float(np.mean(run[-40:])), lr=opt.param_groups[0]["lr"], part=round(float(part), 3))
            if done or time.time() - seen > a.eval_every * 60:
                moved, nll = evaluate(avg.model, ref, held, dev)
                log(event="eval", round=turn, step=step, moved=moved, held=nll)
                seen = time.time()
            if done:
                break
    common.save(out, **keep, model={k: v.float().cpu() for k, v in avg.model.state_dict().items() if not k.startswith("step_dec")}, step=step)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--out", default=str(paths.RUNS / "phrases"))
    ap.add_argument("--init")
    ap.add_argument("--minutes", type=float, default=240, help="for all rounds together")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=5e-6)
    ap.add_argument("--beta", type=float, default=0.1)
    ap.add_argument("--anchor", type=float, default=1.0, help="how much ordinary training runs along")
    ap.add_argument("--steps", type=int, default=0, help="at most this many steps a round")
    ap.add_argument("--eval-every", type=float, default=15, help="minutes")
    ap.add_argument("--songs", type=int, default=0, help="songs each round is judged on")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--device")
    ap.add_argument("--run", default="", help="name of this run; with the same name again it goes on where it was interrupted")
    a = ap.parse_args()
    a.songs = a.songs or check.tuned_on()
    dev = common.device(a.device)
    torch.manual_seed(0)
    log = common.Log(a.out)
    best = Path(a.init or hub.start("map"))
    folder = log.folder / "drafts"
    rows, held = sets.diffs(a.data, "train"), sets.diffs(a.data, "val")
    if len({r["id"] for r in rows}) < 50 or len({r["id"] for r in held}) < 8:
        raise SystemExit("This needs more maps. Download at least a few hundred first.")
    with_edges = sample.load_model(best, "cpu")
    mappers, edges = with_edges.mappers, with_edges.amount_edges
    del with_edges
    log(event="start", device=dev, train=len(rows), start=str(best), rounds=a.rounds)
    # what an interrupted run needs to go on: a round that had its drafts trains on them, any other one starts again
    book, was = log.folder / "run.json", {}
    if a.run and book.exists():
        with contextlib.suppress(ValueError):
            was = json.loads(book.read_text())
    if was.get("run") != a.run or not Path(was["best"]).exists():
        was = {}
    clock, kept, misses, begun = live.Clock(a.minutes, was.get("spent", 0.0)), was.get("kept", 0), was.get("misses", 0), was.get("begun", int(time.time()))
    best, a.lr, drafted = Path(was.get("best", best)), was.get("lr", a.lr), was.get("drafted", 0)

    def keep(turn, drafted=0):
        tmp = book.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(run=a.run, turn=turn, drafted=drafted, best=str(best), kept=kept, misses=misses, lr=a.lr, begun=begun, spent=clock.spent())))
        tmp.replace(book)

    def tell():
        pace.tell(clock.left() * 60 + pace.checking("map", pace.songs()))

    def note(**what):
        log(**what)
        tell()

    def pause():
        lost = live.wait(tell)
        clock.t0 += lost
        return lost
    note.pause = pause
    for turn in range(was.get("turn", 1), a.rounds + 1):
        left = clock.left()
        each = left / (a.rounds - turn + 1)
        if left < 3 or live.over():
            break
        rng = np.random.default_rng([turn, begun])  # other songs when it is run again
        if drafted != turn or not (folder / "train").exists():
            keep(turn)
            shutil.rmtree(folder, ignore_errors=True)
            some = [rows[i] for i in rng.permutation(len(rows))]
            draft(phrases_held(held), folder / "val", best, dev, each * 0.05, turn, note, 2)
            draft(some, folder / "train", best, dev, each * 0.4, turn, note)
        if live.over():  # nothing was learned in this round yet
            break
        ds, ev = Pairs(rows, folder / "train", mappers, edges), Pairs(held, folder / "val", mappers, edges, train=False)
        note(event="round", round=turn, phrases=len(ds), held=len(ev))
        if len(ds) < a.batch or not len(ev):
            raise SystemExit("Too few phrases were written in this time. Give it more minutes.")
        keep(turn, turn)
        new = train(best, ds, ev, a, each * 0.4, log.folder / "new.pt", dev, note, turn, a.rounds - turn + 1)
        free(dev)
        broken = {}
        name, far = check.map_far(check.songs_for(a.data, a.songs, split=check.CHOOSING), dict(earlier=best, new=new), dev, lambda m: print(m, flush=True), broken=broken)
        far = {k: v + check.RULE_COST * broken[k] for k, v in far.items()}
        old, now = far["earlier"], far["new"]
        got = check.verdict(name, old, now)
        ahead = "change" in got and got["change"]["mean"] < 0 and got["verdict"] != "worse"
        note(event="compare", round=turn, best=float(np.mean(old)) if len(old) else None, new=float(np.mean(now)) if len(now) else None, verdict=got["verdict"], kept=bool(ahead))
        if ahead:
            best = log.folder / "best.pt"
            new.replace(best)
            kept, misses = kept + 1, 0
        else:
            new.unlink()
            misses += 1
            a.lr /= 2
        keep(turn + 1 if misses < 2 else a.rounds + 1)
        if not ahead:
            if misses == 2:
                print("Two rounds in a row brought nothing more, so this stops here.", flush=True)
                break
    shutil.rmtree(folder, ignore_errors=True)
    log(event="done", kept=kept)
    if not kept:
        print("No round wrote better phrases than the model it started from, so nothing changes.", flush=True)
        return
    (log.folder / "result.json").write_text(json.dumps(dict(rounds=kept, maps=len(rows))))
    if Path(a.out).resolve() == (paths.RUNS / "phrases").resolve():
        from .. import models
        models.promote("map", best, dict(rounds=kept, maps=len(rows), how="phrases"))
        check.after_training(paths.RUNS / "map", "map", a.data, dev, mix=False)


def phrases_held(rows, n=40):
    from ..data.fakes import choose
    return choose(rows, n, seed=5)


def free(dev):
    import gc
    gc.collect()
    if dev.startswith("cuda"):
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()

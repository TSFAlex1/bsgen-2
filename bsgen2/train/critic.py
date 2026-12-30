"""Trains the critic on human windows against the map model's windows of the same songs.

    python -m bsgen2.data.fakes --songs 300
    python -m bsgen2.train.critic

Songs, not windows, are split between training and validation. `--half a|b` trains on one half of the songs only, which
gives two critics that never saw each other's songs: one can pick windows while the other marks the picks.
"""
import argparse
import json
import time
import zlib
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from bsgen import rhythm
from bsgen.tokens import CONTEXT, NOTE, SWING, TICKS

from .. import critic, live, pace, paths
from ..data import sets
from . import common


def load_windows(folder, split, rows, half=None):
    """[(song id, human tables, [generated tables])] with every window's inputs computed once, plain and mirrored."""
    by = {f"{r['id']}_{r['name']}": r for r in rows}
    out = []
    for p in sorted((Path(folder) / "fakes" / split).glob("*.npz")):
        r = by.get(p.stem)
        if r is None or (half and "ab"[zlib.crc32(r["id"].encode()) % 2] != half):
            continue
        with np.load(p) as z, np.load(r["file"]) as s:
            z = {k: z[k] for k in z.files}
            bt = s[f"{r['name']}.beat_times"]
            det = rhythm.song_detail(s["logmel"], float(s["fps"]), bt, r["offset"], r["n_beats"]).astype(np.float32)
        lo, ev = int(z["lo"]) * TICKS, z["human"]
        groups = []
        for i, (new0, end) in enumerate(z["bounds"]):
            a, b, t0 = lo + int(new0), lo + int(end), lo + int(end) - 0
            t0 = a - CONTEXT * TICKS
            human = np.sum((ev["kind"] == NOTE) & (ev["tick"] >= a) & (ev["tick"] < b))
            if human < 12 or b - a < 16 * TICKS:
                continue
            fakes = []
            for j in range(int(z["draws"])):
                g = np.concatenate([z[f"prev{i}"], z[f"w{i}_{j}"]])
                g["tick"] += lo
                fakes.append(g)
            pair = []
            for mirror in (False, True):
                def table(e, pre):
                    t = critic.note_table(e, t0, b, bt, r["offset"], det, r["stars"], mirror)
                    if t is None:
                        return None
                    t["new"] = (t["tick"] >= a).astype(np.int64)
                    return t if t["new"].sum() >= 8 else None
                pair.append((table(ev, None), [x for x in (table(g, None) for g in fakes) if x]))
            if all(h is not None and f for h, f in pair):
                # a human continuation of what the model wrote, and the model's of what a human wrote, would both be
                # easy tells at the seam, so each side keeps its own lookback
                groups.append(pair)
        if groups:
            out.append((r["id"], groups))
    return out


def batches(songs, size, rng, train=True):
    flat = [g for _, gs in songs for g in gs]
    for i in rng.permutation(len(flat)) if train else range(len(flat)):
        human, fake = flat[i][int(rng.integers(2)) if train else 0]
        yield human, fake


def augment(t, rng):
    """Hide the lookback now and then, and nudge the asked stars, so neither gives the game away."""
    t = dict(t)
    if rng.random() < 0.3:
        keep = t["new"] == 1
        t = {k: v[keep] for k, v in t.items()}
    t["cont"] = t["cont"].copy()
    t["cont"][:, 12] += rng.normal(0, 0.05)
    return t


def evaluate(model, songs, dev):
    model.eval()
    h, f, best, rand = [], [], [], []
    with torch.no_grad():
        for human, fake in batches(songs, 1, np.random.default_rng(0), False):
            b = {k: v.to(dev) for k, v in critic.collate([human, *fake]).items()}
            s = model.score(b)[0].float().cpu().numpy()
            h.append(s[0]), f.extend(s[1:]), best.append(s[1:].max()), rand.append(s[1])
    h, f = np.array(h), np.array(f)
    auc = float(np.mean((h[:, None] > f[None]) + 0.5 * (h[:, None] == f[None])))
    pair = float(np.mean(np.array(h) > np.array(rand)))
    return dict(auc=auc, pair=pair, human=float(h.mean()), fake=float(f.mean()), best=float(np.mean(best)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--out", default=str(paths.RUNS / "critic"))
    ap.add_argument("--half", choices=["a", "b"])
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=16, help="windows by people per step; as many generated ones join them")
    ap.add_argument("--lr", type=float, default=4e-4)
    ap.add_argument("--dim", type=int, default=192)
    ap.add_argument("--layers", type=int, default=5)
    ap.add_argument("--device")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    dev = common.device(a.device)
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    songs = load_windows(a.data, "train", sets.diffs(a.data, "train"), a.half)
    songs = [songs[i] for i in np.random.default_rng(1).permutation(len(songs))]
    n_val = max(len(songs) // 8, 1)
    val, train = songs[:n_val], songs[n_val:]
    log = common.Log(a.out)
    model = critic.Critic(d=a.dim, layers=a.layers, heads=a.dim // 32).to(dev)
    avg = common.Average(model, 0.99)
    opt = common.optimizer(model, a.lr, wd=0.05)
    per = sum(len(g) for _, g in train)
    total, step, best = max(a.epochs * (per // a.batch), 1), 0, 0.0
    log(event="start", songs=len(train), held=len(val), windows=per, params=sum(p.numel() for p in model.parameters()))
    count, misses = pace.Count("critic", a.epochs, device=dev), 0
    for ep in range(a.epochs):
        model.train()
        it, run = batches(train, a.batch, rng), []
        while True:
            part = [x for _, x in zip(range(a.batch), it)]
            if len(part) < a.batch:
                break
            tabs = [augment(h, rng) for h, _ in part] + [augment(f[int(rng.integers(len(f)))], rng) for _, f in part]
            b = {k: v.to(dev) for k, v in critic.collate(tabs).items()}
            y = torch.cat([torch.ones(len(part)), torch.zeros(len(part))]).to(dev)
            with common.autocast(dev):
                s, note = model.score(b)
            w = b["new"] * ~b["pad"]
            per_note = F.binary_cross_entropy_with_logits(note.float(), y[:, None].expand_as(note), reduction="none")
            loss = F.binary_cross_entropy_with_logits(s.float(), y * 0.9 + 0.05) + 0.3 * (per_note * w).sum() / w.sum()
            for g in opt.param_groups:
                g["lr"] = g["base"] * common.schedule(step, total)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(), opt.zero_grad(set_to_none=True)
            avg.update(model)
            step += 1
            run.append(float(loss))
        v = evaluate(avg.model, val, dev)
        count.at(ep + 1)
        log(event="eval", epoch=ep + 1, loss=float(np.mean(run or [0])), **v)
        if v["auc"] >= best:
            best = v["auc"]
            common.save(log.folder / "best.pt", model={k: x.float().cpu() for k, x in avg.model.state_dict().items()},
                        config=avg.model.config, eval=v)
            misses = 0
        else:
            misses += 1
        if live.over() or live.enough(misses):
            break
    count.done(ep + 1)
    log(event="done", best=best)
    (log.folder / "result.json").write_text(json.dumps(dict(auc=best, windows=per)))


if __name__ == "__main__":
    main()

"""Training views over the prepared songs."""
import zlib
from pathlib import Path

import numpy as np
import torch

from bsgen import rhythm
from bsgen.tokens import TICKS

from .. import paths
from .prepare import chosen, index


def split_of(r):
    """"test" is only ever measured on. "val", one training song in twenty, is what training picks its best step by."""
    return "val" if r["split"] == "train" and zlib.crc32(str(r["song"]).encode()) % 20 == 0 else r["split"]


def diffs(folder=paths.DATA, split="train", min_grid=0.9, use=None):
    """One entry per difficulty. Maps the filters leave out aren't among them; the test songs are always the same."""
    folder = Path(folder)
    use = None if split == "test" else chosen(folder) if use is None else use
    out = []
    for r in index(folder):
        if split_of(r) != split or use is not None and r["id"] not in use:
            continue
        for d in r["diffs"]:
            if use is not None and d["name"] not in use[r["id"]]:
                continue
            if d["on_grid"] >= min_grid and d["n_beats"] >= 32:
                out.append(dict(d, id=r["id"], file=str(folder / "songs" / f"{r['id']}.npz"), mapper=r["mapper"], song=r["song"],
                                ranked=r["ranked"], seconds=r["seconds"]))
    return out


def hit_ticks(notes, offset):
    return np.unique(np.round((notes["beat"] - offset) * TICKS).astype(np.int64))


def hit_ticks_of(ev):
    from bsgen.tokens import NOTE
    return np.unique(ev["tick"][ev["kind"] == NOTE]).astype(np.int64)


def beat_patterns(ticks, n_beats):
    """The set of hit positions inside each beat, which is what the rhythm model predicts."""
    t = np.unique(rhythm.snap(ticks))
    t = t[(t >= 0) & (t < n_beats * TICKS)]
    out = [()] * n_beats
    beat = t // TICKS
    for b in np.unique(beat):
        out[b] = tuple(int(x) for x in t[beat == b] - b * TICKS)
    return out


class Songs(torch.utils.data.Dataset):
    """Whole songs (cut to `crop` beats when training) with the hits a human mapper chose."""

    def __init__(self, rows, vocab, train=True, crop=512, detail=True, drop=0.15):
        self.rows, self.vocab, self.train, self.crop, self.detail, self.drop = rows, vocab, train, crop, detail, drop

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        rng = np.random.default_rng() if self.train else np.random.default_rng(i)
        with np.load(r["file"]) as z:
            logmel, fps = z["logmel"], float(z["fps"])
            notes, bt = z[f"{r['name']}.notes"], z[f"{r['name']}.beat_times"]
        n, off = r["n_beats"], r["offset"]
        ticks = hit_ticks(notes, off)
        ids = self.vocab.ids(beat_patterns(ticks, n))
        first, last = int(ticks[0]) // TICKS, min(int(ticks[-1]) // TICKS + 1, n)
        lo, hi = 0, n
        if n > self.crop:
            lo = int(rng.integers(0, n - self.crop + 1)) if self.train else 0
            hi = lo + self.crop
        if self.train:
            gain = float(rng.uniform(-4, 4))
            logmel = np.maximum(logmel.astype(np.float32) + gain, -80.0)
        # beats lo..hi only, by moving the grid's start
        x = rhythm.song_frames(logmel, fps, bt, off + lo, hi - lo).astype(np.float32)
        if self.detail:
            x = np.concatenate([x, rhythm.song_detail(logmel, fps, bt, off + lo, hi - lo).astype(np.float32)], 1)
        sec = rhythm.beat_seconds(bt, off + lo, hi - lo)
        prev = np.concatenate([[self.vocab.bos if lo == 0 else ids[lo - 1]], ids[lo:hi - 1]])
        beat = np.arange(lo, hi)
        weight = ((beat >= first - 8) & (beat < last + 8)).astype(np.float32)
        nan = float("nan")
        stars, level, ratings = r["stars"], float(np.log(max(r["hps"], 0.1))), [r["tech"], r["pass_rating"]]
        if self.train:
            all_ = rng.random() < 0.1
            stars = nan if all_ or rng.random() < self.drop else stars + float(rng.normal(0, 0.15))
            level = nan if all_ or rng.random() < 0.3 else level
            ratings = [nan, nan] if all_ or rng.random() < 0.3 else ratings
        return dict(frames=x, sec=sec, prev=prev, target=ids[lo:hi], weight=weight, stars=stars, level=level, ratings=ratings)


def collate(batch):
    T = max(len(b["sec"]) for b in batch)
    P = rhythm.PER_BEAT

    def pad(k, scale=1):
        first = np.asarray(batch[0][k])
        out = np.zeros((len(batch), T * scale, *first.shape[1:]), first.dtype)
        for j, b in enumerate(batch):
            out[j, :len(b[k])] = b[k]
        return torch.from_numpy(out)
    n = np.array([len(b["sec"]) for b in batch])
    f = lambda k: torch.tensor([b[k] for b in batch], dtype=torch.float32)
    return dict(frames=pad("frames", P), sec=pad("sec"), prev=pad("prev").long(), target=pad("target").long(), weight=pad("weight"),
                stars=f("stars"), level=f("level"), ratings=f("ratings"), pad=torch.from_numpy(np.arange(T)[None] >= n[:, None]))


class BySize(torch.utils.data.Sampler):
    """Batches of songs about as long as each other, so little is spent on padding."""

    def __init__(self, rows, batch, crop, seed=0, weights=None):
        self.n = np.array([min(r["n_beats"], crop) for r in rows])
        self.batch, self.rng, self.weights = batch, np.random.default_rng(seed), weights

    def __len__(self):
        return len(self.n) // self.batch

    def __iter__(self):
        n = len(self.n)
        p = None if self.weights is None else self.weights / self.weights.sum()
        idx = self.rng.permutation(n) if p is None else self.rng.choice(n, n, p=p)
        pool = self.batch * 32
        for a in range(0, n, pool):
            part = idx[a:a + pool]
            part = part[np.argsort(self.n[part], kind="stable")]
            chunks = [part[i:i + self.batch] for i in range(0, len(part) - self.batch + 1, self.batch)]
            for k in self.rng.permutation(len(chunks)):
                yield chunks[k].tolist()

"""The critic: a small transformer that has learned to tell windows mapped by people from windows the map model wrote.

bsgen 1.5.3 writes each 32-beat window once and keeps it. Here the map model writes several and the critic keeps the one
that reads most like a person mapped it. Human and generated training windows sit on the same songs and the same hit
times, so it can only learn from the patterns, not from the rhythm.

Phrase by phrase its picks are a little closer to the human's, but whole maps came out no better, so it is off unless asked for.
"""
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from bsgen import rhythm
from bsgen.data import beat_to_sec
from bsgen.tokens import NOTE, SWING, TICKS

MAX_NOTES = 320
ANGLE = np.array([90.0, 270.0, 180.0, 0.0, 135.0, 45.0, 225.0, 315.0, np.nan])
AUDIO = rhythm.DETAIL_DIM
N_CONT = 16
MIRROR_DIR = np.array([0, 1, 3, 2, 5, 4, 7, 6, 8])


def note_table(ev, t0, end, beat_times, offset, detail, stars, mirror=False):
    """Per-note inputs for the notes in [t0, end). `detail` is rhythm.song_detail for the whole song from beat 0."""
    n = ev[(ev["kind"] == NOTE) & (ev["tick"] >= t0) & (ev["tick"] < end)][-MAX_NOTES:]
    if not len(n):
        return None
    tick = n["tick"].astype(np.int64)
    hand, cell, d = n["hand"].astype(np.int64), n["cell"].astype(np.int64), np.clip(n["dir"], 0, 8).astype(np.int64)
    sw = ev[(ev["kind"] == SWING) & (ev["tick"] >= t0 - 4 * TICKS) & (ev["tick"] < end)]
    fore, air = np.zeros(len(n), np.int64), np.zeros(len(n), np.float32)
    for h in (0, 1):
        s, i = sw[sw["hand"] == h], np.flatnonzero(hand == h)
        real = s[~s["air"]]
        if len(real) and len(i):
            j = np.clip(np.searchsorted(real["tick"], tick[i], "right") - 1, 0, len(real) - 1)
            fore[i] = 1 + real["forehand"][j]
        at = s["tick"][s["air"]]
        if len(at) and len(i):
            before = np.concatenate([[t0 - 4 * TICKS], tick[i][:-1]])
            air[i] = np.searchsorted(at, tick[i]) > np.searchsorted(at, before)
    if mirror:
        hand, cell, d = 1 - hand, cell // 4 * 4 + 3 - cell % 4, MIRROR_DIR[d]
    sec = beat_to_sec(tick / TICKS + offset, beat_times)
    x, y = (cell % 4).astype(np.float32), (cell // 4).astype(np.float32)
    c = np.zeros((len(n), N_CONT), np.float32)
    gap = lambda s, first: np.log1p(np.clip(np.diff(s, prepend=s[:1] - first), 0, 8) * 8)
    c[:, 0] = gap(sec, 1.0)
    ang = ANGLE[d]
    for h in (0, 1):
        i = np.flatnonzero(hand == h)
        if not len(i):
            continue
        c[i, 1] = gap(sec[i], 1.0)
        c[i, 2], c[i, 3] = np.diff(x[i], prepend=x[i[:1]]), np.diff(y[i], prepend=y[i[:1]])
        turn = np.nan_to_num(np.diff(ang[i], prepend=ang[i[:1]]))
        c[i, 4], c[i, 5] = np.sin(np.radians(turn)), np.cos(np.radians(turn))
        c[i, 6] = np.hypot(c[i, 2], c[i, 3]) / np.maximum(np.diff(sec[i], prepend=sec[i[:1]] - 1.0), 0.05) / 10
        o = np.flatnonzero(hand != h)
        if len(o):
            j = np.clip(np.searchsorted(tick[o], tick[i], "right") - 1, 0, len(o) - 1)
            c[i, 7], c[i, 8] = x[o[j]] - x[i], y[o[j]] - y[i]
            c[i, 9] = np.log1p(np.clip(sec[i] - sec[o[j]], 0, 8) * 8)
    c[:, 10] = air
    c[:, 11] = np.isin(tick, np.intersect1d(tick[hand == 0], tick[hand == 1]))
    c[:, 12] = stars / 10
    c[:, 13] = np.log(np.clip(np.diff(beat_to_sec(np.array([t0, t0 + TICKS]) / TICKS + offset, beat_times))[0], 0.1, 2) / 0.4)
    c[:, 14], c[:, 15] = x / 3, y / 2
    slot = np.round(tick / (TICKS // rhythm.PER_BEAT)).astype(np.int64)
    ok = (slot >= 0) & (slot < len(detail))
    au = np.zeros((len(n), AUDIO), np.float32)
    au[ok] = detail[slot[ok]]
    phase = (tick % TICKS) // 2
    return dict(hand=hand, cell=cell, dir=d, fore=fore, phase=phase, bar=(tick // TICKS) % 4, cont=c, audio=au, tick=tick)


KEYS = ("hand", "cell", "dir", "fore", "phase", "bar", "cont", "audio", "new")


def collate(tables):
    n = max(len(t["hand"]) for t in tables)
    out = {}
    for k in KEYS:
        a = np.asarray(tables[0][k])
        z = np.zeros((len(tables), n, *a.shape[1:]), a.dtype)
        for j, t in enumerate(tables):
            z[j, :len(t[k])] = t[k]
        out[k] = torch.from_numpy(z)
    out["pad"] = torch.from_numpy(np.arange(n)[None] >= np.array([len(t["hand"]) for t in tables])[:, None])
    return out


class Critic(nn.Module):
    def __init__(self, d=192, layers=5, heads=6, dropout=0.15, audio=True):
        super().__init__()
        self.config = dict(d=d, layers=layers, heads=heads, dropout=dropout, audio=audio)
        self.hand, self.cell, self.dir = nn.Embedding(2, d), nn.Embedding(24, d), nn.Embedding(18, d)
        self.fore, self.phase, self.bar = nn.Embedding(3, d), nn.Embedding(24, d), nn.Embedding(4, d)
        self.cont = nn.Sequential(nn.Linear(N_CONT, d), nn.GELU(), nn.Linear(d, d))
        self.audio = nn.Linear(AUDIO, d) if audio else None
        self.new = nn.Embedding(2, d)
        self.pos = nn.Parameter(torch.randn(MAX_NOTES, d) * 0.02)
        self.enc = nn.TransformerEncoder(nn.TransformerEncoderLayer(d, heads, 4 * d, dropout, "gelu", batch_first=True, norm_first=True),
                                         layers, enable_nested_tensor=False)
        self.norm, self.out = nn.LayerNorm(d), nn.Linear(d, 1)

    def forward(self, b):
        """Per note: how human it reads where it stands (a logit). The window's score is the mean over its new notes."""
        h = b["hand"]
        x = (self.hand(h) + self.cell(b["cell"] + 12 * h) + self.dir(b["dir"] + 9 * h) + self.fore(b["fore"]) + self.phase(b["phase"])
             + self.bar(b["bar"]) + self.cont(b["cont"]) + self.new(b["new"]) + self.pos[:h.shape[1]])
        if self.audio is not None:
            x = x + self.audio(b["audio"])
        return self.out(self.norm(self.enc(x, src_key_padding_mask=b["pad"])))[..., 0]

    def score(self, b):
        note = self(b)
        w = (b["new"] * ~b["pad"]).to(note.dtype)
        return (note * w).sum(1) / w.sum(1).clamp(min=1), note


def load(path, dev="cpu"):
    path = Path(path)
    if path.suffix == ".safetensors":
        from safetensors.torch import load_file
        ck = dict(json.loads(path.with_suffix(".json").read_text()), model=load_file(path))
    else:
        ck = torch.load(path, map_location="cpu", weights_only=False)
    m = Critic(**ck["config"])
    m.load_state_dict({k: v.float() for k, v in ck["model"].items()})
    return m.to(dev).eval()


TRAITS = ("swing_speed", "diagonals", "sideways", "dots", "top_row", "middle_row", "crossed", "doubles")
STRAY = 2.0
ENOUGH = 48  # notes before shares mean anything


def human_range(stars):
    """{trait: (low, high)} holding the middle 80% of human maps around these stars."""
    from . import analysis
    nm = analysis.norms()
    if not nm["bands"]:
        return {}
    b = int(np.clip(np.searchsorted(nm["bands"], stars, "right") - 1, 0, len(nm["bands"]) - 2))
    return {k: (q[0], q[2]) for k in TRAITS if (q := nm["metrics"].get(k, [None] * 99)[b])}


def outside(ev, beat_times, offset, limits):
    """How far a map as written so far strays out of the human range, over all traits; 1 is half the range's width in one of them."""
    n = ev[ev["kind"] == NOTE]
    if len(n) < ENOUGH or not limits:
        return 0.0
    d, x, row, hand = n["dir"], n["cell"] % 4, n["cell"] // 4, n["hand"]
    sw = ev[(ev["kind"] == SWING) & ~ev["air"]]
    speed = [30 / np.maximum(np.diff(beat_to_sec(np.unique(sw["tick"][sw["hand"] == h]) / TICKS + offset, beat_times)), 1e-3) for h in (0, 1)]
    speed = np.concatenate(speed)
    both = np.intersect1d(n["tick"][hand == 0], n["tick"][hand == 1])
    m = dict(swing_speed=float(np.percentile(speed, 95)) if len(speed) else 0.0, diagonals=np.mean((d >= 4) & (d < 8)), sideways=np.mean((d == 2) | (d == 3)),
             dots=np.mean(d == 8), top_row=np.mean(row == 2), middle_row=np.mean(row == 1), crossed=np.mean(((hand == 0) & (x >= 2)) | ((hand == 1) & (x <= 1))),
             doubles=len(both) / max(len(np.unique(n["tick"])), 1))
    far = 0.0
    for k, (lo, hi) in limits.items():
        far += min(max(lo - m[k], m[k] - hi, 0.0) / max((hi - lo) / 2, 1e-3), 2.0)
    return far


class Judge:
    """What the sampler calls to choose between the windows it drew."""

    def __init__(self, critic, logmel, fps, beat_times, offset, n_beats, stars, dev="cpu", strength=1.0):
        self.critic, self.bt, self.offset, self.stars, self.dev = critic, beat_times, offset, stars, dev
        self.detail = rhythm.song_detail(logmel, fps, beat_times, offset, n_beats).astype(np.float32)
        self.strength, self.limits = strength, human_range(stars)
        self.log = []

    @torch.no_grad()
    def rate(self, prev, windows, t0, new0, end):
        tables, at = [], []
        for i, w in enumerate(windows):
            t = note_table(np.concatenate([prev[prev["tick"] >= t0 - 4 * TICKS], w]), t0, end, self.bt, self.offset, self.detail, self.stars)
            if t is not None:
                t["new"] = (t["tick"] >= new0).astype(np.int64)
                if t["new"].any():
                    tables.append(t), at.append(i)
        out = np.full(len(windows), -9.0)
        if tables:
            b = {k: v.to(self.dev) for k, v in collate(tables).items()}
            out[at] = self.critic.score(b)[0].float().cpu().numpy()
        return out

    def __call__(self, prev, windows, t0, new0, end):
        s = self.rate(prev, windows, t0, new0, end)
        counts = np.array([np.sum(w["kind"] == NOTE) for w in windows], float)
        # a critic can like an empty-looking window for the wrong reasons; stay near what the draws agree on
        off = np.abs(np.log((counts + 1) / (np.median(counts) + 1)))
        # phrase by phrase the critic drifts to fast one-handed bursts and diagonals, so what a draft does to the whole map counts too
        so_far = prev[prev["tick"] < new0]
        stray = np.array([outside(np.concatenate([so_far, w]), self.bt, self.offset, self.limits) for w in windows])
        s = self.strength * s - 2.0 * np.maximum(off - 0.2, 0) - STRAY * stray
        self.log.append(dict(beat=new0 / TICKS, best=float(s.max()), mean=float(s.mean()), n=len(s)))
        return s

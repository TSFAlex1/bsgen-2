"""Training windows for the map model, built with the same inputs it is given when it writes a map."""
import numpy as np
import torch

from bsgen import data as D
from bsgen import pattern, tokens
from bsgen.tokens import AMOUNT_FIELDS, COND_FIELDS, CONTEXT, NOTE, TICKS, VOCAB, WALL, WINDOW

from .. import meaning
from . import sets
from .fakes import human_events

MIRROR_DIR = np.array([0, 1, 3, 2, 5, 4, 7, 6, 8])


def mirror(ev):
    """The same map in a mirror: hands swapped, columns and cuts flipped."""
    ev = ev.copy()
    hand = ev["hand"] < 2
    ev["hand"][hand] = 1 - ev["hand"][hand]
    cell = ev["cell"] >= 0
    ev["cell"][cell] = ev["cell"][cell] // 4 * 4 + 3 - ev["cell"][cell] % 4
    d = ev["dir"] >= 0
    ev["dir"][d] = MIRROR_DIR[ev["dir"][d]]
    for i in np.flatnonzero(ev["kind"] == WALL):
        x, y, w, h = tokens.shape_of(ev["shape"][i])
        ev["shape"][i] = tokens.wall_shape(4 - x - w, y, w, h)
    ev = ev[(ev["kind"] != WALL) | (ev["shape"] >= 0)]
    return ev[np.lexsort((ev["shape"], ev["cell"], ev["kind"], ev["hand"], ev["tick"]))]


def inputs(ev, r, logmel, fps, bt, b, drop=lambda what, p: False):
    """What the map model hears and knows about the song when it writes the window at beat `b` after the events before it."""
    off, t0 = r["offset"], b * TICKS
    notes = ev["tick"][ev["kind"] == NOTE]
    ov, bar = D.song_overview(logmel, fps, bt, off)
    past = ev[ev["tick"] < t0 + CONTEXT * TICKS]
    lo = None if drop("memory", 0.1) else int(notes.min()) // TICKS if (past["kind"] == NOTE).any() else None
    hits = None if drop("hits", 0.05) else sets.hit_ticks_of(ev)
    pat = (0, None) if drop("pattern", 0.15) else pattern.levels(ev)
    audio = (D.beat_mel(logmel, fps, bt, b + off), ov, D.overview_rel(bar, b), *D.memory_input(past, lo, b, logmel, fps, bt, off),
             D.hit_roll(hits, t0), pattern.roll(*pat, t0, D.HIT_SLOTS, D.SLOT_TICKS), D.tempo_roll(bt, off, t0))
    return [torch.as_tensor(np.asarray(a)) for a in audio]


class MapWindows(torch.utils.data.Dataset):
    """One item is one 16+32 beat window; training picks a fresh random place in the song every time."""

    def __init__(self, rows, mappers, edges, train=True, per_map=6, mirrored=0.3, rules=True):
        self.rules = rules  # also say which tokens would break a rule
        self.rows, self.train, self.edges, self.mirrored = rows, train, edges, mirrored
        self.names = {m: i for i, m in enumerate(mappers)}
        self.items = []
        for i, r in enumerate(rows):
            n = max(r["n_beats"] // WINDOW, 1)
            for k in range(per_map if train else min(per_map, n)):
                self.items.append((i, k, min(per_map, n)))

    def __len__(self):
        return len(self.items)

    def cond(self, r, rng):
        mapper = self.names.get(r["mapper"].strip().lower(), tokens.MAX_MAPPERS)
        c = dict(stars=r["stars"], style=None, mapper=mapper, njs=r["njs"] or None, nps=r["nps"], tech=r["tech"], acc=None,
                 objects=tokens.OBJ_WALLS * (r["walls"] > 0) + tokens.OBJ_BOMBS * (r["bombs"] > 0) + tokens.OBJ_ARCS * (r["arcs"] > 0),
                 **{"pass": r["pass_rating"]})
        amounts = D.row_amounts(dict(r, map_version=r["version"]), self.edges)
        if self.train:
            hide = rng.random() < D.ALL_DROPOUT
            for f in COND_FIELDS:
                if (hide and f != "objects") or rng.random() < D.COND_DROPOUT[f]:
                    c[f] = None
            amounts = {f: None if rng.random() < D.AMOUNT_DROPOUT else v for f, v in amounts.items()}
        c["amounts"] = {f: amounts[f] for f in AMOUNT_FIELDS}
        return c

    def __getitem__(self, j, without=()):
        i, k, of = self.items[j]
        r = self.rows[i]
        rng = np.random.default_rng() if self.train else np.random.default_rng(j)
        with np.load(r["file"]) as z:
            logmel, fps, bt = z["logmel"], float(z["fps"]), z[f"{r['name']}.beat_times"]
            ev = human_events(z, r)
        if self.rules:
            ev = meaning.in_order(ev)
        if self.train and rng.random() < self.mirrored:
            ev = mirror(ev)
        notes = ev["tick"][ev["kind"] == NOTE]
        first, last = int(notes.min()) // TICKS, int(notes.max()) // TICKS
        span = max(last - first - WINDOW // 2, 1)
        b = first - CONTEXT + (int(rng.integers(0, span)) if self.train else int(span * k / of))
        t0 = b * TICKS
        cond = self.cond(r, rng)
        if self.train and rng.random() < 0.1:
            ev_in = ev[(ev["tick"] < t0) | (ev["tick"] >= t0 + CONTEXT * TICKS)]
        else:
            ev_in = ev
        tk = tokens.encode(ev_in, t0, cond)[:D.MAX_TOKENS]
        audio = inputs(ev, r, logmel, fps, bt, b, lambda what, p: what in without or (self.train and rng.random() < p))
        mask = D.loss_mask(tk, t0)
        if not self.rules:
            return audio, torch.tensor(tk), torch.from_numpy(mask)
        return audio, torch.tensor(tk), *taught(tk, mask, tick_seconds(bt, b + CONTEXT + r["offset"]), r["njs"] or 16.0)


def tick_seconds(bt, beat):
    """Seconds one tick takes in the 32 beats from `beat` on."""
    a = int(np.clip(beat, 0, len(bt) - 2))
    z = min(a + WINDOW, len(bt) - 1)
    return float(bt[z] - bt[a]) / (z - a) / TICKS


def taught(tk, mask, sec, njs):
    """(which tokens to learn, [(place, token)] that break a rule there). What the mapper did against the rules isn't learned."""
    at, what, broke = meaning.teach([int(k) for k in tk], sec, njs)
    mask = mask.copy()
    mask[broke] = 0
    keep = mask[at] > 0 if len(at) else np.zeros(0, bool)
    return torch.from_numpy(mask), torch.from_numpy(np.stack([at[keep], what[keep]], 1))


def collate(batch):
    """(audio, tokens, mask), and with rules the tokens that break one as well: a table of places and tokens per window, filled up with -1."""
    audio = [torch.stack([b[0][i] for b in batch]) for i in range(len(batch[0][0]))]
    n = max(len(b[1]) for b in batch)
    tk, mask = torch.full((len(batch), n), VOCAB.PAD), torch.zeros(len(batch), n)
    for j, (_, t, m, *_) in enumerate(batch):
        tk[j, :len(t)], mask[j, :len(m)] = t, m
    if len(batch[0]) < 4:
        return audio, tk, mask
    bad = torch.full((len(batch), max(max(len(b[3]) for b in batch), 1), 2), -1)
    for j, b in enumerate(batch):
        bad[j, :len(b[3])] = b[3]
    return audio, tk, mask, bad

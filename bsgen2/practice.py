"""Maps to practise one thing: the song in steps, each asking for more of it than the last, with a short rest between them."""
import numpy as np

from bsgen.tokens import TICKS, VOCAB

SKILLS = dict(
    streams=dict(name="Streams", note="Steady runs, hand after hand. They start short and end up as long as half a minute."),
    crossovers=dict(name="Crossovers", note="More and more notes on the other hand's side."),
    jumps=dict(name="Wide jumps", note="Notes further and further from where the saber was."),
    angles=dict(name="Wrist angles", note="From straight cuts to diagonal and sideways ones."))
STEP = 32.0  # seconds, about, for one step
FEWEST, MOST = 3, 7
REST = 4  # beats without notes before a step begins
START = 0.25  # how hard the first step is, next to the last
STREAM = ((1, 2.5), (3, 4), (6, 6.3), (8, 8.2), (10, 10.5), (13, 14), (16, 17))  # stars, hits a second in a stream
PUSH = dict(crossovers=3.2, jumps=1.1, angles=2.6)


def steps(n_beats, seconds, first=0, last=None):
    """[(from beat, to beat, how hard from START to 1)]. They begin on every eighth beat."""
    last = n_beats if last is None else last
    n = int(np.clip(round(seconds / STEP), FEWEST, MOST))
    edges = np.round(np.linspace(first, last, n + 1) / 8).astype(int) * 8
    edges[0], edges[-1] = first, last
    edges = np.unique(edges)
    n = len(edges) - 1
    return [(int(a), int(b), float(START + (1 - START) * k / max(n - 1, 1))) for k, (a, b) in enumerate(zip(edges, edges[1:]))]


def weight(tick):
    """How much a hit matters by where in the beat it is: the beat itself most."""
    for k, every in enumerate((TICKS * 2, TICKS, TICKS // 2, TICKS // 4)):
        if tick % every == 0:
            return 4 - k
    return 0


def gap_for(stars, beat):
    """Ticks between the notes of a stream: half, quarter or eighth beats, whichever is nearest to the speed the stars ask for."""
    want = np.interp(stars, *zip(*STREAM))
    return min((TICKS // 2, TICKS // 4, TICKS // 8), key=lambda g: abs(np.log(TICKS / g / beat / want)))


def times(skill, ticks, parts, stars, beat):
    """The hits of a practice map, out of those of a usual map of these stars. `beat`: seconds."""
    ticks, out = np.unique(np.asarray(ticks, np.int64)), []
    for k, (a, b, hard) in enumerate(parts):
        here = ticks[(ticks >= a * TICKS) & (ticks < (b - (REST if k < len(parts) - 1 else 0)) * TICKS)]
        if skill == "streams":
            gap, run = gap_for(stars, beat), max(2, round(2 ** (1 + 5 * (hard - START) / (1 - START))))  # beats: 2 to 64
            lull = 4 if run >= 8 else 2
            at, end = -(-int(here[0]) // (TICKS * 2)) * 2 if len(here) else a, (here[-1] // TICKS if len(here) else a)
            while at + 2 <= end:
                to = min(at + run, end)
                out += list(range(at * TICKS, to * TICKS + 1, gap))
                rest = here[(here > (to + 1) * TICKS - 1) & (here < (to + lull) * TICKS)]
                out += [int(t) for t in rest if weight(t) >= 3]  # only on beats, to catch one's breath
                at = to + lull
            continue
        keep = np.interp(hard, (START, 1), (0.55, 1.0))
        for s in range(a, b, 8):  # the weakest places in the beat go first, in every eight beats
            some = here[(here >= s * TICKS) & (here < (s + 8) * TICKS)]
            if len(some):
                order = sorted(range(len(some)), key=lambda i: (-weight(some[i]), i))
                out += [int(some[i]) for i in order[:max(2, round(keep * len(some)))]]
    return np.unique(np.array(out, np.int64)) if out else ticks


def leaning(skill):
    """109 x 108 for the right hand at full strength."""
    cell, cut = np.arange(108) // 9, np.arange(108) % 9
    lane, row = cell % 4, cell // 4
    out = np.zeros((109, 108))
    if skill == "crossovers":
        out += np.where(lane == 0, 1.0, np.where(lane == 1, 0.8, 0.0))
    elif skill == "angles":
        out += np.where((cut == 2) | (cut == 3), 1.0, np.where((cut >= 4) & (cut < 8), 0.7, np.where(cut == 8, -1.0, 0.0)))
    elif skill == "jumps":
        far = np.hypot(lane[:, None] - lane[None], row[:, None] - row[None])
        out[:108] = np.clip(far - 1, -1, 2)
    return out * PUSH.get(skill, 0)


def hook(skill, parts):
    """For the sampler: pushes towards the skill, harder from step to step."""
    import torch

    from . import style
    if skill not in PUSH:
        return None
    right = leaning(skill)
    back = np.r_[style.MIRROR, 108]
    bias = [torch.from_numpy(x.astype(np.float32)) for x in (right[back][:, style.MIRROR], right)]
    edges, hard = np.array([a for a, _, _ in parts]) * TICKS, [h for _, _, h in parts]
    start = (VOCAB.note0, VOCAB.note0 + 108)

    def push(lg, rules):
        for i, r in enumerate(rules):
            h = r.need_note
            if h is not None and r.tick is not None:
                much = hard[max(int(np.searchsorted(edges, r.tick, "right")) - 1, 0)]
                lg[i, start[h]:start[h] + 108] += (bias[h][int(r.prev_note[h])] * ((much - START) / (1 - START))).to(lg.device)
    return push


def said(skill, parts, grid_times):
    at = lambda b: round(float(grid_times[min(b, len(grid_times) - 1)]), 1)
    return [dict(start=at(a), end=at(b), hard=round(h, 2)) for a, b, h in parts]

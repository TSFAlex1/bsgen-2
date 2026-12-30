"""What bombs mean, the banned patterns, and that both the sampler and training keep to them."""
import numpy as np
import pytest
import torch

from bsgen import data as D
from bsgen import sample, tokens
from bsgen.beatmap import ARC_DTYPE, BOMB_DTYPE, CHAIN_DTYPE, NOTE_DTYPE, WALL_DTYPE
from bsgen.tokens import BOMB, NOTE, SWING, TICKS, VOCAB
from bsgen2 import meaning


def notes_of(rows):
    """(beat, hand, line, layer, cut) at 120 BPM"""
    x = np.zeros(len(rows), NOTE_DTYPE)
    for i, (b, h, line, layer, cut) in enumerate(rows):
        x[i] = (b, b / 2, line, layer, h, cut, 0)
    return x


def bombs_of(rows):
    x = np.zeros(len(rows), BOMB_DTYPE)
    for i, (b, line, layer) in enumerate(rows):
        x[i] = (b, b / 2, line, layer)
    return x


DOWN, UP = 1, 0
FLOW = [(b, 1, 2, 2 * (b % 2), UP if b % 2 else DOWN) for b in range(8)]
RESET = [(0, 1, 2, 0, DOWN), (2, 1, 2, 0, DOWN), (3, 1, 2, 2, UP), (4, 1, 2, 0, DOWN)]


def test_cue():
    assert meaning.cue([2, 3], 1, True) == 2 and meaning.cue([0, 1], 0, True) == 2
    assert meaning.cue([0, 1], 1, True) == 0, "the other hand's bombs"
    assert meaning.cue([10, 11], 1, True) == 0 and meaning.cue([10, 11], 1, False) == 2, "the row the saber rests in"
    assert meaning.cue([2], 1, True, {2}) == 1 and meaning.cue([3], 1, True, {2}) == 0


def test_surprise_and_shown_resets():
    none = bombs_of([])
    assert not meaning.surprises(notes_of(FLOW), none)
    assert len(meaning.surprises(notes_of(RESET), none)) == 1
    assert not meaning.surprises(notes_of(RESET), bombs_of([(1, 2, 0), (1, 3, 0)]))
    late = [(b * 4, *r) for b, *r in RESET[:2]]
    assert not meaning.surprises(notes_of(late), none), "four seconds later it surprises nobody"
    f, n = meaning.faults(notes_of(FLOW), bombs_of([(0.5, 2, 0), (0.5, 3, 0)]))
    assert n == 8 and len(f["ignored"]) == 1 and not f["surprise"]


def test_banned_patterns_are_found():
    clap = notes_of([(0, 0, 1, 0, 3), (0, 1, 2, 0, 2), (4, 0, 1, 0, DOWN), (4, 1, 2, 0, DOWN)])
    f, _ = meaning.faults(clap, bombs_of([]))
    assert f["crossing"] == [0.0]
    f, _ = meaning.faults(notes_of([(0, 1, 2, 0, DOWN), (0, 1, 3, 0, 3), (4, 1, 2, 0, DOWN)]), bombs_of([]))
    assert f["split"]
    f, _ = meaning.faults(notes_of([(0, 0, 1, 1, DOWN), (0.3, 1, 1, 1, DOWN), (4, 0, 1, 0, DOWN)]), bombs_of([]))
    assert f["hidden"]


@pytest.mark.parametrize("bombs_ok", [True, False])
def test_settle(bombs_ok):
    notes = notes_of(RESET + [(6, 1, 2, 2, UP), (7, 1, 2, 0, DOWN)])
    empty = (np.zeros(0, WALL_DTYPE), np.zeros(0, ARC_DTYPE), np.zeros(0, CHAIN_DTYPE))
    n, b, arcs, chains, did = meaning.settle(notes, bombs_of([(6.5, 2, 2), (6.5, 3, 2)]), *empty, lambda x: np.asarray(x) / 2, bombs_ok=bombs_ok)
    n["time"], b["time"] = n["beat"] / 2, b["beat"] / 2
    assert not any(meaning.faults(n, b)[0][k] for k in ("surprise", "ignored")) and len(did) == 2
    assert n.dtype == NOTE_DTYPE and b.dtype == BOMB_DTYPE
    assert len(n) == (6 if bombs_ok else 5) and len(b) == (2 if bombs_ok else 0)


def test_settle_takes_the_arc_along():
    arcs = np.zeros(1, ARC_DTYPE)
    arcs["beat"], arcs["tail_beat"], arcs["color"], arcs["line"], arcs["tail_line"], arcs["tail_layer"] = 2, 3, 1, 2, 2, 2
    n, _, arcs, _, _ = meaning.settle(notes_of(RESET), bombs_of([]), np.zeros(0, WALL_DTYPE), arcs, np.zeros(0, CHAIN_DTYPE), lambda x: np.asarray(x) / 2, bombs_ok=False)
    assert len(n) == 3 and not len(arcs)


def events(rows):
    """(tick, kind, hand, forehand, air, cell, dir)"""
    ev = np.zeros(len(rows), tokens.EVENT_DTYPE)
    for i, (t, k, h, f, a, c, d) in enumerate(rows):
        ev[i]["tick"], ev[i]["kind"], ev[i]["hand"], ev[i]["forehand"], ev[i]["air"], ev[i]["cell"], ev[i]["dir"] = t, k, h, f, a, c, d
    return ev


def test_reset_goes_after_its_bombs():
    ev = events([(0, SWING, 1, 1, 0, -1, -1), (0, NOTE, 1, 0, 0, 2, 1), (24, SWING, 1, 0, 1, -1, -1), (32, BOMB, 2, 0, 0, 2, -1), (32, BOMB, 2, 0, 0, 3, -1),
                 (48, SWING, 1, 1, 0, -1, -1), (48, NOTE, 1, 0, 0, 2, 1)])
    out = meaning.in_order(ev)
    air = out["tick"][(out["kind"] == SWING) & out["air"]]
    assert len(out) == len(ev) and 32 < air[0] < 48


def run(*ks):
    s = meaning.Hands()
    for k in ks:
        s.push(k)
    return s


T, SW, N, B = lambda t: VOCAB.time0 + t, VOCAB.swing, VOCAB.note, VOCAB.bomb


def test_banned_tokens():
    sec = 0.5 / TICKS
    after_down = [T(0), SW(1, 1, 0), N(1, 2, 1)]
    bad = meaning.banned(run(*after_down, T(24)), sec)
    assert SW(1, 0, 1) in bad and SW(1, 1, 0) in bad and SW(1, 0, 0) not in bad
    shown = meaning.banned(run(*after_down, T(12), B(2), B(3), T(24)), sec)
    assert SW(1, 0, 1) not in shown and SW(1, 0, 0) in shown
    done = meaning.banned(run(*after_down, T(12), B(2), B(3), T(18), SW(1, 0, 1), T(24)), sec)
    assert not done
    assert SW(1, 0, 1) not in meaning.banned(run(*after_down, T(TICKS * 5)), sec), "after a long pause"
    pair = meaning.banned(run(T(0), SW(0, 1, 0), N(0, 1, 3), SW(1, 1, 0)), sec)
    assert N(1, 2, 2) in pair and N(1, 2, 1) not in pair


class Noise:
    """Stands in for the map model: likes bombs and resets, and has no idea what they mean."""

    def __init__(self, seed):
        self.gen = torch.Generator().manual_seed(seed)
        self.tok = torch.nn.Embedding(VOCAB.size, 1)
        self.dec_pos = torch.zeros(1500, 1)

    def encode(self, *a):
        return torch.zeros(1, 4, 1)

    def decode_step(self, memory, step, cache):
        cache["len"] = cache.get("len", 0) + step.shape[1]
        lg = 1.5 * torch.randn(len(step), VOCAB.size, generator=self.gen)
        lg[:, VOCAB.bomb0:VOCAB.wall0] += 2.0
        lg[:, VOCAB.swing0 + 1:VOCAB.note0:2] += 2.0
        return lg


@pytest.mark.parametrize("native", [True, False])
def test_sampler_keeps_to_the_bombs(native):
    if native and sample.NATIVE is None:
        pytest.skip("not built here")
    make = sample.native_rules if native else sample.Rules
    ev = events([(0, SWING, 0, 1, 0, -1, -1), (0, NOTE, 0, 0, 0, 1, 1), (0, SWING, 1, 1, 0, -1, -1), (0, NOTE, 1, 0, 0, 2, 1)])
    times = [int(t) for t in range(0, 40 * TICKS, TICKS)]
    old = {}
    for strict in (None, meaning.Strict(0.5 / TICKS)):
        surprise = ignored = resets = 0
        for seed in range(4):
            r = make(ev, 40 * TICKS, True, sample.OBJ_BOMBS, 16, 0, 0.0, 0.0, None, 0.0, times, 1, 1, 1, False, 1, 1, 1)
            r.begin(0, 16 * TICKS - 1)
            prefix = tokens.encode(ev, 0, {}, beats=D.CONTEXT)[:-1]
            model = Noise(seed)
            got, _ = sample.sample_window(model, [np.zeros(1, np.float32)], [prefix, prefix], [1.0], [r], 1.0, 1.0, 1.0, "cpu",
                                          gen=torch.Generator().manual_seed(seed), rng=np.random.default_rng(seed), strict=strict)
            s = meaning.Hands()
            for k in prefix + got[0]:
                h = (k - VOCAB.swing0) // 4
                if VOCAB.swing0 <= k < VOCAB.note0 and s.face[h] is not None and s.cut[h] is not None and s.cut[h] > 0 and not s.done[h]:
                    air, f = (k - VOCAB.swing0) % 2, bool((k - VOCAB.swing0) // 2 % 2)
                    resets += air
                    surprise += (air or f == s.face[h]) and not s.cue(h) and (s.tick - s.cut[h]) < 4 * TICKS
                    ignored += not air and f != s.face[h] and s.cue(h) == 2
                s.push(k)
        old[strict is not None] = (surprise, ignored, resets)
    print(old)
    assert old[False][0] > 5
    assert old[True][:2] == (0, 0) and old[True][2] > 3


def test_rule_loss_only_counts_what_is_forbidden():
    from bsgen2.train import map as train_map
    lg = torch.zeros(1, 3, 10)
    lg[0, 1, 4] = 6.0
    bad = torch.tensor([[[2, 4], [2, 5], [-1, -1]]])
    pen, chance = train_map.broken(lg.requires_grad_(), bad)
    assert pen[0, 0] == 0 and pen[0, 2] == 0 and chance[0, 1] > 0.97
    assert float(pen.detach()[0, 1]) == pytest.approx(-np.log(1 - float(chance[0, 1])), rel=1e-3)
    pen.sum().backward()
    assert lg.grad[0, 1, 4] > 0 and lg.grad[0, 1, 7] < 0, "pushed down, and what is allowed up"
    pen, chance = train_map.broken(torch.zeros(1, 3, 10), torch.full((1, 1, 2), -1))
    assert not pen.any() and not chance.any()


def test_mapper_mistakes_are_not_learned():
    from bsgen2.data import windows
    ks = [T(0), SW(1, 1, 0), N(1, 2, 1), T(TICKS), SW(1, 1, 0), N(1, 2, 1), T(2 * TICKS), SW(1, 0, 0), N(1, 10, 0)]
    mask, bad = windows.taught(np.array(ks), np.ones(len(ks), np.float32), 0.5 / TICKS, 16.0)
    assert mask.tolist() == [1, 1, 1, 1, 0, 1, 1, 1, 1]
    assert [4, SW(1, 1, 0)] not in bad.tolist() and [7, SW(1, 0, 1)] in bad.tolist()
    audio = [torch.zeros(1)]
    got = windows.collate([(audio, torch.tensor(ks), mask, bad), (audio, torch.tensor(ks[:3]), mask[:3], bad[:0])])
    assert got[3].shape[0] == 2 and (got[3][1] == -1).all()


def test_playtester_forgives_resets_that_bombs_show():
    from bsgen2 import playtest
    n, b = notes_of(RESET), bombs_of([(1, 2, 0), (1, 3, 0)])
    assert playtest.rates(n, b)["shown_reset"] and not playtest.rates(n, b)["reset"]
    assert playtest.rates(n, b[:0])["reset"] and playtest.rates(notes_of(FLOW), bombs_of([(0.5, 2, 0), (0.5, 3, 0)]))["ignored"]

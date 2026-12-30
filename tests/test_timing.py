"""The tempo to three decimals."""
import numpy as np
import pytest

from bsgen import timing

FPS = 86.1328125


def beats(bpm, first=0.31, seconds=200, jitter=0.0, seed=0):
    """What the beat model gives for a click track, with some beats missing and some sounds between them."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * FPS)) / FPS
    at = np.arange(first, seconds, 60 / bpm)
    act = np.zeros(len(t))
    for x in at[rng.random(len(at)) > 0.15]:
        x += jitter * rng.standard_normal()
        i = slice(max(int((x - 0.1) * FPS), 0), int((x + 0.1) * FPS))
        act[i] = np.maximum(act[i], 0.9 * np.exp(-0.5 * ((t[i] - x) / 0.012) ** 2))
    return np.maximum(act, 0.03 * rng.random(len(t))).astype(np.float32)


@pytest.mark.parametrize("bpm", [128, 174, 97.5, 142.857, 133.33, 200.1])
def test_exact(bpm):
    act = beats(bpm, jitter=0.004)
    got, first, sure = timing.exact(act, FPS, bpm * 1.0001, 0.33)
    assert got == pytest.approx(bpm, abs=0.0015) and sure < 0.01
    assert (got == bpm) if bpm % 0.5 == 0 else True
    off = (first - 0.31 + 30 / bpm) % (60 / bpm) - 30 / bpm
    assert abs(off) < 0.004


def test_stays_off_a_round_number_that_drifts():
    got, _, _ = timing.exact(beats(128.07), FPS, 128.06, 0.31)
    assert got == pytest.approx(128.07, abs=0.002)


def test_few_beats_change_nothing():
    assert timing.exact(np.zeros(300, np.float32), FPS, 120.0, 0.1)[:2] == (120.0, 0.1)


def test_whole_search_finds_it():
    bpm, first, _ = timing.fit_grid(beats(151.25, seconds=90), FPS)
    r = min((0.5, 1, 2), key=lambda m: abs(np.log(bpm * m / 151.25)))
    assert timing.exact(beats(151.25, seconds=90), FPS, bpm * r, first)[0] == pytest.approx(151.25, abs=0.003)

"""The tempo is checked against the sounds of the whole song."""
import numpy as np
import pytest


@pytest.fixture
def dense(monkeypatch):
    """A fast song of four steps a beat at 181.75 BPM, with sounds left out and off by a few milliseconds."""
    from bsgen import rhythm, timing
    rng, fps, bpm, first = np.random.default_rng(1), 86.1328125, 181.75, 0.04
    steps = np.arange(0.0, 180.0, 60 / bpm / 4) + first
    acc = np.sort(steps[rng.random(len(steps)) < 0.5] + 0)
    acc = acc + rng.normal(0, 0.006, len(acc))
    act = np.full(int(181 * fps), 0.02, np.float32)
    for k, t in enumerate(steps):
        act[int(round(t * fps))] = 0.9 if k % 4 == 0 else 0.1
    monkeypatch.setattr(rhythm, "accents", lambda m, f, strength=False: (acc, np.ones(len(acc))) if strength else acc)
    monkeypatch.setattr(timing, "octave_class", lambda trees, x: 1)
    return act, fps, acc


def test_a_wrong_tempo_is_noticed_and_put_right(dense):
    from bsgen import timing
    act, fps, _ = dense
    (_, bpm, first, *_), = timing.second_look(act, None, fps, [(0.0, 132.007, 0.03, 66.005, 0.03)], None)
    assert bpm == 181.75 and abs(first - 0.04) < 0.012


@pytest.mark.parametrize("bpm", [181.75, 363.5, 90.875, 121.167, 242.333])
def test_a_tempo_the_sounds_agree_with_is_left_alone(dense, bpm):
    from bsgen import timing
    act, fps, _ = dense
    assert timing.second_look(act, None, fps, [(0.0, bpm, 0.04, bpm / 2, 0.04)], None) is None


def test_a_song_without_a_steady_pulse_is_left_alone(dense, monkeypatch):
    from bsgen import rhythm, timing
    act, fps, acc = dense
    loose = np.sort(np.random.default_rng(2).uniform(0, 180, len(acc)))
    for few in (loose, acc[:20]):
        monkeypatch.setattr(rhythm, "accents", lambda m, f, strength=False: (few, np.ones(len(few))))
        assert timing.second_look(act, None, fps, [(0.0, 132.007, 0.03, 66.005, 0.03)], None) is None

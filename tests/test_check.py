import json

import numpy as np

from bsgen import hub
from bsgen2 import check


def test_verdict_needs_a_clear_gain_on_enough_songs():
    old = np.random.default_rng(0).normal(1, 0.1, 40)
    say = lambda new, n=40: check.verdict("m", old[:n], new[:n])["verdict"]
    assert say(old - 0.05) == "better" and say(old + 0.05) == "worse"
    assert say(old + np.tile([0.1, -0.1], 20)) == "same"
    assert say(old - 1, 5) == "unsure"


def test_a_trained_model_is_used_only_after_it_passed(tmp_path, monkeypatch):
    monkeypatch.setenv("BSGEN2_HOME", str(tmp_path))
    monkeypatch.setattr(hub, "SHIPPED", tmp_path / "none")
    best = hub.trained("map")
    best.parent.mkdir(parents=True)
    best.write_bytes(b"one")
    write = lambda v: best.with_name("check.json").write_text(json.dumps(dict(verdict=v, stamp=hub.stamp(best))))
    assert hub.pick("map") is None
    write("same")
    assert hub.pick("map") is None
    write("better")
    assert hub.pick("map") == best
    best.write_bytes(b"another")  # trained again since
    assert hub.pick("map") is None
    monkeypatch.setenv("BSGEN2_MAP", "trained")
    assert hub.pick("map") == best


def test_a_map_that_strays_from_human_habits_is_marked_down():
    from bsgen.tokens import EVENT_DTYPE, NOTE, SWING, TICKS
    from bsgen2 import critic
    beat_times = np.arange(400) * 0.5

    def song(step):
        ev = np.zeros(2 * 80, EVENT_DTYPE)
        for k in range(80):
            for j, kind in enumerate((SWING, NOTE)):
                e = ev[2 * k + j]
                e["tick"], e["kind"], e["hand"], e["cell"], e["dir"] = k * step, kind, k % 2, 1 + k % 2, k // 2 % 2
        return ev
    limits = dict(swing_speed=(20.0, 160.0))
    assert critic.outside(song(TICKS), beat_times, 0.0, limits) == 0
    assert critic.outside(song(TICKS // 8), beat_times, 0.0, limits) > 1
    assert critic.outside(song(TICKS // 8)[:20], beat_times, 0.0, limits) == 0  # too short to tell

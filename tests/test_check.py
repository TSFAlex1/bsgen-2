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


def test_songs_to_choose_by_are_not_the_ones_to_judge_by(monkeypatch):
    from bsgen2.data import sets
    rows = {"test": [dict(song=f"new {i}", stars=5, n_beats=100) for i in range(80)], "val": [dict(song=f"old {i}", stars=5, n_beats=100) for i in range(30)]}
    monkeypatch.setattr(sets, "diffs", lambda data, split: rows[split])
    choose, judge = ({r["song"] for r in check.songs_for(None, 60, split=s)} for s in (check.CHOOSING, check.VERDICT))
    assert not choose & judge and all(s.startswith("new") for s in choose | judge) and min(len(choose), len(judge)) > 25
    rows["test"] = rows["test"][:4]
    assert len(check.songs_for(None, 60)) > 25  # too few new songs, so the others help out


def test_breaking_fewer_rules_can_win():
    rng = np.random.default_rng(0)
    old = rng.normal(1, 0.1, 60)
    level = check.verdict("m", old, old + np.tile([0.02, -0.02], 30))
    assert level["verdict"] == "same"
    many, few = rng.normal(9, 2, 60), rng.normal(3, 1, 60)
    got = check.with_rules(level, many, few)
    assert got["verdict"] == "better" and got["by"] == "rules" and got["rules"]["new"] < got["rules"]["old"]
    assert check.with_rules(level, many, many)["verdict"] == "same"
    won = check.verdict("m", old, old - 0.1)
    assert won["verdict"] == "better" and check.with_rules(won, few, many)["verdict"] == "same"
    lost = check.verdict("m", old, old + 0.1)
    assert check.with_rules(lost, many, few)["verdict"] == "worse"


def test_writing_the_average_does_not_win():
    rng = np.random.default_rng(0)
    draw = lambda: {k: float(rng.normal(0, check.SPREAD[k])) for k in check.SPREAD}
    flat = {k: 0.0 for k in check.SPREAD}
    alike = np.mean([check.apart(draw(), [draw() for _ in range(4)]) for _ in range(300)])
    average = np.mean([check.apart(draw(), [flat] * 4) for _ in range(300)])
    assert alike < average

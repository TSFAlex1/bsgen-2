import json

import numpy as np

from bsgen import hub
from bsgen2 import check


def test_verdict_needs_a_clear_gain_on_enough_songs():
    old = np.random.default_rng(0).normal(1, 0.1, 40)
    say = lambda *news: check.verdict([("m", old, new) for new in news])["verdict"]
    wobble = old + np.tile([0.1, -0.1], 20)
    assert say(old - 0.05) == "better" and say(old + 0.05) == "worse" and say(wobble) == "same"
    assert say(old - 0.05, wobble) == "better"
    assert say(old - 0.05, old + 0.05) == "worse"  # it only fooled the critic
    assert say(wobble, old - 0.05) == "same"
    assert check.verdict([("m", old[:5], old[:5] - 1)])["verdict"] == "unsure"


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

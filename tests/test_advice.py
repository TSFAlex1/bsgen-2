"""How many more tries a model gets recommended."""
import json

import pytest
from fastapi.testclient import TestClient

from bsgen import hub
from bsgen2 import advice, paths, server

paths.ensure()
web = TestClient(server.app)


def got(ahead, width, word="same"):
    return dict(verdict=word, songs=60, change=dict(mean=-ahead, low=-ahead - width, high=-ahead + width))


def test_the_closer_it_came_the_fewer_tries():
    n = [advice.retries(got(a, 1.0), maps=5000)["tries"] for a in (0.95, 0.8, 0.7, 0.6, 0.52)]
    assert n == sorted(n) and n[0] == 1 and n[-1] > 2 and max(n) <= advice.MOST


def test_a_model_that_is_not_ahead_gets_one_and_a_better_idea():
    for word, a in (("worse", -2.0), ("same", -0.1)):
        r = advice.retries(got(a, 1.0, word), maps=500)
        assert r["tries"] == 1 and r["tip"] == "maps" and r["near"] == 0
    assert advice.retries(got(0.1, 1.0), maps=9000)["tip"] == "longer"
    assert advice.retries(dict(verdict="unsure", songs=3))["tries"] == 0
    assert advice.retries(dict(verdict="better")) is None and advice.retries(None) is None


def test_many_tries_that_led_nowhere_lower_the_advice():
    assert advice.retries(got(0.46, 1.0), gone=4)["tries"] < advice.retries(got(0.46, 1.0))["tries"]


@pytest.fixture
def lost(monkeypatch):
    p = hub.trained("rhythm")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")
    p.with_name("check.json").write_text(json.dumps(dict(got(0.7, 1.0), closer=2.0, stamp=hub.stamp(p))))
    monkeypatch.setattr(server, "train", {})
    yield
    p.with_name("check.json").unlink()
    p.unlink()


def test_the_page_recommends_and_starts_them(lost, monkeypatch):
    from bsgen2.data import prepare
    r = web.get("/api/train").json()["results"]["rhythm"]["retry"]
    assert r["tries"] == 2 and r["why"] == "close"
    assert web.post("/api/train-more", json=dict(tries=dict(rhythm=2))).status_code == 400  # no maps to learn from
    monkeypatch.setattr(prepare, "index", lambda *a: [dict(id="1")])
    sent = []
    monkeypatch.setattr(server, "set_going", lambda *a, **k: sent.append(a))
    assert web.post("/api/train-more", json=dict(tries=dict(rhythm=2, critic=1), options=dict(rhythm=dict(minutes=5, resume=True)))).status_code == 200
    steps, options, rules = sent[0]
    assert steps == ["rhythm", "rhythm"] and options["rhythm"] == dict(minutes=5) and rules["enough"] and rules["goes"] == 0
    assert web.post("/api/train-more", json=dict(tries=dict(rhythm=0))).status_code == 400

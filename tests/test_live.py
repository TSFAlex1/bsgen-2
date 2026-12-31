"""Changing a training run while it goes on, and the rules that say when it stops."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from bsgen import hub
from bsgen2 import live, paths, server

paths.ensure()
web = TestClient(server.app)
TIMED = [dict(key="minutes", label="Minutes", default=60, min=1, max=100)]


class Step:
    pid = 0  # no process of its own
    """A step that runs until the test lets it end."""
    def __init__(self): self.code = None
    def poll(self): return self.code
    def kill(self): self.code = self.code or 1
    terminate = kill

    def wait(self, timeout=None):
        end = time.time() + min(timeout or 9, 0.02 if timeout == 1 else 9)
        while self.code is None:
            if time.time() > end:
                raise server.subprocess.TimeoutExpired("step", timeout)
            time.sleep(0.002)
        return self.code


@pytest.fixture
def run(monkeypatch):
    ran, given_ = [], []

    def launch(s, given):
        ran.append(s["id"])
        given_.append(dict(given))
        server.train.update(proc=Step(), step=s["id"], began=time.time())
    monkeypatch.setattr(server, "STEPS", [dict(id=i, name=i, module="this", note="", ends=i != "check", options=TIMED if i in ("rhythm", "map", "phrases") else [])
                                          for i in ("data", "rhythm", "map", "phrases", "check")])
    monkeypatch.setattr(server, "launch", launch)
    monkeypatch.setattr(server, "train", {})
    monkeypatch.setattr(server.pace, "estimate", lambda *a, **k: 60)
    verdicts = {}
    monkeypatch.setattr(hub, "checked", lambda kind: verdicts.get(kind) and dict(verdict=verdicts[kind]))

    class Run:
        looks = given_

        def start(self, **k): assert web.post("/api/train-all", json=k).status_code == 200; return self
        def at(self, n): until(lambda: len(ran) >= n and server.train["proc"].code is None); assert len(ran) == n; return ran[-1]
        def end(self, code=0): server.train["proc"].code = code
        def say(self, **k): return web.post("/api/train-live", json=dict(dict(at=len(server.train["auto"]["done"])), **k)).status_code
        def over(self): until(lambda: not server.auto_running()); return server.train["auto"]
    r = Run()
    r.ran, r.verdicts = ran, verdicts
    yield r
    web.post("/api/train-stop")


def until(ok):
    for _ in range(1500):
        if ok():
            return
        time.sleep(0.004)
    raise AssertionError("that never happened")


def asked():
    return json.loads((paths.RUNS / "ask.json").read_text())


def test_what_comes_next_can_be_switched(run):
    run.start(skip=["check"])
    run.at(1)
    assert run.say(then="again") == 400  # getting maps isn't something to do twice
    run.end(), run.at(2)
    assert [run.say(then=x) for x in ("again", "stop", "again")] == [200] * 3
    run.end()
    assert run.at(3) == "rhythm" and server.train["auto"]["then"] == "on"
    run.end()
    assert run.at(4) == "map" and run.say(then="stop") == 200
    run.end()
    a = run.over()
    assert run.ran == ["data", "rhythm", "rhythm", "map"] and a["state"] == "done" and a["ended_by"] == "you"


def test_a_change_meant_for_one_step_does_not_hit_the_next(run):
    run.start()
    run.at(1), run.end(), run.at(2)
    assert run.say(at=0, then="stop") == 409 and run.say(at=0, next=True) == 409 and run.say(at=0, finish=True) == 409
    assert server.train["auto"]["then"] == "on" and server.train["auto"]["ending"] is None


def test_the_step_is_told_to_pause_take_longer_and_finish(run):
    run.start(skip=["data"], rules=dict(patience=3))
    run.at(1)
    assert asked() == dict(pause=False, finish=False, more=0, patience=3)
    assert run.say(more=15) == run.say(more=60) == run.say(pause=True) == run.say(finish=True) == run.say(rules=dict(patience=5)) == 200
    assert asked() == dict(pause=True, finish=True, more=75, patience=5)
    run.end()
    time.sleep(0.1)
    assert len(run.ran) == 1 and run.say(more=5) == 400  # paused between two steps
    run.say(pause=False)
    assert run.at(2) == "map" and asked() == dict(pause=False, finish=False, more=0, patience=5)


def test_steps_can_be_left_out_put_back_and_skipped(run):
    run.start()
    run.at(1)
    run.say(leave=1), run.say(leave=3), run.say(leave=4), run.say(leave=3, out=False)
    assert run.say(leave=0) == 200 and server.train["auto"]["skips"] == [1, 4]
    run.end()
    assert run.at(2) == "map" and run.say(next=True) == 200
    assert run.at(3) == "phrases"
    run.end()
    a = run.over()
    assert run.ran == ["data", "map", "phrases"] and a["skips"] == [1, 4, 2] and not a["missed"] and a["state"] == "done"


def test_extra_goes_can_be_changed_on_the_way(run):
    run.verdicts.update(rhythm="same", map="better")
    run.start(skip=["data", "check"], rules=dict(goes=0))
    for n in (1, 2, 3):
        run.at(n)
        if n == 3:
            run.say(rules=dict(goes=2))
        run.end()
    assert run.at(4) == "rhythm"
    run.say(rules=dict(goes=1)), run.end()
    assert run.over()["go"] == 1 and len(run.ran) == 4


def test_a_model_that_won_is_left_alone(run):
    run.start(skip=["data", "check"], rules=dict(enough=True))
    run.at(1), run.end(), run.at(2)
    run.verdicts["map"] = "better"
    run.end()
    a = run.over()
    assert run.ran == ["rhythm", "map"] and a["steps"] == a["done"] == ["rhythm", "map", "phrases"] and a["skips"] == [2]


def test_when_the_time_is_up_the_step_ends_and_nothing_follows(run):
    run.start(skip=["data"])
    run.at(1)
    server.train["auto"]["began"] -= 7300
    assert run.say(rules=dict(hours=2)) == 200
    until(lambda: asked()["finish"])
    assert server.train["auto"]["ending"] == "time"
    run.end()
    assert run.over()["ended_by"] == "time" and run.ran == ["rhythm"]


@pytest.mark.parametrize("rule, ran, state", [("stop", 1, "failed"), ("retry", 2, "failed"), ("skip", 2, "done")])
def test_what_a_failed_step_does(run, rule, ran, state):
    run.start(skip=["data", "map", "check"], rules=dict(failed=rule))
    for n in range(1, ran + 1):
        run.at(n), run.end(1 if run.ran[-1] == "rhythm" else 0)
    a = run.over()
    assert len(run.ran) == ran and a["state"] == state and a["missed"] == ([0] if rule == "skip" else [])


def test_changing_the_plan_never_makes_luck_count_for_more(run):
    run.verdicts.update(rhythm="same", map="same")
    run.start(skip=["data", "check"], rules=dict(goes=0))
    for n in range(1, 10):
        run.at(n)
        run.say(rules=dict(goes=n % 4 + n // 2)), run.say(then="again" if n % 2 else "on")
        run.end()
    run.at(10)
    a = server.train["auto"]
    assert all(0 < x < 1 for x in a["spent"].values()) and all(g["looks"] >= 1 for g in run.looks)
    assert sum(1 / g["looks"] for g, i in zip(run.looks, run.ran) if i == "rhythm") == pytest.approx(a["spent"]["rhythm"], abs=1e-3)


@pytest.mark.parametrize("bad", [dict(hours=float("nan")), dict(goes="x"), dict(failed="explode"), dict(patience=None), dict(goes=1e400)])
def test_odd_rules_are_put_right(bad):
    r = server.rules_of(bad)
    json.dumps(r, allow_nan=False)
    assert 0 <= r["goes"] <= server.MOST_GOES and r["failed"] == "stop" and r["hours"] == 0


@pytest.fixture
def told(tmp_path, monkeypatch):
    p = tmp_path / "ask.json"
    monkeypatch.setenv("BSGEN2_ASK", str(p))
    monkeypatch.setattr(live, "_seen", dict(at=-9.0, said={}))

    def say(**k):
        p.write_text(json.dumps(k))
        live._seen["at"] = -9.0
    return say


def test_a_clock_leaves_out_pauses_and_can_be_given_more(told, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(live.time, "time", lambda: now[0])

    def sleep(s):
        now[0] += 600
        told(pause=False)
    monkeypatch.setattr(live.time, "sleep", sleep)
    c, third = live.Clock(10), live.Clock(4, share=3)
    now[0] += 300
    assert c.part() == pytest.approx(0.5)
    told(pause=True)
    assert c.part() == pytest.approx(0.5)  # ten minutes of pause don't count
    told(more=30)
    assert c.part() == pytest.approx(5 / 40) and third.minutes == pytest.approx(14)
    told(finish=True)
    assert c.part() == 1 and live.over()
    told(patience=3)
    assert not live.enough(2) and live.enough(3) and not live.over()


def test_without_the_app_nothing_is_asked(monkeypatch):
    monkeypatch.delenv("BSGEN2_ASK", raising=False)
    assert not live.over() and live.wait() == 0 and not live.enough(99)

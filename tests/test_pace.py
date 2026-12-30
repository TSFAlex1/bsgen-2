"""How long is left, for maps and for training."""
import time
from argparse import Namespace

import pytest
from starlette.testclient import TestClient

from bsgen2 import jobs, pace, paths, server

web = TestClient(server.app)


@pytest.fixture
def clock(monkeypatch, tmp_path):
    now = [1000.0]
    monkeypatch.setattr(time, "time", lambda: now[0])
    monkeypatch.setattr(paths, "HOME", tmp_path)
    monkeypatch.setattr(paths, "RUNS", tmp_path / "runs")
    monkeypatch.setenv("BSGEN2_TELL", str(tmp_path / "runs" / "progress.json"))
    monkeypatch.setattr(pace, "cuda", lambda: True)
    return now


def make(clock, placing, before=20, after=12, levels=2):
    """A map whose notes take `placing` seconds to place. Gives what the page would have said at each moment."""
    j = jobs.Job(Namespace(device="cuda", star_tries=3, candidates=4), "x", dict(levels=levels))
    j.state, j.began, said = "running", clock[0], []
    start = clock[0]
    whole = before + placing + after
    j.say("song: 200 s, 500 beats")
    while clock[0] - start < whole:
        t = clock[0] - start
        if before <= t < before + placing:
            for name in ("Hard", "Expert")[:levels]:
                j.progress(name, int((t - before) / placing * 500), 500)
        elif t >= before + placing:
            j.say("making the lights")
        said.append((t, j.view()["left"], j.view()["part"]))
        clock[0] += 1
    j.state = "done"
    j.pace.finished(j.began)
    return whole, said


def test_the_first_map_is_timed_from_its_own_progress(clock):
    whole, said = make(clock, 180)
    assert said[5][1] is None  # nothing to go by yet, so nothing is claimed
    late = [(t, left) for t, left, _ in said if left is not None and t > 60]
    assert late and all(abs(left - (whole - t)) < 25 for t, left in late)
    parts = [p for *_, p in said]
    assert parts == sorted(parts) and parts[-1] > 0.9


def test_later_maps_are_timed_from_the_start(clock):
    make(clock, 180)
    whole, said = make(clock, 180)
    assert all(abs(left - (whole - t)) < 12 for t, left, _ in said if t < whole - 5)


def test_a_count_learns_this_computer(clock):
    guess = pace.one("fakes")
    c = pace.Count("fakes", 100)
    assert pace.told(0) == pytest.approx(100 * guess)
    for n in range(1, 101):
        clock[0] += 2
        c.at(n)
        if n == 50:
            assert pace.told(0) == pytest.approx(100, abs=25)
    c.done(100)
    assert pace.one("fakes") == pytest.approx(2) and pace.told(0) == 0


def test_the_run_adds_up_its_steps(clock, monkeypatch):
    class Going:
        def poll(self): return None
    asked = server.times(dict(map=dict(minutes=10)))
    assert asked["map"] == 10 * 60 + pace.checking("map") and asked["check"] < 10
    monkeypatch.setattr(server, "train", dict(proc=Going(), step="rhythm", began=clock[0], times=asked, auto=server.new_run(["rhythm", "map", "critic"])))
    pace.tell(300)
    clock[0] += 60
    step, whole = server.left_now()
    assert step == 240 and whole == 240 + asked["map"] + asked["critic"]
    server.train["auto"].update(skips=[2])
    assert server.left_now()[1] == 240 + asked["map"]
    server.train["auto"].update(then="again")
    assert server.left_now()[1] == 240 + asked["map"] + asked["rhythm"]
    server.train["auto"]["rules"]["hours"] = 0.1
    assert server.left_now()[1] == pytest.approx(300, abs=3)  # a minute of the six is over
    server.train["auto"]["rules"]["hours"] = 0
    server.train["auto"].update(then="stop")
    assert server.left_now()[1] == 240
    server.train["auto"]["now"] = "map"  # the next one hasn't said anything yet
    assert server.left_now()[0] == pytest.approx(asked["map"], abs=2)


def test_the_plan_says_how_long_each_step_takes():
    a = web.post("/api/train-plan", json=dict(options=dict(map=dict(minutes=60)), skip=[])).json()
    b = web.post("/api/train-plan", json=dict(options=dict(map=dict(minutes=60)), skip=["map"])).json()
    assert a["steps"]["map"] > 3600 and a["whole"] - b["whole"] == a["steps"]["map"]
    assert a["plans"]["evening"] < a["plans"]["night"] < a["plans"]["weekend"] < a["plans"]["all"]


def test_the_studio_reads_a_songs_tempo(tmp_path):
    """The numbers under a new song: its length, tempo and first beat."""
    import numpy as np
    import soundfile
    sr, t = 44100, np.arange(44100 * 20) / 44100
    click = np.exp(-60 * (t % 0.5)) * np.sin(2 * np.pi * 180 * t) + 0.3 * np.exp(-90 * ((t + 0.25) % 0.5)) * np.sin(2 * np.pi * 3000 * t)
    soundfile.write(tmp_path / "beat.wav", 0.6 * click, sr)
    i = web.post("/api/songs", files=dict(file=("beat.wav", (tmp_path / "beat.wav").read_bytes()))).json()["id"]
    for _ in range(300):
        s = web.get(f"/api/songs/{i}").json()
        if s["state"] in ("ready", "partly", "failed"):
            break
        time.sleep(0.1)
    assert s["state"] == "ready", s.get("error")
    assert s["bpm"] % 60 == pytest.approx(0, abs=1) and s["seconds"] == 20

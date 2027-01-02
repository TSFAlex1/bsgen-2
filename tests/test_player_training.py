"""Training the replay model, with made-up replays in place of BeatLeader's."""
import json
import time

import numpy as np
import pytest
import torch
from scipy.spatial.transform import Rotation

from bsgen import bsor, hub
from bsgen.player import HZ, OBJECT_DTYPE, MotionData, Player
from bsgen2 import check, server
from bsgen2.data import replays


def swinging(seconds=30, fps=90, start=0.0, gap=None):
    """Frames of somebody waving both sabers."""
    t = start + np.arange(1, int(seconds * fps)) / fps
    if gap:
        t[t > gap] += 2.0
    f = np.zeros(len(t), bsor.FRAME_DTYPE)
    f["time"], f["fps"] = t, fps
    f["pose"][:, 0, 1] = 1.6
    for h in (1, 2):
        f["pose"][:, h, 0] = 0.3 * (2 * h - 3)
        f["pose"][:, h, 1] = 1 + 0.2 * np.sin(5 * t)
    f["pose"][..., 3:] = Rotation.from_euler("x", 40 * np.sin(5 * t)[:, None], degrees=True).as_quat()[:, None]
    f["pose"][1::2, :, 3:] *= -1  # the same turn with the other sign
    return f


def test_movements_are_read_at_a_steady_rate():
    m, t0 = replays.steady(swinging())
    t = t0 + np.arange(len(m)) / HZ
    assert len(m) == pytest.approx(30 * HZ, abs=3) and replays.sane(m)
    assert np.abs(m[:, 10] - (1 + 0.2 * np.sin(5 * t))).max() < 2e-3
    turned = np.radians(40 * np.sin(5 * t))
    assert np.abs(m[:, 9 + 7] - np.cos(turned)).max() < 2e-3  # the second axis, turned about the first


def test_a_pause_cuts_the_replay():
    m, t0 = replays.steady(swinging(40, gap=12))
    assert t0 > 13.9 and len(m) == pytest.approx(28 * HZ, abs=5)
    assert replays.steady(swinging(12)) is None


def test_only_clean_plays_of_this_map_count():
    s = dict(replay="https://x/1.bsor", accuracy=0.95, modifiers="", pauses=0, missedNotes=1, badCuts=0, bombCuts=0, wallsHit=0)
    bad = [dict(s, modifiers="SF"), dict(s, pauses=1), dict(s, accuracy=0.7), dict(s, missedNotes=9), dict(s, replay=None)]
    assert [(p["url"], p["acc"]) for p in replays.worth(bad + [s], 300)] == [("https://x/1.bsor", 0.95)]
    times = np.arange(100) * 0.5
    rep = bsor.Replay({}, None, np.zeros(100, bsor.NOTE_DTYPE), None, None, None)
    rep.notes["spawn_time"] = times
    assert replays.fits(rep, times)
    rep.notes["spawn_time"] += 0.2
    assert not replays.fits(rep, times)


def fake_set(tmp_path):
    o = np.zeros(60, OBJECT_DTYPE)
    o["time"] = o["end"] = np.arange(60) * 0.5 + 1
    o["kind"], o["line"], o["dir"] = np.arange(60) % 2, 1 + np.arange(60) % 2, np.arange(60) // 2 % 2
    m = replays.steady(swinging())[0].astype(np.float16)
    m.tofile(tmp_path / "motion.f16")
    played = [(0, len(m), 0.02, 0, 1.7, 16, 0.95, v) for v in (False, True)]
    np.save(tmp_path / "replays.npy", np.array(played, replays.PLAYED))
    np.save(tmp_path / "maps.npy", np.array([(0, 60)], [("start", "i8"), ("count", "i8")]))
    np.save(tmp_path / "objects.npy", o)
    return o


def test_the_trainer_learns_and_keeps_the_best(tmp_path):
    from argparse import Namespace

    from bsgen2.train import common, player
    fake_set(tmp_path)
    x = MotionData(tmp_path)[0]
    assert x["cond"].tolist() == pytest.approx([1.7, 16, 5]) and x["past"].shape == (60, 27)
    torch.manual_seed(0)
    small = Player(d=32, layers=1, heads=2, plan=True, conds=3)
    start = tmp_path / "start.pt"
    torch.save(dict(config=small.config, model=small.state_dict()), start)
    log = common.Log(tmp_path / "run")
    a = Namespace(init=str(start), hard=0.3, eval_moments=4, lr=3e-3, batch=2, accum=1, workers=0, minutes=0.05, eval_every=1, run="mine")
    player.fit_model(a, "cpu", log, tmp_path, 1, 1)
    last = torch.load(tmp_path / "run" / "last.pt", weights_only=False)
    assert last["over"] and last["spent"] > 0 and common.unfinished(tmp_path / "run" / "last.pt", "other") is None
    got = json.loads((tmp_path / "run" / "result.json").read_text())
    assert got["after"] < got["before"]
    ck = common.unfinished(tmp_path / "run" / "last.pt", "mine")
    a.minutes, n = 0.08, ck["step"]
    player.fit_model(a, "cpu", log, tmp_path, 1, 1, ck)  # an interrupted run: it goes on with the steps and the time it had
    again = common.unfinished(tmp_path / "run" / "last.pt", "mine")
    assert again["step"] > n and again["spent"] > ck["spent"] and again["before"] == ck["before"]
    from bsgen import botplay
    from bsgen2 import models
    assert botplay.load_player(tmp_path / "run" / "best.pt", "cpu").config == small.config
    assert models.kind_of(models.read(tmp_path / "run" / "best.pt")[0]) == "player"


def test_filters_choose_the_plays():
    f = lambda **x: replays.check(x)
    play = dict(acc=0.95, slips=0.004, fc=False, rank=500)
    assert replays.passes(play, f()) and replays.passes(play, f(rank="1000")) and not replays.passes(play, f(rank="100"))
    assert not replays.passes(play, f(fc=True)) and not replays.passes(play, f(accuracy=[96, 100])) and not replays.passes(play, f(slips=0))
    old = dict(acc=0.95, slips=None, fc=None, rank=None)  # from before this was stored
    assert replays.passes(old, f()) and not replays.passes(old, f(rank="10000")) and not replays.passes(old, f(fc=True))
    row = dict(name="Expert", stars=6.0, ranked=False)
    assert replays.of_map(row, f()) and not replays.of_map(row, f(levels=["Easy"])) and not replays.of_map(row, f(stars=[7, 9])) and not replays.of_map(row, f(ranked=True))
    plays = [dict(acc=a / 100) for a in range(90, 99)]
    assert [p["acc"] for p in replays.order(plays, f(per_level=2))[:2]] == [0.98, 0.97]
    assert [p["acc"] for p in replays.order(plays, f(per_level=2, pick="mixed"))[:2]] == [0.98, 0.9]
    assert replays._asked(f()) == replays._asked(f(ranked=True)) == "" != replays._asked(f(fc=True))  # other plays: every map is asked again


def one_map(folder):
    row = dict(id="aa", split="train", song="s", mapper="m", ranked=True, seconds=60, hash="H",
               diffs=[dict(name=n, on_grid=1, n_beats=99, stars=st, notes=100, njs=16) for n, st in (("Easy", 2), ("Expert", 7))])
    (folder / "replays").mkdir(parents=True)
    (folder / "index.jsonl").write_text(json.dumps(row) + "\n")
    for name, acc in (("aa_Easy_0", 0.97), ("aa_Expert_0", 0.95), ("aa_Expert_1", 0.91), ("gone_Expert_0", 0.99)):
        np.savez(folder / "replays" / f"{name}.npz", motion=np.zeros((600, 27), np.float16), t0=0.0, height=1.7, acc=acc, njs=16.0)


def test_replays_here_are_counted_and_chosen(tmp_path):
    one_map(tmp_path)
    assert replays.listing(tmp_path)["aa_Easy_0"]["sec"] == 10 and len((tmp_path / "replays" / "plays.jsonl").read_text().splitlines()) == 4
    (tmp_path / "replays" / "broken_Easy_0.npz").write_bytes(b"x")
    assert len(replays.listing(tmp_path)) == 4
    assert replays.usable(tmp_path) == {"aa_Easy": ["aa_Easy_0"], "aa_Expert": ["aa_Expert_0", "aa_Expert_1"]}  # nothing of a map that isn't here
    replays.want(tmp_path, dict(accuracy=[90, 96], per_level=1))
    assert replays.usable(tmp_path) == {"aa_Expert": ["aa_Expert_0"]}


def test_only_as_many_replays_as_asked_for(tmp_path, monkeypatch):
    one_map(tmp_path)
    asked = []
    monkeypatch.setattr(replays, "get", lambda row, folder, f, here, fitting: asked.append((row["name"], here, fitting)) or 1)
    replays.gather(tmp_path, 3, log=lambda m: None)
    assert asked == []  # three fit already
    replays.want(tmp_path, dict(accuracy=[90, 96]))
    replays.gather(tmp_path, 4, log=lambda m: None)
    assert sorted(asked) == [("Easy", {0: 0.97}, 0), ("Expert", {0: 0.95, 1: 0.91}, 2)]


def test_the_page_shows_and_removes_replays(monkeypatch):
    from fastapi.testclient import TestClient
    from bsgen2 import paths
    monkeypatch.setattr(server, "train", {})
    web = TestClient(server.app)
    for f in ("index.jsonl", "replays"):
        assert not (paths.DATA / f).exists()
    one_map(paths.DATA)
    try:
        got = web.get("/api/train").json()
        assert got["replays"]["count"] == 4 and got["replays"]["levels"] == 3 and sum(got["replays"]["accs"]) == 4
        plan = lambda **f: web.post("/api/train-plan", json=dict(options=dict(replays=dict(replays=100, filters=f)))).json()
        few, all_ = plan(levels=["Easy"]), plan()
        assert (few["replays"], all_["replays"]) == (1, 3) and few["steps"]["replays"] > all_["steps"]["replays"]
        assert web.post("/api/train-clear/replays").json() == dict(ok=True)
        assert web.get("/api/train").json()["replays"]["count"] == 0 and web.get("/api/train").json()["maps"] == 1
    finally:
        import shutil
        shutil.rmtree(paths.DATA / "replays", ignore_errors=True)
        (paths.DATA / "index.jsonl").unlink()


def test_points_lost():
    hit = lambda before=1.0, kind=0: (1.0, 0, 0, 0, 1, kind, 1.0, 0, before, 1.0, 0.0, 5.0, np.zeros(3), np.zeros(3))
    assert check.points_lost([hit()] * 9) == 0
    assert 0 < check.points_lost([hit()] * 8 + [hit(0.5)]) < check.points_lost([hit()] * 8 + [hit(kind=2)])


def test_a_mixture_lies_between_the_two(tmp_path, monkeypatch):
    a, b = Player(d=16, layers=1, heads=2), Player(d=16, layers=1, heads=2)
    for n, m in (("a", a), ("b", b)):
        torch.save(dict(config=m.config, model=m.state_dict()), tmp_path / f"{n}.pt")
    monkeypatch.setattr(hub, "base_player", lambda: tmp_path / "a.pt")
    got = torch.load(check.mixed("player", tmp_path / "b.pt", 0.25, tmp_path / "c.pt"), weights_only=False)["model"]
    k = "past_in.weight"
    assert torch.allclose(got[k], 0.75 * a.state_dict()[k] + 0.25 * b.state_dict()[k])


@pytest.fixture
def trained(monkeypatch):
    p = hub.trained("player")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")
    p.with_name("check.json").write_text(json.dumps(dict(verdict="same", change=dict(mean=-1.0), closer=3.0, stamp=hub.stamp(p))))
    yield
    p.with_name("check.json").unlink()
    p.unlink()


def test_training_everything_plays_only_once(trained, monkeypatch):
    step = next(s for s in server.STEPS if s["id"] == "player")
    get = next(s for s in server.STEPS if s["id"] == "replays")
    monkeypatch.setattr(server, "STEPS", [dict(id="a", name="a", module="this", note="", options=[]), dict(get, module="this"), dict(step, module="this")])
    for options, steps in (({}, ["a"]), (dict(player=dict(again=True)), ["a", "replays", "player"])):
        monkeypatch.setattr(server, "train", {})
        from fastapi.testclient import TestClient
        web = TestClient(server.app)
        web.post("/api/train-all", json=dict(options=options))
        for _ in range(200):
            if not server.auto_running():
                break
            time.sleep(0.05)
        assert server.train["auto"]["done"] == steps
    assert hub.start("player") == hub.trained("player") and hub.pick("player") is None  # ahead, but not certain enough to be used


def test_extra_goes_until_a_model_is_better(monkeypatch):
    ran, verdicts = [], iter(["same", "same", "better"])
    now = {}

    class Done:
        def wait(self, timeout=None): return 0
        def poll(self): return 0

    def launch(s, given):
        ran.append(s["id"])
        now["map"] = next(verdicts) if s["id"] == "phrases" else "same"
        server.train["proc"] = Done()
    monkeypatch.setattr(server, "launch", launch)
    monkeypatch.setattr(server, "train", {})
    monkeypatch.setattr(hub, "checked", lambda kind: dict(verdict=now.get(kind, "better")))
    monkeypatch.setattr(server.queue, "forget_models", lambda: None)
    for goes, want in ((5, ["map", "phrases", "phrases", "phrases"]), (0, ["map", "phrases"])):
        ran.clear()
        verdicts = iter(["same", "same", "better"])
        auto = server.new_run(["map", "phrases"], dict(goes=goes))
        server.run_steps(auto, {})
        assert ran == want and auto["state"] == "done"


def test_more_looks_need_a_clearer_result(monkeypatch):
    rng = np.random.default_rng(1)
    old = np.ones(40)
    new = old - 0.033 + rng.normal(0, 0.1, 40)
    assert check.verdict("m", old, new)["sure"] == 95
    monkeypatch.setenv("BSGEN2_LOOKS", "4")
    got = check.verdict("m", old, new)
    assert got["sure"] == pytest.approx(98.8, abs=0.1) and got["closer"] > 0


def test_a_failed_replay_step_does_not_stop_the_rest(monkeypatch):
    seen = []

    class Broken:
        def wait(self, timeout=None): return 1
        def poll(self): return 1

    class Fine(Broken):
        def wait(self, timeout=None): return 0

    def launch(s, given):
        seen.append(s["id"])
        server.train["proc"] = Broken() if s["id"] == "player" else Fine()
    monkeypatch.setattr(server, "launch", launch)
    monkeypatch.setattr(server, "train", {})
    auto = server.new_run(["player", "check"])
    server.run_steps(auto, {})
    assert seen == ["player", "check"] and auto["state"] == "done" and auto["missed"] == [0]



"""Running every training step with one click, keeping models, and telling awkward patterns from good ones."""
import io
import json
import pickle
import time
import zipfile

import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient

from bsgen import hub
from bsgen2 import models, paths, playtest, server

paths.ensure()
web = TestClient(server.app)


def finished():
    for _ in range(300):
        a = web.get("/api/train").json()["auto"]
        if a["state"] != "running":
            return a
        time.sleep(0.05)
    raise AssertionError("still running")


@pytest.fixture
def steps(monkeypatch):
    def use(*modules):
        monkeypatch.setattr(server, "STEPS", [dict(id=i, name=i, module=m, note="", options=[]) for i, m in modules])
        monkeypatch.setattr(server, "train", {})
    return use


def test_one_click_runs_every_step_in_order(steps):
    steps(("a", "this"), ("b", "this"), ("c", "this"))
    assert web.post("/api/train-all", json=dict(skip=["b"])).status_code == 200
    a = finished()
    assert a["state"] == "done" and a["done"] == ["a", "c"] and not server.train_running()
    assert "Zen of Python" in (paths.RUNS / "c.out").read_text()


def test_a_failed_step_ends_the_run(steps):
    steps(("a", "this"), ("b", "no_such_module"), ("c", "this"))
    web.post("/api/train-all", json={})
    a = finished()
    assert (a["state"], a["error"], a["done"]) == ("failed", "b", ["a"])


def test_stop_ends_the_step_and_the_ones_after_it(steps):
    steps(("a", "http.server"), ("b", "this"))
    web.post("/api/train-all", json={})
    time.sleep(0.3)
    assert web.post("/api/train-all", json={}).status_code == 409 and web.post("/api/train/a", json={}).status_code == 409
    web.post("/api/train-stop")
    assert finished()["state"] == "stopped" and not server.train_running()


@pytest.fixture
def small():
    from bsgen2.critic import Critic
    p = hub.trained("critic")
    p.parent.mkdir(parents=True, exist_ok=True)
    had = p.read_bytes() if p.exists() else None
    cfg = dict(d=32, layers=1, heads=2, dropout=0.0, audio=True)
    torch.save(dict(model=Critic(**cfg).state_dict(), config=cfg, step=3), p)
    yield p
    p.write_bytes(had) if had else p.unlink()
    for c in models.saved("critic"):
        models.remove(c["id"])


def listed():
    m = next(m for m in web.get("/api/models").json()["models"] if m["kind"] == "critic")
    return m, [o for o in m["options"] if o.get("saved")]


def test_a_model_survives_the_trip_to_another_computer(small):
    web.post("/api/models/save", json=dict(kind="critic", name="Mine"))
    (o,) = listed()[1]
    web.post(f"/api/models/saved/{o['saved']}", json=dict(name="Best: / ever"))
    f = web.get(f"/api/models/saved/{o['saved']}/export")
    assert f.status_code == 200 and f.headers["content-disposition"].endswith(".bsmodel")
    assert web.delete(f"/api/models/saved/{o['saved']}").status_code == 200 and not listed()[1]
    new = web.post("/api/models/import", files=dict(file=("x.bsmodel", f.content))).json()["added"]
    web.post("/api/models", json=dict(critic=f"saved:{new}"))
    assert listed()[0]["using"] == "Best: / ever" and hub.critic_model() == models.weights(new)
    old, back = torch.load(small)["model"], models.read(models.weights(new))[1]
    assert all(torch.equal(old[k], back[k]) for k in old)
    web.delete(f"/api/models/saved/{new}")
    assert hub.choice("critic") == "auto"


def test_a_shared_file_cannot_run_code():
    ran = []

    class Bad:
        def __reduce__(self):
            return exec, ("raise SystemExit",)
    b = io.BytesIO()
    torch.save(dict(model={}, args=Bad(), mappers=[]), b)
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("card.json", json.dumps(dict(format=1))), f.writestr("model.json", "{}"), f.writestr("model.safetensors", pickle.dumps(1))
    for body in (b.getvalue(), z.getvalue(), b"hello"):
        assert web.post("/api/models/import", files=dict(file=("a.pt", body))).status_code == 400
    assert not ran and not list(models.folder().glob(".*"))


def test_a_model_that_won_is_saved_before_new_training(small, monkeypatch):
    assert models.keep("critic") is None
    monkeypatch.setattr(hub, "checked", lambda kind: dict(verdict="better"))
    assert models.keep("critic") and models.keep("critic") is None  # one copy is enough


def test_models_of_any_size_can_come_in(small, monkeypatch):
    f = web.get("/api/models/export", params=dict(critic="trained", name="Big")).content
    n = len(models.saved())
    disk = type("Disk", (), dict(free=100 << 30))
    monkeypatch.setattr(models.shutil, "disk_usage", lambda p: disk)
    models.room_for(50 << 30)
    disk.free = 1000
    r = web.post("/api/models/import", files=dict(file=("x.bsmodel", f)))
    assert r.status_code == 400 and "disk space" in r.json()["detail"] and len(models.saved()) == n
    disk.free = 100 << 30
    assert web.post("/api/models/import", files=dict(file=("x.bsmodel", f))).status_code == 200


def test_all_models_travel_in_one_file(small):
    m = {x["kind"]: x["now"] for x in web.get("/api/models").json()["models"]}
    assert m == dict(map="base", rhythm="base", player="base", critic="trained")
    assert web.get("/api/models/export", params=dict(map="base", critic="shipped")).status_code == 400  # nothing of one's own
    f = web.get("/api/models/export", params=dict(map="base", rhythm="leave", player="base", critic="trained", name="Set: one"))
    assert f.status_code == 200 and f.headers["content-disposition"].endswith(".bsmodel")
    got = web.post("/api/models/import", files=dict(file=("x.bsmodel", f.content))).json()["added_set"]
    assert got["name"] == "Set: one" and set(got["use"]) == {"map", "player", "critic"} and got["use"]["map"] == "base"
    web.post("/api/models", json=got["use"])
    assert hub.critic_model() == models.weights(got["use"]["critic"][6:])
    old, back = torch.load(small)["model"], models.read(hub.critic_model())[1]
    assert all(torch.equal(old[k], back[k]) for k in old)
    # with one of the models broken, none is added
    z, bad = zipfile.ZipFile(io.BytesIO(f.content)), io.BytesIO()
    with zipfile.ZipFile(bad, "w") as out:
        for n in z.namelist():
            out.writestr(n, z.read(n))
            if n.startswith("critic/"):
                out.writestr(n.replace("critic/", "rhythm/"), z.read(n))
        about = json.loads(z.read("set.json"))
    with zipfile.ZipFile(io.BytesIO(bad.getvalue())) as z, zipfile.ZipFile(bad2 := io.BytesIO(), "w") as out:
        for n in z.namelist():
            out.writestr(n, json.dumps(dict(about, models=dict(critic="here", rhythm="here"))) if n == "set.json" else z.read(n))
    n = len(models.saved())
    assert web.post("/api/models/import", files=dict(file=("x.bsmodel", bad2.getvalue()))).status_code == 400 and len(models.saved()) == n
    web.post("/api/models", json=dict(critic="auto", map="auto", player="auto"))


def level(rows):
    n = np.zeros(len(rows), playtest.NOTES)
    for i, r in enumerate(rows):
        n[i] = r
    return n, np.zeros(0, playtest.NOTES[:3])


def test_resets_and_repeated_swings_are_found():
    flow = [(1 + 0.4 * i, 2, 0, 1, i % 2 == 0) for i in range(12)]
    r = playtest.rates(*level(flow))
    assert not r["reset"] and not r["quick_reset"]
    r = playtest.rates(*level([(1 + 0.4 * i, 2, 0, 1, 1) for i in range(12)]))
    assert r["quick_reset"] > 50
    r = playtest.rates(*level([(1 + 1.0 * i, 2, 0, 1, 1) for i in range(12)]))
    assert r["reset"] > 50 and not r["quick_reset"]


def test_phrase_loss_prefers_the_human():
    from bsgen2.train import phrases

    class Bias(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.w = torch.nn.Parameter(torch.zeros(5))

        def forward(self, audio, tk):
            return self.w.expand(*tk.shape, 5)
    m, ref = Bias(), Bias()
    tk = torch.tensor([[[0, 1, 1], [0, 2, 2]]])
    batch = ([torch.zeros(1, 1)], tk, torch.ones(1, 2, 3))
    opt = torch.optim.SGD(m.parameters(), 0.5)
    for _ in range(5):
        s, n = phrases.loss_of(m, ref, batch, "cpu", 0.1, 1.0)
        (s / n).backward(), opt.step(), opt.zero_grad()
    h, o, _ = phrases.likelihood(m, batch, "cpu")
    assert h > o and m.w[2] < 0


@pytest.mark.parametrize("plan", server.PLANS, ids=lambda p: p["id"])
def test_every_step_understands_what_its_plan_asks(plan, monkeypatch):
    """The options really sent to each trainer go through its own parser, up to where the work would start."""
    import argparse
    import importlib
    import sys

    class Parsed(Exception):
        pass
    sent = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda cmd, **k: sent.append(cmd))
    monkeypatch.setattr(server.kept, "keep", lambda kind: None)
    monkeypatch.setattr(server, "train", {})
    whole = argparse.ArgumentParser.parse_args

    def stop(self, *a, **k):
        raise Parsed(whole(self, *a, **k))
    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", stop)
    assert set(plan["options"]) == {s["id"] for s in server.STEPS}
    for s in server.STEPS:
        server.launch(s, dict(plan["options"][s["id"]], missing=s["id"] == "check"))
        monkeypatch.setattr(sys, "argv", sent[-1][3:])
        with pytest.raises(Parsed) as got:
            importlib.import_module(s["module"]).main()
        for k, v in plan["options"][s["id"]].items():
            assert getattr(got.value.args[0], k) == v, (s["id"], k)


def test_the_yardstick_covers_every_trait():
    from bsgen2 import benchmark, check
    t = dict(new=np.ones(4, int), dir=np.zeros(4, int), cont=np.zeros((4, 12)), hand=np.array([0, 1, 0, 1]), cell=np.arange(4))
    assert set(benchmark.traits(t)) == set(check.SPREAD) and min(check.SPREAD.values()) > 0.01


def test_rhythm_training_swaps_the_past(monkeypatch):
    import torch

    from bsgen2.train import rhythm as t

    class Same(torch.nn.Module):
        def forward(self, frames, sec, stars, style, prev, pad, level, ratings):
            lg = torch.full((*prev.shape, 9), -20.0)
            lg[..., 7] = 20.0
            return lg
    n, T = 64, 100
    prev = torch.randint(0, 6, (n, T))
    b = dict(frames=None, sec=None, stars=torch.zeros(n), prev=prev, pad=torch.zeros(n, T, dtype=torch.bool), level=None, ratings=None)
    got = t.own_past(Same(), b, None, "cpu", 0.8)
    part = (got != prev).float().mean(1)
    assert 0.2 < part.mean() < 0.7 and part.std() > 0.1, "some songs keep most of the mapper's beats, some few"
    assert (got == 7).any() and (got[:, 0] == prev[:, 0]).float().mean() > 0.9
    assert torch.equal(t.own_past(Same(), b, None, "cpu", 0.0, stray=0.0), prev)


def test_a_step_that_is_not_a_number_is_left_out():
    from bsgen2.train import common
    m = torch.nn.Linear(2, 1)
    opt, was = torch.optim.SGD(m.parameters(), 0.1), m.weight.detach().clone()
    (m(torch.ones(1, 2)) * float("nan")).sum().backward()
    assert not common.descend(m, opt) and torch.equal(m.weight, was) and m.weight.grad is None
    m(torch.ones(1, 2)).sum().backward()
    assert common.descend(m, opt) and not torch.equal(m.weight, was)


def test_a_save_that_broke_off_starts_again(tmp_path):
    from bsgen2.train import common
    (tmp_path / "last.pt").write_bytes(b"half of a file")
    assert common.unfinished(tmp_path / "last.pt", "a") is None
    common.save(tmp_path / "last.pt", run="a", step=4)
    assert common.unfinished(tmp_path / "last.pt", "a")["step"] == 4
    assert common.unfinished(tmp_path / "last.pt", "b") is None and common.unfinished(tmp_path / "last.pt", "") is None


def test_phrases_go_on_after_a_crash(tmp_path, monkeypatch):
    """Rounds that are done stay done, drafts that are written are used, and the time that was spent is spent."""
    import sys

    from bsgen2 import check
    from bsgen2.train import phrases as t
    rows = [dict(id=f"m{i}", name="Hard") for i in range(60)]
    start, did, crash = tmp_path / "start.pt", [], [True]
    start.write_bytes(b"0")

    class Edges:
        mappers, amount_edges = {}, None

    class Made(list):
        def __init__(self, *a, **k): super().__init__(range(9))

    def draft(some, folder, model, *a):
        folder.mkdir(parents=True, exist_ok=True)
        did.append(("draft", folder.name, model.read_bytes()))

    def train(best, ds, ev, a, minutes, out, dev, note, turn, left):
        did.append(("train", turn, best.read_bytes()))
        if turn == 2 and crash:
            crash.clear()
            raise RuntimeError("the driver is gone")
        out.write_bytes(str(turn).encode())
        return out
    monkeypatch.setattr(t.sets, "diffs", lambda *a: rows)
    monkeypatch.setattr(t.sample, "load_model", lambda *a: Edges)
    monkeypatch.setattr(t, "Pairs", Made)
    monkeypatch.setattr(t, "draft", draft)
    monkeypatch.setattr(t, "train", train)
    monkeypatch.setattr(t, "phrases_held", lambda r: r)
    monkeypatch.setattr(check, "songs_for", lambda *a, **k: [])

    def far(songs, models, dev, say, broken):
        broken.update(earlier=np.zeros(3), new=np.zeros(3))
        return "x", dict(earlier=np.ones(3), new=np.zeros(3))
    monkeypatch.setattr(check, "map_far", far)
    monkeypatch.setattr(check, "verdict", lambda *a: dict(verdict="better", change=dict(mean=-1.0)))
    args = ["phrases", "--out", str(tmp_path / "out"), "--init", str(start), "--device", "cpu", "--minutes", "60", "--rounds", "3"]
    monkeypatch.setattr(sys, "argv", args + ["--run", "7-1"])
    with pytest.raises(RuntimeError):
        t.main()
    n = len(did)
    t.main()
    assert did[n:n + 2] == [("train", 2, b"1"), ("draft", "val", b"2")], "the second round trains again, from the first one's model and on its drafts"
    assert [x[1] for x in did if x[0] == "train"] == [1, 2, 2, 3] and (tmp_path / "out" / "best.pt").read_bytes() == b"3"
    assert json.loads((tmp_path / "out" / "result.json").read_text())["rounds"] == 3
    n = len(did)
    monkeypatch.setattr(sys, "argv", args + ["--run", "8-1"])
    t.main()
    assert [x[1] for x in did[n:] if x[0] == "train"] == [1, 2, 3], "another run starts at the beginning"

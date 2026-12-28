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

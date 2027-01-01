"""Running on Google Colab: the notebook, and the app behind Google's addresses."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bsgen2 import colab, paths, relay, server

ROOT = Path(__file__).resolve().parents[1]
CELLS = json.loads((ROOT / "BSGen2.ipynb").read_text(encoding="utf-8"))["cells"]
PAGE = "https://7860-gpu-t4-s-abc.us-west4-1.prod.colab.dev"
paths.ensure()


def test_notebook_is_one_cell_that_opens_the_app():
    cell, = CELLS
    src = "".join(cell["source"])
    compile(src, "cell", "exec")
    assert cell["cell_type"] == "code" and src.startswith("#@title") and src.endswith("colab.run(drive=keep_on_my_drive)")


def test_app_is_shown_last_and_by_googles_own_function(monkeypatch, tmp_path, capsys):
    import types
    said = []
    output = types.SimpleNamespace(eval_js=lambda js, timeout_sec: PAGE, serve_kernel_port_as_iframe=lambda port, height: said.append((port, height, capsys.readouterr().out)))
    for name, what in {"google": {}, "google.colab": dict(output=output), "IPython": {}, "IPython.display": dict(clear_output=lambda: None)}.items():
        m = types.ModuleType(name)
        vars(m).update(what)
        monkeypatch.setitem(sys.modules, name, m)
    colab.show(tmp_path, False, 900)
    (port, height, before), = said
    assert (port, height) == (colab.PORT, "900") and PAGE in before and not capsys.readouterr().out
    output.eval_js = lambda *a, **k: 1 / 0  # no address: the app is still shown
    colab.show(tmp_path, False, 900)
    assert len(said) == 2 and "None" not in said[1][2]


def test_colab_part_needs_only_python():
    """The notebook imports it before anything is installed."""
    code = f"import sys; sys.path.insert(0, {str(ROOT)!r}); import bsgen2.colab; sys.exit(bool({{'fastapi', 'torch', 'numpy'}} & set(sys.modules)))"
    assert subprocess.run([sys.executable, "-I", "-S", "-c", code]).returncode == 0


@pytest.fixture
def cloud(monkeypatch):
    routes, hosts, port = list(server.app.router.routes), set(server.hosts), relay.state["port"]
    server.on_colab()
    yield TestClient(server.app, base_url="http://localhost:7860", client=("203.0.113.9", 5))
    server.app.router.routes[:] = routes
    server.hosts.update(hosts)
    server.running.pop("colab")
    relay.state["port"] = port


def test_app_answers_at_googles_address(cloud):
    assert cloud.get("/api/meta").json()["colab"] is True
    ask = lambda **h: cloud.post("/api/options", json={}, headers={k.replace("_", "-"): v for k, v in h.items()}).status_code
    assert ask(origin=PAGE) == 200 and ask(origin=PAGE, sec_fetch_site="same-origin") == 200
    assert ask(origin=PAGE, host=PAGE[8:]) == 200
    assert ask(origin=PAGE, sec_fetch_site="cross-site") == 403  # someone else's notebook
    assert ask(origin="https://evil.example") == 403 and ask(origin="https://colab.dev.evil.example") == 403
    assert ask(origin="https://evilcolab.dev") == 403 and ask(origin="null") == 403


def test_preview_shares_the_address(cloud):
    (paths.LIBRARY / "On Colab.zip").write_bytes(b"zip")
    try:
        assert cloud.get("/player/bsgen/library/On%20Colab/map.zip").content == b"zip"
        page = cloud.get("/player/")
        assert "BSGen bot" in page.text and "frame-ancestors" not in page.headers["content-security-policy"] and "connect-src 'self'" in page.headers["content-security-policy"]
        assert cloud.get("/player/data/evil.exe").status_code == 404
        assert "<title>" in cloud.get("/").text
    finally:
        (paths.LIBRARY / "On Colab.zip").unlink()


def test_elsewhere_nothing_is_looser():
    web = TestClient(server.app)
    assert web.get("/api/meta").json()["colab"] is False
    assert web.post("/api/options", json={}, headers={"origin": PAGE}).status_code == 403
    assert web.get("/api/meta", headers={"host": PAGE[8:]}).status_code == 403 and web.get("/player/").status_code == 404


@pytest.mark.skipif(not Path("/proc/self/task").exists(), reason="Linux only")
def test_ending_a_step_ends_its_helpers(monkeypatch):
    import time
    code = "import subprocess, sys, time; print(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']).pid, flush=True); time.sleep(60)"
    step = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    helper = Path(f"/proc/{int(step.stdout.readline())}/stat")
    monkeypatch.setitem(server.train, "proc", step)
    server.end_step()
    for _ in range(50):
        if not helper.exists() or helper.read_text().rsplit(")", 1)[1].split()[0] == "Z":
            break
        time.sleep(0.1)
    else:
        pytest.fail("the helper is still running")


@pytest.mark.skipif(not Path("/proc/self/cmdline").exists(), reason="Linux only")
def test_notebook_finds_an_app_from_before_it_was_restarted(tmp_path, monkeypatch):
    import os
    monkeypatch.setattr(colab, "NOTE", tmp_path / "note")
    assert colab.running() == (None, None)
    colab.NOTE.write_text(f"{os.getpid()}\n/somewhere")
    assert colab.running() == (None, None)  # that number belongs to another program now
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "launch.py"])
    try:
        colab.NOTE.write_text(f"{p.pid}\n/some where")
        assert colab.running() == (p.pid, "/some where")
    finally:
        p.kill(), p.wait()

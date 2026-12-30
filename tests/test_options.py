"""Settings of the app itself, and copying maps into the game."""
import io
import os
import subprocess
import sys
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from bsgen2 import options, paths, replaystats, server

paths.ensure()
web = TestClient(server.app)


@pytest.fixture(autouse=True)
def clean():
    (paths.HOME / "options.json").unlink(missing_ok=True)
    yield
    (paths.HOME / "options.json").unlink(missing_ok=True)


@pytest.fixture
def game(tmp_path):
    p = tmp_path / "Beat Saber" / "Beat Saber_Data" / "CustomLevels"
    p.mkdir(parents=True)
    return p


def packed(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return path


def test_kept_checked_and_reset():
    assert web.get("/api/options").json()["options"] == options.DEFAULTS
    assert web.post("/api/options", json=dict(credit="  Me\n ", port=8000, nonsense=1)).json()["options"]["credit"] == "Me"
    assert options.get()["port"] == 8000 and "nonsense" not in options.get()
    for bad in (dict(port=80), dict(port="8000"), dict(threads=9999), dict(threads=True), dict(uploads_days=3), dict(game_copy=True), dict(game_folder="/nope")):
        assert web.post("/api/options", json=dict(bad, credit="Changed")).status_code == 400
    assert options.get()["credit"] == "Me"
    (paths.HOME / "options.json").write_text('{"port": "x", "credit": 5}')
    assert options.get() == options.DEFAULTS


def test_the_game_can_be_named_by_any_of_its_folders(game, tmp_path):
    for p in (game, game.parent, game.parent.parent):
        assert options.put(dict(game_folder=f'"{p}"'))["game_folder"] == str(game)
    with pytest.raises(ValueError, match="isn't Beat Saber"):
        options.put(dict(game_folder=str(tmp_path)))


def test_found_where_steam_says(tmp_path, monkeypatch):
    monkeypatch.setattr(options.Path, "home", lambda: tmp_path)
    lib = tmp_path / "games"
    (lib / "steamapps/common/Beat Saber/Beat Saber_Data/CustomLevels").mkdir(parents=True)
    vdf = tmp_path / ".steam/steam/steamapps/libraryfolders.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text(f'"libraryfolders" {{ "0" {{ "path"\t\t"{lib}" }} }}')
    assert options.find_game() == [str(lib / "steamapps/common/Beat Saber/Beat Saber_Data/CustomLevels")]


def test_copied_into_the_game_without_writing_over_anything(game, tmp_path):
    z = packed(tmp_path / "Song.zip", {"Info.dat": "1", "song.egg": "x", "../evil.dat": "e", "sub/deep.dat": "d", "run.exe": "bad"})
    options.put(dict(game_folder=str(game), game_copy=True))
    assert "copied into the game" in options.finished(z)
    assert sorted(p.name for p in (game / "Song").iterdir()) == ["Info.dat", "song.egg"]
    assert not list(tmp_path.rglob("evil.dat")) and not list(game.rglob("deep.dat"))
    assert options.to_game(z) == (game / "Song", False)
    other = packed(tmp_path / "b.zip", {"Info.dat": "2"}).rename(z)
    assert options.to_game(other) == (game / "Song 2", True) and (game / "Song/Info.dat").read_text() == "1"
    folder = packed(tmp_path / "In.zip", {"In/info.dat": "3", "In/a.dat": "4"})
    assert sorted(p.name for p in options.to_game(folder)[0].iterdir()) == ["a.dat", "info.dat"]
    with pytest.raises(ValueError):
        options.to_game(packed(tmp_path / "no.zip", {"a.dat": "x"}))


def test_a_lost_folder_does_not_fail_the_map(game, tmp_path):
    options.put(dict(game_folder=str(game), game_copy=True))
    game.rmdir()
    assert "couldn't copy" in options.finished(packed(tmp_path / "Song.zip", {"Info.dat": "1"}))


def test_only_this_computer_may_touch_folders():
    far = TestClient(server.app, client=("192.168.1.5", 1234))
    assert far.get("/api/options").status_code == 200
    for p in ("options", "options/show/home", "options/clear-songs", "library/x/game"):
        assert far.post("/api/" + p, json={}).status_code == 403
    assert web.post("/api/options/show/etc").status_code == 404


def test_old_songs_are_cleared_and_nothing_else():
    old, new, other = (paths.UPLOADS / n for n in ("a" * 12, "b" * 12, "mine"))
    for d in (old, new, other):
        d.mkdir(exist_ok=True)
        (d / "s.mp3").write_bytes(b"x" * 100)
    os.utime(old, (time.time() - 40 * 86400,) * 2)
    assert options.clear_uploads(days=30) >= 100
    assert not old.exists() and new.exists()
    assert web.post("/api/options/clear-songs").json()["freed"] >= 100
    assert not new.exists() and other.exists()


def test_training_can_give_way():
    options.put(dict(threads=1))
    assert options.for_training()[0]["OMP_NUM_THREADS"] == "1"
    if os.name != "nt":
        options.put(dict(polite=True))
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
        options.step_back(p)
        assert os.getpriority(os.PRIO_PROCESS, p.pid) == 10
        p.kill(), p.wait()


def test_no_lookups_when_turned_off(monkeypatch):
    monkeypatch.setattr(replaystats, "official", lambda *a: pytest.fail("asked a site"))
    options.put(dict(sites=False))
    known = replaystats.worth(dict(score=1, fc_acc=1, most=1), dict.fromkeys(replaystats.SITES, dict(state="off")))
    assert known["bl"] == dict(state="off")


def test_the_name_never_hides_who_made_it(tmp_path):
    from bsgen import export
    import inspect
    assert "credit" in inspect.signature(export.write_pack).parameters
    lv = dict(difficulty="Hard", notes=[], label="", njs=10, bombs=[], walls=[], arcs=[], lights=[])
    export.write_pack(tmp_path / "m", b"", 120, "T", [lv], credit="Me")
    assert '"_levelAuthorName": "Me + bsgen 2 (AI-generated)"' in (tmp_path / "m/Info.dat").read_text()


def test_about_has_the_facts():
    a = web.get("/api/about").json()
    assert a["settings"] > 40 and len(a["patterns"]) == 7 and {s["id"] for s in a["sites"]} == {"scoresaber", "beatleader"}


@pytest.mark.parametrize("there, state", [("same", "newest"), ("older", "newest"), ("new", "newer"), (None, "unknown"), ("", "unknown")])
def test_updates(monkeypatch, there, state):
    monkeypatch.setattr(options, "build", lambda: dict(branch="main"))
    monkeypatch.setattr(options, "_git", lambda *a, wait=0: dict([("ls-remote", there and there + " ref"), ("rev-parse", "same"), ("merge-base", "" if there == "older" else None)]).get(a[0]) if there != "" or a[0] != "ls-remote" else "")
    assert options.update()["state"] == state


def git(where, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=where, check=True, capture_output=True)


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """A copy of a small repository that has something newer since."""
    there, here = tmp_path / "there", tmp_path / "here"
    there.mkdir()
    git(there, "init", "-b", "main")
    (there / "a.txt").write_text("1")
    git(there, "add", "."), git(there, "commit", "-m", "One")
    git(tmp_path, "clone", str(there), str(here))
    (there / "a.txt").write_text("2")
    git(there, "commit", "-am", "Two")
    monkeypatch.setattr(options.paths, "ROOT", here)
    monkeypatch.setattr(server, "running", dict(id="x"))
    return here


def test_updating(copy):
    (copy / "mine.txt").write_text("stays")
    found = web.post("/api/update-check").json()
    assert found["state"] == "newer" and found["news"] == ["Two"] and (copy / "a.txt").read_text() == "1"
    got = web.post("/api/update").json()
    assert got["state"] == "updated" and got["news"] == ["Two"] and (copy / "a.txt").read_text() == "2" and (copy / "mine.txt").exists()
    assert options.update()["state"] == "newest" and web.get("/api/about").json()["updated"]
    assert "Restart it first" in web.post("/api/train/data", json={}).json()["detail"]  # old and new files don't mix


def test_an_update_never_throws_anything_away(copy):
    (copy / "a.txt").write_text("mine")
    r = web.post("/api/update")
    assert r.status_code == 400 and "a.txt" in r.json()["detail"] and (copy / "a.txt").read_text() == "mine"
    assert not server.running.get("updated") and not server.running["updating"]
    git(copy, "commit", "-am", "Mine")
    r = web.post("/api/update")
    assert r.status_code == 400 and "changes of its own" in r.json()["detail"] and (copy / "a.txt").read_text() == "mine"


def test_no_restart_in_the_middle_of_something(copy, monkeypatch):
    class Going:
        should_exit = False
    server.running.update(server=Going(), port=None)
    monkeypatch.setattr(server, "train_running", lambda: True)
    assert web.post("/api/restart").status_code == web.post("/api/update").status_code == 409
    monkeypatch.setattr(server, "train_running", lambda: False)
    assert web.post("/api/restart").json() == dict(id="x", port=options.get()["port"]) and web.get("/api/alive").json()["id"] == "x"
    import time
    time.sleep(0.8)
    assert server.running["server"].should_exit


def test_windows_gets_a_minimised_window(monkeypatch):
    class Info:
        dwFlags = wShowWindow = 0
    ran = {}
    monkeypatch.setattr(options, "os", type("os", (), dict(name="nt", environ={"A": "b"})))
    monkeypatch.setattr(subprocess, "STARTUPINFO", Info, raising=False)
    monkeypatch.setattr(subprocess, "STARTF_USESHOWWINDOW", 1, raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NEW_CONSOLE", 16, raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **k: ran.update(k, cmd=cmd))
    options.start_again(["--no-browser"])
    assert ran["cmd"] == [sys.executable, str(paths.ROOT / "launch.py"), "--no-browser"] and ran["env"] == dict(A="b", BSGEN2_RESTARTED="1")
    assert (ran["startupinfo"].dwFlags, ran["startupinfo"].wShowWindow, ran["creationflags"]) == (1, 7, 16)

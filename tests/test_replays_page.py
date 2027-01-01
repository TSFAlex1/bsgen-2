"""The Replays page, and what goes when a map is deleted."""
import io
import json
import threading
import time
import urllib.error
from argparse import Namespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from bsgen import beatmap, botplay, export, player
from bsgen2 import jobs, paths, server, settings, shelf

paths.ensure()
web = TestClient(server.app)


@pytest.fixture
def zipped(tmp_path):
    notes = np.zeros(2, beatmap.NOTE_DTYPE)
    notes["beat"], notes["line"], notes["color"], notes["cut_dir"] = [4, 8], [1, 2], [0, 1], [1, 1]
    lv = dict(difficulty="Expert", notes=notes, label="", njs=16.0, bombs=np.zeros(0, beatmap.BOMB_DTYPE), walls=np.zeros(0, beatmap.WALL_DTYPE),
              arcs=np.zeros(0, beatmap.ARC_DTYPE), chains=np.zeros(0, beatmap.CHAIN_DTYPE))
    export.write_pack(tmp_path / "m", b"x", 120.0, "Song", [lv, dict(lv, difficulty="Hard")])
    return (tmp_path / "m.zip").read_bytes()


@pytest.fixture(autouse=True)
def clean():
    yield
    for d in (paths.LIBRARY, paths.PLAYED):
        for p in d.iterdir():
            p.unlink()
    server.watching.clear()


@pytest.fixture
def quick_bot(monkeypatch):
    """The bot stands still, and waits for the event if there is one."""
    hold = threading.Event()
    hold.set()

    def play(model, z, difficulty, progress=None, **k):
        progress(1, 2)
        hold.wait(5)
        progress(2, 2)
        return np.repeat(player.READY_POSE[None], 400, 0).astype(np.float32)
    monkeypatch.setattr(botplay, "load_player", lambda *a: None)
    monkeypatch.setattr(botplay, "play_motion", play)
    monkeypatch.setattr("bsgen.hub.player_model", lambda: None)
    return hold


def until(what):
    for _ in range(200):
        if x := what():
            return x
        time.sleep(0.02)
    raise AssertionError("it never came")


@pytest.mark.parametrize("typed, key", [("25f", "25f"), ("!bsr 25f", "25f"), (" !BSR  25F ", "25f"), ("!bsr25f", "25f"), ("bsr 25f", "25f"),
                                        ("https://beatsaver.com/maps/25f", "25f"), ("beatsaver.com/maps/25f?x=1", "25f"), ("beatsaver://3a9f1", "3a9f1"),
                                        ("", None), ("!bsr", None), ("!bsr hello", None), ("25f 26a", None), ("../25f", None), ("https://evil.example/maps/25f", None)])
def test_keys_are_read_however_they_are_typed(typed, key):
    assert shelf.key_of(typed) == key


def test_a_map_comes_from_beatsaver_by_its_key(zipped, monkeypatch):
    asked, h = [], "ab" * 20

    def answer(q, timeout=0):
        asked.append(q.full_url)
        if q.full_url.endswith("/dead"):
            raise urllib.error.HTTPError(q.full_url, 404, "", {}, None)
        if "api." in q.full_url:
            return io.BytesIO(json.dumps(dict(metadata=dict(songName="A/B: ..\\ song?"), versions=[dict(hash=h, state="Published")])).encode())
        if "r2cdn" in q.full_url:
            raise urllib.error.URLError("down")
        return io.BytesIO(zipped)
    monkeypatch.setattr(shelf.urllib.request, "urlopen", answer)
    get = lambda k: web.post("/api/replays/beatsaver", json=dict(key=k))
    name = get("!bsr 25F").json()["name"]
    assert name.startswith("25f A_B") and asked == ["https://api.beatsaver.com/maps/id/25f", f"https://r2cdn.beatsaver.com/{h}.zip", f"https://cdn.beatsaver.com/{h}.zip"]
    assert (paths.PLAYED / f"{name}.zip").read_bytes() == zipped and len(list(paths.PLAYED.iterdir())) == 1
    assert get("25f").json()["name"] == name and len(asked) == 3  # it is here already
    assert get("dead").status_code == 400 and "no map" in get("dead").json()["detail"]
    assert get("what").status_code == 400 and len(asked) == 5
    assert [m["name"] for m in web.get("/api/replays").json()] == [name] and web.get("/api/library").json() == []


def test_an_added_map_is_played_downloaded_and_deleted(zipped, quick_bot):
    assert web.post("/api/replays", files=dict(file=("bad.zip", b"nothing"))).status_code == 400
    name = web.post("/api/replays", files=dict(file=("My map.zip", zipped))).json()["name"]
    assert web.post("/api/replays", files=dict(file=("My map.zip", zipped))).json()["name"] == "My map 2"
    at = f"/api/replays/{name}"
    assert web.get(f"{at}/watch/Expert").json()["state"] == "none"
    assert web.post(f"{at}/watch/Nope").status_code == 400
    web.post(f"{at}/watch/Expert")
    w = until(lambda: (x := web.get(f"{at}/watch/Expert").json())["state"] == "ready" and x)
    got = web.get("/" + w["replay"])
    assert got.status_code == 200 and "My%20map%20Expert.bsor" in got.headers["content-disposition"] and len(got.content) > 1000
    both = {m["name"]: m for m in web.get("/api/replays").json()}
    assert both[name]["replays"] == {"Expert": "My map Expert.bsor"} and both["My map 2"]["replays"] == {}
    assert web.get(f"/api/library/{name}/watch/Expert").status_code == 404  # the two folders don't mix
    assert web.delete(at).status_code == 200
    assert [p.name for p in paths.PLAYED.iterdir()] == ["My map 2.zip"]


def test_deleting_one_map_leaves_the_replays_of_another(zipped):
    for n in ("Song.zip", "Song Expert.bsor", "Song 5.5star Hard.bsor", "Song 2.zip", "Song 2 Expert.bsor", "Song [x].zip", "Song [x] Hard.bsor"):
        (paths.LIBRARY / n).write_bytes(zipped if n.endswith("zip") else b"bsor")
    assert {k: p.name for k, p in shelf.replays_of(paths.LIBRARY / "Song.zip").items()} == {"Hard": "Song 5.5star Hard.bsor", "Expert": "Song Expert.bsor"}
    assert web.delete("/api/library/Song").status_code == 200
    assert sorted(p.name for p in paths.LIBRARY.iterdir()) == ["Song 2 Expert.bsor", "Song 2.zip", "Song [x] Hard.bsor", "Song [x].zip"]
    assert web.delete("/api/library/Song [x]/replays").status_code == 200
    assert sorted(p.name for p in paths.LIBRARY.iterdir()) == ["Song 2 Expert.bsor", "Song 2.zip", "Song [x].zip"]


def test_a_map_deleted_while_the_bot_plays_leaves_nothing_behind(zipped, quick_bot):
    (paths.LIBRARY / "Gone.zip").write_bytes(zipped)
    quick_bot.clear()
    web.post("/api/library/Gone/watch/Expert")
    until(lambda: web.get("/api/library/Gone/watch/Expert").json()["part"] == 0.5)
    assert list(web.get("/api/replays").json()[0]["playing"]) == ["Expert"]
    assert web.delete("/api/library/Gone").status_code == 200
    (paths.LIBRARY / "Gone.zip").write_bytes(zipped)  # another map by that name isn't mixed up with it
    quick_bot.set()
    with server.playing:
        pass
    assert web.get("/api/library/Gone/watch/Expert").json()["state"] == "none"
    assert [p.name for p in paths.LIBRARY.iterdir()] == ["Gone.zip"]


def test_a_deleted_map_leaves_the_list_of_finished_ones(zipped):
    made = []
    for n in ("One", "Two"):
        (paths.LIBRARY / f"{n}.zip").write_bytes(zipped)
        j = jobs.Job(Namespace(device="cpu"), n, dict(levels=1))
        j.state, j.result = "done", n
        server.queue.jobs[j.id] = j
        server.queue.order.append(j.id)
        made.append(j.id)
    try:
        assert web.delete("/api/library/One").status_code == 200
        assert [j["id"] for j in web.get("/api/jobs").json()] == made[1:]
        r = web.get(f"/api/jobs/{made[0]}")
        assert r.status_code == 404 and "isn't in the list" in r.json()["detail"]  # the page looks for these words
        (paths.LIBRARY / "Two.zip").unlink()  # deleted in the file manager
        assert web.get("/api/jobs").json() == []
    finally:
        for i in made:
            server.queue.jobs.pop(i, None)
        server.queue.order[:] = [i for i in server.queue.order if i not in made]


def test_only_the_map_or_the_map_and_replays():
    ask = lambda s: settings.to_args(s, [dict(name="Hard", stars=5)], "x.mp3", None, None, "out").replay
    assert ask({}) is False and ask(dict(replay=True)) is True and ask(dict(replay=False)) is False
    with pytest.raises(ValueError):
        ask(dict(replay="maybe"))


def test_downloads_name_the_profile_and_the_app_shows_the_bot(zipped, quick_bot):
    from bsgen import bsor
    from bsgen2 import options, relay
    (paths.LIBRARY / "m.zip").write_bytes(zipped)
    web.post("/api/library/m/watch/Expert", json={})
    r = until(lambda: (w := web.get("/api/library/m/watch/Expert").json())["state"] == "ready" and w)
    file = shelf.replays_of(paths.LIBRARY / "m.zip")["Expert"]
    who = lambda data: bsor.read_bsor(data).info["player_id"]
    try:
        assert who(file.read_bytes()) == bsor.OWNER
        file.write_bytes(bsor.signed(file.read_bytes(), 0))  # as versions before wrote it
        down = web.get("/" + r["replay"])
        assert who(down.content) == bsor.OWNER and "attachment" in down.headers["content-disposition"]
        assert web.post("/api/options", json=dict(bl_id="https://beatleader.com/u/123")).json()["options"]["bl_id"] == "123"
        assert who(web.get("/" + r["replay"]).content) == "123"
        for bad in ("0", "me"):
            assert web.post("/api/options", json=dict(bl_id=bad)).status_code == 400
        assert web.post("/api/options", json=dict(bl_id="")).json()["options"]["bl_id"] == bsor.OWNER
        near = TestClient(relay.make(None, server.on_shelf, server.readable))
        shown = near.get(f"/bsgen/library/m/replay/{file.name}").content
        assert who(shown) == "0" and bsor.read_bsor(shown).info["player_name"] == "bsgen bot" and '"BSGen bot"' in near.get("/").text
    finally:
        (paths.HOME / "options.json").unlink(missing_ok=True)


def test_replays_by_people_keep_their_player():
    from bsgen import bsor
    pos = np.zeros((3, 3, 3))
    quat = np.tile([0, 0, 0, 1.0], (3, 3, 1))
    f = paths.HOME / "p.bsor"
    bsor.write_bsor(f, dict(player="Someone", player_id="55", hash="h", song="s", mapper="m", difficulty="Expert", score=1, environment="e", height=1.7), pos, quat, [])
    ours = f.read_bytes()
    f.unlink()
    theirs = ours.replace(b"\x05\x00\x00\x00bsgen", b"\x05\x00\x00\x00steam", 1)
    assert bsor.signed(theirs, 7) == theirs and bsor.read_bsor(bsor.signed(ours, 7)).info["player_id"] == "7"
    assert bsor.signed(b"no replay", 7) == b"no replay"


def test_the_website_has_the_same_replayer_and_bot():
    from pathlib import Path

    from bsgen2 import relay
    player = Path(relay.__file__).resolve().parent.parent / "site/player"
    assert relay.WHO in (player / "index.html").read_text(encoding="utf-8"), "run scripts/site_replayer.py"
    names = {p.relative_to(relay.HERE) for p in relay.HERE.rglob("*") if p.is_file() and not any(map(relay.only_editor, p.relative_to(relay.HERE).parts))}
    assert names == {p.relative_to(player) for p in player.rglob("*") if p.is_file()}

"""Taste, mixes, one sound, practice maps, levels, publishing, the night plan and other devices."""
import io
import json
import time
import zipfile
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bsgen2 import follow, level, night, options, paths, practice, publish, redo, remote, server, settings, style, taste
from bsgen2.jobs import Queue
from test_modes import make

web = TestClient(server.app, base_url="http://127.0.0.1")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "HOME", tmp_path)
    monkeypatch.setattr(paths, "LIBRARY", tmp_path / "library")
    (tmp_path / "library").mkdir()
    return tmp_path


@pytest.fixture
def mine(home):
    """A map that counts as made here."""
    p = make(home / "library" / "Mine.zip")
    p.with_suffix("").mkdir(exist_ok=True)
    (p.with_suffix("") / "details.json").write_text(json.dumps(dict(models={}, request=dict(settings=dict(style_tech=60, modes=[])), settings={})))
    return p


# taste

def change(p, f):
    """Every Expert note through f(note), as an edit would."""
    with zipfile.ZipFile(p) as z:
        files = {n: z.read(n) for n in z.namelist()}
    at = next(n for n in files if n.lower().startswith("expert") and n.endswith(".dat"))
    d = json.loads(files[at])
    for n in d["colorNotes"]:
        f(n)
    files[at] = json.dumps(d).encode()
    with zipfile.ZipFile(p, "w") as z:
        for n, b in files.items():
            z.writestr(n, b)


def raise_notes(n):
    n["y"] = 2 if n["y"] == 1 else n["y"]


def test_changes_teach_and_an_undo_takes_it_back(mine):
    with taste.watch(mine, "edit"):
        change(mine, raise_notes)
    a = taste.about()
    assert a["edits"] == a["steps"] == a["maps"] == 1 and a["gone"] == a["came"] > 20 and a["less"] and a["more"]
    assert all("middle" not in m["to"] for m in a["more"]) and a["less"][0]["gone"] >= 2
    lean = taste.leaning(*taste.counts())
    cells = np.arange(108) // 9 // 4
    assert lean.shape == (109, 108) and np.abs(lean).max() <= taste.MOST and lean[:, cells == 2].max() > 0.5 and lean[:, cells == 1].min() < -0.5
    with taste.watch(mine, "undo"):
        change(mine, lambda n: n.update(y=1 if n["y"] == 2 else n["y"]))
    assert taste.about() == dict(steps=0) and taste.hook(1.0) is None


def test_other_peoples_maps_and_unchanged_ones_teach_nothing(home, mine):
    other = make(home / "other.zip")
    for p, f in ((other, raise_notes), (mine, lambda n: None)):
        with taste.watch(p, "edit"):
            change(p, f)
    assert taste.about() == dict(steps=0)


def test_an_editor_save_counts_and_can_be_forgotten(mine):
    new = mine.parent.parent / "new.zip"
    new.write_bytes(mine.read_bytes())
    change(new, raise_notes)
    assert web.post("/api/library/Mine/edited", content=new.read_bytes()).status_code == 200
    assert web.get("/api/taste").json()["edits"] == 1
    assert web.delete("/api/taste").status_code == 200 and web.get("/api/taste").json() == dict(steps=0)


# mixes

def test_a_mix_in_words():
    got = style.parts("A b #1 @60 + C #2 @40")
    assert [(n, i) for n, i, _ in got] == [("A b", 1), ("C", 2)] and [round(s, 2) for *_, s in got] == [0.6, 0.4]
    assert style.parts("") == [] and style.parts("Somebody #7") == [("Somebody", 7, 1.0)]


def test_mixes_are_kept(home):
    v = "A #1 @50 + B #2 @50"
    assert web.post("/api/mixes", json=dict(name="Both", value=v)).json() == {"Both": v}
    assert web.get("/api/mixes").json() == {"Both": v}
    assert web.post("/api/mixes", json=dict(name="", value=v)).status_code == 400
    assert web.post("/api/mixes", json=dict(name="Both")).json() == {}


# one sound

def test_which_sound_where():
    whole, parts = follow.read("vocals; 0:30-1:00=drums; 2:00-2:10=all")
    assert whole == "vocals" and [tuple(p) for p in parts] == [(30.0, 60.0, "drums"), (120.0, 130.0, None)]
    assert follow.needed("drums") and not follow.needed("") and not follow.needed("all")
    with pytest.raises(ValueError):
        follow.read("kazoo")


def test_where_the_sound_is_silent_the_song_is_heard(monkeypatch):
    fps, mel = 50.0, np.full((1000, 4), 7.0, np.float32)
    db = np.r_[np.full(100, -10.0), np.full(100, -80.0)]  # ten times a second: ten seconds of it, then none
    assert follow.present(db)[:100].all() and not follow.present(db)[100:].any()
    assert follow.present(np.r_[db[:100], db[100:115], db[:85]]).all()  # a short gap is music


def test_settings_reach_the_command_line():
    a = settings.to_args(dict(follow="drums", follow_parts="0:30-1:00=vocals", practice="streams", taste=50), [dict(name="Expert", stars=7)], audio="a.ogg")
    assert a.follow == "drums; 0:30-1:00=vocals" and a.practice == "streams" and a.taste == 0.5
    with pytest.raises(ValueError):
        settings.to_args(dict(follow_parts="nonsense"), [dict(name="Expert", stars=7)], audio="a.ogg")


# practice

@pytest.mark.parametrize("skill", practice.SKILLS)
def test_every_step_asks_for_more(skill):
    parts = practice.steps(360, 180.0)
    assert 3 <= len(parts) <= 7 and [h for *_, h in parts] == sorted(h for *_, h in parts) and parts[-1][2] == 1
    got = practice.times(skill, np.arange(0, 360 * 48, 24), parts, 8.0, 0.5)
    for a, b, _ in parts[:-1]:
        assert not ((got >= (b - practice.REST) * 48 + 1) & (got < b * 48)).any()  # a rest before the next step
    if skill == "streams":
        def run(a, b):
            d = np.diff(got[(got >= a * 48) & (got < b * 48)])
            best = now = 0
            for x in d:
                now = now + 1 if x <= 12 else 0
                best = max(best, now)
            return best
        assert run(*parts[0][:2]) < run(*parts[-1][:2])
    else:
        lean = practice.leaning(skill)
        assert lean.shape == (109, 108) and lean.max() > 1 and practice.hook(skill, parts)


# levels

def test_who_is_meant():
    assert level.player_id("https://beatleader.com/u/123456/scores") == level.player_id(" 123456 ") == "123456"
    with pytest.raises(ValueError):
        level.player_id("https://example.com/x")


def test_stars_from_scores():
    rng = np.random.default_rng(0)
    plays = [(float(s), float(0.99 - 0.02 * s), float(40 * s), 0) for s in rng.uniform(4, 10, 80)]
    got = level.judge(plays)
    assert 3 <= got["comfortable"]["stars"] <= got["challenging"]["stars"] <= got["practice"]["stars"] <= 12
    assert level.judge(plays[:3]) is None


# publishing

def test_what_is_uploaded(mine):
    c = web.get("/api/library/Mine/publish").json()
    assert "AI" in c["description"] and "AI" in c["mapper"] and c["tags"] == ["Tech"] and any(x["state"] == "warn" and "play" in x["title"] for x in c["checks"])
    pic = io.BytesIO()
    Image.new("RGB", (640, 360), "red").save(pic, "PNG")
    was = mine.read_bytes()
    r = web.post("/api/library/Mine/publish", data=dict(request=json.dumps(dict(title="Song", artist="Band", mapper="Me"))), files=dict(cover=("a.png", pic.getvalue())))
    assert r.status_code == 200 and mine.read_bytes() == was
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        info = json.loads(z.read("Info.dat"))
        im = Image.open(io.BytesIO(z.read(info["_coverImageFilename"])))
        assert info["_songName"] == "Song" and info["_songAuthorName"] == "Band" and info["_levelAuthorName"].startswith("Me") and "AI" in info["_levelAuthorName"]
        assert im.width == im.height >= 256 and all("/" not in n for n in z.namelist())


def test_only_maps_made_here(home):
    make(home / "library" / "Other.zip")
    assert web.get("/api/library/Other/publish").status_code == 400


# the night

class Line(Queue):
    """A queue whose work is done the moment it isn't held."""
    def __init__(self):
        super().__init__()
        self.work = False

    def busy(self):
        return self.work


def until(f, secs=5):
    end = time.time() + secs
    while not f():
        assert time.time() < end, "took too long"
        time.sleep(0.01)


def test_a_night(monkeypatch):
    monkeypatch.setattr(night, "COUNT", 0.2)
    slept, trained, awake, q = [], [], [], Line()
    q.work = True
    monkeypatch.setattr(night, "sleep", lambda: slept.append(1))
    night.begin(q, time.time() + 0.3, lambda: trained.append(1), "sleep", lambda: False, awake.append, tick=0.01)
    assert night.view()["state"] == "waiting" and q.held
    until(lambda: night.view()["state"] == "maps")
    assert q.held is None and not trained
    q.work = False
    until(lambda: slept)
    assert trained == [1] and night.view()["state"] == "done" and awake[0] is True and awake[-1] is False


def test_a_night_called_off(monkeypatch):
    monkeypatch.setattr(night, "COUNT", 0.3)
    slept, q = [], Line()
    monkeypatch.setattr(night, "off", lambda: slept.append(1))
    night.begin(q, None, None, "off", tick=0.01)
    until(lambda: night.view()["state"] == "count")
    night.cancel(q)
    time.sleep(0.5)
    assert not slept and night.view() is None
    for bad in (dict(at=time.time() + 9 * 86400), dict(at=None)):
        with pytest.raises(ValueError):
            night.begin(q, **bad)


def test_training_that_cannot_start_is_said(monkeypatch):
    def bad():
        raise ValueError("no maps")
    q = Line()
    night.begin(q, None, bad, "nothing", tick=0.01)
    until(lambda: night.view()["state"] == "done")
    assert "no maps" in night.view()["error"]
    night.cancel(q)


def test_held_maps_wait():
    q, ran = Queue(), []
    from bsgen2.jobs import Job

    class Quick(Job):
        def work(self, loaded):
            ran.append(time.time())
    q.hold(time.time() + 0.4)
    t = time.time()
    q.add(Quick(SimpleNamespace(device="cpu"), "x", dict(kind="test")))
    until(lambda: ran)
    assert ran[0] - t >= 0.35


# other devices

@pytest.fixture
def phone(home):
    remote.state.update(code=None, wrong=0, shut=0.0)
    yield TestClient(remote.make(), base_url="http://192.168.1.5:7940")
    remote.state.update(code=None, wrong=0, shut=0.0)


def test_nothing_without_the_code(phone, mine):
    assert phone.get("/").status_code == 200 and phone.get("/phone.js").status_code == 200
    for path in ("/api/state", "/api/maps/Mine/zip", "/api/options", "/js/app.js"):
        assert phone.get(path).status_code == 401
    right = remote.code()
    assert phone.post("/api/pair", json=dict(code="000000" if right != "000000" else "111111")).status_code == 403
    r = phone.post("/api/pair", json=dict(code=right[:3] + " " + right[3:]))
    assert r.status_code == 200 and "HttpOnly" in r.headers["set-cookie"] and "samesite=strict" in r.headers["set-cookie"].lower()
    s = phone.get("/api/state").json()
    assert [m["name"] for m in s["maps"]] == ["Mine"] and phone.get("/api/maps/Mine/zip").content == mine.read_bytes()
    for path in ("/api/options", "/api/models", "/api/phone", "/api/library/Mine"):  # not part of it, let in or not
        assert phone.get(path).status_code == 404
    assert phone.delete("/api/maps/Mine/zip").status_code == 405
    text = (paths.HOME / "devices.json").read_text()
    assert r.cookies.get("bsgen2", "x") not in text  # only a hash is kept
    remote.forget()
    assert phone.get("/api/state").status_code == 401


def test_a_code_lets_one_in_and_guessing_stops(phone):
    right = remote.code()
    assert phone.post("/api/pair", json=dict(code=right)).status_code == 200
    assert phone.post("/api/pair", json=dict(code=right)).status_code == 403  # used up
    remote.state.update(code="123456", wrong=0)
    for _ in range(remote.TRIES):
        assert phone.post("/api/pair", json=dict(code="1")).status_code == 403
    assert phone.post("/api/pair", json=dict(code="123456")).status_code == 429


def test_websites_cannot_reach_it(phone):
    assert phone.get("/", headers=dict(host="evil.example")).status_code == 403
    right = remote.code()
    assert phone.post("/api/pair", json=dict(code=right), headers=dict(origin="http://evil.example")).status_code == 403
    assert not remote.near("8.8.8.8") and remote.near("192.168.1.9") and remote.near("::ffff:10.0.0.2")
    assert remote.literal("192.168.1.5:7940") and not remote.literal("evil.example:7940")


def test_it_is_off_until_turned_on(home):
    assert options.DEFAULTS["phone"] is False
    assert web.get("/api/phone").json()["on"] is False

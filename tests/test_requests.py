"""Opening maps in BeatLeader's replayer through the app, finding a YouTube login, and choosing which maps to download."""
import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from bsgen import youtube
from bsgen2 import paths, relay, server
from bsgen2.data import catalog, prepare

paths.ensure()
web = TestClient(server.app)


def test_viewer_gets_the_map_from_this_computer(monkeypatch):
    asked = []

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b"stage"
    monkeypatch.setattr(relay.urllib.request, "urlopen", lambda q, timeout=0: asked.append(q.full_url) or Reply())
    r = TestClient(relay.make(server.hosts, server.on_shelf, server.readable))
    (paths.LIBRARY / "Song #1 100%.zip").write_bytes(b"zip")
    (paths.LIBRARY / "Song #1 100% Expert.bsor").write_bytes(b"bsor")
    name = "thefirst.0123456789ab.bsenv.gz"
    try:
        m = r.get("/bsgen/library/Song%20%231%20100%25/map.zip")
        assert m.content == b"zip" and "connect-src 'self' blob: data:;" in m.headers["content-security-policy"]
        assert r.get("/bsgen/library/Song%20%231%20100%25/replay/Song%20%231%20100%25%20Expert.bsor").content == b"bsor"
        assert not asked  # nobody is told what is being watched
        assert r.get("/data/" + name).content == b"stage" and r.get("/data/" + name).content == b"stage"
        assert asked == [relay.STAGES + name]  # once, then kept
        for bad in ("/bsgen/library/nope/map.zip", "/bsgen/library/x/replay/models.json", "/data/..%2f..%2fmodels.json", "/data/evil.exe", "/proxy/api.beatleader.com/user"):
            assert r.get(bad).status_code == 404, bad
        assert r.get("/bsgen/library/nope/map.zip", headers={"host": "evil.example"}).status_code == 403
    finally:
        for p in paths.LIBRARY.glob("Song #1*"):
            p.unlink()
        (paths.HOME / "stages" / name).unlink(missing_ok=True)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    monkeypatch.setattr("sys.platform", "linux")
    return tmp_path


def firefox(home, name, cookies):
    p = home / ".mozilla/firefox" / name
    p.mkdir(parents=True)
    db = sqlite3.connect(p / "cookies.sqlite")
    db.execute("CREATE TABLE moz_cookies (host, name, value, path, expiry, isSecure, originAttributes)")
    db.executemany("INSERT INTO moz_cookies VALUES ('.youtube.com',?,'v','/',?,1,'')", [(c, int(time.time()) + 999) for c in cookies])
    db.commit(), db.close()
    return p


def chrome(home, start):
    p = home / ".config/google-chrome/Default/Network"
    p.mkdir(parents=True)
    db = sqlite3.connect(p / "Cookies")
    db.execute("CREATE TABLE cookies (host_key, name, value, encrypted_value)")
    db.execute("INSERT INTO cookies VALUES ('.youtube.com','SAPISID','',?)", (start,))
    db.commit(), db.close()


def test_auto_finds_the_signed_in_browser_and_profile(home, monkeypatch, tmp_path):
    assert youtube.logins() == []
    chrome(home, b"v20abc")
    signed = firefox(home, "a.signed", ["SAPISID"])
    firefox(home, "b.newer", ["PREF"])
    assert [(x["browser"], x["state"], x["profile"]) for x in youtube.logins()] == [("firefox", "ready", str(signed)), ("chrome", "locked", str(home / ".config/google-chrome/Default"))]
    seen = []
    monkeypatch.setattr(youtube, "_fetch", lambda y, u, f, x: seen.append(x) or ((f / "a.ogg", {}) if x else (None, "Sign in to confirm you're not a bot")))
    youtube.download("https://youtu.be/_BCb3xgT1cE", tmp_path / "out", browser="auto")
    assert seen == [{}, {"cookiesfrombrowser": ("firefox", str(signed))}]
    assert [(b["id"], b["state"]) for b in web.get("/api/youtube/browsers").json()] == [("firefox", "ready"), ("chrome", "locked")]


def test_auto_explains_a_locked_browser(home, monkeypatch, tmp_path):
    chrome(home, b"v20abc")
    monkeypatch.setattr(youtube, "_fetch", lambda *a: (None, "Sign in to confirm you're not a bot"))
    with pytest.raises(youtube.YouTubeError, match="wants a sign-in.*Chrome can't be read.*Firefox"):
        youtube.download("https://youtu.be/_BCb3xgT1cE", tmp_path / "out", browser="auto")


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    import pandas as pd
    base = dict(hash="h", song_author="A", level_author="M", uploader_name="Mapper", uploader_id=1, name="", description="", uploaded="2023-05-01T00:00:00Z", duration_s=180, bpm=170.0, automapper=False, declared_ai=None,
                scoresaber_ranked=False, beatleader_ranked=False, upvotes=300, downvotes=3, tags=["tech", "metal"], has_noodle=False, has_mapping_extensions=False, has_vivify=False)
    odd = [dict(), dict(tags=["speed"]), dict(tags=None, bpm=90.0), dict(beatleader_ranked=True, upvotes=5, downvotes=5), dict(uploader_name="Other"), dict(duration_s=30), dict(upvotes=20),
           dict(automapper=True), dict(tags=["ai", "tech"]), dict(uploaded="2026-12-01T00:00:00Z"), dict(uploaded="2019-01-01T00:00:00Z"), dict(declared_ai="Uploader")]
    monkeypatch.setattr(catalog, "vouched", lambda: (frozenset({1}), frozenset({0x15, 0x16})))
    odd += [dict(description="Honestly just a shitpost lol", tags=["dance-style"]), dict(tags=["comedy-meme"]), dict(uploader_id=9)]
    pd.DataFrame([dict(base, id=str(i), song_name=f"song number {i}", **o) for i, o in enumerate(odd)]).to_parquet(tmp_path / "maps.parquet")
    return tmp_path


@pytest.mark.parametrize("filters, want", [
    ({}, "01234"), ({"styles": ["tech"]}, "034"), ({"styles": ["speed"], "genres": ["metal"]}, ""), ({"genres": ["metal"]}, "034"), ({"bpm": [60, 120]}, "2"), ({"ranked": "beatleader"}, "3"),
    ({"ranked": "scoresaber"}, ""), ({"ranked": "unranked"}, "0124"), ({"mappers": "other, nobody"}, "4"), ({"minutes": [0.5, 1]}, "5"), ({"votes": 0}, "012346"), ({"years": [2018, 2019]}, "Q")])
def test_filters_choose_maps(snapshot, filters, want):
    want = {"10"} if want == "Q" else set(want)
    if filters.get("votes") == 0:
        filters = dict(filters, likes=70)
    assert {r["id"] for r in catalog.train_rows(snapshot, 100, filters=filters)} == want


def test_joke_maps_and_strangers_stay_out(snapshot):
    ids = lambda **f: {r["id"] for r in catalog.train_rows(snapshot, None, filters=dict(styles=["dance-style"], **f))} | {r["id"] for r in catalog.train_rows(snapshot, None, filters=dict(genres=["comedy-meme"], **f))}
    assert ids() == set() and ids(jokes=False) == {"12", "13"}  # a shitpost by a verified mapper is still one
    everyone = lambda **f: {r["id"] for r in catalog.train_rows(snapshot, None, filters=f)}
    assert "14" not in everyone() and "14" in everyone(vouched="any") and "14" not in everyone(vouched="verified")
    assert "3" in everyone() and everyone(not_mappers="Other") == everyone() - {"4"}
    assert everyone(words="number 2, nothing") == everyone() - {"2"} and everyone(not_genres=["metal"]) == {"1", "2"}
    assert len(everyone(per_mapper=5)) == 5 and len(everyone(per_mapper=2)) == 2


@pytest.mark.parametrize("text, joke", [("this is a shitpost", True), ("Shit post", True), ("[Joke] song", True), ("April Fools map", True), ("shitposters choir", False),
                                        ("the timing is cursed", False), ("League of Legends lol", False), ("a joke of a song, good map", False)])
def test_what_counts_as_a_joke_map(text, joke):
    assert bool(catalog.JOKES.search(text)) is joke


def test_maps_here_are_only_learned_from_when_they_pass(snapshot):
    """Changing the filters takes effect without downloading anything again."""
    diff = lambda name, **p: dict(name=name, stars=5.0, on_grid=1.0, n_beats=99, offset=0, plays=p)
    rows = [dict(id=i, song=f"s{i}", mapper="m", ranked=False, seconds=100, split=split, diffs=[diff("Expert"), diff("Easy", reset=99.0)])
            for i, split in [("0", "train"), ("12", "train"), ("14", "train"), ("99", "test")]]
    (snapshot / "index.jsonl").write_text("\n".join(map(json.dumps, rows)))
    from bsgen2.data import sets
    learned = lambda: {(d["id"], d["name"]) for s in ("train", "val") for d in sets.diffs(snapshot, s)}
    assert learned() == {("0", "Expert")}
    prepare.want(snapshot, dict(vouched="any", clean=False))
    assert learned() == {("0", "Expert"), ("0", "Easy"), ("14", "Expert"), ("14", "Easy")}
    prepare.want(snapshot, dict(vouched="any", levels=["Easy"]))
    assert learned() == set()
    assert len(sets.diffs(snapshot, "test")) == 2  # what results are measured on never changes


def test_filters_survive_nonsense():
    f = catalog.check({"stars": [99, "3"], "bpm": None, "styles": "tech", "ranked": "x", "likes": 900, "mappers": 5})
    assert f["vouched"] == "trusted" and f["jokes"] is True and catalog.check({"jokes": 0})["jokes"] is False
    assert f["stars"] == [3.0, 16.0] and f["bpm"] == [0, 400] and f["styles"] == [] and f["ranked"] == "any" and f["likes"] == 100 and f["mappers"] == "5"


def test_maps_outside_the_stars_are_tried_again_when_the_stars_change(tmp_path):
    p = tmp_path / "skipped.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in [dict(id="bad", why="song offset"), dict(id="easy", why="stars", stars=[2.0, 4.0])]))
    assert prepare.skipped(p, [7, 16]) == {"bad", "easy"}
    assert prepare.skipped(p, [3, 5]) == {"bad"} and prepare.skipped(p, None) == {"bad"}


def test_the_download_gets_the_filters(monkeypatch, tmp_path):
    ran = []

    class Done:
        pid = 0
        def __init__(self, cmd, **k): ran.append(cmd)
        def poll(self): return 0
        def wait(self, *a): return 0
    monkeypatch.setattr(server.subprocess, "Popen", Done)
    monkeypatch.setitem(server.train, "proc", None)
    r = web.post("/api/train/data", json={"maps": 50, "filters": {"styles": ["speed", "nope"], "stars": [8, 12]}})
    assert r.status_code == 200
    end = time.time() + 20
    while server.auto_running() and time.time() < end:  # it is started by a thread
        time.sleep(0.02)
    got = json.loads(ran[0][ran[0].index("--filters") + 1])
    assert got["styles"] == ["speed"] and got["stars"] == [8, 12] and "--maps" in ran[0]
    monkeypatch.setitem(server.train, "proc", None)


class Now:
    """Runs the work at once, in this process."""
    def __init__(self, *a): pass
    def __enter__(self): return self
    def __exit__(self, *a): pass

    def submit(self, fn, arg):
        from concurrent.futures import Future
        f = Future()
        f.set_result(fn(arg))
        return f


def test_downloading_goes_on_until_enough_maps_fit(monkeypatch, tmp_path):
    rows = [dict(id=str(i), hash="h", song=f"s{i}", author="", split="train") for i in range(30)]
    got = []

    def work(a):
        r, out, stars = a
        got.append(r["id"])
        s = 9.0 if int(r["id"]) % 3 == 0 else 4.0
        return (r["id"], dict(r, diffs=[dict(stars=s, name="Expert")]), None) if not stars or stars[0] <= s <= stars[1] else (r["id"], None, [s])
    from bsgen import hub
    monkeypatch.setattr(hub, "labeler_model", lambda: None)
    monkeypatch.setattr(catalog, "test_rows", lambda n: [])
    monkeypatch.setattr(catalog, "train_rows", lambda *a: rows)
    monkeypatch.setattr(catalog, "near_stars", lambda r, s: [x for x in r if x["id"] != "1"])
    monkeypatch.setattr(prepare, "ProcessPoolExecutor", Now)
    monkeypatch.setattr(prepare, "_work", work)
    said = []
    hard = {"stars": [8, 16]}
    assert len(prepare.prepare(4, tmp_path, 1, log=said.append, filters=hard)) == 4 and "1" not in got
    got.clear()
    assert len(prepare.prepare(4, tmp_path, 1, log=said.append, filters=hard)) == 4 and got == []  # nothing left to do
    assert len(prepare.prepare(6, tmp_path, 1, log=said.append)) == 6 and len(got) == 2  # now any stars will do
    prepare.prepare(99, tmp_path, 1, log=said.append, filters=hard)
    assert any("Loosen them" in x for x in said)


def test_the_built_in_replayer_is_complete():
    r = TestClient(relay.make(server.hosts, server.on_shelf, server.readable))
    page = r.get("/")
    assert page.status_code == 200 and (relay.HERE / "LICENSE").exists() and "BeatLeader-Replayer" in (relay.HERE / "SOURCE.md").read_text()
    for at in set(__import__("re").findall(r'(?:src|href)="\.?/?([^"#?:]+\.(?:js|css|wasm))"', page.text)):
        got = r.get("/" + at)
        assert got.status_code == 200, at
    wasm = next((relay.HERE / "_app").rglob("bsr_web_bg*.wasm")).relative_to(relay.HERE).as_posix()
    assert r.get("/" + wasm).headers["content-type"] == "application/wasm"


def test_the_bot_has_a_name_and_picture_in_the_replayer():
    r = TestClient(relay.make(server.hosts, server.on_shelf, server.readable))
    page = r.get("/").text
    assert page.startswith("<!") and page.count("BSGen bot") == 1 and "data:image/svg+xml;base64," in page
    assert "BSGen bot" not in (relay.HERE / "index.html").read_text(encoding="utf-8")

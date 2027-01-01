"""Returning parts, weak spots, mapping like somebody, the editor, and the app without git."""
import io
import json
import urllib.error
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient

from bsgen import hub, sample, tokens
from bsgen2 import getapp, mend, modes, options, paths, redo, relay, server, style
from bsgen2.data import catalog
from test_modes import make, read, song  # noqa: F401

web = TestClient(server.app, base_url="http://127.0.0.1")


def events(rows):
    """[(tick, hand, cell, cut)] as the sampler writes them."""
    ev = np.zeros(len(rows), tokens.EVENT_DTYPE)
    ev["kind"], ev["shape"] = tokens.NOTE, -1
    for i, (t, h, c, d) in enumerate(rows):
        ev["tick"][i], ev["hand"][i], ev["cell"][i], ev["dir"][i] = t, h, c, d
    return ev


# returning parts

def test_a_mirror_twice_is_the_same_map():
    ev = events([(0, 0, 1, 1), (24, 1, 2, 4), (48, 0, 5, 8), (72, 1, 7, 3)])
    once = tokens.mirror(ev)
    assert list(once["hand"]) == [1, 0, 1, 0] and list(once["cell"]) == [2, 1, 6, 4] and list(once["dir"]) == [1, 5, 8, 2]
    assert np.array_equal(tokens.mirror(once), ev)


def test_a_part_returns_from_one_place_and_one_way_round():
    rng, lo = np.random.default_rng(0), sample.MEM_BEATS
    part = rng.normal(size=(64, 6))
    prints = np.vstack([part, rng.normal(size=(64, 6)), part, rng.normal(size=(64, 6)), part])
    for share, flips in ((0.0, {False}), (1.0, {True}), (0.5, {False, True})):
        r, seen = sample.Returns(share), []
        for start in (128, 256):
            blocks = range(start, start + 64 - lo + 1, sample.COPY_BLOCK)
            found = [(s, m, f) for s, (m, _, f) in ((s, r.pick(prints, 0, s, 0)) for s in blocks) if m is not None]
            assert len(found) > 1 and len({s - m for s, m, _ in found}) == 1 and len({f for *_, f in found}) == 1
            seen.append(found[0][2])
        assert set(seen) == flips


# weak spots

GRID = np.arange(65) * 0.5
GOOD = [(t * 24, 1, 2, 1 if t % 2 else 0) for t in range(8, 100)]


def test_only_the_weak_spot_is_written_again():
    ev = events(GOOD[:34] + [(t, h, c, 1 - d) for t, h, c, d in GOOD[34:]])  # down after down, and nothing shows why
    assert [k for _, k, _ in mend.weak(ev, GRID, 0.0, 16.0)] == ["surprise"]
    spot = mend.weak(ev, GRID, 0.0, 16.0)[0][0]

    def write(before, a, b, judge, turn):
        now = ev[(ev["tick"] >= a * 48) & (ev["tick"] < b * 48)]
        bombs = events([(spot - 12, 1, 2, -1), (spot - 12, 1, 1, -1)])
        bombs["kind"], bombs["hand"] = tokens.BOMB, 2
        drafts = [now, np.sort(np.concatenate([now, bombs]), order="tick")]
        likes = judge(before, drafts)
        return drafts[int(np.argmax(likes))]
    new, parts, gone, left = mend.mend(ev, write, GRID, 0.0, 16.0, 64)
    assert len(parts) == 1 and parts[0][0] * 48 <= spot < parts[0][1] * 48 and sum(gone.values()) == 1 and not left
    assert np.array_equal(new[new["kind"] == tokens.NOTE], ev) and "1 written again" in mend.said(parts, gone, left)


def test_what_gets_no_better_stays():
    ev = events(GOOD[:33] + [(t, h, c, 1 - d) for t, h, c, d in GOOD[33:]])
    new, parts, _, left = mend.mend(ev, lambda before, a, b, judge, turn: ev[:0], GRID, 0.0, 16.0, 64)  # leaving the notes out doesn't count
    assert np.array_equal(new, ev) and not parts and left == 1


# like somebody

def doc(n, mapper=7, **more):
    return dict(id=str(n), uploader=dict(id=mapper), metadata=dict(songName=f"Song {n}", duration=120), stats=dict(upvotes=100 - n, score=.9), versions=[dict(hash=f"{n:040x}", diffs=[dict(characteristic="Standard", ne=False, me=False)], state="Published")], **more)


@pytest.fixture
def mapper(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "HOME", tmp_path / "home")
    kept = make(tmp_path / "theirs.zip", n=200).read_bytes()
    monkeypatch.setattr(style, "best", lambda who, name: [doc(n) for n in range(6)])
    monkeypatch.setattr(style, "Remote", lambda url: io.BytesIO(kept))
    return style.learn(7, "Somebody")


def test_the_name_and_number():
    assert style.split("Some body #7") == ("Some body", 7) and style.split("joetastic") == ("joetastic", None) and style.split("") == ("", None) and style.split("a #1 #22") == ("a #1", 22)


def test_learning_once(mapper, monkeypatch):
    assert mapper["maps"] == 6 and mapper["notes"] == 1200
    monkeypatch.setattr(style, "best", lambda *a: pytest.fail("asked again"))
    assert style.learn(7, "Somebody")["notes"] == 1200


def test_steering_leans_to_what_they_do(mapper):
    told, hook, about = style.steering("Somebody #7", known=("joetastic",))
    assert told is None and hook and len(about) == 1 and about[0]["rows"] and about[0]["share"] == 1
    moves, d = style.load(7)
    lean = style.leaning(moves, d["rows"])
    used = moves.sum(0) > 0
    assert lean.shape == (109, 108) and np.isfinite(lean).all() and lean[108][used].mean() > 0.5 > 0 > lean[108][~used].mean()
    r = style.rates(d["rows"], 6.0)
    assert set(r) == {"hps", "tech", "pass"} and all(0.3 < v < 3 for v in r.values())
    assert style.steering("Somebody #7", amount=0)[1] is None
    assert style.steering("Joetastic", known=("joetastic",)) == ("joetastic", None, None)


def test_too_few_maps_or_no_internet(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "HOME", tmp_path)
    monkeypatch.setattr(style, "best", lambda who, name: [doc(1)])
    with pytest.raises(ValueError, match="too few maps"):
        style.learn(8, "New")

    def off(*a, **k):
        raise urllib.error.URLError("off")
    monkeypatch.undo()
    monkeypatch.setattr(paths, "HOME", tmp_path)
    monkeypatch.setattr(catalog.urllib.request, "urlopen", off)
    monkeypatch.setattr(catalog.time, "sleep", lambda s: None)
    with pytest.raises(ValueError):
        style.learn(8, "New")
    r = web.get("/api/people")
    assert r.status_code == 502 and "BeatSaver" in r.json()["detail"]


def test_the_list(monkeypatch):
    asked = []

    def answer(url, **k):
        asked.append(url)
        return dict(docs=[dict(id=7, name="Somebody", avatar="https://elsewhere.example/a.png", stats=dict(totalMaps=9, totalUpvotes=50)), dict(id=8, name="Nobody", stats=dict(totalMaps=0))])
    monkeypatch.setattr(catalog, "get_json", answer)
    monkeypatch.setattr(hub, "fetch", lambda *n: pytest.fail("the list must not wait for a model to download"))
    got = web.get("/api/people", params=dict(q="some body", sort="maps")).json()
    assert [p["name"] for p in got["people"]] == ["Somebody"] and not got["more"] and got["people"][0]["pic"] is None  # no pictures from other sites
    assert "q=some+body" in asked[0] and "sort=MAPS" in asked[0]


# the editor

def edited(path, **change):
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    d = json.loads(files["ExpertStandard.dat"])
    d["colorNotes"] = d["colorNotes"][:-10]
    files["ExpertStandard.dat"] = json.dumps(d).encode()
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, x in {**files, **change}.items():
            z.writestr(n, x)
    return b.getvalue()


def test_saving_from_the_editor_and_taking_it_back(song):  # noqa: F811
    modes.put(song, ["OneSaber", "NoArrows"])
    inside = lambda: {n: zipfile.ZipFile(song).read(n) for n in zipfile.ZipFile(song).namelist()}
    before = inside()
    assert redo.replace(song, edited(song)) == ["Expert"]
    assert len(read(song)[0].notes) == 150 and len(read(song, "NoArrows")[0].notes) == 150  # the other modes follow
    assert redo.replace(song, song.read_bytes()) == []
    redo.undo(song), redo.undo(song)
    assert len(read(song)[0].notes) == 160 and inside() == before


@pytest.mark.parametrize("data", [b"no zip", "outside", "empty"])
def test_a_broken_edit_changes_nothing(song, data):  # noqa: F811
    before = song.read_bytes()
    if data == "outside":
        data = edited(song, **{"../evil.py": b"x"})
    elif data == "empty":
        b = io.BytesIO()
        zipfile.ZipFile(b, "w").close()
        data = b.getvalue()
    with pytest.raises(ValueError):
        redo.replace(song, data)
    assert song.read_bytes() == before and not redo.steps_back(song)


def test_the_editor_page():
    page = TestClient(relay.app, base_url="http://127.0.0.1") if hasattr(relay, "app") else None
    here = paths.PKG / "web_replayer" if hasattr(paths, "PKG") else paths.ROOT / "bsgen2" / "web_replayer"
    assert (here / "editor.html").exists() and "bsgen:map" in relay.EDIT and "bsgen:save" in relay.EDIT
    if page:
        got = page.get("/editor")
        assert got.status_code == 200 and "bsgen:map" in got.text


# the app without git

def version(**more):
    return {"launch.py": b"1", "requirements.txt": b"", "bsgen2/__main__.py": b"", "gone.txt": b"old", **more}


def packed(files, commit):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.comment = commit.encode()
        for n, d in files.items():
            z.writestr(f"bsgen-2-{commit}/{n}", d)
    return b.getvalue()


@pytest.fixture
def installed(tmp_path, monkeypatch):
    here = tmp_path / "app"
    new = version(**{"launch.py": b"2", "new/file.txt": b"new"})
    del new["gone.txt"]
    monkeypatch.setattr(options.paths, "ROOT", here)
    monkeypatch.setattr(server, "running", dict(id="x"))
    there = dict(zip=packed(version(), "a" * 40))

    def answer(url, *a, **k):
        if "codeload" in url:
            return io.BytesIO(there["zip"])
        if "compare" in url:
            return io.BytesIO(json.dumps(dict(commits=[dict(parents=[1], commit=dict(message="Two\n\nmore")), dict(parents=[1, 2], commit=dict(message="Merge"))])).encode())
        return io.BytesIO(b"b" * 40)
    monkeypatch.setattr(getapp, "_open", answer)
    getapp.update(here)
    (here / "workspace").mkdir(), (here / "workspace" / "map.zip").write_text("mine"), (here / "my notes.txt").write_text("mine")
    there["zip"] = packed(new, "b" * 40)
    return here, there


def test_updating_without_git(installed):
    here, _ = installed
    assert web.post("/api/update-check").json()["news"] == ["Two"] and options.build()["commit"] == "a" * 7
    got = web.post("/api/update").json()
    assert got["state"] == "updated" and got["news"] == ["Two"] and options.build()["commit"] == "b" * 7
    assert (here / "launch.py").read_text() == "2" and (here / "new/file.txt").exists() and not (here / "gone.txt").exists() and not (here / "replaced").exists()
    assert (here / "workspace/map.zip").read_text() == (here / "my notes.txt").read_text() == "mine"
    assert options.update()["state"] == "newest"


def test_changed_files_stop_an_update_but_not_a_repair(installed):
    here, _ = installed
    (here / "launch.py").write_text("changed")
    r = web.post("/api/update")
    assert r.status_code == 400 and "launch.py" in r.json()["detail"] and (here / "launch.py").read_text() == "changed"
    (here / "requirements.txt").unlink()
    getapp.update(here, repair=True)
    assert (here / "launch.py").read_text() == "2" and (here / "requirements.txt").exists()
    assert [p.read_text() for p in (here / "workspace").glob("changed files */launch.py")] == ["changed"]


def test_a_failed_update_puts_everything_back(installed, monkeypatch):
    here, _ = installed
    was = {p: p.read_bytes() for p in here.rglob("*") if p.is_file()}
    write = getapp.Path.write_bytes

    def full(p, data):
        if p.name == "file.txt":
            raise OSError("No space left")
        return write(p, data)
    monkeypatch.setattr(getapp.Path, "write_bytes", full)
    r = web.post("/api/update")
    assert r.status_code == 400 and "as it was" in r.json()["detail"]
    assert {p: p.read_bytes() for p in here.rglob("*") if p.is_file()} == was


@pytest.mark.parametrize("name", ["../x", "workspace/x", "C:/x", ".venv/x", "a\\..\\x"])
def test_downloads_stay_in_their_folder(installed, name):
    here, there = installed
    there["zip"] = packed(version(**{name: b"x"}), "c" * 40)
    with pytest.raises(ValueError, match="where none should be"):
        getapp.update(here)


def test_the_installer_does_not_take_over_other_folders():
    text = (getapp.Path(__file__).parents[1] / "installer/setup.nsi").read_text()
    assert "RequestExecutionLevel user" in text and "!insertmacro OURS" in text and "bsgen2-folder.txt" in text.split('Section "Uninstall"')[1]

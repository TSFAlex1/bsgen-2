import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from bsgen2 import paths, server

paths.ensure()
web = TestClient(server.app)


def test_pages_and_files_are_served():
    assert "BSGen 2" in web.get("/").text
    for p in ("style.css", "js/app.js", "js/viewer.js", "fonts/barlow-latin-400-normal.woff2"):
        assert web.get("/" + p).status_code == 200


def test_meta_lists_the_settings():
    m = web.get("/api/meta").json()
    assert len(m["difficulties"]) == 5 and len(m["njs"]) == 33 and m["groups"] and m["presets"]


def test_other_sites_cannot_drive_the_app():
    assert web.post("/api/train/data", json={}, headers={"origin": "http://evil.example"}).status_code == 403
    assert web.get("/api/meta", headers={"host": "evil.example"}).status_code == 403


@pytest.mark.parametrize("name", ["../../etc/passwd", "..%2f..%2fetc%2fpasswd", "nope"])
def test_library_stays_in_its_folder(name):
    assert web.get(f"/api/library/{name}/zip").status_code == 404


def test_bad_uploads_are_explained():
    r = web.post("/api/songs", files={"file": ("notes.txt", b"hello")})
    assert r.status_code == 400 and "isn't supported" in r.json()["detail"]
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("a.txt", "x")
    assert web.post("/api/library", files={"file": ("a.zip", z.getvalue())}).status_code == 400
    assert web.post("/api/jobs", data={"request": json.dumps(dict(levels=[dict(name="Hard", stars=5)]))}).status_code == 400


def test_models_can_be_switched():
    r = web.post("/api/models", json={"critic": "base"}).json()
    assert next(m for m in r["models"] if m["kind"] == "critic")["using"] == "base"
    web.post("/api/models", json={"critic": "auto"})


def test_training_page_works_without_data():
    d = web.get("/api/train").json()
    assert d["maps"] == 0 and [s["id"] for s in d["steps"]] == ["data", "replays", "rhythm", "map", "phrases", "player", "check", "fakes", "critic"]


def test_other_sites_cannot_read_maps():
    (paths.LIBRARY / "one.zip").write_bytes(b"0123456789")
    (paths.LIBRARY / "one Expert.bsor").write_bytes(b"0123456789")
    try:
        for origin in ("https://example.com", "https://replayer.beatleader.com"):
            assert "access-control-allow-origin" not in web.get("/api/library/one/zip", headers={"origin": origin}).headers
            assert web.post("/api/library/one/watch/Expert", headers={"origin": origin}).status_code == 403
        w = web.get("/api/library/one/watch/Expert").json()
        assert w["state"] == "ready" and w["replay"].endswith(".bsor") and web.get("/" + w["replay"]).status_code == 200
        assert web.get("/api/library/one/watch/Hard").json()["state"] == "none"
        assert web.post("/api/library/one/watch/..", headers={}).status_code in (400, 404, 405)
    finally:
        (paths.LIBRARY / "one.zip").unlink(), (paths.LIBRARY / "one Expert.bsor").unlink()


def test_older_maps_are_made_readable_for_the_replayer():
    p = paths.LIBRARY / "old.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("Info.dat", json.dumps({"_songName": "千本桜 7★"}))
        z.writestr("song.egg", b"abc")
    try:
        names = lambda r: zipfile.ZipFile(io.BytesIO(r.content))
        from bsgen2 import relay
        z = names(TestClient(relay.make(server.hosts, server.on_shelf, server.readable)).get("/bsgen/library/old/map.zip"))
        assert "千本桜 7★" in z.read("Info.dat").decode() and z.read("song.egg") == b"abc"
        assert web.get("/api/library/old/zip").content == p.read_bytes()
    finally:
        p.unlink()

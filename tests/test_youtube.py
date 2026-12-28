import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from bsgen import youtube
from bsgen2 import paths, server

paths.ensure()
web = TestClient(server.app)
URL = "https://youtu.be/_BCb3xgT1cE"
BOT = "ERROR: [youtube] _BCb3xgT1cE: Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies for the authentication."
row = lambda host, name: f"{host}\tTRUE\t/\tTRUE\t{int(time.time()) + 9999}\t{name}\tsecret"
GOOD = "\n".join(["# Netscape HTTP Cookie File", row(".youtube.com", "SAPISID"), "#HttpOnly_" + row(".youtube.com", "SID"),
                  row(".mybank.com", "session"), row("notyoutube.com", "x")])


@pytest.fixture
def tries(monkeypatch):
    seen = []

    def fetch(yt_dlp, url, folder, extra):
        seen.append(extra)
        return (folder / "a.ogg", {}) if extra else (None, BOT)
    monkeypatch.setattr(youtube, "_fetch", fetch)
    monkeypatch.delenv("BSGEN_COOKIES_FROM_BROWSER", raising=False)
    return seen


def test_login_is_only_used_after_youtube_asks(tries, tmp_path):
    assert youtube.download(URL, tmp_path, browser="firefox")[0]
    assert tries == [{}, {"cookiesfrombrowser": ("firefox",)}]
    tries.clear()
    assert youtube.download(URL, tmp_path, cookies="c.txt")[0]
    assert tries == [{}, {"cookiefile": "c.txt"}]


def test_without_a_login_it_says_what_to_do(tries, tmp_path):
    with pytest.raises(youtube.YouTubeError, match="YouTube wants a sign-in.*Set up the YouTube login"):
        youtube.download(URL, tmp_path)
    assert tries == [{}]


def test_only_youtube_cookies_are_kept():
    kept = youtube.youtube_cookies(GOOD)
    assert "SAPISID" in kept and "#HttpOnly_.youtube.com" in kept and "mybank" not in kept and "notyoutube" not in kept
    for bad in ("[]", row(".mybank.com", "SAPISID"), row(".youtube.com", "PREF")):
        with pytest.raises(ValueError):
            youtube.youtube_cookies(bad)


def test_the_app_keeps_the_login_to_itself(monkeypatch):
    r = web.post("/api/youtube/cookies", files={"file": ("cookies.txt", GOOD)})
    assert r.json() == {"use": "file", "file": True} and "secret" not in r.text
    jobs = []
    monkeypatch.setattr(server.queue, "add", lambda j: jobs.append(j) or j)
    ask = {"request": '{"youtube": "%s", "levels": [{"name": "Expert", "stars": 7}]}' % URL}
    r = web.post("/api/jobs", data=ask)
    assert r.status_code == 200 and jobs[0].args.cookies == str(server.COOKIES) and "youtube_cookies" not in r.text
    assert web.post("/api/youtube", json={"use": "firefox"}).json() == {"use": "firefox", "file": False}
    assert not server.COOKIES.exists()
    web.post("/api/jobs", data=ask)
    assert jobs[1].args.cookies_from_browser == "firefox" and jobs[1].args.cookies is None
    assert web.post("/api/youtube", json={"use": "netscape"}).status_code == 400
    assert web.post("/api/youtube", json={"use": "none"}, headers={"origin": "http://evil.example"}).status_code == 403
    web.post("/api/youtube", json={"use": "none"})


def test_yt_dlp_reads_both_kinds(tmp_path, monkeypatch):
    """With the real yt-dlp: a cookies.txt as we write it, a Firefox profile, and a browser that isn't there."""
    import yt_dlp
    f = tmp_path / "c.txt"
    f.write_text(youtube.youtube_cookies(GOOD))
    with yt_dlp.YoutubeDL({"quiet": True, "cookiefile": str(f)}) as y:
        assert {c.name for c in y.cookiejar} == {"SAPISID", "SID"}
    p = tmp_path / "ff" / "abc.default"
    p.mkdir(parents=True)
    db = sqlite3.connect(p / "cookies.sqlite")
    db.execute("CREATE TABLE moz_cookies (host, name, value, path, expiry, isSecure, originAttributes)")
    db.execute("INSERT INTO moz_cookies VALUES ('.youtube.com','SAPISID','secret','/',?,1,'')", (int(time.time()) + 9999,))
    db.commit(), db.close()
    with yt_dlp.YoutubeDL({"quiet": True, "cookiesfrombrowser": ("firefox", str(p))}) as y:
        assert [c.name for c in y.cookiejar] == ["SAPISID"]
    monkeypatch.setenv("HOME", str(tmp_path / "nobody")), monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "nobody"))
    got = youtube._fetch(yt_dlp, URL, tmp_path, {"cookiesfrombrowser": ("vivaldi",)})
    assert got[0] is None and "No Vivaldi logins were found" in youtube.why_not(got[1], "vivaldi"), got


def test_locked_browsers_point_to_firefox():
    for said in ("ERROR: Failed to decrypt with DPAPI.", "Could not copy Chrome cookie database."):
        assert "choose Firefox" in youtube.why_not(said, "chrome")

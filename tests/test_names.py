import io
import json
import shutil
import subprocess
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bsgen import artwork, names, youtube
from bsgen2 import paths, server, whose

paths.ensure()
web = TestClient(server.app)


@pytest.mark.parametrize("text, channel, want", [
    ("Queen - Bohemian Rhapsody (Official Video Remastered)", "Queen Official", ("Bohemian Rhapsody", "Queen")),
    ("Adele - Hello", "AdeleVEVO", ("Hello", "Adele")),
    ("Never Gonna Give You Up - Rick Astley", "Rick Astley", ("Never Gonna Give You Up", "Rick Astley")),
    ("BTS 'Dynamite' Official MV", "HYBE LABELS", ("Dynamite", "BTS")),
    ("YOASOBI「アイドル」 Official Music Video", "Ayase / YOASOBI", ("アイドル", "YOASOBI")),
    ("【MV】ヨルシカ - ただ君に晴れ (MUSIC VIDEO)", "ヨルシカ", ("ただ君に晴れ", "ヨルシカ")),
    ("Warriyo - Mortals (feat. Laura Brehm) | Future Trap | NCS - Copyright Free Music", "NoCopyrightSounds", ("Mortals", "Warriyo")),
    ("Bad Guy by Billie Eilish (Lyrics)", "7clouds", ("Bad Guy", "Billie Eilish")),
    ("Tyler, The Creator - See You Again ft. Kali Uchis", "", ("See You Again", "Tyler, The Creator")),
    ("Daft_Punk_-_One_More_Time", "", ("One More Time", "Daft Punk")),
    ("01 - Daft Punk - One More Time_320kbps", "", ("One More Time", "Daft Punk")),
    ("Linkin Park - Hybrid Theory - 08 - In the End", "", ("In the End", "Linkin Park")),
    ("Rick Astley - Never Gonna Give You Up [dQw4w9WgXcQ]", "", ("Never Gonna Give You Up", "Rick Astley")),
    ("Ed Sheeran - Shape of You (Galantis Remix) [Official Audio]", "", ("Shape of You (Galantis Remix)", "Ed Sheeran")),
    ("Queen-Bohemian_Rhapsody", "", ("Bohemian Rhapsody", "Queen")),
    ("a-ha - Take On Me (1)", "", ("Take On Me", "a-ha")),
    ("99 Luftballons", "", ("99 Luftballons", "")), ("24K Magic", "", ("24K Magic", "")), ("Video Killed the Radio Star", "", ("Video Killed the Radio Star", ""))])
def test_names_are_read_from_files_and_videos(text, channel, want):
    assert names.guesses(text, channel)[0] == want


song = lambda title, artist, seconds, cover="u": dict(title=title, artist=artist, seconds=seconds, cover=cover, small=cover, source="Deezer", album="")
QUEEN = song("Bohemian Rhapsody - Remastered 2011", "Queen", 354)


def test_only_a_song_that_fits_is_taken():
    g = names.guesses
    found = lambda text, songs, s=354.5: artwork.match(songs, g(text), s)[0]
    others = [song("Bohemian Rhapsody", "Panic! At The Disco", 362), song("Bohemian Rhapsody (Karaoke Version)", "Queen", 354), song("Bohemian Rhapsody (Live)", "Queen", 354)]
    assert found("Queen - Bohemian Rhapsody (Official Video)", [*others, QUEEN]) is QUEEN
    assert found("Bohemian Rhapsody - Queen", [*others, QUEEN]) is QUEEN  # the other way round
    assert found("queen-bohemian-rhapsody", [*others, QUEEN]) is QUEEN
    assert found("Bohemian Rhapsody", [QUEEN]) is QUEEN
    assert found("Bohemian Rhapsody", [QUEEN], 300) is None  # only a name, and another length
    assert found("Bohemian Rhapsody", [QUEEN, song("Bohemian Rhapsody", "Somebody", 355)]) is None  # could be either
    assert found("Queen - Bohemian Rhapsody", others) is None and found("Queen - Bohemian Rhapsody (Live)", [QUEEN]) is None
    assert found("Nobody - Something", [QUEEN]) is None
    idol = song("Idol", "YOASOBI", 213)
    assert found("YOASOBI「アイドル」", [idol], 213.4) is idol and found("YOASOBI「アイドル」", [idol], 250) is None
    assert artwork.spelled(QUEEN) == ("Bohemian Rhapsody", "Queen")


def jpg(size, color="red"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def online(monkeypatch):
    asked = []
    monkeypatch.setattr(artwork, "deezer", lambda words: asked.append(words) or ([QUEEN, song("Another One", "Queen", 200)] if "ueen" in words else []))
    monkeypatch.setattr(artwork, "apple", lambda words: [])
    monkeypatch.setattr(artwork, "musicbrainz", lambda *a: [])
    monkeypatch.setattr(artwork, "_download", lambda url: jpg((600, 600), "blue"))
    return asked


def blue(picture):
    r, _, b = Image.open(io.BytesIO(picture)).convert("RGB").getpixel((5, 5))
    return b > 200 > r


def test_which_cover_is_used(online):
    g = [("Bohemian Rhapsody", "Queen")]
    assert artwork.identify(g, 354, jpg((500, 500)))["from"] == "file"
    frame = artwork.identify(g, 354, jpg((1280, 720)))  # a video's picture is only used when there is no cover
    assert frame["from"] == "Deezer" and blue(frame["cover"])
    assert artwork.identify([("Xyz", "Abc")], 354, jpg((1280, 720)))["from"] == "file"
    online.clear()
    off = artwork.identify(g, 354, None, offline=True)
    assert off["cover"] is None and not online


def test_a_slow_or_broken_search_does_not_lose_the_map(monkeypatch):
    monkeypatch.setattr(artwork, "PATIENCE", .05)
    monkeypatch.setattr(artwork, "search", lambda *a: time.sleep(.5) or (None, []))
    assert artwork.finish(artwork.start([("a", "b")]))[1] is None
    monkeypatch.setattr(artwork, "search", lambda *a: 1 / 0)
    assert artwork.finish(artwork.start([("a", "b")]))[0] == artwork.plain()


def sound(path, **tags):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=440:duration=2", *(x for k, v in tags.items() for x in ("-metadata", f"{k}={v}")), str(path)], check=True)
    return path


def test_tags_are_only_trusted_when_they_say_something(tmp_path):
    read = lambda p, n=None: artwork.read(p, n)["guesses"][0]
    assert read(sound(tmp_path / "Queen - Bohemian Rhapsody.mp3", title="Track 01", artist="Unknown Artist")) == ("Bohemian Rhapsody", "Queen")
    assert read(sound(tmp_path / "b.mp3", title="Queen - Bohemian Rhapsody (Official Video)", artist="Queen Official")) == ("Bohemian Rhapsody", "Queen Official")
    assert read(sound(tmp_path / "c.mp3", title="Bohemian Rhapsody", artist="Queen")) == ("Bohemian Rhapsody", "Queen")
    assert read(sound(tmp_path / "x_y_.mp3"), "Queen - Bohemian Rhapsody [Official Video].mp3") == ("Bohemian Rhapsody", "Queen")
    v = sound(tmp_path / "youtube_abcdefghijk.ogg")
    youtube._retag(v, dict(title="Hello [Official 4K]", channel="AdeleVEVO"))
    assert read(v) == ("Hello", "Adele")
    youtube._retag(v, dict(title="x", track="EARFQUAKE", artists=["Tyler, The Creator", "B"], channel="Tyler - Topic"))
    assert read(v) == ("EARFQUAKE", "Tyler, The Creator")


def test_tags_and_covers_are_read_without_ffprobe(tmp_path, monkeypatch):
    """The app's own ffmpeg comes alone, so on most Windows computers there is no ffprobe."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/ffmpeg").symlink_to(shutil.which("ffmpeg"))
    (tmp_path / "c.jpg").write_bytes(jpg((500, 500)))
    made = []
    for kind in ("mp3", "m4a", "flac", "ogg"):
        p = sound(tmp_path / f"plain.{kind}")
        made.append(tmp_path / f"song.{kind}")
        cover = ["-i", str(tmp_path / "c.jpg"), "-map", "0:a", "-map", "1:v", "-c:v", "copy", "-disposition:v", "attached_pic"] if kind != "ogg" else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), *cover, "-metadata", "title=Don't; Stop = Me #1", "-metadata", "artist=Queen", str(made[-1])], check=True)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    for p in made:
        r = artwork.read(p)
        assert (r["title"], r["artist"], round(r["seconds"])) == ("Don't; Stop = Me #1", "Queen", 2), p
        assert bool(r["picture"]) == (p.suffix != ".ogg")


def test_the_person_can_say_which_song_it_is(online, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "listen", lambda s, look=True: (whose.read(s, look), s.update(state="ready")))
    p = sound(tmp_path / "a.mp3")

    def add(name, look=True):
        s = web.post(f"/api/songs?look={str(look).lower()}", files=dict(file=(name, p.read_bytes()))).json()
        for _ in range(60):
            s = web.get(f"/api/songs/{s['id']}").json()
            if s.get("names") not in (None, "looking"):
                return s
            time.sleep(.05)
        raise AssertionError(s)
    s = add("Queen - Bohemian Rhapsody [Official Video].mp3")
    assert (s["title"], s["artist"], s["names"]) == ("Bohemian Rhapsody", "Queen", "found") and not any(k[0] == "_" or k == "path" for k in s)
    at = f"/api/songs/{s['id']}"
    assert blue(web.get(at + "/cover").content) and blue(web.get(at + "/options/0").content) and web.get(at + "/options/9").status_code == 404
    a = SimpleNamespace(title=None, artist=None, cover=None)
    whose.give(server.songs[s["id"]], a)
    assert (a.title, a.artist, a.known) == ("Bohemian Rhapsody", "Queen", True) and blue(open(a.cover, "rb").read())
    assert len(web.post(at + "/find", json=dict(title="Another One", artist="Queen")).json()["options"]) == 2
    say = lambda files=None, **r: web.post(at + "/names", data=dict(request=json.dumps(r)), files=files)
    got = say(title="My name", artist="", files=dict(cover=("c.jpg", jpg((300, 300))))).json()
    assert (got["title"], got["artist"], got["names"]) == ("My name", "", "yours") and not blue(web.get(at + "/cover").content)
    assert blue(open(a.cover, "rb").read())  # a map that waits keeps the cover it was ordered with
    assert say(title="x", option=0).json()["missed"] is False and blue(web.get(at + "/cover").content)
    assert [say(title="").status_code, say(title="x", option=7).status_code, say(title="x", files=dict(cover=("c.jpg", b"no"))).status_code] == [400] * 3
    online.clear()
    quiet = add("Queen - Song.mp3", look=False)
    assert quiet["names"] == "off" and quiet["title"] == "Song" and not online

"""The statistics of a replay, and the pp its score would be worth."""
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from bsgen import beatmap, bsor, export, scorestats
from bsgen2 import paths, replaystats, server

paths.ensure()
web = TestClient(server.app)
# a map and a score on BeatLeader in December 2026
MAP = {"acc": 11.295926, "tech": 4.9272676, "predicted": 0.97408867, "sliders": 0.12628348, "notes": 1180, "span": 229.7143, "pass": 6.530896}
STARS, ACC, PP = 9.297489, 0.97849596, dict(total=653.02075, **{'pass': 50.363346}, acc=573.76984, tech=28.887562)
WALL = np.zeros(0, beatmap.WALL_DTYPE)


def event(t, color, kind=0, before=1.0, after=1.0, off=0.0, early=0.0, line=1, sort=0):
    return (t, line, 0, color, 1, kind, t - early, color, before, after, off, 20.0, np.zeros(3), np.zeros(3), sort)


def replay(path, events, h="ab" * 20):
    meta = dict(player="p", hash=h, song="s", mapper="m", difficulty="Expert", score=1, environment="e", height=1.7)
    pos, quat = np.zeros((600, 3, 3)), np.zeros((600, 3, 4))
    pos[:, 0, 1] = 1.7
    bsor.write_bsor(path, meta, pos, quat, events)
    return path


def stats(path, events):
    return scorestats.statistics(bsor.load_bsor(replay(path, events)))


def test_a_perfect_replay(tmp_path):
    s = stats(tmp_path / "a.bsor", [event(1 + i, i % 2, early=0.01) for i in range(20)])
    assert (s["acc"], s["fc_acc"], s["average"], s["perfect"], s["max_combo"], s["full_combo"], s["rank"], s["slips"]) == (1, 1, 115, 20, 20, True, "SS", [])
    assert s["score"] == s["most"] == 115 * (1 + 4 * 2 + 8 * 4 + 7 * 8)
    assert s["hands"][0]["timing"] == pytest.approx(0.01, abs=1e-4)


def test_mistakes_are_counted_and_cost_the_combo(tmp_path):
    e = [event(1 + 0.4 * i, i % 2) for i in range(20)]
    e[8], e[14] = event(4.2, 0, kind=2), event(6.6, 0, kind=1)
    s = stats(tmp_path / "a.bsor", e)
    assert (s["missed"], s["bad"], s["good"], s["full_combo"], s["max_combo"]) == (1, 1, 18, False, 8)
    assert [x["kind"] for x in s["slips"]] == ["missed", "bad"] and s["acc"] < s["fc_acc"] == pytest.approx(1, abs=0.01)
    assert s["hands"][0]["missed"] == 1 and s["hands"][1]["missed"] == 0


def test_chains_do_not_look_like_poor_cuts(tmp_path):
    from bsgen import player
    e = [event(1, 0), event(2, 0, sort=player.CHAIN_HEAD), event(2.05, 0, sort=player.CHAIN_LINK), event(3, 0)]
    s = stats(tmp_path / "a.bsor", e)
    assert s["acc"] == 1 and {x[2] for x in s["line"]} <= {115.0, None} and s["grid"][2][1] == 115


def test_pp_are_what_beatleader_gave():
    m = MAP
    assert scorestats.beatleader(ACC, m) == pytest.approx(PP, rel=1e-4) and scorestats.new_stars(m) == pytest.approx(STARS, rel=1e-4)
    pp = [scorestats.beatleader(a, m)["total"] for a in np.linspace(0.6, 1, 60)]
    assert np.all(np.diff(pp) > 0) and scorestats.beatleader(0, m)["total"] == 0
    old = scorestats.beatleader(0.96, dict(m, span=None))["total"]
    assert old > 0


def test_pp_on_scoresaber():
    assert scorestats.scoresaber(0.95, 10) == pytest.approx(421.17, abs=0.1)
    assert scorestats.scoresaber(1, 10) > scorestats.scoresaber(0.99, 10) > scorestats.scoresaber(0.9, 10)


@pytest.fixture
def played(tmp_path):
    """A map with a replay on the Replays page; gives a way to make one by any mapper."""
    made = []

    def make(mapper):
        n = np.zeros(120, beatmap.NOTE_DTYPE)
        n["beat"], n["line"], n["color"], n["cut_dir"] = 4 + np.arange(120), 1 + np.arange(120) % 2, np.arange(120) % 2, np.arange(120) // 2 % 2
        lv = dict(difficulty="Expert", notes=n, label="", njs=16.0, bombs=np.zeros(0, beatmap.BOMB_DTYPE), walls=WALL,
                  arcs=np.zeros(0, beatmap.ARC_DTYPE), chains=np.zeros(0, beatmap.CHAIN_DTYPE))
        export.write_pack(tmp_path / "m", b"x", 120.0, "Song", [lv])
        import zipfile
        name = f"stat {len(made)}"
        with zipfile.ZipFile(tmp_path / "m.zip") as a, zipfile.ZipFile(paths.PLAYED / f"{name}.zip", "w") as b:
            for f in a.namelist():
                b.writestr(f, a.read(f).replace(b"bsgen 2 (AI-generated)", mapper.encode()))
        replay(paths.PLAYED / f"{name} Expert.bsor", [event(2 + 0.5 * i, i % 2) for i in range(120)])
        made.append(name)
        return name
    yield make
    for p in paths.PLAYED.glob("stat *"):
        p.unlink()
    (paths.HOME / "ratings.json").unlink(missing_ok=True)


RATED = dict(difficultyName="Expert", modeName="Standard", accRating=11.0, passRating=6.0, techRating=5.0, stars=9.0, predictedAcc=0.97, sliderPercentage=0,
             noteSpan=200.0, notes=120, status=3, maxScore=100000)


def sites(monkeypatch, bl=3, ss=True, seen=None):
    def ask(url):
        if seen is not None:
            seen.append(url)
        if "beatleader" in url:
            return dict(leaderboards=[dict(difficulty=dict(RATED, modeName="OneSaber", stars=1)), dict(difficulty=dict(RATED, status=bl))])
        if "/scores?" in url:
            return dict(scores=[dict(pp=8.5021 * scorestats.scoresaber(0.95, 1), baseScore=95000, modifiers=""), dict(pp=9999, baseScore=95000, modifiers="GN")])
        return dict(ranked=ss, stars=8.5, maxScore=100000)
    monkeypatch.setattr(replaystats, "_ask", ask)


def pp(name):
    r = web.get(f"/api/replays/{name}/stats/Expert")
    assert r.status_code == 200, r.text
    return r.json()["pp"]


def test_a_ranked_map_gives_the_sites_own_pp(played, monkeypatch):
    seen = []
    sites(monkeypatch, seen=seen)
    name = played("Someone")
    p = pp(name)
    assert p["bl"]["state"] == p["ss"]["state"] == "ranked" and p["bl"]["stars"] == 9 and p["ss"]["stars"] == pytest.approx(8.5, abs=0.0051)
    assert p["ss"]["stars"] == pytest.approx(8.5021) and p["ss"]["now"]["total"] == pytest.approx(scorestats.scoresaber(1, p["ss"]["stars"]))
    pp(name)
    assert len(seen) == 3  # not asked again for some hours


def test_only_the_site_that_ranked_it_gives_pp(played, monkeypatch):
    sites(monkeypatch, bl=0)
    p = pp(played("Someone"))
    assert p["bl"] == dict(state="unranked") and p["ss"]["state"] == "ranked"
    (paths.HOME / "ratings.json").unlink()
    sites(monkeypatch, ss=False)
    p = pp(played("Someone"))
    assert p["ss"] == dict(state="unranked") and p["bl"]["state"] == "ranked"


def test_a_map_made_here_gives_none_and_is_not_looked_up(played, monkeypatch):
    monkeypatch.setattr(replaystats, "_ask", lambda url: pytest.fail("asked"))
    p = pp(played("bsgen 2 (AI-generated)"))
    assert p["bl"] == p["ss"] == dict(state="unranked")


def test_without_internet_the_last_ratings_count(played, monkeypatch):
    def ask(url):
        raise OSError
    monkeypatch.setattr(replaystats, "_ask", ask)
    name = played("Someone")
    p = pp(name)
    assert p["bl"] == p["ss"] == dict(state="unreachable") and not (paths.HOME / "ratings.json").exists()
    sites(monkeypatch)
    pp(name)
    monkeypatch.setattr(replaystats, "FRESH", -1)
    monkeypatch.setattr(replaystats, "_ask", ask)
    p = pp(name)
    assert p["bl"]["state"] == "ranked" and p["bl"]["old"] and p["bl"]["now"]["total"] > 0


def test_the_name_of_a_newer_map_counts_its_audio_data_and_lights(tmp_path):
    import hashlib
    import zipfile
    info = json.dumps(dict(version="4.0.1", song=dict(title="s", author="a"), audio=dict(songFilename="s.ogg", audioDataFilename="Audio.dat", bpm=120),
                           difficultyBeatmaps=[dict(characteristic="Standard", difficulty="Hard", beatmapDataFilename="H.dat", lightshowDataFilename="L.dat")]))
    with zipfile.ZipFile(tmp_path / "m.zip", "w") as z:
        for n, d in (("Info.dat", info), ("Audio.dat", "one"), ("H.dat", "two"), ("L.dat", "three"), ("s.ogg", "x")):
            z.writestr(n, d)
    with beatmap.open_map(tmp_path / "m.zip") as z:
        i = beatmap.read_info(z)
    assert bsor.map_hash(tmp_path / "m.zip", i) == hashlib.sha1((info + "onetwothree").encode()).hexdigest().upper()


def test_no_statistics_without_a_replay():
    assert web.get("/api/replays/nothing/stats/Expert").status_code == 404

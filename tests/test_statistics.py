"""The statistics of a replay, and the pp its score would be worth."""
import json
import time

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
             noteSpan=200.0, notes=900, status=3)


def test_a_ranked_map_uses_the_sites_own_ratings(played, monkeypatch):
    asked = []

    def ask(url):
        asked.append(url)
        if "beatleader" in url:
            return dict(leaderboards=[dict(difficulty=RATED)])
        return dict(versions=[dict(hash="AB" * 20, diffs=[dict(characteristic="Standard", difficulty="Expert", stars=8.5)])])
    monkeypatch.setattr(replaystats, "_ask", ask)
    name = played("Someone")
    r = web.get(f"/api/replays/{name}/stats/Expert").json()
    assert (r["pp"]["bl"]["kind"], r["pp"]["ss"]["kind"], r["pp"]["ss"]["stars"], r["pp"]["bl"]["stars"]) == ("ranked", "ranked", 8.5, 9.0)
    assert r["pp"]["bl"]["now"]["total"] == pytest.approx(r["pp"]["bl"]["curve"][-1], abs=0.1) and r["stats"]["acc"] == 1
    web.get(f"/api/replays/{name}/stats/Expert")
    assert len(asked) == 2  # kept for a week


def test_nothing_is_asked_about_a_map_made_here(played, monkeypatch):
    monkeypatch.setattr(replaystats, "_ask", lambda url: pytest.fail("asked"))
    r = web.get(f"/api/replays/{played('bsgen 2 (AI-generated)')}/stats/Expert").json()
    assert r["made_here"] and r["pp"]["bl"]["kind"] == r["pp"]["ss"]["kind"] == "estimate" and r["pp"]["bl"]["now"]["total"] > 0


def test_without_internet_the_stars_are_estimated(played, monkeypatch):
    def ask(url):
        raise OSError
    monkeypatch.setattr(replaystats, "_ask", ask)
    r = web.get(f"/api/replays/{played('Someone')}/stats/Expert").json()
    assert not r["pp"]["asked"] and r["pp"]["bl"]["kind"] == "estimate" and not (paths.HOME / "ratings.json").exists()


def test_no_statistics_without_a_replay():
    assert web.get("/api/replays/nothing/stats/Expert").status_code == 404

"""Replays of finished maps, as BeatLeader's replayer and mod read them, and stars taken from the song."""
import numpy as np
import pytest

from bsgen import beatmap, botplay, bsor, export, player, songstars
from bsgen2 import paths, server, settings


@pytest.fixture
def chain_map(tmp_path):
    notes = np.zeros(2, beatmap.NOTE_DTYPE)
    notes["beat"], notes["line"], notes["layer"], notes["color"], notes["cut_dir"] = [4, 8], [1, 2], [1, 0], [0, 1], [1, 1]
    chains = np.zeros(1, beatmap.CHAIN_DTYPE)
    c = chains[0]
    c["beat"], c["line"], c["layer"], c["dir"], c["tail_beat"], c["tail_line"], c["slices"], c["squish"] = 4, 1, 1, 1, 4.25, 0, 4, 1
    lv = dict(difficulty="Expert", notes=notes, label="", njs=16.0, bombs=np.zeros(0, beatmap.BOMB_DTYPE), walls=np.zeros(0, beatmap.WALL_DTYPE),
              arcs=np.zeros(0, beatmap.ARC_DTYPE), chains=chains)
    export.write_pack(tmp_path / "m", b"x", 120.0, "Song", [lv])
    return tmp_path / "m.zip"


def still(frames=400):
    return np.repeat(player.READY_POSE[None], frames, 0).astype(np.float32)


def test_a_chains_last_link_is_filed_under_its_end(chain_map, tmp_path):
    botplay.save_replay(chain_map, "Expert", still(), tmp_path / "a.bsor")
    n = bsor.load_bsor(tmp_path / "a.bsor").notes
    links = n[n["scoring_type"] == player.CHAIN_LINK]
    links = links[np.argsort(links["spawn_time"])]
    assert list(zip(links["line"], links["layer"])) == [(1, 1), (1, 1), (0, 0)]  # the head's place, then the end's


def test_cuts_are_shown_when_they_happen(tmp_path):
    # both players take spawn_time - time_dev as the moment of the cut
    early = (2.0, 1, 0, 0, 1, 0, 1.95, 0, 1.0, 1.0, 0.0, 9.0, np.zeros(3), np.zeros(3))
    meta = dict(player="p", hash="h", song="s", mapper="m", difficulty="Expert", score=1, environment="e", height=1.6)
    bsor.write_bsor(tmp_path / "a.bsor", meta, np.zeros((9, 3, 3)), np.zeros((9, 3, 4)), [early])
    n = bsor.load_bsor(tmp_path / "a.bsor").notes[0]
    assert n["spawn_time"] - n["time_dev"] == pytest.approx(1.95, abs=1e-5)


def test_older_replays_are_written_again(chain_map, tmp_path, monkeypatch):
    p, moving = tmp_path / "a.bsor", still()
    moving[:, 9] += np.linspace(0, 1, len(moving))
    monkeypatch.setattr(bsor, "WRITER", "0.0.1")
    monkeypatch.setattr(botplay, "SMOOTHER", 1)
    botplay.save_replay(chain_map, "Expert", moving, p)
    before = bsor.load_bsor(p).frames
    monkeypatch.undo()
    assert bsor.outdated(p)
    botplay.refresh(p, chain_map, "Expert")
    after = bsor.load_bsor(p).frames
    assert not bsor.outdated(p) and not p.with_suffix(".tmp").exists()
    x = np.interp(before["time"], after["time"], after["pose"][:, 1, 0])
    assert np.abs(x - before["pose"][:, 1, 0]).max() < 0.003 and after["time"][-1] == pytest.approx(before["time"][-1])
    (tmp_path / "b.bsor").write_bytes(b"not a replay")
    assert not bsor.outdated(tmp_path / "b.bsor")


def test_an_older_replay_is_renewed_when_opened(chain_map, monkeypatch):
    from fastapi.testclient import TestClient
    paths.ensure()
    z, p = paths.LIBRARY / "chains.zip", paths.LIBRARY / "chains Expert.bsor"
    z.write_bytes(chain_map.read_bytes())
    monkeypatch.setattr(bsor, "WRITER", "0.0.1")
    botplay.save_replay(z, "Expert", still(), p)
    monkeypatch.undo()
    try:
        web = TestClient(server.app)
        assert server.watch_view("chains", "Expert")["state"] == "none"
        got = web.get("/api/library/chains/replay/chains%20Expert.bsor")
        assert got.status_code == 200 and got.content[10:15] == bsor.WRITER.encode()
        assert server.watch_view("chains", "Expert")["state"] == "ready"
    finally:
        z.unlink(), p.unlink()


def test_open_stars_come_from_the_song_and_stay_in_order():
    song = dict(Easy=2.0, Normal=4.0, Hard=6.0, Expert=8.0, ExpertPlus=10.0)
    assert songstars.fill(["Hard", "Expert"], [None, None], song) == [6.0, 8.0]
    assert songstars.fill(["Hard", "Expert", "ExpertPlus"], [None, 5.0, None], song) == [4.5, 5.0, 10.0]
    a = settings.to_args({}, [dict(name="Hard", stars=None), dict(name="Expert", stars=7, njs=17)], "x.mp3", None, None, "out")
    assert a.stars == [None, 7.0] and a.njs == [None, 17.0]

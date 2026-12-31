"""Game modes, rewriting a part, taking it back, and playlists."""
import json
import zipfile

import numpy as np
import pytest

from bsgen import beatmap, export
from bsgen2 import analysis, meaning, modes, paths, redo, shelf


def make(path, n=160, bpm=120.0, fmt="v3"):
    notes = np.zeros(n, [("beat", "f8"), ("line", "i1"), ("layer", "i1"), ("color", "i1"), ("cut_dir", "i1")])
    i = np.arange(n)
    notes["beat"], notes["color"] = 4 + i * 0.5, i % 2
    notes["line"], notes["cut_dir"] = np.where(i % 2, 2, 1), np.where(i // 2 % 2, 0, 1)
    notes["layer"] = np.where(i // 2 % 2, 1, 0)
    notes["line"][i % 16 > 11] = np.where(i % 2, 3, 0)[i % 16 > 11]
    show = [(4.0 + k, 0, 3) for k in range(40)]
    lv = dict(difficulty="Expert", stars=6.0, label="", njs=16.0, notes=notes, lights=show)
    import io
    import soundfile as sf
    b = io.BytesIO()
    t = np.arange(int(45 * 22050)) / 22050
    sf.write(b, 0.3 * np.sin(2 * np.pi * 220 * t) * (np.modf(t * 2)[0] < 0.2), 22050, format="OGG")
    export.write_pack(path.with_suffix(""), b.getvalue(), bpm, "Test", [lv], fmt=fmt)
    return path


def read(path, mode="Standard"):
    with beatmap.open_map(path) as z:
        info = beatmap.read_info(z)
        meta = next(d for d in info.difficulties if d["characteristic"] == mode)
        return beatmap.read_difficulty(z, info, mode, meta["difficulty"]), json.loads(z.read(meta["filename"]))


@pytest.fixture
def song(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "HOME", tmp_path / "home")
    return make(tmp_path / "a song.zip")


@pytest.mark.parametrize("fmt", ["v2", "v3"])
def test_every_mode(tmp_path, fmt):
    p = make(tmp_path / "m.zip", fmt=fmt)
    before = read(p)
    modes.put(p, list(modes.MODES))
    after = read(p)
    assert np.array_equal(before[0].notes, after[0].notes) and before[1] == after[1]
    one, _ = read(p, "OneSaber")
    assert set(one.notes["color"]) == {1} and 20 < len(one.notes) < 160 and not len(one.bombs)
    assert not len(meaning.surprises(one.notes, one.bombs)) and np.diff(one.notes["time"]).min() > 0.16
    assert set(read(p, "NoArrows")[0].notes["cut_dir"]) == {8}
    for m, limit in (("90Degree", 45), ("360Degree", 180)):
        d, raw = read(p, m)
        turns = [e["r"] for e in raw["rotationEvents"]] if fmt == "v3" else [{2: -30, 3: -15, 4: 15, 5: 30}[e["_value"]] for e in raw["_events"] if e["_type"] == 14]
        assert len(turns) > 3 and np.abs(np.cumsum(turns)).max() <= limit and len(d.notes) == 160
        assert len(raw["basicBeatmapEvents"] if fmt == "v3" else [e for e in raw["_events"] if e["_type"] == 0]) == 40  # the lights came along
    with zipfile.ZipFile(p) as z:
        info = json.loads(z.read("Info.dat"))
    assert info["_allDirectionsEnvironmentName"] == modes.STAGE
    assert (p.with_suffix("") / "ExpertOneSaber.dat").exists()
    modes.put(p, ["NoArrows"])
    with zipfile.ZipFile(p) as z:
        assert sorted(n for n in z.namelist() if n.endswith(".dat")) == ["ExpertNoArrows.dat", "ExpertStandard.dat", "Info.dat"]
    assert not (p.with_suffix("") / "ExpertOneSaber.dat").exists()
    with pytest.raises(ValueError, match="no game mode"):
        modes.put(p, ["Sideways"])


def test_a_mode_by_a_person_is_left_alone(song):
    modes.put(song, ["OneSaber"])
    files = modes.unpack(song)
    d = json.loads(files["Info.dat"])
    for s in d["_difficultyBeatmapSets"]:
        if s["_beatmapCharacteristicName"] == "OneSaber":
            s["_difficultyBeatmaps"][0]["_customData"] = {}
    files["Info.dat"], theirs = modes.dumped(d), files["ExpertOneSaber.dat"]
    modes.pack(song, files)
    for want in ([], ["OneSaber", "NoArrows"]):
        modes.put(song, want)
        assert modes.unpack(song)["ExpertOneSaber.dat"] == theirs


def test_lanes_never_turn_into_something(song):
    d, _ = read(song)
    d.walls = np.zeros(1, d.walls.dtype)
    d.walls["beat"], d.walls["duration"] = 20, 20
    assert not [b for b, _ in modes.turning(d, "Expert", 180) if 19 < b < 41]


def test_changes_can_be_taken_back(song):
    was = modes.unpack(song)
    redo.switch(song, ["OneSaber"])
    redo.switch(song, ["OneSaber", "360Degree"])
    assert analysis.report(song, wave=False)["undo"] == 2
    assert redo.undo(song) == [] and redo.undo(song) == []
    assert modes.unpack(song) == was
    with pytest.raises(ValueError, match="nothing"):
        redo.undo(song)
    redo.switch(song, ["NoArrows"])
    make(song)  # another map with the same name
    assert not redo.steps_back(song)


def test_a_failed_change_leaves_the_map(song):
    was = song.read_bytes()
    with pytest.raises(RuntimeError), redo.change(song):
        song.write_bytes(b"half")
        raise RuntimeError
    assert modes.unpack(song) and len(was) > 1000 and "ExpertStandard.dat" in zipfile.ZipFile(song).namelist()


def test_the_seam_never_asks_for_a_reset():
    from bsgen.beatmap import ARC_DTYPE, BOMB_DTYPE, CHAIN_DTYPE, NOTE_DTYPE
    n = np.zeros(10, NOTE_DTYPE)
    n["time"] = n["beat"] = np.arange(10) * 0.4
    n["line"], n["color"] = 2, 1
    n["cut_dir"] = [1, 0, 1, 0, 1, 0, 1, 1, 0, 1]  # the new part, 3 to 6, ends the way the old one goes on
    new = np.zeros(10, bool)
    new[3:7] = True
    got, _, _, _, _, lost = redo.join(n, new, np.zeros(0, ARC_DTYPE), np.zeros(0, CHAIN_DTYPE), np.zeros(0, BOMB_DTYPE), np.zeros(0, bool))
    assert lost == 1 and not len(meaning.surprises(got, np.zeros(0, BOMB_DTYPE)))
    assert set(n["time"][~new]) <= set(got["time"])


def test_a_part_that_cannot_be_written(song):
    for a, b, say in ((5, 5.4, "at least a second"), (0, 0.5, "at least")):
        with pytest.raises(ValueError, match=say):
            redo.rewrite(song, "Expert", a, b, None)
    with pytest.raises(ValueError, match="no such"):
        redo.rewrite(song, "Easy", 5, 9, None)


def test_playlist(song, tmp_path, monkeypatch):
    from bsgen import bsor
    from bsgen2 import options
    monkeypatch.setattr(paths, "LIBRARY", tmp_path)
    what = shelf.playlist(["a song"], "Mine")
    with beatmap.open_map(song) as z:
        h = bsor.map_hash(song, beatmap.read_info(z))
    assert what["playlistTitle"] == "Mine" and what["songs"][0]["hash"] == h and what["songs"][0]["levelid"] == f"custom_level_{h}"
    game = tmp_path / "Beat Saber" / "Beat Saber_Data" / "CustomLevels"
    game.mkdir(parents=True)
    monkeypatch.setattr(options, "get", lambda: dict(options.DEFAULTS, game_folder=str(game)))
    out = options.playlist_to_game(what, [song])
    assert out == tmp_path / "Beat Saber" / "Playlists" / "Mine.bplist" and json.loads(out.read_text(encoding="utf-8")) == what
    assert options.playlist_to_game(what, [song]) == out and len(list(game.iterdir())) == 1

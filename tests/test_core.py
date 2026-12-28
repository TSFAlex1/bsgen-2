import os

import numpy as np
import pytest
import torch

from bsgen import generate, rhythm, tokens
from bsgen2 import analysis, critic, settings
from bsgen2.data import sets, windows


def test_every_setting_reaches_the_generator():
    keys = [i["key"] for g in settings.GROUPS for i in g["items"]]
    assert len(keys) == len(set(keys)) >= 45
    known = vars(generate.parser().parse_args(["--audio", "x", "--stars", "5"]))
    a = settings.to_args({}, [dict(name="Hard", stars=5)], "x.mp3", None, None, "out")
    assert set(known) <= set(vars(a))
    for p in settings.PRESETS:
        settings.to_args(p["set"], [dict(name="Hard", stars=5)], "x.mp3", None, None, "out")
        assert set(p["set"]) <= set(keys)


def test_bad_settings_are_kept_in_range_or_refused():
    level = [dict(name="Hard", stars=5)]
    assert settings.to_args({"no_such": 1, "candidates": 9999}, level).candidates == 16
    for bad, levels in (({"bpm": 9}, level), ({"candidates": "nan"}, level), ({"bomb_amount": "tons"}, level), ({}, [])):
        with pytest.raises(ValueError):
            settings.to_args(bad, levels)


def song(beats=64, bpm=128):
    fps = 100.0
    n = int(beats * 60 / bpm * fps) + 200
    rng = np.random.default_rng(0)
    mel = np.full((n, 80), -60.0, np.float32) + rng.normal(0, 2, (n, 80)).astype(np.float32)
    bt = 0.5 + np.arange(beats + 1) * 60 / bpm
    for t in bt:
        mel[int(t * fps):int(t * fps) + 4] += 40
    return mel, fps, bt


def test_new_rhythm_input_starts_as_the_old_model():
    torch.manual_seed(0)
    old = rhythm.RhythmModel(50, d=32, enc_layers=1, dec_layers=1, heads=2, stem=16)
    new = rhythm.RhythmModel(**dict(old.config, detail=rhythm.DETAIL_DIM))
    missing = new.load_state_dict(old.state_dict(), strict=False)
    assert all(k.startswith("detail") for k in missing.missing_keys) and not missing.unexpected_keys


def test_detail_hears_the_beats():
    mel, fps, bt = song()
    d = rhythm.song_detail(mel, fps, bt, 0.0, 64)
    assert d.shape == (64 * rhythm.PER_BEAT, rhythm.DETAIL_DIM) and np.isfinite(d).all()
    e = np.abs(d - d.mean(0)).sum(1).reshape(64, -1)[2:-2]
    assert e[:, 0].mean() > e[:, 5:-5].mean()


def notes_on(beats, bpm=128, dirs=(1, 0)):
    out = np.zeros(len(beats), [("beat", "f8"), ("time", "f8"), ("line", "i4"), ("layer", "i4"), ("color", "i4"), ("cut_dir", "i4")])
    out["beat"], out["time"] = beats, np.asarray(beats) * 60 / bpm
    out["color"] = np.arange(len(beats)) % 2
    out["line"] = 1 + out["color"]
    out["cut_dir"] = [dirs[(i // 2) % len(dirs)] for i in range(len(beats))]
    return out


BOMBS = np.zeros(0, [("time", "f8"), ("line", "i4"), ("layer", "i4")])


def test_parity_finds_only_real_doubles():
    b = np.arange(0, 16, 0.5)
    assert analysis.parity(notes_on(b), BOMBS) == []
    twice = analysis.parity(notes_on(b, dirs=(1, 1)), BOMBS)
    assert len(twice) > 20 and all(p["kind"] == "double directional" for p in twice)


def test_mirror_twice_is_the_same_map():
    ev = np.zeros(5, tokens.EVENT_DTYPE)
    ev["tick"], ev["kind"], ev["hand"] = [0, 0, 24, 48, 96], [0, 1, 1, 3, 4], [0, 0, 1, 2, 2]
    ev["cell"], ev["dir"] = [-1, 1, 6, 11, -1], [-1, 4, 2, -1, -1]
    ev["shape"] = [-1, -1, -1, -1, tokens.wall_shape(0, 0, 1, 5)]
    once = windows.mirror(ev)
    assert (windows.mirror(once) == ev).all()
    assert once["cell"][1] == 2 and once["dir"][1] == 5 and once["hand"][1] == 1


def test_critic_ignores_padding_and_saves(tmp_path):
    torch.manual_seed(0)
    c = critic.Critic(d=32, layers=1, heads=2).eval()
    rng = np.random.default_rng(0)

    def table(n):
        return dict(hand=rng.integers(0, 2, n), cell=rng.integers(0, 12, n), dir=rng.integers(0, 9, n), fore=rng.integers(0, 3, n), phase=rng.integers(0, 24, n),
                    bar=rng.integers(0, 4, n), cont=rng.normal(size=(n, critic.N_CONT)).astype(np.float32), audio=rng.normal(size=(n, critic.AUDIO)).astype(np.float32),
                    new=np.ones(n, np.int64))
    a, b = table(12), table(40)
    alone, _ = c.score(critic.collate([a]))
    both, _ = c.score(critic.collate([a, b]))
    assert torch.allclose(alone[0], both[0], atol=1e-5)
    torch.save(dict(model=c.state_dict(), config=c.config), tmp_path / "best.pt")
    again, _ = critic.load(tmp_path / "best.pt").score(critic.collate([a]))
    assert torch.allclose(alone, again)


def test_out_of_memory_splits_the_batch():
    from bsgen2.train import common
    w = torch.nn.Parameter(torch.ones(1))
    fit = common.Fit(lambda **_: None)

    def loss(b):
        if len(b[1]) > 2:
            raise torch.cuda.OutOfMemoryError("full")
        return (w * b[1]).sum(), torch.tensor(float(len(b[1])))
    x = torch.arange(8.0)
    assert fit.step(loss, [[x], x]) == pytest.approx(3.5)
    assert fit.parts == 4 and w.grad.item() == pytest.approx(3.5)


def test_validation_songs_never_train():
    rows = [dict(split="train", song=f"s{i}") for i in range(400)] + [dict(split="test", song="t")]
    got = [sets.split_of(r) for r in rows]
    assert got.count("test") == 1 and 5 < got.count("val") < 40


@pytest.mark.skipif(not os.environ.get("BSGEN_MODELS"), reason="needs the model weights")
def test_released_rhythm_model_is_untouched_by_the_new_input():
    from bsgen import hub
    from bsgen2.train.rhythm import with_detail
    old, new = rhythm.load(hub.base_rhythm(), "cpu"), with_detail(hub.base_rhythm()).eval()
    mel, fps, bt = song()
    f = rhythm.song_frames(mel, fps, bt, 0.0, 64).astype(np.float32)
    g = np.concatenate([f, rhythm.song_detail(mel, fps, bt, 0.0, 64).astype(np.float32)], 1)
    T = torch.as_tensor
    rest = (T(rhythm.beat_seconds(bt, 0.0, 64), dtype=torch.float32)[None], torch.tensor([7.0]), torch.tensor([rhythm.style_index(None)]),
            torch.full((1, 64), old.vocab.bos), torch.zeros(1, 64, dtype=torch.bool), torch.tensor([1.5]), torch.tensor([[5.0, 5.0]]))
    with torch.no_grad():
        assert torch.equal(old(T(f)[None], *rest), new(T(g)[None], *rest))


def test_info_has_no_escape_codes(tmp_path):
    """BeatLeader's replayer strips \\uXXXX from Info.dat, which breaks the file."""
    import json
    import numpy as np
    from bsgen import export
    notes = np.zeros(1, [("beat", "f8"), ("line", "i1"), ("layer", "i1"), ("color", "i1"), ("cut_dir", "i1")])
    export.write_pack(tmp_path / "m", b"", 120.0, "千本桜 é", [dict(difficulty="Expert", stars=7, label="7★", njs=17, notes=notes)])
    raw = (tmp_path / "m" / "Info.dat").read_bytes().decode("utf-8")
    assert "\\u" not in raw and "千本桜 é" in raw and json.loads(raw)["_songName"] == "千本桜 é"

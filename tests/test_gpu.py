"""The map model's step on a graphics chip. What needs Vulkan runs where a build of native/gpu and a driver are named, as its build.sh says."""
import json
import os

import numpy as np
import pytest
import torch

from bsgen import data as D
from bsgen import gpu, sample, tokens
from bsgen.model import Generator
from bsgen.tokens import NOTE, SWING, TICKS, VOCAB

from test_meaning import events

real = pytest.mark.skipif(not (gpu.LIB.is_file() and gpu.DRIVER.is_file() and os.environ.get("BSGEN2_GPU_SOFTWARE")), reason="no Vulkan driver named")


def small():
    torch.manual_seed(0)
    m = Generator(300, d=128, enc_layers=1, dec_layers=2, heads=2, global_cond=True, max_tokens=700).eval()
    torch.nn.init.normal_(m.cond[2].weight, std=.05)
    return m


@real
def test_same_answers_as_pytorch_also_when_it_grows():
    m, tk = small(), torch.randint(0, 300, (3, 530))
    memory, cache = torch.randn(1, 77, 128), {}
    with torch.inference_mode():
        s = gpu.VulkanStep(m, 3, 77)
        assert torch.equal(s.prefill(memory, tk[:, :500]), m.decode_step(memory, tk[:, :500], cache))
        for i in range(500, 530):  # past the first 512 places
            a, b = m.decode_step(memory, tk[:, i:i + 1], cache), s.step(tk[:, i:i + 1])
            assert (a - b).abs().max() < .02, i
    assert s.cap > 512


class Told:
    """Stands in for the map model: its answer depends on every token it was given and on their places."""

    def __init__(self):
        gen = torch.Generator().manual_seed(3)
        self.tok, self.dec_pos, self.table = torch.nn.Embedding(VOCAB.size, 1), torch.zeros(1500, 1), torch.randn(64, VOCAB.size, generator=gen)
        self.asked = []

    def encode(self, *a):
        return torch.zeros(1, 4, 1)

    def decode_step(self, memory, step, cache):
        self.asked.append(step.shape[1])
        past = cache.get("len", 0)  # the sampler takes one back now and then
        cache["all"] = all_ = torch.cat([cache["all"][:, :past], step], 1) if past else step
        cache["len"] = all_.shape[1]
        return 2 * self.table[(all_ * torch.arange(1, all_.shape[1] + 1)).sum(1) % 64]


class Chip:
    """A chip that stops after so many steps."""
    left = 0

    def __init__(self, model, batch, mem_len):
        self.m, self.batch, self.mem_len = model, batch, mem_len

    def prefill(self, memory, tk):
        self.cache, self.len = {}, tk.shape[1]
        return self.m.decode_step(memory, tk, self.cache)

    def step(self, tk):
        Chip.left -= 1
        if Chip.left < 0:
            raise gpu.Unusable("gone")
        self.cache["len"] = self.len
        self.len += 1
        return self.m.decode_step(None, tk, self.cache)


def test_the_processor_goes_on_where_the_chip_stopped(monkeypatch):
    monkeypatch.setattr(gpu, "VulkanStep", Chip)
    monkeypatch.setattr(gpu, "usable", lambda: on and not gpu._broken)
    monkeypatch.setattr(gpu, "_broken", False)
    ev = events([(0, SWING, 0, 1, 0, -1, -1), (0, NOTE, 0, 0, 0, 1, 1), (0, SWING, 1, 1, 0, -1, -1), (0, NOTE, 1, 0, 0, 2, 1)])
    prefix, made = tokens.encode(ev, 0, {}, beats=D.CONTEXT)[:-1], []
    for on, Chip.left in ((False, 0), (True, 10 ** 6), (True, 7)):
        r, model = sample.Rules(ev, 40 * TICKS, True, sample.OBJ_BOMBS, 16, 0, 0.0, 0.0, None, 0.0, [int(t) for t in range(0, 40 * TICKS, TICKS)], 1, 1, 1, False, 1, 1, 1), Told()
        r.begin(0, 16 * TICKS - 1)
        got, _ = sample.sample_window(model, [np.zeros(1, np.float32)], [prefix, prefix], [1.0], [r], 1.0, 1.0, 1.0, "cpu", gen=torch.Generator().manual_seed(0), rng=np.random.default_rng(0))
        made.append(got)
        assert model.asked.count(len(prefix)) == 1 and sum(x > 1 for x in model.asked) == (2 if Chip.left < 0 else 1)
    assert len(made[0][0]) > 12 and made[0] == made[1] == made[2] and gpu._broken


@pytest.mark.parametrize("got, use, why", [(dict(name="A", off=.003, cpu=30, gpu=9), True, ""), (dict(name="A", off=.003, cpu=9, gpu=30), False, "the processor was faster"),
                                           (dict(name="A", off=2.0, cpu=30, gpu=9), False, "its numbers were off"), (dict(why="no graphics chip"), False, "no graphics chip"), (None, False, "the test stopped (-11) while computing")])
def test_only_a_chip_that_helps_is_used(tmp_path, monkeypatch, got, use, why):
    (tmp_path / "x").write_text("x")
    monkeypatch.setattr(gpu, "LIB", tmp_path / "x")
    monkeypatch.setattr(gpu, "DRIVER", tmp_path / "x")
    monkeypatch.setattr(gpu, "_note", lambda: tmp_path / "gpu.json")
    monkeypatch.setenv("BSGEN2_GPU_SOFTWARE", "1")
    monkeypatch.delenv("BSGEN2_GPU", raising=False)
    gpu.found.cache_clear()
    runs = []
    monkeypatch.setattr(gpu.subprocess, "run", lambda *a, **k: runs.append(a) or gpu.subprocess.CompletedProcess(a, 0 if got else -11, "at computing\n" + (json.dumps(got) if got else ""), "a warning"))
    try:
        assert not gpu.said()["tested"] and gpu.usable() == use and gpu.said()["why"] == why
        gpu.found.cache_clear()
        assert gpu.usable() == use and len(runs) == 1  # remembered
        gpu.again()
        assert len(runs) == 2 and gpu.said()["log"] == "a warning"
        monkeypatch.setenv("BSGEN2_GPU", "1")
        assert gpu.usable() == (use or why == gpu.SLOWER) == gpu.said()["use"]  # a wrong or broken one isn't used either way
        monkeypatch.setenv("BSGEN2_GPU", "0")
        assert not gpu.usable() and not gpu.said()["use"]
    finally:
        gpu.found.cache_clear()


@pytest.fixture
def quest_app(tmp_path, monkeypatch):
    (tmp_path / "x").write_text("x")
    for k, v in dict(LIB=tmp_path / "x", DRIVER=tmp_path / "x", CHIP=str(tmp_path / "kgsl"), _note=lambda: tmp_path / "gpu.json").items():
        monkeypatch.setattr(gpu, k, v)
    monkeypatch.delenv("BSGEN2_GPU_SOFTWARE", raising=False)
    monkeypatch.delenv("BSGEN2_GPU", raising=False)
    gpu.found.cache_clear()
    yield tmp_path
    gpu.found.cache_clear()


def test_it_says_when_the_headset_keeps_the_chip_shut(quest_app):
    assert "doesn't let the app open it (No such file" in gpu.found()["why"] and not gpu.usable()


def test_it_says_what_it_was_doing_when_time_ran_out(quest_app, monkeypatch):
    (quest_app / "kgsl").write_text("")

    def late(cmd, timeout, **k):
        raise gpu.subprocess.TimeoutExpired(cmd, timeout, b"at loading the model\nat computing\n", b"Mesa said this")
    monkeypatch.setattr(gpu.subprocess, "run", late)
    got = gpu.found()
    assert got["why"] == f"the test took longer than {gpu.WAIT} seconds while computing" and got["log"] == "Mesa said this"


def test_a_missing_model_isnt_held_against_the_chip(quest_app, monkeypatch):
    (quest_app / "kgsl").write_text("")
    monkeypatch.setattr(gpu.subprocess, "run", lambda cmd, **k: gpu.subprocess.CompletedProcess(cmd, 1, "at loading the model\n", "no internet"))
    assert not gpu.found()["use"] and not gpu.said()["tested"]


def test_newer_driver_and_what_was_refused(tmp_path, monkeypatch):
    """An update can bring a better driver than the app has, and a refusal by the headset is named instead of Vulkan's own words."""
    import lzma
    from bsgen2 import paths
    assert lzma.decompress(gpu.HERE.joinpath("arm64/driver.xz").read_bytes())[:20] == b"\x7fELF\2\1\1" + bytes(9) + b"\3\0\xb7\0"  # a library for ARM
    monkeypatch.delenv("BSGEN2_GPU_DRIVER", raising=False)
    monkeypatch.delenv("BSGEN2_GPU_SOFTWARE", raising=False)
    monkeypatch.setattr(paths, "HOME", tmp_path / "home")
    for k, v in dict(LIB=tmp_path / "x", DRIVER=tmp_path / "x", NEWER=tmp_path / "new.xz", CHIP=str(tmp_path / "x"), _note=lambda: tmp_path / "gpu.json").items():
        monkeypatch.setattr(gpu, k, v)
    (tmp_path / "x").write_bytes(b"old")
    assert gpu._driver() == tmp_path / "x"
    key = gpu._key()
    for what in (b"better", b"best"):
        gpu.NEWER.write_bytes(lzma.compress(what))
        assert gpu._driver().read_bytes() == what and gpu._driver() == gpu._driver() and len(list((tmp_path / "home/driver").iterdir())) == 1
    assert gpu._key() != key
    gpu.NEWER.write_bytes(b"half a download")
    assert gpu._driver() == tmp_path / "x"
    said = "TU: error: kgsl call 0x45 refused: Permission denied\nTU: error: BO init"
    monkeypatch.setattr(gpu.subprocess, "run", lambda cmd, **k: gpu.subprocess.CompletedProcess(cmd, 0, json.dumps(dict(why="CreateDevice(phys: -2")), said))
    gpu.found.cache_clear()
    got = gpu.found()
    assert got["why"] == "the headset refused the driver something it needs (call 0x45: Permission denied)" and got["log"] == said and not gpu.usable()
    gpu.found.cache_clear()

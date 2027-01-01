"""The map model's step on a graphics chip PyTorch itself can't use: the Adreno of a Quest, through Vulkan (native/gpu) and Mesa's open driver.

PyTorch goes on doing everything else. A short test decides, once for every driver and app version: the chip is only used if its numbers are right and it is
faster than the processor here. That test runs in a program of its own, so that a driver that crashes or hangs takes nothing with it.
"""
import ctypes
import functools
import hashlib
import json
import lzma
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
LIB = Path(os.environ.get("BSGEN2_GPU_LIB", HERE / "arm64/_gpu.so"))
DRIVER = Path(os.environ.get("BSGEN2_GPU_DRIVER", "/opt/bsgen/libvulkan_freedreno.so"))
NEWER = HERE / "arm64/driver.xz"  # the same driver as the app's updates bring it, so that a better one needs no new app
FASTER = 1.1  # by how much the chip has to win
NEAR = 0.06  # how far its answers may be from PyTorch's, as a typical difference in logits
WAIT = 300  # seconds for the test, most of which Python needs to start
CHIP = "/dev/kgsl-3d0"
OFF, SLOWER = "its numbers were off", "the processor was faster"
VERSION = 3
_lock = threading.Lock()
_broken = False


class Unusable(Exception):
    pass


def _driver():
    """The driver to use: the one that came with the last update, unpacked once, else the app's own."""
    if os.environ.get("BSGEN2_GPU_DRIVER") or not NEWER.is_file():
        return DRIVER
    from bsgen2 import paths
    data = NEWER.read_bytes()
    to = paths.HOME / "driver" / f"{hashlib.sha256(data).hexdigest()[:16]}.so"
    if not to.is_file():
        try:
            to.parent.mkdir(parents=True, exist_ok=True)
            part = to.with_suffix(f".{os.getpid()}")
            part.write_bytes(lzma.decompress(data))
            os.replace(part, to)
            for old in to.parent.iterdir():
                if old != to:
                    old.unlink(missing_ok=True)
        except (OSError, lzma.LZMAError) as e:
            print(f"The newer driver couldn't be unpacked: {e}", file=sys.stderr, flush=True)
            return DRIVER
    return to


@functools.lru_cache(1)
def _open():
    lib = ctypes.CDLL(str(LIB))
    for name, args, back in (("gpu_open", (ctypes.c_char_p, ctypes.c_int), ctypes.c_char_p), ("gpu_why", (), ctypes.c_char_p), ("gpu_weights", (ctypes.c_uint64,), ctypes.c_void_p),
                             ("gpu_at", (ctypes.c_void_p,), ctypes.c_void_p), ("gpu_weights_free", (ctypes.c_void_p,), None), ("gpu_steps", (ctypes.c_void_p,) * 3, ctypes.c_void_p),
                             ("gpu_steps_free", (ctypes.c_void_p,), None), ("gpu_part", (ctypes.c_void_p, ctypes.c_int), ctypes.c_void_p), ("gpu_run", (ctypes.c_void_p, ctypes.c_uint32), ctypes.c_int)):
        f = getattr(lib, name)
        f.argtypes, f.restype = args, back
    name = lib.gpu_open(str(_driver()).encode(), int(bool(os.environ.get("BSGEN2_GPU_SOFTWARE"))))
    if not name:
        raise Unusable(lib.gpu_why().decode(errors="replace"))
    return lib, name.decode(errors="replace")


def _array(at, shape, kind):
    n = int(np.prod(shape)) * np.dtype(kind).itemsize
    return np.frombuffer((ctypes.c_char * n).from_address(at), kind).reshape(shape)


class Weights:
    """A model's decoder in the chip's memory, in 16 bits."""

    def __init__(self, model):
        self.lib, _ = _open()
        d, parts = model.dec_pos.shape[1], []
        norm = lambda m: (m.weight, m.bias)
        for l in model.dec.layers:
            sa, ca = l.self_attn, l.multihead_attn
            parts += [norm(l.norm1), (sa.in_proj_weight, sa.in_proj_bias), (sa.out_proj.weight, sa.out_proj.bias), norm(l.norm2), (ca.in_proj_weight[:d], ca.in_proj_bias[:d]),
                      (ca.out_proj.weight, ca.out_proj.bias), norm(l.norm3), (l.linear1.weight, l.linear1.bias), (l.linear2.weight, l.linear2.bias)]
        parts += [norm(model.norm), (model.tok.weight,)]
        data = [np.concatenate([t.detach().float().cpu().numpy().ravel() for t in p]).astype(np.float16) for p in parts]
        if any(not np.isfinite(x).all() for x in data):
            raise Unusable("a weight doesn't fit in 16 bits")
        self.at = np.cumsum([0, *((x.nbytes + 255) // 256 * 256 for x in data)]).astype(np.uint64)
        self.p = self.lib.gpu_weights(int(self.at[-1]))
        if not self.p:
            raise Unusable(self.lib.gpu_why().decode(errors="replace"))
        there = _array(self.lib.gpu_at(self.p), (int(self.at[-1]) // 2,), np.float16)
        for x, at in zip(data, self.at):
            there[int(at) // 2:int(at) // 2 + len(x)] = x

    def __del__(self):
        if getattr(self, "p", None):
            self.lib.gpu_weights_free(self.p)


class VulkanStep:
    """Does what Generator.decode_step does for one more token, with the same calls as model.GraphStep."""

    ROOM = 512

    def __init__(self, model, batch, mem_len):
        with _lock:
            if "_vulkan" not in model.__dict__:
                model.__dict__["_vulkan"] = Weights(model)
            self.w = model.__dict__["_vulkan"]
        self.m, self.batch, self.mem_len, self.g, self.len, self.p = model, batch, mem_len, 0, 0, None
        self.lib, self.longest = self.w.lib, model.dec_pos.shape[0]
        self._make(min(self.ROOM, self.longest))

    def _make(self, cap):
        m = self.m
        sa, d = m.dec.layers[0].self_attn, m.dec_pos.shape[1]
        layers, h, ff, vocab = len(m.dec.layers), sa.num_heads, m.dec.layers[0].linear1.weight.shape[0], m.tok.weight.shape[0]
        shape = np.array([layers, d, h, ff, vocab, self.batch, cap, self.mem_len], np.uint32)
        p = self.lib.gpu_steps(self.w.p, self.w.at.ctypes.data, shape.ctypes.data)
        if not p:
            raise Unusable(self.lib.gpu_why().decode(errors="replace"))
        part = lambda i, shape, kind: _array(self.lib.gpu_part(p, i), shape, kind)
        new = dict(x=part(0, (self.batch, d), np.float32), out=part(1, (self.batch, vocab), np.float32),
                   own=part(2, (layers, 2, self.batch, h, cap, d // h), np.float16), mem=part(3, (layers, 2, h, self.mem_len, d // h), np.float16))
        old, self.p, self.cap = self.p, p, cap
        if old:  # more room for the same window
            new["own"][:, :, :, :, :self.len] = self.own[:, :, :, :, :self.len]
            new["mem"][:] = self.mem
        self.__dict__.update(new)
        if old:
            self.lib.gpu_steps_free(old)

    def prefill(self, memory, tk):
        cache = {}
        lg = self.m.decode_step(memory, tk, cache)
        self.len = T = tk.shape[1]
        if T >= self.cap:
            self._make(min(self.longest, -(-(T + 1) // self.ROOM) * self.ROOM))
        for i in range(len(self.own)):
            c = cache[i]
            self.own[i, 0, :, :, :T], self.own[i, 1, :, :, :T] = c["k"].numpy(), c["v"].numpy()
            self.mem[i, 0], self.mem[i, 1] = c["mk"][0].numpy(), c["mv"][0].numpy()
        self.g = cache["g"]
        return lg

    def step(self, tk):
        if self.len >= self.cap:
            self._make(min(self.longest, self.cap * 2))
        self.x[:] = (self.m.tok(tk) + self.m.dec_pos[self.len] + self.g)[:, 0].float().numpy()
        if not self.lib.gpu_run(self.p, self.len):
            raise Unusable(self.lib.gpu_why().decode(errors="replace"))
        self.len += 1
        return torch.from_numpy(self.out.copy())

    def __del__(self):
        if getattr(self, "p", None):
            self.lib.gpu_steps_free(self.p)


def test(model, batch=4, mem_len=640, steps=24, start=40):
    """{name, off: typical difference from PyTorch, cpu, gpu: ms a step}"""
    _, name = _open()
    gen = torch.Generator().manual_seed(1)
    d, vocab = model.dec_pos.shape[1], model.tok.weight.shape[0]
    memory = torch.randn(1, mem_len, d, generator=gen)
    tk = torch.randint(0, vocab, (batch, start + steps), generator=gen)
    with torch.inference_mode():
        s, cache, off, took = VulkanStep(model, batch, mem_len), {}, [], [[], []]
        s.prefill(memory, tk[:, :start])
        model.decode_step(memory, tk[:, :start], cache)
        for i in range(start, start + steps):
            t0 = time.perf_counter()
            a = model.decode_step(memory, tk[:, i:i + 1], cache).float()
            t1 = time.perf_counter()
            b = s.step(tk[:, i:i + 1])
            took[0].append(t1 - t0)
            took[1].append(time.perf_counter() - t1)
            off.append(float(((a - a.mean(-1, keepdim=True)) - (b - b.mean(-1, keepdim=True))).square().mean().sqrt()))
    return dict(name=name, off=max(off) if np.isfinite(off).all() else 1e9, cpu=round(1000 * float(np.median(took[0])), 2), gpu=round(1000 * float(np.median(took[1])), 2))


def _note():
    from bsgen2 import paths
    return paths.HOME / "gpu.json"


def _key():
    return [VERSION, *(f"{p.stat().st_size}" for p in (LIB, DRIVER, NEWER) if p.is_file()), str(torch.__version__)]


def here():
    """Is this the Quest app? Only it brings the driver."""
    return LIB.is_file() and DRIVER.is_file()


def _shut():
    """Why the chip can't be opened, or ""."""
    if os.environ.get("BSGEN2_GPU_SOFTWARE"):
        return ""
    try:
        os.close(os.open(CHIP, os.O_RDWR | os.O_CLOEXEC))
        return ""
    except OSError as e:
        return f"the headset doesn't let the app open it ({e.strerror}, {CHIP})"


def _text(x):
    return x.decode(errors="replace") if isinstance(x, bytes) else x or ""


def _try():
    """The test in a program of its own: what it found, or why it didn't get that far."""
    if why := _shut():
        return dict(why=why)
    env = dict(os.environ, TU_DEBUG=os.environ.get("TU_DEBUG", "startup"))  # Mesa then says what it doesn't like
    code, out, err = None, "", ""
    try:
        p = subprocess.run([sys.executable, "-m", "bsgen.gpu"], cwd=HERE.parent, env=env, capture_output=True, text=True, timeout=WAIT)
        code, out, err = p.returncode, _text(p.stdout), _text(p.stderr)
    except subprocess.TimeoutExpired as e:
        out, err = _text(e.stdout), _text(e.stderr)
    except OSError as e:
        return dict(why=str(e)[:200])
    lines = out.strip().splitlines()
    got = {}
    if code == 0 and lines:
        try:
            got = json.loads(lines[-1])
        except ValueError:
            pass
    if not got:
        at = next((x[3:] for x in reversed(lines) if x.startswith("at ")), "starting")
        if code is not None and at in ("starting", "loading the model"):
            got["later"] = True  # nothing to do with the chip, a model that isn't there yet for example
        got.update(why=f"the test took longer than {WAIT} seconds while {at}" if code is None else f"the test stopped ({code}) while {at}")
    if got.get("why") and (no := re.findall(r"kgsl call (0x\w+) refused: (.+)", err)):
        got["why"] = f"the headset refused the driver something it needs (call {no[-1][0]}: {no[-1][1].strip()})"
    return dict(got, log=err.strip()[-1500:])


@functools.lru_cache(1)
def found():
    """What the test said: {name, off, cpu, gpu, use, why, log}, or None where there is no such chip."""
    if not here():
        return None
    with _lock:
        if had := _had():
            return had
        got = dict(dict(use=False, name="", why=""), **_try())
        if not got["why"]:
            got["use"] = got["off"] <= NEAR and got["gpu"] * FASTER < got["cpu"]
            got["why"] = "" if got["use"] else OFF if got["off"] > NEAR else SLOWER
        got["key"] = _key()
        if got.get("later"):
            return got
        try:
            _note().parent.mkdir(parents=True, exist_ok=True)
            _note().write_text(json.dumps(got))
        except OSError:
            pass
        print(f"Graphics chip: {got}", flush=True)
        return got


def _had():
    try:
        had = json.loads(_note().read_text())
        return had if had["key"] == _key() else None
    except (OSError, ValueError, KeyError):
        return None


def again():
    """Tests once more, whatever was known."""
    global _broken
    _note().unlink(missing_ok=True)
    found.cache_clear()
    _broken = False
    return found()


def _want():
    """What the person chose: auto, always (also where it is slower) or never."""
    if (env := os.environ.get("BSGEN2_GPU", "")) in ("0", "1"):
        return ("never", "always")[int(env)]
    from bsgen2 import options
    return options.get()["chip"]


def _fits(got, want):
    return want != "never" and bool(got) and (bool(got.get("use")) or want == "always" and got.get("why") == SLOWER)


def said():
    """The same without testing: what is known so far, or None where there is no such chip. `use`: is it used for maps?"""
    if not here():
        return None
    had, want = _had(), _want()
    if not had:
        return dict(use=False, name="", why="", want=want, tested=False)
    return dict(had, use=_fits(had, want) and not _broken, want=want, tested=True, broken=_broken)


def give_up():
    global _broken
    _broken = True


def usable():
    want = _want()
    return not _broken and want != "never" and here() and _fits(found(), want)


def main():
    from . import hub, sample
    try:
        print("at loading the model", flush=True)
        model = sample.load_model(hub.map_model(), "cpu")
        print("at opening the driver", flush=True)
        _open()
        print("at computing", flush=True)
        print(json.dumps(test(model)))
    except (Unusable, OSError, AttributeError) as e:
        print(json.dumps(dict(why=str(e)[:200])))


if __name__ == "__main__":
    main()

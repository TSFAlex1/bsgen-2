"""How long things take on this computer, and so about how long is left.

Trainers say how far they are with tell() or a Count. The app sets BSGEN2_TELL to the file it reads that from; without it nothing is written.
How long one of each thing took is remembered in pace.json, so the guess for the next run is better than for the first.
"""
import json
import os
import threading
import time
from pathlib import Path
from statistics import median

from . import live, paths

# seconds for one of each on a laptop RTX 4060, before this computer has done any
USUAL = dict(maps=0.6, replays=0.6, check_rhythm=16, check_map=20, check_player=6, fakes=8, critic=15)
SLOWER = 8  # without a graphics card, for all but the downloads
DOWNLOADS = ("maps", "replays")
CHECKED = 100  # songs a trainer checks its result on, unless the plan asks for more. Picking the best mixture with the original takes as long again
_lock = threading.Lock()


def cuda():
    import torch
    return torch.cuda.is_available()


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path, what):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}")
    tmp.write_text(json.dumps(what), encoding="utf-8")
    try:
        tmp.replace(path)
    except OSError:  # Windows, while the app has it open; the next one will do
        tmp.unlink(missing_ok=True)


def songs():
    """How many songs the run that is going on tests its models on. More of them tell smaller gains from luck."""
    try:
        return max(int(os.environ.get("BSGEN2_SONGS") or CHECKED), CHECKED)
    except ValueError:
        return CHECKED


def book():
    return paths.HOME / "pace.json"


def remember(key, value, most=12):
    """Adds what was just seen to the last few of its kind."""
    with _lock:
        b = _read(book())
        b[key] = (b.get(key) or [])[1 - most:] + [value]
        _write(book(), b)


def one(key, fast=None):
    """Seconds for one of these."""
    fast = cuda() if fast is None else fast
    seen = _read(book()).get(f"{key}{'' if fast else '_cpu'}")
    return median(seen) if seen else USUAL[key] * (1 if fast or key in DOWNLOADS else SLOWER)


phase = "work"  # "check" once the result is being tested, when a step can't be ended early or given more time


def checks():
    global phase
    phase = "check"


def tell(left):
    """Seconds left of the step that is running."""
    if os.environ.get("BSGEN2_TELL"):
        _write(os.environ["BSGEN2_TELL"], dict(left=round(max(float(left), 0), 1), at=time.time(), phase=phase))


class Count:
    """So many of something, one after the other."""

    def __init__(self, key, total, start=0, after=0.0, device=None):
        self.key, self.total, self.start, self.after = key, total, start, after
        self.fast = key in DOWNLOADS or (cuda() if device is None else str(device).startswith("cuda"))
        self.t0, self.guess = time.time(), one(key, self.fast)
        tell((total - start) * self.guess + after)

    def at(self, done):
        n, spent = done - self.start, time.time() - self.t0
        if n > 0:
            # the first few say little, so they only move the guess
            each = (spent + 3 * self.guess) / (n + 3)
            left = (self.total - done) * each + self.after
            tell(left)
            self.t0 += live.wait(lambda: tell(left))

    def done(self, n):
        n -= self.start
        if n >= 5 and os.environ.get("BSGEN2_TELL"):
            remember(f"{self.key}{'' if self.fast else '_cpu'}", round((time.time() - self.t0) / n, 3))


def checking(kind, n=None, fast=None):
    """Seconds for the test at the end of training one of the models."""
    return (n or 2 * songs()) * one(f"check_{kind}", fast)


def estimate(step, given, to_get=None, missing=False):
    """Seconds a training step takes with these options."""
    if step not in ("data", "replays", "rhythm", "map", "phrases", "player", "check", "fakes", "critic"):
        return 0
    n = {k: float(v) for k, v in given.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    if step == "data":
        return (n["maps"] if to_get is None else to_get) * one("maps", True) + 5
    if step == "replays":
        return (n["replays"] if to_get is None else to_get) * one("replays", True) + 5
    tested = n.get("songs") or CHECKED
    if step == "phrases":
        return n["minutes"] * 60 + checking("map", tested)
    if step in ("rhythm", "map", "player"):
        return n["minutes"] * 60 + checking(step, 2 * tested)
    if step == "check":
        return 5 if missing else sum(checking(k, n["songs"]) for k in ("rhythm", "map", "player"))
    return n["songs"] * one("fakes") if step == "fakes" else n["epochs"] * one("critic")


def told(since):
    """Seconds left as the running step last said, or None if it hasn't yet."""
    x = _read(paths.RUNS / "progress.json")
    if x.get("at", 0) < since:
        return None
    return max(x["left"] - (time.time() - x["at"]), 0)


def doing(since):
    x = _read(paths.RUNS / "progress.json")
    return x.get("phase", "work") if x.get("at", 0) >= since else "work"


def maps():
    """What the last few maps took: seconds before the first note, then for each second of song the placing (by Map.work) and the rest."""
    b = _read(book())
    return {k: [median(x[i] for x in b[k]) for i in range(3)] if b.get(k) else None for k in ("map", "map_cpu", "map_played", "map_played_cpu")}


class Map:
    """The time one map takes: up to the first note, placing the notes, and everything after."""

    def __init__(self, fast, levels, tries, drafts, played=False):
        self.key = f"map{'_played' if played else ''}{'' if fast else '_cpu'}"  # with replays the end takes much longer
        self.work = levels * max(tries, 1) ** 0.7 * max(drafts, 1) ** 0.5  # tries and drafts share the card, so twice as many take less than twice as long
        self.seconds = None  # the song's length
        self.first = self.last = self.placing = None
        self.bars, self.est, self.at = {}, None, None
        self.plays, self.playing = {}, None

    def bar(self, name, done, total):
        now, f = time.time(), done / max(total, 1)
        if self.first is None:
            self.first = self.placing = now
        if f < self.bars.get(name, 0) - 0.05:  # some difficulties are made again, nearer the stars asked for
            self.bars, self.placing = {}, now
        self.bars[name] = f

    def play(self, name, done, total):
        self.playing = self.playing or time.time()
        self.plays[name] = done / max(total, 1)

    def ending(self):
        self.last = self.last or time.time()

    def usual(self):
        seen = maps()[self.key]
        if not seen or not self.seconds:
            return None
        before, per, after = seen
        return before, per * self.work * self.seconds, after * self.seconds

    def raw(self, began, levels):
        now, u = time.time(), self.usual()
        if self.last:
            t = now - self.last
            f = sum(self.plays.values()) / max(levels, len(self.plays))
            if 0.05 < f < 1:
                return (now - self.playing) / f * (1 - f)
            return max((u[2] if u else 0.1 * (self.last - began)) - t, 3)
        if self.first is None:
            return max(u[0] - (now - began), 3) + u[1] + u[2] if u else None
        t = now - self.placing
        f = sum(self.bars.values()) / (len(self.bars) if self.placing != self.first else max(levels, len(self.bars)))
        measured = t / f * (1 - f) if f > 0.05 and t > 4 else None
        if u:
            guess = max(u[1] - (now - self.first), 0)
            trust = min(f / 0.3, 1) if measured is not None else 0
            return trust * (measured or 0) + (1 - trust) * guess + u[2]
        return None if measured is None else measured + 0.1 * (now - began + measured)

    def left(self, began, levels):
        """Moves smoothly, so the number on the page doesn't jump about."""
        now, x = time.time(), self.raw(began, levels)
        if x is None:
            return None
        if self.est is not None:
            dt = now - self.at
            keep = 2 ** (-dt / 6)
            x = keep * max(self.est - dt, 0) + (1 - keep) * x
        self.est, self.at = x, now
        return x

    def finished(self, began):
        if self.first and self.last and self.seconds:
            remember(self.key, [round(self.first - began, 2), round((self.last - self.first) / self.work / self.seconds, 5), round((time.time() - self.last) / self.seconds, 5)])

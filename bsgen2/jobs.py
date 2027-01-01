"""One map at a time, in the background, with progress the page can ask for."""
import contextlib
import json
import re
import threading
import time
import traceback
import uuid
from pathlib import Path
from types import SimpleNamespace

from . import options, pace

LINE = re.compile(r"(?:(\w+): )?([\d.]+)★, NJS ([\d.]+): (\d+) notes, ([\d.]+) notes/s")
STAGES = ("queued", "listening", "rhythm", "mapping", "lights", "replay", "saving", "done")


CARD = threading.Lock()  # held by whatever uses the graphics card: a map being made or a preview


class Stopped(Exception):
    pass


class Job:
    def __init__(self, args, title, what):
        self.id = uuid.uuid4().hex[:12]
        self.args, self.title, self.what = args, title, what
        self.state, self.stage, self.error, self.result = "queued", "queued", None, None
        self.made, self.began, self.ended = time.time(), None, None
        self.log, self.bars, self.stop = [], {}, threading.Event()
        fast = str(getattr(args, "device", "")).startswith("cuda")
        got = lambda k: getattr(args, k, None)
        drafts = got("candidates") or ((6 if fast else 2) if got("critic") else (4 if fast else 2) if got("playtest") else 1)
        self.pace, self.shown = pace.Map(fast, what.get("levels", 1), got("star_tries") or (3 if fast else 1), drafts, bool(got("replay"))), 0.0

    def say(self, line):
        self.check()
        line = str(line)
        self.log.append((round(time.time() - (self.began or self.made), 1), line))
        if line.startswith(("song:", "timing:", "scene:", "downloading")):
            self.stage = "listening"
        elif "rhythm:" in line or line.startswith("stars from"):
            self.stage = "mapping"
        elif line.startswith("making the lights"):
            self.stage = "lights"
            self.pace.ending()
        elif line.startswith("wrote"):
            self.stage = "saving"
            self.pace.ending()
        if m := re.match(r"song: (\d+) s, \d+ beats", line):
            self.pace.seconds = int(m[1])

    def check(self):
        if self.stop.is_set():
            raise Stopped()

    def progress(self, name, done, total):
        self.check()
        self.bars[name] = (int(done), int(total))
        self.stage = "replay" if name.endswith("replay") else "mapping"
        (self.pace.bar if self.stage == "mapping" else self.pace.play)(name, done, total)

    def part(self):
        """Rough share done: listening 5%, mapping up to 85%, lights and saving the rest."""
        if self.state in ("done",):
            return 1.0
        at = {"queued": 0, "listening": 0.03, "rhythm": 0.06, "mapping": 0.08, "lights": 0.86, "replay": 0.9, "saving": 0.97}[self.stage]
        maps = [d / max(t, 1) for n, (d, t) in self.bars.items() if not n.endswith("replay")]
        if self.stage == "mapping" and maps:
            return round(at + 0.78 * sum(maps) / max(self.what["levels"], len(maps)), 4)
        return at

    def now(self):
        """What is being made: automatic stars are known once the song was heard, and ranked rules can add difficulties."""
        a = self.args
        return dict(self.what, stars=a.stars, names=a.difficulty, levels=len(a.stars)) if getattr(a, "stars", None) and len(a.stars) == len(a.difficulty or ()) else self.what

    def left_now(self):
        return self.pace.left(self.began, self.what["levels"])

    def work(self, model):
        """Makes the map with `model` and says which file it is."""
        from bsgen import generate

        def progress(*x):
            self.progress(*x)
        progress.check = self.check
        self.args.named = lambda title: setattr(self, "title", title)  # once the song is known
        out = generate.run(self.args, model, log=self.say, progress=progress)
        self.result = Path(out).stem
        side = Path(out).with_suffix("") / "details.json"
        if side.exists():  # what the page asked for, so that it can be asked for again
            side.write_text(json.dumps(dict(json.loads(side.read_text()), request=self.what["request"], took=round(time.time() - self.began))))
        if line := options.finished(out):
            self.log.append((round(time.time() - self.began, 1), line))
        self.pace.finished(self.began)

    def view(self, since=0):
        now = self.ended or time.time()
        spent, part = (now - self.began if self.began else 0), self.part()
        left = self.left_now() if self.state == "running" else None
        if left is not None:
            part = spent / (spent + left)
        if self.state == "running":
            part = self.shown = max(self.shown, min(round(part, 4), 0.99))  # the bar never runs backwards
        return dict(id=self.id, title=self.title, state=self.state, stage=self.stage, part=part, error=self.error, result=self.result,
                    seconds=round(spent, 1), left=None if left is None else round(left),
                    bars={k: dict(done=d, total=t) for k, (d, t) in self.bars.items()}, log=list(self.log)[since:], lines=len(self.log), what=self.now())


class Rewrite(Job):
    """One part of a finished map, written again."""

    def __init__(self, path, part, after, **what):
        super().__init__(SimpleNamespace(device=part["dev"], candidates=part["drafts"]), what.pop("title"), what)
        self.path, self.how, self.after = Path(path), part, after

    def left_now(self):
        done = sum(d / max(t, 1) for d, t in self.bars.values())
        spent = time.time() - self.began
        return spent / done * (1 - done) if 0 < done < 1 else None

    def now(self):
        return self.what

    def work(self, model):
        from . import redo
        if not self.path.exists():
            raise ValueError("That map isn't here any more.")
        self.stage = "mapping"
        from . import taste
        with contextlib.nullcontext() if self.how.get("spots") else taste.watch(self.path, "rewrite"):  # weak spots are the program's idea, not yours
            got = redo.rewrite(self.path, model=model, log=self.say, progress=self.progress, check=self.check, **self.how)
        self.result = self.path.stem
        if self.how.get("spots"):
            self.what = dict(self.what, spots=got["spots"], left=got["left"])
            if not got["spots"]:
                return
        self.after(self.path.stem, [self.how["difficulty"]])


class Queue:
    def __init__(self):
        self.jobs, self.order, self.lock = {}, [], threading.Lock()
        self.wake = threading.Condition(self.lock)
        self.loaded = {}
        self.thread = None
        self.held = None  # until when waiting maps wait (see night.py)

    def add(self, job):
        with self.wake:
            self.jobs[job.id] = job
            self.order.append(job.id)
            for old in self.order[:-50]:
                if self.jobs[old].state not in ("queued", "running"):
                    self.jobs.pop(old), self.order.remove(old)
            if self.thread is None:
                self.thread = threading.Thread(target=self._loop, daemon=True, name="maps")
                self.thread.start()
            self.wake.notify()
        return job

    def cancel(self, i):
        job = self.jobs[i]
        job.stop.set()
        if job.state == "queued":
            job.state, job.ended = "stopped", time.time()
        return job

    def hold(self, until):
        with self.wake:
            self.held = until
            self.wake.notify()

    def release(self):
        self.hold(None)

    def forget(self, gone):
        """Takes maps off the list that aren't in the library any more."""
        with self.wake:
            for i in [i for i in self.order if self.jobs[i].state == "done" and gone(self.jobs[i].result)]:
                self.jobs.pop(i), self.order.remove(i)

    def forget_models(self):
        """After the choice of models changes, the next map loads them anew."""
        self.loaded.clear()
        from bsgen import rhythm
        rhythm.loaded.cache_clear()

    def busy(self):
        return any(j.state in ("queued", "running") for j in self.jobs.values())

    def _loop(self):
        while True:
            with self.wake:
                while not (todo := [self.jobs[i] for i in self.order if self.jobs[i].state == "queued"]) or self.held:
                    if self.held and time.time() >= self.held:
                        self.held = None
                    else:
                        self.wake.wait(min(max(self.held - time.time(), 0.05), 30) if self.held else None)
                job = todo[0]
                job.state, job.stage, job.began = "running", "listening", time.time()
            with CARD:
                self._run(job)

    def _run(self, job):
        try:
            from bsgen import generate, hub
            a = job.args
            options.use_threads()
            key = (str(hub.map_model()), a.device)
            if self.loaded.get("key") != key:
                job.say("loading the models")
                self.loaded = dict(key=key, map=generate.load_map_model(None, None, a.device))
            job.work(self.loaded["map"])
            job.state, job.stage = "done", "done"
        except Stopped:
            job.state = "stopped"
        except BaseException as e:
            job.state = "stopped" if job.stop.is_set() else "failed"
            job.error = explain(e)
            job.log.append((0, traceback.format_exc()[-1500:]))
        finally:
            job.ended = time.time()


def explain(e):
    s = str(e) or type(e).__name__
    if "out of memory" in s.lower():
        return "The graphics card ran out of memory. Lower “Drafts per phrase”, “Maps per difficulty” or “Maps at the same time” and try again."
    if "ffmpeg" in s and isinstance(e, (FileNotFoundError, OSError)):
        return "ffmpeg isn't installed or isn't on the PATH. Install it and restart the app."
    if any(w in type(e).__name__ for w in ("HfHub", "LocalEntry", "Connection")) or "huggingface" in s.lower():
        return "The model weights couldn't be downloaded from Hugging Face. Check the internet connection and try again."
    return s[:500]

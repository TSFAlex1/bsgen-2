"""What the person asks of a training step while it runs: pause, finish now, take longer, or end once nothing improves any more.

The app writes it to the file named by BSGEN2_ASK, and trainers look there between steps. Without it nothing changes.
"""
import json
import os
import sys
import time

_seen = dict(at=0.0, said={})


def asked():
    path = os.environ.get("BSGEN2_ASK")
    if path and time.monotonic() - _seen["at"] > 0.5:
        _seen["at"] = time.monotonic()
        try:
            with open(path, encoding="utf-8") as f:
                _seen["said"] = json.load(f)
        except (OSError, ValueError):  # it is being written; what was said before still holds
            pass
    return _seen["said"] if path else {}


def over():
    """Whether the step should end now and use what it has."""
    return bool(asked().get("finish"))


def wait(still=lambda: None):
    """Returns once training may go on, with the seconds that took. `still` is called now and then, to keep the time left as it is."""
    if not asked().get("pause"):
        return 0.0
    t0, beat = time.time(), 0
    print("Paused", flush=True)
    if "torch" in sys.modules:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    while asked().get("pause"):
        if beat % 4 == 0:
            still()
        beat += 1
        time.sleep(0.6)
    print("Going on", flush=True)
    return time.time() - t0


def enough(misses):
    """Whether this many tests in a row without a gain are enough to end the step."""
    most = int(asked().get("patience") or 0)
    if most and misses >= most:
        print(f"{misses} tests in a row brought nothing better, so this step ends here.", flush=True)
        return True
    return False


class Clock:
    """The time a step has. It can be given more while it runs, and doesn't count pauses. A round inside a step gets 1/`share` of what is added."""

    def __init__(self, minutes, spent=0.0, share=None):
        self.base, self.before, self.t0, self.share = minutes, spent, time.time(), share
        self.had = asked().get("more", 0) if share else 0

    @property
    def minutes(self):
        return max(self.base + (asked().get("more", 0) - self.had) / (self.share or 1), 0.01)

    def spent(self):
        return self.before + (time.time() - self.t0) / 60

    def left(self):
        return max(self.minutes - self.spent(), 0.0)

    def wait(self, still=lambda: None):
        self.t0 += wait(still)

    def part(self, still=lambda: None):
        """How far it is, from 0 to 1; 1 as soon as it was asked to finish."""
        self.wait(still)
        return 1.0 if over() else min(self.spent() / self.minutes, 1.0)

"""A plan for the night: maps that wait start at a set time, training follows if wanted, and then the computer sleeps or turns off.

It lives in the app, so the page can be closed, but the app has to stay open.
"""
import os
import subprocess
import sys
import threading
import time

COUNT = 60  # seconds to say no before the computer sleeps
THEN = ("nothing", "sleep", "off")
plan = {}
lock = threading.Lock()


def sleep():
    """Puts the computer to sleep. OSError says it didn't work."""
    if sys.platform == "win32":
        import ctypes
        if not ctypes.windll.powrprof.SetSuspendState(0, 0, 0):
            raise OSError("Windows refused to sleep")
    elif sys.platform == "darwin":
        subprocess.run(["pmset", "sleepnow"], check=True, capture_output=True)
    else:
        subprocess.run(["systemctl", "suspend"], check=True, capture_output=True)


def off():
    if sys.platform == "win32":
        subprocess.run(["shutdown", "/s", "/t", "5", "/c", "BSGen 2 is done for the night."], check=True, capture_output=True)
    elif sys.platform == "darwin":
        subprocess.run(["osascript", "-e", 'tell application "System Events" to shut down'], check=True, capture_output=True)
    else:
        subprocess.run(["systemctl", "poweroff"], check=True, capture_output=True)


def view():
    """What the page shows, or None without a plan."""
    with lock:
        if not plan:
            return None
        return dict({k: plan[k] for k in ("state", "at", "then", "train", "error")}, left=round(max(plan["until"] - time.time(), 0)) if plan["state"] == "count" else None)


def cancel(queue):
    """Waiting maps begin right away again. What runs already goes on."""
    with lock:
        plan.clear()
    queue.release()


def begin(queue, at, train=None, then="nothing", training=lambda: False, awake=lambda on: None, tick=0.5):
    """`at`: when to begin (seconds since 1970), or None for now. `train`: starts the training. `training`: whether it runs."""
    if then not in THEN:
        raise ValueError("That can't be done afterwards.")
    now = time.time()
    if at is not None and not now - 60 < at < now + 7 * 86400:
        raise ValueError("Pick a time within the next week.")
    if at is None and not train and then == "nothing":
        raise ValueError("Set a time, training, or what happens at the end.")
    with lock:
        plan.clear()
        mine = object()
        plan.update(me=mine, state="waiting" if at and at > now else "maps", at=at, then=then, train=bool(train), error=None, until=0)
    if at and at > now:
        queue.hold(at)
    else:
        queue.release()
    threading.Thread(target=_run, args=(mine, queue, train, training, awake, tick), daemon=True, name="night").start()
    return view()


def _run(mine, queue, train, training, awake, tick):
    def on():
        return plan.get("me") is mine

    def to(**k):
        with lock:
            if on():
                plan.update(k)
                return True
        return False

    def wait(while_):
        while on() and while_():
            time.sleep(tick)
        return on()
    awake(True)  # Windows would fall asleep before the time has come
    try:
        if not wait(lambda: plan["at"] and time.time() < plan["at"]):
            return
        queue.release()
        if not to(state="maps") or not wait(queue.busy):
            return
        if train:
            to(state="training")
            try:
                train()
                awake(True)
            except Exception as e:
                to(error=f"The training couldn't start: {getattr(e, 'detail', None) or e}")
            time.sleep(tick)
            if not wait(lambda: training() or queue.busy()):
                return
        if plan.get("then") == "nothing":
            to(state="done")
            return
        if not to(state="count", until=time.time() + COUNT):
            return
        while on() and time.time() < plan.get("until", 0):
            if queue.busy() or training():  # somebody is using it after all
                if not wait(lambda: queue.busy() or training()):
                    return
                to(until=time.time() + COUNT)
            time.sleep(tick)
        if not on():
            return
        then = plan["then"]
        to(state="done")
        awake(False)
        try:
            (sleep if then == "sleep" else off)()
        except (OSError, subprocess.SubprocessError) as e:
            to(error=f"The computer couldn't be put to sleep: {e}" if then == "sleep" else f"The computer couldn't be turned off: {e}")
    finally:
        awake(False)

"""What a song in the studio is called, who it is by and its cover: found when it is added, and changed by the person if it is wrong."""
import threading
from pathlib import Path

from bsgen import artwork, names

_lock = threading.Lock()


def shown(s):
    """What the page may know of a song."""
    return {k: v for k, v in s.items() if k != "path" and k[0] != "_"}


def cover(s, picture):
    """Every cover gets a file of its own, since a map that waits may still need the one before."""
    n = s.get("_covers", 0) + 1
    cover_at(s, n).write_bytes(picture)
    s.update(_covers=n, cover=n)


def cover_at(s, n):
    return Path(s["path"]).with_name(f"cover_{n}.bin")


def read(s, look):
    """What the file says. The search online goes on by itself."""
    told = artwork.read(s["path"], s.get("_file"))
    with _lock:
        s.update(title=told["title"], artist=told["artist"], names="looking" if look else "off", options=[], _told=told)
        if told["picture"]:
            cover(s, told["picture"])
        else:
            s["cover"] = 0
    if look:
        threading.Thread(target=_find, args=(s, told), daemon=True).start()


def _offer(s, options):
    s["_options"] = options
    s["options"] = [dict(title=t, artist=a, seconds=o["seconds"], source=o["source"]) for o in options for t, a in [artwork.spelled(o)]]


def _find(s, told):
    try:
        found = artwork.identify(told["guesses"], told["seconds"], told["picture"])
    except Exception:
        found = dict(hit=None, options=[], cover=None)
    with _lock:
        if s.get("names") != "looking":  # the person was faster
            return
        _offer(s, found["options"])
        if found["hit"]:
            s["title"], s["artist"] = artwork.spelled(found["hit"])
        if found["cover"] and found["cover"] is not told["picture"]:
            cover(s, found["cover"])
        s["names"] = "found" if found["hit"] else "guess"


def again(s, title, artist):
    """Songs that could be meant by what the person typed."""
    guesses = [(title, artist)] if artist else names.guesses(title)
    _, options = artwork.search(guesses, (s.get("_told") or {}).get("seconds"))
    with _lock:
        _offer(s, options)
    return s["options"]


def choose(s, title, artist, option=None, picture=None):
    """The person's word. `option`: take the cover of that one in the list."""
    if option is not None and not picture:
        picture = artwork.cover_of(s["_options"][option])
    with _lock:
        if picture:
            cover(s, picture)
        s.update(title=title, artist=artist, names="yours")
        return bool(picture)


def give(s, a):
    """Tells a map about to be made what is known, so that it doesn't look again. What the settings say comes first."""
    if s.get("names") in (None, "looking", "off"):
        return
    with _lock:
        typed = a.title or a.artist
        if not typed or s["names"] == "yours":
            a.title, a.artist, a.known = a.title or s["title"], a.artist or s["artist"], True
            if not a.cover and s.get("cover"):
                a.cover = str(cover_at(s, s["cover"]))

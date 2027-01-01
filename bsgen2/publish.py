"""Gets a map ready to be uploaded to BeatSaver by hand: what is missing, a description, and a zip with only what belongs in it.

The limits are those in BeatSaver's own source (github.com/beatmaps-io/beatsaver-main): 15 MB, a square cover of at least 256 pixels, and an AI map has to be
declared as one. Nothing is uploaded from here.
"""
import io
import json
import re
import zipfile
from pathlib import Path

from . import modes, ranked

UPLOAD = "https://beatsaver.com/upload"
BIGGEST = 15 << 20
STYLES = dict(style_tech="Tech", style_speed="Speed", style_acc="Accuracy", style_midspeed="Dance")
NAMES = dict(title="_songName", sub="_songSubName", artist="_songAuthorName", mapper="_levelAuthorName")


def level_files(info):
    """Every file a map names in its Info.dat."""
    out = []
    for s in info.get("_difficultyBeatmapSets") or []:
        out += [b.get("_beatmapFilename") for b in s.get("_difficultyBeatmaps") or []]
        out.append((s.get("_customData") or {}).get("_characteristicIconImageFilename"))
    return [f for f in out if f]


def belongs(info):
    return [f for f in (info.get("_songFilename"), info.get("_coverImageFilename"), *level_files(info)) if f]


def cover_of(files, root, info):
    name = info.get("_coverImageFilename")
    return files.get(root + name) if name else None


def details(path):
    side = Path(path).with_suffix("") / "details.json"
    try:
        return json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def check(path, levels=()):
    """What to know before this map goes online. `levels`: from analysis.report(), for what a playtester would say."""
    from PIL import Image
    path, d, out = Path(path), details(path), []
    if not d:
        raise ValueError("This map wasn't made here. Only its mapper should put it online.")
    files = modes.unpack(path)
    at, info = modes.info_of(files)
    root = at[:-len("Info.dat")]
    say = lambda state, title, note="": out.append(dict(state=state, title=title, note=note))
    get = lambda k: str(info.get(NAMES[k]) or "")
    clean = bytes(packed(path))
    mb = len(clean) / (1 << 20)
    say("pass" if len(clean) <= BIGGEST else "fail", f"{mb:.1f} MB", "" if len(clean) <= BIGGEST else "BeatSaver takes 15 MB from a new account. A shorter song, or a lower bitrate, makes it smaller.")
    pic = cover_of(files, root, info)
    try:
        im = Image.open(io.BytesIO(pic)) if pic else None
        fine = im is not None and im.width == im.height and im.width >= 256 and im.format in ("JPEG", "PNG")
        say("pass" if fine else "fail", f"Cover, {im.width} × {im.height}" if im else "No cover", "" if fine else "It has to be a square JPG or PNG of at least 256 pixels. This zip gets one cut to fit." if im else "BeatSaver asks for one. Pick your own below.")
    except Exception:
        say("fail", "The cover can't be read", "Pick another one below.")
    title, artist = get("title"), get("artist")
    say("pass" if title.strip() else "fail", "Song title", "" if title.strip() else "Type it below.")
    say("pass" if artist.strip() else "warn", "Artist", "" if artist.strip() else "It's empty. Type it below.")
    extra = [f for f in files if not f.endswith("/") and f != at and f[len(root):].lower() not in {x.lower() for x in belongs(info)}]
    if extra:
        say("pass", f"{len(extra)} files nobody needs are left out", ", ".join(Path(f).name for f in extra[:6]))
    missing = [f for f in belongs(info) if root + f not in files and not f.lower().startswith("bpminfo")]
    if missing:
        say("fail", "Files are missing", ", ".join(missing[:6]))
    for lv in levels:
        bad = [p for p in lv.get("problems", []) if p["level"] != "info"]
        if bad:
            say("warn", f"{lv['label']}: {len(bad)} {'place' if len(bad) == 1 else 'places'} worth a look", "They are listed on the map's page, and “Fix weak spots” writes them again.")
    edits, parts = len(d.get("edits") or []), len(d.get("rewrites") or [])
    say("warn" if not edits else "pass", "Changed by hand" if edits else "Did you play it?", "" if edits else "Nobody has changed a note of this map yet. Play every difficulty first and fix what feels wrong: people notice.")
    return dict(checks=out, title=re.sub(r" \(AI map\)$", "", title), sub=get("sub"), artist=artist, mapper=get("mapper"), edits=edits, rewrites=parts,
                description=describe(d, levels), tags=tags(d), name=re.sub(r"\s+", " ", f"{artist} - {re.sub(r' .AI map.$', '', title)}".strip(" -")), upload=UPLOAD, ai=ranked.AI_NOTE)


def describe(d, levels=()):
    """An honest description, for the person to add to."""
    s, out = d.get("settings") or {}, []
    edits, parts = len(d.get("edits") or []), len(d.get("rewrites") or [])
    out.append("This map was made with BSGen 2, a program that maps songs with AI." + (" I went over it by hand afterwards." if edits else " I had parts of it written again, the notes are the AI's." if parts else ""))
    if s.get("practice"):
        from . import practice
        out.append(f"It is a practice map for {practice.SKILLS[s['practice']]['name'].lower()}: it gets harder in {len((d.get('practice') or {}).get('steps') or [])} steps, with a rest before each.")
    stars = [f"{lv['label']}: about {lv['stars']:.1f}★" for lv in levels if lv.get("stars")]
    if stars:
        out.append("\n".join(stars) + "\n(estimated, not ranked)")
    extra = [f"{k.lower()}" for k in ("One Saber", "No Arrows", "90°", "360°") if {"One Saber": "OneSaber", "No Arrows": "NoArrows", "90°": "90Degree", "360°": "360Degree"}[k] in (s.get("modes") or [])]
    if extra:
        out.append("Also in " + ", ".join(extra) + ".")
    out.append("Made with https://github.com/TSFAlex1/bsgen-2")
    return "\n\n".join(out)


def tags(d):
    """BeatSaver's style tags that fit, two at most. Genres are for the person to add."""
    req = ((d.get("request") or {}).get("settings")) or {}
    got = sorted(((req.get(k) or 0, t) for k, t in STYLES.items()), reverse=True)
    return [t for v, t in got if v >= 30][:2] or ["Balanced"]


def square(data):
    """A cover BeatSaver takes."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        raise ValueError("That picture can't be read. Use a JPG or PNG.") from None
    if im.width == im.height and im.width >= 256 and im.format == "JPEG" and len(data) < 3 << 20:
        return data
    k = min(im.size)
    a, b = (im.width - k) // 2, (im.height - k) // 2
    im = im.convert("RGB").crop((a, b, a + k, b + k)).resize((min(max(k, 512), 1024),) * 2, Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92)
    return out.getvalue()


def packed(path, names=None, cover=None):
    """The zip to upload: only the files the map names, with its texts and cover as asked. The map in the library stays as it is."""
    files = modes.unpack(path)
    at, info = modes.info_of(files)
    root = at[:-len("Info.dat")]
    want = {f.lower() for f in belongs(info)} | {"bpminfo.dat", "cinema-video.json"}
    keep = {f[len(root):]: b for f, b in files.items() if f.startswith(root) and f[len(root):].lower() in want}
    for k, v in (names or {}).items():
        v = re.sub(r"[\x00-\x1f]", "", str(v)).strip()[:200]
        if k in NAMES and (v or k in ("sub", "artist")):
            info[NAMES[k]] = v if k != "mapper" or re.search(r"bsgen|\bAI\b", v, re.I) else f"{v} + bsgen 2 (AI-generated)"  # BeatSaver asks AI maps to say so here
    pic = cover or cover_of(files, root, info)
    if pic:
        try:
            fits = square(pic)
        except ValueError:
            if cover:
                raise
            fits = None
        if fits is not None and (cover or fits != pic):
            keep.pop(info.get("_coverImageFilename") or "", None)
            info["_coverImageFilename"] = "cover.jpg"
            keep["cover.jpg"] = fits
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Info.dat", json.dumps(info, indent=1, ensure_ascii=False).encode("utf-8"))
        for f, b in keep.items():
            z.writestr(zipfile.ZipInfo(f, (2024, 1, 1, 0, 0, 0)), b, zipfile.ZIP_STORED if f.lower().endswith((".egg", ".ogg", ".jpg", ".png")) else zipfile.ZIP_DEFLATED)
    return out.getvalue()



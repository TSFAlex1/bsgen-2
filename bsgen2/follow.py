"""Lets the notes follow one sound of a song: the singing, the drums, the bass or the melody.

Hybrid Demucs (Défossez, 2021; the weights torchaudio ships) splits the song into those four. The rhythm model then hears a mix in which the chosen sound is
much louder than the rest, so it writes its hits on it. Everything else hears the song as it is. What the rhythm model hears is kept, so a second map of a song
doesn't wait for the split again.
"""
import hashlib
import re
import time
import urllib.request

import numpy as np

from . import paths

URL = "https://download.pytorch.org/torchaudio/models/hdemucs_high_trained.pt"
SIZE, SHA = 334697255, "a004b2790d73ffeaa535db458a1a79b539dfdbafbccc31f275d07e632ebd7816"
RATE = 44100
OUT = ("drums", "bass", "melody", "vocals")  # as the model gives them; what it calls "other" is mostly melody
SOUNDS = dict(vocals="Vocals", drums="Drums", bass="Bass", melody="Melody")
REST_DB = -30.0  # how loud everything else stays
SILENT, WAIT = 35.0, 2.0  # where the sound is so many dB below its loudest for longer than these seconds, the whole song is heard
PIECE, OVER = 10.0, 1.0  # seconds
KEPT = 12  # songs whose split is kept
SPAN = re.compile(r"\s*([\d.:]+)\s*-\s*([\d.:]+)\s*=\s*(\w+)\s*")


def _secs(t):
    out = 0.0
    for x in t.split(":"):
        out = out * 60 + float(x or 0)
    return out


def read(value):
    """(sound for the whole song or None, [(from, to, sound or None)]) of "vocals; 30-60=drums; 1:00-1:20=all"."""
    whole, parts = None, []
    for p in (x for x in str(value or "").split(";") if x.strip()):
        m = SPAN.fullmatch(p)
        sound = (m[3] if m else p.strip()).lower()
        if sound not in SOUNDS and sound != "all":
            raise ValueError(f"Notes can follow {', '.join(SOUNDS)} or all, not {sound[:40]}.")
        sound = None if sound == "all" else sound
        if not m:
            whole = sound
            continue
        try:
            a, b = _secs(m[1]), _secs(m[2])
        except ValueError:
            raise ValueError(f"{p.strip()[:60]} isn't a part of a song. Use seconds or minutes, such as 0:30-1:00=drums.") from None
        if b > a:
            parts.append((a, b, sound))
    return whole, parts


def needed(value):
    whole, parts = read(value)
    return bool(whole or any(s for _, _, s in parts))


def weights(log=lambda m: None, check=lambda: None):
    """The model's file, downloaded the first time."""
    path = paths.HOME / "separate" / "hdemucs.pt"
    if path.exists() and path.stat().st_size == SIZE:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    log(f"getting the model that splits songs, {SIZE / 1e6:.0f} MB, once")
    tmp, have, said = path.with_suffix(".part"), hashlib.sha256(), time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "bsgen2"}), timeout=60) as r, open(tmp, "wb") as f:
            done = 0
            while chunk := r.read(1 << 20):
                check()
                f.write(chunk)
                have.update(chunk)
                done += len(chunk)
                if time.time() - said > 5:
                    said = time.time()
                    log(f"{done / 1e6:.0f} of {SIZE / 1e6:.0f} MB")
    except OSError as e:
        tmp.unlink(missing_ok=True)
        if getattr(e, "errno", None) == 28:
            raise ValueError("There isn't enough free disk space for the model that splits songs (335 MB).") from None
        raise ValueError("The model that splits songs couldn't be downloaded. Check the internet connection, or set “Notes follow” to the whole song.") from None
    if have.hexdigest() != SHA:
        tmp.unlink(missing_ok=True)
        raise ValueError("The model that splits songs arrived damaged. Try again.")
    tmp.replace(path)
    return path


def split(y, sr, dev="cpu", log=lambda m: None, check=lambda: None):
    """{sound: mono audio at RATE} of a mono or stereo song."""
    import librosa
    import torch

    from . import hdemucs
    path = weights(log, check)
    y = np.atleast_2d(np.asarray(y, np.float32))
    if sr != RATE:
        y = librosa.resample(y, orig_sr=sr, target_sr=RATE)
    y = np.repeat(y, 2, 0) if len(y) == 1 else y[:2]
    model = hdemucs.hdemucs_high(["drums", "bass", "other", "vocals"])
    model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    model.to(dev).eval()
    began, n = time.time(), y.shape[1]
    mid, wide = float(y.mean()), float(y.std()) + 1e-8
    x = torch.from_numpy((y - mid) / wide)
    piece, over = int(PIECE * RATE), int(OVER * RATE)
    out, sure = np.zeros((4, n), np.float32), np.zeros(n, np.float32)
    log("splitting the song into drums, bass, melody and vocals")
    with torch.inference_mode():
        for a in range(0, max(n - over, 1), piece):
            check()
            b = min(a + piece + over, n)
            part = x[:, a:b]
            if b - a < RATE:  # too short for the model
                part = torch.nn.functional.pad(part, (0, RATE - (b - a)))
            got = model(part[None].to(dev))[0].mean(1)[:, :b - a].cpu().numpy()
            ramp = np.ones(b - a, np.float32)
            k = min(over, b - a)
            if a:
                ramp[:k] = np.linspace(0, 1, k, dtype=np.float32)
            if b < n:
                ramp[-k:] *= np.linspace(1, 0, k, dtype=np.float32)
            out[:, a:b] += got * ramp
            sure[a:b] += ramp
    del model
    out = out / np.maximum(sure, 1e-4) * wide
    log(f"split in {time.time() - began:.0f} s")
    return dict(zip(OUT, out))


def heard(y, sr, dev="cpu", log=lambda m: None, check=lambda: None):
    """({sound: what the rhythm model hears when it is followed}, {sound: its loudness over time in dB, 10 a second}), from the last time if it was split before."""
    from bsgen import sample
    y = np.asarray(y, np.float32)
    key = hashlib.sha1((y[::7] * 1000).astype(np.int16).tobytes() + f"{sr} {y.shape} {REST_DB}".encode()).hexdigest()[:20]
    folder = paths.HOME / "separate"
    path = folder / f"{key}.npz"
    if path.exists():
        try:
            with np.load(path) as z:
                got = {s: z[s] for s in SOUNDS}, {s: z[s + "_db"] for s in SOUNDS}
            path.touch()
            log("the song was split before")
            return got
        except Exception:
            path.unlink(missing_ok=True)
    stems = split(y, sr, dev, log, check)
    whole = sum(stems.values())
    rest, mels, loud = 10 ** (REST_DB / 20), {}, {}
    hop = RATE // 10
    for s, x in stems.items():
        mels[s] = sample.song_mel(x + rest * (whole - x), RATE)[0]
        k = len(x) // hop
        loud[s] = (20 * np.log10(np.sqrt((x[:k * hop].reshape(k, hop) ** 2).mean(1)) + 1e-6)).astype(np.float16)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f"{key}.part.npz"
    np.savez_compressed(tmp, **mels, **{s + "_db": v for s, v in loud.items()})
    tmp.replace(path)
    for old in sorted((p for p in folder.glob("*.npz") if re.fullmatch(r"[0-9a-f]{20}", p.stem)), key=lambda p: p.stat().st_mtime)[:-KEPT]:
        old.unlink(missing_ok=True)
    return mels, loud


def present(db):
    """Whether a sound can be heard, ten times a second. Gaps up to WAIT are part of the music."""
    db = np.asarray(db, np.float32)
    if db.max() < -45:
        return np.zeros(len(db), bool)
    on = db > max(db.max() - SILENT, -55)
    edge = np.flatnonzero(np.diff(np.r_[0, ~on, 0]))
    for a, b in zip(edge[::2], edge[1::2]):
        if b - a <= WAIT * 10:
            on[a:b] = True
    return on


def listen(value, logmel, fps, y, sr, dev="cpu", log=lambda m: None, check=lambda: None):
    """What the rhythm model should hear instead of `logmel`."""
    whole, parts = read(value)
    if not needed(value):
        return logmel
    mels, loud = heard(y, sr, dev, log, check)
    there = {}
    for s in {whole, *(p[2] for p in parts)} - {None}:
        there[s] = present(loud[s])
        mels[s] = np.array(mels[s])
        quiet = ~there[s][np.minimum((np.arange(len(mels[s])) / fps * 10).astype(int), len(there[s]) - 1)]
        k = min(len(quiet), len(logmel))
        mels[s][:k][quiet[:k]] = logmel[:k][quiet[:k]]
        log(f"notes follow the {s}, heard in {there[s].mean():.0%} of the song" + ("" if there[s].mean() > 0.97 else "; elsewhere they follow the whole song"))
        if there[s].mean() < 0.05:
            log(f"note: there is hardly any {s} in this song")
    fit = lambda m: m[:len(logmel)] if len(m) >= len(logmel) else np.vstack([m, np.repeat(m[-1:], len(logmel) - len(m), 0)])
    out = np.array(fit(mels[whole]) if whole else logmel)
    for a, b, s in parts:
        i, j = int(a * fps), min(int(np.ceil(b * fps)), len(out))
        out[i:j] = fit(mels[s])[i:j] if s else logmel[i:j]
    return out

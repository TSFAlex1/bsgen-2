"""Models you keep: save a trained one under a name, rename it, take it to another computer or share it, and bring one in.

Saved models live in workspace/models. A shared file (.bsmodel) is a zip of plain numbers and text (safetensors and JSON), so opening
one from someone else can't run code the way opening a pickled .pt file could.
"""
import json
import re
import shutil
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

import numpy as np

from bsgen import hub

from . import paths

KINDS = dict(map="Map model", rhythm="Rhythm model", player="Replay model", critic="Critic")
FORMAT = 1
SKIP = ("model", "raw", "opt", "step", "best", "before", "spent", "held", "mix")


def folder():
    return hub.home() / "models"


def plain(x):
    if hasattr(x, "tolist"):
        return x.tolist()
    raise TypeError(f"{type(x).__name__} can't be saved")


def read(path):
    """(everything but the weights, weights) of a checkpoint of either format, without running anything stored in it."""
    import torch
    path = Path(path)
    if path.suffix == ".safetensors":
        from safetensors.torch import load_file
        return json.loads(path.with_suffix(".json").read_text()), load_file(path)
    with torch.serialization.safe_globals([np.dtype, np.ndarray, np._core.multiarray._reconstruct, np._core.multiarray.scalar, *{type(np.dtype(t)) for t in ("f4", "f8", "i4", "i8", "i2", "i1", "?")}]):
        ck = torch.load(path, map_location="cpu", weights_only=True)
    return {k: v for k, v in ck.items() if k not in SKIP}, ck["model"]


def kind_of(about):
    if "args" in about and "mappers" in about:
        return "map"
    if "conds" in about.get("config", ()):
        return "player"
    if "config" in about:
        return "rhythm" if "patterns" in about else "critic"
    raise ValueError("This isn't a map, rhythm, replay or critic model.")


def try_out(kind, path):
    """Opens it the way the app would, so that a broken or foreign file is refused now and not in the middle of a map."""
    if kind == "map":
        from bsgen import sample
        sample.load_model(path, "cpu")
    elif kind == "rhythm":
        from bsgen import rhythm
        rhythm.load(path, "cpu")
    elif kind == "player":
        from bsgen import botplay
        botplay.load_player(path, "cpu")
    else:
        from . import critic
        critic.load(path, "cpu")


def name_for(name, kind):
    name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", "", str(name or ""))).strip()[:60]
    return name or f"{KINDS[kind]}, {time.strftime('%d %b %Y')}"


def where(i):
    p = folder() / str(i)
    if not re.fullmatch(r"[0-9a-f]{10}", str(i)) or not (p / "card.json").exists():
        raise ValueError("That saved model isn't there any more.")
    return p


def card(i):
    return json.loads((where(i) / "card.json").read_text(encoding="utf-8"))


def write_card(p, c):
    tmp = p / "card.tmp"
    tmp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p / "card.json")


def weights(i):
    p = where(i)
    return p / f"{json.loads((p / 'card.json').read_text(encoding='utf-8'))['kind']}.safetensors"


def saved(kind=None):
    out = []
    for p in folder().glob("*/card.json") if folder().exists() else ():
        try:
            if p.parent.name.startswith("."):
                continue
            c = json.loads(p.read_text(encoding="utf-8"))
            w = p.parent / f"{c['kind']}.safetensors"
            if w.exists() and kind in (None, c["kind"]):
                out.append(dict(c, id=p.parent.name, size=w.stat().st_size))
        except (OSError, ValueError, KeyError):
            continue
    return sorted(out, key=lambda c: -c["saved"])


def put(kind, about, tensors, c, test=False):
    """Writes a new saved model completely or not at all."""
    from safetensors.torch import save_file
    folder().mkdir(parents=True, exist_ok=True)
    i = uuid.uuid4().hex[:10]
    tmp = folder() / f".{i}"
    tmp.mkdir()
    try:
        (tmp / f"{kind}.json").write_text(json.dumps(about, default=plain), encoding="utf-8")
        save_file({k: v.contiguous().clone() for k, v in tensors.items()}, tmp / f"{kind}.safetensors")
        if test:
            try:
                try_out(kind, tmp / f"{kind}.safetensors")
            except Exception as e:
                raise ValueError(f"This {KINDS[kind].lower()} doesn't fit this version of the app ({type(e).__name__}).") from None
        write_card(tmp, dict(c, kind=kind, saved=time.time()))
        tmp.rename(folder() / i)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return i


def facts_of(kind):
    try:
        return json.loads(hub.trained(kind).with_name("result.json").read_text())
    except (OSError, ValueError):
        return {}


def save(kind, name=None):
    """Keeps a copy of the model trained here, so that later training can't replace it."""
    p = hub.trained(kind)
    if kind not in KINDS or not p.exists():
        raise ValueError("There is no trained model to save yet.")
    about, tensors = read(p)
    return put(kind, about, tensors, dict(name=name_for(name, kind), facts=facts_of(kind), check=hub.checked(kind), of=hub.stamp(p)))


def keep(kind):
    """Before new training starts: a model that proved itself, or that is in use by choice, is saved unless it already is."""
    p = hub.trained(kind)
    if not p.exists() or not ((hub.checked(kind) or {}).get("verdict") == "better" or hub.choice(kind) == "trained"):
        return None
    if any(c.get("of") == hub.stamp(p) for c in saved(kind)):
        return None
    return save(kind, f"{KINDS[kind]} before {time.strftime('%d %b %Y, %H:%M')}")


def promote(kind, path, facts):
    """Makes a finished model the one trained here."""
    keep(kind)
    p = hub.trained(kind)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    shutil.copyfile(path, tmp)
    tmp.replace(p)
    p.with_name("check.json").unlink(missing_ok=True)
    p.with_name("result.json").write_text(json.dumps(facts))


def rename(i, name):
    c = card(i)
    write_card(where(i), dict(c, name=name_for(name, c["kind"])))


def remove(i):
    shutil.rmtree(where(i))


def file_name(name):
    return re.sub(r'[\\/:*?"<>|]+', " ", name).strip(" .") + ".bsmodel"


def export(i, out):
    """Writes the .bsmodel file; returns the name to give it."""
    p, c = where(i), card(i)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:  # weights hardly shrink
        pack(z, "", c, p / f"{c['kind']}.json", weights(i))
    return file_name(c["name"])


def pack(z, at, c, about, tensors):
    """One model as three files of the zip, under the folder `at`."""
    share = {k: c[k] for k in ("name", "kind", "saved", "facts") if k in c}
    if c.get("check"):
        share["check"] = {k: v for k, v in c["check"].items() if k != "stamp"}
    z.writestr(at + "card.json", json.dumps(dict(share, format=FORMAT), ensure_ascii=False, indent=1))
    z.write(about, at + "model.json")
    z.write(tensors, at + "model.safetensors")


def export_set(want, name, out):
    """All kinds of models in one file. `want` says which version of each: "trained", "saved:<id>", "shipped" or "base"; anything else leaves the
    kind out. Models everybody has with the app are only noted, not copied."""
    from safetensors.torch import save_file
    want = {k: v for k, v in want.items() if k in KINDS and (v in ("trained", "shipped", "base") or str(v).startswith("saved:"))}
    if not any(v == "trained" or v.startswith("saved:") for v in want.values()):
        raise ValueError("Pick at least one model you trained, saved or imported. The ones that come with the app are on every computer that has it.")
    name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", "", str(name or ""))).strip()[:60] or f"My models, {time.strftime('%d %b %Y')}"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z, tempfile.TemporaryDirectory(dir=paths.HOME) as t:
        for kind, v in want.items():
            if v.startswith("saved:"):
                c = card(v[6:])
                if c["kind"] != kind:
                    raise ValueError(f"That isn't a {KINDS[kind].lower()}.")
                pack(z, f"{kind}/", c, where(v[6:]) / f"{kind}.json", weights(v[6:]))
            elif v == "trained":
                p = hub.trained(kind)
                if not p.exists():
                    raise ValueError(f"There is no {KINDS[kind].lower()} trained here.")
                about, tensors = read(p)
                (Path(t) / "about.json").write_text(json.dumps(about, default=plain), encoding="utf-8")
                save_file({k: x.contiguous().clone() for k, x in tensors.items()}, Path(t) / "x.safetensors")
                pack(z, f"{kind}/", dict(name=name_for(name, kind), kind=kind, saved=time.time(), facts=facts_of(kind), check=hub.checked(kind)), Path(t) / "about.json", Path(t) / "x.safetensors")
        z.writestr("set.json", json.dumps(dict(format=FORMAT, name=name, models={k: v if v in ("base", "shipped") else "here" for k, v in want.items()}), ensure_ascii=False, indent=1))
    return file_name(name)


def bring_in_set(path):
    """Adds every model of a file made by export_set. Returns its name and what to choose to use it as it was, or None for any other file."""
    if not zipfile.is_zipfile(path):
        return None
    with zipfile.ZipFile(path) as z:
        if "set.json" not in z.namelist():
            return None
        if z.getinfo("set.json").file_size > 1 << 20:
            raise ValueError("This set of models is damaged.")
        room_for(sum(x.file_size for x in z.infolist()))
        try:
            c = json.loads(z.read("set.json"))
            listed = {k: v for k, v in c["models"].items() if k in KINDS and v in ("here", "base", "shipped")}
            new = c.get("format", 0) > FORMAT
        except Exception:
            raise ValueError("This set of models is damaged.") from None
        if new:
            raise ValueError("These models were saved by a newer version of the app. Update first.")
        use, put_in = {}, []
        try:
            for kind, v in listed.items():
                if v == "here":
                    i = unpack(z, f"{kind}/", kind)
                    put_in.append(i)
                    if card(i)["kind"] != kind:
                        raise ValueError("This set of models is damaged.")
                    use[kind] = f"saved:{i}"
                elif v == "base" or (hub.SHIPPED / f"{kind}.safetensors").exists():
                    use[kind] = v
        except BaseException:  # all of them or none
            for i in put_in:
                remove(i)
            raise
    if not put_in:
        raise ValueError("There are no models in this file.")
    return dict(name=re.sub(r"[\x00-\x1f\x7f]", "", str(c.get("name") or "Models"))[:60], use=use, names={k: card(v[6:])["name"] if v.startswith("saved:") else None for k, v in use.items()})


def room_for(size):
    """Models may be of any size, but a zip says how big it gets, so a disk that is too full is known before anything is written."""
    free = shutil.disk_usage(paths.HOME).free
    if size > free:
        raise ValueError(f"There isn't enough free disk space for this: it needs {size / 1e9:.1f} GB and {free / 1e9:.1f} GB are free.")


def unpack(z, at, stem):
    """Adds one model of an open .bsmodel zip."""
    from safetensors.torch import load_file
    files = {n: at + n for n in ("card.json", "model.json", "model.safetensors")}
    if not set(files.values()) <= set(z.namelist()):
        raise ValueError("This model file is damaged.")
    if z.getinfo(files["card.json"]).file_size > 1 << 20:
        raise ValueError("This model file is damaged.")
    room_for(2 * sum(z.getinfo(n).file_size for n in files.values()))  # unpacked, and then the copy that is kept
    try:
        c, about = json.loads(z.read(files["card.json"])), json.loads(z.read(files["model.json"]))
        with tempfile.TemporaryDirectory(dir=paths.HOME) as t:
            with z.open(files["model.safetensors"]) as a, open(Path(t) / "x.safetensors", "wb") as b:
                shutil.copyfileobj(a, b)
            tensors = {k: v.clone() for k, v in load_file(Path(t) / "x.safetensors").items()}
        if c.get("format", 0) > FORMAT:
            raise ValueError("This model was saved by a newer version of the app. Update first.")
        kind = kind_of(about)
    except (ValueError, OSError):
        raise
    except MemoryError:
        raise ValueError("This model needs more memory than this computer has free.") from None
    except Exception:
        raise ValueError("This model file is damaged.") from None
    facts = {str(k)[:40]: v for k, v in c["facts"].items() if isinstance(v, (int, float, str))} if isinstance(c.get("facts"), dict) else {}
    claim = c.get("check") if isinstance(c.get("check"), dict) else {}
    return put(kind, about, tensors, dict(name=name_for(c.get("name") or stem, kind), facts=facts, check=None,
                                          claim=claim.get("verdict") if claim.get("verdict") in ("better", "same", "worse", "unsure") else None, brought=True), test=True)


def bring_in(path, name=None):
    """Adds a .bsmodel file, or a best.pt made by this app, to the saved models."""
    import torch
    path, stem = Path(path), Path(name or path).stem
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            if {"card.json", "model.json", "model.safetensors"} <= set(z.namelist()):
                return unpack(z, "", stem)
    try:
        about, tensors = read(path)
        if not all(torch.is_tensor(v) for v in tensors.values()):
            raise ValueError
        kind = kind_of(about)
    except Exception:
        raise ValueError("This isn't a model this app knows. It opens .bsmodel files, and best.pt files from its own training.") from None
    return put(kind, about, tensors, dict(name=name_for(stem if stem != "best" else None, kind), facts={}, check=None, brought=True), test=True)

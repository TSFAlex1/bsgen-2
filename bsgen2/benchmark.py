"""Compares this project with bsgen 1.5.3 on maps uploaded after its release, which no model here has seen.

    python -m bsgen2.data.fakes --split test --songs 90      # drafts by the map model on unseen songs
    python -m bsgen2.train.critic --half a --out runs/critic-a   (and b)
    python -m bsgen2.benchmark critic --a runs/critic-a/best.pt --b runs/critic-b/best.pt
    python -m bsgen2.benchmark rhythm --new runs/rhythm/best.pt   # guessing the human's next beat
    python -m bsgen2.benchmark write --new runs/rhythm/best.pt --songs 60   # writing whole rhythms alone
    python -m bsgen2.benchmark maps --songs 12               # whole maps by both, a minute of each song
"""
import argparse
import json
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from . import paths


def spread(x, n=None, seed=0, sure=95):
    """Mean and its bootstrap interval, 95% unless it should be surer. `x` holds one number per song, songs being what varies."""
    x = np.asarray(x, float)
    n = n or (4000 if sure <= 99 else 40000)  # the far ends need more draws
    m = x[np.random.default_rng(seed).integers(0, len(x), (n, len(x)))].mean(1)
    return dict(mean=round(float(x.mean()), 4), low=round(float(np.percentile(m, 50 - sure / 2)), 4), high=round(float(np.percentile(m, 50 + sure / 2)), 4), n=len(x))


def traits(t):
    """What a window looks like, measured without any model."""
    k = t["new"] == 1
    d, c, hand, cell = t["dir"][k], t["cont"][k], t["hand"][k], t["cell"][k]
    x = cell % 4
    turn = np.degrees(np.abs(np.arctan2(c[:, 4], c[:, 5])))
    cut = d != 8
    return dict(dots=np.mean(d == 8), diagonals=np.mean((d >= 4) & (d < 8)), sideways=np.mean((d == 2) | (d == 3)), top_row=np.mean(cell >= 8),
                middle_row=np.mean((cell >= 4) & (cell < 8)), outer=np.mean((x == 0) | (x == 3)), crossed=np.mean(((hand == 0) & (x >= 2)) | ((hand == 1) & (x <= 1))),
                travel=np.mean(np.hypot(c[:, 2], c[:, 3])), turn=np.mean(np.where(cut, 180 - turn, 0)) / 180,
                repeat=np.mean((c[1:, 2] == c[:-1, 2]) & (c[1:, 3] == c[:-1, 3])) if k.sum() > 2 else 0.0, resets=np.mean(c[:, 10]))


def critic_part(a):
    import torch

    from . import critic
    from .data import sets
    from .train.critic import load_windows
    torch.set_num_threads(1)  # many tiny batches; more threads only get in each other's way
    songs = load_windows(a.data, "test", sets.diffs(a.data, "test"))
    A, B = critic.load(a.a), critic.load(a.b)
    main = critic.load(a.main) if a.main else None

    @torch.no_grad()
    def rate(m, tables):
        return m.score(critic.collate(tables))[0].numpy()
    first, best, human, right, dist = [], [], [], [], []
    every = [(traits(h), [traits(f) for f in fs]) for _, gs in songs for (h, fs), _ in gs]
    keys = list(every[0][0])
    sd = {k: np.std([e[0][k] for e in every]) + 1e-6 for k in keys}
    for _, groups in songs:
        s1, s2, s3, r, d = [], [], [], [], []
        for (h, fakes), _ in groups:
            for pick, mark in ((A, B), (B, A)):
                p, m = rate(pick, fakes), rate(mark, [h, *fakes])
                s1.append(m[1:].mean()), s2.append(m[1 + p.argmax()]), s3.append(m[0])
            if main:
                m = rate(main, [h, *fakes])
                r.append(np.mean(m[0] > m[1:]))
                far = lambda t: np.mean([abs(t[k] - th[k]) / sd[k] for k in keys])
                th, tf = traits(h), [traits(f) for f in fakes]
                d.append((np.mean([far(t) for t in tf]), far(tf[int(m[1:].argmax())])))
        first.append(np.mean(s1)), best.append(np.mean(s2)), human.append(np.mean(s3))
        if main:
            right.append(np.mean(r)), dist.append(np.mean(d, 0))
    out = dict(songs=len(songs), windows=len(every), one_draft=spread(first), picked=spread(best), human=spread(human),
               gain=spread(np.array(best) - np.array(first)), closed=round(float((np.mean(best) - np.mean(first)) / (np.mean(human) - np.mean(first))), 3))
    if main:
        dist = np.array(dist)
        out.update(human_over_draft=spread(right), distance_one=spread(dist[:, 0]), distance_picked=spread(dist[:, 1]), distance_change=spread(dist[:, 1] - dist[:, 0]))
    return out


def rhythm_one(x):
    import torch

    from .data import sets
    from .train import rhythm as tr
    row, new = x
    torch.set_num_threads(1)
    from bsgen import hub, rhythm
    out = []
    for m in (rhythm.load(hub.base_rhythm(), "cpu"), rhythm.load(new, "cpu")):
        det = bool(m.config.get("detail"))
        s, n = tr.loss_of(m, sets.collate([sets.Songs([row], m.vocab, train=False, crop=768, detail=det)[0]]), "cpu")
        out.append(float(s) / float(n))
    return row["id"], out


def rhythm_part(a):
    import torch

    from .data import sets
    rows = sets.diffs(a.data, "test")
    with ProcessPoolExecutor(os.cpu_count()) as ex, torch.no_grad():
        got = list(ex.map(rhythm_one, [(r, a.new) for r in rows]))
    by = {}
    for i, v in got:
        by.setdefault(i, []).append(v)
    v = np.array([np.mean(x, 0) for x in by.values()])
    return dict(difficulties=len(got), old=spread(v[:, 0]), new=spread(v[:, 1]), change=spread(v[:, 1] - v[:, 0]), better=round(float(np.mean(v[:, 1] < v[:, 0])), 3))


def rhythm_marks(t, human, logmel, fps, bt, off):
    """A whole rhythm next to the one a person wrote for the same song and stars."""
    from bsgen import rhythm
    from bsgen.tokens import TICKS
    t = np.unique(t)
    near = lambda a, b: np.min(np.abs(a[:, None] - b[None]), 1) <= 2  # 1/24 of a beat
    p, r = near(t, human).mean(), near(human, t).mean()
    gaps = lambda x: np.histogram(np.log2(np.clip(np.diff(x) / TICKS, 1 / 16, 16)), np.arange(-4, 4.26, 0.25))[0] / max(len(x) - 1, 1)
    return dict(match=2 * p * r / max(p + r, 1e-9), gaps=np.abs(gaps(t) - gaps(human)).sum() / 2, density=abs(np.log(len(t) / len(human))),
                on_sound=rhythm.on_accents(t, rhythm.accents(logmel, fps), bt, off), repeats=abs(rhythm.bar_repeat(t) - rhythm.bar_repeat(human)),
                loudness=abs(rhythm.loud_corr(t, logmel, fps, bt, off) - rhythm.loud_corr(human, logmel, fps, bt, off)))


def write_one(x):
    import torch

    from .data import sets
    row, which, tries, hot, *dev = x
    dev, seed = dev[0] if dev else "cpu", dev[1] if len(dev) > 1 else 7
    torch.set_num_threads(1)
    from bsgen import hub, rhythm
    m = rhythm.loaded(str(which or hub.base_rhythm()), dev)
    with np.load(row["file"]) as z:
        logmel, fps, notes, bt = z["logmel"], float(z["fps"]), z[f"{row['name']}.notes"], z[f"{row['name']}.beat_times"]
    human, off = sets.hit_ticks(notes, row["offset"]), row["offset"]
    if hot is not None:
        m.temp_add = hot
    t = rhythm.best_of(m, logmel, fps, bt, off, row["n_beats"], row["stars"], tries, dev=dev, gen=torch.Generator(device=dev).manual_seed(seed))
    return row["id"], bool(which), rhythm_marks(np.asarray(t), human, logmel, fps, bt, off) if len(t) > 9 else None


def write_part(a):
    """Both rhythm models write whole songs by themselves, the way the app uses them. Unlike `rhythm`, nobody hands them the human's last beats."""
    from .data import sets
    by = {}
    for r in sets.diffs(a.data, a.split):
        if r["n_beats"] <= 700:
            by.setdefault(r["id"], []).append(r)
    ids = sorted(by)
    ids = [ids[i] for i in np.random.default_rng(5).permutation(len(ids))][a.skip:a.skip + a.songs]
    todo = [(by[i][k % len(by[i])], w, a.tries, a.temp_add if w else None) for k, i in enumerate(ids) for w in (None, a.new)]
    got = {}
    with ProcessPoolExecutor(a.workers) as ex:
        for i, w, m in ex.map(write_one, todo):
            got.setdefault(i, {})[w] = m
            print(len(got), i, "new" if w else "old", m and {k: round(float(v), 3) for k, v in m.items()}, flush=True)
    v = [g for g in got.values() if g.get(False) and g.get(True)]
    return {k: dict(old=spread([g[False][k] for g in v]), new=spread([g[True][k] for g in v]), change=spread([g[True][k] - g[False][k] for g in v])) for k in v[0][False]}


def make_one(x):
    """One song, one difficulty, by one of the two set-ups, starting from the same audio, stars, tempo search and seed."""
    audio, stars, mode, folder, seed, new = x
    import torch
    torch.set_num_threads(1)
    os.environ.update(dict(BSGEN2_MAP="base", BSGEN2_RHYTHM="base", BSGEN2_CRITIC="base") if mode == "old" else new)
    from bsgen import generate

    from . import analysis
    args = ["--audio", audio, "--stars", str(stars), "--difficulty", "ExpertPlus", "--seed", str(seed), "--out", folder, "--no-lookup", "--star-tries", "1",
            "--device", "cpu", *(["--candidates", "1", "--playtest", "0"] if mode == "old" else ["--candidates", "4"])]
    a = generate.parser().parse_args(args)
    out = generate.run(a, generate.load_map_model(None, None, "cpu"), log=lambda *_: None)
    lv = analysis.report(out, wave=False)["levels"][0]
    m = {r["key"]: r["value"] for r in lv["metrics"]}
    return mode, dict(asked=stars, stars=lv["stars"], score=lv["score"], problems=100 * sum(p["level"] != "info" for p in lv["problems"]) / lv["counts"]["notes"], **m)


def human_clip(f, info, row, start, end):
    """The human's own map of the same stretch, in the same numbers."""
    from bsgen import beatmap

    from . import analysis
    d = beatmap.read_difficulty(f, info, "Standard", row["name"])
    cut = lambda x: x[(x["time"] >= start) & (x["time"] < end)]
    return analysis.measure(cut(d.notes), cut(d.bombs), cut(d.walls), d.njs, info.bpm, row["name"])[0]


def compare(rows):
    """Whole maps, song by song. `apart` is how far a map is from the human's map of the same minute, over all the numbers the map page shows."""
    by = {}
    for r in rows:
        by.setdefault(r["song"], {})[r["mode"]] = r
    by = [v for v in by.values() if len(v) == 3]
    keys = [k for k in by[0]["human"] if k in by[0]["old"] and k not in ("mode", "song", "asked", "stars", "nps", "hps", "peak_nps", "on_sound")]  # rhythm is the same model on both sides
    sd = {k: np.std([v["human"][k] for v in by]) + 1e-6 for k in keys}
    miss = lambda v, m, k: min(abs(v[m][k] - v["human"][k]) / sd[k], 4.0)
    out = {}
    for name, f in dict(apart=lambda v, m: np.mean([miss(v, m, k) for k in keys]), score=lambda v, m: v[m]["score"], problems=lambda v, m: v[m]["problems"],
                        star_miss=lambda v, m: abs(v[m]["stars"] - v[m]["asked"]), **{k: (lambda v, m, k=k: miss(v, m, k)) for k in keys}).items():
        old, new = (np.array([f(v, m) for v in by]) for m in ("old", "new"))
        out[name] = dict(old=round(float(old.mean()), 3), new=round(float(new.mean()), 3), change=spread(new - old))
    return out


def maps_part(a):
    """Needs the songs themselves, so it downloads the chosen test maps again and deletes them afterwards."""
    import subprocess

    from bsgen import beatmap

    from .data import prepare, sets
    rows = {}
    for r in sets.diffs(a.data, a.split):
        if 4 <= r["stars"] <= 11 and r["seconds"] > 80:
            rows.setdefault(r["id"], r)
    ids = sorted(rows)
    ids = [ids[i] for i in np.random.default_rng(3).permutation(len(ids))][a.skip:a.skip + a.songs]
    hashes = {r["id"]: r["hash"] for r in prepare.index(Path(a.data))}
    new = {f"BSGEN2_{k.upper()}": str(v or "base") for k, v in (("map", a.new_map), ("rhythm", a.new_rhythm), ("critic", a.new_critic))}
    out = []
    with tempfile.TemporaryDirectory() as t:
        todo = []
        for k, i in enumerate(ids):
            z = Path(t) / f"{i}.zip"
            z.write_bytes(prepare._download(hashes[i]))
            wav = Path(t) / f"{i}.wav"
            with beatmap.open_map(z) as f:
                info = beatmap.read_info(f)
                src = Path(t) / f"{i}.ogg"
                src.write_bytes(f.read(beatmap._member(f, info.audio_file)))
                out.append(dict(human_clip(f, info, rows[i], 15, 15 + a.seconds), mode="human", song=i, asked=rows[i]["stars"], stars=rows[i]["stars"]))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "15", "-t", str(a.seconds), "-i", str(src), str(wav)], check=True)
            for mode in ("old", "new"):
                todo.append((str(wav), round(rows[i]["stars"] * 2) / 2, mode, str(Path(t) / f"{mode}{k}"), 100 + k, new))
        with ProcessPoolExecutor(a.workers, max_tasks_per_child=1, mp_context=__import__("multiprocessing").get_context("spawn")) as ex:
            for (mode, m), job in zip(ex.map(make_one, todo), todo):
                out.append(dict(m, mode=mode, song=Path(job[0]).stem))
                print(mode, Path(job[0]).stem, m["asked"], m["stars"], m["score"], round(m["problems"], 2), flush=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=["critic", "rhythm", "write", "maps"])
    ap.add_argument("--data", default=str(paths.DATA))
    ap.add_argument("--out", help="also write the numbers here")
    ap.add_argument("--a"), ap.add_argument("--b"), ap.add_argument("--main"), ap.add_argument("--new")
    ap.add_argument("--songs", type=int, default=12), ap.add_argument("--skip", type=int, default=0)
    ap.add_argument("--seconds", type=int, default=60), ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--tries", type=int, default=8, help="rhythms written before the best is kept")
    ap.add_argument("--split", default="test", help="val to tune on, test only to report")
    ap.add_argument("--temp-add", type=float, help="added to the new rhythm model's sampling temperature")
    ap.add_argument("--new-map"), ap.add_argument("--new-rhythm"), ap.add_argument("--new-critic")
    a = ap.parse_args()
    t0 = time.time()
    got = dict(critic=critic_part, rhythm=rhythm_part, write=write_part, maps=maps_part)[a.part](a)
    print(json.dumps(got if a.part != "maps" else compare(got), indent=1), f"\n{time.time() - t0:.0f} s")
    if a.out:
        Path(a.out).write_text(json.dumps(got, indent=1))


if __name__ == "__main__":
    main()

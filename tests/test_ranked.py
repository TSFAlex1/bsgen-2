"""The ranking-criteria checks have to catch each kind of mistake, and the repairs have to remove it."""
import numpy as np
import pytest

from bsgen import beatmap, checks
from bsgen2 import analysis, ranked, settings

NOTE = [("time", "f8"), ("beat", "f8"), ("line", "i1"), ("layer", "i1"), ("color", "i1"), ("cut_dir", "i1")]
SEC = lambda b: np.asarray(b, float) / 2  # 120 BPM


def notes_of(rows):
    out = np.zeros(len(rows), NOTE)
    for i, r in enumerate(rows):
        out[i] = (r[0] / 2, *r)
    return np.sort(out, order=["time", "color"])


def flow(beats=range(8, 160)):
    """A plain, correct map: one hand after the other, down then up."""
    return [(b, 1 + b % 2, 0, b % 2, 1 if (b // 2) % 2 == 0 else 0) for b in beats]


def level(rows=None, bombs=(), walls=(), arcs=(), chains=(), seconds=90.0, **more):
    n = notes_of(rows if rows is not None else flow())
    b = np.array([(x[0], x[0] / 2, x[1], x[2]) for x in bombs], beatmap.BOMB_DTYPE) if bombs else np.zeros(0, beatmap.BOMB_DTYPE)
    w = np.array([(x[0], x[0] / 2, *x[1:]) for x in walls], beatmap.WALL_DTYPE) if walls else np.zeros(0, beatmap.WALL_DTYPE)
    c = np.array(chains, beatmap.CHAIN_DTYPE) if chains else np.zeros(0, beatmap.CHAIN_DTYPE)
    a = np.array(arcs, beatmap.ARC_DTYPE) if arcs else np.zeros(0, beatmap.ARC_DTYPE)
    return dict(dict(notes=n, bombs=b, walls=w, arcs=a, chains=c, sec=SEC, beat=lambda t: 2 * t, njs=16.0, bpm=120.0, name="Expert", version="3.3.0", stars=5.0,
                     seconds=seconds, lights=np.arange(0, seconds, 0.25), parity=analysis.parity(n, b)), **more)


def bad(site, lv):
    return {r["title"] for r in ranked.check(site, lv) if r["state"] != "pass"}


@pytest.mark.parametrize("site", ranked.SITES)
def test_a_clean_map_passes_everything(site):
    assert bad(site, level()) == set()


CASES = [
    ("handclap", dict(rows=flow() + [(161, 1, 1, 0, 3), (161, 2, 1, 1, 2)]), "No handclaps"),
    ("side by side", dict(rows=flow() + [(163, 2, 0, 1, 1), (163, 3, 0, 1, 1)]), "Notes in one swing aren't side by side"),
    ("two angles", dict(rows=flow() + [(163, 3, 0, 1, 1), (163, 3, 1, 1, 3)]), "Notes in one swing cut within 45° of each other"),
    ("in the way", dict(rows=flow() + [(163, 1, 0, 0, 2), (163, 2, 0, 1, 0)]), "No note in the way of the other hand's swing"),
    ("behind", dict(rows=flow() + [(163, 1, 0, 1, 1), (163.1, 1, 0, 0, 1)]), "No note right behind the other hand's"),
    ("early", dict(rows=[(2, 1, 0, 0, 1)] + flow()), "At least 1.5 s before the first object"),
    ("late", dict(seconds=80.5), "At least 2 s after the last object"),
    ("bomb on note", dict(bombs=[(20, 1, 0)]), "No bomb in the way of a swing"),
    ("in wall", dict(walls=[(19, 4, 1, 0, 1, 5)]), "No note or bomb inside a wall"),
    ("squeeze", dict(rows=flow(range(40, 160)), walls=[(20, 4, 1, 0, 1, 5), (21, 4, 2, 0, 1, 5)]), "Walls always leave a middle lane free"),
    ("bombs", dict(bombs=[(20.5, 0, 2), (20.51, 0, 2)]), None),
    ("dark", dict(lights=np.zeros(0)), None),
]


@pytest.mark.parametrize("site", ranked.SITES)
@pytest.mark.parametrize("case", CASES, ids=lambda c: c[0])
def test_each_mistake_is_seen(site, case):
    got = bad(site, level(**case[1]))
    assert got and (case[2] is None or case[2] in got), got


def test_what_only_one_site_forbids():
    chain = (40.0, 0, 1, 0, 1, 40.1, 1, 0, 4, 1.0)
    assert "No chains" in bad("scoresaber", level(chains=[chain])) and not bad("beatleader", level(chains=[chain]))
    early = (9.0, 1, 2, 0, 1, 9.1, 2, 0, 4, 1.0)
    assert any("Chains" in t for t in bad("beatleader", level(chains=[early])))
    odd = [(10, 1, 3, 1, 1, 2)]
    assert any("standard heights" in t for t in bad("scoresaber", level(walls=odd))) and not bad("beatleader", level(walls=odd))
    quick = [(80 + i / 8, 2, 1, 1, i % 2) for i in range(80)]  # one hand at 480 BPM
    assert any("350 BPM" in t for t in bad("scoresaber", level(rows=flow(range(8, 78)) + quick, seconds=60)))
    dodge = [(20 + i * 0.6, 0.3, 1 + i % 2, 0, 1, 5) for i in range(10)]
    assert any("dodges" in t for t in bad("beatleader", level(rows=flow(range(40, 160)), walls=dodge)))


@pytest.mark.parametrize("site", ranked.SITES)
def test_repairs_leave_nothing_measurable_broken(site):
    rng = np.random.default_rng(3)
    rows = flow()
    for name, more, _ in CASES[:5]:
        rows += [(b - 160 + 20 * (1 + CASES.index((name, more, _))) + 0.25, *r) for b, *r in more["rows"][len(flow()):]]
    lv = level(rows=sorted(rows) + [(1, 1, 0, 0, 1)], bombs=[(b, int(rng.integers(4)), int(rng.integers(3))) for b in range(10, 150, 3)],
               walls=[(12 + 5 * i, 3, int(rng.integers(4)), int(rng.integers(3)), int(rng.integers(1, 4)), int(rng.integers(1, 6))) for i in range(25)],
               chains=[(9.0, 1, 2, 0, 1, 9.1, 2, 0, 4, 1.0)], seconds=82.0)
    wrong = bad(site, lv)
    assert len(wrong) > 5
    n, b, w, a, c, done = ranked.repair(site, lv["notes"], lv["bombs"], lv["walls"], lv["arcs"], lv["chains"], SEC, 16.0, 82.0)
    n = ranked._timed(n, SEC)
    after = dict(lv, notes=n, bombs=b, walls=w, arcs=a, chains=c, parity=analysis.parity(n, b))
    fails = [r for r in ranked.check(site, after) if r["state"] == "fail"]
    assert done and not fails, fails
    assert len(n) >= 0.97 * len(lv["notes"])  # notes are moved, not thrown away


@pytest.mark.parametrize("site", ranked.SITES)
def test_repairs_leave_a_correct_map_alone(site):
    lv = level(bombs=[(30, 0, 2)], walls=[(50, 4, 3, 0, 1, 5)])
    n, b, w, a, c, done = ranked.repair(site, lv["notes"], lv["bombs"], lv["walls"], lv["arcs"], lv["chains"], SEC, 16.0, 90.0)
    assert not done and np.array_equal(n, lv["notes"]) and len(b) == 1 and len(w) == 1


def test_spread():
    fails = lambda *a: [r["title"] for r in ranked.spread(*a) if r["state"] == "fail"]
    assert fails("scoresaber", [("Expert+", 6.0, 9.0)], 180) and not fails("scoresaber", [("Expert+", 6.0, 9.0), ("Expert", 4.1, 6.0)], 180)
    assert fails("scoresaber", [("Expert+", 6.0, 9.0), ("Hard", 3.0, 4.0)], 180)  # a 50% step
    assert not fails("scoresaber", [("Expert+", 6.0, 9.0)], 400)
    assert fails("beatleader", [("Expert", 5.0, 9.0), ("Expert+", 5.0, 7.0)], 180)
    for secs in (60, 100, 180, 250, 500):
        for top in (3, 6, 9, 12):
            for more in ([], [4.0], [5.0, 2.0]):
                got = ranked.add_lower([top, *(m for m in more if m < top)], secs)
                assert len(got) <= 5 and top in got and got == sorted(set(got), reverse=True)
                rows = [(str(s), ranked.usual_sps(s), s) for s in got]
                if top <= 9:
                    assert not fails("scoresaber", rows, secs), (secs, top, more, rows)


def test_names_and_settings():
    assert ranked.names("Bassline Yatteru? w (feat. Nanahira) (Cranky Remix)") == ("Bassline Yatteru? w", "(feat. Nanahira) (Cranky Remix)")
    assert ranked.names("Stay (I Missed You)") == ("Stay (I Missed You)", "") and ranked.names("(Remix)")[0] == "(Remix)"
    a = settings.to_args(dict(ranked="scoresaber"), [dict(name="Expert", stars=7)], "x.mp3", None, None, "out")
    assert a.ranked == "scoresaber" and a.chain_amount == "none" and a.ranked_spread
    assert settings.to_args({}, [dict(name="Expert", stars=7)], "x.mp3", None, None, "out").ranked is None
    with pytest.raises(ValueError):
        settings.to_args(dict(ranked="beatleader", lights="none"), [dict(name="Expert", stars=7)], "x.mp3", None, None, "out")

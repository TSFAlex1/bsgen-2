"""Turns a map made by the app into what the website plays: site/demo.json, demo.ogg and demo.m4a. Only use a song you may publish.

    python scripts/site_demo.py MAP.zip
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bsgen import beatmap

r3 = lambda v: round(float(v), 3)
out = dict(maps={}, lights=[[] for _ in range(5)])
with beatmap.open_map(sys.argv[1]) as z:
    info = beatmap.read_info(z)
    y, sr = beatmap.read_audio(z, info)
    for m in info.difficulties:
        d = beatmap.read_difficulty(z, info, m["characteristic"], m["difficulty"])
        raw = json.loads(z.read(beatmap._member(z, m["filename"])).decode("utf-8-sig"))
        sec = d.tempo.to_seconds
        turns = [(e["b"], e["r"]) for e in raw.get("rotationEvents", [])] or [(e["_time"], {2: -30, 3: -15, 4: 15, 5: 30}[e["_value"]]) for e in raw.get("_events", []) if e["_type"] == 14]
        n = d.notes[np.argsort(d.notes["time"], kind="stable")]
        out["maps"].setdefault(m["characteristic"], {})[m["difficulty"]] = dict(
            n=[[r3(x["time"]), int(x["line"]), int(x["layer"]), int(x["color"]), int(x["cut_dir"])] for x in n],
            b=[[r3(x["time"]), int(x["line"]), int(x["layer"])] for x in d.bombs],
            w=[[r3(x["time"]), r3(sec(x["beat"] + x["duration"]) - sec(x["beat"])), int(x["line"]), int(x["layer"]), int(x["width"]), int(x["height"])] for x in d.walls if x["duration"] > 0],
            a=[[r3(sec(x["beat"])), int(x["line"]), int(x["layer"]), int(x["dir"]), r3(sec(x["tail_beat"])), int(x["tail_line"]), int(x["tail_layer"]), int(x["tail_dir"]), int(x["color"])] for x in d.arcs],
            c=[[r3(sec(x["beat"])), int(x["line"]), int(x["layer"]), int(x["dir"]), r3(sec(x["tail_beat"])), int(x["tail_line"]), int(x["tail_layer"]), int(x["slices"]), int(x["color"])] for x in d.chains],
            r=[[r3(sec(b)), int(r)] for b, r in turns])
        if m["characteristic"] == "Standard" and not any(out["lights"]):
            events = [(e["b"], e["et"], e["i"]) for e in raw.get("basicBeatmapEvents", [])] or [(e["_time"], e["_type"], e["_value"]) for e in raw.get("_events", [])]
            for b, t, v in sorted(events):
                if 0 <= t < 5 and v <= 8:
                    out["lights"][t].append([r3(sec(b)), int(v)])
            offset = beatmap.grid_offset(d.notes["beat"])[0]
            out.update(beat=round(60 / info.bpm, 5), first=r3(sec(offset)))
    out["length"] = round(len(y) / sr, 2)
    egg = z.read(beatmap._member(z, info.audio_file))
(ROOT / "site" / "demo.json").write_text(json.dumps(out, separators=(",", ":")))
for name, codec in (("demo.ogg", ["-c:a", "libvorbis", "-q:a", "3"]), ("demo.m4a", ["-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"])):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "-", "-vn", "-map_metadata", "-1", *codec, str(ROOT / "site" / name)], input=egg, check=True)
print({k: {n: len(v["n"]) for n, v in x.items()} for k, x in out["maps"].items()}, [len(x) for x in out["lights"]])

"""Every setting the app offers: what it is called, what it does, and the generator argument behind it.

The page is built from this list, so a new setting only has to be added here.
"""
from bsgen import lightmodel, tokens

from . import follow, modes, practice

DIFFICULTIES = [dict(name="Easy", label="Easy", stars=3.0), dict(name="Normal", label="Normal", stars=4.5),
                dict(name="Hard", label="Hard", stars=6.0), dict(name="Expert", label="Expert", stars=8.0),
                dict(name="ExpertPlus", label="Expert+", stars=10.0)]
SCENES = dict(zip(lightmodel.ENVS, ["The First", "Origins", "Triangle", "Nice", "Big Mirror", "Dragons", "K/DA", "Monstercat", "Crab Rave",
                                    "Panic", "Rocket League", "Green Day", "Green Day Grenade", "Timbaland", "FitBeat", "Linkin Park", "BTS",
                                    "Kaleidoscope", "Interscope", "Skrillex", "Billie Eilish", "Spooky", "Lady Gaga"]))


def num(key, label, lo, hi, step, default, help, auto=False, unit=""):
    return dict(key=key, label=label, type="range", min=lo, max=hi, step=step, default=default, auto=auto, help=help, unit=unit)


def pick(key, label, options, default, help):
    return dict(key=key, label=label, type="select", options=[o if isinstance(o, dict) else dict(value=o, label=str(o).capitalize()) for o in options],
                default=default, help=help)


def flag(key, label, default, help):
    return dict(key=key, label=label, type="switch", default=default, help=help)


def many(key, label, options, help):
    return dict(key=key, label=label, type="many", options=[dict(value=v, label=t) for v, t in options.items()], default=[], help=help)


def text(key, label, help, placeholder=""):
    return dict(key=key, label=label, type="text", default="", help=help, placeholder=placeholder)


AMOUNTS = [dict(value="auto", label="Auto"), *[dict(value=a, label={"none": "Off"}.get(a, a.capitalize())) for a in tokens.AMOUNTS]]

GROUPS = [
    dict(id="ranked", title="Ranked rules", note="Follow a site's ranking criteria", items=[
        pick("ranked", "Make it by the rules of", [dict(value="off", label="Off"), dict(value="beatleader", label="BeatLeader"), dict(value="scoresaber", label="ScoreSaber")], "off",
             "Repairs notes, bombs, walls, arcs, start, end, names and lights to follow the site's criteria. The map page then lists every rule it checked. People still decide what gets ranked."),
        flag("ranked_spread", "Add the easier difficulties ScoreSaber asks for", True, "Songs under 6 minutes need lower difficulties in even steps. Only used with ScoreSaber."),
    ]),
    dict(id="style", title="Style", note="What kind of map this is", items=[
        num("style_acc", "Acc", 0, 100, 5, 0, "Slower, precise patterns that reward clean, centred cuts.", unit="%"),
        num("style_tech", "Tech", 0, 100, 5, 0, "Angles, crossovers and awkward shapes. Songs that can be counted two ways use the slower count.", unit="%"),
        num("style_midspeed", "Midspeed", 0, 100, 5, 0, "Flowing dance-like maps at medium pace.", unit="%"),
        num("style_speed", "Speed", 0, 100, 5, 0, "Streams and fast swings. Songs that can be counted two ways use the faster count.", unit="%"),
        dict(key="mapper", label="Map like", type="mapper", default="", help="Anyone on BeatSaver, or a mix of up to four. Their best liked maps are read first, which takes a few seconds: where they put notes, how dense and technical they map, how many walls and bombs they use. It borrows habits, it doesn't copy maps."),
        num("mapper_strength", "How much like them", 0, 200, 10, 100, "Above 100% the habits get stronger and the patterns more often odd. Only for mappers picked from the list.", unit="%"),
        num("taste", "Your own taste", 0, 200, 10, 100, "When you change notes in the editor, rewrite a part or undo that, the app remembers which patterns you didn't want and uses them less. "
                 "0% makes maps as if you had never changed one. What it learned is on the Models page.", unit="%"),
    ]),
    dict(id="practice", title="Practice", note="A map that trains one thing", items=[
        pick("practice", "Practise", [dict(value="off", label="Off"), *[dict(value=k, label=v["name"]) for k, v in practice.SKILLS.items()]], "off",
             "The song becomes 3 to 7 steps with a short rest between them, each with more of it than the one before. The stars you set are for the last step, so the whole map rates lower. "
             + " ".join(f"{v['name']}: {v['note'][0].lower()}{v['note'][1:]}" for v in practice.SKILLS.values())),
    ]),
    dict(id="modes", title="Game modes", note="One Saber, No Arrows, 90° and 360°", items=[
        many("modes", "Also make", modes.MODES, "Each difficulty in more ways to play, in the same zip. They are made from the finished Standard map in a second, and can be added or taken away later on the map's page. "
             "The site's ranking rules are only applied to Standard."),
    ]),
    dict(id="objects", title="Objects", note="What goes in besides notes", items=[
        pick("bomb_amount", "Bombs", AMOUNTS, "auto", "How many bombs for the star level, next to human maps."),
        pick("wall_amount", "Walls", AMOUNTS, "auto", "How many walls for the star level."),
        pick("arc_amount", "Arcs", AMOUNTS, "auto", "Curved trails that join two notes."),
        pick("chain_amount", "Chains", AMOUNTS, "auto", "Notes with links to slice through. Needs the v3 map format, which is used by itself when there are any."),
        num("walls", "Walls a minute", 0, 120, 1, None, "Steers toward this many walls instead of the usual rate for the stars.", auto=True),
        num("arc_boost", "Arc push", -3, 6, 0.25, 0, "Makes arcs more likely wherever one is allowed."),
    ]),
    dict(id="quality", title="Quality", note="Time spent against polish", items=[
        num("candidates", "Drafts per phrase", 1, 16, 1, None, "Ways to map each 32 beats that get written before one is kept. Auto writes 4 on a graphics card and 2 without one. More take longer and use more video memory.", auto=True),
        num("playtest", "Playtester", 0, 3, 0.1, 1.0, "Keeps the draft that plays best: fewest resets, twisted wrists, tangled hands and moves people don't map. 0 turns it off."),
        num("critic", "Critic strength", 0, 3, 0.1, 0.0, "An experiment: a second model picks between drafts. In tests it made whole maps no better, so it is off. 1 is what was tested."),
        num("star_tries", "Maps per difficulty", 1, 5, 1, None, "Whole maps made for each difficulty. The one closest to the stars you asked for is kept.", auto=True),
        num("star_climb", "Star overshoot", 0, 5, 0.25, 2.5, "How far above the asked stars a retry may aim to land on them."),
        num("rhythm_tries", "Rhythm drafts", 1, 64, 1, 16, "Rhythms written for each difficulty before one is picked."),
    ]),
    dict(id="rhythm", title="Rhythm", note="When the notes come, and what they follow", items=[
        pick("follow", "Notes follow", [dict(value="all", label="The whole song"), *[dict(value=k, label=v) for k, v in follow.SOUNDS.items()]], "all",
             "Splits the song into its sounds first and writes the rhythm on the one you choose. It needs a 335 MB model, downloaded once, and some time for each new song: seconds on a graphics card, a few minutes without one."),
        dict(key="follow_parts", label="In parts of the song", type="parts", default="", options=[dict(value=k, label=v) for k, v in [("all", "The whole song"), *follow.SOUNDS.items()]],
             help="Another sound from one time to another, such as the drums in the drop. Only for one song at a time."),
        num("nps", "Notes per second", 0.5, 15, 0.1, None, "Steers the density of the whole map. Auto takes it from the stars.", auto=True),
        flag("song_aim", "Fit density to the song", False, "Sets hits per second, tech and speed from how people map songs like this one."),
        num("rhythm_temp", "Rhythm variety", 0.4, 1.4, 0.05, None, "Low repeats the safest rhythm, high takes more chances.", auto=True),
        num("rhythm_top_p", "Rhythm cut-off", 0.5, 1, 0.01, None, "Rules out the least likely rhythms below this share.", auto=True),
        num("rhythm_cfg", "Push toward the stars", 0.5, 3, 0.1, None, "Above 1 exaggerates what sets this star level apart.", auto=True),
        flag("no_rhythm", "Skip the rhythm model", False, "Lets the map model time notes by itself. Usually worse."),
        num("off_grid", "Avoid odd timings", 0, 8, 0.5, 0, "Holds back triplets and other off-grid notes where the music has no hit."),
    ]),
    dict(id="patterns", title="Patterns", note="How the notes are laid out", items=[
        flag("bomb_resets", "Only reset where bombs show it", True, "A hand never has to reset by surprise. Bombs where the saber rests mean a reset, and nothing else does, except a pause of 2 seconds or more."),
        num("cfg", "Push toward the settings", 1, 3, 0.1, 1.5, "How strongly the map model follows stars, style and mapper over its own habits."),
        num("temp", "Pattern variety", 0.4, 1.4, 0.05, None, "Low is safe and repetitive, high is surprising and riskier.", auto=True),
        num("top_p", "Pattern cut-off", 0.5, 1, 0.01, None, "Rules out the least likely placements below this share.", auto=True),
        num("min_p", "Minimum likelihood", 0, 0.3, 0.01, 0, "Keeps only placements at least this likely next to the best one. 0 uses the cut-off instead."),
        num("xtc", "Skip the obvious", 0, 1, 0.05, 0.3, "How often the most predictable choice is passed over."),
        flag("mend", "Fix weak spots at the end", True, "Writes a few beats again wherever a hand resets by surprise, hands meet or a note is hidden, and keeps what plays better."),
        num("copy", "Reuse repeated parts", 0, 10, 0.5, 4, "Maps a returning chorus like the first one, as people do."),
        num("mirrored", "Mirror returning parts", 0, 100, 5, 50, "How many of them come back with left and right swapped instead of the same. People do that about half the time.", unit="%"),
        num("repeat", "Keep the groove", 0, 10, 0.5, 4, "Keeps a returning part in the same feel, straight or triplet."),
        num("dry", "Avoid recycling", 0, 4, 0.1, 1, "Holds back note runs already used in parts that sound different."),
        num("max_loop", "Longest loop", 0, 64, 4, 16, "Beats a pattern may repeat back to back. 0 lifts the limit.", unit=" beats"),
        num("turn", "Smooth flow", 0, 8, 0.5, 2.5, "Holds back swings that turn far from the natural way back."),
        num("hold", "Break up long streams", 0, 8, 0.5, 0, "Holds back one steady gap between hits going on too long."),
        flag("music_fit", "Pick drafts by the music", False, "Also prefers drafts whose biggest patterns land on the strongest hits."),
    ]),
    dict(id="ratings", title="Rating targets", note="For ranked-style control", items=[
        num("pass_rating", "Pass rating", 0, 16, 0.25, None, "How hard the map is to get through.", auto=True),
        num("acc_rating", "Acc rating", 0, 16, 0.25, None, "How hard it is to score well on.", auto=True),
        num("tech_rating", "Tech rating", 0, 16, 0.25, None, "How much it leans on technical patterns.", auto=True),
    ]),
    dict(id="timing", title="Timing", note="Tempo and beat grid", items=[
        dict(key="bpm", label="BPM", type="number", default=None, help="Leave empty to detect it from the song.", placeholder="Detect"),
        dict(key="offset_ms", label="First beat (ms)", type="number", default=None, help="Song time of the first beat. Only used together with a BPM.", placeholder="Detect"),
        flag("no_follow", "Fixed tempo", False, "One steady tempo per section, for music made on a computer. Off follows live playing that drifts."),
    ]),
    dict(id="lights", title="Lights and scene", note="The show around the map", items=[
        pick("lights", "Light show", [dict(value="model", label="Lighting model"), dict(value="old", label="Earlier model"), dict(value="rules", label="Simple rules"),
                                      dict(value="none", label="None")], "model", "The lighting model hears the whole song and writes one show for all difficulties."),
        pick("environment", "Scene", [dict(value="auto", label="Auto"), *[dict(value=k, label=v) for k, v in SCENES.items()]], "auto", "The in-game stage. Paid scenes only show if you own them."),
    ]),
    dict(id="output", title="Output", note="Files and repeatability", items=[
        text("title", "Song title", "Leave empty to use the one shown with the song.", "As shown with the song"),
        text("artist", "Artist", "Leave empty to use the one shown with the song.", "As shown with the song"),
        pick("format", "Map format", [dict(value="v3", label="v3 (current game)"), dict(value="v2", label="v2 (every viewer and old game versions)")], "v3", "v3 keeps exact wall shapes. v2 opens everywhere."),
        pick("replay", "Make", [dict(value=False, label="Only the map"), dict(value=True, label="Map and replays")], False,
             "A replay is the bot playing the map, as a .bsor file. With only the map, you can make one later wherever the map is shown."),
        flag("lookup", "Find name and cover online", True, "Sends the title and artist, as read from the file, to Deezer, Apple and MusicBrainz to find out which song it is. Off keeps everything on this computer."),
        dict(key="seed", label="Seed", type="number", default=None, help="The same seed and settings make the same map. Empty picks a new one every time.", placeholder="Random"),
        pick("device", "Run on", [dict(value="auto", label="Auto"), dict(value="cuda", label="Graphics card"), dict(value="cpu", label="Processor")], "auto", "Auto uses the graphics card when there is one."),
        num("parallel", "Maps at the same time", 1, 5, 1, None, "How many are written side by side. Lower it if video memory runs out.", auto=True),
    ]),
]

PRESETS = [
    dict(id="balanced", label="Balanced", note="A bit of everything", set={}),
    dict(id="scoresaber", label="ScoreSaber", note="By its ranking criteria", set=dict(ranked="scoresaber", temp=0.85, xtc=0.15, turn=4)),
    dict(id="beatleader", label="BeatLeader", note="By its ranking criteria", set=dict(ranked="beatleader", temp=0.9, xtc=0.2, turn=3)),
    dict(id="tech", label="Tech", note="Angles and crossovers", set=dict(style_tech=100, arc_amount="normal", chain_amount="rare")),
    dict(id="speed", label="Speed", note="Streams and fast swings", set=dict(style_speed=100, wall_amount="rare", arc_amount="rare")),
    dict(id="acc", label="Accuracy", note="Slow, centred, precise", set=dict(style_acc=100, bomb_amount="rare")),
    dict(id="dance", label="Dance", note="Flow, walls and movement", set=dict(style_midspeed=100, wall_amount="lots", arc_amount="lots")),
    dict(id="wild", label="Wild", note="Surprising and risky", set=dict(temp=1.15, xtc=0.6, cfg=1.2, dry=2, chain_amount="lots", copy=1)),
    dict(id="quick", label="Quick draft", note="First look in the least time", set=dict(candidates=1, star_tries=1, rhythm_tries=4, lights="rules", mend=False)),
]


def fields():
    return {i["key"]: i for g in GROUPS for i in g["items"]}


def check(given):
    """Drops what is unknown and forces the rest into range, since requests can hold anything."""
    out = {}
    for k, f in fields().items():
        v = given.get(k, f["default"])
        if v is None or v == "" or (f.get("auto") and v == "auto"):
            out[k] = f["default"] if f["type"] in ("range", "switch", "select", "many") and not f.get("auto") else None
            continue
        if f["type"] in ("range", "number"):
            v = float(v)
            if v != v or abs(v) == float("inf"):
                raise ValueError(f"{f['label']} should be a number")
            if f["type"] == "range":
                v = min(max(v, f["min"]), f["max"])
            v = int(v) if f.get("step") and float(f["step"]).is_integer() and float(v).is_integer() else v
        elif f["type"] == "switch":
            v = bool(v)
        elif f["type"] == "many":
            known = [o["value"] for o in f["options"]]
            if not isinstance(v, list) or any(x not in known for x in v):
                raise ValueError(f"{f['label']} can't be {v!r}")
            v = [k for k in known if k in v]
        elif f["type"] == "select":
            if v not in [o["value"] for o in f["options"]]:
                raise ValueError(f"{f['label']} can't be {v!r}")
        else:
            v = str(v)[:400 if f["type"] == "mapper" else 2000 if f["type"] == "parts" else 200]
        out[k] = v
    return out


def to_args(given, levels, audio=None, youtube=None, cover=None, out=None):
    """The generator's arguments for one request from the page."""
    from bsgen import generate
    s = check(given)
    if not levels:
        raise ValueError("Turn on at least one difficulty.")
    names = [d["name"] for d in DIFFICULTIES]
    levels = [lv for lv in levels if lv.get("name") in names][:5]
    a = generate.parser().parse_args([])
    a.stars = [min(max(float(lv["stars"]), 0.5), 16.0) if lv.get("stars") is not None else None for lv in levels]  # None: from the song
    a.difficulty = [lv["name"] for lv in levels]
    a.njs = [float(lv["njs"]) if lv.get("njs") else None for lv in levels]
    a.jump_offset = [float(lv["offset"]) if lv.get("offset") not in (None, "") else None for lv in levels]
    styles = {k: s[f"style_{k}"] / 100 for k in tokens.STYLES if s[f"style_{k}"]}
    a.style = ",".join(f"{k}={v}" for k, v in styles.items()) or None
    a.mapper = s["mapper"] or None
    for k in ("bomb", "wall", "arc", "chain"):
        v = s[f"{k}_amount"]
        setattr(a, f"{k}_amount", None if v == "auto" else v)
        if v == "none" and k != "chain":
            setattr(a, f"no_{k}s", True)
    same = ("walls", "arc_boost", "candidates", "playtest", "critic", "star_tries", "star_climb", "rhythm_tries", "nps", "song_aim", "rhythm_temp", "rhythm_top_p",
            "rhythm_cfg", "no_rhythm", "off_grid", "cfg", "temp", "top_p", "min_p", "xtc", "copy", "mend", "repeat", "dry", "max_loop", "music_fit",
            "pass_rating", "acc_rating", "tech_rating", "bpm", "offset_ms", "no_follow", "environment", "title", "artist", "format", "replay", "parallel",
            "turn", "hold", "ranked_spread", "modes")
    for k in same:
        setattr(a, k, s[k])
    for k in ("candidates", "star_tries", "rhythm_tries", "parallel"):
        if getattr(a, k) is not None:
            setattr(a, k, int(getattr(a, k)))
    if s["bpm"] is not None and not 30 <= s["bpm"] <= 500:
        raise ValueError("BPM should be between 30 and 500.")
    a.ranked = None if s["ranked"] == "off" else s["ranked"]
    if a.ranked:
        if s["lights"] == "none":
            raise ValueError("Ranked maps need lights. Pick a light show, or turn the ranked rules off.")
        if a.ranked == "scoresaber":
            a.chain_amount = "none"  # that site doesn't allow them
    a.mapper_strength = s["mapper_strength"] / 100
    a.taste = s["taste"] / 100
    a.practice = None if s["practice"] == "off" else s["practice"]
    a.follow = "; ".join(x for x in (s["follow"] if s["follow"] != "all" else "", s["follow_parts"]) if x) or None
    if a.follow:
        follow.read(a.follow)  # says what is wrong with it
        if a.no_rhythm:
            raise ValueError("The notes can only follow one sound with the rhythm model. Turn “Skip the rhythm model” off.")
    a.mirrored = s["mirrored"] / 100
    a.surprise_resets = not s["bomb_resets"]
    a.no_lights = s["lights"] == "none"
    a.lights = s["lights"] if s["lights"] != "none" else "model"
    a.no_lookup = not s["lookup"]
    a.seed = int(s["seed"]) % (2 ** 31) if s["seed"] is not None else None
    if s["device"] and s["device"] != "auto":
        a.device = s["device"]
    a.audio, a.youtube, a.cover = audio, youtube, cover
    if out:
        a.out = str(out)
    return a

# BSGen 2

Makes Beat Saber maps from any song, on your own computer. It is an independent fork of
[cata02222/bsgen](https://github.com/cata02222/bsgen) 1.5.3 with a full app around it, ranked-rules repairs and checks,
training you can run yourself and an optional critic that picks between drafts. The maps themselves are about as good as 1.5.3's; the
measurements are [below](#are-the-maps-better-than-bsgen-153).

## Start it

Needs [Python 3.10 or newer](https://www.python.org/downloads/) and about 10 GB of disk. An NVIDIA card is used by itself when there is one.

Windows: double-click `start.bat`. Linux:

```bash
./start.sh
```

The first start installs everything into a `.venv` folder here and downloads the released bsgen 1.5 weights, then opens
<http://127.0.0.1:7860>. It only listens on your own computer.

## What the app does

- **Studio**: drop a song or paste a YouTube link, pick up to five difficulties by stars, start from a preset and change any of
  50 or so settings: style, objects, quality, rhythm, patterns, rating targets, timing, lights and output.
- **YouTube login**: YouTube refuses some downloads with "confirm you're not a bot". The app then looks for a
  browser on this computer that's signed in to YouTube and uses that login; "YouTube login" under the link box shows what it found and turns it off.
  Windows blocks this for Chrome and Edge, so use Firefox there, or a `cookies.txt` exported on youtube.com. The login is only used when YouTube asks, and a cookies file stays in `workspace/` with everything but its YouTube lines removed. YouTube can suspend accounts
  used for downloads, so a spare one is safer. On the command line: `--cookies-from-browser firefox` or `--cookies FILE`.
- **Map report**: stars, density, reaction time, swing speeds and where every measurement falls next to human maps of the same star level.
  It lists problems a playtester would point at and the ranking criteria a program can check. Any map zip can be opened, not only ones made here.
- **Watching a map**: maps open in [BeatLeader's replayer](https://replayer.beatleader.com/). A model of how people play makes the replay it needs.
  The app opens the replayer through its own port (7861), so the browser doesn't have to let a website read files from your computer. If it
  still won't load, drop the replay file on the site first and the zip after it says the map was not found.
- **Library, Models, Train, System**: finished maps, which model does what, training with live curves, and what your computer can do.

## Ranked rules

Set "Make it by the rules of" to BeatLeader or ScoreSaber, or use one of the two presets. While making the map this:

- keeps 1.5 s free at the start and 2 s at the end, adding silence to the song if needed
- moves or turns notes that clash with the other hand, sit parallel in one swing or ask for two angles at once
- removes bombs in a swing's way, bad walls, bad arcs, and chains (all of them for ScoreSaber, badly placed ones for BeatLeader)
- keeps the names plain, moves remix and cover tags to the sub name, and makes sure there are enough lights
- for ScoreSaber, adds the easier difficulties the song's length calls for

The report then shows each rule as broken, worth a look or fine, with its place in the criteria. **Passing is not a promise that a map gets
ranked.** Musical fit, emphasis, variety and metadata are judged by people. I found no rule on either site about maps made by a model,
so ask the staff first and say how it was made. The mapper name stays "bsgen 2 (AI-generated)".

ScoreSaber's rules come from its [wiki source](https://github.com/ScoreSaber/wiki), read in December 2026.
[BeatLeader's current page](https://beatleader.wiki/en/ranking/rules/criteria) could only be read through search excerpts, with gaps filled from its
[older 2022 wiki](https://github.com/BeatLeader/Ranking-Criteria/wiki). Rules marked "(2022)" are from there, so check those against the site.

## Are the maps better than bsgen 1.5.3?

**No, not measurably.** By default the notes come from the same released models as 1.5.3. What this project adds is around them: ranked
rules with repairs, more settings, the map report, filters for training and training on your own card. Two ways of improving the notes were tried:

- **A critic that picks between drafts.** Phrase by phrase its picks were slightly closer to the human's (0.99 to 0.95 standard deviations, 88
  unseen maps). On whole maps that gain was gone. The first version even made them worse, by favouring fast one-handed bursts. After a fix, a
  minute each of 48 maps kept out of the training here gave:

  | | One draft, as in 1.5.3 | Critic's pick of four | Change [95% interval] |
  |---|---|---|---|
  | Numbers inside the human range (higher is better) | 84.0% | 84.0% | 0.0 [-2.7, 2.6] |
  | Distance from the human's own map (lower is better) | 0.76 | 0.81 | +0.05 [0.00, 0.09] |
  | Star miss, one try (lower is better) | 0.94 | 0.94 | 0.00 [-0.11, 0.11] |

  So it is off. "Critic strength" turns it on. 32 of these maps are from after 1.5.3's release; the other 16 were only held back from
  training here, so 1.5.3 may have seen them.
- **A retrained rhythm model.** It guesses a mapper's next beat much better, but the rhythms it writes by itself on 60 unseen maps were
  no closer to the human's, and density and note spacing were slightly further off. It isn't included.

The map model has not been retrained here, because that needs a graphics card. No players have compared the maps side by side.

## An 8 GB card such as an RTX 4060 laptop

The defaults are meant for it: half precision and as many maps side by side as free memory allows. If memory
still runs out, lower "Maps at the same time". Training splits a batch that doesn't fit by itself.

## Train it further

The Train page does all of this with buttons. As commands, in order:

```bash
python launch.py train data --maps 1500
```

```bash
python launch.py train rhythm --minutes 60 --batch 8
```

```bash
python launch.py train map --minutes 240 --batch 8
```

```bash
python launch.py train check
```

```bash
python launch.py train fakes --songs 400
```

```bash
python launch.py train critic --epochs 30
```

To choose what kind of maps it learns from, use the filters on the Train page or `--filters`, for example tech maps ranked on BeatLeader with a
difficulty between 7 and 12 stars. Maps you already have stay in the set, so remove them on the Train page first if you want one kind only.

```bash
python launch.py train data --maps 300 --filters "{\"styles\": [\"tech\"], \"ranked\": \"beatleader\", \"stars\": [7, 12]}"
```

The first one downloads well-rated human maps from BeatSaver, reads them and deletes the zips. The map model is the one that needs a
graphics card, and a night suits it. Every trainer keeps the best step by a set of songs held back from training.

Guessing a mapper's next note better doesn't always mean writing better songs, so the rhythm and map models are also checked: the new
and the original version write the same unseen songs, and the new one is used only if it ends up closer to what the human did. This runs
at the end of training; `check` is for training you stopped early. The Models page shows the result and lets you choose any version yourself.

## How it works

1. Timing finds the tempo and beat grid, following songs that drift.
2. The rhythm model decides when notes come.
3. A pattern plan and the map model place notes, bombs, walls and arcs, 32 beats at a time.
4. If the critic is on, several drafts are written and it picks one.
5. A star model rates the result, and it is made again if it is far from the stars asked for.
6. The lighting model writes the show.

## For developers

```bash
python -m pytest
```

`native/` holds the placement rules in Rust. `python scripts/build_native.py` rebuilds them; without the built library the app uses the slower Python version.

## Licence and credit

AGPL-3.0-or-later, like the original. The engine and the released 1.5 models are the work of [cata02222](https://github.com/cata02222/bsgen).
Not affiliated with Beat Games, BeatLeader, ScoreSaber or BeatSaver. Only publish maps of songs you may share.

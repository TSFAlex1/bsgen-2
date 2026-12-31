# BSGen 2

Makes Beat Saber maps from any song, on your own computer. It is an independent fork of
[cata02222/bsgen](https://github.com/cata02222/bsgen) 1.5.3 with a full app around it, ranked-rules repairs and checks,
a preview of every map, a playtester that avoids needless resets and awkward patterns, and training you can run yourself. The
measurements are [below](#are-the-maps-better-than-bsgen-153).

All of it is written in [Blood](https://github.com/anomalyco/blood): the app, the models and their training. The first version was in Python and Rust, and the
tests hold this one to what that one gave. [What is different](#what-is-different-from-the-python-version) is listed below.

## Start it

Needs [Blood](https://github.com/anomalyco/blood) 0.0.28 and `git` to build it, and `ffmpeg` and `curl` to run it. `yt-dlp` is only for YouTube links.
With an NVIDIA graphics card (GTX 900 series or newer) the models run on it, through [PyTorch](https://pytorch.org)'s libraries, which the start script gets by itself.
Without one everything runs on the processor, which takes many times longer.

Linux and macOS:

```bash
./start.sh
```

Windows 10 and 11: double-click `start.bat`. On the first start it sets up what is missing. Blood comes from its own installer, for your user only. For the rest it
asks first and uses `winget`:

| What | Why | Download |
| --- | --- | --- |
| [Git](https://git-scm.com/download/win) | Blood gets its libraries with it | about 70 MB |
| [LLVM](https://github.com/llvm/llvm-project/releases/latest) | Blood builds with its compiler and linker | about 400 MB |
| [Visual Studio Build Tools](https://aka.ms/vs/17/release/vs_BuildTools.exe) with "Desktop development with C++" | Windows' own libraries | several GB |
| [ffmpeg](https://ffmpeg.org/download.html) | reads the songs | about 200 MB |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [Deno](https://deno.com) | only for YouTube links | about 60 MB |
| [PyTorch](https://pytorch.org) with CUDA | only with an NVIDIA card: runs the models on it. Needs driver 528 or newer | 2.6 GB, and 4.5 GB on the disk |

PyTorch is downloaded without asking, checked and unpacked into the folder `torch` next to the app; Python isn't needed. An interrupted download goes on where it stopped.
If the Python version of the app is still in the same folder, its PyTorch is used instead. When a card can't be used, the window says why, and it is tried again after a new
driver or when you delete `torch`. To check it by hand: `build\bsgen.exe device`. To do without: set `BSGEN_TORCH` to `none`. On Linux, `start.sh` installs PyTorch into `.venv`, for which it needs `python3` with `venv`.

Blood calls its Windows version experimental. The app's was tested under Wine, with PyTorch's own Windows files but without a graphics card, which there was none of.

The first start builds the app into `build/` and, for the first map, downloads the released bsgen 1.5 weights. It opens
<http://127.0.0.1:7860> and only listens on your own computer. `start.sh` and `start.bat` build again whenever the code changed.

Without the app (`start.bat` takes the same words):

```bash
./start.sh make song.mp3 --levels Hard=4,Expert=auto --out maps
```

## What the app does

- **Studio**: drop a song or paste a YouTube link, pick up to five difficulties by stars, start from a preset and change any of
  50 or so settings: style, objects, quality, rhythm, patterns, rating targets, timing, lights and output.
- **YouTube login**: YouTube refuses some downloads with "confirm you're not a bot". The app then looks for a
  browser on this computer that's signed in to YouTube and uses that login; "YouTube login" under the link box shows what it found and turns it off.
  Windows blocks this for Chrome and Edge, so use Firefox there, or a `cookies.txt` exported on youtube.com. The login is only used when YouTube asks, and a cookies file stays in `workspace/` with everything but its YouTube lines removed. YouTube can suspend accounts
  used for downloads, so a spare one is safer. With `./start.sh make`: `--cookies-from-browser firefox` or `--cookies FILE`.
- **Automatic stars**: set any difficulty, or all of them, to Auto and it gets the stars people would map that song at.
  With `./start.sh make`: `--levels Hard=auto,Expert=8`.
- **Map report**: stars, density, reaction time, swing speeds and where every measurement falls next to human maps of the same star level.
  It lists problems a playtester would point at and the ranking criteria a program can check. Any map zip can be opened, not only ones made here.
- **Preview**: a finished map plays right in the Studio and at the top of its report, in [BeatLeader's replayer](https://replayer.beatleader.com/).
  The app has its own copy, built from [its source](https://github.com/BeatLeader/BeatLeader-Replayer), so maps open straight from your computer and nothing is
  looked up on BeatSaver. "Perfect" cuts every note at its best; "AI bot" is a model of how people play, and "Download replay" under it saves what it did as a `.bsor` file. Nothing starts before you press Play. Clicking a problem in the report jumps
  there. The game's stages come from BeatLeader the first time one is needed and are then kept. It needs a browser with WebGPU, such as a current Chrome or Edge.
- **Only the map, or replays too**: above "Make the map" you choose. With "Only the map" it's done sooner, and the bot can play it any time later: press "Make a replay"
  or "AI bot" under the map.
- **Replays**: a page only for the bot. Type a BeatSaver key (`25f`, `!bsr 25f` or the map's address) or upload map zips, pick a difficulty, then watch or download the `.bsor`.
  Maps added here stay out of the library. Replays aren't uploaded anywhere.
- **Replay statistics and pp**: under each replay on that page ("Statistics and pp" under a preview takes you there). Score, accuracy, combo and mistakes, what each
  hand earned before, after and at the centre of its cuts, timing, accuracy through the song, cuts by place and direction, and how the body moved. Click a mistake to
  jump to it.
- **If a person had set this score**: the pp it would earn on BeatLeader and ScoreSaber, as it is, as a full combo and at any other accuracy. Only for difficulties
  that are ranked there: the ratings come from both sites, asked for by the map's hash and at most six hours old, and nothing is estimated. Maps made here aren't
  ranked, so they show no pp and aren't looked up. The bot's replays aren't scores to submit.
- **Models**: choose which version writes your maps. Save a trained model so later training can't replace it, rename it, export it as a
  `.bsmodel` file and import it on another computer. Importing can't run code. PyTorch's `.pt` files can't be opened.
  "All models as one file" puts every model you use in a single `.bsmodel` file, and one button uses them all after importing. Models that come with the app are only noted in it.
- **Library, Train, System**: finished maps, training with live curves, and what your computer can do.

## Settings and About

The More page has two tabs. **Settings** is for the whole app: colors, size, sounds and notifications when a map is done, shortcuts, your name on maps, Beat Saber's folder (finished maps can be
unpacked there by themselves, and each map's page has an "Add to Beat Saber" button), processor threads, disk space, and saving all settings to a file. **About** has the version and
updates, how a map is made, the pattern rules, everything the app sends over the internet, a glossary and the credits.

**Updates**: "Check for updates" on the About tab shows what's new. "Update" gets it, and "Restart" runs `start.sh` or `start.bat` again, which builds the new version first and goes on in the same window.
The page opens again by itself. Your maps, models and settings stay. It needs
a copy made with `git clone`, waits until nothing is being made or trained, and stops without touching anything if you changed the same files yourself.

## What patterns mean

Bombs where a saber rests, on the bottom row after a down swing, tell that hand to reset. In 361 human difficulties the hand did so 94 times in 100 when they covered both of
its lanes, and less than once in 100 when bombs were only elsewhere. A reset without them comes as a surprise, which ScoreSaber (G.1.A) and BeatLeader (R5.C) object to. So:

- **While a map is written**, a hand can only reset once bombs have shown it, or after a pause of two seconds or more. Once they have, it does reset.
- **At the end** every difficulty is read again. A surprise reset that is left gets bombs, or loses one note, and bombs that ask for a reset nobody makes are removed.
- **In training** the map model is marked down for believing in moves that are against the rules: surprise resets, ignored bombs, handclaps, notes in the other
  hand's way, cuts in one swing that don't fit together and notes hidden at eye height. Where a mapper breaks one of these rules, that note isn't learned from.
- **On the map page** surprise resets and misleading bombs are listed under "Worth a look".

"Only reset where bombs show it" under Patterns turns the first two off. The rules are in one place, `src/meaning.blood`.

## Tempo

The tempo is found to three decimals. Every beat in the song gives its own time, and a line through all of them settles the last digits. A round tempo (whole, then .5, .1, .01) is used
when the grid then stays within 10, 6, 4 and 3 ms to the end of the song. On 130 songs with one
steady tempo that weren't used to set this up, 89% now come out exactly as the mapper had them, to three decimals, up from 33%. Two things it doesn't settle: whether a song is counted at
one speed or at twice that, where it agreed with the mapper on about 9 songs in 10, as before, and songs that aren't steady, whose grid follows the music instead.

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

These numbers were measured with the Python version, before the rewrite. They haven't been measured again.

**A little, by the measurements so far.** The notes still come from the released 1.5 models. New is a playtester made of plain
rules: the model writes four versions of every 32 beats (two unless "Drafts per phrase" says otherwise) and the one that plays best is kept. A half-minute from each of 40 songs held
back from training here, with four drafts:

| Per 100 swings | bsgen 1.5 | With the playtester | Change [95% interval] | Human maps |
|---|---|---|---|---|
| Resets | 0.19 | 0.05 | -0.14 [-0.29, -0.01] | 0.14 |
| Moves people almost never map | 0.41 | 0.23 | -0.18 [-0.37, 0.00] | 0.64 |
| Notes hidden behind others | 0.24 | 0.10 | -0.14 [-0.31, 0.00] | 0.04 |
| Odd pairs for the two hands | 0.29 | 0.30 | +0.01 [-0.17, 0.20] | 0.17 |
| All flaws, weighted | 1.7 | 0.8 | -0.9 [-1.7, -0.2] | 6.1 |

Maps with at least one reset went from 22% to 10%. Human maps have more of most of these on purpose, so fewer isn't the same as more human: by the shapes and
places of their notes the maps were as close to the human's as before (0.82 to 0.79 standard deviations, no clear change). The playtester picks by these same rules, so they show
that it works, not how a map feels.

On finished maps the effect is smaller. In a minute each of 16 unseen songs, the maps came closer to the human's own (0.87 to 0.79 standard deviations, change
-0.08 [-0.15, -0.01]), but resets were not clearly fewer (0.42 to 0.37 per 100 swings; human maps 0.59). That test was stopped early, so take it as a first
look. No players have compared the maps side by side.

Two other ways of improving the notes were tried and are not on:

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

The map model has not been retrained here. The Train page can do it, on a graphics card.

## Train it further

On the Train page, pick how far to go and press **Train everything**. It gets the maps and runs every trainer and check one after the other,
even with the page closed, as long as the app stays open. The page shows about how long each step takes and how long is left. The first numbers are guesses; after a run they come from your
computer's own speed. The Studio does the same for maps.

Training runs on the graphics card. Without one, a model learns far less in the same number of minutes. Every step goes by time or by rounds, so give the map and rhythm models
as much time as you can.

### While it trains

You can change your mind at any time, without starting over:

- **After this step**: go on, train this model once more, or stop.
- **This step**: pause and resume, add 15 minutes or an hour, finish early (what it learned so far is still tested), or skip it. Later steps can be left out and put back.
- **Rules**: how many extra goes a model gets, whether the rest of its training is left out once it wins, when to end a step that no longer gets better on
  unseen maps, the most time for all of it, and what happens when a step fails. Set them before you start or change them on the way.

A pause holds as long as the app stays open. It frees the processor and the graphics card, but not their memory. If you close the app, the step ends; the rhythm and map models can go
on from their last save with "Carry on" in the list of steps.

### Getting past bsgen 1.5.3

"Train everything" is set up to end with something better than the original, or to say that it didn't:

- **Mixtures.** Training makes a model better at some things and lets it forget others. So weights that are 20%, 40% and 70% of the way from the original to
  the trained one are tried as well, and whichever writes closest to people is kept. This is judged on songs newer than bsgen 1.5.3, because older ones mislead: a rhythm
  model trained for an hour here looked 20% closer to people than the original on songs like the ones it had learned from, and was 24% further off on 48 newer ones. The
  mixture at 35% was level with the original there (2% closer, [-6, 11]).
- **Listening instead of copying.** That rhythm model had always been handed the mapper's last beats while it learned, so it learned to copy them. A model trained overnight
  that way still named 46% of the beats right when it got the wrong song, where the original got 33%, and fewer than the original (46% against 54%) when the last beats were wrong.
  Now up to 80% of the past beats are its own guesses, and what it hears in the music alone counts when the best step is picked. After a few hundred small steps here, the
  new way got 50% right with the wrong last beats, and the old way 43%. Written alone on 24 new songs, neither was clearly different from the original (3% further off, ±12, and 12%, ±14),
  so whether it wins on a full run is for the test on your computer to say.
- **A finer test.** Up to 100 new songs instead of about 45, every rhythm written twice, and a map score that no longer rewards playing it safe.
- **The test.** That one and the original then write other new songs, which it was neither trained nor picked on. Only a clear win counts.
  For the map model the test also counts patterns against the rules: clearly fewer of them make an otherwise equal model the better one.
- **Extra goes.** If the map or rhythm model isn't clearly better by then, it is trained again, from the best so far when that is ahead, up to twice.
  The rules on the Train page say how often. Because more tests are more chances to be lucky, each has to clear a higher bar.

- **Recommended tries.** When training is over and a model is worse than the original or not clearly better, the page says how close it came and how many more tries are worth it,
  with a button to start them. When more maps or a longer plan would help more, it says that instead. It is a rule of thumb: each try is taken to bring about 0.6 of the one before.

The page shows the result as a percentage. This raises the odds, but nobody can promise the result for your maps and computer: until a model wins,
the app keeps using the original.

### The replay model

This is the one that plays finished maps for the replay. "Train everything" trains it once, for 30 minutes to 5 hours depending on the plan, and leaves it out from then on
unless you tick "Train again". It learns from replays of real people on [BeatLeader](https://beatleader.com), for the maps you have: whole plays without
modifiers or pauses. Of each only the movements are kept, without names. Replays that miss the notes by this app's own rules, for example because the player moved
their room, are left out. Then both versions play unseen maps without help, and the new one is used once it loses clearly fewer points. If BeatLeader can't be reached, the other steps carry on.

### Which replays it learns from

The step "Get replays of people" downloads them, as many as you ask for. "Replays to learn from" on the Train page sets which ones:

- **the play**: accuracy from and to, most mistakes, full combos only, only players from the top 10,000, 1,000 or 100, the best scores or plays from all over the leaderboard,
  and how many replays of one difficulty. Usually that's at least 90% accuracy, at most 1% mistakes and the two best of each difficulty.
- **the map that was played**: difficulties, stars, ranked only. Replays always come from the maps you have, and the filters for maps count too.

Like those for maps, these filters hold for what is already here, and the page shows how many fit. "Downloaded replays" beside them shows what you have and can remove it.
Replays only teach the replay model. The rhythm and map models learn from maps, because a replay shows how a map was played, not how to make one.

### Which maps it learns from

Bad examples make a bad model, so by default it only learns from maps that somebody vouched for and that play well:

- made by a mapper BeatSaver has **verified**, picked by its **curators**, or ranked. You can also ask for verified mappers only.
- **no shitposts, memes or troll maps**, by their tags, names and descriptions. Verified mappers make those too, so this is a filter of its own.
- **no difficulties that play badly**: far more resets, twisted wrists, odd moves or walls in the face than ranked maps have, judged from the notes.
- liked by at least 90% of 50 or more votes, unless ranked.

"More filters" narrows it by difficulty, style, music (only this, or not this), stars, BPM, length, year, mapper and words. Filters hold for the maps you
already downloaded as well: those that don't pass stay on disk, but nothing learns from them. The names of verified mappers and curated maps come with the app
(`assets/vouched.npz`); `./start.sh train vouched` looks them up again.

No filter is perfect. A joke map that never says so, by a trusted mapper, and that plays fine, gets through.

### By command

The same steps, in order:

```bash
./start.sh train data --maps 3000
```

```bash
./start.sh train replays --replays 800
```

```bash
./start.sh train rhythm --minutes 90
```

```bash
./start.sh train map --minutes 180
```

```bash
./start.sh train phrases --minutes 240 --rounds 3
```

```bash
./start.sh train player --minutes 60
```

```bash
./start.sh train check
```

```bash
./start.sh train fakes --songs 400
```

```bash
./start.sh train critic --epochs 30
```

**Training on whole phrases** is the step aimed at how maps feel. Learning to guess a mapper's next note never shows the model its own
habits. Here it continues human maps from thousands of places, and learns to prefer the 32 beats the person mapped over the 32 it wrote. Each
round is compared with the best so far on new songs kept for choosing, and thrown away if it didn't get closer to people.

To choose what kind of maps it learns from, use the filters on the Train page or `--filters`, for example tech maps ranked on BeatLeader with a
difficulty between 7 and 12 stars. Maps you already have stay in the set, so remove them on the Train page first if you want one kind only.

```bash
./start.sh train data --maps 300 --filters '{"styles": ["tech"], "ranked": "beatleader", "stars": [7, 12]}'
```

The first step downloads well-rated human maps from BeatSaver, reads them and deletes the zips. The map model is the one that needs
the most time. Every trainer keeps the best step by a set of songs held back from training.

Guessing a mapper's next note better doesn't always mean writing better songs, so the rhythm and map models are also checked: the new
and the original version write the same unseen songs, and the new one is used only if it ends up closer to what the human did (the replay model: if it loses fewer points). This runs
at the end of training; `check` is for training you stopped early. The Models page shows the result and lets you choose any version yourself.

## How it works

1. Timing finds the tempo and beat grid, following songs that drift.
2. The rhythm model decides when notes come.
3. A pattern plan and the map model place notes, bombs, walls and arcs, 32 beats at a time.
4. Several drafts are written for each 32 beats, and a playtester made of plain rules keeps the one with the fewest surprise resets, twisted wrists,
   tangled hands and moves people don't map.
5. A star model rates the result, and it is made again if it is far from the stars asked for.
6. The lighting model writes the show.

## What is different from the Python version

- PyTorch is only used for graphics cards, straight from its libraries and without Python. On the processor the app does its own calculations.
- The same seed gives another map than it did there, because chance is drawn differently. The models, rules and measurements give the same numbers.
- Trained models are `.safetensors` files. `.pt` files from the Python version can't be used, and neither can its downloaded training set; get the maps again on the Train page.
  `.bsmodel` files, maps, replays and settings in `workspace/` carry over.
- A map is made by a program of its own, which loads the models each time.
- `./start.sh make` takes `--set key=value,...` with the names of the page's settings instead of one option for each.

## For developers

```bash
blood check
```

```bash
blood test --release
```

`src/` holds the engine, with the models in `src/nn` and `src/*_model.blood`, the app in `src/app`, playing and scoring in `src/play`, the training set in `src/data` and the trainers in
`src/train`. `assets/` has the settings and training pages as data, and what was measured on human maps. `tests/golden` holds small models, maps and songs with the
answers the Python version gave for them. `blood build --release -o build/bsgen` builds without starting.
`scripts/bundle_replayer.sh` says how to update the preview. A trained critic goes into `weights/` as it is, `best.safetensors` and `best.json` renamed to `critic`.

## Licence and credit

AGPL-3.0-or-later, like the original. The engine and the released 1.5 models are the work of [cata02222](https://github.com/cata02222/bsgen).
The preview is [BeatLeader's replayer](https://github.com/BeatLeader/BeatLeader-Replayer) (GPL-3.0-or-later), unchanged, in `web_replayer`.
While serving it the app tells it the bot's name and picture.
The pp formula follows [BeatLeader's website](https://github.com/BeatLeader/beatleader-website) (GPL-3.0).
Not affiliated with Beat Games, BeatLeader, ScoreSaber or BeatSaver. Only publish maps of songs you may share.

# BSGen 2

Makes Beat Saber maps from any song, on your own computer. It is an independent fork of
[cata02222/bsgen](https://github.com/cata02222/bsgen) 1.5.3 with a full app around it, ranked-rules repairs and checks,
a preview of every map, a playtester that avoids needless resets and awkward patterns, and training you can run yourself. The
measurements are [below](#are-the-maps-better-than-bsgen-153). Every page and setting is explained in the [wiki](https://wiki.bsgen2.beatvault.co.uk/).

## Start it

**Windows, the easy way**: download [the installer](https://bsgen2.beatvault.co.uk/BSGen-2-Setup.exe) and double-click it. It brings its own Python, needs no Git, terminal or admin rights, and puts
"BSGen 2" on the desktop and in the Start menu. It isn't signed, so Windows may warn about an unknown app: choose "More info", then "Run anyway". Running it again updates and repairs the app, and uninstalling
asks before it deletes your maps and models.

**From this repository**: needs [Python 3.10 or newer](https://www.python.org/downloads/). On Windows double-click `start.bat`. On Linux:

```bash
./start.sh
```

Either way you need about 10 GB of disk, and an NVIDIA card is used by itself when there is one. The first start installs everything into a `.venv` folder next to `launch.py` and downloads the released bsgen 1.5 weights, then opens
<http://127.0.0.1:7860>. It only listens on your own computer.

## On a Quest 3 or 3S

[BSGen-2-Quest.apk](https://bsgen2.beatvault.co.uk/BSGen-2-Quest.apk) is the same app inside the headset: a small Linux with Python runs the scripts, and the window shows the page. It's a test version.
Turn on developer mode, install the file with [SideQuest](https://sidequestvr.com/) or `adb install BSGen-2-Quest.apk`, and open it under Unknown Sources.

- The first start shows a loading screen while it downloads about 1.3 GB: this repository's newest version, PyTorch and the models. It needs about 4.5 GB of free space. Later starts only load the app.
- Closing the window stops everything. Switching to another app doesn't, so a map goes on, unless the headset needs the memory for a game.
- Files you save land in the headset's Downloads. With a modded Beat Saber, "Add to Beat Saber" puts maps into SongCore's folder.
- PyTorch itself can't use the headset's graphics chip. The map model's slowest part can, through Vulkan and Mesa's open driver. The first start tests it: it's only used if its answers are right and it's faster than the
  processor there. The System page says what came out, and lets you choose or test again.
- Maps take much longer than on a PC with an NVIDIA card. Training isn't practical there: train on a PC and import the model.

How it's built: [android/README.md](android/README.md).

## On Google Colab

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/TSFAlex1/bsgen-2/blob/claude/dazzling-babbage-2qdcn5/BSGen2.ipynb)

`BSGen2.ipynb` runs the full app on one of Google's computers, for when yours has no NVIDIA card. It's one cell: press ▶, wait a few minutes the first time, and the app appears under it.
Leave the cell running while you use it. Tick *keep_on_my_drive* to keep maps, models and settings in your Google Drive; otherwise they're deleted when Google ends the session.

On a free account without compute units, [Google's rules](https://research.google.com/colaboratory/faq.html) don't allow working mainly through a web page, which this app is, and the session can be ended
without warning. How long a session lasts and which card you get is up to Google. Adding maps to Beat Saber's folder and using your browser's YouTube login only work on your own computer. YouTube often
refuses Google's computers, so add the song as a file or add a `cookies.txt`. The songs you add are on Google's computer, and in your Drive if you chose that.

The cell only calls `bsgen2/colab.py`. It uses Colab's own Python and PyTorch instead of a `.venv`, and `--colab` puts the preview at the app's own address, because Google gives every port a separate one.

## What the app does

- **Studio**: drop a song or paste a YouTube link, pick up to five difficulties by stars, start from a preset and change any of
  60 or so settings: style, objects, quality, rhythm, patterns, rating targets, timing, lights and output.
- **Many songs at once**: drop several files or a YouTube playlist link. They're made one after another with the same settings, and at the end you can take them all as zips or as a playlist for the game.
- **Game modes**: One Saber, No Arrows, 90° and 360° next to the normal map, in the same zip. Tick them before making a map or on its report afterwards. They're made
  from the finished map by rules, not by a model of their own: One Saber keeps the strongest hits one hand can reach and places them the way people's One Saber maps do. On the command line: `--modes OneSaber,NoArrows,90Degree,360Degree`.
- **Rewrite a part**: drag over the song on a map's report and only that part is mapped again, with the same rhythm or a new one. The rest stays as it is and the
  hands still meet the old notes without a surprise reset. "Undo" brings the old part back.
- **Weak spots**: when a difficulty is done, the places that play badly (surprise resets, bombs that mislead, cuts that don't fit together, notes in the other hand's way) are found and only those beats are written
  again. "Fix weak spots" under "Worth a look" does the same for a map you already have. On the command line `--no-mend` turns it off.
- **Edit notes yourself**: "Edit" on a map's page opens [BeatLeader's editor](https://replayer.beatleader.com/editor) inside the app, at that place in the song. "Save" puts the map back in your library, the other game modes
  follow, and "Undo" takes it back.
- **Map like somebody**: pick any mapper on BeatSaver with at least a few maps. The app reads up to 20 of their best liked ones in a few seconds: where they put notes and how one leads to the next, how dense and
  technical they map, how many walls and bombs they use. That steers the map model, and "How much like them" says how far. It borrows habits and doesn't copy maps, and their name isn't put on yours.
  Or mix up to four mappers by percentages, and save the mix under a name.
- **Your own taste**: when you change notes in the editor or have a part rewritten, the app counts which patterns went and which took their place, and new maps lean that way. The Models page shows what it learned and can
  forget it. "Your own taste" in the studio sets how much it counts. It stays on your computer.
- **Follow one sound**: "Notes follow" writes the rhythm on the vocals, drums, bass or melody, for the whole song or for parts of it. The song is split by [Hybrid Demucs](https://github.com/facebookresearch/demucs) (335 MB, downloaded the
  first time). On the command line: `--follow "vocals; 0:30-1:00=drums"`.
- **Maps at your level**: reads the ranked scores of a BeatLeader profile and suggests stars that are comfortable, challenging or good practice.
- **Practice maps**: a song in three to seven steps that ask for more and more of one thing: streams, crossovers, wide jumps or wrist angles. On the command line: `--practice streams`.
- **Overnight**: maps wait until a time you set, training can follow, and then the computer sleeps or turns off. The app has to stay open.
- **Phone and Quest**: off until you turn it on in Settings. A device in the same Wi-Fi scans a code and can then add songs, watch them being made and download the maps. It can't reach settings, training or anything else.
- **Names and covers**: reads the artist and title out of tags, messy file names and video titles, finds the song online with its cover, and lets you pick another one if it's wrong.
- **Publish**: checks what BeatSaver will ask for, writes an honest description, cuts the cover square and packs only the files that are needed. You upload it yourself, marked as made by AI.
- **Parts that return**: when the song repeats, the map comes back to the same idea, the same way round or mirrored, as people do. "Mirror returning parts" sets how often.
- **YouTube login**: YouTube refuses some downloads with "confirm you're not a bot". The app then looks for a
  browser on this computer that's signed in to YouTube and uses that login; "YouTube login" under the link box shows what it found and turns it off.
  Windows blocks this for Chrome and Edge, so use Firefox there, or a `cookies.txt` exported on youtube.com. The login is only used when YouTube asks, and a cookies file stays in `workspace/` with everything but its YouTube lines removed. YouTube can suspend accounts
  used for downloads, so a spare one is safer. On the command line: `--cookies-from-browser firefox` or `--cookies FILE`.
- **Automatic stars**: set any difficulty, or all of them, to Auto and it gets the stars people would map that song at.
  On the command line: `--difficulty Hard Expert --stars auto 8`.
- **Map report**: stars, density, reaction time, swing speeds and where every measurement falls next to human maps of the same star level.
  It lists problems a playtester would point at and the ranking criteria a program can check. Any map zip can be opened, not only ones made here.
- **Two viewers**: BeatLeader's replayer is the default, and "Viewer" under the preview switches to [ChroViewer](https://github.com/Umbranoxio/chroviewer), which doesn't need WebGPU.
  Your own settings file from BeatLeader's viewer can be loaded under More → Settings.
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
  `.bsmodel` file and import it on another computer. Importing can't run code, unlike opening a `.pt` file from a stranger.
  "All models as one file" puts every model you use in a single `.bsmodel` file, and one button uses them all after importing. Models that come with the app are only noted in it.
- **Library, Train, System**: finished maps ("Pick several" adds them to Beat Saber, or saves a playlist or all zips together), training with live curves, and what your computer can do.

## Settings and About

The More page has three tabs. **How to use** goes from a song to a map in the game step by step, and says what to do when a map isn't right.
**Settings** is for the whole app: colors, size, sounds and notifications when a map is done, shortcuts, your name on maps, the BeatLeader profile on replays, Beat Saber's folder (finished maps can be
unpacked there by themselves, and each map's page has an "Add to Beat Saber" button), processor threads, disk space, and saving all settings to a file. **About** has the version and
updates, how a map is made, the pattern rules, everything the app sends over the internet, a glossary and the credits.

**Simple mode**, at the top of Settings, only asks for a song and how hard the map should be, and leaves one button on the Train page. It isn't recommended, because you have less control over the
map and training. Your own settings are kept for when you turn it off.

**BeatLeader profile on replays**: a downloaded `.bsor` names a BeatLeader profile, which BeatLeader's own site shows as the player. In this app the player is always "BSGen bot". Put your own profile's number there if
the replays should show you. They're still the bot's, so don't submit them as scores.

**Updates**: "Check for updates" on the About tab shows what's new. "Update" gets it, and "Restart" starts `launch.py` again, which also installs packages the update needs. On Windows that's a new,
minimised window in the taskbar and the old one closes; elsewhere it goes on in the same terminal. The page opens again by itself. Your maps, models and settings stay. It needs
a copy from the installer or from `git clone`, waits until nothing is being made or trained, and stops without touching anything if you changed the same files yourself.

## What patterns mean

Bombs where a saber rests, on the bottom row after a down swing, tell that hand to reset. In 361 human difficulties the hand did so 94 times in 100 when they covered both of
its lanes, and less than once in 100 when bombs were only elsewhere. A reset without them comes as a surprise, which ScoreSaber (G.1.A) and BeatLeader (R5.C) object to. So:

- **While a map is written**, a hand can only reset once bombs have shown it, or after a pause of two seconds or more. Once they have, it does reset.
- **At the end** every difficulty is read again. A surprise reset that is left gets bombs, or loses one note, and bombs that ask for a reset nobody makes are removed.
- **In training** the map model is marked down for believing in moves that are against the rules: surprise resets, ignored bombs, handclaps, notes in the other
  hand's way, cuts in one swing that don't fit together and notes hidden at eye height. Where a mapper breaks one of these rules, that note isn't learned from.
- **On the map page** surprise resets and misleading bombs are listed under "Worth a look".

"Only reset where bombs show it" under Patterns turns the first two off. The rules are in one place, `bsgen2/meaning.py`.

## Tempo

The tempo is checked twice. In dense, fast music the beat model can hear a wrong count, and then notes, streams and even the drop end up in the wrong places. So the sounds of the
whole song are laid against the tempo found, and if they keep step with another one from start to end, that one is taken. It put right a song read as 132 BPM that is at 181.75, and one read
as 147 that is at 256. Of 204 songs mapped by people, no right tempo was changed.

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

**A little, by the measurements so far.** The notes still come from the released 1.5 models. New is a playtester made of plain
rules: the model writes four versions of every 32 beats (two without a graphics card) and the one that plays best is kept. A half-minute from each of 40 songs held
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

Four things came after these tests and were measured on their own:

- **Returning parts.** In maps by 74 people a part that returns is unchanged about as often as it is mirrored (23% of blocks each). Maps made here had 38% unchanged and none mirrored; now it's 18% and 23%, from five songs.
- **Weak spots.** In nine whole maps, writing only those spots again took surprise resets from 2 to 0 and other faults from 7 to 4, with as many notes as before.
- **Map like somebody.** Six songs, 75 seconds each. How far the map's mix of places and cuts is from the chosen mapper's fell in 6 of 6 songs for one mapper (on average from 0.11 to 0.06) and in 5 of 6 for another
  (0.12 to 0.07), and flaws didn't go up. That's a likeness in habits. Whether a player would recognise the mapper hasn't been tested.

- **Names and covers.** 270 songs whose name is known from BeatSaver were given typical file and video names. Title and artist came out right for 228 of them, against 159 before, and 196 got a cover, against 110.
  9 matches didn't agree with BeatSaver, against 3 before; some of those are the right song under another spelling. Deezer did most of the work here, since Apple refused most questions and MusicBrainz was left out.
- **New ways to steer.** These were tried on a few songs, and they do what they say. After learning from a simulated user who moved every top-row note down in three other maps, such notes fell from 14-26% to 5-8%, in 4 of 4 songs.
  Crossed notes, treated the same way, only fell from 18-25% to 14-26%, in 2 of 3. That strong a taste costs some quality: weighted flaws rose from 0.5 to 3.7 in 100 swings (maps by people: 6.1), before weak spots are written again.
  Hits that fall on a drum sound rose from 49-59% to 69-99% in three songs, and for vocals from 62% to 70% and 54% to 57% in the two that have them. In a practice map the longest stream grew from 5 to 23 to 96 notes.
  Whether the maps are more fun this way is not something these numbers show.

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

The map model has not been retrained here, because that needs a graphics card. The Train page does it on yours.

## An 8 GB card such as an RTX 4060 laptop

The defaults are meant for it: half precision and as many maps side by side as free memory allows. If memory
still runs out, lower "Maps at the same time". Training splits a batch that doesn't fit by itself.

## Train it further

On the Train page, pick how far to go and press **Train everything**. It gets the maps and runs every trainer and check one after the other,
even with the page closed, as long as the app stays open. "Evening" takes about 6 hours on a laptop RTX 4060, "All out" about five days, before any extra goes.
**"2 days"** is made to fit in 48 hours on that card: 8,000 maps, 19 hours for the map model, 15 for whole phrases, and tests on 160 new songs instead of 100, so that
smaller gains can be told from luck. If anything takes longer than planned, every step still to come gets a little shorter instead of the last one being cut off.
The page shows about how long each step takes and how long is left. The first numbers are guesses for that card; after a run they come from your
computer's own speed. The Studio does the same for maps.

### While it trains

You can change your mind at any time, without starting over:

- **After this step**: go on, train this model once more, or stop.
- **This step**: pause and resume, add 15 minutes or an hour, finish early (what it learned so far is still tested), or skip it. Later steps can be left out and put back.
- **Rules**: how many extra goes a model gets, whether the rest of its training is left out once it wins, when to end a step that no longer gets better on
  unseen maps, the most time for all of it, and what happens when a step fails. Set them before you start or change them on the way.

A pause holds as long as the app stays open. It frees the graphics card's processor, but not its memory. If you close the app, the step ends.

### When something goes wrong on the way

A run is kept on disk. After a crash, a power cut or a restart by Windows, open the app and press **Go on with it** on the Train page: finished steps stay done, and the one that was
running goes on from its last save, which is at most 20 minutes old (a round of phrases starts its drafts or its training again). A step that fails does the same by itself, up to three times.
Time the computer slept isn't counted. Before you start, the page also looks at the card, its free memory, the disk and the power cable.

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

The page shows the result as a percentage. This raises the odds, but nobody can promise the result for your maps and card: until a model wins,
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
(`bsgen2/vouched.npz`); `python -m bsgen2.data.vouched` looks them up again.

No filter is perfect. A joke map that never says so, by a trusted mapper, and that plays fine, gets through.

### By command

The same steps, in order:

```bash
python launch.py train data --maps 3000
```

```bash
python launch.py train replays --replays 800
```

```bash
python launch.py train rhythm --minutes 90
```

```bash
python launch.py train map --minutes 180
```

```bash
python launch.py train phrases --minutes 240 --rounds 3
```

```bash
python launch.py train player --minutes 60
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

**Training on whole phrases** is the step aimed at how maps feel. Learning to guess a mapper's next note never shows the model its own
habits. Here it continues human maps from thousands of places, and learns to prefer the 32 beats the person mapped over the 32 it wrote. Each
round is compared with the best so far on new songs kept for choosing, and thrown away if it didn't get closer to people.

To choose what kind of maps it learns from, use the filters on the Train page or `--filters`, for example tech maps ranked on BeatLeader with a
difficulty between 7 and 12 stars. Maps you already have stay in the set, so remove them on the Train page first if you want one kind only.

```bash
python launch.py train data --maps 300 --filters "{\"styles\": [\"tech\"], \"ranked\": \"beatleader\", \"stars\": [7, 12]}"
```

The first step downloads well-rated human maps from BeatSaver, reads them and deletes the zips. The map model is the one that needs a
graphics card, and a night suits it. Every trainer keeps the best step by a set of songs held back from training.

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
   Then the spots that still play badly are written once more.
6. The lighting model writes the show.

## For developers

```bash
python -m pytest
```

`native/` holds the placement rules in Rust. `python scripts/build_native.py` rebuilds them; without the built library the app uses the slower Python version.
`scripts/bundle_replayer.py` says how to update the preview and the editor, `scripts/bundle_chroviewer.py` the other viewer.
`sh installer/build.sh` builds the Windows installer on Linux, with NSIS. It holds Python and `bsgen2/getapp.py`, which gets the newest app from GitHub, so it only has to be built again when one of those changes.

## Experimental: the Blood version

The branch [`blood`](https://github.com/TSFAlex1/bsgen-2/tree/blood) has the app rewritten in Blood. It's experimental and a past version: what was added here since then isn't in it. Its own readme says what it needs.

```bash
git clone -b blood https://github.com/TSFAlex1/bsgen-2.git bsgen-blood
```

## Wiki

The branch [`wiki`](https://github.com/TSFAlex1/bsgen-2/tree/wiki) holds <https://wiki.bsgen2.beatvault.co.uk/>.

## Website

`site/` is the project's website: plain files, nothing to build. On Vercel, import this repository, set **Root Directory** to `site` and **Framework Preset** to Other, then deploy.
To look at it here, run `python -m http.server 8000 -d site` and open <http://localhost:8000>. Some sites only show the preview picture of a link if its address is complete, so once you know your address, put it before
`/og.png` in `site/index.html`. The video at the top is a replay of a map made with BSGen 2.0, a test version of the first release model. It starts muted, and its sound is fixed at 40%. "View full song" opens the whole replay in BeatLeader's replayer. `site/player` is the app's copy of it, put there by `python scripts/site_replayer.py`, so that it can show the bot's name and picture. The song (False Amber by Camellia) isn't in this repository: `site/api/false-amber.mjs`, a Vercel function, fetches it from BeatSaver when somebody asks for it.

## Licence and credit

AGPL-3.0-or-later, like the original. The engine and the released 1.5 models are the work of [cata02222](https://github.com/cata02222/bsgen).
The preview and the editor are [BeatLeader's replayer](https://github.com/BeatLeader/BeatLeader-Replayer) (GPL-3.0-or-later), its own files unchanged, in `bsgen2/web_replayer`.
While serving it the app tells it the bot's name and picture, gives it the settings in `bsgen2/viewer_settings.json` or your own, and hides its home button.
The other viewer is [ChroViewer](https://github.com/Umbranoxio/chroviewer) (GPL-2.0-only) in `bsgen2/web_chroviewer`, a program of its own that is changed by `scripts/chroviewer.patch`.
The pp formula follows [BeatLeader's website](https://github.com/BeatLeader/beatleader-website) (GPL-3.0).
Not affiliated with Beat Games, BeatLeader, ScoreSaber or BeatSaver. Only publish maps of songs you may share.

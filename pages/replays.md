title: Preview and replays
desc: Watch a map in the browser, and let the bot play it.

## The preview

A finished map plays in the Studio and at the top of its report, in [BeatLeader's replayer](https://github.com/BeatLeader/BeatLeader-Replayer). The app has its own copy, so maps open straight from your computer and nothing is looked up on BeatSaver.

- **Perfect** cuts every note at its best.
- **AI bot** plays it the way people do, mistakes included.
- Nothing starts before you press Play.

## Two viewers

**Viewer** under the preview switches between BeatLeader's replayer, the default, and [ChroViewer](https://github.com/Umbranoxio/chroviewer). The choice stays. Only what you open from the app is shown, so there's no home page to get lost in.

Both start with settings that suit the app. To use your own, save them in BeatLeader's viewer with **Export** in its settings, then load that file under **More → Settings → Viewer settings file**. **Use the app's own** goes back. ChroViewer takes the volume and colors from it.

BeatLeader's needs a browser with WebGPU: a current Chrome or Edge, with graphics acceleration on. The game's stages come from BeatLeader the first time one is needed and are then kept. ChroViewer does without WebGPU and gets its stages from GitHub.

## The Replays page

For letting the bot play any map. Type a BeatSaver key (`25f`, `!bsr 25f` or the map's address) or upload zips, then pick a difficulty. Maps added here stay out of your library.

![Statistics of a replay: accuracy, combo and accuracy through the song](shots/stats.webp)

**Download replay** saves a `.bsor` file, which BeatLeader's site can open.

## Statistics

Score, accuracy, combo and mistakes, what each hand earned before, after and at the centre of its cuts, timing, accuracy through the song, cuts by place and direction, and how the body moved. Click a mistake to jump to it.

## If a person had set this score

The pp it would earn on BeatLeader and ScoreSaber: as it is, as a full combo, and at any other accuracy.

This is only shown for difficulties that are **ranked** on that site. The ratings come from both sites, asked for by the map's hash and at most six hours old. Nothing is estimated, so maps you made show no pp.

!!! warning "The bot's replays aren't scores"
    Don't submit them. In the app the player is always "BSGen bot". A downloaded file also names a BeatLeader profile, which BeatLeader's own site shows. You choose it under More → Settings → Maps.

## The bot

It is a model trained on replays of real people from BeatLeader. [Training](training) can make a new one on your computer.

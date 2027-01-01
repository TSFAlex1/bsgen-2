title: Experimental: BSGen in Blood
nav: The Blood version
desc: The experimental rewrite of BSGen 2 in Blood: what it is, how to install it and what it can't do.

!!! danger "Experimental, and a past version"
    This is BSGen 2 as it was before the newer features, rewritten in another language. It can break. To make maps, use the [normal version](install).

[Blood](https://github.com/anomalyco/blood) is a framework made for AI and optimised for speed. In the branch `blood`, all of BSGen 2 is written in it: the app, the models and their training. The normal version is written in Python, with a little Rust.

## Should you use it?

Only if you're curious about it or want to work on it. Its speed hasn't been measured against the normal version, so don't expect faster maps.

## What it has

The studio with its presets and about 50 settings, YouTube links, automatic stars, the map report, the preview, the bot and its replays with statistics and pp, ranked rules, the library, models with import and export, and training.

## What it doesn't have

Everything that came later:

| | |
|---|---|
| **Making maps** | One Saber, No Arrows, 90° and 360°; many songs at once; mapping like anyone on BeatSaver (it only leans on mappers its model knows), mixes and your own taste; following one sound; practice maps; maps at your level; starting overnight |
| **Changing maps** | Rewriting a part, fixing weak spots, the note editor |
| **The app** | Simple mode, the beginner's guide, access from a phone, help with publishing, the Windows installer, Google Colab |

## Install it

It gets a folder of its own, so your normal BSGen 2 stays as it is. Both use the address `http://127.0.0.1:7860`, so don't run them at the same time.

### Windows 10 and 11

```bash
git clone -b blood https://github.com/TSFAlex1/bsgen-2.git bsgen-blood
cd bsgen-blood
start.bat
```

In PowerShell the last line is `.\start.bat`.

The first start sets up what's missing. Blood comes from its own installer, for your user only. For the rest it asks first and uses `winget`:

| What | Why | Size |
|---|---|---|
| Git | Blood gets its libraries with it | about 70 MB |
| LLVM | Blood builds with its compiler and linker | about 400 MB |
| Visual Studio Build Tools, with "Desktop development with C++" | Windows' own libraries | several GB |
| ffmpeg | Reads the songs | about 200 MB |
| yt-dlp and Deno | Only for YouTube links | about 60 MB |
| PyTorch with CUDA | Only with an NVIDIA card, to run the models on it. Needs driver 528 or newer | 2.6 GB to download, 4.5 GB on the disk |

Blood calls its own Windows version experimental too. The app was tested under Wine, without a graphics card.

### Linux and macOS

You need Blood 0.0.28, `git`, `ffmpeg` and `curl`, and `yt-dlp` for YouTube links. If Blood is missing, the start script says how to get it.

```bash
git clone -b blood https://github.com/TSFAlex1/bsgen-2.git bsgen-blood
cd bsgen-blood
./start.sh
```

With an NVIDIA card (GTX 900 series or newer) the script gets PyTorch's libraries by itself, for which it needs `python3` with `venv`. Without one everything runs on the processor, which takes many times longer.

## The graphics card isn't used

The window says why. To check by hand:

```bash
build\bsgen.exe device
```

On Linux that's `build/bsgen device`. It's tried again after a new driver, or when you delete the folder `torch`. To do without the card, set `BSGEN_TORCH` to `none`.

## Without the browser

```bash
./start.sh make song.mp3 --levels Hard=4,Expert=auto --out maps
```

`start.bat` takes the same words. Settings go in one option, such as `--set style_tech=100,candidates=4`. Training works like in the normal version: `./start.sh train data --maps 3000`, and so on.

## Moving between the two

| | |
|---|---|
| Maps, replays, settings and `.bsmodel` files | Carry over, by copying `workspace/` |
| `.pt` files of trained models | Can't be used. Export them as `.bsmodel` first |
| The training set | Has to be downloaded again |
| The same seed | Gives another map, because chance is drawn differently |

Copy `workspace/`, don't share it between both, since the normal version keeps newer files in it.

## Quality

The measurements under [Is it better](results) were made with the Python version. Tests hold the rewrite to what that one gave, but they haven't been repeated on finished maps.

## For developers

```bash
blood check
```

```bash
blood test --release
```

`src/` holds the engine, with the models in `src/nn`, the app in `src/app`, playing and scoring in `src/play`, the training set in `src/data` and the trainers in `src/train`. `tests/golden` holds small models, maps and songs with the answers the Python version gave for them.

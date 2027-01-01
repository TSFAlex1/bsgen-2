title: Quest app
desc: Run BSGen 2 inside a Quest 3 or 3S, without a PC.

The Quest app is the full BSGen 2 in the headset itself. A small Linux with Python runs the same scripts as on a PC, and the window shows the same page.

!!! warning "This is a test version"
    It opens on a real Quest. **Using the headset's GPU is still being worked out there**, and without it the processor does the work. If something doesn't work, open the log on the loading screen and [report it](https://github.com/TSFAlex1/bsgen-2/issues).

## Install it

1. Turn on developer mode for your headset in the Meta Horizon app on your phone.
2. Download [BSGen-2-Quest.apk](https://bsgen2.beatvault.co.uk/BSGen-2-Quest.apk).
3. Install it with [SideQuest](https://sidequestvr.com/), or with `adb install BSGen-2-Quest.apk`.
4. In the headset, open the app library, choose **Unknown Sources** and start **BSGen 2**.
5. Allow it to save files. It needs that for Downloads and for the game's folder.

The first start shows each step while it sets itself up: it unpacks Linux and Python, then downloads the app, PyTorch and the models, about 1.3 GB in total. Keep the headset on its charger and the window open. You need about 4.5 GB of free space. If a step fails, **Try again** goes on with that step.

## Starting and stopping

- Closing the window stops the app and everything it started.
- Switching to another app doesn't stop it, so a map goes on. The headset may still end it when a game needs the memory.
- Updates are under **More, About**, as on a PC. A new APK is only needed when the page says so.

## Maps in the game

Maps you download land in the headset's **Downloads** folder. With a modded Beat Saber, the app finds SongCore's folder, so **Add to Beat Saber** on a map's page works. The game reads new maps when it starts.

## The GPU

PyTorch can't use a Quest's GPU. The map model's slowest part can: it was written again for Vulkan, and runs through Mesa's open driver. Everything else runs on the processor, so the headset always uses both or only the processor, never only the GPU.

The first start tests the GPU once. On **Auto** it's only used if its answers match PyTorch's and it's faster than the processor. **System** shows what came out, how long a step takes on each, and has these choices:

- **Always** also uses the GPU where it's slower. It's still not used if its answers are wrong or the test failed.
- **Never** leaves everything to the processor.
- **Test again** repeats the test, for example after an update of the headset. **Details of the test** has what to put in a report.

A better driver for the GPU comes with the app's own updates (**More → About**), so it needs no new APK. The test then runs again by itself.

If the GPU stops while a map is made, the processor goes on with that map.

## What is different there

- Maps take much longer than on a PC with an NVIDIA card. Start with one difficulty and a short song.
- Training isn't practical. Train on a PC, export the model and [import it](models) in the headset.
- The app stays in the headset's memory while it's open, so close it before you play something heavy.

## Remove it

Uninstalling the app deletes everything in it: maps, models and settings. Save what you want to keep first.

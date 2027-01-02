title: Troubleshooting
desc: Fixes for common problems with BSGen 2.

## Starting

### Windows says it protected your PC
The installer isn't signed. Choose **More info**, then **Run anyway**.

### The window closes at once, or an error about a DLL
Run the [installer](https://bsgen2.beatvault.co.uk/BSGen-2-Setup.exe) again. It repairs the app and adds Microsoft's runtime if it's missing. Your maps stay.

### `start.bat` isn't found in PowerShell
Type `.\start.bat`.

### The page doesn't open
Open `http://127.0.0.1:7860` yourself. If another program uses that port, start the app with another one: `python launch.py --port 7900`. You can also set it under **More → Settings → This computer**.

## Making maps

### YouTube says "Sign in to confirm you're not a bot"
See [YouTube](youtube). Adding the audio file always works.

### It's very slow
It may be running on the processor. See [System and speed](system).

### The map has fewer stars than I asked for
Some songs can't carry more. Raise **Star overshoot** or **Maps per difficulty** under Quality, or add Speed or Tech. For [practice maps](practice) it's meant to be so.

### Notes miss the beat
Type the BPM under Timing. See [Tempo](tempo).

### "Training is using the graphics card"
Maps can't be made while a model trains. Pause doesn't free the memory, so finish or stop the training first, or [plan it for the night](queue).

## Watching

### The preview stays empty or black
It needs WebGPU. Use a current Chrome or Edge, open the app at `127.0.0.1`, and turn on graphics acceleration in the browser's settings under System. If it still doesn't work, pick **ChroViewer** under the preview.

### A replay on BeatLeader's site shows somebody else's name
A downloaded replay names the profile set under **More → Settings → Maps**. In the app it's always "BSGen bot".

## In the game

### The map doesn't show up
Custom songs need mods. On PC, the folder has to be inside `Beat Saber_Data/CustomLevels`, which **Add to Beat Saber** does for you. Then restart the game or refresh the songs.

### The map doesn't load
Set **Map format** to v2 under Output and make it again. Old game versions can't read v3.

## Phone and Quest

See [It doesn't open](phone).

## Updating

### The update says that files were changed
The app was changed by hand, so the update stops before touching anything. Put your changes away with `git stash`, update, then bring them back with `git stash pop`.

## Still stuck?

On **More → About**, press **Copy details for a bug report** and paste them into a [new issue](https://github.com/TSFAlex1/bsgen-2/issues) with what you did and what happened. The details hold versions and hardware, no names or folders.

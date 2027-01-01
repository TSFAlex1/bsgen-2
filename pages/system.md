title: System and speed
desc: Graphics cards, memory, and why a map can be slow.

The **System** page shows what your computer can do: the graphics card and its memory, whether PyTorch can use it, the processor, ffmpeg and disk space. If something is missing, it says how to fix it.

## The graphics card isn't used

The top bar says "No graphics card", or the System page says that PyTorch can't use it.

1. Only **NVIDIA** cards work. AMD and Intel cards aren't used.
2. Update the driver from [nvidia.com](https://www.nvidia.com/drivers), then restart the computer.
3. Start the app again. It looks for a PyTorch that fits your card at every start until it has one.

## Out of memory

Lower **Maps at the same time** under Output to 1, then **Drafts per phrase** under Quality. Close games and browsers that use the card. The defaults are meant for 8 GB.

## What takes the time

| | |
|---|---|
| The number of difficulties | Each is a map of its own |
| **Drafts per phrase** | Twice as many take up to twice as long |
| **Maps per difficulty** | Up to that many whole maps are written |
| **Map and replays** | The bot plays every difficulty |
| **Notes follow** | Splitting a song is fast on a graphics card and slow without |

The preset **Quick draft** turns all of it down for a first look.

## Give other programs room

Under **More → Settings → This computer** you can limit the processor threads, and let training give way to other programs.

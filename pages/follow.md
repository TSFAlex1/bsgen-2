title: Follow one sound
desc: Put the notes on the vocals, drums, bass or melody, for the whole song or parts of it.

Usually the rhythm follows whatever stands out in the music. With **Notes follow**, under **Rhythm**, you choose what it listens to: **Vocals**, **Drums**, **Bass** or **Melody**.

**In parts of the song** changes it from one time to another, such as the vocals in the verse and the drums in the drop. Parts belong to one song, so they're cleared when you add another.

![The Rhythm settings with drums for the song and vocals in one part](shots/follow.webp)

## What happens

1. The song is split into four sounds by [Hybrid Demucs](https://github.com/facebookresearch/demucs). Its 335 MB model is downloaded the first time.
2. The rhythm model hears the chosen sound, with everything else turned down a lot.
3. Where that sound is silent for more than two seconds, it hears the whole song, so there are no empty minutes.
4. The notes are then placed as always.

Splitting takes seconds on a graphics card. Without one, count on about half the length of the song. The result is kept for the last twelve songs, so a second map of the same song starts at once.

## How well it works

It works best for drums, which have clear hits. Share of notes that land on a sound of the chosen kind, in short clips:

| | Whole song | Following it |
|---|---|---|
| Drums, three songs | 59%, 54%, 49% | 99%, 69%, 81% |
| Vocals, two songs that have them | 62%, 54% | 70%, 57% |
| Bass, two songs | 8%, 30% | 19%, 34% |

Vocals glide into notes, so there are fewer exact moments to hit. The bass is the hardest. If there's hardly any of the sound in a song, the log says so.

## Rewriting a part

On a map's report, **New rhythm** can follow one sound as well. See [Change a map](change-a-map).

title: The Studio
desc: Where maps are made: songs, difficulties, presets and the queue.

The Studio has three parts: the song at the top, the difficulties and settings below it, and the order with the big button at the side.

![The studio with a song, five difficulties on automatic stars and the settings](shots/studio.webp)

## Add a song

- **A file**: MP3, OGG, WAV, FLAC or M4A. Drop it anywhere on the page.
- **A YouTube link**: the app gets the audio. See [YouTube](youtube) if it refuses.
- **Several files or a playlist link**: they're made one after another with the same settings. See [Many songs](queue).
- **A map zip** opens its [report](report) instead.

The app reads title, artist and cover from the file, finds the [tempo](tempo), and guesses the stars the song suits. All of it can be changed.

### Name, artist and cover

The title and artist come from the file's tags, its name or the YouTube title. Decoration such as "(Official Video)", track numbers and site names is taken off, and "Title - Artist" works as well as "Artist - Title". The app then looks for the song on Deezer, Apple Music and MusicBrainz, and takes one only if the title, the artist and the length fit together.

- **Wrong song or cover?** under the title opens a list of other songs it could be. Pick one, search with other words, or type the names yourself and add your own picture.
- **Not found for certain** means the names are as the file has them. Look at them before you make the map.
- A square cover in the file is kept. A picture from a video is only used when there is no real cover.
- For YouTube links the search runs while the map is made. To fix those, add the song as a file, or set **Song title**, **Artist** and your own cover before you start.

Small, new and very old songs are often in none of these catalogues, and a file named only by its title can match a song of the same name and length.

## Presets

A preset sets a handful of settings at once. You can still change any of them afterwards.

| Preset | For |
|---|---|
| Balanced | A bit of everything. The default |
| ScoreSaber, BeatLeader | Following that site's [ranking criteria](ranked) as far as a program can |
| Tech | Angles and crossovers |
| Speed | Streams and fast swings |
| Accuracy | Slow, centred, precise |
| Dance | Flow, walls and movement |
| Wild | Surprising and risky |
| Quick draft | A first look in the least time: one draft, one try, simple lights |

## The order at the side

It sums up what will be made and how long it should take. The estimate learns from the maps your computer already made.

**Only the map** or **Map and replays** decides whether the bot also plays each difficulty right away. Without replays the map is done sooner, and the bot can play it any time later.

Below the button are your own cover, resetting all settings, the songs that wait, and [starting later](queue).

## While it works

The page shows the stage and the time left, and **Stop** ends it. You can add more songs: they wait in line. Maps are made one song at a time, and not while a model is training.

When it's done, the map plays right there, and its [report](report) is one click away.

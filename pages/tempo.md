title: Tempo and timing
desc: How the tempo is found to three decimals, and what to do when it's wrong.

The tempo is found to three decimals. Every beat in the song gives its own time, and a line through all of them settles the last digits. A round tempo is used when the grid then stays within a few milliseconds to the end of the song.

On 130 songs with one steady tempo, **89% come out exactly** as the mapper had them, to three decimals. bsgen 1.5.3 got 33%.

## The second look

In dense, fast music a wrong tempo can sound right for a while. The map then misses the sounds, and the fast parts end up where the song is calm. So the sounds of the whole song are laid against the tempo that was found. If they keep step with another one from start to end, that one is used. It put right two songs by Camellia, and changed no right tempo among 204 songs.

Maps made before this was added keep their old tempo. Make them again to fix them.

## What it doesn't settle

- **Half or double.** Whether a song is counted at one speed or twice that. It agrees with the mapper on about nine songs in ten. The **Tech** style prefers the slower count, **Speed** the faster one.
- **Songs that aren't steady.** For live playing, the grid follows the music instead. **Fixed tempo** turns that off, for music made on a computer.

## When it's wrong

Look up the song's BPM, for example in a map of it on BeatSaver, and type it under **Timing**. Leave **First beat** empty and the app finds it. If notes are still early or late everywhere, set the first beat in milliseconds.

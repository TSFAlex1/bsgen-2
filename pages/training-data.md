title: Maps to learn from
desc: Filters for the maps and replays a model is trained on.

Bad examples make a bad model. By default, training only uses maps that somebody vouched for and that play well:

- made by a mapper BeatSaver has **verified**, picked by its **curators**, or ranked
- **no shitposts, memes or troll maps**, by their tags, names and descriptions
- **no difficulties that play badly**: far more resets, twisted wrists, odd moves or walls in the face than ranked maps have
- liked by at least 90% of 50 or more votes, unless ranked

**More filters** narrows it by difficulty, style, music, stars, BPM, length, year, mapper and words.

## How filters work

They hold for the maps you already downloaded too. Maps that don't pass stay on the disk, but nothing learns from them. The page shows how many fit.

To learn from one kind of map only, set the filter first and then download. A narrow filter with few maps gives a narrow model that forgets other things, so aim for at least a thousand maps.

No filter is perfect. A joke map that never says so, by a trusted mapper, and that plays fine, gets through.

## Replays

The replay model learns from plays on BeatLeader of the maps you have. **Replays to learn from** sets which ones:

- **the play**: accuracy, mistakes, full combos only, only the top players, the best scores or plays from all over the leaderboard, how many per difficulty
- **the map that was played**: difficulties, stars, ranked only

Usually that's at least 90% accuracy, at most 1% mistakes and the two best of each difficulty. Only the movements are kept, without names.

Replays don't teach the rhythm and map models. A replay shows how a map was played, not how to make one.

## On the command line

For example 300 tech maps, ranked on BeatLeader, with a difficulty between 7 and 12 stars:

```bash
python launch.py train data --maps 300 --filters "{\"styles\": [\"tech\"], \"ranked\": \"beatleader\", \"stars\": [7, 12]}"
```

The steps and their options are under [Command line](command-line).

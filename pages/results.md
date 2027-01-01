title: Is it better than the others?
desc: Measurements of BSGen 2 next to bsgen 1.5.3 and maps by people.

**Better than bsgen 1.5.3, by a little so far.** The notes still come from the released 1.5 models. What's new is how they're used. These are the measurements, with what they don't show.

## Next to bsgen 1.5.3

| | bsgen 1.5.3 | BSGen 2 |
|---|---|---|
| Tempo found exactly, 130 songs | 33% | 89% |
| Maps with a reset in them, 40 songs | 22% | 10% |
| Pattern flaws in 100 swings, weighted, 40 songs | 1.7 | 0.8 |
| Returning parts that come back unchanged / mirrored, 5 songs | 38% / 0% | 18% / 23% |

People return to a part unchanged and mirrored about equally often, 23% each.

## The playtester in detail

A half-minute from each of 40 songs held back from training, with four drafts:

| Per 100 swings | bsgen 1.5 | With the playtester | Change, 95% interval | Human maps |
|---|---|---|---|---|
| Resets | 0.19 | 0.05 | -0.14 (-0.29 to -0.01) | 0.14 |
| Moves people almost never map | 0.41 | 0.23 | -0.18 (-0.37 to 0.00) | 0.64 |
| Notes hidden behind others | 0.24 | 0.10 | -0.14 (-0.31 to 0.00) | 0.04 |
| Odd pairs for the two hands | 0.29 | 0.30 | +0.01 (-0.17 to 0.20) | 0.17 |
| All flaws, weighted | 1.7 | 0.8 | -0.9 (-1.7 to -0.2) | 6.1 |

Human maps have more of most of these on purpose. So fewer isn't the same as more human: by the shapes and places of their notes, the maps were as close to the human's as before. The playtester picks by these same rules, so this shows that it works, not how a map feels.

On finished maps the effect is smaller. In a minute each of 16 unseen songs, maps came closer to the human's own, but resets were not clearly fewer. That test was stopped early.

**No players have compared the maps side by side yet.**

## What was tried and is off

- **A critic that picks between drafts.** Good phrase by phrase, no better on whole maps.
- **A retrained rhythm model.** It guesses a mapper's next beat much better, but the rhythms it writes by itself were no closer to people's.

## And Beat Sage?

The [download site](https://bsgen2.beatvault.co.uk/#compare) has one song mapped by all three at the same moment, and a table of features. It ranks Beat Sage last, bsgen 1.5.3 second and BSGen 2 first. That's the makers' own ranking, from one song. Beat Sage is the easiest to use: it's a website with nothing to install.

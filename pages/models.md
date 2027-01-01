title: Models
desc: The models that make a map, and how to choose, save and share them.

The **Models** page shows four models, which version of each is in use, and lets you switch.

| Model | What it does |
|---|---|
| **Rhythm** | Hears the whole song and decides when notes come |
| **Map** | Places notes, bombs, walls and arcs, 32 beats at a time |
| **Critic** | An experiment that picks between drafts. Off, because whole maps got no better with it |
| **Replay** | Plays finished maps the way people do |

Rhythm and map start out as the released bsgen 1.5 models. The models for tempo, stars and lights come with them too. They aren't on the page because they aren't trained here.

## Choosing a version

- **Best available** uses your trained model only if it clearly beat the original in the [test](training).
- **bsgen 1.5** is always the original.
- **Trained here** is the last one you trained, tested or not.
- **Saved copies** are ones you kept.

## Save, rename, export, import

**Save a copy** keeps a trained model, so later training can't replace it. You can rename a copy, export it as a `.bsmodel` file, and import that on another computer.

**All models as one file** puts every model you use into a single file, with one button to use them all after importing. Models that come with the app are only noted in it.

!!! note "Importing is safe"
    Opening a `.bsmodel` file can't run code. That isn't true of a PyTorch `.pt` file, so only open one of those if you trust where it came from.

## Your own taste

The same page shows what the app [learned from your edits](style).

Updates and `git push` never touch your models. They're in `workspace/`, which Git ignores.

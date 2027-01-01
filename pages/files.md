title: Files and folders
desc: Where BSGen 2 keeps maps, models and settings.

Everything you make is in one folder: `workspace`, inside the app's folder. **More → Settings → Disk space** shows how big each part is and opens it.

| In `workspace` | What it is |
|---|---|
| `library/` | Your maps. Next to each zip, a folder with its replays and its details |
| `replays/` | Maps you added on the Replays page |
| `uploads/` | Copies of songs you added. Safe to delete in Settings |
| `dataset/` | Maps prepared for training |
| `runs/` | Trained models and the logs of their training |
| `mappers/` | What was learned from mappers you picked, and your saved mixes |
| `separate/` | The model that splits songs, and the last twelve songs it split |
| `taste.json` | What was learned from your edits |
| `devices.json` | Devices you let in, without their keys |

To move to another computer, copy the whole folder. To move only the models, [export them](models).

To keep it somewhere else, set `BSGEN2_HOME` to a folder before you start the app.

## Kinds of files

| Ending | |
|---|---|
| `.zip` | A map, as the game and BeatSaver use it |
| `.bsor` | A replay, as BeatLeader uses it |
| `.bsmodel` | One or more models exported from this app |
| `.bplist` | A playlist for the game |

## Settings

**More → Settings → Back up and reset** saves all settings to a file: the app's, the studio's and the training ones.

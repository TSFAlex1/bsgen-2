title: Command line
desc: Make maps and train models without the browser.

Run these in the app's folder, with its own Python: `.venv\Scripts\python` on Windows, `.venv/bin/python` on Linux.

## Start the app

```bash
python launch.py
```

| Option | |
|---|---|
| `--port 7900` | Another port |
| `--no-browser` | Don't open the browser |
| `--setup-only` | Install and check, then stop |

!!! warning "--host 0.0.0.0"
    This opens the whole app, settings and all, to everybody in your network, without a code. Use [Phone and Quest](phone) instead.

## Make a map

```bash
python -m bsgen.generate --audio song.mp3 --stars 4.5 7.5 10 --out maps
```

| Option | |
|---|---|
| `--youtube URL` | Instead of `--audio` |
| `--difficulty Hard Expert --stars auto 8` | Name the difficulties. `auto` takes the stars from the song |
| `--title`, `--artist`, `--cover` | Instead of looking them up. `--no-lookup` never asks online |
| `--bpm 174 --offset-ms 120` | Instead of finding them |
| `--style`, `--mapper`, `--mapper-strength`, `--taste` | See [Style](style) |
| `--follow "vocals; 0:30-1:00=drums"` | See [Follow one sound](follow) |
| `--practice streams` | `streams`, `crossovers`, `jumps` or `angles` |
| `--modes OneSaber,NoArrows,90Degree,360Degree` | Other [game modes](modes) |
| `--ranked beatleader` | Or `scoresaber`, with `--ranked-spread` |
| `--candidates 4 --star-tries 2 --rhythm-tries 16` | Time against polish |
| `--playtest 0`, `--no-mend`, `--surprise-resets` | Turn the new checks off, to get closer to bsgen 1.5.3 |
| `--wall-amount rare` | The same for `--bomb-amount`, `--arc-amount`, `--chain-amount`: none, rare, normal or lots |
| `--replay` | Let the bot play it as well |
| `--seed 7` | The same seed and settings make the same map |
| `--device cpu` | Don't use the graphics card |

All of them, with their defaults:

```bash
python -m bsgen.generate --help
```

## Train

In this order:

```bash
python launch.py train data --maps 3000
python launch.py train rhythm --minutes 90
python launch.py train map --minutes 180
python launch.py train phrases --minutes 240 --rounds 3
python launch.py train replays --replays 800
python launch.py train player --minutes 60
```

`python launch.py train check` tests a model whose training you stopped early. For the critic, which is off by default: `train fakes --songs 400`, then `train critic --epochs 30`.

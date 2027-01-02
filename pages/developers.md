title: For developers
desc: How the code is laid out, and how to run the tests.

The source is [on GitHub](https://github.com/TSFAlex1/bsgen-2), under the AGPL-3.0-or-later.

| Folder | |
|---|---|
| `bsgen/` | The engine: timing, rhythm, notes, stars, lights, reading and writing maps. Grown from bsgen 1.5.3 |
| `bsgen2/` | The app: server, library, playtester, repairs, ranking checks, replays and statistics |
| `bsgen2/data/`, `bsgen2/train/` | The training set and the trainers |
| `bsgen2/web/` | The pages. Plain JavaScript modules, nothing to build |
| `bsgen2/web_replayer/` | The app's copy of BeatLeader's replayer and editor |
| `bsgen2/web_chroviewer/` | ChroViewer, with `scripts/chroviewer.patch` applied |
| `native/` | The placement rules in Rust |
| `installer/` | The Windows installer |
| `site/` | The download site |
| `tests/` | The tests |

## Tests

```bash
python -m pytest
```

## Build parts of it

- `python scripts/build_native.py` rebuilds the Rust rules. Without them the app uses a slower Python version.
- `sh installer/build.sh` builds the installer on Linux, with NSIS.
- `scripts/bundle_replayer.py` says how to update the preview and the editor, and `scripts/bundle_chroviewer.py` the other viewer.

## Branches

| Branch | |
|---|---|
| The default one | The app and the download site |
| [`blood`](https://github.com/TSFAlex1/bsgen-2/tree/blood) | The [experimental version](blood) |
| [`wiki`](https://github.com/TSFAlex1/bsgen-2/tree/wiki) | This wiki |

## Change this wiki

The pages are Markdown files in `pages/` on the `wiki` branch. After a change:

```bash
pip install markdown
python build.py
```

`python build.py --serve` shows it at `http://localhost:8000`.

Found a mistake? [Open an issue](https://github.com/TSFAlex1/bsgen-2/issues).

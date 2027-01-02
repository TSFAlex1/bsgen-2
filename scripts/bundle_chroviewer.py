"""Puts a build of ChroViewer into bsgen2/web_chroviewer, the app's other viewer.

    git clone https://github.com/Umbranoxio/chroviewer && cd chroviewer
    git checkout a353a9d4b828a15ef5f7174d85643936859dca29
    git apply path/to/bsgen-2/scripts/chroviewer.patch
    pnpm install --frozen-lockfile --ignore-scripts
    VITE_ENABLED_SOURCES=beatleader pnpm exec vp build -c bsgen/vite.config.ts
    python path/to/bsgen-2/scripts/bundle_chroviewer.py .

The patch builds the viewer without its server and lets a replay name the map it belongs to. The game's stages (67 MB) are left out: the app
gets each one from that same commit the first time it is needed (see bsgen2/relay.py).
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "bsgen2/web_chroviewer"


def main(repo):
    git = lambda *a: subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, check=True).stdout
    commit = git("rev-parse", "HEAD").strip()
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(repo / "dist-bsgen", OUT)
    for name in ("fonts", "hitsounds", "models", "textures", "favicon.ico", "beatleader.svg", "beatsaver.svg", "scoresaber.svg"):
        p = repo / "public" / name
        (shutil.copytree if p.is_dir() else shutil.copyfile)(p, OUT / name)
    for name in ("LICENSE", "ATTRIBUTIONS.md"):
        shutil.copyfile(repo / name, OUT / name)
    stages = {}
    for line in git("ls-tree", "-r", "HEAD", "public/environments").splitlines():
        meta, path = line.split("\t")
        stages[path.removeprefix("public/environments/")] = meta.split()[2]
    (OUT / "stages.json").write_text(json.dumps(dict(commit=commit, files=stages), indent=0))
    (OUT / "SOURCE.md").write_text(f"""ChroViewer, https://chroviewer.com

Built from https://github.com/Umbranoxio/chroviewer at commit {commit}, licensed GPL-2.0-only (see LICENSE; its pictures and models: ATTRIBUTIONS.md).
It was changed for BSGen 2 by scripts/chroviewer.patch (https://github.com/TSFAlex1/bsgen-2/blob/HEAD/scripts/chroviewer.patch), and scripts/bundle_chroviewer.py says how it was built.
It is a program of its own: the app only opens its page and tells it which map to show.
""")
    print(f"{sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file()) / 1e6:.1f} MB, {len(stages)} stage files known")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

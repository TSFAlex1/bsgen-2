"""Puts a build of BeatLeader's replayer into bsgen2/web_replayer.

    git clone https://github.com/BeatLeader/BeatLeader-Replayer && cd BeatLeader-Replayer
    (build it the way its Dockerfile does, with these packages as well: mp4-web, gif-web, webp-web; the result is site/build)
    python scripts/bundle_replayer.py path/to/BeatLeader-Replayer

Leaves out the editor, examples, pictures of the stages and other parts a preview never opens. Nothing is changed in the files it keeps.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "bsgen2/web_replayer"
SKIP = re.compile(r"(^|/)(editor[^/]*|examples|env-shots|flags|embed-test\.html|overlay-[^/]*|fixtures|fonts/card)(/|$)|pkg-editor|bsr_editor|oggenc|\.map$|onnx|ort-|\.br$")


def main(repo):
    build = repo / "site/build"
    commit = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    if OUT.exists():
        shutil.rmtree(OUT)
    left = 0
    for p in sorted(build.rglob("*")):
        rel = p.relative_to(build).as_posix()
        if not p.is_file():
            continue
        if SKIP.search(rel):
            left += p.stat().st_size
            continue
        q = OUT / rel
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, q)
    shutil.copyfile(repo / "LICENSE", OUT / "LICENSE")
    (OUT / "SOURCE.md").write_text(f"""BeatLeader's web replayer, https://replayer.beatleader.com

Built from https://github.com/BeatLeader/BeatLeader-Replayer at commit {commit}, licensed GPL-3.0-or-later (see LICENSE).
The code is unchanged. Files a preview doesn't need were left out by scripts/bundle_replayer.py, which also says how it was built.
""")
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"{size / 1e6:.1f} MB kept, {left / 1e6:.1f} MB left out")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

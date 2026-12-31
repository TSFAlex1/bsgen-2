#!/bin/sh
# Puts a build of BeatLeader's replayer into web_replayer.
#
#   git clone https://github.com/BeatLeader/BeatLeader-Replayer && cd BeatLeader-Replayer
#   (build it the way its Dockerfile does, with these packages as well: mp4-web, gif-web, webp-web; the result is site/build)
#   scripts/bundle_replayer.sh path/to/BeatLeader-Replayer
#
# Leaves out the editor, examples, pictures of the stages and other parts a preview never opens. Nothing is changed in the files it keeps.
set -eu
repo=$(cd "${1:?Say where BeatLeader-Replayer is}" && pwd)
out="$(cd "$(dirname "$0")/.." && pwd)/web_replayer"
skip='(^|/)(editor[^/]*|examples|env-shots|flags|embed-test\.html|overlay-[^/]*|fixtures|fonts/card)(/|$)|pkg-editor|bsr_editor|oggenc|\.map$|onnx|ort-|\.br$'
[ -f "$repo/site/build/index.html" ] || { echo "There is no build in $repo/site/build."; exit 1; }
commit=$(git -C "$repo" rev-parse HEAD)
rm -rf "$out"
mkdir -p "$out"
cd "$repo/site/build"
find . -type f | sed 's|^\./||' | grep -Ev "$skip" | while IFS= read -r f; do
  mkdir -p "$out/$(dirname "$f")"
  cp "$f" "$out/$f"
done
cp "$repo/LICENSE" "$out/LICENSE"
cat > "$out/SOURCE.md" <<END
BeatLeader's web replayer, https://replayer.beatleader.com

Built from https://github.com/BeatLeader/BeatLeader-Replayer at commit $commit, licensed GPL-3.0-or-later (see LICENSE).
The code is unchanged. Files a preview doesn't need were left out by scripts/bundle_replayer.sh, which also says how it was built.
END
du -sh "$out"

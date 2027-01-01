#!/bin/sh
# Builds the Windows installer on Linux: sh installer/build.sh [where to put it]. Needs nsis and curl.
# It only has to be built again when Python, getapp.py or setup.nsi change; the app itself always comes newest from GitHub.
set -e
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${1:-$here/../site/BSGen-2-Setup.exe}")
work=${WORK:-$(mktemp -d)}
tag=20261215
name=cpython-3.12.16+$tag-x86_64-pc-windows-msvc-install_only_stripped.tar.gz
sum=51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da
file="$work/python.tar.gz"
[ -f "$file" ] || curl -fL -o "$file" "https://github.com/astral-sh/python-build-standalone/releases/download/$tag/$(echo "$name" | sed 's/+/%2B/')"
echo "$sum  $file" | sha256sum -c -
rm -rf "$work/python"
tar -xzf "$file" -C "$work"
# what the app never uses: Tk and its windows, tests, header files
rm -rf "$work/python/tcl" "$work/python/include" "$work/python/Lib/tkinter" "$work/python/Lib/idlelib" "$work/python/Lib/turtledemo" "$work/python/Lib/test" "$work/python/DLLs/"_tkinter* "$work/python/DLLs/"tcl* "$work/python/DLLs/"tk*
makensis -V2 "-DOUT=$out" "-DPYTHON=$work/python" "-DICON=$here/bsgen2.ico" "-DGETAPP=$here/../bsgen2/getapp.py" "$here/setup.nsi"
ls -l "$out"

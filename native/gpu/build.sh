#!/bin/bash
# bash native/gpu/build.sh: the map model's step for Vulkan, for ARM (bsgen/arm64/_gpu.so). Another compiler and place for tests: CC=gcc bash native/gpu/build.sh out.so
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); out=$(realpath -m "${1:-$here/../../bsgen/arm64/_gpu.so}"); t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
for s in norm lin attend; do cat "$here/head.glsl" "$here/$s.comp" > "$t/$s.comp"; glslangValidator -V --target-env vulkan1.1 --quiet --vn "spv_$s" -o "$t/$s.h" "$t/$s.comp"; done
${CC:-aarch64-linux-gnu-gcc} -O2 -Wall -shared -fPIC -idirafter /usr/include -I"$t" -DVK_NO_PROTOTYPES -o "$out" "$here/steps.c" -ldl -lpthread
${STRIP:-true} "$out"

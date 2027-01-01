#!/bin/bash
# Builds proot (GPL-2.0, github.com/termux/proot) with talloc (LGPL-3.0) as one program for ARM that needs no libraries. Needs pip, gcc-aarch64-linux-gnu, gawk and make.
# source.tar.gz holds the source of both. Changed from Termux's: src/arch.h without the loader for 32-bit programs; talloc comes with a small replace.h instead of Samba's build system.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
tar xzf "$here/source.tar.gz" -C "$t"; python3 -m venv "$t/zig"; "$t/zig/bin/pip" install -q ziglang
printf '#!/bin/sh\nexec %s/zig/bin/python -m ziglang cc -target aarch64-linux-musl "$@"\n' "$t" > "$t/cc"; chmod +x "$t/cc"
cd "$t/talloc"; "$t/cc" -O2 -fno-sanitize=undefined -Wno-everything -I. -Iinc -c talloc.c -o talloc.o; "$t/zig/bin/python" -m ziglang ar rcs libtalloc.a talloc.o
cd "$t/proot/src"; cross="STRIP=aarch64-linux-gnu-strip OBJCOPY=aarch64-linux-gnu-objcopy OBJDUMP=aarch64-linux-gnu-objdump"
make loader/loader CC=aarch64-linux-gnu-gcc $cross
make proot CC="$t/cc" $cross CPPFLAGS="-D_FILE_OFFSET_BITS=64 -D_GNU_SOURCE -D_LARGEFILE64_SOURCE -Drlimit64=rlimit -DMSG_COPY=040000 -include $t/talloc/inc/more.h -I. -I$t/talloc/inc" \
    CFLAGS="-O2 -fno-sanitize=undefined -Wno-error" LDFLAGS="-static -L$t/talloc -ltalloc -Wl,-z,noexecstack"
aarch64-linux-gnu-strip -o "$here/libproot.so" proot; aarch64-linux-gnu-strip -o "$here/libloader.so" loader/loader

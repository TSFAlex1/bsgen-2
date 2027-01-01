#!/bin/bash
# Builds Mesa's open driver for Adreno chips (Turnip, MIT licence) for Android's own interface to them (KGSL), as an ordinary Linux library for ARM: bsgen/arm64/driver.xz
# Needs g++-aarch64-linux-gnu, ninja, bison, flex, glslang-tools, pkg-config and pip.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); t=${BSGEN2_BUILD:-$(mktemp -d)}; cd "$t"; v=26.3.2
[ -d mesa ] || { curl -fsSL -o mesa.tar.xz https://archive.ubuntu.com/ubuntu/pool/main/m/mesa/mesa_$v.orig.tar.xz; echo "a517285df253e605b5f5cb3ed600c2b2d44540e32ce46aa118d244bec89b103d  mesa.tar.xz" | sha256sum -c; mkdir mesa; tar xJf mesa.tar.xz -C mesa --strip-components=1; patch -d mesa -p1 < "$here/quest.patch"; }
mkdir -p sys; for p in zlib1g-dev zlib1g; do curl -fsSL -o $p.deb https://ports.ubuntu.com/ubuntu-ports/pool/main/z/zlib/${p}_1.3.dfsg-3.1ubuntu2.1_arm64.deb; dpkg-deb -x $p.deb sys; done
python3 -m venv py; py/bin/pip install -q "meson>=1.5" mako pyyaml packaging
printf '#!/bin/sh\nexport PKG_CONFIG_LIBDIR=%s/sys/usr/lib/aarch64-linux-gnu/pkgconfig PKG_CONFIG_SYSROOT_DIR=%s/sys PKG_CONFIG_PATH=\nexec pkg-config "$@"\n' "$t" "$t" > pc; chmod +x pc
cat > cross.ini <<I
[binaries]
c = 'aarch64-linux-gnu-gcc'
cpp = 'aarch64-linux-gnu-g++'
ar = 'aarch64-linux-gnu-gcc-ar'
strip = 'aarch64-linux-gnu-strip'
pkg-config = '$t/pc'
[host_machine]
system = 'linux'
cpu_family = 'aarch64'
cpu = 'aarch64'
endian = 'little'
[built-in options]
c_args = ['-I$t/sys/usr/include']
cpp_args = ['-I$t/sys/usr/include']
c_link_args = ['-L$t/sys/usr/lib/aarch64-linux-gnu']
cpp_link_args = ['-L$t/sys/usr/lib/aarch64-linux-gnu', '-static-libstdc++', '-static-libgcc']
I
off=""; for o in glx egl gbm gles1 gles2 llvm zstd expat xmlconfig spirv-tools display-info; do off="$off -D$o=disabled"; done
PATH="$t/py/bin:$PATH" meson setup out mesa --cross-file cross.ini --buildtype release -Dvulkan-drivers=freedreno -Dfreedreno-kmds=kgsl -Dplatforms= -Dgallium-drivers= -Dopengl=false -Dvideo-codecs= -Dvulkan-layers= -Dtools= -Dbuild-tests=false $off
PATH="$t/py/bin:$PATH" ninja -C out; aarch64-linux-gnu-strip -o driver out/src/freedreno/vulkan/libvulkan_freedreno.so; xz -9e -c driver > "$here/../../bsgen/arm64/driver.xz"

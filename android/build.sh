#!/bin/bash
# Builds the app for Quest headsets: bash android/build.sh out.apk. Runs on Ubuntu with javac, aapt, apksigner, zipalign and dalvik-exchange.
# BSGEN2_KEYSTORE is the file with the key that signs it and BSGEN2_KEYPASS its password. An update only installs over an app signed with the same key.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); out=$(realpath -m "$1"); cache=${BSGEN2_BUILD:-$here/build}; mkdir -p "$cache"; cd "$cache"
get() { [ -f "$1" ] && echo "$3  $1" | sha256sum -c --quiet 2>/dev/null && return; curl -fsSL -o "$1" "$2"; echo "$3  $1" | sha256sum -c --quiet; }
get base.tar.gz https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-arm64.tar.gz a91d5a93010193712d346d761372b7c9db6dfcf093893161c64ca107f05914f2
get python.tar.gz https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-aarch64-unknown-linux-gnu-install_only_stripped.tar.gz 377068f63325422b75679c9c1b3f9a73d5630ea545b289cfe4bc6b969dfd1c20
get android.jar https://repo1.maven.org/maven2/org/robolectric/android-all/14-robolectric-10818077/android-all-14-robolectric-10818077.jar 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977
rm -rf apk classes res assets gen; mkdir -p apk/lib/arm64-v8a classes assets gen; cp -r "$here/res" .
xz -dc "$here/../bsgen/arm64/driver.xz" > libvulkan_freedreno.so
python3 "$here/linux.py" base.tar.gz python.tar.gz assets/linux.bin "$here/../bsgen2/getapp.py" "$here/linux/boot.py" libvulkan_freedreno.so
cp "$here"/assets/* "$here/../bsgen2/web/icon.svg" "$here"/../bsgen2/web/fonts/{barlow-latin-400-normal,barlow-latin-600-normal,barlow-condensed-latin-600-normal}.woff2 assets/
mkdir -p res/mipmap-xxxhdpi; cp "$here/icon.png" res/mipmap-xxxhdpi/icon.png; cp "$here/icon.png" res/mipmap-xxxhdpi/logo.png; mkdir -p res/drawable-xxxhdpi; cp "$here/note.png" res/drawable-xxxhdpi/
cp "$here/proot/libproot.so" "$here/proot/libloader.so" apk/lib/arm64-v8a/
aapt package -f -M "$here/AndroidManifest.xml" -S res -A assets -I android.jar -J gen -0 bin -F app.apk
javac -nowarn -source 8 -target 8 -cp android.jar -d classes $(find "$here/src" gen -name '*.java') 2>&1 | grep -v "^Picked up\|^warning\|^Note\|^[0-9]* warning" || true
dalvik-exchange --dex --min-sdk-version=28 --output=apk/classes.dex classes 2>&1 | grep -v "^Picked up" || true
(cd apk && aapt add -0 dex ../app.apk classes.dex lib/arm64-v8a/libproot.so lib/arm64-v8a/libloader.so >/dev/null)
zipalign -f -p 4 app.apk aligned.apk
apksigner sign --ks "$BSGEN2_KEYSTORE" --ks-pass env:BSGEN2_KEYPASS --ks-key-alias bsgen2 --v1-signing-enabled false --v2-signing-enabled true --v3-signing-enabled true --v4-signing-enabled false --out "$out" aligned.apk
apksigner verify --print-certs "$out" 2>/dev/null | head -2; ls -l "$out"

#!/bin/sh
# Builds the app when its code changed, and starts it.
cd "$(dirname "$0")" || exit 1
export PATH="$PATH:$HOME/.blood/bin"
app=build/bsgen
if [ ! -x "$app" ] || [ -n "$(find src package.blood package.lock -newer "$app" 2>/dev/null | head -n 1)" ]; then
  if ! command -v blood >/dev/null 2>&1; then
    echo "Blood builds the app and isn't installed. Get it with:  curl -fsSL https://blood-lang.org/install.sh | sh"
    exit 1
  fi
  echo "Building the app. This happens at the first start and after an update."
  mkdir -p build
  blood build --release -o "$app.new" && mv -f "$app.new" "$app" || { rm -f "$app.new"; echo "The build stopped. The lines above say why."; [ -x "$app" ] || exit 1; echo "Going on with the last version that was built."; }
fi
exec "$app" "$@"

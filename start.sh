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
# With an NVIDIA card, the models run on it, with the PyTorch in .venv. Python only gets it; the app doesn't use Python.
if [ -z "$BSGEN_TORCH" ] && command -v nvidia-smi >/dev/null 2>&1; then
  card=$(nvidia-smi --query-gpu=name,compute_cap,driver_version --format=csv,noheader 2>/dev/null | head -n 1)
  if [ -n "$card" ] && [ "$(cat torch/ready.txt 2>/dev/null)" != "$card" ]; then
    echo "Setting up the graphics card: $card"
    if ! "$app" device; then
      # cards before the GTX 16 and RTX series need another build
      build=$(echo "$card" | awk -F', *' '{print ($2 < 7.5) ? "torch==2.14.1 cu126" : "torch==2.11.0 cu128"}')
      echo "Installing PyTorch, which runs the models on the graphics card (about 3 GB, only once)."
      { [ -x .venv/bin/python ] || python3 -m venv .venv; } && .venv/bin/python -m pip install --force-reinstall "${build% *}" --index-url "https://download.pytorch.org/whl/${build#* }"
      "$app" device || echo "The models run on the processor, which is many times slower. The lines above say why."
    fi
    # tried again when the driver or the card changes
    mkdir -p torch && echo "$card" > torch/ready.txt
  fi
fi
exec "$app" "$@"

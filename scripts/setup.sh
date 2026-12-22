#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

command -v node >/dev/null 2>&1 || { echo "[error] node not found in PATH" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "[error] python3 not found in PATH" >&2; exit 1; }
command -v ffmpeg >/dev/null 2>&1 || { echo "[error] ffmpeg not found in PATH" >&2; exit 1; }

if [ ! -d "$ROOT_DIR/node_modules/@napi-rs/canvas" ] || [ ! -d "$ROOT_DIR/node_modules/@resvg/resvg-js" ] || [ ! -d "$ROOT_DIR/node_modules/gsap" ]; then
  npm install --no-audit --no-fund
fi

if ! python3 -c "import PIL, numpy" >/dev/null 2>&1; then
  if command -v pip3 >/dev/null 2>&1; then
    pip3 install --quiet --break-system-packages pillow numpy 2>/dev/null || pip3 install --quiet pillow numpy 2>/dev/null || echo "[warn] Install pillow & numpy manually for scripts/ref_blueprint.py"
  else
    echo "[warn] pillow/numpy not found; install them to use scripts/ref_blueprint.py"
  fi
fi

echo "[ok] node: $(node -v) | python3: $(python3 --version) | ffmpeg ready"
echo "[ok] RigMotion AI ready at $ROOT_DIR"

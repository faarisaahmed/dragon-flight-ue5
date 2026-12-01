#!/bin/bash
# One-time setup for the music pipeline: venv, sample libraries, generated maps.
#   Tools/Music/setup.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/Data/Downloads/MusicTools/venv"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q -r "$ROOT/Tools/Music/requirements.txt"
fi
cd "$ROOT"
"$VENV/bin/python" -I Tools/Music/fetch_samples.py
"$VENV/bin/python" -I Tools/Music/build_libs.py          # VCSL/VSCO maps, Iowa slices, VocalSet slices
echo "setup done; render with Tools/Music/render_all.sh"

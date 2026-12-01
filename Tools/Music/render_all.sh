#!/bin/bash
# Re-render and re-check every music cue from source (see Tools/Music/README.md).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="$ROOT/Data/Downloads/MusicTools/venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "music venv missing: run Tools/Music/setup.sh first" >&2
  exit 1
fi
cd "$ROOT"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-2}" OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}"
exec "$PY" -I -u "$ROOT/Tools/Music/make.py" "$@"

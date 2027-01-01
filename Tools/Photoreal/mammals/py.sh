#!/bin/sh
# Runs this folder's numpy scripts on any Mac of the pass: bl.py --cmd /bin/sh Tools/Photoreal/mammals/py.sh script.py args [++ script.py args ...]
# uses _cache/birds_py (numba, numpy 2.2) and _cache/mammals/py (xatlas, fast_simplification); both for Python 3.10
H=$(cd "$(dirname "$0")" && pwd); C=$(cd "$H/../../../Data/Photoreal/_cache" && pwd)
[ -d "$C/mammals/py/xatlas" ] || ls "$C"/mammals/py/xatlas* >/dev/null 2>&1 || python3 -m pip install -q --no-cache-dir --no-deps --target "$C/mammals/py" xatlas==0.0.11 fast_simplification==0.2.0
export PYTHONWARNINGS=ignore PYTHONPATH="$C/birds_py:$C/mammals/py" NUMBA_CACHE_DIR="$C/mammals/nb"
run() { [ $# = 0 ] && return; s=$1; shift; python3 "$H/$s" "$@" || exit 1; }
a=""; for x in "$@"; do if [ "$x" = "++" ]; then run $a; a=""; else a="$a $x"; fi; done; run $a

#!/bin/sh
# view.sh <out prefix> <file> <studio args...>: a quiet studio run
o=$1; f=$2; shift 2
cd "$(dirname "$0")/../../.." && python3 Tools/Photoreal/bl.py Tools/Photoreal/studio.py -- --in $f --out $o "$@" 2>&1 | grep -E "^\[studio|^\[bl|Error|error" 

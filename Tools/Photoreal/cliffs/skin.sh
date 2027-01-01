#!/bin/bash
# All tiles of the rock skin built again, three to a process and two processes at a time: memory grows from tile to tile, and 60 in one process went over 19 GB.
#   bl.py --cmd bash Tools/Photoreal/cliffs/skin.sh
cd "$(dirname "$0")/../../.." || exit 1
ls Data/Photoreal/Cliffs/crust_*.glb | sed 's/.*\///; s/\.glb$//' | xargs -P 2 -n 3 python3 Tools/Photoreal/cliffs/crust.py build --only

#!/bin/bash
# recipe to part file, every heavy step through bl.py:  make.sh "id id" [size] [steps]   (steps as in maps.sh, plus a=assemble in Blender)
cd "$(dirname "$0")/../../.."; W=${3:-btehga}
[[ -n ${W//a/} ]] && { PR_TIMEOUT=14000 python3 Tools/Photoreal/bl.py --cmd bash Tools/Photoreal/heads/maps.sh "$1" ${2:-4096} ${W//a/} || exit 1; }
[[ $W == *a* ]] && { python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/heads/assemble.py -- ${1// /,} || exit 1; }
echo MAKE-DONE $1

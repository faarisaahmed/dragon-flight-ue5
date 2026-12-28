#!/bin/bash
# light 1024 preview loop, no queue slot: lite.sh "id id" out.png [steps bgq] [az] [dist] [dz] [size]
cd "$(dirname "$0")/../../.."; PY=Data/Photoreal/_cache/heads/venv/bin/python; T=Tools/Photoreal/heads; W=${3:-bgq}
for i in $1; do [[ $W == *b* ]] && { $PY $T/build.py $i 1024 || exit 1; }; [[ $W == *g* ]] && { $PY $T/groom.py $i || exit 1; }; done
[[ $W == *q* ]] && $PY $T/quick.py ${1// /,} $2 ${4:--30,15} ${5:-.75} ${6:--.03} ${7:-720x900}
echo LITE-DONE

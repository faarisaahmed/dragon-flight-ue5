#!/bin/bash
# numpy part for some people inside ONE queue slot (no Blender here):  bl.py --cmd bash maps.sh "id id" [size] [steps]
# steps: c=canonical scan maps  A=shared hair atlas  b=shape, mesh and head skin  t=teeth  e=eyes  h=hands and body  g=hair, beard, brows, lashes.   HEADS_WORK=1 writes to the try-out folder
cd "$(dirname "$0")/../../.."; PY=Data/Photoreal/_cache/heads/venv/bin/python; T=Tools/Photoreal/heads; S=${2:-4096}; W=${3:-btehg}
[[ $W == *c* ]] && { $PY $T/canon.py 4096 mills volk keller && $PY $T/canon2.py || exit 1; }
[[ $W == *A* ]] && { $PY $T/atlas.py || exit 1; }
for i in $1; do
  [[ $W == *b* ]] && { $PY $T/skin.py $i $S || exit 1; }
  [[ $W == *t* ]] && { $PY $T/teeth.py $i || exit 1; }
  [[ $W == *e* ]] && { $PY $T/eyes.py $i || exit 1; }
  [[ $W == *h* ]] && { $PY $T/body.py $i $S || exit 1; }
  [[ $W == *g* ]] && { $PY $T/groom.py $i || exit 1; }
  echo "MAPS $i"
done
echo MAPS-DONE $1

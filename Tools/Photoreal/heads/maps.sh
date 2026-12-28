#!/bin/bash
# numpy part for some people inside ONE queue slot (no Blender here):  bl.py --cmd bash maps.sh "id id" [size] [steps]
# steps: c=canonical scan maps  b=head build  h=hands/body maps  e=eye maps  g=groom
cd "$(dirname "$0")/../../.."; PY=Data/Photoreal/_cache/heads/venv/bin/python; T=Tools/Photoreal/heads; S=${2:-4096}; W=${3:-bhg}
[[ $W == *c* ]] && { $PY $T/canon.py 4096 mills volk keller || exit 1; }
for i in $1; do
  [[ $W == *b* ]] && { $PY $T/build.py $i $S && $PY $T/teeth.py $i || exit 1; }
  [[ $W == *h* ]] && { $PY $T/body.py $i $S || exit 1; }
  [[ $W == *e* ]] && { $PY $T/eyes.py $i || exit 1; }
  [[ $W == *g* ]] && { $PY $T/groom.py $i || exit 1; }
done
echo MAPS-DONE $1

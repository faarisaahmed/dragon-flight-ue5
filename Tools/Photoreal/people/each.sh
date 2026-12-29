#!/bin/bash
# a numpy step for several people inside one queue slot: bl.py --cmd bash each.sh script.py "id id" [args]
cd "$(dirname "$0")/../../.."; S=$1; I=$2; shift 2
for i in $I; do Data/Photoreal/_cache/outfits/venv/bin/python -B Tools/Photoreal/people/$S $i "$@" || echo "FAILED $i"; done
echo EACH-DONE

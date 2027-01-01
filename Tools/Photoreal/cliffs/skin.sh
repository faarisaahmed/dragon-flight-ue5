#!/bin/bash
# All tiles of the rock skin in the plan built again, three to a process and two processes at a time: memory grows from tile to tile, and 60 in one process went over 19 GB.
# Tiles newer than crust.py are kept (SKIN_ALL=1 builds them too), so a run that was cut off goes on where it stopped.
#   bl.py --cmd bash Tools/Photoreal/cliffs/skin.sh
cd "$(dirname "$0")/../../.." || exit 1
python3 - <<'E' | xargs -P 2 -n 3 python3 Tools/Photoreal/cliffs/crust.py build --only
import json, os
import numpy as np
K = "Data/Photoreal/Cliffs/"; t = os.path.getmtime("Tools/Photoreal/cliffs/crust.py")
for n in json.loads(str(np.load("Data/Photoreal/_cache/terrain/crust_plan.npz")["tiles"])):
    f = K + n + ".glb"
    if os.environ.get("SKIN_ALL") or not os.path.exists(f) or os.path.getmtime(f) < t:
        print(n)
E

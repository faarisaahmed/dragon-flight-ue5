"""Several looks in one Blender: bl.py stone_turf/r2/batch.py -- jobs.txt   (each line: the arguments of look.py)"""
import os
import runpy
import shlex
import sys
import time

H = os.path.dirname(os.path.abspath(__file__))
for line in open(sys.argv[sys.argv.index("--") + 1]).read().splitlines():
    if not line.strip() or line.startswith("#"):
        continue
    t = time.time()
    sys.modules.pop("studio", None)
    sys.argv = ["look.py", "--"] + shlex.split(line)
    try:
        runpy.run_path(os.path.join(H, "look.py"), run_name="look")
    except Exception as e:  # noqa: BLE001  (one bad file must not cost the others their slot)
        print("[batch] FAILED", line, repr(e), flush=True)
    print("[batch]", round(time.time() - t), "s", line[:90], flush=True)

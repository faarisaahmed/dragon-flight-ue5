"""Several Blender jobs of this folder in one queue slot. bl.py --cpu multi.py -- jobs.json      jobs.json: [["retopo.py", "--", in, out, ...], ...]"""
import json
import os
import runpy
import sys
import traceback

jobs = json.load(open(sys.argv[sys.argv.index("--") + 1]))
bad = 0
for j in jobs:
    p = j[0] if os.path.isabs(j[0]) else os.path.join(os.path.dirname(os.path.abspath(__file__)), j[0])
    sys.argv = ["blender", p] + j[1:]
    try:
        runpy.run_path(p, run_name="__main__")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        bad += 1
    print("[multi]", j[0], "done", flush=True)
if bad:
    raise SystemExit(f"{bad} jobs failed")

"""check.py for all our files in one Blender: bl.py --cpu stone_turf/r2/checkall.py -- [names]   -> one CHECK line each"""
import json
import os
import runpy
import sys

H = os.path.dirname(os.path.abspath(__file__))
PH = os.path.dirname(os.path.dirname(H))
ROOT = os.path.dirname(os.path.dirname(PH))
sys.path.insert(0, PH)
V = os.path.join(ROOT, "Data", "Photoreal", "Village")
names = (sys.argv + ["--"])[(sys.argv + ["--"]).index("--") + 1:]
names = [n for n in names if n != "--"]
names = names or sorted(json.load(open(os.path.join(V, "kit_stone_turf_stats.json"))))
for n in names:
    sys.modules.pop("studio", None)
    old = os.path.join(ROOT, "Data", "Village", n + ".glb")
    sys.argv = ["check.py", "--", os.path.join(V, n + ".glb")] + (["--old", old] if os.path.exists(old) else [])
    try:
        runpy.run_path(os.path.join(PH, "check.py"), run_name="__main__")
    except BaseException as e:  # noqa: BLE001
        print("CHECK FAILED", n, repr(e), flush=True)

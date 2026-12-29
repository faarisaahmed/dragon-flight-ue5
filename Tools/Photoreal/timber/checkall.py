"""check.py --old for every building of this kit, in one Blender session: bl.py --cpu Tools/Photoreal/timber/checkall.py -- [names]"""
import json
import os
import runpy
import sys
import traceback

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALL = "cottage_a cottage_b longhouse_a longhouse_b hallhouse_a hallhouse_b tall_a tall_b stilt_a stilt_b shed_a shed_b stickhall_a mew_a mew_b ropewalk_a".split()
V = os.path.join(H, "..", "..", "Data", "Photoreal", "Village")
bad = 0
for n in ALL:                                                          # every picture a file names must be there
    b = open(os.path.join(V, n + ".glb"), "rb").read(4 << 20)
    J = json.loads(b[20:20 + int.from_bytes(b[12:16], "little")])
    for i in J["images"]:
        if not os.path.exists(os.path.normpath(os.path.join(V, i["uri"]))):
            print("MISSING PICTURE", n, i["uri"]); bad += 1
print("missing pictures:", bad, flush=True)
for n in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []) or ALL:
    sys.argv = ["check.py", "--", f"Data/Photoreal/Village/{n}.glb", "--old", f"Data/Village/{n}.glb"]
    try:
        runpy.run_path(os.path.join(H, "check.py"), run_name="__main__")
    except Exception:  # noqa: BLE001
        print("CHECKFAIL", n)
        traceback.print_exc()

"""check.py --old for every building of this kit, in one Blender session: bl.py --cpu Tools/Photoreal/timber/checkall.py -- [names]"""
import os
import runpy
import sys
import traceback

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALL = "cottage_a cottage_b longhouse_a longhouse_b hallhouse_a hallhouse_b tall_a tall_b stilt_a stilt_b shed_a shed_b stickhall_a mew_a mew_b ropewalk_a".split()
for n in sys.argv[sys.argv.index("--") + 1:] or ALL:
    sys.argv = ["check.py", "--", f"Data/Photoreal/Village/{n}.glb", "--old", f"Data/Village/{n}.glb"]
    try:
        runpy.run_path(os.path.join(H, "check.py"), run_name="__main__")
    except Exception:  # noqa: BLE001
        print("CHECKFAIL", n)
        traceback.print_exc()

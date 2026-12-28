"""Runs the lines of a job file one after the other, also those added while it works; ends when none is left.
  bl.py --cmd python3 timber/work.py cpu.q        shell lines          bl.py timber/work.py -- gpu.q        lines of look.py arguments"""
import os
import runpy
import shlex
import subprocess
import sys
import time

H = os.path.dirname(os.path.abspath(__file__))
q = sys.argv[-1]


def take():
    L = open(q).read().splitlines()
    for i, l in enumerate(L):
        if l.strip() and not l.startswith("#"):
            L[i] = "# " + l
            open(q, "w").write("\n".join(L) + "\n")
            return l
    return None


try:
    import bpy  # noqa: F401
    blender = True
except ImportError:
    blender = False
while (l := take()):
    t = time.time()
    if blender:
        sys.modules.pop("studio", None)
        sys.argv = ["look.py", "--"] + shlex.split(l)
        try:
            runpy.run_path(os.path.join(H, "..", "stone_turf", "look.py"), run_name="look")
        except Exception as e:  # noqa: BLE001
            print("[work] FAILED", l, repr(e), flush=True)
    else:
        r = subprocess.run(l, shell=True).returncode
        if r:
            print("[work] FAILED", r, l, flush=True)
    print("[work]", round(time.time() - t), "s", l[:100], flush=True)

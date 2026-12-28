"""geo -> low -> paint -> finish for some people inside ONE queue slot (one Blender process, numpy steps as its children).

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/outfits/all.py -- <id>... [--pose idle:0,walk:8] [--steps glpfm] [--budget n]
"""
import os
import runpy
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PY = os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits", "venv", "bin", "python")
a = sys.argv[sys.argv.index("--") + 1:]


def opt(n, d):
    global a
    if n in a:
        i = a.index(n); v = a[i + 1]; a = a[:i] + a[i + 2:]
        return v
    return d


pose, steps, budget = opt("--pose", "idle:0"), opt("--steps", "glpfm"), opt("--budget", "49000")
env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")} | {"PYTHONWARNINGS": "ignore"}


def py(*c):
    r = subprocess.run([PY, "-B", *c], env=env, cwd=ROOT, capture_output=True, text=True)
    print(r.stdout, r.stderr[-3000:], flush=True)
    if r.returncode:
        raise RuntimeError(c[0])


def bl(script, *args):
    sys.argv = ["x", "--", *args]
    runpy.run_path(os.path.join(HERE, script), run_name="__main__")


for cid in a:
    t = time.time(); bad = ""
    try:
        if "g" in steps:
            py(os.path.join(HERE, "build.py"), "geo", cid)
        if "l" in steps:
            bl("low.py", cid, *(["--budget", budget] if budget else []))
        if "l" in steps or "r" in steps:
            py(os.path.join(HERE, "build.py"), "relayer", cid)
        if "p" in steps:
            py(os.path.join(HERE, "build.py"), "paint", cid)
        if "f" in steps:
            bl("finish.py", cid, "--pose", pose)
        if "m" in steps:
            py(os.path.join(HERE, "motion.py"), cid, os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits", "geo", cid + "_motion.png"))
    except Exception:
        traceback.print_exc(); bad = "FAILED "
    print(f"[all] {cid} {bad}{time.time() - t:.0f} s", flush=True)
print("ALL-DONE", flush=True)

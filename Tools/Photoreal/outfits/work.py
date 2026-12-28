"""Works through a list of my small jobs inside ONE cpu slot of the queue (so they need not wait one by one).

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/outfits/work.py -- <job folder> [minutes]
A job is a file <name>.job with one line: `py script.py args...` (numpy, in the venv) or `bl script.py args...` (this Blender). Output goes
to <name>.log, ending in [job] exit n. It leaves when nothing has come for 15 seconds or the time is up.
"""
import contextlib
import glob
import os
import runpy
import shlex
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PY = os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits", "venv", "bin", "python")
a = sys.argv[sys.argv.index("--") + 1:]
Q, end = a[0], time.time() + 60 * float(a[1] if len(a) > 1 else 40)
env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")} | {"PYTHONWARNINGS": "ignore", "PYTHONUNBUFFERED": "1"}
idle = time.time()
while time.time() < end and time.time() - idle < 15:
    js = sorted(glob.glob(os.path.join(Q, "*.job")), key=os.path.getmtime)
    if not js:
        time.sleep(1)
        continue
    j = js[0]
    c = shlex.split(open(j).read())
    os.rename(j, j[:-4] + ".running")
    t = time.time(); r = 0
    s = c[1] if os.path.isabs(c[1]) else os.path.join(HERE, c[1])
    with open(j[:-4] + ".log", "w", buffering=1) as f:
        if c[0] == "py":
            r = subprocess.run([PY, "-B", s, *c[2:]], env=env, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
        else:
            sys.argv = ["x", "--", *c[2:]]
            with contextlib.redirect_stdout(f):
                try:
                    runpy.run_path(s, run_name="__main__")
                except SystemExit:
                    pass
                except Exception:
                    traceback.print_exc(file=f); r = 1
        f.write(f"[job] exit {r}  {time.time() - t:.0f} s\n")
    os.remove(j[:-4] + ".running")
    idle = time.time()

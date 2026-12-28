"""Several steps in one Blender run and one queue slot: bl.py plants/chain.py -- far.py turf moor ++ @python3 far.py ++ scene.py turf12,moor12 --res 1280x720
A step that starts with @ is an ordinary command."""
import os, runpy, subprocess, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
a = sys.argv[sys.argv.index("--") + 1:]
steps, cur = [], []
for w in a + ["++"]:
    if w == "++":
        steps.append(cur); cur = []
    else:
        cur.append(w)
for s in [q for q in steps if q]:
    print("[chain]", " ".join(s)[:200], flush=True)
    if s[0].startswith("@"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        subprocess.run([s[0][1:]] + s[1:], cwd=HERE, env=env)
        continue
    sys.argv = [s[0], "--"] + s[1:]
    try:
        runpy.run_path(os.path.join(HERE, s[0]), run_name="__main__")
    except SystemExit:
        pass
    except Exception:  # noqa: BLE001
        traceback.print_exc()

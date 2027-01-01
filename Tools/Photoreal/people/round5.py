"""The fifth round in one job (Blender, cpu): one wait in the queue instead of six.

  [PR_PEOPLE_OUT=folder] [DEV=CPU] bl.py --cpu Tools/Photoreal/people/round5.py -- <id>[,<id>] drop,wool,tex,export,view,stance [list res samples out]
drop: folds (drop.py); wool: into mesh and maps (wool.py); tex: skin, hair, eyes (tex.py); export: FBX and GLB (export.py); view: pictures of the exported files (view.py);
measure: every frame against round four (skirt_check.py, cull.py --report); stance: the changed clips as FBX (stance_fbx.py)"""
import os
import runpy
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import bpy  # noqa: E402
import common as C  # noqa: E402

BLENDER = bpy.app.binary_path

a = sys.argv[sys.argv.index("--") + 1:]; ids = ",".join(C.full(c) for c in a[0].split(",")); t = time.time(); env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}


def blender(f, *args):
    sys.argv = ["blender", "--", *args]; runpy.run_path(os.path.join(HERE, f), run_name="__main__")


for s in a[1].split(","):
    if s == "drop":
        blender("drop.py", ids)
    elif s in ("wool", "tex"):
        subprocess.run([C.PY, "-W", "ignore", "-B", os.path.join(HERE, s + ".py"), ids], check=True, env=env)
    elif s == "export":
        blender("export.py", ids)
    elif s == "measure":                                                              # round four against now, every frame: skirt and legs; skin and cloth that come through
        for c in ids.split(","):
            subprocess.run([C.PY, "-W", "ignore", "-B", os.path.join(HERE, "skirt_check.py"), "game|" + os.path.join(C.CACHE, c + "_base.npz"), os.path.join(C.CACHE, c + "_c.npz"), c, os.path.join(C.CACHE, "round5_legs.json")], check=True, env=env)
        subprocess.run([C.PY, "-W", "ignore", "-B", os.path.join(HERE, "cull.py"), ids, "--report"], check=True, env=env)
    elif s == "stance":
        subprocess.run([BLENDER, "-b", "--python-exit-code", "1", "-P", os.path.join(HERE, "stance_fbx.py")], check=True, env=env)          # in a Blender of its own: opening the rig after the export has crashed
    elif s == "view":
        blender("view.py", *a[2:])
    print(f"[round5] {s} done, {time.time() - t:.0f} s", flush=True)
print("ROUND5-DONE", flush=True)

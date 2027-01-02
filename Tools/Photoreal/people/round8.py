"""The last round in one job (Blender): several steps, one wait in the queue.

  [PR_PEOPLE_OUT=trial folder] bl.py Tools/Photoreal/people/round8.py -- <id>[,<id>] worn,tex,export,camp [list out res samples] [--lods 0,1,2]
worn: creases, slack, dirt (worn.py); tex: skin (tex.py); export: FBX and GLB; camp: pictures of the exported files (camp.py). A trial folder gets copies of the maps it lacks."""
import os
import runpy
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402

a = sys.argv[sys.argv.index("--") + 1:]; lods = []
if "--lods" in a:
    i = a.index("--lods"); lods = a[i:i + 2]; del a[i:i + 2]
ids = [C.full(c) for c in a[0].split(",")]; t = time.time(); env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}; os.makedirs(C.TEX, exist_ok=True)
if C.OUT != C.SHIPPED:
    for f in os.listdir(os.path.join(C.SHIPPED, "textures")):
        if f.startswith((*ids, "hair_atlas", "OD_")) and not os.path.exists(os.path.join(C.TEX, f)):
            shutil.copy2(os.path.join(C.SHIPPED, "textures", f), os.path.join(C.TEX, f))
for s in a[1].split(","):
    if s in ("worn", "tex"):
        subprocess.run([C.PY, "-W", "ignore", "-B", os.path.join(HERE, s + ".py"), ",".join(ids)], check=True, env=env)
    elif s == "export":
        sys.argv = ["blender", "--", ",".join(ids), *lods]; runpy.run_path(os.path.join(HERE, "export.py"), run_name="__main__")
    elif s == "camp":
        sys.argv = ["blender", "--", *a[2:]]; runpy.run_path(os.path.join(HERE, "camp.py"), run_name="__main__")
    elif s == "ship":                                                                # a trial that was looked at goes in place, all at once
        new = [f for f in os.listdir(C.OUT) if f.startswith(tuple(ids)) and f.endswith((".fbx", ".glb"))]; tx = [f for f in os.listdir(C.TEX) if f.startswith(tuple(ids)) and ("_outfit_" in f or "_skin_" in f)]
        for a_, b_, l_ in ((C.OUT, C.SHIPPED, new), (C.TEX, os.path.join(C.SHIPPED, "textures"), tx)):
            for f in l_:
                shutil.copyfile(os.path.join(a_, f), os.path.join(b_, ".new_" + f))
        for b_, l_ in ((os.path.join(C.SHIPPED, "textures"), tx), (C.SHIPPED, new)):
            for f in l_:
                os.replace(os.path.join(b_, ".new_" + f), os.path.join(b_, f))
        print("[ship]", len(new), "files and", len(tx), "maps", flush=True)
    print(f"[round8] {s} done, {time.time() - t:.0f} s", flush=True)
print("ROUND8-DONE", flush=True)

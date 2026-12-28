"""Exports the skinned birds (assemble.py's job) and runs check.py's facts over every bird and fish in one Blender run, each against the file it replaces.

    python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/birds/checkall.py [-- fbx_job.json]
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if "--" in sys.argv:
    exec(compile(open(os.path.join(HERE, "assemble.py")).read(), os.path.join(HERE, "assemble.py"), "exec"), {"__name__": "assemble", "__file__": os.path.join(HERE, "assemble.py")})
import bpy  # noqa: E402,F401
src = open(os.path.join(os.path.dirname(HERE), "check.py")).read()
ns = {"__file__": os.path.join(os.path.dirname(HERE), "check.py"), "__name__": "check"}
exec(src[:src.index("a = sys.argv")], ns)
A, D = os.path.join(ROOT, "Data", "Photoreal", "Animals"), os.path.join(ROOT, "Data")
OLD = {"gyrfalcon_perched.glb": "Hunt/gyrfalcon_perched.glb", "SK_Gyrfalcon_LOD0.fbx": "Falcon/SK_Gyrfalcon_LOD0.fbx", "SK_Gyrfalcon_LOD1.fbx": "Falcon/SK_Gyrfalcon_LOD1.fbx", "herring_body.glb": "Wildlife/herring_body.glb"}
OLD.update({f"{b}_{p}.glb": f"Wildlife/{b}_{p}.glb" for b in ("gannet", "kittiwake") for p in ("body", "wing_l", "wing_r")})
from ship_names import STATIC, SKINNED  # noqa: E402

for f in [v[0] + ".glb" for v in STATIC.values()] + [f"SK_{v[0]}_LOD{i}.fbx" for v in SKINNED.values() for i in range(3)]:
    p = os.path.join(A, f)
    if not os.path.exists(p):
        print("CHECK missing", f)
        continue
    n, w = ns["facts"](p), []
    if f in OLD:
        o = ns["facts"](os.path.join(D, OLD[f]))
        w += [f"size {'xyz'[k]}: {o['max'][k] - o['min'][k]:.2f} -> {n['max'][k] - n['min'][k]:.2f}" for k in range(3) if abs((o["max"][k] - o["min"][k]) - (n["max"][k] - n["min"][k])) > 0.1 * (o["max"][k] - o["min"][k]) + 0.02]
        for b, v in o["bones"].items():
            q = n["bones"].get(b)
            if not q or q["parent"] != v["parent"] or max(abs(x - y) for x, y in zip(q["head"], v["head"])) > 0.003:
                w.append(f"bone {b}: {v} -> {q}")
        w += ["extra bone " + b for b in n["bones"] if b not in o["bones"]]
    # what stands or lies must touch the ground and never go through it; swimmers may (their origin is the water line), and what hangs or perches on a branch
    if f.endswith(".glb") and not any(k in f for k in ("swimming", "_body", "_wing_", "dried", "hero", "sea_eagle")):
        if n["min"][2] < -0.005:
            w.append(f"FAIL goes {-100 * n['min'][2]:.1f} cm below the ground")
        if n["min"][2] > 0.005:
            w.append(f"FAIL floats {100 * n['min'][2]:.1f} cm above the ground")
    big = 5000 if any(k in f for k in ("_body", "_wing_")) and "herring" not in f else 300000
    if n["tris"] > big or n["nan_verts"] or n["no_uv"] or n["degenerate_tris"] > 0.002 * n["tris"]:
        w.append("FAIL mesh")
    print("CHECK", f, "tris", n["tris"], "MB", n["MB"], "min", n["min"], "max", n["max"], "bones", len(n["bones"]), "nan", n["nan_verts"], "degenerate", n["degenerate_tris"], "nouv", n["no_uv"], n["materials"], len(n["textures"]), "| OLD:" if f in OLD else "", w, flush=True)

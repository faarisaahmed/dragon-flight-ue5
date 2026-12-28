"""Facts about exported game files, and whether a new file can stand in for an old one.

  python3 Tools/Photoreal/bl.py Tools/Photoreal/check.py -- new.glb [more...] [--old Data/Village/x.glb]
Prints JSON per file: tris, verts, bounds, materials, textures and sizes, UVs, loose or degenerate parts, bones. With --old it
adds the differences that would break the swap (bone names, parents and rest heads; size changed by more than 10 %).
"""
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio as S  # noqa: E402


def facts(path):
    S.reset()
    objs = S.load(path)
    d = {"file": path, "MB": round(os.path.getsize(path) / 1e6, 2), "tris": 0, "verts": 0, "meshes": 0, "no_uv": [], "degenerate_tris": 0, "nan_verts": 0, "slots_without_material": 0, "bones": {}}
    mats = set()
    for o in objs:
        if o.type == "ARMATURE":
            d["bones"] = {b.name: {"parent": b.parent.name if b.parent else None, "head": [round(v, 4) for v in (o.matrix_world @ b.head_local)]} for b in o.data.bones}
        if o.type != "MESH":
            continue
        me = o.data
        me.calc_loop_triangles()
        d["meshes"] += 1
        d["tris"] += len(me.loop_triangles)
        d["verts"] += len(me.vertices)
        if not me.uv_layers:
            d["no_uv"].append(o.name)
        ar = np.zeros(len(me.loop_triangles), "f4")
        me.loop_triangles.foreach_get("area", ar)
        d["degenerate_tris"] += int((ar < 1e-12).sum())
        co = np.zeros(len(me.vertices) * 3, "f4")
        me.vertices.foreach_get("co", co)
        d["nan_verts"] += int((~np.isfinite(co)).sum())
        if not me.materials:
            d["slots_without_material"] += 1
        mats |= {m.name for m in me.materials if m}
    lo, hi = S.bounds(objs)
    d["min"], d["max"] = [round(v, 3) for v in lo], [round(v, 3) for v in hi]
    d["materials"] = sorted(mats)
    d["textures"] = sorted(f"{i.name} {i.size[0]}x{i.size[1]}" for i in bpy.data.images if i.size[0])
    return d


a = sys.argv[sys.argv.index("--") + 1:]
old = None
if "--old" in a:
    i = a.index("--old")
    old = facts(a[i + 1])
    a = a[:i] + a[i + 2:]
for f in a:
    n = facts(f)
    if old:
        w = []
        for k in range(3):
            so, sn = old["max"][k] - old["min"][k], n["max"][k] - n["min"][k]
            if so > 0 and abs(sn - so) > 0.10 * so + 0.02:
                w.append(f"size {'xyz'[k]}: {so:.2f} -> {sn:.2f} m")
        for b, v in old["bones"].items():
            q = n["bones"].get(b)
            if not q:
                w.append(f"bone missing: {b}")
            elif q["parent"] != v["parent"]:
                w.append(f"bone parent differs: {b}")
            elif max(abs(x - y) for x, y in zip(q["head"], v["head"])) > 0.003:
                w.append(f"bone rest head moved: {b} {v['head']} -> {q['head']}")
        w += [f"extra bone: {b}" for b in n["bones"] if b not in old["bones"]] if old["bones"] else []
        n["swap_warnings"] = w
        n["old"] = {k: old[k] for k in ("tris", "MB", "min", "max", "materials")}
    if len(n["bones"]) > 0 and "--bones" not in sys.argv:
        n["bones"] = f"{len(n['bones'])} bones"
    print("CHECK " + json.dumps(n))

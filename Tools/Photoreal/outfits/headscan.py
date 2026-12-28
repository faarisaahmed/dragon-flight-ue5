"""Reads the finished bodies of the heads artist (People/parts/<id>_body.blend, read only) into numpy, so that hats, hoods and
scarves are fitted to the real skull and the triangle budget counts the real hair.

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/outfits/headscan.py [-- <id>...]      -> _cache/outfits/heads/<id>.npz
"""
import glob
import os
import sys

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
P = os.path.join(ROOT, "Data", "Photoreal", "People", "parts")
OUT = os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits", "heads")
os.makedirs(OUT, exist_ok=True)
a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
for f in sorted(glob.glob(os.path.join(P, "*_body.blend"))):
    cid = os.path.basename(f)[:-len("_body.blend")]
    if a and cid not in a:
        continue
    bpy.ops.wm.open_mainfile(filepath=f)
    d = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.name.startswith(cid):
            continue
        k = o.name[len(cid) + 1:]
        me = o.data
        me.calc_loop_triangles()
        x = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", x)
        F = np.empty(len(me.loop_triangles) * 3, "i4"); me.loop_triangles.foreach_get("vertices", F)
        d[k + ".x"], d[k + ".F"] = x.reshape(-1, 3), F.reshape(-1, 3)
        for g in o.vertex_groups:
            if g.name.startswith("hide_") or g.name == "under_cap":
                w = np.zeros(len(me.vertices), "f4")
                for v in me.vertices:
                    for q in v.groups:
                        if q.group == g.index:
                            w[v.index] = q.weight
                d[f"{k}.{g.name}"] = w
    np.savez_compressed(os.path.join(OUT, cid + ".npz"), **d)
    print("[headscan]", cid, {k[:-2]: len(v) for k, v in d.items() if k.endswith(".F")}, flush=True)

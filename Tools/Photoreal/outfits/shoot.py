"""Review pictures of the real deliverables: the finished body (its own shaders), the outfit with the shipped 4K maps + tiling detail maps, posed
with frames of the game's clips, in the shared studio.

  python3 Tools/Photoreal/bl.py Tools/Photoreal/outfits/shoot.py -- <list file> [res] [samples]
A line of the list: <id> <clip:frame> <light> <out name> <where> <dist> <az> <el> [lens]     where = full|head|chest|waist|feet|x,y,z
"""
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
argv = sys.argv; sys.argv = argv[:1]
import finish as F  # noqa: E402
import studio as S  # noqa: E402
from body import Body  # noqa: E402

a = argv[argv.index("--") + 1:]
res = tuple(map(int, (a[1] if len(a) > 1 else "900x1100").split("x"))); smp = int(a[2]) if len(a) > 2 else 48
REV = os.path.join(S.ROOT, "Data", "Photoreal", "_review", "outfits")
rows = [r.split() for r in open(a[0]) if r.strip() and not r.startswith("#")]
rows.sort(key=lambda r: (r[0], r[1], r[2]))
last = (None, None, None); rig = B = None; top = 1.8
for r in rows:
    cid, clip, light, name, where, dist, az, el = r[:8]
    cid = cid if "_" in cid else ("islander_" if cid in ("woman", "oldman", "gaelwoman") else "tiund_") + cid
    if cid != last[0]:
        S.reset(); S.cycles(res, smp); S.ground("turf")
        with bpy.data.libraries.load(os.path.join(F.CACHE, "dressed", cid + ".blend")) as (src, dst):
            dst.objects = src.objects
        for o in dst.objects:
            bpy.context.scene.collection.objects.link(o)
            if o.type == "ARMATURE":
                rig = o
        B = Body(cid); last = (cid, None, None)
    if clip != last[1]:
        c, _, f = clip.partition(":")
        F.pose(rig, B, c, int(f or 0))
        for o in bpy.data.objects:
            if o.type == "MESH" and o.data.shape_keys:
                for k in o.data.shape_keys.key_blocks:
                    if k.name.startswith("pose_"):
                        k.value = 1.0 if k.name == "pose_" + c else 0.0
        bpy.context.view_layer.update()
    if light != last[2]:
        S.world(light)
    last = (cid, clip, light)
    M = B.world(B.clip_loc(c, int(f or 0)))[:, :3, 3]
    P = lambda b: M[B.bi[b]]
    if where == "full":
        z1 = max(P("head")[2] + 0.22, 0.7); t = [P("pelvis")[0], P("pelvis")[1], z1 / 2 + 0.02]
    elif where in ("head", "chest", "waist", "feet"):
        t = {"head": P("head") + [0, -0.03, 0.04], "chest": 0.5 * (P("spine_03") + P("neck_01")) + [0, -0.06, 0], "waist": P("pelvis") + [0, -0.05, 0.06], "feet": 0.5 * (P("foot_l") + P("foot_r")) + [0, -0.04, 0.10]}[where]
    else:
        t = [float(v) for v in where.split(",")]
    S.camera(list(map(float, t)), float(dist), float(az), float(el), float(r[8]) if len(r) > 8 else 60)
    S.render(os.path.join(REV, name + ".png"))
print("[shoot] done", flush=True)

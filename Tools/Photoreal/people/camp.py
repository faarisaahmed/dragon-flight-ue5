"""Eighth look: exported people in the light of the hunters' camp (the dusk sky of pictures 6a and 6b and a fire 2.3 m before them) or in any light of the studio.

  [PR_PEOPLE_OUT=folder] bl.py Tools/Photoreal/people/camp.py -- <list file> <out dir> [res] [samples]

A line: <id> <clip:frame> <light: camp|overcast|sun|dusk> <name> <where as in view.py, or full> <dist> <az> <el> <lens> [lod] [gaze x,y,z | -]
The figure looks along -Y; gaze turns chest, neck and head to a point, as the scenes and the game do."""
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits"), os.path.join(os.path.dirname(HERE), "scenes"), os.path.dirname(HERE)]
import view as V  # noqa: E402
import studio as S  # noqa: E402
import common as C  # noqa: E402
from body import Body  # noqa: E402


def light(name):
    for o in [o for o in bpy.data.objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(o)
    if name != "camp":
        S.world(name); bpy.context.scene.view_settings.exposure = 0; return
    S.world("dusk", 60); sc = bpy.context.scene; bg = next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs["Strength"].default_value = .5; sc.view_settings.exposure = .45
    for z, r, e in ((.45, .22, 190.), (.95, .14, 110.)):
        l_ = bpy.data.lights.new("fire", "POINT"); l_.energy, l_.shadow_soft_size, l_.color = e, r, (1., .52, .20); o = bpy.data.objects.new("fire", l_); o.location = (.35, -2.3, z); sc.collection.objects.link(o)


def main(a):
    rows = [r.split() for r in open(a[0]) if r.strip() and not r.startswith("#")]; out = a[1]; res = tuple(map(int, (a[2] if len(a) > 2 else "700x900").split("x"))); smp = int(a[3]) if len(a) > 3 else 48
    import kit as K
    rows = sorted([[C.full(r[0]), *r[1:]] for r in rows], key=lambda r: (r[0], r[9] if len(r) > 9 else "0")); last = None
    for r in rows:
        cid, clip, li, name, where, dist, az, el, lens = r[:9]; lod = r[9] if len(r) > 9 else "0"; gz = np.array([float(v) for v in r[10].split(",")]) if len(r) > 10 and r[10] != "-" else None
        if last != (cid, lod):
            S.reset(); sc = S.cycles(res, smp); S.ground("turf"); sc.cycles.transparent_max_bounces = 64; V.KEEP.clear(); rig, ob = V.put(cid, int(lod[0]), "_b" if lod.endswith("b") else ""); B = Body(cid); last = (cid, lod)
        c, _, f = clip.partition(":"); F = K.Figure(B, c, int(f or 0), None, gz); V.pose(rig, F, "x", 0); bpy.context.view_layer.update(); V.bake(rig, ob, F, "x", 0); light(li); M = F.M[:, :3]
        P = lambda b: M[B.bi[b]][:, 3]  # noqa: E731
        hd = M[B.bi["head"]][:, :3] @ np.linalg.inv(B.rest[B.bi["head"]][:3, :3]); az, el = float(az), float(el)
        if where == "full":
            t = [P("pelvis")[0], P("pelvis")[1], max(P("head")[2] + .22, .7) / 2]
        elif where == "face":
            t = P("head") + hd @ np.array([0, -.06, .055]); v = hd @ np.array([0, -1., 0]); az += math.degrees(math.atan2(v[0], -v[1]))
        elif where in ("hand_l", "hand_r", "foot_l", "foot_r", "calf_l", "calf_r"):
            t = P(where) if "hand" not in where else .5 * (P(where) + P("middle_02_" + where[-1]))
        elif where == "up":
            t = .5 * (P("spine_02") + P("neck_01"))
        elif where == "legs":
            t = .5 * (P("calf_l") + P("calf_r"))
        else:
            t = [float(v) for v in where.split(",")]
        S.camera([float(v) for v in t], float(dist), az, el, float(lens)); S.render(os.path.join(out, name + ".png"))
    print("VIEW-DONE", flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])

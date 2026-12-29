"""Step 1 (Blender, cpu): body, face, hair (heads artist) and clothes (outfits artist) of a person as one list of pieces in numpy.

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/people/gather.py -- <id>[,<id>]      -> _cache/people/<id>_g.npz
A piece: x, F, N (per corner), uv, uv2 (metres on the cloth), col (which thread detail), W (53 bones), slot (index in SLOTS), sit/cower/kneel_tend offsets.
"""
import json
import os
import sys

import bmesh
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
argv = sys.argv; ids = argv[argv.index("--") + 1].split(","); sys.argv = argv[:1]
import common as C  # noqa: E402
import finish as FI  # noqa: E402
from body import Body  # noqa: E402

KEYS = ("sit", "cower", "kneel_tend")


def cut(me, test):
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if test(f)], context="FACES")
    bm.to_mesh(me); bm.free()


def read(o, bones):
    me = o.data
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    F, l, mi = np.empty(n * 3, "i4"), np.empty(n * 3, "i4"), np.empty(n, "i4")
    me.loop_triangles.foreach_get("vertices", F); me.loop_triangles.foreach_get("loops", l); me.loop_triangles.foreach_get("material_index", mi)
    x = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", x)
    N = np.empty(len(me.loops) * 3, "f4"); me.corner_normals.foreach_get("vector", N); N = N.reshape(-1, 3)[l].reshape(-1, 3, 3)

    def uv(i):
        if len(me.uv_layers) <= i:
            return np.zeros((n, 3, 2), "f4")
        u = np.empty(len(me.loops) * 2, "f4"); me.uv_layers[i].data.foreach_get("uv", u)
        return u.reshape(-1, 2)[l].reshape(-1, 3, 2)
    c = np.zeros((n, 3, 4), "f4")
    if "detail" in me.color_attributes:
        q = np.empty(len(me.loops) * 4, "f4"); me.color_attributes["detail"].data.foreach_get("color_srgb", q); c = q.reshape(-1, 4)[l].reshape(-1, 3, 4)
    W = np.zeros((len(x) // 3, len(bones)), "f4"); G = {}
    ix = {g.index: bones.index(g.name) for g in o.vertex_groups if g.name in bones}
    ex = {g.index: g.name for g in o.vertex_groups if g.name not in bones}
    for k in ex.values():
        G[k] = np.zeros(len(x) // 3, bool)
    for v in me.vertices:
        for g in v.groups:
            if g.group in ix:
                W[v.index, ix[g.group]] = g.weight
            elif g.group in ex:
                G[ex[g.group]][v.index] = g.weight > 0.5
    d = dict(x=x.reshape(-1, 3), F=F.reshape(-1, 3), N=N, uv=uv(0), uv2=uv(1), col=c, W=W, mi=mi, groups=G)
    ks = me.shape_keys.key_blocks if me.shape_keys else {}
    for k in KEYS:
        if "pose_" + k in ks:
            y = np.empty(len(x), "f4"); ks["pose_" + k].data.foreach_get("co", y); d[k] = y.reshape(-1, 3) - d["x"]
    if "part" in me.attributes:
        p = np.empty(len(me.polygons), "i4"); me.attributes["part"].data.foreach_get("value", p)
        pi = np.empty(n, "i4"); me.loop_triangles.foreach_get("polygon_index", pi); d["part"] = p[pi]; d["parts"] = o["parts"]
    return d


def run(cid):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(C.PARTS, cid + "_body.blend"))
    rig = bpy.data.objects["Armature"]
    bones = [b.name for b in rig.data.bones]
    B = Body(cid)
    names = [m["name"] for m in json.loads(str(np.load(os.path.join(FI.CACHE, "geo", cid + ".npz"))["meta"]))]
    hat = any(n in ("cap", "hood") or n.startswith(("nal", "kerchief")) for n in names)
    lim = json.load(open(os.path.join(FI.CACHE, "geo", cid + "_join.json")))
    hz, hy = float(B.H("head")[2]), float(B.H("head")[1])
    # normals are those of the whole parts: read before anything is cut away. Cutting works on face marks.
    out = {}
    for k in ("body", "eyes", "mouth", "brows", "lashes", "hair", "beard"):
        o = bpy.data.objects.get(f"{cid}_{k}")
        if not o:
            continue
        if k in ("hair", "beard"):
            y = lim["hair_behind_y"]
            if k == "hair" and hat and "cap" not in names:                  # under an iron cap it is pressed flat instead (mend.py)
                gi = o.vertex_groups["under_cap"].index
                plait = cid == "islander_woman"                                  # hers hangs out from under the scarf
                far = {v.index: any(g.group == gi and g.weight > 0.5 for g in v.groups) for v in o.data.vertices}
                zc = lim["hair_above_z"]
                cut(o.data, lambda f: all(far.get(v.index, False) for v in f.verts) or (zc is not None and min(v.co.z for v in f.verts) > zc)
                    or (y is not None and max(v.co.y for v in f.verts) > y and not (plait and max(v.co.z for v in f.verts) < hz - 0.005 and min(v.co.y for v in f.verts) > hy + 0.03 and max(abs(v.co.x) for v in f.verts) < 0.045)))
            zb = lim["beard_below_z"]
            if k == "beard" and zb is not None:
                cut(o.data, lambda f: max(v.co.z for v in f.verts) < zb)
            if k == "beard" or "cap" not in names:
                print("  ", k, "cards through the cloth:", FI.through(cid, o), flush=True)
        if len(o.data.polygons):
            out[k] = read(o, bones)
    with bpy.data.libraries.load(os.path.join(C.PARTS, cid + "_outfit.blend")) as (s, d):
        d.objects = [n for n in s.objects if "_outfit" in n]
    for o in d.objects:
        out["outfit" + (o.name[-1] if "_LOD" in o.name else "0")] = read(o, bones)
    P = {}
    for k, v in out.items():
        for q, a in v.items():
            if q == "groups":
                for g, m in a.items():
                    P[f"{k}.g.{g}"] = m
            else:
                P[f"{k}.{q}"] = np.array(a)
    P["bones"] = np.array(bones)
    np.savez_compressed(os.path.join(C.CACHE, cid + "_g.npz"), **P)
    print("[gather]", cid, {k: len(v["F"]) for k, v in out.items()}, flush=True)


for c in ids:
    run(c)

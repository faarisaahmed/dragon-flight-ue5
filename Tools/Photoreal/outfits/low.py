"""Step 5 (Blender, cpu): decimate every garment to its share of the budget, turn the hems in, and note normals and tangents.

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/outfits/low.py -- <id>... [--budget 55000]
"""
import json
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils.kdtree import KDTree

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
GEO = os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits", "geo")
a = sys.argv[sys.argv.index("--") + 1:]
BUDGET = int(a[a.index("--budget") + 1]) if "--budget" in a else 54000
if "--budget" in a:
    i = a.index("--budget"); a = a[:i] + a[i + 2:]
KEEP = dict(wrap=0.75, shoe=0.55, guard=0.6, cap=0.55, nal=0.45, under=0.3, hose=0.35, shift=0.35, sinker=0.7, float=0.55, belt=0.8, cord=0.62, lace=0.6, horn=0.6)   # share of a gear part's tris that survives

# A dressed person may have 90,000 triangles in LOD0 (README). What the finished body, face and hair leave for the clothes:
CAP = dict(islander_oldman=34600, tiund_hornman=37200, tiund_lagleader=34000, tiund_netthrower=36200, tiund_smokeman=44400, tiund_thrownetter=46300, tiund_watch=47800, islander_gaelwoman=50800, islander_woman=50000)
SLIM = dict(garter=0.5, shoe=0.36, cap=0.36, belt=0.55, cord=0.44, mcord=0.45, line=0.55, wrap=0.6, sinker=0.45, float=0.4, horn=0.4, knife=0.6, buckle=0.7, guard=0.45, nal=0.4, lace=0.45)


def mesh_of(name, x, F, uv):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(x)); me.vertices.foreach_set("co", x.astype("f4").ravel())
    me.loops.add(len(F) * 3); me.loops.foreach_set("vertex_index", F.astype("i4").ravel())
    me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, len(F) * 3, 3, dtype="i4"))
    u = me.uv_layers.new(name="atlas")
    u.data.foreach_set("uv", uv.astype("f4").ravel())
    me.update(calc_edges=True)
    return me


def read(me):
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    F = np.empty(n * 3, "i4"); me.loop_triangles.foreach_get("vertices", F)
    l = np.empty(n * 3, "i4"); me.loop_triangles.foreach_get("loops", l)
    uv = np.empty(len(me.loops) * 2, "f4"); me.uv_layers["atlas"].data.foreach_get("uv", uv)
    x = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", x)
    return x.reshape(-1, 3).astype(float), F.reshape(-1, 3), uv.reshape(-1, 2)[l].reshape(-1, 3, 2).astype(float)


def decimate(me, target, rim=None):
    o = bpy.data.objects.new("t", me)
    bpy.context.scene.collection.objects.link(o)
    n = len(me.polygons)
    if target < n:
        # chart borders are uv seams: mark them so they keep their shape
        m = o.modifiers.new("d", "DECIMATE"); m.ratio = target / n; m.use_collapse_triangulate = True
        if rim is not None:                       # hems keep their line
            g = o.vertex_groups.new(name="rim"); g.add(rim, 1.0, "REPLACE")
            m.vertex_group = "rim"; m.invert_vertex_group = True; m.vertex_group_factor = 0.6
    dg = bpy.context.evaluated_depsgraph_get()
    out = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    bpy.data.objects.remove(o)
    return out


def hem(x, F, uv, thick, depth=0.018, scale=1.0, rim=None):
    """Give open edges their thickness and turn 18 mm of cloth in. Returns the extra (x, F, uv, source vertex)."""
    e = np.concatenate([np.stack([F[:, k], F[:, (k + 1) % 3]], 1) for k in range(3)])
    fi = np.tile(np.arange(len(F)), 3); ck = np.repeat(np.arange(3), len(F))
    key = np.sort(e, 1); _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    b = cnt[inv.ravel()] == 1
    if rim is not None:                           # only true edges; where hidden cloth was cut away there is no hem
        kd = KDTree(len(rim))
        for k, p in enumerate(rim):
            kd.insert(p, k)
        kd.balance()
        ok = np.array([kd.find(p)[2] < 0.006 for p in x[np.unique(e[b])]]); al = np.zeros(len(x), bool); al[np.unique(e[b])[ok]] = True
        b &= al[e].all(1)
    e, fi, ck = e[b], fi[b], ck[b]
    if not len(e):
        return None
    fn = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]])
    vn = np.zeros_like(x)
    for k in range(3):
        np.add.at(vn, F[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    c, cu = x[F].mean(1), uv[F.shape[0] * 0 + np.arange(len(F))].mean(1)
    # inward direction per border vertex, in space and in texture
    ins, vs = np.zeros_like(x), np.zeros(len(x))
    ed = x[e[:, 1]] - x[e[:, 0]]
    ii = np.cross(vn[e[:, 0]], ed)
    ii /= np.maximum(np.linalg.norm(ii, axis=1, keepdims=True), 1e-12)
    for k in range(2):
        np.add.at(ins, e[:, k], ii); np.add.at(vs, e[:, k], 1)
    ins /= np.maximum(np.linalg.norm(ins, axis=1, keepdims=True), 1e-12)
    bv = np.unique(e)
    m = -np.ones(len(x), int); m[bv] = np.arange(len(bv))
    n = len(bv)
    r1 = x[bv] - vn[bv] * thick - ins[bv] * -0.0005
    r2 = x[bv] - vn[bv] * (thick + 0.0012) + ins[bv] * depth
    xn = np.concatenate([r1, r2])
    ua, ub = uv[fi, ck], uv[fi, (ck + 1) % 3]
    d = cu[fi] - 0.5 * (ua + ub)
    t = ub - ua
    t = t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    d = d - t * (d * t).sum(1, keepdims=True)
    d = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12) * scale
    A, B = e[:, 0], e[:, 1]
    N = len(x)
    a1, b1, a2, b2 = N + m[A], N + m[B], N + n + m[A], N + n + m[B]
    f = np.concatenate([np.stack([B, A, a1], 1), np.stack([B, a1, b1], 1), np.stack([b1, a1, a2], 1), np.stack([b1, a2, b2], 1)])
    t1, t2 = d * (thick * 0.8), d * (depth + thick)
    u = np.concatenate([np.stack([ub, ua, ua + t1], 1), np.stack([ub, ua + t1, ub + t1], 1), np.stack([ub + t1, ua + t1, ua + t2], 1), np.stack([ub + t1, ua + t2, ub + t2], 1)])
    return xn, f, u, np.concatenate([bv, bv])


def level(z, meta, info, lod, total=None, slim=0):
    """One level of detail: 0 = full, 1 = about a third, 2 = about a tenth (small fittings go, hems stay flat)."""
    f_ = (1.0, 0.33, 0.10)[lod]
    budget = total or BUDGET * f_
    KEEP = {**globals()["KEEP"], **({k: v * 0.86 ** (slim - 1) for k, v in SLIM.items()} if slim else {})}
    n = [len(z[f"{i}.F"]) for i in range(len(meta))]
    want, area = {}, {}
    gear = 0
    use = []
    for i, m in enumerate(meta):
        x, F = z[f"{i}.x"], z[f"{i}.F"]
        if m["ref"]:                    # cards: never decimated, thinned out instead
            keep = np.arange(len(F))
            if slim and m["name"].startswith("tuft"):
                keep = keep[(keep < m["ref"]) | ((keep - m["ref"]) // 4 % 4 != 0)]
            if lod == 1:
                keep = keep[(keep < m["ref"]) | ((keep - m["ref"]) // 4 % 3 == 0)] if m["name"].startswith("tuft") else keep[:0]
            if lod == 2 or not len(keep):
                continue
            z[f"{i}.keep{lod}"] = keep; gear += len(keep)
            use.append(i)
            continue
        if m["gear"]:
            size = np.ptp(x, axis=0).max()
            if lod == 2 and (size < 0.055 or any(k in m["name"] for k in ("rivet", "stitch", "knot", "_w", "lace", "thong", "loop", "tongue"))):
                continue
            r = next((v for k, v in KEEP.items() if m["name"].startswith(k)), 1.0) * (1.0, 0.36, 0.13)[lod]
            want[i] = max(int(n[i] * r), min(n[i], (24, 16, 10)[lod])); gear += want[i]
        else:
            ar = 0.5 * np.linalg.norm(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]), axis=1).sum()
            area[i] = ar * {"breeks": 0.55, "hood": 1.25, "sash": 1.3, "mask": 1.8, "kerchief": 1.4, "aventail": 1.0, "jerkin": 0.8}.get(m["name"], 1.0)
        use.append(i)
    left = max(budget - gear, budget * 0.35) * (0.91 if lod < 2 else 1.0)          # the rest is hems
    for i, ar in area.items():
        want[i] = min(n[i], int(left * ar / sum(area.values())))
    o = {k: [] for k in ("x", "F", "uv", "W", "part", "n", "t", "s", "bake", "drop")}
    off, rep = 0, {}
    for i in use:
        m = meta[i]
        x, F, uv = z[f"{i}.x"].astype(float), z[f"{i}.F"], z[f"{i}.at"]
        if m["ref"]:
            y, f, u = x, F[z[f"{i}.keep{lod}"]], uv[z[f"{i}.keep{lod}"]]
            bake = np.arange(len(f)) < m["ref"]
        else:
            rm = None
            if m["cloth"]:
                e_ = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
                q_, c_ = np.unique(e_, axis=0, return_counts=True)
                rm = np.unique(q_[c_ == 1]).tolist() if lod == 0 else None
            y, f, u = read(decimate(mesh_of("m", x, F, uv), want[i], rm))
            bake = np.ones(len(f), bool)
        if m["cloth"] and lod < 2:
            h = hem(y, f, u, m["thick"], 0.015, info["scale"] * m["dens"], z.get(f"{i}.rim"))
            if h:
                xn, fn, un, _b = h
                y = np.concatenate([y, xn]); f = np.concatenate([f, fn]); u = np.concatenate([u, un]); bake = np.r_[bake, np.zeros(len(fn), bool)]
        me = mesh_of("l", y, f, u)
        me.shade_smooth()
        if m["ref"]:
            me.normals_split_custom_set_from_vertices(z[f"{i}.vn"].tolist())
        me.calc_tangents(uvmap="atlas")
        nn, tt, ss = np.empty(len(me.loops) * 3, "f4"), np.empty(len(me.loops) * 3, "f4"), np.empty(len(me.loops), "f4")
        me.loops.foreach_get("normal", nn); me.loops.foreach_get("tangent", tt); me.loops.foreach_get("bitangent_sign", ss)
        kd = KDTree(len(x))
        for k, p in enumerate(x):
            kd.insert(p, k)
        kd.balance()
        Wh = z[f"{i}.W"]
        w = np.zeros((len(y), Wh.shape[1]), "f4")
        for k, p in enumerate(y):
            hs = kd.find_n(p, 3)
            q = np.array([1 / (d_ + 1e-4) for _, _, d_ in hs]); q /= q.sum()
            w[k] = (Wh[[j_ for _, j_, _ in hs]] * q[:, None]).sum(0)
        for k, v in dict(x=y, F=f + off, uv=u, W=w, part=np.full(len(f), i), n=nn.reshape(-1, 3, 3), t=tt.reshape(-1, 3, 3), s=ss.reshape(-1, 3), bake=bake, drop=bake if m["ref"] else np.zeros(len(f), bool)).items():
            o[k].append(v)
        off += len(y)
        k = m["name"].rstrip("0123456789").split("_")[0]
        rep[k] = rep.get(k, 0) + len(f)
        bpy.data.meshes.remove(me)
    return {k: np.concatenate(v) for k, v in o.items()}, rep


def run(cid):
    z = np.load(os.path.join(GEO, cid + ".npz"))
    z = {k: z[k] for k in z.files}
    meta, info = json.loads(str(z["meta"])), json.loads(str(z["info"]))
    out = {}
    for lod in range(3):
        d, rep = level(z, meta, info, lod)
        if lod == 0 and cid in CAP:
            aim = CAP[cid]
            for t_ in range(7):
                n_ = int((~d["drop"]).sum())
                if n_ <= CAP[cid]:
                    break
                d, rep = level(z, meta, info, 0, aim, slim=t_ + (1 if CAP[cid] < 45000 else 0))
                aim *= CAP[cid] / max(int((~d["drop"]).sum()), 1) * 0.995
        out.update(d if lod == 0 else {f"l{lod}_{k}": d[k] for k in ("x", "F", "uv", "W", "part", "n", "drop")})
        print("[low]", cid, "LOD", lod, len(d["F"]), "tris", rep if lod == 0 else "", flush=True)
    np.savez_compressed(os.path.join(GEO, cid + "_low.npz"), **out)


for c in a:
    run(c)

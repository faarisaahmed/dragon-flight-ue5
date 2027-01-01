"""Step 5 (Blender, cpu): the game files. One skinned mesh per LOD on the unchanged 53 bones, as FBX and GLB (pictures inside).

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/people/export.py -- <id>[,<id>] [--lods 0,1,2]      <id>_c.npz -> Data/Photoreal/People/
Export settings are those of Tools/People/build_people.py, plus the vertex colour.
"""
import json
import os
import sys

import bpy
import numpy as np
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
a = sys.argv[sys.argv.index("--") + 1:]
import common as C  # noqa: E402

LODS = [int(q) for q in a[a.index("--lods") + 1].split(",")] if "--lods" in a else [0, 1, 2]
KEYS = ("sit", "cower", "kneel_tend")
STAGE = os.environ.get("PR_PEOPLE_STAGE")                             # folder with newly painted outfit maps: they go in place in the same moment as the meshes
S = {n: i for i, n in enumerate(C.SLOTS)}


def slots(n, p):
    """uv and slot of every face in the joined atlas set."""
    uv, F = p["uv"].copy(), p["F"]
    s = np.zeros(len(F), int)
    if n == "body":
        mi = p["mi"]
        uv[..., 0] = uv[..., 0] * 0.5 + 0.5 * (mi == 1)[:, None]
        m = mi == 2                                                    # inside of the lips: a plain patch
        uv[m] = (p["uv"][m] % 1.0) * 0.02 + np.array([0.86, 0.61])
        s[:] = S["skin"]
    elif n == "mouth":                                                 # teeth, gums, tongue: corner of the skin atlas
        uv[..., 0] = 0.75 + 0.25 * uv[..., 0]; uv[..., 1] = 0.75 + 0.25 * uv[..., 1]
        s[:] = S["skin"]
    elif n == "eyes":
        s[:] = np.where(p["mi"] == 0, S["eyes"], S["cornea"])
    elif n == "outfit":
        s[:] = np.where(p["mi"] == 2, S["outfit_masked"], S["outfit"])
    else:
        s[:] = S[n]
    return uv, s


def islands(F, n):
    par = np.arange(n)
    while True:
        q = par.copy(); lo = q[F].min(1)
        for k in range(3):
            np.minimum.at(q, F[:, k], lo)
        q = q[q]
        if (q == par).all():
            return par
        par = q


def thin(p, share, seed=3):
    """Hair strips: a share of them, the others' place taken by widening (across the strip = along u)."""
    F, x = p["F"], p["x"].astype(float).copy()
    isl = islands(F, len(x))
    u, inv = np.unique(isl, return_inverse=True)
    ar = 0.5 * np.linalg.norm(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]), axis=1)
    A = np.bincount(inv[F[:, 0]], ar, len(u))
    rng = np.random.default_rng(seed)
    n = min(max(4, int(len(u) * share)), int((A > 0).sum()))
    pick = rng.choice(len(u), n, replace=False, p=A / A.sum())
    k = min(A.sum() / A[pick].sum(), 1 / share) ** 0.8
    on = np.zeros(len(u), bool); on[pick] = True
    # dP/du per vertex
    e1, e2 = x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]
    d1, d2 = p["uv"][:, 1] - p["uv"][:, 0], p["uv"][:, 2] - p["uv"][:, 0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    T = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / np.where(np.abs(det) < 1e-12, 1e-12, det)[:, None]
    ln = np.linalg.norm(T, axis=1, keepdims=True); T *= np.minimum(1, 6.0 / np.maximum(ln, 1e-9))
    acc, cn, uu = np.zeros_like(x), np.zeros(len(x)), np.zeros(len(x))
    for j in range(3):
        np.add.at(acc, F[:, j], T); np.add.at(cn, F[:, j], 1); uu[F[:, j]] = p["uv"][:, j, 0]
    acc /= np.maximum(cn, 1)[:, None]
    lo, hi = np.full(len(u), 9.0), np.full(len(u), -9.0)
    np.minimum.at(lo, inv, uu); np.maximum.at(hi, inv, uu)
    x += acc * ((uu - 0.5 * (lo + hi)[inv]) * (k - 1))[:, None]
    q = dict(p); q["x"] = x.astype("f4")
    return sub(q, on[inv[F[:, 0]]])


def sub(p, keep):
    q = {k: (v[keep] if k in ("F", "N", "uv", "uv2", "col", "mi", "part", "slot") else v) for k, v in p.items()}
    u, inv = np.unique(q["F"], return_inverse=True)
    q["F"] = inv.reshape(-1, 3).astype("i4")
    for k in ("x", "W", *KEYS):
        if k in q:
            q[k] = q[k][u]
    return q


def decimate(p, target):
    """Collapse with uv and slot kept; weights come back from the nearest old vertices; smooth normals."""
    n = len(p["F"])
    if target >= n:
        return p
    me = bpy.data.meshes.new("d")
    me.from_pydata(p["x"].tolist(), [], p["F"].tolist())
    for s in range(len(C.SLOTS)):
        me.materials.append(None)
    me.uv_layers.new(name="u").data.foreach_set("uv", p["uv"].astype("f4").ravel())
    if "uv2" in p:
        me.uv_layers.new(name="v").data.foreach_set("uv", p["uv2"].astype("f4").ravel())
    me.polygons.foreach_set("material_index", p["slot"].astype("i4"))
    o = bpy.data.objects.new("d", me); bpy.context.scene.collection.objects.link(o)
    m = o.modifiers.new("d", "DECIMATE"); m.ratio = target / n; m.use_collapse_triangulate = True
    if "wt" in p:
        g = o.vertex_groups.new(name="k")
        for w in np.unique(p["wt"]):
            g.add(np.nonzero(p["wt"] == w)[0].tolist(), float(w), "REPLACE")
        m.vertex_group = "k"; m.vertex_group_factor = 3.0
    e = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(o)
    e.shade_smooth(); e.calc_loop_triangles()
    k = len(e.loop_triangles)
    F, l, mi = np.empty(k * 3, "i4"), np.empty(k * 3, "i4"), np.empty(k, "i4")
    e.loop_triangles.foreach_get("vertices", F); e.loop_triangles.foreach_get("loops", l); e.loop_triangles.foreach_get("material_index", mi)
    x = np.empty(len(e.vertices) * 3, "f4"); e.vertices.foreach_get("co", x); x = x.reshape(-1, 3)
    u = np.empty(len(e.loops) * 2, "f4"); e.uv_layers[0].data.foreach_get("uv", u)
    N = np.empty(len(e.loops) * 3, "f4"); e.corner_normals.foreach_get("vector", N); more = {}
    if "uv2" in p:
        u2 = np.empty(len(e.loops) * 2, "f4"); e.uv_layers[1].data.foreach_get("uv", u2); more["uv2"] = u2.reshape(-1, 2)[l].reshape(-1, 3, 2); more["col"] = np.tile(p["col"][0, 0], (k, 3, 1))
    kd = KDTree(len(p["x"]))
    for i, v in enumerate(p["x"]):
        kd.insert(v, i)
    kd.balance()
    W = np.zeros((len(x), p["W"].shape[1]), "f4")
    # normals of the full mesh: the corner nearest in place and direction would need care at seams; the vertex mean is enough here
    vn = np.zeros((len(p["x"]), 3)); np.add.at(vn, p["F"].ravel(), p["N"].reshape(-1, 3))
    Nv = np.zeros((len(x), 3)); sh = {q: np.zeros((len(x), 3), "f4") for q in KEYS if q in p}
    for i, v in enumerate(x):
        t = 0
        for _, j, d in kd.find_n(v, 3):
            w = 1 / (d + 1e-4); W[i] += p["W"][j] * w; Nv[i] += vn[j] * w; t += w
            for q in sh:
                sh[q][i] += p[q][j] * w
        for q in sh:
            sh[q][i] /= t
    W /= W.sum(1, keepdims=True); Nv /= np.maximum(np.linalg.norm(Nv, axis=1, keepdims=True), 1e-9)
    F = F.reshape(-1, 3)
    return dict(x=x, F=F, N=Nv[F].astype("f4"), uv=u.reshape(-1, 2)[l].reshape(-1, 3, 2), slot=mi, W=W, **more, **sh)


def whole(p0, p, share):
    """A coarser level is made anew from the pattern (make.py). Where a sheet lost a piece there (the Gaelic woman's shawl is folded over at the pin, and the cut of
    the flat pattern failed on it), it is thinned from the full sheet instead."""
    nm = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(p0["parts"]))]; ar = lambda q, i: np.linalg.norm(np.cross(*(q["x"][q["F"][q["part"] == i]][:, k] - q["x"][q["F"][q["part"] == i]][:, 0] for k in (1, 2))), axis=1).sum() / 2
    for i, n in enumerate(nm):
        new = (n in p0.get("fresh", ()) or n in ("jerkin", "hood_patch") and "fresh" in p0) and (p["part"] == i).any()                 # a garment with real folds: its coarser levels are thinned from the full one, so that the folds stay
        if not new and (n not in SHEETS + SMALL or not (p0["part"] == i).any() or ar(p, i) > (0.85 if n in SHEETS else 0.01) * ar(p0, i)):
            continue
        a = sub(p, p["part"] != i); b = decimate(sub(p0, p0["part"] == i), max(44, int((p["part"] == i).sum() * 1.12)) if new else int((p0["part"] == i).sum() * share) if n in SHEETS else 44); o = len(a["x"]); print(f"   {n}: {ar(p, i):.3f} of {ar(p0, i):.3f} m2 left in the coarse level, thinned from the full one: {len(b['F'])} tris", flush=True)
        if n in ("hood_patch", "lag_tab"):                                     # the badge on the arm lies clear of the coarse sleeve
            v = np.zeros((len(b["x"]), 3)); np.add.at(v, b["F"].ravel(), b["N"].reshape(-1, 3)); b["x"] = (b["x"] + v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9) * (0.009 if n == "lag_tab" else 0.006) * (1 if share < 0.2 else 0.4)).astype("f4")
        q = dict(a); m = len(b["F"]); b["part"] = np.full(m, i, a["part"].dtype); b["mi"] = np.full(m, 0, a["mi"].dtype)
        for k in a:
            if k in b:
                q[k] = np.concatenate([a[k], b[k] + (o if k == "F" else 0)]).astype(a[k].dtype)
        p = q
    return p


SHEETS = ("coat", "tunic", "kirtle", "jerkin", "mail", "apron", "sash", "cape", "hood", "aventail", "cloak", "kerchief")
SMALL = ("sinker0", "sinker1", "sinker2", "sinker3", "sinker4", "spout", "sash_knot", "lag_tab")          # small, but one knows the man by them from afar: never left out


def pieces(cid, lod):
    P = np.load(os.path.join(C.CACHE, cid + "_c.npz"), allow_pickle=True)["P"].item()
    full = P["outfit"]
    if lod:
        P["outfit"] = P[f"outfit{lod}"]
    P.pop("outfit1", None); P.pop("outfit2", None)
    out = {}
    for n, p in P.items():
        p = dict(p)
        p["uv"], p["slot"] = slots(n, p)
        if lod and n == "outfit":
            g = dict(full); g["uv"], g["slot"] = slots(n, g); p = whole(g, p, (0, 0.36, 0.13)[lod])
        if lod and n in ("hair", "beard"):
            few = n == "hair" and len(p["F"]) < 3500                             # only the hair at the brow: thinned as hard as a head of hair it falls to single strands
            p = thin(p, (0, 0.42, 0.24 if few else 0.11)[lod])
            if lod == 2 and not few:
                p = decimate(p, max(60, int(len(p["F"]) * 0.5)))
        elif lod and n in ("brows", "lashes"):
            if lod == 2 and n == "lashes":
                continue
            p = thin(p, (0, 0.40, 0.10)[lod])
        elif lod and n == "eyes":
            p = decimate(sub(p, p["slot"] == S["eyes"]), (0, 700, 120)[lod])
        elif lod and n == "mouth":
            if lod == 2:
                continue
            p = decimate(p, 260)
        elif lod and n == "body":
            hand = np.abs(p["x"][p["F"]][..., 0]).max(1) > 0.28
            q = [decimate(sub(p, m), t) for m, t in ((hand, (0, 2600, 560)[lod]), (~hand, (0, 6000, 1300)[lod]))]
            o = len(q[0]["x"])
            p = {k: np.concatenate([q[0][k], q[1][k] + (o if k == "F" else 0)]) for k in q[0]}
        elif not lod and n == "body" and full.get("fresh"):                         # a third of the triangles in the hands, where nobody misses them, for the folds of the clothes (wool.py counts on it)
            hand = np.abs(p["x"][p["F"]][..., 0]).max(1) > 0.28; q = [decimate(sub(p, hand), int(hand.sum() * 0.68)), sub(p, ~hand)]; o = len(q[0]["x"])
            p = {k: np.concatenate([q[0][k], q[1][k] + (o if k == "F" else 0)]) for k in q[0]}
        out[n] = p
    if lod:
        under(cid, out, (0, 0.020, 0.032)[lod], (0, 0.004, 0.012)[lod])
    return out


OVER = ("kirtle", "coat", "tunic", "jerkin", "cloak", "cape")


WAIST = 0.98


def under(cid, out, near, need):
    """Thinned sheets cut the corners of what they lie on. Skin and shift are drawn in until they are below the garment over them (skin by `need`, the shift by a third of it), and the
    apron is lifted off the skirt. Hands, neck and head stay as they are."""
    o = out["outfit"]; pn = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(o["parts"]))]; lay = np.full(len(o["x"]), -1); lay[o["F"].ravel()] = np.repeat(o["part"], 3); of = lambda *n: [i for i, q in enumerate(pn) if q in n]
    FREE = [i for i, q in enumerate(np.load(os.path.join(C.CACHE, cid + "_c.npz"), allow_pickle=True)["bones"]) if str(q).startswith(("hand", "thumb", "index", "middle", "ring", "pinky", "neck", "head"))]
    a, b = np.meshgrid(np.arange(9) / 8, np.arange(9) / 8); k = a + b <= 1.0001; a, b = a[k], b[k]
    for n, sel, other, sign, gap in (("outfit", of("shift"), OVER, 1, need / 3), ("body", None, OVER, 1, need), ("body", None, ("shift",), 1, need / 3), ("outfit", of("coat", "tunic"), ("jerkin", "mail"), 1, need / 2), ("outfit", of("apron"), ("kirtle",), -1, need / 2)):
        if sel is not None and not sel:
            continue
        if not of(*other):
            continue
        T = o["x"][o["F"][np.isin(o["part"], of(*other))]].astype(float); fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); fn /= np.maximum(np.linalg.norm(fn, axis=1), 1e-12)[:, None]; c = (T[:, None, 0] * (1 - a - b)[None, :, None] + T[:, None, 1] * a[None, :, None] + T[:, None, 2] * b[None, :, None]).reshape(-1, 3); cn = np.repeat(fn, len(a), 0); t = KDTree(len(c))
        for i, q in enumerate(c.tolist()):
            t.insert(q, i)
        t.balance(); p = out[n]; x = p["x"].astype(float); w = np.unique(np.round(x, 5), axis=0, return_inverse=True)[1].reshape(-1); T1 = x[p["F"]]; f1 = np.cross(T1[:, 1] - T1[:, 0], T1[:, 2] - T1[:, 0]); vn = np.zeros((w.max() + 1, 3))
        for j in range(3):
            np.add.at(vn, w[p["F"][:, j]], f1)
        vn = (vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12))[w]; hit = [t.find_n(q, 12) for q in x.tolist()]; d = np.array([[r[2] for r in q] for q in hit]); i = np.array([[r[1] for r in q] for q in hit]); nn = cn[i]; h = ((x[:, None] - c[i]) * nn).sum(-1)
        ok = (d < near) & ((nn * vn[:, None]).sum(-1) > 0.3) & (d - np.abs(h) < 0.006); push = np.where(ok, sign * h + gap, 0).max(1).clip(0, near)
        if sel is not None:
            push = push * np.isin(lay, sel) * (1 if n != "outfit" or "jerkin" not in other or "kirtle" in other else x[:, 2] < WAIST)          # coat under jerkin: the tails only, the shoulders would open
        else:
            push = np.minimum(push, 0.018) * (p["W"][:, FREE].sum(1) < 0.25)
        g = np.zeros(w.max() + 1); np.maximum.at(g, w, push); p["x"] = (x - sign * vn * g[w][:, None]).astype(p["x"].dtype)


def build(cid, lod, rig, bones, mats):
    P = pieces(cid, lod)
    nm = f"{cid}_LOD{lod}"
    xs, Fs, Ns, us, u2, cs, Ws, sl = [], [], [], [], [], [], [], []
    sh = {k: [] for k in KEYS}; off = 0
    for n, p in P.items():
        m, k = len(p["F"]), len(p["x"])
        xs.append(p["x"]); Fs.append(p["F"] + off); Ns.append(p["N"]); us.append(p["uv"]); Ws.append(p["W"]); sl.append(p["slot"]); off += k
        u2.append(p["uv2"] if n == "outfit" else np.zeros((m, 3, 2), "f4")); cs.append(p["col"] if n == "outfit" else np.zeros((m, 3, 4), "f4"))
        for q in KEYS:
            sh[q].append(p[q] if n == "outfit" and q in p else np.zeros((k, 3), "f4"))
    x, F, N, W, sl = np.vstack(xs), np.vstack(Fs), np.vstack(Ns), np.vstack(Ws), np.concatenate(sl)
    me = bpy.data.meshes.new(nm)
    me.vertices.add(len(x)); me.vertices.foreach_set("co", x.astype("f4").ravel())
    me.loops.add(len(F) * 3); me.loops.foreach_set("vertex_index", F.astype("i4").ravel())
    me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, len(F) * 3, 3, dtype="i4"))
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.vstack(us).astype("f4").ravel())
    me.uv_layers.new(name="metric").data.foreach_set("uv", np.vstack(u2).astype("f4").ravel())
    have = [s for s in range(len(C.SLOTS)) if (sl == s).any()] if lod == 0 else mats["order"]
    if lod == 0:
        mats["order"] = have
    for s in have:
        me.materials.append(mats[s])
    me.polygons.foreach_set("material_index", np.array([have.index(s) for s in range(len(C.SLOTS)) if s in have] and [have.index(s) if s in have else 0 for s in range(len(C.SLOTS))])[sl].astype("i4"))
    me.update(calc_edges=True); me.shade_smooth()
    nl = N.reshape(-1, 3); me.normals_split_custom_set((nl / np.maximum(np.linalg.norm(nl, axis=1, keepdims=True), 1e-9)).tolist())
    c = np.vstack(cs).reshape(-1, 4).copy(); c[:, 3] = 1
    me.color_attributes.new("detail", "BYTE_COLOR", "CORNER").data.foreach_set("color_srgb", c.astype("f4").ravel())
    o = bpy.data.objects.new(nm, me); bpy.context.scene.collection.objects.link(o)
    i4 = np.argsort(-W, 1)[:, :4]; w4 = np.take_along_axis(W, i4, 1); w4[w4 < 0.004] = 0; w4 /= w4.sum(1, keepdims=True)
    for b, n in enumerate(bones):
        g = o.vertex_groups.new(name=n)
        r, q = np.nonzero((i4 == b) & (w4 > 0))
        for v, w in zip(r.tolist(), w4[r, q].tolist()):
            g.add([v], w, "REPLACE")
    o.parent = rig
    o.modifiers.new("Armature", "ARMATURE").object = rig
    if KEYS:
        o.shape_key_add(name="Basis")
    for k in KEYS:
        d = np.vstack(sh[k])
        if np.abs(d).max() > 1e-4:
            q = o.shape_key_add(name="pose_" + k, from_mix=False); q.data.foreach_set("co", (x + d).astype("f4").ravel()); q.value = 0
    return o, {n: len(p["F"]) for n, p in P.items()}


def image(cid, f, size, jpg):
    """A copy for the glb, at the LOD's size."""
    src = os.path.join(STAGE or C.TEX, f)
    d = os.path.join(C.CACHE, "emb"); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f"{f[:-4]}_{size[0]}.{'jpg' if jpg else 'png'}")
    if not os.path.exists(p) or os.path.getmtime(p) < os.path.getmtime(src):
        i = bpy.data.images.load(src); i.scale(*size); i.file_format = "JPEG" if jpg else "PNG"
        i.filepath_raw = p; i.save(quality=92) if jpg else i.save(); bpy.data.images.remove(i)
    return bpy.data.images.load(p, check_existing=True)


def material(cid, s, k):
    """Plain glTF materials; the FBX only needs the slot names. k: divisor of the map sizes."""
    n = C.SLOTS[s]; m = bpy.data.materials.new(f"{cid}_{n}"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]; L = nt.links.new
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"

    def tx(f, size, jpg, data=False):
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = image(cid, f, size, jpg); L(uv.outputs[0], t.inputs[0])
        if data:
            t.image.colorspace_settings.name = "Non-Color"
        return t
    m.use_backface_culling = n in ("skin", "eyes")
    if n in ("skin", "outfit", "outfit_masked"):
        f = "skin" if n == "skin" else "outfit"; sz = (4096 // k, (2048 if f == "skin" else 4096) // k)
        c = tx(f"{cid}_{f}_BaseColor.png", sz, n != "outfit_masked"); L(c.outputs[0], b.inputs["Base Color"])
        if n == "outfit_masked":
            g = nt.nodes.new("ShaderNodeMath"); g.operation = "GREATER_THAN"; g.inputs[1].default_value = 0.5; L(c.outputs[1], g.inputs[0]); L(g.outputs[0], b.inputs["Alpha"])
        r = tx(f"{cid}_{f}_ORM.png", (sz[0] // 2, sz[1] // 2), True, True); q = nt.nodes.new("ShaderNodeSeparateColor"); L(r.outputs[0], q.inputs[0]); L(q.outputs[1], b.inputs["Roughness"]); L(q.outputs[2], b.inputs["Metallic"])
        t = tx(f"{cid}_{f}_Normal.png", sz, True, True); u = nt.nodes.new("ShaderNodeNormalMap"); u.uv_map = "UVMap"; L(t.outputs[0], u.inputs[1]); L(u.outputs[0], b.inputs["Normal"])
        gr = bpy.data.node_groups.get("glTF Material Output")
        if not gr:
            gr = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree"); gr.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
        gn = nt.nodes.new("ShaderNodeGroup"); gn.node_tree = gr; L(q.outputs[0], gn.inputs[0])
    elif n == "eyes":
        c = tx(f"{cid}_eyes.png", (1024 // k,) * 2, True); L(c.outputs[0], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.12
    elif n == "cornea":
        b.inputs["Base Color"].default_value = (1, 1, 1, 1); b.inputs["Alpha"].default_value = 0.04; b.inputs["Roughness"].default_value = 0.03; m.surface_render_method = "BLENDED"
    else:
        c = tx(f"{cid}_{n}.png", (2048 // k, 1024 // k), False); L(c.outputs[0], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.55
        g = nt.nodes.new("ShaderNodeMath"); g.operation = "GREATER_THAN"; g.inputs[1].default_value = 0.35; L(c.outputs[1], g.inputs[0]); L(g.outputs[0], b.inputs["Alpha"])
    return m


def run(cid):
    global HEAD
    bpy.ops.wm.open_mainfile(filepath=os.path.join(C.PARTS, cid + "_body.blend"))
    rig = bpy.data.objects["Armature"]
    for o in list(bpy.data.objects):
        if o is not rig:
            bpy.data.objects.remove(o)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    for k in list(rig.keys()):
        del rig[k]
    rig.data.name = "Armature"
    bones = [b.name for b in rig.data.bones]; HEAD = bones.index("head")
    order = None; rep = {}; done = []
    for lod in LODS:
        k = (1, 4, 8)[lod]
        have = json.load(open(os.path.join(C.CACHE, cid + "_slots.json"))) if lod else None
        mats = {"order": have}
        P = np.load(os.path.join(C.CACHE, cid + "_c.npz"), allow_pickle=True)["P"].item()
        for s, n in enumerate(C.SLOTS):
            if n in P or n in ("skin", "outfit", "cornea") or (n == "outfit_masked" and (P["outfit"]["mi"] == 2).any()):
                m = material(cid, s, k); m.name = f"{cid}_{n}"; mats[s] = m
        o, r = build(cid, lod, rig, bones, mats)
        if lod == 0:
            json.dump(mats["order"], open(os.path.join(C.CACHE, cid + "_slots.json"), "w"))
        rep[lod] = r
        bpy.ops.object.select_all(action="DESELECT")
        rig.hide_set(False); rig.select_set(True); o.select_set(True); bpy.context.view_layer.objects.active = rig
        base = os.path.join(C.OUT, f".new_{cid}_LOD{lod}"); done.append(base)          # put in place at the end, all at once
        was = {i: i.filepath_raw for i in bpy.data.images if os.sep + "emb" + os.sep in i.filepath_raw}   # the FBX names the shipped maps
        for i, f in was.items():
            i.filepath_raw = os.path.join(C.TEX, os.path.basename(f).rsplit("_", 1)[0] + ".png"); assert os.path.exists(i.filepath_raw), i.filepath_raw
        bpy.ops.export_scene.fbx(filepath=base + ".fbx", use_selection=True, add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE", apply_scale_options="FBX_SCALE_UNITS",
                                 armature_nodetype="NULL", path_mode="RELATIVE", embed_textures=False, use_armature_deform_only=True, colors_type="LINEAR", use_mesh_modifiers=False)
        b = open(base + ".fbx", "rb").read(); rp = (os.path.realpath(C.ROOT) + "/").encode(); q = rp if rp in b else (C.ROOT + "/").encode(); q2 = b"./" * (len(q) // 2) + b"/" * (len(q) % 2)          # no absolute path of this machine in a shipped file (same length, the format counts bytes)
        open(base + ".fbx", "wb").write(b.replace(q, q2))
        for i, f in was.items():
            i.filepath_raw = f
        bpy.ops.export_scene.gltf(filepath=base + ".glb", use_selection=True, export_format="GLB", export_animations=False, export_skins=True, export_influence_nb=4, export_apply=False, export_yup=True,
                                  export_image_format="AUTO", export_morph=True, export_morph_normal=False, export_def_bones=False)
        print(f"[export] {cid} LOD{lod} {len(o.data.polygons)} tris {r} fbx {os.path.getsize(base + '.fbx') / 1e6:.1f} MB glb {os.path.getsize(base + '.glb') / 1e6:.1f} MB", flush=True)
        bpy.data.objects.remove(o)
        for m in list(bpy.data.materials):
            bpy.data.materials.remove(m)
    if STAGE:
        for k in ("BaseColor", "Normal", "ORM"):
            os.replace(os.path.join(STAGE, f"{cid}_outfit_{k}.png"), os.path.join(C.TEX, f"{cid}_outfit_{k}.png"))
    for base in done:
        for e in (".fbx", ".glb"):
            os.replace(base + e, base.replace(".new_", "") + e)
    json.dump(rep, open(os.path.join(C.CACHE, cid + "_tris.json"), "w"))


for c in a[0].split(","):
    run(c)

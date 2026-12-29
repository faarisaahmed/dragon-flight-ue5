"""Cleaned scan (npz V, F) -> game mesh with charts that follow the big forms (npz v, n, uv, f). bl.py --cpu retopo.py -- in.npz out.npz tris [--voxel m] [--margin px4k] [--band 0.14]
--voxel closes a scan that has holes or came in pieces. The band at the top of the texture is left empty."""
import sys

import bmesh
import bpy
import numpy as np

a = sys.argv[sys.argv.index("--") + 1:]
src, out, tris = a[0], a[1], int(a[2])
opt = {a[i]: float(a[i + 1]) for i in range(3, len(a), 2)}
z = np.load(src)
bpy.ops.wm.read_factory_settings(use_empty=True)


def mesh(V, F):
    me = bpy.data.meshes.new("m")
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(F.size)
    me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    return me


ob = bpy.data.objects.new("m", mesh(z["V"], z["F"]))
bpy.context.scene.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob
ob.select_set(True)
S = 100.0                                                        # work in centimetres: the voxel mesher dislikes tiny numbers
ob.data.transform(__import__("mathutils").Matrix.Scale(S, 4))
if "--voxel" in opt:
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    rest, seen = {}, set()                                        # ragged openings the filler leaves: a fan to the middle of each, else the mesher sees an empty shell
    for e in bm.edges:
        if e.is_boundary:
            for v in e.verts:
                rest.setdefault(v, []).append(e)
    for v0 in list(rest):
        if v0 in seen:
            continue
        group, todo = [], [v0]
        seen.add(v0)
        while todo:
            v = todo.pop()
            for e in rest[v]:
                group.append(e)
                w = e.other_vert(v)
                if w not in seen:
                    seen.add(w)
                    todo.append(w)
        group = list(dict.fromkeys(group))
        vs = {v for e in group for v in e.verts}
        c = bm.verts.new(sum((v.co for v in vs), __import__("mathutils").Vector()) / len(vs))
        for e in group:
            bm.faces.new((e.verts[1], e.verts[0], c))
        print("[retopo] capped an opening of", len(group), "edges", flush=True)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(ob.data)
    bm.free()
    m = ob.modifiers.new("r", "REMESH")
    m.mode, m.voxel_size, m.adaptivity = "VOXEL", opt["--voxel"] * S, 0
    bpy.ops.object.modifier_apply(modifier="r")
    if opt.get("--smooth"):
        m = ob.modifiers.new("s", "SMOOTH")
        m.factor, m.iterations = 0.5, int(opt["--smooth"])
        bpy.ops.object.modifier_apply(modifier="s")
    if "soft" in z:                                                # joints between scan and added parts: (x, y, z, r) with x, y, z in r's own squash
        g = ob.vertex_groups.new(name="soft")
        co = np.zeros(len(ob.data.vertices) * 3, np.float32)
        ob.data.vertices.foreach_get("co", co)
        c, r, sq = z["soft"][:3], z["soft"][3], z["soft"][4:7]
        d = np.linalg.norm((co.reshape(-1, 3) / S - c) * sq, axis=1) / r
        w = np.clip((1.0 - d) / 0.35, 0, 1)
        for i in range(1, 9):
            g.add(np.nonzero(np.ceil(w * 8) == i)[0].tolist(), i / 8, "REPLACE")
        m = ob.modifiers.new("j", "SMOOTH")
        m.factor, m.iterations, m.vertex_group = 0.5, 220, "soft"
        bpy.ops.object.modifier_apply(modifier="j")
    hv = np.zeros(len(ob.data.vertices) * 3, np.float32)
    ob.data.vertices.foreach_get("co", hv)
    print("[retopo] voxels", len(ob.data.polygons), flush=True)
n = sum(len(p.vertices) - 2 for p in ob.data.polygons)
if n > tris:
    m = ob.modifiers.new("d", "DECIMATE")
    m.ratio, m.use_collapse_triangulate = tris / n, True
    bpy.ops.object.modifier_apply(modifier="d")
me = ob.data
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.triangulate(bm, faces=bm.faces[:])
bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges[:])
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context="VERTS")
bm.to_mesh(me)
bm.free()
nv, nf = len(me.vertices), len(me.polygons)
V = np.zeros(nv * 3, np.float32)
me.vertices.foreach_get("co", V)
V = V.reshape(-1, 3).astype(float)
F = np.zeros(nf * 3, np.int32)
me.loops.foreach_get("vertex_index", F)
F = F.reshape(-1, 3)
E = np.zeros(len(me.edges) * 2, np.int32)
me.edges.foreach_get("vertices", E)
E = E.reshape(-1, 2)
fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
vn = np.zeros((nv, 3))
for i in range(3):
    np.add.at(vn, F[:, i], fn)


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-20)


vn = unit(vn)
s = vn.copy()
deg = np.bincount(E.ravel(), minlength=nv)[:, None]
for _ in range(int(opt.get("--blur", 24))):                       # normals of the big forms
    q = np.zeros_like(s)
    np.add.at(q, E[:, 0], s[E[:, 1]])
    np.add.at(q, E[:, 1], s[E[:, 0]])
    s = unit(s + q)
sn = unit(s[F].mean(1))
area = np.linalg.norm(fn, axis=1)
k = int(opt.get("--dirs", 10))
rng = np.random.default_rng(3)
cen = unit(rng.normal(size=(k, 3)))
for _ in range(40):
    l = (sn @ cen.T).argmax(1)
    for i in range(k):
        m = l == i
        if m.any():
            cen[i] = (sn[m] * area[m, None]).sum(0)
    cen = unit(cen)
# faces across edges
fe = {}
L2 = np.zeros(nf * 3, np.int32)
me.loops.foreach_get("edge_index", L2)
L2 = L2.reshape(-1, 3)
o = np.argsort(L2.ravel(), kind="stable")
eo, fo = L2.ravel()[o], np.repeat(np.arange(nf), 3)[o]
p = np.nonzero(eo[1:] == eo[:-1])[0]
A, B, ee = fo[p], fo[p + 1], eo[p]
sc = sn @ cen.T
for it in range(30):                                             # clean borders: prefer the neighbours' chart
    vote = np.zeros((nf, k))
    np.add.at(vote, (A, l[B]), 1)
    np.add.at(vote, (B, l[A]), 1)
    l = (sc * 2.0 + vote * 0.45).argmax(1)


def comps(l):
    lab = np.arange(nf)
    same = l[A] == l[B]
    a_, b_ = A[same], B[same]
    while True:
        m = np.minimum(lab[a_], lab[b_])
        new = lab.copy()
        np.minimum.at(new, a_, m)
        np.minimum.at(new, b_, m)
        new = new[new]
        if (new == lab).all():
            return lab
        lab = new


for _ in range(6):                                               # small patches join their largest neighbour
    c = comps(l)
    n_ = np.bincount(c, minlength=nf)
    small = n_[c] < int(opt.get("--least", nf / 400))
    d = c[A] != c[B]
    done = 0
    best = {}
    for x, y in zip(np.concatenate([A[d], B[d]]), np.concatenate([B[d], A[d]])):
        if small[x]:
            e = best.setdefault(c[x], {})
            e[c[y]] = e.get(c[y], 0) + 1
    if not best:
        break
    nl = l.copy()
    for cx, e in best.items():
        cy = max(e, key=lambda t: (n_[t] > n_[cx], e[t]))
        if n_[cy] >= n_[cx]:
            nl[c == cx] = l[c == cy][0]
            done += 1
    l = nl
    if not done:
        break
c = comps(l)
seam = np.zeros(len(me.edges), bool)
seam[ee[c[A] != c[B]]] = True
me.edges.foreach_set("use_seam", seam)
me.uv_layers.new(name="UVMap")
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.002)
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.average_islands_scale()
bpy.ops.uv.pack_islands(margin_method="FRACTION", margin=opt.get("--margin", 10) / 4096, rotate=True, shape_method="AABB" if nf > 150000 else "CONCAVE")
bpy.ops.object.mode_set(mode="OBJECT")
uv = np.zeros(nf * 6, np.float32)
me.uv_layers.active.data.foreach_get("uv", uv)
uv = uv.reshape(-1, 2).astype(float)
uv *= min(1.0, 0.998 / uv.max())                                  # the packer runs over the edge when there are thousands of crumbs
g = F.ravel()
key = np.concatenate([g[:, None], np.round(uv * 1e6).astype(np.int64)], 1)
_, i, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
np.savez(out, v=V[g[i]] / S, n=vn[g[i]], uv=uv[i], f=inv.reshape(-1, 3), w=g[i], **({"hv": hv.reshape(-1, 3) / S} if "--voxel" in opt else {}))
print("[retopo]", out, nf, "tris", len(i), "verts", len(np.unique(c)), "charts", "uv", uv.min(0), uv.max(0), flush=True)

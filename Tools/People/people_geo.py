"""
Geometry helpers for build_people.py (Blender 4.5, bpy + bmesh + numpy).

The garments are fitted to the MPFB body in its rest (A) pose in three ways:
  * shells:  body faces copied, pushed out along the normals, smoothed and kept at least a gap
             outside the body (and every earlier layer) - tunics, jerkins, trousers, shoes.
  * lofts:   rings stacked along an axis; each ring is the polar envelope (convex hull or
             max-radius) of the body/garment cloud in its plane, low-passed so cloth reads as
             cloth - skirts, hoods, caps, mail curtains, leg wraps, sleeves, belts, straps.
  * solids:  small rigid kit (sinkers, floats, horn, rivets) placed against the outer surface.
Skin weights come from the body's bone weights (k nearest, inverse distance, top 4).

The character faces -Y, +X is his left, Z up, metres (MPFB convention).
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

TAU = 2 * math.pi


# ---------------------------------------------------------------------------------------------
# mesh <-> numpy
# ---------------------------------------------------------------------------------------------
def mesh_co(me):
    a = np.empty(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def set_mesh_co(me, co):
    me.vertices.foreach_set("co", np.asarray(co, np.float64).ravel())
    me.update()


def mesh_normals(me):
    a = np.empty(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get("normal", a)
    return a.reshape(-1, 3)


def link(obj, coll=None):
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def new_obj(name, me):
    ob = bpy.data.objects.new(name, me)
    return link(ob)


def bvh_of(obj):
    me = obj.data
    co = mesh_co(me) @ np.array(obj.matrix_world.to_3x3()).T + np.array(obj.matrix_world.translation)
    return BVHTree.FromPolygons([tuple(c) for c in co], [tuple(p.vertices) for p in me.polygons])


def tri_count(obj):
    me = obj.data
    me.calc_loop_triangles()
    return len(me.loop_triangles)


# ---------------------------------------------------------------------------------------------
# the body snapshot
# ---------------------------------------------------------------------------------------------
class Body:
    """Rest-pose body: coordinates, normals, bone weights, KD tree, BVH and landmarks."""

    def __init__(self, body_obj, rig):
        self.obj = body_obj
        self.rig = rig
        me = body_obj.data
        self.co = mesh_co(me)
        self.no = mesh_normals(me)
        self.bones = [b.name for b in rig.data.bones]
        bidx = {n: i for i, n in enumerate(self.bones)}
        gmap = {g.index: bidx.get(g.name) for g in body_obj.vertex_groups}
        W = np.zeros((len(me.vertices), len(self.bones)), np.float32)
        for v in me.vertices:
            for g in v.groups:
                b = gmap.get(g.group)
                if b is not None:
                    W[v.index, b] += g.weight
        s = W.sum(1, keepdims=True)
        s[s == 0] = 1
        self.W = W / s
        self.dom = np.argmax(self.W, 1)
        self.bidx = bidx
        self.kd = KDTree(len(self.co))
        for i, c in enumerate(self.co):
            self.kd.insert(c, i)
        self.kd.balance()
        self.bvh = BVHTree.FromPolygons([tuple(c) for c in self.co], [tuple(p.vertices) for p in me.polygons])
        self.polys = [tuple(p.vertices) for p in me.polygons]
        # bones in rest, world space
        mw = rig.matrix_world
        self.head = {b.name: np.array(mw @ b.head_local) for b in rig.data.bones}
        self.tail = {b.name: np.array(mw @ b.tail_local) for b in rig.data.bones}
        self._landmarks()

    def in_bones(self, names):
        """Mask of vertices whose dominant bone is in names."""
        ids = [self.bidx[n] for n in names if n in self.bidx]
        return np.isin(self.dom, ids)

    def wsum(self, names):
        ids = [self.bidx[n] for n in names if n in self.bidx]
        return self.W[:, ids].sum(1)

    def _landmarks(self):
        co = self.co
        H, T = self.head, self.tail
        L = {}
        L["top"] = co[:, 2].max()
        L["height"] = L["top"] - co[:, 2].min()
        headm = self.in_bones(["head"])
        hc = co[headm]
        upper = hc[hc[:, 2] > H["head"][2] + 0.04]
        L["head_c"] = np.array([0.0, 0.5 * (upper[:, 1].min() + upper[:, 1].max()), 0.5 * (hc[:, 2].max() + H["head"][2])])
        front = hc[hc[:, 1] < np.percentile(hc[:, 1], 30)]
        mid = hc[np.abs(hc[:, 0]) < 0.012]
        L["nose_y"] = hc[:, 1].min()
        L["nose_z"] = hc[np.argmin(hc[:, 1]), 2]
        L["chin_z"] = mid[mid[:, 1] < L["head_c"][1] - 0.03][:, 2].min() if len(mid) else H["head"][2] - 0.02
        L["head_back_y"] = hc[:, 1].max()
        L["head_r"] = 0.5 * (hc[:, 0].max() - hc[:, 0].min())
        L["neck_z"] = H["neck_01"][2]
        L["head_z"] = H["head"][2]
        L["shoulder_z"] = max(T["clavicle_l"][2], H["upperarm_l"][2])
        L["chest_z"] = H["spine_03"][2]
        L["waist_z"] = H["spine_01"][2]
        L["pelvis_z"] = H["pelvis"][2]
        L["hip_z"] = H["thigh_l"][2]
        legs = co[self.in_bones(["thigh_l", "thigh_r"])]
        inner = legs[np.abs(legs[:, 0]) < 0.03]
        L["crotch_z"] = inner[:, 2].min() if len(inner) else H["thigh_l"][2] - 0.08
        L["knee_z"] = H["calf_l"][2]
        L["ankle_z"] = H["foot_l"][2]
        L["elbow_l"] = H["lowerarm_l"]
        L["wrist_l"] = H["hand_l"]
        self.L = L

    def weights_at(self, pts, k=8, restrict=None, power=2.0):
        """(n, bones) weights for arbitrary points: inverse-distance mix of the k nearest body
        vertices (optionally only vertices whose dominant bone is in `restrict`)."""
        pts = np.asarray(pts)
        out = np.zeros((len(pts), len(self.bones)), np.float32)
        if restrict is not None:
            m = self.in_bones(restrict)
            ids = np.nonzero(m)[0]
            kd = KDTree(len(ids))
            for j, i in enumerate(ids):
                kd.insert(self.co[i], int(i))
            kd.balance()
        else:
            kd = self.kd
        for n, p in enumerate(pts):
            hits = kd.find_n(Vector(p), k)
            if not hits:
                continue
            w = np.array([1.0 / max(d, 1e-4) ** power for (_, _, d) in hits])
            rows = self.W[[i for (_, i, _) in hits]]
            out[n] = (rows * w[:, None]).sum(0) / w.sum()
        return out


# ---------------------------------------------------------------------------------------------
# weights
# ---------------------------------------------------------------------------------------------
def limit_weights(W, top=4, floor=0.01):
    W = np.asarray(W, np.float32).copy()
    if W.shape[1] > top:
        idx = np.argsort(-W, 1)[:, top:]
        np.put_along_axis(W, idx, 0, 1)
    W[W < floor] = 0
    s = W.sum(1, keepdims=True)
    s[s == 0] = 1
    return W / s


def assign_weights(obj, W, bones):
    """Write a (nverts, bones) matrix as vertex groups (top 4, normalised)."""
    W = limit_weights(W)
    for g in list(obj.vertex_groups):
        obj.vertex_groups.remove(g)
    groups = {}
    nz = np.nonzero(W.any(0))[0]
    for b in nz:
        groups[b] = obj.vertex_groups.new(name=bones[b])
    for b in nz:
        col = W[:, b]
        idx = np.nonzero(col > 0)[0]
        g = groups[b]
        # group by equal weights is not worth it; add one by one (small meshes)
        for i in idx:
            g.add([int(i)], float(col[i]), "REPLACE")


def read_weights(obj, bones):
    bidx = {n: i for i, n in enumerate(bones)}
    gmap = {g.index: bidx.get(g.name) for g in obj.vertex_groups}
    W = np.zeros((len(obj.data.vertices), len(bones)), np.float32)
    for v in obj.data.vertices:
        for g in v.groups:
            b = gmap.get(g.group)
            if b is not None:
                W[v.index, b] += g.weight
    return W


def skin_from_body(obj, body, k=8, restrict=None, post=None):
    co = mesh_co(obj.data)
    W = body.weights_at(co, k=k, restrict=restrict)
    if post is not None:
        W = post(co, W)
    assign_weights(obj, W, body.bones)
    return W


def skin_rigid(obj, body, point=None, bone=None, k=12):
    """Every vertex gets the same weights: those of the body at `point`, or a single bone."""
    n = len(obj.data.vertices)
    if bone is not None:
        W = np.zeros((n, len(body.bones)), np.float32)
        W[:, body.bidx[bone]] = 1
    else:
        w = body.weights_at([point], k=k)[0]
        W = np.repeat(w[None], n, 0)
    assign_weights(obj, W, body.bones)


def bone_mix(body, W, bone, amount):
    """Blend rows of W toward a single bone (amount 0..1 per row)."""
    t = np.zeros_like(W)
    t[:, body.bidx[bone]] = 1
    a = np.asarray(amount, np.float32)[:, None]
    return W * (1 - a) + t * a


# ---------------------------------------------------------------------------------------------
# rings and lofts
# ---------------------------------------------------------------------------------------------
def _hull2d(P):
    """Monotone-chain convex hull of 2D points, CCW."""
    P = np.unique(np.round(P, 5), axis=0)
    if len(P) < 3:
        return P
    P = P[np.lexsort((P[:, 1], P[:, 0]))]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in P:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(tuple(p))
    for p in P[::-1]:
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(tuple(p))
    return np.array(lower[:-1] + upper[:-1])


def _ray_hull(hull, angles):
    """Distance from the origin to a convex polygon (containing the origin) along each angle."""
    out = np.zeros(len(angles))
    a = hull
    b = np.roll(hull, -1, 0)
    for k, t in enumerate(angles):
        d = np.array([math.cos(t), math.sin(t)])
        best = 0.0
        e = b - a
        den = d[0] * e[:, 1] - d[1] * e[:, 0]
        ok = np.abs(den) > 1e-12
        s = np.where(ok, (a[:, 0] * e[:, 1] - a[:, 1] * e[:, 0]) / np.where(ok, den, 1), -1)
        u = np.where(ok, (a[:, 0] * d[1] - a[:, 1] * d[0]) / np.where(ok, den, 1), -1)
        hit = ok & (s > 0) & (u >= -1e-9) & (u <= 1 + 1e-9)
        if hit.any():
            best = s[hit].max()
        out[k] = best
    return out


def lowpass(r, keep):
    F = np.fft.rfft(r)
    F[keep + 1:] = 0
    return np.fft.irfft(F, len(r))


def polar_radius(P2, n, mode="hull", window=None, keep=8, start=-math.pi / 2):
    """Polar envelope radius r(theta_k) of 2D points P2 around the origin.
    theta_k = start + TAU k / n (default start: -90 deg)."""
    ang = start + TAU * np.arange(n) / n
    if len(P2) < 3:
        return np.full(n, 0.05), ang
    if mode == "hull":
        r = _ray_hull(_hull2d(P2), ang)
    else:
        th = np.arctan2(P2[:, 1], P2[:, 0])
        rr = np.hypot(P2[:, 0], P2[:, 1])
        w = window or (TAU / n * 1.5)
        r = np.zeros(n)
        for k, t in enumerate(ang):
            d = np.abs((th - t + math.pi) % TAU - math.pi)
            m = d < w
            r[k] = rr[m].max() if m.any() else 0
        # fill gaps
        good = r > 0
        if good.sum() >= 2 and not good.all():
            idx = np.arange(n)
            r[~good] = np.interp(idx[~good], np.concatenate([idx[good] - n, idx[good], idx[good] + n]),
                                 np.tile(r[good], 3))
    raw = r.copy()
    if keep is not None:
        for _ in range(3):
            r = lowpass(np.maximum(r, raw), keep)
    return r, ang


def plane_basis(axis):
    """(e1, e2) spanning the plane with normal `axis`. For a near-vertical axis e1 ~ +X (his
    left) and e2 ~ -Y (his front), so theta = +90 deg faces forward and the -90 deg seam is at
    the back. Otherwise e1 is horizontal."""
    a = np.asarray(axis, np.float64)
    a = a / np.linalg.norm(a)
    if abs(a[2]) > 0.5:
        x = np.array([1.0, 0, 0])
        e1 = x - a * (a @ x)
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(e1, a) * (1 if a[2] > 0 else -1)
        return e1, e2
    e1 = np.cross([0, 0, 1.0], a)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(a, e1)
    return e1, e2


def orient_outward(ob, axis_pts=None):
    """Flip all faces if most face normals point toward the loft axis (or toward the centroid)."""
    me = ob.data
    me.update()
    c = mesh_co(me).mean(0)
    s = 0.0
    for p in me.polygons:
        s += np.dot(np.array(p.normal), np.array(p.center) - c) * p.area
    if s < 0:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:], flip_multires=False)
        bm.to_mesh(me)
        bm.free()
        me.update()
    return ob


def ray_radius(bvh, center, angs, e1, e2, max_r=0.35):
    """Distance from `center` to the outer surface along each in-plane direction (rays cast
    from max_r outside back toward the centre). Misses are NaN."""
    out = np.full(len(angs), np.nan)
    c = Vector(center)
    for k, a in enumerate(angs):
        d = Vector(np.cos(a) * e1 + np.sin(a) * e2)
        # from outside inward: the first hit is the outer skin (not the mouth cavity)
        o = c + d * max_r
        hit = bvh.ray_cast(o, -d, max_r)
        if hit[0] is not None:
            out[k] = (hit[0] - c).length
    return out


def fill_periodic(r):
    good = ~np.isnan(r)
    if good.all() or good.sum() < 2:
        return np.nan_to_num(r, nan=0.0)
    n = len(r)
    idx = np.arange(n)
    gi = idx[good]
    r = r.copy()
    r[~good] = np.interp(idx[~good], np.concatenate([gi - n, gi, gi + n]), np.tile(r[good], 3))
    return r


def envelope_ring(cloud, center, axis, n, slab, mode="hull", keep=8, ease=0.0, ease_fn=None,
                  min_r=0.0, e1e2=None, start=-math.pi / 2):
    """One ring: the polar envelope of `cloud` points within +-slab of the plane through
    `center` with normal `axis`, pushed out by `ease` (or ease_fn(theta))."""
    c = np.asarray(center, np.float64)
    ax = np.asarray(axis, np.float64)
    ax = ax / np.linalg.norm(ax)
    e1, e2 = e1e2 if e1e2 is not None else plane_basis(ax)
    d = cloud - c
    h = d @ ax
    m = np.abs(h) < slab
    P = np.stack([d[m] @ e1, d[m] @ e2], 1)
    r, ang = polar_radius(P, n, mode=mode, keep=keep, start=start)
    r = np.maximum(r, min_r)
    if ease_fn is not None:
        r = r + ease_fn(ang)
    else:
        r = r + ease
    pts = c + np.cos(ang)[:, None] * e1 * r[:, None] + np.sin(ang)[:, None] * e2 * r[:, None]
    return pts, ang, r


def smooth_rings(rings, passes=2, amount=0.5):
    """Smooth ring radii between neighbouring rings (along the loft), keeping the ends."""
    R = np.array(rings)
    for _ in range(passes):
        R[1:-1] = R[1:-1] * (1 - amount) + 0.5 * amount * (R[:-2] + R[2:])
    return list(R)


def loft(name, rings, closed=True, cap_end=False, u_norm=False, v_scale=1.0):
    """Quad mesh through a list of rings (each (n,3)). UV 'atlas' is metric (u = arc length,
    v = mean distance along the loft); UV 'detail' is the same, or u normalised to 0..1 round
    the ring when u_norm (for helix textures). Returns the object."""
    R = [np.asarray(r, np.float64) for r in rings]
    nr, n = len(R), len(R[0])
    bm = bmesh.new()
    verts = [[bm.verts.new(tuple(p)) for p in r] for r in R]
    bm.verts.ensure_lookup_table()
    # metric coordinates
    ncols = n + 1 if closed else n
    seg = []
    for r in R:
        rr = np.vstack([r, r[:1]]) if closed else r
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rr, axis=0), axis=1))])
        seg.append(s)
    vlen = [0.0]
    for i in range(1, nr):
        vlen.append(vlen[-1] + float(np.mean(np.linalg.norm(R[i] - R[i - 1], axis=1))))
    uv_a = bm.loops.layers.uv.new("atlas")
    uv_d = bm.loops.layers.uv.new("detail")
    for i in range(nr - 1):
        for j in range(ncols - 1):
            jn = (j + 1) % n
            f = bm.faces.new((verts[i][j], verts[i][jn], verts[i + 1][jn], verts[i + 1][j]))
            corners = ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))
            for loop, (ii, jj) in zip(f.loops, corners):
                u = 0.5 * (seg[ii][jj] + seg[min(ii, nr - 1)][jj])
                v = vlen[ii] * v_scale
                loop[uv_a].uv = (seg[ii][jj], vlen[ii])
                loop[uv_d].uv = ((jj / (ncols - 1)) if u_norm else u, v)
    if cap_end:
        last = verts[-1]
        f = bm.faces.new(last[::-1])
        c = R[-1].mean(0)
        for loop in f.loops:
            p = np.array(loop.vert.co) - c
            loop[uv_a].uv = (p[0] + 5, p[1] + 5)
            loop[uv_d].uv = (p[0], p[1])
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    ob = new_obj(name, me)
    return ob


def tube(name, path, radius, sides=8, closed_path=False, twist=0.0):
    """A tube along a polyline (cord, strap edge, horn). radius: float or per-point array."""
    P = np.asarray(path, np.float64)
    rad = np.broadcast_to(np.asarray(radius, np.float64), (len(P),))
    rings = []
    prev_n = None
    for i, p in enumerate(P):
        if closed_path:
            t = P[(i + 1) % len(P)] - P[i - 1]
        else:
            t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
        t = t / (np.linalg.norm(t) + 1e-12)
        if prev_n is None:
            a = np.array([0, 0, 1.0]) if abs(t[2]) < 0.9 else np.array([1.0, 0, 0])
            nrm = np.cross(t, a)
        else:
            nrm = prev_n - t * (prev_n @ t)
        nrm /= np.linalg.norm(nrm) + 1e-12
        prev_n = nrm
        b = np.cross(t, nrm)
        ang = TAU * np.arange(sides) / sides + twist * i
        rings.append(p + rad[i] * (np.cos(ang)[:, None] * nrm + np.sin(ang)[:, None] * b))
    if closed_path:
        rings.append(rings[0])
    return loft(name, rings, closed=True, u_norm=True)


# ---------------------------------------------------------------------------------------------
# shells from the body
# ---------------------------------------------------------------------------------------------
def shell(name, body, face_mask, offset, smooth=8, factor=0.5, layers=(), gap=None, vert_offset=None):
    """Copy the body faces in face_mask, push them out along the normals by `offset` (or the
    per-body-vertex vert_offset), then alternate smoothing with pushing back out so the shell
    stays >= offset from the body and >= gap from each BVH in layers."""
    bm = bmesh.new()
    bm.from_mesh(body.obj.data)
    # drop the body's raw deform weights: they index the body's vertex groups, not ours
    for dl in list(bm.verts.layers.deform.values()):
        bm.verts.layers.deform.remove(dl)
    bm.faces.ensure_lookup_table()
    kill = [f for f in bm.faces if not face_mask[f.index]]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.verts.ensure_lookup_table()
    # remember the body vertex each shell vertex came from (index order is kept by from_mesh)
    src = np.array([v.index for v in bm.verts])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    # the body UV becomes 'atlas'; add 'detail' = same
    if me.uv_layers:
        me.uv_layers[0].name = "atlas"
        me.uv_layers.new(name="detail")
    for g in list(me.attributes):
        pass
    ob = new_obj(name, me)
    co = mesh_co(me)
    no = mesh_normals(me)
    off = offset if vert_offset is None else vert_offset
    off = np.broadcast_to(np.asarray(off, np.float64), (len(co),)).copy() if np.ndim(off) == 0 else np.asarray(off)
    co = co + no * off[:, None]
    set_mesh_co(me, co)
    relax_and_push(ob, body, off, smooth=smooth, factor=factor, layers=layers, gap=gap)
    smooth_boundaries(ob, iterations=12)
    push_out(ob, [(body.bvh, None)], off)
    for (bvh, g) in layers:
        push_out(ob, [(bvh, None)], g if g is not None else (gap or 0.006), maxdist=0.2)
    snap_strays(ob, body, off, limit=0.09)
    return ob


def snap_strays(ob, body, off, limit=0.09):
    """Any vertex further than `limit` beyond its offset from the body is a push-out accident:
    put it back at the offset above the nearest body point."""
    me = ob.data
    co = mesh_co(me)
    off = np.broadcast_to(np.asarray(off, np.float64), (len(co),))
    n = 0
    for i in range(len(co)):
        hit = body.bvh.find_nearest(Vector(co[i]), 2.0)
        if hit[0] is None:
            continue
        if hit[3] > off[i] + limit:
            co[i] = np.array(hit[0]) + np.array(hit[1]) * (off[i] + 0.01)
            n += 1
    if n:
        set_mesh_co(me, co)
        print(f"[people]   {ob.name}: {n} stray vertices snapped back")
    return n


def smooth_boundaries(ob, iterations=10, amount=0.5):
    """1D Laplacian along open edges: turns the staircase left by a face-selection cut (necklines,
    cuffs, hems) into a smooth curve."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bverts = [v for v in bm.verts if v.is_boundary]
    nb = {}
    for v in bverts:
        nb[v] = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
    for _ in range(iterations):
        new = {}
        for v, ns in nb.items():
            if len(ns) == 2:
                avg = (ns[0].co + ns[1].co) * 0.5
                new[v] = v.co.lerp(avg, amount)
        for v, c in new.items():
            v.co = c
    bm.to_mesh(me)
    bm.free()
    me.update()


def relax_and_push(ob, body, off, smooth=8, factor=0.5, layers=(), gap=None, pin_boundary=False):
    me = ob.data
    off = np.broadcast_to(np.asarray(off, np.float64), (len(me.vertices),))
    for it in range(smooth):
        bm = bmesh.new()
        bm.from_mesh(me)
        vs = [v for v in bm.verts if not (pin_boundary and v.is_boundary)]
        bmesh.ops.smooth_vert(bm, verts=vs, factor=factor, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.to_mesh(me)
        bm.free()
        push_out(ob, [(body.bvh, None)], off)
        for (bvh, g) in layers:
            push_out(ob, [(bvh, None)], g if g is not None else (gap or 0.006), maxdist=0.2)
    me.update()


def push_out(ob, layers, gap, maxdist=0.12, mask=None, max_step=0.04):
    """Move every vertex that is closer than `gap` in front of (or behind) the nearest surface
    of each BVH to `gap` in front of it, along that surface's normal."""
    me = ob.data
    co = mesh_co(me)
    g = np.broadcast_to(np.asarray(gap, np.float64), (len(co),))
    for (bvh, _) in layers:
        for i in range(len(co)):
            if mask is not None and not mask[i]:
                continue
            hit = bvh.find_nearest(Vector(co[i]), maxdist)
            if hit[0] is None:
                continue
            loc, nrm = np.array(hit[0]), np.array(hit[1])
            d = (co[i] - loc) @ nrm
            if d < g[i]:
                # clamped: a thin rim's sideways normal must not fling a vertex across the body
                co[i] = co[i] + nrm * min(g[i] - d, max_step)
    set_mesh_co(me, co)


def face_mask_from_verts(body, vmask, all_verts=True):
    m = np.zeros(len(body.polys), bool)
    for i, p in enumerate(body.polys):
        sel = vmask[list(p)]
        m[i] = sel.all() if all_verts else sel.any()
    return m


# ---------------------------------------------------------------------------------------------
# modifiers / cleanup
# ---------------------------------------------------------------------------------------------
def apply_mods(ob):
    """Bake every modifier except Armature modifiers into the mesh; Armature modifiers are kept
    (switched off while evaluating, so no pose is baked in) - a decimated LOD stays skinned."""
    arms = [(m.name, m.object, m.use_deform_preserve_volume) for m in ob.modifiers if m.type == "ARMATURE"]
    for m in ob.modifiers:
        if m.type == "ARMATURE":
            m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    for name, obj, pv in arms:
        m = ob.modifiers.new(name, "ARMATURE")
        m.object = obj
        m.use_deform_preserve_volume = pv
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return ob


def solidify(ob, thickness, rim_only=False, offset=-1.0):
    """Solidify, then pull back any vertex the even-offset threw further than ~2x the thickness
    from the original surface (spikes at boundary corners)."""
    before = bvh_of(ob)
    _solidify(ob, thickness, rim_only, offset)
    me = ob.data
    co = mesh_co(me)
    lim = abs(thickness) * 2.0 + 0.004
    n = 0
    for i in range(len(co)):
        hit = before.find_nearest(Vector(co[i]), 5.0)
        if hit[0] is not None and hit[3] > lim:
            co[i] = np.array(hit[0]) - np.array(hit[1]) * abs(thickness) * (0.5 if offset < 0 else -0.5)
            n += 1
    if n:
        set_mesh_co(me, co)
        print(f"[people]   {ob.name}: {n} solidify spikes pulled back")
    return ob


def _solidify(ob, thickness, rim_only=False, offset=-1.0):
    m = ob.modifiers.new("solid", "SOLIDIFY")
    m.thickness = thickness
    m.offset = offset
    m.use_rim = True
    m.use_rim_only = rim_only
    m.use_even_offset = True
    m.use_quality_normals = True
    return apply_mods(ob)


def subdivide_smooth(ob, levels=1):
    m = ob.modifiers.new("sub", "SUBSURF")
    m.levels = levels
    m.render_levels = levels
    return apply_mods(ob)


def decimate(ob, ratio):
    if ratio >= 0.999:
        return ob
    m = ob.modifiers.new("dec", "DECIMATE")
    m.decimate_type = "COLLAPSE"
    m.ratio = max(0.01, ratio)
    m.use_collapse_triangulate = False
    return apply_mods(ob)


def transform(ob, M):
    ob.data.transform(M)
    ob.data.update()


def shade_smooth(ob, angle=None):
    for p in ob.data.polygons:
        p.use_smooth = True

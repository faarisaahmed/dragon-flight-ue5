"""Split billets let fall and come to rest (Blender's rigid bodies, convex hulls of the photo scans), so that every one of them lies on others.
   bl.py --cpu harbour/settle.py        -> settled.json: pile -> [[scan, 3x3 matrix, place, tone], ...], read by pieces_dress.firewood and pieces_harbour.TP_split"""
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__)); REAL = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal", "_cache", "harbour", "real")
OUT = os.path.join(HERE, "settled.json")
SC = {k: np.load(os.path.join(REAL, k + ".npz"))["P"].astype(float) for k in ("billet_a", "billet_b")}


def rot(ax, a):
    return np.array(Matrix.Rotation(a, 3, ax))


def pile(name, rng, rows, walls, bearers, frames, spread=None, free=0):
    """rows: [(y, length)]; billets start in loose layers between the walls and are dropped"""
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; bpy.ops.rigidbody.world_add(); w = sc.rigidbody_world; w.substeps_per_frame = 20; w.solver_iterations = 40; w.point_cache.frame_end = frames + 5; sc.frame_end = frames + 5
    w.collection = bpy.data.collections.new("RB"); L = walls["x"]; B = []

    def body(me, M, kind, shape, fr=.75, mass=1.0):
        o = bpy.data.objects.new("b", me); sc.collection.objects.link(o); w.collection.objects.link(o); o.matrix_world = M; r = o.rigid_body; r.type = kind; r.collision_shape = shape; r.friction = fr; r.restitution = 0; r.use_margin = True; r.collision_margin = .0008
        if kind == "ACTIVE":
            r.mass = mass; r.linear_damping = .25; r.angular_damping = .55
        return o

    def box(c, h, fr=.6, R=None):
        v = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * h; me = bpy.data.meshes.new("x"); me.from_pydata([tuple(q) for q in v], [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]); M = Matrix.Translation(c) @ (R.to_4x4() if R else Matrix())
        return body(me, M, "PASSIVE", "BOX", fr)
    box((0, 0, -.5), (6, 6, .5), .9)
    for y, z, r in bearers:
        for a in np.arange(4) * np.pi / 4:
            box((0, y, z), (L / 2 + .06, r * .92, r * .39), .8, Matrix.Rotation(a, 3, "X"))
    if not spread:
        for s in (-1, 1):
            box((s * (L / 2 + .5), 0, 2), (.5, 3, 4), .35)
            box((0, s * (walls["y"] + .5), 2), (6, .5, 4), .02)
        for y in walls.get("mid", ()):
            box((0, y, 2), (6, .001, 4), .02)
    for y0, ln, H in rows:
        z = .16; area = 0
        while area < H * L * .655:
            x = -L / 2 + .01
            while x < L / 2 - .10:
                k = "billet_a" if rng.random() < .55 else "billet_b"; P = SC[k]; h = np.ptp(P, 0); r = rng.choice([.040, .052, .062, .072], p=[.22, .30, .30, .18]) * rng.uniform(.9, 1.1); s = 2 * r / max(h[0], h[1]); sq = rng.uniform(.88, 1.12); l = ln * rng.uniform(.90, 1.06)
                S = np.diag([s * sq * rng.choice([-1, 1]), s / sq, l / h[2] * rng.choice([-1, 1])]); R = rot("Z", rng.normal(0, .05)) @ rot("X", -np.pi / 2) @ rot("Z", rng.random() * 6.283); c = (P.max(0) + P.min(0)) / 2; Q = (P - c) @ S
                me = bpy.data.meshes.new("m"); u = np.unique(np.round(Q, 4), axis=0); me.from_pydata([tuple(q) for q in u], [], [])
                import bmesh
                bm = bmesh.new(); bm.from_mesh(me); g = bmesh.ops.convex_hull(bm, input=bm.verts)["geom_interior"]; bmesh.ops.delete(bm, geom=[v for v in g if isinstance(v, bmesh.types.BMVert)], context="VERTS"); bm.to_mesh(me); vol = bm.calc_volume(); bm.free()
                if x + 2 * r > L / 2:
                    break
                p = (x + r + .004, y0 + rng.normal(0, .010), z + r); o = body(me, Matrix.Translation(p) @ Matrix(R.tolist()).to_4x4(), "ACTIVE", "CONVEX_HULL", .8, 600 * abs(vol)); B.append((o, k, S, c)); x += 2 * r + .008; area += abs(vol) / l
                if spread and len(B) >= spread:
                    break
            z += .165
            if spread and len(B) >= spread:
                break
    for f in range(1, frames + 1):
        sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); out = []
    for o, k, S, c in B:
        M = np.array(o.evaluated_get(dg).matrix_world); R = M[:3, :3]; p = M[:3, 3] - R @ S @ c + R @ np.array([0, 0, 0 if spread else rng.normal(0, .010)]); out.append([k, np.round(R @ S, 5).tolist(), np.round(p, 5).tolist()])
    print("[settle]", name, len(out), "billets", np.round([min(q[2][2] for q in out), max(q[2][2] for q in out)], 2), flush=True)
    return out


if __name__ == "__main__":
    J = dict(stack=pile("stack", np.random.default_rng(11), [(-.158, .30, 1.10), (.158, .30, 1.13)], dict(x=2.10, y=.325, mid=()), [(-.24, .05, .045), (-.08, .05, .045), (.08, .05, .045), (.24, .05, .045)], 170))
    for i, n in enumerate((9, 13)):
        J["loose%d" % n] = pile("loose", np.random.default_rng(30 + i), [(0, .40, 9.0)], dict(x=.62, y=9), [], 120, spread=n)
    json.dump(J, open(OUT, "w")); print("[settle] done", flush=True)

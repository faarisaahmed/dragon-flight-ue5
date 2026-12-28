"""A textured part with fewer faces, seams kept. bl.py --cpu thin.py -- in.npz out.npz share [out2.npz share2]"""
import sys

import bpy
import numpy as np

args = sys.argv[sys.argv.index("--") + 1:]
a = args[0]


def thin(b, r):
    z = np.load(a)
    v, uv, f = z["v"] * 100, z["uv"], z["f"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _, w = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    w = w.ravel()
    V = np.zeros((w.max() + 1, 3))
    V[w] = v
    g = w[f]
    ok = (g[:, 0] != g[:, 1]) & (g[:, 1] != g[:, 2]) & (g[:, 0] != g[:, 2])
    g, f = g[ok], f[ok]
    me = bpy.data.meshes.new("m")
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(g.size)
    me.loops.foreach_set("vertex_index", g.astype(np.int32).ravel())
    me.polygons.add(len(g))
    me.polygons.foreach_set("loop_start", np.arange(0, g.size, 3, dtype=np.int32))
    me.update(calc_edges=True)
    me.uv_layers.new(name="u").data.foreach_set("uv", uv[f.ravel()].astype(np.float32).ravel())
    ob = bpy.data.objects.new("m", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    m = ob.modifiers.new("d", "DECIMATE")
    m.ratio, m.use_collapse_triangulate, m.delimit = float(r), True, {"UV"}
    bpy.ops.object.modifier_apply(modifier="d")
    me = ob.data
    nl = len(me.loops)
    c, i, u, n = np.zeros(len(me.vertices) * 3, np.float32), np.zeros(nl, np.int32), np.zeros(nl * 2, np.float32), np.zeros(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", c)
    me.vertices.foreach_get("normal", n)
    me.loops.foreach_get("vertex_index", i)
    me.uv_layers[0].data.foreach_get("uv", u)
    u = u.reshape(-1, 2)
    k, inv = np.unique(np.column_stack([i, np.round(u * 1e5).astype(np.int64)]), axis=0, return_inverse=True)
    first = np.zeros(len(k), int)
    first[inv.ravel()] = np.arange(nl)
    np.savez(b, v=c.reshape(-1, 3)[k[:, 0]] / 100, n=n.reshape(-1, 3)[k[:, 0]], uv=u[first], f=inv.ravel().reshape(-1, 3))
    print("[thin]", len(g), "->", nl // 3, flush=True)


for k in range(1, len(args), 2):
    thin(args[k], args[k + 1])

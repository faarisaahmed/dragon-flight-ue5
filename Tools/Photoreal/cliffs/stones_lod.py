"""Scanned stones (Poly Haven, CC0) cut to lighter copies: bl.py --cpu stones_lod.py. -> _cache/cliffs_lib/stone_<id>_<part>.npz with P N UV F at several sizes."""
import glob, os, sys
import bpy
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import studio as S
C = os.path.join(S.ROOT, "Data/Photoreal/_cache")
OUT = os.path.join(C, "cliffs_lib")
SRC = {"boulder_01": 0, "rock_moss_set_01": 0, "rock_moss_set_02": 0, "stone_01": 0}
def path(i):
    for p in (f"{S.ROOT}/Data/Downloads/Models/rocks/{i}/{i}_2k.gltf", f"{C}/polyhaven/model/{i}/{i}_4k.gltf"):
        if os.path.exists(p):
            return p
def arr(o):
    me = o.data
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    li, vi = np.empty(n * 3, "i4"), np.empty(n * 3, "i4")
    me.loop_triangles.foreach_get("loops", li); me.loop_triangles.foreach_get("vertices", vi)
    co = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", co)
    uv = np.empty(len(me.loops) * 2, "f4"); me.uv_layers[0].data.foreach_get("uv", uv)
    P, UV = co.reshape(-1, 3)[vi], uv.reshape(-1, 2)[li]
    k = np.concatenate([vi[:, None].astype("f8"), np.round(UV * 65536)], 1)
    _, first, inv = np.unique(k, axis=0, return_index=True, return_inverse=True)
    return P[first], UV[first], inv.reshape(-1, 3).astype("i4")
for i in ["boulder_01", "rock_moss_set_01", "rock_moss_set_02", "namaqualand_boulder_02", "namaqualand_boulder_03", "namaqualand_boulder_04", "namaqualand_boulder_05", "namaqualand_boulder_06", "namaqualand_boulders_01"]:
    S.reset()
    f = path(i)
    if not f:
        print("missing", i); continue
    ob = [o for o in S.load(f) if o.type == "MESH"]
    # loose parts apart
    parts = []
    for o in ob:
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.mesh.remove_doubles(threshold=1e-6); bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
        parts += [q for q in bpy.context.selected_objects if len(q.data.polygons) > 1500]
    for k, o in enumerate(parts):
        full = len(o.data.polygons)
        d = {}
        for t in (60000, 12000, 3000, 700, 220):
            r = min(1., t / full)
            m = o.modifiers.new("d", "DECIMATE"); m.ratio = r
            e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me = bpy.data.meshes.new_from_object(e)
            q = bpy.data.objects.new("q", me)
            P, UV, F = arr(q)
            d.update({f"P{t}": P, f"UV{t}": UV, f"F{t}": F})
            o.modifiers.clear()
        np.savez(os.path.join(OUT, f"stone_{i}_{k}.npz"), **d)
        ext = d["P60000"].max(0) - d["P60000"].min(0)
        print("STONE", i, k, full, ext.round(2), flush=True)

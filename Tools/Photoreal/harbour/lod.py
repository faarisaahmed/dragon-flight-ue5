"""Lighter copies of the hung fish and the wrack for pieces that hold hundreds: _cache/harbour/lod_<name>.npz.   bl.py --cpu harbour/lod.py"""
import os
import bpy
import numpy as np
PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "Data", "Photoreal")
for f, r in (("Animals/cod_dried", .24), ("Animals/herring_dried", .11), ("Animals/cod_dead", .3), ("Plants/PL_bladderwrack_a", .16), ("Plants/PL_bladderwrack_b", .16), ("Plants/PL_bladderwrack_c", .16)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(PR, f + ".glb"))
    o = [x for x in bpy.context.scene.objects if x.type == "MESH"]
    out = []
    for ob in o:
        bpy.context.view_layer.objects.active = ob; ob.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.mesh.remove_doubles(threshold=1e-6); bpy.ops.object.mode_set(mode="OBJECT")
        m = ob.modifiers.new("d", "DECIMATE"); m.ratio = r; m.use_collapse_triangulate = True
        me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        me.transform(ob.matrix_world)
        n = len(me.loops)
        vi = np.zeros(n, "i4"); me.loops.foreach_get("vertex_index", vi)
        co = np.zeros(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
        no = np.zeros(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("normal", no); no = no.reshape(-1, 3)
        uv = np.zeros(n * 2, "f4"); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
        ca = me.color_attributes[0] if me.color_attributes else None
        c = np.ones((n, 4), "f4")
        if ca:
            b = np.zeros(len(ca.data) * 4, "f4"); ca.data.foreach_get("color", b); b = b.reshape(-1, 4); c = b[vi] if ca.domain == "POINT" else b
        me.calc_loop_triangles()
        t = np.zeros(len(me.loop_triangles) * 3, "i4"); me.loop_triangles.foreach_get("loops", t); t = t.reshape(-1, 3)
        key = np.round(np.column_stack([vi, uv * 4096]).astype("f8")).astype("i8")
        _, i, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        out.append((co[vi][i], no[vi][i], uv[i], c[i], inv.ravel()[t]))
        print(f, len(t), ca.name if ca else None)
    np.savez(os.path.join(PR, "_cache", "harbour", "lod_" + os.path.basename(f) + ".npz"), **{f"{k}{j}": a for j, q in enumerate(out) for k, a in zip("pnuct", q)})

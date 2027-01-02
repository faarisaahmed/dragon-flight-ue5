"""Far LODs of the exported houses and big things for pictures of whole places, as Nanite would thin them: solid parts decimated, of the blades every third, a little wider.
bl.py --cpu scenes/lite.py -- name [name ...] [--share .16]    -> _cache/scenes/lite/<name>.blend (made again when the .glb is newer)
--full: every triangle as exported, only stored so that Blender opens it without the importer's 3 GB of leftovers -> _cache/scenes/full/"""
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import studio as S  # noqa: E402

PR = os.path.join(S.ROOT, "Data", "Photoreal"); OUT = os.path.join(PR, "_cache", "scenes", "lite"); os.makedirs(OUT, exist_ok=True)
a = sys.argv[sys.argv.index("--") + 1:]; share = .16
WHOLE = dict(jetty_a=("PR_Driftwood", "PR_HB_LogEnd"))                      # parts that keep every triangle in the near copies: the mooring posts stand before the camera of picture 1
FULL = "--full" in a
if FULL:
    a.remove("--full"); OUT = os.path.join(PR, "_cache", "scenes", "full"); os.makedirs(OUT, exist_ok=True)
MID = "--mid" in a                                                # for 8 to 40 m: 45 % of the solid parts, 55 % of the blades
if MID:
    a.remove("--mid"); share = .45; OUT = os.path.join(PR, "_cache", "scenes", "mid"); os.makedirs(OUT, exist_ok=True)
FAR = "--far" in a                                                # for 100 m and more, from the air
if FAR:
    a.remove("--far"); share = .045; OUT = os.path.join(PR, "_cache", "scenes", "far"); os.makedirs(OUT, exist_ok=True)
if "--share" in a:
    i = a.index("--share"); share = float(a[i + 1]); del a[i:i + 2]


def thin(o, keep, wide):
    """of the loose blades of a mesh: a share, each widened about its own middle"""
    me = o.data; n = len(me.vertices); e = np.empty(len(me.edges) * 2, np.int32); me.edges.foreach_get("vertices", e); e = e.reshape(-1, 2); lab = np.arange(n, dtype=np.int32)
    while True:
        k = np.minimum(lab[e[:, 0]], lab[e[:, 1]]); q = lab.copy(); np.minimum.at(q, e[:, 0], k); np.minimum.at(q, e[:, 1], k); q = q[q]
        if (q == lab).all():
            break
        lab = q
    co = np.empty(n * 3, "f4"); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3); cnt = np.maximum(np.bincount(lab, minlength=n), 1); mid = np.stack([np.bincount(lab, co[:, j], n) / cnt for j in range(3)], 1)[lab]
    flat = np.array([1, 0, 1.]); co = co + (co - mid) * (wide - 1) * flat                             # glTF import keeps Y up in the mesh? handled by the caller's matrix: the blade's height stays
    me.vertices.foreach_set("co", co.astype("f4").ravel()); gone = np.modf(lab * .6180339)[0] > keep; bpy.context.view_layer.objects.active = o
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(gone)[0]], context="VERTS"); bm.to_mesh(me); bm.free()


for name in a:
    f = next((q for q in (os.path.join(PR, d, name + ".glb") for d in ("Village", "Hunt", "Animals")) if os.path.exists(q)), None); o_ = os.path.join(OUT, name + ".blend")
    if not f or (os.path.exists(o_) and os.path.getmtime(o_) > os.path.getmtime(f)):
        continue
    S.reset(); S.load(f)
    if FULL:
        obs = [q for q in bpy.data.objects if q.type == "MESH"]
        for q in obs:
            me = q.data
            while len(me.uv_layers) > 1:
                me.uv_layers.remove(me.uv_layers[-1])
            for c in [c for c in me.color_attributes if c.data_type == "FLOAT_COLOR"]:
                n = len(c.data); v = np.empty(n * 4, "f4"); c.data.foreach_get("color", v); nm, dom = c.name, c.domain; me.color_attributes.remove(c); d = me.color_attributes.new(nm, "BYTE_COLOR", dom); d.data.foreach_set("color", np.clip(v, 0, 1)); me.color_attributes.active_color_name = nm; me.color_attributes.render_color_index = me.color_attributes.active_color_index
        for im in bpy.data.images:
            g = os.path.normpath(bpy.path.abspath(im.filepath or ""))
            if im.packed_file and os.path.isfile(g):
                im.unpack(method="REMOVE"); im.filepath = g
        bpy.ops.wm.save_as_mainfile(filepath=o_, compress=True, relative_remap=False); print("[lite] full", name, sum(len(q.data.polygons) for q in obs), round(os.path.getsize(o_) / 1e6), "MB", flush=True); continue
    obs = [q for q in bpy.data.objects if q.type == "MESH"]; bpy.ops.object.select_all(action="DESELECT")
    for q in obs:
        q.select_set(True); bpy.context.view_layer.objects.active = q
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.separate(type="MATERIAL"); bpy.ops.object.mode_set(mode="OBJECT"); was = now = 0; keep = []
    for q in [q for q in bpy.data.objects if q.type == "MESH"]:
        n = len(q.data.polygons); was += n; m = q.data.materials[q.data.polygons[0].material_index] if n else None
        if not n:
            continue
        if q.data.has_custom_normals:
            bpy.context.view_layer.objects.active = q; bpy.ops.mesh.customdata_custom_splitnormals_clear()
        if m.name.startswith("pl_"):
            if n > 4000:
                thin(q, *((.55, 1.35) if MID else (.09, 3.2) if FAR else (.34, 1.7)))
        elif n > 1500 and not (name in WHOLE and not FAR and m.name.startswith(WHOLE[name])):
            bpy.context.view_layer.objects.active = q; d = q.modifiers.new("d", "DECIMATE"); d.ratio = max(share, 1200 / n); bpy.ops.object.select_all(action="DESELECT"); q.select_set(True); bpy.ops.object.modifier_apply(modifier="d")
        now += len(q.data.polygons); keep.append(q)
    bpy.ops.object.select_all(action="DESELECT")
    for q in keep:
        q.select_set(True)
    bpy.context.view_layer.objects.active = keep[0]; bpy.ops.object.join(); q = keep[0]; q.name = q.data.name = name
    for v in [v for v in bpy.data.objects if v != q]:
        q.parent = None if v == q.parent else q.parent; bpy.data.objects.remove(v)
    for im in bpy.data.images:                                                                   # the shared pictures stay outside the file
        g = os.path.normpath(bpy.path.abspath(im.filepath or ""))
        if im.packed_file and os.path.isfile(g):
            im.unpack(method="REMOVE"); im.filepath = g
    bpy.ops.wm.save_as_mainfile(filepath=o_, compress=True, relative_remap=False); print("[lite]", name, was, "->", now, round(os.path.getsize(o_) / 1e6), "MB", flush=True)

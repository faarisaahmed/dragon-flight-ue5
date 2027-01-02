"""Light copies of pieces whose turf mend.py made: as terrain/kitlite.py writes them (same place, same name, same small pictures), but only the rock is thinned out. The turf, its earth and the grass over the edge stay whole:
the general copy takes nine triangles of ten and with them every tussock. Run it after mend.py and before kitlite.py, which leaves alone what is newer than the .glb.
    bl.py --cpu cliffs/lite.py -- cliff_wall_a cliff_wall_i ..."""
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
KIT, OUT = os.path.join(ROOT, "Data/Photoreal/Cliffs"), os.path.join(ROOT, "Data/Photoreal/_cache/terrain/kitlite"); GOAL = 170000
for n in sys.argv[sys.argv.index("--") + 1:]:
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=os.path.join(KIT, n + ".glb")); o = max((q for q in bpy.data.objects if q.type == "MESH"), key=lambda q: len(q.data.polygons)); me = o.data
    bpy.context.view_layer.objects.active = o; bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); soft = {i for i, m in enumerate(me.materials) if m.name.startswith(("M_CliffTurf", "M_CliffPeat"))}
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="DESELECT"); bpy.ops.object.mode_set(mode="OBJECT"); me.polygons.foreach_set("select", [p.material_index in soft for p in me.polygons]); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.separate(type="SELECTED"); bpy.ops.object.mode_set(mode="OBJECT")
    t = next(q for q in bpy.context.selected_objects if q != o); k = len(o.data.polygons)
    if k > GOAL:
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o; m = o.modifiers.new("d", "DECIMATE"); m.ratio = GOAL / k; bpy.ops.object.modifier_apply(modifier="d")
    bpy.ops.object.select_all(action="DESELECT"); t.select_set(True); o.select_set(True); bpy.context.view_layer.objects.active = o; bpy.ops.object.join(); o.data.name = o.name = n
    for im in bpy.data.images:
        if im.size[0]:
            q = os.path.join(OUT, "tex", f"{os.path.splitext(os.path.basename(im.filepath) or im.name)[0].split('.')[0]}_1024.png")
            if not os.path.exists(q):
                raise SystemExit("missing small picture " + q)
            if im.packed_file:
                im.unpack(method="REMOVE")
            im.source = "FILE"; im.filepath = q; im.reload()
    f = os.path.join(OUT, n + ".blend"); bpy.ops.wm.save_as_mainfile(filepath=f, compress=True, relative_remap=False); print("lite", n, k, "->", len(o.data.polygons), round(os.path.getsize(f) / 1e6, 1), "MB", flush=True)

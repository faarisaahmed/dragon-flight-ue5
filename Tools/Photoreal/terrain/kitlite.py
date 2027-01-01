"""Light copies of the cliff kit for pictures of whole coasts: every exported piece decimated, all sharing one set of 1K materials.
bl.py --cpu terrain/kitlite.py -- [piece ...]   -> _cache/terrain/kitlite/<piece>.blend (kept while newer than the .glb)"""
import glob
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
KIT, OUT = os.path.join(ROOT, "Data/Photoreal/Cliffs"), os.path.join(ROOT, "Data/Photoreal/_cache/terrain/kitlite")
os.makedirs(os.path.join(OUT, "tex"), exist_ok=True)


def share(im, lim):
    """one small copy of every texture for all pieces, beside the .blend files, instead of a packed set in each"""
    q = os.path.join(OUT, "tex", f"{os.path.splitext(os.path.basename(im.filepath) or im.name)[0].split('.')[0]}_{lim}.png")
    if not os.path.exists(q):
        if im.size[0] > lim:
            im.scale(lim, max(1, int(lim * im.size[1] / im.size[0])))
        im.file_format = "PNG"; im.save(filepath=q)
    if im.packed_file:
        im.unpack(method="REMOVE")
    im.source = "FILE"; im.filepath = q; im.reload()


want = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
for f in sorted(glob.glob(os.path.join(KIT, "*.glb"))):
    n = os.path.basename(f)[:-4]
    o = os.path.join(OUT, n + ".blend")
    if (want and n not in want and n.split("_")[0] not in want) or (os.path.exists(o) and os.path.getmtime(o) > os.path.getmtime(f)):
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.ops.import_scene.gltf(filepath=f)
    except Exception as e:  # noqa: BLE001        a piece being written by its maker just now
        print("skip", n, e); continue
    me = [q for q in bpy.data.objects if q.type == "MESH"]
    goal = 9000 if n.startswith("boulder") else 1100000 if n == "klakkr" else 170000
    for q in me:
        bpy.context.view_layer.objects.active = q
        t = sum(len(p.vertices) - 2 for p in q.data.polygons)
        if n.startswith("crust"):                                                # the skin of the land: view.py takes the light copy from 350 m on
            goal = max(t * .4, 9000)                                          # (.22 until 1 January: about 1 m2 a triangle, and the rock looked like crumpled paper)
        if t > goal:
            m = q.modifiers.new("d", "DECIMATE"); m.ratio = goal / t
            bpy.ops.object.select_all(action="DESELECT"); q.select_set(True)
            bpy.ops.object.modifier_apply(modifier="d")
        q.data.name = q.name = n
    for im in bpy.data.images:
        lim = 512 if n.startswith("boulder") else 1024
        if im.size[0]:
            share(im, lim)
    bpy.ops.wm.save_as_mainfile(filepath=o, compress=True, relative_remap=False)
    print("lite", n, sum(len(q.data.polygons) for q in me), round(os.path.getsize(o) / 1e6, 1), "MB", flush=True)

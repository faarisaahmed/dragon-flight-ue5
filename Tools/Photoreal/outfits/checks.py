"""check.py on every dressed file against the game's old person, then the facts of every <id>_outfit.blend.

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/outfits/checks.py -- [<id>...]
"""
import glob
import os
import runpy
import sys
import traceback

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(P))
OUT = os.path.join(ROOT, "Data", "Photoreal", "People", "parts")
a = (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []) or sorted(os.path.basename(f)[:-len("_outfit.blend")] for f in glob.glob(os.path.join(OUT, "*_outfit.blend")))
for cid in a:
    print("=====", cid)
    sys.argv = ["x", "--", os.path.join(OUT, "preview", cid + "_dressed.glb"), "--old", os.path.join(ROOT, "Data", "People", cid + "_LOD0.glb")]
    try:
        runpy.run_path(os.path.join(P, "check.py"), run_name="__main__")
    except (Exception, SystemExit) as e:
        traceback.print_exc(); print("CHECK FAILED", cid, e)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    f = os.path.join(OUT, cid + "_outfit.blend")
    with bpy.data.libraries.load(f) as (src, dst):
        dst.objects = src.objects
    rig = next(o for o in dst.objects if o.type == "ARMATURE")
    names = {b.name for b in rig.data.bones}
    print("BLEND", cid, len(names), "bones")
    for o in dst.objects:
        if o.type != "MESH":
            continue
        me = o.data
        me.calc_loop_triangles()
        n = [sum(1 for g in v.groups if g.weight > 1e-5) for v in me.vertices]
        s = [abs(sum(g.weight for g in v.groups) - 1) for v in me.vertices]
        print("  ", o.name, len(me.loop_triangles), "tris", len(me.vertices), "verts, influences max", max(n), "min", min(n), "weight sum off by", round(max(s), 4), "groups not bones:", [g.name for g in o.vertex_groups if g.name not in names],
              "slots", [m.name for m in me.materials], "uv", len(me.uv_layers), "part attr", "part" in me.attributes, "armature mod", [m.object and m.object.name for m in o.modifiers if m.type == "ARMATURE"])
    for i in bpy.data.images:
        p = bpy.path.abspath(i.filepath, library=i.library)
        q = os.path.normpath(os.path.join(OUT, i.filepath.replace("//", "")))
        if i.filepath:
            print("   image", i.filepath, list(i.size), i.colorspace_settings.name, "found" if os.path.exists(p) or os.path.exists(q) else "MISSING")
print("CHECKS-DONE")

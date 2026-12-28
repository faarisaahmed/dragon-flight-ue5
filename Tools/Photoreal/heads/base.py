"""Step 1: MakeHuman body + the unchanged 53-bone rig of every person (same phenotype, same solved height as the game's file).
    bl.py --people --cpu Tools/Photoreal/heads/base.py -- [id,id]
Writes _cache/heads/base/<id>.npz (all 19158 base vertices, weights) + <id>_rig.blend, topo.npz (faces, uv, groups)."""
import json, os, sys
os.environ["PEOPLE_NO_MAIN"] = "1"
import bpy, numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path[:0] = [os.path.join(ROOT, "Tools", "People"), os.path.join(ROOT, "Tools", "Photoreal")]
# (the old module makes its output folders on import: point it at our cache, the game's files are read only)
OUT = os.path.join(ROOT, "Data/Photoreal/_cache/heads/base")
import argparse
_pa = argparse.ArgumentParser.parse_args
argparse.ArgumentParser.parse_args = lambda self, a=None, n=None: _pa(self, ["--out", OUT], n)
import build_people as BP
argparse.ArgumentParser.parse_args = _pa
a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
only = a[0].split(",") if a else None
for spec in BP.CAST["cast"]:
    cid = spec["id"]
    if only and cid not in only:
        continue
    s = dict(spec); s["beard"] = None; s["hair"] = None
    rig, body = BP.make_human(s)
    for m in body.modifiers:
        m.show_viewport = m.type not in ("ARMATURE", "MASK", "SUBSURF")
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(body.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    n = len(me.vertices); co = np.empty(n * 3, "f8"); tmp = np.empty(n * 3, "f4"); me.vertices.foreach_get("co", tmp); co = tmp.reshape(-1, 3).astype("f8")
    assert n == 19158, n
    M = np.array(body.matrix_world); co = co @ M[:3, :3].T + M[:3, 3]
    BP.match_ref_frames(rig)
    bones = [b.name for b in rig.data.bones]
    names = [g.name for g in body.vertex_groups]
    W = np.zeros((n, len(bones)), "f4"); G = {}
    for v in me.vertices:
        for g in v.groups:
            nm = names[g.group]
            if nm in bones: W[v.index, bones.index(nm)] = g.weight
            elif g.weight > 0: G.setdefault(nm, []).append(v.index)
    # rest heads must equal the game's file
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, "Data/People", cid + "_LOD0.glb"))
    old = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in old if o.type == "ARMATURE"][0]
    d = max((arm.matrix_world @ arm.data.bones[b].head_local - rig.matrix_world @ rig.data.bones[b].head_local).length for b in bones)
    print(f"[base] {cid} rest-head difference to the game's file {d * 1000:.2f} mm, same parents "
          f"{all((arm.data.bones[b].parent.name if arm.data.bones[b].parent else None) == (rig.data.bones[b].parent.name if rig.data.bones[b].parent else None) for b in bones)}")
    for o in old: bpy.data.objects.remove(o, do_unlink=True)
    np.savez_compressed(os.path.join(OUT, cid + ".npz"), V=co, W=W, bones=bones, heads=np.array([rig.data.bones[b].head_local for b in bones]))
    if not os.path.exists(os.path.join(OUT, "topo.npz")):
        F = np.array([p.vertices[:] for p in me.polygons]); assert F.shape[1] == 4
        uv = np.array([[me.uv_layers[0].data[l].uv[:] for l in p.loop_indices] for p in me.polygons])
        np.savez_compressed(os.path.join(OUT, "topo.npz"), F=F, uv=uv)
        json.dump(G, open(os.path.join(OUT, "groups.json"), "w"))
        print("[base] groups", {k: len(v) for k, v in G.items()})
    for o in list(bpy.data.objects):
        if o != rig: bpy.data.objects.remove(o, do_unlink=True)
    rig.name = rig.data.name = "Armature"
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for b in list(coll): coll.remove(b)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, cid + "_rig.blend"), compress=True)

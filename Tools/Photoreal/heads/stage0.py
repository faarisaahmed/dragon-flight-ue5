"""Early parts for the clothing artist: final body below the collar, stand-in head. bl.py --cpu stage0.py"""
import json, os, sys
import bpy, numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")); C = os.path.join(ROOT, "Data/Photoreal/_cache/heads/base")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as K
T = np.load(os.path.join(C, "topo.npz")); F = T["F"]; uv = T["uv"]
keep = (F < 13380).all(1)
for cid in K.IDS:
    D = np.load(os.path.join(C, cid + ".npz")); bones = [str(b) for b in D["bones"]]
    bpy.ops.wm.open_mainfile(filepath=os.path.join(C, cid + "_rig.blend"))
    arm = bpy.data.objects["Armature"]
    me = bpy.data.meshes.new(cid + "_body"); me.from_pydata(D["V"][:13380], [], F[keep].tolist())
    l = me.uv_layers.new(name="UVMap"); l.data.foreach_set("uv", uv[keep].reshape(-1).astype("f4"))
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    ob = bpy.data.objects.new(cid + "_body", me); arm.users_collection[0].objects.link(ob)
    K.weights(ob, D["W"][:13380], bones); K.hide_groups(ob, D["V"][:13380], D["W"][:13380], bones, D["heads"])
    ob.parent = arm; m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
    mt = bpy.data.materials.new(cid + "_skin"); mt.diffuse_color = (.6, .42, .34, 1); me.materials.append(mt)
    arm["stage"] = 0
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "Data/Photoreal/People/parts", cid + "_body.blend"), compress=True)
    print("[stage0]", cid, {g.name: sum(1 for v in me.vertices for x in v.groups if x.group == g.index) for g in ob.vertex_groups if g.name.startswith("hide")})

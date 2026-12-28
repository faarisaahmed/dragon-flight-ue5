"""Portraits of the part files in the studio light. bl.py look.py -- id[,id] out_prefix [--light overcast,low] [--az -30,0] [--dist .5] [--at eyes|mouth|hands] [--res 900x1100] [--samples 64] [--turn deg] [--hide hair,..] [--lens 85]"""
import argparse, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bpy, numpy as np, common as K, studio as S
ap = argparse.ArgumentParser(); ap.add_argument("ids"); ap.add_argument("out"); ap.add_argument("--light", default="overcast"); ap.add_argument("--az", default="-30"); ap.add_argument("--el", type=float, default=0); ap.add_argument("--dist", type=float, default=.5); ap.add_argument("--at", default="face"); ap.add_argument("--res", default="900x1100"); ap.add_argument("--samples", type=int, default=64); ap.add_argument("--turn", type=float); ap.add_argument("--hide", default=""); ap.add_argument("--lens", type=float, default=85); ap.add_argument("--clay", action="store_true"); ap.add_argument("--fstop", type=float); ap.add_argument("--exp", type=float, default=0); ap.add_argument("--off", default="0,0,0"); ap.add_argument("--assemble", action="store_true"); ap.add_argument("--dressed", action="store_true", help="drop the skin that clothes will hide"); ap.add_argument("--key", type=float, help="azimuth of an extra real low sun (degrees, 0 = front, 90 = from +X)"); ap.add_argument("--keyel", type=float, default=11)
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
if a.assemble:
    import assemble
    for cid in a.ids.split(","): assemble.run(cid)
for cid in a.ids.split(","):
    bpy.ops.wm.open_mainfile(filepath=K.PARTS + f"/{cid}_body.blend"); S.cycles(tuple(map(int, a.res.split("x"))), a.samples); S.ground("turf")
    for h in filter(None, a.hide.split(",")):
        o = bpy.data.objects.get(cid + "_" + h)
        if o: o.hide_render = True
    if a.clay:
        m = bpy.data.materials.new("clay"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (.45, .42, .4, 1); b.inputs["Roughness"].default_value = .45; mo = bpy.data.objects[cid + "_body"].data.materials
        for i in range(len(mo)):
            nd = [n for n in mo[i].node_tree.nodes if n.type == "TEX_IMAGE" and "Normal" in n.image.name] if mo[i].use_nodes else []; k = m.copy()
            if nd: t = k.node_tree.nodes.new("ShaderNodeTexImage"); t.image = nd[0].image; q = k.node_tree.nodes.new("ShaderNodeNormalMap"); k.node_tree.links.new(t.outputs[0], q.inputs[1]); k.node_tree.links.new(q.outputs[0], k.node_tree.nodes["Principled BSDF"].inputs["Normal"])
            mo[i] = k
    D = np.load(K.CACHE + f"/out/{cid}.npz"); e = D["eyec"]; c = e.mean(0); T = {"face": (0, c[1] + .02, c[2] - .030), "eyes": (0, c[1] - .01, c[2]), "eye": (e[0][0], e[0][1] - .012, e[0][2]), "mouth": (0, c[1] - .01, c[2] - .07), "bust": (0, c[1] + .04, c[2] - .07)}
    if a.dressed:
        import bmesh
        o = bpy.data.objects[cid + "_body"]; gi = {g.index for g in o.vertex_groups if g.name in ("hide_torso", "hide_thigh", "hide_upperarm", "hide_shin", "hide_foot", "hide_collar", "hide_forearm")}; bm = bmesh.new(); bm.from_mesh(o.data); dl = bm.verts.layers.deform.active; bmesh.ops.delete(bm, geom=[v for v in bm.verts if any(k in gi and w > .5 for k, w in v[dl].items())], context="VERTS"); bm.to_mesh(o.data); bm.free()
    if a.at in T: tg = T[a.at]
    elif a.at.startswith("hand"): b = bpy.data.objects["Armature"].data.bones[a.at.replace("hand", "middle_01")]; tg = tuple(b.head_local)
    else: tg = tuple(float(x) for x in a.at.split(";"))
    tg = tuple(np.array(tg) + [float(x) for x in a.off.split(",")])
    for li in a.light.split(","):
        S.world(li, a.turn)
        if a.key is not None and li != "overcast":
            from mathutils import Vector
            z, e_ = math.radians(a.key), math.radians(a.keyel); d_ = Vector((math.sin(z) * math.cos(e_), -math.cos(z) * math.cos(e_), math.sin(e_))); sl = bpy.data.lights.new("lowsun", "SUN"); sl.energy = 3.2; sl.angle = math.radians(.6); sl.color = (1, .74, .50); so = bpy.data.objects.new("lowsun", sl); bpy.context.scene.collection.objects.link(so); so.rotation_euler = d_.to_track_quat("Z", "Y").to_euler()
        bpy.context.scene.view_settings.exposure += a.exp
        for az in a.az.split(","): S.camera(tg, a.dist, float(az), a.el, a.lens, a.fstop); S.render(f"{a.out}_{cid}_{li}_{az}.png")

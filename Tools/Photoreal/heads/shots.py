"""Many review pictures of the part files in one queue slot.  bl.py shots.py -- out_dir ids views [key=value ...]
views: front q3 q3r prof profr back backsun crown hairline eye eyer mouth ear nape bust body bodyback handback handpalm handsun nail turn nod sun low far fist
keys: res=720x900 samples=96 denoise=1 sss=<scale m> hide=hair,beard tag=x clay=0 light=<override> dressed=0 parts=<dir with *_body.blend> assemble=0"""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bpy, numpy as np, common as K, studio as S
from mathutils import Euler, Vector
a = sys.argv[sys.argv.index("--") + 1:]; out, ids, views = a[0], a[1].split(",") if a[1] != "all" else K.IDS, a[2].split(","); o = dict(x.split("=", 1) for x in a[3:]); os.makedirs(out, exist_ok=True)
# view: target, azimuth, elevation, distance, lens, light, pose, aspect
V = {"front": ("face", 0, 0, .62, 85, "overcast"), "q3": ("face", -32, 0, .55, 85, "overcast"), "q3r": ("face", 32, 0, .55, 85, "low"), "prof": ("head", 90, 0, .85, 85, "overcast"), "profr": ("head", -90, 0, .85, 85, "overcast"), "back": ("head", 165, 8, .9, 85, "overcast"), "backsun": ("head", 140, 25, .85, 85, "sun"), "crown": ("top", 160, 58, .8, 85, "overcast"), "hairline": ("top", -15, 42, .75, 85, "overcast"),
     "eye": ("eye", -18, 2, .26, 85, "overcast"), "eyer": ("eyer", 18, 2, .26, 85, "sun"), "mouth": ("mouth", -25, 0, .32, 85, "overcast"), "ear": ("ear", 95, 5, .36, 85, "overcast"), "nape": ("nape", 150, 5, .45, 85, "overcast"), "bust": ("bust", -25, 3, 1.25, 85, "sun"), "body": ((0, 0, .9), -20, 5, 3.4, 50, "overcast"), "bodyback": ((0, 0, .9), 160, 5, 3.4, 50, "overcast"), "far": ("bust", 20, 2, 2.2, 85, "overcast"),
     "handback": ("hand", 75, 12, .45, 85, "overcast"), "handsun": ("hand", 60, 25, .40, 85, "sun"), "handpalm": ("hand", -115, 0, .45, 85, "overcast"), "nail": ("tip", 75, 25, .17, 85, "overcast"), "fist": ("hand", 60, 15, .45, 85, "sun", "fist"), "turn": ("head", 0, 2, 1.0, 85, "overcast", "turn"), "turnb": ("head", 130, 10, 1.0, 85, "overcast", "turn"), "nod": ("face", 30, 0, .8, 85, "overcast", "nod"), "sun": ("face", 35, 4, .62, 85, "sun"), "low": ("face", -30, 0, .55, 85, "low")}
RES = tuple(map(int, o.get("res", "720x900").split("x")))
if o.get("assemble") == "1":
    import assemble
    for cid in ids: assemble.run(cid)
for cid in ids:
    bpy.ops.wm.open_mainfile(filepath=os.path.join(o.get("parts", K.PARTS), f"{cid}_body.blend")); sc = S.cycles(RES, int(o.get("samples", 96))); S.ground("turf"); sc.cycles.transparent_max_bounces = 96; sc.cycles.use_denoising = o.get("denoise", "1") == "1"
    for h in filter(None, o.get("hide", "").split(",")):
        x = bpy.data.objects.get(cid + "_" + h)
        if x: x.hide_render = True
    if "sss" in o:
        for m in bpy.data.materials:
            if m.name.startswith(cid + "_skin") and m.use_nodes: [l.to_node.inputs["To Max"].__setattr__("default_value", float(o["sss"])) for l in m.node_tree.links if l.to_node.type == "MAP_RANGE" and l.to_node.inputs["To Max"].default_value < .01]
    if o.get("dressed") == "1":
        import bmesh
        x = bpy.data.objects[cid + "_body"]; gi = {g.index for g in x.vertex_groups if g.name in ("hide_torso", "hide_thigh", "hide_upperarm", "hide_shin", "hide_foot")}; bm = bmesh.new(); bm.from_mesh(x.data); dl = bm.verts.layers.deform.active; bmesh.ops.delete(bm, geom=[v for v in bm.verts if any(k in gi and w > .5 for k, w in v[dl].items())], context="VERTS"); bm.to_mesh(x.data); bm.free()
    arm = bpy.data.objects["Armature"]; D = np.load(K.CACHE + f"/out/{cid}.npz"); e = D["eyec"]; c = e.mean(0); top = float(D["V"][:, 2].max()); bn = lambda b: arm.data.bones[b].head_local; nk = bn("neck_01"); mid = lambda *b: tuple(np.mean([bn(x) for x in b], 0))
    T = {"face": (0, c[1] + .02, c[2] - .030), "head": (0, c[1] + .08, c[2] - .03), "top": (0, c[1] + .06, top - .05), "eye": tuple(e[0] + [0, -.012, 0]), "eyer": tuple(e[1] + [0, -.012, 0]), "mouth": (0, c[1] - .01, c[2] - .075), "ear": (.075, c[1] + .095, c[2] - .03), "nape": (0, c[1] + .15, c[2] - .07), "bust": (0, c[1] + .06, c[2] - .10), "hand": mid("middle_01_l", "middle_02_l"), "tip": tuple(bn("middle_03_l"))}
    def pose(p):
        for b in arm.pose.bones: b.rotation_mode = "XYZ"; b.rotation_euler = (0, 0, 0)
        def turn(b, ax, deg):                                             # about a world axis through the bone
            pb = arm.pose.bones[b]; m = pb.bone.matrix_local.to_3x3(); from mathutils import Matrix; r = Matrix.Rotation(math.radians(deg), 3, ax); pb.rotation_euler = (m.inverted() @ r @ m).to_euler("XYZ")
        if p == "turn": turn("neck_01", "Z", 18); turn("head", "Z", 32)
        if p == "nod": turn("neck_01", "X", 12); turn("head", "X", 18)
        if p == "fist":
            for f in ("index", "middle", "ring", "pinky"):
                for i, d in ((1, 70), (2, 85), (3, 55)):
                    pb = arm.pose.bones[f"{f}_0{i}_l"]; pb.rotation_euler = (math.radians(d), 0, 0)
        bpy.context.view_layer.update()
    for v in views:
        q = V[v]; tg = T[q[0]] if isinstance(q[0], str) else q[0]; S.world(o.get("light") or q[5]); pose(q[6] if len(q) > 6 else ""); S.camera(tg, q[3], q[1], q[2], q[4]); S.render(os.path.join(out, f"{cid}_{v}{o.get('tag', '')}.png"))
print("SHOTS-DONE")

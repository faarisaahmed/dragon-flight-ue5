"""Step 7: Blender part file of a person. bl.py --cpu assemble.py -- id[,id]   -> People/parts/<id>_body.blend"""
import json, os, sys
import bpy, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as K, eyes as EY
REC = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))


def tex(nt, path, data=False, uv=None):
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path, check_existing=True)
    if data: t.image.colorspace_settings.name = "Non-Color"
    return t


def mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; return m, m.node_tree, m.node_tree.nodes["Principled BSDF"]


def skin(cid, part):
    m, nt, b = mat(f"{cid}_skin_{part}"); p = K.TEX + f"/{cid}_skin_{part}_"; L = nt.links.new
    c = tex(nt, p + "BaseColor.jpg"); n = tex(nt, p + "Normal.png", True); o = tex(nt, p + "ORM.jpg", True); s = nt.nodes.new("ShaderNodeSeparateColor"); L(o.outputs[0], s.inputs[0])
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.uv_map = "UVMap"; L(n.outputs[0], nm.inputs[1]); L(nm.outputs[0], b.inputs["Normal"]); L(c.outputs[0], b.inputs["Base Color"]); L(s.outputs[1], b.inputs["Roughness"])
    b.subsurface_method = "RANDOM_WALK_SKIN"; b.inputs["Subsurface Weight"].default_value = 1; b.inputs["Subsurface Radius"].default_value = (1, .37, .19); b.inputs["Subsurface Scale"].default_value = .0021; b.inputs["Subsurface Anisotropy"].default_value = .8; b.inputs["IOR"].default_value = 1.4
    # specular dimmed in pores and creases (occlusion channel)
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = .3; mr.inputs["To Min"].default_value = .15; mr.inputs["To Max"].default_value = .62; L(s.outputs[0], mr.inputs["Value"]); L(mr.outputs[0], b.inputs["Specular IOR Level"]); cw = nt.nodes.new("ShaderNodeMath"); cw.operation = "MULTIPLY"; cw.inputs[1].default_value = .16; L(mr.outputs[0], cw.inputs[0]); L(cw.outputs[0], b.inputs["Coat Weight"]); b.inputs["Coat Roughness"].default_value = .30; b.inputs["Coat IOR"].default_value = 1.4; L(nm.outputs[0], b.inputs["Coat Normal"]); return m


def wet(name, rough=.03, rim=False):
    """clear film: mirror by Fresnel over transparency (no refraction: the iris is modelled at its apparent depth)"""
    m, nt, b = mat(name); nt.nodes.remove(b); out = nt.nodes["Material Output"]; g = nt.nodes.new("ShaderNodeBsdfGlossy"); g.inputs["Roughness"].default_value = rough; t = nt.nodes.new("ShaderNodeBsdfTransparent"); f = nt.nodes.new("ShaderNodeFresnel"); f.inputs["IOR"].default_value = 1.34; x = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath"); mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; L = nt.links.new; L(f.outputs[0], mu.inputs[0]); L(lp.outputs["Is Camera Ray"], mu.inputs[1]); L(mu.outputs[0], x.inputs[0])
    if rim:                                                               # the shell melts into the white of the eye: its steep edge must not mirror the nose
        u = nt.nodes.new("ShaderNodeUVMap"); d = nt.nodes.new("ShaderNodeVectorMath"); d.operation = "DISTANCE"; d.inputs[1].default_value = (.5, .5, 0); L(u.outputs[0], d.inputs[0]); mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = .28; mr.inputs["From Max"].default_value = .44; mr.inputs["To Min"].default_value = 1; mr.inputs["To Max"].default_value = .12; L(d.outputs["Value"], mr.inputs["Value"]); m3 = nt.nodes.new("ShaderNodeMath"); m3.operation = "MULTIPLY"; mn = nt.nodes.new("ShaderNodeMath"); mn.operation = "MINIMUM"; mn.inputs[1].default_value = .085; L(mu.outputs[0], mn.inputs[0]); L(mn.outputs[0], m3.inputs[0]); L(mr.outputs[0], m3.inputs[1]); L(m3.outputs[0], x.inputs[0])
    L(t.outputs[0], x.inputs[1]); L(g.outputs[0], x.inputs[2]); L(x.outputs[0], out.inputs[0]); m.surface_render_method = "BLENDED"; return m


def mesh(name, V, T, uv, mats, mi=None, smooth=True, corner=False):
    me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], T.tolist()); l = me.uv_layers.new(name="UVMap"); l.data.foreach_set("uv", (uv if corner else uv[T]).reshape(-1).astype("f4")); me.polygons.foreach_set("use_smooth", np.full(len(T), smooth))
    for m in mats: me.materials.append(m)
    if mi is not None: me.polygons.foreach_set("material_index", mi.astype("i4"))
    ob = bpy.data.objects.new(name, me); return ob


def bind(ob, arm, W=None, bones=None):
    arm.users_collection[0].objects.link(ob); ob.parent = arm; m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
    if W is None: ob.vertex_groups.new(name="head").add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
    else: K.weights(ob, W, bones)


def run(cid):
    S = REC[cid]; D = np.load(K.CACHE + f"/out/{cid}.npz"); bones = [str(b) for b in D["bones"]]; bpy.ops.wm.open_mainfile(filepath=K.BASE + f"/{cid}_rig.blend"); arm = bpy.data.objects["Armature"]
    mh = skin(cid, "head"); bodyt = os.path.exists(K.TEX + f"/{cid}_skin_body_BaseColor.jpg")
    if bodyt: mb = skin(cid, "body")
    else: mb, _, b = mat(f"{cid}_skin_body"); b.inputs["Base Color"].default_value = (.5, .33, .25, 1); b.inputs["Roughness"].default_value = .55
    mm, nt, b = mat(f"{cid}_mouth"); b.inputs["Base Color"].default_value = (.32, .10, .08, 1); b.inputs["Roughness"].default_value = .25
    ob = mesh(cid + "_body", D["V"], D["T"], D["uv"], [mh, mb, mm], D["mat"], corner=True); bind(ob, arm, D["W"], bones); K.hide_groups(ob, D["V"], D["W"], bones, D["heads"])
    # eyes
    me_, nt, b = mat(f"{cid}_eye"); c = tex(nt, K.TEX + f"/{cid}_eye_BaseColor.png"); n = tex(nt, K.TEX + f"/{cid}_eye_Normal.png", True); nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(n.outputs[0], nm.inputs[1]); nt.links.new(nm.outputs[0], b.inputs["Normal"]); nt.links.new(c.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .28; b.inputs["Subsurface Weight"].default_value = .25; b.inputs["Subsurface Radius"].default_value = (1, .5, .3); b.inputs["Subsurface Scale"].default_value = .0008; b.inputs["Coat Roughness"].default_value = .06; b.inputs["Coat IOR"].default_value = 1.38; uvn = nt.nodes.new("ShaderNodeUVMap"); vd = nt.nodes.new("ShaderNodeVectorMath"); vd.operation = "DISTANCE"; vd.inputs[1].default_value = (.5, .5, 0); nt.links.new(uvn.outputs[0], vd.inputs[0]); mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = .262; mr.inputs["From Max"].default_value = .285; mr.inputs["To Max"].default_value = .8; nt.links.new(vd.outputs["Value"], mr.inputs["Value"]); nt.links.new(mr.outputs[0], b.inputs["Coat Weight"]); nt.links.new(mr.outputs[0], b.inputs["Specular IOR Level"])      # the iris is seen through the cornea shell: only that one may reflect
    mc, mt = wet(f"{cid}_cornea", .02, True), wet(f"{cid}_tearline", .04); acc = {k: [[], [], [], 0] for k in range(1)}; Vs, Ts, Us, Ms, n0 = [], [], [], [], 0; P = D["P"]; ds = np.radians(S.get("squint", .6))
    for i, sd in enumerate((1, -1)):
        q = EY.meshes(D["eyec"][i], float(D["eyer"][i]), P[D[f"rim{i}"]], D[f"up{i}"], sd, sd * ds * -1)
        for k, s in (("ball", 0), ("caruncle", 0), ("fold", 0), ("cornea", 1), ("tear", 2)): v, t, u = q[k]; Vs.append(v); Ts.append(t + n0); Us.append(u); Ms.append(np.full(len(t), s)); n0 += len(v)
    e = mesh(cid + "_eyes", np.vstack(Vs), np.vstack(Ts), np.vstack(Us), [me_, mc, mt], np.concatenate(Ms)); bind(e, arm)
    q = np.load(K.CACHE + f"/out/{cid}_teeth.npz"); vt, tt, ut, tp = q["V"], q["T"], q["U"], K.TEX + f"/{cid}_mouth_BaseColor.jpg"; mo, nt, b = mat(f"{cid}_teeth"); c = tex(nt, tp); nt.links.new(c.outputs[0], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .18; b.inputs["Subsurface Weight"].default_value = .3; b.inputs["Subsurface Scale"].default_value = .001; o = mesh(cid + "_mouth", vt, tt, ut, [mo], corner=True); bind(o, arm)
    try:
        import hair; hair.attach(cid, S, D, arm, mesh, bind, mat, tex)
    except ImportError: print("(no hair yet)")
    arm["stage"] = 1; tr = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH"}
    bpy.ops.wm.save_as_mainfile(filepath=K.PARTS + f"/{cid}_body.blend", compress=True, relative_remap=True); bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_mainfile(compress=True); print("[assemble]", cid, tr, "total", sum(tr.values()))


if __name__ == "__main__":
    for c in sys.argv[sys.argv.index("--") + 1].split(","): run(c)

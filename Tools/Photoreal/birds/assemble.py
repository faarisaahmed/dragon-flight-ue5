"""Workshop meshes (npz) -> game files. Blender: bl.py --cpu assemble.py -- job.json
job: {"out": x.glb|x.fbx, "parts": [{"npz":..., "name":..., "loc": [x,y,z]}], "rig": {"name":..., "bones": [[name, head, tail, parent]...]}}"""
import json
import os
import sys

import bpy
import numpy as np


def material(name, base, fbx, cut=0.4):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.35

    def img(s, data):
        t = nt.nodes.new("ShaderNodeTexImage")
        p = base + s
        if not os.path.exists(p):
            p = p[:-4] + ".jpg"
        t.image = bpy.data.images.load(p, check_existing=True)
        if data:
            t.image.colorspace_settings.name = "Non-Color"
        return t
    c, n, o = img("_BaseColor.png", False), img("_Normal.png", True), img("_ORM.png", True)
    L = nt.links.new
    L(c.outputs["Color"], b.inputs["Base Color"])
    with open(bpy.path.abspath(c.image.filepath), "rb") as fh:
        head = fh.read(26)
    if head[:4] == b"\x89PNG" and head[25] in (4, 6):                       # Blender calls every picture 32 bit: ask the file. (Linked to an opaque one, the colour itself becomes the opacity.)
        if fbx:
            L(c.outputs["Alpha"], b.inputs["Alpha"])
        else:
            g = nt.nodes.new("ShaderNodeMath")
            g.operation = "GREATER_THAN"
            g.inputs[1].default_value = cut
            L(c.outputs["Alpha"], g.inputs[0])
            L(g.outputs[0], b.inputs["Alpha"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    L(n.outputs["Color"], nm.inputs["Color"])
    L(nm.outputs["Normal"], b.inputs["Normal"])
    if fbx:
        r = nt.nodes.new("ShaderNodeSeparateColor")
        L(o.outputs["Color"], r.inputs["Color"])
        L(r.outputs["Green"], b.inputs["Roughness"])
    else:
        r = nt.nodes.new("ShaderNodeSeparateColor")
        L(o.outputs["Color"], r.inputs["Color"])
        L(r.outputs["Green"], b.inputs["Roughness"])
        L(r.outputs["Blue"], b.inputs["Metallic"])
        gt = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        if not gt.interface.items_tree:
            gt.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
            gt.nodes.new("NodeGroupInput")
        g = nt.nodes.new("ShaderNodeGroup")
        g.node_tree = gt
        L(r.outputs["Red"], g.inputs["Occlusion"])
    m.use_backface_culling = False
    return m


def build(part, fbx):
    z = np.load(part["npz"])
    meta = json.loads(str(z["meta"]))
    v, n, uv, f, mi, W = (z[k] for k in ("v", "n", "uv", "f", "m", "W"))
    me = bpy.data.meshes.new(part["name"])
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.astype(np.float32).ravel())
    me.loops.add(f.size)
    me.loops.foreach_set("vertex_index", f.astype(np.int32).ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start", np.arange(0, f.size, 3, dtype=np.int32))
    me.polygons.foreach_set("material_index", mi.astype(np.int32))
    me.update(calc_edges=True)
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv[f.ravel()].astype(np.float32).ravel())
    for nme, base in zip(part.get("mats") or meta["mats"], part.get("tex") or meta["tex"]):
        me.materials.append(material(nme, base, fbx, part.get("cut", 0.4)))
    me.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
    me.normals_split_custom_set_from_vertices(n.astype(np.float32).tolist())
    me.update()
    ob = bpy.data.objects.new(part["name"], me)
    bpy.context.scene.collection.objects.link(ob)
    if part.get("loc"):
        ob.location = part["loc"]
    for i, b in enumerate(meta["bones"]):
        g = ob.vertex_groups.new(name=b)
        w = W[:, i]
        k = np.nonzero(w > 0.002)[0]
        q = np.round(w[k], 3)
        for x in np.unique(q):
            g.add(k[q == x].tolist(), float(x), "REPLACE")
    return ob


def rig(spec):
    arm = bpy.data.armatures.new(spec["name"])
    r = bpy.data.objects.new(spec["name"], arm)
    bpy.context.scene.collection.objects.link(r)
    bpy.context.view_layer.objects.active = r
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for n, h, t, p in spec["bones"]:
        b = arm.edit_bones.new(n)
        b.head, b.tail, b.roll = h, t, 0.0
        if p:
            b.parent = eb[p]
            b.use_connect = (b.head - eb[p].tail).length < 1e-4
        b.use_deform = n != "root"
        eb[n] = b
    bpy.ops.object.mode_set(mode="OBJECT")
    return r


def run(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    out = job["out"]
    fbx = out.endswith(".fbx")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    obs = [build(p, fbx) for p in job["parts"]]
    if job.get("join") and len(obs) > 1:
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.object.join()
        obs = obs[:1]
    if job.get("rig") is True:
        job["rig"] = json.loads(str(np.load(job["parts"][0]["npz"])["meta"]))["rig"]
    r = rig(job["rig"]) if job.get("rig") else None
    if r:
        for o in obs:
            o.parent = r
            o.modifiers.new("Armature", "ARMATURE").object = r
    for o in bpy.context.scene.objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = r or obs[0]
    if fbx:
        bpy.ops.export_scene.fbx(filepath=out, use_selection=True, add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE",
                                 apply_scale_options="FBX_SCALE_UNITS", armature_nodetype="NULL", path_mode="RELATIVE", embed_textures=False,
                                 use_armature_deform_only=False)
    else:
        bpy.ops.export_scene.gltf(filepath=out, use_selection=True, export_format="GLB", export_yup=True, export_apply=not r, export_image_format="AUTO",
                                  export_materials="EXPORT", export_normals=True, export_tangents=False, export_skins=bool(r), export_animations=False)
    print("[assemble]", out, sum(len(o.data.polygons) for o in obs), "tris", round(os.path.getsize(out) / 1e6, 2), "MB", flush=True)


for j in json.load(open(sys.argv[sys.argv.index("--") + 1])):
    run(j)

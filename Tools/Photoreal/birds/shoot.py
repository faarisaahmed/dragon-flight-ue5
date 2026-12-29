"""Bird portraits of the exported files, in studio.py's light. bl.py shoot.py -- shots.json
A shot: {"out", "files": [{"f", "loc", "rot": [deg], "pose": {bone: [x, y, z deg]}, "scale"}], "target", "dist", "az", "el", "lens", "light", "turn",
"ground": kind or "none", "ground_z", "perch": [[x, y, z, r]...] rocks whose top is at z, "fstop", "res", "samples", "trans": 0..1 light through the
feathers (the two-sided foliage shading the game material needs), "exposure"}"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Euler, Quaternion, Vector

import studio as S

ROOT = S.ROOT


def rock(x, y, z, r, seed=1, kind="dark_rock_02", flat=0.55):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=r)
    o = bpy.context.object
    rng = np.random.default_rng(seed)
    n = len(o.data.vertices)
    co = np.zeros(n * 3)
    o.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    d = co / r
    k = np.ones(n)
    for _ in range(46):                                        # chipped by random planes: a broken boulder
        a = rng.normal(size=3)
        a /= np.linalg.norm(a)
        h = rng.uniform(0.62, 0.9)
        t = d @ a
        k = np.where(t * k > h, h / np.maximum(t, 1e-6), k)
    co = d * (k * r)[:, None]
    co[:, 2] = np.minimum(co[:, 2] * 1.1, r * flat)
    for f, a in ((9, 0.03), (23, 0.014), (61, 0.006)):
        ph = rng.uniform(0, 6, (3, 3))
        co += d * (a * r * np.prod([np.sin(co @ ph[i] * f / r / 5 + i) for i in range(3)], 0))[:, None]
    co += [x, y, z - r * flat]
    o.data.vertices.foreach_set("co", co.ravel())
    for p in o.data.polygons:
        p.use_smooth = True
    m = S.pbr("rock", os.path.join(S.CACHE, "tex", kind), 0.5, coord="Object")
    o.data.materials.append(m)
    return o


def translucent(amount):
    for m in bpy.data.materials:
        if not m.use_nodes or m.name.startswith(("rock", "ground", "grey")):
            continue
        nt = m.node_tree
        b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if not b or not out or not b.inputs["Base Color"].links:
            continue
        src = b.inputs["Base Color"].links[0].from_socket
        t = nt.nodes.new("ShaderNodeBsdfTranslucent")
        nt.links.new(src, t.inputs["Color"])
        mx, hole, m2 = nt.nodes.new("ShaderNodeMixShader"), nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader")
        mx.inputs[0].default_value = amount
        base = os.path.splitext(bpy.path.abspath(src.node.image.filepath) if src.node.type == "TEX_IMAGE" else "")[0].replace("_BaseColor", "")
        if os.path.exists(base + "_Trans.png"):
            ti = nt.nodes.new("ShaderNodeTexImage")
            ti.image = bpy.data.images.load(base + "_Trans.png")
            ti.image.colorspace_settings.name = "Non-Color"
            k = nt.nodes.new("ShaderNodeMath")
            k.operation = "MULTIPLY"
            k.inputs[1].default_value = amount
            nt.links.new(ti.outputs["Color"], k.inputs[0])
            nt.links.new(k.outputs[0], mx.inputs[0])
        elif src.node.type == "TEX_IMAGE" and base.endswith("_Head"):
            mx.inputs[0].default_value = 0                                   # the game's head material is opaque
        nt.links.new(b.outputs[0], mx.inputs[1])
        nt.links.new(t.outputs[0], mx.inputs[2])
        if b.inputs["Alpha"].links:
            a = b.inputs["Alpha"].links[0].from_socket
            nt.links.new(a, m2.inputs[0])
            nt.links.new(hole.outputs[0], m2.inputs[1])
            nt.links.new(mx.outputs[0], m2.inputs[2])
            nt.links.remove(b.inputs["Alpha"].links[0])
            b.inputs["Alpha"].default_value = 1
            nt.links.new(m2.outputs[0], out.inputs["Surface"])
        else:
            nt.links.new(mx.outputs[0], out.inputs["Surface"])


def clip_alpha():
    """FBX carries the alpha as a blend: make it the hard cut the game's masked material makes."""
    for m in bpy.data.materials:
        if m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED" and n.inputs["Alpha"].links:
                    s = n.inputs["Alpha"].links[0].from_socket
                    if s.node.type == "TEX_IMAGE":
                        g = m.node_tree.nodes.new("ShaderNodeMath")
                        g.operation = "GREATER_THAN"
                        g.inputs[1].default_value = 0.4
                        m.node_tree.links.new(s, g.inputs[0])
                        m.node_tree.links.new(g.outputs[0], n.inputs["Alpha"])


def swing(rig, spec):
    """Pose with rotations given in the armature's own axes (x roll/raise, y pitch, z yaw), parents first."""
    for b in rig.pose.bones:
        b.rotation_mode = "QUATERNION"
    for b in rig.data.bones:
        if b.name in spec:
            r = Euler([math.radians(v) for v in spec[b.name]]).to_quaternion()
            q = b.matrix_local.to_quaternion()
            rig.pose.bones[b.name].rotation_quaternion = q.inverted() @ r @ q
    bpy.context.view_layer.update()


def shot(d):
    S.reset()
    S.cycles(tuple(d.get("res", (1280, 720))), d.get("samples", 64))
    for f in d["files"]:
        p = os.path.join(ROOT, f["f"])
        obs = S.load(p)
        tops = [o for o in obs if not o.parent]
        e = bpy.data.objects.new("place", None)
        bpy.context.scene.collection.objects.link(e)
        bpy.context.view_layer.update()
        for o in tops:
            m = o.matrix_world.copy()
            o.parent = e
            o.matrix_world = m
        for o in obs:
            if o.type == "ARMATURE" and f.get("pose"):
                swing(o, f["pose"])
        e.location = f.get("loc", (0, 0, 0))
        e.rotation_euler = [math.radians(v) for v in f.get("rot", (0, 0, 0))]
        e.scale = (f.get("scale", 1),) * 3
    clip_alpha()
    if d.get("trans"):
        translucent(d["trans"])
    for i, r in enumerate(d.get("perch", [])):
        rock(*r[:4], seed=int(r[4]) if len(r) > 4 else 3 + i, flat=r[5] if len(r) > 5 else 0.55)
    if d.get("ground", "turf") != "none":
        S.ground(d.get("ground", "turf"), z=d.get("ground_z", 0.0))
    S.world(d.get("light", "overcast"), d.get("turn"))
    bpy.context.scene.view_settings.exposure += d.get("exposure", 0)
    c = S.camera(d["target"], d["dist"], d.get("az", 90), d.get("el", 5), d.get("lens", 85), d.get("fstop"))
    if d.get("under"):
        a, e = math.radians(d["az"]), math.radians(d["el"])
        t = Vector(d["target"])
        c.location = t + d["dist"] * Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        c.rotation_euler = (t - c.location).to_track_quat("-Z", "Y").to_euler()
    S.render(os.path.join(ROOT, d["out"]))


# (heads are opaque)
for q in json.load(open(sys.argv[sys.argv.index("--") + 1])):
    shot(q)

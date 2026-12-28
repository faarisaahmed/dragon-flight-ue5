"""Quick clay look at raw scan files. bl.py view.py -- out.png file.obj[:normal.jpg] ... """
import os, sys, math
import bpy, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import studio as S
a = sys.argv[sys.argv.index("--") + 1:]
out = a[0]
S.reset(); S.cycles((900, 900), 32); S.world("low")
for i, f in enumerate(a[1:]):
    p, _, n = f.partition(":")
    for o in list(bpy.data.objects):
        if o.type != "CAMERA": bpy.data.objects.remove(o)
    if p.lower().endswith("obj"): bpy.ops.wm.obj_import(filepath=p)
    else: bpy.ops.import_scene.gltf(filepath=p)
    obs = [o for o in bpy.data.objects if o.type == "MESH"]
    lo, hi = S.bounds(obs); print("BOUNDS", p, lo, hi, [len(o.data.vertices) for o in obs])
    m = bpy.data.materials.new("c"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.5, .4, .35, 1); b.inputs["Roughness"].default_value = .5
    if n:
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(n); t.image.colorspace_settings.name = "Non-Color"
        nm = m.node_tree.nodes.new("ShaderNodeNormalMap"); m.node_tree.links.new(t.outputs[0], nm.inputs[1]); m.node_tree.links.new(nm.outputs[0], b.inputs["Normal"])
    for o in obs: o.data.materials.clear(); o.data.materials.append(m)
    for az in (0, 90):
        S.camera((lo + hi) / 2, (hi - lo).length * 1.6, az, 0, 60); bpy.context.scene.camera.data.clip_end = 1e6
        S.render(f"{out}_{i}_{az}.png")

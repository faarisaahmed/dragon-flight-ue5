"""Clay look at a npz of meshes: peek.py -- in.npz out.png [views az,az] [cx,cy,cz,dist] [res]"""
import os, sys
import bpy, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import studio as S
a = sys.argv[sys.argv.index("--") + 1:]
z = np.load(a[0])
S.reset(); S.cycles((640, 900), 32); S.world("overcast")
COL = [(0.45, 0.33, 0.27), (0.35, 0.3, 0.25), (0.25, 0.27, 0.32), (0.4, 0.2, 0.15), (0.3, 0.33, 0.25), (0.5, 0.45, 0.35), (0.2, 0.2, 0.2)]
objs = []
for i, n in enumerate(z["names"]):
    me = bpy.data.meshes.new(str(n)); me.from_pydata(z[f"x{i}"].tolist(), [], z[f"f{i}"].tolist()); me.shade_smooth()
    o = bpy.data.objects.new(str(n), me); bpy.context.scene.collection.objects.link(o); objs.append(o)
    m = bpy.data.materials.new(str(n)); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = COL[i % len(COL)] + (1,); b.inputs["Roughness"].default_value = 0.85; me.materials.append(m)
S.ground("grey")
azs = [float(v) for v in a[2].split(",")] if len(a) > 2 else [-20, 90, 160]
if len(a) > 3 and a[3] != "-":
    c = [float(v) for v in a[3].split(",")]
else:
    c = [0, -0.03, 0.88, 3.4]
ps = []
for k, az in enumerate(azs):
    S.camera(c[:3], c[3], az, 6, 60); p = a[1].replace(".png", f"_{k}.png"); S.render(p); ps.append(p)
ims = []
for p in ps:
    im = bpy.data.images.load(p); q = np.empty(im.size[0] * im.size[1] * 4, "f4"); im.pixels.foreach_get(q); ims.append(q.reshape(im.size[1], im.size[0], 4)); os.remove(p)
w = np.concatenate(ims, 1); o = bpy.data.images.new("s", w.shape[1], w.shape[0]); o.pixels.foreach_set(w.ravel()); o.filepath_raw = a[1]; o.file_format = "PNG"; o.save()

"""Look at the CC0 scans we build from, in clay and in colour: bl.py scanview.py -- out.png gltf az el [clay]"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bpy, studio as S
a = sys.argv[sys.argv.index("--") + 1:]
out, items = a[0], a[1:]
for it in items:
    f, az, el, clay = it.split(":")
    S.reset(); S.cycles((1600, 700), 32)
    o = S.load(f)
    if clay == "1":
        m = bpy.data.materials.new("c"); m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.3, .3, .3, 1)
        for q in o:
            if q.type == "MESH":
                q.data.materials.clear(); q.data.materials.append(m)
    S.world("sun", 60)
    lo, hi = S.bounds(o)
    c = (lo + hi) / 2
    S.camera(c, max((hi.x - lo.x) * 1.25, (hi.z - lo.z) * 3), float(az), float(el), 40)
    S.render(f"{out}_{os.path.basename(f)[:-8]}_{az}_{clay}.png")

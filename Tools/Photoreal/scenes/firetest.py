"""kit.fire() by itself under the dusk sky, four seeds side by side, seen as picture 6a sees the hearth.   DEV=CPU bl.py --cpu scenes/firetest.py -- out.png"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K  # noqa: E402

out = os.path.abspath(sys.argv[-1]); K.begin((1200, 420), 32); K.sky("dusk", heading=292., strength=.5, exposure=.45, haze=14000., H=500., eye=102.)
bpy.ops.mesh.primitive_plane_add(size=900); m = bpy.data.materials.new("g"); m.use_nodes = True; m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.02, .02, .012, 1); bpy.context.object.data.materials.append(m)
for i, seed in enumerate((3, 4, 5, 6)):
    k = 1.7 * (i - 1.5); x, z = .433 * k, .90 * k; K.put("hearth", K.T(x, z, 0)); K.fire((x, z, .10), .27, .85, .95, seed, lamp=330.)
K.embers(5.); K.camera(7.9, -3.8, 1.6, 244.3, -8., 46); K.S.render(out)

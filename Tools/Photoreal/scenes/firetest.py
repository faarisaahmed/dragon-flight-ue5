"""One look at kit.fire() by itself under the dusk sky.   DEV=CPU bl.py --cpu scenes/firetest.py -- out.png"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K  # noqa: E402

out = os.path.abspath(sys.argv[-1]); K.begin((800, 400), 24); K.sky("dusk", heading=292., strength=.5, exposure=.45, haze=14000., H=500., eye=102.)
bpy.ops.mesh.primitive_plane_add(size=60); m = bpy.data.materials.new("g"); m.use_nodes = True; m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.02, .02, .012, 1); bpy.context.object.data.materials.append(m)
K.put("hearth", K.T(0, 0, 0)); K.embers(5.)
K.fire((0, 0, .10), .27, .85, .95, 3, lamp=330.); K.fire((1.5, 0, .10), .27, .85, .95, 1, lamp=330.); K.fire((-1.3, 0, .2), .17, .5, .7, 2., lamp=170.)
K.camera(0, 5.5, 1.45, 0., -11., 55); K.S.render(out)

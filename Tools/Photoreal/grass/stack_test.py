"""Is the land material small enough for Cycles?   bl.py grass/stack_test.py
Cycles keeps the values a shader still needs in a stack of 255 numbers. Too many: "out of SVM stack space, shader too big", and the ground is black. The fullest case is the wet lane: land, grass, worn earth and puddles.
It takes three pictures of a plane with that material (grass as before, dry, wet) and stops with an error if one is black. Run it after every change of far.py or of kit.py's land_material."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scenes"))
import bpy  # noqa: E402
import kit as K  # noqa: E402
import numpy as np  # noqa: E402


class Fake:
    wear = K.Raster(0., 0., 200., 256)

    def worn(s, x, z):
        return np.clip(np.sin(x / 9.) * np.cos(z / 7.), 0, 1).astype("f4")

    def height(s, x, z):
        return .05 * np.sin(x) * np.cos(z)


out = os.path.join(HERE, "..", "..", "..", "Data", "Photoreal", "_cache", "grass"); os.makedirs(out, exist_ok=True); bad = 0
for name, old, wet, tide in (("as before", 1, .5, False), ("dry", 0, 0., False), ("wet", 0, .5, False), ("wet, tide", 0, .5, True)):
    os.environ.pop("OLDGRASS", None); os.environ.pop("NEWGRASS", None); os.environ["OLDGRASS" if old else "NEWGRASS"] = "1"; K.begin((160, 90), 16); K.MATS.clear(); K.BASE.clear(); K.sky(haze=14000., H=500., eye=2., light="overcast", exposure=.8)
    m = K.land_material(Fake(), wet=wet, tide=tide); bpy.ops.mesh.primitive_plane_add(size=180., location=(0, 0, 6)); bpy.context.object.data.materials.append(m); c = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", c); bpy.context.scene.collection.objects.link(o); o.location = (0, -60, 20); o.rotation_euler = (1.0, 0, 0); bpy.context.scene.camera = o; K.haze_all()
    f = os.path.join(out, "stack_test.png"); K.S.render(f); im = bpy.data.images.load(f, check_existing=False); a = np.array(im.pixels[:]).reshape(90, 160, -1)[..., :3]; os.remove(f); v = a[:60].mean((0, 1)); bad += v.max() < .02; print("STACK", name, v.round(4), "BLACK" if v.max() < .02 else "ok", flush=True)
assert not bad, "the land material is too big for Cycles"

"""Is the land material small enough for Cycles?   bl.py --cpu grass/stack_test.py [-- case ...]
Cycles keeps the values a shader still needs in a stack of 255 numbers. Too many: "out of SVM stack space, shader too big", and the ground is black. The fullest case is the wet lane: land, grass, worn earth and puddles.
It takes pictures of a plane with that material and stops with an error if one is black, or if the new grass does not show. Run it after every change of far.py or of kit.py's land_material."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scenes"))
import bpy  # noqa: E402
import kit as K  # noqa: E402
import numpy as np  # noqa: E402


X, Z = 13100., 17650.                                                                       # pasture at Ketilshofn: the old and the new grass must differ in the picture


class Fake:
    wear = K.Raster(X, Z, 200., 256)

    def worn(s, x, z):
        return np.clip(np.sin(x / 9.) * np.cos(z / 7.), 0, 1).astype("f4")

    def height(s, x, z):
        return .05 * np.sin(x) * np.cos(z)


class Own(Fake):                                                                                # paths/lay.py draws the ways with faces and a material of their own: no worn earth in the land
    wear = None


CASES = (("as before", Fake, 1, .5, False), ("no ways, dry", Own, 0, 0., False), ("own ways, wet", Own, 0, .5, False), ("own ways, wet, tide", Own, 0, .5, True), ("old ways, dry", Fake, 0, 0., False), ("old ways, wet", Fake, 0, .5, False), ("old ways, wet, tide", Fake, 0, .5, True), ("steep, wet", Own, 0, .5, False))
out = os.path.join(HERE, "..", "..", "..", "Data", "Photoreal", "_cache", "grass"); os.makedirs(out, exist_ok=True); bad = []; seen = {}
ONLY = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []                          # one or more case names, for a quick look
for name, land, old, wet, tide in CASES:
    if ONLY and name not in ONLY:
        continue
    print("CASE", name, flush=True); os.environ.pop("OLDGRASS", None)
    if old:
        os.environ["OLDGRASS"] = "1"
    K.begin((160, 90), 16); K.MATS.clear(); K.BASE.clear(); K.sky(haze=14000., H=500., eye=89., light="overcast", exposure=.8)
    K.lowland.SIDE = name.startswith("steep"); m = K.land_material(land(), wet=wet, tide=tide); K.lowland.SIDE = False; bpy.ops.mesh.primitive_plane_add(size=180., location=(X, -Z, 75)); me = bpy.context.object.data; me.materials.append(m); me.attributes.new("bn", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", [0., 0., 1.] * len(me.vertices)); c = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", c); bpy.context.scene.collection.objects.link(o); o.location = (X, -Z - 60, 89); o.rotation_euler = (1.0, 0, 0); bpy.context.scene.camera = o; K.haze_all()
    f = os.path.join(out, "stack_test.png"); K.S.render(f); im = bpy.data.images.load(f, check_existing=False); a = np.array(im.pixels[:]).reshape(90, 160, -1)[..., :3]; os.remove(f); v = a[:60].mean((0, 1)); bad += [name] * bool(v.max() < .02); seen[name] = v; print("STACK", name, v.round(4), "BLACK" if v.max() < .02 else "ok", flush=True)
assert ONLY or abs(seen["as before"] - seen["own ways, wet"]).max() > .004, "the new grass is not in the picture"
assert not bad, f"the land material is too big for Cycles: {bad}"

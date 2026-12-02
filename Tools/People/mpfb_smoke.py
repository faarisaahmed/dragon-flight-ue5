"""
Headless MPFB smoke test: builds one islander man with the game_engine rig (UE-mannequin bone
names), real CC0 skin, eyes, brows, lashes, hair, beard and base clothes; renders a front and a
side view; exports FBX + glTF so the importer side can be checked.

    python3 Tools/People/run_blender.py Tools/People/mpfb_smoke.py -- [--out Data/People/smoke] [--no-export]

Must run with the private Blender user dir (run_blender.py sets BLENDER_USER_*), so MPFB and the
asset packs installed by fetch_people.py are found and the user's own Blender config is untouched.
"""
import argparse
import math
import os
import sys

import addon_utils
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out", default="Data/People/smoke")
ap.add_argument("--no-export", action="store_true")
ap.add_argument("--samples", type=int, default=32)
a = ap.parse_args(argv)
OUT = os.path.abspath(a.out)
os.makedirs(OUT, exist_ok=True)

# The extension is enabled in the private prefs; make sure it is loaded in this session.
mod = "bl_ext.user_default.mpfb"
if mod not in {m.__name__ for m in addon_utils.modules()} or not addon_utils.check(mod)[1]:
    addon_utils.enable(mod, default_set=True)
import importlib
mpfb = importlib.import_module(mod)
HumanService = importlib.import_module(mod + ".services.humanservice").HumanService
ObjectService = importlib.import_module(mod + ".services.objectservice").ObjectService

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

info = HumanService._create_default_human_info_dict()
info["name"] = "islander_m01"
info["phenotype"].update({"gender": 1.0, "age": 0.62, "muscle": 0.62, "weight": 0.55, "height": 0.55,
                          "proportions": 0.6, "race": {"caucasian": 0.9, "asian": 0.05, "african": 0.05}})
info["rig"] = "game_engine"
info["eyes"] = "high-poly/high-poly.mhclo"
info["eyebrows"] = "eyebrow010/eyebrow010.mhclo"
info["eyelashes"] = "eyelashes02/eyelashes02.mhclo"
info["teeth"] = "teeth_base/teeth_base.mhclo"
info["tongue"] = "tongue01/tongue01.mhclo"
info["hair"] = "short02/short02.mhclo"
info["proxy"] = ""
info["clothes"] = ["rehmanpolanski_beard_viking/rehmanpolanski_beard_viking.mhclo",
                   "toigo_fisherman_sweater/toigo_fisherman_sweater.mhclo",
                   "toigo_wool_pants/toigo_wool_pants.mhclo",
                   "culturalibre_male_boots/culturalibre_male_boots.mhclo"]
info["skin_mhmat"] = "jartur69_middleage_slavic_male_with_genitals_and_beard/jartur69_middleage_slavic_male_with_genitals_and_beard.mhmat"
info["skin_material_type"] = "ENHANCED_SSS"
info["eyes_material_type"] = "PROCEDURAL_EYES"
settings = HumanService.get_default_deserialization_settings()
settings["subdiv_levels"] = 0
settings["scale"] = 0.1
basemesh = HumanService.deserialize_from_dict(info, settings)

rig = ObjectService.find_object_of_type_amongst_nearest_relatives(basemesh, "Skeleton")
objs = [o for o in bpy.data.objects]
print("[smoke] objects:", ", ".join(f"{o.name}({o.type})" for o in objs))
if rig:
    print("[smoke] rig:", rig.name, len(rig.data.bones), "bones:", " ".join(b.name for b in rig.data.bones))
meshes = [o for o in objs if o.type == "MESH"]
tris = 0
for o in meshes:
    o.data.calc_loop_triangles()
    tris += len(o.data.loop_triangles)
    print(f"[smoke] mesh {o.name}: {len(o.data.vertices)} v, {len(o.data.loop_triangles)} tris, "
          f"mats {[m.name for m in o.data.materials if m]}, parent {o.parent.name if o.parent else None}, "
          f"mods {[m.type for m in o.modifiers]}")
zs = [(o.matrix_world @ v.co).z for v in basemesh.data.vertices for o in [basemesh]]
print(f"[smoke] total tris {tris}; body height {max(zs) - min(zs):.3f} m (min z {min(zs):.3f})")

# Render: front and side, simple three-point light.
scn = bpy.context.scene
scn.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
scn.render.resolution_x, scn.render.resolution_y = 800, 1000
try:
    scn.eevee.taa_render_samples = a.samples
except Exception:
    pass
scn.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scn.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.45, 0.5, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
scn.world = world
for name, loc, energy, size in (("key", (2.5, -3, 3.2), 900, 1.5), ("fill", (-3, -2, 2), 300, 3), ("rim", (0, 3, 3), 600, 1)):
    L = bpy.data.lights.new(name, "AREA")
    L.energy, L.size = energy, size
    ob = bpy.data.objects.new(name, L)
    ob.location = loc
    scn.collection.objects.link(ob)
    d = -ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scn.collection.objects.link(cam)
scn.camera = cam
cam.data.lens = 70
for tag, ang, z, dist in (("front", 0, 0.95, 5.2), ("side", 90, 0.95, 5.2), ("face", 20, 1.62, 1.4)):
    r = math.radians(ang)
    cam.location = (dist * math.sin(r), -dist * math.cos(r), z)
    cam.rotation_euler = (math.radians(90), 0, r)
    scn.render.filepath = os.path.join(OUT, f"smoke_{tag}.png")
    bpy.ops.render.render(write_still=True)
    print("[smoke] wrote", scn.render.filepath)

if not a.no_export:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "islander_m01.blend"))
    bpy.ops.object.select_all(action="DESELECT")
    for o in [rig] + [m for m in meshes]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, "islander_m01.fbx"), use_selection=True,
                             add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE",
                             apply_scale_options="FBX_SCALE_UNITS", armature_nodetype="NULL")
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "islander_m01.glb"), use_selection=True,
                              export_format="GLB", export_animations=False)
    for f in sorted(os.listdir(OUT)):
        print(f"[smoke] out {f} {os.path.getsize(os.path.join(OUT, f)) / 1e6:.1f} MB")
print("[smoke] OK")

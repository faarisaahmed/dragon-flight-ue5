"""
The people rig contract. Builds the reference islander (MPFB 2, `game_engine` rig, body only, CC0)
at the hunters' 1.78 m, saves it as the retarget target, and writes Data/People/rig_spec.json:
every bone (parent, rest head/tail/roll, armature-space rest matrix), the semantic joint map the
retargeter uses, the foot contact points measured from the skin (heel, ball, toe tip, sole) and
the export settings every people FBX (bodies and clips) must share so they land on one USkeleton.

    python3 Tools/People/run_blender.py Tools/People/rig_spec.py -- [--height-m 1.78] [--out Data/People]

Writes Data/People/rig_ref.blend (the body + rig the clip previews are rendered with),
Data/People/rig_spec.json and Data/People/Previews/rig_ref.png.
"""
import argparse
import importlib
import json
import math
import os
import sys

import addon_utils
import bpy
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out", default="Data/People")
ap.add_argument("--height-m", type=float, default=1.78)
a = ap.parse_args(argv)
OUT = os.path.abspath(a.out)
os.makedirs(os.path.join(OUT, "Previews"), exist_ok=True)

mod = "bl_ext.user_default.mpfb"
if mod not in {m.__name__ for m in addon_utils.modules()} or not addon_utils.check(mod)[1]:
    addon_utils.enable(mod, default_set=True)
HumanService = importlib.import_module(mod + ".services.humanservice").HumanService
ObjectService = importlib.import_module(mod + ".services.objectservice").ObjectService


def build(height):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    info = HumanService._create_default_human_info_dict()
    info["name"] = "people_ref"
    info["phenotype"].update({"gender": 1.0, "age": 0.55, "muscle": 0.6, "weight": 0.55, "height": height,
                              "proportions": 0.6, "race": {"caucasian": 0.9, "asian": 0.05, "african": 0.05}})
    info["rig"] = "game_engine"
    for k in ("eyes", "eyebrows", "eyelashes", "teeth", "tongue", "hair", "proxy"):
        info[k] = ""
    info["clothes"] = []
    info["skin_mhmat"] = ""
    st = HumanService.get_default_deserialization_settings()
    st["subdiv_levels"] = 0
    st["scale"] = 0.1
    body = HumanService.deserialize_from_dict(info, st)
    rig = ObjectService.find_object_of_type_amongst_nearest_relatives(body, "Skeleton")
    return body, rig


def stature(body):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    zs = np.array([(body.matrix_world @ v.co).z for v in ev.data.vertices])
    return float(zs.max() - zs.min()), float(zs.min())


# MPFB "height" is a slider, not metres: bisect it to the wanted stature.
lo, hi = 0.3, 1.0
body, rig = build(0.65)
for _ in range(7):
    mid = (lo + hi) / 2
    body, rig = build(mid)
    h, _z = stature(body)
    print(f"[rig] height slider {mid:.4f} -> {h:.4f} m")
    if h < a.height_m:
        lo = mid
    else:
        hi = mid
body, rig = build((lo + hi) / 2)
H, zmin = stature(body)
print(f"[rig] final stature {H:.4f} m, min z {zmin:.4f}")
rig.name = "Armature"          # UE drops an FBX armature node named "Armature" (no extra root bone)
rig.data.name = "Armature"
body.name = "people_ref_body"

bones = {}
for b in rig.data.bones:
    M = b.matrix_local
    bones[b.name] = {
        "parent": b.parent.name if b.parent else None,
        "head": [round(x, 6) for x in b.head_local],
        "tail": [round(x, 6) for x in b.tail_local],
        "roll_matrix": [[round(M[r][c], 6) for c in range(4)] for r in range(4)],
        "length": round(b.length, 6),
        "connected": b.use_connect,
    }
order = [b.name for b in rig.data.bones]          # parents before children


def H_(n):
    return Vector(bones[n]["head"])


def T_(n):
    return Vector(bones[n]["tail"])


# Foot contact points from the skin: vertices dominated by foot_x / ball_x.
dg = bpy.context.evaluated_depsgraph_get()
me = body.evaluated_get(dg).data
vg = {g.index: g.name for g in body.vertex_groups}
contact = {}
for side in ("l", "r"):
    foot_pts, ball_pts = [], []
    for v in me.vertices:
        w = {vg[g.group]: g.weight for g in v.groups if g.group in vg and vg[g.group] in rig.data.bones}
        if not w:
            continue
        top = max(w, key=w.get)
        p = body.matrix_world @ v.co
        if top == f"foot_{side}":
            foot_pts.append(p)
        elif top == f"ball_{side}":
            ball_pts.append(p)
    fp = np.array([tuple(p) for p in foot_pts])
    bp = np.array([tuple(p) for p in ball_pts])
    allp = np.vstack([fp, bp])
    sole = float(allp[:, 2].min())
    # The figure faces -Y: the heel is the largest Y among the low foot vertices, the toe tip the smallest.
    low = allp[allp[:, 2] < sole + 0.025]
    heel = low[low[:, 1] > np.percentile(low[:, 1], 95)].mean(0)
    toe = low[low[:, 1] < np.percentile(low[:, 1], 3)].mean(0)
    heel[2] = toe[2] = sole
    ball_head = H_(f"ball_{side}")
    ballc = np.array([ball_head.x, ball_head.y, sole])
    contact[side] = {"sole_z": sole, "heel": heel.round(5).tolist(), "ball": ballc.round(5).tolist(),
                     "toe": toe.round(5).tolist(), "foot_len": float(heel[1] - toe[1]),
                     "ankle": [round(x, 5) for x in H_(f"foot_{side}")]}
    print(f"[rig] foot {side}: sole {sole:.4f}, heel {heel.round(3)}, ball {ballc.round(3)}, toe {toe.round(3)}, "
          f"ankle {tuple(round(x, 3) for x in H_(f'foot_{side}'))}")

thigh_l, calf_l, foot_l = H_("thigh_l"), H_("calf_l"), H_("foot_l")
leg_len = (calf_l - thigh_l).length + (foot_l - calf_l).length
hip_h = (H_("thigh_l").z + H_("thigh_r").z) / 2 - contact["l"]["sole_z"]
arm = {s: {"upper": (H_(f"lowerarm_{s}") - H_(f"upperarm_{s}")).length,
           "fore": (H_(f"hand_{s}") - H_(f"lowerarm_{s}")).length} for s in ("l", "r")}
up_dir = (H_("lowerarm_l") - H_("upperarm_l")).normalized()
arm_angle = math.degrees(math.acos(max(-1, min(1, -up_dir.z))))
print(f"[rig] leg {leg_len:.4f} m, hip height {hip_h:.4f} m, upper arm {arm['l']['upper']:.3f}, forearm "
      f"{arm['l']['fore']:.3f}, rest arm abduction {arm_angle:.1f} deg from hanging")

spec = {
    "about": "The shared people skeleton (MPFB 2.0.18 game_engine rig, UE4-mannequin bone names) at the "
             "reference stature. Written by Tools/People/rig_spec.py; read by Tools/People/retarget.py. "
             "Blender frame: metres, Z up, the figure faces -Y, its left is +X.",
    "rig": "game_engine",
    "mpfb_version": "2.0.18",
    "stature_m": round(H, 4),
    "height_slider": round((lo + hi) / 2, 5),
    "phenotype": {"gender": 1.0, "age": 0.55, "muscle": 0.6, "weight": 0.55, "proportions": 0.6},
    "ground_z": round(min(contact["l"]["sole_z"], contact["r"]["sole_z"]), 5),
    "hip_height_m": round(hip_h, 4),
    "leg_length_m": round(leg_len, 4),
    "arm": arm,
    "rest_arm_abduction_deg": round(arm_angle, 1),
    "forward": [0, -1, 0],
    "left": [1, 0, 0],
    "up": [0, 0, 1],
    "bone_order": order,
    "bones": bones,
    "foot_contact": contact,
    "semantic": {
        "pelvis": "pelvis", "spine": ["spine_01", "spine_02", "spine_03"], "neck": "neck_01", "head": "head",
        "clavicle": {"l": "clavicle_l", "r": "clavicle_r"}, "upperarm": {"l": "upperarm_l", "r": "upperarm_r"},
        "lowerarm": {"l": "lowerarm_l", "r": "lowerarm_r"}, "hand": {"l": "hand_l", "r": "hand_r"},
        "thigh": {"l": "thigh_l", "r": "thigh_r"}, "calf": {"l": "calf_l", "r": "calf_r"},
        "foot": {"l": "foot_l", "r": "foot_r"}, "ball": {"l": "ball_l", "r": "ball_r"},
    },
    "export": {
        "format": "FBX 7.4 binary (Blender exporter)",
        "armature_object_name": "Armature",
        "options": {"add_leaf_bones": False, "apply_scale_options": "FBX_SCALE_UNITS", "axis_forward": "-Z",
                    "axis_up": "Y", "primary_bone_axis": "Y", "secondary_bone_axis": "X",
                    "armature_nodetype": "NULL", "bake_anim_simplify_factor": 0.0, "fps": 30},
        "note": "Bodies and clips must use these settings and the armature object name 'Armature' so UE 5.8 "
                "Interchange builds one USkeleton (Root is the skeleton root) and every UAnimSequence binds to it.",
    },
}
json.dump(spec, open(os.path.join(OUT, "rig_spec.json"), "w"), indent=1)
print("[rig] wrote", os.path.join(OUT, "rig_spec.json"))

# Previews: rest pose front + side, Workbench.
scn = bpy.context.scene
scn.render.engine = "BLENDER_WORKBENCH"
scn.display.shading.light = "STUDIO"
scn.display.shading.show_cavity = True
scn.render.resolution_x, scn.render.resolution_y = 500, 700
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scn.collection.objects.link(cam)
scn.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 2.1
rig.data.display_type = "STICK"
rig.show_in_front = True
for tag, ang in (("front", 0), ("side", 90)):
    r = math.radians(ang)
    cam.location = (6 * math.sin(r), -6 * math.cos(r), 0.92)
    cam.rotation_euler = (math.radians(90), 0, r)
    scn.render.filepath = os.path.join(OUT, "Previews", f"rig_ref_{tag}.png")
    bpy.ops.render.render(write_still=True)
bpy.data.objects.remove(cam, do_unlink=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "rig_ref.blend"))
print("[rig] OK")

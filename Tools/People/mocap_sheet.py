"""
Mocap review sheet: imports a BVH, builds a capsule figure on its bones, renders a contact sheet
(N frames, side + front view, ground grid, foot trails) and prints animator metrics:
foot-plant slide while in contact, contact ratio, pelvis bob, head stability, shoulder-vs-hip
counter-rotation and arm swing amplitude.

    python3 Tools/People/run_blender.py Tools/People/mocap_sheet.py -- <clip.bvh> <out.png>
        [--frames 12] [--start s] [--end s] [--view side|front|both] [--json out.json]

Bone roles are found by name for the three skeletons we fetch (CMU: lfoot/ltoes/head/lowerback;
100STYLE: LeftAnkle/LeftToe/Head/Chest; ACCAD: LeftFoot/LeftToeBase/Head/Spine...).
"""
import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("bvh")
ap.add_argument("out")
ap.add_argument("--frames", type=int, default=12)
ap.add_argument("--start", type=float, default=None, help="seconds")
ap.add_argument("--end", type=float, default=None, help="seconds")
ap.add_argument("--view", default="both")
ap.add_argument("--json", default=None)
ap.add_argument("--scale", type=float, default=0.0, help="0 = auto (cm or inch -> m)")
ap.add_argument("--title", default="")
a = ap.parse_args(argv)

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene


def detect_scale(path):
    """BVH units vary: CMU-converted and 100STYLE are cm, ACCAD is inches. Use leg length."""
    import re
    txt = open(path, errors="replace").read(200000)
    offs = [tuple(map(float, m.groups())) for m in re.finditer(r"OFFSET\s+(\S+)\s+(\S+)\s+(\S+)", txt)]
    ys = sorted(abs(o[1]) for o in offs)
    leg = sum(ys[-4:])  # roughly thigh+shin(x2)
    # a human thigh+shin is ~0.85-0.95 m; two legs' worth in the top-4 -> ~1.8 m
    if leg > 60:   # cm
        return 0.01
    if leg > 25:   # inches
        return 0.0254
    return 1.0


S = a.scale or detect_scale(a.bvh)
bpy.ops.import_anim.bvh(filepath=a.bvh, global_scale=S, axis_forward="-Z", axis_up="Y",
                        rotate_mode="NATIVE", use_fps_scale=False, update_scene_fps=True,
                        update_scene_duration=True)
arm = bpy.context.selected_objects[0]
fps = scn.render.fps / scn.render.fps_base
f0, f1 = scn.frame_start, scn.frame_end
if a.start is not None:
    f0 = max(f0, int(round(a.start * fps)) + 1)
if a.end is not None:
    f1 = min(f1, int(round(a.end * fps)) + 1)

names = [b.name for b in arm.pose.bones]
low = {n.lower(): n for n in names}


def find(*cands):
    for c in cands:
        for ln, n in low.items():
            if ln == c:
                return n
    for c in cands:
        for ln, n in low.items():
            if c in ln:
                return n
    return None


R = {
    "lfoot": find("lfoot", "leftfoot", "leftankle", "l_foot"),
    "rfoot": find("rfoot", "rightfoot", "rightankle", "r_foot"),
    "ltoe": find("ltoes", "lefttoebase", "lefttoe", "l_toe"),
    "rtoe": find("rtoes", "righttoebase", "righttoe", "r_toe"),
    "head": find("head"),
    "lsh": find("lhumerus", "leftarm", "leftshoulder", "l_upperarm"),
    "rsh": find("rhumerus", "rightarm", "rightshoulder", "r_upperarm"),
    "lhip": find("lfemur", "leftupleg", "lefthip", "l_thigh"),
    "rhip": find("rfemur", "rightupleg", "righthip", "r_thigh"),
    "lhand": find("lhand", "lefthand", "leftwrist", "l_hand"),
    "rhand": find("rhand", "righthand", "rightwrist", "r_hand"),
}
root_name = arm.pose.bones[0].name

# ---- sample world positions per frame -----------------------------------------------------
def heads_tails():
    mw = arm.matrix_world
    return {pb.name: (mw @ pb.head, mw @ pb.tail) for pb in arm.pose.bones}


track = {k: [] for k in R}
track["root"] = []
for side in ("l", "r"):
    track[side + "ball"] = []
    track[side + "low"] = []
for f in range(f0, f1 + 1):
    scn.frame_set(f)
    ht = heads_tails()
    for k, n in R.items():
        if n:
            # toes: the tail (toe tip); everything else the joint (bone head)
            p = ht[n][1] if k in ("ltoe", "rtoe") else ht[n][0]
            track[k].append(tuple(p))
    for side in ("l", "r"):
        toe, foot = R[side + "toe"], R[side + "foot"]
        if toe and foot:
            ball = ht[toe][0]                       # ball of the foot: the pivot of the roll
            pts = [ht[foot][0], ht[toe][0], ht[toe][1]]
            track[side + "ball"].append(tuple(ball))
            track[side + "low"].append(min(q.z for q in pts))
    track["root"].append(tuple(ht[root_name][0]))
T = {k: np.array(v) for k, v in track.items() if len(v)}
n = len(T["root"])
dt = 1.0 / fps
metrics = {"clip": os.path.basename(a.bvh), "frames": n, "fps": fps, "seconds": n * dt, "scale": S,
           "bones": len(names)}

# Ground and contact. A foot is planted when its lowest point (ankle, ball, toe tip) is within
# 2.5 cm of that foot's own floor (5th percentile). Slide = horizontal speed of the ball of the
# foot while planted: clean mocap is a few cm/s (the roll), skating shows as tens of cm/s.
if "lball" in T and "rball" in T:
    ground = float(min(np.percentile(T["llow"], 2), np.percentile(T["rlow"], 2)))
    metrics["ground_z"] = ground
    slide, contact, p90 = {}, {}, {}
    for side in ("l", "r"):
        z = T[side + "low"] - np.percentile(T[side + "low"], 5)   # each foot's own floor
        b = T[side + "ball"]
        v = np.zeros(n)
        v[1:] = np.linalg.norm(np.diff(b[:, :2], axis=0), axis=1) / dt
        c = z < 0.025
        contact[side] = float(c.mean())
        slide[side] = float(np.median(v[c]) * 100) if c.any() else None
        p90[side] = float(np.percentile(v[c], 90) * 100) if c.any() else None
    metrics["foot_floor_diff_cm"] = float(abs(np.percentile(T["llow"], 5) - np.percentile(T["rlow"], 5)) * 100)
    metrics["contact_ratio"] = contact
    metrics["plant_slide_cm_s_median"] = slide
    metrics["plant_slide_cm_s_p90"] = p90
travel = T["root"][-1, :2] - T["root"][0, :2]
metrics["root_travel_m"] = float(np.linalg.norm(travel))
metrics["root_speed_m_s"] = float(np.linalg.norm(travel) / max(n * dt, 1e-6))
metrics["pelvis_bob_cm"] = float((T["root"][:, 2].max() - T["root"][:, 2].min()) * 100)
if "head" in T:
    hv = np.diff(T["head"][:, 2]) / dt
    metrics["head_vertical_speed_rms_cm_s"] = float(np.sqrt((hv ** 2).mean()) * 100)


def yaw(a_, b_):
    d = b_ - a_
    return np.degrees(np.arctan2(d[:, 1], d[:, 0]))


if all(k in T for k in ("lsh", "rsh", "lhip", "rhip")):
    sh = yaw(T["rsh"], T["lsh"])
    hp = yaw(T["rhip"], T["lhip"])
    tw = (sh - hp + 180) % 360 - 180
    metrics["shoulder_vs_hip_twist_deg_range"] = float(tw.max() - tw.min())
if all(k in T for k in ("lhand", "rhand")):
    # arm swing: fore-aft hand travel relative to the root, along the travel direction
    dirv = travel / (np.linalg.norm(travel) + 1e-9) if np.linalg.norm(travel) > 0.3 else np.array([0.0, 1.0])
    for k in ("lhand", "rhand"):
        rel = (T[k][:, :2] - T["root"][:, :2]) @ dirv
        metrics[f"{k}_swing_cm"] = float((rel.max() - rel.min()) * 100)

print("[sheet] metrics", json.dumps(metrics))
if a.json:
    json.dump(metrics, open(a.json, "w"), indent=1)

# ---- figure: capsules on bones -------------------------------------------------------------
mat = bpy.data.materials.new("fig")
mat.diffuse_color = (0.75, 0.62, 0.5, 1)
matl = bpy.data.materials.new("left")
matl.diffuse_color = (0.25, 0.45, 0.85, 1)
for pb in arm.pose.bones:
    L = (pb.tail - pb.head).length
    if L < 0.01:
        continue
    r = 0.055 if any(s in pb.name.lower() for s in ("spine", "chest", "back", "hips", "thorax", "root")) else 0.03
    if "head" in pb.name.lower():
        r = 0.09
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=r, depth=L)
    c = bpy.context.active_object
    c.data.materials.append(matl if pb.name.lower().startswith(("l", "left")) and not pb.name.lower().startswith("low") else mat)
    # cylinder along local Y of the bone, centred at mid
    c.rotation_euler = (math.radians(90), 0, 0)
    c.location = (0, L / 2, 0)
    bpy.ops.object.transform_apply(location=True, rotation=True)
    c.location = (0, -L, 0)  # bone parenting places origin at the tail
    c.parent = arm
    c.parent_type = "BONE"
    c.parent_bone = pb.name
arm.data.display_type = "STICK"

# ground grid (1 m squares) and foot trails
bpy.ops.mesh.primitive_grid_add(x_subdivisions=40, y_subdivisions=40, size=40)
g = bpy.context.active_object
g.modifiers.new("wire", "WIREFRAME").thickness = 0.01
g.location.z = metrics.get("ground_z", 0)
gm = bpy.data.materials.new("ground")
gm.diffuse_color = (0.42, 0.45, 0.40, 1)
g.data.materials.append(gm)
for k, col in (("lball", (0.2, 0.4, 1, 1)), ("rball", (1, 0.3, 0.2, 1))):
    if k not in T:
        continue
    pts = T[k]
    cu = bpy.data.curves.new(k, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.006
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2] + 0.002, 1)
    ob = bpy.data.objects.new(k + "_trail", cu)
    m = bpy.data.materials.new(k)
    m.diffuse_color = col
    cu.materials.append(m)
    scn.collection.objects.link(ob)

world = bpy.data.worlds.new("w")
world.color = (0.62, 0.66, 0.7)
scn.world = world
scn.render.engine = "BLENDER_WORKBENCH"
scn.display.shading.light = "STUDIO"
scn.display.shading.color_type = "MATERIAL"
scn.display.shading.show_shadows = True
scn.display.shading.show_cavity = False
scn.render.resolution_x, scn.render.resolution_y = 360, 480
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scn.collection.objects.link(cam)
scn.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 2.6

idx = np.linspace(0, n - 1, a.frames).astype(int)
tiles = []
views = ["side", "front"] if a.view == "both" else [a.view]
tmp = os.path.abspath(a.out) + ".tmp.png"
for view in views:
    row = []
    for i in idx:
        scn.frame_set(f0 + int(i))
        rp = Vector(T["root"][i])
        gz = metrics.get("ground_z", 0)
        if view == "side":
            cam.location = (rp.x + 6, rp.y, gz + 0.95)
            cam.rotation_euler = (math.radians(90), 0, math.radians(90))
        else:
            cam.location = (rp.x, rp.y - 6, gz + 0.95)
            cam.rotation_euler = (math.radians(90), 0, 0)
        scn.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(tmp)
        px = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)[::-1]
        bpy.data.images.remove(img)
        row.append(px[:, :, :3].copy())
    tiles.append(np.concatenate(row, axis=1))
sheet = np.concatenate(tiles, axis=0)
h, w = sheet.shape[:2]
out = bpy.data.images.new("sheet", w, h)
rgba = np.ones((h, w, 4), dtype=np.float32)
rgba[:, :, :3] = sheet
out.pixels = rgba[::-1].ravel()
out.filepath_raw = a.out
out.file_format = "PNG"
out.save()
if os.path.exists(tmp):
    os.remove(tmp)
print("[sheet] wrote", a.out, f"{w}x{h}", "frames", [int(f0 + i) for i in idx])

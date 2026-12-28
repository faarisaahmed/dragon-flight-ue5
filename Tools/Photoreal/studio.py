"""The one photo studio every model is judged in (Blender 4.5, Cycles). Import it, or run it on exported game files:

  python3 Tools/Photoreal/bl.py Tools/Photoreal/studio.py -- --in a.glb [b.fbx ...] --out Data/Photoreal/_review/x
      [--shots 3q,front,side,back,top,low] [--close x,y,z,dist[,az,el]] ... [--light overcast|sun|low|dusk|snow]
      [--ground turf|rock|sand|snow|grey|none] [--human] [--res 1600x900] [--samples 96] [--lens 50] [--sheet]

Units are metres, Z up (glTF is converted on import). --close may be given several times: a close-up of the world point x,y,z
from dist metres. Files are laid out side by side when several are given. Output: <out>_<light>_<shot>.png (+ <out>_sheet.jpg).
Neutral on purpose: no bloom, no vignette, no grading. If it looks fake here, the model is at fault.
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "polyhaven")
LIGHTS = {  # name: (hdri, strength, turn in degrees, exposure)
    "overcast": ("kloofendal_overcast_puresky", 1.0, 0, 0.0),
    "sun": ("kloofendal_48d_partly_cloudy_puresky", 1.0, 0, 0.0),
    "low": ("evening_road_01_puresky", 1.0, 0, 0.0),
    "dusk": ("belfast_sunset_puresky", 1.0, 0, 0.0),
    "snow": ("kloofendal_misty_morning_puresky", 1.0, 0, 0.0),
}
GROUNDS = {"turf": ("leafy_grass", 2.2), "rock": ("dark_rock_02", 3.0), "sand": ("coast_sand_01", 2.5), "snow": ("snow_02", 3.0)}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def cycles(res=(1600, 900), samples=96, exposure=0.0):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "METAL"
    p.get_devices()
    for d in p.devices:
        d.use = d.type == "METAL"
    sc.cycles.device = "GPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 8
    sc.cycles.transparent_max_bounces = 24
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = exposure
    sc.render.image_settings.file_format = "PNG"
    return sc


def world(light="overcast", turn=None):
    hdri, strength, rot, exp = LIGHTS[light]
    path = os.path.join(CACHE, "hdri", f"{hdri}_4k.hdr")
    w = bpy.data.worlds.new("studio")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    co = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    en = nt.nodes.new("ShaderNodeTexEnvironment")
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    en.image = bpy.data.images.load(path, check_existing=True)
    mp.inputs["Rotation"].default_value[2] = math.radians(rot if turn is None else turn)
    bg.inputs["Strength"].default_value = strength
    nt.links.new(co.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], en.inputs["Vector"])
    nt.links.new(en.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    bpy.context.scene.view_settings.exposure = exp


def pbr(name, folder, tile=1.0, disp=0.0, coord="UV"):
    """A Principled material from a Poly Haven texture folder (diff, nor_gl, arm). coord: UV or Object (box mapped, metres)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    co = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / tile,) * 3
    nt.links.new(co.outputs[coord], mp.inputs["Vector"])
    files = {os.path.splitext(f)[0]: os.path.join(folder, f) for f in os.listdir(folder)}

    def img(key, data):
        if key not in files:
            return None
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(files[key], check_existing=True)
        if data:
            t.image.colorspace_settings.name = "Non-Color"
        if coord == "Object":
            t.projection, t.projection_blend = "BOX", 0.25
        nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t
    d, n, a = img("diff", False), img("nor_gl", True), img("arm", True)
    if d:
        nt.links.new(d.outputs["Color"], b.inputs["Base Color"])
    if a:
        s = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(a.outputs["Color"], s.inputs["Color"])
        nt.links.new(s.outputs["Green"], b.inputs["Roughness"])
        nt.links.new(s.outputs["Blue"], b.inputs["Metallic"])
    if n:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m


def ground(kind="turf", size=3000.0, z=0.0):
    if kind == "none":
        return None
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
    g = bpy.context.object
    g.name = "studio_ground"
    if kind == "grey":
        m = bpy.data.materials.new("grey")
        m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.18, 0.18, 1)
        m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    else:
        tid, tile = GROUNDS[kind]
        m = pbr("ground_" + kind, os.path.join(CACHE, "tex", tid), tile, coord="Object")
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        tx = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image.colorspace_settings.name != "Non-Color"][0]
        co = [n for n in nt.nodes if n.type == "TEX_COORD"][0]
        mp2 = nt.nodes.new("ShaderNodeMapping")
        mp2.inputs["Rotation"].default_value[2] = 1.1
        mp2.inputs["Scale"].default_value = (0.61 / tile,) * 3
        t2 = nt.nodes.new("ShaderNodeTexImage")
        t2.image, t2.projection, t2.projection_blend = tx.image, "BOX", 0.25
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value, ns.inputs["Detail"].default_value = 0.35, 6
        rp = nt.nodes.new("ShaderNodeValToRGB")
        rp.color_ramp.elements[0].position, rp.color_ramp.elements[1].position = 0.42, 0.58
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        tone = nt.nodes.new("ShaderNodeMix")
        tone.data_type, tone.blend_type = "RGBA", "MULTIPLY"
        tone.inputs["Factor"].default_value = 1.0
        n2 = nt.nodes.new("ShaderNodeTexNoise")
        n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value = 0.06, 8
        r2 = nt.nodes.new("ShaderNodeValToRGB")
        lo_c, hi_c = {"turf": ((0.42, 0.62, 0.22, 1), (0.95, 1.0, 0.55, 1))}.get(kind, ((0.75, 0.75, 0.75, 1), (1.1, 1.1, 1.1, 1)))
        r2.color_ramp.elements[0].position, r2.color_ramp.elements[0].color = 0.35, lo_c
        r2.color_ramp.elements[1].position, r2.color_ramp.elements[1].color = 0.65, hi_c
        L = nt.links.new
        L(co.outputs["Object"], mp2.inputs["Vector"]); L(mp2.outputs["Vector"], t2.inputs["Vector"])
        L(co.outputs["Object"], ns.inputs["Vector"]); L(ns.outputs["Fac"], rp.inputs["Fac"]); L(co.outputs["Object"], n2.inputs["Vector"]); L(n2.outputs["Fac"], r2.inputs["Fac"])
        L(rp.outputs["Color"], mx.inputs["Factor"]); L(tx.outputs["Color"], mx.inputs["A"]); L(t2.outputs["Color"], mx.inputs["B"])
        L(mx.outputs["Result"], tone.inputs["A"]); L(r2.outputs["Color"], tone.inputs["B"]); L(tone.outputs["Result"], b.inputs["Base Color"])
    g.data.materials.append(m)
    return g


def load(path):
    """Import a glb/gltf/fbx; returns its top-level objects."""
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    else:
        raise SystemExit("unknown file type " + path)
    return [o for o in bpy.data.objects if o not in before]


def bounds(objs):
    bpy.context.view_layer.update()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type not in ("MESH", "CURVES", "CURVE") or o.hide_render:
            continue
        e = o.evaluated_get(dg)
        for c in e.bound_box:
            p = e.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi


def camera(target, dist, az=-40.0, el=10.0, lens=50.0, fstop=None):
    """Camera looking at target (metres). az 0 = from -Y (front), 90 = from +X; el = degrees above."""
    sc = bpy.context.scene
    cam = sc.camera
    if not cam:
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    a, e = math.radians(az), math.radians(el)
    t = Vector(target)
    cam.location = t + dist * Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    if cam.location.z < 0.05 and target[2] >= 0:
        cam.location.z = 0.05
    cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.clip_start, cam.data.clip_end = 0.01, 60000
    cam.data.dof.use_dof = fstop is not None
    if fstop:
        cam.data.dof.focus_distance = dist
        cam.data.dof.aperture_fstop = fstop
    return cam


SHOTS = {"3q": (-38, 12), "3qr": (38, 12), "front": (0, 6), "side": (90, 6), "back": (180, 10), "top": (-30, 62), "low": (-28, 1.5)}


def frame(objs, shot="3q", lens=50.0, margin=1.08):
    """Fit the objects' real vertices (not a sphere) in the picture."""
    lo, hi = bounds(objs)
    az, el = SHOTS[shot]
    cam = camera((lo + hi) / 2, (hi - lo).length * 2, az, el, lens)
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        if o.type == "MESH" and not o.hide_render:
            e = o.evaluated_get(dg)
            n = len(e.data.vertices)
            pts += [e.matrix_world @ e.data.vertices[i].co for i in range(0, n, max(1, n // 4000))]
    pts = pts or [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    loc, _ = cam.camera_fit_coords(dg, [v for p in pts for v in p])
    c = (lo + hi) / 2
    cam.location = c + (loc - c) * margin
    if cam.location.z < 0.05 and lo.z > -5:
        cam.location.z = 0.05
    return cam


def render(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    bpy.context.scene.render.filepath = os.path.abspath(path)
    bpy.ops.render.render(write_still=True)
    print("[studio]", path, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots", default="3q,side")
    ap.add_argument("--close", action="append", default=[])
    ap.add_argument("--light", default="overcast")
    ap.add_argument("--ground", default="turf")
    ap.add_argument("--human", action="store_true", help="a 1.7 m person beside it, for scale")
    ap.add_argument("--res", default="1600x900")
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--lens", type=float, default=50)
    ap.add_argument("--turn", type=float)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    reset()
    cycles(tuple(map(int, a.res.split("x"))), a.samples)
    objs, x = [], 0.0
    for f in a.inp:
        new = load(f)
        lo, hi = bounds(new)
        if len(a.inp) > 1:
            for o in new:
                if not o.parent:
                    o.location.x += x - lo.x
            x += (hi.x - lo.x) * 1.15
        objs += new
    lo, hi = bounds(objs)
    print("[studio] bounds", tuple(round(v, 3) for v in lo), tuple(round(v, 3) for v in hi))
    if a.human:
        h = load(os.path.join(ROOT, "Data", "People", "islander_oldman_LOD1.glb"))
        for o in h:
            if not o.parent:
                o.location = (lo.x - 0.9, lo.y + 0.5, 0)
    ground(a.ground)
    for light in a.light.split(","):
        world(light, a.turn)
        for s in [s for s in a.shots.split(",") if s]:
            frame(objs, s, a.lens)
            render(f"{a.out}_{light}_{s}.png")
        for i, c in enumerate(a.close):
            v = [float(q) for q in c.split(",")]
            camera(v[:3], v[3], v[4] if len(v) > 4 else -35, v[5] if len(v) > 5 else 8, 70)
            render(f"{a.out}_{light}_close{i}.png")


if __name__ == "__main__" and "--" in sys.argv:
    main()

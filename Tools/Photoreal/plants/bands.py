"""Do the distance bands have one colour?  bl.py plants/bands.py -- measure | settle | check
Fields of 1 m tiles, 4 m and 8 m patches on a sheet of the landscape's own colour (lowland.py's palette) against that sheet alone, from straight above, 45 and 15 degrees, in sun and under cloud.
measure: untinted -> field_colour.json (the colour a whole field shows, per kind and size: the plant material multiplies its albedo by ground colour / this).
settle:  the same with that tint on, and the figures moved by what is still missing (run it two or three times)
check:   the same with that tint on -> bands_check.json: colour of each band over the colour of the ground"""
import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import scene as C  # noqa: E402
import studio as S  # noqa: E402
import view as V  # noqa: E402

V.MACRO = 0.0
OUT = os.path.join(HERE, "field_colour.json")
SETS = dict(turf=("turf_short", (.052, .057, .014)), fescue=("fescue_long", (.075, .064, .024)), moor=("heather_flower", (.068, .043, .042)), heath=("heather_green", (.035, .034, .016)), bog=("bog", (.052, .043, .016)), sedge=("sedge_wet", (.045, .042, .015)))


def field(stem, size, tint):
    r = np.random.default_rng(2); n = 0
    names = [f"PL_{stem}_{size}m_{c}" for c in "abcdef" if os.path.exists(os.path.join(V.PLANTS, f"PL_{stem}_{size}m_{c}.glb"))]
    comb = stem.startswith(("turf", "fescue", "sedge"))

    def put(*a):
        o = C.put(*a); o["f"] = 1; o.color = (*tint, 1); return o
    if size == 1:
        for i in range(-8, 8):
            for j in range(-8, 8):
                yaw = r.normal(0, .12) if comb else r.integers(4) * math.pi / 2; s = r.uniform(1., 1.14); a, b = math.cos(yaw) * s, math.sin(yaw) * s
                put(names[r.integers(len(names))], i + .5 - (a * .5 - b * .5), j + .5 - (b * .5 + a * .5), -.012, yaw, s); n += 1
    else:
        st = .62 * size; m = int(10 / st) + 1
        for i in range(-m, m + 1):
            for j in range(-m, m + 1):
                put(names[r.integers(len(names))], (i + (j % 2) / 2 + r.uniform(-.24, .24)) * st, (j + r.uniform(-.24, .24)) * st, -.01 if stem.startswith("turf") else -.03, r.normal(0, .3) if comb else r.uniform(0, 6.28), r.uniform(.85, 1.15)); n += 1


def use_tint():
    for m in bpy.data.materials:
        if m.get("pl") and not m.get("gt"):
            m["gt"] = 1; nt = m.node_tree; oi = nt.nodes.new("ShaderNodeObjectInfo")
            for q in [n for n in nt.nodes if n.type == "MIX" and n.blend_type == "MULTIPLY"]:
                A = [i for i in q.inputs if i.type == "RGBA"][0]; x = nt.nodes.new("ShaderNodeVectorMath"); x.operation = "MULTIPLY"
                nt.links.new(A.links[0].from_socket, x.inputs[0]); nt.links.new(oi.outputs["Color"], x.inputs[1]); nt.links.new(x.outputs[0], A)


def shot(el):
    sc = bpy.context.scene; cam = sc.camera; e = math.radians(el)
    cam.location = (0, -40 * math.cos(e), 40 * math.sin(e)); cam.rotation_euler = (math.radians(90) - e, 0, 0); cam.data.type = "ORTHO"; cam.data.ortho_scale = 7 if el > 20 else 5
    sc.render.resolution_x, sc.render.resolution_y = 160, max(int(160 * math.sin(e)), 24)
    p = os.path.join(S.CACHE, "bands.exr"); sc.render.filepath = p; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(p, check_existing=False); im.colorspace_settings.name = "Non-Color"; a = np.array(im.pixels[:], "f4").reshape(-1, 4)[:, :3].mean(0); bpy.data.images.remove(im); os.remove(p)
    return a


def main():
    settle = "settle" in sys.argv; check = settle or "check" in sys.argv; J = json.load(open(OUT)) if os.path.exists(OUT) else {}; res = {}
    for k, (stem, P) in SETS.items():
        got = {}
        for light in ("overcast", "sun"):
            S.reset(); C.LIB.clear(); S.cycles((160, 160), 48); sc = bpy.context.scene
            sc.view_settings.view_transform = "Raw"; sc.view_settings.look = "None"; sc.view_settings.exposure = 0; sc.render.image_settings.file_format = "OPEN_EXR"; sc.cycles.use_denoising = False
            cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam
            bpy.ops.mesh.primitive_plane_add(size=60); m = bpy.data.materials.new("sheet"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*P, 1); b.inputs["Roughness"].default_value = .92; b.inputs["Specular IOR Level"].default_value = .14; bpy.context.object.data.materials.append(m)
            S.world(light, 0)
            ref = {e: shot(e) for e in (90, 45, 15)}
            for size in (1, 4, 8):
                t = tuple(float(p / q) for p, q in zip(P, J[f"{k}{size}"])) if check else (1, 1, 1)
                field(stem, size, t)
                if check:
                    use_tint()
                for e in ref:
                    got.setdefault(size, []).append(shot(e) / ref[e])
                for o in [o for o in bpy.data.objects if o.get("f")]:
                    bpy.data.objects.remove(o)
        for size, v in got.items():
            v = np.array(v); m = np.exp(np.log(v).mean(0))
            if check:
                res[f"{k}{size}"] = dict(mean=m.round(3).tolist(), views={n: v[i].round(2).tolist() for i, n in enumerate([f"{l} {e}" for l in ("overcast", "sun") for e in (90, 45, 15)])})
            else:
                J[f"{k}{size}"] = [round(float(p * q), 4) for p, q in zip(P, m)]
            if settle:
                J[f"{k}{size}"] = [round(float(p * q ** 1.6), 5) for p, q in zip(J[f"{k}{size}"], m)]
            print("[bands]", k, size, m.round(3), "views", v @ np.array([.21, .72, .07]), flush=True)
    json.dump(res if check and not settle else J, open(os.path.join(HERE, "bands_check.json") if check and not settle else OUT, "w"), indent=1)


main()

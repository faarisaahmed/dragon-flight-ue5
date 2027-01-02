"""The steep ground and the streams of the full scenes without people, houses or boats, to judge the ground alone.
bl.py grass/steep_test.py -- <4|3|1|6|2|2b|5> <out.png> [--crop x0,x1,y0,y1 (0..1, from the left and from below; more than one with ;)] [--res 1920x1080] [--samples 32] [--rocks] [--grass] [--nodress]"""
import argparse
import os
import sys

os.environ.setdefault("HERO", "1024"); os.environ.setdefault("SMALL", "512")

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scenes"))
import math  # noqa: E402

import bpy  # noqa: E402
import kit as K  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("pic"); ap.add_argument("out"); ap.add_argument("--crop"); ap.add_argument("--res", default="1920x1080"); ap.add_argument("--samples", type=int, default=32); ap.add_argument("--rocks", action="store_true"); ap.add_argument("--grass", action="store_true"); ap.add_argument("--nodress", action="store_true"); ap.add_argument("--where", help="px,py;px,py of a 1920x1080 picture: prints what ground lies there"); ap.add_argument("--look", action="store_true", help="only --where, no picture"); ap.add_argument("--hash", action="store_true", help="no picture: a checksum of the ground's points and of every plant and stone, to compare two states of steep.py"); ap.add_argument("--steep", help="another steep.py to use, for instance the one before"); a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
if a.steep:
    import importlib.util
    q = importlib.util.spec_from_file_location("steep_ground", a.steep); K.STEEP = importlib.util.module_from_spec(q); q.loader.exec_module(K.STEEP)
HM = os.path.join(K.WORLD, "Heightmap_8129.r16"); PLACE = os.path.join(K.WORLD, "cliff_placements.json"); K.begin(tuple(map(int, a.res.split("x"))), a.samples); wet = 0.; tide = False; far = 900.
if a.pic == "4":
    cx, cz, head, h, lens, pit = -6150., -16172., 326., 92., 28, -5.; K.sky("sun", heading=238., sun=4.0, el=33., strength=1., exposure=.62, haze=11000., H=420., eye=h, glow=.15); L = K.Ground(HM, cx - 1300, cz - 1500, 2600); far = 1500.
elif a.pic == "3":
    cx, cz, head, lens, pit = 13152.4, 17712.6, 317., 28, -3.; K.sky("overcast", turn=-20, strength=1.0, exposure=.88, haze=9000., H=400., eye=8.6, look="AgX - Medium High Contrast"); L = K.Ground(HM, 13157 - 1000, 17500, 2200); h = L.z(cx, cz) + 1.62; wet = .5
elif a.pic == "1":
    cx, cz, head, h, lens, pit = 57., -2284., 341., 2.5, 29, 1.; K.sky("low", heading=224., sun=7., el=12., strength=.85, exposure=.80, haze=3200., H=110., eye=1.5, glow=.30, lamp=(1., .68, .40), angle=1.1, sat=.75); L = K.Ground(HM, cx - 1100, cz - 1500, 2200); wet, tide, far = .2, True, 1500.
elif a.pic == "6":
    cx, cz, head, lens, pit = 4236.6, 6958.2, 254., 27, -3.5; K.sky("dusk", heading=292., strength=.5, exposure=.45, haze=14000., H=500., eye=102.); L = K.Ground(HM, 4230 - 1100, 6962 - 1100, 2200); h = L.z(cx, cz) + 1.45; wet = .25
elif a.pic == "2":
    cx, cz, head, h, lens, pit = -45., -1335., 27., 126., 24, -8.; K.sky("sun", heading=172., sun=3.4, el=36., strength=1., exposure=.68, haze=15000., H=500., eye=h, glow=.12, look="AgX - Medium High Contrast"); L = K.Ground(HM, 20 - 1300, -1950 - 1300, 2600); far = 2300.
elif a.pic in ("2b", "2c"):
    cx, cz, head, h, lens, pit = (600., -1800., 235., 158., 30, -13.) if a.pic == "2b" else (330., -1490., 36., 158., 30, -14.); K.sky("sun", heading=305. if a.pic == "2b" else 300., sun=4.8, el=24., strength=.8, exposure=.85, haze=13000., H=500., eye=h, glow=.12, look="AgX - High Contrast"); K.STEEPCUT = (4, 2); L = K.Ground(HM, 20 - 1300, -1950 - 1300, 2600); K.village(L, 60, -1950, 1050, span=2100., n=4096, view=(cx, cz, head, 41), full=330., lod="~far", wide=.8) if a.grass else None; far = 2300.
else:
    d = math.radians(162.); cx, cz, head, lens, pit = -1668.6 - 24 * math.sin(d) + 4 * math.cos(d), -5183.5 + 24 * math.cos(d) + 4 * math.sin(d), 162., 26, -4.; L = K.Ground(HM, cx - 1100, cz - 1100, 2200); L.mild = .55; h = L.z(cx, cz) + 1.9; K.sky("overcast", heading=head + 70, strength=1., exposure=.85, haze=8500., H=500., eye=h); far = 1600.
cam = (cx, cz, h, head); mat = K.land_material(L, wet=wet, tide=tide); L.mesh(cam, h, K.fov(lens), mat); d = math.radians(head)
if a.rocks:
    K.TV.FAR["pieces"] = far + 900 * (far > 1000); K.TV.blocks(PLACE, (cx + math.sin(d) * far * .6, cz - math.cos(d) * far * .6), mat, L, eye=cam)
if a.pic in "125":
    K.TV.waters(L, cam, 1800.)
if a.pic == "5" and a.rocks:
    K.banks(L, cam); K.bedstones(L, cam)
K.TV.sea(L.H4)
if a.grass:
    kw = {"4": dict(near=0., reach=90., bend=0., cut=0., wide=180., long=.8), "3": dict(near=28., reach=120., cut=13., long=.26), "1": dict(near=0., reach=150., cut=0., wide=85., long=.3), "6": dict(near=22., reach=80., long=.6, cut=9.), "5": dict(near=30., reach=150., cut=11., tall=.12), "2b": dict(near=0., reach=420., cut=0., wide=50.), "2c": dict(near=0., reach=420., cut=0., wide=50.)}.get(a.pic)
    kw and K.grass(L, (cx + 40 * math.sin(d), cz - 40 * math.cos(d), h) if a.pic == "4" else (cx + 70 * math.sin(d), cz - 70 * math.cos(d), h) if a.pic in ("2b", "2c") else (cx - 14., cz - 50., 4.) if a.pic == "1" else (cx, cz, h), head, **kw)
K.camera(cx, cz, h, head, pit, lens)
if a.where:
    from mathutils import Vector
    import numpy as np
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get(); C = sc.camera; fr = C.data.view_frame(scene=sc); R_ = C.matrix_world.to_3x3()
    for q in a.where.split(";"):
        u, v = (float(k) for k in q.split(",")); p = Vector((fr[2].x + (fr[0].x - fr[2].x) * u / 1920, fr[0].y + (fr[2].y - fr[0].y) * v / 1080, fr[0].z)); ok, hit, n, _, o, _ = sc.ray_cast(dg, C.matrix_world.translation, (R_ @ p).normalized()); x, z = np.array([hit.x]), np.array([-hit.y]); gx, gz = float(L.at(L.gx, x, z)[0]), float(L.at(L.gz, x, z)[0]); M = K.lowland.maps(K.fx.Arrays(), K.fx.X(K.fx.Arrays(), x), K.fx.X(K.fx.Arrays(), -z)); print("WHERE", q, o and o.name, "x %.1f z %.1f h %.1f" % (hit.x, -hit.y, hit.z), "dist %.0f" % (hit - C.matrix_world.translation).length, "slope %.2f" % math.hypot(gx, gz), "falls", round(math.degrees(math.atan2(-gx, gz))), {k: round(float(np.ravel(M[k].v)[0]), 2) for k in ("heath", "stony", "fresh", "wet", "bog")}, flush=True)
    if a.look:
        sys.exit()
if hasattr(K, "dress") and not a.nodress:
    K.dress()
if a.hash:
    import hashlib

    import numpy as np
    for tag in ("fan", "PL_ground_steep", "rest"):
        h_ = hashlib.sha256(); n = 0
        for o in sorted(bpy.context.scene.objects, key=lambda q: q.name):
            g_ = o.name.split(".")[0]
            if (g_ if g_ in ("fan", "PL_ground_steep") else "rest") != tag:
                continue
            n += 1; h_.update(np.array([*(v for w in o.matrix_world for v in w), *o.color], "f4").tobytes() + (o.data.name if o.data else "").encode())
            if tag != "rest":
                v = np.empty(len(o.data.vertices) * 3, "f4"); o.data.vertices.foreach_get("co", v); h_.update(v.tobytes()); n = len(v) // 3
                for k in ("bn", "nf", "ng", "st"):
                    if k in o.data.attributes:
                        q = np.empty(len(v), "f4"); o.data.attributes[k].data.foreach_get("vector", q); h_.update(q.tobytes())
        print("HASH", a.pic, "old" if a.steep else "new", tag, n, h_.hexdigest()[:20], flush=True)
    sys.exit()
K.haze_all(); K.lean(); K.shed(960); sc = bpy.context.scene; K.tests()
if a.crop and ";" not in a.crop:
    sc.render.use_border = sc.render.use_crop_to_border = True; sc.render.border_min_x, sc.render.border_max_x, sc.render.border_min_y, sc.render.border_max_y = map(float, a.crop.split(","))
p_ = bpy.context.preferences.addons["cycles"].preferences; p_.compute_device_type = "METAL"; p_.get_devices()
for q in p_.devices:
    q.use = q.type == "METAL"
sc.cycles.device = os.environ.get("DEV", "GPU")
for i, q in enumerate(a.crop.split(";") if a.crop and ";" in a.crop else ()):                 # several cut-outs of one picture: out_0.png, out_1.png ...
    sc.render.use_border = sc.render.use_crop_to_border = True; sc.render.border_min_x, sc.render.border_max_x, sc.render.border_min_y, sc.render.border_max_y = map(float, q.split(",")); K.S.render(os.path.abspath(a.out)[:-4] + f"_{i}.png")
if not (a.crop and ";" in a.crop):
    K.S.render(os.path.abspath(a.out))

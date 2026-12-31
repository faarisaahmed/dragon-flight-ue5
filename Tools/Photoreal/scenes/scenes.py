"""The full scenes, made of the exported files alone.

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/scenes/lite.py -- <names>        far LODs of the houses (also --mid, --far, --full); once, and after a house changed
  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/scenes/scenes.py -- <scene> x --prep     poses the people and animals on today's ground and stores them
  python3 Tools/Photoreal/bl.py Tools/Photoreal/scenes/scenes.py -- <scene> <out.png> [--res 960x540] [--samples 48] [--cam k] [--bare]

lane: Ketilshofn between the turf houses   camp: the hunters' camp on Lundr at dusk (cam 2 the fire, cam 0 the nets)   harbour, flight: Vardvik   birds: Fuglabjarg   moor: sheep by a stream on Vardey
--bare: without the plants, for quick looks at the placing. It renders on the CPU (DEV=GPU for the graphics card, which needs 5-10 GB more).
Clips: Data/People (clips.py). Skies: Poly Haven, CC0. Nothing is retouched after the render."""
import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K  # noqa: E402

PLACE = os.path.join(K.WORLD, "cliff_placements.json")
HM = os.path.join(K.WORLD, "Heightmap_8129.r16")
rad = math.radians


def at(p, u, v):
    """a point of a plot's own plan (u out of the door, v to its left) in x, z"""
    a = rad(p["turn"]); return p["x"] + u * math.cos(a) - v * math.sin(a), p["z"] - (u * math.sin(a) + v * math.cos(a))


def near(P, x, z):
    return min(P, key=lambda p: math.hypot(p["x"] - x, p["z"] - z))


def lane(a):
    """Ketilshofn, the lane between the turf houses above the harbour; it has just stopped raining"""
    cx, cz, head, eye = 13157., 17701.6, 283., 1.62
    K.sky("overcast", turn=-20, strength=1.0, exposure=.7, haze=9000., H=400., eye=8.6, look="AgX - Medium High Contrast")
    L = K.Ground(HM, 13157 - 1000, 17500, 2200); P = K.village(L, 13135, 17700, 75, span=150., view=(cx, cz, head, 42), full=22., wide=.85)
    N, S_ = near(P, 13145, 17687.4), near(P, 13128.7, 17711.2)
    S = K.stand
    S(L, "dress_peatstack_a", 13137.2, 17702.3, 5.); S(L, "dress_barrels_a", *at(N, 5.6, 4.6), N["turn"] + 20); S(L, "dress_creels_a", *at(N, 5.7, -1.2), N["turn"] + 200); S(L, "dress_firewood_a", *at(N, 5.4, -4.6), N["turn"] + 90)
    S(L, "dress_quern_a", *at(N, 6.6, 3.1), 40.); S(L, "dress_ropes_a", 13133.6, 17701.6, 15.); S(L, "dress_steppingstones_a", *at(N, 7.6, .9), N["turn"] + 10); S(L, "dress_tools_a", 13142.6, 17703.1, 186.)
    K.people(L, [
        dict(who="woman", clip="walk_f", f=14, at=(13147.6, 17698.6), to=(13156, 17700.2), gaze=(13150.6, 17700.4, .5)),
        dict(who="gaelwoman", clip="idle_f", f=60, at=(13138.4, 17696.1), to=(13136.7, 17697.0), gaze=(13136.7, 17697.0, 1.55)),
        dict(who="oldman", clip="idle_old", f=120, at=(13136.8, 17697.2), to=(13138.4, 17696.1), gaze=(13138.4, 17696.1, 1.5)),
        dict(who="oldman", clip="walk_old", f=30, at=(13127.5, 17696.6), to=(13140, 17698.5), s=.97),
        dict(who="gaelwoman", clip="kneel_tend", f=10, at=at(N, 6.9, 2.4), to=at(N, 6.6, 3.1), gaze=(*at(N, 6.6, 3.1), .3), s=1.01)])
    K.hound(L, (13150.4, 17700.3), (13157, 17701.2), "trot")
    for p, k in [(p, .5) for p in P if p["kind"] in ("turfhouse", "blackhouse")][:5]:
        K.smoke((*at(p, 0, 1.), p["z0"] + dict(turfhouse_a=4.2, turfhouse_b=4.5).get(p["mesh"], 3.3)), wind=(-.8, -.6), h=5.5, run=24, dens=k * 1.7, seed=p["x"] % 7)
    mat = K.land_material(L, wet=.5); h = L.z(cx, cz) + eye; L.mesh((cx, cz, h, head), h, K.fov(28), mat); K.TV.sea(L.H4)
    if not a.bare:
        K.grass(L, (cx, cz, h), head, near=26., reach=95., bend=3., long=0.)
    K.camera(cx, cz, h, head, -3., 28, 8., 9.); K.shoot(a.out)


def camp(a):
    """the hunters' camp on Lundr at dusk: fire, two braziers, the lean-tos, the net rack and the hound, all where Hunt.json has them; the ground worn as CampWear_camp_lundr.png says"""
    H = json.load(open(os.path.join(K.WORLD, "Hunt.json"))); C = next(c for c in H["camps"] if c["id"] == "camp_lundr"); fx, fz = 4228.7, 6962.
    cx, cz, head, eye, lens = [(4252.4, 6957.2, 266., 1.85, 30), (4241.5, 6946.8, 200., 1.6, 28), (4236.6, 6958.2, 254., 1.45, 27)][a.cam]
    K.sky("dusk", heading=292., strength=.5, exposure=.45, haze=14000., H=500., eye=102.)
    L = K.Ground(HM, 4230 - 1100, 6962 - 1100, 2200); L.wear, L.floor = K.Raster(4230, 6962, 160., 1024), K.Raster(4230, 6962, 160., 1024)
    im = bpy.data.images.load(os.path.join(K.S.ROOT, "Data", "World", "CampWear_camp_lundr.png")); im.colorspace_settings.name = "Non-Color"; n = im.size[0]; px = np.empty(n * n * 4, "f4"); im.pixels.foreach_get(px); px = px.reshape(n, n, 4)[::-1]
    g = K.Raster(4230, 6962, 160., n); g.a = np.maximum(px[..., 0] * .75, px[..., 1]); X, Z = np.meshgrid(L.wear.x0 + (np.arange(1024) + .5) * 160 / 1024, L.wear.z0 + (np.arange(1024) + .5) * 160 / 1024); L.wear.a = g.at(X, Z)
    for s in C["structures"]:
        if K.seen((cx, cz), head, 38, s["x"], s["y"], 4.):
            for m in (["cage_cart_body", "cage_cart_cage", "cage_cart_door"] if s["mesh"] == "cage_cart" else [s["mesh"]]):
                K.stand(L, m, s["x"], s["y"], -s["yaw"], tilt=0. if s["mesh"] in ("brazier", "horn_post") else .8)
    seat = lambda d, r=1.75: (fx + r * math.sin(math.radians(d)), fz - r * math.cos(math.radians(d)))  # noqa: E731
    F, P = (fx, fz), lambda **k: k  # noqa: E731
    K.people(L, [
        P(who="lagleader", clip="sit", f=20, at=seat(300), to=F, gaze=(*seat(20), 1.0), seat=True),
        P(who="smokeman", clip="kneel_tend", f=22, at=seat(20, 1.25), to=F, gaze=(*F, .2)),
        P(who="thrownetter", clip="sit", f=88, at=seat(222, 1.9), to=F, gaze=(*F, .4), seat=True, s=.98),
        P(who="hornman", clip="idle_c", f=140, at=seat(334, 3.0), to=F, gaze=(*F, .5)),
        P(who="netthrower", clip="work_coil", f=120, at=(4242.0, 6954.2), to=(4243.2, 6953.9), gaze=(4243.0, 6953.9, 1.0)),
        P(who="netthrower", clip="idle_wait", f=60, at=(4239.9, 6956.6), to=(4242.6, 6955.), gaze=(4242.0, 6954.2, 1.3), s=1.02),
        P(who="watch", clip="walk_m", f=20, at=(4235.4, 6950.6), to=(4230., 6943.), gaze=(4222., 6934., 1.6))])
    K.hound(L, seat(120, 2.5), F, "lie")
    if not a.prep:
        for m in K.base("hearth") + K.base("brazier"):
            pass
        K.embers(5.); K.fire((fx, fz, L.z(fx, fz) + .10), .27, .85, .95, 3, lamp=330.)
        K.smoke((fx, fz, L.z(fx, fz) + 1.1), wind=(-.5, -.85), h=6., run=20, dens=.17, seed=2)
        for s in C["structures"]:
            if s["kind"] == "brazier":
                K.fire((s["x"], s["y"], L.z(s["x"], s["y"]) + 1.27), .17, .5, .7, s["x"] % 5, lamp=170.)
    mat = K.land_material(L, wet=.25); h = L.z(cx, cz) + eye; L.mesh((cx, cz, h, head), h, K.fov(lens), mat); K.TV.sea(L.H4)
    if not a.bare:
        K.grass(L, (cx, cz, h), head, near=17., reach=60., bend=2.5, long=.6, cut=9.)
    K.camera(cx, cz, h, head, -3.5, lens, 4., 20.); K.shoot(a.out)


def flock(L, seed, middle, r, n, kinds, slope=.75, keep=None, s=(.94, 1.06)):
    """sheep standing apart from each other on ground they can stand on, no two neighbours alike"""
    rng = np.random.default_rng(seed); got = []; tries = 0
    while len(got) < n and tries < 4000:
        tries += 1; q = rng.normal(0, .5, 2) * r; x, z = middle[0] + q[0], middle[1] + q[1]
        if K.PREP or any(math.hypot(x - g[0], z - g[1]) < 1.7 for g in got) or (keep and not keep(x, z)):
            continue
        dx, dz = L.z(x + .6, z) - L.z(x - .6, z), L.z(x, z + .6) - L.z(x, z - .6)
        if math.hypot(dx, dz) / 1.2 > slope or L.z(x, z) < 1.5:
            continue
        near_ = sorted(got, key=lambda g: math.hypot(g[0] - x, g[1] - z))[:2]; k = [q for q in kinds if q not in [g[2] for g in near_]] or kinds; nm = k[rng.integers(len(k))]; t = rng.uniform(0, 360); K.stand(L, nm, x, z, t, rng.uniform(*s), sink=.015, tilt=.85); got.append((x, z, nm, t))
    print("sheep", len(got), flush=True); return got


SHEEP = ["sheep_ewe_graze", "sheep_ewe_stand", "sheep_lamb_graze", "sheep_ewe_lie", "sheep_ram_graze", "sheep_lamb_stand", "sheep_ewe_graze", "sheep_lamb_lie", "sheep_ram_stand"]


def air(rows):
    """birds on the wing: (kind, pose, x, z, h, heading, pitch, bank)"""
    from mathutils import Matrix
    for kind, pose, x, z, h, hd, pit, bank in rows:
        k = K.flying(kind, pose, 1)
        if not K.PREP:
            K.put(k, Matrix.Translation((x, -z, h)) @ Matrix.Rotation(math.radians(90 - hd), 4, "Z") @ Matrix.Rotation(math.radians(-pit), 4, "Y") @ Matrix.Rotation(math.radians(bank), 4, "X"), "bird")


def rocks(L, cam, mat, far=1500.):
    """the exported cliff pieces, stones, streams and falls round the view"""
    d = math.radians(cam[3]); K.TV.FAR["pieces"] = far + 900; K.TV.blocks(PLACE, (cam[0] + math.sin(d) * far * .6, cam[1] - math.cos(d) * far * .6), mat, L, eye=cam); K.TV.waters(L, cam); K.mem("rocks")


def harbour(a):
    """Vardvik from a boat in the harbour, half an hour after sunrise: jetty, square, drawn-up boats, people at work, sheep on the slope"""
    os.environ.setdefault("HERO", "1024"); os.environ.setdefault("SMALL", "512"); cx, cz, head, eye, lens = [(35., -2291., 39., 1.45, 29), (4., -2296., 52., 1.35, 35)][a.cam]
    K.sky("low", heading=188., sun=8., el=23., strength=.95, exposure=.4, haze=4200., H=260., eye=1.5, glow=.35, lamp=(1., .80, .58), angle=1.1)
    L = K.Ground(HM, cx - 1100, cz - 1500, 2200); P = K.village(L, 70, -2350, 620, span=420., n=2800, view=(cx, cz, head, 36), full=1.)
    J = near(P, 70, -2317); deck = J["z0"] + 1.10; print("deck above the water", round(deck, 2), flush=True); S = K.stand
    boat = lambda n, x, z, t, d, roll=0.: K.put(n, K.T(x, z, -d, t, 1.), "boat")  # noqa: E731
    boat("faering_afloat_a", 43.6, -2305.5, 205., .29); boat("faering_afloat_a", 41., -2318.5, 130., .27); boat("sexaering_a~lite", *at(J, 17.5, 3.6), J["turn"] + 3, .36); boat("knarr_a~lite", 22., -2331. + 8, 28., 1.05)
    for n, u, v, t in (("dress_barrels_a", 3., 1.0, 10), ("dress_creels_a", 14.5, -1.0, 80), ("dress_ropes_a", 20.5, 1.1, 190)):
        K.put(n, K.T(*at(J, u, v), deck, J["turn"] + t, 1.), "thing")
    S(L, "dress_netheap_a~lite", 59.5, -2333.5, 30.); S(L, "dress_codrack_a~lite", 75.5, -2338.5, 100.); S(L, "dress_tools_a", 72., -2322.5, 40.); S(L, "dress_creels_a", 48.5, -2338., 200.)
    K.people(L, [
        dict(who="oldman", clip="work_coil", f=150, at=at(J, 21.2, .1), turn=J["turn"] + 60, h=deck),
        dict(who="woman", clip="walk_f", f=40, at=at(J, 10.5, .2), turn=J["turn"] + 180, h=deck),
        dict(who="gaelwoman", clip="kneel_tend", f=16, at=(60.2, -2331.6), to=(59.5, -2333.5), gaze=(59.5, -2333.5, .3)),
        dict(who="oldman", clip="drag", f=30, at=(43.2, -2329.6), to=(38, -2321)),
        dict(who="gaelwoman", clip="idle_f", f=20, at=(67.8, -2324.6), to=(66.2, -2325.4), gaze=(66.2, -2325.4, 1.55)),
        dict(who="woman", clip="idle_b", f=90, at=(66.2, -2325.4), to=(67.8, -2324.6), gaze=(67.8, -2324.6, 1.5), s=.97),
        dict(who="oldman", clip="idle_old", f=210, at=(54.4, -2329.8), to=(50., -2322.), gaze=(40., -2301., .4))])
    flock(L, 4, (93, -2358), 26, 13, SHEEP); flock(L, 9, (58, -2388), 30, 12, SHEEP)
    air([("Kittiwake", "glide", 45., -2305., 7.5, 300, 3, 14), ("Kittiwake", "up", 57., -2318., 10., 250, 6, -8), ("Kittiwake", "bank", 36., -2315., 5.2, 120, 0, 30), ("Kittiwake", "down", 64., -2340., 14., 20, 4, 5), ("Kittiwake", "glide", 28., -2330., 12., 80, 0, -18)])
    if not K.PREP:
        K.put("kittiwake_standing", K.T(*at(J, 23.0, -1.9), deck + .55, 250., 1.), "bird")
    for p in [p for p in P if p["kind"] in ("turfhouse", "blackhouse")][:12]:
        K.smoke((*at(p, 0, 1.), p["z0"] + dict(turfhouse_a=4.2, turfhouse_b=4.5).get(p["mesh"], 3.3)), wind=(-.9, .25), h=9., run=34, dens=.7, seed=p["x"] % 7)
    mat = K.land_material(L, wet=.2); h = eye
    if not K.PREP:
        L.mesh((cx, cz, h, head), h, K.fov(lens), mat); rocks(L, (cx, cz, h, head), mat); K.water(L, (cx, cz, h, head), amp=.03, wave=4., wind=70., small=.7)
    if not a.bare:
        K.grass(L, (cx + 25., cz - 35., 4.), head, near=6., reach=75., bend=0., cut=0., wide=100., long=.2)
    K.camera(cx, cz, h, head, 2.2, lens, 8., 45.); K.shoot(a.out)


def rel(cam, u, v, w):
    """u right, v ahead, w above the camera -> x, z, h"""
    d = math.radians(cam[3]); return cam[0] + v * math.sin(d) + u * math.cos(d), cam[1] - v * math.cos(d) + u * math.sin(d), cam[2] + w


def flight(a):
    """Vardvik as the rider sees it at about 100 m: the bay, the farms with their smoke, the jarl's garth"""
    os.environ.setdefault("HERO", "1024"); os.environ.setdefault("SMALL", "512"); cx, cz, head, h, lens, pit = [(-45., -1335., 27., 126., 24, -8.), (300., -1440., 38., 190., 30, -19.)][a.cam]
    K.sky("sun", heading=172., sun=3.4, el=36., strength=1., exposure=.6 if a.cam == 0 else .3, haze=15000., H=500., eye=h, glow=.12)
    L = K.Ground(HM, 20 - 1300, -1950 - 1300, 2600); P = K.village(L, 60, -1950, 1050, span=2100., n=4096, view=(cx, cz, head, 41), full=1., lod="~far")
    boat = lambda n, x, z, t, d: K.put(n, K.T(x, z, -d, t, 1.), "boat")  # noqa: E731
    boat("knarr_a~lite", 82., -1560., 150., 1.05); boat("knarr_a~far", 60., -2240., 60., 1.0)
    for x, z, t in ((40., -1660., 80.), (96., -1705., 200.), (150., -1700., 120.), (30., -2210., 20.)):
        boat("faering_afloat_a", x, z, t, .28)
    for k, (x, z) in enumerate(((255, -1850), (300, -1770), (330, -1960), (150, -1530), (250, -1600))):
        flock(L, 20 + k, (x + 18, z + 20), 34, 9, SHEEP)
    c = (cx, cz, h, head); R = [(*k, *rel(c, *q), *w) for k, q, w in ((("Gannet", "glide"), (-7., 19., -5.5), (40, -2, 12)), (("Gannet", "up"), (9.5, 34., -7.), (60, 3, -6)), (("Kittiwake", "bank"), (3., 27., -10.), (300, 0, 28)), (("Kittiwake", "glide"), (-16., 44., -9.), (330, 2, -10)))]
    air(R)
    for p in [p for p in P if p["kind"] in ("turfhouse", "blackhouse")]:
        K.smoke((*at(p, 0, 1.), p["z0"] + dict(turfhouse_a=4.2, turfhouse_b=4.5).get(p["mesh"], 3.3)), wind=(.95, -.3), h=11., run=46, dens=.55, seed=p["x"] % 7) if hash(p["x"]) % 3 else None
    mat = K.land_material(L)
    if not a.prep:
        L.mesh((cx, cz, h, head), h, K.fov(lens), mat); rocks(L, (cx, cz, h, head), mat, 2300.); K.water(L, (cx, cz, h, head), amp=.10, wave=11., wind=165., small=.5); K.TV.cloud_shadows(.22)
    K.camera(cx, cz, h, head, pit, lens); K.shoot(a.out)


def ledges(cam, n=2600, seed=3, wide=.85, tall=.6, far=230.):
    """places on the cliffs where a bird can stand, found by looking from the camera: (point, distance, turfy?)"""
    from mathutils import Vector
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get(); c = sc.camera; M = c.matrix_world; rng = np.random.default_rng(seed); out = []; up = Vector((0, 0, 1))
    for _ in range(n):
        d = (M.to_3x3() @ Vector((rng.uniform(-wide, wide), rng.uniform(-tall, tall), -1.))).normalized(); ok, p, q, i, o, m = sc.ray_cast(dg, M.translation, d, distance=far)
        if not ok or o.name.startswith(("water", "PL_")) or p.z < 6.:
            continue
        p2 = p + d * .35 + up * 1.5; ok, r, q, i, o, m = sc.ray_cast(dg, p2, -up, distance=3.)                                 # the shelf behind the edge that was hit
        if ok and q.z > .82 and all((r - g[0]).length > .55 for g in out):
            out.append((r, (r - M.translation).length, o.name))
    return out


def birds(a):
    """the west cliffs of Fuglabjarg in afternoon sun: gannets round the camera, birds on every shelf, puffins on the turf"""
    from mathutils import Matrix
    cx, cz, head, h, lens, pit = [(-6062., -15995., 320., 122., 28, -4.), (-6180., -16080., 122., 110., 28, -3.), (-6330., -16280., 330., 135., 28, -5.)][a.cam]
    K.sky("sun", heading=238., sun=4.0, el=33., strength=1., exposure=.5, haze=11000., H=420., eye=h, glow=.15)
    L = K.Ground(HM, cx - 1300, cz - 1500, 2600); mat = K.land_material(L); c = (cx, cz, h, head)
    R = [(*k, *rel(c, *q), *w) for k, q, w in ((("Gannet", "glide"), (-2.3, 8.0, .7), (62, 1, 14)), (("Gannet", "bank"), (6.5, 17., 3.2), (330, 0, 34)), (("Gannet", "up"), (-9., 24., -3.5), (95, 4, -5)), (("Gannet", "glide"), (3., 38., -8.), (25, -3, -16)), (("Gannet", "down"), (-15., 46., 6.), (200, 2, 8)),
         (("Puffin", "up"), (-1.1, 4.0, -.75), (352, 2, 6)), (("Puffin", "down"), (-.25, 5.6, -1.35), (345, 0, -8)), (("Puffin", "glide"), (.7, 7.6, -.9), (350, 0, 14)), (("Puffin", "bank"), (-2.6, 9.5, -2.3), (20, 0, 20)), (("Kittiwake", "glide"), (-5., 27., 4.), (300, 0, 20)), (("Kittiwake", "up"), (10., 33., -6.), (20, 5, -10)))]
    rng = np.random.default_rng(5); kinds = [q[:2] for q in R]
    for _ in range(90):
        k = kinds[rng.integers(len(kinds))]; v = rng.uniform(55, 420); R.append((*k, *rel(c, rng.uniform(-.7, .7) * v, v, rng.uniform(-.35, .28) * v), rng.uniform(0, 360), rng.uniform(-4, 6), rng.uniform(-30, 30)))
    air(R)
    if not a.prep:
        L.mesh(c, h, K.fov(lens), mat); rocks(L, c, mat, 1500.); K.water(L, c, amp=.22, wave=16., wind=120., small=.8); K.camera(cx, cz, h, head, pit, lens); bpy.context.view_layer.update(); n = {}
        if not a.bare:
            for p, d, nm in ledges(c, 6000, far=480.):
                turf = L.at(L.gx, p.x, -p.y) ** 2 + L.at(L.gz, p.x, -p.y) ** 2 < .7; r = rng.random()
                k = ("puffin_standing" if r < .7 else "gannet_standing") if turf and d < 240 else "gannet_sitting" if r < .3 else "gannet_standing" if r < .5 else "kittiwake_on_nest" if r < .7 else "guillemot_row" if r < .85 else "kittiwake_standing"
                K.put(k, Matrix.Translation(p - Vector((0, 0, .01))) @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Scale(rng.uniform(.93, 1.05), 4), "bird"); n[k] = n.get(k, 0) + 1
            print("on the shelves", n, flush=True); K.grass(L, (cx + 40 * math.sin(math.radians(head)), cz - 40 * math.cos(math.radians(head)), h), head, near=0., reach=90., bend=0., cut=0., wide=180., long=.8)
    K.camera(cx, cz, h, head, pit, lens); K.shoot(a.out)


def moor(a):
    """sheep on the moor by a stream, the fells behind, overcast"""
    x, z, head, side, lens = [(-1660., -5190., 138., 4., 26), (-14979., 9157., 319., -8., 28), (-1902., 13272., 206., 8., 28), (12995., 17152., 62., -8., 28)][a.cam]
    d = math.radians(head); cx, cz = x - 24 * math.sin(d) + side * math.cos(d), z + 24 * math.cos(d) + side * math.sin(d)
    L = K.Ground(HM, cx - 1100, cz - 1100, 2200); h = L.z(cx, cz) + 1.9; c = (cx, cz, h, head); K.sky("overcast", heading=head + 70, strength=1., exposure=.85, haze=8500., H=500., eye=h)
    mat = K.land_material(L); S = []
    for k, (u, v, r, n) in enumerate(((3., 17., 8., 5), (12., 30., 16., 8), (-20., 60., 30., 11), (25., 85., 40., 12))):
        q = rel(c, u, v, 0); S += flock(L, 40 + k, q[:2], r, n, SHEEP, slope=.5)
    if not a.prep:
        L.mesh(c, h, K.fov(lens), mat); rocks(L, c, mat, 1600.); K.TV.sea(L.H4)
    if not a.bare:
        K.grass(L, c, head, near=30., reach=105., bend=8., cut=8., tall=.12)
    K.camera(cx, cz, h, head, -4., lens, 8., 20.); K.shoot(a.out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("scene"); ap.add_argument("out"); ap.add_argument("--res", default="960x540"); ap.add_argument("--samples", type=int, default=48); ap.add_argument("--cam", type=int, default=0); ap.add_argument("--bare", action="store_true"); ap.add_argument("--prep", action="store_true", help="only pose the people and animals of the scene and store them")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:]); a.out = os.path.abspath(a.out); K.PREP = a.prep
    if a.prep:
        a.bare = True; K.land_material = K.smoke = K.fire = K.TV.sea = K.TV.blocks = K.TV.waters = K.camera = K.nothing; K.Ground.mesh = K.nothing
    K.begin(tuple(map(int, a.res.split("x"))), a.samples); globals()[a.scene](a)


main()

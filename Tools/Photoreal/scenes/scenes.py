"""The full scenes, made of the exported files alone.

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/scenes/lite.py -- <names>        far LODs of the houses (also --mid, --far, --full); once, and after a house changed
  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/scenes/scenes.py -- <scene> x --prep     poses the people and animals on today's ground and stores them
  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/scenes/scenes.py -- <scene> <out.png> [--res 960x540] [--samples 48] [--cam k] [--bare]     puts it together
  python3 Tools/Photoreal/bl.py Tools/Photoreal/scenes/shot.py -- <name of out.png>            takes the picture
  DEV=CPU python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/scenes/shot.py -- <name> [--tex 2048]      the same without the graphics chip: no damage, needs to be drawn once, 4 to 9 minutes at 1920x1080 and 128 samples. All eight final pictures of 1 January were taken so

lane: Ketilshofn between the turf houses   camp: the hunters' camp on Lundr at dusk (cam 2 the fire, cam 0 the nets)   harbour, flight: Vardvik   birds: Fuglabjarg   moor: sheep by a stream on Vardey
Memory (2 January): the guard stops a picture when it takes 19 GB, and shot.py takes about 4 GB more than the number Cycles prints: keep that under 15 GB. Only 2b and 6b come near it; they have
K.HOUSE, K.PER, K.STEEPCUT, K.THIN, HERO, SMALL and NEAR1K for it. Collapsing heather tiles makes them pinker: thin them out instead (K.THIN), and only there. FRESH=1 with --prep after a figure or the hound changed, or after an entry of K.BIRDPOSE changed (2 and 4).
Picture 1 stands before the mooring posts of jetty_a.glb: posts.py makes their surface, lite.py keeps them whole in the light copy.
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
    cx, cz, head, eye = 13152.4, 17712.6, 317., 1.62
    K.sky("overcast", turn=-20, strength=1.0, exposure=.88, haze=9000., H=400., eye=8.6, look="AgX - Medium High Contrast")
    L = K.Ground(HM, 13157 - 1000, 17500, 2200); P = K.village(L, 13135, 17700, 75, span=150., view=(cx, cz, head, 42), full=22.)
    N = near(P, 13145, 17687.4); S = K.stand
    S(L, "dress_peatstack_a", 13137.6, 17699.6, 5.); S(L, "dress_barrels_a", *at(N, 5.6, 4.6), N["turn"] + 20); S(L, "dress_creels_a", *at(N, 5.7, -1.9), N["turn"] + 200); S(L, "dress_firewood_a", *at(N, 5.4, -4.6), N["turn"] + 90)
    S(L, "dress_ropes_a", 13140.6, 17704.4, 15.); stones(L, [at(N, 5.6 + .62 * k, .5 + .16 * (-1) ** k - .10 * k) for k in range(7)]); S(L, "dress_tools_a", 13142.4, 17706.6, 150.)
    K.people(L, [
        dict(who="woman", clip="walk_f", f=14, at=(13147.2, 17703.8), to=(13150.4, 17710.4), gaze=(13150.6, 17711.4, 1.3)),
        dict(who="gaelwoman", clip="idle_f", f=60, at=(13138.9, 17695.4), to=(13137.4, 17694.6), gaze=(13137.4, 17694.6, 1.55)),
        dict(who="oldman", clip="idle_old", f=120, at=(13137.4, 17694.6), to=(13138.9, 17695.4), gaze=(13138.9, 17695.4, 1.5)),
        dict(who="oldman", clip="walk_amble", f=30, at=(13130.6, 17691.4), to=(13125., 17687.6), s=.97),
        dict(who="oldman", clip="kneel_tend", f=10, at=at(N, 6.7, -4.2), to=at(N, 5.4, -4.6), gaze=(*at(N, 5.4, -4.6), .5), s=1.01)])
    K.hound(L, (13149.3, 17705.9), (13151.6, 17711.5), "trot")
    for p, k in [(p, .5) for p in P if p["kind"] in ("turfhouse", "blackhouse")][:5]:
        mine = p is N                                                                          # over the near hall a thin, torn plume: from here one looks along it, and it gathered into a cloud
        K.smoke((*at(p, 0, 1.), p["z0"] + dict(turfhouse_a=4.2, turfhouse_b=4.5).get(p["mesh"], 3.3)), wind=(-.8, -.6), h=5.5, run=24, dens=k * (.55 if mine else 1.1), spread=.13 if mine else .20, seed=p["x"] % 7)
    mat = K.land_material(L, wet=.5); h = L.z(cx, cz) + eye; L.mesh((cx, cz, h, head), h, K.fov(28), mat); K.TV.sea(L.H4); hills((cx, cz, h, head), mat, L)
    if not a.bare:
        K.grass(L, (cx, cz, h), head, near=28., reach=120., cut=13., long=.26)
    K.camera(cx, cz, h, head, -3., 28, 8., 9.); K.shoot(a.out)


def stones(L, at_, seed=3):
    """a row of stepping stones, each at the height of its own bit of ground"""
    rng = np.random.default_rng(seed)
    for k, (x, z) in enumerate(at_):
        K.stand(L, "dress_steppingstone_" + "abcde"[k * 3 % 5], x, z, rng.uniform(0, 360), rng.uniform(.9, 1.2), sink=.02, tilt=.6)


def camp(a):
    """the hunters' camp on Lundr at dusk: fire, two braziers, the lean-tos, the net rack and the hound, all where Hunt.json has them; the ground worn as CampWear_camp_lundr.png says"""
    H = json.load(open(os.path.join(K.WORLD, "Hunt.json"))); C = next(c for c in H["camps"] if c["id"] == "camp_lundr"); fx, fz = 4228.7, 6962.
    cx, cz, head, eye, lens = [(4252.4, 6957.2, 266., 1.85, 30), (4241.5, 6946.8, 200., 1.6, 28), (4236.6, 6958.2, 254., 1.45, 27)][a.cam]
    if a.cam == 0:                                                                            # two dozen tiles of heather round the camera: what is further off takes smaller pictures, or the guard stops the job
        os.environ.setdefault("SMALL", "512"); os.environ.setdefault("NEAR1K", "14"); os.environ.setdefault("HERO", "1024"); K.STEEPCUT = (5, 2); K.THIN = True
    K.sky("dusk", heading=292., strength=.5, exposure=.45, haze=14000., H=500., eye=102.)
    L = K.Ground(HM, 4230 - 1100, 6962 - 1100, 2200); L.wear, L.floor = K.Raster(4230, 6962, 160., 1024), K.Raster(4230, 6962, 160., 1024)
    im = bpy.data.images.load(os.path.join(K.S.ROOT, "Data", "World", "CampWear_camp_lundr.png")); im.colorspace_settings.name = "Non-Color"; n = im.size[0]; px = np.empty(n * n * 4, "f4"); im.pixels.foreach_get(px); px = px.reshape(n, n, 4)[::-1]
    g = K.Raster(4230, 6962, 160., n); g.a = np.maximum(px[..., 0] * .75, px[..., 1]); X, Z = np.meshgrid(L.wear.x0 + (np.arange(1024) + .5) * 160 / 1024, L.wear.z0 + (np.arange(1024) + .5) * 160 / 1024); L.wear.a = g.at(X, Z)
    h = L.z(cx, cz) + eye; L.track = None                                                    # the eye stays where it was, whatever grows there; paths/lay.py reads the wear again
    if a.cam == 0:                                                                            # beside the net rack nobody walks up to the picture's edge: heath and long grass stand there between the trodden lines
        d = np.hypot(X - cx, Z - cz); L.wear.a = L.wear.a * (1 - .9 * np.clip(1.25 - d / 9.5, 0, 1) * np.clip((K.noise(X, Z, 2.6, 71) * .6 + K.noise(X, Z, 1.1, 72) * .4 - .30) / .16, 0, 1)).astype("f4")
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
        P(who="hornman", clip="warm_hands", f=150, at=seat(334, 2.6), to=F, gaze=(*F, .5)),
        P(who="netthrower", clip="work_coil", f=120, at=(4242.0, 6954.2), to=(4243.2, 6953.9), gaze=(4243.0, 6953.9, 1.0)),
        P(who="netthrower", clip="idle_wait", f=60, at=(4239.9, 6956.6), to=(4242.6, 6955.), gaze=(4242.0, 6954.2, 1.3), s=1.02, tone="_b"),
        P(who="watch", clip="walk_m", f=20, at=(4235.4, 6950.6), to=(4230., 6943.), gaze=(4222., 6934., 1.6))])
    K.hound(L, seat(120, 2.5), F, "lie")
    if not a.prep:
        for m in K.base("hearth") + K.base("brazier"):
            pass
        K.embers(5.); K.fire((fx, fz, L.z(fx, fz) + .10), .30, .95, 1.05, 6, lamp=300.)
        K.smoke((fx, fz, L.z(fx, fz) + 1.1), wind=(-.5, -.85), h=6., run=20, dens=.15, seed=2, soft=3.5)
        for s in C["structures"]:
            if s["kind"] == "brazier":
                K.fire((s["x"], s["y"], L.z(s["x"], s["y"]) + 1.27), .17, .5, .7, s["x"] % 5, lamp=170.)
    mat = K.land_material(L, wet=.25); L.mesh((cx, cz, h, head), h, K.fov(lens), mat); K.TV.sea(L.H4); hills((cx, cz, h, head), mat, L)
    if not a.bare:
        K.grass(L, (cx, cz, h), head, near=22., reach=80., long=.6, cut=9., **(dict(tall=.35, more=K.edge_heath(cx, cz)) if a.cam == 0 else {}))
    K.camera(cx, cz, h, head, -3.5, lens, 4., 20.); K.shoot(a.out)


def dry(L):
    """a test for flock(): no stream at the place or a metre and a half round it"""
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get()

    def f(x, z):
        for a in range(9):
            r = 0 if a == 8 else 1.5; ok, _, _, _, o, _ = sc.ray_cast(dg, (x + r * math.cos(a * .785), -z + r * math.sin(a * .785), L.z(x, z) + 25.), (0, 0, -1), distance=60.)
            if ok and o.name.startswith(("Water", "bank")):
                return False
        return True
    return f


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


def cropped(L, cam, got, span=160., seed=6):
    """sheep stand where they have eaten: short turf for about two metres round each one and along the few steps it came"""
    rng = np.random.default_rng(seed); L.graze = K.Raster(cam[0], cam[1], span, 1024)
    for x, z, *_ in got:
        L.graze.stroke((x, z), (x, z), 1.5, 1.5); a = rng.uniform(0, 6.28)
        for _ in range(3):
            a += rng.normal(0, .6); q = (x + 2.2 * math.cos(a), z + 2.2 * math.sin(a)); L.graze.stroke((x, z), q, .9, 1.3); x, z = q


def unlike(what, start, a, b, low=None, old=None):
    """no two alike: every thing of a kind gets its own colour between a and b (the game: a random number per instance into the material). what: how its name begins, start: how its materials begin; low: (height, colour) - below that height dirtier; old: two colours that roofs take on in patches of a metre or two with age"""
    n = 0
    for m in {q.material for o in bpy.context.scene.objects if o.type == "MESH" and o.name.startswith(what) for q in o.material_slots if q.material}:
        if not any(k in m.name for k in start) or m.get("unlike"):
            continue
        for p in [q for q in m.node_tree.nodes if q.type == "BSDF_PRINCIPLED" and q.inputs["Base Color"].links]:
            t = K.TV.NT(m); i = t.new("ShaderNodeObjectInfo").outputs["Random"]; k = t.mix(i, (*a, 1.), (*b, 1.)); k = t.vec("SCALE", k, scale=t.math("ADD", .84, t.math("MULTIPLY", t.math("FRACT", t.math("MULTIPLY", i, 7.31)), .32)))
            if old:
                ps = t.new("ShaderNodeNewGeometry").outputs["Position"]; n1, n2 = K.noise_node(t, ps, 2.1, 4), K.noise_node(t, t.vec("ADD", ps, (31., 17., 5.)), 1.3, 5); k = t.mix(t.math("MULTIPLY", t.ramp(t.math("ADD", n1, t.math("MULTIPLY", t.math("SUBTRACT", i, .5), .25)), .46, .62), .85), k, t.vec("MULTIPLY", k, old[0])); k = t.mix(t.math("MULTIPLY", t.ramp(n2, .52, .68), .8), k, t.vec("MULTIPLY", k, old[1]))
                f1, f2 = K.noise_node(t, ps, .55, 5), K.noise_node(t, t.vec("ADD", ps, (3., 7., 11.)), .17, 3); k = t.vec("SCALE", k, scale=t.math("ADD", .42, t.math("ADD", t.math("MULTIPLY", t.ramp(f1, .34, .66), .70), t.math("MULTIPLY", t.ramp(f2, .35, .65), .42))))        # tufts and the gaps between them
            if low:
                z = t.new("ShaderNodeSeparateXYZ"); g = t.new("ShaderNodeTexCoord"); t.link(g.outputs["Generated"], z.inputs[0]); q = K.noise_node(t, t.new("ShaderNodeNewGeometry").outputs["Position"], .16, 4); k = t.mix(t.math("MULTIPLY", t.math("SUBTRACT", 1., t.ramp(t.math("ADD", z.outputs[low[0]], t.math("MULTIPLY", t.math("SUBTRACT", q, .5), .7)), .22, .62)), .8), k, t.vec("MULTIPLY", k, low[1]))
            t.link(t.vec("MULTIPLY", p.inputs["Base Color"].links[0].from_socket, k), p.inputs["Base Color"]); m["unlike"] = 1; n += 1
    print("unlike:", what, n, "materials", flush=True)


SHEEP = ["sheep_ewe_graze", "sheep_ewe_stand", "sheep_lamb_graze", "sheep_ewe_lie", "sheep_ram_graze", "sheep_lamb_stand", "sheep_ewe_graze", "sheep_lamb_lie", "sheep_ram_stand", "sheep_ewe_look", "sheep_ewe_graze_b", "sheep_ewe_rest"]


def woolly():
    """wool as it is on the moor: off-white to peat-stained, darker at the belly and legs, no two the same"""
    unlike("sheep_", ("_wool", "_skin"), (.66, .60, .50), (.92, .88, .79), low=(2, (.66, .57, .45)))


def air(rows):
    """birds on the wing: (kind, pose, x, z, h, heading, pitch, bank); the gannets that sail by near the camera in their finest export, wings bent"""
    from mathutils import Matrix
    for kind, pose, x, z, h, hd, pit, bank in rows:
        k = K.flying(kind, pose, 0 if pose.startswith("sail") else 1)
        if not K.PREP:
            K.put(k, Matrix.Translation((x, -z, h)) @ Matrix.Rotation(math.radians(90 - hd), 4, "Z") @ Matrix.Rotation(math.radians(-pit), 4, "Y") @ Matrix.Rotation(math.radians(bank), 4, "X"), "bird")


def hills(cam, mat, L, far=900.):
    """the exported cliff pieces alone, for the places whose hills would be bare height map without them (lane, camp)"""
    d = math.radians(cam[3]); K.TV.FAR["pieces"] = far; K.TV.blocks(PLACE, (cam[0] + math.sin(d) * far * .6, cam[1] - math.cos(d) * far * .6), mat, L, reach=far, eye=cam); K.mem("hills")


def rocks(L, cam, mat, far=1500.):
    """the exported cliff pieces, stones, streams and falls round the view"""
    d = math.radians(cam[3]); K.TV.FAR["pieces"] = far + 900; K.TV.blocks(PLACE, (cam[0] + math.sin(d) * far * .6, cam[1] - math.cos(d) * far * .6), mat, L, eye=cam); K.TV.waters(L, cam); K.curtain(cam); K.mem("rocks")


def harbour(a):
    """Vardvik from a boat in the harbour in the last sun, which reaches it only over the open sea in the south-west: jetty, square, drawn-up boats, people at work, sheep on the slope"""
    os.environ.setdefault("HERO", "1024"); os.environ.setdefault("SMALL", "512"); cx, cz, head, eye, lens = [(57., -2284., 341., 2.5, 29), (35., -2291., 39., 1.45, 29)][a.cam]
    K.sky("low", heading=224., sun=7., el=12., strength=.85, exposure=.80, haze=3200., H=110., eye=1.5, glow=.30, lamp=(1., .68, .40), angle=1.1, sat=.75)
    L = K.Ground(HM, cx - 1100, cz - 1500, 2200); P = K.village(L, 40, -2370, 620, span=420., n=2800, view=(cx, cz, head, 38), full=1.)
    J = near(P, 70, -2317); deck = J["z0"] + 1.10; print("deck above the water", round(deck, 2), flush=True); S = K.stand
    boat = lambda n, x, z, t, d, roll=0.: K.put(n, K.T(x, z, -d, t, 1.), "boat")  # noqa: E731
    boat("faering_afloat_a", 44., -2307., 215., .29); boat("faering_afloat_a", 32., -2330., 130., .27); boat("sexaering_a~lite", *at(J, 17.5, 3.6), J["turn"] + 3, .36); boat("knarr_a~lite", 22., -2331. + 8, 28., 1.05)
    for n, u, v, t in (("dress_barrels_a", 3., 1.0, 10), ("dress_creels_a", 14.5, -1.0, 80), ("dress_ropes_a", 20.5, 1.1, 190)):
        K.put(n, K.T(*at(J, u, v), deck, J["turn"] + t, 1.), "thing")
    S(L, "dress_netheap_a~lite", 59.5, -2333.5, 30.); S(L, "dress_codrack_a~lite", 75.5, -2338.5, 100.); S(L, "dress_tools_a", 72., -2322.5, 40.); S(L, "dress_creels_a", 57.2, -2331.6, 200.)
    K.people(L, [                                                                             # three knots of people, each round one thing: the boat coming in, the nets, the fish rack
        dict(who="oldman", clip="call_wave", f=45, at=at(J, 21.0, .5), to=(44., -2307.), h=deck),
        dict(who="woman", clip="idle_f", f=120, at=at(J, 19.6, -.3), to=(44., -2307.), h=deck),
        dict(who="gaelwoman", clip="fidget_f_scratch", f=60, at=at(J, 8.5, .3), to=at(J, 20., .3), h=deck),
        dict(who="oldman", clip="kneel_tend", f=16, at=(60.4, -2331.4), to=(59.5, -2333.5), gaze=(59.5, -2333.5, .3)),
        dict(who="woman", clip="idle_b", f=90, at=(58.0, -2331.0), to=(59.7, -2332.6), gaze=(60.4, -2331.8, .9), s=.97),
        dict(who="gaelwoman", clip="idle_f", f=20, at=(73.6, -2335.6), to=(74.8, -2336.6), gaze=(74.8, -2336.6, 1.55)),
        dict(who="oldman", clip="idle_old", f=210, at=(74.9, -2336.7), to=(73.6, -2335.6), gaze=(73.6, -2335.6, 1.5))])
    flock(L, 4, (93, -2358), 26, 13, SHEEP); flock(L, 9, (58, -2388), 30, 12, SHEEP); woolly()
    air([("Kittiwake", "glide", 45., -2305., 7.5, 300, 3, 14), ("Kittiwake", "up", 57., -2318., 10., 250, 6, -8), ("Kittiwake", "bank", 36., -2315., 5.2, 120, 0, 30), ("Kittiwake", "down", 64., -2340., 14., 20, 4, 5), ("Kittiwake", "glide", 28., -2330., 12., 80, 0, -18)])
    if not K.PREP:
        q = K.top(*at(J, 23.0, -1.9)); print("gull on the post", [round(float(v), 2) for v in q], "deck", round(deck, 2)); K.put("kittiwake_standing", K.T(*q, 250., 1.), "bird")
    for p in [p for p in P if p["kind"] in ("turfhouse", "blackhouse")][:12]:
        K.smoke((*at(p, 0, 1.), p["z0"] + dict(turfhouse_a=4.2, turfhouse_b=4.5).get(p["mesh"], 3.3)), wind=(-.9, .25 + .5 * (p["x"] % 1.) - .25), h=6.5 + 6. * (p["z"] % 1.), run=26 + 18 * (p["x"] * 7 % 1.), dens=.3 + .45 * (p["z"] * 5 % 1.), spread=.16 + .1 * (p["x"] * 3 % 1.), seed=p["x"] % 7)
    mat = K.land_material(L, wet=.2, tide=True); h = eye
    if not K.PREP:
        L.mesh((cx, cz, h, head), h, K.fov(lens), mat); rocks(L, (cx, cz, h, head), mat); K.water(L, (cx, cz, h, head), amp=.022, wave=3.2, wind=70., small=.6); K.strand(L, (cx, cz), head, half=44., reach=150., n=90000)
    if not a.bare:
        K.grass(L, (cx - 14., cz - 50., 4.), head, near=0., reach=150., cut=0., wide=85., long=.3)
    K.camera(cx, cz, h, head, 1., lens, 8., 45.); K.shoot(a.out)


def rel(cam, u, v, w):
    """u right, v ahead, w above the camera -> x, z, h"""
    d = math.radians(cam[3]); return cam[0] + v * math.sin(d) + u * math.cos(d), cam[1] - v * math.cos(d) + u * math.sin(d), cam[2] + w


def flight(a):
    """Vardvik as the rider sees it at about 100 m: the bay, the farms with their smoke, the jarl's garth"""
    os.environ.setdefault("HERO", "1024"); os.environ.setdefault("SMALL", "512"); cx, cz, head, h, lens, pit = [(-45., -1335., 27., 126., 24, -8.), (600., -1800., 235., 158., 30, -13.), (330., -1490., 36., 158., 30, -14.)][a.cam]
    K.sky("sun", heading=(172., 305., 300.)[a.cam], sun=3.4 if a.cam == 0 else 4.8, el=36. if a.cam == 0 else 24., strength=1. if a.cam == 0 else .8, exposure=.68 if a.cam == 0 else .85, haze=15000. if a.cam == 0 else 13000., H=500., eye=h, glow=.12, look="AgX - Medium High Contrast" if a.cam == 0 else "AgX - High Contrast")
    K.STEEPCUT = (4, 2) if a.cam else (6, 3)
    L = K.Ground(HM, 20 - 1300, -1950 - 1300, 2600); P = K.village(L, 60, -1950, 1050, span=2100., n=4096, view=(cx, cz, head, 41), full=330. if a.cam else 1., lod="~far", wide=.8)
    boat = lambda n, x, z, t, d: K.put(n, K.T(x, z, -d, t, 1.), "boat")  # noqa: E731
    boat("knarr_a~lite", 82., -1560., 150., .5); boat("knarr_a~far", 60., -2240., 60., .5)
    for x, z, t in ((40., -1660., 80.), (96., -1705., 200.), (150., -1700., 120.), (30., -2210., 20.)):
        boat("faering_afloat_a", x, z, t, .28)
    for k, (x, z) in enumerate(((255, -1850), (300, -1770), (330, -1960), (150, -1530), (250, -1600))):
        flock(L, 20 + k, (x + 18, z + 20), 34, 9, SHEEP)
    c = (cx, cz, h, head); R = [(*k, *rel(c, *q), *w) for k, q, w in ((("Gannet", "sail"), (-7., 19., -5.5), (40, -2, 12)), (("Gannet", "up"), (9.5, 34., -7.), (60, 3, -6)), (("Kittiwake", "bank"), (3., 27., -10.), (300, 0, 28)), (("Kittiwake", "glide"), (-16., 44., -9.), (330, 2, -10)))]
    air(R); woolly()
    unlike("house", ("pl_", "Sod"), (.66, .62, .42), (1.0, .84, .70), old=((1.10, .90, .66), (.46, .52, .44))); unlike("house", ("Gneiss", "Basalt"), (.50, .51, .50), (.86, .83, .78)); unlike("house", ("Straw", "Earth", "Peat"), (.55, .55, .54), (.98, .92, .84), old=((.52, .50, .46), (.78, .92, .52)))
    for p in [p for p in P if p["kind"] in ("turfhouse", "blackhouse")]:
        K.smoke((*at(p, 0, 1.), p["z0"] + dict(turfhouse_a=4.2, turfhouse_b=4.5).get(p["mesh"], 3.3)), wind=(.95, -.3), h=11., run=46, dens=.40, seed=p["x"] % 7) if hash(p["x"]) % 3 and not a.cam else None
    for p in [p for p in P if a.cam and p["kind"] in ("turfhouse", "blackhouse")]:                                         # a hearth just fed, one banked down, most nearly out: no two plumes alike
        q = np.random.default_rng(int(abs(p["x"] * 31 + p["z"] * 17))); u = q.random()
        if u < .62:
            g = 1. if u < .12 else .45 if u < .34 else .2; w = rad(-17 + q.normal(0, 13)); K.smoke((*at(p, 0, 1.), p["z0"] + dict(turfhouse_a=4.2, turfhouse_b=4.5).get(p["mesh"], 3.3)), wind=(math.cos(w), math.sin(w)), h=q.uniform(4, 9) + 9 * g * q.random(), run=q.uniform(14, 26) + 46 * g * q.random(), r0=q.uniform(.15, .28) + .2 * g, dens=q.uniform(.10, .22) + .15 * g, spread=q.uniform(.14, .30), soft=q.uniform(.2, 1.2), col=tuple(np.array((.62, .66, .72)) * q.uniform(.8, 1.1)), seed=q.uniform(0, 40))
    K.HOUSE = 500000 if a.cam else 150000; K.PER = 1.8 if a.cam else 2.2
    mat = K.land_material(L)
    if not a.prep:
        L.mesh((cx, cz, h, head), h, K.fov(lens), mat); rocks(L, (cx, cz, h, head), mat, 2300.); K.water(L, (cx, cz, h, head), amp=.085, wave=9., wind=165., small=.5, lanes=.85); K.TV.cloud_shadows(.22)
        if a.cam and not a.bare:
            d = math.radians(head); K.grass(L, (cx + 70 * math.sin(d), cz - 70 * math.cos(d), h), head, near=0., reach=420., cut=0., wide=50.)
    K.camera(cx, cz, h, head, pit, lens); K.shoot(a.out)


def ledges(cam, n=2600, seed=3, wide=.85, tall=.6, far=230., close=75.):
    """places on the cliffs where a bird can stand, found by looking from the camera: (point, distance, name). Near by, each shelf that was found is walked along, so that it fills up"""
    from mathutils import Vector
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get(); c = sc.camera; M = c.matrix_world; rng = np.random.default_rng(seed); out = []; up = Vector((0, 0, 1)); grid = {}; no = ("water", "PL_", "bird", "animal", "sea", "smoke"); ok_ = lambda o: not o.name.startswith(no) or o.name.startswith("PL_ground_steep")  # noqa: E731

    def add(r, gap):
        k = tuple(int(math.floor(v / .8)) for v in r)
        if any((r - g).length < gap for i in (-1, 0, 1) for j in (-1, 0, 1) for l_ in (-1, 0, 1) for g in grid.get((k[0] + i, k[1] + j, k[2] + l_), ())):
            return False
        grid.setdefault(k, []).append(r); return True

    def shelf(p, name):
        ok, r, q, i, o, m = sc.ray_cast(dg, p, -up, distance=3.)
        if not ok or q.z <= .80 or not ok_(o):
            return None
        sl = o.material_slots; sod = o.type == "MESH" and sl and i < len(o.data.polygons) and sl[min(o.data.polygons[i].material_index, len(sl) - 1)].material; return r, o.name + ("|turf" if sod and sod.name.startswith("sod") else "")
    for _ in range(n):
        d = (M.to_3x3() @ Vector((rng.uniform(-wide, wide), rng.uniform(-tall, tall), -1.))).normalized(); ok, p, q, i, o, m = sc.ray_cast(dg, M.translation, d, distance=far)
        if not ok or not ok_(o) or p.z < 6.:
            continue
        g = shelf(p + d * .35 + up * 1.5, o.name)                                             # the shelf behind the edge that was hit
        if not g or not add(g[0], .55):
            continue
        out.append((g[0], (g[0] - M.translation).length, g[1])); near_ = out[-1][1] < close
        side = Vector((-d.y, d.x, 0)).normalized()
        for k in range(14 if near_ else 5):
            t = rng.uniform(-3.2, 3.2); q_ = shelf(g[0] + side * t + d * rng.normal(0, .3) + up * .9, "")
            if q_ and abs(q_[0].z - g[0].z) < .7 and add(q_[0], rng.uniform(.42, .7)):
                out.append((q_[0], (q_[0] - M.translation).length, q_[1]))
    return out


def birds(a):
    """the west cliffs of Fuglabjarg in afternoon sun: gannets round the camera, birds on every shelf, puffins on the turf"""
    from mathutils import Matrix
    cx, cz, head, h, lens, pit = [(-6150., -16172., 326., 92., 28, -5.), (-6180., -16080., 122., 110., 28, -3.), (-6330., -16280., 330., 135., 28, -5.)][a.cam]
    K.sky("sun", heading=238., sun=4.0, el=33., strength=1., exposure=.62, haze=11000., H=420., eye=h, glow=.15)
    L = K.Ground(HM, cx - 1300, cz - 1500, 2600); mat = K.land_material(L); c = (cx, cz, h, head)
    R = [(*k, *rel(c, *q), *w) for k, q, w in ((("Gannet", "sail"), (-3.7, 8.0, 1.15), (74, 1, 24)), (("Gannet", "bank"), (6.5, 17., 3.2), (330, 0, 34)), (("Gannet", "up"), (-9., 24., -3.5), (95, 4, -5)), (("Gannet", "glide"), (3., 38., -8.), (25, -3, -16)), (("Gannet", "down"), (-15., 46., 6.), (200, 2, 8)),
         (("Puffin", "up"), (-1.1, 4.0, -.75), (352, 2, 6)), (("Puffin", "down"), (-.25, 5.6, -1.35), (345, 0, -8)), (("Puffin", "glide"), (.7, 7.6, -.9), (350, 0, 14)), (("Puffin", "bank"), (-2.6, 9.5, -2.3), (20, 0, 20)), (("Kittiwake", "glide"), (-5., 27., 4.), (300, 0, 20)), (("Kittiwake", "up"), (10., 33., -6.), (20, 5, -10)))]
    rng = np.random.default_rng(5); kinds = [(q[0], "glide" if q[1].startswith("sail") else q[1]) for q in R]
    for _ in range(90):
        k = kinds[rng.integers(len(kinds))]; v = rng.uniform(55, 420); R.append((*k, *rel(c, rng.uniform(-.7, .7) * v, v, rng.uniform(-.35, .28) * v), rng.uniform(0, 360), rng.uniform(-4, 6), rng.uniform(-30, 30)))
    air(R)
    if not a.prep:
        L.mesh(c, h, K.fov(lens), mat); rocks(L, c, mat, 1500.); K.guano(c); K.water(L, c, amp=.22, wave=16., wind=120., small=.8); K.camera(cx, cz, h, head, pit, lens); bpy.context.view_layer.update(); n = {}
        dg = bpy.context.evaluated_depsgraph_get()

        def level(p):
            z = []
            for u, v in ((1.2, 0), (-1.2, 0), (0, 1.2), (0, -1.2)):
                ok, q, *_ = bpy.context.scene.ray_cast(dg, p + Vector((u, v, 1.6)), (0, 0, -1), distance=3.2); z.append(q.z - p.z if ok else 9.)
            return max(map(abs, z)) < .85
        if not a.bare:
            for p, d, nm in ledges(c, 14000, far=420., close=190.):
                if nm.startswith("PL_ground_steep") and not level(p):                            # the level strip under the slope is a place for birds, the steps in its turf are not
                    continue
                turf = L.at(L.gx, p.x, -p.y) ** 2 + L.at(L.gz, p.x, -p.y) ** 2 < .7 and not nm.startswith(("b", "cliff", "column", "flow")); r = rng.random(); t = float(K.noise(p.x, p.y, 34., 2)) + .5 * float(K.noise(p.z, p.x, 13., 5)) - .25              # each kind keeps to its own shelves
                if turf or nm.endswith("|turf") and t >= .47:                                   # puffins stand about their burrows in companies, most of the slope is empty; no kittiwake or guillemot on turf
                    if d > 85 or float(K.noise(p.x, p.y, 15., 12)) * .7 + float(K.noise(p.x, p.y, 4., 13)) * .3 < .60:
                        continue
                    k = "puffin_standing"
                elif d < 85 and float(K.noise(p.x, p.y, 11., 9)) > .56:                      # puffins keep to the turf at the rim, in companies
                    k = "puffin_standing"
                else:
                    k = ("gannet_sitting" if r < .55 else "gannet_standing") if t < .47 else ("kittiwake_on_nest" if r < .75 else "kittiwake_standing") if t < .60 else ("guillemot_row" if r < .8 else "guillemot_row")
                away = math.atan2(p.y + cz, p.x - cx); yaw = away + (rng.choice([-1, 1]) * rng.uniform(.3, 1.75) if k.startswith("puffin") else math.pi + rng.normal(0, .9))                                         # most look out to sea, that is to the camera
                K.put(k, Matrix.Translation(p - Vector((0, 0, .01))) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(rng.uniform(.93, 1.05), 4), "bird"); n[k] = n.get(k, 0) + 1
            print("on the shelves", n, flush=True); K.grass(L, (cx + 40 * math.sin(math.radians(head)), cz - 40 * math.cos(math.radians(head)), h), head, near=0., reach=90., bend=0., cut=0., wide=180., long=.8)
    K.camera(cx, cz, h, head, pit, lens); K.shoot(a.out)


def moor(a):
    """sheep on the moor by a stream, the fells behind, overcast"""
    x, z, head, side, lens = [(-1668.6, -5183.5, 162., 4., 26), (-14979., 9157., 319., -8., 28), (-1902., 13272., 206., 8., 28), (12995., 17152., 62., -8., 28)][a.cam]
    d = math.radians(head); cx, cz = x - 24 * math.sin(d) + side * math.cos(d), z + 24 * math.cos(d) + side * math.sin(d)
    L = K.Ground(HM, cx - 1100, cz - 1100, 2200); L.mild = .55; h = L.z(cx, cz) + 1.9; c = (cx, cz, h, head); K.sky("overcast", heading=head + 70, strength=1., exposure=.85, haze=8500., H=500., eye=h)
    mat = K.land_material(L); S = []
    if not a.prep:
        L.mesh(c, h, K.fov(lens), mat); rocks(L, c, mat, 1600.); K.banks(L, c); K.bedstones(L, c); K.TV.sea(L.H4); bpy.context.view_layer.update()
    for k, (u, v, r, n) in enumerate(((-5.5, 12.5, 3.5, 3), (3., 17., 8., 5), (12., 30., 16., 8), (-20., 60., 30., 11), (25., 85., 40., 12))):
        q = rel(c, u, v, 0); S += flock(L, 40 + k, q[:2], r, n, SHEEP, slope=.5, keep=dry(L))
    woolly(); cropped(L, c, S); unlike("bank", ("",), (.60, .59, .57), (1.35, 1.30, 1.18))
    if not a.bare:
        K.grass(L, c, head, near=30., reach=150., cut=11., tall=.12)
    K.camera(cx, cz, h, head, -4., lens, 8., 20.); K.shoot(a.out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("scene"); ap.add_argument("out"); ap.add_argument("--res", default="960x540"); ap.add_argument("--samples", type=int, default=48); ap.add_argument("--cam", type=int, default=0); ap.add_argument("--bare", action="store_true"); ap.add_argument("--prep", action="store_true", help="only pose the people and animals of the scene and store them")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:]); a.out = os.path.abspath(a.out); K.PREP = a.prep
    if a.prep:
        a.bare = True; K.land_material = K.smoke = K.fire = K.TV.sea = K.TV.blocks = K.TV.waters = K.camera = K.nothing; K.Ground.mesh = K.nothing
    K.begin(tuple(map(int, a.res.split("x"))), a.samples); globals()[a.scene](a)


main()

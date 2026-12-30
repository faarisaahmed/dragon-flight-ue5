"""The full scenes.   python3 Tools/Photoreal/bl.py Tools/Photoreal/scenes/scenes.py -- <scene> <out.png> [--res 960x540] [--samples 48] [--cam k] [--bare]
lane: a village lane at Kaupangr   camp: the hunters' camp on Lundr at dusk   harbour, flight: Vardvik   birds: Fuglabjarg   moor: sheep and a stream
--bare: without the plants, for quick looks at the placing"""
import argparse
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K  # noqa: E402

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
    K.sky("overcast", turn=-20, strength=1.0, exposure=.45, haze=9000., H=400., eye=8.6, look="AgX - Medium High Contrast")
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
        K.smoke((*at(p, 0, 1.), p["z0"] + dict(turfhouse_a=4.2, turfhouse_b=4.5).get(p["mesh"], 3.3)), wind=(-.8, -.6), h=5.5, run=24, dens=k, seed=p["x"] % 7)
    mat = K.land_material(L, wet=.5); h = L.z(cx, cz) + eye; L.mesh((cx, cz, h, head), h, K.fov(28), mat); K.TV.sea(L.H4)
    if not a.bare:
        K.grass(L, (cx, cz, h), head, near=26., reach=95., bend=3., long=.35)
    K.camera(cx, cz, h, head, -3., 28, 8., 9.); K.shoot(a.out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("scene"); ap.add_argument("out"); ap.add_argument("--res", default="960x540"); ap.add_argument("--samples", type=int, default=48); ap.add_argument("--cam", type=int, default=0); ap.add_argument("--bare", action="store_true"); ap.add_argument("--prep", action="store_true", help="only pose the people and animals of the scene and store them")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:]); a.out = os.path.abspath(a.out); K.PREP = a.prep
    if a.prep:
        a.bare = True; K.land_material = K.smoke = K.fire = K.TV.sea = K.TV.blocks = K.TV.waters = K.camera = K.nothing; K.Ground.mesh = K.nothing
    K.begin(tuple(map(int, a.res.split("x"))), a.samples); globals()[a.scene](a)


main()

"""The paths on the real land with the grass and nothing else (no houses, no people).   bl.py paths/path_test.py -- <out folder> --at lane,slope,shore,camp --shots 0.5,1.7,5,30,150 --light overcast,low [--res 960x540] [--samples 48] [--bare]
0.5, 1.7: eye height on the way; 5 and more: metres from the camera to the middle of the picture, from above. OLDPATH=1: the paths as they were"""
import argparse
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scenes")); sys.path.insert(0, HERE)
import bpy  # noqa: E402
import kit as K  # noqa: E402

HM = os.path.join(K.WORLD, "Heightmap_8129.r16")
AT = dict(lane=(13152.4, 17712.6, 317.), slope=(244.8, -2105.2, 292.), shore=(-112., -2366., 285.), camp=(4241.5, 6926., 190.), road=(4240.6, 6931., 20.))            # x, z, looking towards
SKY = dict(overcast=(dict(light="overcast", exposure=.8), .6), low=(dict(light="low", sun=6., el=11., strength=.8, exposure=.75, lamp=(1., .72, .46), sat=.8), .2))         # and how lately it rained


def one(a, at, sh, li):
    x, z, head = AT[at]; K.begin(tuple(map(int, a.res.split("x"))), a.samples)
    for q in (K.SW.LIB, K.SC.LIB, K.CUT, K.BASE, K.MATS):
        q.clear()
    d = math.radians(head); sc = bpy.context.scene; sc.cycles.device = "GPU"; sc.render.threads_mode = "AUTO"; s, wet = SKY[li]; s = dict(s); r = float(sh); span = 150. if r < 50 else 420.; L = K.Ground(HM, x, z, 1600)
    L.wear, L.floor, L.calm = (K.Raster(x, z, span, 1024) for _ in range(3)); L.path = None; L.mild = 0.
    if os.environ.get("OLDPATH"):                                                              # as scenes/kit.py village() draws them
        import json
        for q in json.load(open(os.path.join(K.WORLD, "Paths.json")))["settlements"].values():
            N = q["nodes"]
            for i, j in q["links"]:
                p, c = N[i], N[j]
                if max(abs(p[0] - x), abs(p[1] - z)) < span / 2 + 8:
                    w = (p[4] + c[4]) / 2 * 1.15; L.wear.stroke(p[:2], c[:2], w * .28, w * .42 + .22); L.calm.stroke(p[:2], c[:2], w * .4, 1.9)
    if r < 3:
        cx, cz, h, pit = x, z, L.z(x, z) + r, -24. if r < 1 else -15.
    else:
        up = max(1.9, r * (.42 if r < 20 else .36)); cx, cz = x - r * math.sin(d), z + r * math.cos(d); h = max(L.z(cx, cz) + 1.7, L.z(x, z) + up); pit = math.degrees(math.atan2(L.z(x, z) - h, r)) + 1.
    if li != "overcast":
        s["heading"] = (head + a.side) % 360
    K.sky(haze=14000., H=500., eye=h, **s); mat = K.land_material(L, wet=wet); lens = 28. if r < 5 else 35.; L.mesh((cx, cz, h, head), h, K.fov(lens), mat)
    if at == "shore":
        K.TV.sea(L.H4)
    if not a.bare:
        K.grass(L, (cx, cz, h), head, near=28., reach=110. if r < 50 else 300., cut=11., wide=62., long=.2)
    K.camera(cx, cz, h, head, pit, lens); K.haze_all(); K.lean(); K.shed(); K.tests(); K.mem("ready"); K.S.render(os.path.join(os.path.abspath(a.out), f"{at}_{sh}_{li}{'_old' if os.environ.get('OLDPATH') else ''}.png"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--at", default="lane"); ap.add_argument("--shots", default="1.7"); ap.add_argument("--light", default="overcast"); ap.add_argument("--res", default="960x540"); ap.add_argument("--samples", type=int, default=40); ap.add_argument("--side", type=float, default=70.); ap.add_argument("--bare", action="store_true"); a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    for at in a.at.split(","):
        for sh in a.shots.split(","):
            for li in a.light.split(","):
                one(a, at, sh, li)

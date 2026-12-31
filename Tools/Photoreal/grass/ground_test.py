"""The test ground: pieces of the real land with nothing on them but what grows there.   bl.py grass/ground_test.py -- <out folder> --at lane,moor,slope --shots 0.5,1.7,3down,10,30,100,300,1000 --light overcast,sun,low [--res 960x540] [--samples 48]
0.5, 1.7: eye height; 3down: from the dragon's head straight down; 10 and more: metres from the camera to the middle of the picture. OLDGRASS=1: the grass as it was"""
import argparse
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scenes"))
import bpy  # noqa: E402
import kit as K  # noqa: E402

HM = os.path.join(K.WORLD, "Heightmap_8129.r16")
AT = dict(lane=(13143., 17702.5, 317.), moor=(-1660., -5207., 162.), slope=(93., -2440., 341.), hay=(255., -1850., 38.))           # x, z, looking towards
SKY = dict(overcast=dict(light="overcast", exposure=.8), sun=dict(light="sun", sun=3.6, el=38., exposure=.5, turn=40.), low=dict(light="low", sun=6., el=11., strength=.8, exposure=.75, lamp=(1., .72, .46), sat=.8))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--at", default="lane"); ap.add_argument("--shots", default="1.7"); ap.add_argument("--light", default="overcast"); ap.add_argument("--res", default="960x540"); ap.add_argument("--samples", type=int, default=40); ap.add_argument("--side", type=float, default=70., help="the sun's place, degrees from the view"); a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    for at in a.at.split(","):
        for sh in a.shots.split(","):
            for li in a.light.split(","):
                one(a, at, sh, li)


def one(a, at, sh, li):
    x, z, head = AT[at]; K.begin(tuple(map(int, a.res.split("x"))), a.samples); K.SW.LIB.clear(); K.SC.LIB.clear(); K.CUT.clear(); K.BASE.clear(); K.MATS.clear(); d = math.radians(head); sc = bpy.context.scene; sc.cycles.device = "GPU"; sc.render.threads_mode = "AUTO"
    s = dict(SKY[li]); L = K.Ground(HM, x, z, 1600); down = sh.endswith("down"); r = float(sh.replace("down", ""))
    if down:
        cx, cz, h, pit = x, z, L.z(x, z) + r, -90.
    elif r < 5:
        cx, cz, h, pit = x, z, L.z(x, z) + r, -16. if r < 1 else -14.
    else:                                                                                # r metres off, from the side of the slope that shows it: the eye rises with the distance
        up = max(1.7, r * .22); cx, cz = x - r * math.sin(d), z + r * math.cos(d); h = max(L.z(cx, cz) + 1.7, L.z(x, z) + up); pit = math.degrees(math.atan2(L.z(x, z) - h, r)) + 1.5
    if li != "overcast":
        s["heading"] = (head + a.side) % 360
    K.sky(haze=14000., H=500., eye=h, **s); mat = K.land_material(L); lens = 28. if r < 5 else 35.; L.mesh((cx, cz, h, head), h, 80. if down else K.fov(lens), mat); K.grass(L, (cx, cz, h), head, near=28., reach=120. if not down else 9., cut=11., wide=180. if down else 62., long=.2); K.camera(cx, cz, h, head, pit, lens)
    K.mem('grass'); K.haze_all(); K.lean(); K.shed(); K.tests(); K.mem("ready"); K.S.render(os.path.join(os.path.abspath(a.out), f"{at}_{sh}_{li}{'_old' if os.environ.get('OLDGRASS') else ''}.png"))


main()

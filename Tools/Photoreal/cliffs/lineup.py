"""Exported props side by side on rock ground: bl.py lineup.py -- --out x.png --light sun --gap .6 a.glb b.glb ..."""
import math, os, sys
import bpy
from mathutils import Vector
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import studio as S
a = sys.argv[sys.argv.index("--") + 1:]
def opt(k, d):
    if k in a:
        i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
    return d
out, light, gap, ground = opt("--out", "x.png"), opt("--light", "sun"), float(opt("--gap", ".6")), opt("--ground", "rock")
res, el, lens = opt("--res", "1800x800"), float(opt("--el", "14")), float(opt("--lens", "50"))
S.reset(); S.cycles(tuple(map(int, res.split("x"))), int(opt("--samples", "64")))
x, top, sink = 0., 0., float(opt("--sink", "0"))
for f in a:
    o = [q for q in S.load(f) if q.type == "MESH"]
    lo, hi = S.bounds(o)
    for q in o:
        q.matrix_world.translation += Vector((x - lo[0], -(lo[1] + hi[1]) / 2, -sink * (hi[2] - lo[2])))
    x += hi[0] - lo[0] + gap; top = max(top, hi[2])
w = x - gap
S.ground(ground, 60., 0.)
S.world(light)
r = tuple(map(int, res.split("x")))
S.camera((w / 2, 0, top * .38), max(w * 1.12, top * 2.4 * r[0] / r[1] * .6) * lens / 36., 8, el, lens)
S.render(out)

"""Several exported pieces in one Blender job, standing in the sea: bl.py looks.py -- [--res WxH] [--samples n] piece:light:az:el[:x,y,z,dist] ...
Whole piece without a point; with one a close look at that point (metres) from dist. -> _review/cliffs/<piece>_<light>_<az|close>.png"""
import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio as S
import assembly as A

a = sys.argv[sys.argv.index("--") + 1:]


def opt(k, d):
    if k in a:
        i = a.index(k)
        v = a[i + 1]
        del a[i:i + 2]
        return v
    return d


res, n = tuple(map(int, opt("--res", "1400x1200").split("x"))), int(opt("--samples", "56"))
last = None
for q in a:
    p = q.split(":")
    name, light, az, el = p[0], p[1], float(p[2]), float(p[3])
    f = os.path.join(A.KIT, name + ".glb")
    if not os.path.exists(f):
        print("[looks] missing", name)
        continue
    try:
        if last != name:
            S.reset()
            S.cycles(res, n)
            o = [x for x in S.load(f) if x.type == "MESH"]
            lo, hi = S.bounds(o)
            wet = name.startswith(("cliff_w", "col", "sea_", "shore"))
            if wet:
                A.sea()
            else:
                S.ground("turf" if name.startswith(("crag", "rock", "talus")) else "rock", 600., 0.)
            last = name
        S.world(light)
        if len(p) > 4:
            x, y, z, d = map(float, p[4].split(","))
            S.camera((x, y, z), d, az, el, 32.)
            tag = "close%g_%g" % (x, z)
        else:
            H, w = hi[2] - max(lo[2], 0), max(hi[0] - lo[0], hi[1] - lo[1])
            d = max(w * 1.15 / (36. / 40), H * 1.2 / (36. * res[1] / res[0] / 40)) + (hi[1] - lo[1]) * .4
            S.camera(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, max(lo[2], 0) + H * .47), d, az, el, 40.)
            tag = "%g" % az
        S.render(os.path.join(S.ROOT, "Data/Photoreal/_review/cliffs", f"{name}_{light}_{tag}.png"))
        print("[looks] done", name, tag, flush=True)
    except Exception as e:  # noqa: BLE001 - one bad file must not cost the others
        print("[looks] FAILED", q, repr(e), flush=True)

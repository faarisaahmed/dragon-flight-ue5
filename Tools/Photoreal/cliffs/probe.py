"""probe.py piece h key=value...: shape only, clay picture and area (how rough is it?). Keys go to Rock."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, torch
import pieces, lib, mesh as M, quick
from geo import Rock, surface_nets
out = sys.argv[1]
name, h = sys.argv[2], float(sys.argv[3])
kw = dict(a.split("=") for a in sys.argv[4:])
sp = pieces.PIECES[name]()
ms = sp["look"].mscale
L = [(lib.get("marble_cliff_04")["h"], 16. * ms, 1.2 * ms, 1), (lib.get("marble_cliff_02")["h"], 8.5 * ms, 1.2 * ms, 2)]
g = lambda k, d: float(kw.get(k, sp.get(k, d)))
rk = Rock(sp["lo"], sp["hi"], sp["macro"], sp["flows"], sp.get("panels", pieces.BIG), seed=sp["seed"], dip=sp.get("dip", (.03, -.02)), tuff_back=g("tuff_back", .8), loss=g("loss", .42), facet=g("facet", .5), layers=L,
          relief_gain=g("relief", .3), chips=g("chips", .22), chip=g("chip", .72), grid=sp.get("grid", .4), hidden=sp.get("hidden"), crown=sp.get("crown"), firm=sp.get("firm"), calm=(1.5, 7.) if sp["look"].sea == 0 else None, log=lambda *a: None)
S = rk.voxels(h)
v, q = surface_nets(S, sp["lo"], h)
f = M.tris(q)
print("nan verts", int(np.isnan(v).any(1).sum()), "of", len(v), "nan voxels", int(torch.isnan(S).sum()) if torch.is_tensor(S) else int(np.isnan(S).sum()))
f = f[~np.isnan(v[f]).any((1, 2))]; v = np.nan_to_num(v)
fn, ar = M.face_n(v, f)
print(name, kw, "tris", len(f), "area", round(ar.sum()), flush=True)
lo, hi = v.min(0), v.max(0); H = max(hi[2] - max(lo[2], 0), (hi - lo)[0]); c = (0, 0, H * .48)
if len(out) > 1:
    quick.picture(out, v, f, (-.95 * H, -1.35 * H, H * .55), c, fov=40)

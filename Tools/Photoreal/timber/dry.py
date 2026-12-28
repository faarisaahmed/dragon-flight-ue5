"""Quick test without stones, grass and plants: every recipe's wood only. dry.py name ... (writes _dry_<name>.glb)"""
import sys, time
import timber as M
from tparts import BT, X, T, R
import tb as B, tparts as H
no = lambda *a, **k: None  # noqa: E731
X.Face.build = no; X.Face.__init__ = no; X.core = no; X.loose = no; R.slab = no; BT.stone_ring = no; BT._cheek = no
T.mud = no; T.foot = no; T.klambra = no; T.cushions = no; BT._foot_ring = no; BT._threshold = no; BT._grass_roof = no; T.fringe = no
if "-w" in sys.argv:
    sys.argv.remove("-w"); H.shake_roof = no
f0 = M.st.write
M.st.write = lambda p, n, g: f0(p.replace(n + ".glb", "_dry_" + n + ".glb"), n, g)
M.st_json = None
import json
_d = json.dump
M.json.dump = lambda *a, **k: _d(*a, **k)
def fin(g, name, front, **k):
    import numpy as np
    a = {"+x": 0, "+y": -np.pi / 2, "-y": np.pi / 2}[front]
    g = g.moved(M.st.rotz(a))
    p = M.st.OUT + "/_dry_" + name + ".glb"
    n = f0(p, name, g); lo, hi = g.bounds(); print(name, n, lo.round(2), hi.round(2), {q: v // 1000 for q, v in g.tris(True).items()}, flush=True)
M.finish = fin
for n in sys.argv[1:]:
    t = time.time(); M.RECIPES[n](); print(n, round(time.time() - t, 1), "s")

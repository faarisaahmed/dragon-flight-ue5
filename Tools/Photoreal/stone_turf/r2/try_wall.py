import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import st, stones as X
from st import Geo, Path
rng = np.random.default_rng(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
g = Geo(); t = time.time()
hw, H, bat, Ly = .47, 1.4, .09, 4.2
mix = X.Mix(X.GN if 'ba' not in sys.argv else X.BA, seed=3)
u, v = np.array([0, 1.]), np.array([-1., 0])
q0 = X.quoins(g, (hw, 0), u, v, -.08, H, rng, mix, bat, first=0, maxv=.62)
q1 = X.quoins(g, (-hw, 0), u, -v, -.08, H, rng, mix, bat, first=1, maxv=.62)
p = Path([(0, 0), (0, Ly)])
F = X.Face(p.L, H, rng, obst=[(0, a, z0, z1) for a, b, z0, z1 in q0]); print('pack', time.time() - t, len(F.st), len(F.pins))
F.build(g, X.OnPath(p, hw, bat, 1), rng, mix)
X.core(g, X.OnPath(p, hw, bat, 1), p.L, H, rng, back=.2)
e = Path([(-hw, 0), (hw, 0)])
F = X.Face(e.L, H, rng, obst=[(0, b, z0, z1) for a, b, z0, z1 in q1] + [(e.L - b, e.L, z0, z1) for a, b, z0, z1 in q0])
F.build(g, X.OnPath(e, 0, bat, 1), rng, mix)
print(st.albedo(g))
print(st.write(os.path.join(st.PR, "_st_try", "wall.glb"), "wall", g), time.time() - t)

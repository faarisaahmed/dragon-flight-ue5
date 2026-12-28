import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import st, stones as X, turf as T
from st import Geo, Path
rng = np.random.default_rng(1); g = Geo(); t = time.time()
p = Path([(0, 4.0), (0, 0)])       # out = +x?
pl = X.OnPath(p, 0, .09, 1 if p.nn[0][0] > 0 else -1)
F = X.Face(p.L, .42, rng); F.build(g, pl, rng)
T.klambra(g, pl, p.L, 1.5, rng, z0=.38, seed=1)
print('wall', g.tris(), time.time() - t)
y = np.linspace(-.3, 4.3, 60); v = np.linspace(0, 1, 40)
Y, V = np.meshgrid(y, v, indexing='ij')
P = np.stack([.12 - 3.2 * V, Y, 1.72 + 2.3 * V - .05 * np.sin(V * 3.14)], -1)
S, N, Fd = T.sod_sheet(g, rng, P, 1, uv='arc')
print('sheet', g.tris())
T.grow(g, rng, S, Fd); print('grass', g.tris(True))
E = S[:, 0]; o = np.repeat([[1., 0]], len(E), 0)
T.sod_edge(g, rng, E, o); T.lip(g, rng, E, o)
T.earth(g, rng, [(1.2, 2, .7), ((1.2, 2), (3, 2.4), .35)])
print(st.albedo(g)); print(st.write(os.path.join(st.PR, "_st_try", "roof.glb"), "roof", g), time.time() - t)

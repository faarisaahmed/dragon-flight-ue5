import sys, time
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import numpy as np, torch
from geo import *
import pieces as P, glb
t0 = time.time()
log = lambda *a: print(f"{time.time() - t0:6.1f}", *a, flush=True)
h = float(sys.argv[2])
z = [(8 + 11, "block"), (1.3, "tuff"), (13, "col"), (7, "ent"), (1.8, "tuff"), (9, "block"), (1.1, "tuff"), (12, "slab"), (60, "col")]
import lib
L = [(lib.get("marble_cliff_04")["h"], 16., 1., 1), (lib.get("marble_cliff_02")["h"], 8.5, 1., 2)]
lo, hi = (-29, -9, -4), (29, 18, 66)
if len(sys.argv) > 3: lo, hi = eval(sys.argv[3])
rk = Rock(lo, hi, P.wall(), P.pile(z, 3), P.BIG, seed=5, dip=(.035, -.02), layers=L, log=log)
log("recipe"); S = rk.voxels(h)
log("nets"); v, q = surface_nets(S, lo, h); log(len(v), len(q))
f = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
n = np.zeros_like(v); fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
for k in range(3): n += np.stack([np.bincount(f[:, k], fn[:, c], len(v)) for c in range(3)], 1)
n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
import quick
c = [(lo[i] + hi[i]) / 2 for i in range(3)]
H = hi[2] - lo[2]
quick.picture(sys.argv[1] + "_q.png", v, f, (c[0] - 1.1 * H, -1.35 * H, c[2] + .1 * H), (c[0], 0, c[2]))
quick.picture(sys.argv[1] + "_f.png", v, f, (c[0] + .1 * H, -1.5 * H, c[2] - .05 * H), (c[0], 0, c[2]))
log("done")

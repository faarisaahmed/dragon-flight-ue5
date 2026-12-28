import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as B, numpy as np, st, props as R
g = st.Geo(); rng = np.random.default_rng(1)
B.fish_rack(g, rng, R.At((0, 0, 0), (1, 0, 0)), 2.2)
print(st.albedo(g))
st.write(os.path.join(st.PR if hasattr(st, "PR") else "Data/Photoreal", "_st_try", "tryfish.glb"), "tryfish", g)
print("tris", g.tris(), {m: v for m, v in g.tris(True).items()} if True else "")

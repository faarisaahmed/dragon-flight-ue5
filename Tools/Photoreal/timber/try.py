"""Small samples of every wood part, for quick looks:  try.py out.glb"""
import sys
import numpy as np
import timber as M
from timber import *
rng = np.random.default_rng(3); g = Geo()
for i, p in enumerate((2.0, 2.9, 5)):
    B.log(g, (-1.2, i * .5, .3), (1.2, i * .5, .3), .19, .28, rng, p=p, checks=4, neck=[(2.1, .12, .86)])
for i in range(6):
    B.plank(g, (-1 + i * .27, -.6, 0), (-1 + i * .27, -.6, 1.6), .24, .04, (0, -1, 0), rng, splits=2, top=(-.1, .1) if i > 2 else None)
rf = Roof(3, 2, 1.0, 1.9, oe=.3, og=.2, sag=0, x0=4)
H.shake_roof(g, rng, rf, moss=1); H.roof_wood(g, rng, rf, purlins=1); H.barge(g, rng, rf)
H.door(g, R.At((0, -1.5, 0), (0, -1, 0)), .9, 1.7, rng, ajar=.6)
H.light(g, R.At((-2, -1.5, 1), (0, -1, 0)), .45, .36, rng)
H.woodpile(g, rng, R.At((-3.5, 0, 0), (0, -1, 0)), 1.5, 1.0)
st.write(st.OUT + "/_tb_try.glb", "try", g); print(g.tris(True))

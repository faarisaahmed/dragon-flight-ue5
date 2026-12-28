import sys; sys.path.insert(0,'.')
import numpy as np, timber as M, tparts as H, tb as B
from tparts import Geo, st
g=Geo(); rng=np.random.default_rng(3)
H.carved(g,rng,(0,0,0),(0,0,2.2),.34,.075,(1,0,0),kind="ring",fine=(.15,2.1),ds=.006)
H.carved(g,rng,(0,.6,0),(0,.6,2.2),.34,.075,(1,0,0),kind="ribbon",fine=(.15,2.1),ds=.006)
g.paint(M.carvepaint,B.WOOD)
st.write(st.OUT+"/_dry_carve.glb","carve",g)

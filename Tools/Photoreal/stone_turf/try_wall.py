import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, st, stones as X
t=time.time(); rng=np.random.default_rng(3)
g=st.Geo()
p=st.Path([(-3,0),(3,0)])
pl=X.OnPath(p,batter=.10)
f=X.Face(p.L,lambda s:1.7+0*s,rng)
M=X.ROCK if os.path.isdir(st.MATDIR+"/ST_GreyFieldstone") else X.Mix(dict(BasaltFieldstoneA=.5,BasaltFieldstoneB=.2,GneissLichen=.3))
f.build(g,pl,rng,M)
X.core(g,pl,p.L,1.65,rng)
print(len(f.st),len(f.pins),g.tris(True),time.time()-t)
st.write(st.OUT+'/_try_wall.glb','wall',g)

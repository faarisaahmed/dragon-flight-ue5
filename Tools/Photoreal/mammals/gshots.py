"""Studio pictures of static .glb files:  gshots.py -- outprefix light[,light] shots ground file.glb [more: side by side] [--res WxH] [--samples n]
shots: 3q,3qr,side,front,back,top,low or close:x:y:z:dist:az:el[:lens]"""
import sys,os
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import studio as S
from shots import unflip
a=sys.argv[sys.argv.index('--')+1:]
def opt(k,d):
    if k in a: i=a.index(k); v=a[i+1]; del a[i:i+2]; return v
    return d
res=tuple(map(int,opt('--res','1000x700').split('x'))); smp=int(opt('--samples','48')); tb=int(opt('--tb','24')); out,lights,shots,gr=a[:4]; S.reset(); sc=S.cycles(res,smp); sc.cycles.transparent_max_bounces=tb; sc.cycles.device=os.environ.get('DEV','GPU'); objs=[]; x=0
for f in a[4:]:
    o=[q for q in S.load(f) if q.type=='MESH']; lo,hi=S.bounds(o)
    if len(a)>5:
        for q in o: q.location.y+=x-lo.y
        x+=hi.y-lo.y+.25
    objs+=o
S.ground(gr); unflip()        # hair normals as the game and scenes/kit.py use them
for L in lights.split(','):
    S.world(L)
    for i,s in enumerate(shots.split(',')):
        if s.startswith('close:'): v=[float(q) for q in s[6:].split(':')]; S.camera(v[:3],v[3],v[4],v[5],v[6] if len(v)>6 else 85)
        else: S.frame(objs,s,60)
        S.render(f'{out}_{L}_{s if not s.startswith("close") else "c%d"%i}.png')

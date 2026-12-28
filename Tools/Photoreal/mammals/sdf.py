"""Sculpting with signed distance fields: OpenVDB level sets edited box by box in numpy, and landmark warps (RBF). Runs in Blender's Python."""
import numpy as np, openvdb as vdb

def rbf_warp(P,src,dst,smooth=0.0,chunk=20000):
    """linear-kernel RBF with affine part: moves src landmarks onto dst and carries P along"""
    s=np.asarray(src,float); d=np.asarray(dst,float)-s; n=len(s)
    K=np.linalg.norm(s[:,None]-s[None],axis=2); K+=np.eye(n)*smooth; A=np.zeros((n+4,n+4)); A[:n,:n]=K; A[:n,n]=1; A[:n,n+1:]=s; A[n,:n]=1; A[n+1:,:n]=s.T
    w=np.linalg.lstsq(A,np.vstack([d,np.zeros((4,3))]),rcond=None)[0]; out=np.empty_like(P,dtype='f8')
    for i in range(0,len(P),chunk):
        q=P[i:i+chunk].astype('f8'); k=np.linalg.norm(q[:,None]-s[None],axis=2); out[i:i+chunk]=q+k@w[:n]+w[n]+q@w[n+1:]
    return out

def smin(a,b,k):
    h=np.clip(0.5+0.5*(b-a)/k,0,1); return b*(1-h)+a*h-k*h*(1-h)
def smax(a,b,k): return -smin(-a,-b,k)
def capsule(P,a,b,ra,rb=None):
    a=np.asarray(a,'f4'); b=np.asarray(b,'f4'); rb=ra if rb is None else rb; ab=b-a; t=np.clip(((P-a)@ab)/max(ab@ab,1e-12),0,1); return np.sqrt(((P-a-t[...,None]*ab)**2).sum(-1))-(ra+(rb-ra)*t)
def ellipsoid(P,c,r,R=None):
    q=P-np.asarray(c,'f4'); q=q@np.asarray(R,'f4') if R is not None else q; r=np.asarray(r,'f4'); k0=np.sqrt(((q/r)**2).sum(-1)); k1=np.sqrt(((q/(r*r))**2).sum(-1)); return k0*(k0-1)/np.maximum(k1,1e-9)
def frame(x,up=(0,0,1)):
    """columns: x (given), y, z"""
    x=np.asarray(x,float); x/=np.linalg.norm(x); y=np.cross(up,x); y/=np.linalg.norm(y); return np.stack([x,y,np.cross(x,y)],1)
def polyline(P,pts,rad):
    """distance to a tapering polyline (smooth enough with many points)"""
    d=None
    for i in range(len(pts)-1):
        c=capsule(P,pts[i],pts[i+1],rad[i],rad[i+1]); d=c if d is None else np.minimum(d,c)
    return d
def spline(pts,n):
    """Catmull-Rom through pts"""
    p=np.asarray(pts,float); p=np.vstack([2*p[0]-p[1],p,2*p[-1]-p[-2]]); out=[]; m=len(p)-3
    for t in np.linspace(0,m,n):
        i=min(int(t),m-1); u=t-i; a,b,c,d=p[i:i+4]; out.append(.5*((2*b)+(-a+c)*u+(2*a-5*b+4*c-d)*u*u+(-a+3*b-3*c+d)*u**3))
    return np.array(out)

class Field:
    def __init__(s,v,f,h,band=8):
        s.h=h; s.band=band; s.g=vdb.FloatGrid.createLevelSetFromPolygons(np.asarray(v,'f4'),triangles=np.asarray(f,'u4'),transform=vdb.createLinearTransform(h),halfWidth=band)
    @classmethod
    def empty(c,h,band=8):
        s=c.__new__(c); s.h=h; s.band=band; s.g=vdb.FloatGrid(background=h*band); s.g.transform=vdb.createLinearTransform(h); s.g.gridClass=vdb.GridClass.LEVEL_SET; return s
    def edit(s,lo,hi,fn,tile=True):
        """fn(P (nx,ny,nz,3), d) -> new d, inside the box lo..hi; worked in slabs along x to keep memory small"""
        i0=np.floor(np.asarray(lo)/s.h).astype(int); i1=np.ceil(np.asarray(hi)/s.h).astype(int)+1; m=max(8,int(5e6/max(1,(i1[1]-i0[1])*(i1[2]-i0[2])))) if tile else 1<<30; b=s.h*s.band
        for x in range(i0[0],i1[0],m):
            o=(int(x),int(i0[1]),int(i0[2])); n=np.array([min(x+m,i1[0])-x,i1[1]-i0[1],i1[2]-i0[2]]); a=np.empty(n,'f4'); s.g.copyToArray(a,ijk=o); ax=[(np.arange(n[k],dtype='f4')+o[k])*s.h for k in range(3)]; P=np.stack(np.meshgrid(*ax,indexing='ij'),-1); s.g.copyFromArray(np.clip(fn(P,a),-b,b).astype('f4'),ijk=o,tolerance=0.0)
    def smooth(s,lo,hi,it=1,mask=None):
        def f(P,a):
            for _ in range(it):
                b=a.copy(); b[1:-1,1:-1,1:-1]=(a[1:-1,1:-1,1:-1]*2+a[2:,1:-1,1:-1]+a[:-2,1:-1,1:-1]+a[1:-1,2:,1:-1]+a[1:-1,:-2,1:-1]+a[1:-1,1:-1,2:]+a[1:-1,1:-1,:-2])/8
                a=b if mask is None else a+(b-a)*mask(P)
            return a
        s.edit(lo,hi,f,False)
    def mesh(s,adapt=0.0,iso=0.0):
        v,t,q=s.g.convertToPolygons(isovalue=iso,adaptivity=adapt); f=np.concatenate([t.reshape(-1,3),q[:,[0,1,2]],q[:,[0,2,3]]]) if len(q) else t
        return v.astype('f4'),f[:,::-1].astype('i4')

# --- shared anatomy ops: all work on |y| (mirror-symmetric animals) -------------------------------------------------------
def eye_frame(surf,ax,R,tilt=14,sink=.90):
    """E centre, ax out of the head, u toward the outer corner, v up"""
    ax=np.asarray(ax,float); ax=ax/np.linalg.norm(ax); E=np.asarray(surf,float)-ax*R*sink; r=np.cross((0,0,1),ax); r/=np.linalg.norm(r); up=np.cross(ax,r); t=np.radians(tilt); return E,ax,r*np.cos(t)+up*np.sin(t),-r*np.sin(t)+up*np.cos(t)
def eye_op(P,d,fr,R,a,hi,lo,lid=.0012,blend=.0085,edge=.0011,fill=0.):
    """lids bulge over a ball, then an almond opening is cut behind the ball's surface"""
    E,ax,u0,v0=fr; Q=np.stack([P[...,0],np.abs(P[...,1]),P[...,2]],-1); q=Q-E.astype('f4'); r=np.linalg.norm(q,axis=-1); u,v,w=q@u0.astype('f4'),q@v0.astype('f4'),q@ax.astype('f4')
    if fill: d=smin(d,ellipsoid(Q,E+ax*fill*.2,(R+fill,)*3),blend*1.5)
    d=smin(d,r-(R+lid),blend); t=np.clip(u/a,-1,1); alm=np.maximum(np.where(v>0,v-hi*np.sqrt(np.maximum(0,1-np.abs(t)**2)),-v-lo*np.sqrt(np.maximum(0,1-np.abs(t)**1.8))),np.abs(u)-a); alm=np.maximum(alm,-w+R*.2); return smax(d,-np.maximum(alm,-(r-R*.80)),edge)
def nose_op(P,d,c,s,pitch=0.,slit=1.,button=1.,sep=1.):
    """a mammal's nose leather: button, wings, comma nostrils, philtrum. c = centre, s = size (hound = 1), pitch deg nose-down"""
    q=P-np.asarray(c,'f4'); t=np.radians(pitch); x=q[...,0]*np.cos(t)-q[...,2]*np.sin(t); z=q[...,0]*np.sin(t)+q[...,2]*np.cos(t); Q=np.stack([x,np.abs(q[...,1]),z],-1)/s; e=d/s
    if button: e=smin(e,ellipsoid(Q,(0,0,0),(.0098*button,.0128*button,.0098*button)),.004); e=smin(e,ellipsoid(Q,(-.001,.0088*sep,-.003),(.0075,.0062,.0075)),.003)
    n=capsule(Q,(.012,.0056*sep,-.0003),(.0005,.0064*sep,0),.0023,.0016); n=np.minimum(n,polyline(Q,[(.0075,.0064*sep,-.0027),(.0060,.0108*sep,-.0043),(.0015,.0143*sep,-.0030)],[.0011*slit,.0010*slit,.0007]))
    g=capsule(Q,(.0105,0,-.0035),(-.0055,0,-.0265),.0007,.0006); return smax(smax(e,-n,.0016),-g,.0016)*s
def seg_marks(L,a,b,A,B,r,s,n=3):
    """rings of landmarks round a limb segment a-b -> A-B; r radius, s thickness scale"""
    a,b,A,B=map(lambda q:np.array(q,float),(a,b,A,B)); fa,fb=frame(b-a,(1,0,0)),frame(B-A,(1,0,0))
    for t in np.linspace(0,1,n):
        for k in range(4): u=np.array([0,np.cos(k*np.pi/2),np.sin(k*np.pi/2)])*r; L(tuple(a+(b-a)*t+fa@u),tuple(A+(B-A)*t+fb@(u*s)))
def noise3(P,scale,seed=0,oct=2):
    """smooth value noise on a grid of points, -1..1"""
    out=0; amp=1; tot=0
    for o in range(oct):
        q=P/scale*2**o+13.1*seed+5.7*o; i=np.floor(q).astype('i8'); f=(q-i).astype('f4'); f=f*f*(3-2*f); acc=0
        for dx in (0,1):
            for dy in (0,1):
                for dz in (0,1):
                    h=((i[...,0]+dx)*73856093^(i[...,1]+dy)*19349663^(i[...,2]+dz)*83492791^(seed*2654435761))&0xffffffff; h=((h^(h>>13))*1274126177)&0xffffffff; acc=acc+(((h^(h>>16))&0xffff)/32767.5-1).astype('f4')*(f[...,0] if dx else 1-f[...,0])*(f[...,1] if dy else 1-f[...,1])*(f[...,2] if dz else 1-f[...,2])
        out=out+amp*acc; tot+=amp; amp*=.5
    return out/tot*1.5

"""Small shared parts: eyeballs, teeth, whiskers, claws as (v,n,f,uv) arrays. UVs point into the solid patches of the texture's top strip."""
import numpy as np
from fur import nrm,vertex_normals
PATCH=dict(eye=(.029,.9705,.0265),tooth=(.085,.97),tongue=(.135,.97),gum=(.185,.97),horn=(.235,.97),black=(.285,.97))     # centre u,v[,radius]; solid patches are .04 wide
def eyeball(c,ax,up,R,uvc,segs=26,rings=9,bulge=.07,maxang=82,iris=.60):
    ax=nrm(np.asarray(ax,float)); r=nrm(np.cross(up,ax)); u=np.cross(ax,r); th=np.radians(np.linspace(0,maxang,rings+1)[1:]); v=[np.array(c)+ax*R*(1+bulge)]; uv=[(uvc[0],uvc[1])]
    for t in th:
        s=np.sin(t); k=R*(1+bulge*max(0,1-(s/iris)**2)**1.0)
        for a in np.arange(segs)/segs*2*np.pi: v.append(np.array(c)+(ax*np.cos(t)+(r*np.cos(a)+u*np.sin(a))*s)*k); uv.append((uvc[0]+uvc[2]*s*np.cos(a),uvc[1]+uvc[2]*s*np.sin(a)))
    f=[(0,1+i,1+(i+1)%segs) for i in range(segs)]
    for j in range(rings-1):
        for i in range(segs): a,b=1+j*segs+i,1+j*segs+(i+1)%segs; f+=[(a,a+segs,b+segs),(a,b+segs,b)]
    v=np.array(v); f=np.array(f); n=vertex_normals(v,f); s=np.sign((n*(v-np.array(c))).sum(1).mean()); 
    if s<0: f=f[:,::-1]; n=-n
    return v,n,f,np.array(uv)
def tube(pts,rad,uvp,segs=6,cap=True,squash=1.0,jitter=.012):
    """a tapering tube through pts; uv inside a solid patch"""
    p=np.asarray(pts,float); t=nrm(np.gradient(p,axis=0)); ref=np.array([0,0,1.]) if abs(t[0,2])<.8 else np.array([1.,0,0]); a=nrm(np.cross(t,ref)); b=np.cross(t,a); V=[];U=[]
    for i in range(len(p)):
        for k in range(segs): q=2*np.pi*k/segs; V.append(p[i]+(a[i]*np.cos(q)+b[i]*np.sin(q)*squash)*rad[i]); U.append((uvp[0]+jitter*np.cos(q),uvp[1]+(i/(len(p)-1)-.5)*jitter*2))
    f=[]
    for i in range(len(p)-1):
        for k in range(segs): x,y=i*segs+k,i*segs+(k+1)%segs; f+=[(x,y,y+segs),(x,y+segs,x+segs)]
    if cap: e=(len(p)-1)*segs; f+=[(e,e+k,e+k+1) for k in range(1,segs-1)]
    V=np.array(V); f=np.array(f); n=vertex_normals(V,f); c=np.repeat(p,segs,0)
    if ((V-c)*n).sum()<0: f=f[:,::-1]; n=-n
    return V,n,f,np.array(U)
def whisker(p,d,L,w,uvp,droop=.35,segs=3,view=None):
    """a flat, tapering hair of a few triangles"""
    d=nrm(np.asarray(d,float)); s=np.linspace(0,1,segs+1); P=np.array(p)+np.outer(s*L,d)+np.outer(-s**2*L*droop*.5,[0,0,1]); side=nrm(np.cross(d,[0,0,1] if view is None else view)); W=w*(1-s)**.7; V=[];
    for i in range(segs): V+=[P[i]-side*W[i]/2,P[i]+side*W[i]/2]
    V.append(P[-1]); f=[]
    for i in range(segs-1): f+=[(2*i,2*i+1,2*i+3),(2*i,2*i+3,2*i+2)]
    f.append((2*segs-2,2*segs-1,2*segs)); V=np.array(V); n=np.repeat(nrm(np.cross(side,d))[None],len(V),0); return V,n,np.array(f),np.tile(np.array(uvp)[None],(len(V),1))
def merge(L):
    V=[];N=[];F=[];U=[];k=0
    for v,n,f,u in L: V.append(v);N.append(n);F.append(np.asarray(f)+k);U.append(u);k+=len(v)
    return np.concatenate(V),np.concatenate(N),np.concatenate(F),np.concatenate(U)
def paint_strip(col,rough,eye_rgb,size,horn=(.05,.043,.038),black=(.012,.011,.010),tooth=(.62,.56,.43),tongue=(.42,.13,.12),gum=(.10,.035,.035)):
    """fill the patches in the texture's top strip (row 0 = v 0)"""
    n=eye_rgb.shape[0]; cu,cv,r=PATCH['eye']; k=int(2*r*size); ii=np.clip((np.arange(k)/k*n).astype(int),0,n-1); y0,x0=int((cv-r)*size),int((cu-r)*size); col[y0:y0+k,x0:x0+k]=eye_rgb[np.ix_(ii,ii)]; m=int(.036*size); rough[y0-4:y0+k+4,max(0,x0-4):x0+k+4]=.035
    for name,c,g in (('tooth',tooth,.22),('tongue',tongue,.30),('gum',gum,.3),('horn',horn,.42),('black',black,.45)): u,v=PATCH[name]; s=(slice(int((v-.022)*size),int((v+.022)*size)),slice(int((u-.022)*size),int((u+.022)*size))); col[s]=c; rough[s]=g

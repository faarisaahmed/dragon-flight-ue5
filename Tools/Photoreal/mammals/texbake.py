"""UV-space painting in numpy (system Python): rasterise a mesh's attributes into its UV square, and draw hair along a direction field (line-integral convolution)."""
import numpy as np
from PIL import Image
def raster(uv,attr,size,pad=2):
    """uv (T,3,2) 0..1, attr (T,3,K) -> image (size,size,K), triangle id (-1 empty); row 0 = v 0"""
    K=attr.shape[2]; img=np.zeros((size,size,K),'f4'); tid=np.full((size,size),-1,'i4'); p=uv*size-.5
    for t in range(len(uv)):
        a,b,c=p[t]; x0,y0=np.floor(p[t].min(0)-pad*.0).astype(int); x1,y1=np.ceil(p[t].max(0)).astype(int); x0,y0=max(x0,0),max(y0,0); x1,y1=min(x1,size-1),min(y1,size-1)
        if x1<x0 or y1<y0: continue
        X,Y=np.meshgrid(np.arange(x0,x1+1),np.arange(y0,y1+1)); d=(b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
        if abs(d)<1e-9: continue
        w1=((X-a[0])*(c[1]-a[1])-(c[0]-a[0])*(Y-a[1]))/d; w2=((b[0]-a[0])*(Y-a[1])-(X-a[0])*(b[1]-a[1]))/d; w0=1-w1-w2; e=.7/max(1.,np.sqrt(abs(d))); m=(w0>-e)&(w1>-e)&(w2>-e)
        if m.any(): W=np.stack([w0[m],w1[m],w2[m]],1); img[Y[m],X[m]]=W@attr[t]; tid[Y[m],X[m]]=t
    return img,tid
def jac(uv,v,f):
    """per triangle 2x3: 3-D direction -> uv direction (uv units per metre)"""
    e1=v[f[:,1]]-v[f[:,0]]; e2=v[f[:,2]]-v[f[:,0]]; E=np.stack([e1,e2],1).astype('f8'); U=np.stack([uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]],2).astype('f8'); G=E@E.transpose(0,2,1); G+=np.eye(2)*1e-14; return (U@np.linalg.inv(G)@E).astype('f4')
def lic(tid,J,D,length,rng,steps=18,cell=1):
    """streaks along D (size,size,3): each texel averages white noise over `length` metres (image or scalar). returns 0..1, contrast stretched"""
    n=tid.shape[0]; ok=tid>=0; I=np.nonzero(ok); tt=tid[I]; nz=rng.random((n,n),dtype='f4'); 
    if cell>1: nz=np.kron(rng.random((n//cell,n//cell),dtype='f4'),np.ones((cell,cell),'f4'))
    d=np.einsum('nij,nj->ni',J[tt],D[I])*n; L=length if np.isscalar(length) else length[I]; fld=np.zeros((n,n,2),'f4'); fld[I]=d*np.asarray(L)[...,None]/steps/2 if not np.isscalar(L) else d*L/steps/2
    import torch
    dev='mps' if torch.backends.mps.is_available() else 'cpu'; T=lambda a:torch.from_numpy(a).to(dev); N_,F_=T(nz.ravel()),T(fld.reshape(-1,2)); acc=T(nz[I].copy())
    for sg in (1,-1):
        x=T(I[1].astype('f4')); y=T(I[0].astype('f4'))
        for s in range(steps):
            q=(y.round().clamp(0,n-1)*n+x.round().clamp(0,n-1)).long() if n<=2048 else y.round().clamp(0,n-1).long()*n+x.round().clamp(0,n-1).long(); g=F_[q]; x=x+sg*g[:,0]; y=y+sg*g[:,1]; q=y.round().clamp(0,n-1).long()*n+x.round().clamp(0,n-1).long(); acc=acc+N_[q]
    acc=acc.cpu().numpy(); acc/=2*steps+1; m,s=acc.mean(),acc.std(); o=np.full((n,n),.5,'f4'); o[I]=np.clip(.5+(acc-m)/(4.2*s),0,1); return o
def pad(img,ok,it=16):
    """grow painted texels outwards"""
    cur=img.copy(); m=ok.copy()
    for _ in range(it):
        s=np.zeros_like(cur); n=np.zeros(m.shape,'f4')
        for ax,d in ((0,1),(0,-1),(1,1),(1,-1)): r=np.roll(m,d,ax); s+=np.roll(cur,d,ax)*(r[...,None] if cur.ndim==3 else r); n+=r
        f=(~m)&(n>0); cur[f]=s[f]/(n[f][:,None] if cur.ndim==3 else n[f]); m|=f
    return cur
lin2s=lambda x:np.where(x<=.0031308,12.92*x,1.055*np.clip(x,0,None)**(1/2.4)-.055)
def save(path,a,srgb=False,q=94):
    a=np.clip(lin2s(a) if srgb else a,0,1)[::-1]; im=Image.fromarray((a*255+.5).astype('u1')); im.save(path,**(dict(quality=q,subsampling=0) if path.endswith('jpg') else {}))
def load(path): return np.asarray(Image.open(path).convert('RGB'),'f4')[::-1]/255
def detail_normal(h,strength):
    """height (texels) -> xy slopes"""
    gx=(np.roll(h,-1,1)-np.roll(h,1,1))*strength; gy=(np.roll(h,-1,0)-np.roll(h,1,0))*strength; return -gx,-gy
def eye_disc(n,iris,pupil=.30,limbus=.62,slit=False,rng=None,sclera=(.30,.24,.20)):
    """painted eyeball seen along its axis; radius 1 = the ball's equator. returns rgb (linear), rough"""
    y,x=np.mgrid[0:n,0:n]/(n-1)*2-1; r=np.hypot(x,y); a=np.arctan2(y,x); fib=np.zeros((n,n))
    for k,s in ((23,.35),(57,.35),(131,.3)): fib+=s*np.sin(a*k+rng.uniform(0,6)+3*np.sin(r*9+k)+2*np.sin(a*3))
    ir=np.array(iris)*(1+.30*fib[...,None])*(1-.55*np.clip((r-limbus*.72)/(limbus*.28),0,1))[...,None]*(1+.35*np.clip(1-abs(r/limbus-.55)/.25,0,1))[...,None]
    pr=np.hypot(x/2.2,y*1.25) if slit else r; p=np.clip((pr-pupil)/.03,0,1)[...,None]; ir=ir*p+.004*(1-p); l=np.clip((r-limbus)/.06,0,1)[...,None]; c=ir*(1-l)+np.array(sclera)*(1-.5*np.clip((1-r)/.3,0,1)[...,None])*l; ring=np.exp(-((r-limbus)/.045)**2)[...,None]; return np.clip(c*(1-.75*ring),.002,1)

"""Paints fur-card atlases strand by strand (numpy): colour+alpha, tangent normal (OpenGL), ORM. System Python.
A cell is one lock of coat, root at the bottom. Strand kinds: guard hairs (long, tapered, banded) over undercoat (finer, shorter, crimped).
  atlas(classes, cols, rows, cell_w, cell_h, out_prefix)   classes: list of dicts, one per cell (left to right, bottom row first)"""
import numpy as np
from PIL import Image
lin2s=lambda x:np.where(x<=.0031308,12.92*x,1.055*np.clip(x,0,None)**(1/2.4)-.055)

def cell(rng,W,H,c,ss=2):
    """c: guard=[(t,rgb)...], under=[(t,rgb)...] colour stops root->tip (linear); n_guard,n_under; w (guard width px at 1x), wu; clumps; clump (0..1 how much locks pinch);
    wave (px), waves (count), lmin,lmax; tint (per-strand brightness spread); under_len; spread (width share the roots cover)"""
    w,h=W*ss,H*ss; key=np.full(w*h,-1,'i8'); buf=np.zeros((w*h,6),'f4')
    nG,nU=c['n_guard'],c['n_under']; N=nG+nU; K=c.get('clumps',4); cx=(np.arange(K)+.5+rng.uniform(-.3,.3,K))/K; cl=rng.uniform(.72,1,K); ctip=cx+rng.uniform(-.06,.06,K); lean=c.get('lean',.05)
    M=int(h*1.15); t=np.linspace(0,1,M,dtype='f4'); order=0; allp=[]
    for i in range(N):
        g=i>=nU; x0=.5+(rng.uniform(0,1)-.5)*c.get('spread',.92); k=int(np.argmin(abs(cx-x0)+rng.uniform(0,.12,K)))
        L=(rng.uniform(c.get('lmin',.6),c.get('lmax',.98)) if g else rng.uniform(.35,1)*c.get('under_len',.62))*cl[k]
        if g and rng.random()<c.get('stray',.08): L=min(.985,L*1.12); pin=0.; 
        else: pin=c.get('clump',.55)*rng.uniform(.6,1.0)
        s=t; xt=x0+(ctip[k]-x0)*pin; b=rng.normal(0,lean); x=x0+(xt-x0)*s**1.5+b*s*s
        ch=c.get('coh',0.); cr=np.random.default_rng(991+k*17+int(c['w']*10)+int(cx[k]*1e6)%997); p0,f0=cr.uniform(0,6.28),cr.uniform(.82,1.18); ph=p0+rng.normal(0,.45) if ch and rng.random()<ch else rng.uniform(0,6.28); fq=f0*rng.normal(1,.03) if ch else rng.uniform(.8,1.2); wv=(c.get('wave',2.)/W)*rng.uniform(.4,1.2)*(1 if g else c.get('uwave',2.0)); x=x+wv*np.sin(s*L*6.28*c.get('waves',2.)*fq*(1 if (g or ch) else c.get('uwaves',2.))+ph)*np.minimum(1,s*4)
        y=s*L; wd=(c['w'] if g else c.get('wu',c['w']*.65))*ss*rng.uniform(.7,1.25); prof=wd*np.minimum(1,.55+s*2.)*np.clip((1-s)/.45,0,1)**.7+.35*ss*(s<.99)
        st=c['guard'] if g else c['under']; T=[q[0] for q in st]; jit=rng.normal(0,c.get('band_jit',.06)); br=np.exp(rng.normal(0,c.get('tint',.16))); hue=rng.normal(0,.03,3)
        col=np.stack([np.interp(np.clip(s+jit,0,1),T,[q[1][m] for q in st]) for m in range(3)],1)*br*(1+hue)
        depth=rng.random(); occ=(c.get('deep',.66)+(1-c.get('deep',.66))*depth)*(c.get('occ0',.58)+(1-c.get('occ0',.58))*np.minimum(1,(y/c.get('root_occ',.45)))**.8) # strands deep in the lock and near the roots are darker
        half=int(np.ceil(prof.max()/2))+1; off=np.arange(-half,half+1); px=x*w; iy=np.minimum((y*h).astype(int),h-1); o=(off[None]+np.floor(px)[:,None]+.5)-px[:,None]; ok=np.abs(o)<=prof[:,None]/2; ix=np.floor(px)[:,None].astype(int)+off[None]; ok&=(ix>=0)&(ix<w)
        r,cc=np.nonzero(ok); idx=iy[r]*w+ix[r,cc]; nx=np.clip(o[r,cc]/(prof[r]/2+1e-6),-1,1); dx=np.gradient(px)[r]/max(1e-6,h*L/M)*1.0
        kk=int(depth*1e6)*1000+(500 if g else 0)
        new=kk>key[idx]; ii=idx[new]; key[ii]=kk; buf[ii,0:3]=col[r][new]; buf[ii,3]=nx[new]; buf[ii,4]=(occ[r])[new]; buf[ii,5]=y[r][new]
    a=(key>=0).reshape(h,w); B=buf.reshape(h,w,6); yy=(np.arange(h)[:,None]/h)
    # downsample
    f=lambda q:q.reshape(H,ss,W,ss,-1).mean((1,3)); A=f(a.astype('f4'))[...,0]; P=f(B*a[...,None])/np.maximum(A,1e-6)[...,None]; return A,P
def bleed(img,a,it=48):
    """push colours outward into the empty texels, so mips and edges stay clean"""
    im=img*a[...,None]; w=a.copy(); 
    out=img.copy(); m=a>.02; cur=np.where(m[...,None],img,0); cw=m.astype('f4')
    for _ in range(it):
        s=cur*cw[...,None]; n=cw.copy()
        for ax,d in ((0,1),(0,-1),(1,1),(1,-1)): s=s+np.roll(cur*cw[...,None],d,ax); n=n+np.roll(cw,d,ax)
        f=(cw==0)&(n>0); cur[f]=(s/np.maximum(n,1e-6)[...,None])[f]; cw[f]=1
        if f.sum()==0: break
    mean=(img*a[...,None]).sum((0,1))/a.sum(); cur[cw==0]=mean; return cur
def atlas(classes,cols,rows,cw,ch,out,seed=1,rough=.62,nstrength=.75,fmt='png',amul=1.15):
    W,H=cols*cw,rows*ch; RGB=np.zeros((H,W,3),'f4'); AL=np.zeros((H,W),'f4'); NX=np.zeros((H,W),'f4'); OC=np.ones((H,W),'f4'); rng=np.random.default_rng(seed)
    for i,c in enumerate(classes):
        r,q=divmod(i,cols); A,P=cell(np.random.default_rng(seed*1000+i),cw,ch,c); mg=2; A[:, :mg]=0; A[:,-mg:]=0; A[:1]=A[1:2]; sl=(slice(r*ch,(r+1)*ch),slice(q*cw,(q+1)*cw))
        RGB[sl]=bleed(P[...,:3]*P[...,4:5],A); AL[sl]=A; NX[sl]=bleed(P[...,3:4],A,4)[...,0]*(A>.02); OC[sl]=bleed(P[...,4:5],A,8)[...,0]
    N=np.zeros((H,W,3),'f4'); N[...,0]=NX*nstrength; N[...,2]=np.sqrt(np.clip(1-N[...,0]**2,.05,1)); N/=np.linalg.norm(N,axis=2,keepdims=True)
    flip=lambda q:q[::-1]      # row 0 of the image is the top
    al=np.clip(AL*amul,0,1); rgba=np.concatenate([np.clip(lin2s(RGB),0,1),al[...,None]],2)
    Image.fromarray((flip(rgba)*255+.5).astype('u1'),'RGBA').save(out+'_BaseColor.png',compress_level=6)
    Image.fromarray((flip(N*.5+.5)*255+.5).astype('u1')).save(out+'_Normal.png')
    orm=np.stack([.35+.65*OC,np.full_like(OC,rough),np.zeros_like(OC)],2); Image.fromarray((flip(np.clip(orm,0,1))*255+.5).astype('u1')).save(out+'_ORM.png')
    return AL

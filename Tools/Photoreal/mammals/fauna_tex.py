"""Paints an animal's body maps and its fur-card atlas from its coat module (system Python): fauna_tex.py <module> [size] [--atlas|--body]
A coat module gives: NAME, fields(P,N)->dir,len,lift ; classes(P,N)->weights ; SKIN ; bare(P,N) ; streak (m) ; paint(ctx) ; eye (iris,pupil,iris_r,sclera) ; ATLAS dict"""
import os,sys,time,importlib,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); from fur import *; import texbake as X, parts as PT, strands
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C=os.path.join(ROOT,'Data/Photoreal/_cache/mammals')
def imload(p,n): a=X.Image.open(p).convert('RGB'); a=a if a.size[0]==n else a.resize((n,n),X.Image.BILINEAR); return np.asarray(a,'f4')[::-1]/255
def body(M,n):
    t0=time.time(); z=np.load(os.path.join(C,M.LOW+'_low.npz')); V,F,uv=z['v'].astype('f8'),z['f'],z['uv']; VN=vertex_normals(V,F); D,L,lift=M.fields(V,VN); D=tangent(D,VN); A=np.concatenate([V,VN,D,L[:,None]],1)[F]; img,tid=X.raster(uv,A,n); ok=tid>=0; J=X.jac(uv,V,F); rng=np.random.default_rng(5); sl=getattr(M,'STREAK',(.03,.012))
    st=.55*X.lic(tid,J,img[...,6:9],sl[0],rng,20,2)+.45*X.lic(tid,J,img[...,6:9],sl[1],rng,14,1); K=len(M.SKIN); h=n//2; P=img[...,:3][::2,::2].reshape(-1,3).astype('f8'); N=nrm(img[...,3:6][::2,::2].reshape(-1,3).astype('f8')); idx=np.nonzero(ok[::2,::2].ravel())[0]; col=np.zeros((len(P),3),'f4'); B=np.zeros(len(P),'f4')
    for i in range(0,len(idx),300000): j=idx[i:i+300000]; col[j]=M.classes(P[j],N[j])@M.SKIN; B[j]=M.bare(P[j],N[j])
    up=lambda a:np.repeat(np.repeat(a.reshape(h,h,-1),2,0),2,1); col=up(col).astype('f4'); B=up(B)[...,0]; sa=getattr(M,'STREAK_AMP',.7); col*=((1-sa/2)+sa*st)[...,None]; rough=np.full((n,n),getattr(M,'ROUGH',.75),'f4'); hgt=st*(1-B)*getattr(M,'STREAK_H',1.)
    c=dict(img=img,ok=ok,st=st,col=col,rough=rough,hgt=hgt,B=B,n=n,P=img[...,:3],N=img[...,3:6]); M.paint(c); col,rough,hgt=c['col'],c['rough'],c['hgt']; ao=imload(os.path.join(C,M.LOW+'_AO.png'),n)[...,0]; nb=imload(os.path.join(C,M.LOW+'_N.png'),n)*2-1; gx,gy=X.detail_normal(hgt,1.5); nb[...,0]+=gx*ok; nb[...,1]+=gy*ok; nb/=np.maximum(np.linalg.norm(nb,axis=2,keepdims=True),1e-6); nb[~ok]=(0,0,1)
    col=X.pad(np.clip(col,.004,.85),ok&np.repeat(np.repeat(ok[::2,::2],2,0),2,1),16); rough=X.pad(rough,ok,14); ORM=np.stack([.35+.65*np.where(ok,ao,1),rough,np.zeros_like(rough)],2); E=M.EYE_TEX; eye=X.eye_disc(256,E[0],E[1],E[2],rng=np.random.default_rng(4),sclera=E[3]); eye=M.eye_fix(eye) if hasattr(M,'eye_fix') else eye; PT.paint_strip(col,rough,eye,n,**getattr(M,'PATCHES',{})); ORM[...,1]=rough; e=int(.942*n); nb[e:]=(0,0,1); ORM[e:,:,0]=1
    out=os.path.join(C,M.LOW); s=lambda a:np.where(a<=.0031308,12.92*a,1.055*np.clip(a,0,None)**(1/2.4)-.055)
    X.Image.fromarray((np.clip(s(col),0,1)[::-1]*255+.5).astype('u1')).save(out+'_BC.jpg',quality=93,subsampling=0); X.Image.fromarray((np.clip(nb*.5+.5,0,1)[::-1]*255+.5).astype('u1')).save(out+'_NRM.png'); X.Image.fromarray((np.clip(ORM,0,1)[::-1]*255+.5).astype('u1')).resize((n//2,n//2)).save(out+'_ORM.jpg',quality=92); print('TEX body',M.LOW,n,'%.0fs'%(time.time()-t0),flush=True)
def pow2(p):
    """card atlases with 5 or 6 rows are brought to a power-of-two height"""
    for k in ('BaseColor','Normal','ORM'):
        f=p+'_'+k+'.png'; a=X.Image.open(f); a.load(); h=2048 if a.size[1]<3000 else 4096
        if a.size[1] not in (2048,4096): a.resize((2048,h),X.Image.LANCZOS).save(f)
def atlas(M):
    t0=time.time(); A=M.ATLAS; cl=[]
    for r,c0 in enumerate(A['rows']):
        for q in range(8):
            c=dict(A['base'],**c0)
            if q>=6: c.update(n_guard=max(5,int(c['n_guard']*.35)),n_under=int(c['n_under']*.10),clumps=3,lmin=.7,clump=.35,stray=.35)
            cl.append(c)
    p=os.path.join(C,A['name']); strands.atlas(cl,8,len(A['rows']),A.get('cw',256),A.get('ch',512),p,seed=A.get('seed',7),rough=A.get('rough',.6),nstrength=A.get('nstr',.75)); pow2(p); print('TEX atlas',A['name'],'%.0fs'%(time.time()-t0),flush=True)
if __name__=='__main__':
    q=sys.argv[1].split(':'); M=importlib.import_module(q[0]); M=M.make(q[1]) if len(q)>1 else M; n=int(sys.argv[2]) if len(sys.argv)>2 and sys.argv[2].isdigit() else 4096
    if '--body' not in sys.argv: atlas(M)
    if '--atlas' not in sys.argv: body(M,n)

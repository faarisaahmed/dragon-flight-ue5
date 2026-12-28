"""Paints the elkhound's body maps: painted short hair under the cards, nose leather, lids, mouth, eye. System Python. -> T_Elkhound_{BaseColor,Normal,ORM}.png"""
import os,sys,json,time,numpy as np
t0=time.time(); tick=lambda m:print('t %.0f'%(time.time()-t0),m,flush=True)
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); from fur import *; import hound_coat as H, texbake as X, parts as PT
C=os.path.join(H.ROOT,'Data/Photoreal/_cache/mammals'); OUT=os.path.join(H.ROOT,'Data/Photoreal/Animals'); n=int(sys.argv[1]) if len(sys.argv)>1 else 4096
z=np.load(os.path.join(C,'hound_low.npz')); V,F,uv=z['v'].astype('f8'),z['f'],z['uv']; VN=vertex_normals(V,F); D,L,lift=H.fields(V,VN); D=tangent(D,VN); LM=json.load(open(os.path.join(C,'hound_lm.json')))
A=np.concatenate([V,VN,D,L[:,None]],1)[F]; img,tid=X.raster(uv,A,n); ok=tid>=0; J=X.jac(uv,V,F); rng=np.random.default_rng(5)
tick('raster'); s1=X.lic(tid,J,img[...,6:9],.016,rng,20,2); s2=X.lic(tid,J,img[...,6:9],.007,rng,14,1); st=.55*s1+.45*s2
tick('lic'); P=img[...,:3][::2,::2].reshape(-1,3); N=nrm(img[...,3:6][::2,::2].reshape(-1,3)); o2=ok[::2,::2].ravel(); W=np.zeros((len(P),8),'f4'); B=np.zeros(len(P),'f4'); idx=np.nonzero(o2)[0]
for i in range(0,len(idx),400000): j=idx[i:i+400000]; W[j]=H.classes(P[j],N[j]); B[j]=H.bare(P[j])
tick('classes'); up=lambda a:np.repeat(np.repeat(a.reshape(n//2,n//2,-1),2,0),2,1)[:n,:n]
# harden the class mix along the hairs: each streak belongs mostly to one class
cw=np.cumsum(W,1); col=W@H.SKIN; col=up(col).astype('f4'); B=up(B)[...,0]
col*=(.55+.90*st)[...,None]; col*=(1+.10*(X.pad(st,ok,0)-.5))[...,None]
mk=up(W[:,6:7]*1.)[...,0]; gz=np.clip((st-.58)/.30,0,1)*mk*(1-B); col=col*(1-.75*gz[...,None])+np.array([.175,.148,.120])*(.75*gz)[...,None]; x,y,zz=img[...,0],np.abs(img[...,1]),img[...,2]; rough=np.full((n,n),.78,'f4')
# bare skin: black leather, cobbled; lids; lips
rngp=np.random.default_rng(2); cob=vnoise((img[...,:3][ok]).astype('f8'),.0011,9,2); cb=np.zeros((n,n),'f4'); cb[ok]=cob
lip=(np.abs(zz-np.interp(x,[p[0] for p in LM['mouth']],[p[1] for p in LM['mouth']]))<.0022)&(x>.440); B=np.maximum(B,np.where(lip,.9,0)); bl=np.array([.016,.0145,.014]); col=col*(1-B[...,None])+bl*(1+.35*cb[...,None])*B[...,None]; rough=rough*(1-B)+.40*B
hw=np.interp(x,[.437,.45,.47,.50,.515,.530,.536],[.0190,.0175,.0155,.0130,.0105,.0070,.001]); zc=np.interp(x,[p[0] for p in LM['mouth']],[p[1] for p in LM['mouth']])+.0032*np.clip(1-(y/(hw+.004))**2,0,1); ins=np.clip(1-((y/hw)**2+((zz-zc)/.0072)**2),0,1)*(x>.440)*(x<.531); ins=np.clip(ins*4,0,1)[...,None]; col=col*(1-ins)+np.array([.13,.035,.032])*(.7+.6*cb[...,None]*.5)*(1-.85*S(.495,.510,x))[...,None]*ins; rough=np.where(ins[...,0]>.3,.32,rough)
tick('paint'); AO=X.load(os.path.join(C,'hound_AO.png')); ao=np.asarray(X.Image.fromarray((AO[...,0]*255).astype('u1')).resize((n,n)),'f4')/255; NB=X.load(os.path.join(C,'hound_N.png')); NB=NB if NB.shape[0]==n else np.asarray(X.Image.fromarray((NB*255).astype('u1')).resize((n,n)),'f4')/255
nb=NB*2-1; h=st*(1-B)*(1+.8*mk)+cb*.35*B; gx,gy=X.detail_normal(h,1.5); nb[...,0]+=gx*ok; nb[...,1]+=gy*ok; nb/=np.maximum(np.linalg.norm(nb,axis=2,keepdims=True),1e-6); nb[~ok]=(0,0,1)
col=X.pad(col,ok,14); rough=X.pad(rough,ok,14); ORM=np.stack([.35+.65*np.where(ok,ao,1),rough,np.zeros_like(rough)],2)
tick('normals'); eye=X.eye_disc(256,(.036,.0155,.0065),.34,.70,rng=np.random.default_rng(4),sclera=(.16,.12,.10)); PT.paint_strip(col,rough,eye,n); ORM[...,1]=rough; e=int(.942*n); nb[e:]=(0,0,1); ORM[e:,:,0]=1
X.save(os.path.join(OUT,'T_Elkhound_BaseColor.png'),col,True); X.save(os.path.join(OUT,'T_Elkhound_Normal.png'),nb*.5+.5); X.save(os.path.join(OUT,'T_Elkhound_ORM.png'),ORM); print('TEX ok',n)

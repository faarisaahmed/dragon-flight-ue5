"""Closed, symmetric sheep's head from the mouflon scan by Marek Simonik (CC-BY 4.0): the scan is hollow behind and carries big horns, so its face is read as a
radius map around a centre inside the skull; horns, ears, neck and holes are masked and filled smoothly. System Python. -> cache/shead.npz (head frame: nose +X, metres at scan scale)"""
import os,sys,numpy as np
from scipy import ndimage as ND
HERE=os.path.dirname(os.path.abspath(__file__)); C=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))),'Data/Photoreal/_cache/mammals')
z=np.load(os.path.join(C,'mouf0.npz')); V=z['v'].astype('f8'); V[:,1]-=float(sys.argv[1]) if len(sys.argv)>1 else .050; C0=np.array([-.052,0,.428]); q=V-C0
# rotate so the axis runs down the face
a=np.radians(26); X=q[:,0]*np.cos(a)-q[:,2]*np.sin(a); Z=q[:,0]*np.sin(a)+q[:,2]*np.cos(a); Y=q[:,1]
nT,nP=1536,1536; r=np.sqrt(X*X+Y*Y+Z*Z); th=np.arccos(np.clip(X/np.maximum(r,1e-9),-1,1)); ph=np.arctan2(Z,Y)          # th: 0 at the nose, ph around
ok=(r<.175)&(V[:,2]>.325)&(V[:,0]>-.13)
# throw out horns and ears: above the horn line, or far from the skull at the back
horn=(V[:,2]>.482+.55*(V[:,0]+.045))&(V[:,0]<-.025); ear=(np.abs(V[:,1])>.066)&(V[:,0]<-.085); ok&=~horn&~ear&(np.abs(Y)<.070)&(X>-.038)&~((V[:,2]<.352)&(V[:,0]<-.05))
i=(th/np.pi*nT).astype(int).clip(0,nT-1); j=((ph+np.pi)/(2*np.pi)*nP).astype(int)%nP
def bins(sel):
    m=np.full((nT,nP),-1.); np.maximum.at(m,(i[sel],j[sel]),r[sel]); return m
half=(sys.argv[2] if len(sys.argv)>2 else 'R'); sd=(Y<=.002) if half=='R' else (Y>=-.002); M=bins(ok&sd)
# mirror: ph -> pi-ph  (y -> -y)
jj=np.arange(nP); mj=((np.pi-((jj+.5)/nP*2*np.pi-np.pi)+np.pi)/(2*np.pi)*nP).astype(int)%nP; M=np.maximum(M,M[:,mj]); known=M>0; print('known',known.mean())
# fill: start from nearest, then relax
idx=ND.distance_transform_edt(~np.concatenate([known]*3,1),return_distances=False,return_indices=True); W=np.concatenate([M]*3,1)[tuple(idx)][:,nP:2*nP]
T=(np.arange(nT)+.5)/nT*np.pi; back=.082+0*T; far=ND.distance_transform_edt(~np.concatenate([known]*3,1))[:,nP:2*nP]; w=np.clip(far/150,0,1); w=w*w*(3-2*w); W=W*(1-w)+w*.082
R=W.copy()
for s in (60,30,14,7,3,1.5):
    for _ in range(12):
        G=ND.gaussian_filter(np.concatenate([R]*3,1),(s,s),mode='nearest')[:,nP:2*nP]; R=np.where(known,W,G)
R=np.where(known,ND.median_filter(R,3),R)
# mesh of the star surface at half resolution, poles closed
S=2; t=T[::S]; p=((np.arange(0,nP,S)+.5)/nP*2*np.pi-np.pi); Rr=R[::S,::S]; tt,pp=np.meshgrid(t,p,indexing='ij'); xx=Rr*np.cos(tt); yy=Rr*np.sin(tt)*np.cos(pp); zz=Rr*np.sin(tt)*np.sin(pp); Vv=np.stack([xx,yy,zz],-1).reshape(-1,3); n1,n2=Rr.shape; f=[]
a0=np.arange(n1-1)[:,None]*n2; b0=np.arange(n2); b1=(b0+1)%n2; A,B,C1,D=a0+b0,a0+b1,a0+n2+b0,a0+n2+b1; F=np.concatenate([np.stack([A,C1,D],-1).reshape(-1,3),np.stack([A,D,B],-1).reshape(-1,3)]); k=len(Vv); Vv=np.vstack([Vv,[Rr[0].mean(),0,0],[-Rr[-1].mean(),0,0]]); F=np.concatenate([F,np.stack([np.full(n2,k),b0,b1],1),np.stack([np.full(n2,k+1),(n1-1)*n2+b1,(n1-1)*n2+b0],1)])
vol=(np.einsum('ij,ij->i',Vv[F[:,0]],np.cross(Vv[F[:,1]],Vv[F[:,2]]))).sum()/6; F=F if vol>0 else F[:,::-1]
np.savez(os.path.join(C,'shead.npz'),v=Vv.astype('f4'),f=F.astype('i4')); print('head',Vv.min(0).round(3),Vv.max(0).round(3),'vol',vol)

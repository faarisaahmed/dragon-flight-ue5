"""Grooming in numpy: guides -> direction/length fields -> fur cards that lie on the skin. Pure numpy except cards(), which needs mathutils' BVH."""
import numpy as np
def S(a,b,x): t=np.clip((x-a)/(b-a),0,1); return t*t*(3-2*t)
def nrm(v): return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-9)
def vnoise(P,scale,seed=0,octaves=3):
    """cheap 3-D value noise, -1..1"""
    out=np.zeros(len(P),'f4'); amp=1.; tot=0
    for o in range(octaves):
        q=P/scale*2**o+17.3*o+seed*7.1; i=np.floor(q).astype('i8'); f=(q-i).astype('f4'); f=f*f*(3-2*f); acc=0
        for dx in (0,1):
            for dy in (0,1):
                for dz in (0,1):
                    h=((i[:,0]+dx)*73856093^(i[:,1]+dy)*19349663^(i[:,2]+dz)*83492791^(seed*2654435761))&0xffffffff; h=((h^(h>>13))*1274126177)&0xffffffff; r=((h^(h>>16))&0xffff)/32767.5-1
                    acc=acc+r*(f[:,0] if dx else 1-f[:,0])*(f[:,1] if dy else 1-f[:,1])*(f[:,2] if dz else 1-f[:,2])
        out+=amp*acc; tot+=amp; amp*=.5
    return (out/tot*1.6).astype('f4')
class Guides:
    """rows: (pos xyz, dir xyz, length mm, lift deg[, extra...]); mirrored in y. Fields by inverse-distance weighting."""
    def __init__(s,rows,power=5.,mirror=True):
        R=[]
        for r in rows:
            p,d,rest=np.array(r[0],float),np.array(r[1],float),list(r[2:]); R.append((*p,*d/np.linalg.norm(d),*rest))
            if mirror and abs(p[1])>1e-6: R.append((p[0],-p[1],p[2],*(d*[1,-1,1]/np.linalg.norm(d)),*rest))
        s.a=np.array(R,float); s.pw=power
    def __call__(s,P,N=None,chunk=20000):
        out=[]
        for i in range(0,len(P),chunk):
            q=P[i:i+chunk]; d2=((q[:,None]-s.a[None,:,:3])**2).sum(-1)
            if N is not None:                          # guides on the other side of a thin part (ear, leg) count less
                w0=1.
            w=1/(d2+1e-6)**(s.pw/2); out.append(w@s.a[:,3:]/w.sum(1,keepdims=True))
        o=np.concatenate(out); return nrm(o[:,:3]),o[:,3:]
def tangent(d,N): t=d-(d*N).sum(-1,keepdims=True)*N; return nrm(t)
def sample(V,F,VN,dens,rng,n=None):
    """roots on the surface, density dens per face (cards per m2); jittered, evenly spread. returns points, normals, face, bary"""
    a,b,c=V[F[:,0]],V[F[:,1]],V[F[:,2]]; ar=np.linalg.norm(np.cross(b-a,c-a),axis=1)/2; w=ar*dens; tot=w.sum(); n=int(round(tot)) if n is None else n
    cum=np.cumsum(w)/tot; u=(np.arange(n)+rng.random(n))/n; f=np.minimum(np.searchsorted(cum,u),len(F)-1); r1=np.sqrt(rng.random(n)); r2=rng.random(n); B=np.stack([1-r1,r1*(1-r2),r1*r2],1)
    P=(V[F[f]]*B[...,None]).sum(1); N=nrm((VN[F[f]]*B[...,None]).sum(1)); return P,N,f,B
def cards(bvh,P,N,D,L,W,lift,seg,rng,roll=22.,droop=.0,sink=.0015,hug=.10,curl=0.,bend=.55,widen=1.0,nmix=.35):
    """one strip per root. seg: segments per card (int array). Returns verts, normals, tris, uv01 (0..1 in the card), card index per vertex.
    A card starts at the lift angle and bends back to the lie of the coat; where it would dive into the body it is pushed out."""
    from mathutils import Vector
    out=[]; T=tangent(D,N); 
    T=nrm(T+np.cross(N,T)*rng.normal(0,.13,len(P))[:,None])
    base=0; Vs=[];Ns=[];Fs=[];Us=[];Cs=[]
    for k in np.unique(seg):
        I=np.nonzero(seg==k)[0]; n=len(I); p=P[I]-N[I]*sink; nn=N[I].copy(); t=T[I]; l=L[I]; s_=np.linspace(0,1,k+1); rings=[p]; Nr=[nn]; dirs=[]
        lf=np.radians(lift[I]*rng.uniform(.6,1.4,n)); 
        for j in range(1,k+1):
            sm=(s_[j-1]+s_[j])/2; a=lf*(1-bend*sm)*1.0; d=t*np.cos(a)[:,None]+nn*np.sin(a)[:,None]; d=d+np.array([0,0,-1.])*droop*sm; d=nrm(d); q=rings[-1]+d*(l/k)[:,None]
            nq=nn.copy(); h=hug*l*s_[j]*np.sin(np.maximum(lf,.05))/np.sin(.25)*.6+.0006
            for m in range(n):
                co,no,_,dist=bvh.find_nearest(Vector(q[m]),float(l[m])*1.5+.02)
                if co is None: continue
                no=np.array(no); c=np.array(co); v=q[m]-c; sd=v@no
                if sd<h[m]: q[m]=c+no*h[m] if sd<0 else q[m]+no*(h[m]-sd)
                nq[m]=no
            nn=nrm(nn*.4+nq*.6); t=tangent(t,nn); rings.append(q); Nr.append(nn); dirs.append(d)
        R=np.stack(rings,1); NR=np.stack(Nr,1); dl=np.gradient(R,axis=1); dl=nrm(dl); side=nrm(np.cross(NR,dl)); ro=np.radians(rng.normal(0,1,n)*(roll if np.isscalar(roll) else roll[I])); nm=nmix if np.isscalar(nmix) else nmix[I]; 
        cardn=nrm(np.cross(dl,side)); side2=side*np.cos(ro)[:,None,None]+cardn*np.sin(ro)[:,None,None]; w=(W[I])[:,None,None]*(1+(widen-1)*s_)[None,:,None]
        tw=np.radians(rng.normal(0,1,n)*np.interp(l,[.012,.04],[4,14]))[:,None,None]*s_[None,:,None]; side2=side2*np.cos(tw)+np.cross(dl,side2)*np.sin(tw)
        A=R-side2*w/2; B=R+side2*w/2; gn=nrm(np.cross(dl,side2)); gn*=np.sign((gn*NR).sum(-1,keepdims=True)+1e-6); bn=nrm(NR*(1-nm)+gn*nm); na=nrm(bn-side2*.30); nb=nrm(bn+side2*.30)
        v=np.stack([A,B],2).reshape(n,-1,3); vn=np.stack([na,nb],2).reshape(n,-1,3); uv=np.zeros((n,k+1,2,2)); fl=rng.random(n)<.5; uv[...,0,0]=fl[:,None]; uv[...,1,0]=~fl[:,None]; uv[...,1]=s_[None,:,None]
        f=[]
        for j in range(k): f+=[(2*j,2*j+1,2*j+3),(2*j,2*j+3,2*j+2)]
        f=np.array(f)[None]+(np.arange(n)*(2*k+2))[:,None,None]+base
        # wind every card so its front looks away from the skin
        g0=np.cross(v[:,1]-v[:,0],v[:,3]-v[:,0]); bad=(g0*NR[:,0]).sum(1)<0; f[bad]=f[bad][:,:,::-1]
        Vs.append(v.reshape(-1,3));Ns.append(vn.reshape(-1,3));Us.append(uv.reshape(-1,2));Fs.append(f.reshape(-1,3));Cs.append(np.repeat(I,2*k+2)); base+=n*(2*k+2)
    return np.concatenate(Vs),np.concatenate(Ns),np.concatenate(Fs),np.concatenate(Us),np.concatenate(Cs)
def vertex_normals(V,F):
    n=np.zeros_like(V,dtype='f8'); g=np.cross(V[F[:,1]]-V[F[:,0]],V[F[:,2]]-V[F[:,0]])
    for k in range(3): np.add.at(n,F[:,k],g)
    return nrm(n)

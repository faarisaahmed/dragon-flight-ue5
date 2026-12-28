"""Coats and poses of the grey seals: make('cow_a'|'cow_b'|'bull_a'|'bull_b'|'pup')"""
import json,os
from types import SimpleNamespace
from fur import *
C=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),'Data/Photoreal/_cache/mammals')
POSES=dict( # knots (s, deg): pitch nose up, yaw to the left, roll to the right side; sink = how far the belly is pressed into the ground
 cow_a=dict(pitch=[(-.9,-2),(.10,0),(.28,16),(.42,40),(.52,44),(.70,12),(.80,3)],yaw=[(-.8,-14),(-.2,0),(.45,0),(.75,24)],roll=[(-1,0),(1,0)],sink=.075),
 cow_b=dict(pitch=[(-.9,-3),(.2,0),(.45,3),(.62,9),(.8,4)],yaw=[(-.8,20),(-.2,4),(.4,-4),(.75,-16)],roll=[(-.8,40),(-.3,66),(.35,62),(.72,26)],sink=.060),
 bull_a=dict(pitch=[(-1,-2),(.05,0),(.28,12),(.50,32),(.68,40),(.90,16),(1.,10)],yaw=[(-1,16),(-.3,0),(.45,4),(.95,42)],roll=[(-1,0),(1,0)],sink=.095),
 bull_b=dict(pitch=[(-1,-2),(.2,0),(.50,-4),(.72,-8),(.95,-1)],yaw=[(-1,-24),(-.3,0),(.4,6),(.95,22)],roll=[(-.9,4),(0,14),(.9,5)],sink=.085),
 pup=dict(pitch=[(-.45,-3),(.05,0),(.14,14),(.23,36),(.30,38),(.39,14),(.44,8)],yaw=[(-.4,-10),(.1,0),(.25,2),(.40,16)],roll=[(-1,0),(1,0)],sink=.036,scale=1.13))
def smooth_knots(k,x): a=np.array(k,float); t=np.interp(x,a[:,0],a[:,1]); n=41; ker=np.hanning(n); ker/=ker.sum(); return np.convolve(np.pad(t,n//2,'edge'),ker,'valid')
def bender(P,sec,body):
    s=np.linspace(-1.4,1.4,1401); ds=s[1]-s[0]; p,y,r=[np.radians(smooth_knots(P[k],s)) for k in ('pitch','yaw','roll')]; T=np.stack([np.cos(p)*np.cos(y),np.cos(p)*np.sin(y),np.sin(p)],1); pos=np.cumsum((T+np.roll(T,1,0))/2*ds,0); B=np.stack([-np.sin(y),np.cos(y),0*y],1); N=np.cross(T,B); cr,sr=np.cos(r)[:,None],np.sin(r)[:,None]; B2=B*cr-N*sr; N2=N*cr+B*sr; pos-=pos[700]; prone=np.clip(np.cos(r)*1.6-.6,0,1); se=np.array(sec); wd=np.interp(s,se[:,0],se[:,1])
    def raw(V):
        i=np.clip((V[:,0]+1.4)/ds,0,1399.999); k=i.astype(int); f=(i-k)[:,None]; g=lambda a:a[k]*(1-f)+a[k+1]*f; pr=g(prone[:,None])[:,0]; w=g(wd[:,None])[:,0]; yy=V[:,1]*(1+.13*pr*S(.02,-.7,V[:,2]/np.maximum(w,.05))*S(1.35,1.0,np.abs(V[:,1])/np.maximum(w,.05))); return g(pos)+g(B2)*yy[:,None]+g(N2)*V[:,2:3]
    # the trunk lies on its belly: the hanging ends are let down until the whole underside touches
    r0=np.hypot(body[:,1],body[:,2]); w0=np.interp(body[:,0],se[:,0],se[:,1]); tr=(r0<1.03*np.maximum(w0,.03))&(body[:,0]>se[0,0])&(body[:,0]<se[-1,0]); b=raw(body); ce=(np.arange(140)+.5)*.02-1.4; ib=np.clip(((body[:,0]+1.4)/.02).astype(int),0,139); env=np.full(140,9.); np.minimum.at(env,ib[tr],b[tr,2]); ok=env<9; pt=smooth_knots(P['pitch'],ce); up=(pt>7)&(ce>0); s0=ce[up].min() if up.any() else ce[ok].max()
    u_=ok&(ce<s0); wt=np.ones(u_.sum()); c3=np.polyfit(ce[u_],env[u_],3)
    for _ in range(12): e_=np.polyval(c3,ce[u_])-env[u_]; wt=np.where(e_>0,1.,.35); c3=np.polyfit(ce[u_],env[u_],3,w=wt)
    lo_,hi_=ce[u_].min(),ce[u_].max(); fit=np.polyval(c3,np.clip(ce,lo_,hi_)); dn=(fit-fit.min())*.95; ker=np.hanning(17); ker/=ker.sum(); dn=np.convolve(np.pad(dn,8,'edge'),ker,'valid'); raw0=raw
    def raw(V): q=raw0(V); q[:,2]-=np.interp(V[:,0],ce,dn); return q
    b=raw(body); z0=np.percentile(b[tr,2],1.); lo,hi=b.min(0),b.max(0); cx,cy=(lo[0]+hi[0])/2,(lo[1]+hi[1])/2; t=P['sink']*1.25
    def pose(V):
        q=raw(V); q=q-np.array([cx,cy,z0+P['sink']]); z=q[:,2]; q[:,2]=np.where(z<t,t*np.exp(np.clip((z-t)/t,-6,0)),z)-t*.16; return q*P.get('scale',1.)
    return pose
def make(which):
    kind=which.split('_')[0]; pup=kind=='pup'; _L=json.load(open(os.path.join(C,kind+'_lm.json'))); E,ax,u0,v0=[np.array(q) for q in _L['eye']]; Re=_L['eye_r']; H=np.array(_L['head'][:3]); hs,ml=_L['head'][3:]; nx=_L['nose_x']; mz=lambda x:np.interp(x,[p[0] for p in _L['mouth']],[p[1] for p in _L['mouth']]); m0=(ml-1)*.10
    fo=np.array([q[0] for q in _L['fore']]); hi=np.array([q[0] for q in _L['hind']]); sec=np.array(_L['sec']); u=_L['fl']; refl=lambda P:P*[1,0,1]+np.abs(P)*[0,1,0]; ws=lambda x:np.interp(x,sec[:,0],sec[:,1]); sd=dict(cow=0,bull=50,pup=90)[kind]
    def flip(P): # 1 on the flippers
        q=refl(P); r=np.sqrt(q[:,1]**2+q[:,2]**2); a=S(1.06,1.20,r/np.maximum(ws(P[:,0]),.03))*(P[:,0]<sec[8,0])*(P[:,0]>sec[3,0]); b=S(sec[2,0],sec[1,0],P[:,0]); return np.maximum(a,b),b
    def fields(P,N):
        x=P[:,0]; q=refl(P); f,hb=flip(P); D=np.zeros_like(P); D[:,0]=-1; D[:,2]=-.18*(1-f); D[:,1]=0; face=S(H[0]-.02*hs,H[0]+.10*hs,x); muz=S(H[0]+.09*hs,H[0]+.16*hs,x)
        # hair fans away from the eyes and whisker pads
        d=q-E; ds=np.linalg.norm(d,axis=1); k=np.exp(-(ds/(.05*hs))**2)[:,None]*.6; o=nrm(d); o[:,1]*=np.sign(P[:,1]+1e-9); D=nrm(D+o*k+np.array([0,0,.25])*(muz*(P[:,2]>H[2]+.02))[:,None])
        if pup: L=.031*(1-.62*face)*(1-.45*muz)*(1-.70*f); l=34-14*face-12*f
        else: L=.0125*(1-.45*face)*(1-.30*muz)*(1-.35*f); l=11-0*f+3*face
        return D,L+0*x,l+0*x
    def bare(P,N):
        q=refl(P); s=E+ax*Re*.96; e=1-S(Re*.94,Re*1.18,np.linalg.norm(q-s,axis=1)); n=np.min([np.linalg.norm((q-(H+np.array(c)*hs))/np.array(r),axis=1) for c,r in (((nx/hs-H[0]/hs,.0125*(1.22 if kind=='bull' else 1),.006),(.016*hs,.0085*hs,.017*hs)),)],axis=0); n=1-S(.75,1.15,n); lip=(1-S(.0010,.0028,np.abs(P[:,2]-mz(P[:,0]))))*S(_L['mouth_corner']-.004,_L['mouth_corner']+.006,P[:,0]); f,hb=flip(P); return np.maximum(np.maximum(e,n),lip)
    def nofur(P,N):
        q=refl(P); r=np.zeros(len(P),bool)
        for T in (fo,hi):
            for t in T: r|=np.linalg.norm(q-t,axis=1)<.010*u
        return r
    def spots(P,sc,seed): n=vnoise(P*[.85,1,1],sc,seed,2)+.22*vnoise(P,sc*.35,seed+1,2); return n
    def classes(P,N,seed=0):
        x,y,z=P.T; r=ws(x); t=z/np.maximum(r,.04); f,hb=flip(P); n1=vnoise(P,.25,sd+1); face=S(H[0]-.05*hs,H[0]+.05*hs,x); muz=S(H[0]+.10*hs,H[0]+.19*hs,x)
        if pup:
            W=np.zeros((len(P),5)); damp=np.clip(S(-.35,-.85,t)*.9+.35*n1*(t<.3),0,1); q=refl(P); de=np.linalg.norm(q-E,axis=1); mask=np.clip(.80*S(H[0]+.135*hs,H[0]+.185*hs,x+.010*vnoise(P,.014,sd+5))+.45*S(.026,.016,de),0,1); W[:,2]=face*(1-mask); W[:,3]=mask; b=(1-np.maximum(face,0)); W[:,1]=b*damp; W[:,0]=b*(1-damp); W*=(1-f)[:,None]; W[:,4]=f*.75; W[:,0]+=f*.25; return W/np.maximum(W.sum(1,keepdims=True),1e-6)
        W=np.zeros((len(P),6)); s1=spots(P,.105,sd+10); s2=spots(P,.050,sd+20)
        if kind=='cow':
            back=S(-.05,.75,t+.25*n1); bel=S(.0,-.65,t+.2*n1); bl=np.clip(S(.30,.52,s1)*(1-.5*S(-.5,-.9,t))+S(.52,.70,s2)*.9,0,1)*(1-.8*face); W[:,0]=back; W[:,2]=bel*(1-back); W[:,1]=(1-back)*(1-bel)+.55*face; W[:,0]*=(1-.8*face); W*=(1-bl)[:,None]; W[:,3]=bl
        else:
            pale=np.clip(S(.0,.75,spots(P,.20,sd+30))*.75*S(.25,-.55,t)*S(sec[8,0]+.05,sec[6,0],x)+.35*S(.15,.85,s2),0,1)*(1-face); bl=S(.15,.7,s1)*.6*(1-pale); W[:,5]=pale; W[:,3]=bl; W[:,4]=np.clip(1-pale-bl,0,1); W[:,4]+=.4*face; W[:,5]+=.40*muz
        g=f*.85; W*=(1-g)[:,None]; W[:,0 if kind=='cow' else 3]+=g; return W/np.maximum(W.sum(1,keepdims=True),1e-6)
    SKIN=np.array([(.66,.59,.45),(.52,.43,.285),(.60,.535,.42),(.27,.24,.20),(.20,.175,.145)]) if pup else np.array([(.135,.118,.095),(.31,.252,.175),(.47,.395,.285),(.045,.037,.029),(.070,.050,.034),(.235,.178,.118)])
    def paint(c):
        ok=c['ok']; P=c['P'][ok].astype('f8'); N=nrm(c['N'][ok].astype('f8')); b=c['B'][ok]; col=c['col'][ok]; r=c['rough'][ok]; h=c['hgt'][ok]; q=refl(P); bl=np.array([.020,.0165,.0145]); de=np.linalg.norm(q-(E+ax*Re),axis=1); dk=(1-S(Re*1.05,Re*(1.9 if not pup else 1.35),de))*.8; col=col*(1-dk[:,None])+np.array([.035,.028,.023])*dk[:,None]
        tear=np.exp(-((q[:,0]-E[0]-.010-.35*(E[2]-q[:,2]))/(.010*hs))**2)*S(E[2]+.0,E[2]-.02,q[:,2])*S(E[2]-.075*hs,E[2]-.03*hs,q[:,2])*.45*(q[:,0]>H[0]); col*=(1-tear)[:,None]; col=col*(1-b[:,None])+bl*b[:,None]; r=r*(1-b)+.30*b; f,hb=flip(P); rr=vnoise(P,.012*u,33,2); col*=(1-.10*f*rr)[:,None]; h=h*(1-.4*f)+.35*f*rr
        if kind=='bull': # old bite scars about the neck
            rg=np.random.default_rng(8)
            for i in range(46):
                p=np.array([rg.uniform(sec[7,0],H[0]+.02),0,0]); a=rg.uniform(-2.6,2.6); w=ws(p[0]); p[1:]=np.sin(a)*w,np.cos(a)*w*-.95; d=nrm(np.array([rg.normal(0,.5),rg.normal(),rg.normal()])); l=rg.uniform(.015,.06); e=P-p; t=np.clip(e@d,-l,l); dd=np.linalg.norm(e-np.outer(t,d)-.0,axis=1); k=np.linalg.norm(e*[1,1,1],axis=1)<l+.05; dd=np.linalg.norm((e-np.outer(t,d))-((e-np.outer(t,d))*N).sum(1)[:,None]*N,axis=1); m=np.exp(-(dd/rg.uniform(.0018,.0040))**2)*k; col=col*(1-.75*m[:,None])+np.array([.26,.175,.135])*.75*m[:,None]; h=h-m*.5
        c['col'][ok]=col; c['rough'][ok]=r; c['hgt'][ok]=h
    def detail(P):
        y=np.abs(P[:,1]); d=lambda c:np.linalg.norm(np.stack([P[:,0],y,P[:,2]],1)-c,axis=1); f,_=flip(P); return np.clip(np.maximum.reduce([.40*S(H[0]-.05,H[0]+.05,P[:,0]),1-S(Re*1.4,Re*2.6,d(E)),.8*S(nx-.05*hs,nx-.02*hs,P[:,0]),.35*f]),0,1)
    b=dict(n_guard=115,n_under=110,w=2.1,wu=1.5,clumps=8,clump=.26,wave=.8,waves=1.,uwave=1.,uwaves=2.,lmin=.45,lmax=.98,under_len=.7,occ0=.86,deep=.76,tint=.16,lean=.06); col=lambda a,b_,**k:dict(guard=[(0,a),(1,b_)],under=[(0,a),(1,a)],**k)
    if pup: AT=dict(name='pup_fur',rough=.68,base=dict(b,n_guard=70,n_under=150,w=2.0,wave=3.5,waves=1.4,uwave=3.5,uwaves=3.2,clumps=6,clump=.42,lean=.10),rows=[col((.70,.63,.49),(.82,.77,.66),deep=.8),col((.55,.46,.31),(.66,.56,.39),clump=.75,clumps=5),dict(col((.70,.64,.52),(.80,.75,.65)),n_guard=110,wave=1.,uwave=1.),dict(col((.27,.24,.20),(.42,.38,.32)),n_guard=110,wave=1.,uwave=1.),dict(col((.24,.21,.175),(.40,.36,.30)),n_guard=110,wave=1.,uwave=1.)])
    else: AT=dict(name='seal_fur',rough=.44,base=b,rows=[col((.115,.100,.082),(.155,.137,.112)),col((.27,.218,.150),(.36,.298,.212)),col((.44,.365,.262),(.54,.462,.345)),col((.037,.030,.024),(.055,.045,.036)),col((.058,.041,.028),(.095,.069,.047)),col((.20,.150,.098),(.28,.216,.146))])
    def parts(PT,LM,rng):
        o=[]
        for sg in (1,-1):
            m=np.array([1,sg,1]); o.append(PT.eyeball((E+ax*Re*.10)*m,ax*m,(0,0,1),Re*(1.05 if not pup else 1.12),PT.PATCH['eye'],40,16))
            for key,L_,R_ in (('fore',.034,.0052),('hind',.012,.0032)):
                for t,d in LM[key]: t,d=np.array(t)*m,np.array(d)*m; o.append(PT.tube([t-d*.014*u,t+d*(.006*u+L_*u*.25)+[0,0,.002*u],t+d*(.006*u+L_*u*.7),t+d*(.006*u+L_*u)+[0,0,-.005*u]],[R_*u,R_*u*.95,R_*u*.62,R_*u*.08],PT.PATCH['black'],8,squash=1.2))
            for i in range(30):
                a,b_=i%6,i//6; x=H[0]+(.176-.0095*a+m0)*hs; z=H[2]+(-.006-.0075*b_)*hs; y=(.034+.0050*a)*hs; l=(rng.uniform(.035,.080)*(.8 if pup else 1.25))*(1-.35*(a<1)); o.append(PT.whisker((x,sg*y,z),(.20-.16*a,sg*1.,.12-.13*b_),l,.0009 if not pup else .0006,PT.PATCH['black' if pup or i%3==0 else 'horn'],.75,segs=7))
            for i in range(4): o.append(PT.whisker(tuple(E*m+np.array([.004+.003*i,-sg*.010,Re*1.25])),(-.1,sg*(.3+.1*i),1),.045 if pup else .05,.0008,PT.PATCH['black'],.9,segs=5))
        return o
    z=os.path.join(C,kind+'_low.npz'); pose=bender(POSES[which],sec,np.load(z)['v'].astype('f8')) if os.path.exists(z) else None
    return SimpleNamespace(NAME='seal_pup' if pup else f'grey_seal_{which}',LOW=kind,LM=kind+'_lm',SKIN_TRIS=dict(cow=70000,bull=90000,pup=40000)[kind],BUDGET=300000 if not pup else 230000,STREAK=(.012,.006) if not pup else (.03,.012),STREAK_AMP=.45,STREAK_H=.6,ROUGH=.46 if not pup else .72,BAKE_EXT=.006,fields=fields,bare=bare,nofur=nofur,classes=classes,SKIN=SKIN,paint=paint,detail=detail,DETAIL=4.,ISLANDS=[(lambda c:c[:,0]>H[0]-.02,2.0)],ATLAS=AT,parts=parts,pose=pose,EYE_TEX=((.022,.014,.009),.56,.90,(.03,.022,.018)),PATCHES=dict(horn=(.30,.24,.17)),
        WIDTH=([.004,.008,.013,.03],[.0085,.0115,.0140,.0190],[3.0,3.2,3.4,5.2]),SEG=(.016,.05),BLOB=(.02,.10,.12),CARDS=dict(roll=5 if not pup else 7,hug=.08 if not pup else .11),FLY=1.12)

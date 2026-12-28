"""Coats of the sheep: make('ewe'|'ram'|'lamb'). Ewe: cream Faroese with a long hanging fleece and topknot. Ram: brown Soay, tight curls, black face with white muzzle, dark throat beard, big horns. Lamb: white, close curls, pink nose."""
import json,os
from types import SimpleNamespace
from fur import *
import sheep_rig as R
C=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),'Data/Photoreal/_cache/mammals')
def make(kind):
    p=R.P[kind]; s=p['s']; j=R.J(kind); _L=json.load(open(os.path.join(C,kind+'_lm.json'))); E,ax,u0,v0=[np.array(q) for q in _L['eye']]; Re=_L['eye_r']; hs=R.head_xf(kind)[0]; RR=R.head_xf(kind)[1]; refl=lambda P:P*[1,0,1]+np.abs(P)*[0,1,0]; eb,et,en=[np.array(q) for q in _L['ear']]; sd=dict(ewe=0,ram=40,lamb=80)[kind]; cw,rw=[np.array(q) for q in _L['horn']] if kind=='ram' else (None,None); a=R.sections(kind)
    hq=lambda P:R.Hinv(kind,refl(P)); elbow=j['forearm'][2]; stifle=j['shin'][2]; hock=j['foot'][2]
    def ear(P): q=refl(P); u=et-eb; t=np.clip(((q-eb)@u)/(u@u),0,1); d=np.linalg.norm(q-eb-t[:,None]*u,axis=1); return S(.034*hs,.026*hs,d)*S(.06,.20,t),t
    def horn(P):
        if cw is None: return np.zeros(len(P)),np.zeros(len(P))
        q=refl(P); d=np.linalg.norm(q[:,None]-cw[None,::2],axis=2)-rw[None,::2]; i=d.argmin(1); return S(.0055,.0015,d[np.arange(len(P)),i])*(i>0),i*2/len(cw)
    def parts_of(P):
        """wool, face, leg weights and helpers"""
        q=hq(P); x,y,z=P.T; n=vnoise(P,.03*s,sd+3)*.018; face=S(-.052,-.030,q[:,0]+n+.35*np.maximum(0,q[:,2]-.045)*0-.25*np.maximum(0,-.02-q[:,2])); near=np.linalg.norm(P-(j['head']),axis=1)<.34*s; face=face*(P[:,0]>j['neck_02'][0]-.02*s)*(q[:,2]>-.10); e,t=ear(P); face=np.maximum(face,e)
        zf=np.where(x>-.02*s,elbow*.80,(stifle*.35+hock*.65)); leg=S(.018*s,-.018*s,z-zf+n)*(1-face); inner=0; return face,leg,np.clip(1-face-leg,0,1),q,e,t
    L0=dict(ewe=.092,ram=.052,lamb=.020)[kind]
    def fields(P,N):
        face,leg,wool,q,e,t=parts_of(P); x,y,z=P.T; sy=np.sign(y+1e-9); top=S(.55,.95,N[:,2])*(z>.40*s); D=np.stack([-.30-.35*top,.30*sy*(.4+top),-1+.75*top],1); nk=S(j['neck_01'][0]-.02*s,j['neck_02'][0],x)*wool; D=D*(1-nk[:,None])+np.stack([-.42+0*x,.30*sy,-.9+0*x],1)*nk[:,None]; pn=np.stack([vnoise(P,.06*s,sd+31,2),vnoise(P,.06*s,sd+32,2),vnoise(P,.06*s,sd+33,2)],1); D=nrm(D)+pn*(.42 if kind=='ewe' else .75)
        fd=RR@np.array([-1,0,.12]); F_=np.tile(fd,(len(P),1))+np.stack([0*x,.25*sy,0*x],1); ed=nrm(et-eb); D=D*(1-face[:,None])+F_*face[:,None]; D=D*(1-e[:,None])+(ed*np.stack([1+0*x,sy,1+0*x],1))*e[:,None]; D=D*(1-leg[:,None])+np.array([-.10,0,-1])*leg[:,None]
        fa=.0065*s**.5*(1-.35*S(.06,.12,q[:,0])); lg=.0085*s**.5; L=L0*(1+.22*vnoise(P,.09*s,sd+8))
        if kind=='ewe': L=L*(1-.25*S(.35,.95,N[:,2])*(1-nk))*(1-.25*S(.02,.0,q[:,0]+.06)*0); tk=wool*S(-.115,-.075,q[:,0])*S(.01,.045,q[:,2]); L=L*(1-tk)+.052*tk; D=D*(1-tk[:,None])+np.stack([.75+0*x,.55*sy*np.minimum(1,np.abs(y)/.02),-.35+0*x],1)*tk[:,None]
        if kind=='ram': b=wool*nk*S(-.25,-.8,N[:,2]-.55*N[:,0]); L=L*(1-b)+.125*b; D=D*(1-b[:,None])+np.array([-.05,0,-1])*b[:,None]
        rb=S(-.135,-.055,q[:,0])*(P[:,0]>j['neck_01'][0])*S(.045,.01,q[:,2]); L=L*(1-(.58 if kind!='lamb' else .30)*rb); L=L*wool+fa*face+lg*leg; near=S(0,1,wool); lift=(20 if kind=='ewe' else 30 if kind=='ram' else 36)*wool+10*face+9*leg+12*wool*S(0,-.8,N[:,2]); return nrm(D),L,lift
    def bare(P,N):
        q=refl(P); sp=E+ax*Re; e=1-S(Re*.86,Re*1.10,np.linalg.norm((q-sp)*[1,1,1.25],axis=1)); h,_=horn(P); hz=S(.030*s,.024*s,P[:,2]); hh=hq(P); n=S(.120,.126,hh[:,0])*S(.030,.020,np.abs(hh[:,1]))*S(-.012,-.002,hh[:,2]); return np.maximum.reduce([e,h,hz,n*.9])
    def nofur(P,N): return P[:,2]<.010*s
    def trim(P,L,li):
        q=refl(P); de=np.linalg.norm(q-(E+ax*Re),axis=1); L=np.minimum(L,.0025+np.maximum(0,de-Re*.95)*.8); h=S(.35,.05,horn(P)[0]) if cw is not None else 1; return L*h+.003*(1-h),np.where(de<Re*2.4,np.minimum(li,8),li)
    def classes(P,N,seed=0):
        """0 cream fleece 1 greyer fleece 2 daggy 3 pale hair 4 tan/pink hair 5 black hair 6 brown fleece 7 ginger-tipped fleece"""
        face,leg,wool,q,e,t=parts_of(P); x,y,z=P.T; n1=vnoise(P,.10*s,sd+1); n2=vnoise(P,.035*s,sd+2); W=np.zeros((len(P),8)); low=S(.44*s,.30*s,z+.03*n1*s); inn=S(.2,.7,(N*np.sign(np.stack([0*x+1,y,0*x+1],1))@en)) if False else 0
        if kind=='ram':
            gin=np.clip(.35+.9*n1+.35*S(.2,.9,N[:,2]),0,1); W[:,7]=wool*gin*.8; W[:,6]=wool*(1-.8*gin); th=wool*S(j['neck_01'][0]-.03,j['neck_02'][0]-.03,x)*S(.25,-.55,N[:,2]-.55*N[:,0]); W*=(1-.95*th)[:,None]; W[:,5]+=th*.95
            pale=np.maximum(S(.092,.106,q[:,0]+.35*np.maximum(0,q[:,2]-.004)*-1)*S(.012,-.004,q[:,2]),np.exp(-(((q[:,0]-.004)/.014)**2+((q[:,2]-.030)/.012)**2))*(np.abs(q[:,1])>.03)*1.2); pale=S(.25,.75,pale); W[:,5]+=face*(1-pale)*(1-.8*e); W[:,3]+=face*pale; W[:,4]+=face*e*.8; W[:,5]+=leg*.55; W[:,4]+=leg*.45*S(-.2,.5,n2+.4*S(.5,-.5,N[:,0]))
        elif kind=='ewe': d=np.clip(low*.55+.35*n1*low+.7*S(.25,.7,n2)*low+.75*S(-.26,-.33,x)*S(.46,.36,z),0,1); W[:,2]=wool*d; W[:,1]=wool*(1-d)*np.clip(.30+.6*n1,0,1); W[:,0]=wool*(1-d)*(1-np.clip(.30+.6*n1,0,1)); tan=np.clip(.75*e+.55*S(.092,.118,q[:,0])+.35*S(.05,.35,n2)*(q[:,0]<.02),0,1); W[:,4]+=face*tan; W[:,3]+=face*(1-tan); W[:,3]+=leg*.65; W[:,4]+=leg*.35*S(-.1,.6,n2+S(.10,.04,z)*.5)
        else: W[:,0]=wool*(1-.35*np.clip(.4+n1,0,1)); W[:,1]=wool*.35*np.clip(.4+n1,0,1); tan=np.clip(.85*e+.7*S(.098,.120,q[:,0]),0,1); W[:,4]+=face*tan; W[:,3]+=face*(1-tan)+leg
        return W/np.maximum(W.sum(1,keepdims=True),1e-6)
    SKIN=np.array([(.52,.445,.32),(.40,.345,.255),(.26,.20,.125),(.60,.52,.405),(.36,.245,.175),(.030,.024,.020),(.085,.047,.026),(.20,.108,.052)])
    def paint(c):
        ok=c['ok']; P=c['P'][ok].astype('f8'); N=nrm(c['N'][ok].astype('f8')); col=c['col'][ok]; r=c['rough'][ok]; h=c['hgt'][ok]; q=refl(P); hh=hq(P); face,leg,wool,_,e,t=parts_of(P)
        cr=vnoise(P,.006*s**.5,sd+61,2); h=h*(1-wool)+(.5+.5*cr)*wool; col=col*(1+.30*cr*wool)[:,None]
        nose=S(.121,.129,hh[:,0])*S(.034,.022,np.abs(hh[:,1]))*S(-.014,-.003,hh[:,2]); nc=dict(ewe=(.30,.165,.135),ram=(.035,.028,.026),lamb=(.50,.265,.225))[kind]; col=col*(1-nose[:,None])+np.array(nc)*nose[:,None]*(1+.2*cr)[:,None]; r=r*(1-nose)+.38*nose
        lip=np.exp(-((hh[:,2]+.0245+.10*(.105-hh[:,0])*0)/.0022)**2)*0; col*=(1-.6*lip)[:,None]
        de=np.linalg.norm(q-(E+ax*Re),axis=1); dk=(1-S(Re*.98,Re*(1.55 if kind=='lamb' else 1.75),de))*.85; col=col*(1-dk[:,None])+np.array([.035,.028,.024] if kind!='lamb' else [.10,.065,.055])*dk[:,None]; r=r*(1-dk)+.42*dk
        inn=e*S(.15,.6,(N*np.stack([0*t+1,np.sign(P[:,1]),0*t+1],1))@en); pk=np.array(dict(ewe=(.44,.25,.20),ram=(.20,.135,.105),lamb=(.60,.36,.31))[kind]); col=col*(1-.6*inn[:,None])+pk*.6*inn[:,None]
        hz=S(.031*s,.025*s,P[:,2]); g=np.sin(P[:,2]/(.0022*s)+2*vnoise(P,.012*s,71)); hc=np.array((.115,.092,.070) if kind!='ram' else (.040,.033,.028))*(1+.18*g+.35*vnoise(P,.010*s,72))[:,None]; col=col*(1-hz[:,None])+hc*hz[:,None]; r=r*(1-hz)+.55*hz; h=h*(1-hz)+(.5+.25*g)*hz
        mud=S(.11*s,.0,P[:,2]+.03*s*vnoise(P,.02*s,75))*.55; col=col*(1-mud[:,None])+np.array([.10,.075,.048])*mud[:,None]
        if cw is not None:
            hn,f=horn(P); st=vnoise(P*[1,1,1],.0022,81,2); bs=np.array([.34,.27,.18])*(1-.45*f[:,None])*(1+.30*vnoise(P,.018,82))[:,None]*(1+.22*st)[:,None]; tip=S(.86,.99,f)[:,None]; bs=bs*(1-tip)+np.array([.05,.042,.034])*tip; col=col*(1-hn[:,None])+bs*hn[:,None]; r=r*(1-hn)+.50*hn; h=h*(1-hn)+(.5+.35*st)*hn; c['horn']=hn
        c['col'][ok]=col; c['rough'][ok]=r; c['hgt'][ok]=h
    def eye_fix(eye):
        """the sheep's level, slot-shaped pupil"""
        n=eye.shape[0]; y,x=np.mgrid[0:n,0:n]/n*2-1; ir=EYE[2]; ang=np.arctan2(y,x); r=np.hypot(x,y)/ir; fib=.80+.20*np.sin(ang*37+3*np.sin(ang*9)); base=np.array(EYE[0])[None,None]*(fib*(1.15-.35*r))[...,None]*np.array([1,1,1]); m=S(1.03,.94,r)[...,None]; ring=(1-.7*S(.80,.98,r))[...,None]; eye=eye*(1-m)+base*ring*m; sl=np.maximum(np.abs(x)/(ir*.66),0)**4+(np.abs(y)/(ir*.27))**2.4; k=S(1.15,.85,sl)[...,None]; return (eye*(1-k)+.006*k).astype(eye.dtype)
    EYE=dict(ewe=((.42,.27,.085),.3,.80,(.12,.09,.07)),ram=((.40,.23,.07),.3,.80,(.05,.04,.035)),lamb=((.17,.12,.07),.3,.86,(.12,.09,.08)))[kind]
    def detail(P):
        q=hq(P); y=np.abs(P[:,1]); d=np.linalg.norm(refl(P)-E,axis=1); e,_=ear(P); hn,_=horn(P); return np.clip(np.maximum.reduce([.40*S(-.05,-.02,q[:,0])*(P[:,0]>j['neck_02'][0]),1-S(Re*1.4,Re*2.6,d),.75*S(.085,.105,q[:,0]),.45*e,.40*hn,.40*S(.10*s,.07*s,P[:,2]),.2*S(.3*s,.25*s,P[:,2])]),0,1)
    b=dict(n_guard=46,n_under=120,w=2.4,wu=1.7,clumps=3,clump=.80,wave=11.,waves=3.4,uwave=1.2,uwaves=1.3,lmin=.70,lmax=.98,under_len=.86,occ0=.70,deep=.60,tint=.13,lean=.07,stray=.12,coh=.86); sh=dict(n_guard=110,n_under=110,w=2.2,wu=1.6,clumps=9,clump=.2,wave=1.,waves=1.,uwave=1.,uwaves=2.,lmin=.42,under_len=.66,occ0=.88,deep=.78,tint=.18,lean=.08); col=lambda a,c,d=None,**k:dict(guard=[(0,a),(.55,c),(1,d or c)],under=[(0,a),(1,c)],**k)
    AT=dict(name='sheep_fur',rough=.66,nstr=.8,base=b,rows=[col((.60,.50,.33),(.72,.63,.46),(.78,.71,.56)),col((.44,.375,.27),(.55,.48,.36),(.62,.555,.43)),col((.33,.25,.145),(.40,.31,.19),(.31,.225,.125),clump=.90),
        dict(sh,**col((.62,.53,.41),(.72,.64,.52))),dict(sh,**col((.33,.225,.16),(.46,.33,.24))),dict(col((.024,.019,.016),(.038,.031,.026),(.060,.049,.040)),clump=.60,wave=4.,n_guard=80),
        dict(col((.055,.030,.018),(.100,.055,.030),(.150,.085,.045)),wave=16.,waves=4.4),dict(col((.080,.043,.024),(.20,.108,.052),(.38,.235,.125)),wave=16.,waves=4.4)])
    def parts(PT,LM,rng):
        o=[]
        for sg in (1,-1):
            m=np.array([1,sg,1]); o.append(PT.eyeball(E*m,ax*m,(0,0,1),Re*.985,PT.PATCH['eye'],32,12))
            for i in range(9 if kind!='lamb' else 5): q=np.array([.112-.012*(i%4),.024+.004*(i%4),-.012-.008*(i//4)]); w=R.H(kind,q)*m; d=RR@np.array([.35-.2*(i%4),.9,-.35])*m; o.append(PT.whisker(tuple(w),tuple(d),rng.uniform(.018,.038)*hs,.0005,PT.PATCH['black'],.5))
            for i in range(9): t=(i-4)/4; w=(E+ax*Re*.92+u0*Re*.85*t+v0*Re*(.50*(1-t*t)+.10))*m; d=(ax*.8+v0*.55+u0*.35*t)*m; o.append(PT.whisker(tuple(w),tuple(d),.0095*hs,.0006,PT.PATCH['black'],-.2,segs=3))
        return o
    def litter(v,f,rng,n):
        """straw, heather and grass caught in the fleece: thin crooked slivers lying in the outer locks"""
        import parts as PT; vn=vertex_normals(v,f); fc=v[f].mean(1); face,leg,wool,*_=parts_of(fc); ar=np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1); w=ar*wool*(.35+.65*S(.55*s,.35*s,fc[:,2])+.5*S(.3,.0,np.abs(fc[:,0]-.25*s)/s)); k=rng.choice(len(f),n,p=w/w.sum()); o=[]
        for i in k: N=vn[f[i]].mean(0); p=fc[i]+N*rng.uniform(.012,.030)*(L0/.09)**.6; t=nrm(np.cross(N,rng.normal(0,1,3))+N*rng.normal(0,.25)); l=rng.uniform(.015,.05)*s**.5; b_=nrm(rng.normal(0,1,3))*l*.12; o.append(PT.tube([p-t*l/2,p+b_,p+t*l/2],[.0009,.0011,.0006],PT.PATCH['horn'],3,squash=.5,cap=False))
        return o
    return SimpleNamespace(KIND=kind,NAME='sheep_'+kind,LOW=kind,LM=kind+'_lm',SKIN_TRIS=dict(ewe=44000,ram=60000,lamb=36000)[kind],BUDGET=300000,STREAK=(.012,.006),STREAK_AMP=.45,STREAK_H=.7,ROUGH=.82,UVPART=lambda c:np.where(horn(c)[0]>.5,1,np.where(ear(c)[0]>.5,2,0)),BAKE_EXT=.006,fields=fields,bare=bare,nofur=nofur,trim=trim,classes=classes,SKIN=SKIN,paint=paint,eye_fix=eye_fix,detail=detail,DETAIL=4.,ISLANDS=[(lambda c:(hq(c)[:,0]>-.05)&(c[:,0]>j['neck_02'][0]),1.9)],ATLAS=AT,parts=parts,litter=litter,EYE_TEX=EYE,PATCHES=dict(horn=(.42,.32,.155),black=(.03,.025,.022)),
        WIDTH=([.005,.010,.02,.05,.10],[.0080,.0110,.0150,.030,.042] if kind!='lamb' else [.0070,.0100,.0140,.030,.042],[3.0,3.2,4.6,4.6,4.8]),SEG=(.015,.035),BLOB=(.03,.10,.16),CARDS=dict(roll=9,hug=.10,droop=.22 if kind!='lamb' else .05,widen=.85),FLY=1.12,parts_of=parts_of)

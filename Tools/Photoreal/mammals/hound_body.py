"""The elkhound's skin (no coat yet): wolf sculpt by Huargenn (CC-BY 4.0) warped by landmarks onto the game's rest skeleton and elkhound proportions,
then sculpted as a distance field: curled tail, eyelids, nostrils, mouth. -> cache/hound_high.npz"""
import sys,os,json,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import bpy, studio as S, sdf as F, meshio_bl as MB
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C=os.path.join(ROOT,'Data/Photoreal/_cache/mammals')
J={k:np.array(v,float) for k,v in json.load(open(os.path.join(ROOT,'Tools/Hound/hound_stats.json')))['rest'].items()}
z=np.load(os.path.join(C,'wolf.npz')); V=z['v'].astype(float); T=z['f']; V[:,1]=V[:,1]
src=[];dst=[]
def L(a,b,mirror=None):
    src.append(a); dst.append(b)
    if a[1]!=0: src.append((a[0],-a[1],a[2])); dst.append((b[0],-b[1],b[2]))
# --- the midline (x,z) wolf -> hound
for (x,zz),(X,Z) in [((.494,.460),(.5505,.584)),((.489,.471),(.544,.598)),((.468,.433),(.535,.556)),((.453,.424),(.526,.540)),((.460,.490),(.506,.6085)),((.443,.505),(.482,.6125)),((.432,.52),(.466,.622)),
  ((.427,.55),(.452,.640)),((.40,.578),(.425,.654)),((.36,.592),(.380,.659)),((.30,.586),(.322,.636)),((.22,.575),(.268,.580)),((.14,.56),(.205,.512)),((.05,.54),(.12,.494)),((-.04,.52),(.03,.485)),((-.12,.518),(-.06,.479)),((-.25,.498),(-.168,.474)),
  ((-.30,.482),(-.222,.468)),((-.316,.42),(-.262,.440)),((.335,.427),(.405,.522)),((.40,.429),(.462,.528)),((.28,.38),(.350,.448)),((.21,.34),(.304,.378)),((.15,.29),(.255,.298)),((.06,.277),(.165,.247)),((-.05,.29),(.05,.262)),((-.15,.312),(-.06,.300))]:
    L((x,0,zz),(X,0,Z))
# --- widths (x,y,z)
for a,b in [((.28,.077,.48),(.330,.064,.545)),((.20,.080,.50),(.262,.080,.48)),((0,.090,.42),(.080,.099,.395)),((.04,.085,.34),(.120,.086,.32)),((-.10,.075,.42),(-.04,.082,.41)),((-.22,.110,.42),(-.150,.096,.40)),((-.30,.095,.36),(-.225,.086,.355)),((.12,.108,.42),(.215,.095,.41)),((.16,.09,.46),(.235,.086,.46)),
  # head: cheek, muzzle, eye corners, brow
  ((.385,.058,.50),(.428,.057,.597)),((.35,.066,.53),(.388,.058,.605)),((.37,.05,.44),(.428,.046,.548)),((.44,.027,.47),(.495,.0285,.585)),((.47,.020,.445),(.529,.0235,.569)),((.42,.036,.436),(.486,.0300,.552)),((.412,.037,.523),(.4555,.0345,.6165)),((.40,.045,.54),(.436,.044,.638)),((.38,.05,.575),(.402,.040,.652)),
  # ears: tip, mid front, mid back, base
  ((.360,.084,.620),(.372,.060,.728)),((.368,.066,.600),(.386,.047,.688)),((.345,.080,.590),(.355,.066,.682)),((.374,.046,.584),(.396,.031,.656)),((.352,.076,.555),(.371,.069,.628)),((.335,.062,.575),(.346,.052,.642))]: L(a,b)
# --- limbs: rings of landmarks around each segment (wolf axis -> bone axis), thickness scaled
def seg(a,b,A,B,r,s,n=3,ends=True):
    a,b,A,B=map(lambda q:np.array(q,float),(a,b,A,B)); fa=F.frame(b-a,(1,0,0)); fb=F.frame(B-A,(1,0,0))
    for t in np.linspace(0,1,n):
        for k in range(4):
            u=np.array([0,np.cos(k*np.pi/2),np.sin(k*np.pi/2)])*r; L(tuple(a+(b-a)*t+fa@u),tuple(A+(B-A)*t+fb@(u*s)))
j=lambda n:J[n+'_l']
seg((.086,.098,.225),(.100,.097,.075),(.1715,.081,.235),(.183,.075,.082),.017,.95)
seg((.105,.099,.055),(.122,.101,.022),(.187,.074,.060),(.204,.072,.024),.016,.95,2)
L((.172,.102,.004),(.256,.071,.003)); L((.115,.10,0),(.198,.071,0)); L((.15,.130,.012),(.234,.0945,.010)); L((.15,.074,.012),(.234,.050,.010))
L((.062,.095,.272),(.150,.085,.288)); L((.13,.095,.30),(.215,.078,.300))
seg((-.375,.088,.145),(-.368,.092,.055),(-.243,.0755,.112),(-.238,.072,.050),.015,.95)
L((-.392,.085,.170),(-.2635,.0765,.137)); L((-.290,.115,.004),(-.187,.071,.003)); L((-.36,.10,0),(-.246,.071,0)); L((-.31,.130,.012),(-.206,.0945,.010)); L((-.31,.076,.012),(-.206,.050,.010))
seg((-.33,.092,.195),(-.25,.100,.26),(-.205,.080,.170),(-.150,.086,.222),.022,.95,2)
L((-.175,.09,.285),(-.095,.083,.262)); L((-.325,.09,.30),(-.232,.075,.300))
W=F.rbf_warp(V,src,dst,1e-6).astype('f4')
# drop the wolf's tail (cut behind the rump) by keeping it out of the field
fld=F.Field(W,T,.0008,8); lo=W.min(0)
def cut_tail(P,d):
    n=np.array([-.88,0,.47],'f4'); pl=((P-np.array([-.246,0,.450],'f4'))@n); return F.smax(d,pl,.010)
fld.edit((lo[0]-.01,-.06,.18),(-.19,.06,.56),lambda P,d:np.where((P[...,0]<-.285)|((P[...,2]>.35)&(np.abs(P[...,1])<.05)),cut_tail(P,d),d))
fld.edit((lo[0]-.01,-.06,.18),(-.272,.06,.50),lambda P,d:np.maximum(d,.004-(P[...,0]+.272)*0+0*d) )
tp=[(-.205,0,.440),J['tail_01'],J['tail_02'],J['tail_03'],(-.215,.010,.592),J['tail_04'],(-.137,.022,.566),(-.125,.034,.530)]
sp=F.spline(tp,40); rr=np.interp(np.linspace(0,1,40),[0,.15,.5,.85,1],[.024,.019,.0165,.012,.006])
fld.edit((-.31,-.05,.40),(-.09,.07,.63),lambda P,d:F.smin(d,F.polyline(P,sp,rr),.010))
# --- the head -------------------------------------------------------------------------------------------------
LM=dict(eye_r=.0108, eye=[], mouth=[(.400,.566),(.433,.5595),(.453,.5530),(.478,.5555),(.505,.5560),(.524,.5535),(.545,.553)], mouth_corner=.437)
mz=lambda x:np.interp(x,[p[0] for p in LM['mouth']],[p[1] for p in LM['mouth']])
def mouth(P,d):
    """a closed mouth: the slit climbs inward behind the upper lip, so nothing shows until the jaw drops; inside, room for tongue and teeth"""
    x,y,zz=P[...,0],np.abs(P[...,1]),P[...,2]; hw=np.interp(x,[.437,.45,.47,.50,.515,.530,.536],[.0190,.0175,.0155,.0130,.0105,.0070,.001])
    zc=mz(x)+.0032*np.clip(1-(y/np.maximum(hw+.004,1e-4))**2,0,1); m=np.abs(zz-zc); slit=np.maximum(m-.00045,LM['mouth_corner']-x)
    cav=(np.sqrt((y/np.maximum(hw,1e-4))**2+((zz-zc-.0006)/.0052)**2)-1)*.0052; cav=np.maximum(cav,np.maximum(.443-x,x-.518))
    return np.maximum(d,-np.minimum(slit,cav))
fld.edit((.42,-.05,.52),(.56,.05,.60),mouth)
def chin(P,d):
    """rounds the front of the lips: the sculpt's muzzle ended in a flat cut"""
    y,zz=P[...,1],P[...,2]; b=mz(P[...,0])-.0006
    up=F.smax(d,F.ellipsoid(P,(.480,0,.585),(.061,.0325,.045)),.004); up=d+(up-d)*np.clip((.5800-zz)/.007,0,1)*(P[...,0]>.485)
    lo=F.smax(d,F.ellipsoid(P,(.480,0,.5550),(.046,.0245,.0215)),.004); lo=d+(lo-d)*np.clip((P[...,0]-.482)/.012,0,1); return np.where(zz>b,up,lo)
fld.edit((.475,-.045,.520),(.565,.045,.585),chin)
def nose(P,d):
    y=np.abs(P[...,1]); Q=np.stack([P[...,0],y,P[...,2]],-1)
    d=F.smin(d,F.ellipsoid(Q,(.5420,.0,.5865),(.0098,.0128,.0098)),.004)                      # the leather: a firm button
    d=F.smin(d,F.ellipsoid(Q,(.5410,.0088,.5835),(.0075,.0062,.0075)),.003)                    # the wings
    n=F.capsule(Q,(.5540,.0056,.5862),(.5425,.0064,.5865),.0023,.0016); n=np.minimum(n,F.polyline(Q,[(.5495,.0064,.5838),(.5480,.0108,.5822),(.5435,.0143,.5835)],[.0011,.0010,.0007]))
    g=F.capsule(Q,(.5525,0,.5830),(.5365,0,.5600),.0007,.0006)
    return F.smax(F.smax(d,-n,.0016),-g,.0016)
fld.edit((.525,-.025,.555),(.565,.025,.605),nose)
def eyes(P,d):
    y=np.abs(P[...,1]); Q=np.stack([P[...,0],y,P[...,2]],-1); ax=np.array([.735,.660,.155]); ax/=np.linalg.norm(ax); R=LM['eye_r']; s0=np.array([.4585,.0352,.6170]); E=s0-ax*R*.90
    q=Q-E.astype('f4'); r=np.linalg.norm(q,axis=-1); right=np.cross((0,0,1),ax); right/=np.linalg.norm(right); up=np.cross(ax,right); tilt=np.radians(14); u0=right*np.cos(tilt)+up*np.sin(tilt); v0=-right*np.sin(tilt)+up*np.cos(tilt)   # right = toward the outer corner
    u,v,w=q@u0.astype('f4'),q@v0.astype('f4'),q@ax.astype('f4')
    d=F.smin(d,F.ellipsoid(Q,E,(R+.0012,)*3),.0085)
    a=np.clip(u/.0088,-1,1); hi=.0046*np.sqrt(np.maximum(0,1-np.abs(a)**2.0)); loh=.0042*np.sqrt(np.maximum(0,1-np.abs(a)**1.8)); alm=np.maximum(np.where(v>0,v-hi,-v-loh),np.abs(u)-.0088)
    alm=np.maximum(alm,-w+.002); hole=np.maximum(alm,-(r-(R-.0022)))                          # open almond down to behind the ball's surface
    d=F.smax(d,-hole,.0011)
    LM['eye']=[E.tolist(),ax.tolist(),u0.tolist(),v0.tolist()]; return d
fld.edit((.425,-.055,.590),(.480,.055,.645),eyes)
fld.smooth((.33,-.09,.60),(.42,.09,.74),2)
V2,T2=fld.mesh(); print('DATA high',len(V2),len(T2)); np.savez(os.path.join(C,'hound_s1.npz'),v=V2,f=T2); json.dump(LM,open(os.path.join(C,'hound_lm.json'),'w'))

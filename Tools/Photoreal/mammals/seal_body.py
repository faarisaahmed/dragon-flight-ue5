"""Grey seals (cow, bull) and the white-coat pup, sculpted from scratch as distance fields in a straight neutral pose (body axis = X, nose at +X, axis at z=0).
Proportions from the reference photographs. The poses (hauled out, head up, on the side ...) are bends of this body: see seal_coat.pose. seal_body.py -- cow bull pup"""
import sys,os,json,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import sdf as F
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C=os.path.join(ROOT,'Data/Photoreal/_cache/mammals')
K=dict(
 cow=dict(h=.0028,scale=1.,sec=[(-.77,.045,.045,0),(-.74,.070,.066,0),(-.66,.105,.095,0),(-.50,.180,.165,0),(-.30,.262,.240,-.005),(-.05,.312,.285,-.010),(.18,.318,.290,-.012),(.34,.290,.262,-.010),(.47,.232,.212,-.004),(.57,.178,.166,0),(.65,.140,.135,.005),(.71,.118,.115,.008),(.77,.080,.080,.008),(.80,.03,.03,.008)],
   head=(.735,.008),hs=1.,ml=1.,arch=.35,eye=.0185,fold=.0035,fore=(.40,.235,-.135),fl=1.,nose=1.),
 bull=dict(h=.0032,scale=1.,sec=[(-.95,.05,.05,0),(-.91,.082,.075,0),(-.82,.125,.112,0),(-.62,.220,.200,0),(-.36,.310,.285,-.005),(-.05,.360,.335,-.012),(.24,.375,.345,-.015),(.46,.352,.325,-.012),(.62,.298,.280,-.006),(.74,.232,.225,0),(.83,.178,.178,.006),(.90,.143,.143,.010),(.96,.095,.095,.010),(.99,.03,.03,.01)],
   head=(.925,.012),hs=1.16,ml=1.20,arch=1.,eye=.0190,fold=.0095,fore=(.50,.285,-.165),fl=1.22,nose=1.22),
 pup=dict(h=.0016,scale=1.,sec=[(-.42,.022,.022,0),(-.40,.034,.032,0),(-.355,.056,.052,0),(-.26,.105,.098,0),(-.13,.150,.140,-.004),(.02,.168,.156,-.006),(.13,.160,.148,-.006),(.22,.132,.125,-.002),(.29,.106,.102,0),(.35,.090,.088,.004),(.40,.074,.074,.006),(.43,.045,.045,.006),(.445,.015,.015,.006)],
   head=(.405,.006),hs=.72,ml=.74,arch=.0,eye=.0165,fold=.0,fore=(.185,.118,-.066),fl=.50,nose=.78))
def make(kind):
    k=K[kind]; s=np.array(k['sec']); h=k['h']; hs=k['hs']; H=np.array([k['head'][0],0,k['head'][1]]); ml=k['ml']; LM={}; x0,x1=s[0,0]-.26*k['fl']*1.05,H[0]+.26*hs*ml; wm=s[:,1].max()+.03
    g=F.Field.empty(h,8); f=lambda x,j:np.interp(x,s[:,0],s[:,j])
    xs=np.linspace(s[0,0],s[-1,0],400)
    from numpy import convolve; ker=np.hanning(71); ker/=ker.sum(); sm=lambda j:convolve(np.pad(f(xs,j),35,'edge'),ker,'valid'); W,Hh,Z=sm(1),sm(2),sm(3)
    def body(P,d):
        x,y,z=P[...,0],P[...,1],P[...,2]; w,hh,zc=np.interp(x,xs,W),np.interp(x,xs,Hh),np.interp(x,xs,Z); r=np.sqrt((y/w)**2+((z-zc)/hh)**2); e=(r-1)*np.minimum(w,hh); sl=np.interp(x,xs,np.gradient(W,xs)); e=e/np.sqrt(1+sl**2); return np.maximum(e,np.maximum(s[0,0]-x,x-s[-1,0]))
    g.edit((x0,-wm,-wm),(x1,wm,wm),body); hb=lambda a:(H+np.array(a)*hs)
    def head(P,d):
        Q=np.stack([P[...,0],np.abs(P[...,1]),P[...,2]],-1); e=lambda c,r,R=None:F.ellipsoid(Q,hb(c),np.array(r)*hs,R); m=(ml-1)*.10; o=F.smin(d,e((.0,0,.012),(.125,.104,.098)),.05*hs)
        o=F.smin(o,e((.050,.052,-.028),(.072,.052,.052)),.03*hs)                                                                            # jaw muscle
        o=F.smin(o,F.capsule(Q,hb((.05,0,.006)),hb((.125+m,0,-.008)),.074*hs,.052*hs),.030*hs)                                                 # muzzle core
        o=F.smin(o,e((.110+m,0,.022+.020*k['arch']),(.085+m*.8,.036,.036+.012*k['arch'])),.026*hs)                                             # bridge, arched in bulls
        o=F.smin(o,e((.146+m,.031,-.020),(.046,.037,.036)),.014*hs)                                                                              # whisker pads
        o=F.smin(o,e((.172+m,0,.006),(.026,.031,.029)),.013*hs)                                                                                  # nose
        o=F.smin(o,e((.108+m,0,-.050),(.066,.046,.030)),.012*hs)                                                                                 # chin
        o=F.smin(o,e((.066,.060,.054),(.030,.020,.018)),.022*hs)                                                                                 # brow
        t=np.clip((P[...,0]-(H[0]-.20*hs))/(.12*hs),0,1); return d+(o-d)*t*t*(3-2*t)
    g.edit((H[0]-.22*hs,-.19*hs,-.18*hs),(x1,.19*hs,.19*hs),head); m=(ml-1)*.10
    # eyes: big, dark, set to the front and upward
    R=k['eye']; fr=F.eye_frame(hb((.0835,.0700,.0335)),(.66,.70,.27),R,6,.86); LM['eye_r']=R; LM['eye']=[q.tolist() for q in fr]; a=R*.93; op=.80 if kind!='pup' else .92
    b0,b1=hb((.03,-.13,-.03)),hb((.16,.13,.09)); g.edit(b0,b1,lambda P,d:F.eye_op(P,d,fr,R,a,R*op,R*(op-.08),.0016,.012*hs,.0016))
    ns=k['nose']; nx=.197+m
    def nose(P,d):
        Q=np.stack([P[...,0],np.abs(P[...,1]),P[...,2]],-1); n=F.polyline(Q,[hb((nx-.001,.0165*ns,.018)),hb((nx+.001,.0125*ns,.007)),hb((nx-.004,.0085*ns,-.005))],[.0032*ns,.0042*ns,.0026*ns]); n=np.minimum(n,F.polyline(Q,[hb((nx-.020,.0150*ns,.013)),hb((nx,.0125*ns,.008))],[.0025*ns,.0035*ns]))
        o=F.smax(d,-n,.0035*hs); ph=F.polyline(Q,[hb((nx+.002,0,.004)),hb((nx-.004,0,-.014)),hb((nx-.012,0,-.034))],[.0012,.0018,.0018]); o=F.smax(o,-ph,.005*hs)
        return o
    g.edit(hb((nx-.05,-.045,-.05)),hb((nx+.03,.045,.045)),nose); mp=[(.075,-.030),(.100,-.0420),(.125+m,-.0465),(.155+m,-.0465),(.20+m,-.0440)]; mzp=[(float(H[0]+q*hs),float(H[2]+w*hs)) for q,w in mp]; LM['mouth']=mzp; LM['mouth_corner']=float(H[0]+.098*hs)
    def mouth(P,d): x=P[...,0]; mz=np.interp(x,[q[0] for q in mzp],[q[1] for q in mzp]); sl=np.maximum(np.maximum(np.abs(P[...,2]-mz)-.0009,LM['mouth_corner']-x),-(d+.007*hs)); return F.smax(d,-sl,.0040*hs)
    g.edit(hb((.05,-.10,-.08)),hb((.24,.10,.0)),mouth)
    # ear hole
    def ear(P,d): Q=np.stack([P[...,0],np.abs(P[...,1]),P[...,2]],-1); return F.smax(d,-F.capsule(Q,hb((-.018,.13,.036)),hb((-.010,.070,.034)),.0032*hs,.0028*hs),.004*hs)
    g.edit(hb((-.05,-.15,.0)),hb((.02,.15,.07)),ear)
    # fore flippers: arm stump, five webbed digits with long claws, trailing back along the flank
    A=np.array(k['fore']); u=k['fl']; LM['fore']=[]; LM['hind']=[]; wr=A+np.array([-.070,.062,-.050])*u; dig=[]
    for i in range(5): t=i/4; tip=wr+np.array([-.150+.075*t-.02*np.sin(t*3.1),.020+.055*t,-.052-.030*t])*u; root=wr+np.array([-.030+.045*t,-.004+.018*t,-.006-.016*t])*u; dig.append((root,tip)); LM['fore'].append([tip.tolist(),((tip-root)/np.linalg.norm(tip-root)).tolist()])
    def fore(P,d):
        Q=np.stack([P[...,0],np.abs(P[...,1]),P[...,2]],-1); o=F.capsule(Q,A+np.array([.02,-.05,.02])*u,wr,.078*u,.050*u); fl=None
        for i,(r,t) in enumerate(dig): c=F.capsule(Q,r,t,.0215*u,.0125*u); fl=c if fl is None else F.smin(fl,c,.016*u)
        web=None
        for i in range(4): c=F.capsule(Q,(dig[i][0]+dig[i+1][0])/2,(dig[i][1]+dig[i+1][1])/2*.86+(dig[i][0]+dig[i+1][0])/2*.14,.0165*u,.0070*u); web=c if web is None else np.minimum(web,c)
        fl=F.smin(fl,web,.010*u); return F.smin(d,F.smin(o,fl,.030*u),.045*u)
    lo=np.minimum(np.array([q[1] for q in dig]).min(0),A)-.06*u; hi=np.maximum(np.array([q[1] for q in dig]).max(0),A)+.10*u; g.edit((lo[0],-hi[1],lo[2]-.02),(hi[0]+.03,hi[1],hi[2]),fore)
    # hind flippers: two fans held together behind the short tail
    e0=np.array([s[0,0]+.05*u,0,0]); hd=[]
    for i in range(5): t=i/4; tip=e0+np.array([-(.225-.055*np.sin(np.pi*t)),.030+.125*t,.012-.030*t])*u; root=e0+np.array([-.045,.022+.036*t,.004-.010*t])*u; hd.append((root,tip)); LM['hind'].append([tip.tolist(),((tip-root)/np.linalg.norm(tip-root)).tolist()])
    def hind(P,d):
        Q=np.stack([P[...,0],np.abs(P[...,1]),P[...,2]],-1); o=F.capsule(Q,e0+np.array([.05,.030,0])*u,e0+np.array([-.05,.042,0])*u,.052*u,.036*u); fl=None
        for r,t in hd: c=F.capsule(Q,r,t,.0165*u,.0085*u); fl=c if fl is None else F.smin(fl,c,.010*u)
        web=None
        for i in range(4): c=F.capsule(Q,(hd[i][0]+hd[i+1][0])/2,(hd[i][1]+hd[i+1][1])/2*.84+(hd[i][0]+hd[i+1][0])/2*.16,.0140*u,.0052*u); web=c if web is None else np.minimum(web,c)
        fl=F.smin(fl,web,.009*u); tail=F.capsule(Q,e0+np.array([.02,0,.022])*u,e0+np.array([-.070,0,.030])*u,.026*u,.013*u); return F.smin(F.smin(F.smin(d,o,.045*u),fl,.022*u),tail,.012*u)
    g.edit((e0[0]-.27*u,-.20*u,-.08*u),(e0[0]+.13*u,.20*u,.09*u),hind)
    # fat rolls and folds of the neck and throat, slack skin
    if k['fold']:
        nx0,nx1=s[7,0]-.06,H[0]-.03
        def fold(P,d):
            x,y,z=P[...,0],P[...,1],P[...,2]; r=np.sqrt(y*y+z*z); low=np.clip(.45-z/np.maximum(r,1e-3)*.75,0,1); n=F.noise3(P,.16,3,2); w=np.clip((x-nx0+.05)/.10,0,1)*np.clip((nx1-x)/.07,0,1)*(.25+.75*low); ph=(x+.10*np.abs(y)+.030*n)/(.056*hs); t=ph-np.floor(ph); pr=np.minimum(t,1-t)*2; crease=1-np.clip(pr/.42,0,1); amp=k['fold']*w*(.6+.6*F.noise3(P,.09,5,2)); return d+amp*(crease**1.6)-amp*.35*np.sin(np.pi*t)
        g.edit((nx0-.05,-wm,-wm),(nx1+.02,wm,wm),fold)
    lump=(.004 if kind!='pup' else .002); g.edit((s[0,0],-wm,-wm),(H[0]-.05*hs,wm,wm),lambda P,d:d+lump*F.noise3(P,.15 if kind!='pup' else .08,8,2)); g.smooth((s[0,0]+.1,-wm,-wm),(H[0]-.10*hs,wm,wm),1)
    V,T=g.mesh(); print('DATA',kind,'high',len(V),len(T),V.min(0).round(3),V.max(0).round(3),flush=True); LM['head']=[*H.tolist(),hs,ml]; LM['nose_x']=float(H[0]+nx*hs); LM['sec']=k['sec']; LM['fl']=u; np.savez(os.path.join(C,kind+'_s1.npz'),v=V,f=T); json.dump(LM,open(os.path.join(C,kind+'_lm.json'),'w'))
    import bpy,studio as S,meshio_bl as MB; S.reset(); o=MB.to_obj(kind,V,T); MB.decimate(o,400000); bpy.ops.export_scene.gltf(filepath=os.path.join(C,kind+'_s1.glb'),export_format='GLB')
if __name__=='__main__':
    for kd in sys.argv[sys.argv.index('--')+1:]: make(kd)

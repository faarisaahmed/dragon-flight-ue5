"""One sheep, three sizes: joints, trunk sections and head placement shared by the sculpt, the coat and the rig. Bones are named like the elkhound's."""
import numpy as np
BASE=dict( # ewe, metres; left side
 pelvis=(-.20,0,.50),spine_01=(-.08,0,.505),spine_02=(.06,0,.50),chest=(.18,0,.495),neck_01=(.27,0,.51),neck_02=(.355,0,.59),head=(.425,0,.675),head_t=(.60,0,.56),jaw=(.455,0,.615),jaw_t=(.575,0,.545),tail_01=(-.30,0,.50),tail_02=(-.345,0,.44),tail_t=(-.352,0,.36),
 scapula=(.17,.06,.53),upperarm=(.245,.085,.405),forearm=(.165,.088,.335),hand=(.185,.082,.185),toe_f=(.187,.082,.068),toe_f_t=(.225,.082,.012),thigh=(-.225,.07,.46),shin=(-.150,.095,.362),foot=(-.281,.085,.213),toe_h=(-.262,.085,.068),toe_h_t=(-.225,.085,.012))
SEC=np.array([(-.36,.05,.07,.46),(-.32,.10,.12,.455),(-.22,.145,.155,.445),(-.08,.165,.175,.430),(.06,.168,.180,.425),(.18,.150,.175,.435),(.26,.115,.15,.455),(.31,.07,.10,.475)])
P=dict(ewe=dict(s=1.,head=1.10,trunk=1.,leg=1.,muz=1.,wool=.095),ram=dict(s=1.13,head=1.10,trunk=1.0,leg=.98,muz=1.,wool=.050),lamb=dict(s=.56,head=1.32,trunk=.74,leg=1.18,muz=.80,wool=.021))
DOWN=None # degrees the head turns nose-down when the animal is sculpted with its mouth in the grass (sheep_make --graze); a thick woolly neck cannot be skinned through that angle
def down(on): global DOWN; DOWN=dict(ewe=30,ram=30,lamb=34) if on else None
def tip(v,a): a=np.radians(a); v=np.asarray(v,float); return np.stack([v[...,0]*np.cos(a)+v[...,2]*np.sin(a),v[...,1],-v[...,0]*np.sin(a)+v[...,2]*np.cos(a)],-1)
def J(kind):
    o=J0(kind)
    if not DOWN: return o
    p=P[kind]; s=p['s']; a=DOWN[kind]; h=o['head'].copy(); L=dict(ewe=.158,ram=.172,lamb=.076)[kind]; t=np.radians((38 if kind!='lamb' else 32)+a); off=tip(np.array([.050,0,-.027])*s*p['head']/1.10,a)
    n1=o['neck_01']+np.array([.004,0,-.030])*s; hd=np.array([n1[0]+.185*s,0,L*np.sin(t)+.034*s*p['head']/1.10*np.cos(t)-off[2]+.004]); n2=n1*.50+hd*.50+np.array([.004,0,.022])*s
    for n in ('head_t','jaw','jaw_t'): o[n]=hd+tip(o[n]-h,a)
    o['neck_01'],o['neck_02'],o['head']=n1,n2,hd; return o
def J0(kind):
    """joints of one kind: legs keep their place under the trunk, the trunk shrinks about its axis"""
    p=P[kind]; k=p['leg']; o={}
    for n,v in BASE.items():
        v=np.array(v,float); 
        if n.startswith(('upperarm','forearm','hand','toe','shin','foot','thigh','scapula')): v[2]*=1+(k-1)*.9
        else: v[2]=v[2]+.44*(k-1)*.9
        v[1]*=.55+.45*p['trunk']; o[n]=v*p['s']
    # the head keeps its attachment but is bigger or smaller
    h=o['head']; f=p['head']/1.10*(p['s']/1. if False else 1.)
    for n in ('head_t','jaw','jaw_t'): o[n]=h+(o[n]-h)*f
    return o
def sections(kind):
    p=P[kind]; a=SEC.copy(); a[:,1]*=p['trunk']; a[:,2]*=p['trunk']**.9; a[:,3]+=.44*(p['leg']-1)*.9+(1-p['trunk'])*.045; a*=p['s']; return a
def head_xf(kind):
    """scan head frame -> world: scale, rotation (nose down), origin"""
    p=P[kind]; j=J(kind); s=p['head']*p['s']; g=DOWN[kind] if DOWN else 0; t=np.radians((38 if kind!='lamb' else 32)+g); R=np.array([[np.cos(t),0,np.sin(t)],[0,1,0],[-np.sin(t),0,np.cos(t)]]); o=j['head']+tip(np.array([.050,0,-.027])*p['s']*p['head']/1.10,g); return s,R,o
def H(kind,q):
    s,R,o=head_xf(kind); q=np.array(q,float); k=P[kind]['muz']; 
    if k!=1: q=q.copy(); q[...,0]=np.where(q[...,0]>0,q[...,0]*k,q[...,0])
    return o+(q*s)@R.T
def Hinv(kind,p):
    s,R,o=head_xf(kind); q=((p-o)@R)/s; k=P[kind]['muz']; 
    if k!=1: q=q.copy(); q[...,0]=np.where(q[...,0]>0,q[...,0]/k,q[...,0])
    return q
def horn_curve(n=70):
    """centre line and radius of the ram's left horn in the head frame, read off the scan"""
    import sdf_np as F
    p=np.array([(-.062,.030,.478),(-.082,.044,.522),(-.125,.078,.562),(-.178,.122,.545),(-.205,.155,.490),(-.205,.172,.420),(-.176,.170,.352),(-.125,.146,.318),(-.075,.120,.322),(-.044,.112,.352),(-.036,.124,.376)])-np.array([-.052,0,.428]); a=np.radians(26); q=np.stack([p[:,0]*np.cos(a)-p[:,2]*np.sin(a),p[:,1],p[:,0]*np.sin(a)+p[:,2]*np.cos(a)],1); q=q[0]+(q-q[0])*np.array([.88,.92,.84]); r=np.array([.0285,.0290,.0280,.0262,.0240,.0215,.0185,.0150,.0110,.0070,.0020]); return F.spline(q,n),np.interp(np.linspace(0,10,n),np.arange(11),r)
def bones(kind):
    j=J(kind); B=[('root',(0,0,0),(0,0,.1*P[kind]['s']),None),('pelvis',j['pelvis'],j['spine_01'],'root'),('spine_01',j['spine_01'],j['spine_02'],'pelvis'),('spine_02',j['spine_02'],j['chest'],'spine_01'),('chest',j['chest'],j['neck_01'],'spine_02'),('neck_01',j['neck_01'],j['neck_02'],'chest'),('neck_02',j['neck_02'],j['head'],'neck_01'),('head',j['head'],j['head_t'],'neck_02'),('jaw',j['jaw'],j['jaw_t'],'head'),('tail_01',j['tail_01'],j['tail_02'],'pelvis'),('tail_02',j['tail_02'],j['tail_t'],'tail_01')]
    eb,et=H(kind,(-.060,.050,.016)),H(kind,(-.092,.136,-.014))
    for s,g in (('l',1),('r',-1)):
        m=lambda v:np.array(v)*[1,g,1]; n=lambda a:a+'_'+s
        B+=[(n('ear'),m(eb),m(et),'head'),(n('scapula'),m(j['scapula']),m(j['upperarm']),'chest'),(n('upperarm'),m(j['upperarm']),m(j['forearm']),n('scapula')),(n('forearm'),m(j['forearm']),m(j['hand']),n('upperarm')),(n('hand'),m(j['hand']),m(j['toe_f']),n('forearm')),(n('toe_f'),m(j['toe_f']),m(j['toe_f_t']),n('hand')),
            (n('thigh'),m(j['thigh']),m(j['shin']),'pelvis'),(n('shin'),m(j['shin']),m(j['foot']),n('thigh')),(n('foot'),m(j['foot']),m(j['toe_h']),n('shin')),(n('toe_h'),m(j['toe_h']),m(j['toe_h_t']),n('foot'))]
    return [(a,np.array(b,float),np.array(c,float),d) for a,b,c,d in B]

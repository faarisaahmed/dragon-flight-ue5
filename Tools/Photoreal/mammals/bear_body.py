"""The white bear's body: grizzly sculpt by Pat Crandley (CC-BY 4.0) warped by landmarks to polar-bear proportions (no hump, high rump, long neck, long straight-nosed head,
small ears, big paws), then re-sculpted as a distance field: nose, eyelids, lips, toes. -> cache/bear_s1.npz, bear_lm.json"""
import sys,os,json,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import sdf as F
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C=os.path.join(ROOT,'Data/Photoreal/_cache/mammals')
z=np.load(os.path.join(C,'bear0.npz')); V,T=z['v'].astype(float),z['f']; src=[];dst=[]
def L(a,b):
    src.append(a); dst.append(b)
    if a[1]!=0: src.append((a[0],-a[1],a[2])); dst.append((b[0],-b[1],b[2]))
for (x,zz),(X,Z) in [((-.60,1.155),(-.38,1.31)),((-.2,1.16),(-.02,1.245)),((.0,1.24),(.14,1.235)),((.18,1.30),(.32,1.245)),((.40,1.24),(.60,1.15)),((.58,1.19),(.86,1.055)),((.76,1.15),(1.02,1.005)),((.85,1.08),(1.10,.955)),((.90,1.03),(1.155,.918)),
  ((.94,.96),(1.205,.876)),((1.0,.895),(1.29,.818)),((1.03,.865),(1.345,.783)),((1.045,.84),(1.372,.750)),((1.0,.79),(1.345,.705)),((.965,.75),(1.300,.680)),((.90,.785),(1.20,.700)),((.75,.785),(1.05,.725)),((.6,.765),(.88,.755)),((.5,.66),(.72,.71)),((.35,.53),(.55,.61)),
  ((.0,.40),(.2,.52)),((-.3,.375),(-.06,.515)),((-.5,.365),(-.24,.54)),((-1.0,.80),(-.83,.98)),((-.9,1.0),(-.72,1.16)),((-1.02,.64),(-.855,.85)),((-.9,.47),(-.74,.66))]: L((x,0,zz),(X,0,Z))
for a,b in [((-.6,.50,.6),(-.38,.365,.85)),((-.75,.42,.85),(-.55,.30,1.02)),((-.6,.30,1.08),(-.38,.22,1.25)),((-.1,.375,.75),(.10,.345,.86)),((-.1,.25,1.08),(.10,.205,1.17)),((.15,.44,.80),(.34,.330,.90)),((.20,.25,1.17),(.36,.19,1.16)),((.55,.21,.95),(.80,.185,.90)),((.70,.205,.93),(1.0,.148,.865)),((.80,.17,1.0),(1.08,.118,.885)),
  ((.875,.095,.995),(1.142,.068,.892)),((.95,.075,.87),(1.235,.058,.795)),((1.01,.055,.82),(1.335,.045,.735)),((.68,.17,1.205),(.968,.132,1.040)),((.66,.205,1.15),(.955,.153,.998)),((.685,.12,1.10),(.985,.100,.975)),((.62,.15,1.13),(.920,.112,.995))]: L(a,b)
sg=lambda *a:F.seg_marks(L,*a)
sg((.13,.31,.45),(.16,.30,.16),(.40,.225,.52),(.47,.225,.17),.09,.98); sg((-.60,.41,.33),(-.65,.42,.15),(-.38,.250,.36),(-.46,.245,.17),.10,.94)
for a,b in [((.40,.27,.03),(.72,.225,.03)),((.10,.29,.02),(.40,.225,.02)),((.25,.385,.04),(.58,.325,.04)),((.25,.21,.04),(.58,.130,.04)),((-.73,.42,.02),(-.55,.245,.02)),((-.36,.42,.03),(-.13,.245,.03)),((-.5,.49,.04),(-.32,.335,.04)),((-.5,.33,.04),(-.32,.150,.04)),((-.45,.42,.55),(-.20,.275,.66))]: L(a,b)
W=F.rbf_warp(V,src,dst,1e-6).astype('f4'); fld=F.Field(W,T,.0024,8); print('DATA warped',W.min(0),W.max(0),flush=True); LM={}
def fill_nose(P,d):       # bury the sculpt's nostrils under a new muzzle end
    Q=np.stack([P[...,0],np.abs(P[...,1]),P[...,2]],-1); d=F.smin(d,F.ellipsoid(Q,(1.312,0,.750),(.056,.048,.044)),.014); d=F.smin(d,F.ellipsoid(Q,(1.300,.020,.725),(.050,.028,.036)),.012); d=F.smin(d,F.capsule(Q,(1.13,0,.722),(1.300,0,.704),.052,.027),.022); return F.smin(d,F.capsule(Q,(1.06,.055,.765),(1.225,.028,.712),.052,.026),.030)
fld.edit((1.02,-.13,.63),(1.40,.13,.83),fill_nose)
NC=(1.352,0,.762); fld.edit((1.30,-.06,.69),(1.41,.06,.82),lambda P,d:F.nose_op(P,d,NC,2.55,18)); LM['nose']=[*NC,2.55,18]
mz=[(1.10,.762),(1.16,.738),(1.20,.726),(1.24,.721),(1.28,.717),(1.33,.713),(1.38,.713)]; LM['mouth']=mz; LM['mouth_corner']=1.165
def mouth(P,d):
    x,y,zz=P[...,0],P[...,1],P[...,2]; m=np.interp(x,[p[0] for p in mz],[p[1] for p in mz]); s=np.maximum(np.maximum(np.abs(zz-m)-.0010,LM['mouth_corner']-x),-(d+.008)); return F.smax(d,-s,.0045)
fld.edit((1.12,-.09,.66),(1.40,.09,.78),mouth)
R=.0130; fr=F.eye_frame((1.150,.0655,.8905),(.60,.76,.22),R,12); LM['eye_r']=R; LM['eye']=[q.tolist() for q in fr]
fld.edit((1.08,-.115,.83),(1.21,.115,.95),lambda P,d:F.eye_op(P,d,fr,R,.0135,.0088,.0080,.0018,.013,.0016,.005))
def toes(P,d):
    y=np.abs(P[...,1]); Q=np.stack([P[...,0],y,P[...,2]],-1); out=d; LM['claws']=[]
    for cx,cy in ((.655,.2275),(-.195,.2425)):
        for i in range(5):
            a=(i-2)/2; ty=cy+a*.080; tx=cx+.058*(1-a*a*.55)+(.008 if cx>0 else 0); out=F.smin(out,F.capsule(Q,(tx-.055,cy+a*.058,.050),(tx,ty,.032),.026,.022),.012); LM['claws'].append([tx,ty,.034,a])
        for i in range(4): a=(i-1.5)/2; ty=cy+a*.080; tx=cx+.068; g=F.capsule(Q,(tx-.075,cy+a*.060,.075),(tx+.01,ty,.030),.006,.009); out=F.smax(out,-g,.012)
    return np.where(P[...,2]<.12,out,d)
fld.edit((-.30,-.36,.0),(.80,.36,.12),toes)
fld.smooth((.55,-.4,.45),(1.12,.4,1.2),2,lambda P:np.clip((1.08-P[...,0])/.08,0,1)[...]); V2,T2=fld.mesh(); V2[:,2]-=np.percentile(V2[:,2],.02); print('DATA high',len(V2),len(T2),V2.min(0),V2.max(0)); np.savez(os.path.join(C,'bear_s1.npz'),v=V2,f=T2); json.dump(LM,open(os.path.join(C,'bear_lm.json'),'w'))
import bpy,studio as S,meshio_bl as MB
S.reset(); o=MB.to_obj('b',V2,T2); MB.decimate(o,400000); bpy.ops.export_scene.gltf(filepath=os.path.join(C,'bear_s1.glb'),export_format='GLB')

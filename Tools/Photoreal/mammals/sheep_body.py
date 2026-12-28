"""Sheep (ewe, ram, lamb): body, legs and hooves sculpted as distance fields round the rig, head from the mouflon scan (see sheep_head.py), ears, horns, lock-lumpy fleece. sheep_body.py -- ewe ram lamb"""
import sys,os,json,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import sdf as F, sheep_rig as R
C=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))),'Data/Photoreal/_cache/mammals')
def make(kind):
    p=R.P[kind]; s=p['s']; j=R.J(kind); LM={}; h=.0017*max(s,.62) if kind!='ram' else .0019; z=np.load(os.path.join(C,'shead.npz')); hv=R.H(kind,z['v'].astype('f8')); g=F.Field(hv,z['f'],h,10); hs=R.head_xf(kind)[0]; H=lambda *q:R.H(kind,q); RR=R.head_xf(kind)[1]; a=R.sections(kind); q3=lambda P:np.stack([P[...,0],np.abs(P[...,1]),P[...,2]],-1)
    # eye: sideways, amber, slotted
    Re=.0148*hs; fr=F.eye_frame(H(-.0205,.0655,.0205),RR@np.array([.42,.88,.20]),Re,4,.86); LM['eye_r']=Re; LM['eye']=[q.tolist() for q in fr]; c=H(-.02,0,.02); w=.10*hs; g.edit(c-[w*.5,w*1.1,w*.5],c+[w*.5,w*1.1,w*.5],lambda P,d:F.eye_op(P,d,fr,Re,Re*.86,Re*.52,Re*.42,.0010*hs,.010*hs,.0011*hs,.003*hs))
    xs=np.linspace(a[0,0],a[-1,0],200); ker=np.hanning(31); ker/=ker.sum(); sm=lambda k:np.convolve(np.pad(np.interp(xs,a[:,0],a[:,k]),15,'edge'),ker,'valid'); W,HH,Z=sm(1),sm(2),sm(3); wm=a[:,1].max()+.03; k=p['trunk']
    def trunk(P,d):
        x,y,zz=P[...,0],P[...,1],P[...,2]; ww,hh,zc=np.interp(x,xs,W),np.interp(x,xs,HH),np.interp(x,xs,Z); e=(np.sqrt((y/ww)**2+((zz-zc)/hh)**2)-1)*np.minimum(ww,hh)*.92; e=np.maximum(e,np.maximum(a[0,0]-x,x-a[-1,0])); Q=q3(P)
        n=F.capsule(Q,j['neck_01']+np.array([-.04,0,-.01])*s,j['neck_02'],.118*s*k,.098*s*k); n=F.smin(n,F.capsule(Q,j['neck_02'],j['head']+np.array([-.012,0,-.020])*s,.098*s*k,.066*s*p['head']/1.1*max(k,.8)),.03*s); e=F.smin(e,n,.05*s); t=F.polyline(P,[j['tail_01']+np.array([.02,0,0])*s,j['tail_02'],j['tail_t']],[.034*s*k,.030*s*k,.014*s*k]); return F.smin(d,F.smin(e,t,.02*s),.012*s)
    g.edit((a[0,0]-.08*s,-wm,min(j['tail_t'][2]-.04*s,(a[:,3]-a[:,2]).min()-.03*s)),(j['head'][0]+.09*s,wm,j['head'][2]+.10*s),trunk)
    def legs(P,d):
        Q=q3(P); c=lambda A,B,ra,rb:F.capsule(Q,A,B,ra*s,rb*s); o=c(j['upperarm']+np.array([-.02,-.012,.03])*s,j['forearm'],.066*k,.046*k); f=c(j['forearm'],j['hand']+np.array([-.001,0,.02])*s,.036,.0195); f=F.smin(f,c(j['hand'],j['hand']+np.array([.003,0,-.004])*s,.0208,.0195),.010*s); f=F.smin(f,c(j['hand']+np.array([.001,0,-.015])*s,j['toe_f']+np.array([0,0,.016])*s,.0148,.0142),.012*s); f=F.smin(f,c(j['toe_f']+np.array([0,.004,.003])*s,j['toe_f']+np.array([0,-.004,.003])*s,.0172,.0172),.010*s); o=F.smin(o,f,.028*s)
        t=c(j['thigh']+np.array([.0,.004,-.02])*s,j['shin'],.088*k,.054*k); u=c(j['shin'],j['foot']+np.array([.012,0,.010])*s,.046,.0205); u=F.smin(u,c(j['foot']+np.array([-.012,0,.012])*s,j['foot']+np.array([.0,0,-.01])*s,.0165,.0185),.010*s); u=F.smin(u,c(j['foot']+np.array([.002,0,-.02])*s,j['toe_h']+np.array([-.002,0,.016])*s,.0162,.0145),.012*s); u=F.smin(u,c(j['toe_h']+np.array([0,.004,.003])*s,j['toe_h']+np.array([0,-.004,.003])*s,.0175,.0175),.010*s); u=F.smin(u,F.capsule(Q,j['foot']+np.array([-.024,0,.018])*s,j['shin']*.62+j['foot']*.38+np.array([-.022,0,.0])*s,.0085*s,.012*s),.016*s); t=F.smin(t,u,.030*s); b=F.smin(o,t,.03*s)
        for T,E in ((j['toe_f'],j['toe_f_t']),(j['toe_h'],j['toe_h_t'])):
            for y in (-1,1):
                y=y*.0118*s; A=T+np.array([.006*s,y*.7,-.012*s]); M=np.array([E[0]-.012*s,E[1]+y,.034*s]); b=F.smin(b,F.capsule(Q,A,M,.0140*s,.0125*s),.007*s); hf=F.capsule(Q,np.array([M[0]-.006*s,M[1],.018*s]),np.array([E[0]+.012*s,E[1]+y*1.0,.004*s]),.0150*s,.0085*s); hf=np.maximum(hf,F.capsule(Q,np.array([M[0]-.016*s,M[1],.0]),np.array([E[0]+.012*s,E[1]+y,.0]),.0115*s,.0100*s)*0-9); b=F.smin(b,hf,.0025*s); b=F.smin(b,F.capsule(Q,T+np.array([-.013*s,y*1.0,-.010*s]),T+np.array([-.016*s,y*1.15,-.018*s]),.0058*s,.0045*s),.003*s)
            cl=np.maximum(np.maximum(np.abs(Q[...,1]-E[1])-.0011*s,(E[0]-.030*s)-Q[...,0]),Q[...,2]-.040*s); b=F.smax(b,-cl,.0028*s)
        return np.maximum(F.smin(d,b,.030*s),-P[...,2])
    g.edit((a[0,0]-.02*s,-wm,-.01),(j['upperarm'][0]+.10*s,wm,j['thigh'][2]+.05*s),legs)
    # fleece: rounded lumps where locks gather
    amp=dict(ewe=.0055,ram=.0065,lamb=.0022)[kind]; sc=dict(ewe=.040,ram=.030,lamb=.016)[kind]
    def lumps(P,d):
        hq=R.Hinv(kind,P.reshape(-1,3)).reshape(P.shape); w=np.clip((-.045-hq[...,0])/.03,0,1)*np.clip((P[...,2]-j['forearm'][2]*.86)/(.06*s),0,1); return d-amp*w*1.3*F.noise3(P,sc,4,2)
    g.edit((a[0,0]-.08*s,-wm-.02,j['shin'][2]*.7),(j['head'][0]+.05*s,wm+.02,j['head'][2]+.12*s),lumps)
    # ears
    eb,et=np.array([-.060,.048,.016]),np.array([-.092,.136,-.014]) if kind!='lamb' else np.array([-.092,.136,-.024]); u=et-eb; L=np.linalg.norm(u); u=u/L; n=np.array([.80,.10,-.35]); n-=u*(n@u); n/=np.linalg.norm(n); v=np.cross(n,u); Re_=np.stack([RR@u,RR@v,RR@n],1); ce=R.H(kind,(eb+et)/2); LM['ear']=[R.H(kind,eb).tolist(),R.H(kind,et).tolist(),(RR@n).tolist()]
    def ears(P,d):
        Q=q3(P); m=(Q-ce)@Re_/hs; x=m[...,0]/(L*.56); tp=np.sqrt(np.clip(1-x*x,0,1))*np.where(x>0,1-.28*x,1); o=F.ellipsoid(m,(0,0,0),(L*.56,.0235,.0068)); i=F.ellipsoid(m,(.004,0,.0072),(L*.50,.0175,.0085)); return F.smin(d,F.smax(o,-i,.0022)*hs,.007*hs)
    lo=np.minimum(R.H(kind,eb),R.H(kind,et))-.035*hs; hi=np.maximum(R.H(kind,eb),R.H(kind,et))+.035*hs; g.edit((lo[0],lo[1],lo[2]),hi,ears); g.edit((lo[0],-hi[1],lo[2]),(hi[0],-lo[1],hi[2]),ears)
    if kind=='ram':
        cu,rr=R.horn_curve(80); cw=R.H(kind,cu); rw=rr*hs; LM['horn']=[cw.tolist(),rw.tolist()]; arc=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(cw,axis=0),axis=1))])
        def horn(P,d):
            Q=q3(P); best=np.full(P.shape[:-1],9.,'f4'); al=np.zeros(P.shape[:-1],'f4')
            for i in range(len(cw)-1):
                A,B=cw[i].astype('f4'),cw[i+1].astype('f4'); ab=B-A; t=np.clip(((Q-A)@ab)/(ab@ab),0,1); e=np.sqrt(((Q-A-t[...,None]*ab)**2).sum(-1))-(rw[i]+(rw[i+1]-rw[i])*t); m=e<best; best=np.where(m,e,best); al=np.where(m,arc[i]+(arc[i+1]-arc[i])*t,al)
            f=al/arc[-1]; ph=al/(.0125*(1-.45*f))+.35*F.noise3(Q,.02,3,1); t=ph-np.floor(ph); rid=(1-np.abs(2*t-1)**1.5); best=best-.0026*rid*np.clip((.80-f)/.3,0,1)-.0010*F.noise3(Q,.007,6,2); return F.smin(d,best,.0035)
        lo,hi=cw.min(0)-.05,cw.max(0)+.05; g.edit((lo[0],max(lo[1],.0),lo[2]),hi,horn); g.edit((lo[0],-hi[1],lo[2]),(hi[0],0,hi[2]),horn)
    V,T=g.mesh(); LM['nose']=R.H(kind,(.130,0,.004)).tolist(); print('DATA',kind,'high',len(V),len(T),V.min(0).round(3),V.max(0).round(3),flush=True); np.savez(os.path.join(C,kind+'_s1.npz'),v=V,f=T); json.dump(LM,open(os.path.join(C,kind+'_lm.json'),'w'))
    import bpy,studio as S,meshio_bl as MB; S.reset(); o=MB.to_obj(kind,V,T); MB.decimate(o,350000); bpy.ops.export_scene.gltf(filepath=os.path.join(C,kind+'_s1.glb'),export_format='GLB')
if __name__=='__main__':
    for kd in sys.argv[sys.argv.index('--')+1:]: make(kd)

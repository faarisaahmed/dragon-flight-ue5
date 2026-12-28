"""Assembles the elkhound: skin + fur cards + eyes, teeth, tongue, whiskers, claws on the game's own 33-bone skeleton -> SK_Elkhound_LOD0/1/2.fbx.
Slots: elkhound_outfit (opaque: skin, eyes, mouth, claws) and elkhound_hair (alpha-masked, two-sided cards)."""
import sys,os,json,math,runpy,numpy as np,bpy
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import studio as S, meshio_bl as MB, parts as PT, hound_coat as H, fur
from mathutils import Vector
from mathutils.bvhtree import BVHTree
ROOT=H.ROOT; C=os.path.join(ROOT,'Data/Photoreal/_cache/mammals'); OUT=os.path.join(ROOT,'Data/Photoreal/Animals'); rng=np.random.default_rng(11)
z=np.load(os.path.join(C,'hound_low.npz')); V0,F0,UV0=z['v'].astype('f8'),z['f'],z['uv']; LM=json.load(open(os.path.join(C,'hound_lm.json')))
S.reset()
def mat(name,pre,alpha=False):
    m=bpy.data.materials.new(name); m.use_nodes=True; nt=m.node_tree; b=nt.nodes['Principled BSDF']; I={}
    for k,cs in (('BaseColor','sRGB'),('Normal','Non-Color'),('ORM','Non-Color')):
        t=nt.nodes.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(os.path.join(OUT,f'{pre}_{k}.png'),check_existing=True); t.image.colorspace_settings.name=cs; I[k]=t
    nt.links.new(I['BaseColor'].outputs[0],b.inputs['Base Color']); nm=nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(I['Normal'].outputs[0],nm.inputs['Color']); nt.links.new(nm.outputs[0],b.inputs['Normal']); b.inputs['Roughness'].default_value=.62 if alpha else .7
    if alpha: nt.links.new(I['BaseColor'].outputs[1],b.inputs['Alpha'])
    else: nt.links.new(I['ORM'].outputs[0],b.inputs['Roughness'])      # FBX has no ORM slot: the roughness texture is read from here by the studio only
    return m
def skin_lod(tris):
    o=MB.to_obj('s',V0,F0); me=o.data; u=me.uv_layers.new(name='UVMap'); u.data.foreach_set('uv',UV0.astype('f4').ravel())
    if tris<len(F0): MB.decimate(o,tris)
    me=o.data; me.calc_loop_triangles(); v,f=MB.arrays(o); lt=np.empty(len(me.loop_triangles)*3,'i4'); me.loop_triangles.foreach_get('loops',lt); uv=np.empty(len(me.loops)*2,'f4'); me.uv_layers[0].data.foreach_get('uv',uv); bpy.data.objects.remove(o); return v.astype('f8'),f,uv.reshape(-1,2)[lt].reshape(-1,3,2)
# ---- parts: (v,n,f,uv, bone)
def parts(lod):
    P=[]; E,ax,u0,v0=[np.array(q) for q in LM['eye']]; seg=(26,9) if lod==0 else (14,5) if lod==1 else (8,3)
    for sg in (1,-1):
        m=np.array([1,sg,1]); P.append((PT.eyeball(E*m,ax*m,(0,0,1),LM['eye_r'],PT.PATCH['eye'],*seg),'head'))
        if lod<2:
            mz=lambda x:np.interp(x,[p[0] for p in LM['mouth']],[p[1] for p in LM['mouth']])
            def T(x,y,dz,L,r,lean=0,b='head',sg=sg):
                x-=.0135; P.append((PT.tube([(x,sg*y,mz(x)+.0032+dz),(x+lean*.6,sg*y,mz(x)+.0032+dz+L*.6),(x+lean,sg*(y+.0004),mz(x)+.0032+dz+L)],[r,r*.72,r*.12],PT.PATCH['tooth'],6 if lod==0 else 4),b))
            T(.5145,.0092,.0045,-.0092,.0021,-.0015); T(.5185,.0078,-.0050,.0082,.0019,-.0010,'jaw')                               # canines
            if lod==0:
                for i,y in enumerate((.0013,.0036,.0058)): T(.5262-.0011*i,y,.0040,-.0036,.0013); T(.5238-.0010*i,y*.9,-.0045,.0034,.0011,0,'jaw')
                for i,x in enumerate((.505,.497,.488,.477,.466)): T(x,.0108+.0006*i,.0042,-.0040-.0006*i,.0022+.0004*i); T(x+.004,.0098+.0006*i,-.0046,.0036+.0005*i,.0021+.0004*i,0,'jaw')
    if lod<2:
        x=np.array([.448,.463,.480,.495,.506]); zt=np.interp(x,[p[0] for p in LM['mouth']],[p[1] for p in LM['mouth']])+.0002; P.append((PT.tube(np.stack([x,x*0,zt],1),[.0088,.0095,.0090,.0078,.0040],PT.PATCH['tongue'],10,squash=.26),'jaw'))
    # claws: four curved nails on every paw (toe spread measured on the sculpt)
    if lod<2:
        for sg in (1,-1):
            for toe,b in ((np.array([.2475,.0715]),'toe_f_'),(np.array([-.1965,.0715]),'toe_h_')):
                for dx,dy in ((-.012,-.0205),(.0015,-.0072),(.0015,.0072),(-.012,.0205)):
                    p=np.array([toe[0]+dx,sg*(toe[1]+dy),.0135]); d=np.array([1,sg*dy*8,0]); d/=np.linalg.norm(d); P.append((PT.tube([p-d*.004,p+d*.003+[0,0,-.0015],p+d*.0085+[0,0,-.0058],p+d*.0115+[0,0,-.0115]],[.0026,.0025,.0017,.0004],PT.PATCH['horn'],6 if lod==0 else 4,squash=1.3),b+('l' if sg>0 else 'r')))
    if lod==0:
        r2=np.random.default_rng(3)
        for sg in (1,-1):
            for i in range(15): x=.527-.028*(i%5)/4-.004*r2.random(); zz=.576-.0045*(i//5)+.002*r2.random(); y=np.interp(x,[.49,.51,.53],[.0265,.0245,.0195]); P.append((PT.whisker((x,sg*(y-.001),zz),(-.35-.12*(i%5),sg*1.,-.12-.12*(i//5)),r2.uniform(.028,.052),.00055,PT.PATCH['black'],.35),'head'))
            for i in range(3): P.append((PT.whisker((.449,sg*(.030+.002*i),.6335),(.35,sg*.5,.8),.022,.0004,PT.PATCH['black'],.5),'head'))
    return P
def groom(bvh,v,f,vn,budget,lod):
    fc=v[f].mean(1); fnn=fur.nrm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]])); D,L,li=H.fields(fc,fnn); y=np.abs(fc[:,1]); mzc=np.interp(fc[:,0],[p[0] for p in LM['mouth']],[p[1] for p in LM['mouth']])
    hw=np.interp(fc[:,0],[.437,.45,.47,.50,.515,.530,.536],[.0190,.0175,.0155,.0130,.0105,.0070,.001]); inside=(fc[:,0]>.438)&(fc[:,0]<.533)&(y<hw+.001)&(np.abs(fc[:,2]-mzc-.002)<.0075); no=np.maximum(H.bare(fc)>.25,inside)|((fc[:,2]<.012)&(fnn[:,2]<-.35))|((np.abs(fc[:,2]-mzc)<.0016)&(fc[:,0]>.44))
    cov=np.interp(L,[.005,.012,.03,.06],[3.2,3.4,5.0,6.0]); cov=np.where(fc[:,2]>.55,cov*1.1,cov); wd=np.interp(L,[.005,.012,.03,.06],[.0062,.0105,.0150,.0195])
    on=H.tail_param(fc)[0]; cov=np.where(on,cov*1.5,cov); sg=lambda l:np.where(l<.017,1,np.where(l<.047,2,3)) if lod==0 else np.where(l<.04,1,2)
    dens=np.where(no,0,cov/(L*wd*.55)); ar=np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1)/2; tot=(ar*dens*sg(L)*2).sum(); k=budget/tot; dens=dens*k; ws=np.clip(k**-.5,1,2.6)     # fewer cards are wider ones
    P,N,fi,B=fur.sample(v,f,vn,dens,rng); D,L,li=H.fields(P,N); W=H.classes(P,N); n=len(P); cls=H.pick(P,W,rng); fly=rng.random(n)<np.where(L>.02,.16,.10); var=np.where(fly,rng.integers(6,8,n),rng.integers(0,6,n))
    L=L*rng.uniform(.78,1.18,n)*np.where(fly,1.22,1)*(1+.12*fur.vnoise(P,.03,3)); w=np.interp(L,[.005,.012,.03,.06],[.0062,.0105,.0150,.0195])*ws*rng.uniform(.8,1.2,n); li=li*np.where(fly,1.55,1.)+rng.normal(0,3,n)
    # hair next to the lids and lips must not hang over them
    de=np.linalg.norm((P*[1,0,1]+np.abs(P)*[0,1,0]-H.EYE),axis=1); L=np.minimum(L,.003+np.maximum(0,de-.010)*.9); li=np.where(de<.022,np.minimum(li,9),li)
    cv,cn,cf,cu,ci=fur.cards(bvh,P,N,D,L/ .92,w,li,sg(L),rng,roll=np.interp(L,[.012,.04],[4,16]) if lod==0 else 12,droop=.10,hug=.11,nmix=np.interp(L,[.01,.035],[.08,.32])[:,None,None])
    q=cls[ci]; r=var[ci]; uv=np.stack([(r+.012+cu[:,0]*.976)/8,(q+.004+cu[:,1]*.985)/8],1); print('DATA cards lod',lod,n,'tris',len(cf),'k %.2f'%k,flush=True); return cv,cn,cf,uv,fi[ci],B[ci]
# ---- rig: exactly the game's
SPINE,SIDE=None,None
src=open(os.path.join(ROOT,'Tools/Hound/build_hound.py')).read(); i=src.index('SPINE = ['); j=src.index('# --- the body: metaballs'); ns={'V':Vector}; exec(src[i:j],ns); BONES=ns['bones']()
def rig():
    ad=bpy.data.armatures.new('Elkhound_rig'); r=bpy.data.objects.new('Elkhound_rig',ad); bpy.context.scene.collection.objects.link(r); bpy.context.view_layer.objects.active=r; r.select_set(True); bpy.ops.object.mode_set(mode='EDIT'); eb={}
    for n,h,t,p in BONES:
        b=ad.edit_bones.new(n); b.head,b.tail=h,t; b.roll=0
        if p: b.parent=eb[p]; b.use_connect=(b.head-eb[p].tail).length<1e-4
        b.use_deform=n!='root'; eb[n]=b
    bpy.ops.object.mode_set(mode='OBJECT'); return r
names=[b[0] for b in BONES if b[0]!='root']; SEG={n:(np.array(h),np.array(t)) for n,h,t,p in BONES}
def heat(v,f,r):
    """bone-heat weights on the LOD0 skin, then the jaw split by the mouth plane"""
    o=MB.to_obj('h',v,f); bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); r.select_set(True); bpy.context.view_layer.objects.active=r; bpy.ops.object.parent_set(type='ARMATURE_AUTO'); W=np.zeros((len(v),len(names))); gi={g.index:names.index(g.name) for g in o.vertex_groups if g.name in names}
    for x in o.data.vertices:
        for g in x.groups:
            if g.group in gi: W[x.index,gi[g.group]]=g.weight
    bpy.data.objects.remove(o); bad=W.sum(1)<1e-4; print('DATA heat unweighted',int(bad.sum()))
    if bad.any():
        d=np.stack([np.linalg.norm(v[bad]-(a+np.clip(((v[bad]-a)@(b-a))/((b-a)@(b-a)),0,1)[:,None]*(b-a)),axis=1) for a,b in (SEG[n] for n in names)],1); W[np.nonzero(bad)[0],d.argmin(1)]=1
    # smooth, then rigid head and split jaw
    e=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]); 
    for _ in range(4):
        A=W.copy(); c=np.ones(len(v)); np.add.at(A,e[:,0],W[e[:,1]]); np.add.at(A,e[:,1],W[e[:,0]]); np.add.at(c,e[:,0],1); np.add.at(c,e[:,1],1); W=A/c[:,None]
    x,y,zz=v[:,0],np.abs(v[:,1]),v[:,2]; J_,Hd,N2=names.index('jaw'),names.index('head'),names.index('neck_02'); m=np.interp(x,[p[0] for p in LM['mouth']],[p[1] for p in LM['mouth']]); hw=np.interp(x,[.437,.45,.47,.50,.515,.530,.536],[.0190,.0175,.0155,.0130,.0105,.0070,.001]); m=m+.0032*np.clip(1-(y/(hw+.004))**2,0,1)
    hd=fur.S(.375,.415,x+(zz-.56)*.45)*(zz>.45); ear=W[:,names.index('ear_l')]+W[:,names.index('ear_r')]; ear=ear*(zz>.640); W2=np.zeros_like(W); fr=fur.S(.425,.446,x)*(zz<m); below=fur.S(.400,.440,x)*fur.S(.565,.545,zz)*(x<.446); jw=np.maximum(np.where(x>=.437,fr,0),below*np.where(x>=.437,(zz<m),1)); W2[:,J_]=jw; W2[:,Hd]=1-jw
    W2[:,names.index('ear_l')]=0; keep=W.copy(); keep[:,[J_]]=0; W=keep*(1-hd)[:,None]+W2*hd[:,None]; E=np.zeros_like(W); E[:,names.index('ear_l')]=(v[:,1]>0); E[:,names.index('ear_r')]=(v[:,1]<=0); e2=fur.S(.645,.675,zz)*fur.S(.026,.034,y)*(x<.41); W=W*(1-e2)[:,None]+E*e2[:,None]
    W=limit(W); return W
def limit(W):
    k=np.argsort(-W,1)[:,4:]; W=W.copy(); np.put_along_axis(W,k,0,1); return W/np.maximum(W.sum(1,keepdims=True),1e-9)
def nearest_weights(bvh,q,f,W,v):
    out=np.zeros((len(q),W.shape[1]))
    for i,p in enumerate(q):
        co,no,fi,d=bvh.find_nearest(Vector(p)); t=f[fi]; a,b,c=v[t]; w=np.clip(np.linalg.lstsq(np.stack([a,b,c]).T,np.array(co),rcond=None)[0],0,1); out[i]=(w/w.sum())@W[t]
    return limit(out)
def breed(V):
    """last touch, moves skin, mouth parts and hair together: a shorter wedge of a muzzle and fuller cheeks than the sculpt's"""
    V=V.copy(); x,z=V[:,0].copy(),V[:,2]; h=fur.S(.50,.53,z); V[:,0]-=h*.012*fur.S(.462,.540,x); ck=np.exp(-(((x-.418)/.034)**2+((z-.588)/.034)**2)); V[:,1]*=1+.13*ck; mz_=np.exp(-(((x-.500)/.030)**2+((z-.575)/.030)**2)); V[:,1]*=1+.06*mz_; return V
def build(lod,skin_tris,card_tris,r,path,W0):
    v,f,uv=skin_lod(skin_tris); vn=fur.vertex_normals(v,f); bvh=BVHTree.FromPolygons(v.tolist(),f.tolist()); W=W0 if lod==0 else nearest_weights(BVH0,v,F0,W0,V0)
    cv,cn,cf,cu,fi,B=groom(bvh,v,f,vn,card_tris,lod); Wc=limit((W[f[fi]]*B[...,None]).sum(1)); Vs,Ns,Fs,Us,Ms,Ws=[v],[vn],[f],[uv],[np.zeros(len(f),'i4')],[W]; k=len(v)
    for (pv,pn,pf,pu),bone in parts(lod): w=np.zeros((len(pv),len(names))); w[:,names.index(bone)]=1; Vs.append(pv);Ns.append(pn);Fs.append(np.asarray(pf)+k);Us.append(pu[np.asarray(pf)]);Ms.append(np.zeros(len(pf),'i4'));Ws.append(w);k+=len(pv)
    Vs.append(cv);Ns.append(cn);Fs.append(cf+k);Us.append(cu[cf]);Ms.append(np.ones(len(cf),'i4'));Ws.append(Wc)
    V,N,Fa,U,M,Wt=map(np.concatenate,(Vs,Ns,Fs,Us,Ms,Ws)); V=breed(V); q=np.sort(Fa,1); keep=np.zeros(len(Fa),bool); keep[np.unique(q,axis=0,return_index=True)[1]]=True; keep&=(q[:,0]!=q[:,1])&(q[:,1]!=q[:,2]); Fa,U,M=Fa[keep],U[keep],M[keep]; o=MB.to_obj('SK_Elkhound',V,Fa); me=o.data; assert len(me.polygons)==len(Fa); u=me.uv_layers.new(name='UVMap'); u.data.foreach_set('uv',U.astype('f4').ravel()); me.materials.append(MATS[0]); me.materials.append(MATS[1]); me.polygons.foreach_set('material_index',M); me.normals_split_custom_set_from_vertices(fur.nrm(N).tolist())
    for i,nm in enumerate(names):
        g=o.vertex_groups.new(name=nm); w=Wt[:,i]; ix=np.nonzero(w>.004)[0]
        for a in ix.tolist(): g.add([a],float(w[a]),'REPLACE')
    o.parent=r; am=o.modifiers.new('Armature','ARMATURE'); am.object=r; bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); r.select_set(True); bpy.context.view_layer.objects.active=r
    bpy.ops.export_scene.fbx(filepath=path,use_selection=True,add_leaf_bones=False,bake_anim=False,mesh_smooth_type='FACE',apply_scale_options='FBX_SCALE_UNITS',armature_nodetype='NULL',path_mode='RELATIVE',embed_textures=False,use_armature_deform_only=False)
    print('DATA',os.path.basename(path),'tris',len(Fa),'skin',len(f),'cards',len(cf),flush=True); bpy.data.objects.remove(o)
MATS=[mat('elkhound_outfit','T_Elkhound'),mat('elkhound_hair','T_Elkhound_Fur',True)]; R=rig(); BVH0=BVHTree.FromPolygons(V0.tolist(),F0.tolist()); W0=heat(V0,F0,R)
arg=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
build(0,14000,42400,R,os.path.join(OUT,'SK_Elkhound_LOD0.fbx'),W0)
if '--lod0' not in arg: build(1,5500,13500,R,os.path.join(OUT,'SK_Elkhound_LOD1.fbx'),W0); build(2,2200,3800,R,os.path.join(OUT,'SK_Elkhound_LOD2.fbx'),W0)

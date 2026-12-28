"""Sheep: skinned LODs (Data/Photoreal/Animals/SK_Sheep_<Kind>_LOD0/1/2.fbx, textures beside them) and static poses (sheep_<kind>_stand|graze|lie.glb).
sheep_build.py -- ewe ram lamb [--skel] [--static] [--poses stand,graze]"""
import sys,os,json,shutil,numpy as np,bpy
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import studio as S, meshio_bl as MB, parts as PT, fur, fauna as FA, sheep_rig as R, sheep_coat, shots
from mathutils import Vector,Quaternion
from mathutils.bvhtree import BVHTree
C,OUT=FA.C,FA.OUT
def rig(kind):
    B=R.bones(kind); ad=bpy.data.armatures.new('Sheep_rig'); r=bpy.data.objects.new('Sheep_rig',ad); bpy.context.scene.collection.objects.link(r); bpy.context.view_layer.objects.active=r; r.select_set(True); bpy.ops.object.mode_set(mode='EDIT'); eb={}
    for n,h,t,p in B:
        b=ad.edit_bones.new(n); b.head,b.tail=h,t; b.roll=0
        if p: b.parent=eb[p]; b.use_connect=(b.head-eb[p].tail).length<1e-4
        b.use_deform=n!='root'; eb[n]=b
    bpy.ops.object.mode_set(mode='OBJECT'); return r,[b[0] for b in B if b[0]!='root'],{b[0]:(b[1],b[2]) for b in B}
def limit(W): k=np.argsort(-W,1)[:,4:]; W=W.copy(); np.put_along_axis(W,k,0,1); return W/np.maximum(W.sum(1,keepdims=True),1e-9)
def heat(M,v,f,r,names,SEG):
    o=MB.to_obj('h',v,f); bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); r.select_set(True); bpy.context.view_layer.objects.active=r; bpy.ops.object.parent_set(type='ARMATURE_AUTO'); W=np.zeros((len(v),len(names))); gi={g.index:names.index(g.name) for g in o.vertex_groups if g.name in names}
    for x in o.data.vertices:
        for g in x.groups:
            if g.group in gi: W[x.index,gi[g.group]]=g.weight
    bpy.data.objects.remove(o); bad=W.sum(1)<1e-4; print('DATA heat unweighted',int(bad.sum()),flush=True)
    if bad.any(): d=np.stack([np.linalg.norm(v[bad]-(a+np.clip(((v[bad]-a)@(b-a))/((b-a)@(b-a)),0,1)[:,None]*(b-a)),axis=1) for a,b in (SEG[n] for n in names)],1); W[np.nonzero(bad)[0],d.argmin(1)]=1
    e=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    for _ in range(6): A=W.copy(); c=np.ones(len(v)); np.add.at(A,e[:,0],W[e[:,1]]); np.add.at(A,e[:,1],W[e[:,0]]); np.add.at(c,e[:,0],1); np.add.at(c,e[:,1],1); W=A/c[:,None]
    # rigid head, horns and ears; a soft jaw
    q=R.Hinv(M.KIND,v*[1,0,1]+np.abs(v)*[0,1,0]); hd=fur.S(-.095,-.055,q[:,0])*(np.linalg.norm(v-SEG['head'][0],axis=1)<.36*R.P[M.KIND]['s'])*(v[:,0]>SEG['neck_02'][0][0]-.02)
    if M.KIND=='ram': LM=json.load(open(os.path.join(C,'ram_lm.json'))); cw,rw=[np.array(z) for z in LM['horn']]; d=np.linalg.norm((v*[1,0,1]+np.abs(v)*[0,1,0])[:,None]-cw[None],axis=2)-rw[None]; hd=np.maximum(hd,fur.S(.010,.002,d.min(1)))
    jw=.75*fur.S(-.024,-.034,q[:,2])*fur.S(-.02,.03,q[:,0]); T=np.zeros_like(W); T[:,names.index('jaw')]=jw; T[:,names.index('head')]=1-jw; W[:,names.index('jaw')]=0; W=W*(1-hd)[:,None]+T*hd[:,None]; e_=M.parts_of(v)[4]; E=np.zeros_like(W); E[v[:,1]>0,names.index('ear_l')]=1; E[v[:,1]<=0,names.index('ear_r')]=1; e_=fur.S(.35,1,e_); return limit(W*(1-e_)[:,None]+E*e_[:,None])
def near_w(bvh,q,f,W,v):
    out=np.zeros((len(q),W.shape[1]))
    for i,p in enumerate(q): co,no,fi,d=bvh.find_nearest(Vector(p)); t=f[fi]; w=np.clip(np.linalg.lstsq(v[t].T,np.array(co),rcond=None)[0],0,1); out[i]=(w/max(w.sum(),1e-9))@W[t]
    return limit(out)
def lodskin(z,tris):
    v,f,uv=z['v'],z['f'],z['uv']; o=MB.to_obj('s',v,f); me=o.data; u=me.uv_layers.new(name='UVMap'); u.data.foreach_set('uv',uv.astype('f4').ravel())
    if tris<len(f): MB.decimate(o,tris)
    me=o.data; me.calc_loop_triangles(); v,f=MB.arrays(o); lt=np.empty(len(me.loop_triangles)*3,'i4'); me.loop_triangles.foreach_get('loops',lt); uv=np.empty(len(me.loops)*2,'f4'); me.uv_layers[0].data.foreach_get('uv',uv); bpy.data.objects.remove(o); return v.astype('f8'),f,uv.reshape(-1,2)[lt].reshape(-1,3,2)
def assemble(M,r,names,mats,W0,BV,z,skin,cards,lod,name,litter):
    rng=np.random.default_rng(11); v,f,uv=lodskin(z,skin); vn=fur.vertex_normals(v,f); W=near_w(BV[0],v,BV[1],W0,BV[2]); cv,cn,cf,cu,fi,B=FA.groom(M,v,f,cards,rng,lod); Wc=limit((W[f[fi]]*B[...,None]).sum(1)); Vs,Ns,Fs,Us,Ms,Ws=[v],[vn],[f],[uv],[np.zeros(len(f),'i4')],[W]; k=len(v); LM=json.load(open(os.path.join(C,M.LM+'.json')))
    P=M.parts(PT,LM,rng) if lod==0 else M.parts(PT,LM,rng)[:1]+M.parts(PT,LM,rng)[len(M.parts(PT,LM,rng))//2:][:1]; nh=len(P); P=P+(M.litter(v,f,rng,litter) if litter else [])
    for i,(pv,pn,pf,pu) in enumerate(P):
        pf=np.asarray(pf)
        if i<nh: w=np.zeros((len(pv),len(names))); w[:,names.index('head')]=1
        else: w=np.repeat(near_w(BV[0],pv.mean(0)[None],BV[1],W0,BV[2]),len(pv),0)
        Vs.append(pv);Ns.append(pn);Fs.append(pf+k);Us.append(pu[pf]);Ms.append(np.zeros(len(pf),'i4'));Ws.append(w);k+=len(pv)
    Vs.append(cv);Ns.append(cn);Fs.append(cf+k);Us.append(cu[cf]);Ms.append(np.ones(len(cf),'i4'));Ws.append(Wc); V,N,Fa,U,I,Wt=map(np.concatenate,(Vs,Ns,Fs,Us,Ms,Ws)); o=FA.mesh_object(name,V,N,Fa,U,I,mats)
    for i,nm in enumerate(names):
        g=o.vertex_groups.new(name=nm); w=Wt[:,i]; ix=np.nonzero(w>.004)[0]; q=np.round(w[ix]*250).astype(int)
        for a in np.unique(q): g.add(ix[q==a].tolist(),float(max(a,1)/250),'REPLACE')
    o.parent=r; am=o.modifiers.new('Armature','ARMATURE'); am.object=r; return o,len(Fa),len(cf)
def pose(kind,r,name):
    g=shots.Rig(r); s=R.P[kind]['s']; jt=R.J(kind); V_=Vector
    if name=='stand': g.pitch('neck_01',-6); g.pitch('head',5); g.yaw('neck_02',7); g.yaw('head',10); g.leg(0,'l',.035*s,0); g.leg(0,'r',-.03*s,0); g.leg(1,'l',-.045*s,0); g.leg(1,'r',.035*s,0)
    elif name=='graze':
        g.move('pelvis',(0,0,-.022*s)); g.pitch('spine_02',9); g.pitch('chest',12); LM=json.load(open(os.path.join(C,kind+'_lm.json'))); M_=g.mw@r.pose.bones['head'].matrix@r.data.bones['head'].matrix_local.inverted(); nz=M_@Vector(LM['nose']); p=[np.array([w.x,w.z]) for w in (g.head('neck_01'),g.head('neck_02'),g.head('head'),nz)]; rt=lambda v,a:np.array([v[0]*np.cos(a)+v[1]*np.sin(a),-v[0]*np.sin(a)+v[1]*np.cos(a)]); best=(1e9,)
        # neck stretched down and forward, face steep, lips in the grass
        for a in range(10,100,3):
            for b in range(-10,50,4):
                for c in range(-40,40,4):
                    A,B,D=np.radians([a,a+b,a+b+c]); h=p[0]+rt(p[1]-p[0],A)+rt(p[2]-p[1],B); e=rt(p[3]-p[2],D); q=h+e; f=np.degrees(np.arctan2(-e[1],e[0])); w=((q[1]-.040*s)/(.012*s))**2+((f-66)/12)**2+(b/22)**2+(c/25)**2+((h-p[0])[0]<.05*s)*4
                    if w<best[0]: best=(w,a,b,c,q[1])
        print('DATA graze',kind,best,flush=True); g.pitch('neck_01',best[1]); g.pitch('neck_02',best[2]); g.pitch('head',best[3]); g.yaw('neck_01',8); g.yaw('head',6); g.leg(0,'l',.095*s,0); g.leg(0,'r',-.045*s,0); g.leg(1,'l',-.05*s,0); g.leg(1,'r',.04*s,0)
    elif name=='lie':
        g.move('pelvis',(0,0,-jt['pelvis'][2]+.235*s+(.012*s if kind=='lamb' else 0))); g.pitch('pelvis',-2)
        for sd,y in (('l',1),('r',-1)):
            U=g.head('upperarm_'+sd); g.aim('upperarm_'+sd,'forearm_'+sd,(U.x-.075*s,U.y+.02*y*s,.060*s)); E=g.head('forearm_'+sd); L=(jt['hand']-jt['forearm']); L=float(np.linalg.norm(L)); g.aim('forearm_'+sd,'hand_'+sd,(E.x+L,E.y-.01*y*s,.044*s+(.01*s if sd=='l' else 0))); Hn=g.head('hand_'+sd); fw=1 if sd=='r' else -1; g.aim('hand_'+sd,'toe_f_'+sd,(Hn.x+fw*.11*s,Hn.y-.018*y*s,.036*s if fw<0 else .026*s)); To=g.head('toe_f_'+sd); g.aim('toe_f_'+sd,g.mw@r.pose.bones['toe_f_'+sd].tail,(To.x+fw*.06*s,To.y-.005*y*s,.030*s if fw<0 else .016*s))
            Hp=g.head('thigh_'+sd); g.aim('thigh_'+sd,'shin_'+sd,(Hp.x+.115*s,Hp.y+.065*y*s,.105*s)); K=g.head('shin_'+sd); g.aim('shin_'+sd,'foot_'+sd,(K.x-.17*s,K.y+.012*y*s,.034*s)); F=g.head('foot_'+sd); g.aim('foot_'+sd,'toe_h_'+sd,(F.x+.14*s,F.y+.012*y*s,.034*s)); To=g.head('toe_h_'+sd); g.aim('toe_h_'+sd,g.mw@r.pose.bones['toe_h_'+sd].tail,(To.x+.07*s,To.y,.028*s))
        g.pitch('neck_01',-6); g.yaw('neck_01',10); g.yaw('neck_02',12); g.yaw('head',14); g.pitch('head',4); g.yaw('tail_01',12)
def blend_neck(M,v,f):
    """the seat of the scanned head on the neck: the ledge behind the jaw is smoothed away"""
    q=R.Hinv(M.KIND,v*[1,0,1]+np.abs(v)*[0,1,0]); _,_,_,_,e,_=M.parts_of(v); w=fur.S(-.150,-.095,q[:,0])*fur.S(.000,-.032,q[:,0])*fur.S(.040,.0,q[:,2])*(1-e)*(np.linalg.norm(v-R.J(M.KIND)['head'],axis=1)<.36*R.P[M.KIND]['s']); w[M.bare(v,fur.vertex_normals(v,f))>.2]=0; E=np.unique(np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),1),axis=0); d=np.bincount(E.ravel(),minlength=len(v))[:,None]
    for _ in range(60): s=np.zeros_like(v); np.add.at(s,E[:,0],v[E[:,1]]); np.add.at(s,E[:,1],v[E[:,0]]); v=v+(s/np.maximum(d,1)-v)*(.6*w)[:,None]
    return v
def half(p):
    q=p.replace('.png','_2k.png'); im=bpy.data.images.load(p); im.colorspace_settings.name='Non-Color'; im.scale(2048,2048); im.filepath_raw=q; im.file_format='PNG'; im.save(); bpy.data.images.remove(im); return q
def main(kinds,skel,static,poses):
    for kind in kinds:
        S.reset(); M=sheep_coat.make(kind); K=kind.capitalize(); r,names,SEG=rig(kind); zz=np.load(os.path.join(C,kind+'_low.npz')); f_,u_=FA.dedupe(zz['f'],zz['uv']); z=dict(v=blend_neck(M,zz['v'].astype('f8'),f_),f=f_,uv=u_);  # doubled faces would shift the UVs
        v1,f1,_=lodskin(z,14000); W0=heat(M,v1,f1,r,names,SEG); BV=(BVHTree.FromPolygons(v1.tolist(),f1.tolist()),f1,v1); a=os.path.join(C,kind); t=os.path.join(C,'sheep_fur')
        if skel:
            for s_,d in (('_BC.jpg','_BaseColor.png'),('_NRM.png','_Normal.png'),('_ORM.jpg','_ORM.png')):
                im=bpy.data.images.load(a+s_); im.scale(2048,2048); im.filepath_raw=os.path.join(OUT,f'T_Sheep_{K}{d}'); im.file_format='PNG'; im.save(); bpy.data.images.remove(im)
            for d in ('BaseColor','Normal','ORM'): shutil.copy(f'{t}_{d}.png',os.path.join(OUT,f'T_Sheep_Fur_{d}.png'))
            T_=lambda n,d:os.path.join(OUT,f'T_Sheep_{n}_{d}.png'); mats=[FA.material('sheep_outfit',*[T_(K,d) for d in ('BaseColor','Normal','ORM')]),FA.material('sheep_hair',*[T_('Fur',d) for d in ('BaseColor','Normal','ORM')],True)]
            for m in mats: # FBX knows no combined maps: keep colour, normal and alpha only
                nt=m.node_tree; b=nt.nodes['Principled BSDF']; [nt.links.remove(l) for k in ('Roughness','Metallic') for l in list(b.inputs[k].links)]; b.inputs['Roughness'].default_value=.7; b.inputs['Metallic'].default_value=0
            for lod,sk,cd,li in ((0,15000 if kind!='ram' else 18000,41500 if kind!='ram' else 38500,34 if kind!='lamb' else 6),(1,5500,13500,0),(2,2300,3600,0)):
                o,n,nc=assemble(M,r,names,mats,W0,BV,z,sk,cd,lod,f'SK_Sheep_{K}',li); p=os.path.join(OUT,f'SK_Sheep_{K}_LOD{lod}.fbx'); bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); r.select_set(True); bpy.context.view_layer.objects.active=r
                bpy.ops.export_scene.fbx(filepath=p,use_selection=True,add_leaf_bones=False,bake_anim=False,mesh_smooth_type='FACE',apply_scale_options='FBX_SCALE_UNITS',armature_nodetype='NULL',path_mode='RELATIVE',embed_textures=False,use_armature_deform_only=False); print('DATA',os.path.basename(p),'tris',n,'cards',nc,flush=True); bpy.data.objects.remove(o)
        if static:
            mats=[FA.material(f'sheep_{kind}_skin',a+'_BC.jpg',half(a+'_NRM.png'),a+'_ORM.jpg'),FA.material(f'sheep_{kind}_wool',t+'_BaseColor.png',t+'_Normal.png',t+'_ORM.png',True)]; o,n,nc=assemble(M,r,names,mats,W0,BV,z,len(z['f']),M.BUDGET,0,f'sheep_{kind}',150 if kind!='lamb' else 24)
            o.modifiers['Armature'].use_deform_preserve_volume=True
            for ps in poses:
                for pb in r.pose.bones: pb.matrix_basis.identity()
                bpy.context.view_layer.update(); pose(kind,r,ps); dg=bpy.context.evaluated_depsgraph_get(); e=o.evaluated_get(dg); me=bpy.data.meshes.new_from_object(e,preserve_all_data_layers=True,depsgraph=dg); x=bpy.data.objects.new(f'sheep_{kind}_{ps}',me); bpy.context.scene.collection.objects.link(x)
                x.vertex_groups.clear(); v=np.empty(len(me.vertices)*3,'f4'); me.vertices.foreach_get('co',v); v=v.reshape(-1,3); q=v.copy(); 
                if ps=='lie': t_=.030*R.P[kind]['s']; q[:,2]=np.where(v[:,2]<t_,t_*np.exp(np.clip((v[:,2]-t_)/t_,-6,0)),v[:,2])-t_*.14; me.vertices.foreach_set('co',q.ravel())
                me.update(); bpy.ops.object.select_all(action='DESELECT'); x.select_set(True); bpy.context.view_layer.objects.active=x; p=os.path.join(OUT,f'sheep_{kind}_{ps}.glb'); bpy.ops.export_scene.gltf(filepath=p,export_format='GLB',use_selection=True,export_yup=True,export_image_format='AUTO'); FA.patch_glb(p); print('DATA',os.path.basename(p),'tris',n,'bounds',q.min(0).round(3),q.max(0).round(3),'MB %.1f'%(os.path.getsize(p)/1e6),flush=True); bpy.data.objects.remove(x)
if __name__=='__main__':
    a=sys.argv[sys.argv.index('--')+1:]; ps='stand,graze,lie'
    if '--poses' in a: i=a.index('--poses'); ps=a[i+1]; del a[i:i+2]
    main([k for k in a if not k.startswith('--')],'--skel' in a or '--static' not in a,'--static' in a or '--skel' not in a,ps.split(','))

"""Static furred animals, Blender side:  fauna.py -- low|build <coat module> ...
low: sculpt (cache/<LOW>_s1.npz) -> game mesh, UVs, baked normal+AO.  build: skin + eyes/claws/whiskers + fur cards -> Data/Photoreal/Animals/<NAME>.glb (slots <NAME>_skin opaque, <NAME>_fur masked)"""
import sys,os,json,struct,importlib,numpy as np,bpy
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import studio as S, meshio_bl as MB, parts as PT, fur, lowpoly as LP
from mathutils.bvhtree import BVHTree
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C=os.path.join(ROOT,'Data/Photoreal/_cache/mammals'); OUT=os.path.join(ROOT,'Data/Photoreal/Animals')
def low(M):
    S.reset(); z=np.load(os.path.join(C,M.LOW+'_s1.npz')); V,F=z['v'],z['f']; o=LP.lowmesh(V,F,M.SKIN_TRIS,M.detail,pre=1200000,detail=getattr(M,'DETAIL',4.)); LP.unwrap(o,M.ISLANDS,extra=getattr(M,'UVPART',None)); LP.save(o,M.LOW); LP.bake(o,V,F,M.LOW,4096,ext=getattr(M,'BAKE_EXT',.008),hi=2200000)
def dedupe(F,*A):
    q=np.sort(F,1); k=np.zeros(len(F),bool); k[np.unique(q,axis=0,return_index=True)[1]]=True; k&=(q[:,0]!=q[:,1])&(q[:,1]!=q[:,2]); return [F[k]]+[a[k] for a in A]
def deform(M,V,N):
    if not hasattr(M,'pose'): return V,N
    V2=M.pose(V); e=1e-4; J=np.stack([(M.pose(V+np.eye(3)[k]*e)-V2)/e for k in range(3)],2); return V2,fur.nrm(np.einsum('nij,nj->ni',np.linalg.inv(J).transpose(0,2,1),N))
def material(name,bc,nr,orm,alpha=False):
    m=bpy.data.materials.new(name); m.use_nodes=True; nt=m.node_tree; b=nt.nodes['Principled BSDF']; I=[]
    for p,cs in ((bc,'sRGB'),(nr,'Non-Color'),(orm,'Non-Color')): t=nt.nodes.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(p,check_existing=True); t.image.colorspace_settings.name=cs; I.append(t)
    nt.links.new(I[0].outputs[0],b.inputs['Base Color']); nm=nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(I[1].outputs[0],nm.inputs['Color']); nt.links.new(nm.outputs[0],b.inputs['Normal']); s=nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(I[2].outputs[0],s.inputs[0]); nt.links.new(s.outputs['Green'],b.inputs['Roughness']); nt.links.new(s.outputs['Blue'],b.inputs['Metallic'])
    if alpha: nt.links.new(I[0].outputs[1],b.inputs['Alpha'])
    g=bpy.data.node_groups.get('glTF Material Output') or bpy.data.node_groups.new('glTF Material Output','ShaderNodeTree')
    if not g.interface.items_tree: g.interface.new_socket('Occlusion',in_out='INPUT',socket_type='NodeSocketFloat')
    x=nt.nodes.new('ShaderNodeGroup'); x.node_tree=g; nt.links.new(s.outputs['Red'],x.inputs['Occlusion']); return m
def patch_glb(p):
    """fur slots: alpha test at .35, two-sided"""
    b=open(p,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+n]); 
    for m in j['materials']:
        if m['name'].endswith(('_fur','_wool')): m['alphaMode']='MASK'; m['alphaCutoff']=.35; m['doubleSided']=True
        else: m.pop('doubleSided',None); m.pop('alphaMode',None)
    t=json.dumps(j,separators=(',',':')).encode(); t+=b' '*(-len(t)%4); r=b[20+n:]; open(p,'wb').write(b[:8]+struct.pack('<I',20+len(t)+len(r))+struct.pack('<I',len(t))+b'JSON'+t+r)
def groom(M,v,f,budget,rng,lod=0,wmul=1.):
    bvh=BVHTree.FromPolygons(v.tolist(),f.tolist()); vn=fur.vertex_normals(v,f); tri=v[f]; fc=tri.mean(1); g=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); ar=np.linalg.norm(g,axis=1)/2; fn=fur.nrm(g); D,L,li=M.fields(fc,fn); kL,kW,kC=M.WIDTH; cov=np.interp(L,kL,kC); wd=np.interp(L,kL,kW); sL=getattr(M,'SEG',(.017,.047))
    sg=(lambda l:np.where(l<sL[0],1,np.where(l<sL[1],2,3))) if lod==0 else (lambda l:np.where(l<sL[1],1,2)); no=M.bare(fc,fn)>.25
    if hasattr(M,'nofur'): no|=M.nofur(fc,fn)
    dens=np.where(no,0,cov/(L*wd*.55))*(M.density(fc,fn) if hasattr(M,'density') else 1); k=budget/(ar*dens*sg(L)*2).sum(); dens*=k; ws=np.clip(k**-.5,.8,2.4)*wmul; P,N,fi,B=fur.sample(v,f,vn,dens,rng); D,L,li=M.fields(P,N); W=M.classes(P,N); n=len(P)
    A=W.copy(); am=getattr(M,'BLOB',(.03,.11,.135)); 
    for c in range(W.shape[1]): A[:,c]+=am[1]*fur.vnoise(P,am[0],20+c,2)*(W[:,c]>.02)
    A+=rng.gumbel(0,am[2],W.shape)*(W>.04); A[W<.03]=-9; q=A.argmax(1); fly=rng.random(n)<np.where(L>np.median(L)*.5,.15,.08); r=np.where(fly,rng.integers(6,8,n),rng.integers(0,6,n)); L=L*rng.uniform(.76,1.18,n)*np.where(fly,getattr(M,'FLY',1.2),1)*(1+.14*fur.vnoise(P,.05,3)); w=np.interp(L,kL,kW)*ws*rng.uniform(.8,1.2,n); li=li*np.where(fly,1.5,1.)+rng.normal(0,3,n)
    li=li*(1-getattr(M,'TOPLIFT',.60)*fur.S(.30,.92,N[:,2])*fur.S(.012,.022,L))
    if hasattr(M,'trim'): L,li=M.trim(P,L,li)
    o=dict(roll=np.interp(L,[.012,.04],[4,16]),droop=.10,hug=.11,nmix=np.interp(L,[.01,.035],[.08,.30])[:,None,None]); o.update(getattr(M,'CARDS',{})); cv,cn,cf,cu,ci=fur.cards(bvh,P,N,D,L/.92,w,li,sg(L),rng,**o); K=len(M.ATLAS['rows']); uv=np.stack([(r[ci]+.012+cu[:,0]*.976)/8,(q[ci]+.004+cu[:,1]*.985)/K],1); print('DATA cards',n,'tris',len(cf),'k %.2f'%k,flush=True); return cv,cn,cf,uv,fi[ci],B[ci]
def mesh_object(name,V,N,F,U,M_,mats):
    a=np.linalg.norm(np.cross(V[F[:,1]]-V[F[:,0]],V[F[:,2]]-V[F[:,0]]),axis=1)/2>4e-12; F,U,M_=dedupe(F[a],U[a],M_[a]); o=MB.to_obj(name,V,F); me=o.data; assert len(me.polygons)==len(F),(len(me.polygons),len(F)); u=me.uv_layers.new(name='UVMap'); u.data.foreach_set('uv',U.astype('f4').ravel())
    for m in mats: me.materials.append(m)
    me.polygons.foreach_set('material_index',M_.astype('i4')); me.normals_split_custom_set_from_vertices(fur.nrm(N).tolist()); return o
def build(M):
    S.reset(); rng=np.random.default_rng(11); z=np.load(os.path.join(C,M.LOW+'_low.npz')); v,f,uv=z['v'].astype('f8'),z['f'],z['uv']; vn=fur.vertex_normals(v,f); LM=json.load(open(os.path.join(C,M.LM+'.json'))); cv,cn,cf,cu,_,_=groom(M,v,f,M.BUDGET,rng)
    Vs,Ns,Fs,Us,Ms=[v],[vn],[f],[uv],[np.zeros(len(f),'i4')]; k=len(v)
    for pv,pn,pf,pu in M.parts(PT,LM,rng): pf=np.asarray(pf); Vs.append(pv);Ns.append(pn);Fs.append(pf+k);Us.append(pu[pf]);Ms.append(np.zeros(len(pf),'i4'));k+=len(pv)
    Vs.append(cv);Ns.append(cn);Fs.append(cf+k);Us.append(cu[cf]);Ms.append(np.ones(len(cf),'i4')); V,N,F,U,I=map(np.concatenate,(Vs,Ns,Fs,Us,Ms)); V,N=deform(M,V,N); a=os.path.join(C,M.LOW); t=os.path.join(C,M.ATLAS['name'])
    ms=[material(M.NAME+'_skin',a+'_BC.jpg',a+'_NRM.png',a+'_ORM.jpg'),material(M.NAME+'_fur',t+'_BaseColor.png',t+'_Normal.png',t+'_ORM.png',True)]; o=mesh_object(M.NAME,V,N,F,U,I,ms); p=os.path.join(OUT,M.NAME+'.glb'); bpy.ops.object.select_all(action='DESELECT'); o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=p,export_format='GLB',use_selection=True,export_yup=True,export_image_format='AUTO',export_tangents=False); patch_glb(p); print('DATA',M.NAME,'tris',len(F),'skin',len(f),'bounds',V.min(0).round(3),V.max(0).round(3),'MB %.1f'%(os.path.getsize(p)/1e6),flush=True)
if __name__=='__main__':
    a=sys.argv[sys.argv.index('--')+1:]
    for m in a[1:]: q=m.split(':'); M=importlib.reload(importlib.import_module(q[0])); M=M.make(q[1]) if len(q)>1 else M; {'low':low,'build':build}[a[0]](M)

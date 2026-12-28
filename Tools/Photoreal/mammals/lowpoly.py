"""High sculpt -> game mesh: decimated with more triangles where it matters, UV islands (head enlarged), tangent normal + AO baked from the sculpt.
make(name, V,F, tris, weight(P)->0..1 detail, islands=[(mask(P)->bool, scale)], tex, strip)  -> cache/<name>_low.npz, <name>_N.png, <name>_AO.png
UVs keep clear of the top `strip` of the square: eyes, teeth and tongue live there."""
import sys,os,numpy as np,bpy,math
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import studio as S, meshio_bl as MB
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C=os.path.join(ROOT,'Data/Photoreal/_cache/mammals')
def sel(o):
    bpy.context.view_layer.objects.active=o
    for x in bpy.context.scene.objects: x.select_set(x==o)
def lowmesh(V,F,tris,weight=None,pre=600000,detail=3.0):
    o=MB.to_obj('low',V,F); MB.decimate(o,pre); v,f=MB.arrays(o)
    if weight is not None:
        w=weight(v); g=o.vertex_groups.new(name='w'); 
        for b in range(1,11):
            i=np.nonzero(np.round(w*10)==b)[0]
            if len(i): g.add(i.tolist(),b/10,'REPLACE')
        m=o.modifiers.new('d','DECIMATE'); m.vertex_group='w'; m.vertex_group_factor=detail; m.invert_vertex_group=True; lo,hi=0,1; n=len(f); m.ratio=tris/n
        for _ in range(8):
            k=len(o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)
            if abs(k-tris)<.03*tris: break
            m.ratio=min(1,m.ratio*tris/max(k,1)); bpy.context.view_layer.update()
        MB.apply_mod(o,m)
    else: MB.decimate(o,tris)
    return o
def charts(o,extra=None,smooth=40,small=80):
    """seams for clean, fold-free UV charts: faces grouped by the axis their smoothed normal is nearest to (and by part), small groups merged, borders made seams"""
    me=o.data; n=len(me.polygons); ev=np.empty(len(me.edges)*2,'i4'); me.edges.foreach_get('vertices',ev); le=np.empty(len(me.loops),'i4'); me.loops.foreach_get('edge_index',le); fi=np.repeat(np.arange(n),3); no=np.empty(n*3,'f4'); me.polygons.foreach_get('normal',no); no=no.reshape(-1,3).astype('f8'); ce=np.empty(n*3,'f4'); me.polygons.foreach_get('center',ce); ce=ce.reshape(-1,3)
    k=np.argsort(le,kind='stable'); a=le[k]; m=np.nonzero(a[1:]==a[:-1])[0]; e0,A,B=a[m],fi[k[m]],fi[k[m+1]]; ex=np.zeros(n,int) if extra is None else extra(ce).astype(int); same=ex[A]==ex[B]
    for _ in range(smooth): t=no.copy(); np.add.at(t,A[same],no[B[same]]); np.add.at(t,B[same],no[A[same]]); no=t/np.maximum(np.linalg.norm(t,axis=1,keepdims=True),1e-9)
    ax=np.array([[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]],float); lab=(no@ax.T).argmax(1)+6*ex; L=lab.max()+1
    for _ in range(25):
        c=np.zeros((n,L)); c[np.arange(n),lab]+=1.1; np.add.at(c,(A,lab[B]),1); np.add.at(c,(B,lab[A]),1); q=c.argmax(1); q=np.where(q//6==ex,q,lab)
        if (q==lab).all(): break
        lab=q
    def comps():
        r=np.arange(n); s=lab[A]==lab[B]; a,b=A[s],B[s]
        while True:
            m=np.minimum(r[a],r[b]); t=r.copy(); np.minimum.at(t,a,m); np.minimum.at(t,b,m); t=t[t]
            if (t==r).all(): return r
            r=t
    for _ in range(12):
        r=comps(); sz=np.bincount(r,minlength=n); lit=np.nonzero((sz>0)&(sz<small))[0]
        if not len(lit): break
        d=r[A]!=r[B]; a,b=A[d],B[d]; pa=np.concatenate([r[a],r[b]]); pb=np.concatenate([r[b],r[a]]); go={}
        for i in lit:
            q=pb[pa==i]
            if len(q): u,c=np.unique(q,return_counts=True); go[i]=u[c.argmax()]
        if not go: break
        for i,t in go.items():
            if sz[t]>=sz[i]: lab[r==i]=lab[t]
    r=comps(); se=np.zeros(len(me.edges),bool); se[e0]=r[A]!=r[B]; cnt=np.bincount(le,minlength=len(me.edges)); se|=cnt==1; me.edges.foreach_set('use_seam',se); print('DATA charts',len(np.unique(r)),flush=True)
def unwrap(o,islands,strip=.06,angle=62,margin=.0025,extra=None):
    sel(o); me=o.data
    if extra is not None:
        charts(o,extra); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.unwrap(method='ANGLE_BASED',margin=0.0); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.minimize_stretch(iterations=60)
    else: bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.smart_project(angle_limit=math.radians(angle),island_margin=0.0,scale_to_bounds=False)
    bpy.ops.uv.average_islands_scale(); bpy.ops.object.mode_set(mode='OBJECT')
    n=len(me.loops); uv=np.empty(n*2,'f4'); me.uv_layers[0].data.foreach_get('uv',uv); uv=uv.reshape(-1,2); v,_=MB.arrays(o); ce=np.array([p.center for p in me.polygons]); 
    # scale whole islands: group faces by shared uv corners
    fi=np.repeat(np.arange(len(me.polygons)),[p.loop_total for p in me.polygons]); vi=np.empty(n,'i4'); me.loops.foreach_get('vertex_index',vi); key=np.round(np.concatenate([uv*1e5,vi[:,None]],1)).astype('i8'); _,inv=np.unique(key,axis=0,return_inverse=True); inv=inv.ravel(); lab=np.arange(len(me.polygons))
    for _ in range(400):
        m=np.full(inv.max()+1,1<<30); np.minimum.at(m,inv,lab[fi]); nl=lab.copy(); np.minimum.at(nl,fi,m[inv]); 
        if (nl==lab).all(): break
        lab=nl
    for mask,sc in islands:
        k=mask(ce).astype(float); s=np.bincount(lab,k,len(lab))/np.maximum(np.bincount(lab,minlength=len(lab)),1); hit=(s>.5)[lab][fi]; uv[hit]*=sc
    me.uv_layers[0].data.foreach_set('uv',uv.ravel()); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(rotate=True,margin=margin,shape_method='CONCAVE'); bpy.ops.object.mode_set(mode='OBJECT')
    me.uv_layers[0].data.foreach_get('uv',(uv:=np.empty(n*2,'f4'))); uv=uv.reshape(-1,2); uv=(uv-uv.min(0))/(uv.max(0)-uv.min(0)).max()*(1-strip)*.998+.001; me.uv_layers[0].data.foreach_set('uv',uv.ravel().astype('f4'))
def bake(low,V,F,name,tex=4096,ext=.004,ao=24,hi=1500000):
    h=MB.to_obj('high',V,F); MB.decimate(h,hi); sc=S.cycles((64,64),ao); sc.cycles.use_denoising=False; m=bpy.data.materials.new('b'); m.use_nodes=True; low.data.materials.clear(); low.data.materials.append(m); t=m.node_tree.nodes.new('ShaderNodeTexImage'); m.node_tree.nodes.active=t
    for kind,suf in (('NORMAL','N'),('AO','AO')):
        im=bpy.data.images.new(name+suf,tex,tex,alpha=False,float_buffer=False); im.colorspace_settings.name='Non-Color'; t.image=im; bpy.ops.object.select_all(action='DESELECT'); h.select_set(True); low.select_set(True); bpy.context.view_layer.objects.active=low
        if kind=='AO': sc.world=bpy.data.worlds.new('w'); sc.world.light_settings.distance=.15
        bpy.ops.object.bake(type=kind,use_selected_to_active=True,cage_extrusion=ext,max_ray_distance=ext*2.5,margin=12,use_clear=True); im.filepath_raw=os.path.join(C,f'{name}_{suf}.png'); im.file_format='PNG'; im.save()
    bpy.data.objects.remove(h)
def save(o,name):
    me=o.data; me.calc_loop_triangles(); v,f=MB.arrays(o); lt=np.empty(len(me.loop_triangles)*3,'i4'); me.loop_triangles.foreach_get('loops',lt); uv=np.empty(len(me.loops)*2,'f4'); me.uv_layers[0].data.foreach_get('uv',uv); np.savez_compressed(os.path.join(C,name+'_low.npz'),v=v,f=f,uv=uv.reshape(-1,2)[lt].reshape(-1,3,2)); print('DATA low',name,len(v),len(f),flush=True)

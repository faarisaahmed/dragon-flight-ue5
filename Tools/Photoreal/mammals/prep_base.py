"""Bring a downloaded base sculpt into our frame: metres, +X forward, +Y left, Z up, origin on the ground. Saves an .npz (verts, tris) in the cache and a .ply-like glb for viewing."""
import sys,os,bpy,numpy as np
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
import studio as S
a=sys.argv[sys.argv.index('--')+1:]; src,dst,h=a[0],a[1],float(a[2])
S.reset(); objs=[o for o in S.load(src) if o.type=='MESH']; V=[];F=[];C=[];n=0
dg=bpy.context.evaluated_depsgraph_get()
for o in objs:
    me=o.evaluated_get(dg).to_mesh(); me.calc_loop_triangles(); v=np.empty(len(me.vertices)*3,'f4'); me.vertices.foreach_get('co',v); v=v.reshape(-1,3); mw=np.array(o.matrix_world); v=v@mw[:3,:3].T+mw[:3,3]
    f=np.empty(len(me.loop_triangles)*3,'i4'); me.loop_triangles.foreach_get('vertices',f); F.append(f.reshape(-1,3)+n); V.append(v); 
    if me.color_attributes:
        ca=me.color_attributes[0]; c=np.empty(len(ca.data)*4,'f4'); ca.data.foreach_get('color',c); c=c.reshape(-1,4)[:,:3]
        if ca.domain=='CORNER':
            li=np.empty(len(me.loops),'i4'); me.loops.foreach_get('vertex_index',li); cc=np.zeros((len(v),3),'f4'); cc[li]=c; c=cc
        C.append(c)
    n+=len(v)
V=np.concatenate(V);F=np.concatenate(F)
if '--raw' not in a: V=np.stack([-V[:,1],V[:,0],V[:,2]],1); V[:,2]-=V[:,2].min(); V*=h/(V[:,2].max()); 
np.savez_compressed(dst,v=V,f=F,**({'c':np.concatenate(C)} if C else {})); print('DATA',V.min(0),V.max(0),len(V),len(F))
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import meshio_bl as MB
o=MB.to_obj('m',V,F,np.concatenate(C) if C else None); 
for x in objs: bpy.data.objects.remove(x)
bpy.ops.export_scene.gltf(filepath=dst.replace('.npz','.glb'),export_format='GLB',use_selection=False)

"""small helpers between numpy and Blender meshes"""
import bpy,numpy as np
def to_obj(name,v,f,col=None,smooth=True):
    me=bpy.data.meshes.new(name); v=np.asarray(v,'f4'); f=np.asarray(f,'i4'); k=f.shape[1]
    me.vertices.add(len(v)); me.vertices.foreach_set('co',v.ravel()); me.loops.add(f.size); me.loops.foreach_set('vertex_index',f.ravel()); me.polygons.add(len(f)); me.polygons.foreach_set('loop_start',np.arange(0,f.size,k,dtype='i4')); me.polygons.foreach_set('loop_total',np.full(len(f),k,'i4'))
    if smooth: me.polygons.foreach_set('use_smooth',np.ones(len(f),bool))
    if col is not None:
        ca=me.color_attributes.new('Col','FLOAT_COLOR','POINT'); c=np.ones((len(v),4),'f4'); c[:,:3]=col; ca.data.foreach_set('color',c.ravel())
    me.update(calc_edges=True); me.validate(); o=bpy.data.objects.new(name,me); bpy.context.scene.collection.objects.link(o); return o
def arrays(o,evaluated=False):
    if evaluated: o=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me=o.data; me.calc_loop_triangles(); v=np.empty(len(me.vertices)*3,'f4'); me.vertices.foreach_get('co',v); f=np.empty(len(me.loop_triangles)*3,'i4'); me.loop_triangles.foreach_get('vertices',f); return v.reshape(-1,3),f.reshape(-1,3)
def apply_mod(o,mod):
    bpy.context.view_layer.objects.active=o
    for x in bpy.context.scene.objects: x.select_set(x==o)
    bpy.ops.object.modifier_apply(modifier=mod.name)
def remesh(o,size):
    m=o.modifiers.new('r','REMESH'); m.mode='VOXEL'; m.voxel_size=size; apply_mod(o,m)
def decimate(o,tris):
    n=sum(len(p.vertices)-2 for p in o.data.polygons)
    if n<=tris: return
    m=o.modifiers.new('d','DECIMATE'); m.ratio=tris/n; apply_mod(o,m)

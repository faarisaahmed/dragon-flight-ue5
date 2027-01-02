"""Blender step: cache/<name>_LOD<n>.npz -> SK_*_LOD<n>.fbx with the skeleton exactly as given.  bl.py --cpu fbx_out.py -- hound sheep_ewe ... [--out DIR]"""
import sys, os, numpy as np, bpy
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C = os.path.join(ROOT, 'Data/Photoreal/_cache/mammals'); OUT = os.path.join(ROOT, 'Data/Photoreal/Animals')
TEX = dict(hound=('T_Elkhound', 'T_Elkhound_Fur'), sheep_ewe=('T_Sheep_Ewe', 'T_Sheep_Fur'), sheep_ram=('T_Sheep_Ram', 'T_Sheep_Fur'), sheep_lamb=('T_Sheep_Lamb', 'T_Sheep_Fur'))


def tex(pre, k): p = os.path.join(out, f'{pre}_{k}.png'); return p if os.path.exists(p) else os.path.join(OUT, f'{pre}_{k}.png')
def mat(name, pre, alpha):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']; I = {}
    for k, cs in (('BaseColor', 'sRGB'), ('Normal', 'Non-Color')): t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(tex(pre, k), check_existing=True); t.image.colorspace_settings.name = cs; I[k] = t
    nt.links.new(I['BaseColor'].outputs[0], b.inputs['Base Color']); nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(I['Normal'].outputs[0], nm.inputs['Color']); nt.links.new(nm.outputs[0], b.inputs['Normal']); b.inputs['Roughness'].default_value = .7; b.inputs['Metallic'].default_value = 0
    if alpha: nt.links.new(I['BaseColor'].outputs[1], b.inputs['Alpha'])
    return m


def rig(z, name):
    ad = bpy.data.armatures.new(name); r = bpy.data.objects.new(name, ad); bpy.context.scene.collection.objects.link(r); bpy.context.view_layer.objects.active = r; r.select_set(True); bpy.ops.object.mode_set(mode='EDIT'); eb = {}
    for n, p, h, t in zip(z['bones'].tolist(), z['parents'].tolist(), z['heads'], z['tails']):
        b = ad.edit_bones.new(n); b.head, b.tail = h.tolist(), t.tolist(); b.roll = 0
        if p: b.parent = eb[p]; b.use_connect = (b.head - eb[p].tail).length < 1e-4
        b.use_deform = n != 'root'; eb[n] = b
    bpy.ops.object.mode_set(mode='OBJECT'); return r


def one(key, lod, out):
    bpy.ops.wm.read_factory_settings(use_empty=True); z = np.load(os.path.join(C, f'{key}_LOD{lod}.npz')); name = str(z['name']); v, n, uv, f, m, w = [z[k] for k in ('v', 'n', 'uv', 'f', 'm', 'w')]; mats = z['mats'].tolist(); r = rig(z, name.replace('SK_', '').split('_')[0] + '_rig'); q = np.sort(f, 1); keep = np.zeros(len(f), bool); keep[np.unique(q, axis=0, return_index=True)[1]] = True; keep &= (q[:, 0] != q[:, 1]) & (q[:, 1] != q[:, 2]); f, m = f[keep], m[keep]
    me = bpy.data.meshes.new(name); me.vertices.add(len(v)); me.vertices.foreach_set('co', v.ravel()); me.loops.add(f.size); me.loops.foreach_set('vertex_index', f.ravel()); me.polygons.add(len(f)); me.polygons.foreach_set('loop_start', np.arange(0, f.size, 3, dtype='i4')); me.polygons.foreach_set('loop_total', np.full(len(f), 3, 'i4')); me.polygons.foreach_set('use_smooth', np.ones(len(f), bool)); me.update(calc_edges=True); assert not me.validate(), 'mesh had to be repaired'
    u = me.uv_layers.new(name='UVMap'); u.data.foreach_set('uv', uv[f.ravel()].astype('f4').ravel()); T = TEX[key]; me.materials.append(mat(mats[0], T[0], False)); me.materials.append(mat(mats[1], T[1], True)); me.polygons.foreach_set('material_index', m.astype('i4')); me.normals_split_custom_set_from_vertices(n.tolist()); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for i, nm in enumerate(z['names'].tolist()):
        g = o.vertex_groups.new(name=nm); a = np.round(w[:, i] * 250).astype(int); ix = np.nonzero(a)[0]; b = a[ix]
        for k in np.unique(b): g.add(ix[b == k].tolist(), float(k / 250), 'REPLACE')
    o.parent = r; am = o.modifiers.new('Armature', 'ARMATURE'); am.object = r; bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); r.select_set(True); bpy.context.view_layer.objects.active = r; p = os.path.join(out, f'{name}_LOD{lod}.fbx')
    bpy.ops.export_scene.fbx(filepath=p, use_selection=True, add_leaf_bones=False, bake_anim=False, mesh_smooth_type='FACE', apply_scale_options='FBX_SCALE_UNITS', armature_nodetype='NULL', path_mode='RELATIVE', embed_textures=False, use_armature_deform_only=False)
    b = open(p, 'rb').read()                                               # no absolute path of this machine in a shipped file (same length, the format counts bytes)
    for q in {(d + '/').encode() for d in (ROOT, os.path.realpath(ROOT))}: b = b.replace(q, b'./' * (len(q) // 2) + b'/' * (len(q) % 2))
    open(p, 'wb').write(b); print('DATA', os.path.basename(p), 'tris', len(f), 'verts', len(v), flush=True)


a = sys.argv[sys.argv.index('--') + 1:]; out = OUT
if '--out' in a: i = a.index('--out'); out = a[i + 1]; del a[i:i + 2]
for k in a:
    for l in (0, 1, 2): one(k, l, out)

"""
Two of M6b's animals (ROADMAP M6; Docs/Design/IMPL_M6.md §11, §16), built from scratch in Blender (no downloads, no
purchases), static meshes with baked coats, written beside the hunt kit (imported by `builder -HuntOnly` with their
textures embedded):

  seal_pup.glb    the lure-beast of Chapter V: a grey-seal pup in its white birth-coat (lanugo), lying on its belly on
                  the strand, head lifted, big dark eyes, foreflippers tucked, hind flippers together. ~1 m, ~15 kg.
                  The game rocks it a little and gives it its cry; it is tethered by a soft halter line and is
                  never hurt (STORY_BIBLE §2.1): the counter is to cut the tether from the ring's edge.
  white_bear.glb  Bersi, the white bear in Ketill's pen: a big male standing four-square, the long neck and small
                  head held low (the captive bear's weave: the game sways him), cream-white coat, black nose, eyes and
                  claws. ~2.3 m nose to tail, 1.25 m at the shoulder.

Run headless (Blender 4.5 LTS):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/Wildlife/build_m6b_animals.py -- [--fast] [--no-render]

Outputs (gitignored): Data/Hunt/seal_pup.glb, Data/Hunt/white_bear.glb, Data/Hunt/Previews/{seal_pup,white_bear}.png.
Conventions: Z up, the animal faces +X, origin on the ground under its middle.
"""
import bpy
import math
import os
import sys
import time
from mathutils import Vector, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(REPO, 'Data', 'Hunt')
PREV = os.path.join(OUT, 'Previews')
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
FAST = '--fast' in ARGV
TEX = 512 if FAST else 1024
T0 = time.time()
V = Vector


def log(*a):
    print('[m6b-animals %5.1fs]' % (time.time() - T0), *a, flush=True)


def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def metaball_mesh(name, elems, res, voxel, target_tris):
    mb = bpy.data.metaballs.new(name)
    mb.resolution = res
    mb.render_resolution = res
    mb.threshold = 0.6
    ob = link(bpy.data.objects.new(name, mb))
    s = 2.0
    k = math.sqrt(1.0 - (mb.threshold / s) ** (1.0 / 3.0))
    for kind, a, b, c in elems:
        if kind == 'ell':
            e = mb.elements.new(type='ELLIPSOID')
            e.co = V(a)
            e.radius = 1.0 / k
            e.size_x, e.size_y, e.size_z = b
            e.rotation = Euler(c).to_quaternion()
        else:
            a, b = V(a), V(b)
            e = mb.elements.new(type='CAPSULE')
            e.co = (a + b) * 0.5
            d = b - a
            e.radius = c / k
            e.size_x = d.length * 0.5
            e.rotation = d.normalized().to_track_quat('X', 'Z')
        e.stiffness = s
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    body = link(bpy.data.objects.new(name, me))
    bpy.data.objects.remove(ob)
    bpy.context.view_layer.objects.active = body
    for o in bpy.context.scene.objects:
        o.select_set(o == body)
    rm = body.modifiers.new('rm', 'REMESH')
    rm.mode = 'VOXEL'
    rm.voxel_size = voxel
    bpy.ops.object.modifier_apply(modifier='rm')
    sm = body.modifiers.new('sm', 'CORRECTIVE_SMOOTH')
    sm.iterations = 6
    sm.use_only_smooth = True
    bpy.ops.object.modifier_apply(modifier='sm')
    # fur: a soft ragged displacement
    tex = bpy.data.textures.new(name + '_fur', 'CLOUDS')
    tex.noise_scale = voxel * 2.2
    dp = body.modifiers.new('fur', 'DISPLACE')
    dp.texture = tex
    dp.strength = voxel * 0.7
    dp.mid_level = 0.5
    bpy.ops.object.modifier_apply(modifier='fur')
    dec = body.modifiers.new('dec', 'DECIMATE')
    dec.ratio = min(1.0, target_tris / max(1, len(body.data.polygons)))
    bpy.ops.object.modifier_apply(modifier='dec')
    for p in body.data.polygons:
        p.use_smooth = True
    body.data.name = name
    return body


def coat(name, base, spots):
    """A fur material in object space: base colour with soft value noise, darker spots (eyes, nose, claws) at points."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    for n in list(N):
        N.remove(n)
    out = N.new('ShaderNodeOutputMaterial')
    b = N.new('ShaderNodeBsdfPrincipled')
    L.new(b.outputs[0], out.inputs[0])
    tc = N.new('ShaderNodeTexCoord')
    noise = N.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 40.0
    noise.inputs['Detail'].default_value = 8.0
    L.new(tc.outputs['Object'], noise.inputs['Vector'])
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (base[0] * 0.8, base[1] * 0.8, base[2] * 0.78, 1)
    ramp.color_ramp.elements[1].color = (base[0], base[1], base[2], 1)
    L.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    col = ramp.outputs['Color']
    rough = None
    for (p, r0, r1, rgb, rgh) in spots:
        d = N.new('ShaderNodeVectorMath')
        d.operation = 'DISTANCE'
        L.new(tc.outputs['Object'], d.inputs[0])
        d.inputs[1].default_value = p
        mr = N.new('ShaderNodeMapRange')
        mr.interpolation_type = 'SMOOTHSTEP'
        mr.inputs['From Min'].default_value = r0
        mr.inputs['From Max'].default_value = r1
        mr.inputs['To Min'].default_value = 1.0
        mr.inputs['To Max'].default_value = 0.0
        L.new(d.outputs['Value'], mr.inputs['Value'])
        mix = N.new('ShaderNodeMix')
        mix.data_type = 'RGBA'
        L.new(mr.outputs[0], mix.inputs['Factor'])
        L.new(col, mix.inputs[6])
        mix.inputs[7].default_value = (rgb[0], rgb[1], rgb[2], 1)
        col = mix.outputs[2]
    L.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.85
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.4
    n2 = N.new('ShaderNodeTexNoise')
    n2.inputs['Scale'].default_value = 160.0
    n2.inputs['Detail'].default_value = 4.0
    L.new(tc.outputs['Object'], n2.inputs['Vector'])
    L.new(n2.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs[0], b.inputs['Normal'])
    return m


def bake_to_images(ob, mat, prefix):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 8 if FAST else 16
    sc.cycles.device = 'CPU'
    bpy.context.view_layer.objects.active = ob
    for o in sc.objects:
        o.select_set(o == ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.005)
    bpy.ops.object.mode_set(mode='OBJECT')
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    nt = mat.node_tree
    imgs = {}
    for k, nonc in (('BaseColor', False), ('Normal', True)):
        im = bpy.data.images.new(prefix + '_' + k, TEX, TEX, alpha=False)
        im.colorspace_settings.name = 'Non-Color' if nonc else 'sRGB'
        imgs[k] = im
    node = nt.nodes.new('ShaderNodeTexImage')
    nt.nodes.active = node
    node.image = imgs['BaseColor']
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, margin=6, use_clear=True)
    node.image = imgs['Normal']
    bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT', margin=6, use_clear=True)
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(b.outputs[0], out.inputs[0])
    tb = nt.nodes.new('ShaderNodeTexImage')
    tb.image = imgs['BaseColor']
    nt.links.new(tb.outputs[0], b.inputs['Base Color'])
    tn = nt.nodes.new('ShaderNodeTexImage')
    tn.image = imgs['Normal']
    nm = nt.nodes.new('ShaderNodeNormalMap')
    nt.links.new(tn.outputs[0], nm.inputs['Color'])
    nt.links.new(nm.outputs[0], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = 0.85
    log('baked', prefix)


def seal_pup():
    E = [
        ('ell', (0.0, 0, 0.16), (0.34, 0.2, 0.16), (0, 0, 0)),          # the round body (a fat pup)
        ('ell', (0.16, 0, 0.17), (0.2, 0.19, 0.155), (0, 0, 0)),
        ('ell', (-0.26, 0, 0.11), (0.18, 0.13, 0.1), (0, 0, 0)),        # the tapering hind body
        ('cap', (0.3, 0, 0.2), (0.4, 0, 0.27), 0.1),                    # neck, lifted
        ('ell', (0.45, 0, 0.29), (0.11, 0.095, 0.09), (0, math.radians(-10), 0)),    # head: round, dog-like
        ('ell', (0.55, 0, 0.265), (0.05, 0.048, 0.042), (0, math.radians(-15), 0)),  # muzzle
    ]
    for s in (1, -1):
        E.append(('ell', (0.17, 0.19 * s, 0.07), (0.1, 0.03, 0.05), (math.radians(20 * s), math.radians(30), 0)))   # foreflippers
        E.append(('ell', (-0.47, 0.07 * s, 0.05), (0.11, 0.055, 0.02), (0, math.radians(-10), math.radians(15 * s))))   # hind flippers
    ob = metaball_mesh('seal_pup', E, 0.012 if FAST else 0.008, 0.012 if FAST else 0.0075, 9000)
    spots = []
    for s in (1, -1):
        spots.append(((0.5, 0.062 * s, 0.315), 0.024, 0.033, (0.01, 0.01, 0.012), 0.2))   # big dark eyes
    spots.append(((0.6, 0, 0.27), 0.018, 0.03, (0.03, 0.025, 0.025), 0.4))               # nose
    for s in (1, -1):
        spots.append(((0.555, 0.03 * s, 0.25), 0.003, 0.008, (0.08, 0.07, 0.07), 0.7))     # whisker pads
    m = coat('seal_pup_coat', (0.72, 0.71, 0.66), spots)
    bake_to_images(ob, m, 'T_SealPup')
    return ob


def white_bear():
    S = 1.0
    E = [
        ('ell', (0.0, 0, 0.95), (0.62, 0.38, 0.42), (0, 0, 0)),           # barrel
        ('ell', (-0.42, 0, 0.98), (0.36, 0.36, 0.42), (0, 0, 0)),         # heavy rump (higher than the shoulder)
        ('ell', (0.42, 0, 0.92), (0.32, 0.34, 0.4), (0, 0, 0)),           # shoulders
        ('cap', (0.62, 0, 0.98), (1.0, 0, 0.82), 0.2),                    # the long neck, low
        ('ell', (1.12, 0, 0.78), (0.2, 0.15, 0.15), (0, math.radians(18), 0)),   # head (small, long)
        ('cap', (1.18, 0, 0.75), (1.36, 0, 0.66), 0.075),                 # muzzle (Roman nose)
        ('ell', (-0.82, 0, 0.98), (0.08, 0.08, 0.08), (0, 0, 0)),         # tail
    ]
    for s in (1, -1):
        E.append(('cap', (0.45, 0.22 * s, 0.85), (0.5, 0.22 * s, 0.12), 0.14))    # forelegs: thick
        E.append(('ell', (0.58, 0.23 * s, 0.07), (0.17, 0.12, 0.07), (0, 0, 0)))    # great forepaws
        E.append(('cap', (-0.45, 0.22 * s, 0.9), (-0.42, 0.22 * s, 0.14), 0.16))   # hind legs
        E.append(('ell', (-0.33, 0.23 * s, 0.07), (0.2, 0.12, 0.07), (0, 0, 0)))    # hind paws (plantigrade)
        E.append(('ell', (1.06, 0.12 * s, 0.9), (0.04, 0.03, 0.04), (0, 0, 0)))     # small ears
    ob = metaball_mesh('white_bear', [(k, tuple(c * S for c in a) if k == 'ell' or k == 'cap' else a, b, c) for (k, a, b, c) in E],
                       0.03 if FAST else 0.02, 0.026 if FAST else 0.017, 16000)
    spots = []
    for s in (1, -1):
        spots.append(((1.2, 0.075 * s, 0.84), 0.016, 0.026, (0.01, 0.01, 0.01), 0.3))      # eyes
    spots.append(((1.41, 0, 0.67), 0.04, 0.06, (0.012, 0.012, 0.014), 0.3))                 # the black nose
    for px, sx in ((0.7, 1), (-0.17, 1)):
        for s in (1, -1):
            for k in range(5):
                spots.append(((px + 0.05, (0.15 + 0.035 * k) * s * 0.9 + 0.08 * s, 0.03), 0.008, 0.02, (0.02, 0.02, 0.02), 0.5))   # claws
    m = coat('white_bear_coat', (0.62, 0.58, 0.47), spots)
    bake_to_images(ob, m, 'T_WhiteBear')
    return ob


def export(ob, path):
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format='GLB', export_yup=True, export_apply=True,
                              export_image_format='AUTO', export_materials='EXPORT')
    log('exported', path, sum(len(p.vertices) - 2 for p in ob.data.polygons), 'tris')


def preview(ob, path, dist):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y = 900, 560
    if not sc.world:
        w = bpy.data.worlds.new('w')
        sc.world = w
        w.use_nodes = True
        w.node_tree.nodes['Background'].inputs[0].default_value = (0.45, 0.5, 0.58, 1)
        sun = link(bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')))
        sun.rotation_euler = (math.radians(45), 0, math.radians(-30))
        sun.data.energy = 3.0
        cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
        sc.camera = cam
    for o in sc.objects:
        if o.type == 'MESH':
            o.hide_render = o is not ob
    cam = sc.camera
    bpy.context.view_layer.update()
    bb = [ob.matrix_world @ V(c) for c in ob.bound_box]
    c = sum(bb, V()) / 8
    cam.location = c + V((dist * 0.8, -dist, dist * 0.45))
    cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(PREV, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    pup = seal_pup()
    bear = white_bear()
    export(pup, os.path.join(OUT, 'seal_pup.glb'))
    export(bear, os.path.join(OUT, 'white_bear.glb'))
    if '--no-render' not in ARGV:
        bear.location = (6, 0, 0)
        preview(pup, os.path.join(PREV, 'seal_pup.png'), 1.6)
        bear.location = (0, 0, 0)
        pup.location = (6, 0, 0)
        preview(bear, os.path.join(PREV, 'white_bear.png'), 3.6)


main()

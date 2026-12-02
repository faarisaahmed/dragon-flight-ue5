"""
The Tíund's elkhounds (ROADMAP M6; Docs/Design/IMPL_M6.md §3.4): one Norwegian elkhound built from scratch in
Blender (no downloads, no purchases): a rigged, skinned quadruped with a baked coat. Hríð, Él and Þoka are this
dog at three sizes and coat tints (ADragonHound sets them); the game animates it procedurally (no clips).

Run headless (Blender 4.5 LTS):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/Hound/build_hound.py -- [--no-render] [--no-export] [--fast]

Outputs (FBX, PNG and previews are gitignored; regenerate with this script; Tools/mini.sh hound-assets copies them):
  Data/Hound/SK_Elkhound_LOD0.fbx, SK_Elkhound_LOD1.fbx    skinned mesh + armature (FBX, the people's export flags)
  Data/Hound/T_Elkhound_BaseColor.png, _ORM.png, _Normal.png (1024; OpenGL normal: the builder flips green)
  Data/Hound/Previews/elkhound.png                          Eevee contact sheet (side, 3/4, front, a trot pose, a bay pose)
  Tools/Hound/hound_stats.json (tracked)                    triangles, bones, rest landmarks the game's rig reads

Anatomy (metres, life size, a male of 51 cm at the withers, ~23 kg): square body, deep chest, a thick ruff, pricked
pointed ears, black muzzle and ears, a grey coat with a darker saddle of black-tipped guard hairs over silver
undercoat, light legs, belly and breeches, and a thick tail curled tight over the back. Conventions: Z up, the dog
faces +X, its left side is +Y; the origin is the ground under its middle. Bone names are the contract with
Source/DragonFlight/Private/DragonHound.cpp (root, pelvis, spine_01, spine_02, chest, neck_01, neck_02, head, jaw,
ear_l/r, tail_01..04, thigh/shin/foot/toe_h_l/r, scapula/upperarm/forearm/hand/toe_f_l/r).
"""
import bpy
import bmesh
import json
import math
import os
import sys
import time
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(REPO, 'Data', 'Hound')
PREV = os.path.join(OUT, 'Previews')
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
FAST = '--fast' in ARGV
T0 = time.time()
TEX = 512 if FAST else 1024


def log(*a):
    print('[hound %5.1fs]' % (time.time() - T0), *a, flush=True)


V = Vector

# --- the skeleton: bone (head, tail, parent). Left side +Y; the right side mirrors. -----------------------------
SPINE = [
    ('root', V((0.0, 0, 0.0)), V((0.10, 0, 0.0)), None),
    ('pelvis', V((-0.19, 0, 0.425)), V((-0.05, 0, 0.44)), 'root'),
    ('spine_01', V((-0.05, 0, 0.44)), V((0.07, 0, 0.452)), 'pelvis'),
    ('spine_02', V((0.07, 0, 0.452)), V((0.17, 0, 0.462)), 'spine_01'),
    ('chest', V((0.17, 0, 0.462)), V((0.27, 0, 0.47)), 'spine_02'),
    ('neck_01', V((0.27, 0, 0.47)), V((0.325, 0, 0.535)), 'chest'),
    ('neck_02', V((0.325, 0, 0.535)), V((0.372, 0, 0.585)), 'neck_01'),
    ('head', V((0.372, 0, 0.585)), V((0.472, 0, 0.6)), 'neck_02'),
    ('jaw', V((0.418, 0, 0.567)), V((0.523, 0, 0.55)), 'head'),
    ('tail_01', V((-0.235, 0, 0.462)), V((-0.268, 0, 0.515)), 'pelvis'),
    ('tail_02', V((-0.268, 0, 0.515)), V((-0.255, 0.004, 0.57)), 'tail_01'),
    ('tail_03', V((-0.255, 0.004, 0.57)), V((-0.17, 0.014, 0.594)), 'tail_02'),
    ('tail_04', V((-0.17, 0.014, 0.594)), V((-0.125, 0.034, 0.53)), 'tail_03'),
]
SIDE = [  # left; mirrored for _r
    ('ear', V((0.381, 0.046, 0.642)), V((0.374, 0.06, 0.718)), 'head'),
    ('scapula', V((0.195, 0.058, 0.50)), V((0.238, 0.074, 0.40)), 'chest'),
    ('upperarm', V((0.238, 0.074, 0.40)), V((0.172, 0.084, 0.272)), 'scapula'),
    ('forearm', V((0.172, 0.084, 0.272)), V((0.182, 0.074, 0.088)), 'upperarm'),
    ('hand', V((0.182, 0.074, 0.088)), V((0.198, 0.071, 0.034)), 'forearm'),
    ('toe_f', V((0.198, 0.071, 0.034)), V((0.252, 0.071, 0.014)), 'hand'),
    ('thigh', V((-0.198, 0.07, 0.405)), V((-0.122, 0.086, 0.252)), 'pelvis'),
    ('shin', V((-0.122, 0.086, 0.252)), V((-0.248, 0.076, 0.124)), 'thigh'),
    ('foot', V((-0.248, 0.076, 0.124)), V((-0.236, 0.071, 0.034)), 'shin'),
    ('toe_h', V((-0.236, 0.071, 0.034)), V((-0.19, 0.071, 0.014)), 'foot'),
]


def mirror(v):
    return V((v.x, -v.y, v.z))


def bones():
    out = list(SPINE)
    for side, sgn in (('l', 1), ('r', -1)):
        for n, h, t, p in SIDE:
            hh = h if sgn > 0 else mirror(h)
            tt = t if sgn > 0 else mirror(t)
            pp = p if p in ('head', 'chest', 'pelvis') else p + '_' + side
            out.append((n + '_' + side, hh, tt, pp))
    return out


# --- the body: metaballs (muscle masses that blend), then a voxel remesh ------------------------------------------

def metaball_body():
    mb = bpy.data.metaballs.new('elk_meta')
    mb.resolution = 0.010 if FAST else 0.0065
    mb.render_resolution = mb.resolution
    mb.threshold = 0.6
    ob = bpy.data.objects.new('elk_meta', mb)
    bpy.context.scene.collection.objects.link(ob)
    # A metaball of radius r and stiffness s, alone, has its surface where s*(1-(d/r)^2)^3... = threshold: calibrate
    # by the field's form: field f(d) = s * (1 - d^2/r^2)^3 for d < r (Blender's "ball" falloff). Solve for the
    # surface radius of one element so the numbers below can be the dog's real half-widths.
    s = 2.0
    k = math.sqrt(1.0 - (mb.threshold / s) ** (1.0 / 3.0))   # surface at d = k * r

    def ell(c, half, rot=(0, 0, 0), stiff=s):
        e = mb.elements.new(type='ELLIPSOID')
        e.co = V(c)
        e.radius = 1.0 / k
        e.size_x, e.size_y, e.size_z = half
        e.rotation = Vector(rot).to_track_quat('X', 'Z') if isinstance(rot, Vector) else _euler_q(rot)
        e.stiffness = stiff
        return e

    def cap(a, b, r, stiff=s):
        a, b = V(a), V(b)
        e = mb.elements.new(type='CAPSULE')
        e.co = (a + b) * 0.5
        d = b - a
        e.radius = r / k
        e.size_x = d.length * 0.5
        e.rotation = d.normalized().to_track_quat('X', 'Z')
        e.stiffness = stiff
        return e

    # trunk: a deep chest, a tucked loin, a strong croup
    ell((0.165, 0, 0.385), (0.125, 0.098, 0.128))     # chest, down to the elbows
    ell((0.06, 0, 0.395), (0.11, 0.094, 0.105))       # ribs
    ell((-0.065, 0, 0.415), (0.095, 0.08, 0.072))     # loin (the tuck under it)
    ell((-0.175, 0, 0.415), (0.095, 0.088, 0.085))    # croup
    ell((0.265, 0, 0.36), (0.05, 0.072, 0.075))       # prosternum
    for sgn in (1, -1):
        ell((-0.158, 0.05 * sgn, 0.385), (0.07, 0.036, 0.072))    # haunch / thigh muscle
        ell((0.2, 0.058 * sgn, 0.405), (0.065, 0.042, 0.095))      # shoulder
        ell((-0.215, 0.06 * sgn, 0.305), (0.034, 0.03, 0.062))    # breeches (the fluff behind the thigh)
    # neck and the ruff (a thick collar of coat)
    cap((0.25, 0, 0.45), (0.355, 0, 0.56), 0.07)
    ell((0.285, 0, 0.47), (0.09, 0.104, 0.1))
    ell((0.35, 0, 0.525), (0.052, 0.066, 0.058))         # the throat under the ruff
    # head: a wedge, broad between the ears, the stop marked, a tapering muzzle
    ell((0.398, 0, 0.607), (0.062, 0.058, 0.052))
    for sgn in (1, -1):
        ell((0.423, 0.031 * sgn, 0.59), (0.038, 0.029, 0.033))
    cap((0.44, 0, 0.589), (0.5, 0, 0.578), 0.031)
    cap((0.5, 0, 0.578), (0.536, 0, 0.572), 0.022)
    ell((0.544, 0, 0.574), (0.016, 0.017, 0.015))      # nose
    cap((0.433, 0, 0.56), (0.513, 0, 0.552), 0.019)    # lower jaw
    # legs (short coat, clean bone)
    for sgn in (1, -1):
        y = sgn
        cap((0.235, 0.07 * y, 0.405), (0.172, 0.082 * y, 0.275), 0.046)
        cap((0.172, 0.08 * y, 0.27), (0.18, 0.074 * y, 0.095), 0.021)
        cap((0.18, 0.073 * y, 0.095), (0.197, 0.071 * y, 0.038), 0.0165)
        ell((0.212, 0.071 * y, 0.022), (0.031, 0.024, 0.019))
        cap((-0.196, 0.068 * y, 0.385), (-0.122, 0.084 * y, 0.255), 0.06)
        cap((-0.122, 0.084 * y, 0.255), (-0.246, 0.076 * y, 0.126), 0.027)
        cap((-0.246, 0.075 * y, 0.126), (-0.236, 0.071 * y, 0.04), 0.0155)
        ell((-0.216, 0.071 * y, 0.022), (0.031, 0.024, 0.019))
    # the tail: thick, curled tight over the back
    pts = [V((-0.235, 0, 0.462)), V((-0.268, 0, 0.515)), V((-0.255, 0.004, 0.57)), V((-0.205, 0.01, 0.597)),
           V((-0.15, 0.02, 0.578)), V((-0.125, 0.034, 0.53))]
    rs = [0.038, 0.046, 0.052, 0.05, 0.042, 0.03]
    for i in range(len(pts) - 1):
        cap(pts[i], pts[i + 1], rs[i])
    return ob


def _euler_q(rot):
    from mathutils import Euler
    return Euler(rot).to_quaternion()


def ear_mesh(sgn):
    """A pricked, pointed ear: a thin cupped triangle with thickness, opening forward."""
    bm = bmesh.new()
    base_c = V((0.381, 0.046 * sgn, 0.636))
    tip = V((0.374, 0.06 * sgn, 0.718))
    w, d = 0.036, 0.026
    ring = []
    for i in range(8):
        a = 2 * math.pi * i / 8
        # wide side to side, shallow front to back; the front face cupped in
        p = base_c + V((math.cos(a) * d * (0.6 if math.cos(a) > 0 else 1.0), math.sin(a) * w, 0.0))
        ring.append(bm.verts.new(p))
    mid = [bm.verts.new(base_c.lerp(tip, 0.55) + (v.co - base_c) * 0.5 + V((0.004, 0, 0))) for v in ring]
    t = bm.verts.new(tip)
    for i in range(8):
        j = (i + 1) % 8
        bm.faces.new((ring[i], ring[j], mid[j], mid[i]))
        bm.faces.new((mid[i], mid[j], t))
    bm.faces.new(list(reversed(ring)))
    me = bpy.data.meshes.new('ear')
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new('ear', me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def build_mesh():
    meta = metaball_body()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(meta.evaluated_get(dg))
    body = bpy.data.objects.new('SK_Elkhound', me)
    bpy.context.scene.collection.objects.link(body)
    bpy.data.objects.remove(meta)
    log('metaball mesh', len(me.vertices), 'verts')
    ears = [ear_mesh(1), ear_mesh(-1)]
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in [body] + ears:
        o.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    # fuse into one watertight skin
    rm = body.modifiers.new('remesh', 'REMESH')
    rm.mode = 'VOXEL'
    rm.voxel_size = 0.009 if FAST else 0.0055
    rm.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier='remesh')
    sm = body.modifiers.new('smooth', 'CORRECTIVE_SMOOTH')
    sm.iterations = 6
    sm.scale = 1.0
    sm.use_only_smooth = True
    bpy.ops.object.modifier_apply(modifier='smooth')
    # coat: a little ragged, longer over the ruff, the breeches and the tail (displaced along the normal)
    tex = bpy.data.textures.new('coat', 'CLOUDS')
    tex.noise_scale = 0.012
    tex.noise_depth = 2
    vg = body.vertex_groups.new(name='coat')
    for v in body.data.vertices:
        p = v.co
        w = 0.35
        if (p - V((0.29, 0, 0.49))).length < 0.12: w = 1.0                   # ruff
        if p.x < -0.18 and 0.22 < p.z < 0.4: w = max(w, 0.8)                # breeches
        if p.z > 0.5 and p.x < -0.12: w = max(w, 0.9)                        # tail
        if p.z < 0.2 or p.x > 0.42: w = 0.1                                  # legs and face: short and sleek
        vg.add([v.index], w, 'REPLACE')
    dp = body.modifiers.new('coat', 'DISPLACE')
    dp.texture = tex
    dp.strength = 0.0075
    dp.mid_level = 0.45
    dp.vertex_group = 'coat'
    bpy.ops.object.modifier_apply(modifier='coat')
    dec = body.modifiers.new('dec', 'DECIMATE')
    dec.ratio = min(1.0, 15000.0 / max(1, len(body.data.polygons) * 2))
    bpy.ops.object.modifier_apply(modifier='dec')
    for p in body.data.polygons:
        p.use_smooth = True
    log('body', len(body.data.vertices), 'verts', sum(len(p.vertices) - 2 for p in body.data.polygons), 'tris')
    return body


# --- the coat: a procedural material in object space, baked to textures ------------------------------------------

def coat_material():
    m = bpy.data.materials.new('Elkhound_coat')
    m.use_nodes = True
    nt = m.node_tree
    N = nt.nodes
    L = nt.links
    for n in list(N):
        N.remove(n)
    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')
    L.new(bsdf.outputs[0], out.inputs[0])
    tc = N.new('ShaderNodeTexCoord')
    geo = N.new('ShaderNodeNewGeometry')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Object'], sep.inputs[0])
    nsep = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Normal'], nsep.inputs[0])

    def math_node(op, a, b=None, clamp=False):
        n = N.new('ShaderNodeMath')
        n.operation = op
        n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def smooth(x, lo, hi):
        n = N.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        n.inputs['From Min'].default_value = lo
        n.inputs['From Max'].default_value = hi
        L.new(x, n.inputs['Value'])
        return n.outputs[0]

    def dist_to(p, r0, r1):
        """1 near point p (object space), falling to 0 between r0 and r1."""
        vsub = N.new('ShaderNodeVectorMath')
        vsub.operation = 'DISTANCE'
        L.new(tc.outputs['Object'], vsub.inputs[0])
        vsub.inputs[1].default_value = p
        return math_node('SUBTRACT', 1.0, smooth(vsub.outputs['Value'], r0, r1))

    X, Y, Z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    NZ = nsep.outputs[2]
    # the saddle: guard hairs over the back and down the flanks a little, darker toward the spine
    saddle = math_node('MULTIPLY', smooth(Z, 0.36, 0.47), math_node('MULTIPLY', smooth(X, -0.3, -0.2), math_node('SUBTRACT', 1.0, smooth(X, 0.2, 0.3))))
    saddle = math_node('MAXIMUM', saddle, math_node('MULTIPLY', smooth(NZ, 0.2, 0.8), math_node('MULTIPLY', smooth(Z, 0.4, 0.5), 0.8)))
    # light parts: legs, belly, chest front, breeches, under the tail; the cheeks and throat a lighter grey
    light = math_node('MAXIMUM', math_node('SUBTRACT', 1.0, smooth(Z, 0.2, 0.33)), smooth(math_node('MULTIPLY', NZ, -1.0), 0.15, 0.6))
    light = math_node('MAXIMUM', light, math_node('MULTIPLY', smooth(X, 0.25, 0.32), math_node('SUBTRACT', 1.0, smooth(Z, 0.38, 0.46))))
    light = math_node('MAXIMUM', light, math_node('MULTIPLY', math_node('SUBTRACT', 1.0, smooth(X, -0.26, -0.2)), math_node('SUBTRACT', 1.0, smooth(Z, 0.36, 0.42))))
    # black: the muzzle, the ears, the tail's tip and the rims of the eyes
    black = smooth(X, 0.47, 0.52)
    black = math_node('MAXIMUM', black, math_node('MULTIPLY', smooth(Z, 0.65, 0.675), smooth(X, 0.3, 0.34)))
    black = math_node('MAXIMUM', black, dist_to((-0.128, 0.034, 0.535), 0.015, 0.04))
    for sgn in (1, -1):
        black = math_node('MAXIMUM', black, dist_to((0.455, 0.041 * sgn, 0.613), 0.009, 0.016))
    # hair: streaks along the lie of the coat (X, falling down the flanks), salt-and-pepper tips
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (14.0, 90.0, 55.0)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    streak = N.new('ShaderNodeTexNoise')
    streak.inputs['Scale'].default_value = 6.0
    streak.inputs['Detail'].default_value = 8.0
    streak.inputs['Roughness'].default_value = 0.65
    L.new(mp.outputs[0], streak.inputs['Vector'])
    pep = N.new('ShaderNodeTexVoronoi')
    pep.inputs['Scale'].default_value = 420.0
    L.new(tc.outputs['Object'], pep.inputs['Vector'])
    pepper = smooth(pep.outputs['Distance'], 0.05, 0.35)
    # base greys (linear), then the masks
    def col(rgb):
        n = N.new('ShaderNodeRGB')
        n.outputs[0].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        return n.outputs[0]

    def mix(a, b, f):
        n = N.new('ShaderNodeMix')
        n.data_type = 'RGBA'
        L.new(f, n.inputs['Factor'])
        L.new(a, n.inputs[6])
        L.new(b, n.inputs[7])
        return n.outputs[2]

    grey = col((0.095, 0.095, 0.092))
    dark = col((0.017, 0.017, 0.018))
    silver = col((0.2, 0.195, 0.18))
    blk = col((0.012, 0.012, 0.013))
    c = mix(grey, dark, saddle)
    c = mix(c, silver, light)
    c = mix(c, blk, black)
    # streaks and pepper modulate brightness +-
    bright = math_node('ADD', 0.62, math_node('MULTIPLY', streak.outputs['Fac'], 0.6))
    bright = math_node('MULTIPLY', bright, math_node('ADD', 0.55, math_node('MULTIPLY', pepper, 0.45)))
    mul = N.new('ShaderNodeMix')
    mul.data_type = 'RGBA'
    mul.blend_type = 'MULTIPLY'
    mul.inputs['Factor'].default_value = 1.0
    L.new(c, mul.inputs[6])
    comb = N.new('ShaderNodeCombineXYZ')
    for i in range(3):
        L.new(bright, comb.inputs[i])
    L.new(comb.outputs[0], mul.inputs[7])
    L.new(mul.outputs[2], bsdf.inputs['Base Color'])
    # roughness: dry coat; the nose wet and shiny
    rough = math_node('SUBTRACT', 0.86, math_node('MULTIPLY', dist_to((0.546, 0, 0.576), 0.012, 0.022), 0.5))
    L.new(rough, bsdf.inputs['Roughness'])
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.45
    bump.inputs['Distance'].default_value = 0.004
    L.new(streak.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs[0], bsdf.inputs['Normal'])
    return m


def bake_textures(body):
    import numpy as np
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 8 if FAST else 24
    sc.cycles.device = 'CPU'
    # UVs
    bpy.context.view_layer.objects.active = body
    for o in sc.objects:
        o.select_set(o == body)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.006)
    bpy.ops.object.mode_set(mode='OBJECT')
    mat = coat_material()
    body.data.materials.clear()
    body.data.materials.append(mat)
    nt = mat.node_tree
    imgs = {}
    for name, nonc in (('BaseColor', False), ('Normal', True), ('AO', True), ('Rough', True)):
        im = bpy.data.images.new('T_Elkhound_' + name, TEX, TEX, alpha=False, float_buffer=False)
        im.colorspace_settings.name = 'Non-Color' if nonc else 'sRGB'
        imgs[name] = im
    node = nt.nodes.new('ShaderNodeTexImage')
    nt.nodes.active = node

    def bake(kind, im, **kw):
        node.image = im
        bpy.ops.object.bake(type=kind, margin=6, use_clear=True, **kw)
        log('baked', kind, im.name)

    bake('DIFFUSE', imgs['BaseColor'], pass_filter={'COLOR'})
    bake('NORMAL', imgs['Normal'], normal_space='TANGENT')
    bake('AO', imgs['AO'])
    bake('ROUGHNESS', imgs['Rough'])
    os.makedirs(OUT, exist_ok=True)
    paths = {}
    for k in ('BaseColor', 'Normal'):
        p = os.path.join(OUT, 'T_Elkhound_%s.png' % k)
        imgs[k].filepath_raw = p
        imgs[k].file_format = 'PNG'
        imgs[k].save()
        paths[k] = p
    # ORM: R occlusion (lifted: a coat is soft), G roughness, B metal 0
    ao = np.array(imgs['AO'].pixels[:]).reshape(TEX, TEX, 4)
    ro = np.array(imgs['Rough'].pixels[:]).reshape(TEX, TEX, 4)
    orm = np.ones((TEX, TEX, 4))
    orm[..., 0] = 0.35 + 0.65 * ao[..., 0]
    orm[..., 1] = ro[..., 0]
    orm[..., 2] = 0.0
    im = bpy.data.images.new('T_Elkhound_ORM', TEX, TEX, alpha=False)
    im.colorspace_settings.name = 'Non-Color'
    im.pixels[:] = orm.ravel()
    p = os.path.join(OUT, 'T_Elkhound_ORM.png')
    im.filepath_raw = p
    im.file_format = 'PNG'
    im.save()
    paths['ORM'] = p
    # the game-side material reads these: swap the procedural graph for the baked textures (previews and FBX)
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
    tr = nt.nodes.new('ShaderNodeTexImage')
    tr.image = imgs['Rough']
    nt.links.new(tr.outputs[0], b.inputs['Roughness'])
    mat.name = 'elkhound_outfit'   # the builder dresses the slot "<id>_outfit" with M_PersonOutfit
    return paths


# --- the rig ------------------------------------------------------------------------------------------------------

def build_rig(body):
    arm_data = bpy.data.armatures.new('Elkhound_rig')
    rig = bpy.data.objects.new('Elkhound_rig', arm_data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    for o in bpy.context.scene.objects:
        o.select_set(o == rig)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = {}
    for n, h, t, p in bones():
        b = arm_data.edit_bones.new(n)
        b.head, b.tail = h, t
        b.roll = 0.0
        if p:
            b.parent = eb[p]
            b.use_connect = (b.head - eb[p].tail).length < 1e-4
        b.use_deform = n != 'root'
        eb[n] = b
    bpy.ops.object.mode_set(mode='OBJECT')
    # skin: Blender's bone heat; any vertex it leaves unweighted falls back to the nearest bone
    for o in bpy.context.scene.objects:
        o.select_set(o in (body, rig))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    unw = [v.index for v in body.data.vertices if not v.groups]
    if unw:
        log('heat left', len(unw), 'vertices unweighted: nearest-bone fallback')
        segs = [(b.name, rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local) for b in arm_data.bones if b.use_deform]
        for i in unw:
            p = body.data.vertices[i].co
            best, bd = None, 1e9
            for n, a, b2 in segs:
                ab = b2 - a
                t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
                d = (a + ab * t - p).length
                if d < bd:
                    bd, best = d, n
            vg = body.vertex_groups.get(best) or body.vertex_groups.new(name=best)
            vg.add([i], 1.0, 'REPLACE')
    # at most 4 influences, normalised
    bpy.context.view_layer.objects.active = body
    for o in bpy.context.scene.objects:
        o.select_set(o == body)
    bpy.ops.object.vertex_group_limit_total(limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    return rig


def pose(rig, spec):
    """spec: {bone: (rx, ry, rz) degrees, local}. For previews only."""
    for pb in rig.pose.bones:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (0, 0, 0)
    for n, r in spec.items():
        pb = rig.pose.bones.get(n)
        if pb:
            pb.rotation_euler = tuple(math.radians(a) for a in r)
    bpy.context.view_layer.update()


def export(body, rig, path, lod_ratio=None):
    ob = body
    tmp = None
    if lod_ratio:
        tmp = body.copy()
        tmp.data = body.data.copy()
        bpy.context.scene.collection.objects.link(tmp)
        tmp.modifiers.clear()
        d = tmp.modifiers.new('dec', 'DECIMATE')
        d.ratio = lod_ratio
        bpy.context.view_layer.objects.active = tmp
        for o in bpy.context.scene.objects:
            o.select_set(o == tmp)
        bpy.ops.object.modifier_apply(modifier='dec')
        am = tmp.modifiers.new('Armature', 'ARMATURE')
        am.object = rig
        ob = tmp
    for o in bpy.context.scene.objects:
        o.select_set(o in (ob, rig))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, add_leaf_bones=False, bake_anim=False,
                             mesh_smooth_type='FACE', apply_scale_options='FBX_SCALE_UNITS',
                             armature_nodetype='NULL', path_mode='RELATIVE', embed_textures=False,
                             use_armature_deform_only=False)
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    if tmp:
        bpy.data.objects.remove(tmp)
    return tris


def preview(body, rig, path):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y = (960, 540) if FAST else (1600, 900)
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sc.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
    sun.data.energy = 3.5
    w = bpy.data.worlds.new('w')
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.55, 0.6, 0.66, 1)
    w.node_tree.nodes['Background'].inputs[1].default_value = 0.9
    ground = bpy.data.objects.new('ground', bpy.data.meshes.new('g'))
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=4.0)
    bm.to_mesh(ground.data)
    bm.free()
    gm = bpy.data.materials.new('g')
    gm.use_nodes = True
    gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.09, 0.11, 0.06, 1)
    ground.data.materials.append(gm)
    sc.collection.objects.link(ground)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 50
    shots = [
        ('side', (0.0, -2.0, 0.42), (0.0, 0, 0.38), {}),
        ('three_quarter', (1.45, -1.35, 0.8), (0.02, 0, 0.38), {}),
        ('front', (1.9, 0.35, 0.5), (0.1, 0, 0.4), {}),
        ('trot', (0.1, -2.0, 0.45), (0.0, 0, 0.38), {
            'upperarm_l': (0, 0, 28), 'forearm_l': (0, 0, -40), 'thigh_r': (0, 0, -22), 'shin_r': (0, 0, 25),
            'upperarm_r': (0, 0, -20), 'thigh_l': (0, 0, 20), 'neck_01': (0, 0, -8), 'head': (0, 0, -6)}),
        ('bay', (1.3, -1.7, 0.6), (0.05, 0, 0.42), {'neck_01': (0, 0, 22), 'neck_02': (0, 0, 18), 'head': (0, 0, 14), 'jaw': (0, 0, -18)}),
    ]
    paths = []
    for name, loc, look, sp in shots:
        pose(rig, sp)
        cam.location = loc
        d = V(look) - V(loc)
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        p = os.path.join(PREV, 'elkhound_%s.png' % name)
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
    pose(rig, {})
    return paths


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(PREV, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body = build_mesh()
    tex = bake_textures(body)
    rig = build_rig(body)
    stats = {'tool': 'Tools/Hound/build_hound.py', 'licence': 'original (built from scratch in this repo)',
             'withers_m': 0.51, 'bones': [b[0] for b in bones()],
             'rest': {n: [round(c, 4) for c in h] for n, h, t, p in bones()},
             'textures': {k: os.path.relpath(v, REPO) for k, v in tex.items()}}
    if '--no-export' not in ARGV:
        stats['lod0_tris'] = export(body, rig, os.path.join(OUT, 'SK_Elkhound_LOD0.fbx'))
        stats['lod1_tris'] = export(body, rig, os.path.join(OUT, 'SK_Elkhound_LOD1.fbx'), 0.3)
        log('exported', stats['lod0_tris'], stats['lod1_tris'])
        with open(os.path.join(HERE, 'hound_stats.json'), 'w') as f:
            json.dump(stats, f, indent=1, sort_keys=True)
    if '--no-render' not in ARGV:
        for p in preview(body, rig, PREV):
            log('preview', p)


main()

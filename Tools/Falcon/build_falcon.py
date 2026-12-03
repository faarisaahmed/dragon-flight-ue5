"""
The Tíund's gyrfalcons (ROADMAP M6 "Gyrfalcon spotters (rigged bird, also the sea-eagle base)"; Docs/Design/IMPL_M6.md
§12): one white-morph gyrfalcon built from scratch in Blender (no downloads, no purchases), in two forms:

  SK_Gyrfalcon     the flying bird: a skinned mesh on a 21-bone armature, modelled wings spread (the rest pose is the
                   glide), animated in code by ADragonFalcon (flap, glide, wait-on, stoop, the bell's jink)
  gyrfalcon_perched  the bird on a block or a fist, wings folded, upright: a static mesh (the mews' tribute birds,
                   Fǫnn on Ragnfríðr's glove before she is cast off)

Run headless (Blender 4.5 LTS):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/Falcon/build_falcon.py -- [--no-render] [--no-export] [--fast]

Outputs (gitignored; regenerate with this script; Tools/mini.sh hound-assets copies them):
  Data/Falcon/SK_Gyrfalcon_LOD0.fbx, _LOD1.fbx         skinned mesh + armature (the hound's FBX flags)
  Data/Falcon/T_Gyrfalcon_BaseColor.png, _ORM.png, _Normal.png   (1024; OpenGL normal: the builder flips green)
  Data/Hunt/gyrfalcon_perched.glb                      the perched bird, textures embedded (imported with the hunt kit)
  Data/Falcon/Previews/*.png                           Eevee previews (spread from above and below, a flap, perched)
  Tools/Falcon/falcon_stats.json (tracked)             triangles, bones, rest landmarks the game's rig reads

Anatomy (metres, life size; a female gyrfalcon, the bigger bird the austringers fly): 0.58 m long, 1.28 m across the
wings, ~1.7 kg. A deep, broad-based body; long, broad-based, pointed wings (falcon wings: no slotted "fingers"); a long
tail, rounded at the tip; a round head, a short hooked bluish beak with a dark tip and a yellow cere; dark eyes in a
yellow ring; feathered "trousers"; yellow feet. White morph plumage: white, the back, upper wings and tail flecked and
barred with dark slate chevrons and arrowheads, the primaries' tips dark, the underside white with a few dark drops.
Conventions: Z up, the bird faces +X, its left wing is +Y; the flying bird's origin is its centre of mass, the perched
bird's is where its feet grip. Bone names are the contract with Source/DragonFlight/Private/DragonFalcon.cpp.
"""
import bpy
import bmesh
import json
import math
import os
import sys
import time
from mathutils import Vector, Matrix, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(REPO, 'Data', 'Falcon')
PREV = os.path.join(OUT, 'Previews')
HUNT = os.path.join(REPO, 'Data', 'Hunt')
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
FAST = '--fast' in ARGV
T0 = time.time()
TEX = 512 if FAST else 1024
V = Vector


def log(*a):
    print('[falcon %5.1fs]' % (time.time() - T0), *a, flush=True)


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


# --- the skeleton (flight rest pose): bone (head, tail, parent). Left wing +Y; the right mirrors. ----------------------
SPINE = [
    ('root', V((0.0, 0, 0.0)), V((0.06, 0, 0.0)), None),
    ('pelvis', V((-0.085, 0, 0.0)), V((0.0, 0, 0.002)), 'root'),
    ('chest', V((0.0, 0, 0.002)), V((0.105, 0, 0.008)), 'pelvis'),
    ('neck', V((0.105, 0, 0.008)), V((0.158, 0, 0.022)), 'chest'),
    ('head', V((0.158, 0, 0.022)), V((0.236, 0, 0.02)), 'neck'),
    ('tail_01', V((-0.095, 0, 0.004)), V((-0.205, 0, 0.004)), 'pelvis'),
    ('tail_02', V((-0.205, 0, 0.004)), V((-0.335, 0, 0.002)), 'tail_01'),
]
SIDE = [  # left; mirrored for _r
    ('humerus', V((0.035, 0.035, 0.016)), V((0.058, 0.165, 0.02)), 'chest'),
    ('forearm', V((0.058, 0.165, 0.02)), V((0.088, 0.29, 0.024)), 'humerus'),
    ('hand', V((0.088, 0.29, 0.024)), V((0.02, 0.46, 0.03)), 'forearm'),
    ('primaries', V((0.02, 0.46, 0.03)), V((-0.085, 0.635, 0.036)), 'hand'),
    ('thigh', V((-0.03, 0.03, -0.028)), V((-0.062, 0.032, -0.058)), 'pelvis'),
    ('foot', V((-0.062, 0.032, -0.058)), V((-0.115, 0.024, -0.062)), 'thigh'),
]


def mirror(v):
    return V((v.x, -v.y, v.z))


def bones():
    out = list(SPINE)
    for side, sgn in (('l', 1), ('r', -1)):
        for n, h, t, p in SIDE:
            hh = h if sgn > 0 else mirror(h)
            tt = t if sgn > 0 else mirror(t)
            pp = p if p in ('chest', 'pelvis') else p + '_' + side
            out.append((n + '_' + side, hh, tt, pp))
    return out


def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


# --- the body: metaballs -> a voxel remesh (wings, tail and beak are built as their own thin meshes) ------------------

def metaball(name, elems, res):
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
            e.stiffness = s
        else:   # capsule a -> b radius c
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
    out = link(bpy.data.objects.new(name + '_mesh', me))
    bpy.data.objects.remove(ob)
    return out


def remesh(ob, voxel, smooth_iter=5):
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    rm = ob.modifiers.new('remesh', 'REMESH')
    rm.mode = 'VOXEL'
    rm.voxel_size = voxel
    rm.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier='remesh')
    sm = ob.modifiers.new('smooth', 'CORRECTIVE_SMOOTH')
    sm.iterations = smooth_iter
    sm.use_only_smooth = True
    bpy.ops.object.modifier_apply(modifier='smooth')


def body_flight():
    E = [
        ('ell', (0.0, 0, 0.0), (0.118, 0.06, 0.054), (0, math.radians(-3), 0)),        # trunk
        ('ell', (0.052, 0, -0.012), (0.085, 0.066, 0.062), (0, 0, 0)),                 # the deep breast (flight muscle)
        ('ell', (-0.07, 0, 0.0), (0.06, 0.045, 0.04), (0, 0, 0)),                      # rump
        ('ell', (0.06, 0, 0.022), (0.07, 0.07, 0.036), (0, 0, 0)),                     # shoulders (wing roots)
        ('cap', (0.098, 0, 0.008), (0.152, 0, 0.022), 0.04),                           # neck
        ('ell', (0.183, 0, 0.026), (0.046, 0.039, 0.039), (0, math.radians(-5), 0)),    # head
        ('ell', (0.205, 0, 0.018), (0.026, 0.03, 0.025), (0, 0, 0)),                   # cheeks / the face
        ('ell', (-0.038, 0.03, -0.036), (0.042, 0.022, 0.026), (0, math.radians(20), 0)),   # trousers, tucked
        ('ell', (-0.038, -0.03, -0.036), (0.042, 0.022, 0.026), (0, math.radians(20), 0)),
        ('ell', (-0.1, 0, -0.014), (0.05, 0.035, 0.02), (0, 0, 0)),                    # vent / undertail coverts
    ]
    ob = metaball('falcon_body', E, 0.008 if FAST else 0.0045)
    remesh(ob, 0.006 if FAST else 0.0034)
    return ob


def beak_mesh(origin=V((0.222, 0, 0.022)), M=Matrix.Identity(4)):
    """A short hooked raptor beak: a tapered, laterally flattened cone whose upper mandible curls down to a point."""
    bm = bmesh.new()
    n_ring, n_seg = 10, 9
    rings = []
    for i in range(n_seg + 1):
        t = i / n_seg
        # centreline: out along +X, curling down at the end
        ang = math.radians(-8 - 70 * t ** 2.2)
        x = 0.034 * math.sin(math.radians(90) * t) * 1.05
        c = origin + V((x, 0.0, -0.018 * t ** 2.4))
        w = 0.012 * (1.0 - t) ** 0.8 + 0.0012
        h = 0.014 * (1.0 - t) ** 0.7 + 0.0012
        ring = []
        for j in range(n_ring):
            a = 2 * math.pi * j / n_ring
            ring.append(bm.verts.new(M @ (c + V((0.0, math.cos(a) * w, math.sin(a) * h)))))
        rings.append(ring)
    for i in range(n_seg):
        for j in range(n_ring):
            k = (j + 1) % n_ring
            bm.faces.new((rings[i][j], rings[i][k], rings[i + 1][k], rings[i + 1][j]))
    bm.faces.new(list(reversed(rings[0])))
    tip = bm.verts.new(M @ (origin + V((0.037, 0, -0.024))))
    for j in range(n_ring):
        bm.faces.new((rings[-1][j], rings[-1][(j + 1) % n_ring], tip))
    me = bpy.data.meshes.new('beak')
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new('beak', me))


def wing_outline(u):
    """Planform of the left wing at span fraction u (0 root .. 1 tip): (y, x_leading, x_trailing). A falcon's wing:
    broad at the base, long and tapering to a sharp point (the outer primaries longest; no slotted fingers)."""
    y = 0.038 + u * (0.64 - 0.038)
    if u <= 0.42:
        xl = 0.068 + 0.036 * smoothstep(0.0, 0.42, u)
        xt = -0.108 - 0.022 * smoothstep(0.0, 0.3, u)
    else:
        t = (u - 0.42) / 0.58
        xl = 0.104 + (-0.112 - 0.104) * t ** 1.12
        xt = -0.13 + 0.018 * t - 0.02 * math.sin(math.pi * t) * math.sqrt(max(0.0, 1.0 - t))
    # feather tips on the trailing edge: 12 secondaries, 10 primaries (longer, deeper notches)
    if u < 0.42:
        k = u / 0.42 * 12.0
        xt -= 0.006 * (0.5 - 0.5 * math.cos(2 * math.pi * (k % 1.0)))
    elif u < 0.93:
        k = (u - 0.42) / 0.51 * 10.0
        xt -= 0.008 * (1.0 - abs(2.0 * (k % 1.0) - 1.0)) ** 0.6 * (1.0 - (u - 0.42) / 0.6)
    if xt > xl:
        xt = xl = 0.5 * (xt + xl)
    return y, xl, xt


def wing_mesh(sgn):
    bm = bmesh.new()
    NU, NV = 64 if not FAST else 40, 14
    top, bot = [], []
    for i in range(NU + 1):
        u = i / NU
        y, xl, xt = wing_outline(u)
        chord = max(1e-4, xl - xt)
        trow, brow = [], []
        for j in range(NV + 1):
            v = j / NV                               # 0 leading edge .. 1 trailing edge
            x = xl - chord * v
            # an airfoil: thick at 25 % chord, thin to the trailing edge; thinner toward the tip
            th = (0.024 * (1.0 - 0.75 * u)) * (1.4 * math.sqrt(max(0.0, v)) * (1.0 - v) ** 1.2) + 0.0015
            camber = 0.012 * (1.0 - 0.5 * u) * math.sin(math.pi * v)
            dihedral = 0.03 * u ** 1.5 - 0.01 * u
            z = 0.018 + dihedral + camber
            trow.append(bm.verts.new(V((x, sgn * y, z + th * 0.5))))
            brow.append(bm.verts.new(V((x, sgn * y, z - th * 0.5 + 0.004 * math.sin(math.pi * v)))))
        top.append(trow)
        bot.append(brow)
    for i in range(NU):
        for j in range(NV):
            a, b, c, d = top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]
            f = (a, d, c, b) if sgn > 0 else (a, b, c, d)
            bm.faces.new(f)
            a, b, c, d = bot[i][j], bot[i + 1][j], bot[i + 1][j + 1], bot[i][j + 1]
            f = (a, b, c, d) if sgn > 0 else (a, d, c, b)
            bm.faces.new(f)
        # close the leading and trailing edges
        for j in (0, NV):
            a, b, c, d = top[i][j], top[i + 1][j], bot[i + 1][j], bot[i][j]
            f = (a, b, c, d) if (j == 0) == (sgn > 0) else (a, d, c, b)
            bm.faces.new(f)
    # close the root and the tip
    for i in (0, NU):
        ring = [top[i][j] for j in range(NV + 1)] + [bot[i][j] for j in range(NV, -1, -1)]
        try:
            bm.faces.new(ring if (i == 0) != (sgn > 0) else list(reversed(ring)))
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('wing')
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new('wing_%s' % ('l' if sgn > 0 else 'r'), me))


def tail_mesh(spread=1.0):
    """The long tail: a thin fan from the rump, rounded at the tip, 12 rectrices' tips on its edge."""
    bm = bmesh.new()
    NU, NV = 24, 16
    top, bot = [], []
    for i in range(NU + 1):
        u = i / NU                                   # 0 root .. 1 tip
        x = -0.088 - u * 0.25
        hw = (0.034 + 0.05 * u * spread) * (1.0 if u < 0.85 else math.sqrt(max(0.0, 1.0 - ((u - 0.85) / 0.2) ** 2)) * 0.9 + 0.1)
        trow, brow = [], []
        for j in range(NV + 1):
            v = j / NV * 2.0 - 1.0                   # -1 right .. +1 left
            y = v * hw
            # the rounded tip: shorter at the outer feathers, with feather tips
            xx = x - (0.012 * (1.0 - v * v) if u > 0.9 else 0.0)
            if u >= 1.0 - 1e-9:
                k = (v + 1.0) * 6.0
                xx -= 0.004 * (0.5 - 0.5 * math.cos(2 * math.pi * (k % 1.0)))
            th = 0.012 * (1.0 - u) + 0.002
            z = 0.004 - 0.004 * u + 0.003 * (1.0 - v * v)
            trow.append(bm.verts.new(V((xx, y, z + th * 0.5))))
            brow.append(bm.verts.new(V((xx, y, z - th * 0.5))))
        top.append(trow)
        bot.append(brow)
    for i in range(NU):
        for j in range(NV):
            bm.faces.new((top[i][j], top[i][j + 1], top[i + 1][j + 1], top[i + 1][j]))
            bm.faces.new((bot[i][j], bot[i + 1][j], bot[i + 1][j + 1], bot[i][j + 1]))
    for i in range(NU):
        for j in (0, NV):
            try:
                bm.faces.new((top[i][j], top[i + 1][j], bot[i + 1][j], bot[i][j]))
            except ValueError:
                pass
    for j in range(NV):
        try:
            bm.faces.new((top[NU][j], top[NU][j + 1], bot[NU][j + 1], bot[NU][j]))
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('tail')
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new('tail', me))


def feet_mesh(M=Matrix.Identity(4), perched=False):
    """Yellow feet: three toes forward and one back, curled (tucked in flight, gripping on the block)."""
    bm = bmesh.new()

    def capsule(a, b, r, n=6):
        a, b = V(a), V(b)
        d = b - a
        L = d.length
        q = d.normalized().to_track_quat('Z', 'X')
        geom = bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r * 0.7, depth=L)
        T = M @ Matrix.Translation((a + b) * 0.5) @ q.to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=T, verts=geom['verts'])
    for sgn in (1, -1):
        if perched:
            ank = V((0.0, 0.022 * sgn, 0.03))
            capsule(V((0.0, 0.022 * sgn, 0.1)), ank, 0.0065)
            for k, (dx, dy) in enumerate(((0.03, 0.006), (0.034, -0.002), (0.028, -0.01), (-0.022, 0.0))):
                tip = ank + V((dx, dy * sgn, -0.026))
                capsule(ank, tip, 0.0045)
        else:
            ank = V((-0.088, 0.024 * sgn, -0.06))
            for k, (dx, dy) in enumerate(((-0.03, 0.008), (-0.034, 0.0), (-0.03, -0.008), (0.012, 0.0))):
                capsule(ank, ank + V((dx, dy * sgn, -0.006)), 0.0042)
    me = bpy.data.meshes.new('feet')
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new('feet', me))


def join(objs, name):
    for o in bpy.context.scene.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = objs[0]
    ob.name = name
    ob.data.name = name
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def build_flight():
    body = body_flight()
    dec = body.modifiers.new('dec', 'DECIMATE')
    dec.ratio = min(1.0, 9000.0 / max(1, len(body.data.polygons)))
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier='dec')
    parts = [body, wing_mesh(1), wing_mesh(-1), tail_mesh(1.0), beak_mesh(), feet_mesh()]
    ob = join(parts, 'SK_Gyrfalcon')
    log('flight bird', len(ob.data.vertices), 'verts', sum(len(p.vertices) - 2 for p in ob.data.polygons), 'tris')
    return ob


def build_perched_from(flight):
    """The perched bird from the baked flight bird (same UVs and plumage): the wings folded along the back (the hand's
    primaries crossing over the tail, the arm tucked at the shoulder), the body raised ~55 degrees on its feet, the
    neck and head brought back level, the tail hanging. Feet on a perch at the origin."""
    ob = flight.copy()
    ob.data = flight.data.copy()
    ob.modifiers.clear()
    ob.parent = None
    link(ob)
    ob.name = 'gyrfalcon_perched'
    ob.data.name = 'gyrfalcon_perched'
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    up = math.radians(55.0)
    hip = V((-0.02, 0.0, -0.02))
    neck = V((0.11, 0.0, 0.01))
    Rb = Matrix.Rotation(-up, 3, 'Y')               # nose up
    Rh = Matrix.Rotation(up * 0.95, 3, 'Y')         # the head back to level

    def fold(p):
        ay, sgn = abs(p.y), (1.0 if p.y >= 0 else -1.0)
        if ay <= 0.07:
            return p.copy(), 0.0
        u = (ay - 0.038) / (0.64 - 0.038)
        y0, xl, xt = wing_outline(max(0.0, min(1.0, u)))
        c = (xl - p.x) / max(1e-4, xl - xt)         # 0 leading edge .. 1 trailing edge
        dz = p.z - 0.02
        if ay <= 0.29:                             # the arm: tucked against the shoulder and flank
            t = (ay - 0.07) / 0.22
            x = 0.07 - 0.06 * t - 0.1 * c
            y = sgn * (0.058 + 0.012 * t)
            z = 0.03 - 0.05 * c + dz * 0.5
        else:                                      # the hand: primaries along the back to the tail's tip
            t = (ay - 0.29) / 0.35
            x = 0.03 - 0.34 * t - 0.08 * c
            y = sgn * (0.066 - 0.04 * t - 0.012 * c)
            z = 0.032 - 0.045 * c + 0.012 * t + dz * 0.5 + 0.004 * (1.0 - c)
        return V((x, y, z)), 1.0

    for v in ob.data.vertices:
        p, w = fold(v.co)
        if p.x > 0.11 and w == 0.0:                  # head and neck: level again about the neck joint
            p = neck + Rh @ (p - neck)
        if p.x < -0.12 and abs(p.y) < 0.11 and w == 0.0:   # the tail closed a little
            p = V((p.x, p.y * 0.55, p.z))
        p = hip + Rb @ (p - hip)
        v.co = p + V((0.0, 0.0, 0.0))
    # feet: the toes are at the bottom of the trousers after the raise; stand the bird on them
    zmin = min(v.co.z for v in ob.data.vertices if abs(v.co.x) < 0.08)
    for v in ob.data.vertices:
        v.co.z -= zmin
    ob.data.update()
    log('perched bird (folded from the flight bird)', len(ob.data.vertices), 'verts')
    return ob


# --- the plumage: a procedural material in object space (flight frame), baked to textures ---------------------------

def plumage_material(name, P=None):
    """P: the matrix that took the flight frame to this mesh (perched), so the markings follow the bird's own axes."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    for n in list(N):
        N.remove(n)
    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')
    L.new(bsdf.outputs[0], out.inputs[0])
    tc = N.new('ShaderNodeTexCoord')
    geo = N.new('ShaderNodeNewGeometry')
    co = tc.outputs['Object']
    nrm = geo.outputs['Normal']
    if P is not None:
        Pi = P.inverted()
        mp = N.new('ShaderNodeMapping')
        mp.vector_type = 'POINT'
        loc, rot, sc = Pi.decompose()
        mp.inputs['Location'].default_value = loc
        mp.inputs['Rotation'].default_value = rot.to_euler()
        L.new(co, mp.inputs['Vector'])
        co = mp.outputs[0]
        mn = N.new('ShaderNodeVectorTransform')
        mn.vector_type = 'NORMAL'
        mn.convert_from = 'WORLD'
        mn.convert_to = 'OBJECT'
        L.new(nrm, mn.inputs[0])
        mr = N.new('ShaderNodeMapping')
        mr.vector_type = 'NORMAL'
        mr.inputs['Rotation'].default_value = rot.to_euler()
        L.new(mn.outputs[0], mr.inputs['Vector'])
        nrm = mr.outputs[0]
    else:
        mn = N.new('ShaderNodeVectorTransform')
        mn.vector_type = 'NORMAL'
        mn.convert_from = 'WORLD'
        mn.convert_to = 'OBJECT'
        L.new(nrm, mn.inputs[0])
        nrm = mn.outputs[0]
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(co, sep.inputs[0])
    nsep = N.new('ShaderNodeSeparateXYZ')
    L.new(nrm, nsep.inputs[0])
    X, Y, Z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    NZ = nsep.outputs[2]

    def mth(op, a, b=None, clamp=False):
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

    def sm(x, lo, hi):
        n = N.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        n.inputs['From Min'].default_value = lo
        n.inputs['From Max'].default_value = hi
        L.new(x, n.inputs['Value'])
        return n.outputs[0]

    def near(p, r0, r1):
        d = N.new('ShaderNodeVectorMath')
        d.operation = 'DISTANCE'
        L.new(co, d.inputs[0])
        d.inputs[1].default_value = p
        return mth('SUBTRACT', 1.0, sm(d.outputs['Value'], r0, r1))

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

    AY = mth('ABSOLUTE', Y)
    up = sm(NZ, -0.15, 0.35)                     # upper surfaces (the back, the upper wing, the tail's top)
    wing = sm(AY, 0.07, 0.1)
    # the markings: rows of dark bars across the feathers (wave bands along the feather lie), broken into
    # dashes and arrowheads by a coarse voronoi, the dark tips of the scapulars and coverts
    bars_up = N.new('ShaderNodeTexWave')
    bars_up.wave_type = 'BANDS'
    bars_up.bands_direction = 'X'
    bars_up.inputs['Scale'].default_value = 7.0
    bars_up.inputs['Distortion'].default_value = 3.0
    bars_up.inputs['Detail'].default_value = 2.0
    bars_up.inputs['Detail Scale'].default_value = 2.0
    L.new(co, bars_up.inputs['Vector'])
    # (FIX_Pass2) bolder: at 5-50 m the fine dashes greyed out and she read as a white gull with dark wing-tips. A white
    # gyr's back and upper wing are heavily marked: broad slate bars broken into chevrons, the marks bigger and darker
    barsm = sm(bars_up.outputs['Fac'], 0.42, 0.58)
    mpc = N.new('ShaderNodeMapping')
    mpc.inputs['Scale'].default_value = (17.0, 28.0, 17.0)
    L.new(co, mpc.inputs['Vector'])
    vor = N.new('ShaderNodeTexVoronoi')
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs['Randomness'].default_value = 0.85
    L.new(mpc.outputs[0], vor.inputs['Vector'])
    cells = sm(vor.outputs['Distance'], 0.1, 0.22)          # 0 on the cell edges: breaks the bars into dashes
    dashes = mth('MULTIPLY', barsm, cells)
    mpd = N.new('ShaderNodeMapping')
    mpd.inputs['Scale'].default_value = (90.0, 70.0, 90.0)
    L.new(co, mpd.inputs['Vector'])
    vor2 = N.new('ShaderNodeTexVoronoi')
    vor2.inputs['Randomness'].default_value = 0.8
    L.new(mpd.outputs[0], vor2.inputs['Vector'])
    drop = mth('SUBTRACT', 1.0, sm(vor2.outputs['Distance'], 0.07, 0.16))
    bars = N.new('ShaderNodeTexWave')
    bars.wave_type = 'BANDS'
    bars.bands_direction = 'X'
    bars.inputs['Scale'].default_value = 5.5
    bars.inputs['Distortion'].default_value = 0.6
    L.new(co, bars.inputs['Vector'])
    tailm = mth('MULTIPLY', sm(mth('MULTIPLY', X, -1.0), 0.12, 0.14), sm(bars.outputs['Fac'], 0.75, 0.88))
    upper_dens = mth('MULTIPLY', up, mth('ADD', 0.8, mth('MULTIPLY', wing, 0.5)))
    dark_up = mth('MULTIPLY', mth('MAXIMUM', dashes, mth('MULTIPLY', drop, 0.7)), upper_dens)
    under_drops = mth('MULTIPLY', drop, mth('MULTIPLY', mth('SUBTRACT', 1.0, up), mth('MULTIPLY', sm(X, -0.1, 0.0), 0.3)))
    # the primaries' dark tips (outer wing, toward the trailing edge) and the leading edge's grey
    prim = mth('MULTIPLY', sm(AY, 0.46, 0.56), sm(mth('MULTIPLY', X, -1.0), -0.02, 0.04))
    prim = mth('MAXIMUM', prim, mth('MULTIPLY', sm(AY, 0.58, 0.62), 0.9))
    dark = mth('MAXIMUM', dark_up, mth('MAXIMUM', under_drops, mth('MAXIMUM', prim, mth('MULTIPLY', tailm, 0.7))), clamp=True)
    # the head: a white face, a faint malar stripe, fine crown streaks (the drop layer covers it, lighter)
    head = sm(X, 0.13, 0.15)
    malar = mth('MULTIPLY', near((0.198, 0.026, 0.006), 0.006, 0.016), 0.6)
    malar = mth('MAXIMUM', malar, mth('MULTIPLY', near((0.198, -0.026, 0.006), 0.006, 0.016), 0.6))
    dark = mth('MAXIMUM', mth('MULTIPLY', dark, mth('SUBTRACT', 1.0, mth('MULTIPLY', head, 0.55))), malar)
    white = col((0.78, 0.78, 0.76))
    slate = col((0.035, 0.037, 0.045))
    c = mix(white, slate, mth('MINIMUM', mth('MULTIPLY', dark, 1.6), 1.0))
    # yellow: the cere, the eye-ring, the feet; the beak horn-blue with a dark tip; the eye dark brown
    yellow = col((0.75, 0.52, 0.06))
    beakc = col((0.2, 0.23, 0.27))
    beaktip = col((0.03, 0.03, 0.035))
    eye = col((0.03, 0.018, 0.012))
    beakm = sm(X, 0.222, 0.226)
    c = mix(c, beakc, beakm)
    c = mix(c, beaktip, sm(X, 0.246, 0.252))
    cere = mth('MULTIPLY', mth('MULTIPLY', sm(X, 0.218, 0.221), mth('SUBTRACT', 1.0, sm(X, 0.225, 0.228))), sm(Z, 0.024, 0.03))
    c = mix(c, yellow, mth('MULTIPLY', cere, 0.95))
    eyes = mth('MAXIMUM', near((0.197, 0.032, 0.034), 0.006, 0.0085), near((0.197, -0.032, 0.034), 0.006, 0.0085))
    ring = mth('MAXIMUM', near((0.197, 0.032, 0.034), 0.0078, 0.0095), near((0.197, -0.032, 0.034), 0.0078, 0.0095))
    c = mix(c, yellow, mth('MULTIPLY', ring, 0.9))
    c = mix(c, eye, eyes)
    if P is None:
        feet = mth('MULTIPLY', sm(mth('MULTIPLY', Z, -1.0), 0.048, 0.054), sm(mth('MULTIPLY', X, -1.0), 0.07, 0.08))
    else:
        # the perched bird's legs and toes: below the trousers, round the grip (the object's own frame)
        so = N.new('ShaderNodeSeparateXYZ')
        L.new(tc.outputs['Object'], so.inputs[0])
        feet = mth('MULTIPLY', mth('SUBTRACT', 1.0, sm(so.outputs[2], 0.06, 0.07)), mth('SUBTRACT', 1.0, sm(mth('ABSOLUTE', so.outputs[1]), 0.04, 0.05)))
    c = mix(c, yellow, feet)
    L.new(c, bsdf.inputs['Base Color'])
    # feather structure in the normal: rows along the span (coverts), shafts along the chord (flight feathers)
    vane = N.new('ShaderNodeTexWave')
    vane.wave_type = 'BANDS'
    vane.bands_direction = 'Y'
    vane.inputs['Scale'].default_value = 40.0
    vane.inputs['Distortion'].default_value = 1.5
    vane.inputs['Detail'].default_value = 3.0
    L.new(co, vane.inputs['Vector'])
    rows = N.new('ShaderNodeTexWave')
    rows.wave_type = 'BANDS'
    rows.bands_direction = 'X'
    rows.inputs['Scale'].default_value = 26.0
    rows.inputs['Distortion'].default_value = 2.0
    L.new(co, rows.inputs['Vector'])
    hgt = mth('ADD', mth('MULTIPLY', vane.outputs['Fac'], mth('MULTIPLY', wing, 0.6)), mth('MULTIPLY', rows.outputs['Fac'], 0.4))
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35
    bump.inputs['Distance'].default_value = 0.002
    L.new(hgt, bump.inputs['Height'])
    L.new(bump.outputs[0], bsdf.inputs['Normal'])
    rough = mth('SUBTRACT', 0.82, mth('MULTIPLY', mth('MAXIMUM', beakm, eyes), 0.45))
    L.new(rough, bsdf.inputs['Roughness'])
    return m


def bake(ob, mat, prefix, out_dir, glb_slot=None):
    import numpy as np
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 8 if FAST else 20
    sc.cycles.device = 'CPU'
    bpy.context.view_layer.objects.active = ob
    for o in sc.objects:
        o.select_set(o == ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(55), island_margin=0.004)
    bpy.ops.object.mode_set(mode='OBJECT')
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    nt = mat.node_tree
    imgs = {}
    for name, nonc in (('BaseColor', False), ('Normal', True), ('AO', True), ('Rough', True)):
        im = bpy.data.images.new(prefix + '_' + name, TEX, TEX, alpha=False)
        im.colorspace_settings.name = 'Non-Color' if nonc else 'sRGB'
        imgs[name] = im
    node = nt.nodes.new('ShaderNodeTexImage')
    nt.nodes.active = node
    for kind, key, kw in (('DIFFUSE', 'BaseColor', {'pass_filter': {'COLOR'}}), ('NORMAL', 'Normal', {'normal_space': 'TANGENT'}),
                          ('AO', 'AO', {}), ('ROUGHNESS', 'Rough', {})):
        node.image = imgs[key]
        bpy.ops.object.bake(type=kind, margin=6, use_clear=True, **kw)
        log('baked', kind, prefix)
    os.makedirs(out_dir, exist_ok=True)
    ao = np.array(imgs['AO'].pixels[:]).reshape(TEX, TEX, 4)
    ro = np.array(imgs['Rough'].pixels[:]).reshape(TEX, TEX, 4)
    orm = np.ones((TEX, TEX, 4))
    orm[..., 0] = 0.45 + 0.55 * ao[..., 0]
    orm[..., 1] = ro[..., 0]
    orm[..., 2] = 0.0
    im = bpy.data.images.new(prefix + '_ORM', TEX, TEX, alpha=False)
    im.colorspace_settings.name = 'Non-Color'
    im.pixels[:] = orm.ravel()
    imgs['ORM'] = im
    paths = {}
    for k in ('BaseColor', 'Normal', 'ORM'):
        p = os.path.join(out_dir, '%s_%s.png' % (prefix, k))
        imgs[k].filepath_raw = p
        imgs[k].file_format = 'PNG'
        imgs[k].save()
        paths[k] = p
    # swap the procedural graph for the baked textures (previews, the FBX and the glb read these)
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
    tn.image.colorspace_settings.name = 'Non-Color'
    nm = nt.nodes.new('ShaderNodeNormalMap')
    nt.links.new(tn.outputs[0], nm.inputs['Color'])
    nt.links.new(nm.outputs[0], b.inputs['Normal'])
    tr = nt.nodes.new('ShaderNodeTexImage')
    tr.image = imgs['Rough']
    nt.links.new(tr.outputs[0], b.inputs['Roughness'])
    return paths


# --- the rig: analytic weights (the wings are thin, separate shells: bone heat cannot see them) ----------------------

def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-12)))
    return (a + ab * t - p).length, t


def build_rig(body):
    arm = bpy.data.armatures.new('Gyrfalcon_rig')
    rig = link(bpy.data.objects.new('Gyrfalcon_rig', arm))
    bpy.context.view_layer.objects.active = rig
    for o in bpy.context.scene.objects:
        o.select_set(o == rig)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = {}
    for n, h, t, p in bones():
        b = arm.edit_bones.new(n)
        b.head, b.tail = h, t
        b.roll = 0.0
        if p:
            b.parent = eb[p]
            b.use_connect = (b.head - eb[p].tail).length < 1e-4
        b.use_deform = n != 'root'
        eb[n] = b
    bpy.ops.object.mode_set(mode='OBJECT')
    B = {n: (h, t) for n, h, t, p in bones()}
    groups = {n: body.vertex_groups.new(name=n) for n in B if n != 'root'}
    for v in body.data.vertices:
        p = v.co
        ay = abs(p.y)
        s = 'l' if p.y >= 0 else 'r'
        w = {}
        on_wing = ay > 0.07 and -0.16 < p.x < 0.12 and p.z > -0.03
        if on_wing:
            # spanwise bands: humerus | forearm | hand | primaries, blended across each joint
            def band(a, b, x):
                return smoothstep(a, b, x)
            f1 = band(0.15, 0.19, ay)
            f2 = band(0.27, 0.31, ay)
            f3 = band(0.44, 0.49, ay)
            w['humerus_' + s] = (1 - f1)
            w['forearm_' + s] = f1 * (1 - f2)
            w['hand_' + s] = f2 * (1 - f3)
            w['primaries_' + s] = f3
            r = 1.0 - smoothstep(0.07, 0.11, ay)        # the root blends into the chest
            if r > 0:
                for k in list(w):
                    w[k] *= (1 - r)
                w['chest'] = r
        elif p.x < -0.1 and ay < 0.11 and abs(p.z) < 0.03:
            f = smoothstep(-0.17, -0.23, p.x)
            w['tail_01'] = 1 - f
            w['tail_02'] = f
            r = smoothstep(-0.1, -0.13, p.x)
            w['pelvis'] = (1 - r)
            w['tail_01'] *= r
            w['tail_02'] *= r
        elif p.z < -0.045 and p.x < -0.05 and ay < 0.06:
            w['foot_' + s] = 1.0
        else:
            cand = ['pelvis', 'chest', 'neck', 'head', 'thigh_l', 'thigh_r']
            ds = []
            for n in cand:
                d, t = seg_dist(p, B[n][0], B[n][1])
                if n.startswith('thigh'):
                    d *= 1.6
                ds.append((d, n))
            ds.sort()
            (d0, n0), (d1, n1) = ds[0], ds[1]
            a0 = 1.0 / (d0 + 0.004) ** 2
            a1 = 1.0 / (d1 + 0.004) ** 2
            w[n0] = a0 / (a0 + a1)
            w[n1] = a1 / (a0 + a1)
            if p.x > 0.205:
                w = {'head': 1.0}
        tot = sum(w.values()) or 1.0
        for n, x in w.items():
            if x > 1e-4:
                groups[n].add([v.index], x / tot, 'REPLACE')
    mod = body.modifiers.new('Armature', 'ARMATURE')
    mod.object = rig
    body.parent = rig
    return rig


def pose(rig, spec):
    for pb in rig.pose.bones:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (0, 0, 0)
    for n, r in spec.items():
        pb = rig.pose.bones.get(n)
        if pb:
            pb.rotation_euler = tuple(math.radians(a) for a in r)
    bpy.context.view_layer.update()


def export_fbx(body, rig, path, lod_ratio=None):
    ob, tmp = body, None
    if lod_ratio:
        tmp = body.copy()
        tmp.data = body.data.copy()
        link(tmp)
        tmp.modifiers.clear()
        d = tmp.modifiers.new('dec', 'DECIMATE')
        d.ratio = lod_ratio
        bpy.context.view_layer.objects.active = tmp
        for o in bpy.context.scene.objects:
            o.select_set(o == tmp)
        bpy.ops.object.modifier_apply(modifier='dec')
        am = tmp.modifiers.new('Armature', 'ARMATURE')
        am.object = rig
        tmp.parent = rig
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


def export_glb(ob, path):
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format='GLB', export_yup=True,
                              export_apply=True, export_image_format='AUTO', export_materials='EXPORT')


def previews(flight, rig, perched):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y = (800, 450) if FAST else (1400, 800)
    sun = link(bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')))
    sun.rotation_euler = (math.radians(40), math.radians(15), math.radians(-30))
    sun.data.energy = 3.0
    w = bpy.data.worlds.new('w')
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.42, 0.5, 0.62, 1)
    w.node_tree.nodes['Background'].inputs[1].default_value = 1.0
    cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
    sc.camera = cam
    cam.data.lens = 50
    out = []

    def shoot(name, loc, look, show):
        for o in (flight, perched):
            o.hide_render = o is not show
        cam.location = loc
        cam.rotation_euler = (V(look) - V(loc)).to_track_quat('-Z', 'Y').to_euler()
        p = os.path.join(PREV, 'gyrfalcon_%s.png' % name)
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        out.append(p)
    pose(rig, {})
    shoot('above', (-0.45, -1.3, 1.9), (0.0, 0, 0.0), flight)
    shoot('below', (0.35, -1.1, -1.5), (0.0, 0, 0.0), flight)
    shoot('side', (0.0, -1.6, 0.15), (-0.02, 0, 0.0), flight)
    # a downstroke: the humerus down, the hand lagging (DragonFalcon.cpp does this in the game)
    pose(rig, {'humerus_l': (-38, 0, 0), 'forearm_l': (-10, 0, 0), 'hand_l': (8, 0, 0), 'primaries_l': (12, 0, 0),
               'humerus_r': (38, 0, 0), 'forearm_r': (10, 0, 0), 'hand_r': (-8, 0, 0), 'primaries_r': (-12, 0, 0)})
    shoot('flap', (0.9, -1.0, 0.35), (0.0, 0, 0.0), flight)
    pose(rig, {})
    shoot('perched', (0.95, -1.05, 0.45), (0.0, 0, 0.22), perched)
    shoot('perched_back', (-0.9, -0.7, 0.5), (0.0, 0, 0.22), perched)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(PREV, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    flight = build_flight()
    tex = bake(flight, plumage_material('gyrfalcon_outfit'), 'T_Gyrfalcon', OUT)
    flight.data.materials[0].name = 'gyrfalcon_outfit'   # the builder dresses "<id>_outfit" with M_PersonOutfit
    rig = build_rig(flight)
    perched = build_perched_from(flight)
    perched.location = (2.0, 0.0, 0.0)
    stats = {'tool': 'Tools/Falcon/build_falcon.py', 'licence': 'original (built from scratch in this repo)',
             'length_m': 0.58, 'span_m': 1.28, 'bones': [b[0] for b in bones()],
             'rest': {n: [round(c, 4) for c in h] for n, h, t, p in bones()},
             'textures': {k: os.path.relpath(v, REPO) for k, v in tex.items()}}
    if '--no-export' not in ARGV:
        stats['lod0_tris'] = export_fbx(flight, rig, os.path.join(OUT, 'SK_Gyrfalcon_LOD0.fbx'))
        stats['lod1_tris'] = export_fbx(flight, rig, os.path.join(OUT, 'SK_Gyrfalcon_LOD1.fbx'), 0.3)
        loc = perched.location.copy()
        perched.location = (0, 0, 0)
        os.makedirs(HUNT, exist_ok=True)
        export_glb(perched, os.path.join(HUNT, 'gyrfalcon_perched.glb'))
        perched.location = loc
        stats['perched_tris'] = sum(len(p.vertices) - 2 for p in perched.data.polygons)
        log('exported', stats['lod0_tris'], stats['lod1_tris'], stats['perched_tris'])
        with open(os.path.join(HERE, 'falcon_stats.json'), 'w') as f:
            json.dump(stats, f, indent=1, sort_keys=True)
    if '--no-render' not in ARGV:
        perched.location = (0, 0, 0)
        for p in previews(flight, rig, perched):
            log('preview', p)


main()

"""
The lair kit (ROADMAP M4 "Tools/LairKit/build_lair_kit.py (overhang shelter variants; the Kistan overhang for the
Prologue)"; SYS_OpenWorld §6.1; STORY_BIBLE §3.6 "a bracken bed in a cleft about 30 m across, out of the westerly";
Docs/Design/IMPL_M4.md §11.2).

The heightmap cannot make an overhang, so each sleeping place is a small composition of the photoscanned rocks the
game ALREADY has (Poly Haven CC0, imported by the builder into /Game/World/Models: cliffs, rocks, ferns): back walls,
side walls, an overhang slab, a level rock floor, boulders, a fern-fringed bracken bed and a Hoard shelf with eight
sockets. Composing them here (not in C++) lets a preview be rendered and looked at; the game reads only the layout
(Data/World/LairKit.json: piece mesh paths and Blender matrices), so no rock texture is duplicated.

The few things the scans do not have are modelled here and exported for the builder (-AnimalKitOnly):
  Data/LairKit/bracken_bed.glb    last year's bracken pressed into a bed (russet, a little green)
  Data/LairKit/creel.glb          a willow creel with rope handles; origin at the grip loop (his claws)
  Data/LairKit/hoard_<shape>.glb  the keepsakes (DragonLairCore.h Catalogue: lid, cast, basket, tholepin, sinker, bell,
                                  ringpin, rubbing, tuft)

Run headless (Blender 4.5 LTS; needs Data/Downloads/Models from Tools/fetch_assets.py):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/LairKit/build_lair_kit.py -- [--no-render] [--only cleft,coffer]

Outputs: Data/World/LairKit.json (tracked: the layout), Data/LairKit/*.glb and Data/LairKit/Previews/*.png (gitignored).
Frame: metres, Z up, the shelter opens toward +X, the floor's top at z = 0 at the origin (the Places.json place).
UE reads a piece as  S * M * S  (S = diag(1, -1, 1): Interchange brings Blender (x, y, z) back as (x, -y, z)), x100 cm.
"""
import bpy
import bmesh
import json
import math
import os
import random
import sys
import time
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
MODELS = os.path.join(REPO, 'Data', 'Downloads', 'Models')
OUT = os.path.join(REPO, 'Data', 'LairKit')
PREV = os.path.join(OUT, 'Previews')
LAYOUT = os.path.join(REPO, 'Data', 'World', 'LairKit.json')
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
T0 = time.time()


def opt(name, default=None):
    if name in ARGV:
        i = ARGV.index(name)
        return ARGV[i + 1] if i + 1 < len(ARGV) and not ARGV[i + 1].startswith('--') else True
    return default


def log(*a):
    print('[lairkit %6.1fs]' % (time.time() - T0), *a, flush=True)


# ---------------------------------------------------------------------------------------------------------------
# The scanned pieces (as the builder imported them: /Game/World/Models/<group>/<id>/<id>_2k_ue/StaticMeshes/<name>)

SOURCES = {
    'cliff02': ('cliffs', 'coastal_cliff_02'),
    'cliff01': ('cliffs', 'coastal_cliff_01'),
    'cliff04': ('cliffs', 'coastal_cliff_04'),
    'mountain': ('cliffs', 'mountainside'),
    'face01': ('cliffs', 'rock_face_01'),
    'face02': ('cliffs', 'rock_face_02'),
    'slab03': ('rocks', 'coast_rocks_03'),
    'land02': ('rocks', 'coast_land_rocks_02'),
    'land03': ('rocks', 'coast_land_rocks_03'),
    'boulder': ('rocks', 'boulder_01'),
    'moss1': ('rocks', 'rock_moss_set_01'),
    'moss2': ('rocks', 'rock_moss_set_02'),
    'fern': ('ground', 'fern_02'),
}
LOADED = {}      # key -> {node name: (object, ue asset path)}


def load_source(key):
    if key in LOADED:
        return LOADED[key]
    grp, ident = SOURCES[key]
    path = os.path.join(MODELS, grp, ident, ident + '_2k_ue.gltf')
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    with open(path) as f:
        nodes = [n for n in json.load(f)['nodes'] if 'mesh' in n]
    base = '/Game/World/Models/%s/%s/%s_2k_ue/StaticMeshes/' % (grp, ident, ident)
    out = {}
    for o in new:
        # Interchange names a one-mesh file's mesh after the file, a many-mesh file's after each node.
        asset = base + (ident + '_2k_ue' if len(nodes) == 1 else o.name.split('.')[0])
        o.hide_render = True
        o.hide_viewport = True
        for c in o.users_collection:
            c.objects.unlink(o)
        out[o.name.split('.')[0]] = (o, asset)
    LOADED[key] = out
    return out


class Variant:
    def __init__(self, name, note):
        self.name, self.note = name, note
        self.pieces = []     # (key, node, Matrix)
        self.objs = []
        self.bed = (-2.5, 0.0, 0.0, 0.0)
        self.shelf = []      # 8 socket points
        self.size = 30.0
        self.plinth = 9.0    # the runtime's plinth ring radius (rocks under the floor's edge where the slope falls away)

    def add(self, key, node=None, loc=(0, 0, 0), rot_deg=(0, 0, 0), scale=1.0):
        src = load_source(key)
        name = node if node else next(iter(src))
        if name not in src:
            raise SystemExit('lairkit: %s has no node %s (has %s)' % (key, name, list(src)))
        o, asset = src[name]
        sc = scale if isinstance(scale, (tuple, list)) else (scale, scale, scale)
        m = Matrix.Translation(Vector(loc)) @ (Matrix.Rotation(math.radians(rot_deg[2]), 4, 'Z') @ Matrix.Rotation(math.radians(rot_deg[1]), 4, 'Y')
                                               @ Matrix.Rotation(math.radians(rot_deg[0]), 4, 'X')) @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1.0))
        inst = bpy.data.objects.new('%s_%s_%d' % (self.name, key, len(self.pieces)), o.data)
        inst.matrix_world = m
        bpy.context.scene.collection.objects.link(inst)
        self.objs.append(inst)
        self.pieces.append((key, name, asset, m))
        return inst

    def top_at(self, x, y, z0=20.0, only=None):
        """The highest surface of this variant's pieces (or of `only`) at (x, y) (a ray down), or None."""
        dg = bpy.context.evaluated_depsgraph_get()
        best = None
        for o in (only if only else self.objs):
            inv = o.matrix_world.inverted()
            a = inv @ Vector((x, y, z0))
            b = inv @ Vector((x, y, -20.0))
            d = (b - a).normalized()
            ok, loc, nrm, idx = o.ray_cast(a, d, distance=(b - a).length, depsgraph=dg)
            if ok:
                w = o.matrix_world @ loc
                if best is None or w.z > best:
                    best = w.z
        return best


def boulders(v, rng, around, n, spread, zsink=0.4, scale=(0.6, 1.2)):
    nodes = list(load_source('moss1').keys()) + list(load_source('moss2').keys())
    for i in range(n):
        key = 'moss1' if i % 2 == 0 else 'moss2'
        node = rng.choice(list(load_source(key).keys()))
        x = around[0] + rng.uniform(-spread[0], spread[0])
        y = around[1] + rng.uniform(-spread[1], spread[1])
        v.add(key, node, (x, y, -zsink), (rng.uniform(-8, 8), rng.uniform(-8, 8), rng.uniform(0, 360)), rng.uniform(*scale))


def ferns(v, rng, cx, cy, rx, ry, n):
    for i in range(n):
        a = 2 * math.pi * (i + rng.random() * 0.6) / n
        r = rng.uniform(1.0, 1.35)
        node = rng.choice(list(load_source('fern').keys()))
        v.add('fern', node, (cx + math.cos(a) * rx * r, cy + math.sin(a) * ry * r, -0.05), (0, 0, rng.uniform(0, 360)), rng.uniform(1.8, 2.8))


# ---------------------------------------------------------------------------------------------------------------
# The variants. mountainside (10.2 wide x 5.2 deep x 10.5 tall, its scanned face toward -Y, base at z ~ 0) is the
# building block: wall() stands one with its face toward a compass of the frame (alpha deg, 0 = +X, the mouth) and
# lip() lays one face-down as an overhang. coastal_cliff_02 (41 x 8.6 x 10 m, face -Y) gives bulk behind the walls,
# coast_rocks_03 (a 21 x 28 m slab, ~3 m thick, top up) the level floor. Rz(phi) turns the -Y face toward
# (sin phi, -cos phi), so a face toward alpha needs phi = alpha + 90.

MW, MD, MH = 10.2, 5.2, 10.5


def wall(v, x, y, alpha, width, height, depth=5.0, base=-2.0, key='mountain'):
    """A rock wall whose face line is at (x, y), facing alpha, width along the face, buried 2 m."""
    return v.add(key, None, (x, y, base), (0, 0, alpha + 90.0), (width / MW, depth / MD, (height - base) / MH))


def lip(v, x, y, z_bottom, alpha, length, width, thick=4.0):
    """An overhang: a block lying face-down from (x, y) out toward alpha by `length`, its underside at z_bottom."""
    return v.add('mountain', None, (x, y, z_bottom), (90.0, 0, alpha + 90.0), (width / MW, thick / MD, length / MH))


def bulk(v, x, y, alpha, length, height, base=-3.0):
    """coastal_cliff_02 behind a wall for mass from outside (face toward alpha)."""
    return v.add('cliff02', None, (x, y, base), (0, 0, alpha + 90.0), (length / 41.0, 0.7, (height - base) / 10.0))


def floor(v, sx=19.0, sy=21.0, x=-2.0):
    # The level rock floor: the slab's bumpy top at z ~ 0 (its top is ~1.76 m above its origin).
    v.add('slab03', None, (x, 0.0, -1.70), (0, 0, 0), (sx / 21.1, sy / 28.3, 1.0))


def variant_cleft():
    """Mávastakkr: a horseshoe cleft ~22 m across at the mouth, out of the westerly, the bed against the back wall."""
    v = Variant('cleft', 'Mávastakkr: a horseshoe of rock open to the east, an overhang lip over the bed')
    rng = random.Random(11)
    floor(v)
    wall(v, -11.0, 0.0, 0.0, 17.0, 10.5)                 # the back
    wall(v, -8.5, 8.0, -55.0, 9.0, 9.5)                  # the back corners, turned in
    wall(v, -8.5, -8.0, 55.0, 9.0, 9.0)
    wall(v, -1.5, 10.5, -95.0, 12.0, 8.0)                # the sides, a little splayed
    wall(v, -1.5, -10.5, 95.0, 12.0, 7.5)
    lip(v, -11.5, 0.0, 6.8, 0.0, 6.5, 15.0)              # the lip over the back of the cleft
    bulk(v, -15.5, 0.0, 0.0, 26.0, 9.0)
    bulk(v, -4.0, 14.5, -90.0, 20.0, 7.0)
    bulk(v, -4.0, -14.5, 90.0, 20.0, 6.5)
    boulders(v, rng, (-9.5, 6.5), 2, (0.8, 0.8))
    boulders(v, rng, (4.0, -8.5), 3, (3.0, 1.2))
    boulders(v, rng, (4.5, 8.5), 2, (3.0, 1.2))
    v.bed = (-5.5, -0.8, 0.0, 0.0)
    ferns(v, rng, -5.5, -0.8, 4.4, 2.9, 22)
    v.shelf_obj = v.add('moss1', 'rock_moss_set_01_rock03', (-8.6, 5.6, -0.2), (0, 0, 30), 1.3)
    v.size = 24.0
    v.plinth = 11.0
    return v


def variant_needle():
    """Snælda: a ledge high on the needle, a back wall and one wall against the weather, open to the sea."""
    v = Variant('needle', 'Snælda: a narrow ledge, a back wall and a windward wall, open on two sides')
    rng = random.Random(23)
    floor(v, 15.0, 15.0, -1.5)
    wall(v, -7.5, 0.0, 0.0, 14.0, 8.5)
    wall(v, -2.5, 6.5, -90.0, 10.0, 7.0)
    wall(v, -6.0, 5.5, -45.0, 5.0, 8.0)
    bulk(v, -11.0, 0.0, 0.0, 20.0, 7.5)
    boulders(v, rng, (2.5, -5.5), 3, (2.0, 1.0))
    v.bed = (-3.0, -0.5, 0.0, 0.0)
    ferns(v, rng, -3.0, -0.5, 3.6, 2.3, 10)
    v.shelf_obj = v.add('moss1', 'rock_moss_set_01_rock03', (-6.2, -4.0, -0.2), (0, 0, -20), 1.25)
    v.size = 16.0
    v.plinth = 8.5
    return v


def variant_anvil():
    """Steðji: the shelf under an overhang near the top of the stack."""
    v = Variant('anvil', 'Steðji: a shelf under a deep overhang, buttressed at both ends')
    rng = random.Random(37)
    floor(v, 17.0, 20.0)
    wall(v, -9.0, 0.0, 0.0, 18.0, 9.0)
    wall(v, -4.0, 9.0, -90.0, 10.0, 8.5)
    wall(v, -4.0, -9.0, 90.0, 10.0, 8.5)
    lip(v, -9.5, 0.0, 7.0, 0.0, 9.0, 17.0, 4.5)
    bulk(v, -13.5, 0.0, 0.0, 24.0, 10.0)
    boulders(v, rng, (4.0, 0.0), 3, (1.5, 7.0))
    v.bed = (-4.5, 0.0, 0.0, 0.0)
    ferns(v, rng, -4.5, 0.0, 3.8, 2.4, 12)
    v.shelf_obj = v.add('moss1', 'rock_moss_set_01_rock03', (-7.4, -6.4, -0.2), (0, 0, 10), 1.25)
    v.size = 20.0
    v.plinth = 10.0
    return v


def variant_coffer():
    """Kistan (the Prologue): a rock-shelter under an overhang on the east face, opening east over the sea."""
    v = Variant('coffer', 'Kistan: the winter shelter, a deep low overhang, a ledge at the side for the picture stone')
    rng = random.Random(41)
    floor(v, 18.0, 20.0)
    wall(v, -10.0, 0.0, 0.0, 18.0, 7.5)
    wall(v, -4.5, 9.0, -80.0, 11.0, 7.0)
    wall(v, -4.5, -9.0, 80.0, 11.0, 7.0)
    lip(v, -10.5, 0.0, 6.2, 0.0, 12.0, 19.0, 5.0)
    bulk(v, -14.0, 0.0, 0.0, 26.0, 12.0)
    boulders(v, rng, (-8.0, -6.0), 3, (1.2, 1.2))
    v.bed = (-5.5, 1.0, 0.0, 0.0)
    v.shelf_obj = v.add('moss1', 'rock_moss_set_01_rock03', (-8.0, 6.2, -0.2), (0, 0, 40), 1.25)
    v.size = 22.0
    v.plinth = 10.5
    return v


VARIANTS = {'cleft': variant_cleft, 'needle': variant_needle, 'anvil': variant_anvil, 'coffer': variant_coffer}


def shelf_sockets(v):
    """Eight sockets on the shelf rock's top, a 4 x 2 grid, each on the surface (a ray down)."""
    o = v.shelf_obj
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    cx = sum(p.x for p in bb) / 8
    cy = sum(p.y for p in bb) / 8
    yaw = o.matrix_world.to_euler().z
    out = []
    for j in (-1, 1):
        for i in range(4):
            lx, ly = (i - 1.5) * 0.42, j * 0.32
            x = cx + lx * math.cos(yaw) - ly * math.sin(yaw)
            y = cy + lx * math.sin(yaw) + ly * math.cos(yaw)
            z = v.top_at(x, y, only=[o])
            out.append((round(x, 3), round(y, 3), round(z if z is not None else 1.2, 3)))
    return out


# ---------------------------------------------------------------------------------------------------------------
# Modelled meshes

MATS = {
    'bracken_dry': ((0.10, 0.045, 0.016), 0.0, 0.9),     # last year's fronds, rust-brown
    'bracken_green': ((0.045, 0.075, 0.02), 0.0, 0.85),
    'bracken_dark': ((0.05, 0.028, 0.012), 0.0, 0.92),   # older, darker, the stems
    'willow': ((0.30, 0.20, 0.10), 0.0, 0.8),
    'willow_dark': ((0.16, 0.10, 0.05), 0.0, 0.85),
    'rope': ((0.26, 0.22, 0.15), 0.0, 0.9),
    'tar': ((0.025, 0.02, 0.018), 0.0, 0.45),
    'wood': ((0.28, 0.18, 0.10), 0.0, 0.7),
    'clay': ((0.42, 0.30, 0.22), 0.0, 0.85),
    'soapstone': ((0.33, 0.34, 0.31), 0.0, 0.6),
    'brass': ((0.62, 0.45, 0.20), 1.0, 0.35),
    'bronze': ((0.45, 0.30, 0.16), 1.0, 0.4),
    'cloth': ((0.55, 0.50, 0.40), 0.0, 0.9),
    'charcoal': ((0.04, 0.04, 0.04), 0.0, 0.9),
    'fur': ((0.30, 0.30, 0.29), 0.0, 0.95),
}


def mat(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes['Principled BSDF']
    c, met, r = MATS[name]
    bs.inputs['Base Color'].default_value = (c[0], c[1], c[2], 1)
    bs.inputs['Metallic'].default_value = met
    bs.inputs['Roughness'].default_value = r
    return m


def finish(name, bm, mats, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(mat(m))
    for p in me.polygons:
        p.use_smooth = smooth
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def tube(bm, pts, r0, r1, sides, mi):
    """A tapered tube along pts (list of Vector)."""
    rings = []
    n = len(pts)
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        a = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        u = t.cross(a).normalized()
        w = t.cross(u).normalized()
        r = r0 + (r1 - r0) * i / max(1, n - 1)
        rings.append([bm.verts.new(p + (u * math.cos(2 * math.pi * k / sides) + w * math.sin(2 * math.pi * k / sides)) * r) for k in range(sides)])
    for i in range(n - 1):
        for k in range(sides):
            f = bm.faces.new((rings[i][k], rings[i][(k + 1) % sides], rings[i + 1][(k + 1) % sides], rings[i + 1][k]))
            f.material_index = mi
    return rings


def bracken_bed():
    """Last year's bracken, dragged in and pressed flat in the middle where he lies: a 7 x 4.4 m oval of fronds
    (a stem and alternate leaflets each), russet-brown with a little green, heaped at the rim."""
    rng = random.Random(5)
    bm = bmesh.new()
    for i in range(650):
        a = rng.uniform(0, 2 * math.pi)
        rr = math.sqrt(rng.random())
        cx, cy = math.cos(a) * 3.5 * rr, math.sin(a) * 2.2 * rr
        # mostly lying round the oval (dragged in from outside), a few across
        ang = a + math.pi / 2 + rng.uniform(-0.6, 0.6) if rng.random() < 0.7 else rng.uniform(0, 2 * math.pi)
        length = rng.uniform(0.9, 1.7)
        heap = 0.06 + 0.34 * rr ** 2.2          # pressed flat in the middle, piled at the rim
        green = rng.random() < 0.12
        mi = 1 if green else (2 if rng.random() < 0.35 else 0)
        segs = 8
        stem = []
        for sgi in range(segs + 1):
            t = sgi / segs
            px = cx + math.cos(ang) * length * (t - 0.5)
            py = cy + math.sin(ang) * length * (t - 0.5)
            pz = heap * (1.0 - 0.8 * abs(t - 0.5)) + 0.04 + rng.uniform(0.0, 0.05) + 0.06 * math.sin(math.pi * t) * rr
            stem.append(Vector((px, py, pz)))
        # the leaflets: alternate narrow triangles off the stem, shorter toward the tip
        for sgi in range(1, segs):
            t = sgi / segs
            p0 = stem[sgi]
            d = (stem[sgi + 1] - stem[sgi - 1]).normalized()
            side = Vector((-d.y, d.x, 0.0)) * (1 if sgi % 2 else -1)
            ll = 0.30 * (1.0 - 0.7 * t) * rng.uniform(0.8, 1.2)
            tip = p0 + side * ll + d * ll * 0.45 + Vector((0, 0, rng.uniform(-0.03, 0.05)))
            base2 = p0 + d * 0.06
            v0, v1, v2 = bm.verts.new(p0), bm.verts.new(tip), bm.verts.new(base2)
            f = bm.faces.new((v0, v1, v2))
            f.material_index = mi
        # the stem itself, thin
        for sgi in range(segs):
            q0, q1 = stem[sgi], stem[sgi + 1]
            d = (q1 - q0).normalized()
            w = Vector((-d.y, d.x, 0.0)) * 0.008
            f = bm.faces.new((bm.verts.new(q0 + w), bm.verts.new(q0 - w), bm.verts.new(q1 - w), bm.verts.new(q1 + w)))
            f.material_index = 2
    return finish('bracken_bed', bm, ['bracken_dry', 'bracken_green', 'bracken_dark'])


def creel():
    """A willow creel (~1.0 m across, 1.1 m tall) on two rope handles that meet at a grip loop 0.75 m above the rim.
    Origin = the grip (where his foreclaws close), the basket hangs below it."""
    bm = bmesh.new()
    top = -0.75 - 0.05          # rim height below the grip
    h, rb, rt = 1.1, 0.42, 0.52
    zb = top - h
    stakes = 18
    for k in range(stakes):
        a = 2 * math.pi * k / stakes
        p0 = Vector((math.cos(a) * rb, math.sin(a) * rb, zb))
        p1 = Vector((math.cos(a) * rt, math.sin(a) * rt, top + 0.03))
        tube(bm, [p0, (p0 + p1) * 0.5, p1], 0.012, 0.010, 4, 1)
    rows = 26
    for j in range(rows):
        t = (j + 0.5) / rows
        z = zb + t * h
        r = rb + (rt - rb) * t
        pts = []
        for k in range(stakes * 2 + 1):
            a = 2 * math.pi * k / (stakes * 2)
            wob = 0.012 * (1 if (k + j) % 2 == 0 else -1)
            pts.append(Vector((math.cos(a) * (r + wob), math.sin(a) * (r + wob), z)))
        tube(bm, pts, 0.017, 0.017, 4, 0)
    # the rim: a thick rolled border
    rim = [Vector((math.cos(2 * math.pi * k / 40) * (rt + 0.01), math.sin(2 * math.pi * k / 40) * (rt + 0.01), top + 0.02)) for k in range(41)]
    tube(bm, rim, 0.03, 0.03, 6, 1)
    # the base: a woven disc
    ring = [bm.verts.new((math.cos(2 * math.pi * k / 18) * rb, math.sin(2 * math.pi * k / 18) * rb, zb)) for k in range(18)]
    c = bm.verts.new((0, 0, zb - 0.02))
    for k in range(18):
        f = bm.faces.new((ring[(k + 1) % 18], ring[k], c))
        f.material_index = 1
    # two rope handles from opposite sides of the rim up to the grip, and the loop
    for side in (1, -1):
        p0 = Vector((0, side * rt, top + 0.03))
        mid = Vector((0, side * rt * 0.45, top * 0.35))
        tube(bm, [p0, mid, Vector((0, side * 0.04, -0.04))], 0.018, 0.018, 6, 2)
    loop = [Vector((math.cos(2 * math.pi * k / 16) * 0.07, 0.0, 0.03 + math.sin(2 * math.pi * k / 16) * 0.07)) for k in range(17)]
    tube(bm, loop, 0.02, 0.02, 6, 2)
    return finish('creel', bm, ['willow', 'willow_dark', 'rope'])


def hoard_items():
    out = []
    # lid: a tarred wooden disc with a knob
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.16, radius2=0.15, depth=0.03, matrix=Matrix.Translation((0, 0, 0.015)))
    bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.03, matrix=Matrix.Translation((0, 0, 0.04)))
    out.append(finish('hoard_lid', bm, ['tar']))
    # cast: a clay slab with a three-toed print pressed in (raised rim)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((0.42, 0.30, 0.06, 1)) @ Matrix.Translation((0, 0, 0.5)))
    for (x, y, r) in ((-0.06, 0, 0.07), (0.07, 0.07, 0.03), (0.09, 0.0, 0.032), (0.07, -0.07, 0.03)):
        bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=r, radius2=r, depth=0.012, matrix=Matrix.Translation((x, y, 0.062)))
    out.append(finish('hoard_cast', bm, ['clay'], smooth=False))
    # basket: a small gull-egg basket
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.12, radius2=0.17, depth=0.16, matrix=Matrix.Translation((0, 0, 0.08)))
    tube(bm, [Vector((0, -0.17, 0.16)), Vector((0, -0.08, 0.30)), Vector((0, 0.08, 0.30)), Vector((0, 0.17, 0.16))], 0.012, 0.012, 5, 1)
    out.append(finish('hoard_basket', bm, ['willow', 'willow_dark']))
    # tholepin: a carved peg with a small wing
    bm = bmesh.new()
    tube(bm, [Vector((0, 0, 0)), Vector((0, 0, 0.12)), Vector((0, 0, 0.26))], 0.022, 0.016, 8, 0)
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.03, 0, 0.21)) @ Matrix.Diagonal((0.06, 0.008, 0.04, 1)))
    out.append(finish('hoard_tholepin', bm, ['wood']))
    # sinker: a soapstone ring with a cut mark
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=0.08, radius2=0.07, depth=0.06, matrix=Matrix.Translation((0, 0, 0.03)))
    out.append(finish('hoard_sinker', bm, ['soapstone']))
    # bell: a small brass falcon bell on a loop
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=0.035, matrix=Matrix.Translation((0, 0, 0.035)))
    tube(bm, [Vector((0, -0.012, 0.07)), Vector((0, 0, 0.085)), Vector((0, 0.012, 0.07))], 0.004, 0.004, 4, 0)
    out.append(finish('hoard_bell', bm, ['brass']))
    # ringpin: a penannular brooch, its pin across
    bm = bmesh.new()
    ring = [Vector((math.cos(a) * 0.06, math.sin(a) * 0.06, 0.008)) for a in [math.radians(20 + 320 * i / 24) for i in range(25)]]
    tube(bm, ring, 0.008, 0.008, 6, 0)
    tube(bm, [Vector((-0.11, 0.0, 0.01)), Vector((0.09, 0.0, 0.012))], 0.004, 0.002, 5, 0)
    out.append(finish('hoard_ringpin', bm, ['bronze']))
    # rubbing: a rolled scrap of sailcloth with charcoal on it
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.035, radius2=0.035, depth=0.34,
                          matrix=Matrix.Translation((0, 0, 0.035)) @ Matrix.Rotation(math.radians(90), 4, 'Y'))
    out.append(finish('hoard_rubbing', bm, ['cloth']))
    # tuft: a clump of wolf-grey fur from a cloak
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.07, matrix=Matrix.Translation((0, 0, 0.04)) @ Matrix.Diagonal((1.4, 0.9, 0.6, 1)))
    rng = random.Random(3)
    for v in bm.verts:
        v.co += v.normal * rng.uniform(-0.015, 0.02)
    out.append(finish('hoard_tuft', bm, ['fur']))
    return out


def export(o):
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    path = os.path.join(OUT, o.name + '.glb')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_apply=True, export_yup=True,
                              export_materials='EXPORT', export_normals=True, export_extras=False)
    return path


# ---------------------------------------------------------------------------------------------------------------
# Previews

def setup_render():
    sc = bpy.context.scene
    if 'sun' not in bpy.data.objects:
        sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
        sc.collection.objects.link(sun)
        sun.rotation_euler = (math.radians(55), math.radians(-15), math.radians(-40))
        sun.data.energy = 3.5
        w = bpy.data.worlds.new('w')
        sc.world = w
        w.use_nodes = True
        w.node_tree.nodes['Background'].inputs[0].default_value = (0.42, 0.52, 0.66, 1)
        w.node_tree.nodes['Background'].inputs[1].default_value = 0.9
        # a plain ground and a dragon-sized stand-in (8.6 m nose to tail, 3 m to the shoulder) for scale
        bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -0.3))
        g = bpy.context.active_object
        g.name = 'ground'
        gm = bpy.data.materials.new('groundm')
        gm.use_nodes = True
        gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.09, 0.11, 0.06, 1)
        g.data.materials.append(gm)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=(0, 0, 1.4))
        d = bpy.context.active_object
        d.name = 'dragon_scale'
        d.scale = (4.3, 1.4, 1.2)
        dm = bpy.data.materials.new('dragonm')
        dm.use_nodes = True
        dm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.02, 0.02, 0.025, 1)
        d.data.materials.append(dm)
        cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
        sc.collection.objects.link(cam)
        sc.camera = cam
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    return sc


def look(cam, frm, at, lens=24):
    cam.location = frm
    d = Vector(at) - Vector(frm)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens


def render_variant(v, others):
    sc = setup_render()
    for o in others:
        for p in o.objs:
            p.hide_render = True
    for p in v.objs:
        p.hide_render = False
    d = bpy.data.objects['dragon_scale']
    d.location = (v.bed[0], v.bed[1], 1.1)
    cam = sc.camera
    shots = (('front', (30, 14, 7), (-5, 0, 2)), ('high', (24, -20, 26), (-4, 0, 0)), ('top', (0.1, 0, 60), (0, 0, 0)))
    for tag, frm, at in shots:
        look(cam, frm, at, 20 if tag != 'top' else 30)
        sc.render.filepath = os.path.join(PREV, '%s_%s.png' % (v.name, tag))
        bpy.ops.render.render(write_still=True)
        log('preview', sc.render.filepath)


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(PREV, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = opt('--only')
    names = only.split(',') if isinstance(only, str) else list(VARIANTS)
    variants = [VARIANTS[n]() for n in names]
    layout = {'version': 1, 'tool': 'Tools/LairKit/build_lair_kit.py',
              'note': 'Per shelter variant: scanned pieces (UE asset path + Blender 4x4 matrix, row-major, metres; the game applies S*M*S, S=diag(1,-1,1), x100), '
                      'the bed (x, y, z, yaw deg), the Hoard shelf sockets (8 points), size (m), plinth (ring radius for rocks under the floor edge). '
                      'Frame: opens toward +X, floor top z=0 at the place.',
              'variants': {}}
    if os.path.exists(LAYOUT) and only:
        with open(LAYOUT) as f:
            layout['variants'] = json.load(f).get('variants', {})
    for v in variants:
        v.shelf = shelf_sockets(v)
        layout['variants'][v.name] = {
            'note': v.note,
            'pieces': [{'mesh': asset, 'm': [round(m[r][c], 5) for r in range(4) for c in range(4)]} for (key, node, asset, m) in v.pieces],
            'bed': [round(x, 3) for x in v.bed],
            'shelf': v.shelf,
            'size': v.size,
            'plinth': v.plinth,
        }
        log('%s: %d pieces, bed %s, shelf %s' % (v.name, len(v.pieces), v.bed, v.shelf[:2]))
    with open(LAYOUT, 'w') as f:
        json.dump(layout, f, indent=1, ensure_ascii=False)
    log('wrote', LAYOUT)
    kit = [bracken_bed(), creel()] + hoard_items()
    if '--no-export' not in ARGV:
        for o in kit:
            log('exported', export(o))
        stats = {o.name: {'tris': sum(len(p.vertices) - 2 for p in o.data.polygons), 'dims': [round(x, 3) for x in o.dimensions]} for o in kit}
        with open(os.path.join(OUT, 'kit_stats.json'), 'w') as f:
            json.dump(stats, f, indent=1, sort_keys=True)
    if '--no-render' not in ARGV:
        for o in kit:
            o.hide_render = True
        for v in variants:
            # the bed and the shelf items in place, for the preview
            bed = bpy.data.objects['bracken_bed'].copy()
            bpy.context.scene.collection.objects.link(bed)
            bed.location = v.bed[:3]
            bed.hide_render = False
            v.objs.append(bed)
            render_variant(v, [o for o in variants if o is not v])


main()

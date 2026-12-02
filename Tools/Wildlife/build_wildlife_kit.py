"""
The M4b wildlife kit (Docs/Design/IMPL_M4.md §11.1): low-poly northern gannet, black-legged kittiwake and Atlantic
herring for ADragonFlocks' instanced meshes, generated from scratch (no downloads).

Run headless (Blender 4.5 LTS):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/Wildlife/build_wildlife_kit.py -- [--no-render] [--no-export]

Outputs (the .glb and previews are gitignored; regenerate with this script):
  Data/Wildlife/<species>_body.glb, <species>_wing_l.glb, <species>_wing_r.glb   (birds)
  Data/Wildlife/herring_body.glb
  Data/Wildlife/Previews/wildlife.png     an Eevee contact sheet (top, side, wings up and down)
  Data/Wildlife/kit_stats.json            triangles and bounds (tracked)

Conventions: metres at life size, Z up, the bird's bill along +X, origin at the body's middle; a wing's origin is
its shoulder (the instance turns about it), the left wing spans +Y here (UE's -Y after the glTF round trip: UE
Interchange brings Blender (x, y, z) back as (x, -y, z) cm, which keeps the model's handedness). Each colour is its
own material slot (white, buff, black, bill, grey, yellow, back, silver); the builder (-AnimalKitOnly) moves the
slots onto M_VillageSurface with the glTF factors as the tint, so the flocks' instances need no textures.
Shoulders (body frame, metres) are printed and must match Species.json "shoulderM".
"""
import bpy
import bmesh
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(REPO, 'Data', 'Wildlife')
PREV = os.path.join(OUT, 'Previews')
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
T0 = time.time()

COLOURS = {
    # name: (base colour (linear), metallic, roughness)
    'white': ((0.80, 0.80, 0.78), 0.0, 0.75),
    'buff': ((0.86, 0.68, 0.30), 0.0, 0.75),     # the gannet's yellow-buff head
    'black': ((0.025, 0.025, 0.028), 0.0, 0.6),
    'bill': ((0.42, 0.47, 0.55), 0.0, 0.45),     # the gannet's blue-grey dagger
    'grey': ((0.40, 0.44, 0.49), 0.0, 0.75),     # the kittiwake's mantle
    'yellow': ((0.80, 0.68, 0.16), 0.0, 0.45),   # the kittiwake's bill
    'back': ((0.05, 0.11, 0.14), 0.3, 0.35),     # the herring's blue-green back
    'silver': ((0.70, 0.73, 0.76), 0.85, 0.22),  # its flanks: a mirror under the water
}


def log(*a):
    print('[wildlife %5.1fs]' % (time.time() - T0), *a, flush=True)


def material(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes['Principled BSDF']
    c, met, rough = COLOURS[name]
    bs.inputs['Base Color'].default_value = (c[0], c[1], c[2], 1.0)
    bs.inputs['Metallic'].default_value = met
    bs.inputs['Roughness'].default_value = rough
    return m


def new_object(name, bm, mats):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(material(m))
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def loft(bm, sections, ring=12, squash_belly=0.15):
    """A closed body of revolution-ish: sections (x, half-width, half-height, z centre). Returns rings of verts."""
    rings = []
    for (x, hw, hh, zc) in sections:
        r = []
        for k in range(ring):
            t = 2.0 * math.pi * k / ring
            c, s = math.cos(t), math.sin(t)
            # a little fuller below (the belly) than above
            hz = hh * (1.0 + squash_belly if s < 0 else 1.0)
            # superellipse-ish: rounder than an ellipse
            yy = hw * math.copysign(abs(c) ** 0.85, c)
            zz = hz * math.copysign(abs(s) ** 0.85, s)
            r.append(bm.verts.new((x, yy, zc + zz)))
        rings.append(r)
    faces = []
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        for k in range(ring):
            faces.append(bm.faces.new((a[k], a[(k + 1) % ring], b[(k + 1) % ring], b[k])))
    # caps (a fan to a centre point)
    for idx, rev in ((0, True), (len(rings) - 1, False)):
        r = rings[idx]
        cx = sum(v.co.x for v in r) / ring
        cz = sum(v.co.z for v in r) / ring
        c = bm.verts.new((cx, 0.0, cz))
        for k in range(ring):
            vs = (r[(k + 1) % ring], r[k], c) if rev else (r[k], r[(k + 1) % ring], c)
            faces.append(bm.faces.new(vs))
    return rings, faces


def assign_by(bm_faces, mats, pick):
    for f in bm_faces:
        c = f.calc_center_median()
        n = f.normal
        f.material_index = mats.index(pick(c, n))


def wing(bm, stations, thick_root, thick_tip, side, mat_split):
    """A thin cambered wing: stations (s, x_le, x_te) with s 0..1 along the span (metres given separately)."""
    rows = []
    for (span, xle, xte, s) in stations:
        y = span * side
        th = thick_root + (thick_tip - thick_root) * s
        chord = xle - xte
        up = (xle - 0.35 * chord, y, 0.6 * th + 0.03 * chord)   # camber: the top bulges
        dn = (xle - 0.35 * chord, y, -0.4 * th + 0.015 * chord)
        rows.append([bm.verts.new((xle, y, 0.0)), bm.verts.new(up), bm.verts.new((xte, y, 0.004 * s)), bm.verts.new(dn)])
    faces = []
    for i in range(len(rows) - 1):
        a, b = rows[i], rows[i + 1]
        for k in range(4):
            q = (a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k])
            faces.append(bm.faces.new(q if side > 0 else tuple(reversed(q))))
    # root cap and tip cap
    r0 = rows[0]
    faces.append(bm.faces.new(tuple(reversed(r0)) if side > 0 else tuple(r0)))
    r1 = rows[-1]
    faces.append(bm.faces.new(tuple(r1) if side > 0 else tuple(reversed(r1))))
    bm.normal_update()
    return faces


# ---------------------------------------------------------------------------------------------------------------
# The species

def gannet_body():
    L = 0.95
    S = [(-0.47, 0.006, 0.003, 0.012), (-0.41, 0.045, 0.010, 0.012), (-0.31, 0.062, 0.030, 0.008), (-0.20, 0.086, 0.068, 0.0),
         (-0.05, 0.100, 0.088, -0.006), (0.08, 0.090, 0.083, 0.004), (0.18, 0.058, 0.060, 0.026), (0.255, 0.050, 0.058, 0.040),
         (0.315, 0.042, 0.046, 0.040), (0.345, 0.028, 0.032, 0.036), (0.47, 0.003, 0.005, 0.026)]
    bm = bmesh.new()
    _, faces = loft(bm, [(x * L, hw * L, hh * L, zc * L) for (x, hw, hh, zc) in S], ring=12)
    bm.normal_update()
    mats = ['white', 'buff', 'black', 'bill']

    def pick(c, n):
        x = c.x / L
        if x > 0.345:
            return 'bill'
        if x > 0.325:
            return 'black'          # the bare black skin at the bill's base
        if x > 0.215 and (n.z > -0.35 or x > 0.28):
            return 'buff'
        return 'white'
    assign_by(faces, mats, pick)
    return new_object('gannet_body', bm, mats)


def gannet_wing(side):
    # span 1.8 m: 0.82 m per wing from a shoulder 0.08 m off the centre line
    st = [(0.0, 0.10, -0.14, 0.0), (0.20, 0.11, -0.13, 0.25), (0.37, 0.10, -0.11, 0.45), (0.50, 0.06, -0.11, 0.6),
          (0.62, 0.01, -0.105, 0.75), (0.72, -0.06, -0.115, 0.88), (0.82, -0.17, -0.17, 1.0)]
    bm = bmesh.new()
    faces = wing(bm, st, 0.026, 0.004, side, 0.6)
    mats = ['white', 'black']
    assign_by(faces, mats, lambda c, n: 'black' if abs(c.y) >= 0.50 else 'white')
    return new_object('gannet_wing_%s' % ('l' if side > 0 else 'r'), bm, mats)


def kittiwake_body():
    L = 0.40
    S = [(-0.47, 0.050, 0.008, 0.02), (-0.36, 0.072, 0.030, 0.012), (-0.22, 0.110, 0.095, 0.0), (-0.05, 0.135, 0.125, -0.01),
         (0.10, 0.120, 0.120, 0.006), (0.20, 0.085, 0.095, 0.04), (0.27, 0.085, 0.100, 0.07), (0.34, 0.070, 0.080, 0.075),
         (0.385, 0.030, 0.040, 0.068), (0.47, 0.004, 0.008, 0.058)]
    bm = bmesh.new()
    _, faces = loft(bm, [(x * L, hw * L, hh * L, zc * L) for (x, hw, hh, zc) in S], ring=12)
    bm.normal_update()
    mats = ['white', 'grey', 'yellow']

    def pick(c, n):
        x = c.x / L
        if x > 0.38:
            return 'yellow'
        if -0.3 < x < 0.16 and n.z > 0.3:
            return 'grey'
        return 'white'
    assign_by(faces, mats, pick)
    return new_object('kittiwake_body', bm, mats)


def kittiwake_wing(side):
    st = [(0.0, 0.055, -0.085, 0.0), (0.12, 0.06, -0.08, 0.3), (0.22, 0.055, -0.07, 0.5), (0.31, 0.03, -0.065, 0.7),
          (0.38, -0.005, -0.06, 0.85), (0.44, -0.07, -0.08, 1.0)]
    bm = bmesh.new()
    faces = wing(bm, st, 0.016, 0.003, side, 0.82)
    mats = ['grey', 'black']
    assign_by(faces, mats, lambda c, n: 'black' if abs(c.y) >= 0.36 else 'grey')
    return new_object('kittiwake_wing_%s' % ('l' if side > 0 else 'r'), bm, mats)


def herring_body():
    L = 0.30
    S = [(-0.36, 0.006, 0.010, 0.0), (-0.28, 0.014, 0.032, 0.0), (-0.12, 0.030, 0.075, 0.002), (0.05, 0.034, 0.085, 0.004),
         (0.22, 0.028, 0.065, 0.004), (0.36, 0.018, 0.040, 0.002), (0.46, 0.006, 0.014, -0.004), (0.50, 0.002, 0.004, -0.006)]
    bm = bmesh.new()
    _, faces = loft(bm, [(x * L, hw * L, hh * L, zc * L) for (x, hw, hh, zc) in S], ring=10, squash_belly=0.05)
    # the forked tail: two thin lobes from the peduncle
    tail = []
    for sgn in (1, -1):
        a = bm.verts.new((-0.36 * L, 0.0015, 0.0))
        b = bm.verts.new((-0.52 * L, 0.0015, 0.075 * sgn * L / 0.3 * 0.3))
        c = bm.verts.new((-0.46 * L, 0.0015, 0.012 * sgn))
        a2 = bm.verts.new((-0.36 * L, -0.0015, 0.0))
        b2 = bm.verts.new((-0.52 * L, -0.0015, 0.075 * sgn * L / 0.3 * 0.3))
        c2 = bm.verts.new((-0.46 * L, -0.0015, 0.012 * sgn))
        tail.append(bm.faces.new((a, b, c) if sgn > 0 else (a, c, b)))
        tail.append(bm.faces.new((a2, c2, b2) if sgn > 0 else (a2, b2, c2)))
    # a small dorsal fin
    d0 = bm.verts.new((0.02 * L, 0.0, 0.085 * L))
    d1 = bm.verts.new((-0.08 * L, 0.0, 0.075 * L))
    d2 = bm.verts.new((-0.04 * L, 0.0, 0.14 * L))
    fin = [bm.faces.new((d0, d1, d2))]
    bm.normal_update()
    mats = ['back', 'silver']
    assign_by(faces, mats, lambda c, n: 'back' if n.z > 0.35 else 'silver')
    for f in tail + fin:
        f.material_index = 0
    return new_object('herring_body', bm, mats)


SHOULDERS = {'gannet': (0.06, 0.08, 0.035), 'kittiwake': (0.03, 0.045, 0.03)}


# ---------------------------------------------------------------------------------------------------------------

def export(ob):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    path = os.path.join(OUT, ob.name + '.glb')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_apply=True,
                              export_yup=True, export_materials='EXPORT', export_normals=True, export_extras=False)
    return path


def stats(objs):
    out = {}
    for ob in objs:
        me = ob.data
        tris = sum(len(p.vertices) - 2 for p in me.polygons)
        out[ob.name] = {'tris': tris, 'dims': [round(v, 3) for v in ob.dimensions], 'slots': [m.name for m in me.materials]}
    return out


def preview(objs, path):
    sc = bpy.context.scene
    # lay them out: each bird body with its wings at the shoulder, up-stroke and glide copies
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sc.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(40), math.radians(10), math.radians(30))
    sun.data.energy = 4.0
    w = bpy.data.worlds.new('w')
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.45, 0.55, 0.68, 1)
    w.node_tree.nodes['Background'].inputs[1].default_value = 0.8
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    by = {o.name: o for o in objs}
    x = 0.0
    for sp in ('gannet', 'kittiwake'):
        sh = SHOULDERS[sp]
        for pose, ang in (('glide', 6.0), ('up', 35.0), ('down', -30.0)):
            body = by[sp + '_body'].copy()
            sc.collection.objects.link(body)
            body.location = (x, 0.0, 0.0)
            for side, nm in ((1, '_wing_l'), (-1, '_wing_r')):
                wg = by[sp + nm].copy()
                sc.collection.objects.link(wg)
                wg.location = (x + sh[0], side * sh[1], sh[2])
                wg.rotation_euler = (math.radians(-ang * side), 0.0, 0.0)
            x += 2.2 if sp == 'gannet' else 1.2
    hb = by['herring_body'].copy()
    sc.collection.objects.link(hb)
    hb.location = (x, 0.0, 0.0)
    for o in objs:
        o.hide_render = True
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 50
    cam.location = (x * 0.5, -6.5, 3.2)
    cam.rotation_euler = (math.radians(65), 0.0, 0.0)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(PREV, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objs = [gannet_body(), gannet_wing(1), gannet_wing(-1), kittiwake_body(), kittiwake_wing(1), kittiwake_wing(-1), herring_body()]
    st = stats(objs)
    for k, v in st.items():
        log(k, v)
    log('shoulders (Species.json shoulderM):', SHOULDERS)
    if '--no-export' not in ARGV:
        for ob in objs:
            log('exported', export(ob))
        with open(os.path.join(OUT, 'kit_stats.json'), 'w') as f:
            json.dump({'tool': 'build_wildlife_kit.py', 'shoulders': SHOULDERS, 'meshes': st}, f, indent=1, sort_keys=True)
    if '--no-render' not in ARGV:
        preview(objs, os.path.join(PREV, 'wildlife.png'))
        log('preview', os.path.join(PREV, 'wildlife.png'))


main()

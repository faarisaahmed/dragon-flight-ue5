"""
The hunt kit for Dragon Flight (UE5, ROADMAP M2; IMPL_M2 §3.3, §9): the Tíund's camp structures, the
cage cart, the people's rigid kit parts, their props and the dragon's captivity hood, generated from
scratch (no downloads, no hand-made assets).

Run headless (Blender 4.5 LTS):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/HuntKit/build_kit.py -- [options]

Options (after the "--"):
  --only a,b,c       build only these models (e.g. net_rack,p_arm); default: all
  --no-render        skip preview renders (and the sheets)
  --no-export        skip .glb export
  --samples N        Cycles samples for previews (default 48)
  --res WxH          preview resolution (default 1000x700)
  --sheet            also (re)build the contact sheet and the readability sheet after an --only build
  --sheet-only       just the contact sheet + readability sheet (renders the people, reads previews on disk)
  --seed N           base random seed (default 7); same seed -> identical models

Outputs (glbs and Previews are gitignored, IMPL_M2 §10 Q; kit_stats.json is committed):
  Data/Hunt/<name>.glb                      one mesh object named <name>, materials (and 256 px textures) embedded
  Data/Hunt/Previews/<name>.png             3/4 daylight Cycles preview
  Data/Hunt/Previews/people_lineup.png      every role kit assembled, close up
  Data/Hunt/Previews/contact_sheet.png      all previews tiled
  Data/Hunt/Previews/readability_200m.png   each role kit standing at 200 m under a 55-degree (vertical FOV)
                                            camera at 1080p (~9 px tall), pixel-true and x6 nearest, above the
                                            same kits at 30 m
  Data/Hunt/kit_stats.json                  tris, verts, bounds, materials, origin, budget per model; whole-person
                                            tris per role; the cart's sockets

Conventions (IMPL_M2 §9): metres, Z up, front = local +X; structures' origin at the ground centre, limbs and
props at their joint/grip (hunt_people.py, hunt_parts.py headers). glTF export uses Blender's +Y-up conversion
(export_yup), so UE Interchange brings it back X forward, Z up - the village kit's pattern.
"""
import bpy
import json
import math
import os
import sys
import time

import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hunt_geom as G  # noqa: E402
import hunt_parts  # noqa: E402
import hunt_people  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(REPO, 'Data', 'Hunt')
PREV = os.path.join(OUT, 'Previews')
T0 = time.time()
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []

STRUCTURES = ['net_rack', 'brazier', 'leanto', 'horn_post', 'drogue_rack', 'chop_block', 'hearth', 'cage_cart_body', 'cage_cart_cage',
              'cage_cart_door', 'cage_cart_wheel', 'measure_table', 'pole_frame', 'gear_fleyg', 'gear_harpoon', 'gear_sinkers']
PERSON = ['p_torso', 'p_torso_mail', 'p_head', 'p_arm', 'p_forearm', 'p_leg', 'p_back_drogues', 'p_tab', 'p_role_sash', 'iron_cap',
          'sealskin_hood', 'smoke_mask']
PROPS = ['prop_fleyg_pole', 'prop_throw_net', 'prop_horn', 'prop_torch', 'prop_cord', 'drogue_float']
CAPTIVITY = ['dragon_hood']
ALL = STRUCTURES + PERSON + PROPS + CAPTIVITY
BUDGET = {n: 30000 for n in STRUCTURES}
BUDGET.update({'cage_cart_body': 40000, 'cage_cart_cage': 40000, 'cage_cart_door': 40000, 'cage_cart_wheel': 40000})
BUDGET.update({n: 1500 for n in PERSON})
BUDGET.update({n: 1000 for n in PROPS})
BUDGET['dragon_hood'] = 30000
CART_PARTS = ['cage_cart_body', 'cage_cart_cage', 'cage_cart_door', 'cage_cart_wheel', 'cage_cart_wheel']   # 2 wheels
PERSON_BUDGET = 8000
CART_BUDGET = 40000


def opt(name, default=None, cast=str):
    if name in ARGV:
        i = ARGV.index(name)
        if i + 1 < len(ARGV) and not ARGV[i + 1].startswith('--'):
            return cast(ARGV[i + 1])
        return True
    return default


def log(*a):
    print('[huntkit %6.1fs]' % (time.time() - T0), *a, flush=True)


def recipe(name):
    if name in hunt_parts.RECIPES:
        return hunt_parts.RECIPES[name]
    if name in hunt_people.PARTS:
        return hunt_people.PARTS[name]
    return hunt_people.PROPS[name]


def build_mb(name, seed):
    return recipe(name)(G.new_rng(seed, name))


# ---------------------------------------------------------------------------
# Procedural textures (256 px, tiling, deterministic) and materials

TEX = 256


def _value_noise(rs, k, size=TEX):
    """Tileable value noise: a k x k random lattice, bilinear, wrapped."""
    g = rs.rand(k, k)
    t = np.arange(size) * k / size
    i0 = np.floor(t).astype(int)
    f = t - i0
    f = f * f * (3 - 2 * f)
    i1 = (i0 + 1) % k
    a = g[i0][:, i0] * (1 - f)[None, :] + g[i0][:, i1] * f[None, :]
    b = g[i1][:, i0] * (1 - f)[None, :] + g[i1][:, i1] * f[None, :]
    return a * (1 - f)[:, None] + b * f[:, None]


def _fbm(rs, base=4, octaves=4):
    s = np.zeros((TEX, TEX))
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        s += amp * _value_noise(rs, base * (2 ** o))
        tot += amp
        amp *= 0.5
    return s / tot


def pattern(kind, seed):
    """A 0..1 luminance pattern (about mean 0.5) for a material's base colour."""
    rs = np.random.RandomState(seed)
    u = np.arange(TEX)[None, :] / TEX
    v = np.arange(TEX)[:, None] / TEX
    if kind == 'grain':            # wood/horn fibres run along V
        streak = _value_noise(rs, 48, TEX).T * 0.0
        g = np.zeros((TEX, TEX))
        for k, amp in ((6, 0.5), (24, 0.3), (64, 0.2)):
            row = rs.rand(k)
            x = np.arange(TEX) * k / TEX
            i0 = np.floor(x).astype(int)
            fr = x - i0
            line = row[i0] * (1 - fr) + row[(i0 + 1) % k] * fr
            g += amp * line[None, :]
        return np.clip(0.25 + 0.6 * g + 0.25 * _fbm(rs, 4, 3) + streak, 0, 1)
    if kind == 'mottle':
        return _fbm(rs, 4, 5)
    if kind == 'hide':             # boiled hide: mottle with darker creases
        f = _fbm(rs, 3, 5)
        c = np.abs(_fbm(rs, 6, 3) - 0.5)
        return np.clip(0.35 + 0.55 * f - 0.6 * np.clip(0.06 - c, 0, 1) * 6, 0, 1)
    if kind == 'quilt':            # quilted wadmal: a diamond of stitched lines
        d1 = np.abs(np.sin((u + v) * math.pi * 6))
        d2 = np.abs(np.sin((u - v) * math.pi * 6))
        stitch = np.clip(1.0 - np.minimum(d1, d2) * 12, 0, 1)
        weave = 0.5 + 0.5 * np.sin(u * math.pi * 2 * 64) * np.sin(v * math.pi * 2 * 64)
        return np.clip(0.55 + 0.25 * _fbm(rs, 8, 3) + 0.06 * weave - 0.35 * stitch, 0, 1)
    if kind == 'spots':            # ringed-seal skin: pale rings on dark
        n = _fbm(rs, 10, 3)
        rings = np.clip(1.0 - np.abs(n - 0.62) * 14, 0, 1)
        return np.clip(0.4 + 0.25 * _fbm(rs, 4, 3) + 0.45 * rings, 0, 1)
    if kind == 'cord':             # twisted cord: diagonal plies
        p = 0.5 + 0.5 * np.sin((u * 6 + v * 12) * math.pi * 2)
        return np.clip(0.35 + 0.45 * p + 0.2 * _fbm(rs, 8, 2), 0, 1)
    if kind == 'mesh':             # knotted net: strands on a DIAMOND mesh (alpha cuts the holes: make_texture)
        m = 8
        a = np.abs(np.sin((u + v) * math.pi * m)) < 0.16
        b = np.abs(np.sin((u - v) * math.pi * m)) < 0.16
        strand = (a | b).astype(float)
        return np.clip(0.35 + 0.5 * strand + 0.15 * _fbm(rs, 8, 3), 0, 1)
    if kind == 'turf':             # turf on a roof: dark earth, green-brown tussock, a few pale dead blades
        f = _fbm(rs, 6, 5)
        tuss = np.clip((_fbm(rs, 14, 3) - 0.45) * 4, 0, 1)
        blades = (np.abs(np.sin(u * math.pi * 90 + 3 * _fbm(rs, 10, 2))) < 0.08) * (_fbm(rs, 5, 3) > 0.6)
        return np.clip(0.25 + 0.45 * f + 0.25 * tuss + 0.3 * blades, 0, 1)
    if kind == 'rings':            # mail: small rings
        m = 16
        fu = (u * m) % 1.0 - 0.5
        fv = (v * m + 0.5 * (np.floor(u * m) % 2)) % 1.0 - 0.5
        r = np.sqrt(fu * fu + fv * fv)
        ring = np.clip(1.0 - np.abs(r - 0.32) * 10, 0, 1)
        return np.clip(0.2 + 0.8 * ring, 0, 1)
    return np.full((TEX, TEX), 0.5)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def make_texture(name, colour, kind, seed):
    p = pattern(kind, seed)
    col = np.array(colour)[None, None, :] * (0.55 + 0.9 * p[..., None])
    px = np.ones((TEX, TEX, 4), np.float32)
    px[..., :3] = lin_to_srgb(col)
    if kind == 'mesh':
        # The holes are holes (playtest round 2: the rack's nets read as a plank fence): alpha from the strands.
        m = 8
        uu = np.arange(TEX)[None, :] / TEX
        vv = np.arange(TEX)[:, None] / TEX
        a = np.abs(np.sin((uu + vv) * math.pi * m)) < 0.16
        b = np.abs(np.sin((uu - vv) * math.pi * m)) < 0.16
        px[..., 3] = (a | b).astype(np.float32)
    im = bpy.data.images.get(name)
    if im:
        bpy.data.images.remove(im)
    im = bpy.data.images.new(name, TEX, TEX, alpha=(kind == 'mesh'))
    im.pixels.foreach_set(px.ravel())
    im.file_format = 'PNG'
    im.pack()
    return im


def make_material(name, colour, rough, metal, tex, double, seed):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    if tex:
        td = nt.nodes.new('ShaderNodeTexImage')
        td.image = make_texture('T_' + name[2:] + '_D', colour, tex, seed)
        nt.links.new(td.outputs['Color'], bsdf.inputs['Base Color'])
        if tex == 'mesh':
            # glTF alphaMode MASK (the exporter reads a Round on the alpha as a 0.5 cutoff); UE: a masked material.
            rnd = nt.nodes.new('ShaderNodeMath')
            rnd.operation = 'ROUND'
            nt.links.new(td.outputs['Alpha'], rnd.inputs[0])
            nt.links.new(rnd.outputs[0], bsdf.inputs['Alpha'])
            try:
                mat.blend_method = 'CLIP'
            except Exception:
                pass
            try:
                mat.surface_render_method = 'DITHERED'
            except Exception:
                pass
    else:
        bsdf.inputs['Base Color'].default_value = (colour[0], colour[1], colour[2], 1.0)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    mat.use_backface_culling = not double
    mat.diffuse_color = (colour[0], colour[1], colour[2], 1.0)
    return mat


def make_materials(seed):
    mats = []
    for i, (name, col, rough, metal, tex, _tile, double) in enumerate(G.MATS):
        mats.append(make_material(name, col, rough, metal, tex, double, seed * 100 + i))
    return mats


def preview_material(base, name, colour):
    """A preview-only copy of a tinted slot (role sash, lag tab) in the colour the game would give it."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = base.copy()
    m.name = name
    bs = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bs.inputs['Base Color'].default_value = (colour[0], colour[1], colour[2], 1.0)
    return m


# ---------------------------------------------------------------------------
# Mesh object from an MB

def mb_to_object(mb, name, mats):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(mb.V))
    me.vertices.foreach_set('co', np.asarray(mb.V, np.float32).ravel())
    sizes = np.fromiter((len(f) for f in mb.F), np.int32, len(mb.F))
    starts = np.zeros(len(sizes), np.int32)
    starts[1:] = np.cumsum(sizes)[:-1]
    flat = np.fromiter((i for f in mb.F for i in f), np.int32, int(sizes.sum()))
    me.loops.add(len(flat))
    me.loops.foreach_set('vertex_index', flat)
    me.polygons.add(len(sizes))
    me.polygons.foreach_set('loop_start', starts)
    me.update(calc_edges=True)
    uv = me.uv_layers.new(name='UVMap')
    uv.data.foreach_set('uv', np.fromiter((c for f in mb.UV for p in f for c in p), np.float32, int(sizes.sum()) * 2))
    used = sorted(set(mb.M))
    remap = {m: i for i, m in enumerate(used)}
    for m in used:
        me.materials.append(mats[m])
    me.polygons.foreach_set('material_index', np.fromiter((remap[m] for m in mb.M), np.int32, len(mb.M)))
    me.validate(clean_customdata=False)
    me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    me.set_sharp_from_angle(angle=math.radians(48))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def export_glb(ob, path):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_apply=True,
                              export_yup=True, export_image_format='AUTO', export_materials='EXPORT',
                              export_texcoords=True, export_normals=True, export_extras=False)


# ---------------------------------------------------------------------------
# Preview scene: a procedural northern sky (no HDRI download), a sun, a moor-ish ground

SUN_AZ = 30.0


def setup_scene(samples, res):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = 'GPU'
    except Exception as ex:  # noqa: BLE001
        log('GPU unavailable:', ex)
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 5
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.render.image_settings.file_format = 'PNG'
    w = bpy.data.worlds.get('Sky') or bpy.data.worlds.new('Sky')
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    o = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    sky = nt.nodes.new('ShaderNodeTexSky')
    try:
        sky.sky_type = 'NISHITA'
        sky.sun_elevation = math.radians(32)
        sky.sun_rotation = math.radians(90 - SUN_AZ)
        sky.altitude = 50
        sky.air_density = 1.2
        sky.dust_density = 2.0
        sky.sun_disc = False
        bg.inputs['Strength'].default_value = 0.35
    except Exception:  # noqa: BLE001
        bg.inputs['Strength'].default_value = 1.0
    nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
    nt.links.new(bg.outputs[0], o.inputs[0])
    if 'Sun' not in bpy.data.objects:
        ld = bpy.data.lights.new('Sun', 'SUN')
        ld.energy = 3.2
        ld.angle = math.radians(2.0)
        ld.color = (1.0, 0.96, 0.9)
        lo = bpy.data.objects.new('Sun', ld)
        sc.collection.objects.link(lo)
        a = math.radians(SUN_AZ)
        e = math.radians(32)
        d = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
        lo.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    if 'PreviewGround' not in bpy.data.objects:
        bpy.ops.mesh.primitive_plane_add(size=1200)
        g = bpy.context.active_object
        g.name = 'PreviewGround'
        gm = bpy.data.materials.new('PreviewGround')
        gm.use_nodes = True
        gt = gm.node_tree
        bs = gt.nodes['Principled BSDF']
        nz = gt.nodes.new('ShaderNodeTexNoise')
        nz.inputs['Scale'].default_value = 0.6
        nz.inputs['Detail'].default_value = 8
        ramp = gt.nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color = (0.10, 0.11, 0.05, 1)
        ramp.color_ramp.elements[1].color = (0.24, 0.23, 0.12, 1)
        gt.links.new(nz.outputs['Fac'], ramp.inputs['Fac'])
        gt.links.new(ramp.outputs['Color'], bs.inputs['Base Color'])
        bs.inputs['Roughness'].default_value = 0.95
        g.data.materials.append(gm)
        g.location.z = -0.002
    if 'Cam' not in bpy.data.objects:
        cd = bpy.data.cameras.new('Cam')
        cd.lens = 50
        cd.clip_end = 2000
        co = bpy.data.objects.new('Cam', cd)
        sc.collection.objects.link(co)
        sc.camera = co


def frame_camera(obs, az=-40.0, el=16.0, margin=1.15, lift=0.45):
    co = bpy.data.objects['Cam']
    co.data.sensor_fit = 'AUTO'
    co.data.lens = 50
    pts = []
    for ob in obs:
        pts += [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c = (mn + mx) / 2
    c.z = mn.z + (mx.z - mn.z) * lift
    R = max((mx - mn).length / 2, 0.08)
    sc = bpy.context.scene
    aspect = sc.render.resolution_x / sc.render.resolution_y
    fov = 2 * math.atan(36 / 2 / co.data.lens)
    fov_v = 2 * math.atan(math.tan(fov / 2) / aspect)
    dist = R * margin / math.sin(min(fov, fov_v) / 2) * 0.80
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
    co.location = c + d * dist
    co.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    co.data.clip_start = max(0.01, dist * 0.01)


def render(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def load_px(path):
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = 'Non-Color'
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    bpy.data.images.remove(im)
    return px.reshape(h, w, 4)


def save_px(px, path):
    h, w = px.shape[:2]
    im = bpy.data.images.new('out_' + os.path.basename(path), w, h)
    im.colorspace_settings.name = 'Non-Color'
    im.pixels.foreach_set(px.astype(np.float32).ravel())
    im.filepath_raw = path
    im.file_format = 'PNG'
    im.save()
    bpy.data.images.remove(im)


def contact_sheet(names):
    files = [os.path.join(PREV, n + '.png') for n in names if os.path.exists(os.path.join(PREV, n + '.png'))]
    if not files:
        return
    C = 6
    tw, th = 500, 350
    R = (len(files) + C - 1) // C
    sheet = np.zeros((R * th, C * tw, 4), np.float32)
    sheet[..., 3] = 1
    for i, f in enumerate(files):
        im = bpy.data.images.load(f)
        im.colorspace_settings.name = 'Non-Color'
        im.scale(tw, th)
        px = np.empty(tw * th * 4, np.float32)
        im.pixels.foreach_get(px)
        bpy.data.images.remove(im)
        r, c = divmod(i, C)
        y0 = (R - 1 - r) * th
        sheet[y0:y0 + th, c * tw:(c + 1) * tw] = px.reshape(th, tw, 4)
    save_px(sheet, os.path.join(PREV, 'contact_sheet.png'))
    log('contact sheet:', len(files), 'previews')


# ---------------------------------------------------------------------------
# People assembled by role

ROLE_ORDER = ['lagleader', 'netthrower', 'thrownetter', 'hornman', 'watch', 'crew', 'smokeman']
TAB_RED = (0.55, 0.06, 0.05)


def person_mb(role, seed, mats):
    """One role kit assembled at rest as a single MB; the tinted slots get preview colours."""
    kit = hunt_people.ROLE_KITS[role]
    mb = G.MB()
    cache = {}
    for (part, M) in hunt_people.assemble(kit):
        if part not in cache:
            cache[part] = build_mb(part, seed)
        mb.extend(cache[part], M)
    extra = {}
    sash = kit.get('sash')
    if sash:
        mats_idx = len(mats)
        mats.append(preview_material(mats[G.ROLE], 'Prev_Role_%s' % role, sash))
        extra[G.ROLE] = mats_idx
    tab_idx = len(mats)
    mats.append(preview_material(mats[G.TAB], 'Prev_Tab_raudlag', TAB_RED))
    extra[G.TAB] = tab_idx
    mb.M = [extra.get(m, m) for m in mb.M]
    return mb


def person_tris(role, seed):
    kit = hunt_people.ROLE_KITS[role]
    t = 0
    cache = {}
    for (part, _M) in hunt_people.assemble(kit):
        if part not in cache:
            cache[part] = build_mb(part, seed).tris()
        t += cache[part]
    return t


def place_people(seed, mats, spacing=3.0, origin=Vector((0, 0, 0)), facing=0.0, line_yaw=math.pi / 2):
    obs = []
    n = len(ROLE_ORDER)
    ld = Vector((math.cos(line_yaw), math.sin(line_yaw), 0.0))
    for k, role in enumerate(ROLE_ORDER):
        mb = person_mb(role, seed, mats)
        ob = mb_to_object(mb, 'person_' + role, mats)
        ob.location = origin + ld * ((k - (n - 1) / 2) * spacing)
        ob.rotation_euler = (0, 0, facing)
        obs.append(ob)
    bpy.context.view_layer.update()
    return obs


def people_lineup(seed, mats, samples):
    obs = place_people(seed, mats, spacing=1.3, facing=math.radians(-25))
    sc = bpy.context.scene
    old = (sc.render.resolution_x, sc.render.resolution_y)
    sc.render.resolution_x, sc.render.resolution_y = 1800, 800
    frame_camera(obs, az=-12.0, el=8.0, margin=1.0, lift=0.5)
    render(os.path.join(PREV, 'people_lineup.png'))
    sc.render.resolution_x, sc.render.resolution_y = old
    for ob in obs:
        bpy.data.objects.remove(ob)
    log('rendered people_lineup')


def readability(seed, mats, samples):
    """Each role kit at 200 m under a 55-degree vertical-FOV camera at 1920x1080 (the game's default view
    from the air: ~9 px a man), next to the same at 30 m. Left to right: ROLE_ORDER."""
    # in a line across the view, each turned three-quarters away so the drogues, the pole, the mask's spout
    # and the curtain's flare all show in silhouette
    obs = place_people(seed, mats, spacing=3.0, facing=math.radians(-35 + 90 + 35), line_yaw=math.radians(-35 + 90))
    sc = bpy.context.scene
    old = (sc.render.resolution_x, sc.render.resolution_y, sc.cycles.samples)
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    sc.cycles.samples = max(samples, 64)
    co = bpy.data.objects['Cam']
    co.data.sensor_fit = 'VERTICAL'
    co.data.angle_y = math.radians(55.0)
    shots = {}
    for dist in (200.0, 30.0):
        el = math.radians(20.0)             # from the air: a dragon ~70 m up at 200 m
        az = math.radians(-35.0)
        target = Vector((0.0, 0.0, 0.9))
        d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        co.location = target + d * dist
        co.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        co.data.clip_start = 0.5
        path = os.path.join(PREV, '_read_%dm.png' % int(dist))
        render(path)
        shots[dist] = load_px(path)
        os.remove(path)
    sc.render.resolution_x, sc.render.resolution_y, sc.cycles.samples = old
    co.data.sensor_fit = 'AUTO'
    for ob in obs:
        bpy.data.objects.remove(ob)
    H, W = 1080, 1920
    cx, cy = W // 2, H // 2
    # 200 m: the crop that holds the line of people, pixel-true, and x6 nearest
    a = shots[200.0]
    cw, ch = 160, 50
    crop = a[cy - ch // 2:cy + ch // 2, cx - cw // 2:cx + cw // 2]
    big = np.repeat(np.repeat(crop, 6, axis=0), 6, axis=1)
    b = shots[30.0]
    bw, bh = 1500, 320
    crop30 = b[cy - bh // 2 - 20:cy + bh // 2 - 20, cx - bw // 2:cx + bw // 2]
    pad = 20
    outW = max(cw + pad + big.shape[1], bw) + 2 * pad
    outH = pad + big.shape[0] + pad + crop30.shape[0] + pad
    out = np.zeros((outH, outW, 4), np.float32)
    out[..., :3] = 0.08
    out[..., 3] = 1
    # numpy rows are bottom-up in Blender pixel order: top row of the sheet = the highest row index
    y_top = outH - pad - big.shape[0]
    out[y_top + (big.shape[0] - ch) // 2:y_top + (big.shape[0] - ch) // 2 + ch, pad:pad + cw] = crop
    out[y_top:y_top + big.shape[0], pad + cw + pad:pad + cw + pad + big.shape[1]] = big
    out[pad:pad + crop30.shape[0], pad:pad + bw] = crop30
    save_px(out, os.path.join(PREV, 'readability_200m.png'))
    # how tall a man is on screen at 200 m (for the log and kit_stats)
    px_per_m = H / (2 * 200.0 * math.tan(math.radians(27.5)))
    log('readability sheet: a 1.78 m man is %.1f px tall at 200 m (55 deg vertical FOV, 1080p)' % (1.78 * px_per_m))
    return 1.78 * px_per_m


# ---------------------------------------------------------------------------

def stats_for(name, ob, mb):
    bb = [Vector(c) for c in ob.bound_box]
    st = {'tris': tri_count(ob), 'verts': len(ob.data.vertices),
          'min': [round(min(p[k] for p in bb), 3) for k in range(3)],
          'max': [round(max(p[k] for p in bb), 3) for k in range(3)],
          'materials': [m.name for m in ob.data.materials],
          'budget': BUDGET[name],
          'origin': hunt_parts.ORIGINS.get(name) or hunt_people.ORIGINS.get(name) or 'ground centre'}
    st['ok'] = st['tris'] <= st['budget']
    return st


def main():
    only = opt('--only', None)
    names = ALL if not only else only.split(',')
    for n in names:
        if n not in ALL:
            raise SystemExit('unknown model %s (known: %s)' % (n, ', '.join(ALL)))
    samples = opt('--samples', 48, int)
    res = tuple(int(x) for x in opt('--res', '1000x700').split('x'))
    seed = opt('--seed', 7, int)
    sheet_only = opt('--sheet-only', False)
    do_render = not opt('--no-render', False)
    os.makedirs(PREV, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials(seed)
    if do_render or sheet_only:
        setup_scene(samples, res)
    stats_path = os.path.join(OUT, 'kit_stats.json')
    stats = json.load(open(stats_path)) if os.path.exists(stats_path) else {}
    models = stats.get('models', {})
    for name in ([] if sheet_only else names):
        log('building', name)
        mb = build_mb(name, seed)
        ob = mb_to_object(mb, name, mats)
        st = stats_for(name, ob, mb)
        models[name] = st
        log(name, 'tris=%d verts=%d mats=%d %s' % (st['tris'], st['verts'], len(st['materials']),
                                                   'OK' if st['ok'] else 'OVER BUDGET %d' % st['budget']))
        if not opt('--no-export', False):
            path = os.path.join(OUT, name + '.glb')
            export_glb(ob, path)
            log('exported', name + '.glb', '%.0f kB' % (os.path.getsize(path) / 1e3))
        if do_render:
            el = 22.0 if name in STRUCTURES or name == 'dragon_hood' else 12.0
            if st['min'][2] < -0.005:           # joint/grip/hub origins: stand it on the preview ground
                ob.location.z = -st['min'][2]
                bpy.context.view_layer.update()
            frame_camera([ob], az=-40.0, el=el, margin=1.15 if name in STRUCTURES else 1.45, lift=0.45 if name in STRUCTURES else 0.5)
            render(os.path.join(PREV, name + '.png'))
            log('rendered', name)
        bpy.data.objects.remove(ob)
    people = {}
    for role in ROLE_ORDER:
        t = person_tris(role, seed)
        people[role] = {'tris': t, 'budget': PERSON_BUDGET, 'ok': t <= PERSON_BUDGET,
                        'parts': [p for p, _ in hunt_people.assemble(hunt_people.ROLE_KITS[role])]}
    cart = sum(build_mb(n, seed).tris() for n in CART_PARTS)
    summary = {
        'note': 'Written by Tools/HuntKit/build_kit.py (IMPL_M2 §9). Metres, Z up, front +X; glTF export_yup. '
                'Origins per model; person parts sit on DragonPersonAnim joints (hunt_people.py).',
        'seed': seed,
        'models': {k: models[k] for k in ALL if k in models},
        'people': people,
        'cart': {'tris': cart, 'budget': CART_BUDGET, 'ok': cart <= CART_BUDGET, 'parts': CART_PARTS,
                 'sockets': hunt_parts.CART_SOCKETS},
        'joints': hunt_people.JOINTS,
        'role_kits': {r: {k: v for k, v in hunt_people.ROLE_KITS[r].items()} for r in ROLE_ORDER},
        'readability_order': ROLE_ORDER,
    }
    if (do_render and (not only or opt('--sheet', False))) or sheet_only:
        people_lineup(seed, mats, samples)
        summary['readability_px_at_200m'] = round(readability(seed, mats, samples), 2)
        contact_sheet(ALL + ['people_lineup'])
    elif 'readability_px_at_200m' in stats:
        summary['readability_px_at_200m'] = stats['readability_px_at_200m']
    with open(stats_path, 'w') as f:
        json.dump(summary, f, indent=1, ensure_ascii=False)
        f.write('\n')
    over = [k for k, v in summary['models'].items() if not v['ok']] + [r for r, v in people.items() if not v['ok']]
    log('people tris:', {r: v['tris'] for r, v in people.items()}, 'cart tris:', cart)
    log('done' + ('' if not over else ' - OVER BUDGET: ' + ', '.join(over)))


if __name__ == '__main__':
    main()

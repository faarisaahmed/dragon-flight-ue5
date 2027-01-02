"""Full scenes from the EXPORTED game files (Data/Photoreal), for pictures of what the game will show: loaders, placing, people and animals in poses of clips they play.

Blender X = east, Y = north (= -z of the game's plans), Z = up, metres. Everything that is placed by the game's own data keeps its place: houses, boats and walls from
World.json's plots (DragonVillage.cpp), the camp from Hunt.json, land, rock and water from Data/Photoreal/World through terrain/view.py, plants by lowland.py's cover maps.
What stands loose (people, animals, yard pieces) is placed by the scene. Nothing is modelled here; fire, smoke, haze and the sea's waves are the game's effects drawn for a still."""
import gc
import importlib.util as iu
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(TOOLS))
PR = os.path.join(ROOT, "Data", "Photoreal")
WORLD = os.environ.get("WORLD_DIR") or os.path.join(PR, "World")
CACHE = os.path.join(PR, "_cache", "scenes")
sys.path.insert(0, TOOLS)
import studio as S  # noqa: E402


def _mod(name, *path, first=()):
    """several folders have a view.py and a common.py: each is loaded under a name of its own"""
    for q in first:
        sys.path.insert(0, os.path.join(TOOLS, q))
    sp = iu.spec_from_file_location(name, os.path.join(TOOLS, *path)); m = iu.module_from_spec(sp); sys.modules[name] = m; sp.loader.exec_module(m)
    return m


PV = _mod("people_view", "people", "view.py")                                    # brings people/common.py as `common`
sys.modules.pop("common", None)
HS = _mod("hound_shots", "mammals", "shots.py")
LV = _mod("plants_view", "plants", "view.py")
sys.modules["view"] = LV
SC = _mod("plants_scene", "plants", "scene.py")
TV = _mod("terrain_view", "terrain", "view.py", first=["terrain"])
sys.path.insert(0, os.path.join(TOOLS, "terrain"))
import fx  # noqa: E402
import lowland  # noqa: E402
SW = _mod("sward_cover", "grass", "cover.py")                                    # the grass itself: standing clumps near by ...
DRAINS = _mod("sward_drains", "grass", "drains.py"); DRAINS.tame(lowland)           # the drains wander, half of them are silted up
FARG = _mod("sward_far", "grass", "far.py")                                      # ... and what the ground's material shows of it further off. OLDGRASS=1 in the environment: as it was before
STEEP = _mod("steep_ground", "grass", "steep.py"); lowland.STEEP = not STEEP.OFF   # steps, humps, scars, stones and tufts on slopes over 23 degrees within 300 m of the camera. OLDSTEEP=1: as it was before
PATHS = _mod("paths_lay", "paths", "lay.py", first=["paths"])                    # trodden ground: its own faces, material, pools, edge and litter by the rules of paths/track.py. OLDPATH=1: as it was before

SC.V.MACRO = 0.0
rad = math.radians


# --------------------------------------------------------------------------------------------------------------------------------- haze and light
T0 = time.time()
AIR = dict(col=(.5, .55, .62), d=30000., H=600., eye=2., sun=(0, 0, 1), glow=(.0, .0, .0), g=6.)


def hazed(t, m, b):
    """air between the camera and things: thicker below (scale height H), brighter towards the sun; in the shader, so that skylines stay clean"""
    out = [q for q in m.node_tree.nodes if q.type == "OUTPUT_MATERIAL"][0]
    m["hz"] = 1
    e = t.new("ShaderNodeEmission"); mx = t.new("ShaderNodeMixShader"); geo = t.new("ShaderNodeNewGeometry")
    cam = t.new("ShaderNodeLightPath").outputs["Is Camera Ray"]; d = t.new("ShaderNodeCameraData").outputs["View Distance"]
    s = t.new("ShaderNodeSeparateXYZ"); t.link(geo.outputs["Position"], s.inputs[0])
    dz = t.math("MULTIPLY", t.math("SUBTRACT", s.outputs[2], AIR["eye"]), 1 / AIR["H"]); dz = t.math("MAXIMUM", t.math("ABSOLUTE", dz), .002)
    up = t.math("GREATER_THAN", s.outputs[2], AIR["eye"]); dz = t.math("MULTIPLY", dz, t.math("SUBTRACT", t.math("MULTIPLY", up, 2.), 1.))
    k = t.math("DIVIDE", t.math("SUBTRACT", 1., t.math("EXPONENT", t.math("MULTIPLY", dz, -1.))), dz)                       # mean density on the way, over that at the eye
    f = t.math("SUBTRACT", 1., t.math("EXPONENT", t.math("MULTIPLY", t.math("MULTIPLY", d, k), -1. / AIR["d"])))
    al = next((q for q in m.node_tree.nodes if q.type == "BSDF_PRINCIPLED" and q.inputs["Alpha"].links), None)
    if al:
        f = t.math("MULTIPLY", f, al.inputs["Alpha"].links[0].from_socket)
    c = t.math("POWER", t.math("MAXIMUM", t.vec("DOT_PRODUCT", geo.outputs["Incoming"], tuple(-q for q in AIR["sun"])), 0.), AIR["g"])
    col = (*AIR["col"], 1.)
    if AIR.get("strip"):                                                                       # the air far off has the colour of the sky above it in that direction
        q = t.new("ShaderNodeSeparateXYZ"); t.link(geo.outputs["Incoming"], q.inputs[0]); an = t.math("ARCTAN2", t.math("MULTIPLY", q.outputs[1], -1.), t.math("MULTIPLY", q.outputs[0], -1.)); u = t.math("DIVIDE", t.math("SUBTRACT", math.pi - AIR["turn"], an), 2 * math.pi)
        v = t.new("ShaderNodeCombineXYZ"); t.link(u, v.inputs[0]); v.inputs[1].default_value = .5; x = t.new("ShaderNodeTexImage"); x.image = bpy.data.images[AIR["strip"]]; t.link(v.outputs[0], x.inputs[0]); col = x.outputs[0]
    t.link(t.vec("ADD", col, t.vec("SCALE", AIR["glow"], scale=c)), e.inputs[0])
    t.link(t.math("MULTIPLY", f, cam), mx.inputs[0]); t.link(b.outputs[0] if hasattr(b, "outputs") else b, mx.inputs[1]); t.link(e.outputs[0], mx.inputs[2])
    t.link(mx.outputs[0], out.inputs[0])


TV.hazed = hazed


MAPS = ["Cover_", "Lines_", "Coast_", "Masks"]                                       # the maps of the whole land
HERO = ["T_ST_", "T_Low", "T_Rock", "T_Grass", "T_Mud", "T_Heath", "Cover_", "Lines_", "Coast_", "Strata", "pl_grass", "pl_sward", "T_LowHag", "T_PT_"]          # what fills the picture: 2K; the rest at 1K


def small(g, n=1024):
    """a picture of at most n pixels: the set's own 1K, else a copy in the cache"""
    q = g.replace("_2K.", "_1K.")
    if n == 1024 and q != g and os.path.isfile(q):
        return q
    d = os.path.join(CACHE, "tex1k" if n == 1024 else f"tex{n}"); os.makedirs(d, exist_ok=True); q = os.path.join(d, os.path.basename(g).rsplit(".", 1)[0] + ".png")
    if not (os.path.exists(q) and os.path.getmtime(q) > os.path.getmtime(g)):
        im = bpy.data.images.load(g, check_existing=False); im.alpha_mode = "CHANNEL_PACKED"; im.colorspace_settings.name = "Non-Color"; w, h = im.size
        if max(w, h) <= n:
            bpy.data.images.remove(im); return g
        im.scale(max(1, w * n // max(w, h)), max(1, h * n // max(w, h))); im.filepath_raw = q; im.file_format = "PNG"; im.save(); bpy.data.images.remove(im)
    return q


def lean():
    """pictures that lie on the disk are read by Cycles itself, not held in Blender as well; embers deep inside the houses are not searched for as lamps"""
    n = 0; keep_ = set()
    if os.environ.get("NEAR1K"):                                                     # what stands within so many metres of the camera keeps its 1K pictures when SMALL is less
        C = bpy.context.scene.camera.matrix_world.translation; M = {q.material for o in bpy.context.scene.objects if o.type == "MESH" and (o.matrix_world.translation - C).length < float(os.environ["NEAR1K"]) for q in o.material_slots if q.material}; todo = [m.node_tree for m in M if m.use_nodes]
        while todo:
            for q in todo.pop().nodes:
                if q.type == "GROUP" and q.node_tree:
                    todo.append(q.node_tree)
                elif q.type == "TEX_IMAGE" and q.image:
                    keep_.add(q.image.name)
        print("pictures near the camera:", len(keep_), flush=True)
    for im in list(bpy.data.images):
        if im.source != "FILE" or not im.filepath or not im.users:
            continue
        g = os.path.normpath(bpy.path.abspath(im.filepath))
        if not os.path.isfile(g):
            continue
        if im.packed_file:
            im.unpack(method="REMOVE")
        n += 1; im.filepath = g if g.endswith(".hdr") else small(g, 4096 if any(q in g for q in MAPS) else int(os.environ.get("HERO", 2048)) if any(q in g for q in HERO) else max(1024 if im.name in keep_ else 0, int(os.environ.get("SMALL", 1024)))); im.buffers_free()
    for m in bpy.data.materials:
        if not m.get("lit"):                                                         # the haze is an emission: without this every triangle of the picture is a lamp in Cycles' light tree (14 GB)
            m.cycles.emission_sampling = "NONE"
        for b in (n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED") if m.use_nodes else ():               # 17 km from the origin a float is 2 mm: light walking through skin goes astray there and faces turn orange
            w = b.inputs["Subsurface Weight"]
            for q in list(w.links):
                m.node_tree.links.remove(q)
            w.default_value = 0.
    print("pictures left on the disk:", n, flush=True)


def haze_all():
    """the same air for every other material in the picture"""
    n = 0
    for m in bpy.data.materials:
        if m.get("hz") or m.get("nohaze") or not m.use_nodes or not m.users:
            continue
        o = next((q for q in m.node_tree.nodes if q.type == "OUTPUT_MATERIAL"), None)
        if o and o.inputs[0].links:
            src = o.inputs[0].links[0].from_socket; hazed(TV.NT(m), m, src); n += 1
    print("air on", n, "materials", flush=True)


def sky(light, turn=0., sun=None, strength=1., exposure=0., haze=30000., H=600., eye=2., col=(1., 1., 1.), glow=0., look="AgX - Medium High Contrast", lamp=(1., .93, .84), angle=.55, el=None, amb=None, sat=1., heading=None):
    """a photographed sky (Poly Haven, CC0) and, with `sun`, its sun as a lamp of that strength where the picture has it (el: its height set by hand). turn: degrees about the zenith"""
    path = os.path.join(S.CACHE, "hdri", S.LIGHTS.get(light, (light,))[0] + "_4k.hdr"); im = bpy.data.images.load(path, check_existing=True); w, h = im.size
    px = np.empty(w * h * 4, "f4"); im.pixels.foreach_get(px); px = px.reshape(h, w, 4)
    band = np.minimum(px[h // 2 + 4:h // 2 + h // 30, :, :3], 3).mean((0, 1)); lum = TV.ndblur(px[..., :3].sum(2)); r, c = divmod(int(np.argmax(lum[h // 2:])), w); r += h // 2
    e, az = (r + .5) / h * math.pi - math.pi / 2, (c + .5) / w * 2 * math.pi; e = rad(el) if el is not None else e
    if heading is not None:                                                                    # where the sun shall stand
        turn = math.degrees(math.pi - az) - 90 + heading
    ph = math.pi - az - rad(turn)
    d = (math.cos(ph) * math.cos(e), math.sin(ph) * math.cos(e), math.sin(e))
    print("sun heading", round((90 - math.degrees(ph)) % 360), "height", round(math.degrees(e)), "horizon", np.round(band, 2), flush=True)
    S.world(light, turn) if light in S.LIGHTS else None
    sc = bpy.context.scene; nt = sc.world.node_tree; bg = next(q for q in nt.nodes if q.type == "BACKGROUND"); bg.inputs["Strength"].default_value = strength
    if sat != 1.:
        en = bg.inputs["Color"].links[0].from_socket; hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = sat; nt.links.new(en, hs.inputs["Color"]); nt.links.new(hs.outputs[0], bg.inputs["Color"])
        g = band.mean(); band = g + (band - g) * sat
    if amb is not None:                                                                                                       # what the eye sees of the sky and what lights the land may differ in strength (a graduated filter)
        lp = nt.nodes.new("ShaderNodeLightPath"); mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "FLOAT"; nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); mx.inputs[2].default_value = amb; mx.inputs[3].default_value = strength
        nt.links.new(mx.outputs[0], bg.inputs["Strength"])
    if sun:
        q = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); q.data.energy, q.data.angle, q.data.color = sun, rad(angle), lamp
        q.rotation_euler = Vector(d).to_track_quat("Z", "Y").to_euler(); sc.collection.objects.link(q)
    sc.view_settings.exposure, sc.view_settings.look = exposure, look
    q = np.minimum(px[h // 2 + 6:h // 2 + h // 70, :, :3], 4.).mean(0).reshape(256, w // 256, 3).mean(1); k = np.exp(-.5 * (np.arange(-24, 25) / 8.) ** 2); k /= k.sum(); q = np.stack([np.convolve(np.r_[q[-24:, i], q[:, i], q[:24, i]], k, "valid") for i in range(3)], 1)
    if sat != 1.:
        g = q.mean(1, keepdims=True); q = g + (q - g) * sat
    o = bpy.data.images.new("horizon", 256, 1, float_buffer=True); o.colorspace_settings.name = "Non-Color"; o.pixels.foreach_set(np.concatenate([q * strength * np.array(col), np.ones((256, 1))], 1).astype("f4").ravel()); o.update(); o.pack(); o.use_fake_user = True; AIR.update(strip="horizon", turn=rad(turn))
    AIR.update(col=tuple(float(a) * b * strength for a, b in zip(band, col)), d=haze, H=H, eye=eye, sun=d, glow=tuple(glow * q for q in lamp))
    return d


# --------------------------------------------------------------------------------------------------------------------------------- the land
class Raster:
    """a field over a square of the plan (x, z), filled from strokes and boxes"""
    def __init__(s, x, z, span, n=2048):
        s.x0, s.z0, s.span, s.n = x - span / 2, z - span / 2, span, n; s.a = np.zeros((n, n), "f4")

    def grid(s, x, z, r):
        c = s.span / s.n; i0, i1 = (int(np.clip((q - s.x0) / c, 0, s.n)) for q in (x - r, x + r)); j0, j1 = (int(np.clip((q - s.z0) / c, 0, s.n)) for q in (z - r, z + r))
        X, Z = np.meshgrid(s.x0 + (np.arange(i0, i1) + .5) * c, s.z0 + (np.arange(j0, j1) + .5) * c); return (slice(j0, j1), slice(i0, i1)), X, Z

    def stamp(s, x, z, a, lo, c, m):
        """a small picture (cells of c metres from lo, in the piece's own axes) set down at x, z and turned by a"""
        q, X, Z = s.grid(x, z, float(np.hypot(*(np.abs(lo) + np.array(m.shape) * c))))
        if X.size:
            dx, dz = X - x, Z - z; i, j = np.floor((dx * math.cos(a) - dz * math.sin(a) - lo[0]) / c).astype(int), np.floor((-dx * math.sin(a) - dz * math.cos(a) - lo[1]) / c).astype(int); ok = (i >= 0) & (j >= 0) & (i < m.shape[0]) & (j < m.shape[1])
            s.a[q] = np.maximum(s.a[q], np.where(ok, m[np.clip(i, 0, m.shape[0] - 1), np.clip(j, 0, m.shape[1] - 1)], 0))

    def stroke(s, a, b, r, fade, k=1.):
        a, b = np.array(a, float), np.array(b, float); m = (a + b) / 2; q, X, Z = s.grid(*m, np.linalg.norm(b - a) / 2 + r + fade + .5)
        if X.size:
            d = b - a; t = np.clip(((X - a[0]) * d[0] + (Z - a[1]) * d[1]) / max(d @ d, 1e-9), 0, 1); D = np.hypot(X - a[0] - t * d[0], Z - a[1] - t * d[1])
            s.a[q] = np.maximum(s.a[q], k * np.clip(1 - (D - r) / max(fade, 1e-3), 0, 1))

    def box(s, x, z, ang, lo, hi, k=1.):
        """ang: the turn of the piece in Blender (x, -z)"""
        q, X, Z = s.grid(x, z, max(map(abs, (*lo, *hi))) * 1.5 + 1); u, v = X - x, -(Z - z); ca, sa = math.cos(ang), math.sin(ang); p, r = u * ca + v * sa, -u * sa + v * ca
        s.a[q] = np.where((p > lo[0]) & (p < hi[0]) & (r > lo[1]) & (r < hi[1]), np.maximum(s.a[q], k), s.a[q])

    def at(s, x, z):
        u, v = np.clip((np.asarray(x, "f8") - s.x0) / s.span * s.n - .5, 0, s.n - 1.001), np.clip((np.asarray(z, "f8") - s.z0) / s.span * s.n - .5, 0, s.n - 1.001); i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
        return ((s.a[j, i] * (1 - u) + s.a[j, i + 1] * u) * (1 - v) + (s.a[j + 1, i] * (1 - u) + s.a[j + 1, i + 1] * u) * v).astype("f4")

    def image(s, name):
        im = bpy.data.images.new(name, s.n, s.n, float_buffer=True); im.colorspace_settings.name = "Non-Color"; px = np.ones((s.n, s.n, 4), "f4"); px[..., :3] = s.a[::-1, :, None]; im.pixels.foreach_set(px.ravel()); im.update(); return im


def noise(x, z, wl, seed=0):
    """value noise, 0..1"""
    x, z = np.asarray(x, "f8") / wl + seed * 17.3, np.asarray(z, "f8") / wl + seed * 5.1; i, j = np.floor(x), np.floor(z); u, v = x - i, z - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    h = lambda a, b: np.modf(np.abs(np.sin(a * 127.1 + b * 311.7) * 43758.5453))[0]  # noqa: E731
    return ((h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v).astype("f4")


STEEPCUT = (6, 3)                                                                               # how finely the steep quads of the ground are cut; a picture from the air needs less
LAND = None                                                                                     # the ground of the picture, for STEEP.dress()


class Ground(TV.Land):
    """terrain/view.py's land, plus what people wear into it: earth where the paths and the doors of the settlement are (kit_stone_turf_wear.json), nothing growing inside the houses"""
    wear = floor = calm = wall = path = track = graze = None; rain = .5; mild = 0.; eye_ = steep = seen_ = None                                              # mild: metres over which the turf rounds off the small relief (steep little banks stay bare of plants otherwise)

    def worn(s, x, z):
        if s.wear is None:
            return np.zeros(np.shape(x), "f4")
        if PATHS.ready(s):
            return PATHS.worn(s, x, z)
        w = s.wear.at(x, z); n = noise(x, z, 1.7, 1) * .5 + noise(x, z, .55, 2) * .3 + noise(x, z, .2, 3) * .2
        return np.clip((w * 1.5 - .25 - n) / .28 + .5, 0, 1) * (w > .01)

    def relief(s, x, z, dist):
        """hummocks lie down over a metre or two beside a path (no step at its edge); the path itself is trodden a little into the ground"""
        r, b = super().relief(x, z, dist)
        if lowland.STEEP:
            gx, gz = s.at(s.gx, x, z), s.at(s.gz, x, z); r = r + STEEP.shape(x, z, b, np.hypot(gx, gz), dist, g=(gx, gz))
        if s.mild:
            r = r * .28 + sum(super(Ground, s).relief(np.asarray(x) + a * s.mild, np.asarray(z) + c * s.mild, dist)[0] for a, c in ((1, 0), (-1, 0), (0, 1), (0, -1), (.5, .5), (-.5, .5), (.5, -.5), (-.5, -.5))) * .09
        if PATHS.ready(s):
            f = np.clip(s.floor.at(x, z), 0, 1); c = 0 * f if s.calm is None else np.clip(s.calm.at(x, z), 0, 1); return PATHS.relief(s, x, z, dist, r * (1 - .92 * np.maximum(c * c * (3 - 2 * c), f))), b
        if s.wear is not None:
            w = s.worn(x, z); f = np.clip(s.floor.at(x, z), 0, 1); q = np.clip(s.wear.at(x, z), 0, 1); q = q * q * (3 - 2 * q); soft = q if s.calm is None else np.clip(s.calm.at(x, z), 0, 1); soft = soft * soft * (3 - 2 * soft)
            r = r * (1 - .92 * np.maximum(soft, f)) - .055 * q - .028 * q * noise(x, z, 1.1, 5) - .016 * w * noise(x, z, .35, 6)
        return r, b

    def mesh(s, cam, eye, fov, mat, fine=.0026):
        global LAND
        o = PATHS.mesh(s, sys.modules[__name__], cam, eye, fov, mat, fine) if PATHS.ready(s) else super().mesh(cam, eye, fov, mat, fine)
        if lowland.STEEP:
            s.eye_ = (cam[0], cam[1], eye); s.seen_ = (cam, fov); STEEP.refine(s, sys.modules[__name__], cam, eye, fov, fine, steep_material(s), ku=STEEPCUT[0], kv=STEEPCUT[1]); LAND = s
        return o

    def z(s, x, z):
        return float(s.height(np.array([float(x)]), np.array([float(z)]))[0])


def tex_node(t, path, tile, data=False):
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; r = t.img(path, t.scaled(pos, tile), data); r.node.image.alpha_mode = "CHANNEL_PACKED"; return r                # (the houses' sets keep a wear mask in alpha: without this the colour is black where it is 0)


def noise_node(t, pos, wl, det=5):
    n = t.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1 / wl; n.inputs["Detail"].default_value = det; n.inputs["Roughness"].default_value = .6; t.link(pos, n.inputs["Vector"]); return n.outputs[0]


def boxblur(a, k):
    """a mean over (2k+1)^2 cells, twice"""
    for _ in range(2):
        for ax in (0, 1):
            p = np.pad(a, [(k + 1, k) if i == ax else (0, 0) for i in (0, 1)], mode="edge").cumsum(ax, dtype="f8"); n = a.shape[ax]; a = ((np.take(p, range(2 * k + 1, 2 * k + 1 + n), ax) - np.take(p, range(0, n), ax)) / (2 * k + 1)).astype("f4")
    return a


def hollows(L, worn, wet):
    """how deep each point of the trodden ground lies below the ground round it: 0 dry, above .77 under water (the lowest 3 to 7 % of it)"""
    c = worn.span / worn.n; m = worn.a > .06; j, i = np.nonzero(m); h = np.zeros(m.shape, "f4"); x, z = worn.x0 + (i + .5) * c, worn.z0 + (j + .5) * c
    h[m] = np.concatenate([L.height(x[k:k + 300000], z[k:k + 300000]) for k in range(0, len(x), 300000)]) if len(x) else 0; k = max(2, int(.45 / c)); w = boxblur(m.astype("f4"), k); lo = np.where(m, boxblur(h, k) / np.maximum(w, 1e-3) - h, -1) - .02 * (1 - np.clip(worn.a, 0, 1))
    out = Raster(worn.x0 + worn.span / 2, worn.z0 + worn.span / 2, worn.span, worn.n)
    if len(x):
        v = lo[m & (worn.a > .8)]; a, b = np.percentile(v, 62), np.percentile(v, 100 - (2 + 9 * wet)); out.a = np.where(m, np.clip((lo - a) / max(b - a, 1e-4) * .77, 0, 1), 0).astype("f4")
    return out


def over(t, under, w, top):
    """one surface over another, as two shaders and not one mixed colour: Cycles works out the one, forgets its values and goes on to the other, and skips what cannot be seen. In a single chain all values lie in one stack of 255 numbers,
    it runs over and the ground is black (grass/stack_test.py). In the game it is a lerp of the attributes"""
    mx = t.new("ShaderNodeMixShader"); goes = [l.to_socket for l in t.t.links if l.from_socket == under.outputs[0]]; t.link(w, mx.inputs[0]); t.link(under.outputs[0], mx.inputs[1]); t.link(top.outputs[0], mx.inputs[2])
    for q in goes:
        t.link(mx.outputs[0], q)
    return mx


def land_material(L=None, wet=0., tide=False):
    """terrain/view.py's landscape material; over it the far grass (grass/far.py), the worn earth where paths/lay.py does not draw the ways (OLDPATH; materials ST_Trodden and ST_Earth), and rain: darker, smoother ground"""
    worn = L is not None and L.wear is not None and not PATHS.ready(L); lowland.FLAT = worn; m = TV.land_material("land"); nt = m.node_tree; t = TV.NT(m); b = nt.nodes["Principled BSDF"]; top = b
    inn = {k: b.inputs[k].links[0].from_socket for k in ("Base Color", "Roughness", "Normal")}
    if L is not None:
        L.rain = wet
    wetter = []
    if tide:                                                                                  # what the last tide left wet: dark and smooth to a metre above the water, green weed just over it
        q = t.new("ShaderNodeNewGeometry").outputs["Position"]; s = t.new("ShaderNodeSeparateXYZ"); t.link(q, s.inputs[0]); zz = t.math("ADD", s.outputs[2], t.math("MULTIPLY", t.math("SUBTRACT", noise_node(t, q, 2.2), .5), .9)); d_ = t.math("SUBTRACT", 1., t.ramp(zz, .75, 1.15)); g_ = t.math("MULTIPLY", t.math("MULTIPLY", t.math("SUBTRACT", 1., t.ramp(zz, .25, .7)), t.ramp(noise_node(t, q, .7), .45, .62)), .65); wetter = [d_, g_]

    def surface(b, col, ro, no, shore=True):
        """rain and tide over one surface (no tide on the grass: it does not grow there, and with it the shader was too big)"""
        if wet:
            col = t.vec("SCALE", col, scale=1 - .22 * wet); ro = t.math("MULTIPLY", ro, 1 - .35 * wet)
        if wetter and shore:
            col = t.vec("SCALE", col, scale=t.math("SUBTRACT", 1., t.math("MULTIPLY", wetter[0], .55))); col = t.mix(wetter[1], col, (.030, .034, .010, 1.)); ro = t.math("SUBTRACT", ro, t.math("MULTIPLY", wetter[0], .42))
        for k, v in (("Base Color", col), ("Roughness", ro), ("Normal", no)):
            if isinstance(v, float):
                b.inputs[k].default_value = v
            else:
                t.link(v, b.inputs[k])
        return b
    if not os.environ.get("OLDGRASS"):
        w, *g = FARG.sward(t, bpy, *inn.values(), sun=AIR["sun"], planted=0. if "--bare" in sys.argv else 56., apart=True, lean=worn); gb = t.new("ShaderNodeBsdfPrincipled"); gb.inputs["Specular IOR Level"].default_value = b.inputs["Specular IOR Level"].default_value; top = over(t, b, w, surface(gb, *g, shore=False))
    surface(b, *inn.values())
    if worn:
        pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; r = L.wear; mp = t.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-r.x0 / r.span, 1 + r.z0 / r.span, 0); mp.inputs["Scale"].default_value = (1 / r.span,) * 3; t.link(pos, mp.inputs[0])
        w_ = Raster(r.x0 + r.span / 2, r.z0 + r.span / 2, r.span, r.n); c = r.span / r.n; g = (np.arange(r.n) + .5) * c; w_.a = np.concatenate([L.worn(*np.meshgrid(r.x0 + g, r.z0 + g[k:k + 256])) for k in range(0, r.n, 256)])
        x = t.new("ShaderNodeTexImage"); x.image = w_.image("worn"); x.extension = "EXTEND"; t.link(mp.outputs[0], x.inputs[0])
        s = t.new("ShaderNodeSeparateColor"); t.link(x.outputs[0], s.inputs[0]); w = s.outputs[0]
        M = os.path.join(PR, "Materials"); a = lambda q, k, tile, d=False: tex_node(t, os.path.join(M, q, f"T_{q}_{k}"), tile, d)  # noqa: E731
        n1 = t.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = .55; n1.inputs["Detail"].default_value = 5; t.link(pos, n1.inputs["Vector"]); n2 = t.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 2.3; n2.inputs["Detail"].default_value = 6; t.link(pos, n2.inputs["Vector"])
        k = t.ramp(n1.outputs[0], .38, .66); e = t.mix(k, a("ST_Trodden", "BaseColor_2K.png", 2.3), t.vec("MULTIPLY", a("ST_Earth", "BaseColor_2K.png", 1.9), (.80, .85, .93))); e = t.vec("MULTIPLY", e, tuple((1 - .30 * wet) * q for q in (1.0, .87, .70))); e = t.vec("SCALE", e, scale=t.math("ADD", .72, t.math("MULTIPLY", n2.outputs[0], .56)))
        nn = t.mix(k, a("ST_Trodden", "Normal_2K.jpg", 2.3, True), a("ST_Earth", "Normal_2K.jpg", 1.9, True))
        v = t.vec("SCALE", t.vec("SUBTRACT", nn, (.5, .5, 1.)), scale=1.6); en = t.vec("NORMALIZE", t.vec("ADD", t.new("ShaderNodeNewGeometry").outputs["Normal"], v))                    # the maps lie flat on the plan
        if wet:                                                                              # water stands where the trodden ground is lowest, damp round it
            hol = hollows(L, w_, wet); y = t.new("ShaderNodeTexImage"); y.image = hol.image("hollows"); y.extension = "EXTEND"; t.link(mp.outputs[0], y.inputs[0]); q = t.new("ShaderNodeSeparateColor"); t.link(y.outputs[0], q.inputs[0]); damp, pud = t.ramp(q.outputs[0], .05, .62), t.ramp(t.math("ADD", q.outputs[0], t.math("MULTIPLY", t.math("SUBTRACT", n2.outputs[0], .5), .12)), .74, .80)
        col, ro, no = e, .92 - .42 * wet, en; eb = t.new("ShaderNodeBsdfPrincipled"); eb.inputs["Specular IOR Level"].default_value = .05
        if wet:
            col = t.vec("SCALE", col, scale=t.math("SUBTRACT", 1., t.math("MULTIPLY", damp, .42))); ro = t.math("SUBTRACT", ro, t.math("MULTIPLY", damp, .22)); col = t.mix(pud, col, (.050, .040, .028, 1.)); ro = t.mix(pud, ro, .05, "FLOAT"); b2 = t.new("ShaderNodeMix", data_type="VECTOR"); t.link(pud, b2.inputs[0]); t.link(no, b2.inputs[4]); b2.inputs[5].default_value = (0, 0, 1); no = b2.outputs[1]
            t.link(t.mix(damp, .22, .5, "FLOAT"), eb.inputs["Specular IOR Level"])
        for k, v in (("Base Color", col), ("Roughness", ro), ("Normal", t.vec("NORMALIZE", no))):
            if isinstance(v, float):
                eb.inputs[k].default_value = v
            else:
                t.link(v, eb.inputs[k])
        over(t, top, w, eb)
    return m


def steep_material(L):
    """M_Land on the slopes near by, where grass/steep.py has cut the ground up finely: the same recipe without what never lies on a slope, and with every pattern laid on it from the side. In the game both are one material"""
    if L.wear is not None and not PATHS.ready(L):
        return None
    lowland.SIDE = True
    try:
        m = land_material(L, L.rain); m.name = "land_steep"
    finally:
        lowland.SIDE = False
    return m


def sea_material(L, cam, small=.5, deep=(.011, .020, .021), foam=1., lanes=0.):
    """the game's water for a still: ripples of 5 cm to 3 m that stand in gusts (so the sky breaks into streaks, not into blobs), rougher with distance where a pixel holds many of them;
    in the shallows the bottom shows through; along the shore a thin lace of foam that the last waves left"""
    m = bpy.data.materials.new("sea"); m.use_nodes = True; t = TV.NT(m); b = m.node_tree.nodes["Principled BSDF"]; pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; dist = t.new("ShaderNodeCameraData").outputs["View Distance"]; b.inputs["IOR"].default_value = 1.33

    def nz(wl, det=2, sx=.45, rot=.6, rough=.55):
        n = t.new("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = det; n.inputs["Roughness"].default_value = rough; n.inputs["Scale"].default_value = 1.; mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / wl, sx / wl, 1 / wl); mp.inputs["Rotation"].default_value = (0, 0, rot); t.link(pos, mp.inputs[0]); t.link(mp.outputs[0], n.inputs["Vector"]); return n.outputs[0]
    gust = t.math("ADD", .48, t.math("MULTIPLY", t.ramp(t.math("ADD", t.math("MULTIPLY", nz(46., 3, .35, .5), .65), t.math("MULTIPLY", nz(9., 3, .3, .55), .35)), .40, .60), .95)); h = None
    if lanes:                                                                                  # from the air: cat's paws and slicks of 60 to 500 m, drawn out along the wind, in place of one even ripple
        big_ = t.math("ADD", t.math("MULTIPLY", nz(430., 5, .30, .9, .6), .62), t.math("MULTIPLY", nz(95., 5, .35, .7, .62), .38)); paw = t.ramp(big_, .40, .60); gust = t.math("MULTIPLY", gust, t.math("ADD", 1. - .72 * lanes, t.math("MULTIPLY", paw, 1.35 * lanes)))
    for wl, amp, rot in (((6.5, .24, .55),) if lanes else ()) + ((2.6, .055 * (1 + .8 * bool(lanes)), .4), (.9, .034, .9), (.34, .030, .2), (.12, .0130, 1.1)):               # amplitude of each in metres; it dies where a pixel is wider than the wave
        v = t.math("MULTIPLY", t.math("MULTIPLY", nz(wl, 2, .55, rot), amp), t.math("SUBTRACT", 1., t.ramp(dist, wl * 90, wl * 420))); h = v if h is None else t.math("ADD", h, v)
    bp = t.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 1.; bp.inputs["Distance"].default_value = 1.; t.link(t.math("MULTIPLY", t.math("MULTIPLY", h, gust), small * 2.), bp.inputs["Height"])
    n = 1536; r = min(L.e * .49, 1270.); c = 2 * r / n; cx, cz = L.x0 + L.e / 2, L.z0 + L.e / 2; cx, cz = np.clip(cam[0], cx - L.e / 2 + r, cx + L.e / 2 - r), np.clip(cam[1], cz - L.e / 2 + r, cz + L.e / 2 - r)
    g = (np.arange(n) + .5) * c - r; X, Z = np.meshgrid(cx + g, cz + g); H = L.base(X, Z); sl = np.maximum(np.hypot(L.at(L.gx, X, Z), L.at(L.gz, X, Z)), .05); off = np.clip(-H / sl, -8, 60)                                          # metres from the water's edge
    rim = np.clip((r - np.maximum(np.abs(X - cx), np.abs(Z - cz))) / (.10 * r) - .1, 0, 1); rim = rim * rim * (3 - 2 * rim); off = 60 + (off - 60) * rim; H = -6.5 + (H + 6.5) * rim           # the maps end in deep water: what lies at their border is drawn on for ever, and an island there made a straight seam across the sea
    R = Raster(cx, cz, 2 * r, n); R.a = np.clip(off / 60 + .14, 0, 1).astype("f4"); im = R.image("shore"); D = Raster(cx, cz, 2 * r, n); D.a = np.clip(-H / 6., 0, 1); im2 = D.image("depth")

    def field(im, k):
        mp = t.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-(cx - r) / (2 * r), 1 + (cz - r) / (2 * r), 0); mp.inputs["Scale"].default_value = (1 / (2 * r),) * 3; t.link(pos, mp.inputs[0]); x = t.new("ShaderNodeTexImage"); x.image = im; x.extension = "EXTEND"; x.interpolation = "Cubic"; t.link(mp.outputs[0], x.inputs[0]); s = t.new("ShaderNodeSeparateColor"); t.link(x.outputs[0], s.inputs[0]); return t.math("MULTIPLY", s.outputs[0], k)
    o = t.math("SUBTRACT", field(im, 60.), 8.4); d = field(im2, 6.)
    wob = t.math("ADD", o, t.math("MULTIPLY", t.math("SUBTRACT", nz(7., 4, 1., 0.), .5), 5.)); band = t.math("ADD", t.math("SUBTRACT", 1., t.ramp(wob, .3, 1.5)), t.math("MULTIPLY", t.math("MULTIPLY", t.ramp(wob, 1.2, 2.4), t.math("SUBTRACT", 1., t.ramp(wob, 2.4, 6.5))), .55))
    vo = t.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"; wv = t.vec("ADD", pos, t.vec("SCALE", t.vec("SUBTRACT", _col(t, pos, 1.7), (.5, .5, .5)), scale=.5)); vo.inputs["Scale"].default_value = 3.2; t.link(wv, vo.inputs["Vector"]); v2 = t.new("ShaderNodeTexVoronoi"); v2.feature = "DISTANCE_TO_EDGE"; v2.inputs["Scale"].default_value = 11.; t.link(wv, v2.inputs["Vector"])
    lace = t.math("MAXIMUM", t.math("SUBTRACT", 1., t.ramp(vo.outputs[0], .01, .09)), t.math("MULTIPLY", t.math("SUBTRACT", 1., t.ramp(v2.outputs[0], .02, .16)), .75)); br = t.ramp(nz(1.6, 5, 1., .3, .65), .40, .66)
    if lanes:                                                                                  # from the air the surf is a broken line: wide where the swell comes in, hardly there in the lee of a stone
        band = t.math("MULTIPLY", band, t.math("ADD", .10, t.math("MULTIPLY", t.math("MULTIPLY", t.ramp(nz(41., 4, 1., .2), .40, .62), t.ramp(nz(9., 3, 1., .5), .34, .58)), .95)))
    f = t.math("MULTIPLY", t.math("MULTIPLY", t.math("MINIMUM", band, 1.), t.math("MULTIPLY", lace, br)), .85 * foam)
    shal = t.math("EXPONENT", t.math("MULTIPLY", d, -1.1)); bed = t.mix(nz(.5, 5, 1., 0., .7), (.020, .021, .014, 1.), (.075, .068, .045, 1.)); col = t.mix(t.math("MULTIPLY", shal, .85), (*deep, 1.), bed); t.link(t.mix(f, col, (.60, .63, .63, 1.)), b.inputs["Base Color"])
    t.link(t.math("ADD", t.math("ADD", .035, t.math("MULTIPLY", t.math("MULTIPLY", t.ramp(dist, 15., 420.), .17), gust)), t.math("MULTIPLY", f, .6)), b.inputs["Roughness"]); t.link(bp.outputs[0], b.inputs["Normal"]); hazed(t, m, b); return m


def _col(t, pos, wl):
    n = t.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1 / wl; n.inputs["Detail"].default_value = 3; t.link(pos, n.inputs["Vector"]); return n.outputs["Color"]


def water(L, cam, amp=.05, wave=5., seed=1, wind=60., wide=60., small=.35, foam=1., lanes=0.):
    """the sea with real waves in the mesh near a low camera. amp: height of the swell in metres (r.m.s.), wave: its longest wavelength, small: strength of the ripples in the shader"""
    m = sea_material(L, cam, small, foam=foam, lanes=lanes); rng = np.random.default_rng(seed)
    R = np.concatenate([[.3], np.geomspace(1., 700., 640), np.geomspace(900., 110000., 40)]); A = np.linspace(rad(cam[3] - wide), rad(cam[3] + wide), 700); r, a = np.meshgrid(R, A, indexing="ij"); x, z = cam[0] + r * np.sin(a), cam[1] - r * np.cos(a); h = np.zeros(x.shape)
    for i in range(80):                                                                        # a short sea off one wind, crests sharper than troughs
        wl = wave * rng.uniform(.03, 1.) ** 1.7 + .22; d = rad(wind + rng.normal(0, 32)); k = 2 * math.pi / wl; ph = k * (x * math.sin(d) - z * math.cos(d)) + rng.uniform(0, 6.28); w = amp * .33 * (wl / wave) ** .72
        fade = np.clip((wl / 2.6 - r * .006) / (wl / 2.6), 0, 1); s_ = np.sin(ph); h += w * fade * (s_ + .22 * np.cos(2 * ph))
    if lanes:                                                                                  # groups of waves and quiet water between them, so that no train of ripples runs on evenly
        h *= 1 - lanes + lanes * 1.7 * np.clip((noise(x, z, 210., 51) * .5 + noise(x, z, 58., 52) * .32 + noise(x, z, 19., 53) * .18 - .34) / .36, 0, 1)
    q = np.clip((r - 260.) / 430., 0, 1); h *= 1 - q * q * (3 - 2 * q)                         # the rings are too wide for waves beyond 700 m: they fade out before, or the sea has a line across it
    n, k = r.shape; i = np.arange((n - 1) * k).reshape(n - 1, k)[:, :-1].ravel(); F = np.stack([i, i + 1, i + 1 + k, i + k], 1); me = bpy.data.meshes.new("water"); me.from_pydata([], [], []); me.vertices.add(n * k); me.vertices.foreach_set("co", np.stack([x, -z, h], -1).astype("f4").ravel())
    me.loops.add(len(F) * 4); me.loops.foreach_set("vertex_index", F.ravel().astype("i4")); me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(len(F), dtype="i4") * 4); me.polygons.foreach_set("use_smooth", np.ones(len(F), bool)); me.update(calc_edges=True); me.materials.append(m)
    if me.polygons[0].normal.z < 0:
        me.flip_normals()
    w = bpy.data.objects.new("water", me); bpy.context.scene.collection.objects.link(w); return w


# --------------------------------------------------------------------------------------------------------------------------------- houses, boats, things
WJ, BASE, MATS = {}, {}, {}


def world():
    if not WJ:
        WJ.update(json.load(open(os.path.join(WORLD, "World.json"))))
    return WJ


def through(m):
    """blades on the houses: light passes through (the glb names a _trans picture; Blender 4.5 does not read that extension)"""
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None); D = os.path.join(PR, "Plants", "textures"); f = [x for x in os.listdir(D) if x.startswith(m.name.split(".")[0] + "_trans")]
    if not b or not f:
        return
    nt = m.node_tree; L = nt.links.new; x = nt.nodes.new("ShaderNodeTexImage"); x.image = bpy.data.images.load(os.path.join(D, f[0]), check_existing=True); va = nt.nodes.new("ShaderNodeVertexColor")
    mu = nt.nodes.new("ShaderNodeMix"); mu.data_type, mu.blend_type = "RGBA", "MULTIPLY"; mu.inputs["Factor"].default_value = 1; L(x.outputs["Color"], mu.inputs["A"]); L(va.outputs["Color"], mu.inputs["B"])
    tr, ms = nt.nodes.new("ShaderNodeBsdfTranslucent"), nt.nodes.new("ShaderNodeMixShader"); ms.inputs[0].default_value = .45; out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    L(mu.outputs["Result"], tr.inputs["Color"]); L(b.outputs[0], ms.inputs[1]); L(tr.outputs[0], ms.inputs[2]); L(ms.outputs[0], out.inputs["Surface"]); b.inputs["Specular IOR Level"].default_value = .4


def path_of(name):
    for d in ("Village", "Hunt", "Animals", "Plants", "Cliffs"):
        f = os.path.join(PR, d, name + ".glb")
        if os.path.exists(f):
            return f
    raise SystemExit("no exported file " + name)


def mem(what):
    import subprocess
    print("memory", round(time.time() - T0), "s", what, subprocess.run(["footprint", "-p", str(os.getpid())], capture_output=True, text=True).stdout.split("Footprint:")[-1][:12].strip(), flush=True)


def slim(me):
    """vertex paint as bytes: a quarter of the memory"""
    for c in [c for c in me.color_attributes if c.data_type == "FLOAT_COLOR"]:
        n = len(c.data); q = np.empty(n * 4, "f4"); c.data.foreach_get("color", q); nm, dom, act = c.name, c.domain, me.color_attributes.active_color_name; me.color_attributes.remove(c); d = me.color_attributes.new(nm, "BYTE_COLOR", dom); d.data.foreach_set("color", np.clip(q, 0, 1)); me.color_attributes.active_color_name = act or nm; me.color_attributes.render_color_index = me.color_attributes.active_color_index


def base(name):
    if PREP and "prop_" not in name:
        return []
    return base_(name)


def base_(name):
    """the exported .glb once: [(mesh, matrix)]; one set of materials for all houses and things. name~lite: its far LOD (lite.py)"""
    if name in BASE:
        return BASE[name]
    kind = name.split("~")[1] if "~" in name else "full"; lite = kind != "full"; f = path_of(name.split("~")[0]); g = os.path.join(CACHE, kind, os.path.basename(f)[:-4] + ".blend"); fresh = os.path.exists(g) and os.path.getmtime(g) > os.path.getmtime(f)
    if lite and not fresh:
        print("no far LOD of", name, flush=True); BASE[name] = base_(name.split("~")[0] + ("~lite" if kind == "far" else "")); return BASE[name]
    if fresh:
        with bpy.data.libraries.load(g) as (src, dst):
            dst.objects = src.objects
        new = [q for q in dst.objects if q]
        for o in new:
            bpy.context.scene.collection.objects.link(o)
    else:
        new = S.load(f)
    got = []; kit = os.sep + "Village" + os.sep in f or os.sep + "Hunt" + os.sep in f; bpy.context.view_layer.update()
    for o in new:
        if o.type != "MESH":
            continue
        for i, m in enumerate(o.data.materials):
            if m and kit:
                k = m.name.split(".")[0]
                if k not in MATS:
                    m.name = "vk_" + k; MATS[k] = m
                    if k.startswith("pl_"):
                        n0 = m.name; m.name = k; through(m); m.name = n0
                o.data.materials[i] = MATS[k]
        slim(o.data); o.data.use_fake_user = True; got.append((o.data, o.matrix_world.copy()))
    print("exported", name, sum(len(q[0].polygons) for q in got), "triangles", flush=True)
    for o in new:
        bpy.data.objects.remove(o)
    if kit:
        bpy.data.orphans_purge(do_recursive=True)
    BASE[name] = got; return got


def put(name, M, tag=None, **vis):
    r = []
    for me, mw in base(name):
        o = bpy.data.objects.new(tag or name, me); o.matrix_world = M @ mw; bpy.context.scene.collection.objects.link(o); r.append(o)
        for k, v in vis.items():
            setattr(o, k, v)
    return r


def T(x, z, h, turn=0., s=1., tilt=None):
    """turn: Blender degrees about up, for a piece whose front is +X; tilt: the ground's normal"""
    M = Matrix.Translation((x, -z, h))
    if tilt is not None:
        M = M @ Vector((0, 0, 1)).rotation_difference(Vector(tilt)).to_matrix().to_4x4()
    return M @ Matrix.Rotation(rad(turn), 4, "Z") @ Matrix.Scale(s, 4)


def facing(x, z, tx, tz):
    """the turn that points +X from (x, z) to (tx, tz) of the plan"""
    return math.degrees(math.atan2(-(tz - z), tx - x))


TIMBER = ("shed", "cottage", "tall", "stilt", "longhouse", "hallhouse", "stickhall")
VAR = {}


def plots(x, z, r):
    """the plots of World.json round a place as ADragonVillage lays them: mesh by name or by index, yaw + 90 degrees, sunk"""
    out = []
    for i, p in enumerate(world()["village"]):
        if abs(p["x"] - x) > r or abs(p["z"] - z) > r:
            continue
        k = p["kind"]; v = VAR.setdefault(k, [q for q in "abcd" if os.path.exists(os.path.join(PR, "Village", f"{k}_{q}.glb"))]); m = p.get("mesh") or f"{k}_{v[((i + 1) * 7919) % len(v)]}"
        out.append(dict(p, mesh=m, turn=math.degrees(p["yaw"]) - 90, z0=p["h"] - p.get("sink", .35)))
    return out


BOX = {}


def box(name):
    if name not in BOX:
        lo, hi = np.full(3, 1e9), np.full(3, -1e9)
        for me, mw in base(name):
            q = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", q); q = q.reshape(-1, 3) @ np.array(mw.to_3x3()).T + np.array(mw.translation); lo, hi = np.minimum(lo, np.percentile(q, 2, 0)), np.maximum(hi, np.percentile(q, 98, 0))
        BOX[name] = (lo, hi) if hi[0] > lo[0] else (np.full(3, -1.), np.full(3, 1.))
    return BOX[name]


FOOT = {}


def foot(name, grow, c=.2):
    """the ground a building really stands on, seen from above: cells of 20 cm under anything between knee height and the roof; a yard behind a low wall stays open. grow: metres added round it"""
    if (name, grow) not in FOOT:
        lo, hi = box(name); lo, hi = lo[:2] - 3., hi[:2] + 3.; n = np.ceil((hi - lo) / c).astype(int); m = np.zeros(n, "f4")
        for me, mw in base(name):
            q = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", q); q = q.reshape(-1, 3) @ np.array(mw.to_3x3()).T + np.array(mw.translation); q = q[q[:, 2] > .75]; i = ((q[:, :2] - lo) / c).astype(int); i = i[((i >= 0) & (i < n)).all(1)]; m[i[:, 0], i[:, 1]] = 1
        m = (boxblur(m, 1) > .30).astype("f4"); k = int(grow / c); FOOT[name, grow] = lo, c, (boxblur(m, k) > .02).astype("f4") if k else m
    return FOOT[name, grow]


def seen(cam, head, half, x, z, r=12., behind=16.):
    """in the picture, or near enough to throw its shadow into it"""
    dx, dz = x - cam[0], z - cam[1]; d = math.hypot(dx, dz)
    if d < behind + r:
        return True
    a = (math.degrees(math.atan2(dx, -dz)) - head + 180) % 360 - 180; return abs(a) < half + math.degrees(math.asin(min(r / d, 1)))


MAN = {}


def reseat(L, p):
    """World.json's plots carry the height of the ground before the land was repaired: a house that would hang in the air or lie deep in the slope is set on the ground of today, its lowest course at the lowest ground under it"""
    if not MAN:
        for f in ("harbour", "stone_turf"):
            MAN.update(json.load(open(os.path.join(PR, "Village", f"MANIFEST_{f}.json")))["files"])
    q = MAN.get(p["mesh"] + ".glb")
    if not q or p["kind"] in ("jetty", "netrack") or p["mesh"].startswith("austrvarda"):
        return
    lo, hi = q.get("bounds_min"), q.get("bounds_max")
    if not lo:
        return
    a, s = rad(p["turn"]), p.get("s", 1.); u = np.linspace(0, 1, 7); U, V = (k.ravel() for k in np.meshgrid(u, u)); X, Y = (lo[0] + .5 + U * (hi[0] - lo[0] - 1.)) * s, (lo[1] + .5 + V * (hi[1] - lo[1] - 1.)) * s
    g = np.array([L.z(p["x"] + x * math.cos(a) - y * math.sin(a), p["z"] - x * math.sin(a) - y * math.cos(a)) for x, y in zip(X, Y)]); hang, deep = p["z0"] + lo[2] - g.min(), g.max() - p["z0"]
    if hang > .15 or deep > 1.6:
        p["z0"] = float(g.min() - lo[2] - .05); print("set on the ground:", p["mesh"], round(p["x"]), round(p["z"]), "hung", round(hang, 2), "deep", round(deep, 2), flush=True)


def village(L, x, z, r, span=160., skip=(), wide=1.15, paths=True, n=2048, view=None, full=60., lod="~lite"):
    """view: (x, z, heading, half angle) of the camera: only what it sees is loaded, beyond `full` metres as far LOD"""
    """houses, walls, racks and boats round a place, and the wear between them on the ground"""
    P = [p for p in plots(x, z, r) if p["mesh"] not in skip]; L.wear, L.floor, L.calm, L.wall = (Raster(x, z, span, n) for _ in range(4)); W = json.load(open(os.path.join(PR, "Village", "kit_stone_turf_wear.json")))
    if view:
        P = [p for p in P if seen(view, view[2], view[3], p["x"], p["z"], p.get("r", 9.) + 3)]
    for p in P:
        reseat(L, p)
        away = math.hypot(p["x"] - view[0], p["z"] - view[1]) if view else 0; put(p["mesh"] + ("" if not view else "~mid" if away <= full else lod if away < 170 else "~far"), T(p["x"], p["z"], p["z0"], p["turn"], p.get("s", 1)), "house"); a = rad(p["turn"]); lo, hi = box(next((k for k in (p["mesh"], p["mesh"] + "~mid", p["mesh"] + "~lite", p["mesh"] + "~far", p["mesh"]) if k in BASE), p["mesh"]))
        if p["kind"] not in ("square", "netrack", "faering", "jetty", "deedpost") and p["kind"] != "garth" and not PREP:
            key = next(k for k in (p["mesh"], p["mesh"] + "~mid", p["mesh"] + "~lite", p["mesh"] + "~far") if k in BASE); L.floor.stamp(p["x"], p["z"], a, *foot(key, .0)); L.wall.stamp(p["x"], p["z"], a, *foot(key, .9))
        w = lambda q: (p["x"] + q[0] * math.cos(a) - q[1] * math.sin(a), p["z"] - (q[0] * math.sin(a) + q[1] * math.cos(a)))  # noqa: E731
        for g in W.get(p["mesh"], []):
            for s in g["strokes"]:
                L.wear.stroke(w(s["a"]), w(s["b"]), s["r"] + .15, g["fade_m"]); L.calm.stroke(w(s["a"]), w(s["b"]), s["r"] + .3, g["fade_m"] + 1.6)
        if p["kind"] == "square":
            L.wear.stroke(w((-3, 0)), w((3, 0)), 5.0, 4.0)
    if paths:                                                                                  # scenes/paths.py: ways of least effort, each with its own width; drawn through a wobble, so that no edge is a line
        R = Raster(x, z, span, n); q = R.span / n
        for s in json.load(open(os.path.join(WORLD, "Paths.json")))["settlements"].values():
            N = s["nodes"]
            for i, j in s["links"]:
                a, b = N[i], N[j]
                if min(max(abs(a[0] - x), abs(a[1] - z)), max(abs(b[0] - x), abs(b[1] - z))) < span / 2 + 8:
                    w = (a[4] + b[4]) / 2 * wide; R.stroke(a[:2], b[:2], w * .28, w * .42 + .22); L.calm.stroke(a[:2], b[:2], w * .4, 1.9)
        g = (np.arange(n) + .5) * q; L.path = Raster(x, z, span, n)
        for k in range(0, n, 256):
            X, Z = np.meshgrid(R.x0 + g, R.z0 + g[k:k + 256]); dx = (noise(X, Z, 3.1, 11) - .5) * .8 + (noise(X, Z, .8, 12) - .5) * .3; dz = (noise(X, Z, 3.1, 13) - .5) * .8 + (noise(X, Z, .8, 14) - .5) * .3
            v = R.at(X + dx, Z + dz); L.path.a[k:k + 256] = v; L.wear.a[k:k + 256] = np.maximum(L.wear.a[k:k + 256], v)
    print(len(P), "plots", flush=True); mem("village"); return P


# --------------------------------------------------------------------------------------------------------------------------------- plants
def islands(me):
    """a label per vertex for every blade"""
    n = len(me.vertices); e = np.empty(len(me.edges) * 2, np.int32); me.edges.foreach_get("vertices", e); e = e.reshape(-1, 2); lab = np.arange(n, dtype=np.int32)
    while True:
        k = np.minimum(lab[e[:, 0]], lab[e[:, 1]]); q = lab.copy(); np.minimum.at(q, e[:, 0], k); np.minimum.at(q, e[:, 1], k); q = q[q]
        if (q == lab).all():
            return lab
        lab = q


def nothing(*a, **k):
    pass


def thinned(me, keep=.36, wide=1.6):
    """a tile for 5 m and more: a third of the blades, each wider"""
    import bmesh
    lab = islands(me); me = me.copy(); n = len(me.vertices); co = np.empty(n * 3, "f4"); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3); cnt = np.maximum(np.bincount(lab, minlength=n), 1); mid = np.stack([np.bincount(lab, co[:, j], n) / cnt for j in range(3)], 1)[lab]
    co[:, :2] += (co - mid)[:, :2] * (wide - 1); me.vertices.foreach_set("co", co.ravel()); gone = np.modf(lab * .7548777)[0] > keep; bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(gone)[0]], context="VERTS"); bm.to_mesh(me); bm.free(); return me


CUT = {}


def tufts(name, k, thin=False):
    """an exported tile cut into k x k squares by the feet of its blades, each about its own middle: laid one by one they follow every hollow, and a lawn can thin out instead of ending at a tile's edge"""
    key = (name, k, thin)
    if key in CUT:
        return CUT[key]
    import bmesh
    f = os.path.join(CACHE, "tufts", f"{name}_{k}{'t' if thin else ''}.blend"); g = os.path.join(PR, "Plants", f"PL_{name}.glb")
    if os.path.exists(f) and os.path.getmtime(f) > os.path.getmtime(g):                       # cut before
        with bpy.data.libraries.load(f) as (a, b):
            b.meshes = a.meshes
        for me in b.meshes:                                                                    # one material for all who share it
            me.use_fake_user = True
            for i, m in enumerate(me.materials):
                k_ = m.name.split(".")[0]; own = next((q for q in bpy.data.materials if q.name.split(".")[0] == k_ and q.get("pl") and q != m and q.library is None and q.get("one")), None)
                if own:
                    me.materials[i] = own
                else:
                    m["one"] = 1
        CUT[key] = list(b.meshes); return CUT[key]
    src = SC.lib("PL_" + name); me0 = thinned(src) if thin else src.copy(); big = "_4m_" in name; e0, e1 = (-2., 2.) if big else (0., 1.); lab = islands(me0); n = len(me0.vertices); co = np.empty(n * 3, "f4"); me0.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    low = np.full(n, 1e9); np.minimum.at(low, lab, co[:, 2]); foot = co[:, 2] <= low[lab] + 1e-4; fx_ = np.zeros((n, 2)); fx_[lab[foot]] = co[foot, :2]; ij = np.clip(((fx_[lab] - e0) / (e1 - e0) * k).astype(int), 0, k - 1); cell = ij[:, 1] * k + ij[:, 0]; out = []
    for c in range(k * k):
        gone = np.nonzero(cell != c)[0]
        if len(gone) == n:
            continue
        me = me0.copy(); bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.verts[i] for i in gone], context="VERTS"); w = (e1 - e0) / k; bmesh.ops.translate(bm, verts=bm.verts, vec=(-(e0 + (c % k + .5) * w), -(e0 + (c // k + .5) * w), 0)); bm.to_mesh(me); bm.free(); me.use_fake_user = True; out.append(me)
    for q in bpy.data.images:                                                                  # the pictures stay outside the file
        g = os.path.normpath(bpy.path.abspath(q.filepath or ""))
        if q.packed_file and os.path.isfile(g):
            q.unpack(method="REMOVE"); q.filepath = g
    bpy.data.meshes.remove(me0); os.makedirs(os.path.dirname(f), exist_ok=True); bpy.data.libraries.write(f, set(out), path_remap="ABSOLUTE", compress=True); CUT[key] = out; return out


COMBED = ("turf", "fescue", "sedge")


def grass(L, cam, head, near=28., reach=110., wide=62., wear=True, keep=None, tall=.22, seed=7, long=0., cut=11., rank=1., more=None, **_):
    """the exported plants on the ground, by the game's cover maps, sizes and tint: tufts of 25 cm to `cut` metres, of 50 cm to `near`, of 1 m beyond, each on its own bit of ground. They thin out and lie lower where people walk,
    and stand long along the walls. more: what grows beyond the cover maps' share, as heath, dry or flower: (x, z) -> 0 to 1. long: share of uncut grass where the cover map says cropped turf"""
    c = fx.Arrays(); rng = np.random.default_rng(seed); x0, z0 = cam[0], cam[1]; hd = rad(head); up = max(cam[2] - L.z(x0, z0), 0); cw = math.cos(rad(wide))

    def ask(x, z, what="tint"):
        x, z = np.asarray(x, "f8"), np.asarray(z, "f8"); b = L.base(x, z); sl = np.hypot(L.at(L.gx, x, z), L.at(L.gz, x, z))
        G = lowland.low(c, fx.X(c, x), fx.X(c, -z), fx.X(c, b), fx.X(c, sl), fx.X(c, np.zeros(x.shape, "f4")), surface=what, side=STEEP.noises(fx, lowland, x, z, b, L.at(L.gx, x, z), L.at(L.gz, x, z)) if lowland.STEEP else None); G["slope"] = fx.X(c, sl)
        for k_, f_ in (more or {}).items():
            G[k_] = G[k_] + fx.X(c, np.asarray(f_(x, z), "f4"))
        return G
    old = bool(os.environ.get("OLDGRASS")); n, span = (900, 2 * reach + 12) if old else (900, 2 * max(reach, 300.) + 12); g = (np.arange(n) + .5) / n * span - span / 2; X, Z = np.meshgrid(x0 + g, z0 + g[::-1])
    A = np.concatenate([ask(X[k:k + 100].ravel(), Z[k:k + 100].ravel())["base"].v for k in range(0, n, 100)]).reshape(n, n, 3)
    im = bpy.data.images.new("ground_tint", n, n, float_buffer=True); im.colorspace_settings.name = "Non-Color"; px = np.ones((n, n, 4), "f4"); px[..., :3] = A; im.pixels.foreach_set(px.ravel()); got = dict(tuft=0, tile=0, clump=0, rank=0); lost = []
    field = lambda R, x, z: np.clip(R.at(x, z), 0, 1) if R is not None and L.wear is not None else np.zeros(np.shape(x), "f4")  # noqa: E731
    eaten = lambda x, z: 0. if L.graze is None else np.clip(L.graze.at(x, z) * 1.25 - .55 * noise(x, z, .9, 33) - .25 * noise(x, z, .3, 34) + .12, 0, .8) * (L.graze.at(x, z) > .02)  # noqa: E731   where sheep stand the turf is short
    bare = lambda x, z: np.maximum(L.worn(x, z) if wear and L.wear is not None else 0, field(L.floor, x, z))  # noqa: E731
    walls = lambda x, z: field(L.wall, x, z) * (field(L.floor, x, z) < .5)  # noqa: E731
    inn = lambda x, z, m: ((x - x0) * math.sin(hd) - (z - z0) * math.cos(hd)) > cw * np.hypot(x - x0, z - z0) - m  # noqa: E731

    def colour(o, name, size):
        k = TV.K.get((TV.kind_of("PL_" + name) or "none") + str(size)); g_ = (1.10, 1., .74) if name.startswith(("fescue", "tussock")) else (1., 1., 1.); o.color = (*(w_ / max(q, 1e-3) for q, w_ in zip(k, g_)), 1) if k else (0, 0, 0, 1); o["meadow"] = 1              # the long grass keeps its straw: its leaf shines blue under a grey sky

    def sown(x, z, w, meshes, yaw, s, sz, size, lift=-.012):
        """meshes: (name, mesh) for each point"""
        e = w * .42; h0 = L.height(x, z); hx = L.height(x + e, z) - L.height(x - e, z); hy = L.height(x, z - e) - L.height(x, z + e); miss = np.abs(hx) * 0
        for i in range(len(x)):
            nm, me = meshes[i]; o = bpy.data.objects.new("PL_" + nm, me); bpy.context.scene.collection.objects.link(o); nrm = Vector((-hx[i] / (2 * e), -hy[i] / (2 * e), 1)).normalized()
            o.matrix_world = Matrix.Translation((x[i], -z[i], float(h0[i]) + lift - miss[i])) @ Vector((0, 0, 1)).rotation_difference(nrm).to_matrix().to_4x4() @ Matrix.Rotation(yaw[i], 4, "Z") @ Matrix.Diagonal((s[i], s[i], sz[i], 1)); o.pass_index = 1; colour(o, nm, size)

    def laid(far1, size):
        """moss, bog and heather are one skin: whole tiles, every point on the ground under it, the rim drawn under the neighbours. size 4: patches for the distance, tilted and sunk"""
        P = (np.array(list(far1)) + .5) * (1. if size == 1 else 2.7); Q = list(far1.values()); P = P + rng.uniform(-.08, .08, P.shape) * (1 if size == 1 else 5)
        for (x, z), q in zip(P, Q):
            k0 = q[0] if size == 1 else {"crowberry": "heather_green"}.get(q[0], q[0]); ab = [a for a in "abcdef" if os.path.exists(os.path.join(PR, "Plants", f"PL_{k0}_{size}m_{a}.glb"))]; nm = f"{k0}_{size}m_{ab[rng.integers(len(ab))]}"; me = SC.lib("PL_" + nm); s = rng.uniform(1.12, 1.24) if size == 1 else rng.uniform(.95, 1.1); yaw = rng.integers(4) * math.pi / 2 + rng.normal(0, .1); a, b_ = math.cos(yaw) * s, math.sin(yaw) * s
            if size == 1 and (q[0] == "bog" or math.hypot(x - x0, z - z0) < 4.5):
                me = me.copy(); c_ = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", c_); c_ = c_.reshape(-1, 3); u, v = c_[:, 0] - .5, c_[:, 1] - .5; e = np.maximum(np.abs(u), np.abs(v)); wx, wy = x + a * u - b_ * v, -z + b_ * u + a * v; g = np.linspace(-.95, .95, 24); GX, GZ = np.meshgrid(x + g, z + g); H = L.height(GX, GZ)
                i_, j_ = np.clip((wx - x + .95) / 1.9 * 23, 0, 22.99), np.clip((-wy - z + .95) / 1.9 * 23, 0, 22.99); i0, j0 = i_.astype(int), j_.astype(int); fu, fv = i_ - i0, j_ - j0; h = (H[j0, i0] * (1 - fu) + H[j0, i0 + 1] * fu) * (1 - fv) + (H[j0 + 1, i0] * (1 - fu) + H[j0 + 1, i0 + 1] * fu) * fv
                t_ = np.clip((.5 * e + .5 * np.hypot(u, v) - .17 - .10 * noise(wx, wy, .35, 13)) / .24, 0, 1); t_ = t_ * t_ * (3 - 2 * t_); lift_ = c_[:, 2] * s * rng.uniform(.8, 1.05)
                c_[:, 0], c_[:, 1], c_[:, 2] = wx - x, wy + z, h - float(H.mean()) + (lift_ * (1 - .97 * t_) - .012 - .07 * t_ if q[0] == "bog" else lift_ - .012 - .11 * np.clip((e - .34) / .16, 0, 1) ** 1.5); me.vertices.foreach_set("co", c_.astype("f4").ravel()); me.update(); M = Matrix.Translation((x, -z, float(H.mean())))
            else:
                u, v = (q_.ravel() for q_ in np.meshgrid((-.48 * size, 0, .48 * size), (-.48 * size, 0, .48 * size))); h9 = L.height(x + u, z - v); fx_, fy, f0 = np.linalg.lstsq(np.stack([u, v, np.ones(9)], 1), h9, rcond=None)[0]; miss = float(np.abs(fx_ * u + fy * v + f0 - h9).max())
                if miss > (.10 if size == 1 else .30):                                       # a stiff tile would stand out over the edge of a bank: thin turf grows there instead
                    lost.append((x, z, size)); continue
                M = Matrix.Translation((x, -z, float(f0) - min(miss, .3) * .8 - (.05 if size > 1 else .03))) @ Vector((0, 0, 1)).rotation_difference(Vector((-fx_, -fy, 1)).normalized()).to_matrix().to_4x4() @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(s, 4) @ Matrix.Translation((-.5, -.5, 0) if size == 1 else (0, 0, 0))
            o = bpy.data.objects.new("PL_" + nm, me); bpy.context.scene.collection.objects.link(o); o.matrix_world = M; o.pass_index = int(size == 1); colour(o, nm, size); got["tile"] += 1

    def kinds(x, z, big):
        """what grows at each point: the cover map's shares, drawn from slow noise where a kind makes patches"""
        out = [None] * len(x)
        for k0 in range(0, len(x), 200000):
            q = slice(k0, k0 + 200000); G = ask(x[q], z[q]); v = {k: np.asarray(G[k].v, "f4") * np.ones(len(x[q]), "f4") for k in ("beach", "cover", "lip", "river", "slope", "hag", "stony", "bog", "heath", "flower", "home", "graze", "dry")}; m = len(x[q]); r = rng.random((5, m)); f = noise(x[q], z[q], 3.2, 3) * .55 + noise(x[q], z[q], 9., 4) * .45; p2 = noise(x[q], z[q], 1.3, 8) * .6 + r[4] * .4
            no = (v["beach"] > .35) | (v["cover"] > .25) | (v["lip"] * v["river"] > .35) | (v["slope"] > .95) | ((v["hag"] > .4) & (r[0] < .25)) | (v["stony"] * .85 > r[1])
            for i in range(m):
                if no[i]:
                    continue
                if v["bog"][i] > p2[i]:
                    out[k0 + i] = ("sedge_wet" if r[2, i] < .35 else "bog"), "abc"
                elif v["heath"][i] > p2[i]:
                    out[k0 + i] = ("heather_flower" if v["flower"][i] > .25 + .5 * r[2, i] else "heather_green" if big or r[2, i] < .8 else "crowberry"), "ab"
                elif (v["home"][i] > .5 or v["graze"][i] > p2[i]) and long <= f[i]:
                    out[k0 + i] = "turf_short", "ab"
                else:
                    out[k0 + i] = ("fescue_long" if v["dry"][i] > .5 + .3 * r[3, i] or (big and v["home"][i] < .5) else "fescue_mid"), "ab"
        return out
    mem("ground tint"); nr = min(reach, math.sqrt(max(near ** 2 - up * up, 0))); nc = min(nr, math.sqrt(max(cut ** 2 - up * up, 0)))
    for w, k, r0, r1, thin in ((.25, 4, 0., nc, False), (.5, 2, nc, nr, True), (1., 4, nr, reach, True)):
        if r1 <= r0:
            continue
        m = int(r1 / w) + 2; g = (np.arange(-m, m + 1) + .5) * w; X, Z = (q.ravel() for q in np.meshgrid(x0 + g, z0 + g)); X = X + rng.uniform(-.3, .3, len(X)) * w; Z = Z + rng.uniform(-.3, .3, len(Z)) * w; r = np.hypot(X - x0, Z - z0) + rng.uniform(-.5, .5, len(X)) * w
        o = (r > r0) & (r < (r1 if r1 < reach else reach * rng.uniform(.8, 1., len(r)))) & inn(X, Z, 1.2); X, Z = X[o], Z[o]; b = bare(X, Z)
        if w > .6:
            b = np.maximum.reduce([b] + [bare(X + a, Z + d) * .8 for a, d in ((-.4, -.4), (.4, -.4), (.4, .4), (-.4, .4))])
        o = b < rng.uniform(.12, .75, len(b)); X, Z, b = X[o], Z[o], b[o]
        if keep:
            o = np.array([bool(keep(a, d)) for a, d in zip(X, Z)], bool); X, Z, b = X[o], Z[o], b[o]
        if not len(X):
            continue
        K_ = kinds(X, Z, w > .6); soft = field(L.calm, X, Z) if L.wear is not None else 0 * X; wl = walls(X, Z); rows = []; far1 = {}
        for i, q in enumerate(K_):
            if not q or (not old and q[0].startswith(("turf", "fescue"))):                         # the grass is sown by grass/cover.py, below
                continue
            if old and wl[i] > .4 and rng.random() < .75 * rank:
                q = ("fescue_mid" if rng.random() < .5 else "fescue_long"), "ab"
            if not q[0].startswith(COMBED):                                                    # moss and heather come in cushions: whole tiles, one to a metre; patches further off
                far1.setdefault((math.floor(X[i] / (1. if w < .6 else 2.7)), math.floor(Z[i] / (1. if w < .6 else 2.7))), q); continue
            low4 = 1.
            if w > .6:
                k4 = {"fescue_mid": "fescue_long"}.get(q[0], q[0]); ab = [a for a in "abc" if os.path.exists(os.path.join(PR, "Plants", f"PL_{k4}_4m_{a}.glb"))]; nm = f"{k4}_4m_{ab[rng.integers(len(ab))]}"; low4 = .62 if k4 != q[0] else 1.
            else:
                nm = "turf_flower_1m_a" if q[0] == "turf_short" and noise(X[i], Z[i], 4., 21) > .62 and rng.random() < .55 else f"{q[0]}_1m_{q[1][rng.integers(len(q[1]))]}"
            T_ = tufts(nm, k, thin); rows.append((i, nm, T_[rng.integers(len(T_))], low4))
        if rows:
            j = np.array([q[0] for q in rows]); cb = np.array([q[1].startswith(COMBED) for q in rows]); m = len(j); yaw = np.where(cb, rng.normal(0, .25, m), rng.uniform(0, 6.28, m)); s = rng.uniform(1.12, 1.4, m); hi = np.where(wl[j] > .4, rng.uniform(.8, 1.25, m), (1 - .38 * soft[j]) * (.72 + .6 * noise(X[j], Z[j], 1.9, 31))) * np.array([q[3] for q in rows])
            sown(X[j], Z[j], w, [q[1:3] for q in rows], yaw, s, s * hi, 4 if w > .6 else 1, -.012 if w < .6 else -.03); got["tuft"] += m
        if far1 and PATHS.ready(L):                                                            # a whole tile would hide the way, or the ruts of a cart
            e = 1. if w < .6 else 2.7; P = (np.array(list(far1)) + .5) * e; q = np.max([bare(P[:, 0] + a * e, P[:, 1] + d * e) for a, d in ((0, 0), (.38, 0), (-.38, 0), (0, .38), (0, -.38), (.28, .28), (-.28, .28), (.28, -.28), (-.28, -.28))], 0); lost += [(*p_, 1 if w < .6 else 4) for p_, b_ in zip(P, q) if b_ >= .5]; far1 = {k: v for k, v, b_ in zip(far1, far1.values(), q) if b_ < .5}
        if far1 and w < .6:
            laid(far1, 1)
        elif far1:
            laid(far1, 4)
    mem("tufts"); N = int(reach ** 2 * .5); X, Z = x0 + rng.uniform(-reach, reach, N), z0 + rng.uniform(-reach, reach, N); r = np.hypot(X - x0, Z - z0); o = (r < reach) & (r > 1.6) & inn(X, Z, 0); X, Z, r = X[o], Z[o], r[o]; G = ask(X, Z); B = bare(X, Z); W = np.maximum(field(L.calm, X, Z), eaten(X, Z)); rows = []
    for i in range(len(X)):
        v = lambda k: float(G[k].v[i])  # noqa: E731
        if v("beach") > .3 or v("cover") > .25 or v("lip") * v("river") > .5 or v("home") > .4 or v("slope") > .9 or B[i] > .1 or W[i] > .5 or (keep and not keep(X[i], Z[i])):
            continue
        if v("fringe") > .35 and rng.random() < .5 + .4 * v("lip"):
            rows.append((i, "rush_clump_" + "abc"[rng.integers(3)], rng.uniform(.5, .95)))
        elif rng.random() < tall * (1 - v("graze")):
            rows.append((i, ("tussock_dry_" if v("dry") > .5 else "fescue_clump_") + "abc"[rng.integers(3)], rng.uniform(.6, 1.05)))
    if L.wear is not None and rank:                                                            # the nettle strip: coarse grass, dock and angelica where nobody's foot or sheep's mouth comes, close along the walls
        N = int((2 * min(reach, 60)) ** 2 * 3.); e = min(reach, 60); xx, zz = x0 + rng.uniform(-e, e, N), z0 + rng.uniform(-e, e, N); o = (walls(xx, zz) > .4) & inn(xx, zz, 0) & (bare(xx, zz) < .2); xx, zz = xx[o], zz[o]; m0 = len(X); X, Z = np.concatenate([X, xx]), np.concatenate([Z, zz]); f = noise(xx, zz, 2.6, 41)
        for i in range(len(xx)):
            if rng.random() < .9 * rank:
                rows.append((m0 + i, "angelica_leaves_a" if f[i] > .72 and rng.random() < .22 else ("tussock_dry_" if rng.random() < .22 else "fescue_clump_") + "abc"[rng.integers(3)], rng.uniform(.35, .85)))
        got["rank"] = len(xx)
    if rows:
        j = np.array([q[0] for q in rows]); s = np.array([q[2] for q in rows]); sown(X[j], Z[j], .4, [(q[1], SC.lib("PL_" + q[1])) for q in rows], rng.uniform(0, 6.28, len(j)), s, s, 1); got["clump"] = len(rows)
    def gone(x, z):
        """where a tile of heather or moss found no hold on the ground"""
        o = np.zeros(len(x), bool)
        for e, w in ((1, 1.), (4, 2.7)):
            q = {(math.floor(a / w), math.floor(b_ / w)) for a, b_, s in lost if s == e}
            if q:
                o |= np.array([(math.floor(a / w), math.floor(b_ / w)) in q for a, b_ in zip(x, z)], bool)
        return o
    L.sown = max(reach, 260.) if reach > 60 else reach                                         # STEEP.dress() takes the slopes beyond it, and those too steep for it
    if not old:
        SW.lay(TV.NT, L, SW.eye(cam), head, ask, (im, x0 - span / 2, -z0 - span / 2, span), reach=max(reach, 260.) if reach > 60 else reach, wide=min(wide, 180.), bare=bare, walls=walls, soft=lambda x, z: np.maximum(eaten(x, z), np.maximum(field(L.calm, x, z), PATHS.soft(L, x, z)) if PATHS.ready(L) else field(L.calm, x, z)), keep=keep, long=long, rank=rank, other=SC.lib, lost=gone if lost else None)
        if PATHS.ready(L) and up < 30:                                                         # small tufts hang over the turf's edge where the clumps end
            PATHS.edge(L, sys.modules[__name__], SW, SW.eye(cam), head, (im, x0 - span / 2, -z0 - span / 2, span))
    L.tint = (im, x0 - span / 2, -z0 - span / 2, span); TV.tinted(*L.tint); bpy.data.orphans_purge(do_recursive=True); print("plants:", got, flush=True)


# --------------------------------------------------------------------------------------------------------------------------------- people
CLIPS = None
FACES = {}


def clips():
    global CLIPS
    if CLIPS is None:
        import body
        CLIPS = body.clips(); z = np.load(os.path.join(CACHE, "clips.npz")); assert [str(q) for q in z["bones"]] == [str(q) for q in CLIPS["bones"]]
        CLIPS.update({k: z[k] for k in z.files if k not in ("bones", "ref_pelvis")})
        arm = [i for i, b in enumerate(CLIPS["bones"]) if str(b).startswith(("clavicle", "upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky"))]          # a man warming his hands: the legs and back of idle_b, the arms of eat. Only for these pictures
        w = np.array(CLIPS["idle_b"]).copy(); e = np.asarray(CLIPS["eat"]); w[:, arm] = e[np.minimum(np.arange(len(w)), len(e) - 1)][:, arm]; CLIPS["warm"] = w
    return CLIPS


def rotx(v, a):
    """rotation about axis v by a"""
    return np.array(Matrix.Rotation(a, 3, Vector(v)))


class Figure:
    """one person at one moment: a clip frame, the feet brought onto the ground as DragonPersonAnimInstance.cpp's leg solve does, head and chest turned to what he looks at (the game's HeadYaw)"""
    def __init__(s, B, clip, f, ground, gaze, seat=False):
        s.B, s.bones, s.bi = B, B.bones, B.bi; clips(); M = B.world(B.clip_loc(clip, f)); bi = B.bi; s.kids = {}
        for i in range(len(B.bones)):
            p = i
            while p >= 0:
                s.kids.setdefault(p, []).append(i); p = B.parent[p]
        P = lambda b: M[bi[b]][:3, 3].copy()  # noqa: E731

        def turn(b, R, at=None):
            c = P(b) if at is None else at; k = s.kids[bi[b]]; A = np.eye(4); A[:3, :3] = R; A[:3, 3] = c - R @ c; M[k] = A @ M[k]
        if ground:
            g = {q: ground(*P("ball_" + q)[:2]) for q in "lr"}; low = min(g.values()) if not seat else ground(*P("pelvis")[:2]) - float(seat); goal = {q: P("foot_" + q) + [0, 0, g[q]] for q in "lr"}; foot = {q: M[bi["foot_" + q]][:3, :3].copy() for q in "lr"}
            M[:, 2, 3] += low
            for q in "lr":
                a, k, e = P("thigh_" + q), P("calf_" + q), P("foot_" + q); l1, l2 = np.linalg.norm(k - a), np.linalg.norm(e - k); t = goal[q]; d = t - a; D = min(np.linalg.norm(d), (l1 + l2) * .999)
                if np.linalg.norm(t - e) < .002:
                    continue
                u = d / np.linalg.norm(d); x = (l1 ** 2 - l2 ** 2 + D * D) / (2 * D); h = math.sqrt(max(l1 ** 2 - x * x, 0)); w = (k - a) - u * ((k - a) @ u)
                if np.linalg.norm(w) < 1e-4:
                    w = np.array([0, -1., 0])
                w = w / np.linalg.norm(w); k2 = a + u * x + w * h
                for b, frm, to in (("thigh_" + q, k - a, k2 - a), ("calf_" + q, None, None)):
                    if frm is None:
                        k = P("calf_" + q); frm, to = P("foot_" + q) - k, a + u * D - k
                    turn(b, np.array(Vector(frm).rotation_difference(Vector(to)).to_matrix()))
                R = foot[q] @ np.linalg.inv(M[bi["foot_" + q]][:3, :3]); turn("foot_" + q, R)
        s.M = M
        if gaze is not None:
            fwd = M[bi["head"]][:3, :3] @ np.linalg.inv(B.rest[bi["head"]][:3, :3]) @ np.array([0, -1., 0]); to = np.array(gaze, float) - (P("head") + [0, 0, .08]); yaw = math.atan2(to[1], to[0]) - math.atan2(fwd[1], fwd[0]); yaw = (yaw + math.pi) % (2 * math.pi) - math.pi
            pit = math.atan2(to[2], np.hypot(*to[:2])) - math.atan2(fwd[2], np.hypot(*fwd[:2])); yaw, pit = np.clip(yaw, -1.15, 1.15), np.clip(pit, -.6, .6)
            for b, k in (("spine_03", .18), ("neck_01", .32), ("head", .5)):
                side = np.cross([0, 0, 1.], fwd); side /= np.linalg.norm(side); turn(b, rotx((0, 0, 1), yaw * k) @ rotx(side, -pit * k * 1.1))
                fwd = rotx((0, 0, 1), yaw * k) @ fwd

    def clip_loc(s, *a, **k):
        return None

    def skinmats(s, *a):
        return s.M @ s.B.restinv


def prop_matrix(B, clip, f, pid):
    """where the clip carries a thing (anims.json prop tracks, in the figure's root space) and the way people_runtime.json says the mesh lies in the hand"""
    A = json.load(open(os.path.join(ROOT, "Data", "People", "anims.json")))["clips"][clip]; p = next(q for q in A["props"] if q["id"] == pid); tr = p["track"]; i = min(int(f), len(tr["pos"]) - 1)
    k = np.linalg.norm(B.loc[B.bi["pelvis"]][:3, 3]) / np.linalg.norm(clips()["ref_pelvis"]); return Matrix.LocRotScale(Vector(tr["pos"][i]) * float(k), Quaternion(tr["quat_wxyz"][i]), None)


def mesh_in_hand(pid):
    q = json.load(open(os.path.join(ROOT, "Data", "People", "people_runtime.json")))["prop_meshes"][pid]; ax = {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0), "+Z": (0, 0, 1), "-Z": (0, 0, -1)}
    lo, si = Vector(ax[q["kit_long"]]), Vector(ax[q["kit_side"]]); K = Matrix((lo, si, lo.cross(si))).to_4x4()                      # kit axes -> x along the thing, y its side
    return q["mesh"], Matrix.Translation(q["mesh_offset_m"]) @ K @ Matrix.Scale(q["scale"], 4)


FOLK = os.path.join(CACHE, "folk"); PREP = False


def keyed(*a):
    import hashlib
    return hashlib.md5(json.dumps(a, sort_keys=True, default=lambda q: round(float(q), 3)).encode()).hexdigest()[:12]


def fkey(L, lod, r):
    x, z = r["at"]; return keyed("p", lod, r, [L.z(x + a, z + b) for a, b in ((0, 0), (.4, 0), (0, .4), (-.4, 0), (0, -.4))])          # posed anew when the ground under it changes


def files_of(who):
    """a figure posed from an older export of the person is posed anew"""
    d = os.path.join(PR, "People"); return [os.path.join(d, f) for f in (f"{who}_LOD0.fbx", f"islander_{who}_LOD0.fbx", f"tiund_{who}_LOD0.fbx") if os.path.exists(os.path.join(d, f))]


def keep(key, objs):
    """figures are posed in a run of their own (scenes.py --prep) and stored: the importers leave gigabytes behind"""
    os.makedirs(FOLK, exist_ok=True); bpy.data.libraries.write(os.path.join(FOLK, key + ".blend"), set(objs), path_remap="ABSOLUTE", compress=True)


def kept(key, src=()):
    f = os.path.join(FOLK, key + ".blend")
    if not os.path.exists(f) or any(os.path.getmtime(q) > os.path.getmtime(f) for q in src):
        return None
    with bpy.data.libraries.load(f) as (a, b):
        b.objects = a.objects
    for o in b.objects:
        bpy.context.scene.collection.objects.link(o)
        for sl in o.material_slots:                                                  # one material for all who share it
            m = sl.material
            if m:
                k = m.name.split(".")[0]; one = MATS.setdefault("folk_" + k, m); sl.material = one
    return list(b.objects)


def people(L, rows, lod=0):
    """rows of dict(who, clip, f, at=(x, z), to=(x, z) or turn, gaze=(x, z, h above ground) , prop, s, lod, seat). The figure faces `to`."""
    if not PREP:
        out = []; seen = set()
        for r in rows:
            q = kept(fkey(L, lod, r), files_of(r["who"])); assert q, "run --prep first"; out += q; k = (r["who"], r["clip"], r["f"]); assert k not in seen, "the same figure in the same pose twice"; seen.add(k)
        return out
    from body import Body
    rows = [dict(r, key=fkey(L, lod, r)) for r in rows]
    if all(kept(r["key"], files_of(r["who"])) for r in rows) and not os.environ.get("FRESH"):
        print("people: made before", flush=True); return []
    rows = [dict(r, who=(r["who"] if "_" in r["who"] else ("islander_" if r["who"] in ("woman", "oldman", "gaelwoman") else "tiund_") + r["who"])) for r in rows]; seen = set(); out = []
    for key in sorted({(r["who"], r.get("lod", lod), r.get("tone", "")) for r in rows}):                # tone "_b": the second man of his kind, in another coat
        cid, ld, tone = key; B = Body(cid); PV.KEEP.clear(); rig, ob = PV.put(cid, ld, tone)
        for r in [q for q in rows if (q["who"], q.get("lod", lod), q.get("tone", "")) == key]:
            assert (cid, r["clip"], r["f"]) not in seen, "the same figure in the same pose twice"; seen.add((cid, r["clip"], r["f"]))
            x, z = r["at"]; h0 = r["h"] if "h" in r else L.z(x, z); a = rad(r["turn"] if "turn" in r else facing(x, z, *r["to"])) + math.pi / 2; sc = r.get("s", 1.); ca, sa = math.cos(a), math.sin(a)
            gr = None if "h" in r else (lambda u, v: (L.z(x + sc * (ca * u - sa * v), z - sc * (sa * u + ca * v)) - h0) / sc)
            gz = None
            if r.get("gaze"):
                q = r["gaze"]; gx, gy = q[0] - x, -(q[1] - z); hh = (L.z(q[0], q[1]) if len(q) < 4 else 0) + q[2] - h0; gz = np.array([(ca * gx + sa * gy), (-sa * gx + ca * gy), hh]) / sc
            mine = []; drop = 1e-6 if r.get("seat") else False
            for _ in range(4 if drop else 1):                                                     # who sits, sits ON the ground: lowered until the seat of the clothes touches it
                F = Figure(B, r["clip"], r["f"], gr, gz, drop); PV.pose(rig, F, "x", 0); bpy.context.view_layer.update(); PV.bake(rig, ob, F, "x", 0); o = bpy.data.objects["still"]
                if drop:
                    q = np.empty(len(o.data.vertices) * 3, "f4"); o.data.vertices.foreach_get("co", q); q = q.reshape(-1, 3); c = F.M[B.bi["pelvis"]][:3, 3]; k = np.hypot(q[:, 0] - c[0], q[:, 1] - c[1]) < .16; gap = float(np.percentile(q[k, 2], 1)) - gr(c[0], c[1]); print("seat above the ground", r["who"], round(gap, 3), flush=True)
                    if gap < .015 or _ == 3:
                        break
                    drop += gap - .005; me_ = o.data; bpy.data.objects.remove(o); bpy.data.meshes.remove(me_)
            o.name = "person_" + cid; o.data.name = o.name
            W = Matrix.Translation((x, -z, h0)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Scale(sc, 4); o.matrix_world = W; out.append(o); mine.append(o)
            feet = [(F.M[B.bi["ball_" + q]][:3, 3], q) for q in "lr"]
            r["test"] = [round(float((W @ Vector(p)).z) - L.z((W @ Vector(p)).x, -(W @ Vector(p)).y), 3) for p, _ in feet] if gr else "on a deck"
            print("person", cid, r["clip"], r["f"], "ball of the foot above the ground (m):", r["test"], flush=True)
            for pid in ([r["prop"]] if isinstance(r.get("prop"), str) else r.get("prop", [])):
                nm, K = mesh_in_hand(pid); mine += put(nm, W @ prop_matrix(B, r["clip"], r["f"], pid) @ K, "prop")
            keep(r["key"], mine)
        for q in (ob, rig):
            q.hide_render = True
        me = ob.data; bpy.data.objects.remove(ob); bpy.data.objects.remove(rig); bpy.data.meshes.remove(me)
    gc.collect(); return out


# --------------------------------------------------------------------------------------------------------------------------------- animals
def quietly(f):
    """mammals/shots.py's unflip() looks at every material by name: only the new ones"""
    old = [(m, m.name) for m in bpy.data.materials if m.get("done")]
    for i, (m, _) in enumerate(old):
        m.name = f"zz{i}"
    f()
    for m, n in old:
        m.name = n


def tag_all():
    for m in bpy.data.materials:
        m["done"] = 1


def skinned(f, pose, W, wire=True, key=None):
    if not PREP:
        q = kept(key); assert q, "run --prep first"; return q
    if kept(key) and not os.environ.get("FRESH"):
        return []
    tag_all(); objs = S.load(f); arm = next(o for o in objs if o.type == "ARMATURE")
    if wire:
        HS.wire(objs, os.path.dirname(f)); quietly(HS.unflip)
    pose(arm); bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); out = []
    for o in [q for q in objs if q.type == "MESH"]:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg); me.transform(o.matrix_world); n = bpy.data.objects.new("animal", me); bpy.context.scene.collection.objects.link(n); n.matrix_world = W; out.append(n)
    for o in objs:
        bpy.data.objects.remove(o)
    keep(key, out); return out


def hound(L, at, to, pose="rest", lod=0, extra=None):
    """the elkhound in a pose of mammals/shots.py (the game's own gait and poses), each paw on its own ground"""
    x, z = at; a = rad(facing(x, z, *to)); h0 = L.z(x, z); ca, sa = math.cos(a), math.sin(a); g = lambda p: L.z(x + ca * p.x - sa * p.y, z - (sa * p.x + ca * p.y)) - h0  # noqa: E731

    def f(arm):
        HS.pose(arm, pose); r = HS.Rig(arm)
        if pose not in ("lie",):
            d = {q: g(r.R[q]) for q in ("toe_f_l", "toe_f_r", "toe_h_l", "toe_h_r")}; mid = sum(d.values()) / 4; pit = math.atan2((d["toe_f_l"] + d["toe_f_r"] - d["toe_h_l"] - d["toe_h_r"]) / 2, r.R["toe_f_l"].x - r.R["toe_h_l"].x)
            if pose == "rest":
                r.move("pelvis", (0, 0, mid - .012)); r.pitch("pelvis", -math.degrees(pit) * .8)
                for hind, sd, k in ((0, "l", "toe_f_l"), (0, "r", "toe_f_r"), (1, "l", "toe_h_l"), (1, "r", "toe_h_r")):
                    r.leg(hind, sd, .02 if sd == "l" else -.03, d[k])
        if extra:
            extra(r)
    tilt = None
    if pose != "rest":
        e = .3; tilt = Vector((-(L.z(x + e, z) - L.z(x - e, z)) / (2 * e), (L.z(x, z + e) - L.z(x, z - e)) / (2 * e), 1)).normalized()
    return skinned(os.path.join(PR, "Animals", f"SK_Elkhound_LOD{lod}.fbx"), f, T(x, z, h0, math.degrees(a), 1, tilt), key=keyed("hound", at, to, pose, lod, bool(extra), h0))


def stand(L, name, x, z, turn, s=1., sink=.01, tilt=1.):
    """a static animal or thing on the ground, leaning with it"""
    e = .4; n = Vector((-tilt * (L.z(x + e, z) - L.z(x - e, z)) / (2 * e), tilt * (L.z(x, z + e) - L.z(x, z - e)) / (2 * e), 1)).normalized(); return put(name, T(x, z, L.z(x, z) - sink, turn, s, n))


def strand(L, cam, head, reach=140., half=50., n=60000, seed=2, big=1.):
    """loose stones, weed and the wrack line on a shore: the exported sea boulders from a fist to a table, thick at the water's edge, dark where the tide has been (the game: a foliage type on the beach layer)"""
    rng = np.random.default_rng(seed); r = np.sqrt(rng.random(n)) * reach; a = rad(head) + rng.uniform(-1, 1, n) * rad(half); x, z = cam[0] + r * np.sin(a), cam[1] - r * np.cos(a); h = L.height(x, z); sl = np.hypot(L.at(L.gx, x, z), L.at(L.gz, x, z)); got = dict(stone=0, weed=0, wrack=0)
    if L.floor is not None:
        o = L.floor.at(x, z) < .1; x, z, h, sl, r = x[o], z[o], h[o], sl[o], r[o]
    names = ["boulder_sea_a", "boulder_sea_b", "boulder_sea_c"]; dim = [float(np.max(box(q)[1] - box(q)[0])) if not PREP else 1. for q in names]; wetm = {}

    def damp(me):
        """the same stone wet"""
        if me not in wetm:
            m2 = me.copy()
            for i, m in enumerate(me.materials):
                k = MATS.get("wet_" + m.name)
                if not k:
                    k = m.copy(); MATS["wet_" + m.name] = k; t = TV.NT(k); b = next(q for q in k.node_tree.nodes if q.type == "BSDF_PRINCIPLED"); c = b.inputs["Base Color"]
                    if c.links:
                        t.link(t.vec("MULTIPLY", c.links[0].from_socket, (.40, .40, .36)), c)
                    for l_ in list(b.inputs["Roughness"].links):
                        k.node_tree.links.remove(l_)
                    b.inputs["Roughness"].default_value = .30
                m2.materials[i] = k
            wetm[me] = m2
        return wetm[me]
    den = np.interp(h, [-1.3, -.5, .1, .9, 2.0, 3.2], [.25, .7, 1., .75, .35, 0.]) * (sl < .9) * (noise(x, z, 4.5, 3) * .8 + .35); px = r / 900.; k = rng.random(len(x))
    for i in np.nonzero(k < den)[0]:
        d = float(np.clip(rng.lognormal(-1.55, .62), .07, 1.7)) * big * (1.25 if h[i] < .6 else 1.)
        if d < px[i] * 2.2 or (r[i] > 60 and d < .22):
            continue
        j = rng.integers(3); s = d / dim[j]; M = Matrix.Translation((x[i], -z[i], float(h[i]) - .16 * d)) @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Rotation(rng.normal(0, .25), 4, "X") @ Matrix.Diagonal((s, s, s * rng.uniform(.6, .95), 1)); new = put(names[j], M, "strand"); got["stone"] += 1
        if h[i] < .95 + .5 * (noise(x[i], z[i], 3., 6) - .5):
            for o in new:
                o.data = damp(o.data)
            if h[i] > -.6 and d > .3 and rng.random() < .5 and r[i] < 70:
                SC.put("PL_bladderwrack_" + "abc"[rng.integers(3)], x[i], -z[i], float(h[i]) + .28 * d, rng.uniform(0, 6.28), rng.uniform(.6, 1.1)).color = (0, 0, 0, 1); got["weed"] += 1
    for i in np.nonzero((np.abs(h - 1.35 - .35 * (noise(x, z, 14., 7) - .5)) < .07) & (r < 90))[0]:
        if rng.random() < .55:
            t_ = math.atan2(-float(L.at(L.gz, x[i], z[i])), float(L.at(L.gx, x[i], z[i]))) + math.pi / 2; e = .3; nrm = Vector((-float(L.at(L.gx, x[i], z[i])), float(L.at(L.gz, x[i], z[i])), 1)).normalized()
            o = SC.put("PL_wrack_line_1m_" + "ab"[rng.integers(2)], x[i], -z[i], float(h[i]) - .015, t_ + rng.normal(0, .2), rng.uniform(.5, 1.), nrm); o.color = (0, 0, 0, 1); got["wrack"] += 1
    print("strand:", got, flush=True)


def stream_material():
    """running water a hand deep. Along the stream (UV: metres across and along) it changes every few strides: pools, dark and smooth, where the sky lies in it; runs with long ripples; riffles that stand up rough and break white.
    White where the mesh says it is steep (COLOR_0.R), but only where a step or a stone breaks it (drop, wakes()): a third of a rapid at most, dark water between. In the shallows by the bank the brown bed shows. In the game: the same, with the distance field for the stones"""
    m = bpy.data.materials.new("stream"); m.use_nodes = True; t = TV.NT(m); b = m.node_tree.nodes["Principled BSDF"]; b.inputs["IOR"].default_value = 1.33; pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; a = t.new("ShaderNodeVertexColor"); s = t.new("ShaderNodeSeparateColor"); t.link(a.outputs[0], s.inputs[0]); steep = s.outputs[0]; dist = t.new("ShaderNodeCameraData").outputs["View Distance"]; uv = t.new("ShaderNodeUVMap").outputs[0]; M_ = lambda a_, b_: t.math("MULTIPLY", a_, b_); A_ = lambda a_, b_: t.math("ADD", a_, b_); inv = lambda a_: t.math("SUBTRACT", 1., a_)  # noqa: E731

    def flow(across, along, det=4, at=0., rough=.6):
        """noise drawn out along the water"""
        q = t.new("ShaderNodeMapping"); q.inputs["Scale"].default_value = (1 / across, 1 / along, 1); q.inputs["Location"].default_value = (at, at * .7, 0); t.link(uv, q.inputs[0]); n = t.new("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = det; n.inputs["Roughness"].default_value = rough; n.inputs["Scale"].default_value = 1.; t.link(q.outputs[0], n.inputs["Vector"]); return n.outputs[0]
    reach = A_(M_(flow(60., 15., 2, 3.), .7), M_(flow(9., 5., 3, 8.), .3)); rif = t.ramp(A_(reach, M_(steep, .5)), .49, .60); pool = inv(t.ramp(reach, .38, .48))                       # 1 in a riffle, 1 in a pool, neither in a run
    line = flow(.16, 1.5, 5, 5.); drop = flow(1.1, .42, 4, 12.)                                                                                # threads along the water, and little steps across it
    vo = t.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"; vo.inputs["Scale"].default_value = 7.; t.link(t.vec("ADD", pos, t.vec("SCALE", t.vec("SUBTRACT", _col(t, pos, .5), (.5, .5, .5)), scale=.3)), vo.inputs["Vector"]); lace = inv(t.ramp(vo.outputs[0], .02, .24))
    f = t.ramp(A_(A_(M_(steep, .45), M_(rif, .07)), A_(M_(line, .36), M_(drop, .68))), .73, .89); f = M_(f, A_(.12, M_(t.ramp(A_(flow(1.5, .8, 3, 41.), M_(steep, .22)), .44, .60), .88))); wake = t.new("ShaderNodeValue"); wake.name = "wake"; wake.outputs[0].default_value = 0.; f = t.math("MAXIMUM", f, M_(t.ramp(A_(wake.outputs[0], M_(A_(line, drop), .90)), 1.20, 1.72), A_(.60, M_(rif, .40)))); near = t.ramp(dist, 25., 200.); f = M_(M_(f, A_(.45, M_(lace, .55))), A_(1., M_(near, -.38)))                       # far off the holes in the foam are smaller than a pixel: it is paler grey, not a white sheet
    bed = t.mix(t.ramp(noise_node(t, pos, .35), .42, .62), (.010, .009, .006, 1.), (.052, .041, .024, 1.)); bed = t.mix(pool, bed, (.0045, .0055, .0045, 1.)); bed = t.mix(M_(rif, .22), bed, (.060, .058, .046, 1.)); t.link(t.mix(M_(f, .92), bed, (.66, .70, .70, 1.)), b.inputs["Base Color"])
    t.link(A_(A_(A_(.03, M_(near, .07)), M_(rif, A_(.05, M_(near, .28)))), M_(f, .5)), b.inputs["Roughness"])                     # far off a pixel holds many ripples: a riffle is dull, a pool still a mirror
    wave = A_(A_(M_(flow(.9, .55, 3, 21.), .060), M_(flow(.26, .17, 3, 31.), .026)), M_(noise_node(t, pos, .07, 2), .004)); t.link(A_(.5, A_(M_(pool, -.34), M_(rif, -.20))), b.inputs["Specular IOR Level"]); h = A_(M_(wave, A_(A_(.10, M_(rif, 1.9)), M_(inv(pool), .42))), M_(f, .035))
    bp = t.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 1.; bp.inputs["Distance"].default_value = 1.; t.link(h, bp.inputs["Height"]); t.link(bp.outputs[0], b.inputs["Normal"]); hazed(t, m, b); return m


def wakes(L, cam, span=110., n=2200):
    """white water round every stone that stands in a stream near the camera: a collar on the upper side, two tails below it. Drawn into a map for stream_material()"""
    m = bpy.data.materials.get("stream"); P = []
    if m is None:
        return
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH" and any(q.material == m for q in o.material_slots)]:
        me = o.data; v = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", v); v = v.reshape(-1, 3) @ np.array(o.matrix_world.to_3x3()).T + np.array(o.matrix_world.translation); l_ = np.empty(len(me.loops), "i4"); me.loops.foreach_get("vertex_index", l_); u = np.empty(len(l_) * 2, "f4"); me.uv_layers[0].data.foreach_get("uv", u); w = np.zeros((len(v), 2)); w[l_] = u.reshape(-1, 2); k = np.hypot(v[:, 0] - cam[0], v[:, 1] + cam[1]) < span; P.append(np.concatenate([v[k], w[k]], 1))
    P = np.concatenate(P) if P else np.zeros((0, 5))
    if len(P) < 8:
        return
    from mathutils import kdtree
    T_ = kdtree.KDTree(len(P)); [T_.insert((p[0], p[1], 0), i) for i, p in enumerate(P)]; T_.balance(); hd = rad(cam[3]); R = Raster(cam[0] + .42 * span * math.sin(hd), cam[1] - .42 * span * math.cos(hd), span, n); c = span / n; got = 0; rng = np.random.default_rng(3)
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or not (o.name.startswith("bank") or o.name.split(".")[0] == "b") or len(o.data.polygons) < 20:
            continue
        p = o.matrix_world.translation
        if math.hypot(p.x - cam[0], p.y + cam[1]) > span:
            continue
        r = max(o.dimensions.x, o.dimensions.y) / 2; much = rng.uniform(.35, 1.) * (rng.random() < .7); q = T_.find_n((p.x, p.y, 0), 10)
        if not much or r > 2.5 or r < .05 or q[0][2] > 1.3:
            continue
        Q = P[[i for _, i, _ in q]]; w = float(Q[0, 2]); top_ = max((o.matrix_world @ Vector(b_)).z for b_ in o.bound_box)
        if top_ < w - .03 or p.z > w + .35 * r + .05:
            continue
        dv = Q[:, 4] - Q[:, 4].mean(); d_ = np.array([(Q[:, 0] * dv).sum(), -(Q[:, 1] * dv).sum()]); d_ = d_ - 0; d_ = np.array([((Q[:, 0] - Q[:, 0].mean()) * dv).sum(), -((Q[:, 1] - Q[:, 1].mean()) * dv).sum()]); l2 = np.hypot(*d_)
        if l2 < 1e-6:
            continue
        d_ /= l2; long_ = r * rng.uniform(1.8, 4.5) + .15; s_, X, Z = R.grid(p.x, -p.y, r + long_ + .2)
        if X.size:
            a_, e = (X - p.x) * d_[0] + (Z + p.y) * d_[1], np.abs(-(X - p.x) * d_[1] + (Z + p.y) * d_[0]); rr = np.hypot(a_, e); col = np.clip(1 - np.abs(rr - r * .95) / (.05 + .22 * r), 0, 1) * np.clip(.75 - .5 * a_ / max(r, .05), .25, 1); tail = np.clip(1 - np.abs(e - r * (.80 + .15 * a_ / long_)) / (.04 + .22 * r + .10 * a_ / long_), 0, 1) * np.clip(1 - a_ / long_, 0, 1) * (a_ > 0); R.a[s_] = np.maximum(R.a[s_], much * np.maximum(col, tail * .85)); got += 1
    t = TV.NT(m); pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; mp = t.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-R.x0 / span, 1 + R.z0 / span, 0); mp.inputs["Scale"].default_value = (1 / span,) * 3; t.link(t.vec("ADD", pos, t.vec("SCALE", t.vec("SUBTRACT", _col(t, pos, .30), (.5, .5, .5)), scale=.50)), mp.inputs[0]);          # a ragged line, not a ring drawn round the stone
    x = t.new("ShaderNodeTexImage"); x.image = R.image("wakes"); x.extension = "CLIP"; t.link(mp.outputs[0], x.inputs[0]); q = t.new("ShaderNodeSeparateColor"); t.link(x.outputs[0], q.inputs[0]); old = m.node_tree.nodes["wake"].outputs[0]
    for l_ in list(old.links):
        t.link(q.outputs[0], l_.to_socket)
    print("white water round", got, "stones", flush=True)


TV.stream_material = stream_material


def banks(L, cam, reach=90., seed=4, k=1.):
    """stones along the edges of the exported streams and in their beds: gravel to boulders, as the water leaves them"""
    rng = np.random.default_rng(seed); names = ["boulder_sea_a", "boulder_sea_b", "boulder_sea_c", "boulder_angular_a"]; dim = [float(np.max(box(q)[1] - box(q)[0])) for q in names]; E, inside = [], []
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH" and any(q.material and q.material.name.startswith("stream") for q in o.material_slots)]:
        me = o.data; v = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", v); v = v.reshape(-1, 3) @ np.array(o.matrix_world.to_3x3()).T + np.array(o.matrix_world.translation); e = np.empty(len(me.edges) * 2, "i4"); me.edges.foreach_get("vertices", e); e = e.reshape(-1, 2); l_ = np.empty(len(me.loops), "i4"); me.loops.foreach_get("edge_index", l_); n = np.bincount(l_, minlength=len(e))
        _, one = np.unique(np.round(v / .02).astype("i8"), axis=0, return_inverse=True); one = one.ravel(); key = np.sort(one[e], 1); _, inv = np.unique(key, axis=0, return_inverse=True); n = np.bincount(inv.ravel(), n)[inv.ravel()]                      # welded: a seam of the picture is not a bank
        near = np.hypot(v[e[:, 0], 0] - cam[0], v[e[:, 0], 1] + cam[1]) < reach; E.append(v[e[near & (n == 1)]]); w = v[e[near & (n == 2)]]; inside.append(w[rng.random(len(w)) < .25])
    E = np.concatenate(E) if E else np.zeros((0, 2, 3)); I = np.concatenate(inside) if inside else np.zeros((0, 2, 3)); got = 0
    for S_, per, sides in ((E, 9. * k, 1), (I, .8 * k, 0)):
        for a, b in S_:
            l_ = float(np.linalg.norm(b - a)); d0 = math.hypot((a[0] + b[0]) / 2 - cam[0], (a[1] + b[1]) / 2 + cam[1])
            for _ in range(rng.poisson(l_ * per * min(1., 22. / max(d0, 22.)))):
                p = a + (b - a) * rng.random(); d = float(np.clip(rng.lognormal(-1.9, .75), .05, 1.1)); d = max(d, d0 / 420.); off = rng.normal(0, .34, 2) if sides else rng.normal(0, .3, 2); x, y = p[0] + off[0], p[1] + off[1]; g = L.z(x, -y); j = rng.integers(4); s = d / dim[j]
                put(names[j], Matrix.Translation((x, y, max(g, float(p[2]) - .25 * d) - .18 * d)) @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Rotation(rng.normal(0, .3), 4, "X") @ Matrix.Diagonal((s, s, s * rng.uniform(.6, .95), 1)), "bank"); got += 1
    print("stones along the water:", got, "bank edges", len(E), flush=True)


def edge_heath(cx, cz, r=9.):
    """where nobody walks or grazes, round a place to stand: heather in flower, and last year's straw in the grass, in patches of a stride or two"""
    k = lambda x, z: np.clip(1.6 - np.hypot(x - cx, z - cz) / r, 0, 1)  # noqa: E731
    return dict(heath=lambda x, z: .60 * k(x, z) * (noise(x, z, 2.7, 73) > .46), flower=lambda x, z: .6 * k(x, z), dry=lambda x, z: .75 * k(x, z) * np.clip(noise(x, z, 1.9, 75) * 1.6 - .2, 0, 1))


def bedstones(L, cam, reach=75., seed=8, k=1.):
    """the dry part of a stream's bed is stones, not a picture of stones: cobbles and gravel close together, a few boulders, as thick as the eye can tell them apart (the game: bed_placements.json near by, and a tile of cobbles for the rest)"""
    c = fx.Arrays(); rng = np.random.default_rng(seed); names = ["boulder_sea_a", "boulder_sea_b", "boulder_sea_c", "boulder_angular_a", "boulder_split_b"]; dim = [float(np.max(box(q)[1] - box(q)[0])) for q in names]; hd = rad(cam[3]); got = []
    for lo, hi, per, far in ((.07, .14, 52., 34.), (.13, .28, 17., 50.), (.25, .50, 2.2, reach), (.45, .90, .13, reach)):
        N = int((2 * far) ** 2 * per * k); xs = []
        for q in range(0, N, 400000):
            m = min(400000, N - q); x, z = cam[0] + rng.uniform(-far, far, m), cam[1] + rng.uniform(-far, far, m); d = np.hypot(x - cam[0], z - cam[1]); o = (d < far) & (d > 2.) & (((x - cam[0]) * math.sin(hd) - (z - cam[1]) * math.cos(hd)) > .78 * d) & (rng.random(m) < np.clip(.7 * far / np.maximum(d, 1.), 0, 1) ** 1.3); x, z = x[o], z[o]
            if not len(x):
                continue
            b = L.base(x, z); sl = np.hypot(L.at(L.gx, x, z), L.at(L.gz, x, z)); G = lowland.low(c, fx.X(c, x), fx.X(c, -z), fx.X(c, b), fx.X(c, sl), fx.X(c, np.zeros(x.shape, "f4")), surface="tint"); w = np.asarray(G["lip"].v * G["river"].v, "f4") * np.ones(len(x), "f4")
            o = w > .35 + .45 * (.5 * noise(x, z, 1.6, 61) + .5 * rng.random(len(x))); xs.append(np.stack([x[o], z[o]], 1))
        P = np.concatenate(xs) if xs else np.zeros((0, 2))
        if not len(P):
            continue
        h = L.height(P[:, 0], P[:, 1]); n0 = len(got)
        for (x, z), g in zip(P, h):
            j = rng.integers(5); d = lo * (hi / lo) ** (rng.random() ** 1.6); s = d / dim[j]; got.append(d)
            put(names[j], Matrix.Translation((x, -z, float(g) - .22 * d)) @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Rotation(rng.normal(0, .25), 4, "X") @ Matrix.Diagonal((s, s * rng.uniform(.75, 1.), s * rng.uniform(.5, .85), 1)), "bank")
        print("bed stones", lo, hi, len(got) - n0, flush=True)


def fall_material(src):
    """a fall of a few cubic metres: white threads (the exported picture), and between them thin veils that the rock shows through, closer at the lip, torn into drifts towards the foot"""
    im = next(q.image for q in src.node_tree.nodes if q.type == "TEX_IMAGE"); m = bpy.data.materials.new("fall"); m.use_nodes = True; t = TV.NT(m); b = m.node_tree.nodes["Principled BSDF"]
    uv = t.new("ShaderNodeUVMap").outputs[0]; mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / 4., 1 / 16., 1); t.link(uv, mp.inputs[0]); x = t.new("ShaderNodeTexImage"); x.image = im; im.alpha_mode = "CHANNEL_PACKED"; t.link(mp.outputs[0], x.inputs[0]); a = t.new("ShaderNodeVertexColor"); s = t.new("ShaderNodeSeparateColor"); t.link(a.outputs[0], s.inputs[0]); thin = s.outputs[1]

    def nz(sx, sy, det, at):
        q = t.new("ShaderNodeMapping"); q.inputs["Scale"].default_value = (sx, sy, 1); q.inputs["Location"].default_value = (at, at * .7, 0); t.link(uv, q.inputs[0]); n = t.new("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = det; n.inputs["Roughness"].default_value = .6; n.inputs["Scale"].default_value = 1.; t.link(q.outputs[0], n.inputs["Vector"]); return n.outputs[0]
    th = t.math("SUBTRACT", x.outputs["Alpha"], t.math("ADD", .20, t.math("MULTIPLY", thin, .55))); line = t.math("MULTIPLY", t.ramp(th, -.03, .30), .74)
    veil = t.math("ADD", t.math("MULTIPLY", nz(1.1, .10, 5, 3.), .6), t.math("MULTIPLY", nz(3.6, .30, 4, 9.), .4)); veil = t.math("MULTIPLY", t.ramp(t.math("SUBTRACT", veil, t.math("MULTIPLY", thin, .16)), .33, .66), .40)
    far_ = t.ramp(t.new("ShaderNodeCameraData").outputs["View Distance"], 500., 1300.)                   # from far off the threads run together in one pixel: there the torn stretches and the rock between them have to carry it
    torn = t.math("ADD", t.math("MULTIPLY", nz(.55, .085, 3, 5.), .6), t.math("MULTIPLY", nz(.16, .04, 2, 2.), .4)); torn = t.math("SUBTRACT", 1., t.math("MULTIPLY", t.math("SUBTRACT", 1., t.ramp(torn, .40, .58)), t.math("ADD", .25, t.math("MULTIPLY", far_, .60)))); line, veil = t.math("MULTIPLY", line, torn), t.math("MULTIPLY", veil, t.math("SUBTRACT", torn, t.math("MULTIPLY", far_, .15)))
    b.inputs["Base Color"].default_value = (.70, .74, .76, 1); b.inputs["Roughness"].default_value = .6; t.link(t.math("SUBTRACT", 1., t.math("MULTIPLY", t.math("SUBTRACT", 1., line), t.math("SUBTRACT", 1., veil))), b.inputs["Alpha"]); hazed(t, m, b); return m


TV.fall_material = fall_material


def curtain(cam, reach=1700., step=1.2, m=18):
    """between the threads of a fall hangs fine water: one sheet for each fall near the camera, from its outermost thread on the left to the one on the right, just behind them, torn into drifts that the rock shows through. (For the game: the same as a second masked sheet, or the spray of the falls)"""
    P = []
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or not o.name.startswith("Water"):
            continue
        sl = [i for i, q in enumerate(o.material_slots) if q.material and q.material.name.split(".")[0] == "fall"]; me = o.data
        if not sl:
            continue
        mi = np.empty(len(me.polygons), "i4"); me.polygons.foreach_get("material_index", mi); c = np.empty(len(me.polygons) * 3, "f4"); me.polygons.foreach_get("center", c); c = c.reshape(-1, 3)[np.isin(mi, sl)]; W = np.array(o.matrix_world); c = c @ W[:3, :3].T + W[:3, 3]; P.append(c[np.hypot(c[:, 0] - cam[0], c[:, 1] + cam[1]) < reach])
    P = np.concatenate(P) if P else np.zeros((0, 3)); made = 0
    if not len(P):
        return
    cell = np.floor(P[:, :2] / 8.).astype(int); uq, inv = np.unique(cell, axis=0, return_inverse=True); inv = inv.reshape(-1); ix = {tuple(q): i for i, q in enumerate(uq)}; g = -np.ones(len(uq), int); k = 0
    for i in range(len(uq)):                                                                     # threads within 8 to 16 m of each other are one fall
        if g[i] < 0:
            todo = [i]; g[i] = k
            while todo:
                x, y = uq[todo.pop()]
                for n in (ix.get((x + a, y + b)) for a in (-1, 0, 1) for b in (-1, 0, 1)):
                    if n is not None and g[n] < 0:
                        g[n] = k; todo.append(n)
            k += 1
    lab = g[inv]; mat = None
    for f in range(k):
        q = P[lab == f]; z0, z1 = q[:, 2].min(), q[:, 2].max()
        if z1 - z0 < 12. or len(q) < 60:
            continue
        v = q.mean(0)[:2] - np.array((cam[0], -cam[1])); v = v / np.linalg.norm(v); t = np.array((v[1], -v[0])); u, d = q[:, :2] @ t, q[:, :2] @ v; Z = np.arange(z0, z1, step); E = []
        for z in Z:
            w = np.abs(q[:, 2] - z) < 2.2
            E.append((np.percentile(u[w], 3), np.percentile(u[w], 97)) if w.sum() > 3 else E[-1] if E else (u.min(), u.max()))
        E = np.array(E); r = np.pad(E, ((3, 3), (0, 0)), "edge"); E = np.mean([r[i:i + len(E)] for i in range(7)], 0); V = []
        for z, (a, b) in zip(Z, E):
            for uu in np.linspace(a - .3, b + .3, m):
                w = np.exp(-((u - uu) / 1.2) ** 2 - ((q[:, 2] - z) / 1.6) ** 2) + 1e-9 * np.exp(-((q[:, 2] - z) / 3.) ** 2) + 1e-30; dd = float((d * w).sum() / w.sum()) + .12; V.append((*(t * uu + v * dd), z))
        n = len(Z); F = [(i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j) for i in range(n - 1) for j in range(m - 1)]; me = bpy.data.meshes.new("water_curtain"); me.from_pydata(V, [], F); uv = me.uv_layers.new(name="UVMap"); W = np.linspace(0, 1, m); co = np.array([(W[j] * 2 - 1, (z1 - Z[i]) / (z1 - z0)) for i in range(n) for j in range(m)]); vi = np.empty(len(me.loops), "i4"); me.loops.foreach_get("vertex_index", vi); uv.data.foreach_set("uv", co[vi].ravel().astype("f4"))
        if mat is None:
            mat = bpy.data.materials.new("curtain"); mat.use_nodes = True; T_ = TV.NT(mat); b = mat.node_tree.nodes["Principled BSDF"]; ge = T_.new("ShaderNodeNewGeometry").outputs["Position"]; sp = T_.new("ShaderNodeSeparateXYZ"); T_.link(T_.new("ShaderNodeUVMap").outputs[0], sp.inputs[0])

            def nz(wl, tall, det, at):
                mp = T_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / wl, 1 / wl, 1 / (wl * tall)); mp.inputs["Location"].default_value = (at, at * .6, at * .3); T_.link(ge, mp.inputs[0]); n_ = T_.new("ShaderNodeTexNoise"); n_.inputs["Scale"].default_value = 1.; n_.inputs["Detail"].default_value = det; n_.inputs["Roughness"].default_value = .62; T_.link(mp.outputs[0], n_.inputs["Vector"]); return n_.outputs[0]
            e_ = T_.math("SUBTRACT", 1., T_.ramp(T_.math("ADD", T_.math("ABSOLUTE", sp.outputs[0]), T_.math("MULTIPLY", T_.math("SUBTRACT", nz(3., 3., 3, 5.), .5), 1.2)), .55, 1.05))
            fine = T_.math("ADD", T_.math("MULTIPLY", nz(.55, 14., 4, 1.), .55), T_.math("MULTIPLY", nz(2.2, 5., 3, 9.), .45)); al = T_.math("MULTIPLY", T_.math("MULTIPLY", T_.ramp(fine, .36, .66), e_), T_.math("SUBTRACT", CURTAIN, T_.math("MULTIPLY", T_.ramp(T_.new("ShaderNodeCameraData").outputs["View Distance"], 500., 1300.), CURTAIN * .62))); b.inputs["Base Color"].default_value = (.66, .70, .72, 1); b.inputs["Roughness"].default_value = .7; T_.link(al, b.inputs["Alpha"]); hazed(T_, mat, b)
        me.materials.append(mat); [setattr(p_, "use_smooth", True) for p_ in me.polygons]; o = bpy.data.objects.new("water_curtain", me); bpy.context.scene.collection.objects.link(o); made += 1
    print("curtains of falls:", made, flush=True)


CURTAIN = float(os.environ.get("CURTAIN", .62))


def guano(cam, r=420.):
    """the white of a sea-bird cliff on every rock piece round the camera: runs down the face below the shelves, in patches where the colony sits (decals in the game)"""
    n = 0
    for m in {q.material for o in bpy.context.scene.objects if o.type == "MESH" and o.name.startswith("b") and not o.name.startswith("bird") for q in o.material_slots if q.material and not q.material.name.startswith("sod")}:
        b = next((q for q in m.node_tree.nodes if q.type == "BSDF_PRINCIPLED"), None)
        if not b or m.get("guano") or not b.inputs["Base Color"].links:
            continue
        m["guano"] = 1; t = TV.NT(m); g = t.new("ShaderNodeNewGeometry"); pos = g.outputs["Position"]; mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1., 1., .07); t.link(pos, mp.inputs[0]); s = t.new("ShaderNodeSeparateXYZ"); t.link(pos, s.inputs[0]); up = t.new("ShaderNodeSeparateXYZ"); t.link(g.outputs["Normal"], up.inputs[0])
        # the colony sits in companies: whole stretches of cliff stay dark, others are white over; within one the runs are of every width and strength
        wide_ = t.new("ShaderNodeMapping"); wide_.inputs["Scale"].default_value = (1., 1., .16); t.link(pos, wide_.inputs[0]); fine = t.ramp(noise_node(t, mp.outputs[0], .45, 5), .49, .66); broad = t.ramp(noise_node(t, wide_.outputs[0], 2.6, 4), .50, .70)
        patch = t.math("MULTIPLY", t.ramp(noise_node(t, pos, 62., 2), .38, .54), t.ramp(noise_node(t, pos, 11., 3), .32, .56)); run = t.math("MULTIPLY", fine, t.math("ADD", .25, t.math("MULTIPLY", broad, .75))); flat = t.math("MULTIPLY", t.ramp(up.outputs[2], .45, .8), t.ramp(noise_node(t, pos, .5, 4), .40, .58)); f = t.math("MULTIPLY", t.math("MULTIPLY", t.math("MAXIMUM", run, flat), patch), t.math("MULTIPLY", t.ramp(s.outputs[2], 7., 14.), .88))
        c = b.inputs["Base Color"]; t.link(t.mix(f, c.links[0].from_socket, (.52, .50, .45, 1.)), c); n += 1
    print("white on", n, "rock materials", flush=True)


def top(x, z, r=.7, h=60.):
    """the highest thing within r of a place: where a gull would sit -> x, z, height"""
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); best = None
    for a in np.linspace(-r, r, 29):
        for b in np.linspace(-r, r, 29):
            ok, p, *_ = bpy.context.scene.ray_cast(dg, Vector((x + a, -(z + b), h)), Vector((0, 0, -1)))
            if ok and (best is None or p.z > best[2] + .02):
                best = (p.x, -p.y, p.z)
    q = [(x + a, z + b) for a in np.linspace(-r, r, 29) for b in np.linspace(-r, r, 29) for ok, p, *_ in [bpy.context.scene.ray_cast(dg, Vector((x + a, -(z + b), h)), Vector((0, 0, -1)))] if ok and p.z > best[2] - .04]
    return (*np.mean(q, 0), best[2])


def coat():
    """wool and feathers: the cards' normals point off the body (the importer's TwoSidedSign rule)"""
    quietly(HS.unflip); tag_all()


BIRDPOSE = dict(up=[(0, 38), (0, -10), (10, 9), (0, 10)], down=[(0, -34), (0, 9), (0, -9), (0, -9)], glide=[(0, 6), (0, 0), (16, 0), (0, 0)], hang=[(4, 14), (-6, -6), (14, -8), (4, -4)], bank=[(6, 16), (-10, 2), (18, 6), (4, 4)], half=[(0, 18), (0, -8), (12, -4), (0, -6)], sail=[(6, 15), (-9, -7), (15, -9), (5, -5)], sail2=[(2, 11), (-6, -3), (16, -6), (6, -7)])       # as birds/posed.py: sweep and lift of humerus, forearm, hand, primaries; sail, sail2: a gannet's long wing bent at elbow and wrist, for the ones near the camera


TUCK = dict(Puffin=(4, 10, .62), Gannet=(0, 6, .7), Kittiwake=(0, 6, .7))


def flying(kind, pose, lod=0):
    """a skinned bird with its wings as DragonFlock's cycle holds them -> name for put()"""
    key = f"{kind}~{pose}~{lod}"
    if key in BASE:
        return key

    def f(arm):
        r = HS.Rig(arm)
        for sd, g in (("l", 1), ("r", -1)):
            for nm, (sw, li) in zip(("humerus", "forearm", "hand", "primaries"), BIRDPOSE[pose]):
                if nm + "_" + sd in arm.pose.bones:
                    p = arm.pose.bones[nm + "_" + sd]; bpy.context.view_layer.update(); Q = (r.mw @ p.matrix).to_quaternion() @ (r.mw @ arm.data.bones[p.name].matrix_local).to_quaternion().inverted()
                    D = Quaternion((0, 0, 1), rad(sw) * g) @ Quaternion((1, 0, 0), rad(li) * g); r.rot(p.name, Q @ D @ Q.inverted())
        for sd, g in (("l", 1), ("r", -1)):                                                    # feet folded together under the tail, not spread as for landing
            if kind in TUCK and "thigh_" + sd in arm.pose.bones:
                pit, yaw, k = TUCK[kind]; bpy.context.view_layer.update(); r.pitch("thigh_" + sd, pit); r.yaw("thigh_" + sd, yaw * g); r.yaw("foot_" + sd, yaw * g); arm.pose.bones["foot_" + sd].scale = (k,) * 3
    o = skinned(os.path.join(PR, "Animals", f"SK_{kind}_LOD{lod}.fbx"), f, Matrix(), wire=False, key=keyed("bird", kind, pose, lod, BIRDPOSE[pose], TUCK.get(kind)))
    if PREP:
        return key
    for m in {q for k in o for q in k.data.materials if q}:
        feather(m)
    BASE[key] = [(q.data, Matrix()) for q in o]
    for q in o:
        bpy.data.objects.remove(q)
    return key


def feather(m, k=.25):
    """light through the vanes of a spread wing"""
    if m.get("fea") or "plumage" not in m.name:
        return
    m["fea"] = 1; nt = m.node_tree; b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None); o = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    if not b or not b.inputs["Base Color"].links:
        return
    tr, ms = nt.nodes.new("ShaderNodeBsdfTranslucent"), nt.nodes.new("ShaderNodeMixShader"); L = nt.links.new; L(b.inputs["Base Color"].links[0].from_socket, tr.inputs[0]); ms.inputs[0].default_value = k; al = b.inputs["Alpha"].links[0].from_socket if b.inputs["Alpha"].links else None
    L(b.outputs[0], ms.inputs[1]); L(tr.outputs[0], ms.inputs[2]); last = ms.outputs[0]
    if al:
        nt.links.remove(b.inputs["Alpha"].links[0]); b.inputs["Alpha"].default_value = 1; g = nt.nodes.new("ShaderNodeMath"); g.operation = "GREATER_THAN"; g.inputs[1].default_value = .4; L(al, g.inputs[0])
        tp, m2 = nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader"); L(g.outputs[0], m2.inputs[0]); L(tp.outputs[0], m2.inputs[1]); L(last, m2.inputs[2]); last = m2.outputs[0]
    L(last, o.inputs[0])


# --------------------------------------------------------------------------------------------------------------------------------- effects: smoke, fire, embers
def smoke(at, wind=(1, 0), h=9., run=26., r0=.25, dens=.6, col=(.62, .66, .72), seed=0, spread=.20, soft=.1):
    """peat smoke from (x, z, height): a plume that bends down the wind and thins. A volume: the game draws it with particles"""
    a = math.atan2(-wind[1], wind[0]); bpy.ops.mesh.primitive_cube_add(size=1); o = bpy.context.object; o.name = "smoke"; R = r0 + spread * run
    me = o.data
    for v in me.vertices:
        v.co = ((v.co.x + .5) * (run + 1.) - 1., v.co.y * 2 * R, (v.co.z + .5) * (h + R + .5) - .5)
    o.matrix_world = Matrix.Translation((at[0], -at[1], at[2])) @ Matrix.Rotation(a, 4, "Z"); m = bpy.data.materials.new("smoke"); m["nohaze"] = 1; m.use_nodes = True; t = TV.NT(m); nt = m.node_tree; nt.nodes.remove(nt.nodes["Principled BSDF"]); out = next(q for q in nt.nodes if q.type == "OUTPUT_MATERIAL")
    co = t.new("ShaderNodeTexCoord").outputs["Object"]; s = t.new("ShaderNodeSeparateXYZ"); t.link(co, s.inputs[0]); x, y, z = s.outputs; xx = t.math("MAXIMUM", x, 0.)
    mv = t.new("ShaderNodeMapping"); mv.inputs["Location"].default_value = (seed * 7.7, seed * 3.1, 0); mv.inputs["Scale"].default_value = (.32, .55, .55); t.link(co, mv.inputs[0]); n = t.new("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = 6; n.inputs["Roughness"].default_value = .62; n.inputs["Distortion"].default_value = .8; t.link(mv.outputs[0], n.inputs["Vector"])
    n0 = t.new("ShaderNodeTexNoise"); n0.inputs["Scale"].default_value = .17; n0.inputs["Detail"].default_value = 2; t.link(mv.outputs[0], n0.inputs["Vector"]); sw = t.new("ShaderNodeSeparateColor"); t.link(n0.outputs["Color"], sw.inputs[0])
    away = t.math("MULTIPLY", xx, .16); dy = t.math("SUBTRACT", y, t.math("MULTIPLY", t.math("SUBTRACT", sw.outputs[0], .5), t.math("MULTIPLY", away, 4.)))
    c = t.math("MULTIPLY", t.math("SUBTRACT", 1., t.math("EXPONENT", t.math("MULTIPLY", xx, -2.6 / run))), h); c = t.math("ADD", c, t.math("MULTIPLY", t.math("SUBTRACT", sw.outputs[1], .5), t.math("MULTIPLY", away, 3.)))
    dz = t.math("SUBTRACT", z, c); r = t.math("ADD", r0, t.math("MULTIPLY", xx, spread * .55)); q = t.math("DIVIDE", t.math("ADD", t.math("MULTIPLY", dy, dy), t.math("MULTIPLY", dz, dz)), t.math("MULTIPLY", r, r))
    d = t.math("EXPONENT", t.math("MULTIPLY", q, -1.)); d = t.math("MULTIPLY", d, t.math("POWER", t.math("DIVIDE", r0, r), 1.25)); d = t.math("MULTIPLY", d, t.ramp(n.outputs[0], .38, .72)); d = t.math("MULTIPLY", d, t.math("SUBTRACT", 1., t.ramp(x, run * .55, run))); d = t.math("MULTIPLY", d, t.ramp(x, -.6, soft))
    p = t.new("ShaderNodeVolumePrincipled"); p.inputs["Color"].default_value = (*col, 1); p.inputs["Anisotropy"].default_value = .35; t.link(t.math("MULTIPLY", d, dens * 6), p.inputs["Density"]); t.link(p.outputs[0], out.inputs["Volume"]); me.materials.clear(); me.materials.append(m); o.visible_shadow = False
    return o


BRIGHT = float(os.environ.get("BRIGHT", 8.))


def fire(at, r=.32, h=1.0, power=1., seed=0, lamp=260., n=18):
    """flames over the embers of an exported hearth: each tongue stands on its own foot along one of three logs, narrow and nearly clear where it leaves the wood, widest and brightest a little above, pointed at the tip; dark gaps stay open between the feet. And a warm lamp in them. A volume: the game has particles"""
    rng = np.random.default_rng(int(seed * 13) + 5); bpy.ops.mesh.primitive_cube_add(size=1); o = bpy.context.object; o.name = "fire"
    for v in o.data.vertices:
        v.co = (v.co.x * 3.2 * r, v.co.y * 3.2 * r, (v.co.z + .5) * h * 1.3)
    o.location = (at[0], -at[1], at[2]); m = bpy.data.materials.new("fire"); m["nohaze"] = 1; m.use_nodes = True; m.cycles.volume_step_rate = .2; t = TV.NT(m); nt = m.node_tree; nt.nodes.remove(nt.nodes["Principled BSDF"]); out = next(q for q in nt.nodes if q.type == "OUTPUT_MATERIAL")
    co = t.new("ShaderNodeTexCoord").outputs["Object"]; s = t.new("ShaderNodeSeparateXYZ"); t.link(co, s.inputs[0]); x, y, z = s.outputs

    def nz(wl, tall, det, off):
        mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / wl, 1 / wl, 1 / (wl * tall)); mp.inputs["Location"].default_value = (seed * 3.3 + off, seed + off, seed * 1.7); t.link(co, mp.inputs[0]); q = t.new("ShaderNodeTexNoise"); q.inputs["Scale"].default_value = 1.; q.inputs["Detail"].default_value = det; t.link(mp.outputs[0], q.inputs["Vector"]); c = t.new("ShaderNodeSeparateColor"); t.link(q.outputs["Color"], c.inputs[0]); return c.outputs
    a, b = nz(r * 1.1, 1.5, 2., 0.), nz(r * .30, 2.2, 3., 7.); up = t.math("DIVIDE", z, h); k1 = t.math("MULTIPLY", t.math("ADD", .10, up), r * 1.25); k2 = t.math("MULTIPLY", t.math("ADD", .30, up), r * .55)
    X, Y = (t.math("ADD", q, t.math("ADD", t.math("MULTIPLY", t.math("SUBTRACT", a[i], .5), k1), t.math("MULTIPLY", t.math("SUBTRACT", b[i], .5), k2))) for i, q in enumerate((x, y))); glow = hot = None
    logs = rng.uniform(0, 1.0) + np.arange(3) * 2.094 + rng.normal(0, .25, 3)
    for i in range(n):
        d = (0. if i == 0 else r * rng.uniform(.30, 1.0)); g = logs[i % 3] + rng.normal(0, .22); far = d / r
        hi = h * (1. if i == 0 else max(.13, rng.uniform(.34, 1.) * (1.0 - .50 * far))); ri = r * (rng.uniform(.20, .26) if i == 0 else rng.uniform(.10, .20)); bx, by = d * math.cos(g), d * math.sin(g); z0 = h * rng.uniform(-.02, .07); u = t.math("DIVIDE", t.math("SUBTRACT", z, z0), hi)
        dx, dy = t.math("SUBTRACT", X, t.math("MULTIPLY", t.math("SUBTRACT", 1., t.math("MULTIPLY", u, .38)), bx)), t.math("SUBTRACT", Y, t.math("MULTIPLY", t.math("SUBTRACT", 1., t.math("MULTIPLY", u, .38)), by)); rr = t.math("SQRT", t.math("ADD", t.math("MULTIPLY", dx, dx), t.math("MULTIPLY", dy, dy)))
        rise = t.ramp(u, .0, .34); w = t.math("MULTIPLY", t.math("POWER", t.math("MAXIMUM", t.math("SUBTRACT", 1., u), .0), 1.05), t.math("MULTIPLY", t.math("ADD", .30, t.math("MULTIPLY", rise, .95)), ri)); q = t.math("DIVIDE", rr, t.math("MAXIMUM", w, .002))
        f = t.math("SUBTRACT", 1., t.ramp(q, .86, 1.03)); f = t.math("MULTIPLY", f, t.math("ADD", .16, t.math("MULTIPLY", t.ramp(q, .25, .9), .84)))                                          # brighter at the rim than inside: each tongue keeps its outline before the next
        f = t.math("MULTIPLY", f, t.math("MULTIPLY", t.math("ADD", .02, t.math("MULTIPLY", rise, .98)), t.math("SUBTRACT", 1.1, t.math("MULTIPLY", u, .5)))); f = t.math("MULTIPLY", f, float(rng.uniform(.65, 1.2)))
        glow = f if glow is None else t.math("MAXIMUM", glow, f); k = t.math("MULTIPLY", t.math("SUBTRACT", 1., u), t.ramp(f, .0, .2)); hot = k if hot is None else t.math("MAXIMUM", hot, k)
    torn = t.math("SUBTRACT", 1., t.math("MULTIPLY", t.math("SUBTRACT", 1., t.ramp(t.math("SUBTRACT", b[2], t.math("MULTIPLY", up, .12)), .36, .52)), .75)); glow = t.math("MULTIPLY", glow, torn)                   # darker rents run up through the sheet
    em = t.new("ShaderNodeEmission"); t.link(t.mix(t.ramp(hot, .20, .92), (1., .20, .002, 1.), (1., .40, .024, 1.)), em.inputs[0]); t.link(t.math("MULTIPLY", t.math("MULTIPLY", glow, t.ramp(z, -.02, .03)), t.math("MULTIPLY", t.math("ADD", .5, t.math("MULTIPLY", hot, 1.6)), BRIGHT * power / max(r, .1))), em.inputs[1]); t.link(em.outputs[0], out.inputs["Volume"]); o.data.materials.clear(); o.data.materials.append(m)
    q = bpy.data.objects.new("firelight", bpy.data.lights.new("firelight", "POINT")); q.data.energy, q.data.color, q.data.shadow_soft_size = lamp * power, (1., .42, .13), .16; q.location = (at[0], -at[1], at[2] + h * .45); bpy.context.scene.collection.objects.link(q)
    return o


def embers(k):
    """glowing coals: the exported picture of the coals in the orange of 1000 degrees, not white"""
    for m in bpy.data.materials:
        if "Embers" in m.name or "RealFire" in m.name:
            for b in (n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"):
                e = b.inputs["Emission Color"]; b.inputs["Emission Strength"].default_value = k if "Embers" in m.name else 0.
                c = e if e.links else b.inputs["Base Color"]                                    # hearth.glb and brazier.glb carry no emission of their own
                if c.links and "Embers" in m.name:
                    t = TV.NT(m); src = c.links[0].from_socket; t.link(t.vec("MULTIPLY", src, (1., .32, .07)), e)


# --------------------------------------------------------------------------------------------------------------------------------- camera
def camera(x, z, h, head, pitch=0., lens=35., fstop=None, focus=None, roll=0.):
    sc = bpy.context.scene; cam = sc.camera
    if not cam:
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.location = (x, -z, h); cam.rotation_mode = "QUATERNION"; cam.rotation_quaternion = (Matrix.Rotation(rad(-head), 4, "Z") @ Matrix.Rotation(rad(90 + pitch), 4, "X") @ Matrix.Rotation(rad(roll), 4, "Z")).to_quaternion(); cam.data.lens = lens; cam.data.clip_start, cam.data.clip_end = .05, 200000
    cam.data.dof.use_dof = fstop is not None
    if fstop:
        cam.data.dof.aperture_fstop, cam.data.dof.focus_distance = fstop, focus
    return cam


def fov(lens):
    return math.degrees(2 * math.atan(18 / lens))


def begin(res, samples):
    S.reset(); sc = S.cycles(res, samples); sc.cycles.device = os.environ.get("DEV", "CPU"); bpy.context.preferences.addons["cycles"].preferences.metalrt = os.environ.get("MRT", "OFF")            # on the CPU: the GPU keeps 5-10 GB of path states and copies on top
    sc.cycles.debug_use_compact_bvh = True; sc.cycles.transparent_max_bounces = 48; sc.cycles.max_bounces = 6; sc.render.use_persistent_data = False; sc.cycles.volume_step_rate = 2.; sc.cycles.volume_max_steps = 128; sc.cycles.sample_clamp_indirect = 6.; sc.render.threads_mode = "FIXED"; sc.render.threads = 4 if sc.cycles.device == "GPU" else 8; sc.render.use_simplify = True; sc.cycles.texture_limit_render = os.environ.get("TEX", "OFF")                       # pictures are made smaller by lean(); the sky keeps its 4K
    return sc


def tests():
    """nothing floats and nothing is drowned: boxes of the loose things against the ground are printed by the scene; here only the count"""
    n = {}
    for o in bpy.context.scene.objects:
        n[o.name.split(".")[0]] = n.get(o.name.split(".")[0], 0) + 1
    print("in the picture:", {k: v for k, v in sorted(n.items(), key=lambda q: -q[1])[:14]}, "| triangles in memory", round(sum(len(m.polygons) for m in bpy.data.meshes if m.users) / 1e6, 1), "M", flush=True)
    print("biggest:", ", ".join(f"{m.name} {len(m.polygons) / 1e6:.2f}" for m in sorted((m for m in bpy.data.meshes if m.users), key=lambda m: -len(m.polygons))[:26]), flush=True)


HOUSE = 150000                                                                                 # triangles a house always keeps in shed(); a scene that looks down on roofs asks for more: cut down that far, sod and thatch look like wet clay


PER = 2.2
THIN = False                                                                                   # True: heather from 3 m on loses leaves (only where the picture would not fit into memory: 6b)


def shed(wide=1920, per=None, least=30000):
    """no mesh keeps more triangles than the picture can show (per = triangles for each pixel its box covers from its nearest user), and what lies out of sight behind the camera goes: the memory of the picture halves. The game does this with Nanite"""
    per = per or PER
    from mathutils import Vector
    T0_ = time.time(); sc = bpy.context.scene; bpy.context.view_layer.update(); cam = sc.camera; C = cam.matrix_world.translation; look = -(cam.matrix_world.to_3x3() @ Vector((0, 0, 1))); f = wide / (2 * math.tan(cam.data.angle_x / 2)); half = cam.data.angle_x / 2; use = {}; gone = []; t0 = t1 = 0
    for o in list(sc.objects):
        if o.type != "MESH" or o.name.startswith(("water", "Water", "fan", "near", "far", "smoke")) or o.data.shape_keys or o.modifiers or o.parent:
            continue
        B = [o.matrix_world @ Vector(b) for b in o.bound_box]; m = sum(B, Vector()) / 8; r = max((b - m).length for b in B); v = m - C; d = v.length
        if o.name.startswith("PL_") and o.data.users <= 2 and len(o.data.polygons) > 100000 and d - r > 2.5 and v.angle(look) - math.asin(min(1., r / d)) > half + .12:            # a draped tile of heather beside or behind the camera
            gone.append(o); continue
        if d - r > 60. and v.angle(look) - math.asin(min(1., r / d)) > half + .45 and d > 12 * r:
            gone.append(o); continue
        d = max(d - r, .5); q = use.setdefault(o.data.name, [0., []]); q[0] = max(q[0], f / d * o.matrix_world.to_scale().x); q[1].append(o)
    import hashlib
    same = {}; twin = {}                                                                         # the same tile loaded twice
    for n in [n for n in use if n.startswith("PL_")]:
        me = bpy.data.meshes[n]; q = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", q); h = (n.split(".")[0], len(me.polygons), hashlib.md5(q.tobytes()).digest(), tuple(m.name if m else "" for m in me.materials)); one = same.setdefault(h, n)
        if one != n:
            twin[n] = one
    for n, one in twin.items():
        for o in use[n][1]:
            o.data = bpy.data.meshes[one]
        use[one][0] = max(use[one][0], use[n][0]); use[one][1] += use.pop(n)[1]
    print("tiles loaded twice:", len(twin), flush=True)
    n_gone = len(gone); bpy.data.batch_remove(gone); side = bpy.data.scenes.new("side")                     # a scene of its own, or every piece would wait for the whole world
    for n, (px, obs) in use.items():
        me = bpy.data.meshes[n]; k = len(me.polygons); t0 += k; least_ = HOUSE if obs[0].name.startswith("house") else 150000 if obs[0].name.startswith(("boat", "bird", "animal")) else least                                  # thatch and turf are skins of loose leaves: they tear when they are cut too far down
        want = k
        if THIN and n.startswith(("PL_heather", "PL_crowberry")) and "_1m_" in n and k > 100000:                # many of these tiles are draped over their own bit of ground and lie in memory one by one: from 3 m on a pixel holds several leaves
            part = min(1., max(.3, 3. * px / 1600.))
            if part < .85:                                                                       # fewer leaves, each wider, not the same ones cut down: that mixed flowers and leaves into one pink
                new = thinned(me, part, part ** -.5)
                for o in obs:
                    o.data = new
                bpy.data.meshes.remove(me); new.name = n; t1 += len(new.polygons); continue
        elif k > least_ and not n.startswith("PL_"):
            co = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", co); e = np.sort(np.ptp(co.reshape(-1, 3), 0)); want = max(least_, per * float(e[1] * e[2]) * px * px)
        if want < .8 * k:
            o = bpy.data.objects.new("slim", me); side.collection.objects.link(o); md = o.modifiers.new("d", "DECIMATE"); md.ratio = want / k; md.use_collapse_triangulate = True; vl = side.view_layers[0]; vl.update(); dg = vl.depsgraph; new = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg); bpy.data.objects.remove(o)
            for o in obs:
                o.data = new
            bpy.data.meshes.remove(me); new.name = n; k = len(new.polygons)
        t1 += k
    bpy.data.scenes.remove(side); print(f"shed: {t0 / 1e6:.1f} -> {t1 / 1e6:.1f} M triangles, {n_gone} things out of sight, {time.time() - T0_:.0f} s", flush=True)


def dress():
    """grass, stones and tufts on the steep ground round the camera (grass/steep.py); nothing with --bare"""
    if LAND is not None and LAND.seen_ is not None:
        wakes(LAND, LAND.seen_[0])
    if LAND is not None and "--bare" not in sys.argv:
        STEEP.dress(LAND, sys.modules[__name__]); mem("steep ground dressed")


def shoot(out):
    if PREP:
        print("figures ready"); return
    bpy.context.scene["air"] = json.dumps(AIR, default=lambda q: [float(v) for v in q])                # for tests that open the kept scene again
    dress(); haze_all(); lean(); shed(); tests(); fx._IMG.clear(); WJ.clear(); CLIPS and CLIPS.clear(); bpy.data.orphans_purge(do_recursive=True); gc.collect(); mem("before the picture")
    for im in bpy.data.images:                                                                 # the masks made here go into the file
        if im.source == "GENERATED" and im.users and not im.packed_file:
            im.update(); im.pack()
    f = os.path.join(CACHE, "shot_" + os.path.basename(out)[:-4] + ".blend"); bpy.context.scene.render.filepath = out; bpy.context.preferences.filepaths.save_version = 0; bpy.ops.wm.save_as_mainfile(filepath=f, compress=True, relative_remap=False, check_existing=False); print("picture ready to take:", f, round(os.path.getsize(f) / 1e6), "MB", flush=True)          # shot.py takes it in a fresh Blender: the importers leave 5 GB behind

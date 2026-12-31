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

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(TOOLS))
PR = os.path.join(ROOT, "Data", "Photoreal")
WORLD = os.path.join(PR, "World")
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

SC.V.MACRO = 0.0
rad = math.radians


# --------------------------------------------------------------------------------------------------------------------------------- haze and light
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
HERO = ["T_ST_", "T_Low", "T_Rock", "T_Grass", "T_Mud", "T_Heath", "Cover_", "Lines_", "Coast_", "Strata", "pl_grass", "T_LowHag"]          # what fills the picture: 2K; the rest at 1K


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
    n = 0
    for im in list(bpy.data.images):
        if im.source != "FILE" or not im.filepath or not im.users:
            continue
        g = os.path.normpath(bpy.path.abspath(im.filepath))
        if not os.path.isfile(g):
            continue
        if im.packed_file:
            im.unpack(method="REMOVE")
        n += 1; im.filepath = g if g.endswith(".hdr") else small(g, 4096 if any(q in g for q in MAPS) else int(os.environ.get("HERO", 2048)) if any(q in g for q in HERO) else int(os.environ.get("SMALL", 1024))); im.buffers_free()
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


class Ground(TV.Land):
    """terrain/view.py's land, plus what people wear into it: earth where the paths and the doors of the settlement are (kit_stone_turf_wear.json), nothing growing inside the houses"""
    wear = floor = None

    def worn(s, x, z):
        if s.wear is None:
            return np.zeros(np.shape(x), "f4")
        w = s.wear.at(x, z); n = noise(x, z, 1.7, 1) * .5 + noise(x, z, .55, 2) * .3 + noise(x, z, .2, 3) * .2
        return np.clip((w * 1.5 - .25 - n) / .28 + .5, 0, 1) * (w > .01)

    def relief(s, x, z, dist):
        r, b = super().relief(x, z, dist)
        if s.wear is not None:
            w = s.worn(x, z); f = np.clip(s.floor.at(x, z), 0, 1); soft = np.clip(s.wear.at(x, z) * 2, 0, 1)
            r = r * (1 - .92 * np.maximum(w, f)) * (1 - .5 * soft) - .05 * w - .035 * w * noise(x, z, 1.1, 5) - .02 * w * noise(x, z, .35, 6)
        return r, b

    def z(s, x, z):
        return float(s.height(np.array([float(x)]), np.array([float(z)]))[0])


def tex_node(t, path, tile, data=False):
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; return t.img(path, t.scaled(pos, tile), data)


def land_material(L=None, wet=0.):
    """terrain/view.py's landscape material; over it the worn earth (materials ST_Trodden and ST_Earth of the houses' own yards), and rain: darker, smoother ground with water standing in the hollows of the path"""
    m = TV.land_material("land"); nt = m.node_tree; t = TV.NT(m); b = nt.nodes["Principled BSDF"]
    inn = {k: b.inputs[k].links[0].from_socket for k in ("Base Color", "Roughness", "Normal")}
    col, ro, no = inn["Base Color"], inn["Roughness"], inn["Normal"]
    if wet:
        col = t.vec("SCALE", col, scale=1 - .22 * wet); ro = t.math("MULTIPLY", ro, 1 - .35 * wet)
    if L is not None and L.wear is not None:
        pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; r = L.wear; mp = t.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-r.x0 / r.span, 1 + r.z0 / r.span, 0); mp.inputs["Scale"].default_value = (1 / r.span,) * 3; t.link(pos, mp.inputs[0])
        w_ = Raster(r.x0 + r.span / 2, r.z0 + r.span / 2, r.span, r.n); c = r.span / r.n; g = (np.arange(r.n) + .5) * c; w_.a = np.concatenate([L.worn(*np.meshgrid(r.x0 + g, r.z0 + g[k:k + 256])) for k in range(0, r.n, 256)])
        x = t.new("ShaderNodeTexImage"); x.image = w_.image("worn"); x.extension = "EXTEND"; t.link(mp.outputs[0], x.inputs[0])
        s = t.new("ShaderNodeSeparateColor"); t.link(x.outputs[0], s.inputs[0]); w = s.outputs[0]
        M = os.path.join(PR, "Materials"); a = lambda q, k, tile, d=False: tex_node(t, os.path.join(M, q, f"T_{q}_{k}"), tile, d)  # noqa: E731
        n1 = t.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = .55; n1.inputs["Detail"].default_value = 5; t.link(pos, n1.inputs["Vector"]); n2 = t.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 2.3; n2.inputs["Detail"].default_value = 6; t.link(pos, n2.inputs["Vector"])
        k = t.ramp(n1.outputs[0], .42, .60); e = t.mix(k, a("ST_Trodden", "BaseColor_2K.png", 2.3), a("ST_Earth", "BaseColor_2K.png", 1.9)); e = t.vec("MULTIPLY", e, tuple((1 - .45 * wet) * q for q in (1.1, .98, .80)))
        nn = t.mix(k, a("ST_Trodden", "Normal_2K.jpg", 2.3, True), a("ST_Earth", "Normal_2K.jpg", 1.9, True))
        v = t.vec("SCALE", t.vec("SUBTRACT", nn, (.5, .5, 1.)), scale=1.6); en = t.vec("NORMALIZE", t.vec("ADD", t.new("ShaderNodeNewGeometry").outputs["Normal"], v))                    # the maps lie flat on the plan
        pud = t.math("MULTIPLY", t.ramp(t.math("ADD", t.math("MULTIPLY", n2.outputs[0], .5), t.math("MULTIPLY", n1.outputs[0], .7)), .745 - .05 * wet, .765 - .05 * wet), t.ramp(w, .7, 1.)) if wet else 0.
        col = t.mix(w, col, e); ro = t.mix(w, ro, .92 - .42 * wet, "FLOAT"); bl = t.new("ShaderNodeMix", data_type="VECTOR"); t.link(w, bl.inputs[0]); t.link(no, bl.inputs[4]); t.link(en, bl.inputs[5]); no = bl.outputs[1]
        if wet:
            col = t.mix(pud, col, (.018, .015, .011, 1.)); ro = t.mix(pud, ro, .04, "FLOAT"); b2 = t.new("ShaderNodeMix", data_type="VECTOR"); t.link(pud, b2.inputs[0]); t.link(no, b2.inputs[4]); b2.inputs[5].default_value = (0, 0, 1); no = b2.outputs[1]
            sp = t.mix(w, .05, .5, "FLOAT"); t.link(sp, b.inputs["Specular IOR Level"])
    t.link(col, b.inputs["Base Color"]); t.link(ro, b.inputs["Roughness"]); t.link(t.vec("NORMALIZE", no), b.inputs["Normal"])
    return m


def water(L, cam, amp=.05, wave=5., seed=1, wind=60., wide=60., small=.35):
    """terrain/view.py's sea with real waves in the mesh near a low camera. amp: height of the swell in metres (r.m.s.), wave: its longest wavelength, small: strength of the ripples in the shader"""
    TV.sea(L.H4); o = bpy.context.object; m = o.data.materials[0]; bpy.data.objects.remove(o); rng = np.random.default_rng(seed)
    for q in m.node_tree.nodes:
        if q.type == "BUMP":
            q.inputs["Strength"].default_value = small
        if q.type == "BSDF_PRINCIPLED":
            q.inputs["Roughness"].default_value = .045
    R = np.concatenate([[.3], np.geomspace(1., 700., 640), np.geomspace(900., 110000., 40)]); A = np.linspace(rad(cam[3] - wide), rad(cam[3] + wide), 700); r, a = np.meshgrid(R, A, indexing="ij"); x, z = cam[0] + r * np.sin(a), cam[1] - r * np.cos(a); h = np.zeros(x.shape)
    for i in range(80):                                                                        # a short sea off one wind, crests sharper than troughs
        wl = wave * rng.uniform(.03, 1.) ** 1.7 + .22; d = rad(wind + rng.normal(0, 32)); k = 2 * math.pi / wl; ph = k * (x * math.sin(d) - z * math.cos(d)) + rng.uniform(0, 6.28); w = amp * .33 * (wl / wave) ** .72
        fade = np.clip((wl / 2.6 - r * .006) / (wl / 2.6), 0, 1); s_ = np.sin(ph); h += w * fade * (s_ + .22 * np.cos(2 * ph))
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
    print("memory", what, subprocess.run(["footprint", "-p", str(os.getpid())], capture_output=True, text=True).stdout.split("Footprint:")[-1][:12].strip(), flush=True)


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
    P = [p for p in plots(x, z, r) if p["mesh"] not in skip]; L.wear, L.floor = Raster(x, z, span, n), Raster(x, z, span, n); W = json.load(open(os.path.join(PR, "Village", "kit_stone_turf_wear.json")))
    if view:
        P = [p for p in P if seen(view, view[2], view[3], p["x"], p["z"], p.get("r", 9.) + 3)]
    for p in P:
        reseat(L, p)
        put(p["mesh"] + ("" if not view else lod if math.hypot(p["x"] - view[0], p["z"] - view[1]) > full else "~mid"), T(p["x"], p["z"], p["z0"], p["turn"], p.get("s", 1)), "house"); a = rad(p["turn"]); lo, hi = box(next((k for k in (p["mesh"], p["mesh"] + "~mid", p["mesh"] + "~lite", p["mesh"] + "~far") if k in BASE), p["mesh"]))
        if p["kind"] not in ("square", "garth", "netrack", "faering", "jetty", "deedpost"):
            L.floor.box(p["x"], p["z"], a, lo + .7, hi - .7)
        w = lambda q: (p["x"] + q[0] * math.cos(a) - q[1] * math.sin(a), p["z"] - (q[0] * math.sin(a) + q[1] * math.cos(a)))  # noqa: E731
        for g in W.get(p["mesh"], []):
            for s in g["strokes"]:
                L.wear.stroke(w(s["a"]), w(s["b"]), s["r"] + .15, g["fade_m"])
        if p["kind"] == "square":
            L.wear.stroke(w((-3, 0)), w((3, 0)), 5.0, 4.0)
    if paths:
        for s in json.load(open(os.path.join(WORLD, "Settlements.json")))["settlements"]:
            N = s["paths"]["nodes"]
            for i, j in s["paths"]["links"]:
                a, b = N[i], N[j]
                if min(math.hypot(a[0] - x, a[1] - z), math.hypot(b[0] - x, b[1] - z)) < span:
                    L.wear.stroke(a[:2], b[:2], wide * .55, wide * .9)
    print(len(P), "plots", flush=True); return P


# --------------------------------------------------------------------------------------------------------------------------------- plants
def islands(me):
    """a label per vertex for every blade"""
    n = len(me.vertices); e = np.empty(len(me.edges) * 2, np.int32); me.edges.foreach_get("vertices", e); e = e.reshape(-1, 2); lab = np.arange(n, dtype=np.int32)
    while True:
        k = np.minimum(lab[e[:, 0]], lab[e[:, 1]]); q = lab.copy(); np.minimum.at(q, e[:, 0], k); np.minimum.at(q, e[:, 1], k); q = q[q]
        if (q == lab).all():
            return lab
        lab = q


ISL = {}


def nothing(*a, **k):
    pass


def thinned(me, keep=.36, wide=1.6):
    """a tile for 5 m and more: a third of the blades, each wider"""
    import bmesh
    lab = islands(me); me = me.copy(); n = len(me.vertices); co = np.empty(n * 3, "f4"); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3); cnt = np.maximum(np.bincount(lab, minlength=n), 1); mid = np.stack([np.bincount(lab, co[:, j], n) / cnt for j in range(3)], 1)[lab]
    co[:, :2] += (co - mid)[:, :2] * (wide - 1); me.vertices.foreach_set("co", co.ravel()); gone = np.modf(lab * .7548777)[0] > keep; bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(gone)[0]], context="VERTS"); bm.to_mesh(me); bm.free(); return me


def grass(L, cam, head, near=14., reach=60., bend=9., wide=62., wear=True, keep=None, tall=.22, seed=7, long=0., cut=17.):
    """terrain/view.py's meadow (the same cover, sizes and tint: 1 m tiles, then 4 m patches, then single clumps), cut away blade by blade where people walk and where houses stand. near counts true distance.
    long: share of uncut grass where the cover map says cropped turf (against walls, between houses)"""
    c = fx.Arrays(); rng = np.random.default_rng(seed); x0, z0 = cam[0], cam[1]; hd = rad(head); up = max(cam[2] - L.z(x0, z0), 0); cw = math.cos(rad(wide))

    def ask(x, z, what="tint"):
        x, z = np.asarray(x, "f8"), np.asarray(z, "f8"); b = L.base(x, z); sl = np.hypot(L.at(L.gx, x, z), L.at(L.gz, x, z))
        G = lowland.low(c, fx.X(c, x), fx.X(c, -z), fx.X(c, b), fx.X(c, sl), fx.X(c, np.zeros(x.shape, "f4")), surface=what); G["slope"] = fx.X(c, sl); return G
    n, span = 900, 2 * reach + 12; g = (np.arange(n) + .5) / n * span - span / 2; X, Z = np.meshgrid(x0 + g, z0 + g[::-1])
    A = np.concatenate([ask(X[k:k + 100].ravel(), Z[k:k + 100].ravel())["base"].v for k in range(0, n, 100)]).reshape(n, n, 3)
    im = bpy.data.images.new("ground_tint", n, n, float_buffer=True); im.colorspace_settings.name = "Non-Color"; px = np.ones((n, n, 4), "f4"); px[..., :3] = A; im.pixels.foreach_set(px.ravel())
    got = dict(bent=0, tilted=0, patch=0, clump=0, bare=0); hs = 2 * max(bend, cut) + 4; hn = int(hs * 40); g = np.linspace(-hs / 2, hs / 2, hn); HX, HZ = np.meshgrid(x0 + g, z0 + g); HH = np.concatenate([L.height(HX[k:k + 200], HZ[k:k + 200]) for k in range(0, hn, 200)])

    def h_at(x, z):
        u, v = np.clip((x - x0 + hs / 2) / hs * (hn - 1), 0, hn - 1.001), np.clip((z - z0 + hs / 2) / hs * (hn - 1), 0, hn - 1.001); i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
        return (HH[j, i] * (1 - u) + HH[j, i + 1] * u) * (1 - v) + (HH[j + 1, i] * (1 - u) + HH[j + 1, i + 1] * u) * v

    def bare(x, z):
        return np.maximum(L.worn(x, z) if wear else 0, np.clip(L.floor.at(x, z), 0, 1)) if L.wear is not None else np.zeros(np.shape(x), "f4")

    def lay(name, x, z, yaw, s, r, size, edge=0.):
        o = SC.put("PL_" + name, x, -z, 0, yaw, s); o["meadow"] = 1; k = TV.K.get(TV.kind_of("PL_" + name) + str(size if size > 1 else 1)); o.color = (*(1 / max(q, 1e-3) for q in k), 1) if k else (0, 0, 0, 1)
        if size == 1 and (math.hypot(r, up) < bend or (edge > .12 and math.hypot(r, up) < cut)):
            far_ = math.hypot(r, up) > 5.; key = name + ("~thin" if far_ else "")
            if key not in ISL:
                me = thinned(o.data) if far_ else o.data; me.use_fake_user = True; ISL[key] = islands(me), me
            root, me = ISL[key]; me = me.copy(); me.use_fake_user = False; o.data = me; q = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", q); q = q.reshape(-1, 3); a, b_ = math.cos(yaw) * s, math.sin(yaw) * s
            wx, wy = x + a * q[:, 0] - b_ * q[:, 1], -z + b_ * q[:, 0] + a * q[:, 1]
            if edge > 0:
                w = bare(wx[root], -wy[root]); gone = w > .25 + .5 * np.modf(root * .6180339)[0]; q[gone] = (.5, -.5, -3)
            q[:, 2] = q[:, 2] + (h_at(wx, -wy) - .012) / s; me.vertices.foreach_set("co", q.ravel()); me.update(); got["bent"] += 1
        else:                                                                                  # a plane laid through the ground under the whole tile, sunk by what it cannot follow
            e = {1: .5, 4: 1.9}.get(size, .2); u, v = (q.ravel() for q in np.meshgrid((-e, 0, e), (-e, 0, e))); mx, my = x, -z
            if size == 1:
                mx, my = x + s * .5 * (math.cos(yaw) - math.sin(yaw)), -z + s * .5 * (math.sin(yaw) + math.cos(yaw))
            h9 = L.height(mx + u, -(my + v)); fx_, fy, f0 = np.linalg.lstsq(np.stack([u, v, np.ones(9)], 1), h9, rcond=None)[0]; miss = float(np.abs(fx_ * u + fy * v + f0 - h9).max()); nrm = Vector((-fx_, -fy, 1)).normalized()
            hz = f0 + fx_ * (x - mx) + fy * (-z - my) - min(miss, .25) * (.25 if size < 2 else .5) - (.012 if size < 2 or name.startswith("turf") else .03)
            o.matrix_world = Matrix.Translation((x, -z, float(hz))) @ Vector((0, 0, 1)).rotation_difference(nrm).to_matrix().to_4x4() @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(s, 4); got["tilted" if size < 2 else "patch"] += 1

    def choose(G, i, big):
        v = lambda k: float(G[k].v[i])  # noqa: E731
        if v("beach") > .35 or v("cover") > .25 or v("lip") > .35 or v("slope") > .95 or (v("hag") > .4 and rng.random() < .8) or v("stony") * .85 > rng.random():
            return None
        if v("bog") > rng.random():
            return ("sedge_wet" if rng.random() < .35 else "bog"), "abc"
        if v("heath") > rng.random():
            return ("heather_flower" if v("flower") > .25 + .5 * rng.random() else "heather_green" if big or rng.random() < .8 else "crowberry"), "ab"
        if (v("home") > .5 or v("graze") > rng.random()) and long * 1.0 <= float(noise(X[i], Z[i], 3.2, 3)) * .55 + float(noise(X[i], Z[i], 9., 4)) * .45:
            return "turf_short", "ab"
        return ("fescue_long" if v("dry") > .5 + .3 * rng.random() or big else "fescue_mid"), "ab"
    inn = lambda x, z, m: ((x - x0) * math.sin(hd) - (z - z0) * math.cos(hd)) > cw * np.hypot(x - x0, z - z0) - m  # noqa: E731
    nr = min(reach, math.sqrt(max(near ** 2 - up * up, 0))); g = np.arange(-math.ceil(nr), math.ceil(nr) + 1.0); X, Z = (q.ravel() for q in np.meshgrid(math.floor(x0) + g, math.floor(z0) + g)); r = np.hypot(X + .5 - x0, Z + .5 - z0)
    o = (r < nr + rng.uniform(-1.5, 1.5, len(r))) & inn(X + .5, Z + .5, 1.2); X, Z, r = X[o], Z[o], r[o]
    if len(X):
        G = ask(X + .5, Z + .5); u = np.array([.1, .5, .9]); B = np.stack([bare(X + a, Z + b) for a in u for b in u]); mean, most = B.mean(0), B.max(0)
        for i in range(len(X)):
            close = math.hypot(r[i], up) < cut
            if mean[i] > (.97 if close else .55) or (keep and not keep(X[i] + .5, Z[i] + .5)):
                got["bare"] += 1; continue
            k = choose(G, i, False)
            if not k:
                continue
            nm = "turf_flower_1m_a" if k[0] == "turf_short" and rng.random() < .2 else f"{k[0]}_1m_{k[1][rng.integers(len(k[1]))]}"
            yaw = rng.normal(0, .12) if k[0].startswith(("turf", "fescue", "sedge")) else rng.integers(4) * math.pi / 2; s = rng.uniform(1.0, 1.14); a, b_ = math.cos(yaw) * s, math.sin(yaw) * s                     # tiles span 0..1 from their corner: turn them about their middle
            lay(nm, X[i] + .5 - (a * .5 - b_ * .5), Z[i] + .5 + (b_ * .5 + a * .5), yaw, s, r[i], 1, most[i])
    if reach > nr:
        st = 2.5; m = int(reach / st) + 1; g = np.arange(-m, m + 1) * st; X, Z = (q.ravel() for q in np.meshgrid(x0 + g, z0 + g)); X = X + rng.uniform(-.9, .9, len(X)); Z = Z + rng.uniform(-.9, .9, len(Z)); r = np.hypot(X - x0, Z - z0)
        o = (r > nr - .5) & (r < reach * rng.uniform(.75, 1., len(r))) & inn(X, Z, 3.); X, Z, r = X[o], Z[o], r[o]
        if len(X):
            G = ask(X, Z); u = np.array([-1.4, 0, 1.4]); B = np.stack([bare(X + a, Z + b) for a in u for b in u]); mean = np.maximum(B.mean(0), B.max(0) - .35)
            for i in range(len(X)):
                k = choose(G, i, True)
                if k and mean[i] < .30 and not (keep and not keep(X[i], Z[i])):
                    lay(f"{k[0]}_4m_{'abc'[rng.integers(3)]}", X[i], Z[i], rng.normal(0, .3) if k[0].startswith(("turf", "fesc", "sedge")) else rng.uniform(0, 6.28), rng.uniform(.8, 1.1), r[i], 4)
    N = int(reach ** 2 * .5); X, Z = x0 + rng.uniform(-reach, reach, N), z0 + rng.uniform(-reach, reach, N); r = np.hypot(X - x0, Z - z0); o = (r < reach) & (r > 1.6) & inn(X, Z, 0); X, Z, r = X[o], Z[o], r[o]; G = ask(X, Z); B = bare(X, Z); W = L.wear.at(X, Z) if L.wear is not None else 0 * X
    for i in range(len(X)):
        v = lambda k: float(G[k].v[i])  # noqa: E731
        rim = .05 < W[i] < .6 and B[i] < .3                                                                                    # beside a path the grass is not cropped as low
        if v("beach") > .3 or v("cover") > .25 or v("lip") > .5 or (v("home") > .4 and not rim) or v("slope") > .9 or B[i] > .3 or (keep and not keep(X[i], Z[i])):
            continue
        if v("fringe") > .35 and rng.random() < .5:
            lay("rush_clump_" + "abc"[rng.integers(3)], X[i], Z[i], rng.uniform(0, 6.28), rng.uniform(.5, .95), 99, .5)
        elif rng.random() < (.6 if rim else tall * (1 - v("graze"))):
            lay(("tussock_dry_" if v("dry") > .5 and not rim else "fescue_clump_") + "abc"[rng.integers(3)], X[i], Z[i], rng.uniform(0, 6.28), rng.uniform(.35, .7) if rim else rng.uniform(.6, 1.05), 99, .5)
        else:
            continue
        got["clump"] += 1
    TV.tinted(im, x0 - span / 2, -z0 - span / 2, span); print("plants:", got, flush=True)


# --------------------------------------------------------------------------------------------------------------------------------- people
CLIPS = None
FACES = {}


def clips():
    global CLIPS
    if CLIPS is None:
        import body
        CLIPS = body.clips(); z = np.load(os.path.join(CACHE, "clips.npz")); assert [str(q) for q in z["bones"]] == [str(q) for q in CLIPS["bones"]]
        CLIPS.update({k: z[k] for k in z.files if k not in ("bones", "ref_pelvis")})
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
            q = kept(fkey(L, lod, r)); assert q, "run --prep first"; out += q; k = (r["who"], r["clip"], r["f"]); assert k not in seen, "the same figure in the same pose twice"; seen.add(k)
        return out
    from body import Body
    rows = [dict(r, key=fkey(L, lod, r)) for r in rows]
    if all(kept(r["key"], [HERE + "/kit.py"] if 0 else []) for r in rows) and not os.environ.get("FRESH"):
        print("people: made before", flush=True); return []
    rows = [dict(r, who=(r["who"] if "_" in r["who"] else ("islander_" if r["who"] in ("woman", "oldman", "gaelwoman") else "tiund_") + r["who"])) for r in rows]; seen = set(); out = []
    for key in sorted({(r["who"], r.get("lod", lod)) for r in rows}):
        cid, ld = key; B = Body(cid); PV.KEEP.clear(); rig, ob = PV.put(cid, ld)
        for r in [q for q in rows if (q["who"], q.get("lod", lod)) == key]:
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


def coat():
    """wool and feathers: the cards' normals point off the body (the importer's TwoSidedSign rule)"""
    quietly(HS.unflip); tag_all()


BIRDPOSE = dict(up=[(0, 38), (0, -10), (10, 9), (0, 10)], down=[(0, -34), (0, 9), (0, -9), (0, -9)], glide=[(0, 6), (0, 0), (16, 0), (0, 0)], hang=[(4, 14), (-6, -6), (14, -8), (4, -4)], bank=[(6, 16), (-10, 2), (18, 6), (4, 4)], half=[(0, 18), (0, -8), (12, -4), (0, -6)])       # as birds/posed.py: sweep and lift of humerus, forearm, hand, primaries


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
    o = skinned(os.path.join(PR, "Animals", f"SK_{kind}_LOD{lod}.fbx"), f, Matrix(), wire=False, key=keyed("bird", kind, pose, lod, BIRDPOSE[pose]))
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
def smoke(at, wind=(1, 0), h=9., run=26., r0=.25, dens=.6, col=(.62, .66, .72), seed=0, spread=.20):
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
    d = t.math("EXPONENT", t.math("MULTIPLY", q, -1.)); d = t.math("MULTIPLY", d, t.math("POWER", t.math("DIVIDE", r0, r), 1.25)); d = t.math("MULTIPLY", d, t.ramp(n.outputs[0], .38, .72)); d = t.math("MULTIPLY", d, t.math("SUBTRACT", 1., t.ramp(x, run * .55, run))); d = t.math("MULTIPLY", d, t.ramp(x, -.6, .1))
    p = t.new("ShaderNodeVolumePrincipled"); p.inputs["Color"].default_value = (*col, 1); p.inputs["Anisotropy"].default_value = .35; t.link(t.math("MULTIPLY", d, dens * 6), p.inputs["Density"]); t.link(p.outputs[0], out.inputs["Volume"]); me.materials.clear(); me.materials.append(m); o.visible_shadow = False
    return o


def fire(at, r=.32, h=1.0, power=1., seed=0, lamp=260.):
    """flames over the embers of an exported hearth: a glowing volume, and a warm lamp in it"""
    bpy.ops.mesh.primitive_cube_add(size=1); o = bpy.context.object; o.name = "fire"
    for v in o.data.vertices:
        v.co = (v.co.x * 2.6 * r, v.co.y * 2.6 * r, (v.co.z + .5) * h * 1.35)
    o.location = (at[0], -at[1], at[2]); m = bpy.data.materials.new("fire"); m["nohaze"] = 1; m.use_nodes = True; t = TV.NT(m); nt = m.node_tree; nt.nodes.remove(nt.nodes["Principled BSDF"]); out = next(q for q in nt.nodes if q.type == "OUTPUT_MATERIAL")
    co = t.new("ShaderNodeTexCoord").outputs["Object"]; s = t.new("ShaderNodeSeparateXYZ"); t.link(co, s.inputs[0]); x, y, z = s.outputs; u = t.math("DIVIDE", z, h)
    mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / r, 1 / r, .85 / h * .9); mp.inputs["Location"].default_value = (seed * 3.3, seed, seed * 1.7); t.link(co, mp.inputs[0]); n = t.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1.5; n.inputs["Detail"].default_value = 3.; n.inputs["Distortion"].default_value = 1.1; t.link(mp.outputs[0], n.inputs["Vector"]); c = t.new("ShaderNodeSeparateColor"); t.link(n.outputs["Color"], c.inputs[0])
    wob = t.math("MULTIPLY", u, r * 2.4); dx = t.math("SUBTRACT", x, t.math("MULTIPLY", t.math("SUBTRACT", c.outputs[0], .5), wob)); dy = t.math("SUBTRACT", y, t.math("MULTIPLY", t.math("SUBTRACT", c.outputs[1], .5), wob)); rr = t.math("SQRT", t.math("ADD", t.math("MULTIPLY", dx, dx), t.math("MULTIPLY", dy, dy)))
    rad_ = t.math("MULTIPLY", t.math("POWER", t.math("MAXIMUM", t.math("SUBTRACT", 1.12, u), 0.), .8), r * .95)
    e = t.math("SUBTRACT", t.math("ADD", t.math("SUBTRACT", 1., t.math("DIVIDE", rr, t.math("MAXIMUM", rad_, .01))), t.math("MULTIPLY", t.math("SUBTRACT", c.outputs[2], .5), 2.4)), t.math("MULTIPLY", u, .35)); f = t.ramp(e, .05, .55); f = t.math("MULTIPLY", f, t.ramp(z, -.02, .05))
    em = t.new("ShaderNodeEmission"); cr = t.mix(t.math("MULTIPLY", f, t.math("SUBTRACT", 1.1, t.math("MULTIPLY", u, .7))), (1., .16, .015, 1.), (1., .50, .13, 1.)); t.link(cr, em.inputs[0]); t.link(t.math("MULTIPLY", f, 26. * power / max(r, .1) * .32), em.inputs[1]); t.link(em.outputs[0], out.inputs["Volume"]); o.data.materials.clear(); o.data.materials.append(m)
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


def shoot(out):
    if PREP:
        print("figures ready"); return
    haze_all(); lean(); tests(); fx._IMG.clear(); WJ.clear(); CLIPS and CLIPS.clear(); bpy.data.orphans_purge(do_recursive=True); gc.collect(); mem("before the picture"); S.render(out)

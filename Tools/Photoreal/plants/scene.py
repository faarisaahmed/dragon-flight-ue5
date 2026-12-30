"""Scatter scenes made from the EXPORTED files, to judge the kit in its place.  bl.py plants/scene.py -- <scene,scene> [--shots a,b] [--res WxH] [--samples n] [--light x] [--out p]"""
import argparse
import math
import os
import sys
import numpy as np
import bpy
from mathutils import Matrix, Vector
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import view as V  # noqa: E402
import studio as S  # noqa: E402
LIB = {}
MACRO = V.MACRO


def lib(name):
    if name not in LIB:
        o = [x for x in V.load(os.path.join(V.PLANTS, name + ".glb")) if x.type == "MESH"][0]
        me = o.data
        bpy.data.objects.remove(o)
        LIB[name] = me
    return LIB[name]


def put(name, x, y, z=0.0, yaw=0.0, s=1.0, n=(0, 0, 1)):
    me = lib(name)
    o = bpy.data.objects.new(name, me)
    q = Vector((0, 0, 1)).rotation_difference(Vector(n)).to_matrix().to_4x4()
    o.pass_index = int("_1m_" in name or "_2m_" in name)
    o.matrix_world = Matrix.Translation((x, y, z)) @ q @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(s, 4)
    bpy.context.scene.collection.objects.link(o)
    return o


def shoot(out, eye, at, lens=35, fstop=None):
    sc = bpy.context.scene
    cam = sc.camera
    if not cam:
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    e, t = Vector(eye), Vector(at)
    cam.location = e
    cam.rotation_euler = (t - e).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens; cam.data.clip_start, cam.data.clip_end = .01, 5000
    cam.data.dof.use_dof = fstop is not None
    if fstop:
        cam.data.dof.focus_distance = (t - e).length; cam.data.dof.aperture_fstop = fstop
    S.render(out)


def turf_test(rng):
    for i in range(-6, 6):
        for j in range(-6, 6):
            put("PL_turf_short_1m_" + "ab"[rng.integers(2)], i, j)
    return {"low": ((0.3, -.9, .5), (.15, .1, .02), 50), "close": ((.1, -.45, .32), (.1, .02, .02), 50), "stand": ((0, -6.5, 1.65), (0, -2.5, 0), 35), "top": ((0.5, .5, .7), (.5, .501, 0), 50), "macro": ((0.2, -.28, .16), (.2, .02, .02), 60)}


def line(names, gap=.8, ground="PL_turf_short_1m_a"):
    """Pieces side by side, on turf, in front of a person's height of sky."""
    def f(rng):
        n = len(names)
        for i, nm in enumerate(names):
            put(nm, (i - (n - 1) / 2) * gap, 0, 0)
        if ground:
            for i in range(-int(n * gap / 2) - 2, int(n * gap / 2) + 2):
                for j in range(-2, 4):
                    put(ground, i, j - .5, -.004)
        w = n * gap
        return {"line": ((0, -w * 1.15 - .3, w * .38 + .15), (0, 0, .18), 50), "near": ((-(n - 1) / 2 * gap + .1, -.75, .45), (-(n - 1) / 2 * gap, 0, .15), 40)}
    return f


SCENES = dict(turf_test=turf_test, grasses=line(["PL_tussock_dry_a", "PL_rush_clump_a", "PL_fescue_clump_a", "PL_tussock_dry_c", "PL_rush_clump_b"]))


def patches(names, near=None):
    """1 m patches in a chequer, seen from 0.5 m and from standing."""
    def f(rng):
        for i in range(-3, 3):
            for j in range(-2, 5):
                put(names[rng.integers(len(names))], i, j)
        return {"low": ((0.3, -1.6, .75), (.15, -.3, .1), 40), "stand": ((0, -3.6, 1.65), (0, 0, 0), 35), "close": ((.1, -.55, .42), (.1, .1, .08), 45)}
    return f


SCENES.update(heath=line(["PL_heather_flower_a", "PL_heather_green_a", "PL_heather_winter_a", "PL_heather_flower_b"], .6), cushions=line(["PL_thrift_a", "PL_moss_cushion_a", "PL_woolly_cushion_a", "PL_scurvygrass_a", "PL_thrift_seed_a"], .42),
              wet=line(["PL_marigold_a", "PL_cottongrass_a", "PL_marigold_b", "PL_cottongrass_b"], .5), moor=patches(["PL_heather_flower_1m_a", "PL_heather_flower_1m_b"]), bog=patches(["PL_bog_1m_a", "PL_bog_1m_b"]),
              crow=patches(["PL_crowberry_1m_a", "PL_crowberry_1m_b"]), woolly=patches(["PL_woolly_moss_1m_a", "PL_woolly_moss_1m_b"]))
SCENES.update(fescue=patches(["PL_fescue_long_1m_a", "PL_fescue_long_1m_b"]), sedge=patches(["PL_sedge_wet_1m_a", "PL_sedge_wet_1m_b"]))


def group(names, gap, ground=("PL_turf_short_1m_a", "PL_turf_short_1m_b"), h=2.0, sky=True, rows=5, zoom=1.0):
    """Tall things in a row, seen from a person's eye."""
    def f(rng):
        n = len(names)
        for i, nm in enumerate(names):
            put(nm, (i - (n - 1) / 2) * gap, 0, 0)
        w = n * gap
        D = w * 1.05 / zoom
        for i in range(-int(w / 2) - 3, int(w / 2) + 3):
            for j in range(-int(D) - 1, rows):
                put(ground[rng.integers(len(ground))], i, j, -.004)
        x0 = -(n - 1) / 2 * gap
        return {"line": ((0, -D, 1.6), (0, 0, h * .46), 40), "one": ((x0 + .2, -h * 1.55, 1.5), (x0, 0, h * .52), 40), "two": ((x0 + gap, -h * 1.55, 1.5), (x0 + gap, 0, h * .52), 40), "near": ((x0 + .3, -h * .55, 1.45), (x0 + .1, 0, h * .62), 50)}
    return f


def slab(names, gap, col=(.055, .056, .058), rough=.55, tilt=0):
    """Small shore pieces and lichens on plain wet rock."""
    def f(rng):
        import bmesh
        me = bpy.data.meshes.new("rock"); bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=60, y_segments=60, size=4); bm.to_mesh(me); bm.free()
        m = bpy.data.materials.new("rock"); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
        nz = m.node_tree.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 30; nz.inputs["Detail"].default_value = 10
        bp = m.node_tree.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = .004
        m.node_tree.links.new(nz.outputs[0], bp.inputs["Height"]); m.node_tree.links.new(bp.outputs[0], b.inputs["Normal"])
        me.materials.append(m); o = bpy.data.objects.new("rock", me); bpy.context.scene.collection.objects.link(o)
        n = len(names)
        for i, nm in enumerate(names):
            put(nm, (i - (n - 1) / 2) * gap - (.4 if 'kelp' in nm else 0), 0, .001)
        w = n * gap
        x0 = -(n - 1) / 2 * gap
        return {"line": ((0, -w * .75, w * .62), (0, 0, 0), 40), "near": ((x0 + gap / 2, -gap * 1.1, gap * .9), (x0 + gap / 2, 0, 0), 40), "far": ((-x0 - gap / 2, -gap * 1.1, gap * .9), (-x0 - gap / 2, 0, 0), 40)}
    return f


SCENES.update(
    birch=group(["PL_birch_a", "PL_birch_b", "PL_birch_c"], 5.5, h=5.5), rowan=group(["PL_rowan_a", "PL_rowan_b", "PL_rowan_c"], 5, h=5), pine=group(["PL_pine_wind_a", "PL_pine_wind_b", "PL_pine_wind_c"], 7, h=8),
    spruce=group(["PL_spruce_wind_a", "PL_spruce_wind_b", "PL_spruce_wind_c"], 6, h=9), dead=group(["PL_snag_a", "PL_snag_b", "PL_driftwood_a", "PL_driftwood_c"], 3.2, h=4),
    shrub=group(["PL_willow_dwarf_a", "PL_juniper_a", "PL_willow_dwarf_c", "PL_juniper_c"], 2, h=1), brack=group(["PL_bracken_green_a", "PL_bracken_autumn_a", "PL_bracken_green_c", "PL_bracken_dead_a"], 1.4, h=1), stand=group(["PL_bracken_green_a", "PL_bracken_green_c", "PL_bracken_green_b", "PL_bracken_green_a"], .45, h=1),
    angel=group(["PL_angelica_flower_a", "PL_angelica_seed_a", "PL_angelica_leaves_a", "PL_angelica_flower_b"], 1.3, h=1.4),
    kelp=slab(["PL_kelp_oarweed_a", "PL_kelp_sugar_a", "PL_bladderwrack_a", "PL_wrack_line_1m_a"], 1.2, rough=.6), lichen=slab(["PL_lichen_orange_a", "PL_lichen_grey_a", "PL_lichen_seaivory_a", "PL_lichen_crust_map_a", "PL_lichen_crust_pale_a", "PL_lichen_crust_orange_a"], .16, col=(.10, .10, .105), rough=.85))


# ------------------------------------------------------------------------------------------------ the five places of the brief
class Land:
    """A soft hillside to plant on: height, normal, a base sheet under the plants, and weighted scatter."""

    def __init__(self, seed=1, amp=1.0, tilt=(0, .03)):
        r = np.random.default_rng(seed)
        self.k = [(np.array([np.cos(a), np.sin(a)]) * f, p, amp * m) for a, f, p, m in zip(r.random(8) * 6.28, [.07, .11, .17, .26, .4, .6, .9, 1.3], r.random(8) * 6.28, [1.1, .55, .30, .16, .07, .035, .016, .010])]
        self.tilt = tilt
        self.z0 = 0.0
        self.z0 = self.h(0, 0)

    def h(self, x, y):
        return sum(m * np.sin(k[0] * x + k[1] * y + p) for k, p, m in self.k) + self.tilt[0] * x + self.tilt[1] * y - self.z0

    def n(self, x, y, e=.4):
        v = np.array([self.h(x - e, y) - self.h(x + e, y), self.h(x, y - e) - self.h(x, y + e), 2 * e])
        return v / np.linalg.norm(v)

    def sheet(self, R, slot, dark=1.0, res=160, uv=16.0, dz=-.03, box=None):
        bx = box or (-R, R, -R, R)
        X, Y = np.meshgrid(np.linspace(bx[0], bx[1], res), np.linspace(bx[2], bx[3], res), indexing="ij")
        me = bpy.data.meshes.new("land")
        i = np.arange(res * res).reshape(res, res)
        me.from_pydata(np.column_stack([X.ravel(), Y.ravel(), (self.h(X, Y) + dz).ravel()]).tolist(), [], np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4).tolist())
        me.shade_smooth()
        m = bpy.data.materials.new("land"); m.use_nodes = True
        nt = m.node_tree; b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = .95
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(V.PLANTS, "textures", slot + "_diff_2k.jpg"))
        c = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / uv,) * 3
        nt.links.new(c.outputs["Object"], mp.inputs[0]); nt.links.new(mp.outputs[0], t.inputs[0])
        # the picture twice, the second time turned by 37 degrees, mixed by a noise about 12 m wide: neither repeat shows (importer rule)
        t2 = nt.nodes.new("ShaderNodeTexImage"); t2.image = t.image
        mq = nt.nodes.new("ShaderNodeMapping"); mq.inputs["Scale"].default_value = (1 / uv,) * 3; mq.inputs["Rotation"].default_value = (0, 0, math.radians(37)); mq.inputs["Location"].default_value = (.31, .57, 0)
        nt.links.new(c.outputs["Object"], mq.inputs[0]); nt.links.new(mq.outputs[0], t2.inputs[0])
        n2 = nt.nodes.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = .09; n2.inputs["Detail"].default_value = 4; nt.links.new(c.outputs["Object"], n2.inputs["Vector"])
        st = nt.nodes.new("ShaderNodeMapRange"); st.inputs[1].default_value, st.inputs[2].default_value = .44, .56; nt.links.new(n2.outputs[0], st.inputs[0])
        tm = nt.nodes.new("ShaderNodeMix"); tm.data_type = "RGBA"; nt.links.new(st.outputs[0], tm.inputs[0]); nt.links.new(t.outputs[0], tm.inputs[6]); nt.links.new(t2.outputs[0], tm.inputs[7])
        k = nt.nodes.new("ShaderNodeMix"); k.data_type = "RGBA"; k.blend_type = "MULTIPLY"; k.inputs[0].default_value = 1; k.inputs[7].default_value = (dark, dark, dark, 1)
        # the same slow drift of tint as on the plants
        ge = nt.nodes.new("ShaderNodeNewGeometry"); nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = .16; nz.inputs["Detail"].default_value = 5
        mn = nt.nodes.new("ShaderNodeMath"); mn.operation = "MULTIPLY_ADD"; mn.inputs[1].default_value = V.MACRO; mn.inputs[2].default_value = .5 - V.MACRO / 2; mn.use_clamp = True
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs[6].default_value, mx.inputs[7].default_value = (.76, .80, .74, 1), (1.24, 1.20, 1.26, 1)
        m2 = nt.nodes.new("ShaderNodeMix"); m2.data_type = "RGBA"; m2.blend_type = "MULTIPLY"; m2.inputs[0].default_value = 1
        nt.links.new(ge.outputs["Position"], nz.inputs["Vector"]); nt.links.new(nz.outputs[0], mn.inputs[0]); nt.links.new(mn.outputs[0], mx.inputs[0])
        b.inputs["Specular IOR Level"].default_value = 0.15
        nt.links.new(tm.outputs[2], k.inputs[6]); nt.links.new(k.outputs[2], m2.inputs[6]); nt.links.new(mx.outputs[2], m2.inputs[7]); nt.links.new(m2.outputs[2], b.inputs["Base Color"])
        me.materials.append(m)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("land", me))

    def patch(self, name, x, y, size=1):
        c = size / 2
        n = self.n(x + c, y + c, c)
        q = Vector((0, 0, 1)).rotation_difference(Vector(n)).to_matrix()
        o = q @ Vector((-c, -c, 0)) + Vector((x + c, y + c, self.h(x + c, y + c)))
        put(name, *o, n=n)

    def stand(self, name, x, y, rng, s=(.85, 1.15), up=.7, yaw=None, dz=0.0):
        n = np.array(self.n(x, y)) * (1 - up) + np.array([0, 0, up])
        put(name, x, y, self.h(x, y) + dz, rng.normal(0, .35) if yaw is None else rng.random() * 6.28, rng.uniform(*s), n)


def tiles(land, rng, names, size, x0, x1, y0, y1, where=None, turn=1):
    """The rule for the 1 m and 2 m tiles: on their grid, any variant, any quarter turn."""
    for x in np.arange(x0, x1, size):
        for y in np.arange(y0, y1, size):
            c = size / 2
            if where is not None and not where(x + c, y + c):
                continue
            nm = names[rng.integers(len(names))]
            n = land.n(x + c, y + c, c)
            a = rng.integers(4) * math.pi / 2 * turn
            q = Vector((0, 0, 1)).rotation_difference(Vector(n)).to_matrix() @ Matrix.Rotation(a, 3, "Z")
            o = q @ Vector((-c, -c, 0)) + Vector((x + c, y + c, land.h(x + c, y + c)))
            put(nm, *o, yaw=a, n=n)


def cover(land, rng, names, D, x0, x1, y0, y1, where=None, step=.62, s=(.85, 1.2), turn=math.pi, jit=.24, dz=-.01):
    """The rule for the 4 m and 8 m patches: a triangular net with a step of 0.62 D, every point thrown up to 0.24 of a step aside, any turn, any size
    from 0.85 to 1.2 (combed long grass: a turn of at most 30 degrees). where(x, y) > 0 says how likely a patch stands there."""
    st = step * D
    for j, y in enumerate(np.arange(y0, y1, st * .866)):
        for x in np.arange(x0 + (j % 2) * st / 2, x1, st):
            a, b = x + rng.uniform(-jit, jit) * st, y + rng.uniform(-jit, jit) * st
            if where is not None and rng.random() > where(a, b):
                continue
            put(names[rng.integers(len(names))], a, b, land.h(a, b) + dz, rng.uniform(-turn, turn), rng.uniform(*s), land.n(a, b, D / 3))


GRID = {}


def noise2(x, y, s=1.0, k=0, octaves=4):
    """Fractal value noise, about -1..1; the biggest blob is some 3 / s metres wide. (Sums of sines draw diagonal bands from the air.)"""
    if k not in GRID:
        GRID[k] = np.random.default_rng(int(1000 + 97 * k)).random((64, 64))
    g, out, amp, tot = GRID[k], 0.0, 1.0, 0.0
    c, d = np.cos(.6 + k), np.sin(.6 + k)
    for o in range(octaves):
        u, v = (x * c - y * d) * s * .35 * 2 ** o + 31.7 + 9 * o, (x * d + y * c) * s * .35 * 2 ** o + 17.3 + 5 * o
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        a, b = u - i, v - j
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        q = lambda m, n: g[(i + m) % 64, (j + n) % 64]  # noqa: E731
        out = out + amp * ((q(0, 0) * (1 - a) + q(1, 0) * a) * (1 - b) + (q(0, 1) * (1 - a) + q(1, 1) * a) * b - .5)
        tot += amp; amp *= .55
    return out * 3.6 / tot


def layers(land, rng, kind, near=13, X=75, y0=-14, y1=130, cy=-5, one=None):
    """One plant cover from the camera outwards, as the manifest asks: 1 m tiles to about 13 m, 4 m patches from there to 48 m (they start inside the tiles'
    ragged border), 8 m patches from 38 m on, the far sheet underneath all of it. No band ends in a line: each border wanders by noise."""
    r = lambda x, y: np.hypot(x, y - cy) + 4 * noise2(x, y, .5, 21)  # noqa: E731
    nm, turn, quarter = KIND[kind]
    if near:
        tiles(land, rng, one or of(kind, 1), 1, -near - 4, near + 4, max(y0, cy - near - 4), cy + near + 4, lambda x, y: r(x, y) < near, quarter)
    f = lambda a, b: float(np.clip((b - a) / 5 + .5, 0, 1))  # noqa: E731
    cover(land, rng, of(kind, 4), 4, -min(X, 50), min(X, 50), y0, min(y1, 50), lambda x, y: f(near - 2.5, r(x, y)) * f(r(x, y), 46), turn=turn)
    cover(land, rng, of(kind, 8), 8, -X, X, y0, y1, lambda x, y: f(36, r(x, y)), turn=turn)


def scatter(land, rng, names, n, x0, x1, y0, y1, where=None, **k):
    for _ in range(n):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if where is None or rng.random() < where(x, y):
            land.stand(names[rng.integers(len(names))], x, y, rng, **k)


def border(land, rng, f, names, n, x0, x1, y0, y1, w=.16, lo=None, **k):
    """Plants set along the line f(x, y) = 0, where the square tiles of two kinds meet."""
    a = 0
    for _ in range(n * 60):
        if a >= n:
            break
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if (-w if lo is None else lo) < f(x, y) < w:
            a += 1
            land.stand(names[rng.integers(len(names))], x, y, rng, **k)


def drifts(land, rng, f, names, step, x0, x1, y0, y1, soft=.08, s=(.85, 1.15), dz=-.008, up=.1):
    """Ragged round pieces laid close over the base wherever f(x, y) > 0: how one kind of plant runs out into another without an edge."""
    for x in np.arange(x0, x1, step):
        for y in np.arange(y0, y1, step):
            a, b = x + rng.normal(0, .3 * step), y + rng.normal(0, .3 * step)
            if f(a, b) > rng.normal(0, soft):
                land.stand(names[rng.integers(len(names))], a, b, rng, s=s, up=up, dz=dz)


VIEWS = {"stand": ((0, -7.5, 1.65), (.3, 0, .35), 32), "low": ((.4, -5.2, .5), (.2, -1.5, .16), 35), "up40": ((0, -34, 40), (0, 1, 0), 40)}


def views(land, **over):
    v = {**VIEWS, **over}
    return {k: ((e[0], e[1], e[2] + (land.h(e[0], e[1]) if k != "up40" else 0)), (a[0], a[1], a[2] + land.h(a[0], a[1])), l) for k, (e, a, l) in v.items()}


SHORT = [("PL_turf_short_1m_a", 3), ("PL_turf_short_1m_b", 3), ("PL_turf_flower_1m_a", 1.3)]
SHORT2 = [("PL_turf_short_2m_a", 1), ("PL_turf_short_2m_b", 1)]


def rank(land, x, y):
    """Where the grass is left long: hollows and lee slopes keep it, sheep keep the knolls short; broken up at every scale from 0.5 to 15 m."""
    c = (land.h(x + 3, y) + land.h(x - 3, y) + land.h(x, y + 3) + land.h(x, y - 3)) / 4 - land.h(x, y)
    return .55 * noise2(x, y, .22, 1, 3) + .40 * noise2(x, y, .9, 4, 3) + .22 * noise2(x, y, 3.2, 8, 2) + np.clip(c * 5, -.5, .5)


def turf12(rng, air=0):
    land = Land(3, .8)
    land.sheet(150, "pl_far_turf", 1, dz=-.015, res=260)
    layers(land, rng, "turf", 0 if air else 13, one=[q[0] for q in SHORT for _ in range(int(q[1] * 2))])
    X, Y = (48, 60) if air else (30, 46)
    f = lambda x, y: float(rank(land, x, y)) - .30  # noqa: E731
    cover(land, rng, of("fescue", 4), 4, -X, X, -20 if air else -11, Y, lambda x, y: 2.5 * (f(x, y) - .22), step=.5, s=(.55, 1.1), turn=.5)
    drifts(land, rng, f, ["PL_fescue_drift_a", "PL_fescue_drift_b"], .85, -X, X, -20 if air else -11, Y, soft=.10, s=(.5, 1.15), up=.1)
    drifts(land, rng, lambda x, y: f(x, y) + .20 if f(x, y) < .15 else -1, ["PL_fescue_mid_drift_a", "PL_fescue_mid_drift_b"], .95, -X, X, -20 if air else -11, Y, soft=.12, s=(.45, 1.15))
    scatter(land, rng, ["PL_fescue_clump_a", "PL_fescue_clump_b", "PL_fescue_clump_c"], 2600 if air else 1500, -X, X, -11, Y, lambda x, y: float(np.clip(1.1 + 2.2 * f(x, y), .02, .8)), yaw=1, s=(.35, .95))
    scatter(land, rng, ["PL_tussock_dry_a", "PL_tussock_dry_b", "PL_tussock_dry_c"], 260, -X, X, -3, Y, lambda x, y: float(noise2(x, y, .35, 5) > .35), yaw=1, s=(.4, .95))
    scatter(land, rng, ["PL_rush_clump_a", "PL_rush_clump_b", "PL_rush_clump_c"], 420, -X, X, 2, Y, lambda x, y: float(noise2(x, y, .3, 9) > .55), yaw=1, s=(.5, 1))
    scatter(land, rng, ["PL_moss_cushion_a", "PL_moss_cushion_b", "PL_thrift_b"], 60, -12, 12, -7, 12, s=(.5, .9), dz=-.02)
    return views(land)


def moor12(rng, air=0):
    land = Land(5, 1.0)
    land.sheet(150, "pl_far_moor", 1, dz=-.015, res=260)
    fl = lambda x, y: float(noise2(x, y, .30, 2) + .35 * noise2(x, y, 1.6, 6) + .45)      # > 0: in flower  # noqa: E731
    fa = lambda x, y: float(noise2(x, y, .26, 13) + .3 * noise2(x, y, 1.4, 12) - .62)      # > 0: thin, stony, crowberry and grass  # noqa: E731
    if not air:
        r = lambda x, y: np.hypot(x, y + 5) + 4 * noise2(x, y, .5, 21)  # noqa: E731
        tiles(land, rng, of("heath", 1), 1, -16, 16, -14, 14, lambda x, y: r(x, y) < 13 and fl(x, y) <= 0)
        tiles(land, rng, of("moor", 1), 1, -16, 16, -14, 14, lambda x, y: r(x, y) < 13 and fl(x, y) > 0)
    g = lambda a, b: float(np.clip((b - a) / 5 + .5, 0, 1))  # noqa: E731
    d = (lambda x, y: 99) if air else (lambda x, y: np.hypot(x, y + 5) + 4 * noise2(x, y, .5, 21))
    m = 50 if air else 46
    q = lambda x, y: np.hypot(x, y - 6 if air else y + 5) + 4 * noise2(x, y, .5, 21)  # noqa: E731
    cover(land, rng, of("heath", 4), 4, -50, 50, -14 if not air else -40, 50, lambda x, y: g(10, d(x, y)) * g(q(x, y), m) * (fl(x, y) < .25))
    cover(land, rng, of("moor", 4), 4, -50, 50, -14 if not air else -40, 50, lambda x, y: g(10, d(x, y)) * g(q(x, y), m) * (fl(x, y) > -.05))
    cover(land, rng, of("moor", 8), 8, -80, 80, -40, 130, lambda x, y: g(36, q(x, y)) * (fl(x, y) > -.2)); cover(land, rng, of("heath", 8), 8, -80, 80, -40, 130, lambda x, y: g(36, q(x, y)) * (fl(x, y) < .15))
    if not air:
        drifts(land, rng, fl, ["PL_heather_flower_drift_a", "PL_heather_flower_drift_b"], 1.3, -16, 16, -11, 16, soft=.25, s=(.6, 1.1))
    drifts(land, rng, fa, ["PL_crowberry_drift_a", "PL_crowberry_drift_b"], .8, -29, 29, -11, 45, s=(.5, 1.1))
    drifts(land, rng, lambda x, y: float(noise2(x, y, .5, 17) - .75), ["PL_fescue_mid_drift_a", "PL_fescue_mid_drift_b", "PL_fescue_drift_b"], .8, -40, 40, -20, 45, s=(.4, 1.0), soft=.15)
    HB = ["PL_heather_flower_a", "PL_heather_flower_b", "PL_heather_flower_c", "PL_heather_green_a", "PL_heather_green_b"]
    scatter(land, rng, HB[:3], 260, -14, 14, -11, 14, lambda x, y: float(fl(x, y) > -.1), yaw=1, s=(.8, 1.25), dz=-.02)
    scatter(land, rng, HB[3:], 160, -14, 14, -11, 14, lambda x, y: float(fl(x, y) < 0), yaw=1, s=(.8, 1.25), dz=-.02)
    scatter(land, rng, ["PL_woolly_cushion_a", "PL_woolly_cushion_b", "PL_moss_cushion_b"], 260, -14, 14, -8, 14, lambda x, y: float(fa(x, y) > -.1), yaw=1, dz=-.02)
    scatter(land, rng, ["PL_tussock_dry_a", "PL_tussock_dry_c", "PL_fescue_clump_b"], 160, -40, 40, -4, 44, lambda x, y: float(noise2(x, y, .4, 19) > .2), yaw=1, s=(.4, .8))
    scatter(land, rng, ["PL_juniper_a", "PL_juniper_c"], 7, -16, 16, 3, 30, yaw=None)
    return views(land)


def bog12(rng, air=0):
    land = Land(8, .35, (0, .01))
    land.sheet(150, "pl_far_bog", 1, dz=-.015, res=260)
    wet = lambda x, y: float(noise2(x, y, .30, 3) + .30 * noise2(x, y, 1.5, 7))  # noqa: E731
    layers(land, rng, "bog", 0 if air else 13)
    X, Y = (48, 60) if air else (30, 46)
    y0 = -20 if air else -11
    cover(land, rng, of("sedge", 4), 4, -X, X, y0, Y, lambda x, y: 2.5 * (wet(x, y) - .45), step=.5, s=(.5, 1.0))
    drifts(land, rng, lambda x, y: wet(x, y) - .38, ["PL_sedge_drift_a", "PL_sedge_drift_b", "PL_sedge_drift_c"], .95, -X, X, y0, Y, soft=.14, s=(.45, 1.1))
    drifts(land, rng, lambda x, y: -.62 - wet(x, y), ["PL_heather_green_drift_a", "PL_heather_flower_drift_a", "PL_crowberry_drift_a"], .95, -X, X, y0, Y, soft=.12, s=(.45, 1.0))
    border(land, rng, lambda x, y: wet(x, y) + .58, ["PL_heather_green_a", "PL_heather_flower_b", "PL_heather_green_b", "PL_crowberry_drift_b"], 420, -28, 28, -11, 44, yaw=1, s=(.5, 1.0), dz=-.02)
    have = lambda *n: [q for q in n if os.path.exists(os.path.join(V.PLANTS, q + ".glb"))]  # noqa: E731
    # pools lie in the wettest places, in strings; hummocks stand about them
    pool = have("PL_bog_pool_a", "PL_bog_pool_b", "PL_bog_pool_c")
    at = []
    for _ in range(9000 if pool else 0):
        x, y = rng.uniform(-X, X), rng.uniform(-7 if not air else y0, Y)
        if wet(x, y) > .12 and noise2(x, y, .5, 15) > .25 and all(np.hypot(x - a, y - b) > 2.9 for a, b in at) and len(at) < (60 if air else 34):
            at.append((x, y)); land.stand(pool[rng.integers(len(pool))], x, y, rng, s=(.75, 1.25), yaw=1, up=.9)
    hum = have("PL_bog_hummock_a", "PL_bog_hummock_b", "PL_bog_hummock_c", "PL_bog_hummock_d")
    hum = hum[1:] * 3 + hum[:1]
    if hum:
        scatter(land, rng, hum, 5200 if air else 2600, -X, X, y0, Y, lambda x, y: float(np.clip(noise2(x, y, .9, 16) * 2.4 - .35, 0, 1)) * float(all(np.hypot(x - a, y - b) > .9 for a, b in at)), yaw=1, s=(.6, 1.3), dz=-.02)
    # the cotton stands in swarms, not evenly
    scatter(land, rng, ["PL_cottongrass_a", "PL_cottongrass_b"], 5200, -X, X, y0, Y, lambda x, y: float(np.clip(noise2(x, y, .6, 12) * 1.8 - .5, 0, 1)) * float(wet(x, y) > -.3), yaw=1)
    scatter(land, rng, ["PL_marigold_a", "PL_marigold_b"], 90, -14, 14, -7, 14, lambda x, y: float(wet(x, y) > .15 and noise2(x, y, .8, 6) > .2), yaw=1)
    scatter(land, rng, ["PL_rush_clump_a", "PL_rush_clump_b", "PL_rush_clump_c"], 400, -X, X, -2, Y, lambda x, y: float(wet(x, y) > .1 and noise2(x, y, .6, 18) > .1), yaw=1, s=(.5, 1))
    scatter(land, rng, ["PL_woolly_cushion_a", "PL_moss_cushion_a", "PL_moss_cushion_c"], 110, -14, 14, -8, 14, yaw=1, dz=-.02)
    return views(land)


def fly(place, s, h):
    """The dragon's view: the place seen from height h, looking down and ahead, and straight down."""
    def f(rng):
        place(rng, 1)
        return {"ahead": ((0, -h * .95, h), (0, h * .35, 0), 30), "down": ((0, 8, h), (0, 8.01, 0), 30)}
    return f


def wood(rng):
    land = Land(11, 1.0, (0, .07))
    land.sheet(90, "pl_far_turf", 1, dz=-.03)
    edge = lambda x, y: y - 3 - 1.8 * np.sin(x * .3 + .6) - 1.2 * noise2(x, y, .8, 12)     # > 0: under the trees  # noqa: E731
    layers(land, rng, "turf", 13, X=30, y1=44, one=[q[0] for q in SHORT for _ in range(int(q[1] * 2))])
    cover(land, rng, of("fescue", 4), 4, -28, 28, -4, 46, lambda x, y: 1.2 * edge(x, y), step=.52, s=(.6, 1.15), turn=.5)
    drifts(land, rng, lambda x, y: 1 - abs(edge(x, y)), ["PL_fescue_drift_a", "PL_fescue_drift_b"], .85, -26, 26, -6, 14, soft=.5, s=(.5, 1.15))
    drifts(land, rng, lambda x, y: .7 - abs(edge(x, y) + 1.2 + .8 * noise2(x, y, .7, 2)), ["PL_fescue_mid_drift_a", "PL_fescue_mid_drift_b"], .9, -26, 26, -7, 14, soft=.3, s=(.45, 1.15))
    pts = []
    for kinds, n, lo, hi, gap in ((["PL_birch_a", "PL_birch_b", "PL_birch_c", "PL_rowan_a", "PL_rowan_b"], 16, .5, 7, 2.6), (["PL_pine_wind_a", "PL_pine_wind_b", "PL_pine_wind_c", "PL_birch_c", "PL_spruce_wind_a", "PL_spruce_wind_c"], 34, 6, 34, 3.4)):
        for _ in range(4000):
            if n == 0:
                break
            x, y = rng.uniform(-24, 24), rng.uniform(1, 40)
            if lo < edge(x, y) < hi and all(np.hypot(x - a, y - b) > gap for a, b in pts):
                pts.append((x, y)); n -= 1
                land.stand(kinds[rng.integers(len(kinds))], x, y, rng, s=(.75, 1.15), up=1)
    land.stand("PL_snag_a", 5.2, 3.8, rng, up=1); land.stand("PL_snag_b", -8, 6.5, rng, up=1)
    fern = lambda x, y: noise2(x, y, .32, 4) - .05 + .1 * (edge(x, y) > 1) - 9 * (edge(x, y) < -1.4)  # noqa: E731
    cover(land, rng, ["PL_bracken_stand_a", "PL_bracken_stand_b", "PL_bracken_stand_c"], 1.6, -24, 24, -3, 28, lambda x, y: 9 * (fern(x, y) - .12), step=.60, s=(.75, 1.1), dz=-.02)
    scatter(land, rng, ["PL_bracken_green_a", "PL_bracken_green_b", "PL_bracken_green_c", "PL_bracken_green_b", "PL_bracken_autumn_b"], 2600, -24, 24, -4, 26, lambda x, y: float(-.12 < fern(x, y) < .16) * .6, yaw=1, s=(.55, 1.1))
    scatter(land, rng, ["PL_willow_dwarf_a", "PL_willow_dwarf_b", "PL_juniper_a"], 16, -18, 18, -1, 8, lambda x, y: float(-2.4 < edge(x, y) < 1), yaw=1)
    scatter(land, rng, ["PL_tussock_dry_a", "PL_fescue_clump_a", "PL_fescue_clump_b", "PL_heather_green_a", "PL_heather_flower_b"], 330, -24, 24, -5, 24, lambda x, y: float(edge(x, y) > -3), yaw=1, s=(.6, 1))
    scatter(land, rng, ["PL_angelica_flower_a", "PL_angelica_flower_b", "PL_angelica_leaves_a"], 26, -9, 9, -1, 6, lambda x, y: float(-.7 < edge(x, y) < .8), yaw=1, s=(.8, 1.1))
    return views(land, stand=((-1.0, -9.5, 1.65), (.2, 0, 2.0), 28), low=((1.2, -3.6, .5), (.2, 2, 1.0), 28), up40=((0, -40, 40), (0, 6, 0), 40))


def cliff(rng):
    """The lip of a sea cliff: scanned rock (Poly Haven, stand-in for the game's cliffs) with the kit growing on it."""
    land = Land(14, .5, (-.10, .02))
    land.sheet(0, "pl_far_turf", dz=-.02, box=(-60, -.55, -40, 70))
    rock = []
    for i in [q / 2 for q in range(-8, 16)]:         # a second row stands half a scan along and a little back: no gaps under the lip
        back = i % 1 > 0
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(S.ROOT, "Data/Downloads/Models/cliffs/mountainside/mountainside_2k.gltf"))
        new = [o for o in bpy.data.objects if o not in before]
        for o in new:
            if o.parent is None:
                y = i * 6.4
                o.matrix_world = Matrix.Translation((.45 + .35 * np.sin(i * 2.1) - .55 * back, y, land.h(0, y) - 9.75 + .15 * np.sin(i * 1.7) + .3 * back)) @ Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Diagonal((-1 if int(i // 1) % 2 else 1, 1, 1, 1)) @ o.matrix_world
        rock += [o for o in new if o.type == "MESH"]
        # the scan has no back: whatever of it stands above the turf is pressed under the sward
        bpy.context.view_layer.update()
        for o in new:
            if o.type == "MESH":
                m = np.array(o.matrix_world); n = len(o.data.vertices); q = np.empty(n * 3, "f4"); o.data.vertices.foreach_get("co", q)
                w = q.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
                top = land.h(np.minimum(w[:, 0], 0), w[:, 1]) - .10 - .9 * np.clip(-.9 - w[:, 0], 0, 1)
                w[:, 2] = np.where(w[:, 2] > top - .3, top - .3 * np.exp(-np.clip(w[:, 2] - top + .3, 0, 9) / .3), w[:, 2])
                q = (w - m[:3, 3]) @ np.linalg.inv(m[:3, :3]).T
                o.data.vertices.foreach_set("co", q.astype("f4").ravel()); o.data.update()
    bpy.context.view_layer.update()
    lip = lambda y: .35 * np.sin(y * .8) + .22 * np.sin(y * 2.1 + 1)  # noqa: E731
    # RULE: a square tile never ends in the open. The last whole tile stops 1.3 m short of the lip; from there round turf drifts with feathered rims run out to it.
    turf = [q[0] for q in SHORT for _ in range(int(q[1] * 2))]
    room = lambda x, y: min(lip(y + d) for d in (-.7, 0, .7)) - x      # metres to the lip  # noqa: E731
    tiles(land, rng, turf, 1, -26, 0, -24, 44, lambda x, y: room(x, y) > 1.6)
    for _ in range(3600):
        x, y = rng.uniform(-3.2, .4), rng.uniform(-24, 44)
        if .42 < room(x, y) < 2.4:
            land.stand("PL_turf_drift_" + "abc"[rng.integers(3)], x, y, rng, yaw=1, up=.05, s=(.55, 1.0) if room(x, y) > .8 else (.35, .55), dz=-.010 + .006 * rng.random())
    drifts(land, rng, lambda x, y: (noise2(x, y, .5, 1) + .4 * (x > -1.8) - .30) if room(x, y) > .45 else -9, ["PL_fescue_drift_a", "PL_fescue_drift_b", "PL_fescue_mid_drift_a", "PL_fescue_mid_drift_b"], .85, -20, .2, -24, 43, soft=.12, s=(.4, 1.05))
    for j in np.arange(-24, 44, .92):
        x = lip(j + .5) - .10
        put("PL_fescue_edge_1m_" + "abc"[rng.integers(3)], x, j, land.h(x - .3, j) + .0, rng.normal(0, .12), 1.12)
    for _ in range(700):
        y = rng.uniform(-23, 43); x = lip(y) - abs(rng.normal(0, .9)) + .05
        land.stand(["PL_thrift_a", "PL_thrift_b", "PL_thrift_c", "PL_thrift_a", "PL_scurvygrass_a", "PL_scurvygrass_b", "PL_moss_cushion_a", "PL_thrift_seed_a"][rng.integers(8)], x, y, rng, s=(.7, 1.25), yaw=1, dz=-.015)
    # the earth under the sward: a ragged bank of peat between turf and rock
    v = np.linspace(-26, 44, 900); w = np.linspace(0, 1, 14); W, Y = np.meshgrid(w, v, indexing="ij")
    X = lip(Y) - .12 - .30 * np.sin(W * 3.1) + .5 * W ** 2 - .35 * W + .10 * noise2(Y, W * 3, 2.6, 5) + .04 * noise2(Y, W * 9, 9, 2)
    me = bpy.data.meshes.new("bank"); i = np.arange(W.size).reshape(W.shape)
    me.from_pydata(np.column_stack([X.ravel(), Y.ravel(), (land.h(X, Y) - .03 - (.55 + .25 * noise2(Y, Y * 0, 1.7, 3)) * W).ravel()]).tolist(), [], np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4).tolist())
    me.shade_smooth()
    m = bpy.data.materials.new("bank"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = .95; b.inputs["Specular IOR Level"].default_value = .2
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(V.PLANTS, "textures", "pl_bogfloor_diff_2k.jpg")); t.projection = "BOX"; t.projection_blend = .3
    c = nt.nodes.new("ShaderNodeTexCoord"); nt.links.new(c.outputs["Object"], t.inputs[0]); nt.links.new(t.outputs[0], b.inputs["Base Color"])
    me.materials.append(m); bpy.context.scene.collection.objects.link(bpy.data.objects.new("bank", me))
    # a few closed stones of the cliff kit break through the sward
    for nm, x, y, d, k, a in (("angular_b", -1.3, -.6, .20, 1.0, .4), ("angular_a", -.75, .7, .12, .7, 2.0), ("sea_b", -1.7, 3.6, .22, 1.0, 1.1), ("sea_a", -1.3, 7.2, .1, 1.0, 3.0), ("sea_b", -2.4, 13, .3, 1.2, 5.0), ("sea_b", -1.0, 20, .2, 1.4, 4.0)):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(S.ROOT, f"Data/Photoreal/Cliffs/boulder_{nm}.glb"))
        for o in [o for o in bpy.data.objects if o not in before and o.parent is None]:
            o.matrix_world = Matrix.Translation((x, y, land.h(x, y) - d)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Scale(k, 4) @ o.matrix_world
    bpy.context.view_layer.update()
    # ledges: whatever the ray finds
    dg = bpy.context.evaluated_depsgraph_get()
    n = 0
    for _ in range(20000):
        y, z = rng.uniform(-23, 40), rng.uniform(-9.5, 0)
        o = Vector((9, y, z + 3.5)); d = Vector((-1, rng.normal(0, .15), -.45)).normalized()
        ok, p, nr, _i, ob, _m = bpy.context.scene.ray_cast(dg, o, d)
        if not ok or ob not in rock or p.z > land.h(0, p.y) - .15:
            continue
        g = noise2(p.y, p.z * 2, .9, 3)
        if nr.z > .62 and g > -.35:
            nm = ["PL_thrift_a", "PL_thrift_b", "PL_scurvygrass_a", "PL_scurvygrass_b", "PL_fescue_clump_a", "PL_fescue_clump_c", "PL_fescue_clump_b", "PL_moss_cushion_c", "PL_thrift_c"][rng.integers(9)]
            put(nm, p.x, p.y, p.z - .02, rng.random() * 6.28, rng.uniform(.6, 1.05), (nr.x * .4, nr.y * .4, 1))
        elif nr.z > -.1 and rng.random() < .30:
            nm = ["PL_lichen_seaivory_a", "PL_lichen_seaivory_b", "PL_lichen_seaivory_c", "PL_lichen_crust_pale_a", "PL_lichen_crust_pale_b", "PL_lichen_crust_grey_a", "PL_lichen_crust_pale_a", "PL_lichen_crust_orange_a", "PL_lichen_orange_b", "PL_lichen_grey_a", "PL_lichen_grey_b"][rng.integers(11)]
            put(nm, *(p + nr * .003), rng.random() * 6.28, rng.uniform(.5, 1.5), nr)
        n += 1
    # the sea
    me = bpy.data.meshes.new("sea"); me.from_pydata([(-900, -900, -9.4), (1500, -900, -9.4), (1500, 1500, -9.4), (-900, 1500, -9.4)], [], [(0, 1, 2, 3)])
    m = bpy.data.materials.new("sea"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (.010, .025, .030, 1); b.inputs["Roughness"].default_value = .12
    nz = m.node_tree.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = .35; nz.inputs["Detail"].default_value = 8
    tc = m.node_tree.nodes.new("ShaderNodeTexCoord"); bp = m.node_tree.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = .5
    m.node_tree.links.new(tc.outputs["Object"], nz.inputs["Vector"]); m.node_tree.links.new(nz.outputs[0], bp.inputs["Height"]); m.node_tree.links.new(bp.outputs[0], b.inputs["Normal"])
    me.materials.append(m); bpy.context.scene.collection.objects.link(bpy.data.objects.new("sea", me))
    h = land.h
    return {"stand": ((-2.2, -6.0, h(-2.2, -6) + 1.65), (1.0, 1.5, h(0, 1.5) - .9), 30), "low": ((-.9, -3.0, h(-.9, -3) + .5), (.1, .3, h(0, .3) - .05), 35), "face": ((7.5, -5, -1.2), (.5, 2.5, -2.4), 35), "up40": ((22, -24, 34), (-1, 5, -2), 40)}


# name, how far a patch may be turned, may a tile be turned by quarters (grass may not: it is combed one way, and turned tiles show as a chessboard under a low sun)
KIND = {"turf": ("PL_turf_short", math.pi, 0), "fescue": ("PL_fescue_long", .5, 0), "moor": ("PL_heather_flower", math.pi, 1), "heath": ("PL_heather_green", math.pi, 1), "bog": ("PL_bog", math.pi, 1), "sedge": ("PL_sedge_wet", math.pi, 0)}


def of(kind, size):
    p = KIND[kind][0] + f"_{size}m_"
    return sorted(f[:-4] for f in os.listdir(V.PLANTS) if f.startswith(p) and f.endswith(".glb"))


def air(kind, band):
    """One band alone on 60 x 60 m, straight down from 40 m: the test for the grid (airfft.py)."""
    def f(rng):
        land = Land(3, 0, (0, 0)); land.sheet(40, "pl_far_" + kind, 1, dz=-.015)
        if band in (1, 2):
            tiles(land, rng, of(kind, band), band, -32, 32, -20, 20, turn=KIND[kind][2])
        elif band:
            cover(land, rng, of(kind, band), band, -34, 34, -22, 22, turn=KIND[kind][1])
        return {"dn": ((0, 0, 40), (0, .001, 0), 24), "ob": ((0, -30, 30), (0, 0, 0), 62)}
    return f


def match(kind):
    """Five fields side by side, 12 x 24 m each: 1 m tiles, 2 m tiles, 4 m patches, 8 m patches, far sheet. All must be one colour."""
    def f(rng):
        land = Land(3, 0, (0, 0)); land.sheet(40, "pl_far_" + kind, 1, dz=-.015)
        tiles(land, rng, of(kind, 1), 1, -30, -18, -12, 12, turn=KIND[kind][2]); tiles(land, rng, of(kind, 2), 2, -18, -6, -12, 12, turn=KIND[kind][2])
        cover(land, rng, of(kind, 4), 4, -4.5, 5, -12, 12, turn=KIND[kind][1]); cover(land, rng, of(kind, 8), 8, 9, 16, -10, 12, turn=KIND[kind][1])
        return {"m": ((0, -.01, 60), (0, 0, 0), 34), "g": ((0, -46, 46), (0, 0, 0), 34), "l": ((0, -62, 17), (0, 0, 0), 34)}
    return f


SCENES.update({f"air_{k}_{b}": air(k, b) for k in KIND for b in (0, 1, 2, 4, 8)})
SCENES.update({"match_" + k: match(k) for k in KIND})
for _k, _p in (("turf", turf12), ("moor", moor12), ("bog", bog12)):
    SCENES.update({f"{_k}_fly{_h}": fly(_p, 0, _h) for _h in (20, 40, 80)})
SCENES.update(turf12=turf12, moor12=moor12, bog12=bog12, wood=wood, cliff=cliff)
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("scene"); ap.add_argument("--shots"); ap.add_argument("--res", default="960x540"); ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--light", default="overcast"); ap.add_argument("--out", help="prefix"); ap.add_argument("--turn", type=float); ap.add_argument("--ev", type=float, default=.8, help="exposure, as a photographer would set it for grass")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    for name in a.scene.split(","):
        try:
            V.MACRO = 0 if name.startswith(("match_", "air_")) else MACRO
            S.reset(); LIB.clear(); V.TRANS.clear(); S.cycles(tuple(map(int, a.res.split("x"))), a.samples)
            bpy.context.scene.cycles.transparent_max_bounces = 48
            sh = SCENES[name](np.random.default_rng(7))
            out = (a.out or os.path.join(S.ROOT, "Data/Photoreal/_review/plants/scene_")) + name
            for l in a.light.split(","):
                S.world(l, a.turn)
                bpy.context.scene.view_settings.exposure += a.ev
                if name.startswith(("match_", "air_")):      # for measuring: plain linear light
                    bpy.context.scene.view_settings.view_transform = "Standard"; bpy.context.scene.view_settings.look = "None"; bpy.context.scene.view_settings.exposure = -1
                for k, v in sh.items():
                    if not a.shots or k in a.shots.split(","):
                        shoot(f"{out}_{l}_{k}.png", *v)
        except Exception as e:  # noqa: BLE001  one bad scene must not cost the others their slot
            print("[scene] FAILED", name, repr(e), flush=True)

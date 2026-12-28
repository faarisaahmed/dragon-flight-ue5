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

    def sheet(self, R, slot, dark=1.0, res=160, uv=2.0, dz=-.03, box=None):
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
        k = nt.nodes.new("ShaderNodeMix"); k.data_type = "RGBA"; k.blend_type = "MULTIPLY"; k.inputs[0].default_value = 1; k.inputs[7].default_value = (dark, dark, dark, 1)
        # the same slow drift of tint as on the plants
        ge = nt.nodes.new("ShaderNodeNewGeometry"); nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = .16; nz.inputs["Detail"].default_value = 5
        mn = nt.nodes.new("ShaderNodeMath"); mn.operation = "MULTIPLY_ADD"; mn.inputs[1].default_value = V.MACRO; mn.inputs[2].default_value = .5 - V.MACRO / 2; mn.use_clamp = True
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs[6].default_value, mx.inputs[7].default_value = (.76, .80, .74, 1), (1.24, 1.20, 1.26, 1)
        m2 = nt.nodes.new("ShaderNodeMix"); m2.data_type = "RGBA"; m2.blend_type = "MULTIPLY"; m2.inputs[0].default_value = 1
        nt.links.new(ge.outputs["Position"], nz.inputs["Vector"]); nt.links.new(nz.outputs[0], mn.inputs[0]); nt.links.new(mn.outputs[0], mx.inputs[0])
        b.inputs["Specular IOR Level"].default_value = 0.15
        nt.links.new(t.outputs[0], k.inputs[6]); nt.links.new(k.outputs[2], m2.inputs[6]); nt.links.new(mx.outputs[2], m2.inputs[7]); nt.links.new(m2.outputs[2], b.inputs["Base Color"])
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


def field(land, rng, near, far, x0, x1, y0, y1, split=14, pick=None):
    """Near ground in 1 m tiles, the rest in 2 m tiles. near/far: [(name, weight)], or pick(x, y) -> such a list."""
    for i in range(x0, x1, 2):
        for j in range(y0, y1, 2):
            close = np.hypot(i + 1, j + 1 + 4) < split
            for a, b, sz in ([(0, 0, 1), (1, 0, 1), (0, 1, 1), (1, 1, 1)] if close else [(0, 0, 2)]):
                l = near if close else far
                if pick:
                    l = pick(i + a + .5, j + b + .5, close) or l
                w = np.array([q[1] for q in l], float)
                land.patch(l[rng.choice(len(l), p=w / w.sum())][0], i + a, j + b, sz)


def noise2(x, y, s=1.0, k=0):
    return (np.sin(x * 1.1 * s + 1.3 + k) * np.cos(y * .9 * s + .4 * k) + .5 * np.sin(x * 2.3 * s - y * 1.7 * s + k * 2) + .25 * np.cos(x * 4.1 * s + y * 3.7 * s + k)) / 1.75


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


def drifts(land, rng, f, names, step, x0, x1, y0, y1, soft=.08, s=(.85, 1.15), dz=-.008):
    """Ragged round pieces laid close over the base wherever f(x, y) > 0: how one kind of plant runs out into another without an edge."""
    for x in np.arange(x0, x1, step):
        for y in np.arange(y0, y1, step):
            a, b = x + rng.normal(0, .3 * step), y + rng.normal(0, .3 * step)
            if f(a, b) > rng.normal(0, soft):
                land.stand(names[rng.integers(len(names))], a, b, rng, s=s, up=.1, dz=dz)


VIEWS = {"stand": ((0, -7.5, 1.65), (.3, 0, .35), 32), "low": ((.4, -5.2, .5), (.2, -1.5, .16), 35), "up40": ((0, -34, 40), (0, 1, 0), 40)}


def views(land, **over):
    v = {**VIEWS, **over}
    return {k: ((e[0], e[1], e[2] + (land.h(e[0], e[1]) if k != "up40" else 0)), (a[0], a[1], a[2] + land.h(a[0], a[1])), l) for k, (e, a, l) in v.items()}


SHORT = [("PL_turf_short_1m_a", 3), ("PL_turf_short_1m_b", 3), ("PL_turf_flower_1m_a", 1.3)]
SHORT2 = [("PL_turf_short_2m_a", 1), ("PL_turf_short_2m_b", 1)]


def turf12(rng):
    land = Land(3, .8)
    land.sheet(70, "pl_far_turf", 1, uv=8, dz=-.015)
    f = lambda x, y: noise2(x, y, .30, 1) - .42  # noqa: E731
    field(land, rng, SHORT, SHORT2, -30, 30, -12, 46)
    # long fescue in drifts: ragged round pieces laid close where the sheep do not go
    for x in np.arange(-29, 29, .95):
        for y in np.arange(-11, 45, .95):
            a, b = x + rng.normal(0, .28), y + rng.normal(0, .28)
            if -.16 + rng.normal(0, .05) < f(a, b) < .10:
                land.stand("PL_fescue_mid_drift_" + "ab"[rng.integers(2)], a, b, rng, s=(.85, 1.15), up=.1, dz=-.008)
            if f(a, b) > rng.normal(0, .07):
                land.stand("PL_fescue_drift_" + "aab"[rng.integers(3)], a, b, rng, s=(.85, 1.15), up=.1, dz=-.008)
    border(land, rng, f, ["PL_fescue_clump_a", "PL_fescue_clump_b", "PL_fescue_clump_c", "PL_fescue_drift_b"], 420, -28, 28, -11, 44, lo=-.35, w=.1, s=(.45, 1.0), yaw=1)
    scatter(land, rng, ["PL_tussock_dry_a", "PL_tussock_dry_b", "PL_tussock_dry_c"], 240, -28, 28, -3, 44, lambda x, y: float(noise2(x, y, .22, 5) > .35), yaw=1, s=(.5, .95))
    scatter(land, rng, ["PL_rush_clump_a", "PL_rush_clump_b", "PL_rush_clump_c"], 160, -28, 28, 2, 44, lambda x, y: float(noise2(x, y, .2, 9) > .5), yaw=1, s=(.6, 1))
    scatter(land, rng, ["PL_moss_cushion_a", "PL_moss_cushion_b", "PL_thrift_b"], 60, -12, 12, -7, 12, s=(.5, .9), dz=-.02)
    return views(land)


def moor12(rng):
    land = Land(5, 1.0)
    land.sheet(70, "pl_far_heath", 1, uv=8, dz=-.015)
    fa, fb = (lambda x, y: noise2(x, y, .35, 2) + .30), (lambda x, y: noise2(x, y, .28, 7) - .30)      # < 0 open ground; > 0 heather out of flower
    fl = lambda x, y: min(fa(x, y), -fb(x, y))  # noqa: E731
    # one unbroken bed of heather not in flower; what flowers stands on it in drifts, so no square tile of flowers ever ends
    field(land, rng, [("PL_heather_green_1m_a", 1), ("PL_heather_green_1m_b", 1)], [("PL_heather_green_2m_a", 1), ("PL_heather_green_2m_b", 1)], -30, 30, -12, 46, split=11)
    drifts(land, rng, lambda x, y: -.12 - fa(x, y), ["PL_crowberry_drift_a", "PL_crowberry_drift_b"], .8, -29, 29, -11, 45)
    drifts(land, rng, fl, ["PL_heather_flower_drift_a", "PL_heather_flower_drift_b"], 1.0, -29, 29, -11, 45, soft=.16)
    HB = ["PL_heather_flower_a", "PL_heather_flower_b", "PL_heather_flower_c", "PL_heather_green_a", "PL_heather_green_b"]
    border(land, rng, fa, HB, 420, -28, 28, -11, 44, lo=-.25, w=.05, yaw=1, s=(.6, 1.1), dz=-.02)
    scatter(land, rng, HB[:3], 260, -14, 14, -11, 14, lambda x, y: float(fl(x, y) > -.1), yaw=1, s=(.8, 1.25), dz=-.02)
    scatter(land, rng, HB[3:], 160, -14, 14, -11, 14, lambda x, y: float(fl(x, y) < 0), yaw=1, s=(.8, 1.25), dz=-.02)
    scatter(land, rng, ["PL_woolly_cushion_a", "PL_woolly_cushion_b", "PL_moss_cushion_b"], 260, -14, 14, -8, 14, lambda x, y: float(fa(x, y) < .1), yaw=1, dz=-.02)
    scatter(land, rng, ["PL_tussock_dry_a", "PL_tussock_dry_c", "PL_fescue_clump_b"], 120, -28, 28, -4, 44, yaw=1, s=(.4, .8))
    scatter(land, rng, ["PL_juniper_a", "PL_juniper_c"], 7, -16, 16, 3, 30, yaw=None)
    return views(land)


def bog12(rng):
    land = Land(8, .35, (0, .01))
    land.sheet(70, "pl_far_bog", 1, uv=8, dz=-.015)
    wet = lambda x, y: noise2(x, y, .30, 3)  # noqa: E731
    field(land, rng, [("PL_bog_1m_a", 1), ("PL_bog_1m_b", 1), ("PL_bog_1m_c", 1), ("PL_bog_1m_d", 1)], [("PL_bog_2m_a", 1), ("PL_bog_2m_b", 1)], -30, 30, -12, 46)
    drifts(land, rng, lambda x, y: wet(x, y) - .28, ["PL_sedge_drift_a"], .82, -29, 29, -11, 45)
    drifts(land, rng, lambda x, y: -.40 - wet(x, y), ["PL_heather_green_drift_a", "PL_heather_flower_drift_a", "PL_crowberry_drift_a"], .95, -29, 29, -11, 45)
    border(land, rng, lambda x, y: wet(x, y) + .40, ["PL_heather_green_a", "PL_heather_flower_b", "PL_heather_green_b", "PL_crowberry_drift_b"], 420, -28, 28, -11, 44, yaw=1, s=(.6, 1.1), dz=-.02)
    # the cotton stands in swarms, not evenly
    scatter(land, rng, ["PL_cottongrass_a", "PL_cottongrass_b"], 5200, -29, 29, -11, 45, lambda x, y: float(np.clip(noise2(x, y, .55, 12) * 1.6 - .1, 0, 1)) * float(wet(x, y) > -.3), yaw=1)
    scatter(land, rng, ["PL_marigold_a", "PL_marigold_b"], 90, -14, 14, -7, 14, lambda x, y: float(wet(x, y) > .15 and noise2(x, y, .8, 6) > .2), yaw=1)
    scatter(land, rng, ["PL_rush_clump_a", "PL_rush_clump_b", "PL_rush_clump_c"], 170, -28, 28, -2, 44, lambda x, y: float(wet(x, y) > .1), yaw=1, s=(.6, 1))
    scatter(land, rng, ["PL_woolly_cushion_a", "PL_moss_cushion_a", "PL_moss_cushion_c"], 160, -14, 14, -8, 14, yaw=1, dz=-.02)
    return views(land)


def wood(rng):
    land = Land(11, 1.0, (0, .07))
    land.sheet(90, "pl_far_fescue", 1, uv=8, dz=-.07)
    edge = lambda x, y: y - 3 - 1.8 * np.sin(x * .3 + .6)     # > 0: under the trees  # noqa: E731
    pick = lambda x, y, c: None if edge(x, y) < 1.5 else ([("PL_fescue_long_1m_a", 1), ("PL_fescue_long_1m_b", 1)] if c else [("PL_fescue_long_2m_a", 1)])  # noqa: E731
    field(land, rng, SHORT, SHORT2, -28, 28, -12, 44, pick=pick)
    border(land, rng, lambda x, y: edge(x, y) - 1, ["PL_fescue_drift_a", "PL_fescue_drift_b", "PL_fescue_clump_a", "PL_fescue_clump_c"], 330, -26, 26, -6, 14, lo=-1.8, w=1.4, up=.1, dz=-.008)
    drifts(land, rng, lambda x, y: .5 - abs(edge(x, y) + 1.4 + .8 * noise2(x, y, .7, 2)), ["PL_fescue_mid_drift_a", "PL_fescue_mid_drift_b"], .85, -26, 26, -6, 14, soft=.2)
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
    scatter(land, rng, ["PL_bracken_green_a", "PL_bracken_green_b", "PL_bracken_green_c", "PL_bracken_green_a", "PL_bracken_green_c", "PL_bracken_green_a", "PL_bracken_autumn_b"], 2600, -24, 24, -2, 26, lambda x, y: float(np.clip(noise2(x, y, .3, 4) * 3 + .1, 0, 1)) * float(-1.6 < edge(x, y)), yaw=1, s=(.7, 1.15))
    scatter(land, rng, ["PL_willow_dwarf_a", "PL_willow_dwarf_b", "PL_juniper_a"], 16, -18, 18, -1, 8, lambda x, y: float(-2.4 < edge(x, y) < 1), yaw=1)
    scatter(land, rng, ["PL_tussock_dry_a", "PL_fescue_clump_a", "PL_fescue_clump_b", "PL_heather_green_a", "PL_heather_flower_b"], 330, -24, 24, -5, 24, lambda x, y: float(edge(x, y) > -3), yaw=1, s=(.6, 1))
    scatter(land, rng, ["PL_angelica_flower_a", "PL_angelica_flower_b", "PL_angelica_leaves_a"], 26, -9, 9, -1, 6, lambda x, y: float(-.7 < edge(x, y) < .8), yaw=1, s=(.8, 1.1))
    return views(land, stand=((-1.0, -9.5, 1.65), (.2, 0, 2.0), 28), low=((1.2, -3.6, .5), (.2, 2, 1.0), 28), up40=((0, -40, 40), (0, 6, 0), 40))


def cliff(rng):
    """The lip of a sea cliff: scanned rock (Poly Haven, stand-in for the game's cliffs) with the kit growing on it."""
    land = Land(14, .5, (-.10, .02))
    land.sheet(0, "pl_far_turf", uv=8, dz=-.02, box=(-60, -.35, -40, 70))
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
    for j in range(-24, 44):
        for i in range(-26, 0):
            if i + 1 < lip(j + .5) + .15:
                land.patch(["PL_turf_short_1m_a", "PL_turf_short_1m_b", "PL_turf_flower_1m_a"][rng.integers(3)], i, j)
    for _ in range(1100):
        x, y = rng.uniform(-20, .1), rng.uniform(-24, 43)
        if noise2(x, y, .4, 1) + .5 * (x > -1.6) > .35 and x < lip(y) - .5:
            land.stand("PL_fescue_drift_" + "ab"[rng.integers(2)], x, y, rng, up=.1, dz=-.008)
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
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(V.PLANTS, "textures", "pl_peat_diff_2k.jpg")); t.projection = "BOX"; t.projection_blend = .3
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


def match(kind):
    """Left the 1 m patches, middle the 2 m patches, right the far texture: all three must be one colour from 40 m."""
    near, mid = {"turf": (SHORT, "PL_turf_short_2m_"), "fescue": ([("PL_fescue_long_1m_a", 1), ("PL_fescue_long_1m_b", 1)], "PL_fescue_long_2m_"), "moor": ([("PL_heather_flower_1m_a", 1), ("PL_heather_flower_1m_b", 1)], "PL_heather_flower_2m_"),
                 "heath": ([("PL_heather_green_1m_a", 1), ("PL_heather_green_1m_b", 1)], "PL_heather_green_2m_"), "bog": ([("PL_bog_1m_a", 1), ("PL_bog_1m_b", 1)], "PL_bog_2m_"), "sedge": ([("PL_sedge_wet_1m_a", 1), ("PL_sedge_wet_1m_b", 1)], "PL_sedge_wet_2m_")}[kind]

    def f(rng):
        land = Land(3, 0, (0, 0)); land.sheet(40, "pl_far_" + kind, 1, uv=8, dz=0)
        for i in range(-12, -4):
            for j in range(-6, 6):
                land.patch(near[rng.integers(len(near))][0], i, j)
        for i in range(-4, 4, 2):
            for j in range(-6, 6, 2):
                land.patch(mid + "a", i, j, 2)
        return {"m": ((0, -34, 40), (0, 0, 0), 62), "g": ((0, -42, 11), (0, 0, 0), 62)}
    return f


SCENES.update({"match_" + k: match(k) for k in ("turf", "fescue", "moor", "heath", "bog", "sedge")})
SCENES.update(turf12=turf12, moor12=moor12, bog12=bog12, wood=wood, cliff=cliff)
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("scene"); ap.add_argument("--shots"); ap.add_argument("--res", default="960x540"); ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--light", default="overcast"); ap.add_argument("--out", help="prefix"); ap.add_argument("--turn", type=float); ap.add_argument("--ev", type=float, default=.8, help="exposure, as a photographer would set it for grass")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    for name in a.scene.split(","):
        try:
            S.reset(); LIB.clear(); V.TRANS.clear(); S.cycles(tuple(map(int, a.res.split("x"))), a.samples)
            bpy.context.scene.cycles.transparent_max_bounces = 48
            sh = SCENES[name](np.random.default_rng(7))
            out = (a.out or os.path.join(S.ROOT, "Data/Photoreal/_review/plants/scene_")) + name
            for l in a.light.split(","):
                S.world(l, a.turn)
                bpy.context.scene.view_settings.exposure += a.ev
                if name.startswith("match_"):      # for measuring: plain linear light
                    bpy.context.scene.view_settings.view_transform = "Standard"; bpy.context.scene.view_settings.look = "None"; bpy.context.scene.view_settings.exposure = -1
                for k, v in sh.items():
                    if not a.shots or k in a.shots.split(","):
                        shoot(f"{out}_{l}_{k}.png", *v)
        except Exception as e:  # noqa: BLE001  one bad scene must not cost the others their slot
            print("[scene] FAILED", name, repr(e), flush=True)

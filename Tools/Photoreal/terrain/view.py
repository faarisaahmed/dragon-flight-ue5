"""Render the land from where a player flies or stands.  bl.py view.py -- out.png --cam x,z,height,heading(deg, 0 = north, 90 = east),pitch
    [--agl] height above the ground  [--plants metres] the exported plants round the camera  [--pieces metres]  [--houses metres] the buildings of World.json  [--fov 60] [--light sun|low|overcast] [--res 1600x900] [--samples 64]
Everything in the picture is a file that ships: height map, masks and lines (Data/Photoreal/World), ground textures, rock kit, water meshes, field stones, plants. The ground is
one mesh, about two pixels a step, displaced by lowland.py's recipe as the landscape material does it in the game.  Blender X = east, Y = north."""
import argparse
import gc
import json
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import studio as S  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx  # noqa: E402
import rockmat  # noqa: E402

ROOT = S.ROOT
GR = os.path.join(ROOT, "Data", "Photoreal", "Ground")


HAZE = dict(col=(0.5, 0.55, 0.62, 1), d=24000.0)


def hazed(t, m, b):
    """aerial perspective in the shader itself, so skylines stay clean"""
    out = [q for q in m.node_tree.nodes if q.type == "OUTPUT_MATERIAL"][0]
    e = t.new("ShaderNodeEmission"); e.inputs[0].default_value = HAZE["col"]
    mx = t.new("ShaderNodeMixShader")
    cam = t.new("ShaderNodeLightPath").outputs["Is Camera Ray"]
    f = t.math("SUBTRACT", 1.0, t.math("EXPONENT", t.math("MULTIPLY", t.new("ShaderNodeCameraData").outputs["View Distance"], -1.0 / HAZE["d"])))
    t.link(t.math("MULTIPLY", f, cam), mx.inputs[0]); t.link(b.outputs[0], mx.inputs[1]); t.link(e.outputs[0], mx.inputs[2])
    t.link(mx.outputs[0], out.inputs[0])


def ndblur(a, k=5):
    for ax in (0, 1):
        a = sum(np.roll(a, i, ax) for i in range(-k, k + 1)) / (2 * k + 1)
    return a


class NT:
    def __init__(s, m):
        s.t = m.node_tree
        s.n = 0

    def new(s, kind, **k):
        o = s.t.nodes.new(kind)
        for a, b in k.items():
            setattr(o, a, b)
        s.n += 1
        return o

    def link(s, a, b):
        s.t.links.new(a, b)

    def math(s, op, a, b=None, c=None, clamp=False):
        o = s.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                o.inputs[i].default_value = v
            else:
                s.link(v, o.inputs[i])
        return o.outputs[0]

    def vec(s, op, a, b=None, scale=None):
        o = s.new("ShaderNodeVectorMath", operation=op)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (tuple, list)):
                o.inputs[i].default_value = v
            else:
                s.link(v, o.inputs[i])
        if scale is not None:
            if isinstance(scale, (int, float)):
                o.inputs["Scale"].default_value = scale
            else:
                s.link(scale, o.inputs["Scale"])
        return o.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else 0]

    def img(s, path, vec, data=False, box=False, interp="Linear"):
        o = s.new("ShaderNodeTexImage")
        o.image = path if not isinstance(path, str) else bpy.data.images.load(path, check_existing=True)
        if data:
            o.image.colorspace_settings.name = "Non-Color"
        o.interpolation = interp
        if box:
            o.projection, o.projection_blend = "BOX", 0.3
        s.link(vec, o.inputs["Vector"])
        return o.outputs["Color"]

    def scaled(s, v, tile, rot=0.0, off=(0, 0, 0)):
        o = s.new("ShaderNodeMapping")
        o.inputs["Scale"].default_value = (1 / tile,) * 3
        o.inputs["Rotation"].default_value = (0, 0, rot)
        o.inputs["Location"].default_value = off
        s.link(v, o.inputs["Vector"])
        return o.outputs[0]

    def mix(s, f, a, b, kind="RGBA", blend="MIX"):
        o = s.new("ShaderNodeMix", data_type=kind)
        if kind == "RGBA":
            o.blend_type = blend
            I = [i for i in o.inputs if i.type == "RGBA"]
            out = [i for i in o.outputs if i.type == "RGBA"][0]
        else:
            I = [i for i in o.inputs if i.type == "VALUE" and i.name in "AB"]
            out = [i for i in o.outputs if i.type == "VALUE"][0]
        if isinstance(f, (int, float)):
            o.inputs[0].default_value = f
        else:
            s.link(f, o.inputs[0])
        for i, v in zip(I, (a, b)):
            if isinstance(v, (int, float, tuple)):
                i.default_value = v
            else:
                s.link(v, i)
        return out

    def ramp(s, v, lo, hi):
        o = s.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        o.inputs["From Min"].default_value, o.inputs["From Max"].default_value = lo, hi
        s.link(v, o.inputs["Value"])
        return o.outputs[0]


def land_material(name, lean=0.0):
    """the rock (rockmat.py) over the ground (lowland.py), both by world position alone; attribute `bn` is the normal of the bare height map, so that small relief does not turn into rock
    lean: for the sod on the cliff pieces (slot M_CliffTurf): its normal is bent up by this much before the slope is read, since sod hangs over the edge of a ledge and stays grass"""
    import fx
    import lowland
    m = bpy.data.materials.new(name)
    m.use_nodes = True; m.use_fake_user = True
    t = NT(m)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.05                                                     # plants hide the gloss of their leaves from each other: more than this greys the land against the sun
    geo = t.new("ShaderNodeNewGeometry"); pos = geo.outputs["Position"]
    bn = t.new("ShaderNodeAttribute"); bn.attribute_name = "bn"
    N = t.vec("NORMALIZE", t.mix(bn.outputs["Alpha"], geo.outputs["Normal"], bn.outputs["Vector"]))
    if lean:
        N = t.vec("NORMALIZE", t.vec("ADD", geo.outputs["Normal"], (0.0, 0.0, lean)))
    c = fx.Nodes(t, bpy)
    s = t.new("ShaderNodeSeparateXYZ"); t.link(pos, s.inputs[0]); x, y, z = (fx.X(c, q) for q in s.outputs)
    sn = t.new("ShaderNodeSeparateXYZ"); t.link(N, sn.inputs[0]); nz = c.max(fx.X(c, sn.outputs[2]), .05)
    slope = c.sqrt(c.max(1. - nz * nz, 0.)) / nz
    dist = fx.X(c, t.new("ShaderNodeCameraData").outputs["View Distance"])
    lit = t.new("ShaderNodeAttribute"); lit.attribute_name = "litter"

    def seen():
        """a fresh copy of the place seen from its side, short-lived in the shader's stack (grass/stack_test.py)"""
        g = t.new("ShaderNodeNewGeometry"); q = t.new("ShaderNodeSeparateXYZ"); t.link(g.outputs["Position"], q.inputs[0]); a = t.new("ShaderNodeAttribute"); a.attribute_name = "bn"
        return lowland.sides(t, c, *(fx.X(c, o) for o in q.outputs), g.outputs["True Normal"] if lean else t.vec("NORMALIZE", t.mix(a.outputs["Alpha"], g.outputs["Normal"], a.outputs["Vector"])))
    G = lowland.low(c, x, y, z, slope, dist, litter=fx.X(c, lit.outputs["Fac"]), uv=seen)
    t.link(G["color"].v, b.inputs["Base Color"]); t.link(G["rough"].v, b.inputs["Roughness"])
    bp = t.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 1.0
    c.put(bp.inputs["Strength"], c.ramp(dist, 90., 400.)); t.link(G["bump"].v, bp.inputs["Height"])
    bend = c.col(G["nx"], G["ny"], 0.0) * mix_far(c, dist)
    t.link(t.vec("NORMALIZE", t.vec("ADD", bp.outputs["Normal"], bend.v)), b.inputs["Normal"])
    wet = lowland.maps(c, x, y)["wet"].v
    MASK, RK = rockmat.rock(t, pos, None, bpy, "mask", normal=N)["mask"], rockmat.rock(t, pos, wet, bpy, normal=N)
    rb = t.new("ShaderNodeBsdfPrincipled"); rb.inputs["Specular IOR Level"].default_value = 0.35              # two surfaces, one mask (a lerp of the attributes in the game)
    t.link(RK["color"], rb.inputs["Base Color"]); t.link(RK["rough"], rb.inputs["Roughness"])
    t.link(t.vec("NORMALIZE", t.vec("ADD", geo.outputs["Normal"], RK["bend"])), rb.inputs["Normal"])
    MASK = (fx.X(c, MASK) * (1. - G["thin"] * .8)).v
    both = t.new("ShaderNodeMixShader"); t.link(MASK, both.inputs[0]); t.link(b.outputs[0], both.inputs[1]); t.link(rb.outputs[0], both.inputs[2])
    hazed(t, m, both)
    print("land material:", t.n, "nodes")
    return m


def sharp(x, z, lim):
    """the maps that say where things are (cover, lines, coast) keep their full size round the camera whatever the texture limit of the render is: a piece of lim x lim texels of each goes to fx.WINDOW"""
    import lowland
    fx.WINDOW.clear()
    for f in ("Cover_A_4096.png", "Cover_B_4096.png", "Lines_8192.png", "Coast_8192.png"):
        p = os.path.join(lowland.WD, f); a = fx.load(p); h, w = a.shape[:2]
        if w <= lim:
            continue
        i, j = (int(np.clip(round((q / 45000 + .5) * n) - lim // 2, 0, n - lim)) for q, n in ((x, w), (-z, h)))          # j counts from the south edge, as Blender does
        q = a[::-1][j:j + lim, i:i + lim].astype("f4") / 255.; px = np.ones((lim, lim, 4), "f4"); px[..., :3] = q[..., :3]; px[..., 3] = q[..., 3] if q.shape[2] > 3 else 1
        im = bpy.data.images.new("near_" + f[:-4], lim, lim, alpha=True); im.colorspace_settings.name = "Non-Color"; im.alpha_mode = "CHANNEL_PACKED"; im.pixels.foreach_set(px.ravel()); im.update(); im.pack()
        fx.WINDOW[p] = (im, i / w, j / h, lim / w, lim / h); del a


def mix_far(c, dist):
    return 1.0


class Land:
    """the height map with the recipe's relief on it (lowland.low as numpy): heights anywhere, and a mesh fine enough for one camera"""
    def __init__(s, path, x, z, r):
        import common as C
        H = C.read_r16(path); n = H.shape[0]; s.cell = C.S / (n - 1); s.H4 = H[::max(1, (n - 1) // 2032), ::max(1, (n - 1) // 2032)].copy(); s.farcell = C.S / (s.H4.shape[0] - 1)
        k = int(r / s.cell); j, i = (int(np.clip(round((q + C.S / 2) / s.cell) - k, 0, n - 2 * k - 1)) for q in (z, x))
        s.h = H[j:j + 2 * k + 1, i:i + 2 * k + 1].copy(); s.x0, s.z0 = i * s.cell - C.S / 2, j * s.cell - C.S / 2
        s.e = (s.h.shape[0] - 1) * s.cell
        g = np.pad(s.h, 1, mode="edge")
        for ax in (0, 1):
            g = .2 * np.roll(g, 1, ax) + .6 * g + .2 * np.roll(g, -1, ax)
        g = g[1:-1, 1:-1]; gz, gx = np.gradient(g, s.cell); s.gx, s.gz = gx.astype("f4"), gz.astype("f4")

    def at(s, a, x, z):
        u, v = np.clip((np.asarray(x) - s.x0) / s.cell, 0, a.shape[1] - 1.001), np.clip((np.asarray(z) - s.z0) / s.cell, 0, a.shape[0] - 1.001)
        i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
        return ((a[j, i] * (1 - u) + a[j, i + 1] * u) * (1 - v) + (a[j + 1, i] * (1 - u) + a[j + 1, i + 1] * u) * v).astype("f4")

    def base(s, x, z):
        """as the landscape draws it, its facets rounded off where the ground is not steep"""
        lin = s.at(s.h, x, z); n = s.h.shape[0]
        u, v = np.clip((x - s.x0) / s.cell, 1, n - 2.001), np.clip((z - s.z0) / s.cell, 1, n - 2.001); i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
        w = lambda q: ((1 - q) ** 3 / 6, (3 * q ** 3 - 6 * q ** 2 + 4) / 6, (-3 * q ** 3 + 3 * q ** 2 + 3 * q + 1) / 6, q ** 3 / 6)  # noqa: E731
        wu, wv = w(u), w(v); cub = np.zeros(u.shape, "f8")
        for a in range(4):
            for b in range(4):
                cub += wv[a] * wu[b] * s.h[np.minimum(j + a - 1, n - 1), np.minimum(i + b - 1, n - 1)]
        k = np.clip((np.hypot(s.at(s.gx, x, z), s.at(s.gz, x, z)) - .7) / .4, 0, 1)
        return (cub + (lin - cub) * k).astype("f4")

    def relief(s, x, z, dist):
        import fx
        import lowland
        c = fx.Arrays(); x, z = np.broadcast_arrays(np.asarray(x, "f8"), np.asarray(z, "f8")); sh = x.shape; x, z, dist = x.ravel(), z.ravel(), np.broadcast_to(dist, sh).ravel()
        out = np.empty(x.size, "f4"); b = s.base(x, z); sl = np.hypot(s.at(s.gx, x, z), s.at(s.gz, x, z))
        for k in range(0, x.size, 400000):
            q = slice(k, k + 400000)
            L = lowland.low(c, fx.X(c, x[q]), fx.X(c, -z[q]), fx.X(c, b[q]), fx.X(c, sl[q]), fx.X(c, dist[q]), surface=False)
            out[q] = L["height"].v * np.clip((1.15 - sl[q]) / .3, 0, 1) * np.clip(1 - (dist[q] - 700) / 900, 0, 1)
        return out.reshape(sh), b.reshape(sh)

    def height(s, x, z):
        r, b = s.relief(x, z, np.zeros(np.shape(x))); return r + b

    def mesh(s, cam, eye, fov, mat, fine=.0026):
        """a fan of rings from the camera outwards, about two pixels a step"""
        x, z, head = cam[0], cam[1], math.radians(cam[3]); up = max(eye - float(s.at(s.h, [x], [z])[0]), 1.2)
        R, r = [], .5
        while r < s.e * .49:
            R.append(r); d = math.hypot(r, up); r += fine * d * min(d / up, 2.6)
        R = np.array(R); half = math.radians(min(fov / 2 + 9, 80)); A = np.arange(-half, half + fine, fine)
        rr, aa = np.meshgrid(R, A + head, indexing="ij")
        X, Z = x + rr * np.sin(aa), z - rr * np.cos(aa)
        rel, b = s.relief(X, Z, np.hypot(rr, up))
        o = plain("fan", np.stack([X, -Z, b + rel], -1), s, X, Z); o.data.materials.append(mat)
        # the rest of the land, for its shadows and what shows behind the edges of the fan
        n = s.h.shape[0]; g = np.arange(n) * s.cell; gx, gz = np.meshgrid(s.x0 + g, s.z0 + g)
        a = (np.arctan2(gx - x, -(gz - z)) - head + math.pi) % (2 * math.pi) - math.pi; inside = (np.abs(a) < half - .02) & (np.hypot(gx - x, gz - z) < R[-1] - 8) & (np.hypot(gx - x, gz - z) > 14)
        o2 = plain("near", np.stack([gx, -gz, s.h - 1.2 - 4.0 * (np.hypot(gx - x, gz - z) < 160)], -1), s, gx, gz, drop=inside); o2.data.materials.append(mat)
        f = s.farcell; m = s.H4.shape[0]; g = np.arange(m) * f - 22500; gx, gz = np.meshgrid(g, g)
        inside = (gx > s.x0 + f) & (gx < s.x0 + s.e - f) & (gz > s.z0 + f) & (gz < s.z0 + s.e - f)
        o3 = plain("far", np.stack([gx, -gz, s.H4 - 1.0], -1), None, gx, gz, drop=inside | (s.H4 < -30)); o3.data.materials.append(mat)
        print("ground:", len(o.data.vertices), "points in the fan", flush=True)
        return [o, o2, o3]


def plain(name, P, land, X, Z, drop=None):
    nj, ni = P.shape[:2]
    a = (np.arange(nj - 1)[:, None] * ni + np.arange(ni - 1)[None]).ravel()
    q = np.stack([a, a + ni, a + ni + 1, a + 1], 1)
    c = P.reshape(-1, 3); w = np.cross(c[q[len(q) // 2, 1]] - c[q[len(q) // 2, 0]], c[q[len(q) // 2, 3]] - c[q[len(q) // 2, 0]])[2]
    if w < 0:
        q = q[:, ::-1]
    if drop is not None:
        q = q[~(drop[:-1, :-1] & drop[1:, 1:] & drop[1:, :-1] & drop[:-1, 1:]).ravel()]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(c)); me.vertices.foreach_set("co", c.astype("f4").ravel())
    me.loops.add(len(q) * 4); me.loops.foreach_set("vertex_index", q.ravel().astype("i4"))
    me.polygons.add(len(q)); me.polygons.foreach_set("loop_start", np.arange(len(q), dtype="i4") * 4); me.polygons.foreach_set("use_smooth", np.ones(len(q), bool))
    if land is not None:
        n = np.stack([-land.at(land.gx, X, Z), land.at(land.gz, X, Z), np.ones(X.shape, "f4")], -1).reshape(-1, 3)
    else:
        gz, gx = np.gradient(P[..., 2], abs(float(X[0, 1] - X[0, 0]))); n = np.stack([-gx, gz, np.ones_like(gx)], -1).reshape(-1, 3)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    me.attributes.new("bn", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", n.astype("f4").ravel())
    me.update()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    return o


def sea(H4, foam=True):
    bpy.ops.mesh.primitive_plane_add(size=160000, location=(0, 0, 0))
    o = bpy.context.object
    m = bpy.data.materials.new("sea")
    m.use_nodes = True
    t = NT(m)
    b = m.node_tree.nodes["Principled BSDF"]
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]
    b.inputs["Base Color"].default_value = (0.010, 0.021, 0.025, 1)
    b.inputs["Roughness"].default_value = 0.12
    b.inputs["IOR"].default_value = 1.33
    h = None
    for wl, amp, det, rot in ((55, 1.0, 3, 0.5), (13, 0.30, 4, 0.9), (2.7, 0.07, 3, 0.2)):
        n = t.new("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = det
        mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / wl, 0.38 / wl, 1 / wl); mp.inputs["Rotation"].default_value = (0, 0, rot)
        t.link(pos, mp.inputs[0]); t.link(mp.outputs[0], n.inputs["Vector"])
        v = t.math("MULTIPLY", n.outputs[0], amp)
        h = v if h is None else t.math("ADD", h, v)
    bp = t.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.8; bp.inputs["Distance"].default_value = 1.6
    t.link(h, bp.inputs["Height"]); t.link(bp.outputs[0], b.inputs["Normal"])
    # surf along the shore: distance to the land, broken by noise
    from mathutils import kdtree  # noqa: F401
    n = H4.shape[0]
    land = H4 > 0
    d = np.where(land, 0, 1e9).astype("f4")
    for _ in range(5):                                            # a cheap distance in cells (22 m)
        p = np.pad(d, 1, constant_values=1e9)
        d = np.minimum.reduce([d, p[:-2, 1:-1] + 1, p[2:, 1:-1] + 1, p[1:-1, :-2] + 1, p[1:-1, 2:] + 1])
    f = ndblur(ndblur(np.clip(1 - np.minimum(d, 9) / 3.2, 0, 1), 1), 1) * 0.9
    im = bpy.data.images.new("foam", n, n, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    px = np.ones((n, n, 4), "f4"); px[..., :3] = f[::-1, :, None]
    im.pixels.foreach_set(px.ravel())
    uv = t.new("ShaderNodeMapping"); uv.inputs["Scale"].default_value = (1 / 45000,) * 3; uv.inputs["Location"].default_value = (0.5, 0.5, 0)
    t.link(pos, uv.inputs[0])
    ti = t.new("ShaderNodeTexImage"); ti.image = im; ti.interpolation = "Cubic"; ti.extension = "EXTEND"; t.link(uv.outputs[0], ti.inputs[0])
    nz = t.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1 / 16.0; nz.inputs["Detail"].default_value = 9; nz.inputs["Roughness"].default_value = 0.68; t.link(pos, nz.inputs["Vector"])
    fo = t.ramp(t.math("ADD", t.math("MULTIPLY", ti.outputs[0], 0.62), t.math("MULTIPLY", nz.outputs[0], 0.95)), 0.86, 1.12)
    t.link(t.mix(fo, (0.010, 0.021, 0.025, 1), (0.62, 0.66, 0.67, 1)), b.inputs["Base Color"])
    t.link(t.math("ADD", 0.12, t.math("MULTIPLY", fo, 0.6)), b.inputs["Roughness"])
    hazed(t, m, b)
    o.data.materials.append(m)


FAR = {"pieces": 7000.0}                              # metres round the view centre where cliff pieces are drawn (--pieces)


def blocks(path, cam, turf, L, reach=2600.0, eye=None):
    """the pieces of cliff_placements.json near the camera (kitlite.py's light copies of the exported kit) and the field stones
    FULL=80 in the environment: pieces whose middle is within 80 m of the camera are the exported .glb files themselves"""
    full = float(os.environ.get("FULL", 0))
    from mathutils import Matrix
    lite = os.path.join(S.ROOT, "Data", "Photoreal", "_cache", "terrain", "kitlite")
    near = lambda p, r: math.hypot(p["x"] - cam[0], p["z"] - cam[1]) < r  # noqa: E731
    P = [p for p in json.load(open(path))["placements"] if near(p, reach if p["piece"].startswith("boulder") else FAR["pieces"])]
    st = path.replace("cliff_placements", "stone_placements").replace("place_test", "stone_test").replace("place_v", "stone_v")
    if os.path.exists(st):
        q = json.load(open(st))
        P += [dict(piece=q["pieces"][r[5]], x=r[0], z=r[1], base=r[2], yaw=r[3], scale=r[4], sink=0.3 * r[4]) for r in q["rows"] if math.hypot(r[0] - cam[0], r[1] - cam[1]) < 1700]
    for st in (os.path.join(os.path.dirname(path), q + "_placements.json") for q in ("field", "bed")):                      # walls, boulders, the stones of the streams: they stand on the ground with its small relief
        if not os.path.exists(st):
            continue
        q = json.load(open(st)); R = np.array(q["rows"], float); e = eye or cam; d = np.hypot(R[:, 0] - e[0], R[:, 1] - e[1]); R = R[(d < 2200) & (R[:, 4] * 2.5 > d * .0008)]
        P += [dict(piece=q["pieces"][int(r[5])], x=r[0], z=r[1], base=r[2], yaw=r[3], scale=r[4], sink=0.0, soft=1) for r in R]
        print("field stones:", len(R))
    soft = [k for k, p in enumerate(P) if p["piece"].startswith("boulder") and (p.get("soft") or not p["piece"].startswith("boulder_sea")) and math.hypot(p["x"] - (eye or cam)[0], p["z"] - (eye or cam)[1]) < 900]
    if soft:
        x, z = (np.array([P[k][q] for k in soft]) for q in "xz"); rel, _ = L.relief(x, z, np.hypot(x - (eye or cam)[0], z - (eye or cam)[1]))
        for k, v in zip(soft, rel):
            P[k]["base"] += float(v)
    base, missing, one = {}, {}, {}
    turf = bpy.data.materials.get("sod") or land_material("sod", 1.6)
    for p in P:
        k = p["piece"]; away = math.hypot(p["x"] - (eye or cam)[0], p["z"] - (eye or cam)[1]); whole = away < full or k.startswith("crust") and (away < 350 or not os.path.exists(os.path.join(lite, k + ".blend"))); k = k + "|glb" if whole else k
        if k not in base:
            f = os.path.join(S.ROOT, "Data", "Photoreal", "Cliffs", k[:-4] + ".glb") if whole else os.path.join(lite, k + ".blend")
            if not os.path.exists(f):
                missing[k] = missing.get(k, 0) + 1
                continue
            if whole:
                was = set(bpy.data.objects); mats, pics = set(bpy.data.materials), set(bpy.data.images); bpy.ops.import_scene.gltf(filepath=f); got = [q for q in bpy.data.objects if q not in was]
            else:
                with bpy.data.libraries.load(f) as (src, dst):
                    dst.objects = src.objects
                got = dst.objects
            o = max((q for q in got if q and q.type == "MESH"), key=lambda q: len(q.data.polygons))
            base[k] = (o.data, o.matrix_world.copy())
            if whole:
                print("exported file", k[:-4], len(o.data.polygons), "triangles", flush=True)
                for q in got:
                    for c_ in list(q.users_collection):
                        c_.objects.unlink(q)
            for i, m_ in enumerate(o.data.materials):                               # the turf on the pieces is the land's own ground, by world position
                if m_ and m_.name.startswith("M_CliffTurf"):
                    o.data.materials[i] = turf
            for i, m_ in enumerate(o.data.materials):                               # one set of the kit's materials for all pieces, or their textures fill the memory
                if m_ and m_ != turf:
                    o.data.materials[i] = one.setdefault(m_.name.split(".")[0], m_)
            for m_ in o.data.materials:
                if m_ == turf:
                    continue
                b_ = m_ and next((q for q in m_.node_tree.nodes if q.type == "BSDF_PRINCIPLED"), None)
                if b_ and not m_.get("hz") and b_.inputs["Base Color"].links:                                    # the kit under the same tint as the land's rock
                    s_ = b_.inputs["Base Color"].links[0].from_socket; h_ = m_.node_tree.nodes.new("ShaderNodeVectorMath"); h_.operation = "SCALE"
                    h_.inputs["Scale"].default_value = rockmat.R["tint"]; m_.node_tree.links.new(s_, h_.inputs[0])
                    x_ = m_.node_tree.nodes.new("ShaderNodeVectorMath"); x_.operation = "MAXIMUM"; x_.inputs[1].default_value = (rockmat.R["floor"],) * 3
                    m_.node_tree.links.new(h_.outputs[0], x_.inputs[0]); m_.node_tree.links.new(x_.outputs[0], b_.inputs["Base Color"])
                if b_ and not m_.get("hz"):
                    m_["hz"] = 1; hazed(NT(m_), m_, b_)
            if whole:                                                               # what the importer leaves behind: a set of materials and pictures for every file
                for q in [q for q in set(bpy.data.materials) - mats if q.users == 0]:
                    bpy.data.materials.remove(q)
                for q in [q for q in set(bpy.data.images) - pics if q.users == 0]:
                    bpy.data.images.remove(q)
        me, mw = base[k]
        o = bpy.data.objects.new("b", me)
        o.matrix_world = (Matrix.Translation((p["x"], -p["z"], p["base"] - p["sink"])) @ Matrix.Rotation(math.radians(-p["yaw"]), 4, "Z") @ Matrix.Scale(p["scale"], 4)
                          @ Matrix.Diagonal((-1 if p.get("mirror") else 1, 1, 1, 1)) @ mw)
        bpy.context.scene.collection.objects.link(o)
    bpy.data.orphans_purge(do_recursive=True)
    print(len(P), "pieces; no light copy of", missing)


def houses(cam, r):
    """the plots of World.json within r metres, as the exported files of Data/Photoreal/Village stand in the game (`h` less `sink`)"""
    from mathutils import Matrix
    sys.path.insert(0, os.path.join(ROOT, "Tools", "Photoreal", "scenes")); import plots  # noqa: E401
    d = os.path.join(ROOT, "Data", "Photoreal", "Village"); W = json.load(open(os.path.join(plots.WORLD, "World.json")))["village"]; have, n = {}, 0
    for i, p in enumerate(W):
        v = [q for q in "abcd" if os.path.exists(os.path.join(d, f"{p['kind']}_{q}.glb"))]; k = p.get("mesh") or (f"{p['kind']}_{v[((i + 1) * 7919) % len(v)]}" if v else None); f = os.path.join(d, f"{k}.glb")
        if math.hypot(p["x"] - cam[0], p["z"] - cam[1]) > r or not k or not os.path.exists(f):
            continue
        if k not in have:
            was = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=f); have[k] = [(q.data, q.matrix_world.copy()) for q in bpy.data.objects if q not in was and q.type == "MESH" and "LOD" not in q.name.upper().replace("LOD0", "")]
            for q in [q for q in bpy.data.objects if q not in was]:
                bpy.data.objects.remove(q)
        for me, mw in have[k]:
            o = bpy.data.objects.new("house", me); bpy.context.scene.collection.objects.link(o); o.matrix_world = Matrix.Translation((p["x"], -p["z"], p["h"] - p.get("sink", plots.SINK))) @ Matrix.Rotation(p["yaw"] - math.pi / 2, 4, "Z") @ Matrix.Scale(p.get("s", 1.), 4) @ mw
        n += 1
    print("houses:", n, "of", len(have), "kinds", flush=True)


def waters(L, cam, reach=5200.0):
    """World/Water/*.glb as they ship: the streams in their beds, the falls; and the spray, which the game makes with particles (World.json falls[].path)"""
    d = os.path.join(os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World"), "Water"); c = 45000 / 8; got = {}
    for f in sorted(os.listdir(d)):
        if not f.endswith(".glb"):
            continue
        i, j = map(int, f[6:-4].split("_"))
        dx = max(i * c - 22500 - cam[0], cam[0] - (i + 1) * c + 22500, 0); dz = max(j * c - 22500 - cam[1], cam[1] - (j + 1) * c + 22500, 0)
        if math.hypot(dx, dz) > reach:
            continue
        was = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=os.path.join(d, f))
        for o in [q for q in bpy.data.objects if q not in was and q.type == "MESH"]:
            for s_ in o.material_slots:
                k = s_.material.name.split(".")[0]
                if k not in got:
                    got[k] = stream_material() if k == "M_Stream" else fall_material(s_.material)
                s_.material = got[k]
    print("water files:", len(got), "materials")
    spray(json.load(open(os.path.join(os.path.dirname(d), "World.json"))), cam, reach)


def stream_material():
    m = bpy.data.materials.new("stream"); m.use_nodes = True; t = NT(m); b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["IOR"].default_value = 1.33
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]
    a = t.new("ShaderNodeVertexColor"); s = t.new("ShaderNodeSeparateColor"); t.link(a.outputs[0], s.inputs[0])
    n = t.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1.7; n.inputs["Detail"].default_value = 7; n.inputs["Roughness"].default_value = 0.72; t.link(pos, n.inputs["Vector"])
    f = t.math("MULTIPLY", t.ramp(t.math("ADD", t.math("MULTIPLY", s.outputs[0], 0.58), n.outputs[0]), 0.66, 1.0), 0.85)
    t.link(t.mix(f, (0.017, 0.016, 0.010, 1), (0.62, 0.66, 0.67, 1)), b.inputs["Base Color"]); t.link(t.math("ADD", 0.05, t.math("MULTIPLY", f, 0.55)), b.inputs["Roughness"])
    r = t.new("ShaderNodeTexNoise"); r.inputs["Scale"].default_value = 1.1; r.inputs["Detail"].default_value = 4; t.link(pos, r.inputs["Vector"])
    bp = t.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.5; bp.inputs["Distance"].default_value = 0.10; t.link(t.math("ADD", r.outputs[0], t.math("MULTIPLY", f, 0.8)), bp.inputs["Height"]); t.link(bp.outputs[0], b.inputs["Normal"])
    hazed(t, m, b); return m


def fall_material(src):
    """T_Fall_alpha.png against COLOR_0.g: the thinner the sheet, the more of it is holes. Masked and dithered in the game, a soft edge here"""
    im = next(q.image for q in src.node_tree.nodes if q.type == "TEX_IMAGE")
    m = bpy.data.materials.new("fall"); m.use_nodes = True; t = NT(m); b = m.node_tree.nodes["Principled BSDF"]
    uv = t.new("ShaderNodeUVMap"); mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / 4.0, 1 / 16.0, 1); t.link(uv.outputs[0], mp.inputs[0])
    x = t.new("ShaderNodeTexImage"); x.image = im; im.alpha_mode = "CHANNEL_PACKED"; t.link(mp.outputs[0], x.inputs[0])
    a = t.new("ShaderNodeVertexColor"); s = t.new("ShaderNodeSeparateColor"); t.link(a.outputs[0], s.inputs[0])
    th = t.math("SUBTRACT", x.outputs["Alpha"], t.math("ADD", 0.22, t.math("MULTIPLY", s.outputs[1], 0.62)))
    b.inputs["Base Color"].default_value = (0.74, 0.78, 0.80, 1); b.inputs["Roughness"].default_value = 0.5
    t.link(t.math("MULTIPLY", t.ramp(th, -0.02, 0.20), 0.88), b.inputs["Alpha"]); hazed(t, m, b); return m


def spray(W, cam, reach):
    rng = np.random.default_rng(9); V, F, A = [], [], []
    for f in W["falls"]:
        d = math.hypot(f["x"] - cam[0], f["z"] - cam[1])
        if not f.get("path") or d > reach:
            continue
        p = np.array(f["path"], float); drop = p[0, 2] - p[-1, 2]; a = math.atan2(p[-1, 1] - cam[1], p[-1, 0] - cam[0]); rx, rz = -math.sin(a), math.cos(a)
        run = np.hypot(np.diff(p[:, 0]), np.diff(p[:, 1])) / np.maximum(-np.diff(p[:, 2]), .2)
        at = [(p[-1], 1.0)] * int(6 + drop / 8) + [(p[k + 1], .5) for k in np.nonzero(run > .6)[0]]
        for q, big in at:
            r = (1.2 + .5 * f["w"] + .035 * drop) * rng.uniform(.5, 1.4) * big; n = len(V); s = rng.uniform(0, 90)
            cx, cy, cz = q[0] + rng.normal(0, .5) * r + f["dx"] * 1.2, q[2] + r * rng.uniform(.0, .8), q[1] + rng.normal(0, .5) * r + f["dz"] * 1.2
            for du, dv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                V.append((cx + rx * du * r, -(cz + rz * du * r), cy + dv * r)); A.append((du, dv, s))
            F.append((n, n + 1, n + 2, n + 3))
    if not V:
        return
    me = bpy.data.meshes.new("spray"); me.from_pydata(V, [], F); me.update(); me.attributes.new("fuv", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", np.array(A, "f4").ravel())
    o = bpy.data.objects.new("spray", me); bpy.context.scene.collection.objects.link(o); o.visible_shadow = False
    m = bpy.data.materials.new("spray"); m.use_nodes = True; t = NT(m); b = m.node_tree.nodes["Principled BSDF"]
    a_ = t.new("ShaderNodeAttribute"); a_.attribute_name = "fuv"; sp = t.new("ShaderNodeSeparateXYZ"); t.link(a_.outputs["Vector"], sp.inputs[0])
    nz = t.new("ShaderNodeTexNoise"); nz.inputs["Detail"].default_value = 6; nz.inputs["Scale"].default_value = 1.6; t.link(a_.outputs["Vector"], nz.inputs["Vector"])
    r2 = t.math("ADD", t.math("MULTIPLY", sp.outputs[0], sp.outputs[0]), t.math("MULTIPLY", sp.outputs[1], sp.outputs[1]))
    b.inputs["Base Color"].default_value = (0.8, 0.83, 0.85, 1)
    t.link(t.math("MULTIPLY", t.math("MULTIPLY", t.math("SUBTRACT", 1.0, r2, clamp=True), t.ramp(nz.outputs[0], 0.35, 0.8)), 0.26), b.inputs["Alpha"]); hazed(t, m, b); me.materials.append(m)


# what a field of each plant looks like as a whole (linear), over the mean of its own albedo's place in the palette: measured by bands.py, tint 1
K = {k: tuple(v) for k, v in json.load(open(os.path.join(S.ROOT, "Tools", "Photoreal", "plants", "field_colour.json"))).items()} if os.path.exists(os.path.join(S.ROOT, "Tools", "Photoreal", "plants", "field_colour.json")) else {}
KIND = [("turf_flower", "turf"), ("turf", "turf"), ("fescue", "fescue"), ("heather_flower", "moor"), ("heather_green", "heath"), ("crowberry", "heath"), ("bog", "bog"), ("sedge", "sedge"), ("rush", "sedge"), ("tussock", "fescue")]


def kind_of(name):
    return next((k for a, k in KIND if name.startswith("PL_" + a)), None)


def tinted(im, x0, y0, span):
    """every plant material takes the colour of the ground it stands on (in the game: the landscape's runtime virtual texture, a few mips up) over its own field colour (Object Color = 1 / K)"""
    for m in bpy.data.materials:
        if not m.get("pl") or m.get("gt") or not m.name.startswith("pl_") or m.name.startswith(("pl_bark", "pl_bogwater", "pl_drift", "pl_dead")):
            continue
        m["gt"] = 1; t = NT(m); nt = m.node_tree
        mu = [n for n in nt.nodes if n.type == "MIX" and n.blend_type == "MULTIPLY"]
        pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; mp = t.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-x0 / span, -y0 / span, 0); mp.inputs["Scale"].default_value = (1 / span, 1 / span, 0); t.link(pos, mp.inputs[0])
        x = t.new("ShaderNodeTexImage"); x.image = im; x.extension = "EXTEND"; t.link(mp.outputs[0], x.inputs[0])
        oi = t.new("ShaderNodeObjectInfo"); r = t.vec("MULTIPLY", x.outputs[0], oi.outputs["Color"]); r = t.vec("MINIMUM", t.vec("MAXIMUM", r, (.55,) * 3), (1.6,) * 3)
        for n in mu:
            A = [i for i in n.inputs if i.type == "RGBA"][0]; s = A.links[0].from_socket; t.link(t.vec("MULTIPLY", s, r), A)


BEND = float(os.environ.get("BEND", 9))


def meadow(cam, head, L, reach):
    """the exported plants on the ground: single metre tiles bent to it near by, tilted to it further off, the 4 m patches from 13 m, tall clumps where water runs"""
    import fx
    import lowland
    sys.path.insert(0, os.path.join(S.ROOT, "Tools", "Photoreal", "plants"))
    import scene as SC
    import view as PV
    if not hasattr(PV, "fix"):                                             # two files called view.py
        import importlib.util as iu
        sp = iu.spec_from_file_location("plview", os.path.join(S.ROOT, "Tools", "Photoreal", "plants", "view.py")); PV = iu.module_from_spec(sp); sp.loader.exec_module(PV); SC.V = PV
    SC.V.MACRO = 0.0
    c = fx.Arrays(); rng = np.random.default_rng(7); x0, z0 = cam[0], cam[1]; hd = math.radians(head); up = max(cam[2] - float(L.height([x0], [z0])[0]), 0)

    def ask(x, z, what="tint"):
        x, z = np.asarray(x, "f8"), np.asarray(z, "f8"); b = L.base(x, z); sl = np.hypot(L.at(L.gx, x, z), L.at(L.gz, x, z))
        G = lowland.low(c, fx.X(c, x), fx.X(c, -z), fx.X(c, b), fx.X(c, sl), fx.X(c, np.zeros(x.shape, "f4")), surface=what); G["slope"] = fx.X(c, sl); return G
    # the colour of the ground round the camera, 12 cm a texel
    n, span = 900, 2 * reach + 12; g = (np.arange(n) + .5) / n * span - span / 2; X, Z = np.meshgrid(x0 + g, z0 + g[::-1])
    T = np.concatenate([ask(X[k:k + 100].ravel(), Z[k:k + 100].ravel())["base"].v for k in range(0, n, 100)]).reshape(n, n, 3)[::-1]
    T = T[::-1]                                                            # row 0 of a Blender picture is the south edge, and g[::-1] put the south first
    im = bpy.data.images.new("ground_tint", n, n, float_buffer=True); im.colorspace_settings.name = "Non-Color"; px = np.ones((n, n, 4), "f4"); px[..., :3] = T; im.pixels.foreach_set(px.ravel())
    # heights round the camera, 4 cm a cell
    hs, hn = 22.0, 1100; g = np.linspace(-hs / 2, hs / 2, hn); HX, HZ = np.meshgrid(x0 + g, z0 + g); HH = L.height(HX, HZ)

    def h_at(x, z):
        u, v = np.clip((x - x0 + hs / 2) / hs * (hn - 1), 0, hn - 1.001), np.clip((z - z0 + hs / 2) / hs * (hn - 1), 0, hn - 1.001); i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
        return (HH[j, i] * (1 - u) + HH[j, i + 1] * u) * (1 - v) + (HH[j + 1, i] * (1 - u) + HH[j + 1, i + 1] * u) * v
    got = dict(bent=0, tilted=0, patch=0, clump=0)

    def lay(name, x, z, yaw, s, r, size):
        o = SC.put("PL_" + name, x, -z, 0, yaw, s); o["meadow"] = 1
        k = K.get(kind_of("PL_" + name) + str(size if size > 1 else 1)); o.color = (*(1 / max(q, 1e-3) for q in k), 1) if k else (0, 0, 0, 1)
        if math.hypot(r, up) < BEND and size < 2:                                               # every blade by the height of the ground under it (World Position Offset in the game)
            me = o.data.copy(); o.data = me; q = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", q); q = q.reshape(-1, 3)
            a, b_ = math.cos(yaw) * s, math.sin(yaw) * s; wx, wy = x + a * q[:, 0] - b_ * q[:, 1], -z + b_ * q[:, 0] + a * q[:, 1]
            q[:, 2] = q[:, 2] + (h_at(wx, -wy) - .012) / s; me.vertices.foreach_set("co", q.ravel()); me.update(); got["bent"] += 1
        else:
            d = size * .4; H4 = L.height(np.array([x - d, x + d, x, x, x]), np.array([z, z, z - d, z + d, z]))
            from mathutils import Matrix, Vector
            nrm = Vector((-(H4[1] - H4[0]) / (2 * d), (H4[3] - H4[2]) / (2 * d), 1)).normalized()
            o.matrix_world = Matrix.Translation((x, -z, float(H4.mean()) - (.015 if size < 2 or name.startswith('turf') else .04))) @ Vector((0, 0, 1)).rotation_difference(nrm).to_matrix().to_4x4() @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(s, 4)
            got["tilted" if size < 2 else "patch"] += 1

    def choose(G, i, big):
        v = lambda k: float(G[k].v[i])  # noqa: E731
        if v("beach") > .35 or v("cover") > .25 or v("lip") > .35 or v("slope") > .95 or (v("hag") > .4 and rng.random() < .8) or v("stony") * .85 > rng.random():
            return None
        if v("bog") > rng.random():
            return ("sedge_wet" if rng.random() < .35 else "bog"), "abc"
        if v("heath") > rng.random():
            return ("heather_flower" if v("flower") > .25 + .5 * rng.random() else "heather_green" if big or rng.random() < .8 else "crowberry"), "ab"
        if v("home") > .5 or v("graze") > rng.random():
            return "turf_short", "ab"
        return ("fescue_long" if v("dry") > .5 + .3 * rng.random() or big else "fescue_mid"), "ab"
    wedge = lambda x, z, k: (x - x0) * math.sin(hd) - (z - z0) * math.cos(hd) > k * np.hypot(x - x0, z - z0) - 2  # noqa: E731
    near = min(reach, math.sqrt(max(14.0 ** 2 - up * up, 0)))                                      # the bands go by true distance: from 15 m up there are only patches
    g = np.arange(-math.ceil(near), math.ceil(near) + 1.0); X, Z = (q.ravel() for q in np.meshgrid(math.floor(x0) + g, math.floor(z0) + g)); r = np.hypot(X - x0, Z - z0)
    o = (r < near + rng.uniform(-1.5, 1.5, len(r))) & wedge(X, Z, .55); X, Z, r = X[o], Z[o], r[o]; G = ask(X, Z)
    for i in range(len(X)):
        k = choose(G, i, False)
        if k:
            if k[0] == "turf_short" and rng.random() < .2:
                nm = "turf_flower_1m_a"
            else:
                nm = f"{k[0]}_1m_{k[1][rng.integers(len(k[1]))]}"
            combed = k[0].startswith(("turf", "fescue", "sedge")); yaw = rng.normal(0, .12) if combed else rng.integers(4) * math.pi / 2
            s = rng.uniform(1.0, 1.14); q = (.5, -.5); a, b_ = math.cos(yaw) * s, math.sin(yaw) * s                       # tiles span 0..1 from their corner: turn them about their middle
            lay(nm, X[i] + .5 - (a * .5 - b_ * .5), Z[i] + .5 + (b_ * .5 + a * .5), yaw, s, r[i], 1)
    if reach > near:
        st = 2.5; m = int(reach / st) + 1; g = np.arange(-m, m + 1) * st; X, Z = (q.ravel() for q in np.meshgrid(x0 + g, z0 + g)); X = X + rng.uniform(-.9, .9, len(X)); Z = Z + rng.uniform(-.9, .9, len(Z)); r = np.hypot(X - x0, Z - z0)
        o = (r > near - .5) & (r < reach * rng.uniform(.75, 1., len(r))) & wedge(X, Z, .72); X, Z, r = X[o], Z[o], r[o]; G = ask(X, Z)
        for i in range(len(X)):
            k = choose(G, i, True)
            if k:
                lay(f"{k[0]}_4m_{'abc'[rng.integers(3)]}", X[i], Z[i], rng.normal(0, .3) if k[0].startswith(("turf", "fesc", "sedge")) else rng.uniform(0, 6.28), rng.uniform(.8, 1.1), r[i], 4)
    # single tall things
    N = int(reach ** 2 * .5); X, Z = x0 + rng.uniform(-reach, reach, N), z0 + rng.uniform(-reach, reach, N); r = np.hypot(X - x0, Z - z0); o = (r < reach) & (r > 1.6) & wedge(X, Z, .7); X, Z, r = X[o], Z[o], r[o]; G = ask(X, Z)
    for i in range(len(X)):
        v = lambda k: float(G[k].v[i])  # noqa: E731
        if v("beach") > .3 or v("cover") > .25 or v("lip") > .5 or v("home") > .4 or v("slope") > .9:
            continue
        if v("fringe") > .35 and rng.random() < .5:
            lay("rush_clump_" + "abc"[rng.integers(3)], X[i], Z[i], rng.uniform(0, 6.28), rng.uniform(.5, .95), 99, .5)
        elif rng.random() < .22 * (1 - v("graze")):
            lay(("tussock_dry_" if v("dry") > .5 else "fescue_clump_") + "abc"[rng.integers(3)], X[i], Z[i], rng.uniform(0, 6.28), rng.uniform(.6, 1.05), 99, .5)
        else:
            continue
        got["clump"] += 1
    tinted(im, x0 - span / 2, -z0 - span / 2, span)
    print("plant patches:", got, flush=True)


def cloud_shadows(cover, z=2600.0):
    bpy.ops.mesh.primitive_plane_add(size=120000, location=(0, 0, z))
    o = bpy.context.object
    o.visible_camera = o.visible_glossy = o.visible_diffuse = False
    m = bpy.data.materials.new("cloudshadow")
    m.use_nodes = True
    t = NT(m)
    m.node_tree.nodes.remove(m.node_tree.nodes["Principled BSDF"])
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]
    n = t.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1 / 2600.0; n.inputs["Detail"].default_value = 6; t.link(pos, n.inputs["Vector"])
    tr = t.new("ShaderNodeBsdfTransparent")
    t.link(t.mix(t.ramp(n.outputs[0], 0.62 - cover * 0.3, 0.72 - cover * 0.3), (1, 1, 1, 1), (0.22, 0.24, 0.27, 1)), tr.inputs[0])
    t.link(tr.outputs[0], [q for q in m.node_tree.nodes if q.type == "OUTPUT_MATERIAL"][0].inputs[0])
    o.data.materials.append(m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--map", default=os.path.join(os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World"), "Heightmap_8129.r16")); ap.add_argument("--reach", type=float, default=3000)
    ap.add_argument("--cam", action="append", required=True)
    ap.add_argument("--look", default="AgX - High Contrast"); ap.add_argument("--noblocks", action="store_true"); ap.add_argument("--agl", action="store_true"); ap.add_argument("--fov", type=float, default=62)
    ap.add_argument("--light", default="sun"); ap.add_argument("--sun", type=float, default=7.5); ap.add_argument("--turn", type=float, default=0)
    ap.add_argument("--res", default="1600x900"); ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--haze", type=float, default=52000); ap.add_argument("--clouds", type=float, default=0.4)
    ap.add_argument("--ground", default=GR); ap.add_argument("--exposure", type=float, default=0.5)
    ap.add_argument("--place", default=os.path.join(os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World"), "cliff_placements.json")); ap.add_argument("--world", default=os.path.join(os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World"), "World.json")); ap.add_argument("--plants", type=float, default=0); ap.add_argument("--pieces", type=float, default=7000); ap.add_argument("--houses", type=float, default=0)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    FAR["pieces"] = a.pieces
    S.reset()
    sky = bpy.data.images.load(os.path.join(S.CACHE, "hdri", S.LIGHTS[a.light][0] + "_4k.hdr"))
    w_, h_ = sky.size
    px = np.empty(w_ * h_ * 4, "f4"); sky.pixels.foreach_get(px); px = px.reshape(h_, w_, 4)
    band = np.minimum(px[h_ // 2 + 4:h_ // 2 + h_ // 45, :, :3], 3).mean((0, 1))
    HAZE["col"], HAZE["d"] = (*[float(v) * k for v, k in zip(band, (0.74, 0.88, 1.06))], 1), a.haze
    print("horizon", band)
    # the sun: where the sky has it, as a lamp (the file's own disc is clipped)
    lum = ndblur(px[..., :3].sum(2))
    r_, c_ = divmod(int(np.argmax(lum[h_ // 2:])), w_); r_ += h_ // 2
    el, az = (r_ + 0.5) / h_ * math.pi - math.pi / 2, (c_ + 0.5) / w_ * 2 * math.pi
    print("sun elevation", math.degrees(el), "azimuth", math.degrees(az))
    del px
    sc = S.cycles(tuple(map(int, a.res.split("x"))), a.samples, a.exposure)
    c0 = list(map(float, a.cam[0].split(",")))
    hd = math.radians(c0[3]); L = Land(a.map, c0[0] + .55 * a.reach * math.sin(hd), c0[1] - .55 * a.reach * math.cos(hd), a.reach)
    sharp(c0[0] + 900 * math.sin(hd), c0[1] - 900 * math.cos(hd), int(os.environ.get("TEX") or (2048 if a.plants else 4096)))
    mat = land_material("land")
    sea(L.H4)
    pl = a.place
    if a.world != "none" and os.path.exists(a.world):
        waters(L, c0)
    if os.path.exists(pl) and not a.noblocks:
        blocks(pl, (c0[0] + math.sin(hd) * 1300, c0[1] - math.cos(hd) * 1300), mat, L, eye=c0)
    if a.houses:
        houses(c0, a.houses)
    if a.clouds > 0:
        cloud_shadows(a.clouds)
    S.world(a.light, a.turn)
    if a.sun > 0:
        # Blender looks a direction up at u = 0.5 - atan2(y, x) / 2 pi, after turning it by `turn`
        ph = math.pi - az - math.radians(a.turn)
        d = (math.cos(ph) * math.cos(el), math.sin(ph) * math.cos(el), math.sin(el))
        print("sun comes from heading", (90 - math.degrees(ph)) % 360)
        from mathutils import Vector
        lamp = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        lamp.data.energy, lamp.data.angle, lamp.data.color = a.sun, math.radians(0.55), {"low": (1.0, 0.72, 0.46)}.get(a.light, (1.0, 0.93, 0.84))
        lamp.rotation_euler = Vector(d).to_track_quat("Z", "Y").to_euler()
        sc.collection.objects.link(lamp)
    sc.view_settings.exposure = a.exposure
    sc.view_settings.look = a.look
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam); sc.camera = cam
    cam.data.clip_start, cam.data.clip_end = 1.0, 200000
    cam.data.angle = math.radians(a.fov)
    for k, c in enumerate(a.cam):
        x, z, h, head, pitch = map(float, c.split(","))
        if a.agl:
            h += max(0.0, float(L.height([x], [z])[0]))
        G = L.mesh((x, z, h, head), h, a.fov, mat)
        sc.render.use_simplify = True; sc.cycles.texture_limit_render = os.environ.get("TEX") or ("2048" if a.plants else "4096")    # memory: such a job takes 10-15 GB, so one at a time
        if a.plants:
            meadow((x, z, h), head, L, a.plants)
        cam.location = (x, -z, h); cam.data.clip_start = .05 if h - float(L.at(L.h, [x], [z])[0]) < 12 else 1.0
        cam.rotation_euler = (math.radians(90 + pitch), 0, math.radians(-head))
        fx._IMG.clear(); gc.collect()
        S.render(a.out if len(a.cam) == 1 else a.out.replace(".png", f"_{k}.png"))
        for o in G + ([q for q in bpy.data.objects if q.get("meadow")]):
            bpy.data.objects.remove(o)


if __name__ == "__main__":
    main()

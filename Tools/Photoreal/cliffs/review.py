"""Pictures of the exported pieces with their plants, on the sea or on turf, in the studio's light.
bl.py review.py -- [--res WxH] [--samples n] [--light sun] [--turn deg] [--tex 4096] [--noplants] [--out dir] [--tag t] piece[,x,y,z,turn[,scale]]+piece... :: ex,ey,ez>tx,ty,tz>lens [...]
The word coast instead of a piece builds the 300 m sea cliff (ROW, OUT). A piece's own .glb already looks right in plain studio.py; this adds what the game adds: the plants of <piece>.plants.json as instances,
wet rock shining (COLOR_0 alpha), and water."""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "plants"))
sys.path.insert(0, os.path.join(HERE, ".."))
import studio as S  # noqa: E402
import view as PV  # noqa: E402  (plants/view.py: the plants' own material rules)

KIT = os.path.join(S.ROOT, "Data/Photoreal/Cliffs")
_lib, _pl = {}, {}
REACH = float(os.environ.get("REACH", "1"))          # how far plants are drawn, x the usual 45-75 m


def wet(m):
    """Roughness and colour from COLOR_0: alpha 1 = dry, 0 = wet."""
    if m.get("cliff"):
        return
    m["cliff"] = 1
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    l = b.inputs["Roughness"].links
    if not l:
        return
    src = l[0].from_socket
    va = nt.nodes.new("ShaderNodeVertexColor")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = .38, 1.
    mu = nt.nodes.new("ShaderNodeMath")
    mu.operation = "MULTIPLY"
    nt.links.new(va.outputs["Alpha"], mr.inputs["Value"])
    nt.links.new(src, mu.inputs[0]); nt.links.new(mr.outputs["Result"], mu.inputs[1]); nt.links.new(mu.outputs[0], b.inputs["Roughness"])


def light_maps(n):
    """Point the pieces' maps at the copies of n pixels made by 'sets.py light': a review must not fill the machine's memory."""
    d = os.path.join(S.ROOT, "Data/Photoreal/_cache/cliffs_tex", str(n))
    for im in bpy.data.images:
        g = os.path.join(d, os.path.basename(bpy.path.abspath(im.filepath)))
        if os.sep + "rock" + os.sep in im.filepath.replace("/", os.sep) and os.path.exists(g):
            im.filepath = g


def get(name):
    if name not in _lib:
        known = {m.name: m for m in bpy.data.materials}
        ob = [o for o in S.load(os.path.join(KIT, name + ".glb")) if o.type == "MESH"]
        me = []
        for o in ob:
            for i, m in enumerate(o.data.materials):
                b = m.name.rsplit(".", 1)[0]
                if m.name not in known and b in known and b.startswith("M_"):       # one material, one set of maps, as in the game
                    o.data.materials[i] = known[b]
                    ims = [n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
                    bpy.data.materials.remove(m)
                    for g in ims:
                        try:
                            if g.users == 0:
                                bpy.data.images.remove(g)
                        except ReferenceError:
                            pass
                else:
                    wet(m)
            me.append((o.data, o.matrix_world.copy()))
            bpy.data.objects.remove(o)
        _lib[name] = me
    return _lib[name]


def plant(n):
    if n not in _pl:
        o = [x for x in PV.load(os.path.join(PV.PLANTS, n + ".glb")) if x.type == "MESH"][0]
        _pl[n] = o.data
        bpy.data.objects.remove(o)
    return _pl[n]


def put(name, x=0, y=0, z=0, turn=0, sc=1, plants=True, near=None, col=None):
    col = col or bpy.context.scene.collection
    M = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Scale(sc, 4)
    out = []
    for me, m in get(name):
        o = bpy.data.objects.new(name, me)
        o.matrix_world = M @ m
        col.objects.link(o)
        out.append(o)
    f = os.path.join(KIT, name + ".plants.json")
    if plants and os.path.exists(f):
        for n, L in json.load(open(f))["plants"].items():
            me = plant(n)
            for px, py, pz, yaw, s, nx, ny, nz in L:
                p = M @ Vector((px, py, pz))
                if near and min((p - c).length for c in near) > (45 if "drift" in n else 75) * REACH:
                    continue
                o = bpy.data.objects.new(n, me)
                q = Vector((0, 0, 1)).rotation_difference(Vector((nx, ny, nz))).to_matrix().to_4x4()
                o.matrix_world = M @ Matrix.Translation((px, py, pz)) @ q @ Matrix.Rotation(math.radians(yaw), 4, "Z") @ Matrix.Scale(s, 4)
                col.objects.link(o)
    return out


def sea():
    bpy.ops.mesh.primitive_plane_add(size=1)
    o = bpy.context.object
    m = o.modifiers.new("ocean", "OCEAN")
    m.geometry_mode, m.repeat_x, m.repeat_y = "GENERATE", 7, 6
    m.resolution, m.spatial_size, m.size = 11, 130, 1.
    m.wave_scale, m.choppiness, m.wind_velocity, m.time, m.wave_alignment = 1.0, 1.05, 9., 3.7, .3
    o.location = (-455, -640, 0)
    mt = bpy.data.materials.new("sea")
    mt.use_nodes = True
    nt = mt.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.008, .026, .030, 1)
    b.inputs["Roughness"].default_value = .07
    b.inputs["IOR"].default_value = 1.333
    L = nt.links.new
    co = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = 1.6, 8
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .35, .12
    L(co.outputs["Object"], n.inputs["Vector"]); L(n.outputs["Fac"], bp.inputs["Height"]); L(bp.outputs["Normal"], b.inputs["Normal"])
    # white water where the sea meets the rock
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples, ao.inputs["Distance"].default_value = 8, 5.
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value, n2.inputs["Distortion"].default_value = .55, 12, 1.2
    ma = nt.nodes.new("ShaderNodeMath")
    ma.operation = "MULTIPLY_ADD"
    ma.inputs[1].default_value = -2.1
    L(ao.outputs["AO"], ma.inputs[0]); L(n2.outputs["Fac"], ma.inputs[2])
    ma2 = nt.nodes.new("ShaderNodeMapRange")
    ma2.inputs["From Min"].default_value, ma2.inputs["From Max"].default_value = -1.28, -.98
    L(ma.outputs[0], ma2.inputs["Value"])
    fo = nt.nodes.new("ShaderNodeBsdfDiffuse")
    fo.inputs["Color"].default_value = (.62, .66, .67, 1)
    mx = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes["Material Output"]
    L(ma2.outputs["Result"], mx.inputs["Fac"]); L(b.outputs["BSDF"], mx.inputs[1]); L(fo.outputs["BSDF"], mx.inputs[2]); L(mx.outputs["Shader"], out.inputs["Surface"])
    o.data.materials.clear()
    o.data.materials.append(mt)
    return o


def hill():
    """The land behind: turf running back from the walls' crests."""
    # the walls' real tops: height of the highest rock per 2 m, read a few metres in front of each wall's back
    T = {}
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH" or not any(k in o.name for k in ("wall", "gully", "corner")):
            continue
        c = np.empty(len(o.data.vertices) * 3, "f4")
        o.data.vertices.foreach_get("co", c)
        mw = np.array(o.matrix_world)
        c = c.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        ix = np.floor(c[:, 0] / 2).astype(int)
        for i in np.unique(ix):
            q = c[ix == i]
            q = q[q[:, 2] > q[:, 2].max() - 9]
            y1 = np.percentile(q[:, 1], 97)
            q = q[(q[:, 1] > y1 - 9) & (q[:, 1] < y1 - 4)]
            if len(q) > 20:
                T.setdefault(i, []).append((y1 - 7, np.percentile(q[:, 2], 80)))
    pts = [(i * 2 + 1., min(t[0] for t in v), min(t[1] for t in v) - .5) for i, v in sorted(T.items())]
    if len(pts) > 10:
        a = np.array(pts)
        k = np.exp(-.5 * (np.arange(-6, 7) / 2.5) ** 2)
        a[:, 1:] = np.stack([np.convolve(np.pad(a[:, c], 6, "edge"), k / k.sum(), "valid") for c in (1, 2)], 1)
        pts = [tuple(r) for r in a]
    pts = pts if len(pts) > 10 else [(-185, 27, 26), (-150, 25, 29), (-104, 17, 40), (-60, 12, 57), (-17, 8, 70), (26, 6, 76), (66, 13, 37), (106, 22, 53), (152, 34, 40), (190, 40, 36)]
    xs = np.arange(-330, 330, 2.)
    ys = np.arange(0, 420, 2.)
    px = np.array(pts, float)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    y0 = np.interp(xs, px[:, 0], px[:, 1])[:, None]
    z0 = np.interp(xs, px[:, 0], px[:, 2])[:, None]
    from math import tau
    rng = np.random.default_rng(4)
    nz = sum(a * np.sin(X * f * np.cos(t) + Y * f * np.sin(t) + p) for a, f, t, p in [(rng.uniform(.6, 1.4) * 3.0 * (.03 / f) ** .9, f, rng.uniform(0, tau), rng.uniform(0, tau)) for f in np.geomspace(.012, .5, 26)])
    d = np.clip(Y - y0, 0, None)
    smooth = np.mean(z0) + 14
    w = np.clip(d / 90, 0, 1)
    Z = z0 * (1 - w) + smooth * w + d * .13 + nz * np.clip(d / 14, 0, 1) * .8 - 1.2 * np.exp(-d / 4) - np.where(Y < y0, 30, 0)
    # past the last walls the land runs down to the sea as a steep grass slope
    t = np.clip((np.abs(X) - 200 - .12 * (Y - y0) - 9 * np.sin(Y * .045)) / 105, 0, 1)
    Z = Z * (1 - t * t * (3 - 2 * t)) - 7 * t + nz * .5 * t * (1 - t)
    P = np.stack([X, np.maximum(Y, y0), Z], -1).reshape(-1, 3)
    I = np.arange(X.size).reshape(X.shape)
    q = np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 4)
    me = bpy.data.meshes.new("hill")
    me.from_pydata(P.tolist(), [], q.tolist())
    me.shade_smooth()
    o = bpy.data.objects.new("hill", me)
    bpy.context.scene.collection.objects.link(o)
    # the kit's own sod, tinted as its tops are
    mt = bpy.data.materials.new("hill")
    mt.use_nodes = True
    nt = mt.node_tree
    L, N, b = nt.links.new, nt.nodes.new, nt.nodes["Principled BSDF"]
    co, mp = N("ShaderNodeTexCoord"), N("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / 4.,) * 3
    L(co.outputs["Object"], mp.inputs["Vector"])
    im = N("ShaderNodeTexImage")
    im.image = bpy.data.images.load(os.path.join(KIT, "rock/T_CliffTurf_D.jpg"))
    L(mp.outputs["Vector"], im.inputs["Vector"])
    ns = N("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value, ns.inputs["Detail"].default_value, ns.inputs["Roughness"].default_value = .06, 14, .68
    L(co.outputs["Object"], ns.inputs["Vector"])
    rp = N("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].position, rp.color_ramp.elements[0].color = .36, (.125, .180, .052, 1)
    rp.color_ramp.elements[1].position, rp.color_ramp.elements[1].color = .68, (.240, .215, .100, 1)
    e = rp.color_ramp.elements.new(.52)
    e.color = (.165, .185, .070, 1)
    L(ns.outputs["Fac"], rp.inputs["Fac"])
    mx = N("ShaderNodeMix")
    mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
    mx.inputs["Factor"].default_value = 1.
    L(im.outputs["Color"], mx.inputs[6]); L(rp.outputs["Color"], mx.inputs[7]); L(mx.outputs[2], b.inputs["Base Color"])
    bp = N("ShaderNodeBump")
    n2 = N("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value = 1.4, 10
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .8, .35
    L(co.outputs["Object"], n2.inputs["Vector"]); L(n2.outputs["Fac"], bp.inputs["Height"]); L(bp.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = .95
    me.materials.append(mt)
    return o


# the kit put together, from the left; each piece overlaps its neighbour by 1.5 m: name, y, turn
ROW = [("cliff_wall_d", 6., 7.), ("cliff_gully_b", 3., 4.), ("cliff_wall_c", 1., 3.), ("cliff_wall_a", -2., 1.), ("cliff_gully_a", -2., 0.), ("cliff_wall_e", -2.5, -1.), ("cliff_wall_b", -1., -3.), ("cliff_corner_a", 2., -4.)]
WIDTH = dict(cliff_wall_a=56, cliff_wall_b=56, cliff_wall_c=60, cliff_wall_d=58, cliff_wall_e=48, cliff_gully_a=13, cliff_gully_b=18, cliff_corner_a=32)
OUT = [("sea_stack_c", -128, -74, 0, 30), ("sea_arch", -62, -96, 0, 12), ("sea_stack_a", 8, -62, 0, 200), ("sea_stack_d", 128, -66, 0, 15), ("sea_stack_b", 166, -40, 0, 120), ("shore_platform_a", -62, -20, 0, 0), ("shore_platform_b", -14, -17, 0, 4),
       ("boulder_angular_d", -40, -20, 0, 30), ("boulder_sea_c", -28, -19, .1, 80), ("boulder_split_c", -76, -17, .8, 200)]
COAST = {"far": ((-40, -245, 24), (-6, -5, 33), 30), "air": ((-190, -180, 105), (0, -6, 24), 30), "boat": ((-6, -100, 3.2), (-22, 0, 27), 24), "near": ((-34, -17.5, 4.6), (-20, -2, 12), 26), "foot": ((-66, -31, 3.4), (-52, -6, 7.), 26)}


def coast(near, cams=()):
    """near: camera places (plants are put only round them). cams: names; close views build only the pieces within 130 m."""
    close = cams and all(c in ("near", "foot") for c in cams)
    far = lambda x, y: close and min(math.hypot(x - c.x, y - c.y) for c in near) > 95
    x = -sum(WIDTH[n] - 1.5 for n, _, _ in ROW) / 2
    for n, y, t in ROW:
        if not far(x + WIDTH[n] / 2, y):
            put(n, x + WIDTH[n] / 2, y, 0, t, near=near)
        x += WIDTH[n] - 1.5
    for q in OUT:
        if not far(q[1], q[2]):
            put(*q, near=near)
    hill()


def cam(e, t, lens):
    v = Vector(e) - Vector(t)
    S.camera(t, v.length, math.degrees(math.atan2(v.x, -v.y)), math.degrees(math.asin(v.z / v.length)), lens)
    bpy.context.scene.camera.location = e


def main():
    a = sys.argv[sys.argv.index("--") + 1:]

    def opt(k, d):
        if k in a:
            i = a.index(k)
            v = a[i + 1]
            del a[i:i + 2]
            return v
        return d
    res = tuple(map(int, opt("--res", "1280x800").split("x")))
    n, light, turn, tex, out, tag = int(opt("--samples", "48")), opt("--light", "sun"), opt("--turn", None), opt("--tex", "4096"), opt("--out", os.path.join(S.ROOT, "Data/Photoreal/_review/cliffs")), opt("--tag", "")
    ground = opt("--ground", "auto")
    pl = "--noplants" not in a
    human = "--human" in a
    a = [q for q in a if not q.startswith("--")]
    jobs, cur = [], None
    for q in a:
        if ">" in q or (cur and cur[0] == "coast" and q in COAST):
            cur[1].append(q)
        elif q != "::":
            cur = (q, [])
            jobs.append(cur)
    for spec, cams in jobs:
        S.reset()
        _lib.clear(); _pl.clear()
        S.cycles(res, n)
        sc = bpy.context.scene
        sc.render.use_simplify = True
        sc.cycles.texture_limit_render = tex
        if spec == "coast":
            names = list(cams)
            cams = ["%g,%g,%g>%g,%g,%g>%g" % (*COAST[c][0], *COAST[c][1], COAST[c][2]) for c in (cams or [])] or ["%g,%g,%g>%g,%g,%g>%g" % (*e, *t, l) for e, t, l in COAST.values()]
        C = [[list(map(float, w.split(","))) for w in c.split(">")] for c in cams]
        if spec == "coast":
            coast([Vector(c[0]) for c in C], names)
        for p in spec.split("+") if spec != "coast" else []:
            w = p.split(",")
            put(w[0], *map(float, w[1:]), plants=pl, near=[Vector(c[0]) for c in C])
        light_maps(int(tex))
        if human:
            h = S.load(os.path.join(S.ROOT, "Data", "People", "islander_oldman_LOD1.glb"))
            for o in h:
                if not o.parent:
                    o.location = tuple(map(float, os.environ.get("HUMAN", "0,-3,0").split(",")))
        g = ground if ground != "auto" else "turf" if spec.startswith(("crag", "talus", "rock_sh", "boulder_a", "boulder_sp")) else "sea"
        sea() if g == "sea" else S.ground(g)
        print("[review] tris", sum(len(o.data.polygons) for o in sc.objects if o.type == "MESH"), "objects", len(sc.objects), flush=True)
        nm = spec.split(",")[0].split("+")[0]
        for l in light.split(","):
            S.world(l, None if turn is None else float(turn))
            for i, c in enumerate(C):
                cam(c[0], c[1], c[2][0])
                S.render(f"{out}/{nm}{tag}_{l}_{i}.png")


if __name__ == "__main__":
    main()

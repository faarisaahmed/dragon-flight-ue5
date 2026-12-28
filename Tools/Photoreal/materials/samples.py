"""Test shapes for the material sets, exported as game files (glb) so that studio.py judges what the game would get.

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/materials/samples.py -- [group ...]     -> Data/Photoreal/_review/materials/glb/<group>.glb
  python3 Tools/Photoreal/bl.py Tools/Photoreal/materials/samples.py -- --render [group ...]  the same, then studio pictures of the exported files
Groups: stone ground roof wood round small cloth. Every object is at true scale.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import matlib as M  # noqa: E402

OUT = os.path.join(M.ROOT, "Data", "Photoreal", "_review", "materials", "glb")


def mesh(name, P, F, uv=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in P], [], [tuple(f) for f in F])
    if uv is not None:
        l = me.uv_layers.new(name="UVMap")
        vi = np.zeros(len(me.loops), "i4")
        me.loops.foreach_get("vertex_index", vi)
        l.data.foreach_set("uv", np.asarray(uv, "f4")[vi].ravel())
    me.polygons.foreach_set("use_smooth", np.full(len(me.polygons), smooth))
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def sheet(name, w, h, n, f, mat, disp=1.0, flip=False):
    """a dense sheet: f(u, v metres) -> xyz. UVs in metres become tiles."""
    nu, nv = max(2, int(w * n)), max(2, int(h * n))
    U, V = np.meshgrid(np.linspace(0, w, nu + 1), np.linspace(0, h, nv + 1))
    P = np.dstack(f(U, V)).reshape(-1, 3)
    i = (np.arange(nv)[:, None] * (nu + 1) + np.arange(nu)[None]).ravel()
    F = np.stack([i, i + 1, i + nu + 2, i + nu + 1], 1)
    o = mesh(name, P, F[:, ::-1] if flip else F, np.dstack([U, V]).reshape(-1, 2))
    M.scale_uv(o, mat)
    if disp:
        M.displace(o, mat, disp)
    o.data.materials.append(M.material(mat, res="4K" if w / M.info(mat)["tile_m"] < 4 else "2K"))
    return o


def rock(name, r, mat, seed, at):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=1)
    o = bpy.context.object
    o.name = name
    rng = np.random.default_rng(seed)
    cut = [(Vector(rng.normal(size=3)).normalized(), rng.uniform(0.62, 0.9)) for _ in range(13)]
    for v in o.data.vertices:
        p = v.co.normalized()
        for n, d in cut:          # split faces, softened
            k = p.dot(n)
            if k > d:
                p -= n * (k - d) * 0.94
        q = p + Vector((seed * 7.1, 0, 0))
        p *= 1 + 0.07 * noise.fractal(q * 1.7, 0.9, 2, 5) + 0.02 * noise.fractal(q * 7, 0.9, 2, 5)
        v.co = Vector((p.x * r * 1.25, p.y * r, p.z * r * 0.72))
    lo = min(v.co.z for v in o.data.vertices)
    for v in o.data.vertices:
        v.co += Vector(at) - Vector((0, 0, lo + 0.03))
    M.box_uv(o, mat, seed=seed)
    o.data.materials.append(M.material(mat))
    o.data.polygons.foreach_set("use_smooth", np.full(len(o.data.polygons), True))
    return o


def board(name, L, w, t, mat, at, seed, rx=0.0, rz=0.0):
    """a plank along Z with worn, uneven edges, then leaned by rx"""
    n = max(4, int(L / 0.02))
    P, F, UV = [], [], []
    rng = np.random.default_rng(seed)
    prof = [(-w / 2, 0), (-w / 2 + .004, -.0035), (0, -.005), (w / 2 - .004, -.0035), (w / 2, 0), (w / 2, t), (0, t + .001), (-w / 2, t)]
    per = np.cumsum([0] + [math.dist(prof[i], prof[(i + 1) % 8]) for i in range(8)])
    of = rng.uniform(0, 1, 2)
    for i in range(n + 1):
        z = L * i / n
        for k in range(9):
            x, y = prof[k % 8]
            j = noise.noise(Vector((x * 9, z * 3, seed * 3.3))) * 0.004
            P.append((x * (1 + 0.02 * math.sin(z * 2 + seed)) + j, y + j + 0.008 * math.sin(z * 1.7 + seed), z))
            UV.append((per[k] + of[0], z + of[1]))
    for i in range(n):
        for k in range(8):
            a = i * 9 + k
            F.append((a, a + 1, a + 10, a + 9))
    F += [tuple(range(7, -1, -1)), tuple(n * 9 + k for k in range(8))]
    o = mesh(name, P, F, UV, False)
    M.scale_uv(o, mat)
    o.data.materials.append(M.material(mat))
    o.rotation_euler = (rx, 0, rz)
    o.location = at
    return o


def tube(name, pts, r, mat, seg=48, disp=0.0, lump=0.0):
    """a round thing along a path, a whole number of tiles round"""
    pts = [Vector(p) for p in pts]
    P, UV, F, s = [], [], [], 0.0
    up = Vector((0, 0, 1)) if abs((pts[1] - pts[0]).normalized().z) < 0.9 else Vector((1, 0, 0))
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = (up - t * up.dot(t)).normalized()
        up = a
        b = t.cross(a)
        s += (p - pts[i - 1]).length if i else 0
        for k in range(seg + 1):
            th = 2 * math.pi * k / seg
            rr = r
            if lump:
                rr *= 1 + lump * noise.fractal(Vector((math.cos(th) * 1.2, math.sin(th) * 1.2, s * 2.2 + r * 9)), 1, 2, 4)
            P.append(p + (a * math.cos(th) + b * math.sin(th)) * rr)
            UV.append((round(2 * math.pi * r / M.info(mat)["tile_m"] + 0.5) * k / seg, s / M.info(mat)["tile_m"]))
    n = seg + 1
    for i in range(len(pts) - 1):
        for k in range(seg):
            a = i * n + k
            F.append((a, a + 1, a + n + 1, a + n))
    o = mesh(name, P, F, UV)
    if disp:
        M.displace(o, mat, disp)
    o.data.materials.append(M.material(mat))
    return o


def cap(name, tb, seg, first, mat, r):
    """the end of a tube: its own ring, mapped as a disc"""
    n = seg + 1
    V = [v.co.copy() for v in (tb.data.vertices[:n] if first else tb.data.vertices[-n:])]
    c = sum(V[:-1], Vector()) / seg
    P, UV, F = [], [], []
    rings = 24
    for i in range(rings + 1):
        for k in range(n):
            p = c.lerp(V[k], i / rings)
            P.append(p)
            th = 2 * math.pi * k / seg
            UV.append((0.5 + 0.44 * i / rings * math.cos(th), 0.5 + 0.42 * i / rings * math.sin(th)))
    for i in range(rings):
        for k in range(seg):
            a = i * n + k
            F.append((a, a + n, a + n + 1, a + 1) if not first else (a, a + 1, a + n + 1, a + n))
    o = mesh(name, P, F, UV)
    o.data.materials.append(M.material(mat))
    return o


def line(a, b, n=60, sag=0.0):
    a, b = Vector(a), Vector(b)
    return [a.lerp(b, i / n) - Vector((0, 0, sag * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]


def slab(name, mat, x, w=1.0, h=1.0, tilt=35, disp=1.0, n=420):
    """a roof- or bank-like panel, a little uneven"""
    c, s = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    return sheet(name, w, h, n, lambda U, V: (U + x, V * c + 0.03 * np.sin(U * 5 + x), V * s + 0.03 * np.sin(U * 3.1 + V * 4 + x) + 0.06), mat, disp)


def cloth(name, mat, x, w=0.62, h=0.75):
    """hung over a rail: folds that widen downwards"""
    def f(U, V):
        q = (V / h)
        d = 0.035 * (1 - q) + 0.012
        return (U + x + 0.02 * np.sin(V * 7 + x), d * np.sin(U * 23 + 1.5 * np.sin(V * 4 + x)) + 0.6 * d * np.sin(U * 41 + x), V + 0.06)
    return sheet(name, w, h, 360, f, mat, 0)


def stone():
    return [rock("BasaltA", 0.30, "BasaltFieldstoneA", 1, (0, 0, 0)), rock("BasaltA2", 0.17, "BasaltFieldstoneA", 4, (0.2, -0.5, 0)), rock("BasaltB", 0.30, "BasaltFieldstoneB", 2, (0.95, 0.05, 0)),
            rock("BasaltB2", 0.16, "BasaltFieldstoneB", 5, (0.95, -0.5, 0)), rock("Gneiss", 0.34, "GneissLichen", 3, (1.95, 0, 0)), rock("Gneiss2", 0.17, "GneissLichen", 6, (1.75, -0.55, 0))]


def ground():
    return [slab(m, m, i * 1.08, tilt=14, n=460) for i, m in enumerate(["MudStraw", "Peat", "ShingleShell", "AshCharcoal"])]


def roof():
    return [slab(m, m, i * 1.08, tilt=t, n=460, disp=d) for i, (m, t, d) in enumerate([("TurfBlock", 80, 1), ("LivingTurf", 35, 1), ("Moss", 35, 0.7), ("ReedThatch", 45, 1), ("HeatherThatch", 45, 1)])]


def wood():
    o, x = [], 0
    for m in ("SilverPine", "TarredPine"):
        for k in range(5):
            w = [0.19, 0.16, 0.21, 0.17, 0.18][k]
            o.append(board(f"{m}{k}", [1.1, 1.18, 1.05, 1.15, 1.1][k], w, 0.03, m, (x + w / 2, 0.012 * (k % 2), 0), len(o) + 1, -0.12))
            x += w + 0.006
        x += 0.12
    for m in ("SilverPineBoards", "TarredPineBoards"):
        o.append(slab(m, m, x, 0.9, 1.1, 83, 1, 300))
        x += 1.0
    return o


def round_():
    o = []
    for i, (m, r, l) in enumerate([("LogBarkless", 0.11, 0), ("Driftwood", 0.13, 0.10), ("BirchBark", 0.09, 0.03), ("WhaleBone", 0.075, 0.14)]):
        x = i * 0.42
        tb = tube(m, line((x, -0.45, r), (x + 0.03, 0.65, r + 0.03), 260, -0.03 if m == "WhaleBone" else 0), r, m, 200, disp=0.8, lump=l)
        o.append(tb)
        o.append(cap(m + "End", tb, 200, True, "EndGrain" if m != "WhaleBone" else m, r))
    for k in range(3):     # split billets: three-sided
        a, x = 0.075, 1.75 + 0.13 * k
        z = [0, 0, 0.09][k]
        x = [1.72, 1.90, 1.80][k]
        P = [(x - a, -0.35, z), (x + a, -0.35, z + 0.01), (x, -0.35, z + a * 1.4), (x - a, 0.05, z + 0.01), (x + a, 0.05, z), (x + 0.01, 0.05, z + a * 1.35)]
        b = mesh(f"Billet{k}", P, [(0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)], smooth=False)
        M.box_uv(b, "FreshSplitWood", along="y", seed=k)
        b.data.materials.append(M.material("FreshSplitWood"))
        o.append(b)
    return o


def small():
    o = [sheet("IronPlate", 0.30, 0.22, 700, lambda U, V: (U, V * 0.3 + 0.004 * np.sin(U * 30), V * 0.95 + 0.02 + 0.004 * np.sin(V * 40)), "HammeredIron", 1)]
    o.append(tube("IronBar", line((0.36, -0.05, 0.012), (0.42, 0.02, 0.30), 160), 0.011, "HammeredIron", 40, lump=0.12))
    for m, x, d in (("HempRope", 0.55, 0.025), ("TarredRope", 0.92, 0.030)):
        r, pts = d / 2, []
        for i in range(900):
            a = i / 900 * 2 * math.pi * 3.6
            R = 0.13 - 0.0005 * (i % 7) + 0.012 * math.sin(a * 1.3)
            pts.append((x + R * math.cos(a), R * math.sin(a), r + d * 0.93 * a / (2 * math.pi) + 0.004 * math.sin(a * 2.3)))
        o.append(M.rope(m, pts, d, m, 48, res="4K"))
    return o


def cloth_():
    return [cloth(m, m, i * 0.7) for i, m in enumerate(["Wadmal", "RawHide", "Sealskin", "TarredLeather"])]


def blend():
    """the masked bake: a mossy, sooty stone and a board with three sets each"""
    r = rock("bk", 0.32, "BasaltFieldstoneA", 1, (0, 0, 0))
    bpy.context.view_layer.objects.active = r
    r.select_set(True)
    r.data.uv_layers.new(name="Atlas")
    r.data.uv_layers.active = r.data.uv_layers["Atlas"]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")
    M.bake(r, "bake_test", os.path.join(OUT, "bake"), [
        {"set": "BasaltFieldstoneA"},
        {"set": "GneissLichen", "tile": 1.5, "mask": {"noise": (0.25, 0.48, 0.6)}, "relief": 0.4},
        {"set": "Moss", "mask": {"up": (0.45, 0.85), "noise": (0.3, 0.38, 0.58)}, "relief": -0.6},
        {"set": "SootOverlay", "mask": {"facing": ((1, -0.3, 0), 0.2, 0.9), "map": True}, "relief": 0}], 2048)
    r.data.uv_layers.remove(r.data.uv_layers[0])
    a = r.data.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
    a.data.foreach_set("color", np.ones(len(a.data) * 4, "f4"))
    b = board("vc", 1.0, 0.2, 0.03, "SilverPine", (0.7, 0, 0), 3, -0.15)      # vertex colour, factor and wet
    a = b.data.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
    vi = np.zeros(len(b.data.loops), "i4")
    b.data.loops.foreach_get("vertex_index", vi)
    z = np.array([v.co.z for v in b.data.vertices], "f4")[vi]
    c = np.clip(0.25 + z * 1.5, 0, 1)
    a.data.foreach_set("color", np.stack([c, c, c, np.ones_like(c)], 1).astype("f4").ravel())
    b.data.materials[0] = M.material("SilverPine", vcol="Col", tint=(0.9, 0.85, 0.75))
    w = board("wet", 1.0, 0.2, 0.03, "SilverPine", (0.95, 0, 0), 4, -0.15)
    w.data.materials[0] = M.material("SilverPine", wet=0.9, res="2K")
    mt = board("metres", 1.0, 0.2, 0.03, "SilverPine", (1.2, 0, 0), 4, -0.15)
    l = mt.data.uv_layers.active.data
    for q in l:
        q.uv = q.uv * M.info("SilverPine")["tile_m"]
    mt.data.materials[0] = M.material("SilverPine", uv="metres", tile=0.7, res="2K")
    return [r, b, w, mt]


G = {"stone": stone, "ground": ground, "roof": roof, "wood": wood, "round": round_, "small": small, "cloth": cloth_, "blend": blend}
VIEWS = {  # studio shot, close-ups (x, y, z, distance, azimuth, elevation)
    "stone": ("3q", [(0.1, 0, 0.2, 0.9, -20, 15), (1.95, 0, 0.2, 0.9, -20, 15)]),
    "ground": ("top", [(0.5, 0.4, 0.15, 1.0, 0, 40), (1.6, 0.4, 0.15, 1.0, 0, 40), (2.65, 0.4, 0.15, 0.9, 0, 40), (3.7, 0.4, 0.15, 0.9, 0, 40)]),
    "roof": ("front", [(0.5, 0, 0.5, 1.0, 10, 8), (1.6, 0.3, 0.35, 1.1, 0, 12), (2.7, 0.3, 0.35, 0.8, 0, 12), (3.8, 0.3, 0.35, 1.1, 0, 12), (4.8, 0.3, 0.35, 0.9, 0, 12)]),
    "wood": ("front", [(0.45, 0, 0.55, 0.9, -12, 6), (1.5, 0, 0.6, 0.9, 12, 6)]),
    "round": ("3qr", [(0, -0.3, 0.15, 0.8, 25, 25), (0.42, 0, 0.15, 0.9, 25, 35), (0.84, 0, 0.1, 0.8, 25, 35), (1.26, 0, 0.1, 0.8, 25, 35), (1.8, -0.2, 0.08, 0.7, 25, 30)]),
    "small": ("3q", [(0.15, 0, 0.12, 0.45, -15, 15), (0.58, 0, 0.05, 0.4, 0, 35), (0.92, 0, 0.05, 0.4, 0, 35)]),
    "cloth": ("front", [(0.3, 0, 0.45, 0.5, 0, 5), (1.0, 0, 0.45, 0.8, 0, 5), (1.7, 0, 0.45, 0.8, 0, 5), (2.4, 0, 0.45, 0.8, 0, 5)]),
    "blend": ("3q", [(0.1, 0, 0.25, 0.9, 20, 25)])}


def pictures(g, light="overcast,sun", res=(1280, 720), samples=48):
    import studio as S
    S.reset()
    S.cycles(res, samples)
    objs = S.load(os.path.join(OUT, g + ".glb"))
    S.ground("turf")
    for li in light.split(","):
        S.world(li)
        S.frame(objs, VIEWS[g][0])
        S.render(os.path.join(os.path.dirname(OUT), f"{g}_{li}.png"))
        for i, c in enumerate(VIEWS[g][1]):
            S.camera(c[:3], c[3], c[4], c[5], 70)
            S.render(os.path.join(os.path.dirname(OUT), f"{g}_{li}_close{i}.png"))


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    draw = "--render" in a
    li = [x[8:] for x in a if x.startswith("--light=")] or ["overcast,sun"]
    a = [x for x in a if not x.startswith("--")]
    for g in a or [k for k in G if k != "blend"]:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        M.export(os.path.join(OUT, g + ".glb"), G[g]())
        print("[samples]", g, flush=True)
        if draw:
            pictures(g, li[0])

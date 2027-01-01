"""Plants the sward (sward.py) on the land for scenes/kit.py and for the test ground: which clump grows where, how high, in which colour, by the ground's own weights (terrain/lowland.py).

    lay(TV, L, cam (x, z, height), heading, ask=..., bare=..., walls=..., soft=..., ...)   the same rules as the "ground" recipe in MANIFEST_plants.json
Bands by true distance to the camera: LOD0 to 7 m, LOD1 to 16, LOD2 to 34, LOD3 to 56 (the clumps end there), nap patches from 40 m to `reach`; from there on the land's own material (far.py)."""
import json
import math
import os
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
PL = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal", "Plants")
CAL = os.path.join(HERE, "field.json")                                                             # what a field of each kind looks like under a white sky (bake.py --field), tint 1
BANDS = ((0., 7.), (7., 16.), (16., 34.), (34., 56.))
STEP = (.345, .345, .37, .46)                                                                    # metres between the clumps of each band
KINDS = dict(lawn="abcd", pasture="abcd", meadow="abcd", rough="abcd", old="abc", tuft="abcd", napshort="abc", naplong="abc", napold="abc")
FAR_ = ((44., 90.), (90., 160.), (160., 260.)); FARSTEP = (1.95, 2.15, 2.5)                       # the nap patches and their three LODs
ROOT = (.62, .54, .46)                                                                           # the foot of a blade against its tip: brown and wet. Cycles adds the shade itself; Unreal takes the square of it (MANIFEST "ground")
LIB = {}
COUNT = [0]                                                                                       # names of their own: Blender looks for a free one in the whole list otherwise


def field():
    """x 1.06: seen from a standing man's height the field is brighter than its mean over all angles. The nap's leaves stand in the open light, those of a clump half in each other's shade"""
    J = json.load(open(CAL)) if os.path.exists(CAL) else {}; F = {k: tuple(1.06 * q for q in v) for k, v in J.items() if k[0] != "_"}
    for a, b in (("napshort", "pasture"), ("naplong", "meadow"), ("napold", "old")):
        if b in F:
            F[a] = tuple(1.3 * q for q in F[b])
    return F


def noise(x, z, wl, seed=0):
    x, z = np.asarray(x, "f8"), np.asarray(z, "f8"); a, b = math.cos(seed * 1.7 + .5), math.sin(seed * 1.7 + .5); x, z = (x * a + z * b) / wl + seed * 17.3, (z * a - x * b) / wl + seed * 5.1                # each turned its own way: one sees no rows and squares from above
    i, j = np.floor(x), np.floor(z); u, v = x - i, z - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    h = lambda a, b: np.modf(np.abs(np.sin(a * 127.1 + b * 311.7) * 43758.5453))[0]  # noqa: E731
    return ((h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v).astype("f4")


def material(NT, tint=None):
    """M_Sward: atlas x tint (COLOR_0.B) x ground (object colour; tint = (image, x0, y0, span) of the ground's own colour) x root shade (COLOR_0.A); light comes through the leaf"""
    m = bpy.data.materials.get("pl_sward_leaf")
    if m:
        return m
    m = bpy.data.materials.new("pl_sward_leaf"); m.use_nodes = True; m["sward"] = 1; t = NT(m); b = m.node_tree.nodes["Principled BSDF"]; out = m.node_tree.nodes["Material Output"]; uv = t.new("ShaderNodeUVMap").outputs[0]
    a = t.new("ShaderNodeVertexColor"); s = t.new("ShaderNodeSeparateColor"); t.link(a.outputs["Color"], s.inputs[0]); oi = t.new("ShaderNodeObjectInfo"); ground = oi.outputs["Color"]
    if tint:
        im, x0, y0, span = tint; pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; mp = t.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-x0 / span, -y0 / span, 0); mp.inputs["Scale"].default_value = (1 / span, 1 / span, 0); t.link(pos, mp.inputs[0])
        x = t.new("ShaderNodeTexImage"); x.image = im; x.extension = "EXTEND"; t.link(mp.outputs[0], x.inputs[0]); ground = t.vec("MINIMUM", t.vec("MAXIMUM", t.vec("MULTIPLY", x.outputs[0], ground), (.35,) * 3), (2.2,) * 3)
    s_mat = t.new("ShaderNodeAttribute"); s_mat.attribute_type = "OBJECT"; s_mat.attribute_name = "flat"; s_mat = s_mat.outputs["Fac"]
    k = t.mix(s.outputs[2], (.72, .77, .68, 1), (1.28, 1.23, 1.32, 1)); foot = t.mix(t.math("ADD", t.ramp(a.outputs["Alpha"], -.05, .60), s_mat), (*ROOT, 1), (1.16, 1.16, 1.12, 1)); k = t.vec("MULTIPLY", t.vec("MULTIPLY", k, ground), foot)
    tex = os.path.join(PL, "textures", "pl_grass_"); c = t.vec("MULTIPLY", t.img(tex + "diff_2k.jpg", uv), k); tr = t.vec("MULTIPLY", t.img(tex + "trans_2k.jpg", uv), k)
    t.link(c, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .58; b.inputs["Specular IOR Level"].default_value = .22; q = t.new("ShaderNodeBsdfTranslucent"); t.link(tr, q.inputs[0]); x = t.new("ShaderNodeMixShader"); x.inputs[0].default_value = .42
    t.link(b.outputs[0], x.inputs[1]); t.link(q.outputs[0], x.inputs[2]); t.link(x.outputs[0], out.inputs[0]); m.use_fake_user = True
    return m


def lib(name, NT, tint=None):
    if name not in LIB:
        was = set(bpy.data.objects); mats, pics = set(bpy.data.materials), set(bpy.data.images); bpy.ops.import_scene.gltf(filepath=os.path.join(PL if name != "mat" else os.path.join(os.path.dirname(PL), "_cache", "grass"), f"PL_sward_{name}.glb")); got = [q for q in bpy.data.objects if q not in was]; o = next(q for q in got if q.type == "MESH"); me = o.data; me.use_fake_user = True; me.name = "PL_sward_" + name
        for i in range(len(me.materials)):
            me.materials[i] = material(NT, tint)
        for q in got:
            bpy.data.objects.remove(q)
        for q in [q for q in set(bpy.data.materials) - mats if not q.users]:
            bpy.data.materials.remove(q)
        for q in [q for q in set(bpy.data.images) - pics if not q.users]:
            bpy.data.images.remove(q)
        LIB[name] = me
    return LIB[name]


def hue(x, z, rng=None):
    """the colours of a pasture: yellow-green, blue-green, dull and bright, in patches from a hand to a room; mean 1"""
    a = noise(x, z, .55, 41) * .4 + noise(x, z, 1.9, 42) * .35 + noise(x, z, 6.5, 43) * .25 - .5; b = noise(x, z, .8, 44) * .45 + noise(x, z, 3.1, 45) * .55 - .5; r = 0 if rng is None else rng.normal(0, .07, np.shape(x))
    return np.stack([(1 + a * .62 + r) * (1 + b * .55), (1 + a * .16 + r) * (1 + b * .50), (1 - a * .30 + r) * (1 + b * .50)], -1)


def eye(cam):
    """where the camera stands: scenes hand over a point of their own for the plants; the ground's fan of rings (terrain/view.py) begins half a metre round the camera itself"""
    o = next((q for q in bpy.context.scene.objects if q.name.split(".")[0] == "fan"), None)
    if o is None:
        return cam
    co = np.empty(len(o.data.vertices) * 3, "f4"); o.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3); n = next(i for i, d in enumerate(np.hypot(*(co[1:4000, :2] - co[:3999, :2]).T)) if d > .3) + 1; a, b, c = (co[i, :2].astype("f8") for i in (0, n // 2, n - 1))
    M = 2 * np.array([b - a, c - a]); p = np.linalg.solve(M, [b @ b - a @ a, c @ c - a @ a]); return float(p[0]), float(-p[1]), cam[2]


def choose(x, z, G, rng, long=0., wall=None, rank=1., lost=None):
    """-> kind (index into KINDS; -1: no grass here), height factor. G: lowland.low(..., surface='tint') at the points"""
    n = len(x); v = lambda k: np.asarray(G[k].v, "f4") * np.ones(n, "f4")  # noqa: E731
    r = rng.random((5, n)); p2 = noise(x, z, 1.3, 8) * .6 + r[4] * .4; f = noise(x, z, 3.2, 3) * .55 + noise(x, z, 9., 4) * .45; q = noise(x, z, 1.4, 51) * .55 + noise(x, z, 4.6, 52) * .45; g = noise(x, z, 2.3, 53) * .6 + noise(x, z, .7, 54) * .4
    drain = v("lip") * (1 - v("river")); rocks = noise(x, z, 1.1, 55) * .6 + noise(x, z, .45, 56) * .4; gap = np.zeros(n, bool) if lost is None else lost                     # stones show in patches of a stride, the turf between them stays whole
    other = ((v("bog") > p2) | (v("heath") > p2)) & ~gap
    no = (v("beach") > .35) | (v("cover") > .25) | (v("lip") * v("river") > .5) | (v("slope") > .98) | ((v("hag") > .4) & (r[0] < .8)) | (v("stony") * .78 > rocks) | other | ((drain > .8) & (noise(x, z, 1.7, 57) > .56))
    grazed = ((v("home") > .5) | (v("graze") > p2)) & (long <= f); dry = v("dry"); K = list(KINDS)
    k = np.where(grazed, np.where(q < .50, K.index("lawn"), K.index("pasture")), np.where(q < .52, K.index("pasture"), K.index("meadow"))); k = np.where((dry + (g - .5) * 1.3 > .80) & ~(v("home") > .5), K.index("old"), k); k = np.where((g > .74) & grazed & (r[2] < .5), K.index("old"), k)
    hi = .72 + .62 * noise(x, z, .95, 31)
    some = (k == K.index("lawn")) & (r[1] < .38); k = np.where(some, K.index("pasture"), k); hi = np.where(some, hi * .62, hi)                     # no bite is like the next: a lawn of one height is a green skin from 30 m
    thinly = gap | (v("stony") > .25); k = np.where(thinly & (k != K.index("old")), np.where(r[2] < .6, K.index("lawn"), K.index("pasture")), k); hi = np.where(thinly, hi * np.where(k == K.index("lawn"), .8, .6), hi)          # where heather or moss found no hold, or stones lie close under it: thin short turf, never a bare patch
    edge = (drain > .12) & (drain < .97); long_ = edge & (r[2] < .75); k = np.where(long_, np.where(g > .55, K.index("old"), np.where(r[3] < .55, K.index("rough"), K.index("meadow"))), k); hi = np.where(long_, .55 + .40 * r[0], hi)          # nobody mows a ditch: it hangs full of long grass
    if wall is not None:
        w = wall > .35 + .4 * r[3]; k = np.where(w & (r[2] < .85 * rank), np.where(g > .62, K.index("old"), K.index("rough")), k); hi = np.where(w, .7 + .5 * r[0], hi)
    return np.where(no, -1, k), hi


def lay(NT, L, cam, head, ask, tint, reach=260., wide=62., bare=None, walls=None, soft=None, keep=None, long=0., rank=1., near=1e9, seed=11, calm=1., other=None, lost=None):
    """tint: (image, x0, y0, span) with the ground's own colour. bare, walls, soft: functions of (x, z) -> 0..1. near: beyond this distance no clumps (pictures from the air). lost: a function of (x, z): True where a tile of heather or moss was left out"""
    t0 = time.time(); rng = np.random.default_rng(seed); x0, z0, h0 = cam; hd = math.radians(head); cw = math.cos(math.radians(wide)); up = max(h0 - L.z(x0, z0), 0.); F = field(); names = list(KINDS); got = {}; sc = bpy.context.scene.collection
    inn = lambda x, z, m: ((x - x0) * math.sin(hd) - (z - z0) * math.cos(hd)) > cw * np.hypot(x - x0, z - z0) - m  # noqa: E731

    def plant(x, z, kind, hi, lod, s=(1.0, 1.22), lift=-.004, e=.20):
        H = L.height(x, z); hx = L.height(x + e, z) - L.height(x - e, z); hy = L.height(x, z - e) - L.height(x, z + e); col = hue(x, z, rng); size = rng.uniform(*s, len(x)); yaw = rng.normal(0, .55, len(x))
        for i in range(len(x)):
            k = names[kind[i]]; ab = KINDS[k]; nm = f"{k}_{ab[rng.integers(len(ab))]}" + (f"_lod{lod}" if lod else ""); COUNT[0] += 1; o = bpy.data.objects.new(f"PL_{nm}.{COUNT[0]:06d}", lib(nm, NT, tint)); sc.objects.link(o); nrm = Vector((-hx[i] / (2 * e), -hy[i] / (2 * e), 1)).normalized(); c = F.get(k, (.05, .055, .015))
            o.matrix_world = Matrix.Translation((x[i], -z[i], float(H[i]) + lift)) @ Vector((0, 0, 1)).rotation_difference(nrm.lerp(Vector((0, 0, 1)), .25).normalized()).to_matrix().to_4x4() @ Matrix.Rotation(yaw[i], 4, "Z") @ Matrix.Diagonal((size[i], size[i], size[i] * hi[i], 1)); o.color = (*(col[i] / np.array(c)), 1); got[k] = got.get(k, 0) + 1
    for lod, ((r0, r1), st) in enumerate(zip(BANDS, STEP)):
        r1 = min(r1, near, reach); lo, hi_ = (math.sqrt(max(q * q - up * up, 0)) for q in (r0, r1))
        if r1 <= r0 or hi_ <= 0:
            continue
        m = int(hi_ / st) + 2; g = np.arange(-m, m + 1) * st; X, Z = (q.ravel() for q in np.meshgrid(x0 + g, z0 + g)); X, Z = X + rng.uniform(-.5, .5, len(X)) * st, Z + rng.uniform(-.5, .5, len(Z)) * st; edge = rng.normal(0, .06, len(X)) * hi_; r = np.hypot(X - x0, Z - z0)
        o = (r > (lo + edge if lo else 0)) & (r < hi_ + edge) & inn(X, Z, .8); X, Z = X[o], Z[o]
        if not len(X):
            continue
        b = bare(X, Z) if bare else 0 * X; o = b < rng.uniform(.10, .62, len(X)); X, Z, b = X[o], Z[o], b[o]
        if keep:
            o = np.array([bool(keep(a, d)) for a, d in zip(X, Z)], bool); X, Z, b = X[o], Z[o], b[o]
        G = ask(X, Z); k, hi = choose(X, Z, G, rng, long, walls(X, Z) if walls else None, rank, lost(X, Z) if lost else None); q = np.clip(soft(X, Z), 0, 1) if soft else 0 * X; low = 1 - .45 * q * calm; k = np.where((q > .55) & (k != names.index("rough")) & (k >= 0) & (rng.random(len(k)) < q), names.index("lawn"), k); o = k >= 0
        plant(X[o], Z[o], k[o], (hi * low)[o], lod)
        # the dark tufts the sheep leave, in companies
        n = int((2 * hi_) ** 2 * 1.5); x, z = x0 + rng.uniform(-hi_, hi_, n), z0 + rng.uniform(-hi_, hi_, n); r = np.hypot(x - x0, z - z0); o = (r > lo) & (r < hi_) & inn(x, z, .5) & (noise(x, z, 2.7, 61) * .6 + noise(x, z, .9, 62) * .4 > .50); x, z = x[o], z[o]
        if len(x):
            o = ((bare(x, z) if bare else 0 * x) < .08) & ((soft(x, z) if soft else 0 * x) < .45); x, z = x[o], z[o]
        if len(x):
            k, hi = choose(x, z, ask(x, z), rng, long); o = (k == names.index("lawn")) | (k == names.index("pasture")); x, z, hi = x[o], z[o], hi[o]; plant(x, z, np.full(len(x), names.index("tuft")), hi * rng.uniform(.6, 1.15, len(x)), lod, (.8, 1.35))
    if other:                                                                                  # daisies, buttercups and clover in companies on the short turf
        n = int((2 * 27.) ** 2 * 3.5); x, z = x0 + rng.uniform(-27, 27, n), z0 + rng.uniform(-27, 27, n); f = noise(x, z, 4., 21) * .6 + noise(x, z, 1.1, 22) * .4; o = (np.hypot(x - x0, z - z0) < math.sqrt(max(27. ** 2 - up * up, 0))) & inn(x, z, .5) & (f > .50 + .2 * rng.random(n)); x, z, f = x[o], z[o], f[o]
        if len(x):
            G = ask(x, z); k, _ = choose(x, z, G, rng, long); o = ((k == 0) | (k == 1)) & ((bare(x, z) if bare else 0 * x) < .15) & (np.asarray(G["home"].v) * np.ones(len(x)) + rng.random(len(x)) * .8 > .5); g = np.asarray(G["base"].v) * np.ones((len(x), 1)); H = L.height(x, z)
            for i in np.nonzero(o)[0]:
                me = other("PL_sward_flower_" + "abca"[int(noise(x[i], z[i], 9., 23) * 3.99)]); q = bpy.data.objects.new(f"PL_sward_flower.{i:06d}", me); sc.objects.link(q); s = rng.uniform(.8, 1.15); q.matrix_world = Matrix.Translation((x[i], -z[i], float(H[i]) - .004)) @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Diagonal((s, s, s * rng.uniform(.8, 1.3), 1)); q.color = (*(1. / np.maximum(g[i], .004)), 1)
            got["flower"] = int(o.sum())
    for lod, ((r0, r1), st) in enumerate(zip(FAR_, FARSTEP)):                                           # the nap: islands 3 m across, by the mean of what grows there
        r1 = min(r1, max(reach, 0)); lo, hi_ = (math.sqrt(max(q * q - up * up, 0)) for q in (r0, r1))
        if r1 <= r0 or hi_ <= 0:
            continue
        m = int(hi_ / st) + 2; g = np.arange(-m, m + 1) * st; X, Z = (q.ravel() for q in np.meshgrid(x0 + g, z0 + g)); X, Z = X + rng.uniform(-.45, .45, len(X)) * st, Z + rng.uniform(-.45, .45, len(Z)) * st; r = np.hypot(X - x0, Z - z0); edge = rng.normal(0, .05, len(X)) * hi_
        o = (r > lo + edge) & (r < (hi_ + edge if r1 < reach else hi_ * rng.uniform(.75, 1., len(r)))) & inn(X, Z, 1.5); X, Z = X[o], Z[o]
        if bare and len(X):
            o = np.maximum.reduce([bare(X + a, Z + d) for a, d in ((0, 0), (1.1, 0), (-1.1, 0), (0, 1.1), (0, -1.1))]) < .12; X, Z = X[o], Z[o]
        if keep and len(X):
            o = np.array([bool(keep(a, d)) for a, d in zip(X, Z)], bool); X, Z = X[o], Z[o]
        if not len(X):
            continue
        k, hi = choose(X, Z, ask(X, Z), rng, long); o = k >= 0; X, Z, k, hi = X[o], Z[o], k[o], hi[o]; to = np.array([names.index(q) for q in ("napshort", "napshort", "naplong", "naplong", "napold", "napshort")] + list(range(6, 9))); plant(X, Z, to[k], hi, lod, (.95, 1.25), -.02, 1.2)
    print("sward:", got, round(time.time() - t0), "s", flush=True); return got

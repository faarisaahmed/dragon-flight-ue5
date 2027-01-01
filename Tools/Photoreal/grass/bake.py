"""Pictures of the sward itself, taken straight from above under an even white sky: the ground's own textures (far.py).   bl.py grass/bake.py -- field | base | fine | nap | brae [--res 2048] [--samples 96]

field: how bright a field of each kind looks from above, at 45 and at 15 degrees (field.json), so that clumps, patches and ground have one colour
base:  1.6 m of what lies between the blades   fine: 4 m of planted sward   nap: 24 m of pasture with its lumps, tufts, old growth and sheep paths   brae: 48 m of a slope, trodden into steps along its contour
Every map: <name>_diff (colour over its own mean x .36, linear), _nor_gl (from the height), _arm (R open sky, G roughness, B height). Under the white sky a picture holds its own shade: the dark between the tufts is in it."""
import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import cover as C  # noqa: E402
import studio as S  # noqa: E402
import importlib.util as iu  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "terrain"))
sp = iu.spec_from_file_location("terrain_view", os.path.join(os.path.dirname(HERE), "terrain", "view.py")); TV = iu.module_from_spec(sp); sp.loader.exec_module(TV); NT = TV.NT
SCALE = .36                                                                                      # what 1 x the mean is in a _diff map (linear): the brightest tips are 2.8 times as bright
TMP = os.path.join(S.ROOT, "Data", "Photoreal", "_cache", "grass"); OUT = os.path.join(C.PL, "textures"); PAL = np.array((.050, .056, .020)); GROUND = dict(base=(.028, .027, .0115))


def white():
    w = bpy.data.worlds.new("w"); bpy.context.scene.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)


def emit(name, f):
    m = bpy.data.materials.new(name); m.use_nodes = True; t = NT(m); e = t.new("ShaderNodeEmission"); t.link(f(t), e.inputs[0]); t.link(e.outputs[0], m.node_tree.nodes["Material Output"].inputs[0]); return m


def ground(T, hf, colour, n=600, over=1.):
    """the ground under the plants, from -over to T + over"""
    g = np.linspace(-over, T + over, n); X, Y = np.meshgrid(g, g); P = np.stack([X, Y, hf(X, Y)], -1).reshape(-1, 3); a = (np.arange(n - 1)[:, None] * n + np.arange(n - 1)[None]).ravel(); me = bpy.data.meshes.new("ground"); me.from_pydata(P.tolist(), [], np.stack([a, a + 1, a + n + 1, a + n], 1).tolist())
    m = bpy.data.materials.new("ground"); m.use_nodes = True; t = NT(m); b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Specular IOR Level"].default_value = 0; colour(t, b); me.materials.append(m); o = bpy.data.objects.new("ground", me); bpy.context.scene.collection.objects.link(o)
    for p in me.polygons:
        p.use_smooth = True
    return o


def soil(t, b):
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; q = t.new("ShaderNodeTexNoise"); q.noise_dimensions = "3D"; q.inputs["Scale"].default_value = 60; q.inputs["Detail"].default_value = 8; t.link(pos, q.inputs[0]); t.link(t.mix(t.ramp(q.outputs[0], .35, .65), (.012, .008, .005, 1), (.040, .030, .017, 1)), b.inputs[0])


def based(t, b):
    """the baked base, laid out by its own tile"""
    f = os.path.join(OUT, "pl_sward_base_diff_2k.jpg")
    if not os.path.exists(f):
        b.inputs[0].default_value = (*GROUND["base"], 1); return
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; t.link(t.vec("MULTIPLY", t.img(f, t.scaled(pos, 1.6)), tuple(q / SCALE for q in GROUND["base"])), b.inputs[0])


def tiled(T, x, y, make, over=.6):
    """make(i, x, y) for each plant and for its copies over the border"""
    for i in range(len(x)):
        for a in (-T, 0, T):
            for d in (-T, 0, T):
                if -over < x[i] + a < T + over and -over < y[i] + d < T + over:
                    make(i, x[i] + a, y[i] + d)


def per(T, n, seed):
    """noise that repeats after T: n hills across"""
    r = np.random.default_rng(seed); g = r.random((n, n))

    def f(x, y):
        u, v = np.mod(np.asarray(x) / T, 1) * n, np.mod(np.asarray(y) / T, 1) * n; i, j = np.floor(u).astype(int), np.floor(v).astype(int); u, v = u - i, v - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v); i1, j1, i, j = (i + 1) % n, (j + 1) % n, i % n, j % n
        return (g[j, i] * (1 - u) + g[j, i1] * u) * (1 - v) + (g[j1, i] * (1 - u) + g[j1, i1] * u) * v
    return f


def hum(T, n, seed, spread=.45):
    """noise that repeats after T, about n hills across, with no direction of its own: waves from all sides. per() above lies on a grid, and from the air one sees its squares"""
    r = np.random.default_rng(seed); W = []
    while len(W) < 28:
        a, q = r.uniform(0, 2 * math.pi), n * .62 * r.uniform(1 - spread, 1 + spread); k = (round(q * math.cos(a)), round(q * math.sin(a)))
        if k != (0, 0):
            W.append((*k, r.uniform(0, 2 * math.pi), 1 / max(math.hypot(*k), 1) ** .5))
    s = math.sqrt(sum(w[3] ** 2 for w in W) / 2)

    def f(x, y):
        x, y = np.asarray(x, "f8") * 2 * math.pi / T, np.asarray(y, "f8") * 2 * math.pi / T; v = sum(w * np.cos(a * x + b * y + p) for a, b, p, w in W) / s; return .5 + .5 * np.tanh(v * .62)
    return f


def put(name, x, y, z, yaw, s, sz, col, nrm=(0, 0, 1)):
    o = bpy.data.objects.new("c", C.lib(name, NT)); bpy.context.scene.collection.objects.link(o); o.matrix_world = Matrix.Translation((x, y, z)) @ Vector((0, 0, 1)).rotation_difference(Vector(nrm).normalized()).to_matrix().to_4x4() @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Diagonal((s, s, sz, 1)); o.color = (*col, 1); o["flat"] = float(name == "mat")


def shoot(name, exr=True):
    sc = bpy.context.scene; sc.render.image_settings.file_format = "OPEN_EXR"; sc.render.image_settings.color_depth = "32"; f = os.path.join(TMP, name + ".exr"); sc.render.filepath = f; bpy.ops.render.render(write_still=True); im = bpy.data.images.load(f, check_existing=False); w, h = im.size; a = np.empty(w * h * 4, "f4"); im.pixels.foreach_get(a); bpy.data.images.remove(im); os.remove(f)
    return a.reshape(h, w, 4)[::-1, :, :3].copy()


def ortho(at, size, el=90., d=30.):
    c = bpy.context.scene.camera or bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    if not bpy.context.scene.camera:
        bpy.context.scene.collection.objects.link(c); bpy.context.scene.camera = c
    c.data.type = "ORTHO"; c.data.ortho_scale = size; c.data.clip_end = 200; e = math.radians(el); c.location = Vector(at) + Vector((0, -math.cos(e), math.sin(e))) * d; c.rotation_euler = (math.pi / 2 - e, 0, 0)


def maps(name, T, a, sig, k_h):
    """the three pictures of a tile and its files"""
    sc = bpy.context.scene; ortho((T / 2, T / 2, 0), T); lit = shoot(name + "_l"); vl = sc.view_layers[0]; n = sc.cycles.samples; sc.cycles.samples = 16; sc.cycles.use_denoising = False; vl.material_override = emit("z", lambda t: t.new("ShaderNodeNewGeometry").outputs["Position"]); z = shoot(name + "_z")[..., 2]; vl.material_override = None; sc.cycles.samples = n
    return finish(name, T, lit, z, sig, k_h)


def blur(a, s):
    """gaussian that runs over the border"""
    n = a.shape[0]; f = np.fft.fftfreq(n); k = np.exp(-2 * (np.pi * s) ** 2 * (f[:, None] ** 2 + f[None] ** 2)); return np.fft.ifft2(np.fft.fft2(a, axes=(0, 1)) * (k if a.ndim == 2 else k[..., None]), axes=(0, 1)).real.astype("f4")


def finish(name, T, lit, z, sig, k_h):
    n = z.shape[0]; c = T / n; mean = lit.reshape(-1, 3).mean(0); lo, hi = np.percentile(z, (.2, 99.8)); h = np.clip((z - lo) / (hi - lo), 0, 1); s = sum(blur(z, q / c) * w for q, w in sig); gy, gx = np.gradient(np.pad(s, 1, mode="wrap")); gx, gy = gx[1:-1, 1:-1] / c, -gy[1:-1, 1:-1] / c; N = np.stack([-gx * k_h, -gy * k_h, np.ones_like(gx)], -1); N /= np.linalg.norm(N, axis=-1, keepdims=True)
    lum = lit @ (.21, .72, .07); ao = np.clip(lum / np.percentile(lum, 97), 0, 1); d = np.clip(lit / mean * SCALE, 0, 1)
    save(name + "_diff", np.where(d <= .0031308, d * 12.92, 1.055 * np.maximum(d, 1e-6) ** (1 / 2.4) - .055)); save(name + "_nor_gl", N * .5 + .5); save(name + "_arm", np.stack([ao, np.full_like(ao, .93), h], -1)); info = os.path.join(HERE, "maps.json"); J = json.load(open(info)) if os.path.exists(info) else {}
    J[name] = dict(tile_m=T, height_m=[float(lo), float(hi)], mean_linear=[float(q) for q in mean], contrast=float(lum.std() / lum.mean())); json.dump(J, open(info, "w"), indent=1); print(name, J[name], flush=True)


def save(name, a):
    h, w = a.shape[:2]; im = bpy.data.images.new(name, w, h); im.colorspace_settings.name = "Non-Color"; px = np.ones((h, w, 4), "f4"); px[..., :3] = a[::-1]; im.pixels.foreach_set(px.ravel()); sc = bpy.context.scene; s = sc.render.image_settings; s.file_format, s.color_mode, s.quality, s.color_depth = "JPEG", "RGB", 93, "8"; f = os.path.join(OUT, f"{name}_{w // 1024}k.jpg"); im.filepath_raw = f; im.file_format = "JPEG"; im.save(quality=93); bpy.data.images.remove(im)


def b_base(a):
    T = 1.6; f = per(T, 9, 1); mossy = per(T, 6, 3); im = bpy.data.images.new("moss", 256, 256, float_buffer=True); im.colorspace_settings.name = "Non-Color"; g = (np.arange(256) + .5) / 256 * T; X, Y = np.meshgrid(g, g); px = np.ones((256, 256, 4), "f4"); px[..., :3] = mossy(X, Y)[..., None]; im.pixels.foreach_set(px.ravel()); im.update()

    def floor(t, b):
        soil(t, b); c = b.inputs[0].links[0].from_socket; pos = t.new("ShaderNodeNewGeometry").outputs["Position"]; q = t.new("ShaderNodeTexNoise"); q.inputs["Scale"].default_value = 260; t.link(pos, q.inputs[0]); green = t.mix(t.ramp(q.outputs[0], .3, .7), (.012, .020, .004, 1), (.046, .066, .013, 1)); k = t.math("ADD", t.img(im, t.scaled(pos, T), True), t.math("MULTIPLY", t.math("SUBTRACT", q.outputs[0], .5), .5)); t.link(t.mix(t.ramp(k, .40, .62), c, green), b.inputs[0])
    ground(T, lambda x, y: .02 * f(x, y), floor, 200, .2); rng = np.random.default_rng(2)
    n = 7                                                                                      # the square metre laid again and again, each turned: their borders lie across each other
    x, y = rng.random(n) * T, rng.random(n) * T

    def make(i, u, v):
        r = np.random.default_rng(i); k = r.uniform(.8, 1.1) ; col = np.array((.30, .27, .25)) * k * 1.; a_ = r.integers(4) * math.pi / 2; q = Matrix.Rotation(a_, 3, "Z") @ Vector((.5, .5, 0)); put("mat", u - q.x, v - q.y, .004 + .012 * r.random(), a_, 1., 1., col)
    tiled(T, x, y, make, .9); maps("pl_sward_base", T, a, ((.004, .5), (.015, 1.)), 1.)


def b_field(a):
    out, curve = {}, {}; sc = bpy.context.scene; sc.render.resolution_x, sc.render.resolution_y = 384, 256
    for k in C.KINDS:
        rng = np.random.default_rng(4); T = 4.2; st = .13 if k == "tuft" else 1.95 if k.startswith("nap") else C.STEP[0]; T = 12. if k.startswith("nap") else T; ground(T, lambda x, y: 0 * x, based, 4, 0.); n = int(T / st) + 1; X, Y = (q.ravel() for q in np.meshgrid(np.arange(n) * st, np.arange(n) * st)); X, Y = X + rng.uniform(-.5, .5, len(X)) * st, Y + rng.uniform(-.5, .5, len(X)) * st
        for x, y in zip(X, Y):
            put(f"{k}_{C.KINDS[k][rng.integers(len(C.KINDS[k]))]}", x, y, 0, rng.normal(0, .55), (s := rng.uniform(1., 1.22)), s * rng.uniform(.72, 1.34), (1, 1, 1))
        v = []
        for el in (90, 45, 15):
            ortho((T / 2, T / 2, .0), 3. if k.startswith("nap") else .8, el); v.append(shoot("f").reshape(-1, 3).mean(0))
        v = np.array(v); out[k] = [round(float(q), 5) for q in v.mean(0)]; curve[k] = [[round(float(q), 3) for q in r / v.mean(0)] for r in v]; print(k, out[k], "90/45/15", curve[k], flush=True)
        for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
            bpy.data.objects.remove(o)
    out["_curve"] = curve; json.dump(out, open(C.CAL, "w"), indent=1)


def b_fine(a):
    T = 4.; F = C.field(); hill = per(T, 7, 1); f2 = per(T, 3, 2); f3 = per(T, 11, 3); hf = lambda x, y: .05 * hill(x, y) + .03 * f2(x, y); ground(T, hf, based, 400); rng = np.random.default_rng(6); st = .335; n = int(T / st); w = T / n  # noqa: E731
    X, Y = (q.ravel() for q in np.meshgrid(np.arange(n) * w, np.arange(n) * w)); X, Y = X + rng.uniform(-.5, .5, len(X)) * w, Y + rng.uniform(-.5, .5, len(X)) * w; q, g = f2(X, Y), f3(X, Y); K = np.where(q < .40, "lawn", np.where(g > .80, "old", "pasture")); m = 34; X, Y, K = np.r_[X, rng.random(m) * T], np.r_[Y, rng.random(m) * T], np.r_[K, np.repeat("tuft", m)]; ph, sv = [per(T, k, 20 + k) for k in (3, 8, 13)], rng.random((len(X), 4))

    def make(i, x, y):
        k = K[i]; a1, a2, a3 = (p(x, y) - .5 for p in ph); r = sv[i]; col = PAL / np.array(F[k]) * np.array((1 + .5 * a1 + .3 * a3, 1 + .12 * a1, 1 - .25 * a1)) * (1 + .5 * a2 + .15 * (r[0] - .5)); s = 1 + .22 * r[1]; put(f"{k}_{C.KINDS[k][int(r[2] * len(C.KINDS[k]))]}", x, y, float(hf(x, y)), (r[3] - .5) * 2.2, s, s * (.72 + .62 * ph[2](x, y)), col)
    tiled(T, X, Y, make); maps("pl_sward_fine", T, a, ((.012, .6), (.05, .8)), .9)


def pasture(T, seed, K, X, Y, hf, step=lambda x, y: (0, 0), lod=1, gap=None):
    """plants the points of a tile; hue in patches, as on the land"""
    F = C.field(); n = max(3, int(T / 1.9)); ph = [per(T, q, seed + 20 + i) for i, q in enumerate((max(3, int(T / 6.5)), n, int(T / .6), int(T / .95)))]; sv = np.random.default_rng(seed + 9).random((len(X), 4)); L = "_lod1" if lod else ""

    def make(i, x, y):
        k = K[i]; a1, a2, a3, a4 = (p(x, y) - .5 for p in ph); r = sv[i]; h = (a1 * .3 + a2 * .35 + a3 * .35); b = a4 * .5 + a1 * .4; g = 1. if gap is None else gap[i]; col = PAL / np.array(F[k]) * np.array((1 + .75 * h, 1 + .15 * h, 1 - .3 * h)) * (1 + .6 * b + .2 * (r[0] - .5)); s = 1 + .22 * r[1]
        put(f"{k}_{C.KINDS[k][int(r[2] * len(C.KINDS[k]))]}{L}", x, y, float(hf(x, y)), (r[3] - .5) * 2.2, s, s * (.72 + .62 * (a3 + .5)) * g, col, (*step(x, y), 1))
    tiled(T, X, Y, make)


def grid(T, st, rng):
    n = int(T / st); w = T / n; X, Y = (q.ravel() for q in np.meshgrid(np.arange(n) * w, np.arange(n) * w)); return X + rng.uniform(-.5, .5, len(X)) * w, Y + rng.uniform(-.5, .5, len(X)) * w


def b_nap(a):
    """pasture on easy ground: tussocks and hollows of 0.7 to 5 m that run into each other, high in some places and hardly there in others, old growth on the lumps, short grass in between, sheep paths a foot wide"""
    T = 24.; rng = np.random.default_rng(8); l1, l2, l3, l4 = hum(T, 22, 1, .6), hum(T, 11, 2, .6), hum(T, 4, 3), hum(T, 42, 4, .6); w1, w2 = per(T, 3, 5), per(T, 9, 6); path = lambda x, y: np.clip(1 - np.abs(w1(x, y) + .16 * (w2(x, y) - .5) - .52) / .011, 0, 1)  # noqa: E731
    sm = lambda v, p, q: np.clip((v - p) / (q - p), 0, 1) ** 2 * (3 - 2 * np.clip((v - p) / (q - p), 0, 1))  # noqa: E731
    hf = lambda x, y: (.13 * sm(l1(x, y), .15, 1.) + .05 * l4(x, y)) * (.25 + 1.5 * sm(l3(x, y), .1, .9)) + .15 * l2(x, y) - .05 * path(x, y)  # noqa: E731
    ground(T, hf, based, 900, .5); X, Y = grid(T, .35, rng); m, r = l3(X, Y) * .6 + l2(X, Y) * .4, rng.random(len(X)); lump = l1(X, Y) * .75 + .25 * r; K = np.where(lump > .64, np.where(m + .3 * (r - .5) > .52, "old", "meadow"), np.where(lump > .38, "pasture", "lawn")); p = path(X, Y); o = p < .25 + .5 * r; X, Y, K, p = X[o], Y[o], K[o], p[o]
    m = 620; tx, ty = rng.random(m) * T, rng.random(m) * T; q = l2(tx, ty) > .5; X, Y, K, p = np.r_[X, tx[q]], np.r_[Y, ty[q]], np.r_[K, np.repeat("tuft", q.sum())], np.r_[p, 0 * tx[q]]; e = .15
    pasture(T, 3, K, X, Y, hf, lambda x, y: (float(hf(x - e, y) - hf(x + e, y)) / e / 2, float(hf(x, y - e) - hf(x, y + e)) / e / 2), gap=1 - .5 * p); maps("pl_sward_nap", T, a, ((.05, .45), (.15, .55), (.40, .45)), 1.1)


def b_brae(a):
    """a steep pasture, trodden into steps along its contour (v = up the slope): grass hangs over the edge of each, dark under it, broken and forked"""
    T = 48.; rng = np.random.default_rng(9); n5, n1, n2, n3, n4, l1, l2 = (hum(T, q, s, .6) for q, s in ((71, 7), (7, 1), (19, 2), (5, 3), (40, 4), (52, 5), (13, 6)))
    ph = lambda x, y: (y / T * 34 + 2.8 * n1(x, y) + 1.3 * n2(x, y) + .34 * n4(x, y) + .12 * n5(x, y)) % 1.; on = lambda x, y: np.clip((n2(x, y) * .35 + n3(x, y) * .25 + n4(x, y) * .25 + n5(x, y) * .15 - .47) / .17, 0, 1)  # noqa: E731
    rise = lambda x, y: np.clip(1 - np.abs(ph(x, y) - .14) / .14, 0, 1) * on(x, y)  # noqa: E731        the riser, a hand wide, under the lip of the next step
    hf = lambda x, y: on(x, y) * (.28 * np.clip((ph(x, y) - .14) / .10, 0, 1) - .28 * np.clip((ph(x, y) - .24) / .76, 0, 1)) + .12 * l1(x, y) + .10 * l2(x, y)  # noqa: E731
    ground(T, hf, based, 1200, .5); X, Y = grid(T, .37, rng); r = rng.random(len(X)); q, w, lump = rise(X, Y), l2(X, Y), l1(X, Y); f = ph(X, Y); K = np.where((f > .24) & (f < .52) & (on(X, Y) > .5), np.where(w + .3 * (r - .5) > .58, "old", "meadow"), np.where(lump * .6 + r * .4 > .62, "meadow", np.where(w < .42, "lawn", "pasture"))); o = q < .10 + .5 * r * r; e = .15
    pasture(T, 4, K[o], X[o], Y[o], hf, lambda x, y: (float(hf(x - e, y) - hf(x + e, y)) / e / 2, float(np.clip(hf(x, y - e) - hf(x, y + e), -.2, .2)) / e / 2 - .25), gap=1 - .6 * q[o]); maps("pl_sward_brae", T, a, ((.08, .4), (.20, .6), (.45, .4)), .8)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("what", nargs="+"); ap.add_argument("--res", type=int, default=2048); ap.add_argument("--samples", type=int, default=96); a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:]); os.makedirs(TMP, exist_ok=True)
    for w in a.what:
        S.reset(); C.LIB.clear(); sc = S.cycles((a.res, a.res), a.samples); sc.render.use_persistent_data = False; sc.cycles.max_bounces = 6; sc.render.film_transparent = False; sc.view_settings.view_transform = "Raw"; sc.view_settings.look = "None"; white(); globals()["b_" + w](a)


if __name__ == "__main__":
    main()

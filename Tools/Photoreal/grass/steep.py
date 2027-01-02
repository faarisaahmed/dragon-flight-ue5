"""Steep grassland within 300 m of the camera, as it is on the Faroes (reference: _refs/terrain/kallur2.jpg, _refs/plants/pasture_faroe_slope.jpg): single short steps in the turf, none on loose stones, humps a stride
wide, scars of bare earth under some of the lips, stones one by one and in companies, and the tufts and nap of grass/cover.py hanging on all of it. Used by scenes/kit.py (Ground.relief, Ground.mesh, dress()).

  noises()   the noise that draws the borders of the covers, seen from the side the slope faces: kept per point of the ground's mesh ("nf", "ng"), because the shader has no room to work it out.
             In the game there is room: three lookups of T_RockNoise (one shared sampler), blended by the same weights
  shape()    the relief: metres to add to the height map (in the game: displacement of the landscape within 300 m, or its normal alone on the Mac mini)
  scree(), tongue(), steps(), place()   its parts: where stones lie open, where they gather, the steps one by one, and what single places have of their own (PLACES)
  refine()   cuts the steep quads of the ground's fan up finely enough to carry it
  dress()    plants and stones
Flat and gentle ground (slope under .42) gets nothing from here: it stays as it was."""
import math
import os

import bpy
import numpy as np
from mathutils import Matrix, Vector

FAR = 400.                                                                                       # metres from the eye; the last 60 fade
OFF = bool(os.environ.get("OLDSTEEP"))


def ss(v, a, b):
    t = np.clip((np.asarray(v, "f4") - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def vn(x, z, wl, seed):
    """smooth noise, 0..1, each seed turned its own way"""
    a, b = math.cos(seed * 1.9 + .4), math.sin(seed * 1.9 + .4); x, z = (x * a + z * b) / wl + seed * 13.7, (z * a - x * b) / wl + seed * 7.9; i, j = np.floor(x), np.floor(z); u, v = x - i, z - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    h = lambda p, q: np.modf(np.abs(np.sin(p * 127.1 + q * 311.7) * 43758.5453))[0]  # noqa: E731
    return ((h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v).astype("f4")


def noises(fx, lowland, x, z, h, gx, gz):
    """-> f1 f2 f3 g1 g2 and how much of them counts (0 under a slope of .5): T_RockNoise at 9 and 2.1 m, laid on the slope from the south and from the east. z h in metres; up the slope a step of 1 m is .74 m of height"""
    c = fx.Arrays(); s = np.hypot(gx, gz); w = ss(s, .50, .78); out = np.zeros((len(x), 6), "f4"); out[:, :5] = .5; q = np.nonzero(w > 0)[0]
    if not len(q):
        return out
    N = os.path.join(lowland.GR, "Rock", "T_RockNoise.png"); kx, ky = np.abs(gx[q]) ** 4 + 1e-6, np.abs(gz[q]) ** 4 + 1e-6; kx, ky = kx / (kx + ky), ky / (kx + ky); back = 1 / np.sqrt(kx * kx + ky * ky); v = np.asarray(h, "f8")[q] * 1.35
    for k, (m, o, n) in enumerate(((lowland.P["noise"][2], .29, 3), (lowland.P["noise"][3], .71, 2))):
        a = c.tex(N, np.asarray(-z, "f8")[q] / m + o + .31, v / m + o * .37); b = c.tex(N, np.asarray(x, "f8")[q] / m + o, v / m + o * .37 + .47)
        for i in range(n):
            out[q, k * 3 + i] = np.clip(.5 + ((a[i + 1].v - .5) * kx + (b[i + 1].v - .5) * ky) * back, 0, 1)
    out[:, 5] = w; return out


# single places that need something of their own (x, z, radius in metres):
#   broken  the turf has slid and hangs in clods on sheer ground, with stones and earth between     fine   the grass is short and thin, as it is where the wind and the sheep keep it down
#   bushy   heather stands up as bushes on gentle ground too                                        brown  of all bushes of heather there a third stays, browner and pinker, of mixed size
#   green   the painted rock and grey between the clods is turf and earth, all but a few ribs (the colour of the ground alone, not its shape)
#   earth   more scars of bare earth     small  small tufts close together, dark and straw by turns (lum: how pale; straw: last year's grass alone)     stones  more of them     ling  low drifts and bushes of heather, brown and in flower, with straw between
# The last four are sown by own(), with dice of their own: nothing else in the picture moves, and a picture without these places is the same as before
PLACES = (dict(at=(70., -2398., 16.), broken=1., green=1., small=.9),                          # right of the crag at Vardvik harbour: a bare, streaked strip at 60 degrees
          dict(at=(346., -1640., 22.), fine=1.),                                                # the dark bank below the farms of Vardvik
          dict(at=(350., -1638., 23.), earth=1., small=1., stones=1.),                           # the same, as far as it lies in the shade
          dict(at=(357., -1642., 9.), small=1., lum=2.7, straw=1., stones=.8),                  # its deepest hollow: only pale straw, or nothing shows in the shade
          dict(at=(462., -1546., 15.), bushy=1.),                                                # heath by the path there, seen almost along the ground from the air: standing bushes break its long strokes
          dict(at=(468., -1549., 23.), brown=1., ling=.85),
          dict(at=(430., -1541., 18.), ling=1.))                                                 # heath below that path


def place(k, x, z):
    """0..1: how much of k a point gets from PLACES, with an uneven rim"""
    v = np.zeros(np.shape(x), "f4")
    for p in PLACES:
        if k in p:
            d = np.hypot(x - p["at"][0], z - p["at"][1]) / p["at"][2]
            if d.size and d.min() < 1.2:
                v = np.maximum(v, p[k] * (1 - ss(d + .5 * (vn(x, z, 5., 81) - .5), .8, 1.05)))
    return v


def scree(x, z, h, gx, gz):
    """1 where stones or bare rock lie open (the same borders as terrain/lowland.py draws, a little wider), 0 on turf. No sheep ever trod a step there"""
    import fx
    import lowland
    x, z = np.asarray(x, "f8"), np.asarray(z, "f8"); c = fx.Arrays(); X = lambda v: fx.X(c, v); M = lowland.maps(c, X(x), X(-z)); n = noises(fx, lowland, x, z, h, gx, gz); N = os.path.join(lowland.GR, "Rock", "T_RockNoise.png"); w = n[:, 5]  # noqa: E731
    m, f, g = (c.tex(N, x / k + o, -z / k + o * .37) for k, o in zip(lowland.P["noise"][1:], (.57, .29, .71))); mix = lambda p, q: p.v * (1 - w) + q * w  # noqa: E731
    f2, f3, g1 = mix(f[2], n[:, 1]), mix(f[3], n[:, 2]), mix(g[1], n[:, 3]); st = np.asarray(M["stony"].v)
    return np.maximum(ss(st + (m[3].v - .5) * .85 + (f2 - .5) * .55 + (g1 - .5) * .20, .34, .50), ss(st + (f3 - .5) * .5 + (m[1].v - .5) * .4, .55, .72))


def tongue(x, z, gx, gz):
    """0..1: where loose stones gather, in strips two or three metres wide that run down the slope for a dozen"""
    q = np.maximum(np.hypot(gx, gz), 1e-3); return np.clip(.5 + 1.9 * (sum(vn(x + k * gx / q, z + k * gz / q, 2.7, 71) for k in (-6.4, -3.2, 0., 3.2, 6.4)) / 5 - .5) + .5 * (vn(x, z, .8, 72) - .5), 0, 1)


def steps(x, z, gx, gz):
    """-> metres, and how much the front shows. Steps one by one, each where the draw put it: 1 to 4 m long, 6 to 16 cm high, bent with the slope (up and along are those of the point itself), never in rows. Patches of 10 to 60 m have them, others none"""
    q = np.maximum(np.hypot(gx, gz), 1e-3); ux, uz = gx / q, gz / q; d, front = np.zeros(x.shape, "f4"), np.zeros(x.shape, "f4"); wob = .55 * (vn(x, z, 1.5, 61) - .5) + .20 * (vn(x, z, .5, 62) - .5)
    for n, (cell, turn) in enumerate(((4.4, .5), (6.3, 1.5), (8.7, 2.6))):
        a, b = math.cos(turn), math.sin(turn); i, j = np.floor((x * a + z * b) / cell), np.floor((z * a - x * b) / cell)
        for p in (-1, 0, 1):
            for r in (-1, 0, 1):
                I, J = i + p, j + r; rnd = lambda k, o=slice(None): np.modf(np.abs(np.sin(I[o] * 127.1 + J[o] * 311.7 + k * 74.7 + n * 19.3) * 43758.5453))[0]  # noqa: E731,B023
                o = np.nonzero(rnd(1) < .62)[0]
                if not len(o):
                    continue
                U, V = (I[o] + .5 + .9 * (rnd(2, o) - .5)) * cell, (J[o] + .5 + .9 * (rnd(3, o) - .5)) * cell; xc, zc = U * a - V * b, U * b + V * a; dx, dz = x[o] - xc, z[o] - zc; L = .5 + 1.5 * rnd(4, o) ** 1.5; t = dx * -uz[o] + dz * ux[o]; k = (np.abs(t) < L) & (np.abs(dx * ux[o] + dz * uz[o]) < 2.2)
                if not k.any():
                    continue
                o, xc, zc, dx, dz, L, t = o[k], xc[k], zc[k], dx[k], dz[k], L[k], t[k]; some = ss(.42 * vn(xc, zc, 61., 23) + .33 * vn(xc, zc, 27., 5) + .25 * vn(xc, zc, 9., 6), .47, .60); u = dx * ux[o] + dz * uz[o] + wob[o] + (rnd(5, o) - .5) * .5 * t + (rnd(6, o) - .5) * .34 * t * t / L
                H = (.06 + .10 * rnd(7, o)) * some * (1 - ss(np.abs(t) / L, .35, 1.)); F, T = .12 + .10 * rnd(8, o), .40 + .55 * rnd(9, o); v = np.where(u < 0, u / F, u / T); w = H * np.interp(v, (-3.5, -1., 0., 1., 1.8), (0., -.25, .5, -.5, 0.)); d[o] += w; front[o] = np.maximum(front[o], ss(v, -1.7, -.9) * (1 - ss(v, -.1, .12)) * H / .11)
    return d, np.minimum(front, 1.)


def shape(x, z, h, s, dist=0., parts=False, g=None, own=True):
    """metres to add to the height map h (slope s, its two parts g = dh/dx, dh/dz) at x, z; parts: and (how much the front of a step shows, bare earth, hollow - .. + hump). own=False: without the earth of PLACES, for what was sown before it was there"""
    x, z = np.asarray(x, "f8"), np.asarray(z, "f8"); h, s = np.asarray(h, "f8"), np.asarray(s, "f4"); near = 1 - ss(dist, FAR - 60, FAR); on = ss(s, .42, .62) * (1 - ss(s, 2.5, 3.3)) * near; out = np.zeros(x.shape, "f4"); K = np.zeros((*x.shape, 3), "f4"); q = np.nonzero(on > 0)
    if not len(q[0]):
        return (out, K) if parts else out
    x, z, h, s, on, gx, gz = x[q], z[q], h[q], s[q], on[q], np.asarray(g[0], "f8")[q], np.asarray(g[1], "f8")[q]; bk, ea = place("broken", x, z), place("earth", x, z) if own else 0.; loose = scree(x, z, h, gx, gz) * (1 - .8 * bk); turf = (1 - loose) * (1 - ss(s, 1.05 + .9 * bk, 1.35 + .9 * bk)); step, front = np.zeros(x.shape, "f4"), np.zeros(x.shape, "f4"); k = np.nonzero(turf > .02)[0]
    if len(k):
        step[k], front[k] = steps(x[k], z[k], gx[k], gz[k]); step, front = step * turf, front * turf
    # the turf between them is never even: humps of half a metre to three. Loose stones lie smoother, in low tongues down the slope
    l1, l2, l3, l4 = vn(x, z, 3.1, 8) - .5, vn(x, z, 1.35, 9) - .5, vn(x, z, .62, 10) - .5, vn(x, z, 7., 14) - .5; hump = (.42 * l4 + .36 * l1 + .25 * l2 + .12 * l3) * (1 + .7 * bk + .5 * ea); k = np.nonzero(loose > .02)[0]; hump[k] += loose[k] * (.16 * (tongue(x[k], z[k], gx[k], gz[k]) - .5) - .35 * hump[k])
    # scars: the lip has broken off and the earth shows, a hand deep
    sc = ss(.42 * vn(x, z, 3.3, 11) + .26 * vn(x, z, 1.05, 12) + .12 * vn(x, z, .4, 19) + .30 * (.28 + .72 * front) + .09 * bk + .10 * ea, .715, .775) * np.maximum(ss(vn(x, z, 19., 13), .38, .58), np.maximum(bk, ea)) * (1 - loose); out[q] = on * (step + hump * ss(s, .45, .8) - .16 * sc)
    K[..., 0][q] = front * on; K[..., 1][q] = sc * on; K[..., 2][q] = on * (1.1 * l1 + .9 * l2 + .5 * l3) * .8; return (out, K) if parts else out


def grid(L, K, cam, eye, fov, fine):
    """the rings and rays of terrain/view.py's fan"""
    x, z, head = cam[0], cam[1], math.radians(cam[3]); up = max(eye - float(L.at(L.h, [x], [z])[0]), 1.2); R, r = [], .5
    while r < L.e * .49:
        R.append(r); d = math.hypot(r, up); r += fine * d * min(d / up, 2.6)
    half = math.radians(min(fov / 2 + 9, 80)); return np.array(R), np.arange(-half, half + fine, fine) + head, up


def refine(L, K, cam, eye, fov, fine, own=None, ku=6, kv=3):
    """the steep quads of the fan within FAR, each cut into ku x kv. Their rim keeps the line of the coarse quads beside them, so no gap opens"""
    o = next(q for q in bpy.context.scene.objects if q.name.split(".")[0] == "fan"); me = o.data; R, A, up = grid(L, K, cam, eye, fov, fine); nj, ni = len(R), len(A); n = len(me.vertices)
    if n != nj * ni or len(me.loops) != 4 * len(me.polygons):
        print("steep: the fan has changed, left as it is", flush=True); return
    co = np.empty(n * 3, "f4"); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3); bn = np.empty(n * 3, "f4"); me.attributes["bn"].data.foreach_get("vector", bn); bn = bn.reshape(-1, 3); Q = np.empty(len(me.loops), "i4"); me.loops.foreach_get("vertex_index", Q); Q = Q.reshape(-1, 4)
    s = np.hypot(bn[:, 0], bn[:, 1]) / np.maximum(bn[:, 2], .05); d = np.hypot(np.repeat(R, ni), up); z_ = (s > .40) & (d > 16.) & (d < FAR + 8) & (co[:, 2] > 6.) & (co[:, 2] < 330.); pick = z_[Q].all(1); P = Q[pick]; mat = me.materials[0]
    if not len(P):
        L.steep = None; return
    f0 = P.min(1); J, I = f0 // ni, f0 % ni; turn = np.cross(co[P[0, 1]] - co[P[0, 0]], co[P[0, 3]] - co[P[0, 0]])[2] < 0
    W = (ni - 1) * kv + 1; b, a = np.meshgrid(np.arange(kv + 1), np.arange(ku + 1)); ids = (J[:, None] * ku + a.ravel()[None]) * W + I[:, None] * kv + b.ravel()[None]; uq, inv = np.unique(ids, return_inverse=True); inv = inv.reshape(ids.shape); jj, ii = uq // W, uq % W; m = np.zeros((nj + 1, ni + 1), bool); m[J + 1, I + 1] = True; out = lambda dj, di: ~m[np.clip(J + 1 + dj, 0, nj), np.clip(I + 1 + di, 0, ni)]; e = np.zeros(ids.shape, bool)  # noqa: E731
    for g, t in ((a.ravel() == 0, out(-1, 0)), (a.ravel() == ku, out(1, 0)), (b.ravel() == 0, out(0, -1)), (b.ravel() == kv, out(0, 1))):
        e |= t[:, None] & g[None]
    rim = np.zeros(len(uq), bool); rim[inv[e]] = True; fj, fi = jj / ku, ii / kv; j0, i0 = np.minimum(fj.astype(int), nj - 2), np.minimum(fi.astype(int), ni - 2); u, v = (fj - j0)[:, None], (fi - i0)[:, None]; at = lambda G: G[j0 * ni + i0] * (1 - u) * (1 - v) + G[(j0 + 1) * ni + i0] * u * (1 - v) + G[j0 * ni + i0 + 1] * (1 - u) * v + G[(j0 + 1) * ni + i0 + 1] * u * v  # noqa: E731
    C = at(co); X, Z = C[:, 0].astype("f8"), -C[:, 1].astype("f8"); dd = np.hypot(X - cam[0], Z - cam[1]); h = np.concatenate([sum(L.relief(X[k:k + 400000], Z[k:k + 400000], np.hypot(dd[k:k + 400000], up))) for k in range(0, len(X), 400000)]); C[:, 2] = np.where(rim, C[:, 2], h)
    k = np.arange((ku + 1) * (kv + 1)).reshape(ku + 1, kv + 1); q = inv[:, np.stack([k[:-1, :-1], k[:-1, 1:], k[1:, 1:], k[1:, :-1]], -1).reshape(-1, 4)].reshape(-1, 4); w = np.cross(C[q[0, 1]] - C[q[0, 0]], C[q[0, 3]] - C[q[0, 0]])[2]; q = q[:, ::-1] if w < 0 else q; B = at(bn); B /= np.linalg.norm(B, axis=1, keepdims=True)
    gr = place("green", X, Z)                                                                     # the painted rock begins at a rise of 1.36: there the material is told of a gentler slope, all but a few ribs
    if gr.any():
        e = np.hypot(B[:, 0], B[:, 1]) / np.maximum(B[:, 2], .05); w = np.minimum(e, 1.10 + .55 * ss(.6 * vn(X, Z, 3.3, 101) + .4 * vn(X, Z, 1.1, 102), .60, .74)) * gr + e * (1 - gr); B[:, :2] *= (w / np.maximum(e, .05))[:, None]; B /= np.linalg.norm(B, axis=1, keepdims=True)
    # (its name begins with PL_ so that scenes.py does not take the steps for shelves and set sea birds on them, and kit.shed() leaves it whole)
    rest = Q[~pick]; new = PQ(K)("fan", co, rest, [mat], attrs=[("bn", bn)]); bpy.data.objects.remove(o); bpy.data.meshes.remove(me); new.name = new.data.name = "fan"; fine_ = PQ(K)("PL_ground_steep", C, q, [own or mat], attrs=[("bn", B)]); mark(L, fine_); L.steep = (X, Z, C[:, 2], np.hypot(B[:, 0], B[:, 1]) / np.maximum(B[:, 2], .05)); print("steep ground:", len(P), "quads of the fan ->", len(q), flush=True)


def PQ(K):
    return K.PATHS.quads


def mark(L, o):
    """the noises and the steps at each point of a mesh of the ground, for the material: nf = f1 f2 f3, ng = g1 g2 weight, st = front of a step, earth, hump"""
    import fx
    import lowland
    me = o.data; n = len(me.vertices); co = np.empty(n * 3, "f4"); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3); x, z = co[:, 0].astype("f8"), -co[:, 1].astype("f8"); gx, gz = L.at(L.gx, x, z), L.at(L.gz, x, z); s = np.hypot(gx, gz); q = np.nonzero(s > .40)[0]; A = np.zeros((n, 3), "f4"); B = np.zeros((n, 3), "f4"); S = np.zeros((n, 3), "f4"); c = L.eye_ or (0, 0, 0)
    for k in range(0, len(q), 400000):
        e = q[k:k + 400000]; b = L.base(x[e], z[e]); N = noises(fx, lowland, x[e], z[e], b, gx[e], gz[e]); gr = place("green", x[e], z[e]); N[:, 1] -= .40 * gr; N[:, 2] -= .30 * gr; N[:, 3] -= .30 * gr; N[:, :5] = np.maximum(N[:, :5], 0) if gr.any() else N[:, :5]; A[e], B[e] = N[:, :3], N[:, 3:]; S[e] = shape(x[e], z[e], b, s[e], np.hypot(np.hypot(x[e] - c[0], z[e] - c[1]), c[2] - b) if L.eye_ else 0., True, (gx[e], gz[e]))[1]
    for k, v in (("nf", A), ("ng", B), ("st", S)):
        me.attributes.new(k, "FLOAT_VECTOR", "POINT").data.foreach_set("vector", v.ravel())


# ------------------------------------------------------------------------------------------------ what stands on it
STONES = ("boulder_angular_a", "boulder_sea_a", "boulder_split_a", "boulder_angular_b", "boulder_sea_b", "boulder_split_b")


def pale(K, name):
    """a stone that has lain in the open for centuries: crusted with grey lichen on top, dark and mossy at its foot, each one different (in the game: a material instance with a random number for each instance)"""
    got = []
    for me, mw in K.base(name):
        me = me.copy(); got.append((me, mw))
        for i, m in enumerate(me.materials):
            k = "steepstone_" + m.name.split(".")[0]; q = bpy.data.materials.get(k)
            if q is None:
                q = m.copy(); q.name = k; t = K.TV.NT(q); b = next(n for n in q.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); c = b.inputs["Base Color"]; g = t.new("ShaderNodeNewGeometry"); s = t.new("ShaderNodeSeparateXYZ"); t.link(g.outputs["Normal"], s.inputs[0]); r = t.new("ShaderNodeObjectInfo").outputs["Random"]
                if c.links:
                    crust = t.math("MULTIPLY", t.ramp(t.math("ADD", t.math("MULTIPLY", s.outputs[2], .55), t.math("MULTIPLY", K.noise_node(t, g.outputs["Position"], .16, 5), .9)), .66, 1.02), t.math("ADD", .35, t.math("MULTIPLY", r, .6))); col = t.vec("SCALE", c.links[0].from_socket, scale=t.math("ADD", 1.0, t.math("MULTIPLY", r, .6))); t.link(t.mix(crust, col, (.118, .116, .098, 1.)), c)
            me.materials[i] = q
    return got


def dress(L, K, seed=21, most=70000):
    """tufts, nap and stones on the slopes in front of the camera, by the ground's own weights. Asks for nothing of the scene: call it last"""
    if L is None or L.seen_ is None or OFF or getattr(L, "dressed", False):
        return
    L.dressed = True; SW, fx, lowland, TV = K.SW, K.fx, K.lowland, K.TV; cam, fov = L.seen_; cx, cz, ey, head = cam; rng = np.random.default_rng(seed); c = fx.Arrays(); half = math.radians(min(fov / 2 + 4, 85)); hd = math.radians(head); sc = bpy.context.scene.collection; got = {}; names = list(SW.KINDS)
    bare = lambda x, z: np.maximum(L.worn(x, z) if L.wear is not None else 0 * x, np.clip(L.floor.at(x, z), 0, 1) if L.wear is not None and L.floor is not None else 0 * x)  # noqa: E731

    def ask(x, z):
        b = L.base(x, z); gx, gz = L.at(L.gx, x, z), L.at(L.gz, x, z); s = np.hypot(gx, gz); G = lowland.low(c, fx.X(c, x), fx.X(c, -z), fx.X(c, b), fx.X(c, s), fx.X(c, np.zeros(x.shape, "f4")), surface="tint", side=noises(fx, lowland, x, z, b, gx, gz)); G["slope"] = fx.X(c, s); return G, s, b, gx, gz

    def sow(per, r0, r1, lo=.5, hi=2.5):
        """points: per square metre of the slope's own face, r0..r1 from the eye, on slopes lo..hi that face the camera or nearly so"""
        n = int(per * half * (r1 * r1 - r0 * r0) * 1.5); X, Z = [], []
        for k in range(0, n, 500000):
            m = min(500000, n - k); r = np.sqrt(rng.uniform(r0 * r0, r1 * r1, m)); a = hd + rng.uniform(-half, half, m); x, z = cx + r * np.sin(a), cz - r * np.cos(a); gx, gz = L.at(L.gx, x, z), L.at(L.gz, x, z); s = np.hypot(gx, gz); h = L.at(L.h, x, z); q = np.sqrt(1 + s * s); see = (-gx * (cx - x) - gz * (cz - z) + (ey - h)) / (q * np.sqrt((x - cx) ** 2 + (z - cz) ** 2 + (h - ey) ** 2))
            o = (s > lo) & (s < hi) & (h > 3.5) & (see > -.12) & (rng.random(m) < q / 1.5); X.append(x[o]); Z.append(z[o])
        x, z = np.concatenate(X), np.concatenate(Z); o = bare(x, z) < .15 if len(x) else np.zeros(0, bool); return x[o], z[o]
    # the colour of the ground under the plants
    tint = None; m0 = bpy.data.materials.get("pl_sward_leaf")
    if m0 is None:
        span, n = 2 * FAR + 20, 700; g = (np.arange(n) + .5) / n * span - span / 2; X, Z = np.meshgrid(cx + g, cz + g[::-1]); A = np.concatenate([ask(X[k:k + 100].ravel(), Z[k:k + 100].ravel())[0]["base"].v for k in range(0, n, 100)]).reshape(n, n, 3); im = bpy.data.images.new("steep_tint", n, n, float_buffer=True); im.colorspace_settings.name = "Non-Color"; px = np.ones((n, n, 4), "f4"); px[..., :3] = A; im.pixels.foreach_set(px.ravel()); tint = (im, cx - span / 2, -cz - span / 2, span)
    F = SW.field(); up = Vector((0, 0, 1)); sown = getattr(L, "sown", 0.)

    def plant(x, z, kind, hi, lod, size, lift, e, droop, rng=rng, lum=None):
        H = L.height(x, z); hx, hy = L.height(x + e, z) - L.height(x - e, z), L.height(x, z - e) - L.height(x, z + e); col = SW.hue(x, z, rng); col = col if lum is None else col * lum; yaw = rng.uniform(0, 6.28, len(x))
        for i in range(len(x)):
            k = names[kind[i]]; ab = SW.KINDS[k]; nm = f"{k}_{ab[rng.integers(len(ab))]}" + (f"_lod{lod[i]}" if lod[i] else ""); SW.COUNT[0] += 1; o = bpy.data.objects.new(f"PL_{nm}.{SW.COUNT[0]:06d}", SW.lib(nm, TV.NT, tint)); sc.objects.link(o); q = Vector((-hx[i] / (2 * e), -hy[i] / (2 * e), 1)).normalized(); q = q.lerp(up, droop).normalized()
            o.matrix_world = Matrix.Translation((x[i], -z[i], float(H[i]) + lift)) @ up.rotation_difference(q).to_matrix().to_4x4() @ Matrix.Rotation(yaw[i], 4, "Z") @ Matrix.Diagonal((size[i], size[i], size[i] * hi[i], 1)); o.color = (*(col[i] / np.array(F.get(k, (.05, .055, .015)))), 1); got[k] = got.get(k, 0) + 1

    def grows(x, z, clumps):
        """kind (-1: none), height, distance; where K.grass has sown already nothing is sown twice"""
        G, s, b, gx, gz = ask(x, z); G["slope"] = fx.X(c, np.minimum(s, .9)); bk, fi = place("broken", x, z), place("fine", x, z); G["stony"] = fx.X(c, np.asarray(G["stony"].v, "f4") * (1 - .9 * bk)); k, hi = SW.choose(x, z, G, rng); d = np.sqrt((x - cx) ** 2 + (z - cz) ** 2 + (b - ey) ** 2); P = shape(x, z, b, s, 0., True, (gx, gz), False)[1]; k = np.where(P[:, 1] > .4, -1, k); k = np.where(s > 1.30 + 1.5 * (.6 * vn(x, z, 3.4, 31) + .4 * vn(x, z, 1.2, 34)) ** 1.5 + .95 * bk, -1, k); k = np.where((fi > 0) & (rng.random(len(x)) < .55 * fi), -1, k) if fi.any() else k; hi = hi * (1 - .35 * fi)
        return np.where((s < .98) & (d < (min(sown, 56.) if clumps else sown)), -1, k), hi, d, P, s
    idx = names.index; L2 = lambda d: np.where(d < 7, 0, np.where(d < 16, 1, np.where(d < 34, 2, 3)))  # noqa: E731
    x, z = sow(5.5, 4., 56., .9)                                                                  # by the camera: the clumps of the pasture, which grass/cover.py ends at a slope of .98
    if len(x):
        k, hi, d, P, s = grows(x, z, True); o = k >= 0; x, z, k, hi, d = x[o], z[o], k[o], hi[o], d[o]; plant(x, z, k, hi, L2(d), rng.uniform(1., 1.25, len(x)), -.01, .2, .35)
    x, z = sow(3.6, 30., FAR - 15, .5)                                                           # tufts on the lips of the steps and on the humps: they stand out against the light
    if len(x):
        k, hi, d, P, s = grows(x, z, True); lush = vn(x, z, 9., 32); o = (k >= 0) & (rng.random(len(x)) < np.clip(.46 + 1.1 * P[:, 0] + .9 * P[:, 2], .05, 1) * np.maximum(np.clip(1.7 * vn(x, z, 4., 33) + .05, 0, 1), 2.2 * place("broken", x, z) * ss(vn(x, z, 2.1, 35), .30, .55)) * np.clip(1.25 - d / 400, .3, 1)); x, z, k, d, lush = x[o], z[o], k[o], d[o], lush[o]
        r = rng.random(len(x)); dry = k == idx("old"); k = np.where(dry, np.where(r < .7, idx("old"), idx("rough")), np.where(r < .55, idx("tuft"), np.where(r < .85, idx("meadow"), idx("rough")))); q = rng.permutation(len(x))[:most]; plant(x[q], z[q], k[q], (rng.uniform(.75, 1.35, len(x)) * (.8 + .5 * lush))[q], L2(d)[q], (np.exp(rng.normal(.32, .34, len(x))) * (1 + d / 330) * (1 - .5 * place("fine", x, z)))[q], -.02, .3, .45)
    x, z = sow(.24, 42., FAR - 20, .5)                                                            # the nap between them
    if len(x):
        k, hi, d, P, s = grows(x, z, False); o = k >= 0; x, z, k, hi, d = x[o], z[o], k[o], hi[o], d[o]; to = np.array([idx(q) for q in ("napshort", "napshort", "naplong", "naplong", "napold", "napshort")] + list(range(6, 9))); plant(x, z, to[k], hi, np.where(d < 90, 0, np.where(d < 160, 1, 2)), rng.uniform(.85, 1.25, len(x)), -.03, 1.1, .1)
    x, z = sow(1.3, 24., 190., .42, 1.2)                                                            # heather as bushes: from the side its skin of tiles is a smear
    if len(x):
        G, s, b, gx, gz = ask(x, z); v = lambda q: np.asarray(G[q].v, "f4") * np.ones(len(x), "f4")  # noqa: E731
        o = (v("heath") > .35 + .5 * vn(x, z, 1.3, 51)) & (rng.random(len(x)) < .25 + .9 * vn(x, z, 2.1, 52)); x, z, fl, gx, gz = x[o], z[o], v("flower")[o], gx[o], gz[o]
        if any("bushy" in p and math.hypot(p["at"][0] - cx, p["at"][1] - cz) < 260 for p in PLACES):
            a_, b_ = sow(2.2, 24., 260., .10, 1.2); o = np.nonzero(rng.random(len(a_)) < place("bushy", a_, b_) * (.15 + .85 * ss(vn(a_, b_, 1.9, 74), .36, .62)))[0]; a_, b_ = a_[o], b_[o]; x, z, fl, gx, gz = (np.concatenate(q) for q in ((x, a_), (z, b_), (fl, .2 + .8 * vn(a_, b_, 3.3, 75)), (gx, L.at(L.gx, a_, b_)), (gz, L.at(L.gz, a_, b_)))); got["bushy"] = len(o)
        H = L.height(x, z); r = rng.random(len(x)); br = place("brown", x, z); dice = np.random.default_rng(seed + 1); hue = ling_hue(ask, x, z, dice) if br.any() else None
        for i in range(len(x)):
            nm = ("heather_flower_" + "abc"[rng.integers(3)]) if fl[i] > .25 + .6 * r[i] else "heather_green_" + "ab"[rng.integers(2)]; me = K.SC.lib("PL_" + nm); o = bpy.data.objects.new("PL_" + nm, me); sc.objects.link(o); q = Vector((-gx[i], gz[i], 1)).normalized().lerp(up, .5).normalized(); s_ = float(np.exp(rng.normal(.38, .28))); k = TV.K.get((TV.kind_of("PL_" + nm) or "none") + "1")
            o.matrix_world = Matrix.Translation((x[i], -z[i], float(H[i]) - .05)) @ up.rotation_difference(q).to_matrix().to_4x4() @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Diagonal((s_, s_, s_ * rng.uniform(.7, 1.1), 1)); o.color = (*(1 / max(w_, 1e-3) for w_ in k), 1) if k else (0, 0, 0, 1)
            if br[i] > .02:
                if dice.random() < .68 * br[i]:
                    bpy.data.objects.remove(o); got["brown"] = got.get("brown", 0) + 1; continue
                q_ = float(np.exp(dice.normal(-.50, .38))); o.matrix_world = o.matrix_world @ Matrix.Diagonal((q_, q_, q_ * .9, 1)); o.color = (*hue["flower" in nm][i], 1)
        got["heather"] = len(x); im = getattr(L, "tint", None) or tint
        if im and len(x):
            TV.tinted(*im)
    # stones: one by one, and in companies where the ground is stony; most the size of a loaf, a few that a man could hide behind. Sunk into the turf, the long side along the slope
    x, z = sow(.30, 10., FAR, .36, 1.35)
    if len(x):
        G, s, b, gx, gz = ask(x, z); v = lambda q: np.asarray(G[q].v, "f4") * np.ones(len(x), "f4")  # noqa: E731
        f = .55 * vn(x, z, 23., 41) + .45 * vn(x, z, 6., 42); p = .05 + .85 * ss(f, .56, .74) + .30 * np.clip(v("stony"), 0, 1); o = (rng.random(len(x)) < p) & (v("cover") < .3) & (v("beach") < .3) & (v("lip") * v("river") < .3); x, z, gx, gz = x[o], z[o], gx[o], gz[o]; d = np.hypot(x - cx, z - cz); size = np.clip(rng.lognormal(-1.12, .72, len(x)), .10, 2.4); o = size > d / 1100.; x, z, gx, gz, size = x[o], z[o], gx[o], gz[o], size[o]; H = L.height(x, z); dim = {n: float(np.max(K.box(n)[1] - K.box(n)[0])) for n in STONES}
        light = {n: pale(K, n) for n in STONES}; got["stones"] = len(x)
        # where stones lie open: many more, from a fist to a sack, packed in tongues down the slope and thin between them
        a_, b_ = sow(1.5, 12., 230., .36, 1.9)
        if len(a_):
            e, f_ = L.at(L.gx, a_, b_), L.at(L.gz, a_, b_); l_ = scree(a_, b_, L.base(a_, b_), e, f_); g_ = tongue(a_, b_, e, f_); z_ = np.clip(rng.lognormal(-1.75, .62, len(a_)) * (.75 + .6 * g_), .07, 1.1); o = (rng.random(len(a_)) < l_ * (.05 + .95 * ss(g_, .46, .74))) & (z_ > np.hypot(a_ - cx, b_ - cz) / 1000.); o = np.nonzero(o)[0][:26000]; x, z, gx, gz, size = (np.concatenate(q) for q in ((x, a_[o]), (z, b_[o]), (gx, e[o]), (gz, f_[o]), (size, z_[o]))); H = L.height(x, z); got["scree"] = len(o)
        if any("broken" in p and math.hypot(p["at"][0] - cx, p["at"][1] - cz) < 300 for p in PLACES):
            a_, b_ = sow(1.1, 12., 300., .9, 2.3); o = np.nonzero(rng.random(len(a_)) < place("broken", a_, b_) * (.1 + .9 * ss(vn(a_, b_, 3.1, 73), .45, .7)))[0]; x, z, gx, gz, size = (np.concatenate(q) for q in ((x, a_[o]), (z, b_[o]), (gx, L.at(L.gx, a_[o], b_[o])), (gz, L.at(L.gz, a_[o], b_[o])), (size, np.clip(rng.lognormal(-1.2, .6, len(o)), .1, 1.2)))); H = L.height(x, z); got["broken"] = len(o)

        def lay(x, z, gx, gz, size, H, rng):
            for i in range(len(x)):
                n = STONES[rng.integers(3) if size[i] < .8 else rng.integers(6)]; s_ = size[i] / dim[n]; q = Vector((-gx[i], gz[i], 1)).normalized().lerp(up, .4).normalized(); M = Matrix.Translation((x[i], -z[i], float(H[i]) - .26 * size[i])) @ up.rotation_difference(q).to_matrix().to_4x4() @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Rotation(rng.normal(0, .35), 4, "X") @ Matrix.Diagonal((s_, s_ * rng.uniform(.7, 1.), s_ * rng.uniform(.6, 1.), 1))
                for me, mw in light[n]:
                    o = bpy.data.objects.new("steepstone", me); o.matrix_world = M @ mw; sc.objects.link(o)
        lay(x, z, gx, gz, size, H, rng); got.update(own(L, K, cam, ask, bare, plant, lay, idx, seed))
    print("steep ground, planted:", got, flush=True)


def ling_hue(ask, x, z, rng):
    """{in flower or not: Object Color}, so that a bush of heather comes out brown or dusky pink whatever the ground under it is: TV.tinted() multiplies the plant with colour of the ground x Object Color, .55 to 1.6"""
    b = np.maximum(np.asarray(ask(x, z)[0]["base"].v, "f4"), .004); u = np.exp(rng.normal(0, .15, (len(x), 1))); return {k: np.clip(np.array(m) * u, .58, 1.55) / b for k, m in ((True, (1.28, 1.30, 1.22)), (False, (1.45, 1.10, 1.35)), ("dead", (.95, 1.02, .95)))}


def own(L, K, cam, ask, bare, plant, lay, idx, seed):
    """what single places get beside all the rest (PLACES: small, stones, ling)"""
    cx, cz, ey, head = cam; hd = math.radians(head); rng = np.random.default_rng(seed + 2); got = {}; up = Vector((0, 0, 1)); sc = bpy.context.scene.collection
    for p in PLACES:
        X, Z, R = p["at"]; far = math.hypot(X - cx, Z - cz)
        if far > 300 or not any(k in p for k in ("small", "stones", "ling")) or (X - cx) * math.sin(hd) - (Z - cz) * math.cos(hd) < -R:
            continue

        def points(per):
            n = int(per * 4.4 * R * R); r, a = 1.18 * R * np.sqrt(rng.random(n)), rng.uniform(0, 6.283, n); x, z = X + r * np.cos(a), Z + r * np.sin(a); o = bare(x, z) < .15; return x[o], z[o]
        if "small" in p:                                                                             # 20 to 40 cm high: three to five points of the picture. Dark green and straw side by side, or the shade makes one brown of them
            x, z = points(7.); o = rng.random(len(x)) < place("small", x, z) * (.10 + .90 * ss(.6 * vn(x, z, 1.9, 91) + .4 * vn(x, z, .8, 92), .40, .60)); x, z = x[o], z[o]; s = np.hypot(L.at(L.gx, x, z), L.at(L.gz, x, z)); o = s < 2.3; x, z = x[o], z[o]; n = len(x); r = rng.random(n); dry = vn(x, z, 3.7, 93) + .5 * (rng.random(n) - .5) > (.52 if "straw" not in p else -1.)
            k = np.where(dry, np.where(r < .75, idx("old"), idx("rough")), np.where(r < .7, idx("tuft"), idx("meadow"))); size = np.select([k == idx("old"), k == idx("rough"), k == idx("tuft")], [.80, .55, 1.65], .75) * np.exp(rng.normal(0, .30, n)); plant(x, z, k, rng.uniform(.9, 1.5, n), np.full(n, 2), size, -.02, .25, .45, rng=rng, lum=np.exp(rng.normal(0, .28, (n, 1))) * np.where(dry[:, None], (.98, .92, 1.45), (.70, .70, .90)) * p.get("lum", 1.)); got["small"] = got.get("small", 0) + n
        if "stones" in p:
            x, z = points(.55); o = rng.random(len(x)) < place("stones", x, z) * (.06 + .94 * ss(vn(x, z, 4.3, 94), .50, .72)); x, z = x[o], z[o]; lay(x, z, L.at(L.gx, x, z), L.at(L.gz, x, z), np.clip(rng.lognormal(-1.15, .62, len(x)), .14, 1.3), L.height(x, z), rng); got["own stones"] = len(x)
        if "ling" in p:
            x, z = points(.42); w = place("ling", x, z); o = rng.random(len(x)) < w * ss(vn(x, z, 4.1, 95), .36, .58); x, z = x[o], z[o]; n0 = len(x); a, b = points(5.2); o = rng.random(len(a)) < place("ling", a, b) * (.08 + .92 * ss(.6 * vn(a, b, 2.3, 96) + .4 * vn(a, b, .9, 97), .38, .58)); x, z = np.concatenate([x, a[o]]), np.concatenate([z, b[o]]); hue = ling_hue(ask, x, z, rng); H = L.height(x, z); gx, gz = L.at(L.gx, x, z), L.at(L.gz, x, z); fl = vn(x, z, 5.3, 98) + .5 * (rng.random(len(x)) - .5) > .45
            for i in range(len(x)):
                if i < n0:
                    k, nm, s = bool(fl[i]), ("heather_flower_drift_" if fl[i] else "heather_green_drift_") + "ab"[rng.integers(2)], rng.uniform(.5, 1.0)
                else:
                    k = bool(fl[i]) if rng.random() < .62 else "dead"; nm = "heather_winter_" + "ab"[rng.integers(2)] if k == "dead" else "heather_flower_" + "bc"[rng.integers(2)] if k else "heather_green_b"; s = float(np.clip(np.exp(rng.normal(-.25, .38)), .35, 1.5))
                o = bpy.data.objects.new("PL_" + nm, K.SC.lib("PL_" + nm)); sc.objects.link(o); q = Vector((-gx[i], gz[i], 1)).normalized()
                o.matrix_world = Matrix.Translation((x[i], -z[i], float(H[i]) - .05)) @ up.rotation_difference(q).to_matrix().to_4x4() @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Diagonal((s, s, s * rng.uniform(.6, .95), 1)); o.color = (*hue[k][i], 1)
            got["ling"] = got.get("ling", 0) + len(x); im = getattr(L, "tint", None); im and K.TV.tinted(*im)
            x, z = points(1.1); o = rng.random(len(x)) < place("ling", x, z) * ss(vn(x, z, 1.7, 99), .45, .65); x, z = x[o], z[o]; n = len(x); plant(x, z, np.where(rng.random(n) < .6, idx("old"), idx("rough")), rng.uniform(.9, 1.4, n), np.full(n, 2), .7 * np.exp(rng.normal(0, .3, n)), -.02, .25, .6, rng=rng)
    return got

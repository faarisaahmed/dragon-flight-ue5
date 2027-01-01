"""What feet do to the ground, as rules (numpy alone: the same in Blender, on the command line and as the recipe for the game, see MANIFEST_paths.json).

    T = Track(x, z, span, base, segs, tags, yard=...)        base(x, z): height of the land there; segs: see ways(); yard(x, z): 0..1, trodden ground at the houses' doors
    F = T.at(x, z)                                           dict of arrays at any points, see at()
    T.water(height, weather)                                 level pools in the hollows of the path
Causes, not noise: how many walk here (the width in Paths.json) -> how wide, how deep, how much grass is left; how steep -> washed gully or standing wet; how wet (hollow, flat, byre, door) -> mud, pools, and the
way round them; the turf breaks off in sods, so the edge is a broken line with a step of 2 to 6 cm, never a fade. x east, z south, metres."""
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PR = os.path.join(ROOT, "Data", "Photoreal")
WORLD = os.environ.get("WORLD_DIR") or os.path.join(PR, "World")
CELL, CAND = 4., 14                                                                          # the grid in which each point finds its nearest ways
TRAMPLE = .55                                                                               # metres of flattened grass beside the bare earth


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def _h(a, b):
    return np.modf(np.abs(np.sin(a * 127.1 + b * 311.7) * 43758.5453))[0]


def noise(x, z, wl, seed=0):
    """value noise 0..1 (the same as scenes/kit.py's)"""
    x, z = x / wl + seed * 17.3, z / wl + seed * 5.1; i, j = np.floor(x), np.floor(z); u, v = x - i, z - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    return (_h(i, j) * (1 - u) + _h(i + 1, j) * u) * (1 - v) + (_h(i, j + 1) * (1 - u) + _h(i + 1, j + 1) * u) * v


def sods(x, z, wl, seed=0):
    """a value 0..1 for each clod: cells with crooked borders, the pieces in which turf breaks"""
    x, z = x / wl + seed * 7.7, z / wl + seed * 3.3; i, j = np.floor(x), np.floor(z); best, val = np.full(x.shape, 9.), np.zeros(x.shape)
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            p, q = i + a, j + b; r = _h(p, q); d = (p + .15 + .7 * r - x) ** 2 + (q + .15 + .7 * _h(q + 3.1, p) - z) ** 2; m = d < best; best = np.where(m, d, best); val = np.where(m, _h(p + 9.2, q + 1.7), val)
    return val


def boxblur(a, k):
    for _ in range(2):
        for ax in (0, 1):
            p = np.pad(a, [(k + 1, k) if i == ax else (0, 0) for i in (0, 1)], mode="edge").cumsum(ax, dtype="f8"); n = a.shape[ax]; a = ((np.take(p, range(2 * k + 1, 2 * k + 1 + n), ax) - np.take(p, range(0, n), ax)) / (2 * k + 1)).astype("f4")
    return a


class Grid:
    """a field over a square, read between its cells"""
    def __init__(s, x, z, span, n):
        s.x0, s.z0, s.span, s.n, s.c = x - span / 2, z - span / 2, span, n, span / n; s.a = np.zeros((n, n), "f4")

    def xz(s):
        g = (np.arange(s.n) + .5) * s.c; return np.meshgrid(s.x0 + g, s.z0 + g)

    def at(s, x, z, a=None):
        a = s.a if a is None else a; u, v = np.clip((x - s.x0) / s.c - .5, 0, s.n - 1.001), np.clip((z - s.z0) / s.c - .5, 0, s.n - 1.001); i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
        return (a[j, i] * (1 - u) + a[j, i + 1] * u) * (1 - v) + (a[j + 1, i] * (1 - u) + a[j + 1, i + 1] * u) * v


def rounded(N, links):
    """the links of one place as short pieces: nobody walks round a corner, so where two ways meet end to end the bend becomes an arc. N: x, z, height, tag, width"""
    at = [[] for _ in N]; cut = {}; out = []
    for a, b in links:
        at[a].append(b); at[b].append(a)
    P = lambda i: np.array([N[i][0], N[i][1], N[i][4] / 2, N[i][2]], "f8")  # noqa: E731
    for i, q in enumerate(at):
        if len(q) == 2 and N[i][3] == "path":
            p = P(i); e = [(i, k, p + (P(k) - p) * min(.42, 4.5 / max(math.dist(N[i][:2], N[k][:2]), 1e-6))) for k in q]; t = np.linspace(0, 1, 6)[:, None]; c = e[0][2] * (1 - t) ** 2 + 2 * p * t * (1 - t) + e[1][2] * t * t; out += list(zip(c[:-1], c[1:])); cut[e[0][:2]], cut[e[1][:2]] = e[0][2], e[1][2]
    return out + [(cut.get((a, b), P(a)), cut.get((b, a), P(b))) for a, b in links]


def ways(x, z, span, path=None):
    """Paths.json round a place -> segments (n, 9): x, z, half width at both ends, height of both ends, and the tags of the places that matter: [(tag, x, z)]"""
    J = json.load(open(path or os.path.join(WORLD, "Paths.json"))); out, tags = [], []; r = span / 2 + 12
    for s in J["settlements"].values():
        N = s["nodes"]; near = [abs(q[0] - x) < r and abs(q[1] - z) < r for q in N]; tags += [(q[3], q[0], q[1]) for q, k in zip(N, near) if k and q[3] != "path"]
        out += [(*a[:2], *b[:2], a[2], b[2], a[3], b[3]) for a, b in rounded(N, [q for q in s["links"] if near[q[0]] or near[q[1]]])]
    return np.array(out, "f8").reshape(-1, 8), tags


def drag_road(x, z, span):
    """the road of the hunters' cage cart (Hunt.json): the only way with ruts"""
    f = os.path.join(WORLD, "Hunt.json"); out = []; r = span / 2 + 12
    if os.path.exists(f):
        for q in json.load(open(f))["roads"]:
            for a, b in zip(q["points"][:-1], q["points"][1:]):
                n = max(1, int(math.dist(a[:2], b[:2]) / 6)); p = np.linspace(a[:2], b[:2], n + 1); out += [(*u, *v, 1.25, 1.25, 0., 0.) for u, v in zip(p[:-1], p[1:]) if (abs(u[0] - x) < r and abs(u[1] - z) < r)]
    return np.array(out, "f8").reshape(-1, 8)


class Track:
    def __init__(s, x, z, span, base, segs, tags=(), yard=None, drag=None, seed=0):
        s.seed, s.tags, s.house = seed, list(tags), yard; drag = np.zeros((0, 8)) if drag is None else drag; n0 = len(segs); S = np.concatenate([segs, drag]) if len(drag) else segs; s.cart = np.arange(len(S)) >= n0
        # ---- how wet the land is: flat and hollow places, by the height map, on a grid of a metre
        c = max(1., span / 1400); n = int(span / c); W = s.W = Grid(x, z, span, n); X, Z = W.xz(); H = np.concatenate([base(X[k:k + 64], Z[k:k + 64]) for k in range(0, n, 64)]).astype("f4"); gz, gx = np.gradient(boxblur(H, 1), c); s.slope = np.hypot(gx, gz).astype("f4")
        hol = boxblur(H, max(1, int(6 / c))) - H; wid = boxblur(H, max(1, int(16 / c))) - H; W.a = np.clip(.10 + 1.0 * np.clip(hol, -.4, .6) + .22 * np.clip(wid, -1., 1.5) + 2.1 * np.clip(.17 - s.slope, -.12, .17) + .55 * (noise(X, Z, 19., 3) - .5) + .35 * (noise(X, Z, 6.5, 5) - .5), 0, 1).astype("f4")
        for tag, tx, tz in s.tags:                                                                 # where beasts stand and water is carried
            k, r = dict(byre=(.55, 5.), door=(.18, 3.), rack=(.15, 4.), boat=(.20, 5.), gate=(.35, 3.5)).get(tag, (0, 1)); W.a += k * np.exp(-((X - tx) ** 2 + (Z - tz) ** 2) / r ** 2).astype("f4")
        W.a = np.clip(W.a, 0, 1)
        # ---- the way round: where it is wet and many walk, a second, narrow track leaves the first and comes back to it
        extra = []
        if n0:
            use = np.clip((S[:n0, 4] + S[:n0, 5] - .55) / 1.55, 0, 1); k = [s._detour(S[:n0, 2 * e], S[:n0, 2 * e + 1]) for e in (0, 1)]; d = S[:n0, 2:4] - S[:n0, :2]; L = np.maximum(np.hypot(*d.T), 1e-6); nx, nz = -d[:, 1] / L, d[:, 0] / L; side = np.where(nx + .3 * nz > 0, 1., -1.) * np.where(noise((S[:n0, 0] + S[:n0, 2]) / 2, (S[:n0, 1] + S[:n0, 3]) / 2, 60., 8) > .5, 1, -1)
            m = (np.maximum(k[0], k[1]) > .12) & (use > .30)
            for i in np.nonzero(m)[0]:
                o = [side[i] * (S[i, 4 + e] + .75) * k[e][i] for e in (0, 1)]; extra.append((S[i, 0] + nx[i] * o[0], S[i, 1] + nz[i] * o[0], S[i, 2] + nx[i] * o[1], S[i, 3] + nz[i] * o[1], .17, .17, S[i, 6], S[i, 7]))
        s.side = np.concatenate([np.zeros(len(S), bool), np.ones(len(extra), bool)]); s.cart = np.concatenate([s.cart, np.zeros(len(extra), bool)]); S = s.S = np.concatenate([S, np.array(extra)]) if extra else S
        # ---- for each cell of 4 m the ways that come near it
        s.gx, s.gz = x - span / 2 - 16, z - span / 2 - 16; s.gn = int((span + 32) / CELL) + 1; L = [[] for _ in range(s.gn * s.gn)]
        for i, q in enumerate(S):
            m = max(q[4], q[5]) * 1.9 + 1.6; i0, i1 = (int(np.clip((v - s.gx) // CELL, 0, s.gn - 1)) for v in (min(q[0], q[2]) - m, max(q[0], q[2]) + m)); j0, j1 = (int(np.clip((v - s.gz) // CELL, 0, s.gn - 1)) for v in (min(q[1], q[3]) - m, max(q[1], q[3]) + m))
            for j in range(j0, j1 + 1):
                for k in range(i0, i1 + 1):
                    L[j * s.gn + k].append(i)
        s.cand = np.full((s.gn * s.gn, CAND), -1, np.int32)
        for k, q in enumerate(L):
            if q:
                q = sorted(q, key=lambda i: -max(S[i, 4:6]))[:CAND]; s.cand[k, :len(q)] = q
        s.P = None; s.fine = None

    def yard(s, x, z):
        """0..1: ground trodden bare by the houses' own yards, and always before a door, a byre and where fish is hung"""
        y = np.zeros(np.shape(x)) if s.house is None else np.asarray(s.house(x, z), "f8").copy()
        for tag, tx, tz in s.tags:
            k, r = dict(door=(.86, 2.3), byre=(.95, 3.3), rack=(.62, 2.2), boat=(.70, 2.6)).get(tag, (0, 1)); q = np.nonzero((np.abs(x - tx) < 2 * r) & (np.abs(z - tz) < 2 * r))[0] if k else ()
            if len(q):
                y[q] = np.maximum(y[q], k * np.exp(-((x[q] - tx) ** 2 + (z[q] - tz) ** 2) / r ** 2))
        return y

    def warp(s, x, z):
        """a way is never straight: it swings round what was wet or stood there once. What is laid on the middle line goes to (x, z) less this"""
        return (noise(x, z, 12., 15) - .5) * 1.5, (noise(x, z, 12., 16) - .5) * 1.5

    def _detour(s, x, z):
        return smooth(s.W.at(x, z), .55, .75) * smooth(.22 - s.W.at(x, z, s.slope), 0, .08)

    def near(s, x, z):
        """-> signed distance to the edge of the nearest way (negative on it), its half width, the signed way to its middle line, its direction, how many walk there 0..1, side track, cart"""
        n = len(x); D, W_, LAT, U, DX, DZ, SD, CT = (np.full(n, v, "f8") for v in (9., .3, 9., 0., 1., 0., 0., 0.)); i, j = ((v // CELL).astype(int) for v in (x - s.gx, z - s.gz)); ok = (i >= 0) & (j >= 0) & (i < s.gn) & (j < s.gn); C = np.full((n, CAND), -1, np.int32); C[ok] = s.cand[j[ok] * s.gn + i[ok]]; wx, wz = s.warp(x, z); xw = x + wx + (noise(x, z, 3.1, 11) - .5) * .62 + (noise(x, z, 1.05, 12) - .5) * .30; zw = z + wz + (noise(x, z, 3.1, 13) - .5) * .62 + (noise(x, z, 1.05, 14) - .5) * .30
        mod = .70 + .62 * noise(x, z, 6.3, 21) + .16 * (noise(x, z, 2.1, 22) - .5); mod = mod * (.66 + .66 * noise(x, z, 31., 23))                                       # wide where people pass each other, narrow where they do not, and both change along the way
        for k in range(CAND):
            q = np.nonzero(C[:, k] >= 0)[0]
            if not len(q):
                break
            S = s.S[C[q, k]]; ax, az, bx, bz = S[:, :4].T; dx, dz = bx - ax, bz - az; l2 = np.maximum(dx * dx + dz * dz, 1e-9); t = np.clip(((xw[q] - ax) * dx + (zw[q] - az) * dz) / l2, 0, 1); px, pz = xw[q] - ax - t * dx, zw[q] - az - t * dz; r = np.hypot(px, pz); w0 = S[:, 4] * (1 - t) + S[:, 5] * t; w = w0 * mod[q]; d = r - w; m = d < D[q]; e = q[m]
            l = np.sqrt(l2[m]); D[e], W_[e], LAT[e] = d[m], w[m], (px[m] * -dz[m] + pz[m] * dx[m]) / l; DX[e], DZ[e] = dx[m] / l, dz[m] / l; U[e] = np.clip((2 * w0[m] - .55) / 1.55, 0, 1); SD[e], CT[e] = s.side[C[e, k]], s.cart[C[e, k]]
        return D, W_, LAT, DX, DZ, U, SD, CT

    def at(s, x, z):
        """d      signed distance to the broken edge of the turf, metres, negative on bare earth
        depth  metres the trodden ground lies under the turf; und: its humps and hollows, metres; lip: the turf's edge, a little raised
        mud, wash, tread: shares of PT_Mud, PT_Wash and PT_Trample (the rest is PT_Earth); damp 0..1; pool 0..1: the hollows that hold water after rain (for the distance; near by see water())
        use 0..1; dx, dz: which way people go"""
        x, z = np.asarray(x, "f8").ravel(), np.asarray(z, "f8").ravel(); K = ("d", "depth", "und", "lip", "mud", "wash", "tread", "damp", "pool", "use", "dx", "dz", "side", "rut", "lat", "half"); O = {k: np.zeros(len(x), "f4") for k in K}; O["d"][:] = 9.; O["dx"][:] = 1.; O["tread"][:] = 1.
        for a in range(0, len(x), 200000):
            e = slice(a, a + 200000); X, Z = x[e], z[e]; yard = s.yard(X, Z); i, j = ((v // CELL).astype(int) for v in (X - s.gx, Z - s.gz)); ok = (i >= 0) & (j >= 0) & (i < s.gn) & (j < s.gn); q = yard > .005; q[ok] |= s.cand[j[ok] * s.gn + i[ok], 0] >= 0; q = np.nonzero(q)[0]
            if len(q):
                for k, v in s._at(X[q], Z[q], yard[q]).items():
                    O[k][a + q] = v
        return O

    def _at(s, x, z, yard):
        D, hw, lat, dx, dz, use, side, cart = s.near(x, z); W, sl = s.W.at(x, z), s.W.at(x, z, s.slope); yd = (.50 - yard) * .95 + 60. * np.clip(.08 - yard, 0, 1); on = yd < D; hw = np.where(on, np.maximum(hw, .9), hw); use = np.where(on, np.clip(.55 + .4 * yard, 0, 1), use); side = np.where(on, 0, side); cart = cart * ~on
        a, b = np.minimum(D, yd), np.maximum(D, yd); h = np.clip(.5 + .5 * (b - a) / .5, 0, 1); d = a - .25 * .5 * np.clip(1 - (b - a) / .5, 0, 1) ** 2; del h                                # where a way comes into a yard the two run together
        wide = np.clip(hw / .6, .35, 1.); n1, n2, n3, n4 = noise(x, z, 1.25, 31) - .5, noise(x, z, .43, 32) - .5, noise(x, z, .15, 33) - .5, noise(x, z, 9., 34); d = d + (.42 * n1 + .22 * n2) * wide + .075 * n3 + (sods(x, z, .30, 2) - .5) * .17 * wide
        # ---- where few walk the grass comes back: a strip in the middle, islands, at last a line one only guesses
        mid = np.abs(lat + .14 * (noise(x, z, 2.3, 35) - .5)); quiet = (1 - use) * (1 - smooth(yard, .05, .3)) * (1 - cart); strip = smooth(n4 + .30 * quiet - .35 * use, .52, .60) * smooth(hw, .40, .52) * (1 - side) * (1 - smooth(sl, .22, .32)) * (yard < .2); d = np.where(strip > .1, np.maximum(d, (.17 * strip + .10 * n2 + .05 * n3 - mid * (1 - cart))), d)
        cd = np.minimum(np.abs(np.abs(lat) - .95) - (.27 + .20 * n1 + .10 * n2 + .16 * np.clip(W - .35, 0, .6)), mid - .42 * smooth(noise(x, z, 4.1, 48) + .3 * (W - .4), .24, .50)) + .07 * n3 + (sods(x, z, .30, 2) - .5) * .10; d = np.where(cart > 0, np.minimum(np.maximum(cd, D - .5), 2.), d)          # the cart's two wheels, and now and then the feet of those who pull; between them the turf stays
        isl = noise(x, z, .95, 36) * .62 + noise(x, z, .33, 37) * .38; d = np.maximum(d, (isl - (.80 - .30 * quiet ** 1.5 - .05 * yard)) * .55); d = np.where(side > 0, np.maximum(d, (noise(x, z, 1.7, 38) - .62) * .5), d)
        # ---- its depth: the step at the turf's edge, then the bowl that feet have worn, and the gully on a slope
        inn = np.clip(-d, 0, None); step = smooth(inn, .0, .085); bowl = np.clip(inn / np.maximum(hw, .25), 0, 1) ** .7; g = smooth(sl, .15, .32); gul = np.exp(-((lat - .38 * hw * (2 * noise(x, z, 3.7, 41) - 1)) / (.11 + .10 * noise(x, z, 1.9, 42))) ** 2) * g * (1 - side) * (yard < .3)
        depth = step * (.022 + .028 * use) * (1 - .45 * side) + bowl * (.016 + .046 * use) * (1 - .5 * side) * (1 - .35 * smooth(yard, .3, .8)) + gul * step * (.035 + .075 * use); rut = np.zeros(len(x))
        if cart.any():
            rut = np.exp(-((np.abs(lat) - .95 + .05 * n1) / .085) ** 2) * cart; depth = depth * np.where(cart > 0, .55, 1.) + .085 * rut
        bas = smooth(noise(x, z, 2.9, 43) * .7 + noise(x, z, 1.15, 44) * .3, .50, .74) * smooth(W, .34, .66) * (1 - g); und = ((noise(x, z, 1.45, 45) - .5) * .032 + (noise(x, z, 4.3, 47) - .5) * .05 * (1 - g) + (noise(x, z, .62, 46) - .5) * .016 - .058 * bas * (1 - .4 * side)) * step; lip = .016 * np.exp(-((d - .05) / .07) ** 2) * (1 - .6 * quiet)
        wet = np.clip(W + .30 * bas + .25 * n1 + .12 * n2, 0, 1); wash = smooth(sl + .10 * n1 + .05 * n2, .17, .27) * (1 - .55 * smooth(W, .5, .8)); mud = smooth(wet + .05 * use, .54, .70) * (1 - wash); tread = smooth(d + .03 * n3, -.012, .012); pool = smooth(bas * step * bowl ** .5, .44, .58) * smooth(W, .42, .55)
        damp = np.clip(.25 + .75 * smooth(wet, .25, .7) - .25 * wash + .25 * gul, 0, 1)
        return dict(d=d, depth=depth, und=und, lip=lip, mud=mud, wash=wash, tread=tread, damp=damp, pool=pool, use=use, dx=dx, dz=dz, side=side, rut=rut, lat=lat, half=hw)

    # ---------------------------------------------------------------------------------------- pools
    def water(s, height, x, z, r, rain=.5, c=.08):
        """height(x, z): the finished ground. -> Grid of the water's level (nan: none) round x, z: each hollow of the bare earth is filled to the lowest point of its rim, less what has sunk in since the rain (0 dry .. 1 pouring)"""
        G = Grid(x, z, 2 * r, int(2 * r / c)); X, Z = G.xz(); F = s.at(X, Z); d = F["d"].reshape(X.shape); bare = (d < -.01); need = boxblur(bare.astype("f4"), 2) > 0; h = np.full(X.shape, 1e3, "f4"); j, i = np.nonzero(need)
        if not len(j):
            G.a[:] = np.nan; return G
        h[need] = np.concatenate([height(X[j[k:k + 200000], i[k:k + 200000]], Z[j[k:k + 200000], i[k:k + 200000]]) for k in range(0, len(j), 200000)]); f = np.where(bare, 1e3, h); f[0], f[-1], f[:, 0], f[:, -1] = h[0], h[-1], h[:, 0], h[:, -1]
        for k in range(1200):                                                              # water runs off while any neighbour lies lower
            g = f.copy(); g[1:] = np.minimum(g[1:], f[:-1]); g[:-1] = np.minimum(g[:-1], f[1:]); g[:, 1:] = np.minimum(g[:, 1:], f[:, :-1]); g[:, :-1] = np.minimum(g[:, :-1], f[:, 1:]); g = np.where(bare, np.maximum(g, h), h)
            if k % 8 == 7 and np.abs(g - f)[bare].max() < 1e-5:
                f = g; break
            f = g
        lev = f - .026 - .070 * (1 - rain); G.a = np.where(bare & (lev > h + .002) & (f < 900), lev, np.nan).astype("f4"); G.h = h; return G

    # ---------------------------------------------------------------------------------------- who walked here
    def prints(s, x, z, r, rng, weather=.5):
        """rows of single prints round x, z -> (cell of PT_Prints, x, z, heading of the toes (radians, from +x to -z), size). People singly and in pairs, a few sheep, a cow, a dog; most where it is soft"""
        out = []; cells = dict(shoe=(0, 1, 2, 3), bare=(4, 5), cow=(6, 7, 15), horse=(8, 9), sheep=(10, 11, 12), dog=(13, 14)); gait = dict(shoe=(.66, .095), bare=(.62, .085), cow=(.72, .16), horse=(.80, .13), sheep=(.34, .075), dog=(.36, .055)); q = s.S; m = np.nonzero((np.minimum(np.hypot(q[:, 0] - x, q[:, 1] - z), np.hypot(q[:, 2] - x, q[:, 3] - z)) < r + 6) & ~s.cart)[0]
        for i in m:
            ax, az, bx, bz, wa, wb = q[i, :6]; L = math.hypot(bx - ax, bz - az); use = np.clip((wa + wb - .55) / 1.55, 0, 1)
            if L < .3:
                continue
            dx, dz = (bx - ax) / L, (bz - az) / L
            for _ in range(rng.poisson(2.6 + 7.5 * use)):
                k = rng.choice(list(gait), p=[.52, .13, .10, .03, .16, .06]); st, sw = gait[k]; back = rng.random() < .5; e, f = (-dx, -dz) if back else (dx, dz); off = rng.normal(0, .42) * min(wa, .8); t, age, foot = rng.uniform(0, st), rng.random() ** .7, 1; yaw0 = rng.normal(0, .07); c = cells[k]; c = c[min(int(age * len(c)), len(c) - 1)]
                while t < L:
                    w = off + foot * sw * (1 if k in ("shoe", "bare") else 1); px, pz = ax + dx * t - dz * w + rng.normal(0, .015), az + dz * t + dx * w + rng.normal(0, .015); out.append((c, px, pz, math.atan2(-f, e) + yaw0 - foot * (.10 if back else -.10) * (k in ("shoe", "bare")) + rng.normal(0, .05), rng.normal(1, .04) * foot if k in ("shoe", "bare") else rng.normal(1, .05)))
                    foot = -foot; t += st * rng.normal(1, .07) * (1 if k in ("shoe", "bare") else .5)
        out = np.array(out, "f8").reshape(-1, 5); wx, wz = s.warp(out[:, 1], out[:, 2]); out[:, 1] -= wx; out[:, 2] -= wz; return out

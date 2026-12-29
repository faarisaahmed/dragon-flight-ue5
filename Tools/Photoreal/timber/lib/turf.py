"""Everything that grows, and the sods it grows on: grass laid on any surface, klambra (herringbone turf) walls, turf roofs with a real sod edge,
wall-foot weeds, moss cushions, mud. The blades use the plant kit's atlas (Data/Photoreal/Plants/textures) so that house and meadow match."""
import json
import os
import struct
import sys

import numpy as np

import st
from st import norm, smooth

sys.path.insert(0, os.path.join(st.ROOT, "Tools", "Photoreal", "plants"))
import plib as P  # noqa: E402
import parts as A  # noqa: E402
import grass as GR  # noqa: E402

GREEN, OLIVE, DEAD = GR.GREEN, GR.OLIVE, GR.DEAD
STRAW = [18, 19, 21, 22, 23]
WIND = np.radians(-35.0)
LO, HI = np.array([.78, .80, .74]), np.array([1.0, 1.0, 1.0])


def take(g, pg, tint=1.0, ao=.30):
    """plant-kit geometry -> ours: its data colour becomes paint, its wind goes to the second UV."""
    for m in pg.p:
        p, n, uv, c, t = pg.merged(m)
        k = LO + (HI - LO) * c[:, 2:3]
        col = k * (1 - ao + ao * c[:, 3:4]) * tint
        g.add(m, p, t, uv, col, n, np.stack([c[:, 0], c[:, 1]], 1))


_K = {}


def kit(name):
    """An exported plant (Data/Photoreal/Plants/<name>.glb) as arrays, Z up."""
    if name not in _K:
        f = open(os.path.join(st.PR, "Plants", name + ".glb"), "rb").read()
        n = struct.unpack("<I", f[12:16])[0]
        d = json.loads(f[20:20 + n]); b = f[28 + n:]
        def acc(i):
            a = d["accessors"][i]; v = d["bufferViews"][a["bufferView"]]
            ty = {5126: "f4", 5125: "u4", 5121: "u1", 5123: "u2"}[a["componentType"]]; k = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4)[a["type"]]
            return np.frombuffer(b, ty, a["count"] * k, v["byteOffset"] + a.get("byteOffset", 0)).reshape(-1, k)
        g = P.Geo()
        for q in d["meshes"][0]["primitives"]:
            at = q["attributes"]
            zu = lambda a: np.stack([a[:, 0], -a[:, 2], a[:, 1]], 1)  # noqa: E731
            uv = acc(at["TEXCOORD_0"]) * [1, -1] + [0, 1]
            g.add(d["materials"][q["material"]]["name"], zu(acc(at["POSITION"])), zu(acc(at["NORMAL"])), uv, acc(at["COLOR_0"]) / 255.0, acc(q["indices"]).reshape(-1, 3))
        _K[name] = g
    return _K[name]


def plant(g, name, pos, rng, yaw=None, s=1.0, up=(0, 0, 1), tint=.9):
    a = rng.random() * 6.283 if yaw is None else yaw
    M = st.frame(x=(1, 0, 0), z=up) if abs(up[2]) < .999 else np.eye(3)
    o = P.Geo()
    o.stamp(kit(name), (M @ st.rotz(a) * s)[None], np.asarray(pos, float)[None])
    take(g, o, tint)


def blades(g, rng, r, az, L, W, p0, bend, strips, segs=4, tint=.5, ao=.34, paint=1.0, lie=None, **k):
    """lie: normals of the ground they stand on; the blades then take most of their light as the sward does, not each for itself"""
    n = len(r)
    if n == 0:
        return
    f = lambda v: v if np.ndim(v) else np.full(n, float(v))  # noqa: E731
    o = P.Geo()
    k.setdefault("ao0", .3); k.setdefault("aoh", .06)
    P.ribbons(o, "pl_grass", r, f(az), f(L), f(W), f(p0), f(bend), P.U(strips), rng, segs=segs, cols=2, tint=f(tint), **k)
    if lie is not None:
        p, nr, uv, c, t = o.p["pl_grass"][0]
        U = np.repeat(np.asarray(lie, float), len(p) // n, 0)
        nr = nr * np.where((nr * U).sum(1, keepdims=True) < 0, -1, 1)
        o.p["pl_grass"][0] = (p, norm(nr * .38 + U * .62).astype("f4"), uv, c, t)
    take(g, o, paint, ao)


def scatter(rng, Pg, n, w=None):
    """n random points on a grid sheet Pg (nu, nv, 3), by area (and weight w per cell). -> points, normals, cell index"""
    a, b, c, d = Pg[:-1, :-1], Pg[1:, :-1], Pg[1:, 1:], Pg[:-1, 1:]
    N = np.cross(c - a, d - b)
    ar = np.linalg.norm(N, axis=-1) / 2
    if w is not None:
        ar = ar * w
    q = ar.ravel() / ar.sum()
    i = rng.choice(len(q), n, p=q)
    u, v = rng.random((2, n, 1))
    R = lambda x: x.reshape(-1, 3)[i]  # noqa: E731
    p = R(a) * (1 - u) * (1 - v) + R(b) * u * (1 - v) + R(c) * u * v + R(d) * (1 - u) * v
    N = norm(R(N))
    N = np.where(N[:, 2:] < 0, -N, N)
    return p, N, i


def clumped(rng, p, r=.03, share=.6, k=9):
    """pull a share of the points together in tufts of about k"""
    n = len(p)
    if not n:
        return p
    m = rng.random(n) < share
    c = rng.integers(0, max(1, n), max(1, n // k))
    j = rng.integers(0, len(c), n)
    from scipy.spatial import cKDTree
    d, i = cKDTree(p[c]).query(p)
    q = p.copy()
    f = rng.uniform(.55, .95, n)[:, None]
    q[m] = (p + (p[c][i] - p) * f)[m]
    return q


def sward(g, rng, p, N, L=.24, W=.0042, dead=.22, flow=.8, seed=0, tint=.5, segs=4, drop=1.0, upright=.4, paint=1.0, sink=.012):
    """Long grass on a slope: grows up, falls over down the slope and with the wind, in swirls."""
    n = len(p)
    nz = st.Noise(300 + seed)
    slope = np.arctan2(N[:, 1], N[:, 0])
    steep = np.hypot(N[:, 0], N[:, 1])
    a = nz(p, .55, 2) * flow * 2.2
    vx = steep * 1.7 * drop * np.cos(slope) + .55 * np.cos(WIND + a) + rng.normal(0, .35, n)
    vy = steep * 1.7 * drop * np.sin(slope) + .55 * np.sin(WIND + a) + rng.normal(0, .35, n)
    az = np.arctan2(vy, vx)
    lush = np.clip(.5 + .55 * nz(p + 7, .8, 3), 0, 1)
    dry = np.clip(dead + .42 * nz(p + 31, .45, 3) + .16 * nz(p + 3, 3.0, 2), .04, .95)
    dd = rng.random(n) < dry
    st_ = np.where(dd, rng.choice(DEAD, n), np.where(rng.random(n) < .18 + .5 * np.clip(dry, 0, .6), rng.choice(OLIVE, n), rng.choice(GREEN, n)))
    ln = L * rng.gamma(12, 1 / 12, n) * (.55 + .8 * lush) * np.where(dd, .9, 1)
    blades(g, rng, p - N * sink, az, ln, W * rng.uniform(.65, 1.35, n), rng.uniform(.05, .75 if not upright else 1.1 - upright, n) + .25 * dd, rng.uniform(.7, 1.75, n) * (1 - .3 * upright), st_, segs,
           tint=np.clip(tint - .2 + .4 * lush + rng.normal(0, .12, n), 0, 1), power=1.15, daz=rng.normal(0, .4, n), aoh=.10, paint=paint)


def seedheads(g, rng, p, N, H=(.26, .5)):
    n = len(p)
    o = P.Geo()
    GR.panicle(o, rng, p - N * .01, GR.combed(rng, n, 1.6), rng.uniform(*H, n), int(rng.integers(999)), 31, 1.0, .5, .9)
    take(g, o)


def fringe(g, rng, p, out, n_per=1, L=.16, W=.0036, dead=.75, paint=.95, droop=1.0):
    """Grass hanging over an edge: p (N,3) edge points, out (N,2) outward headings."""
    i = np.repeat(np.arange(len(p)), n_per)
    n = len(i)
    r = p[i] + rng.normal(0, .02, (n, 3)) * [1, 1, .5]
    az = np.arctan2(out[i, 1], out[i, 0]) + rng.normal(0, .55, n)
    dd = rng.random(n) < dead
    blades(g, rng, r, az, L * rng.gamma(9, 1 / 9, n), W * rng.uniform(.6, 1.3, n), rng.uniform(.7, 1.5, n), rng.uniform(1.0, 1.75, n) * droop, np.where(dd, rng.choice(DEAD, n), rng.choice(GREEN + OLIVE, n)), 3, power=.8,
           daz=rng.normal(0, .5, n), ao0=.45, paint=paint)


# ------------------------------------------------------------------------------------------------ klambra
class Turfy:
    """What an old turf wall is like where: moss in broad patches, dry and pale or damp and brown, crumbling in places."""

    def __init__(self, seed):
        self.a, self.b, self.c = st.Noise(6000 + seed), st.Noise(6100 + seed), st.Noise(6200 + seed)

    def moss(self, P):
        return self.a(P, .55, 3)

    def paint(self, P):
        d = self.b(P, .45, 2)[..., None]                                       # dry (pale, grey) or damp (brown)
        low = (1 - smooth(P[..., 2:3], .1, .7))
        c = .97 + .05 * d * np.array([1, 1, 1.3]) - .07 * low * np.array([.8, .7, 1.2]) - .05 * np.clip(-d, 0, 1) * np.array([0, 1, 2.0])
        return np.clip(c * (1 + .06 * self.c(P, 2.3, 2)[..., None]), .4, 1)


def klambra(g, place, L, H, rng, z0=.0, hc=(.22, .28), wb=(.17, .36), strip=(.040, .062), tufts=1.0, res=1.0, skip=None, seed=0, mossy=-.42):
    """Herringbone turf: courses of leaning blocks cut with the spade, each course leaning the other way, a long flat strip of turf between courses.
    Blocks are pressed together; the joints are thin, crumbled and partly grown over. H(s): top of the wall. skip(s, z): nothing is built there."""
    Hf = (lambda s: np.asarray(H(np.ravel(s)), float).reshape(np.shape(s))) if callable(H) else (lambda s: np.full(np.shape(s), float(H)))
    z, k = z0, 0
    W = Turfy(seed)
    nz = st.Noise(int(rng.integers(1e6)))
    ss = np.linspace(0, L, 200)
    Hm = float(np.max(Hf(ss)))
    ed = []
    while z < Hm - .02:
        h = rng.uniform(*hc)
        if Hm - z < h * 1.5:
            h = Hm - z
        lean0 = rng.uniform(.42, .75) * (1 if k % 2 else -1)
        s = -rng.random() * .3 - abs(lean0) * h
        l0 = lean0 * h
        while s < L + abs(lean0) * h:
            w = rng.uniform(*wb) * (1.35 if rng.random() < .08 else 1)
            l1 = (lean0 + rng.normal(0, .10)) * h                    # neighbours share the joint between them
            _block(g, place, rng, nz, W, s, w, z, h, l0, l1, L, Hf, res, skip, mossy)
            s += w; l0 = l1
        ed.append((z + h * .02, .35))
        z += h
        hs = rng.uniform(*strip)
        s = -rng.random() * .8
        while s < L:
            w = rng.uniform(.45, 1.25)
            if rng.random() < .93:
                _strip(g, place, rng, nz, W, s, min(s + w, L), z, hs, L, Hf, skip, res, mossy)
            s += w
        ed.append((z + hs * .85, .75))
        z += hs
        k += 1
    # grass that lives in the joints, last year's straw hanging out of them, hair roots in the broken faces
    for z, f in ed:
        m = int(L * 46 * tufts * f)
        q = rng.random(m) * L
        q = q[nz(np.column_stack([q, q * 0 + z * 3]), 1.1, 3) + rng.normal(0, .15, len(q)) > .08]
        ok = z < Hf(q) - .02
        if skip:
            ok &= ~skip(q, np.full(len(q), z))
        q = q[ok]
        if not len(q):
            continue
        p = place(q, np.full(len(q), -.012), np.full(len(q), z) + rng.normal(0, .012, len(q)))
        o = place(q, np.full(len(q), 1.0), np.full(len(q), z)) - p
        fringe(g, rng, p, o[:, :2], 9, .115, .0030, .84, 1.0)
        j = rng.random(len(q)) < .16                                            # a living tuft here and there
        if j.any():
            i = np.repeat(np.nonzero(j)[0], 16)
            blades(g, rng, p[i] + rng.normal(0, .012, (len(i), 3)), np.arctan2(o[i, 1], o[i, 0]) + rng.normal(0, .8, len(i)), rng.gamma(9, .016, len(i)), .0036 * rng.uniform(.7, 1.3, len(i)),
                   rng.uniform(.3, 1.1, len(i)), rng.uniform(.3, 1.4, len(i)), rng.choice(GREEN, len(i)), 3, tint=.8)
    m = int(L * (Hm - z0) * 260 * tufts)
    q, z = rng.random(m) * L, z0 + rng.random(m) * (Hm - z0)
    ok = (z < Hf(q) - .03) & (nz(np.column_stack([q, z]), 1.6, 3) > -.05)
    if skip:
        ok &= ~skip(q, z)
    q, z = q[ok], z[ok]; m = len(q)
    p = place(q, np.full(m, -.006), z); o = place(q, np.full(m, 1.0), z) - p
    blades(g, rng, p, np.arctan2(o[:, 1], o[:, 0]) + rng.normal(0, .9, m), rng.uniform(.02, .07, m), rng.uniform(.0009, .0018, m), rng.uniform(.9, 1.7, m), rng.uniform(.2, 1.3, m), rng.choice(DEAD, m), 2, tint=.7)


def _surf(g, mat, place, S, Y, Z, uvS, uvZ, ang, rng, W, dark=None):
    t = st.tile(mat)
    c, s = np.cos(ang), np.sin(ang)
    o = rng.random(2)
    U = (uvS * c + uvZ * s) / t + o[0]
    V = (-uvS * s + uvZ * c) / t + o[1]
    P_ = place(S.ravel(), Y.ravel(), Z.ravel()).reshape(S.shape + (3,))
    col = W.paint(P_) * rng.uniform(.93, 1.0) * np.array([1 + rng.normal(0, .02), 1, 1 + rng.normal(0, .02)])
    if dark is not None:
        col = col * (1 - dark)[..., None]
    st.sheet(g, mat, P_, np.stack([U, V], -1), np.clip(col, 0, 1), out=place(S.ravel(), Y.ravel() + 1, Z.ravel()).reshape(P_.shape) - P_)


def _crumb(nz, q, a=1.0):
    """the relief of a cut and weathered turf face: broad hollows, washed-out beds, crumbs. q in metres"""
    return a * (.013 * nz(q, 5.0, 2) + .011 * (np.abs(nz(q + 30, 13.0, 2)) - .3) - .012 * smooth(nz(q + 60, 8.0, 3), .25, .8) + .005 * nz(q + 90, 34.0, 2))


def _block(g, place, rng, nz, W, s, w, z, h, l0, l1, L, Hf, res, skip, mossy):
    sc, zc = s + w / 2, z + h / 2
    if sc < -.02 or sc > L + .02:
        return
    top = float(Hf(np.array([np.clip(sc, 0, L)]))[0])
    if z > top - .03 or (skip and skip(np.array([sc]), np.array([zc]))[0]):
        return
    nu, nv = max(9, int(w / .017 * res)) + 2, max(9, int(h / .017 * res)) + 2
    a = np.r_[-1.0, np.linspace(-1, 1, nu - 2), 1.0]; b = np.r_[0.0, np.linspace(0, 1, nv - 2), 1.0]
    u, v = np.meshgrid(a, b, indexing="ij")
    rim = np.zeros_like(u); rim[0] = rim[-1] = 1; rim[:, 0] = rim[:, -1] = 1               # the last ring turns back into the joint
    lean = (l0 + l1) / 2
    X = u * w * .5
    S = s + w * (u + 1) / 2 + (l0 * (1 - u) / 2 + l1 * (1 + u) / 2) * (v - .5) + u * .004
    Z = z + v * (h + .012) - .006
    # one bend for the whole wall, so that what touches goes on touching
    S = S + .016 * nz(np.stack([S * 1.5, Z * 3, 0 * u], -1), 1.6, 2)
    Z = Z + .012 * nz(np.stack([S * 1.2, Z * 2, 0 * u + 7], -1), 1.2, 2)
    q = np.stack([S, Z, 0 * S + s * .37], -1)
    # distance to the block's own edge: the arrises have crumbled away, unevenly
    e = np.minimum((1 - np.abs(u)) * w / 2, np.minimum(v, 1 - v) * h)
    er = .014 + .012 * nz(q, 4.0, 2)
    crumble = -.020 * np.exp(-(e / np.maximum(er, .004)) ** 1.5)
    slump = -.05 * smooth(nz(np.array([[s * 1.3, z * 2, 5.0]]), 1.0, 2)[0], .55, .95) * (.3 + .7 * np.abs(nz(q + 9, 2.0, 2)))
    under = -.010 * (1 - v) * rng.uniform(0, 1.8)
    beds = .0035 * np.sin(((S - sc) * -.45 + (Z - z) * .9) * 230 + 5 * nz(q, 3.0, 2))
    Y = rng.normal(0, .008) + crumble + slump + under + beds + _crumb(nz, q) - rim * .055
    S = np.clip(S, 0, L); Z = np.minimum(Z, Hf(S))
    P = place(np.array([sc]), np.array([0.]), np.array([zc]))
    m = "ST_TurfRust" if W.moss(P)[0] + mossy + rng.normal(0, .16) > 0 else "ST_TurfOld"
    _surf(g, m, place, S, Y, Z, S - sc, Z - z, np.arctan2(h, lean) - np.pi / 2 + rng.normal(0, .25), rng, W, .30 * rim + .16 * np.exp(-e / .008))


def Z_(v, z, h):
    return v * h * 2 + z


def _strip(g, place, rng, nz, W, a, b, z, h, L, Hf, skip, res, mossy):
    """One long thin sod lying flat, its ragged edge out."""
    a, b = max(a, 0), min(b, L)
    if b - a < .06:
        return
    n = max(4, int((b - a) / .02 * res))
    if skip is not None:
        k = ~skip(np.linspace(a, b, n), np.full(n, z))
        if not k.any():
            return
        i = np.where(k)[0]; r = max(np.split(i, np.where(np.diff(i) != 1)[0] + 1), key=len)
        x = np.linspace(a, b, n); a, b = x[r[0]], x[r[-1]]
        if b - a < .06:
            return
        n = max(4, int((b - a) / .02 * res))
    x = np.r_[a, np.linspace(a, b, n), b]; w = np.r_[0.0, np.linspace(0, 1, 5), 1.0]
    s, v = np.meshgrid(x, w, indexing="ij")
    rim = np.zeros_like(s); rim[0] = rim[-1] = 1; rim[:, 0] = rim[:, -1] = 1
    q = np.stack([s, v * h * .8 + z, 0 * s + 3], -1)
    Y = .002 + .016 * nz(q, 3.0, 3) + _crumb(nz, q + 7) - .006 * np.abs(2 * v - 1) - rim * .05 - .035 * smooth(nz(q * [1, 0, 1] + 50, 2.2, 2), .35, .8)
    Z = z + h * (.5 + (v - .5) * (1.35 + .45 * nz(q * [1, 0, 0] + 20, 3.0, 2)))
    Z = Z + .012 * nz(np.stack([s * 1.2, Z * 2, 0 * s + 7], -1), 1.2, 2)
    H = Hf(s)
    if z > H.mean() - .01:
        return
    Z = np.minimum(Z, H)
    P = place(np.array([(a + b) / 2]), np.array([0.]), np.array([z]))
    m = "ST_TurfRust" if W.moss(P)[0] + mossy + rng.normal(0, .2) > 0 else "ST_TurfOld"
    _surf(g, m, place, s, Y, Z, s, Z, rng.normal(0, .06), rng, W, .30 * rim)


# ------------------------------------------------------------------------------------------------ sods on a roof
class Sward:
    """What grows where on a roof, in patches of half a metre to two metres: green or straw, tall or short, mossy, worn."""

    def __init__(self, seed, green=.0):
        self.n = [st.Noise(7000 + 13 * seed + i) for i in range(5)]
        self.g0 = green

    def green(self, p):
        return np.clip(.50 + self.g0 + .75 * self.n[0](p, .50, 3) + .22 * self.n[1](p, 2.6, 2), 0, 1)

    def tall(self, p):
        return smooth(self.n[2](p, .55, 2) + .25 * self.n[1](p + 9, 2.2, 2), -.05, .55)

    def moss(self, p):
        return smooth(self.n[3](p, .8, 3), .30, .62)

    def lump(self, p):
        """height of the mat in metres: old tussocks, sunken joints between the sods, hollows"""
        a = .5 + .5 * np.clip(self.n[4](p, 3.4, 2) * 1.5, -1, 1)
        return .046 * a ** 1.5 + .022 * (1 - np.abs(self.n[1](p + 3, 6.5, 2)) * 1.8) + .006 * self.n[2](p, 19.0, 2) - .024 * smooth(np.abs(self.n[0](p + 7, 1.6, 1)), .10, .0)


def refine(Pg, d=.035, even=False):
    """a sheet resampled to cells of about d"""
    from scipy.interpolate import RectBivariateSpline
    nu, nv = Pg.shape[:2]
    lu = np.linalg.norm(np.diff(Pg, axis=0), axis=-1).max(1); lv = np.linalg.norm(np.diff(Pg, axis=1), axis=-1).max(0)
    if even:
        lu = lu + lu[::-1]
        lu = lu / 2
    a, b = np.r_[0, np.cumsum(np.maximum(lu, 1e-5))], np.r_[0, np.cumsum(np.maximum(lv, 1e-5))]
    u, v = np.linspace(0, a[-1], max(4, int(a[-1] / d))), np.linspace(0, b[-1], max(4, int(b[-1] / d)))
    return np.stack([RectBivariateSpline(a, b, Pg[..., k], kx=1, ky=1)(u, v) for k in range(3)], -1)


def normals(P):
    N = np.zeros_like(P)
    N[1:-1, 1:-1] = np.cross(P[2:, 1:-1] - P[:-2, 1:-1], P[1:-1, 2:] - P[1:-1, :-2])
    N[0], N[-1], N[:, 0], N[:, -1] = N[1], N[-2], N[:, 1], N[:, -2]
    N = norm(N)
    return -N if N[..., 2].mean() < 0 else N


def sod_sheet(g, rng, Pg, seed=0, F=None, d=.035, amp=1.0, uv=None, weld=None, wrap=False):
    """The matted skin of a sod roof: tussocks, sunken joints, last year's grass (ST_SodMat). weld: index along v (0 or -1) where both halves of a
    hipped roof meet: there it moves straight up, so that both sides make the same line. -> the sheet as built, its normals, the field"""
    F = F or Sward(seed)
    P0_ = refine(Pg, d, weld is not None)
    N = normals(P0_)
    if weld is not None:
        N[:, weld] = [0, 0, 1]
    if wrap:
        N[0] = N[-1] = norm(N[1] + N[-2])
    P2 = P0_ + N * (amp * F.lump(P0_))[..., None]
    if wrap:
        P2[-1] = P2[0]
    N = normals(P2)
    t = st.tile("ST_SodMat")
    if uv is None:
        uv = np.stack([P2[..., 0], P2[..., 1] * 1.25], -1)
    elif isinstance(uv, str):                                  # "arc": lengths along the sheet
        uv = np.stack(np.broadcast_arrays(np.r_[0, np.cumsum(np.linalg.norm(np.diff(P2.mean(1), axis=0), axis=1))][:, None], np.r_[0, np.cumsum(np.linalg.norm(np.diff(P2, axis=1), axis=-1).mean(0))][None]), -1)
    gr, mo = F.green(P2)[..., None], F.moss(P2)[..., None]
    c = np.array([1.0, .95, .84]) * (1 - gr) + np.array([.74, .88, .52]) * gr
    c = c * (1 - mo) + np.array([.62, .74, .30]) * mo
    c = c * (.40 + .20 * smooth(F.lump(P0_), .01, .05))[..., None]          # what shows between the blades lies in their shade
    fl = np.cross(P2[1:, :-1] - P2[:-1, :-1], P2[:-1, 1:] - P2[:-1, :-1])[..., 2].sum() < 0      # the whole sheet decides: one corner can stand upright
    st.sheet(g, "ST_SodMat", P2, uv / t, np.clip(c, 0, 1), flip=fl)
    return P2, N, F


def grow(g, rng, S, F, dens=1.0, ok=None, L=1.0, wide=1.0, tall=1.0, flowers=1.0, ridge=None, mat=True):
    """Everything standing on the skin S: (1) flat straw and short shoots that hide it from any side, (2) the sward in tufts, (3) stands of tall
    fescue with seed heads, (4) moss, flowers, clover. Counts are per square metre."""
    ar = np.linalg.norm(np.cross(S[1:, 1:] - S[:-1, :-1], S[:-1, 1:] - S[1:, :-1]), axis=-1).sum() / 2

    def pts(n, w=None):
        p, N, _ = scatter(rng, S, int(ar * n * dens))
        if ok is not None:
            k = ok(p); p, N = p[k], N[k]
        if w is not None:
            k = rng.random(len(p)) < w(p); p, N = p[k], N[k]
        return p, N

    def heads_(p, N, amp, sd, down=1.0):
        sl, sa = np.hypot(N[:, 0], N[:, 1]), np.arctan2(N[:, 1], N[:, 0])
        a = F.n[4](p + 60, .5, 2) * 2.0
        vx = sl * 1.9 * down * np.cos(sa) + amp * np.cos(WIND + a) + rng.normal(0, sd, len(p))
        vy = sl * 1.9 * down * np.sin(sa) + amp * np.sin(WIND + a) + rng.normal(0, sd, len(p))
        az = np.arctan2(vy, vx)
        lim = np.pi / 2 + np.arctan(sl / np.maximum(N[:, 2], .2)) * np.cos(az - sa)               # the lean at which a blade lies on the slope
        return az, lim
    if mat:
        p, N = pts(1900 / wide)
        az, lim = heads_(p, N, .5, .8)
        n = len(p); gr = F.green(p)
        dd = rng.random(n) > gr * .55
        blades(g, rng, p + N * .002, az, rng.uniform(.06, .18, n) * L ** .5, rng.uniform(.0045, .0090, n) * wide, lim - rng.uniform(.03, .55, n), rng.uniform(-.2, .25, n), np.where(dd, rng.choice(DEAD, n), rng.choice(GREEN + OLIVE, n)), 1,
               tint=rng.uniform(.4, 1, n), ao0=.86, paint=.92, lie=N)
    p, N = pts(960 / wide)
    p = clumped(rng, p, share=.40, k=11)
    az, lim = heads_(p, N, .55, .45)
    n = len(p); gr, tl = F.green(p), F.tall(p)
    x = rng.random(n)
    dd = x > .30 + .62 * gr
    sp = np.where(dd, rng.choice(DEAD, n), np.where(rng.random(n) < .15 + .55 * (1 - gr), rng.choice(OLIVE, n), rng.choice(GREEN, n)))
    ln = L * .165 * rng.gamma(9, 1 / 9, n) * (.62 + .75 * tl) * (1 - .45 * F.moss(p))
    p0 = np.clip(rng.uniform(.05, .85, n), 0, lim - .1)
    blades(g, rng, p - N * .010, az, ln, wide * .0046 * rng.uniform(.65, 1.4, n), p0, np.minimum(rng.uniform(.5, 1.7, n), lim - p0 - .02), sp, 2, tint=np.clip(.62 + .25 * gr + rng.normal(0, .12, n), 0, 1), daz=rng.normal(0, .4, n), aoh=.05, ao0=.66, power=1.15, lie=N)
    # stands of tall grass
    p, N = pts(520 * tall / wide, lambda q: F.tall(q) ** 1.6 * .85)
    p = clumped(rng, p, share=.55, k=16)
    az, lim = heads_(p, N, .75, .35, .7)
    n = len(p); gr = F.green(p)
    if n:
        dd = rng.random(n) > .25 + .55 * gr
        p0 = np.clip(rng.uniform(.02, .5, n), 0, lim - .2)
        blades(g, rng, p - N * .012, az, L * rng.gamma(14, .34 / 14, n), wide * .0043 * rng.uniform(.7, 1.3, n), p0, np.minimum(rng.uniform(.5, 1.6, n), lim - p0 + .05), np.where(dd, rng.choice([18, 19, 20, 22, 23], n), rng.choice(GREEN + OLIVE, n)), 4,
               tint=np.clip(.6 + .3 * gr + rng.normal(0, .12, n), 0, 1), daz=rng.normal(0, .5, n), aoh=.10, ao0=.5, lie=N)
        k = rng.random(n) < .075
        seedheads(g, rng, p[k], N[k], (L * .32, L * .60))
    # moss, flowers
    p, N = pts(.12, lambda q: F.moss(q))
    cushions(g, rng, p, N, (.45, 1.05), ("PL_moss_cushion_b",), 1.0)
    o = P.Geo()
    p, N = pts(1.7 * flowers, lambda q: smooth(F.n[3](q + 40, .5, 2), .05, .45))
    for i in range(len(p)):
        o.stamp(A.buttercup(int(rng.integers(9)), L * rng.uniform(.17, .30)) if rng.random() < .68 else A.daisy(int(rng.integers(9)), L * rng.uniform(.12, .2)), A.euler(rng.random(1) * 6.28, np.array([.2])), p[i:i + 1])
    take(g, o)


def sod_edge(g, rng, E, out, h=.2, depth=.30, rows=None, proud=.03, closed=False, sag=.0, seed=0, layer=(.055, .095), fr=1.0, green=.4):
    """The cut edge of a sod roof: separate sods stacked two or three deep along the line E (N, 3), out (N, 2) = outward. Each is a closed lump
    with a ragged front, crumbs, roots and dead grass hanging from its lip."""
    E, out = np.asarray(E, float), norm(np.asarray(out, float))
    l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))]
    nz = st.Noise(800 + int(rng.integers(9e5)))
    f = lambda a, s: np.stack([np.interp(s, l, a[:, k]) for k in range(a.shape[1])], 1)  # noqa: E731
    z, r = .012, 0
    W = Turfy(seed)
    pf, of = [], []
    while z < h - .02:
        t = min(rng.uniform(*layer), h - z)
        if h - z - t < .03:
            t = h - z
        s = -rng.random() * .4 if not closed else 0.0
        while s < l[-1]:
            w = rng.uniform(.30, .62)
            a, b = max(s, 0) - (.004 if s > 0 else 0), min(s + w, l[-1]) + .004
            if l[-1] - b < .12:
                b = l[-1]
            if b - a > .05:
                n = max(5, int((b - a) / .028))
                x = np.r_[a, a, np.linspace(a, b, n), b, b]
                # section ring: top back, along the lip, down the front, back under
                yy = np.array([-1, -.55, -.16, -.05, -.012, 0, -.004, -.014, -.05, -.16, -1.0]); zz = np.array([1.16, 1.14, 1.10, 1.03, .86, .62, .38, .14, -.06, -.12, -.12])
                m = len(yy)
                X_, J = np.meshgrid(x, np.arange(m + 1) % m, indexing="ij")
                fp = f(E, np.clip(x, 0, l[-1])); fo = norm(f(out, np.clip(x, 0, l[-1])))
                q = np.stack([X_, yy[J] * depth * .8 + 5 * r, zz[J] * t + z], -1)
                pr = proud * (1 - .40 * r) + rng.normal(0, .007) + .020 * nz(np.stack([x, 0 * x + r, 0 * x], -1), 2.4, 2)
                front = np.exp(-((yy[J]) / .12) ** 2)
                Y = yy[J] * depth + pr[:, None] + front * (_crumb(nz, q, 1.7) + .018 * nz(q * [1, 1, .6], 4.0, 2) - .030 * smooth(nz(q + 77, 3.1, 2), .35, .9))
                Zz = -z - (1 - zz[J]) * t + .012 * nz(np.stack([X_, 0 * X_ + z * 0 + 8, 0 * X_], -1), 2.2, 2) * front + .008 * nz(q + 8, 7.0, 2) * front - sag * r * .01
                cap = np.zeros(len(x)); cap[0] = cap[-1] = 1                       # ends close to a line in the middle of the section
                Y = Y * (1 - cap[:, None]) + (-.5 * depth) * cap[:, None]; Zz = Zz * (1 - cap[:, None]) + (-z - .5 * t) * cap[:, None]
                P_ = np.concatenate([(fp[:, None, :2] + fo[:, None] * Y[..., None]), (fp[:, 2][:, None] + Zz)[..., None]], -1)
                per = np.r_[0, np.cumsum(np.hypot(np.diff(yy[np.r_[0:m, 0]]) * depth, np.diff(zz[np.r_[0:m, 0]]) * t))]
                mt = "ST_TurfRust" if W.moss(P_[n // 2, 4][None])[0] + rng.normal(0, .2) > .42 else "ST_TurfOld"
                tl = st.tile(mt); o = rng.random(2)
                c = W.paint(P_) * rng.uniform(.88, 1.0) * (1 - .25 * smooth(-yy[J], .1, .5))[..., None]
                c = np.clip(c, 0, 1)
                st.sheet(g, mt, P_[1:-1], np.stack([X_ / tl + o[0], per[None] / tl + o[1] + 0 * X_], -1)[1:-1], c[1:-1], away=P_.mean((0, 1)))
                for e, r_ in ((0, 1), (-1, -2)):                                  # the cut ends, mapped flat (as part of the tube they would smear)
                    tg = P_[e, 0] - P_[len(x) // 2, 0]
                    Q = np.stack([P_[r_], P_[r_] * .5 + P_[e] * .5, P_[e]]); y_ = np.stack([Y[r_], (Y[r_] + Y[e]) / 2, Y[e]]); z_ = np.stack([Zz[r_], (Zz[r_] + Zz[e]) / 2, Zz[e]])
                    st.sheet(g, mt, Q, np.stack([y_, z_], -1) / tl + o + .37, np.stack([c[r_], c[r_] * .92, c[r_] * .85]), out=tg)
                k = np.linspace(2, len(x) - 3, max(2, int((b - a) / .02))).astype(int)
                pf.append(P_[k, 2]); of.append(fo[k])
            s += w * rng.uniform(.96, 1.0)
        z += t; r += 1
    if fr and pf:
        p, o = np.concatenate(pf), np.concatenate(of)
        fringe(g, rng, p, o, max(1, int(round(2 * fr))), .09, .0034, dead=1 - green * .5)
        q = p[rng.integers(0, len(p), int(len(p) * 2.2 * fr))]                       # roots
        n = len(q)
        blades(g, rng, q - [0, 0, 1] * rng.uniform(0, .07, (n, 1)), rng.random(n) * 6.28, rng.uniform(.03, .10, n), rng.uniform(.0008, .0016, n), rng.uniform(1.6, 2.7, n), rng.uniform(-.3, .6, n), rng.choice(DEAD, n), 2, tint=.6)
    return h


def lip(g, rng, E, out, L=.24, per=120, green=.45, wide=1.0):
    """The grass that hangs over the eaves: long, combed outwards, green and straw. per: blades per metre"""
    l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))]
    n = int(l[-1] * per * 1.9)
    s = rng.random(n) * l[-1]
    nz = st.Noise(int(rng.integers(9e5)))
    s = s[rng.random(n) < np.clip(.75 + .6 * nz(np.stack([s, 0 * s], 1), 1.1, 2), .15, 1)]; n = len(s)
    f = lambda a: np.stack([np.interp(s, l, a[:, k]) for k in range(a.shape[1])], 1)  # noqa: E731
    e, o = f(np.asarray(E, float)), norm(f(np.asarray(out, float)))
    e = e - np.column_stack([o, 0 * s]) * rng.uniform(-.01, .10, n)[:, None] + [0, 0, .004]
    dd = rng.random(n) > green + .3 * nz(np.stack([s, 0 * s + 5], 1), .7, 2)
    blades(g, rng, e, np.arctan2(o[:, 1], o[:, 0]) + rng.normal(0, .55, n), L * rng.gamma(8, 1 / 8, n) * (.8 + .5 * np.clip(nz(np.stack([s, 0 * s + 9], 1), .9, 2), -.6, 1)), wide * .0046 * rng.uniform(.6, 1.4, n), rng.uniform(.7, 1.75, n), rng.uniform(.9, 1.7, n),
           np.where(dd, rng.choice(DEAD, n), rng.choice(GREEN + OLIVE, n)), 3, power=.85, daz=rng.normal(0, .5, n), ao0=.55, tint=.75)


# ------------------------------------------------------------------------------------------------ at the foot of the wall
def nettle(g, rng, at, h=.55, tint=.85):
    s = np.linspace(0, 1, 8)
    a = rng.random() * 6.28
    k = rng.uniform(.03, .22)
    q = np.column_stack([np.cos(a) * k * s ** 1.8, np.sin(a) * k * s ** 1.8, s]) * h
    o = P.Geo()
    P.tubes(o, "pl_heath", q[None], np.linspace(.0030, .0014, 8)[None], sides=4, uspan=P.U(30), v0=0, vscale=1 / h, bend=(s ** 1.5 * .8)[None], cap=False)
    m = int(h / .055)
    for i in range(1, m + 1):
        t = i / m
        c = np.array([np.interp(t, s, q[:, j]) for j in range(3)])
        L = .085 * np.sin(np.pi * np.clip(.18 + .72 * t, 0, 1)) ** .8 * rng.uniform(.8, 1.15) * (h / .55) ** .5
        for d in (0, np.pi):
            o.stamp(A.leafg(LEAF[int(rng.integers(len(LEAF)))], L * 1.15, cup=.30, droop=.55, wave=.05, seed=int(rng.integers(99)), wide=.72, pet=.22, lo=True),
                    A.lay(np.array([a + d + (i % 2) * 1.57 + rng.normal(0, .2)]), np.array([.35 - .5 * (1 - t) + rng.normal(0, .12)])), c[None], bend0=.6 * t, bends=.2, phase=rng.random(1), tint=np.array([.42 + .2 * t]))
    take(g, o.moved(np.eye(3), at), tint * np.array([.80, .92, .72]))


LEAF = ["birch0", "birch1", "birch2"]


def foot(g, rng, pts, out, dens=1.0, L=.20, avoid=None, nettles=0.0, green=.12):
    """Uncut grass standing against a wall foot; pts (N,2) along it, out (N,2)."""
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    c = np.concatenate([[0], np.cumsum(seg)])
    n = int(c[-1] * 620 * dens)
    s = rng.random(n) * c[-1]
    nz = st.Noise(int(rng.integers(9e5)))
    den = np.clip(.62 + .8 * nz(np.column_stack([s, 0 * s]), .7, 3), .06, 1)
    s = s[rng.random(n) < den]
    n = len(s)
    f = lambda a: np.stack([np.interp(s, c, a[:, k]) for k in (0, 1)], 1)  # noqa: E731
    q, o = f(np.asarray(pts, float)), norm(f(np.asarray(out, float)))
    d = rng.gamma(1.6, .055, n) - .05
    p = np.column_stack([q + o * d[:, None], np.full(n, -.01)])
    ok = np.ones(n, bool) if avoid is None else ~avoid(p[:, :2])
    p, o, d, s = p[ok], o[ok], d[ok], s[ok]
    n = len(p)
    p = clumped(rng, p, share=.75, k=14)
    ln = L * rng.gamma(9, 1 / 9, n) * (1.25 - np.clip(d / .35, 0, .8)) * (.6 + .8 * np.clip(.5 + nz(np.column_stack([s, 0 * s + 5]), .6, 2), 0, 1))
    dd = rng.random(n) < green + .10 * (d < .04)
    blades(g, rng, p, np.arctan2(o[:, 1], o[:, 0]) + rng.normal(0, 1.1, n), ln, rng.uniform(.0036, .0076, n), rng.uniform(.02, .5, n), rng.uniform(.4, 1.6, n),
           np.where(dd, rng.choice(DEAD, n), rng.choice(GREEN + OLIVE[:2], n)), 3, tint=rng.normal(.7, .15, n), aoh=.06)
    m = rng.poisson(nettles * c[-1])
    for _ in range(m):
        t = rng.random() * c[-1]
        qq = np.array([np.interp(t, c, np.asarray(pts)[:, k]) for k in (0, 1)]); oo = norm(np.array([np.interp(t, c, np.asarray(out)[:, k]) for k in (0, 1)]))
        for _ in range(rng.integers(3, 7)):
            x = qq + oo * rng.uniform(.03, .38) + rng.normal(0, .14, 2)
            if avoid is None or not avoid(x[None])[0]:
                nettle(g, rng, np.array([x[0], x[1], -.01]), rng.uniform(.30, .72))


def cushions(g, rng, p, N, s=(.35, .8), k=("PL_moss_cushion_b",), tint=.95):
    for q, n in zip(p, N):
        plant(g, k[int(rng.integers(len(k)))], q - n * .012, rng, s=rng.uniform(*s), up=n, tint=tint)


def earth(g, rng, blobs, seed=0, mat="ST_Earth", res=.07, h=.006, fade=1.1, mask=None, tufts=1.0, rough=.35, col=1.0):
    """Worn ground: a film of trodden earth or shingle that breaks up into crumbs and islands and is gone after `fade` metres. The slot is
    alpha-tested; cover (uv1.x) falls from 1 to 0. blobs: [(x, y, radius)] or [((x0, y0), (x1, y1), radius)] joined together."""
    nz = st.Noise(900 + seed)
    bl = [((b[0], b[1]), (b[0], b[1]), b[2]) if len(b) == 3 and np.ndim(b[0]) == 0 else b for b in blobs]
    lo = np.min([np.minimum(a, b) - np.array(r) - fade for a, b, r in bl], 0); hi = np.max([np.maximum(a, b) + np.array(r) + fade for a, b, r in bl], 0)
    x, y = np.arange(lo[0], hi[0] + res, res), np.arange(lo[1], hi[1] + res, res)
    X, Y = np.meshgrid(x, y, indexing="ij")
    q = np.stack([X, Y], -1)

    def cover(q):
        d = np.full(q.shape[:-1], 9.0)
        for a, b, r in bl:
            a, b = np.asarray(a, float), np.asarray(b, float); ab = b - a
            t = np.clip(((q - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
            d = np.minimum(d, np.linalg.norm(q - a - t[..., None] * ab, axis=-1) - r)
        d = d + rough * nz(q, .9, 3) + .4 * rough * nz(q, 3.0, 2)
        return np.clip(1 - (d + fade * .35) / fade, 0, 1) ** .9
    C = cover(q)
    Z = h * smooth(C, .1, .8) + .008 * nz(q, 2.2, 3) * C ** 2 + .005 * nz(q, 7.0, 2) * C ** 2
    if mask is not None:
        C = C * mask(q)
    Pg = np.concatenate([q, np.maximum(Z, .0015)[..., None]], -1)
    t = st.grid_tris(*C.shape)
    t = t[C.ravel()[t].max(1) > .02]
    if not len(t):
        return cover
    u = np.unique(t); k = np.zeros(C.size, int); k[u] = np.arange(len(u))
    tn = (.90 + .12 * nz(q, .8, 2))[..., None] * np.array([1, .99, .97]) * col
    p = Pg.reshape(-1, 3)[u]
    n = np.cross(p[k[t][:, 1]] - p[k[t][:, 0]], p[k[t][:, 2]] - p[k[t][:, 0]])[:, 2].sum()
    g.add(mat, p, k[t] if n > 0 else k[t][:, ::-1], q.reshape(-1, 2)[u] / st.tile(mat), np.clip(tn.reshape(-1, 3)[u], 0, 1), uv1=np.column_stack([C.ravel()[u], 0 * u]))
    g.wear = getattr(g, "wear", []) + [(mat, bl, fade)]
    if tufts:                                                                     # grass closing in, thinner and shorter the more it is trodden
        ar = (hi - lo).prod()
        m = int(ar * 95 * tufts)
        z = lo + rng.random((m, 2)) * (hi - lo)
        c = cover(z)
        z = z[rng.random(m) < np.where(c > 0, np.clip(1.15 - 1.5 * c, 0, 1) * smooth(c, 0, .12), 0)]
        c = cover(z)
        i = np.repeat(np.arange(len(z)), 11); n = len(i)
        a = rng.random(n) * 6.28
        blades(g, rng, np.column_stack([z[i] + rng.normal(0, .035, (n, 2)), np.full(n, -.004)]), a, .085 * rng.gamma(6, 1 / 6, n) * (1.15 - .8 * c[i]), rng.uniform(.0030, .0055, n), rng.uniform(.1, 1.1, n), rng.uniform(.4, 1.5, n),
               np.where(rng.random(n) < .30, rng.choice(DEAD, n), rng.choice(GREEN + OLIVE[:3], n)), 3, tint=.75)
        m = int(ar * 26)                                                              # crumbs and small stones trodden loose
        z = lo + rng.random((m, 2)) * (hi - lo); c = cover(z)
        z = z[rng.random(m) < smooth(c, .02, .4) * .8]
        import stones as X
        for a in z:
            X.loose(g, a, .022 + .05 * rng.random() ** 3, rng, z=.002, sink=.25, lod=3)
    return cover


def bilerp(Pg, u, v):
    """Point of a grid sheet at fractional indices."""
    i, j = np.clip(np.floor(u).astype(int), 0, Pg.shape[0] - 2), np.clip(np.floor(v).astype(int), 0, Pg.shape[1] - 2)
    a, b = (u - i)[..., None], (v - j)[..., None]
    return Pg[i, j] * (1 - a) * (1 - b) + Pg[i + 1, j] * a * (1 - b) + Pg[i + 1, j + 1] * a * b + Pg[i, j + 1] * (1 - a) * b

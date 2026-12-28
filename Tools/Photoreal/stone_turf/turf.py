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
LO, HI = np.array([.60, .64, .58]), np.array([1.0, 1.0, 1.0])


def take(g, pg, tint=1.0, ao=.62):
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


def blades(g, rng, r, az, L, W, p0, bend, strips, segs=4, tint=.5, ao=.7, paint=1.0, **k):
    n = len(r)
    if n == 0:
        return
    f = lambda v: v if np.ndim(v) else np.full(n, float(v))  # noqa: E731
    o = P.Geo()
    k.setdefault("ao0", .3); k.setdefault("aoh", .06)
    P.ribbons(o, "pl_grass", r, f(az), f(L), f(W), f(p0), f(bend), P.U(strips), rng, segs=segs, cols=2, tint=f(tint), **k)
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
def klambra(g, place, L, H, rng, z0=.0, hc=(.23, .29), wb=(.19, .33), strip=(.045, .075), mossy=lambda s, z: .5, tufts=1.0, res=1.0, skip=None, plain=0.0, tint=(.80, 1.0)):
    """Herringbone turf: courses of leaning wedge blocks, each course leaning the other way, a long flat strip of turf between courses.
    H(s): top of the wall. place: a stones.OnPath. skip(s, z): True where nothing is built. -> top height function is H"""
    Hf = (lambda s: np.asarray(H(np.ravel(s)), float).reshape(np.shape(s))) if callable(H) else (lambda s: np.full(np.shape(s), float(H)))
    z, k = z0, 0
    nz = st.Noise(int(rng.integers(1e6)))
    Hm = float(np.max(Hf(np.linspace(0, L, 200))))
    ed_s, ed_z = [], []
    while z < Hm - .02:
        h = rng.uniform(*hc)
        if Hm - z < h * 1.5:
            h = Hm - z
        lean = rng.uniform(.38, .66) * (1 if k % 2 else -1) * h * 1.25
        s = -rng.random() * .3 - abs(lean)
        while s < L + abs(lean):
            w = rng.uniform(*wb)
            _block(g, place, rng, nz, s, w, z, h, lean + rng.normal(0, .02), L, Hf, mossy, res, skip, tint)
            s += w * rng.uniform(.97, 1.0)
        z += h
        # the long strip
        hs = rng.uniform(*strip)
        s = -rng.random()
        while s < L:
            w = rng.uniform(.7, 1.6)
            _strip(g, place, rng, nz, s, min(s + w, L + .02), z, hs, L, Hf, mossy, skip, tint)
            s += w * .995
        m = int(L * 34 * tufts)
        if m:
            q = rng.random(m) * L
            q = q[nz(np.column_stack([q * 1.0, q * 0 + z * 3]), 1.3, 2) > .08]
            ed_s.append(q); ed_z.append(np.full(len(q), z + hs * .9))
        z += hs
        k += 1
    if ed_s:
        s, z = np.concatenate(ed_s), np.concatenate(ed_z)
        ok = z < Hf(s) - .02
        if skip:
            ok &= ~skip(s, z)
        s, z = s[ok], z[ok]
        p = place(s, np.full(len(s), -.01), z)
        o = place(s, np.full(len(s), 1.0), z) - p
        fringe(g, rng, p, o[:, :2], 11, .13, .0038, .86, 1.0)


def _shade(z, y, rng, H=None):
    return 1.0


def _surf(g, mat, place, S, Y, Z, uvS, uvZ, col, ang, rng):
    t = st.tile(mat)
    c, s = np.cos(ang), np.sin(ang)
    o = rng.random(2)
    U = (uvS * c + uvZ * s) / t + o[0]
    V = (-uvS * s + uvZ * c) / t + o[1]
    P_ = place(S.ravel(), Y.ravel(), Z.ravel()).reshape(S.shape + (3,))
    st.sheet(g, mat, P_, np.stack([U, V], -1), col, out=place(S.ravel(), Y.ravel() + 1, Z.ravel()).reshape(P_.shape) - P_)


def _block(g, place, rng, nz, s, w, z, h, lean, L, Hf, mossy, res, skip, tint):
    nu, nv = int(13 * res) + 1, int(14 * res) + 1
    u, v = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    e = .84
    # the outer ring folds back into the wall: the joint
    fu = np.clip((np.abs(u) - e) / (1 - e), 0, 1)
    fv = np.clip((np.abs(2 * v - 1) - e) / (1 - e), 0, 1)
    fold = np.maximum(fu, fv)
    uu = np.sign(u) * np.minimum(np.abs(u) / e, 1)
    vv = np.clip((v - .5) / e, -.5, .5) + .5
    q0 = np.stack([uu * w * 3 + s * 7, vv * h * 7, 0 * u + z * 3], -1)
    S = s + w / 2 + uu * w * .5 * (.985 + .02 * nz(q0, 1.0, 2)) + lean * (vv - .5) + .010 * nz(q0 + 9, 1.3, 2)
    Z = z + vv * h + .008 * nz(q0 + 4, 1.4, 2) + (fv * .004)
    prof = rng.uniform(-.030, .022)
    bulge = .009 * (1 - uu ** 2) * (1 - (2 * vv - 1) ** 2)
    under = -.016 * (1 - vv) * rng.uniform(.2, 1.6)                       # washed out below, the upper edge stands proud
    corner = -.030 * np.clip(np.abs(uu) + np.abs(2 * vv - 1) - 1.35, 0, 1) / .65
    ly = np.sin((uu * w / 2 * np.cos(.6) + vv * h * .6) * 150 + 3 * nz(q0, .8, 2)) * .0022     # its own thin beds
    Y = prof + bulge + under + corner + ly + .020 * nz(q0 * 1.0 + 20, 1.5, 3) + .017 * (np.abs(nz(q0 + 30, 3.0, 2)) - .3) - fold * .11
    sc, zc = s + w / 2, z + h / 2
    if sc < -.02 or sc > L + .02:
        return
    S = np.clip(S, 0, L)
    top = float(Hf(np.array([sc]))[0])
    if z > top - .03 or (skip and skip(np.array([sc]), np.array([zc]))[0]):
        return
    Z = np.minimum(Z, Hf(S))
    m = "ST_TurfMossy" if rng.random() < mossy(sc, zc) else "ST_TurfCrumb"
    val = rng.uniform(*tint)
    k = rng.normal(0, .05)
    col = val * np.array([1 + k, 1, 1 - k])
    C = np.clip(col * (1 - .72 * smooth(fold, .1, 1.0))[..., None] * (.80 + .20 * vv)[..., None], 0, 1)
    if m == "ST_TurfMossy":
        C = C * [.80, .88, 1.0]                                             # its rust is too loud on a whole block
    _surf(g, m, place, S, Y, Z, uu * w / 2 + np.sign(u) * fu * .09, vv * h + np.sign(2 * v - 1) * fv * .09, C, (np.arctan2(h, lean) if lean else 0) + rng.normal(0, .5), rng)


def _strip(g, place, rng, nz, a, b, z, h, L, Hf, mossy, skip, tint):
    a, b = max(a, 0), min(b, L)
    if b - a < .05:
        return
    n = max(4, int((b - a) / .035))
    s, v = np.meshgrid(np.linspace(a, b, n), np.linspace(0, 1, 7), indexing="ij")
    f = np.clip(np.abs(2 * v - 1) * 1.5 - .5, 0, 1)
    q = np.stack([s * 6, v * h * 6, 0 * s + z * 5], -1)
    en = np.minimum(np.clip((s - a) / .03, 0, 1), np.clip((b - s) / .03, 0, 1))
    Y = .004 + .020 * nz(q, 1.3, 3) + .013 * nz(q, 4, 2) - f ** 2 * .07 - (1 - en) * .03
    Z = z + h * np.clip((v - .5) * 1.12 + .5, -.06, 1.06) + .016 * nz(q * [1, 0, 1] + 3, 1.0, 3)
    H = Hf(s)
    if (z > H.min() - .01) and z > H.mean():
        return
    if skip:
        k = skip(s[:, 0], np.full(n, z))
        if k.any():
            keep = ~k
            i = np.where(keep)[0]
            if len(i) < 4:
                return
            # longest run
            r = np.split(i, np.where(np.diff(i) != 1)[0] + 1)
            i = max(r, key=len)
            if len(i) < 3:
                return
            s, Y, Z, f, H = s[i], Y[i], Z[i], f[i], H[i]
    Z = np.minimum(Z, H)
    m = "ST_TurfMossy" if rng.random() < mossy((a + b) / 2, z) * .8 else "ST_TurfCrumb"
    val = rng.uniform(tint[0] * 1.05, 1.0)
    C = np.clip(val * (1 - .6 * f)[..., None] * np.ones(3), 0, 1)
    _surf(g, m, place, s, Y, Z, s, Z, C, 0, rng)


# ------------------------------------------------------------------------------------------------ sods on a roof
def sod_sheet(g, rng, Pg, seed=0, col=.86, mat="LivingTurf", amp=.03):
    """The skin of a turf roof: lumpy, with the lines where the sods were laid still faintly there. -> the moved sheet"""
    nz = st.Noise(500 + seed)
    N = np.zeros_like(Pg)
    N[1:-1, 1:-1] = np.cross(Pg[2:, 1:-1] - Pg[:-2, 1:-1], Pg[1:-1, 2:] - Pg[1:-1, :-2])
    N[0], N[-1], N[:, 0], N[:, -1] = N[1], N[-2], N[:, 1], N[:, -2]
    N = norm(N)
    if N[..., 2].mean() < 0:
        N = -N
    P2 = Pg + N * (amp * nz(Pg, 1.6, 3) + .5 * amp * nz(Pg, 6.0, 2))[..., None]
    du = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P2.mean(1), axis=0), axis=1))])
    dv = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P2, axis=1), axis=-1).mean(0))])
    t = st.tile(mat)
    UV = np.stack(np.broadcast_arrays(du[:, None] / t, dv[None] / t), -1)
    c = col * (.86 + .2 * nz(P2, 1.1, 3))[..., None] * (np.array([.80, .74, .50]) if mat == "LivingTurf" else np.array([1, .98, .92]))
    fl = np.cross(P2[1, 0] - P2[0, 0], P2[0, 1] - P2[0, 0])[2] < 0
    st.sheet(g, mat, P2, UV, np.clip(c, 0, 1), flip=fl)
    return P2, N


def sod_edge(g, rng, E, out, h=.2, seed=0, under=.12, mat="ST_TurfCrumb", col=.88):
    """The cut edge of the roof's sods along a line E (N,3), out (N,2): two or three layers, ragged, tucking under."""
    n = len(E)
    nz = st.Noise(700 + seed)
    v = np.linspace(0, 1, 11)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))])
    S, V = np.meshgrid(L, v, indexing="ij")
    q = np.stack([S * 1.0, V * h * 3, 0 * S], -1)
    lay = (V * 2.6 + .25 * nz(q * [1, 0, 0], .8, 2)) % 1
    y = .045 * np.sin(np.pi * np.clip(V * 1.25, 0, 1)) - .035 * smooth(np.abs(lay - .5), .32, .5) + .034 * nz(q, 2.6, 3) + .018 * (np.abs(nz(q + 5, 7.0, 2)) - .3) - under * smooth(V, .75, 1.0)
    y[:, 0] = 0
    hh = h * (1 + .42 * nz(q * [1, 0, 0], .7, 3))
    P_ = E[:, None] + np.stack([out[:, None, 0] * y, out[:, None, 1] * y, -V * hh], -1)
    t = st.tile(mat)
    st.sheet(g, mat, P_, np.stack([S / t, -V * hh / t], -1), np.clip(col * (1 - .5 * smooth(np.abs(lay - .5), .3, .5))[..., None] * (1 - .35 * V)[..., None] * np.ones(3), 0, 1), out=np.repeat(np.column_stack([out, 0 * out[:, 0]])[:, None], 11, 1))
    return P_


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


def mud(g, rng, c, R, h=.035, seed=0, mat="ST_Trodden", rim=.5, res=.035, stretch=(1, 1), yaw=0, col=1.0):
    """Trodden ground: a low uneven patch whose ragged border dips under the turf."""
    n = max(24, int(2 * R * 1.25 / res))
    x = np.linspace(-1.25, 1.25, n)
    X, Y = np.meshgrid(x, x, indexing="ij")
    nz = st.Noise(900 + seed)
    q = np.stack([X * R * stretch[0], Y * R * stretch[1]], -1)
    d = np.hypot(X, Y) + .22 * nz(q + seed, .9, 4)
    H = h * (1 - smooth(d, .55, 1.0)) - .05 * smooth(d, .85, 1.12) + .016 * nz(q, 2.6, 3) + (.007 + .016 * smooth(d, .5, .9)) * nz(q, 8.0, 3)
    W = q @ np.array([[np.cos(yaw), np.sin(yaw)], [-np.sin(yaw), np.cos(yaw)]]) + np.asarray(c)[:2]
    P_ = np.concatenate([W, H[..., None]], -1)
    t = st.tile(mat)
    st.sheet(g, mat, P_, W / t, col, out=(0, 0, 1))
    e = g.p[mat][-1]                                                            # what is under the grass anyway is left out
    tt = e[4][(e[0][e[4]][:, :, 2].max(1) > -.035) & (d.ravel()[e[4]].min(1) < 1.04)]
    k = np.zeros(len(e[0]), int); k[tt.ravel()] = 1; j = np.where(k)[0]; k[j] = np.arange(len(j))
    g.p[mat][-1] = tuple(x[j] for x in e[:4]) + (k[tt], None)
    a = np.sqrt(rng.random(int(1050 * R * R))) * 1.25; b = rng.random(len(a)) * 6.283                       # the turf closing in on it
    p = np.column_stack([a * np.cos(b), a * np.sin(b)]) * R * np.array(stretch)
    dd = a + .22 * nz(p + seed, .9, 4)
    p = p[(dd > .66) & (dd < 1.06) & (rng.random(len(a)) < smooth(dd, .62, .95))]
    p = p @ np.array([[np.cos(yaw), np.sin(yaw)], [-np.sin(yaw), np.cos(yaw)]]) + np.asarray(c)[:2]
    i = np.repeat(np.arange(len(p)), 7)
    q = np.column_stack([p[i] + rng.normal(0, .022, (len(i), 2)), np.full(len(i), -.005)])
    n = len(q)
    blades(g, rng, q, rng.random(n) * 6.28, .085 * rng.gamma(6, 1 / 6, n), rng.uniform(.0032, .006, n), rng.uniform(.1, 1.0, n), rng.uniform(.4, 1.6, n), np.where(rng.random(n) < .2, rng.choice(DEAD, n), rng.choice(GREEN, n)), 3, tint=.7)
    return None


def bilerp(Pg, u, v):
    """Point of a grid sheet at fractional indices."""
    i, j = np.clip(np.floor(u).astype(int), 0, Pg.shape[0] - 2), np.clip(np.floor(v).astype(int), 0, Pg.shape[1] - 2)
    a, b = (u - i)[..., None], (v - j)[..., None]
    return Pg[i, j] * (1 - a) * (1 - b) + Pg[i + 1, j] * a * (1 - b) + Pg[i + 1, j + 1] * a * b + Pg[i, j + 1] * (1 - a) * b

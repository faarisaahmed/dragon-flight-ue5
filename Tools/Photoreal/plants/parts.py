"""Shared pieces: leaf templates cut from the scans, moss sprigs, small flowers, stems."""
import os
import numpy as np
import plib as P
from plib import Geo, material, norm, ribbons, tubes, vnormals, basis, rot_z

material("pl_grass", trans=.42)
material("pl_heath", trans=.32)
material("pl_leaf", trans=.32, res="4k")
material("pl_thatch", spec=.3)
material("pl_heathfloor", spec=.3)
material("pl_bogfloor", spec=.35)
material("pl_sphagnum", spec=.5)
material("pl_bogwater", res="1k")
material("pl_moss", spec=.3)
material("pl_woolly", spec=.3)
material("pl_bloom", trans=.40)
material("pl_cotton", alpha=True, trans=.45)
from plib import U, diamonds  # noqa: E402,F401
_Z = None


def flat(name, lo=False):
    global _Z
    if _Z is None:
        _Z = np.load(os.path.join(P.CACHE, "plants_leaves.npz"))
    k = "L" if lo else ""
    return _Z[name + "/xy" + k], _Z[name + "/uv" + k], _Z[name + "/tri" + k]


def leafg(name, L=1.0, cup=.25, droop=.25, wave=.03, seed=0, wide=1.0, radial=False, pet=0.0, petr=.018, petu=24, petmat="pl_heath", lo=False):
    """A scanned leaf bent into shape. cup folds it along the midrib (or, radial, into a bowl), droop bends it down to the tip,
    wave ripples the margin; pet = length of a stalk (in leaf lengths) added below it. Stalk end at the origin, leaf along +Y."""
    xy, uv, t = flat(name, lo)
    r = np.random.default_rng(seed)
    x, y = xy[:, 0] * wide, xy[:, 1].astype(float)
    a, b, c = r.random(3) * 6.28
    if radial:
        y = y - (.44 if name.startswith("lobed") else .5)
        q = np.hypot(x, y)
        z = cup * q ** 1.6 + wave * np.sin(5 * np.arctan2(y, x) + a) * q * 2 - droop * np.abs(q) ** 3
    else:
        z = cup * np.abs(x) ** 1.2 - droop * np.maximum(y, 0) ** 2 + wave * (np.sin(9 * y + a) * np.abs(x) * 5 + np.sin(5 * y + b) * .6)
        y = y * (1 - .3 * droop * np.clip(y, 0, 1))
    p = np.column_stack([x, y + pet, z]) * L
    g = Geo()
    w = np.clip(y if not radial else np.hypot(x, y), 0, 1)
    g.add("pl_leaf", p, vnormals(p, t), uv, np.column_stack([.35 + .65 * w, np.full(len(p), .5), np.full(len(p), .5), np.ones(len(p))]), t)
    if pet > 0 and lo:       # a flat stalk of two triangles is enough on a tree
        from plib import strands
        strands(g, petmat, np.array([[[0, 0, 0], [0, pet * L, 0]]], float), petr * 2.6 * L, petu, up=[0, 0, 1.0], bend=.2, width=lambda t: 1 - .3 * t)
    elif pet > 0:
        s = np.linspace(0, 1, 4)
        tubes(g, petmat, np.stack([0 * s, s * pet * L, -.05 * pet * L * np.sin(s * 3.1)], 1)[None], np.linspace(petr * 1.2, petr, 4)[None] * L, sides=4, uspan=U(petu), v0=.2, vscale=.6 / max(pet * L, 1e-6),
              bend=(s * .35)[None], cap=False)
    return g


def moss_sprig(kind=26, seed=0, L=.018, n=22, segs=1, lw=.0016, ll=.004, spread=1.0, tipk=1.0):
    """One upright moss shoot: a stem clothed with tiny leaves, denser at the tip."""
    r = np.random.default_rng(seed)
    g = Geo()
    t = np.linspace(.12, 1, n) ** .8
    lean = r.normal(0, .25, 2)
    root = np.column_stack([lean[0] * t * L, lean[1] * t * L, t * L])
    az = np.arange(n) * 2.4 + r.random(n)
    ribbons(g, "pl_heath", root, az, ll * (.6 + .6 * t) * r.uniform(.8, 1.2, n), np.full(n, lw), .35 + .75 * (1 - t) * spread + r.normal(0, .12, n), .5 * spread, U(np.full(n, kind)), r,
            segs=segs + 1, bends=.3, tint=.35 + .3 * t, ao0=1, up=.0, v=(.15, 1.0), rnd=.3, bend0=.2 * t, width=lambda s: np.clip(1 - s ** 1.5, 0, 1) * np.minimum(1, .7 + s))
    q = g.merged("pl_heath")
    q[3][:, 3] = np.clip(.3 + .7 * q[0][:, 2] / L, 0, 1)
    return g


def petals(mat, strip, n, L, W, tilt, bend, seed=0, z=0.0, segs=2, wid=None, jitter=.12, r0=0.0, v=(0, 1)):
    """A ring of petals (blades) round the origin, opening upwards."""
    r = np.random.default_rng(seed)
    g = Geo()
    az = np.arange(n) * 2 * np.pi / n + r.normal(0, jitter, n)
    root = np.column_stack([np.cos(az) * r0, np.sin(az) * r0, np.full(n, z)])
    ribbons(g, mat, root, az, L * r.uniform(.9, 1.1, n), np.full(n, W), tilt + r.normal(0, jitter, n), bend, U(np.full(n, strip)), r, segs=segs, cols=3, fold=.25,
            width=wid or (lambda s: np.sin(np.clip(s * .92 + .06, 0, 1) * np.pi) ** .6), bends=.2, bend0=.8, ao0=1, up=0, v=v)
    return g


def blob(mat, strip, R, seed=0, z=0.0, nu=7, nv=5, sq=1.0, rough=.12, v=(.05, .95)):
    """A small lumpy ball (berry, bud, flower centre)."""
    r = np.random.default_rng(seed)
    a, b = np.linspace(0, 2 * np.pi, nu + 1), np.linspace(0, np.pi, nv + 1)
    A, B = np.meshgrid(a, b)
    k = 1 + rough * r.normal(size=A.shape); k[:, -1] = k[:, 0]; k[0] = k[0, 0]; k[-1] = k[-1, 0]
    n = np.stack([np.cos(A) * np.sin(B), np.sin(A) * np.sin(B), -np.cos(B)], -1)
    p = n * (R * k)[..., None] * [1, 1, sq] + [0, 0, z]
    u = U(strip)
    uv = np.stack([u[0] + (u[1] - u[0]) * (.1 + .8 * np.abs(2 * A / (2 * np.pi) - 1)), v[0] + (v[1] - v[0]) * B / np.pi], -1)
    i = np.arange((nu + 1) * (nv + 1)).reshape(nv + 1, nu + 1)
    q = [i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]]
    q = [w.ravel() for w in q]
    return Geo().add(mat, p, n, uv, (.8, .5, .5, 1), np.concatenate([np.stack([q[0], q[1], q[2]], 1), np.stack([q[0], q[2], q[3]], 1)]))


def euler(az, tilt, s=1.0):
    """N matrices: +Z tipped by tilt towards heading az, scaled."""
    az, tilt = np.broadcast_arrays(np.asarray(az, float), np.asarray(tilt, float))
    ca, sa, ct, st = np.cos(az), np.sin(az), np.cos(tilt), np.sin(tilt)
    M = np.stack([np.stack([ca * ct, -sa, ca * st], -1), np.stack([sa * ct, ca, sa * st], -1), np.stack([-st, 0 * st, ct], -1)], -2)
    return M * np.broadcast_to(np.asarray(s, float), az.shape)[..., None, None]


def spun(az, tilt, spin, s=1.0):
    """As euler, with a turn about its own axis first."""
    return euler(az, tilt, s) @ rot_z(np.broadcast_to(np.asarray(spin, float), np.shape(az)))


def lay(az, pitch, roll=0.0, s=1.0):
    """Matrices for things that run along +Y and face +Z: heading az, pitch above the horizon."""
    az, pitch, roll = np.broadcast_arrays(np.asarray(az, float), np.asarray(pitch, float), np.asarray(roll, float))
    d = np.stack([np.cos(az) * np.cos(pitch), np.sin(az) * np.cos(pitch), np.sin(pitch)], -1)
    return basis(d, roll=roll) * np.broadcast_to(np.asarray(s, float), az.shape)[..., None, None]


# ---- little herbs of the turf, each a list of templates with the root at the origin -----------------------------------
def rosette(names, n, L, pitch, seed, pet=.6, **k):
    """Leaves on stalks from one root."""
    r = np.random.default_rng(seed)
    g = Geo()
    az = np.arange(n) * 2.4 + r.random() * 6
    for i in range(n):
        g.stamp(leafg(names[i % len(names)], L * r.uniform(.7, 1.15), seed=seed * 50 + i, pet=pet * r.uniform(.6, 1.3), **k), lay(az[i:i + 1], np.array([pitch + r.normal(0, .2)])), np.zeros((1, 3)), bend0=0, phase=r.random(1), tint=.5 + r.normal(0, .1, 1))
    return g


def clover(seed, L=.009, h=.025):
    """One white-clover leaf: a stalk with three round leaflets."""
    r = np.random.default_rng(seed)
    g = Geo()
    s = np.linspace(0, 1, 5)
    a = r.random() * 6.28
    k = r.uniform(.2, .6)
    pth = np.column_stack([np.cos(a) * k * s ** 2, np.sin(a) * k * s ** 2, s]) * h
    tubes(g, "pl_heath", pth[None], np.full((1, 5), .0005), sides=3, uspan=U(30), v0=.3, vscale=8, bend=(s * .5)[None], cap=False)
    for i in range(3):
        g.stamp(leafg("round%d" % r.integers(4), L, cup=.5, droop=.15, seed=seed + i, wide=1.05), lay(np.array([a + i * 2.094]), np.array([.12 + r.normal(0, .15)])), pth[-1:], bend0=.5, bends=.3)
    return g


def tormentil(seed, flower=True, h=.05):
    """Potentilla erecta: weak sprawling stems, 3-5 toothed leaflets, a 4-petalled yellow flower 1 cm across."""
    r = np.random.default_rng(seed)
    g = Geo()
    for j in range(3):
        a = r.random() * 6.28
        s = np.linspace(0, 1, 6)
        q = np.column_stack([np.cos(a) * (.8 * s), np.sin(a) * (.8 * s), s ** .7 * .8 + .02]) * h * r.uniform(.7, 1.2)
        tubes(g, "pl_heath", q[None], np.linspace(.0007, .0004, 6)[None], sides=3, uspan=U(20), v0=.4, vscale=6, bend=(s * .6)[None], cap=False)
        for i in (2, 4):
            g.stamp(leafg("lobed%d" % r.integers(4), .016, cup=.35, droop=.1, seed=seed + i, radial=True), euler(np.array([r.random() * 6]), np.array([.3])), q[i:i + 1], bend0=.5, bends=.2)
        if flower and j < 2:
            f = petals("pl_heath", 22, 4, .0058, .0062, 1.15, .25, seed=seed + j)
            f.join(blob("pl_heath", 22, .0011, seed, z=.0008, nu=5, nv=3, v=(0, .3)))
            g.stamp(f, euler(np.array([a]), np.array([.25])), q[-1:] + [0, 0, .001], bend0=.6, bends=.1)
    return g


def headed(flower, strip, h, rad, seed, lean=.25, sides=4, segs=7, mat="pl_heath", hs=1.0):
    """A stalk with a flower on top."""
    r = np.random.default_rng(seed)
    g = Geo()
    s = np.linspace(0, 1, segs)
    a = r.random() * 6.28
    k = r.normal(lean, .1)
    q = np.column_stack([np.cos(a) * k * s ** 1.7, np.sin(a) * k * s ** 1.7, s * (1 - .3 * k * k)]) * h
    tubes(g, mat, q[None], np.linspace(rad, rad * .75, segs)[None], sides=sides, uspan=U(strip), v0=0, vscale=1 / h, bend=(s ** 1.5)[None], cap=False, phase=r.random())
    g.stamp(flower, euler(np.array([a]), np.array([k * 1.2]), hs), q[-1:], bend0=1, bends=0)
    return g


def buttercup(seed, h=.16):
    return headed(leafg("yellow%d" % (seed % 3), .020, cup=.9, droop=.0, seed=seed, radial=True), 30, h, .0008, seed)


def daisy(seed, h=.05):
    return headed(leafg("daisy%d" % (seed % 3), .021, cup=.18, droop=.0, seed=seed, radial=True), 20, h, .0008, seed)


# ---- second round: leaves cut again from the same scans as clean strips (left edge, midrib, right edge) ----------------
_O = {}


def scan_outline(name, n=90):
    """Of a scanned leaf: rows t 0..1 with left and right edge x, and the affine map xy -> uv."""
    if name not in _O:
        xy, uv, t = flat(name)
        xy = xy.astype(float)
        M = np.linalg.lstsq(np.column_stack([xy, np.ones(len(xy))]), uv.astype(float), rcond=None)[0]
        e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
        a, b = xy[e[:, 0]], xy[e[:, 1]]
        ys = np.linspace(xy[:, 1].min() + 1e-3, xy[:, 1].max() - 1e-3, n)
        L, R = np.zeros(n), np.zeros(n)
        for i, y in enumerate(ys):
            m = (np.minimum(a[:, 1], b[:, 1]) <= y) & (np.maximum(a[:, 1], b[:, 1]) >= y) & (np.abs(a[:, 1] - b[:, 1]) > 1e-9)
            x = a[m, 0] + (b[m, 0] - a[m, 0]) * (y - a[m, 1]) / (b[m, 1] - a[m, 1])
            L[i], R[i] = (x.min(), x.max()) if len(x) else (0, 0)
        _O[name] = ((ys - ys[0]) / (ys[-1] - ys[0]), ys, L, R, M)
    return _O[name]


def leafm(name, rows=(.0, .16, .38, .62, .83, 1.0), teeth=0, tooth=.16, L=1.0, wide=1.0, cup=.25, droop=.25, wave=.02, twist=0.0, seed=0, pet=0.0, petr=.012, petmat="pl_bloom", petu=29, base=.0, shrink=.97):
    """A scanned leaf as a strip: one soft fold along the midrib, smooth normals, the margin sawn into `teeth` sharp teeth a side.
    rows: where the cross-rows lie. +Y along the leaf, +Z its face, stalk end at the origin. About 4 triangles a row, 3 more a tooth."""
    r = np.random.default_rng(seed)
    t, ys, xl, xr, M = scan_outline(name)
    from scipy.ndimage import gaussian_filter1d as gf
    sl, sr = gf(xl, 2.5), gf(xr, 2.5)
    mid = lambda q: np.interp(q, t, gf((xl + xr) / 2, 9))  # noqa: E731
    y0, yl = ys[0], ys[-1] - ys[0]
    if teeth:
        rows = np.linspace(.03, .97, teeth + 1)
    rows = np.asarray(rows, float)
    n = len(rows)
    pts, tri = [], []

    def add(x, q):
        pts.append((x, q)); return len(pts) - 1
    mi = [add(mid(q), q) for q in rows]
    if teeth:
        root, tip = add(mid(0), 0.0), add(mid(1), 1.0)
        for s, o in ((-1, sl), (1, sr)):
            wd = lambda q: (np.interp(q, t, o) - mid(q)) * shrink  # noqa: E731
            nt = [add(mid(q) + wd(q) * (1 - tooth * (1.0 if 0 < i < n - 1 else .4)), q) for i, q in enumerate(rows)]
            tp = [add(mid(q) + wd(q) * 1.02, q + (rows[1] - rows[0]) * .12) for q in (rows[:-1] + rows[1:]) / 2 + (rows[1] - rows[0]) * .22]
            f = (lambda a, b, c: tri.append((a, b, c))) if s > 0 else (lambda a, b, c: tri.append((a, c, b)))
            f(root, nt[0], mi[0]); f(mi[-1], nt[-1], tip)
            for i in range(n - 1):
                f(mi[i], nt[i], tp[i]); f(mi[i], tp[i], mi[i + 1]); f(mi[i + 1], tp[i], nt[i + 1])
    else:
        L_, R_ = [None] * n, [None] * n
        for i, q in enumerate(rows):
            if 0 < i < n - 1:
                j = 1 + .05 * (-1) ** i
                L_[i], R_[i] = add(mid(q) + (np.interp(q, t, sl) - mid(q)) * shrink * j, q), add(mid(q) + (np.interp(q, t, sr) - mid(q)) * shrink * (2 - j), q)
        for i in range(n - 1):
            a, b = mi[i], mi[i + 1]
            for s, E_ in ((-1, L_), (1, R_)):
                u, w = E_[i], E_[i + 1]
                f = (lambda p, q, c: tri.append((p, q, c))) if s > 0 else (lambda p, q, c: tri.append((p, c, q)))
                if u is None:
                    f(a, w, b)
                elif w is None:
                    f(a, u, b)
                else:
                    f(a, u, w); f(a, w, b)
    p2, tri = np.array(pts), np.array(tri)
    x0, tt = p2[:, 0], p2[:, 1]
    yy = y0 + tt * yl
    uv = np.column_stack([x0, yy, np.ones(len(p2))]) @ M
    m0 = mid(0)
    x, y = (x0 - m0) * wide, tt * 1.0
    dx = np.abs(x0 - mid(tt)) * wide
    a, b = r.random(2) * 6.28
    z = cup * dx - droop * y ** 2 + wave * (np.sin(8 * y + a) * dx * 4 + np.sin(4 * y + b) * .5 * y)
    tw = twist * y
    X, Z = x * np.cos(tw) - (z + droop * y ** 2) * np.sin(tw), -droop * y ** 2 + (z + droop * y ** 2) * np.cos(tw) + x * np.sin(tw)
    p = np.column_stack([X, y * (1 - .3 * droop * y) + pet, Z]) * L
    g = Geo()
    g.add("pl_leaf", p, vnormals(p, tri), uv, np.column_stack([.35 + .65 * y, np.full(len(p), .5), np.full(len(p), .5), np.ones(len(p))]), tri)
    if pet > 0:
        from plib import strands
        s = np.linspace(0, 1, 3)
        strands(g, petmat, np.stack([0 * s, s * pet * L, -.06 * pet * L * np.sin(s * 3.1)], 1)[None], petr * 2.2 * L, petu, up=[0, 0, 1.0], bend=.2, width=lambda q: 1 - .25 * q)
    return g


def round_leaf(L=1.0, seed=0, notch=.55, cren=0, amp=.03, cup=.2, wave=.05, na=14, name="lobed0", c=(0.0, .415), rs=.385, pet=0.0, petr=.03, petu=29, droop=.0, long=1.0):
    """A kidney- or heart-shaped leaf on a stalk that joins it in the notch; veins fan from there. cren rounded teeth. Leaf blade radius about L/2."""
    r = np.random.default_rng(seed)
    t, ys, xl, xr, M = scan_outline(name)
    if cren:
        na = cren * 2
    th = np.linspace(-1, 1, na + 1) * (np.pi - .10)
    k = np.abs(th) / np.pi
    rad = .5 * (1 + .10 * np.cos(th) * (long - .6) + .06 * np.cos(2 * th)) * (1 - notch * P.smooth(k, .80, 1.0) * .55)
    rad = rad * (1 + (amp * np.cos(np.arange(na + 1) * np.pi) if cren else 0) + r.normal(0, .015, na + 1))
    ph = r.random(3) * 6.28
    rings = []
    for f in (.5, 1.0):
        x, y = np.sin(th) * rad * f, np.cos(th) * rad * f
        q = np.hypot(x, y)
        z = cup * q ** 1.7 * 1.6 + wave * np.sin(3 * th + ph[0]) * q ** 2 * 3 + wave * .6 * np.sin(5 * th + ph[1]) * q ** 2 * 3 - droop * np.maximum(y, 0) ** 2 * 2
        rings.append(np.column_stack([x, y, z]))
    p = np.vstack([[[0, 0, 0]], rings[0], rings[1]])
    n = na + 1
    i = np.arange(na)
    tri = np.vstack([np.column_stack([0 * i, 2 + i, 1 + i]), np.column_stack([1 + i, 2 + i, 2 + n + i]), np.column_stack([1 + i, 2 + n + i, 1 + n + i])])
    sc = rs / .5
    uv = np.column_stack([p[:, 0] * sc + c[0], p[:, 1] * sc + c[1], np.ones(len(p))]) @ M
    p = p + [0, pet, 0]
    p = p * L
    g = Geo()
    q = np.clip(np.hypot(p[:, 0], p[:, 1] - pet * L) / L * 2, 0, 1)
    g.add("pl_leaf", p, vnormals(p, tri), uv, np.column_stack([.5 + .5 * q, np.full(len(p), .5), np.full(len(p), .5), .75 + .25 * q]), tri)
    if pet > 0:
        s = np.linspace(0, 1, 5)
        tubes(g, "pl_bloom", np.stack([0 * s, s * pet * L, -.06 * pet * L * np.sin(s * 3.1)], 1)[None], np.linspace(petr * 1.3, petr, 5)[None] * L, sides=4, uspan=U(petu), v0=.2, vscale=.6 / (pet * L), bend=(s * .5)[None], cap=False)
    return g


def corolla(g, c, ax, S, strip, n=5, prof=((0, .10), (.5, .30), (.9, .34), (1, .16)), a0=.5, a1=1.2, curl=0.0, cols=2, fold=.12, spin=0.0, bend0=.8, tint=.5, phase=.5, ao0=.5, mat="pl_bloom", rng=None, jit=0.0, notch=0.0):
    """N flowers of n petals each; notch: how far the middle of the end is cut back (needs cols=3). A petal starts at angle a0 from the axis ax, opens to a1; prof = (place along it, half width), both in petal lengths S."""
    N = len(c)
    f = lambda a: np.broadcast_to(np.asarray(a, float), (N,))  # noqa: E731
    B = basis(ax)
    A_, B_ = B[..., 0], B[..., 2]
    S, a0, a1, sp = f(S), f(a0), f(a1), f(spin)
    t = np.array([q[0] for q in prof]); w = np.array([q[1] for q in prof])
    R = len(t)
    for k in range(n):
        th = k * 2 * np.pi / n + sp + (rng.normal(0, jit, N) if rng is not None else 0)
        rd = A_ * np.cos(th)[:, None] + B_ * np.sin(th)[:, None]
        tn = np.cross(ax, rd)
        q = [c + rd * (S * .04)[:, None]]
        ns = []
        for j in range(R):
            an = a0 + (a1 - a0) * (t[j] ** .8) + curl * t[j] ** 3
            d = ax * np.cos(an)[:, None] + rd * np.sin(an)[:, None]
            if j:
                q.append(q[-1] + d * (S * (t[j] - t[j - 1]))[:, None])
            ns.append(ax * np.sin(an)[:, None] - rd * np.cos(an)[:, None])
        q, ns = np.stack(q, 1), np.stack(ns, 1)
        of = [-1, 1] if cols == 2 else [-1, 0, 1]
        Pp = np.stack([q + tn[:, None] * (S[:, None] * w[None] * o)[..., None] + ns * (S[:, None] * w[None] * fold * (abs(o) if cols == 3 else 0))[..., None] for o in of], 2)
        if notch and cols == 3:
            Pp[:, -1, 1] += (Pp[:, -2, 1] - Pp[:, -1, 1]) * notch
        Nn = np.stack([norm(ns - tn[:, None] * o * .45) for o in of], 2)
        u = U(f(strip))
        uv = np.stack([np.stack([np.broadcast_to(u.mean(1)[:, None] + (u[:, 1:] - u[:, :1]) / 2 * o * .94, (N, R)), np.broadcast_to(t[None], (N, R))], -1) for o in of], 2)
        col = np.stack(np.broadcast_arrays(f(bend0)[:, None], f(phase)[:, None], f(tint)[:, None], ao0 + (1 - ao0) * t[None]), -1)
        col = np.repeat(col[:, :, None], cols, 2)
        i = np.arange(R * cols).reshape(R, cols)
        a, b, e, h = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
        tr = np.concatenate([np.stack([a, e, b], 1), np.stack([a, h, e], 1)])
        g.add(mat, Pp, Nn, uv, col.reshape(-1, 4), (tr[None] + (np.arange(N) * R * cols)[:, None, None]).reshape(-1, 3))


# ---- round two: broad leaves drawn to the species' own outline, coloured by the scan (whose picture is bled past its edge) ------------------
SHAPE = {     # half width along the leaf, as a share of its length: (t, w)
    "birch": ((0, 0), (.035, .13), (.10, .25), (.20, .345), (.32, .385), (.46, .345), (.62, .245), (.78, .135), (.90, .055), (1, 0)),       # downy birch: broad, rounded base, widest below the middle
    "rowan": ((0, 0), (.05, .085), (.16, .125), (.34, .148), (.55, .150), (.74, .118), (.88, .066), (1, 0)),                                  # a rowan leaflet: strap with round base and short point
    "willow": ((0, 0), (.07, .13), (.20, .225), (.38, .285), (.55, .295), (.72, .245), (.86, .150), (.95, .07), (1, 0)),                      # downy willow: oval
    "round": ((0, .06), (.05, .24), (.15, .38), (.32, .485), (.52, .505), (.72, .43), (.87, .275), (.96, .12), (1, .03))}                    # least willow: round, notched tip


def broad(name, shape, teeth=3, L=1.0, deep=.085, fold=.22, droop=.25, curl=.10, twist=0.0, wave=.03, seed=0, pet=.28, wide=1.0, petw=.022, petmat="pl_bloom", petu=29, mid=2, smooth_edge=0):
    """One leaf of 4 * teeth + 2 * mid + 4 triangles (plus its stalk): a midrib of mid + 1 pieces, a rim that steps out to a tooth and back `teeth` times a side.
    fold: V along the midrib; droop: the tip hangs; curl: the margin rolls down; +Y along the leaf, +Z its face, foot of the stalk at the origin.
    smooth_edge > 0: that many plain rim points a side instead of teeth."""
    r = np.random.default_rng(seed)
    t0, ys, xl, xr, M = scan_outline(name)
    sh = np.array(SHAPE[shape])
    w = lambda t: np.interp(t, sh[:, 0], sh[:, 1]) * wide  # noqa: E731
    sx = np.percentile(xr - xl, 92) / 2 / (sh[:, 1].max() * wide)            # my width onto the scan's
    if smooth_edge:
        ts = .5 - .5 * np.cos(np.linspace(0, np.pi, smooth_edge + 2))[1:-1]
        rim = [(t, w(t)) for t in ts]
    else:
        rim = [(.045, w(.045))]
        e = np.linspace(.16, .985, teeth + 1)
        for a, b in zip(e[:-1], e[1:]):
            tt = a + (b - a) * .52
            rim += [(a + (b - a) * .05, w(a + (b - a) * .05) * (1 - deep * 1.1)), (tt + .035, w(tt) * (1 + deep * .7) + .008)]
        rim.append((.94, w(.94) * .75))
    mt = np.linspace(0, 1, mid + 2)
    pts, tri = [(0.0, t) for t in mt], []
    for s in (-1, 1):
        jit = 1 + r.normal(0, .035, len(rim))
        first = len(pts)
        pts += [(s * x * j, t + r.normal(0, .008)) for (t, x), j in zip(rim, jit)]
        ring = [0] + list(range(first, len(pts))) + [mid + 1]
        rt = [0] + [t for t, _ in rim] + [1]
        i = j = 0          # zip the midrib and the rim together
        while i < mid + 1 or j < len(ring) - 1:
            adv = j < len(ring) - 1 and (i == mid + 1 or rt[j + 1] <= mt[i + 1] + .02)
            q = (i, ring[j + 1], ring[j]) if adv else (i, i + 1, ring[j])
            if adv:
                j += 1
            else:
                i += 1
            if len(set(q)) == 3:
                tri.append(q if s < 0 else (q[0], q[2], q[1]))
    p2, tri = np.array(pts), np.array(tri)
    x, y = p2[:, 0], p2[:, 1]
    m0 = np.interp(np.clip(y, 0, 1), t0, (xl + xr) / 2)
    uv = np.column_stack([m0 + x * sx, ys[0] + (ys[-1] - ys[0]) * (.02 + .96 * np.clip(y, 0, 1)), np.ones(len(y))]) @ M
    dx = np.abs(x) / sh[:, 1].max()
    a, b = r.random(2) * 6.28
    z = fold * np.abs(x) - curl * dx ** 2 * .22 + wave * np.sin(7 * y + a + 2 * np.sign(x)) * dx
    tw = twist * y
    X, Z = x * np.cos(tw) - z * np.sin(tw), z * np.cos(tw) + x * np.sin(tw) - droop * y ** 2 + .04 * np.sin(5 * y + b)
    P3 = np.column_stack([X, y * (1 - .28 * droop * y) + pet, Z]) * L
    n = vnormals(P3, tri)
    if (n[:, 2].mean()) < 0:
        tri = tri[:, ::-1]; n = -n
    g = Geo()
    g.add("pl_leaf", P3, n, uv, np.column_stack([.35 + .65 * np.clip(y, 0, 1), np.full(len(y), .5), np.full(len(y), .5), np.ones(len(y))]), tri)
    if pet > 0:
        from plib import strands
        s = np.linspace(0, 1, 2)
        strands(g, petmat, np.stack([0 * s, s * pet * L, 0 * s], 1)[None], petw * L * 2, petu, up=[0, 0, 1.0], bend=.2, width=lambda q: 1 - .25 * q)
    return g

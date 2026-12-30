"""Stones that were broken, not blown: a library of fractured field stones, and a waller that picks and sets them.

library()        shapes cut by fracture planes, chipped, bedded and weathered; thinned to a few levels of detail. Kept in _cache/stone_turf.
Face             packs a wall face the way a dry-stone waller does: always the lowest spot, try many stones, take the one that sits best on
                 what lies below; then pins small stones into the holes that are left.
"""
import os
import sys

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

import st
from st import Noise, norm, smooth, vnormals

V = os.path.join(st.PR, "_cache", "cliffs_lib", "venv", "lib", "python3.10", "site-packages")   # fast_simplification (pip), if not installed
sys.path.append(V)
PROF = 48           # samples of a silhouette
LOD = (2000, 820, 380, 130)


def icosphere(sub):
    t = (1 + 5 ** .5) / 2
    v = np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)], float)
    f = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6),
                  (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)])
    v = norm(v)
    for _ in range(sub):
        e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
        k = np.sort(e, 1)
        u, inv = np.unique(k, axis=0, return_inverse=True)
        inv = inv.reshape(-1)
        m = norm(v[u[:, 0]] + v[u[:, 1]]) if False else norm((v[u[:, 0]] + v[u[:, 1]]) / 2)
        n, nf = len(v), len(f)
        a, b, c = n + inv[:nf], n + inv[nf:2 * nf], n + inv[2 * nf:]
        f = np.concatenate([np.stack([f[:, 0], a, c], 1), np.stack([f[:, 1], b, a], 1), np.stack([f[:, 2], c, b], 1), np.stack([a, b, c], 1)])
        v = np.vstack([v, m])
    return v, f


ICO = None
KINDS = dict(block=.40, slab=.24, wedge=.20, field=.16)


def shape(seed, kind):
    """One stone, width (x) 1, y depth, z height; high resolution. -> P, F, half sizes"""
    global ICO
    if ICO is None:
        ICO = icosphere(5)
    D, T = ICO
    r = np.random.default_rng(90000 + seed)
    N = Noise(seed)
    h = dict(block=r.uniform(.48, .80), slab=r.uniform(.20, .38), wedge=r.uniform(.40, .75), field=r.uniform(.52, .85))[kind]
    dep = r.uniform(.75, 1.1)
    sz = np.array([1.0, dep, h]) / 2
    pn, pd = [], []
    jit = dict(block=.13, slab=.10, wedge=.30, field=.40)[kind]
    for ax in range(3):
        for s in (-1, 1):
            for k in range(1 if kind in ("block", "slab") or ax == 2 else 2):
                n = r.normal(0, jit * (.6 if ax == 2 and kind != "field" else 1), 3)
                n[ax] = s
                pn.append(norm(n)); pd.append(r.uniform(.86, 1.0) * (1 if k == 0 else 1.02))
    # planes live in the space where the stone is a cube, so that a slab gets a slab's facets
    pn, pd = np.array(pn), np.array(pd)
    U = norm(D * sz) / sz
    U = D * 1.0

    def rad(pn, pd, p):
        q = np.maximum(U @ pn.T, 0) / pd
        return 1 / np.maximum((q ** p).sum(1), 1e-12) ** (1 / p)
    pw = dict(block=r.uniform(16, 44), slab=r.uniform(16, 40), wedge=r.uniform(14, 40), field=r.uniform(6, 13))[kind]
    R = rad(pn, pd, pw)
    # broken corners and edges: planes that cut just below the surface
    nc = dict(block=9, slab=8, wedge=9, field=5)[kind]
    P0 = U * R[:, None]
    for _ in range(nc):
        n = r.normal(size=3)
        if r.random() < .6:                       # an edge rather than a corner
            n[r.integers(3)] *= .15
        n = norm(n)
        d = (P0 @ n).max() * r.uniform(.80, .965)
        pn, pd = np.vstack([pn, n]), np.append(pd, d)
    R = rad(pn, pd, pw * 1.15)
    P = U * R[:, None] * sz
    # weathering: slow swells, scalloped fracture, beds
    nrm = vnormals(P, T)
    w = .030 * N(P, 2.2, 2) + .017 * N(P + 3, 6.0, 3)
    w -= .024 * smooth(N(P + 9, 3.3, 2), .12, .8)                                         # shallow spalls
    rid = 1 - np.abs(N(P + 21, 5.0, 3))
    w -= .012 * smooth(rid, .82, 1.0)                                                      # cracks
    if kind != "field":
        a = r.uniform(.25, 1.0) if kind == "slab" else r.uniform(0, .7)                    # bedding: thin ledges along z
        z = P[:, 2] + .035 * N(P * [1, 1, .4], 2.0, 2)
        f = r.uniform(11, 22)
        saw = np.abs(((z * f) % 1) - .5) * 2
        side = 1 - np.abs(nrm[:, 2])
        w -= a * .016 * smooth(saw, .55, .95) * side * (.4 + .6 * smooth(N(P * [1, 1, 4] + 40, 2.5, 2), -.3, .4))
    w += .0035 * N(P + 60, 22.0, 2)
    P = P + nrm * w[:, None]
    lo, hi = P.min(0), P.max(0)
    P = (P - (lo + hi) / 2) / (hi[0] - lo[0])
    return P, T


def unfold(p, t, n, it=14):
    """The simplifier leaves a few triangles folded over (a hole where back faces are not drawn): relax the points round them flat."""
    p = p.astype(float)
    for _ in range(it):
        f = norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) + 1e-15)
        b = (f * norm(n[t].mean(1))).sum(1) < .35
        if not b.any():
            break
        v = np.zeros(len(p), bool); v[t[b].ravel()] = True
        s, c = np.zeros_like(p), np.zeros(len(p))
        for i, j in ((0, 1), (1, 2), (2, 0), (1, 0), (2, 1), (0, 2)):
            np.add.at(s, t[:, i], p[t[:, j]]); np.add.at(c, t[:, i], 1)
        p[v] = p[v] * .4 + (s / np.maximum(c, 1)[:, None])[v] * .6
    return p.astype("f4")


def library(n=360):
    f = os.path.join(st.CACHE, f"stones_{n}_v6.npz")
    if not os.path.exists(f) and os.path.exists(f.replace("_v6", "_v5")):       # v5 + unfold
        d = np.load(f.replace("_v6", "_v5"))
        out = {k: d[k] for k in d.files}
        for i in range(n):
            for l in range(len(LOD)):
                t = out[f"t{i}_{l}"]
                p = unfold(out[f"p{i}_{l}"], t, out[f"n{i}_{l}"].astype(float))
                out[f"p{i}_{l}"], out[f"n{i}_{l}"] = p, norm(.5 * out[f"n{i}_{l}"] + .5 * vnormals(p.astype(float), t)).astype("f4")
        np.savez(f, **out)
    if not os.path.exists(f):
        import fast_simplification as fs
        ks = list(KINDS)
        out = {}
        r = np.random.default_rng(5)
        for i in range(n):
            kd = r.choice(ks, p=[KINDS[k] for k in ks])
            P, T = shape(i, kd)
            nr = vnormals(P, T)
            tr = cKDTree(P)
            for l, k in enumerate(LOD):
                p, t = fs.simplify(P.astype("f4"), T.astype("i4"), target_count=k, agg=4)
                j = tr.query(p)[1]
                out[f"p{i}_{l}"], out[f"t{i}_{l}"] = p.astype("f4"), t.astype("i4")
                p = unfold(p, t, nr[j].astype(float))
                m = norm(.65 * nr[j] + .35 * vnormals(p.astype(float), t))
                out[f"n{i}_{l}"] = m.astype("f4")
            # silhouettes seen from the front (x, z)
            b = np.clip(((P[:, 0] + .5) * PROF).astype(int), 0, PROF - 1)
            top, bot = np.full(PROF, -9.), np.full(PROF, 9.)
            np.maximum.at(top, b, P[:, 2]); np.minimum.at(bot, b, P[:, 2])
            out[f"top{i}"], out[f"bot{i}"] = top, bot
            out[f"k{i}"] = np.array(ks.index(kd))
            if i % 40 == 0:
                print("stone", i, kd, flush=True)
        np.savez(f, **out)
    d = np.load(f)
    return {k: d[k] for k in d.files}


LIB = None


def lib():
    global LIB
    if LIB is None:
        LIB = library(int(os.environ.get("ST_LIB", 360)))
        LIB["n0"] = n0 = sum(1 for k in LIB if k.startswith("top"))
        r = np.random.default_rng(17)                    # stones also lie askew: copies turned in the plane of the wall
        j = n0
        for i in range(n0):
            if int(LIB[f"k{i}"]) == 3 or r.random() < .25:
                continue
            a = r.choice([-1, 1]) * r.uniform(.10, .42)
            c, s_ = np.cos(a), np.sin(a)
            Q = np.array([[c, 0, -s_], [0, 1, 0], [s_, 0, c]])
            q0 = LIB[f"p{i}_0"].astype(float) @ Q.T
            lo, hi = q0.min(0), q0.max(0)
            sc, mid = 1 / (hi[0] - lo[0]), (lo + hi) / 2
            for l in range(len(LOD)):
                LIB[f"p{j}_{l}"] = ((LIB[f"p{i}_{l}"] @ Q.T - mid) * sc).astype("f4")
                LIB[f"n{j}_{l}"], LIB[f"t{j}_{l}"] = (LIB[f"n{i}_{l}"] @ Q.T).astype("f4"), LIB[f"t{i}_{l}"]
            q = LIB[f"p{j}_0"]
            e = np.linspace(-.5, .5, PROF + 1)
            top, bot = np.full(PROF, np.nan), np.full(PROF, np.nan)
            o = np.argsort(q[:, 0]); b = np.clip(np.searchsorted(e, q[:, 0]) - 1, 0, PROF - 1)
            for k in range(PROF):
                m = b == k
                if m.any():
                    top[k], bot[k] = q[m, 2].max(), q[m, 2].min()
            x = np.arange(PROF); ok = np.isfinite(top)
            LIB[f"top{j}"], LIB[f"bot{j}"], LIB[f"k{j}"] = np.interp(x, x[ok], top[ok]), np.interp(x, x[ok], bot[ok]), np.array(2)
            j += 1
        LIB["n"] = j
        LIB["TOP"] = np.stack([LIB[f"top{i}"] for i in range(LIB["n"])])
        LIB["BOT"] = np.stack([LIB[f"bot{i}"] for i in range(LIB["n"])])
        LIB["H"] = LIB["TOP"].max(1) - LIB["BOT"].min(1)
        LIB["K"] = np.array([int(LIB[f"k{i}"]) for i in range(LIB["n"])])
    return LIB


class Mix:
    """One local rock for a whole building. main: (plain set, the same rock under crust lichen). Which stones carry lichen is decided by a
    field in the world (weather side, upper courses, broad patches), not stone by stone; a few odd stones of another rock turn up."""

    def __init__(self, main=("ST_Gneiss", "ST_GneissCrust"), odd=None, lo=.86, hi=1.0, warm=.022, crust=.5, side=(-.5, .85), top=2.0, seed=0, odds=.07):
        self.main, self.odd, self.lo, self.hi, self.warm = main, odd or [], lo, hi, warm
        self.cr, self.side, self.top, self.odds = crust, norm(np.array(side, float)), top, odds
        self.nz = Noise(5000 + seed)

    def field(self, P):
        P = np.atleast_2d(P)
        d = P[:, :2] @ self.side / (3 + np.linalg.norm(P[:, :2], axis=1))
        return self.cr + .62 * self.nz(P, .42, 3) + .35 * d + .30 * (np.clip(P[:, 2] / self.top, 0, 1) - .5)

    def pick(self, rng, c=(0, 0, 0)):
        c = np.asarray(c, float)
        v = rng.uniform(self.lo, self.hi)
        if rng.random() < .10:
            v *= rng.uniform(.68, .9)                                # the odd dark one
        k = rng.normal(0, self.warm) + (rng.random() < .07) * rng.uniform(.03, .10)
        v *= 1 + .07 * float(self.nz(c[None] + 40, .5, 2)[0])
        if self.odd and rng.random() < self.odds:
            m = self.odd[int(rng.integers(len(self.odd)))]
        else:
            m = self.main[1] if float(self.field(c)[0]) + rng.normal(0, .10) > .5 else self.main[0]
        return m, np.clip(v * np.array([1 + k, 1 + .15 * k, 1 - k]), .05, 1)


GN, BA = ("ST_Gneiss", "ST_GneissCrust"), ("ST_Basalt", "ST_BasaltCrust")
ROCK = Mix(GN, ["ST_Basalt"], odds=.035)
BASALT = Mix(BA, ["ST_Gneiss"], odds=.05)


def put(g, i, lod, S, M, C, rng, mix=None, mat=None, shade=None, mirror=1, deform=None, world=None, cull=None):
    """Sets library stone i, scaled by S (x, y, z sizes relative to a stone 1 wide), turned by M, at C. Texture stays in the stone's own space."""
    mix = mix or ROCK
    L = lib()
    p, t, n = L[f"p{i}_{lod}"].astype(float), L[f"t{i}_{lod}"], L[f"n{i}_{lod}"].astype(float)
    S = np.asarray(S, float) * [mirror, 1, 1]
    if (np.prod(S) < 0) != (world is not None):          # a wall face (s, out, up) is a left-handed frame
        t = t[:, ::-1]
    p = p * S
    n = norm(n / S)
    if deform is not None:
        p = deform(p)
    if cull:                                             # what lies behind the earth core is never seen
        t = t[(p[t][:, :, 1].max(1) > p[:, 1].max() - cull)]
        if not len(t):
            return p[:0]
        k = np.zeros(len(p), int); k[t.ravel()] = 1
        j = np.where(k)[0]; k[j] = np.arange(len(j)); p, n, t = p[j], n[j], k[t]
    if world is not None:
        P, Nn = world(p, n)
    else:
        M = np.asarray(M, float)
        P, Nn = p @ M.T + C, n @ M.T
    p, n, t, side, vi = st.split_box(p, n, t, idx=True)
    P, Nn = P[vi], Nn[vi]
    m, c = mat if mat else mix.pick(rng, P.mean(0))
    tl = st.tile(m)
    o = rng.random(2)
    q = p @ st.rotz(rng.uniform(-.3, .3)).T
    u = np.where(side == 0, q[:, 1], q[:, 0])
    v = np.where(side == 2, q[:, 1], q[:, 2])
    a = rng.normal(0, .16) + (rng.random() < .10) * np.pi / 2     # beds lie along the stone
    u, v = u * np.cos(a) - v * np.sin(a), u * np.sin(a) + v * np.cos(a)
    uv = np.stack([u * rng.choice([-1, 1]) / tl + o[0], v * rng.choice([-1, 1]) / tl + o[1]], 1)
    c = np.repeat(np.asarray(c, float)[None], len(p), 0)
    if shade is not None:
        s_ = np.asarray(shade(p, P))
        c = c * (s_[:, None] if s_.ndim == 1 else s_)
    g.add(m, P, t, uv, c, Nn)
    return P


def lod_for(w, boost=0):
    k = 0 if w > .62 else 1 if w > .30 else 2 if w > .14 else 3
    return int(np.clip(k + boost, 0, 3))


def coarse():
    """a fifth level (about 44 triangles: the hull of 24 outermost points) for what is only ever seen from far off"""
    from scipy.spatial import ConvexHull
    L = lib()
    if "p0_4" not in L:
        k = np.arange(24) + .5
        a = k * 2.39996
        z = 1 - 2 * k / 24
        D = np.stack([np.cos(a) * np.sqrt(1 - z * z), np.sin(a) * np.sqrt(1 - z * z), z], 1)
        for i in range(L["n"]):
            q = L[f"p{i}_3"].astype(float)
            p = q[np.unique((q @ D.T / (np.abs(q @ D.T).max(0) + 1e-9)).argmax(0))]
            t = ConvexHull(p).simplices
            c = p.mean(0)
            n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
            f = (n * (p[t[:, 0]] - c)).sum(1) < 0
            t = np.where(f[:, None], t[:, ::-1], t)
            u = np.unique(t); m = np.zeros(len(p), int); m[u] = np.arange(len(u)); p, t = p[u], m[t]
            L[f"p{i}_4"], L[f"t{i}_4"], L[f"n{i}_4"] = p.astype("f4"), t.astype("i4"), vnormals(p, t).astype("f4")


def upright(rng, w=.18, d=.15):
    """A long stone set on end, made for it: x is its height (1), y its width, z its thickness; split faces, a slanting broken top. -> library index"""
    L = lib()
    seed = int(rng.integers(1e6))
    N = Noise(seed)
    sz = np.array([1.0, w, d]) / 2
    pn, pd = [], []
    for ax in (1, 2):
        for s in (-1, 1):
            n = rng.normal(0, .07, 3); n[ax] = s
            pn.append(norm(n)); pd.append(rng.uniform(.86, 1.0))
    a = rng.choice([-1, 1]) * rng.uniform(.10, .24)
    pn += [norm(np.array([-1, 0, 0.])), norm(np.array([1, a, rng.normal(0, .12)])), norm(np.array([1, -a * 1.1, rng.normal(0, .16)]))]
    pd += [1.0, .93, .95]
    for _ in range(5):                                                                    # chipped arrises
        n = rng.normal(size=3) * [.35, 1, 1]
        n = norm(n); pn.append(n); pd.append(np.abs(n).sum() * rng.uniform(.80, .92))
    i = len(L["H"])
    for l, k in enumerate((6, 5, 4, 3)):
        D, T = icosphere(k)
        D = norm(D * np.array([.45, 1, 1]))                               # more rings along the length
        q = np.maximum(D @ np.array(pn).T, 0) / np.array(pd)
        P = D / np.maximum((q ** 26).sum(1), 1e-12)[:, None] ** (1 / 26) * sz
        nr = vnormals(P, T)
        P = P + nr * (.016 * N(P * [1, 1.6, 1.6], 3.0, 3) + .007 * N(P + 5, 11.0, 3) - .010 * smooth(N(P * [.6, 1, 1] + 9, 7.0, 2), .15, .6) + .0016 * N(P + 60, 40.0, 2))[:, None]
        if l == 0:
            lo, hi = P.min(0), P.max(0)
        P = (P - (lo + hi) / 2) / (hi[0] - lo[0])
        L[f"p{i}_{l}"], L[f"t{i}_{l}"], L[f"n{i}_{l}"] = P.astype("f4"), T.astype("i4"), vnormals(P, T).astype("f4")
        if l == 0:
            H_ = np.ptp(P[:, 2])
    L["H"], L["K"] = np.append(L["H"], H_), np.append(L["K"], 9)
    return i


def loose(g, xy, w, rng, mix=None, z=0.0, sink=.18, flat=None, yaw=None, lod=None, mat=None, kinds=None, top=None):
    """A stone lying on the ground, on its broad side. top: height its upper side must reach (it carries something)."""
    L = lib()
    c = np.arange(L["n0"]) if kinds is None else np.where(np.isin(L["K"][:L["n0"]], kinds))[0]
    i = rng.choice(c)
    s = np.array([1, 1, 1.0]) * w
    if flat:
        s[2] *= flat
    if top is not None:
        s[2] = (top - z) / (1 - sink) / L["H"][i]
    h = L["H"][i] * s[2]
    M = st.rotz(rng.random() * 6.283 if yaw is None else yaw) @ st.frame(x=(1, 0, rng.normal(0, .06)), z=(rng.normal(0, .06), rng.normal(0, .08), 1))
    return put(g, i, lod_for(w) if lod is None else lod, s, M, np.array([xy[0], xy[1], z + h * (.5 - sink)]), rng, mix, mat, mirror=rng.choice([-1, 1]))


# ------------------------------------------------------------------------------------------------ the waller
class Face:
    """One wall face in its own plane: s along, z up, y out. cell: raster size in metres."""

    def __init__(self, L, H, rng, closed=False, base=None, size=None, blocked=(), obst=(), cell=.01, big=.12, tries=190, slabby=.42, maxh=.29, top_soft=.05, grow=.075, minw=.15):
        self.L, self.rng, self.closed, self.c = L, rng, closed, cell
        n = self.n = int(round(L / cell))
        self.s = (np.arange(n) + .5) * cell
        self.H = np.broadcast_to(H(self.s) if callable(H) else np.asarray(H, float), (n,)).copy()
        self.sky = np.broadcast_to(np.asarray(-.10 if base is None else (base(self.s) if callable(base) else base), float), (n,)).copy()
        for a, b, z in blocked:                    # openings: the lintel's top is where walling goes on
            ia, ib = int(max(a, 0) / cell), int(min(b, L) / cell)
            self.sky[ia:ib] = z
        self.zmax = float(self.H.max()) + .3
        self.z0 = float(min(self.sky.min(), -.1)) - .05
        self.occ = np.zeros((n, int((self.zmax - self.z0) / cell) + 1), bool)
        self.lab = np.full(self.occ.shape, -1, np.int32)
        self.grow, self.minw = grow, minw
        self.ob = sorted([(int(round(max(a, 0) / cell)), int(round(min(b, L) / cell)), z0, z1) for a, b, z0, z1 in obst], key=lambda q: q[2])   # corner stones already set
        self.size = size or (lambda z: (.42, .28) if z < .35 else (.29, .2))
        self.big, self.tries, self.slabby, self.maxh, self.top_soft = big, tries, slabby, maxh, top_soft
        self.st, self.pins, self.joints = [], [], []
        self.pin_boost, self.cull, self.slim = 0, .23, 0
        self.open_top = 1e9                           # stones reaching above this can be looked at from above: not hollowed out
        self.free = ([] if closed else [0, L]) + [e for a, b, z in blocked for e in (a, b)]      # ends where a stone's flank can be seen
        if base is not None:                          # what is already standing below is not a hole
            self._mark(np.arange(n), None, self.sky)
        for a, b, z in blocked:
            self._mark(np.arange(int(max(a, 0) / cell), int(min(b, L) / cell)), None, z)
        for a, b, z0, z1 in self.ob:
            self._mark(np.arange(a, b), np.full(b - a, z0), z1, -2)
        self._pack()
        self._grow()
        self._pin()

    def _mark(self, idx, bot, top, k=-2):
        zc = self.z0 + (np.arange(self.occ.shape[1]) + .5) * self.c
        b = np.full(len(idx), -9.) if bot is None else bot
        m = (zc[None] >= b[:, None]) & (zc[None] <= np.broadcast_to(top, (len(idx),))[:, None])
        i = idx % self.n
        self.lab[i] = np.where(m & (self.lab[i] == -1), k, self.lab[i])
        self.occ[i] |= m

    def _settle(self):
        """Reaching a corner stone from below means going on above it. -> height of the next thing overhead, per column"""
        c = self.H.copy()
        for a, b, z0, z1 in self.ob:
            q = self.sky[a:b]
            r = (q >= z0 - .06) & (q < z1)
            if r.mean() > .35:                                    # what little is left under it is pinned
                r = q < z1
            self.sky[a:b] = np.where(r, z1, q)
            c[a:b] = np.where(self.sky[a:b] < z0, np.minimum(c[a:b], z0), c[a:b])
        return c

    def _grow(self):
        """Every stone swells sideways and downwards until it meets its neighbours: the joints close as they do when a mason turns, knocks and
        dresses each stone to its place. The new outline is kept as a radius per direction."""
        c, K = self.c, len(self.st)
        if not K:
            return
        nw = self.occ.shape[1]
        pad = 40 if self.closed else 0
        lab = np.concatenate([self.lab[-pad:], self.lab, self.lab[:pad]]) if pad else self.lab
        zc = self.z0 + (np.arange(nw) + .5) * c
        H = np.concatenate([self.H[-pad:], self.H, self.H[:pad]]) if pad else self.H
        free = lab == -1
        d, (ii, jj) = ndi.distance_transform_edt(free, return_indices=True)
        G = lab[ii, jj]
        G = np.where((d * c < self.grow) & (zc[None] < H[:, None] + .02) & (zc[None] > -.10), G, np.where(free, -1, lab))
        A_ = 72
        th = np.linspace(0, 2 * np.pi, A_, endpoint=False)
        ct, sn = np.cos(th), np.sin(th)
        R = np.arange(.5, 95)
        for k, q in enumerate(self.st):
            xi = (np.arange(PROF) + .5) / PROF
            cx = q["s"] / c + pad
            z = q["z"] + (q["cz"])
            cz = (z - self.z0) / c
            X = np.clip((cx + ct[:, None] * R[None]).astype(int), 0, len(lab) - 1); Z = np.clip((cz + sn[:, None] * R[None]).astype(int), 0, nw - 1)
            f = lambda M_: np.where(M_.all(1), len(R), np.argmin(M_, 1)) + .0  # noqa: E731
            ro, rn = np.maximum(f(lab[X, Z] == k), 2), np.maximum(f(G[X, Z] == k), 2)
            r = np.clip((np.maximum(rn, ro) + .3) / ro, 1, 2.0)
            r = np.minimum(r, 1 + self.grow * 1.25 / (ro * c))
            r = ndi.gaussian_filter1d(r, .8, mode="wrap")
            q["grow"] = r
        self.occ |= (np.where(G >= 0, True, False)[pad:len(G) - pad] if pad else G >= 0) & (d[pad:len(G) - pad] * c < self.grow - .012)

    def _pack(self):
        L, rng, c, n = lib(), self.rng, self.c, self.n
        xi = (np.arange(PROF) + .5) / PROF
        done = np.zeros(n, bool)
        for it in range(20000):
            ceil = self._settle() if self.ob else self.H
            sk = np.where(self.sky >= self.H - .07, np.inf, self.sky)
            sk = np.where(done, np.inf, sk)
            if not np.isfinite(sk).any():
                break
            j = int(np.argmin(sk + rng.random(n) * .01))
            z = self.sky[j]
            lim = z + .055
            a = j
            while j - a < 160 and (self.closed or a > 0) and self.sky[(a - 1) % n] <= lim:
                a -= 1
            b = j
            while b - j < 160 and (self.closed or b < n - 1) and self.sky[(b + 1) % n] <= lim:
                b += 1
            wid = (b - a + 1) * c                                     # the valley
            if wid < .05:                                             # too narrow for a stone: pins do it
                k = np.arange(a, b + 1) % n
                self.sky[k] = min(self.sky[(a - 1) % n] if self.closed or a > 0 else 9, self.sky[(b + 1) % n] if self.closed or b < n - 1 else 9)
                continue
            m, sd = self.size(z)
            room = float(ceil[a:b + 1].min() - z) if self.ob and 0 <= a and b < n else float(self.H[j % n] - z)
            best = None
            K = self.tries
            w = np.clip(rng.lognormal(np.log(m), .42, K), self.minw, 1.15)
            w = np.where(rng.random(K) < self.big * (1.5 if z < .35 else .6), w * 1.6, w)
            fit = rng.random(K) < .40                                 # cut to the hole
            w = np.where(fit & (wid < 1.0), wid * rng.uniform(.93, 1.0, K), w)
            i = rng.integers(0, L["n"], K)
            sl = L["K"][i] == 1
            i = np.where(sl & (rng.random(K) > self.slabby * 2), rng.integers(0, L["n"], K), i)
            hs = w * rng.uniform(.72, 1.15, K)
            h = L["H"][i] * hs
            mh = self.maxh * (1.35 if z < .3 else 1)
            hs = np.where(h > mh, hs * mh / h, hs)
            hs = np.where((h > room + .05) & (room > .06), hs * np.clip((room + .03) / h, .4, 1), hs)
            mir, upd = rng.choice([-1, 1], K), rng.choice([-1, 1], K)
            # all candidates at once on 40 samples, then the best one exactly
            nw = np.maximum(4, np.round(w / c).astype(int))
            if not self.closed:
                nw = np.minimum(nw, n)
            x0 = np.where(rng.random(K) < .5, a, b - nw + 1)
            free = (nw < b - a - 8) & (rng.random(K) < .25)
            x0 = np.where(free, a + (rng.random(K) * np.maximum(b - nw + 2 - a, 1)).astype(int), x0)
            if not self.closed:
                x0 = np.clip(x0, 0, n - nw)
            Ta, Ba = L["TOP"][i], L["BOT"][i]
            u_ = (upd < 0)[:, None]
            Ta, Ba = np.where(u_, -Ba, Ta), np.where(u_, -Ta, Ba)
            m_ = (mir < 0)[:, None]
            Ta, Ba = np.where(m_, Ta[:, ::-1], Ta) * hs[:, None], np.where(m_, Ba[:, ::-1], Ba) * hs[:, None]
            ii = (x0[:, None] + (xi[None] * nw[:, None]).astype(int)) % n
            sky = self.sky[ii]
            zc = (sky - Ba)[:, 1:-1].max(1)
            gap = np.maximum(zc[:, None] + Ba - sky, 0)
            md = slice(4, PROF - 4)
            top = zc[:, None] + Ta
            tm = top[:, md].mean(1)
            over = np.maximum(0, tm - self.H[ii][:, md].mean(1) - .04)
            if self.ob:
                over += 2 * np.maximum(0, tm - ceil[ii].min(1) - .02)
            lj = np.where(self.closed | (x0 > 0), self.sky[(x0 - 1) % n], tm)
            rj = np.where(self.closed | (x0 + nw < n), self.sky[(x0 + nw) % n], tm)
            e = (np.minimum(np.abs(tm - lj), .12) + np.minimum(np.abs(tm - rj), .12)) * .10
            jp = np.zeros(K)
            if self.joints:
                J = np.array(self.joints[-900:])
                J = J[np.abs(J[:, 1] - z) < .30]
                for ed in (x0 * c, (x0 + nw) * c):
                    jp += .022 * (np.abs(ed[:, None] - J[None, :, 0]) < .055).sum(1)
            hh_ = Ta.max(1) - Ba.min(1)
            sc = gap[:, md].mean(1) + gap[:, md].max(1) * .22 + over * 1.5 + np.minimum(jp, .10) + e - .10 * np.minimum(nw * c * hh_, .09)
            left, right = np.maximum(x0 - a, 0) * c, np.maximum(b + 1 - x0 - nw, 0) * c                  # do not leave slots that only a pebble fits
            sc += .022 * (((left > .02) & (left < .15)) * 1.0 + ((right > .02) & (right < .15))) + .040 * smooth(-nw * c, -.24, -.10)
            q = int(np.argmin(sc))
            si, x0, nw, ww, hh, mi, up = i[q], int(x0[q]), int(nw[q]), w[q], hs[q], mir[q], upd[q]
            xs = (np.arange(nw) + .5) / nw
            T, B = np.interp(xs, xi, Ta[q]), np.interp(xs, xi, Ba[q])
            idx = np.arange(x0, x0 + nw) % n
            sky = self.sky[idx]
            zc = (sky - B)[2:-2].max() if nw > 8 else (sky - B).max()
            gap = np.maximum(zc + B - sky, 0)
            # dressed to its bed: the underside is drawn down towards what it sits on
            pull = np.minimum(ndi.gaussian_filter1d(gap, max(1.0, nw * .05)) * .72, .30 * (T.max() - B.min()))
            bot = zc + B - pull
            self.st.append(dict(cz=float(((T + B - pull) / 2)[nw // 3:-(nw // 3) or None].mean()), i=int(si), s=(x0 + nw / 2) * c, w=nw * c, h=hh, z=zc, mir=mi, up=up, pull=pull, big=ww))
            self._mark(idx, bot, zc + T, len(self.st) - 1)
            new = zc + T
            edge = max(1, int(nw * .06))                              # the rounded shoulders do not carry
            new[:edge] = np.maximum(new[:edge], min(new[edge], new[:edge].max() + .02))
            new[-edge:] = np.maximum(new[-edge:], min(new[-edge - 1], new[-edge:].max() + .02))
            self.sky[idx] = np.maximum(self.sky[idx], new)
            self.joints += [(x0 * c, zc), ((x0 + nw) * c, zc)]

    def _pin(self, lo=.012):
        """Holes: the largest circle first."""
        free = ~self.occ
        zc = self.z0 + (np.arange(free.shape[1]) + .5) * self.c
        free &= (zc[None] < (self.H - .03)[:, None]) & (zc[None] > -.01)
        rng = self.rng
        for rnd in range(3):
            d = ndi.distance_transform_edt(np.pad(free, 1))[1:-1, 1:-1] * self.c
            pk = (d == ndi.maximum_filter(d, 7)) & (d > lo)
            c = np.argwhere(pk)
            if not len(c):
                break
            c = c[np.argsort(-d[pk])]
            for (i, j) in c:
                if not free[i, j]:
                    continue
                r = d[i, j]
                a = i
                while a > 0 and free[a - 1, j] and i - a < 22:
                    a -= 1
                b = i
                while b < free.shape[0] - 1 and free[b + 1, j] and b - i < 22:
                    b += 1
                w, h = (b - a + 1) * self.c * 1.04, r * 2 * 1.12
                w = min(w, h * 5.0)
                if r < .02 and w < .05:
                    continue                                  # a chink: left dark, as in any dry wall
                s = ((a + b) / 2 + .5) * self.c if w > (b - a) * self.c else (i + .5) * self.c
                lo_, hi_ = j, j                               # how tall is the hole here?
                while lo_ > 0 and free[i, lo_ - 1] and j - lo_ < 32:
                    lo_ -= 1
                while hi_ < free.shape[1] - 1 and free[i, hi_ + 1] and hi_ - j < 32:
                    hi_ += 1
                v = (hi_ - lo_ + 1) * self.c * 1.04
                up = v > 1.45 * w and w > .035                 # tall and narrow: one stone on end, not a pile of chips
                z_ = zc[j]
                if up:
                    h = min(v, w * 3.4); z_ = self.z0 + ((lo_ + hi_ + 1) / 2) * self.c if h == v else np.clip(zc[j], self.z0 + lo_ * self.c + h / 2, self.z0 + (hi_ + 1) * self.c - h / 2)
                self.pins.append(dict(s=s, z=float(z_), w=w, h=h, r=r, up=up, v=v, foot=self.z0 + lo_ * self.c))
                ia, ib = max(0, int((s - w / 2) / self.c)), int((s + w / 2) / self.c) + 1
                j_ = int((z_ - self.z0) / self.c)
                ja, jb = max(0, j_ - int(h / 2 / self.c)), j_ + int(h / 2 / self.c) + 1
                free[ia:ib, ja:jb] = False

    def build(self, g, place, rng, mix=None, depth=(.30, .46), jut=.020, boost=0, shade=None, pins=True, flat=.85):
        """place(s, y, z) -> world (N,3), and place.n(s, y, z, n) turns normals. y = 0 is the face, + out."""
        L = lib()
        xi = (np.arange(PROF) + .5) / PROF
        for q in self.st:
            i = q["i"]
            dep = rng.uniform(*depth) * (.8 + .5 * min(q["w"], .6))
            p0 = L[f"p{i}_0"]
            ydim = p0[:, 1].max() - p0[:, 1].min()
            sy = min(dep, q["w"] * 1.3) / ydim
            S = np.array([q["w"], sy, q["h"] * q["up"]])
            yf = rng.normal(0, jut * .6) + rng.uniform(-.3, .8) * jut
            zc, pull, w = q["z"], q["pull"], q["w"]
            pull = np.minimum(pull, np.median(pull) + .035 + .10 * q["h"])                  # no fangs: it does not reach down into every gap below it
            tl = rng.normal(0, .035 if flat > .6 else .008)

            def deform(p, pull=pull, w=w, gr=q.get("grow"), cz=q["cz"]):
                k = np.interp(p[:, 0] / w + .5, (np.arange(len(pull)) + .5) / len(pull), pull)
                lo_ = p[:, 2].min()
                f = smooth(-p[:, 2], -abs(lo_) * .15, abs(lo_) * .85)
                p = p.copy()
                p[:, 2] -= k * f
                if gr is not None:
                    a = (np.arctan2(p[:, 2] - cz, p[:, 0]) / (2 * np.pi) % 1) * len(gr)
                    r = np.interp(a, np.arange(len(gr) + 1), np.append(gr, gr[0]))
                    r = 1 + (r - 1) * smooth(np.hypot(p[:, 0], p[:, 2] - cz), 0, .35 * min(w, .3))
                    p[:, 0] *= r; p[:, 2] = cz + (p[:, 2] - cz) * r
                front = p[:, 1].max()
                fl = front * flat                                      # faces are roughly in line: squash what bulges
                p[:, 1] = np.where(p[:, 1] > fl, fl + (p[:, 1] - fl) * (.6 if flat > .6 else .10), p[:, 1])
                p[:, 1] += p[:, 2] * tl + yf - p[:, 1].max()
                return p
            self._put(g, i, lod_for(max(w, q["h"] * L["H"][i] * 1.4), boost), S, q["s"], zc, rng, mix, deform, place, q["mir"], shade,
                      cull=None if any(abs(q["s"] - e) < w / 2 + .12 for e in self.free) or q["z"] + q["h"] * .5 > self.open_top else self.cull)
        if not pins:
            return
        kd = np.where(np.isin(L["K"], (1, 2)))[0]                  # wedges and chips, driven in from the face
        for q in self.pins:
            up = q.get("up", False)
            i = int(rng.choice(kd)) if not up else int(rng.integers(L["n0"]))
            a, b = (q["h"], q["w"]) if up else (q["w"], q["h"])
            S = np.array([a, min(.22, a * 1.6), b / L["H"][i]])
            yf = -rng.uniform(.008, .034)
            tl = rng.normal(0, .15) if q["w"] < .08 else 0

            def deform(p):
                p = p.copy()
                p[:, 2] += p[:, 0] * tl
                p[:, 1] += yf - p[:, 1].max()
                return p
            z_ = q["z"]
            if not up and q["v"] > q["h"] * 1.35:                          # it lies on what is below, it does not hang in the gap
                z_ = q["foot"] + q["h"] * .5
            if (q["w"] < self.slim and q["v"] > 2.6 * q["w"]) or (q["w"] < .10 and any(abs(q["s"] - e) < .10 for e in self.free)):
                # a slot, not a joint; or the strip between an opening and its corner stones, where such pins stood free like a string of beads: left dark
                g_, g = g, st.Geo()
                self._put(g, i, 3, S, q["s"], z_, rng, mix, deform, place, rng.choice([-1, 1]), shade, .97, rot=up); g = g_
                continue
            self._put(g, i, (3 if q["w"] < .16 else 2) + self.pin_boost, S, q["s"], z_, rng, mix, deform, place, rng.choice([-1, 1]), shade, .97, rot=up)

    @staticmethod
    def _put(g, i, lod, S, s, z, rng, mix, deform, place, mir, shade, dim=1.0, cull=.23, rot=False):
        place_z = not getattr(place, "flat", False)

        def world(p, n):
            if rot:
                p, n = np.stack([p[:, 2], p[:, 1], -p[:, 0]], 1), np.stack([n[:, 2], n[:, 1], -n[:, 0]], 1)
            return place(s + p[:, 0], p[:, 1], z + p[:, 2]), place.turn(s + p[:, 0], p[:, 1], z + p[:, 2], n)

        def sh(p, P):
            f = p[:, 1].max()
            back = smooth(f - p[:, 1], .06, .24)[:, None]                # only what sits deep in the wall is earthy
            v = (1 - back * np.array([.20, .23, .30])) * dim
            damp = (1 - smooth(P[:, 2] + .06 * st.NZ(P, 2.5, 2), .0, .28))[:, None] if place_z else 0
            v = v * (1 - damp * np.array([.22, .17, .28]))
            if shade:
                q = np.asarray(shade(P)); v = v * (q[:, None] if q.ndim == 1 else q)
            return v
        put(g, i, lod, S, None, None, rng, mix, shade=sh, mirror=mir, deform=deform, world=world, cull=cull)


class OnPath:
    """Maps wall-face coordinates on to a Path: y out along sign * N, offset from the path line, battered."""

    def __init__(self, path, off=0.0, batter=0.0, sign=1, z=None):
        self.p, self.off, self.b, self.sg, self.z = path, off, batter, sign, z

    def __call__(self, s, y, z):
        p, t, n = self.p.at(s if self.sg > 0 else self.p.L - s)
        zz = z + (self.z(s) if self.z else 0)
        return np.column_stack([p + n * (self.sg * (self.off + y - self.b * z))[:, None], zz])

    def turn(self, s, y, z, n):
        _, t, N = self.p.at(s if self.sg > 0 else self.p.L - s)
        # s runs with t for the outside (sign +1); seen from inside it runs the other way
        T = np.column_stack([t * self.sg, 0 * s])
        Y = np.column_stack([N * self.sg, np.full(len(s), self.b)])
        return norm(T * n[:, :1] + norm(Y) * n[:, 1:2] + np.array([0, 0, 1.0]) * n[:, 2:])


def core(g, place, L, H, rng, back=.17, mat="ST_TurfOld", res=.09, col=.85, closed=False, z0=-.1, inset=.30, skip=None):
    """The earth packing behind the stones. It stops well short of free ends and openings (skip(s): nothing there), so that it never looks out."""
    s = np.linspace(0, L, max(4, int(L / res) + 1))
    h = np.asarray(H(s), float) if callable(H) else np.full(len(s), float(H))
    k = np.arange(z0, max(h.max(), z0 + res * 2), res)
    S, Z = np.meshgrid(s, k, indexing="ij")
    Y = -back + .02 * st.NZ(np.stack([S, Z, Z * 0], -1), 5.0, 3)
    Z = np.where(Z - res < h[:, None] - .05, np.minimum(Z, h[:, None] - .03), Z)
    P = place(S.ravel(), Y.ravel(), Z.ravel())
    ok = (Z - res < h[:, None] - .05)                                       # the top row is cut to the wall head: no daylight under the cap
    if skip is not None:
        bad = np.asarray(skip(s), bool)
        w = max(1, int(np.ceil(inset / (s[1] - s[0]))))
        ok &= ~(ndi.maximum_filter1d(bad, 2 * w + 1, mode="wrap" if closed else "nearest"))[:, None]
    if not closed:
        ok &= ((s > inset) & (s < L - inset))[:, None]
    T_ = st.grid_tris(*S.shape)
    T_ = T_[ok.ravel()[T_].all(1)]
    if not len(T_):
        return
    n = np.cross(P[T_[:, 1]] - P[T_[:, 0]], P[T_[:, 2]] - P[T_[:, 0]])
    o = place(S.ravel(), Y.ravel() + 1, Z.ravel()) - P
    if (n * o[T_[:, 0]]).sum() < 0:
        T_ = T_[:, ::-1]
    g.add(mat, P, T_, np.stack([S, Z], -1).reshape(-1, 2) / st.tile(mat), col)


# ------------------------------------------------------------------------------------------------ corners
def quoins(g, c, u, v, z0, z1, rng, mix=None, batter=.08, long=(.44, .72), short=(.24, .34), h=(.15, .27), first=None, lod=0, shade=None, maxu=9, maxv=9):
    """A corner of long stones laid the one way and the other by turns, as a mason builds it. c: the corner on the ground (outer edge); u, v: unit
    directions along the two faces, away from the corner. -> [(length along u, length along v, z0, z1)] for the faces to be fitted against"""
    L = lib()
    c, u, v = (np.asarray(q, float)[:2] for q in (c, u, v))
    ks = np.where((L["K"][:L["n0"]] == 0) & (L["H"][:L["n0"]] > .36))[0]
    r, z, k = [], z0, int(rng.integers(2)) if first is None else first
    while z < z1 - .05:
        q = rng.uniform(*h) * (1.25 if z < z0 + .25 else 1)
        if z1 - (z + q) < h[0] * .8:
            q = z1 - z
        a, b = (rng.uniform(*long), rng.uniform(*short)) if k % 2 else (rng.uniform(*short), rng.uniform(*long))
        a, b = min(a, maxu), min(b, maxv)
        i = int(rng.choice(ks))
        p0 = L[f"p{i}_0"]; dm = np.ptp(p0, axis=0)
        # x along the longer side
        sx = np.array([a if a >= b else b, (b if a >= b else a), q * 1.05]) * [1.015, 1.03, 1] / dm
        X_, Y_ = (u, v) if a >= b else (v, u)
        zz = z + q / 2
        o = c + (u + v) * (batter * zz + rng.normal(-.004, .006)) + u * a / 2 + v * b / 2
        M = np.column_stack([np.append(X_, rng.normal(0, .012)), np.append(Y_, rng.normal(0, .012)), [0, 0, 1.0]])
        fl = np.linalg.det(M) < 0

        def flat(p, e=(a, b)):                                                    # split faces: what bulges is dressed back
            p = p.copy()
            for ax in (0, 1):
                m = np.abs(p[:, ax]).max(); f = m * .80
                p[:, ax] = np.where(np.abs(p[:, ax]) > f, np.sign(p[:, ax]) * (f + (np.abs(p[:, ax]) - f) * .35), p[:, ax])
                p[:, ax] *= m / np.abs(p[:, ax]).max()
            return p
        def sh(p, P):
            s_ = np.ones((len(P), 3)) * (1 - (1 - smooth(P[:, 2] + .06 * st.NZ(P, 2.5, 2), .0, .28))[:, None] * np.array([.22, .17, .28]))
            return s_ * np.asarray(shade(P)).reshape(len(P), -1) if shade else s_
        put(g, i, lod if q * max(a, b) > .05 else 1, sx, M @ np.diag([1, -1 if fl else 1, 1.0]), np.array([o[0], o[1], zz]), rng, mix, mirror=rng.choice([-1, 1]), deform=flat, shade=sh)
        r.append((a, b, z, z + q))
        z += q; k += 1
    return r

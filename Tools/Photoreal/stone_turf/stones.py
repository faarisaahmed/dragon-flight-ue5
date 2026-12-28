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
        LIB["n"] = sum(1 for k in LIB if k.startswith("top"))
        LIB["TOP"] = np.stack([LIB[f"top{i}"] for i in range(LIB["n"])])
        LIB["BOT"] = np.stack([LIB[f"bot{i}"] for i in range(LIB["n"])])
        LIB["H"] = LIB["TOP"].max(1) - LIB["BOT"].min(1)
        LIB["K"] = np.array([int(LIB[f"k{i}"]) for i in range(LIB["n"])])
    return LIB


GAIN = dict(ST_GreyFieldstone=.66)            # its photo is of a sunlit boulder


class Mix:
    """Which rock, and how each stone is coloured. mats: {set: weight}. COLOR_0 can only darken, so tints sit below 1."""

    def __init__(self, mats, lo=.62, hi=1.0, warm=.06):
        self.m, w = list(mats), np.array(list(mats.values()), float)
        self.w, self.lo, self.hi, self.warm = w / w.sum(), lo, hi, warm

    def pick(self, rng):
        j = rng.choice(len(self.m), p=self.w)
        v = rng.uniform(self.lo, self.hi) * GAIN.get(self.m[j], 1)
        k = rng.normal(0, self.warm)
        return self.m[j], np.clip(v * np.array([1 + k, 1 + .15 * k, 1 - k]), .05, 1)


ROCK = Mix({"ST_GreyFieldstone": .40, "BasaltFieldstoneA": .20, "BasaltFieldstoneB": .10, "GneissLichen": .30}, .70, 1.0)
BASALT = Mix({"BasaltFieldstoneA": .42, "BasaltFieldstoneB": .28, "ST_GreyFieldstone": .22, "GneissLichen": .08}, .7, 1.0)


def put(g, i, lod, S, M, C, rng, mix=ROCK, mat=None, shade=None, mirror=1, deform=None, world=None, cull=None):
    """Sets library stone i, scaled by S (x, y, z sizes relative to a stone 1 wide), turned by M, at C. Texture stays in the stone's own space."""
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
        k = np.zeros(len(p), int); k[t.ravel()] = 1
        j = np.where(k)[0]; k[j] = np.arange(len(j)); p, n, t = p[j], n[j], k[t]
    p, n, t, side = st.split_box(p, n, t)
    m, c = mat if mat else mix.pick(rng)
    if not mat and m == "ST_GreyFieldstone" and abs(S[0]) > .5 and len(mix.m) > 2:            # its photo is too plain for a big face
        m, c = mix.pick(rng)
    tl = st.tile(m)
    o = rng.random(2)
    q = p @ st.rotz(rng.uniform(-.5, .5)).T if True else p
    u = np.where(side == 0, q[:, 1], q[:, 0])
    v = np.where(side == 2, q[:, 1], q[:, 2])
    if rng.random() < .5:
        u, v = v, u
    uv = np.stack([u / tl + o[0], v / tl + o[1]], 1)
    if world is not None:
        P, Nn = world(p, n)
    else:
        M = np.asarray(M, float)
        P, Nn = p @ M.T + C, n @ M.T
    c = np.repeat(np.asarray(c, float)[None], len(p), 0)
    if shade is not None:
        c = c * shade(p, P)[:, None]
    g.add(m, P, t, uv, c, Nn)
    return P


def lod_for(w, boost=0):
    k = 0 if w > .62 else 1 if w > .30 else 2 if w > .14 else 3
    return int(np.clip(k + boost, 0, 3))


def coarse():
    """a fifth level (44 triangles) for the pins of the great beacon"""
    import fast_simplification as fs
    L = lib()
    if "p0_4" not in L:
        for i in range(L["n"]):
            p, t = fs.simplify(L[f"p{i}_3"], L[f"t{i}_3"], target_count=44, agg=4)
            n = L[f"n{i}_3"][cKDTree(L[f"p{i}_3"]).query(p)[1]]
            p = unfold(p, t, n.astype(float))
            L[f"p{i}_4"], L[f"t{i}_4"], L[f"n{i}_4"] = p, t.astype("i4"), norm(.3 * n + .7 * vnormals(p.astype(float), t)).astype("f4")


def upright(rng, w=.18, d=.15):
    """A long stone set on end, made for it: x is its height (1), y its width, z its thickness; split faces, a slanting broken top. -> library index"""
    import fast_simplification as fs
    L = lib()
    seed = int(rng.integers(1e6))
    N = Noise(seed)
    D, T = icosphere(5)
    sz = np.array([1.0, w, d]) / 2
    pn, pd = [], []
    for ax in (1, 2):
        for s in (-1, 1):
            n = rng.normal(0, .07, 3); n[ax] = s
            pn.append(norm(n)); pd.append(rng.uniform(.86, 1.0))
    a = rng.choice([-1, 1]) * rng.uniform(.16, .34)
    pn += [norm(np.array([-1, 0, 0.])), norm(np.array([1, a, rng.normal(0, .12)])), norm(np.array([1, -a * 1.9, rng.normal(0, .3)]))]
    pd += [1.0, .90, .99]
    for _ in range(5):                                                                    # chipped arrises
        n = rng.normal(size=3) * [.35, 1, 1]
        n = norm(n); pn.append(n); pd.append(np.abs(n).sum() * rng.uniform(.80, .92))
    q = np.maximum(D @ np.array(pn).T, 0) / np.array(pd)
    P = D / np.maximum((q ** 26).sum(1), 1e-12)[:, None] ** (1 / 26) * sz
    nr = vnormals(P, T)
    P = P + nr * (.016 * N(P * [1, 1.6, 1.6], 3.0, 3) + .007 * N(P + 5, 11.0, 3) - .010 * smooth(N(P * [.6, 1, 1] + 9, 7.0, 2), .15, .6) + .0016 * N(P + 60, 40.0, 2))[:, None]
    lo, hi = P.min(0), P.max(0)
    P = (P - (lo + hi) / 2) / (hi[0] - lo[0])
    nr = vnormals(P, T); tr = cKDTree(P)
    i = len(L["H"])
    for l, k in enumerate((5000, 2000, 820, 380)):
        p, t = fs.simplify(P.astype("f4"), T.astype("i4"), target_count=k, agg=4)
        n = nr[tr.query(p)[1]]
        p = unfold(p, t, n)
        L[f"p{i}_{l}"], L[f"t{i}_{l}"], L[f"n{i}_{l}"] = p, t.astype("i4"), norm(.6 * n + .4 * vnormals(p.astype(float), t)).astype("f4")
    L["H"], L["K"] = np.append(L["H"], np.ptp(P[:, 2])), np.append(L["K"], 9)
    return i


def loose(g, xy, w, rng, z=0.0, mix=ROCK, sink=.18, flat=None, yaw=None, lod=None, mat=None, kinds=None, top=None):
    """A stone lying on the ground, on its broad side. top: height its upper side must reach (it carries something)."""
    L = lib()
    c = np.arange(L["n"]) if kinds is None else np.where(np.isin(L["K"], kinds))[0]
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

    def __init__(self, L, H, rng, closed=False, base=None, size=None, blocked=(), cell=.01, big=.12, tries=190, slabby=.42, maxh=.29, top_soft=.05):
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
        self.size = size or (lambda z: (.42, .28) if z < .35 else (.29, .2))
        self.big, self.tries, self.slabby, self.maxh, self.top_soft = big, tries, slabby, maxh, top_soft
        self.st, self.pins, self.joints = [], [], []
        self.pin_boost, self.cull = 0, .23
        self.open_top = 1e9                           # stones reaching above this can be looked at from above: not hollowed out
        self.free = ([] if closed else [0, L]) + [e for a, b, z in blocked for e in (a, b)]      # ends where a stone's flank can be seen
        if base is not None:                          # what is already standing below is not a hole
            self._mark(np.arange(n), None, self.sky)
        for a, b, z in blocked:
            self._mark(np.arange(int(max(a, 0) / cell), int(min(b, L) / cell)), None, z)
        self._pack()
        self._pin()

    def _mark(self, idx, bot, top):
        zc = self.z0 + (np.arange(self.occ.shape[1]) + .5) * self.c
        b = np.full(len(idx), -9.) if bot is None else bot
        self.occ[idx % self.n] |= (zc[None] >= b[:, None]) & (zc[None] <= np.broadcast_to(top, (len(idx),))[:, None])

    def _pack(self):
        L, rng, c, n = lib(), self.rng, self.c, self.n
        xi = (np.arange(PROF) + .5) / PROF
        done = np.zeros(n, bool)
        for it in range(20000):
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
            room = float(self.H[j % n] - z)
            best = None
            K = self.tries
            w = np.clip(rng.lognormal(np.log(m), .42, K), .12, 1.15)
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
            lj = np.where(self.closed | (x0 > 0), self.sky[(x0 - 1) % n], tm)
            rj = np.where(self.closed | (x0 + nw < n), self.sky[(x0 + nw) % n], tm)
            e = (np.minimum(np.abs(tm - lj), .12) + np.minimum(np.abs(tm - rj), .12)) * .10
            jp = np.zeros(K)
            if self.joints:
                J = np.array(self.joints[-400:])
                J = J[np.abs(J[:, 1] - z) < .30]
                for ed in (x0 * c, (x0 + nw) * c):
                    jp += .010 * (np.abs(ed[:, None] - J[None, :, 0]) < .05).sum(1)
            hh_ = Ta.max(1) - Ba.min(1)
            sc = gap[:, md].mean(1) + gap[:, md].max(1) * .22 + over * 1.5 + np.minimum(jp, .03) + e - .10 * np.minimum(nw * c * hh_, .09)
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
            self.st.append(dict(i=int(si), s=(x0 + nw / 2) * c, w=nw * c, h=hh, z=zc, mir=mi, up=up, pull=pull, big=ww))
            self._mark(idx, bot, zc + T)
            new = zc + T
            edge = max(1, int(nw * .06))                              # the rounded shoulders do not carry
            new[:edge] = np.maximum(new[:edge], min(new[edge], new[:edge].max() + .02))
            new[-edge:] = np.maximum(new[-edge:], min(new[-edge - 1], new[-edge:].max() + .02))
            self.sky[idx] = np.maximum(self.sky[idx], new)
            self.joints += [(x0 * c, zc), ((x0 + nw) * c, zc)]

    def _pin(self, lo=.013):
        """Holes: the largest circle first."""
        free = ~self.occ
        zc = self.z0 + (np.arange(free.shape[1]) + .5) * self.c
        free &= (zc[None] < (self.H - .03)[:, None]) & (zc[None] > -.05)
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
                w = min(w, h * 4.0)
                s = ((a + b) / 2 + .5) * self.c if w > (b - a) * self.c else (i + .5) * self.c
                self.pins.append(dict(s=s, z=zc[j], w=w, h=h, r=r))
                ia, ib = max(0, int((s - w / 2) / self.c)), int((s + w / 2) / self.c) + 1
                ja, jb = max(0, j - int(h / 2 / self.c)), j + int(h / 2 / self.c) + 1
                free[ia:ib, ja:jb] = False

    def build(self, g, place, rng, mix=ROCK, depth=(.30, .46), jut=.028, boost=0, shade=None, pins=True, flat=.85):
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
            tl = rng.normal(0, .035 if flat > .6 else .008)

            def deform(p, pull=pull, w=w):
                k = np.interp(p[:, 0] / w + .5, (np.arange(len(pull)) + .5) / len(pull), pull)
                lo_ = p[:, 2].min()
                f = smooth(-p[:, 2], -abs(lo_) * .15, abs(lo_) * .85)
                p = p.copy()
                p[:, 2] -= k * f
                front = p[:, 1].max()
                fl = front * flat                                      # faces are roughly in line: squash what bulges
                p[:, 1] = np.where(p[:, 1] > fl, fl + (p[:, 1] - fl) * (.6 if flat > .6 else .10), p[:, 1])
                p[:, 1] += p[:, 2] * tl + yf - p[:, 1].max()
                return p
            self._put(g, i, lod_for(max(w, q["h"] * L["H"][i] * 1.4), boost), S, q["s"], zc, rng, mix, deform, place, q["mir"], shade,
                      cull=None if any(abs(q["s"] - e) < w / 2 + .12 for e in self.free) or q["z"] + q["h"] * .5 > self.open_top else self.cull)
        if not pins:
            return
        for q in self.pins:
            i = int(rng.integers(0, L["n"]))
            S = np.array([q["w"], min(.22, q["w"] * 1.6) , q["h"] / L["H"][i]])
            yf = -rng.uniform(.012, .05)
            tl = rng.normal(0, .15) if q["w"] < .08 else 0

            def deform(p):
                p = p.copy()
                p[:, 2] += p[:, 0] * tl
                p[:, 1] += yf - p[:, 1].max()
                return p
            self._put(g, i, (3 if q["w"] < .16 else 2) + self.pin_boost, S, q["s"], q["z"], rng, mix, deform, place, rng.choice([-1, 1]), shade, .80)

    @staticmethod
    def _put(g, i, lod, S, s, z, rng, mix, deform, place, mir, shade, dim=1.0, cull=.23):
        def world(p, n):
            return place(s + p[:, 0], p[:, 1], z + p[:, 2]), place.turn(s + p[:, 0], p[:, 1], z + p[:, 2], n)

        def sh(p, P):
            f = p[:, 1].max()
            back = smooth(f - p[:, 1], .02, .15)                        # earth and shadow deep in the joints
            v = (1 - .62 * back) * dim
            return v * shade(P) if shade else v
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


def core(g, place, L, H, rng, back=.17, mat="MudStraw", res=.09, col=.55, closed=False, z0=-.1):
    """The earth packing seen in the deepest joints."""
    s = np.linspace(0, L, max(4, int(L / res)))
    h = H(s) if callable(H) else np.full(len(s), float(H))
    k = np.linspace(0, 1, max(3, int(h.max() / res)))
    S, K = np.meshgrid(s, k, indexing="ij")
    Z = z0 + (h[:, None] - z0) * K
    q = np.stack([S * 1.0, Z, Z * 0], -1)
    Y = -back + .035 * st.NZ(q, 5.0, 3)
    P = place(S.ravel(), Y.ravel(), Z.ravel())
    if closed:
        P = P.reshape(S.shape + (3,)); P[-1] = P[0]
    st.sheet(g, mat, P.reshape(S.shape + (3,)), np.stack([S, Z], -1) / st.tile(mat), col, out=place(S.ravel(), Y.ravel() + 1, Z.ravel()).reshape(S.shape + (3,)) - P.reshape(S.shape + (3,)))

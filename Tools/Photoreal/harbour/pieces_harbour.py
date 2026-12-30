import os
import zlib

import numpy as np

import boats as O
import grounds as GR
import hb as H
import round3 as R3
import bind as BD
import nets as N
from hb import At, B, DW, EG, Geo, HEMP, HW, IRON, LB, NY, NZ, R, SP, T, TP, TROPE, X, Z3, frame, lash, norm, rotz, smooth, st, tint


def post(g, x, y, z0, z1, d, rng, mat=LB, lean=(0, 0), col=(.6, .95), **k):
    B.log(g, (x, y, z0), (x + lean[0], y + lean[1], z1), d, d * .96, rng, mat, checks=k.pop("checks", 3), col=tint(rng, *col), taper=k.pop("taper", .12), bow=k.pop("bow", .012), **k)


def packing(g, c, rng, n=6, r=.22, w=(.12, .22)):
    """stones wedged round the foot of a post"""
    a0 = rng.random() * 6.28
    for i in range(n):
        a = a0 + i * 6.283 / n + rng.normal(0, .15)
        X.loose(g, (c[0] + np.cos(a) * r, c[1] + np.sin(a) * r), rng.uniform(*w), rng, sink=.30)


def grass(g, pts, rng, n=16, r=.18, tint_=.5, L=.16):
    for p in pts:
        a = rng.random(n) * 6.283
        q = np.column_stack([p[0] + np.cos(a) * r * rng.uniform(.6, 1.2, n), p[1] + np.sin(a) * r * rng.uniform(.6, 1.2, n), np.full(n, (p[2] if len(p) > 2 else 0) - .01)])
        T.blades(g, rng, q, rng.random(n) * 6.283, rng.uniform(.5, 1.2, n) * L, np.full(n, .0045), rng.uniform(.05, .4, n), rng.uniform(.4, 1.1, n), np.where(rng.random(n) < .45, rng.choice(T.DEAD, n), rng.choice(T.GREEN, n)), tint=tint_)


def _test_nets(rng):
    g = Geo()
    B.log(g, (0, -1.6, 1.8), (0, 1.6, 1.85), .09, .085, rng, DW)
    N.hung(g, (0, -1.5, 1.8), (0, -.1, 1.82), rng, drop=1.5, ground=0)
    N.hung(g, (0, .1, 1.82), (0, 1.5, 1.84), rng, drop=.95, over=.75, ground=0, kind="old")
    N.heap(g, (1.3, 0, 0), .45, .30, rng)
    N.furl(g, (-.8, -1.4, .3), (-.8, 1.4, .35), .085, rng)
    return g


def weed(g, rng, P, kind=("PL_bladderwrack_a", "PL_bladderwrack_b", "PL_bladderwrack_c"), s=(.5, 1.0)):
    """bladderwrack at world points with outward normals: P (n, 6)"""
    for q in P:
        k = kind[rng.integers(len(kind))]
        if k not in _F:
            o = Geo()
            for p, nn, uv, c, t in lod(k):
                o.add("pl_kelp", p, t, uv, (T.LO + (T.HI - T.LO) * c[:, 2:3]) * (.38 + .62 * c[:, 3:4]) * np.ones(3) * .9, nn, c[:, :2])
            _F[k] = o
        M = st.frame(x=(1, 0, 0), z=norm(q[3:] * [1, 1, .3] + [0, 0, .25])) @ rotz(rng.random() * 6.283)
        g.join(_F[k].moved(M * rng.uniform(*s), q[:3]))


def few(f, r):
    """pins only where a real hole is, in the coarsest cut"""
    L = X.lib()
    if "p0_4" not in L:                                                 # 80 triangles: a ball drawn on to the stone
        v, t = X.icosphere(1)
        for i in range(L["n"]):
            q = L[f"p{i}_3"].astype(float); c = (q.min(0) + q.max(0)) / 2
            j = np.argmax(norm(v) @ norm(q - c).T, axis=1)
            p = q[j]; n = norm(st.vnormals(p, t))
            L[f"p{i}_4"], L[f"t{i}_4"], L[f"n{i}_4"] = X.unfold(p, t, n), t.astype("i4"), n.astype("f4")
    f.pins = [q for q in f.pins if q["r"] > r]
    f.pin_boost = 1


def sea_paint(z0=-3.2, hi=.10, lo=-.9):
    """tide marks: black wrack zone, green slime, pale barnacles, by height"""
    def f(P, N):
        z = P[:, 2] + .10 * NZ(P, .8, 3)
        wet = smooth(z, hi + .25, hi - .15)
        c = 1 - wet[:, None] * np.array([.46, .44, .50])
        gr = np.exp(-((z - hi) / .16) ** 2) * np.clip(.4 + .8 * NZ(P + 5, 1.7, 3), 0, 1)
        c = c * (1 - gr[:, None] * np.array([.35, .05, .50]))
        deep = smooth(z, lo, lo - 1.4)
        return np.clip(c * (1 - .30 * deep[:, None]), .05, 1)
    return f


def tidal(g, rng, hi=.10, lo=-1.15):
    """stone by stone: barnacles between the tide marks, green film in the splash above them"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    for m in [m for m in g.p if "Basalt" in m or "Grey" in m or "Gneiss" in m or "Stone" in m]:
        q = []
        for p, n, uv, c, t, *r in g.p[m]:
            p = np.asarray(p); e = t[:, [0, 1, 1, 2]].reshape(-1, 2); k_ = np.round(p * 2000).astype(int); _, w = np.unique(k_, axis=0, return_inverse=True); w = w.ravel(); nc, l = connected_components(coo_matrix((np.ones(len(e)), (w[e[:, 0]], w[e[:, 1]])), (w.max() + 1,) * 2), False); l = l[w]
            cz = np.bincount(l, p[:, 2]) / np.bincount(l) + .09 * rng.normal(size=nc); kind = np.where(cz < lo - .5, 0, np.where(cz < hi - .22, 1, np.where(cz < hi + .30, 2, 0))); kind = np.where((kind == 1) & (rng.random(nc) < .16), 2, kind); kind = np.where((kind == 2) & (rng.random(nc) < .25), 0, kind)
            for kk, mm in ((0, m), (1, "HB_TideRock"), (2, "HB_AlgaeRock")):
                tt = t[kind[l[t[:, 0]]] == kk]
                if len(tt):
                    j = np.unique(tt); v = np.zeros(len(p), int); v[j] = np.arange(len(j)); f = st.tile(m) / st.tile(mm); cc = np.asarray(c)[j]; cc = cc if kk == 0 else np.clip(.35 + .65 * cc * 1.5, 0, 1); (q if kk == 0 else g.p.setdefault(mm, [])).append((p[j], np.asarray(n)[j], np.asarray(uv)[j] * f, cc.astype("f4"), v[tt], None))
        g.p[m] = q
    for m in [m for m in g.p if not g.p[m]]:
        del g.p[m]


def jetty_a(rng):
    """Dry-stone pier, 24 m out along +X, 3.4 m wide, flagged top at 1.2, weed below the tide line, mooring posts."""
    g = Geo()
    L, W, top, bot = 24.0, 3.4, 1.10, -3.25
    # three faces built from the sea bed up, seen as one wall round the head; the inner end meets the shore
    path = st.Path(st.rounded(np.array([(0, -W / 2), (L, -W / 2), (L, W / 2), (0, W / 2)], float), .45, k=8), ds=.03)
    H0 = top - bot
    size = lambda z: (.78, .50) if z < 1.6 else (.62, .42) if z < 3.2 else (.52, .34)  # noqa: E731
    f = X.Face(path.L, lambda s: H0 - .13 + .02 * np.sin(s * 1.7), rng, base=-.10, size=size, cell=.02, maxh=.50, big=.20, tries=120, slabby=.40)
    batter = .085
    place = X.OnPath(path, off=0.0, batter=batter, sign=1)
    k = Geo()
    f.build(k, lambda s, y, z: place(s, y + batter * H0 * .5, z) + [0, 0, bot], rng, X.BASALT, depth=(.45, .75), jut=.055, boost=1) if False else None

    class Low(X.OnPath):
        def __call__(self, s, y, z):
            return super().__call__(s, y, z) + [0, 0, bot]
    few(f, .022)
    pl = Low(path, off=batter * H0 * .55 - .12, batter=batter, sign=1)
    f.build(k, pl, rng, X.BASALT, depth=(.45, .75), jut=.055, boost=1)
    X.core(k, pl, path.L, H0 - .04, rng, back=.26, mat="ST_Trodden", res=.16, col=.35)
    k.paint(sea_paint())
    g.join(k)
    # the head and the flank below water lean on tumbled rock
    k = Geo()
    for i in range(70):
        s = rng.uniform(6, path.L - 6); p, t, n = path.at(np.array([s]))
        o = rng.uniform(.25, 1.1)
        w = rng.uniform(.45, 1.05)
        X.loose(k, (p[0] + n[0] * (o + batter * H0 * .5))[:2], w, rng, z=bot - .05 + max(0, .55 - o * .6), mix=X.BASALT, sink=.2)
    k.paint(sea_paint())
    g.join(k)
    tidal(g, rng)
    # flagged top over a rubble heart
    for i in range(0, 1):
        x, y = np.meshgrid(np.linspace(-.02, L - .1, 90), np.linspace(-W / 2 + .12, W / 2 - .12, 16), indexing="ij")
        z = top - .03 + .03 * NZ(np.stack([x, y, 0 * x], -1), 1.2, 3)
        st.sheet(g, "ST_Trodden", np.stack([x, y, z], -1), np.stack([x, y], -1) / st.tile("ST_Trodden"), .62, out=(0, 0, 1))
    x = .35
    k = Geo()
    while x < L - .1:
        d = rng.uniform(.50, .78)
        y = -W / 2 + .05
        while y < W / 2 - .12:
            w = rng.uniform(.52, .95)
            if W / 2 - .05 - (y + w) < .35:
                w = W / 2 - .05 - y
            R.slab(k, (x + d / 2 - .3 + rng.normal(0, .02), y + w / 2), d * 1.03, w * 1.02, .15, rng, z=top - .035 + rng.normal(0, .010), yaw=rng.normal(0, .035), mix=X.BASALT if rng.random() < .6 else X.ROCK, tilt=.012)
            y += w
        x += d
    k.paint(lambda P, N: (1 - .30 * smooth(np.abs(P[:, 1]), .9, .2) * np.clip(.4 + NZ(P, .7, 2), 0, 1))[:, None] * np.ones(3))      # trodden middle, wet
    g.join(k)
    # mooring posts: oak, rope-worn waist, one with a line made fast
    for i, x in enumerate((5.0, 13.0, 21.5)):
        for sd in (-1, 1):
            y = sd * (W / 2 - .34)
            h = 2.12 + rng.uniform(-.05, .07)
            B.log(g, (x, y, .2), (x + rng.normal(0, .03), y + rng.normal(0, .03), h), .25, .24, rng, TAR_, checks=5, col=tint(rng, .85, 1.0), taper=.10, bow=.006, wob=.05)
            packing(g, (x, y), rng, 5, .24, (.14, .24)) if False else None
            for a in rng.random(6) * 6.28:
                X.loose(g, (x + np.cos(a) * .22, y + np.sin(a) * .22), rng.uniform(.10, .18), rng, z=top + .06, sink=.2, mix=X.BASALT)
            if (i, sd) in ((0, -1), (1, 1), (2, 1), (2, -1)):
                n = 3.2
                a = np.linspace(0, 6.283 * n, int(70 * n))
                zz = 1.62 + a / 6.283 * .030 + .006 * np.sin(a * 1.3)
                q = np.stack([x + np.cos(a) * (.142 + .004 * np.sin(a * 2.1)), y + np.sin(a) * (.142 + .004 * np.cos(a * 1.7)), zz], 1)
                H.laid(g, q[::4], .028, HEMP if i % 2 else TROPE, rng, (.62, .56, .47) if i % 2 else (1, .95, .9), sides=12, fuzz=40, per=.45)
    H.rest(g, lambda k_: O.coil(k_, (5.75, -1.05, top + .07), rng, R0=.24, d=.026, turns=5, layers=3, mat=TROPE, tail=[(5.4, -1.2, 1.2), (5.15, -1.36, 1.45), (5.10, -1.42, 1.62)]))
    H.rest(g, lambda k_: O.coil(k_, (20.4, .85, top + .07), rng, R0=.21, d=.024, turns=5, layers=3, mat=HEMP, col=(.6, .55, .46), tail=[(20.9, 1.0, 1.18), (21.3, 1.25, 1.5), (21.42, 1.3, 1.66)]))
    # iron rings let into the wall, ladder of stones on one side: projecting steps
    for j in range(7):
        x0 = 16.6 + j * .27
        k = Geo()
        R.slab(k, (x0, -W / 2 - .02 - batter * (.1 + j * .22) * .4, ), .36, .62, .15, rng, z=top - .20 - j * .235, yaw=rng.normal(0, .05), mix=X.BASALT, tilt=.02)
        k.paint(sea_paint()); g.join(k)
    # weed on the stones between the tides
    q = []; cl = rng.random(3) * 50
    while len(q) < 130:                                                         # thick where it has a hold, bare between
        s = rng.uniform(1.0, path.L - 1.0); z = -.10 - 1.35 * rng.random() ** .9
        if NZ(np.array([[s * .9 + cl[0], z * 1.4, 0]]), 1.0, 2)[0] + .7 * smooth(np.array(z), -.2, -.8) < .05:
            continue
        p, t, n = path.at(np.array([s])); o = batter * H0 * .55 - .12 - batter * (z - bot) + .03
        q.append([*(p[0] + n[0] * o), z, n[0][0], n[0][1], 0])
    weed(g, rng, np.array(q), s=(.75, 1.5))
    return g


def netrack_a(rng):
    """Garnhjell: driftwood posts and props, long rails, nets hung to dry in their folds, floats and stones still on them."""
    g = Geo()
    ys = np.array([-6.0, -3.0, 0, 3.0, 6.0])
    tops = []
    for i, y in enumerate(ys):
        ln = rng.normal(0, .05, 2)
        post(g, 0, y, -.32, 3.16 + rng.uniform(-.05, .08), rng.uniform(.13, .16), rng, DW if i % 2 else LB, lean=ln, checks=4)
        tops.append(np.array([ln[0], y + ln[1], 3.0]))
        for s in (1, -1):                                              # raking props
            if s > 0 or i in (0, 2, 4):
                a = np.array([s * rng.uniform(1.25, 1.5), y + rng.normal(0, .12), -.22]); b = np.array([s * .07 + ln[0], y + ln[1] * .75 + .105, 2.38])
                e_ = b + norm(b - a) * .42; BD_ = Geo(); [BD_.p.setdefault(m__, []).append(v__) for m__, ps__ in g.p.items() for v__ in ps__ if np.ptp(np.asarray(v__[0])[:, 2]) > 2.2]; p_, q_, _ = H.lay(g, a, e_, .095, .09, rng, DW if s > 0 else LB, (0, -1, 0), on=BD_, checks=2, col=tint(rng, .6, .95)); m_ = H.touch(BD_, p_, q_, Z3); a = p_
                lash(g, m_, b - a, (0, 0, 1), .046, rng, turns=5, d=.013, r2=.07)
                X.loose(g, (a[0] * 1.03, a[1] + .14), .2, rng); X.loose(g, (a[0] * .93, a[1] - .15), .16, rng)
        packing(g, (0, y), rng, 6)
    y0, y1 = -6.75, 6.35
    # rails in two lengths, scarfed at the middle post
    RL = {}
    for z, x in ((3.02, .115), (1.55, .115)):
        for a, b, dz in ((y0, .35, 0), (-.35, y1, .075)):
            _, _, at_ = H.lay(g, (x + .04, a, z + dz * .2), (x + .04, b, z + dz), .10, .095, rng, DW, (-1, 0, 0), checks=3, col=tint(rng, .65, 1.0)); RL[(z, a > -1)] = at_
            for t in tops:
                if a + .1 < t[1] < b - .1 and not (abs(t[1]) < .3 and a > -1):
                    lash(g, at_(t[1]) - [.05, 0, 0], (0, 1, 0), (0, 0, 1), .05, rng, turns=5 if abs(t[1]) > .3 else 7, d=.014, r2=.072)
    # nets
    r0 = lambda y: RL[(3.02, y > .2)](y); r1 = lambda y: RL[(1.55, y > .2)](y)  # noqa: E731
    N.hung(g, r0(-5.7), r0(-3.25), rng, drop=2.0, rail=.05, ground=0, open_=.075, bar=.075, tie=.80, swag=.45)
    N.hung(g, r0(-2.75), r0(-0.45), rng, drop=1.05, over=.8, rail=.05, kind="old", open_=.11, bar=.07)
    N.hung(g, r0(0.35), r0(2.75), rng, drop=1.7, rail=.05, ground=0, open_=.07, bar=.08, kind="old", tie=.62, swag=.55)
    N.hung(g, r0(3.3), r0(5.6), rng, drop=1.3, over=1.05, rail=.05, open_=.11, bar=.075)
    N.hung(g, r1(-5.6), r1(-4.0), rng, drop=.7, over=.62, rail=.05, kind="pale", open_=.105, bar=.054)
    N.hung(g, r1(3.5), r1(5.2), rng, drop=.75, over=.7, rail=.05, kind="pale", open_=.115, bar=.058)
    # floats on a line over the lower rail, a heap, a cask with stones
    N.heap(g, (.85, .1, 0), .50, .34, rng, floats=9, stones=5, layers=4)
    H.rest(g, lambda k_: O.coil(k_, (.95, -1.35, .0), rng, R0=.23, d=.022, turns=5, layers=3, tail=[(1.3, -1.7, .02), (1.35, -2.1, .02)]))
    H.cask(g, At((.55, 6.62, -.02), (1, .2, 0)), rng, r=.31, h=.66, top="open", liquid=("HB_Tar", .55, 1.0), col=(.5, .8))
    grass(g, [(0, y, 0) for y in ys] + [(1.35, y, 0) for y in ys] + [(.55, 6.62, 0)], rng, 26, .24)
    return g


def fishes(g, rng, a, b, r, step=(.085, .14), kind="HB_DryCod", s=(.95, 1.25), pair=True, dens=.96, side=None, low=False):
    """Split cod in pairs, tied tail to tail over the pole a-b (fish.py); herring are threaded one by one."""
    if kind == "HB_DryCod":
        k = Geo(); n_ = H.CF.rail(k, np.random.default_rng(int(rng.integers(1 << 31))), a, b, r, step, (s[0] * .90, s[1] * .92), dens, rope=st.rope, low=low)
        a, b = np.asarray(a, float), np.asarray(b, float); L = np.linalg.norm(b - a); ax = (b - a) / L; at, off = [], []                  # a long pole is bowed: the fish hang where the wood runs
        for t in np.linspace(.03, .97, 13):
            f = BD.pole(g, a + ax * L * t, ax, .14, tol=.97, r=r)
            if f is not None:
                d = (f[2].max(0) + f[2].min(0)) / 2 - (a + ax * L * t); at.append(t); off.append(d - ax * (d @ ax))
        if at and np.abs(off).max() < .12:
            off = np.array(off)
            for ps in k.p.values():
                for i, v in enumerate(ps):
                    P = np.asarray(v[0], float); t = (P - a) @ ax / L; ps[i] = ((P + np.stack([np.interp(t, at, off[:, j]) for j in range(3)], 1)).astype("f4"),) + tuple(v[1:])
        g.join(k); return n_
    k = N_fish(kind)
    a, b = np.asarray(a, float), np.asarray(b, float)
    ax = norm(b - a); L = np.linalg.norm(b - a); q = np.cross(ax, Z3)
    x = .05
    while x < L - .04:
        if rng.random() < dens:
            tw = []
            for sd in ((1, -1) if pair else (rng.choice([-1, 1]),)):
                z = rng.uniform(*s)
                p = a + ax * (x + rng.normal(0, .008)) + q * sd * (r + .016)
                M = rotz(np.arctan2(ax[1], ax[0]) + (np.pi / 2 if rng.random() < .55 else -np.pi / 2) + rng.normal(0, .55)) @ tilt(rng.normal(0, .05), rng.normal(0, .05))
                M = M * [1, 1, 1]
                o = (N_dry(kind, int(rng.integers(12)), low) if kind != "HB_FreshCod" else k).moved(M * z, p - Z3 * (r * .2 + .045 * z))
                c = np.array([1, rng.uniform(.93, 1.0), rng.uniform(.84, 1.0)]) * rng.uniform(.55, 1.0)
                for m in o.p:
                    o.p[m] = [(v[0], v[1], v[2], np.clip(v[3] * c, 0, 1), v[4], v[5]) for v in o.p[m]]
                g.join(o)
                tw.append(p)
            t = np.linspace(-.65 * np.pi, .65 * np.pi, 9) if pair else np.linspace(-np.pi, np.pi, 13)
            c0 = a + ax * x
            st.rope(g, c0 + q * (np.sin(t) * (r + .0035))[:, None] + Z3 * (np.cos(t) * (r + .003))[:, None], .0032, HEMP, 5, (.55, .48, .38))
        x += rng.uniform(*step)


def tilt(a, b):
    ca, sa, cb, sb = np.cos(a), np.sin(a), np.cos(b), np.sin(b)
    return np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])


_F = {}


def lod(name):
    d = np.load(os.path.join(H.st.PR, "_cache", "harbour", "lod_" + name + ".npz"))
    return [[d[f"{k}{j}"] for k in "pnuct"] for j in range(len(d.files) // 5)]


def N_fish(kind):
    if kind not in _F:
        g = Geo()
        for P, Nn, uv, c, t in lod(dict(HB_DryCod="cod_dried", HB_DryHerring="herring_dried")[kind]):
            g.add(kind, P, t, uv, 1.0, Nn)
        _F[kind] = g
    return _F[kind]


_D = {}


def N_dry(kind, i, low=False):
    """No two fish dry alike: shrunk, twisted, curled at the belly, the flanks drawn in"""
    if low:                                                                     # for racks with hundreds of them
        if (kind, i, 1) not in _D:
            import qem
            _D[(kind, i, 1)] = qem.thin(N_dry(kind, i).moved(np.eye(3), (0, 0, 0)), {kind: .38}, maxerr=1e-5)
        return _D[(kind, i, 1)]
    if (kind, i) not in _D:
        r = np.random.default_rng(500 + i); g = Geo()
        tw, cu, th, wd, ln = r.normal(0, .75), r.normal(0, .035), r.uniform(.60, 1.0), r.uniform(.80, 1.12), r.uniform(.84, 1.10)
        for P, Nn, uv, c, t in lod(dict(HB_DryCod="cod_dried", HB_DryHerring="herring_dried")[kind]):
            P = np.array(P, float); L = -P[:, 2].min(); f = np.clip(-P[:, 2] / L, 0, 1)
            big = 1.0 if kind == "HB_DryCod" else .5
            P[:, 0] *= 1 + (wd - 1) * smooth(f, .1, .4); P[:, 1] *= 1 + (th - 1) * smooth(f, .1, .4)
            ph = np.arctan2(P[:, 1], P[:, 0])
            d = .006 * big * np.sin(3 * ph + i + 4 * f) * smooth(f, .2, .5) + .005 * big * np.sin(9 * f + i * 1.7 + ph)
            rad = np.maximum(np.hypot(P[:, 0], P[:, 1]), .004); P[:, :2] *= (1 + d / np.maximum(rad, .02))[:, None]
            P[:, 0] += cu * big * f ** 2 * 1.4 + .006 * np.sin(6 * f + i); P[:, 1] += cu * .6 * big * np.sin(f * 3.1)
            a = tw * f ** 1.5; ca, sa = np.cos(a), np.sin(a)
            P[:, 0], P[:, 1] = P[:, 0] * ca - P[:, 1] * sa, P[:, 0] * sa + P[:, 1] * ca
            P[:, 2] *= np.where(P[:, 2] < 0, ln, 1.0)
            # normals: averaged over welded points, so the seams stay closed
            key = np.round(np.asarray(P) * 1e5).astype(np.int64); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
            fn = np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]); N_ = np.zeros((inv.max() + 1, 3))
            for j in range(3):
                np.add.at(N_, inv[t[:, j]], fn)
            g.add(kind, P, t, uv, 1.0, norm(N_[inv]))
        _D[(kind, i)] = g
    return _D[(kind, i)]


def netrack_b(rng):
    """Hjell with a pent roof: cod in three heights, a slatted screen on the weather side (-X)."""
    g = Geo()
    ys = (-3.0, 0, 3.0)
    for y in ys:
        post(g, -.72, y, -.25, 2.98, .13, rng, LB, checks=4)
        post(g, .78, y, -.25, 2.62, .125, rng, DW if y else LB, checks=4)
        packing(g, (-.72, y), rng, 5); packing(g, (.78, y), rng, 5)
        _, _, at_ = H.lay(g, (-.95, y + .10, 2.95), (1.12, y + .10, 2.50), .10, .095, rng, LB, (0, -1, 0), checks=2, col=tint(rng, .6, .9))
        lash(g, at_(-.72, 0) - [0, .05, 0], (0, 0, 1), (1, 0, -.2), .062, rng, turns=5, d=.013, r2=.05); lash(g, at_(.78, 0) - [0, .05, 0], (0, 0, 1), (1, 0, -.2), .06, rng, turns=5, d=.013, r2=.05)
        for z in (.95, 1.62, 2.28):                                      # cross-pieces that carry the fish poles
            _, _, at_ = H.lay(g, (-.86, y - .10, z), (.93, y - .10, z + rng.normal(0, .01)), .075, .075, rng, DW, (0, 1, 0), checks=1, col=tint(rng, .6, .9))
            for x in (-.72, .78):
                lash(g, at_(x, 0) + [0, .04, 0], (0, 0, 1), (1, 0, 0), .06, rng, turns=4, d=.011, r2=.038)
        if y:
            s = np.sign(y)
            p_, q_, at_ = H.lay(g, (.66, y + s * .12, -.03), (.66, y - s * 1.9, 2.5), .07, .068, rng, DW, (1, 0, 0), checks=1, col=tint(rng, .6, .9))
            lash(g, at_(y) + [.035, 0, 0], (0, 0, 1), (0, -s * .6, .8), .058, rng, turns=4, d=.011, r2=.035)
    for z, xs in ((2.33, (-.42, -.05, .32)), (1.67, (-.45, -.05, .35)), (1.0, (-.42, .02, .42))):
        for x in xs:
            p, q = (x, -3.28, z + rng.normal(0, .006)), (x + rng.normal(0, .02), 3.28, z + rng.normal(0, .012))
            B.log(g, p, q, .052, .05, rng, DW, checks=1, col=tint(rng, .6, .95), taper=.15, bow=.01, nc=12)
            for a, b in ((-2.88, -.16), (.06, 2.88)):
                fishes(g, rng, (x, a, z), (x, b, z), .026, step=(.10, .165), dens=.93 if z > 1.2 else .75, low=True)
    # weather screen of split laths
    for z in (.45, 1.35, 2.25):
        B.log(g, (-.80, -3.1, z), (-.80, 3.1, z), .06, .055, rng, LB, checks=1, col=tint(rng, .6, .9), taper=.1)
    y = -3.02
    while y < 3.02:
        w = rng.uniform(.07, .115)
        z1 = 2.72 + rng.normal(0, .03)
        B.plank(g, (-.836, y + w / 2, .14 + rng.uniform(0, .10)), (-.836 + rng.normal(0, .003), y + w / 2 + rng.normal(0, .012), z1), w, .016, (-1, 0, 0), rng, SP, tint(rng, .62, 1.0), splits=1, wane=.005, ds=.12, nf=5)
        for z in (.45, 1.35, 2.25):
            B.trenail(g, (-.846, y + w / 2, z), (-1, 0, 0), rng, .008, .008)
        y += w + rng.uniform(.045, .075)
    # roof: boards from the high back to the low front, laid clinker along Y, weighted
    dirn = norm(np.array([2.07, 0, -.45])); up = np.array([.2125, 0, .977])
    e = np.array([-1.08, 0, 3.045])
    n = 8
    for i in range(n):
        c = e + dirn * (.14 + i * .27) + up * (.012 + (n - i) * .002 + .012)
        ylo, yhi = -3.36 + rng.normal(0, .02), 3.36 + rng.normal(0, .02)
        for a, b in ((ylo, .0 + rng.normal(0, .3)), (None, yhi)):
            if a is None:
                a = lastb + .005
            lastb = b
            B.plank(g, c + [0, a, 0], c + [0, b, 0], .30, .022, norm(up + dirn * .085), rng, H.HG if rng.random() < .6 else SP, tint(rng, .50, 1.0), splits=int(rng.integers(1, 3)), wane=.006, ds=.11)
    for y in (-2.4, -.2, 2.2):
        a, b = e + dirn * .1 + up * .062 + [0, y, 0], e + dirn * 2.05 + up * .062 + [0, y + .05, 0]
        B.log(g, a, b, .055, .05, rng, DW, checks=1, col=tint(rng, .6, .9))
    for i in range(9):
        p = e + dirn * rng.uniform(.3, 1.9) + [0, rng.uniform(-3.0, 3.0), 0]
        X.loose(g, p[:2], rng.uniform(.13, .22), rng, z=p[2] + .048, sink=.12)
    grass(g, [(-.72, y) for y in ys] + [(.78, y) for y in ys], rng, 26, .2)
    return g


def lathe(g, mat, c, prof, n=48, tl=None, col=1.0, wob=.003, away=None, seed=0, inner=None, M=None):
    """Turned or hammered vessel: prof (r, z) from the bottom outside up over the rim and down inside; true-size UVs. col may be a function of world points."""
    prof = np.asarray(prof, float)
    a = np.linspace(0, 2 * np.pi, n + 1)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))])
    T_ = np.gradient(prof, axis=0); nn = norm(np.stack([T_[:, 1], -T_[:, 0]], 1))
    P = np.stack([prof[:, :1] * np.cos(a), prof[:, :1] * np.sin(a), np.repeat(prof[:, 1:], n + 1, 1)], -1)
    Nn = np.stack([nn[:, :1] * np.cos(a), nn[:, :1] * np.sin(a), np.repeat(nn[:, 1:], n + 1, 1)], -1)
    P = P + Nn * (wob * NZ(P * 9 + seed, 1.0, 3))[..., None]
    if M is not None:
        P, Nn = P @ np.asarray(M).T, Nn @ np.asarray(M).T
    P = P + np.asarray(c, float)
    tl = tl or st.tile(mat)
    R0 = prof[:, 0].max()
    c_ = np.broadcast_to(col(P) if callable(col) else np.asarray(col, float), P.shape) if callable(col) or np.ndim(col) else np.full(P.shape, float(col))
    flat = np.abs(nn[:, 1]) > .75; flat = flat if mat not in (HW, "HB_Horn") else flat & False
    cut = [0] + [i for i in range(1, len(prof) - 1) if flat[i] != flat[i - 1]] + [len(prof) - 1]
    for i, j in zip(cut[:-1], cut[1:]):                                      # flat faces take the picture straight down, not in rays from the middle
        if j <= i:
            continue
        q = slice(i, j + 1)
        if flat[(i + j) // 2]:
            uv = np.stack([prof[q, :1] * np.cos(a), prof[q, :1] * np.sin(a)], -1) / tl + (.13 + .31 * seed) % 1
        else:
            uv = np.stack(np.broadcast_arrays(a[None] * R0 / tl, d[q, None] / tl), -1)
        st.sheet(g, mat, P[q], uv, c_[q], out=Nn[q])
    return P


def cauldron(g, c, R_, rng, H_=None, t=.010, sooty=1.0, bail=True, tar=None):
    """Iron pot raised from plates: rounded bottom, riveted belt, turned lip, lugs."""
    H_ = H_ or R_ * 1.05
    a = np.linspace(0, np.pi / 2, 16)
    out = [(R_ * np.sin(q) ** .8, -H_ * .62 * np.cos(q)) for q in a] + [(R_ * .995, H_ * .12), (R_ * .97, H_ * .27), (R_ * .955, H_ * .33), (R_ * 1.0, H_ * .372), (R_ * 1.035, H_ * .38)]
    inn = [(R_ * 1.03, H_ * .39), (R_ * .955, H_ * .365), (R_ * .955 - t, H_ * .30), (R_ - t, H_ * .05)] + [((R_ - t) * np.sin(q) ** .8, -(H_ * .62 - t) * np.cos(q)) for q in a[::-1]]
    out[0] = (.001, out[0][1]); inn[-1] = (.001, inn[-1][1])
    c = np.asarray(c, float)

    edge = lambda P: smooth((P[..., 2] - c[2]) / H_ + .10 * NZ(P * 5 / R_ * .5, 1.0, 3), .40, .08) * sooty  # noqa: E731

    def col(P):
        rust = np.clip(.5 + .8 * NZ(P * 7 + 9, 1.0, 3), 0, 1)
        return np.clip((1 - .84 * edge(P))[..., None] * (1 - rust[..., None] * np.array([0, .24, .36])), 0, 1)
    ib = next(k_ for k_, q_ in enumerate(out) if q_[1] > H_ * .05)                                               # sooted crust below the belt, bare and rusty iron above
    if sooty > .5:
        lathe(g, "HB_SootIron", c, out[:ib + 1], 72, col=lambda P: np.clip(.80 + .25 * NZ(P * 6, 1.0, 2), .4, 1)[..., None] * np.ones(3), wob=.0045); lathe(g, IRON, c, out[ib:] + inn, 72, col=col, wob=.0035)
    else:
        lathe(g, IRON, c, out + inn, 72, col=col, wob=.0035)
    z = c[2] + H_ * .10
    n = 34
    q = np.arange(n) / n * 6.283
    H.rivets(g, np.stack([c[0] + np.cos(q) * R_, c[1] + np.sin(q) * R_, np.full(n, z)], 1), np.stack([np.cos(q), np.sin(q), 0 * q], 1), .013, .009, rng, col=.7)
    for s in (0, np.pi):
        o = np.array([np.cos(s), np.sin(s), 0])
        H.ring(g, c + o * R_ * 1.05 + Z3 * (H_ * .40), np.cross(o, Z3), .055, .011, rng, sides=9)
    if bail:
        b = np.linspace(0, np.pi, 24)
        p = c + np.stack([np.cos(b) * R_ * 1.05, 0 * b, np.sin(b) * R_ * .85 + H_ * .43], 1)
        H.rod(g, p, .013, rng, sides=9)
    if tar:
        r_ = np.array([0, .3, .6, .85, .965, .985]) * R_
        zz = c[2] + H_ * tar
        a = np.linspace(0, 6.2832, 60)
        P = np.stack([c[0] + r_[:, None] * np.cos(a), c[1] + r_[:, None] * np.sin(a), zz + .006 * NZ(np.stack(np.broadcast_arrays(r_[:, None] * 5 * np.cos(a), r_[:, None] * 5 * np.sin(a), 0 * a), -1), 1.0, 2) + np.array([0, 0, 0, 0, .004, .02])[:, None]], -1)
        st.sheet(g, "HB_Tar", P, P[..., :2] / .5, 1.0, out=(0, 0, 1))
        def side(a, s0, s1, k=14):                                              # down the outside of the pot from the lip
            pf = np.array([(R_ * 1.036 + .002, H_ * .386)] + [(r_ + .003, z_) for r_, z_ in out[::-1]]); l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pf, axis=0), axis=1))]); t = np.linspace(s0, s1, k); r_, z_ = np.interp(t, l, pf[:, 0]), np.interp(t, l, pf[:, 1])
            aa = a + .006 * np.cumsum(rng.normal(0, .5, k)); p = c + np.column_stack([np.cos(aa) * r_, np.sin(aa) * r_, z_]); Tn = np.gradient(np.column_stack([r_, z_]), axis=0); n_ = norm(np.column_stack([np.cos(aa) * -Tn[:, 1], np.sin(aa) * -Tn[:, 1], Tn[:, 0]])); return p, n_ * np.where((n_ * np.column_stack([np.cos(aa), np.sin(aa), 0 * aa + .2])).sum(1) < 0, -1, 1)[:, None]
        for a_ in np.concatenate([rng.normal(-.85, .32, 13), rng.normal(2.2, .2, 5), rng.random(5) * 6.283]):
            p, n_ = side(a_, 0, rng.uniform(.18, .9) * R_ * .8); tarrun(g, p, n_, rng.uniform(.018, .060), rng)


def tarrun(g, p, n, w, rng, mat="HB_Tar"):
    """a run of tar on a surface: points p, normals n; a flat bead that thins out and ends in a drop"""
    k = len(p); t = np.linspace(0, 1, k); T_ = norm(np.gradient(p, axis=0)); S_ = np.cross(n, T_); W_ = w * np.interp(t, [0, .15, .5, .86, .95, 1], [1.25, 1.0, .62, .48, .72, .16]) * (1 + .22 * NZ(np.column_stack([t * 6, 0 * t + rng.random() * 90, 0 * t]), 1.0, 2)); h = W_ * np.interp(t, [0, .8, .95, 1], [.10, .20, .36, .1])
    a = np.linspace(0, np.pi, 9); P = p[:, None] + S_[:, None] * (np.cos(a)[None] * W_[:, None] / 2)[..., None] + n[:, None] * (np.sin(a)[None] * h[:, None] - .0015)[..., None]; N_ = norm(S_[:, None] * (np.cos(a)[None, :, None] * .35) + n[:, None] * (np.sin(a) + .12)[None, :, None])
    st.sheet(g, mat, P, np.stack([np.broadcast_to(np.cos(a) * w / 2, P.shape[:2]), np.broadcast_to((t * np.linalg.norm(np.diff(p, axis=0), axis=1).sum())[:, None], P.shape[:2])], -1) / .5 + rng.random(2), 1.0, out=N_)


def embers(g, c, R_, rng, n=60, h=.05, mat="HB_Embers", size=(.03, .075)):
    """a bed of broken charcoal"""
    c = np.asarray(c, float)
    for i in range(n):
        r = R_ * np.sqrt(rng.random()); a = rng.random() * 6.283
        lump(g, c + [np.cos(a) * r, np.sin(a) * r, h * (1 - (r / R_) ** 2) * rng.random() + .012], rng.uniform(*size), rng, mat)


def lump(g, c, s, rng, mat, col=1.0, flat=.7, long=1.4):
    from stones import icosphere
    v, f = icosphere(1)
    v = np.sign(v) * np.abs(v) ** .62
    v = v * s / 2 * [long, 1, flat] * (1 + .22 * NZ(v * 1.6 + rng.random(3) * 50, 1.0, 2))[:, None]
    q = norm(rng.normal(size=4)); w, x, y, z = q
    Mr = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    v = v @ Mr.T
    n = st.vnormals(v, f)
    p, nn, t, sd = st.split_box(v, n, f)
    q = p + rng.random(3)
    uv = np.where((sd == 0)[:, None], q[:, [1, 2]], np.where((sd == 1)[:, None], q[:, [0, 2]], q[:, :2])) / st.tile(mat)
    g.add(mat, p + c, t, uv, col, nn)


def fireplace(g, c, R_, rng, w=(.24, .34), n=None, soot=.35, ash=True, wood=5, coals=60, gap=None):
    """Ring of stones, blackened inward, ash and embers, charred billets."""
    c = np.asarray(c, float)
    a, da = rng.random() * 6.28, 0
    end = a + 6.283
    while a < end - .25:
        s = rng.uniform(*w)
        if gap is None or abs((a - gap + np.pi) % 6.283 - np.pi) > .45:
            k = Geo()
            X.loose(k, (0, 0), s, rng, sink=.22, yaw=a + 1.57)
            for m in k.p:
                q = []
                for v in k.p[m]:
                    W = v[0] + c + [np.cos(a) * R_, np.sin(a) * R_, 0]
                    inw = smooth(np.linalg.norm(W[:, :2] - c[:2], axis=1), R_ + .06, R_ - .12) * .8
                    cc = v[3] * (1 - (1 - soot) * inw)[:, None] * [1, .97, .94]
                    q.append((W, v[1], v[2], cc.astype("f4"), v[4], v[5]))
                k.p[m] = q
            g.join(k)
        a += (s * .98) / R_
    if ash:                                                                      # the bed: a photo-scanned patch of charcoal and ash, dished, its rim under the stones
        import scankit
        k = scankit.geo("charbed"); s_ = 2 * (R_ + .04) / .87; M = rotz(rng.random() * 6.28); q = k.moved(M, (0, 0, 0)); m = "HB_RealFire"
        P, N_, uv, cl, tr, w1 = q.p[m][0]; P = np.array(P, float); r = np.hypot(P[:, 0], P[:, 1]); P[:, 2] = (P[:, 2] - np.median(P[:, 2])) * .75 + .045 * (1 - (r / .43) ** 2) - .03 * smooth(r, .36, .43)
        P = P * [s_, s_, 1.0] + c + [0, 0, .012]; gy = np.clip(.5 + 1.1 * NZ(P * 3.1 + 5, 1.0, 3) + .5 * (1 - r / .4), 0, 1)[:, None] * .55
        g.add(m, P, tr, uv, np.clip(1 * (1 - gy) + gy * np.array([1.0, .98, .95]), 0, 1), None)
        n = 170; a_ = rng.random(n) * 6.283; rr = R_ * .92 * np.sqrt(rng.random(n))                       # white ash in flakes and crumbs
        for x, y in zip(np.cos(a_) * rr, np.sin(a_) * rr):
            lump(g, c + [x, y, .045 * (1 - (np.hypot(x, y) / R_) ** 2) + .002], rng.uniform(.008, .028), rng, "AshCharcoal", rng.uniform(.8, 1.0), flat=.45)
    if coals:
        embers(g, c + [0, 0, .055], R_ * .46, rng, int(coals * 1.3), mat="HB_Embers")
    for i in range(wood):
        q = i / max(wood, 1) * 6.283 + rng.normal(0, .25)
        o = np.array([np.cos(q), np.sin(q), 0]); L = rng.uniform(.80, 1.08) * R_
        burnt(g, rng, c + o * .05 + Z3 * rng.uniform(.11, .18), c + o * L + Z3 * rng.uniform(.07, .11), rng.uniform(.032, .044))


def burnt(g, rng, a, b, r):
    """a billet burning from its end a: bark and wood at b, alligatored char at a, grey ash skin between"""
    a, b = np.asarray(a, float), np.asarray(b, float); k = Geo(); TP.split_wood(k, rng, a, b - a, r, col=(.86, .82, .76)); D = (b - a) / np.linalg.norm(b - a); L = np.linalg.norm(b - a); m = "HB_RealWood"
    P, N_, uv, cl, tr, w1 = k.p[m][0]; P = np.array(P, float); t = (P - a) @ D / L; ax = a + D * (t * L)[:, None]
    z = smooth(t + .13 * NZ(P * 14 + 3, 1.0, 2), .86, .66)
    cr = np.abs(NZ(np.column_stack([t * L * 34, (P - ax) @ norm(np.cross(D, Z3)) * 22, (P - ax)[:, 2] * 22]), 1.0, 1))
    P = ax + (P - ax) * (1 - z * (.16 + .16 * np.clip(1 - cr * 3, 0, 1)) - .30 * smooth(t, .14, .0))[:, None]
    ash = z * smooth(NZ(P * 17 + 9, 1.0, 3), .25, .75) * .15
    c1 = np.asarray(cl) * (1 - z)[:, None] + z[:, None] * np.array([.032, .031, .031]); c1 = c1 * (1 - ash[:, None]) + ash[:, None]
    c1 = c1 * (1 - .5 * np.exp(-((z - .35) / .22) ** 2) * (z > .02))[:, None] ** [.7, 1, 1.25]                 # scorched brown where the fire is heading
    g.add(m, P, tr, uv, np.clip(c1, 0, 1), None)


def billet(g, a, b, d, rng, char=False, mat=LB, bark=True):
    k = Geo()
    B.log(k, a, b, d, d * .9, rng, mat, checks=2, col=tint(rng, .6, .9), taper=.05, nc=12)
    if char:
        a, b = np.asarray(a, float), np.asarray(b, float)

        def f(P, n=None, *q):
            t = np.linalg.norm(P - a, axis=1) / np.linalg.norm(b - a)
            z = 1 - .90 * smooth(t + .12 * NZ(P * 9, 1.0, 2), .85, .45)
            return z[:, None] * np.ones(3)
        for m in k.p:
            k.p[m] = [(v[0], v[1], v[2], (v[3] * f(v[0])).astype("f4"), v[4], v[5]) for v in k.p[m]]
    g.join(k)


def tarboiler_a(rng):
    """Iron cauldron on a sooted stone ring under a tripod; pole, dipper and three tar casks toward +X."""
    g = Geo()
    fireplace(g, (0, 0, 0), .80, rng, w=(.30, .42), wood=8, coals=110)
    # three upright hearth stones carry the pot
    for a in (.5, 2.6, 4.7):
        for z in (0, .19):
            X.loose(g, (np.cos(a) * .52, np.sin(a) * .52), .34, rng, z=z, sink=.06, yaw=a)
    cauldron(g, (0, 0, .70), .72, rng, H_=.80, tar=.16, bail=True)
    apex = np.array([0, 0, 3.0])
    for i, a in enumerate((.35, 2.45, 4.55)):
        f = np.array([np.cos(a) * 1.56, np.sin(a) * 1.56, -.05])                       # wide enough that every leg clears the lip by a hand
        d = norm(apex - f)
        o = np.array([np.cos(a + 1.57), np.sin(a + 1.57), 0]) * .055
        B.log(g, f + o * .3, apex + d * .34 + o, .095, .09, rng, DW if i else LB, checks=3, col=tint(rng, .55, .9), taper=.25, bow=.01)
        X.loose(g, f[:2] * 1.1, .18, rng)
    H.seizing(g, apex + [0, 0, -.02], Z3, .105, .13, .017, rng, col=(.55, .47, .37))
    H.seizing(g, apex + [0, 0, .06], (.3, .1, 1), .09, .06, .015, rng, col=(.5, .42, .33))
    # chain and hook down to the bail
    chain(g, apex - Z3 * .10, (0, 0, .70 + .80 * .43 + .72 * .85 + .015), rng, r=.007, pitch=.05)
    # stirring pole across the rim, dipper
    B.log(g, (-.30, -.06, .70), (.99, -1.43, 1.55), .05, .046, rng, HW, checks=1, col=tint(rng, .4, .6), taper=.1)
    for (x, y, r, h), top in zip(((2.35, .35, .30, .78), (3.0, -.55, .30, .80), (3.72, .30, .33, .84)), ("head", "head", "open")):
        H.cask(g, At((x, y, 0), (np.cos(x), np.sin(x), 0)), rng, r=r, h=h, top=top, col=(.32, .55), mat=H.HT if y < 0 else HW, liquid=("HB_Tar", .80, 1.0))
        for i in range(16 if top == "open" else 5):
            a = rng.random() * 6.283 if top == "open" else rng.normal(-1.2, .4); t = np.linspace(0, rng.uniform(.12, .62) * h, 12); b = r * (1 - .055 + .10 * np.sin(np.pi * np.clip(1 - t / h, 0, 1))) + .0035; hoop = sum(np.exp(-((1 - t / h - z_) / .018) ** 2) for z_ in (.05, .13, .30, .70, .87, .95)) * .011; aa = a + .006 * np.cumsum(rng.normal(0, 1, 12)); rr = b + hoop
            tarrun(g, np.column_stack([x + np.cos(aa) * rr, y + np.sin(aa) * rr, h - t + .001]), np.column_stack([np.cos(aa), np.sin(aa), 0 * aa]), rng.uniform(.012, .035), rng)
    GR.patch(g, rng, (3.3, .1), .62, .50, "HB_Tar", .012, res=.03, tufts=10) if False else None
    B.log(g, (2.2, .30, .80), (2.86, .55, .835), .03, .028, rng, HW, checks=0, col=tint(rng, .3, .45))
    lathe(g, HW, (2.14, .275, .765), [(.001, 0), (.05, .004), (.068, .03), (.07, .065), (.062, .066), (.058, .035), (.04, .014), (.001, .010)], 24, col=(.35, .3, .25), wob=.002)
    TP_split(g, rng, (-2.05, .30), 13, yaw=1.1)
    return g


_SET = {}


def settled(g, rng, pile, c=(0, 0), yaw=0.0, old=.65, keep=None):
    """billets as they came to rest in settle.py; most of them grey and dirty, a few fresh from the axe"""
    import json
    import scankit
    if not _SET:
        _SET.update(json.load(open(os.path.join(H.HERE, "settled.json"))))
    Y_ = rotz(yaw); T_ = np.array([c[0], c[1], 0]); m = "HB_RealWood"; V_ = []
    for k, M, p in _SET[pile]:
        if keep and not keep(np.array(p)):
            continue
        q = scankit.geo(k).moved(Y_ @ np.array(M), Y_ @ np.array(p) + T_); f = rng.random(); v = rng.uniform(.75, 1.12)
        t = np.array([.50, .58, .74]) * v * .84 if f < old * .5 else np.array([.60, .66, .76]) * v * .90 if f < old else np.array([.76, .77, .78]) * v * .95 if f < .92 else np.array([.94, .92, .88]) * v
        e = q.p[m][0]; P = e[0].astype(float); d = norm(Y_ @ np.array(M)[:, 2]); s_ = (P @ d); en = np.minimum(s_ - s_.min(), s_.max() - s_)[:, None]; mo = NZ(P * 16 + rng.random() * 30, 1.0, 2)[:, None]
        col = t * (1 - .22 * smooth(en, .012, 0) * (f < old)) * (1 + .16 * mo); col = np.where((mo > .42) & (f < old), col * [.62, .72, .60], col)                     # mould and weather on the cut ends
        g.p.setdefault(m, []).append((e[0], e[1], e[2], np.clip(e[3] * col, 0, 1).astype("f4"), e[4], e[5])); V_.append(P)
        if rng.random() < .45:                                                    # drying cracks: dark splits running in from the rim of the end
            for w in (s_.min(), s_.max()):
                E_ = P[np.abs(s_ - w) < .006]
                if len(E_) < 12:
                    continue
                o = E_.mean(0); sg = 1 if w > s_.mean() else -1; N_ = d * sg
                for _ in range(rng.integers(1, 4)):
                    r_ = E_[rng.integers(len(E_))]; u = r_ - o; u = u - d * (u @ d); L_ = np.linalg.norm(u)
                    if L_ < .018:
                        continue
                    n_ = norm(np.cross(u, d)); t_ = np.linspace(.12, .93, 6)[:, None]; mid = o + u * t_ + n_ * (.0006 * np.sin(t_ * 9 + rng.random() * 6)); hw = np.linspace(.0001, rng.uniform(.0004, .0012), 6)[:, None]
                    near = lambda Q: Q + N_ * (((E_[np.argmin(np.linalg.norm(Q[:, None] - E_[None], axis=2), 1)] - Q) @ N_) + .0011)[:, None]  # noqa: E731
                    Q = near(mid); st.sheet(g, "HB_PlankTar", np.stack([Q - n_ * hw, Q + n_ * hw], 1), np.stack([np.tile(t_, 2), np.tile([0, .02], (6, 1))], -1), .35, out=N_)
    return np.concatenate(V_) if V_ else np.zeros((0, 3))


def TP_split(g, rng, c, n=12, yaw=.4, L=.42):
    """a loose pile of split firewood"""
    settled(g, rng, "loose13" if n > 10 else "loose9", c, yaw, .45)


def chain(g, a, b, rng, r=.007, pitch=.055, sag=0.0, col=.8, pts=None):
    """Forged links, every second one turned"""
    P = np.asarray(pts, float) if pts is not None else st.catenary(np.asarray(a, float), np.asarray(b, float), sag, 24) if sag else np.linspace(np.asarray(a, float), np.asarray(b, float), 8)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    n = max(1, int(round(d[-1] / pitch)))
    s = (np.arange(n) + .5) / n * d[-1]
    C = np.stack([np.interp(s, d, P[:, k]) for k in range(3)], 1)
    T_ = norm(np.stack([np.interp(s + .01, d, P[:, k]) - np.interp(s - .01, d, P[:, k]) for k in range(3)], 1))
    lk = pitch / 2 + r * 1.05
    a_ = np.linspace(0, 2 * np.pi, 19)
    for i in range(n):
        M = frame(x=T_[i], y=(0, 0, 1) if abs(T_[i, 2]) < .8 else (1, 0, 0))
        u = M[:, 1] if i % 2 else M[:, 2]
        t = i * .9 + rng.normal(0, .2)
        w = lk * .60
        q = C[i] + (np.sign(np.cos(a_)) * np.abs(np.cos(a_)) ** .8 * lk)[:, None] * T_[i] + (np.sin(a_) * w)[:, None] * u
        st.tube(g, IRON, q, r, 6, np.array([1, .86, .76]) * col * rng.uniform(.8, 1.05), cap=False, tmat=IRON, uoff=rng.random())


TAR_ = H.HT


def tangent(c, p, r, side=1, ax=1):
    """point on a drum (middle c, along Y, radius r) from which a rope runs straight to p"""
    v = np.array([p[0] - c[0], p[2] - c[2]]); D_ = np.hypot(*v); a = np.arctan2(v[1], v[0]) + side * np.arccos(r / D_); return np.array([c[0] + np.cos(a) * r, c[1], c[2] + np.sin(a) * r])


def windlass(g, c, rng, half=.62, tw=.14, r=.10, to=None):
    """Barrel between two posts (their middles at y = +-half, tw thick): turned-down journals run in the posts' notches under iron straps, bars in its holes, ratchet and pawl, rope to point 'to'."""
    c = np.asarray(c, float); ax = np.array([0, 1.0, 0]); q = np.array([1.0, 0, 0]); hb = half - tw / 2 - .012; jr = .056
    B.log(g, c - ax * hb, c + ax * hb, r * 2, r * 2, rng, HW, checks=2, col=tint(rng, .6, .85), bow=0, wob=.02)
    for s in (-1, 1):
        B.log(g, c + ax * s * (hb - .05), c + ax * s * (half + tw / 2 + .075), jr * 2, jr * 2, rng, HW, checks=0, col=tint(rng, .5, .7), bow=0, wob=.01)              # the journal, through the post
        B.trenail(g, c + ax * s * (half + tw / 2 + .045) + Z3 * jr * .9, Z3, rng, .011, .05, mat=HW)                                                          # pin that keeps it from walking out
        for y in (half - tw / 2 - .006,):                                                                                                               # worn iron washer between drum and post
            H.ring(g, c + ax * s * y, ax, jr + .012, .007, rng, n=30, sides=6, col=.75)
        for o in (.40, .86):
            a = np.linspace(0, 6.2832, 41); C = c + ax * s * hb * o + np.outer(np.cos(a), q) * (r + .002) + np.outer(np.sin(a), Z3) * (r + .002)
            if s > 0 and o > .5:
                continue
            H.sweep(g, IRON, C, np.outer(np.cos(a), q) + np.outer(np.sin(a), Z3), np.repeat(ax[None], 41, 0), H.rrect(.006, .045, .001), .8, caps=False)
        for a in ((.45, 3.55) if s < 0 else (2.02,)):                           # bars left in the holes
            d = q * np.cos(a) + Z3 * np.sin(a); p = c + ax * s * hb * .63
            B.log(g, p - d * .06, p + d * .50, .042, .038, rng, HW, checks=0, col=tint(rng, .65, .9), taper=.12)
    n = 6; to = np.asarray(to if to is not None else c + [1.0, 0, 1.0], float); e = tangent(c, to, r + .016, -1); a1 = np.arctan2(e[2] - c[2], e[0] - c[0]); a = a1 - np.linspace(6.283 * n, 0, n * 24); y = np.linspace(-.12, .0, n * 24) + to[1] - c[1]
    y = np.linspace(-n * .036, 0, n * 24); R_ = r + .016
    H.laid(g, np.stack([c[0] + np.cos(a) * R_, c[1] + y, c[2] + np.sin(a) * R_], 1)[::2], .034, HEMP, rng, (.6, .53, .44), sides=12, fuzz=60, per=.4)
    m = 16; t = np.arange(m * 2 + 1) / (m * 2) * 6.2832; rr = np.where(np.arange(m * 2 + 1) % 2 == 0, r + .062, r + .030); yr = hb - .045
    ring_ = (np.outer(np.cos(t), q) + np.outer(np.sin(t), Z3))
    for s in (-.012, .012):
        o = c + ax * (yr + s); P = np.stack([o + ring_ * (r - .004), o + ring_ * rr[:, None]]); st.sheet(g, IRON, P, P[..., (0, 2)] / .3, .8, out=ax * np.sign(s))
    P = np.stack([c + ax * (yr + s) + ring_ * rr[:, None] for s in (-.012, .012)]); st.sheet(g, IRON, P, P[..., (0, 2)] / .3, .8, away=c + ax * yr)
    k = 5; p0 = c + ax * yr + (q * np.cos(t[k * 2 - 1]) + Z3 * np.sin(t[k * 2 - 1])) * (r + .036); pv = c + ax * yr + q * (-.115) + Z3 * .205                              # pawl: hangs on a pin in the post, its nose in a tooth
    H.bar(g, [pv - (p0 - pv) * .18, pv, (pv + p0) / 2 + Z3 * .012, p0], .026, .013, rng, up=Z3, taper=[.9, 1.1, 1, .6]); H.rod(g, [pv - ax * .022, c + ax * (half + .01) + q * (-.115) + Z3 * .205], .009, rng); H.rivets(g, [pv - ax * .022], [-ax], .015, .008, rng)
    return e


def slingframe_a(rng):
    """The net-thrower: a frame on an octagon turning sill. A twisted skein drives one arm; it throws a folded net with stone weights, nothing sharp."""
    g = Geo()
    Rr = 2.55
    oak = HW
    v = np.array([[np.cos(a) * Rr, np.sin(a) * Rr] for a in (np.arange(8) + .5) * np.pi / 4])
    for i in range(8):                                                   # the ring lies on flat stones, halved together at the corners
        a, b = v[i], v[(i + 1) % 8]; d = norm(np.append(b - a, 0))
        zz = .10 + .13 * (i % 2)
        B.beam(g, np.append(a, zz) - d * .17, np.append(b, zz) + d * .17, .22, .14, rng, mat=oak, col=tint(rng, .55, .85), checks=3)
        B.trenail(g, np.append(a, zz + .075 + .13 * (1 - i % 2) * 0), Z3, rng, .02, .02, mat=oak)
        X.loose(g, a * 1.0, .36, rng, z=-.02, top=.05, sink=.2)
    for i in range(8):
        a = np.arctan2(v[i][1], v[i][0])
        X.loose(g, v[i] * 1.08, .16, rng)
    # base frame on four blocks that ride the ring
    zb = .50
    for y in (-.62, .62):
        B.beam(g, (-2.55, y, zb), (2.05, y, zb), .20, .24, rng, mat=oak, col=tint(rng, .6, .9), checks=4)
        for x in (-2.2, 1.95) if True else ():
            pass
    for x in (-2.3, -.62, .70, 1.85):
        B.beam(g, (x, -.95, zb - .02), (x, .95, zb - .02), .18, .18, rng, mat=oak, col=tint(rng, .6, .9), checks=3)
        for y in (-.62, .62):
            for s in (-.045, .045):
                B.trenail(g, (x + s, y + s, zb + .125), Z3, rng, .014, .014, mat=oak)
    for x, y in ((-2.25, .72), (-2.25, -.72), (2.0, .85), (2.0, -.85)):
        B.beam(g, (x - .17, y, .335), (x + .17, y, .335), .20, .20, rng, mat=oak, col=tint(rng, .5, .8), checks=1)
    # A-frames and the padded stop beam
    ap = 2.42
    for y in (-.62, .62):
        for x0 in (-.42, 1.62):
            B.beam(g, (x0, y, zb + .05), (.66 + np.sign(x0 - .6) * .03, y * .97, ap), .13, .15, rng, mat=oak, col=tint(rng, .65, .95), checks=3)
        B.beam(g, (-.05, y, 1.32), (1.32, y, 1.32), .08, .11, rng, mat=oak, col=tint(rng, .65, .95), checks=1)
        H.seizing(g, (.65, y * .97, ap - .16), Z3, .16, .12, .016, rng, el=.62, other=(0, 1, 0), col=(.5, .43, .34))
        for x in (0.02, 1.25):
            B.trenail(g, (x, y + np.sign(y) * .075, 1.32), (0, np.sign(y), 0), rng, .016, .02, mat=oak)
    B.log(g, (.62, -.98, 2.40), (.62, .98, 2.40), .20, .20, rng, oak, checks=3, col=tint(rng, .7, .9))
    a = np.linspace(0, 6.283 * 15, 15 * 20)
    H.laid(g, np.stack([.62 + np.cos(a) * .118, (a / a[-1] - .5) * .56, 2.40 + np.sin(a) * .118], 1)[::2], .036, HEMP, rng, (.58, .50, .40), sides=12, fuzz=40, per=.45)
    # skein between iron-faced side beams at x = 0, its washers and turning bars
    zs = zb + .30
    for y in (-.62, .62):
        B.beam(g, (-.42, y, zs), (.42, y, zs), .19, .36, rng, mat=oak, col=tint(rng, .55, .8), checks=2)
        s = np.sign(y)
        a = np.linspace(0, 6.2832, 33)
        for r0, r1, o in ((.17, .10, .115),):
            P = np.stack([np.stack([np.cos(a) * r0, 0 * a + y + s * o, zs + np.sin(a) * r0], 1), np.stack([np.cos(a) * r1, 0 * a + y + s * (o + .012), zs + np.sin(a) * r1], 1)])
            st.sheet(g, IRON, P, P[..., (0, 2)] / .3, .85, out=(0, s, 0))
            P = np.stack([np.stack([np.cos(a) * r0, 0 * a + y + s * (o - .02), zs + np.sin(a) * r0], 1), np.stack([np.cos(a) * r0, 0 * a + y + s * o, zs + np.sin(a) * r0], 1)])
            st.sheet(g, IRON, P, P[..., (0, 1)] / .3, .7, away=(0, y, zs))
        H.rivets(g, [(np.cos(b) * .145, y + s * .118, zs + np.sin(b) * .145) for b in np.arange(6) * 1.047], np.repeat([[0, s, 0]], 6, 0), .011, .008, rng)
        H.bar(g, [(-.20, y + s * .145, zs - .05), (.20, y + s * .145, zs + .05)], .035, .035, rng, up=(0, s, 0))
    n = 26
    for i in range(n):                                                   # the skein: strands twisted between the washers, parted by the arm's foot
        a0 = i * 2.4; r = .082 * np.sqrt((i + .5) / n)
        t = np.linspace(-1, 1, 30)
        tw = a0 + 2.6 * t * np.abs(t) ** .3
        rr = r * (1 + .35 * np.exp(-(t / .18) ** 2))
        st.rope(g, np.stack([np.cos(tw) * rr, t * .74, zs + np.sin(tw) * rr], 1), .030, HEMP, 6, np.array([.62, .54, .44]) * rng.uniform(.75, 1.05))
    # the arm, wound back: 16 degrees up from level toward -X
    e = np.radians(15.5); d = np.array([-np.cos(e), 0, np.sin(e)])
    o = np.array([0, 0, zs])
    B.log(g, o - d * .16, o + d * 3.35, .17, .15, rng, oak, checks=3, col=tint(rng, .75, .95), taper=.35, bow=.004, p=3)
    for r in (.55, .8, 2.3, 2.9):
        H.seizing(g, o + d * r, d, .082 - .012 * r, .09, .012, rng, col=(.5, .43, .34))
    tip = o + d * 3.30
    H.bar(g, [tip - d * .15 + [0, 0, .062], tip + d * .06 + [0, 0, .066], tip + d * .12 + [0, 0, .12]], .03, .014, rng, up=(d[2], 0, -d[0]))
    # net cradle: a hide laced into a withy hoop, sagging under the folded net; the net's weights lie in the hide round it
    c = tip - d * .33 + [0, 0, .078]; ra, rb = .37, .42; dep = lambda e: .115 * (1 - e ** 2.2)                                                                       # noqa: E731   c: the bottom of the sag, resting on the arm
    zb_ = lambda X_, Y_: c[2] + .012 + .115 - dep(np.clip(np.hypot((X_ - c[0]) / ra, (Y_ - c[1]) / rb), 0, 1.3))  # noqa: E731
    hoop = lambda a, k=1.0, z=0.0: np.stack([c[0] + np.cos(a) * ra * k, c[1] + np.sin(a) * rb * k, c[2] + .127 + z + .012 * np.sin(2 * a + 1) + 0 * a], -1)  # noqa: E731
    a = np.linspace(0, 6.6, 90); st.tube(g, LB, hoop(a, 1.0 + .035 * smooth(a, 5.9, 6.5)[:, None] if False else 1.0, .016 * smooth(a, 6.0, 6.35)), .0135 * np.interp(a, [0, 6.6], [1.1, .8]), 8, H.withy(rng, .5, .7), cap=True, tmat="HB_LogEndC", uoff=.3)
    e_, a = np.meshgrid(np.linspace(0, 1, 26), np.linspace(0, 2 * np.pi, 97), indexing="ij"); nl = 22; pull = np.abs(np.sin(a * nl / 2)) ** 1.5                      # scalloped between its lace holes
    k = e_ * (.955 - .035 * pull * e_ ** 6); X_, Y_ = c[0] + np.cos(a) * ra * k, c[1] + np.sin(a) * rb * k
    Z_ = zb_(X_, Y_) + .010 * NZ(np.stack([X_ * 9, Y_ * 9, 0 * X_], -1), 1.0, 2) * (1 - e_) + .007 * np.cos(a * nl) * e_ ** 5 + .010 * np.sin(a * 5 + 1) * e_ ** 2 * (1 - e_)
    H.shell(g, "TarredLeather", np.stack([X_, Y_, Z_], -1), .006, np.stack([X_, Y_], -1) / .45, .95)
    lc = [];                                                                       # the lace: down through a hole, round the hoop, on to the next
    for i in range(nl + 1):
        a0 = 2 * np.pi * (i + .5) / nl; h_, r_ = hoop(np.array([a0]), .925)[0], hoop(np.array([a0]))[0]; h_[2] = zb_(h_[0], h_[1]); o = norm(r_ - h_)
        lc += [h_ + [0, 0, .010], r_ - o * .012 + [0, 0, .015], r_ + o * .017 + [0, 0, .004], r_ + o * .006 - [0, 0, .018], h_ - [0, 0, .012]]
    H.laid(g, H.spline(np.array(lc), .008), .0062, HEMP, rng, (.62, .54, .42), sides=7, per=.9, smooth_=False)
    for sg in (-1, 1):                                                             # two withies carry the hoop's sides from the arm
        p0 = tip - d * .78 + [0, sg * .045, .01]; p1 = hoop(np.array([2 * np.pi * .5 + sg * -1.75 + (0 if sg > 0 else 0)]))[0]; p1 = hoop(np.array([sg * 1.15]))[0] - [0, 0, .020]
        st.tube(g, LB, H.spline([p0 - d * .10, p0, (p0 + p1) / 2 + [0, sg * .05, -.02], p1, p1 + (p1 - p0) * .06], .03), .0125, 7, H.withy(rng, .5, .7), cap=True, tmat="HB_LogEndC", uoff=rng.random()); H.seizing(g, p1 + [0, 0, .010], norm(p1 - p0), .024, .04, .006, rng, tail=False, col=(.6, .5, .4))
    H.seizing(g, tip - d * .82, d, .06, .10, .010, rng, col=(.5, .43, .34))
    fl = lambda q: zb_(q[..., 0], q[..., 1]) + .006  # noqa: E731
    k = Geo(); N.heap(k, c + [0, 0, .02], .235, .16, rng, bar=.065, r=.0015, floats=0, stones=0, line=True, kind="old", squash=(1.0, 1.12), floor=(fl, c[0] - 1, c[0] + 1, c[1] - 1, c[1] + 1, .02)); g.join(k)
    V_ = np.concatenate([q_[0] for ps in k.p.values() for q_ in ps])
    for i in range(9):
        a0 = i / 9 * 6.283 + rng.normal(0, .10); rr = rng.uniform(.62, .74); p = c + [np.cos(a0) * ra * rr, np.sin(a0) * rb * rr, 0]; j = np.hypot(V_[:, 0] - p[0], V_[:, 1] - p[1]) < .025; p[2] = max(fl(p) + .026, np.quantile(V_[j, 2], .8) + .020 if j.any() else 0); N.sinker(g, p, rng, .043)
        q_ = V_[np.argmin(np.linalg.norm(V_ - (p + (c - p) * [.45, .45, 0] + [0, 0, .05]), axis=1))]; H.laid(g, H.spline([p + [0, 0, .018], p + (q_ - p) * .3 + [0, 0, .035], q_ - [0, 0, .004]], .01), .006, HEMP, rng, (.55, .47, .38), sides=7, per=.8, smooth_=False)
    # windlass at the tail: its posts stand on the side beams and are notched for the drum, an iron strap over each; the rope goes up to an eye round the arm
    wc = np.array([-2.35, 0, zb + .46])
    for y in (-.62, .62):
        B.beam(g, (-2.35, y, zb + .02), (-2.35, y, zb + .74), .30, .14, rng, up=(0, 1, 0), mat=oak, col=tint(rng, .6, .85), checks=2)
        for x in (-.16, .16):                                                      # tenon pegs and knees
            B.trenail(g, (-2.35 + x * .55, y + np.sign(y) * .075, zb + .20), (0, np.sign(y), 0), rng, .014, .02, mat=oak)
        a = np.linspace(-.35, np.pi + .35, 26); s = np.sign(y)
        for yy in (y + s * .078, y - s * .078):
            C = np.stack([wc[0] + np.cos(a) * .072, 0 * a + yy, wc[2] + np.sin(a) * .072], 1); H.sweep(g, IRON, C, np.stack([np.cos(a), 0 * a, np.sin(a)], 1), np.repeat([[0, 1.0, 0]], 26, 0), H.rrect(.026, .006, .001), .8); H.rivets(g, C[[2, 9, 16, 23]] + [0, (yy - y) * .04, 0], np.repeat([[0, np.sign(yy - y), 0]], 4, 0), .009, .006, rng)
        for x in (-1, 1):                                                          # braces along the side beam
            B.beam(g, (-2.35 + x * .36, y, zb + .10), (-2.35 + x * .10, y, zb + .46), .09, .08, rng, up=(0, 1, 0), mat=oak, col=tint(rng, .6, .85), checks=1) if x > 0 else None
    e_ = o + d * 2.52; under = e_ - np.array([-d[2], 0, -d[0]]) * -.0 - [0, 0, .075]
    te = windlass(g, wc, rng, to=under)
    H.seizing(g, e_, d, .06, .10, .030, rng, col=(.6, .53, .44), tail=False)
    H.laid(g, st.catenary(te, under + [0, 0, .035], .012, 14), .034, HEMP, rng, (.6, .53, .44), sides=12, fuzz=60, per=.4); H.seizing(g, te + (under - te) * .90, under - te, .017, .06, .007, rng, tail=False)
    # spare nets, weights, a handspike or two
    N.heap(g, (1.25, -1.62, .0), .42, .22, rng, floats=0, stones=9, bar=.085, r=.0015, kind="old")
    H.rest(g, lambda k_: O.coil(k_, (-.9, 1.45, 0), rng, R0=.22, d=.028, turns=5, layers=2, mat=HEMP, col=(.6, .53, .44)))
    B.log(g, (.2, 1.02, .02), (1.75, 1.32, .05), .05, .046, rng, HW, checks=1, col=tint(rng, .7, .9), taper=.15)
    grass(g, [(np.cos(a) * 2.72, np.sin(a) * 2.72) for a in np.arange(14) * .45], rng, 14, .2)
    return g


ISLES = dict(vardey=(0, -3600, 1500), lundr=(4300, 7000, 1200), hagey=(-2200, 9800, 1600), ketill=(13100, 17300, 1500), kistan=(-17900, 11000, 900), varpa=(11500, 10200, 900),
             mavastakkr=(8700, 10900, 500), saetrey=(-11000, 8600, 1400), skarfasker=(11800, -8200, 900), kaupangr=(17600, -5300, 1300), lyngey=(-15500, 8000, 1100))


def laced(g, Pfn, edge, frame_pts, rng, d=.0055, mat=HEMP, col=(.62, .54, .42), wrap=.05):
    """Thong through slits along the edge and round the frame: edge (n, 3) points, frame_pts (n, 3) nearest points on the frame's axis."""
    n_ = np.asarray(Pfn, float); edge, frame_pts = np.asarray(edge, float), np.asarray(frame_pts, float)
    pts = []
    for i, (e, f) in enumerate(zip(edge, frame_pts)):                          # drawn tight: straight runs, bent only round the pole
        j = min(i + 1, len(edge) - 1); st_ = frame_pts[j] - f; o = norm(f - e)
        a = np.linspace(.62, -.62, 9) * np.pi
        arc = f + st_ * np.linspace(.30, .70, 9)[:, None] + (o * np.cos(a)[:, None] + n_ * np.sin(a)[:, None]) * wrap * .96
        pts += [e + n_ * .009, e + n_ * .012 + o * .012] + list(arc) + [edge[j] - n_ * .009 + o * .010, edge[j] - n_ * .006]
    st.rope(g, np.array(pts), d, mat, 5, col)


def stickchart_a(rng):
    """A sealskin chart laced in an oak frame, the isles drawn on it in soot, sighting-sticks tied on in clusters. Faces +X."""
    g = Geo()
    W_, H_, z0, S = 2.8, 1.9, .55, 6.3e-5
    for y in (-W_ / 2 - .13, W_ / 2 + .13):
        B.log(g, (0, y, -.02), (0, y, z0 + H_ + .22), .105, .10, rng, HW, checks=3, col=tint(rng, .6, .85), taper=.05, bow=.006)
        p_, q_, _ = H.lay(g, (.03, y + np.sign(y) * .08, 1.70), (-.64, y + np.sign(y) * .08, -.03), .07, .066, rng, LB, (0, -np.sign(y), 0), checks=1, col=tint(rng, .6, .85)); m_ = p_ + (q_ - p_) * (-p_[0] / (q_[0] - p_[0]))
        lash(g, m_ - [0, np.sign(y) * .03, 0], (0, 0, 1), (.6, 0, 1.6), .050, rng, turns=5, d=.011, r2=.033)
        X.loose(g, (.10, y), .17, rng); X.loose(g, (-.12, y + .06), .15, rng); X.loose(g, (-.66, y), .16, rng)
    for z in (z0 - .12, z0 + H_ + .12):
        _, _, at_ = H.lay(g, (.05, -W_ / 2 - .30, z), (.05, W_ / 2 + .30, z), .085, .08, rng, HW, (-1, 0, 0), checks=2, col=tint(rng, .6, .85))
        for y in (-W_ / 2 - .13, W_ / 2 + .13):
            lash(g, at_(y) - [.04, 0, 0], (0, 0, 1), (0, 1, 0), .052, rng, turns=5, d=.012, r2=.042)
    # the skin, stretched: scalloped between its lacings
    nu, nv = 200, 136
    u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    ly, lz = 17, 12
    pul = rng.uniform(.45, 1.5, 40); sc = lambda t, n: .022 * pul[np.clip((t * n).astype(int), 0, 39)] * np.sin(np.pi * ((t * n) % 1)) ** .8  # noqa: E731
    du, dv = np.minimum(u, 1 - u), np.minimum(v, 1 - v)
    y = (u - .5) * W_ + np.where(u < .5, 1, -1) * sc(v, lz) * np.exp(-du / .035)
    z = z0 + v * H_ + np.where(v < .5, 1, -1) * sc(u, ly) * np.exp(-dv / .05)
    ten = .006 * np.exp(-dv / .10) * np.cos(2 * np.pi * u * ly) + .006 * np.exp(-du / .08) * np.cos(2 * np.pi * v * lz)
    q = np.stack([y * 1.6, z * 1.6, 0 * y], -1)
    x = .055 + ten + .012 * np.sin(np.pi * u) * np.sin(np.pi * v) + .005 * NZ(q, 1.0, 3)
    P = np.stack([x, y, z], -1)
    Y = lambda X_: X_ * S  # noqa: E731
    Zz = lambda Y_: z0 + H_ * .5 - (Y_ - 4600.0) * S  # noqa: E731
    H.shell(g, "HB_Chart", P, .004, np.stack([y / W_ + .5, (z - z0) / H_], -1), 1.0, mat2="RawHide", col2=np.array([.86, .72, .52]))                        # the drawing itself is a picture: mats2.py chart
    nx = np.array([1.0, 0, 0])
    k = (np.arange(ly + 1)) / ly
    for v_, zf in ((0, z0 - .12), (1, z0 + H_ + .12)):
        e = np.stack([0 * k + .055, (np.clip(k, .01, .99) - .5) * W_, 0 * k + z0 + v_ * H_ + (.012 if v_ == 0 else -.012)], 1)
        laced(g, nx, e, np.stack([0 * k + .03, e[:, 1], 0 * k + zf], 1), rng, wrap=.044)
    k = (np.arange(lz + 1)) / lz
    for u_ in (-1, 1):
        e = np.stack([0 * k + .055, 0 * k + u_ * (W_ / 2 - .012), z0 + np.clip(k, .02, .98) * H_], 1)
        laced(g, nx, e, np.stack([0 * k, 0 * k + u_ * (W_ / 2 + .13), e[:, 2]], 1), rng, wrap=.056)
    # sighting-sticks: thumb-long slips of wood with cut notches, tied through the hide where he was seen
    front = lambda yy, zz: .055 + .012 + .012  # noqa: E731
    for (cx, cy), n, pale in (((2200, 1800), 7, 0), ((-9000, 9800), 6, 0), ((12400, 8800), 5, 0), ((-15000, 9900), 4, 0), ((14800, -7000), 5, 0), ((9360, 10440), 9, 1), ((4200, 8900), 4, 0)):
        for i in range(n):
            a = rng.random() * 6.28; r = (.018 + .045 * rng.random()) * (1.25 if pale else 1)
            p = np.array([.083 + .004 * (i % 3), Y(cx) + np.cos(a) * r, Zz(cy) + np.sin(a) * r])
            d = norm(np.array([rng.normal(0, .05), np.cos(b := rng.normal(1.57, .45)), np.sin(b)]))
            Ls = rng.uniform(.10, .16)
            c = np.array([1, .95, .82]) if pale else np.array([.80, .66, .50]) * rng.uniform(.5, .8)
            B.plank(g, p - d * Ls / 2, p + d * Ls / 2, .016, .007, (1, 0, 0), rng, "FreshSplitWood" if pale else HW, c, splits=0, wane=.001, nf=4, ds=.03, endmat=HW, jag=.001)
            for j in range(rng.integers(3, 7)):
                m = p + d * (-.3 + .1 * j) * Ls + [.0036, 0, 0]
                w = np.cross(d, [1, 0, 0])
                st.tube(g, HW, [m - w * .0045 + d * .002, m + w * .0045 - d * .002], .0009, 4, .12, cap=False)
            st.rope(g, [p + [-.03, 0, 0], p + [.004, .008, 0], p + [.006, 0, .002], p + [.004, -.008, 0], p + [-.03, 0, 0]], .0022, TROPE, 4, .9)
    grass(g, [(0, -1.5), (0, 1.5), (-.6, 1.55), (-.6, -1.55)], rng, 16, .14)
    return g


def hide_a(rng):
    """A wet ox-hide on a pole frame, propped from behind; +X takes the sparks, the crew crouch at -X by their water tub."""
    g = Geo()
    W_, H_ = 2.6, 1.9
    lean = .16
    up = norm(np.array([-lean, 0, 1.0])); nx = norm(np.array([1.0, 0, lean]))
    O_ = np.array([.10, 0, .30])
    for y in (-1.40, 1.40):
        B.log(g, O_ + [0, y, 0] - up * .32, O_ + [0, y, 0] + up * 2.08, .09, .086, rng, LB, checks=2, col=tint(rng, .6, .9), taper=.12, bow=.008)
        a = O_ + [0, y, 0] + up * 1.62
        e_ = np.array([-1.36, y + np.sign(y) * .09, .0]); p_, q_, _ = H.lay(g, a + norm(a - e_) * .16 + [0, np.sign(y) * .07, 0], e_, .075, .07, rng, DW, (0, -np.sign(y), 0), checks=2, col=tint(rng, .6, .9)); m_ = p_ + (q_ - p_) * (.16 / np.linalg.norm(q_ - p_))
        lash(g, m_ - [0, np.sign(y) * .03, 0], up, norm(np.array([1.4, 0, 1.6])), .046, rng, turns=6, d=.012, r2=.038)
        X.loose(g, (-1.40, y), .2, rng)
    for h in (-.10, H_ + .10):
        _, _, at_ = H.lay(g, O_ + up * h + nx * .045 + [0, -1.56, 0], O_ + up * h + nx * .045 + [0, 1.56, 0], .078, .075, rng, LB, -nx, checks=2, col=tint(rng, .6, .9))
        for y in (-1.40, 1.40):
            lash(g, at_(y) - nx * .035, up, (0, 1, 0), .046, rng, turns=5, d=.012, r2=.04)
    # outline of an ox skin: neck up, four legs out to the corners, waisted flanks
    nu, nv = 150, 118
    u, v = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(-1, 1, nv), indexing="ij")
    a = np.arctan2(v, u)
    f_side = 1 - .17 * np.exp(-(v / .42) ** 2) - .06 * np.exp(-((np.abs(v) - .72) / .12) ** 2) + .02 * np.sin(v * 17)
    f_top = 1 - .13 * np.exp(-((np.abs(u) - .52) / .26) ** 2) + .03 * np.exp(-(u / .16) ** 2) + .012 * np.sin(u * 23)
    y = u * f_side * W_ / 2 * .985; h = H_ / 2 + v * f_top * H_ / 2 * .985
    q = np.stack([y * 1.3, h * 1.3, 0 * y], -1)
    bulge = -.10 * np.cos(u * 1.4) * np.cos(v * 1.4) + .020 * NZ(q, 1.0, 3)
    edge = smooth(np.maximum(np.abs(u), np.abs(v)), .90, 1.0)
    curl = .030 * edge * np.sin(9 * (u + v * 1.3)) + .012 * edge
    pull = .010 * np.cos(u * W_ / 2 * 24) * np.exp(-(1 - np.abs(v)) / .16) + .010 * np.cos(v * 23) * np.exp(-(1 - np.abs(u)) / .13)
    P = O_ + [0, 0, 0] + nx * (.05 + bulge + curl + pull)[..., None] + up * h[..., None] + np.stack([0 * y, y, 0 * y], -1)
    wetz = np.clip(.62 + .6 * NZ(np.stack([y * 5, h * .9, 0 * y], -1), 1.0, 3), 0, 1)               # water runs down in tongues
    hair = np.array([.50, .33, .21]) * (.75 + .35 * NZ(q * 2 + 7, 1.0, 3))[..., None]
    white = smooth(NZ(q * .75 + 19, 1.0, 3) + .10 * NZ(q * 9, 1.0, 2), .10, .34)[..., None]
    hair = hair * (1 - white) + np.array([.92, .86, .76]) * white                                      # brindled with a pale blaze
    hair = hair * (1 - .42 * wetz)[..., None] * (1 - .30 * edge)[..., None]
    sc = np.zeros_like(y)                                                                            # scorch marks
    for i in range(14):
        cy, ch, r = rng.uniform(-1.0, 1.0), rng.uniform(.3, 1.6), rng.choice([.012, .018, .03, .07])
        sc = np.maximum(sc, rng.uniform(.4, 1) * smooth(np.hypot((y - cy) * rng.uniform(.8, 1.3), h - ch) * (1 + .5 * np.clip(NZ(q * 9 + i, 1.0, 3), -1, 1)), r, r * .3))
    hair = hair * (1 - .88 * sc)[..., None]
    q2 = np.stack([y, h, 0 * y + 60], -1); mem = smooth(NZ(q2 * [3.2, 1.7, 1], 1.0, 4) + .5 * edge, .22, .42)[..., None]; vn = np.exp(-(np.abs(NZ(q2 * [1.9, 1.3, 1] + 30, 1.0, 2)) / .018) ** 2)[..., None]
    fl = np.array([1.0, .84, .66]) * np.ones(P.shape) * (1 - .30 * vn * np.array([.6, 1, .9])); fl = fl * (1 - mem) + mem * np.array([1.0, .93, .80]) * (1 + .10 * NZ(q2 * [14, 5, 1], 1.0, 2))[..., None]; scr_ = NZ(np.stack([y * 38, h * 2.2, 0 * y], -1), 1.0, 2)      # the flesh side: rags of fat and web the scraper has left, old veins, its strokes
    H.shell(g, "RawHide", P, .0055, np.stack([y, h], -1) / st.tile("RawHide"), np.clip(hair * .5, .03, 1), col2=np.clip(fl * (1 - .20 * wetz - .10 * np.clip(scr_, 0, 1))[..., None], 0, 1))
    # the hair itself: short, laid from the backbone outward and down, clotted where it is wet
    import furs
    cl = np.clip(.5 + .8 * NZ(np.stack([y * 16, h * 5, 0 * y], -1), 1.0, 2), 0, 1); e0 = np.cross(P[1, 0] - P[0, 0], P[0, 1] - P[0, 0]) @ nx
    lay = lambda p, N_: np.stack([0 * p[:, 1], np.tanh(p[:, 1] * 5) * .8 + .5 * NZ(p * 2.2, 1.0, 2), -.75 + .3 * NZ(p * 2.6 + 9, 1.0, 2)], 1)  # noqa: E731
    furs.coat(g, rng, P + nx * .006, np.clip(hair * 1.45, .02, 1), 15000, L=.036, W=.034, lay=lay, s=1 if e0 > 0 else -1, dens=1 - .8 * sc, uv=np.stack([y + .3 * h * np.sign(y), h], -1), mat="HB_FellMat", cmat="HB_FellCards", rows=(0, 1, 2), tile=.25, lift=(.03, .16))
    furs.coat(g, rng, P + nx * .007, np.clip(hair * 1.25, .02, 1), 5000, L=.050, W=.026, lay=lay, s=1 if e0 > 0 else -1, lift=(.05, .18), dens=cl * (.35 + wetz), cmat="HB_FellCards", rows=(2, 3))
    # lacing through slits, uneven, to the poles
    for sd, n in (("t", 13), ("b", 13), ("l", 9), ("r", 9)):
        i = np.linspace(4, (nu if sd in "tb" else nv) - 5, n).astype(int)
        E = P[i, -1] if sd == "t" else P[i, 0] if sd == "b" else P[0, i] if sd == "l" else P[-1, i]
        if sd in "tb":
            hh = H_ + .10 if sd == "t" else -.10
            F_ = O_ + up * hh + nx * .045 + np.stack([0 * i, E[:, 1], 0 * i], 1)
        else:
            t = (E - O_) @ up
            F_ = O_ + up * t[:, None] + [0, -1.40 if sd == "l" else 1.40, 0]
        for e, f in zip(E, F_):                                            # separate ties, some with loose ends
            o = norm(f - e); w = .046                                       # two parts drawn tight from the slit round the pole
            t_ = np.linspace(.66, -.66, 11) * np.pi; ax_ = np.cross(o, nx) * rng.normal(0, .012)
            arc = f + (o * np.cos(t_)[:, None] + nx * np.sin(t_)[:, None]) * w + ax_ * np.linspace(-1, 1, 11)[:, None]
            c = e - o * .010
            st.rope(g, np.vstack([c - nx * .008, c + nx * .010, c + nx * .012 + o * .012, arc, c - nx * .012 + o * .012, c - nx * .010, c + nx * .008]), .0055, HEMP, 5, np.array([.6, .52, .4]) * rng.uniform(.7, 1))
            if rng.random() < .6:
                k = f + nx * .05
                st.rope(g, H.spline([k, k + nx * .02 - Z3 * .03, k + nx * .015 - Z3 * rng.uniform(.06, .12)], .012), .005, HEMP, 4, np.array([.6, .52, .4]) * .8)
    # crew side: tub, dipper, mat of straw, hand grips
    H.cask(g, At((-.72, -.55, 0), (1, 0, 0)), rng, r=.30, h=.42, belly=-.10, staves=14, hoops=(.18, .78), top="open", liquid=("ST_Water", .72), col=(.5, .8), wet=1, handles=True)
    k = H.scan("wooden_bowl_01"); H.place(g, k, (-.72, -.52, .315), tilt(.15, .1), .62)
    straw(g, rng, (-.55, .55), .62, 260)
    grass(g, [(.10, -1.4), (.10, 1.4), (-1.36, 1.44), (-1.36, -1.44)], rng, 20, .15)
    return g


def straw(g, rng, c, R_, n, L=(.12, .34), z=.01, flat=.25, spread=1.0, col=.8, h=.03):
    """loose straw: long flat dead blades thrown down"""
    a = rng.random(n) * 6.283; r = R_ * np.sqrt(rng.random(n))
    p = np.column_stack([c[0] + np.cos(a) * r, c[1] + np.sin(a) * r, np.full(n, (c[2] if len(c) > 2 else 0) + z) + h * rng.random(n) * (1 - (r / R_) ** 2)])
    T.blades(g, rng, p, rng.random(n) * 6.283, rng.uniform(*L, n), rng.uniform(.0025, .0045, n), rng.uniform(1.25, 1.62, n), rng.uniform(-.1, .35, n), rng.choice(T.DEAD, n), 3, tint=.75, paint=col, ao=1.0)


def bundle(g, rng, a, b, rad, n, L=(.3, .5), col=1.0, core=True):
    """A straw bundle along a-b: hay in the mass with thousands of loose stems lying along it, combed toward b, a few astray. rad(t) or a number."""
    a, b = np.asarray(a, float), np.asarray(b, float); D = norm(b - a); f = rad if callable(rad) else (lambda t: 0 * t + rad); M = st.frame(x=D, z=Z3); L_ = np.linalg.norm(b - a)
    t = np.linspace(0, 1, 60); th = np.linspace(0, 2 * np.pi, 49); T_, A = np.meshgrid(t, th, indexing="ij"); s0 = rng.random() * 50; dr = lambda t_, a_: M[:, 1] * np.cos(a_)[..., None] + M[:, 2] * np.sin(a_)[..., None]  # noqa: E731
    rr = f(t)[:, None] * (.90 + .07 * NZ(np.stack([T_ * L_ * 3, np.cos(A) * 1.6 + s0, np.sin(A) * 1.6], -1), 1.0, 2) + .05 * np.sin(A * 7 + 2 * np.sin(T_ * 9)))
    P = a + (T_ * L_)[..., None] * D + dr(T_, A) * rr[..., None]; P[:, -1] = P[:, 0]
    tone = np.clip(.86 + .18 * NZ(P * 5, 1.0, 2), .4, 1)[..., None] * np.array([1, .96, .88]) * np.asarray(col)
    st.sheet(g, "HB_Hay", P, np.stack([A * .30, T_ * L_], -1) / st.tile("HB_Hay") + rng.random(2), np.clip(tone, 0, 1), out=dr(T_, A))
    t = rng.random(n); th = rng.random(n) * 6.283; o = dr(t, th); p = a + (t * L_)[:, None] * D + o * (f(t) * rng.uniform(.86, 1.0, n))[:, None]
    w = np.where(rng.random(n) < .12, .55, .16); d = norm(D + o * rng.uniform(-.02, .16, (n, 1)) + rng.normal(0, 1, (n, 3)) * w[:, None]); az = np.arctan2(d[:, 1], d[:, 0]); p0 = np.arccos(np.clip(d[:, 2], -1, 1))
    T.blades(g, rng, p, az, rng.uniform(*L, n) * .75, rng.uniform(.0022, .0048, n), p0, rng.uniform(-.1, .35, n), rng.choice(T.DEAD, n), 4, tint=rng.uniform(.6, 1.0, n), ao=1.0, paint=1.0, ao0=.8, aoh=.12)
    e = g.p["pl_grass"][-1]; q = np.asarray(e[0]); c_ = q - a; c_ = norm(c_ - (c_ @ D)[:, None] * D); g.p["pl_grass"][-1] = (e[0], norm(np.asarray(e[1]) * .45 + c_ * .8).astype("f4"), *e[2:])


def sailcloth(g, corners, rng, nu=60, nv=36, sag=.25, stripes=None, col=1.0, fixed="edge", steps=160, wind=(0, 0, 0), slack=1.03, seams=.62, hem=True, mat="HB_Sail", dirt=.25, fix_at=None):
    """Cloth hung between four corners (2 x 2 x 3) or a grid function, settled under its own weight; seams, hem, stains."""
    c = np.asarray(corners, float)
    u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    P = (c[0, 0] * ((1 - u) * (1 - v))[..., None] + c[1, 0] * (u * (1 - v))[..., None] + c[0, 1] * ((1 - u) * v)[..., None] + c[1, 1] * (u * v)[..., None])
    Lu, Lv = np.linalg.norm(c[1, 0] - c[0, 0]), np.linalg.norm(c[0, 1] - c[0, 0])
    s = H.Sim(thick=0, pad=.004); s.flat(-50)
    fx = np.zeros((nu, nv), bool)
    if fix_at:
        for i, j in fix_at:
            fx[int(round(i * (nu - 1))), int(round(j * (nv - 1)))] = True
    else:
        fx[:, 0] = fx[:, -1] = True; fx[0] = fx[-1] = True
    P0 = P + rng.normal(0, .004, P.shape)
    s.cloth(P0 * 1.0, fixed=fx.ravel(), rest=P * slack, bend=3e-4)
    s.f[0][:] = wind
    s.run(steps, 14, damp=1.4)
    Q = H.upgrid(s.x.reshape(nu, nv, 3), nu * 2 - 1, nv * 2 - 1)
    u, v = np.meshgrid(np.linspace(0, 1, nu * 2 - 1), np.linspace(0, 1, nv * 2 - 1), indexing="ij")
    cc = np.ones(u.shape + (3,)) * col
    if stripes:
        w, dye = stripes
        cc = np.where((((u * Lu) / w) % 2 < 1)[..., None], cc * dye, cc)
    sm = np.abs(((u * Lu / seams) + .5) % 1 - .5) * seams
    cc = cc * (1 - .22 * np.exp(-(sm / .008) ** 2))[..., None]
    n_ = NZ(Q * 1.7, 1.0, 3)
    cc = cc * (1 - dirt * np.clip(.35 + .9 * n_, 0, 1)[..., None] * np.array([.6, .8, 1.0])) * (1 - .25 * smooth(np.minimum(np.minimum(u, 1 - u) * Lu, np.minimum(v, 1 - v) * Lv), .06, 0))[..., None]
    H.shell(g, mat, Q, .003, np.stack([u * Lu, v * Lv], -1) / .45, np.clip(cc, 0, 1), col2=np.clip(cc * .9, 0, 1))
    if hem:
        for e in (Q[0], Q[-1], Q[:, 0], Q[:, -1]):
            st.rope(g, e[::2], .013, HEMP, 6, (.6, .52, .42))
    return Q


def stake(g, p, lean, rng, h=.55, d=.075, deep=.35):
    p = np.asarray(p, float); l = norm(np.asarray(lean, float))
    B.log(g, p - l * deep, p + l * h, d, d * .95, rng, LB, checks=2, col=tint(rng, .6, .9), taper=-.1, bow=.004)
    return p + l * h * .72


def decoy_a(rng):
    """A straw-and-sailcloth sham on poles: a long lashed body, two patched wings on a cross-pole, a rag of a tail. Crude on purpose."""
    g = Geo()
    z0 = 3.2
    nose, tail = np.array([2.6, 0, 3.45]), np.array([-3.4, 0, 3.12])
    body = lambda t: np.interp(t, [0, .12, .35, .6, .82, .93, 1], [.12, .22, .34, .36, .26, .20, .06])  # noqa: E731
    for x, d in ((1.35, .06), (-.15, .0), (-1.9, -.05)):
        for s in (-1, 1) if x == -.15 else (0,):
            top = np.array([x, 0, z0 + .16]); f = np.array([x + d * 3, s * .62, -.3])
            dd = norm(top - f)
            B.log(g, f, top + dd * .55, .115, .11, rng, LB, checks=3, col=tint(rng, .6, .95), taper=.15, bow=.015)
            packing(g, f, rng, 5, .2)
    bands = np.array([.035, .115, .175, .262, .335, .40, .487, .55, .642, .71, .80, .86, .935, .978])
    C = lambda t: tail + (nose - tail) * np.asarray(t)[:, None] + np.stack([0 * t, .035 * np.sin(t * 7), -.085 * np.sin(np.pi * t) ** 2 + .05 * np.sin(t * 11)], 1)  # noqa: E731
    at_, Rr, Ln = R3.sheafed(g, rng, C, body, bands, 12000, flare=.055)
    for i, t in enumerate(bands):                                               # tied with whatever was there: line, a twist of straw, a strip of sail
        a = np.linspace(0, 2 * np.pi * (1 if i % 3 == 1 else 3 if i % 3 == 2 else 5), 110); w = .017 * a / 6.283; q = at_(t + (w - w.mean()) / Ln + .002 * np.sin(a * 1.0 + i), a, 0 * a + .017)
        if i % 3 == 1:
            for k in range(14):
                o = rng.normal(0, 1, 3) * .008; R3.stems(g, (q[::3] + o + .006 * np.sin(np.linspace(0, 60, len(q[::3])) + k * .45)[:, None] * norm(q[::3] - C(np.array([t])))) [None], rng)
        else:
            H.laid(g, q[::2], .018 if i % 3 else .015, HEMP, rng, (.55, .46, .34), sides=7, per=.5)
        for s_ in (-1, 1) if i % 2 else (1,):
            e = at_(np.array([t]), np.array([rng.uniform(.6, 2.4)]), np.array([.008]))[0]; H.laid(g, H.spline([e, e + [.03, s_ * .03, .03], e + [.05, s_ * .07, -.02], e + [.06, s_ * .08, -.12]], .015), .010, HEMP, rng, (.55, .46, .34), sides=6, per=.6, fuzz=50)
    m = 260; tt, aa = rng.random(m), rng.normal(-np.pi / 2, .8, m); q0 = at_(tt, aa, 0 * tt - .02); l = rng.uniform(.10, .42, m)[:, None]; u = np.linspace(0, 1, 6); dr = np.column_stack([rng.normal(0, .5, m), rng.normal(0, .4, m), -rng.uniform(.4, 1.2, m)]); R3.stems(g, q0[:, None] + (norm(dr) * l)[:, None] * u[None, :, None] - Z3 * (l * .35)[:, None] * (u ** 2)[None, :, None], rng)         # what has worked loose hangs out below
    neck = nose + [.34, 0, .24]; R3.sheafed(g, rng, lambda t: H.spline([nose - [.22, 0, .10], nose + [.08, 0, .04], neck, neck + [.24, 0, .10]], .02)[np.linspace(0, len(H.spline([nose - [.22, 0, .10], nose + [.08, 0, .04], neck, neck + [.24, 0, .10]], .02)) - 1, len(t)).astype(int)], lambda t: np.interp(t, [0, .3, .7, 1], [.17, .165, .135, .12]), [.30, .62], 2600, L=(.2, .4), flare=.07)
    R3.sham_head(g, rng, (np.array([[.985, 0, .17], [0, 1, 0], [-.17, 0, .985]]), neck + [.10, .0, .07]))
    # wings: cloth on a cross-pole, a boom behind, patched
    xw, zc = .6, z0 + .32
    B.log(g, (xw, -6.45, zc + .42), (xw, .25, zc), .10, .095, rng, LB, checks=2, col=tint(rng, .6, .9), taper=-.35, bow=.02)
    B.log(g, (xw + .06, 6.45, zc + .42), (xw + .06, -.25, zc), .10, .095, rng, LB, checks=2, col=tint(rng, .6, .9), taper=-.35, bow=.02)
    [H.seizing(g, (xw + .03, y_, zc), (0, 1, 0), .085, .07, .014, rng) for y_ in (-.15, .15)]
    for s in (-1, 1):
        pole0 = lambda y_: np.array([xw + (0 if s < 0 else .06), y_, zc + .42 * (abs(y_) + .25) / 6.70])  # noqa: E731

        def pole(y_):                                                           # where the wood really runs: it is bowed
            f = BD.pole(g, pole0(y_), np.array([0, 1.0, 0]), .60, r=.05); return pole0(y_) if f is None else (f[2].max(0) + f[2].min(0)) / 2 * [1, 0, 1] + [0, y_, 0]
        t1 = pole(s * 6.3) - [.085, 0, .02]; r0 = pole(s * .48) - [.085, 0, .02]
        q1, q0 = np.array([-1.5, s * 5.2, zc - .05]), np.array([-2.05, s * .32, zc - .18])
        tm = Geo(); Q = sailcloth(tm, [[r0, q0], [t1, q1]], rng, 74, 34, slack=1.055, hem=False, fix_at=[(i, 0) for i in np.linspace(0, 1, 13)] + [(0, .5), (0, 1), (1, 1), (.5, 1), (.75, 1), (.25, 1)])
        for i in range(Q.shape[0]):                                             # the edge follows the pole
            Q[i, :14] += ((pole(Q[i, 0][1]) - [.085, 0, .02] - Q[i, 0]) * [1, 0, 1]) * (1 - smooth(np.arange(14), 0, 13))[:, None]
        R3.panels(g, rng, Q, 10, [(.66, .55, .40), (.42, .17, .11)] if s > 0 else [(.68, .58, .44), (.60, .52, .42), (.50, .43, .35)], tears=3)
        for i in np.linspace(0, Q.shape[0] - 1, 13).astype(int):               # robands: a hitch through the cloth and round the pole
            p, c_ = Q[i, 0], pole(Q[i, 0][1]); f_ = BD.pole(g, c_, np.array([0, 1.0, 0]), .22, r=.05); hx_, hz_ = (.052, .052) if f_ is None else np.ptp(f_[2], axis=0)[[0, 2]] / 2 + .0035; a = np.linspace(-2.5, 2.5, 22)
            q = c_ + np.stack([np.cos(a) * hx_, .006 * np.sin(a), np.sin(a) * hz_], 1); H.laid(g, np.vstack([p + [-.012, .004, .008], q[::-1], p + [-.012, -.004, -.010], p + [-.012, .004, .008], p + [-.03, .02, -.05]]), .009, HEMP, rng, (.55, .46, .34), sides=6, per=.6)
        e, own = Q[:, -1].copy(), np.random.default_rng(77 + s)
        cl = np.concatenate([v[0].reshape(-1, 3) for m_, ps in g.p.items() if "Sail" in m_ for v in ps if np.median(np.linalg.norm(np.cross(v[0][v[4][:, 1]] - v[0][v[4][:, 0]], v[0][v[4][:, 2]] - v[0][v[4][:, 0]]), axis=1)) > 1e-4]).astype(float)          # the cloth as it was sewn, not as it was planned
        for i in (0, Q.shape[0] // 4, Q.shape[0] // 2, 3 * Q.shape[0] // 4, Q.shape[0] - 1):
            c_ = cl[np.argmin(((cl - e[i]) ** 2).sum(1))]; inn = norm(Q[i, -4] - Q[i, -1]); ed_ = norm(Q[min(i + 1, len(Q) - 1), -1] - Q[max(i - 1, 0), -1])
            for o_ in (-.007, .007):                                            # an eye: two turns through a hole a finger's breadth inside the hem and round its edge
                H.ring(g, c_ + inn * .012 + ed_ * o_, ed_, .022, .0055, own, n=14, sides=6, mat=HEMP, col=.62)
            H.ring(g, c_ - inn * .016, norm(ed_ + inn * .4), .011, .0055, own, n=12, sides=6, mat=HEMP, col=.58)
            e[i] = c_ - inn * .012
        for i in (0, Q.shape[0] // 4, Q.shape[0] // 2, 3 * Q.shape[0] // 4, Q.shape[0] - 1):
            gp = np.array([e[i][0] - .55, e[i][1] * 1.02, 0.0])
            if i in (Q.shape[0] // 2, Q.shape[0] - 1):
                k = stake(g, gp, (-.3, 0, 1), rng)
                st.rope(g, st.catenary(e[i], k, .10, 12), .014, HEMP, 6, (.6, .52, .42))
            else:
                b = tail + (nose - tail) * .30 + [0, s * .25, -.1]
                st.rope(g, st.catenary(e[i], b, .06, 8), .010, HEMP, 5, (.6, .52, .42))
        for i in (Q.shape[0] // 3, 2 * Q.shape[0] // 3):                        # split withies sewn to the cloth
            q = Q[i, ::4] + [0, 0, .013]; H.rod(g, q, .010, rng, mat=LB, col=.75, sides=7)
            for j in range(1, len(q) - 1, 2):
                H.ring(g, q[j] - [0, 0, .004], norm(q[j + 1] - q[j - 1]), .0135, .0022, rng, n=12, sides=4, mat=HEMP, col=.6)
        gp = stake(g, (xw + .5, s * 6.42, 0), (.1, s * .4, 1), rng)
        pe = pole(s * 6.36); H.seizing(g, pe, (0, 1, 0), .047, .055, .016, own, HEMP, (.6, .52, .42))                      # three turns round the end of the pole, and down from its underside
        st.rope(g, st.catenary(pe - [0, 0, .050], gp, .15, 14), .016, HEMP, 7, (.6, .52, .42))
    # tail streamers
    for i, (y, l, w) in enumerate(((0, 2.75, .34), (-.16, 2.0, .22), (.17, 2.3, .20))):
        a = tail + [.2, y, -.02]
        Q = sailcloth(g, [[a + [0, -w / 2, 0], a + [0, w / 2, 0]], [a + [-l, -w * .25 + y, -.55 - .3 * i], a + [-l, w * .25 + y, -.45 - .3 * i]]], rng, 46, 8, slack=1.06, fix_at=[(0, 0), (0, 1), (0, .5)] + ([(1, .5)] if i == 0 else []), col=np.array([.8, .62, .46]) if i else np.array([.60, .24, .16]), hem=False, dirt=.5, steps=60 if i else 160, seams=9)
        R3.fray(g, rng, Q[-1], [-1, 0, -.4], .09, np.array([.8, .62, .46]) if i else np.array([.60, .24, .16]))
    k = stake(g, (-6.35, 0, 0), (-.35, 0, 1), rng)
    st.rope(g, st.catenary(tail + [-2.5, 0, -.5], k, .12, 12), .014, HEMP, 6, (.6, .52, .42))
    k = stake(g, (4.35, 0, 0), (.4, 0, 1), rng)
    st.rope(g, st.catenary(nose + [.05, 0, -.1], k, .16, 14), .018, HEMP, 7, (.6, .52, .42))
    R3.loose(g, rng, (-.4, 0), 3.0, 900, L=(.12, .45), h=.03, squash=.45)
    return g


def lurestake_a(rng):
    """The tether stake at the ring's middle: driven stake, soft halter line to +X with its padded loop, wooden floats on a line toward -X."""
    g = Geo()
    B.log(g, (.02, 0, -.32), (0, 0, .86), .135, .13, rng, DW, checks=4, col=tint(rng, .7, 1.0), taper=.08, bow=.006)
    for z in (.70,):
        H.seizing(g, (0, 0, z), Z3, .064, .07, .013, rng, col=(.62, .54, .44))
    packing(g, (0, 0), rng, 7, .21, (.13, .22))
    s = H.Sim(thick=.024, pad=.012)
    p = H.spline([(.07, 0, .70), (.45, .06, .40), (.9, .20, .06), (1.5, .30, .012), (2.1, -.05, .012), (2.7, -.18, .012), (3.1, .0, .012)], .02)
    s.rope(p, fixed=np.arange(len(p)) < 2)
    s.run(120, 12, damp=3)
    x = s.x
    H.laid(g, x[::2], .022, HEMP, rng, (.72, .65, .54), sides=13, fuzz=70)
    c = x[-1] + [.17, 0, .035]
    a = np.linspace(0, 6.2832, 30)                                       # halter: the loop wrapped in fleece
    q = c + np.stack([-np.cos(a) * .17, np.sin(a) * .15, .02 * np.sin(2 * a) - .008], 1)
    H.seizing(g, x[-1] + [.004, 0, .012], (1, 0, .25), .024, .055, .009, rng, col=(.62, .54, .44))
    H.laid(g, H.spline([x[-6], x[-1] + [0, 0, .008], q[0] + [.004, 0, .003]], .01), .022, HEMP, rng, (.72, .65, .54), sides=12)
    H.laid(g, q, .022, HEMP, rng, (.72, .65, .54), sides=12)
    r = .030 + .008 * NZ(q * 30, 1.0, 2)
    import furs
    st.tube(g, "HB_WoolMat", q[4:-3], r[4:-3], 12, (.72, .66, .56), cap=True, wob=.12)
    m_ = 420; i_ = rng.integers(4, len(q) - 3, m_); T_ = norm(np.gradient(q, axis=0))[i_]; o_ = rng.normal(size=(m_, 3)); o_ = norm(o_ - T_ * (o_ * T_).sum(1)[:, None]); D_ = T_ * rng.choice([-1, 1], m_)[:, None] + np.cross(T_, o_) * rng.normal(0, .8, (m_, 1)) - Z3 * .3
    furs.cards(g, rng, q[i_] + o_ * (r[i_] * .92)[:, None] + T_ * rng.normal(0, .004, (m_, 1)), o_, D_, rng.uniform(.025, .05, m_), rng.uniform(.016, .030, m_), (1, 2, 3), lift=rng.uniform(.3, .8, m_), droop=.9, col=np.clip(np.array([.94, .88, .78]) * rng.uniform(.8, 1.08, (m_, 1)), 0, 1))
    for i_ in (4, len(q) - 4):
        H.seizing(g, q[i_], norm(np.gradient(q, axis=0))[i_], .020, .03, .005, rng, mat=LEA_ if False else "TarredLeather", col=.95)
    # float line lying on the turf
    p = H.spline([(-.07, .02, .62), (-.5, .05, .25), (-1.0, .12, .02), (-2.2, -.25, .015), (-3.4, .10, .015), (-4.8, -.15, .015), (-6.2, .05, .015)], .02)
    s = H.Sim(thick=0, pad=.010); s.rope(p, fixed=np.arange(len(p)) < 2); s.run(100, 12, damp=3)
    x = s.x
    H.laid(g, x[::2], .018, TROPE, rng, (1, .95, .9), sides=12, fuzz=40)
    for i, t in enumerate((.24, .42, .60, .78, .965)):
        k = int(t * (len(x) - 1)); d = x[min(k + 6, len(x) - 1)] - x[max(k - 6, 0)]
        block_float(g, x[k] + [0, 0, .075], d, rng, L=.36, w=.19)
    grass(g, [(0, 0)] + [(np.cos(a) * .3, np.sin(a) * .3) for a in range(6)], rng, 24, .16)
    return g


def block_float(g, p, d, rng, L=.36, w=.19, mat=DW):
    """A buoy hewn from a log end: chamfered shoulders, a groove at each end for its line."""
    M = frame(x=np.asarray(d, float) * [1, 1, .2], z=Z3)
    s = np.array([-.5, -.47, -.42, -.33, -.30, -.28, -.25, -.15, 0, .15, .25, .28, .30, .33, .42, .47, .5])
    r = np.array([.20, .30, .37, .42, .36, .36, .45, .49, .5, .49, .45, .36, .36, .42, .37, .30, .20]) * w
    th = np.arange(20) / 20 * 6.2832
    pr = np.stack([np.cos(th), np.sin(th)], 1)[None] * (r[:, None] * (1 + .035 * np.cos(4 * th) + .02 * H.nz(s[:, None] * 6, th * 1.5)))[..., None]
    n = len(s)
    H.sweep(g, mat, np.asarray(p, float) + (s * L)[:, None] * M[:, 0], np.repeat(M[:, 1][None], n, 0), np.repeat(M[:, 2][None], n, 0), pr, tint(rng, .55, .95), uoff=rng.random(2), capmat=EG)
    for e in (-.285, .285):
        H.seizing(g, np.asarray(p) + M[:, 0] * e * L, M[:, 0], w * .37, .03, .011, rng, mat=TROPE, col=(1, .95, .9))


def pulley(g, p, d, rng, s=1.0, axle=(0, 1, 0)):
    """Rope-stropped wooden block with its sheave"""
    M = frame(z=np.asarray(d, float) * -1, y=axle)
    p = np.asarray(p, float)
    k = Geo()
    for sd in (-1, 1):
        t = np.linspace(-1, 1, 15)
        C = np.stack([0 * t, 0 * t + sd * .034, t * .115], 1)
        pr = np.stack([np.array([.055, .055, -.055, -.055])[None] * np.sqrt(np.clip(1.05 - t ** 4, .02, 1))[:, None], np.array([-.012, .012, .012, -.012])[None] * np.ones((15, 1))], -1)
        H.sweep(k, HW, C, np.repeat([[1.0, 0, 0]], 15, 0), np.repeat([[0, 1.0, 0]], 15, 0), pr, tint(rng, .5, .8), uoff=rng.random(2))
    lathe(k, HW, (0, 0, 0), [(.001, -.018), (.046, -.018), (.046, -.012), (.036, 0), (.046, .012), (.046, .018), (.001, .018)], 24, col=.6, M=np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]))
    H.rod(k, [(0, -.052, 0), (0, .052, 0)], .009, rng)
    a = np.linspace(0, 6.2832, 34)
    st.rope(k, np.stack([np.sin(a) * .062, 0 * a, np.cos(a) * .128 + .012], 1), .016, TROPE, 7, (1, .95, .9))
    H.seizing(k, (0, 0, .15), Z3, .014, .04, .006, rng, mat=TROPE, col=(1, .95, .9))
    g.join(k.moved(M * s, p))


def dropspar_a(rng):
    """Moored float of three logs carrying a 9 m spar that leans to +X with a block at its head; the drop-net hangs between two of these."""
    g = Geo()
    for i, y in enumerate((-.40, 0, .40)):
        B.log(g, (-1.95 + .1 * i, y, .02), (1.45 + .08 * i, y + rng.normal(0, .02), .02), .40 + (.05 if i == 1 else 0), .38, rng, TAR_ if i == 1 else DW, checks=4, col=tint(rng, .6, .85), taper=.12, wob=.06)
    for x in (-1.45, .15, 1.15):
        B.log(g, (x, -.64, .245), (x + rng.normal(0, .02), .64, .245), .12, .115, rng, LB, checks=2, col=tint(rng, .6, .85), taper=.08)
        for y in (-.40, 0, .40):
            t = np.linspace(0, 6.283 * 3, 60)
            H.laid(g, np.stack([x + np.sign(np.cos(t)) * np.abs(np.cos(t)) ** .5 * .085 + t * .0, y + np.sin(t) * .20 * 0 + np.cos(t) * .0 + (t / 18.85 - .5) * .10, .10 + np.sin(t) * .235], 1)[::2], .022, TROPE, rng, (1, .95, .9), sides=9, per=.45)
    foot, head = np.array([-.35, 0, .12]), np.array([1.2, 0, 9.0])
    B.log(g, foot, head, .20, .19, rng, HW, checks=5, col=tint(rng, .75, .95), taper=.45, bow=.004, nc=22)
    d = norm(head - foot)
    for s in (-1, 1):                                                      # step cleats and knees
        B.plank(g, (-.62, s * .15, .33), (.16, s * .15, .36), .16, .07, (0, 0, 1), rng, HW, tint(rng, .6, .85), splits=0, endmat=HW)
        B.log(g, (.62, s * .41, .185), foot + d * 1.75 + [0, s * .06, 0], .09, .085, rng, LB, checks=1, col=tint(rng, .6, .9), taper=.1)
    H.seizing(g, foot + d * 1.68, d, .115, .16, .018, rng, mat=TROPE, col=(1, .95, .9))
    H.seizing(g, foot + d * .42, d, .125, .12, .02, rng, mat=TROPE, col=(1, .95, .9))
    top = foot + d * (np.linalg.norm(head - foot) - .22)
    H.seizing(g, top, d, .062, .12, .016, rng, mat=TROPE, col=(1, .95, .9))
    pulley(g, top + [.17, 0, -.16], (.25, 0, -1), rng)
    st.rope(g, [top + [.05, 0, 0], top + [.12, 0, -.03], top + [.155, 0, -.03]], .016, TROPE, 6, 1.0)
    # halyard: from the block down to a cleat on the spar, coil on the raft
    b = top + [.19, 0, -.20]
    c = foot + d * 1.25 + [.13, 0, 0]
    H.laid(g, st.catenary(b + [-.02, 0, 0], c, .10, 24), .020, HEMP, rng, (.55, .48, .38), sides=9, per=.5)
    B.log(g, c + [0, -.14, .0], c + [0, .14, .0], .035, .035, rng, HW, checks=0, col=tint(rng, .6, .8))
    a = np.linspace(0, 6.283 * 4, 90)
    st.rope(g, np.stack([c[0] + .03 + .018 * np.sin(2 * a) + a * .0008, c[1] + np.cos(a) * .09, c[2] + np.sin(2 * a) * .045], 1), .018, HEMP, 6, (.55, .48, .38))
    H.rest(g, lambda k_: O.coil(k_, (-1.05, .15, .235), rng, R0=.20, d=.020, turns=5, layers=2, mat=HEMP, col=(.55, .48, .38)))
    # backstays to the raft's tail
    for y in (-.45, .45):
        H.laid(g, st.catenary(top + [-.04, 0, .02], (-1.45, y, .30), .06, 24), .022, TROPE, rng, (1, .95, .9), sides=9, per=.5)
        H.seizing(g, (-1.45, y, .245), (0, 1, 0), .066, .07, .015, rng, mat=TROPE, col=(1, .95, .9))
    H.laid(g, st.catenary((-1.75, 0, .05), (-3.96, 0, -1.95), .35, 24), .030, TROPE, rng, (.8, .85, .7), sides=10, per=.45)

    def wet(P, N):
        w = smooth(P[:, 2] + .03 * NZ(P * 3, 1.0, 2), .10, -.02)
        gr = np.exp(-((P[:, 2] - .02) / .07) ** 2)
        return np.clip((1 - .5 * w)[:, None] * (1 - gr[:, None] * [.25, .02, .35]), .05, 1)
    g.paint(wet)
    T_ = [(-.9 + rng.uniform(-1, 2.2), s * .60, -.03, 0, s, 0) for s in (-1, 1) for _ in range(9)]
    weed(g, rng, np.array(T_, float), s=(.3, .6))
    return g


def curtainpost_a(rng):
    """14 m pole stepped in a cairn, three guys to stakes 6 m out on the -X side, a block at the head on +X for the net curtain's hauling line."""
    g = Geo()
    # two-part pole: a pine mast fished at mid height
    B.log(g, (0, 0, -.1), (0, 0, 7.9), .30, .29, rng, LB, checks=6, col=tint(rng, .75, 1.0), taper=.18, bow=.006, nc=24)
    B.log(g, (.0, .20, 6.35), (.02, .02, 14.0), .22, .21, rng, LB, checks=6, col=tint(rng, .75, 1.0), taper=.45, bow=.003, nc=22)
    for z in (6.6, 7.1, 7.6):
        H.seizing(g, (0, .10, z), Z3, .145, .16, .020, rng, el=1.0, mat=TROPE, col=(1, .95, .9))
        q = np.linspace(0, 6.283 * 6, 110)
        H.laid(g, np.stack([np.cos(q) * .16, .10 + np.sin(q) * .235, z + (q / q[-1] - .5) * .17], 1)[::2], .024, TROPE, rng, (1, .95, .9), sides=9, per=.45)
    # cairn
    k = Geo()
    n = 0
    for lay, (r, z) in enumerate(((.95, 0), (.78, .20), (.62, .40), (.48, .59), (.36, .76))):
        m = int(6.283 * r / .30)
        for i in range(m):
            a = i / m * 6.283 + lay * .4 + rng.normal(0, .05)
            X.loose(k, (np.cos(a) * r, np.sin(a) * r), rng.uniform(.30, .46), rng, z=z, sink=.12, yaw=a + 1.57)
        for i in range(m // 2):
            a = rng.random() * 6.28; X.loose(k, (np.cos(a) * r * .6, np.sin(a) * r * .6), rng.uniform(.22, .34), rng, z=z, sink=.1)
    g.join(k)
    for i in range(12):
        a = rng.random() * 6.28; r = rng.uniform(1.1, 1.6); X.loose(g, (np.cos(a) * r, np.sin(a) * r), rng.uniform(.10, .26), rng)
    top = np.array([.02, .02, 13.55])
    H.seizing(g, top, Z3, .075, .16, .018, rng, mat=TROPE, col=(1, .95, .9))
    for i, a in enumerate((np.pi, np.pi - .92, np.pi + .92)):
        p = np.array([np.cos(a) * 5.95, np.sin(a) * 5.95, 0])
        s = stake(g, p, (np.cos(a) * .45, np.sin(a) * .45, 1), rng, h=.62, d=.11, deep=.5)
        X.loose(g, p[:2] * .97 + [.05, .12], .26, rng); X.loose(g, p[:2] * 1.02 - [.05, .14], .22, rng)
        e = s + norm(top - s) * .75                                      # deadeye tackle near the stake
        H.laid(g, st.catenary(top, e, .25, 30), .026, TROPE, rng, (1, .95, .9), sides=9, per=.55)
        q = np.linspace(0, 1, 40)
        for o in (-.018, .0, .018):
            t = norm(np.cross(top - s, Z3))
            st.rope(g, [s + t * o, e + t * o * .6], .014, HEMP, 6, (.55, .48, .38))
        H.seizing(g, s, (np.cos(a) * .45, np.sin(a) * .45, 1), .055, .06, .014, rng, col=(.55, .48, .38))
        H.seizing(g, e, top - s, .022, .10, .008, rng, col=(.55, .48, .38))
    arm = np.array([.95, 0, 13.62])
    B.log(g, (-.18, .0, 13.40), arm, .11, .10, rng, HW, checks=1, col=tint(rng, .7, .9), taper=.2)
    lash(g, (.10, .0, 13.44), Z3, (1, 0, .2), .075, rng, turns=5, d=.016, r2=.055)
    pulley(g, arm + [-.06, 0, -.26], (0, 0, -1), rng, 1.25)
    H.ring(g, arm + [-.06, 0, -.04], (1, 0, 0), .065, .010, rng, mat=HEMP, col=.6)
    c = np.array([.16, 0, 1.55])
    for s in (.0, .06):
        H.laid(g, st.catenary(arm + [-.10 + s, 0, -.32], c + [s * .3, 0, 0], .22 + s, 30), .022, HEMP, rng, (.6, .52, .42), sides=9, per=.6)
    B.log(g, c + [0, -.2, 0], c + [0, .2, 0], .045, .045, rng, HW, checks=0, col=tint(rng, .6, .8))
    a = np.linspace(0, 6.283 * 5, 120)
    H.laid(g, np.stack([c[0] + .035 + .02 * np.sin(2 * a) + a * .0011, np.cos(a) * .13, c[2] + np.sin(2 * a) * .06], 1), .022, HEMP, rng, (.6, .52, .42), sides=9, per=.5)
    H.rest(g, lambda k_: O.coil(k_, (1.25, -.75, 0), rng, R0=.26, d=.024, turns=5, layers=3, mat=HEMP, col=(.6, .52, .42)))
    grass(g, [(np.cos(a) * 1.15, np.sin(a) * 1.15) for a in np.arange(9) * .7], rng, 16, .2)
    return g


def bearpen_a(rng):
    """Dry-stone pen 12 x 9 m, 2.3 m high, 1.1 m thick; oak gate on +X; chain post, straw, trough, a worn track along the wall."""
    g = Geo()
    hx, hy, gt = 6.0, 4.5, .92
    pts = np.array([(hx, gt), (hx, hy), (-hx, hy), (-hx, -hy), (hx, -hy), (hx, -gt)], float)
    path = st.Path(st.rounded(pts, .9, k=8), ds=.03)
    H0, th, bt = 2.22, 1.05, .11
    top = lambda s: H0 + .07 * np.sin(s * .9) + .05 * np.sin(s * 2.3 + 1)  # noqa: E731
    sz = lambda z: (.66, .42) if z < .5 else (.50, .32) if z < 1.5 else (.44, .28)  # noqa: E731
    side = 1 if ((path.at(np.array([path.L / 2]))[2][0]) @ np.array([-1, 0])) > 0 else -1             # outward sign of the path normal
    for sg in (1, -1):
        off = th / 2
        f = X.Face(path.L, top, rng, size=sz, cell=.016, maxh=.36, big=.16, tries=130)
        f.open_top = H0 - .15
        few(f, .018)
        pl = X.OnPath(path, off=off + .05, batter=bt * .6, sign=sg)
        k = Geo()
        f.build(k, pl, rng, X.ROCK, depth=(.40, .62), jut=.045, boost=1)
        X.core(k, pl, path.L, H0 - .08, rng, back=.24, res=.16, col=.45)
        inner = sg != side
        k.paint(lambda P, N: (1 - (.45 if inner else .30) * smooth(P[:, 2] + .12 * NZ(P, 1.2, 3), .55, .0))[:, None] * np.ones(3))
        g.join(k)
    # top: rubble heart, big cope stones, moss
    s = np.arange(.3, path.L - .2, .30)
    p, t, n = path.at(s)
    for i in range(len(s)):
        for o in (-.27, .22):
            q = p[i] + n[i] * (o + rng.normal(0, .06)) + t[i] * rng.normal(0, .06)
            X.loose(g, q, rng.uniform(.34, .58), rng, z=float(top(s[i])) - .17, sink=.15)
    S_, O_ = np.meshgrid(np.linspace(0, path.L, 260), np.linspace(-.40, .40, 7), indexing="ij")
    pp, tt, nn = path.at(S_[:, 0])
    Pz = np.concatenate([pp[:, None] + nn[:, None] * O_[..., None], (top(S_) - .13 + .04 * H.nz(S_ * 2, O_ * 3))[..., None]], -1)
    st.sheet(g, "ST_TurfCrumb", Pz, Pz[..., :2] / 1.3, .7, out=(0, 0, 1))
    m = 420
    i = rng.integers(0, len(s), m); o = rng.uniform(-.42, .42, m)
    q = np.column_stack([p[i] + n[i] * o[:, None], top(s[i]) + rng.uniform(-.06, .03, m)])
    T.blades(g, rng, q, rng.random(m) * 6.283, rng.uniform(.08, .20, m), np.full(m, .0045), rng.uniform(.05, .5, m), rng.uniform(.4, 1.1, m), np.where(rng.random(m) < .5, rng.choice(T.DEAD, m), rng.choice(T.GREEN, m)), tint=.55)
    # cheeks of the gate: long through-stones end the wall
    for sd in (-1, 1):
        z = -.05
        while z < H0 - .1:
            h = rng.uniform(.22, .34)
            for x in (hx - .30, hx + .30):
                k = Geo()
                X.loose(k, (0, 0), .62, rng, sink=0, yaw=0, kinds=(0, 1), top=h)
                g.join(k.moved(np.eye(3), (x + rng.normal(0, .03), sd * (gt + .16 + rng.uniform(-.03, .03)), z)))
            z += h * .97
    # gate posts, a braced plank gate, a drawbar in iron staples
    for sd in (-1, 1):
        B.log(g, (hx + .42, sd * (gt + .05), -.5), (hx + .42, sd * (gt + .03), 2.62), .30, .30, rng, HW, checks=5, col=tint(rng, .55, .8), taper=.06, p=3.2)
        X.loose(g, (hx + .72, sd * (gt + .22)), .34, rng); X.loose(g, (hx + .60, sd * (gt - .18)), .20, rng)
    B.beam(g, (hx + .42, -gt - .25, 2.50), (hx + .42, gt + .25, 2.50), .22, .18, rng, mat=HW, col=tint(rng, .6, .8), checks=3)
    y = -gt + .10
    xg = hx + .60
    i = 0
    while y < gt - .08:
        w = min(rng.uniform(.19, .27), gt - .02 - y)
        B.plank(g, (xg, y + w / 2, .10 + rng.uniform(0, .03)), (xg, y + w / 2, 2.30 + rng.normal(0, .015)), w - .008, .055, (1, 0, 0), rng, HW, tint(rng, .6, .95), splits=2, endmat=HW, ds=.08)
        for z in (.45, 1.2, 1.95):
            for q_ in (-.05, .05):
                H.rivets(g, [(xg + .090, y + w / 2 + q_, z + rng.normal(0, .015))], [(1, 0, 0)], .016, .010, rng)
        y += w; i += 1
    for z in (.45, 1.2, 1.95):
        B.beam(g, (xg + .062, -gt + .06, z), (xg + .062, gt - .06, z + rng.normal(0, .008)), .055, .16, rng, mat=HW, col=tint(rng, .6, .9), checks=2)
    B.beam(g, (xg + .062, -gt + .16, .56), (xg + .062, gt - .16, 1.10), .05, .13, rng, mat=HW, col=tint(rng, .6, .9), checks=1)
    for sd in (-1, 1):
        yy = sd * (gt + .06)
        H.bar(g, [(hx + .57, yy, 1.62), (hx + .72, yy, 1.62), (hx + .90, yy, 1.60), (hx + .905, yy, 1.42), (hx + .90, yy, 1.26), (hx + .72, yy, 1.24), (hx + .57, yy, 1.24)], .055, .012, rng, up=(0, 1, 0) if False else (0, 0, 1)) if False else H.bar(g, H.spline([(hx + .56, yy, 1.58), (hx + .80, yy, 1.60), (hx + .905, yy, 1.50), (hx + .905, yy, 1.32), (hx + .80, yy, 1.235), (hx + .56, yy, 1.25)], .02), .06, .012, rng, up=(1, 0, .001))
    H.rest(g, lambda k_: B.beam(k_, (hx + .80, -gt - .42, 1.43), (hx + .80, gt + .42, 1.42), .15, .17, rng, mat=HW, col=tint(rng, .65, .9), checks=3), low=9)              # the bar lies in its staples
    # ground: trodden earth, a deeper track where he paces
    xs, ys = np.meshgrid(np.linspace(-hx + .3, hx + .75, 460), np.linspace(-hy + .3, hy - .3, 340), indexing="ij")
    ng = NZ(np.stack([xs * .8, ys * .8, 0 * xs], -1), 1.0, 3); dw = np.minimum(np.minimum(xs + hx, np.where(np.abs(ys) < gt + .1, 9, hx - xs)), hy - np.abs(ys)) + .22 * ng; trk = np.exp(-((dw - 1.25) / .34) ** 2); mz = 1.0
    z = .105 + .035 * NZ(np.stack([xs * .5, ys * .5, 0 * xs + 3], -1), 1.0, 2) - .075 * trk + .05 * smooth(dw, .75, .4) - .24 * smooth(xs + .3 * ng, hx + .25, hx + .75) + mz * GR.relief("HB_MudWet", xs, ys) * (.55 + .6 * trk)
    z = np.where(xs < hx + .25, np.maximum(z, .016), z)                                                  # never under the level it stands on
    P = np.stack([xs, ys, z], -1); wetc = (1.0 - .42 * trk + .14 * ng + .10 * smooth(dw, .8, .3))[..., None] * np.array([1, .98, .94])
    st.sheet(g, "HB_MudWet", P, P[..., :2] / st.tile("HB_MudWet"), np.clip(wetc, .2, 1), out=(0, 0, 1))
    for i in range(16):
        R.slab(g, (rng.uniform(-1.5, 1.5) + (4.6 if i > 9 else 0), rng.uniform(-1.4, 1.4) * (.5 if i > 9 else 1)), rng.uniform(.45, .75), rng.uniform(.4, .6), .10, rng, z=.075, yaw=rng.random() * 3, tilt=.02)
    # chain post, ring, chain out over the straw
    B.log(g, (0, 0, -.5), (0, 0, 1.6), .38, .37, rng, HW, checks=6, col=tint(rng, .6, .85), taper=.04, nc=26)
    for z in (1.10,):
        a = np.linspace(0, 6.2832, 49)
        C = np.stack([np.cos(a) * .192, np.sin(a) * .190, 0 * a + z], 1)
        H.sweep(g, IRON, C, np.stack([np.cos(a), np.sin(a), 0 * a], 1), np.repeat([Z3], 49, 0), H.rrect(.010, .07, .002), .8, caps=False)
    H.ring(g, (.235, 0, 1.02), (0, 1, 0), .085, .014, rng)
    H.rod(g, [(.19, -.03, 1.11), (.235, -.03, 1.115), (.235, .03, 1.115), (.19, .03, 1.11)], .012, rng)
    pts = H.spline([(.24, 0, .93), (.27, .02, .55), (.36, .08, .20), (.62, .30, .13), (1.1, .75, .13), (1.7, .85, .13), (2.2, .45, .13), (2.45, -.1, .13)], .02)
    chain(g, None, None, rng, r=.011, pitch=.085, pts=pts)
    H.ring(g, (2.50, -.18, .14), (.1, .1, 1), .10, .013, rng)
    for i in range(46):
        c = (rng.normal(-1.9, 1.1), rng.normal(1.6, .9))
        straw(g, rng, c, .55, 75, L=(.15, .42), z=.115, h=.05)
    straw(g, rng, (0, 0), 4.2, 700, z=.105)
    # trough hollowed from one boulder
    trough(g, rng, (-4.35, -3.05, 0), 1.5, .72, .46, yaw=.05)
    for i in range(18):
        a = rng.random() * 6.28; X.loose(g, (hx + 1.0 + abs(rng.normal(0, .7)), rng.normal(0, 1.8)) if i < 7 else (np.cos(a) * 7.0, np.sin(a) * 5.4), rng.uniform(.10, .28), rng)
    fp = np.array(st.rounded(pts, .9, k=8)) if False else None
    p, t, n = path.at(np.linspace(0, path.L, 160))
    ed = p + n * side * (th / 2 + .14)
    T.foot(g, rng, ed, n * side, dens=.8, L=.20)
    return g


def trough(g, rng, c, L, W, Hh, yaw=0.0, water=.80, mat="ST_GreyFieldstone"):
    k = Geo()
    a = np.linspace(0, 2 * np.pi, 73)
    n = 4.5
    sq = (np.abs(np.cos(a)) ** n + np.abs(np.sin(a)) ** n) ** (-1 / n)
    rows = [(1.0, 0), (1.02, .35), (1.0, .75), (.985, .93), (.95, 1.0), (.84, 1.0), (.80, .95), (.77, .7), (.70, .42), (.45, .34), (.001, .32)]
    q = H.spline(np.array([(r, z, 0) for r, z in rows]), .03)[:, :2]
    P = np.stack([q[:, :1] * np.cos(a) * sq * L / 2 - 0, (q[:, :1] * L / 2 - (1 - 0) * 0) * 0 + np.sin(a) * sq * (W / 2) * q[:, :1], q[:, 1:] * Hh * np.ones(73)], -1)
    P += .022 * NZ(P * 3 + 4, 1.0, 4)[..., None] * [1, 1, .6] + .006 * NZ(P * 15, 1.0, 2)[..., None]
    P[:, -1] = P[:, 0]
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0) * [W / 2, Hh], axis=1))])
    uv = np.stack(np.broadcast_arrays(a[None] / 6.2832 * (L + W) * 2 * .8 / 1.3, d[:, None] / 1.3), -1)
    zc = P[..., 2] / Hh
    nr = np.gradient(q, axis=0)
    out = np.stack([nr[:, 1:] * np.cos(a), nr[:, 1:] * np.sin(a), np.repeat(-nr[:, :1], 73, 1)], -1)
    st.sheet(k, mat, P, uv, (np.array([.8, .8, .78]) * (1 - .4 * smooth(zc, .3, 0))[..., None]), out=out)
    zz = Hh * water; r = np.array([0, .4, .78, .80])[:, None]
    W_ = np.stack([r * np.cos(a) * sq * L / 2, r * np.sin(a) * sq * W / 2, np.full((4, 73), zz)], -1)
    st.sheet(k, "ST_Water", W_, W_[..., :2], 1.0, out=(0, 0, 1))
    g.join(k.moved(rotz(yaw), np.asarray(c, float) - [0, 0, .03]))


REG = dict(jetty_a=(jetty_a, "village"), netrack_a=(netrack_a, "village"), netrack_b=(netrack_b, "village"), tarboiler_a=(tarboiler_a, "village"),
           slingframe_a=(slingframe_a, "village"), stickchart_a=(stickchart_a, "village"), hide_a=(hide_a, "village"), decoy_a=(decoy_a, "village"), lurestake_a=(lurestake_a, "village"),
           dropspar_a=(dropspar_a, "village"), curtainpost_a=(curtainpost_a, "village"), bearpen_a=(bearpen_a, "village"))

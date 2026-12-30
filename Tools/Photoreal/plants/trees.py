"""Wind-bent birch, rowan, willow, juniper, Scots pine, spruce, snags, driftwood. python3 trees.py [names]

Trees grow by space colonisation: buds reach for points of free space inside a crown volume that the wind has pushed over, so the
branching is as irregular as the real thing; thickness follows the pipe model; twigs with real leaves go on the living ends."""
import sys
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree
import plib as P
import parts as A
from parts import U, euler, lay, leafm
from plib import Geo, WIND_AZ, basis, diamonds, material, needles, norm, ribbons, strands, tubes
from woody import interp, path, perp
import texlib as T

for m in ("pl_bark_birch", "pl_bark_rowan", "pl_bark_pine", "pl_bark_spruce", "pl_deadwood"):
    material(m)
material("pl_driftwood")
material("pl_needle", trans=.3)
material("pl_spruce", alpha=True, trans=.25)
material("pl_pine", alpha=True, trans=.25)
WV = np.array([np.cos(WIND_AZ), np.sin(WIND_AZ), 0])
SIDE = np.array([-WV[1], WV[0], 0])


def crown_points(rng, n, blobs):
    """blobs: (centre, radii (3,), weight) ellipsoids; points crowd to their outer shells, where the light is."""
    w = np.array([b[2] for b in blobs], float)
    k = rng.choice(len(blobs), n, p=w / w.sum())
    u = norm(rng.normal(0, 1, (n, 3))) * (rng.random((n, 1)) ** .42)
    return np.array([b[0] for b in blobs])[k] + u * np.array([b[1] for b in blobs])[k]


def colonise(rng, stems, att, step=.09, di=.9, dk=.16, wind=.18, up=.06, wander=.25, iters=260, join=False):
    """stems: polylines to start from; join: the later ones leave the first (the butt) at its nearest node. Returns nodes (N,3), parent index (N,)."""
    X, par = [], []
    for j, s in enumerate(stems):
        for i, p in enumerate(s):
            if join and j and i == 0:
                k = int(np.argmin(np.linalg.norm(np.array(stems[0]) - s[1], axis=1) + 1e9 * (np.array(stems[0])[:, 2] > s[0][2] + .02)))
                continue
            par.append((k if join and j and i == 1 else len(X) - 1) if i else -1)
            X.append(p)
    X, par = np.array(X, float), np.array(par)
    alive = np.ones(len(att), bool)
    kids = np.bincount(par[par >= 0], minlength=len(X))
    for _ in range(iters):
        if not alive.any():
            break
        T = cKDTree(X)
        idx = np.where(alive)[0]
        d, j = T.query(att[idx], distance_upper_bound=di)
        ok = np.isfinite(d)
        if not ok.any():
            break
        idx, j = idx[ok], j[ok]
        v = norm(att[idx] - X[j])
        S = np.zeros((len(X), 3))
        np.add.at(S, j, v)
        g = np.unique(j)
        g = g[kids[g] < 4]
        if not len(g):
            break
        dr = norm(norm(S[g]) + WV * wind + [0, 0, up] + rng.normal(0, wander, (len(g), 3)))
        new = X[g] + dr * step
        dd, _j = T.query(new)
        keep = dd > step * .45
        if not keep.any():
            break
        new, g = new[keep], g[keep]
        kids = np.concatenate([kids, np.zeros(len(new), int)])
        kids[g] += 1
        X, par = np.concatenate([X, new]), np.concatenate([par, g])
        d2, _j = cKDTree(new).query(att[alive], distance_upper_bound=dk)
        a = np.where(alive)[0]
        alive[a[np.isfinite(d2)]] = False
    return X, par


def branches(X, par, tip=.0022, power=2.3, relax=3, taper=.0035):
    """Pipe-model radii with a steady taper on top (a bare length of stem still thins), then the tree cut into long runs (each follows its thickest child)."""
    N = len(X)
    r, far = np.zeros(N), np.zeros(N)
    ch = [[] for _ in range(N)]
    st = np.linalg.norm(X - X[np.maximum(par, 0)], axis=1)
    for i in range(N - 1, -1, -1):
        r[i] = (r[i] + tip ** power) if not ch[i] else r[i]
        p = par[i]
        if p >= 0:
            r[p] += r[i]
            far[p] = max(far[p], far[i] + st[i])
            ch[p].append(i)
    r = r ** (1 / power) + taper * far
    for _ in range(relax):       # take the zigzag out of the growth steps
        Y = X.copy()
        for i in range(N):
            if par[i] >= 0 and ch[i]:
                m = max(ch[i], key=lambda q: r[q])
                Y[i] = X[i] * .5 + (X[par[i]] + X[m]) * .25
        X = Y
    runs, seen = [], np.zeros(N, bool)
    depth = np.zeros(N)
    for i in range(N):
        if par[i] >= 0:
            depth[i] = depth[par[i]] + np.linalg.norm(X[i] - X[par[i]])
    for i in range(N):
        if seen[i]:
            continue
        q = [par[i]] if par[i] >= 0 else []
        c = i
        while True:
            q.append(c); seen[c] = True
            nx = [k for k in ch[c] if not seen[k]]
            if not nx:
                break
            c = max(nx, key=lambda k: r[k])
        runs.append(q)
    return X, r, runs, ch, depth


def sides_for(r):
    return 18 if r > .06 else 14 if r > .03 else 10 if r > .014 else 6 if r > .006 else 4 if r > .003 else 3


def draw_wood(geo, mat, X, r, runs, depth, rng, vmap, H, rep=.6, flare=0.0, bump=.05, minr=0.0, ds=.05):
    """Limbs as smooth tubes: a spline through the grown nodes, a collar where each leaves its parent, root buttresses at the foot.
    vmap(radius at the start, lengths along the run, distance from the ground) -> v. Runs of like length are batched."""
    Rm = max(r[q[0]] for q in runs)
    by = {}
    for q in runs:
        if len(q) < 2:
            continue
        p, rr = X[q], r[q].copy()
        root = depth[q[0]] == 0
        if not root:
            par_r = rr[0]
            rr[0] = min(par_r * .92, rr[1] * 1.9)
            if len(rr) > 2:
                rr[1] = min(par_r * .95, rr[1] * 1.12)
        if rr.max() < minr:
            continue
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
        step = max(ds, rr[0] * .9) if rr[0] > .006 else ds * 1.6
        n = max(2, int(L[-1] / step) + 2)
        s = np.linspace(0, L[-1], n)
        if len(q) >= 4:
            p = CubicSpline(L, p)(s)
        else:
            p = np.stack([np.interp(s, L, p[:, k]) for k in range(3)], 1)
        rr = np.interp(s, L, rr)
        if root and flare:
            rr = rr * (1 + flare * np.exp(-np.maximum(p[:, 2], 0) / .15))
        by.setdefault((n, sides_for(rr[min(1, n - 1)])), []).append((p, rr, vmap(rr[min(1, n - 1)], s, depth[q[0]] + s), depth[q[0]] + s, root))
    for (n, k), l in by.items():
        R = np.stack([q[1] for q in l])
        th = np.linspace(0, 2 * np.pi, k + 1)
        wob = 1 + bump * T_noise(rng, len(l), n, k) * (R[..., None] > .010)
        for i, q in enumerate(l):
            if q[4] and flare:
                e = np.exp(-np.maximum(q[0][:, 2], 0) / .11)[:, None]
                a = rng.random(2) * 6.28
                wob[i] += e * (.32 * np.maximum(0, np.cos(2.5 * (th[None] - a[0]))) ** 1.5 + .20 * np.maximum(0, np.cos(3 * th[None] + a[1])) - .1)
        wob[..., -1] = wob[..., 0]
        bd = np.clip(np.stack([q[3] for q in l]) / H * .55, 0, .7) * np.clip(1 - R / Rm, 0, 1)
        tube_v(geo, mat, np.stack([q[0] for q in l]), R, k, max(1, round(2 * np.pi * float(R.mean()) / rep)), np.stack([q[2] for q in l]), bd, rng, wob)


def T_noise(rng, m, n, k):
    """Slow uneven girth, smooth along the limb and round it."""
    z = rng.normal(size=(m, n, k))
    z = gaussian_filter1d(z, 1.3, axis=1, mode="nearest"); z = gaussian_filter1d(z, 1.0, axis=2, mode="wrap")
    z /= z.std() + 1e-6
    return np.concatenate([z, z[..., :1]], -1)


def tube_v(geo, mat, Pq, R, k, urep, V, bd, rng, wob):
    g = Geo()
    tubes(g, mat, Pq, R, sides=k, urep=urep, u0=rng.random(len(Pq)), bend=bd, phase=rng.random(len(Pq)), wob=wob, cap=k > 3)
    p, n, uv, c, t = g.merged(mat)
    uv[:, 1] = np.repeat(V.reshape(-1), k + 1)
    geo.p.setdefault(mat, []).append((p, n, uv, c, t))


def fold(x, a, b):
    """x (in picture heights) run to and fro inside the band a..b of a picture."""
    m = np.mod(x / (b - a), 2)
    return a + (b - a) * np.where(m < 1, m, 2 - m)


def tips(X, r, par, ch, rmax, every=1):
    """Living ends: the last nodes, and nodes along thin wood. -> positions, outward directions, is end"""
    end = np.array([not c for c in ch])
    thin = (r < rmax) & (par >= 0)
    i = np.where(end | (thin & (np.arange(len(X)) % every == 0)))[0]
    i = i[par[i] >= 0]
    return i, X[i], norm(X[i] - X[par[i]]), end[i]


# --------------------------------------------------------------------------------------------------------------- foliage
def stamp_tips(g, T, X, D, rng, roll=.6, s=(.8, 1.2), wind=.25, bend0=.45, bends=.55, cz=None, zr=None, up=0.0):
    n = len(X)
    k = rng.integers(0, len(T), n)
    D = norm(D + WV * wind + [0, 0, up] + rng.normal(0, .18, (n, 3)))
    ao = np.ones(n) if cz is None else np.clip(cz, .35, 1)
    for i, t in enumerate(T):
        m = k == i
        g.stamp(t, basis(D[m], roll=rng.normal(0, roll, m.sum())) * rng.uniform(*s, m.sum())[:, None, None], X[m], bend0=bend0, bends=bends, phase=rng.random(m.sum()), tint=rng.normal(.5, .10, m.sum()), ao=ao[m])


def depth_ao(X, all_X, R=.45):
    """How buried a tip is in the crown (few neighbours above = open)."""
    T = cKDTree(all_X)
    n = np.array([len(q) for q in T.query_ball_point(X + [0, 0, R * .7], R)])
    return 1 - .65 * np.clip(n / (np.percentile(n, 92) + 1), 0, 1)


def trunk(rng, H, lean, S=14, wander=.10, base=(0, 0, 0), az=None, curve=1.6):
    """A stem that the wind has bent: leans further the higher it goes, with kinks where leaders died."""
    t = np.linspace(0, 1, S)
    w = np.cumsum(rng.normal(0, wander / np.sqrt(S), (S, 2)), 0) * H * .5
    w -= w[0]
    dr = WV if az is None else np.array([np.cos(az), np.sin(az), 0])
    return np.array(base) + np.outer(t ** curve, dr) * lean * H + np.column_stack([w * t[:, None] ** .6, t * H * np.sqrt(max(.2, 1 - lean ** 2 * .6))]) + [0, 0, -.12]


def willow_twig(seed, L, leaves, sz):
    """A short knotted shoot of downy willow: oval leaves close together and pointing up it, smallest at the tip, some edge-on so that the pale felt shows."""
    r = np.random.default_rng(seed)
    g = Geo()
    q = path(r, [0, 0, 0], [0, 1, .35], L, 7, .28, up=.3)
    tubes(g, "pl_bark_rowan", q[None], (np.linspace(.0024, .0012, 7) * (1 + .22 * (np.arange(7) % 2)))[None], sides=5, vscale=3, v0=r.random(), bend=np.linspace(0, .3, 7)[None], cap=True)
    T = [A.broad(f"willow{i % 4}", "willow", smooth_edge=5, mid=1, fold=[.25, .05, .40, .15, .30][i], droop=[.10, .30, -.05, .22, .40][i], curl=[.1, .25, 0, .3, .15][i], twist=[.2, -.3, .1, .35, -.15][i], wave=.05, wide=[1, 1.1, .95, 1.05, .9][i], pet=.10, seed=seed * 5 + i) for i in range(5)]
    for i in range(leaves):
        t = .18 + .82 * (i + r.random() * .5) / leaves
        p, d = interp(q, min(t, 1))
        e = norm(perp(r, d, r.uniform(.5, .95) * (1.15 - .5 * t), i * 2.4) + [0, 0, .12])
        g.stamp(T[r.integers(5)], basis(e[None], d + r.normal(0, .35, 3)) * sz * r.uniform(.8, 1.15) * (1.1 - .45 * t ** 2), p[None], bend0=.3 * t, bends=.6, phase=r.random(1), tint=r.normal(.5, .13, 1))
    return g


def willow(seed=1, H=.75, R=.7, nt=420, name="willow", sz=.030):
    """Dwarf willow scrub: many stems from the ground, dense and grey-green, clipped to a dome by wind."""
    rng = np.random.default_rng(seed)
    g = Geo()
    st = []
    for i in range(9):
        a = i * 2.4 + rng.normal(0, .3)
        st.append(path(rng, [np.cos(a) * .06, np.sin(a) * .06, -.04], [np.cos(a) * .9, np.sin(a) * .9, .75], H * .55, 6, .3, up=.3, wind=WV * .15))
    bl = [(np.array([0, 0, H * .52]) + WV * R * (t - .4) + SIDE * rng.normal(0, R * .35), np.array([.62 * R, .62 * R, H * .42]), 1) for t in np.linspace(0, 1, 6)]
    att = crown_points(rng, 1300, bl)
    X, par = colonise(rng, st, att[att[:, 2] > .10], step=.045, di=.6, dk=.085, wind=.12, up=.15, wander=.25)
    X, r, runs, ch, dep = branches(X, par, tip=.0012, power=2.45)
    draw_wood(g, "pl_bark_rowan", X, r, runs, dep, rng, lambda r0, s, d: d / .8 + rng.random(), H, rep=.3, bump=.04)
    i, Q, D, end = tips(X, r, par, ch, .0045, 1)
    Q, D = many(rng, X, par, i, end, nt)
    stamp_tips(g, [willow_twig(seed * 10 + j, .10, 9, sz) for j in range(7)], Q, D, rng, .6, (.8, 1.2), .15, cz=depth_ao(Q, Q, .18), up=.35)
    return g


def willow_mat(size=1.0, seed=1):
    """Least willow (Salix herbacea): knotted stems creep in the moss, round shining leaves 10-18 mm across overlap until the moss hardly shows, red catkins between."""
    from grass import base, sprinkle
    rng, g, hf, z, lush = base(size, seed, "pl_moss")
    T = []
    for j in range(8):
        T.append(A.broad(f"round{j % 4}", "round", smooth_edge=5, mid=1, L=.0125 + .0011 * j, fold=[.10, .30, .02, .20][j % 4], droop=[.1, .35, .0, .2][j % 4], curl=[.0, .25, -.15, .1][j % 4], wave=.06, pet=.30, petw=.03, seed=seed + j))
    n = int(8600 * size * size)
    xy = P.tile_points(rng, n, size)
    keep = rng.random(n) < np.clip(.70 + 1.1 * lush(xy), .10, 1)
    xy = xy[keep]; n = len(xy)
    k = rng.integers(0, 8, n)
    el = np.clip(rng.normal(.30, .24, n), -.1, 1.0)
    up = rng.random(n) ** 1.5 * .013
    for j in range(8):
        m = k == j
        g.stamp(T[j], lay(rng.random(m.sum()) * 6.28, el[m], rng.normal(0, .28, m.sum()), rng.uniform(.75, 1.25, m.sum())), np.column_stack([xy[m], hf(xy[m]) + up[m]]), bends=.3, phase=rng.random(m.sum()), tint=np.clip(rng.normal(.5, .15, m.sum()), 0, 1), ao=.55 + .45 * up[m] / .013)
    st = P.tile_points(rng, int(70 * size * size), size)
    for q in st:            # the wood
        a = rng.random() * 6.28
        l = rng.uniform(.07, .16)
        c = path(rng, [*q, 0], [np.cos(a), np.sin(a), 0], l, 7, .5)
        c[:, 2] = hf(c[:, :2]) + .0025 + .003 * np.sin(np.linspace(0, 6, 7))
        if np.abs(c[:, :2]).max() < size * .5:
            tubes(g, "pl_bark_rowan", c[None], np.linspace(.0024, .0010, 7)[None], sides=5, vscale=3, v0=rng.random(), cap=False)
    cat = Geo()
    m = 26
    t = np.linspace(.1, 1, m); az = np.arange(m) * 2.4
    d = norm(np.column_stack([np.cos(az), np.sin(az), .25 + .9 * t]))
    needles(cat, "pl_bloom", np.column_stack([0 * t, 0 * t, .003 + .009 * t]), d, np.tile([0, 0, 1.0], (m, 1)), np.full(m, .0036), .0019, np.where(np.arange(m) % 4, 5, 3), mid=.45, bend0=.4, bends=0, tint=.75)
    q = P.tile_points(rng, int(90 * size * size), size)
    g.stamp(cat, basis(norm(rng.normal(0, .3, (len(q), 3)) + [0, 0, 1.0]), roll=rng.random(len(q)) * 6.28)[:, :, [0, 2, 1]] * [-1, 1, 1] * rng.uniform(.8, 1.3, len(q))[:, None, None], np.column_stack([q, hf(q) + .006]), bend0=.2, bends=.3)
    sprinkle(g, rng, [A.moss_sprig([26, 27][i % 2], i, .010, n=12, lw=.0010, ll=.0026) for i in range(3)], 1200 * size * size, size, hf, .4, clump=.5, r=.05, nc=12)
    return g


def juniper_shoot(seed, L=.080, whorls=16):
    """Prickly shoots: stiff needles in whorls of three, 10-15 mm, standing off the twig, a white band on their upper face."""
    r = np.random.default_rng(seed)
    g = Geo()
    q = path(r, [0, 0, 0], [0, 1, .3], L, 5, .15, up=.4)
    ax = [(q, whorls)] + [(path(r, interp(q, u)[0], perp(r, interp(q, u)[1], .7), L * f, 4, .1, up=.4), int(whorls * f)) for u, f in ((.22, .55), (.45, .42), (.62, .3))]
    cs, ds, ups, tt = [], [], [], []
    for qq, m in ax:
        tubes(g, "pl_heath", qq[None], np.linspace(.0012, .0007, len(qq))[None], sides=3, uspan=U(30), v0=.4, vscale=3, bend=.2, cap=False)
        for i in range(m):
            t = (i + .5) / m
            p, d = interp(qq, t)
            for k in range(3):
                cs.append(p); ds.append(perp(r, d, 1.12 - .75 * t ** 4 + r.normal(0, .09), k * 2.094 + (i % 2) * 1.047)); ups.append(d); tt.append(t)
    cs, ds, ups, tt = map(np.array, (cs, ds, ups, tt))
    m = len(cs)
    diamonds(g, "pl_bloom", cs, ds, ups, r.uniform(.0105, .0155, m) * (1.05 - .35 * tt), .0021, 24, mid=.30, fold=.18, bend0=.3, bends=.1, tint=.36 + .30 * tt + r.normal(0, .09, m), curl=-.06, rnd=.7)
    return g


def juniper(seed=1, R=.75, H=.42, nt=1000):
    """Prostrate juniper: a wind-planed blue-green mound of prickly shoots, dead grey wood on the windward edge."""
    rng = np.random.default_rng(seed)
    g = Geo()
    st = []
    for i in range(10):
        a = i * 2.4
        d = np.array([np.cos(a), np.sin(a), .38]) + WV * .7
        st.append(path(rng, [0, 0, -.03], d, R * .75, 8, .25, up=.05))
    bl = [(WV * R * (1.25 * t - .35) + SIDE * R * y + [0, 0, H * (.32 + .30 * np.sin(2.4 * t + .3))], np.array([.36 * R, .36 * R, H * .36]), 1) for t in np.linspace(0, 1, 5) for y in (-.38, 0, .38)]
    att = crown_points(rng, 2200, bl)
    X, par = colonise(rng, st, att[att[:, 2] > .05], step=.05, di=.7, dk=.075, wind=.2, up=.08, wander=.3)
    X, r, runs, ch, dep = branches(X, par, tip=.0018, power=2.3)
    draw_wood(g, "pl_deadwood", X, r, runs, dep, rng, lambda r0, s, d: d / .8 + rng.random(), R, rep=.3, bump=.05, minr=.0022)
    i, Q, D, end = tips(X, r, par, ch, .0060, 1)
    k = rng.integers(0, len(i), nt)      # several shoots from every twig node, each its own way out
    Q, D = Q[k] - (X[i] - X[par[i]])[k] * rng.random((nt, 1)), norm(D[k] + rng.normal(0, .55, (nt, 3)))
    stamp_tips(g, [juniper_shoot(seed * 10 + j, .08 + .008 * j) for j in range(5)], Q, D, rng, 1.5, (.85, 1.35), .3, cz=depth_ao(Q, Q, .15), up=.45, bend0=.25, bends=.4)
    b = A.blob("pl_heath", 16, .0035, seed, nu=6, nv=5, rough=.03)
    k = rng.choice(len(Q), 60)
    g.stamp(b, np.eye(3)[None].repeat(60, 0), Q[k] + rng.normal(0, .012, (60, 3)) + [0, 0, .008], bend0=.3, bends=0)
    return g



# --------------------------------------------------------------------------------------------------------------- foliage
def leaf_twig(seed, L=.22, leaves=8, name="birch", n=4, sz=.036, pet=.35, sides=2, rows=(0, .28, .68, 1), wide=1.0, droop=.22, hang=.35, wood="pl_bark_birch", stalks=False):
    """A fine spray: a twig with side twigs, real leaves set alternately on slender stalks; every leaf one of the scans, folded once along its midrib."""
    r = np.random.default_rng(seed)
    g = Geo()
    q0 = path(r, [0, 0, 0], [0, 1, .05], L, 5, .20, gravity=hang, up=.0 if hang else .3)
    tw = [(q0, 1.0)]
    for k in range(sides):
        p, d = interp(q0, .22 + .27 * k + r.normal(0, .04))
        tw.append((path(r, p, norm(perp(r, d, .70, k * np.pi + r.normal(0, .4)) + [0, 0, -.1]), L * r.uniform(.5, .72), 4, .18, gravity=hang), .5))
    lv = [leafm(f"{name}{i % n}", rows, wide=wide * [1, 1.08, .94][i % 3], cup=[.28, .12, .42, .20, .34, .05][i], droop=droop * [1, .5, 1.5, .8, 1.2, .3][i], wave=.03, twist=[.2, -.25, .1, -.1, .3, 0][i], seed=seed * 9 + i) for i in range(6)]
    P0, P1 = [], []
    for w, (q, f) in enumerate(tw):
        m = len(q)
        s = np.linspace(0, 1, m)
        strands(g, wood, q[None], .0034 * (.8 if w else 1), np.array([[.1, .5]]), up=r.normal(0, 1, 3), bend=(s * .4)[None], v=(.86, .92), width=lambda t: 1 - .6 * t)
        nl = max(3, int(leaves * f))
        for i in range(nl + 1):
            t = min(1, .12 + .88 * (i + .2) / nl)
            p, d = interp(q, t)
            a = i * np.pi + r.normal(0, .45)
            e = norm((perp(r, d, r.uniform(.6, 1.0), a) if i < nl else d) + [0, 0, -.30 if hang else .15])
            z = sz * r.uniform(.62, 1.18) * (1.08 - .25 * t)
            b = p + (e * pet * z + [0, 0, -.05 * z] if stalks else 0)
            P0.append(p); P1.append(b)
            g.stamp(lv[r.integers(6)], basis(norm(e + [0, 0, -.25 * bool(hang)])[None], np.array([0, 0, 1.0]) + r.normal(0, .55, 3)) * z, b[None], bend0=.4 * t, bends=.55, phase=r.random(1), tint=r.normal(.5, .15, 1))
    if stalks:
        P0, P1 = np.array(P0), np.array(P1)
        strands(g, "pl_bloom", np.stack([P0, P1], 1), .0011, 29, up=r.normal(0, .5, (len(P0), 3)) + [0, 0, 1], bend=.5, width=lambda t: 1 - .2 * t)
    return g


def rowan_leaf(seed, L=.17, pairs=6, fine=True):
    """A feathered leaf: 11 to 15 toothed leaflets 3-5 cm long along an arching stalk, folded and drooping each in its own way."""
    r = np.random.default_rng(seed)
    g = Geo()
    q = path(r, [0, 0, 0], [0, 1, .20], L, 6, .07, gravity=.8)
    s = np.linspace(0, 1, 6)
    strands(g, "pl_bloom", q[None], .0021, 29, bend=(s * .5)[None], width=lambda t: 1 - .5 * t)
    kw = [dict(teeth=4, mid=1, deep=.10), dict(teeth=3, mid=1, deep=.10), dict(teeth=3, mid=1, deep=.09), dict(teeth=3, mid=1, deep=.11)] if fine else [dict(teeth=1, mid=1)] * 4
    T_ = [A.broad(f"rowan{[0, 2][i % 2]}", "rowan", **k, wide=.90 + .06 * i, fold=.18 + .16 * i, droop=.12 + .12 * i, curl=.1 * i, twist=.18 * (-1) ** i, wave=.03, pet=0, seed=seed * 5 + i) for i, k in enumerate(kw)]
    for i in range(pairs * 2 + 1):
        end = i == pairs * 2
        t = 1.0 if end else .26 + .70 * (i // 2 + r.normal(0, .06)) / (pairs - .5)
        p, d = interp(q, t)
        x = norm(np.cross(d, [0, 0, 1.0]))
        e = d if end else norm(x * (1 if i % 2 else -1) + d * r.normal(.48, .10) + [0, 0, r.normal(-.16, .12)])
        g.stamp(T_[r.integers(4)], basis(e[None], np.array([0, 0, 1.0]) + r.normal(0, .25, 3)) * .049 * r.uniform(.84, 1.12) * (.74 + .48 * np.sin(np.pi * min(t, .92))), p[None], bend0=.4 * t, bends=.4, tint=r.normal(.5, .11, 1))
    return g


def rowan_twig(seed, L=.15, leaves=4, berries=False, fine=True):
    """This year's shoot: red-brown, ringed, with a fat bud at its end."""
    r = np.random.default_rng(seed)
    g = Geo()
    q = path(r, [0, 0, 0], [0, 1, .3], L, 6, .22, up=.3)
    s = np.linspace(0, 1, 6)
    tubes(g, "pl_bark_birch", q[None], (np.linspace(.0036, .0021, 6) * (1 + .12 * np.cos(np.arange(6) * 2.1)))[None], sides=4, urep=1, v0=.72, vscale=.5, bend=(s * .2)[None], tint=.4)
    needles(g, "pl_bloom", q[-1:], norm(q[-1:] - q[-2:-1]), np.array([[0, 0, 1.0]]), .012, .0052, 9, mid=.4, bend0=.2, bends=0)
    T_ = [rowan_leaf(seed * 5 + i, .155 + .02 * i, 5 + i % 2 + (seed % 2), fine) for i in range(3)]
    for i in range(leaves):
        t = .30 + .70 * (i + 1) / leaves
        p, d = interp(q, t)
        e = norm(perp(r, d, r.uniform(.6, 1.2), i * 2.4) + [0, 0, .10])
        g.stamp(T_[i % 3], basis(e[None], np.array([0, 0, 1.0]) + r.normal(0, .28, 3)) * r.uniform(.8, 1.12), p[None], bend0=.2 * t, bends=.8, phase=r.random(1), tint=r.normal(.5, .1, 1))
    if berries:
        b = A.blob("pl_needle", 8, .0050, 1, nu=7, nv=4, rough=.02)
        n = 34
        a, rr = np.arange(n) * 2.4, .042 * np.sqrt((np.arange(n) + .5) / n)
        c = q[-1] + np.column_stack([np.cos(a) * rr, np.sin(a) * rr + .02, -.020 - 6 * rr ** 2 + r.normal(0, .006, n)])
        g.stamp(b, np.eye(3)[None].repeat(n, 0) * r.uniform(.8, 1.15, n)[:, None, None], c, bend0=.7, bends=0, phase=.5, tint=r.normal(.5, .15, n))
        strands(g, "pl_bloom", np.stack([np.repeat(q[-1][None], n, 0), (q[-1] + c) / 2 + [0, 0, .005], c], 1), .0011, 29, bend=.6)
    return g


# ----------------------------------------------------------------------------------------------------------------- trees
def many(rng, X, par, i, end, nt, side=.55, tipw=.5, spread=.45):
    """nt twig places from the thin nodes i: all along the thin wood as well as at its ends. Every end is used first."""
    e = np.where(end)[0]
    if nt <= len(e):
        k = rng.choice(e, nt, replace=False)
    else:
        w = np.where(end, .15, tipw)
        k = np.concatenate([e, rng.choice(len(i), nt - len(e), nt - len(e) > len(i), w / w.sum())])
    v = (X[i] - X[par[i]])[k]
    D = norm(v)
    s = np.cross(D, norm(rng.normal(0, 1, (nt, 3))))
    return X[i][k] - v * rng.random((nt, 1)) * ~end[k][:, None], norm(D + s * np.where(end[k], .2, side)[:, None] * 1.6 + rng.normal(0, spread * .4, (nt, 3)))


def wedge(p, H, R, lo=.45, back=.62):
    """The hat the wind cuts: low on the weather side, highest to leeward; nothing far out to windward."""
    x = p @ WV
    top = H * (lo + (1 - lo) * P.smooth(x, -R * .75, R * .70))
    return (p[:, 2] < top) & (x > -R * (back + .25 * (1 - p[:, 2] / H))) & (x < R * 1.55)


def crown_on(rng, st, H, R, n, lee=.9, thick=.5, h0=.18, per=5):
    """Leafy masses hung all along the stems, from low on the lee side to the top, with gaps between them."""
    bl = []
    for s in st:
        for t in np.linspace(.35, 1.12, per):
            c = s[0] + (s[-1] - s[0]) * t if t > 1 else interp(s, t)[0]
            o = norm(c * [1, 1, 0] - np.mean([q[0] for q in st], 0) * [1, 1, 0] + rng.normal(0, .4, 3) * [1, 1, 0])
            bl.append((c + o * R * rng.uniform(.05, .40) + WV * R * lee * (.10 + .35 * t) * rng.uniform(.4, 1.2) + [0, 0, H * rng.uniform(-.03, .10)], np.array([1, 1, .72]) * R * thick * rng.uniform(.62, 1.05), 1.0))
    for _ in range(5):           # low boughs, mostly on the lee side
        a = WIND_AZ + rng.normal(0, .8)
        bl.append((np.array([np.cos(a), np.sin(a), 0]) * R * rng.uniform(.55, .95) + [0, 0, H * rng.uniform(h0 + .06, h0 + .24)], np.array([1, 1, .55]) * R * thick * rng.uniform(.6, .9), .8))
    c = np.mean([q[-1] for q in st], 0)          # the heart of the crown, where the stems' own masses would leave a cleft
    for k in range(4):
        bl.append((c * [1, 1, 0] * (.55 + .15 * k) + [0, 0, H * (.40 + .13 * k)] + rng.normal(0, .08, 3) * R, np.array([1, 1, .75]) * R * thick * rng.uniform(.8, 1.05), 1.2))
    att = crown_points(rng, n, bl)
    return att[(att[:, 2] > H * h0) & wedge(att, H, R)]


def forked(rng, H, n, lean, fork=(.10, .32), reach=(.42, .66), spread=.55, r0=.10, wander=.13):
    """n crooked stems from one stool; some part from another only above the ground. -> polylines"""
    st = []
    for k in range(n):
        a = k * 2.39996 + rng.normal(0, .4)
        o = np.array([np.cos(a), np.sin(a), 0])
        h = H * rng.uniform(*reach)
        b = o * r0 * rng.uniform(.3, 1.0)
        if k >= 2 and rng.random() < .6:       # leaves an older stem low down
            q = st[rng.integers(0, 2)]
            b = interp(q, rng.uniform(*fork))[0]
        S = 12
        d = norm(o * spread * rng.uniform(.5, 1.2) + WV * lean * .5 + [0, 0, 1.0])
        q = path(rng, b, d, h * 1.05, S, wander, up=.10, wind=WV * lean * .13)
        if b[2] <= .01:
            q = np.vstack([q[0] - [0, 0, .12] - (q[1] - q[0]) * [.3, .3, 0], q])
        st.append(q)
    return st


def grow(rng, st, att, **k):
    X, par = colonise(rng, st, att, **k)
    n0 = sum(len(q) for q in st) - (len(st) - 1) * bool(k.get("join"))
    live = np.arange(len(X)) >= n0          # a stem's end that no twig grew from is a bare wire above the crown: cut it off
    for i in range(len(X) - 1, 0, -1):
        if live[i] and par[i] >= 0:
            live[par[i]] = True
    new = np.cumsum(live) - 1
    return X[live], np.where(par[live] >= 0, new[par[live]], -1)


def clothe(rng, X, par, Q, D, near=.15, lo=.40, per=2):
    """Upper wood with no leaf near it gets short leafy shoots of its own: no bare wire stands out of the crown."""
    d, _ = cKDTree(Q).query(X)
    k = np.repeat(np.where((X[:, 2] > lo * X[:, 2].max()) & (d > near) & (par >= 0))[0], per)
    if not len(k):
        return Q, D
    t = norm(X[k] - X[par[k]])
    o = norm(np.cross(t, rng.normal(0, 1, (len(k), 3))))
    return np.concatenate([Q, X[k]]), np.concatenate([D, norm(o + t * .55 + [0, 0, .25])])


def spur_twig(seed, name="birch", shape="birch", n=4, L=.24, sz=.046, fine=True, wood="pl_bark_birch", hang=.30, spurs=4, tints=.13):
    """A birch spray: a fine twig with side twigs; on last year's wood the leaves come two or three together from short spurs, on the new tips singly
    and alternately. Stalks spread, blades hang from them."""
    r = np.random.default_rng(seed)
    g = Geo()
    q0 = path(r, [0, 0, 0], [0, 1, .05], L, 5, .22, gravity=hang)
    tw = [(q0, 1.0)]
    for k in range(2):
        p, d = interp(q0, .18 + .22 * k + r.normal(0, .04))
        tw.append((path(r, p, norm(perp(r, d, .75, k * np.pi + r.normal(0, .5)) + [0, 0, -.1]), L * r.uniform(.40, .62), 4, .2, gravity=hang), .5))
    kw = [dict(teeth=3, mid=1), dict(teeth=2, mid=1), dict(teeth=3, mid=1), dict(teeth=2, mid=1), dict(teeth=2, mid=1)] if fine else [dict(teeth=1, mid=1)] * 5
    lv = [A.broad(f"{name}{(i + seed) % n}", shape, **k, fold=[.32, .10, .45, .22, .02][i], droop=[.22, .40, .12, .55, .30][i], curl=[.10, .22, .0, .16, .3][i], twist=[.2, -.35, .1, -.1, .4][i], wave=.045, wide=[1, 1.07, .92, 1.0, .96][i], pet=[.34, .28, .40, .30, .36][i], seed=seed * 9 + i) for i, k in enumerate(kw)]

    def leaf_at(p, e, z, t):
        B = basis(norm(e)[None], np.array([0, 0, 1.0]) + r.normal(0, .60, 3))
        g.stamp(lv[r.integers(5)], B * z, p[None], bend0=.4 * t, bends=.55, phase=r.random(1), tint=r.normal(.5, tints, 1))
    for w, (q, f) in enumerate(tw):
        m = len(q)
        s = np.linspace(0, 1, m)
        if fine:
            tubes(g, wood, q[None], np.linspace(.0017, .0009, m)[None] * (.8 if w else 1), sides=3, u0=r.random(), v0=.88, vscale=.2, bend=(s * .4)[None], cap=False)
        else:
            strands(g, wood, q[None], .0032, np.array([[.1, .5]]), up=r.normal(0, 1, 3), bend=(s * .4)[None], v=(.86, .92), width=lambda t: 1 - .5 * t)
        k = max(2, int(spurs * f))
        for i in range(k):
            t = .10 + .62 * (i + r.random() * .6) / k
            p, d = interp(q, t)
            a0 = i * np.pi + r.normal(0, .6)
            o = perp(r, d, 1.2, a0)
            for j in range(r.integers(2, 4)):
                leaf_at(p + o * .004, o + norm(r.normal(0, 1, 3)) * .75 + d * .25 + [0, 0, -.35], sz * r.uniform(.70, 1.12), t)
        for i in range(2 if w else 3):
            t = .80 + .1 * i
            p, d = interp(q, min(t, 1))
            leaf_at(p, (perp(r, d, .8, i * np.pi + r.normal(0, .4)) if i < 2 else d) + [0, 0, -.25], sz * r.uniform(.55, .9), t)
    return g


def stool(rng, H, n, lean, butt=.55, reach=(.45, .66), kink=.30, sweep=.52):
    """The foot of a northern birch or rowan: one short, crooked, leaning butt from which the limbs leave at different heights, sweep outward and only
    then rise, each with two or three kinks where a leader died. -> polylines, the butt first"""
    b = path(rng, [0, 0, -.12], norm(np.array([.22, 0, 1.0]) * [1, 1, 1] + rng.normal(0, .10, 3) * [1, 1, 0] + WV * .18), butt + .12, 7, .26)
    st = [b]
    for k in range(n):
        a = k * 2.39996 + rng.normal(0, .45)
        o = np.array([np.cos(a), np.sin(a), 0])
        if o @ WV < -.5:
            o = norm(o + WV * .7)        # little survives to windward
        t = 1.0 if k == 0 else np.clip(.50 + .50 * rng.random() ** .8, 0, 1)
        p0, _ = interp(b, t)
        h = H * rng.uniform(*reach)
        S = 15
        q, d = [p0], norm(o * sweep * rng.uniform(.6, 1.3) + [0, 0, .80 + (.4 if k == 0 else 0)] + WV * lean * .4)
        at = set(rng.choice(np.arange(3, S - 2), 3, replace=False).tolist())
        for i in range(S - 1):
            f = i / (S - 1)
            # first outwards, then up to the light, and all of it pushed downwind; long branches sag a little before they turn up
            out = np.linalg.norm(q[-1][:2]) / H
            d = norm(d + (rng.normal(0, .16, 3) + np.array([0, 0, .24 * P.smooth(f, .05, .35) - .01]) + WV * lean * (.10 + .30 * f)) - np.append(q[-1][:2], 0) / H * 1.6 * max(0, out - .16))
            if i in at:
                d = norm(d + norm(np.cross(d, rng.normal(0, 1, 3))) * kink * rng.uniform(.6, 1.3))
            q.append(q[-1] + d * h * 1.12 / (S - 1))
        st.append(np.array(q))
    return st


def stubs(g, rng, mat, X, r, runs, dep, n, vm, bark_v=None):
    """Dead stubs: what is left of boughs that the wind took."""
    k = np.where((r > .014) & (X[:, 2] > .35) & (dep > .5))[0]
    if len(k) < 4:
        return
    k = rng.choice(k, min(n, len(k)), replace=False)
    S = 4
    a = rng.random(len(k)) * 6.28
    d = norm(np.column_stack([np.cos(a), np.sin(a), rng.uniform(.0, .9, len(k))]))
    L = rng.uniform(.05, .28, len(k))
    s = np.linspace(0, 1, S)
    Q = X[k][:, None] + d[:, None] * (s[None] * L[:, None])[..., None] + rng.normal(0, .012, (len(k), S, 3)) * s[None, :, None]
    R = (r[k] * rng.uniform(.25, .45, len(k)))[:, None] * (1 - .55 * s[None])
    tubes(g, "pl_deadwood", Q, R, sides=5, vscale=1.4, u0=rng.random(len(k)), v0=rng.random(len(k)), cap=True)


def masses(rng, st, H, R, n, k=11, lo=.30, size=(.40, .66), lee=.5):
    """The crown as separate leafy masses along the outer half of each limb, larger and thicker to leeward, with sky between them."""
    bl = []
    for s in st[1:]:
        m = max(3, k // max(1, len(st) - 1))
        for t in np.linspace(.40, 1.02, m) + rng.uniform(-.10, .10, m) / m * 3:      # no long bare stretch with a ball on its end
            c = s[-1] + (s[-1] - s[-3]) * (t - 1) * 2 if t > 1 else interp(s, t)[0]
            o = norm(rng.normal(0, 1, 3) * [1, 1, .4])
            z = rng.uniform(*size) * R
            bl.append((c + o * z * .55 + WV * R * lee * rng.uniform(.0, .55), np.array([1.15, 1.15, .62]) * z, z ** 2))
    for _ in range(4):           # low boughs to leeward, nearly to the ground
        a = WIND_AZ + rng.normal(0, .9)
        z = rng.uniform(*size) * R * .9
        bl.append((np.array([np.cos(a), np.sin(a), 0]) * R * rng.uniform(.6, 1.0) + [0, 0, H * rng.uniform(lo, lo + .15)], np.array([1.2, 1.2, .5]) * z, z ** 2 * .8))
    att = crown_points(rng, n, bl)
    return att[(att[:, 2] > H * lo * .55) & wedge(att, H * 1.08, R * 1.15)]


def birch(seed=1, H=5.2, stems=5, lean=.34, sprays=2700, name="birch", n=4, R=1.9, reach=(.50, .72), near=.17, butt=.55, sz=.050, k=15):
    """Downy birch of an exposed northern hillside, after _refs/plants/birch1.jpg: a short gnarled black butt, crooked white limbs that sweep out and rise,
    a crown of separate airy masses leaning with the wind."""
    rng = np.random.default_rng(seed)
    g = Geo()
    st = stool(rng, H, stems, lean, butt, reach)
    att = masses(rng, st, H, R, 6500, k=k)
    X, par = grow(rng, st, att, step=.085, di=1.0, dk=.165, wind=.10, up=.03, wander=.26, iters=200, join=True)
    X, r, runs, ch, dep = branches(X, par, tip=.0016, power=2.2, taper=.0040)
    r[:7] = np.maximum(r[:7], r[3:7].max() * np.linspace(1.62, 1.22, 7))       # the butt is stouter than its limbs together would make it
    pp = lambda x: x / .55 * .25        # .55 m of bark to a quarter of the picture: square texels at .55 m round  # noqa: E731

    def vm(r0, s, d):
        if r0 > .022:
            e = .469 if butt > .6 else .156          # black fissured bark up to here, folded back and forth in its narrow band so that it is not stretched
            return np.where(d < e, fold(pp(d), .004, .075), fold(pp(d - e), .075, .58))
        return fold(pp(s) + rng.random(), .66, .97)
    draw_wood(g, "pl_bark_birch", X, r, runs, dep, rng, vm, H, rep=.50, flare=.9, bump=.16, ds=.05)
    stubs(g, rng, "pl_deadwood", X, r, runs, dep, 16, vm)
    i, Q, D, end = tips(X, r, par, ch, .0060, 1)
    Q, D = clothe(rng, X, par, *many(rng, X, par, i, end, sprays), near=near, per=1)
    ao = depth_ao(Q, Q)
    hi = ao > np.percentile(ao, 45)
    A1 = [spur_twig(seed * 10 + j, name, "birch", n, .20 + .02 * j, sz, True) for j in range(7)]
    A2 = [spur_twig(seed * 10 + 50 + j, name, "birch", n, .22 + .02 * j, sz * 1.08, False) for j in range(5)]
    stamp_tips(g, A1, Q[hi], D[hi], rng, .7, (.85, 1.2), .25, cz=ao[hi], up=-.25)
    stamp_tips(g, A2, Q[~hi], D[~hi], rng, .7, (.85, 1.2), .25, cz=ao[~hi], up=-.25)
    return g


def rowan(seed=1, H=4.6, stems=3, lean=.30, nt=620, berries=.30, R=1.6, butt=.7, k=12):
    """Rowan: a short stout grey stem that parts low into crooked limbs and a full head, combed by the wind; feathered leaves, scarlet bunches on the light side."""
    rng = np.random.default_rng(seed)
    g = Geo()
    st = stool(rng, H, stems, lean, butt, (.44, .62), kink=.28, sweep=.50)
    att = masses(rng, st, H, R, 3800, k=k, size=(.42, .68), lee=.35)
    X, par = grow(rng, st, att, step=.09, di=1.2, dk=.21, wind=.06, up=.12, wander=.20, join=True)
    X, r, runs, ch, dep = branches(X, par, tip=.0032, power=2.2, taper=.0055, relax=6)
    r[:7] = np.maximum(r[:7], r[3:7].max() * np.linspace(1.4, 1.12, 7))
    draw_wood(g, "pl_bark_rowan", X, r, runs, dep, rng, lambda r0, s, d: d / .45, H, rep=.45, flare=.7, bump=.06, ds=.06)
    stubs(g, rng, "pl_deadwood", X, r, runs, dep, 7, None)
    i, Q, D, end = tips(X, r, par, ch, .0100, 1)
    Q, D = clothe(rng, X, par, *many(rng, X, par, i, end, nt), near=.26, per=1)
    ao = depth_ao(Q, Q, .5)
    b = (ao > np.percentile(ao, 35)) & (rng.random(len(Q)) < berries)
    hi = ao > np.percentile(ao, 62)
    stamp_tips(g, [rowan_twig(seed * 10 + j, .13, 4, fine=True) for j in range(5)], Q[~b & hi], D[~b & hi], rng, .5, (.85, 1.15), .22, cz=ao[~b & hi], up=.05)
    stamp_tips(g, [rowan_twig(seed * 10 + 20 + j, .13, 4, fine=False) for j in range(4)], Q[~b & ~hi], D[~b & ~hi], rng, .5, (.85, 1.15), .22, cz=ao[~b & ~hi], up=.05)
    if b.any():
        stamp_tips(g, [rowan_twig(seed * 10 + 7 + j, .13, 3, True, fine=True) for j in range(3)], Q[b], D[b], rng, .5, (.85, 1.15), .15, cz=ao[b])
    return g


def pine_card(k, L, seed):
    """One drawn spray (cell k of pl_pine) on a bent 4 x 2 sheet, its stem on the Y axis."""
    r = np.random.default_rng(seed)
    S, X = np.meshgrid(np.linspace(0, 1, 5), np.linspace(-1, 1, 3), indexing="ij")
    z = (.10 * np.sin(S * 2.6) * r.choice([-1, 1]) + .10 * (np.abs(X) ** 1.5) * r.choice([-1, 1])) * L
    p = np.stack([X * L / 2, S * L - .03 * L, z], -1).reshape(-1, 3)
    i = np.arange(15).reshape(5, 3)
    a, b, e, f = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    t = np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, f], 1)])
    uv = np.stack([(k % 2) * .5 + .25 + .249 * X, .5 - (k // 2) * .5 + .002 + .496 * S], -1).reshape(-1, 2)
    return Geo().add("pl_pine", p, norm(P.vnormals(p, t) + np.stack([X * .7, 0 * X + .3, 0 * X], -1).reshape(-1, 3)), uv, np.stack([.2 + .8 * S, 0 * S + .5, 0 * S + .5, .55 + .45 * S], -1).reshape(-1, 4), t)


def pine_shoot(seed, L=.12, pairs=44):
    """A Scots pine shoot: needles two by two, 5-7 cm long and 1.6 mm wide, blue-green, crowded into a brush behind a resinous bud. +Y."""
    r = np.random.default_rng(seed)
    g = Geo()
    q = path(r, [0, 0, 0], [0, 1, .25], L, 5, .12, up=.5)
    s = np.linspace(0, 1, 5)
    tube_v(g, "pl_bark_pine", q[None], np.linspace(.0040, .0030, 5)[None], 5, 1, (.80 + .1 * s)[None], (s * .25)[None], r, None)
    t = 1 - .92 * ((np.arange(pairs) + .5) / pairs) ** 1.15
    c, d = [np.array(x) for x in zip(*[interp(q, k) for k in t])]
    root, dr = [], []
    for i in range(pairs):
        for sg in (-1, 1):
            root.append(c[i]); dr.append(perp(r, d[i], np.clip(1.02 - .62 * t[i] ** 3 + r.normal(0, .14), .12, 1.3), i * 2.39996 + sg * .13))
    root, dr = np.array(root), norm(np.array(dr) + [0, 0, .10])
    m = len(root)
    old = np.repeat(t < .28, 2)
    diamonds(g, "pl_bloom", root, dr, r.normal(0, 1, (m, 3)) + [0, 0, .6], r.uniform(.050, .072, m) * np.where(old, .85, 1), .00185, np.where(old, r.choice([23, 23, 28], m), r.choice([21, 21, 22, 23], m)), mid=.30, fold=-.35, bend0=.25, bends=.35, phase=np.repeat(r.random(pairs), 2), tint=.42 + .22 * np.repeat(t, 2) + r.normal(0, .10, m), curl=r.normal(0, .07, m), rnd=.8)
    b = q[-1:]
    needles(g, "pl_needle", b, norm(q[-1] - q[-2])[None], np.array([[0, 0, 1.0]]), .017, .0062, 5, bend0=.3, bends=0)
    return g


def pine(seed=1, H=9.0, lean=.34, nt=1650, R=2.6, plates=13, bare=.34, rad=1.0):
    """Wind-flagged Scots pine: a crooked trunk, plated grey below and fox-red above, limbs swept to leeward carrying domed clouds of needles, dead antlers on the weather side."""
    rng = np.random.default_rng(seed)
    g = Geo()
    c0 = trunk(rng, H * .84, lean, S=9, wander=.17, curve=1.7)
    st = [CubicSpline(np.linspace(0, 1, 9), c0)(np.linspace(0, 1, 40))]
    bl = []
    for i in range(plates):
        t = (i + .5) / plates
        p, _ = interp(st[0], bare + (1 - bare) * t)
        away = WV * R * rng.uniform(.10, 1.0) * (1.15 - .55 * t) + SIDE * R * rng.normal(0, .52) * (1.05 - .45 * t)
        bl.append((p + away + [0, 0, H * .05 + rng.normal(0, .1)], np.array([.36, .36, .15]) * R * rng.uniform(.75, 1.15), 1.0))
    bl.append((st[0][-1] + WV * .35 + [0, 0, H * .05], np.array([.62, .55, .24]) * R, 2.0))
    bl.append((interp(st[0], .80)[0] - WV * R * .35 + [0, 0, .3], np.array([.30, .30, .12]) * R, .6))
    att = crown_points(rng, 4200, bl)
    X, par = colonise(rng, st, att[att[:, 2] > H * bare * .75], step=.115, di=1.9, dk=.19, wind=.08, up=.12, wander=.20)
    X, r, runs, ch, dep = branches(X, par, tip=.0034, power=2.2, taper=.0070 * rad, relax=5)
    pp = lambda x: x / .75 * .25  # noqa: E731

    def vm(r0, s, d):
        if r0 > .035:
            a, b = H * .40, H * .56
            return np.where(d < a, fold(pp(d), .01, .27), np.where(d < b, .27 + (np.clip(d, a, b) - a) / (b - a) * .28, fold(pp(d - b), .55, .69)))
        return fold(pp(s) + rng.random(), .55, .69) if r0 > .013 else fold(pp(s) + rng.random(), .78, .97)
    draw_wood(g, "pl_bark_pine", X, r, runs, dep, rng, vm, H, rep=.75, flare=.45, bump=.045, ds=.06)
    for _ in range(8):      # dead limbs, broken off, silver
        p, d = interp(st[0], rng.uniform(.20, .75))
        e = norm(perp(rng, d, 1.35) - WV * .6 + [0, 0, -.1])
        L = rng.uniform(.3, 1.2)
        q = path(rng, p, e, L, 11, .30, wind=WV * .15)
        tubes(g, "pl_deadwood", q[None], (np.interp(np.linspace(0, 1, 11), [0, .1, 1], [.034, .022, .007]) * (L ** .5))[None], sides=8, urep=1, vscale=1.2, u0=rng.random(), bend=.05)
        for _k in range(4):
            p2, d2 = interp(q, rng.uniform(.35, .95))
            tubes(g, "pl_deadwood", path(rng, p2, perp(rng, d2, .8), L * rng.uniform(.15, .4), 6, .3)[None], np.linspace(.0065, .0016, 6)[None], sides=5, urep=1, vscale=1.5, bend=.08)
    i, Q, D, end = tips(X, r, par, ch, .0105, 1)
    # clouds of needles: drawn sprays, three crossed about every shoot, and among them shoots of real needles that make the outline
    Q, D = many(rng, X, par, i, end, nt)
    ao = depth_ao(Q, Q, .4)
    n = len(Q)
    D = norm(D + norm(Q - (Q.mean(0) * .3 + interp(st[0], .6)[0] * .7)) * .25 + rng.normal(0, .22, (n, 3)) + [0, 0, .42])
    ph, tn, sc = rng.random(n), rng.normal(.68, .13, n), rng.uniform(.25, .34, n)
    T_ = [pine_card(k, 1.0, seed * 3 + k + 4 * v) for v in range(2) for k in range(4)]
    for c in range(3):
        k = rng.integers(0, 8, n)
        B = basis(norm(D + rng.normal(0, .16, (n, 3))), roll=rng.random(n) * .5 + c * 1.047 + ph * 6.28)
        for v in range(8):
            m = k == v
            g.stamp(T_[v], B[m] * sc[m][:, None, None], Q[m], bend0=.35, bends=.45, phase=ph[m], tint=tn[m], ao=.45 + .55 * ao[m])
    o = np.argsort(-ao + rng.normal(0, .15, n))[:int(n * .20)]
    stamp_tips(g, [pine_shoot(seed * 10 + j, .11 + .012 * j, 40) for j in range(5)], Q[o], D[o], rng, .5, (1.0, 1.4), .0, cz=ao[o], up=.15, bend0=.35, bends=.45)
    return g


BOX = [(.306, .128, .689, .955), (.808, .150, .632, .960), (.483, .172, .2245, .600), (.789, .162, .171, .548)]      # the scanned twigs: stem u, half width, v0, v1


def spruce_card(k, L, seed, flat=1.0):
    """One scanned twig on a bent 4 x 2 sheet, its stem on the Y axis, side twigs hanging a little."""
    r = np.random.default_rng(seed)
    uc, hw, v0, v1 = BOX[k]
    w = L * 2 * hw / (v1 - v0)
    S, X = np.meshgrid(np.linspace(0, 1, 5), np.linspace(-1, 1, 3), indexing="ij")
    z = -.10 * S ** 2 * L - .16 * np.abs(X) ** 1.4 * w * flat + .015 * L * np.sin(S * 5 + r.random() * 6)
    p = np.stack([X * w / 2, S * L, z], -1).reshape(-1, 3)
    i = np.arange(15).reshape(5, 3)
    a, b, e, f = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    t = np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, f], 1)])
    return Geo().add("pl_spruce", p, norm(P.vnormals(p, t) + np.stack([X * .6, 0 * X + .1, 0 * X], -1).reshape(-1, 3)), np.stack([uc + hw * X, v0 + (v1 - v0) * S], -1).reshape(-1, 2), np.stack([.2 + .8 * S, 0 * S + .5, 0 * S + .5, .75 + .25 * S], -1).reshape(-1, 4), t)


def spruce(seed=1, H=8.0, lean=.10, flag=.62, R=1.9, gap=.30):
    """Flagged spruce: uneven whorls with weaker boughs between, each bough feathered with twigs that hang, long and streaming to leeward,
    short and half dead to windward; a pointed leader."""
    rng = np.random.default_rng(seed)
    g = Geo()
    S = 40
    c0 = trunk(rng, H, lean, S=9, wander=.05, curve=1.5)
    t = np.linspace(0, 1, S)
    s0 = CubicSpline(np.linspace(0, 1, 9), c0)(t)
    rad = .125 * (H / 8) * (1 - t) ** .9 + .004
    rad = rad * (1 + .7 * np.exp(-t * H / .20))
    wob = 1 + .035 * T_noise(rng, 1, S, 18)
    th = np.linspace(0, 2 * np.pi, 19)
    wob[0] += np.exp(-t * H / .16)[:, None] * .35 * np.maximum(0, np.cos(2.5 * th + 1))[None]; wob[..., -1] = wob[..., 0]
    tubes(g, "pl_bark_spruce", s0[None], rad[None], sides=18, urep=1, vscale=1.3, bend=(t ** 2 * .35)[None], wob=wob)
    # where the boughs stand: a whorl every `gap`, closer towards the top, and strays between
    hs, w = [], .5
    while w < H * .985:
        hs += [(w + rng.normal(0, .02), 1.0)] * int(rng.integers(4, 7)) + [(w + gap * rng.uniform(.2, .8), rng.uniform(.4, .75)) for _ in range(rng.integers(3, 6))]
        w += gap * rng.uniform(.75, 1.25) * (1.05 - .55 * w / H)
    Cd = [spruce_card(k, 1.0, seed + k) for k in range(4)]
    Q2, D2, U2, L2, A2 = [], [], [], [], []
    tw = []
    for j, (z, f) in enumerate(hs):
        h = min(z / H, .999)
        a = j * 2.39996 + rng.normal(0, .3)
        o = np.array([np.cos(a), np.sin(a), 0])
        lee = o @ WV
        prof = (1 - h) ** .80 * min(1, .55 + 2.2 * h) + .025
        L = max(.10, R * prof * np.clip(.66 + flag * lee, .16, 1.4) * f * rng.uniform(.74, 1.18))
        p, d = interp(s0, min(h, .995))
        dead = (lee < -.30 and rng.random() < .55 or h < .13) and h < .9
        n = 12
        droop = .55 * (1 - h) ** 1.3
        q = path(rng, p, norm(o + WV * flag * .45 + [0, 0, .75 * h ** 1.5 - .10 + rng.normal(0, .12)]), L, n, .08, gravity=droop, wind=WV * .10)
        x = np.linspace(0, 1, n)
        q[:, 2] += .10 * L * np.clip(x - .6, 0, 1) ** 2 * 6 * (1 - h)            # the ends turn up again
        tubes(g, "pl_deadwood" if dead else "pl_bark_spruce", q[None], (np.interp(x, [0, .06, 1], [1.7, 1, .22]) * (.0055 + .0095 * L))[None], sides=6, urep=1, vscale=2.0, u0=rng.random(), bend=(x * .5 * min(1, L))[None], cap=False)
        if dead:
            for _k in range(int(3 + 5 * L)):
                p2, d2 = interp(q, rng.uniform(.2, 1))
                tubes(g, "pl_deadwood", path(rng, p2, perp(rng, d2, .9), rng.uniform(.08, .24), 4, .3)[None], np.linspace(.0030, .0008, 4)[None], sides=3, urep=1, vscale=2, bend=.2)
            continue
        m = max(2, int(L / .062))
        for i in range(m):
            u = .10 + .90 * (i + .5) / m
            p2, d2 = interp(q, u)
            y = norm(np.cross(d2, [0, 0, 1.0]))
            l = np.clip(.52 * L * (1 - u) ** .8 * min(1, .55 + 1.6 * u) + .085, .09, .40) * rng.uniform(.8, 1.2)
            sg = 1 if i % 2 else -1
            hang = .20 + .55 * (1 - h) * rng.uniform(.5, 1.3)
            e = norm(d2 * .85 + y * sg * .85 + [0, 0, -hang])
            Q2.append(p2); D2.append(e); U2.append(norm(np.array([0, 0, 1.0]) + rng.normal(0, .25, 3))); L2.append(l); A2.append(.50 + .50 * u)
            tw.append((p2, p2 + e * l * .8 - [0, 0, .08 * l], .0016 + .004 * l))
            if rng.random() < .55:        # a second twig below: gives the bough its depth
                Q2.append(p2); D2.append(norm(d2 * .7 + y * -sg * .5 + [0, 0, -hang - .45])); U2.append(rng.normal(0, 1, 3)); L2.append(l * .8); A2.append(.40 + .4 * u)
        Q2.append(q[-2]); D2.append(norm(q[-1] - q[-3])); U2.append(np.array([0, 0, 1.0])); L2.append(min(.30, .12 + .2 * L)); A2.append(1.0)
    for k in range(5):           # the leader: upright, bristled all round
        Q2.append(s0[-1] - [0, 0, .20]); D2.append(norm(np.array([rng.normal(0, .05), rng.normal(0, .05), 1.0]))); U2.append(np.array([np.cos(k * 1.257), np.sin(k * 1.257), 0])); L2.append(.42 if k else .50); A2.append(1.0)
    Q2, D2, U2, L2, A2 = map(np.array, (Q2, D2, U2, L2, A2))
    B = basis(D2, U2)
    n = len(Q2)
    k = np.where(L2 > .22, rng.choice([2, 3, 1], n), rng.choice([0, 1, 3], n))
    ph = rng.random(n)
    for i in range(4):
        m = k == i
        g.stamp(Cd[i], B[m] * L2[m][:, None, None] * 1.12, Q2[m], bend0=.35, bends=.45, phase=ph[m], tint=rng.normal(.80, .14, m.sum()), ao=.35 + .65 * A2[m])
        c, s = np.cos(1.25), np.sin(1.25)       # and once more, rolled about the same stem: no twig is a flat card from any side
        Ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        mm = m & (rng.random(n) < .8)
        g.stamp(Cd[(i + 1) % 4], B[mm] @ Ry * L2[mm][:, None, None] * .92, Q2[mm], bend0=.35, bends=.45, phase=ph[mm], tint=rng.normal(.74, .14, mm.sum()), ao=A2[mm] * .9)
    a, b, w = [np.array(q) for q in zip(*tw)]
    strands(g, "pl_bark_spruce", np.stack([a, (a + b) / 2, b], 1), w * 1.6, np.array([[0, .2]]).repeat(len(a), 0), up=rng.normal(0, 1, (len(a), 3)), bend=.4, v=(0, .2), width=lambda x: 1 - .6 * x)
    return g


# ------------------------------------------------------------------------------------------------------------ dead timber
def timber(g, C, R, K, rng, mat="pl_deadwood", twist=.6, lobes=.07, checks=14, depth=.16, knots=4, ends=("worn", "worn"), grain=.012, rep=.75, bend=0.0, cap=9, flare=None, damp=False):
    """Barkless wood with its grain modelled: spiral drying checks that open and close, raised knots with the grain parting round them, fine ridges, and ends worn round or snapped to splinters.
    C (S,3) centre line, R (S,) radii, K points round."""
    S = len(C)
    t = np.linspace(0, 1, S)
    ln = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    th = np.linspace(0, 2 * np.pi, K + 1)
    tw = (t * twist)[:, None]
    ph = rng.random(8) * 6.28
    f = 1 + lobes * (np.sin(2 * th + tw + ph[0] + 1.5 * np.sin(3 * t + ph[1])[:, None]) + .6 * np.sin(3 * th + 1.4 * tw + ph[2]) + .3 * np.sin(5 * th + 2 * tw + ph[3]))
    n1 = np.stack([gaussian_filter1d(gaussian_filter1d(rng.normal(size=(S, K)), s1, axis=0, mode="nearest"), s2, axis=1, mode="wrap") for s1, s2 in ((S * .03, .8), (S * .010, 2.5), (S * .04, K * .03))])
    n1 /= n1.std((1, 2), keepdims=True)
    fine = n1[0] * .55 + n1[1] * .5 + n1[2] * .9
    # shift the fine ridges round with the spiral
    sh = (t * twist / (2 * np.pi) * K).astype(int)
    fine = np.stack([np.roll(fine[i], sh[i]) for i in range(S)])
    f = f + grain * np.concatenate([fine, fine[:, :1]], 1)
    mean = R.mean()
    for _ in range(checks):
        a, w = rng.random() * 6.28, rng.uniform(.018, .050) * (.10 / mean) ** .3
        u0 = rng.uniform(-.2, .8); u1 = u0 + rng.uniform(.15, .8)
        wig = .10 * np.sin(t * rng.uniform(5, 14) + rng.random() * 6) + .03 * np.sin(t * 40 + rng.random() * 6)
        dd = np.angle(np.exp(1j * (th[None] - a - tw - wig[:, None])))
        env = (P.smooth(t, u0, u0 + .10) * (1 - P.smooth(t, u1 - .10, u1)))[:, None] * rng.uniform(.4, 1)
        f = f - depth * env * np.exp(-np.abs(dd / w) ** 1.3) + depth * .16 * env * np.exp(-((np.abs(dd) - 2.4 * w) / (1.3 * w)) ** 2)
    kn = []
    for _ in range(knots):
        s0, a0, w = rng.uniform(.08, .92), rng.random() * 6.28, rng.uniform(.035, .075)
        dd = np.angle(np.exp(1j * (th[None] - a0))) * np.interp(s0, t, R)
        q = np.hypot(dd, (ln[:, None] - s0 * ln[-1]) / 1.7) / w
        f = f + .30 * np.exp(-(q / .8) ** 2) * (.5 + .5 * rng.random()) - .10 * np.exp(-((q - .25) / .22) ** 2) + .05 * np.exp(-((q - 1.5) / .4) ** 2)
        kn.append((s0, a0, w))
    f[:, -1] = f[:, 0]
    T_, a, b = [q[0] for q in P.frames(C[None])]
    rows, vs = [], []
    ring = a[:, None] * np.cos(th)[None, :, None] + b[:, None] * np.sin(th)[None, :, None]
    body = C[:, None] + ring * (R[:, None] * f)[..., None]
    v = ln / rep

    def end(i, sg, kind):
        """Rows that close one end: i row index, sg +1 outwards along the axis."""
        out, vv = [], []
        ax, r0 = T_[i] * sg, R[i] * f[i]
        if kind == "worn":
            jag = gaussian_filter1d(rng.normal(size=K), K * .05, mode="wrap"); jag = np.append(jag, jag[0]) / (jag.std() + 1e-6)
            for j in range(1, cap + 1):
                x = j / cap
                rr = np.cos(x * np.pi / 2) ** .62
                z = R[i] * (.50 * np.sin(x * np.pi / 2) + .10 * jag * (1 - x) * x * 3 + .05 * rng.normal(size=K + 1) * (1 - x))
                z[-1] = z[0]
                out.append(C[i] + ring[i] * (r0 * max(rr, .004))[:, None] + ax * z[:, None])
                vv.append(v[i] + sg * x * R[i] / rep)
        else:            # broken: long splinters at one side, a torn hollow inside
            hh = gaussian_filter1d(rng.normal(size=K), K * .035, mode="wrap"); hh = hh / hh.std()
            big = 1.6 * np.maximum(0, np.cos(th[:-1] - rng.random() * 6.28)) ** 1.5
            h0 = np.clip(.5 + .45 * hh + big + .25 * rng.normal(size=K), 0, 4); h0 = np.append(h0, h0[0])
            for j in range(1, cap + 1):
                x = j / cap
                if j <= 3:
                    rr, z = 1 - .10 * x, h0 * R[i] * (j / 3)
                else:
                    y = (j - 3) / (cap - 3)
                    sp = np.append(q_ := np.clip(.3 + .5 * gaussian_filter1d(rng.normal(size=K), 1.2, mode="wrap") * 2, -.3, 2), q_[0])
                    rr, z = (.90 - .1 * x) * (1 - y) ** .8 + .004, R[i] * (h0 * (1 - y) * .55 + sp * .5 * (1 - y) - .25 * y)
                out.append(C[i] + ring[i] * (r0 * rr)[:, None] + ax * np.asarray(z)[:, None])
                vv.append(v[i] + sg * x * 2 * R[i] / rep)
        return out, vv
    e0, v0 = end(0, -1, ends[0]) if ends[0] else ([], [])
    e1, v1 = end(S - 1, 1, ends[1]) if ends[1] else ([], [])
    Pp = np.concatenate([np.stack(e0[::-1]) if e0 else np.zeros((0, K + 1, 3)), body, np.stack(e1) if e1 else np.zeros((0, K + 1, 3))])
    V = np.concatenate([v0[::-1], v, v1])
    n = len(Pp)
    Pp[:, -1] = Pp[:, 0]
    ur = max(1, round(2 * np.pi * mean / min(rep, .75)))      # rep > .75: long logs carry the picture stretched along the grain, so it does not come round so often
    uv = np.stack([np.broadcast_to(np.linspace(0, ur, K + 1)[None], (n, K + 1)), np.broadcast_to(V[:, None], (n, K + 1))], -1)
    i = np.arange(n * (K + 1)).reshape(n, K + 1)
    q = [i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()]
    tr = np.concatenate([np.stack([q[0], q[1], q[2]], 1), np.stack([q[0], q[2], q[3]], 1)])
    nn = P.vnormals(Pp.reshape(-1, 3), tr).reshape(n, K + 1, 3)
    m = norm(nn[:, 0] + nn[:, -1]); nn[:, 0] = nn[:, -1] = m
    ao = np.ones((n, K + 1)); ao[len(e0):len(e0) + S] = np.clip(1 + (f - gaussian_filter1d(f, 4, axis=1, mode="wrap")) * (5 if K > 40 else 2.2), .35 if K > 40 else .72, 1)
    bd = np.zeros(n); bd[len(e0):len(e0) + S] = t * bend; bd[len(e0) + S:] = bend
    dn = np.clip(-nn[..., 2], 0, 1) if damp else 0
    col = np.stack(np.broadcast_arrays(bd[:, None], .5, np.clip(.5 + .10 * np.sin(V * 2)[:, None] - .5 * dn, 0, 1), ao * (1 - .35 * dn)), -1)
    g.add(mat, Pp, nn, uv, col.reshape(-1, 4), tr)
    return kn


def smooth_line(c, n):
    return CubicSpline(np.linspace(0, 1, len(c)), c)(np.linspace(0, 1, n))


def snag(seed=1, H=4.6, lean=.22, limbs=11):
    """A dead pine: barkless, silver, spiral-checked, snapped off in long splinters, a few antler limbs, buttressed at the foot."""
    rng = np.random.default_rng(seed)
    g = Geo()
    S, K = 170, 84
    t = np.linspace(0, 1, S)
    s0 = smooth_line(trunk(rng, H, lean, S=8, wander=.09, curve=1.4), S)
    R = .150 * (H / 4.6) ** .8 * (1 - .50 * t) * (1 + .85 * np.exp(-t * H / .17))
    timber(g, s0, R, K, rng, twist=2.6, lobes=.06, checks=22, depth=.17, knots=9, ends=(None, "broken"), bend=.05, cap=12)
    p = g.merged("pl_deadwood")[0]           # buttresses where the roots ran out
    a = np.arctan2(p[:, 1] - s0[0, 1], p[:, 0] - s0[0, 0])
    k = np.exp(-np.maximum(p[:, 2], 0) / .20) * (.42 * np.maximum(0, np.cos(2.5 * (a + 1))) ** 1.4 + .22 * np.maximum(0, np.cos(3 * a + 2)))
    c = np.stack([np.interp(p[:, 2], s0[:, 2], s0[:, j]) for j in range(2)], 1)
    p[:, :2] += (p[:, :2] - c) * k[:, None]
    for j in range(limbs):
        h = rng.uniform(.28, .95)
        q0, d = interp(s0, h)
        a = rng.random() * 6.28
        o = np.array([np.cos(a), np.sin(a), 0]) + WV * .45
        L = rng.uniform(.25, 1.15) * (1.15 - .4 * h) * (.30 if j % 3 == 0 else 1) * (H / 4.6)
        r1 = np.interp(h, t, R)
        q = smooth_line(path(rng, q0, norm(o + [0, 0, .25]), L + r1, 7, .11, up=.02, wind=WV * .05), 34)
        r0 = np.minimum(.017 + .026 * L, r1 * .5)
        x = np.linspace(0, 1, 34)
        timber(g, q, r0 * (np.interp(x, [0, .12, 1], [1.0, .92, .30]) + 1.1 * np.exp(-x * (L + r1) / (r1 * .55))), 16, rng, twist=1.5, checks=4, depth=.14, knots=1, ends=(None, "broken"), bend=.08, cap=5, rep=.5)
        for _k in range(int(L * 4)):
            p2, d2 = interp(q, rng.uniform(.35, .97))
            tubes(g, "pl_deadwood", smooth_line(path(rng, p2, perp(rng, d2, .75), L * rng.uniform(.10, .32), 5, .22, up=.1, wind=WV * .1), 9)[None], (np.interp(np.linspace(0, 1, 9), [0, .15, 1], [.013, .0085, .0018]) * L ** .5)[None], sides=6, urep=1, vscale=1.5, bend=.12)
    return g


def driftwood(seed=1, L=3.2, R=.14, root=False, arms=3, S=230, K=110):
    """A sea-worn Siberian log: salt-bleached, deeply checked, its ends rounded by the shingle, broken stubs of limbs; or a whole butt with the worn claw of its roots.
    Lies along X, bedded in the shore."""
    rng = np.random.default_rng(seed)
    g = Geo()
    M = "pl_driftwood"
    t = np.linspace(0, 1, S)
    bow = rng.normal(0, .035, 2) * L
    c = np.column_stack([(t - .5) * L, bow[0] * np.sin(np.pi * t) + .008 * L * np.sin(t * 7 + seed), R * .80 + abs(bow[1]) * .2 * np.sin(np.pi * t)])
    r = R * (1 - .36 * t) * (1 + .05 * np.sin(t * 9 + seed))
    if root:
        r = r * (1 + .85 * np.exp(-t * L / (R * 1.9)))
        c[:, 2] += R * .55 * np.exp(-t * L / (R * 3))
    kn = timber(g, c, r, K, rng, M, twist=rng.uniform(.5, 1.6) * rng.choice([-1, 1]), lobes=.075, checks=26, depth=.20, knots=6, ends=("worn", "broken" if seed % 2 else "worn"), cap=14, grain=.016, rep=1.6, damp=True)
    if root:
        p = g.merged(M)[0]
        a = np.arctan2(p[:, 2] - c[0, 2], p[:, 1] - c[0, 1])
        x = (p[:, 0] - c[0, 0]) / R
        k = np.exp(-np.maximum(x, 0) / 1.5)
        p[:, 1:] += (p[:, 1:] - c[0, 1:]) * (k * (.55 * np.maximum(0, np.cos(3.5 * a + 1)) ** 1.6 + .25 * np.maximum(0, np.cos(2 * a + 3))))[:, None]
        p[:, 2] = np.maximum(p[:, 2], -.03)
    for j, (s0, a0, w) in enumerate(kn[:arms]):     # stubs grow out of the knots
        q0, d = interp(c, s0)
        rr = np.interp(s0, t, r)
        _, a, b = [q[0] for q in P.frames(c[None])]
        i = int(s0 * (S - 1))
        o = a[i] * np.cos(a0) + b[i] * np.sin(a0)
        if o[2] < -.4:
            o = -o
        l = rng.uniform(.25, 1.1) * R * (1 if j else 1.7)
        q = smooth_line(path(rng, q0 + o * rr * .35, norm(o + d * .45), l + rr * .65, 5, .15), 40)
        x = np.linspace(0, 1, 40)
        timber(g, q, R * rng.uniform(.16, .26) * (1 - .35 * x) * (1 + .9 * np.exp(-x * (l + rr) / (rr * .45))), 30, rng, M, twist=.8, checks=7, depth=.18, knots=1, ends=(None, "broken" if j % 2 else "worn"), cap=7, rep=.5, damp=True)
    if root:
        # the heart of the plate: a worn, lumpy face of wood from which the roots run out, so nothing looks into the log
        x = np.linspace(0, 1, 40)
        hc = np.column_stack([c[0, 0] + R * (.55 - 1.25 * x), 0 * x, c[0, 2] + 0 * x])
        timber(g, hc, R * 1.42 * np.sqrt(np.clip(1 - (x * .96) ** 3.0, .03, 1)), 90, rng, M, twist=.4, lobes=.14, checks=12, depth=.16, knots=4, ends=(None, "worn"), cap=8, rep=.7, damp=True)
        n = 12
        for j in range(n):           # stout, flattened, tapering, most of them snapped; they bend gently and never curl
            a = j * 2 * np.pi / n + rng.normal(0, .17)
            o = np.array([0, np.cos(a), np.sin(a)])
            big = rng.random() < .5
            l = R * (rng.uniform(3.4, 5.2) if big else rng.uniform(1.7, 2.8)) * (.55 if o[2] < -.35 else 1)
            b = c[0] + o * R * .62 + [R * rng.uniform(-.10, .45), 0, 0]
            q = smooth_line(path(rng, b, norm(o + [-rng.uniform(.10, .60), 0, 0]), l, 7, .24, wind=np.array([0, 0, -.05])), 60)
            x = np.linspace(0, 1, 60)
            rr = R * (rng.uniform(.30, .42) if big else rng.uniform(.20, .30)) * np.interp(x, [0, .18, .6, 1], [1.75, 1.05, .62, .30 if big else .45])
            q[:, 2] = np.maximum(q[:, 2], rr * .55)
            i0 = len(g.merged(M)[0])
            timber(g, q, rr, 32, rng, M, twist=.9, lobes=.10, checks=8, depth=.17, knots=2, ends=(None, "broken" if rng.random() < .75 else "worn"), cap=8, rep=.55, damp=True)
            pr = g.merged(M)[0]      # flattened along the log's axis, as roots of a plate are
            pr[i0:, 0] = (pr[i0:, 0] - np.interp(np.linalg.norm(pr[i0:, 1:] - q[0, 1:], axis=1), np.linalg.norm(q[:, 1:] - q[0, 1:], axis=1), q[:, 0])) * .68 + np.interp(np.linalg.norm(pr[i0:, 1:] - q[0, 1:], axis=1), np.linalg.norm(q[:, 1:] - q[0, 1:], axis=1), q[:, 0])
            if big and rng.random() < .7:
                p2, d2 = interp(q, rng.uniform(.35, .6))
                q2 = smooth_line(path(rng, p2, perp(rng, d2, .55), l * rng.uniform(.3, .5), 5, .2), 34)
                r2 = np.interp(.5, x, rr) * np.linspace(.95, .40, 34)
                q2[:, 2] = np.maximum(q2[:, 2], r2 * .55)
                timber(g, q2, r2, 22, rng, M, twist=.8, lobes=.10, checks=5, knots=0, ends=(None, "broken"), cap=6, rep=.55, damp=True)
    return g


BUILD = {}
for i, c in enumerate("abc"):
    BUILD[f"PL_birch_{c}"] = lambda i=i: birch(501 + i, [5.4, 3.8, 6.8][i], [5, 5, 5][i], [.20, .34, .14][i], [1650, 1000, 1850][i], R=[1.85, 1.50, 2.0][i], butt=[.72, .50, .95][i], k=[16, 12, 17][i])
    BUILD[f"PL_rowan_{c}"] = lambda i=i: rowan(511 + i, [5.3, 3.9, 6.6][i], [3, 4, 2][i], [.16, .28, .11][i], [600, 440, 500][i], [.22, .0, .26][i], [1.75, 1.4, 2.0][i])
    BUILD[f"PL_willow_dwarf_{c}"] = lambda i=i: willow(521 + i, [.46, .32, .60][i], [.62, .45, .85][i], [760, 420, 1150][i])
    BUILD[f"PL_juniper_{c}"] = lambda i=i: juniper(531 + i, [.66, .46, .92][i], [.40, .30, .56][i], [1150, 700, 1300][i])
    BUILD[f"PL_pine_wind_{c}"] = lambda i=i: pine(541 + i, [9.5, 6.2, 13.0][i], [.32, .52, .20][i], [2600, 1700, 3000][i], [2.7, 2.1, 3.3][i], [13, 10, 15][i], bare=[.36, .28, .48][i], rad=[1, 1, 1.25][i])
    BUILD[f"PL_spruce_wind_{c}"] = lambda i=i: spruce(551 + i, [8.5, 5.2, 12.0][i], [.10, .20, .06][i], [.60, .75, .48][i], [1.9, 1.5, 2.4][i], [.30, .26, .36][i])
    BUILD[f"PL_driftwood_{c}"] = lambda i=i: driftwood(601 + i, [3.2, 1.7, 4.6][i], [.14, .075, .19][i], i == 2, [3, 2, 4][i], [230, 200, 230][i], [110, 90, 96][i])
for i, c in enumerate("ab"):
    BUILD[f"PL_snag_{c}"] = lambda i=i: snag(561 + i, [4.8, 3.1][i], [.20, .42][i])
BUILD["PL_birch_autumn_a"] = lambda: birch(504, 5.4, 5, .20, 1250, "birchy", 2, R=1.85, k=16)
BUILD["PL_willow_mat_1m_a"] = lambda: willow_mat(1.0, 526)

if __name__ == "__main__":
    for k in sys.argv[1:] or BUILD:
        g = BUILD[k]()
        g.save(f"{P.OUT}/{k}.glb", k)
        lo, hi = g.bounds()
        print(k, g.tris, "tris", np.round(lo, 2), np.round(hi, 2), flush=True)

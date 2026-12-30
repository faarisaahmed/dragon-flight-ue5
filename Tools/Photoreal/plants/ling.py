"""Ling (Calluna vulgaris), second method: the canopy first. Shoots stand all over a domed, lumpy canopy; the wood beneath is found by
gathering their feet into twigs, twigs into limbs, limbs into one stock, so every shoot is carried and no pole is bare.
Flowers are bells of four pointed sepals with dark throats, buds at the tip, spent brown ones low down."""
import numpy as np
from scipy.cluster.vq import kmeans2
import plib as P
from parts import U
from plib import Geo, WIND_AZ, basis, diamonds, material, needles, norm, tubes, tile_noise
from woody import interp, path, perp

material("pl_bloom", trans=.40)
material("pl_heath", trans=.32)
WV = np.array([np.cos(WIND_AZ), np.sin(WIND_AZ), 0])
up3 = np.array([0, 0, 1.0])


def bells(g, c, ax, S, strip, open_, lod=0, bend0=.6, phase=.5, tint=.5, ao=1.0, n=4, wid=1.0, mat="pl_bloom", twist=None, rng=None):
    """N flowers of n pointed petals round axis ax. open_ 0 closed bell .. 1 star. lod 0: 3 triangles a petal, 1: 2, 2: 1."""
    N = len(c)
    if N == 0:
        return
    f = lambda a: np.broadcast_to(np.asarray(a, float), (N,))  # noqa: E731
    B = basis(ax)
    a, b = B[..., 0], B[..., 2]
    S, o = f(S)[:, None], f(open_)[:, None]
    tw = f(0 if twist is None else twist)
    for k in range(n):
        th = k * 2 * np.pi / n + tw
        rd = a * np.cos(th)[:, None] + b * np.sin(th)[:, None]
        tn = np.cross(ax, rd)
        tip = c + ax * S * (1.0 - .55 * o) + rd * S * (.16 + .74 * o)
        sh = c + ax * S * (.52 - .16 * o) + rd * S * (.24 + .24 * o)
        w = S * (.24 + .05 * o) * wid
        inn = norm(ax * (.35 + .8 * o) - rd * (1 - .8 * o) + rd * .001)
        if lod == 0:
            p = np.stack([c + rd * S * .06 - tn * S * .07, c + rd * S * .06 + tn * S * .07, sh - tn * w, sh + tn * w, tip], 1)
            nr = np.stack([-ax * .3 + rd, -ax * .3 + rd, rd - tn * .5 - ax * .2, rd + tn * .5 - ax * .2, rd - ax * .1], 1)
            t = np.array([[0, 1, 3], [0, 3, 2], [2, 3, 4]])
            uk, vk = [.3, .7, .02, .98, .5], [0, 0, .5, .5, 1]
        elif lod == 1:
            p = np.stack([c, sh - tn * w * 1.05, sh + tn * w * 1.05, tip], 1)
            nr = np.stack([-ax * .3 + rd, rd - tn * .5, rd + tn * .5, rd], 1)
            t = np.array([[0, 2, 1], [1, 2, 3]])
            uk, vk = [.5, .02, .98, .5], [.05, .5, .5, 1]
        else:
            p = np.stack([c + rd * S * .10 - tn * w * 1.25, c + rd * S * .10 + tn * w * 1.25, tip], 1)
            nr = np.stack([rd - tn * .5, rd + tn * .5, rd], 1)
            t = np.array([[0, 1, 2]])
            uk, vk = [.05, .95, .5], [.25, .25, 1]
        m = p.shape[1]
        u = U(f(strip))
        uv = np.stack([u[:, :1] + (u[:, 1:] - u[:, :1]) * np.array(uk)[None], np.broadcast_to(np.array(vk)[None], (N, m))], -1)
        col = np.stack(np.broadcast_arrays(f(bend0)[:, None], f(phase)[:, None], f(tint)[:, None], f(ao)[:, None] * (.55 + .45 * np.array(vk))[None]), -1)
        g.add(mat, p, norm(nr), uv, col.reshape(-1, 4), (t[None] + (np.arange(N) * m)[:, None, None]).reshape(-1, 3))
        _ = inn


def plait(g, Q, R, strip, sides=4, bend=.5, phase=.5, tint=.5, ao=1.0, rng=None, wob=None):
    """Leafy shoots as tubes that carry the painted scale leaves."""
    n = len(Q)
    tubes(g, "pl_bloom", Q, R, sides=sides, uspan=U(np.broadcast_to(np.asarray(strip), (n,))), v0=(rng.random(n) if rng is not None else 0), vscale=19, bend=bend, phase=phase, tint=tint, ao=ao, cap=True, wob=wob)


def scales(g, r, Q, L, kind, ao):
    """Scale leaves in opposite pairs, each pair across the last, so close that four rows show; 1.6-2.2 mm long, keeled, tips just free of the stem.
    They, not a picture of them, make the outline."""
    R_, D_, F_, S_ = [], [], [], []
    for q, l in zip(Q, L):
        n = max(3, int(l / .0018))
        u0 = norm(np.cross(q[-1] - q[0], r.normal(0, 1, 3)))
        for i in range(n):
            p, d = interp(q, (i + .5) / n)
            u = norm(np.cross(d, u0)) if i % 2 else norm(np.cross(np.cross(d, u0), d))
            for s in (-1, 1):
                R_.append(p + u * s * .00035); D_.append(norm(d + u * s * (.36 + r.normal(0, .08)))); F_.append(u * s); S_.append(.0027 * r.uniform(.85, 1.15) * (1 if i < n - 2 else .8))
    n = len(R_)
    k = {"flower": [0, 0, 2], "green": [0, 0, 2, 2], "dead": [2, 5, 0], "old": [5, 5, 2]}[kind]
    diamonds(g, "pl_heath", np.array(R_), np.array(D_), np.array(F_), np.array(S_), np.full(n, .0012), r.choice(k, n), mid=.42, fold=-.55, bend0=.4, bends=.05, tint=r.normal(.62, .12, n), ao=np.full(n, .85))


def spike(seed, kind="flower", L=.075, lod=0):
    """One upright shoot along +Z from the origin. lod 0 for single bushes, 1 for metre tiles, 2 for two-metre tiles and drifts."""
    r = np.random.default_rng(seed)
    g = Geo()
    S = [6, 4, 3, 2][lod]
    ax = path(r, [0, 0, 0], [r.normal(0, .10), r.normal(0, .10), 1], L, S, .10, up=.1)
    sd = [4, 3, 3, 3][lod]
    fl = kind in ("flower", "dead")
    gs = {"flower": [6, 6, 8], "green": [6, 6, 8, 7], "dead": [7, 6, 7], "old": [7, 7]}[kind]
    # the axis, clothed in leaves
    rr = np.linspace(.0013, .0008, S) * [1, 1, 1.25, 2.2][lod]
    if lod == 0:
        scales(g, r, ax[None], [L], kind, .0)
    plait(g, ax[None], rr[None] * (.62 if lod == 0 else 1), [gs[0]], sd, bend=np.linspace(.1, .6, S)[None], rng=r, tint=.45)
    # short side shoots
    ns = {"flower": [9, 6, 3, 2], "dead": [8, 5, 3, 2], "green": [22, 13, 7, 4], "old": [6, 4, 2, 2]}[kind][lod]
    t = r.uniform(.02, .34 if fl else .92, ns)
    c, d = [np.array(q) for q in zip(*[interp(ax, k) for k in t])]
    e = np.stack([perp(r, d[i], r.uniform(.45, .9), i * 2.4 + r.normal(0, .3)) for i in range(ns)])
    l = (r.uniform(.010, .024, ns) if not fl else r.uniform(.012, .026, ns)) * (1.15 - .55 * t) * [1, 1.1, 1.35, 1.6][lod]
    e2 = norm(e + d * .7)
    Q = np.stack([c, c + e * l[:, None] * .5, c + e * l[:, None] * .5 + e2 * l[:, None] * .5], 1)[:, ::2 if lod == 3 else 1]
    w = r.uniform(.00095, .00125, ns) * [1, 1.15, 1.7, 2.8][lod]
    if lod == 0:
        w = w * .62
        scales(g, r, Q, l, kind, .8)
    plait(g, Q, np.stack([w * .9, w * 1.1, w * .55], 1)[:, ::2 if lod == 3 else 1], r.choice(gs, ns), sd, bend=.5, tint=r.normal(.5, .14, ns), rng=r, ao=.8)
    if lod == 9:        # a few leaves that stand off, so that the outline is not smooth
        m = 40 if kind == "green" else 18
        k, a = r.integers(0, ns, m), r.random(m)[:, None]
        b = Q[k, 1] * (1 - a) + Q[k, 2] * a
        dd = norm(Q[k, 2] - Q[k, 1])
        o = norm(np.cross(dd, r.normal(0, 1, (m, 3))))
        diamonds(g, "pl_heath", b + o * .0008, norm(dd + o * .8), o, r.uniform(.0018, .0028, m), .0011, r.choice([0, 0, 2], m), mid=.4, fold=-.4, bend0=.5, bends=.05, tint=r.normal(.5, .12, m))
    if not fl:
        return g
    # the flowers: all round, denser on the light side, nodding
    m = {0: 46, 1: 30, 2: 17, 3: 8}[lod]
    t = np.sort(r.uniform(.24, .97, m)) if lod else np.linspace(.24, .98, m) + r.normal(0, .008, m)
    c, d = [np.array(q) for q in zip(*[interp(ax, k) for k in np.clip(t, 0, 1)])]
    az = np.arange(m) * 2.4 + r.normal(0, .35, m)
    o = np.stack([perp(r, d[i], r.uniform(1.0, 1.45), az[i]) for i in range(m)])
    o = norm(o + [0, 0, -.22] + r.normal(0, .12, (m, 3)))
    ped = r.uniform(.0014, .0034, m) * (1.25 - .75 * t)
    c2 = c + o * ped[:, None]
    top = t > (.86 if kind == "flower" else 2)
    sz = r.uniform(.0040, .0051, m) * (1.12 - .22 * t) * [1, 1.12, 1.5, 2.5][lod]
    st = np.where(r.random(m) < .42, 0, np.where(r.random(m) < .55, 1, 2))
    spent = r.random(m) < (.97 if kind == "dead" else .07 * (t < .6))
    st = np.where(spent, 4, st)
    op = np.where(spent, r.uniform(.05, .35, m), np.clip(r.normal(.62 - .25 * t, .16, m), .1, .95))
    b = ~top
    bells(g, c2[b], o[b], sz[b], st[b], op[b], lod, n=3 if lod == 3 else 4, bend0=.6, tint=r.normal(.5, .15, b.sum()), twist=r.random(b.sum()) * 6.28)
    if lod == 0:        # the corolla: four smaller, paler petals set between the sepals
        q = b & ~spent
        bells(g, c2[q] + o[q] * (sz[q] * .10)[:, None], o[q], sz[q] * .74, 2, op[q] * .8, 1, bend0=.6, tint=.6, twist=.785 + 0 * sz[q])
    if lod < 2:
        q = b & ~spent & (op > .45)
        i = np.where(q)[0]
        i = i if lod == 0 else i[::2]
        diamonds(g, "pl_bloom", c2[i], norm(o[i] + r.normal(0, .2, (len(i), 3))), r.normal(0, 1, (len(i), 3)), sz[i] * .62, sz[i] * .24, 5, mid=.6, bend0=.6, bends=0)
    n = top.sum()
    if n:
        F = needles if lod == 0 else diamonds
        F(g, "pl_bloom", c2[top], norm(o[top] + d[top] * .9), d[top], sz[top] * .72, sz[top] * .36, 3, mid=.55, bend0=.62, bends=0, tint=r.normal(.5, .12, n))
    # leafy point above the flowers
    p, d1 = ax[-1], norm(ax[-1] - ax[-2])
    plait(g, np.stack([p, p + d1 * .006])[None], np.array([[.0010, .0004]]), [8], 3, bend=.6, rng=r)
    return g


SPK = {}


def spikes(kind, lod, n=6):
    if (kind, lod) not in SPK:
        base = dict(flower=.072, green=.062, dead=.066, old=.05)[kind]
        SPK[kind, lod] = [spike(900 + i * 13 + len(kind) + lod * 101, kind, base * (.78 + .09 * i), lod) for i in range(n)]
    return SPK[kind, lod]


def gather(rng, X, D, k):
    """Feet X with their directions D gathered in groups of about k -> labels, centres (moved down along the mean direction)."""
    n = max(1, int(round(len(X) / k)))
    if n >= len(X):
        return np.arange(len(X)), X.copy()
    c, lab = kmeans2(X, n, minit="points", seed=int(rng.integers(1 << 30)), iter=12)
    return lab, c


def curve(a, b, da, n, rng, wob=.06):
    """A bent twig from a to b that arrives along da: quadratic with a little wander. a, b (N,3)."""
    L = np.linalg.norm(b - a, axis=1, keepdims=True)
    m = b - da * L * .45
    t = np.linspace(0, 1, n)[None, :, None]
    q = (1 - t) ** 2 * a[:, None] + 2 * t * (1 - t) * m[:, None] + t ** 2 * b[:, None]
    return q + rng.normal(0, wob, q.shape) * L[:, None] * np.sin(np.pi * t)


def bush(g, rng, at=(0, 0, 0), R=.24, H=.30, kinds=(("flower", 1.0),), dens=900, lod=0, wind=.25, sq=1.0, wood=True, low=.12, skirt=0.0):
    """A domed bush. dens = shoots per square metre of ground covered."""
    at = np.array(at, float)
    n = max(8, int(dens * np.pi * R * R))
    i = np.arange(n)
    rr, a = np.sqrt((i + .5) / n), i * 2.39996 + rng.normal(0, .25, n)
    rr = np.clip(rr + rng.normal(0, .25 / np.sqrt(n), n), 0, 1.06)
    ph = rng.random(4) * 6.28
    rim = 1 + .14 * np.sin(2 * a + ph[0]) + .10 * np.sin(3 * a + ph[1]) + .06 * np.sin(5 * a + ph[2])
    xy = np.column_stack([np.cos(a), np.sin(a)]) * (R * rr * rim)[:, None]
    hum = 1 + .16 * np.sin(xy[:, 0] / R * 3.3 + ph[3]) * np.sin(xy[:, 1] / R * 3.7 + ph[0]) + rng.normal(0, .055, n)
    z = H * (low + (1 - low) * np.clip(1 - rr ** 2.6, 0, 1) ** .62) * hum
    lee = xy @ WV[:2] / R
    z *= 1 + .14 * lee
    tip = np.column_stack([xy, z]) + WV * (z * wind)[:, None]
    ou = np.column_stack([np.cos(a), np.sin(a), 0 * a])
    d = norm(ou * (.15 + .85 * rr ** 2)[:, None] + up3 * .85 + WV * wind * .8 + rng.normal(0, .13, (n, 3)))
    k = rng.choice(len(kinds), n, p=np.array([q[1] for q in kinds]) / sum(q[1] for q in kinds))
    # kinds stand in patches: whole limbs flower together
    sc = np.sqrt(H / .30) * rng.uniform(.82, 1.18, n) * (1 - .22 * rr)
    ao = np.clip(.45 + .55 * z / H, .4, 1)
    foot = np.empty((n, 3))
    for j, (kd, _) in enumerate(kinds):
        T = spikes(kd, lod)
        v = rng.integers(0, len(T), n)
        for q, t in enumerate(T):
            m = (k == j) & (v == q)
            if not m.any():
                continue
            L = t.bounds()[1][2]
            f = tip[m] - d[m] * (L * sc[m])[:, None]
            f[:, 2] = np.maximum(f[:, 2], .004)
            foot[m] = f
            g.stamp(t, basis(d[m], roll=rng.random(m.sum()) * 6.28)[:, :, [0, 2, 1]] * [-1, 1, 1] * sc[m][:, None, None], at + f, bend0=.45, bends=.5, phase=rng.random(m.sum()), tint=rng.normal(.5, .10, m.sum()), ao=ao[m])
    if skirt:      # the leafy sides: short green shoots standing off the flanks right down to the ground, so that no bare frame shows
        n2 = int(n * skirt)
        a2, u = rng.random(n2) * 6.28, rng.random(n2)
        r2 = np.sqrt(rng.uniform(.12, .86, n2))
        rim2 = 1 + .14 * np.sin(2 * a2 + ph[0]) + .10 * np.sin(3 * a2 + ph[1]) + .06 * np.sin(5 * a2 + ph[2])
        o2 = np.column_stack([np.cos(a2), np.sin(a2), 0 * a2])
        top = H * (low + (1 - low) * np.clip(1 - r2 ** 2.6, 0, 1) ** .62) * (1 + .14 * (o2[:, :2] @ WV[:2]) * r2)
        zz = top * (.04 + .74 * u)
        p2 = o2 * (R * r2 * rim2)[:, None] * .97 + WV * (zz * wind)[:, None]; p2[:, 2] = zz
        dd = norm(o2 * (.35 + .65 * r2)[:, None] + up3 * .75 + WV * wind * .5 + rng.normal(0, .20, (n2, 3)))
        T = spikes("green", max(lod, 1)); v = rng.integers(0, len(T), n2)
        for q, t in enumerate(T):
            m = v == q
            if m.any():
                f = p2[m] - dd[m] * (t.bounds()[1][2] * .75); f[:, 2] = np.maximum(f[:, 2], .001)
                g.stamp(t, basis(dd[m], roll=rng.random(m.sum()) * 6.28)[:, :, [0, 2, 1]] * [-1, 1, 1] * rng.uniform(.75, 1.05, m.sum())[:, None, None], at + f, bend0=.25, bends=.5, phase=rng.random(m.sum()), tint=rng.normal(.56, .10, m.sum()), ao=.45 + .5 * u[m])
    if not wood:
        return g
    # wood: feet -> twigs -> limbs -> stock
    l1, c1 = gather(rng, foot, d, [4.5, 5, 6, 8][lod])
    m1 = len(c1)
    d1 = np.zeros((m1, 3)); np.add.at(d1, l1, d); d1 = norm(d1)
    n1 = c1 - d1 * H * .13 - np.column_stack([c1[:, :2] * .14, 0 * c1[:, 2]])
    n1[:, 2] = np.maximum(n1[:, 2], .006)
    l2, c2 = gather(rng, n1, d1, 5)
    m2 = len(c2)
    d2 = np.zeros((m2, 3)); np.add.at(d2, l2, d1); d2 = norm(d2)
    n2 = c2 * [.55, .55, .48]
    n2[:, 2] = np.maximum(n2[:, 2], .008)
    N1 = np.bincount(l1, minlength=m1); N2 = np.bincount(l2, weights=N1, minlength=m2)
    u8 = lambda n_: U(rng.choice([8, 9, 8], n_))  # noqa: E731
    s_ = [(5, 4, 3), (4, 3, 3), (3, 3, 3), (3, 3, 3)][lod]
    def wd(Q, r0, r1, sd, bd, ao_, st):
        t = np.linspace(0, 1, Q.shape[1])[None]
        tubes(g, "pl_heath", at + Q, r0[:, None] * (1 - t) + r1[:, None] * t, sides=sd, uspan=U(st), v0=rng.random(len(Q)), vscale=5, bend=bd[0] + (bd[1] - bd[0]) * np.repeat(t, len(Q), 0), phase=rng.random(len(Q)), ao=ao_, cap=False)
    wd(curve(n1[l1], foot, d, [7, 5, 2, 2][lod], rng, .04), np.full(n, .0008), np.full(n, .0007), s_[2], (.35, .45), .55, np.full(n, 9))
    rad = lambda c: .00075 * np.maximum(c, 1) ** .42  # noqa: E731
    wd(curve(n2[l2], n1, d1, [10, 8, 3, 3][lod], rng, [.035, .04, .08, .08][lod]), rad(N1) * 1.1, rad(N1) * .8, s_[1], (.12, .35), .5, rng.choice([8, 9], m1))
    o = rng.normal(0, R * .05, (m2, 3)); o[:, 2] = -.012
    wd(curve(o, n2, norm(d2 * [1, 1, .3]), [12, 9, 3, 3][lod], rng, [.03, .035, .09, .09][lod]), rad(N2) * 1.5, rad(N2) * .95, s_[0], (0, .12), .45, np.full(m2, 8))
    _ = u8
    return g


FLOWER = (("flower", .92), ("green", .08))
GREENK = (("green", .93), ("dead", .07))
WINTER = (("dead", .60), ("green", .32), ("old", .08))

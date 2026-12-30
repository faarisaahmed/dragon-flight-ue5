"""The one dried cod of the whole village and harbour (both kits import this file; it needs nothing but numpy and the caller's own st module, given to use()).
Shape after photographs (Data/Photoreal/_refs/timber/faroe_fish.jpg, harbour/torrfisk.jpg): headless, gutted, tied by the tail stock and hung over a pole in pairs. The back is a thick roll of
dried muscle, 2-3 cm through at the shoulder, only the belly walls are thin and curl; the flesh inside shows round the backbone; the neck is a chopped, torn face, not a clean edge.
Material ST_Cod (mats2.cod)."""
import numpy as np

COD = "ST_Cod"
_c, _st = {}, [None]
KINDS = 11


def use(st):
    _st[0] = st


def _norm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def _ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def cod(i, low=False):
    """Hangs from the origin (the tie round the tail stock) down -Z, back to -X. low: a third of the triangles, for racks with hundreds of them"""
    i = int(i) % KINDS
    if (i, low) not in _c:
        _c[(i, low)] = _make(i, low)
    return _c[(i, low)]


def _sheet(g, P, uv, col, out):
    st = _st[0]
    c = np.asarray(col, float)
    st.sheet(g, COD, P, uv, np.clip(np.broadcast_to(c, P.shape[:2] + (3,)), 0, 1).copy(), out=out)


def _make(i, low=False):
    st = _st[0]
    r = np.random.default_rng(5200 + i)
    nz = st.Noise(5210 + i)
    g = st.Geo()
    L = r.uniform(.50, .66)
    n, m = (26, 19) if low else (48, 31)
    t = np.linspace(0, 1, n) ** .94
    v = np.linspace(-1, 1, m)
    T, V = np.meshgrid(t, v, indexing="ij")
    aV = np.abs(V)
    K = [0, .05, .14, .32, .55, .78, .93, 1]
    dep = np.interp(t, K, [.0125, .0115, .016, .029, .042, .050, .051, .048]) * r.uniform(.92, 1.10)        # half height, back to belly
    wid = np.interp(t, K, [.0080, .0075, .012, .022, .031, .037, .039, .037]) * r.uniform(.88, 1.14)        # half thickness
    a0 = r.uniform(.30, .42)
    gape = _ss(t, a0, a0 + r.uniform(.25, .40)) * r.uniform(.45, 1.05)                               # the slit belly, dried open
    a = V * (np.pi - .015 - gape[:, None])                                                         # 0 = the back
    x = -np.cos(a) * dep[:, None] * (1 + .10 * np.cos(a)); y = np.sin(a) * wid[:, None]
    q = np.stack([np.sin(a) * 1.4, -np.cos(a) * 1.4, T * 4.5], -1)
    # the muscle shrank under the skin: a furrow along the side line, long shallow folds, a dent here and there; the back stays full
    fall = np.exp(-((np.abs(a) - 1.30) / .30) ** 2) * _ss(T, .08, .30)
    k = 1 - (.13 + .12 * nz(q + 40, .8, 2)) * fall
    lon = nz(np.stack([np.sin(a) * 4.2, -np.cos(a) * 4.2, T * 1.7 + 20], -1), 1.0, 2)
    k = k + _ss(T, .02, .2) * (.085 * nz(q, 1.0, 3) + .070 * lon + .020 * nz(q * [6, 6, 5] + 9, 1.0, 2))
    x, y = x * k, y * (k + .04 * nz(q + 70, 1.6, 2))
    # the thin belly walls roll in or out, each by itself
    fl = _ss(aV, .62, 1.0) * _ss(gape, .1, .7)[:, None]
    o1, o2 = r.uniform(-.9, 1.0, 2)
    oo = np.where(V > 0, o1, o2) + .8 * nz(np.stack([V * 2, T * 3.6, 0 * T + 30], -1), 1.0, 2)
    y = y + np.sign(V) * fl * wid[:, None] * .75 * oo
    x = x - fl * dep[:, None] * .16 * (1 + 1.3 * nz(q + 60, 1.4, 2))
    col = _ss(T, .84, 1.0)
    y = y * (1 + .22 * col * r.uniform(-.2, 1.2)); x = x * (1 + .07 * col)
    # the neck: hacked off slantwise, shrunk back at the flanks, its rim in shreds
    sl = r.normal(0, .035)
    rag = .020 * nz(np.stack([V * 5, 0 * V, 0 * V + 7], -1), 1.0, 2) + .011 * nz(np.stack([V * 17, 0 * V, 0 * V + 9], -1), 1.0, 2)
    flap = _ss(aV, .70, .95) * np.where(V > 0, r.uniform(-.01, .06), r.uniform(-.01, .06))                # a belly corner that reaches lower
    z = -T * L - _ss(T, .80, 1.0) * (rag + flap + sl * np.cos(a) - .012 * np.exp(-((aV - .45) / .15) ** 2))
    b, b2, tw = r.normal(0, .020), r.normal(0, .012), r.normal(0, .35)
    th = tw * T ** 1.3
    c, s = np.cos(th), np.sin(th)
    P = np.stack([x * c - y * s + b * np.sin(np.pi * T), x * s + y * c + b2 * np.sin(np.pi * T * 1.3), z], -1)
    N = _norm(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)))
    ax = P.mean(1, keepdims=True)
    if ((P - ax) * N).sum() < 0:
        N = -N
    tone = r.uniform(.84, 1.0) * np.array([1.0, r.uniform(.965, 1.0), r.uniform(.90, .98)])
    vv = lambda T_: T_ * .955 + .02  # noqa: E731
    dent = np.clip(1 + .9 * nz(q, 1.0, 3), .74, 1.0) * (1 - .20 * fall)
    _sheet(g, P, np.stack([.25 + V * .245, vv(T)], -1), dent[..., None] * tone, N)
    # inside: thick muscle on both sides of the backbone, a hollow where the gut was, thin walls
    s0 = max(int(np.searchsorted(t, a0)) - 1, 1)
    op = _ss(T, a0 - .02, a0 + .22)
    wall = .0035 + (.0195 * (1 - _ss(aV, .30, .80)) + .0055 * (1 - _ss(aV, .6, 1.0))) * (.35 + .65 * op) * np.interp(T, [0, .5, .85, 1], [.4, .85, 1.12, 1.05])
    wall = wall * (1 + .22 * nz(np.stack([V * 5, T * 1.6, 0 * T + 50], -1), 1.0, 2))
    lim = .80 * np.sqrt(((P - ax) ** 2 * [1, 1, 0]).sum(-1))
    wall = np.minimum(wall, np.maximum(lim, .002))
    bone = np.exp(-(V / .085) ** 2)
    I = P - N * wall[..., None] - N * (.0045 * bone * _ss(T, a0, a0 + .1))[..., None]                    # the backbone stands up out of the flesh
    NI = _norm(np.cross(np.gradient(I, axis=0), np.gradient(I, axis=1)))
    NI = NI * -np.sign((NI * N).sum(-1, keepdims=True) + 1e-12)
    deep = np.clip(1 - .40 * (1 - _ss(gape, .0, .6))[:, None] - .26 * (1 - _ss(aV, .1, .7)), .3, 1) * np.clip(1 + .5 * lon, .75, 1)
    _sheet(g, I[s0:], np.stack([.70 + V * .195, vv(T)], -1)[s0:], (deep[..., None] * tone)[s0:], NI[s0:])
    for e, sg in ((0, -1), (-1, 1)):                                                              # the cut edges of the belly, slightly rounded
        mid = (P[s0:, e] + I[s0:, e]) / 2 + _norm(np.gradient(P, axis=1)[s0:, e]) * sg * .0012
        E = np.stack([P[s0:, e], mid, I[s0:, e]], 1)
        u = np.broadcast_to(np.array([.512, .516, .520])[None], (n - s0, 3))
        _sheet(g, E, np.stack([u, np.repeat(vv(t[s0:])[:, None], 3, 1)], -1), .90 * tone, np.repeat(np.gradient(P, axis=1)[s0:, e][:, None] * sg, 3, 1))
    j = np.linspace(0, 1, 3 if low else 5)                                                         # the chopped neck: torn muscle, higher in the middle of each fillet
    E = P[-1][:, None] * (1 - j)[None, :, None] + I[-1][:, None] * j[None, :, None]
    hump = np.sin(np.pi * j)[None] * (.45 * wall[-1])[:, None] * (.5 + 1.2 * nz(np.stack([v * 6, 0 * v, 0 * v + 80], -1), 1.0, 2) + .5 * nz(np.stack([v * 21, 0 * v, 0 * v + 85], -1), 1.0, 1))[:, None]
    E = E + np.array([0, 0, -1.0]) * hump[..., None]
    _sheet(g, E, np.stack([.70 + v[:, None] * .19 + 0 * j[None], .955 + .035 * j[None] + 0 * v[:, None]], -1), tone * np.linspace(.92, .70, len(j))[None, :, None], np.array([0, 0, -1.0]))

    def fin(root, dirs, h, v0, sw, stiff=.010, uw=.09):
        """a dried fin: lies back along the body, crumpled, torn between its rays; closed at the rim"""
        k_ = len(root)
        jj = np.linspace(0, 1, 3 if low else 6)
        ii = np.arange(k_)
        cr = np.stack([nz(np.stack([ii * 1.1 + v0 * 50, 0 * ii + w * 1.6, 0 * ii + i], -1), 1.0, 2) for w in jj], 1)
        h = h * (1 + .30 * nz(np.stack([ii * 2.3, 0 * ii + v0 * 30, 0 * ii], -1), 1.0, 1)) * (1 - .22 * r.random(k_))
        sd = _norm(np.cross(dirs, np.gradient(root, axis=0)))
        Q = root[:, None] + dirs[:, None] * (jj[None] * h[:, None])[..., None] + sd[:, None] * (cr * stiff * jj[None])[..., None] + np.array([0, 0, -1.0]) * (sw * jj[None] ** 1.3 * h[:, None])[..., None]
        uv = np.stack(np.broadcast_arrays(.905 + uw * jj[None], (v0 + .20 * ii / k_)[:, None]), -1)
        nn = _norm(np.cross(np.gradient(Q, axis=0), np.gradient(Q, axis=1)))
        w = (.0016 * (1 - jj) + .0001)[None, :, None]
        for sg in (1, -1):
            _sheet(g, Q + nn * w * sg, uv, tone * np.linspace(1, .84, len(jj))[None, :, None], nn * sg)
    mid = m // 2
    for (p0, p1, h) in ((.16, .33, .011), (.37, .58, .013), (.63, .80, .014)):                      # three on the back, shrunk down against it
        jx = np.where((t > p0 - .02 * low) & (t < p1 + .02 * low))[0]
        w = np.sin(np.linspace(.35, 2.6, len(jx)))
        fin(P[jx, mid] - N[jx, mid] * .003, _norm(N[jx, mid] + np.array([0, r.normal(0, .8), 0])), h * w * r.uniform(.35, .9), p0, r.uniform(.9, 1.8))
    jx = np.where((t > .14 - .03 * low) & (t < .27 + .03 * low))[0]
    fin((P[jx, 0] + P[jx, -1]) / 2, _norm(np.stack([0 * jx + 1.0, 0 * jx + r.normal(0, .5), 0 * jx], -1)), .014 * np.sin(np.linspace(.4, 2.7, len(jx))), .5, r.uniform(.8, 1.6))
    for sd, f0 in ((-1, 0), (1, 2)):                                                               # the tail above the tie: two dark, twisted lobes, split at the tips
        f = np.linspace(-1, 1, 5 if low else 7)
        root = np.stack([sd * .006 + f * .006, .003 * np.sin(f * 3), 0 * f - .010], -1)
        d = _norm(np.stack([sd * r.uniform(.15, .75) + f * .20, r.normal(0, .35) + .16 * np.sin(f * 3 + i), 0 * f + 1.0], -1))
        fin(root, d, r.uniform(.050, .080) * (1 - .25 * np.abs(f)), .74 + .02 * f0, r.uniform(-.1, .25), .020)
    for e in r.choice(np.arange(1, m - 1), 3 if low else 7, False):                                  # shreds and rib ends at the neck
        o = P[-1, e] * .55 + I[-1, e] * .45
        d = _norm(N[-1, e] * r.uniform(-.2, .8) + np.array([0, 0, -1.0]) + r.normal(0, .3, 3))
        l_ = r.uniform(.010, .034); wd = r.uniform(.0014, .0032); sd = _norm(np.cross(d, N[-1, e]))
        jj = np.linspace(0, 1, 4)
        cv = o - d * .006 + d * (jj * l_)[:, None] + N[-1, e] * (r.normal(0, .3) * l_ * jj ** 2)[:, None]
        w = wd * (1 - jj ** 1.6 * .92)
        Q = np.stack([cv - sd * w[:, None], cv + N[-1, e] * w[:, None] * .5, cv + sd * w[:, None], cv - N[-1, e] * w[:, None] * .5, cv - sd * w[:, None]], 1)
        _sheet(g, Q, np.stack(np.broadcast_arrays(.60 + .02 * np.linspace(0, 1, 5)[None], (.80 + .1 * jj)[:, None]), -1), tone * .95, Q - cv[:, None])
    return g


def rail(g, rng, a, b, r, step=(.12, .19), s=(.85, 1.15), dens=.92, d=.005, mat="HempRope", rope=None, yaw=.45, wax=1.0, low=False, **_):
    """Pairs tied by the tail stock and thrown over the pole a-b, close together, each pair at its own height. rng: a stream of its own."""
    nth = [0]
    st = _st[0]
    rope = rope or st.rope
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a); ax = (b - a) / L
    q = np.array([-ax[1], ax[0], 0]) / np.hypot(*ax[:2])
    up = np.array([0, 0, 1.0])
    x = .06
    while x < L - .05:
        if rng.random() < dens:
            dz = rng.uniform(.012, .050)
            base = rng.normal(0, .5)
            for sd in (1, -1):
                z = rng.uniform(*s)
                p = a + ax * (x + rng.normal(0, .008)) + q * sd * (r + .010) - up * (dz + rng.uniform(0, .02))
                A, B = rng.normal(0, .05, 2)
                ca, sa, cb, sb = np.cos(A), np.sin(A), np.cos(B), np.sin(B)
                M = st.rotz(np.arctan2(ax[1], ax[0]) + sd * np.pi / 2 + base + rng.normal(0, yaw)) @ np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
                nth[0] += 1; k = cod(rng.integers(KINDS), low or nth[0] % 3 != 0)                      # two of three from the lighter mesh: nobody can tell them apart in a row
                Ms = M * z
                c = wax * rng.uniform(.82, 1.0) * np.array([1, 1 + rng.normal(0, .012), 1 + rng.normal(0, .03)])
                for q_ in k.p[COD]:                                                     # swings clear of the pole: what would reach into it moves out
                    P = q_[0] @ Ms.T + p
                    g.add(COD, P, q_[4], q_[2], np.clip(q_[3] * c, 0, 1), q_[1] @ M.T)
                t = np.linspace(0, 2 * np.pi * 3.2, 24 if low else 38)                                  # three turns of twine round the tail stock, one end loose
                R_ = st.rotz(np.arctan2(M[1, 0], M[0, 0])).T
                T = np.column_stack([np.cos(t) * .0150 * z, np.sin(t) * .0110 * z, -.004 - t * .0006])
                rope(g, p + T @ R_, d * .8, mat, 4 if low else 5, (.72, .66, .55))
                rope(g, p + np.array([[.0150, 0, -.012], [.021, .004, -.020], [.023, .008, -.040 - .02 * rng.random()]]) @ R_, d * .55, mat, 4, (.72, .66, .55))
            k = np.linspace(-.5 * np.pi, .5 * np.pi, 7 if low else 9)                               # and the bight over the pole, down to both tails
            for o_ in (-.005, .005):
                top = a + ax * (x + o_) + q * (np.sin(k) * (r + d * .5))[:, None] + up * (np.cos(k) * (r + d * .5))[:, None]
                rope(g, np.vstack([[top[0] - up * (dz + .01)], top, [top[-1] - up * (dz + .01)]]), d, mat, 5, (.80, .74, .62))
        x += rng.uniform(*step)
    return g


def pile(g, rng, c, ax, w, n=9, z=0.0, s=(.95, 1.1), top=None):
    """Dried cod lying in a heap on a flat top at height z: c the middle, ax the direction of the fish, w how wide the heap may be across. Laid head to tail, flat on their sides, settled on a height map so that each
    one rests on what lies below it."""
    ax = _norm(np.asarray([ax[0], ax[1], 0.0], float)); cr = np.array([-ax[1], ax[0], 0.0])
    ds = .012
    H = np.zeros((160, 160)); o = -80 * ds
    row = max(1, int(w / .10))
    for i in range(n):
        k = cod(rng.integers(KINDS))
        P, N, U, C, F, m = [], [], [], [], [], 0
        for q in k.p[COD]:
            P.append(q[0]); N.append(q[1]); U.append(q[2]); C.append(q[3]); F.append(q[4] + m); m += len(q[0])
        P, N = np.concatenate(P), np.concatenate(N)
        dr = 1 if (i + i // row) % 2 else -1
        roll = rng.choice([-1, 1]) * (np.pi / 2 + rng.normal(0, .14))
        c_, s_ = np.cos(roll), np.sin(roll)
        A = np.array([[c_, -s_, 0], [s_, c_, 0], [0, 0, 1.0]])                             # round its own length, on its side
        B = np.stack([cr * dr, np.array([0, 0, 1.0]), ax * dr], 1)
        yw = rng.normal(0, .10)
        M = _st[0].rotz(yw) @ B @ A
        k_ = rng.uniform(*s)
        Q = (P * k_ + np.array([0, 0, .30])) @ M.T
        lay = i // row
        Q = Q + cr * (((i % row) - (row - 1) / 2 + (.5 if lay % 2 else 0) * (row > 1)) * w / row + rng.normal(0, .012)) + ax * rng.normal(0, .03)
        for _ in range(3):                                                                # tilts until it lies on two places
            gx, gy = ((Q[:, :2] - o) / ds).astype(int).clip(0, 159).T
            gap = Q[:, 2] - H[gx, gy]
            l = (Q - Q.mean(0)) @ ax
            f1, f2 = l < -.10, l > .10
            g1, g2 = np.quantile(gap[f1], .02), np.quantile(gap[f2], .02)
            tl = np.arctan2(g2 - g1, .36) * .8
            Q = Q - np.array([0, 0, 1.0]) * (np.tan(tl) * l)[:, None]
        gx, gy = ((Q[:, :2] - o) / ds).astype(int).clip(0, 159).T
        Q[:, 2] -= np.quantile(Q[:, 2] - H[gx, gy], .03)
        Q[:, 2] -= min(Q[:, 2].min(), 0)
        np.maximum.at(H, (gx, gy), np.where(np.abs(N @ M.T)[:, 2] > .3, Q[:, 2], 0) * .96)
        g.add(COD, Q + np.array([c[0], c[1], z]), np.concatenate(F), np.concatenate(U), np.clip(np.concatenate(C) * rng.uniform(.85, 1.0), 0, 1), N @ M.T)
    return g

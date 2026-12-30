"""Dried peats and the stacks built of them, for the village and the harbour (numpy only; the caller's st module comes in through use()).
After _refs/stone_turf/arnol_peat.jpg and _refs/harbour/peat_ness.jpg: short thick bricks (about 30 x 13 x 10 cm) pressed tight against each other, shaggy with rootlets; a few slanting ones, then a few laid
flat with their ends out, the slant turning over now and then, never a braid; the top heaped on loose."""
import numpy as np

_st = [None]


def use(st):
    _st[0] = st


def _norm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def _ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def brick(rng, nz):
    """-> vertices, triangles, size. Long along x, centred. Cut with the iron, shrunk: worn corners, crumbling faces, now and then a crack across or a corner gone."""
    st = _st[0]
    n = (15, 8, 7)
    P, F, m = [], [], 0
    for ax in range(3):
        for s in (-1, 1):
            i, j = [k for k in range(3) if k != ax]
            a, b = np.meshgrid(np.linspace(-1, 1, n[i]), np.linspace(-1, 1, n[j]), indexing="ij")
            q = np.zeros(a.shape + (3,)); q[..., i], q[..., j], q[..., ax] = a, b, s
            t = st.grid_tris(n[i], n[j])
            F.append((t[:, ::-1] if (s < 0) ^ (ax == 1) else t) + m)
            P.append(q.reshape(-1, 3)); m += a.size
    P, F = np.vstack(P), np.vstack(F)
    size = np.array([rng.uniform(.25, .33), rng.uniform(.115, .140), rng.uniform(.085, .115)])
    sz = size / 2
    tp = rng.normal(0, .045, 2)
    p = P * sz
    p[:, 1] *= 1 + tp[0] * P[:, 0]; p[:, 2] *= 1 + tp[1] * P[:, 0]
    rd = rng.uniform(.014, .024)
    lim = np.maximum(sz - rd, .004)
    c = np.clip(p, -lim, lim); v = p - c
    l = np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    p = c + v / l * np.minimum(l, rd * 1.15)
    if rng.random() < .16:                                                        # a corner knocked off
        d = _norm(rng.choice([-1, 1], 3) * np.array([.55, 1.0, 1.0]) + rng.normal(0, .2, 3)); k = (p / sz) @ d
        p = p - d * sz * np.maximum(0, k - rng.uniform(1.15, 1.40))[:, None]
    o = rng.random(3) * 50
    d = _norm(p / sz)
    beds = np.sin(p[:, 2] * 330 + 5 * nz(p * 11 + o, 1.0, 2)) * (np.abs(P[:, 2]) < .95)
    p = p + d * (.0045 * nz(p * 13 + o, 1.0, 2) + .0042 * nz(p * 46 + o, 1.0, 2) + .0036 * nz(p * 120 + o, 1.0, 1) + .0016 * beds - .007 * _ss(nz(p * 26 + o + 9, 1.0, 2), .30, .8))[:, None]
    if rng.random() < .5:
        x0, sl = rng.uniform(-.6, .6) * sz[0], rng.normal(0, .4)
        g_ = p[:, 0] - x0 - sl * p[:, 1] - .006 * nz(p * 30 + o, 1.0, 2)
        p = p - d * [0, 1, 1] * (np.exp(-(g_ / .006) ** 2) * rng.uniform(.006, .014))[:, None]
    p[:, 2] += rng.normal(0, .0035) * (p[:, 0] / sz[0]) ** 2
    return p, F, size


class Layer:
    """puts single peats into g. at: a frame with .o and .M (or None); tone: brightness"""

    def __init__(s, g, rng, mat, at=None, tone=1.0, kinds=30):
        st = _st[0]
        s.g, s.rng, s.mat, s.tone, s.tl = g, rng, mat, tone, st.tile(mat)
        s.o, s.M = (np.zeros(3), np.eye(3)) if at is None else (np.asarray(at.o, float), np.asarray(at.M, float))
        nz = st.Noise(int(rng.integers(9e5)))
        s.t = []
        for _ in range(kinds):
            p, f, sz = brick(rng, nz)
            q, n, t, sd = st.split_box(p, st.vnormals(p, f), f)
            e = np.sort(np.abs(q) / (sz / 2), 1)[:, 1]                                    # near an edge?
            s.t.append((q, n, t, sd, sz, np.nonzero(e > .74)[0]))
        s.fp, s.fd = [], []

    def __call__(s, c, X, N, k=1.0, hair=170, fit=None, dark=1.0, i=None, out=None):
        """c: the middle, X: along the peat, N: its flat side. fit: wanted size (x, y, z) in metres, 0 = as it is"""
        rng = s.rng
        q, n, t, sd, sz, ed = s.t[int(rng.integers(len(s.t))) if i is None else i]
        X = _norm(np.asarray(X, float)); N = np.asarray(N, float); N = _norm(N - X * (N @ X)); Y = np.cross(N, X)
        R = np.column_stack([X, Y, N]) * rng.choice([-1, 1], 3)
        if np.linalg.det(R) < 0:
            R[:, 1] *= -1
        k = np.full(3, float(k))
        if fit is not None:
            f = np.asarray(fit, float); k = np.where(f > 0, f / sz, k)
        Q = q * k
        uv = np.stack([np.where(sd == 0, Q[:, 1], Q[:, 0]), np.where(sd == 2, Q[:, 1], Q[:, 2])], 1) / s.tl + rng.random(2)
        W = s.o + (Q @ R.T + c) @ s.M.T
        dry = rng.random() < .34                                                        # a third has dried out paler
        v = (rng.uniform(.80, 1.0) if dry else rng.uniform(.44, .72)) * s.tone * dark
        col = v * (np.array([1.0, .95, .90]) if dry else np.array([1.0, .90, .82]))
        pit = np.clip(1 - .55 * _ss(-(np.abs(q) / (sz / 2)).max(1) + .90, 0, .12), .4, 1)
        s.g.add(s.mat, W, t, uv, np.clip(col * pit[:, None], 0, 1), _norm(n / k) @ R.T @ s.M.T)
        if hair:
            nw = n @ R.T
            j = np.r_[ed[rng.integers(0, len(ed), int(hair * .6))], rng.integers(0, len(q), int(hair * .4))]
            if out is not None:                                                       # only where it can be seen
                j = j[nw[j] @ np.asarray(out, float) > .1]
            s.fp.append(W[j]); s.fd.append(n[j] @ R.T @ s.M.T)
        return sz * k

    def shag(s, T, mat_tint=.85):
        """the rootlets that stand out of the edges"""
        if not s.fp:
            return
        rng, f, d = s.rng, np.concatenate(s.fp), np.concatenate(s.fd); m = len(f)
        v = _norm(d * rng.uniform(.15, .9, (m, 1)) + _norm(rng.normal(size=(m, 3))) * .85 + np.array([0, 0, -.25]))   # they lie along the peat, matted, their ends free
        T.blades(s.g, rng, f - d * .002, np.arctan2(v[:, 1], v[:, 0]), rng.gamma(4, .0085, m), rng.uniform(.0011, .0024, m), np.arccos(np.clip(v[:, 2], -1, 1)), rng.uniform(-.6, 1.4, m), rng.choice(T.DEAD, m), 2,
                 tint=mat_tint, paint=1.0)


def wall(lay, rng, ring, H, ch=(.20, .225)):
    """The outer skin of a stack, course by course. ring(z) -> closed outline (n, 2) running with the outside on the right. Returns the height reached."""
    z, k, ways = 0.0, 0, rng.choice([-1, 1])
    while z < H - .08:
        h = rng.uniform(*ch)
        if H - z < h * 1.4:
            h = max(H - z, .16)
        C = ring(z + h / 2); C = np.vstack([C, C[:1]])
        A = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
        lean_in = (np.linalg.norm(np.ptp(C, 0)) - np.linalg.norm(np.ptp(ring(z + h), 0))) / h * .5

        def at(s):
            p = np.array([np.interp(s % A[-1], A, C[:, i]) for i in (0, 1)])
            e = .06
            t = np.array([np.interp((s + e) % A[-1], A, C[:, i]) - np.interp((s - e) % A[-1], A, C[:, i]) for i in (0, 1)])
            t = np.append(t / max(np.linalg.norm(t), 1e-9), 0)
            return np.append(p, 0), t, np.array([t[1], -t[0], 0])
        s, e, prev = 0.0, A[-1], 0
        up = np.array([0, 0, 1.0])
        while s < e - .02:
            slant = rng.random() < (.34 if prev <= 0 else .15)                         # mostly laid flat like bricks; here and there a run is stood leaning
            if slant:
                d = ways * (1 if rng.random() < .88 else -1)
                lean = np.arcsin(np.clip(h / rng.uniform(.27, .31), .5, .93))
                if prev < 0:
                    d = d if rng.random() < .6 else -d
                for _ in range(int(rng.integers(3, 8))):
                    i = int(rng.integers(len(lay.t))); th = lay.t[i][4][2]
                    w = th / np.sin(lean) * rng.uniform(.88, .97)
                    if s > e - .03:
                        break
                    p, t, n = at(s + w / 2)
                    a = lean + rng.normal(0, .045)
                    X = up * np.sin(a) + t * d * np.cos(a) - n * (lean_in + rng.normal(0, .05))
                    lay(p - n * (.062 + rng.normal(0, .010)) + up * (z + h / 2 + rng.normal(0, .008)), X, np.cross(X, n) + n * rng.normal(0, .06), i=i, out=n)
                    s += w
                prev = 1
            else:
                w0 = rng.uniform(.26, .56); s1 = min(s + w0, e)                                    # a patch laid flat: ends out, a long side now and then
                rows = 2
                for r_ in range(rows):
                    x = s - rng.uniform(0, .05)
                    while x < s1 - .03:
                        long_ = rng.random() < .22
                        i = int(rng.integers(len(lay.t))); sz = lay.t[i][4]
                        w = (sz[0] if long_ else sz[1]) * .95
                        p, t, n = at(x + w / 2)
                        hh = h / rows
                        c = p + up * (z + hh * (r_ + .5) + rng.normal(0, .005))
                        N = up + t * rng.normal(0, .06) + n * rng.normal(0, .05)
                        if long_:
                            lay(c - n * (.060 + rng.normal(0, .010)), t + n * rng.normal(0, .06), N, fit=(0, 0, hh * 1.03), i=i, out=n)
                        else:
                            lay(c - n * (sz[0] / 2 - .002 + rng.normal(0, .014)), n + t * rng.normal(0, .09), N, fit=(0, 0, hh * 1.03), i=i, out=n)
                        x += w
                s = s1; prev = -1
                p, t, n = at(s)                                                                # a broken one in the corner where the slant begins
                for zz in (.22, .80):
                    lay(p - n * .080 + up * (z + h * zz), t + up * rng.normal(0, .4), n + up * rng.normal(0, .4), k=.62, out=n)
        z += h * .985; k += 1
    return z


def heart(g, mat, ring, top, w=lambda q: q, dig=.105, col=.30, dome=.10):
    """what is behind the outer peats: shows in the joints as peat in shade, never as a hole"""
    st = _st[0]
    zz = np.linspace(-.05, top, 7)
    Q = []
    for z in zz:
        C = ring(max(z, 0)); c = C.mean(0); d = np.roll(C, -1, 0) - np.roll(C, 1, 0); n = np.column_stack([d[:, 1], -d[:, 0]]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        q = C - n * dig
        Q.append(np.column_stack([q, np.full(len(q), z)])); del c
    Q = np.stack(Q, 1); Q = np.concatenate([Q, Q[:1]])
    O = np.zeros_like(Q); m = Q[:, 0].mean(0); O[..., :2] = Q[..., :2] - m[:2]
    l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q[:, 0], axis=0), axis=1))]
    tl = st.tile(mat)
    st.sheet(g, mat, w(Q), np.stack([np.repeat(l[:, None], 7, 1), Q[..., 2]], -1) / tl, col, out=w(O) - w(0 * O))
    f = np.linspace(1, 0, 6)
    D = m[None, None] * (1 - f)[None, :, None] + Q[:, -1][:, None] * f[None, :, None]
    D[..., 2] = top + dome * (1 - f ** 2)[None]
    st.sheet(g, mat, w(D), D[..., :2] / tl, col, out=w(np.array([0, 0, 1.0])) - w(np.zeros(3)))


def heap(lay, rng, ring, top, dome=.20, layers=2):
    """thrown on last: peats lying about on the domed top, as they fell"""
    C = ring(top); lo, hi = C.min(0), C.max(0); m = (lo + hi) / 2; a, b = (hi - lo) / 2
    for r_ in range(layers):
        st_ = .118 if r_ == 0 else .20
        for x in np.arange(-a, a + .01, st_ * 1.35):
            for y in np.arange(-b, b + .01, st_):
                x_, y_ = x + rng.normal(0, .035), y + rng.normal(0, .03)
                f = np.hypot(x_ / a, y_ / b)
                if f > .95 - .37 * r_ or (r_ and rng.random() < .25):
                    continue
                h = dome * (1 - min(f, 1) ** 2)
                g_ = np.array([2 * dome * x_ / a ** 2, 2 * dome * y_ / b ** 2, 1.0])                 # lies on the slope
                an = rng.random() * 6.28
                t = .20 if r_ == 0 else .22
                lay(np.array([m[0] + x_, m[1] + y_, top + h + .035 + r_ * .055 + rng.normal(0, .016)]), [np.cos(an), np.sin(an), rng.normal(0, t)], g_ + rng.normal(0, t, 3), rng.uniform(.80, 1.0), out=(0, 0, 1))

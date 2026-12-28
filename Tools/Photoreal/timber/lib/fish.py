"""Stockfish: cod without head and guts, dried in the wind. A shrivelled skin outside, the belly slit open from the vent to the neck with its flaps
curled in, cream flesh and the dark line of the backbone inside, fins like crumpled paper. Hangs from the origin (the tie round the tail) down -Z,
back to -X, belly to +X. Material ST_Stockfish: U 0..0.5 the skin (0.25 = the back), 0.5..1 the flesh (0.75 = the backbone), V 0 tail .. 1 neck."""
import numpy as np
import st
from st import Geo, norm

MAT = "ST_Stockfish"
_v = {}


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def cod(i):
    if i not in _v:
        _v[i] = _make(i)
    return _v[i]


def _make(i):
    r = np.random.default_rng(900 + i)
    nz = st.Noise(910 + i)
    g = Geo()
    L = r.uniform(.56, .70)
    n, m = 25, 19
    t = np.linspace(0, 1, n) ** .92
    v = np.linspace(-1, 1, m)
    dep = np.interp(t, [0, .06, .30, .58, .82, .95, 1], [.013, .014, .030, .052, .060, .056, .047]) * r.uniform(.9, 1.1)       # half depth back to belly
    wid = np.interp(t, [0, .06, .30, .58, .82, .95, 1], [.010, .010, .017, .026, .031, .031, .027]) * r.uniform(.85, 1.15)      # half thickness
    gape = smooth(t, r.uniform(.36, .46), r.uniform(.62, .74)) * r.uniform(.55, 1.05)                                          # how far the slit stands open (rad)
    T, V = np.meshgrid(t, v, indexing="ij")
    a = V * (np.pi - .03 - gape[:, None])                                                          # 0 = the back
    q = np.stack([V * 2.2, T * 3.2, 0 * T + i], -1)
    # shrunk skin: long folds along the body, finer cross wrinkles where it bends, hollows between the muscles
    fold = nz(np.stack([a * 1.6, T * 1.3, 0 * T], -1), 1.0, 3)
    fine = nz(np.stack([a * 4.5, T * 7.0, 0 * T + 5], -1), 1.0, 2)
    ridge = 1 - np.abs(nz(np.stack([a * 2.6, T * 1.8, 0 * T + 9], -1), 1.0, 2)) * 1.6
    k = 1 + (.17 * fold + .05 * fine + .10 * (ridge - .6)) * smooth(T, .03, .25)
    sq = 1 - .22 * np.exp(-((np.abs(a) - 1.35) / .35) ** 2) * smooth(T, .2, .5)                      # sunken flank
    x = -np.cos(a) * dep[:, None] * k
    y = np.sin(a) * wid[:, None] * k * sq
    curl = smooth(np.abs(V), .74, 1.0) * gape[:, None]                                                # flaps roll outwards or in, each its own way
    sg = np.sign(V)
    out = np.where(V > 0, r.uniform(-.4, .9), r.uniform(-.4, .9))
    y = y + sg * curl * wid[:, None] * out * .9
    x = x - curl * dep[:, None] * .12 * (1 + nz(q + 30, 1.3, 2))
    z = -T * L
    neck = smooth(T, .90, 1.0)                                                                        # ragged cut
    z = z - neck * (.018 * nz(np.stack([V * 3, 0 * T, 0 * T + 20], -1), 1.0, 2) + .020 * np.cos(a))
    b, tw = r.normal(0, .035), r.normal(0, .35)                                                     # each dried in its own bend
    c, s = np.cos(tw * T ** 1.4), np.sin(tw * T ** 1.4)
    P = np.stack([x * c - y * s + b * np.sin(np.pi * T * .9), x * s + y * c + r.normal(0, .02) * T ** 2, z], -1)
    N = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))
    N = norm(N)
    ax = np.stack([b * np.sin(np.pi * T * .9), 0 * T, z], -1)
    if ((P - ax) * N).sum() < 0:
        N = -N
    th = (.0025 + .008 * smooth(T, .15, .6) * (1 - .75 * np.abs(V) ** 3))[..., None]
    tone = r.uniform(.82, 1.0) * np.array([1.0, r.uniform(.955, .99), r.uniform(.88, .96)])
    occ = (1 - .16 * smooth(-fold, .1, .8))[..., None] * tone
    fv = lambda T: T * .96 + .02  # noqa: E731
    st.sheet(g, MAT, P, np.stack([.25 + V * .235, fv(T)], -1), occ, out=N)
    s0 = int(n * .32)                                                                               # the inside, only where the slit lets one look in
    I = P - N * th
    dk = (1 - .45 * (1 - smooth(gape, .0, .5))[:, None] - .25 * (1 - np.abs(V)))[..., None] * tone
    st.sheet(g, MAT, I[s0:], np.stack([.75 + V * .235, fv(T)], -1)[s0:], dk[s0:], out=-N[s0:])
    for e in (0, -1):                                                                             # the cut edges of the belly
        E = np.stack([P[s0:, e], I[s0:, e]], 1)
        st.sheet(g, MAT, E, np.stack([np.stack([np.full(n - s0, .55), fv(t[s0:])], -1), np.stack([np.full(n - s0, .57), fv(t[s0:])], -1)], 1), .95 * tone, out=np.repeat(np.gradient(P, axis=1)[s0:, e][:, None] * (-1 if e == 0 else 1), 2, 1))
    E = np.stack([P[-1], I[-1]], 1)
    st.sheet(g, MAT, E, np.stack([np.stack([.75 + v * .23, 0 * v + .93], -1), np.stack([.75 + v * .23, 0 * v + .97], -1)], 1), .9 * tone, out=(0, 0, -1))
    # fins: three on the back, two under the tail stock; the tail above the tie

    def fin(pts, dirs, h, u0, sw):
        k_ = len(pts)
        j = np.linspace(0, 1, 5)
        crump = np.stack([nz(np.stack([np.arange(k_) * .9 + u0, 0 * np.arange(k_) + w * 1.5, 0 * np.arange(k_)], -1), 1.0, 2) for w in j], 1)
        Q = pts[:, None] + dirs[:, None] * (j[None] * h[:, None])[..., None] + np.array([0, 1.0, 0]) * (crump * .012 * j[None])[..., None] + np.array([0, 0, -1.0]) * (sw * j[None] * h[:, None])[..., None]
        uv = np.stack(np.broadcast_arrays(.015 + .05 * j[None], (.1 + .2 * np.arange(k_) / k_)[:, None]), -1)
        nn = norm(np.cross(np.gradient(Q, axis=0), np.gradient(Q, axis=1)))
        for sd in (1, -1):
            st.sheet(g, MAT, Q + nn * .0006 * sd, uv, .62 * tone, out=nn * sd)
    mid = m // 2
    for (a0, a1, h) in ((.16, .36, .030), (.42, .64, .034), (.68, .86, .038)):
        j = np.where((t > a0) & (t < a1))[0]
        w = np.sin(np.linspace(.35, 2.6, len(j)))
        fin(P[j, mid] - N[j, mid] * .003, norm(N[j, mid]), h * w * r.uniform(.6, 1.1), a0 * 9, r.uniform(-.7, .1))
    for (a0, a1, h) in ((.13, .30, .026),):
        j = np.where((t > a0) & (t < a1))[0]
        p = (P[j, 0] + P[j, -1]) / 2
        fin(p, norm(np.stack([0 * j + 1.0, 0 * j, 0 * j], -1)), h * np.sin(np.linspace(.35, 2.6, len(j))) * r.uniform(.6, 1.1), 5, r.uniform(-.7, .1))
    f = np.linspace(-1, 1, 9)
    root = np.stack([f * .011, 0 * f, 0 * f - .030], -1)
    d = norm(np.stack([f * .62, .10 * np.sin(f * 5 + i), 0 * f + 1.0], -1))
    fin(root, d, .094 + .020 * np.abs(f) + r.normal(0, .004, 9), 3, 0)
    return g


def rail(g, rng, a, b, r, step=(.12, .19), s=(.85, 1.15), dens=.92):
    """pairs tied by the tail and thrown over the pole a-b"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a); ax = (b - a) / L
    q = np.array([-ax[1], ax[0], 0]) / np.hypot(*ax[:2])
    up = np.array([0, 0, 1.0])
    x = .08
    while x < L - .06:
        if rng.random() < dens:
            for sd in (1, -1):
                z = rng.uniform(*s)
                p = a + ax * (x + rng.normal(0, .010)) + q * sd * (r + .012) - up * (r * .2 + .030 * z)
                A, B = rng.normal(0, .07, 2)
                ca, sa, cb, sb = np.cos(A), np.sin(A), np.cos(B), np.sin(B)
                M = st.rotz(np.arctan2(ax[1], ax[0]) + rng.choice([-1, 1]) * np.pi / 2 + rng.normal(0, .75)) @ np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
                o = cod(int(rng.integers(8))).moved(M * z, p)
                c = rng.uniform(.86, 1.0)
                for m in o.p:
                    o.p[m] = [w[:3] + (np.clip(w[3] * c, 0, 1),) + tuple(w[4:]) for w in o.p[m]]
                g.join(o)
            t = np.linspace(-.62 * np.pi, .62 * np.pi, 9)
            for d in (-.006, .006):
                st.rope(g, a + ax * (x + d) + q * (np.sin(t) * (r + .010))[:, None] + up * (np.cos(t) * (r + .006) - .012 * (np.abs(t) > 1.7))[:, None], .005, "HempRope", 5, (.80, .74, .62))
        x += rng.uniform(*step)

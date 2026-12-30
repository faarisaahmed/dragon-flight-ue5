"""Nets as real meshes of twine: hung over poles, heaped, furled along a spar, with head line, floats and sinkers. Shapes come from sim.py."""
import numpy as np

import hb as H
from hb import B, DW, Geo, HEMP, HW, LB, NY, NZ, Net, SP, Sim, TROPE, X, Z3, frame, norm, smooth, st, tint

BARK = (.98, .80, .66)                                    # twine steeped in bark liquor over the tarred texture
PALE = (.80, .72, .58)


def twine(kind):
    return dict(bark=(HEMP, (.36, .262, .185)), old=(HEMP, (.44, .39, .33)), pale=(HEMP, (.80, .74, .62)), tar=(TROPE, (.75, .72, .70)))[kind]


def hung(g, a, b, rng, W=None, drop=1.6, bar=.06, r=.0014, open_=.11, kind="bark", rail=.045, ground=None, tie=.30, foot=True, side=1, over=0.0, floats=0, wind=0.0, steps=260, caps=(), lift=(), hang=.05, bunch=.8, swag=0.0, wood=None):
    """A net hung by its head line under (or thrown over: over = how much of it falls on the far side) the rail a-b.
    open_ small = bunched into folds the way nets are gathered to dry."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ax = norm(b - a); L = np.linalg.norm(b - a); q = norm(np.cross(ax, Z3)) * side
    vb = bar * np.sqrt(1 - .45 ** 2)
    nw, nh = int(L / (2 * bar * open_)), int((drop + over) / vb) + 1
    net = Net(nw, nh, bar)
    P = net.lay(lambda U, V: np.stack([U, 0 * U, V], -1), open_)
    U = P[:, 0] * (L / max(P[:, 0].max(), 1e-6)); lam = rng.uniform(.42, .60); ph0 = rng.random() * 6.28
    U = np.clip(U + bunch * lam / 6.283 * np.sin(6.283 * U / lam + ph0 + 1.4 * NY(np.column_stack([U * .9, 0 * U, 0 * U + 3]), 1.0, 1)), 0, L)      # gathered in bunches along the pole
    V = P[:, 2] * (vb / (bar * np.sqrt(1 - open_ ** 2)))
    s = Sim(thick=.012, pad=r * 2.5, mu_ground=.8)
    s.flat(-50 if ground is None else ground)
    s.cap(a - ax * .3, b + ax * .3, rail, .9)
    for c in caps:
        s.cap(*c)
    ph = U * 17 + 3.2 * NY(np.column_stack([U * 1.3, 0 * U, 0 * U + rng.random() * 40]), 1.0, 2)
    fold = .10 * np.sin(ph) * np.clip(.35 + V / .5, 0, 1) + .03 * NY(np.column_stack([U * 5, V * 2, 0 * U + rng.random() * 40]), 1.0, 2)
    if over:
        s_ = V - over * (1 + .22 * np.sin(U * 5.1 + ph0) + .15 * np.sin(U * 11.3))                                                          # arc over the top of the rail
        R0 = rail + r * 3
        th = np.clip(s_ / R0, -np.pi / 2, np.pi / 2)
        y = np.sin(th) * R0
        z = np.cos(th) * R0 - np.maximum(np.abs(s_) - R0 * np.pi / 2, 0)
        off = np.maximum(np.abs(s_) - R0 * np.pi / 2, 0)
        y = y + np.sign(s_) * np.abs(fold) * np.clip(off / .25, 0, 1)
        P = a + ax * U[:, None] + q * y[:, None] + Z3 * z[:, None]
        fixed = None
    else:
        P = a + ax * U[:, None] + q * (fold * .8 * np.clip(V / .3, 0, 1) + rail * .0)[:, None] - Z3 * (V + rail + hang)[:, None]
        row = net.k[:, 0]
        fixed = np.zeros(len(P), bool); fixed[row] = True
        # head line sags between its ties
        Lt = max(1, int(L / tie))
        sg = .035 * np.abs(np.sin(np.pi * U[row] / L * Lt)) * (1 + .4 * np.sin(U[row] * 3.1))
        P[row] = a + ax * U[row][:, None] + q * (.012 * np.sin(U[row] * 9))[:, None] - Z3 * (rail + hang * .3 + sg)[:, None]
    if ground is not None:
        P[:, 2] = np.maximum(P[:, 2], ground + .004 + .02 * rng.random(len(P)))
    if swag and not over:                                                       # caught up on the rail at a few places only: the head line hangs in loops between them
        pin = np.unique([int(np.argmin(np.abs(U[row] - L * (i + rng.uniform(-.16, .16) * (0 < i < Lt)) / Lt))) for i in range(Lt + 1)]); pin = np.unique(np.concatenate([pin, np.clip(pin + 1, 0, nw - 1)])); fixed[:] = False; fixed[row[pin]] = True
        d_ = np.abs(U[row][:, None] - U[row][pin][None]).min(1); P[row, 2] -= np.sqrt(np.clip(d_, 0, None)) * swag * .5
    net.put(s, P, fixed)
    bot = net.k[:, -1]
    if swag and not over:
        s.link(row[1:], row[:-1], L * (1 + swag) / nw, 1e-6)
    if foot:                                                                # the foot line keeps the lower edge together
        s.link(bot[1:], bot[:-1], L / nw * 1.02, 1e-6)
    top0 = net.k[:, 0]
    if over:
        s.link(top0[1:], top0[:-1], L / nw * 1.02, 1e-6)
    for i, p in lift:
        s.w[0][net.k[int(i * (nw - 1)), -1]] = 0; s.x[0][net.k[int(i * (nw - 1)), -1]] = p
    if wind:
        s.f[0][:] = q * wind
    s.run(steps, 14, damp=1.8)
    x = s.x[:len(P)]
    mat, col = twine(kind)
    keep = None
    if over:                                                                    # twine bends over the pole; it does not bridge it from knot to knot
        w0 = (wood or rail * .92) + r * 1.2; mid = lambda p: a + ax * ((p - a) @ ax)[..., None]  # noqa: E731

        def hug(p):
            c = mid(p); v = p - c; d = np.linalg.norm(v, axis=-1, keepdims=True); up = v[..., 2:] > -.012; return c + v / np.maximum(d, 1e-6) * np.where(up, np.clip(d, w0, w0 + .004), np.maximum(d, w0))
        near = lambda p: np.linalg.norm(p - mid(p), axis=-1) < rail + .035  # noqa: E731
        k_ = near(x); x = x.copy(); x[k_] = hug(x[k_]); e0, e1 = x[net.E[:, 0]], x[net.E[:, 1]]; nr = near(e0) | near(e1); t = np.linspace(0, 1, 5)[None, :, None]; P_ = e0[nr][:, None] * (1 - t) + e1[nr][:, None] * t; H.strands(g, mat, hug(P_), r, 3, np.repeat(np.asarray(col, float)[None], len(P_), 0)); keep = ~nr
    H.net_mesh(g, net, x, r, rng, mat, col, keep=keep)
    head, ft = x[net.k[:, 0]], x[net.k[:, -1]]
    lm, lc = (TROPE, (1, .92, .85)) if kind != "pale" else (HEMP, (.8, .74, .62))
    H.laid(g, H.spline(head[::max(1, nw // 60)], .02), r * 5.5, lm, rng, lc, sides=7, fuzz=30, per=.42)
    if foot:
        H.laid(g, H.spline(ft[::max(1, nw // 60)], .02), r * 5.0, lm, rng, lc, sides=7, fuzz=30, per=.42)
    if not over:
        for k in range(Lt + 1):                                              # ties round the rail
            i = min(nw - 1, int(k / Lt * (nw - 1)))
            c = a + ax * (head[i] - a) @ ax if False else a + ax * ((head[i] - a) @ ax)
            t = np.linspace(-1.75 * np.pi, 1.75 * np.pi, 34)
            p = c + q * (np.sin(t) * (rail + .004))[:, None] + Z3 * (np.cos(t) * (rail + .004))[:, None] + ax * (t * .0022)[:, None]
            p = np.vstack([[head[i]], p, [head[i] + ax * .004]])
            st.rope(g, p, .0045, lm, 5, np.array(lc) * .9)
            e = p[-1]
            st.rope(g, H.spline([e, e + q * .015 - Z3 * .02, e + q * .01 - Z3 * .07], .012), .0035, lm, 4, np.array(lc) * .8)
    return net, x


def mass(g, c, rx, ry, h, rng, col, layers=5, res=.018, base=0.0, open_top=False):
    """the body of a piled net: folds over folds of net cloth on a dark core, slumped at the foot"""
    c = np.asarray(c, float); n = max(26, int(2.6 * max(rx, ry) / res)); a = np.linspace(-1.30, 1.30, n); u, v = np.meshgrid(a, a, indexing="ij"); col = np.asarray(col, float); t = st.tile("HB_NetCloth"); sd = rng.random() * 70
    q = np.stack([u * rx * 9 + sd, v * ry * 9, 0 * u], -1); big = .20 * NZ(q * .45, 1.0, 2)
    for k in range(-1, layers):
        o = np.array([0, 0, 11.3 * k]); wx, wy = NZ(q * .7 + o, 1.0, 2), NZ(q * .7 + o + 40, 1.0, 2)
        f = np.abs(NZ(q * [1, 1, 1] + np.stack([wx, wy, 0 * wx], -1) * 1.1 + o, 1.0, 1)); f = 1 - np.clip(f * 3.2, 0, 1)                                    # sharp-backed folds
        d = np.hypot(u, v) * (1.06 - .035 * k) * (1 + big + .10 * NZ(q * 1.6 + o, 1.0, 1)); z = h * np.sqrt(np.clip(1 - d ** 2.4, 0, 1)) * (.80 + .035 * k) + (.012 + .055 * h) * f * smooth(d, 1.15, .75) + .006 * k + .010 * NZ(q * 3 + o, 1.0, 1)
        z = np.maximum(z, .004 + .002 * k) - .03 * smooth(d, 1.02, 1.16); P = np.stack([c[0] + u * rx + .02 * wx, c[1] + v * ry + .02 * wy, c[2] + z + base], -1); cc = np.clip(col * (.62 + .30 * f + .10 * NZ(q * 2 + o + 5, 1.0, 2) - .25 * smooth(z, h * .5, 0))[..., None] * 2.1, 0, 1)
        m = "HB_NetCloth" if k >= 0 else "Wadmal"
        st.sheet(g, m, P, np.stack([u * rx * (1 + .3 * wx * .2) + z * .8 + .11 * k + wx * .03, v * ry + z * .8 + .07 * k + wy * .03], -1) / st.tile(m), cc if k >= 0 else np.clip(col * .28, 0, 1), out=(0, 0, 1))
        e = g.p[m][-1]; kp = (d.ravel() < 1.08) & (z.ravel() > -.004); tt = e[4][kp[e[4]].all(1)]; j = np.unique(tt); r = np.zeros(len(e[0]), int); r[j] = np.arange(len(j)); g.p[m][-1] = tuple(x[j] for x in e[:4]) + (r[tt], None)


def heap(g, c, R0, h, rng, n=None, bar=.046, r=.0012, kind="bark", floats=8, stones=5, line=True, squash=(1, 1), steps=0, floor=None, core=True, tail=None, layers=6):
    """A net thrown down in a pile. The pile is one soft folded surface (long rounded folds with creases between them, slumped at the rim); on it lie several gathered layers of net,
    each a real diamond mesh drawn through a smooth, swirling map, so that no twine kinks: bunched and nearly parallel where the net is pulled together, open where it lies flat.
    The edges of the upper layers are the head line with its floats and the foot line with its stones; both sink into the folds."""
    c = np.asarray(c, float); sx, sy = squash; mat, col = twine(kind); col = np.asarray(col, float); sd = rng.random(3) * 60; ex = 1 / R0
    nz3 = lambda X_, Y_, f, o, k=0.0: NY(np.stack([X_ * f * ex + sd[0], Y_ * f * ex + sd[1], 0 * X_ + sd[2] + k], -1), 1.0, o)  # noqa: E731
    tone = np.random.default_rng(int(sd[0] * 100)).uniform(.72, 1.35, layers); rim = lambda X_, Y_: np.hypot(X_ / sx, Y_ / sy) * ex * (1 + .26 * nz3(X_, Y_, .8, 1, 5) + .16 * nz3(X_, Y_, 2.2, 1, 9))  # noqa: E731
    base = (lambda X_, Y_: floor[0](np.stack([X_ + c[0], Y_ + c[1]], -1))) if floor else (lambda X_, Y_: 0 * X_ + c[2])

    def surf(X_, Y_, lift=0.0):
        d = rim(X_, Y_); X1, Y1 = X_ + .30 * R0 * nz3(X_, Y_, 1.0, 1, 20), Y_ + .30 * R0 * nz3(X_, Y_, 1.0, 1, 30); an = 1.2 * nz3(X_, Y_, .5, 1, 40); ca, sa = np.cos(an), np.sin(an); A, B_ = X1 * ca + Y1 * sa, -X1 * sa + Y1 * ca
        f = lambda k, u, v: np.sqrt(np.clip(np.abs(nz3(A * u, B_ * v, 1.0, 1, k)) * 2.6, 0, 1))  # noqa: E731    long folds: round backs, creases
        dome = np.sqrt(np.clip(1 - np.clip(d, 0, 1) ** 2.3, 0, 1)) * (.74 + .55 * nz3(X_, Y_, 1.15, 1, 60)); e = smooth(d, 1.25, .75)
        return base(X_, Y_) + np.maximum(0, h * dome * .84) + (.030 + .24 * h) * (f(70, 1.0, 3.6) * .62 + f(80, 5.2, 1.5) * .46 + f(85, 7.5, 6.0) * .16) * e + lift
    G = 120; w = 1.75 * R0; u, v = np.meshgrid(np.linspace(-w * sx, w * sx, G), np.linspace(-w * sy, w * sy, G), indexing="ij"); tl = st.tile("HB_NetCloth")
    for k in range(-1, 2):                                                          # what is under the drawn twine: dark matted net, then two layers of net cloth
        P = np.stack([c[0] + u, c[1] + v, surf(u, v, -.016 + .006 * (k + 1))], -1); d = rim(u, v); wx, wy = nz3(u, v, 2.0, 2, 90 + k), nz3(u, v, 2.0, 2, 95 + k); m = "HB_NetCloth" if k >= 0 else "Wadmal"
        P[..., 2] -= .035 * smooth(d, 1.04, 1.15); cc = np.clip(col * (1.35 if k >= 0 else .40) * (.8 + .3 * nz3(u, v, 5, 1, 7))[..., None], 0, 1)
        st.sheet(g, m, P, np.stack([u + .10 * wx + .13 * k, v + .10 * wy + P[..., 2] * .8], -1) / (tl if k >= 0 else st.tile(m)), cc, out=(0, 0, 1))
        e = g.p[m][-1]; kp = (d.ravel() < (.90 if floor else 1.10)); tt = e[4][kp[e[4]].all(1)]; j = np.unique(tt); q = np.zeros(len(e[0]), int); q[j] = np.arange(len(j)); g.p[m][-1] = tuple(x[j] for x in e[:4]) + (q[tt], None)
    lm, lc = (TROPE, (1, .92, .85)) if kind != "pale" else (HEMP, (.8, .74, .62)); top = []
    for k in range(layers):
        gather = rng.uniform(.34, .60) * (.62 if layers > 4 else .78); ext = rng.uniform(.95, 1.25) * (1 - .06 * k) * R0; nw, nh = int(2 * ext / (2 * bar * gather)) + 2, int(2 * ext / (bar * np.sqrt(1 - gather ** 2) * .92)) + 2; yaw = rng.random() * 6.283; ca, sa = np.cos(yaw), np.sin(yaw); off = rng.normal(0, .13, 2) * R0; ks = rng.random() * 40

        def lay_(U, V):                                                             # U, V in -1..1
            pin = 1 - .45 * np.exp(-((V - .5 * np.sin(ks)) / .45) ** 2)                      # pulled together like a waist
            X0 = ext * (U * pin + .16 * np.sin(2.6 * V + ks)); Y0 = ext * (V + .12 * np.sin(2.9 * U + ks * 2)); X1, Y1 = X0 * ca - Y0 * sa + off[0], X0 * sa + Y0 * ca + off[1]
            X1, Y1 = X1 + .16 * R0 * nz3(X1, Y1, 1.7, 1, 100 + 9 * k) + .05 * R0 * nz3(X1, Y1, 5.0, 1, 103 + 9 * k), Y1 + .16 * R0 * nz3(X1, Y1, 1.7, 1, 106 + 9 * k) + .05 * R0 * nz3(X1, Y1, 5.0, 1, 109 + 9 * k)
            X1, Y1 = X1 * sx, Y1 * sy; d = rim(X1, Y1); s_ = np.where(d > 1.05, 1.05 / np.maximum(d, 1e-6) * (1 + .16 * np.tanh((d - 1.05) * 2)), 1); X1, Y1 = X1 * s_, Y1 * s_          # what would run out past the rim lies bunched along it
            return np.stack([c[0] + X1, c[1] + Y1, surf(X1, Y1, .0015 * k + r + .010 * np.clip(nz3(X1, Y1, 6.0, 1, 130 + k), 0, 1))], -1)
        i, j = np.meshgrid(np.arange(nw), np.arange(nh), indexing="ij"); u0 = i + (j % 2) * .5; sgm = np.linspace(0, 1, 4 if layers > 4 else 3)
        for d in (-.5, .5):
            ok = (u0 + d >= 0) & (u0 + d <= nw - .5) & (j < nh - 1); A = u0[ok][:, None] + d * sgm[None]; V = j[ok][:, None] + sgm[None]; L_ = lay_(A / (nw - .5) * 2 - 1, V / (nh - 1) * 2 - 1); H.strands(g, mat, L_, r, 3, np.clip(col * rng.uniform(.75, 1.3, (len(L_), 1)) * tone[k], 0, 1)); top.append(L_[:, ::len(sgm) - 1].reshape(-1, 3))
            if d > 0:
                H.soft_knots(g, mat, L_[:, 0], L_[:, 1] - L_[:, 0], np.roll(L_[:, 1] - L_[:, 0], 1, 0) + [1e-4, 0, 2e-4], r * 1.9, np.random.default_rng(len(L_)), col * .85); n_ = len(L_); rng.uniform(.8, 1.25, (n_, 1, 1)); rng.uniform(.8, 1.25, (n_, 6, 1)); rng.random(n_); rng.random((n_, 2))
        if line and k >= layers - 2:                                                       # the two last layers show their edges
            for V_, d, num in ((-.86, .010, floats), (.86, .008, stones)) if k == layers - 1 else ((-.80, .010, floats // 2), (.70, .008, stones // 2)):
                t = np.linspace(-1, 1, 160); y = lay_(t, 0 * t + V_ + .05 * np.sin(t * 5 + ks)); y[:, 2] += d * .5; y = H.spline(y, .012); H.laid(g, y, d * min(1, R0 / .3), lm, rng, lc, sides=8, fuzz=20, per=.45); num = min(num, int(len(y) * .012 / .19))
                for z in np.unique(np.linspace(6, len(y) - 7, max(num, 1)).astype(int)) if num else ():
                    z = int(np.clip(z + rng.integers(-4, 5), 5, len(y) - 6)); w_ = y[max(z - 5, 0):z + 6]; z = max(z - 5, 0) + int(np.argmin(w_[:, 2])); z = min(max(z, 3), len(y) - 4); tt = norm(y[z + 3] - y[z - 3])          # it rolls into the nearest hollow
                    if V_ < 0:
                        float_(g, y[z] + Z3 * .006, tt, rng, L=rng.uniform(.085, .125), w=rng.uniform(.036, .052))
                    else:
                        sinker(g, y[z] + Z3 * .010, rng, rng.uniform(.028, .038))
    return dict(x=np.concatenate(top))


def plait(g, pts, up, w, rng, n=5, d=.007, mat=None, col=(.62, .54, .42)):
    """a flat band plaited of n cords"""
    q = H.spline(pts, .008); T_ = norm(np.gradient(q, axis=0)); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]); up = np.asarray(up, float); up = np.broadcast_to(up, q.shape) if up.ndim == 1 else np.stack([np.interp(np.linspace(0, 1, len(q)), np.linspace(0, 1, len(up)), up[:, k]) for k in range(3)], 1); S_ = norm(np.cross(up, T_)); N_ = np.cross(T_, S_); p = w * 2.2
    for i in range(n):
        f = (s / p + i / n) % 1; tri = 1 - 4 * np.abs(f - .5); y = np.sin(np.pi / 2 * tri) * (w - d) / 2; z = np.sin(2 * np.pi * (f * (n - 1) / 1 + .25)) * d * .38
        st.rope(g, q + S_ * y[:, None] + N_ * z[:, None], d, mat or HEMP, 6, np.asarray(col) * rng.uniform(.82, 1.05))


def withyband(g, pts, r, rng, col, tail=.12, closed=True):
    """two withies twisted round one another and tucked in: a hoop, a hinge, a tie"""
    q = H.spline(pts, .012); T_ = norm(np.gradient(q, axis=0)); a = np.cross(T_, [.3, .2, .93]); a = norm(a); b = np.cross(T_, a); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]); w = s / (r * 13) * 6.283
    for i in range(2):
        c = q + (a * np.cos(w + i * np.pi)[:, None] + b * np.sin(w + i * np.pi)[:, None]) * r * .92; e = c[-1] + (T_[-1] * .7 + norm(rng.normal(size=3)) * .5) * tail * rng.uniform(.5, 1); c = np.vstack([c, (c[-1] + e) / 2 + rng.normal(0, .005, 3), e])
        st.tube(g, LB_(), c, r * np.linspace(1.12, .75, len(c)) * (1 + .06 * np.sin(np.arange(len(c)) * .8 + i)), 8, H.withy(rng, *col), cap=True, uoff=rng.random(), tmat="HB_LogEndC", wob=.05)


def LB_():
    return H.B.LB


def float_(g, p, t, rng, L=None, w=None, mat=None):
    """wooden net float: a flat oval of pine, bored or notched at the ends"""
    L, w = L or rng.uniform(.10, .15), w or rng.uniform(.045, .062)
    M = frame(x=t, z=Z3 + rng.normal(0, .35, 3))
    s = np.linspace(0, 1, 15)
    k = np.sin(np.pi * np.clip(s, .02, .98)) ** .42
    k = k * (1 - .28 * np.exp(-((np.abs(s - .5) - .36) / .035) ** 2))        # notches for the seizing
    pr = H.rrect(1, 1, .32, 3)[None] * np.stack([w * k, .032 * k ** .7], 1)[:, None]
    C = np.asarray(p, float) + ((s - .5) * L)[:, None] * M[:, 0]
    H.sweep(g, mat or DW, C, np.repeat(M[:, 1][None], 15, 0), np.repeat(M[:, 2][None], 15, 0), pr, tint(rng, .55, .95), uoff=rng.random(2))
    for e in (-.36, .36):
        H.seizing(g, np.asarray(p) + M[:, 0] * e * L, M[:, 0], w * .36, .010, .003, rng, el=.42, sides=4, mat=TROPE, col=(1, .9, .8), other=M[:, 2])


def sinker(g, p, rng, r=.035, mat=None):
    """beach pebble with a groove pecked round it and a turn of line"""
    k = Geo()
    X.loose(k, (0, 0), r * 2, rng, z=0, sink=.0, mat=mat, lod=1)
    lo, hi = k.bounds()
    k = k.moved(np.eye(3), np.asarray(p, float) - (np.array(lo) + hi) / 2)
    g.join(k)
    e = (np.array(hi) - lo) / 2; V = np.vstack([v[0] for q_ in k.p.values() for v in q_]) - p
    a = np.linspace(0, 2 * np.pi, 41)
    for o in (0, 1):                                                          # the line lies on the stone
        ax = rng.normal(0, .12); h = [np.cos(ax + o * 1.57), np.sin(ax + o * 1.57), 0]; n = np.array([-h[1], h[0], 0]); w = V[np.abs(V @ n) < .30 * e.max()]
        D = np.cos(a)[:, None] * h + np.sin(a)[:, None] * Z3; w = w if len(w) > 9 else V; ca = (w @ D.T) / np.maximum(np.linalg.norm(w, axis=1)[:, None], 1e-6); rr = np.where(ca > .90, w @ D.T, 0).max(0); rr = np.where(rr > 0, rr, e.min()); rr = (np.roll(rr[:-1], 1) + rr[:-1] * 2 + np.roll(rr[:-1], -1)) / 4; rr = np.append(rr, rr[0])
        st.rope(g, D * (rr + .0012)[:, None] + p, .0036, TROPE, 5, (1, .92, .85))


def furl(g, a, b, r, rng, bar=.06, tw=.0014, kind="bark", ties=.55, nw=None, sag=.0, turns=1.6, under=None, strands=10):
    """A net rolled and bunched along a-b: its bars run nearly lengthwise, squeezed at each tie."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a); M = frame(x=b - a, z=Z3)
    nh = int(L / (bar * .985)); nw = nw or strands * 7
    net = Net(nw, nh, bar)
    i, j = np.meshgrid(np.arange(nw), np.arange(nh), indexing="ij")
    s = (j + .5) / nh * L + .012 * rng.normal(size=i.shape)
    n = max(1, round(L / ties))
    sq = 1 - .48 * np.exp(-((((s / L * n) + .5) % 1 - .5) * L / n / .045) ** 2)
    f = (i + (j % 2) * .5) / nw
    sd = rng.random() * 50
    th = f * 2 * np.pi * turns * 2.7 + 1.1 * NY(np.stack([s * 1.4, f * 5, 0 * s + sd], -1), 1.0, 2) + s * .5
    rr = r * np.sqrt(np.clip((f * 7.3) % 1, .45, 1)) * sq * (1 + .22 * NY(np.stack([s * 2.2, np.cos(th) * 1.2, np.sin(th) * 1.2 + sd], -1), 1.0, 2))
    y, z = np.cos(th) * rr, np.sin(th) * rr - .15 * r - sag * np.sin(np.pi * s / L)
    P = a + s.reshape(-1, 1) * M[:, 0] + y.reshape(-1, 1) * M[:, 1] + z.reshape(-1, 1) * M[:, 2]
    mat, col = twine(kind)
    H.net_mesh(g, net, P, tw, rng, mat, col, segs=1)
    st.tube(g, mat, [a + (b - a) * t - Z3 * (sag * np.sin(np.pi * t) + .1 * r) for t in np.linspace(0, 1, 14)], r * .40, 9, np.array(col) * .7, vrep=None, cap=True, tmat=mat)
    for k in range(n):
        t = (k + .0) / n if False else (k + .5) / n
        p = a + (b - a) * (np.round(t * n) / n if False else t) - Z3 * (.15 * r + sag * np.sin(np.pi * t))
    for k in range(0, n + 1):
        t = np.clip(k / n, .01, .99)
        p = a + (b - a) * t - Z3 * (.15 * r * 1 + sag * np.sin(np.pi * t))
        H.seizing(g, p, M[:, 0], r * .60, .035, .007, rng, mat=HEMP, col=(.62, .54, .44))
    return net, P

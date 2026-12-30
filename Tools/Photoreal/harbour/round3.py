"""Straw as round stems, sacks sewn and corded, cloth laid on what is under it, the sham's head."""
import numpy as np
from scipy.spatial import cKDTree

import hb as H

st = H.st
norm, NZ, smooth, Geo = H.norm, H.NZ, H.smooth, H.Geo
Z3 = np.array([0, 0, 1.0])
STRAW, HEMP = "HB_Straw", "HempRope"


def stems(g, P, rng, r=(.0013, .0024), col=None, sides=4):
    """P (m, n, 3): m stems, each a round straw with its own bit of the straw picture"""
    m, n = P.shape[:2]; rr = rng.uniform(*r, (m, 1)); c = rng.uniform(.62, 1.15, (m, 1)) * np.where(rng.random((m, 1)) < .25, [[.80, .76, .70]], [[1.0, .95, .84]]) * (1 if col is None else np.asarray(col, float))
    H.strands(g, STRAW, P, rr, sides, np.clip(c, 0, 1)); e = g.p[STRAW][-1]; L = np.linalg.norm(np.diff(P, axis=1), axis=2).sum(1)
    uv = np.stack(np.broadcast_arrays(rng.random(m)[:, None, None] + np.linspace(0, .022, sides + 1)[None, None], rng.random(m)[:, None, None] + (np.linspace(0, 1, n)[None] * L[:, None] / .25)[..., None]), -1); g.p[STRAW][-1] = (e[0], e[1], uv.reshape(-1, 2).astype("f4"), e[3], e[4], *e[5:])


def loose(g, rng, c, R, n, L=(.12, .40), h=.05, ground=None, col=None, squash=1.0):
    """straw dropped on the ground: stems lying across each other, thickest in the middle; ground(x, y) -> z"""
    a, q = rng.random(n) * 6.283, R * rng.random(n) ** .8; x, y = c[0] + np.cos(a) * q, c[1] + np.sin(a) * q * squash; l, th, b = rng.uniform(*L, n), rng.random(n) * 6.283, rng.normal(0, .35, n); t = np.linspace(-.5, .5, 5)
    X = x[:, None] + np.cos(th[:, None] + b[:, None] * t) * l[:, None] * t; Y = y[:, None] + np.sin(th[:, None] + b[:, None] * t) * l[:, None] * t; base = ground(X, Y) if ground else np.zeros_like(X) + (c[2] if len(c) > 2 else 0)
    top = .003 + h * rng.random(n) ** 1.5 * np.clip(1 - (q / R) ** 2, 0, 1); tilt = rng.normal(0, .05, n); Z = np.maximum(base + top[:, None] + (tilt * l)[:, None] * t, base + .0025); stems(g, np.stack([X, Y, Z], -1), rng, col=col)


def sheafed(g, rng, C, rad, bands, n, L=(.35, .75), flare=.05, col=None, k=130):
    """A long body of straw: C(t) its middle line, rad(t) its half thickness, tied at bands. Swells between the ties, no two swells alike; stems lie along it, their ends lift over the next tie."""
    t = np.linspace(0, 1, k); c = C(t); Ln = np.linalg.norm(np.diff(c, axis=0), axis=1).sum(); T_ = norm(np.gradient(c, axis=0)); S = norm(np.cross(T_, Z3)); U = np.cross(S, T_); s0 = rng.random() * 50; bands = np.asarray(bands, float); seg = rng.uniform(.93, 1.10, len(bands) + 1)

    def R(tt, a):
        tt, a = np.broadcast_arrays(np.asarray(tt, float), np.asarray(a, float)); i = np.searchsorted(bands, tt); d = np.abs(tt[..., None] - bands).min(-1) * Ln
        q = np.stack([tt * Ln * 2.4, np.cos(a) * 1.3 + s0, np.sin(a) * 1.3], -1); m = seg[i]
        return rad(tt) * (m * (1 + .13 * NZ(q, 1.0, 2) + .035 * NZ(q * 4, 1.0, 1)) * (1 - .25 * np.exp(-(d / .085) ** 1.6)) - .05 * np.sin(a) * (np.sin(a) > 0)) * np.where(np.sin(a) < 0, 1.07, 1.0)

    def at(tt, a, h):
        i = np.clip(np.asarray(tt, float), 0, 1) * (k - 1); g_ = lambda M: np.stack([np.interp(i, np.arange(k), M[:, j]) for j in range(3)], -1)  # noqa: E731
        o = g_(S) * np.cos(a)[..., None] + g_(U) * np.sin(a)[..., None]; over = (np.asarray(tt) - np.clip(tt, 0, 1)) * Ln; return g_(c) + o * (R(np.clip(tt, 0, 1), a) + h)[..., None] + g_(T_) * over[..., None]
    A, B_ = np.meshgrid(t, np.linspace(0, 2 * np.pi, 61), indexing="ij"); P = at(A, B_, 0 * A - .006); P[:, -1] = P[:, 0]; per = float(np.median(rad(t))) * 6.283; reps = max(1, round(per / .25))
    st.sheet(g, STRAW, P, np.stack([B_ / 6.2832 * reps, A * Ln / .25], -1), np.clip(.70 + .20 * NZ(P * 4, 1.0, 2), .3, 1)[..., None] * (1 if col is None else np.asarray(col, float)), out=P - c[:, None])
    t0, a0, l = rng.uniform(-.02, 1, n), rng.random(n) * 6.283, rng.uniform(*L, n); fw = np.where(rng.random(n) < .85, 1, -1); u = np.linspace(0, 1, 11); tt = t0[:, None] + (fw * l / Ln)[:, None] * u; aa = a0[:, None] + rng.normal(0, .16, n)[:, None] * u + rng.normal(0, .05, n)[:, None] * np.sin(u * 5)
    wild = rng.random(n) < .10; up = np.where(wild, rng.uniform(.3, 1, n) * flare * 1.7, rng.random(n) ** 3 * flare * .7); near = np.exp(-(np.abs(np.clip(tt, 0, 1)[..., None] - bands).min(-1) * Ln / .06) ** 2); h = rng.uniform(-.004, .010, n)[:, None] + up[:, None] * u ** 2.4 * (1 - .92 * near)
    stems(g, at(tt, aa, h), rng, col=col, sides=3); return at, R, Ln


def bale(g, c, rng, L=.8, W=.5, H_=.4, yaw=0.0, mat="HB_Sail", col=(.62, .52, .40), rope=.014, stations=(-.27, .27)):
    """Wadmal in its wrapper: a soft box, corners rounded, the cords sunk in, the ends folded like a parcel and sewn. Each face carries the weave straight."""
    k = Geo(); s0 = rng.random(3) * 40; col = np.asarray(col, float); r = min(W, H_) * .20; hx = np.array([L, W, H_]) / 2; fat = rng.uniform(.9, 1.15)

    def surf(p):
        """a point of the sharp box -> the sack"""
        p = np.asarray(p, float); i = np.clip(p, -hx + r, hx - r); q = i + norm(p - i + 1e-9) * r; u = p / hx; o = norm(p - i * .75 + 1e-9)
        b = .16 * H_ * fat * (1 - u[..., 0] ** 2 * .9) ** .5 * (1 - np.minimum(np.abs(u[..., 1]), np.abs(u[..., 2])) ** 2); cd = np.max([np.exp(-((p[..., 0] - t * L) / (.050 + .02 * np.abs(NZ(p * 5 + s0, 1.0, 1)))) ** 2) for t in stations] + [.75 * np.exp(-(p[..., 1] / .045) ** 2) * (np.abs(u[..., 2]) > .5) + .75 * np.exp(-(p[..., 1] / .045) ** 2) * (np.abs(u[..., 0]) > .9)], 0)
        w = .010 * NZ(p * 6 + s0, 1.0, 3) + .013 * np.exp(-((np.min([np.abs(p[..., 0] - t * L) for t in stations], 0) - .055) / .05) ** 2) * np.sin((p[..., 1] - p[..., 2]) * 55 + 3 * NZ(p * 4 + s0, 1.0, 1))
        q = q + o * (b * .55 - .034 * cd + w)[..., None]; low = q[..., 2] < -hx[2] * .93; q[..., 2] = np.where(low, -hx[2] * .93 + (q[..., 2] + hx[2] * .93) * .15, q[..., 2]); return q + [0, 0, hx[2] * .95], cd
    F = []
    for ax in range(3):
        for sg in (-1, 1):
            b1, b2 = (ax + 1) % 3, (ax + 2) % 3; n1, n2 = [max(9, int(2 * hx[j] / .016)) for j in (b1, b2)]; A, B_ = np.meshgrid(np.linspace(-1, 1, n1) * hx[b1], np.linspace(-1, 1, n2) * hx[b2], indexing="ij"); p = np.zeros(A.shape + (3,)); p[..., ax] = sg * hx[ax]; p[..., b1], p[..., b2] = A, B_; F.append((p, ax, sg, A, B_))
    Q = [surf(f[0]) for f in F]; allp, alln = [], []
    for (P, _), f in zip(Q, F):
        a, b = P.shape[:2]; T = st.grid_tris(a, b); n_ = st.vnormals(P.reshape(-1, 3), T); n_ = n_ * (1 if (n_ * (P.reshape(-1, 3) - [0, 0, hx[2]])).sum() > 0 else -1); allp.append(P.reshape(-1, 3)); alln.append(n_)
    X, Nn = np.concatenate(allp), np.concatenate(alln); nb = cKDTree(X).query_ball_point(X, 2e-3); Nn = norm(np.array([Nn[i].sum(0) for i in nb])); o = 0
    for (P, cd), (p, ax, sg, A, B_), ap in zip(Q, F, allp):
        m = len(ap); Ng = Nn[o:o + m].reshape(P.shape); o += m; uv = (np.stack([B_, A], -1) if ax == 2 else np.stack([A, B_], -1)) / .45 + rng.random(2)
        cc = col * (1 - .30 * cd - .10 * smooth(P[..., 2], .05, .0))[..., None] * (1 + .13 * NZ(P * 4 + s0, 1.0, 3))[..., None]; st.sheet(k, mat, P, uv, np.clip(cc, 0, 1), out=Ng); e = k.p[mat][-1]; k.p[mat][-1] = (e[0], Ng.reshape(-1, 3).astype("f4"), *e[2:])
    for sg in (-1, 1):                                                          # parcel ends: two side flaps tucked in, the upper folded down over them and sewn
        for nm, tri in (("s", [(-1, -1), (-1, 1), (.10, 0)]), ("s", [(1, -1), (1, 1), (-.10, 0)]), ("t", [(-1, 1), (1, 1), (0, -.35)])):
            a, b, d = [np.array([sg * hx[0], q[0] * hx[1] * .97, q[1] * hx[2] * .97]) for q in tri]; U, V = np.meshgrid(np.linspace(0, 1, 26), np.linspace(0, 1, 18), indexing="ij"); p = (a * (1 - U)[..., None] + b * U[..., None]) * (1 - V)[..., None] + d * V[..., None]
            P, _ = surf(p); h = (.003 if nm == "s" else .0085) + .004 * V * np.abs(np.sin(U * 9 + V * 4)); P = P + np.array([sg, 0, 0]) * h[..., None]; H.shell(k, mat, P, .0028, np.stack([p[..., 1], p[..., 2]], -1) / .45 + rng.random(2), np.clip(col * rng.uniform(.88, 1.02) * (1 - .22 * smooth(V, .82, 1.0))[..., None], 0, 1), flip=(np.cross(P[1, 0] - P[0, 0], P[0, 1] - P[0, 0])[0] * sg) < 0)
            if nm == "t":
                e = np.concatenate([P[0], P[-1][::-1]]); m = 34; i = np.linspace(1, len(e) - 2, m); A_ = np.stack([np.interp(i, np.arange(len(e)), e[:, j]) for j in range(3)], 1); H.bars(k, HEMP, A_ + [sg * .001, 0, -.010], A_ + np.column_stack([np.full(m, sg * .003), rng.normal(0, .004, m), np.full(m, .012)]), .0016, 4, col=np.array([.62, .54, .42]), segs=2, sag=np.full(m, .002))
    def cord(p):
        P, _ = surf(p); d = norm(P - [0, 0, hx[2]]) ; P = P + d * rope * .30
        for _ in range(2):
            P[1:-1] = P[1:-1] * .5 + (P[:-2] + P[2:]) * .25
        H.laid(k, P, rope, HEMP, rng, (.66, .57, .44), sides=9, per=.45, fuzz=25)
    ring = lambda b1, b2: np.concatenate([np.stack([np.linspace(-1, 1, 14), 0 * np.arange(14) - 1], 1), np.stack([0 * np.arange(12) + 1, np.linspace(-1, 1, 14)[1:-1]], 1), np.stack([np.linspace(1, -1, 14), 0 * np.arange(14) + 1], 1), np.stack([0 * np.arange(12) - 1, np.linspace(1, -1, 14)[1:-1]], 1), [[-1, -1]]]) * [b1, b2]  # noqa: E731
    for t in stations:
        q = ring(hx[1], hx[2]); cord(np.column_stack([0 * q[:, 0] + t * L + .006 * np.sin(q[:, 0] * 9), q]))
    q = ring(hx[0], hx[2]); cord(np.column_stack([q[:, 0], 0 * q[:, 0] + .006 * np.sin(q[:, 0] * 7), q[:, 1]]))
    for t in stations:                                                          # where they cross: a hitch and an end
        p = surf(np.array([[t * L, 0, hx[2]]]))[0][0] + [0, 0, rope * .7]; a = np.linspace(0, 6.283 * 1.3, 16); H.laid(k, p + np.stack([np.cos(a) * rope * .95, np.sin(a) * rope * .95, a * .0012], 1), rope * .85, HEMP, rng, (.62, .53, .40), sides=8, per=.5)
        H.laid(k, H.spline([p + [rope, 0, .002], p + [.04, .03 * rng.choice([-1, 1]), .006], p + [.075, .05, -.004]], .01), rope * .85, HEMP, rng, (.62, .53, .40), sides=8, per=.5, fuzz=60)
    g.join(k.moved(H.rotz(yaw) if hasattr(H, "rotz") else rotz(yaw), c))


def rotz(a):
    c, s = np.cos(a), np.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def hank(g, rng, p0, col, h=.46, n=230, r=.00085, tie=(.62, .54, .42), along=(1, 0, 0)):
    """A hank of plied yarn thrown over a line at p0: closed loops, given a turn or two, tied loosely below the line, its bights hanging uneven."""
    x = np.asarray(along, float); y = np.cross(Z3, x); m = 60; s = np.linspace(0, 1, m, endpoint=False); q = rng.normal(0, .42, (n, 2)); q = q / np.maximum(1, np.linalg.norm(q, axis=1, keepdims=True)); l = h * (1 + rng.normal(0, .022, n)); ph = 2 * np.pi * s; col = np.asarray(col, float)
    # the loop: over the line (s = 0), down in front, round the bight (s = .5), up behind
    v = (1 - np.cos(ph)) / 2; v = np.clip(v * 1.0, 0, 1); side = np.sin(ph); w0 = .010 + .016 * np.sin(np.pi * np.clip(v, 0, 1)) ** .7
    b = .0225 * (1 - .52 * np.exp(-((v - .16) / .05) ** 2)) * (1 + .20 * smooth(v, .7, 1.0)); tw = rng.uniform(.8, 1.3) * np.pi * smooth(v, .15, .95)                                  # the two halves wind about each other
    ox = q[:, :1] * b * 1.05 + rng.normal(0, .0016, (n, 1)) * np.sin(ph * 3 + rng.random((n, 1)) * 6); oy = q[:, 1:] * b * .9 + np.sign(side) * w0 * .72 * np.minimum(1, np.abs(side) * 3); wa = .0035 * np.sin(v * 21 + rng.random((n, 1)) * 6.3) * rng.random((n, 1)) + .0012 * np.sin(v * 70 + rng.random((n, 1)) * 6.3); ox = ox + wa; oy = oy + np.roll(wa, 7, 0); X = ox * np.cos(tw) - oy * np.sin(tw); Y = ox * np.sin(tw) + oy * np.cos(tw)
    top = np.exp(-(v / .035) ** 2); Z = -v * l[:, None] + (.010 + .006 * (q[:, 1:] + 1)) * top + .012 * smooth(v, .93, 1.0) * np.abs(q[:, :1]); P = np.asarray(p0, float) + X[..., None] * x + Y[..., None] * y + Z[..., None] * Z3; P = np.concatenate([P, P[:, :2]], 1)
    c = col * rng.uniform(.80, 1.14, (n, 1)) * (1 + rng.normal(0, .02, (n, 3))); wet = np.concatenate([v, v[:2]]); H.strands(g, "HB_Sail", P, r, 3, np.clip(c[:, None] * (1 - .22 * smooth(wet, .75, 1.0))[None, :, None], 0, 1))
    k = 1500; i, j = rng.integers(0, n, k), rng.integers(0, m, k); a = P[i, j]; d = norm(rng.normal(size=(k, 3))); H.bars(g, "HB_Sail", a, a + d * rng.uniform(.004, .014, (k, 1)), .00026, 3, col=np.clip(c[i] * 1.1, 0, 1), segs=2, sag=rng.uniform(0, .003, k))           # fuzz
    z = np.asarray(p0, float) - [0, 0, h * .16]; a = np.linspace(0, 6.283 * 3.2, 60); H.strands(g, "HB_Sail", (z + x * (np.cos(a) * .0150)[:, None] + y * (np.sin(a) * .0205)[:, None] + Z3 * (.0024 * a / 6.283 - .004)[:, None])[None], .0017, 5, np.asarray(tie, float))
    e = z + y * .021; H.strands(g, "HB_Sail", H.spline([e, e + y * .012 - Z3 * .012, e + y * .010 - Z3 * .05, e + y * .013 + x * .006 - Z3 * .085], .006)[None], .0014, 4, np.asarray(tie, float))


def laid_cloth(g, rng, fn, x0, x1, y0, y1, col, stripes=(), rot=0.0, res=.018, t=.006, mat="HB_Sail", z0=.45, rumple=.05, steps=240, push=(0, 0, 0), hem=(.45, .40, .33)):
    """A blanket let fall on fn(P (..., 2)) -> z: it takes the shape of what is under it and its own folds. stripes: (place 0..1, half width, colour), woven across"""
    Lx, Ly = x1 - x0, y1 - y0; nu, nv = int(Lx / res), int(Ly / res); U, V = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij"); u, v = (U - .5) * Lx, (V - .5) * Ly; cs, sn = np.cos(rot), np.sin(rot); q = np.stack([u * 2.1, v * 2.1, 0 * u + rng.random() * 40], -1); sh = 1 - rumple * 1.2
    P = np.stack([(x0 + x1) / 2 + (u * cs - v * sn) * sh, (y0 + y1) / 2 + (u * sn + v * cs) * sh, z0 + rumple * NZ(q, 1.0, 2) + .02 * NZ(q * 3, 1.0, 1)], -1); S = H.Sim(thick=.010, pad=.005); S.field(fn, P[..., 0].min() - .2, P[..., 0].max() + .2, P[..., 1].min() - .2, P[..., 1].max() + .2, .012); S.cloth(P, rest=np.stack([u, v, 0 * u], -1), bend=2e-4)
    S.f[0][:] = push; S.run(steps, 14, damp=2.0); X = S.x.reshape(nu, nv, 3); X[..., 2] = np.maximum(X[..., 2], fn(X[..., :2]) + .004); X = H.upgrid(X, nu * 2 - 1, nv * 2 - 1); U, V = np.meshgrid(np.linspace(0, 1, nu * 2 - 1), np.linspace(0, 1, nv * 2 - 1), indexing="ij"); c = np.ones(U.shape + (1,)) * np.asarray(col, float)
    for p, w, cc in stripes:
        c = np.where((np.abs(U - p) < w)[..., None], np.asarray(cc, float), c)
    c = c * (1 + .10 * NZ(X * 3, 1.0, 3))[..., None]; e = np.minimum(np.minimum(U, 1 - U) * Lx, np.minimum(V, 1 - V) * Ly); c = c * (1 - .22 * smooth(e, .016, .006))[..., None]; H.shell(g, mat, X, t, np.stack([U * Lx, V * Ly], -1) / st.tile(mat), np.clip(c, 0, 1), flip=np.cross(X[nu, nv - 1] - X[nu - 2, nv - 1], X[nu, nv + 1] - X[nu, nv - 1])[2] < 0); return X


def sham_head(g, rng, at, L=1.0, W=.40, H_=.42):
    """The sham's head: hazel hoops and laths with old sail sewn over them, sagging between; a slit of a mouth with pegs in it, tarred patches for eyes, two bent withies for horns.
    at: Geo is built along +X from the neck, then moved by at = (rotation, place)."""
    k = Geo(); hoops = np.array([.0, .20, .42, .64, .84, 1.0]); s0 = rng.random() * 40; HZ = "HB_OldLog"
    wd = lambda t: np.interp(t, [0, .20, .42, .64, .84, 1.0], [.62, .96, 1.0, .74, .60, .46]) * W / 2  # noqa: E731
    top = lambda t: np.interp(t, [0, .20, .42, .64, .84, 1.0], [.50, .92, .96, .60, .50, .34]) * H_ * .62  # noqa: E731
    bot = lambda t: np.interp(t, [0, .20, .42, .64, .84, 1.0], [.55, .70, .46, .30, .26, .20]) * H_ * .55  # noqa: E731
    drop = lambda t: -.10 * np.clip(t - .3, 0, 1) ** 1.3  # noqa: E731
    lat = np.arange(8) / 8 * 2 * np.pi + .3927 * 0

    def skin(t, a, w=wd, up=top, dn=bot, off=0.0, sag=.034, base=0.0):
        t, a = np.broadcast_arrays(np.asarray(t, float), np.asarray(a, float)); d = np.abs(t[..., None] - hoops).min(-1); e = np.abs((a / (2 * np.pi) * 8 + .5) % 1 - .5) * 2; q = np.stack([t * 4, np.cos(a) * 1.5 + s0, np.sin(a) * 1.5], -1)
        r = 1 - (.050 * e ** 1.5) - sag * 3.2 * np.clip(d / .11, 0, 1) ** 1.4 * (.45 + .55 * e) + .022 * NZ(q, 1.0, 2) + .012 * np.sin(a * 11 + 6 * t + 2 * NZ(q * .7, 1.0, 1)) * np.clip(d / .1, 0, 1); c, s = np.cos(a), np.sin(a)
        ex = .82; y = np.sign(c) * np.abs(c) ** ex * w(t) * r; z = np.sign(s) * np.abs(s) ** ex * np.where(s > 0, up(t), dn(t)) * r; return np.stack([t * L, y, z + drop(t) + base], -1) + np.stack([0 * y, c, s], -1) * np.asarray(off, float)[..., None]
    col = np.array([.66, .56, .42]); T_, A = np.meshgrid(np.linspace(0, 1, 90), np.linspace(-np.pi / 2, 1.5 * np.pi, 121), indexing="ij"); P = skin(T_, A); P[:, -1] = P[:, 0]; m = [0, 40, 81, 121 - 1]
    for i, (a, b, lot) in enumerate(((0, 52, 1.0), (50, 100, .86), (98, 120, 1.06))):                 # three pieces of cloth
        q = P[:, a:b + 1] + (np.array([0, 1, 0]) * np.cos(A[:, a:b + 1])[..., None] + Z3 * np.sin(A[:, a:b + 1])[..., None]) * .002 * i; dirt = np.clip(.45 + .8 * NZ(q * 3 + s0, 1.0, 3) + .5 * smooth(q[..., 2], 0, -.12), 0, 1)
        per = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P[40, a:b + 1], axis=0), axis=1))]); H.shell(k, "HB_Sail", q, .0035, np.stack([np.broadcast_to(per, q.shape[:2]) + i * .31, T_[:, a:b + 1] * L], -1) / .45, np.clip(col * lot * (1 - dirt[..., None] * np.array([.38, .46, .55])), 0, 1), flip=(np.cross(q[1, 0] - q[0, 0], q[0, 1] - q[0, 0]) @ (q[0, 5] - q[0].mean(0))) < 0)
        e = P[:, a] + (np.array([0, 1, 0]) * np.cos(A[:, a])[..., None] + Z3 * np.sin(A[:, a])[..., None]) * .006; n = 38; j = np.linspace(1, 88, n); E = np.stack([np.interp(j, np.arange(90), e[:, d]) for d in range(3)], 1); tn = norm(np.cross([1.0, 0, 0], np.stack([0 * j, np.interp(j, np.arange(90), np.cos(A[:, a])), np.interp(j, np.arange(90), np.sin(A[:, a]))], 1)))
        H.bars(k, HEMP, E - tn * .013 + rng.normal(0, .002, (n, 3)), E + tn * .013 + rng.normal(0, .002, (n, 3)) + [.006, 0, 0], .0022, 5, col=np.array([.35, .28, .20]), segs=3, sag=np.full(n, -.004))
    ends = skin(np.full(40, 1.0), np.linspace(0, 6.2832, 40)); c = ends.mean(0) + [.018, 0, 0]; rr = np.linspace(0, 1, 6)[:, None, None]; st.sheet(k, "HB_Sail", c + (ends[None] - c) * rr, ((ends[None] - c) * rr)[..., 1:] / .45, col * .72, out=(1, 0, 0))
    jw, ju, jd = (lambda t: wd(t) * .86), (lambda t: 0 * t + .018), (lambda t: np.interp(t, [.17, .30, .55, .85, 1], [.05, .10, .085, .062, .030])); tj = np.linspace(.17, .97, 58); T2, A2 = np.meshgrid(tj, np.linspace(0, 6.2832, 73), indexing="ij"); J = skin(T2, A2, jw, ju, jd, sag=.02, base=-.095); J[..., 2] -= np.clip(T2 - .24, 0, 1) * L * .215; J[:, -1] = J[:, 0]
    st.sheet(k, "HB_Sail", J, np.stack([A2 * .16, T2 * L], -1) / .45, np.clip(np.array([.52, .43, .32]) * (1 - .3 * np.clip(NZ(J * 4, 1.0, 3), 0, 1))[..., None], 0, 1), out=J - J.mean(1, keepdims=True))
    for e, sg in ((J[0], -1), (J[-1], 1)):
        c = e.mean(0); st.sheet(k, "HB_Sail", c + (e[None] - c) * rr, ((e[None] - c) * rr)[..., 1:] / .45, .45, out=(sg, 0, 0))
    for s in (-1, 1):                                                            # pegs for teeth; hoops show through where the cloth is worn: their ends stand out at the neck
        for t in np.linspace(.60, .96, 6):
            p = np.array([t * L, s * wd(t) * .78, drop(t) - bot(t) * .72]); H.rod(k, [p + [0, 0, .03], p + [.004, s * .006, -.02], p + [.010, s * .004, -.058 - .015 * rng.random()]], .0075, rng, mat="HB_PlankWorn", col=.95, taper=[1, 1, .35], sides=7)
        t = .47; a = np.linspace(0, 6.2832, 31); R_, A3 = np.meshgrid(np.linspace(0, 1, 7), a, indexing="ij"); rag = 1 + .10 * NZ(np.stack([np.cos(A3) * 2 + s * 5, np.sin(A3) * 2, 0 * A3], -1), 1.0, 2); tt = t + np.cos(A3) * R_ * rag * .072; th = np.pi / 2 - s * (.92 + np.sin(A3) * R_ * rag * .30); Q = skin(tt, th, off=.007)
        st.sheet(k, "TarredLeather", Q, np.stack([np.cos(A3) * R_ * .15, np.sin(A3) * R_ * .15], -1), .42, out=(0, s, .4)); Q2 = skin(t + np.cos(A3) * R_ * .030, np.pi / 2 - s * (.92 + np.sin(A3) * R_ * .125), off=0.0125 + .010 * (1 - R_ ** 2)); st.sheet(k, "HB_TarPool", Q2, np.stack([np.cos(A3) * R_ * .05, np.sin(A3) * R_ * .05], -1), 1.0, out=(0, s, .4))
        E = skin(tt[-1, ::2], th[-1, ::2], off=.009); E0 = skin(t + (tt[-1, ::2] - t) * .80, np.pi / 2 - s * .92 + (th[-1, ::2] - np.pi / 2 + s * .92) * .80, off=.011); H.bars(k, HEMP, E0, E + (E - E0) * .4, .0020, 4, col=np.array([.70, .60, .46]))
        b = skin(.20, np.pi / 2 - s * .55); H.rod(k, [b - [0, s * .02, .05], b + [-.03, s * .035, .10], b + [-.15, s * .085, .25], b + [-.33, s * .105, .33], b + [-.47, s * .07, .345]], .017, rng, mat=HZ, col=.75, taper=[1.1, 1, .85, .6, .32], sides=9); H.seizing(k, b + [-.012, s * .010, .03], norm(np.array([-.1, s * .1, 1.0])), .019, .04, .006, rng, tail=False)
        E = skin(np.linspace(.03, .97, 24), np.full(24, np.pi / 2 - s * np.pi / 2)); 
    e = skin(np.zeros(60), np.linspace(0, 6.2832, 60)); c = e.mean(0); fr = np.linspace(0, 1, 5)[:, None]; a = np.linspace(0, 6.2832, 60)       # the cloth's skirt, gathered over the straw neck and corded
    Rf = np.stack([(np.array([-.02 - .16 * f, 0, 0]) + (e - c) * (1 - .30 * np.exp(-((f - .35) / .25) ** 2) + .16 * f) * (1 + .07 * np.sin(a * 17) * f)[:, None] + c * [1, 1, 1]) for f in fr[:, 0]]); H.shell(k, "HB_Sail", Rf, .003, np.stack([np.broadcast_to(a * .2, Rf.shape[:2]), np.repeat(fr * .18, 60, 1)], -1) / .45, col * .72); H.seizing(k, c - [.075, 0, 0], (1, 0, 0), W * .235, .035, .011, rng, el=1.05)
    M, p = at; g.join(k.moved(M, p))


def fray(g, rng, e, d, L, col, per=260, mat="HB_Sail"):
    """threads worked loose along an edge e (n, 3)"""
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(e, axis=0), axis=1))]); n = max(3, int(s[-1] * per)); i = rng.random(n) * s[-1]; a = np.stack([np.interp(i, s, e[:, j]) for j in range(3)], 1); l = L * rng.beta(1.3, 3, n)[:, None] + .004
    H.bars(g, mat, a, a + norm(norm(np.asarray(d, float)) + rng.normal(0, .35, (n, 3))) * l, .0008, 3, col=np.clip(np.asarray(col, float) * rng.uniform(.7, 1.1, (n, 1)), 0, 1), segs=3, sag=l[:, 0] * .25)


def panels(g, rng, Q, n, cols, tears=2, lap=.016, mat="HB_Sail"):
    """A settled sheet Q (u, v, 3) cut into n cloths along u, lapped and sewn, each its own dye lot and weather; ragged along the far edge, torn here and there."""
    from scipy.interpolate import RectBivariateSpline
    a, b = Q.shape[:2]; F = [RectBivariateSpline(np.linspace(0, 1, a), np.linspace(0, 1, b), Q[..., k]) for k in range(3)]; Lu = np.linalg.norm(np.diff(Q[:, b // 2], axis=0), axis=1).sum(); at = lambda u, v: np.stack([f.ev(np.clip(u, 0, 1), np.clip(v, 0, 1)) for f in F], -1)  # noqa: E731
    s0 = rng.random() * 60; torn = set(rng.choice(np.arange(1, n), tears, replace=False).tolist()); cut = np.linspace(0, 1, n + 1) + np.r_[0, rng.normal(0, .010, n - 1), 0]; o = np.cross(at(.5, .51) - at(.5, .5), at(.51, .5) - at(.5, .5)); sg = np.sign(o[2])
    for k in range(n):
        u0, u1 = cut[k] - (lap / Lu if k else 0), cut[k + 1]; w = (u1 - u0) * Lu; nu = max(12, int(w / .022)); U, V0 = np.meshgrid(np.linspace(u0, u1, nu), np.linspace(0, 1, 96), indexing="ij"); Lv = np.linalg.norm(np.diff(at(np.full(60, (u0 + u1) / 2), np.linspace(0, 1, 60)), axis=0), axis=1).sum()
        end = 1 - (.012 + .030 * np.abs(NZ(np.stack([U[:, 0] * 30, 0 * U[:, 0] + s0, 0 * U[:, 0]], -1), 1.0, 3))) * (1 + 2.2 * (k in torn)); V = V0 * end[:, None]; P = at(U, V); hh = np.minimum(U - u0, u1 - U) * Lu
        e = 3e-3; Nn = norm(np.cross(at(U, V + e) - at(U, V - e), at(U + e, V) - at(U - e, V))) * sg; P = P + Nn * ((k % 2) * .0045 + .010 * np.exp(-(hh / .03) ** 2) * NZ(np.stack([V * Lv * 7, 0 * V + k * 3.3, 0 * V], -1), 1.0, 2) + .006 * NZ(P * 6, 1.0, 2))[..., None]
        q = P * [1, 1, .5] + s0; c = np.asarray(cols[k % len(cols)], float) * rng.uniform(.84, 1.10) * np.ones(P.shape); run = np.clip(NZ(np.stack([U * Lu * 6, V * 1.1, 0 * U + k], -1), 1.0, 3) + .15, 0, 1); dirt = np.clip(.30 + .8 * NZ(q * 1.2, 1.0, 3), 0, 1); c = c * (1 - (.30 * run + .30 * dirt + .25 * smooth(V, .8, 1))[..., None] * np.array([.8, .95, 1.1])); c = c * (1 - .28 * np.exp(-((hh - .012) / .006) ** 2))[..., None]
        T = Geo(); H.shell(T, mat, P, .0032, np.stack([(U - u0) * Lu + k * .41, V * Lv + k * 1.3], -1) / st.tile(mat), np.clip(c, .02, 1), flip=(np.cross(P[1, 0] - P[0, 0], P[0, 1] - P[0, 0]) @ Nn[0, 0]) < 0)
        if k in torn:                                                           # a hole with its threads
            cu, cv, ru, rv = rng.uniform(.35, .65), rng.uniform(.35, .8), rng.uniform(.03, .05), rng.uniform(.05, .13); cen = at(u0 + cu * (u1 - u0), cv); ps = T.p[mat]
            for i, v in enumerate(ps[:2]):
                C_ = np.asarray(v[0], float)[v[4]].mean(1) - cen; r = np.hypot(np.linalg.norm(C_[:, [1]], axis=1) / ru, np.linalg.norm(C_[:, [0, 2]], axis=1) / rv) + .55 * NZ(C_ * 40 + s0, 1.0, 2); kp = r > 1; ps[i] = (*v[:4], v[4][kp], *v[5:])
            for _ in range(46):
                th = rng.random() * 6.283; d = np.array([np.sin(th) * rv, np.cos(th) * ru, 0]); e_ = cen + d * rng.uniform(.95, 1.35); H.bars(T, mat, e_[None], (cen + d * rng.uniform(-.2, .7) - [0, 0, rng.uniform(0, .03)])[None], .0008, 3, col=np.clip(c.mean((0, 1)) * 1.1, 0, 1), segs=3, sag=np.array([.01]), seed=int(rng.integers(1e6)))
        g.join(T); fray(g, rng, P[:, -1], P[nu // 2, -1] - P[nu // 2, -6] - [0, 0, .02], .11 if k in torn else .05, c.mean((0, 1)), per=170, mat=mat)
        if k:                                                                   # sewn, both edges of the lap
            t = np.arange(.01, .97, .030 / Lv); A = at(np.full(len(t), cut[k] - lap * .5 / Lu), t); d = norm(at(np.full(len(t), cut[k]), t) - A); N_ = norm(np.cross(at(np.full(len(t), cut[k]), t + .004) - at(np.full(len(t), cut[k]), t - .004), d)); N_ = N_ * np.sign((N_ * (Z3 * 1.0)).sum(1, keepdims=True) + 1e-9)
            for f in (1, -1):
                B0 = A + N_ * f * (.0095 if f > 0 else .006); H.bars(g, HEMP, B0 - d * .010 + rng.normal(0, .0012, A.shape), B0 + d * .010 + norm(np.gradient(A, axis=0)) * .008, .0016, 4, col=np.array([.62, .54, .42]))


def gathered(g, rng, C0, H_, R0, n=150, bar=.050, r=.0011, kind="bark", top=.012, layers=4, flat=(.8, 1.25), sink=.017):
    """A net held at one point: every twine of the mesh runs from the fist to the hem, meeting its neighbours at each knot, closed up above, falling open in soft pleats below. Foot line and stones follow the hem."""
    import nets as N
    mat, col = N.twine(kind); col = np.asarray(col, float); s0 = rng.random() * 50; m = int(H_ / bar) * 5 + 1; v = np.linspace(0, 1, m); C0 = np.asarray(C0, float)

    def at(a, v_):
        w = a / 6.2832; ly = w % layers; q = np.stack([np.cos(a) * 1.1 + 3 * np.floor(ly), np.sin(a) * 1.1 + s0, v_ * 1.4], -1); pl = np.sin(a * 4.3 + 1.6 * NZ(q, 1.0, 2) + v_ * .8) + .45 * np.sin(a * 9.7 + 2)
        rr = top * (.55 + .16 * ly) + R0 * v_ ** 1.35 * (.50 + .16 * ly) * (1 + .34 * pl * smooth(v_, .05, .6)) + .010 * NZ(q * 2.2, 1.0, 2) * v_; tw = a + .45 * v_ + .25 * NZ(q * .7 + 9, 1.0, 1)
        z = -v_ * H_ * (1 + .05 * np.sin(a * 2.1) + .05 * NZ(q * 1.3 + 4, 1.0, 1)); return C0 + np.stack([np.cos(tw) * rr * flat[0] + .03 * v_ ** 2, np.sin(tw) * rr * flat[1], z], -1)
    k = np.arange(n); half = 6.2832 * layers / n * .5; tri = np.arcsin(np.sin(np.pi * v * H_ / bar + np.pi / 2) * .97) / np.arcsin(.97)
    A = (k * 2 * half)[:, None] + half * np.where(k % 2, 1, -1)[:, None] * tri[None]; P = at(A, np.broadcast_to(v, A.shape)); H.strands(g, mat, P, r, 4, np.clip(col * rng.uniform(.7, 1.25, (n, 1)), 0, 1))
    kn = P[:, ::5].reshape(-1, 3); H.knots(g, mat, kn, r * 2.1, rng, col * .9)
    a = np.linspace(0, 6.2832 * layers, 420); F = at(a, np.ones_like(a)); H.laid(g, F, .0065, HEMP, rng, (.42, .33, .24), sides=6, per=.7)
    for i in np.linspace(6, 410, 11 * layers // 2).astype(int):
        p = F[i] - [0, 0, .004]; H.strands(g, HEMP, np.stack([p + [0, 0, .008], p - [0, 0, .006], p - [0, 0, .014]])[None], .0022, 5, np.array([.42, .33, .24])); N.sinker(g, p - [0, 0, .010 + sink * .62], rng, sink)
    return F


def ring_stone(g, rng, r=.06, h=.032, mat="HB_Soapstone"):
    """A net ring of soapstone: a pecked beach cobble with an hourglass hole bored off the middle, worn flat below, chipped, grooved by its cord."""
    k = Geo(); n, m = 72, 49; th, ph = np.meshgrid(np.linspace(0, 2 * np.pi, n), np.linspace(0, 2 * np.pi, m), indexing="ij"); s0 = rng.random() * 90; off = rng.uniform(.04, .16) * r; oa = rng.random() * 6.28; hole = r * rng.uniform(.20, .27); q = np.stack([np.cos(th) * 1.2 + s0, np.sin(th) * 1.2, 0 * th], -1)
    out = r * (1 + .10 * np.cos(2 * (th - oa)) * rng.uniform(.4, 1.3) + .09 * NZ(q, 1.0, 2)); c, s = np.cos(ph), np.sin(ph); e = .62; cx = np.sign(c) * np.abs(c) ** e; sz = np.sign(s) * np.abs(s) ** e
    dc = np.stack([np.cos(oa) * off, np.sin(oa) * off], -1); inn = hole * (1 + .55 * np.abs(sz) ** 2.5); mid, half = (out + inn) / 2, (out - inn) / 2; rr = mid + half * cx; f = (rr - inn) / (out - inn + 1e-9)
    P = np.stack([np.cos(th) * rr + dc[0] * (1 - f), np.sin(th) * rr + dc[1] * (1 - f), sz * h / 2 * (1 + .22 * NZ(q * .8 + 7, 1.0, 1))], -1); q3 = P * 26 + s0; chip = smooth(NZ(q3 * [1, 1, 1.4], 1.0, 2), .28, .5) * smooth(f, .55, .95)
    n_ = norm(np.stack([np.cos(th) * cx, np.sin(th) * cx, sz], -1)); g1 = np.exp(-((np.angle(np.exp(1j * (th - oa)))) * r / .0045) ** 2) * (f > .3); P = P + n_ * (.0016 * NZ(q3 * 1.5, 1.0, 3) + .0006 * NZ(q3 * 6, 1.0, 2) - .0050 * chip - .0030 * g1)[..., None]; P[..., 2] = np.maximum(P[..., 2], -h * .44); P[-1] = P[0]; P[:, -1] = P[:, 0]; P[..., 2] += h * .44
    c_ = np.clip(rng.uniform(.60, .95) * (1 + .16 * NZ(q3 * .6, 1.0, 3) + .22 * chip - .35 * smooth(f, .25, .0) - .30 * g1), .05, 1)[..., None] * np.array([1, .97, .92]); st.sheet(k, mat, P, np.stack([P[..., 0] + P[..., 2] * .7, P[..., 1] + P[..., 2] * .7], -1) / st.tile(mat) + rng.random(2), c_, out=n_); return k

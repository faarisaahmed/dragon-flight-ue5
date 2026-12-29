"""Step 3: everything that is not cut cloth: belts, buckles, knives, coils, horn, sinkers, floats, shoes, leg wraps, rope-guard
sleeves, iron caps, brooches, laces. Built in the bind pose over the draped garments. Every piece is one or more grids with
metre UVs, so the materials sit at true scale.
"""
import numpy as np
from scipy.spatial import ConvexHull, cKDTree

from body import lbs, vnormals

TAU = 2 * np.pi


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def grid(X, cu=False, cv=False, uvscale=(1, 1), curved_v=False):
    """X (nu, nv, 3): u runs along axis 0. Returns x, F, uv per corner (metres). Normal = du x dv."""
    nu, nv = X.shape[:2]
    iu, iv = np.arange(nu if cu else nu - 1), np.arange(nv if cv else nv - 1)
    idx = np.arange(nu * nv).reshape(nu, nv)
    a = idx[np.ix_(iu, iv)]; b = idx[np.ix_((iu + 1) % nu, iv)]
    c = idx[np.ix_((iu + 1) % nu, (iv + 1) % nv)]; d = idx[np.ix_(iu, (iv + 1) % nv)]
    Xu = np.concatenate([X, X[:1]]) if cu else X
    Xv = np.concatenate([X, X[:, :1]], 1) if cv else X
    du = np.linalg.norm(np.diff(Xu, axis=0), axis=2)
    dv = np.linalg.norm(np.diff(Xv, axis=1), axis=2)
    U = np.r_[0, np.cumsum(du.mean(1))]
    if curved_v:
        V = np.concatenate([np.zeros((nu, 1)), np.cumsum(dv, 1)], 1)
        V = np.concatenate([V, V[:1]]) if cu else V
    else:
        V = np.tile(np.r_[0, np.cumsum(dv.mean(0))], (len(U), 1))
    UU = np.stack([np.tile(U[:, None], (1, V.shape[1])), V], 2) * np.asarray(uvscale)
    I, J = np.meshgrid(iu, iv, indexing="ij")
    ua, ub, uc, ud = UU[I, J], UU[I + 1, J], UU[I + 1, J + 1], UU[I, J + 1]
    r = lambda q: q.reshape(-1)
    a, b, c, d = map(r, (a, b, c, d))
    F = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    s = lambda q: q.reshape(-1, 2)
    uv = np.concatenate([np.stack([s(ua), s(ub), s(uc)], 1), np.stack([s(ua), s(uc), s(ud)], 1)])
    x = X.reshape(-1, 3)
    ar = np.linalg.norm(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]), axis=1)
    k = ar > 1e-11
    return x, F[k], uv[k]


def frames(P, up=None, closed=False):
    """Tangent, side, normal along a path (parallel transport, or towards `up`)."""
    T = unit(np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else unit(np.gradient(P, axis=0))
    if up is not None:
        U = np.asarray(up, float)
        U = np.tile(U, (len(P), 1)) if U.ndim == 1 else U
        N = unit(U - T * (U * T).sum(1, keepdims=True))
    else:
        N = np.zeros_like(P)
        n = np.cross(T[0], [0, 0, 1.0])
        if np.linalg.norm(n) < 1e-3:
            n = np.cross(T[0], [1.0, 0, 0])
        N[0] = unit(n)
        for i in range(1, len(P)):
            n = N[i - 1] - T[i] * (N[i - 1] @ T[i])
            N[i] = unit(n)
    return T, np.cross(T, N), N


def tube(P, r, sides=8, closed=False, up=None, caps=False, twist=0.0, squash=1.0):
    P = np.asarray(P, float)
    T, B, N = frames(P, up, closed)
    r = np.broadcast_to(np.asarray(r, float), (len(P),))
    if caps and not closed:   # round the ends off
        P = np.concatenate([[P[0] - T[0] * r[0] * 0.55], P, [P[-1] + T[-1] * r[-1] * 0.55]])
        T, B, N = (np.concatenate([q[:1], q, q[-1:]]) for q in (T, B, N))
        r = np.r_[r[0] * 0.25, r, r[-1] * 0.25]
    a = np.linspace(0, TAU, sides, endpoint=False) + twist
    X = P[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * N[:, None] * squash + np.sin(a)[None, :, None] * B[:, None])
    return grid(X[:, ::-1] * 1.0, cu=closed, cv=True)


def strap(P, N, w, t, closed=False, edge=0.0012, wob=None):
    """Flat strap: path P, outward normals N, width w, thickness t, rounded edges. Outer face and edges only."""
    P, N = np.asarray(P, float), unit(N)
    T = unit(np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else unit(np.gradient(P, axis=0))
    B = unit(np.cross(N, T))
    w = np.broadcast_to(np.asarray(w, float), (len(P),))[:, None]
    prof = [(-0.5, 0.0), (-0.5, 0.6), (-0.46, 1.0), (-0.17, 1.06), (0.17, 1.06), (0.46, 1.0), (0.5, 0.6), (0.5, 0.0)]
    X = np.stack([P + B * w * a + N * t * b for a, b in prof], 1)
    x, F, uv = grid(X, cu=closed)
    c = (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) * np.repeat(N, len(prof), 0)[F[:, 0]]).sum()
    return (x, F, uv) if c > 0 else (x, F[:, ::-1], uv[:, ::-1])


def lathe(c, axis, prof, sides=16, up=None, squash=(1, 1), bend=0.0):
    """prof: (radius, distance along the axis). squash scales the two cross directions."""
    axis = unit(axis)
    up = np.array([0.0, 1, 0]) if up is None else np.asarray(up, float)
    n = up - axis * (up @ axis)
    if np.linalg.norm(n) < 1e-3:
        n = np.cross(axis, [1.0, 0, 0])
    n = unit(n)
    b = np.cross(axis, n)
    a = np.linspace(0, TAU, sides, endpoint=False)
    prof = np.asarray(prof, float)
    X = np.asarray(c) + prof[:, 1][:, None, None] * axis + prof[:, 0][:, None, None] * (np.cos(a)[None, :, None] * n * squash[0] + np.sin(a)[None, :, None] * b * squash[1])
    X = X + (bend * prof[:, 1] ** 2)[:, None, None] * n
    x, F, uv = grid(X, cv=True)
    m = x[F].mean(1) - (np.asarray(c) + axis * ((x[F].mean(1) - c) @ axis)[:, None])
    s = (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) * m).sum()
    return (x, F, uv) if s > 0 else (x, F[:, ::-1], uv[:, ::-1])


def merge(parts):
    x, F, uv, o = [], [], [], 0
    for a, b, c in parts:
        x.append(a); F.append(b + o); uv.append(c); o += len(a)
    return np.vstack(x), np.vstack(F), np.concatenate(uv)


def smooth_path(P, n, it=0, closed=False):
    from pattern import resample
    P = np.asarray(P, float)
    Q = resample(np.vstack([P, P[:1]]) if closed else P, n)
    Q = Q[:-1] if closed else Q
    for _ in range(it):
        A = 0.5 * Q + 0.25 * (np.roll(Q, 1, 0) + np.roll(Q, -1, 0))
        if not closed:
            A[0], A[-1] = Q[0], Q[-1]
        Q = A
    return Q


def spline(P, n):
    from scipy.interpolate import CubicSpline
    P = np.asarray(P, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    return CubicSpline(s, P)(np.linspace(0, s[-1], n))


def polar(q, n, c=None, hull=True):
    """Polar radius of a 2D cloud's convex hull round c; angle 0 = front (-y), growing towards +x."""
    h = q[ConvexHull(q).vertices]
    c = 0.5 * (h.min(0) + h.max(0)) if c is None else np.asarray(c)
    a = np.linspace(0, TAU, n, endpoint=False)
    u = np.stack([np.sin(a), -np.cos(a)], 1)
    p, d = h - c, np.roll(h, -1, 0) - h
    R = np.zeros(n)
    for i in range(n):
        den = u[i, 0] * d[:, 1] - u[i, 1] * d[:, 0]
        den = np.where(np.abs(den) < 1e-12, 1e-12, den)
        t = (p[:, 0] * d[:, 1] - p[:, 1] * d[:, 0]) / den
        s = (p[:, 0] * u[i, 1] - p[:, 1] * u[i, 0]) / den
        ok = (t > 0) & (s >= -1e-6) & (s <= 1 + 1e-6)
        R[i] = t[ok].max() if ok.any() else np.linalg.norm(p, axis=1).max()
    return c, R, u


class Kit:
    """Collects the hard parts of one person."""

    def __init__(self, dresser, drape):
        self.D, self.B, self.L = dresser, dresser.B, dresser.B.L
        self.g = drape                      # name -> dict(bind, F, W, ...)
        self.parts = []
        self.rng = np.random.default_rng(abs(hash(self.B.id)) % 2 ** 31 if False else sum(map(ord, self.B.id)))
        # the body as a dense cloud (its own vertices sit too far apart to slice): 7 points per triangle, the vertices first
        t, bc = self.B.tri, np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4], [3, 3, 0], [0, 3, 3], [3, 0, 3]], float)
        bc /= bc.sum(1, keepdims=True)
        mix = lambda q: np.concatenate([q] + [np.einsum("k,nkd->nd", b, q[t]) for b in bc])
        self.co, self.cw = mix(self.B.co), mix(self.B.W)
        self.dom = self.cw.argmax(1)
        self.arm = self.D.is_arm[self.dom]

    # ---- surfaces to sit on
    def cloud(self, names=None, arms=False, body=True):
        P = [self.co[self.arm <= arms]] if body else []
        for n, g in self.g.items():
            if names is None or n in names:
                d = self.D.is_arm[g["W"].argmax(1)]
                P.append(g["bind"][d <= arms])
        return np.vstack(P)

    def surf(self, names=None):
        """(points, normals, weights) of the garments (outer layers), for sticking things on."""
        P, N, W = [], [], []
        for n, g in self.g.items():
            if names is None or n in names:
                P.append(g["bind"]); N.append(vnormals(g["bind"], g["F"])); W.append(g["W"])
        return np.vstack(P), np.vstack(N), np.vstack(W)

    def add(self, name, geo, mat, W=None, rigid=False, follow=None, col=None, **kw):
        x, F, uv = geo
        if W is None:
            if follow is None:
                P, _N, Wp = self.surf()
            elif isinstance(follow, str) and follow == "body":
                P, Wp = self.co, self.cw
            else:
                P, _N, Wp = self.surf(follow)
            d, i = cKDTree(P).query(x, k=8)
            w = 1 / (d + 0.003) ** 2
            w /= w.sum(1, keepdims=True)
            W = np.einsum("nk,nkb->nb", w, Wp[i])
        if rigid:
            W = np.tile(W.mean(0), (len(x), 1))
        W = self.D.top4(W)
        self.parts.append(dict(name=name, x=x, F=F, uv=uv, mat=mat, W=W, col=col, **kw))

    def bone(self, name, n):
        W = np.zeros((n, len(self.B.bones)))
        W[:, self.B.bi[name]] = 1
        return W

    # ---- belt
    def belt(self, z, w=0.036, t=0.0036, mat="belt", buckle_at=0.10, tail=0.17, slope=0.0, buckle="iron", names=None):
        P = self.cloud(names)
        P = P[(np.abs(P[:, 2] - z) < w * 0.42) & (np.abs(P[:, 0]) < 0.26)]
        n = 120
        c, R, u = polar(P[:, :2], n)
        f = np.fft.fft(R)
        f[np.abs(np.fft.fftfreq(n, 1 / n)) > 14] = 0
        R = np.maximum(np.real(np.fft.ifft(f)), R - 0.002) + 0.0015
        a = np.linspace(0, TAU, n, endpoint=False)
        zz = z + 0.004 * np.sin(a + 0.8) - 0.006 * np.cos(a) + 0.0008 * np.sin(5 * a + 1)
        path = np.column_stack([c + u * R[:, None], zz])
        N = np.column_stack([u, np.zeros(n)])
        N = unit(np.cross(unit(np.roll(path, -1, 0) - np.roll(path, 1, 0)), [0, 0, 1.0]))
        N *= np.sign((N[:, :2] * u).sum(1))[:, None]
        self.add("belt", strap(path, N, w, t, closed=True), mat)
        self.ring = (c, R + t, u, zz)
        self.belt_w = w
        self.belt_t = t
        # buckle: a forged ring with a flat, a tongue, and the strap's end hanging from it
        k = int(buckle_at / TAU * n * (TAU / R.mean()) * R.mean()) if False else int(round((buckle_at / R.mean()) / TAU * n)) % n
        p, nn = path[k] + N[k] * (t + 0.0025), N[k]
        s = unit(np.cross([0, 0, 1.0], nn))
        up = np.array([0, 0, 1.0])
        th = np.linspace(0, TAU, 28, endpoint=False)
        bw, bh = 0.017, w / 2 + 0.006
        ring = p + s * (np.sign(np.cos(th)) * np.abs(np.cos(th)) ** 0.75 * bw)[:, None] + up * (np.sign(np.sin(th)) * np.abs(np.sin(th)) ** 0.75 * bh)[:, None]
        rr = 0.0024 + 0.0006 * np.abs(np.sin(th))
        self.add("buckle", tube(ring, rr, 8, closed=True), buckle, rigid=True)
        ton = spline([p - s * bw, p + nn * 0.0035, p + s * (bw + 0.003) + nn * 0.001], 7)
        self.add("tongue", tube(ton, np.linspace(0.0022, 0.0013, 7), 6, caps=True), buckle, rigid=True)
        if tail:
            k5 = (k + 5) % n                                      # drawn up behind the belt, over its top edge, and let fall in front of it
            q0, nn = path[k5], N[k5]
            s = unit(np.cross([0, 0, 1.0], nn))
            S = self.surf([n_ for n_ in self.g if n_ in ("coat", "tunic", "kirtle", "jerkin", "mail", "apron")])
            tr = cKDTree(S[0])
            pts = [q0 + nn * t * 0.3 + up * (w / 2 - 0.006), q0 + nn * t * 0.35 + up * (w / 2 + 0.002), q0 + nn * (t + 0.0005) + up * (w / 2 + 0.0055), q0 + nn * (2 * t + 0.0018) + up * (w / 2 - 0.001),
                   q0 + nn * (2 * t + 0.0008) - up * w * 0.25, q0 + nn * (2 * t + 0.0008) - up * (w * 0.5 + 0.002)]
            off_ = 2 * t + 0.001
            for d in np.linspace(0.25, 1, 5):
                e = q0 + s * 0.008 * d - up * (w * 0.5 + tail * d)
                _, j = tr.query(e, k=12)
                _, j2 = tr.query(e, k=60)
                off = max(((S[0][j2] - e) @ nn).max() + 0.0065, off_ - 0.0035); off_ = off
                pts.append(e + nn * max(off, -0.002))
            pt = spline(pts, 30)
            tw = np.full(30, w * 0.92); tw[-1] = w * 0.45; tw[-2] = w * 0.8
            tt_ = unit(np.gradient(pt, axis=0)); n_t = np.cross(tt_, s); n_t *= np.sign(n_t[-1] @ nn)
            self.add("belt_tail", strap(pt, unit(n_t), tw, t), mat, follow=[n_ for n_ in self.g if n_ in ("coat", "tunic", "kirtle", "jerkin", "mail", "apron")])

    def at_belt(self, deg, out=0.0, dz=0.0):
        """Point on the belt; deg 0 = front, 90 = the wearer's left. Returns point, outward, sideways."""
        c, R, u, zz = self.ring
        n = len(R)
        k = int(round((deg % 360) / 360 * n)) % n
        o = np.r_[u[k], 0]
        return np.r_[c + u[k] * (R[k] + out), zz[k] + dz], o, np.cross([0, 0, 1.0], o)

    def clear(self, p, o, dz_span, rad, names=("coat", "tunic", "kirtle", "jerkin", "mail", "apron")):
        """How far outward from p a hanging thing of radius rad must sit to clear the cloth below."""
        S = self.surf([n for n in self.g if n in names])[0]
        s = np.cross([0, 0, 1.0], o)
        m = (np.abs((S - p) @ s) < rad + 0.012) & (S[:, 2] < p[2] + 0.01) & (S[:, 2] > p[2] - dz_span) & ((S - p) @ o > -0.12)
        return max(0.0, float(np.percentile((S[m] - p) @ o, 97)) if m.any() else 0.0)

    def hang_W(self, p):
        S = self.surf([n for n in self.g if n in ("coat", "tunic", "kirtle", "jerkin", "mail")])
        _, j = cKDTree(S[0]).query(p, k=16)
        return S[2][j].mean(0)

    def hang(self, parts, p, drop=0.10):
        """Parts [(name, geo, mat, col)] all move as one with the cloth just under the belt."""
        w = self.hang_W(p - [0, 0, drop])
        for nm, geo, mat, *c in parts:
            self.add(nm, geo, mat, W=np.tile(w, (len(geo[0]), 1)), col=c[0] if c else None)

    def knife(self, deg=-62, L=0.215):
        p, o, s = self.at_belt(deg, 0.004)
        ln = L * 1.05
        off = self.clear(p, o, ln, 0.016)
        ax = unit(np.array([0, 0, -1.0]) + s * 0.12 + o * 0.03)
        c = p + o * (off + 0.012) - np.array([0, 0, self.belt_w * 0.5 + 0.006])
        sh = [(0.0135, 0.0), (0.0165, 0.004), (0.016, 0.02), (0.0155, 0.05), (0.0145, 0.09), (0.012, 0.125), (0.0085, 0.145), (0.005, 0.153), (0.0, 0.156)]
        parts = [("sheath", lathe(c, ax, sh, 18, up=o, squash=(0.52, 1.0)), "leather", (0.17, 0.10, 0.06)),
                 ("chape", lathe(c, ax, [(0.0092, 0.137), (0.0098, 0.139), (0.0062, 0.153), (0.0036, 0.158), (0.0, 0.1595)], 14, up=o, squash=(0.58, 1.0)), "bronze"),
                 ("sheath_mouth", lathe(c, ax, [(0.0150, -0.001), (0.0178, 0.0), (0.0182, 0.004), (0.0178, 0.012), (0.0165, 0.013)], 18, up=o, squash=(0.56, 1.0)), "bronze"),
                 ("knife_handle", lathe(c - ax * 0.092, ax, [(0.0, -0.002), (0.0085, 0.0), (0.0112, 0.004), (0.0104, 0.03), (0.0092, 0.055), (0.0100, 0.08), (0.0108, 0.095)], 14, up=o, squash=(0.72, 1.0)), "wood", (0.30, 0.19, 0.11)),
                 ("knife_bolster", lathe(c - ax * 0.012, ax, [(0.0100, 0.0), (0.0118, 0.001), (0.0118, 0.007), (0.0100, 0.008)], 14, up=o, squash=(0.74, 1.0)), "bronze")]
        for e in (-0.012, 0.014):
            q = c + ax * 0.012 + s * e
            loop = spline([q + o * 0.007, q + np.array([0, 0, 0.022]) + o * 0.006, p + s * e + [0, 0, self.belt_w * 0.55] + o * 0.003, p + s * e * 1.1 + [0, 0, self.belt_w * 0.5] - o * 0.006], 12)
            parts.append((f"knife_thong{e > 0:d}", tube(loop, 0.0021, 6, caps=True), "thong"))
        self.hang(parts, p, 0.08)

    def cord_coil(self, deg, r=0.05, n=4, cord=0.0036, mat="cord", tail=0.0, knots=False, name="coil", depth=0.011, col=None, ell=1.35):
        """A hank of line hung from the belt: loops that differ a little, whipped together at the top."""
        p, o, s = self.at_belt(deg, 0.002)
        drop = 2 * r * ell + 0.04
        off = self.clear(p, o, drop, r) + depth * 0.6 + cord
        up = np.array([0, 0, 1.0])
        top = p + o * off - up * (self.belt_w * 0.5 + 0.014)
        rng = self.rng
        parts, P = [], []
        m = 30
        for i in range(n):
            a = np.linspace(0, TAU, m, endpoint=False)
            rr = r * (1 + rng.normal(0, 0.06))
            e = ell * (1 + rng.normal(0, 0.05))
            q = top + s * (np.sin(a) * rr * (1 - 0.55 * np.cos(a / 2) ** 8 * 1.0))[:, None] - up * ((1 - np.cos(a)) * rr * e)[:, None]
            lay = (i - (n - 1) / 2) / max(n - 1, 1) * depth
            q = q + o * (lay + 0.0025 * np.sin(a * 2 + rng.uniform(0, 6)))[:, None] * np.where(np.cos(a) > 0.85, 0.35, 1)[:, None] + s * (0.003 * np.sin(a * 3 + rng.uniform(0, 6)))[:, None]
            parts.append((f"{name}{i}", tube(q, cord, 7, closed=True), mat, col))
        for i in range(4):   # whipping
            a = np.linspace(0, TAU, 14, endpoint=False)
            q = top - up * (0.004 + i * cord * 1.8) + s * (np.cos(a) * (cord * 1.6 + 0.004))[:, None] + o * (np.sin(a) * (depth * 0.4 + cord))[:, None]
            parts.append((f"{name}_w{i}", tube(q, cord * 0.85, 6, closed=True), mat, col))
        lp = spline([top + o * 0.002, top + up * 0.02 + o * 0.003, p + up * self.belt_w * 0.56 + o * 0.003, p + up * self.belt_w * 0.5 - o * 0.006], 10)
        parts.append((name + "_loop", tube(lp, cord * 0.9, 6, caps=True), mat, col))
        if tail:
            pts = [top - up * 0.01 + s * 0.006 + o * 0.006]
            for d in np.linspace(0.15, 1, 8):
                pts.append(top + s * (0.010 + 0.006 * np.sin(d * 5)) + o * (0.010 + depth * 0.5) - up * tail * d)
            q = spline(pts, 26)
            rad = np.full(26, cord * 0.95)
            if knots:
                rad[5:25:4] = cord * 2.0
            parts.append((name + "_tail", tube(q, rad, 7, caps=True), mat, col))
        self.hang(parts, p, 0.1)

    def horn(self, deg=74):
        p, o, s = self.at_belt(deg, 0.0)
        off = self.clear(p, o, 0.24, 0.03)
        up = np.array([0, 0, 1.0])
        # mouthpiece up and forward, bell down and back
        a = np.linspace(0, 1, 26)
        c = p + o * (off + 0.034) - up * 0.085
        ang = np.radians(-70 + 165 * a)
        R = 0.105
        path = c + s * (np.cos(ang) * R * -1.0)[:, None] - up * (np.sin(ang) * R * 1.0)[:, None] + o * (0.018 * np.sin(a * np.pi))[:, None]
        rad = 0.0065 + 0.0245 * a ** 1.25
        rad = rad * (1 + 0.012 * np.sin(a * 40))
        parts = [("horn", tube(path, rad, 18), "horn"), ("horn_in", tube(path[-7:] , rad[-7:] * 0.9, 18), "horn", (0.18, 0.13, 0.08))]
        x, F, uv = parts[1][1]
        parts[1] = ("horn_in", (x, F[:, ::-1], uv[:, ::-1]), "horn", (0.18, 0.13, 0.08))
        for i, w_ in ((25, 0.010), (15, 0.007), (3, 0.006)):   # bronze bands
            seg = path[max(0, i - 1):i + 1]
            d = unit(seg[1] - seg[0])
            q = np.array([path[i] - d * w_ * k for k in (0, 0.02, 0.5, 0.98, 1.0)])
            parts.append((f"horn_band{i}", tube(q, np.array([0.985, 1.05, 1.06, 1.05, 0.985]) * rad[i] + 0.0002, 18), "bronze"))
        parts.append(("horn_mouth", tube(np.array([path[0] - unit(path[1] - path[0]) * d_ for d_ in (0.014, 0.012, 0.004, 0.0)]), [0.004, 0.0088, 0.0075, 0.007], 12), "bronze"))
        for i, e in ((4, 0.016), (17, -0.02)):
            q = spline([path[i] + up * 0.004 + o * 0.003, 0.5 * (path[i] + p) + o * 0.012, p + s * e + up * (self.belt_w * 0.55) + o * 0.003, p + s * e + up * self.belt_w * 0.5 - o * 0.006], 14)
            parts.append((f"horn_strap{i}", tube(q, 0.0026, 6, caps=True), "thong"))
            th = np.linspace(0, TAU, 14, endpoint=False)
            t = unit(path[i + 1] - path[i - 1]); b1 = unit(np.cross(t, o)); b2 = np.cross(t, b1)
            parts.append((f"horn_loop{i}", tube(path[i] + (b1 * np.cos(th)[:, None] + b2 * np.sin(th)[:, None]) * (rad[i] + 0.0015), 0.0024, 6, closed=True), "thong"))
        self.hang(parts, p, 0.10)

    def spoon(self, deg=-100):
        p, o, s = self.at_belt(deg, 0.003)
        off = self.clear(p, o, 0.17, 0.02)
        ax = unit(np.array([0, 0, -1.0]) + s * -0.10)
        c = p + o * (off + 0.009) - [0, 0, self.belt_w * 0.5 + 0.012]
        t = np.linspace(0, 1, 20)
        w = np.where(t < 0.62, 0.0036 + 0.0012 * t, 0.0045 + 0.0165 * np.sin(np.clip((t - 0.62) / 0.38, 0, 1) * np.pi) ** 0.7)
        w[-1] = 0.001
        path = c + ax * (0.15 * t)[:, None] + o * (0.006 * np.sin(np.clip((t - 0.6) / 0.4, 0, 1) * np.pi))[:, None]
        sq = np.where(t < 0.62, 0.7, 0.22)
        T, Bn, N = frames(path, up=o)
        a = np.linspace(0, TAU, 12, endpoint=False)
        X = path[:, None] + (np.cos(a)[None, :, None] * N[:, None] * (w * sq)[:, None, None] + np.sin(a)[None, :, None] * Bn[:, None] * w[:, None, None])
        parts = [("spoon", grid(X[:, ::-1], cv=True), "horn")]
        lp = spline([c + ax * 0.004, c - ax * 0.012 + o * 0.002, p + [0, 0, self.belt_w * 0.55] + o * 0.003, p + [0, 0, self.belt_w * 0.5] - o * 0.006], 10)
        parts.append(("spoon_thong", tube(lp, 0.0016, 6, caps=True), "thong"))
        self.hang(parts, p, 0.08)

    def whorl(self, deg=-28):
        """Soapstone spindle whorl on its spindle, with a cop of spun wool, tucked under the belt."""
        p, o, s = self.at_belt(deg, 0.004)
        off = self.clear(p, o, 0.17, 0.02)
        ax = unit(np.array([0, 0, -1.0]) + s * 0.08 + o * 0.05)
        c = p + o * (off + 0.007) + [0, 0, 0.045]
        parts = [("spindle", lathe(c, ax, [(0.0, -0.001), (0.0022, 0.0), (0.0036, 0.06), (0.0042, 0.15), (0.0034, 0.225), (0.0, 0.228)], 8, up=o), "wood", (0.42, 0.31, 0.2)),
                 ("whorl", lathe(c, ax, [(0.0042, 0.186), (0.010, 0.1845), (0.0165, 0.188), (0.0185, 0.194), (0.0165, 0.2005), (0.010, 0.2045), (0.0042, 0.203)], 20, up=o), "stone"),
                 ("cop", lathe(c, ax, [(0.004, 0.092), (0.008, 0.10), (0.0125, 0.125), (0.0135, 0.15), (0.0105, 0.175), (0.005, 0.184)], 16, up=o), "yarn")]
        self.hang(parts, p, 0.08)

    def pouch(self, deg=128):
        p, o, s = self.at_belt(deg, 0.002)
        off = self.clear(p, o, 0.14, 0.05)
        up = np.array([0, 0, 1.0])
        nu, nv = 26, 14
        a = np.linspace(0, TAU, nu, endpoint=False)
        X = np.zeros((nu, nv, 3))
        for j, v in enumerate(np.linspace(0, 1, nv)):
            w = 0.052 * (0.72 + 0.36 * np.sin(min(1, v * 1.15) * np.pi * 0.62)) * (1 if v < 0.9 else np.sqrt(max(0, 1 - ((v - 0.9) / 0.1) ** 2)) * 0.94 + 0.02)
            d = 0.026 * (0.35 + 0.85 * np.sin(v * np.pi * 0.72)) * (1 if v < 0.9 else np.sqrt(max(0, 1 - ((v - 0.9) / 0.1) ** 2)) + 0.02)
            q = np.sign(np.cos(a)) * np.abs(np.cos(a)) ** 0.8, np.sign(np.sin(a)) * np.abs(np.sin(a)) ** 0.9
            X[:, j] = p + o * (off + 0.018) - up * (self.belt_w * 0.42 + v * 0.115) + s * (q[0] * w)[:, None] + o * (q[1] * d + 0.002 * np.sin(5 * a + j))[:, None]
        x, F, uv = grid(X[::-1], cu=True)
        parts = [("pouch", (x, F, uv), "leather", (0.24, 0.15, 0.09))]
        # flap over the belt
        t = np.linspace(0, 1, 9)
        fl = np.array([p + up * (self.belt_w * 0.5 + 0.004) - o * 0.002, p + up * (self.belt_w * 0.52) + o * (off + 0.020), p + o * (off + 0.044) - up * 0.03, p + o * (off + 0.0475) - up * 0.062, p + o * (off + 0.045) - up * 0.082])
        fp = spline(fl, 12)
        wd = np.r_[np.full(8, 0.082), 0.080, 0.070, 0.05, 0.024]
        parts.append(("pouch_flap", strap(fp, unit(np.cross(np.gradient(fp, axis=0), s) * -1.0) * np.sign((np.cross(np.gradient(fp, axis=0), s) * -1.0 @ o).sum()), wd, 0.0026), "leather", (0.22, 0.135, 0.08)))
        parts.append(("toggle", tube(np.array([p + o * (off + 0.053) - up * 0.064 + s * e for e in np.linspace(-0.012, 0.012, 5)]), [0.003, 0.0042, 0.0046, 0.0042, 0.003], 8, caps=True), "bone"))
        self.hang(parts, p, 0.08)

    # ---- legs and feet
    def leg_ring(self, side, z, n=48, off=0.004, cloud=None):
        sg = 1 if side == "l" else -1
        P = self.co[(np.sign(self.co[:, 0]) == sg) & ~self.arm]
        P = P[np.abs(P[:, 2] - z) < 0.009]
        c, R, u = polar(P[:, :2], n)
        return c, R + off, u

    def legwraps(self, z1, z0, mat="wrap", width=0.085, pitch=0.052, garter="band", bow=1.25):
        """A wool band wound up the leg, each turn lapping the one below, tied off under the knee."""
        rng = self.rng
        for sd in "lr":
            nz = 40
            zs = np.linspace(z0 - 0.03, z1 + 0.03, nz)
            C, R = [], []
            for z in zs:
                c, r, u = self.leg_ring(sd, z, 48, 0.0035)
                C.append(c); R.append(r)
            C, R = np.array(C), np.array(R)
            for _ in range(2):
                R[1:-1] = 0.5 * R[1:-1] + 0.25 * (R[2:] + R[:-2]); C[1:-1] = 0.5 * C[1:-1] + 0.25 * (C[2:] + C[:-2])

            def at(th, z, off):
                fz = np.clip((z - zs[0]) / (zs[-1] - zs[0]) * (nz - 1), 0, nz - 1.001)
                i = fz.astype(int); f = fz - i
                k = np.mod(th, TAU) / TAU * 48
                a = np.floor(k).astype(int) % 48; g = k - np.floor(k)
                rr = lambda ii: R[ii, a] * (1 - g) + R[ii, (a + 1) % 48] * g
                r = rr(i) * (1 - f) + rr(i + 1) * f + off
                c = C[i] * (1 - f)[..., None] + C[i + 1] * f[..., None]
                return np.stack([c[..., 0] + r * np.sin(th), c[..., 1] - r * np.cos(th), z], -1)
            turns = (z1 - z0) / pitch
            per = 34
            m = int(turns * per) + 1
            s_ = 1 if sd == "l" else -1
            th = np.linspace(0, turns * TAU, m)
            lam = pitch * (1 + 0.10 * np.interp(th, np.linspace(0, th[-1], int(turns) + 2), rng.normal(0, 1, int(turns) + 2)))
            base = z0 + pitch * th / TAU + 0.004 * np.interp(th, np.linspace(0, th[-1], 24), rng.normal(0, 1, 24))
            # rows across the band: turned-in edge, lower edge (on top), body, upper part (under the next turn)
            rows = [(-0.000, 0.0006), (-0.001, 0.0040), (0.10, 0.0048), (0.32, 0.0042), (0.58, 0.0032), (0.80, 0.0018), (1.0, 0.0004)]
            X = []
            for v, h in rows:
                pull = 0.0010 * np.sin(th * 3.1 + v * 5) + 0.0008 * np.sin(th * 7.3 + v * 11)
                fold = 0.0012 * np.sin((th * 5 + v * 7)) * (0.3 < v < 0.9)
                X.append(at(s_ * th + (0.4 if sd == "l" else 2.0), np.clip(base + v * width, z0 - 0.02, z1 + 0.018), h + pull + fold))
            X = np.stack(X, 1)
            x, F, uv = grid(X if s_ > 0 else X[:, ::-1])
            uv = uv * [1, 1]
            leg = [self.B.bi[f"calf_{sd}"], self.B.bi[f"thigh_{sd}"], self.B.bi[f"foot_{sd}"]]
            self.add(f"wrap_{sd}", (x, F, uv), mat, follow="body")
            # garter: a narrow woven band tied under the knee, two ends hanging outside
            a = np.linspace(0, TAU, 40, endpoint=False)
            for k, dz in enumerate((0.0, 0.011) if garter == "band" else (-0.004, 0.002, 0.008, 0.013)):
                P = at(a, np.full(40, z1 - 0.004 + dz) + 0.002 * np.sin(a + k), 0.0075)
                N = unit(np.column_stack([np.sin(a), -np.cos(a), 0 * a]))
                if garter == "band":
                    self.add(f"garter_{sd}{k}", strap(P, N, 0.012, 0.0018, closed=True), "garter", follow="body")
                else:
                    self.add(f"garter_{sd}{k}", tube(P + N * 0.0015, 0.0027, 6, closed=True), "thong", follow="body")
            th0 = np.array([bow * s_])
            p0 = at(th0, np.array([z1]), 0.0085)[0]
            o = np.array([np.sin(th0[0]), -np.cos(th0[0]), 0])
            for k, (dx, ln) in enumerate(((0.010, 0.085), (-0.008, 0.065))):
                t = np.cross([0, 0, 1.0], o)
                q = spline([p0, p0 + o * 0.007 + t * dx - [0, 0, 0.012], p0 + o * 0.005 + t * dx * 1.6 - [0, 0, ln * 0.55], p0 + o * 0.004 + t * dx * 2 - [0, 0, ln]], 10)
                self.add(f"garter_end_{sd}{k}", strap(q, np.tile(o, (10, 1)), 0.0115, 0.0016) if garter == "band" else tube(q, 0.0025, 6, caps=True), "garter" if garter == "band" else "thong", follow="body")
            kn = tube(np.array([p0 + o * 0.002 + np.cross([0, 0, 1.0], o) * e for e in np.linspace(-0.008, 0.008, 5)]), [0.003, 0.0062, 0.007, 0.0062, 0.003], 8, caps=True)
            self.add(f"garter_knot_{sd}", kn, "garter" if garter == "band" else "thong", follow="body")

    def foot_grid(self, sd, top, off=0.0045, n=40, toe=0.012, boot=False, nplane=None):
        """Rings that start at the toe, swing round the ankle's front crease and climb the leg."""
        B = self.B
        sg = 1 if sd == "l" else -1
        P = self.co[(np.sign(self.co[:, 0]) == sg) & (self.co[:, 2] < top + 0.06) & ~self.arm]
        ank, ball = B.H(f"foot_{sd}"), B.H(f"ball_{sd}")
        f = unit(np.r_[(ball - ank)[:2], 0])            # forward along the foot
        s = np.cross([0, 0, 1.0], f)                    # sideways
        q = np.stack([(P - ank) @ f, (P - ank) @ s, P[:, 2]], 1)     # forward, side, up
        toe_x = q[:, 0].max()
        q = np.vstack([q, q[q[:, 0] > toe_x - 0.05] * [1, 0.75, 1] + [toe, 0, 0.002]])
        front = q[(np.abs(q[:, 2] - ank[2] - 0.035) < 0.01)][:, 0].max()
        piv = np.array([front + 0.028, ank[2] + 0.045])   # just in front of the ankle crease
        rings, planes = [], []
        for x in np.linspace(toe_x + toe - 0.006, piv[0], 13):
            planes.append(((x, piv[1]), 0.0))
        for a in np.linspace(0, np.pi / 2, 15)[1:]:
            planes.append((piv, a))
        for z in np.linspace(piv[1], top, max(3, int((top - piv[1]) / 0.016)))[1:]:
            planes.append(((piv[0], z), np.pi / 2))
        X = []
        a = np.linspace(0, TAU, n, endpoint=False)
        for (px, pz), ang in planes:
            nrm = np.array([np.cos(ang), -np.sin(ang)])           # plane normal in (forward, up): toe -> forward, shaft -> down
            r = np.array([-np.sin(ang), -np.cos(ang)])            # in the plane, towards the sole, then the heel
            rel = q[:, [0, 2]] - [px, pz]
            m = np.abs(rel @ nrm) < 0.006
            uu = q[m][:, 1]
            vv = rel[m] @ (-r)                                   # towards the instep / shin
            # the half of the plane behind the pivot only
            k = vv < (0.03 if ang < 1.5 else 0.07) if ang > 0 else np.ones(len(vv), bool)
            pts = np.stack([uu[k], vv[k]], 1)
            c, R, u = polar(pts, n)
            X.append((c, R, (px, pz), r))
        Rm = np.array([x[1] for x in X]); Cm = np.array([x[0] for x in X])
        for _ in range(2):
            Rm[1:-1] = 0.5 * Rm[1:-1] + 0.25 * (Rm[2:] + Rm[:-2]); Cm[1:-1] = 0.5 * Cm[1:-1] + 0.25 * (Cm[2:] + Cm[:-2])
        Rm += off
        if boot:                                                  # the shaft is a loose tube, not a sock
            sh = np.clip((np.arange(len(Rm)) - 24) / 6, 0, 1)[:, None]
            Rm += 0.007 * sh
        f_ = np.fft.fft(Rm, axis=1); f_[:, np.abs(np.fft.fftfreq(n, 1 / n)) > 7] = 0
        Rm = np.maximum(np.real(np.fft.ifft(f_, axis=1)), Rm - 0.0015)
        u = np.stack([np.sin(a), -np.cos(a)], 1)
        G = []
        # toe cap: shrink to a point ahead of the first ring
        for sc, fw in ((0.05, 0.0130), (0.40, 0.0120), (0.70, 0.0088), (0.90, 0.0045)):
            pv = Cm[0] - [0, 0.004 * (1 - sc)] + u * (Rm[0] * sc)[:, None]
            G.append(np.column_stack([np.full(n, X[0][2][0] + fw), pv[:, 0], X[0][2][1] + pv[:, 1]]))
        for (c, _, (px, pz), r), R, C in zip(X, Rm, Cm):
            pv = C + u * R[:, None]
            fu = np.array([px, pz]) + pv[:, 1:2] * (-r)
            G.append(np.column_stack([fu[:, 0], pv[:, 0], fu[:, 1]]))
        G = np.array(G)                                           # rings, n, (forward, side, up)
        low = G[:, :, 2] < 0.012
        flat = np.clip((0.012 - G[:, :, 2]) / 0.012, 0, 1)
        G[:, :, 2] = np.where(low, np.maximum(-0.0035, G[:, :, 2] * 0.3 - 0.0015), G[:, :, 2])
        for _ in range(10):                                       # an even feather line round the sole
            S = G.copy()
            S[1:-1] = 0.5 * G[1:-1] + 0.125 * (G[2:] + G[:-2] + np.roll(G, 1, 1)[1:-1] + np.roll(G, -1, 1)[1:-1])
            w_ = np.clip((0.034 - G[..., 2]) / 0.02, 0, 1)[..., None]
            G = G * (1 - w_) + S * w_
        G[..., 2] = np.where(G[..., 2] < 0.004, -0.002 + 0.25 * (G[..., 2] + 0.002), G[..., 2])
        W3 = np.stack([ank[0] + G[..., 0] * f[0] + G[..., 1] * s[0], ank[1] + G[..., 0] * f[1] + G[..., 1] * s[1], G[..., 2]], -1)
        return W3, dict(f=f, s=s, ank=ank, piv=piv, nrm=None)

    def shoe(self, kind="turnshoe", mat="shoe", col=None, height=None):
        for sd in "lr":
            top = height or (self.L["ankle_z"] + (0.045 if kind == "turnshoe" else 0.19))
            X, inf = self.foot_grid(sd, top, boot=kind != "turnshoe")
            nr, n = X.shape[:2]
            rng = np.random.default_rng(5 + (sd == "l"))
            nn = vnormals(*grid(X, cv=True)[:2]).reshape(nr, n, 3)
            c = X.mean((0, 1))
            if (nn * (X - X.mean(1, keepdims=True))).sum() < 0:
                nn = -nn
            # creases across the instep and the sagging shaft
            v = np.linspace(0, 1, nr)[:, None]
            a = np.linspace(0, TAU, n, endpoint=False)[None]
            sag = np.zeros((nr, n))
            k = np.arange(nr)
            for q in range(11 if kind != "turnshoe" else 6):
                cen = rng.uniform(0.35, 0.95) if kind != "turnshoe" else rng.uniform(0.25, 0.6)
                sag += (0.0042 if kind != "turnshoe" else 0.0022) * rng.uniform(0.5, 1.2) * np.sin((v - cen) * 60 + 1.5 * np.sin(a + rng.uniform(0, 6))) * np.exp(-((v - cen) / 0.05) ** 2)
            zf = np.clip((X[..., 2] - 0.02) / 0.03, 0, 1)
            X = X + nn * (sag * zf)[..., None]
            # the welt: sole edge stands out a little
            e = np.exp(-((X[..., 2] - 0.006) / 0.004) ** 2) * 0.0022
            X = X + nn * [1, 1, 0] * e[..., None]
            # turned top edge
            t0, t1 = X[-1], X[-1] - nn[-1] * 0.003 + [0, 0, 0.0015]
            t2 = X[-1] - nn[-1] * 0.0032 - [0, 0, 0.014]
            X = np.concatenate([X, t1[None], t2[None]])
            geo = grid(X, cv=True, curved_v=False)
            x, F, uv = geo
            m = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]])
            if (m * vnormals(x, F)[F[:, 0]]).sum() * 1.0 and (nn.reshape(-1, 3)[np.minimum(F[:, 0], nr * n - 1)] * m).sum() < 0:
                F, uv = F[:, ::-1], uv[:, ::-1]
            # metre UV with v along the foot: use the outside-of-ring arc for the heel fan
            self.add(f"shoe_{sd}", (x, F, uv), mat, follow="body", col=col)
            # draw-string round the ankle, tied in front
            ri = int(np.argmin(np.abs(X[:nr, :, 2].mean(1) - (self.L["ankle_z"] + (0.03 if kind == "turnshoe" else 0.055))) + (np.arange(nr) < 20) * 9))
            for j, up_ in enumerate((0, 1) if kind != "turnshoe" else (0,)):
                r_ = min(nr - 1, ri + up_ * 1)
                P = smooth_path(X[r_] + nn[r_] * 0.0022, 44, 2, closed=True)
                self.add(f"shoe_lace_{sd}{j}", tube(P, 0.0021, 6, closed=True), "thong", follow="body")
            fr = X[ri][np.argmax((X[ri] - X[ri].mean(0)) @ inf["f"])] + inf["f"] * 0.004
            for j, sg in enumerate((-1, 1)):
                q = spline([fr, fr + inf["f"] * 0.008 + inf["s"] * sg * 0.008 - [0, 0, 0.004], fr + inf["f"] * 0.018 + inf["s"] * sg * 0.018 - [0, 0, 0.022], fr + inf["f"] * (0.024 + 0.006 * j) + inf["s"] * sg * 0.022 - [0, 0, 0.036]], 9)
                self.add(f"shoe_end_{sd}{j}", tube(q, 0.0019, 6, caps=True), "thong", follow="body")
            self.add(f"shoe_knot_{sd}", tube(np.array([fr + inf["s"] * e_ for e_ in np.linspace(-0.006, 0.006, 4)]), [0.003, 0.0045, 0.0045, 0.003], 7, caps=True), "thong", follow="body")

    # ---- forearms
    def limb_field(self, sd, t0, t1, nt=16, n=40, off=0.008, names=()):
        B = self.B
        e, w = B.H(f"lowerarm_{sd}"), B.H(f"hand_{sd}")
        ax = unit(w - e)
        P = self.co[(np.sign(self.co[:, 0]) == (1 if sd == "l" else -1)) & self.arm]
        up = unit(np.array([0, 0, 1.0]) - ax * ax[2]); b = np.cross(ax, up)
        q = P - e
        h = q @ ax / np.linalg.norm(w - e)
        R, C = [], []
        for t in np.linspace(t0, t1, nt):
            m = np.abs(h - t) < 0.035
            c, r, u = polar(np.stack([q[m] @ b, -(q[m] @ up)], 1), n)
            R.append(r); C.append(c)
        R, C = np.array(R), np.array(C)
        for _ in range(2):
            R[1:-1] = 0.5 * R[1:-1] + 0.25 * (R[2:] + R[:-2]); C[1:-1] = 0.5 * C[1:-1] + 0.25 * (C[2:] + C[:-2])
        R = R + off
        L_ = np.linalg.norm(w - e)

        def at(t, a, o=0.0):
            t, a = np.broadcast_arrays(np.asarray(t, float), np.asarray(a, float))
            ft = np.clip((t - t0) / (t1 - t0) * (nt - 1), 0, nt - 1.001); i = ft.astype(int); f = ft - i
            k = np.mod(a, TAU) / TAU * n; j = np.floor(k).astype(int) % n; g = k - np.floor(k)
            rr = lambda ii: R[ii, j] * (1 - g) + R[ii, (j + 1) % n] * g
            r = rr(i) * (1 - f) + rr(i + 1) * f + o
            c = C[i] * (1 - f)[..., None] + C[i + 1] * f[..., None]
            return e + ax * (t * L_)[..., None] + b * (c[..., 0] + r * np.sin(a))[..., None] + up * -(c[..., 1] - r * np.cos(a))[..., None]
        return at, L_, (e, ax, up, b)

    def rope_sleeves(self, coat="coat", mat="cord_wrap", cord=0.0030):
        for sd in "lr":
            t0, t1 = 0.30, 0.93
            at, L_, (e, ax, up, b) = self.limb_field(sd, t0, t1, off=0.0105)
            a = np.linspace(0, TAU, 36, endpoint=False)
            # squeeze the coat sleeve in under the guard
            g = self.g.get(coat)
            if g is not None:
                x = g["bind"]
                d = np.sign(x[:, 0]) == (1 if sd == "l" else -1)
                h = (x - e) @ ax / L_
                m = d & self.D.is_arm[g["W"].argmax(1)] & (h > t0 - 0.12) & (h < t1 + 0.06)
                ref = at(np.clip(h[m], t0, t1), 0.0)
                rel = x[m] - e - ax * (h[m] * L_)[:, None]
                ang = np.arctan2(rel @ b, rel @ up)
                lim = at(np.clip(h[m], t0, t1), ang) - e - ax * (np.clip(h[m], t0, t1) * L_)[:, None]
                slack = np.clip(np.maximum(t0 - h[m], h[m] - t1), 0, 1) / 0.10
                rl, rr = np.linalg.norm(lim, axis=1) - 0.0035 + slack ** 1.2 * 0.03, np.linalg.norm(rel, axis=1)
                k = np.minimum(1, rl / np.maximum(rr, 1e-6))
                x[m] = e + ax * (h[m] * L_)[:, None] + rel * k[:, None]
            T = np.r_[t0 - 0.004, t0, np.linspace(t0 + 0.02, t1 - 0.02, 9), t1, t1 + 0.004]
            O = np.r_[-0.003, 0.0006, np.zeros(9), 0.0006, -0.003]
            X = np.stack([at(np.full(36, t), a, o + 0.0008 * np.sin(3 * a + 9 * t)) for t, o in zip(T, O)], 1)
            x, F, uv = grid(X, cu=True)
            if (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) * (x[F[:, 0]] - (e + ax * ((x[F[:, 0]] - e) @ ax)[:, None]))).sum() < 0:
                F, uv = F[:, ::-1], uv[:, ::-1]
            self.add(f"guard_{sd}", (x, F, uv), "hide", follow="body")
            turns = int((t1 - t0 - 0.16) * L_ / (cord * 2.12))
            m = turns * 22
            th = np.linspace(0, turns * TAU, m)
            t = np.linspace(t0 + 0.075, t1 - 0.085, m) + self.rng.normal(0, 0.0012, m)
            path = at(t, th, cord * 0.75)
            rad = unit(path - (e + ax * ((path - e) @ ax)[:, None]))
            # only the outside half of the cord is ever seen
            Tn = unit(np.gradient(path, axis=0)); sd_ = np.cross(Tn, rad)
            aa = np.radians([-100, -45, 0, 45, 100])
            X = path[:, None] + cord * (np.cos(aa)[None, :, None] * rad[:, None] + np.sin(aa)[None, :, None] * sd_[:, None])
            x, F, uv = grid(X)
            if (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) * np.repeat(rad, 5, 0)[F[:, 0]]).sum() < 0:
                F, uv = F[:, ::-1], uv[:, ::-1]
            self.add(f"cord_{sd}", (x, F, uv), mat, follow="body")

    # ---- heads
    def head_field(self, n=64, off=0.0):
        """Radial distance of the head in every direction round its middle (ears ignored)."""
        L = self.L
        H = self.co[(self.dom == self.B.bi["head"])]
        c = np.array([0.0, 0.5 * (L["head_back_y"] + L["nose_y"] + 0.03), L["nose_z"] + 0.055])
        return H, c

    def iron_cap(self, rim, c2, tilt, H=0.135):
        """Spangenhelm: brow band, two crossing bands, four plates, riveted; low rounded crown."""
        L = self.L
        n = 96
        rim = smooth_path(rim, n, 0, closed=True)
        # start angle front
        top = np.array([c2[0], c2[1] + 0.008, L["top"] + 0.030])
        a = np.linspace(0, TAU, n, endpoint=False)
        ts = np.r_[0, 0.02, 0.06, 0.10, 0.145, 0.155, np.linspace(0.2, 1, 19)[:-1], 0.992, 1.0]
        X = np.zeros((n, len(ts) + 2, 3))
        cen = np.array([c2[0], c2[1], 0])
        for j, t in enumerate(ts):
            f = np.sin(t * np.pi / 2)
            g = np.cos(t * np.pi / 2) ** 0.86
            zz = rim[:, 2] + (top[2] - rim[:, 2]) * f
            cx = cen[:2] * (1 - f) + top[:2] * f
            xy = cx + (rim[:, :2] - cen[:2]) * g[None] if np.ndim(g) else cx + (rim[:, :2] - cen[:2]) * g
            X[:, j + 2, :2], X[:, j + 2, 2] = xy, zz
        d = unit(X[:, 2] - np.column_stack([np.tile(cen[:2], (n, 1)), X[:, 2, 2]]))
        X[:, 1] = X[:, 2] - d * 0.0016 - [0, 0, 0.001]           # rolled lower edge and a strip of the inside
        X[:, 0] = X[:, 2] - d * 0.0028 + [0, 0, 0.022]
        nn = vnormals(*grid(X, cu=True)[:2]).reshape(X.shape)
        s = np.sign((nn[:, 8] * (X[:, 8] - top + [0, 0, 0.08])).sum())
        nn *= s
        arc_ = np.r_[0, 0, ts]
        band = np.zeros(X.shape[:2])
        wb = 0.017
        rr = np.linalg.norm(X[..., :2] - (cen[:2] + (top[:2] - cen[:2]) * np.sin(arc_[None, :, None] * np.pi / 2)), axis=2)
        for q in range(4):
            da = (a - q * np.pi / 2 + np.pi) % TAU - np.pi
            dist = np.abs(np.sin(da))[:, None] * rr
            ok = np.cos(da)[:, None] > 0
            band = np.maximum(band, np.where(ok, np.clip((wb - dist) / 0.0025, 0, 1), 0))
        brow = np.clip((0.150 - arc_[None]) / 0.006, 0, 1) * np.ones_like(band)
        X = X + nn * (np.maximum(band * 0.0016, brow * 0.0022))[..., None]
        # hammer: a hand-raised surface is never quite round
        k = self.rng.normal(0, 1, (9, 4))
        wob = sum(0.0007 * np.sin(X @ (k_[:3] * 55) + k_[3] * 6) for k_ in k)
        X = X + nn * (wob * (arc_[None] > 0.0))[..., None]
        x, F, uv = grid(X, cu=True)
        if (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) * nn.reshape(-1, 3)[F[:, 0]]).sum() < 0:
            F, uv = F[:, ::-1], uv[:, ::-1]
        Wb = lambda m: self.bone("head", m)
        self.add("cap", (x, F, uv), "iron", W=Wb(len(x)))
        riv = []

        def rivet(i, j, r=0.0035):
            i0 = int(np.floor(i)) % n; fi = i - np.floor(i)
            p = X[i0, j] * (1 - fi) + X[(i0 + 1) % n, j] * fi
            v = unit(nn[i0, j])
            riv.append(lathe(p - v * 0.0006, v, [(r * 1.05, 0), (r, 0.0009), (r * 0.62, 0.0021), (0.0, 0.0026)], 9, up=[0.3, 0.2, 1]))
        for q in range(24):
            rivet(q * n / 24 + 2, 5)
        for q in range(4):
            i = q * n / 4
            for j in (9, 13, 17, 21):
                r_ = rr[int(i), j]
                w_ = min(0.0115 / max(r_, 0.02), 0.6) / TAU * n
                rivet(i + w_, j, 0.003); rivet(i - w_, j, 0.003)
        self.add("cap_rivets", merge(riv), "iron", W=Wb(sum(len(r[0]) for r in riv)))
        # top washer and rivet where the bands cross
        self.add("cap_finial", lathe(top + [0, 0, -0.003], [0, 0, 1], [(0.019, 0.0), (0.0185, 0.0028), (0.012, 0.0052), (0.0085, 0.0062), (0.0075, 0.0095), (0.004, 0.0118), (0, 0.0122)], 18), "iron", W=Wb(18 * 7))
        self.cap_top = top

    def nal_cap(self, col=None):
        L = self.L
        n, m = 72, 26
        H, c = self.head_field()
        zf = L["nose_z"] + 0.072
        hd = H[(H[:, 2] > zf - 0.05)]
        ear = np.abs(hd[:, 0]).max()
        a = np.linspace(0, TAU, n, endpoint=False)
        rng = self.rng
        R0 = None
        X = np.zeros((n, m, 3))
        zt = L["top"] + 0.026
        base = lambda y: zf - 0.16 * (y - L["nose_y"])       # lower behind
        ring_z = np.linspace(0, 1, m)
        q = H.copy(); q[:, 2] += 0.16 * (q[:, 1] - L["nose_y"])
        cc, R, u = polar(q[np.abs(q[:, 2] - zf - 0.01) < 0.012][:, :2], n)
        f = np.fft.fft(R); f[np.abs(np.fft.fftfreq(n, 1 / n)) > 6] = 0
        R = np.real(np.fft.ifft(f)) + 0.0085
        for j, t in enumerate(ring_z):
            g = np.cos(t * np.pi / 2) ** 0.62
            xy = cc + u * (R * g)[:, None] + [0, 0.012 * t]
            z0 = base(xy[:, 1])
            zz = z0 + (zt - z0) * np.sin(t * np.pi / 2) ** 0.95
            X[:, j] = np.column_stack([xy, zz])
        nn = vnormals(*grid(X, cu=True)[:2]).reshape(X.shape)
        nn *= np.sign((nn[:, 5, :2] * u).sum())
        v = np.linspace(0, 1, m)[None]
        slump = (0.006 * np.sin(2 * a + 1)[:, None] + 0.0042 * np.sin(5 * a[:, None] + 2 + 5 * v) - 0.010 * np.exp(-((v - 0.62) / 0.10) ** 2) * (0.6 + 0.4 * np.sin(a[:, None] * 2 + 0.4))) * np.sin(v * np.pi) ** 0.7
        X = X + nn * slump[..., None]
        # the brim: rolled up, 3 cm deep
        br = []
        for t, o in ((0.13, 0.0030), (0.145, 0.0075), (0.12, 0.0098), (0.06, 0.0104), (0.01, 0.0102), (-0.012, 0.0078), (-0.012, 0.003), (0.004, -0.001)):
            i = min(m - 1, max(0, t * (m - 1)))
            i0 = int(i); f_ = i - i0
            b_ = X[:, i0] * (1 - f_) + X[:, min(i0 + 1, m - 1)] * f_ + (0 if t >= 0 else np.array([0, 0, t * 0.35]))
            br.append(b_ + nn[:, i0] * (o + 0.0020 * np.sin(4 * a + 1) + 0.0012 * np.sin(9 * a + 3))[:, None] + [0, 0, 1.0] * ((0.0045 * np.sin(3 * a + 0.5) + 0.002 * np.sin(7 * a)) * (0.6 + t * 4))[:, None])
        Wb = lambda k: self.bone("head", k)
        for nm, G in (("nal", X), ("nal_brim", np.stack(br, 1)[:, ::-1])):
            x, F, uv = grid(G, cu=True)
            N_ = vnormals(x, F).reshape(G.shape)
            if (N_[:, G.shape[1] // 2, :2] * u).sum() < 0:
                F, uv = F[:, ::-1], uv[:, ::-1]
            self.add(nm, (x, F, uv), "nal", W=Wb(len(x)), col=col)

    def mask_spout(self):
        """Horn breathing spout sewn into the felt, with a leather washer; ties behind the head."""
        g = self.g["mask"]
        x = g["bind"]; N = vnormals(x, g["F"])
        z = self.L["nose_z"] - 0.047
        m = (np.abs(x[:, 0]) < 0.012) & (np.abs(x[:, 2] - z) < 0.01)
        k = np.nonzero(m)[0][np.argmin(x[m][:, 1])]
        p = x[k]
        ax = unit(np.array([0, -1.0, -0.22]))
        Wb = lambda n: np.tile(g["W"][k], (n, 1))
        for nm, geo, mat, c in (("spout_washer", lathe(p + ax * 0.0005, ax, [(0.013, -0.004), (0.0275, -0.0035), (0.0285, 0.0), (0.027, 0.0028), (0.014, 0.0036)], 24, up=[0, 0, 1]), "leather", (0.15, 0.10, 0.07)),
                                ("spout", lathe(p, ax, [(0.0165, -0.004), (0.0162, 0.004), (0.0150, 0.016), (0.0132, 0.030), (0.0122, 0.041), (0.0126, 0.045), (0.0112, 0.0462), (0.0095, 0.045), (0.0092, 0.030), (0.0105, 0.010)], 22, up=[0, 0, 1], bend=-3.0), "horn", (0.46, 0.37, 0.25))):
            self.add(nm, geo, mat, W=Wb(len(geo[0])), col=c)
        st = []
        for i in range(12):
            a = TAU * i / 12
            r1, r2 = 0.0215, 0.0305
            up = unit(np.array([0, 0, 1.0]) - ax * ax[2]); b = np.cross(ax, up)
            d = np.cos(a) * up + np.sin(a) * b
            st.append(tube(spline([p + d * r1 + ax * 0.0022, p + d * (r1 + r2) / 2 + ax * 0.0046, p + d * r2 + ax * -0.001], 5), 0.0011, 5, caps=True))
        self.add("spout_stitch", merge(st), "thong", W=Wb(sum(len(s[0]) for s in st)))

    def band_round_head(self, name, z, w, t, mat, slope=0.0, off=0.001, names=("mask",), knot=True):
        """A tie over a layer of cloth round the head."""
        P = np.vstack([self.g[n]["bind"] for n in names if n in self.g] + [self.co[self.dom == self.B.bi["head"]]])
        q = P.copy(); q[:, 2] -= slope * q[:, 1]
        n = 72
        c, R, u = polar(q[np.abs(q[:, 2] - z) < max(w * 0.6, 0.006)][:, :2], n)
        f = np.fft.fft(R); f[np.abs(np.fft.fftfreq(n, 1 / n)) > 9] = 0
        R = np.maximum(np.real(np.fft.ifft(f)), R - 0.001) + off
        xy = c + u * R[:, None]
        path = np.column_stack([xy, z + slope * xy[:, 1]])
        self.add(name, strap(path, np.column_stack([u, np.zeros(n)]), w, t, closed=True), mat, W=self.bone("head", n * 8))
        if knot:
            p = path[n // 2] + [0, 0.005, 0]
            self.knot(name, p, np.array([0, 1.0, 0]), mat, w, W=self.bone("head", 1)[0], tail=0.10)

    def knot(self, name, p, o, mat, w, W, tail=0.12, col=None, thick=0.0018, size=1.0):
        s = np.cross([0, 0, 1.0], o)
        kn = tube(np.array([p + s * e for e in np.linspace(-w * 0.75, w * 0.75, 7)]), np.array([0.45, 0.8, 1.0, 0.85, 1.0, 0.8, 0.45]) * w * 0.55 * size, 10, caps=True)
        self.add(name + "_knot", kn, mat, W=np.tile(W, (len(kn[0]), 1)), col=col)
        for j, sg in enumerate((-1, 1)):
            S = self.surf()[0] if self.g else self.co
            pts = [p + o * 0.003, p + o * w * 0.6 + s * sg * w * 0.5 - [0, 0, w * 0.6]]
            tr = cKDTree(np.vstack([S, self.co]))
            A = np.vstack([S, self.co])
            for d in (0.4, 0.7, 1.0):
                e = p + s * sg * (w * 0.6 + d * w * 0.5) - np.array([0, 0, tail * d * (1.15 if j else 0.9)])
                _, i = tr.query(e, k=20)
                pts.append(e + o * max(0.004, ((A[i] - e) @ o).max() + 0.004))
            q = spline(pts, 12)
            self.add(f"{name}_end{j}", strap(q, np.tile(o, (12, 1)), np.linspace(w * 0.8, w * 1.15, 12), thick), mat, W=np.tile(W, (12 * 8, 1)), col=col)

    # ---- on the cloth
    def stick(self, p, names, k=30):
        S = self.surf(names)
        _, i = cKDTree(S[0]).query(p, k=k)
        return S[0][i].mean(0), unit(S[1][i].mean(0)), S[2][i].mean(0)

    def patch(self, name, p, n, up, w, h, off, mat, names, col=None, nu=7, nv=7, t=0.002, W=None, round_=0.0):
        """A piece of leather or felt laid on the cloth: follows its folds, thickness at the rim."""
        S = self.surf(names)
        tr = cKDTree(S[0])
        up = unit(np.asarray(up) - n * (np.asarray(up) @ n)); r = np.cross(up, n)
        u, v = np.linspace(-0.5, 0.5, nu), np.linspace(-0.5, 0.5, nv)
        U, V = np.meshgrid(u, v, indexing="ij")
        X = p + r * (U * w)[..., None] + up * (V * h)[..., None]
        q = X.reshape(-1, 3)
        _, i = tr.query(q, k=14)
        lift = np.einsum("nkj,j->nk", S[0][i] - q[:, None], n)
        lift = np.sort(lift, 1)[:, -4:].mean(1).reshape(nu, nv)
        for _ in range(2):
            pad = np.pad(lift, 1, mode="edge")
            lift = 0.4 * lift + 0.15 * (pad[2:, 1:-1] + pad[:-2, 1:-1] + pad[1:-1, 2:] + pad[1:-1, :-2])
        X = X + n * (lift + off + t)[..., None]
        ring = np.concatenate([X, X[-1:] - n * (t + off)], 0)
        ring = np.concatenate([X[:1] - n * (t + off), ring], 0)
        X2 = np.concatenate([ring[:, :1] - n * (t + off), ring, ring[:, -1:] - n * (t + off)], 1)
        x, F, uv = grid(X2)
        if (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) @ n).sum() < 0:
            F, uv = F[:, ::-1], uv[:, ::-1]
        if W is None:
            self.add(name, (x, F, uv), mat, follow=names, col=col)
        else:
            self.add(name, (x, F, uv), mat, W=np.tile(W, (len(x), 1)), col=col)

    def hood_patch(self, col):
        on = "mail" if "mail" in self.g else "coat"
        g = self.g[on]
        a, e = self.B.H("upperarm_l"), self.B.H("lowerarm_l")
        ax = unit(e - a)
        out = unit(np.array([1.0, -0.15, 0.6]) - ax * (np.array([1.0, -0.15, 0.6]) @ ax))
        c = a + ax * (np.linalg.norm(e - a) * 0.50)
        S = g["bind"]; Ns = vnormals(S, g["F"])
        m = (np.abs((S - c) @ ax) < 0.03) & (((S - c) @ out) > 0) & (np.linalg.norm(np.cross(S - c, out), axis=1) < 0.045)
        p = c + out * ((S[m] - c) @ out).max()
        q = S - a
        al = q @ ax
        L_ = np.linalg.norm(e - a)
        u, v = out, np.cross(ax, out)
        ra = np.hypot(q @ u, q @ v); th = np.arctan2(q @ v, q @ u)
        m = (al > 0.1 * L_) & (al < 0.95 * L_) & (ra < 0.14) & (np.abs(th) < 2.2)
        R0 = np.median(ra[m])
        tr = cKDTree(np.column_stack([th[m] * R0, al[m]])); rm = ra[m]; ids = np.nonzero(m)[0]

        def lay(name, cu, cv, w, h, off, t, mat, col, nu, nv):
            U, V = np.meshgrid(cu + np.linspace(-0.5, 0.5, nu) * w, cv + np.linspace(-0.5, 0.5, nv) * h, indexing="ij")
            d, k = tr.query(np.column_stack([U.ravel(), V.ravel()]), k=6)
            r = rm[k].max(1).reshape(nu, nv)
            for _ in range(2):
                pd = np.pad(r, 1, mode="edge")
                r = np.maximum(0.4 * r + 0.15 * (pd[2:, 1:-1] + pd[:-2, 1:-1] + pd[1:-1, 2:] + pd[1:-1, :-2]), r - 0.001)
            g3 = lambda r_: a + ax * V[..., None] + (u * np.cos(U / R0)[..., None] + v * np.sin(U / R0)[..., None]) * r_[..., None]
            X, X0 = g3(r + off + t), g3(r + off - 0.004)
            Y = np.concatenate([X0[:1], X, X0[-1:]], 0)
            Y0 = np.concatenate([X0[:1], X0, X0[-1:]], 0)
            Y = np.concatenate([Y0[:, :1], Y, Y0[:, -1:]], 1)
            x, F, uv = grid(Y)
            if (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) @ u).sum() < 0:
                F, uv = F[:, ::-1], uv[:, ::-1]
            _, k = tr.query(np.column_stack([np.pad(U, 1, mode="edge").ravel(), np.pad(V, 1, mode="edge").ravel()]), k=6)
            self.add(name, (x, F, uv), mat, W=g["W"][ids[k]].mean(1), col=col)
        lay("hood_patch", 0.0, 0.50 * L_, 0.062, 0.074, 0.0004, 0.0022, "leather", (0.16, 0.115, 0.085), 11, 9)
        lay("lag_tab", 0.010, 0.50 * L_ + 0.036, 0.022, 0.046, 0.0028, 0.0018, "tab", col, 5, 7)

    def laces(self, seams, r=0.0021, step=0.021, mat="thong"):
        """Thong zigzag across the open seams of the jerkin. seams: list of (left points, right points) running up."""
        for k, (A, Bp, N, W) in enumerate(seams):
            s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(A, axis=0), axis=1))]
            m = max(4, int(s[-1] / step))
            t = np.linspace(0.02, s[-1] - 0.012, m)
            f = lambda Q: np.stack([np.interp(t, s, Q[:, i]) for i in range(3)], 1)
            a, b, n = f(A), f(Bp), unit(f(N))
            d = unit(b - a)
            a, b = a - d * 0.008, b + d * 0.008
            w = np.stack([np.interp(t, s, W[:, i]) for i in range(W.shape[1])], 1)
            geo, ww = [], []
            for odd in (0, 1):
                pts, wp = [], []
                for i in range(m):
                    q = (a if (i + odd) % 2 == 0 else b)[i]
                    pts += [q - n[i] * 0.002, q + n[i] * (0.0040 + 0.0016 * odd)]
                    wp += [w[i], w[i]]
                    if i < m - 1:
                        pts.append(0.5 * (a[i] + b[i]) * 0.5 + 0.25 * (a[i + 1] + b[i + 1]) + 0.5 * (n[i] + n[i + 1]) * (0.0030 + 0.0040 * odd)); wp.append(0.5 * (w[i] + w[i + 1]))
                P = spline(pts, len(pts) * 3)
                g = tube(P, r, 5)
                geo.append(g)
                wi = np.stack([np.interp(np.linspace(0, 1, len(P)), np.linspace(0, 1, len(wp)), np.array(wp)[:, i]) for i in range(W.shape[1])], 1)
                ww.append(np.repeat(wi, 5, 0))
            self.add(f"lace{k}", merge(geo), mat, W=np.vstack(ww))
            # ends
            for sg in (-1, 1):
                p0 = 0.5 * (a[0] + b[0]) + n[0] * 0.007
                q = spline([p0, p0 + d[0] * sg * 0.012 - [0, 0, 0.015] + n[0] * 0.004, p0 + d[0] * sg * 0.016 - [0, 0, 0.055] + n[0] * 0.002], 7)
                self.add(f"lace_end{k}{sg}", tube(q, r * 0.95, 5, caps=True), mat, W=np.tile(w[0], (9 * 5, 1)))

    def sinkers(self, n=7):
        """Soapstone loom-weights tied on the bandolier."""
        g = self.g["bandolier"]
        x, W = g["bind"], g["W"]
        N = vnormals(x, g["F"])
        # centre line: pattern v at the middle
        uv = g["uvv"]
        mid = np.abs(uv[:, 1] - uv[:, 1].mean()) < 0.006
        u = uv[mid][:, 0]; o = np.argsort(u)
        P, Nn, Wm = x[mid][o], N[mid][o], W[mid][o]
        front = Nn[:, 1] < -0.35
        idx = np.nonzero(front)[0]
        idx = idx[(P[idx][:, 2] < self.L["shoulder_z"] - 0.09) & (P[idx][:, 2] > self.L["waist_z"] + 0.02)]
        if "cape" in self.g:                                   # none under or on top of the hood's cape
            C = self.g["cape"]["bind"]
            idx = idx[P[idx][:, 2] < C[(np.abs(C[:, 0]) < 0.12) & (C[:, 1] < 0)][:, 2].min() - 0.030]
            n -= 2
        sel = idx[np.linspace(0, len(idx) - 1, n).astype(int)]
        rng = self.rng
        for k, i in enumerate(sel):
            p, nn = P[i], unit(Nn[i])
            r = 0.026 * rng.uniform(0.9, 1.1)
            dn = unit(np.array([0, 0, -1.0]) - nn * -nn[2])
            c = p + nn * 0.016 + dn * 0.020
            ax = unit(nn + dn * 0.12 + np.cross(nn, dn) * rng.normal(0, 0.12))
            a = np.linspace(0, TAU, 32, endpoint=False)
            irr = 1 + 0.05 * np.sin(2 * a + rng.uniform(0, 6)) + 0.03 * np.sin(3 * a + rng.uniform(0, 6))
            b1 = dn - ax * (dn @ ax); b1 = unit(b1); b2 = np.cross(ax, b1)
            prof = [(0.27, -0.42), (0.55, -0.50), (0.86, -0.42), (1.0, -0.12), (1.0, 0.14), (0.88, 0.42), (0.56, 0.50), (0.27, 0.42), (0.22, 0.0)]
            th = 0.0225
            X = np.stack([c + ax * th * z_ + (b1 * np.cos(a)[:, None] + b2 * np.sin(a)[:, None]) * (r * rr_ * irr)[:, None] for rr_, z_ in prof], 1)
            hole = -b1 * r * 0.18
            geo = grid(X, cu=True, cv=True)
            x_, F_, uv_ = geo
            if (np.cross(x_[F_[:, 1]] - x_[F_[:, 0]], x_[F_[:, 2]] - x_[F_[:, 0]]) * vnormals(x_, F_)[F_[:, 0]]).sum() < 0 or ((x_[F_].mean(1) - c) * np.cross(x_[F_[:, 1]] - x_[F_[:, 0]], x_[F_[:, 2]] - x_[F_[:, 0]])).sum() < 0:
                F_, uv_ = F_[:, ::-1], uv_[:, ::-1]
            self.add(f"sinker{k}", (x_, F_, uv_), "stone", W=np.tile(Wm[i], (len(x_), 1)))
            # thong through the hole and round the strap
            q = spline([c - ax * th * 0.2, c + ax * th * 0.62 - b1 * r * 0.3, c + ax * th * 0.60 - b1 * r * 0.85, p - dn * 0.022 + nn * 0.006, p - dn * 0.028 - nn * 0.001], 12)
            self.add(f"sinker_thong{k}", tube(q, 0.0021, 6, caps=True), "thong", W=np.tile(Wm[i], ((12 + 2) * 6, 1)))

    def drogues(self, mat="sealfloat"):
        """Two blown sealskin floats lashed on the back."""
        L = self.L
        P = self.cloud(arms=False)
        rng = self.rng
        W = np.zeros(len(self.B.bones)); W[self.B.bi["spine_03"]] = 0.7; W[self.B.bi["spine_02"]] = 0.3
        for k, (sx, zc, tilt_, ln) in enumerate(((0.085, L["chest_z"] + 0.045, 0.10, 0.155), (-0.085, L["chest_z"] + 0.02, -0.14, 0.145))):
            r = 0.068 if k == 0 else 0.063
            m = (np.abs(P[:, 0] - sx) < r * 0.8) & (np.abs(P[:, 2] - zc) < ln)
            y = np.percentile(P[m][:, 1], 99)
            c = np.array([sx, y + r * 0.80, zc])
            ax = unit(np.array([tilt_, -0.10, 1.0]))
            t = np.linspace(-1, 1, 25)
            rad = r * np.sqrt(np.clip(1 - np.abs(t) ** 2.6, 0, 1)) ** 0.9 * (1 + 0.06 * t)
            rad = np.maximum(rad, 0.012)
            prof = np.column_stack([rad, t * ln])
            nk = [(0.0125, ln + 0.004), (0.010, ln + 0.012), (0.0145, ln + 0.022), (0.021, ln + 0.034), (0.024, ln + 0.046), (0.012, ln + 0.047), (0.0, ln + 0.040)]
            prof = np.vstack([[(0.0, -ln - 0.004)], prof, nk])
            x, F, uv = lathe(c, ax, prof, 28, up=[0, -1, 0])
            q = x - c
            lump = 0.0035 * np.sin(q[:, 0] * 60 + 3 * k) + 0.004 * np.sin(q[:, 2] * 34 + q[:, 0] * 25)
            x = x + unit(q - ax * (q @ ax)[:, None]) * (lump * (np.abs(q @ ax) < ln * 0.92))[:, None]
            # squeezed flat against the back
            back = y + 0.004
            x[:, 1] = np.where(x[:, 1] < back + 0.02, back + 0.02 + (x[:, 1] - back - 0.02) * 0.35, x[:, 1])
            self.add(f"float{k}", (x, F, uv), mat, W=np.tile(W, (len(x), 1)))
            for j, h in enumerate((-0.55, 0.45)):
                a = np.linspace(0, TAU, 30, endpoint=False)
                rr = np.interp(h, t, rad) + 0.001
                n1 = unit(np.array([0, -1.0, 0]) - ax * (-ax[1])); n2 = np.cross(ax, n1)
                R = c + ax * h * ln + (n1 * np.cos(a)[:, None] + n2 * np.sin(a)[:, None]) * rr
                R[:, 1] = np.where(R[:, 1] < back + 0.02, back + 0.02 + (R[:, 1] - back - 0.02) * 0.35, R[:, 1])
                _, j_ = cKDTree(x).query(R); R = x[j_] * 0.5 + 0.5 * R; R = smooth_path(R, 30, 1, closed=True)[:30]; R = R + unit(R - (c + ax * h * ln)) * 0.0022
                self.add(f"float_lash{k}{j}", tube(R, 0.0042, 7, closed=True), "cord", W=np.tile(W, (30 * 7, 1)))
            a = np.linspace(0, 3 * TAU, 40)
            q = c + ax * (ln + 0.008 + a / TAU * 0.0025)[:, None] + (n1 * np.cos(a)[:, None] + n2 * np.sin(a)[:, None]) * 0.0125
            self.add(f"float_tie{k}", tube(q, 0.0018, 5), "cord", W=np.tile(W, (40 * 5, 1)))
        # the two lashed together and carried by a rope over the shoulder
        self.add("float_bridge", tube(spline([[0.03, y + 0.075, L["chest_z"] + 0.09], [0.0, y + 0.082, L["chest_z"] + 0.085], [-0.03, y + 0.075, L["chest_z"] + 0.08]], 8), 0.0045, 7, caps=True), "cord", W=np.tile(W, (10 * 7, 1)))

    def ring_pin(self, r=0.026):
        g = self.g["cloak"]
        x = g["bind"]; N = vnormals(x, g["F"])
        r_ = g["rim"][(x[g["rim"]][:, 1] < self.B.H("neck_01")[1] - 0.02) & (x[g["rim"]][:, 2] > self.L["shoulder_z"] - 0.24)]
        u0 = g["uvv"][:, 0]; u0 = u0 - 0.5 * (u0.min() + u0.max())
        a_, b_ = r_[u0[r_] < 0], r_[u0[r_] > 0]                  # the two front edges; the brooch sits where they are gathered together
        d_, i_ = cKDTree(x[a_]).query(x[b_])
        q_ = np.argsort(d_)[:4]
        k = np.r_[b_[q_], a_[i_[q_]]]
        m = np.argsort(np.linalg.norm(x - x[k].mean(0), axis=1))[:16]
        p = x[m].mean(0); W = g["W"][m].mean(0)
        o = unit(np.array([-0.15, -1.0, 0.25]))
        p = p + o * (max(((x[m] - p) @ o).max(), 0) + 0.004)
        up = unit(np.array([0.25, 0, 1.0]) - o * (np.array([0.25, 0, 1.0]) @ o)); s = np.cross(up, o)
        a = np.linspace(np.radians(18), np.radians(342), 40)
        ring = p + (up * -np.cos(a)[:, None] + s * np.sin(a)[:, None]) * r
        w = lambda k: np.tile(W, (k, 1))
        t = tube(ring, 0.0026, 9, caps=True); self.add("brooch", t, "bronze", W=w(len(t[0])))
        for i in (0, -1):
            b = lathe(ring[i], o, [(0.0, -0.0035), (0.0052, -0.003), (0.0064, 0.0), (0.0052, 0.003), (0.0, 0.004)], 12, up=up); self.add(f"brooch_end{i}", b, "bronze", W=w(len(b[0])))
        pin = tube(np.array([p + up * (r + 0.004) + o * 0.003, p + up * (r * 0.5) + o * 0.004, p + o * 0.004, p - up * (r * 1.2) + o * 0.0035, p - up * (r * 2.6) + o * 0.001]), [0.0034, 0.0026, 0.0022, 0.0019, 0.0006], 8, caps=True)
        self.add("brooch_pin", pin, "bronze", W=w(len(pin[0])))

    def cloak_toggle(self):
        g = self.g["cloak"]
        x = g["bind"]
        z = self.L["shoulder_z"] - 0.075
        m = np.argsort(np.linalg.norm(x[:, [0, 2]] - [0.0, z], axis=1) + (x[:, 1] > 0) * 9)[:16]
        p = x[m].mean(0); W = g["W"][m].mean(0)
        o = np.array([0, -1.0, 0]); p = p + o * (max(((x[m] - p) @ o).max(), 0) + 0.012)
        w = lambda k: np.tile(W, (k, 1))
        t = tube(np.array([p + np.array([e, 0, e * 0.25]) for e in np.linspace(-0.024, 0.024, 7)]), [0.004, 0.0058, 0.0066, 0.0064, 0.0066, 0.0058, 0.004], 10, caps=True)
        self.add("cloak_toggle", t, "bone", W=w(len(t[0])))
        for sg in (-1, 1):
            q = spline([p + [0, 0.004, 0], p + [sg * 0.018, 0.006, 0.006], p + [sg * 0.045, 0.012, 0.012], p + [sg * 0.055, 0.03, 0.014]], 10)
            t = tube(q, 0.0024, 6, caps=True); self.add(f"cloak_thong{sg}", t, "thong", W=w(len(t[0])))

    def under(self, zlo, zhi, off, name, mat, col=None, sel=None, smooth=6):
        """A close under-garment (linen shift, hose): the body's own skin pushed out. Used where only a glimpse is seen."""
        co, F = self.B.co, self.B.tri
        m = (co[:, 2] > zlo) & (co[:, 2] < zhi) & (~self.arm[:len(co)] if sel is None else sel[:len(co)])
        f = m[F].all(1)
        used, inv = np.unique(F[f], return_inverse=True)
        F2 = inv.reshape(-1, 3)
        N = vnormals(co, F)[used]
        base = co[used].copy()
        e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]])
        e = e[(co[e[:, 0], 2] < zhi) & (co[e[:, 1], 2] >= zhi)]          # the upper edge is cut straight, not along the body's triangles
        d = co[e[:, 1]] - co[e[:, 0]]
        steep = d[:, 2] / np.linalg.norm(d, axis=1)
        o = np.argsort(steep)
        at = np.full(len(co), -1); at[e[o, 0]] = o                       # the steepest edge that crosses the line wins
        for i, v in enumerate(used):
            if at[v] >= 0:
                base[i] += d[at[v]] * (zhi - co[v, 2]) / d[at[v], 2]
        x = base + N * off
        W = self.B.W[used]
        # cylinder unwrap in metres
        c = x.mean(0)
        a = np.arctan2(x[:, 0] - c[0], -(x[:, 1] - c[1]))
        r = np.hypot(x[:, 0] - c[0], x[:, 1] - c[1]).mean()
        ua = a[F2]
        ua = np.where(np.ptp(ua, axis=1)[:, None] > np.pi, np.where(ua < 0, ua + TAU, ua), ua)
        uv = np.stack([ua * r, x[:, 2][F2]], 2)
        self.add(name, (x, F2, uv), mat, W=W, col=col)

    def girdle(self, z, over):
        """Draw every layer in at belt height, as the belt will: the body's outline plus the cloth that lies under the strap."""
        P = self.co[~self.arm]; P = P[np.abs(P[:, 2] - z) < 0.012]
        n = 120
        c, R, u = polar(P[:, :2], n)
        f = np.fft.fft(R); f[np.abs(np.fft.fftfreq(n, 1 / n)) > 10] = 0
        R = np.maximum(np.real(np.fft.ifft(f)), R - 0.001)
        for nm, off in over:
            if nm not in self.g:
                continue
            x = self.g[nm]["bind"]
            d = x[:, :2] - c; r = np.linalg.norm(d, axis=1)
            th = np.mod(np.arctan2(d[:, 0], -d[:, 1]), TAU) / TAU * n
            i = np.floor(th).astype(int) % n; t = th - np.floor(th)
            lim = R[i] * (1 - t) + R[(i + 1) % n] * t + off
            dz = np.maximum(np.abs(x[:, 2] - z) - 0.014, 0)
            w = np.exp(-(dz / 0.022) ** 2) * (self.D.is_arm[self.g[nm]["W"].argmax(1)] == 0)
            ex = np.maximum(r - lim, 0)
            x[:, :2] -= d / np.maximum(r, 1e-6)[:, None] * ((ex - 0.10 * np.minimum(ex, 0.015)) * w)[:, None]   # a trace of the gathers stays

    def shift(self, drop=0.035, slit=0.05, over=None, off=0.0056):
        """The neck of the linen shift: gathered on a narrow band round the base of the neck, going down inside the garment above it."""
        B, L = self.B, self.L
        P = self.co[~self.arm]; Wp = self.cw[~self.arm]
        n0 = B.H("neck_01")
        C = np.array([0.0, n0[1] + 0.012, L["neck_z"] - 0.165])
        d = P - C; r = np.linalg.norm(d, axis=1); ud = d / r[:, None]
        m = (d[:, 2] > -0.10) & (r < 0.30) & (P[:, 2] < L["neck_z"] + 0.05)
        t = cKDTree(ud[m]); rm = r[m]; Wm = Wp[m]
        n = 132
        a = np.linspace(0, TAU, n, endpoint=False)
        dirs = lambda ph: np.stack([np.sin(a) * np.cos(ph), -np.cos(a) * np.cos(ph), np.sin(ph)], 1)

        def surf(ph):
            dd, i = t.query(dirs(ph), k=9)
            w = np.exp(-(dd / 0.035) ** 2) + 1e-9
            return (rm[i] * w).sum(1) / w.sum(1), i, w / w.sum(1, keepdims=True)
        front = np.exp(-(((a + np.pi) % TAU - np.pi) / 0.85) ** 2)
        zr = L["neck_z"] - 0.012 - drop * front - slit * np.exp(-(((a + np.pi) % TAU - np.pi) / 0.085) ** 2)
        phs = np.linspace(np.radians(78), np.radians(-12), 140)
        Z = np.stack([C[2] + surf(np.full(n, p))[0] * np.sin(p) for p in phs], 1)
        top = np.array([phs[int(np.argmax(Z[k] < zr[k]))] for k in range(n)])
        for _ in range(3 if slit == 0 else 2):                    # else the slit's edge would be a saw
            top = 0.5 * top + 0.25 * (np.roll(top, 1) + np.roll(top, -1))
        rows, Ws = [], []
        ts = np.r_[0, 0.03, 0.07, np.linspace(0.12, 1, 11)]
        X = []
        for s in ts:
            ph = top + (np.radians(4) - top) * s
            r_, i, w = surf(ph)
            g = np.exp(-((s - 0.12) / 0.16) ** 2) * (s > 0.05)
            r_ = r_ + off + 0.0016 * g * np.sin(46 * a + 3 * np.sin(3 * a)) + 0.0012 * np.sin(5 * a + 9 * s)
            X.append(C + dirs(ph) * r_[:, None]); Ws.append(np.einsum("nk,nkb->nb", w, Wm[i]))
        nn = unit(X[1] - C)
        X = [X[0] - nn * 0.0022 - (X[0] - X[1]) * 0.8, X[0] - nn * 0.0014 + (X[0] - X[1]) * 0.1] + X
        Ws = [Ws[0], Ws[0]] + Ws
        X, W = np.stack(X, 1), np.stack(Ws, 1)
        x, F, uv = grid(X, cu=True)
        if (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) * (x[F].mean(1) - C)).sum() < 0:
            F, uv = F[:, ::-1], uv[:, ::-1]
        self.add("shift", (x, F, uv), "linen", W=W.reshape(-1, W.shape[-1]))

    def edge_roll(self, name, g, sel, r=0.0038, mat="furroll"):
        """The hide's edge turned over and whipped down: a soft furry roll along a rim. sel(points) picks the loops."""
        from headwear import soft_rim
        x, F, WW = g["bind"], g["F"], g["W"]
        e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
        _, inv, c = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
        nxt = {int(a): int(b) for a, b in e[c[inv.ravel()] == 1]}
        k = 0
        while nxt:
            a = next(iter(nxt)); loop = [a]
            while loop[-1] in nxt:
                loop.append(nxt.pop(loop[-1]))
            P = x[np.array(loop[:-1] if loop[0] == loop[-1] else loop)]
            if len(P) < 20 or not sel(P):
                continue
            closed = loop[0] == loop[-1]
            ln = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
            Q = smooth_path(P, int(ln / 0.0085), 3, closed=closed)
            self.add(f"{name}{k}", tube(Q, r * (1 + 0.10 * np.sin(np.arange(len(Q)) * 0.9)), 7, closed=closed, caps=not closed), mat, follow=[n for n, q in self.g.items() if q is g])
            k += 1

"""A small XPBD cloth solver (numba) for draping sewn patterns on the cast's bodies.

Why not Blender's: a costume needs panels with flat rest shapes, sewn edges, a belt that squeezes the cloth from outside and
layers that keep off each other, all repeatable from a script. Constraints: stretch per edge (rest length = the flat pattern),
isometric bending per inner edge, zero-length sewing, oriented-point-cloud collision with friction (body and lower layers),
particle self-collision at cloth thickness, belts (an outer envelope that tightens) and moving attachments.
"""
import numpy as np
from numba import njit
from scipy.spatial import cKDTree


@njit(cache=True, fastmath=True)
def _stretch(x, w, E, L, a, order, rev, comp):
    m = len(order)
    for q in range(m):
        k = order[m - 1 - q] if rev else order[q]
        i, j = E[k, 0], E[k, 1]
        wi, wj = w[i], w[j]
        s = wi + wj
        if s == 0:
            continue
        d0 = x[i, 0] - x[j, 0]; d1 = x[i, 1] - x[j, 1]; d2 = x[i, 2] - x[j, 2]
        l = (d0 * d0 + d1 * d1 + d2 * d2) ** 0.5 + 1e-12
        c = l - L[k]
        al = a if c > 0 else a * comp
        g = -c / (s + al) / l
        x[i, 0] += wi * g * d0; x[i, 1] += wi * g * d1; x[i, 2] += wi * g * d2
        x[j, 0] -= wj * g * d0; x[j, 1] -= wj * g * d1; x[j, 2] -= wj * g * d2


@njit(cache=True, fastmath=True)
def _bend(x, w, Q, K, a):
    for k in range(len(Q)):
        v0 = v1 = v2 = 0.0
        den = 0.0
        for c in range(4):
            i = Q[k, c]; q = K[k, c]
            v0 += q * x[i, 0]; v1 += q * x[i, 1]; v2 += q * x[i, 2]
            den += w[i] * q * q
        den += a[k]
        if den <= 0:
            continue
        for c in range(4):
            i = Q[k, c]; g = -w[i] * K[k, c] / den
            x[i, 0] += g * v0; x[i, 1] += g * v1; x[i, 2] += g * v2


@njit(cache=True, fastmath=True)
def _sew(x, w, S, gap, maxd):
    for k in range(len(S)):
        i, j = S[k, 0], S[k, 1]
        d0 = x[i, 0] - x[j, 0]; d1 = x[i, 1] - x[j, 1]; d2 = x[i, 2] - x[j, 2]
        l = (d0 * d0 + d1 * d1 + d2 * d2) ** 0.5 + 1e-12
        c = min(l - gap[k], maxd)
        if c <= 0:
            continue
        s = w[i] + w[j]
        if s == 0:
            continue
        g = c / l / s
        for a in range(3):
            d = x[i, a] - x[j, a]
            x[i, a] -= w[i] * g * d
            x[j, a] += w[j] * g * d


@njit(cache=True, fastmath=True)
def _collide(x, p, w, idx, wt, C0, C1, N, t, thick, mu, on):
    K = idx.shape[1]
    for i in range(len(x)):
        if not on[i] or w[i] == 0:
            continue
        d = 0.0; n0 = n1 = n2 = 0.0; v0 = v1 = v2 = 0.0
        for k in range(K):
            c = idx[i, k]; q = wt[i, k]
            e = 0.0
            for a in range(3):
                pc = C0[c, a] + (C1[c, a] - C0[c, a]) * t
                e += N[c, a] * (x[i, a] - pc)
            d += q * e
            n0 += q * N[c, 0]; n1 += q * N[c, 1]; n2 += q * N[c, 2]
            v0 += q * (C1[c, 0] - C0[c, 0]); v1 += q * (C1[c, 1] - C0[c, 1]); v2 += q * (C1[c, 2] - C0[c, 2])
        pen = thick[i] - d
        if pen <= 0:
            continue
        pen = min(pen, 0.012)
        l = (n0 * n0 + n1 * n1 + n2 * n2) ** 0.5 + 1e-9
        n0 /= l; n1 /= l; n2 /= l
        x[i, 0] += pen * n0; x[i, 1] += pen * n1; x[i, 2] += pen * n2
        # friction against the moving surface
        d0 = x[i, 0] - p[i, 0] - v0; d1 = x[i, 1] - p[i, 1] - v1; d2 = x[i, 2] - p[i, 2] - v2
        dn = d0 * n0 + d1 * n1 + d2 * n2
        d0 -= dn * n0; d1 -= dn * n1; d2 -= dn * n2
        dt = (d0 * d0 + d1 * d1 + d2 * d2) ** 0.5
        if dt > 1e-9:
            f = min(1.0, mu * pen / dt)
            x[i, 0] -= f * d0; x[i, 1] -= f * d1; x[i, 2] -= f * d2


@njit(cache=True, fastmath=True)
def _selfc(x, p, w, P, th, mu):
    for k in range(len(P)):
        i, j = P[k, 0], P[k, 1]
        d0 = x[i, 0] - x[j, 0]; d1 = x[i, 1] - x[j, 1]; d2 = x[i, 2] - x[j, 2]
        l2 = d0 * d0 + d1 * d1 + d2 * d2
        t = th[k]
        if l2 >= t * t or l2 < 1e-16:
            continue
        s = w[i] + w[j]
        if s == 0:
            continue
        l = l2 ** 0.5
        c = (t - l) / l / s
        x[i, 0] += w[i] * c * d0; x[i, 1] += w[i] * c * d1; x[i, 2] += w[i] * c * d2
        x[j, 0] -= w[j] * c * d0; x[j, 1] -= w[j] * c * d1; x[j, 2] -= w[j] * c * d2
        for a in range(3):  # damp the relative slide
            vi = x[i, a] - p[i, a]; vj = x[j, a] - p[j, a]
            m = 0.5 * (vi + vj)
            x[i, a] += mu * (m - vi) if w[i] > 0 else 0.0
            x[j, a] += mu * (m - vj) if w[j] > 0 else 0.0


@njit(cache=True, fastmath=True)
def _belt(x, p, w, cen, R, zc, hw, tight, slope, stick):
    """Pull everything at belt height inside the polar envelope R(theta) * tight; holds it there with friction."""
    n = len(R)
    for i in range(len(x)):
        zb = zc + slope * (x[i, 1] - cen[1])
        e = abs(x[i, 2] - zb)
        if e > hw * 1.6 or w[i] == 0:
            continue
        a = x[i, 0] - cen[0]; b = x[i, 1] - cen[1]
        r = (a * a + b * b) ** 0.5 + 1e-9
        th = np.arctan2(b, a) / (2 * np.pi) * n
        k = int(np.floor(th)); f = th - k
        lim = R[k % n] * (1 - f) + R[(k + 1) % n] * f + tight
        if e > hw:
            lim += (e - hw) / (hw * 0.6) * 0.012   # rounded edge
        if r > lim:
            c = min(r - lim, 0.004)
            x[i, 0] -= a / r * c; x[i, 1] -= b / r * c
            for q in range(3):
                x[i, q] += stick * (p[i, q] - x[i, q]) * (0.5 if q < 2 else 1.0)


@njit(cache=True, fastmath=True)
def _finish(x, p, v, w, dt, damp, vmax):
    for i in range(len(x)):
        for a in range(3):
            if w[i] == 0:
                v[i, a] = 0
                continue
            u = (x[i, a] - p[i, a]) / dt * damp
            v[i, a] = max(-vmax, min(vmax, u))


def bend_data(R2, F):
    """Isometric bending stencils of all inner edges of F. R2 (m,3,2) = each triangle's corners in the flat pattern."""
    def cot(p, q, r):   # at p
        u, v = q - p, r - p
        return (u * v).sum(1) / np.maximum(np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]), 1e-12)
    P = [R2[:, k] for k in range(3)]
    C = np.stack([cot(P[k], P[(k + 1) % 3], P[(k + 2) % 3]) for k in range(3)], 1)
    ar = 0.5 * np.abs((P[1] - P[0])[:, 0] * (P[2] - P[0])[:, 1] - (P[1] - P[0])[:, 1] * (P[2] - P[0])[:, 0])
    e, opp, ca, cb, fa = [], [], [], [], []
    for k in range(3):
        i, j = F[:, k], F[:, (k + 1) % 3]
        e.append(np.stack([i, j], 1)); opp.append(F[:, (k + 2) % 3]); ca.append(C[:, k]); cb.append(C[:, (k + 1) % 3]); fa.append(ar)
    e, opp, ca, cb, fa = np.vstack(e), *map(np.concatenate, (opp, ca, cb, fa))
    sw = e[:, 0] > e[:, 1]
    e[sw] = e[sw][:, ::-1]
    ca[sw], cb[sw] = cb[sw].copy(), ca[sw].copy()
    o = np.lexsort((e[:, 1], e[:, 0]))
    e, opp, ca, cb, fa = e[o], opp[o], ca[o], cb[o], fa[o]
    i = np.nonzero((e[1:] == e[:-1]).all(1))[0]
    j = i + 1
    a, b, c, d = e[i, 0], e[i, 1], opp[i], opp[j]
    K = np.stack([cb[i] + cb[j], ca[i] + ca[j], -(ca[i] + cb[i]), -(ca[j] + cb[j])], 1)
    ok = (a != c) & (b != c) & (a != d) & (b != d) & (c != d) & (a != b)
    return np.stack([a, b, c, d], 1)[ok].astype(np.int64), K[ok], np.maximum(fa[i] + fa[j], 1e-9)[ok]


class Cloth:
    """X2 pattern (m), x start (m), F tris, S sewing pairs, panel ids. density kg/m2, k stretch N/m, bend N*m."""

    def __init__(self, X2, x, F, S, panel, thick=0.0045, density=0.45, k=900.0, bend=6e-5, mu=0.45, self_t=None, h=0.008, gap=None, near=None, comp=1.0):
        self.X2, self.x, self.F, self.S, self.panel = X2, x.astype(np.float64).copy(), F, S.astype(np.int64), panel
        n = len(x)
        self.v = np.zeros_like(self.x)
        ar = 0.5 * np.abs(np.cross(X2[F[:, 1]] - X2[F[:, 0]], X2[F[:, 2]] - X2[F[:, 0]]))
        m = np.zeros(n)
        np.add.at(m, F.ravel(), np.repeat(ar / 3, 3))
        self.w = 1.0 / (np.maximum(m, np.median(m) * 0.5) * density)
        e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0).astype(np.int64)
        self.E, self.L = e, np.linalg.norm(X2[e[:, 0]] - X2[e[:, 1]], axis=1)
        self.R2 = X2[F]
        self.Q, self.K, self.A = bend_data(self.R2, F)
        self.density, self.wmap = density, np.arange(n)
        self.k, self.bend, self.mu, self.comp = k, bend, mu, comp
        self.bscale = np.ones(len(self.Q))
        self.thick = np.full(n, thick)
        self.h = h
        self.st = self_t or h * 0.8
        self.gap = np.zeros(len(S)) if gap is None else gap
        self.near = near if near is not None else np.zeros(n, bool)
        self.on = np.ones(n, bool)
        self.belts, self.pins = [], None
        self.g = 9.81

    @classmethod
    def worn(cls, x, F, R2, X2, panel, **kw):
        """A cloth that is already sewn and already on the body: rest shape from per-triangle pattern corners R2."""
        c = cls(X2, x, F, np.zeros((0, 2), np.int64), panel, **kw)
        ar = 0.5 * np.abs((R2[:, 1, 0] - R2[:, 0, 0]) * (R2[:, 2, 1] - R2[:, 0, 1]) - (R2[:, 1, 1] - R2[:, 0, 1]) * (R2[:, 2, 0] - R2[:, 0, 0]))
        m = np.zeros(len(x)); np.add.at(m, F.ravel(), np.repeat(ar / 3, 3))
        c.w = 1.0 / (np.maximum(m, np.median(m) * 0.5) * c.density)
        e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
        l = np.concatenate([np.linalg.norm(R2[:, a] - R2[:, b], axis=1) for a, b in ((0, 1), (1, 2), (2, 0))])
        u, inv = np.unique(e, axis=0, return_inverse=True)
        c.E, c.L = u.astype(np.int64), np.bincount(inv.ravel(), l) / np.bincount(inv.ravel())
        c.R2 = R2
        c.Q, c.K, c.A = bend_data(R2, F)
        c.bscale = np.ones(len(c.Q))
        return c

    def weld(self, gap0=True):
        """Merge the sewn vertices for good (call once the seams have closed)."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        n = len(self.x)
        s = self.S[self.gap <= 0]
        c = connected_components(coo_matrix((np.ones(len(s)), (s[:, 0], s[:, 1])), (n, n)), directed=False)[1]
        m = c.max() + 1
        cnt = np.bincount(c, minlength=m).astype(float)
        mean = lambda q: np.stack([np.bincount(c, q[:, k], m) / cnt for k in range(q.shape[1])], 1)
        self.x, self.v = mean(self.x), mean(self.v)
        mass = np.where(self.w > 0, 1 / np.maximum(self.w, 1e-12), 0)
        ms = np.bincount(c, mass, m)
        self.w = np.where(ms > 0, 1 / np.maximum(ms, 1e-12), 0)
        rep = np.zeros(m, np.int64)
        rep[c] = np.arange(n)
        self.X2, self.panel, self.near = self.X2[rep], self.panel[rep], np.bincount(c, self.near, m) > 0
        self.thick, self.on = self.thick[rep], self.on[rep]
        e = np.sort(c[self.E], 1)
        u, inv = np.unique(e, axis=0, return_inverse=True)
        self.L = np.bincount(inv.ravel(), self.L) / np.bincount(inv.ravel())
        self.E = u.astype(np.int64)
        self.F = c[self.F]
        self.Q, self.K, self.A = bend_data(self.R2, self.F)
        self.bscale = np.ones(len(self.Q))
        k = self.gap > 0
        self.S, self.gap = c[self.S[k]].astype(np.int64), self.gap[k]
        self.wmap = c
        return c

    def pairs(self, margin):
        P = cKDTree(self.x).query_pairs(self.st + margin, output_type="ndarray")
        if not len(P):
            return P.astype(np.int64), np.zeros(0)
        same = self.panel[P[:, 0]] == self.panel[P[:, 1]]
        d = np.linalg.norm(self.X2[P[:, 0]] - self.X2[P[:, 1]], axis=1)
        keep = np.where(same, d > 1.7 * self.st, ~(self.near[P[:, 0]] & self.near[P[:, 1]]))
        P = P[keep].astype(np.int64)
        return P, np.full(len(P), self.st)

    def run(self, frames, collider, sub=16, dt=1 / 60, g=None, sew_speed=0.6, damp=0.996, selfc=True, coll2=None, log=None, vmax=2.5, mu=None):
        """collider(f) -> (points, normals) at frame f (0..frames)."""
        g = self.g if g is None else g
        mu = self.mu if mu is None else mu
        h = dt / sub
        C0, N0 = collider(0)
        for f in range(frames):
            C1, N1 = collider(f + 1)
            t = cKDTree(C1)
            dist, idx = t.query(self.x, k=3, workers=4)
            wt = 1 / (dist + 1e-3) ** 2
            wt /= wt.sum(1, keepdims=True)
            dmin = dist[:, 0]
            on = self.on & (dmin < 0.06)
            P, th = self.pairs(0.004) if selfc else (np.zeros((0, 2), np.int64), np.zeros(0))
            order = np.argsort(self.x[self.E, 2].sum(1)).astype(np.int64)
            ab = self.A / 3.0 / self.bend / h ** 2 / self.bscale
            for s in range(sub):
                p = self.x.copy()
                self.v[:, 2] -= g * h * (self.w > 0)
                self.x += self.v * h
                if self.pins is not None:
                    ids, target = self.pins
                    tt = target(f + (s + 1) / sub)
                    self.x[ids] = tt
                if len(self.S):
                    _sew(self.x, self.w, self.S, self.gap, sew_speed * h)
                _bend(self.x, self.w, self.Q, self.K, ab)
                _stretch(self.x, self.w, self.E, self.L, 1 / self.k / h ** 2, order, bool(s & 1), self.comp)
                _stretch(self.x, self.w, self.E, self.L, 1 / self.k / h ** 2, order, not (s & 1), self.comp)
                for b in self.belts:
                    k = min(1.0, max(0.0, (f + s / sub - b["f0"]) / b["frames"]))
                    if f + s / sub >= b["f0"]:
                        _belt(self.x, p, self.w, b["cen"], b["R"], b["z"], b["hw"], b["open"] * (1 - k) + b["tight"] * k, b.get("slope", 0.0), b.get("stick", 0.5))
                if len(P):
                    _selfc(self.x, p, self.w, P, th, 0.08)
                _collide(self.x, p, self.w, idx, wt, C0, C1, N1, (s + 1) / sub, self.thick, mu, on) if len(C0) == len(C1) else None
                if self.pins is not None:
                    self.x[ids] = tt
                _finish(self.x, p, self.v, self.w, h, damp, vmax)
            C0 = C1
            if log and (f % log == 0 or f == frames - 1):
                l = np.linalg.norm(self.x[self.E[:, 0]] - self.x[self.E[:, 1]], axis=1) / self.L
                sg = np.linalg.norm(self.x[self.S[:, 0]] - self.x[self.S[:, 1]], axis=1).max() if len(self.S) else 0
                print(f"  f{f:4d} v {np.abs(self.v).mean():.4f} stretch p50 {np.median(l):.3f} p99 {np.percentile(l, 99):.3f} sew max {sg * 1000:.1f} mm z {self.x[:, 2].min():.3f}..{self.x[:, 2].max():.3f}", flush=True)

"""Flat pattern pieces -> triangle meshes with matching seams, ready to be sewn by cloth.py."""
import numpy as np
from scipy.spatial import Delaunay, cKDTree


def resample(p, n):
    p = np.asarray(p, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, s[-1], n + 1)
    return np.stack([np.interp(t, s, p[:, k]) for k in range(p.shape[1])], 1)


def plen(p):
    return np.linalg.norm(np.diff(np.asarray(p, float), axis=0), axis=1).sum()


def inside(poly, q):
    x, y = q[:, 0], q[:, 1]
    a, b = poly, np.roll(poly, -1, 0)
    c = np.zeros(len(q), bool)
    for (x0, y0), (x1, y1) in zip(a, b):
        if y0 == y1:
            continue
        m = (y0 > y) != (y1 > y)
        c ^= m & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return c


class Garment:
    """Panels: name -> list of (edge name, polyline) going round counter-clockwise (outside of the cloth up)."""

    def __init__(self, h=0.008, seed=1):
        self.h, self.P, self.seams, self.rng = h, {}, [], np.random.default_rng(seed)

    def panel(self, name, edges, place):
        self.P[name] = {"edges": [(n, np.asarray(p, float)) for n, p in edges], "place": place}

    def sew(self, a, b, rev=True, gap=0.0, kind="seam"):
        """a, b = (panel, edge). rev: the edges run in opposite directions (the normal case)."""
        self.seams.append((a, b, rev, gap, kind))

    def build(self):
        h = self.h
        n = {(p, e): max(2, int(round(plen(q) / h))) for p, d in self.P.items() for e, q in d["edges"]}
        for _ in range(4):
            for a, b, *_r in self.seams:
                n[a] = n[b] = max(n[a], n[b])
        X2, X, F, pid, self.edge = [], [], [], [], {}
        off = 0
        self.names = list(self.P)
        for k, (p, d) in enumerate(self.P.items()):
            B, idx = [], 0
            tot = sum(n[(p, e)] for e, _ in d["edges"])
            for e, q in d["edges"]:
                m = n[(p, e)]
                r = resample(q, m)
                self.edge[(p, e)] = off + (idx + np.arange(m + 1)) % tot
                B.append(r[:-1])
                idx += m
            B = np.vstack(B)
            lo, hi = B.min(0), B.max(0)
            gy = np.arange(lo[1], hi[1] + h, h * 0.866)
            pts = [np.stack([np.arange(lo[0] - h, hi[0] + h, h) + (h / 2 if i % 2 else 0), np.full(len(np.arange(lo[0] - h, hi[0] + h, h)), y)], 1) for i, y in enumerate(gy)]
            pts = np.vstack(pts) + self.rng.normal(0, h * 0.09, (sum(map(len, pts)), 2))
            pts = pts[inside(B, pts)]
            pts = pts[cKDTree(resample(np.vstack([B, B[:1]]), len(B) * 3)).query(pts)[0] > h * 0.62]
            V = np.vstack([B, pts])
            T = Delaunay(V).simplices
            c = V[T].mean(1)
            T = T[inside(B, c)]
            ar = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
            T = T[np.abs(ar) > 1e-3 * h * h]
            ar = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
            T[ar < 0] = T[ar < 0][:, ::-1]
            X2.append(V)
            X.append(np.asarray(d["place"](V)))
            F.append(T + off)
            pid.append(np.full(len(V), k))
            d["n"] = (off, off + len(V))
            off += len(V)
        self.X2, self.X, self.F, self.pid = np.vstack(X2), np.vstack(X), np.vstack(F).astype(np.int64), np.concatenate(pid)
        S, gap, sk = [], [], []
        for a, b, rev, g, kind in self.seams:
            i, j = self.edge[a], self.edge[b]
            j = j[::-1] if rev else j
            S.append(np.stack([i, j], 1))
            gap.append(np.full(len(i), g))
        self.S = np.vstack(S) if S else np.zeros((0, 2), np.int64)
        self.gap = np.concatenate(gap) if S else np.zeros(0)
        near = np.zeros(len(self.X2), bool)
        for k, name in enumerate(self.names):
            a, b = self.P[name]["n"]
            s = self.S[(self.S >= a) & (self.S < b)]
            if len(s):
                near[a:b] = cKDTree(self.X2[np.unique(s)]).query(self.X2[a:b])[0] < 1.6 * h
        self.near = near
        return self

    def welded(self, x):
        """(x, F, map old->new) with sewn vertices merged at their mean."""
        n = len(x)
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        s = self.S[self.gap <= 0]
        c = connected_components(coo_matrix((np.ones(len(s)), (s[:, 0], s[:, 1])), (n, n)), directed=False)[1]
        m = c.max() + 1
        y = np.zeros((m, x.shape[1]))
        cnt = np.zeros(m)
        np.add.at(y, c, x)
        np.add.at(cnt, c, 1)
        return y / cnt[:, None], c[self.F], c


# ---------------------------------------------------------------- shapes
def arc(p0, p1, sag, n=24):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    t = np.linspace(0, 1, n)[:, None]
    d = p1 - p0
    nrm = np.array([-d[1], d[0]]) / (np.linalg.norm(d) + 1e-9)
    return p0 + d * t + nrm * sag * 4 * t * (1 - t)


def tube_place(c0, c1, r0, r1, up, side, L, U0=None):
    """Panel (u around, v along) -> a cone from c0 to c1; u = 0 on the `up` side, positive u towards `side`."""
    c0, c1, up, side = map(lambda q: np.asarray(q, float), (c0, c1, up, side))
    d = (c1 - c0) / np.linalg.norm(c1 - c0)
    up = up - d * (up @ d)
    up /= np.linalg.norm(up)
    side = side - d * (side @ d) - up * (side @ up)
    side /= np.linalg.norm(side)

    def f(q):
        t = np.clip(q[:, 1] / L, -0.2, 1.2)[:, None]
        r = r0 + (r1 - r0) * t
        a = q[:, :1] / r
        return c0 + d * q[:, 1:2] + r * (np.cos(a) * up + np.sin(a) * side)
    return f


def limb_place(P, r0, r1, up, side, L, v0=0.0, smooth=0.05):
    """Like tube_place, but along a bent limb: P = joints (polyline); the panel's v starts v0 along it."""
    P = np.asarray(P, float)
    Q = resample(np.vstack([P, P[-1] + (P[-1] - P[-2]) * 0.6]), 200)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
    k = max(1, int(smooth / (s[-1] / 200)))
    pad = np.vstack([Q[:1] - (Q[1] - Q[0]) * np.arange(k, 0, -1)[:, None], Q, Q[-1:] + (Q[-1] - Q[-2]) * np.arange(1, k + 1)[:, None]])
    ker = np.ones(2 * k + 1) / (2 * k + 1)
    Q = np.stack([np.convolve(pad[:, c], ker, "valid") for c in range(3)], 1)
    T = np.gradient(Q, s, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    up, side = np.asarray(up, float), np.asarray(side, float)

    def f(q):
        v = q[:, 1] + v0
        c = np.stack([np.interp(v, s, Q[:, a]) for a in range(3)], 1) + np.minimum(v, 0)[:, None] * T[0]
        t = np.stack([np.interp(v, s, T[:, a]) for a in range(3)], 1)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        u = up - t * (t @ up)[:, None]
        u /= np.linalg.norm(u, axis=1, keepdims=True)
        w = np.cross(t, u)
        w *= np.sign((w * side).sum(1).mean())
        r = (r0 + (r1 - r0) * np.clip(q[:, 1] / L, 0, 1))[:, None]
        a = q[:, :1] / r
        return c + r * (np.cos(a) * u + np.sin(a) * w)
    return f

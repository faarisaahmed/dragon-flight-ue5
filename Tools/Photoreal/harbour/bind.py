"""What holds things together: rope that follows the real section of the wood it is wound round. The loop of a tight turn is the convex hull of everything it
goes round, cut by the plane of the turn, so it cannot hover and cannot cut in. Used by hb.lash, hb.seizing and hb.hoop."""
import numpy as np

SOFT = ("Rope", "pl_", "Net", "Trodden", "Mud", "Muck", "Turf", "Water", "Hair", "Mat", "LogEnd", "EndGrain", "LogCut", "Hay", "Straw", "Moss", "Peat", "DryCod", "StockFish", "_Cod", "DryHerring", "Real", "Sail", "Skin", "Grey", "Basalt", "Gneiss", "Fieldstone", "Tar_")
_C = {}
LOG = []                                                                      # what had to be guessed, or does not touch


def norm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def _facts(q):
    k = id(q[0])
    f = _C.get(k)
    if f is None or f[0] is not q[0]:
        p = q[0].astype(float); s = p[:: max(1, len(p) // 1500)]; m = s.mean(0)
        w, v = np.linalg.eigh(np.cov((s - m).T) + np.eye(3) * 1e-12)
        f = _C[k] = (q[0], p.min(0), p.max(0), v[:, 2], np.sqrt(max(w[1], 0)) / np.sqrt(w[2] + 1e-12))
    return f


def wood(g, c, R):
    """solid parts whose box comes within R of c: [(material, part, facts)]"""
    out = []
    for m, ps in g.p.items():
        if any(s in m for s in SOFT):
            continue
        for q in ps:
            if len(q[0]) < 8:
                continue
            f = _facts(q)
            if (f[1] < c + R).all() and (f[2] > c - R).all():
                out.append((m, q, f))
    return out


def cut(q, c, n, R):
    """points where the plane (c, n) cuts part q, within R of c"""
    P = q[0].astype(float) - c; h = P @ n; T = q[4]
    a = h[T]; k = (a.min(1) < 0) & (a.max(1) >= 0); T, a = T[k], a[k]
    if not len(T):
        return np.zeros((0, 3))
    o = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        s = (a[:, i] < 0) != (a[:, j] < 0); t = a[s, i] / (a[s, i] - a[s, j])
        o.append(P[T[s, i]] * (1 - t)[:, None] + P[T[s, j]] * t[:, None])
    o = np.concatenate(o)
    return o[np.linalg.norm(o, axis=1) < R] + c


def hull(p):
    """convex hull, counter-clockwise (monotone chain)"""
    p = np.unique(np.round(p, 6), axis=0)
    if len(p) < 3:
        return p
    def half(v):
        o = []
        for x in v:
            while len(o) > 1 and (o[-1][0] - o[-2][0]) * (x[1] - o[-2][1]) - (o[-1][1] - o[-2][1]) * (x[0] - o[-2][0]) <= 0:
                o.pop()
            o.append(x)
        return o[:-1]
    return np.array(half(p) + half(p[::-1]))


def loop(p, off, n=40, th0=0.0):
    """the hull of p pushed out by off, as n points at even angles seen from its middle (closed: first is not repeated). Corners come out round."""
    h = hull(p); a = np.linspace(0, 2 * np.pi, 24, endpoint=False); d = np.stack([np.cos(a), np.sin(a)], 1) * off
    h = hull((h[:, None] + d[None]).reshape(-1, 2)); c = (h.min(0) + h.max(0)) / 2; q = h - c; an = np.arctan2(q[:, 1], q[:, 0]); o = np.argsort(an); an, q = an[o], q[o]
    t = th0 + np.linspace(0, 2 * np.pi, n, endpoint=False); t_ = np.mod(t + np.pi, 2 * np.pi) - np.pi
    i = np.searchsorted(an, t_) % len(an); A, B = q[i - 1], q[i]; u = np.stack([np.cos(t_), np.sin(t_)], 1)                                     # ray against the edge A-B
    e = B - A; k = u[:, 0] * -e[:, 1] + u[:, 1] * e[:, 0]; k = np.where(np.abs(k) < 1e-12, 1e-12, k); r = (A[:, 0] * -e[:, 1] + A[:, 1] * e[:, 0]) / k
    return c + u * r[:, None]


def span(q, f, c):
    """how far part q reaches along its axis from c, ends left off"""
    h = (q[0].astype(float) - c) @ f[3]; return h.min() + .012, h.max() - .012


def pole(g, c, ax, reach, taken=None, tol=.90, r=.05):
    """the part near c that runs along ax: (part, facts, its section nearest to c)"""
    best, bd = None, 1e9
    for m, q, f in wood(g, c, reach):
        if q is taken or f[4] > .45 or abs(f[3] @ ax) < tol:
            continue
        lo, hi = span(q, f, c); t = np.clip(0, lo, hi)
        if abs(t) > reach:
            continue
        s = cut(q, c + f[3] * t, f[3], reach)
        if len(s) < 5:
            continue
        d = np.linalg.norm(s.mean(0) - c) + .6 * r * (1 - abs(f[3] @ ax)) / (1 - tol)
        if d < bd:
            best, bd = (q, f, s), d
    return best


def wind(L, turns, closed=0):
    """loops (k, n, 3) joined to one running line"""
    k, n = L.shape[:2]; t = np.linspace(0, 1, n, endpoint=False)[None, :, None]; N = np.concatenate([L[1:], L[-1:]]); return (L * (1 - t) + N * t).reshape(-1, 3)


def rail(g, a, b, dirn, r, bite=.004, reach=.16, full=False):
    """A pole a-b of radius r, pushed along dirn until it lies on the wood it crosses: returns a, b moved. It rests on the two crossings that hold it.
    Start it clear of the wood, on the side it comes from; what lies behind the start is left alone. full: also (where along the pole, how far short of the wood) for the other crossings."""
    a, b, d = np.asarray(a, float), np.asarray(b, float), norm(np.asarray(dirn, float)); ax = norm(b - a); d = norm(d - ax * (d @ ax)); w = np.cross(ax, d); L = np.linalg.norm(b - a); X, S = [], []
    for m, q, f in wood(g, (a + b) / 2, L / 2 + reach):
        P = q[0].astype(float)
        if abs(f[3] @ ax) > .985 and f[4] < .3:
            continue
        T = q[4]; P = P[T].reshape(-1, 3, 3) if len(T) < 60000 else P[T[::3]]; P = np.concatenate([P[:, 0], (P[:, 0] + P[:, 1]) / 2, (P[:, 1] + P[:, 2]) / 2, (P[:, 0] + P[:, 2]) / 2, P.mean(1)]); v = P - a; x, l, s = v @ ax, v @ w, v @ d; k = (np.abs(l) < r * .98) & (x > -.02) & (x < L + .02) & (s > -r) & (s < reach + r)
        if k.sum() > 3:
            s_ = (s[k] - np.sqrt(r * r - l[k] ** 2)).min()
            if s_ > .01:
                X.append(x[k].mean()); S.append(s_)
    if not X:
        LOG.append(f"rail at {np.round((a + b) / 2, 2)}: nothing to lie on"); print("[bind]", LOG[-1], flush=True); return (a, b, [], []) if full else (a, b)
    X, S = np.array(X), np.array(S) + bite; o = np.argsort(X); X, S = X[o], S[o]; i = np.cumsum(np.r_[0, np.diff(X) > .15]); X, S = np.array([X[i == j].mean() for j in range(i[-1] + 1)]), np.array([S[i == j].min() for j in range(i[-1] + 1)]); best = None      # tines and laths at one post count as one
    if len(X) == 1:
        return (a + d * S[0], b + d * S[0], X, 0 * X) if full else (a + d * S[0], b + d * S[0])
    for i in range(len(X)):
        for j in range(i):
            k = (S[i] - S[j]) / (X[i] - X[j]); t = S[i] + k * (X - X[i]); over = np.maximum(t - S, 0).max(); c = over * 20 + np.maximum(S - t, 0).sum()
            if best is None or c < best[0]:
                best = (c, S[i] - k * X[i], k)
    t = best[1] + best[2] * X; p, q = a + d * best[1], b + d * (best[1] + best[2] * L)
    return (p, q, X, np.clip(S - t, 0, .07)) if full else (p, q)

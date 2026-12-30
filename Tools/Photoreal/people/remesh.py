"""Even triangles for a sewn garment, laid out in its flat pattern: borders and seams are resampled at one spacing (both sides of a seam get the
same points), the inside is filled with a regular grid. No slivers, straight grain, clean hems; everything else is read off the dense drape."""
import numpy as np
from scipy.spatial import Delaunay, cKDTree

EPS = 1e-6


def split_uv(F, uv, pid):
    """Vertices of the pattern: one per (3D vertex, panel, place in the pattern). Returns uv-vertex positions, their 3D vertex, their panel, faces."""
    k = np.column_stack([F.ravel(), np.repeat(pid, 3), np.round(uv.reshape(-1, 2) / 2e-5).astype(np.int64)])
    u, i, inv = np.unique(k, axis=0, return_index=True, return_inverse=True)
    return uv.reshape(-1, 2)[i], u[:, 0], u[:, 1], inv.reshape(-1, 3)


def border(F):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    _, inv, c = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    return e[c[inv.ravel()] == 1]


def loops(e):
    """Directed border edges -> closed loops of vertex ids."""
    nxt = {}
    for a, b in e:
        nxt.setdefault(int(a), []).append(int(b))
    out = []
    while nxt:
        a = next(iter(nxt)); l = [a]; v = a
        while True:
            q = nxt[v]; w = q.pop()
            if not q:
                del nxt[v]
            if w == a or w not in nxt:
                break
            l.append(w); v = w
        if len(l) > 2:
            out.append(l)
    return out


def inside(P, segs):
    """Even-odd test against segments (n,2,2)."""
    a, b = segs[:, 0], segs[:, 1]
    r = np.zeros(len(P), bool)
    for k in range(0, len(P), 2000):
        p = P[k:k + 2000, None]
        c = (a[None, :, 1] > p[..., 1]) != (b[None, :, 1] > p[..., 1])
        x = a[None, :, 0] + (p[..., 1] - a[None, :, 1]) * (b - a)[None, :, 0] / np.where(np.abs((b - a)[None, :, 1]) < 1e-15, 1e-15, (b - a)[None, :, 1])
        r[k:k + 2000] = ((c & (p[..., 0] < x)).sum(1) % 2) == 1
    return r


def locate(q, X, F):
    """For points q in the plane the triangle of (X, F) they lie in and the barycentrics (nearest one when outside)."""
    c = X[F].mean(1); t = cKDTree(c); n = min(24, len(F)); _, i = t.query(q, k=n)
    a, b, d = (X[F[i][..., k]] for k in range(3)); e1, e2, w = b - a, d - a, q[:, None] - a
    det = e1[..., 0] * e2[..., 1] - e1[..., 1] * e2[..., 0]; det = np.where(np.abs(det) < 1e-14, 1e-14, det)
    v = (w[..., 0] * e2[..., 1] - w[..., 1] * e2[..., 0]) / det; z = (e1[..., 0] * w[..., 1] - e1[..., 1] * w[..., 0]) / det
    B = np.stack([1 - v - z, v, z], -1); m = B.min(-1); k = m.argmax(1); r = np.arange(len(q))
    B = np.clip(B[r, k], 0, None); return i[r, k], B / B.sum(1, keepdims=True)


def remesh(F, uv, pid, A, h, corner=38, size=None):
    """F (m,3), uv (m,3,2) in metres, pid (m,), A dict of per-vertex arrays. size(uv, panel) -> factor on h (optional).
    Returns F2, uv2, pid2, A2, edge kind per new border vertex is left to the caller (border(F2))."""
    U, V, P, T = split_uv(F, uv, pid)
    e = border(T); L = loops(e)
    # corners and branch points
    fe = np.unique(np.sort(V[e], 1), axis=0); deg = np.bincount(fe.ravel(), minlength=V.max() + 1); J = set(np.nonzero((deg != 2) & (deg > 0))[0].tolist())
    for l in L:
        p = U[l]; a, b = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p; ang = np.degrees(np.abs((np.arctan2(b[:, 1], b[:, 0]) - np.arctan2(a[:, 1], a[:, 0]) + np.pi) % (2 * np.pi) - np.pi))
        J |= {int(V[l[i]]) for i in np.nonzero(ang > corner)[0]}
        if not any(int(V[i]) in J for i in l):
            J.add(int(V[min(l, key=lambda i: V[i])]))
    keys = list(A); new = {k: [] for k in keys}; ids, chain = {}, {}; n = 0

    def put(vals):
        nonlocal n
        for k in keys:
            new[k].append(vals[k])
        n += len(vals[keys[0]]); return np.arange(n - len(vals[keys[0]]), n)
    polys = {}
    for l in L:
        br = [i for i, v in enumerate(l) if int(V[v]) in J]; l = l[br[0]:] + l[:br[0]] + [l[br[0]]]; br = [i for i, v in enumerate(l) if int(V[v]) in J]
        loop_id, loop_uv = [], []
        for a, b in zip(br[:-1], br[1:]):
            c = l[a:b + 1]; v3 = tuple(int(q) for q in V[c]); rev = v3[::-1] < v3; key = v3[::-1] if rev else v3
            p = U[c]; s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
            if key not in chain:
                vv = np.array(key); f = 1.0 if size is None else float(size(p.mean(0), int(P[c[0]]))); m = max(1, int(round(s[-1] / (h * f)))); t = np.linspace(0, 1, m + 1); w = (s / max(s[-1], 1e-9)); w = 1 - w[::-1] if rev else w
                j = np.clip(np.searchsorted(w, t, side="right") - 1, 0, len(vv) - 2); g = np.clip((t - w[j]) / np.maximum(w[j + 1] - w[j], 1e-12), 0, 1)
                vals = {k: A[k][vv[j]] * (1 - g).reshape(-1, *[1] * (A[k].ndim - 1)) + A[k][vv[j + 1]] * g.reshape(-1, *[1] * (A[k].ndim - 1)) for k in keys}
                q = np.zeros(m + 1, int)
                for z in (0, m):
                    if vv[-1 if z else 0] not in ids:
                        ids[vv[-1 if z else 0]] = put({k: vals[k][z:z + 1] for k in keys})[0]
                    q[z] = ids[vv[-1 if z else 0]]
                if m > 1:
                    q[1:m] = put({k: vals[k][1:m] for k in keys})
                chain[key] = (q, t)
            q, t = chain[key]
            if rev:
                q, t = q[::-1], 1 - t[::-1]
            pt = np.stack([np.interp(t * s[-1], s, p[:, 0]), np.interp(t * s[-1], s, p[:, 1])], 1)
            loop_id += list(q[:-1]); loop_uv += list(pt[:-1])
        if len(loop_id) > 2:
            polys.setdefault(int(P[l[0]]), []).append((np.array(loop_id), np.array(loop_uv)))
    F2, uv2, pid2 = [], [], []; miss = 0
    for p, ls in polys.items():
        seg = np.vstack([np.stack([q, np.roll(q, -1, 0)], 1) for _, q in ls]); Bu = np.vstack([q for _, q in ls]); Bi = np.concatenate([i for i, _ in ls]); lo, hi = Bu.min(0), Bu.max(0)
        f = 1.0 if size is None else float(size(0.5 * (lo + hi), p)); hh = h * f
        gx, gy = np.arange(lo[0], hi[0] + hh, hh), np.arange(lo[1], hi[1] + hh, hh * 0.866); G = np.stack(np.meshgrid(gx, gy), -1); G[1::2, :, 0] += hh / 2; G = G.reshape(-1, 2)
        d = np.linalg.norm(seg[:, 1] - seg[:, 0], axis=1); k = np.maximum(1, np.ceil(d / (0.25 * hh)).astype(int)); dense = np.vstack([a + (b - a) * np.linspace(0, 1, m + 1)[:, None] for (a, b), m in zip(seg, k)])
        G = G[(cKDTree(dense).query(G)[0] > 0.62 * hh)]; G = G[inside(G, seg)]
        pf = np.nonzero(pid == p)[0]; ti, ba = locate(G, U, T[pf]) if len(G) else (np.zeros(0, int), np.zeros((0, 3))); fv = V[T[pf][ti]]
        gi = put({k: np.einsum("nk,nk...->n...", ba, A[k][fv]) for k in keys}) if len(G) else np.zeros(0, int)
        X = np.vstack([Bu, G]); I = np.concatenate([Bi, gi]); jit = 1e-7 * np.random.default_rng(1).standard_normal(X.shape); D = Delaunay(X + jit).simplices
        cen = X[D].mean(1); D = D[inside(cen, seg)]; a = X[D]; cr = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0]); D = D[np.abs(cr) > 1e-9]; cr = cr[np.abs(cr) > 1e-9]
        old = U[T[pf]]; so = np.sign(np.median((old[:, 1, 0] - old[:, 0, 0]) * (old[:, 2, 1] - old[:, 0, 1]) - (old[:, 1, 1] - old[:, 0, 1]) * (old[:, 2, 0] - old[:, 0, 0]))); D = np.where((np.sign(cr) != so)[:, None], D[:, ::-1], D)
        # every border step must be there
        have = set(map(tuple, np.sort(np.concatenate([D[:, [0, 1]], D[:, [1, 2]], D[:, [2, 0]]]), 1).tolist())); o = 0
        for i, _ in ls:
            m = len(i); miss += sum(tuple(sorted((o + j, o + (j + 1) % m))) not in have for j in range(m)); o += m
        q = I[D]; ok = (q[:, 0] != q[:, 1]) & (q[:, 1] != q[:, 2]) & (q[:, 0] != q[:, 2]); F2.append(q[ok]); uv2.append(X[D][ok]); pid2.append(np.full(ok.sum(), p))
    A2 = {k: np.concatenate(new[k]) for k in keys}
    if miss:
        print(f"   remesh: {miss} border steps missing", flush=True)
    return np.concatenate(F2), np.concatenate(uv2), np.concatenate(pid2), A2

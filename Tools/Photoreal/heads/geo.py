"""Numpy/numba geometry: OBJ loading, rasterising, sampling. (run with Data/Photoreal/_cache/heads/venv/bin/python)"""
import numpy as np
from numba import njit, prange


def load_obj(p, zup=True):
    v, vt, f, ft = [], [], [], []
    for l in open(p, errors="ignore"):
        if l.startswith("v "): v.append(l.split()[1:4])
        elif l.startswith("vt "): vt.append(l.split()[1:3])
        elif l.startswith("f "):
            q = [x.split("/") for x in l.split()[1:]]
            a = [int(x[0]) - 1 for x in q]; b = [int(x[1]) - 1 if len(x) > 1 and x[1] else 0 for x in q]
            for i in range(1, len(a) - 1): f.append((a[0], a[i], a[i + 1])); ft.append((b[0], b[i], b[i + 1]))
    v = np.array(v, "f8")
    if zup: v = np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)
    return v, np.array(vt, "f8"), np.array(f), np.array(ft)


def vnormals(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for i in range(3): np.add.at(N, F[:, i], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-20)


def tri(F): return np.vstack([F[:, [0, 1, 2]], F[:, [0, 2, 3]]])


@njit(cache=True)
def _rast(P, Z, H, W, tid, bw, zb):
    """P (n,3,2) pixel coords; Z (n,3) depth (smaller wins). Fills triangle id and barycentrics."""
    for t in range(len(P)):
        x0, y0, x1, y1, x2, y2 = P[t, 0, 0], P[t, 0, 1], P[t, 1, 0], P[t, 1, 1], P[t, 2, 0], P[t, 2, 1]
        d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(d) < 1e-12: continue
        xa, xb = int(max(0, np.floor(min(x0, x1, x2)))), int(min(W - 1, np.ceil(max(x0, x1, x2))))
        ya, yb = int(max(0, np.floor(min(y0, y1, y2)))), int(min(H - 1, np.ceil(max(y0, y1, y2))))
        for y in range(ya, yb + 1):
            for x in range(xa, xb + 1):
                a = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / d
                b = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / d
                c = 1 - a - b
                if a < -1e-6 or b < -1e-6 or c < -1e-6: continue
                z = a * Z[t, 0] + b * Z[t, 1] + c * Z[t, 2]
                if z < zb[y, x]:
                    zb[y, x] = z; tid[y, x] = t; bw[y, x, 0] = a; bw[y, x, 1] = b; bw[y, x, 2] = c


def rasterise(P2, Z, H, W):
    tid = np.full((H, W), -1, "i4"); bw = np.zeros((H, W, 3), "f4"); zb = np.full((H, W), 1e30)
    _rast(P2.astype("f8"), Z.astype("f8"), H, W, tid, bw, zb)
    return tid, bw, zb


def ortho(V, F, az, ctr, half, res=700, shade=None):
    """Orthographic clay picture from azimuth az (0 = front, -Y). Returns image, tid, bw."""
    a = np.radians(az); r = np.array([np.cos(a), np.sin(a), 0]); f = np.array([-np.sin(a), np.cos(a), 0]); u = np.array([0, 0, 1.])
    q = V - ctr
    x = (q @ r / half * .5 + .5) * res; y = (.5 - q @ u / half * .5) * res; z = q @ f
    tid, bw, zb = rasterise(np.stack([x, y], -1)[F], z[F], res, res)
    N = vnormals(V, F); m = tid >= 0; T = F[tid[m]]
    n = (N[T] * bw[m][..., None]).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    L = -f * .75 + r * .45 + u * .5; L /= np.linalg.norm(L)
    im = np.full((res, res, 3), .25); s = np.clip(n @ L, 0, 1)[:, None] * .85 + .1
    im[m] = s if shade is None else s * (shade[T] * bw[m][..., None]).sum(1)
    return (np.clip(im, 0, 1) ** .7 * 255).astype("u1"), tid, bw


@njit(parallel=True, cache=True)
def _closest(Q, V, F, cand, out, outt, outb):
    """Closest point on candidate triangles."""
    for i in prange(len(Q)):
        best = 1e30; p = Q[i]
        for k in range(cand.shape[1]):
            t = cand[i, k]
            a, b, c = V[F[t, 0]], V[F[t, 1]], V[F[t, 2]]
            ab, ac, ap = b - a, c - a, p - a
            d1, d2 = (ab * ap).sum(), (ac * ap).sum()
            if d1 <= 0 and d2 <= 0: u, v, w = 1., 0., 0.
            else:
                bp = p - b; d3, d4 = (ab * bp).sum(), (ac * bp).sum()
                cp = p - c; d5, d6 = (ab * cp).sum(), (ac * cp).sum()
                vc = d1 * d4 - d3 * d2; vb = d5 * d2 - d1 * d6; va = d3 * d6 - d5 * d4
                if d3 >= 0 and d4 <= d3: u, v, w = 0., 1., 0.
                elif vc <= 0 and d1 >= 0 and d3 <= 0: v = d1 / (d1 - d3 + 1e-30); u = 1 - v; w = 0.
                elif d6 >= 0 and d5 <= d6: u, v, w = 0., 0., 1.
                elif vb <= 0 and d2 >= 0 and d6 <= 0: w = d2 / (d2 - d6 + 1e-30); u = 1 - w; v = 0.
                elif va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0: w = (d4 - d3) / ((d4 - d3) + (d5 - d6) + 1e-30); v = 1 - w; u = 0.
                else:
                    dn = 1 / (va + vb + vc + 1e-30); v = vb * dn; w = vc * dn; u = 1 - v - w
            q = u * a + v * b + w * c; d = ((q - p) ** 2).sum()
            if d < best:
                best = d; out[i] = q; outt[i] = t; outb[i, 0] = u; outb[i, 1] = v; outb[i, 2] = w


class Surf:
    def __init__(self, V, F):
        from scipy.spatial import cKDTree
        self.V, self.F = V.astype("f8"), F.astype("i8")
        self.N = vnormals(self.V, self.F)
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); self.fn = fn / (np.linalg.norm(fn, axis=1, keepdims=True) + 1e-20)
        self.tree = cKDTree(self.V[self.F].mean(1))

    def closest(self, Q, k=24):
        _, c = self.tree.query(Q, k=k, workers=8)
        o = np.zeros((len(Q), 3)); t = np.zeros(len(Q), "i8"); b = np.zeros((len(Q), 3))
        _closest(np.ascontiguousarray(Q.astype("f8")), self.V, self.F, c.astype("i8"), o, t, b)
        n = (self.N[self.F[t]] * b[..., None]).sum(1)
        return o, t, b, n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9)


@njit(parallel=True, cache=True)
def _bil(im, x, y, out):
    H, W, C = im.shape
    for i in prange(len(x)):
        a = min(max(x[i], 0.), W - 1.001); b = min(max(y[i], 0.), H - 1.001); x0 = int(a); y0 = int(b); fx = a - x0; fy = b - y0
        for c in range(C):
            out[i, c] = (im[y0, x0, c] * (1 - fx) + im[y0, x0 + 1, c] * fx) * (1 - fy) + (im[y0 + 1, x0, c] * (1 - fx) + im[y0 + 1, x0 + 1, c] * fx) * fy


def sample(im, uv):
    """Bilinear; image row 0 at the top, uv v up."""
    im = im if im.ndim == 3 else im[..., None]; H, W = im.shape[:2]; out = np.zeros((len(uv), im.shape[2]), "f4")
    _bil(im.astype("f4"), uv[:, 0] * W - .5, (1 - uv[:, 1]) * H - .5, out); return out


def catmull(F, n):
    """One Catmull-Clark step on a quad mesh as a sparse operator: V2 = S @ V. Returns S, F2 (4 per face, first corner = old vertex),
    edge list, edge index per face side."""
    import scipy.sparse as sp
    sides = np.stack([np.stack([F[:, i], F[:, (i + 1) % 4]], -1) for i in range(4)], 1); key = np.sort(sides.reshape(-1, 2), 1)
    E, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True); inv = inv.reshape(-1, 4); ne, nf = len(E), len(F)
    fp = sp.csr_matrix((np.full(nf * 4, .25), (np.repeat(np.arange(nf), 4), F.ravel())), shape=(nf, n))
    mid = sp.csr_matrix((np.full(ne * 2, .5), (np.repeat(np.arange(ne), 2), E.ravel())), shape=(ne, n))
    ef = sp.csr_matrix((np.ones(nf * 4), (inv.ravel(), np.repeat(np.arange(nf), 4))), shape=(ne, nf))
    inner = cnt == 2; ep = sp.diags(np.where(inner, .5, 1.)) @ mid + sp.diags(np.where(inner, .25, 0.)) @ (ef @ fp)
    val = np.bincount(F.ravel(), minlength=n).astype(float); bv = np.zeros(n, bool); bv[E[~inner].ravel()] = True
    vf = sp.csr_matrix((np.ones(nf * 4), (F.ravel(), np.repeat(np.arange(nf), 4))), shape=(n, nf)); ve = sp.csr_matrix((np.ones(ne * 2), (E.ravel(), np.repeat(np.arange(ne), 2))), shape=(n, ne))
    k = np.maximum(val, 1); iv = sp.diags(np.where(bv, 0, 1 / k ** 2)) @ (vf @ fp) + sp.diags(np.where(bv, 0, 2 / k ** 2)) @ (ve @ mid) + sp.diags(np.where(bv, 0, (k - 3) / k))
    vb = sp.csr_matrix((np.ones((~inner).sum() * 2), (E[~inner].ravel(), np.repeat(np.nonzero(~inner)[0], 2))), shape=(n, ne)); nb = np.asarray(vb.sum(1)).ravel()
    bvp = sp.diags(np.where(bv & (nb == 2), .5, np.where(bv, 1., 0))) + sp.diags(np.where(bv & (nb == 2), .25, 0)) @ (vb @ mid)
    S = sp.vstack([iv + bvp, ep, fp]).tocsr(); e = n + inv; c = n + ne + np.arange(nf)
    F2 = np.stack([np.stack([F[:, i], e[:, i], c, e[:, (i - 1) % 4]], -1) for i in range(4)], 1).reshape(-1, 4)
    return S, F2, E, inv


def cc_uv(uv):
    m = (uv + np.roll(uv, -1, 1)) / 2; c = uv.mean(1)
    return np.stack([np.stack([uv[:, i], m[:, i], c, m[:, (i - 1) % 4]], 1) for i in range(4)], 1).reshape(-1, 4, 2)


def uv_raster(F, uv, size):
    """Quads -> texel map: triangle id, barycentrics; corners (position index) and uv triangles."""
    t, u = (F, uv) if F.shape[1] == 3 else (np.vstack([F[:, [0, 1, 2]], F[:, [0, 2, 3]]]), np.concatenate([uv[:, [0, 1, 2]], uv[:, [0, 2, 3]]]))
    P = np.stack([u[..., 0] * size - .5, (1 - u[..., 1]) * size - .5], -1); tid, bw, _ = rasterise(P, np.zeros(P.shape[:2]), size, size)
    return t, u, tid, bw


def interp(A, t, tid, bw):
    m = tid >= 0; o = np.zeros(tid.shape + (A.shape[1],), "f4"); T = t[tid[m]]
    o[m] = (A[T] * bw[m][..., None]).sum(1); return o


def fill(im, m, it=12):
    """Grow values into empty texels (padding of the islands)."""
    from scipy.ndimage import distance_transform_edt
    j = distance_transform_edt(~m, return_distances=False, return_indices=True); return im[tuple(j)]


def blur(a, s, m=None):
    from scipy.ndimage import gaussian_filter
    f = lambda x: np.stack([gaussian_filter(x[..., i], s, mode="nearest", truncate=3) for i in range(x.shape[2])], -1) if x.ndim == 3 else gaussian_filter(x, s, mode="nearest", truncate=3)
    if m is None: return f(a)
    k = f(m.astype("f4")); return f(a * (m[..., None] if a.ndim == 3 else m)) / np.maximum(k[..., None] if a.ndim == 3 else k, 1e-4)

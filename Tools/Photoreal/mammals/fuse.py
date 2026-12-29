"""Real scans to one clean body: point sets from several scans -> screened Poisson surface -> dense mesh with the scans' colour; warps, eyes set into lids, bone fitting.
Frame everywhere: metres, +X forward, +Y the animal's left, Z up."""
import numpy as np
from scipy.spatial import cKDTree
nrm = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
S = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def vnormals(V, F):
    g = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); return nrm(np.stack([sum(np.bincount(F[:, k], g[:, c], len(V)) for k in range(3)) for c in range(3)], 1))


def keep(V, F, m, *A):
    """drop vertices outside mask m"""
    i = np.cumsum(m) - 1; F = F[m[F].all(1)]; return (V[m], i[F]) + tuple(a[m] for a in A)


def loop(V, F, n):
    import pymeshlab as pm
    ms = pm.MeshSet(); ms.add_mesh(pm.Mesh(V, F.astype('i4'))); ms.meshing_repair_non_manifold_edges(); ms.meshing_surface_subdivision_loop(iterations=n, threshold=pm.PercentageValue(0)); m = ms.current_mesh(); return m.vertex_matrix(), m.face_matrix().astype('i8')


def thin(P, N, h, C=None):
    """one point per cell of size h"""
    k = np.unique(np.floor(P / h).astype('i8'), axis=0, return_index=True)[1]; return (P[k], N[k]) + (() if C is None else (C[k],))


def poisson(P, N, depth=10, scale=1.05, trim=None, weight=4., samples=1.5):
    import pymeshlab as pm
    l = np.linalg.norm(N, axis=1); k = np.isfinite(l) & (l > .5) & np.isfinite(P).all(1); P, N = P[k], nrm(N[k]); ms = pm.MeshSet(); ms.add_mesh(pm.Mesh(vertex_matrix=P, v_normals_matrix=N)); ms.generate_surface_reconstruction_screened_poisson(depth=depth, scale=scale, pointweight=weight, samplespernode=samples, preclean=False, threads=1); m = ms.current_mesh(); V, F = m.vertex_matrix(), m.face_matrix().astype('i8'); return biggest(V, F)


def biggest(V, F):
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    c = connected_components(coo_matrix((np.ones(len(F) * 2), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), (len(V), len(V))), directed=False)[1]; return keep(V, F, c == np.bincount(c[F[:, 0]]).argmax())


def smooth(V, F, w, it=10, lam=.5):
    """Laplacian smoothing, per-vertex weight w (0..1)"""
    from scipy.sparse import coo_matrix, diags
    n = len(V); i = np.r_[F[:, 0], F[:, 1], F[:, 2]]; j = np.r_[F[:, 1], F[:, 2], F[:, 0]]; A = coo_matrix((np.ones(len(i)), (i, j)), (n, n)).tocsr(); A = A + A.T; A = diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A; w = (np.broadcast_to(w, n) * lam)[:, None]; V = V.copy()
    for _ in range(it): V += w * (A @ V - V)
    return V


def tube(path, rad, n=20, flat=None):
    """closed swept tube -> V, F. path (k,3), rad (k,) or (k,2) half axes (side, up)"""
    p = np.asarray(path, float); r = np.asarray(rad, float); r = np.stack([r, r], 1) if r.ndim == 1 else r; t = nrm(np.gradient(p, axis=0)); up = np.array([0, 0, 1.]) if abs(t[:, 2]).mean() < .8 else np.array([1., 0, 0]); s = nrm(np.cross(up, t)); u = np.cross(t, s); a = np.linspace(0, 2 * np.pi, n, False); V = (p[:, None] + s[:, None] * (np.cos(a)[None, :, None] * r[:, None, :1]) + u[:, None] * (np.sin(a)[None, :, None] * r[:, None, 1:])).reshape(-1, 3); k = len(p); F = []
    for i in range(k - 1):
        for j in range(n): a_, b_ = i * n + j, i * n + (j + 1) % n; F += [(a_, b_, b_ + n), (a_, b_ + n, a_ + n)]
    V = np.r_[V, p[:1], p[-1:]]; F += [((j + 1) % n, j, k * n) for j in range(n)] + [((k - 1) * n + j, (k - 1) * n + (j + 1) % n, k * n + 1) for j in range(n)]; return V, np.array(F)


def sample(V, F, h, C=None):
    """even points with normals on a mesh"""
    a = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) / 2; r = np.random.default_rng(1); n = int(a.sum() / h ** 2); i = r.choice(len(F), n, p=a / a.sum()); q = np.sqrt(r.random(n)); u = r.random(n); b = np.stack([1 - q, q * (1 - u), q * u], 1); g = vnormals(V, F); f = F[i]; return (V[f] * b[..., None]).sum(1), nrm((g[f] * b[..., None]).sum(1))


def carry(P, Q, A, k=6, maxd=None):
    """attribute A of points Q brought to points P"""
    d, i = cKDTree(Q).query(P, k=k, workers=8); w = 1 / (d + 2e-4) ** 2; return (A[i] * w[..., None]).sum(1) / w.sum(1, keepdims=True), d[:, 0]


class Eye:
    """ball radius r with centre c; n outward axis, up; opening half sizes a (along) and b (above), b2 (below), corners pulled to front by `slant` radians. o(P) < 0 inside the lids (metres)"""
    def __init__(s, at, n, up, r, a, b, b2=None, slant=0., lid=.0011, pw=1.7):
        s.n = nrm(np.asarray(n, float)); u = np.asarray(up, float); s.u = nrm(u - s.n * (u @ s.n)); s.f = np.cross(s.u, s.n); s.f = s.f * np.sign(s.f[0] + 1e-9); c, q = np.cos(slant), np.sin(slant); s.f, s.u = s.f * c + s.u * q, s.u * c - s.f * q; s.r = r; s.c = np.asarray(at, float) - s.n * r; s.a, s.b, s.b2, s.lid, s.pw = a, b, b2 or b, lid, pw
    def o(s, P):
        q = P - s.c; x, z = q @ s.f / s.a, q @ s.u; z = np.where(z > 0, z / s.b, z / s.b2); e = (np.abs(x) ** s.pw + np.abs(z) ** s.pw) ** (1 / s.pw); g = np.where(q @ s.n > 0, 0, .02); return (e - 1) * min(s.a, s.b) + g
    def mirror(s): m = object.__new__(Eye); m.__dict__ = dict(s.__dict__); k = np.array([1, -1, 1.]); m.n, m.u, m.f, m.c = s.n * k, s.u * k, s.f * k, s.c * k; return m
    def set(s, V, F, soft=.007, fold=.0009):
        """open the lids: inside the opening the skin goes behind the ball, the rim stands proud of it"""
        q = V - s.c; d = np.linalg.norm(q, axis=1); near = (d < s.r + .02) & (q @ s.n > -.2 * s.r); i = np.nonzero(near)[0]; o = s.o(V[i]); dn = q[i] / d[i, None]; tgt = np.where(o < 0, s.r - np.minimum(.0018, .0002 - o * 1.5) , s.r + s.lid * S(0, .0012, o)); w = 1 - S(.0015, soft, o); w2 = np.where(o < .0015, 1., w); cur = d[i]; want = np.where(o < .0012, tgt, np.maximum(cur, tgt)); f = fold * np.exp(-((o - .0045) / .0010) ** 2) * (q[i] @ s.u > 0); V = V.copy(); V[i] = s.c + dn * (cur + (want - cur) * w2 - f)[:, None]; return V
    def ball(s, n=22, grow=.0012):
        """the visible cap of the ball: V, N, F, disc coordinates (-1..1, 1 = rim of the opening's circle)"""
        R = max(s.a, s.b, s.b2) + grow; m = 40; rr = np.linspace(0, 1, n); a = np.linspace(0, 2 * np.pi, m, False); x = np.r_[0, (rr[1:, None] * np.cos(a)).ravel()]; y = np.r_[0, (rr[1:, None] * np.sin(a)).ravel()]; h = np.sqrt(np.maximum(s.r ** 2 - (x * x + y * y) * R * R, 0)); V = s.c + s.f * (x * R)[:, None] + s.u * (y * R)[:, None] + s.n * h[:, None]; F = [(0, 1 + j, 1 + (j + 1) % m) for j in range(m)]
        for i in range(n - 2):
            for j in range(m): p, q = 1 + i * m + j, 1 + i * m + (j + 1) % m; F += [(p, p + m, q + m), (p, q + m, q)]
        F = np.array(F); g = np.cross(V[F[0, 1]] - V[F[0, 0]], V[F[0, 2]] - V[F[0, 0]]); F = F if g @ s.n > 0 else F[:, ::-1]; return V, nrm(V - s.c), F, np.stack([x, y], 1)


def rbf(src, dst, reg=1e-6):
    """smooth warp through landmark pairs (biharmonic with an affine part). returns f(P)"""
    a, b = np.asarray(src, float), np.asarray(dst, float); n = len(a); d = np.linalg.norm(a[:, None] - a[None], axis=2); A = np.zeros((n + 4, n + 4)); A[:n, :n] = d + reg * np.eye(n); A[:n, n] = 1; A[:n, n + 1:] = a; A[n, :n] = 1; A[n + 1:, :n] = a.T; W = np.linalg.solve(A, np.r_[b - a, np.zeros((4, 3))])
    def f(P):
        o = np.empty_like(P)
        for i in range(0, len(P), 200000): q = P[i:i + 200000]; o[i:i + 200000] = q + np.linalg.norm(q[:, None] - a[None], axis=2) @ W[:n] + W[n] + q @ W[n + 1:]
        return o
    return f
sym = lambda L: [(p, q) for a, b in L for p, q in ([(a, b)] if abs(a[1]) < 1e-9 else [(a, b), ((a[0], -a[1], a[2]), (b[0], -b[1], b[2]))])]


def bonefit(V, W, names, src, dst, girth=None):
    """move a mesh from the joints it was made with (src: name -> (head, tail)) to other joints (dst): each bone turns, stretches along itself and keeps or changes its girth"""
    from beast import between
    girth = girth or {}; O = np.zeros_like(V)
    for i, n in enumerate(names):
        w = W[:, i]; k = w > 0
        if not k.any(): continue
        a, b = map(np.asarray, src[n][:2]); c, d = map(np.asarray, dst[n][:2]); u = nrm(b - a); R = between(b - a, d - c); g = girth.get(n, 1.); s = np.linalg.norm(d - c) / np.linalg.norm(b - a); q = V[k] - a; t = (q @ u)[:, None] * u; O[k] += w[k, None] * (c + (t * s + (q - t) * g) @ R.T)
    return O


def vnormals_w(v, f, mi):
    """smooth normals of a mesh whose vertices were split along seams; mi: the vertex each came from"""
    g = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]); W = mi[f]; o = np.stack([sum(np.bincount(W[:, k], g[:, c], mi.max() + 1) for k in range(3)) for c in range(3)], 1); return nrm(o)[mi]

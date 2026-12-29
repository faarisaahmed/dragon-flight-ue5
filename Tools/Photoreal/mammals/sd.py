"""Shapes as numba distance functions, and everything that turns one into a game mesh without Blender:
 scalar helpers (smin, ell, cap, loft ...) to write f(x,y,z,p)->distance; mesh() marching cubes on a graded grid with block culling; project() puts any point
 on the exact surface, so low meshes, normal maps and paint all come from the same function at any resolution."""
import math, numpy as np
from numba import njit, prange
J = dict(fastmath=True, cache=True, inline='always')


@njit(**J)
def smin(a, b, k):
    if k <= 0: return min(a, b)
    h = max(k - abs(a - b), 0.) / k; return min(a, b) - h * h * k * .25
@njit(**J)
def smax(a, b, k): return -smin(-a, -b, k)
@njit(**J)
def clamp(x, a, b): return a if x < a else (b if x > b else x)
@njit(**J)
def ss(a, b, x):
    t = clamp((x - a) / (b - a), 0., 1.); return t * t * (3 - 2 * t)
@njit(**J)
def gauss(x, s): return math.exp(-(x / s) ** 2)
@njit(**J)
def ell(x, y, z, cx, cy, cz, rx, ry, rz):
    x = x - cx; y = y - cy; z = z - cz; a = math.sqrt((x / rx) ** 2 + (y / ry) ** 2 + (z / rz) ** 2); b = math.sqrt((x / rx / rx) ** 2 + (y / ry / ry) ** 2 + (z / rz / rz) ** 2); return a * (a - 1) / (b + 1e-9)
@njit(**J)
def ellp(x, y, z, cx, cy, cz, rx, ry, rz, pitch, yaw):
    """ellipsoid whose long axis is pitched up and yawed out (radians)"""
    x = x - cx; y = y - cy; z = z - cz; c = math.cos(yaw); s = math.sin(yaw); x, y = x * c + y * s, -x * s + y * c; c = math.cos(pitch); s = math.sin(pitch); x, z = x * c + z * s, -x * s + z * c; return ell(x, y, z, 0., 0., 0., rx, ry, rz)
@njit(**J)
def cap(x, y, z, ax, ay, az, bx, by, bz, ra, rb):
    dx = bx - ax; dy = by - ay; dz = bz - az; t = clamp(((x - ax) * dx + (y - ay) * dy + (z - az) * dz) / (dx * dx + dy * dy + dz * dz + 1e-12), 0., 1.); px = x - ax - t * dx; py = y - ay - t * dy; pz = z - az - t * dz; return math.sqrt(px * px + py * py + pz * pz) - (ra + (rb - ra) * t)
@njit(fastmath=True, cache=True)
def chain(x, y, z, P):
    """round-tapered polyline; P rows x,y,z,r"""
    d = 1e9
    for i in range(len(P) - 1): d = min(d, cap(x, y, z, P[i, 0], P[i, 1], P[i, 2], P[i + 1, 0], P[i + 1, 1], P[i + 1, 2], P[i, 3], P[i + 1, 3]))
    return d
@njit(**J)
def h31(i, j, k, s):
    h = (i * 73856093) ^ (j * 19349663) ^ (k * 83492791) ^ (s * 2654435761); h &= 0xffffffff; h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff; return ((h ^ (h >> 16)) & 0xffff) / 32767.5 - 1.
@njit(fastmath=True, cache=True)
def vn(x, y, z, s):
    """value noise -1..1"""
    i = int(math.floor(x)); j = int(math.floor(y)); k = int(math.floor(z)); a = x - i; b = y - j; c = z - k; a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b); c = c * c * (3 - 2 * c)
    l = lambda p, q, t: p + (q - p) * t
    return l(l(l(h31(i, j, k, s), h31(i + 1, j, k, s), a), l(h31(i, j + 1, k, s), h31(i + 1, j + 1, k, s), a), b), l(l(h31(i, j, k + 1, s), h31(i + 1, j, k + 1, s), a), l(h31(i, j + 1, k + 1, s), h31(i + 1, j + 1, k + 1, s), a), b), c)
@njit(fastmath=True, cache=True)
def fbm(x, y, z, sc, s, o):
    r = 0.; a = 1.; t = 0.; f = 1 / sc
    for i in range(o): r += a * vn(x * f + 17.3 * i, y * f + 5.1 * i, z * f + 9.7 * i, s + i); t += a; a *= .5; f *= 2.03
    return r / t * 1.5
@njit(fastmath=True, cache=True)
def cell(x, y, z, sc, s):
    """Worley: nearest and second nearest distance (in units of sc) and an id noise"""
    x /= sc; y /= sc; z /= sc; i = int(math.floor(x)); j = int(math.floor(y)); k = int(math.floor(z)); a = 9.; b = 9.; h = 0.
    for u in range(-1, 2):
        for v in range(-1, 2):
            for w in range(-1, 2):
                p = i + u; q = j + v; r = k + w; dx = p + .5 + .45 * h31(p, q, r, s) - x; dy = q + .5 + .45 * h31(p, q, r, s + 7) - y; dz = r + .5 + .45 * h31(p, q, r, s + 13) - z; d = dx * dx + dy * dy + dz * dz
                if d < a: b = a; a = d; h = h31(p, q, r, s + 29)
                elif d < b: b = d
    return math.sqrt(a), math.sqrt(b), h
@njit(**J)
def lk(T, x, x0, dx, c):
    """table lookup, linear, clamped. T (n,cols)"""
    t = clamp((x - x0) / dx, 0., len(T) - 1.0001); i = int(t); t -= i; return T[i, c] * (1 - t) + T[i + 1, c] * t
@njit(fastmath=True, cache=True)
def loft(x, y, z, T, x0, dx):
    """body from side and top outlines. T columns: top z, bottom z, half width, z of the widest point, upper exponent, lower exponent, d(top)/dx, d(bot)/dx, d(w)/dx"""
    zt = lk(T, x, x0, dx, 0); zb = lk(T, x, x0, dx, 1); w = lk(T, x, x0, dx, 2); zw = lk(T, x, x0, dx, 3); q = z - zw; h = max(zt - zw, 1e-4) if q > 0 else max(zw - zb, 1e-4); e = lk(T, x, x0, dx, 4) if q > 0 else lk(T, x, x0, dx, 5); a = abs(y) / w; b = abs(q) / h; r = (a ** e + b ** e) ** (1 / e) + 1e-9
    # distance along the ray, corrected by the gradient of r
    ga = (a / r) ** (e - 1) / w; gb = (b / r) ** (e - 1) / h; gx = ga * a * lk(T, x, x0, dx, 8) + gb * (b * (lk(T, x, x0, dx, 6) if q > 0 else -lk(T, x, x0, dx, 7))); g = math.sqrt(ga * ga + gb * gb + gx * gx); d = (r - 1) / (g + 1e-9); m = min(w, h); d = max(d, (r - 1) * m) if r < 1 else max(d, .7 * (r - 1.5) * m) # where an outline runs to a point the gradient alone calls everything near
    q = max(x0 - x, x - (x0 + dx * (len(T) - 1)))
    return max(d, q) if q <= 0 or d <= 0 else math.sqrt(d * d + q * q)


def table(rows, dx=.002, sm=.012):
    """rows (x, top, bottom, half width, z of widest, nu, nl) -> smooth, finely sampled table for loft(), x0"""
    from scipy.interpolate import PchipInterpolator; from scipy.ndimage import gaussian_filter1d
    a = np.array(sorted(rows), float); x = np.arange(a[0, 0], a[-1, 0] + 1e-9, dx); T = np.stack([gaussian_filter1d(PchipInterpolator(a[:, 0], a[:, k])(x), sm / dx, mode='nearest') for k in range(1, a.shape[1])], 1); g = np.gradient(T[:, :3], dx, axis=0); return np.concatenate([T, g], 1), x[0], dx


@njit(parallel=True, fastmath=True)
def _grid(f, X, Y, Z, p, D, safe):
    B = 8; nx, ny, nz = len(X), len(Y), len(Z)
    for bi in prange((nx + B - 1) // B):
        for bj in range((ny + B - 1) // B):
            for bk in range((nz + B - 1) // B):
                i0 = bi * B; i1 = min(i0 + B, nx); j0 = bj * B; j1 = min(j0 + B, ny); k0 = bk * B; k1 = min(k0 + B, nz)
                cx = (X[i0] + X[i1 - 1]) / 2; cy = (Y[j0] + Y[j1 - 1]) / 2; cz = (Z[k0] + Z[k1 - 1]) / 2; r = math.sqrt((X[i1 - 1] - X[i0]) ** 2 + (Y[j1 - 1] - Y[j0]) ** 2 + (Z[k1 - 1] - Z[k0]) ** 2) * .5; d = f(cx, cy, cz, p)
                if abs(d) > r * safe + .002: D[i0:i1, j0:j1, k0:k1] = d; continue
                for i in range(i0, i1):
                    for j in range(j0, j1):
                        for k in range(k0, k1): D[i, j, k] = f(X[i], Y[j], Z[k], p)


def graded(lo, hi, h, spots):
    """grid coordinates with spacing h, refined to s inside each (a, b, s) and easing back over about 10 times the change"""
    x = [lo]
    while x[-1] < hi: q = min([h] + [s + max(0, a - x[-1], x[-1] - b) * .10 for a, b, s in spots]); x.append(x[-1] + q)
    return np.array(x)


def mesh(f, p, X, Y, Z, safe=1.7):
    from skimage.measure import marching_cubes
    D = np.empty((len(X), len(Y), len(Z)), 'f4'); _grid(f, X, Y, Z, p, D, safe); v, t, _, _ = marching_cubes(D, 0.); v = np.stack([np.interp(v[:, k], np.arange(len(a)), a) for k, a in enumerate((X, Y, Z))], 1); v, t = v, t[:, ::-1] if _vol(v, t) < 0 else t; return biggest(v, t)


def _vol(v, t): a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]; return (a * np.cross(b, c)).sum()


def biggest(v, f):
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    n = len(v); _, l = connected_components(coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (n, n)), directed=False); k = np.bincount(l).argmax(); m = l == k; r = np.cumsum(m) - 1; return v[m], r[f[m[f[:, 0]]]].astype('i8')


@njit(parallel=True, fastmath=True)
def _val(f, P, p):
    o = np.empty(len(P))
    for i in prange(len(P)): o[i] = f(P[i, 0], P[i, 1], P[i, 2], p)
    return o
@njit(parallel=True, fastmath=True)
def _grad(f, P, p, e):
    o = np.empty((len(P), 3))
    for i in prange(len(P)):
        x, y, z = P[i, 0], P[i, 1], P[i, 2]; o[i, 0] = (f(x + e, y, z, p) - f(x - e, y, z, p)) / (2 * e); o[i, 1] = (f(x, y + e, z, p) - f(x, y - e, z, p)) / (2 * e); o[i, 2] = (f(x, y, z + e, p) - f(x, y, z - e, p)) / (2 * e)
    return o
def val(f, P, p): return _val(f, np.ascontiguousarray(P, 'f8'), p)
def grad(f, P, p, e=.0004): return _grad(f, np.ascontiguousarray(P, 'f8'), p, e)
def nrm(v): return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def project(f, P, p, it=6, e=.0004, maxd=.006):
    P = np.array(P, 'f8'); P0 = P.copy()
    for _ in range(it): d = _val(f, P, p); g = _grad(f, P, p, e); P -= g * (d / np.maximum((g * g).sum(1), .04))[:, None] * .9
    far = np.linalg.norm(P - P0, axis=1) > maxd; P[far] = P0[far]; return P


def _blow(P, c, R, g, inv):
    t = np.linspace(0, 3, 600); m = np.cumsum(1 + (g - 1) * (1 - S(.75, 1.6, t))) * (t[1] - t[0]); m -= m[0]; d = P - c; r = np.linalg.norm(d, axis=1); q = r / R; q = np.where(q < 3, np.interp(q, t, m), q - 3 + m[-1]) if not inv else np.where(q < m[-1], np.interp(q, m, t), q - m[-1] + 3); return c + d * (q * R / np.maximum(r, 1e-9))[:, None]
def magnify(P, spots, inv=False):
    """blow the space up round each spot (centre, radius, gain), or shrink it back: a simplifier then keeps more triangles there"""
    P = np.array(P, 'f8'); X = np.array([q[0] for q in spots], 'f8'); C = []
    for i, (_, R, g) in enumerate(spots): C.append(X[i].copy()); X = _blow(X, C[-1], R, g, False) # later centres move with the space
    for i in (range(len(spots)) if not inv else reversed(range(len(spots)))): P = _blow(P, C[i], *spots[i][1:], inv)
    return P


def simplify(v, f, n, agg=5, spots=()):
    if len(spots): a, b = simplify(magnify(v, spots), f, n, agg); return magnify(a, spots, True), b
    import fast_simplification as fs
    a, b = fs.simplify(v.astype('f4'), f.astype('i4'), target_count=int(n), agg=agg); b = b.astype('i8'); k = (b[:, 0] != b[:, 1]) & (b[:, 1] != b[:, 2]) & (b[:, 0] != b[:, 2]); return a.astype('f8'), b[k]


def cr2(a, b): return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def _comp(n, a, b):
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    return connected_components(coo_matrix((np.ones(len(a)), (a, b)), (n, n)), directed=False)[1]


def charts(v, f, smooth=12, small=60, part=None):
    """faces grouped by the direction (of 14) they look at, with clean borders: every chart is a height field and is laid out by plain projection"""
    n = len(f); g = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]); fn = nrm(g); e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1); key = e[:, 0] * (len(v) + 1) + e[:, 1]; o = np.argsort(key, kind='stable'); ks = key[o]; m = np.nonzero(ks[1:] == ks[:-1])[0]; A, B = o[m] % n, o[m + 1] % n; w = np.linalg.norm((v[e[o[m], 0]] - v[e[o[m], 1]]), axis=1); w = w / w.mean()
    if part is not None: k = part[A] == part[B]; A, B, w = A[k], B[k], w[k]
    sn = fn.copy()
    for _ in range(smooth): t = sn.copy(); [np.add.at(t[:, c], A, sn[B, c]) or np.add.at(t[:, c], B, sn[A, c]) for c in range(3)]; sn = nrm(t)
    d = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]] + [[x, y, z] for x in (1, -1) for y in (1, -1) for z in (1, -1)], float); d = nrm(d); d[:6] *= 1.04; L = len(d); score = (sn @ d.T) * 1.5 + fn @ d.T; lab = score.argmax(1)
    for it in range(30): c = score * 2.2; np.add.at(c, (A, lab[B]), w); np.add.at(c, (B, lab[A]), w); c[(fn @ d.T) < .25] -= 50; q = c.argmax(1); ch = (q != lab).sum(); lab = q; 
    for _ in range(14):
        s_ = lab[A] == lab[B]; r = _comp(n, A[s_], B[s_]); sz = np.bincount(r); lit = sz[r] < small
        if not lit.any(): break
        bd = np.nonzero(~s_)[0]; a = np.r_[A[bd], B[bd]]; b = np.r_[B[bd], A[bd]]; k = sz[r[a]] < small; a, b = a[k], b[k]; k = sz[r[b]] > sz[r[a]]; a, b = a[k], b[k]
        if not len(a): break
        bad = np.zeros((len(sz), L)); np.add.at(bad, (r[a], lab[b]), 1.); lo = np.full((len(sz), L), 9.); 
        for k in range(L): np.minimum.at(lo[:, k], r, fn @ d[k])
        bad[lo < .12] *= .001; t = bad.argmax(1); has = bad.max(1) > .5; go = has[r] & lit
        if not go.any(): break
        lab = np.where(go, t[r], lab)
    s_ = lab[A] == lab[B]; return _comp(n, A[s_], B[s_]), d[lab] / np.linalg.norm(d[lab], axis=1, keepdims=True)


def unwrap(v, f, zoom=None, size=4096, strip=.06, pad=6, part=None):
    """charts() packed to true scale times zoom(P). returns split vertex index, faces, uv (0..1, v up; the top `strip` stays free)"""
    import xatlas
    fl, ax = charts(v, f, part=part); K = fl.max() + 1; key = f.ravel() * K + np.repeat(fl, 3); u_, inv = np.unique(key, return_inverse=True); fi = inv.ravel().reshape(-1, 3); m = u_ // K; lab = u_ % K; dv = np.zeros((K, 3)); dv[fl] = ax; D = dv[lab]; a1 = nrm(np.cross(np.where(np.abs(D[:, 2:3]) < .9, np.array([[0, 0, 1.]]), np.array([[1., 0, 0]])), D)); a2 = np.cross(D, a1); V = v[m]; uv = np.stack([(V * a1).sum(1), (V * a2).sum(1)], 1)
    # even out the foreshortening of slanted faces a little, then give each chart its scale
    A3 = np.bincount(fl, np.linalg.norm(np.cross(V[fi[:, 1]] - V[fi[:, 0]], V[fi[:, 2]] - V[fi[:, 0]]), axis=1), K); A2 = np.bincount(fl, np.abs(cr2(uv[fi[:, 1]] - uv[fi[:, 0]], uv[fi[:, 2]] - uv[fi[:, 0]])), K); s = np.sqrt(A3 / np.maximum(A2, 1e-12))
    if zoom is not None: s *= np.bincount(lab, zoom(V), K) / np.bincount(lab, minlength=K)
    uv = uv * s[lab][:, None]
    G = 640; H = int(G * (1 - strip)); area = np.bincount(fl, np.abs(cr2(uv[fi[:, 1]] - uv[fi[:, 0]], uv[fi[:, 2]] - uv[fi[:, 0]])) / 2, K); o = np.argsort(fl, kind='stable'); st = np.r_[0, np.cumsum(np.bincount(fl, minlength=K))]; T3 = uv[fi][o]
    rot = np.zeros(K)
    for k in range(K): # upright boxes
        q = T3[st[k]:st[k + 1]].reshape(-1, 2); best = min((np.ptp(q @ np.array([math.cos(t), math.sin(t)])) * np.ptp(q @ np.array([-math.sin(t), math.cos(t)])), t) for t in np.linspace(0, math.pi / 2, 19)[:-1]); rot[k] = best[1]
    c, d = np.cos(rot), np.sin(rot); R2 = np.stack([np.stack([c, d], 1), np.stack([-d, c], 1)], 1); uv = np.einsum('nij,nj->ni', R2[lab], uv); lo = np.full((K, 2), 1e9); np.minimum.at(lo, lab, uv); uv -= lo[lab]; T3 = uv[fi][o]; order = np.argsort(-area); sc = math.sqrt(G * H * .86 / area.sum()); good = None
    for _ in range(45):
        pos = _pack(T3 * sc, st, order, G, H)
        if pos[0, 0] >= 0: good = (sc, pos); break
        sc *= .965
    sc, pos = good; t = pos[lab]; x, y = (uv * sc).T; bw = pos[lab, 3].astype(float); bh = pos[lab, 4].astype(float); r = t[:, 2]; X = np.select([r == 0, r == 1, r == 2], [x, bh - y, bw - x], y); Y = np.select([r == 0, r == 1, r == 2], [y, x, bh - y], bw - x); uv = np.stack([X + t[:, 0] + 1, Y + t[:, 1] + 1], 1) / G; print('  unwrap charts', K, 'texel mm %.2f' % (1000 * G / sc / size), 'fill %.2f' % (area.sum() * sc * sc / G / G), flush=True); return m.astype('i8'), fi.astype('i8'), uv


@njit(cache=True)
def _pack(T, st, order, G, H):
    """bottom-left packing of the real chart outlines on a coarse grid; four turns tried. result per chart: x, y, turn, box"""
    occ = np.zeros((H, G), np.uint8); out = np.zeros((len(order), 5), np.int64); low = np.zeros(G, np.int64)
    for k in order:
        t = T[st[k]:st[k + 1]]; w = 0.; h = 0.
        for i in range(len(t)):
            for a in range(3): w = max(w, t[i, a, 0]); h = max(h, t[i, a, 1])
        bw = int(math.ceil(w)); bh = int(math.ceil(h)); M = np.zeros((bh + 2, bw + 2), np.uint8)
        for i in range(len(t)):
            ax, ay = t[i, 0]; bx, by = t[i, 1]; cx, cy = t[i, 2]; dd = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
            for y in range(max(0, int(min(ay, by, cy))), int(max(ay, by, cy)) + 1):
                for x in range(max(0, int(min(ax, bx, cx))), int(max(ax, bx, cx)) + 1):
                    if abs(dd) > 1e-9:
                        px = x + .5; py = y + .5; w1 = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) / dd; w2 = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) / dd; e = -.75 * max(abs(cx - ax) + abs(cy - ay), abs(bx - ax) + abs(by - ay), abs(cx - bx) + abs(cy - by)) / abs(dd)
                        if min(w1, w2, 1 - w1 - w2) < e: continue
                    if y < bh and x < bw: M[y + 1, x + 1] = 1
        D = M.copy()
        for y in range(bh + 2):
            for x in range(bw + 2):
                if M[y, x]:
                    for u in range(max(0, y - 1), min(bh + 2, y + 2)):
                        for v in range(max(0, x - 1), min(bw + 2, x + 2)): D[u, v] = 1
        best = 1 << 40; bp = (-1, -1, -1)
        for r in range(4):
            Q = D if r == 0 else (D[::-1].T if r == 1 else (D[::-1, ::-1] if r == 2 else D[:, ::-1].T)); qh, qw = Q.shape; pts = [(y, x) for y in range(qh) for x in range(qw) if Q[y, x] and (y == 0 or x == 0 or y == qh - 1 or x == qw - 1 or not (Q[y - 1, x] and Q[y + 1, x] and Q[y, x - 1] and Q[y, x + 1]) or (x % 6 == 0 and y % 6 == 0))]
            done = False
            for y in range(0, H - qh + 1):
                if (y + qh) * 100000 >= best: break
                x = 0
                while x <= G - qw:
                    hit = -1
                    for a, b in pts:
                        if occ[y + a, x + b]: hit = b; break
                    if hit < 0:
                        c = (y + qh) * 100000 + x
                        if c < best: best = c; bp = (x, y, r)
                        done = True; break
                    x += 1
                if done: break
        if bp[2] < 0: out[0, 0] = -1; return out
        x, y, r = bp; Q = D if r == 0 else (D[::-1].T if r == 1 else (D[::-1, ::-1] if r == 2 else D[:, ::-1].T))
        for a in range(Q.shape[0]):
            for b in range(Q.shape[1]):
                if Q[a, b]: occ[y + a, x + b] = 1
        out[k, 0] = x; out[k, 1] = y; out[k, 2] = r; out[k, 3] = bw; out[k, 4] = bh
    return out


@njit(parallel=True, fastmath=True, cache=True)
def uvraster(uv, F, n, bands=32):
    """triangle id and barycentrics per texel; row 0 = v 0"""
    T = np.full((n, n), -1, np.int32); B = np.zeros((n, n, 2), np.float32)
    for b in prange(bands):
        y0 = n * b // bands; y1 = n * (b + 1) // bands
        for t in range(len(F)):
            ax, ay = uv[F[t, 0]] * n; bx, by = uv[F[t, 1]] * n; cx, cy = uv[F[t, 2]] * n; lo = min(ay, by, cy) - .8; hi = max(ay, by, cy) + .8
            if hi < y0 or lo >= y1: continue
            d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
            if abs(d) < 1e-9: continue
            d = 1 / d; e = -min(.6, .9 * math.sqrt(abs(d)))
            for y in range(max(y0, int(lo)), min(y1 - 1, int(hi) + 1) + 1):
                for x in range(max(0, int(min(ax, bx, cx) - .8)), min(n - 1, int(max(ax, bx, cx) + .8) + 1) + 1):
                    px = x + .5; py = y + .5; w1 = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) * d; w2 = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) * d; w0 = 1 - w1 - w2; m = min(w0, w1, w2)
                    if m >= 0 or (m > e and T[y, x] < 0): T[y, x] = t; B[y, x, 0] = w1; B[y, x, 1] = w2
    return T, B


class Texels:
    """every used texel of a mesh: P (on the low mesh), N (its smooth normal), tangent frame"""
    def __init__(s, V, N, F, uv, n):
        s.n = n; T, B = uvraster(uv.astype('f8'), F, n); s.iy, s.ix = np.nonzero(T >= 0); s.t = T[s.iy, s.ix]; b = B[s.iy, s.ix].astype('f8'); s.w = np.stack([1 - b.sum(1), b[:, 0], b[:, 1]], 1); s.F = F; f = F[s.t]; s.P = s.mix(V); s.N = nrm(s.mix(N)); e1, e2 = V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]; d1, d2 = uv[F[:, 1]] - uv[F[:, 0]], uv[F[:, 2]] - uv[F[:, 0]]; det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]; sg = np.sign(det)[:, None]; tg = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * sg; bt = (e2 * d1[:, :1] - e1 * d2[:, :1]) * sg
        vt = np.zeros_like(V); vb = np.zeros_like(V)
        for k in range(3): np.add.at(vt, F[:, k], tg); np.add.at(vb, F[:, k], bt)
        T_ = s.mix(nrm(vt)); s.T = nrm(T_ - (T_ * s.N).sum(1, keepdims=True) * s.N); B_ = s.mix(nrm(vb)); sg = np.sign((np.cross(s.N, s.T) * B_).sum(1, keepdims=True)); s.B = np.cross(s.N, s.T) * sg
        s.size = np.sqrt(np.linalg.norm(np.cross(e1, e2), axis=1) / np.maximum(np.abs(det), 1e-12))[s.t] / n # metres per texel
    def mix(s, A): return (A[s.F[s.t]] * s.w.reshape(s.w.shape + (1,) * (A.ndim - 1))).sum(1)
    def tangent(s, n): q = np.stack([(n * s.T).sum(1), (n * s.B).sum(1), np.maximum((n * s.N).sum(1), .05)], 1); return nrm(q)
    def image(s, a, fill=0., pad=10):
        """scatter per-texel values into a square image and grow the borders"""
        a = np.asarray(a, 'f4'); k = 1 if a.ndim == 1 else a.shape[1]; im = np.full((s.n, s.n, k), np.nan, 'f4'); im[s.iy, s.ix] = a.reshape(len(a), k); m = np.zeros((s.n, s.n), bool); m[s.iy, s.ix] = True
        for _ in range(pad):
            q = np.zeros_like(im); c = np.zeros((s.n, s.n, 1), 'f4'); z = np.where(m[..., None], im, 0)
            for ax, d in ((0, 1), (0, -1), (1, 1), (1, -1)): q += np.roll(z, d, ax); c += np.roll(m, d, ax)[..., None]
            g = ~m & (c[..., 0] > 0); im[g] = (q / np.maximum(c, 1))[g]; m |= g
        im[~m] = fill; return im


@njit(parallel=True, fastmath=True, cache=True)
def hair3(P, D, L, W, seed, steps=14):
    """hair streaks along the direction field D in space (no seams): noise of grain W averaged over the length L. returns about 0..1"""
    o = np.empty(len(P), np.float32)
    for i in prange(len(P)):
        # the samples must lie closer than the grain, or every strand turns into a string of beads
        st = max(steps, int(L[i] / W[i] * 1.7) + 1); a = 0.; g = 1 / W[i]; f = L[i] / st
        for k in range(st): q = (k - st / 2) * f; a += vn((P[i, 0] + D[i, 0] * q) * g, (P[i, 1] + D[i, 1] * q) * g, (P[i, 2] + D[i, 2] * q) * g, seed)
        o[i] = .5 + a / st * math.sqrt(L[i] / W[i]) * .55
    return o
def hair3t(P, D, L, W, seed, T, steps=14, px=2.3):
    """hair3 for a texture with T metres per texel: a strand is never drawn thinner than px texels (it would break into beads)"""
    n = len(P); k = np.clip(np.log(px * np.broadcast_to(T, n) / W) / np.log(1.7), 0, 5); a = np.floor(k).astype(int); r = k - a; o = np.zeros(n, 'f4'); D = np.ascontiguousarray(D)
    for q in range(int(a.max()) + 2):
        w = np.where(a == q, 1 - r, 0) + np.where(a + 1 == q, r, 0); i = np.nonzero(w > 1e-3)[0]
        if len(i): u = W * 1.7 ** q; o[i] += (w[i] * (hair3(P[i], D[i], np.full(len(i), max(L, 6 * u)), np.full(len(i), u), seed + 17 * q, steps) - .5)).astype('f4')
    return .5 + o / np.sqrt(r ** 2 + (1 - r) ** 2) # blending two patterns lowers their contrast
@njit(parallel=True, fastmath=True, cache=True)
def noise(P, sc, seed, oct):
    o = np.empty(len(P), np.float32)
    for i in prange(len(P)): o[i] = fbm(P[i, 0], P[i, 1], P[i, 2], sc, seed, oct)
    return o
@njit(parallel=True, fastmath=True, cache=True)
def cells(P, sc, seed):
    o = np.empty((len(P), 3), np.float32)
    for i in prange(len(P)): o[i] = cell(P[i, 0], P[i, 1], P[i, 2], sc, seed)
    return o
def S(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def l2s(x): return np.where(x <= .0031308, 12.92 * x, 1.055 * np.clip(x, 0, None) ** (1 / 2.4) - .055)
def s2l(x): return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)

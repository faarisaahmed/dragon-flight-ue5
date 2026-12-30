"""Hair cards: strand-by-strand atlases and grooming on any surface (numba, no Blender).
atlas(path, rows, cols, cw, ch): rows = list of strand recipes, one tone or kind of lock per row, `cols` random variants each.
Field(P, N): signed distance grid of the body. cards(field, ...): strips that follow the lie of the coat and stay outside the body, fronts out,
shaded with the body's own normal, so that a light coat has no dark flecks."""
import math, numpy as np
from numba import njit, prange
from PIL import Image
from sd import nrm, l2s, noise, S


@njit(fastmath=True, cache=True)
def _cell(W, H, X, Yl, Wd, Dp, C, buf, key, NX):
    """X (n,m) strand centre in px over m steps, Yl (n) length px, Wd (n,m) width px, Dp (n) depth, C (n,m,3) colour"""
    n, m = X.shape
    for i in range(n):
        for j in range(m - 1):
            y0 = Yl[i] * j / (m - 1); y1 = Yl[i] * (j + 1) / (m - 1)
            for y in range(int(math.ceil(y0 - .5)), int(math.ceil(y1 - .5))):
                if y < 0 or y >= H: continue
                t = (y + .5 - y0) / (y1 - y0 + 1e-9); x = X[i, j] + (X[i, j + 1] - X[i, j]) * t; w = max(.5, (Wd[i, j] + (Wd[i, j + 1] - Wd[i, j]) * t) * .5); sl = (X[i, j + 1] - X[i, j]) / (y1 - y0 + 1e-9)
                for q in range(int(math.floor(x - w)), int(math.ceil(x + w)) + 1):
                    o = (q + .5 - x) / w
                    if abs(o) > 1 or q < 0 or q >= W: continue
                    d = Dp[i] + .06 * (1 - o * o)
                    if d <= key[y, q]: continue
                    key[y, q] = d
                    for k in range(3): buf[y, q, k] = C[i, j, k] + (C[i, j + 1, k] - C[i, j, k]) * t
                    c = 1 / math.sqrt(1 + sl * sl); buf[y, q, 3] = o * c + NX[i]; buf[y, q, 4] = -o * sl * c


def cell(rng, W, H, r, ss=3):
    """r: n, w (px), stops [(t, rgb)...] | under: n2, stops2, len2 | lmin, lmax, clumps, pinch, spread, wave (px), waves, coh, kink, tint, ends (blunt 0 .. tapering 1), root_dark"""
    w, h = W * ss, H * ss; m = 72; t = np.linspace(0, 1, m); n1, n2 = r['n'], r.get('n2', 0); n = n1 + n2; g = np.arange(n) >= n2; K = r.get('clumps', 3); cx = (np.arange(K) + .5 + rng.uniform(-.3, .3, K)) / K; cl = rng.uniform(r.get('cl', .8), 1, K); sp = r.get('spread', .86); x0 = .5 + (rng.random(n) - .5) * sp; k = np.abs(x0[:, None] - (.5 + (cx - .5) * sp)[None] + rng.normal(0, .05, (n, K))).argmin(1); pin = np.where(g, r.get('pinch', .5), r.get('pinch', .5) * .8) * rng.uniform(.6, 1.05, n); tip = .5 + (cx[k] - .5) * sp * .92; L = np.where(g, rng.uniform(r.get('lmin', .6), r.get('lmax', .98), n), rng.uniform(.35, 1, n) * r.get('len2', .6)) * cl[k]; lean = rng.normal(0, r.get('lean', .05), n)
    x = x0[:, None] + (tip - x0)[:, None] * pin[:, None] * t[None] ** r.get('pp', 1.3) + lean[:, None] * t[None] ** 2
    A = r.get('wave', 0.) / W; f = r.get('waves', 2.); coh = r.get('coh', .7); pc = rng.uniform(0, 6.28, K); ph = np.where(rng.random(n) < coh, pc[k] + rng.normal(0, .35, n), rng.uniform(0, 6.28, n)); fr = (1 + rng.normal(0, .06, K))[k] * (1 + rng.normal(0, .03, n)); s = t[None] * L[:, None]; x = x + A * rng.uniform(.6, 1.2, n)[:, None] * np.sin(s * f * 6.283 * fr[:, None] + ph[:, None]) * np.minimum(1, t * 3)
    if r.get('kink'): x = x + r['kink'] / W * np.sin(s * f * 3.3 * 6.283 + rng.uniform(0, 6.28, n)[:, None]) * np.minimum(1, t * 4)
    wd = np.where(g, r['w'], r.get('w2', r['w'] * .7))[:, None] * ss * rng.uniform(.7, 1.25, n)[:, None] * np.minimum(1, .6 + t * 3) * np.clip((1 - t) / r.get('taper', .45), 0, 1) ** .6
    col = np.empty((n, m, 3)); jit = rng.normal(0, r.get('jit', .05), n)
    pl = rng.random(n) < r.get('plain', 0.) # guard hairs without the dark tip
    for a, key in ((g & ~pl, 'stops'), (g & pl, 'plains' if 'plains' in r else 'stops2'), (~g, 'stops2')):
        if not a.any(): continue
        st = r.get(key, r['stops']); T = [q[0] for q in st]; u = np.clip(t[None] + jit[a][:, None], 0, 1); col[a] = np.stack([np.interp(u, T, [q[1][c] for q in st]) for c in range(3)], 2)
    dep = np.where(g, rng.uniform(.25, 1, n), rng.uniform(0, .55, n)); col *= np.exp(rng.normal(0, r.get('tint', .12), n))[:, None, None] * (1 + rng.normal(0, .025, (n, 1, 3))); col *= (r.get('deep', .82) + (1 - r.get('deep', .82)) * dep)[:, None, None]; rd = r.get('root', .85); col *= (rd + (1 - rd) * np.minimum(1, s / .35))[..., None]
    buf = np.zeros((h, w, 5), 'f4'); key = np.full((h, w), -1., 'f4'); u_ = np.clip((x0 - (.5 + (cx[k] - .5) * sp)) / (.5 * sp / K), -1, 1); dome = r.get('dome', 0.); dep = dep + .5 * dome * (1 - u_ ** 2); _cell(w, h, x * w, L * h, wd, dep, col, buf, key, u_ * dome); a = (key >= 0).astype('f4'); ds = lambda q: q.reshape(H, ss, W, ss, -1).mean((1, 3)); A_ = ds(a)[..., 0]; return A_, ds(buf * a[..., None]) / np.maximum(A_, 1e-6)[..., None]


@njit(fastmath=True, cache=True)
def _stamp(W, H, X, Y, Wd, Dp, C, NX, NY, buf, key):
    """strands of any path: X, Y (n,m) centre, Wd width, Dp depth, NX, NY slope of the lock they belong to"""
    n, m = X.shape
    for i in range(n):
        for j in range(1, m - 1):
            w = max(.5, Wd[i, j] * .5); tx = X[i, j + 1] - X[i, j - 1]; ty = Y[i, j + 1] - Y[i, j - 1]; l = math.sqrt(tx * tx + ty * ty) + 1e-9; ax = -ty / l; ay = tx / l; R = int(w) + 1; cx = X[i, j]; cy = Y[i, j]
            for y in range(int(cy) - R, int(cy) + R + 1):
                if y < 0 or y >= H: continue
                for x in range(int(cx) - R, int(cx) + R + 1):
                    if x < 0 or x >= W: continue
                    dx = x + .5 - cx; dy = y + .5 - cy
                    if dx * dx + dy * dy > w * w: continue
                    d = Dp[i, j]
                    if d <= key[y, x]: continue
                    key[y, x] = d; o = (dx * ax + dy * ay) / w
                    for k in range(3): buf[y, x, k] = C[i, j, k]
                    buf[y, x, 3] = o * ax * .7 + NX[i, j]; buf[y, x, 4] = o * ay * .7 + NY[i, j]


def curlcell(rng, W, H, r, ss=2):
    """a lamb's wool: comma and ring curls. curls, rad (px), n strands in each, w, band (half width of a curl's lock, px), c colour, turns"""
    w, h = W * ss, H * ss; buf = np.zeros((h, w, 5), 'f4'); key = np.full((h, w), -1., 'f4'); K = r['curls']; ys = np.linspace(r.get('y0', .30), .80, K) + rng.normal(0, .02, K); xs = .5 + np.where(np.arange(K) % 2 == rng.integers(2), 1, -1) * rng.uniform(.10, .24, K); m = 110; c = np.array(r['c'])
    for q in range(K):
        n = r['n']; R0 = r['rad'] * ss * rng.uniform(.75, 1.2); sg = rng.choice([-1., 1.]); cx, cy = xs[q] * w, ys[q] * h; t = np.linspace(0, 1, m); st = .30; turns = rng.uniform(*r.get('turns', (.85, 1.35))); a = np.clip((t - st) / (1 - st), 0, 1) * turns * 2 * np.pi; rad = R0 * (1 - .62 * np.clip((t - st) / (1 - st), 0, 1) ** .8); a0 = rng.normal(0, .35); px = cx + sg * rad * np.cos(a - a0 - .2); py = cy + rad * np.sin(a - a0 - .2); k = t < st; j0 = int(k.sum()); u = (1 - t[k] / st)[:, None]; e = np.array([px[j0], py[j0]]); d = np.array([px[j0 + 1], py[j0 + 1]]) - e; d /= np.linalg.norm(d) + 1e-9; L = min(1.7 * R0, max(e[1] - 2, 4)); g = e - d * u * L * .8 + np.array([-sg * .25 * R0, 0]) * u ** 2; px[k], py[k] = g[:, 0], g[:, 1]
        T = np.stack([np.gradient(px), np.gradient(py)], 1); T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9; Nr = np.stack([-T[:, 1], T[:, 0]], 1); o = rng.uniform(-1, 1, n); bd = r['band'] * ss * (.55 + .6 * np.minimum(1, t * 3)) * np.clip((1.04 - t) / .45, 0, 1) ** .7; wob = r.get('wob', .12) * np.sin(t[None] * rng.uniform(10, 26, n)[:, None] + rng.uniform(0, 6.28, n)[:, None]); of = (o[:, None] + wob) * bd[None]; X = px[None] + Nr[None, :, 0] * of; Y = py[None] + Nr[None, :, 1] * of; tip = rng.uniform(.80, 1., n)[:, None]; Wd = r['w'] * ss * np.where(t[None] < tip, np.clip((tip - t[None]) / .15, .25, 1), 0); on = t[None] < tip
        dep = (.10 + .75 * (q + 1) / K * .3 + .30 * (1 - o ** 2) + rng.uniform(0, .12, n))[:, None] + .16 * t[None]; dep = np.where(on, dep, -2.); sh = np.exp(rng.normal(0, r.get('tint', .08), n))[:, None] * (.80 + .20 * (1 - np.abs(of) / np.maximum(bd, 1e-6)[None]).clip(0, 1)) * (.88 + .12 * t[None]); C = c[None, None] * sh[..., None] * (1 + rng.normal(0, .02, (n, 1, 3))); sl = np.clip(of / np.maximum(bd, 1e-6)[None], -1, 1) * r.get('slope', .8); _stamp(w, h, X, Y, Wd, dep, C, sl * Nr[None, :, 0], sl * Nr[None, :, 1], buf, key)
    a = (key >= 0).astype('f4'); ds = lambda q: q.reshape(H, ss, W, ss, -1).mean((1, 3)); A_ = ds(a)[..., 0]; return A_, ds(buf * a[..., None]) / np.maximum(A_, 1e-6)[..., None]


def bleed(im, a, it=40):
    cur = np.where((a > .03)[..., None], im, 0); m = a > .03; mean = (im * a[..., None]).sum((0, 1)) / max(a.sum(), 1e-6)
    for _ in range(it):
        q = np.zeros_like(cur); c = np.zeros(m.shape, 'f4')
        for ax, d in ((0, 1), (0, -1), (1, 1), (1, -1)): q += np.roll(cur * m[..., None], d, ax); c += np.roll(m, d, ax)
        g = ~m & (c > 0)
        if not g.any(): break
        cur[g] = (q / np.maximum(c, 1)[..., None])[g]; m |= g
    cur[~m] = mean; return cur


def ragged(rng, cw, ch):
    """strands begin at different heights: a straight opaque root edge shows as a rectangle where a pale card lies on dark hair"""
    from scipy.ndimage import gaussian_filter1d as g
    a = g(rng.normal(size=cw), 1.3, mode='wrap'); b = g(rng.normal(size=cw), 9, mode='wrap'); r = np.clip(.10 + .045 * a / a.std() + .035 * b / b.std(), .015, .24); y = (np.arange(ch) + .5)[:, None] / ch; t = np.clip((y - r[None] + .02) / .05, 0, 1); return (t * t * (3 - 2 * t)).astype('f4')


def atlas(path, rows, cols=8, cw=256, ch=512, seed=1, rough=.6, nstr=.8, gain=1.25):
    """row 0 is the bottom row (v = 0); roots at the bottom of a cell. rough may be a list, one per row"""
    H, W = ch * len(rows), cw * cols; RGB = np.zeros((H, W, 3), 'f4'); AL = np.zeros((H, W), 'f4'); N = np.zeros((H, W, 3), 'f4'); R = np.zeros((H, W, 3), 'f4')
    for j, r in enumerate(rows):
        for i in range(cols):
            q = dict(r); 
            if i >= cols - r.get('sparse', 1) and 'curls' not in r: q.update(n=max(6, int(r['n'] * .22)), n2=0, clumps=2, lmin=.7, tint=.15)
            A, B = (curlcell if 'curls' in q else cell)(np.random.default_rng([seed, j, i]), cw, ch, q); A = A * ragged(np.random.default_rng([seed, j, i, 7]), cw, ch); A[:, :2] = 0; A[:, -2:] = 0; sl = (slice(j * ch, (j + 1) * ch), slice(i * cw, (i + 1) * cw)); RGB[sl] = bleed(B[..., :3], A); AL[sl] = A; n = np.stack([B[..., 3] * nstr, B[..., 4] * nstr, np.sqrt(np.clip(1 - (B[..., 3] ** 2 + B[..., 4] ** 2) * nstr ** 2, .1, 1))], 2); n[A < .03] = (0, 0, 1); N[sl] = n / np.linalg.norm(n, axis=2, keepdims=True); R[sl] = (1., rough[j] if isinstance(rough, (list, tuple)) else rough, 0)
    save = lambda a, s, m: Image.fromarray((np.clip(a, 0, 1)[::-1] * 255 + .5).astype('u1'), m).save(path + s, compress_level=6); save(np.concatenate([l2s(RGB), np.clip(AL * gain, 0, 1)[..., None]], 2), '_BaseColor.png', 'RGBA'); save(N * .5 + .5, '_Normal.png', 'RGB'); save(R[::4, ::4], '_ORM.png', 'RGB')


class Field:
    """signed distance and normal of a body on a grid, from dense surface points with normals"""
    def __init__(s, P, N, h=.008, pad=.06):
        from scipy.spatial import cKDTree
        s.h = h; s.lo = P.min(0) - pad; n = np.ceil((P.max(0) + pad - s.lo) / h).astype(int) + 1; g = np.stack(np.meshgrid(*[np.arange(k) * h + s.lo[i] for i, k in enumerate(n)], indexing='ij'), -1).reshape(-1, 3); t = cKDTree(P); d, i = t.query(g, k=4, workers=8, distance_upper_bound=pad); ok = np.isfinite(d[:, 3]); w = 1 / (d[ok] + 1e-4) ** 2; q = g[ok][:, None] - P[i[ok]]; sd = (q * N[i[ok]]).sum(2); sg = np.sign((sd * w).sum(1)); v = np.full(len(g), pad); v[ok] = sg * np.where(np.abs((sd * w).sum(1) / w.sum(1)) < d[ok, 0] * 1.01, np.maximum(np.abs((sd * w).sum(1) / w.sum(1)), 0), d[ok, 0]); s.D = v.reshape(n).astype('f4')


def surface_points(v, f, vn, step, rng=None):
    """a dense, even set of points on a mesh with smooth normals"""
    rng = rng or np.random.default_rng(0); a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 2; n = int(a.sum() / step ** 2) + 1; P, N, fi, B = scatter(v, f, vn, np.ones(len(f)), n, rng); return np.r_[v, P], np.r_[vn, N]


def scatter(v, f, vn, dens, n, rng):
    """n roots spread evenly by area times density, whatever the triangulation"""
    a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 2 * dens; c = np.cumsum(a); u = (np.arange(n) + rng.random(n)) / n * c[-1]; i = np.minimum(np.searchsorted(c, u), len(f) - 1); r = np.sqrt(rng.random(n)); q = rng.random(n); b = np.stack([1 - r, r * (1 - q), r * q], 1); return (v[f[i]] * b[..., None]).sum(1), nrm((vn[f[i]] * b[..., None]).sum(1)), i, b


@njit(cache=True)
def _darts(nb, ds, r, o, dead):
    keep = np.zeros(len(o), np.bool_)
    for i in o:
        if dead[i]: continue
        ok = True
        for k in range(nb.shape[1]):
            if ds[i, k] < r[i] and keep[nb[i, k]]: ok = False; break
        keep[i] = ok
    return keep


def even(v, f, vn, dens, n, rng, over=5):
    """like scatter, but no root close to another: random roots leave bald spots between heaps"""
    from scipy.spatial import cKDTree
    P, N, i, b = scatter(v, f, vn, dens, n * over, rng); k = min(40, len(P)); d, nb = cKDTree(P).query(P, k=k, workers=8); d = np.where((N[nb] * N[:, None]).sum(2) > .3, d, 9.); d[:, 0] = 9.; q = dens[i] / dens.max(); sp = 1 / np.sqrt(np.maximum(q, 1e-6)); a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 2; r0 = np.sqrt((a * dens / dens.max()).sum() / n); lo, hi = .2 * r0, 1.3 * r0; o = rng.permutation(len(P)); dead = np.zeros(len(P), bool)
    for _ in range(14):
        m = (lo + hi) / 2; keep = _darts(nb, d, m * sp, o, dead); lo, hi = (m, hi) if keep.sum() > n else (lo, m)
    return P[keep], N[keep], i[keep], b[keep]


@njit(fastmath=True, cache=True)
def _sd(D, lo, h, x, y, z):
    a = (x - lo[0]) / h; b = (y - lo[1]) / h; c = (z - lo[2]) / h; i = min(max(int(a), 0), D.shape[0] - 2); j = min(max(int(b), 0), D.shape[1] - 2); k = min(max(int(c), 0), D.shape[2] - 2); a -= i; b -= j; c -= k; r = 0.
    for p in range(2):
        for q in range(2):
            for s in range(2): r += D[i + p, j + q, k + s] * (a if p else 1 - a) * (b if q else 1 - b) * (c if s else 1 - c)
    return r


@njit(parallel=True, fastmath=True, cache=True)
def _march(D, lo, h, P, N, T, L, lift, bend, droop, hug, sink, seg, curl, cph, K, hold):
    n = len(P); Q = np.zeros((n, K + 1, 3)); M = np.zeros((n, K + 1, 3))
    for i in prange(n):
        x, y, z = P[i] - N[i] * sink[i]; nx, ny, nz = N[i]; tx, ty, tz = T[i]; Q[i, 0] = (x, y, z); M[i, 0] = N[i]; st = L[i] / seg[i]; bx = ny * tz - nz * ty; by = nz * tx - nx * tz; bz = nx * ty - ny * tx
        for j in range(1, K + 1):
            if j > seg[i]: Q[i, j] = Q[i, j - 1]; M[i, j] = M[i, j - 1]; continue
            u = (j - .5) / seg[i]; a = lift[i] * (1 - bend[i] * u); cs = math.cos(a); sn = math.sin(a); cu = curl[i] * math.sin(cph[i] + u * 5.0); dx = tx * cs + nx * sn + bx * cu; dy = ty * cs + ny * sn + by * cu; dz = tz * cs + nz * sn + bz * cu - droop[i] * u; r = st / math.sqrt(dx * dx + dy * dy + dz * dz); x += dx * r; y += dy * r; z += dz * r; e = h * .7
            gx = _sd(D, lo, h, x + e, y, z) - _sd(D, lo, h, x - e, y, z); gy = _sd(D, lo, h, x, y + e, z) - _sd(D, lo, h, x, y - e, z); gz = _sd(D, lo, h, x, y, z + e) - _sd(D, lo, h, x, y, z - e); g = math.sqrt(gx * gx + gy * gy + gz * gz)
            if g > e * .5:
                gx /= g; gy /= g; gz /= g; d = _sd(D, lo, h, x, y, z); t_ = j / seg[i]; pr = 1 - (1 - t_ / .4) ** 2 if t_ < .4 else 1 - .8 * ((t_ - .4) / .6) ** 1.4; pr = pr if hold[i] < 5 else t_; w = hug[i] * L[i] * pr
                if d < w: x += gx * (w - d); y += gy * (w - d); z += gz * (w - d)
                w = .0008 + hold[i] * L[i] * pr
                if d > w: w = .95 * (d - w); x -= gx * w; y -= gy * w; z -= gz * w
                nx = nx * .35 + gx * .65; ny = ny * .35 + gy * .65; nz = nz * .35 + gz * .65; g = 1 / math.sqrt(nx * nx + ny * ny + nz * nz + 1e-12); nx *= g; ny *= g; nz *= g; q = tx * nx + ty * ny + tz * nz; tx -= q * nx; ty -= q * ny; tz -= q * nz; g = 1 / math.sqrt(tx * tx + ty * ty + tz * tz + 1e-12); tx *= g; ty *= g; tz *= g; bx = ny * tz - nz * ty; by = nz * tx - nx * tz; bz = nx * ty - ny * tx
            Q[i, j] = (x, y, z); M[i, j] = (nx, ny, nz)
    return Q, M


def cards(fd, P, N, D, L, W, lift, seg, rng, row, nrow, cols, sparse=1, fly=.08, roll=12., bend=.6, droop=0., hug=.10, sink=.001, curl=0., widen=1., nmix=.16, round_=.22, mirror=True, flymul=1.18, hold=9.):
    """L, W metres; lift degrees; hug, hold: least and greatest height of the tip over the skin, in lengths: an arch that comes back to the skin at the tip, so that no side shows the undersides of its cards; row: atlas row per card. returns v, n, uv, f, card id"""
    n = len(P); b_ = lambda a: np.broadcast_to(np.asarray(a, float), n).astype('f8').copy(); T = nrm(D - (D * N).sum(1, keepdims=True) * N); T = nrm(T + np.cross(N, T) * rng.normal(0, .10, n)[:, None]); fl = rng.random(n) < fly; L = b_(L) * np.where(fl, flymul, 1.); seg = np.broadcast_to(seg, n).astype('i8').copy(); K = int(seg.max()); lf = np.radians(b_(lift) * rng.uniform(.7, 1.3, n) * np.where(fl, 1.4, 1.)); Q, M = _march(fd.D, fd.lo, fd.h, P.astype('f8'), N.astype('f8'), T, L, lf, b_(bend), b_(droop), b_(hug), b_(sink), seg, b_(curl) * rng.choice([-1., 1.], n), rng.uniform(0, 3., n), K, b_(hold))
    col = np.where(fl, rng.integers(cols - sparse, cols, n), rng.integers(0, cols - sparse, n)); mi = (rng.random(n) < .5) if mirror else np.zeros(n, bool); ro = np.radians(rng.normal(0, 1, n) * b_(roll)); Vs, Ns, Us, Fs, Is = [], [], [], [], []; base = 0; W = b_(W)
    for k in np.unique(seg):
        I = np.nonzero(seg == k)[0]; m = len(I); R = Q[I, :k + 1]; Nn = M[I, :k + 1]; dl = nrm(np.gradient(R, axis=1)); sd = nrm(np.cross(Nn, dl)); up = nrm(np.cross(dl, sd)); r = ro[I][:, None, None]; s2 = sd * np.cos(r) + up * np.sin(r); u2 = up * np.cos(r) - sd * np.sin(r); t = np.linspace(0, 1, k + 1); w = W[I][:, None, None] * (1 + (widen - 1) * t)[None, :, None]; A, B = R - s2 * w / 2, R + s2 * w / 2; bn = nrm(Nn * (1 - nmix) + u2 * nmix); v = np.stack([A, B], 2).reshape(-1, 3); vn = np.stack([nrm(bn - s2 * round_), nrm(bn + s2 * round_)], 2).reshape(-1, 3); ua = np.where(mi[I], .985, .015); u = np.zeros((m, k + 1, 2, 2)); u[:, :, 0, 0] = ((col[I] + ua) / cols)[:, None]; u[:, :, 1, 0] = ((col[I] + 1 - ua) / cols)[:, None]; u[..., 1] = ((row[I][:, None] + .004 + t[None] * .990) / nrow)[..., None]
        q = np.array([f for j in range(k) for f in ((2 * j, 2 * j + 1, 2 * j + 3), (2 * j, 2 * j + 3, 2 * j + 2))]); g = np.cross(v.reshape(m, -1, 3)[:, 1] - v.reshape(m, -1, 3)[:, 0], v.reshape(m, -1, 3)[:, 2] - v.reshape(m, -1, 3)[:, 0]); bad = (g * Nn[:, 0]).sum(1) < 0; F = q[None] + (np.arange(m) * (2 * k + 2))[:, None, None] + base; F[bad] = F[bad][:, :, ::-1]; Vs.append(v); Ns.append(vn); Us.append(u.reshape(-1, 2)); Fs.append(F.reshape(-1, 3)); Is.append(np.repeat(I, 2 * k + 2)); base += len(v)
    return np.concatenate(Vs), np.concatenate(Ns), np.concatenate(Us), np.concatenate(Fs), np.concatenate(Is)


def coverage(P, L, V, F, tol=.004):
    """no bald patch: every furred skin point P (coat length L there) must have hair cards close over it. stops the build if more than `tol` have none"""
    from scipy.spatial import cKDTree
    a = V[F]; C = np.concatenate([a.mean(1), (a[:, 0] + a[:, 1]) / 2, (a[:, 1] + a[:, 2]) / 2]); d, _ = cKDTree(C).query(P, workers=8); bare = d > np.maximum(.0065, .45 * L); print('  coverage: furred points', len(P), 'bare', int(bare.sum()), 'worst %.1f mm' % (d.max() * 1e3), 'at', P[d.argmax()].round(3), flush=True); assert bare.mean() < tol, 'bald patch'

"""A small software renderer (numba) for looking at models without the shared GPU queue: alpha-tested cards, normal maps, GGX, a photographic sky as ~40
shadow-casting lights. It answers in seconds; the pictures that count still come from studio.py.
  rast.py out.jpg a.glb [--mode lit|clay|tex] [--view az:el[:x,y,z,halfsize]]... [--px 700] [--light overcast|sun] [--cols 4] [--noflip] [--ground]
az 0 looks at the nose (camera on +X), 90 at the left side (+Y)."""
import sys, os, math, numpy as np
from numba import njit, prange
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE)


@njit(parallel=True, fastmath=True, cache=True)
def raster(S, F, W, H, uv, amask, alpha, cut, bands=20):
    """S (N,3): pixel x, y and depth (smaller is nearer; for perspective pass 1/w-linear depth). alpha: u1 image, row 0 top; only where amask"""
    Z = np.full((H, W), np.float32(1e30)); T = np.full((H, W), -1, np.int32); B = np.zeros((H, W, 2), np.float32); ah, aw = alpha.shape
    for b in prange(bands):
        y0 = H * b // bands; y1 = H * (b + 1) // bands
        for t in range(F.shape[0]):
            i, j, k = F[t, 0], F[t, 1], F[t, 2]; ay = S[i, 1]; by = S[j, 1]; cy = S[k, 1]; lo = min(ay, by, cy); hi = max(ay, by, cy)
            if hi < y0 or lo >= y1: continue
            ax = S[i, 0]; bx = S[j, 0]; cx = S[k, 0]; xl = min(ax, bx, cx); xh = max(ax, bx, cx)
            if xh < 0 or xl >= W: continue
            az = S[i, 2]; bz = S[j, 2]; cz = S[k, 2]
            if az <= 0 or bz <= 0 or cz <= 0: continue
            d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
            if abs(d) < 1e-9: continue
            d = 1 / d
            for y in range(max(y0, int(math.ceil(lo - .5))), min(y1 - 1, int(math.floor(hi - .5))) + 1):
                py = y + .5
                for x in range(max(0, int(math.ceil(xl - .5))), min(W - 1, int(math.floor(xh - .5))) + 1):
                    px = x + .5; w1 = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) * d; w2 = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) * d; w0 = 1 - w1 - w2
                    if w0 < 0 or w1 < 0 or w2 < 0: continue
                    z = w0 * az + w1 * bz + w2 * cz
                    if z >= Z[y, x]: continue
                    if amask[t]:
                        u = w0 * uv[i, 0] + w1 * uv[j, 0] + w2 * uv[k, 0]; v = w0 * uv[i, 1] + w1 * uv[j, 1] + w2 * uv[k, 1]
                        fx = u * aw - .5; fy = v * ah - .5; ix = int(math.floor(fx)); iy = int(math.floor(fy)); gx = fx - ix; gy = fy - iy
                        a = (alpha[iy % ah, ix % aw] * (1 - gx) + alpha[iy % ah, (ix + 1) % aw] * gx) * (1 - gy) + (alpha[(iy + 1) % ah, ix % aw] * (1 - gx) + alpha[(iy + 1) % ah, (ix + 1) % aw] * gx) * gy
                        if a < cut: continue
                    Z[y, x] = z; T[y, x] = t; B[y, x, 0] = w1; B[y, x, 1] = w2
    return Z, T, B


@njit(parallel=True, fastmath=True, cache=True)
def shade(P, N, G, V, A, R, Ld, Lc, SM, Lf, amb, spec):
    """per pixel: sum of shadowed lights. SM (nl,s,s) depth maps, Lf (nl,3,4) world -> map pixel,pixel,depth"""
    n = P.shape[0]; out = np.zeros((n, 3), np.float32); s = SM.shape[1]
    for p in prange(n):
        r0 = 0.; r1 = 0.; r2 = 0.; al = max(R[p], .04) ** 2; k = al / 2; nv = max(1e-3, N[p, 0] * V[p, 0] + N[p, 1] * V[p, 1] + N[p, 2] * V[p, 2]); un = 0.
        for l in range(Ld.shape[0]):
            nl = N[p, 0] * Ld[l, 0] + N[p, 1] * Ld[l, 1] + N[p, 2] * Ld[l, 2]
            if nl <= 0: continue
            m = Lf[l]; x = m[0, 0] * P[p, 0] + m[0, 1] * P[p, 1] + m[0, 2] * P[p, 2] + m[0, 3]; y = m[1, 0] * P[p, 0] + m[1, 1] * P[p, 1] + m[1, 2] * P[p, 2] + m[1, 3]; z = m[2, 0] * P[p, 0] + m[2, 1] * P[p, 1] + m[2, 2] * P[p, 2] + m[2, 3]
            ix = int(x - .5); iy = int(y - .5); lit = 0.
            for dy in range(2):
                for dx in range(2):
                    qx = ix + dx; qy = iy + dy
                    if qx < 0 or qy < 0 or qx >= s or qy >= s or SM[l, qy, qx] > z: lit += .25
            if lit == 0: continue
            hx = V[p, 0] + Ld[l, 0]; hy = V[p, 1] + Ld[l, 1]; hz = V[p, 2] + Ld[l, 2]; hl = 1 / math.sqrt(hx * hx + hy * hy + hz * hz + 1e-9); nh = max(0., (N[p, 0] * hx + N[p, 1] * hy + N[p, 2] * hz) * hl); vh = max(0., (V[p, 0] * hx + V[p, 1] * hy + V[p, 2] * hz) * hl)
            a2 = al * al + .0015; dd = a2 / (math.pi * (nh * nh * (a2 - 1) + 1) ** 2); f = .04 + .96 * (1 - vh) ** 5; g = 1 / ((nv * (1 - k) + k) * (nl * (1 - k) + k)); sp = spec * dd * f * g * .25 * math.pi; w = nl * lit
            r0 += Lc[l, 0] * w * (A[p, 0] + sp); r1 += Lc[l, 1] * w * (A[p, 1] + sp); r2 += Lc[l, 2] * w * (A[p, 2] + sp)
        # second and third bounce inside the coat: what light the surface misses comes back tinted by its own colour
        out[p, 0] = r0 + amb[0] * A[p, 0] * (.10 + .5 * A[p, 0]); out[p, 1] = r1 + amb[1] * A[p, 1] * (.10 + .5 * A[p, 1]); out[p, 2] = r2 + amb[2] * A[p, 2] * (.10 + .5 * A[p, 2])
    return out


@njit(fastmath=True, parallel=True, cache=True)
def samp(img, u, v):
    h, w, c = img.shape; o = np.zeros((len(u), c), np.float32)
    for p in prange(len(u)):
        x = u[p] * w - .5; y = v[p] * h - .5; ix = int(math.floor(x)); iy = int(math.floor(y)); fx = x - ix; fy = y - iy
        for k in range(c): o[p, k] = (img[iy % h, ix % w, k] * (1 - fx) + img[iy % h, (ix + 1) % w, k] * fx) * (1 - fy) + (img[(iy + 1) % h, ix % w, k] * (1 - fx) + img[(iy + 1) % h, (ix + 1) % w, k] * fx) * fy
    return o


def nrm(v): return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
def s2l(x): return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def vnormals(v, f):
    g = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]); n = np.stack([np.bincount(f.ravel(), np.repeat(g[:, k], 3), len(v)) for k in range(3)], 1); return nrm(n)


def lights(name, n=44):
    """the studio's sky as n lights of equal power (cached)"""
    fn = dict(overcast='kloofendal_overcast_puresky', sun='kloofendal_48d_partly_cloudy_puresky')[name]; c = os.path.join(ROOT, 'Data/Photoreal/_cache/mammals', f'sky_{name}.npz')
    if not os.path.exists(c):
        raw = read_hdr(os.path.join(ROOT, 'Data/Photoreal/_cache/polyhaven/hdri', fn + '_4k.hdr')); h = raw.shape[0] // 8; im = raw[:h * 8].reshape(h, 8, -1, 8, 3).mean((1, 3)); W = im.shape[1]
        th = (np.arange(h) + .5) / h * np.pi; ph = (np.arange(W) + .5) / W * 2 * np.pi; T, Q = np.meshgrid(th, ph, indexing='ij'); D = np.stack([-np.sin(T) * np.cos(Q), np.sin(T) * np.sin(Q), np.cos(T)], -1).reshape(-1, 3); w = np.sin(T).ravel() * (np.pi / h) * (2 * np.pi / W); E = (im.reshape(-1, 3) * w[:, None]); lum = E @ [.2126, .7152, .0722]
        # split the brightest group again and again
        gr = [np.arange(len(D))]
        while len(gr) < n:
            sc = [lum[g].sum() * (1e-3 + (1 - np.linalg.norm((D[g] * lum[g][:, None]).sum(0)) / lum[g].sum())) if len(g) > 1 else 0 for g in gr]; k = int(np.argmax(sc)); g = gr.pop(k); c0 = np.average(D[g], 0, lum[g]); u, s, vt = np.linalg.svd((D[g] - c0) * np.sqrt(lum[g])[:, None], full_matrices=False); q = (D[g] - c0) @ vt[0]; o = np.argsort(q); cs = np.cumsum(lum[g][o]); m = np.searchsorted(cs, cs[-1] / 2) + 1; m = min(max(m, 1), len(g) - 1); gr += [g[o[:m]], g[o[m:]]]
        Ld = nrm(np.array([np.average(D[g], 0, lum[g]) for g in gr])); Lc = np.array([E[g].sum(0) for g in gr]) / np.pi; np.savez(c, d=Ld, c=Lc)
    z = np.load(c); return z['d'].astype('f4'), z['c'].astype('f4')


def read_hdr(p):
    b = open(p, 'rb').read(); i = b.index(b'\n\n') + 2; e = b.index(b'\n', i); _, H, _, W = b[i:e].split(); H, W = int(H), int(W); d = np.frombuffer(b, 'u1', offset=e + 1); out = _rle(d, H, W); return out[..., :3].astype('f4') * np.exp2(out[..., 3:].astype('f4') - 136)


@njit(cache=True)
def _rle(d, H, W):
    o = np.zeros((H, W, 4), np.uint8); p = 0
    for y in range(H):
        p += 4
        for c in range(4):
            x = 0
            while x < W:
                n = d[p]; p += 1
                if n > 128:
                    n -= 128; o[y, x:x + n, c] = d[p]; p += 1
                else: o[y, x:x + n, c] = d[p:p + n]; p += n
                x += n
    return o


class Scene:
    def __init__(s, parts, light='overcast', shadow=1800, ground=None, nl=44):
        V, N, U, F, M = [], [], [], [], []; k = 0; s.parts = parts
        for i, p in enumerate(parts):
            v = np.asarray(p['v'], 'f8'); V.append(v); N.append(p['n'] if p.get('n') is not None else vnormals(v, p['f'])); U.append(p['uv'] if p.get('uv') is not None else np.zeros((len(v), 2))); F.append(p['f'] + k); M.append(np.full(len(p['f']), i)); k += len(v)
        s.COL = np.concatenate([(np.asarray(p['col'],'f4') if p.get('col') is not None else np.ones((len(p['v']),3),'f4')) for p in parts] + ([np.ones((57*57,3),'f4')] if ground is not None else [])); s.V, s.N, s.U, s.F, s.M = np.concatenate(V).astype('f4'), np.concatenate(N).astype('f4'), np.concatenate(U).astype('f4'), np.concatenate(F).astype('i4'), np.concatenate(M); s.am = np.array([bool(p.get('mask')) for p in parts])[s.M]; al = [p['bc'][..., 3] for p in parts if p.get('mask') and p['bc'].shape[2] == 4]; s.al = np.ascontiguousarray(al[0]) if al else np.full((2, 2), 255, 'u1'); s.cut = 255 * next((p.get('cut', .35) for p in parts if p.get('mask')), .35)
        s.lo, s.hi = s.V.min(0), s.V.max(0); s.tex = {}; s.ground = ground
        if ground is not None:
            c = (s.lo + s.hi) / 2; r = 14; m = 56; k = len(s.V); g = np.linspace(-r, r, m + 1); gx, gy = np.meshgrid(c[0] + g * abs(g) / r, c[1] + g * abs(g) / r, indexing='ij'); q = np.stack([gx, gy, gx * 0 + ground], -1).reshape(-1, 3).astype('f4'); s.V = np.vstack([s.V, q]); s.N = np.vstack([s.N, np.tile(np.array([[0, 0, 1]], 'f4'), (len(q), 1))]); s.U = np.vstack([s.U, np.zeros((len(q), 2), 'f4')]); i, j = np.meshgrid(np.arange(m), np.arange(m), indexing='ij'); i = (i * (m + 1) + j).ravel() + k; gf = np.concatenate([np.stack([i, i + m + 1, i + m + 2], 1), np.stack([i, i + m + 2, i + 1], 1)]).astype('i4'); s.F = np.vstack([s.F, gf]); s.M = np.append(s.M, [len(parts)] * len(gf)); s.am = np.append(s.am, [False] * len(gf)); s.parts = parts + [dict(fac=(.13, .12, .08))]; s.ng = len(gf)
        if light:
            s.Ld, s.Lc = lights(light, nl); up = s.Ld[:, 2] > .02; s.amb = s.Lc.sum(0) * .55; s.Ld, s.Lc = s.Ld[up], s.Lc[up]; c = (s.lo + s.hi) / 2; R = np.linalg.norm(s.hi - s.lo) / 2 * 1.02; sm = []; lf = []; bias = R * 2 / shadow * 1.2 + .0006
            nf = len(s.F) - (s.ng if ground is not None else 0)
            for d in s.Ld:
                a = nrm(np.cross(d, [0, 0, 1.] if abs(d[2]) < .9 else [1., 0, 0])); b = np.cross(d, a); k = shadow / (2 * R); m = np.array([[*(a * k), shadow / 2 - a @ c * k], [*(b * k), shadow / 2 - b @ c * k], [*(-d), 2 * R + d @ c]], 'f4'); q = s.V @ m[:, :3].T + m[:, 3]; Z, _, _ = raster(q.astype('f4'), s.F[:nf], shadow, shadow, s.U, s.am, s.al, s.cut); sm.append(Z + bias); lf.append(m)
            s.SM, s.Lf = np.stack(sm), np.stack(lf).astype('f4')

    def shot(s, az, el, center=None, half=None, px=700, ss=2, mode='lit', flip=True, persp=True, fov=24., asp=1.0, exposure=1.0):
        c = np.array(center if center is not None else (s.lo + s.hi) / 2, float); d = np.array([math.cos(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(el))]); r = nrm(np.cross([0, 0, 1.], d)); u = np.cross(d, r); W, H = int(px * asp) * ss, px * ss
        if half is None:
            q = np.array([[x, y, z] for x in (s.lo[0], s.hi[0]) for y in (s.lo[1], s.hi[1]) for z in (s.lo[2], s.hi[2])]) - c; half = max(np.abs(q @ u).max(), np.abs(q @ r).max() / asp) * (1.10 if persp else 1.04)
        dist = half / math.tan(math.radians(fov / 2)) if persp else 100.; q = s.V - c; X, Y, Z = q @ r, q @ u, dist - q @ d; k = H / 2 / half
        if persp: w = dist / np.maximum(Z, 1e-3); Sx = np.stack([W / 2 + X * w * k, H / 2 - Y * w * k, np.where(Z > .01, 10 - 1 / np.maximum(Z, 1e-3) * .05, -1)], 1)
        else: Sx = np.stack([W / 2 + X * k, H / 2 - Y * k, Z], 1)
        zb, T, B = raster(Sx.astype('f4'), s.F, W, H, s.U, s.am, s.al, s.cut); iy, ix = np.nonzero(T >= 0); t = T[iy, ix]; b1, b2 = B[iy, ix].T; F = s.F[t]; w0 = np.stack([1 - b1 - b2, b1, b2], 1)
        if persp: z3 = Z[F]; w0 = w0 / z3; w0 /= w0.sum(1, keepdims=True)
        mix = lambda A: (A[F] * w0[..., None]).sum(1); P = mix(s.V); N = nrm(mix(s.N)); uv = mix(s.U); A = np.full((len(t), 3), .5, 'f4'); R = np.full(len(t), .75, 'f4'); eye = c + d * dist if persp else c + d * 1e4; Vw = nrm(eye - P); g = nrm(np.cross(s.V[F[:, 1]] - s.V[F[:, 0]], s.V[F[:, 2]] - s.V[F[:, 0]])); back = (g * Vw).sum(1) < 0
        mi = s.M[t]
        for i, p in enumerate(s.parts):
            k_ = np.nonzero(mi == i)[0]
            if not len(k_): continue
            fac = np.array(p.get('fac', (1, 1, 1)), 'f4')
            if mode != 'clay' or 'v' not in p:
                if p.get('bc') is not None: A[k_] = s2l(samp(p['bc'][..., :3], uv[k_, 0], uv[k_, 1]) / 255) * fac
                elif p.get('col') is not None: A[k_] = mix(s.COL)[k_] ** 2.2
                else: A[k_] = fac
                if p.get('orm') is not None: o_ = samp(p['orm'][..., :3], uv[k_, 0], uv[k_, 1]) / 255; R[k_] = o_[:, 1]; A[k_] = A[k_] * o_[:, :1] if mode == 'flat' else A[k_]
                if p.get('nr') is not None:
                    ff = F[k_]; e1, e2 = s.V[ff[:, 1]] - s.V[ff[:, 0]], s.V[ff[:, 2]] - s.V[ff[:, 0]]; d1, d2 = s.U[ff[:, 1]] - s.U[ff[:, 0]], s.U[ff[:, 2]] - s.U[ff[:, 0]]; det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]; sg = np.sign(det)[:, None]; tg = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * sg; n_ = N[k_]; tg = nrm(tg - (tg * n_).sum(1, keepdims=True) * n_); bt = -np.cross(n_, tg) * sg; bt *= 1.; m = samp(p['nr'][..., :3], uv[k_, 0], uv[k_, 1]) / 127.5 - 1; N[k_] = nrm(tg * m[:, :1] - bt * -m[:, 1:2] * -1 * -1 + n_ * m[:, 2:3]) if False else nrm(tg * m[:, :1] + np.cross(n_, tg) * (-sg) * m[:, 1:2] + n_ * m[:, 2:3])
        if flip: N[back] = -N[back]
        img = np.zeros((H, W, 3), 'f4')
        if mode in ('tex', 'flat'): img[iy, ix] = A; bg = .2 if mode == 'tex' else 1.
        elif mode == 'clay':
            L = nrm(np.array([r * .5 + u * .6 + d * .6, -r * .8 + u * .1 + d * .4, u])); sh = np.maximum(0, N @ L.T) @ [.62, .25, .18] + .06; img[iy, ix] = (sh * .62)[:, None]; bg = .03
        else:
            C = np.zeros((len(t), 3), 'f4'); C = shade(P.astype('f4'), N.astype('f4'), g.astype('f4'), Vw.astype('f4'), A, R, s.Ld, s.Lc, s.SM, s.Lf, s.amb.astype('f4'), 1.0); img[iy, ix] = C * exposure; bg = .42
        img[T < 0] = bg; img = img.reshape(px, ss, W // ss, ss, 3).mean((1, 3)); return tone(img) if mode == 'lit' else np.clip(l2s(img), 0, 1)


def l2s(x): return np.where(x <= .0031308, 12.92 * x, 1.055 * np.clip(x, 0, None) ** (1 / 2.4) - .055)
def tone(x):
    """close to AgX medium-high contrast in feel: soft shoulder, slightly lower saturation at the top"""
    x = np.maximum(x * .85, 0); y = x * (2.2 * x + .10) / (x * (2.1 * x + .75) + .12); m = y.mean(-1, keepdims=True); return np.clip(l2s(m + (y - m) * .92), 0, 1)


def sheet(ims, cols, path):
    from PIL import Image
    rows = [ims[i:i + cols] for i in range(0, len(ims), cols)]; W = max(sum(i.shape[1] for i in r) for r in rows); out = []
    for r in rows: a = np.concatenate(r, 1); out.append(np.pad(a, ((0, 0), (0, W - a.shape[1]), (0, 0))))
    Image.fromarray((np.concatenate(out, 0) * 255 + .5).astype('u1')).save(path, quality=92)


if __name__ == '__main__':
    import argparse, time, glb
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('src'); ap.add_argument('--mode', default='lit'); ap.add_argument('--view', action='append'); ap.add_argument('--px', type=int, default=700); ap.add_argument('--light', default='overcast'); ap.add_argument('--cols', type=int, default=4); ap.add_argument('--noflip', action='store_true'); ap.add_argument('--ground', action='store_true'); ap.add_argument('--ortho', action='store_true'); ap.add_argument('--ss', type=int, default=2); ap.add_argument('--asp', type=float, default=1.); a = ap.parse_args(); t0 = time.time()
    if a.src.endswith('.npz'): z = np.load(a.src); parts = [dict(v=z['v'], f=z['f'].astype('i8'), n=None, uv=None)]
    else: parts = glb.load(a.src)
    print('tris', [(p.get('name'), len(p['f'])) for p in parts]); sc = Scene(parts, a.light if a.mode == 'lit' else None, ground=0. if a.ground else None); print('bounds', sc.lo.round(3), sc.hi.round(3), 'setup %.0fs' % (time.time() - t0)); ims = []
    for v in a.view or ['90:5', '35:15', '0:8', '-90:5']:
        q = v.split(':'); c = [float(x) for x in q[2].split(',')] if len(q) > 2 else None; ims.append(sc.shot(float(q[0]), float(q[1]), c[:3] if c else None, c[3] if c else None, a.px, a.ss, a.mode, not a.noflip, not a.ortho, asp=a.asp))
    sheet(ims, a.cols, a.out); print('done %.0fs' % (time.time() - t0))

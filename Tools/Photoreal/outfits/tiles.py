"""Small tiling pictures at thread scale, made once: 2/2 wool twill (wadmal), linen tabby, and riveted mail.

  .../venv/bin/python Tools/Photoreal/outfits/tiles.py        -> _cache/outfits/tiles/<name>.npz  (rgb: colour, mean 1; h: height in m; a: cover; size m)

The wool herringbone, hessian, felt and hides are CC0 scans (see cloths.SCANS). There is no CC0 scan of a hand-woven 2/2 twill or of
hand-made mail, so those are built thread by thread / ring by ring here, with the fibre look taken from the herringbone scan's.
"""
import os

import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter

from body import CACHE

OUT = os.path.join(CACHE, "tiles")
TAU = 2 * np.pi


def pnoise(n, size, seed, octaves=3):
    """Periodic value noise on n x n, `size` = cells across for the first octave (tuple y, x)."""
    r = np.random.default_rng(seed)
    out, a, t = 0, 1.0, 0
    sy, sx = (size, size) if np.isscalar(size) else size
    y, x = np.meshgrid(np.arange(n) / n, np.arange(n) / n, indexing="ij")
    for o in range(octaves):
        gy, gx = int(sy * 2 ** o), int(sx * 2 ** o)
        g = r.normal(0, 1, (gy, gx))
        fy, fx = y * gy, x * gx
        iy, ix = fy.astype(int), fx.astype(int)
        ty, tx = fy - iy, fx - ix
        ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
        v = (g[iy % gy, ix % gx] * (1 - tx) + g[iy % gy, (ix + 1) % gx] * tx) * (1 - ty) + (g[(iy + 1) % gy, ix % gx] * (1 - tx) + g[(iy + 1) % gy, (ix + 1) % gx] * tx) * ty
        out = out + a * v; t += a; a *= 0.5
    return out / t


@njit(cache=True)
def hairs(n, P, W, seed, acc, hgt):
    """Draw curved hairs (x, y, angle, length px, curl, tone) with soft 1-px brushes; wraps."""
    np.random.seed(seed)
    for k in range(len(P)):
        x, y, a, L, c, t = P[k]
        m = int(L * 1.5)
        for i in range(m):
            a += c + np.random.normal() * 0.05
            x += np.cos(a) / 1.5; y += np.sin(a) / 1.5
            ix, iy = int(np.floor(x)), int(np.floor(y))
            fx, fy = x - ix, y - iy
            e = min(1.0, 4.0 * min(i, m - i) / m) * W
            for q in range(2):
                for p in range(2):
                    w = (fx if p else 1 - fx) * (fy if q else 1 - fy) * e
                    j, l = (iy + q) % n, (ix + p) % n
                    acc[j, l] = acc[j, l] * (1 - w) + t * w
                    hgt[j, l] = max(hgt[j, l], w)


def weave(n, nw, nf, over, seed, warpw=1.06, weftw=1.06, amp=0.34, slub=0.10, warp_tone=1.0, weft_tone=1.0, twist=0.18, fuzz=9000, fibre=0.13, per_yarn=0.07, hairlen=(18, 70), wob=0.13):
    """nw warp and nf weft threads across an n-px tile. over(i, j) True where warp i lies on weft j."""
    r = np.random.default_rng(seed)
    y, x = np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(n) + 0.5) / n, indexing="ij")
    wx, wy = pnoise(n, (6, 24), seed + 1), pnoise(n, (24, 6), seed + 2)
    u, v = x * nw + wob * wx, y * nf + wob * wy
    best = np.full((n, n), -9.0); tone = np.ones((n, n)); fib = np.zeros((n, n))
    iw0, jf0 = np.floor(u).astype(int), np.floor(v).astype(int)
    tw = r.normal(0, per_yarn, nw); tf = r.normal(0, per_yarn, nf)
    ww = 1 + slub * pnoise(n, (nf // 4, nw), seed + 3, 2); wf = 1 + slub * pnoise(n, (nf, nw // 4), seed + 4, 2)
    fine = pnoise(n, n // 6, seed + 5, 2)

    def lift(i, t, warp):          # smooth over/under along a thread; t = coordinate in crossing threads
        j = np.floor(t).astype(int); f = t - j - 0.5
        s = lambda k: np.where(over(i, k) if warp else ~over(k, i), 1.0, -1.0)
        a, b = s(j), np.where(f > 0, s(j + 1), s(j - 1))
        k = np.clip(np.abs(f) * 2, 0, 1) ** 2 * 0.5
        return a * (1 - k) + b * k
    for d in (0, -1, 1):
        for warp in (True, False):
            c = (iw0 if warp else jf0) + d
            m = nw if warp else nf
            p = (u if warp else v) - c - 0.5
            w = (warpw * ww if warp else weftw * wf) * 0.5
            prof = np.clip(1 - (p / w) ** 2, 0, None)
            z = lift(c % m if False else c, v if warp else u, warp) * amp + np.sqrt(prof) * 0.5
            along, m2 = (v, 1) if warp else (u, -1)
            st = np.sin((along * 1.0 + p * 1.25 * m2) * TAU * 2.0 + 1.7 * fine + c * 1.9)            # the spin of the yarn
            z = np.where(prof > 0, z + 0.035 * st, -9)
            k = z > best
            best = np.where(k, z, best)
            t = (warp_tone if warp else weft_tone) * (1 + (tw if warp else tf)[c % m]) * (0.80 + 0.26 * np.sqrt(np.clip(prof, 0, 1))) * (1 + twist * 0.5 * st)
            tone = np.where(k, t, tone)
    h = np.maximum(best, -0.55)
    tone = tone * (0.72 + 0.34 * np.clip((h + 0.45) / 1.2, 0, 1)) * (1 + fibre * fine)
    acc, hg = tone.copy(), np.zeros((n, n))
    P = np.column_stack([r.uniform(0, n, fuzz), r.uniform(0, n, fuzz), r.uniform(0, TAU, fuzz), r.uniform(*hairlen, fuzz), r.normal(0, 0.035, fuzz), tone.mean() * np.exp(r.normal(0.06, 0.20, fuzz))])
    hairs(n, P, 0.62, seed, acc, hg)
    acc = 0.35 * tone + 0.65 * acc
    return acc, h + 0.16 * hg


def save(name, rgb, h, size, a=None):
    rgb = rgb / rgb.mean((0, 1), keepdims=True)
    np.savez_compressed(os.path.join(OUT, name + ".npz"), rgb=rgb.astype(np.float32), h=(h - h.mean()).astype(np.float32), a=(np.ones(h.shape) if a is None else a).astype(np.float32), size=size)


def melange(t, seed, warm=0.05):
    """Undyed or unevenly dyed wool: fibres lean warm and cool."""
    n = len(t)
    k = pnoise(n, n // 5, seed, 2)[..., None] * warm
    return t[..., None] * (1 + k * np.array([1.0, 0.1, -1.0]))


def mail(n=1536, cols=8, rows=8, d=0.0084, wire=0.00118, seed=2):
    """European 4-in-1: rows lean up and down in turn, every ring passes through four others. Rows of punched and of riveted rings."""
    pu, pv = d * 0.735, d * 0.455
    W, H = cols * pu, rows * pv
    nx = n; ny = int(round(n * H / W))
    s = nx / W
    Z = np.full((ny, nx), -1.0); T = np.zeros((ny, nx)); NZ = np.zeros((ny, nx))
    r = np.random.default_rng(seed)
    R = d / 2 - wire / 2
    a = np.linspace(0, TAU, 2200, endpoint=False); b = np.linspace(0, TAU, 170, endpoint=False)
    A, B = np.meshgrid(a, b, indexing="ij")
    for j in range(-2, rows + 2):
        for i in range(-2, cols + 2):
            q = np.random.default_rng((j % rows) * 97 + (i % cols) + 1000 * seed)
            riv = j % 2 == 0
            ex, ey = 1 + q.normal(0, 0.018), 1 + q.normal(0, 0.018)
            fl = 0.86 if riv else 0.72                                      # punched rings are flat, riveted ones round wire hammered at the lap
            rw = wire / 2 * (1 + 0.0 * A)
            a0 = q.uniform(-0.55, 0.55) - np.pi / 2
            lap = np.exp(-(((A - a0 + np.pi) % TAU - np.pi) / 0.27) ** 2) * riv
            rr = R + rw * (1 + 0.55 * lap) * np.cos(B)
            z = rw * fl * (1 - 0.25 * lap) * np.sin(B)
            hd = np.exp(-((((A - a0 + np.pi) % TAU - np.pi) / 0.085) ** 2 + ((B - np.pi / 2) / 0.85) ** 2) ** 2) * riv
            z = z + hd * wire * 0.42
            X, Y = rr * np.cos(A) * ex, rr * np.sin(A) * ey
            t = (0.62 if j % 2 else -0.62) + q.normal(0, 0.05); t2 = q.normal(0, 0.07)
            Y, z = Y * np.cos(t) - z * np.sin(t), Y * np.sin(t) + z * np.cos(t)
            X, z = X * np.cos(t2) + z * np.sin(t2), z * np.cos(t2) - X * np.sin(t2)
            px = ((i + 0.5 + 0.5 * (j % 2)) * pu + X + q.normal(0, 0.00018)) * s; py = ((j + 0.5) * pv + Y + q.normal(0, 0.00018)) * s
            kx, ky = np.floor(px).astype(int), np.floor(py).astype(int)
            ok = (kx >= 0) & (kx < nx) & (ky >= 0) & (ky < ny) & (z > -0.004)
            o = np.argsort(z[ok]); kx, ky, zz = kx[ok][o], ky[ok][o], z[ok][o]
            m = zz > Z[ky, kx]
            tone = np.exp(q.normal(0, 0.16))
            np.maximum.at(Z, (ky[m], kx[m]), zz[m])
            own = Z[ky, kx] == zz
            T[ky[own], kx[own]] = tone
    a = (Z > -0.9)
    from scipy.ndimage import median_filter
    Zf = np.where(a, Z, np.nan)
    hole = ~a
    # close pin holes of the splatting
    m = median_filter(np.where(a, Z, -1), 5, mode="wrap"); fix = hole & (m > -0.9)
    Z = np.where(fix, m, Z); T = np.where(fix, median_filter(T, 5, mode="wrap"), T); a = Z > -0.9
    lo = Z[a].min()
    h = np.where(a, Z, lo - 0.0004)
    # contact shade: how deep a point lies under its neighbours
    occ = np.clip((gaussian_filter(h, 0.0009 * s, mode="wrap") - h) / 0.0011, 0, 1) * 0.6 + np.clip((gaussian_filter(h, 0.0022 * s, mode="wrap") - h) / 0.0016, 0, 1) * 0.4
    c = np.where(a, T, 0.0) * (1 - 0.75 * occ)
    rgb = np.repeat(c[..., None], 3, -1)
    rgb = rgb / rgb[a].mean()
    np.savez_compressed(os.path.join(OUT, "mail.npz"), rgb=rgb.astype(np.float32), h=(h - h[a].mean()).astype(np.float32), a=a.astype(np.float32), size=np.array([W, H]), ring=T.astype(np.float32))


if __name__ == "__main__":
    import sys
    os.makedirs(OUT, exist_ok=True)
    if "mail" in sys.argv:
        mail(); sys.exit()
    tw = lambda i, j: np.mod(i + j, 4) < 2
    hb = lambda i, j: np.mod(np.where(np.mod(np.floor_divide(i, 8), 2) == 0, i, -i - 1) + j, 4) < 2
    tb = lambda i, j: np.mod(i + j, 2) < 1
    s = 0.0105
    t, h = weave(2048, 88, 80, tw, 3, warpw=1.02, weftw=1.16, weft_tone=1.10, warp_tone=0.90, fuzz=15000)
    save("wadmal", melange(t, 5), gaussian_filter(h, 1.2, mode="wrap") * 0.00050, np.array([0.094, 0.094]))
    t, h = weave(2048, 96, 88, hb, 13, warpw=1.02, weftw=1.14, weft_tone=1.12, warp_tone=0.88, fuzz=15000)
    save("wadmalh", melange(t, 6), gaussian_filter(h, 1.2, mode="wrap") * 0.00050, np.array([0.100, 0.100]))
    t, h = weave(2048, 112, 104, tb, 23, warpw=0.92, weftw=0.95, amp=0.30, slub=0.22, fuzz=2500, per_yarn=0.09, fibre=0.10, twist=0.10, hairlen=(10, 40), wob=0.20)
    save("linen", melange(t, 7, 0.03), h * 0.00034, np.array([0.100, 0.100]))
    mail()
    from PIL import Image
    S = []
    for k in ("wadmal", "wadmalh", "linen", "mail"):
        z = np.load(os.path.join(OUT, k + ".npz"))
        c, h, sz = z["rgb"].mean(-1), z["h"], z["size"]
        px = sz[0] / c.shape[1]
        gy, gx = np.gradient(h, px)
        nn = 1 / np.sqrt(1 + gx ** 2 + gy ** 2)
        l = np.clip((-gx * -0.45 + gy * 0.0 + -gy * -0.45 + 0.77) * nn, 0, 2)
        im = np.clip(c * l * 0.35, 0, 1)
        k_ = int(0.03 / px)
        im = np.asarray(Image.fromarray((im[:k_, :k_] ** (1 / 2.2) * 255).astype(np.uint8)).resize((700, 700), Image.LANCZOS))
        S.append(im)
    Image.fromarray(np.concatenate(S, 1)).save(os.path.join(OUT, "look.png"))

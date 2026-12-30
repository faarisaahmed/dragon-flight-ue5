"""Materials in texture space: real CC0 scans at true scale (wool herringbone and twill, linen, hessian, felt, hides) plus sewn
detail (seams, hems, stitches, quilting), rings, fur and wear that follows the garment's shape and the wearer's height."""
import glob
import os

import numpy as np
from numba import njit, prange
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

from body import CACHE, ROOT

Image.MAX_IMAGE_PIXELS = None
PC = os.path.join(ROOT, "Data", "Photoreal", "_cache")
TAU = 2 * np.pi


def lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def st(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ noise
@njit(cache=True, parallel=True, fastmath=True)
def _perlin(P, seed):
    n = len(P)
    out = np.empty(n, np.float32)

    def g(ix, iy, iz, fx, fy, fz):
        h = (ix * 374761393 + iy * 668265263 + iz * 2147483647 + seed * 1274126177) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        h = (h ^ (h >> 16)) & 15
        u = fx if h < 8 else fy
        v = fy if h < 4 else (fx if h == 12 or h == 14 else fz)
        return (u if h & 1 == 0 else -u) + (v if h & 2 == 0 else -v)
    for i in prange(n):
        x, y, z = P[i, 0], P[i, 1], P[i, 2]
        X, Y, Z = int(np.floor(x)), int(np.floor(y)), int(np.floor(z))
        x -= X; y -= Y; z -= Z
        u, v, w = x * x * x * (x * (x * 6 - 15) + 10), y * y * y * (y * (y * 6 - 15) + 10), z * z * z * (z * (z * 6 - 15) + 10)
        a = g(X, Y, Z, x, y, z) * (1 - u) + g(X + 1, Y, Z, x - 1, y, z) * u
        b = g(X, Y + 1, Z, x, y - 1, z) * (1 - u) + g(X + 1, Y + 1, Z, x - 1, y - 1, z) * u
        c = g(X, Y, Z + 1, x, y, z - 1) * (1 - u) + g(X + 1, Y, Z + 1, x - 1, y, z - 1) * u
        d = g(X, Y + 1, Z + 1, x, y - 1, z - 1) * (1 - u) + g(X + 1, Y + 1, Z + 1, x - 1, y - 1, z - 1) * u
        out[i] = (a * (1 - v) + b * v) * (1 - w) + (c * (1 - v) + d * v) * w
    return out


PX = [0.0005]


def fbm(P, size, octaves=4, seed=0, gain=0.5, ridged=False):
    """P (..., 2|3) metres, size = the biggest feature. About -1..1. Coarse noise is worked out on every k-th texel only."""
    if P.ndim == 3 and min(P.shape[:2]) > 64:
        # how much of P one texel spans here (P may be stretched)
        c = P[P.shape[0] // 2 - 8:P.shape[0] // 2 + 8, P.shape[1] // 2 - 8:P.shape[1] // 2 + 8]
        st_ = max(np.median(np.linalg.norm(np.diff(c, axis=0), axis=-1)), np.median(np.linalg.norm(np.diff(c, axis=1), axis=-1)), 1e-9)
        k = int(size / 2.03 ** (octaves - 1) / st_ / 5)
        if k >= 2:
            k = min(k, 8)
            h, w = P.shape[:2]
            Q = np.pad(P, ((0, k + 1), (0, k + 1), (0, 0)), mode="edge")[::k, ::k]
            q = fbm_full(Q, size, octaves, seed, gain, ridged)
            return _up(q, h, w, k)
    return fbm_full(P, size, octaves, seed, gain, ridged)


@njit(cache=True, parallel=True, fastmath=True)
def _up(q, h, w, k):
    out = np.empty((h, w), np.float32)
    for y in prange(h):
        i = y // k; f = (y - i * k) / k
        for x in range(w):
            j = x // k; g = (x - j * k) / k
            out[y, x] = (q[i, j] * (1 - g) + q[i, j + 1] * g) * (1 - f) + (q[i + 1, j] * (1 - g) + q[i + 1, j + 1] * g) * f
    return out


def fbm_full(P, size, octaves=4, seed=0, gain=0.5, ridged=False):
    s = P.shape[:-1]
    q = P.reshape(-1, P.shape[-1]).astype(np.float64) / size
    if q.shape[1] == 2:
        q = np.column_stack([q, np.full(len(q), 0.37 + seed)])
    out, a, tot = 0, 1.0, 0
    for o in range(octaves):
        v = _perlin(q * 2.03 ** o + 17.3 * o, seed + o * 13)
        out = out + a * ((1 - 2 * np.abs(v)) if ridged else v * 1.45)
        tot += a
        a *= gain
    return (out / tot).reshape(s).astype(np.float32)


# ------------------------------------------------------------------ scans
_T = {}


def _img(f, gray=False):
    a = np.asarray(Image.open(f)).astype(np.float32)
    a = a / (65535 if a.max() > 255 else 255)
    a = a[..., :3] if a.ndim == 3 else a
    return a.mean(-1) if gray and a.ndim == 3 else a


SCANS = {  # name: (colour, height, width in metres of the picture, height amplitude in metres, high-pass sigma in m)
    "herring": ("polyhaven/tex/poly_wool_herringbone/diff.jpg", "polyhaven/tex/poly_wool_herringbone/disp.png", 0.30, 0.00026, 0.006),
    "twill": ("ambientcg/Fabric077/*Color.jpg", "ambientcg/Fabric077/*Displacement.jpg", 0.150, 0.00055, 0.01),
    "linen": ("polyhaven/tex/rough_linen/diff.jpg", "polyhaven/tex/rough_linen/disp.png", 0.27, 0.00035, 0.01),
    "hessian": ("polyhaven/tex/hessian_380/diff.jpg", "polyhaven/tex/hessian_380/disp.png", 0.22, 0.0005, 0.01),
    "felt": ("ambientcg/Fabric034/*Color.jpg", "ambientcg/Fabric034/*Displacement.jpg", 0.24, 0.0007, 0.02),
    "teddy": ("polyhaven/tex/curly_teddy_natural/diff.jpg", "polyhaven/tex/curly_teddy_natural/disp.png", 0.46, 0.0042, 0.03),
    "hide": ("polyhaven/tex/fabric_leather_02/diff.jpg", None, 0.50, 0.0005, 0.02),
    "pebble": ("polyhaven/tex/brown_leather/diff.jpg", "polyhaven/tex/brown_leather/disp.png", 0.40, 0.0005, 0.01),
    "worn": ("ambientcg/Leather014/*Color.jpg", "ambientcg/Leather014/*Displacement.jpg", 0.40, 0.0006, 0.01),
    "crack": ("ambientcg/Leather033A/*Color.jpg", "ambientcg/Leather033A/*Displacement.jpg", 0.30, 0.0005, 0.01),
    "rust": ("ambientcg/Metal021/*Color.jpg", None, 0.30, 0.0002, 0.02),
    "knit": ("polyhaven/tex/knitted_fleece/diff.jpg", "polyhaven/tex/knitted_fleece/disp.png", 1.05, 0.0022, 0.04),
}


def _fit(a, m, n):
    """Resize a tiling picture to m x n texels, wrapping at its borders (box-filtered when it gets smaller)."""
    H, W = a.shape
    pad = [max(4, int(np.ceil(4 * max(H / m, 1)))), max(4, int(np.ceil(4 * max(W / n, 1))))]
    b = np.pad(a, [(pad[0], pad[0]), (pad[1], pad[1])], mode="wrap").astype(np.float32)
    im = Image.fromarray(b)
    return np.asarray(im.resize((n, m), Image.LANCZOS if n < W else Image.BICUBIC, box=(pad[1], pad[0], pad[1] + W, pad[0] + H)))


def tile(name, px):
    """A tile of tiles.py at texels of about px metres: (colour, height, cover, size)."""
    k = (name, round(px * 1e6), "tile")
    if k not in _T:
        z = np.load(os.path.join(CACHE, "tiles", name + ".npz"))
        sz = z["size"]
        n, m = max(8, int(round(sz[0] / px))), max(8, int(round(sz[1] / px)))
        _T[k] = (np.stack([_fit(z["rgb"][..., i], m, n) for i in range(3)], -1), _fit(z["h"], m, n), np.clip(_fit(z["a"], m, n), 0, 1), tuple(sz))
    return _T[k]


def scan(name, px):
    """(relative colour (mean 1), height) filtered to texels of px metres."""
    k = (name, round(px * 1e6))
    if k in _T:
        return _T[k]
    if name in ("wadmal", "wadmalh", "flax"):
        c, h, _, sz = tile({"flax": "linen"}.get(name, name), px)
        _T[k] = (np.clip(c, 0.1, 3), h, sz)
        return _T[k]
    c, h, w, amp, hp = SCANS[name]
    f = glob.glob(os.path.join(PC, c))[0]
    C = lin(_img(f))
    n = max(16, int(round(w / px)))
    m = max(16, int(round(w * C.shape[0] / C.shape[1] / px)))
    rs = lambda a: np.asarray(Image.fromarray(a.astype(np.float32)).resize((n, m), Image.LANCZOS if n < C.shape[1] else Image.BICUBIC))
    C = np.stack([rs(C[..., i]) for i in range(3)], -1)
    s = max(1.0, 0.06 / px)
    C = C / np.maximum(np.stack([gaussian_filter(C[..., i], s, mode="wrap") for i in range(3)], -1), 1e-3)
    if h:
        H = rs(_img(glob.glob(os.path.join(PC, h))[0], True))
    else:
        H = C.mean(-1)
    H = H - gaussian_filter(H, max(0.7, hp / px), mode="wrap")
    H = np.clip(H / max(H.std(), 1e-6), -2.6, 2.6) / 2.2 * amp
    _T[k] = (np.clip(C, 0.15, 3).astype(np.float32), H.astype(np.float32), (w, w * m / n))
    return _T[k]


@njit(cache=True, parallel=True, fastmath=True)
def _samp(a, u, v, su, sv):
    H, W, C = a.shape
    h, w = u.shape
    out = np.empty((h, w, C), np.float32)
    for i in prange(h):
        for j in range(w):
            x = u[i, j] / su * W - 0.5
            y = -v[i, j] / sv * H - 0.5
            x0 = int(np.floor(x)); y0 = int(np.floor(y))
            fx = x - x0; fy = y - y0
            xa, xb, ya, yb = x0 % W, (x0 + 1) % W, y0 % H, (y0 + 1) % H
            for c in range(C):
                out[i, j, c] = (a[ya, xa, c] * (1 - fx) + a[ya, xb, c] * fx) * (1 - fy) + (a[yb, xa, c] * (1 - fx) + a[yb, xb, c] * fx) * fy
    return out


def samp(a, uv, size):
    """Bilinear, wrapping. uv metres."""
    uv = np.asarray(uv, np.float64)
    r = _samp((a[..., None] if a.ndim == 2 else a).astype(np.float32), np.ascontiguousarray(uv[..., 0]), np.ascontiguousarray(uv[..., 1]), float(size[0]), float(size[1]))
    return r[..., 0] if a.ndim == 2 else r


def rot(uv, deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return np.stack([uv[..., 0] * c - uv[..., 1] * s, uv[..., 0] * s + uv[..., 1] * c], -1)


# ------------------------------------------------------------------ sewing
def stitches(s, d, at, pitch, length, w=0.0009, slant=0.0, jit=None):
    """0..1 mask of a row of stitches at distance `at` from an edge; s = metres along it."""
    if jit is not None:
        d = d + jit
    k = np.mod(s + slant * (d - at), pitch) / pitch
    on = st(0.0, 0.12, k) * st(length / pitch + 0.06, length / pitch - 0.06, k)
    return on * np.clip(1.4 - np.abs(d - at) / w, 0, 1)


class Px:
    """Everything known about the texels of one chart."""
    # uv, P, N, ao, curv, px, d_open, s_open, d_seam, s_seam, col, seed, info

    def __init__(self, **k):
        self.__dict__.update(k)


def wear(p, a, r, h, mud=1.0, salt=1.0, grime=1.0, sun=1.0, damp=1.0, fuzz=0.0, soot=0.0, hem=None):
    """Dirt and weather on a cloth or hide surface. a = linear albedo, r = roughness."""
    P, N, z, info = p.P, p.N, p.P[..., 2], p.info
    lum = a.mean(-1, keepdims=True)
    n1 = fbm(P, 0.22, 5, 11 + p.seed)
    n2 = fbm(P, 0.045, 4, 23 + p.seed)
    # patchy fading: cloth is never one colour
    a = a * (1 + 0.13 * n1 + 0.06 * n2)[..., None]
    if sun:
        up = np.clip(N[..., 2], 0, 1) ** 1.3 * st(info["waist"], info["shoulder"], z)
        up = up * (0.75 + 0.5 * n1) * 0.30 * sun
        a = a * (1 - up[..., None]) + (0.55 * lum + 0.45 * a) * 1.32 * up[..., None]
    # raised folds rub pale, valleys keep the dirt
    cv = np.clip(p.curv * 0.010, -1, 1)
    a = a * (1 + 0.16 * np.clip(cv, 0, 1) - 0.20 * np.clip(-cv, 0, 1))[..., None]
    g = np.clip((1 - p.ao) * 0.9 - 0.12 + 0.25 * n1, 0, 1) * 0.55 * grime
    a = a * (1 - g[..., None] * np.array([0.55, 0.62, 0.70], np.float32))
    # body grease at neck, cuffs
    if "neck" in info:
        dn = np.linalg.norm(P - info["neck"], axis=-1)
        gz = st(0.20, 0.09, dn) * 0.4 * grime * (0.8 + 0.6 * n2)
        a = a * (1 - np.clip(gz, 0, 0.6)[..., None] * np.array([0.5, 0.58, 0.7], np.float32))
        r = r - 0.10 * np.clip(gz, 0, 1)
    if soot:
        s = np.clip(0.5 + 0.7 * n1 + 0.4 * n2, 0, 1) * soot
        a = a * (1 - s[..., None] * 0.72) + 0.012 * s[..., None]
    if damp:   # soaked from below: darker, a touch smoother, with an uneven upper edge
        zt = hem if hem is not None else 0.20
        w = st(zt + 0.13, zt - 0.02, z + 0.07 * n1 + 0.02 * n2) * damp
        a = a * (1 - 0.42 * w)[..., None]
        r = r - 0.16 * w
        if salt:  # the tide mark where it dried
            e = z + 0.07 * n1 + 0.02 * n2 - (zt + 0.115)
            line = np.exp(-np.clip(e, 0, 1) / 0.009) * st(-0.0035, 0.002, e) + np.exp(-np.abs(e - 0.045 - 0.02 * n2) / 0.004) * 0.45
            line = line * np.clip(0.35 + 0.9 * fbm(P, 0.09, 3, 51 + p.seed), 0, 1) * 0.26 * salt
            line = line * (0.7 + 0.3 * np.clip(h / 0.0004, -1, 1))
            a = a * (1 - line[..., None]) + np.array([0.52, 0.50, 0.46], np.float32) * line[..., None]
    if mud:
        k = st(0.50, 0.04, z)
        sp = fbm(P, 0.030, 4, 71 + p.seed)
        m = np.clip((k * 1.75 - 0.80) + 0.34 * sp + 0.24 * n1 + 0.30 * fbm(P, 0.008, 3, 75 + p.seed), 0, 1) * mud
        m = st(0.0, 1.05, m)
        dots = st(0.36, 0.62, fbm(P, 0.011, 2, 91 + p.seed)) * st(0.62, 0.15, z) * 0.7 * mud
        m = np.maximum(m, dots * 0.75) * 0.78
        mc = np.array([0.105, 0.080, 0.056], np.float32) * (1 + 0.35 * sp)[..., None]
        a = (a * (1 - 0.35 * m[..., None])) * (1 - m[..., None]) + mc * m[..., None] * (0.92 + 0.22 * np.clip(h / 0.0005, -1, 1))[..., None]
        r = r * (1 - m) + (0.90 - 0.18 * st(0.2, 0.0, z)) * m
        h = h * (1 - 0.55 * m) + 0.0006 * m * (0.6 + sp)
    return a, r, h


def sew(p, a, r, h, thread=(0.42, 0.36, 0.27), hem=0.015, hemst=True, thick=0.0012, top=0.0045):
    """Seams between panels and turned hems on open edges, with hand stitches."""
    s, d = p.s_seam, p.d_seam
    if d is not None:
        jit = 0.0004 * np.sin(s * 260)
        a = a * (1 - 0.55 * np.exp(-(d / 0.0010) ** 2))[..., None]
        h = h - thick * np.exp(-(d / 0.0014) ** 2) + 0.35 * thick * np.exp(-((d - 0.0035) / 0.0025) ** 2)
        h = h + 0.00055 * np.sin(s * TAU / 0.0105 + 1.3 * np.sin(s * 40)) * np.exp(-d / 0.007)
        m = stitches(s, d, top, 0.0068, 0.0040, 0.00075, jit=jit)
        a = a * (1 - m[..., None]) + lin(thread) * m[..., None]
        h = h + 0.00055 * m - 0.0005 * np.exp(-((d - top) / 0.0016) ** 2) * (1 - m)
    s, d = p.s_open, p.d_open
    if d is not None and hem:
        w = 0.0010 * np.sin(s * 95) + 0.0006 * np.sin(s * 310)
        h = h + thick * 0.8 * st(hem + 0.0012, hem - 0.0012, d + w)
        a = a * (1 - 0.18 * np.exp(-((d + w - hem) / 0.0012) ** 2))[..., None]
        if hemst:
            m = stitches(s, d + w, hem, 0.0085, 0.0030, 0.0011, slant=0.9)
            a = a * (1 - m[..., None]) + lin(thread) * m[..., None]
            h = h + 0.00045 * m
        # rubbed, slightly frayed edge
        fr = np.exp(-d / 0.0022) * np.clip(0.55 + fbm(p.uv, 0.006, 3, 5), 0, 1)
        a = a * (1 + 0.45 * fr)[..., None]
        h = h - 0.0009 * np.exp(-(d / 0.0018) ** 2)
    return a, r, h


# ------------------------------------------------------------------ the materials. each returns albedo (linear), rough, metal, height, alpha
def wool(p, col, weave="herring", contrast=0.8, scale=1.0, angle=0.0, amp=1.0):
    weave = {"twill": "wadmal"}.get(weave, weave)
    C, H, sz = scan(weave, p.px / scale)
    w = fbm(p.uv, 0.10, 2, 91 + p.seed)[..., None] * 0.004                     # hand-woven: the threads wander
    uv = rot(p.uv + w, angle) / scale
    c, h = np.maximum(samp(C, uv, sz), 0.02), samp(H, uv, sz) * amp * scale
    base = lin(col) * np.power(c, contrast * (1.25 if weave == "herring" else 1.0))
    # natural wool is a blend: stray pale and dark fibres
    f = fbm(uv * [1, 3.2], 0.0035, 2, 3)
    base = base * (1 + 0.13 * f)[..., None]
    kemp = st(0.56, 0.70, fbm(uv * [2.6, 1], 0.006, 2, 9))
    base = base * (1 - 0.16 * kemp[..., None]) + 0.16 * kemp[..., None] * (base * 0.7 + 0.14)
    dye = fbm(uv, 0.09, 4, 12 + p.seed)                              # the vat never takes evenly
    g = base.mean(-1, keepdims=True)
    k = np.clip(0.24 + 0.30 * dye, 0, 0.7)[..., None]
    base = base * (1 - k) + g * np.array([1.06, 1.0, 0.90], np.float32) * k
    r = 0.90 - 0.05 * np.clip(h / 0.0005, -1, 1)
    return base, r, h


def m_wadmal(p):
    a, r, h = wool(p, p.col, p.opt.get("weave", "herring"), scale=p.opt.get("scale", 1.0))
    th = tuple(0.5 * np.array((0.60, 0.53, 0.42)) + 0.5 * np.asarray(p.col))                 # wool sewing yarn, close to the cloth
    a, r, h = sew(p, a, r, h, thread=p.opt.get("thread", th), hemst=not p.opt.get("wrap"), hem=0.0 if p.opt.get("wrap") else 0.015)
    # crumpling at the size of a few centimetres that no drape keeps
    cr = fbm(p.uv, 0.07, 2, 77 + p.seed)
    h = h + 0.0016 * cr + 0.0024 * fbm(p.uv, 0.13, 2, 79 + p.seed)
    nap = st(0.10, 0.65, fbm(p.uv, 0.05, 4, 78 + p.seed))                      # where it is worn the nap has felted over the weave
    a = a * (1 + 0.05 * cr)[..., None] * (1 + 0.10 * nap)[..., None]
    a, r, h = wear(p, a, r, h, hem=p.opt.get("hem"), mud=p.opt.get("mud", 1), soot=p.opt.get("soot", 0), salt=p.opt.get("salt", 1), grime=p.opt.get("grime", 1.0))
    if "patch" in p.opt:
        pass
    return a, r, 0, h, None


def m_quilt(p):
    a, r, h = wool(p, p.col, p.opt.get("weave", "herring"), contrast=0.85)
    q = p.opt.get("pitch", 0.040)
    kind = p.opt.get("quilt", "up")
    U_, V_ = p.uv[..., 0], p.uv[..., 1]
    if kind == "across":
        U_, V_ = V_, U_
    if kind == "diamond":                                          # two sets of slanting rows: the nearer line counts
        s1, s2 = (U_ + V_) * 0.7071, (U_ - V_) * 0.7071
        f1, f2 = (np.abs(np.mod(s / q + 0.5, 1) - 0.5) * 2 for s in (s1, s2))
        U_, V_ = np.where(f1 > f2, s1, s2), np.where(f1 > f2, s2, s1)
    u = U_ + 0.0012 * np.sin(V_ * 37 + 9 * np.floor(U_ / q + 0.5))
    k = (u / q + 0.5)
    i = np.floor(k); f = np.abs(k - i - 0.5) * 2                    # 0 on the ridge, 1 on the stitch line
    puff = np.cos(np.clip(f, 0, 1) * np.pi / 2) ** 0.75
    v = V_
    var = 1 + 0.28 * fbm(np.stack([i * 0.31, v], -1), 0.10, 3, 7 + p.seed)
    dl = (1 - f) * q / 2                                            # metres to the stitch line
    puck = np.sin(v * TAU / 0.0135 + 2.1 * np.sin(v * 31 + i * 1.7)) * np.exp(-dl / 0.0055)
    h = h + 0.0072 * (q / 0.040) ** 0.5 * puff * var + 0.00110 * puck + 0.0008 * fbm(p.uv, 0.05, 2, 78 + p.seed)
    th = tuple(0.42 * np.array((0.60, 0.53, 0.42)) + 0.58 * np.asarray(p.col))
    m = stitches(v, dl, 0.0, 0.0078, 0.0050, 0.0010)
    a = a * (1 - 0.38 * np.exp(-(dl / 0.0022) ** 2))[..., None]
    a = a * (1 - m[..., None]) + lin(p.opt.get("thread", th)) * m[..., None]
    h = h + 0.0006 * m
    a, r, h = sew(p, a, r, h, thread=th, thick=0.0016, hem=0.018)
    ridge = np.clip(puff * var - 0.85, 0, 1)
    a = a * (1 + 0.35 * ridge)[..., None]
    a, r, h = wear(p, a, r, h, hem=p.opt.get("hem"), soot=p.opt.get("soot", 0))
    # tar and grease smears from rope work, on the front
    t = st(0.30, 0.62, fbm(p.P, 0.07, 4, 131 + p.seed)) * st(0.45, 0.75, p.P[..., 2]) * st(0.05, -0.05, p.P[..., 1]) * 0.55
    a = a * (1 - t[..., None]) + np.array([0.020, 0.015, 0.011], np.float32) * t[..., None]
    r = r - 0.22 * t
    return a, r, 0, h, None


def m_linen(p):
    C, H, sz = scan(p.opt.get("weave", "flax"), p.px)
    wv = fbm(p.uv, 0.09, 2, 92 + p.seed)[..., None] * 0.003
    c, h = np.maximum(samp(C, p.uv + wv, sz), 0.02), samp(H, p.uv + wv, sz)
    L = np.repeat(c.mean(-1, keepdims=True), 3, -1)
    a = lin(p.col) * L ** 0.9
    cr = fbm(p.uv, 0.040, 3, 41 + p.seed, ridged=True)
    h = h + 0.0013 * cr + 0.0006 * fbm(p.uv * [1, 0.4], 0.02, 2, 42, ridged=True)
    a = a * (1 + 0.09 * cr)[..., None]
    a, r, h = sew(p, a, 0.82 + 0 * h, h, thread=tuple(0.55 * np.array((0.72, 0.66, 0.54)) + 0.45 * np.asarray(p.col)), hem=0.0 if p.opt.get("plain") else 0.009, thick=0.0007)
    a, r, h = wear(p, a, r, h, sun=0.3, hem=p.opt.get("hem"), mud=p.opt.get("mud", 1), grime=1.1)
    return a, r, 0, h, None


def _scales(p, a, r, h, amount):
    """Dried herring scales: small bright flecks where the work is."""
    g = p.uv / 0.0042
    c = np.floor(g)
    hsh = np.mod(np.sin(c[..., 0] * 127.1 + c[..., 1] * 311.7) * 43758.5453, 1)
    off = np.stack([np.mod(hsh * 17.3, 1), np.mod(hsh * 41.7, 1)], -1) * 0.5 + 0.25
    d = np.linalg.norm(g - c - off, axis=-1)
    el = (hsh * 91.7) % 1 * 3.14
    v = g - c - off
    d = np.hypot(v[..., 0] * np.cos(el) + v[..., 1] * np.sin(el), (v[..., 1] * np.cos(el) - v[..., 0] * np.sin(el)) * (1.25 + 0.8 * np.mod(hsh * 53.1, 1)))
    m = (hsh < 0.13 * amount * np.clip(1.9 * fbm(p.P, 0.10, 3, 201) - 0.12, 0, 1.2)) * np.clip((0.14 + 0.16 * np.mod(hsh * 29.9, 1) - d) * 9, 0, 1) * (0.35 + 0.65 * np.mod(hsh * 71.3, 1))
    a = a * (1 - m[..., None] * 0.75) + np.array([0.50, 0.52, 0.53], np.float32) * m[..., None] * 0.75
    return a, r * (1 - m) + 0.26 * m, h + 0.0002 * m


def m_apron(p):
    a, r, m, h, _ = m_linen(p) if p.opt.get("weave") in ("hessian", "linen") else m_wadmal(p)
    a, r, h = _scales(p, a, r, h, 1.0)
    st_ = st(0.25, 0.6, fbm(p.P, 0.11, 4, 151)) * 0.35
    a = a * (1 - st_[..., None] * np.array([0.35, 0.5, 0.62], np.float32))
    return a, r, 0, h, None


def leather(p, col, kind="hide", worn=0.6, gloss=0.0, bump=1.0):
    C, H, sz = scan(kind, p.px)
    c, h = samp(C, p.uv, sz), samp(H, p.uv, sz) * bump
    Cw, Hw, sw = scan("worn", p.px)
    w = samp(Cw, p.uv + 0.13, sw).mean(-1)
    a = lin(col) * (0.35 + 0.65 * c.mean(-1, keepdims=True) ** 0.8)
    n = fbm(p.uv, 0.10, 5, 31 + p.seed)
    a = a * (1 + 0.28 * n)[..., None]
    sc = st(1.10, 1.5, w) * worn                                      # rubbed through to the lighter hide
    a = a * (1 - sc[..., None]) + (lin(col) * 2.3 + 0.03) * sc[..., None]
    r = 0.62 - gloss * 0.2 + 0.16 * n - 0.10 * sc + 0.10 * np.clip(-h / 0.0004, 0, 1)
    h = h + samp(Hw, p.uv + 0.13, sw) * 0.5 * bump
    return a, r, h


def edge_polish(p, a, r, h, w=0.004):
    if p.d_open is None:
        return a, r, h
    d = p.d_open
    e = np.exp(-(d / w) ** 2)
    a = a * (1 + 0.55 * e * (0.7 + 0.5 * fbm(p.uv, 0.02, 3, 8)))[..., None]
    return a, r - 0.16 * e, h - 0.0011 * np.exp(-(d / (w * 0.45)) ** 2)


def m_hide(p):
    """Boiled walrus hide: thick, dark, grained, scarred, greased; laced through punched holes."""
    a, r, h = leather(p, p.col, "hide", 0.5, 0.2, 1.3)
    big = fbm(p.uv, 0.055, 4, 61 + p.seed, ridged=True)
    h = h + 0.0011 * big + 0.0005 * fbm(p.uv, 0.008, 3, 62)
    a = a * (1 + 0.16 * big)[..., None]
    sc = st(0.80, 0.94, fbm(rot(p.uv, 23) * [1, 0.16], 0.022, 2, 63, ridged=True)) * st(0.0, 0.5, fbm(p.uv, 0.12, 2, 64))   # long scars
    a = a * (1 + 0.55 * sc)[..., None]; h = h - 0.0005 * sc
    a, r, h = edge_polish(p, a, r, h, 0.005)
    if p.s_lace is not None:
        d, s = p.d_lace, p.s_lace
        k = np.mod(s, 0.021) - 0.0105
        q = np.hypot(k, d - 0.008)
        hole = np.clip((0.0030 - q) / 0.0007, 0, 1)
        a = a * (1 - 0.9 * hole)[..., None]
        h = h - 0.0016 * hole + 0.0007 * np.exp(-((q - 0.0048) / 0.0016) ** 2)
        g = np.exp(-((d - 0.019) / 0.0009) ** 2); h = h - 0.0006 * g; a = a * (1 - 0.35 * g)[..., None]     # a scribed line
    a, r, h = wear(p, a, r, h, mud=p.opt.get("mud", 0.5), damp=0, sun=0.5, grime=1.1, soot=p.opt.get("soot", 0))
    # dried salt in the grain
    sl = np.clip(fbm(p.P, 0.16, 4, 171 + p.seed) - 0.12, 0, 1) * np.clip(-h / 0.0006 + 0.35, 0, 1) * 0.40
    a = a * (1 - sl[..., None]) + 0.34 * sl[..., None]
    return a, np.clip(r + 0.12 * sl, 0.35, 0.95), 0, h, None


def m_leather(p):
    a, r, h = leather(p, p.col, "pebble" if p.opt.get("pebble") else "hide", 0.45, 0.35, 0.45 if p.opt.get("belt") else 0.8)
    a, r, h = edge_polish(p, a, r, h, 0.003)
    if p.opt.get("belt"):
        v = p.uv[..., 1]
        w = p.opt["belt"]
        c = np.abs(v - v[np.isfinite(v)].mean()) if False else None
    cr = st(0.72, 0.95, fbm(p.uv * [0.25, 1] if p.opt.get("belt") else p.uv, 0.012, 3, 65, ridged=True))
    a = a * (1 - 0.30 * cr)[..., None]; h = h - 0.0003 * cr
    a, r, h = wear(p, a, r, h, mud=p.opt.get("mud", 0.6), damp=0, sun=0, grime=0.8)
    return a, np.clip(r, 0.34, 0.95), 0, h, None


def m_shoe(p):
    """Turnshoe or boot: seam up the side, soaked and muddy, scuffed toe."""
    fur = p.opt.get("fur", False)
    if fur:
        a, r, _m, h, _ = m_sealfur(p)
    else:
        a, r, h = leather(p, p.col, "pebble", 0.8, 0.2, 1.3)
    z = p.P[..., 2]
    sole = st(0.0095, 0.0070, z)
    a = a * (1 - sole[..., None]) + lin((0.20, 0.15, 0.11)) * (0.8 + 0.4 * fbm(p.P, 0.02, 3, 6))[..., None] * sole[..., None]
    e = np.exp(-((z - 0.0085) / 0.0011) ** 2)
    a = a * (1 - 0.7 * e)[..., None]; h = h - 0.0012 * e
    an = np.arctan2(p.P[..., 1] - p.info["ankle_y"], np.abs(p.P[..., 0]) - p.info["ankle_x"])
    m = stitches(an * 0.09, np.abs(z - 0.0125), 0.0, 0.0065, 0.0040, 0.0011)
    a = a * (1 - m[..., None]) + lin((0.45, 0.38, 0.28)) * m[..., None]; h = h + 0.0005 * m
    # wrinkles across the vamp and round the ankle
    w = fbm(p.P * [1, 1, 3.0], 0.030, 3, 66, ridged=True)
    h = h + 0.0016 * w * st(0.02, 0.05, z)
    a = a * (1 + 0.2 * w)[..., None]
    a, r, h = wear(p, a, r, h, mud=1.35, damp=0.9, sun=0, salt=1.2, hem=0.05)
    wet = st(0.05, 0.0, z)
    return a * (1 - 0.35 * wet)[..., None], np.clip(r - 0.25 * wet, 0.3, 0.95), 0, h, None


@njit(cache=True, fastmath=True)
def _strokes(X, R, T0, T1, Zb, Zs, tone, hgt, alp, soft):
    """Hairs as tapering half-round strokes, later ones over earlier ones. X (n, m, 2) texels, R (n, m) half width, T0/T1 tone at root and
    tip (n, 3), Zb base height, Zs height gained towards the tip."""
    H, W = hgt.shape
    n, m = X.shape[0], X.shape[1]
    for k in range(n):
        for s in range(m - 1):
            x0, y0, x1, y1 = X[k, s, 0], X[k, s, 1], X[k, s + 1, 0], X[k, s + 1, 1]
            r0, r1 = R[k, s], R[k, s + 1]
            rm = max(r0, r1) + soft
            a0, a1 = int(max(0, np.floor(min(x0, x1) - rm))), int(min(W - 1, np.ceil(max(x0, x1) + rm)))
            b0, b1 = int(max(0, np.floor(min(y0, y1) - rm))), int(min(H - 1, np.ceil(max(y0, y1) + rm)))
            dx, dy = x1 - x0, y1 - y0
            l2 = dx * dx + dy * dy + 1e-9
            for y in range(b0, b1 + 1):
                for x in range(a0, a1 + 1):
                    t = ((x - x0) * dx + (y - y0) * dy) / l2
                    if (t < 0 and s > 0) or t > 1.0001 and s < m - 2:
                        if t > 1.0001 or t < -0.0001:
                            continue
                    t = min(1.0, max(0.0, t))
                    d = ((x - x0 - t * dx) ** 2 + (y - y0 - t * dy) ** 2) ** 0.5
                    r = r0 + (r1 - r0) * t
                    c = (r + soft - d) / (2 * soft)
                    if c <= 0:
                        continue
                    c = min(1.0, c)
                    q = min(1.0, d / max(r, 1e-6))
                    u = (s + t) / (m - 1)
                    sh = 0.78 + 0.22 * (1 - q * q) ** 0.5
                    for ch in range(3):
                        tone[y, x, ch] = tone[y, x, ch] * (1 - c) + (T0[k, ch] * (1 - u) + T1[k, ch] * u) * sh * c
                    hgt[y, x] = hgt[y, x] * (1 - c) + (Zb[k] + Zs[k] * u + 0.5 * r * (1 - q * q) ** 0.5) * c
                    if c > alp[y, x]:
                        alp[y, x] = c


def affine(uv):
    """texel -> uv of a regular chart: origin, 2x2 matrix (columns: per texel x, per texel y)."""
    h, w = uv.shape[:2]
    return uv[0, 0].copy(), np.stack([(uv[0, -1] - uv[0, 0]) / max(w - 1, 1), (uv[-1, 0] - uv[0, 0]) / max(h - 1, 1)], 1)


def seal_mark(U, seed):
    """Where the pelt is dark (0..1), by pattern position (n, 2)."""
    q = (U * [1.0, 0.8])[None]
    big = fbm(U[None], 0.22, 2, 20 + seed)[0]
    f = 0.75 * fbm(q, 0.055, 2, 18 + seed)[0] + 0.42 * fbm(q + 7, 0.021, 2, 19 + seed)[0] + 0.20 * big
    fine = fbm(q + 3, 0.012, 1, 21 + seed)[0] * (big > -0.1)
    return np.maximum(st(0.24, 0.29, f), 0.75 * st(0.40, 0.44, fine))


def pelt(p, col, dark, length=0.013, width=0.00042, spots=1.0, dens=1.0, mark=1.0):
    """A hair coat drawn hair by hair. Markings are chosen per hair at its root, so their edges are hairy, not blurred."""
    uv = p.uv
    h, w = uv.shape[:2]
    o, A = affine(uv)
    Ai = np.linalg.inv(A)
    rng = np.random.default_rng(100 + p.seed)
    # lock-sized strokes when texels are coarse
    wd = max(width, p.px * 0.62)
    area = h * w * p.px ** 2
    n = int(min(dens * area / (wd * length * 0.17), 2.2e6))
    P = np.column_stack([rng.uniform(-8, w + 8, n), rng.uniform(-8, h + 8, n)])
    U = o + P @ A.T
    fl = p.opt.get("flow", "down")
    d = np.tile([0.0, -1.0], (n, 1)) if fl == "down" else U / np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-6)
    a = 0.34 * fbm(U[None], 0.10, 3, 14 + p.seed)[0] + 0.16 * fbm(U[None], 0.022, 2, 15 + p.seed)[0] + rng.normal(0, 0.11, n)
    d = np.column_stack([d[:, 0] * np.cos(a) - d[:, 1] * np.sin(a), d[:, 0] * np.sin(a) + d[:, 1] * np.cos(a)])
    # upper hairs lie over the lower ones: draw from the tips' end of the coat upwards
    key = (U[:, 1] if fl == "down" else -np.linalg.norm(U, axis=1)) + rng.normal(0, length * 0.28, n)
    k = np.argsort(key)
    U, d, P = U[k], d[k], P[k]
    ln = length * rng.uniform(0.65, 1.2, n)
    # markings
    m = seal_mark((U + rng.normal(0, 0.0013, (n, 2))) / mark, p.seed) * spots
    warm = fbm(U[None], 0.14, 3, 22 + p.seed)[0]
    c = lin(col) * (1 + 0.10 * warm)[:, None] * (1 + np.array([0.05, 0.0, -0.10]) * (0.5 + warm)[:, None])
    c = c * (1 - m[:, None]) + lin(dark) * m[:, None]
    c = c * np.exp(rng.normal(0, 0.17, n))[:, None]
    B = np.array([0.0, 0.35, 0.7, 1.0])
    cv = rng.normal(0, 0.10, n)[:, None]
    X = U[:, None] + (d * ln[:, None])[:, None] * B[None, :, None] + (np.column_stack([-d[:, 1], d[:, 0]]) * ln[:, None])[:, None] * (cv * B ** 2)[..., None]
    X = (X - o) @ Ai.T
    R = (wd / p.px * 0.5) * rng.uniform(0.7, 1.3, n)[:, None] * np.array([1.0, 1.0, 0.75, 0.22])
    T = np.ones((h, w, 3)) * lin(col) * 0.35; Z = np.zeros((h, w)); Al = np.zeros((h, w))
    _strokes(X, R, c * 0.55, c * 1.22, np.zeros(n), np.full(n, 0.0011 / p.px), T, Z, Al, 0.5)
    return T.astype(np.float32), (Z * p.px).astype(np.float32)


def hide_kind(p):
    """Round three: three men, three hides. A harbour seal in dull tan with small, broken flecks; a brown calf; a grey sheep with a hand's length of wavy wool that lies in locks."""
    k = p.opt.get("kind"); D = lin(p.opt["dark"]) / lin(p.col)
    if k == "harbour":
        a, h = pelt(p, p.col, p.opt["dark"], length=0.011, spots=0.80, mark=0.34); n = 0.5 + 0.5 * fbm(p.uv, 0.10, 3, 64); return a * (0.80 + 0.32 * n)[..., None], h
    if k == "calf":
        a, h = pelt(p, p.col, p.opt["dark"], length=0.012, spots=0.0); n = fbm(p.uv, 0.16, 3, 61); s = 0.5 + 0.5 * fbm(p.uv, 0.035, 3, 62); w = np.clip(0.30 + 0.55 * n, 0, 1)[..., None]
        return a * (1 - w) + a * D * w * (0.85 + 0.3 * s[..., None]), h
    a, h = pelt(p, p.col, p.opt["dark"], length=0.034, width=0.00055, spots=0.0); u, v = p.uv[..., 0], p.uv[..., 1]; wx = 0.007 * fbm(p.uv, 0.045, 2, 65) + 0.0011 * np.sin(v * 420 + 9 * fbm(p.uv, 0.05, 2, 66)); q = np.stack([(u + wx) * 1.0, v * 0.26], -1)
    l = 0.5 + 0.5 * fbm(q, 0.0085, 3, 67); l = np.clip((l - 0.22) / 0.5, 0, 1); w = np.clip(0.30 + 0.75 * fbm(p.uv, 0.11, 3, 63), 0, 1)[..., None]                  # locks: long in the fall of the wool, narrow across, dark in the partings
    a = a * (1 - w) + a * D * w; return a * (0.60 + 0.50 * l)[..., None], 0.6 * h + 0.0022 * l


def m_sealfur(p):
    """Sealskin worn hair side out: short, stiff, silvery hair lying down the garment, dark blotches, greased and rubbed at the edges."""
    a, h = hide_kind(p) if p.opt.get("kind") else pelt(p, p.col, (0.205, 0.180, 0.155), spots=p.opt.get("spots", 1))
    rub = st(0.25, 0.6, fbm(p.P, 0.11, 4, 24 + p.seed))
    a = a * (1 - 0.12 * rub[..., None] * np.array([0.6, 0.9, 1.3], np.float32))
    h = h + 0.0012 * fbm(p.uv, 0.035, 3, 17)
    r = 0.52 + 0.10 * rub + 0.0 * h
    if p.opt.get("shoe") is None:
        a, r, h = sew(p, a, r, h, thread=(0.34, 0.27, 0.19), hem=0.0, hemst=False, thick=0.0026, top=0.0055)
        a, r, h = wear(p, a, r, h, mud=0, damp=0, sun=0.4, grime=0.9, soot=p.opt.get("soot", 0))
    return a, np.clip(r, 0.36, 0.9), 0, h, None


@njit(cache=True, parallel=True, fastmath=True)
def _curls(U, cell, seed):
    """Locks of wool: every cell is one curl, a dome of fibres wound round its own middle. Returns height 0..1, winding fibres, lock id, edge."""
    n = len(U)
    out = np.empty((n, 4), np.float32)
    for q in prange(n):
        x, y = U[q, 0] / cell, U[q, 1] / cell
        X, Y = int(np.floor(x)), int(np.floor(y))
        best = -9.0
        h2 = -9.0
        res0, res1, res2 = 0.0, 0.0, 0.0
        for a in range(-2, 3):
            for b in range(-2, 3):
                ci, cj = X + a, Y + b
                h = (ci * 374761393 + cj * 668265263 + seed * 1274126177) & 0xFFFFFFFF
                h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
                r1 = (h & 1023) / 1023.0; r2 = ((h >> 10) & 1023) / 1023.0; r3 = ((h >> 20) & 1023) / 1023.0
                dx, dy = x - ci - r1, y - cj - r2
                rad = 0.62 + 0.45 * r3
                th = r3 * 6.283
                ex = 1.0 + 0.5 * r1                      # locks are longer than wide
                ux = (dx * np.cos(th) + dy * np.sin(th)) / ex
                uy = -dx * np.sin(th) + dy * np.cos(th)
                r = np.sqrt(ux * ux + uy * uy) / rad
                if r >= 1.0:
                    continue
                z = np.sqrt(1 - r * r) * (0.62 + 0.38 * r2) + 0.22 * r2
                if z > best:
                    h2 = best
                    best = z
                    ang = np.arctan2(uy, ux) * (1.0 if r1 > 0.35 else -1.0)
                    res0 = np.sin(ang * 1.0 + r * (7.5 + 3 * r2) + r1 * 6.283)       # the wound lock
                    res1 = np.sin(ang * 3.0 + r * 31.0 + r2 * 6.283)                 # its strands
                    res2 = r3
                elif z > h2:
                    h2 = z
        out[q, 0] = max(best, 0.0)
        out[q, 1] = 0.72 * res0 + 0.28 * res1
        out[q, 2] = res2
        out[q, 3] = min(1.0, max(0.0, (best - max(h2, 0.0)) * 5.0)) if best > 0 else 0.0
    return out


def m_fleece(p):
    """The bed of the sheepskin: the same long wool, drawn hair by hair, deeper and yellower than the coat over it."""
    a, h = pelt(p, p.col, p.col, length=0.040, width=0.00036, spots=0.0, dens=1.0)
    n1 = fbm(p.uv, 0.05, 3, 81)
    return a * ((0.80 + 0.20 * n1)[..., None] * np.array([1.0, 0.95, 0.86], np.float32)), 0.72 + 0 * h, 0, h, None


def m_fleececard(p):
    """Six wisps of long fine wool: dense at the root, drawn together towards the tip and ending in single hairs."""
    L, W, nk = 0.078, 0.0293, 6
    h, w = p.uv.shape[:2]
    o, A = affine(p.uv); Ai = np.linalg.inv(A)
    T = np.ones((h, w, 3)) * lin(p.col) * 0.85; Z = np.zeros((h, w)); Al = np.zeros((h, w))
    rng = np.random.default_rng(8)
    B = np.linspace(0, 1, 11)
    for q in range(nk):
        n = 84
        y0 = 0.06 + 0.88 * (np.arange(n) + rng.uniform(-1.2, 1.2, n)) / n; e_ = np.abs(y0 - 0.5) * 2
        s0 = 0.16 * rng.uniform(0, 1, n) ** 1.5 + 0.10 * e_ * rng.uniform(0, 1, n)
        ln = np.minimum((0.42 + 0.50 * rng.uniform(0, 1, n)) * (1 - 0.30 * e_ ** 2), 0.985 - 0.10 * rng.uniform(0, 1, n) - s0)
        nl = 6; lock = np.floor(y0 * nl + rng.normal(0, 0.22, n)); at = (lock + 0.5 + 0.5 * np.sin(lock * 3.1 + q * 2.2)) / nl      # loose strands, each with its own bend
        t = s0[:, None] + ln[:, None] * B
        y = y0[:, None] + (at - y0)[:, None] * 0.62 * np.clip(t, 0, 1) ** 1.3
        ph = lock * 1.9 + q * 2.7
        y = y + (0.055 * np.sin(t * 6.5 + ph[:, None]) - 0.055 * np.sin(ph)[:, None] + 0.022 * np.sin(t * 15 + 6.3 * rng.uniform(0, 1, n)[:, None])) * np.clip(t * 1.6, 0, 1) + rng.normal(0, 0.030, n)[:, None] * t
        X = (np.stack([t * L, (np.clip(y, 0.02, 0.98) + q) * W], -1) - o) @ Ai.T
        k = np.argsort(-s0 + rng.normal(0, 0.1, n)); X = X[k]
        R = np.maximum(0.00016 / p.px, 0.8) * np.array([0.7, 1, 1, 1, 1, 1, 0.95, 0.85, 0.7, 0.55, 0.3]) * rng.uniform(0.65, 1.25, n)[:, None]
        c = lin(p.col) * (0.95, 1.0, 1.05, 0.97, 1.02, 0.99)[q] * np.exp(rng.normal(0, 0.10, n))[:, None] * (1 + np.array([0.02, 0, -0.06]) * rng.uniform(-1, 1, n)[:, None])
        _strokes(X, R, c * 0.80, c * 1.08, np.zeros(n), np.full(n, 0.0005 / p.px), T, Z, Al, 0.5)
    return T.astype(np.float32), 0.70 + 0 * T[..., 0].astype(np.float32), 0, (0.45 * Z * p.px).astype(np.float32), Al.astype(np.float32)


def m_iron(p):
    P = p.P
    dents = fbm(P, 0.024, 2, 25 + p.seed)
    n = fbm(P, 0.09, 5, 26 + p.seed)
    fine = fbm(P, 0.004, 3, 27)
    h = 0.0009 * dents + 0.00010 * fine
    C, _, sz = scan("rust", p.px)
    sr = samp(C, p.uv, sz)
    red = np.clip(sr[..., 0] / np.maximum(sr[..., 2], 0.05) - 1.25, 0, 1)
    rust = np.clip(red * 0.9 + 0.95 * np.clip(n + 0.35 * fine - 0.02, 0, 1) + 0.9 * np.clip(1 - p.ao - 0.18, 0, 1), 0, 1)
    rust = st(0.25, 0.75, rust) * p.opt.get("rust", 0.75)
    a = np.array([0.150, 0.144, 0.138], np.float32) * (1 + 0.24 * n + 0.10 * fine)[..., None]      # oiled, sooted black-grey iron
    a = a * (1 - 0.35 * st(0.1, 0.7, fbm(P, 0.05, 4, 28)))[..., None]
    a = a * (1 - rust[..., None]) + np.array([0.155, 0.066, 0.028], np.float32) * (1 + 0.5 * fine + 0.35 * n)[..., None] * rust[..., None]
    h = h + 0.00028 * rust * (0.5 + fine)
    r = (0.47 + 0.14 * n + 0.10 * fine) * (1 - rust) + 0.86 * rust
    cv = np.clip(p.curv * 0.0035, 0, 1) * (1 - rust)
    a = a * (1 + 0.8 * cv)[..., None]
    return a, np.clip(r - 0.10 * cv, 0.26, 0.95), 1 - 0.92 * rust, h, None


def m_bronze(p):
    n, f = fbm(p.P, 0.02, 4, 29), fbm(p.P, 0.004, 3, 30)
    pat = st(0.1, 0.7, 0.5 * n + 0.9 * (1 - p.ao) + 0.2 * f)
    a = np.array([0.46, 0.30, 0.14], np.float32) * (1 + 0.2 * n)[..., None]
    a = a * (1 - pat[..., None] * 0.8) + np.array([0.060, 0.055, 0.035], np.float32) * pat[..., None] * 0.8
    return a, 0.36 + 0.30 * pat + 0.08 * f, 1 - 0.55 * pat, 0.0001 * f, None


def rings(uv, d=0.0088, wire=0.00125, seed=0, tilt=0.36):
    """European 4-in-1 mail, seen from outside. Returns height, coverage, a random number per ring, riveted flag."""
    pu, pv = d * 0.735, d * 0.44               # spacing along a row, between rows
    R = d / 2 - wire / 2
    H = np.full(uv.shape[:-1], -1.0, np.float32)
    ID = np.zeros_like(H)
    RV = np.zeros_like(H)
    row = np.floor(uv[..., 1] / pv)
    for dr in range(-2, 4):
        j = row + dr
        odd = np.mod(j, 2)
        for dc in (-1, 0, 1):
            i = np.floor(uv[..., 0] / pu - 0.5 * odd) + dc
            rnd = np.mod(np.sin(i * 12.9898 + j * 78.233 + seed) * 43758.5453, 1)
            rn2 = np.mod(rnd * 57.31, 1)
            x = uv[..., 0] - (i + 0.5 + 0.5 * odd) * pu - (rnd - 0.5) * 0.0005
            y = uv[..., 1] - (j + 0.5) * pv - (rn2 - 0.5) * 0.0005
            sg = np.where(odd > 0, 1.0, -1.0)
            t = tilt + 0.12 * (rnd - 0.5)
            y2 = y / np.cos(t)
            rr = np.hypot(x, y2)
            prof = np.clip(1 - ((rr - R) / (wire / 2)) ** 2, 0, None)
            # every ring leans: its lower side in front of the row below, its upper side behind the row above
            z = -y2 * np.sin(t) * 1.0 + sg * 0.0003 * np.sin(np.arctan2(y2, x) * 1) * 0 + np.sqrt(prof) * wire * 0.5
            a = np.arctan2(y2, x) + rnd * 0.8
            riv = (odd > 0) * np.exp(-((np.mod(a + 0.35, TAU) - 1.2) / 0.22) ** 2) * (prof > 0)
            z = z + riv * wire * 0.45
            m = (prof > 0) & (z > H)
            H = np.where(m, z, H); ID = np.where(m, rnd, ID); RV = np.where(m, riv, RV)
    return H, (H > -0.9).astype(np.float32), ID, RV


def m_mail(p):
    C, H, Av, sz = tile("mail", p.px)
    uv = p.uv.astype(np.float64)
    c3, h, c = samp(C, uv, sz), samp(H, uv, sz), np.clip(samp(Av, uv, sz), 0, 1)
    k = c3.mean(-1) / np.maximum(c, 0.2)
    rid = np.mod(np.sin(np.floor(uv[..., 0] / (sz[0] / 8)) * 12.99 + np.floor(uv[..., 1] / (sz[1] / 8)) * 78.2) * 43758.5, 1)
    N1 = fbm(p.P, 0.10, 5, 33 + p.seed)
    rust = st(0.22, 0.75, 0.75 * N1 + 0.35 * (rid - 0.35) + 0.5 * (1 - p.ao)) * p.opt.get("rust", 0.75)
    a = np.array([0.255, 0.248, 0.238], np.float32) * (1 + 0.30 * (rid - 0.5))[..., None]
    a = a * (1 - rust[..., None]) + np.array([0.135, 0.062, 0.028], np.float32) * (0.75 + 0.6 * rid)[..., None] * rust[..., None]
    a = a * np.clip(k, 0.12, 1.5)[..., None]
    under = np.array(p.opt.get("under", (0.035, 0.030, 0.026)), np.float32)
    a = a * c[..., None] + under * (1 - c[..., None])
    r = (0.36 + 0.16 * rid) * (1 - rust) + 0.80 * rust
    r = r * c + 0.94 * (1 - c)
    h = np.where(c > 0.02, h, -0.0016)
    al = None
    if p.opt.get("alpha"):
        al = np.clip(c * 1.3 - 0.05, 0, 1)
    elif p.d_open is not None:
        al = np.where(p.d_open < 0.007, np.clip(c * 1.3 - 0.05, 0, 1), 1.0)
    return a, r, np.clip(c * (1 - 0.85 * rust), 0, 1), h, al


def m_felt(p):
    C, H, sz = scan("felt", p.px)
    c, h = samp(C, p.uv, sz), samp(H, p.uv, sz)
    a = lin(p.col) * np.repeat(c.mean(-1, keepdims=True), 3, -1) ** 1.3 * np.array([1.04, 1.0, 0.93], np.float32)
    n = fbm(p.uv, 0.035, 4, 35)
    h = h + 0.0012 * n
    a, r, h = sew(p, a, 0.95 + 0 * h, h, thread=(0.22, 0.17, 0.12), hem=0.006, thick=0.0018, top=0.006)
    # wet round the mouth, black with smoke
    d = np.linalg.norm(p.P - p.info["mouth"], axis=-1)
    w = st(0.115, 0.035, d + 0.03 * n)
    a = a * (1 - 0.55 * w)[..., None]; r = r - 0.22 * w
    s = np.clip(0.35 + 0.8 * fbm(p.P, 0.12, 4, 36), 0, 1) * 0.65
    a = a * (1 - s[..., None] * 0.65) + 0.010 * s[..., None]
    return a, r, 0, h, None


def m_cord(p, col=None):
    """Laid three-strand cord: uv u runs along it, v round it."""
    c = p.opt.get("circ", 0.02)
    lay = p.opt.get("lay", 0.011)
    k = p.uv[..., 0] / lay + p.uv[..., 1] / c
    f = np.abs(np.mod(k * 3, 1) - 0.5) * 2
    h = 0.00055 * np.sqrt(np.clip(1 - f ** 2, 0, 1))
    fib = fbm(np.stack([p.uv[..., 0] + p.uv[..., 1] * 0.8, (p.uv[..., 1] - p.uv[..., 0] * 0.8) * 5], -1), 0.0045, 3, 37)
    a = lin(col if col is not None else p.col) * (1 + 0.28 * fib)[..., None] * (0.50 + 0.50 * np.sqrt(np.clip(1 - f ** 2, 0, 1)))[..., None]
    h = h + 0.00012 * fib
    if p.opt.get("scuff"):       # scuffed white by the rope on the outside of the arm
        n = fbm(p.P, 0.05, 3, 38)
        s = np.clip(0.55 * np.clip(p.N[..., 2] * 0.5 + np.abs(p.N[..., 0]) * 0.6, 0, 1) + 0.6 * n, 0, 1) * (1 - f) * 0.75
        a = a * (1 - s[..., None]) + lin((0.70, 0.65, 0.55)) * s[..., None]
    a, r, h = wear(p, a, 0.86 + 0 * h, h, mud=0.4, damp=0, sun=0.2, grime=1.0)
    return a, r, 0, h, None


def m_thong(p):
    n, f = fbm(p.P, 0.02, 3, 39), fbm(p.P, 0.003, 2, 40)
    a = lin(p.col) * (1 + 0.35 * n + 0.18 * f)[..., None]
    a, r, h = wear(p, a, 0.62 + 0.12 * n, 0.00015 * f, mud=0.6, damp=0, sun=0, grime=1.0)
    return a, r, 0, h, None


def m_horn(p):
    u = p.uv[..., 0]
    n = fbm(p.uv * [0.18, 1.0], 0.012, 4, 42)
    b = fbm(p.uv * [1, 0.35], 0.08, 3, 43)
    base = lin(p.col)
    dark = lin((0.20, 0.15, 0.11))
    k = st(-0.25, 0.55, b + 0.35 * n)[..., None]
    a = base * (1 - k * 0.75) + dark * k * 0.75
    a = a * (1 + 0.18 * n)[..., None]
    h = 0.00022 * n
    g = np.clip(1 - p.ao, 0, 1) * 0.6
    a = a * (1 - g[..., None])
    s = p.opt.get("soot", 0) * st(-0.35, 0.45, fbm(p.P, 0.018, 3, 47))
    ln = fbm(p.uv * [0.10, 1.0], 0.0016, 2, 48)                                # scraping marks along the grain
    a = a * (1 + 0.12 * ln)[..., None] * (1 - 0.72 * s[..., None])
    return a, 0.40 + 0.14 * n + 0.2 * g + 0.10 * ln + 0.22 * s, 0, h + 0.00012 * ln, None


def m_bone(p):
    n, f = fbm(p.uv * [0.2, 1], 0.004, 3, 44), fbm(p.P, 0.02, 3, 45)
    a = lin((0.72, 0.64, 0.50)) * (1 + 0.14 * n + 0.15 * f)[..., None]
    a = a * (1 - 0.6 * np.clip(1 - p.ao, 0, 1))[..., None]
    return a, 0.42 + 0.1 * n, 0, 0.0001 * n, None


def m_wood(p):
    g = fbm(p.uv * [1, 0.08] if p.opt.get("across", True) else p.uv * [0.08, 1], 0.0035, 3, 46)
    n = fbm(p.P, 0.03, 3, 47)
    a = lin(p.col) * (1 + 0.40 * g + 0.2 * n)[..., None]
    a = a * (1 - 0.5 * np.clip(1 - p.ao, 0, 1))[..., None]
    return a, 0.50 + 0.12 * g, 0, 0.00018 * g, None


def m_stone(p):
    """Soapstone: soft grey-green, tool-scratched, greasy to the touch."""
    n, f = fbm(p.P, 0.025, 5, 48 + p.seed), fbm(p.P, 0.003, 3, 49)
    sc = st(0.75, 0.95, fbm(rot(p.uv, 35 + 20 * p.seed) * [1, 0.12], 0.004, 2, 50, ridged=True))
    a = np.array([0.150, 0.156, 0.142], np.float32) * (1 + 0.38 * n + 0.18 * f)[..., None]
    a = a * (1 + 0.55 * sc)[..., None]
    a = a * (1 - 0.6 * np.clip(1 - p.ao - 0.1, 0, 1))[..., None]
    return a, 0.62 + 0.12 * n - 0.1 * sc, 0, 0.00045 * n + 0.00012 * f - 0.00025 * sc, None


def nalbind(uv, col):
    """Nalbinding (Oslo stitch): every loop leans over the next one, rows a little uneven, thick single yarn, half felted."""
    rw, lp = 0.0062, 0.0046
    slow, mid = fbm(uv, 0.045, 3, 55), fbm(uv, 0.012, 3, 56)
    u, v = uv[..., 0] + 0.0011 * mid, uv[..., 1] + 0.0016 * slow + 0.0006 * mid + 0.0006 * np.sin(2 * np.pi * uv[..., 0] / lp + 4 * slow)
    j = np.floor(v / rw); fv = v / rw - j
    h, a_, w_ = np.zeros(u.shape), np.zeros(u.shape), np.full(u.shape, 1e-6)
    ph = np.mod(j * 0.618, 1)
    for k in (0, 1, 2):                                                    # three neighbouring loops, the later one on top
        t = u / lp + ph + 0.85 * (fv - 0.5)
        n = np.floor(t) - 1 + k
        rnd = np.mod(np.abs(np.sin(n * 12.9898 + j * 78.233)) * 43758.5, 1)
        wd = 0.60 + 0.10 * rnd
        x = (t - n - 0.5) - 0.22 * np.sin(np.pi * np.clip(fv, 0, 1)) + 0.10 * (rnd - 0.5)
        ends = np.clip(1 - np.abs((fv - 0.5) / 0.585) ** 3.2, 0, 1)
        y = np.clip(1 - (x / wd) ** 2, 0, 1) ** 0.8 * ends ** 0.65 * (0.84 + 0.24 * rnd)
        w = np.exp(9.0 * y)                                               # felted: the yarns run into each other softly
        h += w * y; a_ += w * rnd; w_ += w
    h = np.clip(h / w_, 0, 1); a_ = a_ / w_
    fib = fbm(np.stack([u + 0.8 * v, 0.22 * v], -1), 0.0011, 3, 52)       # the fibres run along the yarn
    fz = fbm(uv, 0.0016, 3, 57)
    c = lin(col)
    g = c.mean() * np.ones(3)
    c = 0.88 * c + 0.12 * g
    a = c * ((0.50 + 0.56 * h) * (0.90 + 0.20 * a_ + 0.16 * fib + 0.10 * fz + 0.10 * slow))[..., None]
    a = a * (1 - 0.10 * np.clip(fz, 0, 1)[..., None]) + 0.10 * np.clip(fz, 0, 1)[..., None] * g * 1.6      # loose pale hairs
    return a, 0.0021 * h + 0.00020 * fib + 0.00022 * fz


def m_nal(p):
    a, h = nalbind(p.uv, p.col)
    a, r, h = wear(p, a, 0.95 + 0 * h, h, mud=0, damp=0, sun=1.0, grime=0.8)
    return a, r, 0, h, None


def m_yarn(p):
    k = p.uv[..., 1] / 0.0016 + 0.8 * np.sin(p.uv[..., 0] * 400)
    f = np.abs(np.mod(k, 1) - 0.5) * 2
    a = lin(p.col) * (0.5 + 0.6 * np.sqrt(1 - f ** 2))[..., None]
    return a, 0.92 + 0 * f, 0, 0.0004 * np.sqrt(1 - f ** 2), None


def m_band(p):
    """Tablet-woven narrow band: garters, straps."""
    v, u = p.uv[..., 1], p.uv[..., 0]
    k = np.abs(np.mod(v / 0.0016 + 0.5, 1) - 0.5) * 2
    t = np.mod(u / 0.0030 + 0.5 * np.floor(v / 0.0016 + 0.5) + k * 0.5, 1)
    y = np.sqrt(np.clip(1 - k ** 2, 0, 1)) * (0.6 + 0.4 * np.sin(t * np.pi))
    a = lin(p.col) * (0.5 + 0.6 * y)[..., None]
    c2 = p.opt.get("col2")
    if c2 is not None:
        m = (np.mod(np.floor(v / 0.0016 + 0.5), 4) < 1)[..., None]
        a = np.where(m, lin(c2) * (0.5 + 0.6 * y)[..., None], a)
    a, r, h = wear(p, a, 0.9 + 0 * y, 0.0005 * y, mud=1, damp=0.6, sun=0, grime=1)
    return a, r, 0, h, None


def m_float(p):
    """Tarred, blown-up sealskin with the hair scraped off; seam and tar runs."""
    a, r, h = leather(p, p.col, "hide", 0.4, 0.5, 1.0)
    n = fbm(p.P * [1, 1, 0.35], 0.05, 4, 53)
    t = st(0.0, 0.45, n)
    a = a * (1 - 0.72 * t)[..., None]
    r = r - 0.18 * t
    return a, np.clip(r, 0.3, 0.9), 0, h + 0.0006 * fbm(p.uv, 0.02, 3, 54, ridged=True), None


def _hsh(i, k=0.0):
    return np.mod(np.sin(i * 127.1 + k * 311.7) * 43758.5453, 1)


TUFT = (0.058, 0.032, 6)           # length, width, how many different ones


def m_furcard(p):
    """Four tufts of short lying hair, two pale and two dark."""
    L, W, nk = 0.026, 0.030, 4
    h, w = p.uv.shape[:2]
    o, A = affine(p.uv); Ai = np.linalg.inv(A)
    T = np.ones((h, w, 3)) * lin(p.col) * 0.6; Z = np.zeros((h, w)); Al = np.zeros((h, w))
    rng = np.random.default_rng(3)
    B = np.array([0, 0.33, 0.66, 1.0])
    for q in range(nk):
        n = 230
        y0 = 0.08 + 0.84 * rng.beta(1.7, 1.7, n); e_ = np.abs(y0 - 0.5) * 2                 # thin and short towards its sides: no card shows
        s0 = np.minimum(rng.uniform(0, 0.55, n) * rng.uniform(0, 1, n) + 0.30 * e_ ** 2 * rng.uniform(0, 1, n), 0.6); ln = rng.uniform(0.26, 0.52, n)
        ln = np.minimum(ln, 0.985 - s0) * (1 - 0.6 * e_ ** 2)
        an = rng.normal(0, 0.16, n)
        t = s0[:, None] + ln[:, None] * B
        y = y0[:, None] + (an[:, None] * ln[:, None] * B + rng.normal(0, 0.05, n)[:, None] * B ** 2) * L / W
        X = (np.stack([t * L, (np.clip(y, 0.02, 0.98) + q) * W], -1) - o) @ Ai.T
        k = np.argsort(-s0); X = X[k]
        R = np.maximum(0.00021 / p.px, 0.5) * np.array([1, 1, 0.7, 0.2]) * rng.uniform(0.7, 1.2, n)[:, None]
        c = (lin((0.205, 0.180, 0.155)) if q >= 2 else lin(p.col)) * np.exp(rng.normal(0, 0.16, n))[:, None]
        _strokes(X, R, c * 0.6, c * 1.2, np.zeros(n), np.full(n, 0.0008 / p.px), T, Z, Al, 0.5)
    return T.astype(np.float32), 0.52 + 0 * T[..., 0].astype(np.float32), 0, (Z * p.px).astype(np.float32), Al.astype(np.float32)


def m_hairs(p):
    """Hair standing past a cut edge: u along the edge, v outwards (0..len)."""
    ln, w = p.opt["len"], p.opt.get("w", 0.00032)
    u, v = p.uv[..., 0], p.uv[..., 1] / ln
    al, a, h = 0, 0, 0
    for q in range(3):
        x = u / w * (1 + 0.13 * q) + v * (2.2 * np.sin(u * 330 + q * 2) + 1.4) + q * 0.37
        i = np.floor(x)
        t = _hsh(i, q + 3)
        on = np.clip((0.40 - np.abs(x - i - 0.5)) * 6, 0, 1) * np.clip((0.35 + 0.65 * t - v) * 9, 0, 1)
        sh = (0.62 + 0.6 * _hsh(i, q + 7))
        a = np.where(on > al, sh, a); h = np.where(on > al, 0.0002 * q, h); al = np.maximum(al, on)
    base = np.clip((0.16 - v) * 14, 0, 1)
    al = np.maximum(al, base)
    a = np.where(a == 0, 0.7, a)
    return lin(p.col) * a[..., None], 0.62 + 0 * u, 0, h, al


def m_fray(p):
    """Loose thread ends of a worn wool or linen edge."""
    ln, w = p.opt["len"], 0.0011
    u, v = p.uv[..., 0], p.uv[..., 1] / ln
    x = u / w + 0.9 * v * np.sin(np.floor(u / w) * 1.7) + 0.35 * np.sin(v * 7 + np.floor(u / w))
    i = np.floor(x)
    t = _hsh(i, 5)
    on = np.clip((0.36 * (1 - 0.4 * v) - np.abs(x - i - 0.5)) * 6, 0, 1) * np.clip((0.12 + 0.95 * t ** 2.2 - v) * 10, 0, 1)
    al = np.maximum(on, np.clip((0.14 + 0.06 * t - v) * 14, 0, 1))
    tw = 0.8 + 0.25 * np.sin(v * ln / 0.0009 + x * 6)
    return lin(p.col) * 1.12 * (tw * (0.8 + 0.4 * _hsh(i, 6)))[..., None], 0.93 + 0 * u, 0, 0.0003 * on, al


MATS = dict(wadmal=m_wadmal, quilt=m_quilt, linen=m_linen, apron=m_apron, hide=m_hide, leather=m_leather, shoe=m_shoe, sealfur=m_sealfur, fleece=m_fleece,
            iron=m_iron, bronze=m_bronze, mail=m_mail, felt=m_felt, cord=m_cord, thong=m_thong, horn=m_horn, bone=m_bone, wood=m_wood, stone=m_stone, nal=m_nal, yarn=m_yarn, band=m_band, float=m_float, furcard=m_furcard, fleececard=m_fleececard, hairs=m_hairs, fray=m_fray)

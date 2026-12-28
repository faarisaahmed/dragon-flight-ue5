"""Texture helpers for the plant kit: scans in, texture sets out (numpy + PIL). Colours are linear floats 0..1 inside."""
import os
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plib import CACHE, ROOT, TEX

ACG = os.path.join(CACHE, "ambientcg")
DL = os.path.join(ROOT, "Data", "Downloads", "Models")


def lin(a):
    a = np.asarray(a, np.float32)
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def load(path, data=False, size=None):
    im = Image.open(path)
    if data and im.mode.startswith("I"):      # 16-bit heights: PIL's own conversion would clip them to white
        im = Image.fromarray(np.asarray(im).astype(np.float32) / 257.0)
        if size:
            im = im.resize(size, Image.BICUBIC)
        return np.clip(np.asarray(im, np.float32) / 255, 0, 1)
    im = im.convert("L" if data else "RGB")
    if size:
        im = im.resize(size, Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255
    return a if data else lin(a)


def acg(i, kind, **k):
    d = os.path.join(ACG, i)
    f = [x for x in os.listdir(d) if x.endswith(kind + ".jpg") or x.endswith(kind + ".png")][0]
    return load(os.path.join(d, f), **k)


def lum(a):
    return a @ np.array([0.2126, 0.7152, 0.0722], np.float32)


smooth_ = lambda a, lo, hi: (lambda t: t * t * (3 - 2 * t))(np.clip((a - lo) / (hi - lo), 0, 1))  # noqa: E731


def normal(h, strength=1.0, wrap=False):
    """Normal map (+Y up, OpenGL) from a height field in pixels."""
    m = "wrap" if wrap else "nearest"
    dx = ndi.sobel(h, 1, mode=m) / 8 * strength
    dy = -ndi.sobel(h, 0, mode=m) / 8 * strength
    n = np.stack([-dx, -dy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def save(slot, col, nor=None, rough=None, ao=None, trans=None, alpha=None, res="2k", q=93):
    os.makedirs(TEX, exist_ok=True)
    def put(im, path, **k):        # whole or not at all: a stopped run must not leave half a picture
        im.save(path + ".tmp", "PNG" if path.endswith("png") else "JPEG", **k); os.replace(path + ".tmp", path)
    p = lambda k, e="jpg": os.path.join(TEX, f"{slot}_{k}_{res}.{e}")  # noqa: E731
    u8 = lambda a: (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)  # noqa: E731
    c = u8(srgb(col))
    if alpha is not None:
        put(Image.fromarray(np.dstack([c, u8(alpha)])), p("diff", "png"))
        put(Image.fromarray(u8(alpha)), p("alpha", "png"))
    else:
        put(Image.fromarray(c), p("diff"), quality=q, subsampling=0)
    if nor is not None:
        put(Image.fromarray(u8(nor)), p("nor_gl"), quality=95, subsampling=0)
    if rough is not None:
        ao = np.ones_like(rough) if ao is None else ao
        put(Image.fromarray(u8(np.dstack([ao, rough, np.zeros_like(rough)]))), p("arm"), quality=92, subsampling=0)
    if trans is not None:
        put(Image.fromarray(u8(srgb(trans))), p("trans"), quality=q, subsampling=0)
    print("[tex]", slot, col.shape, "mean albedo", np.round(col.reshape(-1, 3).mean(0), 3))


def noise(shape, scale, seed, octaves=4, wrap=True):
    """Fractal noise about 0 +-1. scale = pixels of the biggest blob (scalar or (y, x))."""
    r = np.random.default_rng(seed)
    out = np.zeros(shape, np.float32)
    sy, sx = (scale, scale) if np.isscalar(scale) else scale
    amp = 1.0
    for o in range(octaves):
        g = r.standard_normal((max(2, int(round(shape[0] / sy * 2 ** o))), max(2, int(round(shape[1] / sx * 2 ** o)))))
        z = ndi.zoom(np.pad(g, 2, mode="wrap"), (shape[0] / g.shape[0], shape[1] / g.shape[1]), order=3)
        oy, ox = int(round(2 * shape[0] / g.shape[0])), int(round(2 * shape[1] / g.shape[1]))
        z = z[oy:oy + shape[0], ox:ox + shape[1]]
        z = np.pad(z, ((0, shape[0] - z.shape[0]), (0, shape[1] - z.shape[1])), mode="edge")
        out += amp * z
        amp *= 0.5
    return out / (out.std() + 1e-6)


def straighten(col, op, box, W, H, horizontal=False):
    """Pull one scanned blade out of an atlas as a straight strip W x H, tip up. box = (x0, y0, x1, y1) in fractions."""
    if horizontal:
        col, op = np.rot90(col), np.rot90(op)
        x0, y0, x1, y1 = box
        box = (y0, 1 - x1, y1, 1 - x0)
    h, w = op.shape
    x0, y0, x1, y1 = int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)
    c, m = col[y0:y1, x0:x1], op[y0:y1, x0:x1] > 0.5
    lab, n = ndi.label(m)
    if n > 1:
        m = lab == 1 + np.argmax(ndi.sum(m, lab, range(1, n + 1)))
    rows = np.where(m.any(1))[0]
    a, b = rows[0], rows[-1]
    ys = np.linspace(a, b, H)
    L = np.array([np.argmax(m[y]) if m[y].any() else np.nan for y in range(len(m))], float)
    R = np.array([m.shape[1] - 1 - np.argmax(m[y][::-1]) if m[y].any() else np.nan for y in range(len(m))], float)
    ok = ~np.isnan(L)
    L, R = np.interp(range(len(m)), np.where(ok)[0], L[ok]), np.interp(range(len(m)), np.where(ok)[0], R[ok])
    L, R = ndi.gaussian_filter1d(L, 3), ndi.gaussian_filter1d(R, 3)
    in_ = np.minimum((R - L) * 0.12, 2.5)
    l, r = np.interp(ys, range(len(m)), L + in_), np.interp(ys, range(len(m)), R - in_)
    X = l[:, None] + (r - l)[:, None] * np.linspace(0, 1, W)[None]
    Y = np.repeat(ys[:, None], W, 1)
    return np.stack([ndi.map_coordinates(c[..., k], [Y, X], order=1) for k in range(3)], -1)

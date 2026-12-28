"""The scans (Poly Haven, CC0) as torch arrays: linear colour, height in metres, normals; mean colour known."""
import os
import sys

import numpy as np
import torch
from PIL import Image

import geo
from geo import DEV
Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
TEX = os.path.join(ROOT, "Data/Photoreal/_cache/polyhaven/tex")
SIZE = dict(marble_cliff_03=5.75, rock_face_04=2.0, quarry_wall=1.8, quarry_wall_02=1.8, rock_surface=2.0, rock_08=1.5, rock_face=2.38, rock_face_03=2.70, dark_rock=2.42, dark_rock_02=2.0, lichen_rock=2.0, marble_cliff_01=4.30, marble_cliff_02=6.80, marble_cliff_04=12.66,
            marble_cliff_05=20.0, marble_cliff_06=8.14, marble_rock_03=1.80, coast_land_rocks_01=20.0, rock_pitted_mossy=1.0, seaside_rock=2.0, cliff_side=1.83, tiger_rock=2.55,
            aerial_grass_rock=15.0, rock_boulder_dry=1.8, leafy_grass=2.0, coast_sand_01=1.5, gray_rocks=1.8)
_mem = {}


def _img(path, n):
    im = Image.open(path)
    if im.mode.startswith("I"):
        a = np.asarray(im).astype("f4") / 65535
        if a.ndim == 3:
            a = a[..., 0]
        k = a.shape[0] // n
        return a.reshape(n, k, n, k).mean((1, 3)) if k > 1 else a
    a = np.asarray(im.convert("RGB").resize((n, n), Image.BOX) if im.size[0] != n else im.convert("RGB")).astype("f4") / 255
    return a


def _find(i, key):
    for e in (".png", ".jpg", ".exr"):
        p = os.path.join(TEX, i, key + e)
        if os.path.exists(p):
            return p


def lin(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype("f4")


def height(i, n=1024):
    """Height in metres (zero mean), scaled so that its slopes agree with the scan's own normal map."""
    d = _img(_find(i, "disp"), n)
    if d.ndim == 3:
        d = d.mean(-1)
    m = _img(_find(i, "nor_gl"), n) * 2 - 1
    s = SIZE[i]
    nz = np.clip(m[..., 2], .15, 1)
    gx, gy = -m[..., 0] / nz, m[..., 1] / nz              # dh/dx, dh/drow (OpenGL: +y is up the picture)
    px = s / n
    dx = (np.roll(d, -1, 1) - np.roll(d, 1, 1)) / (2 * px)
    dy = (np.roll(d, -1, 0) - np.roll(d, 1, 0)) / (2 * px)
    k = float((dx * gx + dy * gy).sum() / (dx * dx + dy * dy).sum())
    return (d - d.mean()) * k, k


def get(i, n=1024):
    """Colour and height at n x n, kept on disk so that a piece does not read 60 MB PNGs again."""
    if (i, n) not in _mem:
        f = os.path.join(ROOT, "Data/Photoreal/_cache/cliffs_lib", f"{i}_{n}.npz")
        if not os.path.exists(f):
            c = lin(_img(_find(i, "diff"), n))
            h = height(i, n)[0] if _find(i, "disp") else np.zeros((n, n))
            os.makedirs(os.path.dirname(f), exist_ok=True)
            np.savez(f[:-4] + ".tmp.npz", c=c.astype("f2"), h=h.astype("f4"))
            os.replace(f[:-4] + ".tmp.npz", f)
        d = np.load(f)
        _mem[i, n] = dict(c=torch.tensor(d["c"].astype("f4"), device=DEV), h=torch.tensor(d["h"], device=DEV), size=SIZE[i], n=n)
    return _mem[i, n]


def sample(a, uv):
    """Bilinear, wrapping. a: (n, n[, c]); uv in tiles, v up."""
    n = a.shape[0]
    if geo.FAST:
        c = 1 if a.ndim == 2 else a.shape[2]
        q = uv.reshape(-1, 2).contiguous()
        o = torch.empty(len(q) * c, device=DEV)
        if len(q):
            geo._LIB.tex(o, q, a.contiguous(), torch.tensor([n, c], dtype=torch.int32, device=DEV), threads=len(q))
        return o.view(uv.shape[:-1] if a.ndim == 2 else (*uv.shape[:-1], c))
    x, y = uv[..., 0] * n - .5, -uv[..., 1] * n - .5
    x0, y0 = torch.floor(x), torch.floor(y)
    fx, fy = x - x0, y - y0
    x0, y0 = x0.long() % n, y0.long() % n
    x1, y1 = (x0 + 1) % n, (y0 + 1) % n
    f = a.reshape(n * n, -1)
    g = lambda yy, xx: f[yy * n + xx]
    fx, fy = fx[..., None], fy[..., None]
    r = (g(y0, x0) * (1 - fx) + g(y0, x1) * fx) * (1 - fy) + (g(y1, x0) * (1 - fx) + g(y1, x1) * fx) * fy
    return r[..., 0] if a.ndim == 2 else r


if __name__ == "__main__":
    for i in SIZE:
        get(i)
        if len(sys.argv) > 1 and _find(i, "disp"):
            h, k = height(i)
            c = lin(_img(_find(i, "diff"), 256)).reshape(-1, 3)
            print(f"{i:22s} {SIZE[i]:6.2f} m  scale {k:6.3f}  h p1..p99 {np.percentile(h, 1):6.3f} {np.percentile(h, 99):6.3f}  mean linear {c.mean(0).round(3)}")

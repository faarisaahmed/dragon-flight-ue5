"""Quick look at a built island without Blender: python3 look.py name out.jpg x,z,height,heading,pitch[,fov] ...   (world metres; ev_<name>.npy)"""
import ctypes
import os
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import common as C
import build as B0

HERE = os.path.dirname(os.path.abspath(__file__))
so = os.path.join(C.CACHE, "peek.dylib")
if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(os.path.join(HERE, "peek.c")):
    subprocess.check_call(["clang", "-O3", "-ffast-math", "-shared", "-o", so, os.path.join(HERE, "peek.c")])
lib = ctypes.CDLL(so)
P = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_float))  # noqa: E731
G, sm = ndimage.gaussian_filter, C.smooth


def views(h, x0, z0, cams, out, cell=C.CELL, az=235, el=35, agl=False):
    s = np.hypot(*np.gradient(h, cell))
    rng = np.random.default_rng(1)
    nz = rng.standard_normal(h.shape).astype(np.float32)
    nz = G(nz, 1.2) * 3 + G(nz, 6) * 14
    rock = sm(0.85, 1.25, s + 0.06 * nz)[..., None]
    curv = np.clip((h - G(h, 5)) / 8, -1, 1)
    grass = np.array([0.105, 0.125, 0.040]) * (1 - 0.0 * rock) * (1 + 0.12 * nz + 0.0 * curv)[..., None] * np.where((curv < 0)[..., None], np.array([0.8, 1.05, 0.8]), np.array([1.15, 1.0, 0.95]))
    A = (grass * (1 - rock) + np.array([0.085, 0.080, 0.074]) * (1 + 0.15 * nz)[..., None] * rock).astype(np.float32)
    ao = np.clip(1 - 0.035 * (G(h, 5) - h), 0.45, 1.15).astype(np.float32).copy()
    a, e = np.radians(az), np.radians(el)
    sun = np.array([np.sin(a) * np.cos(e), np.sin(e), -np.cos(a) * np.cos(e)], np.float32)
    h = np.ascontiguousarray(h, np.float32); A = np.ascontiguousarray(A)
    n = h.shape[1]
    ims, w, hh, f = [], 1280, 720, ctypes.c_float
    # peek wants square colour and height rasters
    m = max(h.shape)
    if h.shape[0] != h.shape[1]:
        h = np.pad(h, ((0, m - h.shape[0]), (0, m - h.shape[1])), constant_values=-50).copy()
        A = np.pad(A, ((0, m - A.shape[0]), (0, m - A.shape[1]), (0, 0))).copy(); ao = np.pad(ao, ((0, m - ao.shape[0]), (0, m - ao.shape[1])), constant_values=1).copy()
    for x, z, y, hd, pt, *fv in cams:
        if agl:
            y = y + max(0, h[int((z - z0) / cell), int((x - x0) / cell)])
        o = np.zeros((hh, w, 3), np.float32)
        lib.peek(P(h), m, m, f(cell), P(A), m, P(ao), f(x - x0), f(z - z0), f(y), f(np.radians(hd)), f(np.radians(pt)), f(np.radians(fv[0] if fv else 62)), P(sun), w, hh, f(26000), P(o))
        o = o * 0.85
        o = (o * (2.51 * o + 0.03)) / (o * (2.43 * o + 0.59) + 0.14)
        ims.append(np.clip(np.clip(o, 0, 1) ** (1 / 2.2) * 255, 0, 255).astype(np.uint8))
    k = 2 if len(ims) > 1 else 1
    while len(ims) % k:
        ims.append(np.zeros_like(ims[0]))
    Image.fromarray(np.concatenate([np.concatenate(ims[i:i + k], 1) for i in range(0, len(ims), k)], 0)).save(out, quality=90)


if __name__ == "__main__":
    import isles
    n, out = sys.argv[1:3]
    H = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16"))
    if n == "world":
        h, b = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")), (0, 0, 0, 0)
    else:
        import json
        T, _ = (None, 0) if n == "crop" else isles.tiles(H)
        b = json.load(open(os.path.join(C.CACHE, "crop.json"))) if n == "crop" else next(t for t in T if n in t["names"] or n == f"skerry_{t['k']}")["box"]
        h = np.load(os.path.join(C.CACHE, f"ev_{n}.npy"))
        o = H[b[0]:b[1], b[2]:b[3]]
        h = np.where(h > 0, h, np.minimum(o, -1))
    views(h, b[2] * C.CELL - C.S / 2, b[0] * C.CELL - C.S / 2, [tuple(map(float, q.split(","))) for q in sys.argv[3:]], out)

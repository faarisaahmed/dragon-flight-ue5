"""Shared paths, formats and small helpers of the terrain pass. Metres; rows = web z = UE Y (south is +), columns = x."""
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OLD = os.path.join(ROOT, "Data", "World")                       # today's world: read only
OUT = os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World")          # WORLD_DIR: a copy, for trials
GROUND = os.path.join(ROOT, "Data", "Photoreal", "Ground")
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "terrain")
REVIEW = os.path.join(ROOT, "Data", "Photoreal", "_review", "terrain")
S = 45000.0
N = 8129
CELL = S / (N - 1)


def read_r16(path, n=None):
    a = np.fromfile(path, dtype="<u2")
    n = n or int(round(len(a) ** 0.5))
    return (a.reshape(n, n).astype(np.float32) - 32768.0) * (4.0 / 128.0)


def write_r16(path, h):
    v = np.clip(np.round(h * 32.0 + 32768.0), 0, 65535).astype("<u2")
    v.tofile(path)
    return v


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ij(x, z, n=N):
    """fractional (row, col) of a world point on an n grid"""
    c = S / (n - 1)
    return (z + S / 2) / c, (x + S / 2) / c


def crop(H, x, z, r):
    c = S / (H.shape[0] - 1)
    j, i = ij(x, z, H.shape[0])
    k = int(r / c)
    j, i = int(round(j)), int(round(i))
    return H[max(0, j - k):j + k, max(0, i - k):i + k]


def shade(h, cell, az=315.0, el=40.0, ao=True):
    """Shaded relief: sun + sky with a light hypsometric tint; the sea blue."""
    from scipy import ndimage
    gy, gx = np.gradient(h, cell)
    nz = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    a, e = np.radians(az), np.radians(el)
    L = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
    s = np.clip((-gx * L[0] - gy * L[1] + L[2]) * nz, 0, 1)
    if ao:
        c = np.zeros_like(h)
        for sg in (3, 12, 40):
            c += np.clip((h - ndimage.gaussian_filter(h, sg)) / (sg * cell * 0.35), -1, 1) / 3
        s = s * (0.85 + 0.35 * c)
    t = np.clip(h / 600.0, 0, 1)[..., None]
    tint = np.array([0.80, 0.86, 0.72]) * (1 - t) + np.array([1.0, 0.98, 0.95]) * t
    rgb = np.clip(s[..., None] * 1.15 + 0.06, 0, 1) * tint
    sea = h <= 0
    d = np.clip(-h / 120.0, 0, 1)[..., None]
    rgb = np.where(sea[..., None], np.array([0.42, 0.60, 0.68]) * (1 - d) + np.array([0.10, 0.22, 0.34]) * d, rgb)
    return (np.clip(rgb, 0, 1) * 255).astype(np.uint8)


def world():
    return json.load(open(os.path.join(OLD, "World.json")))

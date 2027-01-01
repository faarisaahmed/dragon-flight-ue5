"""The PT_ maps read in numpy, by world position, as the material reads them: heights for real relief, and single prints set into it. Works with PIL or inside Blender."""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
M = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal", "Materials")
MATS = json.load(open(os.path.join(HERE, "mats.json"))) if os.path.exists(os.path.join(HERE, "mats.json")) else {}
LAYERS = ("PT_Mud", "PT_Earth", "PT_Wash", "PT_Trample")
_C = {}


def read(path):
    """a picture as floats 0..1, its first row at the top"""
    if path not in _C:
        try:
            from PIL import Image
            a = np.asarray(Image.open(path)); a = a.astype("f4") / (65535. if a.dtype != np.uint8 else 255.)
        except ImportError:
            import bpy
            im = bpy.data.images.load(path, check_existing=False); im.colorspace_settings.name = "Non-Color"; im.alpha_mode = "CHANNEL_PACKED"; w, h = im.size; a = np.empty(w * h * im.channels, "f4"); im.pixels.foreach_get(a); a = a.reshape(h, w, -1)[::-1].copy(); bpy.data.images.remove(im); a = a[..., 0] if "_Height" in path else a
        _C[path] = a
    return _C[path]


def height(name, x, z, turn=False):
    """metres above the level of the ground. Blender's texture runs u = x / tile, v = y / tile = -z / tile from the bottom of the picture; turn: a quarter turned, for the second laying"""
    q = MATS[name]; a = read(os.path.join(M, name, f"T_{name}_Height_1K.png")); n = a.shape[0]; t = q["tile_m"]; y = -np.asarray(z); x = np.asarray(x)
    if turn:
        x, y = y + .37 * t, -x + .61 * t
    u, v = np.mod(x / t, 1) * n - .5, (1 - np.mod(y / t, 1)) * n - .5; i, j = np.floor(u).astype(int), np.floor(v).astype(int); u, v = u - i, v - j; i, j, i1, j1 = i % n, j % n, (i + 1) % n, (j + 1) % n
    return ((a[j, i] * (1 - u) + a[j, i1] * u) * (1 - v) + (a[j1, i] * (1 - u) + a[j1, i1] * u) * v - q["height_zero"]) * q["height_m"]


def relief(F, x, z):
    """the small relief of the ground at points whose rules are F (track.at): each material's own height by its share"""
    g = 1 - F["tread"]; h = np.zeros(len(x)); m, w = F["mud"], F["wash"]
    for name, k in (("PT_Mud", g * m), ("PT_Wash", g * w), ("PT_Earth", g * (1 - m - w).clip(0)), ("PT_Trample", F["tread"] * (F["d"] < .9))):
        q = np.nonzero(k > .01)[0]
        if len(q):
            h[q] += height(name, x[q], z[q]) * k[q]
    return h * (1 - .7 * F["pool"])


class Prints:
    """single prints (rows of track.prints()) as a fine field of height and wear round one place, 9 mm a cell"""
    def __init__(s, x, z, r, rows, soft, c=.009):
        s.x0, s.z0, s.c, s.n = x - r, z - r, c, int(2 * r / c); s.h, s.a = np.zeros((s.n, s.n), "f4"), np.zeros((s.n, s.n), "f4"); q = MATS["PT_Prints"]; H = (read(os.path.join(M, "PT_Prints", "T_PT_Prints_Height_1K.png")) - q["height_zero"]) * q["height_m"]; A = read(os.path.join(M, "PT_Prints", "T_PT_Prints_BaseColor_2K.png"))[::2, ::2, 3]; k = H.shape[0] // 4; cm = q["cell_m"]; R = int(.27 / c); g = np.arange(-R, R + 1); I, J = np.meshgrid(g, g); w = soft(rows[:, 1], rows[:, 2]) if len(rows) else []
        for (cell, px, pz, yaw, size), f in zip(rows, w):
            if f < .08:
                continue
            i0, j0 = int((px - s.x0) / c), int((pz - s.z0) / c)
            if min(i0, j0) < R or max(i0, j0) >= s.n - R:
                continue
            u, v = (I + .5 + i0) * c + s.x0 - px, -((J + .5 + j0) * c + s.z0 - pz); e, t = np.cos(yaw), np.sin(yaw); up, rt = (u * e + v * t) / abs(size), (u * t - v * e) / size; a, b = (rt / cm + .5) * k - .5, (.5 - up / cm) * k - .5; ok = (a > 0) & (b > 0) & (a < k - 1.01) & (b < k - 1.01); a, b = np.where(ok, a, 0), np.where(ok, b, 0); i, j = a.astype(int), b.astype(int); a, b = a - i, b - j; cj, ci = int(cell) // 4 * k, int(cell) % 4 * k
            f_ = lambda P: np.where(ok, (P[cj + j, ci + i] * (1 - a) + P[cj + j, ci + i + 1] * a) * (1 - b) + (P[cj + j + 1, ci + i] * (1 - a) + P[cj + j + 1, ci + i + 1] * a) * b, 0)  # noqa: E731
            h, al = f_(H) * f, f_(A); q_ = (slice(j0 - R, j0 + R + 1), slice(i0 - R, i0 + R + 1)); s.h[q_] = s.h[q_] * (1 - .8 * al) + h; s.a[q_] = np.maximum(s.a[q_] * (1 - .8 * al), al * np.clip(-h / .012, 0, 1))

    def at(s, x, z, what="h"):
        a = s.h if what == "h" else s.a; u, v = (np.asarray(x) - s.x0) / s.c - .5, (np.asarray(z) - s.z0) / s.c - .5; ok = (u > 1) & (v > 1) & (u < s.n - 2) & (v < s.n - 2); i, j = np.where(ok, u, 1).astype(int), np.where(ok, v, 1).astype(int); u, v = u - i, v - j
        return np.where(ok, (a[j, i] * (1 - u) + a[j, i + 1] * u) * (1 - v) + (a[j + 1, i] * (1 - u) + a[j + 1, i + 1] * u) * v, 0.)

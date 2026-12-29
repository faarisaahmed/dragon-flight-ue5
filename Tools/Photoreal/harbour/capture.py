"""Straight-down pictures of a scan: colour, height, normal and outline, for atlases and for light meshes that carry the scan's own photograph."""
import ctypes
import os

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter

import cc
import scans
from sim import CACHE

HERE = os.path.dirname(os.path.abspath(__file__))


def _lib():
    so, src = os.path.join(CACHE, "rast.dylib"), os.path.join(HERE, "rast.c")
    return ctypes.CDLL(cc.build(so, src))


L = _lib()
ptr = lambda a: a.ctypes.data_as(ctypes.c_void_p)  # noqa: E731


def joined(name):
    """all parts of a scan in one: P, F, colour per corner is looked up later through (part, uv)"""
    q = scans.get(name)
    P = np.concatenate([a[0] for a in q]); off = np.cumsum([0] + [len(a[0]) for a in q[:-1]])
    F = np.concatenate([a[1] + o for a, o in zip(q, off)]); uv = np.concatenate([a[2] for a in q]); part = np.concatenate([np.full(len(a[1]), i) for i, a in enumerate(q)])
    pics = [None if a[3] is None else np.asarray(a[3], "f4") / 255 for a in q]
    vc = np.concatenate([np.full((len(a[0]), 3), .5, "f4") if a[5] is None else (np.asarray(a[5], "f4") / (255 if a[5].dtype == np.uint8 else 1)) for a in q])
    return P, F, uv, part, pics, vc


def principal(P, F=None):
    """rotation (rows: new axes) that lays the longest side along X and the thinnest along Z"""
    c = P.mean(0); w, v = np.linalg.eigh(np.cov((P - c)[::max(1, len(P) // 20000)].T)); R = v[:, ::-1].T
    if np.linalg.det(R) < 0:
        R[2] *= -1
    return R, c


def look(S, R, c, half, n, below=False):
    """S from joined(); view down the rotated Z on a square of side 2*half around c, n x n. -> colour (sRGB 0..1), height, mask"""
    P, F, uv, part, pics, vc = S
    q = (P - c) @ np.asarray(R).T
    if below:
        q = q * [1, -1, -1]                                                  # turned over about X
    z0 = q[:, 2].min() - 1e-6
    s = np.ascontiguousarray(np.stack([(q[:, 0] / half + 1) * n / 2, (1 - q[:, 1] / half) * n / 2, (q[:, 2] - z0) + half * .01, 0 * q[:, 0]], 1).astype("f4"))
    T = np.ascontiguousarray(F.astype("i4")); Z = np.zeros(n * n, "f4"); I = np.full(n * n, -1, "i4"); B = np.zeros((n * n, 2), "f4")
    L.vis(ptr(s), ptr(T), len(T), n, n, ptr(Z), ptr(I), ptr(B), 0)
    m = I >= 0; k = np.nonzero(m)[0]; t = F[I[k]]; a = s[t]
    x, y = (k % n) + .5, (k // n) + .5
    ar = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0])
    u = ((a[:, 1, 0] - x) * (a[:, 2, 1] - y) - (a[:, 1, 1] - y) * (a[:, 2, 0] - x)) / ar; v = ((a[:, 2, 0] - x) * (a[:, 0, 1] - y) - (a[:, 2, 1] - y) * (a[:, 0, 0] - x)) / ar
    b = np.stack([u, v, 1 - u - v], 1)
    w = (uv[t] * b[..., None]).sum(1); col = np.zeros((n * n, 3), "f4"); pt = part[I[k]]; cv = (vc[t] * b[..., None]).sum(1)
    for i, pc in enumerate(pics):
        j = pt == i
        if pc is None:
            col[k[j]] = cv[j]
        elif j.any():
            hh, ww = pc.shape[:2]; col[k[j]] = pc[np.clip(((1 - w[j, 1] % 1.0) * hh).astype(int), 0, hh - 1), np.clip((w[j, 0] % 1.0 * ww).astype(int), 0, ww - 1)]
    h = np.zeros(n * n, "f4"); h[k] = Z[k] - half * .01 + z0
    return col.reshape(n, n, 3), h.reshape(n, n), m.reshape(n, n)


def bleed(a, m):
    """fill outside the mask with the nearest inside value"""
    i = distance_transform_edt(~m, return_distances=False, return_indices=True)
    return a[tuple(i)]


def soft(h, m, s):
    w = m.astype("f4")
    return np.where(m, gaussian_filter(h * w, s) / np.maximum(gaussian_filter(w, s), 1e-4), h)


def sheet(names, out, n=360, cols=6, roll=0):
    """contact sheet: every scan from above and below in its principal frame"""
    ims = []
    for nm in names:
        S = joined(nm); R, c = principal(S[0]); q = (S[0] - c) @ R.T; c = c + ((q.max(0) + q.min(0)) / 2) @ R; half = np.abs((S[0] - c) @ R.T)[:, :2].max() * 1.03
        for b in (False, True):
            col, h, m = look(S, R, c, half, n, b); ims.append(np.where(m[..., None], col, .35))
        print(nm, len(S[1]), "size", np.round(np.ptp(q, axis=0), 3), flush=True)
    r = -(-len(ims) // cols); A = np.full((r * n, cols * n, 3), .2, "f4")
    for i, im in enumerate(ims):
        A[i // cols * n:(i // cols + 1) * n, i % cols * n:(i % cols + 1) * n] = im
    Image.fromarray((A * 255).astype("u1")).save(out, quality=88)


if __name__ == "__main__":
    import sys
    sheet(sys.argv[2:], sys.argv[1])

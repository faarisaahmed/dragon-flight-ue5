"""A quick clay picture of a dense mesh without Blender: z-buffer of the triangles' points, sun with a shadow map, sky by an
ambient term. For judging forms only; the studio judges the exported file."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi


def _proj(P, eye, tgt, foc=None):
    d = np.array(tgt, float) - eye
    d /= np.linalg.norm(d)
    r = np.cross(d, [0, 0, 1.])
    r /= np.linalg.norm(r)
    u = np.cross(r, d)
    q = P - eye
    x, y, z = q @ r, q @ u, q @ d
    return (x / z * foc, y / z * foc, z) if foc else (x, y, z)


def _splat(x, y, z, w, h, rad=1):
    buf = np.full(w * h, 1e9, "f4")
    X, Y = np.round(x).astype(int), np.round(y).astype(int)
    for dx in range(-rad, rad + 1):
        for dy in range(-rad, rad + 1):
            a, b = X + dx, Y + dy
            m = (a >= 0) & (a < w) & (b >= 0) & (b < h) & (z > 0)
            np.minimum.at(buf, b[m] * w + a[m], z[m].astype("f4") + .02 * (abs(dx) + abs(dy)))
    return buf.reshape(h, w)


def picture(path, P, F, eye, tgt, res=(1100, 1100), fov=40., sun=(-.75, -.55, .75), col=None, ao=None):
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    n = np.cross(b - a, c - a)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    C = (a + b + c) / 3
    s = np.array(sun, float)
    s /= np.linalg.norm(s)
    sx, sy, sz = _proj(C, C.mean(0) + s * 500, C.mean(0))
    k = 8.
    sx, sy = (sx - sx.min()) * k + 2, (sy - sy.min()) * k + 2
    W2, H2 = int(sx.max()) + 4, int(sy.max()) + 4
    sm = _splat(sx, sy, sz, W2, H2, 1)
    lit = sz < sm[np.clip(np.round(sy).astype(int), 0, H2 - 1), np.clip(np.round(sx).astype(int), 0, W2 - 1)] + .30
    w, h = res
    f = .5 * h / np.tan(np.radians(fov / 2))
    x, y, z = _proj(C, np.array(eye, float), tgt, f)
    X, Y = x + w / 2, h / 2 - y
    rad = max(1, int(np.ceil(.09 * f / np.median(z) / 2)))
    zb = _splat(X, Y, z, w, h, min(rad, 4))
    d = np.clip(n @ s, 0, 1) * lit
    sky = .5 + .5 * n[:, 2]
    e = d[:, None] * np.array([1.0, .93, .82]) * 2.6 + (.25 + .75 * sky[:, None]) * np.array([.55, .65, .8]) * .75
    e *= (.2 if col is None else col * 1.0)
    if ao is not None:
        e *= ao[:, None]
    img = np.zeros((h, w, 3), "f4") + np.array([.45, .55, .7])
    XI, YI = np.round(X).astype(int), np.round(Y).astype(int)
    o = np.argsort(-z)
    R = min(rad, 4)
    for dx in range(-R, R + 1):
        for dy in range(-R, R + 1):
            A, B = XI[o] + dx, YI[o] + dy
            m = (A >= 0) & (A < w) & (B >= 0) & (B < h) & (z[o] > 0)
            m[m] &= z[o][m] + .02 * (abs(dx) + abs(dy)) <= zb[B[m], A[m]] + 1e-3
            img[B[m], A[m]] = e[o][m]
    # screen-space ambient occlusion
    zf = np.where(zb > 1e8, np.median(z) * 1.5, zb)
    occ = 1
    for sg, st in ((4, 1.2), (14, 3.)):
        occ = occ * np.clip(1 - .8 * np.clip((zf - ndi.gaussian_filter(np.minimum(zf, zf + 0), sg)) / st, 0, 1), .15, 1)
    img = np.where(zb[..., None] > 1e8, img, img * occ[..., None])
    img = 1 - np.exp(-img * (1.6 if col is None else 2.6))
    Image.fromarray((np.clip(img, 0, 1) ** (1 / 2.2) * 255).astype("u1")).save(path)

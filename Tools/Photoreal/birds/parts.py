"""Hard parts shared by the species: bills from side profiles, toes, claws, webs, legs, jesses. Lengths in metres."""
import numpy as np

import avian as A
from avian import smooth, unit, fbm, TAU


def bill(paint, rect, top, edge, width, fn, n=40, m=25, bone=None, power=(0.8, 0.9), under=None):
    """One mandible. top: the profile away from the mouth (culmen, or the keel of the lower one); edge: the cutting edge; both (k, 2)
    side-view polylines (x, z), matched station by station from base to tip; width: half widths. under: how far the inner face bulges in."""
    T, E = A.spline(top, n), None
    t = np.linspace(0, 1, n)
    k = np.linspace(0, 1, len(edge))
    from scipy.interpolate import PchipInterpolator
    E = PchipInterpolator(k, np.asarray(edge, float))(t)
    W = PchipInterpolator(np.linspace(0, 1, len(width)), np.asarray(width, float))(t)
    q = np.linspace(-np.pi / 2, np.pi / 2, m)
    c, s = np.cos(q), np.sin(q)
    up = np.abs(c) ** power[0]
    la = np.sign(s) * np.abs(s) ** power[1]
    P = np.zeros((n, m, 3))
    P[..., 0] = E[:, None, 0] + (T[:, None, 0] - E[:, None, 0]) * up[None]
    P[..., 2] = E[:, None, 1] + (T[:, None, 1] - E[:, None, 1]) * up[None]
    P[..., 1] = -W[:, None] * la[None]
    ds, dp = np.gradient(P, axis=0), np.gradient(P, axis=1)
    N = np.cross(ds, dp)
    cen = P.mean(1, keepdims=True)
    N = unit(N * np.sign(((P - cen) * N).sum()))
    paint.grid(P, rect, fn, bone, normals=N)
    # the inside, seen only when looking up into the gape
    inner = np.stack([P[:, 0], P[:, m // 2] * 0.25 + (P[:, 0] + P[:, -1]) * 0.375, P[:, -1]], 1)
    x, y, w, h = rect
    uv = np.zeros((n, 3, 2)) + [x + w - 4, y + 4]
    paint.mesh.grid(paint.place(inner, inner)[0], uv, paint.mat, paint.place(inner, -np.broadcast_to(N[:, m // 2][:, None], inner.shape))[1], bone)
    return P


def scutes(a, b, count, L, dark=0.25):
    """Height (mm) and shade for a scaled toe or shank: broad plates on the upper side, small round scales elsewhere. b 0..1 round, 0 = 1 = top."""
    r = np.minimum(b, 1 - b) * 2                               # 0 top .. 1 sole
    p = a * count + 0.12 * np.cos(r * 6)
    f = p - np.floor(p)
    plate = np.clip(np.minimum(f, 1 - f) / 0.13, 0, 1) ** 0.6
    n1, n2 = a * count * 2.6, b * 17
    n1 = n1 + 0.5 * (np.floor(n2) % 2)
    d = np.sqrt((n1 - np.floor(n1) - 0.5) ** 2 + (n2 - np.floor(n2) - 0.5) ** 2)
    grain = np.clip(1.15 - 1.9 * d, 0, 1) ** 0.6
    top = smooth(0.46, 0.36, r)
    h = plate * top + grain * 0.8 * (1 - top)
    return h * 0.35, 1 - dark * (1 - h)


def toe(paint, rect, pts, r0, r1, skin, bone=None, joints=3, count=14, n=26, m=15, flat=0.82, rough=0.55, web=False):
    """A scaled toe along pts (top line of the bone), swelling at its joints."""
    path = A.spline(pts, n)
    t = np.linspace(0, 1, n)
    rad = r0 + (r1 - r0) * t
    q = np.cos((t * joints) * TAU) * 0.5 + 0.5
    a = np.linspace(0, TAU, m)
    sole = np.clip(-np.cos(a), 0, 1)[None]
    b = 1 + 0.07 * q[:, None] + 0.24 * sole ** 2 * (1 - q[:, None]) - 0.05 * sole
    P = A.tube(path, rad, n=m - 1, squash=flat, bumps=b)
    L = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()

    def fn(p, u, v):
        h, sh = scutes(u, v, count, L)
        n_ = fbm(u * 9, v * 5, 11)
        c = np.asarray(skin(u, v, p), float)
        c = np.broadcast_to(c, u.shape + (3,)) * (sh * (0.86 + 0.28 * n_))[..., None]
        return np.clip(c, 0, 1), h, np.full_like(u, rough) + 0.12 * (1 - sh)
    paint.grid(P, rect, fn, bone, up=-1, wrap=True, strength=0.9)
    return path


def claw(paint, rect, base, direction, down, length, r, colour, bone=None, curl=1.25, n=14, m=9):
    d, u = unit(np.asarray(direction, float)), unit(np.asarray(down, float))
    a = np.linspace(0, curl, n)
    k = length / curl
    path = np.asarray(base) + d * (np.sin(a) * k)[:, None] + u * ((1 - np.cos(a)) * k)[:, None]
    t = np.linspace(0, 1, n)
    P = A.tube(path, r * (1 - t) ** 0.8 + 0.00015, up=-u, n=m - 1, squash=1.15)
    c = np.asarray(colour, float)

    def fn(p, x, y):
        s = fbm(x * 3, y * 26, 7)
        return c * (0.75 + 0.5 * s)[..., None] + 0.05 * smooth(0.25, 0.0, x)[..., None], 0.03 * s, np.full_like(x, 0.28) + 0.2 * s
    paint.grid(P, rect, fn, bone, up=-1, wrap=True)


def leg(paint, rect, pts, r0, r1, skin, bone=None, count=16, n=22, m=17, flat=1.15, rough=0.55, up=(1, 0, 0)):
    path = A.spline(pts, n)
    t = np.linspace(0, 1, n)
    P = A.tube(path, r0 + (r1 - r0) * t + 0.12 * r1 * np.exp(-((t - 1) / 0.12) ** 2), up=up, n=m - 1, squash=flat)

    def fn(p, u, v):
        h, sh = scutes(u, v, count, 1)
        n_ = fbm(u * 7, v * 5, 21)
        c = np.broadcast_to(np.asarray(skin(u, v, p), float), u.shape + (3,)) * (sh * (0.86 + 0.28 * n_))[..., None]
        return np.clip(c, 0, 1), h, np.full_like(u, rough) + 0.12 * (1 - sh)
    paint.grid(P, rect, fn, bone, up=-1, wrap=True, strength=0.9)
    return path


def web(paint, rect, a, b, skin, sag=0.35, bone=None, n=14, m=11, thick=0.0006, rough=0.5):
    """The skin between two toes: a, b (k, 3) polylines from the root out; the free edge hangs back between the tips."""
    A1, B1 = A.spline(a, n), A.spline(b, n)
    v = np.linspace(0, 1, m)[None]
    t = np.linspace(0, 1, n)[:, None]
    cut = 1 - sag * 4 * v * (1 - v) * 0.5
    T = t * cut * (n - 1)
    from scipy.ndimage import map_coordinates as mc
    g = lambda C: np.stack([mc(C[:, k], [T], order=1, mode="nearest") for k in range(3)], -1)  # noqa: E731
    P = g(A1) * (1 - v)[..., None] + g(B1) * v[..., None]
    P[..., 2] -= 0.0012 * np.sin(np.pi * v) * np.sin(np.pi * np.clip(t, 0, 1))
    for sgn in (1, -1):
        def fn(p, x, y):
            w = fbm(x * 5, y * 22, 31) * 0.6 + fbm(x * 30, y * 30, 32) * 0.4
            c = np.broadcast_to(np.asarray(skin(x, y, p), float), x.shape + (3,)) * (0.8 + 0.4 * w)[..., None]
            return np.clip(c, 0, 1), 0.25 * w, np.full_like(x, rough)
        Q = P + np.array([0, 0, sgn * thick])
        N = unit(np.cross(np.gradient(Q, axis=0), np.gradient(Q, axis=1)))
        N = N * np.sign(N[..., 2:].mean() * sgn)
        paint.grid(Q, rect, fn, bone, normals=N)


def leather(col=(0.36, 0.24, 0.15), seed=3):
    col = np.asarray(col, float)

    def fn(p, x, y):
        n = fbm(x * 40, y * 12, seed) * 0.5 + fbm(x * 160, y * 50, seed + 1) * 0.5
        e = np.minimum(y, 1 - y)
        c = col * (0.7 + 0.6 * n)[..., None] * (0.72 + 0.28 * smooth(0.0, 0.09, e))[..., None]
        return c, 0.12 * n, 0.55 + 0.3 * n
    return fn


def strap(paint, rect, pts, width, normal, fn, thick=0.0011, n=40, bone=None):
    """A flat thong along pts."""
    path = A.spline(pts, n)
    t = unit(np.gradient(path, axis=0))
    nn = np.broadcast_to(np.asarray(normal, float), t.shape)
    nn = unit(nn - (nn * t).sum(1, keepdims=True) * t)
    r = np.cross(t, nn)
    a = np.array([[-1, -0.6], [-1, 0.6], [-0.9, 1], [0.9, 1], [1, 0.6], [1, -0.6], [0.9, -1], [-0.9, -1], [-1, -0.6]])
    P = path[:, None] + r[:, None] * (a[:, 0] * width / 2)[None, :, None] + nn[:, None] * (a[:, 1] * thick)[None, :, None]
    c = P.mean(1, keepdims=True)
    paint.grid(P, rect, fn, bone, normals=unit(P - c), wrap=True)
    return path

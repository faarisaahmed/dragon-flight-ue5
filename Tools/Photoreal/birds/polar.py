"""One skin from the bill tip to the tail: a body lofted from its outline, painted from photographs of real specimens laid on it from the side, from above
and from below. The layers are joined band by band (broad tones over centimetres, feather detail over millimetres), so head, neck and body are one surface
and no join exists to be seen.

Frame: metres, Z up, bill to +X, left is +Y. t: 0 on the back, +pi/2 on the left, +-pi under the belly. All tables in cm.
"""
import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator

from wingmesh import quads, unit
from wingspec import lum

CM = 0.01
TAU = 2 * np.pi


def smooth(a, b, x):
    t = np.clip((np.asarray(x, np.float32) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def fbm(shape, cell, seed, octaves=3):
    g = np.random.default_rng(seed)
    o, a = np.zeros(shape, np.float32), 1.0
    for k in range(octaves):
        c = max(cell / 2 ** k, 2)
        n = g.random((int(shape[0] / c) + 3, int(shape[1] / c) + 3)).astype(np.float32)
        o += a * cv2.resize(n, (int(n.shape[1] * c), int(n.shape[0] * c)), interpolation=cv2.INTER_CUBIC)[:shape[0], :shape[1]]
        a *= 0.5
    return (o - o.mean()) / o.std()


class Polar:
    def __init__(self, prof, dens=((0, 1.0),), W=2048, H=1700, size=2048, bumps=(), power=(2.0, 2.0)):
        """prof rows: x, top, bottom, half width, height of the widest place (0 bottom .. 1 top)[, power above, power below]"""
        pr = sorted([list(r) + [0.5] * (5 - len(r)) + list(power)[len(r) - 5 if len(r) > 5 else 0:] if len(r) < 7 else list(r) for r in prof])
        pr = np.array(pr, float)
        self.f = PchipInterpolator(pr[:, 0], pr[:, 1:])
        self.x0, self.x1 = pr[0, 0], pr[-1, 0]
        xx = np.linspace(self.x0, self.x1, 4000)
        d = np.interp(xx, *np.array(dens, float).T)
        c = np.concatenate([[0], np.cumsum((d[1:] + d[:-1]) / 2)])
        self._s, self._x = c / c[-1], xx
        self.W, self.H, self.size, self.bumps = W, H, size, bumps
        self.warp = None

    def spot(self, x, z, deep=0.0):
        """The place on the left side of the skin at x, z (cm), sunk by deep, and the normal there."""
        s, t = self.s_of(x), np.linspace(0.05, np.pi - 0.05, 400)
        P = self.at(np.full(400, s), t) / CM
        i = np.argmin(np.abs(P[:, 2] - z) + 1e-3 * np.abs(t - np.pi / 2))
        e = 1e-3
        n = unit(np.cross(self.at(np.array([s + e]), t[i:i + 1]) - self.at(np.array([s - e]), t[i:i + 1]), self.at(np.array([s]), t[i:i + 1] + 0.01) - self.at(np.array([s]), t[i:i + 1] - 0.01)))[0]
        n = n * np.sign(n[1])
        return P[i] - n * deep, n

    def X(self, s):
        return np.interp(s, self._s, self._x)

    def s_of(self, x):
        return np.interp(x, self._x, self._s)

    def raw(self, x, t):
        """cm; x, t broadcast"""
        x, t = np.broadcast_arrays(np.asarray(x, float), np.asarray(t, float))
        top, bot, hw, mid, pu, pd = np.moveaxis(self.f(x), -1, 0)
        zc = bot + (top - bot) * mid
        co, si = np.cos(t), np.sin(t)
        p = np.where(co >= 0, pu, pd)
        q = 2 / p
        z = zc + np.where(co >= 0, top - zc, zc - bot) * np.sign(co) * np.abs(co) ** q
        y = hw * np.sign(si) * np.abs(si) ** q
        return np.stack([x, y, z], -1)

    def at(self, s, t):
        P = self.raw(self.X(s), t)
        if self.bumps:
            h = 0
            for (cx, cy, cz), (rx, ry, rz), a in self.bumps:
                h = h + a * np.exp(-(((P[..., 0] - cx) / rx) ** 2 + ((np.abs(P[..., 1]) - cy) / ry) ** 2 + ((P[..., 2] - cz) / rz) ** 2))
            top = self.f(P[..., 0])
            c = np.stack([P[..., 0], np.zeros(P.shape[:-1]), top[..., 1] + (top[..., 0] - top[..., 1]) * top[..., 3]], -1)
            d = P - c
            P = P + d / np.maximum(np.linalg.norm(d, axis=-1, keepdims=True), 0.05) * h[..., None]
        if self.warp:
            P = self.warp(P)
        return P * CM

    def table(self):
        """Every texel's place and normal, and the distance round the skin from the back's middle line (cm)."""
        s = (np.arange(self.W) + 0.5) / self.W
        t = -np.pi + (np.arange(self.H) + 0.5) / self.H * TAU
        q = 4
        s_, t_ = np.meshgrid(np.linspace(0, 1, self.W // q), np.linspace(-np.pi, np.pi, self.H // q + 1))
        P = self.at(s_, t_)
        N = unit(np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0)))
        if (N[P.shape[0] // 2, :, 2].mean()) < 0:
            N = -N
        d = np.linalg.norm(np.diff(P, axis=0), axis=-1)
        a = np.concatenate([np.zeros((1, P.shape[1])), np.cumsum(d, 0)]) / CM
        a = a - a[P.shape[0] // 2]
        up = lambda A: cv2.resize(A.astype(np.float32), (self.W, self.H), interpolation=cv2.INTER_LINEAR)  # noqa: E731
        self.P, self.N, self.arc = np.dstack([up(P[..., i]) for i in range(3)]) / CM, unit(np.dstack([up(N[..., i]) for i in range(3)])), up(a)
        self.T = np.repeat(t[:, None], self.W, 1).astype(np.float32)
        self.x = self.X(s).astype(np.float32)
        self.px = np.gradient(self.x)                                       # cm per texel along
        return self

    # ------------------------------------------------------------------------------------------------- photographs on the skin
    def side(self, im, st, vert=None, inset=0.03):
        """st rows: x, (u, v) of the upper outline, (u, v) of the lower outline."""
        a = np.array([[r[0], *r[1], *r[2]] for r in sorted(st)], float)
        g = PchipInterpolator(a[:, 0], a[:, 1:])(np.clip(self.x, a[0, 0], a[-1, 0]))
        x = np.clip(self.P[..., 0], a[0, 0], a[-1, 0])
        g = np.dstack([np.interp(x, self.x, g[:, i]) for i in range(4)])
        f = self.f(np.clip(self.P[..., 0], self.x0, self.x1))
        r = (self.P[..., 2] - f[..., 1]) / np.maximum(f[..., 0] - f[..., 1], 0.05)
        if vert:
            r = np.interp(r, *np.array(vert, float).T)
        r = inset + (1 - 2 * inset) * np.clip(r, 0, 1)
        u, v = g[..., 2] * (1 - r) + g[..., 0] * r, g[..., 3] * (1 - r) + g[..., 1] * r
        ok = (self.x >= a[0, 0]) & (self.x <= a[-1, 0])
        return cv2.remap(im, u.astype(np.float32), v.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), np.broadcast_to(ok[None], u.shape).astype(np.float32)

    def plan(self, im, st, below=False, flip=False, across=None, mirror=False, flat=False):
        """From above or below. st rows: x, (u, v) of the middle line, px per cm across. across: (du, dv) unit direction in the picture of the bird's left."""
        a = np.array([[r[0], *r[1], r[2]] for r in sorted(st)], float)
        x = np.clip(self.x, a[0, 0], a[-1, 0])
        g = PchipInterpolator(a[:, 0], a[:, 1:])(x)
        d = np.gradient(g[:, :2], axis=0)
        d = unit(cv2.GaussianBlur(d.astype(np.float32), (1, 201), 60))
        n = np.stack([-d[:, 1], d[:, 0]], 1) if across is None else np.repeat(np.array([across], float), len(x), 0)
        off = self.arc if not below else np.sign(self.arc) * np.abs(self.arc) - np.sign(self.arc) * np.abs(self.arc[-1])[None]
        if flat:                                                             # seen straight on, as the camera saw it
            off = self.P[..., 1]
        if flip:
            off = -off
        if mirror:                                                           # the clean half of the specimen on both sides
            off = np.abs(off)
        u = g[None, :, 0] + off * g[None, :, 2] * n[None, :, 0]
        v = g[None, :, 1] + off * g[None, :, 2] * n[None, :, 1]
        ok = (self.x >= a[0, 0]) & (self.x <= a[-1, 0])
        return cv2.remap(im, u.astype(np.float32), v.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101), np.broadcast_to(ok[None], u.shape).astype(np.float32)


def blend(layers, bands=6, wrap=192):
    """layers: (image, weight). Laplacian pyramid blend; the picture wraps from top to bottom."""
    H, W = layers[0][1].shape
    m = 2 ** bands
    h2, w2 = (H + 2 * wrap + m - 1) // m * m, (W + m - 1) // m * m
    pad = lambda a: cv2.copyMakeBorder(np.concatenate([a[-wrap:], a, a[:wrap]]), 0, h2 - H - 2 * wrap, 0, w2 - W, cv2.BORDER_REPLICATE)  # noqa: E731
    num, den = [0] * (bands + 1), [0] * (bands + 1)
    for im, w in layers:
        g, gw = pad(im.astype(np.float32)), pad(np.maximum(w, 1e-6).astype(np.float32))
        for k in range(bands + 1):
            if k < bands:
                n = cv2.pyrDown(g)
                lap = g - cv2.pyrUp(n)
            else:
                lap = g
            num[k] = num[k] + lap * gw[..., None]
            den[k] = den[k] + gw
            if k < bands:
                g, gw = n, cv2.pyrDown(gw)
    o = num[-1] / den[-1][..., None]
    for k in range(bands - 1, -1, -1):
        o = cv2.pyrUp(o) + num[k] / den[k][..., None]
    return np.clip(o[wrap:wrap + H, :W], 0.004, 0.96)


def relief(rgb, scales=((1.2, 0.5), (3.0, 1.0), (8.0, 0.8)), strength=1.0, mask=None):
    """A normal map from the photograph's own fine shading: feather edges, shafts, barbs."""
    L = np.log(np.maximum(lum(rgb.astype(np.float32)), 0.03))
    h, prev = 0, L
    for s, a in scales:
        lo = cv2.GaussianBlur(L, (0, 0), s)
        h = h + a * np.clip(prev - lo, -0.35, 0.35)
        prev = lo
    h = cv2.GaussianBlur(h.astype(np.float32), (0, 0), 0.7)
    if mask is not None:
        h = h * mask
    gx, gy = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3) / 8
    n = np.dstack([-gx * 3.2 * strength, gy * 3.2 * strength, np.ones_like(h)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def contour(b, a, seed=3, soft=0.5):
    """Small feathers of the body, laid like tiles but none like the next. b: along the bird towards the tail, a: round it, both in feather widths. -> height (0..1), shade (about 0)."""
    b, a = np.broadcast_arrays(np.asarray(b, np.float32), np.asarray(a, np.float32))
    b = b + 0.22 * fbm(b.shape, 220, seed) + 0.05 * fbm(b.shape, 40, seed + 1)
    a = a + 0.22 * fbm(b.shape, 200, seed + 2) + 0.05 * fbm(b.shape, 46, seed + 3)
    rng = np.random.default_rng(seed)
    J = rng.normal(0, 1, (256, 256, 4)).astype(np.float32)
    h, sh, done = np.zeros_like(b), np.zeros_like(b), np.zeros(b.shape, bool)
    st = 0.52                                                                 # one row behind the other
    r0 = np.floor(b / st).astype(int)
    for k in range(4, -2, -1):                                                # the row furthest ahead lies on top
        r = r0 - k
        x = a + 0.5 * (r % 2)
        i = np.floor(x).astype(int)
        j = J[r % 256, i % 256]
        u = (x - i - 0.5 + 0.10 * j[..., 0]) * 2
        ln = st * (2.55 + 0.42 * j[..., 1])
        t = (b - r * st) / ln                                                 # 0 root, 1 tip
        end = 1 - 0.30 * np.abs(u) ** 2.2
        m = (t < end) & ~done & (t > 0)
        d = np.clip(end - t, 0, 1)
        edge = np.exp(-d / 0.07)
        hh = 0.35 + 0.65 * np.clip(t, 0, 1) - 0.18 * u ** 2 - 0.25 * edge
        ss = 0.45 * edge - 0.5 * np.exp(-((d - 0.0) / 0.018)) - 0.35 * np.exp(-(u / 0.07) ** 2) * (t < 0.85) + 0.30 * j[..., 2] - 0.4 * np.clip(0.45 - t, 0, 1)
        h, sh = np.where(m, hh, h), np.where(m, ss, sh)
        done |= m
    amp = 0.55 + 0.45 * np.clip(0.5 + 0.5 * fbm(b.shape, 160, seed + 9), 0, 1)
    s = 0.6 + 1.6 * soft
    return cv2.GaussianBlur(h, (0, 0), s) * amp, cv2.GaussianBlur(sh, (0, 0), s) * amp


def bump_map(h, k):
    """Height (in texels) to an OpenGL normal map."""
    gx, gy = cv2.Sobel(h.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(h.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3) / 8
    n = np.dstack([-gx * k, gy * k, np.ones_like(h)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def add_normal(a, b):
    n = np.dstack([a[..., 0] / a[..., 2] + b[..., 0] / b[..., 2], a[..., 1] / a[..., 2] + b[..., 1] / b[..., 2], np.ones(a.shape[:2])])
    return (n / np.linalg.norm(n, axis=2, keepdims=True)).astype(np.float32)


def skin_mesh(mb, B, weights, sg, nt, mat, rect, size, tag=0):
    """sg: stations (0..1); rect: x, y, w, h of the picture in the atlas."""
    x, y, w, h = rect
    t = np.linspace(-np.pi, np.pi, nt)
    s_, t_ = np.meshgrid(sg, t, indexing="ij")
    P = B.at(s_, t_)
    e = 1e-3
    N = unit(np.cross(B.at(np.clip(s_ + e, 0, 1), t_) - B.at(np.clip(s_ - e, 0, 1), t_), B.at(s_, t_ + 0.01) - B.at(s_, t_ - 0.01)))
    c = P.mean(1, keepdims=True)
    N *= np.sign((N * (P - c)).sum((1, 2), keepdims=True) + 1e-12)
    N[~np.isfinite(N).all(-1)] = [1, 0, 0]
    N[0], N[-1] = unit(0.35 * N[0] + [-0.6, 0, 0]), unit(0.35 * N[-1] + [0.6, 0, 0])
    uv = np.stack([(x + np.clip(s_, 0.5 / w, 1 - 0.5 / w) * w) / size, 1 - (y + (np.clip((t_ + np.pi) / TAU, 0.5 / h, 1 - 0.5 / h)) * h) / size], -1)
    mb.add(P, uv, quads(len(sg), nt), mat, weights(P.reshape(-1, 3)), tag, N)
    for k in (0, len(sg) - 1):                                               # both ends closed
        v = np.concatenate([P[k], P[k].mean(0)[None]])
        n = np.repeat([[-1.0 if k == 0 else 1.0, 0, 0]], nt + 1, 0)
        u = np.concatenate([uv[k], uv[k].mean(0)[None]])
        u[-1, 1] = uv[k, nt // 2, 1]
        f = np.stack([np.arange(nt - 1), np.arange(1, nt), np.full(nt - 1, nt)], 1)
        mb.add(v, u, f, mat, weights(v), tag, n)


# ------------------------------------------------------------------------------------------------------------------------------- eyes

def eyeball(mb, c, axis, r, rect, size, w, mat, show=1.15, nr=8, na=28, tag=0, up=(0, 0, 1)):
    """The visible cap of the eye, as a disc in its cell of the texture."""
    axis = unit(np.asarray(axis, float))
    e1 = unit(np.cross(up, axis))
    e2 = np.cross(axis, e1)
    a, q = np.meshgrid(np.linspace(0, show, nr), np.linspace(0, TAU, na), indexing="ij")
    d = np.cos(a)[..., None] * axis + np.sin(a)[..., None] * (np.cos(q)[..., None] * e1 + np.sin(q)[..., None] * e2)
    x, y, w_, h_ = rect
    rr = a / show * 0.49
    uv = np.stack([(x + w_ * (0.5 + rr * np.cos(q))) / size, 1 - (y + h_ * (0.5 - rr * np.sin(q))) / size], -1)
    mb.add(np.asarray(c) + d * r, uv, quads(nr, na), mat, {k: np.full(nr * na, v) for k, v in w.items()}, tag, d)


def eye_picture(n, iris, pupil=0.45, limbus=0.86, seed=1, rays=0.22, dark=(0.02, 0.017, 0.015)):
    """-> BGR, roughness"""
    yy, xx = np.mgrid[0:n, 0:n] / (n - 1) * 2 - 1
    r, q = np.hypot(xx, yy) * 1.02, np.arctan2(yy, xx)
    g = np.random.default_rng(seed)
    ray = sum(np.sin(q * k + g.uniform(0, 6)) * g.uniform(0.3, 1) for k in g.integers(20, 90, 14)) / 6
    c = np.asarray(iris, np.float32)[None, None] * (1 + rays * ray * 0.6 - 0.25 * smooth(0.75, 0.4, r / limbus))[..., None]
    p = smooth(pupil + 0.03, pupil - 0.03, r)[..., None]
    e = smooth(limbus - 0.10, limbus + 0.02, r)[..., None]
    c = c * (1 - p) + np.float32(dark) * 0.6 * p
    c = c * (1 - e) + np.float32(dark) * e
    return np.clip(c, 0.005, 1)[..., ::-1].astype(np.float32), np.full((n, n), 0.06, np.float32)


def lid(mb, c, axis, r, half, thick, rect, size, w, mat, tilt=0.0, na=36, nb=8, up=(0, 0, 1), tag=0, corner=1.0, out=1.0):
    """The rim of the lids: a soft ring on the ball, wider than high, a little pointed towards the bill."""
    axis = unit(np.asarray(axis, float))
    e1 = unit(np.cross(up, axis))
    e2 = np.cross(axis, e1)
    q = np.linspace(0, TAU, na)
    ax, ay = half[0] * np.cos(q) * (1 + (corner - 1) * np.maximum(np.cos(q), 0) ** 4), half[1] * np.sin(q)
    ct, st = np.cos(tilt), np.sin(tilt)
    ax, ay = ax * ct - ay * st, ax * st + ay * ct
    a = np.hypot(ax, ay)
    dr = (ax / a)[:, None] * e1 + (ay / a)[:, None] * e2
    p = np.asarray(c) + r * out * (np.cos(a)[:, None] * axis + np.sin(a)[:, None] * dr)
    n = unit(p - np.asarray(c))
    tg = np.gradient(p, axis=0)
    tg[0] = tg[-1] = tg[0] + tg[-1]
    tg = unit(tg)
    b = np.cross(tg, n)
    b *= np.sign((b * dr).sum(1, keepdims=True))
    k = np.linspace(-0.5 * np.pi, 1.15 * np.pi, nb)                            # from inside the eye over the rim down to the face
    x, y, w_, h_ = rect
    V = p[:, None] + thick * (np.sin(k)[None, :, None] * n[:, None] * 0.75 - np.cos(k)[None, :, None] * b[:, None] * np.where(k > np.pi / 2, 1.9, 1.0)[None, :, None])
    N = unit(np.sin(k)[None, :, None] * n[:, None] - np.cos(k)[None, :, None] * b[:, None])
    uv = np.stack(np.broadcast_arrays((x + 1 + (w_ - 2) * (q / TAU)[:, None]) / size, 1 - (y + 1 + (h_ - 2) * np.linspace(0, 1, nb)[None]) / size), -1)
    mb.add(V, uv, quads(na, nb), mat, {kk: np.full(na * nb, v) for kk, v in w.items()}, tag, N)

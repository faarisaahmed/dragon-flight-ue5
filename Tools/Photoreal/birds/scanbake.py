"""Bakes a scan onto its game mesh, texel by texel in numpy: position, normal, scan colour, feather direction; the painters in scanbirds.py turn that into a living
bird's colours. Then loose feather cards, eyes and the npz/PNG that glb.py ships."""
import json
import os

import cv2
import numba as nb
import numpy as np
from scipy.spatial import cKDTree

import plume

np.seterr(all="ignore")


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-20)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    t = np.asarray(t, np.float32)
    assert t.ndim < 2, t.shape                                      # (n, 1) would blow up to n x n
    return a * (1 - t[..., None]) + np.asarray(b, np.float32) * t[..., None]


def lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def lum(c):
    return c @ np.array([0.2126, 0.7152, 0.0722], np.float32)


@nb.njit(cache=True, parallel=True)
def _raster(uv, f, S, tid, bc):
    for r in nb.prange(16):                                          # by horizontal bands, so two triangles never race
        y0, y1 = r * S // 16, (r + 1) * S // 16
        for t in range(len(f)):
            a, b, c = f[t]
            ax, ay, bx, by, cx, cy = uv[a, 0] * S, uv[a, 1] * S, uv[b, 0] * S, uv[b, 1] * S, uv[c, 0] * S, uv[c, 1] * S
            lo, hi = max(int(min(ay, by, cy) - 0.5), y0), min(int(max(ay, by, cy) + 1), y1 - 1)
            if lo > hi:
                continue
            d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(d) < 1e-12:
                continue
            xl, xh = max(int(min(ax, bx, cx) - 0.5), 0), min(int(max(ax, bx, cx) + 1), S - 1)
            for y in range(lo, hi + 1):
                for x in range(xl, xh + 1):
                    px, py = x + 0.5, y + 0.5
                    w0 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / d
                    w1 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / d
                    w2 = 1 - w0 - w1
                    if w0 >= -1e-5 and w1 >= -1e-5 and w2 >= -1e-5:
                        tid[y, x] = t
                        bc[y, x, 0], bc[y, x, 1], bc[y, x, 2] = w0, w1, w2


@nb.njit(cache=True)
def _hash(i, j, k, s):
    h = (i * 73856093) ^ (j * 19349663) ^ (k * 83492791) ^ (s * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h &= 0xFFFFFFFF
    h = (h ^ (h >> 16)) * 2246822519
    return ((h ^ (h >> 13)) & 0xFFFFFF) / 16777216.0


@nb.njit(cache=True)
def _vn(x, y, z, s):
    i, j, k = int(np.floor(x)), int(np.floor(y)), int(np.floor(z))
    u, v, w = x - i, y - j, z - k
    u, v, w = u * u * (3 - 2 * u), v * v * (3 - 2 * v), w * w * (3 - 2 * w)
    o = 0.0
    for a in range(2):
        for b in range(2):
            for c in range(2):
                o += _hash(i + a, j + b, k + c, s) * (u if a else 1 - u) * (v if b else 1 - v) * (w if c else 1 - w)
    return o


@nb.njit(cache=True, parallel=True)
def noise(P, cell, seed, octaves=1):
    o = np.zeros(len(P), np.float32)
    for q in nb.prange(len(P)):
        a, t, k = 1.0, 0.0, 1.0 / cell
        for e in range(octaves):
            o[q] += a * _vn(P[q, 0] * k + 1000, P[q, 1] * k + 1000, P[q, 2] * k + 1000, seed + e)
            t += a
            a *= 0.55
            k *= 2.1
        o[q] /= t
    return o


@nb.njit(cache=True, parallel=True)
def lic(P, D, cell, length, seed, steps=14):
    """Noise combed along D: barbs. ~0..1, mean 0.5."""
    o = np.zeros(len(P), np.float32)
    k = 1.0 / cell
    for q in nb.prange(len(P)):
        t = 0.0
        for e in range(steps):
            s = ((e + 0.5) / steps - 0.5) * length
            t += _vn((P[q, 0] + D[q, 0] * s) * k + 1000, (P[q, 1] + D[q, 1] * s) * k + 1000, (P[q, 2] + D[q, 2] * s) * k + 1000, seed)
        o[q] = 0.5 + (t / steps - 0.5) * 2.2
    return o


class Flow:
    """Which way the feathers lie. lines: polylines in the bird's frame, each running the way the feathers point; weight falls with distance."""

    def __init__(self, lines, power=3.0):
        P, D = [], []
        for l in lines:
            l = np.asarray(l, float)
            for a, b in zip(l[:-1], l[1:]):
                n = max(2, int(np.linalg.norm(b - a) / 0.012))
                t = (np.arange(n) + 0.5)[:, None] / n
                P.append(a + (b - a) * t)
                D.append(np.repeat(unit(b - a)[None], n, 0))
        self.P, self.D, self.pw = np.concatenate(P), np.concatenate(D), power
        self.t = cKDTree(self.P)

    def __call__(self, P, N=None):
        d, i = self.t.query(P, k=min(12, len(self.P)), workers=-1)
        w = 1 / np.maximum(d, 1e-3) ** self.pw
        v = (self.D[i] * w[..., None]).sum(1)
        if N is not None:
            v = v - N * (v * N).sum(1, keepdims=True)
        return unit(v).astype(np.float32)


class Bake:
    def __init__(self, low, size=4096):
        z = np.load(low) if isinstance(low, str) else low
        self.v, self.uv, self.f, self.w = z["v"].astype(np.float64), z["uv"].astype(np.float64), z["f"].astype(np.int64), z["w"]
        self.S = size
        self._normals()
        tid, bc = np.full((size, size), -1, np.int32), np.zeros((size, size, 3), np.float32)
        img = np.stack([self.uv[:, 0], 1 - self.uv[:, 1]], 1)
        _raster(img, self.f, size, tid, bc)
        self.m = tid >= 0
        f, b = self.f[tid[self.m]], bc[self.m]
        self.fi, self.bc = f, b
        it = lambda a: np.einsum("ij,ijk->ik", b, a[f]).astype(np.float32)  # noqa: E731
        self.P, self.N, self.T = it(self.v), unit(it(self.n)), it(self.t)
        self.T = unit(self.T - self.N * (self.T * self.N).sum(1, keepdims=True))
        self.B = np.cross(self.N, self.T) * it(self.sg[:, None])
        a = np.linalg.norm(np.cross(self.v[self.f[:, 1]] - self.v[self.f[:, 0]], self.v[self.f[:, 2]] - self.v[self.f[:, 0]]), axis=1).sum() / 2
        self.px = np.sqrt(a / self.m.sum())                          # metres per texel
        print(f"[bake] {size}: cover {self.m.mean():.2f}, {0.01 / self.px:.1f} px/cm, area {a * 1e4:.0f} cm2", flush=True)

    def _normals(self):
        v, f, uv = self.v, self.f, self.uv
        e1, e2 = v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
        fn = np.cross(e1, e2)
        k = self.w.max() + 1
        nw = np.stack([sum(np.bincount(self.w[f[:, i]], fn[:, c], k) for i in range(3)) for c in range(3)], 1)
        self.n = unit(nw)[self.w]
        d1, d2 = uv[f[:, 1]] - uv[f[:, 0]], uv[f[:, 2]] - uv[f[:, 0]]
        det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
        r = np.sign(det)[:, None]
        T, B = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) * r, (e2 * d1[:, :1] - e1 * d2[:, :1]) * r
        ac = lambda q: np.stack([sum(np.bincount(f[:, i], q[:, c], len(v)) for i in range(3)) for c in range(3)], 1)  # noqa: E731
        T, B = ac(T), ac(B)
        self.t = unit(T - self.n * (T * self.n).sum(1, keepdims=True))
        self.sg = np.sign((np.cross(self.n, self.t) * B).sum(1))

    def take(self, cloud, k=5, sharp=0.55, Q=None):
        """Scan colour and scan normal at every texel."""
        P, N, C = cloud
        tr = cKDTree(P)
        self.I = np.zeros(len(self.P), np.int64)
        self.Qm = None if Q is None else np.zeros((len(self.P), 3), np.float32)
        o_c, o_n, o_d = np.zeros((len(self.P), 3), np.float32), np.zeros((len(self.P), 3), np.float32), np.zeros(len(self.P), np.float32)
        for s in range(0, len(self.P), 1500000):
            e = slice(s, s + 1500000)
            d, i = tr.query(self.P[e], k=k, workers=-1)
            self.I[e] = i[:, 0]
            n = N[i]
            w = 1 / np.maximum(d, 2e-5) ** 2 * np.clip((n * self.N[e][:, None]).sum(-1) + 0.15, 0.002, 1) ** 2
            w = (w / w.sum(1, keepdims=True)).astype(np.float32)
            if Q is not None:                                        # place in the photograph (or on the scan), smoothly between the samples of the same picture
                q = Q[i]
                k_ = w * (np.floor_divide(q[..., 0], 100) == np.floor_divide(q[:, :1, 0], 100)) * (np.abs(q[..., 1] - q[:, :1, 1]) < 0.7)
                self.Qm[e] = (q * k_[..., None]).sum(1) / np.maximum(k_.sum(1), 1e-9)[:, None]
            o_c[e], o_n[e], o_d[e] = (C[i] * w[..., None]).sum(1), (n * w[..., None]).sum(1), d[:, 0]
        o_n = unit(o_n)
        bad = (o_n * self.N).sum(1) < 0.1
        o_n[bad] = self.N[bad]
        self.C, self.H, self.D = o_c, unit(o_n * sharp + self.N * (1 - sharp)) if sharp < 1 else o_n, o_d
        return self

    def image(self, a, fill=True):
        a = np.asarray(a, np.float32)
        o = np.zeros((self.S, self.S) + a.shape[1:], np.float32)
        o[self.m] = a
        if fill:
            if not hasattr(self, "_near"):
                _, lab = cv2.distanceTransformWithLabels((~self.m).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
                ys, xs = np.nonzero(self.m)
                tab = np.zeros((lab.max() + 1, 2), np.int32)
                tab[lab[ys, xs]] = np.stack([ys, xs], 1)
                self._near = tab[lab[~self.m]]
            o[~self.m] = o[self._near[:, 0], self._near[:, 1]]
        return o

    def blur(self, a, mm):
        """Blur over the surface (within charts) by about mm millimetres."""
        s = mm * 1e-3 / self.px
        k = max(1, int(s / 3))
        o = np.zeros((self.S, self.S) + a.shape[1:], np.float32)
        o[self.m] = a
        w = self.m.astype(np.float32)
        z = (self.S // k, self.S // k)
        oo, ww = cv2.resize(o, z, interpolation=cv2.INTER_AREA), cv2.resize(w, z, interpolation=cv2.INTER_AREA)
        oo, ww = cv2.GaussianBlur(oo, (0, 0), s / k), cv2.GaussianBlur(ww, (0, 0), s / k)
        r = oo / np.maximum(ww, 1e-4)[..., None] if a.ndim > 1 else oo / np.maximum(ww, 1e-4)
        return cv2.resize(r, (self.S, self.S), interpolation=cv2.INTER_LINEAR)[self.m]

    def write(self, base, rgb, rough, height=None, metal=None, ao=None, bump=1.0, normal=None):
        """rgb sRGB 0..1; height in millimetres."""
        n = self.H if normal is None else normal
        t = np.stack([(n * self.T).sum(1), (n * self.B).sum(1), (n * self.N).sum(1)], 1)
        t[:, 2] = np.maximum(t[:, 2], 0.15)
        t /= t[:, 2:]
        if height is not None:
            h = self.image(height)
            gx, gy = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3) / 8
            s = 1e-3 / self.px * bump
            t[:, 0] -= np.clip(gx[self.m] * s, -1.2, 1.2)
            t[:, 1] += np.clip(gy[self.m] * s, -1.2, 1.2)
        t = unit(t)
        sv = lambda p, a: cv2.imwrite(p, a[..., ::-1] if a.ndim == 3 else a, [cv2.IMWRITE_PNG_COMPRESSION, 4])  # noqa: E731
        q = lambda a: np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)  # noqa: E731
        sv(base + "_BaseColor.png", q(self.image(rgb)))
        sv(base + "_Normal.png", q(self.image(t) * 0.5 + 0.5))
        z = np.ones(len(rgb), np.float32)
        sv(base + "_ORM.png", q(self.image(np.stack([z if ao is None else ao, rough, 0 * z if metal is None else metal], 1))))


# ------------------------------------------------------------------------------------------------------------------- feathers, eyes

class Parts:
    """Loose feather cards and eyes in one small masked texture (2048 x 1024)."""

    def __init__(self, seed=5, W=2048, H=1024):
        self.W, self.H = W, H
        self.rgb, self.al = np.full((H, W, 3), 0.5, np.float32), np.zeros((H, W), np.float32)
        self.h, self.ro = np.zeros((H, W), np.float32), np.full((H, W), 0.62, np.float32)
        self.v, self.n, self.uv, self.f, self.off = [], [], [], [], 0
        self.rng = np.random.default_rng(seed)
        self.x = 0
        self.cells = {}

    def add(self, v, n, uv, f):
        self.v.append(np.asarray(v, float)), self.n.append(np.asarray(n, float)), self.uv.append(np.asarray(uv, float)), self.f.append(np.asarray(f, np.int64) + self.off)
        self.off += len(v)

    def stamps(self, palette, shapes, x0=520, h=None):
        """palette (k, 3) sRGB; shapes: list of dicts for plume.feather. One row of the texture per shape."""
        self.pal = np.asarray(palette, np.float32)
        k = len(self.pal)
        w = (self.W - x0) // k
        y = 0
        self.shapes = shapes
        for s, sh in enumerate(shapes):
            hh = h or self.H // len(shapes)
            for i, c in enumerate(self.pal):
                im = plume.feather(hh - 6, (w - 4) / (hh - 6), sh["wl"] , sh["wr"], plume.flat(c * sh.get("tone", 1.0), root=np.clip(c * sh.get("root", 0.92), 0, 1)), sh.get("barbs", 34), cx=0.5, slope=sh.get("slope", 1.3),
                                   tsep=sh.get("tsep", 0.45), ragged=sh.get("ragged", 0.35), down=sh.get("down", 0.25), shaft_w=sh.get("shaft", 0.004), shaft_c=np.clip(c * 0.9, 0, 1), shaft_mix=0.4,
                                   splits=sh.get("splits", 0.15), wave=0.05, seed=17 * i + 101 * s + 1, tone=sh.get("mott", 0.12))
                a, b = y + 3, x0 + i * w + 2
                self.rgb[a:a + im.shape[0], b:b + im.shape[1]] = im[..., :3]
                self.al[a:a + im.shape[0], b:b + im.shape[1]] = im[..., 3]
                self.h[a:a + im.shape[0], b:b + im.shape[1]] = im[..., 4]
                self.cells[s, i] = (b, a, im.shape[1], im.shape[0])
            y += hh
        self.asp = (w - 4) / (hh - 6)

    def cards(self, P, N, D, L, W, col, lift, shape=0, curl=0.25, sink=0.0008, nv=3, side_curve=0.15, fluff=0.8):
        """P root points, N surface normals, D directions, L lengths, W widths, col colours, lift: angle off the skin (radians)."""
        n = len(P)
        L, W, lift = (np.broadcast_to(a, (n,)).astype(float) for a in (L, W, lift))
        shape = np.broadcast_to(shape, (n,))
        pi = cKDTree(self.pal).query(col)[1]
        S = unit(np.cross(N, D))
        t = np.linspace(0, 1, nv)
        c = np.array([-1, 0, 1.0])
        ang = lift[:, None] * (1 - curl * t[None] * 2)
        fwd = np.cumsum(np.concatenate([np.zeros((n, 1)), np.cos((ang[:, 1:] + ang[:, :-1]) / 2)], 1), 1) / (nv - 1)
        upw = np.cumsum(np.concatenate([np.zeros((n, 1)), np.sin((ang[:, 1:] + ang[:, :-1]) / 2)], 1), 1) / (nv - 1)
        mid = P[:, None] - N[:, None] * sink + D[:, None] * (fwd * L[:, None])[..., None] + N[:, None] * (upw * L[:, None])[..., None]
        v = mid[:, :, None] + S[:, None, None] * (c[None, None, :, None] * (W / 2)[:, None, None, None]) - N[:, None, None] * ((c ** 2)[None, None, :, None] * (W * side_curve)[:, None, None, None])
        nn = unit(N[:, None, None] * fluff + (N * np.cos(lift)[:, None] - D * np.sin(lift)[:, None])[:, None, None] * (1 - fluff) + S[:, None, None] * (c * 0.22)[None, None, :, None])
        nn = np.broadcast_to(nn, v.shape)
        cell = np.array([self.cells[int(s), int(i)] for s, i in zip(shape, pi)], float)
        u = (cell[:, 0:1] + cell[:, 2:3] * (c + 1) / 2) / self.W
        w = 1 - (cell[:, 1:2] + cell[:, 3:4] * (1 - t[None])) / self.H
        uv = np.stack([np.broadcast_to(u[:, None], (n, nv, 3)), np.broadcast_to(w[:, :, None], (n, nv, 3))], -1)
        q = np.arange(nv * 3).reshape(nv, 3)
        a, b, d, e = q[:-1, :-1].ravel(), q[:-1, 1:].ravel(), q[1:, 1:].ravel(), q[1:, :-1].ravel()
        fc = np.concatenate([np.stack([a, b, d], 1), np.stack([a, d, e], 1)])
        self.add(v.reshape(-1, 3), nn.reshape(-1, 3), uv.reshape(-1, 2), (fc[None] + (np.arange(n) * nv * 3)[:, None, None]).reshape(-1, 3))

    def eye_paint(self, slot, iris, pupil=0.45, rim=(0.02, 0.02, 0.02), rays=0.25, limbus=0.12, edge=0.8, seed=1):
        """slot 0..3: a 250 px disc at the left edge. iris: sRGB, pupil: radius share of the iris; edge: iris radius as a share of the disc."""
        s = 250
        y0 = slot * 256 + 3
        yy, xx = np.mgrid[0:s, 0:s] + 0.5
        dx, dy = xx / s * 2 - 1, yy / s * 2 - 1
        r, a = np.hypot(dx, dy), np.arctan2(dy, dx)
        rng = np.random.default_rng(seed)
        ph = rng.uniform(0, 6.28, 60)
        ray = sum(np.sin(a * k + ph[k]) * (0.5 + 0.5 * np.sin(r * 9 + ph[-k])) for k in range(7, 47, 3)) / 6
        q = r / edge
        c = np.asarray(iris, np.float32)[None, None] * (1 + rays * ray * smooth(pupil, pupil + 0.25, q))[..., None]
        c = c * (1 - 0.5 * smooth(1 - limbus, 1.0, q) - 0.25 * smooth(pupil + 0.18, pupil, q))[..., None]
        c = mix(c, (0.012, 0.012, 0.014), smooth(pupil + 0.03, pupil - 0.02, q))
        c = mix(c, rim, smooth(0.98, 1.06, q))
        self.rgb[y0:y0 + s, 4:4 + s] = np.clip(c, 0, 1)
        self.al[slot * 256:slot * 256 + 256, 0:258] = 1
        self.ro[slot * 256:slot * 256 + 256, 0:258] = 0.04
        self.rgb[slot * 256:slot * 256 + 256, 258:516] = np.asarray(rim, np.float32)
        self.al[slot * 256:slot * 256 + 256, 258:516] = 1
        return slot

    def skin_paint(self, slot, col, bump=0.10, rough=0.45, cells=26, seed=2):
        """Bare skin for lids and rims, right of the eye disc."""
        h, w = 250, 250
        y0, x0 = slot * 256 + 3, 262
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        P = np.stack([xx.ravel(), yy.ravel(), 0 * xx.ravel()], 1).astype(np.float64)
        n = noise(P, w / cells, seed, 3).reshape(h, w)
        self.rgb[slot * 256:slot * 256 + 256, 258:516] = np.asarray(col, np.float32)
        self.rgb[y0:y0 + h, x0:x0 + w] = np.asarray(col, np.float32) * (0.72 + 0.56 * n)[..., None]
        self.h[y0:y0 + h, x0:x0 + w] = n * bump
        self.ro[slot * 256:slot * 256 + 256, 258:516] = rough
        self.al[slot * 256:slot * 256 + 256, 258:516] = 1

    def eyeball(self, c, axis, r, slot, show=1.25, up=(0, 0, 1), nr=9, na=28):
        """A ball with its front cap towards axis; show: half angle of the cap in radians."""
        a = unit(np.asarray(axis, float))
        s = unit(np.cross(np.asarray(up, float), a))
        u = np.cross(a, s)
        th, ph = np.linspace(0, show, nr), np.linspace(0, 2 * np.pi, na, endpoint=False)
        T, H = np.meshgrid(th, ph, indexing="ij")
        d = a * np.cos(T)[..., None] + (s * np.cos(H)[..., None] + u * np.sin(H)[..., None]) * np.sin(T)[..., None]
        bulge = 1 + 0.05 * np.exp(-(T / 0.45) ** 2)[..., None]                 # the cornea
        v = np.asarray(c, float) + d * r * bulge
        k = np.sin(T) / np.sin(min(show, np.pi / 2))
        uv = np.stack([(4 + 125 * (1 + k * np.cos(H) * 0.985)) / self.W, 1 - (slot * 256 + 3 + 125 * (1 - k * np.sin(H) * 0.985)) / self.H], -1)
        self.add(v.reshape(-1, 3), d.reshape(-1, 3), uv.reshape(-1, 2), _grid(nr, na, True))

    def lids(self, c, axis, r, slot, half=(0.95, 0.80), thick=0.10, up=(0, 0, 1), tilt=0.0, corner=1.25, na=40, nb_=7, out=0.99, droop=0.0, tuck=0.5):
        """The rim of skin round an eye: an almond on the ball. half: opening half angles (up, down) in radians; corner stretches it fore and aft."""
        a = unit(np.asarray(axis, float))
        s = unit(np.cross(np.asarray(up, float), a))
        u = np.cross(a, s)
        s, u = s * np.cos(tilt) + u * np.sin(tilt), u * np.cos(tilt) - s * np.sin(tilt)
        ph = np.linspace(0, 2 * np.pi, na, endpoint=False)
        cs, sn = np.cos(ph), np.sin(ph)
        op = np.where(sn > 0, half[0] - droop * np.exp(-((cs - 0.1) / 0.6) ** 2), half[1])
        X, Y = np.sign(cs) * np.abs(cs) ** 1.0 * (half[1] + half[0]) / 2 * corner, sn * op
        rows, nrm, vv = [], [], np.linspace(0, 1, nb_)
        for q in vv:                                                           # from the inner edge, over a round rim, down to the skin
            e = 1 + q * tuck
            x, y = X * e, Y * e
            t = np.hypot(x, y)
            d = a * np.cos(t)[:, None] + (s * (np.sin(t) * x / np.maximum(t, 1e-9))[:, None] + u * (np.sin(t) * y / np.maximum(t, 1e-9))[:, None])
            hgt = out + thick * np.sin(np.pi * min(1.0, 0.15 + q * 0.95)) - 0.10 * q ** 2
            rows.append(np.asarray(c, float) + d * r * hgt)
            nrm.append(d)
        v = np.stack(rows)
        dv, du = np.gradient(v, axis=0), np.roll(v, -1, 1) - np.roll(v, 1, 1)
        n = unit(np.cross(dv, du))
        n *= np.sign((n * np.stack(nrm)).sum(-1, keepdims=True))
        U, Vv = np.meshgrid(np.abs(np.linspace(-1, 1, na)), vv)
        uv = np.stack([(262 + 250 * U) / self.W, 1 - (slot * 256 + 3 + 249 * Vv) / self.H], -1)
        self.add(v.reshape(-1, 3), n.reshape(-1, 3), uv.reshape(-1, 2), _grid(nb_, na, True))

    def write(self, base):
        gx, gy = cv2.Sobel(self.h, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(self.h, cv2.CV_32F, 0, 1, ksize=3) / 8
        n = unit(np.stack([-gx * 6, gy * 6, np.ones_like(gx)], -1))
        q = lambda a: np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)  # noqa: E731
        # colour bleeds out under the transparent part, so mips stay clean
        m = self.al > 0.25
        _, lab = cv2.distanceTransformWithLabels((~m).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        ys, xs = np.nonzero(m)
        tab = np.zeros((lab.max() + 1, 2), np.int32)
        tab[lab[ys, xs]] = np.stack([ys, xs], 1)
        rgb = self.rgb[tab[lab][..., 0], tab[lab][..., 1]]
        cv2.imwrite(base + "_BaseColor.png", q(np.dstack([rgb[..., ::-1], self.al])))
        cv2.imwrite(base + "_Normal.png", q(n * 0.5 + 0.5)[..., ::-1])
        cv2.imwrite(base + "_ORM.png", q(np.dstack([0 * self.ro, self.ro, np.ones_like(self.ro)])))

    def mesh(self):
        return [np.concatenate(a) for a in (self.v, self.n, self.uv, self.f)]


def _grid(n, m, wrap):
    q = np.arange(n * m).reshape(n, m)
    if wrap:
        q = np.concatenate([q, q[:, :1]], 1)
    a, b, c, d = q[:-1, :-1].ravel(), q[:-1, 1:].ravel(), q[1:, 1:].ravel(), q[1:, :-1].ravel()
    return np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])


def fix_winding(v, n, f):
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    w = (fn * n[f].mean(1)).sum(1) < 0
    f = f.copy()
    f[w] = f[w][:, ::-1]
    return f


def join(path, pieces, bones=(), rig=None, W=None):
    """pieces: [(v, n, uv, f, material name, texture base)] -> the npz glb.py and assemble.py read."""
    v = np.concatenate([p[0] for p in pieces])
    o = np.cumsum([0] + [len(p[0]) for p in pieces])
    mats, tex = [], []
    for p in pieces:
        if p[4] not in mats:
            mats.append(p[4]), tex.append(p[5])
    f = np.concatenate([p[3] + o[i] for i, p in enumerate(pieces)])
    m = np.concatenate([np.full(len(p[3]), mats.index(p[4])) for p in pieces])
    n, uv = np.concatenate([p[1] for p in pieces]), np.concatenate([p[2] for p in pieces])
    a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
    k = a > 1e-12
    np.savez(path, v=v.astype(np.float32), n=n.astype(np.float32), uv=uv.astype(np.float32), f=f[k], m=m[k], W=np.zeros((len(v), 0), np.float32) if W is None else W,
             meta=json.dumps(dict(mats=mats, tex=tex, bones=list(bones), rig=rig)))
    print("[join]", os.path.basename(path), int(k.sum()), "tris", v.min(0).round(3), v.max(0).round(3), flush=True)

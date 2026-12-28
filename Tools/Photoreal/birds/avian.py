"""The bird workshop: skins (lofted surfaces), feather tracts laid on them, a texture canvas the feathers are drawn into, cards for the
feathers that have a real edge, bills, eyes, feet. Pure numpy; Blender only assembles and exports (assemble.py).

Frame: metres, Z up, the bird faces +X, its left is +Y. phi runs round a skin: 0 on the back, +pi/2 on the bird's left, +-pi on the
belly. s runs along a skin from the tail end (0) to the bill end (1).
"""
import json
import os

import cv2
import numba as nb
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import map_coordinates

import plume as F

np.seterr(all="ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "birds")
TAU = 2 * np.pi


def rs(im, size, interp=cv2.INTER_AREA):
    """cv2.resize for any number of channels."""
    return np.dstack([cv2.resize(im[..., i], size, interpolation=interp) for i in range(im.shape[2])])


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def bump(p, c, r):
    """A gaussian blob of radius r (scalar or xyz) at c, both sides if c is given with y > 0 and used on |y|."""
    d = (p - np.asarray(c)) / np.asarray(r)
    return np.exp(-(d ** 2).sum(-1))


def fbm(x, y, seed=0, octaves=4, period=None):
    """Smooth value noise in 0..1, arrays in lattice units."""
    rng = np.random.default_rng(seed)
    T = rng.random((64, 64))
    o, a, tot = 0, 1.0, 0
    for k in range(octaves):
        o = o + a * map_coordinates(T, [np.asarray(y) * 2 ** k + 7.3 * k, np.asarray(x) * 2 ** k + 3.1 * k], order=1, mode="grid-wrap")
        tot += a
        a *= 0.5
    return o / tot


# ================================================================================================================ texture canvas

@nb.njit(cache=True, fastmath=True)
def _raster(rgb, alp, hgt, rou, x0, y0, x1, y1, G, uvx, uvy, off, siz, mips, opac, rise, rough, wrapy, tint):
    """Painter's order. G (n, nv, nu, 2) pixel positions; the feather image grid is uvx (nu) by uvy (nv) in 0..1 (uvy 0 = tip row)."""
    n, nv, nu = G.shape[0], G.shape[1], G.shape[2]
    Hs = y1 - y0
    for k in range(n):
        # the mip whose texels are nearest to the canvas'
        ln = 0.0
        for j in range(nv - 1):
            ln += np.sqrt((G[k, j + 1, nu // 2, 0] - G[k, j, nu // 2, 0]) ** 2 + (G[k, j + 1, nu // 2, 1] - G[k, j, nu // 2, 1]) ** 2)
        lv = 0
        while lv < off.shape[1] - 1 and siz[k, lv + 1, 0] > ln * 1.1:
            lv += 1
        o, fh, fw = off[k, lv], siz[k, lv, 0], siz[k, lv, 1]
        for wr in range(-1, 2) if wrapy else range(0, 1):
            oy = wr * Hs
            mn, mx = 1e9, -1e9
            for j in range(nv):
                for i in range(nu):
                    mn, mx = min(mn, G[k, j, i, 1] + oy), max(mx, G[k, j, i, 1] + oy)
            if mx < y0 or mn > y1:
                continue
            for j in range(nv - 1):
                for i in range(nu - 1):
                    for tri in range(2):
                        ax, ay = G[k, j, i, 0], G[k, j, i, 1] + oy
                        ua, va = uvx[i], uvy[j]
                        if tri == 0:
                            bx, by, ub, vb = G[k, j, i + 1, 0], G[k, j, i + 1, 1] + oy, uvx[i + 1], uvy[j]
                            cx, cy, uc, vc = G[k, j + 1, i + 1, 0], G[k, j + 1, i + 1, 1] + oy, uvx[i + 1], uvy[j + 1]
                        else:
                            bx, by, ub, vb = G[k, j + 1, i + 1, 0], G[k, j + 1, i + 1, 1] + oy, uvx[i + 1], uvy[j + 1]
                            cx, cy, uc, vc = G[k, j + 1, i, 0], G[k, j + 1, i, 1] + oy, uvx[i], uvy[j + 1]
                        den = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
                        if abs(den) < 1e-9:
                            continue
                        px0, px1 = max(int(np.floor(min(ax, bx, cx))), x0), min(int(np.ceil(max(ax, bx, cx))), x1 - 1)
                        py0, py1 = max(int(np.floor(min(ay, by, cy))), y0), min(int(np.ceil(max(ay, by, cy))), y1 - 1)
                        for py in range(py0, py1 + 1):
                            for px in range(px0, px1 + 1):
                                X, Y = px + 0.5, py + 0.5
                                b = ((X - ax) * (cy - ay) - (cx - ax) * (Y - ay)) / den
                                c = ((bx - ax) * (Y - ay) - (X - ax) * (by - ay)) / den
                                a = 1 - b - c
                                if a < 0 or b < 0 or c < 0 or (a == 0 and tri == 1):
                                    continue
                                u, v = a * ua + b * ub + c * uc, a * va + b * vb + c * vc
                                fx, fy = min(max(u * fw - 0.5, 0.0), fw - 1.001), min(max(v * fh - 0.5, 0.0), fh - 1.001)
                                ix, iy = int(fx), int(fy)
                                fx -= ix
                                fy -= iy
                                p = o + (iy * fw + ix) * 5
                                q = p + fw * 5
                                w00, w10, w01, w11 = (1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy
                                al = (mips[p + 3] * w00 + mips[p + 8] * w10 + mips[q + 3] * w01 + mips[q + 8] * w11) * opac[k]
                                if al < 0.004:
                                    continue
                                for ch in range(3):
                                    z = (mips[p + ch] * w00 + mips[p + 5 + ch] * w10 + mips[q + ch] * w01 + mips[q + 5 + ch] * w11) * tint[k, ch]
                                    rgb[py, px, ch] = rgb[py, px, ch] * (1 - al) + min(z, 1.0) * al
                                rl = mips[p + 4] * w00 + mips[p + 9] * w10 + mips[q + 4] * w01 + mips[q + 9] * w11
                                hgt[py, px] = hgt[py, px] * (1 - al) + (rise[k] * (1 - v) + rl) * al
                                rou[py, px] = rou[py, px] * (1 - al) + rough[k] * al
                                alp[py, px] = max(alp[py, px], al)


class Bank:
    """Feather images by name, with mips for drawing and a cell in the atlas for cards."""

    def __init__(self):
        self.im, self.idx, self.asp, self.cx, self.cell, self.rough = [], {}, [], [], {}, []
        self.flatmips = None

    def add(self, name, image, rough=0.75, cx=0.5):
        self.idx.setdefault(name, []).append(len(self.im))
        self.im.append(image)
        self.asp.append(image.shape[1] / image.shape[0])
        self.cx.append(cx)
        self.rough.append(rough)
        self.flatmips = None

    def pick(self, name, rng, n=1):
        return rng.choice(self.idx[name], n)

    def pack(self):
        if self.flatmips is None:
            data, off, siz, p = [], [], [], 0
            for im in self.im:
                o, z, m = [], [], im.copy()
                m[..., :3] *= m[..., 3:4]
                for lv in range(5):
                    q = m.copy()
                    q[..., :3] = np.where(m[..., 3:4] > 0.01, m[..., :3] / np.maximum(m[..., 3:4], 1e-3), 0)
                    o.append(p)
                    z.append(q.shape[:2])
                    data.append(q.ravel())
                    p += q.size
                    m = rs(m, (max(3, m.shape[1] // 2), max(4, m.shape[0] // 2)))
                off.append(o)
                siz.append(z)
            self.flatmips = (np.concatenate(data), np.array(off, np.int64), np.array(siz, np.int64))
        return self.flatmips


class Canvas:
    def __init__(self, size=4096):
        self.n = size
        self.rgb = np.zeros((size, size, 3), np.float32)
        self.alp = np.zeros((size, size), np.float32)
        self.hgt = np.zeros((size, size), np.float32)      # mm
        self.rou = np.full((size, size), 0.8, np.float32)
        self.nrm = np.zeros((size, size, 3), np.float32)
        self.nrm[..., 2] = 1
        self.occ = np.ones((size, size), np.float32)
        self.met = np.zeros((size, size), np.float32)
        self.trn = np.zeros((size, size), np.float32)      # light let through (wing feathers)

    def rect(self, x, y, w, h):
        assert x + w <= self.n and y + h <= self.n, (x, y, w, h)
        return (x, y, w, h)

    def splat(self, rect, G, bank, ids, opac=1.0, rise=0.35, rough=None, wrap=False, nu=3, tint=1.0):
        """Draw feathers: G (n, nv, nu, 2) in pixels, row 0 the tip."""
        data, off, siz = bank.pack()
        n = len(G)
        x, y, w, h = rect
        b = lambda a: np.broadcast_to(np.asarray(a, np.float64), (n,)).copy()  # noqa: E731
        t = np.broadcast_to(np.asarray(tint, np.float64), (n, 3)).copy()
        _raster(self.rgb, self.alp, self.hgt, self.rou, x, y, x + w, y + h, np.asarray(G, np.float64), np.linspace(0, 1, G.shape[2]), np.linspace(0, 1, G.shape[1]),
                off[ids], siz[ids], data, b(opac), b(rise), b(rough if rough is not None else np.array(bank.rough)[ids]), wrap, t)

    def finish_rect(self, rect, mu, mv, strength=1.0, ao=0.5, ao_r=10, wrap=False):
        """Normal and cavity from the height in mm. mu, mv: metres per pixel along x and y (scalars or arrays over the rect)."""
        x, y, w, h = rect
        H = self.hgt[y:y + h, x:x + w]
        P = 24
        Hp = np.pad(H, ((P, P), (P, P)), mode="edge")
        if wrap:
            Hp = np.pad(np.pad(H, ((P, P), (0, 0)), mode="wrap"), ((0, 0), (P, P)), mode="edge")
        Hs = cv2.GaussianBlur(Hp, (0, 0), 0.7)
        gx = (np.roll(Hs, -1, 1) - np.roll(Hs, 1, 1))[P:-P, P:-P] * 0.5e-3 / mu
        gy = (np.roll(Hs, -1, 0) - np.roll(Hs, 1, 0))[P:-P, P:-P] * 0.5e-3 / mv
        lim = 1.6
        gx, gy = lim * np.tanh(gx * strength / lim), lim * np.tanh(gy * strength / lim)
        self.nrm[y:y + h, x:x + w] = unit(np.stack([-gx, gy, np.ones_like(gx)], -1))     # +Y up in the picture (OpenGL)
        occ = 1.0
        for r, k in ((ao_r * 0.4, 0.5), (ao_r, 0.5)):
            occ = occ - k * ao * np.clip((cv2.GaussianBlur(Hp, (0, 0), r) - Hp)[P:-P, P:-P] / 0.25, 0, 1)
        self.occ[y:y + h, x:x + w] = np.clip(occ, 0.25, 1)

    def paste(self, x, y, im, rough, mpp, trans=0.0, strength=1.0):
        """A feather image as an atlas cell. mpp metres per pixel. Colour is bled outwards so that mips stay clean."""
        h, w = im.shape[:2]
        a = im[..., 3]
        rgb = im[..., :3].copy()
        hole = a < 0.05
        if hole.any() and not hole.all():
            _, lab = cv2.distanceTransformWithLabels(hole.astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            src = np.zeros((lab.max() + 1, 2), int)
            yy, xx = np.nonzero(~hole)
            src[lab[yy, xx]] = np.stack([yy, xx], 1)
            q = src[lab]
            rgb = np.where(hole[..., None], rgb[q[..., 0], q[..., 1]], rgb)
        self.rgb[y:y + h, x:x + w] = rgb
        self.alp[y:y + h, x:x + w] = a
        self.hgt[y:y + h, x:x + w] = im[..., 4]
        self.rou[y:y + h, x:x + w] = rough
        self.trn[y:y + h, x:x + w] = trans
        self.finish_rect((x, y, w, h), mpp, mpp, strength, ao=0.25, ao_r=6)

    def save(self, base, trans=False, albedo_max=0.82, jpg=False, size=None):
        lim = (1.055 * albedo_max ** (1 / 2.4) - 0.055)
        rgb = np.clip(self.rgb, 0.0, lim)
        r = lambda a: a if not size or size == self.n else cv2.resize(a, (size, size), interpolation=cv2.INTER_AREA)  # noqa: E731
        o8 = lambda a: (np.clip(r(a), 0, 1) * 255 + 0.5).astype(np.uint8)  # noqa: E731
        z = [cv2.IMWRITE_PNG_COMPRESSION, 7]
        cv2.imwrite(base + "_BaseColor.png", np.dstack([o8(rgb[..., ::-1]), o8(self.alp)]), z)
        n = unit(r(self.nrm))
        cv2.imwrite(base + "_Normal.png", ((n[..., ::-1] * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8), z)
        cv2.imwrite(base + "_ORM.png", np.dstack([o8(self.met), o8(self.rou), o8(self.occ)]), z)
        if trans:
            cv2.imwrite(base + "_Trans.png", o8(self.trn), z)


# ===================================================================================================================== surfaces

class Skin:
    """A surface P(s, phi) kept as a dense table, with walking on it. closed: phi wraps."""

    def __init__(self, P, rect=None, closed=True, uflip=False):
        self.P, self.closed, self.rect = P, closed, rect
        self.ns, self.nphi = P.shape[:2]
        ds = np.gradient(P, 1.0 / (self.ns - 1), axis=0)
        if closed:
            e = np.concatenate([P[:, -2:-1], P, P[:, 1:2]], 1)
            dp = (e[:, 2:] - e[:, :-2]) / 2 * (self.nphi - 1) / TAU
        else:
            dp = np.gradient(P, TAU / (self.nphi - 1), axis=1)
        self.Ps, self.Pp = ds, dp
        n = np.cross(dp, ds)
        c = P.mean(1, keepdims=True)
        if closed and ((P - c) * n).sum(-1).mean() < 0:
            n = -n
        self.N = unit(n)
        g = [cv2.GaussianBlur(self.N[..., k].astype(np.float32), (0, 0), 3, borderType=cv2.BORDER_REPLICATE) for k in range(3)]
        self.Nsoft = unit(np.stack(g, -1).astype(float))
        self.girth = np.linalg.norm(np.diff(P, axis=1), axis=-1).sum(1)
        self.arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P.mean(1), axis=0), axis=-1))])

    def _s(self, T, s, phi):
        p = (np.asarray(phi) + np.pi) / TAU
        p = p - np.floor(p) if self.closed else np.clip(p, 0, 1)
        q = np.stack([np.clip(s, 0, 1) * (self.ns - 1), p * (self.nphi - 1)])
        return np.stack([map_coordinates(T[..., k], q, order=1, mode="nearest") for k in range(T.shape[-1])], -1)

    def at(self, s, phi, h=0.0):
        p = self._s(self.P, s, phi)
        # past the ends of the table the surface runs on straight
        return p + self._s(self.N, s, phi) * np.asarray(h)[..., None]

    def normal(self, s, phi, soft=True):
        return unit(self._s(self.Nsoft if soft else self.N, s, phi))

    def step(self, s, phi, d):
        """Change of (s, phi) for a tangent vector d (metres)."""
        a, b = self._s(self.Ps, s, phi), self._s(self.Pp, s, phi)
        aa, bb, ab = (a * a).sum(-1), (b * b).sum(-1) + 1e-12, (a * b).sum(-1)
        da, db = (d * a).sum(-1), (d * b).sum(-1)
        det = np.maximum(aa * bb - ab * ab, 1e-16)
        return (da * bb - db * ab) / det, (db * aa - da * ab) / det

    def frame(self, s, phi):
        """Unit tangents: e1 towards the tail, e2 towards +phi."""
        b = unit(self._s(self.Pp, s, phi))
        a = -self._s(self.Ps, s, phi)
        a = unit(a - (a * b).sum(-1, keepdims=True) * b)
        return a, b

    def walk(self, s, phi, ang, length, width, nv=5, nu=3, bend=0.0, cx=0.5, profile=None):
        """Feather grids in (s, phi): (n, nv, nu, 2), row 0 = tip. ang from the tailward direction towards +phi."""
        n = len(s)
        s, phi, ang = np.array(s, float), np.array(phi, float), np.array(ang, float)
        length, width, bend = (np.broadcast_to(np.asarray(a, float), (n,)) for a in (length, width, bend))
        G = np.zeros((n, nv, nu, 2))
        x = np.linspace(0, 1, nu)
        sub = 3
        for j in range(nv):
            e1, e2 = self.frame(s, phi)
            c, q = np.cos(ang)[:, None], np.sin(ang)[:, None]
            f, r = e1 * c + e2 * q, e2 * c - e1 * q
            for i in range(nu):
                ds, dp = self.step(s, phi, r * ((x[i] - cx) * width)[:, None])
                G[:, nv - 1 - j, i, 0], G[:, nv - 1 - j, i, 1] = s + ds, phi + dp
            if j < nv - 1:
                for _ in range(sub):
                    e1, e2 = self.frame(s, phi)
                    f = e1 * np.cos(ang)[:, None] + e2 * np.sin(ang)[:, None]
                    ds, dp = self.step(s, phi, f * (length / (nv - 1) / sub)[:, None])
                    s, phi = s + ds, phi + dp
                    ang = ang + bend / (nv - 1) / sub
        return G

    # texture side: x along s, y along phi
    def px(self, G):
        x, y, w, h = self.rect
        return np.stack([x + G[..., 0] * w, y + (G[..., 1] + np.pi) / TAU * h], -1)

    def finish(self, canvas, **k):
        x, y, w, h = self.rect
        s = (np.arange(w) + 0.5) / w
        q = np.linspace(-np.pi, np.pi, 65)
        S, Q = np.meshgrid(s, q)
        mu = np.linalg.norm(self._s(self.Ps, S, Q), axis=-1) / w
        mv = np.linalg.norm(self._s(self.Pp, S, Q), axis=-1) * TAU / h
        mu, mv = (np.maximum(cv2.resize(a.astype(np.float32), (w, h)), 1e-6) for a in (mu, mv))
        canvas.finish_rect(self.rect, mu, mv, wrap=self.closed, **k)

    def mesh(self, mb, mat, n_s, n_phi, bone=None, s0=0.0, s1=1.0, sgrid=None, cap=True, canvas=None):
        s = np.linspace(s0, s1, n_s + 1) if sgrid is None else np.asarray(sgrid)
        q = np.linspace(-np.pi, np.pi, n_phi + 1)
        S, Q = np.meshgrid(s, q, indexing="ij")
        x, y, w, h = self.rect
        uv = np.stack([x + np.clip(S, 0, 1) * w, y + (Q + np.pi) / TAU * h], -1)
        uv[..., 0] = np.clip(uv[..., 0], x + 1.5, x + w - 1.5)
        uv[..., 1] = np.clip(uv[..., 1], y + 0.75, y + h - 0.75)
        return mb.grid(self.at(S, Q), uv, mat, self.normal(S, Q, soft=False), bone)


def body_table(stations, ns=700, nphi=257, disp=None, tension=None):
    """stations: list of (dorsal (x, z), ventral (x, z), half width, height of the widest place 0..1, roundness top, roundness belly), tail end first."""
    D = np.array([a[0] for a in stations], float)
    V = np.array([a[1] for a in stations], float)
    W = np.array([a[2:] for a in stations], float)
    mid = (D + V) / 2
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(mid, axis=0), axis=1))])
    t /= t[-1]
    from scipy.interpolate import Akima1DInterpolator
    tt = np.linspace(0, 1, 4001)
    d, v = Akima1DInterpolator(t, D, method="makima")(tt), Akima1DInterpolator(t, V, method="makima")(tt)
    w = PchipInterpolator(t, W)(tt)
    m = (d + v) / 2
    a = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(m, axis=0), axis=1))])
    a /= a[-1]
    s = np.linspace(0, 1, ns)
    k = np.stack([np.interp(s, a, z) for z in (*d.T, *v.T, *w.T)], 1)
    k = np.stack([np.convolve(np.pad(z, 12, mode="reflect", reflect_type="odd"), np.hanning(27)[1:-1] / np.hanning(27).sum(), "valid") for z in k.T], 1)
    phi = np.linspace(-np.pi, np.pi, nphi)
    c, q = np.cos(phi), np.abs(np.sin(phi))
    out = np.zeros((ns, nphi, 3))
    dx, dz, vx, vz, hw, wq, rt, rb = (z[:, None] for z in k.T)
    up = c >= 0
    ex = np.where(up, rt, rb)
    f = np.sign(c) * np.abs(c) ** (2 / ex)                 # +1 at the back, -1 at the belly
    lat = q ** (2 / ex) * np.sign(np.sin(phi))
    g = np.where(up, wq + (1 - wq) * f, wq + wq * f)       # 0 belly .. 1 back
    out[..., 0], out[..., 2] = vx + (dx - vx) * g, vz + (dz - vz) * g
    out[..., 1] = hw * lat
    S = np.broadcast_to(s[:, None], (ns, nphi))
    Q = np.broadcast_to(phi[None], (ns, nphi))
    if disp is not None:
        for f in (disp if isinstance(disp, (list, tuple)) else [disp]):
            sk = Skin(out)
            out = out + f(out, S, Q, sk)
    return out


# ========================================================================================================================= mesh

class Mesh:
    def __init__(self, size=4096):
        self.v, self.n, self.uv, self.f, self.m, self.w = [], [], [], [], [], []
        self.shape = {}                                           # part index -> (cards, rows, columns, fluff), for the LODs
        self.nv, self.size, self.tag, self.tags = 0, size, None, []

    def add(self, v, n, uv, f, mat, bone=None):
        v = np.asarray(v, np.float32).reshape(-1, 3)
        self.v.append(v)
        self.tags.append(self.tag)
        self.n.append(np.asarray(n, np.float32).reshape(-1, 3))
        self.uv.append(np.asarray(uv, np.float32).reshape(-1, 2) / self.size)
        self.f.append(np.asarray(f, np.int32) + self.nv)
        self.m.append(np.full(len(f), mat, np.int32))
        self.w.append(bone if not isinstance(bone, str) and bone is not None else [(bone, np.ones(len(v), np.float32))] if bone else [])
        self.nv += len(v)

    def grid(self, P, uv, mat, N, bone=None, flip=False):
        a, b = P.shape[:2]
        i = np.arange(a * b).reshape(a, b)
        f = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
        # face winding to agree with the given normals
        p = P.reshape(-1, 3)
        fn = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 3]] - p[f[:, 0]])
        if (fn * N.reshape(-1, 3)[f[:, 0]]).sum() < 0:
            f = f[:, ::-1]
        t = np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]])
        ar = np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1)
        self.shape[len(self.v)] = (1, a, b, False, bool(np.linalg.norm(p.reshape(a, b, 3)[:, 0] - p.reshape(a, b, 3)[:, -1], axis=1).max() < 1e-6))
        self.add(P, N, uv, t[ar > 1e-11], mat, bone)

    def cards(self, P, N, cell, mat, bone=None, half=False, fluff=False):
        """P, N (k, nv, nu, 3), row 0 the tip. cell (k, 4) pixel rects in the atlas."""
        k, nv, nu = P.shape[:3]
        x, y = np.linspace(0, 1, nu), np.linspace(0, 1, nv)
        c = np.asarray(cell, float)
        uv = np.zeros((k, nv, nu, 2))
        uv[..., 0] = c[:, 0, None, None] + 0.5 + x[None, None] * (c[:, 2, None, None] - 1)
        uv[..., 1] = c[:, 1, None, None] + 0.5 + y[None, :, None] * (c[:, 3, None, None] - 1)
        i = np.arange(k * nv * nu).reshape(k, nv, nu)
        f = np.stack([i[:, :-1, :-1], i[:, 1:, :-1], i[:, 1:, 1:], i[:, :-1, 1:]], -1).reshape(-1, 4)
        p = P.reshape(-1, 3)
        q = N.reshape(-1, 3)
        fn = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 3]] - p[f[:, 0]])
        bad = (fn * q[f[:, 0]]).sum(1) < 0
        f[bad] = f[bad][:, ::-1]
        self.shape[len(self.v)] = (k, nv, nu, fluff, False)
        self.add(P, N, uv, np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]]), mat, bone)

    def lod(self, stride, rows, cols, fluff=0.0, small=0.0):
        """A thinner copy: skins keep every stride-th line, cards get rows x cols points, only a share of the lifted contour feathers stays, parts under `small` metres go."""
        o = Mesh(self.size)
        rng = np.random.default_rng(3)
        for i, v in enumerate(self.v):
            o.tag = self.tags[i]
            sh = self.shape.get(i)
            if sh is None or (small and np.ptp(v, 0).max() < small):
                if sh is None:
                    o.add(v, self.n[i], self.uv[i] * self.size, self.f[i] - sum(len(a) for a in self.v[:i]), self.m[i][0], self.w[i])
                continue
            k, a, b, fl, closed = sh
            keep = np.arange(k)
            if fl:
                keep = np.nonzero(rng.random(k) < fluff)[0]
                if not len(keep):
                    continue
            if k == 1 and not fl and a * b > 24:
                ia = np.unique(np.r_[np.arange(0, a - 1, max(1, min(stride, (a - 1) // 3))), a - 1])
                ib = np.unique(np.r_[np.arange(0, b - 1, max(1, min(stride, (b - 1) // 4))), b - 1])
            else:
                ia = np.unique(np.linspace(0, a - 1, min(a, rows)).round().astype(int))
                ib = np.unique(np.linspace(0, b - 1, min(b, cols)).round().astype(int))
            ix = (keep[:, None, None] * a * b + ia[None, :, None] * b + ib[None, None]).ravel()
            V, N = v[ix], self.n[i][ix]
            m = np.arange(len(ix)).reshape(len(keep), len(ia), len(ib))
            f = np.stack([m[:, :-1, :-1], m[:, 1:, :-1], m[:, 1:, 1:], m[:, :-1, 1:]], -1).reshape(-1, 4)
            fn = np.cross(V[f[:, 1]] - V[f[:, 0]], V[f[:, 3]] - V[f[:, 0]])
            bad = (fn * N[f[:, 0]]).sum(1) < 0
            f[bad] = f[bad][:, ::-1]
            f = np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]])
            ar = np.linalg.norm(np.cross(V[f[:, 1]] - V[f[:, 0]], V[f[:, 2]] - V[f[:, 0]]), axis=1)
            o.shape[len(o.v)] = (len(keep), len(ia), len(ib), fl, closed)
            o.add(V, N, self.uv[i][ix] * self.size, f[ar > 1e-11], self.m[i][0], [(n, np.broadcast_to(w, (len(v),))[ix]) for n, w in self.w[i]])
        return o

    def only(self, tag, shift=(0, 0, 0)):
        """The parts with one label, moved: a wing by itself, hung at its shoulder."""
        o, k = Mesh(self.size), 0
        for i, v in enumerate(self.v):
            if self.tags[i] == tag:
                o.add(v + np.asarray(shift, np.float32), self.n[i], self.uv[i] * self.size, self.f[i] - k, self.m[i][0] if len(self.m[i]) else 0)
            k += len(v)
        return o

    def save_lods(self, out, mats, tex, extra=None, levels=((2, 4, 3, 0.35, 0.0), (4, 3, 2, 0.0, 0.004))):
        self.save(out + ".npz", mats, tex, extra)
        t = [self.tris()]
        for i, a in enumerate(levels):
            m = self.lod(*a)
            m.save(f"{out}_lod{i + 1}.npz", mats, tex, extra)
            t.append(m.tris())
        print("lods", t, flush=True)

    def tris(self):
        return sum(len(f) for f in self.f)

    def save(self, path, mats, tex, extra=None):
        names = sorted({b for w in self.w for b, _ in w})
        W = np.zeros((self.nv, len(names)), np.float32)
        o = 0
        for v, w in zip(self.v, self.w):
            for b, x in w:
                W[o:o + len(v), names.index(b)] += x
            o += len(v)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        uv = np.concatenate(self.uv)
        uv[:, 1] = 1 - uv[:, 1]
        np.savez(path, v=np.concatenate(self.v), n=unit(np.concatenate(self.n)), uv=uv, f=np.concatenate(self.f), m=np.concatenate(self.m), W=W, tag=np.concatenate([np.full(len(v), {None: 0, 'l': 1, 'r': 2}[t], np.int8) for v, t in zip(self.v, self.tags)]),
                 meta=json.dumps(dict(mats=mats, tex=tex, bones=names, **(extra or {}))))


# ======================================================================================================================= feathers

def lattice(skin, spacing, s0, s1, seed=1, lateral=0.85, jitter=0.16, keep=None):
    """Feather roots in rows, each row set between the last one's feathers. spacing(s) metres along the body. Returns s, phi, sorted tail first."""
    rng = np.random.default_rng(seed)
    S, Q = [], []
    s, k = s0, 0
    L = np.linalg.norm(skin.Ps, axis=-1).mean(1)
    while s < s1:
        d = float(spacing(s))
        n = max(5, int(round(np.interp(s, np.linspace(0, 1, skin.ns), skin.girth) / (d * lateral))))
        q = (np.arange(n) + 0.5 * (k % 2) + 0.2 * np.sin(k * 1.7)) / n * TAU - np.pi
        # equal steps in length round the section, not in angle
        row = np.interp(s, np.linspace(0, 1, skin.ns), np.arange(skin.ns))
        P = skin.P[int(row)]
        c = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        a = np.interp(((q + np.pi) / TAU % 1) * c[-1], c, np.linspace(-np.pi, np.pi, len(c)))
        lp = np.interp(s, np.linspace(0, 1, skin.ns), L)
        S.append(s + rng.normal(size=n) * jitter * d / lp)
        Q.append(a + rng.normal(size=n) * jitter * d * lateral / (c[-1] / TAU))
        s += d / lp
        k += 1
    S, Q = np.concatenate(S), np.concatenate(Q)
    if keep is not None:
        ok = keep(S, Q)
        S, Q = S[ok], Q[ok]
    o = np.argsort(S)
    return S[o], Q[o]


def card_points(skin, G, lift, root=0.0004, cup=0.12, width=None, soft=True):
    """World positions and normals of feather grids lying on a skin: root sunk in, tip lifted (metres), edges curved down."""
    n, nv, nu = G.shape[:3]
    v = np.linspace(1, 0, nv)[None, :, None]                # row 0 is the tip
    x = np.linspace(-1, 1, nu)[None, None, :]
    lift = np.broadcast_to(np.asarray(lift, float), (n,))[:, None, None]
    h = root + lift * v ** 1.3
    if width is not None:
        h = h - cup * np.broadcast_to(np.asarray(width), (n,))[:, None, None] * 0.5 * x ** 2 * 0.5
    P = skin.at(G[..., 0], G[..., 1], h)
    N = skin.normal(G[..., 0], G[..., 1], soft)
    return P, N


def blade(root, tip, up, width, nv=9, nu=3, cx=0.5, arch=0.0, sweep=0.0, camber=0.08, twist=0.0, roll=0.0, mirror=False):
    """A free feather from root to tip (k, 3); mirror for the left wing (the scans are right wings): up = its upper normal; arch lifts the middle (metres), sweep bows it sideways (fraction of
    length, + towards the leading edge = image left), camber curls the vanes down. Returns P, N (k, nv, nu, 3), row 0 the tip."""
    root, tip = np.asarray(root, float), np.asarray(tip, float)
    k = len(root)
    b = lambda a: np.broadcast_to(np.asarray(a, float), (k,))[:, None, None]  # noqa: E731
    d = tip - root
    L = np.linalg.norm(d, axis=1)
    f = unit(d)
    up = np.broadcast_to(np.asarray(up, float), (k, 3))
    up = unit(up - (up * f).sum(-1, keepdims=True) * f)
    r = np.cross(f, up) * (-1 if mirror else 1)               # image right (trailing side) when seen from above with the tip up
    v = np.linspace(1, 0, nv)[None, :, None]
    x = (np.linspace(0, 1, nu) - cx)[None, None, :]
    ang = b(roll) + b(twist) * v
    w = b(width) * x
    lat = w * np.cos(ang) - b(sweep) * L[:, None, None] * 4 * v * (1 - v) * 0.5
    z = -w * np.sin(ang) + b(arch) * 4 * v * (1 - v) * 0.5 - b(camber) * np.abs(b(width)) * (2 * x) ** 2 * 0.5
    E = lambda a: a[:, None, None, :]  # noqa: E731
    P = E(root) + E(d) * v[..., None] + E(r) * lat[..., None] + E(up) * z[..., None]
    N = unit(E(up) * np.cos(ang)[..., None] + E(r) * (np.sin(ang) + 2 * b(camber) * x * 2)[..., None])
    return P, np.broadcast_to(N, P.shape)


# ================================================================================================================ painted grids

class Paint:
    """A small skin whose texture is computed, not feathered: bills, feet, eyes. fn(P, a, b) -> rgb (sRGB), height mm, roughness,
    with a, b in 0..1 along the grid's two directions."""

    def __init__(self, mesh, canvas, mat):
        self.mesh, self.cv, self.mat, self.shift, self.xf = mesh, canvas, mat, None, None

    def grid(self, P, rect, fn, bone=None, up=1.0, normals=None, strength=1.0, wrap=False, ao=0.5):
        x, y, w, h = rect
        na, nb_ = P.shape[:2]
        ds, dp = np.gradient(P, axis=0), np.gradient(P, axis=1)
        if wrap:
            dp = np.concatenate([(P[:, 1:2] - P[:, -2:-1]) / 2, dp[:, 1:-1], (P[:, 1:2] - P[:, -2:-1]) / 2], 1)
        N = unit(np.cross(ds, dp)) * up if normals is None else normals
        bad = np.linalg.norm(N, axis=-1) < 0.5
        if bad.any():
            N = np.where(bad[..., None], unit(P - P.reshape(-1, 3).mean(0)), N)
        A, B = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
        q = np.stack([A * (na - 1), B * (nb_ - 1)])
        Pt = np.stack([map_coordinates(P[..., k], q, order=1) for k in range(3)], -1)
        rgb, hgt, rou, *more = fn(Pt, A, B)                    # and, if given, alpha and metal
        s = (slice(y, y + h), slice(x, x + w))
        self.cv.rgb[s], self.cv.alp[s] = rgb, more[0] if more else 1.0
        if len(more) > 1:
            self.cv.met[s] = more[1]
        self.cv.hgt[s], self.cv.rou[s] = hgt, rou
        mu = np.linalg.norm(ds, axis=-1) * (na - 1) / w
        mv = np.linalg.norm(dp, axis=-1) * (nb_ - 1) / h
        mu, mv = (np.maximum(cv2.resize(m.T.astype(np.float32), (w, h)), 3e-6) for m in (mu, mv))
        self.cv.finish_rect(rect, mu, mv, strength, ao=ao, wrap=wrap)
        a, b = np.meshgrid(np.linspace(0, 1, na), np.linspace(0, 1, nb_), indexing="ij")
        uv = np.stack([x + 1 + a * (w - 2), y + 1 + b * (h - 2)], -1)
        P, N = self.place(P, N)
        self.mesh.grid(P, uv, self.mat, N, bone)
        return N

    def place(self, P, N):
        if self.xf is not None:                                # (rotation, translation): a head turned with everything on it
            P, N = P @ self.xf[0].T + self.xf[1], N @ self.xf[0].T
        return (P if self.shift is None else P + self.shift), N


def tube(path, radii, up=(0, 0, 1), n=12, squash=1.0, close=True, bumps=None):
    """A tube round a polyline: P (len, n + 1, 3). radii per point; squash = height / width; angle 0 at the top."""
    path = np.asarray(path, float)
    t = unit(np.gradient(path, axis=0))
    up = np.asarray(up, float)
    r = unit(np.cross(t, np.broadcast_to(up, t.shape)))
    u = unit(np.cross(r, t))
    a = np.linspace(0, TAU, n + 1)
    rad = np.broadcast_to(np.asarray(radii, float), (len(path),))[:, None]
    k = rad * (1 if bumps is None else bumps)
    P = path[:, None] + r[:, None] * (np.sin(a)[None] * k)[..., None] + u[:, None] * (np.cos(a)[None] * k * squash)[..., None]
    return P


def spline(pts, n, k=3):
    """A smooth curve through points (m, d), n samples evenly spaced."""
    from scipy.interpolate import splprep, splev
    pts = np.asarray(pts, float)
    tck, _ = splprep(pts.T, s=0, k=min(k, len(pts) - 1))
    q = np.stack(splev(np.linspace(0, 1, 400), tck), 1)
    a = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, a[-1], n)
    return np.stack([np.interp(t, a, q[:, i]) for i in range(q.shape[1])], 1)


# =============================================================================================================== laying a whole bird

def find(skin, x, z, side=1, s_min=0.0, s_max=1.0):
    """The (s, phi) of the left (side 1) or right flank seen at (x, z) in the side view."""
    P = skin.P
    q = np.linspace(-np.pi, np.pi, skin.nphi)
    half = (q >= 0) if side > 0 else (q <= 0)
    lo, hi = int(s_min * (skin.ns - 1)), int(s_max * (skin.ns - 1)) + 1
    T = P[lo:hi][:, half]
    qq = q[half]
    x, z = np.atleast_1d(x).astype(float), np.atleast_1d(z).astype(float)
    S, Q = [], []
    for a, b in zip(x, z):
        d = (T[..., 0] - a) ** 2 + (T[..., 2] - b) ** 2
        i, j = np.unravel_index(d.argmin(), d.shape)
        S.append((i + lo) / (skin.ns - 1))
        Q.append(qq[j])
    return np.array(S), np.array(Q)


def strip(skin, a, b, width, nv=9, nu=3, cx=0.5, bow=0.0):
    """Feather grids between two points of a skin: a, b = (s, phi) arrays of root and tip. bow in metres, towards +phi."""
    s0, q0 = (np.asarray(k, float)[:, None] for k in a)
    s1, q1 = (np.asarray(k, float)[:, None] for k in b)
    v = np.linspace(1, 0, nv)[None]
    S, Q = s0 + (s1 - s0) * v, q0 + (q1 - q0) * v
    n = len(S)
    P = skin.at(S, Q)
    f = np.gradient(P, axis=1)
    N = skin.normal(S, Q)
    r = -unit(np.cross(N, f))                                 # tip is row 0, so this is the image's right
    w = np.broadcast_to(np.asarray(width, float), (n,))
    x = np.linspace(0, 1, nu) - cx
    G = np.zeros((n, nv, nu, 2))
    bw = np.broadcast_to(np.asarray(bow, float), (n,))[:, None] * 4 * v * (1 - v)
    for i in range(nu):
        ds, dq = skin.step(S, Q, r * (x[i] * w[:, None] + bw)[..., None])
        G[:, :, i, 0], G[:, :, i, 1] = S + ds, Q + dq
    return G


class Shelf:
    """Rows of cells in what is left of the canvas."""

    def __init__(self, x, y, w, h, pad=6):
        self.x0, self.y0, self.w, self.h, self.pad = x, y, w, h, pad
        self.x, self.y, self.row = x, y, 0

    def put(self, w, h):
        if self.x + w > self.x0 + self.w:
            self.x, self.y, self.row = self.x0, self.y + self.row + self.pad, 0
        if self.y + h > self.y0 + self.h:
            raise SystemExit(f"atlas full at {self.y}+{h}")
        r = (self.x, self.y, w, h)
        self.x += w + self.pad
        self.row = max(self.row, h)
        return r


def atlas(canvas, bank, shelf, sizes, metres, trans=None, skip=()):
    """Give every feather of the bank a cell. sizes, metres: name -> cell height in pixels, feather length in metres."""
    todo = sorted(((sizes(n), n) for n in bank.idx if n not in skip), reverse=True)
    for hpx, n in todo:
        for i in bank.idx[n]:
            im = bank.im[i]
            w = max(8, int(round(hpx * bank.asp[i])))
            q = im.copy()
            q[..., :3] *= q[..., 3:4]
            q = rs(q, (w, hpx), cv2.INTER_AREA if hpx < im.shape[0] else cv2.INTER_LINEAR)
            q[..., :3] = np.where(q[..., 3:4] > 0.02, q[..., :3] / np.maximum(q[..., 3:4], 1e-3), 0)
            c = shelf.put(w, hpx)
            canvas.paste(c[0], c[1], q, bank.rough[i], metres(n) / hpx, trans(n) if trans else 0.0)
            bank.cell[i] = c
    return shelf.y + shelf.row


def eye(paint, centre, axis, r, rect, iris, pupil=0.45, bone=None, limbus=0.9, rings=()):
    """A glossy eye: a cap of a sphere facing along axis. iris: sRGB."""
    axis = unit(np.asarray(axis, float))
    u = unit(np.cross([0, 0, 1.0], axis))
    v = np.cross(axis, u)
    a = np.linspace(0, 1, 13) ** 0.9 * np.radians(100)
    b = np.linspace(0, TAU, 29)
    A, B = np.meshgrid(a, b, indexing="ij")
    d = axis * np.cos(A)[..., None] + (u * np.cos(B)[..., None] + v * np.sin(B)[..., None]) * np.sin(A)[..., None]
    P = np.asarray(centre) + d * r * (1 + 0.06 * np.exp(-(A / 0.5) ** 2))[..., None]
    iris = np.asarray(iris, float)

    def fn(p, s, t):
        ra = np.sin(np.clip(s ** 0.9 * np.radians(100), 0, np.pi / 2))
        n = fbm(t * 40, ra * 3, 5)[..., None]
        c = iris * (0.75 + 0.5 * n) * (0.8 + 0.35 * smooth(pupil, limbus, ra))[..., None]
        c = c * (1 - 0.75 * smooth(limbus - 0.06, limbus + 0.05, ra))[..., None]
        c = np.where((ra < pupil)[..., None], 0.012, c * smooth(pupil - 0.01, pupil + 0.03, ra)[..., None])
        return c, np.zeros_like(ra), np.full_like(ra, 0.06)
    paint.grid(P, rect, fn, bone, normals=d, wrap=False, ao=0)


def ring(paint, centre, axis, r, rect, colour, thick=0.0009, sx=1.0, sy=1.0, tilt=0.0, bone=None, out=0.25, beads=26, fn=None):
    """Eyelid rim: a bumpy torus round an eye."""
    axis = unit(np.asarray(axis, float))
    u = unit(np.cross([0, 0, 1.0], axis))
    v = np.cross(axis, u)
    if tilt:
        u, v = u * np.cos(tilt) + v * np.sin(tilt), v * np.cos(tilt) - u * np.sin(tilt)
    t = np.linspace(0, TAU, 49)
    a = np.linspace(0, TAU, 9)
    T, Q = np.meshgrid(t, a, indexing="ij")
    e = u * (np.cos(T) * sx)[..., None] + v * (np.sin(T) * sy)[..., None]
    c = np.asarray(centre) + axis * r * out + e * r
    k = thick * (1 + 0.12 * np.sin(T * beads))
    P = c + unit(e) * (np.cos(Q) * k * 1.5)[..., None] + axis * (np.sin(Q) * k)[..., None]
    col = np.asarray(colour, float)

    def f(p, s, q):
        n = fbm(s * 60, q * 4, 3)
        return col * (0.8 + 0.4 * n)[..., None], 0.05 * np.cos(s * TAU * beads * 2) * np.cos(q * TAU * 2), np.full_like(s, 0.45)
    paint.grid(P, rect, fn or f, bone, wrap=False)


def lids(paint, centre, axis, r, rect, rim, skin, open_x=56, open_up=40, open_dn=48, tilt=0.0, reach=1.55, sink=0.25, bone=None, rimw=0.0006, seed=1, rim_share=0.2):
    """The bare eyelids: from the rim lying on the eye out and down under the feathers. open_*: half angles of the opening in degrees."""
    axis = unit(np.asarray(axis, float))
    u = unit(np.cross([0, 0, 1.0], axis))
    v = np.cross(axis, u)
    if tilt:
        u, v = u * np.cos(tilt) + v * np.sin(tilt), v * np.cos(tilt) - u * np.sin(tilt)
    T = np.linspace(0, TAU, 41)
    k = np.linspace(0, 1, 9)
    ct, st = np.cos(T), np.sin(T)
    oy = np.where(st >= 0, open_up, open_dn)
    th0 = np.radians(1 / np.sqrt((ct / open_x) ** 2 + (st / oy) ** 2))
    P = np.zeros((len(T), len(k), 3))
    for j, a in enumerate(k):
        # on the ball, then letting go of it
        th = th0 + (np.radians(98) - th0) * a
        rho, h = np.sin(np.minimum(th, np.pi / 2)) * r, np.cos(np.minimum(th, np.pi / 2)) * r
        rho = rho * (1 - a) + a * (np.sin(th0) * r * (1 - a) + reach * r * a)
        h = h * (1 - a ** 2) - a ** 2 * sink * r
        fat = 0.0004 + rimw * np.exp(-((a - 0.10) / 0.09) ** 2)
        n = axis * np.cos(th)[:, None] + (u * ct[:, None] + v * st[:, None]) * np.sin(th)[:, None]
        P[:, j] = np.asarray(centre) + axis * h[:, None] + (u * ct[:, None] + v * st[:, None]) * rho[:, None] + n * fat
    rim, skin = np.asarray(rim, float), np.asarray(skin, float)

    def fn(p, a, b):
        n1, n2 = fbm(a * 34, b * 9, seed), fbm(a * 90, b * 22, seed + 1)
        g = smooth(rim_share + 0.10, rim_share - 0.02, b + 0.06 * (n1 - 0.5))[..., None]
        c = (rim * g + skin * (1 - g)) * (0.72 + 0.42 * n1 + 0.16 * n2)[..., None]
        c = c * (0.25 + 0.75 * smooth(0.0, 0.035, b))[..., None]
        bead = np.cos(a * TAU * 46) * np.exp(-((b - 0.13) / 0.08) ** 2)
        return np.clip(c, 0, 1), 0.10 * bead + 0.22 * n2 + 0.10 * n1, 0.50 + 0.25 * n1 - 0.2 * smooth(0.06, 0.0, b)
    c0 = np.asarray(centre)
    N = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))
    N = unit(N * np.sign((N * axis).sum(-1).mean()))
    paint.grid(P, rect, fn, bone, normals=N, wrap=False, strength=0.8, ao=0.4)

"""Herring and cod, alive, dead and dried. Fish swim along +X, belly down, origin in the middle; hanging ones have their origin where they are tied.

    python3 fish.py herring | cod | cod_dried | herring_dried      -> Data/Photoreal/_cache/birds/<name>.npz + textures, LODs
Shapes and marks traced from the CC0 / CC-BY photographs of _refs/birds (herring_*, cod_*); every pixel here is computed.
"""
import os
import sys

import numpy as np

import avian as A
from avian import smooth, unit, fbm, bump, TAU
from birds import cmst

CM = 0.01
ark = np.array


def scales(u, w, ds, dw, seed=1, over=1.55):
    """Overlapping scales on the plane (u towards the head, w across), both in metres: relief 0..1, id noise 0..1, distance to the free edge."""
    p, q = u / ds, w / dw
    H, idn, ed = np.zeros_like(p), np.zeros_like(p), np.ones_like(p)
    done = np.zeros(p.shape, bool)
    j0 = np.floor(p)
    for k in range(3, -3, -1):                                 # most anterior scale first: it lies on top
        i = j0 + k
        off = 0.5 * (i % 2)
        for m in (0, 1):
            c = np.floor(q - off) + m + off
            dx, dy = (p - i) / over, (q - c) / 0.80
            r2 = np.where(dx > 0, dx * 0.8, dx) ** 2 + np.abs(dy) ** 2.2
            ins = (r2 < 1) & ~done
            r = np.sqrt(r2)
            h = np.clip(-dx, -0.3, 1)                          # rises to the free, hinder edge
            H = np.where(ins, 0.35 + 0.55 * h - 0.25 * smooth(0.90, 1.0, r), H)
            n = np.sin(i * 127.1 + c * 311.7 + seed * 17.3) * 43758.5453
            idn = np.where(ins, n - np.floor(n), idn)
            ed = np.where(ins, r, ed)
            done |= ins
    return H, idn, ed


def dots(u, w, d, seed=1, lo=0.26, hi=0.44, keep=0.9):
    """Rounded spots, d apart, each its own size and slightly irregular: 0..1."""
    p, q = u / d + 0.28 * (fbm(u / d * 0.8, w / d * 0.8, seed) - 0.5), w / d + 0.28 * (fbm(u / d * 0.8 + 9, w / d * 0.8, seed + 1) - 0.5)
    out = np.zeros_like(p)
    h = lambda i, j, k: (lambda n: n - np.floor(n))(np.sin(i * 127.1 + j * 311.7 + k * 74.7 + seed * 17.3) * 43758.5453)  # noqa: E731
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            i, j = np.floor(p) + a, np.floor(q) + b
            x, y = i + 0.5 + 0.62 * (h(i, j, 1) - 0.5), j + 0.5 + 0.62 * (h(i, j, 2) - 0.5)
            r = np.where(h(i, j, 3) < keep, lo + (hi - lo) * h(i, j, 4), 0)
            out = np.maximum(out, smooth(1.12, 0.78, np.hypot((p - x) * 0.88, q - y) / np.maximum(r, 1e-3)) * (r > 0))
    return out


def ang(P, m):
    """Arc length down from the back, metres, and the share of the flank 0 back .. 1 belly, for a body table resampled at the texels."""
    d = np.concatenate([np.zeros((P.shape[0], 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=-1), 1)], 1)
    mid = d[:, d.shape[1] // 2][:, None]
    return np.abs(d - mid), np.abs(d - mid) / np.maximum(mid, 1e-6)


def smudge(p, x, z, w):
    return np.exp(-((p[..., 0] - x) ** 2 + (p[..., 2] - z) ** 2) / w ** 2)


def line(p, pts, w):
    """1 on a side-view polyline (cm), falling off over w cm."""
    from scipy.spatial import cKDTree
    c = A.spline(ark(pts, float), 160) * CM
    d, _ = cKDTree(c).query(p[..., [0, 2]].reshape(-1, 2))
    return np.exp(-(d.reshape(p.shape[:2]) / (w * CM)) ** 2)


class Fish:
    def __init__(self, st, size=4096, nphi=193, bend=None, disp=None):
        self.C, self.mb = A.Canvas(size), A.Mesh(size)
        self.pt = A.Paint(self.mb, self.C, 0)
        self.sh = A.Shelf(0, int(size * 0.44), size, size - int(size * 0.44))
        self.size, self.bend = size, bend or (lambda P: P)
        self.flat = A.body_table(cmst(st), 420, nphi, disp=disp)

    def f(self, k):
        return max(16, int(k * self.size / 4096))

    def body(self, fn, ns, nphi, strength=1.0):
        """fn(p flat, s, down 0..1, u metres, w metres, side) -> rgb, height mm, rough, alpha, metal."""
        P = self.flat
        w, dn = ang(P, None)
        L = P[..., 0].max() - P[..., 0].min()
        from scipy.ndimage import map_coordinates as mc
        rect = (0, 0, self.size, int(self.size * 0.43))
        i = np.unique(np.round(np.interp(np.linspace(0, 1, ns), [0, 0.12, 0.72, 1], [0, 0.10, 0.62, 1]) * (len(P) - 1)).astype(int))
        # the texture is laid out on the mesh's own rows, so rows are packed towards the head
        g = P[i][:, np.round(np.linspace(0, P.shape[1] - 1, nphi)).astype(int)]

        def wrap(p, a, b):
            q = [np.interp(a * (len(i) - 1), np.arange(len(i)), i), b * (P.shape[1] - 1)]
            fp = np.stack([mc(P[..., k], q, order=1) for k in range(3)], -1)
            return fn(fp, a, mc(dn, q, order=1), fp[..., 0], mc(w, q, order=1), np.sign(b - 0.5))
        self.pt.grid(self.bend(g), rect, wrap, None, up=-1, wrap=True, strength=strength, ao=0.45)
        n = self.mb.n[-1]
        c = self.mb.v[-1] - np.repeat(self.mb.v[-1].reshape(g.shape).mean(1), g.shape[1], 0)
        if (n * c).sum() < 0:
            self.mb.n[-1] = -n
            self.mb.f[-1] = self.mb.f[-1][:, ::-1]
            self._flip(rect)

    def _flip(self, rect):
        x, y, w, h = rect
        self.C.nrm[y:y + h, x:x + w, 1] *= -1

    def fin(self, root, tip, colour, rays=24, notch=0.0, side=0, tilt=0.0, na=11, nb=6, edge=0.10, opaque=0.75, thick=0.35, size=(420, 260), cup=0.0, y=0.0, seed=1, body=None, metal=0.0, fray=0.03):
        """A fin between a root line and a tip line, both (k, 2 or 3) in cm from front to back; its rays run root to tip."""
        a = np.linspace(0, 1, na)
        R, T = A.spline(ark(root, float), na), A.spline(ark(tip, float), na)
        b = np.linspace(0, 1, nb)
        P = R[:, None] * (1 - b[None, :, None]) + T[:, None] * b[None, :, None]
        if P.shape[-1] == 2:
            P = np.stack([P[..., 0], np.full(P.shape[:2], y) + cup * np.sin(b * np.pi / 2)[None], P[..., 1]], -1)
        P[..., 1] += cup * 0.5 * np.sin(np.pi * a)[:, None] * b[None]
        col = ark(colour, float)

        def fn(p, u, v):
            q = u * rays + 0.10 * (fbm(u * 5, v * 3, seed) - 0.5)
            t = np.abs(q - np.floor(q) - 0.5) * 2                # 0 on the ray, 1 between
            split = np.abs((q * 2 - np.floor(q * 2)) - 0.5) * 2
            t = t * (1 - smooth(0.45, 0.7, v)) + split * smooth(0.45, 0.7, v)
            ray = smooth(0.62, 0.20, t)
            n = fbm(u * 9, v * 12, seed + 1)
            c = col * (0.72 + 0.40 * n)[..., None] * (0.88 + 0.16 * ray)[..., None]
            rag = fbm(u * rays * 0.7, v * 0 + 3, seed + 2)
            lim = 1 - fray * 2 * rag - edge * 0.5 * smooth(0.2, 1.0, t) * smooth(0.3, 1, rag)
            al = ((v < lim) & ((ray > 0.2) | (fbm(u * 60, v * 26, seed + 3) < opaque + 0.3 * (1 - v)))).astype(float)
            seg = np.abs((v * 34) - np.floor(v * 34) - 0.5) * 2
            return c, ray * thick * (0.85 + 0.15 * seg) * (1 - 0.6 * v), 0.42 + 0.2 * n, al, np.full_like(u, metal)
        rc = self.sh.put(self.f(size[0]), self.f(size[1]))
        for sg in ((1, -1) if side else (1,)):
            Q = P.copy()
            if side:
                Q[..., 1] *= sg
            Q = self.bend(Q * CM)
            N = unit(np.cross(np.gradient(Q, axis=0), np.gradient(Q, axis=1)))
            if side:
                N = N * np.sign((N[..., 1] * sg).sum() + 1e-9)
            self.pt.grid(Q, rc, fn, None, normals=N, strength=0.8, ao=0.2)

    def eyes(self, x, z, r, iris, y=None, pupil=0.48, axis=(0.10, 0.99, 0.10), deep=0.72, rings=None):
        from birds import eyes  # noqa: F401
        sk = A.Skin(self.flat)
        s, q = A.find(sk, x * CM, z * CM, 1, 0.6)
        yy = sk.at(s, q)[0, 1]
        rc = self.sh.put(self.f(260), self.f(260))
        for sg in (1, -1):
            ax = unit(ark([axis[0], sg * axis[1], axis[2]]))
            c = self.bend((ark([x * CM, sg * yy, z * CM]) - ax * r * CM * deep)[None, None])[0, 0]
            A.eye(self.pt, c, ax, r * CM, rc, iris, pupil=pupil, limbus=0.96)

    def save(self, name, mat, levels, size=None):
        out = os.path.join(A.CACHE, name)
        self.C.save(out, size=size)
        self.mb.save_lods(out, [mat], [out], levels=levels)


# ------------------------------------------------------------------------------------------------------------------------ herring

HER = [((-14.5, 0.45), (-14.5, -0.35), 0.04), ((-13.9, 0.75), (-13.9, -0.65), 0.11), ((-13.2, 0.95), (-13.2, -0.85), 0.24), ((-11.8, 1.08), (-11.8, -0.98), 0.40), ((-9.0, 1.62), (-9.0, -1.60), 0.80), ((-5.0, 2.40), (-5.0, -2.70), 1.28), ((-1.0, 2.86), (-1.0, -3.36), 1.55), ((3.0, 2.86), (3.0, -3.40), 1.62),
       ((6.4, 2.56), (6.4, -3.02), 1.56), ((9.0, 2.16), (9.2, -2.42), 1.42), ((11.2, 1.66), (11.8, -1.74), 1.16), ((13.0, 1.10), (13.7, -1.02), 0.80), ((14.2, 0.62), (14.9, -0.42), 0.42), ((14.75, 0.30), (15.15, -0.05), 0.12)]


def herring(name="herring", dead=False, dried=False):
    rng = np.random.default_rng(4)
    bend = None
    if dried:                                                  # smoked and dried on a stick: lean, wrinkled, a little curled, hanging by the gills
        def bend(P):
            x, y, z = P[..., 0], P[..., 1], P[..., 2]
            y = y * 0.80 + 0.55 * CM * np.sin(x / CM * 0.16 + 0.6)
            z = z * 0.86 + 0.35 * CM * np.sin(x / CM * 0.21)
            return np.stack([z, y, x - 10.4 * CM], -1)          # head up

    def wr(P, S, Q, sk):
        n = fbm(S * 46, Q * 3.0, 5) * 0.6 + fbm(S * 16, Q * 9, 6) * 0.7 - 0.62
        return sk.N * (n * 0.0011 * smooth(0.99, 0.8, S))[..., None]
    f = Fish(HER, bend=bend, disp=wr if dried else None)
    GC = [(8.9, 1.9), (8.15, 1.1), (7.75, 0.0), (7.85, -1.0), (8.5, -1.85), (9.7, -2.25)]
    blood = rng.uniform(0, 1)

    def skin(p, s, dn, u, w, side):
        x, z = p[..., 0] / CM, p[..., 2] / CM
        g = 7.72 + 0.32 * (z + 0.25) ** 2 * np.where(z > -0.25, 0.92, 1.05)       # the gill cover's hinder edge
        head = smooth(-0.04, 0.05, x - g)
        H, idn, ed = scales(u, w, 0.0050, 0.0060, 3)
        lost = smooth(0.60, 0.66, fbm(u * 90, w * 110 * 1.0 + side * 7, 8)) * (0.8 if dead or dried else 0.25)
        H = H * (1 - lost)
        bk = smooth(0.46, 0.20, dn + 0.035 * (fbm(u * 60, w * 40 + side * 3, 9) - 0.5))      # back
        mid = np.exp(-((dn - 0.40) / 0.09) ** 2)
        n1, n2 = fbm(u * 70, w * 70 + side * 11, 10), fbm(u * 500, w * 500, 11)
        plain = ark((0.775, 0.79, 0.80)) * (0.88 + 0.16 * n1)[..., None]
        silver = ark((0.795, 0.810, 0.820)) * (0.90 + 0.05 * idn * (1 - lost) + 0.14 * n1)[..., None]
        silver = silver * (1 + 0.10 * np.stack([np.sin(idn * 1.6 + u * 60 + w * 130), np.sin(idn * 1.6 + 2 + u * 45 + w * 130), np.sin(idn * 1.6 + 4 + u * 50 + w * 130)], -1) * 0.32)      # mother of pearl
        back = ark((0.050, 0.098, 0.118)) * (0.70 + 0.55 * n1 + 0.45 * idn ** 3)[..., None]
        gold = ark((0.33, 0.45, 0.45)) * (0.80 + 0.2 * idn + 0.25 * n1)[..., None]
        c = silver * (1 - bk[..., None]) + back * bk[..., None]
        c = c * (1 - 0.55 * mid[..., None]) + gold * 0.55 * mid[..., None]
        c = c * (1 - 0.13 * smooth(0.80, 1.0, ed) * (1 - lost) * (0.35 + 0.65 * bk))[..., None]                   # dark rims
        belly = smooth(0.86, 0.97, dn)
        c = c * (1 - 0.6 * belly[..., None]) + ark((0.86, 0.865, 0.86)) * 0.6 * belly[..., None]
        c = c * (1 - 0.45 * lost[..., None]) + ark((0.60, 0.62, 0.62)) * 0.45 * lost[..., None]
        # --- the head: bone plates under thin skin
        hd = plain * (1 + 0.05 * np.stack([np.sin(u * 160 + w * 90), np.sin(u * 160 + w * 90 + 2), np.sin(u * 160 + w * 90 + 4)], -1))
        hb = smooth(1.15 - 0.09 * (x - 8), 1.85 - 0.09 * (x - 8), z + 0.5 * (n1 - 0.5))
        hd = hd * (1 - hb[..., None]) + ark((0.11, 0.17, 0.19)) * (0.8 + 0.5 * n1)[..., None] * hb[..., None]
        pre = line(p, [(10.6, 1.3), (10.15, 0.2), (10.3, -0.9), (11.6, -1.35)], 0.055)                          # preopercle
        op2 = line(p, [(8.4, -1.4), (9.2, -0.85), (10.2, -0.75)], 0.045)
        jaw = line(p, [(14.80, 0.14), (14.25, -0.12), (13.7, -0.50), (13.3, -0.88)], 0.050)
        max_ = 0.45 * line(p, [(14.45, 0.32), (13.7, 0.05), (13.1, -0.35), (12.75, -0.95)], 0.050)
        stri = np.sin((z + 0.3 * x) * 24) * smooth(0.5, 0.0, np.abs(x - 9.3) - 0.6) * smooth(0.2, 0.8, z + 0.2)
        nost = smudge(p, 13.75 * CM, 0.62 * CM, 0.07 * CM)
        dk = np.clip(0.55 * pre + 0.5 * op2 + 0.9 * jaw + 0.6 * max_ + 0.9 * nost, 0, 1)
        hd = hd * (1 - 0.34 * dk[..., None]) * (0.70 + 0.34 * fbm(u * 210, w * 130 + side * 4, 17))[..., None] * (0.94 + 0.10 * n2)[..., None]
        blush = (0.55 if dead else 0.10) * np.exp(-((x - 9.4) / 1.3) ** 2) * smooth(0.45, 0.75, fbm(u * 120, w * 120, 14))
        hd = hd * (1 - blush[..., None]) + ark((0.42, 0.10, 0.08)) * blush[..., None]
        c = c * (1 - head[..., None]) + hd * head[..., None]
        slot = np.exp(-((x - g) / 0.055) ** 2) * smooth(2.4, 1.9, np.abs(z + 0.1))
        c = c * (1 - 0.42 * slot[..., None])
        h = 0.13 * H * (1 - head) + 0.35 * head - 0.30 * slot - 0.22 * (pre + jaw + max_) - 0.12 * op2 - 0.2 * nost + 0.06 * stri + 0.02 * n2 + 0.22 * fbm(u * 230, w * 150, 18) * head
        r = 0.24 + 0.16 * n1 + 0.10 * lost + 0.10 * bk
        m = np.clip(0.88 * (1 - bk) + 0.45 * bk * idn + 0.30 * mid, 0, 0.88) * (1 - 0.5 * lost) * (1 - 0.55 * belly) * (1 - 0.6 * dk * head)
        if dried:
            br = ark((0.46, 0.33, 0.17)) * (0.62 + 0.75 * n1)[..., None]
            c = c * 0.36 + br * 0.64 * (0.9 + 0.2 * idn)[..., None]
            c = c * (1 - 0.40 * smooth(0.55, 0.75, fbm(u * 40, w * 30, 21)))[..., None]
            r, m = 0.40 + 0.25 * n1, m * 0.35
            h = h + 0.35 * fbm(u * 260, w * 90, 22)
        return np.clip(c, 0.01, 0.95), h, np.clip(r, 0.1, 1), np.ones_like(u), m
    f.body(skin, 74, 41)
    fc = (0.34, 0.37, 0.36) if not dried else (0.30, 0.22, 0.12)
    f.fin([(1.2, 2.72), (-0.6, 2.72), (-2.7, 2.50)], [(-0.1, 4.75), (-1.5, 4.05), (-3.1, 3.10)], fc, rays=18, seed=3)                                    # dorsal
    f.fin([(-5.4, -2.45), (-7.4, -1.98), (-9.6, -1.36)], [(-6.6, -3.45), (-8.3, -2.62), (-10.0, -1.72)], (0.55, 0.57, 0.56) if not dried else fc, rays=17, seed=5)   # anal
    f.fin([(-1.6, 0.35, -3.14), (-2.0, 0.42, -3.10), (-2.4, 0.38, -3.02)], [(-3.6, 1.15, -3.85), (-4.0, 0.95, -3.55), (-3.9, 0.70, -3.25)], (0.62, 0.64, 0.63) if not dried else fc, rays=9, side=1, na=6, nb=4, size=(200, 160), seed=7)
    f.fin([(7.7, 0.72, -2.35), (7.5, 0.95, -2.15), (7.3, 1.08, -1.95)], [(4.9, 2.15, -3.05), (4.4, 1.75, -2.65), (4.9, 1.45, -2.25)], (0.50, 0.53, 0.52) if not dried else fc, rays=16, side=1, na=7, nb=5, size=(260, 200), seed=9)
    tc = (0.30, 0.30, 0.24) if not dried else (0.24, 0.17, 0.10)
    f.fin([(-12.6, 0.98), (-13.3, 0.60), (-13.5, 0.05)], [(-17.3, 4.15), (-15.9, 1.95), (-14.75, 0.10)], tc, rays=16, seed=11, na=11, nb=8, size=(420, 320), fray=0.02)
    f.fin([(-12.6, -0.90), (-13.3, -0.50), (-13.5, 0.05)], [(-17.0, -4.45), (-15.8, -1.95), (-14.75, 0.10)], tc, rays=16, seed=12, na=11, nb=8, size=(420, 320), fray=0.02)
    f.eyes(12.15, 0.42, 0.78, (0.80, 0.80, 0.74) if not dried else (0.30, 0.26, 0.20), pupil=0.47)
    if dried:
        string(f, 0.0, 0.0)
    f.save(name, "herring_skin", ((2, 5, 5, 0, 0), (3, 3, 4, 0, 0)))


def string(f, x, z, r=0.0011, turns=2.0, rad=0.011):
    """A loop of twine at the origin."""
    t = np.linspace(0, TAU * turns, 46)
    P = np.stack([np.cos(t) * rad, np.sin(t) * rad * 0.8, (t / t[-1] - 0.5) * 0.006], 1)
    P = np.concatenate([P, P[-1] + np.stack([np.linspace(0, -rad, 8)[1:], np.zeros(7), np.linspace(0, 0.055, 8)[1:]], 1)])
    rc = f.sh.put(f.f(700), f.f(60))
    Q = A.tube(P, np.full(len(P), r), n=6)

    def fn(p, a, b):
        tw = np.sin((a * 160 + b * 2) * TAU / 2)
        return ark((0.44, 0.37, 0.26)) * (0.72 + 0.25 * tw + 0.2 * fbm(a * 200, b * 5, 3))[..., None], 0.25 * tw, np.full_like(a, 0.9)
    f.pt.grid(Q, rc, fn, None, up=-1, wrap=True)


# ---------------------------------------------------------------------------------------------------------------------------- cod

COD = [((-35.4, 1.0), (-35.4, -0.9), 0.10), ((-34.4, 1.7), (-34.4, -1.5), 0.34), ((-33.0, 2.1), (-33.0, -1.9), 0.75), ((-29.0, 2.3), (-29.0, -2.2), 1.25), ((-23.0, 3.3), (-23.0, -3.3), 2.2), ((-14.0, 5.6), (-14.0, -5.8), 3.9), ((-4.0, 7.7), (-4.0, -8.9), 5.6), ((6.0, 8.6), (6.0, -10.0), 6.5), ((14.0, 8.4), (14.0, -9.2), 6.7),
       ((20.0, 7.4), (20.5, -7.9), 6.5), ((26.0, 5.6), (26.8, -6.2), 5.6), ((31.0, 3.6), (31.6, -4.5), 4.4), ((34.6, 1.8), (34.6, -3.2), 3.1), ((36.8, 0.3), (36.2, -2.2), 1.7), ((37.6, -0.6), (37.0, -1.7), 0.5)]


def cod(name="cod", dried=False):
    st = COD
    bend = disp = None
    if dried:                                                  # torrfisk: headless, gutted, hung by the tail till hard as wood
        st = [((-35.4, 0.8), (-35.4, -0.7), 0.10), ((-34.4, 1.2), (-34.4, -1.1), 0.30), ((-33.0, 1.5), (-33.0, -1.4), 0.6), ((-29.0, 1.6), (-29.0, -1.5), 0.85), ((-23.0, 2.1), (-23.0, -1.9), 1.25), ((-14.0, 3.4), (-14.0, -2.9), 1.9), ((-4.0, 4.6), (-4.0, -4.6), 2.5), ((6.0, 5.0), (6.0, -5.6), 2.9), ((13.0, 5.0), (12.0, -5.4), 3.1),
              ((17.5, 4.6), (15.5, -4.6), 2.8), ((19.3, 3.2), (17.6, -3.0), 1.6)]

        def disp(P, S, Q, sk):
            aq = np.abs(Q)
            n = 1.1 * (fbm(S * 12, Q * 1.6, 31) - 0.5) + 0.8 * (fbm(S * 5, Q * 7, 32) - 0.5) + 0.35 * (fbm(S * 60, Q * 3, 33) - 0.5)
            gut = -2.2 * np.exp(-((aq - np.pi) / 0.30) ** 2) * smooth(0.30, 0.50, S) + 0.55 * np.exp(-((aq - 2.55) / 0.16) ** 2) * smooth(0.3, 0.5, S)
            rib = -0.10 * np.cos((S * 58)) * smooth(2.4, 1.6, aq) * smooth(0.25, 0.45, S)
            return sk.N * ((n * 0.9 + gut + rib) * 0.0085 * smooth(0.0, 0.15, S))[..., None]

        def bend(P):
            x, y, z = P[..., 0], P[..., 1], P[..., 2]
            y = y + 1.4 * CM * np.sin((x / CM + 30) * 0.075)
            z = z + 1.2 * CM * np.sin((x / CM + 30) * 0.05)
            t = 0.35 * np.sin((x / CM + 30) * 0.045)
            y, z = y * np.cos(t) - z * np.sin(t), y * np.sin(t) + z * np.cos(t)
            return np.stack([z, y, -(x + 30.5 * CM)], -1)       # tail up
    f = Fish(st, bend=bend, disp=disp)

    def skin(p, s, dn, u, w, side):
        x, z = p[..., 0] / CM, p[..., 2] / CM
        n1, n2, n3 = fbm(u * 16, w * 22 + side * 5, 41), fbm(u * 55, w * 60 + side * 9, 42), fbm(u * 480, w * 480, 43)
        H, idn, ed = scales(u, w, 0.0027, 0.0030, 5)
        back = smooth(0.62, 0.34, dn + 0.16 * (n1 - 0.5))
        ol = ark((0.470, 0.415, 0.265)) * (0.66 + 0.55 * n1) [..., None]
        sp = np.clip(dots(u, w + 0.37 * (side > 0), 0.0058, 44, lo=0.20, hi=0.60, keep=0.90) * (0.15 + 1.0 * n2), 0, 1) * 0.80
        ol = ol * (1 - sp[..., None]) + ark((0.270, 0.195, 0.085)) * (0.8 + 0.4 * n2)[..., None] * sp[..., None]
        ol = ol * (1 - 0.45 * smooth(0.16, 0.0, dn))[..., None]
        pale = ark((0.780, 0.755, 0.690)) * (0.90 + 0.16 * n2)[..., None]
        fl = smooth(0.80, 0.52, dn)[..., None] * 0.80 * sp[..., None]
        pale = pale * (1 - fl) + ark((0.42, 0.32, 0.17)) * fl
        c = pale * (1 - back[..., None]) + ol * back[..., None]
        # the white lateral line, arched over the pectoral fin
        ll = np.interp(x, [-33, -12, -6, 4, 14, 22, 26], [0.1, 0.4, 1.2, 3.2, 3.7, 3.4, 3.0])
        lat = np.exp(-((z - ll) / (0.17 if not dried else 0.12)) ** 2) * smooth(26, 22, x)
        c = c * (1 - 0.6 * lat[..., None]) + ark((0.78, 0.74, 0.62)) * 0.6 * lat[..., None]
        if not dried:
            stub = smooth(-27.5, -31.5, x)[..., None]
            c = c * (1 - stub) + ark((0.36, 0.305, 0.20)) * (0.75 + 0.5 * n2)[..., None] * stub
        g = 17.8 + 0.075 * (z + 0.6) ** 2
        head = smooth(-0.15, 0.2, x - g) * (not dried)
        slot = np.exp(-((x - g) / 0.20) ** 2) * smooth(7.2, 5.5, np.abs(z + 0.4)) * (not dried)
        jaw = line(p, [(36.9, -1.70), (34.4, -1.85), (32.4, -2.15), (31.0, -2.75)], 0.11) * (not dried)
        mx = 0.5 * line(p, [(36.2, -1.0), (33.6, -1.05), (31.4, -1.5), (30.4, -2.6)], 0.12) * (not dried)
        pre = line(p, [(25.6, 3.4), (24.0, 0.6), (24.3, -2.6), (27.0, -4.6)], 0.18) * (not dried)
        nos = (smudge(p, 34.0 * CM, 1.05 * CM, 0.22 * CM) + smudge(p, 33.3 * CM, 1.30 * CM, 0.20 * CM)) * (not dried)
        dk = np.clip(0.85 * jaw + 0.35 * mx + 0.30 * pre + 0.9 * np.clip(nos, 0, 1) + 0.8 * slot, 0, 1)
        c = c * (1 - 0.42 * dk[..., None])
        lip = np.exp(-((z - np.interp(x, [29, 33, 37], [-2.2, -1.35, -1.05])) / 0.35) ** 2) * smooth(29, 31, x) * (not dried)
        c = c * (1 - 0.30 * lip[..., None]) + ark((0.70, 0.60, 0.52)) * 0.30 * lip[..., None]
        h = 0.05 * H * (1 - head) + 0.30 * head + 0.10 * lat - 0.5 * slot - 0.5 * jaw - 0.3 * mx - 0.2 * pre - 0.5 * np.clip(nos, 0, 1) + 0.05 * n3 + 0.10 * n2
        r = 0.30 + 0.16 * n1 + 0.08 * n3
        m = np.zeros_like(u)
        if dried:
            aq = dn
            tan = ark((0.565, 0.460, 0.300)) * (0.66 + 0.62 * n1)[..., None] * (0.86 + 0.26 * n2)[..., None]
            c = tan * 0.70 + c * 0.42 * ark((1.02, 0.92, 0.72))
            yel = smooth(0.55, 0.72, fbm(u * 22, w * 18, 46))[..., None]
            c = c * (1 - 0.35 * yel) + ark((0.62, 0.46, 0.20)) * 0.35 * yel
            cut = smooth(16.6, 18.2, x + 0.6 * (n2 - 0.5))        # the cut where the head was: dark dry flesh and the backbone
            fles = ark((0.36, 0.235, 0.135)) * (0.6 + 0.8 * n2)[..., None]
            gut = smooth(0.87, 0.94, aq) * smooth(-9, -5, x)
            c = c * (1 - np.maximum(cut, gut)[..., None]) + fles * np.maximum(cut, gut)[..., None]
            cr = np.abs(fbm(u * 40, w * 150 + side * 3, 47) - 0.5) * 2
            crk = smooth(0.06, 0.0, cr) * smooth(0.45, 0.65, n1)
            c = c * (1 - 0.35 * crk[..., None])
            h = h * 0.6 + 0.9 * fbm(u * 60, w * 160, 48) + 0.35 * fbm(u * 240, w * 420, 49) - 0.4 * crk
            r = 0.58 + 0.25 * n1
        else:
            r = r - 0.06
        return np.clip(c, 0.01, 0.95), h, np.clip(r, 0.1, 1), np.ones_like(u), m
    f.body(skin, 74 if not dried else 60, 41, strength=0.9)
    if not dried:
        d, a = (0.40, 0.335, 0.215), (0.56, 0.49, 0.375)
        f.fin([(17.5, 7.8), (13.0, 8.6), (7.5, 8.55)], [(10.6, 12.6), (7.4, 11.4), (3.8, 9.3)], d, rays=14, seed=51, size=(460, 300))
        f.fin([(5.6, 8.5), (-1.5, 8.0), (-9.0, 6.6)], [(-0.6, 11.4), (-6.2, 10.0), (-11.8, 7.5)], d, rays=19, seed=52, size=(560, 280))
        f.fin([(-11.0, 6.2), (-17.0, 4.8), (-23.5, 3.2)], [(-15.4, 8.6), (-20.2, 6.9), (-26.0, 4.2)], d, rays=18, seed=53, size=(500, 260))
        f.fin([(0.5, -9.6), (-5.5, -8.5), (-12.0, -6.6)], [(-4.6, -12.0), (-9.4, -10.4), (-14.4, -7.5)], a, rays=20, seed=54, size=(520, 260))
        f.fin([(-13.2, -6.1), (-18.0, -4.7), (-23.5, -3.2)], [(-16.0, -9.0), (-20.4, -6.9), (-25.4, -4.2)], a, rays=17, seed=55, size=(460, 240))
        f.fin([(16.2, 6.45, 0.6), (15.8, 6.55, -0.7), (15.6, 6.5, -2.0)], [(8.6, 9.0, 1.3), (6.4, 9.6, 0.4), (6.0, 9.3, -1.4), (7.4, 8.8, -3.2), (10.2, 7.8, -3.8)], (0.47, 0.40, 0.27), rays=17, side=1, na=9, nb=7, size=(380, 300), seed=56, cup=0.3)
        f.fin([(19.5, 3.2, -8.1), (18.6, 3.7, -8.2), (17.8, 3.9, -8.2)], [(11.6, 5.6, -10.9), (13.0, 5.2, -10.2), (13.8, 4.9, -9.4)], a, rays=6, side=1, na=6, nb=5, size=(260, 180), seed=57)
        f.eyes(28.7, 2.25, 1.55, (0.66, 0.60, 0.44), pupil=0.50, axis=(0.12, 0.96, 0.25))
        rc = f.sh.put(f.f(120), f.f(40))                         # the barbel
        t = np.linspace(0, 1, 9)
        B_ = np.stack([34.4 - 1.2 * t ** 2, 0 * t, -3.3 - 3.0 * t], 1) * CM
        f.pt.grid(f.bend(A.tube(B_, 0.0017 * (1 - 0.85 * t), n=7)), rc, lambda p, u, v: (ark((0.62, 0.54, 0.42)) * (0.8 + 0.4 * fbm(u * 9, v * 5, 1))[..., None], 0 * u, 0.4 + 0 * u), None, up=-1, wrap=True)
    tc = (0.335, 0.285, 0.190) if not dried else (0.40, 0.30, 0.165)
    k = 0.62 if dried else 1.0                                 # shut like a closed fan when dry
    f.fin([(-31.5, 2.2), (-33.4, 1.4), (-34.0, 0.0), (-33.4, -1.3), (-31.5, -2.1)], [(-41.0, 5.6 * k), (-41.6, 2.9 * k), (-41.3, 0.0), (-41.6, -2.9 * k), (-41.0, -5.6 * k)], tc, rays=30, seed=58, na=17, nb=7, size=(560, 380), fray=0.03 if not dried else 0.10)
    if dried:
        for q in ([(5.6, 4.6), (-1.5, 4.4), (-9.0, 3.4)], [(3.0, 6.4), (-3.5, 5.6), (-10.2, 3.9)]), ([(-11.0, 3.4), (-17.0, 2.6), (-23.5, 1.9)], [(-13.4, 4.9), (-18.5, 3.7), (-25.0, 2.5)]), ([(-13.2, -3.0), (-18.0, -2.4), (-23.5, -1.7)], [(-15.0, -4.3), (-19.6, -3.4), (-24.8, -2.3)]):
            f.fin(*q, (0.42, 0.31, 0.17), rays=17, seed=int(60 + q[0][0][0]), size=(420, 180), fray=0.14, nb=4)
        string(f, 0, 0, r=0.0016, rad=0.0155)
    f.save(name, "cod_skin" if not dried else "stockfish", ((2, 6, 5, 0, 0), (3, 3, 4, 0, 0)))


if __name__ == "__main__":
    what = sys.argv[1]
    dict(herring=herring, herring_dead=lambda: herring("herring_dead", dead=True), herring_dried=lambda: herring("herring_dried", dead=True, dried=True), cod=cod, cod_dried=lambda: cod("cod_dried", True))[what]()

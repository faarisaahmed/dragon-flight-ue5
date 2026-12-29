"""Heads and necks from public-domain (CC0) profile photographs: the outline in the picture is the shape, the picture itself is the plumage and the bill.

A head is a row of stations from the bill's tip back over the skull and down the neck; each has its upper and lower outline point in the picture and a half width in cm.
The first `rigid` stations keep the shape of the photograph; the rest of the neck is bent so that it ends in the ring where the scanned body was cut.
Every point of the loft remembers its place in the photograph (Scan.Q = 100 + x / 1000, side, y / 1000), which paint() looks up again."""
import os

import cv2
import numpy as np
from scipy.interpolate import Akima1DInterpolator, PchipInterpolator
from scipy.spatial import cKDTree

from scanbake import fix_winding, lin, lum, mix, smooth, unit
from scanlib import ROOT

REF = os.path.join(ROOT, "Data", "Photoreal", "_refs", "birds")
CM = 0.01


class Head:
    def __init__(self, photo, flip, crop, pxcm, st, eye, base, rigid, patch=(), stems=(), relief=(), level=False, hull=None, yaw=None, void=(), nogreen=False, bill=None, eyefill=None, tilt=0.0, url=""):
        """crop: (x0, y0, k) of the traced picture: full = x0 + X / k. pxcm: traced pixels per cm. st: [(top, bottom, half width)]. eye: traced (x, y). base: station where the bill leaves the feathers.
        patch: polygons, stems: (polyline, width), both filled from around them (grass in front of the bird). relief: (polygon, height cm, softness cm), the folded wing standing off the body.
        level: the picture's horizon is the world's (whole birds); else the bill gives the frame. hull: (from station, exponent) a flat broad belly. yaw: (from, to station) the stretch of neck that turns the head. void: polygons inside the outline that are not bird; bill: polygon of horn and bare skin."""
        self.photo, self.flip, self.crop, self.pxcm, self.eye, self.rigid, self.patch, self.url = photo, flip, crop, pxcm, np.array(eye, float), rigid, patch, url
        self.stems, self.relief, self.hull, self.yaw, self.void, self.nogreen, self.bill, self.eyefill, self.eyefill_tilt = stems, relief, hull, yaw, void, nogreen, bill, eyefill, tilt
        self.T, self.B, self.W = np.array([s[0] for s in st], float), np.array([s[1] for s in st], float), np.array([s[2] for s in st], float)
        m = (self.T + self.B) / 2
        self.O = m[base]
        a = m[0] - self.O
        a = np.array([1.0, 0.0]) if level else a / np.linalg.norm(a)
        self.R = np.array([a, [a[1], -a[0]]])                              # rows: forward, up (picture y runs down)
        self._im = None

    def frame(self, p):
        """Traced picture point -> (x forward, z up) cm."""
        return (np.asarray(p, float) - self.O) @ self.R.T / self.pxcm

    def full(self, p):
        return np.asarray(p, float) / self.crop[2] + np.array(self.crop[:2])

    def image(self):
        """The photograph, linear RGB, facing right, cut to the bird; all that is not bird is filled from the nearest plumage."""
        if self._im is None:
            im = cv2.imread(os.path.join(REF, self.photo))
            if self.flip:
                im = im[:, ::-1].copy()
            T, B, _, _ = self.fine(400)
            poly = self.full(np.concatenate([T, B[::-1]]))
            lo = np.maximum(poly.min(0) - 60, 0).astype(int)
            hi = np.minimum(poly.max(0) + 60, [im.shape[1], im.shape[0]]).astype(int)
            im = im[lo[1]:hi[1], lo[0]:hi[0]].copy()
            q = lambda a: np.round(self.full(a) - lo).astype(np.int32)  # noqa: E731
            m = np.zeros(im.shape[:2], np.uint8)
            for p in self.patch:
                cv2.fillPoly(m, [q(p)], 255)
            for p, w in self.stems:
                cv2.polylines(m, [q(p)], False, 255, max(1, int(round(w / self.crop[2]))))
            if m.any():
                im = cv2.inpaint(im, m, 5, cv2.INPAINT_TELEA)
            if self.eyefill:                                               # the photographed eye goes: a ball of glass takes its place
                m = np.zeros(im.shape[:2], np.uint8)
                a, r = q(self.eye), np.array(self.eyefill) * self.pxcm / self.crop[2]
                cv2.ellipse(m, (int(a[0]), int(a[1])), (int(r[0]), int(r[1])), self.eyefill_tilt, 0, 360, 255, -1)
                im = cv2.inpaint(im, m, 5, cv2.INPAINT_TELEA)
            z = min(1.0, 1100 / max(im.shape[:2]))                          # where the bird really ends: GrabCut between "surely in" and "surely out" of the traced outline
            sm = cv2.resize(im, None, fx=z, fy=z, interpolation=cv2.INTER_AREA)
            pg = np.zeros(sm.shape[:2], np.uint8)
            cv2.fillPoly(pg, [np.round((poly - lo) * z).astype(np.int32)], 1)
            k = max(3, int(0.22 * self.pxcm / self.crop[2] * z))
            d_in, d_out = cv2.distanceTransform(pg, cv2.DIST_L2, 5), cv2.distanceTransform(1 - pg, cv2.DIST_L2, 5)
            g = np.where(pg > 0, np.where(d_in > k, cv2.GC_FGD, cv2.GC_PR_FGD), np.where(d_out > k, cv2.GC_BGD, cv2.GC_PR_BGD)).astype(np.uint8)
            cv2.grabCut(sm, g, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
            ok = (((g == cv2.GC_FGD) | (g == cv2.GC_PR_FGD)) & (pg > 0)).astype(np.uint8)
            ok = cv2.resize(ok, (im.shape[1], im.shape[0]), interpolation=cv2.INTER_LINEAR)
            for p in self.void:
                cv2.fillPoly(ok, [q(p)], 0)
            if self.nogreen:
                f = cv2.GaussianBlur(im, (0, 0), 1.5).astype(np.int32)
                gr = ((f[..., 1] > f[..., 2] + 6) & (f[..., 1] > f[..., 0] + (10 if self.nogreen < 2 else 4))).astype(np.uint8)
                ok[cv2.dilate(gr, np.ones((5, 5), np.uint8)) > 0] = 0
            e = cv2.distanceTransform(ok, cv2.DIST_L2, 5) > max(1.5, 0.035 * self.pxcm / self.crop[2])
            _, lab = cv2.distanceTransformWithLabels((~e).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            ys, xs = np.nonzero(e)
            tab = np.zeros((lab.max() + 1, 2), np.int32)
            tab[lab[ys, xs]] = np.stack([ys, xs], 1)
            f = im[tab[lab][..., 0], tab[lab][..., 1]]
            f = np.where(e[..., None], im, cv2.GaussianBlur(f, (0, 0), 2.0))
            self.lo, self._im = lo, lin(f[..., ::-1].astype(np.float32) / 255)
        return self._im

    def fine(self, n=460):
        u = np.arange(len(self.W), dtype=float)
        U = np.linspace(0, len(u) - 1, 6000)
        T, B = Akima1DInterpolator(u, self.T, method="makima")(U), Akima1DInterpolator(u, self.B, method="makima")(U)
        w = PchipInterpolator(u, self.W)(U)
        d = np.maximum(np.linalg.norm(np.diff(T, axis=0), axis=1), np.linalg.norm(np.diff(B, axis=0), axis=1)) + 1e-6
        a = np.concatenate([[0], np.cumsum(d)])
        s = np.linspace(0, a[-1], n)
        g = lambda q: np.interp(s, a, q)  # noqa: E731
        k = 7
        sm = lambda q: np.convolve(np.pad(q, k, mode="reflect", reflect_type="odd"), np.hanning(2 * k + 3)[1:-1] / np.hanning(2 * k + 3).sum(), "valid")  # noqa: E731
        return np.stack([sm(g(T[:, i])) for i in (0, 1)], 1), np.stack([sm(g(B[:, i])) for i in (0, 1)], 1), np.maximum(sm(g(w)), 0.03), g(U)

    def loft(self, M, o, ring, m=180, end=1.5, flat=0.30, dent=0.10, brow=0.06, reach=1.0, waist=0.0, eye_r=0.6, shape=None, turn=0.0):
        """M: head frame to world (3x3, columns forward, left, up). o: world place (m) of the bill's root. ring: dict(c, up, fwd, h, w) in metres, fwd = the way the neck leaves the body.
        -> V (m), F, Q, rows (m, along the feathers)"""
        T, B, w, u = self.fine()
        n = len(u)
        t, b = self.frame(T), self.frame(B)
        C, D = (t + b) / 2, (t - b) / 2
        h = np.linalg.norm(D, axis=1)
        up = D / h[:, None]
        lift = lambda q: np.stack([q[:, 0], 0 * q[:, 0], q[:, 1]], 1) @ M.T  # noqa: E731
        c3, u3 = lift(C) * CM + o, unit(lift(up))
        s3 = np.repeat(M[:, 1][None], n, 0)
        h, w = h * CM, w * CM
        k = int(np.searchsorted(u, self.rigid))
        if ring is not None and k < n - 2:
            f = np.linspace(0, 1, n - k)
            p0, p1 = c3[k], ring["c"] - ring["fwd"] * end * CM
            L = np.linalg.norm(p1 - p0) * reach
            t0, t1 = unit((c3[k] - c3[k - 6])[None])[0] * L, -ring["fwd"] * L
            H = np.stack([2 * f ** 3 - 3 * f ** 2 + 1, f ** 3 - 2 * f ** 2 + f, -2 * f ** 3 + 3 * f ** 2, f ** 3 - f ** 2], 1)
            c3[k:] = H @ np.stack([p0, t0, p1, t1])
            e = smooth(0, 1, f)[:, None]
            u3[k:] = unit(u3[k] * (1 - e) + ring["up"] * e)
            s1 = np.cross(ring["up"], ring["fwd"])
            s3[k:] = unit(s3[k] * (1 - e) + s1 * e)
            h[k:], w[k:] = [(a[k] * (1 - e[:, 0]) + ring[q] * 0.985 * e[:, 0]) * (1 - waist * np.sin(np.pi * f) ** 2) for a, q in ((h, "h"), (w, "w"))]
        phi = np.linspace(0, 2 * np.pi, m, endpoint=False)
        cs, sn = np.cos(phi)[None], np.sin(phi)[None]
        si = np.repeat(sn, n, 0)
        if self.hull:
            e = 1 - (1 - self.hull[1]) * (smooth(self.hull[0], self.hull[0] + 2.5, u)[:, None] * smooth(0.35, -0.25, cs))
            si = np.sign(sn) * np.abs(sn) ** e
        V = c3[:, None] + u3[:, None] * (h[:, None] * cs)[..., None] + s3[:, None] * (w[:, None] * si)[..., None]
        # the place in the photograph: across the body half as the camera saw it, half spread evenly, so the back of the neck is not one smeared pixel
        ab = np.minimum(phi, 2 * np.pi - phi)
        g = (1 - flat) * (1 - np.cos(ab)) / 2 + flat * ab / np.pi
        px = np.linalg.norm(T - B, axis=1)
        ins = np.minimum(9.0 / np.maximum(px, 1), 0.22)[:, None]
        g = ins + (1 - 2 * ins) * g[None]
        q = self.full(T[:, None] * (1 - g[..., None]) + B[:, None] * g[..., None])
        Q = np.stack([100 + q[..., 0] / 1000, np.broadcast_to(u[:, None], g.shape), q[..., 1] / 1000], -1)
        # a hollow for the eye, the brow over it, the full cheek under it
        ep = self.full(self.eye)
        dx, dy = (q - ep)[..., 0] * self.crop[2] / self.pxcm / eye_r, (q - ep)[..., 1] * self.crop[2] / self.pxcm / eye_r
        a = np.arctan2(self.R[0][1], self.R[0][0])
        fx, fy = dx * np.cos(a) + dy * np.sin(a), -dx * np.sin(a) + dy * np.cos(a)
        nr = unit(s3[:, None] * np.sin(phi)[None, :, None] / np.maximum(w, 1e-4)[:, None, None] + u3[:, None] * np.cos(phi)[None, :, None] / np.maximum(h, 1e-4)[:, None, None])
        d = -dent * np.exp(-(fx / 1.5) ** 2 - (fy / 1.25) ** 2) - 0.7 * dent * np.exp(-((fx - 2.0) / 1.4) ** 2 - ((fy + 0.1) / 0.8) ** 2) + brow * np.exp(-((fx - 0.1) / 2.0) ** 2 - ((fy + 1.45) / 0.65) ** 2) \
            + brow * 0.8 * np.exp(-((fx + 0.6) / 2.6) ** 2 - ((fy - 2.4) / 1.3) ** 2)
        V = V + nr * (d * CM * eye_r)[..., None]
        for poly, ht, soft in self.relief:
            p = self.full(poly)
            lo = p.min(0) - 80
            m_ = np.zeros((int(np.ptp(p[:, 1])) + 160, int(np.ptp(p[:, 0])) + 160), np.uint8)
            cv2.fillPoly(m_, [np.round(p - lo).astype(np.int32)], 255)
            m_ = cv2.GaussianBlur(m_.astype(np.float32) / 255, (0, 0), max(0.6, soft * self.pxcm / self.crop[2]))
            V = V + nr * (cv2.remap(m_, (q[..., 0] - lo[0]).astype(np.float32), (q[..., 1] - lo[1]).astype(np.float32), cv2.INTER_LINEAR) * smooth(0.15, 0.55, np.abs(sn)) * ht * CM)[..., None]
        if shape:
            V = shape(self, V, q, nr, u)
        if turn:
            a, b_ = self.yaw
            k = np.searchsorted(u, b_)
            piv, th = c3[k], np.radians(turn) * smooth(b_, a, u)
            R = lambda X: np.stack([X[..., 0] * np.cos(th)[:, None] - X[..., 1] * np.sin(th)[:, None], X[..., 0] * np.sin(th)[:, None] + X[..., 1] * np.cos(th)[:, None], X[..., 2]], -1)  # noqa: E731
            V, nr = R(V - piv) + piv, R(nr)
        i = np.arange(n * m).reshape(n, m)
        j = np.roll(i, -1, 1)
        F = np.concatenate([np.stack([i[:-1], j[:-1], j[1:]], -1).reshape(-1, 3), np.stack([i[:-1], j[1:], i[1:]], -1).reshape(-1, 3), np.stack([i[0], np.roll(i[0], 1), np.full(m, i[0, 0])], 1), np.stack([i[-1], j[-1], np.full(m, i[-1, 0])], 1)])
        P = V.reshape(-1, 3)
        self.V, self.q, self.nr, self.u, self.h3 = V, q, nr, u, (M, o)
        return P, fix_winding(P, nr.reshape(-1, 3), F), Q.reshape(-1, 3), V

    def flow(self, step=22):
        """The feathers' run on the loft, as lines for scanbake.Flow (cm)."""
        return [self.V[::12, j] / CM for j in range(0, self.V.shape[1], step)]

    def find(self, p, side):
        """The loft's surface where the traced point p lies: place (cm), outward direction."""
        f = self.full(p)
        half = self.V.shape[1] // 2
        s = slice(2, half - 1) if side > 0 else slice(half + 2, None)
        d = np.linalg.norm(self.q[:, s] - f, axis=-1)
        a, b = np.unravel_index(d.argmin(), d.shape)
        Vs, V = self.V[:, s], self.V
        e = unit(np.cross(Vs[a + 2, b] - Vs[a - 2, b], Vs[a, b + 1] - Vs[a, b - 1])[None])[0]
        e = e * np.sign(e @ self.nr[:, s][a, b])
        del V
        return Vs[a, b] / CM, e

    def sample(self, Q):
        """Photograph under texels Q -> linear RGB."""
        im = self.image()
        x, y = ((Q[:, 0] % 100) * 1000 - self.lo[0]).astype(np.float32), (Q[:, 2] * 1000 - self.lo[1]).astype(np.float32)
        o = np.zeros((len(Q), 3), np.float32)
        for i in range(0, len(Q), 30000):
            o[i:i + 30000] = cv2.remap(im, x[None, i:i + 30000] - 0.5, y[None, i:i + 30000] - 0.5, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)[0]
        return np.clip(o, 0.0, 1.0)

    def inside(self, Q, poly, soft=0.02):
        """1 where the texels lie in a traced polygon, softened by soft cm."""
        p = self.full(poly)
        lo = p.min(0) - 40
        m = np.zeros((int(np.ptp(p[:, 1])) + 80, int(np.ptp(p[:, 0])) + 80), np.uint8)
        cv2.fillPoly(m, [np.round(p - lo).astype(np.int32)], 255)
        m = cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), max(0.5, soft * self.pxcm / self.crop[2]))
        x, y = ((Q[:, 0] % 100) * 1000 - lo[0]).astype(np.float32), (Q[:, 2] * 1000 - lo[1]).astype(np.float32)
        o = np.zeros(len(Q), np.float32)
        for i in range(0, len(Q), 30000):
            o[i:i + 30000] = cv2.remap(m, x[None, i:i + 30000], y[None, i:i + 30000], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)[0]
        return o

    def world(self, p, y=0.0):
        """Traced point at y cm to the left -> metres."""
        f = self.frame(np.asarray(p, float)[None])[0]
        return self.h3[0] @ np.array([f[0], y, f[1]]) * CM + self.h3[1]

    def traced(self, Q):
        """Texels -> traced picture coordinates (for masks)."""
        x, y = (Q[:, 0] % 100) * 1000, Q[:, 2] * 1000
        return (x - self.crop[0]) * self.crop[2], (y - self.crop[1]) * self.crop[2]


def ring_at(P, p, n, r, up):
    """The body where a plane cuts it. P, p metres, n: towards the head; r: only points this near p."""
    n = unit(np.asarray(n, float)[None])[0]
    q = P - p
    k = (np.abs(q @ n) < 0.004) & (np.linalg.norm(q, axis=1) < r)
    up = np.asarray(up, float) - n * (np.asarray(up, float) @ n)
    up /= np.linalg.norm(up)
    s = np.cross(up, n)
    a, b = q[k] @ up, q[k] @ s
    lo, hi, l2, h2 = *np.percentile(a, [0.5, 99.5]), *np.percentile(b, [0.5, 99.5])
    return dict(c=p + up * (lo + hi) / 2 + s * (l2 + h2) / 2, up=up, fwd=n, h=(hi - lo) / 2, w=(h2 - l2) / 2)


def join_loft(s, V, F, Q, body_like):
    """Add the loft to the scan. body_like: faces of the scan to borrow texture from (only as a fallback: the painter knows better)."""
    c = s.V[s.F].mean(1)
    _, i = cKDTree(c[body_like]).query(V[F].mean(1))
    i = body_like[i]
    s.uv, s.im = np.concatenate([s.uv, s.uv[i]]), np.concatenate([s.im, s.im[i]])
    s.F = np.concatenate([s.F, F + len(s.V)])
    s.Q = np.concatenate([s.Q, Q])
    s.V = np.concatenate([s.V, V])
    return s


def detail(b, hard, L, mm=1.2):
    """Relief out of the photograph's fine contrast, -1..1, for the texels of the loft."""
    o = np.zeros(len(b.P), np.float32)
    o[hard] = np.log(np.maximum(L, 0.004))
    lo = b.blur(o, mm)
    w = b.blur(hard.astype(np.float32), mm)
    d = np.where(hard, o - lo / np.maximum(w, 1e-3), 0)
    return np.clip(d / (2.2 * d[hard].std() + 1e-6), -1, 1).astype(np.float32)


GAN = (614.4, 384.0, 1.26953)
HEADS = {
    "gannet": Head("gannet_26.jpg", True, GAN, 39.3, [
        ((1157, 606), (1152, 610), 0.07), ((1140, 570), (1118, 598), 0.34), ((1085, 520), (1060, 583), 0.62), ((1000, 456), (965, 547), 0.90), ((920, 405), (870, 511), 1.13), ((848, 362), (775, 482), 1.36), ((800, 300), (720, 470), 1.78),
        ((745, 235), (660, 466), 2.25), ((690, 183), (610, 466), 2.62), ((620, 150), (580, 472), 2.85), ((540, 130), (560, 480), 2.98), ((450, 140), (552, 486), 3.02), ((370, 175), (552, 488), 3.04), ((290, 250), (553, 490), 3.08), ((240, 330), (556, 498), 3.12),
        ((222, 430), (570, 520), 3.25), ((230, 530), (600, 565), 3.6), ((238, 610), (640, 620), 4.0), ((246, 690), (680, 720), 4.6)], (731, 348), 5, 13, bill=[(850, 362), (1160, 606), (1150, 614), (860, 512), (770, 484), (735, 462), (690, 420), (640, 404), (560, 400), (640, 395), (690, 375), (705, 320), (735, 312), (770, 345)], eyefill=(0.60, 0.72), tilt=15, url="https://www.inaturalist.org/observations/288742328"),
    "guillemot": Head("guille_00.jpg", False, (810.0, 108.0, 2.29277), 61.0, [
        ((1187, 346), (1184, 349), 0.05), ((1140, 322), (1115, 364), 0.17), ((1060, 305), (1005, 398), 0.28), ((980, 302), (935, 409), 0.38), ((905, 290), (850, 430), 0.55), ((850, 274), (790, 455), 0.88), ((780, 238), (720, 495), 1.32), ((720, 205), (660, 540), 1.70),
        ((660, 180), (625, 572), 1.95), ((580, 175), (612, 590), 2.05), ((500, 185), (607, 600), 2.10), ((420, 215), (606, 610), 2.15), ((350, 260), (605, 625), 2.15), ((310, 310), (604, 650), 2.15), ((270, 400), (603, 690), 2.18), ((245, 490), (603, 720), 2.22),
        ((225, 590), (605, 745), 2.35), ((205, 690), (609, 772), 2.6)], (640, 318), 4, 13, bill=[(1190, 346), (1060, 300), (930, 292), (912, 330), (860, 343), (740, 390), (860, 402), (930, 412), (1000, 402)], eyefill=(0.60, 0.52), url="https://www.inaturalist.org/observations/172972324"),
    "kittiwake": Head("kitti_cc0_53.jpg", False, (489.0, 162.0, 3.22581), 83.0, [
        ((1084, 1156), (1078, 1160), 0.05), ((1060, 1105), (1015, 1140), 0.20), ((1010, 1050), (960, 1130), 0.31), ((950, 1018), (900, 1117), 0.40), ((890, 998), (835, 1108), 0.48), ((842, 982), (780, 1100), 0.60), ((815, 940), (748, 1120), 0.95),
        ((785, 893), (715, 1145), 1.32), ((750, 845), (685, 1165), 1.62), ((700, 795), (668, 1185), 1.85), ((620, 752), (662, 1200), 2.0), ((530, 742), (660, 1207), 2.1), ((430, 748), (659, 1210), 2.15), ((330, 790), (659, 1212), 2.2), ((270, 860), (660, 1216), 2.2),
        ((225, 950), (662, 1225), 2.22), ((195, 1020), (668, 1240), 2.28), ((184, 1130), (678, 1280), 2.4), ((186, 1250), (690, 1345), 2.6)], (560, 990), 5, 14, bill=[(835, 978), (960, 1020), (1090, 1160), (960, 1138), (780, 1104), (700, 1070), (850, 1035)], eyefill=(0.68, 0.45), url="https://www.inaturalist.org/observations/369323172"),
    "eider_male": Head("eider_16.jpg", False, (860.16, 273.0, 1.92308), 72.0, [
        ((1095, 152), (1090, 190), 0.35), ((1060, 122), (1052, 228), 0.75), ((1010, 113), (985, 262), 0.95), ((960, 128), (910, 305), 1.02), ((890, 140), (850, 350), 1.08), ((800, 152), (795, 420), 1.32), ((720, 155), (772, 500), 1.62), ((640, 162), (755, 560), 1.88),
        ((560, 155), (745, 610), 2.08), ((490, 143), (740, 640), 2.22), ((400, 155), (737, 660), 2.35), ((320, 205), (736, 675), 2.4), ((260, 280), (737, 690), 2.42), ((215, 380), (738, 700), 2.42), ((203, 480), (740, 712), 2.42), ((215, 560), (745, 725), 2.42),
        ((228, 610), (750, 740), 2.45), ((245, 700), (765, 765), 2.55), ((290, 800), (785, 790), 2.8)], (424, 295), 3, 10, patch=([(985, 212), (1100, 150), (1100, 184), (1040, 192)],), bill=[(1100, 145), (1010, 108), (860, 148), (700, 153), (540, 200), (560, 214), (700, 208), (840, 235), (850, 245), (770, 330), (685, 415), (720, 405), (890, 330), (1010, 258), (1100, 192)], eyefill=(0.52, 0.44), url="https://www.inaturalist.org/observations/331308544"),
    "eider_female": Head("eiderf_cc0_9.jpg", False, (409.6, 230.4, 1.22066), 80.0, [
        ((1177, 598), (1165, 612), 0.30), ((1150, 545), (1120, 592), 0.72), ((1090, 505), (1060, 588), 0.95), ((1020, 460), (970, 577), 1.05), ((940, 408), (880, 555), 1.12), ((860, 352), (800, 539), 1.28), ((800, 295), (740, 537), 1.52), ((740, 225), (680, 536), 1.76),
        ((685, 155), (630, 544), 1.96), ((630, 110), (580, 552), 2.12), ((560, 80), (550, 565), 2.26), ((480, 72), (540, 574), 2.36), ((400, 82), (536, 578), 2.40), ((320, 104), (534, 580), 2.42), ((250, 160), (534, 584), 2.42), ((200, 250), (535, 590), 2.42),
        ((160, 350), (537, 598), 2.42), ((148, 440), (540, 608), 2.45), ((155, 530), (546, 625), 2.5), ((170, 610), (560, 650), 2.6), ((190, 690), (600, 690), 2.8)], (545, 247), 4, 15, bill=[(725, 285), (830, 348), (1080, 486), (1185, 600), (1165, 616), (1060, 594), (800, 540), (930, 525), (940, 505), (880, 430), (830, 375), (740, 310)], eyefill=(0.50, 0.30), url="https://www.inaturalist.org/observations/132381513"),
    "raven": Head("raven_cc0_46.jpg", False, (573.4, 0.0, 1.02362), 54.0, [
        ((1211, 260), (1207, 264), 0.06), ((1203, 222), (1183, 238), 0.20), ((1165, 170), (1140, 250), 0.50), ((1110, 135), (1070, 262), 0.75), ((1040, 112), (1000, 270), 0.95), ((960, 98), (940, 290), 1.15), ((870, 88), (890, 320), 1.40), ((800, 84), (862, 350), 1.70),
        ((740, 78), (840, 395), 2.0), ((690, 60), (800, 450), 2.3), ((620, 48), (760, 492), 2.5), ((540, 42), (720, 525), 2.65), ((460, 60), (700, 545), 2.75), ((390, 95), (690, 560), 2.85), ((330, 150), (682, 572), 3.0), ((270, 220), (676, 585), 3.15),
        ((200, 305), (670, 598), 3.3), ((140, 400), (664, 610), 3.5), ((60, 505), (662, 622), 3.8)], (699, 142), 5, 13, bill=[(750, 80), (940, 92), (1110, 128), (1205, 215), (1214, 264), (1180, 238), (1000, 272), (960, 272), (800, 255), (800, 190)], nogreen=2, eyefill=(0.62, 0.62), url="https://www.inaturalist.org/observations/415381325"),
    "sea_eagle": Head("wte_cc0_17.jpg", False, (0.0, 0.0, 1.0), 14.0, [
        ((1177, 279), (1168, 284), 0.10), ((1181, 262), (1166, 269), 0.28), ((1181, 249), (1158, 267), 0.46), ((1176, 236), (1140, 267), 0.66), ((1165, 223), (1118, 266), 0.88), ((1148, 212), (1100, 268), 1.12), ((1130, 208), (1086, 276), 1.42),
        ((1114, 201), (1078, 290), 1.95), ((1105, 185), (1074, 302), 2.55), ((1090, 171), (1071, 311), 3.0), ((1070, 160), (1069, 319), 3.35), ((1043, 156), (1067, 328), 3.6), ((1010, 164), (1067, 336), 3.8), ((978, 178), (1068, 344), 4.0), ((950, 196), (1071, 352), 4.25),
        ((928, 217), (1075, 362), 4.55), ((911, 240), (1080, 373), 4.9), ((898, 264), (1083, 386), 5.3), ((884, 288), (1085, 400), 5.8)], (1053, 226), 6, 13, level=True, bill=[(1113, 207), (1150, 211), (1184, 245), (1180, 288), (1166, 269), (1120, 267), (1085, 263), (1060, 258), (1062, 250), (1096, 247), (1101, 232), (1106, 215)],
        void=[[(1150, 272), (1190, 266), (1190, 300), (1150, 300)]], eyefill=(1.25, 0.98), url="https://www.inaturalist.org/observations/51502078"),
    "gyr": Head("gyrf_cc0_4.jpg", True, (0.0, 0.0, 1.0), 27.0, [
        ((1232, 249), (1226, 253), 0.06), ((1238, 232), (1225, 239), 0.20), ((1241, 214), (1218, 236), 0.34), ((1238, 198), (1200, 234), 0.46), ((1229, 184), (1180, 231), 0.60), ((1218, 173), (1163, 236), 0.78), ((1205, 161), (1151, 243), 1.0),
        ((1196, 146), (1142, 250), 1.35), ((1184, 131), (1137, 257), 1.75), ((1167, 116), (1138, 263), 2.08), ((1145, 104), (1141, 269), 2.32), ((1115, 93), (1144, 275), 2.48), ((1082, 84), (1147, 282), 2.55), ((1048, 81), (1151, 290), 2.6), ((1015, 90), (1155, 298), 2.65),
        ((985, 109), (1159, 305), 2.75), ((960, 134), (1163, 313), 2.95), ((938, 152), (1167, 321), 3.3), ((915, 163), (1171, 329), 3.7), ((894, 181), (1174, 338), 4.1), ((880, 205), (1176, 348), 4.5)], (1120, 146), 5, 12, level=True,
        bill=[(1200, 158), (1221, 172), (1245, 205), (1243, 245), (1226, 258), (1217, 239), (1180, 231), (1162, 225), (1149, 208), (1180, 197), (1190, 184), (1188, 165)], eyefill=(0.84, 0.86), url="https://www.inaturalist.org/observations/16883477")}

HEADS.update({
    "kitti_stand": Head("kitti_cc0_131.jpg", True, (0.0, 491.0, 1.42993), 40.0, [
        ((1300, 379), (1297, 381), 0.05), ((1280, 336), (1262, 368), 0.22), ((1240, 310), (1215, 360), 0.36), ((1200, 295), (1160, 356), 0.48), ((1180, 285), (1140, 362), 0.64), ((1160, 248), (1122, 378), 1.15), ((1120, 205), (1112, 392), 1.65),
        ((1060, 175), (1108, 400), 2.0), ((985, 157), (1107, 405), 2.25), ((910, 178), (1107, 410), 2.38), ((860, 225), (1109, 416), 2.45), ((832, 290), (1113, 424), 2.5), ((815, 370), (1120, 436), 2.65), ((800, 440), (1136, 466), 3.05),
        ((755, 490), (1152, 520), 3.75), ((700, 532), (1160, 590), 4.6), ((640, 580), (1156, 660), 5.4), ((580, 640), (1130, 735), 5.9), ((520, 720), (1080, 815), 6.0), ((465, 805), (1000, 885), 5.8), ((410, 870), (890, 955), 5.2),
        ((340, 928), (750, 1008), 4.2), ((270, 980), (590, 1040), 3.1), ((215, 1020), (420, 1090), 2.2), ((185, 1075), (270, 1145), 1.5), ((172, 1130), (205, 1160), 1.0)], (1063, 272), 4, 99, level=True, yaw=(12, 17), hull=(17, 0.8),
        relief=[([(1090, 700), (1088, 760), (1040, 830), (960, 895), (850, 960), (700, 1005), (560, 1012), (400, 1040), (260, 1090), (225, 1060), (230, 1010), (400, 880), (600, 625), (760, 510), (900, 560), (960, 640), (1060, 660)], 0.24, 0.35)], bill=[(1182, 286), (1240, 305), (1304, 382), (1150, 360), (1108, 326), (1185, 305)], void=[[(100, 1000), (225, 1008), (292, 1030), (290, 1098), (225, 1125), (100, 1165)]], eyefill=(0.72, 0.50), tilt=8, url="https://www.inaturalist.org/observations/361237044"),
    "kitti_sit": Head("kitti_cc0_129.jpg", False, (30.7, 512.0, 1.2205), 37.0, [
        ((1436, 212), (1433, 216), 0.05), ((1405, 192), (1395, 224), 0.22), ((1360, 185), (1340, 238), 0.36), ((1305, 187), (1280, 250), 0.50), ((1290, 178), (1265, 262), 0.75), ((1255, 152), (1255, 278), 1.3), ((1200, 128), (1250, 290), 1.8),
        ((1140, 119), (1249, 296), 2.15), ((1060, 125), (1249, 300), 2.35), ((1000, 150), (1250, 304), 2.45), ((965, 190), (1254, 308), 2.5), ((945, 245), (1262, 314), 2.6), ((925, 288), (1280, 326), 3.1), ((880, 293), (1296, 362), 4.0),
        ((820, 305), (1303, 430), 5.0), ((745, 330), (1285, 515), 5.8), ((680, 365), (1232, 596), 6.2), ((610, 402), (1142, 670), 6.2), ((550, 435), (1025, 745), 6.0), ((480, 452), (880, 822), 5.5), ((400, 480), (720, 838), 4.8), ((330, 520), (540, 840), 3.9),
        ((270, 590), (390, 848), 3.0), ((200, 680), (270, 842), 2.1), ((140, 720), (170, 828), 1.3), ((90, 725), (125, 815), 0.8)], (1208, 254), 4, 99, level=True, yaw=(11, 16), hull=(15, 0.72),
        stems=[([(1097, 580), (1085, 650), (1060, 740), (1010, 900)], 15), ([(434, 508), (400, 560), (340, 640), (290, 690), (230, 770), (170, 845)], 18), ([(642, 712), (620, 676), (585, 650), (540, 625), (500, 612), (460, 607), (400, 615), (340, 650), (270, 690), (235, 702)], 17), ([(1208, 600), (1198, 700)], 24)],
        relief=[([(1140, 600), (1130, 660), (1075, 715), (950, 790), (820, 832), (600, 834), (400, 846), (210, 840), (90, 720), (260, 590), (440, 455), (620, 400), (820, 306), (900, 380), (1060, 480), (1110, 520)], 0.28, 0.30)], bill=[(1303, 183), (1400, 185), (1440, 213), (1330, 246), (1272, 254), (1313, 213)], nogreen=1, void=[[(200, 690), (240, 640), (340, 636), (330, 668), (262, 700)], [(890, 800), (960, 795), (960, 850), (880, 850)]], eyefill=(0.62, 0.50), tilt=-15, url="https://www.inaturalist.org/observations/178149320"),
    "gannet_body": Head("gannet_cc0_60.jpg", False, (204.8, 222.9, 0.892857), 20.0, [
        ((921, 330), (1096, 296), 3.6), ((918, 362), (1108, 345), 4.1), ((900, 374), (1130, 420), 5.3), ((845, 373), (1133, 490), 6.6), ((780, 361), (1118, 575), 7.8), ((710, 353), (1075, 665), 8.7), ((650, 356), (1005, 740), 9.0), ((600, 366), (930, 800), 8.8),
        ((560, 364), (830, 806), 8.2), ((520, 385), (715, 795), 7.3), ((495, 425), (610, 765), 6.2), ((478, 468), (530, 715), 5.0), ((455, 498), (470, 655), 3.7), ((415, 520), (415, 608), 2.5), ((365, 530), (362, 575), 1.5)], (0, 0), 0, 99, level=True, hull=(6, 0.8),
        void=[[(380, 392), (440, 340), (560, 340), (625, 368), (560, 437), (500, 482), (462, 522), (420, 512)], [(300, 500), (590, 560), (640, 610), (500, 590), (484, 700), (545, 775), (480, 860), (300, 860)]],
        relief=[([(1040, 592), (1000, 612), (900, 650), (800, 666), (700, 635), (600, 592), (540, 567), (466, 531), (560, 436), (630, 372), (720, 354), (880, 380), (1000, 430), (1062, 500), (1056, 560)], 0.55, 0.45)], url="https://www.inaturalist.org/observations/289306534"),
    "raven_whole": Head("raven_cc0_44.jpg", True, (0.0, 509.8, 0.732422), 26.0, [
        ((1470, 243), (1467, 246), 0.06), ((1462, 215), (1440, 238), 0.35), ((1430, 175), (1395, 224), 0.70), ((1370, 130), (1340, 222), 1.0), ((1318, 103), (1300, 237), 1.35), ((1290, 80), (1275, 252), 1.8), ((1255, 55), (1255, 270), 2.4), ((1195, 38), (1249, 280), 2.8),
        ((1130, 52), (1248, 288), 3.05), ((1075, 85), (1248, 298), 3.2), ((1035, 130), (1249, 312), 3.4), ((1000, 185), (1251, 335), 3.7), ((965, 225), (1253, 370), 4.3), ((925, 248), (1250, 420), 5.1), ((870, 258), (1225, 490), 5.9), ((800, 266), (1180, 555), 6.4),
        ((720, 278), (1120, 600), 6.6), ((640, 288), (1020, 640), 6.5), ((560, 293), (900, 655), 6.2), ((490, 300), (770, 662), 5.6), ((420, 315), (640, 622), 4.9), ((350, 332), (540, 575), 4.2), ((280, 332), (440, 512), 3.6), ((200, 330), (320, 468), 3.2),
        ((120, 333), (210, 443), 3.0), ((50, 337), (100, 410), 2.9), ((5, 345), (10, 383), 2.6)], (1265, 92), 4, 99, level=True, yaw=(9, 15), hull=(15, 0.85),
        relief=[([(1240, 400), (1225, 440), (1160, 458), (1040, 462), (970, 440), (830, 432), (710, 415), (700, 400), (560, 378), (370, 352), (340, 335), (560, 312), (690, 284), (930, 252), (1080, 246), (1180, 290)], 0.40, 0.20)], bill=[(1300, 90), (1430, 170), (1474, 245), (1340, 224), (1300, 215), (1275, 145)], nogreen=2, eyefill=(0.62, 0.62), url="https://www.inaturalist.org/observations/415381325"),
    "raven_body": Head("raven_cc0_44.jpg", True, (0.0, 509.8, 0.732422), 26.0, [
        ((1035, 130), (1249, 312), 3.4), ((1000, 185), (1251, 335), 3.7), ((965, 225), (1253, 370), 4.3), ((925, 248), (1250, 420), 5.1), ((870, 258), (1225, 490), 5.9), ((800, 266), (1180, 555), 6.4),
        ((720, 278), (1120, 600), 6.6), ((640, 288), (1020, 640), 6.5), ((560, 293), (900, 655), 6.2), ((490, 300), (770, 662), 5.6), ((420, 315), (640, 622), 4.9), ((350, 332), (540, 575), 4.2), ((280, 332), (440, 512), 3.6), ((200, 330), (320, 468), 3.2),
        ((120, 333), (210, 443), 3.0), ((50, 337), (100, 410), 2.9), ((5, 345), (10, 383), 2.6)], (0, 0), 0, 99, level=True, hull=(5, 0.85),
        relief=[([(1240, 400), (1225, 440), (1160, 458), (1040, 462), (970, 440), (830, 432), (710, 415), (700, 400), (560, 378), (370, 352), (340, 335), (560, 312), (690, 284), (930, 252), (1080, 246), (1180, 290)], 0.40, 0.20)], nogreen=2, url="https://www.inaturalist.org/observations/415381325"),
    "eider_f_whole": Head("eiderf_cc0_24.jpg", False, (0.0, 307.2, 0.732422), 25.0, [
        ((1428, 268), (1422, 280), 0.35), ((1415, 243), (1398, 276), 0.85), ((1370, 215), (1345, 268), 1.05), ((1320, 182), (1290, 262), 1.15), ((1275, 150), (1245, 262), 1.4), ((1248, 125), (1200, 268), 1.75), ((1225, 90), (1165, 275), 2.05), ((1185, 62), (1140, 283), 2.25),
        ((1110, 45), (1122, 292), 2.4), ((1045, 62), (1117, 300), 2.5), ((1000, 100), (1116, 310), 2.55), ((965, 160), (1118, 322), 2.6), ((945, 230), (1122, 342), 2.7), ((935, 310), (1128, 372), 2.9), ((928, 385), (1140, 410), 3.5), ((902, 388), (1165, 470), 5.0),
        ((850, 345), (1180, 540), 7.2), ((770, 315), (1150, 600), 8.8), ((690, 302), (1060, 640), 9.6), ((600, 300), (940, 668), 9.9), ((500, 308), (800, 672), 9.6), ((410, 320), (660, 662), 8.8), ((320, 340), (500, 640), 7.6), ((230, 360), (340, 608), 6.2),
        ((150, 376), (200, 572), 4.8), ((90, 375), (110, 530), 3.6), ((30, 365), (32, 458), 2.6), ((2, 365), (4, 432), 2.0)], (1184, 138), 4, 99, level=True, yaw=(10, 15), hull=(15, 0.55),
        relief=[([(960, 500), (900, 520), (860, 545), (730, 490), (620, 480), (560, 435), (520, 428), (430, 470), (290, 480), (230, 430), (100, 405), (230, 355), (420, 322), (600, 301), (760, 316), (850, 350), (940, 470)], 0.40, 0.25)], bill=[(1248, 150), (1340, 190), (1432, 265), (1425, 284), (1250, 264), (1318, 245), (1310, 210), (1270, 165)], eyefill=(0.60, 0.42), tilt=10, url="https://www.inaturalist.org/observations/132378541")})


if __name__ == "__main__":
    import sys
    for n in sys.argv[2:]:                                                  # the bare lofts with their photographs, to check the tracing: python3 profile.py dir name...
        from scanlib import views
        H = HEADS[n]
        V, F, Q, _ = H.loft(np.eye(3), np.zeros(3), None, m=240)
        r = np.random.default_rng(1)
        k = r.integers(0, len(F), 1_500_000)
        w = r.dirichlet((1, 1, 1), len(k))
        P, q = np.einsum("ij,ijk->ik", w, V[F[k]]), np.einsum("ij,ijk->ik", w, Q[F[k]])
        N = unit(np.cross(V[F[k, 1]] - V[F[k, 0]], V[F[k, 2]] - V[F[k, 0]]))
        C = np.clip(H.sample(q), 0, 1) ** (1 / 2.2)
        views((P, N, C), f"{sys.argv[1]}/head_{n}.jpg", shots=((0, 0), (40, 10), (90, 0), (180, 0), (0, 89), (215, 20)), size=520, shade=0.45)
        print(n, np.round(np.ptp(V, 0) * 100, 1), "cm")

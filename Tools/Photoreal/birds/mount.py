"""Standing birds, second round: the outline of a mounted specimen makes the body, its photograph makes the plumage (seen square from the side, as the camera
stood), and the folded wing lies on it as a raised shape with free wing tips over a real tail.

    python3 mount.py <name> ...        -> _cache/birds/<name>.npz + textures, for ship.py static
"""
import json
import os
import sys

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator

import avian as A
import birds as G
import fly2
import polar as P
import wingmesh as M
import wingphoto as WP
from polar import CM, TAU, smooth, unit

C = A.CACHE


class Mount:
    """rows, bill to tail: (u, v) on the back's outline, (u, v) on the belly's, half width in cm. In photograph px; ppc px per cm; ground (u, v) goes to 0, 0; face +1 when the bill points right."""

    def __init__(self, rows, ppc, ground, face, W=4096, H=2900, dense=(), wing=None, power=2.2):
        a = np.array([[*b, *c, w] for b, c, w, *_ in rows], float)
        mid = (a[:, :2] + a[:, 2:4]) / 2
        d = np.concatenate([[0], np.cumsum(np.maximum(np.hypot(*np.diff(mid, axis=0).T), 0.15 * np.hypot(*np.diff(a[:, :2], axis=0).T)))]) / ppc
        self.d, self.f, self.ppc, self.g, self.face = d, PchipInterpolator(d, a), ppc, ground, face
        q = np.linspace(0, d[-1], 4000)
        w = np.interp(q, *np.array(dense, float).T) if len(dense) else np.ones(4000)
        c = np.concatenate([[0], np.cumsum((w[1:] + w[:-1]) / 2)])
        self._s, self._x, self.W, self.H, self.power = c / c[-1], q, W, H, power
        self.lift = None
        self.wing = wing
        self.head = None

    def lend(self, sp, at, pitch, scale, blend, X):
        """The head of the flying bird of the same species on this body: one skin, the two outlines grow into one another over blend (cm from the bill tip). X: that distance -> the flying bird's x."""
        import flyspec
        S = flyspec.BIRDS[sp]
        F = P.Polar(fly2.wedge(S["profile"], S["tail"]), S["dens"], 2048, 1761, 2048, S.get("bumps", ()), S.get("power", (2.0, 2.0)))
        e, a = S["eye"], np.radians(pitch)
        R = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
        o = np.array([self.face * (at[0] - self.g[0]) / self.ppc, 0, (self.g[1] - at[1]) / self.ppc])
        c0 = np.array([e["at"][0], 0, e["at"][1]])
        put = lambda p: ((p - c0) @ R.T) * scale + o  # noqa: E731
        self.head = (F, X, blend, put)
        c, n = F.spot(*e["at"], e["r"] * e.get("deep", 0.72))
        self.head_eye = dict(e, c=put(c) * CM, n=n @ R.T, r=e["r"] * scale)


    def X(self, s):
        return np.interp(s, self._s, self._x)

    def frame(self, s, t):
        r = self.f(self.X(s))
        k = 2 / self.power
        co, si = np.cos(t), np.sin(t)
        return r, np.sign(co) * np.abs(co) ** k, np.sign(si) * np.abs(si) ** k

    def raw(self, s, t):
        r, co, si = self.frame(*np.broadcast_arrays(s, t))
        uv = (r[..., 0:2] + r[..., 2:4]) / 2 + (r[..., 0:2] - r[..., 2:4]) / 2 * co[..., None]
        p = np.stack([self.face * (uv[..., 0] - self.g[0]) / self.ppc, r[..., 4] * si, (self.g[1] - uv[..., 1]) / self.ppc], -1)
        if self.head:
            F, X, b, put = self.head
            s_, t_ = np.broadcast_arrays(np.asarray(s, float), np.asarray(t, float))
            d = self.X(s_)
            k = smooth(b[1], b[0], d).astype(float)[..., None]
            p = p * (1 - k) + put(F.at(F.s_of(np.interp(d, *X)), t_) / CM) * k
        return p, uv

    def normal(self, s, t):
        e = 2e-3
        n = unit(np.cross(self.raw(np.clip(s + e, 0, 1), t)[0] - self.raw(np.clip(s - e, 0, 1), t)[0], self.raw(s, t + 0.01)[0] - self.raw(s, t - 0.01)[0]))
        c = self.raw(s, t)[0]
        k = (n * (c - np.stack([c[..., 0], 0 * c[..., 1], self.raw(s, 0 * t + np.pi / 2)[0][..., 2]], -1))).sum(-1)
        return np.where(np.isfinite(n), n * np.where(k < 0, -1, 1)[..., None], 0)

    def at(self, s, t):
        s, t = np.broadcast_arrays(np.asarray(s, float), np.asarray(t, float))
        p, _ = self.raw(s, t)
        if self.lift is not None:
            p = p + self.normal(s, t) * self.height(s, t)[..., None]
        return p * CM

    def height(self, s, t):
        y = (t + np.pi) / TAU * self.H - 0.5
        return cv2.remap(self.lift, np.atleast_2d(s * self.W - 0.5).astype(np.float32), np.atleast_2d(y).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).reshape(np.shape(s))

    def table(self):
        s = (np.arange(self.W // 4) + 0.5) / (self.W // 4)
        t = -np.pi + (np.arange(self.H // 4) + 0.5) / (self.H // 4) * TAU
        s_, t_ = np.meshgrid(s, t)
        r, co, si = self.frame(s_, t_)
        # near the ridge the square-on picture would be pulled into streaks: halfway to an even spread round the skin
        ev = 1 - 2 * np.abs(t_) / np.pi
        k = 0.55 * smooth(0.55, 1.0, np.abs(ev))
        c2 = np.clip(co * (1 - k) + ev * k, -0.965, 0.965)
        uv = (r[..., 0:2] + r[..., 2:4]) / 2 + (r[..., 0:2] - r[..., 2:4]) / 2 * c2[..., None]
        up = lambda a: cv2.resize(a.astype(np.float32), (self.W, self.H), interpolation=cv2.INTER_LINEAR)  # noqa: E731
        self.u, self.v = up(uv[..., 0]), up(uv[..., 1])
        p = self.raw(s_, t_)[0]
        self.P = np.dstack([up(p[..., i]) for i in range(3)])
        self.x = self.X((np.arange(self.W) + 0.5) / self.W).astype(np.float32)
        self.T = np.repeat((-np.pi + (np.arange(self.H) + 0.5) / self.H * TAU)[:, None], self.W, 1).astype(np.float32)
        if self.wing:                                                        # the wing's shape, read in the photograph, stands off the flank
            poly, h, soft, sharp = self.wing["poly"], self.wing["h"], self.wing.get("soft", 60), self.wing.get("sharp", 14)
            lo = np.min(poly, 0) - 80
            sz = (np.max(poly, 0) - lo + 80).astype(int)
            q = max(1, int(self.ppc / 40))
            m = np.zeros((sz[1] // q, sz[0] // q), np.uint8)
            cv2.fillPoly(m, [np.round((np.array(poly) - lo) / q).astype(np.int32)], 1)
            d = cv2.distanceTransform(m, cv2.DIST_L2, 5) * q
            hh = h * (0.45 * smooth(0, sharp, d) + 0.55 * np.sqrt(np.clip(d / soft, 0, 1)))
            f = cv2.remap(hh.astype(np.float32), ((self.u - lo[0]) / q).astype(np.float32), ((self.v - lo[1]) / q).astype(np.float32), cv2.INTER_LINEAR, borderValue=0)
            f *= smooth(*np.radians(self.wing.get("top", (12, 40))), np.abs(self.T))              # both wings meet in the back's own line
            self.lift = cv2.GaussianBlur(f, (0, 0), self.W / 1400)
        return self

    def photo(self, im):
        return cv2.remap(im, self.u, self.v, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def lay(self, im, rows):
        """Another photograph: rows d (cm from the bill tip along the bird), (u, v) back, (u, v) belly."""
        a = np.array([[r[0], *r[1], *r[2]] for r in rows], float)
        g = PchipInterpolator(a[:, 0], a[:, 1:])(np.clip(self.x, a[0, 0], a[-1, 0]))
        c = np.cos(self.T)
        ev = 1 - 2 * np.abs(self.T) / np.pi
        k = 0.55 * smooth(0.55, 1.0, np.abs(ev))
        r = np.clip(c * (1 - k) + ev * k, -0.95, 0.95) * 0.5 + 0.5
        return cv2.remap(im, (g[None, :, 2] * (1 - r) + g[None, :, 0] * r).astype(np.float32), (g[None, :, 3] * (1 - r) + g[None, :, 1] * r).astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def to(self, u, v, y):
        return np.stack(np.broadcast_arrays(self.face * (np.asarray(u, float) - self.g[0]) / self.ppc, y, (self.g[1] - np.asarray(v, float)) / self.ppc), -1) * CM

    def spot(self, u, v, deep):
        """Where a point of the photograph lies on the left side."""
        i = np.argmin((self.u - u) ** 2 + (self.v - v) ** 2 + 1e6 * (self.T < 0))
        y, x = np.unravel_index(i, self.u.shape)
        s, t = np.array([(x + 0.5) / self.W]), np.array([-np.pi + (y + 0.5) / self.H * TAU])
        n = self.normal(s, t)[0]
        n = n * (1 if n[1] > 0 else -1)
        return self.at(s, t)[0] - n * deep * CM, n


# ------------------------------------------------------------------------------------------------------------------------------- parts

def sheet(mb, B, rows, cell, n, box, nv=6, bulge=0.12, thick=0.0012, both=True, mat=0):
    """The free end of the folded wing: a roof-shaped sheet. rows front to back: (u, v) upper edge, (u, v) lower edge, y of both (cm)."""
    a = np.array([[*r[0], *r[1], r[2], r[3]] for r in rows], float)
    q = np.linspace(0, len(a) - 1, (len(a) - 1) * 3 + 1)
    a = PchipInterpolator(np.arange(len(a)), a)(q)
    w = np.linspace(0, 1, nv)[None, :]
    u, v = a[:, :1] * (1 - w) + a[:, 2:3] * w, a[:, 1:2] * (1 - w) + a[:, 3:4] * w
    y = a[:, 4:5] * (1 - w) + a[:, 5:6] * w + bulge * (a[:, 5:6] - a[:, 4:5] + 0.4) * np.sin(np.pi * w)
    x0, y0, cw, ch = cell
    uv = np.stack([(x0 + (u - box[0]) / (box[2] - box[0]) * cw) / n, 1 - (y0 + (v - box[1]) / (box[3] - box[1]) * ch) / n], -1)
    for s in (1, -1):
        V = B.to(u, v, y * s)
        N = unit(np.cross(np.gradient(V, axis=0), np.gradient(V, axis=1)))
        N *= np.where(N[..., 1:2] * s < 0, -1, 1)
        for sg in ((1, -1) if both else (1,)):
            mb.add(V + N * (0.5 * thick * sg), uv, M.quads(*V.shape[:2]), mat, {"root": 1.0}, 0, N * sg)


def shag(mb, V, uv, rows, per, L, mat=1, lift=0.05, hang=1.0, seed=3):
    """Loose feathers in rows over a grid V (stations from top to bottom, round) with its uv; the last row hangs free. L: their length in m."""
    rng = np.random.default_rng(seed)
    ns, nt = V.shape[:2]
    ax = V.mean(1)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ax, axis=0), axis=1))])
    out = unit(V - ax[:, None])
    dn = unit(ax[-1] - ax[max(ns - 5, 0)])
    f = lambda A, s, q: cv2.remap(A.astype(np.float32), (q * (nt - 1)).astype(np.float32), (s * (ns - 1)).astype(np.float32), cv2.INTER_LINEAR)  # noqa: E731
    for r in range(rows):
        base = d[-1] * (r + 0.25) / rows
        for j in range(per):
            c = (j + 0.5 * (r % 2) + rng.uniform(-0.2, 0.2)) / per % 1.0
            l_ = L * rng.uniform(0.75, 1.25)
            t = np.linspace(0, 1, 6)
            w = 0.5 / per * 2.3 * np.sqrt(np.clip(1 - np.clip((t - 0.35) / 0.65, 0, 1) ** 2, 0.03, 1))
            q = np.mod(c + np.linspace(-1, 1, 4)[None] * w[:, None], 1.0)
            y = base + t * l_
            s = np.interp(y, d, np.linspace(0, 1, ns))[:, None] + 0 * q
            P_, O, U = f(V, s, q), unit(f(out, s, q)), f(uv, s, q)
            U = f(uv, np.clip(s - 0.5 * l_ / d[-1] * smooth(0, 1, t)[:, None], 0, 1), q) if r else U
            wrap = np.abs(np.diff(U[..., 0], axis=1)).max() > 0.3 * np.ptp(uv[..., 0])
            if wrap:
                continue
            over = np.clip(y - d[-1], 0, None)[:, None, None]
            P_ = P_ + O * (0.0006 + lift * L * t[:, None, None] * (1 - np.clip(over / L, 0, 1) * 0.6)) + dn * over * hang
            N = unit(np.cross(np.gradient(P_, axis=0), np.gradient(P_, axis=1)))
            N *= np.where((N * O).sum(-1, keepdims=True) < 0, -1, 1)
            N = unit(N + O)
            for sg in ((1, -1) if r == rows - 1 else (1,)):
                mb.add(P_ + N * 0.0002 * sg, U, M.quads(6, 4), mat, {"root": 1.0}, 0, N * sg)


def drape(mb, B, n, rows, way, seed=5, lift=0.05):
    """Feathers lying on the bird that run on past the end of the body: rows of (d of the root, length, half angle from, to, count, width) in cm and degrees; way: direction of the tail (cm, unit)."""
    rng = np.random.default_rng(seed)
    end = B.d[-1] - 0.4
    way = unit(np.array(way, float))
    s_of = lambda d: np.interp(d, B._x, B._s)  # noqa: E731
    for k, (d0, L, t0, t1, m, wd) in enumerate(rows):
        for j in range(m):
            th = np.radians(t0 + (t1 - t0) * (j + 0.5 + rng.uniform(-0.22, 0.22)) / m)
            l_ = L * rng.uniform(0.85, 1.12)
            t = 1 - (1 - np.linspace(0, 1, 7)) ** 1.3
            d = d0 + rng.uniform(-0.15, 0.15) * L + t * l_
            w = wd * 0.5 * np.clip(1 - np.clip((t - 0.45) / 0.55, 0, 1) ** 2.4, 0.03, 1) ** 0.5
            u = np.linspace(-1, 1, 5)[None] * w[:, None]
            dc = np.minimum(d, end)
            r = B.f(dc)
            hw, hh = r[:, 4], np.maximum(np.hypot(r[:, 0] - r[:, 2], r[:, 1] - r[:, 3]) / 2 / B.ppc, 0.3)
            rad = np.hypot(hw * np.cos(th), hh * np.sin(th))
            T_ = th + np.clip(u / np.maximum(rad, 0.6)[:, None], -0.62, 0.62)
            S_ = np.repeat(s_of(dc)[:, None], 5, 1)
            P_ = B.at(S_, T_)
            N = B.normal(S_, T_)
            over = np.maximum(d - end, 0)[:, None, None] * CM
            P_ = P_ + way * over + N * (0.0004 + lift * 0.01 * smooth(0, 0.6, t))[:, None, None]
            n2 = unit(np.cross(np.gradient(P_, axis=0), np.gradient(P_, axis=1)))
            n2 *= np.where((n2 * N).sum(-1, keepdims=True) < 0, -1, 1)
            src = s_of(np.minimum(d - 0.35 * L * smooth(0, 1, t) - 0.2, end - 0.06 * B.d[-1] + 0.02 * L * t))
            uv = np.stack(np.broadcast_arrays(src[:, None], 1 - (np.mod(T_ + np.pi, TAU) / TAU) * B.H / n), -1)
            if np.ptp(uv[..., 1]) > 0.4:
                continue
            for sg in (1, -1):
                mb.add(P_ + n2 * 0.00015 * sg, uv, M.quads(7, 5), 1, {"root": 1.0}, 0, n2 * sg)


def folded(mb, B, n, group):
    """Closed flight feathers, one on the other like the leaves of a shut fan. group: cells (longest first), root and tip of the longest (u, v, y cm), step back per feather (cm), rise (cm) across the stack,
    width (cm), the way the vanes face at root and tip (y, z), the gap between two (cm)."""
    root, tip = (B.to(q[0], q[1], q[2])[()] for q in (group["root"], group["tip"]))
    nv = 12
    t = np.linspace(0, 1, nv)
    f0, f1 = (unit(np.array([0.0, *q])) for q in group["face"])
    F = unit(f0 * (1 - smooth(0, 1, t))[:, None] + f1 * smooth(0, 1, t)[:, None])
    rng = np.random.default_rng(8)
    for s in (1, -1):
        for k, c in enumerate(group["cells"]):
            back = group["step"] * k * CM * rng.uniform(0.92, 1.08)
            ax = tip - root
            L = np.linalg.norm(ax)
            C_ = root + ax * t[:, None] * (1 - back / L)
            C_ = C_ + np.array([0, 0, -1.0]) * group.get("sag", 0.6) * CM * (4 * t * (1 - t))[:, None]
            tg = unit(np.gradient(C_, axis=0))
            roll = group.get("roll", 0.0) * k                                       # the upper ones turn over the back
            Z_ = unit(np.array([0, 0, 1.0]) - tg * tg[:, 2:])                      # away from the back
            Y_ = np.array([0, 1.0, 0]) - tg * tg[:, 1:2]
            G = F * (1 - roll) + np.array([0, 0, 1.0]) * roll
            nr = unit(Y_ * G[:, 1:2] + Z_ * G[:, 2:])
            C_ = C_ - np.array([0, 1.0, 0]) * (group.get("in", 0.0) * k * CM * (1 - 0.4 * t))[:, None]
            up = np.cross(nr, tg)
            up *= np.where(((Z_ - 0.6 * Y_) * up).sum(1, keepdims=True) < 0, -1, 1)                                   # towards the back
            C_ = C_ + up * (group["rise"] * k * CM * smooth(-0.15, 0.35, t) * (1 - 0.45 * t))[:, None] + nr * (group.get("gap", 0.045) * k * CM + group.get("off", 0.0) * CM) * (1 if s > 0 or not group.get("cross") else 1)
            if group.get("cross"):                                                # the right wing's tips lie over the left's
                C_ = C_ + nr * CM * (group["cross"] * (0.5 if s < 0 else -0.5) * smooth(group.get("over", 0.35), group.get("over", 0.35) + 0.45, t))[:, None]
            W = group["width"] * CM * (0.72 + 0.28 * smooth(0, 0.3, t))
            u = np.linspace(-0.5, 0.5, 4)
            P_ = C_[:, None] + up[:, None] * (u[None, :, None] * W[:, None, None]) - nr[:, None] * (0.05 * W[:, None] * (2 * u[None]) ** 2)[..., None]
            N = unit(np.cross(np.gradient(P_, axis=0), np.gradient(P_, axis=1)))
            N *= np.where((N * nr[:, None]).sum(-1, keepdims=True) < 0, -1, 1)
            x, y, w, h = c
            uv = np.stack(np.broadcast_arrays((x + 0.5 + (0.5 - u[None]) * (w - 1)) / n, 1 - (y + 0.5 + t[:, None] * (h - 1)) / n), -1)
            m_ = np.array([1, s, 1])
            for sg in (1, -1):
                mb.add((P_ + N * 0.0002 * sg) * m_, uv, M.quads(nv, 4), 0, {"root": 1.0}, 0, N * sg * m_)


def lofted(mb, B, rows, uvrect, n, nt=20, ns=14, mat=1, side=(1, -1), y=0.0, loose=None):
    """Feathered thighs: rows of (u, v) front, (u, v) back, half width (cm), y (cm)."""
    a = np.array([[*r[0], *r[1], r[2], r[3]] for r in rows], float)
    f = PchipInterpolator(np.linspace(0, 1, len(a)), a)(np.linspace(0, 1, ns))
    t = np.linspace(-np.pi, np.pi, nt + 1)[None]
    c, s = np.cos(t), np.sin(t)
    x0, y0, w, h = uvrect
    for k in side:
        u = (f[:, :1] + f[:, 2:3]) / 2 + (f[:, :1] - f[:, 2:3]) / 2 * c
        v = (f[:, 1:2] + f[:, 3:4]) / 2 + (f[:, 1:2] - f[:, 3:4]) / 2 * c
        V = B.to(u, v, k * f[:, 5:6] + f[:, 4:5] * s)
        N = unit(np.cross(np.gradient(V, axis=0), np.gradient(V, axis=1)))
        N *= np.sign((N * (V - V.mean(1, keepdims=True))).sum())
        uv = np.stack([(x0 + w * (0.5 + 0.485 * c * np.ones((ns, 1)))) / n, 1 - (y0 + h * np.linspace(0.01, 0.99, ns)[:, None] * np.ones_like(c)) / n], -1)
        mb.add(V, uv, M.quads(ns, nt + 1), mat, {"root": 1.0}, 0, N)
        if loose:
            c_ = V[-1].mean(0)                                                     # closed below
            mb.add(np.concatenate([V[-1], c_[None]]), np.concatenate([uv[-1], uv[-1].mean(0)[None]]), np.stack([np.arange(nt), np.arange(1, nt + 1), np.full(nt, nt + 1)], 1), mat, {"root": 1.0}, 0, np.repeat([[0, 0, -1.0]], nt + 2, 0))
            shag(mb, V[loose.get("from", 0):], uv[loose.get("from", 0):], loose["rows"], loose["per"], loose["L"] * CM, mat, loose.get("lift", 0.05), seed=3 + (k > 0))


def foot(mb, n, skin, horn, ankle, knee, sole, fwd, L, spread, r, web=False, claw=0.14, hind=0.35, lv=0, grip=0.0):
    """One leg. ankle: where the toes begin (m), knee: where the shank leaves the feathers; sole: height the toes lie on; fwd: direction of the middle toe (deg from +x), L: its length (m)."""
    nn, m = ((12, 12), (7, 8), (4, 5))[lv]
    t = np.linspace(0, 1, nn)

    def put(p, rad, cell, sq=1.0, nut=None, up=(0, 0, 1)):
        V = A.tube(p, rad, up=up, n=m, squash=sq, bumps=nut)
        N = unit(V - p[:, None] + 1e-9)
        x, y, w, h = cell
        u_, v_ = np.meshgrid(np.linspace(0.03, 0.97, V.shape[1]), np.linspace(0.03, 0.97, len(p)))
        mb.add(V, np.stack([(x + u_ * w) / n, 1 - (y + v_ * h) / n], -1), M.quads(*V.shape[:2]), 1, {"root": 1.0}, 0, N)
    ankle, knee = np.asarray(ankle, float), np.asarray(knee, float)
    p = knee * (1 - t[:, None]) + ankle * t[:, None]
    put(p, r * (1.05 + 0.40 * smooth(0.25, 0.0, t) + 0.35 * smooth(0.80, 1.0, t) - 0.15 * np.sin(np.pi * t)), skin, 0.8)
    rows = []
    for dg, ln, nk in spread:
        g = np.radians(fwd + dg)
        d = np.array([np.cos(g), np.sin(g), 0])
        ln = ln * L
        a = np.linspace(0, 1, nn + 4)
        q = ankle * [1, 1, 0] + d * (a * ln)[:, None]
        z = sole + r * 0.72 + (ankle[2] - sole - r * 0.72) * np.clip(1 - a / 0.22, 0, 1) ** 1.6 + ln * 0.10 * np.sin(np.pi * np.clip((a - 0.15) / 0.85, 0, 1)) * (0.4 + grip) - grip * ln * 0.30 * a ** 3
        q[:, 2] = z
        pads = 1 + 0.16 * np.cos(a * nk * TAU) * (a > 0.12)                   # joints
        put(q, r * (0.92 - 0.34 * a) * pads, skin, 0.85)
        rows.append(q)
        w = np.linspace(0, 1, max(nn - 3, 4))
        c = claw * L
        down = 1.0 if dg != 180 else 1.0
        dq = unit(q[-1] - q[-3])
        nd = unit(np.array([0, 0, -1.0]) + dq * dq[2])
        cv = q[-1] - dq * r * 0.35 + dq * (c * np.sin(1.35 * w))[:, None] * 0.85 + nd * (c * (1 - np.cos(1.35 * w)))[:, None] * 0.75 * down
        cv[:, 2] = np.maximum(cv[:, 2], sole + 0.0004) if grip == 0 else cv[:, 2]
        put(cv, r * 0.56 * (1.02 - w ** 1.4), horn, up=np.cross(dq, nd))
    if web:
        x, y, w_, h_ = skin
        for i, j in ((0, 1), (1, 2)):
            u = np.linspace(0, 1, 7)[None, :, None]
            a = np.linspace(0, 1, len(rows[0]))[:, None, None]
            cut = 1 - 0.20 * np.sin(np.pi * u)                                # the free edge curves in
            pa = [np.stack([np.interp(np.linspace(0, 1, len(a)), np.linspace(0, 1, len(a)), rows[k][:, c]) for c in range(3)], 1)[:, None] for k in (i, j)]
            V = pa[0] * (1 - u) + pa[1] * u
            org = V[:1]
            V = org + (V - org) * cut
            V[..., 2] = np.maximum(sole + r * 0.35 + (V[..., 2] - sole - r * 0.35) * (1 - 0.75 * np.sin(np.pi * u[..., 0])), sole + 0.0003)
            u_, v_ = np.meshgrid(np.linspace(0.05, 0.95, 7), np.linspace(0.03, 0.97, len(a)))
            uv = np.stack([(x + u_ * w_) / n, 1 - (y + v_ * h_) / n], -1)
            for sg in (1, -1):
                N = np.broadcast_to([0, 0, float(sg)], V.shape)
                mb.add(V + N * 0.0003, uv, M.quads(*V.shape[:2]), 1, {"root": 1.0}, 0, N)


def tack(mb, n, feet, leather, brass):
    """The falconer's things: a cuff round each shank, a strap hanging from it, a bell on the left leg."""
    def put(V, cell, twist=0):
        N = unit(np.cross(np.gradient(V, axis=0), np.gradient(V, axis=1)))
        c = V.mean((0, 1))
        N *= np.sign((N * (V - c)).sum() + 1e-12)
        u, v = np.meshgrid(np.linspace(0.05, 0.95, V.shape[1]), np.linspace(0.02, 0.98, V.shape[0]))
        x, y, w, h = cell
        mb.add(V, np.stack([(x + u * w) / n, 1 - (y + v * h) / n], -1), M.quads(*V.shape[:2]), 1, {"root": 1.0}, 0, N)
    for q in feet:
        a, k = np.array(q["ankle"], float) * CM, np.array(q["knee"], float) * CM
        s = q["side"]
        a, k = a * [1, s, 1], k * [1, s, 1]
        ax = unit(k - a)
        r = q["r"] * CM
        e1 = unit(np.cross(ax, [0, 1, 0]))
        e2 = np.cross(ax, e1)
        t = np.linspace(0, TAU, 25)
        c = a + ax * 0.012
        ring = lambda R, z: c + ax * z + R * (np.cos(t)[:, None] * e1 + np.sin(t)[:, None] * e2)  # noqa: E731
        put(np.stack([ring(r * 1.22, -0.0035), ring(r * 1.42, -0.0035), ring(r * 1.42, 0.0035), ring(r * 1.22, 0.0035)]), leather)
        p0 = c - e1 * r * 1.40 * np.sign(e1[0])                               # the strap leaves the cuff behind the leg and hangs
        w = np.linspace(0, 1, 26)[:, None]
        path = p0 + np.array([-0.012, s * 0.004, 0]) * np.sin(w * np.pi / 2) + np.array([0, 0, -0.105]) * w ** 1.25 + np.array([0.0, s * 0.006, 0]) * np.sin(w * 5)
        b = np.array([0.35, 1.0, 0]) / np.hypot(0.35, 1.0) * 0.0032
        t2 = np.array([1.0, -0.35, 0]) / np.hypot(1, 0.35) * 0.0007
        put(np.stack([path - b - t2, path + b - t2, path + b + t2, path - b + t2, path - b - t2], 1), leather)
        if s > 0:
            ce = c + ax * 0.009 + (e2 * np.sign(e2[1])) * (r * 1.3 + 0.0068)
            th, ph = np.meshgrid(np.linspace(0, np.pi, 14), t, indexing="ij")
            R = 0.0068 * (1 - 0.16 * np.exp(-((th - 1.9) / 0.10) ** 2))
            put(ce + np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1) * R[..., None], brass)


def build(name):
    import mountspec
    S = mountspec.BIRDS[name]
    out = os.path.join(C, name)
    n = S.get("size", 4096)
    B = Mount(S["rows"], S["ppc"], S["ground"], S["face"], n, int(n * 0.70), S.get("dense", ()), S.get("wing"), S.get("power", 2.2))
    if "head" in S:
        B.lend(**S["head"])
    B.table()
    im = S["photo"]()
    # nothing of the wall behind: inside the outline a little, and what the bird's own test keeps; the rest is filled from the bird
    al = np.zeros(im.shape[:2], np.uint8)
    q = B.f(np.linspace(0, B.d[-1], 300))
    e = max(3, int(S["ppc"] * S.get("inset", 0.10)) * 2 + 1)
    cv2.fillPoly(al, [np.round(np.concatenate([q[:, :2], q[::-1, 2:4]])).astype(np.int32)], 1)
    for part in ([[r[0], r[1]] for r in S.get("sheet", ())], [[r[0], r[1]] for r in S.get("thigh", ())]):
        if part:
            r = np.array(part, float)
            cv2.fillPoly(al, [np.round(np.concatenate([r[:, 0], r[::-1, 1]])).astype(np.int32)], 1)
    if "keep" in S:
        k = cv2.morphologyEx(S["keep"](cv2.GaussianBlur(im, (0, 0), S["ppc"] / 30)).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((e, e), np.uint8))
        al = al * k
    al = cv2.erode(al, np.ones((e, e), np.uint8)).astype(np.float32)
    im = WP.fill(im.astype(np.float32), cv2.GaussianBlur(al, (0, 0), e / 8 + 0.6) * al)
    rgb = B.photo(im)
    fd = S.get("fold", (0.38, 2.25, 6))                                       # what the camera saw only at a glancing angle: the plumage beside it, mirrored
    a = np.abs(B.T)
    a2 = np.where(a < fd[0], 2 * fd[0] - a, np.where(a > fd[1], 2 * fd[1] - a, a))
    y = ((np.where(B.T < 0, -a2, a2) + np.pi) / TAU * B.H - 0.5).astype(np.float32)
    m_ = cv2.remap(rgb, np.repeat(np.arange(B.W, dtype=np.float32)[None], B.H, 0), y, cv2.INTER_LINEAR)
    k = (smooth(fd[2], fd[2] * 1.25, B.x)[None] * (smooth(fd[0] * 1.05, fd[0] * 0.8, a) + smooth(fd[1] * 0.98, fd[1] * 1.03, a)))[..., None]
    rgb = rgb * (1 - k) + m_ * k
    rgb, rough = S["paint"](B, rgb)
    if "repaint" in S:
        rgb, rough = S["repaint"](B, rgb, rough)
    nrm = P.relief(rgb, strength=S.get("relief", 1.0))
    if "contour" in S:
        q = S["contour"]
        size = np.interp(B.x, *np.array(q["size"], float).T).astype(np.float32)
        r_ = B.f(B.x)
        rad = (np.hypot(r_[:, 0] - r_[:, 2], r_[:, 1] - r_[:, 3]) / 2 / B.ppc + r_[:, 4]) / 2
        hh, ss = P.contour(np.cumsum(np.gradient(B.x) / size)[None] + 0 * B.T, B.T * (rad / size)[None].astype(np.float32), seed=7, soft=q.get("soft", 1.0))
        k = q["where"](B, rgb).astype(np.float32)
        rgb = np.clip(rgb * (1 + q.get("shade", 0.045) * ss * k)[..., None], 0, 0.92)
        nrm = P.add_normal(nrm, P.bump_map(hh * k, q.get("deep", 10)))
    full = lambda a, v: np.concatenate([a, np.full((n - B.H, n) + a.shape[2:], v, np.float32)]).astype(np.float32)  # noqa: E731
    hrgb, hn, hr = full(rgb, 0.0), full(nrm, 0.0), full(rough, 0.5)
    hn[B.H:] = [0, 0, 1]
    y0, k = B.H + 6, n // 8
    e = B.head_eye if B.head else S["eye"]
    hrgb[y0:y0 + k, 4:4 + k], hr[y0:y0 + k, 4:4 + k] = P.eye_picture(k, e["iris"], e.get("pupil", 0.45), e.get("limbus", 0.95))
    lw, lh = n // 4, n // 28
    rim, sk = (np.float32(c)[::-1] for c in (e["rim"], e["skin"]))
    ramp = smooth(0.35, 0.7, np.linspace(0, 1, lh)[:, None, None])
    ex = 12 + k
    hrgb[y0:y0 + lh, ex:ex + lw], hr[y0:y0 + lh, ex:ex + lw] = (rim * (1 - ramp) + sk * ramp) * (1 + 0.08 * P.fbm((lh, lw), 12, 3)[..., None]), 0.42
    # legs
    fy, fh, fw = y0 + lh + 6, n - (y0 + lh + 6) - 4, n // 5
    g = np.indices((fh, fw))
    sc = (0.5 + 0.5 * np.cos(g[1] / fw * 26 * np.pi) * np.cos(g[0] / fh * 74 * np.pi + 1.4 * np.sin(g[1] / fw * 9 * np.pi))) ** 0.6
    c0 = np.float32(S.get("foot", (0.5, 0.4, 0.1)))[::-1]
    hrgb[fy:fy + fh, ex:ex + fw] = c0 * (0.80 + 0.24 * sc[..., None] + 0.12 * P.fbm((fh, fw), 60, 7)[..., None])
    hn[fy:fy + fh, ex:ex + fw] = P.relief(np.repeat((0.5 + 0.3 * sc)[..., None], 3, 2).astype(np.float32), ((2, 0.7), (6, 1.0)))
    cx = clx = ex + fw + 8
    hrgb[fy:fy + fh, cx:cx + 90], hr[fy:fy + fh, cx:cx + 90] = np.float32(S.get("claw", (0.09, 0.08, 0.075)))[::-1], 0.38
    lt = cx + 96                                                              # leather, brass
    if S.get("bell"):
        h_ = fh // 2
        hrgb[fy:fy + h_, lt:lt + 120] = np.float32([0.16, 0.24, 0.36]) * (1 + 0.18 * P.fbm((h_, 120), 9, 5) + 0.12 * P.fbm((h_, 120), 60, 6))[..., None]
        hr[fy:fy + h_, lt:lt + 120] = 0.62
        hrgb[fy + h_:fy + fh, lt:lt + 120] = np.float32([0.20, 0.42, 0.55]) * (1 + 0.20 * P.fbm((fh - h_, 120), 14, 8))[..., None]
        hr[fy + h_:fy + fh, lt:lt + 120] = 0.36
        cx += 124
    tx = cx + 100                                                             # thighs
    tw, th = min(n - tx - 4, n // 3), n - y0 - 4
    if "thigh" in S:
        a = np.array([[*r[0], *r[1]] for r in S["thigh"]], float)
        f = PchipInterpolator(np.linspace(0, 1, len(a)), a)(np.linspace(0, 1, th))
        w = np.linspace(0, 1, tw)[None]
        u, v = f[:, 2:3] * (1 - w) + f[:, :1] * w, f[:, 3:4] * (1 - w) + f[:, 1:2] * w
        c = S["paint"](None, cv2.remap(im, u.astype(np.float32), v.astype(np.float32), cv2.INTER_CUBIC))[0]
        c = S["thigh_grade"](c) if "thigh_grade" in S else c
        hrgb[y0:y0 + th, tx:tx + tw], hn[y0:y0 + th, tx:tx + tw], hr[y0:y0 + th, tx:tx + tw] = c, P.relief(c), 0.8
    fly2.save(out + "_head", hrgb, hn, hr)
    # ---- masked atlas: the wing's free end from the same photograph, tail feathers
    m = 2048
    pg = fly2.Plumage(n=m)
    if "sheet" in S:
        r = np.array([[*a[0], *a[1]] for a in S["sheet"]], float)
        box = [r[:, [0, 2]].min() - 6, r[:, [1, 3]].min() - 6, r[:, [0, 2]].max() + 6, r[:, [1, 3]].max() + 6]
        cw = 2000
        ch = int(cw * (box[3] - box[1]) / (box[2] - box[0]))
        if ch > 1150:
            cw, ch = int(cw * 1150 / ch), 1150
        gx, gy = np.meshgrid(np.linspace(box[0], box[2], cw), np.linspace(box[1], box[3], ch))
        c = S["paint"](None, cv2.remap(im, gx.astype(np.float32), gy.astype(np.float32), cv2.INTER_CUBIC))[0]
        al = np.ones((ch, cw), np.float32)
        if "cut" in S:                                                            # frayed ends as in the photograph
            al = S["cut"](c, gx, gy)
        wc = pg.cell(np.dstack([c[..., ::-1], al, al * 0]), rough=0.72, trans=0.1)
    groups = []
    if "closed" in S:                                                         # the flight feathers of the same species' open wing
        import flyspec
        import wingspec
        sp = S["closed"]["wing"]
        ws = wingspec.WINGS[sp]
        wg = M.Wing(sp, ws["mesh"], flyspec.BIRDS[sp]["J"])
        z = np.load(os.path.join(WP.C, sp + "_wing.npz"))
        pic = {k: z[k].astype(np.float32) / 255 for k in ("top", "low")}
        nf = len(wg.F)
        for q in S["closed"]["groups"]:
            q = dict(q)
            cs = []
            for i in q["feathers"]:
                fr = wg.F[i % nf]
                h = q.get("px", 640)
                w = max(int(h * fr["wpx"] * (1 + 2 * wg.OVER) / fr["px"]), 60)
                c, al = wg.feather_picture(fr, pic["top"], h, w)
                if "grade" in q:
                    c = q["grade"](c)
                x, y = pg.room(w, h)
                r_ = np.s_[y:y + h, x:x + w]
                pg.rgb[r_], pg.al[r_], pg.nrm[r_], pg.rou[r_] = c, al, P.relief(c, strength=ws.get("relief", 1.0)), ws.get("rough", 0.75)
                cs.append((x, y, w, h))
            groups.append(dict(q, cells=cs))
    K, cells = None, {}
    if "tail" in S:
        K = S["bank"]()
        for a in S["tail"]["names"]:
            q = K.im[K.idx[S.get("tail_from", {}).get(a, a)][0]].copy()
            if "tail_grade" in S:
                q[..., :3] = S["tail_grade"](q[..., :3])
            h = S.get("tail_px", 420)
            cells[a] = pg.cell(fly2.whole(q, h, S["tail"].get("tip", 0.55)), trans=0.3)
    fly2.save(out, pg.rgb, pg.nrm, pg.rou, None, pg.al, None)
    # ---- mesh
    mb = M.Mesh()
    one = lambda v: {"root": np.ones(len(np.asarray(v).reshape(-1, 3)))}  # noqa: E731
    P.skin_mesh(mb, B, one, np.linspace(0, 1, S.get("rings", 230)), S.get("around", 84) + 1, 1, (0, 0, n, B.H), n)
    if B.lift is not None:                                                    # shade the wing's edge with the true surface
        i = 0
        ns, nt = S.get("rings", 230), S.get("around", 84) + 1
        V = np.asarray(mb.v[0]).reshape(ns, nt, 3)
        N = unit(np.cross(np.gradient(V, axis=0), np.gradient(V, axis=1)))
        N0 = np.asarray(mb.n[0]).reshape(ns, nt, 3)
        N *= np.sign((N * N0).sum(-1, keepdims=True) + 1e-9)
        N[:, 0] = N[:, -1] = unit(N[:, 0] + N[:, -1])
        N[:6], N[-3:] = N0[:6], N0[-3:]
        mb.n[0] = N.reshape(np.asarray(mb.n[0]).shape)
    if "sheet" in S:
        sheet(mb, B, S["sheet"], wc, m, box)
    for q in groups:
        folded(mb, B, m, q)
    if "drape" in S:
        a = np.radians(S["drape"].get("dip", S["tail"]["dip"]))
        drape(mb, B, n, S["drape"]["rows"], (-np.cos(a), 0, -np.sin(a)), lift=S["drape"].get("lift", 0.05))
    if K:
        t = dict(S["tail"])
        o = B.to(*t.pop("root"), 0.0)
        T = M.Mesh()
        fly2.tail(T, K, cells, dict(t, x=0.0, z=0.0), dict(tail_02=-9, tail_01=-8, chest=0, neck=9, head=10, w=0.1), m, 7, 3)
        a = np.radians(t["dip"])
        R = np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
        mb.merge(T, lambda v: v @ R.T + o, lambda v: v @ R.T)
    if B.head:
        e = B.head_eye
        S = dict(S, eye=e)
    elif e["at"][0] == "d":                                                     # given as cm from the bill tip and share of the head's height
        q = B.f(e["at"][1])
        e = dict(e, at=tuple(q[2:4] * (1 - e["at"][2]) + q[0:2] * e["at"][2]))
    c, no = (e["c"], e["n"]) if B.head else B.spot(*e["at"], e["r"] * e.get("deep", 0.62))
    no = unit(no + np.array(e.get("look", (0.15 if B.head else 0.1, 0, 0)), float))
    for s in (1, -1):
        P.eyeball(mb, c * [1, s, 1], no * [1, s, 1], e["r"] * CM, (4, y0, k, k), n, {"root": 1.0}, 1, nr=8, na=28)
        P.lid(mb, c * [1, s, 1], no * [1, s, 1], e["r"] * CM, e.get("half", (0.78, 0.7)), e.get("thick", 0.07) * CM, (ex, y0, lw, lh), n, {"root": 1.0}, 1, e.get("tilt", 0.0) * s, corner=e.get("corner", 1.08))
    if "thigh" in S:
        lofted(mb, B, S["thigh"], (tx, y0, tw, th), n, loose=S.get("loose"))
    for s in (1, -1):
        for q in S.get("feet", ()):
            q = dict(q)
            if q.pop("side", s) != s:
                continue
            q["ankle"], q["knee"] = (np.array(q[a], float) * [1, s, 1] * CM for a in ("ankle", "knee"))
            foot(mb, n, (ex, fy, fw, fh), (clx + 4, fy, 80, fh), fwd=s * q.pop("out", 6), spread=[(d * s if d != 180 else 180, l_, k_) for d, l_, k_ in q.pop("toes")], L=q.pop("L") * CM, r=q.pop("r") * CM, sole=q.pop("sole", 0) * CM, **q)
    if S.get("bell"):
        tack(mb, n, S["feet"], (lt + 4, fy + 4, 110, fh // 2 - 8), (lt + 4, fy + fh // 2 + 4, 110, fh // 2 - 8))
    if "sink" in S:                                                           # a sitting bird: no legs, the belly on the ground
        for i in range(len(mb.v)):
            mb.v[i] = np.asarray(mb.v[i]) - [0, 0, S["sink"] * CM]
    r = mb.save(out + ".npz", [S["id"] + "_plumage", S["id"] + "_head"], [out, out + "_head"], None, ["root"])
    v = np.concatenate(mb.v)
    print("[mount]", name, r, "tris", np.round(v.min(0), 3), np.round(v.max(0), 3), flush=True)


def on_nest(keep=0.30, seat=0.098, yaw=25, count=None):
    """The sitting kittiwake on the nest of round one, whose stems are thinned to a third of the triangles."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    z = np.load(os.path.join(C, "kittiwake_nest.npz"))
    f, v = z["f"], z["v"]
    _, inv = np.unique(np.round(v, 6), axis=0, return_inverse=True)
    g = inv.ravel()[f]
    k = inv.max() + 1
    _, lab = connected_components(coo_matrix((np.ones(len(f) * 2), (np.r_[g[:, 0], g[:, 1]], np.r_[g[:, 1], g[:, 2]])), shape=(k, k)), False)
    fl = lab[g[:, 0]]
    size = np.bincount(fl)
    rng = np.random.default_rng(3)
    ok = (rng.random(len(size)) < keep) | (size > 2000)
    f, m = f[ok[fl]], z["m"][ok[fl]]
    b = np.load(os.path.join(C, "kittiwake_sitting.npz"))
    mn, mb_ = (json.loads(str(q["meta"])) for q in (z, b))
    a = np.radians(yaw)
    R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    ids, inv = np.unique(f, return_inverse=True)
    nm = len(mn["mats"])
    V = np.concatenate([v[ids], (b["v"] + [0.01, 0, seat]) @ R.T])
    np.savez(os.path.join(C, "kittiwake_on_nest.npz"), v=V.astype(np.float32), n=np.concatenate([z["n"][ids], b["n"] @ R.T]).astype(np.float32), uv=np.concatenate([z["uv"][ids], b["uv"]]), f=np.concatenate([inv.reshape(-1, 3), b["f"] + len(ids)]).astype(np.int32),
             m=np.concatenate([m, b["m"] + nm]).astype(np.int32), W=np.zeros((len(V), 1), np.float32), tag=np.zeros(len(V)), meta=json.dumps(dict(mats=mn["mats"] + mb_["mats"], tex=mn["tex"] + mb_["tex"], bones=["root"])))
    print("[mount] kittiwake_on_nest", len(f) + len(b["f"]), "tris")


if __name__ == "__main__":
    for s in sys.argv[1:]:
        on_nest() if s == "kittiwake_on_nest" else build(s)

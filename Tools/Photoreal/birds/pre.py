"""A lit picture of a finished workshop mesh (npz + textures) in seconds, without Blender or a GPU slot: z-buffer, normal maps, sun with soft shadows, sky light, ground.
For working; the judging is done with shoot.py on the exported files.

    python3 pre.py out.jpg name az el dist x y z [az el dist x y z ...] [--w 760] [--lens 100] [--sun az el] [--raw]      metres, angles as in shoot.py; --raw = plain colour
"""
import json
import os
import sys

import cv2
import numba as nb
import numpy as np

from scanbake import lin, smooth, unit
from scanlib import W


@nb.njit(cache=True, parallel=True)
def raster(sx, sy, iz, uv, f, mi, alp, off, ts, S0, S1, tid, zb, bc):
    n = 24
    for r in nb.prange(n):
        y0, y1 = r * S1 // n, (r + 1) * S1 // n
        for t in range(len(f)):
            a, b, c = f[t]
            if iz[a] <= 0 or iz[b] <= 0 or iz[c] <= 0:
                continue
            lo, hi = max(int(min(sy[a], sy[b], sy[c]) - 0.5), y0), min(int(max(sy[a], sy[b], sy[c]) + 1), y1 - 1)
            if lo > hi:
                continue
            d = (sy[b] - sy[c]) * (sx[a] - sx[c]) + (sx[c] - sx[b]) * (sy[a] - sy[c])
            if abs(d) < 1e-12:
                continue
            xl, xh = max(int(min(sx[a], sx[b], sx[c]) - 0.5), 0), min(int(max(sx[a], sx[b], sx[c]) + 1), S0 - 1)
            m = mi[t]
            for y in range(lo, hi + 1):
                for x in range(xl, xh + 1):
                    px, py = x + 0.5, y + 0.5
                    w0 = ((sy[b] - sy[c]) * (px - sx[c]) + (sx[c] - sx[b]) * (py - sy[c])) / d
                    w1 = ((sy[c] - sy[a]) * (px - sx[c]) + (sx[a] - sx[c]) * (py - sy[c])) / d
                    w2 = 1 - w0 - w1
                    if w0 < 0 or w1 < 0 or w2 < 0:
                        continue
                    z = w0 * iz[a] + w1 * iz[b] + w2 * iz[c]
                    if z <= zb[y, x]:
                        continue
                    k0, k1, k2 = w0 * iz[a] / z, w1 * iz[b] / z, w2 * iz[c] / z
                    if ts[m] > 0:
                        u = k0 * uv[a, 0] + k1 * uv[b, 0] + k2 * uv[c, 0]
                        v = k0 * uv[a, 1] + k1 * uv[b, 1] + k2 * uv[c, 1]
                        h, w = ts[m], off[m, 1]
                        i, j = min(max(int((1 - v) * h), 0), h - 1), min(max(int(u * w), 0), w - 1)
                        if alp[off[m, 0] + i * w + j] < 102:
                            continue
                    zb[y, x], tid[y, x] = z, t
                    bc[y, x, 0], bc[y, x, 1], bc[y, x, 2] = k0, k1, k2


class Scene:
    def __init__(self, names):
        V, N, U, F, M, self.tex = [], [], [], [], [], []
        o = 0
        for n in names:
            n, *mv = n.split("@")
            z = np.load(os.path.join(W, n + ".npz"))
            meta = json.loads(str(z["meta"]))
            V.append(z["v"].astype(float) + (np.array(mv[0].split(","), float) if mv else 0)), N.append(z["n"]), U.append(z["uv"]), F.append(z["f"] + o), M.append(z["m"] + len(self.tex))
            o += len(z["v"])
            for t in meta["tex"]:
                c = cv2.imread(t + "_BaseColor.png", -1)
                self.tex.append(tuple([cv2.pyrDown(c)] if c.shape[0] > 3000 else [c]) + tuple(cv2.imread(t + s, 1) for s in ("_Normal.png", "_ORM.png")))
        self.v, self.n, self.uv, self.f, self.m = (np.concatenate(a) for a in (V, N, U, F, M))
        self.f = self.f.astype(np.int64)
        al, self.off, self.ts, k = [], np.zeros((len(self.tex), 2), np.int64), np.zeros(len(self.tex), np.int64), 0
        for i, (c, _, _) in enumerate(self.tex):
            if c.shape[2] == 4:
                al.append(c[..., 3].ravel())
                self.off[i], self.ts[i] = (k, c.shape[1]), c.shape[0]
                k += c.shape[0] * c.shape[1]
        self.al = np.concatenate(al) if al else np.zeros(1, np.uint8)

    def draw(self, sx, sy, iz, w, h):
        tid, zb, bc = np.full((h, w), -1, np.int64), np.zeros((h, w)), np.zeros((h, w, 3))
        raster(sx, sy, iz, self.uv.astype(float), self.f, self.m.astype(np.int64), self.al, self.off, self.ts, w, h, tid, zb, bc)
        return tid, zb, bc

    def shade(self, az, el, dist, tgt, w=760, h=None, lens=100, sun=(60, 38), raw=False, ss=2, ground=0.0):
        h = h or w * 2 // 3
        w, h = w * ss, h * ss
        a, e = np.radians(az), np.radians(el)
        back = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
        eye = np.asarray(tgt, float) + dist * back
        rt = np.array([np.cos(a), np.sin(a), 0])
        up = np.cross(back, rt)
        foc = lens / 36 * w
        q = self.v - eye
        z = -(q @ back)
        iz = np.where(z > 1e-3, 1 / np.maximum(z, 1e-3), 0)
        tid, zb, bc = self.draw((q @ rt) * iz * foc + w / 2, h / 2 - (q @ up) * iz * foc, iz, w, h)
        A, E = np.radians(az + sun[0]), np.radians(sun[1])
        L = np.array([np.sin(A) * np.cos(E), -np.cos(A) * np.cos(E), np.sin(E)])                    # shadow map
        lr = np.array([np.cos(A), np.sin(A), 0])
        lu = np.cross(L, lr)
        c0, R = self.v.mean(0), np.linalg.norm(self.v - self.v.mean(0), axis=1).max() * 1.05
        S = 1500
        g = lambda p: (((p - c0) @ lr) / R * S / 2 + S / 2, S / 2 - ((p - c0) @ lu) / R * S / 2, (p - c0) @ L + 60 * R)  # noqa: E731
        x_, y_, d_ = g(self.v)
        sm = self.draw(x_, y_, d_, S, S)[1]

        def lit(P):
            x, y, d = g(P)
            o = np.zeros(len(P))
            for i in range(-2, 3):
                for j in range(-2, 3):
                    X, Y = np.clip((x + i * 1.6).astype(int), 0, S - 1), np.clip((y + j * 1.6).astype(int), 0, S - 1)
                    o += sm[Y, X] < d + 0.0016 + 0.0010 * (abs(i) + abs(j)) * R * 2
            o[(x < 3) | (y < 3) | (x > S - 4) | (y > S - 4)] = 25
            return o / 25
        im = np.zeros((h, w, 3), np.float32)
        yy, xx = np.mgrid[0:h, 0:w]
        D = -back + rt * ((xx + 0.5 - w / 2) / foc)[..., None] + up * ((h / 2 - yy - 0.5) / foc)[..., None]
        D /= np.linalg.norm(D, axis=-1, keepdims=True)
        sky = lambda d: np.where(d[..., 2:] > 0, np.array([0.62, 0.70, 0.82]) + 0.25 * d[..., 2:], np.array([0.16, 0.17, 0.10]))  # noqa: E731
        im[:] = np.array([0.55, 0.60, 0.68])
        if ground is not None and eye[2] > ground:
            k = D[..., 2] < -1e-4
            t = (ground - eye[2]) / D[k][:, 2]
            P = eye + D[k] * t[:, None]
            gl = np.ones(len(P))
            near = np.linalg.norm(P - c0, axis=1) < 3 * R
            gl[near] = lit(P[near])
            fine = 0.8 + 0.4 * np.random.default_rng(1).random(len(P))
            im[k] = np.array([0.105, 0.115, 0.055]) * ((0.55 + 1.6 * gl) * fine)[:, None]
        k = tid >= 0
        T, B = tid[k], bc[k]
        F = self.f[T]
        it = lambda a: np.einsum("ij,ijk->ik", B, a[F])  # noqa: E731
        P, N, U = it(self.v), unit(it(self.n.astype(float))), it(self.uv.astype(float))
        e1, e2 = self.v[F[:, 1]] - self.v[F[:, 0]], self.v[F[:, 2]] - self.v[F[:, 0]]
        d1, d2 = self.uv[F[:, 1]] - self.uv[F[:, 0]], self.uv[F[:, 2]] - self.uv[F[:, 0]]
        r = np.sign(d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1])[:, None]
        Tn, Bn = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) * r, (e2 * d1[:, :1] - e1 * d2[:, :1]) * r
        Tn = unit(Tn - N * (Tn * N).sum(1, keepdims=True))
        Bn = np.cross(N, Tn) * np.sign((np.cross(N, Tn) * Bn).sum(1, keepdims=True))
        col, nm, orm = np.zeros((len(T), 3)), np.zeros((len(T), 3)), np.zeros((len(T), 3))
        for i, (c, n, o) in enumerate(self.tex):
            s = self.m[T] == i
            if s.any():
                x, y = (U[s, 0] % 1).astype(np.float32), ((1 - U[s, 1]) % 1).astype(np.float32)
                sm_ = lambda t: cv2.remap(t, (x * t.shape[1] - 0.5)[None], (y * t.shape[0] - 0.5)[None], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0, :, 2::-1].astype(np.float32) / 255 if s.sum() < 32000 else np.concatenate([  # noqa: E731
                    cv2.remap(t, (x[q:q + 30000] * t.shape[1] - 0.5)[None], (y[q:q + 30000] * t.shape[0] - 0.5)[None], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0, :, 2::-1] for q in range(0, len(x), 30000)]).astype(np.float32) / 255
                col[s], nm[s], orm[s] = lin(sm_(c)), sm_(n) * 2 - 1, sm_(o)
        Vw = unit(eye - P)
        fl = np.sign((N * Vw).sum(1, keepdims=True) + 1e-9)
        if not raw:
            N = unit(Tn * nm[:, :1] + Bn * nm[:, 1:2] + N * nm[:, 2:3])
        N = N * fl
        N = unit(N + Vw * np.maximum(0, 0.05 - (N * Vw).sum(1, keepdims=True)))
        ro, met = np.clip(orm[:, 1:2], 0.05, 1), orm[:, 2:3]
        f0 = 0.035 * (1 - met) + col * met
        nl, nv, H = np.maximum(N @ L, 0)[:, None], np.maximum((N * Vw).sum(1), 0.02)[:, None], unit(L + Vw)
        nh, vh = np.maximum((N * H).sum(1), 0)[:, None], np.maximum((Vw * H).sum(1), 0)[:, None]
        a2 = ro ** 4
        spec = a2 / (np.pi * (nh ** 2 * (a2 - 1) + 1) ** 2) * 0.25 / np.maximum((nl * (1 - ro / 2) + ro / 2) * (nv * (1 - ro / 2) + ro / 2), 1e-3) * (f0 + (1 - f0) * (1 - vh) ** 5)
        sh = lit(P + self.n[F].mean(1) * fl * 0.0006)[:, None]
        w_ = 0.5 + 0.5 * N[:, 2:]
        amb = (np.array([0.16, 0.17, 0.11]) * (1 - w_) + np.array([0.52, 0.58, 0.68]) * w_) * orm[:, :1]
        Rf = 2 * N * (N * Vw).sum(1, keepdims=True) - Vw
        env = sky(Rf) * (1 - ro) ** 1.2 * (f0 + (np.maximum(1 - ro, f0) - f0) * (1 - nv) ** 5)
        out = col * (1 - met) * (amb + sh * nl * np.array([1.9, 1.78, 1.55]) * 0.75) + spec * nl * sh * 5 + env * 0.9
        im[k] = out if not raw else col
        if not raw:
            im = im * 0.95
            im = im * (1 + im / 6.0) / (1 + im * 0.72)                                            # a soft shoulder
        im = cv2.resize(im, (w // ss, h // ss), interpolation=cv2.INTER_AREA)
        return (np.clip(np.where(im <= 0.0031308, im * 12.92, 1.055 * np.maximum(im, 1e-9) ** (1 / 2.4) - 0.055), 0, 1) * 255).astype(np.uint8)


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = {}
    for k, n in (("--w", 1), ("--lens", 1), ("--sun", 2), ("--ground", 1)):
        if k in a:
            i = a.index(k)
            v = [float(q) if q != "none" else None for q in a[i + 1:i + 1 + n]]
            opt[k[2:]] = v[0] if n == 1 else v
            del a[i:i + 1 + n]
    if "--raw" in a:
        opt["raw"] = True
        a.remove("--raw")
    if "w" in opt:
        opt["w"] = int(opt["w"])
    s = Scene(a[1].split("+"))
    q = list(map(float, a[2:]))
    ims = [s.shade(q[i], q[i + 1], q[i + 2], q[i + 3:i + 6], **opt) for i in range(0, len(q), 6)]
    c = 2 if len(ims) in (2, 4) else min(3, len(ims))
    ims += [np.full_like(ims[0], 255)] * (-len(ims) % c)
    cv2.imwrite(a[0], np.concatenate([np.concatenate(ims[i:i + c], 1) for i in range(0, len(ims), c)])[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 92])

"""A photographed spread wing as geometry: a thick, rounded arm and covert shell in front, every flight feather its own curved strip behind it.

At rest shell and strips show the same photograph at the same place, so no edge can be seen between them; when the game bends the wing, the feathers
slide over one another as real ones do. Top faces carry the picture from above, bottom faces the one from below."""
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d, map_coordinates

import wingphoto as WP


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def pl(tab, x):
    t = np.array(tab, float)
    return PchipInterpolator(t[:, 0], t[:, 1], extrapolate=True)(np.clip(x, t[0, 0], t[-1, 0]))


class Mesh:
    def __init__(self):
        self.v, self.n, self.uv, self.f, self.m, self.w, self.tag, self.k = [], [], [], [], [], [], [], 0

    def add(self, v, uv, f, mat, w, tag=0, n=None):
        v, f = np.asarray(v, float).reshape(-1, 3), np.asarray(f, int).reshape(-1, 3)
        if n is None:
            n = np.zeros_like(v)
            fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
            for c in range(3):
                np.add.at(n, f[:, c], fn)
        else:                                                                   # faces turned the way the normals point
            fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
            bad = (fn * np.asarray(n, float).reshape(-1, 3)[f].sum(1)).sum(1) < 0
            f = np.where(bad[:, None], f[:, ::-1], f)
        self.v.append(v), self.n.append(unit(np.asarray(n, float).reshape(-1, 3))), self.uv.append(np.asarray(uv, float).reshape(-1, 2)), self.f.append(f + self.k)
        self.m.append(np.full(len(f), mat)), self.w.append({k: np.broadcast_to(np.asarray(a, float), (len(v),)) for k, a in dict(w).items()}), self.tag.append(np.full(len(v), tag))
        self.k += len(v)

    def merge(self, o, move=lambda v: v, turn=lambda n: n):
        """Another mesh's parts, moved; its bones do not count."""
        for i in range(len(o.v)):
            self.v.append(move(o.v[i])), self.n.append(turn(o.n[i])), self.uv.append(o.uv[i]), self.f.append(o.f[i] + self.k), self.m.append(o.m[i])
            self.w.append({"root": np.ones(len(o.v[i]))}), self.tag.append(o.tag[i])
        self.k += o.k

    def save(self, path, mats, tex, rig=None, bones=None):
        import json
        v, n, uv, f, m = (np.concatenate(a) for a in (self.v, self.n, self.uv, self.f, self.m))
        c = v[f]
        ok = np.linalg.norm(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), axis=1) > 1e-9
        f, m = f[ok], m[ok]
        names = bones or sorted({k for w in self.w for k in w})
        W = np.zeros((len(v), len(names)), np.float32)
        o = 0
        for w in self.w:
            for k, a in w.items():
                W[o:o + len(a), names.index(k)] += a
            o += len(next(iter(w.values()))) if w else 0
        top = np.sort(W, 1)[:, -4:-3] if len(names) > 4 else 0                  # at most four bones to a vertex
        W = np.where(W >= np.maximum(top, 0.004), W, 0)
        W /= np.maximum(W.sum(1, keepdims=True), 1e-6)
        np.savez(path, v=v.astype(np.float32), n=n.astype(np.float32), uv=uv.astype(np.float32), f=f.astype(np.int32), m=m.astype(np.int32), W=W, tag=np.concatenate(self.tag),
                 meta=json.dumps(dict(mats=mats, tex=tex, bones=names, **(dict(rig=rig) if rig else {}))))
        return len(f)


def quads(nr, nc, flip=False):
    a = np.arange(nr * nc).reshape(nr, nc)
    q = np.stack([a[:-1, :-1], a[1:, :-1], a[1:, 1:], a[:-1, 1:]], -1).reshape(-1, 4)
    f = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    return f[:, ::-1] if flip else f


def naca(c):
    """Half thickness of a blunt-nosed section, 1 at its thickest (about 0.3), 0 at the end."""
    c = np.clip(c, 0, 1)
    return (0.2969 * np.sqrt(c) - 0.1260 * c - 0.3516 * c ** 2 + 0.2843 * c ** 3 - 0.1036 * c ** 4) / 0.10003


class Wing:
    """spec: wingspec.WINGS[sp]["mesh"]; everything photographed is in the upper picture's view px, everything built in metres (left wing)."""

    def __init__(self, sp, g, J, atlas=4096, y0=0):
        z = np.load(WP.os.path.join(WP.C, sp + "_wing.npz"))
        self.al = z["al"].astype(np.float32) / 255
        x0, y0_, s, s1 = z["frame"]
        self.pic = lambda p: (np.asarray(p, float) * s1 - [x0, y0_]) * s      # noqa: E731  view px -> picture px
        self.unpic = lambda q: (np.asarray(q, float) / s + [x0, y0_]) / s1    # noqa: E731
        self.g, self.J, self.S, self.y0 = g, J, atlas, y0
        self.H, self.W = self.al.shape
        # leading edge from the cut-out
        px = np.arange(0, self.W, 8)
        top = np.array([np.argmax(self.al[:, i] > 0.5) for i in px], float)
        a, b = g["lead"]                                                      # where the leading edge is trusted (view px); beyond it runs on straight
        a, b = self.pic((a, 0))[0], self.pic((b, 0))[0]
        k = (px > a) & (px < b)
        t = np.interp(px, px[k], top[k])
        i0, i1 = np.nonzero(k)[0][[0, -1]]
        t = np.maximum(t, np.minimum.accumulate(t[::1]) * 0)
        from scipy.ndimage import median_filter
        t = median_filter(t, 15)
        for e, lo in ((i0, True), (i1, False)):
            sl = np.polyfit(px[e:e + 12] if lo else px[e - 12:e], t[e:e + 12] if lo else t[e - 12:e], 1)[0]
            if lo:
                t[:e] = t[e] + (g.get("root_slope", sl)) * (px[:e] - px[e])
            else:
                t[e:] = t[e] + sl * (px[e:] - px[e])
        t = gaussian_filter1d(t, 5, mode="nearest") + 0.0022 * self.W          # a little inside, so that the edge of the shell is feather everywhere
        self._le = lambda q: np.interp(q, px, t)  # noqa: E731
        bot = np.array([self.H - 1 - np.argmax(self.al[::-1, i] > 0.5) for i in px], float)
        bot = gaussian_filter1d(median_filter(bot, 41), 20)
        self._te = lambda q: np.interp(q, px, bot)  # noqa: E731

    # ---- photograph -> wing plane
    def place(self, q):
        """Picture px -> x, y (m), chord fraction, chord (m)."""
        v = self.unpic(q)
        y = pl(self.g["span"], v[..., 0])
        le = self._le(q[..., 0])
        sc = pl(self.g["scale"], v[..., 0])                                   # m per view px along the chord
        x = pl(self.g["front"], y) - (q[..., 1] - le) / (self.pic((0, 1.0))[1] - self.pic((0, 0.0))[1]) * sc
        ch = np.maximum(self._te(q[..., 0]) - le, 30)
        if "warp" in self.g:
            x, y = self.g["warp"](x, y)
        return x, y, (q[..., 1] - le) / ch, ch / (self.pic((0, 1.0))[1] - self.pic((0, 0.0))[1]) * sc

    def mid(self, y, c, ch):
        """Height of the camber line."""
        p = 0.33
        c = np.clip(c, -0.05, 1.3)
        f = np.where(c < p, (2 * p * c - c * c) / p ** 2, ((1 - 2 * p) + 2 * p * c - c * c) / (1 - p) ** 2)
        return pl(self.g["z"], y) + pl(self.g["camber"], y) * ch * np.maximum(f, -0.25) - pl(self.g.get("wash", [(0, 0), (1, 0)]), y) * ch * np.clip(c, 0, 1.2)

    def uv(self, q, low=False):
        return np.stack([np.clip(q[..., 0], 1, self.W - 2) / self.S, 1 - (np.clip(q[..., 1], 1, self.H - 2) + self.y0 + (self.H if low else 0)) / self.S], -1)

    def weights(self, ay, side, tip=None, share=1.0):
        J = self.J
        s = "l" if side > 0 else "r"
        w = J["w"] * share
        f0, f1, f2 = smooth(*J["root"], ay), smooth(J["elbow"] - w, J["elbow"] + w, ay), smooth(J["wrist"] - w, J["wrist"] + w, ay)
        t = ay if tip is None else tip
        f3 = smooth(J["prim"] - 1.6 * J["w"], J["prim"] + 1.6 * J["w"], t)
        return {"chest": 1 - f0, "humerus_" + s: f0 * (1 - f1), "forearm_" + s: f0 * f1 * (1 - f2), "hand_" + s: f0 * f2 * (1 - f3), "primaries_" + s: f0 * f2 * f3}

    # ---- arm and coverts
    def shell(self, mb, side, ns=60, nc=14, mat=0):
        g = self.g
        a, b = g["shell"]
        t = np.linspace(0, 1, ns)
        vx = a + (b - a) * (t + g.get("bias", 0.12) * t * (1 - t))
        cov = pl(g["cover"], vx)
        qx = self.pic(np.stack([vx, cov], 1))
        le = self._le(qx[:, 0])
        c = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0, 1, nc) ** 0.92)         # close rows round the nose
        c[0], c[-1] = 0, 1
        T = pl(g["thick"], pl(g["span"], vx))
        depth = (qx[:, 1] - le)
        sec = naca(c)
        rows = []
        for sgn in (1, -1):
            L = np.zeros((ns, nc))
            for i in range(ns):                                               # the picture runs along the skin, not along the plan, round the nose
                L_m = depth[i] * pl(g["scale"], vx[i:i + 1])[0] / (self.pic((0, 1.0))[1] - self.pic((0, 0.0))[1])
                h = T[i] * sec * (1 if sgn > 0 else g.get("belly", 0.72))
                arc = np.concatenate([[0], np.cumsum(np.hypot(np.diff(c) * L_m, np.diff(h)))])
                k = np.searchsorted(c, 0.45)
                u = np.where(np.arange(nc) <= k, c[k] * arc / arc[k], c)
                L[i] = u
            q = np.stack([np.repeat(qx[:, :1], nc, 1), le[:, None] + depth[:, None] * c[None]], -1)
            tq = np.stack([q[..., 0], le[:, None] + depth[:, None] * L], -1)
            x, y, cf, ch = self.place(q)
            zc = self.mid(y, cf, ch)
            off = T[:, None] * sec[None] * (1 if sgn > 0 else -g.get("belly", 0.72)) + sgn * g.get("lift", 0.0010) * smooth(0, 0.1, c)[None]
            P = np.stack([x, side * y, zc + off], -1)
            rows.append((P, self.uv(tq, sgn < 0), sgn))
        if "fair" in g:                                                       # the root runs on into the shoulder: same section, mirrored picture
            F, nf = g["fair"], max(2, ns // 9)
            t = np.linspace(1, 0, nf + 1)[:-1, None]
            new = []
            for P, uv, sgn in rows:
                p0 = P[0]
                e = np.stack([p0[None, :, 0] + F.get("fwd", 0.02) * t ** 1.5 * (1 - c[None]) - F.get("aft", 0.0) * t * c[None], side * (np.abs(p0[None, :, 1]) * (1 - t) + F["y"] * t),
                              p0[None, :, 2] - F["down"] * t ** 1.4 - sgn * t * T[0] * 0.25 * sec[None]], -1)
                k = np.interp(t[:, 0] * F.get("px", 90), vx - vx[0], np.arange(ns))
                i = np.clip(k.astype(int), 0, ns - 2)
                fr = (k - i)[:, None, None]
                new.append((np.concatenate([e, P]), np.concatenate([uv[i] * (1 - fr) + uv[i + 1] * fr, uv]), sgn))
            rows, ns = new, ns + nf
        for P, uv, sgn in rows:
            n = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))
            n = unit(n) * (1 if side > 0 else -1)
            n = n * np.sign((n[..., 2].mean() or 1)) * sgn
            nose = smooth(0.06, 0.0, c)[None, :, None]                        # both halves meet with one normal
            f = unit(np.gradient(P, axis=0))
            fw = unit(np.stack([np.ones(P.shape[:2]), np.zeros(P.shape[:2]), np.zeros(P.shape[:2])], -1))
            fw = unit(fw - f * (fw * f).sum(-1, keepdims=True))
            n = unit(n * (1 - nose) + fw * nose)
            mb.add(P, uv, quads(ns, nc, (side > 0) == (sgn > 0)), mat, self.weights(np.abs(P[..., 1]).ravel(), side), 1 if side > 0 else 2, n)

    # ---- flight feathers
    def bound(self, i, v):
        """Boundary i between two feathers at v: 0 root, 1 where they part, up to 1.4 beyond the tips (picture px)."""
        base, mid, end, out = (self.pic(p) for p in self.B[i])
        v = np.asarray(v, float)[:, None]
        w = np.clip(v, 0, 1)
        p = (1 - w) ** 2 * base + 2 * w * (1 - w) * (2 * mid - 0.5 * base - 0.5 * end) + w ** 2 * end
        return p + np.clip(v - 1, 0, 1) / 0.4 * (out - end)

    def feathers(self, mb, side, nv=9, nu=3, mat=0, over=0.16, low=True):
        g = self.g
        self.B = [tuple(np.array(p, float) for p in (b if len(b) == 4 else (b[0], (np.array(b[0]) + np.array(b[1])) / 2, b[1], b[2]))) for b in g["bounds"]]
        n = len(self.B) - 1
        rng = np.random.default_rng(5)
        for i in range(n):
            vv = np.linspace(0, 1.4, 57)
            a, b = self.bound(i, vv), self.bound(i + 1, vv)
            k = np.linspace(0, 1, 9)[None, :, None]
            r = a[:, None] * (1 - k) + b[:, None] * k
            hit = map_coordinates(self.al, [r[..., 1], r[..., 0]], order=1, cval=0).max(1) > 0.35
            last = min(np.nonzero(hit)[0].max() + 2, 56) if hit.any() else 0
            if last < 8:
                continue
            v = np.linspace(0, 1, nv) ** 0.95 * vv[last]
            a, b = self.bound(i, v), self.bound(i + 1, v)
            wide = smooth(0.0, 0.25, v)[:, None, None]
            u = np.linspace(-over, 1 + over, nu)[None, :, None]
            part = smooth(1.0, 1.15, v)[:, None, None]                        # beyond the notch each keeps to its own side of the slot
            u = u * (1 - part) + np.clip(u, -0.02, 1.02) * part
            q = a[:, None] * (1 - u) + b[:, None] * u
            x, y, c, ch = self.place(q)
            zc = self.mid(y, c, ch)
            yb = float(np.abs(y[0]).mean())
            if "long" in g:                                                   # another species' proportions: this feather longer or shorter from its base
                k_ = 1 + (pl(g["long"], np.array([i / (n - 1)]))[0] - 1) * np.clip(v[:, None], 0, 1)
                x, y, zc = (a_[:1].mean(1, keepdims=True) + (a_ - a_[:1].mean(1, keepdims=True)) * k_ for a_ in (x, y, zc))
            w_ = np.linalg.norm(np.stack([x[:, -1] - x[:, 0], y[:, -1] - y[:, 0]], -1), axis=-1)[:, None]
            f = i / (n - 1)
            uu = (u[..., 0] - 0.5) * 2
            pr = smooth(self.J["wrist"] * 0.96, self.J["prim"], yb)
            # each vane: a shallow arch across, its leading edge tucked under the next one outwards; the outer primaries bow up and sweep
            z = zc + g.get("roll", 0.05) * w_ * uu * 0.5 * wide[..., 0] + g.get("arch", 0.06) * w_ * (1 - uu ** 2) * wide[..., 0]
            z += pr * g.get("bow", 0.02) * np.clip(v[:, None] / 1.3, 0, 1) ** 2.4 * (0.6 + 0.8 * f) + rng.normal(0, g.get("jit", 0.0015)) * v[:, None]
            tipy = np.abs(y).ravel()
            w = self.weights(np.full(q[..., 0].size, yb), side, tipy if yb > self.J["wrist"] else None, g.get("share", 2.4))
            th = g.get("vane", 0.0009)
            for sgn in ((1, -1) if low else (1,)):
                P = np.stack([x, side * y, z + sgn * th * 0.5], -1)
                N = unit(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)))
                N *= np.sign(N[..., 2:].mean()) * sgn
                mb.add(P, self.uv(q, sgn < 0), quads(len(v), nu, (side > 0) != (sgn > 0)), mat, w, 1 if side > 0 else 2, N)

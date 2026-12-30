"""A photographed spread wing as geometry: a thick, rounded arm and covert shell in front, every flight feather its own curved strip behind it.

At rest shell and strips show the same photograph at the same place, so no edge can be seen between them; when the game bends the wing, the feathers
slide over one another as real ones do. The photograph gives every flight feather its colour, the outline is drawn whole again (museum wings are worn). Top faces carry the picture from above, bottom faces the one from below."""
import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d, map_coordinates, median_filter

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
        self.vane, self.gap = min(g.get("vane", 0.0009), 0.0008, 0.0012 * g["span"][-1][1]), g.get("gap", 0.00050 * g["span"][-1][1])      # thickness of a feather's two faces; air between two layers
        self.deep = g.get("cover_max", float(np.median(pl(g["cover"], np.linspace(*g["shell"], 100)))) + 70)     # no deeper: the long tertials lie open
        self.read()
        vx = np.linspace(g["shell"][0], g["shell"][1] + g.get("run", 190), 200)
        self.Hs = int(min(self.pic(np.stack([vx, self.cov(vx)], 1))[:, 1].max() + 0.050 * self.W, self.H))                       # how much of the photograph the arm needs
        self.ss, self.Ht = 1.0, self.Hs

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

    def cov(self, vx):
        """Where the coverts end (view px); near the tip the line runs up to the leading edge, so that the shell ends in nothing."""
        g = self.g
        b = g["shell"][1]
        c = np.minimum(pl(g["cover"], np.minimum(vx, b)), self.deep)
        x = np.asarray(vx, float)
        le = self.unpic(np.stack([self.pic(np.stack([x, 0 * x], -1))[..., 0], self._le(self.pic(np.stack([x, 0 * x], -1))[..., 0])], -1))[..., 1]
        k = np.clip((x - b) / g.get("run", 190), 0, 1)
        return c * (1 - k) + (le + 14) * k

    def bowed(self, q, fi=0.5):
        """The hand bends up under load, from where the arm ends to the tips; the leading feathers most."""
        b = self.g["shell"][1]
        a = np.clip((self.unpic(q)[..., 0] - b + 60) / (1960 - b), 0, 1.1)
        return self.g.get("bow", 0.02) * a ** 2.2 * (1 + (0.8 * fi - 0.4) * np.minimum(a * 1.5, 1))

    def uv(self, q, low=False):
        s = self.ss
        return np.stack([np.clip(q[..., 0], 1, self.W - 2) * s / self.S, 1 - (np.clip(q[..., 1], 1, self.Hs - 2) * s + (self.Ht if low else 0)) / self.S], -1)

    def weights(self, ay, side, tip=None, share=1.0):
        J = self.J
        s = "l" if side > 0 else "r"
        w = J["w"] * share
        f0, f1, f2 = smooth(*J["root"], ay), smooth(J["elbow"] - w, J["elbow"] + w, ay), smooth(J["wrist"] - w, J["wrist"] + w, ay)
        t = ay if tip is None else tip
        f3 = smooth(J["prim"] - 1.6 * J["w"], J["prim"] + 1.6 * J["w"], t)
        return {"chest": 1 - f0, "humerus_" + s: f0 * (1 - f1), "forearm_" + s: f0 * f1 * (1 - f2), "hand_" + s: f0 * f2 * (1 - f3), "primaries_" + s: f0 * f2 * f3}

    def strip_weights(self, f, side, tipy):
        """How a flight feather hangs on the bones: by its root alone, so that it stays whole."""
        n = np.size(tipy)
        w = self.weights(np.full(n, f["yb"]), side, np.ravel(tipy) if f["yb"] > self.J["wrist"] else None, self.g.get("share", 2.4))
        return w

    # ---- what each flight feather looks like
    def bound(self, i, v):
        """Boundary i between two feathers at v (any shape): 0 root, 1 where they part, up to 1.4 beyond the tips (picture px). The last one is the leading edge itself."""
        b, m, e, o = (self.pic(p) for p in self.B[i])
        w = np.clip(v, 0, 1)[..., None]
        p = (1 - w) ** 2 * b + 2 * w * (1 - w) * (2 * m - 0.5 * b - 0.5 * e) + w ** 2 * e
        if i == len(self.B) - 1 and self.edge is not None:
            p[..., 1] = np.interp(p[..., 0], np.arange(self.W), self.edge)
        return p + (np.clip(v - 1, 0, 1) / 0.4)[..., None] * (o - e)

    def rib(self, i, v, u):
        """v (n,), u (n, m) -> picture px (n, m, 2)."""
        v = np.asarray(v, float)
        a, b = self.bound(i, v)[:, None], self.bound(i + 1, v)[:, None]
        return a * (1 - u[..., None]) + b * u[..., None]

    def read(self):
        """Length and outline of every feather from the photograph, freed of wear: tips in one line, edges smooth."""
        g = self.g
        self.B = [tuple(np.array(p, float) for p in (b if len(b) == 4 else (b[0], (np.array(b[0]) + np.array(b[1])) / 2, b[1], b[2]))) for b in g["bounds"]]
        n = len(self.B) - 1
        ax = np.arange(self.W)
        top = np.where(self.al.max(0) > 0.5, np.argmax(self.al > 0.5, 0), np.nan)
        top = np.where(np.isnan(top) | (ax < self.pic((g["lead"][1], 0))[0]), self._le(ax), top)
        self.edge = top = gaussian_filter1d(median_filter(top, 61), 12) + 2
        old = self.B[-1]                                                      # the first primary's outer edge is the leading edge itself
        edge = [self.unpic(np.array([p[0], np.interp(p[0], ax, top)])) for p in (self.pic(q) for q in old[:3])]
        self.B[-1] = (*edge, old[3] + (edge[2] - old[2]))
        vv, uu = np.linspace(0, 1.4, 141), np.linspace(0.02, 0.98, 25)
        F = []
        for i in range(n):
            A = map_coordinates(self.al, [(q := self.rib(i, vv, np.repeat(uu[None], len(vv), 0)))[..., 1], q[..., 0]], order=1, cval=0)
            in_ = A > 0.5
            ve = np.array([vv[np.nonzero(in_[:, k])[0].max()] if in_[:, k].any() else 0.0 for k in range(len(uu))])       # last feather on each line along the shaft
            m = in_[:, 6:19].mean(1)
            last = np.nonzero(m > 0.35)[0]
            x, y, _, _ = self.place(self.rib(i, vv[:1], np.full((1, 1), 0.5)))
            F.append(dict(i=i, A=A, ve=ve, tip=vv[last.max()] if len(last) else 0.6, yb=float(np.abs(y).mean())))
        # secondaries and tertials: one gently scalloped line
        tip = np.array([f["tip"] for f in F])
        sec = np.array([f["yb"] < self.J["wrist"] for f in F])
        k = int(sec.sum())
        self.nsec = k
        if k > 3:
            t = tip[:k].copy()
            t = np.maximum(median_filter(t, 5, mode="nearest"), np.minimum(t, 1.10))
            tip[:k] = gaussian_filter1d(t, 1.6, mode="nearest") + 0.012
        p = tip[k:]
        if len(p) > 3:
            tip[k:] = np.maximum(p, gaussian_filter1d(p, 1.0, mode="nearest"))
        yt = np.array([self.rib(i, np.array([t]), np.full((1, 1), 0.5))[0, 0, 1] for i, t in enumerate(tip)])
        if 3 < k < n - 3:
            ys = gaussian_filter1d(yt, 1.5, mode="nearest")
            w = np.exp(-((np.arange(n) - k + 0.5) / 2.2) ** 2)
            yt = yt * (1 - w) + ys * w
            for i in range(max(0, k - 5), min(n, k + 5)):
                yl = self.rib(i, vv, np.full((len(vv), 1), 0.5))[:, 0, 1]
                if yl[-1] > yl[0]:
                    tip[i] = np.interp(yt[i], yl, vv)
        for f, t in zip(F, tip):
            i = f["i"]
            q = self.rib(i, vv, np.full((len(vv), 1), 0.5))[:, 0]
            in_front = q[:, 1] < self.pic(np.stack([(u_ := self.unpic(q))[:, 0], self.cov(u_[:, 0])], -1))[:, 1]
            f["vc"] = float(vv[np.nonzero(in_front)[0].max()]) if in_front.any() else 0.0
            if i == n - 1:                                                        # along the leading edge the cover line says nothing: like its neighbour
                f["vc"] = min(f["vc"], F[i - 1]["vc"])
            f["vt"] = float(max(t, f["vc"] + 0.2))
            f["v0"] = max(0.0, f["vc"] - 0.34 * (f["vt"] - f["vc"]))
            f["px"] = float(np.linalg.norm(np.diff(self.rib(i, np.linspace(f["v0"], f["vt"], 30), np.full((30, 1), 0.5))[:, 0], axis=0), axis=1).sum())
            w = self.rib(i, np.array([0.8]), np.array([[0.0, 1.0]]))[0]
            f["wpx"] = float(max(np.linalg.norm(w[1] - w[0]), 0.35 * np.linalg.norm(np.diff(self.rib(i, np.array([1.0]), np.array([[0.0, 1.0]]))[0], axis=0))))
            # where the finger of an outer primary stands free: its own two edges, smoothed
            A = f["A"] > 0.5
            lo = np.array([uu[np.argmax(r)] if r.any() else np.nan for r in A])
            hi = np.array([uu[len(uu) - 1 - np.argmax(r[::-1])] if r.any() else np.nan for r in A])
            for a, d in ((lo, 0.0), (hi, 1.0)):
                bad = np.isnan(a) | (vv > f["ve"].max())
                a[bad] = np.nan
                ok = np.nonzero(~np.isnan(a))[0]
                a[:] = np.interp(np.arange(len(a)), ok, a[ok]) if len(ok) else d
                a[:] = gaussian_filter1d(median_filter(a, 11, mode="nearest"), 4, mode="nearest")
            fr = np.zeros(len(vv)) if i < k else smooth(0.55, 0.9, vv)
            f["lo"] = lo * fr
            f["hi"] = hi * fr + (1 - fr) * 1
            f["free"] = (gaussian_filter1d((lo > 0.10).astype(float) * fr, 3), gaussian_filter1d((hi < 0.90).astype(float) * fr, 3))
            # to where the vane is sound: one smooth line over its width, on the safe side of every notch
            e = np.minimum(f["ve"], f["vt"] + 0.05)
            e = np.maximum(e, np.percentile(e, 50) - 0.12)
            c_ = np.polyfit(uu, e, 2)
            f["ve"] = np.polyval(c_, uu) - max(0.0, np.percentile(np.polyval(c_, uu) - e, 80))
        self.F, self.vv, self.uu = F, vv, uu
        # how the ends of the coverts must move with the feathers under them
        self.edge_x = np.array([self.rib(f["i"], np.array([f["vc"]]), np.full((1, 1), 0.5))[0, 0, 0] for f in F])
        return F

    OVER = 0.16

    def feather_picture(self, f, im, h, w, seed=0):
        """One feather straightened out, root at the top: colour from the photograph, outline clean, a split here and there."""
        rng = np.random.default_rng(1000 + 17 * f["i"] + seed)
        t, u = (np.arange(h) + 0.5) / h, ((np.arange(w) + 0.5) / w) * (1 + 2 * self.OVER) - self.OVER
        v = f["v0"] + t * (f["vt"] - f["v0"])
        U = np.repeat(u[None], h, 0)
        ur = np.where(U < 0.03, 0.06 - U, np.where(U > 0.97, 1.94 - U, U))      # past its own edge the feather goes on as its own mirror image, not as its neighbour
        lo, hi = np.interp(v, self.vv, f["lo"])[:, None], np.interp(v, self.vv, f["hi"])[:, None]
        ur = np.clip(ur, lo + 0.05, hi - 0.05)
        ve = np.interp(ur, self.uu, f["ve"]) - 0.015
        vs = np.repeat(v[:, None], w, 1)
        k0 = 0.70
        a = np.maximum(ve * k0, f["vc"])
        b = np.maximum(f["vt"], ve)
        vs = np.where((vs > a) & (ve < b), a + (vs - a) * np.maximum(ve - a, 0.02) / np.maximum(b - a, 0.02), vs)     # the worn end is stretched to the whole one
        q = self.rib_grid(f["i"], vs, ur)
        c = cv2.remap(im, q[..., 0].astype(np.float32), q[..., 1].astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        # outline
        fl, fh = np.interp(v, self.vv, f["free"][0])[:, None], np.interp(v, self.vv, f["free"][1])[:, None]
        L = lo * fl + (-self.OVER - 0.02) * (1 - fl)
        H = hi * fh + (1 + self.OVER + 0.02) * (1 - fh)
        if f["i"] == len(self.F) - 1:
            H = np.minimum(H, 1.0)
        free = np.maximum(fl, fh).max() > 0.3
        cw = f["wpx"] * (1 + 2 * self.OVER)                                      # px of the photograph across the cell
        y_ = (1 - t)[:, None] * f["px"]                                          # px back from the tip
        x0 = 0.5 * (np.interp(f["vt"] - 0.05, self.vv, f["lo"] * (f["free"][0] > .5) - self.OVER * (f["free"][0] <= .5)) + np.interp(f["vt"] - 0.05, self.vv, f["hi"] * (f["free"][1] > .5) + (1 + self.OVER) * (f["free"][1] <= .5)))
        half = max(0.5 * (np.interp(f["vt"] - 0.05, self.vv, f["hi"]) - np.interp(f["vt"] - 0.05, self.vv, f["lo"])) + (0 if free else self.OVER), 0.2)
        s = np.clip(np.abs(U - x0) / half, 0, 1)
        r = self.g.get("tip_free" if free else "tip", (1.25, 2.0) if free else (0.42, 2.4))
        depth = r[0] * half * f["wpx"] * (1 - (1 - s ** r[1]) ** (1 / r[1]))
        jag = gaussian_filter1d(rng.normal(size=w), 1.2) * 0.010 * f["wpx"]
        d = np.minimum(y_ - depth - 2 + jag[None], np.minimum(U - L, H - U) * f["wpx"])
        if not free and rng.random() < self.g.get("split", 0.22):
            for _ in range(rng.integers(1, 3)):
                e = rng.choice([-1, 1])
                y0 = rng.uniform(0.7, 1.7) * f["wpx"]
                xe = (U - x0) * e * f["wpx"]                                     # out from the shaft, px
                g_ = np.abs(y_ - y0 + 0.9 * (xe - half * f["wpx"]))              # along the barbs, which point to the tip
                into = np.clip((xe - 0.45 * half * f["wpx"]) / (0.55 * half * f["wpx"]), 0, 1)
                d = np.minimum(d, g_ - 0.035 * f["wpx"] * into + 9 * (into <= 0))
        al = np.clip(d / max(1.5, 1.5 * f["px"] / h) + 0.5, 0, 1).astype(np.float32)
        return np.clip(c, 0, 1), al

    def rib_grid(self, i, v, u):
        v = np.asarray(v, float)
        return self.bound(i, v) * (1 - u[..., None]) + self.bound(i + 1, v) * u[..., None]

    # ---- arm and coverts
    def shell(self, mb, side, ns=60, nc=14, mat=0):
        """The arm: thick in front, thinning out behind until it lies flush on the flight feathers; its hind edge hangs on the same bones as they do."""
        g = self.g
        a, b = g["shell"]
        b = b + g.get("run", 190)
        t = np.linspace(0, 1, ns)
        vx = a + (b - a) * (t + g.get("bias", 0.12) * t * (1 - t))
        qx = self.pic(np.stack([vx, self.cov(vx)], 1))
        le = self._le(qx[:, 0])
        c = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0, 1, nc) ** 0.92)         # close rows round the nose
        c[0], c[-1] = 0, 1
        T = pl(g["thick"], pl(g["span"], vx)) * smooth(0, 0.06, 1 - t)
        depth = (qx[:, 1] - le)
        sec = naca(c) * (1 - np.clip(c, 0, 1) ** 2.5)
        lift = 0.5 * self.vane + self.gap
        rows = []
        for sgn in (1, -1):
            L = np.zeros((ns, nc))
            for i in range(ns):                                               # the picture runs along the skin, not along the plan, round the nose
                L_m = depth[i] * pl(g["scale"], vx[i:i + 1])[0] / (self.pic((0, 1.0))[1] - self.pic((0, 0.0))[1])
                h = T[i] * sec * (1 if sgn > 0 else g.get("belly", 0.72))
                arc = np.concatenate([[0], np.cumsum(np.hypot(np.diff(c) * L_m, np.diff(h)))])
                k = np.searchsorted(c, 0.45)
                L[i] = np.where(np.arange(nc) <= k, c[k] * arc / max(arc[k], 1e-9), c)
            q = np.stack([np.repeat(qx[:, :1], nc, 1), le[:, None] + depth[:, None] * c[None]], -1)
            tq = np.stack([q[..., 0], le[:, None] + depth[:, None] * L], -1)
            x, y, cf, ch = self.place(q)
            zc = self.mid(y, cf, ch) + self.bowed(q)
            off = T[:, None] * sec[None] * (1 if sgn > 0 else -g.get("belly", 0.72)) + sgn * lift * smooth(0, 0.1, c)[None]
            rows.append((np.stack([x, side * y, zc + off], -1), self.uv(tq, sgn < 0), sgn))
        # weights: in front by the place on the arm, behind as the feathers underneath
        o = np.argsort(self.edge_x)
        keys = ["chest"] + [k + ("_l" if side > 0 else "_r") for k in ("humerus", "forearm", "hand", "primaries")]
        S = []
        for f in (self.F[i] for i in o):
            y = np.abs(self.place(self.rib(f["i"], np.array([f["vc"]]), np.full((1, 1), 0.5)))[1])
            S.append([float(np.ravel(self.strip_weights(f, side, y)[k])[0]) for k in keys])
        S = np.array(S)
        Wr = np.stack([np.interp(qx[:, 0], self.edge_x[o], S[:, j]) for j in range(5)], -1)
        rear = smooth(g.get("hinge", 0.30), 1.0, c)
        Wf = self.weights(np.abs(rows[0][0][..., 1]).ravel(), side)
        Wm = {k: (np.reshape(Wf[k], (ns, nc)) * (1 - rear[None]) + Wr[:, j:j + 1] * rear[None]) for j, k in enumerate(keys)}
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
            Wf = self.weights(np.abs(rows[0][0][:nf, :, 1]).ravel(), side)
            Wm = {k: np.concatenate([np.reshape(Wf[k], (nf, nc)), Wm[k]]) for k in keys}
        for P, uv, sgn in rows:
            n = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))
            n = unit(n) * (1 if side > 0 else -1)
            n = n * np.sign((n[..., 2].mean() or 1)) * sgn
            nose = smooth(0.06, 0.0, c)[None, :, None]                        # both halves meet with one normal
            f = unit(np.gradient(P, axis=0))
            fw = unit(np.stack([np.ones(P.shape[:2]), np.zeros(P.shape[:2]), np.zeros(P.shape[:2])], -1))
            fw = unit(fw - f * (fw * f).sum(-1, keepdims=True))
            n = unit(n * (1 - nose) + fw * nose)
            mb.add(P, uv, quads(ns, nc, (side > 0) == (sgn > 0)), mat, {k: v.ravel() for k, v in Wm.items()}, 1 if side > 0 else 2, n)

    def coverts(self, mb, side, nv=5, nu=5, mat=0, low=True, rows=((0.0, 1.0),)):
        """Greater and primary coverts: a small curved feather over the root of every flight feather, half on the arm, half on the vane. The picture under it is
        drawn out a little towards its tip, so that it ends as a covert ends."""
        g = self.g
        for back, size in rows:
            for f in self.F:
                if f["vc"] <= 0.02:
                    continue
                rng = np.random.default_rng(300 + f["i"] + int(back * 100))
                run = min(f["vt"] - f["vc"], 0.75)
                Lc = g.get("covert", 0.20) * size * run * rng.uniform(0.72, 1.24)
                va, vb = f["vc"] - 1.25 * Lc - back * f["vc"], f["vc"] + Lc - back * f["vc"]
                t = 1 - (1 - np.linspace(0, 1, nv)) ** 1.35
                v = va + t * (vb - va)
                wd = np.clip(1 - np.clip((t - 0.50) / 0.50, 0, 1) ** 2.6, 0, 1) ** 0.5
                wd[-1] = 0.30
                u = 0.5 + np.linspace(-0.74, 0.74, nu)[None] * np.maximum(wd, 0.02)[:, None] + rng.uniform(-0.08, 0.08)
                q = self.rib_grid(f["i"], np.repeat(v[:, None], nu, 1), u)
                if f["i"] == len(self.F) - 1:                                        # nothing stands out before the leading edge
                    u = np.minimum(u, 0.97)
                    q = self.rib_grid(f["i"], np.repeat(v[:, None], nu, 1), u)
                src = self.rib_grid(f["i"], np.repeat((v - 0.75 * Lc * smooth(0.0, 0.7, t))[:, None], nu, 1), u)
                x, y, c, ch = self.place(q)
                w_ = np.linalg.norm(np.stack([x[1, -1] - x[1, 0], y[1, -1] - y[1, 0]]))
                uu = np.linspace(-1, 1, nu)[None]
                vx = self.unpic(q)[..., 0]                                          # on the arm it lies on the arm's own round back
                le_ = self._le(q[..., 0])
                cs = np.clip((q[..., 1] - le_) / np.maximum(self.pic(np.stack([vx, self.cov(vx)], -1))[..., 1] - le_, 20), 0, 1)
                body = pl(g["thick"], pl(g["span"], vx)) * naca(cs) * (1 - cs ** 2.5)
                zc = self.mid(y, c, ch) + self.bowed(q, f["i"] / len(self.F)) + 0.02 * w_ * (1 - uu ** 2) * (smooth(0.2, 0.5, t) * smooth(1.0, 0.6, t))[:, None]
                W = self.strip_weights(f, side, np.abs(y))
                for sgn in ((1, -1) if low else (1,)):
                    z = zc + body * (1 if sgn > 0 else -g.get("belly", 0.72)) + sgn * (0.5 * self.vane + self.gap * (1.0 + 0.45 * smooth(0, 0.25, t)[:, None] - 1.0 * smooth(0.55, 1, t)[:, None] + 0.2 * uu))
                    P = np.stack([x, side * y, z], -1)
                    N = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))
                    N[-1] = N[-2]
                    N = unit(N)
                    N *= np.where((N[..., 2:] * sgn) < 0, -1, 1)
                    mb.add(P, self.uv(src, sgn < 0), quads(nv, nu, (side > 0) != (sgn > 0)), mat, W, 1 if side > 0 else 2, N)

    # ---- flight feathers
    def feathers(self, mb, side, nv=9, nu=3, mat=0, low=True):
        g = self.g
        rng = np.random.default_rng(5)
        n = len(self.F)
        for f in self.F:
            i = f["i"]
            jt = rng.normal(0, g.get("jit", 0.0015))
            t = np.linspace(0, 1, nv) ** 0.95
            v = f["v0"] + t * (f["vt"] - f["v0"])
            u = np.repeat(np.linspace(-self.OVER, 1 + self.OVER, nu)[None], nv, 0)
            q = self.rib_grid(i, np.repeat(v[:, None], nu, 1), u)
            x, y, c, ch = self.place(q)
            fi = i / (n - 1)
            zc = self.mid(y, c, ch) + self.bowed(q, fi)
            if "long" in g:                                                   # another species' proportions: this feather longer or shorter from where it leaves the coverts
                kv = 1 + (pl(g["long"], np.array([i / (n - 1)]))[0] - 1) * smooth(f["vc"], f["vc"] + 0.25, v)[:, None]
                q0 = self.rib_grid(i, np.full((1, nu), f["vc"]), u[:1])
                x0, y0, c0, h0 = self.place(q0)
                z0 = self.mid(y0, c0, h0) + self.bowed(q0, fi)
                x, y, zc = x0 + (x - x0) * kv, y0 + (y - y0) * kv, z0 + (zc - z0) * kv
            w_ = np.linalg.norm(np.stack([x[:, -1] - x[:, 0], y[:, -1] - y[:, 0]], -1), axis=-1)[:, None]
            uu = np.linspace(-1, 1, nu)[None]
            # each vane: a shallow arch across, its leading edge over the next one outwards; flush with the coverts at the root; the outer primaries bow up and sweep
            ramp = smooth(f["vc"] + 0.15 * (f["vt"] - f["vc"]), f["vc"] + 0.75 * (f["vt"] - f["vc"]), v)[:, None]
            along = np.clip((v[:, None] - f["vc"]) / max(1.3 - f["vc"], 0.2), 0, 1.2)
            z = zc + 0.45 * self.gap * uu + ramp * (g.get("roll", 0.05) * w_ * uu * 0.5 + g.get("arch", 0.06) * w_ * (1 - uu ** 2))
            z += jt * along
            w = self.strip_weights(f, side, np.abs(y))
            for sgn in ((1, -1) if low else (1,)):
                P = np.stack([x, side * y, z + sgn * self.vane * 0.5], -1)
                N = unit(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)))
                N *= np.where((N[..., 2:] * sgn) < 0, -1, 1)
                X, Y, cw, chh = f["cell"][0 if sgn > 0 else 1]
                uv = np.stack([(X + 0.5 + (u + self.OVER) / (1 + 2 * self.OVER) * (cw - 1)) / self.S, 1 - (Y + 0.5 + t[:, None] * (chh - 1) + 0 * u) / self.S], -1)
                mb.add(P, uv, quads(nv, nu, (side > 0) != (sgn > 0)), mat, w, 1 if side > 0 else 2, N)

"""The solid of a piece: flows (strata.Outline) + panels + scan relief + contacts, as one function S(p) < 0."""
import numpy as np
import torch

import lib
import strata as X
from geo import DEV, V, Noise, ss

SETS = {  # the rock sets: scan, metres per tile as used here (scan size x enlargement), relief gain on top of the enlargement
    "Sheet": ("marble_cliff_05", 16.0, 1.5), "Jointed": ("marble_cliff_04", 14.0, 1.15), "Block": ("marble_cliff_06", 9.0, 1.7), "Ledge": ("marble_cliff_03", 7.5, 1.7),
    "Rib": ("marble_cliff_01", 6.0, 1.3), "Dark": ("dark_rock_02", 3.0, 1.1), "Tuff": ("rock_face", 3.0, 1.0), "Crag": ("rock_face_03", 8.1, 0.)}
ORDER = list(SETS)


_H = None


def relief(ks, uv_m):
    """Height in metres of the sets' scans at (u, v) in metres. ks: set index per point, or a name."""
    global _H
    if _H is None:
        _H = X.Heights(list(SETS.values()))
    if isinstance(ks, str):
        ks = torch.full((len(uv_m),), ORDER.index(ks), device=DEV)
    return _H(ks, uv_m)


class Rock:
    """flows: dicts bottom-up: set, top (contact height), kind ('lava' | 'tuff'), panels, gain, wob."""
    def __init__(self, rings, shear, flows, seed, dip=(0., 0.), win=None, warp=(.45, .10), extra=None, foot=1.0, zmin=-4., cut=None, topfn=None, closed=False, prism=None, fall=None, master=None, rough=.55, face=None, planes=None, blocky=(.16, .24), faults=()):
        self.O, self.f, self.seed, self.dip, self.win, self.warp = X.Outline(rings, shear), flows, seed, dip, win, warp
        self.face, self.planes, self.blocky, self.faults = face, planes, blocky, faults
        if face:            # where the front of each flow stands at every x: the face is moved back from there
            self.fx0, self.fst = min(r[:, 0].min() for r in rings) - 1, .1
            xs = np.arange(self.fx0, max(r[:, 0].max() for r in rings) + 1, self.fst)
            self.front = X.T(np.stack([front_of(r, xs) for r in rings]))
        self.N = Noise(seed)
        self.wl = X.T(np.array([1 / 9., 1 / 9., 1 / 26.]))        # joints are straight: the warp hardly changes along z
        rng = np.random.default_rng(seed + 5)
        self.off = X.T(rng.uniform(0, 40, (len(flows), 2)))
        self.tops = [q["top"] for q in flows]
        self.zref = X.T(np.array([0.] + self.tops[:-1]) + 0.)
        self.kset = X.T(np.array([ORDER.index(q["set"]) for q in flows]), torch.long)
        self.gain = X.T(np.array([q.get("gain", 1.) for q in flows]))
        self.f_tuff = X.T(np.array([1. if q.get("kind") == "tuff" else 0. for q in flows]))
        # whole tiles round a closed outline: no seam where it meets itself
        ts = [SETS[q["set"]][1] for q in flows]
        self.uscale = X.T(np.array([max(1, round(L / t)) * t / L if closed else 1. for L, t in zip(self.O.L, ts)]))
        self.pan = X.Panels(self.O.L, [q.get("panels") for q in flows], rng)
        self.prism = prism
        self.extra, self.foot, self.zmin, self.cut, self.topfn = extra, foot, zmin, cut, topfn
        a = np.concatenate(rings)
        lo, hi, st = a.min(0) - 3, a.max(0) + 3, .1
        n = np.ceil((hi - lo) / st).astype(int) + 1
        gx, gy = torch.meshgrid(X.T(lo[0] + np.arange(n[0]) * st), X.T(lo[1] + np.arange(n[1]) * st), indexing="ij")
        gx, gy = gx.reshape(-1), gy.reshape(-1)
        g = []
        for k in range(len(flows)):
            g.append(self.contact(k, gx, gy, g))
        self.fall, self.glo, self.gst, self.gn = None, lo, st, n
        self.smooth = g
        self.rough = rough
        rough = [h + relief("Ledge", torch.stack([gx, gy], 1) + 3.3 * k) * self.rough for k, h in enumerate(g)]
        self.C = X.Contacts(lo, st, torch.stack(rough).view(len(flows), *n.tolist()))
        self.Cs = X.Contacts(lo, st, torch.stack(g).view(len(flows), *n.tolist()))
        if fall:
            self.fallen(fall, master if master is not None else rings[-1], gx, gy)

    def fallen(self, q, ring, gx, gy):
        """What the frost has taken off the top: upright joint blocks, each broken off at its own height. q['top'](x, y, d, base, r, K) gives the
        height left standing at a block's site (numpy; 200 = untouched), d = distance in from the outline, base = the top there."""
        size = q.get("size", 3.)
        lo, hi = ring.min(0) - 6, ring.max(0) + 6
        M = X.Outline([ring], [np.zeros_like(ring)])

        def tops(x, y, r):
            z0 = torch.zeros(len(x), device=DEV)
            d = -M(X.T(x), X.T(y), z0, z0)[0]
            i = ((X.T(x) - self.glo[0]) / self.gst).clamp(0, self.gn[0] - 1).long() * int(self.gn[1]) + ((X.T(y) - self.glo[1]) / self.gst).clamp(0, self.gn[1] - 1).long()
            t = q["top"](x, y, d.cpu().numpy(), self.smooth[-1][i].cpu().numpy(), r, self)
            return np.full(len(x), -99.), t
        P = X.Prisms(lo, hi, size, q.get("jit", .85), np.random.default_rng(self.seed + 77), tops)
        self.fall = P
        # the same as a plan map, for the turf and the level charts
        _, c = P(gx, gy, torch.zeros_like(gx))
        self.untouched = self.smooth[-1]
        self.smooth = self.smooth[:-1] + [torch.minimum(self.smooth[-1], P.st.view(-1, 4)[c[:, 0], 3])]

    def fell(self, q, rough=True):
        """Signed distance to what is left standing (warped points), with the scan's relief on the broken faces."""
        z = q[:, 2]
        if rough:
            z = z - relief("Ledge", q[:, :2] + 3.3 * (len(self.f) - 1)) * self.rough
        e, c = self.fall(q[:, 0], q[:, 1], z)
        if not rough:
            return e[:, 0]
        v = self.fall.sites[c[:, 1].clamp(min=0)] - self.fall.sites[c[:, 0]]
        v = torch.where((e[:, 2] < 0)[:, None], v, -v)
        a = torch.floor((torch.atan2(v[:, 1], v[:, 0]) / (2 * np.pi) + 1) * 12 + .5) % 12 / 12 * 2 * np.pi
        uv = torch.stack([-q[:, 0] * torch.sin(a) + q[:, 1] * torch.cos(a) + 5.3 * a, q[:, 2] + 2.7 * a], 1)       # as skin.plane_uv
        f, _ = self.C(q)
        r = relief(self.kset[f], uv) * self.gain[f]
        side = (e[:, 0] - e[:, 2]).abs() > 1e-5            # a broken side, not a broken top
        return e[:, 0] - torch.where(side, r, 0.)

    def warped(self, p):
        a, b = self.warp
        w = torch.stack([self.N.fbm(p * self.wl, 2, 40 + k) for k in range(3)], -1) * a * 2
        w = w + torch.stack([self.N.fbm(p / 1.3, 1, 50 + k) for k in range(3)], -1) * b * 2
        return p + w

    def contact(self, k, x, y, done):
        """Height of the top of flow k."""
        q = self.f[k]
        w = self.win(x, y) if self.win else 1.
        if q.get("kind") == "tuff":       # a soft band of its own uneven thickness on the flow below
            # lenses: up to 2.5 m thick here, pinched out to nothing a few metres on
            return done[k - 1] + (q["thick"] * (.30 + 3.2 * self.N.fbm(V(x * .075, y * .075, k * 9.1), 3, 71)).clamp(max=2.4)).clamp(min=0.)
        if self.topfn and k == len(self.f) - 1:
            return self.topfn(x, y, self)
        nz = self.N.fbm(V(x * .06, y * .06, k * 3.7 + .5), 3, 70) * 2.2
        for fx, sl, th in self.faults:          # small faults: the pile is a metre or two higher on one side
            nz = nz + th * ss(-.15, .15, x - fx - sl * q["top"])
        return q["top"] + self.dip[0] * x + self.dip[1] * y + nz * q.get("wob", .95) * w

    def parts(self, p):
        q = self.warped(p)
        x, y, z = q[:, 0], q[:, 1], q[:, 2]
        f, top = self.C(q)
        zr = z - self.zref[f]
        d, u, seg = self.O(x, y, zr, f)
        o, pid = self.pan(u, zr, f)
        if self.prism:
            m = f == self.prism["flow"]
            i = torch.tensor(np.flatnonzero(m.cpu().numpy()), device=DEV)
            if len(i):
                r = self.prism
                bx, by = r["bend"](z[i]) if r.get("bend") else (0., 0.)
                e, c = r["P"](x[i] + bx, y[i] + by, z[i])
                rn = r["P"].rnd[c[:, 0]]
                # cross joints: each column cut into drums of its own height, a hair out of line
                sp = r.get("drum", (1.1, 3.4))
                h = sp[0] + (sp[1] - sp[0]) * rn[:, 0]
                t = z[i] / h + rn[:, 1] * 7
                k = torch.floor(t)
                dj = torch.minimum(t - k, 1 - t + k) * h
                jit = torch.frac(torch.sin(k * 12.9 + rn[:, 2] * 80.) * 43758.5)
                d[i] = e[:, 0]
                jj = torch.frac(torch.sin(torch.round(t) * 7.13 + rn[:, 3] * 61.) * 24634.6)       # some cross joints gape, most are hairlines
                o[i] = .055 * ss(.075, 0., e[:, 1]) + .045 * jj ** 3 * ss(.05, 0., dj) + (jit - .4) * .035 + .03 * self.N.fbm(torch.stack([x[i], y[i], z[i]], 1) * 1.1, 3, 77)
                pid[i] = (c[:, 0] * 8 + k.long() % 8).to(pid.dtype)
        uv = torch.stack([u * self.uscale[f], z], 1) + self.off[f]
        return x, y, z, f, d, u, seg, o, pid, uv, top

    def snap(self, g, x, y, z):
        """g(x, y, z) as rock follows it: partly block by block (joint blocks of 4 and of 1.7 m), partly as the plane it is."""
        e = g(x, y, z)
        out = e
        for (a, h, salt), w in zip(((4.3, 5.4, 3.), (1.7, 2.1, 8.)), self.blocky):
            if not w:
                continue
            k = torch.floor(z / h + .35 * torch.sin(x * .31 + salt))
            r1, r2 = torch.frac(torch.sin(k * 12.9898 + salt) * 43758.5453).abs(), torch.frac(torch.sin(k * 78.233 + salt) * 24634.6345).abs()
            q = lambda v, r: (torch.floor(v / a + r) + .5 - r) * a
            out = out + w * (g(q(x, r1), q(y, r2), (k + .5) * h) - e)
        return out

    def eroded(self, x, y, z, f, o=0.):
        """Signed distance to what erosion leaves of a wall's front or a stack's flanks (warped points), with the scan's relief on it."""
        s = None
        if self.face:
            i = ((x - self.fx0) / self.fst).clamp(0, self.front.shape[1] - 1).long()
            E = self.snap(lambda a, b, c: self.face(a, b, c, self), x, y, z)
            t = (self.f_tuff[f] * (.2 + 2.6 * self.N.fbm(V(x * .13, z * .05, 3.), 2, 78))).clamp(min=0)      # a soft band is hollowed out unevenly
            a = 1.5 * np.pi                         # looks to -y: chart 9 of 12, as skin.plane_uv
            r = relief(self.kset[f], torch.stack([x + 5.3 * a, z + 2.7 * a], 1)) * self.gain[f]
            s = self.front[f, i] - y + E + t + o - r
        for nx, ny, nz, c, a in (self.planes.q if self.planes else ()):
            g = self.snap(lambda u, v, w: nx * u + ny * v + nz * w - c, x, y, z)
            g = g + 1.3 * self.N.fbm(V(x * .09 + c, y * .09, z * .09), 3, 79) * 2
            r = relief(self.kset[f], torch.stack([-x * np.sin(a) + y * np.cos(a) + 5.3 * a, z + 2.7 * a], 1)) * self.gain[f]
            g = g + .5 * o - r
            s = g if s is None else torch.maximum(s, g)
        return s

    def S(self, p):
        x, y, z, f, d, u, seg, o, pid, uv, top = self.parts(p)
        g = self.gain[f]
        if self.prism:
            g = torch.where(f == self.prism["flow"], 0., g)
        s = d + o - relief(self.kset[f], uv) * g
        # the sea has planed and undercut the foot
        if self.foot:
            n = self.N.fbm(V(u * .07, .3, .1), 2, 60)
            s = s + self.foot * torch.exp(-((z - .8).clamp(min=0) / 1.9) ** 2) * (.5 + 2.2 * n).clamp(min=0)
        if self.face or self.planes:
            s = torch.maximum(s, self.eroded(x, y, z, f, o))
        s = torch.maximum(s, z - top)
        if self.fall:
            q = self.warped(p)
            s = torch.maximum(s, self.fell(q))
        if self.cut:
            s = torch.maximum(s, self.cut(p, x, y, z, self))
        if self.extra:
            s = torch.minimum(s, self.extra(p, self))
        return torch.maximum(s, self.zmin - p[:, 2])


def front_of(r, xs):
    """Lowest y of a closed outline at each x (the side the face looks to); far back where there is none."""
    y = np.full(len(xs), 1e3)
    a, b = r, np.roll(r, -1, 0)
    for (x0, y0), (x1, y1) in zip(a, b):
        if x0 > x1:
            x0, y0, x1, y1 = x1, y1, x0, y0
        m = (xs >= x0) & (xs <= x1)
        if m.any() and x1 - x0 > 1e-6:
            y[m] = np.minimum(y[m], y0 + (y1 - y0) * (xs[m] - x0) / (x1 - x0))
    k = y < 900
    return np.where(k, y, np.interp(xs, xs[k], y[k]))


def wall_plan(W, depth, rng, gullies=(), face=(5., 13.), step=(.6, 2.6)):
    """Master outline of a wall: broken front, ends that turn round for the whole depth, straight back."""
    fr = [(-W / 2, 0.)]
    for g, w, dp in gullies:
        fr += [(g - w / 2, 0.), (g - w * .28, dp), (g + w * .22, dp * .92), (g + w / 2, 0.)]
    fr += [(W / 2, 0.), (W / 2, depth), (-W / 2, depth)]
    gx = [(g - w / 2 - .01, g + w / 2 + .01) for g, w, dp in gullies if dp > 0]

    def keep(a, b):
        if a[1] > depth - 1 and b[1] > depth - 1:
            return True
        return any(l <= min(a[0], b[0]) and max(a[0], b[0]) <= h for l, h in gx)
    r = X.ragged(fr, rng, face, step, keep=keep)
    r[:, 1] = np.minimum(r[:, 1], depth)
    r = X.clean(r)
    i = int(np.argmin(r[:, 0] - r[:, 1] * 3))      # begin at the back left corner, where the texture's one seam is out of sight
    return np.roll(r, -i, 0)


def normals2(r):
    e = np.roll(r, -1, 0) - r
    t = e / np.linalg.norm(e, axis=1, keepdims=True)
    o = np.stack([t[:, 1], -t[:, 0]], 1)
    n = o + np.roll(o, 1, 0)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), .5)


def wave(n, L, rng, lam):
    """Smooth random values 0..1 along an outline: L arc positions, lam wave length in metres."""
    k = np.arange(-lam, L.max() + 2 * lam, lam)
    v = np.clip(rng.normal(size=len(k)) * .3 + .5, 0, 1)
    j = np.clip(np.searchsorted(k, L) - 1, 0, len(k) - 2)
    t = (L - k[j]) / lam
    t = t * t * (3 - 2 * t)
    return v[j] * (1 - t) + v[j + 1] * t


def landward(W, depth, side=.30):
    """Walls go back into the land, not into themselves: straight back everywhere, a little inwards on the ends."""
    def f(r):
        e = np.clip((np.abs(r[:, 0]) - W / 2 + 6) / 6, 0, 1)
        return np.stack([np.sign(r[:, 0]) * side * e, np.where(r[:, 1] > depth - 1, 0., -1.)], 1)
    return f


def stackup(master, flows, rng, back=None, jit=.45, lean=(-.01, .05), fine=(2.2, 6.), fstep=(.25, .8), dirs=None):
    """Each flow's outline: the master stepped back, its corners moved, with facets of its own. flows[i]['back'] is the mean step;
    along the face it varies between nothing and twice that, so benches run out and come again. Never steps out by more than a little."""
    nm = normals2(master) if dirs is None else dirs(master)
    e = np.linalg.norm(np.roll(master, -1, 0) - master, axis=1)
    L = np.concatenate([[0], np.cumsum(e)[:-1]])
    a, A = np.zeros(len(master)), []
    for q in flows:
        if q.get("kind") != "tuff":
            bk = q.get("back", 0.)
            a = a + (bk * (.1 + 1.8 * wave(len(L), L, rng, 13.)) if bk > 0 else bk) + jit * (np.abs(rng.normal(size=len(L))) * .7 - .3) * (bk != 0)
        A.append(a.copy())
    for i, q in enumerate(flows):       # a tuff band lies back a little further than the flow that stands on it
        if q.get("kind") == "tuff":
            A[i] = np.maximum(A[min(i + 1, len(A) - 1)], A[i]) + .45
    rings, shear = [], []
    for q, a in zip(flows, A):
        r = master - nm * a[:, None]
        r = r + rng.normal(size=r.shape) * jit * .35
        if back is not None:
            r[:, 1] = np.minimum(r[:, 1], back)
            r = X.clean(r)
        if q.get("kind") != "tuff":
            r = X.ragged(r, rng, fine, fstep)
        r = X.clean(X.opened(X.clean(r)))
        if back is not None:
            i = int(np.argmin(r[:, 0] - r[:, 1] * 3))
            r = np.roll(r, -i, 0)
            r[:, 1] = np.where(r[:, 1] > back - 2.5, back, r[:, 1])
        n = normals2(r)
        rings.append(r)
        shear.append(-n * (rng.uniform(*lean) + rng.normal(size=(len(r), 1)) * .02))
    return rings, shear

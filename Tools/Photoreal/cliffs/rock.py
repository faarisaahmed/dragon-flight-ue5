"""The solid of a piece: flows (strata.Outline) + panels + scan relief + contacts, as one function S(p) < 0."""
import numpy as np
import torch

import lib
import strata as X
from geo import DEV, V, Noise, ss

SETS = {  # the rock sets: scan, metres per tile as used here (scan size x enlargement), relief gain on top of the enlargement
    "Sheet": ("marble_cliff_05", 16.0, 1.5), "Jointed": ("marble_cliff_04", 14.0, 1.15), "Block": ("marble_cliff_06", 9.0, 1.7), "Ledge": ("marble_cliff_03", 7.5, 1.7),
    "Rib": ("marble_cliff_01", 6.0, 1.3), "Dark": ("dark_rock_02", 3.0, 1.1), "Tuff": ("rock_face", 3.0, 1.0)}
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
    def __init__(self, rings, shear, flows, seed, dip=(0., 0.), win=None, warp=(.45, .10), extra=None, foot=1.0, zmin=-4., cut=None, topfn=None, closed=False):
        self.O, self.f, self.seed, self.dip, self.win, self.warp = X.Outline(rings, shear), flows, seed, dip, win, warp
        self.N = Noise(seed)
        rng = np.random.default_rng(seed + 5)
        self.off = X.T(rng.uniform(0, 40, (len(flows), 2)))
        self.tops = [q["top"] for q in flows]
        self.zref = X.T(np.array([0.] + self.tops[:-1]) + 0.)
        self.kset = X.T(np.array([ORDER.index(q["set"]) for q in flows]), torch.long)
        self.gain = X.T(np.array([q.get("gain", 1.) for q in flows]))
        # whole tiles round a closed outline: no seam where it meets itself
        ts = [SETS[q["set"]][1] for q in flows]
        self.uscale = X.T(np.array([max(1, round(L / t)) * t / L if closed else 1. for L, t in zip(self.O.L, ts)]))
        self.pan = X.Panels(self.O.L, [q.get("panels") for q in flows], rng)
        self.extra, self.foot, self.zmin, self.cut, self.topfn = extra, foot, zmin, cut, topfn
        a = np.concatenate(rings)
        lo, hi, st = a.min(0) - 3, a.max(0) + 3, .1
        n = np.ceil((hi - lo) / st).astype(int) + 1
        gx, gy = torch.meshgrid(X.T(lo[0] + np.arange(n[0]) * st), X.T(lo[1] + np.arange(n[1]) * st), indexing="ij")
        gx, gy = gx.reshape(-1), gy.reshape(-1)
        g = []
        for k in range(len(flows)):
            g.append(self.contact(k, gx, gy, g))
        self.smooth = g
        rough = [h + relief("Ledge", torch.stack([gx, gy], 1) + 3.3 * k) * .55 for k, h in enumerate(g)]
        self.C = X.Contacts(lo, st, torch.stack(rough).view(len(flows), *n.tolist()))
        self.Cs = X.Contacts(lo, st, torch.stack(g).view(len(flows), *n.tolist()))
        self.glo, self.gst, self.gn = lo, st, n

    def warped(self, p):
        a, b = self.warp
        w = torch.stack([self.N.fbm(p / 7., 2, 40 + k) for k in range(3)], -1) * a * 2
        w = w + torch.stack([self.N.fbm(p / 1.3, 1, 50 + k) for k in range(3)], -1) * b * 2
        return p + w

    def contact(self, k, x, y, done):
        """Height of the top of flow k."""
        q = self.f[k]
        w = self.win(x, y) if self.win else 1.
        if q.get("kind") == "tuff":       # a soft band of its own uneven thickness on the flow below
            return done[k - 1] + (q["thick"] * (.55 + 1.6 * self.N.fbm(V(x * .09, y * .09, k * 9.1), 3, 71))).clamp(min=0.)
        if self.topfn and k == len(self.f) - 1:
            return self.topfn(x, y, self)
        nz = self.N.fbm(V(x * .06, y * .06, k * 3.7 + .5), 3, 70) * 2.2
        return q["top"] + self.dip[0] * x + self.dip[1] * y + nz * q.get("wob", .6) * w

    def parts(self, p):
        q = self.warped(p)
        x, y, z = q[:, 0], q[:, 1], q[:, 2]
        f, top = self.C(q)
        zr = z - self.zref[f]
        d, u, seg = self.O(x, y, zr, f)
        o, pid = self.pan(u, zr, f)
        uv = torch.stack([u * self.uscale[f], z], 1) + self.off[f]
        return x, y, z, f, d, u, seg, o, pid, uv, top

    def S(self, p):
        x, y, z, f, d, u, seg, o, pid, uv, top = self.parts(p)
        s = d + o - relief(self.kset[f], uv) * self.gain[f]
        # the sea has planed and undercut the foot
        if self.foot:
            n = self.N.fbm(V(u * .07, .3, .1), 2, 60)
            s = s + self.foot * torch.exp(-((z - 1.8) / 1.5) ** 2) * (.5 + 2.2 * n).clamp(min=0)
        s = torch.maximum(s, z - top)
        if self.cut:
            s = torch.maximum(s, self.cut(p, x, y, z, self))
        if self.extra:
            s = torch.minimum(s, self.extra(p, self))
        return torch.maximum(s, self.zmin - p[:, 2])


def wall_plan(W, depth, rng, gullies=(), face=(5., 13.), step=(.6, 2.6)):
    """Master outline of a wall: broken front, ends that turn round for the whole depth, straight back."""
    fr = [(-W / 2, 0.)]
    for g, w, dp in gullies:
        fr += [(g - w / 2, 0.), (g - w * .28, dp), (g + w * .22, dp * .92), (g + w / 2, 0.)]
    fr += [(W / 2, 0.), (W / 2, depth), (-W / 2, depth)]
    gx = [(g - w / 2 - .01, g + w / 2 + .01) for g, w, dp in gullies]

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


def stackup(master, flows, rng, back=None, jit=.45, lean=(-.01, .05), fine=(2.2, 6.), fstep=(.25, .8)):
    """Each flow's outline: the master stepped back, its corners moved, with facets of its own. flows[i]['back'] is the step."""
    rings, shear, bk = [], [], 0.
    nm = normals2(master)
    slow = rng.normal(size=len(master))
    for q in flows:
        bk += q.get("back", 0.)
        a = bk + q.get("in", 0.)
        r = master - nm * (a + jit * (.6 * slow + .8 * rng.normal(size=len(master))) * (0 if q.get("kind") == "tuff" else 1))[:, None]
        r = r + rng.normal(size=r.shape) * jit * .4
        if q.get("kind") != "tuff":
            r = X.ragged(r, rng, fine, fstep)
        r = X.clean(r)
        if back is not None:
            r[:, 1] = np.where(r[:, 1] > back - 2.5, back, r[:, 1])
        n = normals2(r)
        rings.append(r)
        shear.append(-n * (rng.uniform(*lean) + rng.normal(size=(len(r), 1)) * .02))
    return rings, shear

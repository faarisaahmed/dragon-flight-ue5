"""What water, frost and the sea do to a rock mass before its joints are looked at: the shapes of 10 to 30 m.

A wall's face is moved back by E(x, z) metres: gullies that widen upwards until only three-sided spurs stand between them, slabs that
lean by a few degrees each to its own, a notch and small caves at the waterline. A stack is cut by a few big oblique fractures.
Rock comes away in blocks, so part of every such surface follows the joint blocks (rock.Rock.snap) and the rest is the plane itself."""
import numpy as np
import torch

from geo import V, ss
from strata import T


class Face:
    """E(x, z) >= 0 for a wall W metres wide and `top` high.
    gullies: (x at the foot, skew dx/dz, half width at the foot, half width at the top, metres deep at the foot, slope of the bed below and above the
    hinge (metres back per metre up), hinge height). slabs: range of lean (back per metre up). end: (metres, lean, hinge, brow) that every wall has at its two
    ends, so neighbours meet in a spur. notch: mean depth of the sea's cut; caves: (x, half width, height, depth)."""
    def __init__(self, W, top, seed, gullies=(), slabs=(.0, .09), widths=(5., 17.), hinge=(.7, .98), brow=(.1, .45), notch=1.7, caves=(), end=(.8, .085, .72, .55), most=18., tide=True, only=None, wedges=5):
        r = np.random.default_rng(seed + 900)
        self.W, self.top, self.g, self.notch, self.caves, self.end, self.most, self.tide, self.only = W, top, gullies, notch, caves, end, most, tide, only
        # slabs: each its own lean, its own brow above which it lies back as a broken slope, and a small step at the joint between two
        x, L = -W / 2 - 8, []
        while x < W / 2 + 8:
            w = r.uniform(*widths) * r.choice([.5, 1., 1.5], p=[.3, .5, .2])
            L.append((x, r.uniform(*slabs), top * r.uniform(*hinge), r.uniform(*brow), r.uniform(0, 1.6), r.uniform(-.10, .10)))
            x += w
        self.edge, self.s = T(np.array([q[0] for q in L[1:]] + [1e9])), T(np.array(L, "f4"))
        self.ph = r.uniform(0, 50, 4)
        # wedges: slabs gone along a slanting fracture: (x, z on its edge, across, up, most metres)
        self.wedge = []
        for _ in range(wedges):
            a, m = r.uniform(np.radians(15), np.radians(75)), r.uniform(.25, .8)
            self.wedge.append((r.uniform(-W / 2 + 5, W / 2 - 5), r.uniform(.12, .85) * top, m * np.cos(a) * r.choice([-1, 1]), m * np.sin(a) * r.choice([-.6, 1.], p=[.3, .7]), r.uniform(.7, 2.6) * min(1.4, top / 45)))

    def __call__(self, x, y, z, K):
        N, p = K.N, self.ph
        fb = lambda a, b, o, salt, off: N.fbm(V(a, b, off), o, salt) * 2
        zz = z.clamp(min=0)
        # which slab: the joints between them lean
        i = torch.searchsorted(self.edge, (x + .10 * (z - self.top / 2) * torch.sin(x * .11 + p[0]) + .8 * fb(x * .05, z * .09, 2, 801, p[1])).contiguous())
        s = self.s[i.clamp(max=len(self.s) - 1)]
        lean = s[:, 1] * zz + s[:, 4] + s[:, 5] * (x - s[:, 0])
        up = (z - s[:, 2] + 2.4 * fb(x * .10, z * .02, 3, 802, p[2])).clamp(min=0) * s[:, 3]
        E = lean + up + 1.5 * fb(x * .030, z * .024, 2, 808, p[1])
        for wx, wz, a, b, mx in self.wedge:
            E = E + (a * (x - wx) + b * (z - wz) + .8 * fb(x * .12, z * .10, 2, 809, wx)).clamp(min=0).minimum(torch.full_like(x, mx))
        for k, (gx, sk, w0, w1, d0, b0, b1, hz) in enumerate(self.g):
            t = (zz / self.top).clamp(0, 1.2)
            w = w0 + (w1 - w0) * t ** 1.25 + .9 * fb(z * .08, x * 0, 2, 803, p[3] + k * 7)
            c = gx + sk * zz + 1.5 * fb(z * .05, x * 0, 2, 804, p[3] + k * 5)
            D = d0 + b0 * torch.minimum(zz, torch.full_like(zz, hz)) + b1 * (zz - hz).clamp(min=0)
            v = (1 - (x - c).abs() / w.clamp(min=.6)).clamp(min=0)
            E = torch.maximum(E, E * .45 + D * (1.18 * v).clamp(max=1.))
        E = E + .8 * fb(x * .11, z * .07, 3, 805, p[0]) + .5
        e = ss(self.W / 2 - 8., self.W / 2 - 1.5, x.abs()) if self.W < 900 else 0 * x
        E = E * (1 - e) + (self.end[0] + self.end[1] * zz + self.end[3] * (z - self.end[2] * self.top + 2 * fb(x * .13, z * .02, 2, 810, p[2])).clamp(min=0)) * e
        if self.tide:
            # the sea's notch: deep here, hardly there; its broken floor stands out again just under the water
            n = (.35 + 1.5 * fb(x * .055, z * .0, 3, 806, p[1])).clamp(0, 1.7)
            E = E + self.notch * n * torch.exp(-((z - 1.7 - .5 * n).clamp(min=0) / 1.15) ** 2) * ss(-1.1, .2, z + .7 * fb(x * .2, y * .2, 2, 807, p[2]))
            for cx, cw, ch, cd in self.caves:
                v = (1 - ((x - cx - .12 * z) / cw).abs()).clamp(min=0) - (z / ch).clamp(min=0)
                E = E + cd * (v * 1.8).clamp(0, 1) ** .7
        E = E.clamp(min=0)
        E = self.most * torch.tanh((E / self.most) ** 1.6) ** (1 / 1.6)          # it deepens ever more slowly, the hill is not hollow
        return E if self.only is None else E * self.only(x, y, z)


class Planes:
    """Big fractures through a stack: list of (azimuth degrees outwards, dip of the face from level 0..90, height at which it passes the axis at
    distance r, r). A face with dip 90 is upright. Everything outside is gone."""
    def __init__(self, cuts):
        q = []
        for az, dip, z, r in cuts:
            a, d = np.radians(az), np.radians(dip)
            n = np.array([np.cos(a) * np.sin(d), np.sin(a) * np.sin(d), np.cos(d)])
            c = n @ np.array([np.cos(a) * r, np.sin(a) * r, z])
            q.append((*n, c, (np.round(az / 30.) % 12) / 12 * 2 * np.pi))
        self.q = q


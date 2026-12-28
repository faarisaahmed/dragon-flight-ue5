"""Kelp, bladderwrack, wrack lines and lichens. python3 shore.py [names]. Shore pieces lie on a shelf at z = 0; lichens face +Z (align to the rock's normal)."""
import sys
import numpy as np
from scipy import ndimage as ndi
import plib as P
import parts as A
from parts import U
from plib import Geo, basis, diamonds, material, norm, strands, tile_points, tubes
from woody import interp, path, perp

material("pl_kelp", trans=.2, rough=1.0)
material("pl_driftwood")
material("pl_needle", trans=.3)
material("pl_lichen", alpha=True)
COL = lambda i, a=.03, b=.97: ((i + a) / 4, (i + b) / 4)  # noqa: E731


class Pile:
    """Weed left by the ebb: every sheet is laid on whatever is already there (a height map of the heap), with its own soft folds, so nothing hovers and nothing cuts through."""

    def __init__(self, size=3.0, res=.004, ground=None):
        self.n, self.r = int(size / res), res
        self.h = np.zeros((self.n, self.n), np.float32)
        if ground:
            x = (np.arange(self.n) + .5 - self.n / 2) * res
            self.h += ground(*np.meshgrid(x, x, indexing="ij")).astype(np.float32)

    def at(self, xy):
        return ndi.map_coordinates(self.h, (np.moveaxis(xy, -1, 0) / self.r + self.n / 2 - .5).reshape(2, -1), order=1, mode="nearest").reshape(xy.shape[:-1])

    def lay(self, xy, fold, soft=2.0, lift=.0012):
        """xy (S,C,2) flat outline, fold (S,C) metres above the surface. -> (S,C,3)"""
        h = self.at(xy)
        z = ndi.gaussian_filter1d(ndi.maximum_filter1d(h, 3, axis=0, mode="nearest"), soft, axis=0, mode="nearest")
        z = ndi.gaussian_filter1d(z, .8, axis=1, mode="nearest")
        z = np.maximum(z + np.maximum(fold, 0), h + lift)
        k = max(1, int(np.ceil(max(np.linalg.norm(np.diff(xy, axis=0), axis=-1).max(), np.linalg.norm(np.diff(xy, axis=1), axis=-1).max() if xy.shape[1] > 1 else 0) / self.r)))
        S, C = z.shape
        g = np.meshgrid(np.linspace(0, S - 1, (S - 1) * k + 1), np.linspace(0, C - 1, max(1, (C - 1) * k + 1)), indexing="ij")
        X, Y, Z = [ndi.map_coordinates(q, g, order=1) for q in (xy[..., 0], xy[..., 1], z)]
        i, j = [np.clip(np.round(q / self.r + self.n / 2 - .5).astype(int), 0, self.n - 1) for q in (X, Y)]
        np.maximum.at(self.h, (i, j), (Z + lift * .6).astype(np.float32))
        return np.concatenate([xy, z[..., None]], -1)


def heading(rng, S, a0, L, turn=1.2, pull=0.0, to=0.0):
    """A line on the ground that wanders in long bends. -> points (S,2), unit tangents"""
    w = ndi.gaussian_filter1d(rng.normal(size=S + 40), S * .10)[20:20 + S]
    w = w / (np.abs(w).max() + 1e-6)
    a = a0 + np.cumsum(w) / S * turn * 3
    a = a + pull * np.linspace(0, 1, S) * np.angle(np.exp(1j * (to - a)))
    t = np.column_stack([np.cos(a), np.sin(a)])
    return np.vstack([[0, 0], np.cumsum(t[:-1], 0)]) * L / (S - 1), t


def skin(g, p, uv, col, mat="pl_kelp"):
    S, C = p.shape[:2]
    i = np.arange(S * C).reshape(S, C)
    a, b, e, h = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    tr = np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, h], 1)])
    n = P.vnormals(p.reshape(-1, 3), tr)
    if n[:, 2].mean() < 0:
        tr, n = tr[:, ::-1], -n
    g.add(mat, p, n, uv, np.asarray(col).reshape(-1, 4), tr)


def ribbon(g, rng, pile, start, a0, L, W, column, S=60, C=7, turn=1.0, und=.010, frill=0.0, off=None, flip=.35, taper=.18, tint=.5, bend=.35, torn=.0, width=None, pull=0, to=0):
    """One sheet of weed laid flat. off(t) -> sideways offset (S,) for straps that share a palm; frill = ruffled margins; flip = chance that it turns over once."""
    q, t = heading(rng, S, a0, L, turn, pull, to)
    s = np.linspace(0, 1, S)
    x = np.linspace(-1, 1, C)
    nr = np.column_stack([-t[:, 1], t[:, 0]])
    w = W * (np.minimum(1, .30 + (s / .10) ** .7) * np.clip((1 - s) / taper, 0, 1) ** .55 if width is None else width(s))
    w = np.maximum(w, .0015) * (1 + .10 * ndi.gaussian_filter1d(rng.normal(size=S), S * .06) * 2)
    half = np.stack([w, w], 1) / 2
    if torn:       # bites out of the margins
        half *= 1 - torn * np.clip(ndi.gaussian_filter1d(rng.normal(size=(S, 2)), 1.4, axis=0) * 1.6 - .5, 0, 1)
    ro = np.zeros(S)
    if rng.random() < flip:
        u = rng.uniform(.3, .75)
        ro = np.pi * P.smooth(s, u - .035 / L, u + .035 / L)
    f = [rng.uniform(.8, 1.3) * 2 * np.pi / l for l in (.15, .24, .055, .050)]
    ph = rng.random(6) * 6.28
    d = s * L
    lat = np.where(x[None] < 0, half[:, :1], half[:, 1:]) * x[None]
    rf = 0
    if frill:
        lat = lat * (1 - .10 * np.abs(x[None]) ** 2 * (1 + np.sin(f[2] * d + ph[4]))[:, None])
        rf = frill * np.abs(x[None]) ** 2 * np.where(x[None] > 0, np.sin(f[2] * d + ph[2])[:, None], np.sin(f[3] * d + ph[3])[:, None])
    fold = und * (.9 + np.sin(f[0] * d + ph[0])[:, None] * (1 + .6 * x[None] * np.sin(ph[5])) + .6 * np.sin(f[1] * d + ph[1])[:, None] * x[None]) + (rf + frill * .8 if frill else 0)
    fold = fold * P.smooth(s, 0, .12)[:, None] + np.abs(np.sin(ro))[:, None] * (lat + half.max(1)[:, None])
    c = q + np.asarray(start)[None, :2] + (nr * off(s)[:, None] if off else 0)
    p = pile.lay(c[:, None] + nr[:, None] * (lat * np.cos(ro)[:, None])[..., None], fold, soft=max(1.0, .020 / (L / S)))
    u0, u1 = COL(column)
    uv = np.stack(np.broadcast_arrays(u0 + (u1 - u0) * (x[None] + 1) / 2, (rng.random() + d / .9)[:, None]), -1)
    skin(g, p, uv, np.stack(np.broadcast_arrays((s * bend)[:, None] + 0 * x, .5, np.clip(tint + .10 * np.sin(d * 9 + ph[0]), 0, 1)[:, None], np.clip(.80 + 20 * (p[..., 2] - .01), .6, 1)), -1))
    return p


def holdfast(g, rng, at, R=.035, mat_col=0):
    """The claw: forked root-like fingers gripping outwards and down."""
    for i in range(20):
        a = i * 2.4
        q = path(rng, np.array(at) + [0, 0, R * .9], [np.cos(a), np.sin(a), -.55], R * rng.uniform(.8, 1.1), 7, .35, gravity=.7)
        q[:, 2] = np.maximum(q[:, 2], -.003)
        tubes(g, "pl_kelp", q[None], np.linspace(.0046, .0030, 7)[None], sides=6, uspan=COL(mat_col, .3, .7), v0=.1, vscale=1.5, bend=.02)
        for sg in (-1, 1):
            q2 = path(rng, q[4], [np.cos(a + .5 * sg), np.sin(a + .5 * sg), -.3], R * rng.uniform(.35, .7), 5, .3, gravity=.6)
            q2[:, 2] = np.maximum(q2[:, 2], -.003)
            tubes(g, "pl_kelp", q2[None], np.linspace(.0030, .0015, 5)[None], sides=5, uspan=COL(mat_col, .3, .7), v0=.3, vscale=1.5, bend=.02)


def stalk(g, rng, pile, at, a0, L, r0, r1, S=22, turn=.8, lift=.0):
    q, t = heading(rng, S, a0, L, turn)
    p = pile.lay((q + np.asarray(at)[:2])[:, None], np.zeros((S, 1)) + lift * np.sin(np.linspace(0, np.pi, S))[:, None], soft=2.5)[:, 0]
    r = np.linspace(r0, r1, S)
    p[:, 2] += r * .8
    p[0, 2] = .022
    p[1, 2] = max(p[1, 2], .018)
    tubes(g, "pl_kelp", p[None], r[None], sides=11, uspan=COL(0, .2, .8), v0=0, vscale=.8, bend=np.linspace(0, .15, S)[None], cap=False)
    return p, np.arctan2(t[-1, 1], t[-1, 0])


def oarweed(seed=1, n=3, L=.95):
    """Laminaria digitata at low water: a rubbery stalk from a claw of a holdfast, a broad palm torn into straps, slumped flat and wet over its neighbours."""
    rng = np.random.default_rng(seed)
    g, pile = Geo(), Pile(3.2)
    for i in range(n):
        at = np.array([rng.normal(0, .10), (i - (n - 1) / 2) * .13 + rng.normal(0, .03)])
        a = rng.uniform(-.6, .6)
        holdfast(g, rng, [*at, 0])
        p, a = stalk(g, rng, pile, at, a, L * rng.uniform(.22, .36), .0088, .0066)
        k = int(rng.integers(6, 10))
        w = rng.uniform(.032, .056, k)
        o = np.cumsum(w) - w / 2 - w.sum() / 2
        palm = rng.uniform(.19, .30)
        fan = rng.uniform(.8, 1.5)
        for j in rng.permutation(k):
            l = L * rng.uniform(.62, 1.05)
            u = palm / l * rng.uniform(.75, 1.25)
            ribbon(g, rng, pile, p[-1] - np.array([np.cos(a), np.sin(a), 0]) * .01, a, l, w[j] * 1.06, 0 if j % 4 else 1, S=72, C=7, turn=rng.uniform(.25, .75), und=.0085,
                   off=lambda s, j=j, u=u, l=l: o[j] * (P.smooth(s, -.03, u) + .04) + fan * o[j] * np.maximum(s - u, 0) * l * 1.4, flip=.28, tint=np.clip(rng.normal(.5, .13), .1, .9), width=lambda s, u=u: (.10 + .90 * P.smooth(s, -.03, u)) * np.clip((1 - s) / .20, 0, 1) ** .6)
    return g


def sugar_kelp(seed=1, n=3, L=1.3):
    """Saccharina latissima: one long puckered ribbon with frilled margins on a short stalk."""
    rng = np.random.default_rng(seed)
    g, pile = Geo(), Pile(3.6)
    for i in range(n):
        at = np.array([rng.normal(0, .05), (i - (n - 1) / 2) * .10])
        holdfast(g, rng, [*at, 0], .022)
        p, a = stalk(g, rng, pile, at, rng.uniform(-.6, .6), .13, .0050, .0040, 10)
        ribbon(g, rng, pile, p[-1], a, L * rng.uniform(.75, 1.1), rng.uniform(.12, .17), 1, S=190, C=15, turn=rng.uniform(.5, 1.1), und=.010, frill=.0085, flip=.5, tint=rng.normal(.5, .1), taper=.30)
    return g


BALL = {}


def ball(column=2, u=(.60, .92), v=.55):
    if (column, u, v) not in BALL:
        a, h = np.linspace(0, 2 * np.pi, 9), np.linspace(0, np.pi, 5)
        AA, HH = np.meshgrid(a, h)
        nn = np.stack([np.cos(AA) * np.sin(HH), -np.cos(HH), np.sin(AA) * np.sin(HH)], -1)
        i = np.arange(45).reshape(5, 9)
        q = [w.ravel() for w in (i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1])]
        u0, u1 = COL(column, *u)
        BALL[column, u, v] = Geo().add("pl_kelp", nn, nn, np.stack([u0 + (u1 - u0) * np.abs(AA / np.pi - 1), v + .03 * HH], -1), (0, .5, .5, 1), np.concatenate([np.stack([q[0], q[2], q[1]], 1), np.stack([q[0], q[3], q[2]], 1)]))
    return BALL[column, u, v]


def frond(g, rng, pile, p0, a0, L, W, column=2, levels=5, ripe=.45, age=.0, und=.004, lee=None):
    """One bladderwrack frond: a flat strap that forks again and again, every fork one welded sheet; midrib; air bladders in pairs beside it; swollen golden tips.
    v of the picture runs from the old brown base (0) to the olive-gold tip (1)."""
    S = 7
    u0, u1 = COL(column)
    um = (u0 + u1) / 2
    todo = [(None, np.asarray(p0, float)[:2], a0, 0, 1.0)]
    while todo:
        row, p, a, lev, k = todo.pop(0)
        l = L * rng.uniform(.75, 1.25) * (1 - .09 * lev)
        w = W * (1 - .05 * lev) * rng.uniform(.9, 1.1)
        s = np.linspace(0, 1, S)
        last = lev >= levels or (lev >= 2 and rng.random() < .10)
        aa = a + np.cumsum(np.full(S, rng.normal(0, .35) / S)) + (0 if lee is None else .10 * np.sin(lee - a) * s)
        t = np.column_stack([np.cos(aa), np.sin(aa)])
        q = p + np.vstack([[0, 0], np.cumsum(t[:-1], 0)]) * l / (S - 1)
        nr = np.column_stack([-t[:, 1], t[:, 0]])
        ww = w * np.interp(s, [0, .4, .8, 1], [.62, .92, 1.0, 1.22]) if not last else w * np.interp(s, [0, .4, .75, .93, 1], [.62, .95, 1.0, .75, .25])
        if lev == 0:
            ww = ww * np.interp(s, [0, .5, 1], [.35, .7, 1])
        x = np.array([-1, -.42, 0, .42, 1])
        xy = q[:, None] + nr[:, None] * (ww[:, None] * x[None] / 2)[..., None]
        if row is not None:      # welded to the parent's last row
            xy[0] = row
            m = (row[0] + row[-1]) / 2
            xy[1] = xy[1] * .55 + (m + (xy[1] - q[1]) * .9 + (q[1] - m) * .6) * .45
        f = und * (1 + np.sin(s * 5 + rng.random() * 6))[:, None] * (1 + .5 * x[None] * rng.normal()) * min(1, lev + .3)
        pp = pile.lay(xy, f, soft=1.2, lift=.0010)
        pp[:, 2, 2] += .0007
        v0, v1 = lev / (levels + 1), (lev + 1) / (levels + 1)
        vv = np.clip((v0 + (v1 - v0) * s) * (1 - age) + rng.normal(0, .02), .02, .97)
        skin(g, pp, np.stack(np.broadcast_arrays(um + (u1 - u0) / 2 * x[None], vv[:, None]), -1), np.stack(np.broadcast_arrays((.05 + .6 * (v0 + (v1 - v0) * s))[:, None] + 0 * x[None], .5, .5 + .05 * k, .72 + .28 * vv[:, None]), -1))
        if lev >= 1 and not last and rng.random() < .36:           # bladders
            for u in ([.55] if rng.random() < .7 else [.35, .75]):
                i = int(u * (S - 1))
                z = pp[i, 2, 2]
                r = w * rng.uniform(.26, .36)
                c = np.array([[*(q[i] + nr[i] * sg * ww[i] * .30), z + r * .20] for sg in (-1, 1)])
                g.stamp(ball(column, v=float(np.clip(vv[i] + .10, 0, .86))), basis(np.tile([*t[i], 0], (2, 1))) * (np.array([1, 1.25, .75]) * r)[None, None], c, bend0=.4, bends=0)
        if last:
            if rng.random() < ripe:         # a pair of swollen, warty tips
                for sg in (-1, 1):
                    e = norm(np.array([*(t[-1] + nr[-1] * sg * .42), 0]))
                    z = pp[-1, 2, 2]
                    r = w * rng.uniform(.34, .48)
                    g.stamp(ball(column, (.62, .94), .86), basis(e[None]) * (np.array([1, 1.9, .55]) * r)[None, None], (np.array([*q[-1], z + r * .15]) + e * r * 1.25)[None], bend0=.6, bends=0, tint=.62)
            continue
        o = rng.uniform(.34, .62)
        R_ = xy[-1]
        h = [(R_[0], (R_[0] + R_[2]) / 2, R_[2]), (R_[2], (R_[2] + R_[4]) / 2, R_[4])]
        for j, sg in enumerate((-1, 1)):
            a_, m, b_ = h[j]
            todo.append((np.array([a_, (a_ + m) / 2, m, (m + b_) / 2, b_]), m, aa[-1] + sg * o, lev + 1, k * rng.uniform(.8, 1.2)))


def wrack(seed=1, stems=11, L=.050, W=.013, column=2, levels=5, pile=None, g=None, at=(0, 0), fan=2.4, a0=0.0, age=.0, ripe=.32):
    """Bladderwrack as the ebb leaves it: fronds from one small disc combed down the rock (towards +X), lying over one another, wet."""
    rng = np.random.default_rng(seed)
    g, pile = g or Geo(), pile or Pile(2.4, .003)
    for i in range(stems):
        a = a0 + (((i * .618) % 1) - .5) * fan + rng.normal(0, .1)
        frond(g, rng, pile, np.asarray(at) + rng.normal(0, .006, 2), a, L * rng.uniform(.75, 1.2), W * rng.uniform(.85, 1.15), column, levels - int(rng.random() < .35), ripe, age, lee=a0)
    return g


def wrack_line(seed=1, L=1.0):
    """One metre of the strand line, laid along X: torn kelp, stalks and wrack in a low black heap, dead grass and small driftwood worked in; the ends overlap the next piece."""
    from grass import DEAD
    rng = np.random.default_rng(seed)
    ph = rng.random(4) * 6.28
    mound = lambda x, y: .030 * np.exp(-((y - .03 * np.sin(x * 9 + ph[0])) / (.11 + .03 * np.sin(x * 7 + ph[1]))) ** 2)  # noqa: E731
    g, pile = Geo(), Pile(2.4, .004, mound)
    put = lambda k: (np.array([rng.uniform(-.5, .5) * L, rng.normal(0, .10)]))  # noqa: E731
    for i in range(46):
        c = put(i)
        a = rng.choice([0, np.pi]) + rng.normal(0, .55)
        l = rng.uniform(.20, .62)
        ribbon(g, rng, pile, c - .5 * l * np.array([np.cos(a), np.sin(a)]), a, l, rng.uniform(.018, .070), [3, 0, 3, 1, 3, 0][i % 6], S=34, C=6, turn=1.3, und=.007, frill=.004 * (i % 3 == 0), flip=.6, torn=.5, tint=np.clip(rng.normal(.45, .14), .1, .9), bend=.03)
        if i % 9 == 4:
            stalk(g, rng, pile, put(i), a, rng.uniform(.25, .5), .0080, .0055, turn=1.6)
        if i % 4 == 1:
            wrack(seed * 50 + i, 3, .036, .010, 3 if i % 8 == 1 else 2, 4, pile, g, put(i), 1.6, rng.random() * 6.28, age=.35, ripe=.2)
    m = 420
    c = np.column_stack([rng.uniform(-.55, .55, m) * L, rng.normal(0, .13, m)])
    a = rng.normal(0, .6, m) + np.pi * rng.integers(0, 2, m)
    l = rng.uniform(.03, .17, m)[:, None]
    d = np.column_stack([np.cos(a), np.sin(a)])
    q = np.stack([c - d * l / 2, c, c + d * l / 2], 1)
    z = pile.at(q) + rng.uniform(.0005, .006, (m, 1))
    strands(g, "pl_grass", np.concatenate([q, z[..., None]], -1), rng.uniform(.0012, .0030, m), np.asarray(DEAD)[rng.integers(0, len(DEAD), m)], up=rng.normal(0, .5, (m, 3)) + [0, 0, 1], bend=.03, tint=rng.normal(.45, .12, m), width=lambda t: 1 - .4 * t)
    for i in range(7):
        l0 = rng.uniform(.08, .42)
        q, _ = heading(rng, 12, rng.choice([0, np.pi]) + rng.normal(0, .6), l0, .5)
        q = q + put(i)
        r = rng.uniform(.0035, .010)
        p = np.concatenate([q, ndi.gaussian_filter1d(pile.at(q), 4)[:, None] + r * .8], -1)
        tubes(g, "pl_driftwood", p[None], (np.interp(np.linspace(0, 1, 12), [0, .1, .9, 1], [.7, 1, .8, .4]) * r)[None], sides=8, urep=1, vscale=2, bend=0)
    return g


# --------------------------------------------------------------------------------------------------------------- lichen
def rosette(seed=1, R=.055, strip=12, cup=13, cups=60):
    """A leafy lichen: overlapping rounded lobes, longest and brightest at the rim, fruit cups crowding the middle."""
    rng = np.random.default_rng(seed)
    g = Geo()
    ph = rng.random(3) * 6.28
    out = lambda a: R * (1 + .18 * np.sin(2 * a + ph[0]) + .12 * np.sin(5 * a + ph[1]) + .06 * np.sin(11 * a + ph[2]))  # noqa: E731
    for ring, (f, n, w) in enumerate(((.98, 120, .085), (.86, 104, .085), (.72, 88, .09), (.56, 70, .09), (.38, 46, .10), (.18, 22, .11))):
        a = np.arange(n) * 2 * np.pi / n + rng.normal(0, .05, n) + ring
        o = np.column_stack([np.cos(a), np.sin(a), 0 * a])
        l = R * .27 * rng.uniform(.6, 1.35, n)
        e = o * (out(a) * f * rng.uniform(.92, 1.06, n))[:, None]
        z = .0006 + .0011 * ring
        s = np.linspace(0, 1, 6)
        kn = np.column_stack([-o[:, 1], o[:, 0], 0 * a]) * (R * rng.normal(0, .035, n))[:, None]
        q = np.stack([kn * np.sin(np.pi * t * 1.5) + e - o * l[:, None] * (1 - t) + np.array([0, 0, 1]) * (z + R * .035 * np.sin(np.pi * t) + rng.uniform(0, .0008, n)[:, None] * t) for t in s], 1)
        strands(g, "pl_needle", q, R * w * rng.uniform(.8, 1.35, n), strip, up=[0, 0, 1.0], bend=0, phase=.5, tint=rng.normal(.52 - .04 * ring, .08, n), ao=1 - .08 * ring, width=lambda t: (.40 + .95 * t ** 1.5) * np.clip((1 - t) * 5, .30, 1) ** .6, rnd=.6, fold=-.16, cols=3)
    if cups:
        a, r = np.arange(cups) * 2.4, R * .62 * np.sqrt((np.arange(cups) + .5) / cups)
        c = np.column_stack([np.cos(a) * r, np.sin(a) * r, .0055 + .0022 * (1 - r / R)]) + rng.normal(0, .0012, (cups, 3)) * [1, 1, .3]
        k = 7
        th = np.linspace(0, 2 * np.pi, k, endpoint=False)
        ring = np.column_stack([np.cos(th), np.sin(th), 0 * th])
        v = np.vstack([[[0, 0, .10]], ring * [.8, .8, 1] + [0, 0, .28], ring + [0, 0, .25], ring * .55 + [0, 0, -.5]])
        i = np.arange(k); j = (i + 1) % k
        u = U(cup); um = (u[0] + u[1]) / 2
        t = np.vstack([np.column_stack([0 * i, 1 + i, 1 + j]), np.column_stack([1 + i, 1 + k + i, 1 + k + j]), np.column_stack([1 + i, 1 + k + j, 1 + j]), np.column_stack([1 + k + i, 1 + 2 * k + i, 1 + 2 * k + j]), np.column_stack([1 + k + i, 1 + 2 * k + j, 1 + k + j])])
        T = Geo().add("pl_needle", v, P.vnormals(v, t), np.column_stack([np.full(len(v), um), np.concatenate([[.2], np.full(k, .5), np.full(k, .97), np.full(k, .9)])]), (0, .5, .5, 1), t)
        g.stamp(T, basis(norm(rng.normal(0, 1, (cups, 3)) * [1, 1, 0]), norm(np.array([0, 0, 1.0]) + rng.normal(0, .25, (cups, 3)))) * (R * .040 * rng.uniform(.6, 1.35, cups))[:, None, None], c)
    return g


def ramalina(seed=1, n=70, L=.045, R=.035):
    """Sea ivory: stiff grey-green straps, forked at the ends, tufted on bird rocks above the spray."""
    rng = np.random.default_rng(seed)
    g = Geo()
    Q, W = [], []
    for i in range(n):
        a = i * 2.4
        r = R * np.sqrt((i + .5) / n)
        p = np.array([np.cos(a) * r, np.sin(a) * r, -.002])
        d = norm(np.array([np.cos(a) * r / R * .9, np.sin(a) * r / R * .9, .85]) + rng.normal(0, .2, 3))
        l = L * rng.uniform(.6, 1.2)
        q = path(rng, p, d, l * .55, 5, .22)
        Q.append(q); W.append(rng.uniform(.0018, .0034))
        for k in range(rng.integers(2, 4)):
            q2 = path(rng, q[-1], perp(rng, norm(q[-1] - q[-2]), .38), l * rng.uniform(.3, .55), 5, .25)
            Q.append(q2); W.append(W[-1] * .75)
    Q, W = np.array(Q), np.array(W)
    m = len(Q)
    z = np.clip(Q[..., 2] / L, 0, 1)
    strands(g, "pl_needle", Q, W, rng.choice([10, 11], m), up=rng.normal(0, 1, (m, 3)), bend=z * .15, phase=rng.random(m), tint=rng.normal(.5, .10, m), ao=.35 + .65 * z, width=lambda t: 1 - .5 * t ** 2, rnd=.6, fold=.15, cols=3)
    return g


def crust(i, S=.12):
    """A crust as a thin bent card for mesh decals; cell i of pl_lichen (0-3 pale, 4-7 grey, 8-11 yellow map, 12-15 orange)."""
    n = 7
    a = np.linspace(-1, 1, n)
    X, Y = np.meshgrid(a, a, indexing="ij")
    p = np.stack([X * S / 2, Y * S / 2, .0012 - .0022 * (X ** 2 + Y ** 2)], -1).reshape(-1, 3)
    r, c = i // 4, i % 4
    uv = np.stack([(c + (X + 1) / 2) / 4, 1 - (r + (1 - Y) / 2) / 4], -1).reshape(-1, 2)
    k = np.arange(n * n).reshape(n, n)
    q = [w.ravel() for w in (k[:-1, :-1], k[1:, :-1], k[1:, 1:], k[:-1, 1:])]
    return Geo().add("pl_lichen", p, np.tile([0, 0, 1.0], (n * n, 1)), uv, (0, .5, .5, 1), np.concatenate([np.stack([q[0], q[1], q[2]], 1), np.stack([q[0], q[2], q[3]], 1)]))


BUILD = {}
for i, c in enumerate("abc"):
    BUILD[f"PL_kelp_oarweed_{c}"] = lambda i=i: oarweed(701 + i, [5, 3, 8][i], [.95, .7, 1.15][i])
    BUILD[f"PL_bladderwrack_{c}"] = lambda i=i: wrack(721 + i, [8, 5, 11][i], [.050, .038, .056][i], [.0135, .011, .015][i], levels=[5, 4, 5][i], fan=[2.6, 2.2, 3.0][i])
    BUILD[f"PL_lichen_seaivory_{c}"] = lambda i=i: ramalina(741 + i, [70, 40, 130][i], [.045, .030, .060][i], [.035, .022, .060][i])
for i, c in enumerate("ab"):
    BUILD[f"PL_kelp_sugar_{c}"] = lambda i=i: sugar_kelp(711 + i, [3, 2][i], [1.3, 1.0][i])
    BUILD[f"PL_wrack_line_1m_{c}"] = lambda i=i: wrack_line(731 + i)
    BUILD[f"PL_lichen_orange_{c}"] = lambda i=i: rosette(751 + i, [.055, .032][i], 12, 13, [60, 34][i])
    BUILD[f"PL_lichen_grey_{c}"] = lambda i=i: rosette(761 + i, [.075, .045][i], 14, 15, [14, 0][i])
for i, (nm, cell) in enumerate((("pale_a", 0), ("pale_b", 1), ("grey_a", 5), ("map_a", 8), ("map_b", 9), ("orange_a", 12), ("orange_b", 13))):
    BUILD[f"PL_lichen_crust_{nm}"] = lambda cell=cell: crust(cell)

if __name__ == "__main__":
    import trees  # noqa: F401  (registers pl_deadwood)
    for k in sys.argv[1:] or BUILD:
        g = BUILD[k]()
        g.save(f"{P.OUT}/{k}.glb", k)
        lo, hi = g.bounds()
        print(k, g.tris, "tris", np.round(lo, 2), np.round(hi, 2), flush=True)

"""The parts of a timber house: log walls with notched corners, stave and board walls on sills, roofs of turf on birch bark, of shakes and of
split planks, doors, light holes, hearths, stairs, racks, wood piles. All in the house frame: ridge along X, ground at z 0."""
import numpy as np

import tb as B
from tb import DW, EG, LB, SP, TP, Z3, NZ, norm, smooth, tint, st

import build as BT      # the stone-and-turf artist's recipes: their stones, sods and grass are used as they are
import props as R
import stones as X
import turf as T
from st import Geo, Path

INSIDE = (.62, .55, .47)


class Roof:
    """Straight slopes under a ridge along X. z(x, y): top of the roof boards. hw(x): half width at the wall; the eave runs on by oe."""

    def __init__(self, L, W, He, Hr, oe=.5, og=.45, sag=.08, x0=0.0, hw=None, bow=0.0, seed=0, og0=None):
        self.L, self.W, self.He, self.Hr, self.oe, self.og, self.sag, self.x0, self.bow = L, W, He, Hr, oe, og, sag, x0, bow
        self.hw = hw or (lambda x: np.full(np.shape(x), W / 2))
        self.x1, self.x2 = x0 - L / 2 - (og if og0 is None else og0), x0 + L / 2 + og
        self.nz = st.Noise(9000 + seed)

    def ridge(self, x):
        t = (np.asarray(x, float) - self.x0) / (self.L / 2)
        return self.Hr - self.sag * np.clip(1 - t * t, 0, 1) * (0 if self.bow else 1) - self.bow * t * t + .02 * self.nz(np.stack([t * 2, 0 * t, 0 * t], -1), 1.0, 2)

    def slope(self, x):
        return (self.ridge(x) - self.He) / self.hw(x)

    def z(self, x, y):
        return self.ridge(x) - np.abs(y) * self.slope(x)

    def at(self, x, d, sg, up=0.0):
        """points d metres down the slope from the ridge on side sg, up above the boards"""
        x, d = np.broadcast_arrays(np.asarray(x, float), np.asarray(d, float))
        s = self.slope(x)
        c = 1 / np.sqrt(1 + s * s)
        return np.stack([x, sg * (d * c + up * s * c), self.ridge(x) - d * s * c + up * c], -1)

    def frame(self, x, sg):
        """down-slope direction and normal"""
        s = self.slope(np.asarray(x, float))
        c = 1 / np.sqrt(1 + s * s)
        return np.stack([0 * s, sg * c, -s * c], -1), np.stack([0 * s, sg * s * c, c], -1)

    def len(self, x):
        s = self.slope(np.asarray(x, float))
        return (self.hw(np.asarray(x, float)) + self.oe) * np.sqrt(1 + s * s)

    def shelter(self, reach=1.15):
        """1 close under the eaves, 0 out in the rain; for tb.weather"""
        def f(P):
            y = np.abs(P[:, 1])
            under = self.He - (y - self.hw(P[:, 0])) * self.slope(P[:, 0])
            top = np.where(np.abs(P[:, 0] - self.x0) > self.L / 2 - .25, self.z(P[:, 0], np.minimum(y, self.hw(P[:, 0]))), under)
            d = top - P[:, 2]
            out = np.maximum(np.abs(P[:, 0] - self.x0) - self.L / 2, y - self.hw(P[:, 0]))
            return np.clip(1 - d / (reach * (1 - .55 * np.clip(out / .4, 0, 1))), 0, 1)
        B.INSIDE = None if self.floor is None else self.inside
        return f

    floor, inset = 0.0, .03

    def inside(self, P):
        """(in the house?, height over the floor / height of the roof there)"""
        i = (np.abs(P[:, 0] - self.x0) < self.L / 2 - self.inset) & (np.abs(P[:, 1]) < self.hw(P[:, 0]) - self.inset) & (P[:, 2] > self.floor)
        i &= P[:, 2] < self.z(P[:, 0], P[:, 1]) + .005
        return i, np.clip((P[:, 2] - self.floor) / (self.Hr - self.floor), 0, 1)


# ------------------------------------------------------------------------------------------------ log walls
def log_house(g, rng, L, W, z0, He, roof, h=.235, w=.185, proj=.26, ops=(), x0=0.0, p=2.9, mat=LB, gables=(True, True), moss=1.0, ztop=None, checks=4, col=(.74, 1.0), clipz=.02, ds=.07):
    """Four lafted walls. ops: (side '+y' '-y' '+x' '-x', centre along the wall, width, z0, z1). Logs of long and gable walls sit half a log apart,
    their heads stand out past the corner and are a little narrower at the notch. Gable logs carry on up under the roof."""
    n = int(np.ceil((He - z0) / h - 1e-6))
    h = (He - z0) / n
    hh = h * 1.16
    moss_ = []
    clip = None if roof is None else (lambda P: np.concatenate([P[..., :2], np.minimum(P[..., 2:], (roof.z(P[..., 0], P[..., 1]) - clipz)[..., None])], -1))
    for side in ("+y", "-y", "+x", "-x"):
        long_ = side[1] == "y"
        sg = 1 if side[0] == "+" else -1
        hl = (L if long_ else W) / 2
        off = (W if long_ else L) / 2
        D = np.array([1.0, 0, 0]) if long_ else np.array([0, 1.0, 0])
        O = np.array([x0, sg * off, 0]) if long_ else np.array([x0 + sg * off, 0, 0])
        out = np.array([0, sg, 0.0]) if long_ else np.array([sg, 0.0, 0])
        k = 0
        if not long_:                                                          # a split half log closes the foot of the offset walls
            sg_ = [(-hl - proj * .9, hl + proj * .9)]
            for s_, c, wd, oz0, oz1 in ops:
                if s_ == side and oz0 < z0 + h * .3 and oz1 > z0:
                    sg_ = [(p0, p1) for a, b in sg_ for p0, p1 in ((a, min(b, c - wd / 2)), (max(a, c + wd / 2), b)) if p1 - p0 > .12]
            for p0, p1 in sg_:
                B.log(g, O + D * p0 + Z3 * (z0 + h * .24), O + D * p1 + Z3 * (z0 + h * .24), w, h * .62, rng, mat, p=3.4, col=tint(rng, *col), checks=2, ends=(p0 < -hl, p1 > hl), bow=.001, ds=ds, nc=18)
        while True:
            zc = z0 + h * (k + (.5 if long_ else 1.0))
            if long_:
                if zc > He:
                    break
                a, b = -hl - proj, hl + proj
            else:
                if roof is None:
                    if zc + h * .4 > He + h * .6:
                        break
                    a, b = -hl - proj, hl + proj
                else:
                    xw = O[0]
                    if zc - h * .3 > roof.ridge(xw) - .05:
                        break
                    if zc < He - h * .2:
                        a, b = -hl - proj, hl + proj
                    else:                                                     # the gable: log ends run out under the roof
                        q = float((roof.ridge(xw) - (zc - h * .35)) / roof.slope(xw))
                        if q < .16 or not gables[0 if sg < 0 else 1]:
                            break
                        a, b = -q, q
            gab = (not long_) and roof is not None and zc >= He - h * .2
            if not gab:
                a += rng.normal(0, .022); b += rng.normal(0, .022)
            segs = [(a, b, True, True)]
            for s_, c, wd, oz0, oz1 in ops:
                if s_ == side and zc + hh * .30 > oz0 and zc - hh * .30 < oz1:
                    new = []
                    for (p0, p1, e0, e1) in segs:
                        if c + wd / 2 <= p0 or c - wd / 2 >= p1:
                            new.append((p0, p1, e0, e1)); continue
                        if c - wd / 2 - p0 > .12:
                            new.append((p0, c - wd / 2, e0, False))
                        if p1 - c - wd / 2 > .12:
                            new.append((c + wd / 2, p1, False, e1))
                    segs = new
            for s_, c, wd, oz0, oz1 in ops:                                     # logs only partly in the way are notched, not cut through
                if s_ == side and wd > .1 and zc + hh * .30 > oz0 and zc - hh * .30 < oz1 and a < c < b:
                    for up_, lim in ((1, oz1), (-1, oz0)):
                        if (zc + up_ * hh / 2 - lim) * up_ > .02 and abs(lim - zc) < hh / 2 + .1:
                            f = (lambda P, l=lim: np.concatenate([P[..., :2], np.maximum(P[..., 2:], l)], -1)) if up_ > 0 else (lambda P, l=lim: np.concatenate([P[..., :2], np.minimum(P[..., 2:], l)], -1))
                            f2 = (lambda P, f=f: clip(f(P))) if gab else f
                            B.log(g, O + D * (c - wd / 2 - .01) + Z3 * zc, O + D * (c + wd / 2 + .01) + Z3 * zc, w * .97, hh, rng, mat, p=p, col=tint(rng, *col), checks=1, ends=(False, False), bow=0, wob=.05, clip=f2, ds=ds, nc=22)
            butt = 1 if k % 2 else -1
            for (p0, p1, e0, e1) in segs:
                wk = w * rng.uniform(.93, 1.06)
                neck = [] if gab else [(c - p0, w * .62, .86) for c in (-hl, hl) if p0 < c < p1]
                pa, pb = O + D * p0 + Z3 * zc, O + D * p1 + Z3 * zc
                j = out * rng.normal(0, .006)
                if e0 and e1 and rng.random() < .5:
                    pa, pb, neck = pb, pa, [((p1 - p0) - s, q, r) for s, q, r in neck]
                    e0, e1 = e1, e0
                B.log(g, pa + j, pb + j, wk, hh, rng, mat, p=p, col=tint(rng, *col), checks=max(1, int(rng.poisson(checks * (p1 - p0) / (2 * hl + .5)))), ends=(e0, e1), taper=.07 * butt * (0 if gab else 1), bow=.0012, wob=.06,
                      neck=neck, clip=clip if gab or zc + hh / 2 > He - .06 else None, ds=ds, nc=22, crack_sides=[np.arctan2(.35, d) for d in (1, -1)], deep=.034, wide=.007)
                if moss and not gab:
                    moss_.append((O + D * (p0 + .02) + Z3 * (zc + h / 2), O + D * (p1 - .02) + Z3 * (zc + h / 2), out, wk))
            k += 1
    # moss and wool rammed into the joints
    for a, b, out, wk in moss_:
        Lg = np.linalg.norm(b - a)
        n = max(3, int(Lg / (.15 * B.COARSE)))
        st.tube(g, "MudStraw", np.stack([a, (a + b) / 2, b]), np.array([.034, .034, .034]), 6, .38, cap=False)       # the wall is tight: clay and moss in the heart of the joint
        t = np.linspace(0, 1, n)[:, None]
        q = a + (b - a) * t
        nn = NZ(q, 2.2, 3)
        for s in (1, -1):
            r = np.clip(.011 + .010 * nn + .004 * NZ(q * 9, 1.0, 2), .001, .03) * moss
            st.tube(g, "Moss", q + s * out * (wk * .5 * .69 - .004), r, 5, np.array([.52, .46, .40]) if s < 0 else np.array([.70, .62, .50]), cap=False, wob=.4, seed=rng.random() * 9)
    return h


def corner_stones(g, rng, L, W, z0, x0=0.0, mid=(), mix=None, s=.62, prop=.0):
    """A stack of flat stones under each corner (and along the walls at mid), up to z0."""
    pts = [(x0 + sx * (L / 2), sy * (W / 2)) for sx in (-1, 1) for sy in (-1, 1)] + list(mid)
    for i, (x, y) in enumerate(pts):
        z = -.12
        k = 0
        while z < z0 - .02:
            left = z0 - z
            t = left if left < .26 else min(left - .10, rng.uniform(.16, .27)) if left > .36 else left / 2
            q = s * (1.12 - .10 * k) * rng.uniform(.92, 1.08)
            R.slab(g, (x + rng.normal(0, .02), y + rng.normal(0, .02)), q, q * rng.uniform(.8, .95), t * 1.10, rng, z + t / 2, rng.random() * 6.28, mix, tilt=.012)
            z += t; k += 1


# ------------------------------------------------------------------------------------------------ boarded walls
def board_wall(g, rng, path, z0, top, ops=(), style="stave", w=(.20, .34), t=.045, mat=SP, col=(.70, 1.0), y=0.0, sill=(.20, .22), plate=.18, zp=None, posts=(), inner=False, splits=1.2, sillcol=(.6, .85), ends=True):
    """Upright planks on a sill beam. path: ground line of the wall's face, outside on its right. top(s): upper end of the planks.
    ops: (centre s, width, z0, z1). style stave: edge to edge in a groove; batten: boards with cover boards over the gaps."""
    f = (lambda s: float(top(s))) if callable(top) else (lambda s: float(top))
    sw, sh = sill

    def pt(s, yy, z):
        p, _, n = path.at(np.array([s]))
        return np.array([*(p[0] + n[0] * yy), z])

    def out(s):
        return np.append(path.at(np.array([s]))[2][0], 0)
    doors = [(c, wd) for c, wd, a, b in ops if a <= z0 + .3]
    if sh:                                                                       # sill, in lengths scarfed end to end, stopped at doors
        cuts = [(0.0, path.L)]
        for c, wd in doors:
            cuts = [q for (a, b) in cuts for q in ((a, min(b, c - wd / 2)), (max(a, c + wd / 2), b)) if q[1] - q[0] > .1]
        for a, b in cuts:
            m = max(1, int(np.ceil((b - a) / 4.2)))
            for i in range(m):
                s0, s1 = a + (b - a) * i / m, a + (b - a) * (i + 1) / m
                B.beam(g, pt(s0 - (.10 if i else 0), y - .02, z0 + sh / 2 + rng.normal(0, .004)), pt(s1, y - .02, z0 + sh / 2 + rng.normal(0, .004)), sw, sh, rng, col=tint(rng, *sillcol), checks=4)
    zb = z0 + sh * .82 if sh else z0

    def run(s, wd, yy, za, zt, tl, tr, tt, spl):
        if zt - za < .05:
            return
        o = out(s)
        a, b = pt(s, yy, za), pt(s, yy, zt)
        B.plank(g, a, b, wd, tt, o, rng, LB if mat == SP and rng.random() < .45 else mat, tint(rng, *col), splits=rng.poisson(spl), top=None if tl is None else (tl, tr), ends=(style == "batten", False), jag=.010, nf=6)

    def pieces(s, wd, yy, tt, spl, jag=0.0):
        """one board, split by the openings it meets"""
        lo, hi = s - wd / 2, s + wd / 2
        zt = f(s)
        # across = cross(dir up, out): find which side is -w/2
        o = out(s); side = np.cross([0, 0, 1.0], o); tan = np.append(path.at(np.array([s]))[1][0], 0)
        q = 1 if side @ tan > 0 else -1
        tl, tr = f(s - q * wd / 2) - zt, f(s + q * wd / 2) - zt
        cur = zb + (rng.normal(0, .006) if style != "batten" else -sh * .35 + rng.normal(0, .015))
        for c, w_, a, b in sorted(ops, key=lambda r: r[2]):
            if hi > c - w_ / 2 + .015 and lo < c + w_ / 2 - .015:
                if a > cur + .05:
                    run(s, wd, yy, cur, a, None, None, tt, spl * .4)
                cur = max(cur, b)
        if zt - cur > .06:
            run(s, wd, yy, cur, zt, tl, tr, tt, spl)
    # joints fall on the openings' edges
    edges = sorted({0.0, path.L} | {e for c, w_, a, b in ops for e in (c - w_ / 2, c + w_ / 2)} | {float(q) for q in posts})
    for a, b in zip(edges[:-1], edges[1:]):
        if b - a < .03:
            continue
        s = a
        while s < b - .01:
            wd = min(rng.uniform(*w), b - s)
            if b - s - wd < w[0] * .6:
                wd = b - s
            if style == "stave":
                pieces(s + wd / 2, wd - .005, y + rng.normal(0, .005), t * rng.uniform(.9, 1.1), splits)
            else:
                pieces(s + wd / 2, wd - rng.uniform(.012, .035), y + rng.normal(0, .003), t * .8, splits)
                if s > a:
                    pieces(s + rng.normal(0, .006), rng.uniform(.075, .125), y + t * .78, t * .62, splits * .8)
            s += wd
    if plate:
        zq = zp if zp is not None else None
        m = max(1, int(np.ceil(path.L / 5.0)))
        for i in range(m):
            s0, s1 = path.L * i / m, path.L * (i + 1) / m
            a, b = pt(s0 - (.12 if i else 0), y - .02, (zq or f(s0)) - plate * .5 - .045), pt(s1, y - .02, (zq or f(s1)) - plate * .5 - .045)
            B.beam(g, a, b, .17, plate, rng, col=tint(rng, .65, .9), checks=3)
    for s in posts:
        o = out(s)
        B.log(g, pt(s, y - .01, z0), pt(s, y - .01, f(s) - .02), .19, .17, rng, up=o, p=3.2, col=tint(rng, .65, .9), checks=3, ends=(False, False))
    return pt, out


# ------------------------------------------------------------------------------------------------ doors and holes
def door(g, at, w, h, rng, ajar=.0, jamb=.15, mat=SP, col=(.66, .95), iron=True, hinge=-1, lintel=None, carve=None, leafcol=None, deep=.05, sill=True, jambcol=(.66, .92), inward=True, boards=(.16, .27)):
    """A heavy frame and a plank leaf on iron straps. at: middle of the threshold on the wall's face, y out."""
    k = jamb / 2
    for s in (-1, 1):
        a, b = at(s * (w / 2 + k) + rng.normal(0, .004), 0, -.02), at(s * (w / 2 + k) + rng.normal(0, .008), rng.normal(0, .008), h + .06)
        if carve:
            carve(g, at, s * (w / 2 + k), jamb * 1.45, h, rng)
        else:
            B.beam(g, a, b, jamb * rng.uniform(.95, 1.1), .20, rng, up=at.v(0, 1, 0), col=tint(rng, *jambcol), checks=3, ds=.05, p=4.0)
    e = jamb * 1.9 if lintel is None else lintel
    B.beam(g, at(-w / 2 - e, .012, h + .13), at(w / 2 + e, .012, h + .13 + rng.normal(0, .01)), .22, .22, rng, col=tint(rng, *jambcol), checks=3, ds=.05, p=4.0)
    if sill:                                                        # threshold, trodden hollow in the middle
        P = B.beam(g, at(-w / 2 - .02, .0, .035), at(w / 2 + .02, 0, .035), .26, .11, rng, col=(.72, .68, .60), checks=2, ds=.05, p=5, ends=(False, False),
                   clip=lambda P: P - np.array([0, 0, .035]) * np.exp(-(((P - at.o) @ at.M[:, 0]) / (w * .26)) ** 2)[..., None] * (P[..., 2:] > at.o[2] + .03))
    # the leaf, in its own frame so that it can stand open; it swings inwards
    hx = hinge * (w / 2 - .012)
    th = ajar * hinge * (1 if inward else -1)
    ax, ay = at.v(1, 0, 0), at.v(0, 1, 0)
    o2 = ay * np.cos(th) + ax * np.sin(th)
    la = R.At(at(hx, -deep, .10), o2)
    sg = -hinge
    x, i = .0, 0
    W = w - .024
    lc = leafcol or col
    while x < W - .01:
        wd = min(rng.uniform(*boards), W - x)
        if W - x - wd < .08:
            wd = W - x
        c = sg * (x + wd / 2)
        B.plank(g, la(c, rng.normal(0, .002), rng.uniform(0, .012)), la(c, rng.normal(0, .002), h - .115 - rng.uniform(0, .01)), wd - .005, .040, la.v(0, 1, 0), rng, mat, tint(rng, *lc), splits=rng.poisson(1.2), ds=.06, jag=.006, wane=.003)
        x += wd; i += 1
    for z in (.20, h - .42):
        # ledge behind, strap in front
        B.plank(g, la(sg * .05, -.036, z), la(sg * (W - .05), -.036, z + rng.normal(0, .006)), .13, .035, la.v(0, -1, 0), rng, mat, tint(rng, *lc), splits=0, jag=.004)
        if iron:
            B.strap(g, la, sg * .0, sg * (W * rng.uniform(.70, .80)), .021, z, .046, .005, rng)
        else:
            for q in np.linspace(.12, W - .10, 5):
                B.trenail(g, la(sg * q, .02, z), la.v(0, 1, 0), rng, .011, .007)
    if iron:
        B.ring_pull(g, la, sg * (W - .11), .022, h * .50)
        p0 = la(sg * (W - .11), .021, h * .50)
        B.iron(g, [p0, p0 + la.v(0, .004, 0)], [.030, .027], 10, .75)
    # draw-latch: a wooden bar in two keepers
    zz = h * .50 + .17
    B.plank(g, la(sg * (W - .30), .034, zz), la(sg * (W + .03), .034, zz + .004), .042, .024, la.v(0, 1, 0), rng, LB, (.62, .56, .48), splits=0, jag=.003, wane=.002)
    for q in (.235, .075):
        B.plank(g, la(sg * (W - q), .040, zz - .042), la(sg * (W - q), .040, zz + .044), .032, .038, la.v(0, 1, 0), rng, LB, (.70, .64, .55), splits=0, jag=.002, wane=.002)
    return la


def light(g, at, w, h, rng, shutter="open", mat=SP, col=(.62, .92), jamb=.075, deep=.12):
    """A light hole: frame, a mullion, a shutter hanging on wooden pins (open, half, none)."""
    for s in (-1, 1):
        B.beam(g, at(s * (w / 2 + jamb / 2), .0, -.02), at(s * (w / 2 + jamb / 2), .0, h + .02), jamb, deep, rng, up=at.v(0, 1, 0), col=tint(rng, .6, .85), checks=1, ds=.05, p=4, ends=(False, False))
    for z, e in ((-jamb / 2, .10), (h + jamb / 2, .12)):
        B.beam(g, at(-w / 2 - jamb - e, .008, z), at(w / 2 + jamb + e, .008, z + rng.normal(0, .004)), deep * 1.15, jamb * 1.15, rng, col=tint(rng, .6, .88), checks=1, ds=.05, p=4)
    B.beam(g, at(rng.normal(0, .02), -.01, 0), at(rng.normal(0, .02), -.01, h), .035, .035, rng, up=at.v(0, 1, 0), col=(.62, .56, .48), checks=0, ds=.06, ends=(False, False))
    if shutter == "none":
        return
    th = {"open": 2.75, "half": 1.0, "ajar": .35, "shut": .02}[shutter] * rng.uniform(.96, 1.04)
    sg = 1
    hx = -(w / 2 + jamb * .3)
    ax, ay = at.v(1, 0, 0), at.v(0, 1, 0)
    la = R.At(at(hx, deep / 2 + .015, 0), ay * np.cos(th) - ax * np.sin(th))
    W = w + jamb * .7
    x = 0
    while x < W - .01:
        wd = min(rng.uniform(.14, .22), W - x)
        if W - x - wd < .07:
            wd = W - x
        B.plank(g, la(x + wd / 2, 0, -.02), la(x + wd / 2, 0, h + .02), wd - .004, .026, la.v(0, 1, 0), rng, mat, tint(rng, *col), splits=rng.poisson(.9), jag=.005, ds=.06)
        x += wd
    for z in (h * .16, h * .84):
        B.plank(g, la(.02, .024, z), la(W - .03, .024, z), .06, .022, la.v(0, 1, 0), rng, mat, tint(rng, *col), splits=0, jag=.004)
        for q in (.07, W * .5, W - .09):
            B.trenail(g, la(q, .035, z), la.v(0, 1, 0), rng, .008, .006)


# ------------------------------------------------------------------------------------------------ roofs
def roof_wood(g, rng, rf, purlins=3, boards=(.16, .27), t=.030, ridge=.20, rafters=0.0, mat=SP, over=.10, pr=.085, dark=(.42, .37, .31), fine=1.25, ends=True):
    """Ridge beam and purlins whose heads look out at the gables, and split boards running down the slope. Everything seen from below."""
    x1, x2 = rf.x1 + .06, rf.x2 - .06
    hw = float(rf.hw(np.array(rf.x0)))
    for sg, f in [(0, 0.0)] + [(s, (i + 1) / (purlins + .0)) for i in range(purlins) for s in (-1, 1)]:
        r = pr * rng.uniform(.95, 1.1) * (1.15 if f == 0 else 1)
        n = max(1, int(np.ceil((x2 - x1) / 9.0)))
        for i in range(n):
            a, b = x1 + (x2 - x1) * i / n, x1 + (x2 - x1) * (i + 1) / n
            q = []
            for x in (a - (.25 if i else 0), b):
                y = sg * f * float(rf.hw(np.array(x)))
                q.append(np.array([x, y, float(rf.z(np.array(x), y)) - t - r * (1.0 if f else 1.25)]))
            if f > .98:
                continue                                                # the wall plate or top log is already there
            B.log(g, q[0], q[1], r * 2, r * 2.1, rng, LB, p=2.2, col=tint(rng, .55, .8), checks=3, ends=(i == 0, i == n - 1), bow=.0008, ds=.10, nc=16)
    c = np.array(dark)
    for sg in (-1, 1):
        x = rf.x1
        while x < rf.x2 - .02:
            wd = min(rng.uniform(*boards), rf.x2 - x)
            xc = x + wd / 2
            Ln = float(rf.len(xc)) + rng.normal(0, .012)
            _, nn = rf.frame(np.array([xc]), sg)
            j = rng.normal(0, .003)
            a, m, b = (rf.at(xc, d, sg, -t / 2 + j) for d in (.02, max(Ln - fine, Ln * .3), Ln))
            B.plank(g, m, b, wd - .006, t, nn[0], rng, mat, c * tint(rng, .8, 1.25), splits=rng.poisson(.4), ds=.16, ends=(False, True), nf=4)
            B.plank(g, a, m, wd - .006, t, nn[0], rng, mat, c * tint(rng, .8, 1.25), splits=0, ds=.7, ends=(False, False), nf=3)
            x += wd
    if rafters:
        for x in np.arange(rf.x1 + .25, rf.x2 - .1, rafters):
            for sg in (-1, 1):
                a, b = rf.at(x, .05, sg, -t - .055), rf.at(x, float(rf.len(x)) - over, sg, -t - .055)
                B.beam(g, a, b, .10, .11, rng, up=rf.frame(np.array([x]), sg)[1][0], col=tint(rng, .5, .75), checks=1, ds=.16, nc=12)


def hall_grass(g, rng, S, dens, ok, L=.27, seed=0, heads=5, dead=.5, W=.0085):
    """Roof grass for the big halls: fewer, longer and wider blades with fewer triangles each, a flattened mat below, standing tufts above."""
    ar = np.linalg.norm(np.cross(S[1:, 1:] - S[:-1, :-1], S[:-1, 1:] - S[1:, :-1]), axis=-1).sum() / 2
    p, N, _ = T.scatter(rng, S, int(ar * dens))
    if ok is not None:
        k = ok(p); p, N = p[k], N[k]
    j = rng.random(len(p)) < .46
    T.sward(g, rng, p[j], N[j], L=L * .85, W=W * 1.9, dead=min(dead + .15, .8), seed=seed + 1, upright=0, segs=2, paint=.85, tint=.55, sink=.004)
    T.sward(g, rng, T.clumped(rng, p[~j], share=.55, k=9), N[~j], L=L, W=W * 1.1, dead=dead, seed=seed, upright=.3, segs=2, tint=.72)
    k = rng.random(len(p)) < heads / dens
    T.seedheads(g, rng, p[k], N[k], (L * 1.0, L * 1.7))


def turf_roof(g, rng, rf, thick=.17, dens=900, L=.20, seed=0, pole=.075, hooks=1.05, heads=6, dead=.52, W=.0046, bark=True, res=.085, moss=.28, hold="pole", ok=None, bare=0.0):
    """Sods on birch bark, held at the eaves by a pole or plank on wooden crooks."""
    nx = int((rf.x2 - rf.x1) / res)
    x = np.linspace(rf.x1 + .035, rf.x2 - .035, nx)
    nu = 74
    u = np.linspace(-1, 1, nu)
    d = (np.abs(u)[None] ** 1.0) * (rf.len(x)[:, None] - .085)
    nz = st.Noise(700 + seed)
    P = np.where((u < 0)[None, :, None], rf.at(x[:, None], d, -1, thick), rf.at(x[:, None], d, 1, thick))
    # round over the ridge, thinner towards the eaves, lumpy
    k = np.exp(-(d / .30) ** 2)
    P[..., 2] = P[..., 2] - k * .5 * thick * .55 + .045 * nz(P[..., :2], .55, 3) - .035 * smooth(np.abs(u), .55, 1.0)[None]
    mid = np.abs(d) < 1e-9
    y = np.where((u < 0)[None], -1, 1) * d / np.sqrt(1 + rf.slope(x)[:, None] ** 2)
    P[..., 1] = y * 1.0 + (P[..., 1] - y) * smooth(d, .0, .5)
    P[..., 1] += .025 * nz(np.stack([P[..., 0] * 1.4, np.sign(P[..., 1]), 0 * P[..., 0]], -1), 1.0, 2) * smooth(np.abs(u), .8, 1)[None]
    S, N = T.sod_sheet(g, rng, P, seed=20 + seed, amp=.026, col=np.array([.62, .74, .58]) if B.COARSE > 1 else .80)
    for e, sg in ((0, -1), (-1, 1)):
        E = S[:, e]
        o = np.repeat([[0, float(sg)]], len(E), 0)
        F = E if sg < 0 else E[::-1]
        T.sod_edge(g, rng, F, o, h=thick * (.74 if thick > .2 and hold else .92), seed=seed + e, under=.02)
        T.fringe(g, rng, E - [0, 0, .005], o, max(3, int(11 * res / .1)), .19, .0052, dead=.6)
        T.fringe(g, rng, E - [0, 0, .06], o, max(2, int(5 * res / .1)), .14, .0046, dead=.9, paint=.9)
        if bark:
            for q in (0, 1):
                xx = np.arange(rf.x1 + .05, rf.x2 - .05, .05)
                bark_edge(g, rng, rf, xx, sg, .008 + .010 * q, reach=.075 - .02 * q)
        if hold:
            eaves_pole(g, rng, rf, sg, pole, hooks, thick, hold)
    for e, sg in ((0, -1), (-1, 1)):
        E = S[e]
        o = np.repeat([[float(sg), 0]], len(E), 0)
        T.sod_edge(g, rng, E if sg > 0 else E[::-1], o, h=thick * 1.02, seed=seed + 5 + e, under=.02)
        T.fringe(g, rng, E - [0, 0, .005], o, 9, .16, .005, dead=.6)
    f = ok
    if bare:                                                         # places where the sod is thin and mossy
        nb = st.Noise(3100 + seed)
        f = lambda p: (nb(p[:, :3], .75, 3) > -.62 + .3 * bare) & (True if ok is None else ok(p))  # noqa: E731
    (hall_grass if B.COARSE > 1 else BT._grass_roof)(g, rng, S, dens, f, L=L, seed=seed, heads=heads, dead=dead, W=W)
    if moss:
        ar = np.linalg.norm(np.cross(S[1:, 1:] - S[:-1, :-1], S[:-1, 1:] - S[1:, :-1]), axis=-1).sum() / 2
        p, n, _ = T.scatter(rng, S, int(ar * moss * 22))
        k = nz(p + 60, .7, 3) > .12
        moss_lumps(g, rng, p[k], n[k], (.03, .11))
        p, n, _ = T.scatter(rng, S, min(2 if B.COARSE > 1 else 6, int(ar * moss * .25) + 1))
        T.cushions(g, rng, p, n, (.6, 1.5), tint=.85)
    return S


def bark_edge(g, rng, rf, xx, sg, up, reach=.07):
    s = xx[0]
    while s < xx[-1] - .06:
        w = rng.uniform(.30, .75)
        q = np.linspace(s, min(s + w, xx[-1]), 11)
        v = np.array([-.55, -.10, 0, .35, .7, 1.0])
        r = reach * rng.uniform(.5, 1.25)
        jag = 1 + .35 * NZ(np.stack([q * 11, 0 * q, 0 * q + s * 3], -1), 1.0, 2)
        jag[0] *= .6; jag[-1] *= .55
        Ln = rf.len(q)
        d = Ln[:, None] + np.where(v < 0, v * .35, v * r)[None] * np.where(v > 0, jag[:, None], 1)
        curl = rng.uniform(-.018, .03)
        P = rf.at(q[:, None], d, sg, up) + np.array([0, 0, 1.0]) * (-curl * np.clip(v, 0, 1) ** 2 * 1.0 + .004 * np.sin(q * 23 + s)[:, None] * np.clip(v, 0, 1))[..., None]
        P = P + np.array([0, 0, .0025]) * rng.normal()
        c = tint(rng, .30, .85, .06)
        fl = np.cross(P[1, 0] - P[0, 0], P[0, 1] - P[0, 0])[2] < 0
        st.sheet(g, "BirchBark", P, np.stack(np.broadcast_arrays(q[:, None] / .8 + rng.random(), d / .8), -1), c, flip=fl)
        s += w * rng.uniform(.82, .97)


def eaves_pole(g, rng, rf, sg, r, hooks, thick, hold):
    """The pole (or plank on edge) that keeps the sods from sliding, on crooks of juniper pegged through the boards."""
    Lx = rf.x2 - rf.x1
    m = max(1, int(np.ceil(Lx / 6.5)))
    o_ = .06 if thick > .2 else 0.0                                     # thick sods bulge: the pole lies further out
    for i in range(m):
        a, b = rf.x1 - .02 + (Lx + .04) * i / m - (.22 if i else 0), rf.x1 - .02 + (Lx + .04) * (i + 1) / m
        xs = np.array([a, b])
        lift = (.035 if i % 2 else 0) + r * .95
        q = [rf.at(x, float(rf.len(x)) - .035 + o_, sg, lift) for x in xs]
        if hold == "pole":
            B.log(g, q[0], q[1], r * 2, r * 2.15, rng, LB, p=2.1, col=tint(rng, .75, 1.0), checks=4, bow=.0010, ds=.08, wob=.10, nc=18)
        else:
            nn = rf.frame(np.array([a]), sg)[1][0]
            B.plank(g, q[0] + nn * .05, q[1] + nn * .05, r * 2.6, .045, rf.frame(np.array([a]), sg)[0][0], rng, SP, tint(rng, .8, 1.0), splits=2, bow=.0)
    for x in np.arange(rf.x1 + rng.uniform(.25, .5), rf.x2 - .15, hooks):
        x = x + rng.normal(0, .07)
        Ln = float(rf.len(x))
        c = [rf.at(x, Ln + dd + o_, sg, uu) for dd, uu in ((-.55, .02), (-.20, .005), (.02, .0), (.075, .03), (.085, .10), (.06, r * 2 + .10), (.02, r * 2 + .17))]
        c = np.array(c) + rng.normal(0, .006, (7, 3))
        t = np.linspace(0, 1, 22) * 6
        P = np.stack([np.interp(t, np.arange(7), c[:, j]) for j in range(3)], 1)
        P[1:-1] = (P[:-2] + P[1:-1] * 2 + P[2:]) / 4
        P[1:-1] = (P[:-2] + P[1:-1] * 2 + P[2:]) / 4
        st.tube(g, LB, P, np.linspace(.026, .019, 22) * rng.uniform(.85, 1.15), 9, tint(rng, .5, .85), wob=.18, seed=rng.random() * 9)


def barge(g, rng, rf, w=.24, t=.045, top=.10, ends=(True, True), cross=.35, lift=0.0, mat=SP, col=(.75, 1.0), cap=False, carve=None, x_off=.03, low=.02, tail=.10, pegs=True):
    """Wind boards along the gable edges; crossed at the ridge by 'cross' metres. top: how far they stand above the roof boards."""
    for e, sx in ((0, -1), (1, 1)):
        if not ends[e]:
            continue
        x = rf.x2 + x_off if sx > 0 else rf.x1 - x_off
        sl = float(rf.slope(np.array(x)))
        c = 1 / np.sqrt(1 + sl * sl)
        for i, sg in enumerate((-1, 1)):
            xx = x + sx * (t * 1.05 * i if cross else 0)
            down, nn = rf.frame(np.array([x]), sg)
            down, nn = down[0], nn[0]
            Ln = float(rf.len(np.array(x))) + tail
            o = rf.at(x, 0.0, sg, top - w / 2)
            o = np.array([xx, o[1], o[2]])
            a = o - down * (cross if cross else (w / 2) * sl * .0)
            if not cross:
                a = o - down * (sl * (w / 2 - top) * 0)
            b = o + down * Ln
            if carve:
                carve(g, rng, a, b, w, t, np.array([sx, 0, 0.0]), sg)
            else:
                k = Geo()
                B.plank(k, a, b, w, t, np.array([sx, 0, 0.0]), rng, mat, tint(rng, *col), splits=2, wane=.007, ds=.08, jag=.012, taper=(1.0, .92), nf=8)
                if lift and cross:
                    horn(k, o, down, nn, cross, lift, .5)
                g.join(k)
            if pegs:
                for q in np.arange(.35, Ln - .2, .85):
                    B.trenail(g, a + down * (cross + q) + np.array([sx * t / 2, 0, 0]) + nn * rng.normal(0, .03), (sx, 0, 0), rng, .013, .012)
        if cap:
            for sg in (-1, 1):
                down, nn = rf.frame(np.array([x]), sg)
                a, b = rf.at(x - sx * .06, .02, sg, top + .03), rf.at(x - sx * .06, float(rf.len(np.array(x))) + tail * .6, sg, top + .03)
                B.plank(g, a, b, .20, .032, nn[0], rng, mat, tint(rng, *col), splits=2)


def shake_roof(g, rng, rf, w=(.085, .145), L=.50, expo=.175, t=.017, tip="round", tar=(.30, .20, .135), age=.5, mat=SP, moss=.4, miss=.004, slip=.012, ridge="boards", curl=.012, sides=(-1, 1), d0=.10, green=.5, seed=0, xr=None, nu=5, nv=5, under=.0, fresh=.02):
    """Riven shakes in overlapping rows, each its own width, thickness, tint and warp."""
    x1, x2 = xr or (rf.x1 - .02, rf.x2 + .02)
    nz = st.Noise(5100 + seed)
    tar = np.array(tar)
    for sg in sides:
        O, W_, Ls, Ys, Ns, Cs = [], [], [], [], [], []
        xm = np.linspace(x1, x2, 40)
        Lmax = float(rf.len(xm).max())
        nrow = int((Lmax - d0) / expo) + 1
        for r in range(nrow):
            x = x1 - rng.random() * w[1] * .8
            xs, ws = [], []
            while x < x2:
                ww = rng.uniform(*w)
                xs.append(x + ww / 2); ws.append(ww)
                x += ww + rng.uniform(.001, .007)
            xs, ws = np.array(xs), np.array(ws)
            k = (xs - ws / 2 > x1 - .03) & (xs + ws / 2 < x2 + .03) & (rng.random(len(xs)) > miss)
            xs, ws = xs[k], ws[k]
            n = len(xs)
            dl = rf.len(xs) + .045 - r * expo + rng.normal(0, .006, n) + .010 * nz(np.column_stack([xs * .8, 0 * xs + r * .4]), 1.0, 2)
            k = rng.random(n) < slip
            dl = dl + k * rng.uniform(.02, .10, n)
            l = L * rng.uniform(.93, 1.06, n)
            ok = dl > d0 + .05
            xs, ws, dl, l, n = xs[ok], ws[ok], dl[ok], l[ok], int(ok.sum())
            if not n:
                continue
            up0 = np.where(dl - l > 0, .004, .004)
            l = np.minimum(l, dl)
            a = rf.at(xs, dl - l, sg, .004)
            b = rf.at(xs, dl, sg, t * 2.05 if r else t * .9)
            y = norm(b - a)
            _, nn = rf.frame(xs, sg)
            nn = norm(nn - y * (nn * y).sum(1, keepdims=True))
            rot = (rng.normal(0, .012, n) + k[ok] * rng.normal(0, .06, n))[:, None]
            xd = norm(np.cross(y, nn))
            y = norm(y + xd * rot)
            e = np.clip(age + .32 * nz(np.column_stack([xs, dl]), .55, 3) + rng.normal(0, .17, n), 0, 1)[:, None]
            c = tar * rng.uniform(.75, 1.35, (n, 1)) * (1 - e) + np.array([.86, .84, .80]) * rng.uniform(.72, 1.0, (n, 1)) * e
            fr = rng.random(n) < fresh
            c[fr] = np.array([.95, .74, .50]) * rng.uniform(.7, 1, (fr.sum(), 1))
            gr = np.clip(green * (.45 + .9 * nz(np.column_stack([xs + 50, dl]), .7, 3)), 0, .85)[:, None]
            c = c * (1 - gr) + c * np.array([.80, .95, .52]) * gr
            O.append(a); W_.append(ws); Ls.append(l); Ys.append(y); Ns.append(nn); Cs.append(c)
        O, W_, Ls, Ys, Ns, Cs = map(np.concatenate, (O, W_, Ls, Ys, Ns, Cs))
        B.shakes(g, (O, norm(np.cross(Ys, Ns)), Ys, Ns), W_, Ls, t, rng, mat, tip, np.clip(Cs, 0, 1), curl=curl, nu=nu, nv=nv)
        if moss:                                                     # cushions sit in the steps between the rows
            m = rng.poisson(moss * 9 * (x2 - x1) * Lmax)
            i = rng.integers(0, len(O), m)
            wet = nz(np.column_stack([O[i, 0] + 80, O[i, 1], O[i, 2]]), .5, 3) > rng.uniform(-.1, .55, m)
            i = i[wet]
            p = O[i] + Ys[i] * (Ls[i] - expo - rng.uniform(-.01, .03, len(i)))[:, None] + Ns[i] * t * 1.3 + np.cross(Ys[i], Ns[i]) * (rng.uniform(-.5, .5, len(i)) * W_[i])[:, None]
            moss_lumps(g, rng, p, norm(Ns[i] + [0, 0, .4]), (.012, .045))
            j = i[:min(0 if B.COARSE > 1 else 4, rng.poisson(moss * .12 * (x2 - x1) * Lmax))]
            T.cushions(g, rng, O[j] + Ys[j] * (Ls[j] - .03)[:, None] + Ns[j] * .01, norm(Ns[j] + [0, 0, .4]), (.5, 1.2), tint=.85)
    if ridge == "boards":
        n = max(1, int((x2 - x1) / 4.2))
        for i in range(n):
            a, b = x1 + (x2 - x1) * i / n - (.08 if i else .04), x1 + (x2 - x1) * (i + 1) / n + .04
            for sg in (-1, 1):
                q = [rf.at(x, .085, sg, t * 3.0 + .022 + (.026 if sg > 0 else 0)) for x in (a, b)]
                B.plank(g, q[0], q[1], .23, .030, rf.frame(np.array([a]), sg)[1][0], rng, SP, tint(rng, .55, .85), splits=2, wane=.008)
        for x in np.arange(x1 + .4, x2, .9):
            for sg in (-1, 1):
                B.trenail(g, rf.at(x + rng.normal(0, .05), .12, sg, t * 3 + .038 + (.026 if sg > 0 else 0)), rf.frame(np.array([x]), sg)[1][0], rng, .012, .012)


def plank_roof(g, rng, rf, w=(.20, .32), t=.032, col=(.70, 1.0), mat=SP, ridge=True, moss=.5, stones=0.0, bars=(), age=1.0):
    """Two layers of split boards down the slope, the upper ones covering the gaps; bars across them held by stones."""
    for lay in (0, 1):
        for sg in (-1, 1):
            x = rf.x1 - .03 + (.12 if lay else 0)
            while x < rf.x2 - .02:
                wd = rng.uniform(*w)
                xc = x + wd / 2
                if xc + wd / 2 > rf.x2 + .05:
                    break
                Ln = float(rf.len(xc)) + .05 + rng.normal(0, .02)
                nn = rf.frame(np.array([xc]), sg)[1][0]
                a, b = rf.at(xc + rng.normal(0, .01), .0, sg, t * (.6 + 1.05 * lay)), rf.at(xc + rng.normal(0, .012), Ln, sg, t * (.6 + 1.05 * lay))
                B.plank(g, a, b, wd, t, nn, rng, mat, tint(rng, *col) * (1 if lay else .8), splits=rng.poisson(1.6), wane=.012, cup=-.006 if lay else .004, ds=.09, ends=(False, True))
                x += wd + rng.uniform(.03, .07)
    if ridge:
        n = max(1, int((rf.x2 - rf.x1) / 4.0))
        for i in range(n):
            a, b = rf.x1 + (rf.x2 - rf.x1) * i / n - .05, rf.x1 + (rf.x2 - rf.x1) * (i + 1) / n + .05
            for sg in (-1, 1):
                q = [rf.at(x, .09, sg, t * 2.9 + (.028 if sg > 0 else 0)) for x in (a, b)]
                B.plank(g, q[0], q[1], .26, .034, rf.frame(np.array([a]), sg)[1][0], rng, SP, tint(rng, *col), splits=2, wane=.01)


_LUMP = None


def moss_lumps(g, rng, p, N, s=(.03, .09), col=(.62, .56, .40)):
    """Small moss cushions as lumps (about 90 triangles each), many at once."""
    global _LUMP
    if not len(p):
        return
    if _LUMP is None:
        v, f = X.icosphere(1)
        k = v[f][:, :, 2].min(1) > -.55
        _LUMP = (v, f[k])
    v, f = _LUMP
    n, m = len(p), len(v)
    N = norm(np.asarray(N, float))
    a = norm(np.cross(N, norm(rng.normal(size=(n, 3)))))
    b = np.cross(N, a)
    r = rng.uniform(*s, (n, 1, 1)) * rng.uniform(.6, 1.3, (n, 1, 1))
    q = v[None] * (1 + .45 * NZ(v[None] * 1.4 + rng.random((n, 1, 3)) * 60, 1.0, 2))[..., None]
    st1 = rng.uniform(.7, 1.6, (n, 1))
    P = p[:, None] + (a[:, None] * (q[..., :1] * st1[..., None]) + b[:, None] * q[..., 1:2] + N[:, None] * q[..., 2:] * .55) * r
    uv = (np.stack([q[..., 0], q[..., 1]], -1) * r / st.tile("Moss")) + rng.random((n, 1, 2))
    c = np.array(col) * rng.uniform(.7, 1.25, (n, 1, 1)) * (.62 + .38 * np.clip(q[..., 2:] + .4, 0, 1))
    c = c * (1 + rng.normal(0, .09, (n, 1, 3)))
    g.add("Moss", P.reshape(-1, 3), (f[None] + np.arange(n)[:, None, None] * m).reshape(-1, 3), uv.reshape(-1, 2), np.clip(c, 0, 1).reshape(-1, 3))


# ------------------------------------------------------------------------------------------------ inside, around
def floor(g, x1, x2, y1, y2, z, rng, mat="ST_Trodden", col=.95):
    n, m = max(4, int((x2 - x1) / .25)), max(4, int((y2 - y1) / .25))
    X_, Y_ = np.meshgrid(np.linspace(x1, x2, n), np.linspace(y1, y2, m), indexing="ij")
    P = np.stack([X_, Y_, z + .02 * NZ(np.stack([X_, Y_], -1), 1.6, 3)], -1)
    st.sheet(g, mat, P, np.stack([X_, Y_], -1) / st.tile(mat), col)


def hearth(g, rng, c, a=.75, b=.5, z=0.0):
    """A stone-ringed fireplace on the floor: ash, charcoal, a few half-burnt logs."""
    n = max(8, int(2 * (a + b) * 1.6 / .30))
    for t in np.arange(n) / n * 2 * np.pi:
        X.loose(g, (c[0] + a * np.cos(t), c[1] + b * np.sin(t)), rng.uniform(.24, .36), rng, z=z - .04, sink=.1)
    x = np.linspace(-1, 1, 16)
    X_, Y_ = np.meshgrid(x * a, x * b, indexing="ij")
    P = np.stack([c[0] + X_, c[1] + Y_, z + .03 + .05 * (1 - smooth(np.hypot(X_ / a, Y_ / b), .3, 1.0)) + .01 * NZ(np.stack([X_, Y_], -1), 6, 2)], -1)
    st.sheet(g, "AshCharcoal", P, np.stack([X_, Y_], -1), .9)
    for k in range(4):
        q = rng.random() * 3.14
        d = np.array([np.cos(q), np.sin(q), .10]) * min(a, b) * .55
        o = np.array([c[0] + rng.normal(0, .06), c[1] + rng.normal(0, .05), z + .13])
        st.pole(g, TP, o - d, o + d, .045, rng, sides=8, col=(.5, .45, .42))


def split_wood(g, rng, a, d, r, col=None, shape=None):
    """A split billet: wedge of a log, bark left on the round side."""
    a, d = np.asarray(a, float), np.asarray(d, float)
    L = np.linalg.norm(d)
    D = d / L
    s = norm(np.cross(D, rng.normal(size=3)))
    u = np.cross(D, s)
    f = rng.uniform(.9, 1.9)                                                        # the wedge's angle
    m = 6
    th = np.linspace(-f / 2, f / 2, m)
    ring = np.vstack([np.column_stack([np.cos(th), np.sin(th)]) * r * 1.9, [[rng.uniform(0, .25) * r, 0]]]) - [r * 1.0, 0]
    k = len(ring)
    t = np.linspace(0, 1, 5)
    q = ring[None] * (1 + .10 * NZ(np.stack([np.repeat(t[:, None] * 2 + rng.random() * 50, k, 1), np.repeat(np.arange(k)[None] * 1.3, 5, 0), np.zeros((5, k))], -1), 1.0, 2))[..., None]
    P = a + D * (t * L)[:, None, None] + s * q[..., :1] + u * q[..., 1:]
    c = (np.array([.92, .80, .62]) if rng.random() < .45 else np.array([.80, .78, .74])) * rng.uniform(.6, 1.0) if col is None else np.asarray(col)
    tl = st.tile(SP)
    o = rng.random(2)

    def side(idx, mat, cc):
        for i, j in zip(idx[:-1], idx[1:]):
            Q = P[:, [i, j]]
            n = np.cross(Q[1, 0] - Q[0, 0], Q[0, 1] - Q[0, 0])
            mid = Q.mean((0, 1)) - P.mean((0, 1))
            w = np.linalg.norm(Q[0, 1] - Q[0, 0])
            st.sheet(g, mat, Q, np.stack(np.broadcast_arrays((np.array([0, w])[None] + i * .1) / tl + o[0], (t * L)[:, None] / tl + o[1]), -1), cc, flip=n @ mid < 0)
    bark = rng.random() < .7
    side(list(range(m)), "BirchBark" if bark and rng.random() < .5 else LB, np.array([.55, .5, .45]) if bark else c)
    side([m - 1, k - 1, 0], "FreshSplitWood" if rng.random() < .30 else SP, c * [1, .97, .92])
    for e, sg in ((0, -1), (-1, 1)):
        Q = P[e]
        F = np.array([(k - 1, i, i + 1) for i in range(m - 1)])
        n = np.cross(Q[F[0, 1]] - Q[F[0, 0]], Q[F[0, 2]] - Q[F[0, 0]])
        if n @ (D * sg) < 0:
            F = F[:, ::-1]
        g.add(EG, Q, F, np.stack([.5 + ring[:, 0] * 2.2 + r * 1.2, .5 + ring[:, 1] * 2.2], 1), np.clip(c * 1.0, 0, 1), np.repeat((D * sg)[None], k, 0))


def woodpile(g, rng, at, L=2.0, H=1.1, D=.45, roofed=False):
    """Split wood stacked against a wall between two stakes, on bearers."""
    for s in (-1, 1):
        B.log(g, at(-L / 2 - .05, s * D * .3, .05), at(L / 2 + .05, s * D * .3, .05), .09, .09, rng, LB, checks=1, col=(.55, .52, .46))
    z, k = .13, 0
    top = lambda x: H * (1 - .20 * max(0, abs(x) / (L / 2) - .55) ** 1.2) + .05 * float(NZ(np.array([[x * 2, k * .0, L]]), 1.0, 2)[0])  # noqa: E731
    while z < H + .05:
        x = -L / 2 + rng.uniform(.0, .07)
        while x < L / 2 - .03:
            r = rng.uniform(.045, .078)
            if z + r < top(x) + .06:
                y0 = rng.normal(0, .03)
                l = D * rng.uniform(.88, 1.12)
                q = at(x + r, y0 - l / 2, z + r * .8 + rng.normal(0, .01))
                split_wood(g, rng, q, at(x + r + rng.normal(0, .012), y0 + l / 2, z + r * .8 + rng.normal(0, .012)) - q, r)
            x += r * rng.uniform(1.65, 2.0)
        z += rng.uniform(.092, .110); k += 1
    for sg in (-1, 1):
        for y in (-D * .25, D * .25):
            st.pole(g, LB, at(sg * (L / 2 + .06), y, -.1), at(sg * (L / 2 + .11), y, H + rng.uniform(.05, .25)), .035, rng, sides=9, col=tint(rng, .5, .8))


def ladder(g, rng, a, b, w=.5, rungs=None, r=.038):
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a)
    D = (b - a) / L
    s = norm(np.cross(D, Z3))
    for q in (-1, 1):
        B.log(g, a + s * q * w * .5, b + s * q * w * .42, r * 2, r * 2, rng, LB, checks=2, col=tint(rng, .7, 1), ds=.10, nc=12, taper=.15, bow=.004)
    n = rungs or int(L / .33)
    for i in range(n):
        t = (i + .6) / n
        p = a + D * L * t
        h = w * (.5 - .08 * t) + .05
        st.pole(g, SP, p - s * h, p + s * h, .018, rng, sides=8, col=tint(rng, .7, 1), n=6)


def steps(g, rng, at, z, w=.9, n=4, run=.27, mat=SP):
    """A plank stair of n treads between two strings, up to height z. at: foot of the wall below the door, y out."""
    h = z / (n + 1)
    for s in (-1, 1):
        a, b = at(s * w / 2, run * (n + .6), -.05), at(s * w / 2, .02, z - .02)
        B.plank(g, a, b, .24, .055, at.v(s, 0, 0), rng, LB, tint(rng, .6, .85), splits=1)
    for i in range(n):
        zz = h * (i + 1)
        y = run * (n - i) - .08
        for k in range(2):
            B.plank(g, at(-w / 2 - .04, y - .12 + .13 * k, zz), at(w / 2 + .04, y - .12 + .13 * k, zz + rng.normal(0, .004)), .125, .042, (0, 0, 1), rng, mat, tint(rng, .8, 1), splits=1)


def tub(g, at, rng, **k):
    R.tub(g, at, rng, **k)


def louvre(g, rng, rf, x, w=.95, d=.62, h=.42, soot=True):
    """A smoke hole astride the ridge under its own little two-sided roof on short posts."""
    zr = float(rf.ridge(np.array(x)))
    for sx in (-1, 1):
        for sy in (-1, 1):
            p = np.array([x + sx * (w / 2 - .05), sy * (d / 2 - .04), zr - .18])
            B.beam(g, p, p + [0, 0, h + .18], .075, .075, rng, up=(0, 1, 0), col=(.36, .31, .27), checks=1, ds=.08)
    for sy in (-1, 1):
        B.plank(g, (x - w / 2 - .02, sy * d / 2, zr + .02), (x + w / 2 + .02, sy * d / 2, zr + .02), .30, .03, (0, sy, 0), rng, SP, (.40, .34, .29), splits=1)
    for sx in (-1, 1):
        B.plank(g, (x + sx * w / 2, -d / 2, zr + .06), (x + sx * w / 2, d / 2, zr + .06), .24, .03, (sx, 0, 0), rng, SP, (.38, .33, .28), splits=1)
        B.plank(g, (x + sx * w / 2, -d / 2 - .02, zr + h - .02), (x + sx * w / 2, d / 2 + .02, zr + h - .02), .09, .03, (sx, 0, 0), rng, SP, (.38, .33, .28), splits=0)
    q = np.array([[x - w / 2, -d / 2, zr + .0], [x + w / 2, -d / 2, zr + .0], [x + w / 2, d / 2, zr + .0], [x - w / 2, d / 2, zr + .0]])
    g.add("Peat", q, [(0, 1, 2), (0, 2, 3)], q[:, :2], .06, np.repeat([[0, 0, 1.0]], 4, 0))
    r2 = Roof(w, d, zr + h, zr + h + d * .36, oe=.16, og=.13, sag=0, x0=x)
    shake_roof(g, rng, r2, w=(.09, .15), L=.30, expo=.13, t=.014, tip="axe", moss=0, age=.35, d0=.02, seed=int(abs(x) * 10))
    if soot:
        c = np.array([x, 0, zr])
        g.paint(lambda P, N: (1 - .62 * np.exp(-(((P[:, 0] - c[0] - .2) / .75) ** 2 + (P[:, 1] / .8) ** 2)) * (P[:, 2] > zr - .7))[:, None], (SP, LB, TP, "LivingTurf"))


# ------------------------------------------------------------------------------------------------ more wood
def horn(k, o, down, nn, L, lift=.16, thin=.45):
    """Bends the upper L metres of a wind board (geometry bag k) up and thins it to a blunt curl; o: apex, down: along the board, nn: up."""
    for m in k.p:
        q = []
        for (p, n, uv, c, t, u1) in k.p[m]:
            p = p.astype(float)
            s = np.clip(-((p - o) @ down) / L, 0, 1.2)
            v = (p - o) @ nn
            f = 1 - (1 - thin) * s ** 1.6
            p = p + nn * (v * (f - 1) + lift * s ** 2)[:, None]
            q.append((p.astype("f4"), n, uv, c, t, u1))
        k.p[m] = q


def braid(kind="ring", dense=260):
    """Strands of an interlace that repeats every 2 units along s, across -1..1. -> list of (s, v, height) polylines, height .35 .. 1 for under .. over"""
    t = np.linspace(0, 2, dense, endpoint=False)
    out = []
    if kind == "ring":                                        # Borre ring-chain: two strands cross, a ring binds every crossing
        for ph in (0, 1):
            out.append((t, .74 * np.sin(np.pi * (t + ph)), .72 + .28 * np.sin(2 * np.pi * t * 2 + np.pi * ph)))
        a = np.linspace(0, 2 * np.pi, dense)
        for c in (0.0, 1.0):
            out.append((c + .31 * np.cos(a), .52 * np.sin(a), .72 + .28 * np.sin(4 * a + .8 + np.pi * c)))
    else:                                                     # Jelling-like ribbon: two slack loops with thin tendrils
        for ph in (0, 1):
            out.append((t + .16 * np.sin(2 * np.pi * (t + ph / 2)), .66 * np.sin(np.pi * (t + ph)), .7 + .3 * np.sin(2 * np.pi * t + .8 + np.pi * ph)))
        for ph in (0, 1):
            out.append((t, -.30 * np.sin(np.pi * (t + ph)) + .42 * np.sin(2 * np.pi * (t + ph)) * .8, .62 + .3 * np.sin(2 * np.pi * t + 2.2 + np.pi * ph)))
    return out


def relief(S, V, kind, hw=.115):
    """height 0..1 of the carving at (S, V) in interlace units; the upper band cuts the one it crosses"""
    from scipy.spatial import cKDTree
    P = np.stack([np.mod(S, 2).ravel(), V.ravel()], 1)
    best, H_ = np.full(len(P), -1.0), np.zeros(len(P))
    for s, v, h in braid(kind):
        q = np.concatenate([np.stack([s + k, v], 1) for k in (-2, 0, 2)])
        d, i = cKDTree(q).query(P)
        x = d / hw
        hh = np.tile(h, 3)[i]
        prof = np.clip(1.25 * np.sqrt(np.clip(1 - (x * .95) ** 2, 0, 1)), 0, 1) - .55 * np.exp(-((np.abs(x) - .42) / .13) ** 2)      # a flat band with two scored lines
        k = (x < 1.45) & (hh > best)
        H_ = np.where(k, np.where(x < 1.05, np.clip(prof, 0, 1) * (.35 + .65 * hh), 0), H_)
        best = np.where(k, hh, best)
    return H_.reshape(S.shape)


def carved(g, rng, a, b, w, t, up, rng_s=None, kind="ring", mat=SP, col=None, depth=.017, ds=.0075, nz_=38, rim=.13, scale=None, fine=None, wane=.004, worn=.25):
    """A plank with cut relief on its good face. fine: (s0, s1) the carved stretch; elsewhere it is plain."""
    a, b, up = np.asarray(a, float), np.asarray(b, float), np.asarray(up, float)
    L = float(np.linalg.norm(b - a))
    M = st.frame(x=b - a, y=up)
    s0, s1 = fine or (.04, L - .04)
    xs = np.unique(np.concatenate([np.linspace(0, L, max(3, int(L / .09))), np.arange(s0 - .03, s1 + .03, ds)]).clip(0, L).round(5))
    e = .004
    zf = np.linspace(-1, 1, nz_) * (w / 2 - e)
    nr = len(xs)
    sc = scale or w * (1 - rim) / 2 * 1.08
    S, V = np.meshgrid((xs - s0) / (sc * 1.75), zf / (w / 2 * (1 - rim)), indexing="ij")
    h = relief(S, np.clip(V, -1.3, 1.3), kind)
    ins = smooth(xs, s0, s0 + .02) * (1 - smooth(xs, s1 - .02, s1))
    fld = (np.abs(V) < 1.02) * ins[:, None]
    wr = 1 - worn * np.clip(.5 + NZ(np.stack([S * .5, V, 0 * S], -1), 1.0, 2), 0, 1)
    Yf = t / 2 - fld * depth * (1 - h * wr)
    o1 = np.ones((nr, 1))
    sd = rng.random() * 50
    Z = np.concatenate([np.repeat(zf[None], nr, 0), o1 * w / 2, o1 * w / 2, o1 * w / 2 * .9, -o1 * w / 2 * .9, -o1 * w / 2, -o1 * w / 2], 1)
    Y = np.concatenate([Yf, o1 * (t / 2 - e), o1 * (-t / 2 + e), -o1 * t / 2, -o1 * t / 2, o1 * (-t / 2 + e), o1 * (t / 2 - e)], 1)
    X_ = np.repeat(xs[:, None], Z.shape[1], 1)
    zz = Z / (w / 2)
    Z = Z + np.sign(zz) * np.clip((np.abs(zz) - .8) / .2, 0, 1) * wane * NZ(np.stack([X_ * 1.2 + sd, np.sign(zz) * 5, 0 * X_], -1), 1.0, 3)
    Y = Y + .0012 * NZ(np.stack([X_ * 3 + sd, Z * 30, 0 * X_], -1), 1.0, 2)
    P = a + np.stack([X_, Y, Z], -1) @ M.T
    c0 = tint(rng, .85, 1.0) if col is None else np.asarray(col, float)
    dk = np.zeros_like(Z)
    dk[:, :nz_] = fld * (1 - smooth(h, .06, .40))
    C = np.clip(c0 * (1 - .74 * dk)[..., None], 0, 1)
    per = np.concatenate([[0], np.cumsum(np.hypot(np.diff(np.append(Z[0], Z[0, 0])), np.diff(np.append(Y[0], Y[0, 0]))))])
    tl = st.tile(mat)
    u0, v0 = rng.random(2)
    B.skin(g, mat, P, np.repeat(per[None], nr, 0) / tl + u0, np.concatenate([X_, X_[:, :1]], 1) / tl + v0, C)
    for i, s in ((0, -1), (-1, 1)):
        F = B._strip_cap(nz_, P.shape[1])
        Q = P[i]
        if (np.cross(Q[F[:, 1]] - Q[F[:, 0]], Q[F[:, 2]] - Q[F[:, 0]]) @ (M[:, 0] * s)).sum() < 0:
            F = F[:, ::-1]
        g.add(EG, Q, F, np.stack([.5 + Z[i] * 1.6, .62 + Y[i] * 1.6], 1), C[i] * .8, np.repeat((M[:, 0] * s)[None], len(Q), 0))


def jamb_carver(kind="ring"):
    def f(g, at, x, w, h, rng):
        B.beam(g, at(x, -.05, -.02), at(x, -.05, h + .04), w * .92, .16, rng, up=at.v(0, 1, 0), checks=1, col=(.7, .66, .6), p=8)
        carved(g, rng, at(x, .05, .02), at(x, .05, h + .02), w, .075, at.v(0, 1, 0), kind=kind, fine=(.22, h - .05), col=tint(rng, .85, 1.0), ds=.006, nz_=36)
    return f


def carved_barge(g, rng, rf, w=.34, t=.055, top=.12, cross=.75, ends=(True, True), kind="ring", len_=2.6, foot=1.0, tail=.12, lift=.22):
    """Wind boards with cut interlace near the crossing and at the foot, their crossed ends swept up."""
    for e, sx in ((0, -1), (1, 1)):
        if not ends[e]:
            continue
        x = rf.x2 + .03 if sx > 0 else rf.x1 - .03
        for i, sg in enumerate((-1, 1)):
            down, nn = rf.frame(np.array([x]), sg)
            down, nn = down[0], nn[0]
            Ln = float(rf.len(np.array(x))) + tail
            o = rf.at(x, 0.0, sg, top - w / 2) + [sx * t * 1.06 * i, 0, 0]
            k = Geo()
            if len_:
                carved(k, rng, o - down * cross, o + down * len_, w, t, (sx, 0, 0), kind=kind, fine=(cross + (.34 if i == 0 else .04), cross + len_ - .06))
                horn(k, o, down, nn, cross, lift, .42)
                m = o + down * (len_ - .02)
                f = Ln - foot if foot else Ln
                B.plank(k, m - np.array([sx, 0, 0]) * .012, o + down * (f + .05), w * .985, t * .92, (sx, 0, 0), rng, SP, tint(rng, .8, 1), splits=2, wane=.006, nf=8, jag=.004)
                if foot:
                    carved(k, rng, o + down * f, o + down * Ln, w, t, (sx, 0, 0), kind=kind, fine=(.05, foot - .06))
            else:
                B.plank(k, o - down * cross, o + down * Ln, w, t, (sx, 0, 0), rng, SP, tint(rng, .8, 1), splits=3, wane=.007, nf=8)
                horn(k, o, down, nn, cross, lift, .42)
            g.join(k)
            for q in np.arange(.5, Ln - .2, .8):
                B.trenail(g, o + down * q + np.array([sx * t / 2, 0, 0]) + nn * w * .43, (sx, 0, 0), rng, .012, .012)


def rail(g, rng, pts, h=.95, posts=1.2, mid=True):
    """A pole rail along ground points (n, 3)."""
    for a, b in zip(pts[:-1], pts[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = max(1, int(round(np.linalg.norm(b - a) / posts)))
        for i in range(n + 1):
            p = a + (b - a) * i / n
            B.log(g, p, p + [rng.normal(0, .012), rng.normal(0, .012), h + rng.uniform(.0, .05)], .085, .085, rng, up=(0, 1, 0), checks=2, col=tint(rng, .75, 1), ends=(False, True), ds=.10, nc=12)
        d = norm(b - a) * .10
        st.pole(g, LB, a - d + [0, 0, h - .02], b + d + [0, 0, h - .02 + rng.normal(0, .01)], .036, rng, sides=10, col=tint(rng, .8, 1))
        if mid:
            st.pole(g, LB, a - d + [0, 0, h * .52], b + d + [0, 0, h * .52 + rng.normal(0, .015)], .029, rng, sides=9, col=tint(rng, .75, .95))


def coil(g, c, rng, R0=.24, d=.024, turns=6, layers=3, mat="TarredRope", up=(0, 0, 1), col=.9):
    M = st.frame(x=(1, .0, .0) if abs(up[0]) < .9 else (0, 1, 0), z=np.asarray(up, float))
    for k in range(layers):
        a = np.linspace(0, 6.283 * turns, 26 * turns)
        r = R0 - a / 6.283 * d * .95 * (1 if k % 2 == 0 else .9) + rng.normal(0, .003)
        q = np.stack([np.cos(a + k) * r * (1 + .03 * np.sin(a * 1.3)), np.sin(a + k) * r, d * (.5 + k * .85) + .004 * np.sin(a * 3.1)], 1)
        st.rope(g, q @ M.T + c, d, mat, 7, col)


def hung_fish(g, rng, at, L, z, step=(.12, .2), sides=(1,), tail=1.0):
    """Split cod by their tails over a pole that runs along at's x from -L/2 to L/2 at height z (the pole too)."""
    st.pole(g, LB, at(-L / 2 - .15, 0, z), at(L / 2 + .15, 0, z), .028, rng, sides=8, col=tint(rng, .7, .95))
    k = Geo()
    x = -L / 2 + .06
    while x < L / 2 - .04:
        if rng.random() < .9:
            l = rng.uniform(.44, .64)
            t = np.linspace(0, 1, 13)
            wd = np.interp(t, [0, .05, .13, .22, .45, .72, .93, 1], [.052, .040, .013, .028, .062, .080, .070, .045]) * rng.uniform(.85, 1.15)
            u = np.linspace(-1, 1, 7)
            ya, cv = rng.normal(0, .8), rng.uniform(.25, .75) * rng.choice([-1, 1])
            lo = np.stack([u[None] * wd[:, None], cv * (np.abs(u[None]) ** 1.6) * wd[:, None] + (.025 * np.sin(t * 2.6 + ya))[:, None], np.repeat(-(t * l)[:, None], 7, 1)], -1)
            lo += .006 * NZ(lo * 14 + rng.random(3) * 50, 1.0, 3)[..., None]
            lo = lo @ st.rotz(ya).T
            P = at(x, .035 * rng.choice([-1, 1]), z - .005) + lo @ at.M.T
            n = norm(np.cross(P[1:-1, 2:] - P[1:-1, :-2], P[2:, 1:-1] - P[:-2, 1:-1]))
            n = np.pad(n, ((1, 1), (1, 1), (0, 0)), mode="edge")
            th = (.011 * (1 - .75 * np.abs(u) ** 3))[None, :, None] + .003
            tl = st.tile("RawHide")
            uv = np.stack([lo[..., 0] / tl + rng.random(), lo[..., 2] / tl + rng.random()], -1)
            cc = np.array([.74, .62, .44]) * rng.uniform(.6, 1.0) * (1 - .35 * (1 - np.abs(u)) ** 3)[None, :, None] * (.8 + .3 * NZ(lo * 20 + 5, 1.0, 2))[..., None]
            st.sheet(k, "RawHide", P + n * th, uv, np.clip(cc, 0, 1)); st.sheet(k, "RawHide", P - n * th, uv, np.clip(cc * [.62, .60, .60], 0, 1), flip=True)
            for q in (0, -1):
                st.sheet(k, "RawHide", np.stack([(P + n * th)[:, q], (P - n * th)[:, q]], 1), np.stack([uv[:, q], uv[:, q] + .01], 1), .5, flip=q == 0)
            a = np.linspace(0, 6.283, 9)
            st.rope(k, np.array([at(x + np.sin(q) * .008, np.cos(q) * .034, z + .010 + np.sin(q) * .034) for q in a]), .007, "HempRope", 4, (.6, .55, .45))
        x += rng.uniform(*step)
    g.join(k)


def fish_rack(g, rng, at, L=3.4, h=2.05, bays=None):
    """Hjell: crossed poles in pairs, long poles between them, cod hung by the tail in two heights."""
    n = bays or max(2, int(L / 1.8) + 1)
    for i in range(n):
        x = -L / 2 + L * i / (n - 1)
        for s in (-1, 1):
            B.log(g, at(x + s * .03, s * .72, -.12), at(x + s * .03 + rng.normal(0, .03), -s * .12, h + .26), .095, .095, rng, DW, up=at.v(1, 0, 0), checks=2, col=tint(rng, .7, 1.0), taper=.25, nc=12, ds=.12, bow=.006)
        c = np.linspace(0, 6.283 * 3.5, 40)
        st.rope(g, np.array([at(x + np.cos(q) * .075, np.sin(q) * .085, h + .03 + q * .003) for q in c]), .014, "HempRope", 6, (.62, .56, .46))
    for z in (h + .02, h * .60):
        for s in ((0,) if z > h else (-1, 1)):
            y = s * .72 * (1 - z / (h + .1)) * .95 + s * .05
            hung_fish(g, rng, R.At(at(0, y, 0), at.v(0, 1, 0)), L, z)


def sod_wall(g, rng, path, Hw, foot=.42, seed=0, ops=(), res=1.0, batter=.10, moss=.55, size=None):
    """Turf wall on a stone footing along a path (outside on the right). Hw: height or function of (n, 2) points. ops: (centre s, half width) gaps."""
    fz = lambda s: foot + .09 * NZ(np.column_stack([np.asarray(s, float) * .55, 0 * np.asarray(s, float) + seed]), 1.0, 2)  # noqa: E731
    F = X.Face(path.L, fz, rng, closed=path.closed, blocked=[(c - w, c + w, 9.0) for c, w in ops], size=size or (lambda z: (.42, .28)), maxh=.42, big=.2)
    pl = X.OnPath(path, 0, batter)
    F.build(g, pl, rng, X.ROCK, jut=.045, depth=(.3, .48))
    X.core(g, pl, path.L, lambda s: fz(s) + .02, rng, back=.20, closed=path.closed, col=.45)
    Hs = BT.outline(path, Hw, 30 + seed, .035)
    mz = st.Noise(12 + seed)
    skip = (lambda s, z: np.any([np.abs(np.asarray(s) - c) < w for c, w in ops], 0)) if ops else None
    T.klambra(g, X.OnPath(path, -.055, batter), path.L, Hs, rng, z0=foot - .08, mossy=lambda s, z: float(np.clip(moss + 1.0 * mz(np.array([[s * .4, z, 0]]), 1.0, 2)[0], .2, .97)), skip=skip, res=res * (.72 if B.COARSE > 1 else 1), tufts=.45 if path.L > 40 else 1.0)
    X.core(g, X.OnPath(path, -.10, batter), path.L, lambda s: np.where(skip(s, 0), .02, Hs(s)) if skip else Hs(s), rng, back=.06, mat="Peat", closed=path.closed, col=.45)
    return Hs


def lash(g, c, a, b, r, rng, turns=5, d=.012, mat="HempRope", col=(.72, .64, .52)):
    """Rope wound crosswise round two poles that cross at c, along directions a and b."""
    a, b = norm(np.asarray(a, float)), np.asarray(b, float)
    b = norm(b - a * (a @ b))
    n = np.cross(a, b)
    t = np.linspace(0, 2 * np.pi * turns, 13 * turns)
    f = 1.0 + .12 * np.sin(t * .37)
    for sg in (1, -1):
        u, v = norm(a + sg * b), n
        q = np.asarray(c) + np.outer(np.cos(t) * f, u) * r * 1.55 + np.outer(np.sin(t) * f, v) * r * 2.05 + np.outer((t / t[-1] - .5) * d * turns * 1.1, norm(a - sg * b))
        st.rope(g, q, d, mat, 6, col)


def stilts(g, rng, PL, PW, zf, xs, ys, deck=(.18, .30), down=.5, brace=True, col=(.62, .95)):
    """Posts, crossed braces, beams, joists and a plank deck. The posts run on below ground for sloping shores."""
    tops = {}
    for x in xs:
        for y in ys:
            lean = rng.normal(0, .035, 2)
            p, q = np.array([x + lean[0], y + lean[1], -down]), np.array([x, y, zf - .24])
            r = rng.uniform(.115, .145)
            B.log(g, p, q, r * 2, r * 2, rng, LB, up=(0, 1, 0), checks=5, col=tint(rng, *col), taper=.12, ends=(False, True), bow=.003, wob=.07)
            tops[x, y] = q
            X.loose(g, (x + lean[0] + rng.normal(0, .1), y + lean[1] + rng.normal(0, .1)), rng.uniform(.34, .55), rng, z=-.10, sink=.1)
            for _ in range(2):
                a = rng.random() * 6.28
                X.loose(g, (x + np.cos(a) * .3, y + np.sin(a) * .3), rng.uniform(.18, .34), rng, z=-.05)
    if brace:
        for y in ys:
            for i, (x0, x1) in enumerate(zip(xs[:-1], xs[1:])):
                s = 1 if i % 2 else -1
                o = .15 * np.sign(y) if y else .15
                a, b = (x0, x1) if s > 0 else (x1, x0)
                B.log(g, (a, y + o, .30), (b, y + o, zf - .50), .10, .10, rng, LB, checks=2, col=tint(rng, *col), nc=12, ds=.12, bow=.004)
                for x_, z_ in ((a + (b - a) * .02, .33), (b, zf - .52)):
                    B.trenail(g, (x_, y + o * 1.35, z_), (0, np.sign(o), 0), rng, .016, .02)
        for x in (xs[0], xs[-1]):
            for y0, y1 in zip(ys[:-1], ys[1:]):
                o = .15 * np.sign(x)
                B.log(g, (x + o, y0, zf - .5), (x + o, y1, .32), .10, .10, rng, LB, checks=2, col=tint(rng, *col), nc=12, ds=.12, bow=.004)
    for y in ys:
        B.beam(g, (xs[0] - .38, y, zf - .13), (xs[-1] + .38, y, zf - .13), .23, .23, rng, col=tint(rng, *col), checks=5, p=3.4)
    x = -PL / 2 + .08
    while x < PL / 2:
        B.log(g, (x, -PW / 2 - rng.uniform(.03, .12), zf + .045), (x, PW / 2 + rng.uniform(.03, .12), zf + .045), .13, .13, rng, LB, p=2.8, checks=3, col=tint(rng, *col), nc=14, ds=.12, bow=.002)
        x += rng.uniform(.60, .72)
    y = -PW / 2 + .02
    while y < PW / 2 - .08:
        w = min(rng.uniform(*deck), PW / 2 - y)
        s = rng.uniform(-.4, .4)                                              # a joint somewhere in the length
        x0, x1 = -PL / 2 - rng.uniform(.03, .14), PL / 2 + rng.uniform(.03, .14)
        for a, b in ((x0, s * PL / 2), (s * PL / 2, x1)):
            B.plank(g, (a, y + w / 2, zf + .133 + rng.normal(0, .003)), (b, y + w / 2, zf + .133 + rng.normal(0, .003)), w - rng.uniform(.008, .02), .045, (0, 0, 1), rng, SP, tint(rng, .8, 1.0), splits=rng.poisson(2), wane=.008)
        y += w
    return zf + .156


def pent_roof(g, rng, x1, x2, y0, z0, y1, z1, cover="shakes", **k):
    """A one-sided roof against a wall: top edge at (y0, z0), foot at (y1, z1); y1 beyond y0 on the +y side."""
    sl = (z0 - z1) / (y1 - y0)
    hr = Roof(x2 - x1, 2 * (y1 - y0), z1, z0, oe=0, og=0, sag=0, x0=(x1 + x2) / 2)
    q = Geo()
    x = x1
    while x < x2 - .02:
        wd = min(rng.uniform(.17, .28), x2 - x)
        Ln = float(hr.len(np.array(x + wd / 2)))
        B.plank(q, hr.at(x + wd / 2, .0, 1, -.015), hr.at(x + wd / 2, Ln - .02, 1, -.015), wd - .006, .03, hr.frame(np.array([x]), 1)[1][0], rng, SP, np.array([.42, .37, .31]) * tint(rng, .8, 1.2), splits=1, nf=4, ds=.2, ends=(False, True))
        x += wd
    shake_roof(q, rng, hr, sides=(1,), ridge=None, xr=(x1 - .03, x2 + .03), d0=.0, **k)
    g.join(q.moved(np.eye(3), (0, y0, 0)))
    return hr


def slats(g, rng, a, b, out, z0, z1, rails, spacing=.16, w=(.06, .095), t=.032, lash_every=3, skip=None, off=.066, mat=SP, col=(.68, 1.0), rope_d=.010, rr=.055):
    """Split laths standing on end, tied to the rails behind them (Faroese hjallur)."""
    a, b, out = np.array([*a, 0.0]), np.array([*b, 0.0]), norm(np.array([*out, 0.0]))
    L = np.linalg.norm(b - a); D = (b - a) / L
    n = int(L / spacing)
    for i in range(n + 1):
        s = L * i / n + rng.normal(0, .008)
        if skip and skip(s):
            continue
        p = a + D * s + out * (off + rng.normal(0, .003))
        tl = D * rng.normal(0, .010)
        B.plank(g, p - tl + Z3 * (z0 + rng.normal(0, .02)), p + tl + Z3 * (z1 + rng.normal(0, .015)), rng.uniform(*w), t * rng.uniform(.85, 1.2), out, rng, mat, tint(rng, *col), splits=rng.poisson(.8), nf=4, ds=.14, wane=.006, jag=.012)
        if i % lash_every == 0:
            for z in rails:
                if z0 < z < z1:
                    c = p - out * off * .5 + Z3 * z
                    q = np.linspace(0, 2 * np.pi * 2.6, 26)
                    k = off * .5 + rr * .62
                    dd = norm(D + Z3 * (1 if (i // lash_every) % 2 else -1))
                    st.rope(g, c + np.outer(np.cos(q) * (w[1] * .72), dd) + np.outer(np.sin(q) * k * 1.25, out) + np.outer((q / q[-1] - .5) * .035, np.cross(dd, out)), rope_d, "HempRope", 5, (.74, .67, .55))

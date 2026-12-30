"""The parts of a timber house: log walls with notched corners, stave and board walls on sills, roofs of turf on birch bark, of shakes and of
split planks, doors, light holes, hearths, stairs, racks, wood piles. All in the house frame: ridge along X, ground at z 0."""
import numpy as np

import os
import sys

import tb as B
from tb import DW, EG, LB, SP, TP, Z3, NZ, norm, smooth, tint, st

import borrow as BO     # a faering and split cod from the harbour kit
import build as BT      # the stone-and-turf artist's recipes (frozen copy in lib/): their stones, sods and grass are used as they are
import carve as CV
import props as R
import stones as X
import turf as T
from st import Geo, Path

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stone_turf", "r2"))      # after lib/: only mend.py is taken from there
import mend as M_       # noqa: E402  the repaired parts both kits share: firewood, cod, turf walls, sod edges

M_.install(.68)
FAST = bool(os.environ.get("TB_FAST"))
BT.SHORE = X.ROCK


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
            r = np.clip(1 - d / (reach * (1 - .55 * np.clip(out / .4, 0, 1))), 0, 1)
            return np.where((P[:, 0] > self.x2 - .012) | (P[:, 0] < self.x1 + .012), .12 + .25 * (NZ(P + 5, .9, 2) > .25), r)      # wind boards stand in the rain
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
                a -= rng.normal(0, .035) + (rng.random() < .15) * rng.uniform(.03, .09); b += rng.normal(0, .035) + (rng.random() < .15) * rng.uniform(.03, .09)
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
                neck = [] if gab else [(c - p0, w * .58, rng.uniform(.76, .84)) for c in (-hl, hl) if p0 < c < p1]
                pa, pb = O + D * p0 + Z3 * zc, O + D * p1 + Z3 * zc
                j = out * rng.normal(0, .006)
                if e0 and e1 and rng.random() < .5:
                    pa, pb, neck = pb, pa, [((p1 - p0) - s, q, r) for s, q, r in neck]
                    e0, e1 = e1, e0
                B.log(g, pa + j, pb + j, wk, hh, rng, mat, p=p, col=tint(rng, *col), checks=max(1, int(rng.poisson(checks * (p1 - p0) / (2 * hl + .5)))), ends=(e0, e1), taper=.07 * butt * (0 if gab else 1), bow=.0012, wob=.06,
                      neck=neck, clip=clip if gab or zc + hh / 2 > He - .06 else None, ds=ds, nc=22, crack_sides=[np.arctan2(.35, d) for d in (1, -1)], deep=.036, wide=.0065, cut=.13)
                if moss and not gab:
                    moss_.append((O + D * (p0 + .02) + Z3 * (zc + h / 2), O + D * (p1 - .02) + Z3 * (zc + h / 2), out, wk))
            k += 1
    # moss and wool rammed into the joints
    for a, b, out, wk in moss_:
        Lg = np.linalg.norm(b - a)
        n = max(3, int(Lg / (.15 * B.COARSE)))
        st.tube(g, "MudStraw", np.stack([a, (a + b) / 2, b]), np.array([.034, .034, .034]), 6, .38)       # the wall is tight: clay and moss in the heart of the joint
        t = np.linspace(0, 1, n)[:, None]
        q = a + (b - a) * t
        nn = NZ(q, 2.2, 3)
        for s in (1, -1):
            r = np.clip(.011 + .010 * nn + .004 * NZ(q * 9, 1.0, 2), .001, .03) * moss
            st.tube(g, "Moss", q + s * out * (wk * .5 * .69 - .004), r, 5, np.array([.52, .46, .40]) if s < 0 else np.array([.70, .62, .50]), wob=.4, seed=rng.random() * 9)
    return h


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
        B.plank(g, a, b, wd, tt, o, rng, LB if mat == SP and rng.random() < .40 else mat, tint(rng, *col), splits=rng.poisson(spl), top=None if tl is None else (tl, tr), ends=(style == "batten", False), jag=.010, nf=6)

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
                if s > .01:                                             # the tongue behind the joint: no daylight through the wall
                    pieces(s, .075, y - t * .62, .022, 0)
            else:
                pieces(s + wd / 2, wd - rng.uniform(.012, .035), y + rng.normal(0, .003), t * .8, splits)
                if s > .01:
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
            B.beam(g if jamb > .01 else Geo(), a, b, jamb * rng.uniform(.95, 1.1), .20, rng, up=at.v(0, 1, 0), col=tint(rng, *jambcol), checks=3, ds=.05, p=4.0)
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


def light(g, at, w, h, rng, shutter="open", mat=SP, col=(.62, .92), jamb=.098, deep=.12):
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
def roof_wood(g, rng, rf, purlins=3, boards=(.16, .27), t=.030, ridge=.20, rafters=0.0, mat=SP, over=.10, pr=.085, dark=(.78, .62, .46), fine=1.25, ends=True, holes=()):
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
            d0 = max([.02] + [y1 * np.sqrt(1 + float(rf.slope(np.array(xc))) ** 2) for x0_, x1_, y0, y1 in holes if x0_ < xc < x1_])
            a, m, b = (rf.at(xc, d, sg, -t / 2 + j) for d in (d0, max(Ln - fine, Ln * .3), Ln))
            B.plank(g, m, b, wd - .006, t, nn[0], rng, mat, c * [.94, 1.06, 1.22] * tint(rng, .8, 1.25), splits=rng.poisson(.4), ds=.16, ends=(False, True), nf=4)
            B.plank(g, a, m, wd - .006, t, nn[0], rng, mat, c * tint(rng, .8, 1.25), splits=0, ds=.7, ends=(False, False), nf=3)
            x += wd
    if rafters:
        for x in np.arange(rf.x1 + .25, rf.x2 - .1, rafters):
            for sg in (-1, 1):
                a, b = rf.at(x, .05, sg, -t - .055), rf.at(x, float(rf.len(x)) - over, sg, -t - .055)
                B.beam(g, a, b, .10, .11, rng, up=rf.frame(np.array([x]), sg)[1][0], col=tint(rng, .5, .75), checks=1, ds=.16, nc=12)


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


def barge(g, rng, rf, w=.24, t=.045, top=.10, ends=(True, True), cross=.35, lift=0.0, mat=SP, col=(.75, 1.0), cap=False, carve=None, x_off=.019, low=.02, tail=.10, pegs=True):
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


def _shake_roof(g, rng, rf, w=(.08, .20), L=.52, expo=.18, t=.019, tip="axe", age=.62, mat=SP, moss=.5, miss=.010, slip=.02, ridge="boards", curl=.010, sides=(-1, 1), d0=.06, green=.4, seed=0, xr=None, nu=5, nv=4,
               holes=(), runs=(), fresh=.015, mend=False):
    """Riven shakes: no two alike in width, length or tone, rows that wander, some split, slipped or gone, a mended patch or two. runs: x of louvres
    (soot and water streaks below them)."""
    x1, x2 = xr or (rf.x1 - .015, rf.x2 + .015)
    nz, k_ = st.Noise(5100 + seed), Geo()
    brown, silver = np.array([.50, .375, .27]), np.array([.90, .885, .85])
    n_old = rng.integers(1, 4)
    mend = [(rng.uniform(x1, x2), rng.uniform(.6, 4.0), rng.choice([-1, 1]), rng.uniform(.35, .9)) for _ in range(n_old)]
    for sg in sides:
        O, W_, Ls, Ys, Ns, Cs = [], [], [], [], [], []
        xm = np.linspace(x1, x2, 40)
        Lmax = float(rf.len(xm).max())
        nrow = int((Lmax - d0) / expo) + 1
        ex = np.cumsum(np.r_[0, expo * rng.uniform(.90, 1.10, nrow + 2)])
        for r in range(nrow + 1):
            x = x1 - rng.random() * w[0]
            xs, ws, dd = [], [], []
            while x < x2:
                ww = w[0] + (w[1] - w[0]) * rng.beta(1.6, 2.4)
                if mend:                                                           # broad and narrow ones come in runs, as they were riven from one bolt after another
                    ww = np.clip(ww * (1 + .55 * float(nz(np.array([[x * 1.1, r * 3.7, 9.0]]), 1.0, 2)[0])) * rng.uniform(.75, 1.25), .065, .29)
                if rng.random() < (.13 if mend else .05):                                             # split in the weather: two halves, one slipped a little
                    f = rng.uniform(.3, .7)
                    xs += [x + ww * f / 2, x + ww * (f + (1 - f) / 2)]; ws += [ww * f - .005, ww * (1 - f) - .005]; dd += [0, rng.uniform(.0, .05)]
                else:
                    xs.append(x + ww / 2); ws.append(ww); dd.append(0)
                x += ww + rng.uniform(.002, .011)
            xs, ws, dd = np.array(xs), np.array(ws), np.array(dd)
            k = (xs - ws / 2 > x1 - .03) & (xs + ws / 2 < x2 + .02 + .02 * (r % 2)) & (rng.random(len(xs)) > miss)
            xs, ws, dd = xs[k], ws[k], dd[k]
            n = len(xs)
            wander = .026 * nz(np.column_stack([xs * .45, 0 * xs + r * .22]), 1.0, 2) + .010 * nz(np.column_stack([xs * 1.7, 0 * xs + r * .9]), 1.0, 1)
            dl = rf.len(xs) + .05 - ex[r] + (rng.normal(0, .013, n) + wander) * min(1, .35 + r * .3) + dd
            k = rng.random(n) < slip * (1.4 if mend else 1)
            dl = dl + k * rng.uniform(.03, .13, n)
            l = L * rng.uniform(.86, 1.12, n)
            ok = dl > d0 + .05
            xs, ws, dl, l, k, n = xs[ok], ws[ok], dl[ok], l[ok], k[ok], int(ok.sum())
            if not n:
                continue
            l = np.minimum(l, dl)
            th = t * rng.uniform(.8, 1.35, n)
            a = rf.at(xs, dl - l, sg, .004)
            b = rf.at(xs, dl, sg, (th * 1.25 + t * .8) if r else t * .9)
            y = norm(b - a)
            _, nn = rf.frame(xs, sg)
            nn = norm(nn - y * (nn * y).sum(1, keepdims=True))
            xd = norm(np.cross(y, nn))
            nn = norm(nn + xd * rng.normal(0, .035, (n, 1)))                         # none lies quite flat
            nn = norm(nn - y * (nn * y).sum(1, keepdims=True)); xd = norm(np.cross(y, nn))
            y = norm(y + xd * (rng.normal(0, .016, n) + k * rng.normal(0, .09, n))[:, None])
            e = np.clip(age + .42 * nz(np.column_stack([xs * .8, dl]), .55, 3) + rng.normal(0, .20, n), 0, 1)[:, None]
            c = brown * rng.uniform(.62, 1.25, (n, 1)) * (1 - e) + silver * rng.uniform(.60, 1.04, (n, 1)) * e
            c = c * (1 + .20 * nz(np.column_stack([xs * 3.2, dl * .22]), 1.0, 2))[:, None]          # water runs
            c = c * (1 + rng.normal(0, .011 if mend else .035, (n, 1)) * [1, .1, -1.1])
            if mend:                                                                 # damp darkens the lower courses
                c = c * (1 - .20 * smooth(dl / Lmax + .25 * nz(np.column_stack([xs * .7, dl]), 1.0, 2), .55, 1.1))[:, None]
            for mx, md, ms, mr in mend:
                q = (np.hypot(xs - mx, (dl - md) * 1.3) < mr) & (ms == sg) & (rng.random(n) < .85)
                c[q] = np.array([.93, .80, .62]) * rng.uniform(.70, 1.0, (q.sum(), 1))
            fr = rng.random(n) < fresh
            c[fr] = np.array([.93, .77, .56]) * rng.uniform(.7, 1, (fr.sum(), 1))
            for rx in runs:
                q = np.exp(-((xs - rx) / (.32 + .10 * dl)) ** 2) * np.exp(-dl / 3.2) * (.55 + .45 * nz(np.column_stack([xs * 5, dl * .3]), 1.0, 2))
                c = c * (1 - .55 * np.clip(q, 0, 1))[:, None]
            gr = np.clip(green * (.35 + .9 * nz(np.column_stack([xs + 50, dl]), .7, 3) + .35 * (dl / Lmax - .5)) * (1.25 if sg > 0 else .75), 0, .85)[:, None]
            c = c * (1 - gr) + c * np.array([.72, .82, .46]) * gr
            O.append(a); W_.append(ws); Ls.append(l); Ys.append(y); Ns.append(nn); Cs.append(np.clip(c, .13, 1))
        O, W_, Ls, Ys, Ns, Cs = map(np.concatenate, (O, W_, Ls, Ys, Ns, Cs))
        B.shakes(k_, (O, norm(np.cross(Ys, Ns)), Ys, Ns), W_, Ls, t, rng, mat, tip, np.clip(Cs, 0, 1), curl=curl * (1.7 if mend else 1), nu=nu, nv=nv)
        if moss:                                                     # cushions sit in the steps between the rows, along the wet lower edge and in patches
            m = rng.poisson(moss * (30 if mend else 14) * (x2 - x1) * Lmax)
            i = rng.integers(0, len(O), m)
            wet = nz(np.column_stack([O[i, 0] + 80, O[i, 1], O[i, 2]]), .5, 3) + .25 * (Ls[i] < 0) > rng.uniform(.02, .5, m)
            i = i[wet]
            p = O[i] + Ys[i] * (Ls[i] - expo - rng.uniform(-.004, .022, len(i)))[:, None] + Ns[i] * t * 1.15 + np.cross(Ys[i], Ns[i]) * (rng.uniform(-.5, .5, len(i)) * W_[i])[:, None]
            moss_lumps(k_, rng, p, norm(Ns[i] + [0, 0, .4]), (.008, .030))
    if ridge == "boards":                                             # two boards that lie on the top row, one edge under the other
        n = max(1, int((x2 - x1) / 4.2))
        for i in range(n):
            a, b = x1 + (x2 - x1) * i / n - (.08 if i else .03), x1 + (x2 - x1) * (i + 1) / n + .03
            for sg in (-1, 1):
                if any(h0 - .3 < q < h1 + .3 for h0, h1, _, _ in holes for q in (a, b)):
                    pass
                q = [rf.at(x, .100 if sg > 0 else .085, sg, t * 1.75 + .013 + (.004 if i % 2 else 0)) for x in (a, b)]
                B.plank(k_, q[0], q[1], .24, .028, rf.frame(np.array([a]), sg)[1][0], rng, SP, tint(rng, .6, .95), splits=2, wane=.010)
        for x in np.arange(x1 + .4, x2, .9):
            for sg in (-1, 1):
                B.trenail(k_, rf.at(x + rng.normal(0, .05), .14, sg, t * 1.75 + .028), rf.frame(np.array([x]), sg)[1][0], rng, .012, .012)
    cut_rect(k_, holes)
    g.join(k_)


def shake_roof(g, rng, rf, **k):
    _shake_roof(g, M_.fork(rng, lambda q: _shake_roof(q, rng, rf, **k)), rf, mend=True, **k)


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
                q = [rf.at(x, .10 if sg > 0 else .085, sg, t * 2.35 + .010) for x in (a, b)]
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
def floor(g, x1, x2, y1, y2, z, rng, mat="TB_Trodden", col=.95, hw=None):
    """hw(x): half width of the walls; the floor then follows them and stops inside"""
    n, m = max(4, int((x2 - x1) / .25)), max(4, int((y2 - y1) / .25))
    X_, V = np.meshgrid(np.linspace(x1, x2, n), np.linspace(0, 1, m), indexing="ij")
    Y_ = y1 + (y2 - y1) * V if hw is None else (2 * V - 1) * hw(X_)
    P = np.stack([X_, Y_, z + .02 * NZ(np.stack([X_, Y_], -1), 1.6, 3)], -1)
    st.sheet(g, mat, P, np.stack([X_, Y_], -1) / st.tile(mat), col)


LIT = dict(hearth=None, holes=[], door=None)                    # where light comes into a room or is made there; timber.finish() writes lamps for it


def embers(g, rng, c, a, b, z):
    """the live middle of a hearth: broken charcoal, glowing in its cracks (slot PR_HB_Embers, written with its own light)"""
    from stones import icosphere
    v0, f0 = icosphere(1)
    v0 = np.sign(v0) * np.abs(v0) ** .62
    for _ in range(int(np.clip(330 * a * b, 90, 330))):
        t, r = rng.random() * 6.283, np.sqrt(rng.random())
        s = rng.uniform(.035, .085)
        v = v0 * s / 2 * [1.4, 1, .7] * (1 + .22 * NZ(v0 * 1.6 + rng.random(3) * 50, 1.0, 2))[:, None]
        M = st.frame(x=norm(rng.normal(size=3)), y=norm(rng.normal(size=3)))
        v = v @ M.T
        p, n, f, sd = st.split_box(v, st.vnormals(v, f0), f0)
        q = p + rng.random(3)
        uv = np.where((sd == 0)[:, None], q[:, [1, 2]], np.where((sd == 1)[:, None], q[:, [0, 2]], q[:, :2])) / st.tile("HB_Embers")
        g.add("HB_Embers", p + [c[0] + np.cos(t) * r * a, c[1] + np.sin(t) * r * b, z + .06 + .05 * (1 - r * r) * rng.random()], f, uv, 1.0, n)


def hearth(g, rng, c, a=.75, b=.5, z=0.0):
    """A stone-ringed fireplace on the floor: ash, live embers, a few half-burnt logs."""
    embers(g, M_.fork(rng), c, a * .60, b * .58, z)
    LIT["hearth"] = (c[0], c[1], z, a)
    n = max(8, int(2 * (a + b) * 1.6 / .30))
    for t in np.arange(n) / n * 2 * np.pi:
        X.loose(g, (c[0] + a * np.cos(t), c[1] + b * np.sin(t)), rng.uniform(.24, .36), rng, z=z - .04, sink=.1)
    x = np.linspace(-1, 1, 16)
    X_, Y_ = np.meshgrid(x * a, x * b, indexing="ij")
    P = np.stack([c[0] + X_, c[1] + Y_, z + .03 + .05 * (1 - smooth(np.hypot(X_ / a, Y_ / b), .3, 1.0)) + .01 * NZ(np.stack([X_, Y_], -1), 6, 2)], -1)
    st.sheet(g, "AshCharcoal", P, np.stack([X_, Y_], -1), 1.0)
    for k in range(4):
        q = rng.random() * 3.14
        d = np.array([np.cos(q), np.sin(q), .10]) * min(a, b) * .55
        o = np.array([c[0] + rng.normal(0, .06), c[1] + rng.normal(0, .05), z + .13])
        st.pole(g, TP, o - d, o + d, .045, rng, sides=8, col=(.5, .45, .42))


def _fleece(g, rng, at, l=.95, w=.62, drop=.30, tone=1.0):
    """A sheepskin thrown over a bench: at = middle of the seat, y towards the room."""
    n, m = 40, 34
    U, V = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, m), indexing="ij")
    e = 1 + .14 * NZ(np.stack([np.arctan2(V, U) * 1.3, 0 * U, 0 * U + rng.random() * 40], -1), 1.0, 2)
    r = np.maximum(np.abs(U), np.abs(V))
    k = np.where(r > 0, (r / np.maximum((np.abs(U) ** 4 + np.abs(V) ** 4) ** .25, 1e-6)), 1) * e
    x, s = U * k * l / 2, V * k * (w / 2 + drop / 2) + drop / 2
    y = np.minimum(s, w * .36); z = -np.maximum(s - w * .36, 0)
    y = y + .03 * smooth(-z, 0, .05)
    b = .018 + .016 * NZ(np.stack([x * 9, s * 9, 0 * x], -1), 1.0, 3) - .02 * smooth(r, .8, 1)
    P = np.stack([x, y + b * smooth(-z, 0, .04), z + b * (1 - smooth(-z, 0, .04))], -1)
    Q = at.o + P @ at.M.T
    st.sheet(g, "HB_Fleece", Q, np.stack([x, s], -1) / st.tile("HB_Fleece"), tone * np.array([1, .96, .88]), out=at.v(0, .6, 1))


def fleece(g, rng, at, **k):
    M_.fleece(g, M_.fork(rng, lambda q: _fleece(q, rng, at, **k)), at)


def homely(g, rng, at, z=-.05, d=1.15, w=1.7, fish=True, side=1, h=1.95):
    """What the light from the door falls on: a bench with a sheepskin, a cask, cod under the roof. at: the door (x across, y out), z: floor."""
    b = R.At(at(-side * .15, -d - .55, z + .44), at.v(0, 1, 0))
    LIT["door"] = at(0, -.8, 1.25)
    B.plank(g, b(-w / 2, 0, -.03), b(w / 2, 0, -.03), .40, .05, (0, 0, 1), rng, SP, (1, .97, .9), splits=1)
    for x in (-w / 2 + .2, w / 2 - .2):
        B.plank(g, b(x, 0, -.44), b(x, 0, -.055), .34, .05, at.v(1, 0, 0), rng, SP, (.95, .92, .86), splits=0)
    fleece(g, rng, R.At(b(-side * .1, 0, -.005), at.v(0, 1, 0)))
    R.tub(g, R.At(at(side * (.62), -d + .10, z), at.v(0, 1, 0)), rng, r=.23, h=.55, col=(.9, 1.0))
    for _ in range(110):                                                 # straw and rushes strewn inside the threshold
        q, t = at(rng.uniform(-.62, .62), -.12 - rng.gamma(2, .42), z + .012 + rng.random() * .025), rng.random() * 3.14
        l = np.array([np.cos(t), np.sin(t), rng.normal(0, .05)]) * rng.uniform(.07, .19)
        st.tube(g, "MudStraw", np.array([q - l, q + l * .1 + [0, 0, .006], q + l]), np.array([.0032, .0036, .0026]), 4, np.array([1, .95, .8]) * rng.uniform(.8, 1.1), cap=False)
    if fish:
        hung_fish(g, rng, R.At(at(0, -d - .15, 0), at.v(0, 1, 0)), 1.3, h, step=(.13, .2))


def _split_wood(g, rng, a, d, r, col=None, shape=None):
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


def _woodpile(g, rng, at, L=2.0, H=1.1, D=.45, roofed=False):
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
                _split_wood(g, rng, q, at(x + r + rng.normal(0, .012), y0 + l / 2, z + r * .8 + rng.normal(0, .012)) - q, r)
            x += r * rng.uniform(1.65, 2.0)
        z += rng.uniform(.092, .110); k += 1
    for sg in (-1, 1):
        for y in (-D * .25, D * .25):
            st.pole(g, LB, at(sg * (L / 2 + .06), y, -.1), at(sg * (L / 2 + .11), y, H + rng.uniform(.05, .25)), .035, rng, sides=9, col=tint(rng, .5, .8))


WOOD3 = (SP, LB, EG)
MORE = [0]                                                             # triangles of the firewood: timber.finish() gives them on top of the budget, the walls do not pay for them


def split_wood(g, rng, a, d, r, col=None, shape=None):
    """one loose billet"""
    M_.chunk(g, M_.fork(rng, lambda q: _split_wood(q, rng, a, d, r, col, shape)), a, d, r * 1.05, WOOD3)


def woodpile(g, rng, at, L=2.0, H=1.1, D=.45, roofed=False):
    """Split wood stacked against a wall between two stakes, on bearers."""
    own = M_.fork(rng, lambda q: _woodpile(q, rng, at, L, H, D, roofed))
    n0 = sum(g.tris(True).values())
    M_.firewood(g, own, at, L, H, D, WOOD3)
    MORE[0] += sum(g.tris(True).values()) - n0
    for sg in (-1, 1):
        for y in (-D * .25, D * .25):
            st.pole(g, LB, at(sg * (L / 2 + .06), y, -.1), at(sg * (L / 2 + .11), y, H + own.uniform(.05, .25)), .035, own, sides=12, col=tint(own, .5, .8))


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


def hole(x, w=.95, d=.62):
    """the opening under a louvre, for roof_wood / turf_roof / shake_roof"""
    return (x - w / 2 + .02, x + w / 2 - .02, -d / 2 + .02, d / 2 - .02)


def louvre(g, rng, rf, x, w=.95, d=.62, h=.42, soot=True, lift=.0):
    """A smoke hole astride the ridge under its own little two-sided roof on short posts. The roof below is open: one looks down on to the ridge beam."""
    zr = float(rf.ridge(np.array(x))) + lift
    LIT["holes"].append((x, 0.0, zr - .80))
    c = np.array([.50, .41, .33])
    for sx in (-1, 1):
        for sy in (-1, 1):
            p = np.array([x + sx * (w / 2 - .05), sy * (d / 2 - .04), zr - .30])
            B.beam(g, p, p + [0, 0, h + .30], .075, .075, rng, up=(0, 1, 0), col=c * tint(rng, .8, 1.2), checks=1, ds=.08)
    zl = float(rf.z(np.array(x), d / 2)) + lift
    for sy in (-1, 1):
        B.plank(g, (x - w / 2 - .03, sy * d / 2, (zr + .13 + zl - .12) / 2), (x + w / 2 + .03, sy * d / 2, (zr + .13 + zl - .12) / 2), zr + .13 - zl + .12, .032, (0, sy, 0), rng, SP, c * tint(rng, .8, 1.2), splits=1)
    for sx in (-1, 1):
        B.plank(g, (x + sx * w / 2, -d / 2, zr + .0), (x + sx * w / 2, d / 2, zr + .0), .28, .032, (sx, 0, 0), rng, SP, c * tint(rng, .8, 1.2), splits=1)
        B.plank(g, (x + sx * w / 2, -d / 2 - .02, zr + h - .02), (x + sx * w / 2, d / 2 + .02, zr + h - .02), .09, .03, (sx, 0, 0), rng, SP, c * tint(rng, .8, 1.2), splits=0)
    r2 = Roof(w, d, zr + h, zr + h + d * .36, oe=.16, og=.13, sag=0, x0=x)
    shake_roof(g, rng, r2, w=(.09, .17), L=.30, expo=.13, t=.014, moss=0, age=.6, d0=.02, seed=int(abs(x) * 10))
    if soot:
        q = np.array([x, 0, zr])
        g.paint(lambda P, N: (1 - .45 * np.exp(-(((P[:, 0] - q[0] - .2) / .6) ** 2 + (P[:, 1] / .55) ** 2)) * (P[:, 2] > zr - .5))[:, None], (SP, LB, TP))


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


# ------------------------------------------------------------------------------------------------ carving (see carve.py)
def carved(g, rng, a, b, w, t, up, strip=0, ds=.0072, s0=None, scale=None, plain=(0.0, 0.0), col=(.92, 1.0)):
    """A plank with cut relief on its good face: strip 0 ring-chain, 1 ribbon, 2 small chain. plain: uncarved lengths at the two ends (m)."""
    a, b, up = np.asarray(a, float), np.asarray(b, float), np.asarray(up, float)
    L = float(np.linalg.norm(b - a))
    M = st.frame(x=b - a, y=up)
    k = scale or w / CV.W                                              # the pattern scales with the board
    D = CV.DEPTH * min(1.0, k * 1.15)
    n, m = max(4, int(L / ds)), max(6, int(w / ds))
    x, z = np.meshgrid(np.linspace(0, L, n), np.linspace(-w / 2, w / 2, m), indexing="ij")
    s0 = rng.random() * CV.LEN if s0 is None else s0
    v = s0 + x / k
    h = sum(CV.sample(strip, z / k + i * ds * .55 / k, v + j * ds * .55 / k) for i in (-1, 0, 1) for j in (-1, 0, 1)) / 9          # a cut edge slopes over two cells: one cell wide it would come out as saw teeth
    fl = np.maximum(1 - smooth(x, plain[0], plain[0] + .004), smooth(x, L - plain[1] - .004, L - plain[1])) if any(plain) else 0 * x
    str_ = np.where(fl.mean(1) > .5, 3, strip)
    h = np.maximum(h, fl)
    y = t / 2 - D * (1 - h) + .0012 * NZ(np.stack([x * 2 + s0, z * 9, 0 * x], -1), 1.0, 2)
    P = a + np.stack([x, y, z], -1) @ M.T
    uv = np.stack([(strip + .5 + np.clip(z / k / CV.W, -.496, .496)) * .25, v / CV.LEN], -1)
    c = tint(rng, *col, .02)
    T_ = st.grid_tris(n, m)
    q = P.reshape(-1, 3)
    if (np.cross(q[T_[:, 1]] - q[T_[:, 0]], q[T_[:, 2]] - q[T_[:, 0]]) @ up).sum() < 0:
        T_ = T_[:, ::-1]
    N = np.repeat(up[None], len(q), 0)                                  # flat: the relief is in the normal map, the mesh gives outline and parallax
    pl = (str_ == 3)[np.arange(n)][:, None].repeat(m, 1).ravel()[T_].all(1)
    uvp = np.stack([(3.5 + np.clip(z / k / CV.W, -.47, .47)) * .25, v / CV.LEN], -1)
    g.add("TB_Carve", q, T_[~pl], uv.reshape(-1, 2), c, N)
    if pl.any():
        g.add("TB_Carve", q, T_[pl], uvp.reshape(-1, 2), c, N)
    cc = tint(rng, .85, 1)
    B.plank(g, a - up * (D + .011) / 2, b - up * (D + .011) / 2, w - .001, t - D - .011, up, rng, SP, cc, splits=0, wane=0, jag=0, cup=0, wear=0, round_=.0006, ds=.2, nf=3)
    lo = lambda q: q - up * ((q - a) @ up - (t / 2 - D - .014))[..., None]  # noqa: E731
    for E_, o in ((P[:, 0], -M[:, 2]), (P[:, -1], M[:, 2]), (P[0], -M[:, 0]), (P[-1], M[:, 0])):
        Q = np.stack([E_, lo(E_)], 1)
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(E_, axis=0), axis=1))]
        st.sheet(g, SP, Q, np.stack([np.repeat(np.array([[0, .015]]), len(s), 0) + .3, np.repeat(s[:, None], 2, 1)], -1), cc, out=np.broadcast_to(o, Q.shape))


def jamb_carver(strip=1):
    def f(g, at, x, w, h, rng):
        B.beam(g, at(x, -.05, -.02), at(x, -.05, h + .04), w * .94, .16, rng, up=at.v(0, 1, 0), checks=1, col=(.8, .78, .74), p=8)
        carved(g, rng, at(x, .05, .02), at(x, .05, h + .02), w, .075, at.v(0, 1, 0), strip, s0=.1 if x > 0 else .9, plain=(.20, .03))
    return f


def carved_barge(g, rng, rf, w=.34, t=.055, top=.12, cross=.75, ends=(True, True), strip=0, len_=2.6, foot=1.0, tail=.12, lift=.22):
    """Wind boards with cut interlace near the crossing and at the foot, their crossed ends swept up."""
    for e, sx in ((0, -1), (1, 1)):
        if not ends[e]:
            continue
        x = rf.x2 + .022 if sx > 0 else rf.x1 - .022
        for i, sg in enumerate((-1, 1)):
            down, nn = rf.frame(np.array([x]), sg)
            down, nn = down[0], nn[0]
            Ln = float(rf.len(np.array(x))) + tail
            o = rf.at(x, 0.0, sg, top - w / 2) + [sx * t * 1.03 * i, 0, 0]
            k = Geo()
            carved(k, rng, o - down * cross, o + down * len_, w, t, (sx, 0, 0), strip, plain=(cross * .45 if i else cross + w * .72, .05))
            horn(k, o, down, nn, cross, lift, .42)
            f = Ln - foot if foot else Ln
            B.plank(k, o + down * len_, o + down * f, w * .985, t * .94, (sx, 0, 0), rng, SP, tint(rng, .8, 1), splits=2, wane=.004, nf=8, jag=.0)
            if foot:
                carved(k, rng, o + down * f, o + down * Ln, w, t, (sx, 0, 0), strip, plain=(.05, .06))
            g.join(k)
            for q in np.arange(.5, Ln - .2, .8):
                B.trenail(g, o + down * q + np.array([sx * t / 2, 0, 0]) + nn * w * .455, (sx, 0, 0), rng, .012, .008)


# ------------------------------------------------------------------------------------------------ joints
def bind(g, ca, a, ha, cb, b, hb, rng, turns=4, d=.012, mat="HempRope", col=(.66, .62, .55), tail=True, both=True):
    """Rope drawn tight round two timbers that lie on each other: centre lines through ca, cb along a, b; ha, hb = (half width, half height towards the
    other). Each turn follows the outline of both, so there is no slack anywhere."""
    ca, cb, a, b = np.asarray(ca, float), np.asarray(cb, float), norm(np.asarray(a, float)), norm(np.asarray(b, float))
    n = norm(np.cross(a, b))
    if n @ (cb - ca) < 0:
        n = -n
    c = ca + a * ((cb - ca) @ a) if abs(a @ b) < .3 else ca
    th = np.linspace(0, 2 * np.pi, 33)
    for sg in ((1, -1) if both else (1,)):
        u = norm(a + sg * b); w = np.cross(n, u)
        S = []
        for cc, ax, h in ((0.0, a, ha), (float((cb - ca) @ n), b, hb)):
            e = h[0] / max(.35, np.linalg.norm(np.cross(ax, u)))              # the timber cut on the slant
            r = np.sqrt((e * np.cos(th)) ** 2 + (h[1] * np.sin(th)) ** 2) + 1e-9
            S.append((np.column_stack([e * e * np.cos(th) / r, cc + h[1] ** 2 * np.sin(th) / r]), r + cc * np.sin(th)))
        q = np.where((S[0][1] > S[1][1])[:, None], S[0][0], S[1][0]) + np.column_stack([np.cos(th), np.sin(th)]) * d * .46
        # even steps along the taut line
        L_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
        m = 20
        t = np.linspace(0, 1, m * turns + 1)
        f = (t * turns) % 1
        px, pn = np.interp(f * L_[-1], L_, q[:, 0]), np.interp(f * L_[-1], L_, q[:, 1])
        off = (t - .5) * turns * d * 1.02 + rng.normal(0, .0006, len(t))
        Q = c + u * px[:, None] + n * pn[:, None] + w * off[:, None]
        if sg < 0:
            Q = Q + n * (np.sign(pn - q[:, 1].mean()) * d * .55)[:, None]
        st.rope(g, Q, d, mat, 6, np.asarray(col) * rng.uniform(.88, 1.05))
    if tail:
        p = Q[-1]
        dn = norm(n * .5 + w * rng.normal(0, .5) + np.array([0, 0, -1.2]))
        l = rng.uniform(.05, .13)
        st.rope(g, np.array([p, p + n * d * .8 + dn * l * .4, p + n * d * .6 + dn * l + [0, 0, -.01]]), d * .92, mat, 5, col)


def square_lash(g, rng, cp, up, hp, cr, d, rr, turns=4, t=.011, mat="HempRope", col=(.66, .62, .55)):
    """A square lashing: a rail (centre cr, along d, radius rr) tied across a post (centre cp, along up, half width hp). Each turn goes behind the
    post, comes forward and down over the rail right beside the post, back under it, and up over the rail on the other side."""
    cp, cr, up, d = (np.asarray(q, float) for q in (cp, cr, up, d))
    out = cr - cp - up * ((cr - cp) @ up)
    Y = float(np.linalg.norm(out)); out = out / Y
    q, h = [], t * .5
    for k in range(turns):
        s, z, o = hp + t * (.7 + k * .98), rr + t * (.55 + k * .95), t * .35 * (k % 2)
        f = lambda sx, sz: [(sx * s, Y + rr * .72 + h, sz * (rr * .72 + h)), (sx * (s * .98), Y - rr * .35, sz * (rr + h * 1.3))]  # noqa: E731
        q += [(s, Y + rr + h, -.2 * rr)] + f(1, 1) + [(hp + h + o, 0, z), (hp * .86, -hp * .86 - h, z), (0, -hp - h - o, z), (-hp * .86, -hp * .86 - h, z), (-hp - h - o, 0, z)] + f(-1, 1)[::-1]
        q += [(-s, Y + rr + h, 0)] + f(-1, -1) + [(-hp - h - o, 0, -z), (-hp * .86, -hp * .86 - h, -z), (0, -hp - h - o, -z), (hp * .86, -hp * .86 - h, -z), (hp + h + o, 0, -z)] + f(1, -1)[::-1]
    q = np.array(q) + rng.normal(0, t * .05, (len(q), 3))
    e = np.vstack([2 * q[0] - q[1], q, 2 * q[-1] - q[-2]])
    u = np.linspace(0, 1, 4, endpoint=False)[:, None]
    P = np.vstack([.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - w) * u ** 2 + (3 * b - a - 3 * c + w) * u ** 3) for a, b, c, w in zip(e, e[1:], e[2:], e[3:])])
    M = np.column_stack([d, out, up])
    st.rope(g, P @ M.T + cp + up * ((cr - cp) @ up), t, mat, 6, np.asarray(col) * rng.uniform(.88, 1.05))


def wrap(g, c, ax, r, n, rng, d=.010, mat="HempRope", col=(.72, .64, .52)):
    """n turns laid close round one pole"""
    F = st.frame(x=ax, y=(1, 0, 0) if abs(ax[0]) < .5 else (0, 1, 0))
    t = np.linspace(0, 2 * np.pi * n, 16 * n)
    st.rope(g, np.stack([(t / t[-1] - .5) * n * d * 1.03, np.cos(t) * (r + d * .45), np.sin(t) * (r + d * .45)], 1) @ F.T + np.asarray(c, float), d, mat, 6, col)


def stack(g, rng, xy, z0, z1, s=.6, mix=None, down=.75):
    """A pillar of flat stones from below the ground to z1, each bedded on the one under it and wedged with chips."""
    x, y = xy
    hs = []
    z = z0 - .12
    while z < z1 - .02:
        left = z1 - z
        h = left if left < .24 else min(left - .11, rng.uniform(.15, .25))
        hs.append((z, h)); z += h
    for i, (z, h) in enumerate(hs):
        q = s * (1.14 - .16 * i / max(1, len(hs))) * rng.uniform(.93, 1.08)
        if i == len(hs) - 1:
            q = s * rng.uniform(1.0, 1.1)
        T_ = h * 1.12 / .825                                                 # the worn top of a slab lies .32 of its height over its middle
        R.slab(g, (x + rng.normal(0, .015), y + rng.normal(0, .015)), q, q * rng.uniform(.82, .96), T_, rng, z + .5 * T_ - .10 * h, rng.random() * 6.28, mix, tilt=.006)
        if i:
            for _ in range(3):
                a = rng.random() * 6.28
                X.loose(g, (x + np.cos(a) * q * .36, y + np.sin(a) * q * .34), rng.uniform(.09, .15), rng, z=z - .03, sink=.0, flat=.5, lod=3, mix=mix)
    if down:
        root(g, rng, xy, s, down, mix)


def root(g, rng, xy, s=.55, down=.75, mix=None):
    """what carries a pad on sloping ground: two coarse blocks below it, normally buried"""
    for z in (-.08 - down / 3, -.08 - down * .85):
        R.slab(g, xy, s * 1.1, s * 1.05, down * .78, rng, z, rng.random() * 6.28, mix, tilt=.01)


def corner_stones(g, rng, L, W, z0, x0=0.0, mid=(), mix=None, s=.62, prop=.0):
    """Pillars under the corners (and along the walls at mid), up to z0."""
    for (x, y) in [(x0 + sx * (L / 2), sy * (W / 2)) for sx in (-1, 1) for sy in (-1, 1)] + list(mid):
        stack(g, rng, (x, y), 0.0, z0, s, mix)


def footing(g, rng, path, off=.08, down=.62, size=.62):
    """The part of a stone footing that is normally underground: big stones, coarse, for sites that slope."""
    F = X.Face(path.L, -.05, rng, closed=path.closed, base=-down - .05, size=lambda z: (size, .36), maxh=.5, tries=40, big=.3)
    F.build(g, X.OnPath(path, off + .02, .06), rng, X.ROCK, depth=(.3, .42), boost=2, pins=False)


# ------------------------------------------------------------------------------------------------ turf roofs
def cut_rect(k, rects):
    """opens the roof bag k where the smoke goes out: drops every triangle whose middle lies in one of the (x0, x1, y0, y1)"""
    for m in k.p:
        q = []
        for (p, n, uv, c, t, u1) in k.p[m]:
            o = p[t].mean(1)
            bad = np.zeros(len(t), bool)
            for x0, x1, y0, y1 in rects:
                bad |= (o[:, 0] > x0) & (o[:, 0] < x1) & (o[:, 1] > y0) & (o[:, 1] < y1)
            q.append((p, n, uv, c, t[~bad], u1))
        k.p[m] = q


def _turf_roof(g, rng, rf, thick=.18, L=1.0, seed=0, pole=.075, hooks=1.05, bark=True, hold="pole", budget=.75e6, cover=.80, green=.0, tall=1.0, holes=(), ends=(True, True), back=0.0):
    """Sods on birch bark: a matted, tussocky skin (round 2 of the stone kit), straw and green in patches, its cut edge showing at eaves and gables with
    grass hanging over, held by a pole on wooden crooks. budget: triangles for the grass."""
    F = T.Sward(40 + seed, green - .07)
    k = Geo()
    nx = max(12, int((rf.x2 - rf.x1) / .12))
    x = np.linspace(rf.x1 + (.055 if ends[0] else .01), rf.x2 - (.055 if ends[1] else .01), nx)          # the sods' ragged ends stay behind the wind boards
    u = np.linspace(-1, 1, 81)
    d = np.abs(u)[None] * (rf.len(x)[:, None] - .045 - back)
    P = np.where((u < 0)[None, :, None], rf.at(x[:, None], d, -1, thick), rf.at(x[:, None], d, 1, thick))
    y = np.sign(u)[None] * d / np.sqrt(1 + rf.slope(x)[:, None] ** 2)
    P[..., 1] = y + (P[..., 1] - y) * smooth(d, .0, .5)                                                    # rounded over the ridge
    P[..., 2] -= np.exp(-(d / .30) ** 2) * thick * .30
    nz = st.Noise(700 + seed)
    P[..., 2] += .035 * nz(P[..., :2], .55, 3) - .02 * smooth(np.abs(u), .6, 1)[None]
    P[..., 1] += .045 * nz(np.stack([P[..., 0] * .8, np.sign(P[..., 1]), 0 * P[..., 0]], -1), 1.0, 2) * (np.abs(u)[None] ** 4)
    ar = np.linalg.norm(np.cross(P[1:, 1:] - P[:-1, :-1], P[:-1, 1:] - P[1:, :-1]), axis=-1).sum() / 2
    S, N, _ = T.sod_sheet(k, rng, P, F=F, uv="arc", amp=.85, d=float(np.clip(np.sqrt(ar / 45000), .035, .065)))
    budget = budget * float(np.clip(ar / 95, 1.0, 1.7))                                                    # a big roof needs its share
    wide = float(np.clip(cover * 6300 * ar / budget, 1.0, 1.9))
    dens = min(cover, budget * wide / (6300 * ar))
    if FAST:
        dens *= .4
    for e, sg in ((0, -1), (-1, 1)):
        E = S[:, e]
        o = np.repeat([[0, float(sg)]], len(E), 0)
        T.sod_edge(k, rng, E, o, h=thick * .86, seed=seed + e)
        T.lip(k, rng, E, o, L=.25 * L, per=150 / wide * (.5 if FAST else 1), wide=min(wide, 1.6))
        if bark and back:
            eave_bark(k, rng, rf, sg)
        elif bark:
            BT._bark(k, rng, (E if sg < 0 else E[::-1]) - [0, 0, thick * .92], o)
        if hold:
            eaves_pole(k, rng, rf, sg, pole, hooks, thick, hold)
    for e, sg in ((0, -1), (-1, 1)):
        if ends[e]:
            E = S[e]
            o = np.repeat([[float(sg), 0]], len(E), 0)
            T.sod_edge(k, rng, E, o, h=thick * .95, seed=seed + 5 + e)
            T.lip(k, rng, E, o, L=.21 * L, per=140 / wide * (.5 if FAST else 1), wide=min(wide, 1.6))
    M_.sward_mat(k, M_.fork(rng), S, F, 620 * float(np.clip(1.25 - dens / 2, .5, 1)) * (.4 if FAST else 1), min(wide, 1.5), L, lie=True)
    T.grow(k, rng, S, F, dens, L=L, wide=wide, tall=tall)
    xs = np.linspace(rf.x1 + .04, rf.x2 - .04, 40)
    BT.ridge_sods(k, rng, S, np.column_stack([xs, 0 * xs]), F, w=.27, seed=seed, wide=min(wide, 1.6))
    cut_rect(k, holes)
    g.join(k)
    return S


def eave_bark(g, rng, rf, sg):
    """The birch bark under the sods where a pole holds them: it lies on the boards, runs under the pole and hangs torn over the edge of the boards. It never comes up through the pole."""
    x, k, tl = rf.x1 + .03, 0, st.tile("BirchBark")
    while x < rf.x2 - .10:
        w = rng.uniform(.18, .55)
        if rng.random() < .66:
            u = np.linspace(x, min(x + w, rf.x2 - .02), 15)
            q = lambda f, c: NZ(np.stack([u * f, 0 * u + x * 3.1, 0 * u + c], -1), 1.0, 2)  # noqa: E731
            L_ = np.clip(rng.uniform(.030, .058) * (1 + .45 * q(7, 0)) + .006 * q(45, 3), .010, .072)
            v = np.linspace(0, 1, 9)
            y = -.12 + (L_[:, None] + .12) * v
            y0 = np.clip(y, 0, None)
            up = .003 + .0022 * (k % 3) - rng.uniform(1.0, 5.0) * y0 ** 2 * 3 + (.004 * q(9, 9))[:, None] * v
            P = rf.at(u[:, None], rf.len(u)[:, None] + y, sg, up)
            uv = np.stack(np.broadcast_arrays(y / tl + rng.random(), u[:, None] / tl), -1)
            c = np.clip(np.array(tint(rng, .36, .62)) * [1.0, .84, .66] * (1 - .30 * v[None, :, None] ** 6) + 0 * P, 0, 1)
            nn = np.array([0, 0, .002])
            st.sheet(g, "BirchBark", P, uv, c, out=(0, 0, 1)); st.sheet(g, "BirchBark", P - nn, uv, c * [.95, .74, .55], out=(0, 0, -1))
            st.sheet(g, "BirchBark", np.stack([P[:, -1], P[:, -1] - nn], 1), np.stack([uv[:, -1], uv[:, -1] + [.002, 0]], 1), c.mean((0, 1)) * [.95, .74, .55], out=(0, sg, 0))
        x += w * rng.uniform(.72, .95) + (rng.random() < .2) * rng.uniform(.05, .30); k += 1


def turf_roof(g, rng, rf, **k):
    """The sods end behind the eaves pole and lean on it (their torn face used to come out through it); the grass hangs over it. The building's own random stream runs on as with the old roof."""
    hold, pole = k.get("hold", "pole"), k.get("pole", .075)
    if hold is None:
        return _turf_roof(g, rng, rf, **k)
    return _turf_roof(g, M_.fork(rng, lambda q: _turf_roof(q, rng, rf, **k)), rf, back=pole * (.62 if k.get("thick", .18) > .2 else 1.15), **k)


# ------------------------------------------------------------------------------------------------ fish, coils, walls
def hung_fish(g, rng, at, L, z, step=(.11, .17), **_):
    """Split cod in pairs over a pole along at's x at height z."""
    a, b = at(-L / 2 - .15, 0, z), at(L / 2 + .15, 0, z)
    st.pole(g, LB, a, b, .024, rng, sides=9, bow=.004, col=tint(rng, .75, .95))
    BO.cod_rail(g, rng, at(-L / 2, 0, z), at(L / 2, 0, z), .024, step=step)


def fish_rack(g, rng, at, L=3.4, h=2.05, bays=None):
    """Hjell: crossed poles in pairs lashed where they cross, long poles in the crotches and lower down, cod in pairs."""
    n = bays or max(2, int(L / 1.8) + 1)
    r = .046
    for i in range(n):
        x = -L / 2 + L * i / (n - 1)
        q = []
        for s in (-1, 1):
            p0, p1 = at(x + s * r, s * .72, -.55), at(x + s * r, -s * .14, h + .24)
            B.log(g, p0, p1, 2 * r, 2 * r, rng, LB, up=at.v(1, 0, 0), checks=2, col=tint(rng, .7, 1.0), taper=.15, nc=12, ds=.12, bow=.0)
            q.append((p0, norm(p1 - p0)))
        t = (.72 / .86) * (h + .79)
        zc = -.55 + t
        bind(g, at(x - r, 0, zc), q[0][1], (r, r), at(x + r, 0, zc), q[1][1], (r, r), rng, 4, .013)
    zt = -.55 + (.72 / .86) * (h + .79)
    hung_fish(g, rng, R.At(at(0, 0, 0), at.v(0, 1, 0)), L, zt + .095)
    for s in (-1, 1):
        zl = h * .56
        y = s * (.72 - .86 * (zl + .55) / (h + .79))
        hung_fish(g, rng, R.At(at(0, y + s * .070, 0), at.v(0, 1, 0)), L, zl)


def sod_wall(g, rng, path, Hw, foot=.42, seed=0, ops=(), res=1.0, batter=.10, size=None, mossy=-.42, tufts=1.0):
    """Herringbone turf wall (klambra) on a stone footing along a path (outside on the right). Hw: height or function of (n, 2) points."""
    fz = lambda s: foot + .09 * NZ(np.column_stack([np.asarray(s, float) * .55, 0 * np.asarray(s, float) + seed]), 1.0, 2)  # noqa: E731
    F = X.Face(path.L, fz, rng, closed=path.closed, blocked=[(c - w, c + w, 9.0) for c, w in ops], size=size or (lambda z: (.42, .28)), maxh=.42, big=.2)
    pl = X.OnPath(path, 0, batter)
    F.build(g, pl, rng, X.ROCK, depth=(.3, .48), boost=1 if path.L > 40 else 0)
    X.core(g, pl, path.L, lambda s: fz(s) + .02, rng, back=.20, closed=path.closed)
    footing(g, rng, path, 0)
    Hs = BT.outline(path, Hw, 30 + seed, .035)
    skip = (lambda s, z: np.any([np.abs(np.asarray(s) - c) < w for c, w in ops], 0)) if ops else None
    T.klambra(g, X.OnPath(path, -.055, batter), path.L, Hs, rng, z0=foot - .08, mossy=mossy, skip=skip, seed=seed, res=res * (.52 if path.L > 40 else .9), tufts=tufts * (.75 if path.L > 40 else .9) * (.3 if FAST else 1))
    X.core(g, X.OnPath(path, -.10, batter), path.L, Hs, rng, back=.08, closed=path.closed, skip=(lambda s: skip(s, 0)) if skip else None)
    return Hs


def mud(g, rng, c, r, h=None, seed=0, mat="ST_Earth", stretch=(1, 1), col=1.0):
    """Trodden ground, its edge broken up by the alpha test."""
    c = np.asarray(c, float)[:2]
    e = np.array([max(0, stretch[0] - stretch[1]), max(0, stretch[1] - stretch[0])]) * r
    T.earth(g, rng, [(tuple(c - e), tuple(c + e), r * min(stretch))], seed=seed, mat=mat, col=col, tufts=.4)



# ------------------------------------------------------------------------------------------------ platforms on posts
def stilts(g, rng, PL, PW, zf, xs, ys, deck=(.18, .30), down=1.0, brace=True, col=(.62, .95)):
    """Posts, braces halved on to them and pegged, beams, joists and a plank deck. The posts run on below ground for sloping shores."""
    ax = {}
    for x in xs:
        for y in ys:
            lean = rng.normal(0, .03, 2)
            p, q = np.array([x + lean[0] * 1.4, y + lean[1] * 1.4, -down]), np.array([x, y, zf - .24])
            r = rng.uniform(.105, .15)
            B.log(g, p, q, r * 2, r * 2, rng, LB, up=(0, 1, 0), checks=5, col=tint(rng, *col), taper=.10, ends=(False, True), bow=.0, wob=.08)
            ax[x, y] = (p, q, r)
            for i in range(4):
                a = i * 1.57 + rng.random() * 1.2
                X.loose(g, (x + lean[0] + np.cos(a) * (r + .12), y + lean[1] + np.sin(a) * (r + .12)), rng.uniform(.22, .44), rng, z=-.08, sink=.12)
    on = lambda k, z: ax[k][0] + (ax[k][1] - ax[k][0]) * (z - ax[k][0][2]) / (ax[k][1][2] - ax[k][0][2])  # noqa: E731

    def strut(k0, z0, k1, z1, out):
        """a pole flattened where it lies on the posts, let in 3 cm, two pegs at each end"""
        out = np.asarray(out, float)
        w, t = rng.uniform(.11, .15), rng.uniform(.075, .095)
        e = [on(k, z) + out * (ax[k][2] + t / 2 - .032) for k, z in ((k0, z0), (k1, z1))]
        d = norm(e[1] - e[0])
        B.log(g, e[0] - d * .20, e[1] + d * .20, w, t, rng, LB, up=out, p=2.7, checks=3, col=tint(rng, *col), nc=16, ds=.10, bow=.002, wob=.07, facet=.6)
        for c in e:
            for s in (-.028, .028):
                B.trenail(g, c + d * s * 1.5 + np.cross(d, out) * s * .7 + out * t * .47, out, rng, .015, .016)
    if brace:
        for y in ys:
            if y == 0 and len(ys) > 2:
                continue
            o = (0, np.sign(y) or 1, 0)
            for i, (x0, x1) in enumerate(zip(xs[:-1], xs[1:])):
                lo, hi = (x0, x1) if (i + (y > 0)) % 2 else (x1, x0)
                strut((lo, y), .32 + rng.random() * .15, (hi, y), zf - .50, o)
            strut((xs[0], y), zf * .47, (xs[-1], y), zf * .47 + rng.normal(0, .02), (0, -o[1], 0))          # a rail on the inner side
        for x in (xs[0], xs[-1]):
            o = (np.sign(x), 0, 0)
            for i, (y0, y1) in enumerate(zip(ys[:-1], ys[1:])):
                lo, hi = (y0, y1) if i % 2 else (y1, y0)
                strut((x, lo), .32 + rng.random() * .15, (x, hi), zf - .52, o)
    for y in ys:
        B.beam(g, (xs[0] - .38, y, zf - .13), (xs[-1] + .38, y, zf - .13), .23, .23, rng, col=tint(rng, *col), checks=5, p=3.4)
    x = -PL / 2 + .08
    while x < PL / 2:
        B.log(g, (x, -PW / 2 - rng.uniform(.03, .15), zf + .045), (x, PW / 2 + rng.uniform(.03, .15), zf + .045), rng.uniform(.115, .145), .13, rng, LB, p=2.8, checks=3, col=tint(rng, *col), nc=14, ds=.12, bow=.002)
        x += rng.uniform(.58, .72)
    y = -PW / 2 + .02
    while y < PW / 2 - .08:
        w = min(rng.uniform(*deck), PW / 2 - y)
        s = rng.uniform(-.4, .4)
        x0, x1 = -PL / 2 - rng.uniform(.03, .16), PL / 2 + rng.uniform(.03, .16)
        for a, b in ((x0, s * PL / 2 - .003), (s * PL / 2 + .003, x1)):
            B.plank(g, (a, y + w / 2, zf + .133 + rng.normal(0, .003)), (b, y + w / 2, zf + .133 + rng.normal(0, .003)), w - rng.uniform(.008, .025), .045, (0, 0, 1), rng, SP, tint(rng, .75, 1.0), splits=rng.poisson(2.5), wane=.009)
        y += w
    return zf + .156


def slats(g, rng, a, b, out, z0, z1, rails, spacing=.16, w=(.06, .095), t=.032, lash_every=3, skip=None, off=.066, mat=SP, col=(.68, 1.0), rope_d=.010, rr=.055):
    """Split laths standing on end, tied to the rails behind them (Faroese hjallur). off: rail centre to lath centre; rr: rail radius."""
    a, b, out = np.array([*a, 0.0]), np.array([*b, 0.0]), norm(np.array([*out, 0.0]))
    L = np.linalg.norm(b - a); D = (b - a) / L
    n = int(L / spacing)
    for i in range(n + 1):
        s = L * i / n + rng.normal(0, spacing * .10)
        if skip and skip(s):
            continue
        wd, th = rng.uniform(*w) * (rng.uniform(1.25, 1.7) if rng.random() < .12 else 1), t * rng.uniform(.75, 1.3)
        o_ = rr + th / 2 - .002
        p = a + D * s + out * o_
        tl = D * rng.normal(0, .022)
        zt = z1 + rng.normal(0, .02) - (rng.random() < .06) * rng.uniform(.1, .5)
        B.plank(g, p - tl + Z3 * (z0 + rng.uniform(-.05, .05)), p + tl + Z3 * zt, wd, th, out, rng, LB if rng.random() < .3 else mat, tint(rng, *col), splits=rng.poisson(1.0), nf=4, ds=.14, wane=.011, jag=.02, taper=(rng.uniform(.85, 1), rng.uniform(.7, 1)))
        if (i + rng.integers(0, 2)) % lash_every == 0:
            for z in rails:
                if z0 < z < zt - .05:
                    k = -tl + 2 * tl * (z - z0) / (z1 - z0)
                    c = a + D * s + k + Z3 * z
                    bind(g, c, D, (rr, rr), c + out * o_, Z3, (wd / 2, th / 2), rng, 3, rope_d, col=(.66, .63, .56), tail=rng.random() < .35, both=rng.random() < .5)


def pent_roof(g, rng, x1, x2, y0, z0, y1, z1, cover="shakes", **k):
    """A one-sided roof against a wall: top edge at (y0, z0), foot at (y1, z1); y1 beyond y0 on the +y side."""
    sl = (z0 - z1) / (y1 - y0)
    hr = Roof(x2 - x1, 2 * (y1 - y0), z1, z0, oe=0, og=0, sag=0, x0=(x1 + x2) / 2)
    q = Geo()
    x = x1
    while x < x2 - .02:
        wd = min(rng.uniform(.17, .28), x2 - x)
        Ln = float(hr.len(np.array(x + wd / 2)))
        B.plank(q, hr.at(x + wd / 2, .0, 1, -.015), hr.at(x + wd / 2, Ln - .02, 1, -.015), wd - .006, .03, hr.frame(np.array([x]), 1)[1][0], rng, SP, np.array([.78, .62, .46]) * tint(rng, .8, 1.2), splits=1, nf=4, ds=.2, ends=(False, True))
        x += wd
    shake_roof(q, rng, hr, sides=(1,), ridge=None, xr=(x1 - .03, x2 + .03), d0=.0, **k)
    g.join(q.moved(np.eye(3), (0, y0, 0)))
    return hr



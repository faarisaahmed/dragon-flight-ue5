"""Where the cliff kit goes, and the ground fitted to it -> Data/Photoreal/World/cliff_placements.json, stone_placements.json and both height maps.
python3 placements.py [isle ...]      (with names: a trial, written to the cache only)

Walls stand in unbroken runs along the exposed shore, all of a run at one scale and with their feet at the sea, so the lava flows go
through from piece to piece. A run keeps clear of the falls (a gully piece stands there), ends in a piece that dies out into the slope, and is
left out where a beach or a gentle bank does better. On the hills only the sheer steps get rock: long low bands along the lip, and
walls where a face is really tall. Then the land is fitted to the pieces, by the same rule on the 8129 and the 4033 grid: low in front of the
face, under its top inside, level with its turf behind, easing back to the hill."""
import json
import os
import struct
import sys

import numpy as np
from contourpy import contour_generator
from scipy import ndimage
from scipy.spatial import cKDTree

import common as C
import evolve
import isles
from splat import noise

CELL, S = C.CELL, C.S
G, sm = ndimage.gaussian_filter, C.smooth
KIT = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs")
SEA = {"cliff_low_b": 11, "cliff_low_a": 16, "cliff_wall_d": 27, "cliff_wall_c": 35, "columnar_wall_b": 27, "columnar_wall_a": 35, "cliff_wall_a": 53, "cliff_wall_b": 62, "cliff_wall_f": 76, "cliff_wall_e": 80}
BANDS = {"band_c": 4, "band_a": 6, "band_b": 9}
ENDS = {1: "cliff_end_r", -1: "cliff_end_l"}
GULLY = {"cliff_gully_b": 35, "cliff_gully_a": 62}
STACKS = {"sea_stack_a": 28, "sea_stack_b": 38, "sea_stack_c": 53, "sea_stack_d": 72, "sea_stack_e": 102}
BELOW = 4.0                                                   # metres every piece goes on below its own z = 0
HOLLOW = 6.0                                                  # metres the ground may lie under the turf behind: the skirt hides 3.5; a slit of 2.5 m seen from inland is better than a hole in the run seen from the sea
LAP = 7.0                                                     # metres two neighbours share


def measure(k, _c={}):
    """from the exported file: for every 2 m across, how high its back edge stands (its own metres) and how far out its foot; its depth"""
    if k in _c:
        return _c[k]
    b = open(os.path.join(KIT, k + ".glb"), "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    J = json.loads(b[20:20 + n]); bin_ = 20 + n + 8
    P = []
    for m in J["meshes"]:
        for q in m["primitives"]:
            a = J["accessors"][q["attributes"]["POSITION"]]; v = J["bufferViews"][a["bufferView"]]
            P.append(np.frombuffer(b, "<f4", a["count"] * 3, bin_ + v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3))
    P = np.concatenate(P); x, y, z = P[:, 0], -P[:, 2], P[:, 1]                     # across, into the land, up
    body = z > 1.5
    w = float(np.ptp(x[body])) if body.any() else float(np.ptp(x))
    D = float(np.quantile(y, .9995))
    xs = np.arange(-w / 2, w / 2 + 2, 2.)
    i = np.clip(((x + w / 2) / 2 + .5).astype(int), 0, len(xs) - 1)
    crest, brow = np.full(len(xs), -9., np.float32), np.full(len(xs), -9., np.float32)
    o = (y > D - 7.5) & (y < D - 4.5)
    np.maximum.at(crest, i[o], z[o]); np.maximum.at(brow, i, z)
    crest = np.where(crest < -8, np.interp(xs, xs[crest > -8], crest[crest > -8]) if (crest > -8).any() else 0, crest)
    _c[k] = dict(w=w, depth=D, xs=xs, crest=ndimage.gaussian_filter1d(crest, 1.), brow=brow, top=float(np.quantile(z, .999)))
    return _c[k]


def world_json():
    return json.load(open(os.path.join(C.OUT, "World.json")))


class Tile:
    def __init__(s, t, H, shel, falls):
        s.t = t
        s.n = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        z = np.load(os.path.join(C.CACHE, f"tile_{s.n}.npz"))
        j0, j1, i0, i1 = t["box"]
        s.j0, s.i0 = j0, i0
        s.H = H[j0:j1, i0:i1].astype(np.float32)
        s.mine = z["mine"] if "mine" in z else np.ones(s.H.shape, bool)
        s.core, s.tilt = z["keep"] > 0, z["tilt"]
        s.pile = evolve.Pile(int(z["seed"]))
        s.shel = shel[j0:j1, i0:i1].astype(np.float32)
        s.sea = s.H <= 0
        s.near_core = ndimage.distance_transform_edt(~s.core) * CELL
        s.cov = np.zeros(s.H.shape, bool)
        s.rng = np.random.default_rng(t["k"] * 7 + 5)
        s.out = []
        q = np.array([(f["x"], f["z"], f["x1"], f["z1"], f["top"], f["bottom"], f["w"]) for f in falls] or [(1e9,) * 7])
        q[:, [0, 2]] = (q[:, [0, 2]] + S / 2) / CELL - i0; q[:, [1, 3]] = (q[:, [1, 3]] + S / 2) / CELL - j0
        s.falls = q[(q[:, 0] > 0) & (q[:, 1] > 0) & (q[:, 0] < s.H.shape[1]) & (q[:, 1] < s.H.shape[0])]

    def at(s, A, j, i):
        j, i = np.broadcast_arrays(np.asarray(j, float), np.asarray(i, float))
        return ndimage.map_coordinates(A, [np.atleast_1d(j).ravel(), np.atleast_1d(i).ravel()], order=1, mode="nearest").reshape(j.shape)

    def put(s, piece, j, i, base, o, sc, sink, why, **k):
        """o: which way the face looks, (x, z)"""
        p = dict(piece=piece, x=round(float((i + s.i0) * CELL - S / 2), 2), z=round(float((j + s.j0) * CELL - S / 2), 2), base=round(float(base), 2), yaw=round(float(np.degrees(np.arctan2(-o[0], o[1]))), 1), scale=round(float(sc), 3), sink=round(float(sink), 2), set=why, **k)
        s.out.append(p)
        return p

    def lines(s, F, L, least=8):
        return [q[:, ::-1] for q in contour_generator(z=F).lines(L) if len(q) > least]

    def walk(s, line, step=2.0, soft=9.0):
        """a level line every `step` metres, its small wiggles gone (soft: metres), and at each point the way out of the hill"""
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T) * CELL)])
        n = int(d[-1] / step)
        if n < 12:
            return None
        q = np.linspace(0, d[-1], n)
        closed = np.hypot(*(line[0] - line[-1])) < 1.5
        m = "wrap" if closed else "nearest"
        J, I = (ndimage.gaussian_filter1d(np.interp(q, d, line[:, v]), soft / step, mode=m) for v in (0, 1))
        tj, ti = np.gradient(J), np.gradient(I)
        r = np.maximum(np.hypot(tj, ti), 1e-6); tj, ti = tj / r, ti / r
        # the hill is on one side of the line all along
        a, b = s.at(s.H, J + 3 * ti, I - 3 * tj), s.at(s.H, J - 3 * ti, I + 3 * tj)
        sg = 1. if np.median(b - a) > 0 else -1.                                      # which side is up: then out is the other
        oj, oi = sg * ti, -sg * tj
        return J, I, oj, oi, sg

    def fill(s, J, I, oj, oi, sg, a, b, ht, tops, sc, base, why, sink=0., last=None, back=0., ends=True):
        """pieces from point a to point b of a walked line, one overlapping the next; ht: height wanted at every point"""
        made, x, n = [], a, len(J)
        rng = s.rng
        guard = 0
        while x < b - 4 and guard < 400:
            guard += 1
            h = float(np.median(ht[x:min(b, x + 22)]))
            c = sorted((abs(np.log(h / (t * sc))) + (.10 * rng.random()) + (.30 if k == last else 0) + (.55 * max(0., abs(np.log(t / tops[last])) - .18) if last in tops else 0) + (.32 if k.startswith("col") else 0), k) for k, t in tops.items())
            k = c[0][1]
            w = measure(k)["w"] * sc - LAP
            # the far end: where the line has got as far away as the piece is long
            r = np.hypot(J[x:b + 1] - J[x], I[x:b + 1] - I[x]) * CELL
            e = np.nonzero(r >= w)[0]
            y = x + int(e[0]) if len(e) else b
            p0 = np.array([J[x], I[x]])
            if len(e):
                p1 = np.array([J[y], I[y]])
            else:                                           # the last one ends where the run ends, over its neighbour
                p1 = np.array([J[b], I[b]]); d = p1 - p0
                L_ = max(np.hypot(*d), 1e-6)
                p0 = p1 - d / L_ * w / CELL if made else (p0 + p1) / 2 - d / L_ * w / CELL / 2
                if made and L_ * CELL < 9:
                    break
            d = (p1 - p0) / max(np.hypot(*(p1 - p0)), 1e-6)
            o = np.array([sg * d[1], -sg * d[0]])
            # its face stands on the line's outermost point
            q = np.stack([J[x:y + 1], I[x:y + 1]], 1) - p0
            push = np.clip(np.quantile(q @ o, .7) * CELL, -4, 9) + .5 - back
            c_ = (p0 + p1) / 2 + o * push / CELL
            made.append([k, c_[0], c_[1], base if base is not None else 0., (o[1], o[0]), sc, sink, why, h])
            last = k
            x = y
        if ends and made:
            for e, q in ((0, made[0]), (1, made[-1])):
                # which hand, seen from in front: the run goes to the viewer's right when sg says so
                hand = (1 if e else -1) * (1 if sg < 0 else -1)
                h = q[8]
                if why == "sea_wall" and h > 19 and len(made) > 1:
                    q[0] = ENDS[hand]; q[5] = float(np.clip(h / 35, .7, 1.4))
                ox, oz = q[4]
                t_ = hand * (.22 if len(made) > 1 else 0.)                              # turned in, so that its outer end goes into the slope
                q[4] = (ox * np.cos(t_) + oz * np.sin(t_), oz * np.cos(t_) - ox * np.sin(t_))
        return made

    def clear(s, j, i, o, w, depth, top):
        """no footprint in the piece or just before it, unless it lies above the brow"""
        a, m = np.meshgrid(np.arange(-w / 2, w / 2 + 1, 4), np.arange(-7, depth + 4, 4))
        jj = np.clip(np.round(j + (-o[1] * m + o[0] * a) / CELL).astype(int), 0, s.H.shape[0] - 1); ii = np.clip(np.round(i + (-o[0] * m - o[1] * a) / CELL).astype(int), 0, s.H.shape[1] - 1)
        c = s.core[jj, ii]
        return not (c & ((s.H[jj, ii] < top - 1.5) | (m < depth * .62))).any()

    def settle(s, made):
        """drops what would stand in a yard, keeps the rest; returns the pieces placed"""
        n = 0
        for k, j, i, base, o, sc, sink, why, h in made:
            M = measure(k)
            if not s.clear(j, i, o, M["w"] * sc * .96, M["depth"] * sc, base + M["top"] * sc):
                continue
            s.put(k, j, i, base, o, sc, sink, why)
            a, m = np.meshgrid(np.arange(-M["w"] * sc / 2, M["w"] * sc / 2 + 1, 3.), np.arange(-8, M["depth"] * sc, 3.))
            jj = np.clip(np.round(j + (-o[1] * m + o[0] * a) / CELL).astype(int), 0, s.H.shape[0] - 1); ii = np.clip(np.round(i + (-o[0] * m - o[1] * a) / CELL).astype(int), 0, s.H.shape[1] - 1)
            s.cov[jj, ii] = True
            n += 1
        return n

    def runs(s, ok, least, gap):
        """stretches (a, b) of the line where ok holds, short gaps closed, short bits dropped"""
        ok = ndimage.binary_closing(np.pad(ok, gap), iterations=gap)[gap:-gap] if gap else ok
        lb, n = ndimage.label(ok)
        return [(q[0].start, q[0].stop - 1) for q in ndimage.find_objects(lb) if q[0].stop - q[0].start >= least]

    def cuts(s, J, I, a, b, r=13.):
        """falls that cross the run: positions along it"""
        c = []
        for x0, z0, x1, z1, top, bot, w in s.falls:
            t = np.linspace(0, 1, 5)
            d = np.min(np.hypot(J[a:b + 1, None] - (z0 + (z1 - z0) * t), I[a:b + 1, None] - (x0 + (x1 - x0) * t)), 1) * CELL
            q = int(np.argmin(d))
            if d[q] < r + 10 and top > 7:
                c.append((a + q, top - max(bot, 0)))
        return sorted(c)

    def shore(s):
        f = G((~s.sea).astype(np.float32), 1.0)
        n = 0
        ed = s.at
        for line in s.lines(f, .5, 14):
            q = s.walk(line)
            if q is None:
                continue
            J, I, oj, oi, sg = q
            m = np.arange(0, 42, 3.)
            P = ed(s.H, J[:, None] - oj[:, None] * m / CELL, I[:, None] - oi[:, None] * m / CELL)
            # height of the face: the ground where it stops climbing faster than one in one
            up = np.diff(P, axis=1) / 3.
            st = np.cumprod(ndimage.maximum_filter1d((up > .95).astype(int), 3, axis=1), 1).sum(1)
            h = P[np.arange(len(J)), np.clip(st, 1, len(m) - 1)]
            h = ndimage.median_filter(h, 25, mode="nearest"); h = ndimage.gaussian_filter1d(h, 14)
            steep = h / np.maximum(st * 3., 4.)
            sh = ed(s.shel, J, I)
            ok = (h > 8.5) & (steep > .85) & (sh < .45) & (ed(s.mine.astype(np.float32), J, I) > .5)
            for a, b in s.runs(ok, 17, 7):
                # one scale for the run: the one the kit's own heights fit best
                hh = h[a:b + 1:6]
                T = np.array(list(SEA.values()), float)
                sc = min((float(np.abs(np.log(hh[:, None] / (T[None] * c))).min(1).mean()) + .25 * abs(np.log(c)), c) for c in (.85, .92, 1., 1.1, 1.2))[1]
                edge = [a]
                g = []
                for x, tall in s.cuts(J, I, a, b):
                    if g and x - g[-1][0] < 16:
                        continue
                    g.append((x, tall))
                marks = [a] + [v for x, _ in g for v in (max(a, x - 3), min(b, x + 3))] + [b]
                for u, v in zip(marks[::2], marks[1::2]):
                    if v - u > 9:
                        n += s.settle(s.fill(J, I, oj, oi, sg, u, v, h, SEA, sc, None, "sea_wall", ends=not g))
                for x, tall in g:
                    k = min(GULLY, key=lambda v: abs(np.log(h[x] / GULLY[v]))); c = float(np.clip(h[x] / GULLY[k], .45, 1.35))
                    o = (oi[x], oj[x])
                    n += s.settle([[k, J[x] + oj[x] * 1.0 / CELL, I[x] + oi[x] * 1.0 / CELL, 0., o, c, 0., "fall", h[x]]])
                    s.put("talus_fan_b", J[x] + oj[x] * 3 / CELL, I[x] + oi[x] * 3 / CELL, -1.2, o, s.rng.uniform(.6, .85), .5, "talus")
                s.feet(J, I, oj, oi, a, b, h, sh)
        return n

    def feet(s, J, I, oj, oi, a, b, h, sh):
        """what lies before a wall: benches the waves have planed, a heap below a fall of rock, single blocks"""
        rng, x = s.rng, a + 6
        while x < b - 6:
            o = (oi[x], oj[x]); t = rng.random()
            if s.near_core[int(np.clip(J[x], 0, s.H.shape[0] - 1)), int(np.clip(I[x], 0, s.H.shape[1] - 1))] < 45:
                x += 15; continue
            if t < .26:
                s.put("shore_platform_" + "ab"[rng.integers(2)], J[x] + oj[x] * 9 / CELL, I[x] + oi[x] * 9 / CELL, 0., o, rng.uniform(.85, 1.2), rng.uniform(.1, 1.1), "foot"); x += 16
            elif t < .36 and h[x] > 20:
                s.put("talus_fan_" + "abc"[rng.integers(3)], J[x] + oj[x] * 3 / CELL, I[x] + oi[x] * 3 / CELL, -1.4, o, rng.uniform(.6, .95), .5, "talus"); x += 18
            for _ in range(rng.integers(0, 4)):                                   # they lie on the bed, close in
                y = int(np.clip(x + rng.integers(-7, 7), a, b)); r = 2 + rng.gamma(1.4, 2.6)
                j, i = J[y] + oj[y] * r / CELL, I[y] + oi[y] * r / CELL; g = float(s.at(s.H, j, i))
                sz = float(np.clip(.55 * (1 - rng.random()) ** -.6, .55, 2.1)); q = rng.uniform(0, 6.28)
                if g > -1.0 * sz:
                    s.put(["boulder_sea_b", "boulder_sea_c", "boulder_angular_c", "boulder_angular_d"][rng.integers(4)], j, i, max(g, -2.5), (np.cos(q), np.sin(q)), sz, .35 * sz, "foot")
            x += int(rng.integers(8, 22))

    def hills(s):
        """ledges along the lips of the flows, and walls where a face is really tall"""
        F = np.where(s.sea, -999, s.H + s.tilt).astype(np.float32)
        lo, hi = float(F[~s.sea].min()), float(F[~s.sea].max())
        n = [0, 0]
        for a0, T, share, strong in s.pile.flows:
            L = a0 + share * T - .6
            if not lo < L < hi:
                continue
            for line in s.lines(F, L, 14):
                q = s.walk(line, soft=12.)
                if q is None:
                    continue
                J, I, oj, oi, sg = q
                top = s.at(s.H, J - oj * 5 / CELL, I - oi * 5 / CELL)
                m = np.arange(0, 48, 3.)
                P = s.at(s.H, J[:, None] + oj[:, None] * m / CELL, I[:, None] + oi[:, None] * m / CELL)
                st = np.cumprod(ndimage.maximum_filter1d((-np.diff(P, axis=1) / 3. > 1.0).astype(int), 2, axis=1), 1).sum(1)
                low = P[np.arange(len(J)), np.clip(st, 1, len(m) - 1)]
                h = ndimage.gaussian_filter1d(ndimage.median_filter(top - low, 11, mode="nearest"), 4)
                steep = h / np.maximum(st * 3., 5.)
                pat = noise(((I + s.i0) * CELL - S / 2).astype(np.float32), ((J + s.j0) * CELL - S / 2 + 3.1 * a0).astype(np.float32), 380, 51, 2)      # most steps stay bare turf and rubble
                free = ~(s.at(s.cov.astype(np.float32), J, I) > .2) & (top > 12) & (s.at(s.mine.astype(np.float32), J, I) > .5)
                for kind, ok, least in (("wall", (h > 30) & (steep > 1.8) & free & (pat > .1), 34), ("band", (h > 7.5) & (h <= 26) & (steep > 1.5) & free & (pat > .45), 34)):
                    for a, b in s.runs(ok, least, 6):
                        while a < b - 8:                                          # a run follows the dip: it is cut where its foot has moved by 3 m
                            e = min(b, a + 24)
                            while e < b and abs(top[e] - top[a]) < 2.2:
                                e += 4
                            e = min(e, b)
                            if kind == "wall":
                                sc = float(np.clip(np.median(h[a:e + 1]) / 40, .8, 1.15)); tops = {k: v - 6. for k, v in SEA.items() if 27 <= v <= 62 and k[:3] != "col"}
                            else:
                                sc = float(np.clip(np.median(h[a:e + 1]) / 8., .75, 1.5)); tops = BANDS
                            made = s.fill(J, I, oj, oi, sg, a, e, h, tops, sc, 0., kind, back=-1.)
                            for q_ in made:
                                M = measure(q_[0]); j, i = q_[1], q_[2]
                                tp = float(np.median(s.at(s.H, j - np.linspace(4, 12, 5) * q_[4][1] / CELL, i - np.linspace(4, 12, 5) * q_[4][0] / CELL)))
                                own = float(np.median(M["crest"][len(M["crest"]) // 4: 3 * len(M["crest"]) // 4])) * sc
                                q_[3], q_[6] = tp - own, (0. if kind == "band" else 0.)            # its turf meets the lip; what is left of it below goes into the ground
                            c = s.falls
                            made = [q_ for q_ in made if not len(c) or np.min(np.hypot(c[:, 1] - q_[1], c[:, 0] - q_[2])) * CELL > measure(q_[0])["w"] * sc / 2 + 5]
                            k = s.settle(made); n[kind == "band"] += k
                            if k and kind == "wall" and s.rng.random() < .6:
                                x = int(s.rng.integers(a, e)); g = float(P[x, min(len(m) - 1, st[x] + 1)])
                                s.put("talus_fan_" + "abc"[s.rng.integers(3)], J[x] + oj[x] * 3 * (st[x]) / CELL, I[x] + oi[x] * 3 * st[x] / CELL, g - .8, (oi[x], oj[x]), s.rng.uniform(.6, 1.), .3, "talus")
                            a = e
        return n

    def litter(s, budget):
        """blocks below the faces where they come to rest, and the boulders of the rocky shores: many small, few large, all sunk in"""
        rng, H = s.rng, s.H
        sl = np.hypot(*np.gradient(H, CELL))
        size = lambda: float(np.clip(.5 * (1 - rng.random()) ** -.62, .5, 2.3))  # noqa: E731
        face = ((sl > 1.2) | s.cov) & ~s.sea
        under = G(face.astype(np.float32), 6) * (1 - G(face.astype(np.float32), 1.5))
        pr = under * (sl > .10) * (sl < .8) * (H > 3) * ~s.core * ~s.cov * s.mine
        J, I = np.nonzero(pr > .04)
        if len(J):
            X, Z = (I + s.i0) * CELL - S / 2, (J + s.j0) * CELL - S / 2
            w = pr[J, I] * np.clip(noise(X.astype(np.float32), Z.astype(np.float32), 70, 33, 2) - .2, 0, 2) ** 2; w = w / max(w.sum(), 1e-9)
            for k in rng.choice(len(J), min(int(budget * .7), int((w > 0).sum())), p=w, replace=False):
                a, sc = rng.uniform(0, 6.28), size()
                p = "boulder_angular_" + "bcd"[min(2, int(rng.random() ** 1.6 * 3))] if rng.random() < .8 else "boulder_split_" + "abc"[rng.integers(3)]
                s.put(p, J[k] + rng.uniform(-.5, .5), I[k] + rng.uniform(-.5, .5), H[J[k], I[k]], (np.cos(a), np.sin(a)), sc, .45 * sc, "fallen")
        near = ndimage.distance_transform_edt(s.sea) * CELL
        shore = (near < 26) & ~s.sea & ~s.core & s.mine & ~s.cov & (H < 6) & (sl < .6)
        shore |= s.sea & (H > -1.) & (ndimage.distance_transform_edt(~s.sea) * CELL < 9) & ~s.cov & (H < 0)
        J, I = np.nonzero(shore)
        if len(J):
            X, Z = (I + s.i0) * CELL - S / 2, (J + s.j0) * CELL - S / 2
            w = np.clip(noise(X.astype(np.float32), Z.astype(np.float32), 90, 31, 3) - .1, 0, 2.2) ** 2 * (1.25 - s.shel[J, I]); w /= max(w.sum(), 1e-9)
            for k in rng.choice(len(J), min(int(budget * 1.2), int((w > 0).sum())), p=w, replace=False):
                a, sc = rng.uniform(0, 6.28), size()
                s.put("boulder_sea_" + "abc"[min(2, int(rng.random() * 3))], J[k] + rng.uniform(-.5, .5), I[k] + rng.uniform(-.5, .5), H[J[k], I[k]], (np.cos(a), np.sin(a)), sc, .28 * sc, "shore")

    def stacks(s, n):
        """a few stacks off the exposed heads, on the line the cliff once held"""
        walls = [p for p in s.out if p["set"] == "sea_wall" and p["piece"] in ("cliff_wall_a", "cliff_wall_b", "cliff_wall_e", "cliff_wall_c")]
        s.rng.shuffle(walls)
        made = []
        for p in walls:
            if len(made) >= n:
                break
            y = np.radians(p["yaw"]); o = (-np.sin(y), np.cos(y)); r = s.rng.uniform(48, 85)
            x, z = p["x"] + o[0] * r + s.rng.uniform(-15, 15), p["z"] + o[1] * r + s.rng.uniform(-15, 15)
            j, i = (z + S / 2) / CELL - s.j0, (x + S / 2) / CELL - s.i0
            q = int(26 / CELL)
            a = s.sea[max(0, int(j) - q):int(j) + q + 1, max(0, int(i) - q):int(i) + q + 1]
            if a.size < 40 or not a.all() or s.near_core[int(j), int(i)] < 170 or s.H[int(j), int(i)] < -28 or any(np.hypot(x - u, z - v) < 140 for u, v in made):
                continue
            t = max(v for v in [27.] + [measure(p["piece"])["top"] * p["scale"] * s.rng.uniform(.6, .95)])
            k = min(list(STACKS)[:4], key=lambda v: abs(np.log(STACKS[v] / t)) + .25 * s.rng.random())
            made.append((x, z)); yaw = float(s.rng.uniform(0, 360))
            s.put(k, j, i, 0., (-np.sin(np.radians(yaw)), np.cos(np.radians(yaw))), float(np.clip(t / STACKS[k], .75, 1.2)), 0., "stack")
        return len(made)


# ---------------------------------------------------------------------------------------------------------------------------- the ground
FIT = set(SEA) | set(BANDS) | set(ENDS.values()) | set(GULLY)


def conform(H, places, keep, log=None, cuts=False):
    """The ground fitted to the pieces, on whatever grid H is. Per piece: a = metres across, m = metres in from its face.
    up to behind its deepest gully: nearly down to its foot, so that not even an 11 m triangle comes through the face; then rising inside the rock; from 5 m short of
    its back edge on, as high as its turf; easing back to the hill over a width that suits the difference."""
    n = H.shape[0]; c = S / (n - 1)
    up, wu = np.zeros(H.shape, np.float32), np.zeros(H.shape, np.float32)
    lid = np.full(H.shape, 1e4, np.float32); most = np.zeros(H.shape, np.float32)
    free = 1 - np.clip(ndimage.gaussian_filter((keep > 0).astype(np.float32), 9 / c) * 3.5, 0, 1); free[keep > 0] = 0
    for p in places:
        if p["piece"] not in FIT:
            continue
        M = measure(p["piece"]); sc = p["scale"]; y = np.radians(p["yaw"])
        ox, oz = -np.sin(y), np.cos(y)
        W, D = M["w"] * sc, M["depth"] * sc
        R = np.hypot(W / 2 + 6, D + 75)
        j, i = (p["z"] + S / 2) / c, (p["x"] + S / 2) / c; q = int(R / c) + 2
        a0, a1, b0, b1 = max(0, int(j) - q), min(n, int(j) + q + 1), max(0, int(i) - q), min(n, int(i) + q + 1)
        yy, xx = np.mgrid[a0:a1, b0:b1]
        dx, dz = (xx - i) * c, (yy - j) * c
        m, a = -(dx * ox + dz * oz), dx * oz - dz * ox                    # in, and along the piece's own x
        h = H[a0:a1, b0:b1]
        foot = p["base"] - p["sink"]
        cr = foot + np.interp(a / sc, M["xs"], M["crest"]) * sc - .25
        sea_ = p["set"] in ("sea_wall", "fall")
        lo = np.where(m < 8., foot - 1.2, foot + .6) if sea_ else max(foot + 1.2, .6)      # behind notch and caves it is land again: nothing asks for sea inside a cliff
        # inside
        r0 = min(D - 6., max(8., D - 14.5 * sc))                                            # behind the deepest gully
        z = np.where(m < r0, lo + .08 * np.maximum(m, 0), lo + 1. + (cr - lo - 1.) * np.clip((m - r0) / np.maximum(D - 5. - r0, 1.), 0, 1))
        on = (np.abs(a) < W / 2 - 1.) & (m > (-.6 * c if sea_ else -2.)) & (m < D - 5.)
        z = np.where(on, np.minimum(z, cr - .9), 1e4)
        sub = lid[a0:a1, b0:b1]; np.minimum(sub, z.astype(np.float32), out=sub)
        # behind
        wd = np.clip(np.abs(cr - h) * 2.6, 14, 65)
        side = 1 - sm(W / 2 - 3., W / 2 + 6., np.abs(a))
        t = (1 - sm(0, 1, (m - (D - 5.)) / wd)) * (m >= D - 5. - c) * side
        q = t ** 10                                                         # the nearer piece decides: a mean of two heights leaves the taller one open behind
        up[a0:a1, b0:b1] += (cr * q).astype(np.float32); wu[a0:a1, b0:b1] += q.astype(np.float32)
        sub = most[a0:a1, b0:b1]; np.maximum(sub, t.astype(np.float32), out=sub)
    k = most * free
    out = np.where(wu > 1e-20, H + (up / np.maximum(wu, 1e-20) - H) * k, H)
    under = lid < 9e3
    out = np.where(under, np.where(free > .5, np.minimum(lid, 1e4), np.minimum(out, H)), out)
    # nothing that was sea becomes land; and in front of a sea wall the land gives way to the water
    out = np.where((H <= 0) & (out > 0), H, out)
    dry = np.ones(H.shape, bool)                                       # only a sea wall may take land from the shore, and only its own foot
    for p in places:
        if p["set"] in ("sea_wall", "fall"):
            q = int(75 / c); j, i = int((p["z"] + S / 2) / c), int((p["x"] + S / 2) / c)
            dry[max(0, j - q):j + q + 1, max(0, i - q):i + q + 1] = False
    out = np.where((H > 0) & dry, np.maximum(out, np.minimum(H, .6)), out)
    # ground left standing among the cuts, a cell or two wide and banked by no piece: a needle
    ring = ndimage.uniform_filter(under.astype(np.float32), 5); op = ndimage.grey_opening(out, size=(3, 3))
    out = np.where(~under & (most < .2) & (free > .5) & (ring > .4) & (out - op > 3.) & (op > 0), op, out)
    out = np.where(keep > 0, H, out)
    if log:
        log(f"  {n}: {int((np.abs(out - H) > .5).sum() * c * c / 1e4)} ha fitted to the pieces")
    return (out.astype(np.float32), under) if cuts else out.astype(np.float32)


def gaps(H, places, sets=("wall", "band")):
    """metres of air under the foot of each hill piece on this map: the third largest of nine places along its face (0 or less: it stands in the ground)"""
    c = S / (H.shape[0] - 1); g = np.full(len(places), -99.)
    for n, p in enumerate(places):
        if p["set"] in sets and p["piece"] in FIT:
            y = np.radians(p["yaw"]); ox, oz = -np.sin(y), np.cos(y); a = np.linspace(-.4, .4, 9) * measure(p["piece"])["w"] * p["scale"]
            h = ndimage.map_coordinates(H, [(p["z"] + 3 * oz - a * ox + S / 2) / c, (p["x"] + 3 * ox + a * oz + S / 2) / c], order=1, mode="nearest")
            g[n] = np.sort(p["base"] - p["sink"] - BELOW * p["scale"] - h)[-3]
    return g


def at(H, x, z):
    c = S / (H.shape[0] - 1)
    return ndimage.map_coordinates(H, [(z + S / 2) / c, (x + S / 2) / c], order=1, mode="nearest")


def backs(H, under, places):
    """metres by which the ground behind a piece lies under its turf: there one would look into the hollow back. Places inside a neighbour do not count: nobody sees them"""
    g = np.full(len(places), -99.); u = ndimage.binary_dilation(under).astype(np.float32)
    for n, p in enumerate(places):
        if p["piece"] in FIT:
            M = measure(p["piece"]); sc = p["scale"]; y = np.radians(p["yaw"]); ox, oz = -np.sin(y), np.cos(y); a = np.linspace(-.42, .42, 9) * M["w"] * sc; m = M["depth"] * sc + 1.
            x, z = p["x"] - m * ox + a * oz, p["z"] - m * oz - a * ox
            v = (p["base"] - p["sink"] + np.interp(a / sc, M["xs"], M["crest"]) * sc - at(H, x, z))[at(u, x, z) < .5]
            if len(v) >= 3:
                g[n] = np.quantile(v, .7)
    return g


def loose(N8, N4, out):
    """scree and blocks laid on the fitted ground of both maps: a fan by the lowest part of its rim, and only where the ground under the rim is even enough"""
    o, n = [], [0, 0]
    for p in out:
        if p["set"] == "talus":
            M = measure(p["piece"]); sc = p["scale"]; y = np.radians(p["yaw"]); ox, oz = -np.sin(y), np.cos(y); lo, hi = extent(p["piece"])
            t = np.linspace(-1, 1, 9); X = np.r_[t * lo[0], np.full(5, lo[0]) * .8, np.full(5, hi[0]) * .8] * sc; Y = np.r_[np.full(9, lo[1]) * .85, np.linspace(lo[1], hi[1] * .5, 5), np.linspace(lo[1], hi[1] * .5, 5)] * sc
            h = np.minimum(*[at(N, p["x"] - Y * ox + X * oz, p["z"] - Y * oz - X * ox) for N in (N8, N4)])
            if h.max() > 0:                                                  # (one that lies on the sea bed stays as it is)
                q = float(np.sort(h)[2])
                if p["base"] - q > 5 * sc or np.median(h) - q > 5 * sc:
                    n[0] += 1; continue
                p["base"] = round(min(p["base"], q + p["sink"] - .1 - lo[2] * sc), 2)
        elif p["set"] in ("fallen", "shore"):
            a, b = (float(at(N, np.array([p["x"]]), np.array([p["z"]]))[0]) for N in (N8, N4))
            if abs(a - b) > 1.3 * p["scale"]:
                n[1] += 1; continue
            p["base"] = round(min(a, b), 2)
        o.append(p)
    print(f"  left out for uneven ground: {n[0]} fans, {n[1]} blocks", flush=True)
    return o


def extent(k, _c={}):
    """corners of the exported file: across, into the land, up"""
    if k not in _c:
        b = open(os.path.join(KIT, k + ".glb"), "rb").read(); J = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]])
        A = [J["accessors"][q["attributes"]["POSITION"]] for m in J["meshes"] for q in m["primitives"]]
        a, c = np.min([v["min"] for v in A], 0), np.max([v["max"] for v in A], 0)
        _c[k] = (np.array([a[0], -c[2], a[1]]), np.array([c[0], -a[2], c[1]]))
    return _c[k]


def stand(H, H4, keep, k4, out):
    """No hill piece may hang in the air. Judged on the ground as fitted, on both maps, because a piece lower down can take the ground from one above:
    up to 5 m short it is let down (its turf takes the hill with it), more and it is left out, with a wall that then stands alone and the rubble of both."""
    for turn in range(6):
        (A, ua), (B, ub) = conform(H, out, keep, cuts=True), conform(H4, out, k4, cuts=True)
        g = np.maximum(gaps(A, out), gaps(B, out)); hollow = np.maximum(backs(A, ua, out), backs(B, ub, out)) > HOLLOW
        wet = np.array([p["set"] in ("wall", "band") and p["base"] < -3 for p in out])      # a hill wall has no waterline
        bad = g > .2
        print(f"  round {turn}: hanging {int(bad.sum())} of {int((g > -99).sum())}, hollow backs {int(hollow.sum())}, hill walls in the sea {int(wet.sum())}", flush=True)
        if not (bad | hollow | wet).any():
            break
        gone = list(np.nonzero(hollow | wet)[0]); bad &= ~(hollow | wet)
        for n in np.nonzero(bad)[0]:
            p = out[n]; p["low"] = p.get("low", 0.) + g[n] + .4
            if p["low"] > 5. or turn >= 3:
                gone.append(n)
            else:
                p["base"] = round(float(p["base"] - g[n] - .4), 2)
        off = set(gone)
        wall = [n for n, p in enumerate(out) if p["set"] == "wall" and n not in off]
        if wall:
            q = np.array([(out[n]["x"], out[n]["z"]) for n in wall]); t = cKDTree(q)
            off |= {n for n, d in zip(wall, t.query(q, k=2)[0][:, 1]) if d > 75}
        if off:
            t = cKDTree(np.array([(out[n]["x"], out[n]["z"]) for n in off]))
            left = [(p["x"], p["z"]) for n, p in enumerate(out) if n not in off and p["set"] in ("wall", "sea_wall", "fall")]
            t2 = cKDTree(np.array(left)) if left else None
            for n, p in enumerate(out):
                if p["set"] == "talus" and t.query((p["x"], p["z"]))[0] < 55 and (t2 is None or t2.query((p["x"], p["z"]))[0] > 40):
                    off.add(n)
        out = [p for n, p in enumerate(out) if n not in off]
    for p in out:
        p.pop("low", None)
    return out


def main():
    import world
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    old = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16"))
    H = C.read_r16(os.path.join(C.CACHE, "wet.r16")); keep = np.load(os.path.join(C.CACHE, "keep.npy")); shel = np.load(os.path.join(C.CACHE, "shelter.npy"))
    W = world_json()
    T, big = isles.tiles(old)
    out = []
    for t in T:
        n = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        if (names and n not in names) or not os.path.exists(os.path.join(C.CACHE, f"tile_{n}.npz")):
            continue
        s = Tile(t, H, shel, W["falls"])
        a = s.shore(); b = s.hills(); c = s.stacks(int(round(1 + t["area"] / 7))) if a > 6 else 0
        s.litter(t["area"] * 95)
        out += s.out
        print(f"{n:26s} shore {a:4d}  hill walls {b[0]:4d}  ledges {b[1]:4d}  stacks {c}", flush=True)
    for q in W["cliffs"].get("stacks", []):
        tall = float(q.get("top", 60)); k = min(STACKS, key=lambda v: abs(np.log(STACKS[v] / tall)))
        out.append(dict(piece=k, x=q["x"], z=q["z"], base=0.0, yaw=0.0, scale=round(tall / measure(k)["top"], 3), sink=0.0, set="named_stack"))
    H4, k4 = world.coarse(H, keep); k4 = k4.astype(np.float32)
    out = stand(H, H4, keep, k4, out)
    N8, N4 = conform(H, out, keep, print), conform(H4, out, k4, print)
    out = loose(N8, N4, out)
    doc = dict(version=3, generator="Tools/Photoreal/terrain/placements.py",
               note="Metres, web axes: x east, z south (= UE Y), base = height of the piece's own z = 0 before `sink` is taken off. yaw is UE yaw (degrees, x towards y) for a mesh imported so that its face looks along local +Y "
                    "(Blender -y, glTF +z). The world direction of the face is (-sin yaw, cos yaw) in (x, z). No piece is mirrored. Both height maps are fitted to these pieces: use them together. Pieces: Data/Photoreal/Cliffs.", counts={}, placements=out)
    for p in out:
        doc["counts"][p["piece"]] = doc["counts"].get(p["piece"], 0) + 1
    o = os.path.join(C.OUT, "cliff_placements.json") if not names else os.path.join(C.CACHE, "place_test.json")
    json.dump(doc, open(o + ".tmp", "w"), separators=(",", ":")); os.replace(o + ".tmp", o)
    print(len(out), "pieces", doc["counts"])
    if names:
        C.write_r16(os.path.join(C.CACHE, "fit_test.r16"), N8); C.write_r16(os.path.join(C.CACHE, "fit4_test.r16"), N4)
    else:
        world.save(N8, keep, N4); world.waypoints()
    stones(N8, out, o)


def stones(H, out, o):
    """field stones, 0.4 to 3 m, in drifts below the bands and faces, thinning out downhill"""
    rng = np.random.default_rng(3)
    sl = np.hypot(*np.gradient(H, CELL))
    src = np.zeros(H.shape, np.float32)
    for p in out:
        if p["set"] in ("band", "wall", "wall_tier"):
            j, i = C.ij(p["x"], p["z"]); src[min(int(j), C.N - 1), min(int(i), C.N - 1)] += 1
    near_ = ndimage.uniform_filter(src, 25) * 25
    c_ = np.arange(C.N, dtype=np.float32) * CELL - S / 2
    pr = np.zeros(H.shape, np.float32)
    for r0 in range(0, C.N, 512):
        X_, Z_ = np.meshgrid(c_, c_[r0:r0 + 512])
        pr[r0:r0 + 512] = np.clip(noise(X_, Z_, 130, 21, 3) * 0.9 + 0.1, 0, None) ** 2 * np.clip(near_[r0:r0 + 512], 0, 1.5)
    pr *= (sl > 0.10) & (sl < 0.95) & (H > 3)
    J, I = np.nonzero(pr > 0.01)
    if not len(J):
        return
    p_ = pr[J, I].astype(np.float64); p_ /= p_.sum()
    n = min(200000, len(J) * 2)
    ks = rng.choice(len(J), n, p=p_)
    jj, ii = J[ks] + rng.uniform(-.5, .5, n), I[ks] + rng.uniform(-.5, .5, n)
    hh = ndimage.map_coordinates(H, (jj, ii), order=1)
    kind = rng.choice(4, n, p=(.52, .33, .08, .07))
    sz = np.clip(0.40 * rng.pareto(1.7, n) + 0.40, 0.40, 3.2)
    rows = [[round(float(i * CELL - S / 2), 1), round(float(j * CELL - S / 2), 1), round(float(h), 2), int(y), round(float(q), 2), int(k)] for j, i, h, y, q, k in zip(jj, ii, hh, rng.integers(0, 360, n), sz, kind)]
    json.dump(dict(version=1, note="Small stones in the turf below the crags. Each row: x, z, ground height, yaw (degrees), scale, index into pieces. Sink each by 0.3 m x scale. Same axes as cliff_placements.json.",
                   pieces=["boulder_angular_a", "boulder_angular_b", "boulder_split_a", "boulder_split_b"], rows=rows), open(o.replace("cliff_placements", "stone_placements").replace("place_test", "stone_test"), "w"), separators=(",", ":"))
    print(n, "stones")


if __name__ == "__main__":
    main()

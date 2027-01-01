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
import flows
import isles
from splat import noise

CELL, S = C.CELL, C.S
G, sm = ndimage.gaussian_filter, C.smooth
KIT = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs")
SEA = {"cliff_low_b": 11, "cliff_low_a": 16, "cliff_wall_d": 27, "cliff_wall_c": 35, "columnar_wall_b": 27, "columnar_wall_a": 35, "cliff_wall_a": 53, "cliff_wall_b": 62, "cliff_wall_f": 76, "cliff_wall_e": 80,
       "cliff_wall_k": 38, "cliff_wall_g": 44, "cliff_wall_h": 48, "cliff_wall_l": 52, "cliff_wall_i": 58, "cliff_wall_j": 70}
BANDS = {"band_c": 4, "band_a": 6, "band_b": 9, "flow_long_a": 10, "flow_long_b": 16}
LONG = {"flow_long_a": 10, "flow_long_b": 16}                  # one low flow each, 90 to 120 m long: for the steps too low for a wall
HERO = [dict(piece="klakkr", x=205., z=-2065., base=0., yaw=0., scale=1., sink=0., set="hero")]     # whole rocks, one mesh each (cliffs/massif.py), and the level spots on them: x, z, height, metres
SPOTS = [(212.0, -2054.3, 228.5, 7.), (215.0, -2144.0, 150.8, 6.)]
ENDS = {1: "cliff_end_r", -1: "cliff_end_l"}
GULLY = {"cliff_gully_b": 35, "cliff_gully_a": 62}
STACKS = {"sea_stack_a": 28, "sea_stack_b": 38, "sea_stack_c": 53, "sea_stack_d": 72, "sea_stack_e": 102}
BELOW = 4.0                                                   # metres every piece goes on below its own z = 0
HOLLOW = 6.0                                                  # metres the ground may lie under the turf behind: the skirt hides 3.5; a slit of 2.5 m seen from inland is better than a hole in the run seen from the sea
SINKS = (0., 9., 18., 27., 45.)                             # let down by these, the contacts of a taller piece fall on the neighbours' (10, 27, 35, 53, 62, 80 m)
APART = 300.0                                                # metres in which the same model (and hand) should not come back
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
    def __init__(s, t, H, shel, falls, ds, used, keep=None):
        s.used = used                                         # {(piece, hand): [(x, z), ...]} of the whole world
        s.t = t
        s.n = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        z = np.load(os.path.join(C.CACHE, f"tile_{s.n}.npz"))
        j0, j1, i0, i1 = t["box"]
        s.j0, s.i0 = j0, i0
        s.H = H[j0:j1, i0:i1].astype(np.float32)
        s.mine = z["mine"] if "mine" in z else np.ones(s.H.shape, bool)
        s.core = z["keep"] > 0 if keep is None else keep[j0:j1, i0:i1] > 0
        ax = np.arange(C.N, dtype=np.float32) * CELL - S / 2
        s.tilt = flows.offset(*np.meshgrid(ax[i0:i1], ax[j0:j1]), G(np.minimum(ds[j0:j1, i0:i1], 1200), 6))
        s.shel = shel[j0:j1, i0:i1].astype(np.float32)
        s.sea = s.H <= 0
        s.near_core = ndimage.distance_transform_edt(~s.core) * CELL
        s.cov = np.zeros(s.H.shape, bool)
        s.low = np.full(s.H.shape, 1e4, np.float32)           # how far down the pieces that cover a cell reach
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
            wx, wz = (I[x] + oi[x] * 0 + s.i0) * CELL - S / 2, (J[x] + s.j0) * CELL - S / 2
            best = None
            for k_, t in tops.items():
                for mir in (0, 1):
                    q = s.used.get((k_, mir))
                    near = min((np.hypot(wx - u, wz - v) for u, v in q[-400:]), default=1e9) if q else 1e9
                    dull = 3.0 * max(0., 1 - near / APART) ** .5 + (.5 if k_ == last else 0)
                    for sk in (SINKS if why == "sea_wall" else (0.,)):
                        if t - sk < 7 or sk > .62 * t:
                            continue
                        own = (t - sk) * sc
                        fit = abs(np.log(h / own)) if why == "sea_wall" else (3. * max(0., np.log(h / own)) + .08 * max(0., np.log(own / h)))
                        c = 1.5 * fit + dull + .004 * sk + .08 * rng.random() + (.25 if k_.startswith("col") else 0)
                        if best is None or c < best[0]:
                            best = (c, k_, mir, sk)
            _, k, mir, sk = best
            s.used.setdefault((k, mir), []).append((wx, wz))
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
            made.append([k, c_[0], c_[1], base if base is not None else 0., (o[1], o[0]), sc, sink + sk * sc, why, h, mir])
            last = k
            x = y
        if ends and made:
            for e, q in ((0, made[0]), (1, made[-1])):
                # which hand, seen from in front: the run goes to the viewer's right when sg says so
                hand = (1 if e else -1) * (1 if sg < 0 else -1)
                h = q[8]
                if why == "sea_wall" and h > 19 and len(made) > 1:
                    q[0] = ENDS[hand]; q[5] = float(np.clip(h / 35, .7, 1.4)); q[6] = 0.; q[9] = 0
                ox, oz = q[4]
                t_ = hand * (.22 if len(made) > 1 else 0.)                              # turned in, so that its outer end goes into the slope
                q[4] = (ox * np.cos(t_) + oz * np.sin(t_), oz * np.cos(t_) - ox * np.sin(t_))
        return made

    def clear(s, j, i, o, w, depth, top):
        """no footprint in the piece or just before it, unless it lies above the brow"""
        a, m = np.meshgrid(np.arange(-w / 2, w / 2 + 1, 4), np.arange(-7, depth + 4, 4))
        jj = np.clip(np.round(j + (-o[1] * m + o[0] * a) / CELL).astype(int), 0, s.H.shape[0] - 1); ii = np.clip(np.round(i + (-o[0] * m - o[1] * a) / CELL).astype(int), 0, s.H.shape[1] - 1)
        for q in HERO:
            hw = hero(q); x, z = (ii + s.i0) * CELL - S / 2, (jj + s.j0) * CELL - S / 2
            if (at(hw["near"], x - q["x"], z - q["z"], 1.) > .5).any():
                return False
        c = s.core[jj, ii]
        return not (c & ((s.H[jj, ii] < top - .3) | (m < 6.))).any()

    def under(s, j, i, o, w, depth, top, most=9.):
        """height of the lowest protected spot in the piece, where letting it down by `most` metres at the most takes it under that spot"""
        a, m = np.meshgrid(np.arange(-w / 2, w / 2 + 1, 4), np.arange(6, depth + 4, 4))
        jj = np.clip(np.round(j + (-o[1] * m + o[0] * a) / CELL).astype(int), 0, s.H.shape[0] - 1); ii = np.clip(np.round(i + (-o[0] * m - o[1] * a) / CELL).astype(int), 0, s.H.shape[1] - 1)
        h = s.H[jj, ii][s.core[jj, ii]]
        return float(h.min()) if len(h) and top - most < h.min() < top + .3 else top + .4

    def banked(s, j, i, base, o, M, sc):
        """is there a hill behind the piece for its turf to run on into? a panel in front of a narrow horn shows its open back"""
        a, m = np.meshgrid(np.array([-.36, -.18, 0, .18, .36]) * M["w"] * sc, np.array([.8, 1.15]) * M["depth"] * sc)
        h = s.at(s.H, j + (-o[1] * m + o[0] * a) / CELL, i + (-o[0] * m - o[1] * a) / CELL).max(0)
        own = base + np.interp(a[0] / sc, M["xs"], M["crest"]) * sc
        return (h > own - 14).sum() >= 4 and (h > own - 24).all()

    def settle(s, made):
        """drops what would stand in a yard, keeps the rest; returns the pieces placed"""
        n = 0
        for k, j, i, base, o, sc, sink, why, h, *mir in made:
            M = measure(k)
            if not s.clear(j, i, o, M["w"] * sc * .96, M["depth"] * sc, base - sink + M["top"] * sc):
                continue
            s.put(k, j, i, base, o, sc, sink, why, **(dict(mirror=1) if mir and mir[0] else {}))
            a, m = np.meshgrid(np.arange(-M["w"] * sc / 2, M["w"] * sc / 2 + 1, 3.), np.arange(-8, M["depth"] * sc, 3.))
            jj = np.clip(np.round(j + (-o[1] * m + o[0] * a) / CELL).astype(int), 0, s.H.shape[0] - 1); ii = np.clip(np.round(i + (-o[0] * m - o[1] * a) / CELL).astype(int), 0, s.H.shape[1] - 1)
            s.cov[jj, ii] = True; s.low[jj, ii] = np.minimum(s.low[jj, ii], base - sink - BELOW * sc)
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
                sc = min((float(np.abs(np.log(hh[:, None] / (T[None] * c))).min(1).mean()) + .25 * abs(np.log(c)), c) for c in (.96, 1., 1.05))[1]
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
        """walls on every step of the pile that is taller than a man-high ledge: course above course, each from end to end of its face"""
        F = np.where(s.sea, -999, s.H + s.tilt).astype(np.float32)
        lo, hi = float(F[~s.sea].min()), float(F[~s.sea].max())
        n = [0, 0]
        tops = {k: v for k, v in SEA.items() if v >= 27 and k[:3] != "col"}
        E = flows.edges()[0]
        for below, e_ in list(zip(E[:-1], E[1:]))[::-1]:                      # from the top down: the lip decides, and a lower course goes in under the foot of the one above
            L = e_ - 1.5
            if not max(lo, 14) < L < hi:
                continue
            for line in s.lines(F, L, 8):
                q = s.walk(line, soft=9.)
                if q is None:
                    continue
                J, I, oj, oi, sg = q
                top = s.at(s.H, J, I) + 1.
                m = np.arange(0, 33, 3.)                                          # up to the lip: as far as the ground above goes on as sheer
                U = s.at(s.H, J[:, None] - oj[:, None] * m / CELL, I[:, None] - oi[:, None] * m / CELL)
                st = np.cumprod(ndimage.maximum_filter1d((np.diff(U, axis=1) / 3. > 1.3).astype(int), 3, axis=1), 1).sum(1)
                rise = np.clip(ndimage.gaussian_filter1d(ndimage.median_filter(U[np.arange(len(J)), st] + 1. - top, 9, mode="nearest"), 4), 0, 40)
                top = top + rise
                m = np.arange(0, 48, 3.)
                P = s.at(s.H, J[:, None] + oj[:, None] * m / CELL, I[:, None] + oi[:, None] * m / CELL)
                st = np.cumprod(ndimage.maximum_filter1d((-np.diff(P, axis=1) / 3. > 1.15).astype(int), 3, axis=1), 1).sum(1)
                low = P[np.arange(len(J)), np.clip(st, 1, len(m) - 1)]
                h = ndimage.gaussian_filter1d(ndimage.median_filter(top - low, 9, mode="nearest"), 4)
                steep = (h - rise) / np.maximum(st * 3., 5.)
                h = np.minimum(h, 74.)                                             # one course of a taller face: the next one down carries it
                back = s.low[np.clip(np.round(J - oj * 1.5).astype(int), 0, s.H.shape[0] - 1), np.clip(np.round(I - oi * 1.5).astype(int), 0, s.H.shape[1] - 1)]
                free = (back > top - 16.) & (s.low[np.clip(np.round(J).astype(int), 0, s.H.shape[0] - 1), np.clip(np.round(I).astype(int), 0, s.H.shape[1] - 1)] > top - 16.) & (s.at(s.mine.astype(np.float32), J, I) > .5)
                for a, b in s.runs((h > 17) & (steep > 1.45) & free, 11, 6):
                    while a < b - 7:                                          # a run follows the dip: it is cut where its foot has moved
                        e = min(b, a + 20)
                        while e < b and abs(top[e] - top[a]) < 2.5:
                            e += 4
                        e = min(e, b)
                        sc = float(np.clip(np.median(h[a:e + 1]) / 34, .78, 1.12))
                        made = s.fill(J, I, oj, oi, sg, a, e, h + 5., tops, sc, 0., "wall", back=-1.)
                        for q_ in made:
                            M = measure(q_[0]); j, i = q_[1], q_[2]; x = int(np.argmin(np.hypot(J - j, I - i)))
                            own = float(np.median(M["crest"][len(M["crest"]) // 4: 3 * len(M["crest"]) // 4])) * sc
                            q_[3] = float(np.median(top[max(0, x - 7):x + 8])) + .5 - own          # its turf meets the lip; what is left of it below goes into the ground
                            q_[3] = min(q_[3], s.under(j, i, q_[4], M["w"] * sc * .96, M["depth"] * sc, q_[3] + M["top"] * sc) - M["top"] * sc - .35)
                        made = [q_ for q_ in made if s.banked(*q_[1:5], measure(q_[0]), sc)]
                        c = s.falls
                        made = [q_ for q_ in made if not len(c) or np.min(np.hypot(c[:, 1] - q_[1], c[:, 0] - q_[2])) * CELL > measure(q_[0])["w"] * sc / 2 + 5]
                        k = s.settle(made); n[0] += k
                        for _ in range(int(k > 0) * int(s.rng.random() < .67) * (1 + int(e - a > 30))):               # two benches in three lie under scree and turf
                            x = int(s.rng.integers(a, e)); g = float(P[x, min(len(m) - 1, st[x] + 1)])
                            s.put("talus_fan_" + "abc"[s.rng.integers(3)], J[x] + oj[x] * 3 * (st[x]) / CELL, I[x] + oi[x] * 3 * st[x] / CELL, g - .8, (oi[x], oj[x]), s.rng.uniform(.6, 1.2), .3, "talus")
                        a = e
                s.longs(J, I, oj, oi, sg, top, h, steep, free)
        n[1] = sum(p["piece"] in LONG for p in s.out)
        return n

    def longs(s, J, I, oj, oi, sg, top, h, steep, free):
        """steps of 6 to 17 m: a single flow laid open, long and low, in every other place; the rest stays turf and scree"""
        for a, b in s.runs((h > 6) & (h <= 17) & (steep > .8) & free & (s.at(s.H, J, I) > 6), 20, 8):
            x = a + int(s.rng.integers(0, 12))
            while x < b - 16:
                k = "flow_long_b" if np.median(h[x:x + 40]) > 12 else "flow_long_a"; M = measure(k); sc = float(np.clip(s.rng.normal(.92, .14), .65, 1.2)); y = min(b, x + int(M["w"] * sc / 2)); p0, p1 = np.array([J[x], I[x]]), np.array([J[y], I[y]]); L_ = np.hypot(*(p1 - p0)) * CELL
                if L_ > .55 * M["w"] * sc and s.rng.random() < .7:
                    d = (p1 - p0) / (L_ / CELL); o = np.array([sg * d[1], -sg * d[0]]); m = (np.stack([J[x:y + 1], I[x:y + 1]], 1) - p0) @ o * CELL
                    if np.ptp(m) < 14:
                        c_ = (p0 + p1) / 2 + o * (np.quantile(m, .6) + 3.5) / CELL; t = float(np.median(top[x:y + 1])); own = float(np.median(M["crest"][len(M["crest"]) // 5: 4 * len(M["crest"]) // 5])) * sc; q = s.near(k, c_)
                        if np.ptp(top[x:y + 1]) < 9 and q:
                            s.settle([[k, c_[0], c_[1], t + .4 - own, (o[1], o[0]), sc, 0., "band", 12., int(s.rng.random() < .5)]])
                x = y + int(s.rng.integers(4, 26))

    def near(s, k, c):
        """is the same model far enough away?"""
        w = ((c[1] + s.i0) * CELL - S / 2, (c[0] + s.j0) * CELL - S / 2); u = s.used.setdefault((k, 0), [])
        if any(np.hypot(w[0] - a, w[1] - b) < 190 for a, b in u[-400:]):
            return False
        u.append(w); return True

    def summits(s):
        """the big stack under every sheer protected summit (flows.buttes), turned and let down until all its protected spots lie on it"""
        n = 0
        k = "sea_stack_e"; T = roof(k)
        for q in flows.buttes(s.H, s.core)[0]:
            if s.at(s.mine.astype(np.float32), q["j"], q["i"]) < .5:
                continue
            two = q["size"][0] > 66                                               # a long summit is two stacks grown together
            sc = float(np.clip(max(q["size"][0] / (76 if two else 60), q["size"][1] / 42), .6, 1.5))
            jj, ii = np.nonzero(s.core[max(0, int(q["j"]) - 14):int(q["j"]) + 15, max(0, int(q["i"]) - 14):int(q["i"]) + 15]); jj = jj + max(0, int(q["j"]) - 14); ii = ii + max(0, int(q["i"]) - 14)
            far = s.H[jj, ii] > q["top"] - 8; jj, ii = jj[far], ii[far]
            low, bare = [], np.ones(len(jj), bool)

            def fit(cj, ci, sc, turns):
                """the stack at (cj, ci), turned the way that carries most of the spots highest up"""
                best = None
                for turn in turns:
                    ang = np.arctan2(q["ax"][1], q["ax"][0]) + turn                       # the piece's own x along the longer axis of the summit
                    cx, cz = np.cos(ang), np.sin(ang)                                     # (x, z) of the piece's x; it looks along (-cz, cx)
                    dx, dz = (ii - ci) * CELL, (jj - cj) * CELL
                    r = ndimage.map_coordinates(T, [(dx * -cz + dz * cx) / sc + 40, (dx * cx + dz * cz) / sc + 40], order=0, mode="constant", cval=-99.)
                    v = s.H[jj, ii] - r * sc
                    if (r > 20).any():
                        b_ = float(np.quantile(v[r > 20], .08)) - .3
                        c = b_ + .5 * (r > 20).sum()                                      # high up, and with as many of the spots on it as may be
                        if best is None or c > best[0]:
                            best = (c, b_, (-cz, cx), (r > 20) & (v - b_ < 16))
                if best is None:
                    return 0
                s.put(k, cj, ci, best[1], best[2], sc, 0., "butte"); low.append(best[1]); bare[best[3]] = False
                return 1
            near = np.array([-.35, 0, .35])
            for w_ in ((-1, 1) if two else (0,)):
                shift = w_ * .24 * q["size"][0] / CELL
                n += fit(q["j"] + q["ax"][1] * shift, q["i"] + q["ax"][0] * shift, sc, np.r_[np.pi * (w_ > 0) + near, np.pi * (w_ <= 0) + near])
            for _ in range(2):                                                # spots left over on one side: a smaller one there
                if bare.sum() < 3:
                    break
                far_ = np.hypot(jj - jj[bare].mean(), ii - ii[bare].mean()) * CELL; me = bare & (far_ < 35)
                if me.sum() < 3 or not fit(jj[me].mean(), ii[me].mean(), .85, np.linspace(0, 2 * np.pi, 8, endpoint=False)):
                    break
                n += 1
            # its faces: narrow walls all the way round, a few metres outside the protected rim, their turf just under it
            rim = float(np.quantile(s.H[jj, ii], .2)) - .5; ring = 0
            for deep, high in ((20., 58.),):
                j0, i0 = max(0, int(q["j"]) - 26), max(0, int(q["i"]) - 26)
                L_ = [v + [j0, i0] for v in s.lines(s.H[j0:j0 + 53, i0:i0 + 53], q["top"] - deep, 14)]
                L_ = [v for v in L_ if np.hypot(*(v.mean(0) - [q["j"], q["i"]])) * CELL < 45]
                w = s.walk(max(L_, key=len), soft=10.) if L_ else None
                if w is None:
                    continue
                J, I, oj, oi, sg = w
                made = s.fill(J, I, oj, oi, sg, 0, len(J) - 1, np.full(len(J), high), {"cliff_wall_i": 58, "cliff_wall_g": 44, "cliff_wall_l": 52}, 1.12, 0., "wall", back=-6.5, ends=False)
                for v in made:
                    M = measure(v[0]); v[3] = rim - (deep - 20.) - float(np.median(M["crest"][len(M["crest"]) // 4: 3 * len(M["crest"]) // 4])) * v[5]
                ring += s.settle(made)
            y, x = np.ogrid[:s.H.shape[0], :s.H.shape[1]]
            on = np.hypot(y - q["j"], x - q["i"]) * CELL < max(q["size"]) / 2 + 10
            s.cov |= on; s.low[on] = np.minimum(np.where(s.low[on] < 9e3, s.low[on], 1e4), min(rim - 60., s.H.max()))
            print(f"    summit at {(q['i'] + s.i0) * CELL - S / 2:.0f}, {(q['j'] + s.j0) * CELL - S / 2:.0f}: {len(low)} stacks, {ring} walls round it", flush=True)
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


def massif(H, keep):
    """The land goes up inside a whole rock, a few metres under its lowest skin near by: whoever stands on it by the height map stands on the rock, and no triangle of 11 m comes out of it"""
    c = S / (H.shape[0] - 1); H = H.copy()
    for q in HERO:
        top = hero(q)["top"]; r = int(np.ceil(c)) + 1; low = ndimage.minimum_filter(top, 2 * r + 1) - 1.2; k = int(200 / c); j, i = int((q["z"] + S / 2) / c), int((q["x"] + S / 2) / c); sl = np.s_[j - k:j + k + 1, i - k:i + k + 1]
        Z, X = np.meshgrid(np.arange(j - k, j + k + 1) * c - S / 2, np.arange(i - k, i + k + 1) * c - S / 2, indexing="ij"); t = at(low, X - q["x"], Z - q["z"], 1.); h = H[sl]
        H[sl] = np.where((t > h) & (keep[sl] <= 0), t, h)
    for x, z, h, r in SPOTS:
        k = int(r / c) + 2; j, i = int((z + S / 2) / c), int((x + S / 2) / c); Z, X = np.meshgrid(np.arange(j - k, j + k + 2) * c - S / 2, np.arange(i - k, i + k + 2) * c - S / 2, indexing="ij"); d = np.hypot(X - x, Z - z); sl = np.s_[j - k:j + k + 2, i - k:i + k + 2]
        H[sl] = np.where(d <= max(r, c), h, np.where(d < max(r, c) + 1.5 * c, np.maximum(H[sl], np.minimum(h - .3, h - .5 * (d - r))), H[sl]))
    return H


def conform(H, places, keep, log=None, cuts=False):
    """The ground fitted to the pieces, on whatever grid H is. Per piece: a = metres across, m = metres in from its face.
    up to behind its deepest gully: nearly down to its foot, so that not even an 11 m triangle comes through the face; then rising inside the rock; from 5 m short of
    its back edge on, as high as its turf; easing back to the hill over a width that suits the difference."""
    n = H.shape[0]; c = S / (n - 1)
    up, wu = np.zeros(H.shape, np.float32), np.zeros(H.shape, np.float32)
    lid = np.full(H.shape, 1e4, np.float32); most = np.zeros(H.shape, np.float32); mesh = np.full(H.shape, -999., np.float32)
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
        cr = foot + np.interp(a / sc * (-1 if p.get("mirror") else 1), M["xs"], M["crest"]) * sc - .25
        sea_ = p["set"] in ("sea_wall", "fall")
        lo = np.where(m < 8., max(foot, 0.) - 1.2, max(foot, 0.) + .6) if sea_ else max(foot + 1.2, .6)      # behind notch and caves it is land again: nothing asks for sea inside a cliff
        # inside
        r0 = min(D - 6., max(8., D - 14.5 * sc))                                            # behind the deepest gully
        z = np.where(m < r0, lo + .08 * np.maximum(m, 0), lo + 1. + (cr - lo - 1.) * np.clip((m - r0) / np.maximum(D - 5. - r0, 1.), 0, 1))
        on = (np.abs(a) < W / 2 - 1.) & (m > (-.6 * c if sea_ else -2.)) & (m < D - 5.)
        bd = ndimage.map_coordinates(body(p["piece"]), [m / sc + 20, a / sc * (-1 if p.get("mirror") else 1) + 50], order=0, mode="constant", cval=-99.)
        on &= (m < 7.) | (bd > -50)                                         # only under the mesh itself
        sub = mesh[a0:a1, b0:b1]; np.maximum(sub, np.where(bd > -50, foot + bd * sc, -999.).astype(np.float32), out=sub)
        z = np.where(on, np.minimum(z, cr - .9), 1e4)
        sub = lid[a0:a1, b0:b1]; np.minimum(sub, z.astype(np.float32), out=sub)
        # behind
        hill = np.maximum(cr, np.minimum(h, cr + 3.2 * np.maximum(m - (D - 5.), 0)))        # a hill that goes on up behind the turf stays: only what is lower is raised
        wd = np.clip(np.abs(cr - h) * 2.6, 14, 65)
        side = 1 - sm(W / 2 - 3., W / 2 + 6., np.abs(a))
        t = (1 - sm(0, 1, (m - (D - 5.)) / wd)) * (m >= D - 5. - c) * side
        q = t ** 10                                                         # the nearer piece decides: a mean of two heights leaves the taller one open behind
        up[a0:a1, b0:b1] += (hill * q).astype(np.float32); wu[a0:a1, b0:b1] += q.astype(np.float32)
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
    # a pit between two pieces that no mesh covers: the old slope again
    for _ in range(2):
        roof_ = np.maximum(out, mesh); full = ndimage.grey_closing(roof_, size=(5, 5))
        out = np.where((full - roof_ > 3.5) & (H - out > 2.5) & (mesh < out - .5) & (H > 0), np.minimum(H, full - 1.), out)
    for sz in (3, 3, 5):                                                # and a slot one or two cells wide between a crest and the hill behind it, or between two crests: filled to just under the lower side
        roof_ = np.maximum(out, mesh); full = ndimage.grey_closing(roof_, size=(sz, sz)); lip = ndimage.maximum_filter(under.astype(np.uint8), 5) > 0
        out = np.where((full - roof_ > 1.4) & lip & (mesh < out + .3) & (H > 0), full - .5, out)
    out = massif(np.where(keep > 0, H, out).astype(np.float32), keep)
    if log:
        log(f"  {n}: {int((np.abs(out - H) > .5).sum() * c * c / 1e4)} ha fitted to the pieces")
    return (out.astype(np.float32), under) if cuts else out.astype(np.float32)


def body(k, _c={}):
    """how high a piece stands on every metre: rows = metres in from its face (from -20), columns = metres across (from -50); -99 where there is none of it"""
    if k not in _c:
        b = open(os.path.join(KIT, k + ".glb"), "rb").read(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); o = 20 + n + 8; g = np.full((101, 101), -99., np.float32)
        for m in J["meshes"]:
            for q in m["primitives"]:
                a = J["accessors"][q["attributes"]["POSITION"]]; v = J["bufferViews"][a["bufferView"]]
                P = np.frombuffer(b, "<f4", a["count"] * 3, o + v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3)
                np.maximum.at(g, (np.clip(np.round(-P[:, 2]).astype(int) + 20, 0, 100), np.clip(np.round(P[:, 0]).astype(int) + 50, 0, 100)), P[:, 1])
        _c[k] = ndimage.grey_closing(g, 5)
    return _c[k]


def gaps(H, places, sets=("wall", "band")):
    """metres of air under the foot of each hill piece on this map: the third largest of nine places along its face (0 or less: it stands in the ground)"""
    c = S / (H.shape[0] - 1); g = np.full(len(places), -99.)
    for n, p in enumerate(places):
        if p["set"] in sets and p["piece"] in FIT:
            y = np.radians(p["yaw"]); ox, oz = -np.sin(y), np.cos(y); a = np.linspace(-.4, .4, 9) * measure(p["piece"])["w"] * p["scale"]
            h = ndimage.map_coordinates(H, [(p["z"] + 3 * oz - a * ox + S / 2) / c, (p["x"] + 3 * ox + a * oz + S / 2) / c], order=1, mode="nearest")
            g[n] = np.sort(p["base"] - p["sink"] - BELOW * p["scale"] - h)[-3]
    # what stands on the turf of another piece does not hang
    W = [n for n, p in enumerate(places) if p["piece"] in FIT or p["set"] == "butte"]
    if W:
        T = cKDTree(np.array([(places[n]["x"], places[n]["z"]) for n in W]))
        for n in np.nonzero(g > .2)[0]:
            p = places[n]; y = np.radians(p["yaw"]); ox, oz = -np.sin(y), np.cos(y); a = np.linspace(-.4, .4, 9) * measure(p["piece"])["w"] * p["scale"]
            x, z = p["x"] + 3 * ox + a * oz, p["z"] + 3 * oz - a * ox; h = at(H, x, z)
            for k in T.query_ball_point((p["x"], p["z"]), 70):
                q = places[W[k]]
                if W[k] == n:
                    continue
                M = measure(q["piece"]); u = np.radians(q["yaw"]); qx, qz = -np.sin(u), np.cos(u); dx, dz = x - q["x"], z - q["z"]
                m, c_ = -(dx * qx + dz * qz), dx * qz - dz * qx
                inn = (np.abs(c_) < M["w"] * q["scale"] / 2) & ((m > 2) & (m < M["depth"] * q["scale"]) if q["set"] != "butte" else np.abs(m) < 22 * q["scale"])
                h = np.where(inn, np.maximum(h, q["base"] - q["sink"] + np.interp(c_ / q["scale"], M["xs"], M["crest"]) * q["scale"] - 1.), h)
            g[n] = np.sort(p["base"] - p["sink"] - BELOW * p["scale"] - h)[-3]
    return g


def hero(q, _c={}):
    """a whole rock on a grid of 1 m round its own middle, 401 x 401, rows along world z: height of its top (-99: none), and what is within 14 m of it"""
    k = q["piece"]
    if k not in _c:
        b = open(os.path.join(KIT, k + ".glb"), "rb").read(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); o = 28 + n; g = np.full((401, 401), -99., np.float32)
        for m in J["meshes"]:
            for u in m["primitives"]:
                a = J["accessors"][u["attributes"]["POSITION"]]; v = J["bufferViews"][a["bufferView"]]; P = np.frombuffer(b, "<f4", a["count"] * 3, o + v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3)
                np.maximum.at(g, (np.clip(np.round(P[:, 2]).astype(int) + 200, 0, 400), np.clip(np.round(P[:, 0]).astype(int) + 200, 0, 400)), P[:, 1])
        g = ndimage.grey_closing(g, 3); _c[k] = dict(top=g, near=(ndimage.distance_transform_edt(g < -50) < 14).astype(np.float32))
    return _c[k]


def at(H, x, z, c=None):
    if c:                                                                    # a grid of c metres round 0, 0
        return ndimage.map_coordinates(H, [z / c + H.shape[0] // 2, x / c + H.shape[1] // 2], order=1, mode="constant", cval=-99.)
    c = S / (H.shape[0] - 1)
    return ndimage.map_coordinates(H, [(z + S / 2) / c, (x + S / 2) / c], order=1, mode="nearest")


def backs(H, under, places):
    """metres by which the ground behind a piece lies under its turf: there one would look into the hollow back. Places inside a neighbour do not count: nobody sees them"""
    g = np.full(len(places), -99.); u = ndimage.binary_dilation(under).astype(np.float32)
    for n, p in enumerate(places):
        if p["piece"] in FIT:
            M = measure(p["piece"]); sc = p["scale"]; y = np.radians(p["yaw"]); ox, oz = -np.sin(y), np.cos(y); a = np.linspace(-.42, .42, 9) * M["w"] * sc; m = M["depth"] * sc + 1.
            x, z = p["x"] - m * ox + a * oz, p["z"] - m * oz - a * ox
            v = (p["base"] - p["sink"] + np.interp(a / sc * (-1 if p.get("mirror") else 1), M["xs"], M["crest"]) * sc - at(H, x, z))[at(u, x, z) < .5]
            if len(v) >= 3:
                g[n] = np.quantile(v, .7)
    return g


def fins(H, places):
    """walls of which an end stands free: metres of its side that neither the ground nor another piece covers, the worse of its two ends"""
    g = np.zeros(len(places)); W = [n for n, p in enumerate(places) if p["piece"] in FIT or p["set"] in ("butte", "tor")]
    T = cKDTree(np.array([(places[n]["x"], places[n]["z"]) for n in W]))
    for n, p in enumerate(places):
        if p["set"] != "wall":
            continue
        M = measure(p["piece"]); sc = p["scale"]; y = np.radians(p["yaw"]); ox, oz = -np.sin(y), np.cos(y); a = np.repeat([-1, 1], 3) * (M["w"] / 2 * sc + 3.); m = np.tile([.45, .7, .95], 2) * M["depth"] * sc
        x, z = p["x"] - m * ox + a * oz, p["z"] - m * oz - a * ox; h = at(H, x, z)
        for k in T.query_ball_point((p["x"], p["z"]), 85):
            q = places[W[k]]
            if W[k] != n:
                u = np.radians(q["yaw"]); qx, qz = -np.sin(u), np.cos(u); dx, dz = x - q["x"], z - q["z"]
                t = ndimage.map_coordinates(body(q["piece"]), [-(dx * qx + dz * qz) / q["scale"] + 20, (dx * qz - dz * qx) / q["scale"] * (-1 if q.get("mirror") else 1) + 50], order=0, mode="constant", cval=-99.)
                h = np.maximum(h, np.where(t > -50, t * q["scale"] + q["base"] - q["sink"], -999))
        own = p["base"] - p["sink"] + np.interp(np.array([-1, 1]) * M["w"] * .42 * (-1 if p.get("mirror") else 1), M["xs"], M["crest"]) * sc
        g[n] = (own - h.reshape(2, 3).max(1)).max()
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
                if p["base"] - q > 10 * sc or np.median(h) - q > 8 * sc:                          # its upper part may lie in the hill, its rim may not hang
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


def seat(H, H4, A):
    """the blocks round the foot of a whole rock go down onto the finished ground (of both maps the lower), a third of their height into it"""
    n = m = 0
    for p in A:
        if p["set"] == "talus":                                                       # and no fan of scree keeps a rim in the air
            sc = p["scale"]; y = np.radians(p["yaw"]); ox, oz = -np.sin(y), np.cos(y); lo, hi = extent(p["piece"]); t = np.linspace(-1, 1, 9); X = np.r_[t * lo[0] * .9, np.full(5, lo[0]) * .8, np.full(5, hi[0]) * .8] * sc; Y = np.r_[np.full(9, lo[1]) * .88, np.linspace(lo[1], hi[1] * .5, 5), np.linspace(lo[1], hi[1] * .5, 5)] * sc
            q = float(np.minimum(*[at(N, p["x"] - Y * ox + X * oz, p["z"] - Y * oz - X * ox) for N in (H, H4)]).min())
            if q > 0 and p["base"] - p["sink"] + lo[2] * sc > q - .1:
                m += 1; p["base"] = round(q + p["sink"] - .1 - lo[2] * sc, 2)
        if p["set"] == "apron":                                                       # of the two maps the lower, but never more than half under the finer one: on steep ground the coarse map lies metres lower, and the block was gone
            a, c = extent(p["piece"]); hi = (c - a)[2] * p["scale"]; g8, g4 = (float(at(N, np.array([p["x"]]), np.array([p["z"]]))[0]) for N in (H, H4)); b = round(max(min(g8, g4), g8 - .2 * hi) - .33 * hi - a[2] * p["scale"], 2); n += abs(b - p["base"]) > .3; p["base"] = b
    print(f"  {n} blocks at the foot of the plug set down again, {m} fans of scree let down", flush=True)
    Q = [p for p in A if p["set"] in ("fallen", "shore") and p["piece"].startswith("boulder")]; x, z, k = (np.array([p[q] for p in Q], float) for q in ("x", "z", "scale")); E = [extent(p["piece"]) for p in Q]; lo = np.array([e[0][2] for e in E]) * k; hi = np.array([e[1][2] for e in E]) * k - lo; g = np.asarray(at(H, x, z)); b = np.array([p["base"] - p["sink"] for p in Q]) + lo
    f = os.path.join(C.OUT, "Paths.json"); way = np.array([q[:2] for v in json.load(open(f))["settlements"].values() for q in v["nodes"]], float) if os.path.exists(f) else np.zeros((1, 2)) + 1e6
    far = cKDTree(way).query(np.stack([x, z], 1))[0] > 3 + hi; up = ((g - b) / hi > .72) & far; r = 0                      # boulders the ground has swallowed since they were laid: a little over half of them in the ground is enough
    for i in np.nonzero(up)[0]:
        Q[i]["base"] = round(float(g[i] - .55 * hi[i] - lo[i] + Q[i]["sink"]), 2); r += 1
    # and none shows its underside on the downhill side: its bottom lies under the lowest ground round its foot, as long as over a third of it still stands out
    Q += [p for p in A if p["set"] == "apron" and p["piece"].startswith("boulder")]; x, z, k = (np.array([p[q] for p in Q], float) for q in ("x", "z", "scale")); E = [extent(p["piece"]) for p in Q]; lo = np.array([e[0][2] for e in E]) * k; hi = np.array([e[1][2] for e in E]) * k - lo; w = np.array([min(e[1][0] - e[0][0], e[1][1] - e[0][1]) for e in E]) * k * .45; g = np.asarray(at(H, x, z)); b = np.array([p["base"] - p["sink"] for p in Q]) + lo; t = np.arange(8) * np.pi / 4
    foot = np.min([at(H, x + w * np.cos(q), z + w * np.sin(q)) for q in t], 0); want = np.maximum(foot - .03 * hi, g - .62 * hi); low = (want < b - .03) & (g > 0); n = 0
    for i in np.nonzero(low)[0]:
        Q[i]["base"] = round(float(want[i] - lo[i] + Q[i]["sink"]), 2); n += 1
    print(f"  {r} boulders lifted out of the ground again, {n} set down on their lower side", flush=True)
    return A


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
    for turn in range(9):
        (A, ua), (B, ub) = conform(H, out, keep, cuts=True), conform(H4, out, k4, cuts=True)
        g = np.maximum(gaps(A, out), gaps(B, out)); hollow = np.maximum(backs(A, ua, out), backs(B, ub, out)) > HOLLOW
        wet = np.array([p["set"] in ("wall", "band") and p["base"] < -3 for p in out])      # a hill wall has no waterline
        bad = g > .2
        print(f"  round {turn}: hanging {int(bad.sum())} of {int((g > -99).sum())}, hollow backs {int(hollow.sum())}, hill walls in the sea {int(wet.sum())}", flush=True)
        if not (bad | hollow | wet).any() and turn > 3:
            break
        free_ = fins(A, out) > 24. if 1 <= turn <= 3 else np.zeros(len(out), bool)              # an end that stands open
        if free_.any():
            print(f"    open ends {int(free_.sum())}", flush=True)
        gone = list(np.nonzero(hollow | wet | free_)[0]); bad &= ~(hollow | wet | free_)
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


def spires(H):
    """a stack of rock round every lone spot that stands high over its surroundings (reform.tame, which has taken the land down there): its top is the spot"""
    out = []
    rng = np.random.default_rng(12)
    f = os.path.join(C.CACHE, "skerries.json")
    for x, z, top, low, *_ in json.load(open(f)) if os.path.exists(f) else []:
        tall = top - low + 9
        k = min(list(STACKS)[:4], key=lambda v: abs(np.log(STACKS[v] / tall)) + .2 * rng.random())
        sc = float(np.clip(tall / STACKS[k], .55, 1.5))
        yaw = float(rng.integers(0, 360))
        out.append(dict(piece=k, x=x, z=z, base=round(top - crown(k) * sc + .1, 2), yaw=yaw, scale=round(sc, 3), sink=0.0, set="tor"))
        a = np.arange(8) * np.pi / 4; g = float(np.sort(at(H, x + 11 * sc * np.cos(a), z + 11 * sc * np.sin(a)))[1])
        for _ in range(2):                                                    # it goes on down until it stands: another one under it, a little wider, turned
            p = out[-1]
            if p["base"] - BELOW * p["scale"] < g:
                break
            c = min(1.5, p["scale"] * 1.12)
            out.append(dict(p, piece="sea_stack_d", scale=round(c, 3), yaw=(p["yaw"] + 180) % 360, base=round(p["base"] + 20 * c - crown("sea_stack_d") * c, 2)))
    return out


NOSE = {"buttress_a": 62., "buttress_b": 54., "buttress_c": 78.}


def noses(H, places, keep, W):
    """a buttress of rock over every smooth cone or tent of bare land that is steeper than soil can lie (tents.py) and has no piece on it: the broken end of a ridge, its back in the hill, its highest place a little over the cone's"""
    import tents
    have = [k for k in NOSE if os.path.exists(os.path.join(KIT, k + ".glb"))]; out = []; rng = np.random.default_rng(41)
    if not have:
        return out
    T, _ = tents.find(H, places, keep); J = W["rivers"]; wet = np.array([q[:2] for r in J for q in r["pts"]] + [(f["x"], f["z"]) for f in W["falls"]], float); from_ = cKDTree(wet)
    for t in T:
        if t["tall"] < 26 or t["open"] < 34 or any(np.hypot(t["x"] - q["x"], t["z"] - q["z"]) < 26 for q in out) or any(np.hypot(t["x"] - v["x"], t["z"] - v["z"]) < 170 for v in HERO) or from_.query((t["x"], t["z"]))[0] < 22:
            continue
        k = have[rng.integers(len(have))]; sc = float(np.clip((t["tall"] + 8) / NOSE[k], .45, 1.5)); u = np.array(t["dir"], float); n = np.hypot(*u)
        if n < .05:
            u, n = np.array([np.cos(len(out)), np.sin(len(out))]), 1.
        u /= n; out.append(dict(piece=k, x=t["x"], z=t["z"], base=round(t["h"] + 1.5 - NOSE[k] * sc, 2), yaw=round(float(np.degrees(np.arctan2(-u[0], u[1]))), 1), scale=round(sc, 3), sink=0.0, set="nose"))
    spots_ = np.nonzero(keep > 0); tr = cKDTree(np.c_[spots_[1] * CELL - S / 2, spots_[0] * CELL - S / 2]) if len(spots_[0]) else None
    return [p for p in out if tr is None or tr.query((p["x"], p["z"]))[0] > 24 * p["scale"]]                       # a place of the game stays as it is


def hanging(H, A, share=.10):
    """the buttresses in A whose lower edge stands out over the ground and over every other piece on more than a share of its length -> set of their places in A"""
    import buried
    N_ = H.shape[0]; one = np.full(H.shape, -99., np.float32); two = one.copy(); who = np.full(H.shape, -1, np.int32); rim = {}
    for n, p in enumerate(A):
        if p["piece"].startswith(("boulder", "talus")):
            continue
        big = p["set"] in ("hero", "crust"); g = hero(p)["top"] if big else buried.grid(p["piece"]); k = g.shape[0] // 2; sc = p["scale"]; r = int((k if big else min(k, 70)) * sc * 1.1 / CELL) + 1; j, i = (p["z"] + S / 2) / CELL, (p["x"] + S / 2) / CELL
        s0, s1 = slice(max(0, int(j) - r), min(N_, int(j) + r + 2)), slice(max(0, int(i) - r), min(N_, int(i) + r + 2)); yy, xx = np.mgrid[s0, s1]; dz, dx = (yy - j) * CELL, (xx - i) * CELL; y = np.radians(p["yaw"])
        u, v = (dx * np.cos(y) + dz * np.sin(y)) / sc * (-1 if p.get("mirror") else 1), (-dx * np.sin(y) + dz * np.cos(y)) / sc; jj, ii = np.round(v).astype(int) + k, np.round(u).astype(int) + k; ok = (jj >= 0) & (ii >= 0) & (jj < g.shape[0]) & (ii < g.shape[1])
        t = np.where(ok, g[np.clip(jj, 0, g.shape[0] - 1), np.clip(ii, 0, g.shape[1] - 1)], -99.); on = t > -50; t = np.where(on, t * sc + p["base"] - p["sink"], -99.).astype(np.float32); a, b, w = one[s0, s1], two[s0, s1], who[s0, s1]; up = t > a; b[:] = np.where(up, a, np.maximum(b, t)); w[up] = n; a[up] = t[up]
        if p["set"] == "nose":
            rim[n] = (s0, s1, on & ~ndimage.binary_erosion(on))
    bad = set()
    for n, (s0, s1, e) in rim.items():
        low = A[n]["base"] - A[n]["sink"] - 5. * A[n]["scale"]; under = np.maximum(H[s0, s1], np.where(who[s0, s1] == n, two[s0, s1], one[s0, s1]))
        if e.any() and (under[e] < low).mean() > share:
            bad.add(n)
    return bad


def after():
    """on the finished files (python3 placements.py after; the last step of a full run): plots by the plug whose ground came out too steep get a level place, tall cones that still show get buttresses all the way down, and no buttress stands over a place"""
    import buried
    import tents
    import world
    H, H4 = (C.read_r16(os.path.join(C.OUT, f"Heightmap_{n}.r16")).copy() for n in (8129, 4033)); keep = np.load(os.path.join(C.CACHE, "keep.npy")); W = world_json(); n0 = 0
    for v in W.get("village", []):
        if v.get("stilt") or not any(np.hypot(v["x"] - q["x"], v["z"] - q["z"]) < 260 for q in HERO):
            continue
        a = np.arange(12) * np.pi / 6; r = v.get("r", 4.)
        if np.ptp(at(H, v["x"] + r * np.cos(a), v["z"] + r * np.sin(a))) / (2 * r) < .30:
            continue
        n0 += 1; mid = float(at(H, np.array([v["x"]]), np.array([v["z"]]))[0])
        for M in (H, H4):
            c = S / (M.shape[0] - 1); j, i = (v["z"] + S / 2) / c, (v["x"] + S / 2) / c; q = int(26 / c) + 2; a0, b0 = int(j) - q, int(i) - q; yy, xx = np.mgrid[a0:a0 + 2 * q + 1, b0:b0 + 2 * q + 1]; d = np.hypot(yy - j, xx - i) * c
            t = 1 - sm(r + 5., r + 20., d); h = M[a0:a0 + 2 * q + 1, b0:b0 + 2 * q + 1]; h[:] = h + (mid + (h - mid) * .45 - h) * t
    f = os.path.join(C.OUT, "cliff_placements.json"); doc = json.load(open(f)); A = doc["placements"]; k0 = len(A); S_ = buried.spots()
    J, I = np.nonzero(keep > 0); tr = cKDTree(np.c_[I * CELL - S / 2, J * CELL - S / 2]); wet = cKDTree(np.array([q[:2] for r in W["rivers"] for q in r["pts"]] + [(q["x"], q["z"]) for q in W["falls"]], float)); rng = np.random.default_rng(43); have = [k for k in NOSE if os.path.exists(os.path.join(KIT, k + ".glb"))]
    for step in range(2):
        T, _ = tents.find(H, A, keep); new = []
        for t in T:
            if t["tall"] < 24 or t["open"] < 22 or any(np.hypot(t["x"] - v["x"], t["z"] - v["z"]) < 170 for v in HERO):
                continue
            u = np.array(t["dir"], float); u = u / max(np.hypot(*u), 1e-6); x, z = t["x"], t["z"]; top = t["h"]; low = t["h"] - t["tall"]
            for _ in range(5):                                                  # from the highest place down the way it falls, each one's top over the land it stands in
                k = have[rng.integers(len(have))]; sc = float(np.clip((top - low + 8) / NOSE[k], .45, 1.5)) * rng.uniform(.9, 1.)
                if wet.query((x, z))[0] > 14 and tr.query((x, z))[0] > 20 * sc and all(np.hypot(x - q["x"], z - q["z"]) > 20 for q in new):
                    new.append(dict(piece=k, x=round(float(x), 2), z=round(float(z), 2), base=round(top + 2. - NOSE[k] * sc, 2), yaw=round(float(np.degrees(np.arctan2(-u[0], u[1]))) + float(rng.uniform(-25, 25)), 1), scale=round(sc, 3), sink=0.0, set="nose"))
                x, z = x + u[0] * 30, z + u[1] * 30; top = float(at(H, np.array([x]), np.array([z]))[0])
                if top < low + 14 or top < 5:
                    break
        A = A + new; B = [q for q in A if q["set"] == "nose"]; off = {id(B[n]) for _, n, _ in buried.over(B, H, S_)}; A = [q for q in A if id(q) not in off]; print(f"  after, round {step}: {len(T)} cones and tents, {len(new)} more buttresses, {len(off)} over a place taken away", flush=True)
    for step in range(12):                                                    # what is left hanging goes; what stood on it may hang then
        bad = hanging(H, A)
        if not bad:
            break
        A = [q for n, q in enumerate(A) if n not in bad]; print(f"  after: {len(bad)} buttresses over a drop taken away", flush=True)
    doc["placements"] = seat(H, H4, A); doc["counts"] = {}
    for p in A:
        doc["counts"][p["piece"]] = doc["counts"].get(p["piece"], 0) + 1
    json.dump(doc, open(f + ".tmp", "w"), separators=(",", ":")); os.replace(f + ".tmp", f)
    if n0:
        world.save(H, keep, H4)
    print(f"  after: {n0} plots levelled, {k0} -> {len(A)} pieces")


def drowned(p):
    """a piece that stands inside a whole rock"""
    for q in HERO:
        j, i = int(round(p["z"] - q["z"])) + 200, int(round(p["x"] - q["x"])) + 200
        if p["set"] != "hero" and 0 <= j < 401 and 0 <= i < 401 and hero(q)["top"][max(0, j - 6):j + 7, max(0, i - 6):i + 7].max() > p["base"] + 4:
            return True
    return False


def apron(H):
    """what has come down from a whole rock: one continuous belt of blocks round its foot, 20 to 60 m wide and uneven, sorted as a scree is: grit and small blocks under the wall, the largest rolled furthest down.
    Every block goes a third into the ground. No fans: laid against a rock that stands free they read as heaps"""
    rng = np.random.default_rng(77); out = []
    for q in HERO:
        R = 200; k = 2 * R + 1; j, i = np.mgrid[:k, :k]; x, z = i - float(R) + q["x"], j - float(R) + q["z"]
        t = hero(q)["top"]; h0 = at(H, x.ravel(), z.ravel()).reshape(k, k); rock = t > h0 + 1.; d, (jj, ii) = ndimage.distance_transform_edt(~rock, return_indices=True)
        n1, n2 = (noise(x.astype(np.float32), z.astype(np.float32), 34 * m, 78 + m, 3) for m in (1, 3)); far = np.clip(38 + 24 * n2 + 10 * n1, 20, 60); u = d / far           # 0 at the wall, 1 at the end of the belt
        ok = (d > 1) & (u < 1.12) & (h0[jj, ii] - h0 > -1.) & (h0 > 1); patch = np.clip(.75 + .9 * n1, .18, 1.6)
        for n, sizes, mid, wide, kinds in ((130, (3.2, 7.5), .80, .20, ("boulder_angular_c", "boulder_angular_d", "boulder_split_c")), (850, (1.4, 3.2), .55, .28, ("boulder_angular_b", "boulder_angular_c", "boulder_angular_d", "boulder_split_a", "boulder_split_b")),
                                           (2300, (.5, 1.4), .25, .32, ("boulder_angular_a", "boulder_angular_c", "boulder_angular_d", "boulder_split_b", "boulder_split_c"))):
            w = np.where(ok, np.exp(-((u - mid) / wide) ** 2) * patch, 0).ravel()
            for v in rng.choice(w.size, min(n, int((w > 0).sum())), p=w / w.sum(), replace=False):
                p = kinds[rng.integers(len(kinds))]; a, c = extent(p); sc = float((sizes[0] + (sizes[1] - sizes[0]) * rng.random() ** 2) / (c - a).max()); bx, bz = float(x.ravel()[v] + rng.uniform(-.5, .5)), float(z.ravel()[v] + rng.uniform(-.5, .5))
                out.append(dict(piece=p, x=round(bx, 2), z=round(bz, 2), base=round(float(h0.ravel()[v]) - .33 * (c - a)[2] * sc - a[2] * sc, 2), yaw=int(rng.integers(360)), scale=round(sc, 3), sink=0.0, set="apron"))
    return out


def roof(k, _c={}):
    """height of a stack's top on every metre round its middle, 81 x 81, rows along the way it looks"""
    if k not in _c:
        b = open(os.path.join(KIT, k + ".glb"), "rb").read(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); o = 20 + n + 8; g = np.full((81, 81), -99., np.float32)
        for m in J["meshes"]:
            for q in m["primitives"]:
                a = J["accessors"][q["attributes"]["POSITION"]]; v = J["bufferViews"][a["bufferView"]]
                P = np.frombuffer(b, "<f4", a["count"] * 3, o + v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3)
                np.maximum.at(g, (np.clip(np.round(P[:, 2]).astype(int) + 40, 0, 80), np.clip(np.round(P[:, 0]).astype(int) + 40, 0, 80)), P[:, 1])
        _c[k] = ndimage.grey_closing(g, 3)
    return _c[k]


def crown(k, _c={}):
    """height of a stack's top at its middle"""
    if k not in _c:
        b = open(os.path.join(KIT, k + ".glb"), "rb").read(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); o = 20 + n + 8; P = []
        for m in J["meshes"]:
            for q in m["primitives"]:
                a = J["accessors"][q["attributes"]["POSITION"]]; v = J["bufferViews"][a["bufferView"]]
                P.append(np.frombuffer(b, "<f4", a["count"] * 3, o + v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3))
        P = np.concatenate(P); _c[k] = float(np.quantile(P[np.hypot(P[:, 0], P[:, 2]) < 2.5, 1], .9))
    return _c[k]


def main():
    import world
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    old = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16"))
    H = C.read_r16(os.path.join(C.CACHE, "wet.r16")); keep = np.load(os.path.join(C.CACHE, "keep.npy")); shel = np.load(os.path.join(C.CACHE, "shelter.npy"))
    W = world_json(); import hills; H = hills.second(H, keep, W)
    T, big = isles.tiles(old)
    out, used = [], {}
    ds = (ndimage.distance_transform_edt(H > 0) * CELL).astype(np.float32)
    for t in T:
        n = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        if (names and n not in names) or not os.path.exists(os.path.join(C.CACHE, f"tile_{n}.npz")):
            continue
        s = Tile(t, H, shel, W["falls"], ds, used, keep)
        a = s.shore(); u = s.summits(); b = s.hills(); c = s.stacks(int(round(1 + t["area"] / 7))) if a > 6 else 0
        s.litter(t["area"] * 95)
        out += s.out
        print(f"{n:26s} shore {a:4d}  hill walls {b[0]:4d}  ledges {b[1]:4d}  stacks {c}  summits {u}", flush=True)
    for q in W["cliffs"].get("stacks", []):
        tall = float(q.get("top", 60)); k = min(STACKS, key=lambda v: abs(np.log(STACKS[v] / tall)))
        out.append(dict(piece=k, x=q["x"], z=q["z"], base=0.0, yaw=0.0, scale=round(tall / measure(k)["top"], 3), sink=0.0, set="named_stack"))
    out += [q for q in spires(H) if not names or any(np.hypot(q["x"] - v["x"], q["z"] - v["z"]) < 900 for v in out)]
    out = [q for q in out if q["piece"].startswith(("boulder", "talus", "shore")) or q["set"] == "sea_wall" or not any(np.hypot(q["x"] - v["x"], q["z"] - v["z"]) < 135 for v in HERO)]; out = [q for q in out if not drowned(q)]; out += noses(H, out, keep, W) + apron(H) + [dict(v) for v in HERO if not names or any(np.hypot(v["x"] - u["x"], v["z"] - u["z"]) < 900 for u in out)]
    import buried
    A = [q for q in out if not q["piece"].startswith("boulder")]; low, off = {}, set()
    for _, n, t in buried.over(A, H, buried.spots()):                            # a protected place comes out on top of its stack, and no wall stands over one
        if A[n]["set"] in ("hero", "tor"):                                      # they carry their spots: world.spots puts those on top
            continue
        if A[n]["set"] in ("tor", "butte", "stack", "named_stack"):
            low[n] = max(low.get(n, 0), t + .2)
        else:
            off.add(id(A[n]))
    for n, t in low.items():
        A[n]["base"] = round(A[n]["base"] - t, 2)
    out = [q for q in out if id(q) not in off]
    print(f"  {len(low)} stacks let down under their perches, {len(off)} pieces over a protected place left out", flush=True)
    H4, k4 = world.coarse(H, keep); k4 = k4.astype(np.float32)
    out = stand(H, H4, keep, k4, out)
    N8, N4 = conform(H, out, keep, print), conform(H4, out, k4, print)
    import seal
    N8, N4, out = seal.pits(N8, N4, out, keep, seal.riverpoints())                              # no hole between walls that face each other
    N8, N4 = seal.yards(seal.seal(N8, out, keep)), seal.yards(seal.seal(N4, out, k4))                                    # no open slot behind a crest
    out = loose(N8, N4, out)
    doc = dict(version=3, generator="Tools/Photoreal/terrain/placements.py",
               note="Metres, web axes: x east, z south (= UE Y), base = height of the piece's own z = 0 before `sink` is taken off. yaw is UE yaw (degrees, x towards y) for a mesh imported so that its face looks along local +Y "
                    "(Blender -y, glTF +z). The world direction of the face is (-sin yaw, cos yaw) in (x, z). mirror = 1: the same model with its x turned about (its own mesh in the game: build scale -1, 1, 1). Both height maps are fitted to these pieces: use them together. Pieces: Data/Photoreal/Cliffs.", counts={}, placements=out)
    for p in out:
        doc["counts"][p["piece"]] = doc["counts"].get(p["piece"], 0) + 1
    o = os.path.join(C.OUT, "cliff_placements.json") if not names else os.path.join(C.CACHE, "place_test.json")
    json.dump(doc, open(o + ".tmp", "w"), separators=(",", ":")); os.replace(o + ".tmp", o)
    print(len(out), "pieces", doc["counts"])
    if names:
        C.write_r16(os.path.join(C.CACHE, "fit_test.r16"), N8); C.write_r16(os.path.join(C.CACHE, "fit4_test.r16"), N4)
    else:
        world.save(N8, keep, N4); world.waypoints(); world.spots(out)
    stones(N8, out, o)
    if not names:
        after()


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
    after() if sys.argv[1:] == ["after"] else main()

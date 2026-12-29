"""Where the cliff kit goes on the new land -> Data/Photoreal/World/cliff_placements.json, stone_placements.json.   python3 placements.py [isle ...]

The pieces follow the geology the land was made with (evolve.Pile). Walls stand on level lines: the shoreline, and the foot of every flow
where a face goes on for more than one flow; they climb a tall face in tiers, each standing where the last one ends, lapped by a third, no
model twice within five places, noses on the prows, gullies in the bays. Crags stand along the lip of every single band. Then talus,
platforms, boulders and field stones."""
import json
import os
import struct
import sys

import numpy as np
from contourpy import contour_generator
from scipy import ndimage

import common as C
import evolve
import isles

CELL, S = C.CELL, C.S
G, sm = ndimage.gaussian_filter, C.smooth
KIT = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs")


KNOWN = dict(talus_fan_a=dict(top=10, w=56, front=19, back=2), talus_fan_b=dict(top=7.5, w=32, front=14, back=2), talus_fan_c=dict(top=9, w=57, front=17, back=2))


def size(k):
    """from the exported file: top above its own zero, width, reach in front of the face, depth behind it"""
    f = os.path.join(KIT, k + ".glb")
    if not os.path.exists(f):                                                       # being exported again just now
        print("not in the kit at the moment, last known size used:", k)
        return KNOWN[k]
    b = open(f, "rb").read(1 << 22)
    n = struct.unpack("<I", b[12:16])[0]
    a = [q for q in json.loads(b[20:20 + n])["accessors"] if q.get("type") == "VEC3" and "min" in q]
    a = [q for q in a if q["max"][1] > 1.2 and max(abs(np.array(q["min"] + q["max"]))) > 1.01]
    lo, hi = np.min([q["min"] for q in a], 0), np.max([q["max"] for q in a], 0)
    return dict(top=float(hi[1]), w=float(hi[0] - lo[0]), front=float(hi[2]), back=float(-lo[2]))


WALLS = ["cliff_wall_a", "cliff_wall_b", "cliff_wall_c", "cliff_wall_d", "cliff_wall_e", "columnar_wall_a", "columnar_wall_b"]
TURN = ["cliff_nose_a", "cliff_corner_a"]
BAY = ["cliff_gully_a", "cliff_gully_b"]
CRAGS = ["crag_a", "crag_b", "crag_c", "crag_d"]
STACKS = ["sea_stack_a", "sea_stack_b", "sea_stack_c", "sea_stack_d", "sea_stack_e"]
D = {k: size(k) for k in WALLS + TURN + BAY + CRAGS + STACKS + ["shore_platform_a", "shore_platform_b", "talus_fan_a", "talus_fan_b", "talus_fan_c", "sea_arch"]}


def _falls():
    """where water comes down a face: points every 5 m along each fall"""
    from scipy.spatial import cKDTree
    q = [(f["x"] + (f["x1"] - f["x"]) * t, f["z"] + (f["z1"] - f["z"]) * t) for f in json.load(open(os.path.join(C.OUT, "World.json")))["falls"] for t in np.linspace(0, 1, 6)]
    return cKDTree(np.array(q or [(1e9, 1e9)]))


FALLS = _falls()


class Tile:
    def __init__(s, t, H):
        s.t = t
        s.n = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        z = np.load(os.path.join(C.CACHE, f"tile_{s.n}.npz"))
        j0, j1, i0, i1 = t["box"]
        s.j0, s.i0 = j0, i0
        s.mine = z["mine"] if "mine" in z else np.ones((j1 - j0, i1 - i0), bool)
        s.H = H[j0:j1, i0:i1].astype(np.float32)
        s.core, s.tilt = z["keep"] > 0, z["tilt"]
        s.pile = evolve.Pile(int(z["seed"]))
        s.sea = s.H <= 0
        s.Hs = G(np.maximum(s.H, -4), 1.6)
        s.gz, s.gx = np.gradient(s.Hs, CELL)
        s.cov = np.full(s.H.shape, -1e9, np.float32)
        s.rng = np.random.default_rng(t["k"] * 7 + 5)
        s.out = []

    def at(s, A, j, i, order=1):
        j, i = np.broadcast_arrays(np.asarray(j, float), np.asarray(i, float))
        return ndimage.map_coordinates(A, [np.atleast_1d(j), np.atleast_1d(i)], order=order, mode="nearest").reshape(j.shape)

    def put(s, piece, j, i, base, o, sc, sink, why, mirror=False):
        """o: which way the face looks, (x, z)"""
        yaw = float(np.degrees(np.arctan2(-o[0], o[1])))
        p = dict(piece=piece, x=round(float((i + s.i0) * CELL - S / 2), 1), z=round(float((j + s.j0) * CELL - S / 2), 1), base=round(float(base), 2), yaw=round(yaw, 1), scale=round(float(sc), 3), sink=round(float(sink), 2), set=why)
        if mirror:
            p["mirror"] = 1
        s.out.append(p)

    def falls(s, j, i, r):
        return FALLS.query((float((i + s.i0) * CELL - S / 2), float((j + s.j0) * CELL - S / 2)))[0] < r

    def lines(s, F, L):
        return [q[:, ::-1] for q in contour_generator(z=F).lines(L) if len(q) > 6]

    def mark(s, j, i, o, w, back, top):
        a, m = np.meshgrid(np.arange(-w / 2, w / 2 + 1, 3.5), np.arange(-9, back, 3.5))
        jj = np.round(j + (-o[1] * m + o[0] * a) / CELL).astype(int); ii = np.round(i + (-o[0] * m - o[1] * a) / CELL).astype(int)
        k = (jj >= 0) & (ii >= 0) & (jj < s.H.shape[0]) & (ii < s.H.shape[1])
        np.maximum.at(s.cov, (jj[k], ii[k]), top)

    def clear(s, j, i, o, w, top):
        """0 = a building stands in the face; else how far the top has to stay down (m)"""
        a, m = np.meshgrid(np.arange(-w / 2, w / 2 + 1, 4), np.arange(-8, 24, 4))
        jj = np.clip(np.round(j + (-o[1] * m + o[0] * a) / CELL).astype(int), 0, s.H.shape[0] - 1); ii = np.clip(np.round(i + (-o[0] * m - o[1] * a) / CELL).astype(int), 0, s.H.shape[1] - 1)
        c = s.core[jj, ii]
        if not c.any():
            return True, 0.0
        low = s.H[jj, ii][c].min()
        return low > top - 7, max(0.0, top + 1.2 - low)

    def walls(s, line, base0, why, hmin):
        """one level line: walk along it and stand walls where the ground goes up"""
        seg = np.hypot(*np.diff(line, axis=0).T) * CELL
        d = np.concatenate([[0], np.cumsum(seg)])
        if d[-1] < 30:
            return 0
        n = max(2, int(d[-1] / 3))
        q = np.linspace(0, d[-1], n)
        J, I = np.interp(q, d, line[:, 0]), np.interp(q, d, line[:, 1])
        k = min(9, n // 4)
        closed = np.hypot(J[0] - J[-1], I[0] - I[-1]) < 1.5
        Js, Is = (ndimage.gaussian_filter1d(v, 3.0, mode="wrap" if closed else "nearest") for v in (J, I))
        ox, oz = -s.at(s.gx, Js, Is), -s.at(s.gz, Js, Is)
        ox, oz = (ndimage.gaussian_filter1d(v / np.maximum(np.hypot(ox, oz), 1e-4), 2.5, mode="wrap" if closed else "nearest") for v in (ox, oz))
        m = np.maximum(np.hypot(ox, oz), 1e-4); ox, oz = ox / m, oz / m
        mm = np.arange(0, 100, 2.75)
        prof = s.at(s.H, J[:, None] - oz[:, None] * mm / CELL, I[:, None] - ox[:, None] * mm / CELL)
        ang = np.unwrap(np.arctan2(oz, ox))
        turn = np.zeros(n)
        if k > 1:
            turn[k:-k] = ang[2 * k:] - ang[:-2 * k]
        # + where the shore bulges outwards: the ground ahead on both sides falls away
        side = s.at(s.H, J + ox * 0 - 0, I) * 0
        mid_ = s.at(s.Hs, J - oz * 14 / CELL, I - ox * 14 / CELL); lr = 0.5 * sum(s.at(s.Hs, J - oz * 14 / CELL + e * ox * 22 / CELL, I - ox * 14 / CELL - e * oz * 22 / CELL) for e in (-1, 1))
        convex = np.where(mid_ > lr, 1, -1) * np.abs(turn)
        recent, x, made = [], 0, 0
        rng = s.rng
        while x < n:
            base = base0 if base0 is not None else float(prof[x, 0]) - 0.5
            h, m0, t, wmax = prof[x], 0.0, 0, 0.0
            up = np.diff(h) / 2.75
            # the brow: the last metre of steep ground, one short ledge allowed
            e, gap = 0, 0
            for a in range(len(up)):
                if up[a] > 0.85:
                    e, gap = a + 1, 0
                else:
                    gap += 1
                    if gap > (3 if a < 4 and base0 is not None else 2):
                        break
            brow = float(h[e])
            if brow - base < hmin or (brow - base) / max(mm[e], 2.75) < 1.05 or float(s.at(s.cov, J[x], I[x])) > base + 0.55 * (brow - base):
                x += 5; continue
            o, x0 = (ox[x], oz[x]), x
            reach_ = rng.uniform(22, 33)
            while t < 5 and brow - base > (hmin if t == 0 else 11):
                # as high as the face goes before it has leaned back by some 22 to 33 m
                inside = np.nonzero((mm >= m0) & (mm <= m0 + reach_) & (mm <= mm[e] + 0.1))[0]
                if not len(inside):
                    break
                ht = min(float(h[inside].max()), brow) - base
                full = base + ht > brow - 4
                if ht < 9:
                    break
                sea_ = why == "sea_wall"
                pool = WALLS + CRAGS[:3] if sea_ else (CRAGS[:3] if ht < 27 else WALLS + CRAGS[:2])       # up on the hill: ragged outcrops; whole walls only where the face is tall
                if t == 0 and convex[x] > 1.75:
                    pool = ["cliff_nose_a"] + WALLS[2:4]
                elif s.falls(J[x], I[x], 16):                                             # the stream has cut its gully
                    pool = BAY + BAY + WALLS[2:5]
                elif t == 0 and convex[x] > 1.0:
                    pool = ["cliff_corner_a"] + WALLS
                elif convex[x] < -1.0 and t == 0:
                    pool = BAY + WALLS
                best = None
                for p in pool:
                    sc = (ht + (2.5 if full else 1.0)) / D[p]["top"]
                    c = abs(np.log(np.clip(sc, .01, 99) / np.clip(sc, .66, 1.55))) * 9 + 0.5 * abs(np.log(sc)) + (3.0 if p in recent[-4:] else 0) + 0.5 * rng.random() + (0.35 if p.startswith("col") else 0) + (0.8 if p in CRAGS and ht > 17 and sea_ else 0) - (1.2 if p in TURN + BAY else 0)
                    if best is None or c < best[0]:
                        best = (c, p, float(np.clip(sc, .66, 1.55)))
                _, p, sc = best
                sc *= rng.uniform(0.97, 1.05)
                w, top = D[p]["w"] * sc, D[p]["top"] * sc
                aim = base + ht + (rng.uniform(-0.6, 0.9) if full else rng.uniform(-1, 3))                 # its top meets the brow, or a ledge
                if not sea_:
                    aim -= rng.uniform(0.5, 2.5)                                                           # turf hangs over the lip, no square cap stands proud
                sink = max(top + base - aim, 1.0)
                ok, down_ = s.clear(J[x] - oz[x] * m0 / CELL, I[x] - ox[x] * m0 / CELL, o, w * .8, aim)
                if not ok:
                    if t == 0 and w > 25 and p not in CRAGS and ht < 26:
                        p = "crag_b"; sc = float(np.clip(ht / D[p]["top"], .6, 1.35)); w, top = D[p]["w"] * sc, D[p]["top"] * sc; sink = max(top - ht, .5)
                        ok, down_ = s.clear(J[x], I[x], o, w * .8, aim)
                    if not ok:
                        break
                sink += min(down_, 3)
                push = rng.uniform(-1.0, 6.5) - (1.0 if t else 0) if sea_ else rng.uniform(-3.0, 1.6)                                             # some stand forward, some back
                if s.falls(J[x], I[x], w / 2 + 5):                                                       # room for the water: the rock stands back, its lip below the stream's
                    push = rng.uniform(-6.5, -3.5); sink += 2.5
                yo = rng.normal(0, 0.13 if sea_ else 0.17)
                oo = (o[0] * np.cos(yo) - o[1] * np.sin(yo), o[1] * np.cos(yo) + o[0] * np.sin(yo))
                jj, ii = J[x] - oz[x] * (m0 - push) / CELL, I[x] - ox[x] * (m0 - push) / CELL
                s.put(p, jj, ii, base, oo, sc, sink, why if t == 0 else why + "_tier", mirror=p not in TURN and rng.random() < 0.5)
                made += 1
                s.mark(jj, ii, oo, w * .92, 22, base + top - sink)
                recent.append(p)
                if t == 0:
                    wmax = w
                    s.foot(jj, ii, base, o, w, why, ht)
                else:
                    wmax = min(wmax, w)
                nb = base + (top - sink) * 0.90
                a = np.nonzero((mm >= m0) & (h >= nb))[0]
                if not len(a) or full:
                    break
                step_ = int(rng.choice((-1, 1)) * w * rng.uniform(0.24, 0.42) / 3)                          # the tiers break joint, like masonry: no seam runs up the whole face
                x2 = x0 + step_ if 0 <= x0 + step_ < n else x0 - step_
                if 0 <= x2 < n:
                    h2 = prof[x2]; a2 = np.nonzero(h2 >= nb)[0]
                    if len(a2) and h2.max() >= brow - 9 and mm[a2[0]] < mm[a[0]] + 14:
                        x, h, o = x2, h2, (ox[x2], oz[x2]); a = a2
                        e2 = int(np.argmax(h2 >= min(brow, float(h2.max())) - 0.3)); e = max(e2, int(a[0])); brow = float(h2[e])
                m0, base, t = max(m0 + rng.uniform(1.5, 5.0), mm[a[0]] + rng.uniform(-1.5, 2.0)), nb, t + 1
            x = x0
            if wmax == 0:
                x += 5; continue
            x += max(3, int(wmax * rng.uniform(0.58, 0.70) / 3))
        return made

    def foot(s, j, i, base, o, w, why, ht):
        rng = s.rng
        if why == "sea_wall":
            if rng.random() < 0.34:
                p = "shore_platform_" + "ab"[rng.integers(2)]
                s.put(p, j + o[1] * 9 / CELL, i + o[0] * 9 / CELL, 0.0, o, rng.uniform(0.8, 1.2), rng.uniform(0.2, 1.4), "foot", mirror=rng.random() < .5)
            elif rng.random() < 0.30:
                p = "talus_fan_" + "abc"[rng.integers(3)]
                s.put(p, j + o[1] * 5 / CELL, i + o[0] * 5 / CELL, -1.0, o, rng.uniform(0.7, 1.1), 0.5, "talus", mirror=rng.random() < .5)
            for _ in range(rng.integers(2, 9)):
                a, r = rng.uniform(-w / 2, w / 2), 4 + rng.gamma(1.5, 4.5)
                b = rng.uniform(0, 6.28)
                s.put("boulder_sea_" + "abc"[min(2, int(rng.random() ** .6 * 3))] if rng.random() < .55 else "boulder_angular_" + "bcd"[rng.integers(3)], j + (o[1] * r + o[0] * a) / CELL, i + (o[0] * r - o[1] * a) / CELL, 0.0, (np.cos(b), np.sin(b)), rng.uniform(0.8, 1.9), rng.uniform(0.2, 0.9), "foot")
        else:
            j2, i2 = j + o[1] * 4 / CELL, i + o[0] * 4 / CELL
            g = float(s.at(s.H, j2, i2)); f = float(s.at(s.H, j2 + o[1] * 13 / CELL, i2 + o[0] * 13 / CELL))
            if rng.random() < 0.55 and g - f < 13 and not s.core[int(np.clip(j2, 0, s.H.shape[0] - 1)), int(np.clip(i2, 0, s.H.shape[1] - 1))]:
                p = "talus_fan_" + "abc"[rng.integers(3)]
                s.put(p, j2, i2, f + 0.3, o, rng.uniform(0.6, 1.0) * min(1, ht / 22), 0.4, "talus", mirror=rng.random() < .5)

    def bands(s):
        """crags along the lip of each flow"""
        F = s.H + s.tilt
        made = 0
        rng = s.rng
        lo, hi = float(F[~s.sea].min()), float(F[~s.sea].max())
        F = np.where(s.sea, -999, F).astype(np.float32)
        for a, T, share, strong in s.pile.flows:
            L = a + share * T - 0.6
            if not lo < L < hi:
                continue
            for q in s.lines(F, L):
                seg = np.hypot(*np.diff(q, axis=0).T) * CELL
                d = np.concatenate([[0], np.cumsum(seg)])
                if d[-1] < 25:
                    continue
                n = int(d[-1] / 3) + 2
                x = np.linspace(0, d[-1], n)
                J, I = np.interp(x, d, q[:, 0]), np.interp(x, d, q[:, 1])
                ox, oz = -s.at(s.gx, J, I), -s.at(s.gz, J, I)
                m = np.maximum(np.hypot(ox, oz), 1e-3)
                ox, oz = ndimage.gaussian_filter1d(ox / m, 2.5), ndimage.gaussian_filter1d(oz / m, 2.5); m = np.maximum(np.hypot(ox, oz), 1e-3); ox, oz = ox / m, oz / m
                top = s.at(s.H, J - oz * 1.5 / CELL, I - ox * 1.5 / CELL)
                low = np.min([s.at(s.H, J + oz * r / CELL, I + ox * r / CELL) for r in (5, 8, 11)], 0)
                drop = np.minimum(top - low, share * T * 1.15 + 1.5)
                drop = ndimage.gaussian_filter1d(drop, 1.5)
                cov = s.at(s.cov, J, I)
                y, last = 0, None
                run = []
                while y < n:
                    if drop[y] < 6.5 or cov[y] > top[y] - 3 or top[y] < 4:
                        if run and (len(run) > 1 or run[0][-1] > 8):
                            for r in run: s.crag(*r[:-1]); made += 1
                        run = []; y += 3; continue
                    dr = float(drop[y])
                    ps = [(abs(np.log(np.clip(dr * 1.05 / D[p]["top"], .01, 9) / np.clip(dr * 1.05 / D[p]["top"], .42, 1.25))) * 6 + abs(np.log(dr * 1.1 / D[p]["top"])) * .6 + .45 * rng.random() + (.5 if p == last else 0), p) for p in CRAGS]
                    p = min(ps)[1]
                    sc = float(np.clip(dr * rng.uniform(1.0, 1.2) / D[p]["top"], .42, 1.25))
                    w = D[p]["w"] * sc
                    k = max(1, int(w * .4 / 3))
                    if y + k < n and drop[min(n - 1, y + k)] < 2.2:
                        sc *= .7; w *= .7
                    run.append((p, J[y], I[y], float(top[y]), (float(ox[y]), float(oz[y])), sc, dr))
                    last = p
                    y += max(2, int(w * rng.uniform(.62, .85) / 3))
                if run and (len(run) > 1 or run[0][-1] > 8):
                    for r in run: s.crag(*r[:-1]); made += 1
        return made

    def crag(s, p, j, i, top, o, sc):
        rng = s.rng
        h = D[p]["top"] * sc
        ok, dn = s.clear(j, i, o, D[p]["w"] * sc, top)
        if not ok:
            return
        if s.falls(j, i, D[p]["w"] * sc / 2 + 3):
            return
        push = rng.uniform(0.4, 2.4)
        yo = rng.normal(0, 0.10); oo = (o[0] * np.cos(yo) - o[1] * np.sin(yo), o[1] * np.cos(yo) + o[0] * np.sin(yo))
        jj, ii = j + oo[1] * push / CELL, i + oo[0] * push / CELL
        s.put(p, jj, ii, top + rng.uniform(-.5, .5) - h, oo, sc, min(dn, 2) + 0.1, "band", mirror=rng.random() < .5)
        s.mark(jj, ii, oo, D[p]["w"] * sc * .95, 9, top)

    def litter(s, budget):
        """blocks below the faces, and the boulders of the rocky shores"""
        rng, H = s.rng, s.H
        sl = np.hypot(*np.gradient(H, CELL))
        face = (sl > 1.2) & ~s.sea
        under = G(face.astype(np.float32), 7) * (1 - G(face.astype(np.float32), 1.5))
        pr = under * (sl > .12) * (sl < .95) * (H > 3) * ~s.core
        J, I = np.nonzero(pr > .03)
        if len(J):
            w = pr[J, I].astype(float); w /= w.sum()
            for k in rng.choice(len(J), min(int(budget), len(J)), p=w, replace=False):
                t = rng.random(); a = rng.uniform(0, 6.28)
                p = "boulder_angular_" + ("b" if t < .45 else "c" if t < .8 else "d") if rng.random() < .75 else "boulder_split_" + "abc"[rng.integers(3)]
                s.put(p, J[k] + rng.uniform(-.5, .5), I[k] + rng.uniform(-.5, .5), H[J[k], I[k]], (np.cos(a), np.sin(a)), rng.uniform(.6, 1.35), .35, "fallen")
        near = ndimage.distance_transform_edt(s.sea) * CELL
        out = ndimage.distance_transform_edt(~s.sea) * CELL
        shore = ((near < 14) & ~s.sea | (out < 7) & s.sea) & (s.cov < 2) & ~s.core & s.mine
        J, I = np.nonzero(shore)
        if len(J):
            from splat import noise
            X, Z = (I + s.i0) * CELL - S / 2, (J + s.j0) * CELL - S / 2
            w = np.clip(noise(X.astype(np.float32), Z.astype(np.float32), 120, 31, 3) + .35, .02, 2.2) ** 2 * (0.25 + np.minimum(sl[J, I], .8))
            for k in rng.choice(len(J), min(int(budget * .9), len(J)), p=w / w.sum(), replace=False):
                a = rng.uniform(0, 6.28)
                p = "boulder_sea_" + "abc"[min(2, int(rng.random() ** .7 * 3))]
                s.put(p, J[k] + rng.uniform(-.5, .5), I[k] + rng.uniform(-.5, .5), max(H[J[k], I[k]], -1.2), (np.cos(a), np.sin(a)), rng.uniform(.7, 1.7), .3, "shore")


def run(t, H):
    s = Tile(t, H)
    land = ~s.sea
    f = G(land.astype(np.float32), 1.1)
    nw = sum(s.walls(q, 0.0, "sea_wall", 12.0) for q in s.lines(f, 0.5))
    F = np.where(s.sea, -999, s.H + s.tilt).astype(np.float32)
    lo, hi = float(F[land].min()), float(F[land].max())
    ni = 0
    for a, T, share, strong in s.pile.flows:
        if lo < a + .5 < hi:
            for q in s.lines(F, a + .5):
                ni += s.walls(q, None, "wall", 23.0)
    nb = s.bands()
    s.litter(t["area"] * 95)
    sl = np.hypot(*np.gradient(s.H, CELL))
    coast = ndimage.distance_transform_edt(land) * CELL < 500
    st = (sl > 1.43) & land & coast & (s.H > 3)
    cv = ndimage.maximum_filter(s.cov, 3) > s.H - 3.5
    return s.n, s.out, (nw, ni, nb, int(st.sum()), int((st & cv).sum()))


def _job(a):
    return run(*a) if a[1] is not None else None


def main():
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    old = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16"))
    H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16"))
    T, big = isles.tiles(old)
    out, st, cv = [], 0, 0
    for t in T:
        n = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        if (names and n not in names) or not os.path.exists(os.path.join(C.CACHE, f"tile_{n}.npz")):
            continue
        h = H if not names else H.copy()
        if names:
            a, b, c, d = t["box"]; h[a:b, c:d] = np.load(os.path.join(C.CACHE, f"tile_{n}.npz"))["h"]
        nm, p, (nw, ni, nb, a_, b_) = run(t, h)
        out += p; st += a_; cv += b_
        print(f"{nm:26s} sea walls {nw:5d}  inland {ni:5d}  bands {nb:5d}  of the ground over 55 degrees near the coast {100 * b_ / max(a_, 1):.0f}% is behind a piece", flush=True)
    print(f"all: {100 * cv / max(st, 1):.1f}% covered")
    W = json.load(open(os.path.join(C.OUT, "World.json")))
    for q in W["cliffs"].get("stacks", []):
        tall = float(q.get("top", 60)); k = min(STACKS, key=lambda v: abs(np.log(D[v]["top"] / tall)))
        out.append(dict(piece=k, x=q["x"], z=q["z"], base=0.0, yaw=0.0, scale=round(tall / D[k]["top"], 3), sink=0.0, set="named_stack"))
    doc = dict(version=2, generator="Tools/Photoreal/terrain/placements.py",
               note="Metres, web axes: x east, z south (= UE Y), base = height of the piece's own z = 0 before `sink` is taken off. yaw is UE yaw (degrees, x towards y) for a mesh imported so that its face looks along local +Y "
                    "(Blender -y, glTF +z). The world direction of the face is (-sin yaw, cos yaw) in (x, z). mirror = 1: scale x by -1 as well. Pieces: Data/Photoreal/Cliffs.", counts={}, covered_share_of_steep_coast=round(cv / max(st, 1), 3), placements=out)
    for p in out:
        doc["counts"][p["piece"]] = doc["counts"].get(p["piece"], 0) + 1
    o = os.path.join(C.OUT, "cliff_placements.json") if not names else os.path.join(C.CACHE, "place_test.json")
    json.dump(doc, open(o + ".tmp", "w"), separators=(",", ":")); os.replace(o + ".tmp", o)
    print(len(out), "pieces", doc["counts"])
    stones(H if not names else h, out, o)


def stones(H, out, o):
    """field stones, 0.4 to 3 m, in drifts below the bands and faces, thinning out downhill"""
    from splat import noise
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

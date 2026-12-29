"""The land: a real survey (ArcticDEM relief laid on each island by fit.py / build.compose) that water, ice and sea finish for THIS coastline.

1  base      the survey's own ground stays, benches, corries and all; its blank patches (survey sea) get knolled moor
2  valleys   every fjord goes on inland as a U-valley, flat floor climbing in steps to a headwall; the big streams lie in troughs of their own
3  sides     no slope beside a carved floor or the shore steeper than its flows can stand: |grad G| = 1 in "run" space, G(z) = integral dz / slope(z);
             on the open coast the same pile stands as walls
4  rills     streams from the first hectares down, cut as V-gullies that join; the lava pile steps up the slopes as hamrar
5  places    what the protected places still miss is one smooth sheet through all of them, in five sizes from 800 m down to 45 m, laid on before the
             rills are cut, so nothing stands on a cone and nothing lies in a ring
All islands: python3 evolve.py            some: python3 evolve.py isle_vardey ...      -> _cache/terrain/tile_<name>.npz"""
import json
import os
import sys
import time

import numpy as np
from scipy import ndimage

import build as B0
import common as C
import constraints
import fit as fitmod
import land as LD

CELL, sm, G = C.CELL, C.smooth, ndimage.gaussian_filter
fbm, sdf = B0.fbm, B0.sdf
BIG = 1e9


class Pile:
    """lava flows: a hard foot that stands as a cliff, a rubbly top that lies back as a tread. All tables per metre of z + tilt."""
    Z0, N = -900, 2700

    def __init__(s, seed, sh=None):
        r = np.random.default_rng(seed)
        z, K, S, plain = np.arange(s.N) + s.Z0 + 0.5, np.ones(s.N), np.ones(s.N), np.ones(s.N)
        a = float(s.Z0)
        s.flows = []                                                               # (foot, thickness, share that is cliff, strength)
        while a < s.Z0 + s.N:
            T = r.uniform(15, 40)
            share = r.uniform(0.24, 0.50)
            strong = r.random()
            m = (z >= a) & (z < a + T)
            f = (z - a) / T
            cliff = 1.3 + 3.4 * strong
            tread = r.uniform(0.44, 0.62)
            S[m] = np.where(f[m] < share, cliff, tread)
            K[m] = np.where(f[m] < share, 0.75 - 0.2 * strong, 1.2)
            run = share * T / cliff + (1 - share) * T / tread
            plain[m] = T / run
            s.flows.append((a, T, share, strong))
            a += T
        s.K = K.astype(np.float32)
        s.g = np.concatenate([[0], np.cumsum(1 / S)])                     # run (m) up to each metre
        s.p = np.concatenate([[0], np.cumsum(1 / plain)])                 # the same without steps
        s.zz = np.arange(s.N + 1) + s.Z0
        if sh is None:
            return
        az, dip = r.uniform(0, 2 * np.pi), np.tan(np.radians(r.uniform(1.0, 2.6)))
        y, x = np.meshgrid(np.arange(sh[0]) * CELL, np.arange(sh[1]) * CELL, indexing="ij")
        s.tilt = (((x - x.mean()) * np.cos(az) + (y - y.mean()) * np.sin(az)) * dip + fbm(sh, 1600, seed + 5, 2) * 8).astype(np.float32)

    def run(s, h, tilt):
        return np.interp((h + tilt).ravel(), s.zz, s.p).reshape(h.shape).astype(np.float32)

    def height(s, g, tilt, step):
        """step: 0 smooth .. 1 fully stepped"""
        a = np.interp(g.ravel(), s.p, s.zz).reshape(g.shape)
        b = np.interp(g.ravel(), s.g, s.zz).reshape(g.shape)
        return (a + (b - a) * step - tilt).astype(np.float32)


def down(a, k, how="mean"):
    n = (a.shape[0] // k * k, a.shape[1] // k * k)
    q = a[:n[0], :n[1]].reshape(n[0] // k, k, n[1] // k, k)
    return getattr(q, how)((1, 3))


def upto(a, k, sh, order=1):
    y = np.clip((np.arange(sh[0]) - (k - 1) / 2) / k, 0, a.shape[0] - 1)
    x = np.clip((np.arange(sh[1]) - (k - 1) / 2) / k, 0, a.shape[1] - 1)
    return ndimage.map_coordinates(a, np.meshgrid(y, x, indexing="ij"), order=order, mode="nearest").astype(np.float32)


def route(h, sea, seed, amp):
    rng = np.random.default_rng(seed)
    return LD.drainage(np.where(sea, h, h + rng.standard_normal(h.shape).astype(np.float32) * amp), sea)


def slopes(h, src, sea, pile, tilt, m, step, cell):
    """hillsides cut back to what they can stand: h, or lower, rising from the sources at the slope of the pile"""
    g0 = pile.run(np.where(sea, 0, h), tilt)
    S = np.where(src | sea, g0, BIG).astype(np.float32)
    g = LD.eikonal(S, m, sea, cell)
    u = pile.height(np.minimum(g, 5e3), tilt, step)
    return np.where(sea | src, h, np.minimum(h, u)).astype(np.float32)


def trough(h, acc, sea, cell, lo_ha, wide, tarn=0.0, deep=10.0):
    """ice: every trunk stream lies in a flat floor whose width grows with its catchment"""
    ha = acc * cell * cell / 1e4
    trunk = (ha > lo_ha) & ~sea
    if not trunk.any():
        return h, np.zeros(h.shape, bool)
    d, idx = ndimage.distance_transform_edt(~trunk, return_indices=True)
    d = d * cell
    bed = np.where(trunk, h, 0)
    w1 = G(trunk.astype(np.float32), 90 / cell)
    bed = np.where(trunk, G(bed, 90 / cell) / np.maximum(w1, 1e-4), 0)       # even out the long profile
    bed = np.minimum(bed, np.where(trunk, h + 4, 0))
    b, a = bed[idx[0], idx[1]], ha[idx[0], idx[1]]
    wd = np.clip(wide * (a / 100.0) ** 0.42, 25, 260)
    b, wd = G(b, 40 / cell), G(wd, 40 / cell) * np.clip(1 + 0.45 * fbm_on(h.shape, 330, 9, 3, cell), 0.35, 1.9)
    q = b + 1.5 + deep * (d / wd) ** 2.4 - tarn * (1 - sm(0.45, 0.95, d / wd))
    out = np.where((d < 1.5 * wd) & ~sea, np.minimum(h, q), h)
    return out.astype(np.float32), (d < 0.9 * wd) & ~sea


def fjords(sea, base, pins, seed, cell):
    """where an inlet ends the ice came down: a line inland from every fjord head.  -> [(rows, cols, bed)] on this grid"""
    rng = np.random.default_rng(seed)
    land = ~sea
    off = ndimage.distance_transform_edt(sea) * cell
    S = np.where(sea & (off > 330), 0, BIG).astype(np.float32)
    S[0, :] = S[-1, :] = S[:, 0] = S[:, -1] = np.where(True, 0, 0)
    geo = LD.eikonal(S, np.ones(sea.shape, np.float32), land, cell)
    geo = np.where(sea & (geo < 1e8), geo, -1)
    top = ndimage.maximum_filter(geo, int(700 / cell) | 1)
    J, I = np.nonzero((geo == top) & (geo > 380) & (geo < 6000))
    ind = ndimage.distance_transform_edt(land) * cell
    B = G(base, 60 / cell)
    fear = np.zeros(sea.shape, np.float32)                                          # high places stand here: the ice went round them
    for y, c, r, v, k in pins:
        a, b = int(y * CELL / cell), int(c * CELL / cell)
        if 0 <= a < sea.shape[0] and 0 <= b < sea.shape[1]:
            fear[a, b] = max(fear[a, b], min(v, 160))
    fear = ndimage.maximum_filter(fear, int(160 / cell) | 1)
    fear = G(fear, 60 / cell)
    high = np.array([(y * CELL / cell, c * CELL / cell, v) for y, c, r, v, k in pins if v > 90 and k not in SOFT]).reshape(-1, 3)
    out = []
    for y, x in zip(J, I):
        g0 = geo[y, x]
        yy, xx = np.nonzero((geo > g0 - 520) & (geo < g0 - 260) & (np.hypot(*np.ogrid[-y:sea.shape[0] - y, -x:sea.shape[1] - x]) * cell < 640))
        if len(yy) < 3:
            continue
        ax = np.array([y - yy.mean(), x - xx.mean()]); ax /= max(np.hypot(*ax), 1e-6)
        th = np.arctan2(ax[1], ax[0])
        p, q, path, best = float(y), float(x), [(float(y), float(x))], 0.0
        L = rng.uniform(900, 2300)
        while len(path) * cell < L:
            c_ = []
            for da in np.radians(np.arange(-36, 37, 9)):
                a = th + da
                a1, b1 = p + np.cos(a) * 3, q + np.sin(a) * 3
                j, i = int(round(a1)), int(round(b1))
                if not (2 < j < sea.shape[0] - 3 and 2 < i < sea.shape[1] - 3) or (sea[j, i] and len(path) > 4):
                    continue
                back = np.arctan2(np.sin(a - np.arctan2(ax[1], ax[0])), np.cos(a - np.arctan2(ax[1], ax[0])))
                c_.append((B[j, i] + 0.9 * fear[j, i] + 30 * abs(da) + 22 * abs(back) - 0.05 * min(ind[j, i], 900) + rng.normal(0, 3), a))
            if not c_:
                break
            th = min(c_)[1]
            p, q = p + np.cos(th), q + np.sin(th)
            path.append((p, q))
            here = ind[int(round(p)), int(round(q))]
            best = max(best, here)
            if len(path) * cell > 350 and here < 0.62 * best:                        # over the watershed and down to the next shore: far enough
                break
        path = np.array(path)
        if len(high):                                                                # a place far above the floor: the headwall stands before it
            far = np.hypot(path[:, None, 0] - high[None, :, 0], path[:, None, 1] - high[None, :, 1]) * cell
            hit = (far < 70 + 0.55 * np.maximum(high[None, :, 2] - 90, 0)) & (high[None, :, 2] > 90 + 0.05 * cell * np.arange(len(path))[:, None])
            hit = np.nonzero(hit.any(1))[0]
            if len(hit):
                path = path[:max(hit[0], 1)]
        if len(path) * cell < 260:
            continue
        path = np.column_stack([ndimage.gaussian_filter1d(path[:, k], 2.5, mode="nearest") for k in (0, 1)])
        s = np.arange(len(path)) * cell
        n = s[-1]
        bed = 1.0 + 0.018 * s
        for f in np.sort(rng.uniform(0.28, 0.92, 3)):                               # valley steps, where a tributary glacier joined
            bed += rng.uniform(9, 26) * sm(0, 70, s - f * n)
        out.append((path[:, 0], path[:, 1], bed))
    return out


def valleys(h, sea, lines, cell, seed):
    """lower h to flat-floored troughs along the lines.  -> h, floor mask"""
    if not lines:
        return h, np.zeros(h.shape, bool)
    ln, bd, wd = np.zeros(h.shape, bool), np.zeros(h.shape, np.float32), np.zeros(h.shape, np.float32)
    for y, x, b in lines:
        t = np.linspace(0, len(y) - 1, len(y) * 3)
        j, i = np.round(np.interp(t, np.arange(len(y)), y)).astype(int), np.round(np.interp(t, np.arange(len(y)), x)).astype(int)
        ln[j, i] = True; bd[j, i] = np.interp(t, np.arange(len(y)), b); wd[j, i] = np.interp(t, [0, t[-1] * .75, t[-1]], [170, 120, 70])
    d, ix = ndimage.distance_transform_edt(~ln, return_indices=True)
    d = d * cell
    b, w = G(bd[ix[0], ix[1]], 50 / cell), G(wd[ix[0], ix[1]], 60 / cell)
    w = w * np.clip(1 + 0.3 * fbm_on(h.shape, 420, seed, 2, cell), 0.55, 1.6)
    q = b + 6.0 * (d / w) ** 2.6
    m = (d < 1.35 * w) & ~sea
    return np.where(m, np.minimum(h, q), h).astype(np.float32), (d < 0.9 * w) & ~sea & (h > q - 1)


def fbm_on(sh, wl, seed, oct, cell):
    return fbm(sh, wl * CELL / cell, seed, oct)


def groove(h0, h1, cell, slope=0.62, lim=26.0):
    """a stream bed is one cell wide in the solver: give it the V sides a gully has, never a slot"""
    cut = np.clip(h0 - h1, 0, lim)
    c = cut.copy()
    x = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
    for q in range(14):
        n = np.maximum(c, ndimage.maximum_filter(c, footprint=x if q % 3 else np.ones((3, 3), bool)) - slope * cell * (1 if q % 3 else 1.2) * (1 + 0.04 * q))
        if np.abs(n - c).max() < 0.02:
            break
        c = n
    return (h0 - np.maximum(G(c, 1.0), 0.8 * G(c, 0.6)) * 1.12).astype(np.float32)


def pins_of(t, P, old):
    """the protected places on this tile: (row, col, radius in m, height, kind)"""
    j0, _, i0, _ = t["box"]
    out = []
    for x, z, r, b, k in P:
        y, c = C.ij(x, z); y -= j0; c -= i0
        if 2 < y < old.shape[0] - 3 and 2 < c < old.shape[1] - 3:
            out.append((y, c, r, float(ndimage.map_coordinates(old, [[y], [c]], order=1)[0]), k))
    return out


SOFT = ("path",)                                                               # links between nodes: the ground may choose its own way
SPOT = dict(perch=5, viewpoint=8, landmark=9, picture_stone=7, cairn=9, boat=7, beacon=11)       # what stands there needs this much ground on a steep place (m)


def foot(k, r, steep):
    if k in ("road", "river", "camp", "spot", "site:lundr"):                       # the hunt at Lundr: untouched, however steep
        return r
    if k in SPOT and (steep or k in ("perch", "boat")):
        return SPOT[k]
    return min(r, 8.0) if steep and r < 17 else r


def sheet(h, old, pins, sea, L, step, steep=None):
    """one smooth surface through what every place still misses (old - h), relaxing over about L metres"""
    sh, bins = h.shape, {}
    for y, c, r, v, k in pins:
        if v <= 0.3:
            continue
        pts = [(y, c)]
        if foot(k, r, True) > 20:
            pts += [(y + a * r * .7 / CELL, c + b * r * .7 / CELL) for a, b in ((-1, -1), (-1, 1), (1, -1), (1, 1), (0, 1.3), (1.3, 0), (0, -1.3), (-1.3, 0))]
        for a, b in pts:
            a, b = int(np.clip(round(a), 1, sh[0] - 2)), int(np.clip(round(b), 1, sh[1] - 2))
            if old[a, b] > 0.3 and not sea[a, b]:
                m = max(2, step // 2)
                bins.setdefault((a // m, b // m), []).append((a, b, 0.10 if k in SOFT else 1.0))
    if not bins:
        return np.zeros(sh, np.float32)
    y, x, res, w = [], [], [], []
    for vs in bins.values():
        v = np.array([q for q in vs if q[2] == 1.0] or vs)
        a, b = v[:, 0].astype(int), v[:, 1].astype(int)
        y.append(a.mean()); x.append(b.mean()); res.append((old[a, b] - h[a, b]).mean()); w.append(v[0, 2])
    return B0.membrane(sh, step, y, x, np.array(res), np.array(w) * (8.0 if step > 4 else 40.0), L, tension=10.0).astype(np.float32)


def bumps(h, old, pins, sea, sizes):
    """what is left at each place, taken up by soft rises and hollows: the widest first, so a lone spot sits on a knoll and never on a cone"""
    sh = h.shape
    y, x, w = [], [], []
    for r_, c, r, v, k in pins:
        if v <= 0.3:
            continue
        pts = [(0, 0)] if foot(k, r, True) <= 14 else [(a * q, b * q) for q in (0, .5, 1) for a, b in ((-1, 0), (1, 0), (0, 1), (0, -1), (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7))]
        for a, b in pts:
            j, i = int(round(r_ + a * r / CELL)), int(round(c + b * r / CELL))
            if 1 <= j < sh[0] - 1 and 1 <= i < sh[1] - 1 and not sea[j, i] and old[j, i] > 0.3:
                y.append(j); x.append(i); w.append(0.12 if k in SOFT else 1.0)
    if not y:
        return h
    W = np.zeros(sh, np.float32); np.maximum.at(W, (np.array(y), np.array(x)), np.array(w, np.float32))
    j, i = np.nonzero(W)
    box = [slice(max(0, q.min() - int(4 * sizes[0])), q.max() + int(4 * sizes[0])) for q in (j, i)]
    h = h.copy(); q = h[box[0], box[1]]; W, o, s_ = W[box[0], box[1]], old[box[0], box[1]], sea[box[0], box[1]]
    for sg in sizes:
        g = G(W, sg); k = 1 - np.exp(-1.7 * g * 2 * np.pi * sg * sg)
        for _ in range(2):
            q = np.where(s_, q, q + G((o - q) * W, sg) / np.maximum(g, 1e-7) * k)
    h[box[0], box[1]] = np.maximum(q, np.where(s_, q, 0.4))
    return h.astype(np.float32)


def reach(old, pins, sea):
    """the height of the places round about, carried outwards nearest first, and the distance to the nearest"""
    W = np.zeros(old.shape, np.float32)
    for y, c, r, v, k in pins:
        a, b = int(np.clip(round(y), 0, W.shape[0] - 1)), int(np.clip(round(c), 0, W.shape[1] - 1))
        if v > 0.3 and old[a, b] > 0.3 and not sea[a, b]:
            W[a, b] = 0.12 if k in SOFT else 1.0
    if not W.any():
        return None
    V, got = np.zeros(old.shape, np.float32), np.zeros(old.shape, np.float32)
    for sg in (2, 5, 12, 30, 75, 200):
        w = G(W, sg); k = np.clip(w * 2 * np.pi * sg * sg / 0.8, 0, 1) * (1 - got)
        V += G(old * W, sg) / np.maximum(w, 1e-9) * k; got += k
    return np.where(got > 1e-3, V / np.maximum(got, 1e-3), old).astype(np.float32), (ndimage.distance_transform_edt(W == 0) * CELL).astype(np.float32)


def tame(a, b, R):
    """a = the ground before it was drawn to the places, b = after: nothing is lifted above them, nothing sunk below them, by more than the lie of the land"""
    if R is None:
        return b
    V, d = R
    m = G(a, 5)                                                                 # judged on the broad shape: the ground's own ribs and hollows ride on untouched
    add = (b - a).astype(np.float32); w = np.maximum(np.abs(G(add, 2)), 1e-3)
    f = np.where(add > 0, (V + 6 + 0.16 * d - m) / w, (m - V + 6 + 0.16 * d) / w)
    f = np.maximum(G(np.clip(f, 0, 1), 3), 1 - sm(8, 34, d))                       # at the place itself the ground always comes to it
    return (a + add * f).astype(np.float32)


def exact(h, old, pins, sea, jag, org=(0, 0)):
    """the last metres: today's ground inside every footprint; the difference (small by now) fades out over a distance that suits its size"""
    sh = h.shape
    core = np.zeros(sh, np.float32)
    so = np.hypot(*np.gradient(old, CELL))
    for y, c, r, v, k in pins:
        if k in SOFT:
            continue
        a, b = int(round(y)), int(round(c))
        bx = constraints.BOX.get((round((c + org[1]) * CELL - C.S / 2, 2), round((y + org[0]) * CELL - C.S / 2, 2))) if k == "plot" else None
        if bx:                                                                  # the house stands on its own box, not on a disc of the old rubble round it
            q = int((bx[4] + bx[5]) / CELL) + 3
            yy, xx = np.mgrid[max(0, a - q):min(sh[0], a + q + 1), max(0, b - q):min(sh[1], b + q + 1)]
            dx, dz = (xx + org[1]) * CELL - C.S / 2 - bx[0], (yy + org[0]) * CELL - C.S / 2 - bx[1]
            m = (np.abs(dx * bx[2] + dz * bx[3]) <= bx[4] + 0.85 * CELL) & (np.abs(-dx * bx[3] + dz * bx[2]) <= bx[5] + 0.85 * CELL)
            core[yy[m], xx[m]] = 1
            continue
        R = foot(k, r, so[max(0, a - 1):a + 2, max(0, b - 1):b + 2].max() > 0.55) / CELL
        if R < 1.1:                                                             # the four corners of its own cell
            core[int(y):int(y) + 2, int(c):int(c) + 2] = 1
            continue
        R += 0.5
        a0, a1, b0, b1 = int(max(0, y - R)), int(min(sh[0], y + R + 2)), int(max(0, c - R)), int(min(sh[1], c + R + 2))
        yy, xx = np.ogrid[a0:a1, b0:b1]
        core[a0:a1, b0:b1] = np.maximum(core[a0:a1, b0:b1], np.hypot(yy - y, xx - c) <= R)
    core *= (old > 0.05) & ~sea
    if not core.any():
        return h, core
    wide = np.zeros(sh, bool)
    for y, c, r, v, k in pins:
        if r > 30 and k != "site:lundr" and k != "camp":
            a, b, q = int(round(y)), int(round(c)), int(r / CELL) + 2
            wide[max(0, a - q):a + q + 1, max(0, b - q):b + q + 1] = True
    for y, c, r, v, k in pins:
        if k == "site:lundr" or k in ("camp", "road", "river", "spot", "beacon"):
            a, b, q = int(round(y)), int(round(c)), int(r / CELL) + 3
            wide[max(0, a - q):a + q + 1, max(0, b - q):b + q + 1] = False
    old = np.where(wide, old + np.clip(G(old, 2.0) - old, -0.42, 0.42), old).astype(np.float32)
    off = ((old - h) * core).astype(np.float32)
    ext, got = np.zeros(sh, np.float32), np.zeros(sh, np.float32)                   # the difference carried outwards, near places first
    for sg in (1.2, 3, 8, 20):
        w = G(core, sg); a = G(off, sg) / np.maximum(w, 1e-6)
        k = np.clip(w * 2 * np.pi * sg * sg / 5.0, 0, 1) * (1 - got)
        ext += a * k; got += k
    d = ndimage.distance_transform_edt(core == 0) * CELL
    width = np.clip(10 + 3.4 * G(np.abs(ext), 2), 12, 130) * np.clip(1 + 0.3 * jag, 0.6, 1.5)
    out = h + ext * (1 - sm(0, 1, np.clip((d - CELL) / width, 0, 1))) * np.clip(got * 1.5, 0, 1)
    out = np.where(sea, h, np.maximum(out, 0.35))
    return np.where(core > 0, old, out).astype(np.float32), core


T0 = [0.0]


def lap(log, what, h=None):
    if os.environ.get("DUMP") and h is not None:
        np.save(os.path.join(os.environ["DUMP"], what + ".npy"), h)
    if os.environ.get("LAP"):
        log(f"    {what} {time.time() - T0[0]:.0f} s")
    T0[0] = time.time()


def evolve(t, comp, H8, big, P, land8, log=print):
    j0, j1, i0, i1 = t["box"]
    old = H8[j0:j1, i0:i1]
    sh, seed = old.shape, t["k"] * 101 + 7
    mine = big[j0:j1, i0:i1] == t["k"]
    land0 = (old > 0) & mine
    pins = pins_of(t, P, old)
    hard = [p for p in P if p[4] not in SOFT]
    keepw = B0.keep_mask(t, [(x, z, min(r, 14) if k in SPOT else r, b, k) for x, z, r, b, k in hard], sh, grow=22)
    # -- the shoreline: today's, its ruled teeth planed (never more than 28 m), true at the places
    s0 = sdf(land0)
    s1 = G(s0, 5.0) + fbm(sh, 80, seed + 1, 3) * 4.0
    sd = s0 + np.clip(s1 - s0, -26, 26) * (1 - keepw)
    sea = ~((sd > 0) & mine)
    ex = B0.exposure(t, land8, sh)
    wall = sm(0.16, 0.40, ex + 0.07 * fbm(sh, 700, seed + 2, 3))                 # 1 on the open coast
    inland = np.maximum(sd, 0)
    # -- 1 base: the survey, and moor where it has none
    c5 = np.maximum(comp, 0)
    rough = G(np.abs(c5 - G(c5, 2.5)), 14)
    blank = G((rough < 0.035).astype(np.float32), 16)
    blank = np.clip(sm(0.35, 0.8, blank) + sm(8, 2, G(c5, 4)), 0, 1)
    ridged = 1 - np.abs(fbm(sh, 1300, seed + 3, 5)) * 1.5
    moor = (14 + 34 * ridged * np.clip(1 + 0.6 * fbm(sh, 2200, seed + 33, 2), 0.2, 2)) * sm(0, 500, inland)
    lowland = np.minimum(5 + inland * 0.12, 45) * np.clip(1 + 0.45 * fbm(sh, 1400, seed + 4, 3), 0.35, 1.9)
    base = B0.softmax(c5, lowland, 10.0) + blank * moor
    # today's towns and roads in the survey are smoothed out by build.compose already
    R_ = reach(old, pins, sea)
    base = tame(base, base + sheet(base, old, pins, sea, 800.0, 12), R_)
    base = np.where(sea, 0, np.maximum(base, 1.0)).astype(np.float32)
    lim = 1.25 * float(np.percentile(old[~sea], 99.9)) + 80                               # the peaks keep about the height the game knows
    if base.max() > lim:
        a_ = 0.45 * lim
        base = np.where(base > a_, a_ + (base - a_) * (lim - a_) / (base.max() - a_), base).astype(np.float32)
    pile = Pile(t["k"] % 11 + 3, sh)
    hold = np.clip(1.10 - keepw, 0.08, 1)                                        # rock stands firmer under the places
    vary = np.clip(np.exp(0.30 * fbm(sh, 620, seed + 6, 3) + 0.42 * fbm(sh, 150, seed + 7, 4)), 0.40, 2.3)
    edge = 1 - sm(70, 230, inland + 55 * fbm(sh, 260, seed + 8, 3))
    near_wall = wall * edge
    geo = np.clip(1 - np.abs(fbm(sh, 170, seed + 9, 3)) * 2.6, 0, 1) ** 2             # joints the sea has opened
    # a place high above the water close by stands on its own headland
    req, head = np.zeros(sh, np.float32), np.zeros(sh, np.float32)
    for y, c, r, v, k in pins:
        a, b = int(round(y)), int(round(c))
        if v > 10 and 0 < sd[a, b] < 420:
            q = (v + 5) / max(sd[a, b] - 6 - r * 0.5, 5)
            if q > 0.6:
                R = int(240 / CELL); a0, a1, b0, b1 = max(0, a - R), min(sh[0], a + R + 1), max(0, b - R), min(sh[1], b + R + 1)
                yy, xx = np.ogrid[a0:a1, b0:b1]
                dd = np.hypot(yy - y, xx - c) * CELL
                np.maximum(req[a0:a1, b0:b1], min(q * 1.25, 12) * (1 - sm(70, 235, dd)), out=req[a0:a1, b0:b1])
                np.maximum(head[a0:a1, b0:b1], sm(0.8, 1.6, q) * (1 - sm(120, 238, dd)), out=head[a0:a1, b0:b1])
    near_wall = np.maximum(near_wall, G(head, 3) * edge)
    beach = sm(0.15, 0.95, fbm(sh, 760, seed + 16, 3) + 0.40 - 1.6 * wall)                  # bays and low shores: storm beach, old raised beach behind it
    strand = 1 - 0.90 * beach * (1 - sm(18, 80, inland + 18 * fbm(sh, 150, seed + 17, 2)))
    foot_ = 1 - 0.80 * near_wall * (inland < 8)                                      # the wave-cut foot the kit's walls stand on
    rise = np.maximum(np.maximum(1.12 * vary * (1 + near_wall * (4.6 - 3.0 * geo)) * strand, G(req, 3) / 0.75) * foot_, 0.06).astype(np.float32)
    lap(log, 'base', base)
    # -- 2 and 3 at 22 m: valleys of the ice, their sides, the first rivers
    k = 4
    c = CELL * k
    sk = down(sea.astype(np.float32), k) > 0.5
    D = lambda a: down(a.astype(np.float32), k)  # noqa: E731
    tk, mk, mv, wk, hk_, bl = D(pile.tilt), D(rise), D(np.clip(0.95 * vary, 0.45, 1.25)), D(near_wall), D(hold), D(blank)
    b0 = np.where(sk, 0, np.maximum(D(base), 0.6)).astype(np.float32)
    h = b0.copy()
    lines = fjords(sk, h, pins, seed + 50, c)
    h, floor = valleys(h, sk, lines, c, seed + 51)
    Kk = (hk_ * (1 - 0.8 * wk) * (1 + 1.6 * bl) * np.exp(0.5 * fbm_on(h.shape, 700, seed + 14, 3, c))).astype(np.float32)
    flat_k = np.ones(Pile.N, np.float32)
    Rk = None if R_ is None else (D(R_[0]), D(R_[1]))
    for it in range(12):
        _, rec, acc, topo = route(h, sk, seed + 100 + it, 1.0)
        a_ = h
        h = LD.spl_strata(h, rec, topo, sk, acc, Kk * 0.0045, tk, flat_k, Pile.Z0, 0.50, c, 1.0)
        if it % 3 == 2:
            h = groove(a_, h, c, 0.55)
        ha = acc * c * c / 1e4
        if it == 4:
            h, s2 = trough(h, acc, sk, c, 160.0, 48.0, 0.0, 7.0)
            floor |= s2
        src = ((ha > 200.0) & (wk < 0.4)) | floor
        h = slopes(h, np.zeros(sk.shape, bool), sk, pile, tk, mk * 1.45, 0.0, c)                     # the shore: loosely here, the true wall comes on the fine grid
        g_ = pile.run(np.where(sk, 0, h), tk)                                                     # beside the floors: braes, never a sea wall
        u_ = LD.eikonal(np.where(src & ~sk, g_, BIG).astype(np.float32), mv, sk, c)
        h = np.where(sk | src, h, np.minimum(h, pile.height(np.minimum(u_, 5e3), tk, 0.0))).astype(np.float32)
        if it in (4, 9):
            h = np.where(sk, 0, np.maximum(tame(h, h + D(sheet(upto(h, k, sh), old, pins, sea, 420.0, 12)), Rk), 0.5)).astype(np.float32)
    H1 = base + upto(np.where(wk > 0.3, h - b0, G(h - b0, 0.9)), k, sh, 3)
    lap(log, 'valleys', H1)                                                   # the survey's own small relief rides on
    cutd = np.clip((base - H1) / 12.0, 0, 1)
    knob = np.maximum(fbm(sh, 230, seed + 40, 5), -0.5) * 2.4 + np.abs(fbm(sh, 80, seed + 41, 4)) * 2.0
    H1 = H1 + knob * np.clip(blank + 0.7 * G(cutd, 5) + 0.35, 0, 1) * sm(4, 60, inland) * hold
    H1 = np.where(sea, 0, np.maximum(H1, 0.5)).astype(np.float32)
    was = H1
    H1 = np.where(sea, 0, np.maximum(H1 + sheet(H1, old, pins, sea, 260.0, 9), 0.5)).astype(np.float32)
    H1 = bumps(H1, old, pins, sea, (17, 9))
    H1 = tame(was, H1, R_)
    log(f"  {len(lines)} fjord valleys, {100 * float((cutd > 0.5)[~sea].mean()):.0f}% of the ground cut, {100 * float((blank > 0.5)[~sea].mean()):.0f}% without survey, top {H1.max():.0f}")
    lap(log, 'sheets', H1)
    # -- 4 the steps of the pile, then rills at 11 and 5.5 m
    s_ = np.hypot(*np.gradient(G(H1, 3), CELL))
    amount = np.clip((0.55 + 0.5 * fbm(sh, 420, seed + 12, 3)) * sm(0.28, 0.55, s_), 0, 1) * np.clip(0.45 + blank + cutd, 0, 1) * hold * (1 - sm(0.70, 1.15, s_))      # on steeper ground a flow is thinner than the grid
    amount = np.maximum(amount, near_wall * hold * 0.9)
    g_ = pile.run(H1, pile.tilt)
    H1 = np.where(sea, 0, np.maximum(pile.height(g_, pile.tilt, G(amount, 2).astype(np.float32)), 0.5)).astype(np.float32)
    H1 = slopes(H1, np.zeros(sh, bool), sea, pile, pile.tilt, rise, np.clip(G(amount, 2) + near_wall, 0, 1).astype(np.float32), CELL)
    lap(log, 'steps', H1)
    jag = fbm(sh, 60, seed + 15, 3)
    kf = (hold * (1 - 0.92 * near_wall) * (1 - 0.85 * sm(1.0, 1.7, s_)) * np.exp(0.9 * fbm(sh, 260, seed + 13, 4))).astype(np.float32)
    for k, n, K_ in ((2, 5, 0.020), (1, 4, 0.016)):
        c = CELL * k
        hk = np.where(sea, 0, np.maximum(H1, 0.5)) if k == 1 else np.where(down(sea.astype(np.float32), k) > 0.5, 0, np.maximum(down(H1, k), 0.5))
        hk = hk.astype(np.float32)
        sk = sea if k == 1 else down(sea.astype(np.float32), k) > 0.5
        kk, tk = (kf, pile.tilt) if k == 1 else (down(kf, k), down(pile.tilt, k))
        b_ = hk.copy()
        for it in range(n):
            a_ = hk
            _, rec, acc, topo = route(hk, sk, seed + 200 + it, 0.25 * k)
            acc = np.where(acc * c * c / 1e4 > 0.35, acc, 0.0).astype(np.float32)
            st = np.hypot(*np.gradient(G(hk, 0.7), c))                               # only what has gathered water can notch a cliff band, never every cell of its lip
            sl_ = np.maximum(1 - sm(0.75, 1.2, st), sm(2.0, 6.0, acc * c * c / 1e4))
            hk = LD.spl_strata(hk, rec, topo, sk, acc, (kk * K_ * sl_).astype(np.float32), tk, pile.K, Pile.Z0, 0.50, c, 1.0)
            hk = groove(a_, hk, c, 0.60, 7.0)
        H1 = np.where(sea, 0, np.maximum(H1 + (upto(hk - b_, k, sh) if k > 1 else hk - b_), 0.5)).astype(np.float32)
    was = H1
    H1 = tame(was, bumps(H1, old, pins, sea, (17, 9, 5, 2.8)), R_)
    H1 = screes(H1, sea, fbm(sh, 130, seed + 19, 3), hold)
    lap(log, 'rills', H1)
    # -- 5 the places
    left = np.array([abs(old[int(round(y)), int(round(c))] - H1[int(round(y)), int(round(c))]) for y, c, r, v, k in pins if k not in SOFT and v > .3] or [0])
    log(f"  places: still {np.median(left):.1f} m off (median), 95% within {np.percentile(left, 95):.1f}, worst {left.max():.0f}, before the last touch")
    was = H1
    H1, core = exact(H1, old, pins, sea, jag, (j0, i0))
    H1 = np.where(core > 0, H1, tame(was, H1, R_)).astype(np.float32)
    # the named stacks are rock, standing sheer out of the turf, not cones of it
    for x_, z_ in set(constraints.STACKS):
        y, c_ = C.ij(x_, z_); y, c_ = y - j0, c_ - i0
        if not (0 <= y < sh[0] and 0 <= c_ < sh[1]):
            continue
        q = int(150 / CELL); a, b = slice(max(0, int(y) - q), int(y) + q), slice(max(0, int(c_) - q), int(c_) + q)
        yy, xx = np.ogrid[a, b]; d = np.hypot(yy - y, xx - c_) * CELL
        w_ = H1[a, b]; ring = (d > 90) & (d < 130) & ~sea[a, b]
        fl = float(np.percentile(w_[ring], 40)) if ring.sum() > 20 else 6.0
        v = float(old[int(round(y)), int(round(c_))])
        side = v - np.maximum(d - 15 * (1 + 0.35 * jag[a, b]), 0) * (2.1 + 0.8 * fbm(sh, 45, seed + 71, 3)[a, b])
        lowf = np.maximum(fl + 0.10 * (v - fl) * (1 + 0.5 * jag[a, b]), 1.0)
        near_ = np.where(core[a, b] > 0, 0, sm(1, 14, ndimage.distance_transform_edt(core[a, b] <= 0) * CELL)) * (1 - sm(95, 135, d))
        H1[a, b] = w_ - np.maximum(w_ - np.maximum(side, lowf), 0) * near_
    old_ = np.where(core > 0, H1, old)
    # -- 6 water: every stream reaches the sea, lakes stay where the ice dug them, small pits are cut through
    free = 1 - np.clip(G(core, 0.8) * 1.6, 0, 1) * (core > 0)
    fill, rec, acc, topo = LD.drainage(H1, sea)
    lab, m = ndimage.label(fill - H1 > 0.4)
    lake = np.zeros(sh, bool)
    if m:
        ix = np.arange(1, m + 1)
        dep, ar = ndimage.maximum(fill - H1, lab, ix), ndimage.sum(np.ones(sh), lab, ix) * CELL ** 2 / 1e4
        per = ndimage.sum((lab > 0) & (ndimage.minimum_filter(lab, 3) == 0), lab, ix) * CELL
        ok = (dep > 1.8) & (ar > 0.6) & (dep < 45) & ~((4 * np.pi * ar * 1e4 / np.maximum(per, 1) ** 2 > 0.95) & (ar < 9))      # a near-perfect disc is not a lake
        lake = np.concatenate([[False], ok])[lab]
    ha = acc * CELL * CELL / 1e4
    s_ = np.hypot(*np.gradient(G(H1, 2), CELL))
    bed = np.where((ha > 1.5) & ~sea & ~lake, np.clip(0.75 * ha ** 0.36, 0.7, 5.5) * (0.6 + 0.7 * sm(0.05, 0.4, s_)), 0) * free * hold
    bed = groove(H1, H1 - bed, CELL, 0.62, 8.0)
    H1 = np.where(sea | lake, H1, np.maximum(bed, np.minimum(H1, 0.35)))
    H1 = np.where(core > 0, old_, H1)
    fill, rec, acc, topo = LD.drainage(H1, sea)
    A_ = LD.breach(H1, rec, topo, sea, lake, (core == 0).astype(np.float32), 0.012)
    H1 = np.where(sea | (core > 0), H1, np.maximum(np.minimum(A_, groove(H1, A_, CELL, 0.70, 40.0)), 0.3))
    # one-cell notches and needles
    med = ndimage.median_filter(H1, 3)
    H1 = np.where((np.abs(H1 - med) > 3.5) & ~sea & (core == 0), med, H1)
    lap(log, 'water', H1)
    # -- 7 the sea floor: today's, but never a chasm at the foot of the shore
    off = np.maximum(-sd, 0)
    floor_ = np.maximum(np.minimum(old, -0.4), -(1.5 + 0.85 * off + 8 * sm(20, 120, off)))
    floor_ = np.where(old > 0, np.clip(-0.35 * off, -6, -0.4), np.where(off < 500, floor_, old))
    # chimneys and slots between two houses at different heights: closed (an open gully further off stays)
    by = ndimage.distance_transform_edt(core <= 0) * CELL < 75
    for q in (5, 3):
        cl = ndimage.grey_closing(np.where(sea, -4, H1), (q, q))
        a_ = by & ~sea & (core <= 0) & (cl - H1 > (5.0 if q == 5 else 3.0))
        H1 = np.where(a_, cl - 1.0, H1).astype(np.float32)
        soft = ndimage.maximum_filter(a_, 3) & ~sea & (core <= 0)
        H1 = np.where(soft, G(H1, 0.8), H1).astype(np.float32)
    H1 = np.where(core > 0, old_, H1)
    H1 = np.where(sea & mine, floor_, np.where(sea, old, H1)).astype(np.float32)
    return H1, dict(sd=sd, sea=sea, wall=near_wall, ex=ex, core=core, acc=ha, tilt=pile.tilt, rise=rise, lake=lake, old=old, mine=mine)


def screes(h, sea, nz, hold):
    """what falls from a face lies in a cone at its foot, 33 degrees, thickest under the gullies"""
    s = np.hypot(*np.gradient(h, CELL))
    face = (s > 1.15) & ~sea
    lo = ndimage.minimum_filter(h, 7)
    drop = ndimage.maximum_filter(np.where(face, h - lo, 0), 5)
    hollow = sm(0.0, 2.2, G(h, 6) - h + 0.6 * nz)                                 # gully or bay in the wall
    src = face & (drop > 14)
    top = lo + np.clip(0.42 * drop * hollow * np.clip(0.7 + 0.5 * nz, 0, 1.4), 0, 26)
    S = np.where(src, -top, BIG).astype(np.float32)
    g = LD.eikonal(S, np.full(h.shape, 0.66, np.float32), sea, CELL, 2)
    cone = np.where(g < 5e8, -g, -BIG)
    add = np.clip(cone - h, 0, 14) * hold * (s < 1.6)
    return np.where(sea, h, h + G(add, 0.8) * (add > 0)).astype(np.float32)


def crop(name, x, z, r):
    """a quick try on a piece of an island: python3 evolve.py --crop isle_vardey,0,-2200,1700   -> ev_crop.npy, crop.json"""
    H, T, big, P = B0.load_all()
    t = next(t for t in T if name in t["names"])
    j, i = C.ij(x, z); k = int(r / CELL)
    a, b, c, d = t["box"]
    j0, j1, i0, i1 = max(a, int(j) - k), min(b, int(j) + k), max(c, int(i) - k), min(d, int(i) + k)
    comp = np.load(os.path.join(C.CACHE, f"comp_{name}.npy"), mmap_mode="r")[j0 - a:j1 - a, i0 - c:i1 - c].copy()
    h, q = evolve(dict(t, box=(j0, j1, i0, i1)), comp, H, big, [p for p in P if abs(p[0] - x) < r + 300 and abs(p[1] - z) < r + 300], H[::8, ::8] > 0)
    np.save(os.path.join(C.CACHE, "ev_crop.npy"), h)
    json.dump([j0, j1, i0, i1], open(os.path.join(C.CACHE, "crop.json"), "w"))


def main():
    if "--crop" in sys.argv:
        n, x, z, r = sys.argv[sys.argv.index("--crop") + 1].split(",")
        return crop(n, float(x), float(z), float(r))
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    H, T, big, P = B0.load_all()
    land8 = H[::8, ::8] > 0
    if "--part" in sys.argv:                                                         # --part 0/2: every second tile, so two processes share the work
        a, b = map(int, sys.argv[sys.argv.index("--part") + 1].split("/")); names = []; T = T[a::b]
    for t in T:
        n = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        f = os.path.join(C.CACHE, f"comp_{n}.npy")
        if (names and n not in names) or not os.path.exists(f):
            continue
        t0 = time.time()
        print(n, flush=True)
        h, x = evolve(t, np.load(f), H, big, P, land8)
        np.save(os.path.join(C.CACHE, f"ev_{n}.npy"), h)
        np.savez(os.path.join(C.CACHE, f"tile_{n}.npz"), h=h, keep=x["core"], mine=x["mine"], tilt=x["tilt"], wall=x["wall"].astype(np.float32), rise=x["rise"], seed=t["k"] % 11 + 3)
        from PIL import Image
        im = C.shade(h, CELL)
        Image.fromarray(im).save(os.path.join(C.CACHE, f"ev_{n}.png"))
        print(f"  {time.time() - t0:.0f} s, top {h.max():.0f} m", flush=True)


if __name__ == "__main__":
    main()

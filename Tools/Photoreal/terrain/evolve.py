"""The land, second method: real relief as the uplands, then rivers, ice, frost and the sea carve it in one connected drainage.

1  base      the ArcticDEM relief of build.compose (bent to the protected places), with low country filled in
2  rivers    implicit stream power through a tilted pile of hard and soft lava flows, water routed to the real shoreline
3  ice       trunk valleys widened to a flat-floored trough, corrie bowls scooped into the high north and east sides
4  frost     no slope steeper than its flows can stand: the hillside is the solution of |grad G| = 1 in "run" space, G(z) = integral dz / slope(z),
             so cliff bands and grassy treads step up every slope in level (gently tilted) lines; on the open coast the same pile stands as walls
5  places    what the protected places still miss is one smooth sheet through all of them, laid on BEFORE more rain, so the drainage grows round them
All islands: python3 evolve.py            some: python3 evolve.py isle_vardey ...      -> _cache/terrain/tile_<name>.npz"""
import json
import os
import sys
import time

import numpy as np
from scipy import ndimage

import build as B0
import common as C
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
            T = r.uniform(11, 30)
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


def upto(a, k, sh):
    y = np.clip((np.arange(sh[0]) - (k - 1) / 2) / k, 0, a.shape[0] - 1)
    x = np.clip((np.arange(sh[1]) - (k - 1) / 2) / k, 0, a.shape[1] - 1)
    return ndimage.map_coordinates(a, np.meshgrid(y, x, indexing="ij"), order=1).astype(np.float32)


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
    b, wd = G(b, 40 / cell), G(wd, 40 / cell)
    q = b + 1.5 + deep * (d / wd) ** 2.4 - tarn * (1 - sm(0.45, 0.95, d / wd))
    out = np.where((d < 1.5 * wd) & ~sea, np.minimum(h, q), h)
    return out.astype(np.float32), (d < 0.9 * wd) & ~sea


def corries(h, acc, sea, cell, seed, top):
    """bowls under the high north and east brows"""
    rng = np.random.default_rng(seed)
    gy, gx = np.gradient(G(h, 60 / cell), cell)
    s = np.hypot(gx, gy)
    asp = (gy - 0.7 * gx) / np.maximum(s, 1e-3) / 1.22                       # + where the ground falls to the north and east
    hi = ndimage.maximum_filter(G(h, 2), int(500 / cell) | 1)
    ha = acc * cell * cell / 1e4
    score = (h > max(110, 0.30 * top)) & (h < 0.82 * hi) & (hi - h > 60) & (ha > 5) & (ha < 40) & (asp > -0.2) & (s > 0.18) & ~sea
    J, I = np.nonzero(score)
    out, src, taken = h.copy(), np.zeros(h.shape, bool), []
    for k in rng.permutation(len(J)):
        y, x = J[k], I[k]
        if any((y - a) ** 2 + (x - b) ** 2 < (1100 / cell) ** 2 for a, b in taken):
            continue
        taken.append((y, x))
        R = rng.uniform(70, 150)
        n = int(3 * R / cell)
        a0, a1, b0, b1 = max(0, y - n), min(h.shape[0], y + n + 1), max(0, x - n), min(h.shape[1], x + n + 1)
        yy, xx = np.ogrid[a0:a1, b0:b1]
        th = np.arctan2(yy - y, xx - x)
        rr = np.hypot(yy - y, xx - x) * cell / (1 + 0.22 * np.sin(2 * th + rng.uniform(0, 6)) + 0.12 * np.sin(3 * th + rng.uniform(0, 6)))
        q = h[y, x] - rng.uniform(4, 16) + 7 * (rr / R) ** 2.5
        if rng.random() < 0.45:                                                     # a tarn, long across the bowl or along it, behind its rock lip
            a_ = rng.uniform(0, np.pi); u_, v_ = (yy - y) * np.cos(a_) + (xx - x) * np.sin(a_), -(yy - y) * np.sin(a_) + (xx - x) * np.cos(a_)
            q = q - rng.uniform(6, 13) * (1 - sm(0.25, 0.62, np.hypot(u_, v_ * rng.uniform(1.4, 2.3)) * cell / R * (1 + 0.15 * np.sin(3 * th))))
        m = (rr < 1.25 * R) & ~sea[a0:a1, b0:b1]
        out[a0:a1, b0:b1] = np.where(m, np.minimum(out[a0:a1, b0:b1], q), out[a0:a1, b0:b1])
        src[a0:a1, b0:b1] |= m & (rr < R)
    return out, src, len(taken)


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


def sheet(h, old, pins, sea, L, step):
    """one smooth surface through what every place still misses (old - h), relaxing over about L metres"""
    sh, bins = h.shape, {}
    for y, c, r, v, k in pins:
        if v <= 0.3:
            continue
        pts = [(y, c)]
        if r > 26:
            pts += [(y + a * r * .7 / CELL, c + b * r * .7 / CELL) for a, b in ((-1, -1), (-1, 1), (1, -1), (1, 1), (0, 1.3), (1.3, 0), (0, -1.3), (-1.3, 0))]
        for a, b in pts:
            a, b = int(np.clip(round(a), 1, sh[0] - 2)), int(np.clip(round(b), 1, sh[1] - 2))
            if old[a, b] > 0.3 and not sea[a, b]:
                bins.setdefault((a // (step // 2 + 1), b // (step // 2 + 1)), []).append((a, b, 0.12 if k in SOFT else 1.0))
    if not bins:
        return np.zeros(sh, np.float32)
    q = np.array([(*np.mean([v[:2] for v in vs], 0), max(v[2] for v in vs)) for vs in bins.values()])
    a, b = q[:, 0].round().astype(int), q[:, 1].round().astype(int)
    return B0.membrane(sh, step, a, b, old[a, b] - h[a, b], q[:, 2] * 8.0, L, tension=10.0).astype(np.float32)


def exact(h, old, pins, sea, jag):
    """the last metres: today's ground inside every footprint, its difference fading out over a distance that suits its size"""
    sh = h.shape
    off = (old - h).astype(np.float32)
    core = np.zeros(sh, np.float32)
    for y, c, r, v, k in pins:
        if k in SOFT:
            continue
        R = (r + 4.0) / CELL
        a0, a1, b0, b1 = int(max(0, y - R)), int(min(sh[0], y + R + 2)), int(max(0, c - R)), int(min(sh[1], c + R + 2))
        yy, xx = np.ogrid[a0:a1, b0:b1]
        core[a0:a1, b0:b1] = np.maximum(core[a0:a1, b0:b1], np.hypot(yy - y, xx - c) <= R)
    core *= (old > 0.05) & ~sea
    if not core.any():
        return h, core
    # screened harmonic extension of the difference (multigrid by hand: three scales of masked smoothing, coarse to fine)
    out = np.zeros(sh, np.float32)
    far = np.zeros(sh, np.float32)
    for sg in (22, 9, 4, 1.8, 0.8):
        left = (off - far) * core
        w = G(core, sg)
        # weight: 1 on the footprints, dying off within about two sigmas; ragged, so nothing ends in a ring
        a = G(left, sg) / np.maximum(w, 1e-5)
        k = np.clip(w / (0.30 * np.maximum(ndimage.maximum_filter(w, int(2 * sg) | 1), 1e-5)), 0, 1)
        near = np.clip(w * (2 * np.pi * sg * sg) / 9.0, 0, 1)
        far += a * sm(0, 1, near * np.clip(1 + 0.35 * jag, 0.4, 1.6)) * (0.9 if sg > 1 else 1.0) * np.minimum(k * 1.6, 1)
    out = np.where(sea, h, h + far)
    out = np.where(core > 0, old, out)
    return out.astype(np.float32), core


def evolve(t, comp, H8, big, P, land8, log=print, coarse=False):
    j0, j1, i0, i1 = t["box"]
    old = H8[j0:j1, i0:i1]
    sh, seed = old.shape, t["k"] * 101 + 7
    mine = big[j0:j1, i0:i1] == t["k"]
    land0 = (old > 0) & mine
    pins = pins_of(t, P, old)
    keepw = B0.keep_mask(t, [p for p in P if p[4] not in SOFT], sh, grow=30)
    # -- the shoreline: today's, its ruled teeth planed (never more than 28 m), true at the places
    s0 = sdf(land0)
    s1 = G(s0, 5.0) + fbm(sh, 80, seed + 1, 3) * 4.0
    sd = s0 + np.clip(s1 - s0, -26, 26) * (1 - keepw)
    sea = ~((sd > 0) & mine)
    ex = B0.exposure(t, land8, sh)
    wall = sm(0.16, 0.40, ex + 0.07 * fbm(sh, 700, seed + 2, 3))                 # 1 on the open coast
    inland = np.maximum(sd, 0)
    # -- 1 base: what the uplands should be, broadly
    lowland = np.minimum(6 + inland * 0.17, 80) * np.clip(1 + 0.45 * fbm(sh, 1400, seed + 3, 3), 0.35, 1.9)
    base = B0.softmax(comp, lowland, 14.0)
    base = base + sheet(base, old, pins, sea, 800.0, 12)
    base = np.where(sea, 0, np.maximum(base, 1.0)).astype(np.float32)
    top = float(np.percentile(base[~sea], 99.5))
    pile = Pile(t["k"] % 11 + 3, sh)
    hold = np.clip(1.12 - keepw, 0.10, 1)                                        # rock stands firmer under the places
    # how steep, place by place: spurs and re-entrants, walls near open water
    vary = np.clip(np.exp(0.26 * fbm(sh, 480, seed + 6, 3) + 0.34 * fbm(sh, 130, seed + 7, 4)), 0.42, 2.1)
    edge = 1 - sm(60, 210, inland + 50 * fbm(sh, 260, seed + 8, 3))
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
                np.maximum(head[a0:a1, b0:b1], sm(0.8, 1.6, q) * (1 - sm(120, 238, dd)), out=head[a0:a1, b0:b1])      # the whole headland stands, not a horn
    near_wall = np.maximum(near_wall, G(head, 3) * edge)
    first = np.exp(1.1 * fbm(sh, 420, seed + 20, 3)).astype(np.float32)               # where water first gathers differs from hill to hill: no even row of bowls
    beach = sm(0.15, 0.95, fbm(sh, 760, seed + 16, 3) + 0.45 - 1.6 * wall)                  # bays and low shores: storm beach, old raised beach behind it
    strand = 1 - 0.90 * beach * (1 - sm(18, 70, inland + 16 * fbm(sh, 150, seed + 17, 2)))
    foot = 1 - 0.80 * near_wall * (inland < 8)                                      # the wave-cut foot the kit's walls stand on
    rise = np.maximum(np.maximum(vary * (1 + near_wall * (5.0 - 3.4 * geo)) * strand, G(req, 3) / 0.75) * foot, 0.06).astype(np.float32)   # slope, over the pile's own mean
    # -- 2 at 44 m: uplift against rivers until the drainage is whole (valleys half a kilometre apart and more)
    age = np.clip(0.85 + 0.5 * fbm(sh, 2300, seed + 10, 2), 0.30, 1.7)                  # plateau remnants beside worn-out country
    K_ = (hold * (1 - 0.75 * near_wall) * age * np.exp(0.40 * fbm(sh, 700, seed + 14, 3))).astype(np.float32)
    shore = sm(0, 250, inland).astype(np.float32)
    flat_k = np.ones(Pile.N, np.float32)
    start = base + fbm(sh, 1100, seed + 4, 5) * 10
    k = 8
    c = CELL * k
    sk = down(sea.astype(np.float32), k) > 0.5
    bk, tk, mk, Kk, sh_k, wk = np.where(sk, 0, down(base, k)), down(pile.tilt, k), down(rise, k), down(K_, k), down(shore, k), down(near_wall.astype(np.float32), k)
    Lk = 480 / c
    fk = down(first, k)
    lw = np.maximum(G((~sk).astype(np.float32), Lk), 0.05)
    target = G(bk, Lk) / lw
    roof = G(ndimage.maximum_filter(bk, int(500 / c) | 1), 250 / c) + 35
    h = np.where(sk, 0, np.maximum(down(start, k), 0.5)).astype(np.float32)
    n = 90
    for it in range(n):
        _, rec, acc, topo = route(h, sk, seed + it, 2.0)
        h = LD.spl_strata(h, rec, topo, sk, acc, Kk * 0.022, tk, flat_k, Pile.Z0, 0.54, c, 1.0)
        h = np.where(sk, 0, h + 0.03 * np.clip(G(h, 1.0) - h, -5, 5)).astype(np.float32)
        h = slopes(h, (acc * c * c / 1e4 > 20.0 * fk + 60 * wk) & ~sk, sk, pile, tk, mk, 0.0, c)
        if it < n - 6:
            up = np.maximum(target - G(h, Lk) / lw, 0) * 0.22 * sh_k * (1 - sm(0.9, 1.25, h / roof))      # no divide is lifted far above the survey's own country
            h = np.where(sk, 0, h + up).astype(np.float32)
    h8 = upto(h, 8, sh)
    # -- 3 at 22 m: the ice comes, and goes; rain again
    k = 4
    c = CELL * k
    sk = down(sea.astype(np.float32), k) > 0.5
    bk, tk, mk, Kk, wk = np.where(sk, 0, down(base, k)), down(pile.tilt, k), down(rise, k), down(K_, k), down(near_wall.astype(np.float32), k)
    fk = down(first, k)
    full = np.where(sea, 0, np.maximum(h8 + (base - upto(down(base, 8), 8, sh)) * sm(20, 120, inland), 0.5))           # the survey's own detail rides on the new hills
    full = full + sheet(full, old, pins, sea, 520.0, 12)
    h = np.where(sk, 0, np.maximum(down(full, k), 0.5)).astype(np.float32)
    n, s2, s3, nc = 22, None, None, 0
    for it in range(n):
        _, rec, acc, topo = route(h, sk, seed + 100 + it, 1.0)
        h = LD.spl_strata(h, rec, topo, sk, acc, Kk * 0.009, tk, flat_k, Pile.Z0, 0.54, c, 1.0)
        src = (acc * c * c / 1e4 > 9.0 * fk + 60 * wk) & ~sk
        if it == 3:
            h, s2 = trough(h, acc, sk, c, 28.0, 140.0, down(12 * sm(0.75, 1.3, fbm(sh, 1000, seed + 18, 2)) * sm(400, 700, inland) * (1 - keepw), k))
            h, s3, nc = corries(h, acc, sk, c, seed + 77, top)
        h = slopes(h, src | ((s2 | s3) if 3 <= it < 12 else False), sk, pile, tk, mk, 0.0, c)
        if it in (4, 10, 16, 20):
            h = np.where(sk, 0, np.maximum(h + down(sheet(upto(h, k, sh), old, pins, sea, 420.0, 12), k), 0.5)).astype(np.float32)
    h = np.where(sk, 0, h + 0.55 * np.clip(G(h, 0.9) - h, -9, 3) * (1 - wk)).astype(np.float32)           # frost takes the edge off the divides
    log(f"  valleys cut, {nc} corries, top {h.max():.0f} (survey {base.max():.0f})")
    if coarse:
        return h, sk, np.minimum(down(old, k), -1), bk
    # the survey's own small relief rides on the new hills
    fine = base - upto(down(base, k), k, sh)
    H1 = np.where(sea, 0, np.maximum(upto(h, k, sh) + fine * sm(10, 80, inland), 0.5)).astype(np.float32)
    # moor and hillside are never smooth: hummocks, old slips, knolls; the rills find their way between them
    s_ = np.hypot(*np.gradient(G(H1, 4), CELL))
    knob = np.maximum(fbm(sh, 210, seed + 40, 4), -0.4) * 2.3 + np.abs(fbm(sh, 75, seed + 41, 3)) * 1.9 + fbm(sh, 34, seed + 42, 2) * 0.55
    H1 = np.where(sea, 0, np.maximum(H1 + knob * (1 - 0.45 * sm(0.4, 0.9, s_)) * sm(4, 40, inland) * (0.25 + 0.75 * hold), 0.5)).astype(np.float32)
    # -- 4 at 11 m, then 5.5 m: gullies, and the steps of the pile
    step = np.clip(np.maximum(0.75 + 0.45 * fbm(sh, 380, seed + 12, 3), sm(1.0, 1.5, rise)), 0.25, 1.0).astype(np.float32)
    kf = (hold * (1 - 0.85 * near_wall) * 0.7 * np.exp(0.9 * fbm(sh, 240, seed + 13, 4))).astype(np.float32)
    jag = fbm(sh, 60, seed + 15, 3)
    for k, n, th in ((2, 10, 2.6), (1, 6, 1.3)):
        c = CELL * k
        hk = down(H1, k) if k > 1 else H1
        sk = down(sea.astype(np.float32), k) > 0.5 if k > 1 else sea
        hk = np.where(sk, 0, np.maximum(hk, 0.5)).astype(np.float32)
        b_ = hk.copy()
        kk, tk, mk, st, wk = (down(q, k) if k > 1 else q for q in (kf, pile.tilt, rise, step, near_wall.astype(np.float32)))
        fk = down(first, k) if k > 1 else first
        for it in range(n):
            _, rec, acc, topo = route(hk, sk, seed + 200 + it, 0.3 * k)
            hk = LD.spl_strata(hk, rec, topo, sk, acc, kk * 0.040, tk, pile.K, Pile.Z0, 0.45, c, 0.4)
            hk = np.where(sk, 0, hk + 0.10 * np.clip(G(hk, 1.0) - hk, -1.0, 1.0) * (1 - wk)).astype(np.float32)      # creep
            hk = slopes(hk, (acc * c * c / 1e4 > th * fk * (1 + 18 * wk)) & ~sk, sk, pile, tk, mk, st if k == 1 else 0.0, c)
        if k > 1:
            H1 = np.where(sea, 0, np.maximum(H1 + upto(hk - b_, k, sh), 0.5)).astype(np.float32)
            H1 = np.where(sea, 0, np.maximum(H1 + sheet(H1, old, pins, sea, 260.0, 9), 0.5)).astype(np.float32)
        else:
            H1 = hk
    H1 = screes(H1, sea, fbm(sh, 130, seed + 19, 3), hold)
    # -- 5 the places, with one more shower between so the ground grows round them
    H1, core = exact(H1, old, pins, sea, jag)
    _, rec, acc, topo = route(H1, sea, seed + 300, 0.1)
    free = np.clip(1 - G(core, 1.5) * 3, 0, 1) * hold
    H1 = LD.spl_strata(H1, rec, topo, sea, acc, (free * 0.03).astype(np.float32), pile.tilt, pile.K, Pile.Z0, 0.45, CELL, 0.4)
    H1, core = exact(H1, old, pins, sea, jag)
    # -- 6 water: every stream reaches the sea, lakes stay where the ice dug them, small pits are cut through
    fill, rec, acc, topo = LD.drainage(H1, sea)
    lab, m = ndimage.label(fill - H1 > 0.4)
    lake = np.zeros(sh, bool)
    if m:
        ix = np.arange(1, m + 1)
        dep, ar = ndimage.maximum(fill - H1, lab, ix), ndimage.sum(np.ones(sh), lab, ix) * CELL ** 2 / 1e4
        lake = np.concatenate([[False], (dep > 2.2) & (ar > 0.7)])[lab]
    ha = acc * CELL * CELL / 1e4
    bed = np.where((ha > 2.0) & ~sea & ~lake, np.clip(0.55 * ha ** 0.38, 0.6, 5.0), 0) * (1 - core)
    for _ in range(4):                                                           # V sides at about 35 degrees
        bed = np.maximum(bed, ndimage.maximum_filter(bed, footprint=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])) - 0.68 * CELL)
    H1 = np.where(sea | lake, H1, np.maximum(H1 - G(np.maximum(bed, 0), 0.6), np.minimum(H1, 0.35)))
    A_ = LD.breach(H1, rec, topo, sea, lake, 1 - core, 0.012)
    cut = H1 - A_
    for q in range(12):
        cut = np.maximum(cut, ndimage.maximum_filter(cut, footprint=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])) - (0.70 + 0.05 * q) * CELL)
    H1 = np.where(sea, H1, np.maximum(np.minimum(A_, H1 - G(np.maximum(cut, 0), 0.7) * (1 - core)), 0.3))
    # one-cell notches and needles
    med = ndimage.median_filter(H1, 3)
    H1 = np.where((np.abs(H1 - med) > 4.0) & ~sea & (core == 0), med, H1)
    # -- 7 the sea floor: today's, but never a chasm at the foot of the shore
    off = np.maximum(-sd, 0)
    floor = np.maximum(np.minimum(old, -0.4), -(1.5 + 0.85 * off + 8 * sm(20, 120, off)))
    floor = np.where(old > 0, np.clip(-0.35 * off, -6, -0.4), np.where(off < 500, floor, old))
    H1 = np.where(core > 0, old, H1)
    H1 = np.where(sea & mine, floor, np.where(sea, old, H1)).astype(np.float32)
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


def main():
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

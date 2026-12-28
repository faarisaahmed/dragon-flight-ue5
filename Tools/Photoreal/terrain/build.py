"""Build the new land, island by island: real relief (fit.json) laid on the game's coastline, bent to the pinned places, then cut by
streams, frost and the sea.  python3 build.py [isle ...] [--out dir]   -> _cache/terrain/tile_<name>.npz"""
import json
import os
import sys
import time

import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix, diags, identity, kron
from scipy.sparse.linalg import splu

import common as C
import constraints
import fit as fitmod
import isles
import land as LD

CELL = C.CELL
sm = C.smooth
G = ndimage.gaussian_filter


def fbm(shape, wl, seed, octaves=4, gain=0.5, lac=2.03):
    """smooth noise, about unit variance; wl = longest wavelength in metres"""
    rng = np.random.default_rng(seed)
    out, amp, tot = np.zeros(shape, np.float32), 1.0, 0.0
    for o in range(octaves):
        w = wl / lac ** o / CELL
        if w < 1.6:
            break
        k = (int(shape[0] / w) + 5, int(shape[1] / w) + 5)
        g = rng.standard_normal(k).astype(np.float32)
        oy, ox = rng.random(2)
        y = (np.arange(shape[0]) / w + 1 + oy)[:, None]
        x = (np.arange(shape[1]) / w + 1 + ox)[None, :]
        out += amp * ndimage.map_coordinates(ndimage.spline_filter(g, 3), np.broadcast_arrays(y, x), order=3, prefilter=False, mode="nearest").astype(np.float32) * 1.35
        tot += amp * amp
        amp *= gain
    return out / np.sqrt(tot)


def membrane(shape, st, rows, cols, val, wgt, L, tension=0.0):
    """tension-free plate through scattered values, relaxing to 0 over about L metres; on a grid st cells apart -> full grid"""
    nj, ni = shape[0] // st + 2, shape[1] // st + 2
    def D(n):
        d = diags([np.ones(n - 1), -2 * np.ones(n), np.ones(n - 1)], [-1, 0, 1]).tolil()
        d[0, 0] = d[-1, -1] = -1
        return d.tocsr()
    lap = kron(identity(nj), D(ni)) + kron(D(nj), identity(ni))
    b = (st * CELL / L) ** 4
    A = lap.T @ lap + identity(nj * ni) * b - lap * (tension * (st * CELL / L) ** 2)
    y, x = np.asarray(rows) / st, np.asarray(cols) / st
    j, i = np.clip(y.astype(int), 0, nj - 2), np.clip(x.astype(int), 0, ni - 2)
    v, u = y - j, x - i
    n = len(y)
    R = coo_matrix((np.concatenate([(1 - v) * (1 - u), (1 - v) * u, v * (1 - u), v * u]),
                    (np.tile(np.arange(n), 4), np.concatenate([j * ni + i, j * ni + i + 1, (j + 1) * ni + i, (j + 1) * ni + i + 1]))), (n, nj * ni)).tocsr()
    W = diags(np.asarray(wgt, float))
    A = (A + R.T @ W @ R).tocsc()
    u = splu(A, permc_spec="COLAMD").solve(R.T @ (W @ np.asarray(val, float))).reshape(nj, ni)
    g = np.meshgrid(np.arange(shape[0]) / st, np.arange(shape[1]) / st, indexing="ij")
    return ndimage.map_coordinates(u, g, order=3).astype(np.float32)


def source(t, f):
    """the real ground on this tile's grid, metres (0 = its sea)"""
    q = np.load(os.path.join(C.CACHE, f"dem_{f['src']}.npy"), mmap_mode="r")
    j0, j1, i0, i1 = t["box"]
    st = fitmod.G / CELL
    nj, ni = int((j1 - j0) / st), int((i1 - i0) / st)
    y, x = np.meshgrid(np.arange(j1 - j0, dtype=np.float32) / st, np.arange(i1 - i0, dtype=np.float32) / st, indexing="ij")
    k = fitmod.G / 5.0
    r, c = fitmod.src_index(y, x, nj, ni, f["flip"], f["ang"], f["row"] / k, f["col"] / k)
    r, c = r * k - 0.5, c * k - 0.5
    a, b, e, g = int(max(0, r.min() - 4)), int(min(q.shape[0], r.max() + 5)), int(max(0, c.min() - 4)), int(min(q.shape[1], c.max() + 5))
    return LD.sample(np.ascontiguousarray(q[a:b, e:g]), r - a, c - e) * f["scale"]


def sdf(mask):
    return ((ndimage.distance_transform_edt(mask) - ndimage.distance_transform_edt(~mask)) * CELL).astype(np.float32)


def exposure(t, land8, sl):
    """0 in the voes .. 1 on the outer coasts: open water seen from each spot (all bearings, the western ones count double), 8-cell grid"""
    n = land8.shape[0]
    j0, j1, i0, i1 = t["box"]
    jj, ii = np.meshgrid(np.arange(j0 // 8, j1 // 8 + 2), np.arange(i0 // 8, i1 // 8 + 2), indexing="ij")
    out, tot = np.zeros(jj.shape, np.float32), 0.0
    for a in np.arange(0, 360, 15):
        dy, dx = -np.cos(np.radians(a)), np.sin(np.radians(a))
        w = 1.0 + 0.9 * np.cos(np.radians(a - 285))            # swell from the west-north-west
        open_ = np.ones(jj.shape, bool)
        run = np.zeros(jj.shape, np.float32)
        for s in (3, 5, 7, 10, 13, 17, 22, 28, 36, 46, 58, 74, 94, 120):
            y, x = np.clip((jj + dy * s).astype(int), 0, n - 1), np.clip((ii + dx * s).astype(int), 0, n - 1)
            open_ &= ~land8[y, x]
            run = np.where(open_, s, run)
        out += w * np.minimum(run / 90.0, 1.0) ** 0.7
        tot += w
    out /= tot
    wet = ~land8[np.clip(jj, 0, n - 1), np.clip(ii, 0, n - 1)]
    out = G(out * wet, 1.5) / np.maximum(G(wet.astype(np.float32), 1.5), 0.02)
    idx = ndimage.distance_transform_edt(~wet, return_indices=True)[1]
    out = out[idx[0], idx[1]]
    out = G(out, 2.5)
    g = np.meshgrid(np.arange(j1 - j0) / 8.0, np.arange(i1 - i0) / 8.0, indexing="ij")
    return ndimage.map_coordinates(out, g, order=1).astype(np.float32)


def compose(t, F, H, big, P, log=print):
    """the real relief of every part, bent to the pins, sewn together. -> A (m), pin table"""
    j0, j1, i0, i1 = t["box"]
    old = H[j0:j1, i0:i1]
    sh = old.shape
    name = t["names"][0] if t["names"] else f"skerry_{t['k']}"
    lab40 = np.load(os.path.join(C.CACHE, f"parts_{name}.npy"))
    st = fitmod.G / CELL
    g = np.meshgrid(np.clip((np.arange(sh[0]) / st).astype(int), 0, lab40.shape[0] - 1), np.clip((np.arange(sh[1]) / st).astype(int), 0, lab40.shape[1] - 1), indexing="ij")
    near = ndimage.distance_transform_edt(lab40 == 0, return_indices=True)[1]
    lab40 = lab40[near[0], near[1]]
    # pins of this tile, thinned to one per 40 m
    pin = {}
    for x, z, r, b, kind in P:
        y, c = C.ij(x, z)
        y, c = y - j0, c - i0
        if 2 < y < sh[0] - 3 and 2 < c < sh[1] - 3:
            v = float(ndimage.map_coordinates(old, [[y], [c]], order=1)[0])
            if v > 0.5:
                pin.setdefault((int(y / 7), int(c / 7)), []).append((y, c, v))
    pin = np.array([np.mean(v, 0) for v in pin.values()]) if pin else np.zeros((0, 3))
    comp = None
    for part in F[name]["parts"]:
        A = np.maximum(source(t, part), 0)
        # towns, sheds and trees of today: gone (small bumps on the gentle ground)
        flat = 1 - sm(0.10, 0.28, np.hypot(*np.gradient(G(A, 5), CELL)))
        A += (G(A, 2.5) - A) * flat * 0.9
        As = G(A, 1.5)
        M = lab40 == part["part"]
        dist = G(sdf(np.kron(M, np.ones((1, 1), bool))[g[0], g[1]]), 14)            # metres into this part
        dist += fbm(sh, 700, part["part"] * 7 + t["k"], 3) * 90
        ks = []
        if len(pin):
            cells = {}
            for q in pin:
                cells.setdefault((int(q[0] / 22), int(q[1] / 22)), []).append((q[0], q[1], q[2] - As[int(q[0]), int(q[1])]))
            k = np.array([np.mean(v, 0) for v in cells.values()])
            k = k[dist[k[:, 0].astype(int), k[:, 1].astype(int)] > -600]
            k[:, 2] += As[k[:, 0].astype(int), k[:, 1].astype(int)]
            ks.append(np.column_stack([k, np.full(len(k), 0.6)]))
        if comp is not None:                                                        # agree with what is already laid along the seam
            y, c = np.meshgrid(np.arange(10, sh[0] - 10, 22), np.arange(10, sh[1] - 10, 22), indexing="ij")
            y, c = y.ravel(), c.ravel()
            k = (np.abs(dist[y, c] - cover[y, c]) < 520) & (cover[y, c] > -60) & (dist[y, c] > -320) & (old[y, c] > 0)
            ks.append(np.column_stack([y[k], c[k], Gc[y[k], c[k]], np.full(k.sum(), 0.6)]))
        ks = np.concatenate(ks) if ks else np.zeros((0, 4))
        yy, cc = ks[:, 0].astype(int), ks[:, 1].astype(int)
        u = membrane(sh, 12, ks[:, 0], ks[:, 1], ks[:, 2] - As[yy, cc], ks[:, 3], 900.0, tension=3.0) if len(ks) else 0.0
        B = A + u
        if comp is None:
            comp, cover = B, dist.copy()
        else:
            w = sm(-110, 110, (dist - cover) * 0.5)
            comp = comp + (B - comp) * w
            cover = np.maximum(cover, dist)
        Gc = G(comp, 1.5)
        log(f"  part {part['part']}: bend rms {np.sqrt(np.mean(np.square(u))):.0f} m")
    return comp, pin


def softmin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def softmax(a, b, k):
    return -softmin(-a, -b, k)


def keep_mask(t, P, sh, grow=0.0, kinds=None):
    """1 inside every pinned footprint, falling to 0 over its blend distance"""
    j0, _, i0, _ = t["box"]
    w = np.zeros(sh, np.float32)
    for x, z, r, b, kind in P:
        if kinds and kind not in kinds:
            continue
        y, c = C.ij(x, z)
        y, c = y - j0, c - i0
        R = (r + b + grow) / CELL
        a0, a1, b0, b1 = int(max(0, y - R)), int(min(sh[0], y + R + 2)), int(max(0, c - R)), int(min(sh[1], c + R + 2))
        if a0 >= a1 or b0 >= b1:
            continue
        d = np.hypot(np.arange(a0, a1)[:, None] - y, np.arange(b0, b1)[None, :] - c) * CELL
        np.maximum(w[a0:a1, b0:b1], 1 - sm(r + grow, r + b + grow, d), out=w[a0:a1, b0:b1])
    return w


def strata(sh, seed):
    """lava flows: tops of an irregular pile (13-34 m thick), and the gentle tilt they all share"""
    rng = np.random.default_rng(seed)
    az, dip = rng.uniform(0, 2 * np.pi), np.tan(np.radians(rng.uniform(1.0, 3.0)))
    y, x = np.meshgrid(np.arange(sh[0]) * CELL, np.arange(sh[1]) * CELL, indexing="ij")
    tilt = ((x - x.mean()) * np.cos(az) + (y - y.mean()) * np.sin(az)) * dip + fbm(sh, 1500, seed + 5, 2) * 7
    th = rng.uniform(13, 34, 90)
    return tilt.astype(np.float32), np.concatenate([[-600.0], -600 + np.cumsum(th)]), rng.uniform(0.35, 1.0, 91)


def benches(H, sh, seed, amount):
    """hamrar: each flow's massive foot stands up as a cliff band, its rubbly top lies back as a grassy terrace"""
    tilt, tops, hard = strata(sh, seed)
    z = H + tilt
    k = np.clip(np.searchsorted(tops, z.ravel(), side="right") - 1, 0, len(tops) - 2).reshape(sh)
    base, T = tops[k], tops[k + 1] - tops[k]
    f = np.clip((z - base) / T, 0, 1)
    c = 0.36                                   # of the climb, the share spent on the cliff
    g = np.where(f < c, (f / c) * 0.80, 0.80 + (f - c) / (1 - c) * 0.20)
    # ragged: the band thins out and breaks off along the hill
    broken = np.clip(0.62 + 0.45 * fbm(sh, 420, seed + 11, 3), 0, 1) * hard[k]
    return (H + (g - f) * T * amount * broken).astype(np.float32)


def shock(H, w, n=6, dt=0.22):
    """edge sharpening (Osher-Rudin): the lips and feet of bands that the survey's grid has rounded"""
    for _ in range(n):
        L = ndimage.laplace(G(H, 1.0))
        up, dn = ndimage.maximum_filter(H, 3) - H, H - ndimage.minimum_filter(H, 3)
        H = H + dt * w * np.where(L < 0, np.minimum(up, 4), -np.minimum(dn, 4)) * np.minimum(np.abs(L) / 0.6, 1)
    return H.astype(np.float32)


def pin_bend(t, P, sh, B, old):
    """what the pinned places still miss, as one smooth sheet through all of them (no knolls, no rings)"""
    j0, _, i0, _ = t["box"]
    bins = {}
    for x, z, r, b, kind in P:
        y, c = C.ij(x, z)
        y, c = y - j0, c - i0
        yi, ci = int(round(y)), int(round(c))
        if 2 < yi < sh[0] - 3 and 2 < ci < sh[1] - 3 and old[yi, ci] > 0.3:
            for dy, dc in ((0, 0), (-r, -r), (r, r), (-r, r), (r, -r)) if r > 40 else ((0, 0),):
                q, w = int(np.clip(yi + dy * 0.6 / CELL, 0, sh[0] - 1)), int(np.clip(ci + dc * 0.6 / CELL, 0, sh[1] - 1))
                bins.setdefault((q // 4, w // 4), []).append((q, w))
    if not bins:
        return np.zeros(sh, np.float32)
    k = np.array([np.mean(v, 0) for v in bins.values()]).round().astype(int)
    res = old[k[:, 0], k[:, 1]] - B[k[:, 0], k[:, 1]]                       # (never smoothed: a perch on a sea cliff has the deep beside it)
    out = membrane(sh, 10, k[:, 0], k[:, 1], res, np.full(len(k), 60.0), 330.0, tension=14.0).astype(np.float32)
    for s in (9.0, 4.0):                                                   # and the last metres, close by
        left = res - out[k[:, 0], k[:, 1]]
        a, w = np.zeros(sh, np.float32), np.zeros(sh, np.float32)
        a[k[:, 0], k[:, 1]] = left; w[k[:, 0], k[:, 1]] = 1
        gw = G(w, s)
        out += G(a, s) / (gw + 0.12 / (2 * np.pi * s * s))
    return out


def finish(t, comp, H8, big, P, land8, log=print):
    j0, j1, i0, i1 = t["box"]
    old = H8[j0:j1, i0:i1]
    sh, seed = old.shape, t["k"] * 101 + 7
    mine = big[j0:j1, i0:i1] == t["k"]
    land0 = (old > 0) & mine
    keep = keep_mask(t, P, sh)
    keepw = keep_mask(t, P, sh, grow=45)
    # -- the shore: today's line with the petals planed off (never more than 28 m), true at the pinned places
    s0 = sdf(land0)
    s1 = G(s0, 6.0) + fbm(sh, 90, seed + 1, 3) * 3.0
    sd = s0 + np.clip(s1 - s0, -27, 27) * (1 - keepw)
    exp = exposure(t, land8, sh)
    e = np.clip((exp - 0.10) / 0.45, 0, 1)
    Bs = G(comp, 9)
    tall = sm(18, 60, G(comp, 20))
    cl = sm(0.18, 0.50, e + 0.20 * fbm(sh, 800, seed + 2, 3)) * tall                 # 1 = the land ends in a wall
    # how steep the land may rise from the water: walls on the open coast, bank-and-brae in the voes (as steep as the country behind asks)
    brae = np.clip(0.78 + 0.30 * fbm(sh, 620, seed + 8, 3) + 0.25 * sm(120, 300, G(comp, 30)), 0.35, 1.5)
    lean = np.clip(2.6 + 1.5 * fbm(sh, 520, seed + 17, 3), 1.25, 4.6)              # some walls sheer, some climbing back in steps
    slope = brae * (1 - cl) + lean * cl
    need = np.clip(G(comp, 13) / 62.0, 0, 4.5) * np.clip(1.0 + 0.15 * fbm(sh, 300, seed + 18, 3), 0.7, 1.4)
    openw = sm(0.15, 0.37, G(exp, 25))                                                   # open water: high ground behind means a wall; in a voe, steep green sides
    side = np.clip(1.22 + 0.26 * fbm(sh, 340, seed + 19, 3), 0.7, 1.6)
    slope = np.maximum(slope * (0.5 + 0.5 * openw), openw * need + (1 - openw) * np.minimum(need, side))
    # a pinned place high above the water by the shore makes its own headland
    req = np.zeros(sh, np.float32)
    cap_ = np.zeros(sh, np.float32)
    lobe = np.clip(fbm(sh, 210, seed + 27, 4), -1.4, 1.4) * 13 - 9 * np.clip(1 - np.abs(fbm(sh, 95, seed + 28, 3)) * 2.2, 0, 1)          # metres: spurs and gullies
    for x, z, r, b, kind in P:
        y, c = C.ij(x, z); y, c = y - j0, c - i0
        yi, ci = int(round(y)), int(round(c))
        if not (0 <= yi < sh[0] and 0 <= ci < sh[1]) or old[yi, ci] < 8 or sd[yi, ci] <= 0 or sd[yi, ci] > 420:
            continue
        v = (old[yi, ci] + 4) / max(sd[yi, ci] - 5, 5)
        if v < 0.3:
            continue
        R = int(230 / CELL)
        a0, a1, b0, b1 = max(0, yi - R), min(sh[0], yi + R + 1), max(0, ci - R), min(sh[1], ci + R + 1)
        d = np.hypot(np.arange(a0, a1)[:, None] - y, np.arange(b0, b1)[None, :] - c) * CELL
        q = req[a0:a1, b0:b1]
        np.maximum(q, min(v * 1.12, 14.0) * (1 - sm(50, 225, d)), out=q)
    slope = np.maximum(slope, G(req, 2))
    # where the ice has dug beside a high place it leaves a ragged spur, never a pillar
    for x, z, r, b, kind in P:
        y, c = C.ij(x, z); y, c = y - j0, c - i0
        yi, ci = int(round(y)), int(round(c))
        if not (0 <= yi < sh[0] and 0 <= ci < sh[1]) or old[yi, ci] < 12 or sd[yi, ci] <= 0 or sd[yi, ci] > 1600:
            continue
        top = float(old[yi, ci]) + 3
        R = int((top / 0.80 + r + 30) / CELL)
        a0, a1, b0, b1 = max(0, yi - R), min(sh[0], yi + R + 1), max(0, ci - R), min(sh[1], ci + R + 1)
        d = np.hypot(np.arange(a0, a1)[:, None] - y, np.arange(b0, b1)[None, :] - c) * CELL
        q = cap_[a0:a1, b0:b1]
        np.maximum(q, top - 0.88 * np.maximum(d - r - 8, 0) + lobe[a0:a1, b0:b1] * sm(r + 5, r + 90, d), out=q)
    # and a pinned place low above the water lies in its own open cove, not in a pit
    cove = np.full(sh, 9.0, np.float32)
    for x, z, r, b, kind in P:
        y, c = C.ij(x, z); y, c = y - j0, c - i0
        yi, ci = int(round(y)), int(round(c))
        if not (0 <= yi < sh[0] and 0 <= ci < sh[1]) or old[yi, ci] <= 0.3 or sd[yi, ci] <= 0 or sd[yi, ci] > 380:
            continue
        v = (old[yi, ci] + 1.5) / max(sd[yi, ci], 8)
        if v > slope[yi, ci]:
            continue
        R = int(300 / CELL)
        a0, a1, b0, b1 = max(0, yi - R), min(sh[0], yi + R + 1), max(0, ci - R), min(sh[1], ci + R + 1)
        d = np.hypot(np.arange(a0, a1)[:, None] - y, np.arange(b0, b1)[None, :] - c) * CELL
        q = cove[a0:a1, b0:b1]
        np.minimum(q, v * 1.15 + 5.0 * sm(r + 15, 300, d) ** 1.5, out=q)
    slope = np.minimum(slope, G(cove, 3))
    # geos and buttresses: walls are notched along their joints, braes run in and out
    notch = np.abs(fbm(sh, 120, seed + 3, 3))
    steep = sm(1.0, 3.0, slope)
    d = sd + (steep * (notch - 0.8) * 13 + (1 - steep) * fbm(sh, 260, seed + 13, 4) * 9 * sm(40, 200, sd)) * sm(0, 25, sd)
    bank = (2.0 + 6.0 * np.clip(0.5 + 0.6 * fbm(sh, 260, seed + 4, 3), 0, 1.6)) * (0.4 + 1.4 * e)
    beach = sm(0.1, 0.9, fbm(sh, 800, seed + 6, 2) - 1.2 * e + 0.2) * (1 - tall) * (1 - steep)
    bank = bank * (1 - 0.88 * beach)
    ramp = np.where(d > 0, bank * sm(0, 9, d) + d * slope + 3.0 * np.maximum(d - 55, 0) * steep + 1.0 * np.maximum(d - 130, 0), 0)
    # sheltered water lies in a trough the ice made: a green foot, steepening to about 47 degrees under the brow
    k_ = np.clip(1.0 + 0.24 * fbm(sh, 480, seed + 19, 3), 0.65, 1.4)
    dd = np.maximum(d, 0) * k_
    trough = bank * 0.6 * sm(0, 9, d) + np.where(dd < 171, 0.36 * dd + 0.0021 * dd ** 2, 0.36 * 171 + 0.0021 * 171 ** 2 + 1.08 * (dd - 171))
    trough = softmax(trough * np.minimum(1, G(cove, 6) / 0.9), np.minimum(np.maximum(d, 0) * np.maximum(G(req, 4), 1.9), G(cap_, 1.2)), 12.0)        # the pinned places keep their headland or cove
    ramp = np.where(d > 0, openw * ramp + (1 - openw) * trough, 0)
    low = softmin(Bs, ramp, 10.0)
    B = low + (comp - Bs)
    B = softmin(B, ramp * 1.12 + 1.5, 3.0)
    # ground the survey has under water: moor rising gently from the shore, with its own small relief
    floor = np.minimum(np.maximum(d, 0) * 0.05, 20) + bank * 0.6 * sm(0, 20, d) + (np.abs(fbm(sh, 420, seed + 9, 5)) * 7 - 2) * sm(20, 200, d)
    B = softmax(B, floor, 5.0)
    made = np.clip(sm(3, 25, G(np.abs(B - comp), 4)), 0, 1) * (1 - keepw)              # where the ground is ours, not the survey's
    # -- the pinned places
    B = B + pin_bend(t, P, sh, B, old)
    B = B + (old - B) * keep
    log(f"  coast: walls on {float((slope > 2)[(sd > 0) & (sd < 12)].mean()) * 100:.0f}% of the shore, {float((made > 0.5)[sd > 0].mean()) * 100:.0f}% of the ground reshaped")
    sea = ~((sd > 0) & mine)
    B = np.where(sea, 0, np.maximum(B, 0.35))
    # -- our own ground gets hamrar and rain-cut gullies; the survey's has them already
    sl = np.hypot(*np.gradient(G(B, 3), CELL))
    free = 1 - keepw
    B = benches(B, sh, t["k"] % 9 + 3, sm(0.22, 0.5, sl) * free * sm(8, 30, B) * np.clip(0.30 + 0.60 * made, 0, 0.88))
    B, _ = LD.droplets(B, np.clip(made * free, 0, 1), sea, CELL, 0.22 * (~sea).sum(), seed + 20, erode=0.30, cap=3.0, inertia=0.25, radius=3, life=140)
    # smooth ground would send its water off in ruled lines: moor is never that smooth
    sl = np.hypot(*np.gradient(G(B, 2), CELL))
    B = np.where(sea, B, np.maximum(B + (fbm(sh, 170, seed + 41, 4) * 1.1 + fbm(sh, 38, seed + 42, 2) * 0.3) * free * (1 - sm(0.12, 0.35, sl)) * sm(3, 14, B), 0.35))
    # -- water: the streams join, reach the sea and cut a little bed
    for k in range(2):
        fill, rec, acc, topo = LD.drainage(B, sea)
        dep = fill - B
        lab, n = ndimage.label(dep > 0.3)
        lake = np.zeros(sh, bool)
        if n:
            mx = ndimage.maximum(dep, lab, np.arange(1, n + 1)); ar = ndimage.sum(dep > 0.3, lab, np.arange(1, n + 1)) * CELL ** 2 / 1e4
            ok = np.concatenate([[False], (mx > 4.0) & (ar > 2.0)])
            lake = ok[lab]
        B = np.where((dep > 20) & ~sea & (keep < 0.02), fill - 20 - (dep - 20) * 0.12, B)              # no bottomless tarns
        ha = acc * CELL ** 2 / 1e4
        if k == 0:
            depth = np.minimum(0.8 * np.maximum(ha / 5.0, 0) ** 0.42 * (ha > 4), 5.0) * free * ~lake * sm(0, 4, B)
            cut = depth.copy()
            for q in range(1, 4):                                                      # V sides at about 35 degrees
                cut = np.maximum(cut, ndimage.maximum_filter(cut, 3) - 0.7 * CELL * 0.6)
            B = np.where(sea | lake, B, np.maximum(B - G(cut, 0.8), np.minimum(B, 0.3)))
        A_ = LD.breach(B, rec, topo, sea, lake, np.ones(sh, np.float32) * (1 - keep), 0.012)
        cut = B - A_
        for q in range(14):                                                             # a glen, not a slit
            cut = np.maximum(cut, ndimage.maximum_filter(cut, footprint=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])) - (0.75 + 0.05 * q) * CELL)
        B = np.where(sea, B, np.maximum(np.minimum(A_, B - G(cut, 0.7) * (1 - keep)), 0.3))
    # -- frost on our own slopes: scree at its angle under the walls
    B, scree = LD.talus(B, 0.86 + 3.4 * sm(1.0, 1.6, np.hypot(*np.gradient(B, CELL))), free * made * ~sea, CELL, 10)
    s2 = np.hypot(*np.gradient(B, CELL))
    B = B + (fbm(sh, 60, seed + 31, 3) * 0.35 + fbm(sh, 15, seed + 32, 1) * 0.12) * (1 - sm(0.2, 0.5, s2)) * sm(4, 14, sd) * free * ~lake
    B = B + (old - B) * keep
    # -- the sea floor stays; new water where the shore was planed back, new land where it was filled
    out = np.where(sea, np.minimum(old, np.clip(sd * 0.35, -6, -0.4)), np.maximum(B, 0.3))
    out = np.where((old <= 0) & (sd <= 0), np.minimum(old, -0.05), out)
    out = np.where(keep > 0.999, old, out)
    out = np.where(mine, out, old)
    return out.astype(np.float32), dict(sd=sd, cl=steep, lake=lake, acc=ha, scree=scree, exp=e, keep=keep, made=made)


def load_all():
    H = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16"))
    T, big = isles.tiles(H)
    return H, T, big, constraints.pins()


def main():
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    H, T, big, P = load_all()
    F = json.load(open(fitmod.FIT))
    land8 = H[::8, ::8] > 0
    for t in T:
        n = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        if (names and n not in names) or n not in F or not F[n]["parts"]:
            continue
        t0 = time.time()
        print(n, flush=True)
        f = os.path.join(C.CACHE, f"comp_{n}.npy")
        if not os.path.exists(f) or os.path.getmtime(f) < os.path.getmtime(os.path.join(C.CACHE, f"parts_{n}.npy")):
            A, _ = compose(t, F, H, big, P)
            np.save(f, A)
        out, x = finish(t, np.load(f), H, big, P, land8)
        np.savez(os.path.join(C.CACHE, f"tile_{n}.npz"), h=out, **{k: v.astype(np.float32) if v.dtype != bool else v for k, v in x.items()})
        im = C.shade(out, CELL)
        from PIL import Image
        Image.fromarray(im).save(os.path.join(C.CACHE, f"tile_{n}.png"))
        print(f"  {time.time() - t0:.0f} s, top {out.max():.0f} m", flush=True)


if __name__ == "__main__":
    main()

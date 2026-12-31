"""The large form put right before the rock is laid on it (world.py rock, first step): shape(H, keep) -> H, hard, spires.

 soft pins    perches, viewpoints, cairns, picture stones and landmarks no longer hold their old height: what was a needle under a protected spot goes into
              the ground round it, and the spot keeps its x, z with a new height (world.py places). Buildings, roads, camps, sites and the story stay as they were.
 tame         no summit stands more than LEAST metres over the highest ground on a ring 60 m away, or it is a stack of its own (sea round it): there the land is cut
              down to a skerry and a leaning stack of the kit carries the spot (placements.spires).
 klakkr       the land round Vardvik's plug: a scree and turf apron from the shore up to the saddle; the rock itself is a mesh (cliffs/massif.py, klakkr)."""
import json
import os
import sys

import numpy as np
from scipy import ndimage

import common as C
import constraints
import evolve
from splat import noise

CELL, S, G, sm = C.CELL, C.S, ndimage.gaussian_filter, C.smooth
SOFT = ("perch", "viewpoint", "cairn", "picture_stone", "landmark", "lair_candidate", "path")
LEAST = 12.0
MOVED = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "moved.json")))
# crest of the plug as (x, z) -> how far out its rock meets the ground: west, east (metres)
KL = [(180, -1998, 20, 24), (189, -2020, 36, 48), (197, -2040, 48, 74), (206, -2058, 54, 88), (210, -2082, 56, 86), (212, -2106, 52, 78), (214, -2130, 44, 64), (212, -2152, 34, 46), (206, -2174, 24, 32), (201, -2190, 14, 18)]
ARM = [(186, -2046, 26), (164, -2050, 26), (144, -2046, 23), (127, -2038, 18), (112, -2030, 11)]


def ring(H, J, I, r0=57., r1=66.):
    k = int(r1 / CELL) + 1; yy, xx = np.ogrid[-k:k + 1, -k:k + 1]; d = np.hypot(yy, xx) * CELL
    M = np.full(len(J), -1e9, np.float32)
    for a, b in np.argwhere((d >= r0) & (d <= r1)) - k:
        M = np.maximum(M, H[np.clip(J + a, 0, H.shape[0] - 1), np.clip(I + b, 0, H.shape[1] - 1)])
    return np.maximum(M, 0)


def summits(H, least=15.):
    """summits that stand `least` metres over the highest ground on a ring 60 m away: rows, columns, how much, height of the ring"""
    J, I = np.nonzero((H == ndimage.maximum_filter(H, 9)) & (H > 6)); M = ring(H, J, I); e = H[J, I] - M; o = e > least
    return J[o], I[o], e[o], M[o]


def hard(keep, pins, steep):
    """the protected cells of what must not move"""
    m = np.zeros(keep.shape, bool)
    for x, z, r, b, k in pins:
        if k in SOFT:
            continue
        j, i = C.ij(x, z); a, c = int(round(j)), int(round(i)); r = r + 4; q = int(r / CELL) + 2
        yy, xx = np.ogrid[max(0, a - q):a + q + 1, max(0, c - q):c + q + 1]
        m[max(0, a - q):a + q + 1, max(0, c - q):c + q + 1] |= np.hypot(yy - j, xx - i) * CELL <= r
    return np.where(m, keep, 0).astype(np.float32)


def segd(x, z, L):
    """nearest point of a polyline: distance, values of its other columns there, side (+1 east of a line that runs north), way along it in metres"""
    L = np.asarray(L, float); best = np.full(x.shape, 1e9); V = np.zeros((*x.shape, L.shape[1] - 2)); sd = np.ones(x.shape); al = np.zeros(x.shape); run = 0.
    for a, b in zip(L[:-1], L[1:]):
        e = b[:2] - a[:2]; n = np.hypot(*e); t = np.clip(((x - a[0]) * e[0] + (z - a[1]) * e[1]) / n ** 2, 0, 1)
        dx, dz = x - a[0] - t * e[0], z - a[1] - t * e[1]; d = np.hypot(dx, dz); m = d < best
        best = np.where(m, d, best); V = np.where(m[..., None], a[2:] + t[..., None] * (b[2:] - a[2:]), V); sd = np.where(m, np.sign(-(e[0] * dz - e[1] * dx) + 1e-9), sd); al = np.where(m, run + t * n, al); run += n
    return best, V, sd, al


def klakkr(H, keep):
    """without the plug: one slope from the shore to the saddle through the houses' spots, and what has fallen from the rock heaped against its foot"""
    j0, i0 = (int(v) for v in C.ij(-60., -2340.)); j1, i1 = (int(v) for v in C.ij(470., -1810.))
    h = H[j0:j1, i0:i1].copy(); k = keep[j0:j1, i0:i1] > 0; sea = h <= 0
    ax = lambda a, b: np.arange(a, b) * CELL - S / 2  # noqa: E731
    X, Z = np.meshgrid(ax(i0, i1), ax(j0, j1))
    d, W, side, _ = segd(X, Z, KL); da, wa, _, _ = segd(X, Z, ARM)
    out = np.minimum(d - np.where(side > 0, W[..., 1], W[..., 0]), da - wa[..., 0])                 # metres outside the rock's foot (< 0: under it)
    free = (out < 78 + 20 * noise(X, Z, 120, 401, 2)) & ~sea & ~k
    # (the spike's own spots are gone from `keep`; the lookout and the story's rack stay on their old heights, inside the mesh)
    top = k & (out < 6)
    fix = ~free & ~sea & ~top
    v = np.where(sea, 0., h); v[free | top] = np.nan
    w = ndimage.distance_transform_edt(np.isnan(v), return_distances=False, return_indices=True); f = v[tuple(w)]
    fill = free | top
    for sg in (12, 6, 3, 1.5, .8):                                              # a membrane through shore, saddle and yards
        for _ in range(int(160 / sg)):
            f = np.where(fill, G(f, sg), v)
    f = np.where(np.isnan(f), 0, f)
    nz, n2 = noise(X, Z, 60, 402, 3), noise(X, Z, 24, 403, 2)
    heap = (13 + 6 * nz) * (1 - sm(-6, 74, out)) ** 1.5 + 2.2 * n2 * (1 - sm(20, 80, np.abs(out)))
    f = f + np.where(fill, np.maximum(heap, 0) * sm(0, 45, ndimage.distance_transform_edt(~sea) * CELL), 0)
    f = np.where(fill, np.maximum(G(f, .7), .6), f)
    lim = .74 * CELL                                                            # nothing here lies steeper than scree
    for _ in range(60):
        lo = np.minimum.reduce([np.roll(f, 1, 0), np.roll(f, -1, 0), np.roll(f, 1, 1), np.roll(f, -1, 1)]); f = np.where(fill & (f > lo + lim * 1.35), lo + lim * 1.35, f)
    H = H.copy(); H[j0:j1, i0:i1] = np.where(top, f, np.where(fill, f, h))
    return H


SITE = ("road", "river", "camp", "spot", "pad", "beacon", "boat")                    # and every site: file: the ground of these is as it was


def membrane(H, fill, sgs=(24, 12, 6, 3, 1.5, .8)):
    """the surface a sheet takes that hangs from the edge of the holes"""
    v = np.where(fill, np.nan, H); w = ndimage.distance_transform_edt(fill, return_distances=False, return_indices=True); f = v[tuple(w)]
    for sg in sgs:
        for _ in range(int(200 / sg)):
            f = np.where(fill, G(f, sg), v)
    return f.astype(np.float32)


def tame(H, hd, fixed, log=print):
    out, H, H0 = [], H.copy(), H
    lb, n = ndimage.label(H > 0)
    for turn in range(6):
        J, I, e, M = summits(H, LEAST); n = 0; hole = np.zeros(H.shape, bool)
        for j, i, m in zip(J, I, M):
            top = float(H[j, i])
            if m <= 1.5:                                                         # sea all round it
                if turn == 0 and top > 18:
                    out.append([int(j), int(i), top])
                continue
            q = int(84 / CELL); a, b = slice(max(0, j - q), j + q + 1), slice(max(0, i - q), i + q + 1); h = H[a, b]
            yy, xx = np.ogrid[a.start:a.start + h.shape[0], b.start:b.start + h.shape[1]]; r = np.hypot(yy - j, xx - i) * CELL
            if fixed[a, b][r < 40].any():
                continue
            if top > 260:                                                        # a mountain's own summit may be a peak
                if top - m < 34:
                    continue
                c0 = m - 14.; f = np.where(h > c0, c0 + (h - c0) * (32 + 14.) / (top - c0), h); H[a, b] = np.where(h > 0, h + (np.minimum(f, h) - h) * (1 - sm(56, 82, r)), h)
            else:
                hole[a, b] |= r < 62 + 9 * noise(xx * CELL + 0. * yy, yy * CELL + 0. * xx, 50, 405, 2)
            n += 1
        hole &= (H > 0) & ~fixed
        lb, k = ndimage.label(hole)
        for sl in ndimage.find_objects(lb):                                       # hole by hole, or the sheet would have to be as large as the world
            a, b = (slice(max(0, s.start - 14), s.stop + 14) for s in sl); f = membrane(H[a, b], hole[a, b]); rough = H[a, b] - G(H[a, b], 2.0)
            H[a, b] = np.where(hole[a, b], np.maximum(f + np.clip(rough, -1.5, 1.5), .5), H[a, b])
        log(f"  tame, round {turn}: {n} summits taken down")
        if not n:
            break
    # a yard on a lowered summit goes down with it, level as it was
    ch = np.abs(H - H0) > .3; yd = (hd > 0) & ~fixed; lb, k = ndimage.label(ndimage.binary_dilation(yd, iterations=1)); touched = np.unique(lb[ch & yd])
    for c in touched[touched > 0]:
        sl = ndimage.find_objects(lb == c)[0] if k < 40 else None
        if sl is None:
            j, i = np.nonzero(lb == c); sl = (slice(j.min(), j.max() + 1), slice(i.min(), i.max() + 1))
        a, b = (slice(max(0, s.start - 5), s.stop + 5) for s in sl); me = lb[a, b] == c; core = me & yd[a, b]
        want = H0[a, b] - np.median(H0[a, b][core]) + np.median(H[a, b][core]) if np.ptp(H0[a, b][core]) < 6 else np.full(me.shape, np.median(H[a, b][core]))
        w = 1 - sm(0, 4.5, ndimage.distance_transform_edt(~core)); src = ndimage.distance_transform_edt(~core, return_distances=False, return_indices=True)
        H[a, b] = np.where(H[a, b] > 0, H[a, b] + (want[tuple(src)] - H[a, b]) * w, H[a, b])
    log(f"  {len(touched)} yards let down with their ground")
    # the stacks in the sea: a skerry is left of the land, the kit's stack stands on it
    keepit = []
    for j, i, top in out:
        q = int(66 / CELL); a, b = slice(max(0, j - q), j + q + 1), slice(max(0, i - q), i + q + 1)
        lb, _ = ndimage.label(H[a, b] > 0); me = lb == lb[j - a.start, i - b.start]
        if hd[a, b][me].any() or me.sum() * CELL ** 2 > 9000:
            continue
        w = np.nonzero(me); size = [float(np.ptp(v) + 1) * CELL for v in w]
        x, z = i * CELL - S / 2, j * CELL - S / 2
        H[a, b] = np.where(me, np.minimum(H[a, b], 1.2 + 1.6 * np.abs(noise((xx := np.arange(b.start, b.start + me.shape[1]) * CELL)[None, :] + 0 * me, np.arange(a.start, a.start + me.shape[0])[:, None] * CELL + 0 * me, 30, 404, 2))), H[a, b])
        keepit.append([round(float(x), 1), round(float(z), 1), round(top, 1), 0.0, round(max(size), 1)])
    log(f"  {len(keepit)} stacks in the sea")
    return H, keepit


def hollows(H, hd, log=print):
    """round pits without an outlet, less than 220 m across and no lake in them, are filled to a shallow dish: nothing in this land would have dug them"""
    q = ndimage.grey_closing(H, 41); a = H.copy()
    for _ in range(90):
        a_ = np.maximum(H, ndimage.minimum_filter(q, 3)); d = float(np.abs(q - a_).max()); q = a_
        if d < .02:
            break
    dep = q - H; dep[H <= 0] = 0; lake = np.zeros(H.shape, bool); W = json.load(open(os.path.join(C.OLD, "World.json")))
    for l_ in W["lakes"]:
        j, i = (int(v) for v in C.ij(l_["x0"], l_["z0"])); n = int(l_["n"] * l_["s"] / CELL) + 2; lake[max(0, j - 2):j + n, max(0, i - 2):i + n] = True
    lb, n = ndimage.label(dep > .3); mx = np.r_[0, ndimage.maximum(dep, lb, range(1, n + 1))]; bad = (mx > 5)[lb] & ~lake; w = np.clip(G(bad.astype(np.float32), 1.5) * 2, 0, 1) * (bad > 0) * sm(3, 14, ndimage.distance_transform_edt(~((hd > 0) & ndimage.binary_dilation(bad, iterations=6))) * CELL)
    log(f"  {len(np.unique(lb[bad]))} hollows without a way out filled, deepest {float((dep * bad).max()):.0f} m"); f = H + np.maximum(dep - .6 - .10 * np.minimum(dep, 12), 0) * w; return np.where(bad, G(f, .8) * w + f * (1 - w), f).astype(np.float32)


def shape(H, keep, log=print):
    P = constraints.pins(); steep = None
    hd = hard(keep, P, steep)
    log(f"  protected cells {int((keep > 0).sum())} -> {int((hd > 0).sum())}")
    H = klakkr(H, hd)
    fixed = hard(keep, [p for p in P if p[4] in SITE or p[4].startswith(("site:", "story"))], steep) > 0
    H, st = tame(H, hd, fixed, log); H = hollows(H, hd, log)
    json.dump(st, open(os.path.join(C.CACHE, "skerries.json"), "w"))            # placements.spires puts a stack on each
    return H, hd


def apron(H, ref, hd, log=print):
    """What has come down from the plug: one hollow slope of scree and turf, 38 degrees under the rock and running out to nothing 60 to 100 m on. On the land side it reaches a third of the way up, as on
    Tindholmur's gentle side; on the bay's side the rock's own beds go down to the sea (forms.klakkr_top) and only a little lies between them. ref: the smooth ground before flows and hills."""
    sys.path.append(os.path.join(C.ROOT, "Tools", "Photoreal", "cliffs"))
    import forms
    j0, i0 = (int(v) for v in C.ij(-160., -2420.)); n = 130; sl = np.s_[j0:j0 + n, i0:i0 + n]; h, r = H[sl].copy(), ref[sl].copy(); k = hd[sl] > 0; ax = np.arange(n) * CELL; X, Z = np.meshgrid(i0 * CELL - S / 2 + ax, j0 * CELL - S / 2 + ax)
    d0 = ndimage.distance_transform_edt(~k) * CELL; free = sm(5, 34, d0)
    hump = (np.hypot((X - 262) / 74, (Z + 1972) / 56) < 1 + .12 * noise(X, Z, 50, 615, 2)) & (r > 0) & (d0 > 9); m = membrane(r, hump, (6, 3, 1.5, .8)); r = np.where(hump, m, r); r = np.where((X < 165) & ~k, np.minimum(r, G(h, 1.5) + 2.5), r)      # (an old pinnacle on the shore, too.) the shoulder at the south-east corner stood like a cone against the rock
    gr = lambda x, y: ndimage.map_coordinates(r, [(forms.ORG[1] - np.asarray(y) - Z[0, 0]) / CELL, (np.asarray(x) + forms.ORG[0] - X[0, 0]) / CELL], order=1, mode="nearest")  # noqa: E731
    T, lo, *_ = forms.klakkr_top(gr); t = ndimage.map_coordinates(T, [(X - forms.ORG[0] - lo[0]) / .5, (forms.ORG[1] - Z - lo[1]) / .5], order=1, cval=-99.)
    w = np.arctan2(-(Z + 2070.), X - 212.); wd = np.degrees(w); want = np.interp(wd, [-180, -150, -110, -75, -30, 10, 50, 85, 120, 150, 180], [4, 6, 13, 28, 48, 56, 50, 30, 12, 6, 4])      # how high it reaches, by the way one looks at it: 0 east, 90 north, -90 south
    A = np.clip(want * (1 + .34 * noise(X, Z, 46, 612, 2)), 0, 70); inn = ndimage.binary_opening(t > r + np.maximum(A, np.where(np.abs(wd) > 105, 24, 9))); lb, _ = ndimage.label(inn); inn = lb == np.bincount(lb[lb > 0]).argmax(); d, (jj, ii) = ndimage.distance_transform_edt(~inn, return_indices=True); d = d * CELL
    near = (1 - sm(50, 110, d)) * free; h = h + (r + .8 * noise(X, Z, 26, 611, 3) - h) * near                         # no benches right under it
    e = (inn & ~ndimage.binary_erosion(inn)).astype(float); foot = G(e * (r + A * (r > 3)), 2.2) / np.maximum(G(e, 2.2), 1e-6); foot = G(foot[jj, ii], 2.0); a_ = np.maximum(G(A[jj, ii], 2.0), 4.)
    run = np.clip(d / (2.05 * a_), 0, 1); s0 = foot - .5 * a_ * 0 - np.where(run < 1, a_ * (1.60 * run - .60 * run ** 2), a_ + .55 * (d - 2.05 * a_)) + 1.1 * noise(X, Z, 30, 613, 3) * sm(0, 20, d)
    s0 = np.minimum(s0, h + a_ * (1 - run) ** 1.35 + 1.5)                                                            # it thins out downhill and never fills a valley
    f = np.where(inn, np.minimum(r + G(A, 1.0), t - 4), s0); f = np.where((h > 0) & (f > h), h + (f - h) * free, h); lump = np.clip(f - h, 0, 3) / 3; f = np.where(inn, f, G(f, .9))
    f = f + lump * free * (.7 * noise(X, Z, 14, 614, 2) - 1.6 * np.clip(noise(X + 9, Z, 31, 616, 2) - .25, 0, 1)); out = np.where(k | (h <= 0), h, np.maximum(f, .3)); H = H.copy(); H[sl] = np.where(k, H[sl], out)
    log(f"  scree under the plug: {int((lump > .3).sum() * CELL ** 2)} m2, up to {float((f - h).max()):.0f} m"); return H

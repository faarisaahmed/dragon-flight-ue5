"""What the sea and the frost do to the evolved islands, laid over the finished heights (world.py calls shape() on the whole map).

Wave exposure decides the shore: where the open water is short (voes, sounds, lee sides) the land comes down to a beach that goes on under
the water, with a storm ridge, two raised beaches behind it and a gentle hillside; where the swell arrives the cliffs stay. Then the evenly
ribbed hillsides are calmed in patches, small pits are filled, and gentle ground gets hummocks and hollows.
Footprints (keep) are not touched: the lowered land rises to them in slopes a person can climb."""
import numpy as np
from scipy import ndimage

import common as C
import land as LD
from splat import noise

CELL, G, sm = C.CELL, ndimage.gaussian_filter, C.smooth
# how often and how hard it blows from each of 16 directions (0 = north, clockwise)
WIND = np.array([.8, .6, .5, .45, .45, .5, .6, .8, 1., 1.25, 1.45, 1.55, 1.5, 1.35, 1.15, .95])


def exposure(H, k=8, reach=8000.):
    """0 (landlocked) .. 1 (open ocean) of every point of the sea and the shore, on a grid k times coarser, back at full size."""
    s = H[::k, ::k] <= 0
    n, step = s.shape[0], CELL * k
    m = int(reach / step)
    E = np.zeros(s.shape, np.float32)
    for d in range(16):
        a = d * np.pi / 8
        dx, dy = np.sin(a), -np.cos(a)
        f, on = np.zeros(s.shape, np.float32), s.copy()
        for q in range(1, m, 2):
            oy, ox = int(round(dy * q)), int(round(dx * q))
            sh = np.ones_like(s)
            y0, y1, x0, x1 = max(0, -oy), min(n, n - oy), max(0, -ox), min(n, n - ox)
            sh[y0:y1, x0:x1] = s[y0 + oy:y1 + oy, x0 + ox:x1 + ox]
            on &= sh
            f += on
        E += WIND[d] * np.minimum(f / (m / 2), 1) ** .7
    E /= WIND.sum()
    # the shore takes the value of the water before it
    w = G(s.astype(np.float32), 1.5)
    E = G(np.where(s, E, 0), 1.5) / np.maximum(w, 1e-3)
    i = ndimage.distance_transform_edt(w < .05, return_distances=False, return_indices=True)
    return E[i[0], i[1]]


def up(a, k, sh):
    return np.repeat(np.repeat(a, k, 0), k, 1)[:sh[0], :sh[1]]


def profile(d, wide):
    """height of a sheltered shore d metres inland: beach face, storm ridge, flat, raised beaches at about 5 and 9 m, then the hill."""
    e = d / wide
    z = np.interp(e, [0, 6, 20, 26, 36, 58, 70, 104, 120, 165, 210, 270], [.15, .75, 2.5, 3.3, 2.6, 2.9, 5.0, 5.7, 8.8, 13., 32., 80.])
    return (z + np.maximum(e - 270, 0) * 1.6).astype(np.float32)


def shape(H, keep, tiles, big, log=print):
    E = exposure(H)
    n = C.N
    X = np.arange(n, dtype=np.float32) * CELL - C.S / 2
    H = H.copy()
    stat = np.zeros(4)
    shel = np.zeros(H.shape, np.float32)
    for t in tiles:
        a, b, c, d = t["box"]
        h = H[a:b, c:d]
        mine = (big[a:b, c:d] == t["k"]) & (h > 0)
        if mine.sum() < 300:
            continue
        core = (keep[a:b, c:d] > 0) & (h > 0)
        sea = h <= 0
        XX, ZZ = np.meshgrid(X[c:d], X[a:b])
        e = ndimage.zoom(E[a // 8:(b + 15) // 8, c // 8:(d + 15) // 8], 8, order=1)[a % 8:a % 8 + b - a, c % 8:c % 8 + d - c]
        e = np.pad(e, ((0, max(0, b - a - e.shape[0])), (0, max(0, d - c - e.shape[1]))), mode="edge")
        nz = noise(XX, ZZ, 520, 71, 3)
        # inland the shelter is that of the nearest shore, eased along it
        dist, idx = ndimage.distance_transform_edt(~sea, return_indices=True)
        dist = (dist * CELL).astype(np.float32)
        # what rises behind it: the wall of a fjord stays a wall, however quiet its water; a low rim gives way to the sea sooner
        ring = (dist > 90) & (dist < 190) & ~sea
        wr = G(ring.astype(np.float32), 16)
        hin = G(np.where(ring, h, 0), 16) / np.maximum(wr, 1e-4)
        hin = np.where(wr > 1e-3, hin, 8.)
        s = (1 - sm(0, .12, e + .035 * nz - .19 - .22 * (1 - sm(10, 34, hin)))) * (1 - sm(48, 105, hin + 12 * nz))
        s = G(s[idx[0], idx[1]], 6)
        # the profile, its width alive, its lines broken
        nw = noise(XX, ZZ, 260, 72, 3)
        dd = np.maximum(dist + 2.5 * noise(XX, ZZ, 45, 73, 2) * np.clip(dist / 25, 0, 1) - CELL * .5, 0)
        cap = profile(dd, np.clip(1 + .33 * nw, .5, 1.9)) + .18 * noise(XX, ZZ, 30, 74, 2) * np.clip(dist / 40, 0, 1)
        cap = np.where(sea, 0, cap)
        # up to the footprints: their own height, falling away at 30 to 36 degrees
        top = np.where(core, h + .2, -999).astype(np.float32)
        if core.any():
            r = LD.eikonal(-top, np.full(h.shape, .62, np.float32) + .04 * nw, sea, CELL, 4)
            cap = np.maximum(cap, -r)
        low = np.minimum(h, cap)
        # a full cliff turns into a beach over a hundred metres of coast; in between the hill just leans back
        k = sm(.2, .8, s)
        new = np.where(sea | core, h, h + (low - h) * k)
        # the sea bed before a beach: 4 degrees down to three metres, then as it was
        out = ndimage.distance_transform_edt(sea, return_indices=True)
        do, jo = (out[0] * CELL).astype(np.float32), out[1]
        so = k[jo[0], jo[1]] * (1 - np.clip(G(core.astype(np.float32), 9) * 8, 0, 1))
        bed = -.12 - .068 * np.maximum(do - CELL * .7, 0)
        new = np.where(sea & (do < 70), h + (np.maximum(h, bed) - h) * so * (1 - sm(40, 70, do)), new)
        shel[a:b, c:d] = np.where(mine | sea, np.maximum(shel[a:b, c:d], k), shel[a:b, c:d])
        # the ribs of the flows: calmed in patches, left where the noise says rock
        free = 1 - np.clip(G(core.astype(np.float32), 2.5) * 4, 0, 1)
        q = .55 * sm(-.75, .35, noise(XX, ZZ, 900, 75, 3) + .6 * k) * free * (dist > 60)
        soft = G(new, 3.2)
        new = np.where(sea | core, new, new + (soft - new) * q)
        # pits: only real lakes hold water
        fill = LD.drainage(np.where(sea, np.minimum(new, 0), new), sea)[0]
        lb, m = ndimage.label(fill - new > .15)
        if m:
            ar = np.bincount(lb.ravel()) * CELL ** 2
            pit = (ar < 5200)
            pit[0] = False
            new = np.where(pit[lb] & ~core, fill + .02, new)
        # hummocks, hags and hollows on gentle ground
        sl = np.hypot(*np.gradient(G(new, 1.5), CELL))
        g = (1 - sm(.35, .75, sl)) * sm(28, 70, dist) * free
        am = .35 + .65 * sm(-.7, 1.1, noise(XX, ZZ, 420, 76, 2))
        rel = .32 * noise(XX, ZZ, 34, 77, 2) + .42 * np.abs(noise(XX, ZZ, 62, 78, 2)) - .3 + .5 * noise(XX, ZZ, 130, 79, 2)
        new = new + np.where(sea | core, 0, rel * am * g)
        new = np.where(sea, np.minimum(new, -.1), np.maximum(new, .12))
        H[a:b, c:d] = np.where(mine | sea, new, H[a:b, c:d])
        ed = mine & ndimage.binary_dilation(sea)
        r20 = mine & (dist > 17) & (dist < 24)
        stat += [ed.sum(), (ed & (k > .5)).sum(), r20.sum(), (r20 & (new < 4.5)).sum()]
    log(f"coast: {100 * stat[1] / stat[0]:.0f}% of the shore sheltered; {100 * stat[3] / stat[2]:.0f}% of the land 20 m in lies under 4.5 m")
    return H, shel


def carve(H, keep, rivers):
    """Beds for the streams of World.json: 0.5 to 1.6 m deep, pools and shallows by turns, banks that lean, the water a hand's breadth under
    today's ground. rivers: [{pts: [[x, z, y, w], ...]}]; y is lowered to the water in the bed. Skips the ford's stream (index 117)."""
    D = np.zeros(H.shape, np.float32)
    for k, r in enumerate(rivers):
        if k == 117:
            continue
        p = np.array([q[:4] for q in r["pts"]], float)
        if len(p) < 3:
            continue
        L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))])
        s = np.arange(0, L[-1], 2.)
        x, z, w = (np.interp(s, L, p[:, i]) for i in (0, 1, 3))
        ph = k * 1.7
        meander = (1.2 + .5 * w) * np.sin(s / (9 + 5 * w) + ph) * np.clip(np.minimum(s, L[-1] - s) / 25, 0, 1)
        tx, tz = np.gradient(x), np.gradient(z)
        m = np.maximum(np.hypot(tx, tz), 1e-6)
        x, z = x - tz / m * meander, z + tx / m * meander
        dep = (.45 + .11 * w) * (1 + .55 * np.sin(s / (7 + 2 * w) + ph * 2))          # pool, riffle, pool
        wid = w * (.9 + .35 * np.sin(s / 31. + ph)) / 2 + 1.4
        J, I = (z + C.S / 2) / CELL, (x + C.S / 2) / CELL
        q = np.ceil((wid.max() + 6) / CELL).astype(int)
        for oy in range(-q, q + 1):
            for ox in range(-q, q + 1):
                j, i = np.round(J).astype(int) + oy, np.round(I).astype(int) + ox
                o = (j > 0) & (i > 0) & (j < C.N) & (i < C.N)
                e = np.hypot(j - J, i - I) * CELL
                v = dep * (1 - sm(wid * .5, wid + 4.5, e))
                np.maximum.at(D, (j[o], i[o]), v[o].astype(np.float32))
        r["pts"] = [[round(float(np.interp(l, s, x)), 1), round(float(np.interp(l, s, z)), 1), round(float(q[2] - .55 * np.interp(l, s, dep)), 1), q[3]] for l, q in zip(np.minimum(L, s[-1]), p)]
    free = 1 - np.clip(G((keep > 0).astype(np.float32), 1.2) * 4, 0, 1)
    D *= free * sm(.8, 2.5, H)
    return np.where(H > 0, np.maximum(H - D, .1), H).astype(np.float32)

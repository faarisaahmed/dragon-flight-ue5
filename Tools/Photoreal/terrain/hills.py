"""The form of the gentler hills (15 to 40 degrees), after flows.py has cut the steep ones: shape(H, hd, tiles, big) -> H.   (world.py rock, last step)

 rough     the slope is broken up at 25 to 200 m, by a share of its own steepness, so that water finds ways down it
 water     gullies 2 to 11 m deep every 50 to 150 m: stream power over the lava pile (hard flows hold, their rubbly tops give way), a few short turns
 bands     single flows stand out as steps of 2 to 14 m with a bench on top; uneven spacing, they pinch out, jump at gullies, and break into small crags
 slumps    here and there the turf has come down: a crescent scar of 2 to 6 m with a lumpy tongue below it
Protected ground, flat land, the shore and the steep faces stay as they are."""
import numpy as np
from scipy import ndimage

import common as C
import flows
import land as LD
from splat import noise

CELL, S, G, sm = C.CELL, C.S, ndimage.gaussian_filter, C.smooth
DEEP = 11.0


def bands(seed=71):
    """the flows that show on gentle land: heights in the pile (m) and how strong each is"""
    r = np.random.default_rng(seed); z, e, a = 4., [0.], [0.]
    while z < 1900:
        e.append(z); a.append(float(r.choice([.0, .35, .65, 1.], p=[.18, .27, .30, .25]))); z += float(np.clip(r.lognormal(np.log(17), .75), 5, 75))
    return np.array(e + [2000.]), np.array(a + [0.])


def hardness():
    """erodibility for every half metre... of the pile: 1 in the massive part, 3 in the soft tops"""
    k = np.ones(2100, np.float32)
    for a, b, *_ in flows.pile():
        i = np.arange(max(0, int(a - flows.Z0)), max(0, int(b - flows.Z0))); i = i[i < 2100]
        f = (i + flows.Z0 - a) / (b - a); k[i] = np.where(f > .72, 3.0, .55)
    return k


def one(h0, hd, sea, ds, off, X, Z):
    n0 = np.hypot(*np.gradient(G(np.where(sea, 0, h0), 2.5), CELL))
    free = np.clip(1 - G((hd > 0).astype(np.float32), 2.2) * 2.2, 0, 1) * sm(8, 40, ds)
    w = sm(.11, .27, n0) * (1 - sm(1.5, 2.1, n0)) * free                                   # where this module may work
    h = h0 + free * np.clip(n0, 0, .9) * (7.0 * noise(X + 40 * noise(X, Z, 130, 303, 1), Z, 210, 301, 2) + 5.0 * noise(X, Z + 18 * noise(X, Z, 60, 304, 1), 70, 302, 3)) * (1 - sm(1.5, 2.1, n0))
    h = np.where(sea, h0, np.maximum(h, np.minimum(h0, .5))).astype(np.float32); start = h.copy()
    K = (.0042 * (.35 + .9 * w) * np.clip(1 + .5 * noise(X, Z, 900, 305, 1), .4, 1.7) * (free > .02)).astype(np.float32); tab = hardness()
    for t in range(6):
        fill, rec, acc, topo = LD.drainage(h, sea)
        h = LD.spl_strata(np.maximum(h, np.where(fill - h > 1.5, h, fill)), rec, topo, sea, np.minimum(acc, 6000.), K, off, tab, flows.Z0, .5, CELL, 1.0)
        h, _ = LD.talus(h, np.where(n0 > .9, 9., .82).astype(np.float32), (w * (~sea)).astype(np.float32), CELL, 4, .25)
    cut = np.clip(start - h, 0, None); cut = DEEP * (1 - np.exp(-cut / DEEP)); h = start - cut * np.clip(w * 1.6, 0, 1)
    h = np.where(sea, h0, G(h, .45)).astype(np.float32); cut = G(cut, 1.0)
    # bands
    e, a = bands(); m = np.hypot(*np.gradient(G(np.where(sea, 0, h), 2.0), CELL)); z = h + off + 3.0 * noise(X, Z, 240, 306, 2) + np.where(cut > 2.2, 1.5, 0)
    k = np.clip(np.searchsorted(e, z.ravel(), side="right") - 1, 0, len(e) - 2).reshape(z.shape); lo, T, st = e[k].astype(np.float32), (e[k + 1] - e[k]).astype(np.float32), a[k].astype(np.float32)
    f = np.clip((z - lo) / T, 0, 1); q = noise(X + 733.1 * k, Z - 391.7 * k, 260, 307, 3)
    q2 = noise(X - 311.9 * k, Z + 517.3 * k, 85, 310, 2); rise = np.clip(T * st * np.clip(.08 + .55 * q + .55 * q2, 0, .80), 0, 11.)                             # how much of the flow is one rock step
    run = np.clip(1.15 * CELL * m / T, .04, .5)                                                 # over how little of the way it climbs
    b0 = np.clip(.5 - run / 2 + .18 * noise(X, Z, 45, 308, 2), .02, .9 - run)
    s_ = np.clip((f - b0) / run, 0, 1); add = rise * (s_ - f)                                        # each step runs 50 to 200 m and dies out, no line goes round a hill
    h = h + add * sm(.16, .32, m) * (1 - sm(.95, 1.3, n0)) * free * (1 - .55 * sm(1.5, 5., cut))
    # slumps
    r = np.random.default_rng(int(abs(X[0, 0]) + abs(Z[0, 0])) % 99991); J, I = np.nonzero((n0 > .30) & (n0 < .75) & (free > .9) & (w > .6))
    gy, gx = np.gradient(G(np.where(sea, 0, h0), 5.0), CELL); lump = noise(X, Z, 13, 309, 2)
    for p in (r.choice(len(J), min(len(J), int(len(J) * CELL ** 2 / 1e6 * 9)), replace=False) if len(J) else []):
        j, i = J[p], I[p]; L = float(r.uniform(22, 62)); g = np.hypot(gx[j, i], gy[j, i]); dx, dz = -gx[j, i] / g, -gy[j, i] / g; q = int(3.4 * L / CELL)
        A, B = slice(max(0, j - q), j + q + 1), slice(max(0, i - q), i + q + 1); x, y = X[A, B] - X[j, i], Z[A, B] - Z[j, i]; u, v = (x * dx + y * dz) / L, (-x * dz + y * dx) / L + .12 * lump[A, B]
        v = v * (1 + .35 * np.clip(u, -.5, 2)); D = float(np.clip(L * .11, 2, 6)) * r.uniform(.7, 1.)
        scar = (1 - sm(.75, 1.0, np.hypot(u * .85, v))) * (1 - sm(.1, .9, u)); toe = np.exp(-((u - 1.35) / .55) ** 2 - (v / .75) ** 4)
        h[A, B] += (-D * scar + D * (.55 + .28 * lump[A, B]) * toe) * w[A, B]
    h = np.where(sea, h0, np.maximum(h, np.minimum(h0, .4)))
    return np.where(hd > 0, h0, h).astype(np.float32)


def shape(H, hd, tiles, big, log=print):
    H = H.copy(); ax = np.arange(C.N, dtype=np.float32) * CELL - S / 2; dsea = ndimage.distance_transform_edt(H > 0).astype(np.float32) * CELL; ch = 0
    for t in tiles:
        a, b, c, d = t["box"]; mine = big[a:b, c:d] == t["k"]; h0 = H[a:b, c:d]; sea = (h0 <= 0) | ~mine
        if (~sea).sum() < 300:
            continue
        X, Z = np.meshgrid(ax[c:d], ax[a:b]); ds = dsea[a:b, c:d]; off = flows.offset(X, Z, G(np.minimum(ds, 1200), 6)).astype(np.float32)
        o = one(h0, hd[a:b, c:d], sea, ds, off, X, Z); ch += int((np.abs(o - h0) > 1).sum()); H[a:b, c:d] = np.where(sea, h0, o)
    log(f"hills: {ch * CELL ** 2 / 1e6:.1f} km2 changed by more than a metre")
    return H

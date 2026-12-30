"""The rock of the steep land: one pile of lava flows under the whole archipelago, and the form it gives every steep slope.

    python3 flows.py            the strata table and the strata map the material reads -> Data/Photoreal/World/Strata_LUT.png, Strata_Offset_1024.png
    shape(H, keep, tiles, big)  called by world.py on the finished heights

 height in the pile = metres above the sea + offset(x, z).  The offset is a slow warp of the whole pile (dips of 1 to 4 degrees), nought along the
 outer shore, so there the flows of the cliff kit (kit.py, LAVA) go on into the land beside and above them.

 1  inland faces steeper than about 50 degrees are cut back to what eroded lava stands at; on the open coast a wall as high as the kit, then a shelf
 2  gullies and buttresses with fans at their feet: measured on Kalsoy and Kunoy (gills.py), laid along the hillside
 3  every flow a rock step with a bench on top; the benches pinch out; the steeper the side, the fewer of them are left
 4  scree cones under the faces"""
import json
import os

import numpy as np
from scipy import ndimage

import common as C
import land as LD
from splat import noise

CELL, S, G, sm = C.CELL, C.S, ndimage.gaussian_filter, C.smooth
Z0, ZN, DZ = -128.0, 4096, 0.5                                # the table: 4096 steps of half a metre from -128 m
KIT = [(10., "Jointed", .92, .1, 1.0), (27., "Sheet", 1.10, 0., .5), (35., "Block", .92, .3, 1.4), (53., "Jointed", 1.02, .45, .8), (62., "Ledge", .95, .05, .6), (80., "Sheet", 1., .25, .0), (94., "Block", .95, .3, .7)]
# rock of the exposure -> which scan leads (weights in the table's channels)
SCAN = {"Jointed": 0., "Sheet": .5, "Block": 1., "Ledge": 1.}


def pile(seed=17):
    """[(foot, top, set, tone, mauve, tuff on top in metres)] from -128 m to 1920 m; 0 to 94 m is the pile of the cliff kit"""
    r = np.random.default_rng(seed)
    out, z = [], Z0
    while z < -12:
        t = min(z + r.uniform(12, 26), 0.) if z < -30 else 0.
        out.append((z, t, "Block", .95, .2, .5)); z = t
    for t, k, tone, mv, tf in KIT:
        out.append((z, t, k, tone, mv, tf)); z = t
    last = "Block"
    while z < Z0 + ZN * DZ:
        T = float(np.clip(r.lognormal(np.log(20), .52), 8, 48))
        k = str(r.choice([q for q in ("Jointed", "Sheet", "Block", "Jointed") if q != last])); last = k
        out.append((z, z + T, k, float(r.uniform(.84, 1.14)), float(r.uniform(0, .5)), float(r.choice([0, .4, .7, 1.1, 1.8], p=[.25, .25, .25, .15, .1])))); z += T
    return out


def edges():
    """the contacts, and the ones a steeper side still shows: flows taken together until they are 34 and 66 m thick (each list is part of the one before)"""
    P = pile()
    out = [np.array([q[0] for q in P] + [P[-1][1]])]
    for least in (34, 66):
        e = [out[-1][0]]
        for q in out[-1][1:]:
            if q - e[-1] >= least:
                e.append(q)
        out.append(np.array(e))
    return out


def offset(X, Z, dsea):
    """metres to add to a height to find its place in the pile"""
    return (26 * noise(X, Z, 5200, 201, 1) + 7 * noise(X, Z, 1900, 202, 1)) * sm(90, 800, dsea)


_D = None


def gills(rel, X, Z, ang, w0, scale, salt=0.0):
    """how far (in units of its own spread) the real side stands back at this place: looked up by the way along the slope and the height over its foot.
    The hillside may face anywhere: twelve bearings, each with its own stretch of coast, faded into each other. ang = bearing of the way out."""
    global _D
    if _D is None:
        _D = np.load(os.path.join(C.CACHE, "gills.npz"))
    d, z0 = _D["d"], float(_D["rel"][0])
    out, tot = np.zeros(X.shape, np.float32), np.zeros(X.shape, np.float32)
    J = np.nonzero(w0.ravel() > .01)[0]
    bend = (22 * noise(X, Z, 260, 216, 2)).ravel()[J]                       # no gully runs as straight as a ruler
    x, z, a, r = X.ravel()[J], Z.ravel()[J], ang.ravel()[J], rel.ravel()[J]
    o, t = np.zeros(len(J), np.float32), np.zeros(len(J), np.float32)
    for k in range(12):
        b = k * np.pi / 6
        w = np.maximum(np.cos(a - b), 0) ** 24
        m = w > .02
        if not m.any():
            continue
        s = (x[m] * -np.sin(b) + z[m] * np.cos(b) + bend[m]) / scale / 4. + 131.7 * k + salt
        s = np.mod(s, d.shape[0])
        v = ndimage.map_coordinates(np.concatenate([d, d[:2]]), [s, np.clip((r[m] / scale - z0) / 2., 0, d.shape[1] - 1)], order=1, mode="nearest")
        o[m] += v * w[m]; t[m] += w[m]
    o /= np.maximum(t, 1e-6)
    out.ravel()[J] = o
    return out


def feet(h, steep):
    """for every cell of a steep side the height of the gentle ground one comes to by going straight down"""
    n = h.shape
    p = np.pad(h, 1, mode="edge")
    best, rec = np.zeros(n, np.float32), np.arange(h.size).reshape(n)
    idx = np.arange(h.size).reshape(n)
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            if a or b:
                g = (h - p[1 + a:n[0] + 1 + a, 1 + b:n[1] + 1 + b]) / np.hypot(a, b)
                j = np.clip(np.arange(n[0]) + a, 0, n[0] - 1)[:, None] * n[1] + np.clip(np.arange(n[1]) + b, 0, n[1] - 1)[None, :]
                m = g > best
                best = np.where(m, g, best); rec = np.where(m, j, rec)
    rec = np.where(steep, rec, idx).ravel()
    for _ in range(11):
        rec = rec[rec]
    return h.ravel()[rec].reshape(n)


def steps(h, off, m, edges, X, Z, seed, amount):
    """rock steps with benches: heights of a smooth side -> of a stepped one. m = its slope there"""
    z = h + off
    k = np.clip(np.searchsorted(edges, z.ravel(), side="right") - 1, 0, len(edges) - 2).reshape(z.shape)
    a, T = edges[k].astype(np.float32), (edges[k + 1] - edges[k]).astype(np.float32)
    f = np.clip((z - a) / T, 0, 1)
    run = T / np.maximum(m, .3)
    w = np.clip(1 - 6.5 / run, .36, .72)                                    # the step is as sheer as a cell allows; what is left of the way is bench
    c = np.clip(.60 * w * run / T, .06, .45)                                 # a green ledge lies at 31 degrees at most
    g = np.where(f < w, c * f / w, c + (1 - c) * (f - w) / (1 - w))
    # benches pinch out: each flow has its own strong and weak stretches
    q = noise(X + 911.3 * k, Z - 517.7 * k, 340, seed, 2)
    return (h + (g - f) * T * amount * np.clip(np.where(m < 1.5, .74, .95) + .62 * q, 0, 1.0)).astype(np.float32)


def shape(H, keep, tiles, big, expo, log=print):
    """expo: 0 in the voes .. 1 on the open sea, on every eighth cell (coast.exposure)"""
    E = edges()
    H = H.copy(); OFF = np.zeros(H.shape, np.float32)
    ax = np.arange(C.N, dtype=np.float32) * CELL - S / 2
    dsea = ndimage.distance_transform_edt(H > 0).astype(np.float32) * CELL
    changed, TOR = 0, []
    for t in tiles:
        a, b, c, d = t["box"]
        mine = big[a:b, c:d] == t["k"]
        h0 = H[a:b, c:d]
        if (mine & (h0 > 0)).sum() < 300:
            continue
        X, Z = np.meshgrid(ax[c:d], ax[a:b])
        ds = dsea[a:b, c:d]
        out, off = side(h0, keep[a:b, c:d], ds, fine(expo, a, b, c, d), X, Z, E)
        m = mine & (h0 > 0)
        changed += int((np.abs(out - h0)[m] > 1).sum())
        for j, i, top, low in tors(h0, (keep[a:b, c:d] > 0) & m)[0]:
            TOR.append([round(float(X[j, i]), 1), round(float(Z[j, i]), 1), round(top, 2), round(low, 1)])
        H[a:b, c:d] = np.where(m, out, h0)
        OFF[a:b, c:d] = np.where(mine, off, OFF[a:b, c:d])
    json.dump(TOR, open(os.path.join(C.CACHE, "tors.json"), "w"))
    log(f"flows: {len(TOR)} lone spires; {changed * CELL ** 2 / 1e6:.1f} km2 of steep land given its rock")
    return H


def tors(h, core, least=20.):
    """protected spots of a few cells, `least` metres or more over the ground 40 m round about: [(row, col, height, ground)], and the mask round them"""
    lb, n = ndimage.label(core & (h > 5), np.ones((3, 3)))
    out, near = [], np.zeros(h.shape, bool)
    for k, (sl, ar) in enumerate(zip(ndimage.find_objects(lb), np.bincount(lb.ravel(), minlength=n + 1)[1:]), 1):
        if ar > 9:
            continue
        j, i = (sl[0].start + sl[0].stop - 1) // 2, (sl[1].start + sl[1].stop - 1) // 2
        a, b = max(0, j - 9), max(0, i - 9)
        w = h[a:j + 10, b:i + 10]; yy, xx = np.ogrid[a:a + w.shape[0], b:b + w.shape[1]]
        d = np.hypot(yy - j, xx - i)
        ring = w[(d > 5.5) & (d < 8.5)]
        top = float(h[sl][lb[sl] == k].max())
        by = w[(d > 2.4) & (d < 4.2)]
        if len(ring) and top - np.percentile(np.maximum(ring, 0), 70) > least and top - np.percentile(by, 90) > 6:
            out.append((j, i, top, float(np.percentile(np.maximum(ring, 0), 25))))
            near[a:j + 10, b:i + 10] |= d < 7
    return out, near


def buttes(h, core, least=45.):
    """protected summits, 30 to 110 m across, that stand `least` metres or more over the ground beside them: dicts (cells, top, middle, axis, size in metres), and the mask round them"""
    lb, n = ndimage.label(ndimage.binary_closing(np.pad(core & (h > 30), 3), np.ones((3, 3)), 2)[3:-3, 3:-3], np.ones((3, 3)))
    out, near = [], np.zeros(h.shape, bool)
    for k, (sl, ar) in enumerate(zip(ndimage.find_objects(lb), np.bincount(lb.ravel(), minlength=n + 1)[1:]), 1):
        if not 14 <= ar <= 420:
            continue
        a, b = max(0, sl[0].start - 9), max(0, sl[1].start - 9)
        w = h[a:sl[0].stop + 9, b:sl[1].stop + 9]; me = lb[a:sl[0].stop + 9, b:sl[1].stop + 9] == k
        d = ndimage.distance_transform_edt(~me); ring = (d > 5) & (d < 8.5)
        top = float(np.median(w[me]))
        if not ring.any() or top - np.percentile(np.maximum(w[ring], 0), 75) < least:
            continue
        j, i = np.nonzero(me & (w > top - 12))
        if len(j) < 12:
            continue
        q = np.stack([i, j], 1).astype(float); mid = q.mean(0); ax = np.linalg.svd(q - mid, full_matrices=False)[2]; p = (q - mid) @ ax.T
        size = (np.ptp(p, 0) + 1) * CELL
        if size[0] > 125:
            continue
        mid = mid + ((p.max(0) + p.min(0)) / 2) @ ax
        out.append(dict(top=top, j=mid[1] + a, i=mid[0] + b, ax=(float(ax[0][0]), float(ax[0][1])), size=(float(size[0]), float(size[1]))))
        near[a:sl[0].stop + 9, b:sl[1].stop + 9] |= d < 7
    return out, near


def fine(e, a, b, c, d):
    return ndimage.map_coordinates(e.astype(np.float32), np.meshgrid(np.arange(a, b) / 8., np.arange(c, d) / 8., indexing="ij"), order=1, mode="nearest").astype(np.float32)


def side(h0, keep, ds, ex, X, Z, E, dump=None):
    sea = h0 <= 0
    core = (keep > 0) & ~sea
    off = offset(X, Z, G(np.minimum(ds, 1200), 6))
    # -- the ground without its old flutes and knobs, where it is steep
    s0 = np.hypot(*np.gradient(G(h0, 2.0), CELL))
    st = G(sm(.55, .95, s0), 2.0)
    base = np.where(sea, 0, h0)
    land = G((~sea).astype(np.float32), 3.0)
    soft = G(base, 3.0) / np.maximum(land, .3)
    h = np.where(sea, h0, h0 + (soft - h0) * st * sm(16, 45, ds)).astype(np.float32)
    # a lone protected spot on a cone of its own: the cone goes, the spot stands on a stack (placements.spires)
    spire = np.zeros(h.shape, bool)
    if core.any():
        spire = tors(h0, core)[1]
        if spire.any():
            w = 1 - sm(0, 6, ndimage.distance_transform_edt(~spire).astype(np.float32))
            low = G(ndimage.grey_opening(np.where(sea, 0, h), (21, 21)), 2.0) + 1.5
            h = np.where(sea, h0, h + np.minimum(low - h, 0) * w).astype(np.float32)
        spire = spire | buttes(h0, core)[1]
    # -- 1 cut back. Sources: the sea; gentle ground; the brow of the sea wall
    n1, n2 = noise(X, Z, 620, 211, 2), noise(X, Z, 170, 212, 2)
    lim = np.clip(1.16 + .20 * n1 + .16 * n2, .82, 1.75).astype(np.float32)
    open_ = sm(.20, .42, ex + .05 * n1)
    cap = np.clip(58 + 20 * noise(X, Z, 480, 213, 2), 18, 86)                    # how high the wall of an open coast stands before the ground leans back
    cap = np.where(open_ > .5, cap, np.clip(10 + 26 * open_ + 5 * n2, 6, 40)).astype(np.float32)
    ring = (ds > 20) & (ds < 31) & ~sea
    gentle = (np.hypot(*np.gradient(G(h, 3), CELL)) < .62) & (ds > 31)
    B = np.full(h.shape, 1e9, np.float32)
    B[ring] = np.minimum(h, cap)[ring]
    B[gentle] = h[gentle]
    front = (ds <= 20)
    g = LD.eikonal(B, lim, front, CELL, 3)
    cut = np.where(front & ~sea, np.minimum(h, cap * np.clip(ds / 17, .25, 1.)), np.minimum(h, g))
    # a protected place holds the rock under it
    top = np.where(core, h0, -1e9).astype(np.float32)
    if core.any():
        r = LD.eikonal(-top, np.where(spire, 6., np.clip(2.1 + .7 * n2 + .4 * n1, 1.3, 3.6)).astype(np.float32), sea, CELL, 3)
        cut = np.maximum(cut, np.minimum(h0, -r))
    h = np.where(sea, h0, G(cut, .8) * st + cut * (1 - st)).astype(np.float32)
    # a single protected spot left standing on gentle ground gets a knoll to stand on, not a spike
    med = ndimage.median_filter(h, 9)
    lone = core & (h0 - med > 2.5) & (h0 - med < 26) & (np.hypot(*np.gradient(G(med, 4), CELL)) < .8)
    if lone.any():
        lift = np.where(lone, med - h0, 0).astype(np.float32)                  # as much as it stands out, less with every metre away from it
        r = LD.eikonal(np.where(lone, lift, 1e9).astype(np.float32), np.clip(.40 + .10 * n2, .25, .6).astype(np.float32), sea, CELL, 2)
        w = med + np.clip(-r, 0, None) - h
        h = np.where((r < 0) & (w > 0) & ~sea, h + w * sm(0, 3, w), h).astype(np.float32)
    if dump is not None:
        dump["cut"] = h.copy()
    # -- 2 gullies: the ground is drawn in or pushed out, along its own fall
    hs = G(np.where(sea, 0, h), 5.0)
    gy, gx = np.gradient(hs, CELL)
    m = np.hypot(gx, gy)
    w = sm(.58, .95, m) * sm(14, 50, ds)
    foot = G(feet(np.where(sea, 0, h), m > .52), 2.5)
    ang = np.arctan2(-gy, -gx)                                                # the way out: (cos, sin) in (x, z)
    rel = h - foot
    big_ = np.clip(.42 + .13 * noise(X, Z, 900, 215, 1), .28, .60)
    D = gills(rel, X, Z, ang, w, .45) * 12.0 * (big_ / .45) * np.clip(.75 + .55 * noise(X, Z, 780, 217, 2), .12, 1.35)
    D2 = gills(rel, X, Z, ang, w, .19, 57.0) * 3.0 * sm(.8, 1.2, m)
    D = D * sm(4, 30, rel) * (.55 + .45 * sm(.7, 1.1, m)) + D2 * sm(3, 14, rel)
    inx, iny = gx / np.maximum(m, 1e-3), gy / np.maximum(m, 1e-3)             # up the slope
    v = np.clip(-D, -26, 20) * w                                              # stands back (+D): takes the height from further down
    held = (core & ~lone).astype(np.float32)
    free = np.clip(1 - np.clip(G(held, 2.6) * 4, 0, 1), 0, 1)
    v = G(v * free, .6)
    jj, ii = np.meshgrid(np.arange(h.shape[0], dtype=np.float32), np.arange(h.shape[1], dtype=np.float32), indexing="ij")
    wv = ndimage.map_coordinates(np.where(sea, 0, h), [jj + iny * v / CELL, ii + inx * v / CELL], order=1, mode="nearest")
    h = np.where(sea, h0, np.maximum(wv, .3)).astype(np.float32)
    if dump is not None:
        dump["gully"] = h.copy()
    # -- 3 flows
    m = np.hypot(*np.gradient(G(np.where(sea, 0, h), 2.2), CELL))
    am = sm(.34, .62, m) * sm(24, 60, ds)
    q1, q2 = 1 - sm(1.25, 1.75, m), sm(2.3, 3.1, m)
    a_ = [steps(h, off, m, e, X, Z, 221, am) for e in E]
    h = a_[0] * q1 + a_[1] * (1 - q1) * (1 - q2) + a_[2] * (1 - q1) * q2
    # -- 4 what has fallen
    h = scree(h, sea, noise(X, Z, 120, 231, 2))
    h = np.where(sea, h0, np.maximum(h, .3))
    out = np.where(core, h0, h0 + (h - h0) * free)
    # beside a lone spot the ground comes up to it
    out = np.where(core, out, np.maximum(out, np.where(ndimage.binary_dilation(lone, np.ones((3, 3))), ndimage.maximum_filter(np.where(lone, h0, 0), 3) - 2.2, -1e9)))
    return np.where(sea, h0, out).astype(np.float32), off.astype(np.float32)


def scree(h, sea, nz):
    """cones at 32 to 35 degrees against the foot of the faces, biggest where a gully empties"""
    s = np.hypot(*np.gradient(h, CELL))
    lo = ndimage.minimum_filter(h, 5)
    drop = ndimage.maximum_filter(np.where((s > 1.1) & ~sea, h - lo, 0), 5)
    hollow = sm(-.2, 2.0, G(h, 5) - h + .7 * nz)
    top = lo + np.clip(.45 * drop * hollow, 0, 15)
    B = np.where((s > 1.1) & (drop > 12) & ~sea, -top, 1e9).astype(np.float32)
    g = LD.eikonal(B, np.full(h.shape, .65, np.float32), sea, CELL, 2)
    add = np.clip(np.where(g < 5e8, -g, -1e9) - h, 0, 9) * (s < 1.25)
    return np.where(sea, h, h + G(add, .7) * (add > 0)).astype(np.float32)


def table():
    """Strata_LUT.png, 4096 x 4, 8 bit, one texel = half a metre of the pile from -128 m up; R = scan (0 jointed, 128 sheet, 255 block), G = tone (0.5 + value),
    B = mauve, A = place in the flow: 0 at its foot .. 200 at the top of the massive part, up to 230 its rubbly top, 255 = red tuff"""
    from PIL import Image
    z = Z0 + (np.arange(ZN) + .5) * DZ
    o = np.zeros((ZN, 4), np.float32)
    for a, b, k, tone, mv, tf in pile():
        m = (z >= a) & (z < b)
        f = (z[m] - a) / (b - a)
        rub = min(.30, 3.5 / (b - a))
        o[m, 0] = SCAN[k]; o[m, 1] = tone - .5; o[m, 2] = mv
        o[m, 3] = np.where(f < 1 - rub, f / (1 - rub) * 200, 230) / 255
        if tf:
            o[m & (z >= b - tf), 3] = 1.
    im = (np.clip(o, 0, 1) * 255 + .5).astype(np.uint8)
    Image.fromarray(np.repeat(im[None], 4, 0)).save(os.path.join(C.OUT, "Strata_LUT.png"))
    H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16"))
    ds = ndimage.distance_transform_edt(H > 0)[::8, ::8].astype(np.float32) * CELL
    n = 1024
    c = (np.arange(n) + .5) / n * S - S / 2
    X, Z = np.meshgrid(c.astype(np.float32), c.astype(np.float32))
    g = (c + S / 2) / CELL / 8
    d = ndimage.map_coordinates(G(np.minimum(ds, 1200), .75), np.meshgrid(g, g, indexing="ij"), order=1, mode="nearest")
    v = offset(X, Z, d)
    Image.fromarray(np.clip(v * 256 + 32768, 0, 65535).astype(np.uint16)).save(os.path.join(C.OUT, "Strata_Offset_1024.png"))
    json.dump(dict(lut=dict(z0=Z0, step=DZ, n=ZN), flows=[[round(q[0], 1), round(q[1], 1), q[2], round(q[3], 2), round(q[4], 2), q[5]] for q in pile()]), open(os.path.join(C.CACHE, "flows.json"), "w"))
    print("strata table and offset map:", round(float(v.min())), "to", round(float(v.max())), "m")


if __name__ == "__main__":
    table()

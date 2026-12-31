"""The maps of the low land, from the shape of the finished height map.   bl.py --cmd python3 lowmaps.py [cover] [lines] [stones]

World/Cover_A_4096.png  R heath, G bog, B stony (fell field, scree, gravel), A snow (0.5 = the edge of a drift)
World/Cover_B_4096.png  R peat hags, G home field, B freshness of the turf, A wet
World/Lines_8192.png    R metres to the middle of the nearest stream or drain, with a sign for its side (128 = 0, 8 steps a metre), G the same without sign (16 a metre),
                        B its half width (32 a metre), A metres to the nearest sheep track, signed as R (its own unsigned distance is |A|: tracks are thin and may break)
World/field_placements.json   field walls, outcrops and boulders of the low land, rows as in stone_placements.json"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import common as C
import land as LD
import splat
import waters as WT

Image.MAX_IMAGE_PIXELS = None
sm, G, S, N, CELL = C.smooth, ndimage.gaussian_filter, C.S, C.N, C.CELL
O = lambda f: os.path.join(C.OUT, f)  # noqa: E731
NOTE = lambda *a: print(*a, flush=True)  # noqa: E731


def grid(n):
    c = ((np.arange(n) + .5) / n * S - S / 2).astype(np.float32)
    return np.meshgrid(c, c)


def to(a, n, order=1):
    g = (np.arange(n) + .5) / n * (a.shape[0] - 1)
    out = np.empty((n, n), np.float32)
    for k in range(0, n, 512):
        out[k:k + 512] = ndimage.map_coordinates(a, np.meshgrid(g[k:k + 512], g, indexing="ij"), order=order, mode="nearest")
    return out


def save(path, *ch):
    Image.fromarray((np.clip(np.stack(ch, 2), 0, 1) * 255 + .5).astype(np.uint8)).save(path)


# ------------------------------------------------------------------------------------------------------------------------ home fields
def fields_(H, slope):
    """the wall round each village's grass: outwards from the middle until the ground is too steep, too high or the sea; -> list of (centre, ring of points, seaward flags)"""
    out = []
    J = json.load(open(O("Settlements.json")))["settlements"]; V_ = json.load(open(O("World.json")))["village"]
    s2 = G(slope, 3)
    for k, s in enumerate(J):
        if s["type"] == "camp" or s["id"].startswith(("camp", "works")):
            continue
        rng = np.random.default_rng(100 + k)
        P = np.array([(V_[p]["x"], V_[p]["z"]) for p in s["plots"]] + [(s["x"], s["z"])], float)
        c = P.mean(0); h0 = float(H[tuple(int(q) for q in C.ij(*c))])
        th = np.linspace(0, 2 * np.pi, 144, endpoint=False)
        build = max(np.percentile(np.hypot(*(P - c).T), 85), 60)
        R, sea = np.zeros(144), np.zeros(144, bool)
        want = (build + 90 + 60 * np.interp(th, np.linspace(0, 2 * np.pi, 9), np.r_[(w := rng.uniform(0, 2.4, 8)), w[0]]))
        for a, t in enumerate(th):
            for r in np.arange(20, want[a], 5.):
                j, i = C.ij(c[0] + r * np.cos(t), c[1] + r * np.sin(t)); j, i = int(j), int(i)
                if H[j, i] < 2.2:
                    sea[a] = True; break
                if r > build * .5 and (s2[j, i] > .52 or H[j, i] > h0 + 75):
                    break
            R[a] = r
        R = ndimage.gaussian_filter1d(ndimage.percentile_filter(R, 35, 7, mode="wrap"), 1.6, mode="wrap")
        ring = np.stack([c[0] + R * np.cos(th), c[1] + R * np.sin(th)], 1)
        out.append((c, ring, sea))
    return out


def infield(H, slope, n=4096):
    from PIL import ImageDraw
    im = Image.new("L", (n, n), 0); d = ImageDraw.Draw(im)
    F = fields_(H, slope)
    for _, r, _ in F:
        d.polygon([((x + S / 2) / S * n, (z + S / 2) / S * n) for x, z in r], fill=255)
    return G(np.asarray(im, np.float32) / 255, .6), F


# ------------------------------------------------------------------------------------------------------------------------ cover
def cover():
    n = 4096; cell = S / n
    H8 = C.read_r16(O("Heightmap_8129.r16"))
    h = to(H8, n); X, Z = grid(n)
    gy, gx = np.gradient(h, cell); s = np.hypot(gx, gy)
    ha = to(ndimage.maximum_filter(np.load(os.path.join(C.CACHE, "flow_ha.npy")), 3), n)
    land = h > 0
    sd = (ndimage.distance_transform_edt(land) - ndimage.distance_transform_edt(~land)).astype(np.float32) * cell
    m1 = np.asarray(Image.open(O("Masks_4096.png")).convert("RGBA")).astype(np.float32) / 255
    m3 = np.asarray(Image.open(O("Masks3_4096.png")).convert("RGBA")).astype(np.float32) / 255
    n1, n2, n3 = splat.noise(X, Z, 640, 1), splat.noise(X, Z, 150, 2), splat.noise(X, Z, 34, 3, 2)
    hol = G(h, 2.2) - h; wide = G(h, 7) - h                                   # + in hollows, metres
    snowl, cold = splat.snowline(X, Z)
    gentle = 1 - sm(.16, .42, s)
    # water in the soil: what runs in from above over what the slope takes away, and the hollows
    twi = np.log(np.maximum(G(np.minimum(ha, 60), .8), .02) / np.maximum(G(s, 1), .03))
    wet = np.clip(.5 * sm(.6, 4.6, twi) + .55 * sm(.25, 2.2, wide) * gentle + .35 * sm(.1, .8, hol) - .15 * sm(.3, 1.5, -wide), 0, 1)
    home, _ = infield(H8, np.hypot(*np.gradient(H8, CELL)), n)
    home = home * (1 - .85 * sm(.26, .46, s))                                       # the manured, even green lies on the flat by the houses; the brae behind them is sheep land
    n4 = splat.noise(X + 25 * n3, Z, 78, 7, 3)
    flush = sm(.12, .7, G(np.minimum(ha, 4), .7)) * sm(.16, .32, s) * (1 - sm(.8, 1.05, s)) * sm(-.25, .5, n2 + .4 * n4)      # wet streaks down the slopes below a spring: moss green and dark rush
    rib = sm(.12, .75, h - G(h, 2.6)) * sm(.2, .4, s) * (1 - sm(.85, 1.05, s))                                          # dry convex ribs and the brows of slips: bleached, thin, stones through the turf
    high = sm(.42, .95, (h + 45 * n1 + 25 * n2) / snowl)
    shore = 1 - sm(20, 190, sd)
    # heath on dry, poor, gentle ground away from the salt; bog where it stays wet and flat; stones on the tops, under the walls and in the gullies
    heath = np.clip(.40 + .20 * n1 + .16 * n2 + .22 * sm(.2, 1.6, -wide) - .75 * wet - .42 * shore - .30 * sm(.45, .8, s) + .30 * sm(60, 260, h) - .35 * high + .35 * m3[..., 2], 0, 1) * (1 - home)
    bog = np.clip(1.5 * (wet - .42) + .16 * n2 + .4 * m3[..., 2], 0, 1) * (1 - sm(.13, .30, s)) * (1 - home) * (1 - .5 * shore) * (1 - .7 * high)
    foot = np.clip(G(sm(.95, 1.3, s), 3.5) * 2.2, 0, 1) * (1 - sm(1.0, 1.25, s))
    stony = np.clip(.80 * high * (.65 + .5 * sm(-.6, .9, n2 + .5 * n3)) + .75 * foot * sm(-.5, .8, n2 + .6 * n3) + .7 * sm(3, 12, ha) * sm(.34, .6, s) + .5 * sm(.75, 1.05, s) * sm(-.2, 1, n2)
                    + .55 * m3[..., 1] + .25 * sm(.8, 2.4, -wide) * sm(-.3, .8, n2), 0, 1) * (1 - home)
    heath = np.clip(heath + (.42 * sm(.0, .8, n4 + .3 * n2) * rib - .5 * flush) * (1 - home), 0, 1); stony = np.clip(stony + (.55 * rib * sm(.1, .9, n3 + .4 * n4) - .25 * flush) * (1 - home), 0, 1); bog = np.clip(bog + .35 * flush * (1 - sm(.35, .6, s)) * (1 - home), 0, 1)
    peat = bog * sm(.35, .9, n3 * .5 + n2 * .6 + .4) * sm(.015, .05, s)
    fresh = np.clip(.46 + .55 * wet + .12 * n1 + .10 * n2 + .30 * shore * sm(3, 9, h) - .30 * sm(90, 380, h) - .22 * sm(.2, 1.5, -wide) + .16 * sm(.3, .6, s) * sm(-.3, .8, n1) + .30 * foot, 0, 1)
    fresh = np.clip(fresh + (.42 * flush - .40 * rib + .26 * n4 + .14 * n3) * sm(.10, .26, s), 0, 1)
    fresh = fresh * (1 - home) + np.clip(.86 + .10 * n2, 0, 1) * home
    # snow: what the wind (bearing World.json windBearing) drops behind every edge, what hollows and gullies keep, what the shade saves
    a = json.load(open(O("World.json")))["windBearing"]
    ux, uz = np.sin(a), -np.cos(a)                                            # the way it blows, x east, z south
    lee = np.zeros_like(h)
    yy, xx = np.arange(n), np.arange(n)
    for d_ in (12, 24, 42, 70, 110):
        q = ndimage.shift(h, (uz * d_ / cell, ux * d_ / cell), order=1, mode="nearest")            # the ground d metres upwind
        lee = np.maximum(lee, np.clip((q - h) / d_ - .10, 0, 1.2) * d_ ** .5 / 7)
    lee = G(lee, 1.0)
    base_ = np.maximum(snowl, 110.)
    have = 1.9 * (h + 45 * n1 + 25 * n2 - base_) / 130.
    gut = sm(1.2, 6, ha) * sm(.30, .6, s)
    shade = np.clip((gy - .7 * gx) / np.maximum(s, .08) / 1.22, -1, 1) * sm(.06, .4, s)
    lie = np.clip(have, -2.2, 2.0) + 1.5 * np.clip(lee, 0, 1.1) + .95 * np.clip(hol, -1.2, 1.8) + .55 * np.clip(wide / 6, -1, 1.2) + 1.1 * gut + .45 * shade + .22 * n2 - .95
    lie = G(lie, .9) - 1.2 * sm(.78, 1.05, s)
    lie = np.where(have < -2.2, -2, lie)
    snow = np.clip(.5 + lie * .28, 0, 1) * sm(20, 60, h) * (1 - home)
    snow = np.maximum(snow, sm(.2, .6, m1[..., 2]) * (1 - sm(1., 1.5, s)))
    save(O("Cover_A_4096.png"), heath * land, bog * land, stony * land, snow * land)
    # the spray of the falls keeps the rock and the ground beside them wet
    J = json.load(open(O("World.json"))); drip = np.zeros((n, n), np.float32)
    for f in J["falls"]:
        P_ = np.array(f.get("path") or [], float)
        if len(P_) < 2:
            continue
        drop = P_[0, 2] - P_[-1, 2]
        for u in np.linspace(0, 1, max(int(drop / 3), 3)):
            q = np.interp(u * (len(P_) - 1), np.arange(len(P_)), P_[:, 0]), np.interp(u * (len(P_) - 1), np.arange(len(P_)), P_[:, 1])
            R = 6 + f["w"] + .12 * drop * u; i0, j0 = (q[0] + S / 2) / cell, (q[1] + S / 2) / cell; m = int(R * 2 / cell) + 2; i, j = int(i0), int(j0)
            if m < i < n - m and m < j < n - m:
                yy, xx = np.mgrid[j - m:j + m + 1, i - m:i + m + 1]; v = np.exp(-(((xx + .5 - i0) ** 2 + (yy + .5 - j0) ** 2) * cell ** 2) / (2 * R * R)); drip[j - m:j + m + 1, i - m:i + m + 1] = np.maximum(drip[j - m:j + m + 1, i - m:i + m + 1], v)
    wet_all = np.maximum(np.maximum(np.maximum(wet, .8 * flush), sm(4, 16, ha) * sm(.65, 1., s)), drip)
    save(O("Cover_B_4096.png"), peat * land, home * land, fresh, wet_all * land)
    low = land & (s < .7)
    NOTE("low land km2", round(low.sum() * cell ** 2 / 1e6), "means", {k: round(float(v[low].mean()), 3) for k, v in dict(heath=heath, bog=bog, stony=stony, peat=peat, fresh=fresh, wet=wet, snow=snow > .5, home=home).items()})


def woods(H, f, n):
    h = to(H, n); X, Z = grid(n); s = np.hypot(*np.gradient(h, S / n))
    snowl, _ = splat.snowline(X, Z)
    fits = (1 - sm(.62, .95, s)) * sm(3, 9, h) * (1 - sm(.45, .62, h / snowl))
    f2 = np.clip(np.maximum(f, .75 * sm(.04, .25, G(f, 14)) * sm(-.5, 6, G(h, 6) - h)) * fits, 0, 1)
    k = to(np.load(os.path.join(C.CACHE, "keep.npy")), n)
    return f * k + f2 * (1 - k)


def forest():
    """the woods stand in the lee: none on the outer shores and the small, low, wind-swept islands (the mask drives the game's trees, so floor and trees go together)"""
    import coast
    n = 4096
    H = C.read_r16(O("Heightmap_8129.r16"))
    m = np.asarray(Image.open(O("Masks_4096.png")).convert("RGBA")).copy()
    o1 = np.asarray(Image.open(os.path.join(C.OLD, "Masks_4096.png")).convert("RGBA"))[..., 0].astype(np.float32) / 255
    f0 = woods(H, o1, n)                                                      # world.py's woods: today's, where they still have ground, creeping up the new gullies
    f = f0
    E = np.asarray(coast.exposure(H), np.float32)                              # wave exposure of the shores, on a coarse grid
    e = to(E, n)
    keep = to(np.load(os.path.join(C.CACHE, "keep.npy")), n)
    h = to(H, n)
    land = h > 0
    big, k = ndimage.label(land[::4, ::4]); ar = np.bincount(big.ravel()) * (S / 1024) ** 2 / 1e6; ar[0] = 0
    size = np.kron(ar[big], np.ones((4, 4), np.float32))
    sd = ndimage.distance_transform_edt(land) * S / n
    wind = np.clip(sm(.16, .34, G(e, 6)) * (1 - .5 * sm(200, 700, sd)) + .9 * (1 - sm(3.0, 8.0, size)), 0, 1)
    X, Z = grid(n)
    groves = sm(-.1, .55, splat.noise(X, Z, 420, 31, 3) + .5 * splat.noise(X, Z, 90, 32, 2))       # groves with open grass between, never a cloth over a whole valley
    f2 = f * (1 - wind) * groves
    f2 = np.where(f2 < .18, 0, f2)
    out = f * np.clip(keep, 0, 1) + f2 * (1 - np.clip(keep, 0, 1))
    m[..., 0] = np.clip(out * 255 + .5, 0, 255)
    for q in ("Masks_4096.png", "Masks_4096_web.png"):
        Image.fromarray(m).save(O(q))
    NOTE("forest over .3: share of the land before", round(float((f[land] > .3).mean()), 3), "now", round(float((out[land] > .3).mean()), 3))


# ------------------------------------------------------------------------------------------------------------------------ lines
def smooth_line(x, z, sig=1.6):
    f = lambda a: ndimage.gaussian_filter1d(a, sig, mode="nearest")  # noqa: E731
    return f(x), f(z)


def resample(x, z, st=2.0, *more):
    d = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(z)))]
    q = np.arange(0, d[-1], st)
    return [np.interp(q, d, a) for a in (x, z, *more)]


class Net:
    """nearest line on an 8192 grid: unsigned distance, side, half width"""
    def __init__(s, n=8192, reach=16.0):
        s.n, s.c, s.reach = n, S / n, reach
        s.d = np.full((n, n), reach, np.float32); s.side = np.ones((n, n), np.int8); s.w = np.zeros((n, n), np.float32)
        s.buf = []

    def add(s, x, z, w):
        if len(x) < 4:
            return
        tx, tz = np.gradient(x), np.gradient(z); m = np.maximum(np.hypot(tx, tz), 1e-6)
        s.buf.append(np.stack([x, z, tx / m, tz / m, np.broadcast_to(w, x.shape)], 1).astype(np.float32))
        if sum(map(len, s.buf)) > 400000:
            s.flush()

    def flush(s):
        if not s.buf:
            return
        P = np.concatenate(s.buf); s.buf = []
        J, I = (P[:, 1] + S / 2) / s.c - .5, (P[:, 0] + S / 2) / s.c - .5
        q = int(np.ceil(s.reach / s.c))
        for oy in range(-q, q + 1):
            for ox in range(-q, q + 1):
                j, i = np.round(J).astype(int) + oy, np.round(I).astype(int) + ox
                ok = (j >= 0) & (i >= 0) & (j < s.n) & (i < s.n)
                dx, dz = (i - I) * s.c, (j - J) * s.c
                along, across = dx * P[:, 2] + dz * P[:, 3], dx * -P[:, 3] + dz * P[:, 2]
                e = np.hypot(np.maximum(np.abs(along) - 1.6, 0), across)
                ok &= e < s.reach
                k = j[ok] * s.n + i[ok]; e = e[ok].astype(np.float32); a = across[ok]; w = P[ok, 4]
                o = np.argsort(-e, kind="stable"); k, e, a, w = k[o], e[o], a[o], w[o]                   # the nearest is written last
                D = s.d.ravel(); better = e < D[k]
                k, e, a, w = k[better], e[better], a[better], w[better]
                D[k] = e; s.side.ravel()[k] = np.where(a < 0, -1, 1); s.w.ravel()[k] = w


def lines():
    H = C.read_r16(O("Heightmap_8129.r16"))
    W = json.load(open(O("World.json")))
    sl = np.hypot(*np.gradient(G(H, 1.0), CELL))
    home, F = infield(H, np.hypot(*np.gradient(H, CELL)), 4096)
    yard = __import__("world").houses(6.0)
    V = Net(); foot = WT.feet(W)
    total = 0
    # the streams of World.json, at their own width, wider and narrower by turns
    for k, r in enumerate(W["rivers"]):
        q = WT.river_line(r, k, foot)                                                                # the very line, width and pools of the water mesh
        if q is None:
            continue
        x, z, half = q
        V.add(x, z, half); total += len(x) * 2
    V.flush()
    NOTE("streams", round(total / 1000), "km")
    # drains and rills: what gathers less than a stream, down to three quarters of a hectare; a hand to a metre wide
    from isles import tiles
    T, big = tiles(C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16")))
    rng = np.random.default_rng(3); dr = 0
    for t in T:
        a, b, c, d = t["box"]; h = H[a:b, c:d]; mine = big[a:b, c:d] == t["k"]
        sea = (h <= 0) | ~mine
        if (~sea).sum() * CELL ** 2 < 4e4:
            continue
        rough = ndimage.gaussian_filter(rng.normal(size=h.shape).astype(np.float32), 1.2) * 1.6              # so that they wander and do not all run down the grid's diagonals
        fill, rec, acc, topo = LD.drainage(np.where(sea, np.minimum(h, 0), G(h, .7) + rough), sea)
        A = (acc * CELL ** 2 / 1e4).ravel(); SEA = sea.ravel(); r = rec.ravel(); sh = h.shape
        far = V.d[np.clip(((np.arange(a, b) * CELL) / V.c).astype(int), 0, V.n - 1)][:, np.clip(((np.arange(c, d) * CELL) / V.c).astype(int), 0, V.n - 1)].ravel()
        ok = (A > .75) & ~SEA & (sl[a:b, c:d].ravel() < .95) & (sl[a:b, c:d].ravel() > .02) & (fill - h < .6).ravel()
        into = np.zeros(A.size, bool); q = np.nonzero(ok)[0]; into[r[q][r[q] >= 0]] = True
        heads = q[~into[q]]
        heads = heads[rng.random(len(heads)) < .8]
        taken = np.zeros(A.size, bool)
        for L0 in heads[np.argsort(-A[heads])]:
            p, L = [L0], L0
            while len(p) < 160:
                L = int(r[L])
                if L < 0 or SEA[L] or not ok[L] or taken[L] or far[L] < 5:
                    if L >= 0:
                        p.append(L)
                    break
                p.append(L)
            if len(p) < 7:
                continue
            taken[p] = True
            jj, ii = np.divmod(np.array(p), sh[1])
            x, z = (ii + c) * CELL - S / 2, (jj + a) * CELL - S / 2
            x, z = smooth_line(x.astype(float), z.astype(float), 1.3)
            n_ = len(x)
            x, z, w = resample(x, z, 2.0, .16 + .16 * np.sqrt(np.clip(A[p], .7, 9)) * np.clip(np.arange(n_) / 6, .3, 1))
            wob = ndimage.gaussian_filter1d(rng.normal(size=len(x)), 5) * 4.0; tx, tz = np.gradient(x), np.gradient(z)
            V.add(x - tz * wob / 2, z + tx * wob / 2, w * width(len(x), int(L0))); dr += len(x) * 2
    V.flush()
    NOTE("drains", round(dr / 1000), "km")
    # ditches between the strips of the home fields, down the slope
    for c_, ring, _ in F:
        g = G(H, 6)
        e = np.hypot(*(ring - c_).T).max()
        for u in np.arange(-e, e, 19.0):
            j, i = C.ij(*c_); gy, gx = np.gradient(g[int(j) - 2:int(j) + 3, int(i) - 2:int(i) + 3]); a_ = np.arctan2(gy.mean(), gx.mean()) + .12
            q = np.arange(-e, e, 3.0)
            x, z = c_[0] + np.cos(a_) * q - np.sin(a_) * u, c_[1] + np.sin(a_) * q + np.cos(a_) * u
            x = x + ndimage.gaussian_filter1d(rng.normal(size=len(q)), 12) * 14; z = z + ndimage.gaussian_filter1d(rng.normal(size=len(q)), 12) * 14
            on = (home[np.clip(((z + S / 2) / S * 4096).astype(int), 0, 4095), np.clip(((x + S / 2) / S * 4096).astype(int), 0, 4095)] > .6) & ~yard[np.clip((z + S / 2) / CELL, 0, N - 1).astype(int), np.clip((x + S / 2) / CELL, 0, N - 1).astype(int)]
            on &= ndimage.gaussian_filter1d(rng.normal(size=len(q)), 10) > -.11
            lab, m = ndimage.label(on)
            for v in range(1, m + 1):
                o = np.nonzero(lab == v)[0]
                if len(o) > 7:
                    V.add(*resample(x[o], z[o], 2.0), .22)
    V.flush()
    # sheep tracks: along the slope, now and then up or down it, running together
    K = Net(reach=16.0); g = G(H, 2.0); gy, gx = np.gradient(g, CELL)
    rng = np.random.default_rng(8); seed = 26000
    x, z = rng.uniform(-S / 2, S / 2, 8 * seed), rng.uniform(-S / 2, S / 2, 8 * seed)
    at = lambda M, x, z: M[np.clip((z + S / 2) / CELL, 0, N - 1).astype(int), np.clip((x + S / 2) / CELL, 0, N - 1).astype(int)]  # noqa: E731
    o = (at(H, x, z) > 4) & (at(sl, x, z) > .07) & (at(sl, x, z) < .62)
    x, z = x[o][:seed], z[o][:seed]
    hand = rng.choice([-1., 1.], len(x)); lean = rng.normal(0, .16, len(x)); alive = np.ones(len(x), bool); XS, ZS, AL = [x], [z], [alive]
    dx, dz = -at(gy, x, z) * hand, at(gx, x, z) * hand
    turn = np.zeros(len(x))
    for _ in range(110):
        ax, az = at(gx, x, z), at(gy, x, z); m = np.maximum(np.hypot(ax, az), 1e-4); ax, az = ax / m, az / m
        turn = .9 * turn + rng.normal(0, .13, len(x))
        tx, tz = -az * hand + ax * (lean + turn * .5), ax * hand + az * (lean + turn * .5)
        dx, dz = .72 * dx + .28 * tx, .72 * dz + .28 * tz; m = np.maximum(np.hypot(dx, dz), 1e-6); dx, dz = dx / m, dz / m
        x, z = x + 4 * dx, z + 4 * dz
        alive = alive & (at(H, x, z) > 2.5) & (at(sl, x, z) < .72) & (rng.random(len(x)) > .006)
        XS.append(x); ZS.append(z); AL.append(alive)
    XS, ZS, AL = np.stack(XS, 1), np.stack(ZS, 1), np.stack(AL, 1); km = 0
    for q in range(len(XS)):
        e = int(AL[q].sum())
        if e > 12:
            K.add(*resample(XS[q, :e], ZS[q, :e], 2.0), .2); km += e * 4
    K.flush()
    NOTE("tracks", round(km / 1000), "km")
    f = lambda v: np.clip(np.round(v), 0, 255).astype(np.uint8)  # noqa: E731
    Image.fromarray(np.stack([f(128 + V.d * V.side * 8), f(V.d * 16), f(V.w * 32), f(128 + K.d * K.side * 8)], 2)).save(O("Lines_8192.png"))


def width(n, k):
    """pools and narrows along a stream, the same wherever it is asked for"""
    s = np.arange(n) * 2.0
    return np.clip(1 + .34 * np.sin(s / 17.3 + k * 1.7) + .26 * np.sin(s / 41.0 + k * .9) + .22 * np.sin(s / 7.1 + k * 2.3), .42, 1.9)


# ------------------------------------------------------------------------------------------------------------------------ stones
def clear_paths(rows, wide=2.0):
    """no stone within two metres and its own size of the ways people walk: a wall has a gap there"""
    from scipy.spatial import cKDTree
    way = []
    for s in json.load(open(O("Settlements.json")))["settlements"]:
        q = s.get("paths") or {}; n = q.get("nodes") or []
        for a, b in (l[:2] for l in q.get("links") or []):
            u = np.linspace(0, 1, max(int(np.hypot(n[a][0] - n[b][0], n[a][1] - n[b][1])), 1) + 1)[:, None]; way.append((1 - u) * np.array(n[a][:2], float) + u * np.array(n[b][:2], float))
    R = np.array(rows, float); d, _ = cKDTree(np.concatenate(way)).query(R[:, :2]); keep = d > wide + R[:, 4]
    NOTE("stones on the paths taken away", int((~keep).sum()))
    return [r for r, k in zip(rows, keep) if k]


def stones():
    """rows: x, z, y of the ground, yaw, scale, piece"""
    H = C.read_r16(O("Heightmap_8129.r16")); sl = np.hypot(*np.gradient(G(H, 1.0), CELL))
    _, F = infield(H, np.hypot(*np.gradient(H, CELL)), 4096)
    yard = __import__("world").houses(2.5)
    pieces = ["boulder_angular_a", "boulder_angular_b", "boulder_split_a", "boulder_split_b", "boulder_angular_c", "boulder_angular_d", "boulder_split_c"]
    size = {}
    for p in pieces:
        import struct
        with open(os.path.join(C.ROOT, "Data/Photoreal/Cliffs", p + ".glb"), "rb") as fh:
            fh.read(12); n_, _ = struct.unpack("<II", fh.read(8)); j = json.loads(fh.read(n_))
        a = [j["accessors"][q["attributes"]["POSITION"]] for m in j["meshes"] for q in m["primitives"]]
        size[p] = [max(q["max"][k] for q in a) - min(q["min"][k] for q in a) for k in range(3)]
    NOTE("stone sizes", {k: np.round(v, 2).tolist() for k, v in size.items()})
    big = np.array([max(size[p]) for p in pieces])
    rng = np.random.default_rng(12); rows = []
    hh = lambda x, z: ndimage.map_coordinates(H, [(np.asarray(z) + S / 2) / CELL, (np.asarray(x) + S / 2) / CELL], order=1)  # noqa: E731
    at = lambda M, x, z: M[np.clip((np.asarray(z) + S / 2) / CELL, 0, N - 1).astype(int), np.clip((np.asarray(x) + S / 2) / CELL, 0, N - 1).astype(int)]  # noqa: E731

    def put(x, z, across, sink, lift=0.0):
        k = rng.integers(0, len(pieces), len(x)); y = hh(x, z); ok = (y > 1.2) & ~at(yard, x, z)
        for q in np.nonzero(ok)[0]:
            rows.append([round(float(x[q]), 2), round(float(z[q]), 2), round(float(y[q] - sink[q] + np.broadcast_to(lift, x.shape)[q]), 2), int(rng.integers(360)), round(float(across[q] / big[k[q]]), 3), int(k[q])])
    # field walls: two faces of fist to armful stones and a crown, slumped here and gone there
    wall = 0
    for _, ring, sea in F:
        r = np.r_[ring, ring[:1]]; x, z = resample(r[:, 0], r[:, 1], .42)
        gap = np.interp(np.linspace(0, len(sea), len(x)), np.arange(len(sea) + 1), np.r_[sea, sea[:1]].astype(float)) > .3
        nz = ndimage.gaussian_filter1d(rng.normal(size=len(x)), 14); nz /= nz.std()
        tall = np.clip(.75 + .55 * nz, .12, 1.25); tx, tz = np.gradient(x), np.gradient(z); m = np.maximum(np.hypot(tx, tz), 1e-6); px, pz = -tz / m, tx / m
        wob = ndimage.gaussian_filter1d(rng.normal(size=len(x)), 20) * 6; x, z = x + px * wob, z + pz * wob
        for row, (off, lift, sz, p) in enumerate(((-.34, 0, .62, .9), (.34, 0, .62, .9), (-.2, .38, .52, .8), (.2, .38, .52, .8), (0, .70, .46, .65))):
            on = ~gap & (tall > lift + .18) & (rng.random(len(x)) < p)
            sp = 1 + .8 * (tall < .5)
            put((x + px * off * sp + rng.normal(0, .07, len(x)))[on], (z + pz * off * sp + rng.normal(0, .07, len(x)))[on], (sz * rng.uniform(.7, 1.35, len(x)))[on], (.10 * np.ones(len(x)))[on], lift * np.clip(tall, .3, 1)[on])
        wall += int((~gap).sum() * .42)
    NOTE("field walls", wall, "m,", len(rows), "stones")
    # boulders in the open: let go by the walls above, so more of them below steep ground, in strings and heaps, most of them small and half sunk
    foot = G((sl > 1.0).astype(np.float32), 9) * 6
    n0 = len(rows)
    X, Z = rng.uniform(-S / 2, S / 2, 1500000), rng.uniform(-S / 2, S / 2, 1500000)
    s_, h_ = at(sl, X, Z), at(H, X, Z)
    c = splat.noise(X.astype(np.float32), Z.astype(np.float32), 90, 61, 3)
    P = (h_ > 3) * (s_ < .75) * (.012 + .30 * np.clip(at(foot, X, Z), 0, 1)) * sm(.0, 1.3, c) * 4
    o = rng.random(len(X)) < P; X, Z = X[o], Z[o]
    kids = rng.poisson(2.2, len(X)); X, Z = np.repeat(X, kids + 1), np.repeat(Z, kids + 1); f = rng.exponential(3.2, len(X)); a = rng.uniform(0, 6.283, len(X)); X, Z = X + f * np.cos(a), Z + f * np.sin(a)
    d = np.clip(.35 * rng.pareto(2.1, len(X)) + .28, .28, 3.6)
    o = rng.permutation(len(X))[:150000]; X, Z, d = X[o], Z[o], d[o]
    put(X, Z, d, d * rng.uniform(.12, .38, len(d)))
    NOTE("boulders", len(rows) - n0)
    rows = clear_paths(rows)
    json.dump(dict(version=1, note="Tools/Photoreal/terrain/lowmaps.py. rows: x, z, y of the pivot (already sunk), yaw degrees, scale, index into pieces. Nanite instances, streamed per cell; with displacement on, add the displaced height at x, z.", pieces=pieces, rows=rows), open(O("field_placements.json"), "w"), separators=(",", ":"))


if __name__ == "__main__":
    for k in sys.argv[1:] or ["forest", "cover", "lines", "stones"]:
        dict(cover=cover, lines=lines, stones=stones, forest=forest)[k]()

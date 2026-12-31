"""The large forms of the rocks massif.py builds. Metres, z up, Blender axes (x east, y north for klakkr, which stands at x 205, z -2065 of the world with yaw 0).

klakkr is a fin like Tindholmur: its cross-section (sheer to the sea at 70 to 80 degrees, 50 to 60 towards the land, hollow at the foot), the way its crest falls
to one side in uneven teeth, and the small unevenness of its flanks are read off ArcticDEM's 2 m model of Tindholmur (terrain/dem_stacks.py; Polar Geospatial
Center, CC BY 4.0), drawn in to a third of its length."""
import os
import sys

import numpy as np
from scipy import ndimage as ndi

import crag
import lib
import massif as M

sys.path.append(os.path.join(lib.ROOT, "Tools/Photoreal/terrain"))
CACHE = os.path.join(lib.ROOT, "Data/Photoreal/_cache/terrain")
G = ndi.gaussian_filter
FORMS = {}


def form(f):
    FORMS[f.__name__] = f; return f


def sm(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def fbm(rng, x, y, wl, o=3):
    """smooth random field, about unit variance"""
    r = 0; a = 1.; tot = 0
    for _ in range(o):
        t = rng.standard_normal((64, 64)); u, v = x / wl + rng.uniform(0, 64), y / wl + rng.uniform(0, 64); r = r + a * ndi.map_coordinates(t, [u % 64, v % 64], order=1, mode="grid-wrap") * 1.5; tot += a * a; a *= .55; wl /= 2.1
    return r / tot ** .5


def line(x, y, L):
    """nearest point of a polyline: distance, the other columns there, side (+1 to the right hand of its way), metres along it"""
    L = np.asarray(L, float); best = np.full(x.shape, 1e9); V = np.zeros((*x.shape, L.shape[1] - 2)); sd = np.ones(x.shape); al = np.zeros(x.shape); run = 0.
    for a, b in zip(L[:-1], L[1:]):
        e = b[:2] - a[:2]; n = np.hypot(*e); t = np.clip(((x - a[0]) * e[0] + (y - a[1]) * e[1]) / n ** 2, 0, 1); dx, dy = x - a[0] - t * e[0], y - a[1] - t * e[1]; d = np.hypot(dx, dy); m = d < best
        best = np.where(m, d, best); V = np.where(m[..., None], a[2:] + t[..., None] * (b[2:] - a[2:]), V); sd = np.where(m, np.sign(-(e[0] * dy - e[1] * dx) + 1e-9), sd); al = np.where(m, run + t * n, al); run += n
    return best, V, sd, al


def solid(T, lo, st, zlo, zhi, g=1.):
    """signed field of what lies under the height T, on a grid of g metres"""
    k = max(1, int(round(g / st))); t = T[::k, ::k]; z = np.arange(zlo, zhi + g, g); v = t[:, :, None] > z[None, None]
    a = ndi.distance_transform_edt(~v) - ndi.distance_transform_edt(v); a = np.where(v, a + .5, a - .5) * g                    # < 0 in the rock (it was the other way round: every cut stood out as a swelling)
    near = np.clip(z[None, None] - t[:, :, None], -g, g); a = np.where(np.abs(a) < 1.2 * g, .5 * a + .5 * near, a)
    return a.astype("f4"), (lo[0], lo[1], zlo), g


def pile(lo, hi, rng, off=0., thick=1.):
    """the flows of the world's lava pile between two heights: (top, kind, tone, mauve, red band)"""
    import flows
    KIND = {"Jointed": ("columns", "columns", "massive"), "Sheet": ("massive", "massive", "blocky"), "Block": ("blocky", "blocky", "slabs"), "Ledge": ("slabs", "blocky", "slabs")}; out = []
    for a, b, k, tone, mv, tf in flows.pile():
        a, b = a - off, b - off
        if b <= lo + 3 or a >= hi:
            continue
        kd = KIND[k]
        if b - a > 24 * thick:                                                      # a thick flow: a sheer lower half, a broken one on it
            c = a + (b - a) * rng.uniform(.55, .7); out.append((c, "columns" if rng.random() < .6 else "massive", tone, mv, 0.)); a = c; out.append((b, "blocky", tone * .97, mv, tf))
        else:
            out.append((b, kd[int(rng.integers(3))], tone, mv, max(tf, rng.uniform(1., 2.4)) if rng.random() < .6 else tf))
    out[-1] = (hi + 60., *out[-1][1:]); return out


def terraces(T, C, rng, x, y, cap=.68, amount=1.):
    """each flow a riser and a ledge; the ledges come and go along the face. C: contacts over the same plan"""
    E_ = np.concatenate([np.full((1, *T.shape), -20.), C]); k = np.clip((T[None] >= E_).sum(0) - 1, 0, len(E_) - 2); a = np.take_along_axis(E_, k[None], 0)[0]; h = np.take_along_axis(E_, k[None] + 1, 0)[0] - a; f = np.clip((T - a) / h, 0, 1); q = np.zeros(T.shape)
    for i in np.unique(k):
        m = k == i; q[m] = (fbm(rng, x, y, 34., 2))[m]
    w = np.clip(cap + .16 * q, .38, .90); g = np.where(f < w, .16 * f / w, .16 + .84 * (f - w) / (1 - w)); r = np.clip(.76 + .36 * q, 0, 1) * amount                       # the ledge is the lower part of the way, the next riser stands on it
    return T + (g - f) * h * r


def tindholmur():
    f = os.path.join(CACHE, "fin_tindholmur.npy")
    if not os.path.exists(f):
        return None
    h = np.load(f); return h, h.argmax(0), h.max(0)


ORG = (205., -2065.)
# crest from the south end to the north: world x, world z, height, how far the rock's foot lies out to the west and to the east, height of the ground there
CREST = [(174, -1984, 100, 12, 15), (180, -1997, 140, 27, 38), (187, -2010, 188, 41, 59), (193, -2023, 220, 51, 77), (199, -2034, 250, 57, 86), (204, -2044, 230, 61, 91), (211, -2055, 229, 66, 93), (208, -2066, 232, 68, 93), (212, -2077, 213, 68, 90), (208, -2089, 210, 67, 88),
         (213, -2101, 189, 66, 83), (211, -2112, 176, 63, 78), (208, -2122, 174, 59, 74), (212, -2134, 158, 55, 66), (215, -2145, 152, 50, 58), (209, -2157, 142, 41, 57), (206, -2169, 116, 34, 46), (202, -2183, 92, 20, 30), (198, -2195, 60, 12, 13)]
ARM = [(192, -2045, 172, 32, 32), (178, -2049, 142, 30, 32), (166, -2050, 122, 27, 29), (154, -2046, 119, 24, 25), (143, -2045, 97, 21, 22), (132, -2039, 95, 18, 19), (122, -2036, 72, 13, 14), (112, -2030, 48, 7, 8)]
# the back of the ridge that comes down to the saddle on the land side: seen from the bay this is Tindholmur's long side
RIB = [(199, -2035, 243, 52, 40), (207, -2028, 220, 52, 42), (216, -2021, 200, 50, 42), (226, -2016, 180, 46, 42), (236, -2010, 167, 40, 38), (247, -2005, 143, 33, 34), (259, -1998, 124, 24, 25), (270, -1993, 102, 14, 15), (278, -1990, 86, 8, 8)]
# and one to the north-west, or the corner between the ridge and its arm would be a hole
SPUR = [(204, -2098, 178, 30, 30), (192, -2090, 152, 30, 30), (180, -2083, 128, 28, 28), (168, -2076, 104, 24, 24), (156, -2069, 82, 16, 16), (146, -2064, 60, 8, 8)]


def ground_of(path=None):
    """height of the finished land round the plug, as a function of the piece's own x, y"""
    import common as C
    f = path or os.environ.get("KL_GROUND") or os.path.join(C.CACHE, "wet.r16"); f = f if os.path.exists(f) else os.path.join(C.CACHE, "dry.r16"); H = C.read_r16(f); j0, i0 = (int(v) for v in C.ij(-160., -2420.)); h = H[j0:j0 + 130, i0:i0 + 130].copy(); x0, z0 = i0 * C.CELL - C.S / 2, j0 * C.CELL - C.S / 2; del H
    return lambda x, y: ndi.map_coordinates(h, [(ORG[1] - np.asarray(y) - z0) / C.CELL, (np.asarray(x) + ORG[0] - x0) / C.CELL], order=1, mode="nearest")


def beds(T, C, rng, x, y, amount, cap=.55):
    """each flow of the pile C a steep riser and a sloping ledge on the slope T; neither is the same twice along the hill, and here and there one dies out"""
    E_ = np.concatenate([np.full((1, *T.shape), -30.), C]); k = np.clip((T[None] >= E_).sum(0) - 1, 0, len(E_) - 2); a = np.take_along_axis(E_, k[None], 0)[0]; h = np.take_along_axis(E_, k[None] + 1, 0)[0] - a; f = np.clip((T - a) / h, 0, 1); q = np.zeros(T.shape); p = np.zeros(T.shape)
    for i in np.unique(k):
        m = k == i; q[m] = fbm(rng, x, y, 30., 2)[m]; p[m] = fbm(rng, x + 90, y, 46., 2)[m]
    w = np.clip(cap + .13 * q, .25, .86); g = np.where(f < w, .22 * f / w, .22 + .78 * (f - w) / (1 - w)); return T + (g - f) * h * np.clip(.72 + .55 * p, 0, 1) * amount


def klakkr_top(gr, st=.5):
    """height of the plug's form over its plan, on the land gr -> heights, corner, x, y, flows, where the rock may be cut (0..1)"""
    rng = np.random.default_rng(41); lo, hi = np.array([-172., -128.]), np.array([128., 146.]); n = ((hi - lo) / st).astype(int) + 1
    x, y = np.meshgrid(lo[0] + np.arange(n[0]) * st, lo[1] + np.arange(n[1]) * st, indexing="ij"); wx, wz = x + ORG[0], ORG[1] - y; L = gr(x, y)
    # sheer to the sea, hollow and long to the land: Tindholmur's two sides
    W = np.array([(0, 0), (.05, .09), (.20, .33), (.52, .74), (.82, .93), (1, 1)]); E = np.array([(0, 0), (.08, .16), (.28, .47), (.60, .79), (1, 1)]); dem = tindholmur()
    n1, n2, n3 = fbm(rng, wx, wz, 34, 3), fbm(rng, wx, wz, 12, 3), fbm(rng, wx, wz, 60, 2)

    def fin(C_, gully, arm=False):
        q = [(a, -c, *r) for a, c, *r in C_]; d, V, side, al = line(wx, -wz, q); east = side > 0
        w = np.where(east, V[..., 2], V[..., 1]) * (1 + .10 * n3); rec = 2.6 * n1 + 1.1 * n2
        for s0, depth, wide, lean, sd in gully:                                                             # gullies that run up it, none of them plumb, widening downhill
            u = (al - s0 - lean * d) / (wide * (.7 + d / 60.)); rec = rec + np.where(east == (sd > 0), depth * np.exp(-np.abs(u) ** 1.6) * sm(1, 9, d), 0)
        d = np.maximum(d + rec * sm(0, 7, d), 0); t = np.maximum(d - .09 * w, 0) / w / .91; p = np.where(east, np.interp(np.minimum(t, 1), *E.T), np.interp(np.minimum(t, 1), *W.T)); f = np.minimum(L, V[..., 0] - 12); T = V[..., 0] - (V[..., 0] - f) * p - np.maximum(t - 1, 0) * w * 2.2
        if dem is not None and not arm:                                                       # Tindholmur's own unevenness, at the same place of its flank
            H, row, top = dem; c = np.clip(560 - al * 1.25, 60, 690); r0 = np.interp(c, np.arange(len(row)), G(row.astype(float), 3)); j = np.clip(r0 + np.where(east, -d, d) * 1.45, 0, H.shape[0] - 1); T = T + np.clip(ndi.map_coordinates(H - G(H, 9), [j, c], order=1), -9, 9) * .75 * sm(2, 10, d) * (1 - sm(.8, 1., t))
        return T, d, al
    T, d, al = fin(CREST, [(38, 9, 5.5, .28, -1), (82, 11, 6.5, -.22, -1), (124, 6, 6, .18, -1), (158, 5, 5, -.3, -1), (30, 7, 6, .25, 1), (58, 6, 5, .1, 1), (84, 11, 8, -.15, 1), (112, 9, 7, .2, 1), (150, 8, 6, -.1, 1)]); A, da, aa = fin(ARM, [(22, 7, 4, .3, -1), (40, 6, 4, -.3, -1), (30, 7, 4, .2, 1), (52, 5, 4, -.2, 1)], True)
    B, _, _ = fin(RIB, [(18, 6, 5, .4, 1), (44, 9, 6, -.3, 1), (74, 7, 6, .3, 1), (34, 7, 6, .2, -1), (66, 7, 6, -.2, -1)], True)
    D_, _, _ = fin(SPUR, [(14, 4, 5, .3, 1), (34, 5, 5, -.3, -1), (50, 4, 4, .2, 1)], True); B = np.maximum(B, D_)
    # teeth: blades that lean along the crest, each with its own height
    for C_, D, tt in ((CREST, T, [(20, 5, 3.4), (33, 4, 3.), (43, 12, 4.4), (49, 9, 2.0), (55, 6, 2.4), (62, 9, 2.6), (84, 6, 3.4), (95, 4, 2.4), (107, 7, 3.6), (122, 4, 3), (136, 5, 3.2), (145, 7, 3.4), (178, 7, 3.4), (190, 4, 3.4)]), (ARM, A, [(12, 3, 3), (26, 4, 3.6), (39, 6, 4), (50, 3, 3), (62, 5, 4), (74, 4, 3)]), (RIB, B, [(25, 4, 3.2), (52, 5, 3.6), (81, 4, 3.2)])):
        c = np.array(C_, float); s_ = np.r_[0, np.cumsum(np.hypot(*np.diff(c[:, :2], axis=0).T))]
        for s0, up, wd in tt:
            px, pz, ph = (np.interp(s0, s_, c[:, k]) for k in range(3)); px += rng.uniform(-2, 2); a = rng.uniform(-.5, .5); u, v = (wx - px) * np.cos(a) + (wz - pz) * np.sin(a), -(wx - px) * np.sin(a) + (wz - pz) * np.cos(a)
            r = np.hypot(np.abs(u) / (wd * .8), np.abs(v) / (wd * 1.3)); np.maximum(D, np.where(r < 2.6, ph + up - .8 * u - np.maximum(r - .1, 0) * wd * rng.uniform(1.5, 2.6), -99), out=D)
    T = np.maximum(np.maximum(T, A), B)
    # the pile: a few thick flows on the rock, thinner ones where its foot goes down to the sea; all of them dip the same way
    fl = [(-1., "massive", .95, .3, 0.), (7., "blocky", 1., .2, .4), (13., "massive", 1.04, .2, .3), (24., "blocky", .96, .45, .9), (30., "massive", 1.05, .15, .3), (44., "slabs", .98, .4, .6), (52., "massive", 1.03, .2, 1.4), (74., "massive", 1., .15, 1.), (81., "blocky", .95, .5, 2.2),
          (118., "columns", 1.05, .1, .8), (127., "blocky", .96, .5, 2.6), (166., "massive", 1.02, .15, 1.2), (174., "slabs", .94, .55, 2.4), (212., "massive", 1.05, .1, .8), (220., "blocky", .95, .45, 1.8), (330., "massive", 1.02, .2, 0.)]
    fl = [(a, b_, 1 + (c - 1) * 2.6, d_, e_ * 1.5) for a, b_, c, d_, e_ in fl]; C_ = M.contacts(fl, 41, lo, hi, DIP, 1.8); near = 1 - sm(4, 18, ndi.maximum_filter(T, size=int(11 / st)) - T); U = T
    pick = [i for i, q in enumerate(fl) if q[4] >= .8 and q[0] > 40]; U = beds(T, C_[pick], rng, x, y, (.62 + .10 * sm(-10, 40, x)) * (1 - near) * sm(8, 45, T - L), .52); T = np.minimum(U, T + 9)
    # down to the sea on the bay's side: the same beds as broken steps, 2 to 10 m, on the slope of the land, dying out to both ends
    foot = L + 1.0 + 3.2 * n1 + 1.0 * n2; low = [i for i, q in enumerate(fl) if q[0] < 90]; S_ = beds(foot, C_[low], rng, x, y, 1.1, .74); win = sm(-2212, -2168, wz) * (1 - sm(-1995, -1952, wz)) * (1 - sm(-30, 6, x)); S_ = np.where(L > .2, S_, L - 4) - 7 * (1 - win) - 5 * sm(1.0, 1.9, -(n3 + .4 * n1)); T = np.maximum(T, S_)
    u = T - L; T = np.where((u < 5) & (x > -40), T - (5 - u) * 1.2, T); T = np.where((x <= -40) & (u < 2.5) & (L > 1.5), np.minimum(T, L - 4), T)                                   # where it meets the turf the rock dives under it: no roots creeping out over the slope
    for sx, sz, h_, a in ((212., -2054.3, 228.35, 7.5), (215., -2144., 150.7, 6.)):                    # the lookout's shelf, the drying rack's ledge: a broken lip, not a drum
        r = np.hypot(wx - sx, wz - sz); q = np.arctan2(wz - sz, wx - sx); r = r * (1 + .22 * np.sin(2 * q + sx) + .13 * np.sin(5 * q + 1) + .08 * n2); T = np.where(r < a, h_, np.where(r < a + 30, np.clip(T, h_ - .85 * np.minimum(r - a, 13) - 2.6 * np.maximum(r - a - 13, 0) - 1.5 * n2 * sm(0, 5, r - a), h_ + (r - a) * 2.2), T))
    T = T - 40 * (1 - sm(-2188, -2178, wz))                                                             # nothing stands on past the end of the ridge
    return T, lo, x, y, fl


DIP = (.115, -.075)                                                                                 # the flows sink to the east and rise to the south, about 8 degrees


def fin(x, y, L, crest, gully, rng, scale, prof=((0, 0), (.05, .09), (.20, .30), (.52, .68), (.82, .93), (1, 1)), back=((0, 0), (.08, .13), (.30, .42), (.62, .72), (1, 1))):
    """a ridge: crest (x, y, height, width to the left hand's far side, width to the other), clefts (metres along, depth, width, lean, side), as in klakkr_top"""
    n1, n2, n3 = (fbm(rng, x, y, w * scale, o) for w, o in ((30, 3), (11, 2), (60, 2))); d, V, side, al = line(x, y, crest); right = side > 0
    w = np.where(right, V[..., 2], V[..., 1]) * (1 + .12 * n3); rec = scale * (2.4 * n1 + 1.2 * n2)
    for s0, depth, wide, lean, sd in gully:
        rec = rec + np.where(right == (sd > 0), depth * np.exp(-np.abs((al - s0 - lean * d) / wide) ** 1.6) * sm(.3, 5 * scale, d), 0)
    d = np.maximum(d + rec * sm(0, 6 * scale, d), 0); t = np.maximum(d - .13 * w, 0) / w / .87; p = np.where(right, np.interp(np.minimum(t, 1), *np.array(back, float).T), np.interp(np.minimum(t, 1), *np.array(prof, float).T))
    return V[..., 0] - (V[..., 0] - L) * p - np.maximum(t - 1, 0) * w * 2.5


def stack(b, h, tris, seed, top, crest, scale, look, teeth=(), size=.6, cover=.5, tide=True, half=None, gullies=6, ledge=(8, 14), chips=.6):
    """a stack in the sea or a tooth on the land: the same rock as the plug at another size. Its highest place is over (0, 0)"""
    rng = np.random.default_rng(seed); st = .25; c = np.array(crest, float); r = half or np.abs(c[:, :2]).max() + c[:, 3:].max() + 3; n = int(2 * r / st) + 1; ax = -r + np.arange(n) * st; x, y = np.meshgrid(ax, ax, indexing="ij"); lo = np.array([-r, -r]); L = -9.
    lng = np.hypot(*np.diff(c[:, :2], axis=0).T).sum(); gl = [(rng.uniform(.1, .9) * lng, rng.uniform(.10, .24) * c[:, 3:].mean(), rng.uniform(1.4, 3.) * scale * 2, rng.uniform(-.35, .35), (-1) ** k) for k in range(gullies)]
    T = fin(x, y, L, crest, gl, rng, scale); s_ = np.r_[0, np.cumsum(np.hypot(*np.diff(c[:, :2], axis=0).T))]
    for s0, up, wd in teeth:
        px, py, ph = (np.interp(s0, s_, c[:, k]) for k in range(3)); a = rng.uniform(-.5, .5); u, v = (x - px) * np.cos(a) + (y - py) * np.sin(a), -(x - px) * np.sin(a) + (y - py) * np.cos(a); q = np.maximum(np.abs(u) / (wd * .75), np.abs(v) / (wd * 1.25)); np.maximum(T, np.where(q < 2.6, ph + up - .5 * u - np.maximum(q - .35, 0) * wd * rng.uniform(1.4, 2.6), -99), out=T)
    z, fl = 0., []; K_ = ["massive", "blocky", "massive", "columns", "slabs", "massive"]; rng.shuffle(K_); K_ = K_ if K_.index("columns") < 3 else K_[::-1]
    while z < top + 6:
        z += float(rng.uniform(*ledge)) * 1.5 * (1 if rng.random() < .7 else .45); fl.append((z, K_[len(fl) % 6], rng.uniform(.94, 1.06), rng.uniform(.1, .4), rng.uniform(.4, 1.3) if rng.random() < .6 else 0.))
    dip = tuple(rng.uniform(-.13, .13, 2)); C_ = M.contacts(fl, seed, lo, lo + 2 * r, dip, .7, st); C_ = C_[:, :n, :n]; near = 1 - sm(1.2 * scale, 9 * scale, ndi.maximum_filter(T, size=int(8 * scale / st)) - T); T = np.minimum(beds(T, C_, rng, x * 1. / scale, y / scale, .60 * (1 - near), .55), T + 8 * scale)
    sd = solid(np.maximum(T, -20), lo, st, -10., top + 8., .5); K = crag.Crag(sd, fl, seed, dip=dip, zmin=-6., wob=.7, scale=float(np.clip(scale * .75, .28, .9)), col=float(np.clip(.55 + .5 * scale, .6, 1.1))); b.ground = None
    M.build(b, K, h, tris, dict(dict(guano=.35, green=.40, gold=.32, pale=.16, mauve=.16, ochre=.18, wet=.48, tone=.84, tide=tide), **look), cover=cover, thick=1.6, steep=1.2, lean=.85, rough_=1.2)
    return [((-1.5 * top, -1.9 * top, .35 * top), (0, 0, .48 * top), 32), ((1.9 * top, 1.4 * top, .5 * top), (0, 0, .45 * top), 32)]


@form
def sea_stack_a(b, h, tris):
    """29 m, a low broken back that falls away to one end"""
    return stack(b, h or .10, tris or 900_000, 101, 29., [(-19, -3, 9, 5, 7), (-12, -1, 17, 6.5, 10), (-5, 1, 25, 7.5, 12), (0, 0, 29, 8, 12), (5, -2, 26.5, 7.5, 11), (11, -1, 15, 6, 8), (16, 1, 7, 4, 5)], .42, dict(guano=.35, green=.55), cover=.75, size=.45, ledge=(5, 9), chips=.5)


@form
def sea_stack_b(b, h, tris):
    """40 m, a blade whose edge climbs to one side, a lower tooth grown to it"""
    return stack(b, h or .10, tris or 1_000_000, 112, 40., [(-16, 4, 8, 4, 5), (-11, 3, 19, 6, 7), (-6, 1, 33, 7.5, 10), (0, 0, 40, 8, 12), (4, -2, 37, 7.5, 11), (7, -3, 19, 6, 9), (12, -5, 22, 5.5, 7), (15, -6, 11, 4, 5)], .45, dict(guano=.5, gold=.7), cover=.35, size=.5, ledge=(6, 12))


@form
def sea_stack_c(b, h, tris):
    """55 m, leaning out to sea, the back of it a broken stair"""
    return stack(b, h or .12, tris or 1_100_000, 123, 55., [(-10, -3, 31, 8, 11), (-4, -2, 51, 9, 14), (0, 0, 55, 9.5, 17), (5, 3, 50, 9.5, 18), (9, 7, 33, 9, 16), (15, 11, 22, 7.5, 12), (21, 14, 10, 5, 7)], .55, dict(guano=.5, mauve=.45, gold=.55), cover=.45, size=.55, ledge=(8, 14))


@form
def sea_stack_d(b, h, tris):
    """74 m, a long wall of rock whose ragged edge climbs to a narrow leaning peak"""
    return stack(b, h or .14, tris or 1_300_000, 134, 74., [(-31, -4, 14, 6, 8), (-24, -2, 31, 9, 12), (-17, 0, 38, 10.5, 16), (-10, 2, 54, 11.5, 19), (-5, 1, 69, 12, 21), (0, 0, 74, 12, 21), (5, -2, 66, 12, 20), (9, -4, 41, 11, 17), (14, -4, 27, 8, 12), (19, -6, 11, 5, 7)], .7, dict(guano=.45, wet=.55, gold=.6), cover=.45, size=.65, ledge=(9, 18))


@form
def sea_stack_e(b, h, tris):
    """104 m, a great leaning wedge, sheer to one hand, its slanting back white with birds"""
    return stack(b, h or .18, tris or 1_500_000, 157, 104., [(-36, 6, 24, 10, 14), (-27, 5, 46, 14, 20), (-18, 2, 71, 17, 28), (-8, 1, 97, 18, 33), (0, 0, 104, 18, 36), (8, -2, 96, 18, 35), (14, -4, 66, 16.5, 30), (22, -4, 47, 14, 23), (30, -7, 22, 9, 13)], 1., dict(guano=.8, pale=.4, wet=.5, gold=.35), cover=.45, size=.8, ledge=(10, 22), chips=.8)


def longwall(b, h, tris, seed, length, tall, depth, look):
    """one lava flow laid open along a hillside: long and low, its height never the same, broken down in two or three places, dying out at both ends. Face towards -y at y = 0, turf behind"""
    rng = np.random.default_rng(seed); st = .25; lo = np.array([-length / 2 - 4, -9.]); n = (int((length + 8) / st) + 1, int((depth + 12) / st) + 1); x, y = np.meshgrid(lo[0] + np.arange(n[0]) * st, lo[1] + np.arange(n[1]) * st, indexing="ij"); u = x[:, :1]
    end = sm(0, 16, length / 2 - np.abs(u)); H = tall * (.74 + .24 * fbm(rng, u, u * 0, 26., 3)) * (.18 + .82 * end)
    for c in rng.uniform(-.38, .38, 3) * length:                                      # where it has come down there is a gap with a slope in it
        H = H * (1 - rng.uniform(.35, .75) * np.exp(-np.abs((u - c) / rng.uniform(3, 7)) ** 2.2))
    front = 1.9 * fbm(rng, u, u * 0 + 5, 21., 3) + .7 * fbm(rng, x, y, 6., 2); q = y - 1.5 - front; k = .52 + .2 * fbm(rng, u, u * 0 + 9, 17., 2); s2 = 2.2 + 1.6 * fbm(rng, u, u * 0 + 3, 15., 2)
    T = np.where(q < 0, -9 + .6 * (q + 12), 0) * 1.; low = np.clip(k * H, .3, None); T = np.where(q >= 0, np.minimum(low, q * 5.), T); T = np.where(q >= np.maximum(s2, .4), np.maximum(T, np.minimum(H, low + (q - np.maximum(s2, .4)) * 5.)), T); T = T + np.where(q > 3, .05 * (q - 3), 0) + .25 * fbm(rng, x, y, 9., 3) * (q > 1); T = np.where(y > depth, -20, T); T = np.where(np.abs(x) > length / 2, -20, T)
    fl = [(tall * .34, "blocky", 1., .2, .3), (tall + 30, "massive", .98, .25, 0.)] if seed % 2 else [(tall * .55, "massive", 1., .2, .4), (tall + 30, "blocky", .97, .3, 0.)]
    sd = solid(np.maximum(T, -20), lo, st, -6., tall + 5., .5); K = crag.Crag(sd, fl, seed, dip=(.012, .0), zmin=-4., wob=.5, scale=.34, col=.7, seam=.8); b.ground = None
    M.build(b, K, h, tris, dict(dict(guano=.05, green=.50, gold=.25, pale=.16, mauve=.16, ochre=.18, wet=.45, tone=.84, tide=False), **look), cover=.95, thick=1.2, steep=1.1, lean=.85, rough_=1.4)
    return [((-.45 * length, -.55 * length, 14.), (0, 4, 3.), 30), ((12., -22., 5.), (-6, 3, tall * .4), 26)]


def nose(b, h, tris, seed, top, wide, look, long_=1.25):
    """a buttress: the broken end of a ridge that comes out of the hill (behind, +y) and falls to the front and both sides at 50 to 60 degrees in steps, with gullies between its ribs and turf on what is not sheer.
    It stands where the land would show a smooth cone or tent (terrain/tents.py): its highest place is over (0, 0), its lowest metres go into the ground."""
    rng = np.random.default_rng(seed); st = .25; r = wide + 4.; n = (int(2 * r / st) + 1, int((r + wide * long_) / st) + 1); x, y = np.meshgrid(-r + np.arange(n[0]) * st, -r + np.arange(n[1]) * st, indexing="ij"); lo = np.array([-r, -r])
    w = wide * np.array([.52, .74, .92, 1., 1., .95]); lean = rng.uniform(-.10, .10); cr = [(lean * wide * q, wide * p, top * k, w[i] * rng.uniform(.9, 1.1), w[i] * rng.uniform(.9, 1.1)) for i, (p, q, k) in enumerate(((-.34, 2., .70), (-.16, 1., .90), (0, 0, 1.), (.30, -1., .97), (.7, -1.6, .94), (long_ + .3, -2., .92)))]
    gl = [(rng.uniform(.05, .8) * wide * 1.6, rng.uniform(.10, .20) * wide, rng.uniform(1.6, 3.2), rng.uniform(-.4, .4), (-1) ** k) for k in range(7)]
    P1 = ((0, 0), (.06, .10), (.22, .30), (.55, .68), (.82, .90), (1, 1)); T = fin(x, y, -8., cr, gl, rng, top / 110., P1, P1)
    for s0, up, wd in ((.10, 3, 2.6), (.34, 5, 3.0), (.52, 2, 2.4), (.9, 3, 3.4)):
        i = np.interp(s0 * 1.7 * wide - .34 * wide, [c[1] for c in cr], np.arange(6)); px, py, ph = (np.interp(i, np.arange(6), [c[k] for c in cr]) for k in range(3)); u, v = x - px - rng.uniform(-3, 3), y - py; q = np.hypot(u / wd, v / wd / 1.4); T = np.maximum(T, np.where(q < 2.6, ph + up - .6 * u - np.maximum(q - .1, 0) * wd * 1.8, -99))
    z, fl = -4., []; K_ = [["massive", "blocky", "columns", "massive", "slabs"], ["blocky", "massive", "massive", "blocky", "columns"], ["massive", "slabs", "massive", "blocky", "massive"]][seed % 3]
    while z < top + 6:
        z += float(rng.uniform(7, 19)); fl.append((z, K_[len(fl) % 5], rng.uniform(.95, 1.05), rng.uniform(.1, .4), rng.uniform(.5, 1.5)))
    C_ = M.contacts(fl, seed, lo, lo + (np.array(n) - 1) * st, (rng.uniform(-.08, .08), .03), .9, st)[:, :n[0], :n[1]]; near = 1 - sm(1., 7., ndi.maximum_filter(T, size=int(6 / st)) - T); T = np.minimum(beds(T, C_, rng, x * 1.6, y * 1.6, .9 * (1 - near), .62), T + 6)
    sd = solid(np.maximum(T, -20), lo, st, -10., top + 9., .5); K = crag.Crag(sd, fl, seed, dip=(0., .03), zmin=-7., wob=.9, scale=.42, col=.85); b.ground = None
    M.build(b, K, h, tris, dict(dict(guano=.10, green=.50, gold=.28, pale=.16, mauve=.16, ochre=.18, wet=.48, tone=.84, tide=False), **look), cover=1.05, thick=2.0, steep=1.2, lean=.95, rough_=1.6)
    return [((-1.6 * top, -2.0 * top, .55 * top), (0, 0, .42 * top), 32), ((1.7 * top, .6 * top, 1.6 * top), (0, .2 * wide, .4 * top), 32)]


@form
def buttress_a(b, h, tris):
    return nose(b, h or .14, tris or 1_100_000, 306, 62., 44., {})


@form
def buttress_b(b, h, tris):
    return nose(b, h or .14, tris or 1_100_000, 317, 54., 46., dict(mauve=.3, green=.6))


@form
def buttress_c(b, h, tris):
    return nose(b, h or .15, tris or 1_200_000, 329, 78., 48., dict(guano=.25, gold=.4))


@form
def flow_long_a(b, h, tris):
    return longwall(b, h or .12, tris or 1_000_000, 211, 118., 10.5, 22., {})


@form
def flow_long_b(b, h, tris):
    return longwall(b, h or .13, tris or 1_200_000, 223, 92., 17., 24., dict(mauve=.45))


@form
def klakkr(b, h, tris):
    """Vardvik's plug: one leaning fin with a broken crest that falls to the north, a long back to the saddle on the land side, an arm to the west, its lowest beds going down to the sea in broken steps, a lookout below the main tooth"""
    gr = b.ground = ground_of(); T, lo, x, y, fl = klakkr_top(gr); sd = solid(np.maximum(T, -20), lo, .5, -8., 262.); K = crag.Crag(sd, fl, 41, ground=gr, dip=DIP, zmin=-6., wob=1.8, shelves=[(212. - ORG[0], ORG[1] + 2054.3, 228.35, 7.5, 6., 1.2), (215. - ORG[0], ORG[1] + 2144., 150.7, 6., 5., 1.5)], facets="soft", seam=2.0)
    M.build(b, K, h or .25, tris or 1_800_000, dict(guano=.14, green=.34, gold=.24, pale=.05, mauve=.16, ochre=.20, wet=.55, tone=.68, tide=True), ground=gr, cover=1.05, thick=3.0, steep=1.25, lean=.95, rough_=1.9, bury=3.)
    c = (0., 0., 130.)
    return [((-330., -330., 60.), c, 40), ((-420., 60., 25.), (-20, 0, 105.), 40), ((330., -120., 190.), c, 40), ((120., 330., 230.), c, 40), ((-10., -10., 640.), (0., 5., 100.), 40), ((-100., -75., 95.), (-20., -30., 120.), 35)]

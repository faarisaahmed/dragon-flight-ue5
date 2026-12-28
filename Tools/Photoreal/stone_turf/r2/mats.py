"""The own material sets of the stone-and-turf buildings (prefix ST_), round 2. The sets of ../mats.py stay as they are: the harbour and timber kits use them. 2K each, OpenGL normals.
  python3 mats.py [names]      reads _cache/polyhaven/tex, _cache/stone_turf/laufas_cc0, Materials; writes Materials/ST_*
Rock     one rock per building: ST_Gneiss / ST_Basalt, and the SAME rock under crust lichen (ST_GneissCrust / ST_BasaltCrust)
Turf     ST_TurfOld / ST_TurfRust: the face of a real Icelandic turf wall (Laufas), quilted from CC0 photographs
Roofs    ST_SodMat: last year's grass lying matted. ST_Thatch: weathered straw.  Ground: ST_Earth, ST_Shingle (alpha = height, for a ragged, dissolving edge)
Wood     ST_Boards: fourteen different silver boards side by side, each one 1/14 of U; never let a board cross that line."""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

PR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "Data", "Photoreal")
M = os.path.join(PR, "Materials")
T = os.path.join(PR, "_cache", "polyhaven", "tex")
LF = os.path.join(PR, "_cache", "stone_turf", "laufas_cc0")
Image.MAX_IMAGE_PIXELS = None
N = 2048
A = lambda *v: np.array(v, "f4")  # noqa: E731


def lin(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype("f4")


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055).astype("f4")


def rd(p, n=N):
    im = Image.open(p)
    if im.mode.startswith("I"):
        a = np.asarray(im).astype("f4")
        a = a / (65535 if a.max() > 255 else 255)
        return np.asarray(Image.fromarray(a).resize((n, n), Image.LANCZOS))
    im = im.convert("RGB")
    return np.asarray(im.resize((n, n), Image.LANCZOS) if im.size != (n, n) else im).astype("f4") / 255


def ph(i, n=N):
    f = lambda k: glob.glob(os.path.join(T, i, k + ".*"))  # noqa: E731
    h = rd(f("disp")[0], n) if f("disp") else None
    if h is not None and h.ndim == 3:
        h = h.mean(-1)
    return lin(rd(f("diff")[0], n)), rd(f("nor_gl")[0], n), rd(f("arm")[0], n), h


def sh(s, k, n=N):
    return rd(os.path.join(M, s, f"T_{s}_{k}_2K.jpg"), n)


g_ = lambda a, s: ndi.gaussian_filter(a, s, mode="wrap")  # noqa: E731


def flat(c, s=300, k=1.0):
    """evens out the slow light of a photo"""
    l = c.mean(-1)
    lo = g_(l, s)
    return c * ((lo.mean() / lo) ** k)[..., None]


def tone(c, mean, sat=1.0, con=1.0, tint=(1, 1, 1)):
    m = c.mean((0, 1))
    c = c / m * m.mean()                                          # neutral on average, its own colour kept as variation
    l = c.mean(-1, keepdims=True)
    c = l + (c - l) * sat
    c = c.mean() * np.clip(c / c.mean(), 1e-3, None) ** con * A(*tint)
    return c / c.mean() * mean


def norm_h(h, s):
    """tileable normal from a height field; s = strength in texels"""
    dx, dy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * .5 * s, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * .5 * s
    n = np.dstack([-dx, dy, np.ones_like(h)])
    return (n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5).astype("f4")


def addn(a, b, k=1.0):
    """adds the slopes of b to a"""
    p, q = a * 2 - 1, b * 2 - 1
    n = np.dstack([p[..., :2] / np.maximum(p[..., 2:], .2) + k * q[..., :2] / np.maximum(q[..., 2:], .2), np.ones(p.shape[:2])])
    return (n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5).astype("f4")


def nz(r, s, n=N):
    x = g_(r.random((n // 4, n // 4)), s * n / 8192)
    return ndi.zoom((x - x.mean()) / x.std(), 4, order=1).astype("f4")


def orm(o, r, m=0.0):
    f = lambda v: np.broadcast_to(np.asarray(v, "f4"), (N, N))  # noqa: E731
    return np.dstack([f(o), f(r), f(m)])


def out(name, c, nor, o, note, tile, src, alpha=None, hm=.02):
    d = os.path.join(M, name)
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    c = np.clip(c, .012, .75)
    fs = {}
    for k, a in (("BaseColor", srgb(c)), ("Normal", nor), ("ORM", o)):
        a = (np.clip(a, 0, 1) * 255 + .5).astype("u1")
        e = "jpg"
        if k == "BaseColor" and alpha is not None:
            a, e = np.dstack([a, (np.clip(alpha, 0, 1) * 255 + .5).astype("u1")]), "png"
        fs[k] = f"T_{name}_{k}_2K.{e}"
        Image.fromarray(a).save(os.path.join(d, fs[k]), **(dict(quality=93 if k != "Normal" else 95, subsampling=0) if e == "jpg" else dict(optimize=True)))
    l = c.mean(-1)
    q = dict(name=name, unreal_name="MI_PR_" + name, tile_m=tile, height_m=hm, mean_linear_albedo=round(float(l.mean()), 4), albedo_p05_p95=[round(float(np.percentile(l, k)), 4) for k in (5, 95)],
             files=fs, normal="OpenGL (+Y)", orm="R occlusion, G roughness, B metal", tileable=True, note=note, sources=src)
    if alpha is not None:
        q["alpha"] = "height of the ground, .51..1: opacity mask = texture alpha x vertex alpha (COLOR_0.a) > 0.5"
    print(name, q["mean_linear_albedo"], c.mean((0, 1)).round(3), q["albedo_p05_p95"], flush=True)
    f = os.path.join(M, "MANIFEST_stone_turf.json")
    j = json.load(open(f)) if os.path.exists(f) else dict(sets={})
    j["about"] = "The own sets of the stone-and-turf buildings; made by Tools/Photoreal/stone_turf (mats.py: ST_GreyFieldstone, ST_Trodden, ST_TurfCrumb, ST_TurfMossy, ST_Water, still used by the harbour and timber kits; r2/mats.py: the rest)."
    j["sets"][name] = q
    json.dump(j, open(f, "w"), indent=1)


P0 = lambda *i: [dict(id=k, page="https://polyhaven.com/a/" + k, licence="CC0") for k in i]  # noqa: E731
LAU = [dict(id="Icelandic_turf_house_-_Wall.jpg", page="https://commons.wikimedia.org/wiki/File:Icelandic_turf_house_-_Wall.jpg", author="Tord Dellsen", licence="CC0"),
       dict(id="Icelandic_turf_house_-_Wall_2.jpg", page="https://commons.wikimedia.org/wiki/File:Icelandic_turf_house_-_Wall_2.jpg", author="Tord Dellsen", licence="CC0")]


# ------------------------------------------------------------------------------------------------ rock
def lichen(r):
    """crust lichen as cover maps, cut out of two scanned lichen rocks. -> grey-green, white, black, ochre (0..1)"""
    c = ph("mossy_rock")[0]
    y = c[..., 1] - c[..., 2]                                        # yellow-green against grey stone
    y = y / y.std()
    a = np.clip((y - .75) / .7, 0, 1)
    l = flat(ph("lichen_rock")[0], 200).mean(-1)
    w = np.clip((l / l.mean() - 1.35) / .6, 0, 1)
    dk = c.mean(-1); dk = np.clip((.60 - dk / g_(dk, 60)) / .25, 0, 1)
    gate = lambda s, lo, hi: np.clip((nz(r, s) - lo) / (hi - lo), 0, 1)  # noqa: E731
    return a * gate(150, -.6, .4), np.roll(w, (311, 97), (0, 1)) * gate(110, -.3, .6), np.roll(dk, 400, 0) * gate(90, -.2, .8), np.roll(a, (900, 500), (0, 1)) * gate(70, .9, 1.5)


def crusted(c, n, o, r, col, k):
    a, w, d, y = lichen(r)
    t = 1 + .35 * (c.mean(-1, keepdims=True) / g_(c.mean(-1), 25)[..., None] - 1)
    for m, q, f in ((d, col[2], .7), (a, col[0], .75), (w, col[1], .85), (y, col[3], .75)):
        m = (m * k * f)[..., None]
        c = c * (1 - m) + A(*q) * t * m
    h = g_(np.maximum(a, w), 1.2)
    n = addn(n, norm_h(h, 2.2), 1)
    o = o.copy(); o[..., 1] = np.clip(o[..., 1] + .1 * h, 0, .97)
    return c, n, o


def gneiss():
    r = np.random.default_rng(11)
    c, n, a, h = ph("rock_08")
    b, bn, _, _ = ph("rock_boulder_dry")
    c, b = flat(c, 260), flat(b, 200)
    w = np.clip(.5 + .5 * nz(r, 120), 0, 1)[..., None]
    c = tone(c, .235, .62, 1.05) * (1 - w * .7) + tone(b, .235, .55, 1.05) * w * .7
    # the foliation of gneiss: thin, bent, light and dark bands along U
    yy, xx = np.mgrid[0:N, 0:N].astype("f4") / N
    ph_ = 9 * yy + .55 * nz(r, 260) * .5 + .10 * nz(r, 60)
    band = np.sin(ph_ * 2 * np.pi) * .5 + .32 * np.sin(ph_ * 2 * np.pi * 3 + 1.3) + .2 * np.sin(ph_ * 2 * np.pi * 7)
    band = band * np.clip(.55 + .5 * nz(r, 90), 0, 1)
    c = c * (1 + .13 * band)[..., None]
    sp = nz(r, 3.0)                                                   # the grain: mica, felspar
    c = c * (1 + .055 * np.clip(sp, -2, 2))[..., None]
    c = c * A(1.035, 1.0, .95)
    n = addn(n, bn, .6)
    o = orm(.75 + .25 * a[..., 0], np.clip(.70 + .22 * a[..., 1], 0, .95))
    c = c / c.mean() * .235
    out("ST_Gneiss", c, n, o, "Grey gneiss: weathered skin of one stone, faint banding along U. No joints.", 1.3, P0("rock_08", "rock_boulder_dry"))
    c2, n2, o2 = crusted(c, n, o, np.random.default_rng(12), ((.33, .335, .235), (.44, .43, .38), (.055, .054, .05), (.36, .24, .06)), .9)
    out("ST_GneissCrust", c2, n2, o2, "ST_Gneiss under crust lichen: weather sides, upper courses. Same stone, same UVs.", 1.3, P0("rock_08", "rock_boulder_dry", "mossy_rock", "lichen_rock"))


def basalt():
    r = np.random.default_rng(21)
    c, n, a, h = ph("seaside_rock")
    b, bn, ba, _ = ph("rock_08")
    v, vn, va, _ = ph("rock_2")
    c, b, v = flat(c, 260), flat(b, 260), flat(v, 200)
    w = np.clip(.45 + .55 * nz(r, 100), 0, 1)[..., None]
    c = tone(c, .115, .8, 1.25) * (1 - w) + tone(b, .125, .55, 1.25) * w
    pit = np.clip(1 - v.mean(-1) / g_(v.mean(-1), 40), 0, 1)
    c = c * (1 - .5 * np.clip(pit * 1.6, 0, 1))[..., None]
    rust = np.clip(nz(r, 80) - 1.0, 0, 1)[..., None] * .5
    c = c * (1 - rust) + c * A(1.5, 1.0, .62) * rust
    c = c * A(1.03, 1.0, .965); c = c / c.mean() * .130
    n = addn(addn(n, bn, .8), vn, .5)
    o = orm(.75 + .25 * a[..., 0], np.clip(.66 + .25 * a[..., 1], 0, .95))
    out("ST_Basalt", c, n, o, "Dark basalt, frost-worn skin of one stone. No joints.", 1.3, P0("seaside_rock", "rock_08", "rock_2"))
    c2, n2, o2 = crusted(c, n, o, np.random.default_rng(22), ((.215, .222, .165), (.33, .325, .29), (.04, .04, .038), (.30, .19, .045)), .85)
    out("ST_BasaltCrust", c2, n2, o2, "ST_Basalt under crust lichen: weather sides, upper courses.", 1.3, P0("seaside_rock", "rock_08", "rock_2", "mossy_rock", "lichen_rock"))


# ------------------------------------------------------------------------------------------------ turf, from the photographs
def quilt(srcs, masks, n, blk, ov, seed, tries=260):
    """image quilting on a torus. srcs: (H, W, C) arrays, masks: allowed block corners"""
    r = np.random.default_rng(seed)
    k = int(np.ceil(n / (blk - ov)))
    st = n / k
    O = np.zeros((n, n, srcs[0].shape[2]), "f4"); done = np.zeros((n, n), bool)
    cand = []
    for q, (s, m) in enumerate(zip(srcs, masks)):
        ok = ndi.minimum_filter(m, size=blk, origin=-(blk // 2 - (blk + 1) % 2) if False else 0)
        yx = np.argwhere(ok[blk // 2:s.shape[0] - blk // 2, blk // 2:s.shape[1] - blk // 2])
        cand.append(np.column_stack([np.full(len(yx), q), yx]))
    cand = np.vstack(cand); used = []; var = [float(q[::7, ::7].var()) for q in srcs]
    for i in range(k):
        for j in range(k):
            y0, x0 = int(i * st), int(j * st)
            iy, ix = (np.arange(blk) + y0) % n, (np.arange(blk) + x0) % n
            cur, dn = O[np.ix_(iy, ix)], done[np.ix_(iy, ix)]
            best = None
            for (q, y, x) in cand[r.integers(0, len(cand), tries)]:
                b = srcs[q][y:y + blk, x:x + blk]
                e = ((b[::3, ::3] - cur[::3, ::3]) ** 2).sum(-1)[dn[::3, ::3]].mean() if dn.any() else 0
                for (q1, y1, x1) in used:                              # the same spot again soon shows as a pattern
                    if q1 == q:
                        e += .72 * max(0, 1 - np.hypot(y - y1, x - x1) / (blk * .62)) * var[q]
                if best is None or e < best[0]:
                    best = (e, b, (q, y, x))
            b = best[1]; used.append(best[2])
            use = np.ones((blk, blk), bool)
            err = ((b - cur) ** 2).sum(-1)
            if dn.any():
                # cut each overlapping border along its cheapest seam
                for side in range(4):
                    d2, e2 = np.rot90(dn, side), np.rot90(err, side)
                    if d2[:ov // 2].mean() < .6:
                        continue
                    e3 = np.where(d2[:ov], e2[:ov], 0.0)
                    c = e3.T.copy()                                    # (blk, ov): walk along the border
                    for z in range(1, blk):
                        p = np.pad(c[z - 1], 1, constant_values=1e9)
                        c[z] += np.minimum(np.minimum(p[:-2], p[1:-1]), p[2:])
                    z = int(np.argmin(c[-1])); cut = np.zeros(blk, int)
                    for w in range(blk - 1, -1, -1):
                        cut[w] = z
                        if w:
                            lo = max(0, z - 1); z = lo + int(np.argmin(c[w - 1][lo:z + 2]))
                    u2 = np.arange(ov)[:, None] >= cut[None]
                    um = np.ones((blk, blk), bool); um[:ov] = u2 | ~d2[:ov]
                    use &= np.rot90(um, -side)
            f = ndi.gaussian_filter(use.astype("f4"), 2.2)[..., None]
            f = np.where(dn[..., None], f, 1)
            O[np.ix_(iy, ix)] = cur * (1 - f) + b * f
            done[np.ix_(iy, ix)] = True
    return O


def photo(f, sc=1.0):
    im = Image.open(os.path.join(LF, f)).convert("RGB")
    if sc != 1:
        im = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
    return lin(np.asarray(im).astype("f4") / 255)


def delight(c, s, k=.85):
    l = c.mean(-1)
    lo = ndi.gaussian_filter(l, s)
    return c * ((l.mean() / np.maximum(lo, 1e-3)) ** k)[..., None]


def crop(c, box):
    x0, y0, x1, y1 = box
    return c[y0:y1, x0:x1]


def turf_h(l):
    """height guessed from the light of a rough, evenly coloured face: dark = deep, at three scales"""
    n = l / np.maximum(g_(l, 70), 1e-3)
    return np.clip(.5 + .30 * (g_(n, 1.0) - 1) * .5 + .45 * (g_(n, 4) - 1) + .55 * (g_(n, 14) - 1), 0, 1)


def turf():
    k = 4048 / 1500                                                    # boxes were read off a 1500 px copy
    B = lambda *b: tuple(int(v * k) for v in b)  # noqa: E731
    w1 = photo("Icelandic_turf_house_-_Wall.jpg")
    src = w1[486 + 720:486 + 2110, 540 + 960:540 + 2850]                # the flat faces, right of and below the grass
    def even(c, s=60, p=.62):
        c = delight(c, s, .9)
        l = np.maximum(c.mean(-1, keepdims=True), 2e-3); m = l.mean()
        return c / l * m * np.clip(l / m, .02, 6) ** p                    # the photographed light is still in the small relief: halve it
    a = [even(src)]
    q = quilt(a, [np.ones(x.shape[:2], bool) for x in a], N, 620, 170, 3, 420)
    c = tone(q, .135, 1.15, 1.0, (1.17, .99, .80))
    h = turf_h(q.mean(-1))
    n = norm_h(h, 12)
    o = orm(np.clip(.45 + 1.0 * h, .3, 1), np.clip(.88 + .1 * h, 0, 1))
    r = np.random.default_rng(4)
    old = np.clip(.5 + .5 * nz(r, 130), 0, 1)[..., None]                # paler where it dries, browner in the damp
    c = c * (A(1.06, 1.05, 1.04) * old + A(1.0, .94, .87) * (1 - old))
    c = c / c.mean() * .135
    out("ST_TurfOld", c, n, o, "Face of an old turf wall: dry, crumbling, roots and thin beds. Quilted from the photograph of a real wall (de-lit).", .95, LAU[:1], hm=.03)
    # wall moss: rust, orange, olive
    m1 = [delight(crop(w1, B(*b)), 70) for b in ((190, 880, 340, 960), (270, 985, 405, 1080))]
    w2 = photo("Icelandic_turf_house_-_Wall_2.jpg", 1.75)
    k2 = k * 1.75
    B2 = lambda *b: tuple(int(v * k2) for v in b)  # noqa: E731
    m2 = [delight(crop(w2, B2(*b)), 90) for b in ((500, 755, 640, 900), (560, 920, 700, 1010), (640, 800, 760, 930), (520, 860, 640, 1000))]
    s = [np.nan_to_num(x) / np.nanmean(x) for x in m2]
    q2 = quilt(s, [np.ones(x.shape[:2], bool) for x in s], N, 260, 70, 2)
    l2 = q2.mean(-1, keepdims=True)
    l2 = np.maximum(l2, 1e-3)
    chroma = np.clip(q2 / l2, .2, 3)
    var = np.clip(.5 + .55 * nz(r, 45), 0, 1)[..., None]
    rust, olive, gold = A(1.42, .96, .44), A(1.12, 1.16, .52), A(1.55, 1.05, .34)
    y = np.clip(nz(r, 60) - .8, 0, 1)[..., None]
    hue = (rust * (1 - var) + olive * var) * (1 - y) + gold * y
    mc = .125 * l2 ** .9 * (.35 * chroma + .65 * hue)
    cov = np.clip(.62 + .75 * nz(r, 55) + .35 * nz(r, 12) + 1.1 * (h - .5), 0, 1) ** 1.2
    cov = np.clip(cov, 0, .94)[..., None]
    mh = turf_h(q2.mean(-1))
    hh = h * (1 - cov[..., 0]) + (.62 + .5 * (mh - .5)) * cov[..., 0]
    c2 = c * (1 - cov) + mc * cov
    out("ST_TurfRust", c2 / c2.mean() * .135, norm_h(hh, 15), orm(np.clip(.5 + hh, .3, 1), .95), "The same turf grown over in patches by rust, orange and olive wall moss.", .95, LAU, hm=.03)


# ------------------------------------------------------------------------------------------------ roofs, ground, peat
def sod():
    r = np.random.default_rng(31)
    c, n, a, h = ph("withered_grass")
    g, gn, _, _ = ph("leafy_grass")
    c = flat(c, 200)
    c = tone(c, .20, .9, 1.25, (1.14, 1.0, .72))
    g = tone(flat(g, 200), .14, 1.0, 1.1, (.92, 1.12, .48))
    w = np.clip(.30 + .60 * nz(r, 70) + .25 * nz(r, 14), 0, .85)[..., None]
    c = c * (1 - w) + (c / c.mean() * .5 + .5) * g * w
    out("ST_SodMat", c / c.mean() * .165, addn(n, gn, .5), orm(np.clip(a[..., 0] * 1.05, .3, 1), .95), "The mat under the grass of a sod roof: last year's grass lying flat, moss and new shoots in it.", 1.5, P0("withered_grass", "leafy_grass"), hm=.03)


def thatch():
    c, n, a, h = ph("reed_roof_04")
    k = 330                                                         # the top of that photo is the ridge capping: take the plain part and close it by a cross-fade
    def close(x):
        y = x[k:N - 60].copy(); m = 220
        f = np.linspace(0, 1, m)[(...,) + (None,) * (x.ndim - 1)]
        y[:m] = y[:m] * f + y[-m:] * (1 - f)
        y = y[:-m]
        im = [np.asarray(Image.fromarray(q).resize((N, N), Image.LANCZOS)) for q in (np.moveaxis(y, -1, 0) if y.ndim == 3 else y[None]).astype("f4")]
        return np.dstack(im) if y.ndim == 3 else im[0]
    c, n, o = close(c), close(n), close(a)
    c = tone(flat(c, 160), .205, .8, 1.1, (1.10, 1.0, .80))
    out("ST_Thatch", c, n, orm(np.clip(o[..., 0], .3, 1), .92), "Weathered straw thatch. V up = up the roof.", 1.5, P0("reed_roof_04"), hm=.03)


def ground():
    r = np.random.default_rng(41)
    c, n, a, h = ph("brown_mud_dry")
    h = (h - h.min()) / np.ptp(h)
    sm = lin(sh("MudStraw", "BaseColor"))
    c = tone(flat(c, 260), .155, .55, .9, (1.20, 1.0, .74))
    w = np.clip(.15 + .30 * nz(r, 40), 0, .6)[..., None]
    c = c * (1 - w) + tone(sm, .14, .8, .8, (1.18, 1.0, .74)) * w
    rk = lambda x: np.argsort(np.argsort(x.ravel())).reshape(x.shape).astype("f4") / x.size * .49 + .51  # noqa: E731   (even spread .51..1: vertex alpha 1 / (2 - cover) then shows just that cover)
    al = rk(.35 * g_(h, 1.0) / h.std() + .55 * nz(r, 1.6) + .45 * nz(r, 4) + .30 * nz(r, 11))    # goes out in crumbs, not in flakes
    out("ST_Earth", c, n, orm(np.clip(a[..., 0], .4, 1), np.clip(.80 + .15 * a[..., 1], 0, .97)), "Trodden earth at doors and on paths, half dry, chaff in it.", 1.9, P0("brown_mud_dry"), alpha=al)
    c, n, a, h = ph("ganges_river_pebbles")
    h = (h - h.min()) / np.ptp(h)
    c = tone(flat(c, 260), .165, .40, 1.05, (1.04, 1.0, .93))
    al = rk(g_(h, .8) / h.std() + .30 * nz(r, 2) + .35 * nz(r, 25))
    out("ST_Shingle", c, n, orm(np.clip(a[..., 0], .35, 1), np.clip(a[..., 1], .5, .95)), "Beach shingle: grey basalt and gneiss pebbles.", 1.5, P0("ganges_river_pebbles"), alpha=al)


def peat():
    r = np.random.default_rng(51)
    c, n, o = lin(sh("Peat", "BaseColor")), sh("Peat", "Normal"), sh("Peat", "ORM")
    w = photo("Icelandic_turf_house_-_Wall.jpg")
    k = 4048 / 1500
    a = [delight(crop(w, tuple(int(v * k) for v in b)), 60) for b in ((1210, 60, 1370, 200), (1000, 180, 1150, 420), (930, 800, 1290, 980))]
    q = quilt(a, [np.ones(x.shape[:2], bool) for x in a], N, 280, 80, 3)
    h = turf_h(q.mean(-1))
    q = q / q.mean() ; ql = np.maximum(q.mean(-1, keepdims=True), .02); q = q / ql * np.minimum(ql, 2.2) ** .5
    c = tone(q, .056, .8, 1.0, (1.18, 1.0, .82)) * (.8 + .4 * np.clip(.5 + .5 * nz(r, 90), 0, 1))[..., None]
    out("ST_PeatDry", c / c.mean() * .056, norm_h(h, 14), orm(np.clip(.5 + h, .3, 1), .95), "Cut peat, dried: brown-black, fibrous, crumbling.", .9, LAU[:1], hm=.02)


# ------------------------------------------------------------------------------------------------ boards
def boards():
    n = 14
    w = N // n
    C, Nn, O = np.zeros((N, N, 3), "f4"), np.zeros((N, N, 3), "f4"), np.zeros((N, N, 3), "f4")
    Nn[...] = (.5, .5, 1)
    r = np.random.default_rng(61)
    src = []
    for i, m in (("brown_planks_03", 9), ("wood_planks_grey", 5)):
        c, nn, a, _ = ph(i, 4096)
        l = ndi.gaussian_filter1d(c.mean((0, -1)), 3)
        x = [int(v) for v in np.argsort(l) if True][:4000]
        cut = []                                                      # the dark gaps between the boards
        for v in x:
            if all(min(abs(v - q), 4096 - abs(v - q)) > 4096 / m * .6 for q in cut):
                cut.append(v)
            if len(cut) == m:
                break
        cut = sorted(cut)
        for p, q in zip(cut, cut[1:] + [cut[0] + 4096]):
            ix = np.arange(p + 34, q - 34) % 4096
            src.append((i, c[:, ix], nn[:, ix], a[:, ix]))
    print("boards found:", len(src))
    for k in range(n):
        i, c, nn, a = src[k % len(src)]
        c = c.copy()
        if i == "wood_planks_grey":                                     # its row of modern screws: covered with the board's own wood from lower down
            y0, y1 = 480, 760
            f = np.clip(np.minimum(np.arange(y0, y1) - y0, y1 - np.arange(y0, y1)) / 60, 0, 1)[:, None, None]
            for x in (c, nn, a):
                x[y0:y1] = x[y0:y1] * (1 - f) + x[y0 + 1500:y1 + 1500] * f
        rs = lambda x: np.dstack([np.asarray(Image.fromarray(x[..., z]).resize((w, N), Image.LANCZOS)) for z in range(3)])  # noqa: E731
        c, nn, a = rs(c), rs(nn), rs(a)
        lo = ndi.gaussian_filter(c.mean(-1), (200, 40), mode=("wrap", "nearest"))
        c = c * (lo.mean() / lo)[..., None] ** .6
        val = r.uniform(.185, .275)
        warm = r.normal(0, .035)
        c = tone(c, val, .8, r.uniform(1.15, 1.45), (1.04 + warm, 1.0, .945 - warm))
        s = slice(k * w, (k + 1) * w)
        C[:, s], Nn[:, s], O[:, s] = c, nn, a
    C[:, n * w:], Nn[:, n * w:], O[:, n * w:] = C[:, n * w - 1:n * w], Nn[:, n * w - 1:n * w], O[:, n * w - 1:n * w]
    Nn[..., :2] = .5 + (Nn[..., :2] - .5) * 1.5
    out("ST_Boards", C, Nn, orm(O[..., 0], np.clip(.72 + .2 * O[..., 1], 0, .95)), "Fourteen weathered silver boards side by side, grain along V, one per 1/14 of U (no gaps drawn). Put each modelled board inside one of them.", 2.0, P0("brown_planks_03", "wood_planks_grey"))


def stockfish():
    """U 0..0.5 the dried skin round the body (0.25 = the back), 0.5..1 the flesh inside (0.75 = the backbone); V 0 tail .. 1 neck"""
    r = np.random.default_rng(77)
    an = lambda sv, su: (lambda x: (x - x.mean()) / x.std())(ndi.gaussian_filter(r.random((N, N)).astype("f4"), (sv, su), mode="wrap"))  # noqa: E731
    U, V = np.meshgrid((np.arange(N) + .5) / N, (np.arange(N) + .5) / N)
    k = np.abs(U * 4 - 1) ; ln = lambda x: x[..., None]  # noqa: E731                                    # skin: 0 the back .. 1 the belly
    back, belly = A(.175, .143, .092), A(.41, .335, .210)
    w = np.clip((k - .30 + .10 * an(60, 40)) / .45, 0, 1)
    w = w * w * (3 - 2 * w)
    c = back * (1 - ln(w)) + belly * ln(w)
    sp = np.clip((an(9, 7) + .5 * an(4, 4) - .75) / .5, 0, 1) * np.clip(1.25 - k * 1.3, 0, 1)             # the spots of the living fish, faded
    c = c * (1 - .42 * ln(sp) * A(.8, 1.0, 1.25))
    ll = np.exp(-((k - .42 - .05 * np.clip(V - .6, 0, 1) * 2) / .018) ** 2)                            # side line
    c = c * (1 - ln(ll) * .5) + A(.40, .35, .26) * ln(ll) * .5
    fl = np.clip((an(70, 26) + .35 * an(6, 6) - 1.0) / .9, 0, 1)                                        # skin scuffed off: flesh shows
    c = c * (1 - .75 * ln(fl)) + A(.43, .33, .19) * .75 * ln(fl)
    bl = np.clip((an(120, 50) - .9) / .8, 0, 1)
    c = c * (1 - .35 * ln(bl) * A(.7, 1.0, 1.2))
    cr = an(70, 5) ; cr2 = an(16, 22) ; pl = an(3, 3)                                                    # folds along, wrinkles across, grain
    c = c * np.exp(ln(.10 * cr + .06 * cr2 + .05 * pl))
    h = .9 * cr + .45 * cr2 + .16 * pl - .5 * fl
    kf = np.abs(U * 4 - 3)                                                                                # flesh
    f = A(.45, .345, .195) * np.exp(ln(.10 * an(90, 60) + .05 * an(14, 14)))
    chev = ((V * 26 + kf * 2.2 + .25 * an(60, 60)) % 1)
    ch = np.exp(-((chev - .5) / .10) ** 2)
    f = f * (1 - .32 * ln(ch) * A(.7, 1.0, 1.25))
    sp2 = np.exp(-(kf / .10) ** 2)
    f = f * (1 - .72 * ln(sp2) * A(.75, 1.0, 1.1)) * (1 - .30 * ln(np.clip((an(50, 30) - .8) / .8, 0, 1)) * A(.6, 1.0, 1.2))
    fi = an(60, 2.5)
    f = f * np.exp(ln(.10 * fi))
    hf = .5 * fi - 1.2 * ch + .3 * an(20, 14)
    s_ = U < .5
    c, h = np.where(ln(s_), c, f), np.where(s_, h, hf)
    ph_ = np.clip(.75 + .12 * g_(h, 2), .35, 1)
    out("ST_Stockfish", c, norm_h(g_(h, 1.2) * .02, 95), orm(ph_, np.clip(np.where(s_, .50, .62) + .07 * an(12, 12), .3, .9)), "Wind-dried cod: U 0..0.5 skin (0.25 = the back), 0.5..1 flesh (0.75 = the backbone), V tail to neck. Drawn from measured colours of dried cod, no photograph in it.", 1.0, [])


ALL = dict(stockfish=stockfish, gneiss=gneiss, basalt=basalt, turf=turf, sod=sod, thatch=thatch, ground=ground, peat=peat, boards=boards)
if __name__ == "__main__":
    for k in sys.argv[1:] or ALL:
        ALL[k]()

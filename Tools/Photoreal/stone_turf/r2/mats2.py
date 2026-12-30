"""Material sets of the repair round (pass 2), beside those of mats.py and with the same functions:  bl.py --cmd python3 Tools/Photoreal/stone_turf/r2/mats2.py [names]
ST_SodCut    the cut, weathered face of old turf: fine brown fibre and crumbs, no cracks and no big flakes (those made the walls read as rock). From a CC0 photograph of a real turf wall
ST_SodMoss   the same face under rust, orange and olive wall moss
ST_Peat      dried peat: dark red-brown, fibrous
ST_Straw     weathered straw in the colour of the straws that lie on it
ST_Cod       wind-dried cod: skin, flesh and fins. Drawn
ST_Planks    the fourteen boards of ST_Boards without the chalk-white scratches"""
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi

import mats as Q
from mats import A, LAU, N, P0, addn, delight, flat, g_, lin, norm_h, nz, orm, out, ph, photo, quilt, rd, sh, tone, turf_h

ACG = lambda *i: [dict(id=k, page="https://ambientcg.com/view?id=" + k, licence="CC0") for k in i]  # noqa: E731


def _faces():
    """the photograph's flat turf faces, evened, and where no crack, bleached flake or grass is near"""
    w = photo("Icelandic_turf_house_-_Wall.jpg")[1206:2690, 1500:3400]
    l = w.mean(-1)
    m = ndi.gaussian_filter(l, 9); big = ndi.gaussian_filter(l, 90)
    sat = (w.max(-1) - w.min(-1)) / np.maximum(l, 1e-3)
    bad = (m < big * .36) | (m > big * 1.75) | (ndi.gaussian_filter(sat, 6) > 1.15)
    bad = ndi.binary_opening(bad, iterations=3)
    c = delight(w, 34, .95)
    k = np.maximum(c.mean(-1, keepdims=True), 2e-3); mm = k.mean()
    return c / k * mm * np.clip(k / mm, .03, 5) ** .66, ~ndi.binary_dilation(bad, iterations=4)


def sodcut():
    c, ok = _faces()
    print("clean share", ok.mean().round(2))
    q = quilt([c], [ok], N, 210, 60, 5, 500)
    r = np.random.default_rng(11)
    h = turf_h(q.mean(-1))
    n = norm_h(ndi.gaussian_filter(h, .8, mode="wrap"), 9)
    slow = np.clip(.5 + .5 * nz(r, 150), 0, 1)[..., None]
    q = tone(q, .130, 1.1, .95, (1.19, .985, .77)) * (A(1.07, 1.05, 1.03) * slow + A(.97, .93, .88) * (1 - slow))
    q = q / q.mean() * .130
    out("ST_SodCut", q, n, orm(np.clip(.5 + .9 * h, .35, 1), .96), "Cut face of old turf: fibre, crumbs, no cracks. Quilted from the clean parts of a photograph of a real wall (de-lit).", .85, LAU[:1], hm=.02)
    m = lin(sh("ST_TurfRust", "BaseColor")) if os.path.exists(os.path.join(Q.M, "ST_TurfRust")) else None
    # moss: broad soft cushions of one plant, not flakes
    var = np.clip(.5 + .5 * nz(r, 50), 0, 1)[..., None]
    y = np.clip(nz(r, 34) - .9, 0, 1)[..., None]
    hue = (A(1.36, .98, .40) * (1 - var) + A(1.06, 1.14, .50) * var) * (1 - y) + A(1.5, 1.08, .36) * y
    gm, gn, _, gh = ph("leafy_grass")
    gl = flat(gm, 60).mean(-1, keepdims=True); gl = gl / gl.mean()
    mc = .118 * hue * np.clip(gl, .3, 2.2) ** .75
    cov = np.clip(.50 + .55 * nz(r, 60) + .30 * nz(r, 9) + 1.0 * (h - .5), 0, 1) ** 1.3
    cov = np.clip(cov, 0, .90)[..., None]
    c2 = q * (1 - cov) + mc * cov
    out("ST_SodMoss", c2 / c2.mean() * .128, addn(n, gn, .55), orm(np.clip(.5 + .9 * h, .35, 1), .95), "ST_SodCut grown over in patches by rust, orange and olive wall moss.", .85, LAU[:1] + P0("leafy_grass"), hm=.02)
    del m


def peat():
    d = os.path.join(Q.PR, "_cache", "ambientcg", "Ground048")
    f = {k: next(os.path.join(d, x) for x in os.listdir(d) if k in x and x.endswith((".jpg", ".png"))) for k in ("Color", "NormalGL", "Roughness")}
    c, n = lin(rd(f["Color"])), rd(f["NormalGL"])
    r = np.random.default_rng(12)
    w, ok = _faces()
    q = quilt([w], [ok], N, 210, 60, 9, 300)
    ql = q.mean(-1, keepdims=True); ql = ql / ql.mean()
    c = tone(flat(c, 120), .062, .72, .9, (1.24, .985, .775))
    s = np.clip(.45 + .5 * nz(r, 60), 0, 1)[..., None]
    c = c * (1 - s) + tone(q, .062, 1.0, .9, (1.24, .985, .775)) * s
    # pale rootlets lying in it
    f_ = ndi.zoom(np.abs(ndi.gaussian_filter1d(r.random((N // 2, N // 2)).astype("f4"), 26, axis=1, mode="wrap") - .5), 2, order=1)
    f_ = np.clip((f_ / f_.std() - 3.1) / .8, 0, 1)
    c = c * (1 - .5 * f_[..., None]) + A(.20, .145, .085) * .5 * f_[..., None]
    h = np.clip(.5 + .28 * (ql[..., 0] - 1), 0, 1)
    out("ST_Peat", c / c.mean() * .062, addn(n, norm_h(g_(h, 1.0), 7), .8), orm(np.clip(.55 + h * .6, .35, 1), .97), "Cut and dried peat: dark red-brown, rootlets, crumbs.", .8, LAU[:1] + ACG("Ground048"), hm=.02)


def straw():
    c, n, o = lin(sh("ST_Thatch", "BaseColor")), sh("ST_Thatch", "Normal"), sh("ST_Thatch", "ORM")
    l = c.mean(-1, keepdims=True); l = l / l.mean()
    r = np.random.default_rng(13)
    v = np.clip(.5 + .5 * nz(r, 90), 0, 1)[..., None]
    t = A(.232, .178, .098) * v + A(.190, .158, .104) * (1 - v)                       # straw yellow where it is young, brown-grey where the rain sits
    k = np.clip(l, .12, 1.9) ** .82
    c = t * k / k.mean()
    out("ST_Straw", c, n, orm(np.clip(o[..., 0], .3, 1), .93), "Weathered straw thatch, the colour of the loose straws on it. V up = up the roof.", 1.5, P0("reed_roof_04"), hm=.03)


def planks():
    c, n, o = lin(sh("ST_Boards", "BaseColor")), sh("ST_Boards", "Normal"), sh("ST_Boards", "ORM")
    w = N // 14
    C = c.copy()
    med = lambda x: ndi.median_filter(np.concatenate([x[-24:], x, x[:24]]), size=(41, 13))[24:-24]  # noqa: E731
    for k in range(14):
        s = slice(k * w, (k + 1) * w)
        x = c[:, s]; l = x.mean(-1)
        md = med(l)
        hot = np.clip((l / np.maximum(md, 1e-3) - 1.32) / .25, 0, 1)
        hot = ndi.grey_dilation(hot, size=(5, 5)); hot = ndi.gaussian_filter(hot, 1.2)
        rp = np.roll(x, 233, 0); rl = rp.mean(-1)                                  # wood from elsewhere on the same board
        rm = med(rl)
        rp = rp / np.maximum(rl, 1e-3)[..., None] * np.minimum(rl, rm * 1.12)[..., None] * (md / np.maximum(rm, 1e-3))[..., None]
        C[:, s] = x * (1 - hot[..., None]) + rp * hot[..., None]
        print("board", k, "scratched", round(float((hot > .5).mean()), 3), end="; ")
    out("ST_Planks", C / C.mean() * c.mean(), n, orm(o[..., 0], o[..., 1]), "Fourteen weathered silver boards side by side, grain along V, one per 1/14 of U. ST_Boards with its bright scratches taken out.", 2.0, P0("brown_planks_03", "wood_planks_grey"))


def cod():
    """U 0..0.5 the skin (0.25 = the back, 0 and 0.5 the belly), 0.5..0.9 the flesh inside (0.7 = the backbone), 0.9..1 fins, rays along U; V 0 tail .. 1 neck. One fish is about .60 m long and .30 m round."""
    r = np.random.default_rng(21)
    an = lambda sv, su: (lambda x: (x - x.mean()) / x.std())(ndi.gaussian_filter(r.random((N, N)).astype("f4"), (sv, su), mode="wrap"))  # noqa: E731
    ln = lambda x: x[..., None]  # noqa: E731
    ss = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))  # noqa: E731
    U, V = np.meshgrid((np.arange(N) + .5) / N, (np.arange(N) + .5) / N)
    k = np.abs(U * 4 - 1)
    # leathery wrinkles: ridges of warped noise, coarse along the body and a fine net between them
    wx, wy = 26 * an(38, 38), 26 * an(38, 38)
    warp = lambda x: ndi.map_coordinates(x, [np.arange(N)[:, None] + wy, np.arange(N)[None] + wx], order=1, mode="wrap")  # noqa: E731
    w1 = 1 - np.clip(np.abs(warp(an(46, 13))) * 1.25, 0, 1); w2 = 1 - np.clip(np.abs(warp(an(12, 7))) * 1.3, 0, 1); w3 = 1 - np.clip(np.abs(an(4, 3.4)) * 1.3, 0, 1)
    back, flank, belly = A(.150, .131, .092), A(.285, .252, .180), A(.44, .385, .275)
    a = ss(k + .07 * an(44, 30), .10, .50); b = ss(k + .08 * an(60, 40), .48, .86)
    c = back * (1 - ln(a)) + (flank * (1 - ln(b)) + belly * ln(b)) * ln(a)
    # the brown lattice of spots of a cod, faded, over back and flank
    sp = np.clip((warp(an(11, 10)) + .45 * an(5, 5) - .25) / .55, 0, 1) * ss(1 - k, .22, .65)
    c = c * (1 - .50 * ln(sp) * A(.78, 1.0, 1.22))
    side = np.exp(-((k - (.44 + .10 * ss(V, .55, .95))) / .020) ** 2) * (.75 + .25 * an(30, 9)).clip(0, 1)
    c = c * (1 - .62 * ln(side)) + A(.50, .455, .36) * .62 * ln(side)
    grs = np.clip((an(26, 26) + .5 * an(7, 7) - 1.35) / .6, 0, 1)                    # salt and dried slime, dull white
    c = c * (1 - .35 * ln(grs)) + A(.48, .46, .40) * .35 * ln(grs)
    oil = np.clip((an(80, 34) - .7) / .9, 0, 1)
    c = c * (1 - .40 * ln(oil) * A(.55, 1.0, 1.3))
    c = c * np.exp(ln(.16 * (w1 - .5) + .10 * (w2 - .5) + .05 * an(2, 2)))
    h = 1.3 * w1 + .55 * w2 + .22 * w3 - .5 * sp
    # flesh: cream to amber, muscle flakes as wide chevrons that have shrunk apart, blood dark along the bone
    kf = np.abs((U - .7) / .2)
    f = A(.50, .395, .225) * (1 - ln(ss(kf, .2, 1)) * A(.18, .26, .38))
    ch = (V * 15 + kf * 1.5 + .30 * an(70, 60) + .10 * an(14, 14)) % 1
    ch = np.exp(-((ch - .5) / (.05 + .035 * an(50, 40).clip(-1, 1))) ** 2) * (.55 + .45 * an(24, 20)).clip(0, 1)
    f = f * (1 - .42 * ln(ch) * A(.7, 1.0, 1.3)) * np.exp(ln(.09 * an(36, 22) + .05 * an(5, 5)))
    bone = np.exp(-((kf + .02 * an(40, 9)) / .11) ** 2)
    f = f * (1 - .74 * ln(bone) * A(.72, 1.0, 1.12)) * (1 - .34 * ln(np.clip((an(34, 24) - .9) / .8, 0, 1)) * A(.5, 1.0, 1.25))
    hf = -1.3 * ch + .5 * an(9, 7) + .5 * bone
    # fins: thin dry skin between rays
    t = (U - .9) / .1
    ray = np.abs(((V * 95 + .10 * an(40, 30)) % 1) - .5) * 2
    fin = A(.235, .190, .120) * (1 - ln(ss(ray, .35, .9)) * .55) * np.exp(ln(.12 * an(12, 12))) * (1 - .35 * ln(ss(t, .5, 1)))
    hr = 1.1 * (1 - ray)
    s_, z_ = U < .5, U >= .9
    c = np.where(ln(z_), fin, np.where(ln(s_), c, f)); h = np.where(z_, hr, np.where(s_, h, hf))
    out("ST_Cod", c, norm_h(g_(h, 1.1) * .02, 120), orm(np.clip(.80 + .10 * g_(h, 2), .4, 1), np.clip(np.where(s_, .52, .66) + .08 * an(12, 12), .32, .92)), "Wind-dried cod: U 0..0.5 skin (0.25 = the back), 0.5..0.9 flesh (0.7 = the backbone), 0.9..1 fins; V tail to neck. Drawn, no photograph in it.", 1.0, [])


ALL = dict(sod=sodcut, peat=peat, straw=straw, planks=planks, cod=cod)
if __name__ == "__main__":
    for k_ in sys.argv[1:] or ALL:
        ALL[k_]()

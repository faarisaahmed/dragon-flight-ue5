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
    # moss: broad soft cushions of one plant, not flakes
    var = np.clip(.5 + .5 * nz(r, 50), 0, 1)[..., None]
    y = np.clip(nz(r, 34) - .9, 0, 1)[..., None]
    hue = (A(1.34, .96, .42) * (1 - var) + A(1.16, 1.07, .50) * var) * (1 - y) + A(1.5, 1.08, .36) * y
    gm, gn, _, gh = ph("leafy_grass")
    gl = flat(gm, 60).mean(-1, keepdims=True); gl = gl / gl.mean()
    mc = .118 * hue * np.clip(gl, .3, 2.2) ** .75
    cov = np.clip(.50 + .55 * nz(r, 60) + .30 * nz(r, 9) + 1.0 * (h - .5), 0, 1) ** 1.3
    cov = np.clip(cov, 0, .78)[..., None]
    c2 = q * (1 - cov) + mc * cov
    out("ST_SodMoss", c2 / c2.mean() * .128, addn(n, gn, .55), orm(np.clip(.5 + .9 * h, .35, 1), .95), "ST_SodCut grown over in patches by rust, orange and olive wall moss.", .85, LAU[:1] + P0("leafy_grass"), hm=.02)


def peat():
    d = os.path.join(Q.PR, "_cache", "ambientcg", "Ground048")
    f = {k: next(os.path.join(d, x) for x in os.listdir(d) if k in x and x.endswith((".jpg", ".png"))) for k in ("Color", "NormalGL", "Roughness")}
    c, n = lin(rd(f["Color"])), rd(f["NormalGL"])
    r = np.random.default_rng(12)
    w, ok = _faces()
    q = quilt([w], [ok], N, 210, 60, 9, 300)
    ql = q.mean(-1, keepdims=True); ql = ql / ql.mean()
    c = tone(flat(c, 120), .088, .72, .9, (1.42, .955, .665))
    s = np.clip(.45 + .5 * nz(r, 60), 0, 1)[..., None]
    c = c * (1 - s) + tone(q, .088, 1.0, .9, (1.42, .955, .665)) * s
    l = c.mean(-1, keepdims=True); m = ndi.gaussian_filter(l[..., 0], 14, mode="wrap")[..., None]
    c = c * np.minimum(1, m * 1.9 / np.maximum(l, 1e-4))                            # pale litter in the photograph would repeat
    c = c * .8 + c.mean(-1, keepdims=True) * A(1.42, .95, .66) * .2
    h = np.clip(.5 + .28 * (ql[..., 0] - 1), 0, 1)
    out("ST_Peat", c / c.mean() * .080, addn(n, norm_h(g_(h, 1.0), 7), .8), orm(np.clip(.55 + h * .6, .35, 1), .97), "Cut and dried peat: dark red-brown, rootlets, crumbs.", .8, LAU[:1] + ACG("Ground048"), hm=.02)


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
        hot = np.clip((l / np.maximum(md, 1e-3) - 1.62) / .30, 0, 1)
        hot = ndi.grey_dilation(hot, size=(3, 3)); hot = ndi.gaussian_filter(hot, .9)
        rp = np.roll(x, 233, 0); rl = rp.mean(-1)                                  # wood from elsewhere on the same board
        rm = med(rl)
        rp = rp / np.maximum(rl, 1e-3)[..., None] * np.minimum(rl, rm * 1.35)[..., None] * (md / np.maximum(rm, 1e-3))[..., None]
        C[:, s] = x * (1 - hot[..., None]) + rp * hot[..., None]
        print("board", k, "scratched", round(float((hot > .5).mean()), 3), end="; ")
    out("ST_Planks", C / C.mean() * c.mean(), n, orm(o[..., 0], o[..., 1]), "Fourteen weathered silver boards side by side, grain along V, one per 1/14 of U. ST_Boards with its bright scratches taken out.", 2.0, P0("brown_planks_03", "wood_planks_grey"))


def cod():
    """U 0..0.5 the skin (0.25 = the back, 0 and 0.5 the belly), 0.5..0.9 the flesh inside (0.7 = the backbone), 0.9..1 fins, rays along U; V 0 tail .. 1 neck. One fish is about .60 m long and .30 m round."""
    r = np.random.default_rng(31)
    an = lambda sv, su: (lambda x: (x - x.mean()) / x.std())(ndi.gaussian_filter(r.random((N, N)).astype("f4"), (sv, su), mode="wrap"))  # noqa: E731
    ln = lambda x: x[..., None]  # noqa: E731
    ss = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))  # noqa: E731
    U, V = np.meshgrid((np.arange(N) + .5) / N, (np.arange(N) + .5) / N)
    k = np.abs(U * 4 - 1)                                                             # 0 back .. 1 belly
    wx, wy = 14 * an(44, 44) + 4 * an(12, 12), 14 * an(44, 44) + 4 * an(12, 12)
    warp = lambda x: ndi.map_coordinates(x, [np.arange(N)[:, None] + wy, np.arange(N)[None] + wx], order=1, mode="wrap")  # noqa: E731
    # muscle segments under the shrunken skin: narrow W-shaped bands, one every 11 mm, never all the way and never evenly strong
    zig = lambda q: np.interp(q, [0, .22, .46, .72, 1.0], [0, .9, .1, 1.0, .5])  # noqa: E731
    seg = lambda q, d: .5 + .5 * np.cos(2 * np.pi * (V * 52 - zig(q) * 2.6 + .16 * an(46, 30) + d))  # noqa: E731
    vis = np.clip(.40 + .55 * an(70, 60), 0, 1)
    # skin: leathery, fine creases along the fish and a grain of tiny scales
    wr = 1 - np.clip(np.abs(an(34, 13)) * 1.2, 0, 1); wr2 = 1 - np.clip(np.abs(an(9, 5)) * 1.3, 0, 1); gr = an(1.7, 1.5)
    back, flank, belly = A(.108, .096, .074), A(.262, .238, .188), A(.445, .412, .335)
    a = ss(k + .05 * an(44, 30), .14, .50); b = ss(k + .06 * an(60, 40), .50, .84)
    c = back * (1 - ln(a)) + (flank * (1 - ln(b)) + belly * ln(b)) * ln(a)
    sp = ss(warp(an(8, 7)) + .55 * an(3, 3), .55, 1.5) * ss(1 - k, .30, .62)             # the cod's spots, faded, denser to the back
    c = c * (1 - .42 * ln(sp) * A(.80, 1.0, 1.15))
    side = np.exp(-((k - (.47 - .12 * ss(V, .50, .90) + .008 * an(40, 90))) / .013) ** 2) * np.clip(.75 + .3 * an(30, 9), 0, 1)     # the pale side line
    c = c * (1 - .55 * ln(side)) + A(.50, .47, .39) * .55 * ln(side)
    m_ = seg(k, 0) * vis * ss(k, .06, .2) * (1 - .5 * ss(k, .8, 1))
    c = c * np.exp(ln(.10 * (m_ - .4)))
    grs = ss(an(30, 20) + .5 * an(6, 6), 1.2, 2.2)                                       # dried slime and salt, dull white
    c = c * (1 - .30 * ln(grs)) + A(.50, .485, .43) * .30 * ln(grs)
    oil = ss(an(90, 34), .5, 1.7)                                                        # yellowed by its own oil
    c = c * (1 - .30 * ln(oil) * A(.35, .8, 1.5))
    c = c * np.exp(ln(.07 * (wr - .5) + .06 * (wr2 - .5) + .055 * gr))
    h = -.55 * wr - .34 * wr2 + .34 * m_ + .13 * gr
    # flesh: dry muscle, straw to amber, fibres along the fish in uneven cords, split between; the gut wall is a dark skin in rags; blood beside the bone
    kf = np.abs((U - .7) / .2)
    fib = .8 * an(75, 3.2) + .6 * an(30, 2.4); fib2 = an(22, 1.4); cord = an(120, 22)
    f = A(.505, .425, .292) * (1 - ln(ss(an(110, 40), -.3, 1.6)) * A(.08, .20, .34))
    f = f * np.exp(ln(.09 * cord + .085 * fib + .07 * fib2 + .06 * an(6, 6) + .10 * an(40, 30)))
    crk = ss(-fib - .3 * cord, 1.9, 2.6)                                                # it split along the grain
    f = f * (1 - .45 * ln(crk) * A(.8, 1.0, 1.10))
    br = ss(seg(kf, .3) * np.clip(.35 + .5 * an(40, 34), 0, 1), .45, .95) * ss(kf, .16, .3)      # only here and there does a flake edge show
    f = f * (1 - .20 * ln(br))
    mem = ss(kf + .16 * an(50, 26) + .05 * an(9, 9), .66, .80) * ss(V, .30, .42) * ss(an(60, 34) + 1.1, 0, .8)
    f = f * (1 - ln(mem) * .80) + A(.085, .074, .062) * .80 * ln(mem) * np.exp(ln(.25 * an(6, 6)))
    blood = np.exp(-((kf - .11 + .02 * an(40, 40)) / .055) ** 2) * np.clip(.55 + .5 * an(50, 12), 0, 1)
    f = f * (1 - .72 * ln(blood) * A(.72, 1.02, 1.10))
    ver = np.abs(((V * 50 + .06 * an(20, 60)) % 1) - .5) * 2                              # vertebrae, 12 mm each: pale drums, dark joints
    bone = ss(-kf, -.075, -.045)
    bone = bone * ss(an(60, 12), -1.1, .4)                                              # half of it still lies under dry flesh
    f = f * (1 - ln(bone)) + (A(.44, .375, .262) * (1 - .40 * ln(ss(ver, .60, .95))) * np.exp(ln(.12 * an(7, 5)))) * ln(bone)
    hf = .55 * fib + .25 * fib2 + .4 * cord - 1.3 * crk - .30 * br + bone * (1.3 - 1.1 * ss(ver, .5, .95)) - .7 * blood + .5 * mem * an(7, 5)
    # fins: brown dry skin between rays
    t = (U - .9) / .1
    ray = np.abs(((V * 95 + .10 * an(40, 30)) % 1) - .5) * 2
    fin = A(.150, .108, .066) * (1 + .55 * ln(ss(ray, .55, .95))) * np.exp(ln(.16 * an(12, 12))) * (1 - .45 * ln(ss(t, .35, 1)))
    hr = 1.1 * ray
    s_, z_ = U < .5, U >= .9
    neck = ln((~s_ & ~z_) & (V > .955))                                                # the chopped face
    f = np.where(neck, A(.33, .245, .150) * np.exp(ln(.22 * an(6, 6) + .12 * an(18, 18))), f); hf = np.where(neck[..., 0], 1.1 * an(5, 5), hf)
    c = np.where(ln(z_), fin, np.where(ln(s_), c, f)); h = np.where(z_, hr, np.where(s_, h, hf))
    rough = np.where(s_, .50 + .06 * gr + .10 * (1 - vis), .70 - .10 * mem) + .04 * an(12, 12)
    out("ST_Cod", np.clip(c, .012, .62), norm_h(g_(h, 1.0) * .02, 105), orm(np.clip(.86 + .09 * g_(h, 2), .4, 1), np.clip(rough, .36, .92)), "Wind-dried cod: U 0..0.5 skin (0.25 = the back), 0.5..0.9 flesh (0.7 = the backbone), 0.9..1 fins; V tail to neck. Drawn, no photograph in it.", 1.0, [])


ALL = dict(sod=sodcut, peat=peat, straw=straw, planks=planks, cod=cod)
if __name__ == "__main__":
    for k_ in sys.argv[1:] or ALL:
        ALL[k_]()

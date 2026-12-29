"""Round-two material sets of the harbour: photographs first, patterns only on top.   bl.py --cmd python3 harbour/mats2.py [set ...]
New names, because other builders still point to the first ones (HB_HullTar, HB_HullWorn, HB_DryCod, HB_Fleece, HB_Coals)."""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates

import mats as M
from mats import CA, MD, SRC, lin, smooth, srgb

W3 = np.array([.2126, .7152, .0722], "f4")
PH = CA + "/polyhaven/tex/"
AN = os.path.join(os.path.dirname(MD), "Animals")


def img(p, size=None, gray=False):
    im = Image.open(p)
    if im.mode in ("I;16", "I"):
        a = np.asarray(im, "f4") / 65535
    else:
        a = np.asarray(im.convert("L" if gray else "RGB"), "f4") / 255
    if size is not None and a.shape[:2] != (size[1], size[0]):
        k = lambda c: np.asarray(Image.fromarray(c).resize(size, Image.LANCZOS))  # noqa: E731
        a = k(a) if a.ndim == 2 else np.stack([k(a[..., i]) for i in range(3)], -1)
    return a


def tnoise(rng, H, W, fx, fy, slope=0.0):
    """tiling noise on an H x W sheet, unit variance: about fx features across, fy down"""
    kx, ky = np.fft.rfftfreq(W, 1 / W).astype("f4"), np.fft.fftfreq(H, 1 / H).astype("f4")
    r = np.sqrt((kx[None] / fx) ** 2 + (ky[:, None] / fy) ** 2)
    A = np.exp(-r ** 2) * (r > 0) if not slope else (r > 0) * (1 + r ** 2) ** (-slope)
    n = np.fft.irfft2(A * np.exp(2j * np.pi * rng.random(r.shape, dtype="f4")), s=(H, W)).astype("f4")
    return n / n.std()


def nrm(h, px, k=1.0):
    return M.normal(h, px, k)


def save(name, col, h=None, px=None, nor=None, occ=1.0, rough=.8, alpha=None, k=1.0, tile=1.0, tile_v=None, note="", src=(), two=False, tiles=True, metal=None):
    """any shape; writes full, 2K and 1K (longest side) versions and the manifest entry"""
    d = os.path.join(MD, name); os.makedirs(d, exist_ok=True)
    H, W = col.shape[:2]
    nor = nrm(h, px, k) if nor is None else nor
    one = np.ones((H, W), "f4")
    orm = np.stack([one * occ, one * np.clip(rough, .05, 1), one * (0 if metal is None else metal)], -1)
    files = {}
    for m, a in (("BaseColor", srgb(col)), ("Normal", nor), ("ORM", orm)):
        png = alpha is not None and m == "BaseColor"
        if png:
            a = np.concatenate([a, alpha[..., None]], -1)
        im = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype("u1")); e = ".png" if png else ".jpg"
        files[m] = f"T_{name}_{m}_2K{e}"
        for suf, s in (("_2K", 2048), ("_1K", 1024)):
            q = max(H, W) / s
            q = 1 if (suf == "_2K" and min(H, W) <= 2048) else max(q, 1)
            sz = (int(round(W / q)), int(round(H / q)))
            (im if q == 1 else im.resize(sz, Image.LANCZOS)).save(f"{d}/T_{name}_{m}{suf}{e}", **({} if png else dict(quality=92, subsampling=0)))
    L = col @ W3
    if alpha is not None:
        L = L[alpha > .5]
    ent = dict(name=name, unreal_name="MI_PR_" + name, files=files, smaller="_1K instead of _2K", tile_m=tile, tile_v_m=tile_v or tile, tileable=tiles, overlay=False, masked=alpha is not None, normal="OpenGL (+Y)",
               orm="R occlusion, G roughness, B metal", two_sided=two, mean_linear_albedo=round(float(L.mean()), 4), albedo_p05_p95=[round(float(v), 4) for v in np.percentile(L, (5, 95))], px=[W, H], note=note, sources=list(src))
    man = json.load(open(M.MAN)); man["sets"][name] = ent; json.dump(man, open(M.MAN, "w"), indent=1)
    print(name, (W, H), "albedo", ent["mean_linear_albedo"], ent["albedo_p05_p95"], flush=True)


# ------------------------------------------------------------------------------------------------ boat planking
BOARDS = dict(brown_planks_03=[(1020, 1415), (1455, 1868), (1905, 2282), (2318, 2700), (2738, 3162), (3200, 3606), (3645, 4085), (22, 490), (530, 975)],
              brown_planks_08=[(330, 750), (800, 1225), (1275, 1745), (1800, 2370), (2425, 2900), (2960, 3390), (3440, 3915)],
              wood_planks_grey=[(20, 800), (850, 1625), (1680, 2435), (2490, 3260), (3310, 4070)], old_planks_02=[(110, 655), (690, 1270), (1310, 1850), (1890, 2430), (3010, 3590)])


def boards(pick, W=2048, H=4096, seed=1, lap=70, flat=.55):
    """Real boards out of the plank scans, gaps cut away, laid edge to edge and grown together along the grain: one wide plank with real knots.
    -> luminance detail (mean 1), chroma, height (metres, cupping removed)"""
    rng = np.random.default_rng(seed)
    x, parts = 0, []
    for nm, i in pick:
        d = PH + nm + "/"
        if (nm,) not in _C:
            c, h, r = lin(img(d + "diff.jpg")), img(d + "disp.png", gray=True), img(d + "arm.jpg")[..., 1]
            if nm == "brown_planks_08":
                c, h, r = np.swapaxes(c, 0, 1), h.T, r.T
            _C[(nm,)] = c, h, r
        c, h, r = _C[(nm,)]
        a, b = BOARDS[nm][i]
        s = int(rng.integers(0, 4096)); f = rng.random() < .5
        g = lambda q: np.roll(q[:, a:b], s, 0)[:, ::-1 if f else 1]  # noqa: E731, B023
        c, h, r = g(c), g(h), g(r)
        L = c @ W3
        lo = gaussian_filter(L, (220, 60), mode=("wrap", "nearest"))
        col = np.median(L, 0); col = gaussian_filter1d(col / np.median(col), 12, mode="nearest")           # darker rims beside the old gap
        L = L / lo ** flat / np.clip(col, .4, 1.4)[None]
        L = L / L.mean()
        ch = c / np.maximum(c @ W3, 1e-3)[..., None]
        h = h - gaussian_filter(h, (260, 26), mode=("wrap", "nearest"))
        parts.append((L, ch, h, r / r.mean()))
    tot = sum(p[0].shape[1] - lap for p in parts); k = W / tot
    out = [np.zeros((H, W), "f4"), np.zeros((H, W, 3), "f4"), np.zeros((H, W), "f4"), np.zeros((H, W), "f4")]; wt = np.zeros((H, W), "f4")
    for L, ch, h, r in parts:
        n = L.shape[1]; X = np.arange(int(np.ceil(n * k)))
        w = np.clip(np.minimum((X + .5) / (lap * k), (n * k - X - .5) / (lap * k)), 0, 1); w = w * w * (3 - 2 * w) + 1e-4
        xx = np.clip(X / k, 0, n - 1); i0 = np.floor(xx).astype(int); i1 = np.minimum(i0 + 1, n - 1); fr = (xx - i0).astype("f4")
        dst = (X + int(x * k)) % W
        for o, q in zip(out, (L, ch, h, r)):
            v = q[:, i0] * (1 - fr)[None, :, None] + q[:, i1] * fr[None, :, None] if q.ndim == 3 else q[:, i0] * (1 - fr) + q[:, i1] * fr
            o[:, dst] += v * (w[None, :, None] if q.ndim == 3 else w[None])
        wt[:, dst] += w[None]; x += n - lap
    return out[0] / wt, out[1] / wt[..., None], out[2] / wt, out[3] / wt


_C = {}


def hull():
    H, W, px = 4096, 2048, 1.0 / 2048
    b3, b8, g5 = "brown_planks_03", "brown_planks_08", "wood_planks_grey"
    S1 = SRC(b3, b8, g5)

    def base(pick, seed):
        L, ch, h, r = boards(pick, seed=seed)
        return L, ch, h / np.percentile(np.abs(h), 97) * .0011, r
    n = lambda rng, *a: tnoise(rng, H, W, *a)  # noqa: E731
    only = os.environ.get("HB_ONLY", "")
    # ---- worn: the inside of a boat, thwarts, spars, carts: handled, brown, dirt in the grain
    if only in ("", "worn"):
        L, ch, h, r = base([(b8, 1), (b3, 2), (b8, 4), (b3, 5), (b8, 6), (b3, 0)], 4); rng = np.random.default_rng(5)
        cl, st_, bl = n(rng, 4, 3, 1.1), n(rng, 70, 5), n(rng, 22, 14, 1.0)
        c = np.array([.205, .142, .088], "f4") * (.10 + .90 * np.clip(L, .1, 2.0) ** 1.25)[..., None] * (.55 + .45 * ch) * (1 + .13 * cl + .06 * st_)[..., None]
        g = smooth(cl * .5 + bl * .6 + .4 * st_, .1, 1.9)[..., None] * .60                                    # grey where the rain gets at it
        c = c * (1 - g) + g * np.array([.175, .158, .132], "f4") * (.25 + .75 * L)[..., None]
        t = smooth(-h / .0011 * .6 + bl * .5 + .25 * st_, .75, 1.6)[..., None] * .62                            # old tar and dirt in the hollows
        c = c * (1 - t) + t * np.array([.040, .029, .020], "f4")
        save("HB_PlankWorn", np.clip(c, .014, .7), h, px, k=1.25, occ=np.clip(1 + h / .0011 * .22, .45, 1), rough=.74 + .06 * bl - .10 * smooth(L, 1.0, 1.5) - .06 * t[..., 0], tile_v=2.0,
             note="Handled pine: inside of boats, thwarts, spars, carts, doors. ONE wide plank out of real scanned boards, grain along V; 1 m across, 2 m along. Few real knots, no two alike.", src=S1)
    # ---- tar: outside planking, several coats; red-brown where thin, black and glossy in runs
    if only in ("", "tar"):
        L, ch, h, r = base([(b3, 1), (b8, 2), (b3, 4), (b8, 0), (b3, 6), (b3, 3)], 9); rng = np.random.default_rng(19)
        cl, st_, bl = n(rng, 4, 3, 1.1), n(rng, 80, 4), n(rng, 26, 14, 1.0)
        run = gaussian_filter(n(rng, 5, 46, .9) * .9 + n(rng, 11, 90, .8) * .45, (1.5, 3), mode="wrap")                                                 # runs cross the grain: the strake lies along V
        fine = n(rng, 500, 700, .8)
        lum = np.clip(L, .1, 2.0)
        bare = np.array([.170, .108, .064], "f4") * (.12 + .88 * lum ** 1.2)[..., None]
        thin = np.array([.098, .053, .028], "f4") * (.25 + .75 * lum)[..., None] * (1 + .12 * bl)[..., None]
        film = np.array([.042, .028, .019], "f4") * (.72 + .28 * lum)[..., None] * (1 + .12 * bl)[..., None]
        q = .55 + .34 * cl + .22 * bl + .20 * st_ - .45 * (lum - 1) - h / .0011 * .18
        a = smooth(q, -.55, .30); b = smooth(q + .55 * smooth(run, .9, 2.4), .80, 1.45)
        c = bare * (1 - a[..., None]) + thin * a[..., None]; c = c * (1 - b[..., None]) + film * b[..., None]
        sal = smooth(n(rng, 5, 4) + .8 * n(rng, 60, 40, 1.0), 1.1, 3.0)[..., None] * .10                           # salt dried on
        c = c * (1 - sal) + sal * np.array([.36, .35, .33], "f4")
        hh = h * (1 - .45 * b) + .00030 * b * smooth(run, .6, 2.2) + .00006 * gaussian_filter(fine, 1.2, mode="wrap") * b
        save("HB_PlankTar", np.clip(c, .016, .7), hh, px, k=1.25, occ=np.clip(1 + h / .0011 * .2, .45, 1), rough=np.clip(.78 * (1 - a) + .62 * a, 0, 1) * (1 - b) + (.40 + .07 * bl + .05 * fine * .5) * b + sal[..., 0] * .5,
             tile_v=2.0, note="Boat planking under pine tar, as HB_PlankWorn: grain along V, 1 m by 2 m; the runs cross the grain.", src=S1)
    # ---- bleached: upper strakes, rails, old oars and grey timber
    if only in ("", "grey"):
        L, ch, h, r = base([(b3, 7), (g5, 1), (b3, 8), (b3, 1), (b3, 5)], 12); rng = np.random.default_rng(29)
        cl, st_, bl = n(rng, 4, 3, 1.1), n(rng, 70, 4), n(rng, 24, 14, 1.0)
        lum = np.clip(L, .1, 2.1)
        c = np.array([.255, .228, .190], "f4") * (.10 + .90 * lum ** 1.15)[..., None] * (.5 + .5 * ch) * (1 + .10 * cl + .05 * st_)[..., None]
        w = smooth(cl * .4 - bl * .6, .3, 1.7)[..., None] * .5
        c = c * (1 - w) + w * np.array([.20, .135, .085], "f4") * lum[..., None]
        save("HB_PlankGrey", np.clip(c, .02, .75), h, px, k=1.35, occ=np.clip(1 + h / .0011 * .22, .4, 1), rough=.86 + .04 * bl, tile_v=2.0, note="Sun-bleached planking, as HB_PlankWorn.", src=S1)


# ------------------------------------------------------------------------------------------------ cut ends
def logend():
    """One log per sheet, pith in the middle, wood out to .44 of the sheet and carried on beyond, so that no cap ever shows an empty corner."""
    N = 1024
    yy, xx = np.meshgrid((np.arange(N) + .5) / N - .5, (np.arange(N) + .5) / N - .5, indexing="ij")
    R, A = np.hypot(xx, yy), np.arctan2(yy, xx)
    src = f"{CA}/ambientcg/TreeEnd005/TreeEnd005_4K-JPG_"
    c0, o0 = lin(img(src + "Color.jpg", (2048, 2048))), img(src + "Opacity.jpg", (2048, 2048), gray=True)
    n0 = img(src + "NormalGL.jpg", (2048, 2048))
    pith = np.array([.50, .60])                                                                            # row, column of the pith in the scan
    # the rim of the scan as seen from the pith
    a = np.linspace(-np.pi, np.pi, 721); rr = np.linspace(.05, .6, 600)
    m = map_coordinates(o0, [(pith[0] + rr[None] * np.sin(a)[:, None]) * 2048, (pith[1] + rr[None] * np.cos(a)[:, None]) * 2048], order=1, mode="constant")
    rim = np.array([rr[np.nonzero(q > .5)[0][-1]] if (q > .5).any() else .3 for q in m]); rim = gaussian_filter1d(rim, 4, mode="wrap") * .975
    for k, (nm, rot, tone, weather, sq) in enumerate((("HB_LogEnd", .4, (.265, .225, .175), .85, 1.0), ("HB_LogEndB", 2.3, (.225, .200, .168), 1.0, .93), ("HB_LogEndC", 4.4, (.300, .235, .165), .55, 1.05), ("HB_LogCut", 1.2, (.47, .335, .20), .12, 1.0))):
        rng = np.random.default_rng(300 + k)
        t = A + rot; e = np.interp(np.mod(t + np.pi, 2 * np.pi) - np.pi, a, rim)
        wob = 1 + .045 * np.sin(2 * A + k * 2.0) + .03 * np.sin(3 * A + k)
        f = np.clip(R / .44 * wob, 0, None) ** sq
        g = np.where(f > .98, .98 - np.minimum((f - .98) * .7, .55), f)                                  # past the rim: mirrored back in
        rs = e * g
        P = [(pith[0] + rs * np.sin(t)) * 2048, (pith[1] + rs * np.cos(t)) * 2048]
        c = np.stack([map_coordinates(c0[..., i], P, order=1, mode="nearest") for i in range(3)], -1)
        nx, ny = [map_coordinates(n0[..., i] * 2 - 1, P, order=1, mode="nearest") for i in (0, 1)]
        ca, sa = np.cos(rot), np.sin(rot)
        n = np.stack([nx * ca - ny * sa, nx * sa + ny * ca, 0 * nx + .62], -1); n = n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5
        L = c @ W3; L = L / np.median(L[R < .4])
        L = (L / gaussian_filter(L, 60) ** .6); L = L / np.median(L[R < .4])
        # the rings: what the scan shows along each circle, drawn out, and dark latewood lines between them
        ta, tr = np.linspace(-np.pi, np.pi, 1441)[:-1], np.linspace(0, .72, 900)
        po = map_coordinates(L, [(.5 + tr[None] * np.sin(ta)[:, None]) * N, (.5 + tr[None] * np.cos(ta)[:, None]) * N], order=1, mode="nearest")
        po = po / gaussian_filter1d(po, 14, axis=1); po = gaussian_filter1d(po, 9, axis=0, mode="wrap") - 1
        w1 = np.interp(tr, np.linspace(0, .72, 60), np.cumsum(rng.uniform(.4, 1.6, 60)) * 1.05)                       # uneven years
        wa = 1 + .012 * np.sin(2 * ta + k) + .008 * np.sin(5 * ta + 2 * k)
        ph = np.interp(np.clip(tr[None] * wa[:, None], 0, .72), tr, w1)
        late = (ph % 1.0) ** 5
        ring = 2.0 * po - .34 * (late - late.mean())
        ring = map_coordinates(np.concatenate([ring, ring[:1]], 0), [(A + np.pi) / (2 * np.pi) * 1440, np.clip(R / .72, 0, 1) * 899], order=1, mode="nearest")
        L = np.clip(L + ring * smooth(R, .004, .03), .12, 2)
        # drying checks: a few long, many short, from the rim in
        pa, pr = A, R / .44
        ck = np.zeros((N, N), "f4")
        for j in range(26 if weather > .3 else 7):
            a0 = rng.random() * 6.283; ln = rng.uniform(.12, .42) if j > 4 else rng.uniform(.55, .96); w = (.0055 if j > 4 else .013) * rng.uniform(.6, 1.3)
            y = tnoise(rng, 8, 512, 3, 2)[0] + .25 * tnoise(rng, 8, 512, 16, 2)[0]
            path = a0 + .016 * np.interp(np.clip(pr, 0, 1), np.linspace(0, 1, 512), y) + rng.normal(0, .05) * pr
            d = np.abs(np.mod(pa - path + np.pi, 2 * np.pi) - np.pi) * R / .44
            ww = w * smooth(pr, 1 - ln, 1 - ln * .35)
            ck = np.maximum(ck, 1 - smooth(d, ww * .5, ww * 1.1 + .0015))
        ck *= .25 + .75 * weather
        cl, fi = tnoise(rng, N, N, 5, 5, 1.0), tnoise(rng, N, N, 120, 120, .9)
        c = np.array(tone, "f4") * np.clip(L, .15, 1.9)[..., None] ** (1.0 + .4 * weather) * (1 + .12 * cl + .05 * fi)[..., None]
        gr = smooth(cl + pr * .9, .4, 2.2)[..., None] * .5 * weather
        c = c * (1 - gr) + gr * np.array([.19, .185, .172], "f4") * np.clip(L, .2, 1.6)[..., None]
        hw = np.exp(-(pr / .42) ** 4)[..., None] * (.25 if weather > .3 else .35)                             # heartwood
        c = c * (1 - hw * (1 - np.array([.92, .72, .55], "f4")))
        c = c * (1 - .86 * ck[..., None])
        hh = -ck * .004; n2 = nrm(hh, .4 / N) * 2 - 1; n1 = n * 2 - 1
        nn = np.stack([n1[..., 0] + n2[..., 0], n1[..., 1] + n2[..., 1], n1[..., 2]], -1); nn = nn / np.linalg.norm(nn, axis=-1, keepdims=True) * .5 + .5
        save(nm, np.clip(c, .012, .75).astype("f4"), nor=nn, occ=1 - .7 * ck, rough=.88 + .05 * fi * .5, tile=.45, tiles=False, note="Cut end of a log: pith at .5 .5, rim at radius .44; the sheet is wood all over." + (" Freshly cut." if nm == "HB_LogCut" else ""), src=SRC("TreeEnd005"))


def oldlog():
    """Grey barkless pole wood, from the shared timber look of round one, kept as this domain's own so that nobody else's rebuild changes it."""
    H, W, px = 4096, 2048, 1.0 / 2048
    b3, g5, o2 = "brown_planks_03", "wood_planks_grey", "old_planks_02"
    L, ch, h, r = boards([(b3, 6), (b3, 3), (b3, 8), (b3, 0), (b3, 4)], seed=33, lap=90)
    rng = np.random.default_rng(41); n = lambda *a: tnoise(rng, H, W, *a)  # noqa: E731
    h = h / np.percentile(np.abs(h), 97) * .0011
    cl, st_, bl = n(4, 2.5, 1.1), n(60, 3), n(20, 12, 1.0)
    ck = np.exp(-(np.abs(n(26, 1.6)) / .035) ** 2) * smooth(n(6, 5), .1, 1.1)                                   # long drying cracks
    h = h - ck * .0022
    lum = np.clip(L, .1, 2.1)
    c = np.array([.250, .232, .205], "f4") * (.10 + .90 * lum ** 1.2)[..., None] * (.45 + .55 * ch) * (1 + .12 * cl + .06 * st_)[..., None]
    w = smooth(st_ * .7 + bl * .5 + cl * .3, .4, 1.8)[..., None] * .55
    c = c * (1 - w) + w * np.array([.215, .155, .100], "f4") * lum[..., None]
    c = c * (1 - .80 * ck[..., None])
    save("HB_OldLog", np.clip(c, .012, .75), h, px, k=1.35, occ=np.clip(1 + h / .0011 * .2, .3, 1), rough=.87 + .04 * bl, tile_v=2.0, note="Weathered barkless poles and beams, grain along V; 1 m by 2 m.", src=SRC(b3))


# ------------------------------------------------------------------------------------------------ wool and hair
def hair():
    """HB_HairCards: locks of wool and straight coat hair on masked cards, out of the fleece atlas grown for the sheep (mammals domain); HB_WoolMat and HB_CoatMat: the same locks
    laid thick, for the skin under the cards, so that nothing between two locks looks like something else."""
    c0 = np.asarray(Image.open(f"{AN}/T_Sheep_Fur_BaseColor.png"), "f4") / 255
    n0 = img(f"{AN}/T_Sheep_Fur_Normal.png")
    rows = [np.s_[512 * r:512 * (r + 1)] for r in (1, 2, 6, 7)]                                              # straight, wavy, single locks, double locks
    c, n = np.concatenate([c0[r] for r in rows]), np.concatenate([n0[r] for r in rows])
    a = c[..., 3]; L = lin(c[..., :3]) @ W3
    y = (np.arange(2048) % 512)[:, None] / 512                                                               # 0 tip .. 1 root
    L = L / np.median(L[a > .5]); L = np.clip(L, .25, 1.6)
    col = np.array([.62, .565, .46], "f4") * (.30 + .70 * L)[..., None] * (1 - .42 * smooth(y, .55, 1.0))[..., None]
    # colour bled into the empty parts, so that small sizes do not turn dark at the edges
    w = (a > .3).astype("f4"); b = np.stack([gaussian_filter(col[..., i] * w, 6) for i in range(3)], -1) / np.maximum(gaussian_filter(w, 6), 1e-3)[..., None]
    col = np.where(w[..., None] > 0, col, np.clip(b, .1, .8))
    save("HB_HairCards", col.astype("f4"), nor=n, occ=1 - .35 * smooth(y, .6, 1.0), rough=.82, alpha=np.clip(a * 1.25, 0, 1), tiles=False, two=True, tile=1.0,
         note="Masked cards, 8 across by 4 down, roots at the bottom: straight hair, wavy, single locks, double locks. Neutral wool; vertex colour dyes it.", src=[dict(id="T_Sheep_Fur", licence="own work (mammals domain)", page="Data/Photoreal/Animals")])
    N = 1024
    for name, rw, num, spread, sz, tone in (("HB_WoolMat", (1, 2, 3), 2600, .75, (120, 210), 1.0), ("HB_CoatMat", (0,), 4200, .20, (120, 190), 1.0)):
        rng = np.random.default_rng(77); out = np.zeros((N, N, 3), "f4") + np.array([.20, .17, .13], "f4"); h = np.zeros((N, N), "f4")
        for i in range(num):
            r, k = int(rng.choice(rw)), int(rng.integers(0, 7))
            q = np.concatenate([col[512 * r:512 * (r + 1), 256 * k:256 * (k + 1)], a[512 * r:512 * (r + 1), 256 * k:256 * (k + 1), None]], -1)
            H = int(rng.uniform(*sz)); W = int(H * rng.uniform(.42, .7))
            im = Image.fromarray((np.clip(q, 0, 1) * 255).astype("u1"), "RGBA").resize((W, H), Image.LANCZOS)
            if rng.random() < .5:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            an = 180 + np.degrees(rng.normal(0, spread))                                                      # tips down the sheet
            im = im.rotate(an, expand=True, resample=Image.BICUBIC); q = np.asarray(im, "f4") / 255
            hh, ww = q.shape[:2]; yy = (np.arange(hh) + int(rng.integers(N))) % N; xx = (np.arange(ww) + int(rng.integers(N))) % N
            ix = np.ix_(yy, xx); al = q[..., 3]
            sh = np.clip(gaussian_filter(al, 5) * 1.5, 0, 1) * .34                                               # it shades what it lies on
            t = rng.uniform(.80, 1.12) * tone
            out[ix] = out[ix] * (1 - sh)[..., None] * (1 - al[..., None]) + q[..., :3] * t * al[..., None]
            h[ix] = h[ix] * (1 - al) + (h[ix] * .55 + .5 + .35 * (q[..., :3] @ W3)) * al
        h = h - gaussian_filter(h, 60, mode="wrap")
        save(name, np.clip(out, .03, .8), h * .0022, .30 / N, k=.75, occ=np.clip(.80 + .35 * h, .4, 1), rough=.90, tile=.30, two=True, note="Laid locks, tips down V." , src=[dict(id="T_Sheep_Fur", licence="own work (mammals domain)", page="Data/Photoreal/Animals")])


# ------------------------------------------------------------------------------------------------ ground and fire
def seamless(a, h, w=.16):
    """make a square picture (and its height) tile: one direction after the other, the outer band is swapped for the picture's middle along a wandering cut"""
    n = a.shape[0]; o = np.dstack([a, h]).astype("f4"); rng = np.random.default_rng(4)
    for ax in (0, 1):
        r = np.roll(o, n // 2, ax); z = gaussian_filter(rng.normal(size=(n, n)).astype("f4"), 14, mode="wrap"); z /= z.std()
        t = np.abs(np.linspace(-1, 1, n, endpoint=False) + 1 / n); t = t[:, None] if ax == 0 else t[None]
        m = smooth(t + .035 * z, 1 - w * 1.10, 1 - w * .90)[..., None]
        o = o * (1 - m) + r * m
    return o[..., :3], o[..., 3]


def relief(name, h, tile):
    np.savez_compressed(os.path.join(CA, "harbour", "relief_" + name + ".npz"), h=np.asarray(Image.fromarray(h.astype("f4")).resize((1024, 1024), Image.BOX)).astype("f2"), tile=tile)


def ground():
    d = PH + "brown_mud_03/"; c, h, a = lin(img(d + "diff.jpg", (2048, 2048))), img(d + "disp.png", (2048, 2048), gray=True), img(d + "arm.jpg", (2048, 2048))
    hm = (h - h.mean()) / (h.max() - h.min()) * .10; low = smooth(gaussian_filter(hm, 6, mode="wrap"), .004, -.014)
    c = c * (.78 - .30 * low)[..., None] * np.array([1.06, .98, .88], "f4")
    save("HB_MudWet", np.clip(c, .02, .8), nor=img(d + "nor_gl.png", (2048, 2048)), occ=a[..., 0], rough=np.clip(a[..., 1] - .18 - .42 * low, .12, .95), tile=1.6, note="Wet trodden mud; standing damp in the hollows (roughness). The meshes carry the same height.", src=SRC("brown_mud_03"))
    relief("HB_MudWet", hm, 1.6)
    import capture as K
    S = K.joined("compost"); R, c0 = K.principal(S[0]); q = (S[0] - c0) @ R.T
    c, h, m = K.look(S, R, c0 + np.array([-.6, 0, 0]) @ R, 5.0, 2048); c = lin(K.bleed(c, m)); h = K.bleed(h, m)
    h = h - K.soft(h, m, 260); L = c @ W3; c = c * (np.median(L) / np.maximum(gaussian_filter(L, 150), .02))[..., None] ** .8
    c, h = seamless(c, h); L = c @ W3; hm = h * .15                                                              # the scan's unit is about 15 cm
    g = (c @ W3)[..., None]; c = g + (np.clip(c / np.maximum(g, .01), .8, 1.25) - 1) * g * .6; c = c * (.060 / np.median(L)); c = np.where(c > .16, .16 + (c - .16) * .45, c)
    c = np.clip(c * np.array([1.10, 1.0, .78], "f4"), .02, .5)
    save("HB_Muck", c, gaussian_filter(hm, .8, mode="wrap"), 1.5 / 2048, k=.6, occ=np.clip(1 + (hm - gaussian_filter(hm, 14, mode="wrap")) / .02, .35, 1), rough=np.clip(.80 - .20 * smooth(hm, .0, -.02), .3, 1), tile=1.2, note="Rotted dung and bedding, from a photo-scanned heap.",
         src=[_scan("compost")])
    relief("HB_Muck", hm, 1.2)


def _scan(k):
    import scans
    q = scans.SCANS[k]
    return dict(id=q["title"], maker=q["maker"], licence=q["licence"], page=q["page"])


def embers():
    import capture as K
    S = K.joined("coal"); R, c0 = K.principal(S[0])
    c, h, m = K.look(S, R, c0, .118, 2048, True); c = lin(K.bleed(c, m)); h = K.bleed(h, m); h = h - gaussian_filter(h, 120)
    c, h = seamless(c, h); L = c @ W3; d = L / np.median(L); fine = h - gaussian_filter(h, 25, mode="wrap")
    rng = np.random.default_rng(6); n1, n2 = tnoise(rng, 2048, 2048, 5, 5, 1.6), tnoise(rng, 2048, 2048, 60, 60, 1.2)
    fc = np.clip(fine / fine.std(), -2.5, 2.5); fc = gaussian_filter(fc, 1.2, mode="wrap")
    ash = smooth(n1 * .75 + n2 * .40 + .22 * fc, .0, 2.1) * .95
    crack = smooth(-fc, .8, 2.3)
    col = np.array([.034, .032, .032], "f4") * np.clip(d, .4, 2.4)[..., None]; col = col * (1 - ash[..., None]) + ash[..., None] * np.array([.33, .315, .30], "f4") * np.clip(.75 + .25 * d, .5, 1.3)[..., None]
    save("HB_Embers", np.clip(col, .02, .6), h, .236 / 2048, k=.9, occ=1 - .6 * crack, rough=np.clip(.72 + .22 * ash, 0, 1), tile=.236, note="Charcoal with a skin of ash; own slot for the game to light with T_HB_Embers_Emissive (heat in cracks and hollows).", src=[_scan("coal")])
    g = np.clip(crack * (.35 + .9 * smooth(-n1, -.6, 1.2)) + .55 * smooth(-n1 + .45 * n2 - .3 * np.clip(d - 1, -1, 1), .7, 2.4) * (1 - ash) - .30 * ash, 0, 1); em = np.stack([g ** .8, .34 * g ** 1.9, .05 * g ** 3.5], -1)
    for suf, n in (("_2K", 2048), ("_1K", 1024)):
        Image.fromarray((np.clip(em, 0, 1) * 255).astype("u1")).resize((n, n), Image.LANCZOS).save(f"{MD}/HB_Embers/T_HB_Embers_Emissive{suf}.jpg", quality=92)


def ribbone():
    """The weathered face of a whale's rib out of the scan, laid out straight: across once (mirrored to tile), 1.5 m along."""
    import capture as K
    S = K.joined("bones_ground"); R, c0 = K.principal(S[0]); n = 4096; half = 1.05; c, h, m = K.look(S, R, c0 + np.array([.12, 0, 0]) @ R, half, n)
    L_ = np.array([(-.30, -.25), (-.10, -.02), (.10, .12), (.40, .265), (.70, .40), (.93, .475)]); t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(L_, axis=0), axis=1))])
    from scipy.interpolate import CubicSpline
    s = np.linspace(0, t[-1], 2048); f = CubicSpline(t, L_); p = f(s); d = f(s, 1); d /= np.linalg.norm(d, axis=1)[:, None]; w = np.linspace(-.062, .062, 512)
    q = p[:, None] + np.stack([-d[:, 1], d[:, 0]], 1)[:, None] * w[None, :, None]; xy = [(1 - q[..., 1] / half) * n / 2, ((q[..., 0] - .12) / half + 1) * n / 2]
    a = np.stack([map_coordinates(lin(K.bleed(c, m)[..., i]).astype("f4"), xy, order=1) for i in range(3)], -1); g = (a[..., 1] > a[..., 0] * 1.02) | (a @ W3 < .09)
    g = gaussian_filter(g.astype("f4"), 3) > .3; a = K.bleed(a, ~g); a = np.concatenate([a, a[:, ::-1]], 1)[::-1]                             # both faces, along = V
    b = np.roll(a, 1024, 0); e = np.abs(np.linspace(-1, 1, 2048, endpoint=False)); k = smooth(e, .78, .94)[:, None, None]; a = a * (1 - k) + b * k
    L = a @ W3; a = a * (np.median(L) / np.maximum(gaussian_filter(L, (200, 90), mode="wrap"), .05))[..., None] ** .6; a = a * .72 + np.stack([gaussian_filter(a[..., i], (30, 12), mode="wrap") for i in range(3)], -1) * .28; a = a * np.array([.92, .86, .74], "f4"); L = a @ W3; det = gaussian_filter(L, 1.0) - gaussian_filter(L, 14, mode="wrap")
    save("HB_RibBone", np.clip(a * .92, .05, .75).astype("f4"), det * .012, .248 / 1024, k=.8, occ=np.clip(1 + det * 3, .6, 1), rough=.84, tile=.248, tile_v=1.36, note="Weathered whale rib, both faces side by side; 1.36 m along V.", src=[_scan("bones_ground")])


def peatface():
    """The dry fibrous face of a cut peat, from the scan of one."""
    import capture as K
    S = K.joined("peat"); R, c0 = K.principal(S[0]); c, h, m = K.look(S, R, c0 + np.array([-3.0, 1.0, 0]) @ R, 8.6, 2048, True); c = lin(K.bleed(c, m)); h = K.bleed(h, m)
    L = c @ W3; bad = gaussian_filter(((L > .22) | (c[..., 2] > c[..., 0] * .9)).astype("f4"), 4) > .1; c = K.bleed(c, ~bad); h = (h - gaussian_filter(h, 170)) * .0098
    L = c @ W3; c = c * (np.median(L) / np.maximum(gaussian_filter(L, 200), .01))[..., None] ** .7; h = np.clip(h, -.008, .008); c, h = seamless(c, h); L = c @ W3; g = L[..., None]; c = g + (c - g) * .72; c = c * (.062 / np.median(L))
    save("HB_PeatFace", np.clip(c, .02, .4).astype("f4"), gaussian_filter(h, 1.0, mode="wrap"), .168 / 2048, k=.7, occ=np.clip(1 + (h - gaussian_filter(h, 20, mode="wrap")) / .003, .4, 1), rough=.95, tile=.168, note="Dry cut peat.", src=[_scan("peat")])
    relief("HB_PeatFace", h, .168)


def netcloth():
    """A piled fishing net as cloth: two slack layers of knotted meshes, masked. For the mass of a net heap; the loose bights on top are real threads."""
    n = 2048; rng = np.random.default_rng(12); T_ = .32; mm = n / (T_ * 1000); y, x = np.mgrid[0:n, 0:n].astype("f4") / n
    A, C, Ht = np.zeros((n, n), "f4"), np.zeros((n, n), "f4"), np.zeros((n, n), "f4")
    for k, (w, m) in enumerate(((1.0, 9), (.72, 11))):
        dx, dy = tnoise(rng, n, n, 3, 3) * .022 + tnoise(rng, n, n, 11, 11) * .0050, tnoise(rng, n, n, 3, 3) * .022 + tnoise(rng, n, n, 11, 11) * .0050; X_, Y_ = x + dx, y + dy
        for sg in (1, -1):
            f = (X_ + sg * Y_) * m; gx, gy = np.gradient(f)[1] * n, np.gradient(f)[0] * n; d = np.abs(f - np.round(f)) / np.sqrt(gx ** 2 + gy ** 2 + 1e-6) * T_ * 1000             # mm to the thread's middle
            r = .62 * (1 + .10 * tnoise(rng, n, n, 40, 40)); al = (X_ - sg * Y_) * m
            kn = np.maximum(0, 1 - (np.abs(al - np.round(al)) / .055) ** 2); rr = r * (1 + 1.0 * kn); tw = .5 + .5 * np.sin(2 * np.pi * (al * T_ * 1000 / m / 2.2) + d / np.maximum(rr, .1) * 2.2 * np.sign(f - np.round(f)))
            a = d < rr; z = np.sqrt(np.clip(1 - (d / rr) ** 2, 0, 1)); hh = z * rr + (1 - k) * 2 + .25 * tw * z; up = a & (hh > Ht)
            Ht = np.where(up, hh, Ht); C = np.where(up, (.45 + .35 * z + .30 * tw * z) * w, C); A = np.maximum(A, smooth(d, rr + .25, rr - .15))
    c = np.where(A > .3, C, 0); w = (A > .3).astype("f4"); b = gaussian_filter(c, 4, mode="wrap") / np.maximum(gaussian_filter(w, 4, mode="wrap"), .02); C = np.where(A > .3, C, np.clip(b, .3, 1.1))
    col = C[..., None] * np.array([.46, .40, .32], "f4") * (1 + .12 * tnoise(rng, n, n, 6, 6))[..., None]
    save("HB_NetCloth", np.clip(col, .03, .7).astype("f4"), Ht * .001, T_ / n, k=.8, occ=np.clip(.55 + .22 * Ht, 0, 1), rough=.92, alpha=np.clip(A, 0, 1), two=True, tile=T_, note="Masked net cloth; vertex colour gives bark, tar or bleached twine.", src=[dict(id="own", licence="own work, computed")])


def hornb():
    """Cow horn: fine long fibres, cloudy cream to brown, a dull polish."""
    n = 2048; rng = np.random.default_rng(31); a, b, c, d = tnoise(rng, n, n, 120, 2, 0), tnoise(rng, n, n, 26, 1.5, 0), tnoise(rng, n, n, 5, 2, 1.4), tnoise(rng, n, n, 340, 9, 0)
    t = np.clip(.5 + .16 * b + .20 * c, 0, 1)[..., None]; col = (1 - t) * np.array([.26, .165, .085], "f4") + t * np.array([.56, .45, .30], "f4"); col = col * (1 + .045 * a + .025 * d)[..., None]
    dk = smooth(b + .6 * c, 1.5, 2.6)[..., None] * .45; col = col * (1 - dk) + dk * np.array([.07, .045, .03], "f4"); sc = np.clip(tnoise(rng, n, n, 60, 22, 1.1) - 2.0, 0, 1)
    save("HB_HornB", np.clip(col, .03, .75).astype("f4"), a * .00003 + d * .00002 - sc * .0002, .2 / n, rough=np.clip(.38 + .05 * a + .25 * sc + .06 * c, .2, .8), tile=.2, note="Cow horn; fibres along V.", src=[dict(id="own", licence="own work, computed")])


def chart():
    """The skin of the stick chart with its drawing: 2.8 x 1.9 m, drawn at 0.7 mm."""
    import pieces_harbour as PH
    W_, H_, S = 2.8, 1.9, 6.3e-5; w, h = 4096, 2048; NY_ = PH.NZ
    y, z = np.meshgrid((np.arange(w) + .5) / w * W_ - W_ / 2, (1 - (np.arange(h) + .5) / h) * H_ + .55); z0 = .55
    b = np.asarray(Image.open(f"{MD}/HB_Skin/T_HB_Skin_BaseColor_2K.jpg").convert("RGB"), "f4") / 255; bn = img(f"{MD}/HB_Skin/T_HB_Skin_Normal_2K.jpg"); iy, ix = ((-(z / 1.0) % 1) * 2047).astype(int), ((y / 1.0) % 1 * 2047).astype(int); base = lin(b)[iy, ix]
    P = np.stack([y, z, 0 * y], -1); lo = lambda f, o, s=0: np.asarray(Image.fromarray(NY_(np.stack([y[::4, ::4] * f, z[::4, ::4] * f, 0 * y[::4, ::4] + s], -1), 1.0, o).astype("f4")).resize((w, h), Image.BICUBIC))  # noqa: E731
    fi = np.random.default_rng(2); grain = tnoise(fi, h, w, 700, 380, 0); mott = tnoise(fi, h, w, 90, 60, 1.0)
    ink = np.zeros((h, w), "f4"); jx, jy = lo(9, 2, 3) * .0035 + lo(40, 1, 5) * .0009, lo(9, 2, 8) * .0035 + lo(40, 1, 11) * .0009; yy, zz = y + jx, z + jy

    def line(d, wd, o=1.0):                                                     # a brush loaded and running dry
        nonlocal ink
        e = wd * (1 + .28 * lo(7, 2, 17)); ink = np.maximum(ink, o * smooth(d + .0006 * grain, e * 1.15, e * .75))
    Zz = lambda Y_: z0 + H_ * .5 - (Y_ - 4600.0) * S  # noqa: E731
    I = PH.ISLES; import zlib
    for nm, (cx, cy, r) in I.items():
        dy, dz = yy - cx * S, zz - Zz(cy); m = np.hypot(dy, dz) < r * S * 2.6; a = np.arctan2(dz[m], dy[m]); sd = zlib.crc32(nm.encode()) % 97
        q = np.stack([np.cos(a) * 1.4 + sd, np.sin(a) * 1.4, 0 * a], -1); rad = r * S * 1.25 * (1 + .30 * NY_(q, 1.0, 2) + .045 * NY_(q * 4, 1.0, 1)); d = np.hypot(dy[m], dz[m] * 1.12); D = np.full((h, w), 9., "f4"); D[m] = np.abs(d - rad); line(D, .0034)
        sh = np.full((h, w), 9., "f4"); t = (dz[m] * .8 + dy[m] * .6); k = np.abs((t / .013) % 1 - .5) * .013; ins = rad - d; sh[m] = np.where((ins > .001) & (ins < .014 + .010 * np.sin(np.floor(t / .013) * 2.4)), .0065 - k, 9); line(sh, .0017, .85)                 # short strokes inside the shore
        pk = [(-.25, .05), (.18, -.10), (.02, .28)][: 1 + int(r > 900) + int(r > 1600)]
        for px, pz in pk:                                                       # a hill or two: two strokes each
            X_, Z_ = dy - px * r * S * 1.3, dz - pz * r * S * 1.3; s_ = r * S * (.26 + .22 * ((sd * 7 + px * 50) % 1)); hd = np.full((h, w), 9., "f4"); mm = (np.abs(X_) < s_) & (np.abs(Z_) < s_); hd[mm] = np.abs(Z_[mm] - (s_ * .55 - np.where(X_[mm] < 0, .75, 1.2) * np.abs(X_[mm]) - .004 * NY_(np.stack([X_[mm] * 90, 0 * X_[mm] + sd, 0 * X_[mm]], -1), 1.0, 1))) * .72; line(hd, .0024, .8)
    for a_, b_ in (("vardey", "lundr"), ("lundr", "hagey"), ("lundr", "mavastakkr"), ("mavastakkr", "varpa"), ("hagey", "saetrey"), ("saetrey", "lyngey"), ("varpa", "ketill"), ("vardey", "skarfasker"), ("skarfasker", "kaupangr")):
        A, B_ = np.array([I[a_][0] * S, Zz(I[a_][1])]), np.array([I[b_][0] * S, Zz(I[b_][1])]); D = B_ - A; L_ = np.hypot(*D); t = np.clip(((yy - A[0]) * D[0] + (zz - A[1]) * D[1]) / L_ ** 2, 0, 1); d = np.hypot(yy - A[0] - t * D[0], zz - A[1] - t * D[1] - .02 * np.sin(np.pi * t)); gap = np.abs((t * L_ / .024) % 1 - .5) * .024
        inside = (t * L_ > I[a_][2] * S * 1.4) & ((1 - t) * L_ > I[b_][2] * S * 1.4); line(np.where((gap < .0062) & inside, d, 9), .0027, .9)
    rm = np.minimum(np.minimum(y + W_ / 2, W_ / 2 - y), np.minimum(z - z0, z0 + H_ - z)); line(np.abs(rm + jx - .085), .0022, .9); line(np.abs(rm + jy - .098), .0011, .7)
    wear = np.clip(.86 + .16 * mott + .18 * lo(3, 3, 30), .35, 1) * np.clip(1.02 - .20 * grain, .5, 1); blot = gaussian_filter(ink, 5) * .16; ink = np.clip(ink * wear + blot, 0, 1)
    edge = smooth(rm, .10, .0); smoke = np.clip(.5 + .7 * lo(.7, 3, 40), 0, 1) * .22; hands = np.clip(lo(2.1, 2, 50) - .3, 0, 1) * .25
    c = base * np.array([1.02, .93, .78], "f4") * (1 - .25 * edge - hands)[..., None] * (1 - smoke[..., None] * np.array([.7, .9, 1.0])) * (1 + .05 * mott)[..., None]; c = c * (1 - ink[..., None]) + ink[..., None] * np.array([.030, .022, .016], "f4")
    save("HB_Chart", np.clip(c, .02, .75).astype("f4"), nor=bn[iy, ix], rough=np.clip(.62 + .12 * lo(3, 2, 60) + .15 * ink, .3, .95), tile=1.0, tiles=False, note="Drawing of the isles on skin; fits stickchart_a only.", src=[dict(id="HB_Skin", licence="see HB_Skin"), dict(id="own drawing", licence="own work")])


def sootiron():
    """The underside of a pot that hangs over fire: hammered plate under a dry, scabby crust of soot, scoured through here and there."""
    n = 2048; rng = np.random.default_rng(77); b = lin(np.asarray(Image.open(f"{MD}/HammeredIron/T_HammeredIron_BaseColor_2K.jpg").convert("RGB"), "f4") / 255); q = np.asarray(Image.open(f"{MD}/HammeredIron/T_HammeredIron_Normal_2K.jpg").convert("RGB"), "f4") / 127.5 - 1
    a, f, m, l = tnoise(rng, n, n, 5, 5), tnoise(rng, n, n, 60, 60, 1.2), tnoise(rng, n, n, 180, 180, .6), tnoise(rng, n, n, 18, 18, 1.0); cr = np.abs(tnoise(rng, n, n, 26, 26, .8)); k = smooth(a * .55 + l * .45 + f * .22, -.75, -.25)
    scab = smooth(l + .5 * f, .3, .9); h = k * (.35 + .28 * f + .16 * m + .55 * scab) - k * .5 * np.exp(-(cr / .05) ** 2) * scab
    soot = np.clip(.030 * (1 + .30 * f + .22 * m) + .018 * scab, .02, .1)[..., None] * np.array([1.05, 1, .96], "f4"); ash = smooth(tnoise(rng, n, n, 30, 30, 1.0) + .4 * m, 1.5, 2.4)[..., None] * .10
    c = b * .62 * (1 - k[..., None]) + k[..., None] * (soot + ash); nn = nrm(h * .0011, .5 / n) * 2 - 1; nn = nn + np.stack([q[..., 0], q[..., 1], 0 * a], -1) * (1 - k * .75)[..., None]; nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
    save("HB_SootIron", np.clip(c, .02, .7).astype("f4"), nor=(nn * .5 + .5).astype("f4"), rough=np.clip(.93 - .30 * (1 - k) + .04 * m, .4, 1), occ=np.clip(.86 + .16 * h, .5, 1), tile=.5, note="Soot crust on iron.", src=[dict(id="HammeredIron", licence="see HammeredIron"), dict(id="own soot layer", licence="own work, computed")], metal=np.clip(.75 * (1 - k), 0, 1))


def tar():
    """Pine tar: near black, brown where it is thin, glossy, with the wrinkled skin it grows in the cold and grit stuck in it."""
    n = 2048; rng = np.random.default_rng(5); wx, wy = tnoise(rng, n, n, 4, 4) * .03, tnoise(rng, n, n, 4, 4) * .03; y, x = np.mgrid[0:n, 0:n].astype("f4") / n
    skin = smooth(tnoise(rng, n, n, 3.4, 3.4) + .3 * tnoise(rng, n, n, 14, 14), -.15, .5); w = np.sin(2 * np.pi * (x * 9 + y * 17 + 2.3 * tnoise(rng, n, n, 3, 3) + .5 * tnoise(rng, n, n, 9, 9))) * .5 + np.sin(2 * np.pi * (x * -14 + y * 11 + 2.0 * tnoise(rng, n, n, 3, 3))) * .35; w = np.abs(w) ** 1.4; gr = np.clip(tnoise(rng, n, n, 260, 260) - 2.6, 0, 1); bub = np.clip(tnoise(rng, n, n, 46, 46, 1.0) - 1.9, 0, 1)
    h = skin * w * .9 + gr * .5 + bub * .8; c = np.array([.026, .017, .011], "f4") * (1 + .35 * tnoise(rng, n, n, 6, 6))[..., None] + skin[..., None] * np.array([.016, .014, .012], "f4") + (gr[..., None] * .25)
    save("HB_Tar", np.clip(c, .03, .4).astype("f4"), h * .0011, .5 / n, rough=np.clip(.13 + .26 * skin + .25 * gr + .05 * tnoise(rng, n, n, 11, 11), .08, .7), tile=.5, note="Pine tar, skinned over in places.", src=[dict(id="own", licence="own work, computed")])


def tiderock():
    """Two shore coats over the photographed basalt: barnacles with the bare black rock between them, and the green film of the splash zone above."""
    n = 2048; rng = np.random.default_rng(41); f = f"{MD}/BasaltFieldstoneB/T_BasaltFieldstoneB_"; B = json.load(open(f"{MD}/MANIFEST.json")) if False else None
    b = lin(np.asarray(Image.open(f + "BaseColor_2K.jpg").convert("RGB").resize((n, n)), "f4") / 255); q = np.asarray(Image.open(f + "Normal_2K.jpg").convert("RGB").resize((n, n)), "f4") / 127.5 - 1; L = (b @ W3); T_ = .5; px = T_ / n
    den = smooth(tnoise(rng, n, n, 4, 4) + .55 * tnoise(rng, n, n, 15, 15), -.35, .85); Ht = np.zeros((n, n), "f4"); C = np.zeros((n, n), "f4"); A = np.zeros((n, n), "f4"); G = np.zeros((n, n), "f4")
    m = 15000; xy = rng.integers(0, n, (m, 2)); rad = np.exp(rng.normal(np.log(.0026), .38, m)) / px; ok = rng.random(m) < den[xy[:, 0], xy[:, 1]]
    for (y0, x0), r in zip(xy[ok], rad[ok]):
        R = int(r * 1.5) + 2; g = np.arange(-R, R + 1); yy, xx = np.meshgrid(g, g, indexing="ij"); el = rng.uniform(.8, 1); an = rng.random() * 3.14; u, v = (xx * np.cos(an) + yy * np.sin(an)), (-xx * np.sin(an) + yy * np.cos(an)) / el; d = np.hypot(u, v) / r; th = np.arctan2(v, u); rib = .5 + .5 * np.cos(th * rng.integers(6, 9) * 2 + rng.random() * 6); d = d * (1 + .07 * rib)
        cone = np.interp(d, [0, .26, .34, .42, 1.0], [.45, .48, 1.0, .97, 0]) * r * .62 * (1 + .10 * rib * (d > .4)); a = (d < 1.0).astype("f4"); c = np.interp(d, [0, .20, .30, .40, 1.0], [.35, .30, .55, 1.0, .72]) * (.86 + .20 * rib) * rng.uniform(.75, 1.08)
        iy, ix = np.ix_((y0 + g) % n, (x0 + g) % n); old = Ht[iy, ix]; up = (cone > old) & (a > 0); Ht[iy, ix] = np.where(up, cone, old); C[iy, ix] = np.where(up, c, C[iy, ix]); A[iy, ix] = np.maximum(A[iy, ix], a); G[iy, ix] = np.where(up, rng.random(), G[iy, ix])
    base = b * .42; al = gaussian_filter(A, .8)[..., None]; bc = np.array([.36, .335, .285], "f4") * C[..., None]; bc = bc * (1 - .35 * smooth(G, .7, .9))[..., None] + smooth(G, .8, .95)[..., None] * np.array([.02, .05, .01], "f4"); occ = np.clip(1 - .55 * smooth(gaussian_filter(A, 9, mode="wrap"), .15, .8) * (1 - A), .35, 1)
    c = base * occ[..., None] * (1 - al) + bc * al; nn = nrm(Ht * px * 1.0, px) * 2 - 1; nn = nn + np.stack([q[..., 0], q[..., 1], 0 * L], -1) * (1 - .6 * A)[..., None]; nn /= np.linalg.norm(nn, axis=-1, keepdims=True); sr = [dict(id="BasaltFieldstoneB", licence="see BasaltFieldstoneB"), dict(id="own barnacles", licence="own work, computed")]
    save("HB_TideRock", np.clip(c, .02, .7).astype("f4"), nor=(nn * .5 + .5).astype("f4"), rough=np.clip(.42 + .38 * A, .1, 1), occ=occ, tile=T_, note="Barnacled basalt of the tidal zone.", src=sr)
    k = smooth(tnoise(rng, n, n, 5, 5) + .6 * tnoise(rng, n, n, 24, 24) + .25 * tnoise(rng, n, n, 120, 120), -.5, .7) * .72; fz = tnoise(rng, n, n, 300, 90, .4); g = np.array([.060, .068, .022], "f4") * (1 + .30 * fz + .5 * (L / L.mean() - 1))[..., None] * (1 + .4 * tnoise(rng, n, n, 9, 9))[..., None]
    c = b * .62 * (1 - k[..., None]) + g * k[..., None]; nn = np.stack([q[..., 0], q[..., 1], q[..., 2]], -1) + (nrm(fz * .00008 * k, px) * 2 - 1) * [1, 1, 0]; nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
    save("HB_AlgaeRock", np.clip(c, .02, .7).astype("f4"), nor=(nn * .5 + .5).astype("f4"), rough=np.clip(.62 - .22 * k, .1, 1), tile=T_, note="Splash-zone basalt with green algae.", src=[sr[0], dict(id="own algae layer", licence="own work, computed")])


def hay():
    """Hay in the mass: thousands of dry blades and stems of the plant kit's length and width, one over another every way, gold to grey-green."""
    from PIL import ImageDraw
    n, S_ = 2048, 2; N = n * S_; rng = np.random.default_rng(3); T_ = .8; px = N / T_; m = 26000
    im = Image.new("RGB", (N, N), (22, 18, 10)); hi = Image.new("L", (N, N), 0); D, E = ImageDraw.Draw(im), ImageDraw.Draw(hi)
    pal = np.array([[.44, .36, .19], [.38, .30, .15], [.33, .30, .15], [.50, .43, .26], [.28, .22, .12], [.27, .27, .13], [.42, .37, .24]]); q8 = lambda c: tuple(int(v) for v in np.clip(c * 255, 0, 255))  # noqa: E731
    for i in range(m):
        z = i / m; L = rng.uniform(.06, .30) * px; w = max(2, int(round(rng.uniform(.0011, .0036) * px))); a = rng.normal(np.pi / 2, .75); x, y = rng.random(2) * N; k = rng.normal(0, .5); t = np.linspace(-.5, .5, 7); an = a + k * t; P = np.stack([x + np.cumsum(np.cos(an)) * L / 7, y + np.cumsum(np.sin(an)) * L / 7], 1)
        c = pal[rng.integers(7)] * rng.uniform(.65, 1.15) * (.45 + .60 * z); nx = np.array([-(P[-1] - P[0])[1], (P[-1] - P[0])[0]]) / L
        for ox in (-N, 0, N):
            for oy in (-N, 0, N):
                Q = P + [ox, oy]
                if Q[:, 0].max() < -9 or Q[:, 0].min() > N + 9 or Q[:, 1].max() < -9 or Q[:, 1].min() > N + 9:
                    continue
                f = lambda o: [tuple(v) for v in Q + nx * o]  # noqa: E731
                D.line(f(w * .55 + 1), fill=q8(c * .25), width=w); D.line(f(0), fill=q8(c), width=w); D.line(f(-w * .22), fill=q8(c * 1.25), width=max(1, w // 3)); E.line(f(0), fill=int(30 + 225 * z), width=w)
    im = np.asarray(im.resize((n, n), Image.BOX), "f4") / 255; hh = np.asarray(hi.resize((n, n), Image.BOX), "f4") / 255; px = n / T_
    save("HB_Hay", np.clip(im, .03, .75), gaussian_filter(hh, .8, mode="wrap") * .006, 1 / px, rough=.82, occ=np.clip(.55 + .5 * hh, .4, 1), two=True, tile=T_, note="Hay; stems mostly along V.", src=[dict(id="own", licence="own work, computed")])


SETS = dict(hay=hay, tiderock=tiderock, sootiron=sootiron, tar=tar, netcloth=netcloth, hornb=hornb, chart=chart, peatface=peatface, ribbone=ribbone, ground=ground, embers=embers, hair=hair, hull=hull, logend=logend, oldlog=oldlog)
if __name__ == "__main__":
    for k in sys.argv[1:] or SETS:
        SETS[k]()

"""Mats under the plants, tiling, 2K = 0.5 m: pl_thatch (moss with old grass laid over it) and pl_peat (wet peat, sphagnum, dead rush).
Moss from ambientCG Moss001 / Moss004 (CC0 scans); the straws are painted one by one with the blade atlas' own colours."""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
import texlib as T
S = 2048


def straws(col, h, n, pal, rng, L=(120, 420), W=(3, 8)):
    """Curved straws drawn into colour and height, wrapping at the borders; later ones lie on top."""
    B = 256
    C, H = np.pad(col, ((B, B), (B, B), (0, 0)), mode="wrap"), np.pad(h, B, mode="wrap")
    for batch in range(6):
        m = len(range(batch, n, 6))
        im = Image.new("RGB", (S, S)); hi = Image.new("L", (S, S)); d, e = ImageDraw.Draw(im), ImageDraw.Draw(hi)
        cov = Image.new("L", (S, S)); dc = ImageDraw.Draw(cov)
        for _ in range(m):
            p = rng.random(2) * S
            a = rng.random() * 6.283 if rng.random() < .6 else rng.normal(-.6, .5)
            l, w = rng.uniform(*L), rng.uniform(*W)
            k = rng.normal(0, .7)
            t = np.linspace(0, 1, 9)
            an = a + k * t
            q = p + np.cumsum(np.column_stack([np.cos(an), np.sin(an)]) * l / 9, 0)
            c = np.array(pal[rng.integers(len(pal))]) * rng.uniform(.6, 1.25)
            c8 = tuple(int(v * 255) for v in T.srgb(np.clip(c, 0, 1)))
            for ox in (-S, 0, S):
                for oy in (-S, 0, S):
                    r = [tuple(z) for z in q + [ox, oy]]
                    if max(z[0] for z in r) < 0 or min(z[0] for z in r) > S or max(z[1] for z in r) < 0 or min(z[1] for z in r) > S:
                        continue
                    d.line(r, fill=c8, width=int(w), joint="curve"); dc.line(r, fill=255, width=int(w), joint="curve")
                    e.line(r, fill=150, width=int(w), joint="curve"); e.line(r, fill=255, width=max(1, int(w * .45)), joint="curve")
        cv = np.asarray(cov, np.float32) / 255
        sh = ndi.gaussian_filter(np.roll(cv, (3, 3), (0, 1)), 4, mode="wrap")
        col = col * (1 - .5 * sh * (1 - cv))[..., None]
        k = ndi.gaussian_filter(cv, .7, mode="wrap")[..., None]
        ic = T.lin(np.asarray(im, np.float32) / 255)
        i = ndi.distance_transform_edt(cv < .5, return_distances=False, return_indices=True)
        shade = (.55 + .45 * np.asarray(hi, np.float32) / 255)
        shade = ndi.gaussian_filter(np.where(cv > .5, shade, 1), .8)
        col = col * (1 - k) + ic[i[0], i[1]] * shade[..., None] * k
        h = np.maximum(h, 0) * (1 - k[..., 0]) + (h * .4 + .35 + .5 * ndi.gaussian_filter(np.asarray(hi, np.float32) / 255, 1)) * k[..., 0]
    return col, h


def main():
    rng = np.random.default_rng(3)
    STRAW = [(.46, .37, .19), (.56, .48, .29), (.23, .155, .075), (.33, .25, .12), (.17, .11, .055), (.40, .33, .15), (.20, .20, .06)]
    c, h = T.acg("Moss001", "Color", size=(S, S)), T.acg("Moss001", "Displacement", data=True, size=(S, S))
    gr = T.smooth_(c[..., 1] / (c[..., 0] + 1e-3), .92, 1.12)[..., None]      # the living moss of the scan; its leaf litter becomes soil and old thatch
    l = T.lum(c)[..., None]
    base = c * np.array([.95, .92, .8]) * gr + (l ** .9 * np.array([.55, .42, .26])) * (1 - gr) * .8
    base = np.clip(base * np.array([.62, .74, .55]), .008, .5)
    col, hh = straws(base.astype(np.float32), h.astype(np.float32), 1700, STRAW, rng)
    ao = np.clip(.45 + .8 * (hh - ndi.gaussian_filter(hh, 14, mode="wrap") + .25), .3, 1)
    T.save("pl_thatch", np.clip(col * .72, .008, .7).astype(np.float32), T.normal(ndi.gaussian_filter(hh, 1, mode="wrap") * 26, 1.5, wrap=True), np.full((S, S), .88, np.float32), ao=ao)

    c, h = T.acg("Moss004", "Color", size=(S, S)), T.acg("Moss004", "Displacement", data=True, size=(S, S))
    c1, h1 = T.acg("Moss001", "Color", size=(S, S)), T.acg("Moss001", "Displacement", data=True, size=(S, S))
    l = T.lum(c)[..., None]; l = np.clip(l / l.mean(), .2, 2.5)
    k = T.smooth_(T.noise((S, S), 520, 8, 5), .1, 1.1)[..., None]
    sph = l * (np.array([.095, .105, .026]) * (1 - k) + np.array([.085, .042, .024]) * k)      # sphagnum: olive, wine red here and there
    fib = T.lum(c1)[..., None]; fib = np.clip(fib / fib.mean(), .15, 3) ** 1.2
    pt = fib * np.array([.036, .024, .015])                                                    # raw peat: fibrous, nearly black
    w = T.smooth_(T.noise((S, S), 300, 12, 6) + (h - h.mean()) * 4, -.55, .45)[..., None]
    base = np.clip(sph * w + pt * (1 - w), .006, .4)
    hh = (h * w[..., 0] + (h1 * .5 - .1) * (1 - w[..., 0])).astype(np.float32)
    col, hh = straws(base.astype(np.float32), hh, 2300, [(.24, .17, .085), (.16, .095, .05), (.10, .060, .034), (.30, .23, .12), (.07, .045, .028)], rng, W=(3, 7))
    ro = np.clip(.82 - .22 * (1 - w[..., 0]) * T.smooth_(-T.noise((S, S), 200, 15, 3), -.2, .8), .3, .95)
    T.save("pl_peat", np.clip(col * .9, .006, .6).astype(np.float32), T.normal(ndi.gaussian_filter(hh, 1, mode="wrap") * 30, 1.4, wrap=True), ro.astype(np.float32), ao=np.clip(.4 + .8 * hh, .25, 1))

    # pl_moss: the body of the moss cushions and mats (ambientCG Moss003, olive)
    c, h = T.acg("Moss003", "Color", size=(S, S)), T.acg("Moss003", "Displacement", data=True, size=(S, S))
    l = T.lum(c)[..., None]
    col = (l / l.mean()) ** 1.1 * np.array([.085, .100, .022]) * (1 + .18 * T.noise((S, S), 500, 31, 4)[..., None] * np.array([1.2, .7, .5]))
    T.save("pl_moss", np.clip(col, .008, .5).astype(np.float32), T.normal(ndi.gaussian_filter(h, 1, mode="wrap") * 70, 1.4, wrap=True), np.full((S, S), .85, np.float32), ao=np.clip(.35 + h, .2, 1))
    col = (l / l.mean()) ** 1.3 * np.array([.080, .078, .040]) * (1 + .15 * T.noise((S, S), 400, 33, 4)[..., None])
    T.save("pl_woolly", np.clip(col, .008, .5).astype(np.float32), T.normal(ndi.gaussian_filter(h, 1, mode="wrap") * 70, 1.4, wrap=True), np.full((S, S), .9, np.float32), ao=np.clip(.35 + h, .2, 1))


if __name__ == "__main__":
    main()

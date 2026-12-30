"""Round-three material sets of the harbour.   bl.py --cmd python3 harbour/mats3.py [set ...]      (helpers and manifest entry: mats2.save)"""
import sys

import numpy as np
from scipy.ndimage import gaussian_filter

import mats2 as M2
from mats2 import MD, img, lin, save, smooth, tnoise

OWN = [dict(id="own", licence="own work, computed")]


def streaks(rng, n, ang, along, across):
    """noise on a torus drawn out along ang (radians from U towards V): lengths as a share of the sheet"""
    k = np.fft.fftfreq(n, 1 / n).astype("f4"); kx, ky = np.meshgrid(k, k); a, b = kx * np.cos(ang) + ky * np.sin(ang), -kx * np.sin(ang) + ky * np.cos(ang)
    A = np.exp(-(a * along) ** 2 * 9.87 / 2 - (b * across) ** 2 * 9.87 / 2); A[0, 0] = 0
    z = np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * A).real.astype("f4"); return z / z.std()


def rope():
    """Three-strand rope, one lay to the sheet: U round the rope, V along it (one sheet = pi x diameter). Ten yarns to a strand, lying between the strand and the rope's axis,
    each a bundle of fibres; broken fibres stand off and lie across."""
    n = 1024; v, u = np.mgrid[0:n, 0:n].astype("f4") / n; v = 1 - v                                                      # picture rows run down
    f = 3 * (u - v); k = np.floor(f) % 3; f = f - np.floor(f); s = 2 * f - 1
    for name, seed, tone in (("HB_Rope", 3, 0), ("HB_RopeTar", 8, 1)):
        rng = np.random.default_rng(seed); wob = .10 * tnoise(rng, n, n, 5, 5)
        y = 30 * u - 14 * v + k * 7.3 + .55 * s ** 3 + wob; i = np.floor(y); fy = y - i; ys = 2 * fy - 1                      # yarns, bent where the strand rolls under
        yarn = np.sqrt(np.clip(1 - (ys * .96) ** 2, 0, 1)); ang = np.arctan2(-30, 14)                                    # picture space: V down
        fib = streaks(rng, n, np.arctan2(-1, .60), .05, .0011) * .6 + streaks(rng, n, np.arctan2(-1, .30), .035, .0009) * .5; tw = np.sin(2 * np.pi * (fy * 2.0 + (u * 14 + v * 30) * 1.0))
        shade = np.random.default_rng(seed + 50).uniform(.72, 1.18, 4096)[(i.astype(int) * 37 + k.astype(int) * 911) % 4096].astype("f4"); shade = 1 + (gaussian_filter(shade, 1.2, mode="wrap") - 1) * .8
        gro = np.sqrt(np.clip(1 - s ** 2, 0, 1)); worn = smooth(gro + .10 * tnoise(rng, n, n, 9, 9), .80, 1.15)
        h = .55 * gro + .36 * yarn * (1 - .45 * worn) + .05 * fib + .035 * tw * yarn
        L = (.34 + .62 * yarn ** 1.3) * shade * (1 + .20 * fib) * (.42 + .58 * smooth(gro, .02, .62)) * (1 + .04 * tnoise(rng, n, n, 6, 6))
        from PIL import Image, ImageDraw                                                                               # loose fibres lying over the lay
        im = Image.new("L", (n * 2, n * 2), 0); D = ImageDraw.Draw(im)
        for _ in range(900):
            x0, y0 = rng.random(2) * n * 2; a = rng.normal(-1.1, .55); l = rng.uniform(40, 190); c_ = rng.normal(0, .012); p = [(x0, y0)]
            for _s in range(9):
                p.append((p[-1][0] + np.cos(a) * l / 9, p[-1][1] + np.sin(a) * l / 9)); a += c_ * l / 9
            for ox in (-2 * n, 0, 2 * n):
                for oy in (-2 * n, 0, 2 * n):
                    D.line([(x + ox, y_ + oy) for x, y_ in p], fill=int(rng.uniform(90, 230)), width=2)
        hair = np.asarray(im.resize((n, n), Image.BOX), "f4") / 255; sh = np.roll(gaussian_filter(hair, 1.6, mode="wrap"), (2, 1), (0, 1)); L = L * (1 - .35 * sh) * (1 - hair * .7) + hair * .7 * 1.12; h = h + hair * .10
        if tone == 0:
            col = L[..., None] * np.array([.46, .345, .205], "f4") * (1 + np.array([.02, 0, -.05], "f4") * (shade - 1)[..., None] * 6); rough = .92 - .05 * worn; col = col * (.80 + .20 * smooth(gro, .3, .9))[..., None]
        else:                                                                                                           # tar in the grooves, the crowns rubbed back to brown fibre
            t = np.clip(.80 - .50 * worn - .12 * fib * yarn + .25 * (1 - yarn) + .05 * tnoise(rng, n, n, 9, 9), .15, 1)[..., None]; col = L[..., None] * np.array([.185, .135, .090], "f4") * (1 - t) + t * np.array([.030, .021, .015], "f4") * (.7 + .6 * L[..., None]); rough = .84 - .38 * t[..., 0]
        save(name, np.clip(col, .012, .7).astype("f4"), h * .055, 1 / n, k=1.0, rough=rough, occ=np.clip(.45 + .60 * gro, .3, 1), tile=.1, note="Laid rope: U once round, V = pi x diameter. Vertex colour dyes it.", src=OWN)


def tarpool():
    """Pine tar standing in a pot or run down a stave: near black, brown where thin, a dull skin in broad soft plates, a few bubbles, ash and grit. No ripple pattern."""
    n = 1024; rng = np.random.default_rng(5); T = lambda f, s=0.0: tnoise(rng, n, n, f, f, s)  # noqa: E731
    pl = np.abs(T(3) + .35 * T(9)); seam = np.exp(-(pl / .10) ** 2); skin = smooth(T(2.5) + .4 * T(8), -.4, .8); ash = smooth(T(90, .4) + .55 * T(5), 2.3, 3.2); y, x = np.mgrid[0:n, 0:n] / n; bub = np.zeros((n, n), "f4"); br = np.zeros((n, n), "f4")
    for _ in range(46):
        cx, cy = rng.random(2); r = rng.uniform(.0025, .010); d = np.hypot((x - cx + .5) % 1 - .5, (y - cy + .5) % 1 - .5) / r; bub = np.maximum(bub, np.sqrt(np.clip(1 - d ** 2, 0, 1)) * r * 60); br = np.maximum(br, np.exp(-((d - 1) / .16) ** 2) * .6)
    h = .55 * T(3) + .10 * seam + bub * .5 + ash * .35 + .02 * T(40) * skin
    c = np.array([.030, .021, .015], "f4") * (1 + .25 * T(4))[..., None] + skin[..., None] * np.array([.014, .011, .009], "f4") + (ash * .16 + br * .02)[..., None]
    save("HB_TarPool", np.clip(c, .02, .4).astype("f4"), h * .0011, .5 / n, rough=np.clip(.16 + .22 * skin + .5 * ash + .06 * seam, .1, .9), tile=.5, note="Pine tar.", src=OWN)


def stockfish():
    """Left half: dried cod skin, grey-olive with a pale lateral line, finely wrinkled; right half: the flesh side, cream to amber, fibres along the fish. V runs head (0) to tail (1)."""
    W, H_ = 1024, 2048; rng = np.random.default_rng(41); T = lambda fx, fy, s=0.0: tnoise(rng, H_, W, fx, fy, s)  # noqa: E731
    v, u = np.mgrid[0:H_, 0:W].astype("f4"); v, u = v / H_, u / W; wr = T(150, 9) * .6 + T(70, 5) * .8 + T(260, 24) * .35; fine = T(420, 60); x = np.clip(u / .5, 0, 1) - .5                                 # v = 0 is the picture's top: the tail
    sp = smooth(T(34, 48) + .6 * T(12, 16), .7, 1.7); ribs = np.sin(2 * np.pi * (v * 95 + .6 * T(6, 5) + np.abs(x) * 5)) * smooth(v, .30, .12); lat = np.exp(-((np.abs(x + .012 * T(2, 4)) - .20) / .012) ** 2)
    sk = np.array([.36, .335, .265], "f4") * (1 + .10 * T(7, 5, 1)[..., None]) * (1 + .07 * wr[..., None]) * (1 - .16 * sp[..., None]) + lat[..., None] * .09; pale = smooth(np.abs(x) + .05 * T(6, 6), .16, .42)[..., None]; sk = sk * (1 - pale) + pale * np.array([.62, .54, .39], "f4") * (1 + .07 * wr[..., None])
    sk = sk * (1 + .10 * ribs[..., None]); sk = sk + smooth(T(40, 40, .6), 1.6, 2.6)[..., None] * .12                                                       # salt bloom
    xf = np.clip((u - .5) / .5, 0, 1) - .5; am = smooth(T(9, 5, .8), .2, 1.6)[..., None]; fl = np.array([.70, .60, .43], "f4") * (1 + .07 * wr + .03 * fine)[..., None]; fl = fl * (1 - .35 * am) + .35 * am * np.array([.55, .37, .18], "f4"); bl = (np.exp(-(xf / .035) ** 2) * (.5 + .5 * smooth(T(4, 12), -.5, .8)))[..., None]; fl = fl * (1 - .62 * bl) + bl * .62 * np.array([.16, .075, .045], "f4")
    dirt = smooth(T(14, 7, .9), 1.0, 2.4)[..., None]; fl = fl * (1 - .35 * dirt); m = smooth(u, .492, .508)[..., None]; c = sk * (1 - m) + fl * m
    h = .50 * wr + .16 * fine + .22 * ribs * (1 - m[..., 0]) - .3 * bl[..., 0] * m[..., 0]
    save("HB_StockFish", np.clip(c, .02, .75).astype("f4"), h * .00020, .22 / W, rough=np.clip(.66 - .12 * am[..., 0] * m[..., 0] + .06 * wr, .4, .95), occ=np.clip(.92 + .06 * wr, .5, 1), tile=1.0, tiles=False, note="Dried cod: skin on the left half, flesh on the right. Fits fish.py.", src=OWN)


def bone():
    """Weathered whale bone: grain, slits and drying cracks along V, fine pores, no green (vertex colour brings that). 0.5 m."""
    n = 2048; rng = np.random.default_rng(23); L = lambda a, x, d=np.pi / 2: streaks(rng, n, d, a, x)  # noqa: E731
    big, mid = tnoise(rng, n, n, 5, 2, .8), tnoise(rng, n, n, 16, 5, .8); g1, g2, g3 = L(.05, .0011), L(.022, .0006), L(.11, .004)
    slit = smooth(L(.012, .00055), 1.55, 2.5) * smooth(mid, -.6, .8); pores = smooth(tnoise(rng, n, n, 330, 170), 1.7, 2.6) * smooth(tnoise(rng, n, n, 7, 4, .6), -.2, 1.0)
    cr = np.abs(L(.16, .010) + .30 * L(.03, .003)); crack = np.exp(-(cr / .028) ** 2) * smooth(L(.10, .03), .5, 1.2); flake = smooth(tnoise(rng, n, n, 11, 4, 1.1), .7, 1.0)
    h = .30 * g1 + .16 * g2 + .30 * g3 - 1.3 * slit - .8 * pores - 4.0 * crack - .7 * flake
    c = np.array([.56, .525, .445], "f4") * (1 + .085 * big + .06 * mid + .045 * g1 + .035 * g2)[..., None]; w = smooth(tnoise(rng, n, n, 6, 3, .8), .2, 1.6)[..., None]
    c = c * (1 - .35 * w) + .35 * w * np.array([.40, .345, .26], "f4"); c = c * (1 - .42 * slit - .35 * pores - .72 * crack - .16 * flake)[..., None]
    save("HB_BoneGrain", np.clip(c, .03, .72).astype("f4"), h * .00016, .5 / n, rough=np.clip(.80 + .05 * g1 + .08 * flake, .5, 1), occ=np.clip(1 - .5 * crack - .3 * slit - .3 * pores, .3, 1), tile=.5, note="Whale rib: grain along V.", src=OWN)


def fell():
    """HB_FellCards: 8 x 4 cards of straight hair; upper two rows dense (some 170 hairs), lower two open tufts. Every hair tapers to its own length and starts at its own height, so no card has a straight end; tone goes by the hair.
    HB_FellMat: the same hair lying close, 0.25 m, tips toward -V."""
    from PIL import Image, ImageDraw
    n, ss = 2048, 4; rng = np.random.default_rng(31); cw, ch = n * ss // 8, n * ss // 4; al, sh = np.zeros((n, n), "f4"), np.zeros((n, n), "f4")
    for r in range(4):
        for c in range(8):
            im, tn = Image.new("L", (cw, ch), 0), Image.new("L", (cw, ch), 128); D, E = ImageDraw.Draw(im), ImageDraw.Draw(tn)
            m = int(rng.integers(150, 190) if r < 2 else rng.integers(38, 60)); lean = rng.normal(0, .05); tips = np.sort(rng.uniform(.14, .86, 7 if r < 2 else 3)); sd = .20 if r < 2 else .10
            for i in range(m):                                                      # in locks: hairs run together towards a few points
                x0 = np.clip(rng.normal(.5, sd), .08, .92); kn = tips[np.abs(tips - x0).argmin()]; ed = 1 - (abs(x0 - .5) / .5) ** 2; l = np.clip(rng.beta(4, 2.2), .22, .97) * (.52 + .48 * ed); y0 = rng.random() ** 2 * .26; b = rng.normal(0, .022) + lean + (kn - x0) * rng.uniform(.25, .75); b2 = rng.normal(0, .022)
                t = np.linspace(0, 1, 15); x = np.clip(x0 + b * t ** 1.4 + b2 * np.sin(t * 3.1), .03, .97) * cw; y = ch * (1 - .012 - y0 * .8 - t * l * (.965 - y0 * .8)); w0 = rng.uniform(6.5, 10.5); g = np.clip(rng.normal(148, 26), 70, 235)
                for j in range(14):
                    w = max(1, int(round(w0 * min(1, .35 + t[j] * 5) * (1 - t[j] ** 1.8) + .8))); p = [(x[j], y[j]), (x[j + 1], y[j + 1])]; D.line(p, fill=255, width=w); E.line(p, fill=int(g * (.66 + .40 * t[j])), width=w + 6)
            a_ = np.asarray(im.resize((cw // ss, ch // ss), Image.BOX), "f4") / 255; q = np.asarray(tn.resize((cw // ss, ch // ss), Image.BOX), "f4") / 255; f = [gaussian_filter(a_, s_) + 1e-4 * 10 ** -k_ for k_, s_ in enumerate((2, 8, 40))]; hard = np.asarray(im.resize((cw // ss, ch // ss), Image.BOX), "f4") / 255 > .85
            q0 = q; fill = np.full_like(q, q[hard].mean())                          # the hair's own tone carried out into the empty part, or the edges go dark in the smaller pictures
            for s_ in (24, 8, 2.5):
                w_ = gaussian_filter(hard.astype("f4"), s_); fill = np.where(w_ > .02, gaussian_filter(q0 * hard, s_) / np.maximum(w_, .02), fill)
            q = np.where(a_ > .5, q0, fill); y1, x1 = r * ch // ss, c * cw // ss; al[y1:y1 + ch // ss, x1:x1 + cw // ss] = a_; sh[y1:y1 + ch // ss, x1:x1 + cw // ss] = q
    c = np.clip(sh * 1.05, .1, 1)[..., None] * np.array([.72, .70, .66], "f4")
    save("HB_FellCards", c.astype("f4"), gaussian_filter(sh, .7) * .0010, .3 / n, rough=.62, alpha=np.clip(al * 1.7, 0, 1), tiles=False, two=True, tile=1.0, note="Straight hair on masked cards, 8 x 4, tips up.", src=OWN)
    n = 2048; im = Image.new("L", (n, 2 * n), 70); D = ImageDraw.Draw(im); dirn = .17 * tnoise(rng, n, n, 3, 3); K = 90000; ys = np.sort(rng.random(K))[::-1]; xs = rng.random(K); cl = tnoise(rng, n, n, 26, 9); lk = tnoise(rng, n, n, 40, 12)                       # laid from the tail end up, so each lies on the one below it like thatch
    par = [(rng.normal(0, .045), rng.uniform(110, 260), rng.normal(150, 22), rng.normal(0, .0009), int(rng.choice([1, 2, 2, 3]))) for _ in range(K)]
    for y0, x0, (da, l, g, cv, w) in [(y_ + o, x_, p_) for o in (1, 0) for y_, x_, p_ in zip(ys, xs, par)]:
        i, j = int(y0 * n) % n, int(x0 * n) % n; a = dirn[i, j] + da + .09 * cl[i, j]; g = np.clip(g + 13 * lk[i, j], 60, 240); X, Y = x0 * n, y0 * n
        for k in range(4):
            X2, Y2 = X + np.sin(a) * l / 4, Y + np.cos(a) * l / 4; a += cv * l; f = int(np.clip(g * (.50 + .20 * k), 20, 250))
            for ox in (0, -n, n) if (X2 > n - 3 or X2 < 3) else (0,):
                D.line([(X + ox, Y), (X2 + ox, Y2)], fill=f, width=max(1, w - (k == 3)))
            X, Y = X2, Y2
    q = np.asarray(im, "f4")[n // 4: n // 4 + n] / 255; q = np.roll(q, n // 4, 0); q = q / q.mean(); c = np.clip(.40 * q ** 1.05, .06, .75)[..., None] * np.array([1.02, 1.0, .95], "f4")
    save("HB_FellMat", c.astype("f4"), gaussian_filter(q, .8, mode="wrap") * .00045, .25 / n, rough=np.clip(.72 - .1 * (q - 1), .4, 1), occ=np.clip(.55 + .4 * q, .3, 1), tile=.25, note="Straight hair lying close, tips toward -V.", src=OWN)


def muck():
    """HB_Muck: midden earth. Photographed soil, black with ash and rot, full of crushed shell and splinters of bone."""
    from PIL import Image, ImageDraw
    n = 2048; d = M2.PH + "brown_mud_dry/"; c, h, a = lin(img(d + "diff.jpg", (n, n))), img(d + "disp.png", (n, n), gray=True), img(d + "arm.jpg", (n, n)); rng = np.random.default_rng(12); T = 1.2
    hm = (h - h.mean()) / (h.max() - h.min()) * .055; L = (c @ np.array([.2126, .7152, .0722], "f4"))[..., None]; c = np.clip(L + (c - L) * .55, .002, 1); c = c / np.median(L)
    ash = smooth(tnoise(rng, n, n, 5, 5) + .5 * tnoise(rng, n, n, 22, 22), .55, 2.2)[..., None]; c = np.clip(.044 * c ** .85 * np.array([1.10, 1.0, .86], "f4") * (1 + .14 * tnoise(rng, n, n, 7, 7))[..., None], .012, .20); c = c * (1 - .55 * ash) + .55 * ash * np.array([.085, .080, .074], "f4") * np.clip(L / np.median(L), .5, 1.6)
    ss = 2; N = n * ss; col, hi = Image.new("RGB", (N, N), 0), Image.new("L", (N, N), 0); al = Image.new("L", (N, N), 0); D, E, F = ImageDraw.Draw(col), ImageDraw.Draw(hi), ImageDraw.Draw(al); dr = tnoise(rng, 256, 256, 6, 6); px = N / T
    pal = np.array([[196, 188, 172], [178, 166, 146], [150, 156, 166], [104, 112, 128], [186, 160, 128], [168, 142, 104]], float)
    for i in range(15000):
        x, y = rng.random(2) * N
        if rng.random() > smooth(dr[int(y / N * 256), int(x / N * 256)], -1.6, 1.2) * .85 + .15:
            continue
        s_ = min(rng.lognormal(np.log(.0046), .55), .017) * px / 2; m = int(rng.integers(5, 9)); an = np.sort(rng.random(m)) * 6.283; el = rng.uniform(.35, .9); ro = rng.random() * 6.283; q = np.column_stack([np.cos(an), np.sin(an) * el]) * rng.uniform(.75, 1.15, (m, 1)) * s_; q = q @ np.array([[np.cos(ro), np.sin(ro)], [-np.sin(ro), np.cos(ro)]]); t = np.clip(pal[int(rng.choice(6, p=[.28, .24, .16, .14, .10, .08]))] * rng.uniform(.42, .92), 0, 255)
        for ox in (0, -N, N):
            for oy in (0, -N, N):
                if -30 * ss < x + ox < N + 30 * ss and -30 * ss < y + oy < N + 30 * ss:
                    p = [(a_ + x + ox, b_ + y + oy) for a_, b_ in q]; D.polygon(p, fill=tuple(int(v) for v in t)); E.polygon(p, fill=int(rng.uniform(110, 240))); F.polygon(p, fill=int(rng.uniform(170, 255)))
    f = np.asarray(col.resize((n, n), Image.BOX), "f4") / 255; al = np.asarray(al.resize((n, n), Image.BOX), "f4") / 255; e = np.asarray(hi.resize((n, n), Image.BOX), "f4") / 255; f = np.clip(f / np.maximum(al, .05)[..., None], 0, 1) ** 2.2
    soil = smooth(tnoise(rng, n, n, 190, 190) + .5 * tnoise(rng, n, n, 60, 60), .2, 1.4); al = np.clip(al * 1.15, 0, 1) * (1 - .7 * soil); sh = np.clip(gaussian_filter(al, 2.2, mode="wrap") * 1.3, 0, 1)                               # earth clings to them
    c = c * (1 - .35 * sh)[..., None] * (1 - al[..., None]) + f * al[..., None]; hm = hm + gaussian_filter(e * al, .8, mode="wrap") * .0016
    save("HB_Muck", np.clip(c, .012, .6).astype("f4"), hm, T / n, k=.8, occ=np.clip(a[..., 0] * (1 - .25 * sh * (1 - al)), .3, 1), rough=np.clip(.90 - .22 * al, .4, 1), tile=T, note="Midden earth: black soil with ash, crushed shell and bone.", src=M2.SRC("brown_mud_dry") + OWN)
    M2.relief("HB_Muck", gaussian_filter(hm, 1.5, mode="wrap"), T)


def straw():
    """Rye straw combed one way (V), stem over stem, gold gone grey; 0.25 m. The round stems of a piece take a narrow strip of it."""
    from PIL import Image, ImageDraw
    n = 2048; rng = np.random.default_rng(17); K = 5200; im = Image.new("RGB", (n, 2 * n), (46, 36, 20)); hm = Image.new("L", (n, 2 * n), 0); D, E = ImageDraw.Draw(im), ImageDraw.Draw(hm); ys, xs = np.sort(rng.random(K)), rng.random(K)
    pal = np.array([[205, 172, 108], [188, 152, 88], [172, 148, 104], [156, 124, 72], [142, 122, 88], [212, 186, 130]]); par = [(rng.normal(0, .085), rng.uniform(380, 1300), pal[rng.integers(6)] * rng.uniform(.68, 1.08), rng.uniform(16, 32), rng.normal(0, .00005), rng.random()) for _ in range(K)]
    for y0, x0, (a, l, c, w, cv, nd) in [(y_ + o, x_, p_) for o in (-1, 0, 1) for y_, x_, p_ in zip(ys, xs, par)]:
        X, Y = x0 * n, y0 * n; m = 6
        for k in range(m):
            X2, Y2 = X + np.sin(a) * l / m, Y + np.cos(a) * l / m; a += cv * l
            for ox in (-n, 0, n):
                if -60 < X + ox < n + 60:
                    for q in range(5):
                        t = (q - 2) / 2.6; s_ = np.sqrt(1 - t * t); f = .34 + .72 * s_ + .10 * (t < 0); x_ = ox + t * w * .5
                        D.line([(X + x_, Y), (X2 + x_, Y2)], fill=tuple(int(np.clip(v * f, 0, 255)) for v in c), width=max(2, int(w / 5 + 1))); E.line([(X + x_, Y), (X2 + x_, Y2)], fill=int(60 + 150 * s_), width=max(2, int(w / 5 + 1)))
                    if k == int(nd * 8):
                        D.line([(X + ox - w * .5, Y), (X + ox + w * .5, Y)], fill=tuple(int(v * .55) for v in c), width=5)
            X, Y = X2, Y2
    q = np.roll(np.asarray(im, "f4")[n // 2: n // 2 + n], n // 2, 0) / 255; h = np.roll(np.asarray(hm, "f4")[n // 2: n // 2 + n], n // 2, 0) / 255; g = streaks(rng, n, np.pi / 2, .03, .0007); c = lin(q) * (1 + .07 * g + .05 * tnoise(rng, n, n, 5, 5))[..., None]
    save("HB_Straw", np.clip(c, .02, .7).astype("f4"), h * .0016, .25 / n, rough=np.clip(.62 + .05 * g, .4, .9), occ=np.clip(.35 + .8 * h, .3, 1), tile=.25, note="Straw combed along V.", src=OWN)


def chart():
    """The skin of the stick chart with its drawing, 2.8 x 1.9 m: photographed leather (RawHide) with the marks of the beast in it, isles drawn in soot by a hand that knew their shores."""
    import zlib

    from PIL import Image, ImageDraw
    from scipy.ndimage import distance_transform_edt as edt

    import pieces_harbour as PH
    W_, H_, S, z0 = 2.8, 1.9, 6.3e-5, .55; w, h = 4096, 2048; NZ = PH.NZ; rng = np.random.default_rng(12)
    y, z = np.meshgrid((np.arange(w) + .5) / w * W_ - W_ / 2, (1 - (np.arange(h) + .5) / h) * H_ + z0)
    lo = lambda f, o, s=0: np.asarray(Image.fromarray(NZ(np.stack([y[::4, ::4] * f, z[::4, ::4] * f, 0 * y[::4, ::4] + s], -1), 1.0, o).astype("f4")).resize((w, h), Image.BICUBIC))  # noqa: E731
    b, bn = lin(img(f"{MD}/RawHide/T_RawHide_BaseColor.jpg")), img(f"{MD}/RawHide/T_RawHide_Normal.jpg"); m = b.shape[0]; b = b / np.stack([gaussian_filter(b[..., i], m / 9, mode="wrap") for i in range(3)], -1) * b.mean((0, 1))        # the photograph's own cloud pattern would repeat
    a0 = smooth(lo(1.6, 2, 4), -.10, .10)[..., None]
    pick = lambda A: A[((-(z / .5) % 1) * (m - 1)).astype(int), ((y / .5) % 1 * (m - 1)).astype(int)] * a0 + A[((-((y + .21) / .47) % 1) * (m - 1)).astype(int), (((z + .13) / .47) % 1 * (m - 1)).astype(int)] * (1 - a0)  # noqa: E731
    c, nor = pick(b), pick(bn); rm = np.minimum(np.minimum(y + W_ / 2, W_ / 2 - y), np.minimum(z - z0, z0 + H_ - z))
    # the beast: a paler thick back along the middle, thin yellow flanks, veins, healed scratches, two warble holes
    zz0 = z - z0 - H_ / 2 - .04 * lo(.8, 1, 9); back = np.exp(-(zz0 / .16) ** 2); c = c * (1 + .13 * back + .10 * lo(1.1, 3, 14))[..., None] * (1 - smooth(np.abs(zz0), .45, .95)[..., None] * np.array([.10, .17, .30]))
    im = Image.new("L", (w, h), 0); D = ImageDraw.Draw(im)
    for i in range(26):
        X, Y, a, r = rng.uniform(.05, .95) * w, h * rng.uniform(.44, .56), rng.choice([-1, 1]) * np.pi / 2 + rng.normal(0, .5), rng.uniform(3, 7); st_ = [(X, Y, a, r)]
        while st_:
            X, Y, a, r = st_.pop()
            for _ in range(60):
                a += rng.normal(0, .13); X2, Y2 = X + np.cos(a) * 14, Y + np.sin(a) * 14; D.line([(X, Y), (X2, Y2)], fill=170, width=max(1, int(r))); X, Y = X2, Y2; r *= .982
                if r > 1.6 and rng.random() < .045:
                    st_.append((X, Y, a + rng.choice([-1, 1]) * rng.uniform(.4, .8), r * .7))
                if r < 1 or not (0 < X < w and 0 < Y < h):
                    break
    vein = gaussian_filter(np.asarray(im, "f4") / 255, 3.0); c = c * (1 - np.clip(vein, 0, 1)[..., None] * np.array([.13, .20, .24]) * smooth(lo(1.3, 2, 33), -.5, .4)[..., None])
    im = Image.new("L", (w, h), 0); D = ImageDraw.Draw(im)
    for _ in range(34):
        X, Y, a, l = rng.random() * w, rng.random() * h, rng.normal(.5, .6), rng.uniform(40, 330); D.line([(X, Y), (X + np.cos(a) * l * .5, Y + np.sin(a) * l * .5 + rng.normal(0, 7)), (X + np.cos(a) * l, Y + np.sin(a) * l)], fill=int(rng.uniform(60, 220)), width=int(rng.choice([2, 3, 4])))
    scr = gaussian_filter(np.asarray(im, "f4") / 255, 1.3); c = c * (1 + .32 * scr[..., None]); hole = np.zeros((h, w), "f4"); rim = hole.copy()
    for hy, hz, hr in ((-.62, 1.92, .0065), (-.575, 1.885, .004), (.98, 1.78, .0085), (.30, .80, .005)):
        d = np.hypot(y - hy, (z - hz) * 1.25) * (1 + .12 * lo(30, 1, 7)); hole = np.maximum(hole, smooth(d, hr, hr * .8)); rim = np.maximum(rim, np.exp(-((d - hr * 1.5) / (hr * .7)) ** 2))
    # ink
    fi = tnoise(rng, h, w, 900, 460); grain = (b @ np.array([.3, .5, .2], "f4")); grain = pick(((grain - grain.mean()) / grain.std())[..., None])[..., 0]; mott = tnoise(rng, h, w, 80, 54, 1.0); ink = np.zeros((h, w), "f4"); land = np.full((h, w), 9., "f4"); px = W_ / w
    load = 1 + .30 * lo(6, 2, 17)

    def line(d, wd, o=1.0, sl=np.s_[:, :]):
        e = wd * load[sl]; ink[sl] = np.maximum(ink[sl], o * smooth(d + .00055 * fi[sl], e * 1.12, e * .70))
    Zz = lambda Y_: z0 + H_ * .5 - (Y_ - 4600.0) * S  # noqa: E731
    for nm, (cx, cy, r) in PH.ISLES.items():
        rg = np.random.default_rng(zlib.crc32(nm.encode())); R_ = r * S * 1.02; i0, i1 = [int(np.clip((1 - (Zz(cy) + s_ * R_ * 2.3 - z0) / H_) * h, 0, h)) for s_ in (1, -1)]; j0, j1 = [int(np.clip((cx * S + s_ * R_ * 2.3 + W_ / 2) / W_ * w, 0, w)) for s_ in (-1, 1)]; sl = np.s_[i0:i1, j0:j1]
        dy, dz = y[sl] - cx * S, z[sl] - Zz(cy); th = rg.uniform(0, np.pi); el = rg.uniform(1.0, 1.65); u, v = (dy * np.cos(th) + dz * np.sin(th)) / R_ / np.sqrt(el), (-dy * np.sin(th) + dz * np.cos(th)) / R_ * np.sqrt(el); k = rg.random() * 90
        q = np.stack([u, v, 0 * u + k], -1); u2, v2 = u + .34 * NZ(q * 1.1, 1.0, 2) + .10 * NZ(q * 3.4 + 7, 1.0, 2), v + .34 * NZ(q * 1.1 + 31, 1.0, 2) + .10 * NZ(q * 3.4 + 51, 1.0, 2); f = np.hypot(u2, v2)
        for _ in range(int(rg.integers(1, 4 + int(r > 1100)))):                                              # sounds and voes cut into it from the sea
            a = rg.uniform(0, 6.28); t = u * np.cos(a) + v * np.sin(a); s = -u * np.sin(a) + v * np.cos(a) + .12 * np.sin(t * 5 + k) - rg.uniform(-.35, .35); f = f + 1.2 * np.exp(-(s / rg.uniform(.05, .11)) ** 2) * smooth(t, rg.uniform(.15, .45), 1.0)
        isl = f < .98 + .035 * NZ(q * 9, 1.0, 2)
        for _ in range(int(rg.integers(1, 5))):                                                            # skerries off the points
            a, o, s_ = rg.uniform(0, 6.28), rg.uniform(1.18, 1.5), rg.uniform(.05, .13); isl |= np.hypot((u - np.cos(a) * o) / rg.uniform(.8, 1.7), v - np.sin(a) * o) * (1 + .3 * NZ(q * 6, 1.0, 1)) < s_
        din, dout = edt(isl) * px, edt(~isl) * px; line(np.where(isl, din, dout), .0024, 1.0, sl); land[sl] = np.minimum(land[sl], np.where(isl, 0, dout))
        ang = np.arctan2(*np.gradient(gaussian_filter(np.where(isl, din, -dout), 3))); shadow = np.cos(ang - 2.4) > -.15                                # strokes stand on the shore, on the lee side
        ph = (y[sl] * np.sin(ang) - 0 + z[sl] * np.cos(ang)); t = np.abs((ph / .0105) % 1 - .5) * .0105; lm = .0075 + .006 * np.sin(np.floor(ph / .0105) * 2.4); line(np.where(isl & (din < lm) & (din > .0012) & shadow, .00525 - t, 9), .0009, .75, sl)
        for i in range(1 + int(r > 850) + int(r > 1250) + int(r > 1450)):                                   # fells: a steep stroke, a long one, a few hatches down the lee
            px_, pz_ = rg.uniform(-.42, .42) * R_, rg.uniform(-.35, .35) * R_; s_ = R_ * rg.uniform(.20, .36); X_, Z_ = dy - px_, dz - pz_; top = s_ * .60 - np.where(X_ < 0, 1.15, .72) * np.abs(X_) + .07 * s_ * NZ(np.stack([X_ / s_ * 4, 0 * X_ + k + i, 0 * X_], -1), 1.0, 2)
            on = (X_ > -s_ * .85) & (X_ < s_ * 1.25) & (Z_ > -s_ * .5) & isl; line(np.where(on, np.abs(Z_ - top) * .75, 9), .0017, .9, sl)
            hb = np.abs(((X_ + Z_ * .35) / .0075) % 1 - .5) * .0075; line(np.where(on & (X_ > .04 * s_) & (Z_ < top - .001) & (Z_ > top - s_ * .34), .00375 - hb, 9), .0008, .65, sl)
    I = PH.ISLES
    for a_, b_ in (("vardey", "lundr"), ("lundr", "hagey"), ("lundr", "mavastakkr"), ("mavastakkr", "varpa"), ("hagey", "saetrey"), ("saetrey", "lyngey"), ("varpa", "ketill"), ("vardey", "skarfasker"), ("skarfasker", "kaupangr")):
        A, B_ = np.array([I[a_][0] * S, Zz(I[a_][1])]), np.array([I[b_][0] * S, Zz(I[b_][1])]); D_ = B_ - A; L_ = np.hypot(*D_); nn = np.array([-D_[1], D_[0]]) / L_; t = ((y - A[0]) * D_[0] + (z - A[1]) * D_[1]) / L_ ** 2; s = (y - A[0]) * nn[0] + (z - A[1]) * nn[1] - .05 * L_ * np.sin(np.pi * np.clip(t, 0, 1)) * np.sin(L_ * 40) - .004 * lo(5, 1, 71)
        i = np.floor(t * L_ / .021); g = np.abs(t * L_ / .021 - i - .5) * .021; ln = .0052 + .0022 * np.sin(i * 4.1); line(np.where((g < ln) & (t > 0) & (t < 1) & (land > .012), np.abs(s), 9), .0014, .85)
    j1 = .0035 * lo(2.4, 2, 81); line(np.where(land > .012, np.abs(rm + j1 - .046), 9), .0014, .85); line(np.where(land > .012, np.abs(rm + j1 - .053), 9), .0007, .6)
    wear = np.clip(.88 + .14 * mott + .22 * lo(3, 3, 30), .25, 1) * np.clip(1.0 - .16 * np.clip(grain, -2, 2.5), .35, 1); smear = gaussian_filter(ink, (3, 16)) * smooth(lo(2.2, 2, 90), .30, .7) * .30; ink = np.clip(ink * wear + gaussian_filter(ink, 4) * .13 + smear, 0, .96)
    # hands on the edges and where the finger goes, smoke from above, a tide mark
    touch = np.clip(smooth(rm, .16, .0) * (.45 + .9 * np.clip(lo(2.6, 2, 50), 0, 1)) + .55 * np.exp(-(np.hypot(y - .15, (z - 1.35) * 1.2) / .32) ** 2) * np.clip(.5 + lo(4, 2, 55), 0, 1), 0, 1); smoke = np.clip(.35 + .9 * lo(.7, 3, 40) + .35 * (z - 1.5), 0, 1) * .20
    tm = lo(.9, 2, 77) + .10 * (z - 1.2); tide = np.exp(-((tm - .33) / .007) ** 2) * .22 + smooth(tm, .33, .40) * .07
    c = c * (1 - .42 * touch[..., None] * np.array([.75, .9, 1.0])) * (1 - smoke[..., None] * np.array([.7, .9, 1.0])) * (1 - tide)[..., None] * (1 - .22 * rim)[..., None] * (1 - .9 * hole)[..., None] * (1 + .03 * mott)[..., None] * np.array([1.0, .95, .84])
    c = c * (1 - ink[..., None]) + ink[..., None] * np.array([.032, .024, .018], "f4"); n_ = nor * 2 - 1; hh = -.0009 * vein - 0.0006 * scr - .004 * hole + .0010 * rim; gz, gy = np.gradient(hh, H_ / h, W_ / w); n_ = n_ + np.stack([-gy, gz, 0 * gy], -1); n_ /= np.linalg.norm(n_, axis=-1, keepdims=True)
    save("HB_Chart", np.clip(c, .02, .75).astype("f4"), nor=(n_ * .5 + .5).astype("f4"), rough=np.clip(.70 + .05 * mott + .10 * ink - .16 * touch, .3, .95), tile=1.0, tiles=False, note="Drawing of the isles on skin; fits stickchart_a only.", src=[dict(id="RawHide", licence="CC0, see RawHide"), dict(id="own drawing", licence="own work")])


SETS = dict(muck=muck, straw=straw, bone=bone, fell=fell, chart=chart, stockfish=stockfish, rope=rope, tarpool=tarpool)
if __name__ == "__main__":
    for k_ in sys.argv[1:] or SETS:
        SETS[k_]()

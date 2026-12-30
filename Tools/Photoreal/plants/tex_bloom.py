"""pl_bloom: 32 strips (64 px wide, v 0 at the base) for the second-round flowers, scale-leaf shoots, bracken ageing ramps, umbels and needles.
pl_cotton: masked sheets of cottongrass silk, 2 x 2 heads, drawn hair by hair. Painted here; colours set from the reference photographs."""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
import texlib as T
W, H, N = 64, 1024, 32
v = np.linspace(1, 0, H)
x = np.linspace(-1, 1, W)[None]
C = lambda *a: np.array(a, np.float32)  # noqa: E731
# stops (v, linear albedo), mottling, roughness, light through, midrib (+ pale, - dark)
S = {
 0: ([(0, (.50, .42, .36)), (.25, (.50, .24, .41)), (.7, (.50, .20, .41)), (1, (.60, .32, .52))], .10, .55, (1.05, .75, 1.0), -.10),       # ling sepal, mauve
 1: ([(0, (.42, .30, .28)), (.25, (.44, .16, .33)), (.7, (.43, .13, .32)), (1, (.52, .21, .42))], .10, .55, (1.05, .65, .95), -.10),       # deeper
 2: ([(0, (.56, .50, .44)), (.25, (.60, .37, .53)), (.7, (.62, .36, .54)), (1, (.68, .46, .62))], .08, .55, (1.05, .85, 1.0), -.10),       # pale
 3: ([(0, (.16, .19, .05)), (.22, (.30, .14, .14)), (.5, (.42, .11, .27)), (1, (.55, .20, .39))], .08, .45, (.8, .45, .6), 0),              # bud
 4: ([(0, (.20, .12, .07)), (.4, (.33, .19, .13)), (1, (.48, .33, .25))], .20, .8, (.9, .7, .5), -.15),                                    # spent bell
 5: ([(0, (.05, .015, .012)), (1, (.17, .035, .018))], .2, .6, (.1, .05, .03), 0),                                                        # throat and stamens
 9: ([(0, (.105, .178, .022)), (.22, (.122, .178, .022)), (.42, (.230, .235, .035)), (.60, (.300, .205, .050)), (.80, (.205, .110, .042)), (1, (.120, .066, .034))], .16, .62, (1.0, 1.1, .4), .10),  # bracken, green to dead along v
 10: ([(0, (.078, .142, .020)), (.22, (.096, .150, .020)), (.42, (.190, .190, .032)), (.60, (.260, .165, .045)), (.80, (.170, .085, .036)), (1, (.095, .052, .030))], .22, .66, (1.0, 1.1, .4), .08),
 12: ([(0, (.22, .30, .10)), (.4, (.44, .52, .26)), (1, (.60, .66, .46))], .10, .6, (1, 1.05, .6), 0),                                    # angelica floret
 13: ([(0, (.13, .20, .035)), (.5, (.25, .34, .065)), (1, (.36, .42, .12))], .14, .55, (.9, 1.05, .35), .18),                             # angelica green fruit
 14: ([(0, (.20, .13, .06)), (.5, (.33, .22, .11)), (1, (.42, .31, .18))], .22, .8, (.6, .5, .3), 0),                                     # ripe fruit: ribs added below
 15: ([(0, (.150, .090, .070)), (.22, (.160, .165, .070)), (.55, (.165, .225, .075)), (1, (.190, .260, .090))], .10, .42, (.15, .2, .06), 0),   # angelica stem
 16: ([(0, (.17, .11, .065)), (.5, (.27, .19, .115)), (1, (.33, .24, .15))], .20, .75, (.1, .08, .05), 0),                                # the same, dead
 17: ([(0, (.40, .20, .004)), (.22, (.58, .40, .004)), (.45, (.68, .57, .006)), (1, (.72, .63, .010))], .05, .26, (.70, .48, .010), -.05),                           # marigold sepal
 18: ([(0, (.74, .66, .70)), (.35, (.72, .44, .57)), (1, (.74, .41, .56))], .06, .6, (1.05, .85, 1.0), -.26),                              # thrift petal
 19: ([(0, (.70, .56, .62)), (.35, (.64, .29, .44)), (1, (.68, .31, .47))], .06, .6, (1.05, .75, .95), -.26),
 20: ([(0, (.60, .64, .40)), (.2, (.74, .76, .72)), (1, (.78, .78, .76))], .04, .55, (1, 1, .95), -.05),                                   # scurvygrass petal
 21: ([(0, (.16, .12, .06)), (.06, (.075, .120, .060)), (.9, (.085, .140, .070)), (1, (.20, .17, .08))], .08, .42, (.5, .75, .35), 0),     # Scots pine needle, glaucous
 22: ([(0, (.16, .12, .06)), (.06, (.090, .130, .045)), (.9, (.105, .155, .050)), (1, (.22, .17, .08))], .08, .42, (.5, .7, .3), 0),
 23: ([(0, (.14, .10, .05)), (.06, (.055, .090, .045)), (.9, (.060, .100, .050)), (1, (.17, .13, .07))], .10, .45, (.4, .6, .3), 0),
 24: ([(0, (.15, .16, .055)), (.12, (.118, .158, .046)), (.9, (.140, .182, .054)), (1, (.26, .18, .08))], .08, .42, (.4, .55, .25), 0),     # juniper: white band below
 26: ([(0, (.10, .055, .050)), (.4, (.170, .215, .085)), (1, (.230, .300, .120))], .10, .5, (.5, .6, .25), 0),                             # angelica sheath, veined below
 28: ([(0, (.15, .08, .035)), (1, (.27, .15, .060))], .18, .7, (.4, .3, .2), 0),                                                           # dead needle
 29: ([(0, (.13, .16, .05)), (.5, (.155, .200, .065)), (1, (.12, .175, .05))], .10, .5, (.25, .3, .1), 0),                                  # green stalk, plain
}
col, tr, ro, h = [np.full((H, W * N) + s, .1, np.float32) for s in ((3,), (3,), (), ())]
for i, (st, mot, r, t, mid) in S.items():
    s = np.s_[:, i * W:(i + 1) * W]
    c = np.stack([np.interp(v, [q[0] for q in st], [q[1][k] for q in st]) for k in range(3)], -1)[:, None]
    n = T.noise((H, W), (70, 16), 1100 + i, 4)[..., None]; fib = T.noise((H, W), (240, 5), 1300 + i, 2)[..., None]
    c = c * np.clip(1 + mot * .8 * n + mot * .4 * fib, .4, 1.8) * (1 + mid * np.exp(-(x / .26) ** 2))[..., None]
    hh = fib[..., 0] * .5 + n[..., 0] * .4 - mid * 1.2 * np.exp(-(x / .3) ** 2)
    if i in (0, 1, 2, 18, 19, 20):      # fine veins of a petal
        vn = np.cos(x * 15)
        c = c * (1 + .06 * vn)[..., None]; hh = hh + .35 * vn
    if i in (14, 15, 16, 26):           # ribs
        k = {14: 9, 15: 22, 16: 22, 26: 26}[i]
        rb = np.cos(x * k)
        c = c * (1 + (.30 if i == 14 else .10) * rb)[..., None]; hh = hh + 1.4 * rb
    if i in (21, 22, 23):
        c = c * (1 + .25 * np.exp(-((np.abs(x) - .45) / .13) ** 2))[..., None]
    if i == 24:
        b = np.exp(-(x / .32) ** 4)[..., None] * ((v > .10) & (v < .93))[:, None, None]
        c = c * (1 - .50 * b) + C(.24, .31, .22) * .50 * b
    if i in (9, 10):                    # veins of the segments, and blotches that run ahead of the ageing front
        c = c * (1 + .10 * np.cos(np.linspace(0, 2 * np.pi * 90, H)[:, None] + 5 * np.abs(x)))[..., None]
    col[s], ro[s], h[s] = c, r + .05 * n[..., 0], hh
    tr[s] = np.clip(c, 0, 1) ** .8 * np.array(t, np.float32)
# 6-8: a shoot of ling clothed in scale leaves, four rows, plaited; repeats along v (24 pairs); u .08 (front) .. .92 (back) as tubes() lays it
for i, (a, b, stem) in {6: ((.058, .098, .020), (.135, .200, .042), (.10, .055, .03)), 7: ((.075, .080, .022), (.170, .150, .046), (.12, .06, .03)), 8: ((.075, .120, .024), (.165, .235, .052), (.12, .09, .035))}.items():
    s = np.s_[:, i * W:(i + 1) * W]
    M = 24
    y = np.linspace(1, 0, H, endpoint=False)[:, None] * M
    u = np.linspace(0, 1, W)[None]
    best = np.zeros((H, W)); shade = np.zeros((H, W)); tipk = np.zeros((H, W))
    for off, cx in ((0, .08), (.5, .50), (0, .92)):
        for o in (0, 1):               # leaf from y0 up to y0 + 1.55, widest low, keeled
            t = (np.mod(y - off - o, 2 if False else 1) + o) / 1.55
            w = .27 * np.sqrt(np.clip(1 - t, 0, 1)) * np.minimum(1, .55 + 2.5 * t)
            d = np.abs(u - cx) / np.maximum(w, 1e-4)
            k = (d < 1) & (t < 1)
            z = (1 - d ** 2) * .4 + .3 + t * .9
            m = k & (z > best)
            best = np.where(m, z, best); shade = np.where(m, .55 + .45 * (1 - d ** 1.5) + .15 * (d < .25), shade); tipk = np.where(m, t, tipk)
    k = np.clip(tipk * 1.1, 0, 1)[..., None]
    n = T.noise((H, W), (42, 20), 1500 + i, 3)[..., None]
    c = (C(*a) * (1 - k) + C(*b) * k) * shade[..., None] * np.clip(1 + .16 * n, .5, 1.6)
    c = np.where((best > 0)[..., None], c, C(*stem) * .5)
    col[s], ro[s], h[s], tr[s] = c, .5 + 0 * best, best * 5, c ** .8 * C(.8, .95, .3)
T.save("pl_bloom", np.clip(col, .010, .80), T.normal(ndi.gaussian_filter(h, .7), 1.0), np.clip(ro, .2, .95), trans=np.clip(tr, 0, .82), q=94)

# ---- cottongrass silk: hairs from a point low in each cell, swept up and splayed; four heads from tight to blown
Q, ss = 512, 4
al = np.zeros((2 * Q, 2 * Q), np.float32); sh = np.zeros_like(al)
for cell, (spread, n, curl, ln) in enumerate(((.34, 900, .10, .80), (.55, 1000, .20, .80), (.80, 950, .30, .74), (1.15, 800, .45, .66))):
    r = np.random.default_rng(1700 + cell)
    im, im2 = Image.new("L", (Q * ss, Q * ss), 0), Image.new("L", (Q * ss, Q * ss), 0)
    d, d2 = ImageDraw.Draw(im), ImageDraw.Draw(im2)
    for j in range(n):
        lock = r.integers(0, 16)       # hairs hang together in locks
        rl = np.random.default_rng(1800 + cell * 40 + lock)
        a = rl.normal(0, spread * .55) + r.normal(0, spread * .20)
        c1 = rl.normal(0, curl) + r.normal(0, curl * .5)
        L = ln * r.uniform(.55, 1.06) * (1 - .10 * abs(a)) * rl.uniform(.85, 1.05)
        t = np.linspace(0, 1, 14)
        ang = a + c1 * t ** 1.5 + r.normal(0, .10) * np.sin(t * 5)
        px = np.cumsum(np.sin(ang)) / 14 * L; py = np.cumsum(np.cos(ang)) / 14 * L
        pts = [((.5 + X_ + r.normal(0, .0005)) * Q * ss, (.95 - Y_) * Q * ss) for X_, Y_ in zip(px, py)]
        g = int(r.uniform(120, 255))
        d.line(pts[: int(r.uniform(10, 15))], fill=255, width=int(r.choice([3, 4, 5, 6])))
        d2.line(pts, fill=g, width=5)
    f = lambda q: np.asarray(q.resize((Q, Q), Image.LANCZOS), np.float32) / 255  # noqa: E731
    s = np.s_[cell // 2 * Q:(cell // 2 + 1) * Q, cell % 2 * Q:(cell % 2 + 1) * Q]
    al[s], sh[s] = f(im), f(im2)
yy = np.tile(np.linspace(1, 0, Q), 2)[:, None]
b = T.smooth_(yy, .06, .30)[..., None]
c = (C(.52, .42, .30) * (1 - b) + C(.80, .79, .755) * b) * (.72 + .30 * np.clip(sh, 0, 1))[..., None]
T.save("pl_cotton", np.clip(c, .02, .82), T.normal(ndi.gaussian_filter(sh, .8) * 3, .8), np.full(al.shape, .8, np.float32), trans=np.clip(c * C(1.0, 1.0, .97), 0, .82), alpha=np.clip(al * 1.15, 0, 1), res="1k")

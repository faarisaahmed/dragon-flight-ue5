"""pl_pine: 2 x 2 masked cells, each a spray of Scots pine shoots from the side, drawn needle by needle: pairs, 5-7 cm at 26 cm a cell, blue-green in front, darker behind, a few dead.
The stem starts at (.5, .03) of its cell and climbs to about .8."""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
import texlib as T
Q, SS = 1024, 2
C = lambda *a: np.array(a, np.float32)  # noqa: E731
COL = [C(.104, .150, .050), C(.128, .172, .048), C(.080, .120, .042), C(.150, .186, .056)]
im_rgb, im_a, im_h = np.zeros((2 * Q, 2 * Q, 3), np.float32), np.zeros((2 * Q, 2 * Q), np.float32), np.zeros((2 * Q, 2 * Q), np.float32)
srgb8 = lambda c: tuple(int(x) for x in np.clip(np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-6) ** (1 / 2.4) - .055) * 255, 0, 255))  # noqa: E731
for cell in range(4):
    r = np.random.default_rng(300 + cell)
    N = Q * SS
    rgb, al, ht = Image.new("RGB", (N, N), srgb8(C(.055, .085, .038))), Image.new("L", (N, N), 0), Image.new("L", (N, N), 0)
    dr, da, dh = ImageDraw.Draw(rgb), ImageDraw.Draw(al), ImageDraw.Draw(ht)
    m = .26                                            # metres in a cell
    px = lambda p: (float(p[0] / m * N + N / 2), float(N - p[1] / m * N))  # noqa: E731
    sh = []                                            # (start, heading, length)
    sh.append((np.array([0, .008]), r.normal(0, .05), [.165, .150, .175, .135][cell]))
    for k in range([4, 5, 3, 5][cell]):
        t = [.30, .42, .55, .66, .76][k]
        s0, a, L = sh[0]
        sd = (-1) ** (k + cell)
        sh.append((s0 + np.array([np.sin(a), np.cos(a)]) * L * t, a + sd * r.uniform(.55, .95), L * r.uniform(.42, .62)))
    J = []
    for s0, a, L in sh:
        n = int(L * 620)
        bend = r.normal(0, .35)
        for i in range(n):
            t = 1 - (i + .5) / n * .93
            h = a + bend * t
            p = s0 + np.array([np.sin(a + bend * t / 2), np.cos(a + bend * t / 2)]) * L * t
            u = r.uniform(-1, 1)                       # round the shoot: +-1 = in the plane of the picture, 0 = towards or away from us
            z = r.choice([-1, 1]) * np.sqrt(1 - u * u)
            op = np.clip(1.0 - .55 * t ** 3 + r.normal(0, .12), .12, 1.25)
            ln = r.uniform(.045, .066) * np.hypot(np.sin(op) * u, np.cos(op))
            aa = h + np.arctan2(np.sin(op) * u, np.cos(op))
            J.append((z + .15 * t, p, aa, ln, t))
        J.append((-.02, s0, None, (a, bend, L), 0))
    J.sort(key=lambda q: q[0])
    for z, p, aa, ln, t in J:
        if aa is None:
            a, bend, L = ln
            q = [px(p + np.array([np.sin(a + bend * k / 2), np.cos(a + bend * k / 2)]) * L * k) for k in np.linspace(0, 1, 9)]
            for d_, f_ in ((dr, srgb8(C(.13, .085, .045))), (da, 255), (dh, 120)):
                d_.line(q, fill=f_, width=int(N * .012))
            continue
        c = COL[r.choice(4, p=[.4, .25, .2, .15])] * r.uniform(.78, 1.22) * (.62 + .19 * (z + 1))
        if t < .16 and r.random() < .3:
            c = C(.19, .105, .045) * r.uniform(.7, 1.1)
        for s_ in (-1, 1):                             # the pair, almost shut
            b = aa + s_ * r.uniform(.02, .075)
            cv = r.normal(0, .10)
            q = [px(p + ln * k * np.array([np.sin(b + cv * k), np.cos(b + cv * k)])) for k in (0, .5, 1)]
            dr.line(q, fill=srgb8(c), width=13); da.line(q, fill=255, width=13); dh.line(q, fill=int(130 + 60 * z), width=9)
            dr.line(q, fill=srgb8(c * 1.35), width=4)  # the light line of a needle's back
    f = lambda q: np.asarray(q.resize((Q, Q), Image.LANCZOS), np.float32) / 255  # noqa: E731
    s = np.s_[cell // 2 * Q:(cell // 2 + 1) * Q, cell % 2 * Q:(cell % 2 + 1) * Q]
    a_ = f(al); a_[:4], a_[:, :4], a_[:, -4:] = 0, 0, 0
    c = f(rgb); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    j = ndi.distance_transform_edt(a_ < .5, return_distances=False, return_indices=True)
    im_rgb[s], im_a[s], im_h[s] = np.where((a_ >= .5)[..., None], c, .5 * c[j[0], j[1]] + .5 * C(.058, .092, .042)), a_, f(ht)
T.save("pl_pine", np.clip(im_rgb, .01, .6), T.normal(ndi.gaussian_filter(im_h, 1.0) * 8, 1.0), np.full(im_a.shape, .50, np.float32), trans=np.clip(im_rgb * C(1.0, 1.25, .6) * 1.5, 0, .6), alpha=np.clip(im_a * 1.25, 0, 1))

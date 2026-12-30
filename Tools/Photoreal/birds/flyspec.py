"""The flying birds of round two in numbers: outlines (cm, bill to +X, traced from the photographs), which photograph paints which part, eyes, tail, feet."""
import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator

import birds as G
import species as Z
from polar import CM, TAU, fbm, smooth
from wingspec import desheen, lum, tone  # noqa: F401


def bank(sp):
    def f():
        m = G.Maker(np.random.default_rng(Z.ALL[sp]["seed"]))
        Z.ALL[sp]["bank"](m)
        return m.K
    return f


def ang(B):
    """Degrees from the middle of the back."""
    return np.abs(np.degrees(B.T))


def rag(B, cell=26, seed=1, k=1.0):
    return fbm(B.T.shape, cell * B.W / 2048, seed) * k


# ------------------------------------------------------------------------------------------------------------------ white-tailed eagle

def photo_(n, clean=False):
    import fly2
    return fly2.photo(n, clean)


EAGLE_HEAD = [(44.5, (440, 262), (440, 288)), (43.9, (466, 166), (466, 224)), (43, (505, 110), (505, 240)), (41, (593, 87), (593, 275)), (39, (680, 103), (680, 297)), (37.5, (745, 126), (740, 322)), (36, (812, 124), (742, 372)),
              (34.5, (880, 126), (756, 430)), (32.5, (965, 142), (760, 500)), (30, (1080, 185), (752, 580)), (27.5, (1175, 255), (725, 650)), (25, (1240, 350), (690, 720)), (22, (1290, 460), (660, 830)), (19, (1340, 570), (640, 930)), (16, (1385, 650), (640, 1010))]


def whole_bill(rgb, horn):
    """The white filler in the old puffin's bill cut goes dark, as the cut is in life."""
    k = cv2.dilate(((rgb.min(-1) > 0.40) & (horn > 0.5)).astype(np.uint8), np.ones((11, 11), np.uint8)).astype(np.float32)
    k = cv2.GaussianBlur(k, (0, 0), 1.8)[..., None]
    return rgb * (1 - k) + k * np.float32([0.07, 0.10, 0.20])


def buff(rgb, d, T, horn, r):
    """The gannet's yellow: strongest on crown and nape, gone at the neck; d cm behind the bill tip."""
    L = lum(rgb)
    ref = cv2.GaussianBlur(L, (0, 0), 30)
    a = np.abs(T)
    g = smooth(9.5, 12.0, d + 0.3 * r) * smooth(25.0, 14.5, d + 1.0 * r) * (0.30 + 0.70 * smooth(2.1, 0.7, a + 0.05 * r))
    k = (smooth(9.8, 12.0, d) * smooth(26, 22, d) * (1 - horn) * smooth(0.50, 0.66, ref))[..., None]
    c = np.float32([0.865, 0.880, 0.885]) * (1 - g[..., None]) + np.float32([0.52, 0.735, 0.875]) * g[..., None]
    return rgb * (1 - k) + k * np.clip(c * np.clip(L / np.maximum(ref, 0.1), 0.8, 1.06)[..., None], 0, 0.9)


def darker(k):
    return lambda c: c * np.float32(k)


def eagle_paint(B, photo):
    X, T, r = B.x[None], ang(B), rag(B)
    side = tone(photo("wte_side"), [(0, .07, .055, .04), (.15, .24, .185, .135), (.3, .42, .335, .245), (.45, .56, .47, .35), (.6, .66, .58, .44), (1, .8, .74, .6)], 160, 0.9)
    st = [(44.5, (440, 262), (440, 288)), (43.9, (466, 166), (466, 224)), (43, (505, 110), (505, 240)), (41, (593, 87), (593, 275)), (39, (680, 103), (680, 297)), (37.5, (745, 126), (740, 322)), (36, (812, 124), (742, 372)),
          (34.5, (880, 126), (756, 430)), (32.5, (965, 142), (760, 500)), (30, (1080, 185), (752, 580)), (27.5, (1175, 255), (725, 650)), (25, (1240, 350), (690, 720)), (22, (1290, 460), (660, 830)), (19, (1340, 570), (640, 930)), (16, (1385, 650), (640, 1010))]
    a, wa = B.side(side, st)
    back = tone(photo("wte_back"), [(0, .10, .08, .06), (.12, .23, .18, .135), (.3, .38, .30, .225), (.5, .50, .41, .31), (.75, .58, .49, .38), (1, .64, .55, .43)], 60, 0.75)
    b, wb = B.plan(back, [(34, (440, 395), 20), (30, (470, 470), 20), (24, (482, 590), 21), (15, (478, 790), 22), (5, (470, 1000), 22), (-8, (500, 1240), 22), (-20, (505, 1460), 22), (-30, (505, 1500), 22)], across=(-1, 0))
    fr = tone(photo("wte_side"), [(0, .07, .055, .04), (.15, .20, .155, .115), (.3, .33, .26, .19), (.5, .42, .34, .25), (1, .55, .46, .35)], 160, 0.85)
    c, wc = B.plan(fr, [(28, (985, 520), 34), (22, (1010, 660), 36), (14, (1040, 930), 38), (7, (1045, 1200), 38)], below=True, across=(1, 0))
    d, wd = B.plan(fr, [(9, (985, 800), 36), (-2, (1010, 1210), 38)], below=True, across=(-1, 0))
    f, wf = B.plan(fr * 0.86, [(1, (1000, 780), 36), (-9, (1030, 1200), 40), (-22, (1030, 1230), 36)], below=True, across=(1, 0))
    on = lambda a, b: smooth(a, b, X + 0.5 * r)  # noqa: E731
    up, dn = smooth(78, 58, T + 7 * r), smooth(100, 124, T + 7 * r)
    L = [(a, wa * np.maximum(on(33.5, 36.0), on(15, 19)) * np.where(X > 34, 1, 1 - up * smooth(35, 31, X)) * np.where(X > 31, 1, 1 - dn * smooth(32, 27, X)) + 1e-5),
         (b, wb * up * smooth(35.5, 31.5, X + 0.5 * r)),
         (c, wc * np.maximum(dn * smooth(32, 27, X), smooth(62, 82, T + 7 * r) * smooth(20, 16, X + 0.6 * r)) * on(6.5, 9)),
         (d, wd * smooth(62, 82, T + 7 * r) * smooth(9, 6.5, X + 0.5 * r) * on(-3, -1)),
         (f, wf * smooth(62, 82, T + 7 * r) * smooth(-1, -3, X + 0.5 * r)),
         (b, 0.02 * wb * np.ones_like(T))]
    horny = smooth(36.9, 37.6, X + 0.25 * r + 0.10 * (B.P[..., 2] - 2))
    rough = 0.82 - 0.48 * horny

    def extra(B, rgb):
        # adult bill: clear straw yellow; and the white base of the tail
        k = horny[..., None]
        Lm = lum(rgb)[..., None]
        yel = np.float32([0.33, 0.68, 0.80]) * (0.30 + 1.25 * np.clip(Lm, 0, 0.8))
        rgb = rgb * (1 - 0.75 * k) + 0.75 * k * np.clip(yel, 0, 0.9)
        t = smooth(-23.5, -27.5, X + 0.9 * rag(B, 30, 5))[..., None]
        return rgb * (1 - t) + t * np.clip(np.float32([0.76, 0.80, 0.82]) * (0.75 + 0.55 * Lm), 0, 0.9)
    return L, rough.astype(np.float32), extra


def talons(at, k, r, spread, out, claw, web=None):
    """Feet laid back under the tail: tubes for tarsus and toes, curved claws."""
    from avian import tube

    def f(mb, n, skin, horn, lv):
        import wingmesh as M
        nn, m = ((9, 9), (5, 7), (3, 5))[lv]

        def put(P, rad, cell, bone, flat=1.0):
            P, rad = np.asarray(P, float) * CM, np.asarray(rad, float) * CM
            T = tube(P, rad, n=m, squash=flat)
            V = T[0] if isinstance(T, tuple) else T
            V = np.asarray(V).reshape(len(P), -1, 3)
            c = P[:, None]
            x, y, w, h = cell
            u, v = np.meshgrid(np.linspace(0.02, 0.98, V.shape[1]), np.linspace(0.02, 0.98, len(P)))
            uv = np.stack([(x + u * w) / n, 1 - (y + v * h) / n], -1)
            mb.add(V, uv, M.quads(*V.shape[:2]), 1, {bone: 1.0}, 0, M.unit(V - c + 1e-9))
        for b, s in (("foot_l", 1), ("foot_r", -1)):
            a = np.array([at[0], at[1] * s, at[2]])
            t = np.linspace(0, 1, nn)[:, None]
            put(a + (1 - t) * [k * 0.95, -0.05 * k * s, 0.30 * k], r * (1.25 - 0.30 * t[:, 0]), skin, b)
            rows = []
            for i, (dg, ln) in enumerate(spread):
                g = np.radians(dg + out) * s
                d = np.array([-np.cos(g), np.sin(g), -0.10])
                q = a + t * d * k * ln - np.array([0, 0, 1.0]) * 0.16 * k * ln * np.sin(np.pi * 0.9 * t)
                put(q, r * (0.80 - 0.25 * t[:, 0]) * (1 + 0.10 * np.cos(t[:, 0] * 6 * np.pi)), skin, b)
                rows.append(q)
                e = q[-1]
                w = np.linspace(0, 1, max(nn - 2, 3))[:, None]
                put(e + claw * k * (d * np.sin(1.5 * w) * 0.75 + np.array([0, 0, -1.0]) * (1 - np.cos(1.5 * w)) * 0.75), r * 0.50 * (1.02 - w[:, 0]), horn, b)
            if web:
                for i, j in ((1, 0), (0, 2)):
                    u = np.linspace(0, 1, 5)[None, :, None]
                    V = (rows[i][:, None] * (1 - u) + rows[j][:, None] * u) - np.array([0, 0, 0.05]) * k * np.sin(np.pi * u) * t[:, None]
                    V[:, :, :] -= (t[:, None] ** 3) * np.sin(np.pi * u) * 0.16 * k * M.unit(rows[0][-1] - rows[0][0])
                    x, y, w_, h = skin
                    a_, c_ = np.meshgrid(np.linspace(0.1, 0.9, 5), np.linspace(0.05, 0.95, len(V)))
                    uv = np.stack([(x + a_ * w_) / n, 1 - (y + c_ * h) / n], -1)
                    for sg in (1, -1):
                        N = np.broadcast_to([0, 0, float(sg)], V.shape)
                        mb.add(V * CM + N * 0.0002, uv, M.quads(*V.shape[:2]), 1, {b: 1.0}, 0, N)
    return f



def grey_world(im, w, to=(0.88, 0.875, 0.86)):
    """w: r, g, b that a white feather has in this photograph."""
    return im * (np.float32(to) / np.float32(w))[None, None, ::-1]


def sat(im, k):
    L = lum(im)[..., None]
    return np.clip(L + (im - L) * k, 0, 1)


def three(B, side, st, top, tst, low, lst, up=(80, 60), dn=(100, 122), head=(90, 91), size=1.0, seed=1, **kw):
    """Side, back and belly of a specimen on one skin. up, dn: degrees from the back's middle between which the side takes over; head: x beyond which only the side counts."""
    X, T, r = B.x[None], ang(B), rag(B, seed=seed)
    a, wa = B.side(side, st, inset=kw.get("inset", 0.03))
    b, wb = B.plan(top, tst, across=kw.get("top_left", (0, -1)), mirror=kw.get("top_mirror", False), flat=True)
    c, wc = B.plan(low, lst, below=True, across=kw.get("low_left", (0, 1)), mirror=kw.get("low_mirror", False), flat=True)
    h = smooth(head[0], head[1], X + 0.5 * size * r)
    u, d = smooth(up[0], up[1], T + 7 * r), smooth(dn[0], dn[1], T + 7 * r)
    return [(a, wa * np.maximum(h, (1 - u) * (1 - d)) + 1e-5), (b, wb * u * (1 - h)), (c, wc * d * (1 - h))]


def paint_over(rgb, k, colour, keep=1.0):
    """The photograph's light and dark in another colour. colour r, g, b in sRGB for the mean tone."""
    L = lum(rgb)
    k = np.broadcast_to(np.asarray(k, np.float32), L.shape)
    m = (L * k).sum() / max(k.sum(), 1e-3)
    c = np.float32(colour)[::-1] * np.clip(1 + keep * (L / max(m, 0.02) - 1), 0.25, 1.7)[..., None]
    return rgb * (1 - k[..., None]) + np.clip(c, 0, 0.92) * k[..., None]


# ------------------------------------------------------------------------------------------------------------------------------ puffin

PUFFIN_HEAD = [(14.45, (2405, 1396), (2402, 1403)), (14.1, (2427, 1214), (2361, 1400)), (13.3, (2392, 1116), (2268, 1386)), (12.4, (2327, 1031), (2157, 1360)), (11.7, (2261, 959), (2045, 1323)), (11.3, (2216, 913), (1992, 1299)), (10.6, (2119, 811), (1933, 1311)),
               (9.7, (1985, 726), (1842, 1331)), (8.5, (1832, 685), (1720, 1331)), (7.0, (1664, 757), (1593, 1331)), (5.5, (1547, 930), (1497, 1402))]


def black_nape(rgb, x, T, r, edge):
    """The puffin's cap runs on down the nape into the black of the back, and is as black as that. T: degrees from the back's middle; edge: x, half width in degrees."""
    e = np.array(sorted(edge), float)
    b = PchipInterpolator(e[:, 0], e[:, 1])(np.clip(x, e[0, 0], e[-1, 0]))
    k = smooth(4.5, -4.5, T - b + 4.5 * r).astype(np.float32)[..., None]
    L = lum(rgb)
    g = np.clip(L / np.maximum(cv2.GaussianBlur(L, (0, 0), 9), 0.02), 0.80, 1.22)
    n = np.random.default_rng(4).normal(size=L.shape).astype(np.float32)
    n = cv2.GaussianBlur(n, (0, 0), sigmaX=16, sigmaY=1.4) * 9
    return rgb * (1 - k) + k * np.float32([0.142, 0.133, 0.134]) * (g * (1 + 0.10 * n))[..., None]


def puffin_paint(B, photo):
    g = lambda im: np.clip(sat(grey_world(im, (0.93, 0.90, 0.83)), 0.75), 0, 0.90)  # noqa: E731
    side, top, low = (g(photo("atpu_" + k, True)) for k in ("side", "top", "low"))
    head = np.clip(sat(photo("atpu_mount"), 1.12) * 0.98, 0, 0.9)
    st = [(9.0, (1530, 1800), (1580, 1165)), (7.5, (1700, 1830), (1750, 1140)), (6, (1880, 1830), (1880, 1090)), (4, (2130, 1815), (2090, 900)), (-1, (2700, 1810), (2700, 830)), (-6, (3280, 1780), (3300, 880)), (-11, (3700, 1730), (3800, 1020))]
    tst = [(9, (1560, 1455), 118), (7.5, (1740, 1458), 118), (6, (1900, 1458), 118), (4, (2130, 1455), 118), (-1, (2700, 1440), 118), (-6, (3200, 1405), 118), (-11, (3420, 1380), 118)]
    lst = [(8.5, (1790, 1700), 118), (6, (1990, 1700), 118), (4, (2220, 1700), 118), (-1, (2900, 1700), 118), (-6, (3500, 1700), 118), (-11, (3820, 1690), 118)]
    X, r = B.x[None], rag(B, 30, 8)
    h = smooth(4.9, 5.9, X + 0.25 * r)
    L = [(a, w * (1 - h)) for a, w in three(B, side, st, top, tst, low, lst, up=(74, 58), dn=(96, 118), head=(90, 91), size=0.25)]
    a, wa = B.side(head, PUFFIN_HEAD, inset=0.02)
    L.append((a, wa * h))
    horn = smooth(11.15, 11.4, X - 0.10 * np.abs(B.P[..., 2] - 0.6))

    def extra(B, rgb):
        K = cv2.GaussianBlur(lum(rgb), (0, 0), 6)
        dk = smooth(0.42, 0.26, K) * smooth(10.9, 10.3, X)
        rgb = paint_over(rgb, dk, (0.165, 0.156, 0.157), 0.9)
        rgb = whole_bill(rgb, np.broadcast_to(smooth(12.0, 12.2, X), horn.shape))
        on = (smooth(11.12, 10.9, X) * smooth(4.0, 5.0, X))[..., None]
        rgb = rgb * (1 - on) + on * black_nape(rgb, X, ang(B), rag(B, 22, 9), [(11.2, 27), (10, 32), (9, 41), (8.2, 55), (7.5, 72), (6.8, 86), (6.1, 116), (5, 138)])
        pale = (smooth(0.45, 0.6, K) * (1 - horn))[..., None]
        return rgb * (1 - pale) + pale * sat(rgb, 0.45) * np.float32([1.02, 1.0, 0.985])
    return L, (0.80 - 0.42 * horn).astype(np.float32), extra


# ------------------------------------------------------------------------------------------------------------------------------ gannet

def gannet_paint(B, photo):
    g = lambda im, w: np.clip(grey_world(im, w), 0, 0.90)  # noqa: E731
    side, top, low = g(photo("noga_side", True), (0.90, 0.88, 0.79)), g(photo("noga_top", True), (0.90, 0.87, 0.77)), g(photo("noga_low", True), (0.90, 0.88, 0.78))
    st = [(45.3, (20, 557), (20, 550)), (44.6, (55, 610), (70, 549)), (43, (142, 655), (142, 548)), (41.3, (237, 690), (237, 551)), (38.5, (395, 728), (395, 551)), (36.8, (490, 752), (500, 552)), (35.5, (560, 806), (551, 541)), (34, (640, 852), (617, 512)),
          (32, (748, 862), (748, 480)), (27.5, (990, 868), (1000, 473)), (25, (1140, 838), (1196, 450)), (21.5, (1330, 842), (1400, 373)), (15, (1700, 875), (1700, 315)), (5, (2260, 878), (2260, 240)), (-5, (2800, 878), (2800, 230)), (-20, (3450, 868), (3400, 350)), (-33, (3590, 850), (3520, 400))]
    tst = [(37, (560, 722), 56), (30, (940, 690), 56), (20, (1470, 690), 56), (5, (2290, 700), 56), (-10, (3080, 700), 56), (-20, (3480, 690), 56), (-33, (3640, 690), 56)]
    lst = [(37, (560, 765), 56), (30, (940, 750), 56), (20, (1480, 745), 56), (5, (2300, 750), 56), (-10, (3000, 750), 56), (-20, (3380, 750), 56), (-33, (3540, 750), 56)]
    L = three(B, side, st, top, tst, low, lst, up=(74, 56), dn=(98, 116), head=(33.0, 35.0), size=1.0, top_mirror=True)
    X = B.x[None]
    horn = smooth(35.9, 36.4, X + 0.55 * (np.abs(B.T) - 1.6))

    def extra(B, rgb):
        far = smooth(1.4, 2.2, np.hypot(X - 35.3, B.P[..., 2] - 1.6))[..., None] * (1 - horn[..., None]) * smooth(35.2, 34.6, X)[..., None]
        rgb = rgb * (1 - far) + far * np.maximum(rgb, 0.965 * cv2.GaussianBlur(np.maximum(rgb, cv2.GaussianBlur(rgb, (0, 0), 25)), (0, 0), 12))
        rgb = buff(rgb, 45.3 - X, B.T, horn, rag(B, 40, 11))
        body = (1 - horn) * smooth(24.0, 21.0, X + 0.8 * rag(B, 60, 4))
        L_ = lum(rgb)[..., None]
        w = np.clip(L_ / 0.80, 0, 1.12) * np.float32([0.845, 0.865, 0.875])
        rgb = rgb * (1 - body[..., None]) + w * body[..., None]
        k = horn * smooth(0.18, 0.40, L_[..., 0])
        return rgb * (1 - 0.6 * k[..., None]) + 0.6 * k[..., None] * np.clip(L_ * np.float32([1.06, 1.02, 0.95]) * 1.05, 0, 0.9)
    return L, (0.80 - 0.40 * horn).astype(np.float32), extra


# --------------------------------------------------------------------------------------------------------------------------- kittiwake

KITTI_HEAD = [(18.65, (2920, 736), (2918, 743)), (18.1, (2886, 672), (2886, 729)), (16.8, (2821, 621), (2810, 696)), (15.4, (2763, 599), (2752, 691)), (14.8, (2736, 552), (2694, 701)), (14.0, (2682, 448), (2638, 740)), (12.8, (2575, 371), (2546, 775)),
              (11.2, (2455, 347), (2426, 806)), (9.4, (2304, 419), (2294, 835)), (7.6, (2205, 587), (2179, 862))]


def kittiwake_paint(B, photo):
    g = lambda im, w: np.clip(grey_world(im, w), 0, 0.90)  # noqa: E731
    side, top, low = g(photo("kitti_side"), (0.80, 0.83, 0.82)), g(photo("kitti_top"), (0.80, 0.83, 0.84)), g(photo("kitti_low"), (0.80, 0.83, 0.83))
    st = [(18.65, (46, 659), (46, 663)), (17.8, (80, 618), (92, 648)), (16.5, (135, 596), (140, 640)), (15.2, (190, 580), (193, 628)), (14.8, (206, 546), (208, 632)), (14, (235, 507), (240, 643)), (12.8, (270, 486), (290, 657)), (11.2, (340, 480), (350, 672)), (9.4, (420, 476), (430, 692)),
          (7, (530, 468), (530, 737)), (4, (660, 463), (660, 812)), (0, (820, 458), (820, 834)), (-4, (950, 458), (960, 811)), (-8, (1070, 472), (1070, 772)), (-12, (1150, 500), (1150, 725)), (-15, (1180, 520), (1180, 705))]
    tst = [(14.8, (205, 640), 43), (12, (310, 645), 43), (7, (530, 650), 43), (3.4, (680, 652), 43), (0, (820, 655), 43), (-6, (1000, 655), 43), (-15, (1160, 650), 43)]
    lst = [(14.8, (205, 645), 43), (7, (530, 645), 43), (0, (820, 645), 43), (-8, (1080, 645), 43), (-15, (1150, 645), 43)]
    head = grey_world(photo("kitti_mount"), (0.93, 0.92, 0.86))
    h = smooth(8.2, 9.6, B.x[None] + 0.35 * rag(B, 30, 8))
    L = [(a, w * (1 - h)) for a, w in three(B, side, st, top, tst, low, lst, up=(76, 58), dn=(98, 118), head=(90, 91), size=0.35)]
    a, wa = B.side(np.clip(head, 0, 0.9), KITTI_HEAD, inset=0.02)
    L.append((a, wa * h))
    X = B.x[None]
    horn = smooth(14.75, 15.05, X)

    def extra(B, rgb):
        # breeding dress: the winter smudge on the nape goes white, the detail stays
        r = rag(B, 40, 3)
        k = smooth(6.0, 7.2, X + 0.5 * r) * smooth(10.0, 9.0, X)
        near = np.hypot(X - 13.75, (B.P[..., 2] - 2.35)) < 0
        k = k * (1 - cv2.GaussianBlur(near.astype(np.float32), (0, 0), 6))
        rgb = rgb * (1 - k[..., None]) + tone(np.clip(rgb, 0, 1), [(0, .80, .805, .81), (.4, .85, .855, .86), (1, .885, .885, .88)], 22, 0.15) * k[..., None]
        m = smooth(0.80, 0.66, cv2.GaussianBlur(lum(rgb), (0, 0), 14)) * smooth(7.0, 5.0, X + 0.5 * r) * smooth(95, 80, ang(B) + 5 * r)
        rgb = paint_over(rgb, m.astype(np.float32), (0.615, 0.645, 0.685), 0.9)
        tail = smooth(-7.0, -9.5, X + 0.8 * r)[..., None]                       # rump and tail base white
        rgb = rgb * (1 - tail) + tail * np.clip(lum(rgb)[..., None] / 0.75, 0.97, 1.04) * np.float32([0.85, 0.86, 0.86])
        return paint_over(rgb, horn, (0.76, 0.67, 0.27), 0.8)
    return L, (0.80 - 0.42 * horn).astype(np.float32), extra


# ------------------------------------------------------------------------------------------------------------------------------- raven

def raven_paint(B, photo):
    st_ = [(0, .085, .083, .087), (.08, .148, .143, .152), (.2, .190, .182, .194), (.4, .235, .225, .24), (1, .31, .30, .32)]
    f = lambda im, s: tone(np.minimum(im, 1.7 * cv2.GaussianBlur(im, (0, 0), 30) + 0.03), st_, s, 0.30)  # noqa: E731
    side, top, low = f(photo("raven_mount", True), 60), f(photo("raven_top", True), 60), f(photo("raven_low", True), 60)
    st = [(30.5, (848, 594), (848, 602)), (29.8, (866, 520), (890, 600)), (28.4, (925, 443), (945, 594)), (26.5, (1010, 408), (1010, 590)), (24.5, (1110, 390), (1095, 588)), (23.3, (1190, 372), (1125, 640)), (22.2, (1240, 316), (1125, 700)), (20.5, (1350, 238), (1125, 760)),
          (18, (1520, 218), (1135, 830)), (15.5, (1650, 308), (1150, 900)), (13, (1755, 456), (1172, 980)), (10, (1865, 590), (1215, 1080))]
    tst = [(17, (1150, 1140), 72), (14, (1350, 1140), 72), (9, (1600, 1110), 72), (0, (2250, 1110), 72), (-10, (2950, 1140), 72), (-18, (3500, 1150), 72), (-24, (3650, 1150), 72)]
    lst = [(18, (950, 990), 75), (12, (1350, 1000), 75), (5, (1750, 985), 75), (-5, (2450, 985), 75), (-14, (3000, 985), 75), (-24, (3100, 985), 75)]
    L = three(B, side, st, top, tst, low, lst, up=(104, 82), dn=(82, 104), head=(11.5, 15.0), size=0.8, inset=0.05)
    horn = smooth(24.6, 25.4, B.x[None] + 0.25 * rag(B))

    def extra(B, rgb):
        """Beside the neck and at the shoulder no photograph sees the skin square on: feathers from the back and the breast stand in."""
        X, T, r = np.repeat(B.x[None], B.H, 0), ang(B), rag(B, 60, 12)
        s = np.sign(B.T)

        def take(dx, dt):
            u = np.interp(B.x + dx, B.x[::-1] if B.x[0] > B.x[-1] else B.x, np.arange(B.W)[::-1] if B.x[0] > B.x[-1] else np.arange(B.W)).astype(np.float32)
            v = ((np.radians((T + dt)) * s + np.pi) / TAU * B.H - 0.5).astype(np.float32)
            return cv2.remap(rgb, np.repeat(u[None], B.H, 0), v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        flat = lambda a: a * np.float32([0.151, 0.141, 0.145]) / np.maximum(cv2.GaussianBlur(a, (0, 0), 28), 0.02)  # noqa: E731
        a, b = flat(take(-9.0, -48)), flat(take(-13.0, -40))
        m = smooth(-9, 9, T - 92 + 14 * r)[..., None]
        new = np.clip(a * (1 - m) + b * m, 0, 0.45)
        k = smooth(50, 64, T + 7 * r) * smooth(128, 114, T + 7 * r) * smooth(2.0, 4.5, X + 1.2 * r) * smooth(17.5, 14.5, X + 1.2 * r)
        rgb = rgb * (1 - k[..., None]) + new * k[..., None]
        # crown: seen by no camera, drawn into rings by the side view
        k = smooth(58, 40, T + 5 * r) * smooth(13.5, 15.0, X + 0.5 * r) * smooth(24.0, 22.6, X)
        n = cv2.GaussianBlur(np.random.default_rng(6).normal(size=T.shape).astype(np.float32), (0, 0), sigmaX=11, sigmaY=1.6) * 8
        lo = cv2.GaussianBlur(rgb, (0, 0), 30)
        rgb = rgb * (1 - k[..., None]) + k[..., None] * lo * (1 + 0.16 * n)[..., None]
        big = cv2.GaussianBlur(rgb, (0, 0), 14)                                    # pale scuffs of the old skin
        L_, f_ = lum(rgb), 1 - horn
        cap = np.minimum(1, (1.5 * lum(big) + 0.02) / np.maximum(L_, 0.01))
        return rgb * (1 - f_[..., None] * (1 - cap[..., None]))
    return L, (0.84 - 0.42 * horn).astype(np.float32), extra


# ------------------------------------------------------------------------------------------------------------------ white gyrfalcon

def gyr_paint(B, photo):
    side = np.clip(sat(grey_world(photo("gyr_side"), (0.93, 0.94, 0.95)), 0.8), 0, 0.90)
    top, low = (np.clip(sat(grey_world(photo(k), (0.84, 0.77, 0.68)), 0.45), 0, 0.90) for k in ("gyr_top", "gyr_low"))
    st = [(24.8, (277, 1230), (300, 1392)), (24.5, (302, 1100), (335, 1385)), (24.0, (420, 945), (420, 1322)), (23.6, (520, 880), (560, 1315)), (23.3, (565, 765), (640, 1370)), (22.9, (645, 580), (695, 1450)), (22.4, (800, 476), (755, 1530)), (21.9, (930, 430), (800, 1590)),
          (21.2, (1130, 400), (845, 1660)), (20.2, (1400, 392), (895, 1740)), (19.0, (1620, 446), (915, 1830)), (17.6, (1790, 570), (910, 1950)), (16.0, (1880, 700), (905, 2080))]
    tst = [(19, (1000, 1760), 88), (15, (1300, 1790), 88), (8, (1900, 1810), 88), (0, (2600, 1820), 88), (-8, (3150, 1830), 88), (-14, (3400, 1830), 88), (-19, (3500, 1830), 88)]
    lst = [(18, (850, 1960), 88), (12, (1300, 1860), 88), (5, (1900, 1800), 88), (-3, (2600, 1820), 88), (-10, (3100, 1850), 88), (-19, (3350, 1870), 88)]
    L = three(B, side, st, top, tst, low, lst, up=(98, 78), dn=(84, 106), head=(17.8, 20.0), size=0.6)
    X = B.x[None]
    horn = smooth(23.15, 23.4, X + 0.12 * (B.P[..., 2] - 2))

    def extra(B, rgb):
        # the photographed bird's cheek lies in shadow: lift the broad tone towards the white morph, keep streaks and moustache
        k = smooth(15.5, 18.0, X) * (1 - horn)
        near = cv2.GaussianBlur((np.hypot(X - 20.2, (B.P[..., 2] - 2.84)) < 0.95).astype(np.float32), (0, 0), 10)
        k = k * (1 - near)
        lift = tone(rgb, [(0, .34, .33, .32), (.2, .50, .49, .475), (.4, .69, .68, .665), (.6, .82, .81, .795), (1, .88, .875, .86)], 36, 0.6)
        rgb = rgb * (1 - 0.85 * k[..., None]) + 0.85 * k[..., None] * lift
        # cere: yellowish grey-blue
        wound = ((rgb[..., 2] - rgb[..., 0] > 0.10) & (lum(rgb) < 0.5) & (X < 19.6) & (X > 13)).astype(np.uint8)      # skin showing at the old specimen's ear
        wound = cv2.GaussianBlur(cv2.dilate(wound, np.ones((21, 21), np.uint8)).astype(np.float32), (0, 0), 5)[..., None]
        rgb = rgb * (1 - wound) + wound * cv2.GaussianBlur(np.maximum(rgb, 0.80), (0, 0), 8)
        c = horn * smooth(23.95, 23.75, X)
        rgb = paint_over(rgb, c, (0.60, 0.58, 0.40), 0.8)
        # the side of the neck, seen by no camera: the breast's own marks, laid on finer
        a = np.abs(B.T)
        ms = smooth(1.05, 1.30, a + 0.12 * rag(B, 40, 6)) * smooth(2.05, 1.75, a + 0.12 * rag(B, 40, 6)) * smooth(18.3, 16.8, X) * smooth(3.0, 5.0, X)
        sh_ = int(0.80 / (2 * np.pi) * B.H)
        up_ = np.where((B.T < 0)[..., None], np.roll(rgb, sh_, 0), np.roll(rgb, -sh_, 0))
        ratio = np.clip(up_ / np.maximum(cv2.GaussianBlur(up_, (0, 0), 45) * 1.08, 0.1), 0.25, 1.05)
        return rgb * (1 - ms[..., None]) + ms[..., None] * np.clip(np.maximum(rgb, 0.80) * ratio, 0, 0.9)
    return L, (0.80 - 0.45 * horn).astype(np.float32), extra


def white_vane(c):
    """A white tail feather: even off-white, a faint shaft, nothing of the scan's ink and stains."""
    L = lum(c[..., ::-1])
    d = np.clip(L - cv2.GaussianBlur(L, (0, 0), 5), -0.04, 0.03)
    return np.float32([0.865, 0.862, 0.845])[None, None] * (1 + 1.3 * d)[..., None]


def feathered(x0, x1, dark=0.45):
    """Where the drawn body feathers show: behind the face, on the pale parts."""
    def f(B, rgb):
        return smooth(x1, x0, B.x[None] + 0 * B.T) * smooth(dark - 0.1, dark + 0.1, cv2.GaussianBlur(lum(rgb), (0, 0), 6))
    return f


def gyr_bank():
    m = G.Maker(np.random.default_rng(11))

    def bleach(c, v, x, k):
        L = lum(c[..., ::-1])[..., None]
        bar = smooth(0.0, 0.05, cv2.GaussianBlur(L[..., 0], (0, 0), 9) - L[..., 0])[..., None]
        return np.float32([0.88, 0.87, 0.85]) * (1 - bar) + np.float32([0.34, 0.30, 0.27]) * bar
    m.wing("GYRF_primary_ad_gray", "GYRF_secondary_ad_gray", "GYRF_tail_ad_gray", rt=bleach)
    return m.K


T6 = [f"r{i}" for i in range(1, 7)]

GYR_X = dict(tail_02=-0.205, tail_01=-0.10, chest=0.0, neck=0.105, head=0.158, w=0.02)       # as in gyr.py: the falcon's bones stay
GYR_J = dict(root=(0.03, 0.085), elbow=0.165, wrist=0.29, prim=0.465, w=0.022)

BIRDS = dict(
    sea_eagle=dict(
        mats=["sea_eagle_plumage", "sea_eagle_head"], tail_grade=white_vane, bank=bank("sea_eagle"), cells={f"r{i}": 640 for i in range(1, 7)}, rings=170, around=64,
        X=Z.EAGLE["fly"]["X"], J=Z.EAGLE["fly"]["J"], paint=eagle_paint, size=2048,
        dens=[(-34, 0.7), (10, 0.8), (22, 1.0), (30, 1.7), (44.5, 2.2)],
        profile=[(44.62, 1.05, 0.10, 0.12), (44.3, 2.35, 0.25, 0.34), (43.9, 3.10, 1.05, 0.50), (43, 4.25, 1.30, 0.80), (41, 5.05, 0.85, 1.15), (39, 4.95, 0.35, 1.45), (37.5, 5.05, -0.05, 1.90), (36.2, 5.75, -0.55, 2.75), (34.5, 6.45, -1.15, 3.45), (32.5, 6.95, -1.85, 3.95),
                 (29.5, 7.10, -2.9, 4.35), (26, 6.95, -4.0, 4.95), (22, 6.8, -5.3, 6.2), (18, 6.9, -6.7, 7.9), (11, 7.4, -8.5, 9.6), (2, 7.6, -9.4, 10.2), (-8, 6.5, -8.0, 9.2), (-17, 4.5, -5.0, 7.0), (-24, 3.0, -2.6, 5.2), (-29, 2.1, -1.0, 4.0), (-33.5, 1.3, 0.0, 2.6)],
        bumps=[((34.2, 3.2, 4.95), (1.7, 1.2, 0.45), 0.40), ((33.4, 3.5, 3.6), (1.1, 1.6, 0.85), -0.42), ((31.0, 3.4, 1.0), (2.0, 2.0, 1.8), 0.22), ((38.2, 1.6, 4.3), (0.8, 0.8, 0.8), 0.10), ((14, 7.5, 3.0), (6, 3, 3), 0.9)],
        eye=dict(at=(33.45, 3.66), r=1.05, iris=(0.80, 0.66, 0.30), pupil=0.30, limbus=0.98, rim=(0.20, 0.15, 0.09), skin=(0.50, 0.42, 0.28), half=(0.80, 0.66), thick=0.13, corner=1.15, tilt=-0.05),
        tail=dict(names=[f"r{i}" for i in range(1, 7)], spread=36, x=-0.215, z=0.013, base=0.036, scale=1.0, shorter=[0.0, 0.01, 0.03, 0.07, 0.12, 0.19], arch=-0.004),
        foot=(0.80, 0.62, 0.16), feet=talons((-22.0, 3.6, -3.2), 6.0, 0.80, ((0, 1.0), (-26, 0.8), (28, 0.8)), 3, 0.42)),

    puffin=dict(
        mats=["puffin_plumage", "puffin_head"], bank=bank("puffin"), cells={k: 380 for k in T6}, rings=150, around=60, X=Z.PUFFIN["fly"]["X"], J=Z.PUFFIN["fly"]["J"], paint=puffin_paint, size=2048,
        dens=[(-11, 0.7), (4, 0.8), (7, 1.2), (10, 1.6), (14.5, 1.9)],
        profile=[(14.45, 0.40, -0.10, 0.06, 0.6), (14.1, 1.15, -0.45, 0.20), (13.3, 1.95, -0.95, 0.34), (12.4, 2.60, -1.35, 0.48), (11.7, 2.95, -1.55, 0.64), (11.3, 3.15, -1.62, 0.95), (10.6, 3.45, -1.75, 1.60), (9.7, 3.70, -1.95, 2.20), (8.5, 3.80, -2.25, 2.60), (7, 3.60, -2.65, 2.95), (5.5, 3.40, -3.1, 3.40),
                 (4, 3.4, -3.6, 3.9), (1.5, 3.5, -4.2, 4.45), (-1, 3.5, -4.3, 4.5), (-4, 3.1, -3.8, 4.1), (-7, 2.3, -2.7, 3.2), (-9.5, 1.5, -1.6, 2.2), (-11.2, 0.9, -0.8, 1.5)],
        bumps=[((10.3, 2.0, 2.17), (0.55, 0.8, 0.45), -0.14), ((10.1, 1.7, 2.85), (0.9, 0.7, 0.28), 0.12), ((8.4, 2.4, 0.9), (1.2, 1.0, 0.9), 0.15)],
        eye=dict(at=(10.38, 2.10), r=0.50, deep=0.62, iris=(0.22, 0.14, 0.09), pupil=0.50, limbus=0.95, rim=(0.52, 0.14, 0.09), skin=(0.62, 0.60, 0.58), half=(0.78, 0.68), thick=0.065, corner=1.12),
        tail=dict(names=T6, spread=16, x=-0.088, z=0.0045, base=0.013, dz=0.00026, shorter=[0, 0, 0.02, 0.03, 0.05, 0.09], arch=-0.002, droop=0.004),
        foot=(0.86, 0.34, 0.10), claw=(0.08, 0.07, 0.06), feet=talons((-9.6, 1.5, -1.9), 3.6, 0.24, ((0, 1.0), (-17, 0.95), (19, 0.85)), 6, 0.20, web=(0.86, 0.34, 0.10))),
    gannet=dict(
        mats=["gannet_plumage", "gannet_head"], tail_grade=white_vane, contour=dict(size=[(-33, 1.9), (0, 2.1), (14, 1.7), (22, 1.0), (30, 0.7)], shade=0.045, deep=6, where=feathered(27, 32)), bank=bank("gannet"), cells={k: 560 for k in T6}, rings=180, around=60, X=Z.GANNET["fly"]["X"], J=Z.GANNET["fly"]["J"], paint=gannet_paint, size=2048,
        dens=[(-33, 0.6), (15, 0.8), (24, 1.2), (32, 1.7), (45.3, 1.7)],
        profile=[(45.35, 0.72, 0.42, 0.08), (44.6, 1.25, 0.12, 0.33), (42, 1.95, -0.30, 0.62), (39, 2.50, -0.65, 0.92), (37, 2.92, -0.85, 1.22), (36, 3.35, -0.98, 1.70), (34.5, 3.90, -1.30, 2.45), (32.5, 4.25, -1.65, 2.95), (30, 4.3, -1.95, 3.15), (27, 4.1, -2.2, 3.15), (23, 3.9, -2.7, 3.45),
                 (18, 4.2, -3.9, 4.6), (12, 5.3, -5.9, 6.6), (4, 5.9, -7.3, 7.7), (-4, 5.4, -7.0, 7.4), (-12, 4.5, -5.7, 6.1), (-20, 3.2, -3.9, 4.5), (-27, 2.0, -2.0, 3.0), (-33, 1.1, -0.5, 1.8)],
        bumps=[((35.0, 2.3, 1.7), (1.0, 1.2, 0.7), -0.22), ((34.8, 2.2, 2.75), (1.4, 1.0, 0.4), 0.18), ((31.5, 3.0, 0.6), (2.0, 1.4, 1.2), 0.16)],
        eye=dict(at=(35.15, 1.72), r=0.74, deep=0.60, iris=(0.66, 0.74, 0.76), pupil=0.32, limbus=0.93, rim=(0.36, 0.50, 0.62), skin=(0.12, 0.12, 0.13), half=(0.80, 0.76), thick=0.085, corner=1.05, look=(0.35, 0, 0)),
        tail=dict(names=T6, spread=14, x=-0.265, z=0.006, base=0.026, scale=1.0, shorter=[-0.30, -0.16, -0.02, 0.10, 0.20, 0.28], arch=-0.003, droop=0.006)),
    kittiwake=dict(
        mats=["kittiwake_plumage", "kittiwake_head"], tail_grade=white_vane, contour=dict(size=[(-15, 1.1), (0, 1.2), (7, 0.9), (12, 0.5)], shade=0.03, deep=4, where=feathered(9, 12)), bank=bank("kittiwake"), cells={k: 460 for k in T6}, rings=150, around=56, X=Z.KITTI["fly"]["X"], J=Z.KITTI["fly"]["J"], paint=kittiwake_paint, size=2048,
        dens=[(-15, 0.7), (6, 0.8), (10, 1.3), (18.6, 1.7)],
        profile=[(18.65, 1.20, 0.92, 0.05), (18.1, 1.62, 0.70, 0.18), (16.8, 1.95, 0.62, 0.32), (15.4, 2.25, 0.52, 0.44), (14.8, 2.70, 0.38, 0.72), (14.0, 3.25, 0.12, 1.20), (12.8, 3.65, -0.25, 1.60), (11.2, 3.70, -0.65, 1.80), (9.4, 3.40, -1.05, 1.95), (7, 3.05, -1.9, 2.5), (4, 3.0, -3.0, 3.5), (0, 2.95, -3.65, 4.0), (-4, 2.7, -3.4, 3.8),
                 (-8, 2.1, -2.5, 3.1), (-12, 1.3, -1.2, 2.1), (-15, 0.8, -0.35, 1.4)],
        bumps=[((11.92, 1.8, 2.25), (0.55, 0.8, 0.42), -0.12), ((11.9, 1.6, 2.85), (0.9, 0.7, 0.25), 0.08), ((12.0, 1.8, 1.0), (1.2, 1.0, 0.8), 0.12)],
        eye=dict(at=(11.92, 2.25), r=0.52, deep=0.62, iris=(0.10, 0.07, 0.05), pupil=0.55, limbus=0.98, rim=(0.55, 0.12, 0.08), skin=(0.78, 0.78, 0.77), half=(0.72, 0.64), thick=0.055, corner=1.1),
        tail=dict(names=T6, spread=16, x=-0.103, z=0.0045, base=0.018, dz=0.00028, shorter=[0.02, 0.02, 0.01, 0.0, 0.0, 0.01], arch=-0.002, droop=0.004),
        foot=(0.09, 0.08, 0.08), claw=(0.05, 0.05, 0.05), feet=talons((-11.0, 1.4, -1.9), 3.0, 0.17, ((0, 1.0), (-15, 0.95), (17, 0.85)), 5, 0.10, web=(0.09, 0.08, 0.08))),
    raven=dict(
        mats=["raven_plumage", "raven_head"], bank=bank("raven"), cells={k: 560 for k in T6}, rings=160, around=60, X=Z.RAVEN["fly"]["X"], J=Z.RAVEN["fly"]["J"], paint=raven_paint, size=2048, body_relief=1.4, tail_grade=darker((0.66, 0.64, 0.67)),
        dens=[(-24, 0.7), (10, 0.9), (17, 1.3), (30.5, 1.7)],
        profile=[(30.55, 1.30, 1.00, 0.05), (29.9, 1.95, 0.78, 0.25), (28.6, 2.55, 0.68, 0.50), (26.8, 2.90, 0.50, 0.74), (24.8, 3.05, 0.25, 1.00), (23.4, 3.25, -0.30, 1.35), (22.2, 3.75, -0.85, 1.90), (20.5, 4.30, -1.45, 2.55), (18, 4.5, -2.1, 3.0), (15, 4.35, -3.0, 3.4), (11.5, 4.6, -4.1, 4.5), (7, 5.0, -5.2, 5.6),
                 (1, 5.2, -5.8, 6.3), (-5, 4.6, -5.3, 5.9), (-10, 3.7, -4.2, 4.9), (-15, 2.6, -2.8, 3.8), (-20, 1.6, -1.4, 2.7), (-24, 0.9, -0.45, 1.8)],
        bumps=[((21.7, 2.4, 2.75), (0.7, 1.0, 0.5), -0.16), ((21.5, 2.2, 3.5), (1.2, 0.9, 0.3), 0.14), ((17.0, 0.8, -2.4), (2.2, 1.4, 0.9), 0.55)],
        eye=dict(at=(21.65, 2.78), r=0.62, deep=0.62, iris=(0.22, 0.13, 0.07), pupil=0.50, limbus=0.95, rim=(0.055, 0.052, 0.052), skin=(0.13, 0.125, 0.13), half=(0.72, 0.64), thick=0.06, corner=1.1),
        tail=dict(names=T6, spread=30, x=-0.145, z=0.008, base=0.022, shorter=[0.0, 0.03, 0.07, 0.12, 0.17, 0.24], arch=-0.003, droop=0.006)),
    gyr=dict(
        mats=["gyrfalcon_outfit", "gyrfalcon_head"], bank=gyr_bank, tail_from={k: "r3" for k in T6}, cells={k: 640 for k in T6}, rings=190, around=64, X=GYR_X, J=GYR_J, paint=gyr_paint, size=2048,
        dens=[(-19, 0.7), (12, 0.8), (16, 1.4), (19, 2.1), (24.8, 2.4)],
        profile=[(24.82, 1.85, 1.15, 0.06), (24.5, 2.35, 1.12, 0.30), (24.0, 2.80, 1.35, 0.50), (23.6, 3.00, 1.35, 0.66), (23.3, 3.35, 1.20, 0.95), (22.9, 3.90, 0.92, 1.45), (22.4, 4.25, 0.62, 1.90), (21.9, 4.50, 0.38, 2.20), (21.2, 4.65, 0.08, 2.48), (20.2, 4.70, -0.25, 2.68), (19, 4.68, -0.62, 2.75), (17.6, 4.62, -1.2, 2.85),
                 (15.4, 4.65, -2.4, 3.3), (12, 4.85, -4.1, 4.4), (7, 5.1, -5.6, 5.6), (2.4, 5.1, -6.0, 5.9), (-2, 4.6, -5.5, 5.5), (-6.4, 3.8, -4.5, 4.7), (-10.7, 2.9, -3.0, 3.6), (-15, 1.8, -1.5, 2.6), (-19, 1.0, -0.4, 1.7)],
        bumps=[((20.3, 2.6, 2.84), (0.85, 1.0, 0.62), -0.26), ((20.6, 2.3, 3.78), (1.4, 0.9, 0.32), 0.24), ((18.6, 2.7, 1.2), (1.6, 1.2, 1.2), 0.14)],
        eye=dict(at=(20.25, 2.84), r=0.80, deep=0.62, iris=(0.085, 0.055, 0.035), pupil=0.55, limbus=0.98, rim=(0.70, 0.58, 0.16), skin=(0.44, 0.42, 0.32), half=(0.80, 0.72), thick=0.085, corner=1.08),
        tail=dict(names=T6, spread=12, x=-0.125, z=0.007, base=0.020, scale=1.0, shorter=[0.0, 0.0, 0.01, 0.02, 0.04, 0.08], arch=-0.003, droop=0.006),
        foot=(0.72, 0.66, 0.25), feet=talons((-12.6, 2.2, -2.9), 3.6, 0.42, ((0, 1.0), (-28, 0.8), (30, 0.8)), 3, 0.32)),
)

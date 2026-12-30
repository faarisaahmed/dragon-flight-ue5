"""What was read off the photographs of the mounted birds (px), and how each photograph is graded."""
import os

import cv2
import numpy as np

import avian as A
import fly2
import flyspec as F
from flyspec import T6, bank, darker, grey_world, paint_over, photo_ as photo, sat
from polar import Polar, blend, smooth
from wingspec import lum, tone

TOES = [(-24, 0.86, 3), (2, 1.0, 4), (24, 0.80, 2), (180, 0.26, 1)]


def legs(front, back, y, z, zk, xk, **k):
    """Left foot at x = front, right foot at x = back (cm)."""
    return [dict(side=s, ankle=(x, y, z), knee=(x + xk, y * 0.92, zk), **k) for s, x in ((1, front), (-1, back))]


# ---------------------------------------------------------------------------------------------------------------------------- grades

def kittiwake(B, rgb):
    L = lum(rgb)
    horn = np.zeros_like(L) if B is None else np.broadcast_to(smooth(4.25, 4.0, B.x[None] + 0 * L), L.shape)
    if B is not None:                                                         # bill: where it is not white down
        horn = np.maximum(smooth(2.9, 2.6, B.x[None]) * np.ones_like(L), horn * smooth(0.80, 0.70, cv2.GaussianBlur(L, (0, 0), 5)) * smooth(0.75, 0.95, np.abs(B.T)))
    white = smooth(0.66, 0.80, cv2.GaussianBlur(L, (0, 0), 3))
    k = (white * (1 - horn))[..., None]
    rgb = rgb * (1 - k) + k * np.clip(L[..., None] * np.float32([0.985, 1.0, 1.0]), 0, 0.90)
    grey = smooth(0.80, 0.70, cv2.GaussianBlur(L, (0, 0), 8)) * smooth(0.30, 0.42, L) * (1 - horn)
    rgb = rgb * (1 - grey[..., None] * 0.7) + 0.7 * grey[..., None] * np.clip(L[..., None] * np.float32([1.035, 0.985, 0.945]) * 0.97, 0, 1)
    if B is not None:
        rgb = paint_over(rgb, horn, (0.76, 0.67, 0.27), 0.85)
    return rgb, (0.80 - 0.40 * horn).astype(np.float32)


def puffin(B, rgb):
    L = lum(rgb)
    if B is None:
        return tone(rgb, [(0, .06, .055, .055), (.2, .16, .15, .15), (.5, .24, .225, .22), (1, .4, .38, .37)], 40, 0.4), None
    horn = np.broadcast_to(smooth(4.3, 4.0, B.x[None] + 0 * L), L.shape)
    wh = smooth(0.62, 0.78, cv2.GaussianBlur(L, (0, 0), 4)) * (1 - horn)
    rgb = rgb * (1 - wh[..., None]) + wh[..., None] * np.clip(L[..., None] * np.float32([0.965, 0.985, 0.99]), 0, 0.89)
    dk = smooth(0.42, 0.26, cv2.GaussianBlur(L, (0, 0), 5)) * (1 - horn)
    rgb = rgb * (1 - 0.6 * dk[..., None]) + 0.6 * dk[..., None] * np.clip(L[..., None] * np.float32([0.92, 0.93, 0.97]) * 0.92, 0, 1)
    n = cv2.GaussianBlur(np.random.default_rng(3).normal(size=L.shape).astype(np.float32), (0, 0), 9) * 9
    col = smooth(1.75, 2.0, np.abs(B.T)) * smooth(1330, 1375, B.v + 12 * n) * smooth(1640, 1600, B.v + 14 * n) * smooth(4.6, 5.0, B.x)[None]         # the collar closes under the bill, where the old bird's chin hides it
    rgb = rgb * (1 - col[..., None]) + col[..., None] * np.float32([0.150, 0.146, 0.152]) * (1 + 0.10 * n[..., None])
    rgb = F.whole_bill(rgb, np.broadcast_to(smooth(3.3, 3.1, B.x[None]), L.shape))
    return np.clip(sat(rgb, 1.06), 0, 0.9), (0.80 - 0.42 * horn).astype(np.float32)


RAVEN_TONE = [(0, .080, .078, .082), (.06, .140, .135, .143), (.16, .188, .180, .192), (.35, .235, .226, .240), (1, .34, .33, .345)]


def ink(c):
    """Primaries black on every bird, however the light fell on the specimen."""
    L = lum(c)
    return np.float32([0.105, 0.112, 0.122]) * np.clip(L / max(float(np.median(L)), 0.02), 0.6, 1.6)[..., None]


def clean_white(c):
    L = lum(c)
    return np.float32([0.850, 0.868, 0.872]) * np.clip(L / np.maximum(cv2.GaussianBlur(L, (0, 0), 14), 0.05), 0.90, 1.05)[..., None]


def browned(c):
    """The open wing's black bars in the brown of the mantle."""
    L = np.clip(lum(c), 0, 1)
    st = np.array([(0, .19, .165, .15), (.2, .30, .27, .245), (.5, .56, .53, .50), (.8, .84, .825, .80), (1, .89, .88, .865)], np.float32)
    return np.stack([np.interp(L, st[:, 0], st[:, i]) for i in (3, 2, 1)], -1).astype(np.float32)


PUFFIN_CAP = [(4.1, 27), (5.0, 33), (6.0, 43), (7.0, 58), (7.8, 74), (8.5, 98), (10, 120)]


def puffin_nape(B, rgb, rough):
    """Cap, nape and back in one black; the pale scuff across the old bird's back goes."""
    X, T = B.x[None], np.abs(np.degrees(B.T))
    on = (smooth(4.12, 4.35, X) * smooth(11.5, 10.0, X))[..., None]
    rgb = rgb * (1 - on) + on * F.black_nape(rgb, X, T, F.rag(B, 24, 9), PUFFIN_CAP)
    k = (smooth(9.5, 11.0, X) * smooth(np.interp(X, [9, 18, 21, 27], [62, 62, 74, 80]), np.interp(X, [9, 18, 21, 27], [48, 48, 58, 64]), T + 6 * F.rag(B, 40, 10)))[..., None]
    L = lum(rgb)
    g = np.clip(L / np.maximum(cv2.GaussianBlur(L, (0, 0), 16), 0.02), 0.78, 1.25)[..., None]
    g = g * (1 - smooth(18, 20, X)[..., None]) + smooth(18, 20, X)[..., None] * (1 + 0.5 * (g - 1))
    k = np.maximum(0.85, smooth(17, 19, X)[..., None]) * k
    return rgb * (1 - k) + k * np.float32([0.142, 0.133, 0.134]) * g, rough


def raven_brow(B, rgb, rough):
    """The dusty line over the old mount's brow and other pale scuffs."""
    L, lo = lum(rgb), lum(cv2.GaussianBlur(np.minimum(rgb, 0.24), (0, 0), 22))
    k = smooth(4.0, 5.0, B.x[None])
    return rgb * (1 - k[..., None] + k[..., None] * np.minimum(1, (1.45 * lo + 0.01) / np.maximum(L, 0.01))[..., None]), rough


def gannet_white(B, rgb, rough):
    """Buff cap without the photograph's burnt edge; the body white, its feathers drawn in later, a little soiled below and behind."""
    X, T, L = B.x[None], np.abs(B.T), lum(rgb)
    r = F.rag(B, 60, 11)
    r = r + (r[::-1] - r) * 0.5 * smooth(2.6, 3.1, T)                             # the halves meet on the breast
    face = smooth(12.6, 11.0, X + 2.2 * smooth(1.35, 1.9, T)) * np.maximum(smooth(0.45, 0.85, T), smooth(9.6, 9.0, X))
    g = smooth(8.6, 10.2, X + 0.3 * r) * smooth(27.0, 14.5, X + 1.0 * r) * (0.30 + 0.70 * smooth(2.2, 0.7, T + 0.05 * r))
    c = np.float32([0.862, 0.878, 0.885]) * (1 - g[..., None]) + np.float32([0.54, 0.745, 0.875]) * g[..., None]
    d = np.clip(L / np.maximum(cv2.GaussianBlur(L, (0, 0), 7), 0.1) - 1, -0.05, 0.05)
    dirt = np.clip(0.5 + 0.5 * F.rag(B, 260, 5), 0, 1) * (0.35 + 0.65 * smooth(1.6, 2.6, T)) * smooth(24, 40, X) + 0.5 * smooth(66, 80, X) * np.clip(0.4 + 0.5 * F.rag(B, 120, 6), 0, 1)
    c = c * (1 - dirt[..., None] * np.float32([0.115, 0.065, 0.045]))
    h = cv2.GaussianBlur(B.lift, (0, 0), 5)                                     # the wing's lower edge stands off the flank and shades it
    ed = np.hypot(cv2.Sobel(h, cv2.CV_32F, 1, 0), cv2.Sobel(h, cv2.CV_32F, 0, 1))
    ed = np.clip(ed / np.percentile(ed[ed > 1e-4], 90), 0, 1) * smooth(0.9, 1.3, T)
    c = c * (1 - 0.13 * cv2.GaussianBlur(ed, (0, 0), 6))[..., None]
    k = (1 - face)[..., None]
    return np.clip(rgb * (1 - k) + k * c * (1 + 0.8 * d)[..., None], 0, 0.9), rough


GYR_X = ([0, 0.9, 1.9, 2.9, 3.9, 5.0, 6.05, 7.6, 9.4, 11.2, 14, 42.4], [24.82, 24.35, 23.75, 23.2, 22.55, 21.45, 20.25, 18.7, 17.0, 15.2, 12, -17])


def pale(c):
    """Thighs: the shadow the old photograph has in front goes, the bars stay."""
    L = np.maximum(lum(c), 0.05)
    lo = cv2.GaussianBlur(np.maximum(L, cv2.GaussianBlur(L, (0, 0), 25)), (0, 0), 60)
    return np.clip(c * (0.80 / np.maximum(lo, 0.2))[..., None], 0, 0.88)


def gyr_like_flying(B, rgb, rough):
    """Face, throat, breast, belly and the middle of the back come from the picture of the flying falcon, which was made from square views of three skins; the wings stay as this specimen's."""
    f = cv2.imread(os.path.join(A.CACHE, "gyr_flying_head_BaseColor.png")).astype(np.float32) / 255
    S = F.BIRDS["gyr"]
    P_ = Polar(fly2.wedge(S["profile"], S["tail"]), S["dens"], f.shape[1], int(f.shape[1] * 0.86), f.shape[1], S.get("bumps", ()), S.get("power", (2.0, 2.0)))
    d = np.interp(B.x, *GYR_X)
    t = np.degrees(np.abs(B.T))
    v = ((np.radians(t) * np.sign(B.T) + np.pi) / (2 * np.pi) * P_.H - 0.5).astype(np.float32)
    u = np.repeat((P_.s_of(d) * P_.W - 0.5).astype(np.float32)[None], B.H, 0)
    new = cv2.remap(f, u, v, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    r, X, T = F.rag(B, 60, 14), B.x[None], np.degrees(np.abs(B.T))
    wing = smooth(12.2, 14.2, X + 0.7 * r) * smooth(22, 40, T + 6 * r) * smooth(94, 84, T + 3 * r)
    flank = smooth(17, 20, X + 0.8 * r) * smooth(84, 92, T + 4 * r) * smooth(132, 116, T + 6 * r) * 0.9      # below the wing's edge this specimen's own spots
    k = np.clip(np.maximum(wing, flank), 0, 1).astype(np.float32)
    out = blend([(new, 1 - k), (rgb, k)], 5)
    horn = np.broadcast_to(smooth(3.0, 2.7, X + 0.0 * T), T.shape)
    return out, (0.80 - 0.45 * horn).astype(np.float32)


def raven(B, rgb):
    rgb = tone(np.minimum(rgb, 1.9 * cv2.GaussianBlur(rgb, (0, 0), 25) + 0.03), RAVEN_TONE, 70, 0.35)
    horn = 0 if B is None else np.broadcast_to(smooth(6.2, 5.4, B.x[None] + 0 * rgb[..., 0]), rgb.shape[:2])
    return rgb, (0.72 - 0.30 * horn) * np.ones(rgb.shape[:2], np.float32)


def gannet(B, rgb):
    L = lum(rgb)
    wh = smooth(0.52, 0.72, cv2.GaussianBlur(L, (0, 0), 6))[..., None]
    rgb = rgb * (1 - wh) + wh * np.clip(L[..., None] * np.float32([0.955, 0.985, 1.0]), 0, 0.89)
    if B is None:
        return rgb, None
    side = np.clip(grey_world(photo("noga_side", True), (0.90, 0.88, 0.79)), 0, 0.90)
    st = [(45.3 - x, b, c) for x, b, c in GANNET_HEAD]
    h = B.lay(side, st)
    L = lum(h)[..., None]
    X = B.x[None]
    horn = np.broadcast_to(smooth(9.6, 9.0, X + 0 * L[..., 0]), L.shape[:2])
    k = (horn * smooth(0.18, 0.40, L[..., 0]))[..., None]
    h = h * (1 - 0.6 * k) + 0.6 * k * np.clip(L * np.float32([1.06, 1.02, 0.95]) * 1.05, 0, 0.9)
    far = (smooth(11.5, 13.0, X) * np.ones(L.shape[:2]))[..., None]
    h = h * (1 - far) + far * np.maximum(h, 0.96 * cv2.GaussianBlur(np.maximum(h, cv2.GaussianBlur(h, (0, 0), 50)), (0, 0), 24))
    h = F.buff(h, X, B.T, horn, F.rag(B, 50, 11))
    w = smooth(24.0, 17.5, X + 1.2 * F.rag(B, 40, 5))[..., None]
    return h * w + rgb * (1 - w), (0.80 - 0.40 * horn).astype(np.float32)


GANNET_HEAD = [(45.3, (20, 557), (20, 550)), (44.6, (55, 610), (70, 549)), (43, (142, 655), (142, 548)), (41.3, (237, 690), (237, 551)), (38.5, (395, 728), (395, 551)), (36.8, (490, 752), (500, 552)), (35.5, (560, 806), (551, 541)), (34, (640, 852), (617, 512)),
               (32, (748, 862), (748, 480)), (27.5, (990, 868), (1000, 473)), (25, (1140, 838), (1196, 450)), (21.5, (1330, 842), (1400, 373)), (15, (1700, 875), (1700, 315))]


def eagle(B, rgb):
    t = [(0, .05, .042, .036), (.10, .17, .135, .105), (.22, .33, .265, .200), (.35, .46, .375, .285), (.55, .60, .505, .39), (1, .74, .66, .54)]
    rgb = tone(rgb, t, 60 if B is None else 90, 0.75)
    if B is None:
        return rgb, None
    side = tone(photo("wte_side"), [(0, .07, .055, .04), (.15, .24, .185, .135), (.3, .42, .335, .245), (.45, .56, .47, .35), (.6, .66, .58, .44), (1, .8, .74, .6)], 160, 0.9)
    h = B.lay(side, [(44.6 - x, b, c) for x, b, c in F.EAGLE_HEAD])
    X = B.x[None]
    horn = np.broadcast_to(smooth(7.7, 7.0, X + 0.25 * F.rag(B, 30, 2)), h.shape[:2])
    k = horn[..., None]
    L = lum(h)[..., None]
    h = h * (1 - 0.75 * k) + 0.75 * k * np.clip(np.float32([0.33, 0.68, 0.80]) * (0.30 + 1.25 * np.clip(L, 0, 0.8)), 0, 0.9)
    w = smooth(24.0, 17.0, X + 1.5 * F.rag(B, 50, 5))[..., None]
    return h * w + rgb * (1 - w), (0.82 - 0.46 * horn).astype(np.float32)


def gyr(B, rgb):
    """A silver bird made as pale as the falcon that flies: every tone lifted, the marks kept."""
    st = np.array([(0, .10, .085, .075), (.10, .20, .175, .155), (.25, .36, .33, .30), (.42, .60, .575, .545), (.60, .755, .735, .71), (.80, .86, .85, .83), (1, .90, .89, .875)], np.float32)
    L = np.clip(lum(rgb), 0, 1)
    c = np.stack([np.interp(L, st[:, 0], st[:, i]) for i in (3, 2, 1)], -1).astype(np.float32)
    yel = smooth(0.12, 0.30, rgb[..., 2] - rgb[..., 0])[..., None]            # cere, lids
    if B is None:
        return c * (1 - 0.0 * yel), None
    near = smooth(6.5, 5.0, B.x[None] + 0 * L)[..., None]
    c = c * (1 - 0.75 * yel * near) + 0.75 * yel * near * np.clip(np.float32([0.40, 0.68, 0.74]) * (0.35 + 1.1 * L[..., None]), 0, 0.85)
    horn = (smooth(2.6, 2.3, B.x[None]) * np.ones_like(L)) * smooth(0.45, 0.30, cv2.GaussianBlur(L, (0, 0), 4))
    t_ = (smooth(1.75, 2.15, np.abs(B.T)) * smooth(3.6, 4.0, B.x)[None] * smooth(10.5, 8.5, B.x)[None])[..., None]      # chin: no bill tip printed on it
    c = c * (1 - t_) + t_ * np.float32([0.835, 0.855, 0.865]) * np.clip(1 + 0.05 * F.fbm(L.shape, 14, 4)[..., None], 0.85, 1.05)
    c = c * (1 - horn[..., None]) + horn[..., None] * np.clip(np.float32([0.31, 0.29, 0.28]) * (0.55 + 1.1 * L[..., None]), 0, 0.7)
    return c, (0.80 - 0.42 * horn).astype(np.float32)


# ------------------------------------------------------------------------------------------------------------------------------ birds
KITTI_ROWS = [((2921, 738), (2918, 744), .05), ((2888, 670), (2888, 730), .20), ((2823, 619), (2810, 697), .33), ((2763, 597), (2752, 692), .46), ((2738, 548), (2694, 703), .78), ((2684, 444), (2657, 752), 1.25), ((2577, 367), (2642, 811), 1.65), ((2455, 343), (2646, 882), 1.90),
              ((2332, 391), (2659, 954), 2.05), ((2245, 489), (2691, 1025), 2.35), ((2179, 668), (2740, 1097), 2.95), ((2128, 893), (2786, 1250), 3.7), ((2011, 982), (2769, 1444), 4.3), ((1885, 1038), (2633, 1642), 4.8), ((1761, 1115), (2419, 1765), 5.0), ((1659, 1186), (2159, 1811), 4.8),
              ((1557, 1270), (1924, 1794), 4.2), ((1465, 1333), (1720, 1741), 3.4), ((1383, 1382), (1557, 1656), 2.5), ((1302, 1423), (1414, 1602), 1.6), ((1225, 1464), (1302, 1571), 0.8)]

BIRDS = dict(
    kittiwake_standing=dict(
        id="kittiwake", fold=(0.38, 3.3, 4.6), photo=lambda: np.clip(grey_world(photo("kitti_mount"), (0.945, 0.935, 0.875)), 0, 0.9), paint=kittiwake, rows=KITTI_ROWS, ppc=60, ground=(1924, 2188), face=1, dense=[(0, 1.9), (9, 1.7), (14, 1.0), (45, 0.9)],
        wing=dict(poly=[(2444, 1168), (2426, 1282), (2327, 1418), (2163, 1525), (1978, 1588), (1793, 1605), (1450, 1607), (1210, 1607), (1210, 1403), (1423, 1331), (1557, 1250), (1687, 1148), (1846, 1035), (1985, 974), (2108, 1076), (2271, 1092)], h=0.42, soft=90, sharp=12),
        sheet=[((1598, 1265), (1598, 1612), 0.9, 3.7), ((1414, 1367), (1414, 1613), 0.8, 3.0), ((1261, 1423), (1261, 1611), 0.65, 2.3), ((1108, 1448), (1108, 1607), 0.5, 1.7), ((986, 1464), (986, 1591), 0.35, 1.15), ((871, 1476), (889, 1535), 0.2, 0.6)],
        bank=bank("kittiwake"), tail=dict(names=T6, spread=9, base=0.014, shorter=[0.02, 0.02, 0.01, 0, 0, 0.01], arch=-0.002, root=(1434, 1586), dip=7),
        eye=dict(at=(2500, 506), r=0.50, iris=(0.10, 0.07, 0.05), pupil=0.55, limbus=0.98, rim=(0.55, 0.13, 0.08), skin=(0.42, 0.40, 0.39), half=(0.72, 0.64), thick=0.05, corner=1.1),
        foot=(0.115, 0.10, 0.095), claw=(0.05, 0.05, 0.05), feet=legs(0.6, -1.7, 1.9, 0.62, 7.6, -0.5, L=4.3, r=0.24, web=True, toes=TOES, claw=0.10)),
    puffin_standing=dict(
        id="puffin", fold=(0.30, 2.6, 5.0), photo=lambda: np.clip(photo("atpu_mount"), 0, 0.92), paint=puffin, repaint=puffin_nape, ppc=106, ground=(1415, 3118), face=1, dense=[(0, 2.0), (8, 1.7), (12, 1.0), (35, 0.9)],
        rows=[((2405, 1396), (2402, 1403), .06), ((2427, 1214), (2361, 1400), .22), ((2392, 1116), (2268, 1386), .36), ((2327, 1031), (2157, 1360), .50), ((2261, 959), (2055, 1327), .68), ((2216, 913), (1996, 1303), 1.0), ((2119, 811), (1982, 1331), 1.7), ((1985, 726), (1992, 1377), 2.3), ((1832, 685), (2012, 1433), 2.7),
              ((1700, 737), (2045, 1499), 2.95), ((1598, 846), (2094, 1570), 3.1), ((1512, 981), (2141, 1656), 3.3), ((1441, 1158), (2187, 1778), 3.7), ((1407, 1351), (2202, 1961), 4.3), ((1245, 1544), (2149, 2169), 4.9), ((1075, 1676), (2030, 2372), 5.2), ((926, 1834), (1837, 2550), 5.2),
              ((869, 2022), (1573, 2694), 4.8), ((812, 2204), (1263, 2768), 4.0), ((745, 2376), (994, 2727), 2.9), ((692, 2499), (811, 2621), 1.7), ((659, 2590), (694, 2616), 0.7)],
        wing=dict(poly=[(1344, 1707), (1304, 1849), (1212, 2011), (1111, 2133), (969, 2346), (867, 2458), (766, 2550), (644, 2631), (644, 2478), (786, 2204), (847, 2011), (898, 1839), (1040, 1676), (1212, 1554), (1324, 1595)], h=0.40, soft=120, sharp=18),
        drape=dict(rows=[(21.5, 3.2, -75, 75, 7, 1.7), (23.6, 3.4, -65, 65, 6, 1.6)], dip=48, lift=0.03),
        sheet=[((908, 2072), (1090, 2154), 1.3, 3.7), ((826, 2214), (989, 2326), 1.1, 3.0), ((755, 2357), (867, 2468), 0.8, 2.2), ((694, 2489), (776, 2570), 0.5, 1.4), ((654, 2590), (694, 2626), 0.3, 0.7)],
        bank=bank("puffin"), tail=dict(names=T6, spread=8, base=0.010, shorter=[0, 0, .02, .03, .05, .09], arch=-0.001, root=(857, 2448), dip=48),
        eye=dict(at=(2040, 931), r=0.50, iris=(0.22, 0.14, 0.09), pupil=0.50, rim=(0.52, 0.14, 0.09), skin=(0.62, 0.61, 0.60), half=(0.76, 0.66), thick=0.055, corner=1.12),
        foot=(0.86, 0.36, 0.10), claw=(0.08, 0.07, 0.06), feet=legs(1.3, -1.2, 1.9, 0.60, 5.4, -0.5, L=4.2, r=0.33, web=True, toes=TOES[:3], claw=0.16)),
    raven_standing=dict(
        id="raven", fold=(0.42, 2.2, 6.5), photo=lambda: photo("raven_mount"), keep=lambda im: (im[..., 1] - im[..., 2] < 0.028) | (im.max(-1) < 0.06), paint=raven, repaint=raven_brow, ppc=52, ground=(2010, 2545), face=-1, relief=1.4, dense=[(0, 1.9), (11, 1.7), (17, 1.0), (75, 0.9)],
        rows=[((848, 594), (848, 602), .05), ((866, 521), (890, 599), .28), ((925, 445), (945, 592), .50), ((1010, 410), (1010, 588), .72), ((1110, 393), (1097, 586), 1.0), ((1192, 376), (1118, 655), 1.45), ((1245, 322), (1108, 735), 2.05), ((1352, 244), (1105, 825), 2.75), ((1520, 225), (1120, 925), 3.2),
              ((1648, 316), (1142, 1035), 3.6), ((1756, 460), (1172, 1145), 4.2), ((1886, 610), (1212, 1265), 5.0), ((2036, 712), (1280, 1395), 5.7), ((2186, 845), (1382, 1532), 6.2), ((2346, 978), (1540, 1680), 6.4), ((2506, 1098), (1760, 1840), 6.1), ((2666, 1210), (2030, 2005), 5.4), ((2826, 1312), (2340, 2120), 4.4),
              ((2986, 1440), (2640, 2130), 3.3), ((3126, 1570), (2870, 2030), 2.3), ((3266, 1702), (3080, 1965), 1.6), ((3400, 1815), (3260, 2010), 1.35), ((3540, 1915), (3450, 2050), 1.1), ((3670, 2005), (3625, 2078), 0.8)],
        wing=dict(poly=[(1392, 1090), (1400, 1240), (1445, 1390), (1729, 1508), (2045, 1665), (2401, 1785), (2797, 1862), (3074, 1922), (3400, 2060), (3400, 1760), (3120, 1580), (2826, 1330), (2506, 1120), (2186, 865), (2000, 730), (1800, 760), (1520, 850), (1420, 960)], h=0.95, soft=150, sharp=26),
        closed=dict(wing="raven", groups=[
            dict(feathers=[22, 21, 20, 19, 18, 17, 16], root=(2900, 1720, 3.9), tip=(4010, 2200, -0.7), step=1.7, rise=0.2, width=3.6, face=((1, 0.3), (0.35, 1)), cross=0.4, sag=0.2),
            dict(feathers=[8, 7, 6, 5, 4, 3], root=(2640, 1335, 2.9), tip=(3580, 1845, 1.9), step=1.5, rise=0.12, width=4.6, face=((0.8, 0.8), (0.3, 1)), off=0.35, sag=-0.1, roll=0.16, cross=0.3, over=-0.2, **{"in": 0.6})]),
        drape=dict(rows=[(33, 10, -60, 60, 6, 3.8), (37, 11, -50, 50, 5, 3.8), (41, 12, -80, 80, 7, 3.6), (46, 10, -75, 75, 6, 3.3), (50, 9, -70, 70, 5, 3.0), (46, 10, 115, 245, 6, 3.4), (51, 9, 120, 240, 5, 3.0)]),
        bank=bank("raven"), tail=dict(names=T6, spread=7, base=0.020, shorter=[0.0, 0.03, 0.07, 0.12, 0.17, 0.24], arch=-0.003, root=(3010, 1850), dip=25), tail_grade=darker((0.66, 0.64, 0.67)),
        eye=dict(at=(1254, 360), r=0.70, iris=(0.22, 0.13, 0.07), pupil=0.50, rim=(0.055, 0.052, 0.052), skin=(0.13, 0.125, 0.13), half=(0.72, 0.64), thick=0.055, corner=1.1),
        foot=(0.085, 0.08, 0.085), claw=(0.06, 0.06, 0.065), feet=legs(1.6, -1.8, 2.7, 1.0, 9.6, -0.6, L=6.0, r=0.50, toes=[(-26, 0.80, 3), (0, 1.0, 4), (26, 0.75, 2), (180, 0.62, 1)], claw=0.30),
        thigh=[((1700, 1690), (2220, 1900), 1.9, 2.5), ((1800, 1840), (2200, 2020), 1.6, 2.6), ((1880, 1960), (2130, 2060), 1.05, 2.6), ((1930, 2040), (2060, 2095), 0.55, 2.55)]),
    gannet_standing=dict(
        id="gannet", relief=1.6, fold=(0.38, 3.3, 11.0), photo=lambda: np.clip(grey_world(photo("noga_mount"), (0.95, 0.94, 0.89)), 0, 0.9), paint=gannet, tail_grade=F.white_vane, ppc=38, ground=(2330, 2840), face=1, dense=[(0, 1.6), (20, 1.4), (28, 1.0), (100, 0.9)],
        rows=[((3712, 690), (3712, 698), .08), ((3686, 652), (3682, 695), .33), ((3590, 606), (3582, 692), .62), ((3480, 568), (3468, 690), .92), ((3402, 536), (3392, 694), 1.22), ((3364, 506), (3348, 716), 1.70), ((3304, 440), (3292, 762), 2.45), ((3230, 392), (3242, 812), 2.95), ((3140, 380), (3216, 880), 3.15),
              ((3030, 412), (3206, 960), 3.2), ((2935, 500), (3208, 1060), 3.3), ((2872, 640), (3222, 1170), 3.6), ((2826, 850), (3246, 1290), 4.1), ((2788, 1100), (3278, 1420), 5.0), ((2730, 1345), (3308, 1570), 6.2), ((2560, 1498), (3322, 1790), 7.4), ((2330, 1558), (3240, 2030), 8.2), ((2120, 1628), (3020, 2230), 8.4),
              ((1935, 1716), (2690, 2370), 8.0), ((1790, 1880), (2410, 2452), 7.0), ((1690, 2040), (2185, 2470), 5.6), ((1605, 2180), (1960, 2415), 4.0), ((1530, 2250), (1740, 2370), 2.4), ((1470, 2290), (1580, 2340), 1.2)],
        wing=dict(poly=[(2500, 1900), (2470, 1985), (2212, 2150), (2072, 2262), (1800, 2310), (1500, 2318), (1300, 2310), (1500, 2210), (1690, 2020), (1800, 1860), (1935, 1705), (2184, 1590), (2464, 1515), (2560, 1600), (2560, 1780)], h=0.75, soft=210, sharp=60),
        repaint=gannet_white, contour=dict(size=[(10, 0.6), (18, 0.8), (30, 1.4), (45, 2.1), (80, 2.1)], shade=0.05, deep=9, soft=1.6, where=lambda B, rgb: smooth(12.5, 16, B.x[None] + 0 * B.T)),
        closed=dict(wing="gannet", groups=[
            dict(feathers=[25, 24, 23, 22, 21, 20, 19], root=(1990, 2150, 4.9), tip=(905, 2425, -1.3), step=2.5, rise=0.30, width=3.0, face=((1, 0.35), (0.35, 1)), cross=0.5, sag=0.5, grade=ink),
            dict(feathers=[7, 6, 5, 4, 3], root=(2140, 2060, 5.0), tip=(1420, 2262, 2.2), step=1.9, rise=0.16, width=4.8, face=((0.8, 0.8), (0.3, 1)), off=0.4, sag=-0.1, roll=0.18, cross=0.3, over=-0.2, **{"in": 1.35}, grade=clean_white)]),
        drape=dict(rows=[(70, 11, -80, 80, 7, 3.6), (74.5, 11, -70, 70, 6, 3.3), (72, 10, 118, 242, 6, 3.4), (76, 10, 125, 235, 5, 3.0)]),
        bank=bank("gannet"), tail=dict(names=T6, spread=8, base=0.022, shorter=[-0.30, -0.16, -0.02, 0.10, 0.20, 0.28], arch=-0.003, root=(1700, 2330), dip=17),
        eye=dict(at=("d", 10.15, 0.59), r=0.74, iris=(0.66, 0.74, 0.76), pupil=0.32, limbus=0.93, rim=(0.36, 0.50, 0.62), skin=(0.12, 0.12, 0.13), half=(0.80, 0.76), thick=0.085, corner=1.05, look=(0.3, 0, 0)),
        foot=(0.16, 0.155, 0.14), claw=(0.30, 0.29, 0.27), feet=legs(2.6, -2.6, 3.6, 1.2, 10.8, -0.8, L=8.6, r=0.55, web=True, toes=[(-26, 0.92, 3), (-2, 1.0, 4), (20, 0.80, 2), (60, 0.5, 1)], claw=0.08)),
    sea_eagle_perched=dict(
        id="sea_eagle", fold=(0.36, 2.0, 8.5), photo=lambda: photo("wte_mount"), keep=lambda im: (lum(im) < 0.44) | (im[..., 2] - im[..., 0] > 0.13), paint=eagle, ppc=14, ground=(925, 930), face=1, dense=[(0, 1.7), (15, 1.5), (26, 1.0), (100, 0.9)],
        rows=[((1600, 224), (1600, 237), .12), ((1596, 205), (1597, 236), .34), ((1590, 196), (1592, 224), .50), ((1577, 180), (1580, 221), .80), ((1549, 169), (1552, 228), 1.15), ((1521, 171), (1526, 235), 1.45), ((1500, 169), (1507, 241), 1.90), ((1482, 160), (1494, 249), 2.75), ((1456, 150), (1478, 259), 3.45), ((1426, 143), (1462, 273), 3.95),
              ((1380, 143), (1444, 298), 4.4), ((1322, 156), (1425, 335), 5.0), ((1262, 190), (1402, 392), 6.0), ((1190, 238), (1362, 462), 7.4), ((1105, 278), (1300, 532), 8.8), ((1010, 306), (1212, 588), 9.7), ((906, 347), (1105, 648), 9.9), ((825, 394), (1000, 696), 9.4), ((744, 460), (900, 742), 8.2), ((680, 528), (812, 772), 6.4), ((626, 594), (728, 800), 4.4), ((580, 655), (650, 806), 2.6)],
        wing=dict(poly=[(1320, 372), (1318, 440), (1250, 510), (1165, 552), (1000, 608), (868, 690), (780, 762), (640, 810), (560, 770), (600, 620), (690, 500), (800, 400), (906, 335), (1013, 300), (1150, 285), (1270, 320)], h=1.3, soft=70, sharp=9),
        sheet=[((800, 420), (800, 762), 2.0, 8.3), ((700, 510), (700, 800), 1.7, 6.6), ((610, 615), (610, 815), 1.3, 4.7), ((540, 700), (540, 822), 0.9, 3.0), ((480, 752), (480, 800), 0.4, 1.2)],
        bank=bank("sea_eagle"), tail=dict(names=T6, spread=15, base=0.034, shorter=[0.0, 0.01, 0.03, 0.07, 0.12, 0.19], arch=-0.024, root=(735, 715), dip=41),
        eye=dict(at=("d", 11.15, 0.63), r=1.05, iris=(0.80, 0.66, 0.30), pupil=0.30, limbus=0.98, rim=(0.20, 0.15, 0.09), skin=(0.50, 0.42, 0.28), half=(0.80, 0.66), thick=0.13, corner=1.15),
        foot=(0.80, 0.62, 0.16), claw=(0.07, 0.065, 0.06), feet=legs(1.4, -1.6, 4.6, 1.8, 7.5, -0.4, L=8.0, r=1.0, toes=[(-30, 0.80, 3), (0, 1.0, 4), (30, 0.76, 2), (180, 0.62, 1)], claw=0.48),
        thigh=[((1010, 610), (800, 700), 4.4, 4.4), ((1000, 690), (815, 780), 4.0, 4.7), ((975, 770), (850, 830), 3.0, 4.7), ((955, 850), (885, 870), 1.9, 4.6)]),
)

BIRDS["gyr_perched"] = dict(
    id="gyrfalcon", photo=lambda: photo("gyr_perch"), paint=gyr, ppc=24, ground=(655, 1165), face=1, relief=1.2, inset=0.14, fold=(0.55, 2.3, 4.6), dense=[(0, 2.0), (6, 1.9), (11, 1.1), (60, 0.9)], bell=True,
    rows=[((967, 222), (965, 222), .05), ((976, 198), (960, 205), .17), ((975, 172), (940, 199), .32), ((964, 147), (922, 189), .52), ((972, 126), (904, 187), 0.82), ((958, 101), (904, 194), 1.42), ((927, 80), (922, 206), 2.15), ((890, 72), (944, 217), 2.55), ((850, 78), (957, 236), 2.75),
          ((800, 98), (960, 265), 2.85), ((762, 140), (957, 312), 2.9), ((735, 190), (955, 365), 3.2), ((705, 243), (951, 425), 4.0), ((655, 268), (936, 500), 5.0), ((590, 305), (903, 572), 5.8), ((525, 360), (862, 640), 6.1), ((460, 435), (808, 715), 6.1), ((400, 510), (755, 800), 5.7),
          ((352, 600), (700, 880), 5.0), ((332, 690), (600, 935), 4.2), ((340, 775), (500, 945), 3.0), ((355, 840), (430, 920), 1.6)],
    wing=dict(poly=[(795, 345), (782, 390), (740, 450), (690, 510), (640, 570), (560, 640), (470, 705), (400, 780), (300, 800), (285, 690), (345, 600), (395, 510), (455, 430), (535, 350), (610, 298), (700, 285), (770, 300)], h=0.65, soft=70, sharp=9),
    repaint=gyr_like_flying, thigh_grade=pale, head=dict(sp="gyr", at=(853, 129), pitch=9, scale=1.10, blend=(5.6, 9.4), X=GYR_X),
    closed=dict(wing="gyr", groups=[
        dict(feathers=[22, 21, 20, 19, 18, 17, 16], root=(440, 700, 3.6), tip=(140, 1105, 0.6), step=1.9, rise=0.22, width=3.0, face=((1, 0.3), (0.4, 1)), cross=0.9, over=-0.1, sag=0.1, **{"in": 0.38}, grade=browned)]),
    drape=dict(rows=[(25, 9, -72, 72, 7, 3.6), (28.5, 9.5, -80, 80, 7, 3.4), (31.5, 10, -80, 80, 7, 3.2), (33, 13, -50, 50, 5, 4.0), (34.5, 10, -70, 70, 6, 3.0), (36, 11, -55, 55, 5, 3.6), (31, 6, 112, 248, 7, 3.0), (34.5, 5.5, 118, 242, 6, 2.8)]), loose=dict(rows=6, per=9, L=2.6, **{"from": 3}),
    bank=F.gyr_bank, tail_from={k: "r3" for k in T6}, tail=dict(names=T6, spread=10, base=0.020, shorter=[0.0, 0.0, 0.01, 0.02, 0.04, 0.08], arch=-0.022, root=(405, 850), dip=63),
    eye=dict(at=(853, 129), r=0.72, iris=(0.13, 0.08, 0.05), pupil=0.50, limbus=0.98, rim=(0.70, 0.58, 0.16), skin=(0.50, 0.47, 0.34), half=(0.80, 0.70), thick=0.075, corner=1.1),
    contour=dict(size=[(5, 0.5), (10, 0.8), (16, 1.2), (42, 1.6)], shade=0.045, deep=5, soft=1.6, where=lambda B, rgb: smooth(6, 9, B.x[None]) * smooth(0.45, 0.65, lum(rgb))),
    foot=(0.74, 0.62, 0.20), claw=(0.07, 0.065, 0.06), feet=legs(0.3, -0.6, 2.0, 1.2, 5.6, -3.3, L=5.0, r=0.50, grip=0.55, toes=[(-28, 0.80, 3), (0, 1.0, 4), (28, 0.78, 2), (180, 0.60, 1)], claw=0.34),
    thigh=[((650, 765), (470, 830), 2.7, 3.0), ((646, 880), (478, 905), 2.6, 2.9), ((638, 980), (505, 985), 2.05, 2.5), ((630, 1040), (540, 1048), 1.5, 2.2), ((625, 1075), (568, 1084), 1.05, 2.05), ((618, 1094), (585, 1098), 0.7, 2.0)])


def lower(k, sink, **kw):
    """The same bird sitting: the body on the ground, no legs."""
    d = dict(BIRDS[k], sink=sink, **kw)
    d.pop("feet")
    d.pop("thigh", None)
    return d


BIRDS["gannet_sitting"] = lower("gannet_standing", 9.6, tail=dict(BIRDS["gannet_standing"]["tail"], dip=4))
BIRDS["kittiwake_sitting"] = lower("kittiwake_standing", 6.0)

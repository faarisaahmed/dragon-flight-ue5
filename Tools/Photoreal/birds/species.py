"""The birds themselves: proportions (cm, flying flat, +X to the bill), colours (sRGB) and which feather grows where.
Traced from the CC0 photographs listed in _refs/birds/SOURCES.txt; wing and tail feathers from the USFWS Feather Atlas scans."""
import numpy as np

import avian as A
import birds as G
import parts as B
from avian import smooth, fbm

CM = 0.01
ark = np.array
WHITE = (0.885, 0.880, 0.865)


def horn(col, tip=None, t=(0.7, 1.0), seed=1, rough=0.40, extra=None, streak=0.16):
    """Keratin: growth streaks along, fine rings across, scuffs; extra(c, h, r, p, a, side) paints the species' marks (side 0 ridge .. 1 cutting edge)."""
    col = ark(col, float)
    tp = col if tip is None else ark(tip, float)

    def fn(p, a, b):
        side = np.abs(b - 0.5) * 2
        n1, n2 = fbm(a * 6, b * 5, seed), fbm(a * 60, b * 30, seed + 1)
        st, gr = fbm(a * 5, b * 60, seed + 2), fbm(a * 50 + 1.4 * side, b * 3, seed + 3)
        k = smooth(*t, a + 0.10 * (n1 - 0.5))[..., None]
        c = (col * (1 - k) + tp * k) * (1 - 0.5 * streak + streak * st + 0.12 * gr - 0.06 + 0.14 * (n1 - 0.5))[..., None]
        nick = smooth(0.71, 0.79, fbm(a * 30, b * 15, seed + 4))
        c = c * (1 - 0.16 * nick)[..., None]
        h = 0.10 * n2 + 0.10 * gr + 0.12 * st - 0.10 * nick
        r = rough + 0.2 * (n2 - 0.5) + 0.12 * (n1 - 0.5)
        if extra:
            c, h, r = extra(c, h, r, p / CM, a, side)
        return np.clip(c, 0.008, 1), h, np.clip(r, 0.08, 1)
    return fn


def over(c, col, m):
    return c * (1 - m[..., None]) + ark(col, float) * m[..., None]


def bill2(pt, sh, bone, up, lo, fu, fl, size=(520, 330), n=(40, 25), power=(0.78, 0.9), deep=1.0, zc=0.0):
    """up, lo: (ridge, cutting edge, half widths) in cm."""
    c = lambda a: (ark(a, float) if np.ndim(a) == 1 else (ark(a, float) - [0, zc]) * [1, deep] + [0, zc]) * CM  # noqa: E731
    B.bill(pt, sh.put(*size), c(up[0]), c(up[1]), c(up[2]), fu, n=n[0], m=n[1], bone=bone, power=power)
    B.bill(pt, sh.put(size[0] * 3 // 4, size[1] * 2 // 3), c(lo[0]), c(lo[1]), c(lo[2]), fl, n=n[0] * 3 // 4, m=n[1] * 2 // 3 + 1, bone=bone, power=power)


def slit(a, side, x, y, w, h):
    return smooth(1.1, 0.8, np.sqrt(((a - x) / w) ** 2 + ((side - y) / h) ** 2))


def cells(**k):
    return lambda n: k.get(n, 170)


def webfoot(col, claw=(0.05, 0.05, 0.05), scale=1.0, webcol=None, leg=None):
    return dict(col=col, claw=claw, k=scale, web=webcol or col)


# ================================================================================================================ black-legged kittiwake

def trail(at, k, r, col, web=None, spread=(4, -24, 28), out=14, drop=0.0, claw=0.12, clawcol=(0.05, 0.05, 0.05)):
    """Feet stretched out behind a flying bird. at: ankle of the left foot (cm), k: middle toe (cm)."""
    import parts as B

    def f(pt, sh):
        lr, tr, cr, wr = sh.put(200, 120), sh.put(260, 160), sh.put(90, 54), sh.put(240, 150)
        c0 = ark(col, float)
        skin = lambda u, v, p: np.broadcast_to(c0, u.shape + (3,)) * (0.85 + 0.25 * fbm(u * 6, v * 4, 78))[..., None]  # noqa: E731
        for b, sg in (("l", 1), ("r", -1)):
            a = ark([at[0], at[1] * sg, at[2]])
            B.leg(pt, lr, ark([a + [k * 0.9, -0.05 * k * sg, 0.25 * k], a + [k * 0.4, 0, 0.10 * k], a]) * CM, r * CM, r * 1.05 * CM, skin, bone="foot_" + b, count=9, n=9, m=9)
            tl = []
            for i, dg in enumerate(spread):
                g = np.radians(dg + out) * sg
                d = ark([-np.cos(g), np.sin(g), -drop])
                t = ark([0, 0.35, 0.7, 1.0])[:, None] * k * (1.0, 0.82, 0.92)[i]
                P = a + d * t + ark([0, 0, 1.0]) * (0.10 * k * np.sin(np.pi * t / t[-1]))
                tl.append(P * CM)
                B.toe(pt, tr, P * CM, r * 0.85 * CM, r * 0.62 * CM, skin, bone="foot_" + b, joints=3, count=10, n=11, m=9)
                B.claw(pt, cr, P[-1] * CM, d + [0, 0, 0.1], ark([0, 0, -1.0]), claw * k * CM, 0.05 * k * CM, clawcol, bone="foot_" + b, n=7, m=7)
            if web is not None:
                wb = lambda u, v, p: np.broadcast_to(ark(web, float), u.shape + (3,))  # noqa: E731
                B.web(pt, wr, tl[1], tl[0], wb, bone="foot_" + b, sag=0.30, n=8, m=6, thick=0.006 * k * CM, rough=0.42)
                B.web(pt, wr, tl[0], tl[2], wb, bone="foot_" + b, sag=0.30, n=8, m=6, thick=0.006 * k * CM, rough=0.42)
    return f


GREY = ark((0.545, 0.570, 0.605))


def kitti_prim(c, v, x, i):
    """The scan's own black tips and white tongues, on the live bird's grey."""
    l = c.mean(-1)
    ink = smooth(0.50, 0.28, l)[..., None]
    pale = smooth(0.60, 0.95, v)[..., None] * 0.18 + smooth(-0.1, 0.7, x)[..., None] * 0.05
    g = GREY * [1.03, 1.03, 1.02] * (1 - pale) + ark((0.79, 0.80, 0.815)) * pale
    return g * (0.86 + 0.18 * (l / 0.72))[..., None] * (1 - ink) + ark((0.200, 0.195, 0.200)) * (0.8 + 0.6 * l)[..., None] * ink


def kitti_sec(c, v, x, i):
    w = smooth(0.80, 0.90, v + 0.10 * x)[..., None]
    return GREY * 1.05 * (0.92 + 0.15 * c.mean(-1, keepdims=True) / 0.75) * (1 - w) + ark(WHITE) * w


def kitti_bank(m):
    m.plain("w", WHITE, 0.60, 8, soft=0.9, prof="mix")
    m.plain("wf", WHITE, 0.42, 5, soft=0.8, prof="lan", H=240)
    m.plain("wc", WHITE, 0.48, 5, soft=0.35)
    m.plain("g", GREY, 0.62, 7, soft=0.18, fringe=(GREY * 1.10, 0.03), H=420)
    m.plain("gl", GREY, 0.70, 5, soft=0.3, fringe=(GREY * 1.07, 0.03))
    m.plain("gc", GREY, 0.48, 6, soft=0.08, H=440, fringe=(GREY * 1.12, 0.02))
    m.plain("gt", GREY * 1.02, 0.50, 5, soft=0.10, H=440, fringe=((0.90, 0.90, 0.90), 0.13))
    m.plain("eg", (0.62, 0.62, 0.63), 0.42, 4, soft=0.8, prof="lan", H=220)
    m.wing("BLKI_primary_adult", "BLKI_secondary_adult", "BLKI_tail_adult", nt=6, rp=kitti_prim, rs=kitti_sec,
           rt=lambda c, v, x, i: np.clip(ark(WHITE) * (0.90 + 0.12 * c.mean(-1, keepdims=True) / 0.85), 0, 1), kp=1.02, ks=1.0)


def kitti_kinds(X, aq, u, de, rel):
    k = np.full(len(X), "w", dtype=object)
    k[(X > -9.5) & (X < 6.2) & (aq < 1.62)] = "g"
    k[(X <= -9.5) & (aq < 1.6)] = "wc"
    k[(X <= -9.5) & (aq >= 1.6)] = "wc"
    k[X > 8.6] = "wf"
    k[(A.bump(rel, (1.35, 0, 0.0), (0.7, 3, 0.55)) > 0.45) & (u < 0.6)] = "eg"
    return k


def kitti_bill(pt, sh, bone):
    Y, T = (0.80, 0.705, 0.27), (0.80, 0.77, 0.50)

    def up(c, h, r, p, a, side):
        g = smooth(0.18, 0.0, a) * smooth(0.55, 1.0, side)
        c = over(c, (0.78, 0.28, 0.08), g * 0.85)
        n = slit(a, side, 0.42, 0.66, 0.070, 0.045)
        c = over(c, (0.16, 0.12, 0.04), n * 0.8)
        c = over(c, (0.62, 0.62, 0.28), smooth(0.35, 0.0, a) * smooth(0.6, 0.1, side) * 0.55)
        return c, h - 0.7 * n + 0.25 * np.exp(-((side - 0.52) / 0.05) ** 2) * smooth(0.6, 0.3, a), r

    def lo(c, h, r, p, a, side):
        return over(c, (0.80, 0.30, 0.10), smooth(0.25, 0.0, a) * smooth(0.5, 1.0, side) * 0.8), h, r
    bill2(pt, sh, bone, ([(13.75, 1.98), (14.8, 1.98), (15.8, 1.86), (16.7, 1.52), (17.3, 1.08), (17.62, 0.62)], [(13.2, 0.98), (14.6, 1.02), (15.6, 1.02), (16.5, 0.92), (17.1, 0.75), (17.6, 0.58)], [0.62, 0.52, 0.42, 0.30, 0.17, 0.03]),
          ([(13.3, 0.12), (14.5, 0.22), (15.5, 0.14), (16.2, 0.30), (16.9, 0.62)], [(13.2, 0.98), (14.6, 1.02), (15.6, 1.00), (16.4, 0.90), (16.95, 0.74)], [0.56, 0.45, 0.34, 0.22, 0.04]),
          horn(Y, T, (0.75, 1.0), 3, 0.36, up), horn(Y, T, (0.8, 1.0), 9, 0.38, lo), deep=0.74, zc=1.0)


_z = [(0.0, 0.012), (0.12, 0.024), (0.225, 0.030), (0.32, 0.028), (0.50, 0.020)]
KITTI = dict(
    id="kittiwake", seed=21, bank=kitti_bank, kinds=kitti_kinds, soft=("w", "wf"), skin=WHITE, headx=8.6, scale=0.62, bill=kitti_bill, trans=0.75, thin=("gc", "gt", "wc", "w", "gl"),
    eye=dict(at=(12.25, 1.95), r=0.46, iris=(0.085, 0.055, 0.040), pupil=0.55, rim=(0.42, 0.11, 0.055), skin=(0.30, 0.285, 0.285), open=(57, 46, 48), share=0.10, reach=1.18, dent=(0.26, 0.16, 0.06, 0.12)),
    space=[(-20, 8, 4.6), (-10, 7.4, 3.6), (0, 6.6, 2.9), (6, 5.0, 2.7), (9, 3.3, 2.6), (12, 2.2, 2.6), (14.2, 1.3, 2.8)],
    metres=dict(w=.016, wf=.007, wc=.022, g=.022, gl=.013, gc=.032, gt=.045, eg=.005), cell=cells(w=150, wf=110, wc=210, g=250, gl=170, gc=270, gt=270, eg=90),
    arm_kind=lambda y, c, up, u: np.where(up, np.where(c > 0.5, "gc", "gl"), "w").astype(object),
    wing_cards=dict(pc="gc", gc="gc", mc="gc", al="gc", upc="wc", ugc="wc", umc="wc"),
    fly=dict(
        stations=[((-20, .55), (-20, 0.0), 1.5), ((-14, 1.0), (-14, -1.0), 1.8), ((-10.5, 1.6), (-10.5, -1.9), 2.4), ((-6, 2.45), (-6, -3.1), 3.4), ((-1, 2.9), (-1, -3.7), 4.0), ((3, 3.0), (3, -3.5), 3.9),
                  ((6.5, 2.85), (6.5, -2.6), 3.1), ((8.8, 3.1), (8.9, -1.75), 2.45), ((10.6, 3.42), (10.9, -1.15), 2.18, .5, 2.2, 2.1), ((12.2, 3.30), (12.5, -0.62), 1.92, .48, 2.2, 2.1), ((13.3, 2.68), (13.5, -0.18), 1.42, .47, 2.1, 2.1),
                  ((14.0, 2.10), (14.0, 0.10), 0.80, .47, 2.1, 2.1)],
        X=dict(tail_02=-0.155, tail_01=-0.095, chest=0.0, neck=0.065, head=0.092, w=0.012), J=dict(root=(0.022, 0.055), elbow=0.12, wrist=0.225, prim=0.325, w=0.015),
        arm=[(0.012, 0.050, 0.085, 0.012, 0.011, 0.012), (0.045, 0.054, 0.074, 0.018, 0.0095, 0.009), (0.085, 0.058, 0.066, 0.022, 0.0078, 0.007), (0.12, 0.063, 0.060, 0.0245, 0.0068, 0.0055), (0.17, 0.073, 0.054, 0.028, 0.006, 0.0045),
             (0.215, 0.080, 0.050, 0.030, 0.0052, 0.004), (0.235, 0.078, 0.045, 0.0302, 0.0046, 0.0036), (0.265, 0.064, 0.036, 0.0298, 0.0036, 0.0028), (0.295, 0.043, 0.024, 0.029, 0.0026, 0.002), (0.318, 0.024, 0.013, 0.028, 0.0014, 0.0011)],
        fan=[(0.03, 0), (0.12, 3), (0.19, 11), (0.225, 22), (0.24, 31), (0.265, 45), (0.285, 57), (0.305, 66), (0.32, 69)], zline=_z, camber=0.045,
        arm_cov=([7.0, 6.0, 4.4], [1.0, 1.7, 2.6], 0.62), wrist_y=0.226, prim_y=(0.234, 0.306), nsec=15, k=0.62, tail=(-0.098, 0.45, 1.8, 14, [0.02, 0.02, 0.01, 0.0, 0.0, 0.01])),
    rig=G.rig("Kittiwake", (0.03, 0.045, 0.03), (0.036, 0.12, 0.030), (0.055, 0.225, 0.033), (0.012, 0.325, 0.031), (-0.045, 0.495, 0.024), (-6, 0, 6.5, 9.2, 17.6, -9.5, -15.5, -22.5)))


# ======================================================================================================================= northern gannet

INK = ark((0.215, 0.200, 0.190))
BUFF = [ark((0.92, 0.87, 0.77)), ark((0.915, 0.815, 0.64)), ark((0.90, 0.755, 0.52))]


def gannet_bank(m):
    m.plain("w", WHITE, 0.60, 8, soft=0.75, prof="mix")
    m.plain("wm", WHITE, 0.62, 6, soft=0.25, H=420, fringe=((0.955, 0.95, 0.94), 0.03), root=(0.80, 0.80, 0.79))
    m.plain("wl", WHITE, 0.70, 5, soft=0.3)
    m.plain("wc", WHITE, 0.48, 6, soft=0.12, H=440, root=(0.80, 0.80, 0.79))
    m.plain("wf", WHITE, 0.42, 4, soft=0.75, prof="lan", H=240)
    for i, b in enumerate(BUFF):
        m.plain(f"b{i}", b, 0.42, 4, soft=0.75, prof="lan", H=240, vary=0.025)
    m.plain("k", INK, 0.46, 5, soft=0.10, H=440, fringe=(INK * 1.7, 0.03), rough=0.62)
    ink = lambda c, v, x, i: np.clip(INK * (0.55 + 1.1 * c.mean(-1, keepdims=True) / 0.35) * (1 + 0.5 * smooth(0.30, 0.0, v)[..., None]), 0, 0.42)  # noqa: E731
    wht = lambda c, v, x, i: np.clip(ark(WHITE) * (0.965 + 0.10 * (c.mean(-1, keepdims=True) - c.mean())), 0, 0.96)  # noqa: E731
    m.wing("NOGA_primary_subad", "NOGA_secondary_subad", "NOGA_tail_subad", nt=6, rp=ink, rs=wht, rt=wht, kp=1.02, ks=1.12, kt=1.0)


def gannet_kinds(X, aq, u, de, rel):
    k = np.full(len(X), "w", dtype=object)
    k[(X < 15) & (aq < 1.55)] = "wm"
    k[X <= -18] = "wc"
    v = smooth(16.5, 28.5, X) + 0.18 * np.cos(aq) + (u - 0.5) * 0.30 - 0.45 * smooth(2.3, 3.0, aq) * smooth(24, 33, X) - 0.75 * smooth(1.5, 4.0, rel[:, 0] + 0.6 * np.maximum(-rel[:, 2], 0))
    k[X > 17] = "wf"
    k[(X > 17) & (v > 0.24)] = "b0"
    k[(X > 17) & (v > 0.52)] = "b1"
    k[(X > 17) & (v > 0.86)] = "b2"
    return k


def gannet_bare(rel, p):
    """The black skin of lores and gape, and the line back along the cheek."""
    x, z = rel[..., 0], rel[..., 2]
    lore = smooth(0.35, 0.05, np.abs(z + 0.42 * x * 0.55 + 0.05) - 0.42 * smooth(4.6, 1.2, x) * smooth(0.4, 1.3, x)) * smooth(0.3, 0.9, x)
    gz = -2.35 + 0.10 * (x + 3)
    line = smooth(0.34, 0.16, np.abs(z - gz) / (0.35 + 0.75 * smooth(-3.6, 1.0, x))) * smooth(-4.0, -3.2, x)
    return np.maximum(lore, line)


def gannet_bill(pt, sh, bone):
    BL, T = (0.63, 0.675, 0.70), (0.72, 0.74, 0.72)

    def up(c, h, r, p, a, side):
        # the groove that runs the bill's length, the hinge lines, the black along the edge
        g = np.exp(-((side - (0.66 - 0.05 * a)) / (0.020 + 0.012 * (1 - a))) ** 2) * smooth(0.97, 0.80, a)
        f = np.exp(-((a - 0.055 - 0.05 * side) / 0.012) ** 2)
        e = smooth(0.93, 0.985, side) * smooth(0.95, 0.6, a)
        saw = np.sign(np.sin(a * 520)) * smooth(0.96, 1.0, side) * smooth(0.45, 0.6, a) * 0.1
        m = np.clip(0.93 * g + 0.75 * e + smooth(0.07, 0.01, a), 0, 1)
        c = over(c, (0.045, 0.05, 0.06), m)
        c = over(c, (0.80, 0.83, 0.84), 0.35 * np.exp(-((side - 0.55) / 0.05) ** 2))
        return c, h - 0.9 * g - 0.3 * f + saw, r + 0.1 * m

    def lo(c, h, r, p, a, side):
        g = np.exp(-((side - 0.56) / 0.030) ** 2) * smooth(0.55, 0.25, a)
        e = smooth(0.90, 0.98, side) * smooth(0.95, 0.6, a)
        m = np.clip(0.9 * g + 0.8 * e + smooth(0.09, 0.02, a + 0.10 * (side - 0.5)), 0, 1)
        return over(c, (0.045, 0.05, 0.06), m), h - 0.6 * g, r
    bill2(pt, sh, bone, ([(35.0, 3.42), (37.6, 2.98), (40.4, 2.38), (43.0, 1.68), (45.0, 0.98), (46.1, 0.22)], [(34.0, 1.12), (37.2, 1.16), (40.2, 0.98), (42.9, 0.72), (44.8, 0.45), (46.0, 0.12)], [1.42, 1.12, 0.84, 0.58, 0.34, 0.04]),
          ([(33.6, -0.62), (36.8, -0.42), (39.8, -0.18), (42.4, 0.02), (45.2, 0.16)], [(34.0, 1.10), (37.2, 1.13), (40.2, 0.95), (42.9, 0.68), (45.4, 0.34)], [1.30, 1.02, 0.76, 0.50, 0.05]),
          horn(BL, T, (0.75, 1.0), 13, 0.42, up, 0.12), horn(BL, T, (0.8, 1.0), 19, 0.42, lo, 0.12), size=(820, 380), n=(48, 27), power=(0.72, 0.85))


GANNET = dict(
    id="gannet", seed=31, bank=gannet_bank, kinds=gannet_kinds, soft=("w", "wf"), skin=WHITE, headx=20, scale=1.25, bill=gannet_bill, trans=0.65, thin=("wc", "wl", "w", "wm"),
    bare=[(gannet_bare, (0.045, 0.047, 0.055))],
    eye=dict(at=(32.55, 2.35), r=0.72, iris=(0.70, 0.765, 0.79), pupil=0.36, rim=(0.36, 0.55, 0.70), skin=(0.12, 0.17, 0.22), open=(60, 52, 54), share=0.42, reach=1.35, dent=(0.22, 0.20, 0.04, 0.16), axis=(0.36, 0.925, -0.05)),
    space=[(-36, 15, 4.4), (-20, 13, 3.6), (-4, 12, 2.9), (12, 9.5, 2.7), (19, 6.0, 2.6), (27, 3.9, 2.6), (33, 2.6, 2.6), (36.4, 1.9, 2.8)],
    metres=dict(w=.03, wm=.036, wl=.022, wc=.055, wf=.012, b0=.012, b1=.012, b2=.012, k=.07), cell=cells(w=170, wm=250, wl=180, wc=280, wf=120, b0=120, b1=120, b2=120, k=280),
    arm_kind=lambda y, c, up, u: np.where(y > np.where(up, 0.525, 0.540) + 0.055 * (0.5 - c) + 0.028 * (u - 0.5), "k", np.where(up, np.where(c > 0.5, "wm", "wl"), "w")).astype(object),
    wing_cards=dict(pc="k", gc="wc", mc="wm", al="k", upc="k", ugc="wc", umc="wc"),
    fly=dict(
        stations=[((-36, 1.2), (-36, 0.1), 2.3), ((-27, 2.0), (-27, -1.8), 3.0), ((-19, 3.2), (-19, -4.0), 4.6), ((-10, 4.8), (-10, -6.2), 6.5), ((0, 5.7), (0, -7.4), 7.8), ((8, 5.9), (8, -7.1), 7.5), ((14, 5.4), (14.2, -5.7), 6.0),
                  ((19, 4.75), (19.4, -4.1), 4.5), ((23.5, 4.55), (24, -2.95), 3.65), ((27.6, 4.95), (28.2, -2.45), 3.42, .5, 2.2, 2.1), ((31, 5.10), (31.4, -1.95), 3.18, .5, 2.2, 2.1), ((33.6, 4.50), (33.8, -1.25), 2.55, .5, 2.1, 2.1),
                  ((35.4, 3.65), (35.2, -0.55), 1.75, .5, 2.1, 2.1)],
        X=dict(tail_02=-0.36, tail_01=-0.21, chest=0.0, neck=0.14, head=0.255, w=0.03), J=dict(root=(0.045, 0.11), elbow=0.27, wrist=0.475, prim=0.655, w=0.028),
        arm=[(0.025, 0.105, 0.155, 0.018, 0.021, 0.020), (0.08, 0.108, 0.135, 0.030, 0.0175, 0.016), (0.17, 0.112, 0.112, 0.037, 0.0135, 0.0115), (0.27, 0.120, 0.098, 0.043, 0.0118, 0.0088), (0.37, 0.136, 0.088, 0.047, 0.0102, 0.0074),
             (0.455, 0.150, 0.082, 0.050, 0.0092, 0.0064), (0.49, 0.147, 0.074, 0.0505, 0.0082, 0.0058), (0.545, 0.122, 0.058, 0.050, 0.0064, 0.0045), (0.60, 0.085, 0.038, 0.049, 0.0045, 0.0032), (0.645, 0.050, 0.020, 0.047, 0.0024, 0.0018)],
        fan=[(0.06, 0), (0.27, 3), (0.40, 9), (0.475, 20), (0.50, 30), (0.545, 44), (0.585, 56), (0.62, 65), (0.66, 69)], zline=[(0.0, 0.018), (0.27, 0.043), (0.475, 0.0505), (0.65, 0.047), (0.90, 0.034)], camber=0.045,
        arm_cov=([11.5, 10.5, 7.5], [1.7, 3.0, 4.6], 0.60), wrist_y=0.478, prim_y=(0.492, 0.622), nsec=27, k=1.0, root_share=0.32, tail=(-0.235, 0.9, 2.6, 13, [-0.34, -0.18, -0.02, 0.10, 0.20, 0.28])),
    rig=G.rig("Gannet", (0.06, 0.08, 0.035), (0.068, 0.27, 0.048), (0.105, 0.475, 0.055), (0.035, 0.655, 0.052), (-0.06, 0.895, 0.038), (-12, 0, 14, 25.5, 46, -21, -36, -49)))


# ------------------------------------------------------------------------------------------------------------------------- on their feet

KITTI["stand"] = dict(
    wing=dict(k=0.62, wrist=(6.6, 0.2), tip=(-24.2, 0.9), low=[(7.4, 0.9), (6.6, -1.1), (3.6, -2.0), (0, -2.1), (-4.5, -1.6), (-9, -0.8), (-13.5, -0.2)], bulge=(6.5, 7, 6, 5, 4.2, 3.4, 2.6, 2), end=-14.0,
              cov=[(0.0, 5.4, 2.6), (0.25, 7.5, 2.6), (0.45, 10, 2.7), (0.7, 13, 2.6)], cov_kind=lambda t, aq, d, u: np.where(t > 0.30, "gc", "gl").astype(object),
              scap=[(-0.02, 6.5, 2.7), (0.3, 9.5, 2.8), (0.6, 13, 2.7)], scap_kind=lambda t, aq, d, u: np.where(t > 0.50, "gt", "g").astype(object),
              sec=0.73, gc_kind="gc", t_kind="gt", pc_kind="gc", tert=((0.74, 0.09, 0.30), (0.70, 0.12, 0.28), (0.64, 0.145, 0.26), (0.57, 0.165, 0.24), (0.50, 0.18, 0.22)), tip_y=(1.1, 2.0, 2.6), hackle=(7.3, 8.8, "wf")),
    leg=dict(x=-0.5, h=2.9, lean=0.2, y=1.45, r=0.23, k=3.6, col=(0.085, 0.080, 0.080), web=(0.075, 0.070, 0.070), claw=0.10, hind=0.0, thigh=0.75, count=12))
KITTI["modes"] = dict(
    standing=dict(pitch=[(-22, 26), (-8, 34), (2, 44), (6, 64), (9, 66), (10.6, 24), (12, -4), (14, -6)], stretch=[(5, 1), (7, 1.35), (9.5, 1.35), (11, 1)], fat=[(-10, 1, 1), (0, 1.12, 1.04), (8, 1.15, 1.06), (11, 1, 1)]),
    sitting=dict(pitch=[(-22, 12), (-8, 10), (2, 14), (6, 48), (9, 55), (10.6, 20), (12, -3), (14, -5)], stretch=[(5, 1), (7, 1.1), (9.5, 1.1), (11, 1)], fat=[(-12, 1, 1), (-4, 1.15, 1.12), (4, 1.2, 1.12), (9, 1.1, 1.05), (11, 1, 1)], leg=None, sink=0.5, yaw=24))

GANNET["stand"] = dict(
    wing=dict(k=1.0, wrist=(15.5, 0.0), tip=(-35.5, 1.6), low=[(17, 1.4), (15.5, -2.2), (9, -4.0), (1, -4.1), (-8, -3.1), (-17, -1.6), (-25, -0.4)], bulge=(12, 13, 11, 9.5, 8, 6, 4.5, 3), end=-25,
              cov=[(0.0, 9.5, 2.6), (0.25, 13, 2.6), (0.45, 17, 2.7), (0.7, 22, 2.6)], cov_kind=lambda t, aq, d, u: np.where(t > 0.28, "wc", "wl").astype(object),
              scap=[(-0.02, 11, 2.7), (0.3, 16, 2.8), (0.6, 22, 2.7)], scap_kind=lambda t, aq, d, u: np.full(len(t), "wm", dtype=object),
              sec=0.60, gc_kind="wc", t_kind="wc", pc_kind=None, tip_y=(1.6, 3.4, 4.6), hackle=(13.5, 17.5, "w")),
    leg=dict(x=-3, h=5.2, lean=0.4, y=3.1, r=0.55, k=8.6, col=(0.115, 0.115, 0.110), web=(0.10, 0.10, 0.098), line=(0.44, 0.58, 0.38), claw=0.10, hind=0.38, thigh=1.5, count=16))
GANNET["modes"] = dict(
    standing=dict(pitch=[(-49, 12), (-20, 28), (0, 40), (12, 54), (20, 78), (27, 66), (30.2, 12), (33, -16), (37, -18)], stretch=[(13, 1), (18, 1.25), (26, 1.25), (29, 1)], fat=[(-15, 1, 1), (0, 1.08, 1.02), (10, 1.08, 1.02), (18, 1, 1)], yaw=-14),
    sitting=dict(pitch=[(-49, 4), (-20, 4), (0, 6), (12, 30), (20, 74), (27, 66), (30.2, 14), (33, -12), (37, -14)], stretch=[(13, 1), (18, 1.0), (26, 1.0), (29, 1)], fat=[(-20, 1, 1), (-6, 1.10, 1.12), (6, 1.10, 1.10), (18, 1, 1)], leg=None, sink=1.0, yaw=30))


# ======================================================================================================================= Atlantic puffin

PBLK, PFACE = ark((0.200, 0.192, 0.196)), ark((0.765, 0.765, 0.760))


def puffin_bank(m):
    m.plain("w", WHITE, 0.60, 7, soft=0.85, prof="mix")
    m.plain("k", PBLK * 0.92, 0.62, 7, soft=0.30, fringe=(PBLK * 2.1, 0.08), rough=0.52, H=380, vary=0.16)
    m.plain("kf", PBLK * 0.95, 0.42, 7, soft=0.70, prof="lan", H=240, rough=0.58, vary=0.18, shaft=PBLK * 2.0)
    m.plain("kc", PBLK * 0.95, 0.50, 6, soft=0.10, fringe=(PBLK * 2.1, 0.05), rough=0.50, H=400, vary=0.14)
    m.plain("f", PFACE, 0.36, 6, soft=0.85, prof="lan", H=240, vary=0.02)
    m.plain("fg", (0.60, 0.60, 0.605), 0.36, 4, soft=0.85, prof="lan", H=240)
    m.plain("ug", (0.42, 0.40, 0.39), 0.50, 4, soft=0.3)
    dk = lambda c, v, x, i: np.clip(ark(PBLK) * (0.75 + 0.75 * c.mean(-1, keepdims=True) / 0.30), 0, 0.42)  # noqa: E731
    m.wing("ATPU_primary_adult", "ATPU_secondary_adult", "ATPU_tail_adult", nt=8, rp=dk, rs=dk, rt=dk, kp=1.10, ks=1.05, kt=1.0)


def puffin_kinds(X, aq, u, de, rel):
    k = np.full(len(X), "w", dtype=object)
    k[(X < 5.6) & (aq < 1.55)] = "k"
    k[(X >= 1.2) & (X < 5.6) & (aq < 1.86)] = "k"
    neck = (X > 4.6 + 0.9 * np.cos(aq)) & (X < 9.6)
    k[neck] = "kf"
    k[X >= 7.6] = "kf"
    x, z, y = rel[:, 0], rel[:, 2], rel[:, 1]
    r = np.sqrt(((x + 1.0) / np.where(x > -1.0, 9.0, 5.6)) ** 2 + ((z + 0.9) / np.where(z > -0.9, 3.7, 4.9)) ** 2)      # the pale mask
    face = (r < 1.0) & (X > 7.0) & (aq > 0.42) & (aq < 2.95)
    k[face] = "f"
    crease = np.abs(z - 0.15 + 0.16 * (x + 1)) < 0.34 
    k[face & crease & (x < -1.0) & (u < 0.75)] = "fg"
    k[face & (r > 0.86) & (u < 0.5)] = "fg"
    k[(X < -8.5) & (aq > 1.55)] = "w"
    k[(X < -8.5) & (aq < 1.5)] = "k"
    return k


def puffin_bill(pt, sh, bone):
    """Slate base, cream ridge, orange-red outer half cut by two or three curved grooves, yellow rosette at the gape."""
    SL, CR, RD = ark((0.285, 0.31, 0.345)), ark((0.80, 0.73, 0.50)), ark((0.79, 0.235, 0.085))

    def paint(lower):
        def ex(c, h, r, p, a, side):
            q = a + 0.10 * (0.5 - side) ** 2 * 4 * (1 if not lower else 0.6) + (0.10 * side if not lower else 0.02)
            wob = 0.012 * (fbm(side * 6, a * 3, 41 + lower) - 0.5)
            q = q + wob
            n1 = fbm(a * 5, side * 30, 45)
            ridge = smooth(0.030, 0.055, q) * smooth(0.145, 0.115, q)
            slate = smooth(0.12, 0.145, q) * smooth(0.47, 0.44, q)
            cream2 = smooth(0.44, 0.47, q) * smooth(0.535, 0.515, q)
            red = smooth(0.515, 0.54, q)
            c = np.broadcast_to(CR, c.shape) * (0.86 + 0.20 * n1)[..., None]
            c = over(c, SL * 1.0, slate)
            c = over(c, CR * [1.0, 0.94, 0.85], cream2)
            c = c * (1 - red[..., None]) + (RD * (0.84 + 0.28 * n1)[..., None]) * red[..., None]
            g = np.exp(-((q - 0.665) / 0.012) ** 2) + np.exp(-((q - 0.79) / 0.012) ** 2) + 0.8 * np.exp(-((q - 0.895) / 0.010) ** 2)
            g = g * smooth(0.04, 0.15, side) * (1 if not lower else 0.9)
            c = over(c, (0.86, 0.60, 0.36), np.clip(g, 0, 1) * 0.55)
            c = over(c, (0.85, 0.52, 0.26), smooth(0.93, 1.0, side) * red * 0.6)
            h = h - 0.55 * g + 0.55 * ridge - 0.25 * np.exp(-((q - 0.135) / 0.01) ** 2) - 0.2 * np.exp(-((q - 0.53) / 0.01) ** 2)
            if not lower:
                nst = slit(a, side, 0.21, 0.86, 0.075, 0.035)
                c = over(c, (0.02, 0.02, 0.025), nst)
                h = h - 0.4 * nst
            return c, h, r + 0.05 * slate
        return ex
    bill2(pt, sh, bone, ([(11.75, 2.72), (12.5, 2.72), (13.4, 2.42), (14.2, 1.82), (14.85, 0.98), (15.30, -0.10)], [(11.5, 0.02), (12.4, 0.10), (13.3, 0.06), (14.1, -0.02), (14.7, -0.10), (15.24, -0.34)], [0.98, 0.72, 0.52, 0.37, 0.24, 0.05]),
          ([(11.75, -1.62), (12.5, -1.72), (13.3, -1.52), (14.1, -1.08), (14.9, -0.42)], [(11.5, 0.0), (12.4, 0.08), (13.3, 0.04), (14.1, -0.04), (14.95, -0.20)], [0.82, 0.62, 0.44, 0.29, 0.05]),
          horn((0.5, 0.5, 0.5), None, seed=51, rough=0.36, extra=paint(0)), horn((0.5, 0.5, 0.5), None, seed=57, rough=0.38, extra=paint(1)), size=(620, 460), n=(38, 25), power=(0.80, 0.80))
    # the folded yellow skin at the corner of the mouth
    rc = sh.put(120, 100)
    T, R_ = np.meshgrid(np.linspace(0, A.TAU, 25), np.linspace(0, 1, 9), indexing="ij")
    for sg in (1, -1):
        c = ark([11.86, sg * 1.02, -0.04])
        n = ark([0.35, sg * 0.93, -0.05])
        n = n / np.linalg.norm(n)
        a1 = ark([0.10, 0, 0.995])
        a2 = np.cross(n, a1)
        puck = np.where(R_ < 0.8, 0.10 + 0.13 * np.sin(R_ / 0.8 * np.pi) * (1 + 0.35 * np.cos(9 * T)), 0.10 * (1 - R_) / 0.2 - 0.05)
        P = c + (np.cos(T) * R_ * 0.44)[..., None] * a1 + (np.sin(T) * R_ * 0.27)[..., None] * a2 + (puck * 1.15)[..., None] * n
        pt.grid(P * CM, rc, lambda p, x, y: (ark((0.90, 0.56, 0.09)) * (0.72 + 0.45 * fbm(x * 24, y * 4, 61))[..., None] * (1 - 0.6 * np.exp(-(y / 0.13) ** 2))[..., None], 0.2 * fbm(x * 24, y * 5, 62), 0.45 + 0 * x),
                bone, normals=np.broadcast_to(n, P.shape))
    # the little horny plates above and below the eye come with the eye itself


def puffin_eye_bare(rel, p):
    x, z = rel[..., 0], rel[..., 2]
    up = smooth(0.25, 0.0, np.abs(x + 0.05) - 0.62 * np.clip((2.45 - z) / 1.6, 0, 1)) * smooth(0.6, 0.9, z) * smooth(2.5, 2.3, z)
    dn = smooth(0.18, 0.0, np.abs(z + 1.22) - 0.26) * smooth(1.15, 0.95, np.abs(x + 0.05))
    return np.maximum(up, dn)


PUFFIN = dict(
    id="puffin", seed=41, relief=1.7, fly_feet=trail((-9.6, 1.9, -1.7), 4.0, 0.30, (0.80, 0.24, 0.06), (0.78, 0.22, 0.07), out=22, drop=0.10), bank=puffin_bank, kinds=puffin_kinds, soft=("w", "f", "fg", "kf"), skin=(0.42, 0.42, 0.42), headx=7.4, scale=0.50, bill=puffin_bill, trans=0.35, thin=("ug",),
    bare=[(puffin_eye_bare, (0.23, 0.25, 0.29))],
    eye=dict(at=(10.15, 1.42), r=0.40, iris=(0.16, 0.10, 0.075), pupil=0.55, rim=(0.72, 0.16, 0.06), skin=(0.74, 0.74, 0.735), open=(58, 50, 50), share=0.34, reach=1.30, dent=(0.14, 0.10, 0.05, 0.05)),
    space=[(-12, 6.4, 4.2), (-6, 6.0, 3.4), (1, 5.6, 2.9), (5, 4.0, 2.6), (8, 2.4, 2.2), (10.5, 1.8, 2.3), (12.2, 1.4, 2.6)],
    metres=dict(w=.014, k=.017, kf=.007, kc=.024, f=.0055, fg=.0055, ug=.016), cell=cells(w=150, k=210, kf=110, kc=230, f=100, fg=100, ug=190),
    arm_kind=lambda y, c, up, u: np.where(up, np.where(c > 0.5, "kc", "k"), "ug").astype(object),
    wing_cards=dict(pc="kc", gc="kc", mc="kc", al="kc", upc="ug", ugc="ug", umc="ug"),
    fly=dict(
        stations=[((-12, .75), (-12, 0.0), 1.2), ((-9.3, 1.5), (-9.3, -1.5), 2.2), ((-6, 2.55), (-6, -3.1), 3.6), ((-1.5, 3.4), (-1.5, -4.2), 4.55), ((3, 3.35), (3, -4.0), 4.45), ((5.8, 2.75), (6, -3.1), 3.55), ((7.6, 2.62), (8.1, -2.40), 2.75, .5, 2.1, 2.1),
                  ((9.4, 3.52), (9.8, -2.05), 2.62, .47, 2.2, 2.1), ((10.7, 3.35), (11.0, -1.75), 2.12, .46, 2.2, 2.1), ((11.6, 2.72), (11.6, -1.50), 1.42, .47, 2.1, 2.1), ((12.05, 2.35), (12.0, -1.25), 0.86, .47, 2.1, 2.1)],
        X=dict(tail_02=-0.115, tail_01=-0.085, chest=0.0, neck=0.05, head=0.075, w=0.010), J=dict(root=(0.028, 0.052), elbow=0.080, wrist=0.130, prim=0.180, w=0.009),
        arm=[(0.020, 0.040, 0.056, 0.014, 0.010, 0.010), (0.045, 0.042, 0.047, 0.019, 0.0072, 0.0068), (0.080, 0.046, 0.040, 0.021, 0.0058, 0.0048), (0.105, 0.050, 0.036, 0.0215, 0.005, 0.004), (0.128, 0.052, 0.033, 0.0215, 0.0045, 0.0034),
             (0.142, 0.047, 0.028, 0.0212, 0.0038, 0.0028), (0.160, 0.036, 0.020, 0.0205, 0.0028, 0.002), (0.176, 0.024, 0.012, 0.0195, 0.0014, 0.001)],
        fan=[(0.03, 0), (0.08, 4), (0.115, 12), (0.13, 24), (0.140, 34), (0.150, 46), (0.160, 56), (0.170, 64), (0.18, 67)], zline=[(0.0, 0.013), (0.13, 0.021), (0.18, 0.019), (0.28, 0.012)], camber=0.05,
        arm_cov=([5.0, 4.6, 3.6], [0.8, 1.3, 1.9], 0.60), wrist_y=0.131, prim_y=(0.136, 0.170), nsec=14, k=0.38, root_share=0.40, tail=(-0.085, 0.45, 1.3, 16, [0, 0, .02, .02, .03, .04, .06, .10])),
    stand=dict(
        wing=dict(k=0.45, wrist=(5.2, 0.4), tip=(-11.0, 1.2), low=[(5.8, 1.2), (5.0, -0.9), (2.6, -1.7), (-0.5, -1.6), (-3.6, -1.0), (-6.4, -0.3)], bulge=(6, 6.5, 5.5, 4.5, 3.8, 3, 2.4, 2), end=-7.5,
                  cov=[(0.0, 4.6, 2.6), (0.3, 6.0, 2.6), (0.7, 8.0, 2.7)], cov_kind=lambda t, aq, d, u: np.where(t > 0.30, "kc", "k").astype(object),
                  scap=[(-0.02, 5.2, 2.7), (0.4, 7.4, 2.8)], scap_kind=lambda t, aq, d, u: np.full(len(t), "k", dtype=object),
                  sec=0.70, gc_kind="kc", t_kind="kc", pc_kind="kc", tip_y=(1.0, 1.5, 1.9), prim_gap=1.6),
        leg=dict(x=-2.2, h=2.6, lean=0.0, y=1.75, r=0.30, k=4.3, col=(0.86, 0.300, 0.085), web=(0.80, 0.245, 0.07), claw=0.15, hind=0.0, thigh=0.72, count=11, rough=0.42, clawcol=(0.07, 0.06, 0.06))),
    modes=dict(standing=dict(pitch=[(-12, 34), (-4, 54), (2, 68), (6, 84), (7.6, 58), (9.4, 4), (12, -4)], stretch=[(4, 1), (6, 1.55), (7.6, 1.5), (9, 1)], fat=[(-8, 1, 1), (-2, 1.05, 1.03), (5, 1.05, 1.03), (8, 1, 1)], neck=(4.5, 8), yaw=26, tail_spread=8),
               swimming=dict(pitch=[(-14, 10), (-6, 2), (2, 6), (5, 34), (7.6, 34), (9.4, 4), (12, -5)], fat=[(-9, 1, 1), (-3, 1.05, 1.12), (4, 1.05, 1.10), (8, 1, 1)], leg=None, sink=3.4, neck=(4.5, 8), yaw=-18, tail_spread=8)),
    rig=G.rig("Puffin", (0.024, 0.034, 0.018), (0.026, 0.080, 0.021), (0.038, 0.130, 0.022), (0.010, 0.180, 0.020), (-0.030, 0.270, 0.013), (-5, 0, 5, 7.5, 15.3, -8.5, -11.5, -13.5)))


# ===================================================================================================================== common guillemot

CHOC = ark((0.165, 0.132, 0.115))


def guille_bank(m):
    m.plain("w", WHITE, 0.60, 7, soft=0.85, prof="mix")
    m.plain("k", CHOC * 0.94, 0.62, 7, soft=0.30, fringe=(CHOC * 1.8, 0.07), rough=0.56, H=380, vary=0.14)
    m.plain("kf", CHOC * [1.02, 0.98, 0.95], 0.40, 6, soft=0.75, prof="lan", H=240, rough=0.66, vary=0.12)
    m.plain("kc", CHOC, 0.50, 5, soft=0.10, fringe=(CHOC * 1.5, 0.04), rough=0.58, H=400)
    m.plain("kw", CHOC, 0.55, 4, soft=0.10, fringe=((0.88, 0.87, 0.85), 0.10), H=400)
    m.plain("s", WHITE, 0.60, 4, soft=0.6, mark=lambda r, v, x: [(smooth(0.22, 0.08, np.abs(x)) * smooth(0.40, 0.7, v) * 0.6, CHOC * 1.8)])
    dk = lambda c, v, x, i: np.clip(ark(CHOC) * (0.75 + 0.75 * c.mean(-1, keepdims=True) / 0.32), 0, 0.42)  # noqa: E731
    sc = lambda c, v, x, i: np.where((v > 0.90)[..., None], ark(WHITE) * 0.95, dk(c, v, x, i))  # noqa: E731
    m.wing("COMU_primary_male", "COMU_secondary_male", "COMU_tail_male", nt=6, rp=dk, rs=sc, rt=dk, kp=1.08, ks=1.10)


def guille_kinds(X, aq, u, de, rel):
    k = np.full(len(X), "w", dtype=object)
    k[(X < 9) & (aq < 1.55)] = "k"
    k[(X < 0) & (aq > 1.45) & (aq < 1.95) & (u < 0.22)] = "s"
    v = X - 8.2 - 2.6 * smooth(2.0, 3.0, aq) + 1.4 * np.cos(aq)     # white runs up the breast to a point
    k[v > 0] = "kf"
    return k


def guille_bill(pt, sh, bone):
    BK = (0.150, 0.146, 0.150)

    def velvet(c, h, r, p, a, side):                                       # the feathering that runs out over the bill's root, so that it has no edge
        st = fbm(a * 9, side * 34 + a * 6, 79)
        k = smooth(0.46, 0.30, a + 0.20 * (st - 0.5) + 0.10 * np.abs(side - 0.55))
        return over(c, ark((0.238, 0.196, 0.180)) * 1.0, k) * (1 + 0.25 * (st - 0.5) * k)[..., None], h * (1 - k) + 0.25 * st * k, r * (1 - k) + 0.62 * k

    def ex(c, h, r, p, a, side):
        c, h, r = velvet(c, h, r, p, a, side)
        g = np.exp(-((side - 0.55) / 0.05) ** 2) * smooth(0.55, 0.25, a)
        return over(c, (0.62, 0.52, 0.22), smooth(0.92, 1.0, side) * smooth(0.5, 0.0, a) * 0.6), h - 0.3 * g, r
    bill2(pt, sh, bone, ([(16.3, 1.68), (17.8, 1.46), (19.4, 1.20), (20.8, 0.84), (21.7, 0.36)], [(15.9, 0.72), (17.8, 0.72), (19.4, 0.60), (20.8, 0.40), (21.65, 0.18)], [0.52, 0.37, 0.27, 0.17, 0.025]),
          ([(16.0, 0.0), (17.7, 0.10), (19.0, 0.10), (20.1, 0.14), (21.4, 0.20)], [(15.9, 0.70), (17.7, 0.70), (19.3, 0.58), (20.6, 0.38), (21.4, 0.24)], [0.47, 0.33, 0.24, 0.15, 0.025]),
          horn(BK, None, seed=71, rough=0.36, extra=ex), horn(BK, None, seed=77, rough=0.38, extra=velvet), size=(420, 260), n=(30, 21))


GUILLE = dict(
    id="guillemot", seed=51, relief=1.5, bank=guille_bank, kinds=guille_kinds, soft=("w", "kf"), skin=(0.30, 0.28, 0.27), headx=11, scale=0.70, bill=guille_bill, trans=0.35, thin=(),
    eye=dict(at=(14.55, 1.85), r=0.40, iris=(0.075, 0.050, 0.038), pupil=0.55, rim=(0.10, 0.085, 0.075), skin=(0.125, 0.10, 0.09), open=(56, 46, 48), share=0.12, dent=(0.22, 0.12, 0.05, 0.10)),
    space=[(-16, 7.6, 4.2), (-8, 7.4, 3.4), (1, 7.0, 2.9), (7, 5.4, 2.7), (11, 3.0, 2.8), (14.5, 2.0, 2.8), (16.6, 1.5, 2.8)],
    metres=dict(w=.017, k=.022, kf=.0075, kc=.030, kw=.030, s=.018), cell=cells(w=160, k=230, kf=110, kc=250, kw=250, s=170),
    fly=dict(stations=[((-16.5, .85), (-16.5, 0.1), 1.5), ((-12.5, 1.8), (-12.5, -1.9), 2.6), ((-7, 3.1), (-7, -4.1), 4.3), ((-1, 4.0), (-1, -5.3), 5.3), ((4.5, 3.9), (4.5, -5.0), 5.0), ((8.2, 3.25), (8.6, -3.4), 3.7), ((10.6, 2.85), (11.1, -1.95), 2.60, .5, 2.1, 2.1),
                       ((12.6, 3.05), (13.1, -1.10), 2.18, .5, 2.1, 2.1), ((14.4, 3.12), (14.8, -0.62), 1.95, .48, 2.2, 2.1), ((15.8, 2.50), (15.9, -0.25), 1.35, .48, 2.1, 2.1), ((16.6, 1.88), (16.5, 0.0), 0.74, .48, 2.1, 2.1)],
             tail=(-0.120, 0.55, 1.5, 12)),
    stand=dict(
        wing=dict(k=0.62, wrist=(7.8, 0.3), tip=(-14.0, 1.5), low=[(8.6, 1.4), (7.6, -1.3), (4.0, -2.3), (-0.5, -2.1), (-5.0, -1.3), (-9.0, -0.3)], bulge=(7, 8, 6.5, 5.5, 4.5, 3.6, 2.8, 2), end=-10,
                  cov=[(0.0, 5.8, 2.6), (0.3, 7.6, 2.6), (0.7, 10, 2.7)], cov_kind=lambda t, aq, d, u: np.where(t > 0.30, "kc", "k").astype(object),
                  scap=[(-0.02, 6.4, 2.7), (0.4, 9.4, 2.8)], scap_kind=lambda t, aq, d, u: np.full(len(t), "k", dtype=object),
                  sec=0.72, gc_kind="kc", t_kind="kc", pc_kind="kc", tip_y=(1.3, 1.9, 2.5), prim_gap=1.6),
        leg=dict(x=-5.0, h=2.7, lean=-0.6, y=2.2, r=0.34, k=4.6, col=(0.17, 0.155, 0.14), web=(0.12, 0.11, 0.105), claw=0.12, hind=0.0, thigh=0.85, count=11, up=1.2)),
    modes=dict(
        standing=dict(pitch=[(-17, 52), (-6, 70), (3, 80), (8, 86), (10.6, 70), (12.8, 26), (14.5, 12), (17, 10)], stretch=[(7, 1), (9, 1.3), (11.5, 1.3), (13, 1)], fat=[(-9, 1, 1), (0, 1.02, 1), (8, 1, 1)], neck=(7, 11.5), yaw=20),
        hunched=dict(pitch=[(-17, 42), (-6, 58), (3, 66), (8, 74), (10.6, 56), (12.8, 14), (14.5, -4), (17, -8)], stretch=[(7, 1), (9, 0.9), (11.5, 0.9), (13, 1)], fat=[(-9, 1, 1), (0, 1.08, 1.05), (8, 1.05, 1.05), (10, 1, 1)], neck=(7, 11.5), yaw=-32)))


# =========================================================================================================================== raven

JET = ark((0.200, 0.200, 0.222))


def raven_bank(m):
    m.plain("k", JET * 0.9, 0.62, 8, soft=0.16, fringe=(JET * [1.32, 1.34, 1.42], 0.05), rough=0.46, H=440, vary=0.11)
    m.plain("kl", JET, 0.68, 5, soft=0.22, fringe=(JET * [1.30, 1.32, 1.40], 0.05), rough=0.48, vary=0.10)
    m.plain("kb", JET * 0.92, 0.55, 6, soft=0.60, rough=0.56, prof="mix", vary=0.08)
    m.plain("kf", JET * 0.88, 0.36, 8, soft=0.6, prof="lan", H=260, rough=0.44, vary=0.22, shaft=JET * 2.2)
    m.plain("th", JET * 0.95, 0.22, 5, soft=0.45, prof="lan", H=420, rough=0.36, shaft=JET * 3.4, vary=0.22)
    m.plain("kc", JET, 0.48, 6, soft=0.06, fringe=(JET * [1.30, 1.32, 1.40], 0.035), rough=0.44, H=460, vary=0.09)
    dk = lambda c, v, x, i: np.clip(JET * (0.70 + 0.85 * c.mean(-1, keepdims=True) / 0.22), 0, 0.42)  # noqa: E731
    m.wing("CORA_primary_male_new", "CORA_secondary_male_new", "CORA_tail_male_new", nt=6, rp=dk, rs=dk, rt=dk, rough=0.44, kp=0.98)


def raven_kinds(X, aq, u, de, rel):
    k = np.full(len(X), "kb", dtype=object)
    k[(X < 11) & (aq < 1.6)] = "k"
    k[(X < -14) & (aq < 1.6)] = "kc"
    k[(X >= 9) & (X < 19.5) & (aq > 1.75)] = "th"              # the shaggy throat hackles
    k[(X >= 13) & (aq <= 1.75)] = "kf"
    k[X >= 19.5] = "kf"
    return k


def raven_bill(pt, sh, bone):
    BK = (0.085, 0.085, 0.092)

    def ex(c, h, r, p, a, side):
        return over(c, (0.20, 0.20, 0.21), smooth(0.80, 1.0, side) * 0.35 + 0.25 * smooth(0.75, 1.0, a)), h, r
    bill2(pt, sh, bone, ([(23.3, 3.75), (25.0, 3.72), (26.8, 3.36), (28.4, 2.66), (29.6, 1.72), (30.35, 0.50)], [(22.4, 1.15), (24.6, 1.18), (26.6, 1.10), (28.2, 0.92), (29.3, 0.68), (30.25, 0.24)], [1.12, 0.96, 0.78, 0.56, 0.32, 0.04]),
          ([(22.8, -0.30), (24.6, -0.22), (26.4, -0.14), (28.0, 0.12), (29.5, 0.52)], [(22.4, 1.12), (24.6, 1.15), (26.6, 1.06), (28.2, 0.88), (29.6, 0.60)], [0.98, 0.82, 0.62, 0.40, 0.04]),
          horn(BK, None, seed=81, rough=0.30, extra=ex), horn(BK, None, seed=87, rough=0.34), size=(560, 380), n=(36, 23), power=(0.80, 0.88))
    # bristles that lie over the nostrils
    rng = np.random.default_rng(8)
    rc = sh.put(24, 24)
    for sg in (1, -1):
        for i in range(34):
            t = rng.random()
            r0 = ark([23.1 + 0.3 * rng.random(), sg * (0.25 + 0.75 * t), 3.75 - 1.5 * t ** 1.4])
            tip = r0 + ark([2.3 * rng.uniform(0.7, 1.15), sg * rng.uniform(-0.12, 0.10), -0.35 + rng.uniform(-0.18, 0.12)])
            P, N = A.blade((r0 * CM)[None], (tip * CM)[None], (0.15, sg * (0.3 + 0.6 * t), 0.9 - 0.5 * t), 0.0016, nv=4, nu=2, arch=0.0014, camber=0)
            v = np.linspace(1, 0, 4)[None, :, None, None]
            mid = P.mean(2, keepdims=True)
            P = mid + (P - mid) * np.clip(1.4 * (1 - v ** 2), 0.05, 1)
            q, w_ = pt.place(P[0], N[0])
            uv = np.zeros((4, 2, 2)) + [rc[0] + 12, rc[1] + 12]
            pt.mesh.grid(q, uv, 0, w_, bone)
    x, y, w, h = rc
    pt.cv.rgb[y:y + h, x:x + w], pt.cv.alp[y:y + h, x:x + w], pt.cv.rou[y:y + h, x:x + w] = JET * 0.9, 1, 0.5


RAVEN = dict(
    id="raven", seed=61, relief=1.8, bank=raven_bank, kinds=raven_kinds, soft=("kb",), skin=JET * 0.8, headx=15, scale=1.0, bill=raven_bill, trans=0.10, thin=(),
    eye=dict(at=(21.6, 2.75), r=0.58, iris=(0.085, 0.055, 0.045), pupil=0.55, rim=(0.075, 0.075, 0.08), skin=(0.06, 0.06, 0.065), open=(56, 46, 48), share=0.2, dent=(0.26, 0.18, 0.05, 0.10)),
    space=[(-30, 13, 4.2), (-14, 11, 3.6), (0, 10, 2.9), (9, 8.0, 2.9), (13, 6.2, 3.3), (17, 4.8, 3.1), (21, 3.2, 2.8), (24.2, 2.4, 2.8)],
    metres=dict(k=.032, kl=.02, kb=.03, kf=.012, th=.035, kc=.05), cell=cells(k=250, kl=180, kb=180, kf=120, th=250, kc=280),
    arm_kind=lambda y, c, up, u: np.where(up, np.where(c > 0.5, "kc", "kl"), "kb").astype(object),
    wing_cards=dict(pc="kc", gc="kc", mc="kc", al="kc", upc="kc", ugc="kc", umc="kc"),
    fly=dict(
        stations=[((-30, .9), (-30, -.1), 2.0), ((-20, 1.7), (-20, -1.2), 2.8), ((-14, 2.8), (-14, -2.9), 4.0), ((-7, 4.3), (-7, -4.8), 5.5), ((0, 5.1), (0, -5.8), 6.3), ((6, 5.1), (6, -5.5), 6.0), ((11, 4.75), (11, -4.6), 4.7), ((15, 4.35), (15.2, -3.9), 3.6, .5, 2.1, 2.1),
                  ((18, 3.95), (18.4, -3.1), 2.9, .5, 2.2, 2.1), ((20.7, 3.65), (21.1, -2.0), 2.45, .5, 2.2, 2.1), ((22.7, 3.3), (22.9, -1.0), 1.8, .5, 2.1, 2.1), ((23.9, 2.9), (23.9, -0.35), 1.10, .5, 2.1, 2.1)],
        X=dict(tail_02=-0.24, tail_01=-0.13, chest=0.0, neck=0.105, head=0.165, w=0.02), J=dict(root=(0.032, 0.08), elbow=0.16, wrist=0.29, prim=0.40, w=0.022),
        arm=[(0.020, 0.075, 0.120, 0.016, 0.017, 0.017), (0.060, 0.080, 0.104, 0.023, 0.0135, 0.012), (0.110, 0.085, 0.094, 0.028, 0.0108, 0.009), (0.160, 0.092, 0.088, 0.032, 0.0098, 0.0072), (0.225, 0.104, 0.082, 0.036, 0.0088, 0.0062),
             (0.275, 0.112, 0.076, 0.038, 0.0078, 0.0052), (0.300, 0.108, 0.068, 0.038, 0.0068, 0.0046), (0.340, 0.088, 0.054, 0.038, 0.0052, 0.0036), (0.375, 0.060, 0.036, 0.037, 0.0036, 0.0026), (0.400, 0.038, 0.020, 0.036, 0.0018, 0.0014)],
        fan=[(0.05, 0), (0.16, 4), (0.25, 13), (0.29, 23), (0.31, 32), (0.335, 46), (0.355, 58), (0.375, 69), (0.40, 74)], zline=[(0.0, 0.016), (0.16, 0.032), (0.29, 0.038), (0.42, 0.040), (0.66, 0.052)], camber=0.055,
        arm_cov=([9.4, 8.2, 6.0], [1.4, 2.4, 3.6], 0.62), wrist_y=0.292, prim_y=(0.302, 0.386), nsec=11, k=1.0, tail=(-0.125, 0.8, 2.4, 30, [0.0, 0.03, 0.07, 0.12, 0.17, 0.24])),
    stand=dict(
        wing=dict(k=1.0, wrist=(11.5, 0.6), tip=(-28.5, 1.0), low=[(12.8, 2.0), (11.5, -1.6), (7, -3.1), (0.5, -3.2), (-6, -2.4), (-12, -1.4), (-18, -0.6)], bulge=(11, 12, 10, 8.5, 7, 5.5, 4, 3), end=-20,
                  cov=[(0.0, 8.0, 2.6), (0.25, 11.5, 2.6), (0.5, 16, 2.7)], cov_kind=lambda t, aq, d, u: np.where(t > 0.28, "kc", "kl").astype(object),
                  scap=[(-0.02, 10, 2.7), (0.3, 14, 2.8), (0.6, 18, 2.7)], scap_kind=lambda t, aq, d, u: np.full(len(t), "k", dtype=object),
                  sec=0.64, gc_kind="kc", t_kind="kc", pc_kind="kc", tip_y=(1.4, 2.6, 3.6), hackle=(10.5, 14, "kf")),
        leg=dict(x=-2.0, h=6.8, lean=0.8, y=2.6, r=0.42, k=5.4, col=(0.075, 0.073, 0.075), claw=0.38, hind=0.62, hind_r=0.075, hind_claw=0.42, webbed=False, thigh=1.95, thigh_kind="kb", thigh_col=JET * 0.8, count=9, splay=0, curl=1.2,
                 toes=((0, 1.0, 0.075), (-24, 0.72, 0.075), (24, 0.76, 0.070)))),
    modes=dict(standing=dict(pitch=[(-34, 16), (-10, 28), (2, 38), (9, 52), (14, 68), (18, 40), (21, 4), (30, -3)], stretch=[(10, 1), (13, 1.18), (17, 1.18), (19, 1)], fat=[(-15, 1, 1), (0, 1.02, 1.0), (10, 1.0, 0.98), (14, 0.94, 0.93), (18, 1.0, 1.0)], yaw=22, tail_spread=6)),
    rig=G.rig("Raven", (0.035, 0.040, 0.022), (0.045, 0.160, 0.034), (0.080, 0.290, 0.040), (0.030, 0.400, 0.040), (-0.075, 0.645, 0.050), (-8.5, 0, 10.5, 16.5, 30.4, -11, -24, -34)))


# ================================================================================================================= white-tailed sea eagle

EB, ED = ark((0.400, 0.290, 0.195)), ark((0.205, 0.158, 0.125))
EP = ark((0.665, 0.575, 0.440))


def eagle_bank(m):
    pale = lambda a, b: (lambda r, v, x: [(smooth(a, b, v + 0.10 * (1 - x ** 2) * 0 + 0.18 * x ** 2) * 0.85, EP * [1.0, 0.97, 0.92]), (smooth(0.16, 0.05, np.abs(x)) * smooth(0.35, 0.6, v) * 0.5, ED)])  # noqa: E731
    m.plain("b", EB, 0.58, 7, soft=0.22, mark=pale(0.62, 1.0), H=460, vary=0.10, rough=0.74)
    m.plain("bd", EB * 0.72, 0.58, 6, soft=0.26, mark=pale(0.72, 1.05), H=420, vary=0.10, rough=0.74)
    m.plain("bl", EB, 0.66, 5, soft=0.25, mark=pale(0.60, 0.98), vary=0.10)
    m.plain("bc", EB * 0.90, 0.48, 6, soft=0.10, mark=pale(0.80, 1.06), H=460, vary=0.10)
    m.plain("bu", EB * 0.62, 0.55, 5, soft=0.45, vary=0.10)
    m.plain("n", EP * 0.86, 0.27, 6, soft=0.35, prof="lan", H=420, vary=0.08, mark=lambda r, v, x: [(smooth(0.55, 0.15, np.abs(x) + 0.5 * v) * 0.45, EB * 0.9)])
    m.plain("h", EP, 0.30, 6, soft=0.45, prof="lan", H=280, vary=0.07, shaft=EB)
    m.plain("w", (0.90, 0.88, 0.83), 0.50, 5, soft=0.45, H=400)
    dk = lambda c, v, x, i: np.clip(ED * (0.55 + 0.70 * c.mean(-1, keepdims=True) / 0.30), 0, 0.5)  # noqa: E731
    wt = lambda c, v, x, i: np.clip(ark((0.915, 0.895, 0.85)) * (0.93 + 0.10 * c.mean(-1, keepdims=True) / 0.8), 0, 0.96)  # noqa: E731
    m.wing("BAEA_wing_ad_Pri_bluebk", "BAEA_wing_ad_Sec_BluBk", "BAEA_tail_adult_BluBk", nt=6, rp=dk, rs=dk, rt=wt, kp=1.14, ks=1.16, kt=0.98)


def eagle_kinds(X, aq, u, de, rel):
    k = np.where(u < 0.35, "bd", "b").astype(object)
    k[(aq > 1.7) & (X < 14)] = "bd"
    k[(aq > 1.7) & (X < -8)] = "bu"
    k[(X < -22)] = "bd"
    k[X > 15] = "n"
    k[X > 29] = "h"
    return k


def eagle_bill(pt, sh, bone):
    Y, T = (0.79, 0.665, 0.285), (0.79, 0.71, 0.42)

    def ex(c, h, r, p, a, side):
        cere = smooth(0.30, 0.27, a + 0.04 * side)
        n = slit(a, side, 0.175, 0.50, 0.022, 0.095)
        c = over(c, (0.86, 0.66, 0.16), cere * 0.7)
        c = over(c, (0.05, 0.035, 0.02), n)
        return c, h + 0.6 * cere * (0.8 + 0.4 * fbm(a * 30, side * 20, 95)) - 1.0 * n, r + 0.08 * cere
    bill2(pt, sh, bone, ([(37.0, 5.85), (39.0, 5.85), (41.2, 5.45), (43.1, 4.35), (44.3, 2.75), (44.70, 1.15), (44.45, -0.25)], [(35.2, 2.15), (38.0, 2.05), (40.2, 1.95), (41.8, 1.70), (42.7, 1.45), (43.5, 1.05), (44.1, -0.35)], [1.72, 1.52, 1.25, 0.98, 0.72, 0.42, 0.05]),
          ([(35.4, 0.45), (37.6, 0.35), (39.6, 0.40), (41.3, 0.75), (42.6, 1.30)], [(35.2, 2.12), (38.0, 2.02), (40.2, 1.90), (41.6, 1.70), (42.7, 1.45)], [1.50, 1.28, 1.00, 0.70, 0.08]),
          horn(Y, T, (0.6, 1.0), 91, 0.36, ex, 0.12), horn(Y, T, (0.7, 1.0), 97, 0.40, None, 0.12), size=(720, 500), n=(46, 27), power=(0.72, 0.86))


EAGLE = dict(
    id="sea_eagle", seed=71, fly_feet=trail((-22.0, 3.3, -3.6), 6.5, 0.85, (0.84, 0.64, 0.15), None, out=4, drop=0.0, claw=0.40), bank=eagle_bank, kinds=eagle_kinds, soft=("bu",), skin=EB * 0.75, headx=22, scale=1.8, bill=eagle_bill, trans=0.30, thin=("w",),
    eye=dict(at=(34.0, 4.25), r=0.98, iris=(0.80, 0.68, 0.30), pupil=0.42, rim=(0.36, 0.28, 0.15), skin=(0.46, 0.38, 0.25), open=(57, 27, 45), share=0.14, reach=1.25, dent=(0.30, 0.52, 0.04, 0.16), axis=(0.34, 0.94, -0.04)),
    space=[(-34, 22, 4.4), (-16, 19, 3.6), (0, 17, 3.0), (12, 14, 3.1), (19, 10.5, 3.7), (26, 7.6, 3.5), (31, 5.4, 3.0), (35, 4.2, 2.7), (38, 3.2, 2.8)],
    metres=dict(b=.055, bd=.055, bl=.035, bc=.09, bu=.055, n=.036, h=.018, w=.07), cell=cells(b=270, bd=250, bl=190, bc=300, bu=180, n=250, h=150, w=260),
    arm_kind=lambda y, c, up, u: np.where(up, np.where(c > 0.5, "b", "bl"), "bd").astype(object),
    wing_cards=dict(pc="bc", gc="bc", mc="b", al="bc", upc="bc", ugc="bc", umc="bd"),
    fly=dict(
        stations=[((-34, 1.4), (-34, 0.0), 3.6), ((-24, 2.7), (-24, -2.0), 4.8), ((-17, 4.4), (-17, -4.7), 6.8), ((-8, 6.6), (-8, -8.1), 9.3), ((2, 7.8), (2, -9.6), 10.4), ((11, 7.5), (11, -8.7), 9.7), ((18, 6.6), (18, -6.7), 7.6), ((24, 6.6), (24.3, -4.9), 5.8, .5, 2.1, 2.1),
                  ((29, 7.35), (29.6, -3.1), 4.75, .5, 2.2, 2.1), ((32.8, 7.55), (33.6, -1.7), 4.25, .5, 2.3, 2.1), ((35.7, 6.9), (36.3, -0.6), 3.25, .5, 2.2, 2.1), ((37.6, 5.9), (37.6, 0.4), 1.95, .5, 2.1, 2.1)],
        X=dict(tail_02=-0.27, tail_01=-0.17, chest=0.0, neck=0.17, head=0.27, w=0.035), J=dict(root=(0.055, 0.14), elbow=0.30, wrist=0.56, prim=0.77, w=0.036),
        arm=[(0.030, 0.130, 0.210, 0.026, 0.028, 0.028), (0.10, 0.135, 0.185, 0.040, 0.023, 0.020), (0.20, 0.143, 0.168, 0.052, 0.0185, 0.0150), (0.30, 0.156, 0.158, 0.061, 0.0165, 0.0120), (0.43, 0.178, 0.146, 0.069, 0.0145, 0.0100),
             (0.53, 0.193, 0.136, 0.073, 0.0130, 0.0088), (0.58, 0.188, 0.120, 0.074, 0.0112, 0.0075), (0.65, 0.158, 0.094, 0.075, 0.0085, 0.0058), (0.72, 0.112, 0.062, 0.075, 0.0058, 0.004), (0.77, 0.070, 0.032, 0.075, 0.003, 0.002)],
        fan=[(0.07, 0), (0.30, 2), (0.48, 9), (0.56, 20), (0.59, 30), (0.63, 44), (0.67, 57), (0.71, 70), (0.745, 80), (0.77, 85)], zline=[(0.0, 0.026), (0.30, 0.061), (0.56, 0.074), (0.80, 0.078), (1.16, 0.115)], camber=0.055,
        arm_cov=([17, 15, 11], [2.4, 4.2, 6.6], 0.62), wrist_y=0.565, prim_y=(0.580, 0.752), nsec=16, k=1.75, root_share=0.30, sweep=0.02, tail=(-0.150, 1.2, 3.6, 34, [0.06, 0.05, 0.05, 0.06, 0.08, 0.12])),
    stand=dict(
        wing=dict(k=1.8, wrist=(18.5, 1.0), tip=(-39.0, 1.0), low=[(20, 3.2), (18.5, -2.4), (11, -5.2), (1, -5.4), (-9, -4.4), (-18, -3.0), (-27, -1.2)], bulge=(18, 20, 17, 14, 11, 9, 7, 5), end=-29,
                  cov=[(0.0, 13, 2.6), (0.25, 18, 2.6), (0.5, 25, 2.7)], cov_kind=lambda t, aq, d, u: np.where(t > 0.26, "bc", "bl").astype(object),
                  scap=[(-0.02, 16, 2.8), (0.3, 23, 2.8), (0.6, 30, 2.7)], scap_kind=lambda t, aq, d, u: np.where(u < 0.2, "bd", "b").astype(object),
                  sec=0.66, gc_kind="bc", t_kind="b", pc_kind="bc", tip_y=(2.2, 4.4, 6.5), hackle=(15.0, 24, "n"), prim_gap=1.0),
        leg=dict(x=-3.0, h=6.4, lean=1.0, y=4.6, r=1.0, k=7.4, col=(0.84, 0.64, 0.15), claw=0.42, hind=0.55, hind_r=0.115, hind_claw=0.50, webbed=False, thigh=2.9, thigh_kind="bd", thigh_col=EB * 0.6, thigh_space=5.0, count=10, splay=0, curl=1.35, rough=0.52,
                 toes=((0, 1.0, 0.115), (-32, 0.74, 0.120), (36, 0.82, 0.105)), clawcol=(0.06, 0.055, 0.055))),
    modes=dict(perched=dict(pitch=[(-40, 46), (-14, 54), (2, 60), (14, 62), (21, 56), (27, 30), (32, 2), (44, -4)], stretch=[(15, 1), (22, 0.92), (28, 0.95), (31, 1)], fat=[(-15, 1, 1), (0, 1.0, 1.0), (15, 1.05, 1.03), (25, 1.12, 1.08), (31, 1, 1)], neck=(17, 27), yaw=-30, tail_spread=9)),
    rig=G.rig("SeaEagle", (0.055, 0.060, 0.038), (0.075, 0.300, 0.064), (0.140, 0.560, 0.078), (0.060, 0.770, 0.080), (-0.070, 1.140, 0.110), (-14, 0, 17, 27, 44.6, -17, -27, -40)))


# ==================================================================================================================== common eider, the pair

HB, HK = ark((0.505, 0.405, 0.295)), ark((0.115, 0.090, 0.075))
NIGHT = ark((0.075, 0.072, 0.076))


def eider_f_bank(m):
    def bars(n, w0, top, dens=1.0):
        def f(r, v, x):
            k, c = np.zeros_like(v), top
            for _ in range(n):
                k = np.maximum(k, F_blot(v, x, c, 1.05, w0 * r.uniform(0.85, 1.15), 0.16))
                c -= w0 * 2 + r.uniform(0.09, 0.13)
            return [(k * dens, HK)]
        return f
    from plume import blot as F_blot
    m.plain("b", HB, 0.60, 7, soft=0.25, H=420, mark=bars(3, 0.070, 0.84), vary=0.10)
    m.plain("bd", HB * 0.88, 0.60, 6, soft=0.30, H=360, mark=bars(3, 0.085, 0.82), vary=0.10)
    m.plain("bc", HB * 0.95, 0.50, 6, soft=0.10, H=440, mark=lambda r, v, x: [(smooth(0.86, 0.76, v + 0.12 * x ** 2) * 0.92, HK * 1.5)], vary=0.08)
    m.plain("h", HB * [1.16, 1.16, 1.15], 0.36, 6, soft=0.55, prof="lan", H=260, mark=lambda r, v, x: [(smooth(0.30, 0.10, np.abs(x)) * smooth(0.45, 0.65, v) * 0.85, HK)], vary=0.06)
    dk = lambda c, v, x, i: np.clip(c * 0.95 + 0.0, 0, 0.7)  # noqa: E731
    m.wing("COEI_primary_female_bluebk", "COEI_secondary_female", "COEI_tail_female", nt=7, rp=dk, rs=dk, rt=dk)


def eider_m_bank(m):
    m.plain("w", WHITE, 0.60, 7, soft=0.5, prof="mix", H=380)
    m.plain("wm", WHITE, 0.50, 6, soft=0.12, H=440)
    m.plain("ro", (0.915, 0.845, 0.775), 0.60, 6, soft=0.7, prof="mix")
    m.plain("k", NIGHT, 0.60, 6, soft=0.35, rough=0.56, H=380)
    m.plain("kc", NIGHT, 0.48, 5, soft=0.10, rough=0.50, H=440)
    m.plain("kf", NIGHT * 0.95, 0.34, 5, soft=0.65, prof="lan", H=260, rough=0.55)
    m.plain("wf", WHITE, 0.36, 5, soft=0.65, prof="lan", H=260)
    m.plain("gr", (0.720, 0.820, 0.640), 0.28, 5, soft=0.55, prof="lan", H=280, vary=0.05)
    m.plain("g1", (0.835, 0.875, 0.775), 0.30, 4, soft=0.6, prof="lan", H=280, vary=0.05)
    dk = lambda c, v, x, i: np.clip(c, 0, 0.9)  # noqa: E731
    m.wing("COEI_primary_male_bluebk", "COEI_secondary_male", "COEI_tail_male", nt=7, rp=lambda c, v, x, i: np.clip(NIGHT * (0.7 + 1.1 * c.mean(-1, keepdims=True)), 0, 0.4), rs=lambda c, v, x, i: np.clip(NIGHT * (0.8 + 0.8 * c.mean(-1, keepdims=True)), 0, 0.4), rt=dk)


def eider_f_kinds(X, aq, u, de, rel):
    k = np.where(u < 0.4, "bd", "b").astype(object)
    k[X > 13.5] = "h"
    return k


def eider_m_kinds(X, aq, u, de, rel):
    k = np.full(len(X), "k", dtype=object)
    k[(X > -13) & (aq < 1.32)] = "w"
    k[(X > 6.5) & (X < 15)] = "w"
    k[(X > 6.5 + 1.5 * np.cos(aq)) & (X < 14) & (aq > 1.7)] = "ro"
    k[(X <= -13) & (aq < 1.6)] = "kc"
    k[(((X + 15.0) / 3.2) ** 2 + ((aq - 1.72) / 0.52) ** 2 < 1)] = "w"    # the white patch by the tail
    k[X >= 15] = "wf"
    x, z = rel[:, 0], rel[:, 2]
    cap = (z > 0.25 + 0.10 * np.maximum(x, 0) - 0.16 * np.minimum(x + 1, 0)) & (X > 17.6) & (aq > 0.14 * smooth(21, 18, X))
    k[(X > 17.0) & cap] = "kf"
    k[(X > 17.0) & (np.abs(z - 0.1) < 1.0) & (x > -0.5) & (z > -0.75)] = "kf"
    nape = (X > 14.8) & (x < -2.4) & (z < 0.4) & (z > -5.5)
    k[nape & (u < 0.8) & (k == "wf")] = "g1"
    k[nape & (x < -3.0) & (np.abs(z + 2.2) < 1.9) & (u < 0.9) & (k != "kf")] = "gr"
    return k


def eider_bill(male):
    def f(pt, sh, bone):
        C, T = ((0.56, 0.50, 0.25), (0.68, 0.66, 0.50)) if male else ((0.36, 0.37, 0.36), (0.55, 0.55, 0.51))

        def ex(c, h, r, p, a, side):
            n = slit(a, side, 0.46, 0.50, 0.045, 0.10)
            c = over(c, (0.03, 0.03, 0.03), n)
            c = over(c, ark(C) * [1.18, 1.10, 0.8], smooth(0.35, 0.05, a) * smooth(0.75, 0.2, side) * (0.6 if male else 0.2))
            return over(c, (0.80, 0.78, 0.68), smooth(0.90, 0.95, a) * 0.7), h - 0.6 * n + 0.25 * smooth(0.895, 0.91, a), r
        bill2(pt, sh, bone, ([(22.6, 4.05), (24.4, 3.32), (26.2, 2.38), (27.8, 1.72), (29.1, 1.27), (29.95, 0.62)], [(22.2, 0.62), (24.0, 0.66), (25.9, 0.66), (27.6, 0.62), (29.0, 0.55), (29.9, 0.36)], [1.05, 0.98, 0.92, 0.88, 0.80, 0.10]),
              ([(22.4, -0.30), (24.2, -0.10), (26.0, 0.05), (27.7, 0.15), (29.6, 0.30)], [(22.2, 0.60), (24.0, 0.64), (25.9, 0.63), (27.6, 0.58), (29.6, 0.44)], [0.92, 0.86, 0.80, 0.74, 0.12]),
              horn(C, T, (0.7, 1.0), 101, 0.45, ex), horn(C, T, (0.7, 1.0), 107, 0.45), size=(560, 380), n=(36, 23), power=(0.85, 0.75))
    return f


def eider(male):
    wk = ("wm", "w", "kc", "k") if male else ("bc", "b", "bc", "bc")
    return dict(
        id="eider_male" if male else "eider_female", seed=81 + male, bank=eider_m_bank if male else eider_f_bank, kinds=eider_m_kinds if male else eider_f_kinds, soft=("ro",), skin=(0.5, 0.5, 0.5) if male else HB * 0.8, headx=14, scale=1.0,
        bill=eider_bill(male), trans=0.3, thin=(),
        eye=dict(at=(20.6, 3.05), r=0.56, iris=(0.10, 0.065, 0.045), pupil=0.5, rim=(0.08, 0.07, 0.065) if male else (0.24, 0.18, 0.13), skin=(0.07, 0.065, 0.065) if male else (0.42, 0.33, 0.23), open=(56, 44, 47), share=0.12, dent=(0.22, 0.14, 0.05, 0.08)),
        space=[(-26, 11, 4.2), (-14, 10.5, 3.6), (0, 10, 2.9), (9, 8, 2.8), (14, 4.6, 2.9), (18, 3.2, 2.9), (21, 2.7, 2.8), (23.6, 2.0, 2.8)],
        metres=dict(w=.028, wm=.045, ro=.026, k=.028, kc=.045, kf=.010, wf=.010, gr=.012, g1=.012, b=.03, bd=.03, bc=.045, h=.010), cell=cells(w=200, wm=270, ro=170, k=200, kc=270, kf=120, wf=120, gr=140, g1=130, b=270, bd=250, bc=290, h=130),
        fly=dict(stations=[((-25, 1.5), (-25, 0.6), 1.9), ((-19.5, 2.6), (-19.5, -1.5), 3.9), ((-12, 4.7), (-12, -4.6), 6.6), ((-3, 6.0), (-3, -6.6), 8.3), ((5, 5.9), (5, -6.6), 7.9), ((10.5, 4.9), (10.8, -5.0), 5.7), ((14, 4.4), (14.4, -3.0), 3.8, .5, 2.1, 2.1),
                           ((17, 4.95), (17.6, -1.85), 3.05, .5, 2.2, 2.1), ((19.7, 5.25), (20.2, -1.20), 2.72, .48, 2.2, 2.1), ((21.8, 4.65), (22.1, -0.72), 2.05, .47, 2.2, 2.1), ((23.5, 3.85), (23.2, -0.32), 1.30, .47, 2.1, 2.1)],
                 tail=(-0.190, 1.2, 2.8, 26, [0.06, 0.04, 0.02, 0.02, 0.03, 0.06, 0.10])),
        stand=dict(
            wing=dict(k=1.0, wrist=(9.5, 0.4), tip=(-22.5, 3.2), low=[(11, 2.2), (9.5, -1.4), (5, -2.6), (-1, -2.6), (-7, -1.5), (-13, 0.2), (-18, 1.6)], bulge=(8, 9, 8, 7, 6, 5, 4, 3), end=-17,
                      cov=[(0.0, 8, 2.6), (0.3, 11, 2.6), (0.6, 14, 2.7)], cov_kind=(lambda t, aq, d, u: np.where(t > 0.42, "kc", "wm").astype(object)) if male else (lambda t, aq, d, u: np.where(t > 0.25, "bc", "b").astype(object)),
                      scap=[(-0.02, 10, 2.8), (0.3, 14, 3.0), (0.6, 18, 2.8)], scap_kind=(lambda t, aq, d, u: np.full(len(t), "wm", dtype=object)) if male else (lambda t, aq, d, u: np.full(len(t), "b", dtype=object)),
                      sec=0.72, gc_kind="kc" if male else "bc", t_kind="wm" if male else "bc", pc_kind=None, tip_y=(2.0, 2.8, 3.6), prim_gap=1.3, t_wide=1.0,
                      tert=((0.80, 0.10, 0.42), (0.76, 0.13, 0.40), (0.70, 0.155, 0.36), (0.63, 0.175, 0.32), (0.55, 0.19, 0.28))),
            leg=dict(x=-3.0, h=3.4, lean=0.2, y=2.9, r=0.52, k=6.6, col=(0.42, 0.42, 0.26) if male else (0.36, 0.34, 0.25), web=(0.20, 0.19, 0.15), claw=0.10, hind=0.22, thigh=1.1, thigh_kind="k" if male else "bd", thigh_col=NIGHT if male else HB * 0.7, count=12)),
        modes=dict(standing=dict(pitch=[(-26, 6), (-8, 12), (2, 20), (9, 44), (14, 66), (16.6, 40), (19.5, 4), (30, -8)], stretch=[(9, 1), (13, 1.2), (16, 1.2), (18, 1)], fat=[(-15, 1, 1), (0, 1.05, 1.03), (10, 1.05, 1.03), (16, 1, 1)], neck=(10, 16.5), yaw=18 if male else -24),
                   swimming=dict(pitch=[(-26, 12), (-8, 2), (2, 6), (9, 36), (14, 58), (16.6, 36), (19.5, 2), (30, -8)], fat=[(-15, 1, 1), (0, 1.0, 1.10), (10, 1.0, 1.06), (16, 1, 1)], leg=None, sink=5.0, neck=(10, 16.5), yaw=-15 if male else 28)))


ALL = dict(kittiwake=KITTI, gannet=GANNET, puffin=PUFFIN, guillemot=GUILLE, raven=RAVEN, sea_eagle=EAGLE, eider_male=eider(True), eider_female=eider(False))


# the scanned bird behind each flying one (graft.py): line = points down the standing bird's middle, xs = the same places on the flying body, cm
for sp_, g_ in dict(
    raven=dict(donor="raven_standing", line=[(7.3, -.9, 31.1), (3.1, -.9, 30.1), (-.3, 0, 27.9), (-2.3, 0, 24), (-5.6, 0, 21.4), (-18.6, 0, 18.6), (-31, 0, 21), (-43.6, 0, 23)], xs=[21, 17, 13, 8, 3, -10, -21, -31], share=lambda x, a: smooth(7, 12, x),
               head=dict(near=(6.0, -1.27, 33.26), at=(21.0, 2.6), a=5.6, tilt=56, pitch=5, reach=2.4, scale=0.95)),
    puffin=dict(donor="puffin_standing", chin=(0.715, 0.715, 0.705), line=[(4.5, 0, 21), (2.2, 0, 17.5), (1.2, 0, 14), (-0.5, 0, 11), (-3, 0, 8), (-6, 0, 6.5), (-9, 0, 6)], xs=[10, 7, 4.5, 1, -4, -8, -12], share=lambda x, a: 1 - smooth(95, 75, a) * smooth(1.5, -1.5, x),
                head=dict(near=(5.3, -1.3, 21.3), at=(10.15, 1.6), a=2.6, tilt=54, pitch=4, reach=1.15, tris=6000)),
    kittiwake=dict(donor="kittiwake_standing", line=[(-1.7, 2.4, 24.5), (-4, 1.5, 24.6), (-5, 1.1, 22.2), (-5.2, .7, 19.6), (-6.1, .1, 17.3), (-8.9, 0, 12.8), (-15, 0, 7.9), (-24.3, 0, 3.3)], xs=[12.8, 10.5, 8.5, 6.5, 4, 0, -7, -19], share=lambda x, a: smooth(6.0, 8.6, x),
                   head=dict(near=(-2.85, 1.9, 25.1), at=(12.25, 1.95), a=3.4, tilt=58, pitch=10, tris=6000)),
    gannet=dict(donor="gannet_standing", line=[(7.5, -1.1, 44.1), (3.1, -2.4, 43.6), (.7, -2.5, 39.5), (0, -.8, 35.1), (.2, 0, 30.4), (-5, 0, 23), (-18.1, 0, 18.6), (-32.2, 0, 20.3)], xs=[33, 28, 24, 20, 16, 8, -8, -30], share=lambda x, a: smooth(12, 18, x), fade=(9, 25, 3.2),
                head=dict(near=(9.3, -.6, 43.9), at=(32.55, 1.75), a=6.4, tilt=34, pitch=16)),
    sea_eagle=dict(donor="sea_eagle_perched", line=[(15, 0, 54), (10, 0, 49), (7, 0, 42), (4, 0, 32), (0, 0, 20), (-6, 0, 9), (-14, 0, -2), (-20, 0, -14)], xs=[34, 27, 20, 9, -3, -14, -25, -36], fade=(13, 30, 4.5, 19.5, 13.0),
                   head=dict(near=(15.2, -0.1, 55), at=(34.0, 3.6), a=8.5, tilt=56, pitch=0, tris=9000))).items():
    ALL[sp_]["graft"] = g_

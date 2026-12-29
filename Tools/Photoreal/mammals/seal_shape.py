"""Grey seals as one numba distance function: outlines traced from the reference photos (bull_side, bull_head, bull_front, cow_shingle, pup_side), then lids,
nostrils, whisker pads, mouth, neck folds and webbed flippers. Neutral pose: nose +X, body axis z = 0, eyes at x = hx. make(kind, flip) -> parameters for seal()."""
import math, numpy as np
from numba import njit
from sd import *

# head outlines in millimetres from the eye: x, top, bottom, half width, z of widest, exponents
HEAD = dict(
 bull=[(184, -48, -72, 14, -60, 2.3, 2.3), (181, -33, -88, 33, -61, 2.4, 2.4), (172, -16, -99, 49, -62, 2.3, 2.4), (152, 1, -109, 61, -63, 2.15, 2.4), (122, 16, -115, 69, -64, 2.0, 2.4), (90, 27, -117, 72, -60, 2.0, 2.3), (55, 42, -122, 79, -50, 2.0, 2.2), (22, 54, -131, 89, -40, 2.05, 2.1), (-12, 61, -146, 103, -38, 2.05, 2.1), (-50, 64, -168, 122, -42, 2.05, 2.05), (-95, 66, -200, 146, -52, 2.0, 2.0)],
 cow=[(134, -42, -62, 13, -52, 2.3, 2.3), (131, -30, -74, 26, -52, 2.4, 2.4), (122, -18, -82, 38, -52, 2.3, 2.4), (102, -5, -88, 47, -51, 2.15, 2.4), (76, 10, -91, 53, -48, 2.0, 2.3), (48, 27, -94, 60, -40, 2.0, 2.2), (18, 44, -99, 72, -30, 2.05, 2.1), (-14, 54, -107, 84, -28, 2.05, 2.1), (-48, 57, -122, 97, -32, 2.05, 2.05), (-84, 58, -146, 112, -42, 2.0, 2.0)],
 pup=[(66, -24, -39, 9, -32, 2.3, 2.3), (64, -16, -47, 18, -32, 2.4, 2.4), (58, -9, -52, 26, -32, 2.3, 2.4), (48, 1, -57, 33, -31, 2.1, 2.3), (36, 14, -61, 39, -28, 2.0, 2.2), (22, 28, -65, 47, -22, 2.0, 2.1), (4, 40, -70, 57, -17, 2.1, 2.1), (-18, 46, -76, 67, -16, 2.1, 2.1), (-42, 46, -86, 75, -20, 2.05, 2.05), (-66, 45, -101, 83, -26, 2.0, 2.0)])
BODY = dict( # metres on the body axis
 bull=(.880, .075, [(-.99, .035, -.035, .045), (-.95, .062, -.060, .075), (-.86, .105, -.105, .125), (-.70, .175, -.180, .200), (-.48, .275, -.280, .285), (-.22, .350, -.350, .355), (.08, .375, -.375, .380), (.32, .345, -.362, .362), (.50, .292, -.332, .318), (.62, .222, -.288, .256), (.70, .180, -.255, .214)]),
 cow=(.700, .040, [(-.80, .030, -.030, .036), (-.77, .050, -.048, .060), (-.69, .083, -.083, .100), (-.55, .140, -.143, .162), (-.36, .208, -.214, .232), (-.12, .275, -.280, .292), (.12, .285, -.290, .304), (.30, .232, -.255, .270), (.43, .180, -.214, .212), (.53, .132, -.166, .154), (.59, .102, -.134, .122)]),
 pup=(.366, .030, [(-.42, .018, -.018, .024), (-.40, .032, -.032, .042), (-.355, .062, -.062, .076), (-.27, .115, -.118, .134), (-.16, .158, -.165, .182), (-.03, .178, -.188, .204), (.09, .172, -.182, .198), (.18, .142, -.156, .166), (.245, .108, -.116, .126), (.282, .088, -.090, .100)]))
# R ball, half opening, upper, lower lid, lid blend | pads (x,y,z,rx,ry,rz mm) | nostril polyline + radius | mouth
FACE = dict(
 bull=dict(R=.0205, op=(.0165, .0115, .0100), ax=(.56, .76, .30), pad=(122, 34, -74, 48, 36, 32), chin=(96, 0, -92, 60, 40, 28), nos=[(0, 27, -33, 1.0), (0, 24.5, -41, 2.6), (0, 19, -50, 3.6), (0, 13, -57, 2.4)], alar=(164, 20, -46, 16, 15, 20), mouth=[(40, -92), (62, -97), (90, -99), (124, -98), (152, -95), (186, -89)], corner=.052, ear=(-62, 14), pits=3.),
 cow=dict(R=.0185, op=(.0150, .0112, .0098), ax=(.52, .78, .34), pad=(92, 22, -62, 38, 27, 25), chin=(72, 0, -74, 46, 30, 22), nos=[(0, 20, -28, .8), (0, 18.5, -34, 2.2), (0, 14.5, -42, 3.1), (0, 9.5, -48, 2.0)], alar=(113, 14, -41, 14, 13, 16), mouth=[(30, -72), (48, -76), (68, -78), (92, -77), (114, -74), (138, -69)], corner=.040, ear=(-46, 19), pits=2.5),
 pup=dict(R=.0155, op=(.0135, .0108, .0098), ax=(.56, .75, .35), pad=(44, 15, -38, 20, 17, 15), chin=(34, 0, -49, 24, 19, 12), nos=[(0, 11.5, -17.5, .5), (0, 10.5, -21, 1.3), (0, 8, -25.5, 1.9), (0, 5, -29, 1.2)], alar=(57, 8.5, -26, 8, 8.5, 9.5), mouth=[(14, -45), (24, -49), (34, -51), (46, -50), (58, -47), (70, -44)], corner=.022, ear=(-30, 13), pits=1.4))
FL = dict(bull=1.22, cow=1.0, pup=.56)
BIG = dict(bull=1.17, cow=1.04, pup=1.07) # head size: outlines, pads, mouth and nose grow together, the eyeball does not


@njit(fastmath=True, cache=True)
def eye_uv(x, y, z, E):
    qx = x - E[0, 0]; qy = y - E[0, 1]; qz = z - E[0, 2]; return qx * E[1, 0] + qy * E[1, 1] + qz * E[1, 2], qx * E[2, 0] + qy * E[2, 1] + qz * E[2, 2], qx * E[3, 0] + qy * E[3, 1] + qz * E[3, 2], math.sqrt(qx * qx + qy * qy + qz * qz)
@njit(fastmath=True, cache=True)
def almond(u, v, op):
    """signed distance (roughly) to the lid opening; the inner corner is drawn out and droops"""
    a = op[0]
    if u < 0: v = v + .15 * u * u / a; u = u * .90
    r1 = (a * a + op[1] * op[1]) / (2 * op[1]); r2 = (a * a + op[2] * op[2]) / (2 * op[2]); return smax(math.hypot(u, v - op[1] + r1) - r1, math.hypot(u, v + op[2] - r2) - r2, .10 * a)



@njit(fastmath=True, cache=True)
def flip_d(x, y, z, D, k, web):
    """a flipper: D (digits, points, 4). digits blended, thin web between them"""
    d = 1e9; w = 1e9
    for i in range(D.shape[0]): d = smin(d, chain(x, y, z, D[i]), k)
    for i in range(D.shape[0] - 1):
        for h in range(1, 4):
            t = h / 4.; pr = 1e9
            for j in range(D.shape[1] - 1):
                a0 = D[i, j] * (1 - t) + D[i + 1, j] * t; b0 = D[i, j + 1] * (1 - t) + D[i + 1, j + 1] * t; s = 1. if j < D.shape[1] - 2 else .75
                pr = min(pr, cap(x, y, z, a0[0], a0[1], a0[2], a0[0] + (b0[0] - a0[0]) * s, a0[1] + (b0[1] - a0[1]) * s, a0[2] + (b0[2] - a0[2]) * s, a0[3] * web, b0[3] * web * (.95 if s == 1 else .8)))
            w = smin(w, pr, k * .6)
    return smin(d, w, k * .9)


@njit(fastmath=True, cache=True)
def folds(x, y, z, m):
    """slack skin of the neck: rolls and creases that wander, split and die out. returns displacement (negative = groove)"""
    amp = m[4]
    if amp <= 0: return 0.
    x0 = m[5]; x1 = m[6]; w = ss(x0, x0 + .30 * (x1 - x0), x) * (1 - ss(x1 - .22 * (x1 - x0), x1, x))
    if w <= 0: return 0.
    r = math.sqrt(y * y + z * z) + 1e-6; low = clamp(.55 - .62 * z / r, 0.25, 1.); lam = m[7]; n = fbm(x, y * .8, z * .8, lam * 5.5, 31, 1); s = (x + .16 * r * (1 - z / r) + n * lam * 1.1) / lam; c = abs(math.sin(math.pi * s)); g = clamp(.60 + .95 * vn(x * 7, y * 7, z * 7, 77), .04, 1.); v = (1 - c) ** 1.9
    s2 = s * 2.63 + 1.7 * vn(x * 14, y * 14, z * 14, 5); c2 = (1 - abs(math.sin(math.pi * s2))) ** 2; return w * low * amp * (.55 * (c - .5) * g - .80 * v * g - .09 * c2 * (1 - v))


@njit(fastmath=True, cache=True)
def seal(x, y0, z, p):
    T, tx, E, op, nos, mou, F, H, m = p; R0 = m[30]; y0 = y0 + m[9] * .004 * vn(x * 9, y0 * 9, z * 9, 3) * ss(1.6 * R0, 5. * R0, math.sqrt((x - E[0, 0]) ** 2 + (abs(y0) - E[0, 1]) ** 2 + (z - E[0, 2]) ** 2)); y = abs(y0); hx = m[0]; hz = m[1]; s = m[2]
    d = loft(x, y, z, T, tx[0], tx[1]); u = x - hx; w = z - hz
    # slow unevenness of fat and muscle
    d += m[3] * fbm(x, y0, z, .16 * s, 8, 2) * (1 - ss(-.10 * s, .02 * s, u)); fo = folds(x, y0, z, m); d -= fo
    if u > -.12 * s:
        d = smin(d, ell(x, y, z, hx + m[10], m[11], hz + m[12], m[13], m[14], m[15]), .016 * s)        # whisker pads
        d = smin(d, ell(x, y, z, hx + m[16], 0., hz + m[18], m[19], m[20], m[21]), .016 * s)            # chin
        d = smin(d, ell(x, y, z, hx + m[22], m[23], hz + m[24], m[25], m[26], m[27]), .010 * s)         # wings of the nose
        d = smin(d, ell(x, y, z, hx + m[37], 0., hz + m[38], .023 * s, m[39], .82 * m[39]), .018 * s)  # round tip over the flat end of the loft
        d = smin(d, ellp(x, y, z, hx + .010 * s, .052 * s, hz + .010 * s, .026 * s, .016 * s, .012 * s, -.45, -.5), .030 * s) # brow
        # mouth: the upper lip overhangs a narrower lower jaw
        if u > mou[0, 0] - .02 * s:
            t = u; mz = mou[-1, 1]; 
            for i in range(len(mou) - 1):
                if t < mou[i + 1, 0]: mz = mou[i, 1] + (mou[i + 1, 1] - mou[i, 1]) * clamp((t - mou[i, 0]) / (mou[i + 1, 0] - mou[i, 0]), 0, 1); break
            q = w - mz + .0012 * s * vn(x * 60, y * 60, 0., 4); k = ss(m[17] - .012 * s, m[17] + .020 * s, u); d += .0040 * s * k * (1 - ss(-.004 * s, .0015 * s, q)); d += k * .0062 * s * gauss(q, .0021 * s); d += .0022 * s * ss(m[17] - .03 * s, m[17], u) * gauss(q + .1 * (u - m[17]), .006 * s) * (1 - k)
        # nostrils and philtrum
        if u > nos[0, 0] - .05 * s:
            n = chain(u, y, w, nos); d = smax(d, -n, .0052 * s); d += .0026 * s * gauss(y, .0018 * s) * ss(-.004 * s, .004 * s, w - mou[-2, 1]) * ss(nos[0, 0] - .010 * s, nos[0, 0] + .004 * s, u) * (1 - ss(nos[1, 2] - .002 * s, nos[1, 2] + .012 * s, w)); d += -.00016 * s * (vn(x * 420 / s, y * 420 / s, z * 420 / s, 9)) * (1 - ss(.004 * s, .016 * s, n)) * ss(.0, .003 * s, n) * .5
        # ear hole
        er = math.sqrt((u - m[28]) ** 2 + (w - m[29]) ** 2)
        if er < .02 * s: d += .0055 * s * gauss(er, .0032 * s) - .0012 * s * gauss(er - .006 * s, .003 * s)
        # eye: lids over a ball, almond opening down to the ball itself
        eu, ev, ew, er = eye_uv(x, y, z, E); R = m[30]
        if er < R * 3.2:
            al = almond(eu, ev, op); sh = er - (R + .0018 * s)
            if ew > 0: k = 1 - ss(.0025 * s, .015 * s, al); d += (sh - d) * k * ss(0., .5 * R, ew)
            if ew > 0:
                g = .0013 * s * gauss(al - .0062 * s, .0016 * s) * (1. if ev > 0 else .75) - .0007 * s * gauss(al - .0022 * s, .0018 * s) + .0006 * s * gauss(al - .0118 * s, .0022 * s); d += g; d = smax(d, -max(al, R * .93 - er), .0011 * s)
    # flippers
    fu = m[31]
    if m[33] < x < m[34] and y > m[35]:
        a = flip_d(x, y, z, F, .012 * fu, .80); d = smin(d, a, .012 * fu + .030 * fu * (1 - ss(.0, .16 * fu, y - m[36])))
        
    if x < tx[0] + .16 * fu:
        a = flip_d(x, y, z, H, .010 * fu, .72); d = smin(d, a, .026 * fu); d = smin(d, cap(x, y, z, tx[0] + .05 * fu, 0., .018 * fu, tx[0] - .055 * fu, 0., .026 * fu, .027 * fu, .013 * fu), .016 * fu)
    return d


@njit(parallel=True, fastmath=True, cache=True)
def marks(P, p):
    """what a painter wants to know, per point: lid distance, ball-front w, nostril distance, mouth line distance, fold displacement, distance to digits (fore, hind)"""
    T, tx, E, op, nos, mou, F, H, m = p; o = np.empty((len(P), 8), np.float32); s = m[2]
    for i in prange(len(P)):
        x = P[i, 0]; y = abs(P[i, 1]); z = P[i, 2]; u = x - m[0]; w = z - m[1]; eu, ev, ew, er = eye_uv(x, y, z, E); o[i, 0] = almond(eu, ev, op) if (ew > -.002 and er < m[30] * 4) else 1.; o[i, 1] = er - m[30]; o[i, 2] = chain(u, y, w, nos); mz = mou[-1, 1]
        for k in range(len(mou) - 1):
            if u < mou[k + 1, 0]: mz = mou[k, 1] + (mou[k + 1, 1] - mou[k, 1]) * clamp((u - mou[k, 0]) / (mou[k + 1, 0] - mou[k, 0]), 0, 1); break
        o[i, 3] = w - mz; o[i, 4] = folds(x, P[i, 1], z, m); o[i, 5] = flip_d(x, y, z, F, .012 * m[31], .5); o[i, 6] = flip_d(x, y, z, H, .010 * m[31], .5) if x < tx[0] + .3 else 9.; o[i, 7] = u
    return o


def digits(A, wr, tips, fu, r0, r1, n=6, arch=.0, curl=0.):
    """five fingers from wrist to tips with knuckles; A = shoulder end of the arm (goes into the first point)"""
    D = []; c = len(tips)
    for i, t in enumerate(tips):
        t = np.array(t, float); k = i / (c - 1) - .5; rt = wr[0] * (1 - i / (c - 1)) + wr[1] * i / (c - 1); P = [np.array(A[0]) * (1 - i / (c - 1)) + np.array(A[1]) * i / (c - 1)]; R = [r0 * 1.9]
        for j in range(n):
            q = j / (n - 1); b = rt + (t - rt) * q; b = b + np.array([0, 0, 1]) * arch * fu * math.sin(math.pi * q) + np.array([0, 0, -1]) * curl * fu * q * q; P.append(b); R.append((r0 + (r1 - r0) * q ** .8) * (1 + .13 * math.cos(q * math.pi * 2 * 2.5)) * (1.08 if i in (0, c - 1) else 1.))
        D.append(np.c_[np.array(P), np.array(R)])
    return np.array(D)


def make(kind, pose='splay'):
    s = dict(bull=1.25, cow=1., pup=.62)[kind]; g = BIG[kind]; hx, hz, B = BODY[kind]; rows = [(x, t, b, w, (t + b) / 2 * .4, 2.0, 2.15) for x, t, b, w in B] + [(hx + g * x / 1e3, hz + g * t / 1e3, hz + g * b / 1e3, g * w / 1e3, hz + g * c / 1e3, eu, el) for x, t, b, w, c, eu, el in HEAD[kind]]; T, x0, dx = table(rows, .0015, .006 * s)
    # the smoothing must not round the nose off
    F_ = FACE[kind]; fu = FL[kind]; R = F_['R']; ax = nrm(np.array(F_['ax'])); q = np.array([hx, 0., hz]); lo, hi = 0., .3
    f0 = lambda y: float(loft(hx, y, hz, T, x0, dx))
    for _ in range(40): md = (lo + hi) / 2; lo, hi = (md, hi) if f0(md) < 0 else (lo, md)
    surf = np.array([hx, lo, hz]); e_ = 1e-3; gn = nrm(np.array([loft(*(surf + np.eye(3)[k] * e_), T, x0, dx) - loft(*(surf - np.eye(3)[k] * e_), T, x0, dx) for k in range(3)])); ax = nrm(ax * .45 + gn * .55); Ec = surf - ax * (R * (.80 if kind == 'pup' else .68)); r = nrm(np.cross([0, 0, 1.], ax)); up = np.cross(ax, r); t = math.radians(8); 
    # u toward the outer (rear) corner
    r = -r if r[0] > 0 else r; u0 = r * math.cos(t) + up * math.sin(t); v0 = up * math.cos(t) - r * math.sin(t); E = np.array([Ec, u0, v0, ax]); mm = 1e-3 * g
    A = BODY[kind][2]; bx = dict(bull=.40, cow=.28, pup=.105)[kind]; by = float(np.interp(bx, [a[0] for a in A], [a[3] for a in A])); bz = -float(np.interp(bx, [a[0] for a in A], [-a[2] for a in A]))
    if pose == 'splay': # hand flat on the ground, fingers forward and out
        W0 = np.array([bx + .020 * fu, by * .99 + .050 * fu, bz + .034 * fu]); d = np.array([.78, .63, 0.]); q = np.array([.63, -.78, 0.]); sh = [(bx + .06 * fu, by * .60, bz * .42), (bx - .05 * fu, by * .62, bz * .46)]; wr = np.array([W0 + q * .036 * fu, W0 - q * .036 * fu]); tips = [W0 * [1, 1, 0] + [0, 0, bz + .018 * fu] + (d * (.150 - .010 * abs(i - 1.2) ** 1.6) + q * (.047 - .0225 * i)) * fu for i in range(5)]; arch, curl = .010, 0.
    else: # hand laid back along the flank
        sh = [(bx + .05 * fu, by * .72, bz * .30), (bx - .05 * fu, by * .72, bz * .55)]; wr = np.array([(bx - .055 * fu, by * 1.01 + .012 * fu, bz * .34), (bx - .045 * fu, by * .98 + .010 * fu, bz * .34 - .055 * fu)]); tips = [np.array([bx - (.235 - .014 * i - .002 * i * i) * fu, by * .97 + (.030 - .006 * i) * fu, bz * .34 - (.004 + .030 * i) * fu]) for i in range(5)]; arch, curl = .006, 0.
    D = digits(sh, wr, tips, fu, .0225 * fu, .0140 * fu, arch=arch, curl=curl)
    e0 = B[0][0] + .055 * fu; Hd = digits([(e0 + .04 * fu, .022 * fu, .018 * fu), (e0 + .04 * fu, .034 * fu, -.016 * fu)], np.array([(e0 - .045 * fu, .030 * fu, .030 * fu), (e0 - .045 * fu, .046 * fu, -.018 * fu)]), [np.array([e0 - (.270 - .078 * math.sin(math.pi * i / 4)) * fu, (.040 + .062 * i / 4 + .012 * math.sin(math.pi * i / 4)) * fu, (.055 - .031 * i) * fu]) for i in range(5)], fu, .0150 * fu, .0072 * fu, arch=0.)
    pd, ch, al = [np.array(F_[k], float) * mm for k in ('pad', 'chin', 'alar')]; m = np.zeros(40); tip = HEAD[kind][0]; t2 = HEAD[kind][1]; m[37:40] = g * tip[0] / 1e3 - .0175 * s, g * (t2[1] + t2[2]) / 2e3, g * 1.08 * t2[3] / 1e3; m[:4] = hx, hz, s, dict(bull=.006, cow=.004, pup=.0025)[kind]
    if kind == 'bull': m[4:8] = .0125, .30, hx - .035, .036
    elif kind == 'cow': m[4:8] = .0055, .26, hx - .055, .052
    else: m[4:8] = .0011, .12, hx - .04, .040
    m[9] = 1.; m[10:16] = pd; m[16] = ch[0]; m[17] = F_['corner'] * g; m[18:22] = ch[2], ch[3], ch[4], ch[5]; m[22:28] = al; m[28], m[29] = F_['ear'][0] * mm, F_['ear'][1] * mm; m[30] = R; m[31] = fu; m[33], m[34] = D[..., 0].min() - .06 * fu, D[..., 0].max() + .06 * fu; m[35] = by * .45; m[36] = by * .85
    nos = np.array(F_['nos'], float) * mm
    for k in nos: # put the slits on the surface, looking along -x and a little outward
        u = .25
        while loft(hx + u, k[1], hz + k[2], T, x0, dx) > 0 and ell(u, k[1], k[2], *al) > 0: u -= .0003
        k[0] = u + .0008 * s
    mou = np.array(F_['mouth'], float) * mm; return (T, np.array([x0, dx]), E, np.array(F_['op']), nos, mou, D, Hd, m)


def spots(p):
    """grid refinement for mesh()"""
    m = p[8]; s = m[2]; hx, hz = m[0], m[1]; E = p[2][0]; h = .0009 * s; X = [(hx - .03 * s, p[1][0] + p[1][1] * len(p[0]) + .005, h)]; Y = [(-E[1] - .024 * s, -E[1] + .02 * s, h), (E[1] - .02 * s, E[1] + .024 * s, h), (-.03 * s, .03 * s, h * 1.4)]; Z = [(hz - .10 * s, hz + .022 * s, h)]; return X, Y, Z


def sculpt(p, h):
    X, Y, Z = spots(p); T = p[0]; s = p[8][2]; w = max(T[:, 2].max() + .03, p[6][..., 1].max() + .05); lo = p[7][..., 0].min() - .03; hi = p[1][0] + p[1][1] * len(T) + .008; zt, zb = max(T[:, 0].max(), .1) + .03, min(T[:, 1].min(), p[6][..., 2].min()) - .04; gx, gy, gz = graded(lo, hi, h, X + [(p[8][5], p[8][6] + .02, h * .62)] + [(p[7][..., 0].min(), p[1][0] + .02, h * .5), (p[6][..., 0].min(), p[6][..., 0].max(), h * .7)]), graded(-w, w, h, Y), graded(zb, zt, h, Z + [(p[6][..., 2].min() - .02, p[6][..., 2].min() + .05, h * .6), (-.1 * s, .1 * s, h * .6)]); print('  grid', len(gx), len(gy), len(gz), flush=True); return mesh(seal, p, gx, gy, gz)


if __name__ == '__main__':
    import sys, time, rast
    kd, ps, out = sys.argv[1:4]; q = float(sys.argv[4]) if len(sys.argv) > 4 else 1.6; t = time.time(); p = make(kd, ps); s = p[8][2]; v, f = sculpt(p, .005 * s * q); print('mesh', len(v), len(f), '%.0fs' % (time.time() - t)); parts = [dict(v=v, f=f, n=nrm(grad(seal, v, p)), uv=None)]
    # the ball
    import parts as PT; E = p[2]
    for sg in (1, -1): a = PT.eyeball(E[0] * [1, sg, 1], E[3] * [1, sg, 1], (0, 0, 1), p[8][30], (0, 0, 0), 32, 14, bulge=.03); parts.append(dict(v=a[0], n=a[1], f=a[2], uv=None, fac=(.05,) * 3))
    sc = rast.Scene(parts, None); hx, hz = p[8][0], p[8][1]; c = (hx + .02 * s, 0, hz - .035 * s); H = .19 * s; ims = [sc.shot(a, e, c_, h_, 620, 2, 'clay') for a, e, c_, h_ in ((90, 3, c, H), (45, 8, c, H), (4, 0, c, H), (90, 5, None, None), (35, 25, None, None), (75, 6, (hx + .02 * s, E[0, 1], hz), .055 * s))]; rast.sheet(ims, 3, out); print('done %.0fs' % (time.time() - t))

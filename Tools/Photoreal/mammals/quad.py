"""Four-legged animals as one numba distance function: a trunk (outline loft, or a sculpt held as a distance grid), limbs of blended capsules, a head built
from traced outlines in its own frame, then lids round the eyeballs, nostrils, mouth, ears and horns. quad(x,y,z,p) with p from pack().
Head frame: origin between the eyes, u along the face to the nose, y left, w up."""
import math, numpy as np
from numba import njit, prange
from sd import *
from seal_shape import eye_uv, almond

M_ = dict(reach=0, noise=1, nscale=2, hk=3, R=4, s=5, corner=6, over=7, cav=8, eL=9, eT=10, ecup=11, ebend=12, ridge=13, nk=14, lidfold=15, brow=16, ek=17, hpitch=18, groove=19, cavx0=20, cavx1=21, jw=22, hrk=23, ground=24, slit=25, lidk=26)


@njit(**J)
def bsp(t, i):
    if i == 0: return (1 - t) ** 3 / 6
    if i == 1: return (3 * t ** 3 - 6 * t ** 2 + 4) / 6
    if i == 2: return (-3 * t ** 3 + 3 * t ** 2 + 3 * t + 1) / 6
    return t ** 3 / 6


@njit(**J)
def grid_d(D, g, x, y, z):
    a = (x - g[0]) / g[3]; b = (y - g[1]) / g[3]; c = (z - g[2]) / g[3]; e = 0.
    n0, n1, n2 = D.shape; ca = clamp(a, 0., n0 - 1.001); cb = clamp(b, 0., n1 - 1.001); cc = clamp(c, 0., n2 - 1.001); e = math.sqrt((a - ca) ** 2 + (b - cb) ** 2 + (c - cc) ** 2) * g[3]; i = int(ca); j = int(cb); k = int(cc); a = ca - i; b = cb - j; c = cc - k
    # cubic B-spline: linear interpolation leaves a crease at every cell, seen as ribs and blocks in the normals
    s = 0.
    for p in range(4):
        wa = bsp(a, p)
        for q in range(4):
            wb = wa * bsp(b, q)
            for r in range(4): s += D[min(max(i + p - 1, 0), n0 - 1), min(max(j + q - 1, 0), n1 - 1), min(max(k + r - 1, 0), n2 - 1)] * wb * bsp(c, r)
    return s + e


@njit(**J)
def capS(x, y, z, ax, ay, az, bx, by, bz, ra, rb):
    """capsule whose radius eases from end to end: a straight taper leaves a crease where the cone meets the balls"""
    dx = bx - ax; dy = by - ay; dz = bz - az; t = clamp(((x - ax) * dx + (y - ay) * dy + (z - az) * dz) / (dx * dx + dy * dy + dz * dz + 1e-12), 0., 1.); px = x - ax - t * dx; py = y - ay - t * dy; pz = z - az - t * dz; return math.sqrt(px * px + py * py + pz * pz) - (ra + (rb - ra) * t * t * (3 - 2 * t))
@njit(fastmath=True, cache=True)
def mouth_z(u, mou):
    if u <= mou[0, 0]: return mou[0, 1]
    for k in range(len(mou) - 1):
        if u < mou[k + 1, 0]: return mou[k, 1] + (mou[k + 1, 1] - mou[k, 1]) * (u - mou[k, 0]) / (mou[k + 1, 0] - mou[k, 0])
    return mou[-1, 1]


@njit(fastmath=True, cache=True)
def ear_d(u, y, w, EA, EW, m):
    """a cupped leaf. EA rows: base, along, across, normal (towards the open side); EW: half width along the ear. returns distance, share of length, signed depth"""
    a0 = u - EA[0, 0]; b0 = y - EA[0, 1]; c0 = w - EA[0, 2]; a = a0 * EA[1, 0] + b0 * EA[1, 1] + c0 * EA[1, 2]; b = a0 * EA[2, 0] + b0 * EA[2, 1] + c0 * EA[2, 2]; c = a0 * EA[3, 0] + b0 * EA[3, 1] + c0 * EA[3, 2]; L = m[9]; t = clamp(a / L, 0., 1.)
    W = lk(EW, t, 0., 1. / (len(EW) - 1), 0); cu = m[11] * (1 - .62 * t); q = c - cu * b * b - m[12] * t * t; g = math.sqrt(1 + (2 * cu * b) ** 2 + (2 * m[12] * t / L) ** 2); th = m[10] * (1 - .45 * t); d1 = abs(q) / g - th; d2 = (abs(b) - W) * .85; d3 = max(a - L, -a - .3 * L); return smax(d1, max(d2, d3), th * 1.3), a / L, q


@njit(fastmath=True, cache=True)
def horn_d(u, y, w, HN, m):
    """nearest point of the horn's spine: distance with rings, arc share"""
    best = 9.; al = 0.; arc = 0.
    for i in range(len(HN) - 1):
        dx = HN[i + 1, 0] - HN[i, 0]; dy = HN[i + 1, 1] - HN[i, 1]; dz = HN[i + 1, 2] - HN[i, 2]; l2 = dx * dx + dy * dy + dz * dz + 1e-12; t = clamp(((u - HN[i, 0]) * dx + (y - HN[i, 1]) * dy + (w - HN[i, 2]) * dz) / l2, 0., 1.); l = math.sqrt(l2); e = math.sqrt((u - HN[i, 0] - t * dx) ** 2 + (y - HN[i, 1] - t * dy) ** 2 + (w - HN[i, 2] - t * dz) ** 2) - (HN[i, 3] + (HN[i + 1, 3] - HN[i, 3]) * t)
        if e < best: best = e; al = arc + l * t
        arc += l
    return best, al / arc, al


@njit(fastmath=True, cache=True)
def head_d(u, y, w, p):
    T, tx, SG, HM, HT, htx, EL, E, op, nos, mou, EA, EW, HN, m, D, g = p; d = 9.
    if len(HT) > 2: d = loft(u, y, w, HT, htx[0], htx[1]) + .12 * m[5] * ss(htx[0] + .052 * m[5], htx[0] + .006 * m[5], u) # the back of the skull sinks into the neck
    for i in range(len(EL)):
        e = EL[i]
        if abs(u - e[0]) + abs(w - e[2]) > .30: continue
        q = ellp(u, y, w, e[0], e[1], e[2], e[3], e[4], e[5], e[6], e[7]); d = smin(d, q, e[8]) if e[9] > 0 else smax(d, -q, e[8])
    return d


@njit(fastmath=True, cache=True)
def quad(x, y0, z, p):
    T, tx, SG, HM, HT, htx, EL, E, op, nos, mou, EA, EW, HN, m, D, g = p; y = abs(y0); s = m[5]
    d = grid_d(D, g, x, y0, z) if D.shape[0] > 2 else loft(x, y, z, T, tx[0], tx[1])
    if m[1] > 0: d += m[1] * fbm(x, y0, z, m[2], 8, 2)
    for i in range(len(SG)):
        q = SG[i]; yy = y if q[9] > 0 else y0
        if d < -.10: break
        c = capS(x, yy, z, q[0], q[1], q[2], q[3], q[4], q[5], q[6], q[7]); d = smin(d, c, q[8])
    if m[24] > 0: d = smax(d, -z, .0025)
    dx = x - HM[0, 0]; dz = z - HM[0, 2]; u = dx * HM[1, 0] + dz * HM[1, 2]; w = dx * HM[2, 0] + dz * HM[2, 2]; r = math.sqrt(u * u + y * y + w * w)
    if r > m[0]: return d
    h = head_d(u, y, w, p) + .20 * ss(.70 * m[0], m[0], r); d = smin(d, h, m[3]) # faded out before the cut-off, or a step runs round the neck
    # mouth: lip line with an overhanging upper lip; behind it, on the hound, a real slit and a cavity
    if u > mou[0, 0] - .02 * s and h < .03 * s: # on the head only, not on the throat behind it
        mz = mouth_z(u, mou); q = w - mz + .0007 * s * vn(x * 80, y * 80, 0., 4); k = ss(m[6] - .010 * s, m[6] + .014 * s, u) * (1 - ss(.006 * s, .028 * s, h)); d += m[7] * k * (1 - ss(-.004 * s, .0014 * s, q)) + k * m[7] * 1.15 * gauss(q, .0019 * s) + .0016 * s * ss(m[6] - .02 * s, m[6], u) * gauss(q + .15 * (u - m[6]), .005 * s) * (1 - k)
        if m[8] > 0:
            hw = m[22] * (1 - .25 * ss(m[20], m[21], u)); zc = mz + .0034 * clamp(1 - (y / (hw + .004)) ** 2, 0., 1.); sl = max(abs(w - zc) - m[25], m[6] - u); cv = max((math.sqrt((y / hw) ** 2 + ((w - zc - .0005) / .0060) ** 2) - 1) * .0055, max(m[20] - u, u - m[21])); d = max(d, -min(sl, cv))
    if u > nos[0, 0] - .05 * s and len(nos) > 1:
        n = chain(u, y, w, nos); d = smax(d, -n, m[14]); d += m[19] * gauss(y, .0014 * s) * ss(mou[-1, 1] - .001, mou[-1, 1] + .003 * s, w) * ss(nos[0, 0] - .014 * s, nos[0, 0] + .001 * s, u) * (1 - ss(nos[0, 2] - .001 * s, nos[0, 2] + .006 * s, w))
    eu, ev, ew, er = eye_uv(u, y, w, E); R = m[4]
    if er < R * 3.4 and ew > 0:
        q = R / .0185; al = almond(eu, ev, op); sh = er - (R + .0014 * q); k = 1 - ss(.0025 * q, m[26] * q, al); d += (sh - d) * k * ss(0., .5 * R, ew); f = m[15]
        d += f * (.0012 * q * gauss(al - .0060 * q, .0016 * q) * (1.2 if ev > 0 else .75) + .0006 * q * gauss(al - .0110 * q, .0020 * q)) - .0006 * q * gauss(al - .0022 * q, .0018 * q); d = smax(d, -max(al, R * .94 - er), .0010 * q)
    if m[9] > 0:
        e, t, c = ear_d(u, y, w, EA, EW, m); d = smin(d, e, m[17] * (1 - ss(.10, .45, t)) + .0008)
    if len(HN) > 2:
        e, f, al = horn_d(u, y, w, HN, m); ph = al / (m[13] * (1 - .55 * f)) + .30 * vn(u * 50, y * 50, w * 50, 3); c = ph - math.floor(ph); a = (1 - ss(.70, .92, f)); e = e - .0018 * (1 - abs(2 * c - 1) ** 2.2) * a * (.65 + .35 * vn(ph * .77, 0., 0., 6)) - .0005 * vn(ph * 6., y * 30, w * 30, 8); d = smin(d, e, m[23])
    return d


def slit(P, mk, p):
    """height over the slit between the lips, half width of the mouth's cavity: the same surface quad() cuts"""
    m = p[14]; t = np.clip((mk[:, 4] - m[20]) / (m[21] - m[20]), 0, 1); hw = m[22] * (1 - .25 * t * t * (3 - 2 * t)); return mk[:, 3] - .0034 * np.clip(1 - (np.abs(P[:, 1]) / (hw + .004)) ** 2, 0, 1), hw
@njit(parallel=True, fastmath=True, cache=True)
def marks(P, p):
    """per point: 0 lid distance, 1 ball distance, 2 nostril distance, 3 height over the mouth line, 4 u, 5 w (head frame), 6 ear share (-1 off the ear), 7 ear depth (+ = open side), 8 horn distance, 9 horn share, 10 ear distance, 11 distance from the head's origin"""
    T, tx, SG, HM, HT, htx, EL, E, op, nos, mou, EA, EW, HN, m, D, g = p; o = np.empty((len(P), 12), np.float32)
    for i in prange(len(P)):
        x = P[i, 0]; y = abs(P[i, 1]); z = P[i, 2]; dx = x - HM[0, 0]; dz = z - HM[0, 2]; u = dx * HM[1, 0] + dz * HM[1, 2]; w = dx * HM[2, 0] + dz * HM[2, 2]; eu, ev, ew, er = eye_uv(u, y, w, E); o[i, 0] = almond(eu, ev, op) if (ew > -.002 and er < m[4] * 4) else 1.; o[i, 1] = er - m[4]; o[i, 2] = chain(u, y, w, nos); o[i, 3] = w - mouth_z(u, mou); o[i, 4] = u; o[i, 5] = w; o[i, 11] = math.sqrt(u * u + y * y + w * w); o[i, 6] = -1.; o[i, 7] = 0.; o[i, 10] = 1.
        if m[9] > 0 and o[i, 11] < m[0]: e, t, c = ear_d(u, y, w, EA, EW, m); o[i, 6] = t if e < .004 else -1.; o[i, 7] = c; o[i, 10] = e
        o[i, 8] = 1.; o[i, 9] = 0.
        if len(HN) > 2 and o[i, 11] < m[0]: e, f, al = horn_d(u, y, w, HN, m); o[i, 8] = e; o[i, 9] = f
    return o


def spline(p, n):
    from scipy.interpolate import CubicSpline
    p = np.asarray(p, float); t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :3], axis=0), axis=1))]; return CubicSpline(t, p)(np.linspace(0, t[-1], n))


def pack(trunk, segs, head, grid=None):
    """trunk: loft rows (x, top, bottom, half width); segs: (A, B, ra, rb, k[, mirrored]); head: dict in millimetres (see species)"""
    m = np.zeros(32); mm = 1e-3; H = head; s = H['s']; hs = H.get('scale', 1.) * mm
    if trunk is None: T, x0, dx = np.zeros((2, 9)), 0., 1.
    else: T, x0, dx = table([(x, t, b, w, (t + b) / 2, 2.0, 2.0) for x, t, b, w in trunk], .003, .014)
    SG = np.array([[*A, *B, ra, rb, k, (q[0] if q else 1.)] for A, B, ra, rb, k, *q in segs], float) if segs else np.zeros((0, 10)); a = math.radians(H['pitch']); HM = np.zeros((3, 3)); HM[0] = H['o']; HM[1] = math.cos(a), 0, -math.sin(a); HM[2] = math.sin(a), 0, math.cos(a)
    if H.get('rows'): r = np.array(H['rows'], float); r[:, :5] *= hs; HT, hx0, hdx = table(r.tolist(), .0012, .0045 * s)
    else: HT, hx0, hdx = np.zeros((2, 9)), 0., 1.
    EL = np.array([[*np.array(e[:6], float) * hs, *np.radians(e[6:8]), e[8] * hs, e[9] if len(e) > 9 else 1.] for e in H.get('ell', [])], float).reshape(-1, 10); mou = np.array(H['mouth'], float) * hs; R = H['R'] * mm; op = np.array(H['op'], float) * mm; m[4] = R; m[5] = s; m[0] = H.get('reach', 260) * hs; m[3] = H.get('hk', 30) * hs; m[1], m[2] = H.get('noise', (0, .1)); m[6] = H['corner'] * hs; m[7] = H.get('over', 1.4) * mm; m[14] = H.get('nk', 2.) * mm; m[15] = H.get('lidfold', 1.); m[19] = H.get('groove', 1.4) * mm; m[24] = H.get('ground', 1.); m[26] = H.get('lidk', 17.) * mm
    if 'cav' in H: m[8] = 1; m[20], m[21], m[22] = np.array(H['cav'], float) * hs; m[25] = .0008
    EA = np.zeros((4, 3)); EW = np.zeros((2, 1)); HN = np.zeros((1, 4))
    if 'ear' in H:
        e = H['ear']; ax = nrm(np.array(e['along'], float)); n = np.array(e['open'], float); n = nrm(n - ax * (n @ ax)); EA = np.array([np.array(e['base'], float) * hs, ax, np.cross(n, ax), n]); w = np.array(e['width'], float); from scipy.interpolate import PchipInterpolator; EW = (np.maximum(PchipInterpolator(np.linspace(0, 1, len(w)), w)(np.linspace(0, 1, 60)), .2) * hs)[:, None]; m[9] = e['L'] * hs; m[10] = e.get('thick', 1.5) * mm; m[11] = e['cup'] / hs / 1000 * 1.; m[12] = e.get('bend', 0) * hs; m[17] = e.get('k', 9) * hs
    if 'horn' in H: h = np.array(H['horn'], float); h[:, :4] *= hs; HN = spline(h, 44); HN[:, 3] = np.maximum(HN[:, 3], .0012); m[13] = H.get('ridge', 11.) * hs; m[23] = 3.5 * mm
    G = np.zeros((1, 1, 1), 'f4'), np.zeros(4)
    if grid is not None: G = grid
    nos = np.array(H['nos'], float) * hs; p = [T, np.array([x0, dx]), SG, HM, HT, np.array([hx0, hdx]), EL, np.zeros((4, 3)), op, nos, mou, EA, EW, HN, m, np.ascontiguousarray(G[0]), np.asarray(G[1], float)]
    # the eyeball: just under the skin where the ray from between the eyes leaves the head
    ey, ez, eu = H.get('eye', (0, 0, 0)); up = np.array(HM[1]), np.array(HM[2])
    def base(u, y, w):
        if D3: q = HM[0] + up[0] * u + up[1] * w; return float(grid_d(p[15], p[16], q[0], y, q[2]))
        return float(head_d(u, y, w, tuple(p)))
    D3 = grid is not None; eu *= hs; ez *= hs; y = .2
    while base(eu, y, ez) > 0 and y > 0: y -= .0004
    c = np.array([eu, y, ez]); e = 1.5e-3; gn = nrm(np.array([base(*(c + np.eye(3)[k] * e)) - base(*(c - np.eye(3)[k] * e)) for k in range(3)])); ax = nrm(nrm(np.array(H['axis'], float)) * .6 + gn * .4); r = nrm(np.cross([0, 0, 1.], ax)); r = -r if r[0] > 0 else r; v = np.cross(ax, r); v = v if v[2] > 0 else -v; t = math.radians(H.get('tilt', 8)); p[7] = np.array([c - ax * R * H.get('sink', .66), r * math.cos(t) + v * math.sin(t), v * math.cos(t) - r * math.sin(t), ax])
    for k in nos: # nostrils sit on the skin
        k[0] = H['nos_u'] * hs
        while base(*k[:3]) > 0 and k[0] > 0: k[0] -= .0003
        k[0] += H.get('nos_out', .3) * mm
    return tuple(p)


def world(p, q): q = np.asarray(q, float); H = p[3]; return H[0] + q[..., :1] * H[1] + q[..., 1:2] * np.array([0, 1., 0]) + q[..., 2:3] * H[2]
def wdir(p, q): return world(p, q) - p[3][0]


def sculpt(p, h, lo, hi, fine=.0011, feet=None, extra=()):
    """graded grid: fine round the face"""
    m = p[14]; s = m[5]; E = world(p, p[7][0]); N = world(p, p[9][:, :3]).mean(0); a = np.minimum(E, N) - .014 * s; b = np.maximum(E, N) + .016 * s; X = [(a[0], b[0], fine)]; Y = [(-E[1] - .020 * s, -E[1] + .02 * s, fine), (E[1] - .02 * s, E[1] + .020 * s, fine), (-.02 * s, .02 * s, fine)]; Z = [(a[2] - .02 * s, b[2], fine)]
    if feet: Z.append((0, feet, h * .5))
    if m[9] > 0: # thin ears need a fine grid of their own
        t = np.linspace(0, 1, 9)[:, None]; W = np.interp(t[:, 0], np.linspace(0, 1, len(p[12])), p[12][:, 0])[:, None]; B = p[11][0] + p[11][1] * m[9] * t; Q = world(p, np.concatenate([B + p[11][2] * W, B - p[11][2] * W, B + p[11][3] * (m[11] * W ** 2 + m[12] * t * t), B + p[11][2] * W + p[11][3] * (m[11] * W ** 2 + m[12] * t * t), B - p[11][2] * W + p[11][3] * (m[11] * W ** 2 + m[12] * t * t)])); a, b = Q.min(0) - .003, Q.max(0) + .003; e = m[10] * .95; X.append((a[0], b[0], e)); Z.append((a[2], b[2], e)); Y += [(a[1], b[1], e), (-b[1], -a[1], e)]
    for k, q in extra: [X, Y, Z][k].append(q)
    gx, gy, gz = graded(lo[0], hi[0], h, X), graded(lo[1], hi[1], h, Y), graded(lo[2], hi[2], h, Z); print('  grid', len(gx), len(gy), len(gz), flush=True); return mesh(quad, p, gx, gy, gz)


def preview(p, v, f, out, extra=(), views=None):
    import rast, parts as PT
    parts = [dict(v=v, f=f, n=nrm(grad(quad, v, p)), uv=None)]; E = p[7]; s = p[14][5]
    for sg in (1, -1): a = PT.eyeball(world(p, E[0]) * [1, sg, 1], wdir(p, E[3]) * [1, sg, 1], (0, 0, 1), p[14][4], (0, 0, 0), 32, 14, bulge=.03); parts.append(dict(v=a[0], n=a[1], f=a[2], uv=None, fac=(.05,) * 3))
    sc = rast.Scene(parts, None); c = world(p, np.array([.02, 0, -.02]) * s); H = .20 * s; e = world(p, E[0]); ims = [sc.shot(a, e_, c_, h_, 620, 2, 'clay') for a, e_, c_, h_ in ((90, 3, c, H), (40, 8, c, H), (4, 0, c, H), (0, -math.degrees(math.atan2(p[3][2][0], p[3][2][2])) * .8, c, H * .7), (35, 15, None, None), (75, 6, e, .055 * s))]; rast.sheet(ims, 3, out)

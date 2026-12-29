"""Gannet (shaped from the gull scan: nobody has published a scan of one), sea eagle, the guillemot row and the kittiwake's nest."""
from scanbirds import *  # noqa: F403
from scanbirds import (GULL_TIP, by_feather, CM, GULL_FLOW, KB, KD, OPT, PAINT, PREP, Bake, balance, ball, barbs, cKDTree, evenlight, eye_pair, flatten_light, gull_base, gull_masks, hard, hue, loft, loose, pose_scan, posed, reg, rigid, ship, start, tiles, tilt,
                       vane, webbed_feet)
from scanbake import join, lic, lum, mix, noise, smooth, srgb, unit
import subprocess
import sys

from scanlib import W, Scan, np, os


# =================================================================================================================== gannet
def neck_h(p):
    """Height along the slope of the gull's neck (cm, rest pose): under 22 the body, over 23.1 the head."""
    return p[:, 2] + 0.45 * (p[:, 0] - 8.5)


def gannet_base():
    """The gull with its short neck taken out and a smooth one put in, which gannet_shape() then draws out to a gannet's length."""
    s = gull_base()
    p = s.V / CM
    s.cut((neck_h(p) > 22.0) & (neck_h(p) < 23.15) & (p[:, 0] > 1.5)).largest(2)
    V, F = loft([(5.4, 0.0, 16.5, 4.8, 3.8), (6.6, 0.1, 19.4, 4.9, 4.4), (6.9, 0.2, 21.2, 4.35, 4.25), (7.2, 0.4, 22.0, 3.95, 3.95), (7.7, 0.65, 22.5, 3.85, 3.85), (8.3, 0.75, 23.0, 3.85, 3.7), (8.8, 1.1, 23.6, 3.75, 3.5), (9.0, 1.8, 24.6, 2.95, 2.5)], 90, 48)
    c = s.V[s.F].mean(1) / CM
    ok = np.nonzero((c[:, 0] > 7) & (c[:, 2] < 21) & (c[:, 2] > 15))[0]                      # its colour: the white breast's
    _, i = cKDTree(c[ok]).query(V[F].mean(1))
    i = ok[i]
    s.uv, s.im = np.concatenate([s.uv, s.uv[i]]), np.concatenate([s.im, s.im[i]])
    s.F = np.concatenate([s.F, F + len(s.V)])
    s.V = np.concatenate([s.V, V * CM])
    return s


def gannet_prep(pose):
    s = pose_scan(gannet_base(), pose)
    c = pose(np.array([[8.0, 1.0, 22.45]]) * CM)[0]
    s.soft = np.array([*c, 0.150, 1.0, 1.0, 0.75])                              # the new neck is melted into head and breast
    return s


def gannet_shape(P):
    """Gull (m, rest pose) -> gannet: a long cigar of a body, a column of a neck, a long flat head."""
    p = P / CM
    w = smooth(21.9, 23.2, neck_h(p)) * smooth(1.0, 2.0, p[:, 0])           # the stretch that becomes the neck
    neck = np.exp(-((p[:, 2] + 0.45 * (p[:, 0] - 8.5) - 21.8) / 2.0) ** 2)
    ax = np.interp(p[:, 2], [14, 18, 21, 24, 28], [6.5, 7.2, 8.0, 9.4, 9.6])
    q = p.copy()
    q[:, 0] = ax + (p[:, 0] - ax) * (1 - 0.20 * neck)
    q[:, 1] = p[:, 1] * (1 - 0.10 * neck)
    head = smooth(22.0, 23.4, neck_h(p))
    o = np.stack([q[:, 0] * 2.10, q[:, 1] * 1.26, q[:, 2] * 1.92], 1)
    c = np.array([10.2 * 2.10, 2.4 * 1.26, 25.0 * 1.92])
    o = c * head[:, None] + (o - c * head[:, None]) * (1 - head[:, None] * (1 - np.array([0.96, 1.00, 0.74])))
    o = o + np.stack([-2.0 * w, 0 * w, 10.5 * w], 1)
    tail = smooth(-10, -17, p[:, 0])                                       # drawn to a wedge
    o[:, 1] = o[:, 1] * (1 - 0.35 * tail)
    o[:, 0] -= 7.0 * tail
    return o * CM


def gannet_stand(P):
    q = gannet_shape(P)
    w = smooth(0.40, 0.50, q[:, 2] + 0.3 * (q[:, 0] - 0.17))
    return tilt(q, (-0.02, 0, 0.17), 9, (0.17, 0, 0.44), 2, w, -8) + np.array([0.02, 0, -0.088])


def gannet_sit(P):
    q = gannet_shape(P)
    w = smooth(0.40, 0.50, q[:, 2] + 0.3 * (q[:, 0] - 0.17))
    q = tilt(q, (-0.02, 0, 0.17), 25, (0.17, 0, 0.44), -20, w, 14) + np.array([0.0, 0, -0.159])
    q[:, 2] = np.where(q[:, 2] < 0.014, 0.014 - 0.55 * (0.014 - q[:, 2]), q[:, 2])
    return q


for _n, _p in (("gannet_standing", gannet_stand), ("gannet_sitting", gannet_sit)):
    PREP[_n] = lambda _p=_p: gannet_prep(_p)
    OPT[_n] = dict(tris=60000, pose=_p, voxel=0.0018, smooth=9)


def gannet_paint(name):
    standing = "standing" in name
    b = start(name, posed(name, GULL_FLOW), sharp=0.55)
    P = b.Q / CM
    x, y, z = P.T
    n1, n2, n3 = noise(b.P, 0.007, 21, 3), noise(b.P, 0.0008, 22, 2), noise(b.P, 0.03, 23, 3)
    L = lum(b.L)
    kn = (smooth(20.6, 21.6, neck_h(P)) * smooth(25.4, 24.2, neck_h(P)) * smooth(1.0, 3.0, x)).astype(np.float32)      # the part that is ours, not the scan's
    b.H = unit(b.H * (1 - kn[:, None]) + b.N * kn[:, None])
    L = L * (1 - kn) + b.blur(L, 14) * kn
    pose = OPT[name]["pose"]
    mv = rigid(pose, KB - KD * 0.8)
    # the head's own frame at the root of the bill
    e = 0.004
    p0 = KB * CM
    J = np.stack([(pose((p0 + d)[None])[0] - pose((p0 - d)[None])[0]) / (2 * e) for d in np.eye(3) * e], 1)
    U, _, Vt = np.linalg.svd(J)
    R0 = U @ Vt
    o = pose(p0[None])[0]
    fwd = unit(R0 @ KD)
    side = unit(np.cross([0, 0, 1.0], fwd))
    up = np.cross(fwd, side)
    q = (b.P - o) / CM
    u, s, v = q @ fwd, q @ side, q @ up
    headz = np.linalg.norm(q + 2.5 * fwd, axis=1)
    # plumage: white; black primaries; yellow-buff head
    ghost = np.maximum(ball(b.Q, (10.1, 4.4, 25.5), 0.9, 1.9), ball(b.Q, (12.65, 0.5, 26.3), 0.9, 1.9))[:, None]      # the gull's own eyes
    b.H = unit(b.H * (1 - ghost) + b.N * ghost)
    L = L * (1 - ghost[:, 0]) + b.blur(L, 12) * ghost[:, 0]
    prim = smooth(-8.2, -10.0, x + 0.8 * (z - 6) + 0.4 * (n1 - 0.5)) 
    over = smooth(-0.12, 0.12, z - np.interp(x, *GULL_TIP) + 0.25 * (n1 - 0.5))
    wing = gull_masks(P, n1)
    ln = lambda p: np.full(len(p), 0.040)  # noqa: E731
    T = tiles(b, ln, mask=(wing > 0.3) | (x < -8), seed=3, asp=0.40, gap=0.33)
    prim = by_feather(b, T, prim) * over
    tail = smooth(-12.5, -13.8, x) * (1 - prim)
    Lw, rw = evenlight(b, L, 1 - prim, 26, 0.80, 0.25, 3.0)
    c = np.array([0.725, 0.720, 0.705]) * (np.clip(Lw / rw, 0.35, 1.12) ** (0.50 - 0.26 * smooth(13, 9, headz)))[:, None]
    hm = smooth(12, 8, headz)[:, None]
    b.H = unit(b.H * (1 - 0.85 * hm) + b.N * 0.85 * hm)
    hx = smooth(24.0, 16.0, headz + 2.0 * (n3 - 0.5)) * smooth(2.0, 5.0, np.linalg.norm((q + 1.0 * fwd) * 1.0, axis=1) + 0.6 * (n1 - 0.5))
    crown = smooth(-3.0, 1.5, v) * smooth(-1.0, -5.0, u)
    yel = np.clip(hx * smooth(0.0, 0.6, (z - 20.5) / 4) * (0.55 + 0.6 * crown), 0, 1)
    c = c * mix(np.ones((len(x), 3), np.float32), np.array([0.97, 0.715, 0.34]), yel * 0.92)
    ink = np.array([0.036, 0.032, 0.030]) * (0.75 + 0.5 * n1)[:, None]
    c = mix(c, ink, prim)
    h, step, shaft, under = vane(b, T, length=0.009)
    hb = barbs(b, 0.00036, 0.009)
    on = (T["i"] >= 0) * np.clip(wing + prim + tail, 0, 1)
    rel = h * on + hb * (1 - on)
    r_ = np.random.default_rng(5).random(int(T["i"].max()) + 2)[T["i"]]
    c = c * (1 - 0.20 * under * on - 0.04 * shaft * on + 0.05 * (r_ - 0.5) * on + 0.25 * prim * smooth(0.14, 0.03, T["e"]) * on)[:, None]
    c = c * (1 + (0.06 + 0.06 * prim) * rel)[:, None]
    # soft clumps on the breast and neck
    cl_ = lic(b.P, b.F, 0.0045, 0.045, 61)
    c = c * (1 + 0.10 * (cl_ - 0.5) * (1 - on))[:, None]
    # bare black skin: round the eye, the lores, the line of the gape and of the chin
    eu, ev = -2.65, 1.30
    line = lambda pts, r0, r1: smooth(r1, r0, np.min([_seg(u, v, a, b_) for a, b_ in zip(pts[:-1], pts[1:])], 0) + 0.10 * (n1 - 0.5))  # noqa: E731
    ed = np.hypot((u - eu) * 0.92, v - ev)
    skin = np.maximum.reduce([smooth(0.98, 0.80, ed + 0.12 * (n1 - 0.5)), line([(eu, ev - 0.15), (0.2, 0.70)], 0.36, 0.55), line([(0.5, -0.20), (-2.2, -0.30), (-4.8, -0.72)], 0.12, 0.27), line([(0.5, -1.55), (-0.9, -1.75)], 0.10, 0.22),
                               smooth(-0.55, -0.25, u + 0.12 * (n1 - 0.5)) * (np.abs(v) < 3)])
    skin = skin * (headz < 9)
    c = mix(c, np.array([0.030, 0.032, 0.038]) * (0.8 + 0.5 * n2)[:, None], np.clip(skin, 0, 1))
    rough = (0.67 + 0.04 * rel - 0.16 * prim) * (1 - skin) + skin * (0.40 + 0.2 * n2)
    height = (0.055 * rel + 0.16 * step * on + 0.04 * shaft * on + 0.20 * (cl_ - 0.5) * (1 - on)) * (1 - skin) + 0.05 * skin * n2
    rgb = srgb(c)
    w = (headz > 12) * smooth(10, 8.5, z) * (x > -9) * (1 - prim)
    fe = loose(b, rgb, w, 90, lambda p: np.full(len(p), 0.024), asp=0.32, lift=(0.0, 0.05), gap=0.009, fluff=0.95)
    ec, en = [], []
    for sg in (1, -1):
        m = (np.abs(u - eu) < 0.18) & (np.abs(v - ev) < 0.18) & (s * sg > 0) & (headz < 9)
        i = np.nonzero(m)[0][np.argmax(s[m] * sg)]
        near_ = np.linalg.norm(b.P - b.P[i], axis=1) < 0.009
        ec.append(b.P[i] / CM)
        en.append(unit(unit(b.N[near_].mean(0)) + 0.25 * fwd))
    k0 = pose(np.array([[-0.004, 0.026, 0.088], [-0.018, -0.028, 0.085]])) / CM

    def parts(pt, sh):
        import species as SP
        SP.gannet_bill(pt, sh, "head")
        f = lambda V: o - fwd * 0.008 + up * 0.0008 + ((V - np.array([0.352, 0, 0.0125])) * 0.88) @ np.stack([fwd, side, up])  # noqa: E731
        for i in range(len(pt.mesh.v)):
            V, n = np.asarray(pt.mesh.v[i], float), np.asarray(pt.mesh.n[i], float)
            p = f(V)
            pt.mesh.n[i] = unit((f(V + n * 1e-4) - p) / 1e-4).astype(np.float32)
            pt.mesh.v[i] = p.astype(np.float32)
        if standing:
            webbed_feet(pt, sh, [k0[0] + [0, 0, 1.5], k0[1] + [0, 0, 1.5]], 0.088, (0.11, 0.105, 0.10), webcol=(0.085, 0.08, 0.08), r=0.0062, hind=0.35, leg_to=[(k0[0][0] + 1.4, k0[0][1] + 0.3, 0), (k0[1][0] + 0.2, k0[1][1] - 0.3, 0)], clawlen=0.012,
                        stripe=(0.45, 0.62, 0.42))
        eye_pair(pt, sh, ec, en, 0.64, (0.66, 0.72, 0.74), 0.34, (0.22, 0.42, 0.62), (0.07, 0.085, 0.11), opens=(50, 46, 50), reach=1.12, sink=0.3, rim_share=0.40)
    ship(b, name, "gannet", rgb, rough, height, fe, hard(parts))


def _seg(u, v, a, b):
    d = np.array(b, float) - a
    t = np.clip(((u - a[0]) * d[0] + (v - a[1]) * d[1]) / (d @ d), 0, 1)
    return np.hypot(u - a[0] - t * d[0], v - a[1] - t * d[1])


for _n in ("gannet_standing", "gannet_sitting"):
    PAINT[_n] = lambda _n=_n: gannet_paint(_n)


# ================================================================================================================ sea eagle
@reg(PREP, "sea_eagle_perched", tris=100000, voxel=0.0022)
def eagle_prep():
    s = Scan.load("wteagle")
    lo, hi = s.V.min(0), s.V.max(0)
    s.V = (s.V - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 2.4]) * 0.075
    s.turn((0, 0, 155), 1.0)
    return s.largest(1)


EAGLE_FLOW = [[(18, 0, 54), (8, 0, 57), (0, 0, 45), (-8, 0, 30), (-14, 0, 12), (-20, 0, -5), (-26, 0, -22)], [(16, 0, 48), (12, 0, 40), (10, 0, 28), (6, 0, 15), (2, 0, 5)],
              [(8, 26, 40), (0, 28, 25), (-8, 25, 5), (-12, 22, -20)], [(8, -26, 40), (0, -28, 25), (-8, -25, 5), (-12, -22, -20)], [(6, 14, 38), (-2, 16, 22), (-10, 14, 0)], [(6, -14, 38), (-2, -16, 22), (-10, -14, 0)]]


@reg(PAINT, "sea_eagle_perched")
def eagle_paint(name="sea_eagle_perched"):
    b = start(name, EAGLE_FLOW, sharp=1.0)
    P = b.P / CM
    x, y, z = P.T
    L = lum(b.L)
    n1, n2, n3 = noise(b.P, 0.007, 21, 3), noise(b.P, 0.0012, 22, 2), noise(b.P, 0.03, 23, 3)
    yb = b.L[:, 2] / np.maximum(b.L[:, 0], 1e-3)                                                # blue against red: low in yellow horn, high in the white tail
    white = smooth(0.42, 0.62, yb) * smooth(0.10, 0.22, L) * smooth(6, 2, z) * smooth(-4, -8, x)
    g = flatten_light(b, L, 45, 0.45)
    top = smooth(43, 49, z)
    g = g * (1 - top) + top * L * np.clip(np.median(L[top > 0.9]) / np.maximum(b.blur(L, 32), 1e-3), 0.4, 3.5) ** 0.85 * 1.25     # the lamp stood on the bird's right
    r = np.percentile(g, 94)
    v = np.clip(g / r, 0.02, 1.25)
    # umber to straw by the scan's own tone, most of the warm lamp taken out
    ramp = np.array([[0.0, 0.018, 0.014, 0.012], [0.18, 0.050, 0.036, 0.026], [0.45, 0.135, 0.095, 0.062], [0.75, 0.285, 0.215, 0.145], [1.0, 0.440, 0.355, 0.255], [1.3, 0.56, 0.48, 0.37]])
    c = np.stack([np.interp(v, ramp[:, 0], ramp[:, i]) for i in (1, 2, 3)], 1).astype(np.float32)
    pale = smooth(40, 52, z) * (0.0 if b.lofts else 1.0)
    c = c * np.array([1.06, 0.94, 0.80])                                                       # the warm brown of the photographed head
    c = mix(c, c * np.array([1.18, 1.17, 1.15]) + 0.02, pale)
    c = mix(c, np.array([0.70, 0.685, 0.64]) * np.clip(L / np.percentile(L[white > 0.5], 70), 0.25, 1.1)[:, None] ** 0.8, white)
    gr = b.L[:, 1] / np.maximum(b.L[:, 0], 1e-3)
    yellow = smooth(0.70, 0.80, gr) * smooth(0.34, 0.24, yb) * smooth(0.03, 0.07, L)
    u = (P - [15.2, -0.1, 54.5]) @ [0.888, 0.460, 0.0]                                           # along the bill: the head looks 27 degrees to its left
    bill = np.maximum(smooth(1.75, 2.15, u + 0.35 * (n1 - 0.5) - 0.22 * (54.2 - z)), yellow * smooth(0.7, 1.3, u) * smooth(51.9, 52.3, z) * smooth(54.0, 53.4, z)) * (z > 50)
    fc = np.minimum(np.linalg.norm((P - [11.5, 5.0, 3.0]) / [8.5, 5.0, 5.5], axis=1), np.linalg.norm((P - [11.5, -9.0, 0.8]) / [8.5, 5.0, 5.5], axis=1))
    feet = smooth(0.60, 0.70, gr) * smooth(0.34, 0.22, yb) * smooth(0.015, 0.04, L) * smooth(1.06, 0.92, fc)
    talon = smooth(1.0, 0.9, fc) * smooth(0.055, 0.030, b.L[:, 0]) * smooth(0.30, 0.45, yb) * smooth(9, 11, x) * 0
    branch = smooth(6.0, 7.5, x - 0.3 * np.maximum(0, z - 6)) * smooth(19, 17, z) * (1 - feet) * (1 - talon)
    tone = np.clip(L / 0.16, 0.45, 1.3)
    horn = np.array([0.60, 0.435, 0.105]) * (0.55 + 0.45 * tone)[:, None] * (0.88 + 0.24 * noise(b.P * [0.3, 1, 1], 0.0016, 24, 2))[:, None]
    horn = mix(horn, horn * np.array([0.82, 0.88, 1.6]), smooth(20.5, 23.5, x))
    gape = np.exp(-((z - (52.75 + 0.02 * (x - 18))) / 0.09) ** 2) * smooth(0.6, 1.2, u) * smooth(6.6, 6.0, u)
    nos = 0 * u
    horn = horn * (1 - 0.7 * gape)[:, None]
    horn = horn * np.clip(L / b.blur(L, 6), 0.45, 1.2)[:, None]
    c = mix(c, horn, bill)
    c = mix(c, np.array([0.58, 0.40, 0.07]) * np.clip(L / 0.13, 0.3, 1.25)[:, None], feet)
    c = mix(c, np.array([0.045, 0.040, 0.038]), talon)
    wood = np.array([0.235, 0.205, 0.172]) * np.clip(g / np.median(g[branch > 0.5]), 0.25, 2.2)[:, None] * (0.8 + 0.4 * n1)[:, None]
    wood = mix(wood, np.array([0.20, 0.176, 0.148]) * (0.55 + 0.9 * noise(b.P * [1, 0.25, 1], 0.004, 27, 3))[:, None], smooth(17.0, 18.6, x))   # its broken end was not scanned
    c = mix(c, wood, branch)
    b.X = np.cross(b.N, b.F)
    h = barbs(b, 0.00045, 0.012)
    pl = (1 - bill) * (1 - feet) * (1 - branch)
    c = c * (1 + 0.10 * h * pl)[:, None]
    rough = (0.66 + 0.05 * h) * pl + bill * (0.32 + 0.2 * n2) + feet * (0.45 + 0.2 * n2) + talon * 0.35 * (1 - feet) + branch * (0.82 + 0.1 * n2)
    height = 0.075 * h * pl + 0.05 * n2 * (bill + feet) + 0.14 * n1 * branch
    rgb = srgb(c)
    w = pl * (np.abs(b.N[:, 1]) + 0.3) * smooth(47, 43, z) * smooth(-22, -10, z) * (1 - white)
    fe = loose(b, rgb, w, 420, lambda p: np.interp(p[:, 2], [-0.1, 0.2, 0.5], [0.060, 0.050, 0.030]), asp=0.34, lift=(0.0, 0.07), gap=0.018, fluff=0.85)
    from scanbirds import eye_at
    (cl, nl), (cr, nr) = eye_at(b.P, 14.35, 54.15, 1, 0.9), eye_at(b.P, 16.5, 54.9, -1, 0.9)
    ey = crown_eyes(b)

    def parts(pt, sh):
        if ey:                                                                   # the photographed head: pale straw eye under a heavy brow
            (cl_, cr_), (nl_, nr_) = ey
            return eye_pair(pt, sh, (cl_ + nl_ * 0.12, cr_ + nr_ * 0.12), (nl_, nr_), 0.95, (0.66, 0.50, 0.16), 0.40, (0.42, 0.31, 0.10), (0.46, 0.33, 0.10), opens=(46, 42, 50), tilt=-0.10, reach=1.12, sink=0.3, rim_share=0.26)
        eye_pair(pt, sh, (cl, cr), (nl, nr), 0.86, (0.70, 0.56, 0.20), 0.40, (0.30, 0.24, 0.12), (0.20, 0.17, 0.12), opens=(44, 42, 48), tilt=-0.12, reach=1.10, sink=0.3)
    ship(b, name, "sea_eagle", rgb, rough, height, fe, hard(parts))


# ================================================================================================================ guillemots in a row
def weld_join(name, items, base_from, extra=(), thin=1.0):
    """Copies of finished birds side by side in one mesh, sharing one set of textures. items: [(yaw deg, (x, y) m, mirrored, head turn deg)]"""
    import json
    z = dict(np.load(os.path.join(W, base_from + ".npz")))
    meta = json.loads(str(z["meta"]))
    if thin < 1:                                                              # fewer faces in the body: many birds in one file
        a, b = (os.path.join(W, base_from + s) for s in ("_t0.npz", "_t1.npz"))
        k = z["m"] == 0
        ids, inv = np.unique(z["f"][k], return_inverse=True)
        np.savez(a, v=z["v"][ids], uv=z["uv"][ids], f=inv.reshape(-1, 3))
        here = os.path.dirname(os.path.abspath(__file__))
        if not os.path.exists(b):                                             # needs Blender, and this may run inside a slot already: leave the job for multi.py and come again
            open(os.path.join(W, name + "_next.txt"), "w").write("\n".join([os.path.join(here, "thin.py"), "--", a, b, str(thin)]))
            sys.exit(10)
        t = np.load(b)
        o = len(z["v"])
        z.update(v=np.concatenate([z["v"], t["v"]]), n=np.concatenate([z["n"], t["n"]]), uv=np.concatenate([z["uv"], t["uv"]]), f=np.concatenate([z["f"][~k], t["f"] + o]), m=np.concatenate([z["m"][~k], np.zeros(len(t["f"]), z["m"].dtype)]))
        os.remove(a), os.remove(b)
    v0, n0, uv, f, m = (z[k] for k in ("v", "n", "uv", "f", "m"))
    out = []
    for yaw, (dx, dy), mir, hd in items:
        v, n = v0.astype(float).copy(), n0.astype(float).copy()
        if hd:
            w = smooth(0.255, 0.315, v[:, 2])
            piv = np.array([v[v[:, 2] > 0.33][:, 0].mean() - 0.02, v[v[:, 2] > 0.33][:, 1].mean() * 0.5, 0.29])
            q = turnabout(v, piv, (0, 0, 1), hd, w)
            n = unit((turnabout(v + n * 1e-4, piv, (0, 0, 1), hd, w) - q) / 1e-4)
            v = q
        ff = f.copy()
        if mir:
            v[:, 1], n[:, 1], ff = -v[:, 1], -n[:, 1], ff[:, ::-1]
        a = np.radians(yaw)
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        v, n = v @ R.T + [dx, dy, 0], n @ R.T
        for i, mt in enumerate(meta["mats"]):
            k = m == i
            ids, inv = np.unique(ff[k], return_inverse=True)
            out.append((v[ids], n[ids], uv[ids], inv.reshape(-1, 3), mt, meta["tex"][i]))
    join(os.path.join(W, name + ".npz"), out + list(extra))


from scanbirds import turnabout  # noqa: E402

PREP["guillemot_row"] = None
PAINT["guillemot_row"] = lambda: weld_join("guillemot_row", [(6, (0, 0.44), False, 0), (-14, (0.02, 0.25), True, -10), (10, (-0.015, 0.075), False, 22), (170, (0.03, -0.10), True, 8), (-8, (0.0, -0.275), True, 26), (12, (0.015, -0.455), False, -14)], "guillemot_standing", thin=0.33)


# ================================================================================================================ the kittiwake's nest
NEST = 3.25


@reg(PREP, "kittiwake_nest", tris=46000, dirs=16, blur=40)
def nest_prep():
    """A feral pigeon's nest, caked in its owners' dung: the same thing a kittiwake builds. Its hanging straws are cut; origin at the bottom middle."""
    s = Scan.load("nest")
    s.V = (s.V - [-2.6985, 9.258, -2.7665]) * NEST
    s.cut(s.V[:, 2] < 0.0).largest(1)
    return s


@reg(PAINT, "kittiwake_nest")
def nest_paint(name="kittiwake_nest"):
    b = start(name, [[(0, 0, 12), (10, 0, 10), (15, 0, 6), (8, 0, 0)]], sharp=1.0)
    L = lum(b.L)
    g = b.blur(L, 25)
    k = np.clip(np.median(g) / np.maximum(g, 1e-3), 0.6, 4.5) ** 0.8                              # its underside was scanned in the dark
    c = b.L * k[:, None]
    c = c * 1.9 * (np.clip(lum(c) / np.median(lum(c)), 0.02, 8) ** -0.50)[:, None]                 # the shade in its cracks is the lamp's
    v = np.clip(L * k / np.median(L * k), 0, 3)
    sat = 1 - c.min(1) / np.maximum(c.max(1), 1e-3)
    n1, n2 = noise(b.P, 0.006, 21, 3), noise(b.P, 0.03, 22, 3)
    dung = smooth(1.2, 2.0, v) * smooth(0.45, 0.25, sat)
    c = mix(c, np.array([0.62, 0.60, 0.55]) * np.clip(v / 2.6, 0.4, 1.15)[:, None], dung * 0.42)
    run = smooth(0.60, 0.72, noise(b.P * [1, 1, 0.22], 0.012, 23, 3)) * smooth(0.11, 0.08, b.P[:, 2])  # whitewash down the outside
    c = mix(c, np.array([0.60, 0.585, 0.53]) * np.clip(v, 0.45, 1.2)[:, None], run * 0.38)
    c = c * mix(np.ones((len(L), 3), np.float32), np.array([0.92, 1.02, 0.78]), smooth(0.5, 0.65, n2) * (1 - dung) * 0.7)   # some of the weed is still green
    mud = smooth(0.17, 0.05, lum(c))                                       # what the scan shows black is mud, peat and dead weed
    c = mix(c, mix(np.array([0.155, 0.108, 0.066]), np.array([0.205, 0.165, 0.092]), n2) * (0.55 + 0.75 * np.clip(L / np.maximum(g, 1e-4), 0.3, 1.6))[:, None], mud * 0.85)
    c = np.clip(c, 0.03, 0.72)
    ship(b, name, "kittiwake_nest", srgb(c), 0.86 - 0.08 * dung + 0.06 * (n1 - 0.5), 0.35 * np.clip(v, 0, 2) + 0.2 * n1, ao=np.clip(L / np.maximum(g, 1e-4), 0.35, 1) ** 0.5)


def on_nest():
    """The sitting bird on it, one file."""
    import json
    out = []
    for n, dz, yaw in (("kittiwake_nest", 0.0, 0), ("kittiwake_sitting", SEAT, 25)):
        z = np.load(os.path.join(W, n + ".npz"))
        meta = json.loads(str(z["meta"]))
        a = np.radians(yaw)
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        for i, mt in enumerate(meta["mats"]):
            ids, inv = np.unique(z["f"][z["m"] == i], return_inverse=True)
            t = meta["tex"][i]
            v, n_ = z["v"][ids].astype(float), z["n"][ids]
            if dz:                                                                 # tipped forward, the tail over the rim, the head kept level
                piv = np.array([-0.11, 0.0, 0.05])
                w = smooth(0.150, 0.115, v[:, 2] - 0.35 * np.minimum(v[:, 0] + 0.06, 0))
                q = turnabout(v, piv, (0, 1, 0), 15, w)
                n_ = unit((turnabout(v + n_ * 1e-4, piv, (0, 1, 0), 15, w) - q) / 1e-4)
                v = q + [0.125, 0, 0.022]
            out.append((v @ R.T + [0, 0, dz], n_ @ R.T, z["uv"][ids], inv.reshape(-1, 3), mt, t))
    join(os.path.join(W, "kittiwake_on_nest.npz"), out)


SEAT = 0.086
PREP["kittiwake_on_nest"], PAINT["kittiwake_on_nest"] = None, on_nest

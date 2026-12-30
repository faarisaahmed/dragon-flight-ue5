"""The hunters' camp (Data/Photoreal/Hunt): same names, origins and sizes as Data/Hunt."""
import numpy as np

import boats as O
import hb as H
import round3 as R3
import bind as BD
import nets as N
import pieces_boats as PB
import pieces_harbour as PH
from hb import At, B, DW, EG, Geo, HEMP, HW, IRON, LB, NY, NZ, R, SP, T, TP, TROPE, X, Z3, frame, lash, norm, rotz, smooth, st, tint
from pieces_harbour import billet, chain, embers, fireplace, grass, lathe, packing, post, stake, straw

LEA = "TarredLeather"
CART = dict(axle_x=-.20, wheel_r=.65, wheel_y=1.45, bed_x0=-2.30, bed_x1=1.90, hw=1.30, deck_z=.95, cage_h=2.80, door_w=1.50, door_h=2.40)


def fork(g, x, y, z, rng, d=.05, spread=.13, rise=.17, ax=(0, 1, 0), mat=LB, col=(.55, .85)):
    ax = np.asarray(ax, float)
    for s in (-1, 1):
        B.log(g, np.array([x, y, z - .06]), np.array([x, y, z + rise]) + ax * s * spread, d * 1.5, d * 1.4, rng, mat, checks=1, col=tint(rng, *col), taper=.30, bow=.01, nc=14)


def net_rack(rng):
    """Throw-nets over a rail on three forked posts; stone sinkers along their hems."""
    g = Geo()
    for x in (-2.4, 0, 2.4):
        ln = rng.normal(0, .02)
        post(g, x, 0, -.18, 2.34, .14, rng, LB, lean=(ln, 0), checks=4, col=(.55, .85))
        fork(g, x + ln, 0, 2.32, rng, d=.05, spread=.12, rise=.16)
        packing(g, (x, 0), rng, 7, .23)
    _, _, r0 = H.lay(g, (-2.95, 0, 2.385), (2.95, .01, 2.375), .105, .10, rng, DW, (0, 0, -1), checks=3, col=tint(rng, .65, .95))
    _, _, r1 = H.lay(g, (-2.85, .115, 1.30), (2.85, .115, 1.33), .085, .08, rng, DW, (0, -1, 0), checks=2, col=tint(rng, .65, .95)); r0_, r1_ = (lambda x: r0(x, 0)), (lambda x: r1(x, 0))
    for x in (-2.4, 0, 2.4):
        lash(g, r1_(x), (1, 0, 0), Z3, .040, rng, turns=6, d=.013, r2=.068)
        H.seizing(g, r0_(x) - [0, 0, .20], Z3, .068, .07, .012, rng, tail=True)
    for a, b, dr, ov, kd in ((-2.3, -.18, 1.42, 1.30, "bark"), (.2, 2.28, 1.72, 1.15, "old")):
        net, x = N.hung(g, r0_(a), r0_(b), rng, drop=dr, over=ov, rail=.062, wood=.052, kind=kd, open_=.13, bar=.10, r=.0019, bunch=.7)
        for row in (0, -1):
            k = net.k[:, row]
            for i in range(2, net.nw - 1, 3):
                N.sinker(g, x[k[i]] - [0, 0, .035], rng, .028)
    N.hung(g, r1_(-2.0), r1_(-.9), rng, drop=.62, over=.5, rail=.050, wood=.042, kind="pale", open_=.12, bar=.07, r=.0015)
    H.laid(g, H.spline([r1_(x_) + np.array([0, dy, dz]) for x_, dy, dz in ((1.2, .050, .02), (1.25, .062, -.25), (1.4, .062, -.46), (1.55, .062, -.25), (1.60, .050, .02), (1.62, 0, .053), (1.66, -.054, -.1), (1.8, -.062, -.33), (1.95, -.062, -.1), (2.0, -.04, .035))], .02), .022, HEMP, rng, (.62, .54, .43), sides=10, fuzz=60, per=.4)
    N.heap(g, (.75, .62, 0), .32, .19, rng, n=(44, 30), bar=.09, r=.0017, floats=0, stones=8, kind="old")
    grass(g, [(-2.4, 0), (0, 0), (2.4, 0), (.75, .62)], rng, 26, .26)
    return g


def brazier(rng):
    """Riveted iron fire-basket on a forged tripod; the coals are their own slot (HB_Coals) for the game to light."""
    g = Geo()
    zr, zb = 1.45, 1.08
    ra, rb = .30, .20
    a3 = (.35, 2.45, 4.54)
    for i, a in enumerate(a3):
        d = np.array([np.cos(a), np.sin(a), 0]); q = np.array([-d[1], d[0], 0])
        H.bar(g, [d * .60 + [0, 0, .008], d * .565 + [0, 0, .010], d * .53 + [0, 0, .030], d * .505 + [0, 0, .12]] + [d * np.interp(z_, [.12, zr], [.505, ra + .020]) + [0, 0, z_] for z_ in (.4, .7, 1.0, 1.26, zr, zr + .035)], .026, .024, rng, up=q, taper=[2.1, 1.8, 1.1, 1, 1, 1, 1, 1, 1, .95])
    for z, r, w in ((.42, .452, .028),):
        t = np.linspace(0, 6.2832, 49)
        H.sweep(g, IRON, np.stack([np.cos(t) * r, np.sin(t) * r, 0 * t + z], 1), np.stack([np.cos(t), np.sin(t), 0 * t], 1), np.repeat([Z3], 49, 0), H.rrect(.008, w, .002), .8, caps=False)
    for z, w, o in ((zr, .045, .0), (1.26, .035, .0), (zb + .01, .035, 0)):
        r = np.interp(z, [zb, zr], [rb, ra])
        t = np.linspace(0, 6.2832, 65)
        H.sweep(g, IRON, np.stack([np.cos(t) * (r + .006), np.sin(t) * (r + .006), 0 * t + z + .004 * np.sin(t * 2 + z * 9)], 1), np.stack([np.cos(t), np.sin(t), 0 * t], 1), np.repeat([Z3], 65, 0), H.rrect(.007, w, .002), .85, caps=False)
    n = 15
    P, Nn = [], []
    for i in range(n):
        t = i / n * 6.2832; d = np.array([np.cos(t), np.sin(t), 0])
        H.bar(g, [d * .03 + [0, 0, zb - .035], d * rb * .6 + [0, 0, zb - .03], d * (rb - .01) + [0, 0, zb + .0], d * (np.interp(1.26, [zb, zr], [rb, ra]) - .004) + [0, 0, 1.26], d * (ra - .002) + [0, 0, zr + .012]], .024, .007, rng, up=np.array([-d[1], d[0], 0]) * 0 + d * 1.0 + Z3 * .01, wob=.08)
        for z in (zr, 1.26):
            P.append(d * (np.interp(z, [zb, zr], [rb, ra]) + .010) + [0, 0, z]); Nn.append(d)
    H.rivets(g, P, Nn, .009, .006, rng, col=.7)
    lathe(g, IRON, (0, 0, zb - .045), [(.001, 0), (.06, 0), (.10, .004), (.10, .010), (.001, .010)], 24, col=.7)
    embers(g, (0, 0, zb + .02), .185, rng, 130, h=.06, size=(.035, .075), mat="HB_Embers")
    embers(g, (0, 0, zb + .15), .235, rng, 170, h=.10, size=(.030, .085), mat="HB_Embers")
    a = np.linspace(0, 6.2832, 30); rr = np.array([0, .5, 1.0])[:, None]
    Q = np.stack([rr * np.cos(a) * .24, rr * np.sin(a) * .24, zb + .135 + .05 * (1 - rr ** 2) + .012 * H.nz(rr * np.cos(a) * 4, rr * np.sin(a) * 4)], -1)
    st.sheet(g, "HB_Embers", Q, Q[..., :2] / st.tile("HB_Embers"), .8, out=(0, 0, 1))
    for i in range(3):
        t = 1.1 + i * 2.1; d = np.array([np.cos(t), np.sin(t), 0])
        PH.burnt(g, rng, d * .02 + [0, 0, 1.31], d * .31 + [0, 0, 1.52], .035)
    g.paint(lambda P_, N_: np.clip(1 - .55 * np.exp(-((P_[:, 2] - 1.42) / .20) ** 2)[:, None] * np.array([.9, 1, 1]), .1, 1), (IRON,))
    for i in range(16):
        t = rng.random() * 6.28; r = .5 * rng.random() ** .6
        PH.lump(g, np.array([np.cos(t) * r, np.sin(t) * r, .008]), rng.uniform(.012, .035), rng, "AshCharcoal", .35)
    for a in a3:
        X.loose(g, (np.cos(a) * .64, np.sin(a) * .64), .13, rng)
    return g


def hearth(rng):
    g = Geo()
    fireplace(g, (0, 0, 0), .74, rng, w=(.28, .42), wood=7, coals=130)
    for i in range(3):
        PH.TP_split(g, rng, (1.45, -.55 + .1 * i), 5, yaw=.3 + i * .2) if i == 0 else None
    return g


def chips(g, rng, c, r0, r1, n, z=.004, ground=None):
    """axe chips: thin splinters of fresh wood, thickest near the block"""
    for i in range(n):
        a, r = rng.random() * 6.283, r0 + (r1 - r0) * rng.random() ** 1.7
        L = rng.uniform(.015, .07) * rng.uniform(.6, 1.1); w = L * rng.uniform(.22, .55); t = rng.uniform(.002, .006)
        p = np.array([c[0] + np.cos(a) * r, c[1] + np.sin(a) * r, z + t + .010 * rng.random()])
        if ground is not None:
            p[2] += ground(p[0], p[1])
        M = rotz(rng.random() * 6.28) @ PH.tilt(rng.normal(0, .22), rng.normal(0, .22))
        u = np.linspace(-1, 1, 5); hw = w / 2 * np.interp(u, [-1, -.5, .4, 1], [.35, 1, .85, .25]) * rng.uniform(.8, 1.2, 5); zc = t * .5 + .10 * L * u ** 2 * rng.uniform(-1, 1); th = t * np.interp(u, [-1, 0, 1], [.25, 1, .15])
        R = np.stack([np.stack([u * L / 2, -hw, zc], 1), np.stack([u * L / 2, hw, zc], 1), np.stack([u * L / 2, hw * .8, zc + th], 1), np.stack([u * L / 2, -hw * .8, zc + th], 1)], 1)
        R = R[:, [0, 1, 2, 3, 0]] @ M.T + p
        uv = np.stack(np.broadcast_arrays(np.array([0, w, w + t, 2 * w + t, 2 * w + 2 * t])[None], (u * L / 2)[:, None]), -1) / st.tile("FreshSplitWood") + rng.random(2)
        st.sheet(g, "FreshSplitWood", R, uv, np.array([1, .95, .86]) * rng.uniform(.62, 1.05), away=p + [0, 0, t * .6])


def chop_block(rng):
    """An oak round scarred on top, split billets round it, chips trodden into the ground."""
    import scankit
    g = Geo()
    H.place(g, scankit.geo("chop"), (0, 0, -.035), rotz(2.1) @ PH.tilt(.02, -.035), 1.05, (.92, .88, .84))
    b = lambda p, d, r: TP.split_wood(g, rng, p, d, r)  # noqa: E731
    b((.05, -.06, .475), (.01, .02, .36), .062)                                                      # one stands on the block
    b((.40, .12, .045), (.16, .36, .015), .058); b((.52, .05, .045), (.20, .34, .0), .055); b((.44, .16, .125), (.22, .33, -.02), .052)
    b((-.48, .26, .05), (.12, .36, .0), .060); b((-.62, .12, .045), (.30, .26, .01), .052); b((.02, -.62, .05), (.36, .10, .0), .058); b((-.42, -.38, .045), (.10, -.34, .0), .055)
    chips(g, rng, (0, 0), .24, .85, 230)
    for i in range(70):                                                                              # bark crumbs
        a, r = rng.random() * 6.283, .22 + .6 * rng.random(); PH.lump(g, (np.cos(a) * r, np.sin(a) * r, .004), rng.uniform(.008, .022), rng, LB, rng.uniform(.4, .8), flat=.3)
    grass(g, [(np.cos(a) * .21, np.sin(a) * .21) for a in np.linspace(0, 6, 9)], rng, 12, .07, L=.10)
    return g


def hide_sheet(P, g, uv, col, rng, t=.004, mat="RawHide", col2=(.8, .7, .55), flip=False):
    H.shell(g, mat, P, t, np.asarray(uv) / st.tile(mat), np.clip(col, 0, 1), col2=np.asarray(col2, float), flip=flip)


def fleece(g, rng, c, L=1.1, W=.75, yaw=0.0, col=(1, .95, .85), h=.05, ground=None, n=None):
    """Sheepskin lying at c."""
    import furs
    M = rotz(yaw); c = np.asarray(c, float)

    def place(x, y, z):
        q = np.stack([x, y, 0 * x], -1) @ M.T + c
        q[..., 2] += z + (ground(x, y) if ground else .006 * NZ(np.stack([x * 5, y * 5, 0 * x + c[1] * 9], -1), 1.0, 2) + .006)
        return q
    furs.pelt(g, rng, place, L, W, col, wool=h * .95, h=h * .45, n=n or int(2700 * L * W / .8))


def bedroll(g, rng, c, L=.75, r=.12, yaw=0.0, col=(.55, .42, .32), mat="Wadmal"):
    k = Geo()
    n = 5.0
    a = np.linspace(0, 6.283 * n, 150)
    rr = r * (.18 + .82 * a / a[-1])
    x = np.linspace(-L / 2, L / 2, 22)
    A, X_ = np.meshgrid(a[90:], x, indexing="ij"); Rr = np.repeat(rr[90:, None], 22, 1)
    w = 1 + .06 * H.nz(X_ * 7, np.cos(A) * 1.5, np.sin(A) * 1.5) - .16 * np.exp(-((np.abs(X_) - L * .27) / .03) ** 2)
    P = np.stack([X_, np.cos(A) * Rr * w, np.sin(A) * Rr * w * .88 + r * .86], -1)
    st.sheet(k, mat, P, np.stack([A * r, X_], -1) / .45, np.array(col), out=P - np.array([0, 0, r * .86]) * [0, 0, 1] - np.stack([X_, 0 * X_, 0 * X_], -1))
    for s in (-1, 1):                                                         # the spiral end
        q = np.stack([0 * a + s * (L / 2 - .004) + .006 * np.sin(a * 3), np.cos(a) * rr, np.sin(a) * rr * .88 + r * .86], 1)
        st.tube(k, mat, q, .0055, 5, np.array(col) * .8, cap=False)
        t = np.linspace(0, 6.2832, 30)
        Q = np.stack([np.repeat((s * (L / 2 - .02)), 60).reshape(2, 30), np.stack([0 * t, np.cos(t) * r * .95]), np.stack([0 * t + r * .86, np.sin(t) * r * .84 + r * .86])], -1)
        st.sheet(k, mat, Q, Q[..., 1:] / .45, .25, out=(s, 0, 0))
    for s in (-1, 1):
        t = np.linspace(0, 6.283 * 2, 40)
        st.rope(k, np.stack([s * L * .27 + (t / 12.6 - .5) * .014, np.cos(t) * r * .90, np.sin(t) * r * .80 + r * .86], 1), .009, LEA, 5, .9)
    g.join(k.moved(rotz(yaw), c))


import grounds as GR  # noqa: E402


def turf_quilt(g, rng, surf, y0, y1, s0, s1, nn, res=.026, th=.115):
    """Sods laid close as shingles on a roof and grown together: every sod its own height, tone and tilt, sunk seams between, raw earth at the cut edges, grass combed downhill.
    surf(y, s, off): the roof plane, s running down it, off outward."""
    ny, ns = int((y1 - y0) / res), int((s1 - s0) / res); y, s_ = np.meshgrid(np.linspace(y0, y1, ny), np.linspace(s0, s1, ns), indexing="ij"); ph = rng.random() * 50
    q = np.stack([y, s_, 0 * y + ph], -1); yw, sw = y + .09 * NZ(q * 2.2, 1.0, 2) + .018 * NZ(q * 11, 1.0, 1), s_ + .10 * NZ(q * 1.9 + 9, 1.0, 2) + .018 * NZ(q * 11 + 5, 1.0, 1)
    rw = .40; r = np.floor((sw - s0) / rw).astype(int); jt = rng.random(40) * 5; w = .52; c = np.floor((yw + jt[r]) / w).astype(int)
    fy, fs = (yw + jt[r]) / w - c, (sw - s0) / rw - r; e = np.minimum(np.minimum(fy, 1 - fy) * w, np.minimum(fs, 1 - fs) * rw)                       # distance to the seam
    hsh = lambda k: np.modf(np.abs(np.sin(r * 127.1 + c * 311.7 + k * 74.7) * 43758.5))[0]  # noqa: E731
    seam = np.exp(-(e / .020) ** 2)
    o = th * (.80 + .35 * hsh(1)) + .030 * (fs - .4) + .016 * (hsh(2) - .5) * (fy - .5) * 4 - .032 * seam * (.2 + .9 * hsh(3)) + .022 * NZ(q * 3.2, 1.0, 3) + .010 * NZ(q * 13, 1.0, 2)
    rim = np.minimum(np.minimum(y - y0, y1 - y), np.minimum(s_ - s0, (s1 - s_) + .3)); o = o + .045; o = .066 + (o - .066) * np.sqrt(np.clip(rim / .055 * (1 + .5 * NZ(q * 8, 1.0, 2)), 0, 1)) + .012 * NZ(q * 16, 1.0, 2) * smooth(rim, .1, .02) * (rim > 0)
    P = surf(y, s_, o)
    c_ = (.74 + .34 * hsh(4))[..., None] * (1 + .10 * NZ(q * 2.2, 1.0, 3))[..., None] * np.array([1, 1, 1]) * (1 - .30 * seam * hsh(3))[..., None]
    dry = (smooth(hsh(5), .55, .9) * .55 + .35 * np.clip(NZ(q * 1.3 + 4, 1.0, 2), 0, 1))[..., None]; c_ = c_ * (1 - dry) + dry * c_ * np.array([1.28, 1.02, .70])
    ed = rim + .020 * NZ(q * 6, 1.0, 2) < .050
    for m_, sel, cc in (("LivingTurf", ~ed, c_), ("HB_TurfCrumb", ed, np.array([1.0, .92, .84]) * (.45 + 7 * np.clip(rim, 0, .07))[..., None])):                       # raw earth where the sods were cut
        st.sheet(g, m_, P, np.stack([y, s_ + o], -1) / (st.tile(m_) if m_ == "LivingTurf" else 1.3), np.clip(cc, 0, 1), out=nn); GR.drop_(g, m_, sel.ravel())
    st.sheet(g, "HB_TurfCrumb", surf(y, s_, np.full(y.shape, .066)), np.stack([y, s_], -1) / 1.3, .55, out=-nn)                                     # what shows between the rafters
    p, N_, uv, ti, tj = __import__("furs").on(P, rng, 21000, keep=.25 + (1 - seam) * smooth(rim, -.01, .06)); cl = NZ(p * 5 + ph, 1.0, 2); ln = rng.gamma(6, .013, len(p)) * (1 + .7 * cl).clip(.35, 2) * 1.25
    az = np.where(rng.random(len(p)) < .72, np.pi + rng.normal(0, .75, len(p)), rng.random(len(p)) * 6.283); dead = rng.random(len(p)) < .38 + .25 * cl
    T.blades(g, rng, p - nn * .008, az, ln, rng.uniform(.0028, .0052, len(p)), rng.uniform(.15, 1.05, len(p)), rng.uniform(.5, 1.5, len(p)), np.where(dead, rng.choice(T.DEAD, len(p)), rng.choice(T.GREEN, len(p))), 3, tint=.64)


def pole_at(g, c, ax, reach):
    """middle of the pole that runs along ax near c, or None"""
    f = BD.pole(g, np.asarray(c, float), ax, reach, r=.05); return None if f is None else (f[2].max(0) + f[2].min(0)) / 2


def leanto(rng):
    """Hides on rafters under laid sods, open to +X; fleeces and bed-rolls within."""
    g = Geo()
    W, H0, xf, xb = 4.5, 2.2, 1.30, -1.75
    for s in (-1, 1):
        post(g, xf, s * 1.95, -.15, H0 + .0, .14, rng, LB, checks=4, col=(.5, .8))
        fork(g, xf, s * 1.95, H0 - .02, rng, d=.055, spread=.12, rise=.17, ax=(1, 0, 0))
        packing(g, (xf, s * 1.95), rng, 6, .22)
    B.log(g, (xf, -W / 2 - .28, H0 + .055), (xf, W / 2 + .28, H0 + .045), .15, .145, rng, LB, checks=4, col=tint(rng, .5, .8), taper=.12, bow=.02)
    ya = np.linspace(-2.18, 2.18, 8)
    for y in ya:
        B.log(g, (xb, y, -.12), (xf + .36, y + rng.normal(0, .04), H0 + .34), .10, .095, rng, LB, checks=2, col=tint(rng, .45, .75), taper=.15, bow=.015)
    for t in (.28, .55, .80):
        p = lambda q: np.array([xb + (xf + .36 - xb) * q, 0, -.12 + (H0 + .46) * q])  # noqa: E731
        B.log(g, p(t) + [-.05, -W / 2 - .1, .06], p(t) + [-.05, W / 2 + .1, .06], .06, .055, rng, LB, checks=1, col=tint(rng, .45, .75), taper=.1)
    # roof plane
    e0, e1 = np.array([xf + .46, 0, H0 + .46]), np.array([xb - .22, 0, -.02])
    d = norm(e1 - e0); nn = norm(np.array([-d[2] * -1, 0, d[0]]) * -1); nn = nn if nn[2] > 0 else -nn
    Ls = np.linalg.norm(e1 - e0)

    def surf(y, s, off):
        return e0 + d * s[..., None] + nn * np.asarray(off)[..., None] + np.stack([0 * y, y, 0 * y], -1)
    # hides: five skins lapped, sagging between rafters, ragged along the front
    for i in range(5):
        yc = -1.98 + .99 * i
        u, v = np.meshgrid(np.linspace(-.64, .64, 44), np.linspace(0, 1, 60), indexing="ij")
        y = yc + u
        frt = -.10 - .10 * NZ(np.stack([y * 3.1, 0 * y + i * 7, 0 * y], -1), 1.0, 4) + .03 * np.cos(u * 4)
        s = frt + v * (Ls + .06 - frt)
        ph = (y + 2.18) / (4.36 / 7) * np.pi
        pr = np.abs(s[..., None] - Ls * (1 - np.array([.28, .55, .80]))).min(-1); sag = -.030 * np.sin(ph) ** 2 * (1 - v ** 3) - (.040 + .02 * (i % 3)) * np.sin(ph) ** 2 * smooth(pr, .02, .30) * smooth(s, -.05, .35) - .10 * smooth(s, .32, -.05) * (.4 + .6 * np.sin(ph) ** 2)
        off = .040 + sag + .010 * (i % 2) + .012 * H.nz(y * 5, s * 5) + .06 * np.exp(-(s - frt) / .06) * -1
        P = surf(y, s, off)
        q = np.stack([y, s, 0 * y], -1)
        c = np.array([(.52, .36, .25), (.72, .58, .42), (.40, .28, .20), (.80, .68, .52), (.55, .40, .28)][i]) * (1 + .22 * NZ(q * 1.6 + i * 7, 1.0, 3))[..., None]
        fl = np.cross(P[1, 0] - P[0, 0], P[0, 1] - P[0, 0]) @ nn < 0
        hide_sheet(P, g, np.stack([y, s], -1), c * .55, rng, col2=np.array([.62, .50, .36]) * .8, flip=fl)
        m_ = 11; import furs
        furs.coat(g, rng, P[:, :m_], c[:, :m_], 900, L=.036, W=.026, mat="HB_FellMat", cmat="HB_FellCards", rows=(0, 1, 2), tile=.25, uv=np.stack([y, -s], -1)[:, :m_], s=-1 if fl else 1, lay=lambda p, N_: np.array([1.0, 0, -.5]) + .5 * NZ(p * 5, 1.0, 2)[:, None] * np.array([0, 1.0, 0]))         # what sticks out past the turf still has its hair
        for uu in (-.55, 0, .55):
            a = surf(np.array(yc + uu), np.array(-.02), np.array(.02))
            st.rope(g, H.spline([a, a + [-.10, 0, -.16], [xf + .02, yc + uu, H0 + .13], [xf - .09, yc + uu, H0 + .03], [xf, yc + uu, H0 - .03]], .02), .008, LEA, 5, .9)
    turf_quilt(g, rng, surf, -W / 2 - .14, W / 2 + .12, .30, Ls + .06, nn)
    for i in range(11):
        X.loose(g, (xb - .30 + rng.normal(0, .06), -2.3 + 4.6 * i / 10), rng.uniform(.26, .40), rng, z=.02)
    for i in range(5):                                                       # stones and a pole hold the sods
        q = surf(np.array(rng.uniform(-2, 2)), np.array(rng.uniform(.8, 2.4)), np.array(.22)); X.loose(g, q[:2], .2, rng, z=q[2], sink=.1)
    # side hides: laced to the end rafter through slits, pegged at the foot, their free edges dried into a curl
    import furs
    for s in (-1, 1):
        u, v = np.meshgrid(np.linspace(0, 1, 96), np.linspace(0, 1, 84), indexing="ij"); lb = lambda w, k: NZ(np.stack([w * k, 0 * w + s * 7, 0 * w], -1), 1.0, 3)  # noqa: E731
        a = np.array([xb + .15, s * (W / 2 + .02), .02]); b = np.array([xf - .55, s * (W / 2 + .06), 1.72]); c = np.array([xf - .55, s * (W / 2 + .30), .0]); scal = np.abs(np.sin(u * 7 * np.pi))
        top = a + (b - a) * u[..., None] - Z3 * (.030 * scal * smooth(u, .02, .15))[..., None]; bot = a + (c - a) * u[..., None]; P = top + (bot - top) * v[..., None]; ln_ = np.linalg.norm(top - bot, axis=-1)
        q = np.stack([P[..., 0] * 1.4, P[..., 2] * 1.4, 0 * u + s * 5], -1); P[..., 1] += s * (.05 * np.sin(v * np.pi) * u + .050 * NZ(q, 1.0, 2) * smooth(ln_ * np.minimum(v, 1 - v), .0, .3) + .022 * np.sin(u * 7 * 2 * np.pi + .8 * lb(v, 3)) * (1 - v) ** 2 * smooth(u, .05, .3) + .028 * np.sin(u * 5 * 2 * np.pi + 1.4 * lb(v, 3)) * v ** 2)
        fr = smooth(u, .86, 1.0); P[..., 0] += (.05 * lb(v, 5) - .055 * fr + .03 * np.sin(v * 7 + 1)) * smooth(u, .75, 1); P[..., 1] += s * .075 * fr ** 1.6 * (.6 + .6 * np.sin(v * 5 + 2 * lb(v, 2)))          # the front edge rolls outward
        lf = smooth(v, .84, 1.0) * smooth(u, .1, .3); P[..., 1] += s * .06 * lf ** 1.5 * (.5 + .7 * np.abs(lb(u, 6))); P[..., 2] = np.maximum(P[..., 2] + (.07 * np.abs(lb(u, 7)) + .012) * smooth(v, .75, 1), .004)
        pat = smooth(NZ(q * 1.1 + 31, 1.0, 3) + .12 * NZ(q * 9, 1.0, 2), -.02, .22)[..., None]; hc = (np.array([.40, .27, .18]) * (1 - pat) + np.array([.80, .71, .58]) * pat) * (1 + .18 * NZ(q * 3, 1.0, 3))[..., None] * (1 - .35 * smooth(v, .75, 1.0))[..., None]
        hide_sheet(P, g, P[..., (0, 2)], hc * .5, rng, flip=s > 0, col2=np.array([.92, .78, .60]) * (1 + .12 * NZ(q * 4, 1.0, 3))[..., None])
        furs.coat(g, rng, P, hc * 1.25, 14000, L=.034, W=.020, uv=P[..., (0, 2)], s=1 if np.cross(P[41, 30] - P[40, 30], P[40, 31] - P[40, 30])[1] * s > 0 else -1, lay=lambda p, N_: np.array([-.25, 0, -1.0]) + .4 * NZ(p * 4, 1.0, 2)[:, None] * np.array([1.0, 0, 0]), mat="HB_FellMat", cmat="HB_FellCards", rows=(1, 2, 3), tile=.25, lift=(.02, .10))
        for i in range(1, 8):                                                   # thong through a slit and round the rafter
            j = min(95, int(round((i - .0) / 7 * 95))); e = P[j, 0]; f = pole_at(g, e + [0, -s * .05, .05], norm(np.array([xf + .36 - xb, 0, H0 + .46])), .30); f = e + [0, -s * .06, .07] if f is None else f; o = norm(e - f)
            a_ = np.linspace(-.55, .55, 11)[:, None] * np.pi; up_ = norm(np.cross(np.array([1.0, 0, .9]), o)); arc = f - o * np.cos(a_) * .062 + up_ * np.sin(a_) * .062
            st.rope(g, H.spline(np.vstack([e - Z3 * .022 + o * .010, arc, e - Z3 * .022 - o * .006, e - Z3 * .05 + o * .012]), .012), .0065, LEA, 5, .8)
        for uu in (.35, .7, .97):
            q = a + (c - a) * uu; B.log(g, q + [0, s * .05, -.12], q + [0, -s * .02, .14], .035, .033, rng, LB, checks=0, col=tint(rng, .5, .8))
    # inside: trodden floor, heather bed, fleeces, bed-rolls, a kit bag, a hung crock
    xs, ys = np.meshgrid(np.linspace(xb + .1, xf + .35, 40), np.linspace(-2.2, 2.2, 50), indexing="ij")
    z = .020 + .014 * H.nz(xs * 2, ys * 2, 0, 3) - .05 * smooth(xs, xf, xf + .35)
    import grounds as GR
    fl_ = GR.patch(g, rng, (-.12, 0), 1.72, 2.30, "HB_MudWet", h=.012, k=.22, col=np.array([1.05, .96, .84]), tufts=.7, res=.03, ragged=.6, face="HB_Trodden")
    zf = lambda x, y: float(fl_(x, y))  # noqa: E731
    for i in range(26):
        straw(g, rng, (rng.uniform(-1.4, .5), rng.uniform(-1.95, 1.95)), .45, 45, L=(.12, .34), z=.03, h=.05)
    for k in range(4):
        y = -1.55 + 1.03 * k + rng.normal(0, .04)
        c = [(1, .96, .86), (.50, .42, .36), (.86, .78, .66), (.30, .25, .22)][k]
        fleece(g, rng, np.array([-.62, y, zf(-.62, y) + .022]), 1.05, .82, rng.normal(0, .15), c)
        fleece(g, rng, np.array([.18, y + .03, zf(.18, y) + .020]), .95, .78, 3.14 + rng.normal(0, .2), np.array(c) * .95)
        bedroll(g, rng, np.array([-1.05, y, zf(-1.05, y) + .030]), .72, .125, np.pi / 2 + rng.normal(0, .12), [(.55, .42, .32), (.42, .22, .16), (.45, .45, .36), (.62, .55, .44)][k])
    for y, col, st1 in ((-1.02, (.74, .63, .48), (.40, .30, .22)), (.98, (.52, .19, .12), (.74, .62, .44))):              # blankets as they were thrown off in the morning
        s_ = rng.random() * 50; mound = lambda p: fl_(p[..., 0], p[..., 1]) + .012 + .070 * smooth(np.maximum(np.abs(p[..., 0] + .2) / .78, np.abs(p[..., 1] - y) / .42), 1.05, .80) + .055 * np.exp(-((p[..., 0] + .30) / .42) ** 2 - ((p[..., 1] - y) / .34) ** 2) * (1 + .9 * NZ(np.stack([p[..., 0] * 3.2, p[..., 1] * 3.2, 0 * p[..., 0] + s_], -1), 1.0, 2)) + .12 * np.exp(-((p[..., 0] - .12) / .13) ** 2 - ((p[..., 1] - y - .1) / .22) ** 2)  # noqa: E731,B023
        R3.laid_cloth(g, rng, mound, -.82, .72, y - .50, y + .46, col, stripes=[(p_, w_, st1) for p_, w_ in ((.10, .018), (.14, .006), (.86, .018), (.90, .006), (.82, .006))], rot=rng.normal(0, .22), rumple=.09, z0=.42)
    chest = Geo(); PB.crate(chest, (0, 0, 0), rng, .62, .36, .32); g.join(chest.moved(rotz(1.5), (.98, -1.72, zf(.98, -1.72) - .004)))
    return g


def horn(k, rng, s=1.0):
    """Cow horn: grip near the mouthpiece at the origin, the bell curving away to -Z and +X."""
    n = 90; HM = "HB_HornB"
    t = np.linspace(0, 1, n)
    a = 1.62 * t ** .92
    C = np.stack([.245 * (1 - np.cos(a)), .030 * np.sin(t * 2.6), .05 - .285 * np.sin(a)], 1) * s
    r = (.0085 + .036 * t ** 1.05) * s
    T_ = norm(np.gradient(C, axis=0)); S = np.repeat([[0, 1.0, 0]], n, 0); S = norm(S - T_ * (S * T_).sum(1, keepdims=True)); Bn = np.cross(S, T_)
    m = 26
    th = np.linspace(0, 2 * np.pi, m + 1)
    f = 1 + .07 * np.cos(2 * th + 1) * .8
    bump = .0012 * NZ(np.column_stack([t * 26, 0 * t, 0 * t]), 1.0, 2)[:, None] * smooth(t, .95, .1)[:, None]
    Ro = r[:, None] * f + bump + .0005 * H.nz(t[:, None] * 30, np.cos(th) * 2, np.sin(th) * 2)
    O_ = C[:, None] + S[:, None] * (np.cos(th) * Ro)[..., None] + Bn[:, None] * (np.sin(th) * Ro)[..., None]
    I_ = C[:, None] + S[:, None] * (np.cos(th) * (Ro - .0035 * s))[..., None] + Bn[:, None] * (np.sin(th) * (Ro - .0035 * s))[..., None]
    uv = np.stack(np.broadcast_arrays(th[None] * .03, t[:, None] * .5), -1) / .2
    c = np.interp(t, [0, .10, .26, .45, .8, 1], [.055, .07, .22, .62, .84, .74])[:, None, None] * np.array([1, .93, .80]) * (1 + .38 * NZ(np.stack([np.repeat(t[:, None] * 3.2, m + 1, 1), np.repeat(np.cos(th)[None], n, 0) * .9, np.repeat(np.sin(th)[None], n, 0) * .9], -1), 1.0, 3))[..., None]
    c = np.broadcast_to(c, O_.shape).copy(); c[:, -1] = c[:, 0]
    for t0 in (.80,):                                     # scribed pairs of lines
        for o in (-.010, .010):
            c = c * (1 - .72 * np.exp(-((t - t0 - o) / .0035) ** 2))[:, None, None]
    band = lambda t0, w: (np.abs(t - t0) < w)  # noqa: E731
    st.sheet(k, HM, O_, uv, c, out=O_ - C[:, None])
    st.sheet(k, HM, I_, uv, c * .35, out=C[:, None] - I_)
    st.sheet(k, HM, np.stack([O_[-1], I_[-1]]), np.stack([uv[-1], uv[-1] + .02]), .9, out=T_[-1])
    i = n - 5                                                               # iron rim band
    H.sweep(k, IRON, *(lambda a_: (C[i] + (S[i] * np.cos(a_)[:, None] + Bn[i] * np.sin(a_)[:, None]) * r[i] * 1.0, S[i] * np.cos(a_)[:, None] + Bn[i] * np.sin(a_)[:, None], np.repeat(T_[i][None], len(a_), 0)))(np.linspace(0, 6.2832, 33)), H.rrect(.0035 * s, .016 * s, .001), .95, caps=False)
    lathe(k, HM, C[0] - T_[0] * .035 * s, [(.001, 0), (.0085 * s, 0), (.0105 * s, .004), (.0075 * s, .012), (.0085 * s, .038 * s), (.0095 * s, .042 * s)], 16, col=.55, M=frame(x=S[0], z=T_[0]), wob=.0003)
    p, q = C[int(.12 * n)], C[int(.72 * n)]
    st.rope(k, H.spline([p + [0, .012, 0], p + [-.03, .03, -.02], [-.065 * s, .035, -.13 * s], q + [-.05, .04, .03], q + [0, .03, 0]], .008), .006 * s, LEA, 6, 1.0)
    H.seizing(k, p, T_[int(.12 * n)], r[int(.12 * n)], .014, .0035, rng, mat=LEA, col=.95, sides=5)
    H.seizing(k, q, T_[int(.72 * n)], r[int(.72 * n)] * 1.01, .014, .0035, rng, mat=LEA, col=.95, sides=5)


def horn_post(rng):
    """Squared oak post with one worn ring mark cut in its face, the rest as the axe left it; the signal horn hangs on a peg on +X."""
    g = Geo(); top = 2.36
    z = np.unique(np.round(np.concatenate([np.arange(-.22, .98, .02), np.arange(.98, 1.80, .0036), np.arange(1.80, top, .012), [top]]), 4)); m = 264; th = np.linspace(0, 2 * np.pi, m + 1)
    e = 7.0; R0 = 1 / (np.abs(np.cos(th)) ** e + np.abs(np.sin(th)) ** e) ** (1 / e); T_, Z_ = np.meshgrid(th, z); R1 = np.broadcast_to(R0, T_.shape)
    hw = np.interp(z, [-.22, 0, .9, 1.9, 2.02, 2.05, 2.10, 2.13, 2.20, top], [.100, .098, .094, .090, .088, .0875, .086, .082, .072, .034])[:, None]
    hw = hw - .006 * np.exp(-((Z_ - 1.262) / .007) ** 2) - .006 * np.exp(-((Z_ - 1.528) / .007) ** 2)                          # quirks above and below the panel
    x, y = np.cos(T_) * R1 * hw, np.sin(T_) * R1 * hw; k = (np.abs(x) < np.abs(y)).astype(int); s_ = np.where(k == 0, y, x); front = smooth(np.abs(s_), .078, .072)
    # adze: long shallow facets
    q = np.stack([x * 14 + 5 * k, y * 14, Z_ * 5.5], -1); ad = np.abs(NZ(q + 4, 1.0, 1)) * .0050 + .0016 * NZ(q * [2, 2, .5], 1.0, 2); d = -ad
    # ring-chain: two waving bands and a ring at every crossing, over and under by turns
    P0 = .205; w = 2 * np.pi / (2 * P0); A = .044; bw = .0125; zz = Z_ - 1.395; sl = np.sqrt(1 + (A * w * np.cos(w * zz)) ** 2); d1, d2 = np.abs(s_ - A * np.sin(w * zz)) / sl, np.abs(s_ + A * np.sin(w * zz)) / sl
    n_ = np.round(zz / P0); up = np.where(n_ % 2 == 0, 1.0, -1.0); zr = zz - (n_) * P0; dr = np.abs(np.hypot(s_ * 1.0, zr) - .040)
    prof = lambda d_: np.sqrt(np.clip(1 - (d_ / bw) ** 2, 0, 1)) - .28 * np.exp(-(d_ / .0028) ** 2)  # noqa: E731
    near = np.exp(-(zr / .030) ** 2); b1, b2, b3 = prof(d1), prof(d2), prof(dr); cut = lambda d_: smooth(d_, bw * 1.02, bw * 1.42)  # noqa: E731
    b2 = np.where((up > 0) & (near > .3), b2 * cut(d1), b2); b1 = np.where((up < 0) & (near > .3), b1 * cut(d2), b1); sg = np.sign(zr * s_ * up); b3 = np.where(sg > 0, b3 * cut(np.minimum(d1, d2)), b3); b1 = np.where(sg < 0, b1 * cut(dr), b1); b2 = np.where(sg < 0, b2 * cut(dr), b2)
    rel = np.clip(np.maximum(np.maximum(b1, b2), b3), 0, 1); pan = front * smooth(np.abs(Z_ - 1.395), .108, .100) * smooth(np.abs(s_), .070, .066); wear = np.clip(.60 + .40 * NZ(q * .9 + 30, 1.0, 2), .45, 1)
    d = d * (1 - pan) - pan * .0070 * (1 - rel * wear) - pan * .0008 * NZ(q * 9, 1.0, 1)
    ck = 0 * d                                                                    # drying splits up the grain
    for t0, z0, L, wd in ((.42, .55, .95, .0040), (2.05, 1.25, 1.1, .0030), (3.6, .8, .75, .0050), (5.1, 1.75, .6, .0030), (1.35, .2, .45, .0035)):
        a = (T_ - t0 - .06 * NZ(np.stack([Z_ * 4 + t0 * 9, 0 * Z_, 0 * Z_], -1), 1.0, 2) + np.pi) % (2 * np.pi) - np.pi; ck = np.maximum(ck, np.exp(-(a * hw / (wd * np.sqrt(np.clip(1 - ((Z_ - z0) / L * 2) ** 2, .02, 1)))) ** 2) * (np.abs(Z_ - z0) < L / 2))
    d = d - .016 * ck
    P = np.stack([np.cos(T_) * (R1 * hw + d), np.sin(T_) * (R1 * hw + d), Z_ + .004 * NZ(np.stack([x * 9, y * 9, 0 * x], -1), 1.0, 1)], -1); P[:, -1] = P[:, 0]
    grey = np.array([1.0, .95, .88]) * (.92 + .12 * NZ(q * .5 + 9, 1.0, 3) - .35 * smooth(Z_, .30, -.05) - .12 * smooth(ad, .001, .004))[..., None]; deep = pan * (1 - rel)
    c = grey * (1 - .62 * deep - .85 * ck)[..., None]; oc = (deep * np.clip(.2 + NZ(q * 1.3 + 50, 1.0, 3), 0, 1) * .7)[..., None]; c = c * (1 - oc) + oc * np.array([.60, .20, .10])                                       # a little red ochre left in the ground of the carving
    gr = (smooth(Z_, .25, .0) * np.clip(.3 + NZ(q + 70, 1.0, 3), 0, 1) * .5)[..., None]; c = c * (1 - gr) + gr * np.array([.34, .42, .20])
    uv = np.stack([np.where(k == 0, y * np.sign(x), -x * np.sign(y)) + k * .37, Z_], -1)
    F = st.grid_tris(len(z), m + 1); c_ = k.ravel()[F]; g_ = np.sign(np.where(k == 0, x, y)).ravel()[F]; key = c_ * 2 + (g_ > 0)                                           # four faces, each with its own run of grain
    N_ = st.vnormals(P.reshape(-1, 3), F); N_[::1] = N_; NN = N_.reshape(len(z), m + 1, 3); NN[:, 0] = NN[:, -1] = norm(NN[:, 0] + NN[:, -1]); sgn = np.sign((NN[40, 0] * [1, 0, 0]).sum()); NN = NN * sgn; F = F if sgn > 0 else F[:, ::-1]; key = key if sgn > 0 else key[:, ::-1]
    f0 = np.median(key, 1).astype(int)
    for f in range(4):
        t = F[f0 == f]; j = np.unique(t); r = np.zeros(P[..., 0].size, int); r[j] = np.arange(len(j)); p = P.reshape(-1, 3)[j]; u = (p[:, 1] if f < 2 else p[:, 0]) + f * .31
        g.add(HW, p, r[t], np.stack([u, p[:, 2] + f * .7], 1), np.clip(c.reshape(-1, 3)[j], .03, 1), NN.reshape(-1, 3)[j])
    B.log(g, (.06, 0, 1.90), (.27, 0, 1.935), .034, .032, rng, HW, checks=0, col=tint(rng, .6, .8), taper=.15)
    k = Geo(); horn(k, rng, 1.12)
    g.join(k.moved(rotz(np.pi / 2) @ PH.tilt(0, .12), (.225, .0, 1.68)))
    st.rope(g, H.spline([(.225, -.02, 1.72), (.235, -.03, 1.82), (.235, -.012, 1.945), (.235, .012, 1.945), (.24, .03, 1.80), (.235, .06, 1.57)], .01), .007, LEA, 6, 1.0)
    packing(g, (0, 0), rng, 7, .20, (.13, .22))
    grass(g, [(0, 0)], rng, 40, .24)
    return g


def drogue_float(rng):
    """A blown sealskin, origin at the neck tie, hanging down."""
    g = Geo()
    k = Geo(); O.sealfloat(k, (0, 0, 0), (1, 0, 0), rng, L=.64, r=.128)
    M = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float)          # +X (tail tie) up
    g.join(k.moved(np.array([[0, 0, 1.0], [0, 1, 0], [1, 0, 0]]) if False else M, (0, 0, -.315)))
    t = np.linspace(0, 6.2832, 22)
    st.rope(g, np.stack([np.sin(t) * .022, 0 * t, .055 + np.cos(t) * .055], 1), .011, HEMP, 7, (.62, .54, .43))
    return g


def drogue_rack(rng):
    g = Geo()
    for x in (-.95, .95):
        post(g, x, 0, -.12, 1.55, .10, rng, LB, checks=3, col=(.55, .85)); fork(g, x, 0, 1.53, rng, d=.036, spread=.10, rise=.15)
        packing(g, (x, 0), rng, 5, .15, (.09, .16))
    p_, q_, r0 = H.lay(g, (-1.15, 0, 1.60), (1.15, 0, 1.595), .075, .072, rng, DW, (0, 0, -1), checks=2, col=tint(rng, .65, .9)); print("drogue rail z", p_[2], q_[2])
    for x, s in ((-.42, 1.0), (.36, .92)):
        g.join(drogue_float(rng).moved(rotz(rng.random() * 6) @ PH.tilt(.05, .04) * s, (x, 0, 1.49)))
        a = np.linspace(0, 6.283 * 2, 34); st.rope(g, np.stack([x + a * .002, np.sin(a) * .046, 1.60 + np.cos(a) * .046], 1), .010, HEMP, 6, (.62, .54, .43))
    a = np.linspace(0, 6.283 * 5, 200)
    q = np.stack([.70 + a * .0045 + .01 * np.sin(a * 1.3), np.sin(a) * (.055 + .02 * np.sin(a * .7)), 1.60 - .155 + np.cos(a) * (.205 + .02 * np.sin(a * .37))], 1)
    H.laid(g, q[::3], .016, TROPE, rng, (1, .95, .9), sides=10, fuzz=20, per=.4)
    H.seizing(g, (.77, 0, 1.52), Z3, .05, .03, .010, rng, mat=TROPE, col=.95)
    grass(g, [(-.95, 0), (.95, 0)], rng, 22, .18)
    return g


def oak(g, a, b, w, h, rng, up=Z3, col=(.55, .85), checks=2, **k):
    B.beam(g, a, b, w, h, rng, up=up, mat=HW, col=tint(rng, *col), checks=checks, **k)


def plate(g, a, b, w, t, out, rng, rv=.14, col=.85):
    """Iron band lying on wood with domed rivets"""
    a, b, out = np.asarray(a, float), np.asarray(b, float), norm(np.asarray(out, float))
    L = np.linalg.norm(b - a); n = max(2, int(L / .05))
    H.bar(g, [a + (b - a) * i / n + out * t / 2 for i in range(n + 1)], w, t, rng, up=out, ds=.05, wob=.035, col=col)
    m = max(2, int(L / rv))
    P = [a + (b - a) * ((i + .5) / m) + out * t for i in range(m)]
    H.rivets(g, P, np.repeat(out[None], m, 0), .015, .010, rng, col=.75)


def cage_cart_body(rng):
    g = Geo(); c = CART; x0, x1, hw, dz = c["bed_x0"], c["bed_x1"], c["hw"], c["deck_z"]
    for s in (-1, 1):
        oak(g, (x0, s * (hw - .09), dz - .155), (x1 + .10, s * (hw - .09), dz - .155), .17, .20, rng, checks=4)
        plate(g, (x0 + .5, s * (hw - .002), dz - .155), (x0 + 1.1, s * (hw - .002), dz - .155), .06, .007, (0, s, 0), rng)
        plate(g, (x1 - .9, s * (hw - .002), dz - .155), (x1 - .3, s * (hw - .002), dz - .155), .06, .007, (0, s, 0), rng)
    for k in range(7):
        x = x0 + .1 + (x1 - x0 - .2) * k / 6
        oak(g, (x, -hw, dz - .315), (x, hw, dz - .315), .125, .125, rng)
        for s in (-1, 1):
            H.rod(g, [(x, s * (hw - .09), dz - .05), (x, s * (hw - .09), dz - .39)], .011, rng); H.rivets(g, [(x, s * (hw - .09), dz - .378)], [(0, 0, -1)], .022, .010, rng, square=True)
    y = -hw
    while y < hw - .05:
        w = min(rng.uniform(.21, .31), hw - y)
        if hw - (y + w) < .10:
            w = hw - y
        B.plank(g, (x0 + rng.normal(0, .008), y + w / 2, dz - .025), (x1 + rng.normal(0, .008), y + w / 2, dz - .025), w - .010, .048, Z3, rng, HW, tint(rng, .55, .92), splits=2, wane=.005, ds=.09, endmat=EG, cup=rng.choice([-1, 1]) * .003)
        for x in (x0 + .10, x0 + .77, x0 + 2.1, x1 - .77, x1 - .1):
            H.rivets(g, [(x + rng.normal(0, .01), y + w * q, dz - .001) for q in (.25, .75)], [(0, 0, 1)] * 2, .013, .004, rng, col=.6)
        y += w
    # axle, its blocks, straps
    ax, wr, wy = c["axle_x"], c["wheel_r"], c["wheel_y"]
    oak(g, (ax, -hw + .02, wr), (ax, hw - .02, wr), .17, .18, rng, checks=3)
    for s in (-1, 1):
        B.log(g, (ax, s * (hw - .05), wr), (ax, s * (wy + .12), wr), .135, .13, rng, HW, checks=1, col=tint(rng, .45, .65), taper=.1, nc=22)
        oak(g, (ax - .22, s * (hw - .16), wr + .135 - .02), (ax + .22, s * (hw - .16), wr + .135 - .02), .17, .13, rng, checks=1)
        H.bar(g, H.spline([(ax - .105, s * (hw - .30), dz - .26), (ax - .105, s * (hw - .30), wr - .06), (ax - .06, s * (hw - .30), wr - .105), (ax + .06, s * (hw - .30), wr - .105), (ax + .105, s * (hw - .30), wr - .06), (ax + .105, s * (hw - .30), dz - .26)], .02), .05, .010, rng, up=(0, 1, 0) if False else (.001, 0, 1), wob=.03)
        H.rod(g, [(ax, s * (wy + .105), wr + .10), (ax, s * (wy + .105), wr - .11)], .011, rng, taper=[1.4, 1, .8])          # lynch-pin
        for t in (0,):
            a = np.linspace(0, 6.2832, 30); H.sweep(g, IRON, np.stack([ax + np.cos(a) * .069, 0 * a + s * (wy - .195), wr + np.sin(a) * .067], 1), np.stack([np.cos(a), 0 * a, np.sin(a)], 1), np.repeat([[0, 1.0, 0]], 30, 0), H.rrect(.006, .03, .001), .8, caps=False)
    for xs in (x0, x1 + .10):
        o = -1 if xs == x0 else 1
        for s in (-1, 1):
            H.bar(g, H.spline([(xs - o * .28, s * hw, dz - .155), (xs - o * .03, s * hw, dz - .155), (xs + o * .004, s * (hw - .03), dz - .155), (xs + o * .004, s * (hw - .20), dz - .155)], .02), .10, .007, rng, up=(o * .001, s, 0) if False else Z3 * 0 + np.array([o * .3, s, 0]), wob=.03)
    # shafts, cross-bar, prop leg, drag rope
    xs = 2.42
    for s in (-1, 1):
        B.log(g, np.array([x1 - .55, s * .80, dz - .44]), np.array([xs + .02, s * .48, .52]), .125, .12, rng, HW, checks=2, col=tint(rng, .55, .8), taper=.15, bow=.012)
        H.seizing(g, (x1 - .02, s * .705, dz - .465), (1.07, -s * .32, 0), .066, .10, .016, rng, mat=LEA, col=.95)
        lash(g, (xs, s * .48, .52), (0, 1, 0), (1, -s * .3, 0), .052, rng, turns=5, d=.015, r2=.058)
    B.log(g, (xs, -.66, .52), (xs, .66, .52), .105, .10, rng, HW, checks=2, col=tint(rng, .55, .8), taper=.05)
    B.log(g, (xs - .06, 0, .50), (xs + .0, .02, .015), .09, .085, rng, LB, checks=1, col=tint(rng, .55, .8), taper=.05)
    H.seizing(g, (xs - .02, 0, .47), (0, 1, 0), .056, .07, .014, rng, mat=LEA, col=.95)
    X.loose(g, (xs - .02, .06), .20, rng, z=-.02) if False else None
    H.seizing(g, (xs, -.35, .52), (0, 1, 0), .052, .09, .026, rng, mat=HEMP, col=(.62, .54, .43), sides=8)
    H.rest(g, lambda k_: O.coil(k_, (1.98, -.62, .018), rng, R0=.27, d=.032, turns=4, layers=3, tight=True, mat=HEMP, col=(.62, .54, .43), tail=[(2.2, -.35, .12), (2.36, -.34, .32), (2.42, -.35, .47)], yaw=-.5))
    # mud on what the wheels throw up
    g.paint(lambda P, N_: np.clip(1 - (smooth(P[:, 2], .75, .25) * np.clip(.55 + .6 * NZ(P * 4, 1.0, 3), 0, 1))[:, None] * np.array([.25, .32, .42]), 0, 1))
    return g


def cage_cart_cage(rng):
    """Squared oak bars morticed into sills, iron bands inside and out riveted through, a hide roof laced over bent bows."""
    g = Geo(); c = CART; x0, x1, hw, z0 = c["bed_x0"], c["bed_x1"], c["hw"], c["deck_z"]
    z1, dw = z0 + c["cage_h"], c["door_w"]
    for x in (x0, x1):
        for y in (-hw, hw):
            oak(g, (x, y, z0), (x, y, z1 + .02), .155, .155, rng, up=(1, 0, 0), checks=4)
    for z in (z0 + .065, z1 - .065):
        for a, b in (((x0, -hw), (x1, -hw)), ((x0, hw), (x1, hw)), ((x0, -hw), (x0, hw)), ((x1, -hw), (x1, hw))):
            d = norm(np.array([b[0] - a[0], b[1] - a[1], 0])) * .07
            if not (z < z0 + .1 and a[0] == b[0] == x0):
                oak(g, np.array([*a, z]) + d, np.array([*b, z]) - d, .135, .13, rng, checks=3)
            else:
                oak(g, np.array([*a, z]) + d, (x0, -dw / 2 - .07, z), .135, .13, rng); oak(g, (x0, dw / 2 + .07, z), np.array([*b, z]) - d, .135, .13, rng)

    def bars(p, q, n):
        for k in range(n):
            t = (k + 1) / (n + 1)
            x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
            rub = Geo()
            oak(rub, (x + rng.normal(0, .004), y + rng.normal(0, .004), z0 + .10), (x + rng.normal(0, .004), y + rng.normal(0, .004), z1 - .10), .088, .088, rng, up=(1, 0, 0), checks=int(rng.integers(1, 4)))
            g.join(rub)
    bars((x0, -hw), (x1, -hw), 12); bars((x0, hw), (x1, hw), 12); bars((x1, -hw), (x1, hw), 7)
    for s in (-1, 1):
        oak(g, (x0, s * (dw / 2 + .07), z0), (x0, s * (dw / 2 + .07), z1 - .05), .13, .13, rng, up=(1, 0, 0), checks=3)
        bars((x0, s * (dw / 2 + .07)), (x0, s * hw), 1)
    oak(g, (x0, -dw / 2, z0 + c["door_h"] + .10), (x0, dw / 2, z0 + c["door_h"] + .10), .13, .13, rng, checks=3)
    t = .009
    for z in (z0 + .75, z0 + 1.65, z0 + 2.45):
        for s in (-1, 1):
            plate(g, (x0 - .06, s * (hw + .048), z), (x1 + .06, s * (hw + .048), z + rng.normal(0, .004)), .085, t, (0, s, 0), rng, rv=.323)
            plate(g, (x0 + .08, s * (hw - .048), z), (x1 - .08, s * (hw - .048), z), .085, t, (0, -s, 0), rng, rv=.323)
        plate(g, (x1 + .048, -hw - .04, z), (x1 + .048, hw + .04, z), .08, t, (1, 0, 0), rng, rv=.325)
        plate(g, (x1 - .048, -hw + .08, z), (x1 - .048, hw - .08, z), .08, t, (-1, 0, 0), rng, rv=.325)
        for s in (-1, 1):
            plate(g, (x0 - .068, s * (dw / 2 + .0), z), (x0 - .068, s * (hw + .04), z), .08, t, (-1, 0, 0), rng, rv=.2)
    # corner irons
    for x, ox in ((x0, -1), (x1, 1)):
        for s in (-1, 1):
            for z in (z0 + .10, z1 - .12):
                for o, a_, b_ in (((0, s, 0), (-ox * .30, 0, 0), (0, 0, 0)),):
                    plate(g, (x + ox * .07, s * (hw + .079), z), (x - ox * .30, s * (hw + .079), z), .06, .007, (0, s, 0), rng, rv=.1)
    # bows and the hide roof
    prof = lambda t: z1 + .03 + .235 * np.sin(np.pi * t) ** .9  # noqa: E731
    for k in range(5):
        x = x0 + .12 + (x1 - x0 - .24) * k / 4
        t = np.linspace(0, 1, 15)
        B_ = np.stack([0 * t + x, -hw + 2 * hw * t, prof(t) - .045], 1)
        H.sweep(g, HW, B_, np.repeat([[1.0, 0, 0]], 15, 0), np.cross(np.repeat([[1.0, 0, 0]], 15, 0), norm(np.gradient(B_, axis=0))), H.rrect(.075, .05, .012), tint(rng, .5, .75), uoff=rng.random(2))
    nu, nv = 150, 110
    u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    x = x0 - .13 + (x1 - x0 + .26) * u
    drop = .20 + .05 * H.nz(x * 2.2, v * .01, 5, 3)
    W2 = hw + .115
    sw = (v - .5) * 2 * (W2 + .20)                                        # arc across, the flaps hang down the sides
    fl = np.abs(sw) > W2
    y = np.where(fl, np.sign(sw) * (W2 + .012 * np.sin(x * 21) * (np.abs(sw) - W2) / .2), sw)
    tt = np.clip((y / W2 + 1) / 2, 0, 1)
    bows = np.abs(np.sin(np.pi * np.clip((x - x0 - .12) / (x1 - x0 - .24) * 4, 0, 4)))
    z = prof(np.clip(tt, .02, .98)) + .014 - .055 * bows * np.sin(np.pi * tt) - np.where(fl, (np.abs(sw) - W2) * drop / .20, 0) + .010 * H.nz(x * 3, y * 3, 0, 3)
    ex = np.maximum(0, np.maximum(x0 - .06 - x, x - x1 - .06)); z = z - ex * 1.2
    P = np.stack([x, y, z], -1)
    k = np.clip(np.floor(u * 4 + .12 * np.sin(v * 9)), 0, 3).astype(int)
    tone = np.array([(.50, .36, .26), (.66, .52, .38), (.44, .31, .22), (.60, .46, .33)])[k]
    seam = np.exp(-((((u * 4 + .12 * np.sin(v * 9)) + .5) % 1 - .5) / .010) ** 2)
    col = tone * (1 + .22 * H.nz(x * 1.8, y * 1.8, 3, 4))[..., None] * (1 - .30 * seam)[..., None] * (1 - .3 * smooth(np.abs(sw), W2 * .97, W2 + .2))[..., None]
    H.shell(g, "HB_Skin", P, .005, np.stack([x, sw], -1), np.clip(col, 0, 1), col2=np.array([.52, .40, .28]))
    j = np.arange(4, nv - 4, 2)
    for m in (1, 2, 3):                                                      # laced seams
        for q in j[::2]:
            i = int(np.clip((m - .12 * np.sin(v[0, q] * 9)) / 4 * (nu - 1), 2, nu - 3))
            st.rope(g, [P[i - 1, q] + [0, 0, .004], P[i, q] + [0, .004, .010], P[i + 1, q + 1] + [0, 0, .004]], .005, LEA, 4, .9)
    for i in np.linspace(5, nu - 6, 13).astype(int):                             # ties down to the top band
        for q, s in ((2, -1), (nv - 3, 1)):
            p = P[i, q]
            st.rope(g, H.spline([p, p + [0, s * .012, -.02], [p[0] + .02, s * (hw + .085), z0 + 2.62], [p[0] + .03, s * (hw + .03), z0 + 2.56], [p[0] + .05, s * (hw - .02), z0 + 2.55]], .02), .010, LEA, 5, .95)
    # straw on the deck, claw scores low on the bars
    straw(g, rng, (-.2, 0, z0), 1.15, 420, z=.012, h=.06)
    g.paint(lambda P_, N_: np.clip(1 - (smooth(P_[:, 2], z0 + .5, z0) * .30 + .16 * np.clip(NZ(P_ * 2.2, 1.0, 3), 0, 1))[:, None], 0, 1), (HW,))
    return g


def cage_cart_door(rng):
    g = Geo(); w, h = CART["door_w"] - .04, CART["door_h"]
    for y in (.055, w - .055):
        oak(g, (0, y, 0), (0, y, h), .11, .11, rng, up=(1, 0, 0), checks=3)
    for z in (.06, h / 2, h - .06):
        oak(g, (0, .11, z), (0, w - .11, z), .105, .105, rng, up=(1, 0, 0), checks=2)
    for k in range(4):
        y = .055 + (w - .11) * (k + 1) / 5
        for a, b in ((.11, h / 2 - .05), (h / 2 + .05, h - .11)):
            oak(g, (0, y, a), (0, y, b), .080, .080, rng, up=(1, 0, 0), checks=1)
    for z in (.35, h - .35):
        plate(g, (-.055, -.005, z), (-.055, .66, z), .065, .008, (-1, 0, 0), rng, rv=.10)
        H.rod(g, [(-.052, -.022, z - .07), (-.052, -.022, z + .07)], .020, rng, sides=12)
        H.rod(g, [(-.052, -.022, z - .10), (-.052, -.022, z + .115)], .010, rng)
    zl = h * .5
    plate(g, (-.055, w - .30, zl), (-.055, w + .045, zl), .075, .010, (-1, 0, 0), rng, rv=.12)
    H.ring(g, (-.085, w + .055, zl), (0, 0, 1), .030, .009, rng)
    H.rod(g, [(-.085, w + .055, zl + .15), (-.085, w + .055, zl - .16)], .0135, rng, sides=10, taper=[1, 1, .6])
    H.ring(g, (-.085, w + .055, zl + .185), (1, 0, 0), .032, .008, rng)
    chain(g, (-.085, w + .055, zl + .15), (-.06, w - .12, zl + .02), rng, r=.0045, pitch=.034, sag=.10)
    return g


def cage_cart_wheel(rng):
    """Oseberg's way: six deep felloes, dowelled; round spokes; a bulbous hub, iron bound; hammered tyre. Axle Y."""
    g = Geo(); R0 = CART["wheel_r"]
    My = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
    n = 6
    for k in range(n):
        a0, a1 = k / n * 6.2832 + .004, (k + 1) / n * 6.2832 - .004
        a = np.linspace(a0, a1, 22)
        ri, ro = R0 - .150, R0 - .014
        hw = .043 + rng.normal(0, .001)
        pr = np.array([(ri, -hw * .82), (ri - .003, 0), (ri, hw * .82), (ri + .02, hw), (ri + .07, hw * 1.02), (ro, hw * .96), (ro, -hw * .96), (ri + .07, -hw * 1.02), (ri + .02, -hw)])
        D = np.stack([np.cos(a), 0 * a, np.sin(a)], 1)
        P = D[:, None] * pr[None, :, :1] + np.array([0, 1.0, 0]) * pr[None, :, 1:]
        P = P + (norm(P - D[:, None] * (ri + ro) / 2) * (.0018 * NZ(P * 14 + k * 5, 1.0, 3))[..., None])
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pr, axis=0), axis=1)), [0]]); L[-1] = L[-2] + .08
        uo = rng.random(2)
        crack = np.exp(-(np.abs(P[..., 0] * np.cos(a.mean()) * 0 + (np.linalg.norm(P[..., (0, 2)], axis=-1) - (ri + .06 + .02 * np.sin(a * 3 + k))[:, None])) / .004) ** 2) * (rng.random() < .8)
        c = tint(rng, .55, .85) * (1 - .55 * crack)[..., None]
        B.skin(g, HW, P, L[None] + uo[0] + 0 * a[:, None], (a[:, None] * (ri + ro) / 2) + uo[1] + 0 * L[None], c)
        for e in (0, -1):
            q = np.vstack([P[e], P[e].mean(0)]); m = len(pr); f = np.stack([np.arange(m), (np.arange(m) + 1) % m, np.full(m, m)], 1)
            t = np.array([-np.sin(a[e]), 0, np.cos(a[e])]) * (-1 if e == 0 else 1)
            if np.cross(q[f[0, 1]] - q[f[0, 0]], q[f[0, 2]] - q[f[0, 0]]) @ t < 0:
                f = f[:, ::-1]
            g.add(HW, q, f, q[:, (0, 2)], .4, np.repeat(t[None], m + 1, 0))
        for s in (-1, 1):                                                      # iron dogs across the joints
            aj = k / n * 6.2832
            pj = [np.array([np.cos(aj + o) * (R0 - .07), s * (.044), np.sin(aj + o) * (R0 - .07)]) for o in (-.11, -.05, .05, .11)]
            H.bar(g, pj, .022, .005, rng, up=(0, s, 0)); H.rivets(g, [pj[0] + [0, s * .004, 0], pj[-1] + [0, s * .004, 0]], [(0, s, 0)] * 2, .010, .006, rng)
    a = np.linspace(0, 6.2832, 91)
    D = np.stack([np.cos(a), 0 * a, np.sin(a)], 1)
    H.sweep(g, IRON, D * (R0 - .007)[..., None] if False else D * (R0 - .007), D, np.repeat([[0, 1.0, 0]], 91, 0), H.rrect(.014, .092, .003, sub=2), np.stack([np.ones(91), .93 * np.ones(91), .88 * np.ones(91)], 1) * (.8 + .12 * NZ(D * 6, 1.0, 2))[:, None], caps=False)
    m = 18
    b = np.arange(m) / m * 6.2832 + .1
    Dm = np.stack([np.cos(b), 0 * b, np.sin(b)], 1)
    H.rivets(g, Dm * R0, Dm, .014, .004, rng, col=.8)
    # hub
    q = H.spline(np.array([(.001, -.17, 0), (.080, -.17, 0), (.092, -.160, 0), (.100, -.125, 0), (.118, -.085, 0), (.135, -.045, 0), (.138, 0, 0), (.135, .045, 0), (.118, .085, 0), (.100, .125, 0), (.092, .160, 0), (.080, .17, 0), (.001, .17, 0)]), .010)[:, :2]
    lathe(g, HW, (0, 0, 0), q, 48, M=My, col=lambda P: (tint(np.random.default_rng(2), .6, .75) * (1 + .15 * NZ(P * 9, 1.0, 3))[..., None]) * (1 - .6 * np.exp(-((np.abs(P[..., 1]) - .168) / .012) ** 2) * smooth(np.hypot(P[..., 0], P[..., 2]), .075, .06))[..., None], wob=.002)
    for y, r in ((-.128, .101), (.128, .101), (-.072, .124), (.072, .124)):
        H.sweep(g, IRON, D * r + [0, y, 0], D, np.repeat([[0, 1.0, 0]], 91, 0), H.rrect(.008, .026, .002), .85, caps=False)
    for s in (-1, 1):                                                          # the axle's end showing
        lathe(g, HW, (0, s * .1702, 0), [(.001, 0), (.055, 0), (.058, -.004)], 30, M=np.array([[1, 0, 0], [0, 0, s], [0, -s, 0]], float), col=.35)
    for k in range(12):
        a_ = (k + .5) / 12 * 6.2832; d = np.array([np.cos(a_), 0, np.sin(a_)])
        L = np.linspace(.12, R0 - .145, 12); rr = np.interp(L, [.12, .20, .38, R0 - .145], [.027, .024, .022, .026]) * rng.uniform(.95, 1.05)
        st.tube(g, HW, d * L[:, None] + rng.normal(0, .0015, (12, 3)), rr, 14, tint(rng, .6, .9), cap=False, wob=.05, uoff=rng.random())
        p = d * (R0 - .075); 
        for s in (-1, 1):
            B.trenail(g, p + [0, s * .043, 0], (0, s, 0), rng, .008, .004, mat=HW)
    g.paint(lambda P, N_: np.clip(1 - (smooth(np.hypot(P[:, 0], P[:, 2]), .35, .62) * np.clip(.55 + .7 * NZ(P * 5, 1.0, 3), 0, 1))[:, None] * np.array([.22, .30, .40]), 0, 1))
    return g


def footprint(rng, sc=1.0):
    """Clay cast lifted out of shingle: the print standing proud, grit and thumb marks round it. X forward."""
    k = Geo()
    n, m = 124, 96
    u, v = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, m), indexing="ij")
    x, y = u * .335, v * .25
    nz_ = H.nz(x * 6, y * 6, 3, 4)
    a = np.arctan2(y / .235, x / .315); r = np.hypot(x / .315, y / .235)
    edge = 1 + .08 * H.nz(np.cos(a) * 1.5, np.sin(a) * 1.5, 7, 3) + .10 * np.cos(4 * a) * -.4
    ins = smooth(r, edge, edge - .07)
    blob = lambda cx, cy, rx, ry, h, rot=0: h * np.sqrt(np.clip(1 - (((x - cx) * np.cos(rot) + (y - cy) * np.sin(rot)) / rx) ** 2 - ((-(x - cx) * np.sin(rot) + (y - cy) * np.cos(rot)) / ry) ** 2, 0, 1))  # noqa: E731
    pr = np.maximum(blob(-.085, 0, .130, .110, .040), blob(-.03, 0, .09, .13, .030))
    for dx, dy, rt in ((.085, -.145, -.35), (.145, -.052, -.10), (.145, .058, .10), (.085, .150, .35)):
        pr = np.maximum(pr, blob(dx, dy, .070, .041, .038, rt))
        cx, cy = dx + .088 * np.cos(rt), dy + .088 * np.sin(rt)
        pr = np.maximum(pr, blob(cx, cy, .042, .013, .026, rt))
    from scipy.ndimage import gaussian_filter
    pr = gaussian_filter(pr, 1.3)
    skin = .0016 * np.abs(H.nz(x * 60, y * 60, 9, 2)) * (pr > .005)
    z = ins * (.055 + .008 * nz_ + .0022 * H.nz(x * 45, y * 45, 0, 2) * (pr < .01) + pr + skin)
    P = np.stack([x * (1 + .02 * nz_), y * (1 + .02 * nz_), z - (1 - ins) * .02], -1) * [sc, sc, 1]
    c = (.80 + .16 * nz_ + .10 * (pr > .004) - .35 * np.exp(-((r - edge + .02) / .05) ** 2) - .30 * np.exp(-((pr - .004) / .004) ** 2) * (pr > 0))[..., None] * np.array([1, .98, .95])
    rd = np.stack([np.cos(a), np.sin(a)], -1) * np.maximum(0, .055 - z)[..., None]                # the picture runs on down the sides
    st.sheet(k, "HB_Clay", P, (np.stack([x, y], -1) + rd) / .5 + rng.random(2), np.clip(c, 0, 1), out=(0, 0, 1))
    for i in range(26):                                                       # pebbles stuck in the clay
        t = rng.random() * 6.28; q = np.array([np.cos(t) * .27, np.sin(t) * .20, .054]) * [sc, sc, 1] * rng.uniform(.85, 1.05)
        PH.lump(k, q, rng.uniform(.008, .022), rng, "ST_GreyFieldstone", rng.uniform(.5, 1))
    return k


def knotted(g, pts, every, d, rng, col=(.72, .64, .50), start=0.0, kr=1.9):
    p = H.spline(pts, .008)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    H.laid(g, p, d, HEMP, rng, col, sides=8, per=.5, smooth_=False) if d >= .008 else st.rope(g, p, d, HEMP, 7, col)
    for s in np.arange(start, L[-1], every):
        i = np.searchsorted(L, s); i = min(max(i, 1), len(p) - 2)
        t = norm(p[i + 1] - p[i - 1]); M = frame(x=t, z=Z3)
        a = np.linspace(-.5, 6.9, 22)                                         # an overhand knot
        q = np.stack([np.linspace(-.9, .9, 22) * d * 1.1 + .5 * d * np.sin(a * 1.5), np.cos(a) * d * .95, np.sin(a) * d * .95], 1)
        st.tube(g, HEMP, p[i] + q @ M.T, d * .475, 6, np.asarray(col, float))


def measure_table(rng):
    g = Geo(); top = .82
    y = -.445
    for w in (.30, .285, .30):
        B.plank(g, (-1.30 + rng.normal(0, .01), y + w / 2, top - .025), (1.30 + rng.normal(0, .01), y + w / 2 + rng.normal(0, .004), top - .025), w - .006, .048, Z3, rng, HW, tint(rng, .65, .95), splits=2, wane=.008, ds=.08, endmat=EG)
        y += w
    for x in (-.95, .95):
        for s in (-1, 1):
            for o in (-1, 1):
                B.log(g, (x + o * .27, s * .36, -.01), (x + o * .02, s * .30, top - .09), .075, .072, rng, LB, checks=2, col=tint(rng, .55, .85), taper=.1)
            B.log(g, (x - .19, s * .345, .27), (x + .19, s * .345, .27), .045, .042, rng, LB, checks=0, col=tint(rng, .55, .85))
            lash(g, (x, s * .305, top - .15), (.25, 0, .8), (-.25, 0, .8), .036, rng, turns=4, d=.010)
        oak(g, (x, -.44, top - .085), (x, .44, top - .085), .085, .07, rng, checks=1)
    for k, x in enumerate((-.86, -.14, .56)):
        g.join(footprint(rng, 1 - .05 * k).moved(rotz(.10 * (k - 1) + rng.normal(0, .05)), (x, .0, top + .002)))
    a = np.linspace(0, 6.283 * 3.2, 120)
    q = np.stack([1.09 + np.cos(a) * (.075 + .004 * a / 3), .20 + np.sin(a) * (.075 + .004 * a / 3), top + .008 + .003 * (a / 6.283)], 1)
    q = np.vstack([q, H.spline([q[-1], (1.02, .02, top + .008), (1.08, -.18, top + .007), (.96, -.30, top + .007), (1.16, -.38, top + .007), (1.28, -.30, top + .004), (1.325, -.29, top - .05), (1.335, -.29, top - .22)], .01)[1:]])
    knotted(g, q[::3], .105, .0085, rng)
    M = rotz(.3)
    B.plank(g, np.array([.95, .335, top + .008]) - M[:, 0] * .17, np.array([.95, .335, top + .008]) + M[:, 0] * .17, .028, .014, Z3, rng, HW, (1, .9, .78), splits=0, wane=.001, ds=.03, endmat=HW)
    for k in range(13):
        p = np.array([.95, .335, top + .0155]) + M[:, 0] * (-.14 + .0215 * k)
        st.tube(g, HW, [p - M[:, 1] * .014, p + M[:, 1] * (.004 if k % 5 else .014)], .0014, 4, .10, cap=False)
    H.place(g, H.scan("wooden_bowl_01"), (-1.13, .30, top), rotz(1.0), .55)
    for i in range(30):
        PH.lump(g, np.array([rng.uniform(-1.2, 1.2), rng.uniform(-.42, .42), top + .001]), rng.uniform(.004, .014), rng, "HB_Clay", rng.uniform(.6, 1))
    return g


def pole_frame(rng):
    """Two poles and a cross-pole marked with cord at every ell; a knotted cord pegged out along +X, a knot each ell, a peg each fifth."""
    g = Geo(); ell = .47
    for y in (-3.0, 3.0):
        post(g, 0, y, -.25, 3.4, .125, rng, DW, checks=4, col=(.7, 1.0), taper=.18, bow=.006)
        for k in range(1, 7):
            H.seizing(g, (0, y, k * ell), Z3, .060 - .0015 * k, .045 if k % 5 else .10, .0085, rng, col=(.50, .22, .15) if k % 5 == 0 else (.72, .64, .50))
        packing(g, (0, y), rng, 6, .2)
    _, _, r0 = H.lay(g, (.10, -3.2, 3.18), (.10, 3.2, 3.185), .092, .088, rng, DW, (-1, 0, 0), checks=3, col=tint(rng, .7, 1.0))
    for y in (-3.0, 3.0):
        lash(g, r0(y) - [.05, 0, 0], Z3, (0, 1, 0), .052, rng, turns=6, d=.013, r2=.046)
    for k in range(13):
        H.seizing(g, r0(-2.82 + k * ell), (0, 1, 0), .046, .04, .008, rng, col=(.50, .22, .15) if k % 5 == 0 else (.72, .64, .50))
    n = 30
    q = np.array([[.15 + k * ell, -3.0 + .035 * np.sin(k * .7) + rng.normal(0, .006), .016] for k in range(n + 1)])
    knotted(g, q, ell, .014, rng, start=0.001)
    for k in range(0, n + 1, 5):
        p = np.array([.15 + k * ell, -3.055, 0])
        B.log(g, p - [0, 0, .14], p + [0, .01, .29], .042, .040, rng, LB, checks=1, col=tint(rng, .7, .95), taper=-.15)
        H.seizing(g, p + [0, 0, .035], Z3, .021, .03, .008, rng, col=(.72, .64, .50))
        st.rope(g, H.spline([p + [0, .02, .035], q[k] + [0, -.005, .004], p + [0, .022, .028]], .01), .007, HEMP, 5, (.72, .64, .50))
    grass(g, [(0, -3), (0, 3)] + [(.15 + k * ell, -3.06) for k in range(0, 31, 5)], rng, 22, .16)
    return g


def fleyg(g, rng, folded=True):
    """Fleyg pole: grip at the origin, pole +Z -0.8 .. 2.47, a grown fork in Y, the net gathered in its crotch with stone weights."""
    butt, fk = -.80, 1.95
    B.log(g, (0, 0, butt), (.0, 0, fk + .02), .068, .066, rng, HW, checks=2, col=tint(rng, .8, 1.0), taper=.16, bow=.004, nc=18)
    for s in (-1, 1):
        q = H.spline([(0, s * .004, fk - .10), (0, s * .045, fk + .06), (0, s * .17, fk + .25), (0, s * .245, 2.47)], .025)
        st.tube(g, HW, q, np.interp(np.linspace(0, 1, len(q)), [0, .3, 1], [.024, .027, .016]), 12, tint(rng, .8, 1.0), cap=True, wob=.06, uoff=rng.random())
    H.seizing(g, (0, 0, fk - .10), Z3, .031, .08, .007, rng, col=(.55, .47, .37))
    # the net: hung through the fork, gathered
    k = Geo()
    nw, nh = 40, 17
    bar = .070
    net = H.Net(nw, nh, bar)
    s = H.Sim(thick=.016, pad=.007)
    s.flat(-50)
    s.cap((0, 0, -.8), (0, 0, fk), .034, .7)
    for sd in (-1, 1):
        s.cap((0, sd * .02, fk), (0, sd * .17, fk + .25), .028, .8); s.cap((0, sd * .17, fk + .25), (0, sd * .25, 2.47), .022, .8)
    P = net.lay(lambda U, V: np.stack([U, V, 0 * U], -1), .5)
    U, V = P[:, 0] / P[:, 0].max(), P[:, 1] / P[:, 1].max()
    a = U * 6.283 * 2.0
    d = np.abs(V - .5) * 2
    P = np.stack([np.where(V > .5, 1, -1) * (.045 + .05 * d) + .025 * np.cos(a * 3), .10 * np.sin(a) * (1 - .1 * d), fk + .24 - .80 * d ** .9 + .03 * np.cos(a)], 1)
    P[:, 0] = np.where(d < .12, P[:, 0] * d / .12, P[:, 0])
    P[:, 2] -= .13 * (1 - np.clip(d * 3, 0, 1)); P[:, 1] *= .35 + .65 * np.clip(d * 3, 0, 1)
    fx = np.zeros(len(P), bool); fx[net.k[:, nh // 2]] = True
    net.put(s, P, fx)
    s.run(130, 12, damp=3.0)
    x = s.x
    H.net_mesh(g, net, x, .0018, rng, HEMP, (.42, .30, .21), segs=2, curl=.10)
    for row in (0, nh - 1):
        q = x[net.k[:, row]]
        st.rope(g, H.spline(q[::2], .015), .007, HEMP, 6, (.42, .32, .24))
        for i in range(1, nw, 4):
            st.rope(g, [q[i] + [0, 0, .004], q[i] - [0, 0, .020]], .0035, TROPE, 5, .95); N.sinker(g, q[i] - [0, 0, .034], rng, .024)
    H.seizing(g, (0, 0, fk + .015), Z3, .052, .035, .008, rng, col=(.55, .47, .37))
    H.seizing(g, (0, 0, 0), Z3, .034, .20, .0065, rng, mat=LEA, col=.95)
    H.seizing(g, (0, 0, -.62), Z3, .035, .03, .0065, rng, col=(.55, .47, .37))


def prop_fleyg_pole(rng):
    g = Geo(); fleyg(g, rng); return g


def prop_throw_net(rng):
    """A throw-net gathered in the fist: loop above, folds below, weights round the skirt."""
    g = Geo()
    R3.gathered(g, rng, (.02, 0, .02), .52, .150, n=170, layers=4, sink=.018)
    t = np.linspace(0, 6.2832 * 4, 90); H.laid(g, np.stack([.02 + np.cos(t) * .0155, np.sin(t) * .0215, -.006 + .0068 * t / 6.283], 1), .007, HEMP, rng, (.55, .47, .37), sides=7, per=.5)
    t = np.linspace(0, 6.2832, 26)
    H.laid(g, np.stack([.02 + .012 * np.sin(t * 2), np.sin(t) * .050, .040 + np.cos(t) * .032], 1), .013, HEMP, rng, (.6, .52, .42), sides=9, per=.4)
    return g


def prop_horn(rng):
    g = Geo(); horn(g, rng); return g


def prop_torch(rng):
    g = Geo()
    B.log(g, (0, 0, -.18), (0, 0, .47), .042, .040, rng, HW, checks=0, col=tint(rng, .75, .95), taper=-.12, bow=.002, nc=16)
    k = 0
    for lay in range(3):                                                      # strips of tarred rag wound on
        n = 5.2 - lay * .6
        a = np.linspace(0, 6.283 * n, 150)
        z = .420 + .155 * a / a[-1]
        r = (.026 + .009 * lay) * (1 + .35 * np.sin(np.pi * a / a[-1])) + .0035 * NZ(np.column_stack([a * .9, 0 * a + lay * 7, 0 * a]), 1.0, 2)
        C = np.stack([np.cos(a + lay) * r, np.sin(a + lay) * r, z], 1)
        S = np.stack([np.cos(a + lay), np.sin(a + lay), 0 * a], 1)
        pr = H.rrect(.006, .066, .0025, sub=2)[None] * np.ones((150, 1, 1)); pr[..., 0] += .0022 * H.nz(a[:, None] * 1.5, pr[..., 1] * 90, lay)
        H.sweep(g, "HB_Sail", C, S, np.repeat([Z3], 150, 0), pr, np.array([.16, .125, .10]) * (1 + .5 * NZ(C * 40, 1.0, 2))[:, None], uoff=rng.random(2))
    for m_ in ("HB_Sail",):                                                    # soaked in tar, burnt at the head
        g.p[m_] = [(v[0], v[1], v[2], (np.asarray(v[3]) * (1 - .72 * smooth(np.asarray(v[0])[:, 2:3] + .012 * NZ(np.asarray(v[0]) * 50, 1.0, 2)[:, None], .50, .57))).astype("f4"), v[4], v[5]) for v in g.p[m_]]
    for i in range(34):                                                         # frayed threads, limp
        a = rng.random() * 6.283; z = rng.choice([.418, .455, .50, .54]) + rng.uniform(0, .02); r0 = np.interp(z, [.41, .50, .60], [.038, .057, .047]); L = rng.uniform(.012, .055); da = rng.normal(0, .5); o = rng.uniform(.003, .010)
        q = np.array([[a, r0 - .003, z], [a + da * .2, r0 + o, z - L * .12], [a + da * .6, r0 + o * .9, z - L * .5], [a + da * .8 + rng.normal(0, .1), r0 + o * .3, z - L]])
        st.tube(g, "Wadmal", H.spline(np.column_stack([np.cos(q[:, 0]) * q[:, 1], np.sin(q[:, 0]) * q[:, 1], q[:, 2]]), .005), .00055, 3, np.array([1, .8, .6]) * rng.uniform(.06, .26), cap=False)
    for i in range(7):                                                          # tar run down the shaft
        a = rng.random() * 6.28; L = rng.uniform(.03, .13); t = np.linspace(0, 1, 7); st.tube(g, "TarredLeather", np.column_stack([np.cos(a) * (.0208 + 0 * t), np.sin(a) * (.0208 + 0 * t), .43 - L * t]), .0030 * np.interp(t, [0, .8, .95, 1], [1, .6, 1.1, .3]), 6, .55, tmat="TarredLeather")
    H.seizing(g, (0, 0, .43), Z3, .040, .018, .0045, rng, col=(.4, .33, .25)); H.seizing(g, (0, 0, .55), Z3, .043, .014, .0045, rng, col=(.3, .25, .2))
    H.seizing(g, (0, 0, -.02), Z3, .0205, .12, .005, rng, mat=LEA, col=.9)
    return g


def prop_cord(rng):
    g = Geo()
    a = np.linspace(0, 6.283 * 4, 150)
    q = np.stack([.02 + np.cos(a) * (.066 + .006 * np.sin(a * .31)), .018 * np.sin(a * .27) + .004 * a / 6.28 - .008, -.05 + np.sin(a) * (.088 + .006 * np.sin(a * .4))], 1)
    q = np.vstack([q[::3], H.spline([q[-1], q[-1] + [.02, .004, -.08], q[-1] + [.03, .006, -.25], q[-1] + [.035, .002, -.455]], .012)[1:]])
    knotted(g, q, .098, .0075, rng)
    H.seizing(g, (.02, 0, .038), (1, 0, 0), .010, .03, .005, rng, col=(.5, .42, .32))
    H.frayed(g, q[-1], (0, 0, -1), .0075, rng, n=18, L=.03)
    return g


def gear_fleyg(rng):
    g = Geo()
    for s in (-1, 1):
        B.log(g, (.20 + s * .03, s * .40, -.12), (.42 + s * .03, -s * .17, 1.52), .062, .058, rng, LB, checks=2, col=tint(rng, .6, .85), taper=.12)
        packing(g, (.22, s * .37), rng, 4, .11, (.09, .15))
    lash(g, (.355, .0, 1.03), norm(np.array([.22, -.57, 1.64])), norm(np.array([.22, .57, 1.64])), .030, rng, turns=6, d=.011)
    k = Geo(); fleyg(k, rng)
    c, s = np.cos(-.3), np.sin(-.3)
    g.join(k.moved(np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]), (.62 - .02, 0, .80)))
    H.seizing(g, (.60 - .95 * .2955 - .02, 0, .8 + .95 * .955 - .62 + .62 - .62), (-.2955, 0, .955), .036, .05, .009, rng, col=(.6, .52, .42)) if False else None
    # hide bag set down: slumped base, gathered into pleats by its thong, the net welling out
    u, v = np.meshgrid(np.linspace(0, 1, 90), np.linspace(0, 6.2832, 181), indexing="ij"); cs, sn = np.cos(v), np.sin(v); q = np.stack([cs * 1.3, sn * 1.3, u * 2.6], -1)
    r = np.interp(u, [0, .05, .16, .36, .58, .74, .84, .90, 1], [.02, .15, .205, .215, .185, .125, .072, .064, .098])
    pl = np.sin(v * 13 + 1.4 * NZ(q * 1.2, 1.0, 2)) + .4 * np.sin(v * 29 + 2); r = r * (1 + .17 * pl * smooth(u, .46, .84) + .10 * NZ(q * .8, 1.0, 2) + .035 * NZ(q * 2.6, 1.0, 2) * smooth(u, .02, .2)) - .010 * np.exp(-((u - .30 - .06 * NZ(q * .6 + 9, 1.0, 1)) / .018) ** 2) * np.clip(NZ(q + 20, 1.0, 1) + .4, 0, 1)
    P = np.stack([-.25 + cs * r * 1.14 + .03 * u ** 2, .30 + sn * r * .95, np.maximum(u * .43 - .012 - .02 * np.exp(-((u - .2) / .1) ** 2) * np.clip(NZ(q * .7 + 5, 1.0, 1), 0, 1), -.006)], -1); P[:, -1] = P[:, 0]
    cc = np.array([.36, .27, .20]) * (1 + .22 * NZ(q * 1.4, 1.0, 3) - .28 * np.clip(-pl, 0, 1) * smooth(u, .5, .8) - .35 * smooth(u, .14, .0))[..., None]; st.sheet(g, "RawHide", P, np.stack([v * .19, u * .52], -1) / st.tile("RawHide"), np.clip(cc, 0, 1), away=(-.25, .30, .2))
    st.sheet(g, "RawHide", P[78:] * [1, 1, 1] + (np.array([-.23, .30, 0]) - P[78:]) * [.06, .06, 0], np.stack([v[78:] * .19, u[78:] * .52], -1) / st.tile("RawHide"), .4, out=np.array([-.23, .30, .5]) - P[78:])
    a = np.linspace(0, 6.2832, 60); w_ = .043 * 0 + .072
    for o in (0, .008, .016):
        st.rope(g, np.stack([-.25 + .026 + np.cos(a) * w_ * 1.14, .30 + np.sin(a) * w_ * .97, .365 + o + .003 * np.sin(a * 2)], 1), .0075, LEA, 6, .95)
    for s_ in (-1, 1):
        st.rope(g, H.spline([(-.16, .30 + s_ * .01, .372), (-.12, .30 + s_ * .02, .345), (-.095, .30 + s_ * .035, .27), (-.09 + .01 * s_, .30 + s_ * .045, .19)], .012), .0065, LEA, 6, .95)
    N.mass(g, (-.225, .30, .385), .115, .105, .085, rng, (.46, .40, .33), layers=4, res=.008)
    N.heap(g, (-.225, .30, .42), .09, .05, rng, n=(18, 12), bar=.05, r=.0013, floats=0, stones=0, line=False, core=False, kind="old", steps=24)
    grass(g, [(-.17, .26), (-.17, -.26), (-.25, .3)], rng, 20, .2)
    return g


def gear_harpoon(rng):
    """The spade-headed harpoon on two stones, its line coiled to a sealskin float. No point, no edge, no barb."""
    g = Geo()
    for x in (-.6, .7):
        X.loose(g, (x, 0), .36, rng, top=.262)
    O.spade_harpoon(g, (-1.30, 0, .285), (1.30, 0, .292), rng)
    H.seizing(g, (.82, 0, .29), (1, 0, 0), .019, .10, .006, rng, mat=TROPE, col=.95)
    st.rope(g, H.spline([(.80, .02, .29), (.55, .10, .16), (.2, .28, .03), (-.3, .36, .015), (-.62, .33, .02), (-.72, .44, .03)], .015), .013, TROPE, 7, (1, .95, .9))
    H.rest(g, lambda k_: O.coil(k_, (-.92, .47, 0), rng, R0=.16, d=.013, turns=5, layers=3, tail=[(-.72, .60, .02), (-.62, .70, .05), (-.60, .74, .15)]))
    O.sealfloat(g, (-.36, .74, .150), (1, -.25, .06), rng, L=.62, r=.150)
    grass(g, [(-.6, 0), (.7, 0)], rng, 26, .22)
    return g


def soap_disc(rng, r=.075, h=.035):
    return R3.ring_stone(None, rng, r * rng.uniform(.85, 1.15), h * rng.uniform(.8, 1.35))


def gear_sinkers(rng):
    """Withy creel of soapstone sinkers, some spilled, a coil of hide line."""
    g = Geo()
    at = At((0, 0, 0), (0, 1, 0))
    H.basket(g, at, rng, lambda z: .215 + .075 * z ** .8, .345, n=24, r=.0052, pitch=.0105, col=(.40, .85), stake=.007)
    for s in (-1, 1):
        a = np.linspace(0, np.pi, 14)
        H.laid(g, np.stack([np.cos(a) * .055, 0 * a + s * .292, .335 + np.sin(a) * .06], 1), .016, HEMP, rng, (.6, .52, .42), sides=9, per=.4)
    R_ = 0; placed = []                                                         # beach stones slung in line and a few bored soapstones, packed without running into one another
    for z in (.215, .270):
        for t in range(900):
            r_ = rng.uniform(.036, .060); a, r = rng.random() * 6.283, (.235 + .05 * z - r_) * np.sqrt(rng.random()); p = np.array([np.cos(a) * r, np.sin(a) * r, z + rng.uniform(0, .03)])
            if all(np.linalg.norm((p - q) * [1, 1, 1.25]) > (r_ + rq) * .93 for q, rq in placed):
                placed.append((p, r_)); R_ += 1
    for i, (p, r_) in enumerate(placed):
        if i % 4 == 3:
            g.join(soap_disc(rng, r_ * 1.25, r_ * .7).moved(rotz(rng.random() * 6) @ PH.tilt(rng.normal(0, .5), rng.normal(0, .5)), p - [0, 0, r_ * .3]))
        else:
            N.sinker(g, p, rng, r_ * .95)
    a = np.linspace(0, 6.2832, 25); rr = np.array([0, .5, 1])[:, None]
    Q = np.stack([rr * np.cos(a) * .24, rr * np.sin(a) * .24, 0 * rr * a + .19], -1); st.sheet(g, "HB_Soapstone", Q, Q[..., :2] / .5, .06, out=(0, 0, 1))
    for (x, y, r_) in ((.45, .10, .060), (.56, -.08, .050), (.40, -.24, .055)):
        N.sinker(g, (x, y, r_ * .62), rng, r_)
    g.join(soap_disc(rng, .070).moved(PH.tilt(.05, .06), (.50, -.38, 0))); g.join(soap_disc(rng, .062).moved(PH.tilt(1.1, .1), (.60, .16, .045)))
    H.rest(g, lambda k_: O.coil(k_, (-.42, .12, 0), rng, R0=.14, d=.014, turns=5, layers=2, mat=TROPE))
    grass(g, [(0, 0)], rng, 40, .28)
    return g


REG = {k: (v, "hunt") for k, v in dict(net_rack=net_rack, brazier=brazier, hearth=hearth, chop_block=chop_block, leanto=leanto, horn_post=horn_post, drogue_float=drogue_float, drogue_rack=drogue_rack,
       cage_cart_body=cage_cart_body, cage_cart_cage=cage_cart_cage, cage_cart_door=cage_cart_door, cage_cart_wheel=cage_cart_wheel, measure_table=measure_table, pole_frame=pole_frame, prop_fleyg_pole=prop_fleyg_pole,
       prop_throw_net=prop_throw_net, prop_horn=prop_horn, prop_torch=prop_torch, prop_cord=prop_cord, gear_fleyg=gear_fleyg, gear_harpoon=gear_harpoon, gear_sinkers=gear_sinkers).items()}

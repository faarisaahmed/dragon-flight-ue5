import numpy as np

import boats as O
import hb as H
import nets as N
from hb import B, Geo, HEMP, HW, IRON, NY, NZ, TROPE, X, frame, norm, rotz, smooth, st, tint, Z3


def faering_a(rng):
    """Drawn up on the strand, bow up the beach (+X), on two driftwood rollers, heeled a little."""
    b, hu = O.faering(rng)
    # gear: two pairs of oars laid along the thwarts, bailer, line on a hand frame, a coil in the bow
    for i, (y, x, a) in enumerate(((.20, -1.62, .010), (.285, -1.70, -.012), (-.24, -1.55, -.02), (-.315, -1.66, .013))):
        M = rotz(-np.pi / 2 + a) @ rotz(0)
        O.oar(b, rng, M @ frame(x=(1, 0, .25 * (i % 2)), z=(0, 0, 1)), np.array([x, y, .43 + .036 * (i % 2)]), L=3.15)
    O.bailer(b, rng, rotz(2.4), np.array([-1.05, .10, .205]))
    O.coil(b, (.24, -.03, .205), rng, R0=.125, d=.015, turns=4, layers=2)
    heel, pitch = .075, .026
    M = np.array([[1, 0, 0], [0, np.cos(heel), -np.sin(heel)], [0, np.sin(heel), np.cos(heel)]])
    M = np.array([[np.cos(pitch), 0, -np.sin(pitch)], [0, 1, 0], [np.sin(pitch), 0, np.cos(pitch)]]) @ M
    g = Geo()
    zr = .145
    g.join(b.moved(M, (0, 0, zr + .012)))
    for x in (-1.6, 1.4):
        zt = zr + np.sin(pitch) * x + .024
        B.log(g, (x - .03, -1.0, zt - .075), (x + .04, 1.0, zt - .075), .15, .14, rng, H.DW, checks=3, col=tint(rng, .6, .8), taper=.12, bow=.004)
    # chocked with a stone and a billet on the low side
    X.loose(g, (-.35, -.47), .30, rng, top=.20, yaw=.4)
    X.loose(g, (.55, .52), .20, rng, yaw=1.0)
    for q, w in (((-2.3, .9), .12), ((-1.0, -1.02), .16), ((2.4, -.7), .18), ((2.0, .95), .10), ((.4, -1.1), .08)):
        X.loose(g, q, w, rng)
    return g


def oar_a(rng):
    """Origin in the thole: 1.3 m of loom inboard (+Y), the blade outboard (-Y)."""
    g = Geo()
    O.oar(g, rng, rotz(np.pi), np.array([0, 1.3, 0]), L=4.42, blade=1.25, bw=.125, r=.030)
    y = np.linspace(-.17, .17, 24)                                      # the thole's leather, stitched along the top
    a = np.linspace(0, 2 * np.pi, 19)
    Y, A = np.meshgrid(y, a, indexing="ij")
    r = .0355 + .0012 * np.sin(A * 5 + Y * 30)
    P = np.stack([np.cos(A) * r, Y, np.sin(A) * r - .009], -1)
    st.sheet(g, "TarredLeather", P, np.stack([A * .035, Y], -1) / .45, (1, .92, .85), away=(0, 0, 0))
    for s in np.linspace(-.15, .15, 13):
        st.rope(g, [(-.008, s, .0262), (0, s + .006, .0288), (.008, s + .012, .0262)], .0028, TROPE, 4, .9)
    for s in (-.165, .165):
        H.seizing(g, (0, s, -.009), (0, 1, 0), .035, .012, .0035, rng, mat=TROPE, col=(1, .9, .8))
    return g.moved(np.array([[0, 0, 1.0], [0, 1, 0], [-1, 0, 0]]), (0, 0, 0))      # blade on edge, as it is pulled through the water (and as in the old file)


def sexaering_a(rng):
    b, hu = O.sexaering(rng)
    # two harpoons in a forked rest at the bow, their line tub and seal floats
    for x in (2.62, 3.45):
        z = hu.sheer(x)[0][2]
        y = -.30
        B.log(b, (x, y, .66 if x > 3 else .40), (x, y, 1.40), .05, .05, rng, HW, checks=1, col=tint(rng, .7, .9), taper=.1)
        for k in (-1, 1):
            B.log(b, (x, y, 1.30), (x, y + k * .075, 1.46), .032, .032, rng, HW, checks=0, col=tint(rng, .7, .9), taper=.2)
        H.seizing(b, (x, y, 1.33), Z3, .027, .05, .008, rng, col=(.6, .5, .4))
    for i, y in enumerate((-.325, -.275)):
        O.spade_harpoon(b, (1.35 + .1 * i, y, 1.385 + .012 * i), (4.02 - .12 * i, y - .01, 1.435 + .02 * i), rng)
    at = H.At((1.55, .02, .235), (1, 0, 0))
    H.cask(b, at, rng, r=.25, h=.36, belly=-.10, staves=13, hoops=(.16, .78), top="open", col=(.6, .9))
    O.coil(b, (1.55, .02, .30), rng, R0=.145, d=.017, turns=6, layers=3, tail=None)
    O.sealfloat(b, (2.50, .30, .74), (1, .25, .1), rng)
    O.sealfloat(b, (2.46, -.05, .70), (1, -.2, .0), rng, L=.58, r=.155)
    O.bailer(b, rng, rotz(.6), np.array([-1.9, -.12, .25]))
    O.coil(b, (-.35, .10, .235), rng, R0=.14, d=.016, turns=4, layers=2)
    q, _ = hu.sheer(-3.55)
    O.steering(b, rng, (-3.45, hu.sheer(-3.45)[0][1] + .085, 1.12), 1, L=1.15, bw=.13, top=.26, tiller=.62)
    return b


def deck(g, hu, rng, xa, xb, z, wood=HW, t=.035, col=(.6, .95)):
    """Loose deck boards along the ship, their ends cut to the planking's curve"""
    ymax = max(hu.half(x, z) for x in np.linspace(xa, xb, 7))
    xs = np.linspace(xa, xb, 90); hf = np.array([hu.half(x, z) for x in xs]) - .02
    y = -ymax
    while y < ymax:
        w = rng.uniform(.22, .32)
        ok = xs[hf > max(abs(y), abs(y + w - .008))]
        if len(ok) > 6:
            a, b = ok[0], ok[-1]
            cuts = [a] + ([a + (b - a) * rng.uniform(.35, .65)] if b - a > 2.6 else []) + [b]
            for p, q in zip(cuts[:-1], cuts[1:]):
                B.plank(g, (p + .004, y + w / 2, z - t / 2 + rng.normal(0, .002)), (q - .004, y + w / 2, z - t / 2 + rng.normal(0, .002)), w - .008, t, Z3, rng, wood, tint(rng, *col), splits=int(rng.integers(0, 3)), wane=.004, ds=.10, endmat=HW, cup=rng.choice([-1, 1]) * .002)
        y += w


def squaresail(g, rng, x0, zy, W_, D_, belly=1.15, plain=False):
    """Wool sail full of wind: loom-wide cloths sewn edge over edge, each its own dye lot, leech and foot roped, two rows of reef points, patches,
    creases drawn into the corners and a slack belly between them. -> outline grid like before (u, v, 3)"""
    cw = .66; nc = int(round(W_ / cw)); cw = W_ / nc; ph = rng.random() * 50

    def surf(u, v):
        cu = np.clip(1 - np.abs(u) ** 2.3, 0, 1)
        b = belly * cu ** .8 * np.sin(np.pi * np.clip(v * .90 + .03, 0, 1)) ** .75 * (.80 + .36 * v)
        y = u * W_ / 2 * (1 - .045 * np.sin(np.pi * v)) * (1 - .02 * v)
        rob = 16                                                              # held to the yard at the robands: scallops between
        z = zy - .10 - v * D_ - .035 * np.abs(np.sin((u + 1) / 2 * rob * np.pi)) * np.exp(-v / .02) + .46 * np.exp(-(1 - v) / .30) * cu * .9 * v
        x = x0 + .10 + b - .22 * v * (1 - cu)
        q = np.stack([y * .55, z * .55, 0 * y + ph], -1)
        x = x + .11 * NZ(q, 1.0, 3) * cu + .030 * NZ(q * [3.2, 1.6, 1], 1.0, 3) * cu ** .5
        t = np.clip(1 - np.abs(v - .08) / .5, 0, 1); x = x + .022 * np.sin(u * W_ * 3.1 + 2 * NZ(q * 1.4, 1.0, 1)) * t * cu ** .3                  # hanging folds under the yard
        for cy, cz, s_ in ((-1, 1, 1), (1, 1, 1), (-1, 0, .7), (1, 0, .7)):                                                            # tension creases out of the corners
            dy, dz = (u - cy) * W_ / 2, (v - cz) * D_; r = np.hypot(dy, dz) + 1e-6; a = np.arctan2(np.abs(dz), np.abs(dy))
            cr = np.sin(a * 15 + 2.2 * NZ(q * .8 + cy * 5, 1.0, 2)); x = x + s_ * .060 * (cr - .5 * cr ** 2) * np.exp(-r / 1.7) * np.clip(r / .35, 0, 1)
        k = ((u + 1) / 2 * nc); sm = np.abs(k - np.round(k)) * cw                                                                       # the double cloth of a seam is stiff, the single beside it puckers
        x = x + .006 * np.exp(-(sm / .05) ** 2) * NZ(np.stack([z * 9, np.round(k) * 3.7, 0 * z], -1), 1.0, 2) - .010 * np.exp(-(sm / .02) ** 2)
        return np.stack([x, y, z], -1)
    pale, mad = np.array([.74, .64, .48]), np.array([.40, .135, .085]); nv = 210; m = 15
    for k in range(nc):
        lot = rng.normal(0, .07); warm = rng.normal(0, .05); base = (pale if (plain or k % 2) else mad) * (1 + lot) * np.array([1 + warm, 1, 1 - warm]); ov = .016 / W_ * 2
        u = np.linspace(-1 + 2 * k / nc - (ov if k else 0), -1 + 2 * (k + 1) / nc, m); v = np.linspace(0, 1, nv); U, V = np.meshgrid(u, v, indexing="ij"); P = surf(U, V); P[0, :, 0] += .005; P[1, :, 0] += .003
        q = P[..., [1, 2]] @ np.array([[1, 0, 0], [0, 1, 0]]) + [0, 0, ph]; n1, n2, n3 = NZ(q * .7 + 11, 1.0, 4), NZ(q * [6, .8, 1] + 21 + k, 1.0, 3), NZ(q * 3.1 + 5, 1.0, 3)
        c = base * np.ones(P.shape)
        sun = (.16 * smooth(V, .75, .0) + .10 * n1)[..., None]; c = c * (1 - sun) + (c @ np.array([.4, .4, .2]))[..., None] * np.array([1.18, 1.08, .92]) * sun                # bleached toward the head
        c = c * (1 - .15 * np.clip(n2, 0, 1) - .09 * np.clip(n3, 0, 1))[..., None]
        wet = (smooth(V + .10 * n1, .80, 1.0) * .55)[..., None]; c = c * (1 - wet * np.array([.55, .62, .70]))                              # foot: spray, tar and hands
        salt = (smooth(V + .06 * n3, .66, .74) * smooth(V + .06 * n3, .84, .76) * np.clip(.2 + n2, 0, 1) * .5)[..., None]; c = c * (1 - salt) + np.array([.72, .69, .62]) * salt
        mould = (np.clip(NZ(q * 9 + 40, 1.0, 2) - .55, 0, 1) * np.clip(.3 + n1, 0, 1) * 2.2)[..., None]; c = c * (1 - np.clip(mould, 0, .55))
        for vb in (.30, .42):                                                 # reef bands: a doubled strip
            c = c * np.where(np.abs(V - vb) < .010, .82, 1.0)[..., None]
        e = np.minimum(U - u[0], u[-1] - U) * W_ / 2; c = c * (1 - .30 * np.exp(-(np.abs(e - .008) / .0045) ** 2))[..., None]
        uv = np.stack([(U - u[0]) * W_ / 2 + k * .37, V * D_ + k * 1.9], -1) / st.tile("HB_Sail")
        H.shell(g, "HB_Sail", P, .004, uv, np.clip(c, .02, 1), col2=np.clip(c * .93, .02, 1))
        t = np.arange(.01, .99, .035 / D_)[None]; A = surf(np.full(t.shape, u[0] + ov * .5), t)[0] + [.0065, 0, 0]; s_ = np.array([0, .007, .010])           # the seam's own stitches, both faces
        if k:
            for dx in (0, -.013):
                H.bars(g, "Wadmal", A + [dx, 0, 0] - s_, A + [dx, 0, 0] + s_, .0011, 3, col=np.array([.62, .54, .42]))
    for i in range(6 if plain else 5):                                          # patches
        uc, vc = rng.uniform(-.75, .75), rng.uniform(.25, .9); a, b = rng.uniform(.10, .24, 2); U, V = np.meshgrid(uc + np.linspace(-a, a, 9) / W_ * 2, vc + np.linspace(-b, b, 11) / D_, indexing="ij"); P = surf(U, V) + [.0085, 0, 0]
        c = pale * rng.uniform(.6, 1.1) * np.array([1, rng.uniform(.88, 1), rng.uniform(.75, 1)]); e = np.maximum(np.abs(np.linspace(-1, 1, 9))[:, None], np.abs(np.linspace(-1, 1, 11))[None])
        H.shell(g, "HB_Sail", P, .003, np.stack([(U - uc) * W_ / 2 + i, (V - vc) * D_], -1) / st.tile("HB_Sail"), np.clip(c * (1 - .35 * (e > .92))[..., None], 0, 1))
    n = (210, 150); U, V = np.meshgrid(np.linspace(-1, 1, n[0]), np.linspace(0, 1, n[1]), indexing="ij"); P = surf(U, V)
    for vb in (.30, .42):
        j = int(vb * (n[1] - 1))
        for i in np.linspace(6, n[0] - 7, 21).astype(int):
            p = P[i, j]
            for s_ in (-1, 1):
                L_ = rng.uniform(.28, .44); sw = rng.normal(0, .06)
                st.rope(g, H.spline([p, p + [s_ * .035, 0, -.02], p + [s_ * .05 + rng.normal(0, .01), sw * .5, -L_ * .6], p + [s_ * .04, sw, -L_]], .05), .011, HEMP, 5, (.62, .55, .44))
    for e in (P[0], P[-1], P[:, 0], P[:, -1]):
        st.rope(g, e[::2] + [.004, 0, 0], .034, TROPE, 7, (1, .95, .9))
    for e in (P[0], P[-1]):                                                     # marling that holds the leech to its rope
        a = e[::3]; H.bars(g, HEMP, a + [.020, -.016, 0], a + [-.016, .016, .018], .0022, 3, col=np.array([.62, .55, .44]))
    return P


def anchor(g, c, rng, yaw=0.0, s=1.0):
    """Wrought anchor, rounded palms, wooden stock, ring."""
    k = Geo()
    H.rod(k, [(-.05, 0, .06), (.6, 0, .07), (1.25, 0, .055)], .028 * 1, rng, sides=10, taper=[.8, 1, 1.25], ds=.04)
    a = np.linspace(-1.15, 1.15, 26)
    H.rod(k, np.stack([1.27 - .42 * (1 - np.cos(a)) * 1.0, np.sin(a) * .46, .055 + 0 * a], 1), .026, rng, sides=10, taper=[.5, 1, 1.2, 1, .5], ds=None)
    for sd in (-1, 1):
        p = np.array([1.27 - .42 * (1 - np.cos(1.1)), sd * np.sin(1.1) * .46, .055])
        u, v = np.meshgrid(np.linspace(-1, 1, 9), np.linspace(0, 1, 9), indexing="ij")
        d = norm(np.array([-.75, sd * .66, 0])); q = np.cross(d, Z3)
        w = .065 * np.sqrt(np.clip(1 - (v * 1.9 - 1) ** 2, .06, 1))
        H.shell(k, IRON, p + d * (v[..., None] * .17 - .08) + (Z3 * .3 + q * .95) * (u * w)[..., None], .012, np.stack([u * .06, v * .17], -1) / .3, .85)
    B.beam(k, (.0, -.52, .10), (.0, .52, .10), .10, .11, rng, mat=HW, col=tint(rng, .6, .85), checks=2)
    H.ring(k, (-.12, 0, .07), (0, .3, 1), .075, .012, rng)
    g.join(k.moved(rotz(yaw) * s, c))


def bale(g, c, rng, L=.8, W=.5, H_=.4, yaw=0.0, mat="HB_Sail", col=(.62, .52, .40)):
    """Wadmal bale: sagging sacking corded both ways"""
    k = Geo()
    u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 49), np.linspace(-np.pi / 2, np.pi / 2, 25), indexing="ij")
    f = lambda a, n: np.sign(a) * np.abs(a) ** n  # noqa: E731
    P = np.stack([f(np.cos(u), .38) * f(np.cos(v), .38) * L / 2, f(np.sin(u), .38) * f(np.cos(v), .38) * W / 2, f(np.sin(v), .5) * H_ / 2], -1)
    cd = np.zeros(u.shape)
    for t in (-.27, .27):
        cd = np.maximum(cd, np.exp(-((P[..., 0] / L - t) / .035) ** 2))
    cd = np.maximum(cd, np.exp(-((P[..., 1] / W) / .06) ** 2))
    r = 1 + .07 * NZ(P * 3 + rng.random(3) * 40, 1.0, 3) + .025 * NZ(P * 12, 1.0, 2) - .055 * cd + .03
    P = P * r[..., None]
    P[-1] = P[0]
    P[..., 2] = np.maximum(P[..., 2], -H_ / 2 * .92) + H_ / 2 * .92
    st.sheet(k, mat, P, np.stack([u / 6.283 * (L + W) * 2 * .75, v / np.pi * (H_ + W)], -1) / .45, np.array(col) * (1 - .25 * cd)[..., None] * (1 + .15 * NZ(P * 4 + 9, 1.0, 3))[..., None], away=(0, 0, H_ / 2))
    for t in (-.27, .27):
        q = P[np.arange(49)]
        a = np.linspace(0, 6.2832, 40)
        # follow the bale's own surface at that station
        from scipy.interpolate import griddata
        yz = P.reshape(-1, 3); m = np.abs(yz[:, 0] / L - t) < .06
        ang = np.arctan2(yz[m][:, 2] - H_ / 2, yz[m][:, 1]); rad = np.hypot(yz[m][:, 1], yz[m][:, 2] - H_ / 2)
        o = np.argsort(ang); rr = np.interp(a, np.concatenate([ang[o] - 6.2832, ang[o], ang[o] + 6.2832]), np.tile(rad[o], 3), )
        from scipy.ndimage import gaussian_filter1d
        rr = gaussian_filter1d(rr, 1.5, mode="wrap") + .006
        st.rope(k, np.stack([0 * a + t * L, np.cos(a) * rr, np.sin(a) * rr + H_ / 2], 1), .014, HEMP, 6, (.62, .55, .44))
    g.join(k.moved(rotz(yaw), c))


def crate(g, c, rng, L=.9, W=.6, H_=.5, yaw=0.0):
    """Boarded chest with battens and a rope becket"""
    k = Geo()
    n = 3
    for s in (-1, 1):
        for i in range(n):
            h = H_ / n
            B.plank(k, (-L / 2, s * (W / 2 - .011), h * (i + .5)), (L / 2, s * (W / 2 - .011), h * (i + .5)), h - .004, .022, (0, s, 0), rng, HW, tint(rng, .55, .85), splits=1, endmat=HW, ds=.12)
            B.plank(k, (s * (L / 2 - .012), -W / 2 + .022, h * (i + .5)), (s * (L / 2 - .012), W / 2 - .022, h * (i + .5)), h - .004, .022, (s, 0, 0), rng, HW, tint(rng, .55, .85), splits=0, endmat=HW, ds=.12)
        for x in (-L * .36, L * .36):
            B.plank(k, (x, s * (W / 2 + .010), .0), (x, s * (W / 2 + .010), H_ + .0), .07, .022, (0, s, 0), rng, HW, tint(rng, .5, .8), splits=0, endmat=HW)
            for z in (.08, H_ / 2, H_ - .08):
                H.rivets(k, [(x, s * (W / 2 + .021), z)], [(0, s, 0)], .009, .005, rng)
        st.rope(k, H.spline([(s * L / 2, -.10, H_ * .72), (s * (L / 2 + .04), -.06, H_ * .60), (s * (L / 2 + .05), .06, H_ * .60), (s * L / 2, .10, H_ * .72)], .02), .018, HEMP, 7, (.6, .52, .42))
    m = 4
    for i in range(m):
        w = (W + .03) / m
        B.plank(k, (-L / 2 - .015, -W / 2 - .015 + w * (i + .5), H_ + .012), (L / 2 + .015, -W / 2 - .015 + w * (i + .5), H_ + .012), w - .004, .024, Z3, rng, HW, tint(rng, .6, .95), splits=1, endmat=HW, ds=.12)
    for x in (-L * .36, L * .36):
        B.plank(k, (x, -W / 2, H_ + .034), (x, W / 2, H_ + .034), .07, .02, Z3, rng, HW, tint(rng, .5, .8), splits=0, endmat=HW)
    g.join(k.moved(rotz(yaw), c))


def knarr(rng, cargo):
    """Skuldelev 1 for the build: twelve strakes, cross-beams at two heights, open hold amidships, half-decks fore and aft, square wool sail set."""
    g = Geo()
    hu = O.lines_knarr()
    O.strakes(g, hu, rng, riv=.19, du=.05, scarfs=3, col=(.70, 1.0), incol=(.5, .8), rr=.0125, wavy=.004, water=(.75, 1.05))
    O.backbone(g, hu, rng, kw=.15, kd=.17, tipw=.05, inner=.10)
    O.hoodnails(g, hu, rng, n=2, r=.013)
    xs = np.arange(-6.65, 6.7, .92)
    for x in xs:
        O.rib(g, hu, x, rng, sided=.11, deep=(.13, .075), top=.90, foot=.17, ds=.05)
        with O.tuck(g, hu):
            mid = -2.9 < x < 3.3
            if abs(x) < 5.8:
                z = .93; y = hu.half(x, z) - .03
                B.beam(g, (x, -y, z), (x, y, z), .15, .13, rng, mat=HW, col=tint(rng, .5, .8), checks=2)
            if not mid and abs(x) < 6.9:
                y = hu.half(x, 1.35) - .03
                B.beam(g, (x, -y, 1.345), (x, y, 1.345), .15, .13, rng, mat=HW, col=tint(rng, .5, .8), checks=2)
            elif mid:                                                                    # standing knees on the open beams
                y = hu.half(x, 1.75) - .03
                B.beam(g, (x, -y, 1.75), (x, y, 1.75), .16, .13, rng, mat=HW, col=tint(rng, .6, .9), checks=3) if abs(x - .6) > .5 and (abs(x + 1.13) < .3 or abs(x - 2.55) < .4) else None
    O.rail(g, hu, rng, w=.075, h=.085, outer=.045, rise=.02, col=(.6, .9))
    # inner stringers at the deck clamp and mid wale outside
    with O.tuck(g, hu, .008):
        deck(g, hu, rng, 3.25, 7.05, 1.45)
        deck(g, hu, rng, -7.15, -2.85, 1.45)
        deck(g, hu, rng, -2.80, 3.20, .46, col=(.45, .75))
        for x, d in ((3.24, 1), (-2.84, -1)):                                               # bulkhead boards under the deck edge
            y = hu.half(x, .95) - .03
            for z in (.62, .84, 1.06, 1.27):
                w = min(hu.half(x - .03, z - .06), hu.half(x + .03, z - .06)) - .015
                B.plank(g, (x, -w, z), (x, w, z), .21, .028, (-d, 0, 0), rng, HW, tint(rng, .45, .75), splits=2, endmat=HW, ds=.12)
    # mast in its keelson, partner beam
    B.log(g, (-.9, 0, .30), (2.2, 0, .30), .34, .32, rng, HW, checks=3, col=tint(rng, .5, .7), taper=.2, p=3)
    B.log(g, (.6, 0, .35), (.6, 0, 12.5), .30, .30, rng, HW, checks=7, col=tint(rng, .8, 1.0), taper=.42, bow=.003, nc=26, ds=.14)
    y = hu.half(.6, 1.72) - .03
    B.beam(g, (.36, -y, 1.72), (.36, y, 1.72), .22, .20, rng, mat=HW, col=tint(rng, .6, .8), checks=3)
    B.beam(g, (.86, -y, 1.72), (.86, y, 1.72), .18, .18, rng, mat=HW, col=tint(rng, .6, .8), checks=3)
    for s in (-1, 1):
        B.beam(g, (.30, s * .22, 1.84), (.92, s * .22, 1.84), .12, .10, rng, mat=HW, col=tint(rng, .6, .8), checks=1)
    tm = np.array([.6, 0, 12.25])
    # yard
    zy = 11.45
    xq = .86
    B.log(g, (xq, 0, zy), (xq, -4.85, zy), .17, .165, rng, HW, checks=4, col=tint(rng, .7, .9), taper=.42, nc=18)
    B.log(g, (xq, 0, zy), (xq, 4.85, zy), .17, .165, rng, HW, checks=4, col=tint(rng, .7, .9), taper=.42, nc=18)
    P = squaresail(g, rng, xq, zy, 9.2, 6.6, plain=cargo != "net")
    a0 = np.linspace(-4.5, 4.5, 17)
    for y in a0:
        a = np.linspace(0, 6.283 * 2, 24)
        r = .085 * (1 - .42 * abs(y) / 4.85) + .008
        st.rope(g, np.stack([xq + np.cos(a) * r, y + a * .003, zy + np.sin(a) * r - .012], 1), .014, HEMP, 5, (.62, .55, .44))
    a = np.linspace(0, 6.283 * 3, 60)                                              # parrel
    st.rope(g, np.stack([.73 + np.cos(a) * .22, np.sin(a) * .13, zy + (a / 18.85 - .5) * .12], 1), .034, TROPE, 7, (1, .95, .9))
    # rigging
    R_ = lambda a, b, d, sag=.02, mat=TROPE, c=(1, .95, .9): st.rope(g, st.catenary(np.asarray(a, float), np.asarray(b, float), sag, 14), d, mat, 8, c)  # noqa: E731
    H.seizing(g, tm - [0, 0, .12], Z3, .085, .30, .026, rng, mat=TROPE, col=(1, .95, .9))
    for sd in (-1, 1):
        for x in (-1.75, -.85, .0):
            q, nn = hu.sheer(x)
            f = q * [1, sd, 1] + [0, sd * .07, -.02]
            e = f + norm(tm - f) * .85
            R_(tm - [0, 0, .1], e, .036, .04)
            for o in (-.03, 0, .03):                                            # lanyard through the vant-knob
                st.rope(g, [f + [o, 0, 0], e + [o * .5, 0, 0]], .016, HEMP, 6, (.6, .52, .42))
            B.log(g, e - norm(tm - f) * .02 - [.10, 0, 0], e + [.10, 0, 0], .055, .05, rng, HW, checks=0, col=tint(rng, .5, .7))
            H.seizing(g, e + norm(tm - f) * .12, tm - f, .030, .16, .011, rng, mat=TROPE, col=(1, .95, .9))
            H.ring(g, f + [0, 0, -.05], (1, 0, 0), .06, .014, rng, mat=TROPE, col=.95)
        tip = np.array([xq, sd * 4.7, zy])
        q, _ = hu.sheer(-5.6)
        R_(tip - [.05, 0, 0], q * [1, sd, 1] + [0, 0, .04], .024, .25, HEMP, (.6, .52, .42))              # brace
        q, _ = hu.sheer(-3.9)
        R_(P[0 if sd < 0 else -1, -1], q * [1, sd, 1] + [0, 0, .06], .028, .08, HEMP, (.6, .52, .42))          # sheet
        q, _ = hu.sheer(3.8)
        R_(P[0 if sd < 0 else -1, -1], q * [1, sd, 1] + [0, 0, .06], .026, .05, HEMP, (.6, .52, .42))          # tack
        H.seizing(g, P[0 if sd < 0 else -1, -1], (0, 0, 1), .025, .10, .014, rng, col=(.6, .52, .42))
        for x in (-5.6, -3.9, 3.8):
            q, _ = hu.sheer(x)
            for s in (-.12, .12):
                q2, _ = hu.sheer(x + s)
            B.log(g, q * [1, sd, 1] + [0, -sd * .06, .035] - [.18, 0, 0], q * [1, sd, 1] + [0, -sd * .06, .035] + [.18, 0, 0], .06, .055, rng, HW, checks=0, col=tint(rng, .5, .8))
            H.seizing(g, q * [1, sd, 1] + [0, -sd * .06, .035], (1, 0, 0), .035, .09, .018, rng, col=(.6, .52, .42))
    R_(tm, (hu.path[0][-1][0] - .02, 0, hu.path[0][-1][1] - .30), .040, .10)
    R_(tm, (-hu.path[1][-1][0] + .02, 0, hu.path[1][-1][1] - .30), .036, .18)
    for sg in (1, -1):
        p = hu.path[0][-1]
        H.seizing(g, (sg * (p[0] - .03), 0, p[1] - .32), (sg * .2, 0, 1), .06, .12, .022, rng, mat=TROPE, col=(1, .95, .9))
    R_((.42, 0, 12.0), (-2.55, .12, 1.95), .034, .10, HEMP, (.6, .52, .42))                      # halyard aft of the mast
    B.log(g, (-2.62, -.35, 1.93), (-2.62, .55, 1.93), .10, .10, rng, HW, checks=1, col=tint(rng, .6, .8))
    O.coil(g, (-3.4, .75, 1.455), rng, R0=.24, d=.030, turns=6, layers=3, mat=HEMP, col=(.6, .52, .42), fuzz=20)
    O.coil(g, (4.0, .95, 1.455), rng, R0=.26, d=.032, turns=6, layers=3, mat=TROPE, fuzz=20)
    # oar holes with their shutters in the top strake over the half-decks
    for sd in (-1, 1):
        for x in (-5.6, -4.7, -3.8, 4.1, 5.0):
            u = x / hu.end(hu.K, x)
            Pq, Nq, _ = hu.skin(hu.K - 1, np.array([u - .003, u, u + .003]), np.array([.42]))
            o = hu.offs(hu.K - 1, np.array([u - .003, u, u + .003]), np.array([.42]))
            c = (Pq[1, 0] + Nq[1, 0] * (o[1, 0] + hu.t + .009)) * [1, sd, 1]; nn = Nq[1, 0] * [1, sd, 1]
            M = frame(z=nn, x=(1, 0, 0))
            t = np.linspace(0, 6.2832, 33)
            rr = np.array([0, .6, .95, 1.0, 1.0])[:, None] * .085; hh = np.array([.004, .004, .002, -.003, -.014])[:, None]
            Q = np.stack([rr * np.cos(t), rr * np.sin(t), np.broadcast_to(hh, (5, 33))], -1)
            st.sheet(g, HW, c + Q @ M.T, Q[..., (1, 0)] + rng.random(2), tint(rng, .35, .6), away=c - nn * .1)
            H.rivets(g, [c + M @ np.array([-.045, .045, .004])], [nn], .012, .006, rng)
    # oars on forked rests along the port deck, spare spar
    for i in range(5):
        O.oar(g, rng, rotz(-np.pi / 2 + rng.normal(0, .008)), np.array([-6.55 + .12 * i, -1.10 + .075 * i - .03 * (i % 2), 1.56 + .07 * (i % 2)]), L=4.6, blade=1.0, bw=.13, r=.034)
    for x in (-5.9, -3.3):
        B.log(g, (x, -1.42, 1.49), (x, -.62, 1.49), .07, .06, rng, HW, checks=0, col=tint(rng, .5, .8))
    anchor(g, (4.9, -.55, 1.455), rng, .25)
    q, nn = hu.sheer(-6.15)
    O.steering(g, rng, (-6.15, q[1] + .22, 2.15), 1, L=2.75, bw=.36, top=.62, tiller=1.35)
    B.log(g, (-6.15, q[1] - .05, 1.75), (-6.15, q[1] + .16, 1.75), .24, .24, rng, HW, checks=0, col=tint(rng, .5, .7), taper=.3)
    O.bilge(g, hu, -2.3, 2.6, .36, rng) if False else None
    if cargo == "net":
        # wattle pen for the nets, nets piled in it
        Ls = [((-2.55, s * 1.22), (.0, s * 1.22)) for s in (-1, 1)] + [((1.05, s * 1.22), (3.05, s * 1.22)) for s in (-1, 1)] + [((-2.6, -1.22), (-2.6, 1.22)), ((3.08, -1.22), (3.08, 1.22))]
        with O.tuck(g, hu, .012):
            for a, b in Ls:
                wattle(g, rng, np.append(a, .48), np.append(b, .48), .98)
        for c, r, h, kd in (((-1.75, .45, .48), .62, .52, "bark"), ((-1.2, -.55, .48), .60, .46, "old"), ((1.95, .15, .48), .66, .52, "bark")):
            N.heap(g, c, r, h, rng, n=(70, 48), bar=.085, r=.002, floats=8, stones=4, kind=kd)
        for sd in (-1, 1):
            for x in (-4.6, 5.0):
                q, _ = hu.sheer(x)
                b0 = q * [1, sd, 1] + [0, -sd * .15, .12]; tip = q * [1, sd, 1] + [.4, sd * 5.1, 2.4]
                d = norm(tip - b0)
                B.log(g, b0 - d * .5, tip, .15, .145, rng, HW, checks=3, col=tint(rng, .7, .95), taper=.4, nc=18, ds=.12)
                H.seizing(g, b0 + d * .10, d, .085, .14, .022, rng, col=(.6, .52, .42))
                L_ = np.linalg.norm(tip - b0)
                N.furl(g, b0 + d * L_ * .16 - [0, 0, .19], b0 + d * L_ * .95 - [0, 0, .16], .135, rng, bar=.11, tw=.0024, ties=.6, nw=44)
                for t in np.linspace(.18, .94, 7):
                    p = b0 + d * L_ * t; a = np.linspace(0, 6.2832, 20); M = frame(x=d, z=Z3)
                    st.rope(g, p + np.outer(np.cos(a) * (.082 + .030 * np.clip(-np.sin(a), 0, 1)), M[:, 1]) + np.outer(np.sin(a) * (.180 - .015 * np.cos(a * 2)) - .108, M[:, 2]), .012, HEMP, 5, (.6, .52, .42))
                R_(tip - d * .12, (.6, sd * .10, 9.9), .022, .12, HEMP, (.6, .52, .42))
                H.seizing(g, tip - d * .12, d, .062, .08, .014, rng, col=(.6, .52, .42))
    else:
        with O.tuck(g, hu, .012):
            i = 0
            for x, y in ((-2.35, -.85), (-1.55, -.95), (-.75, -.90), (-2.3, .05), (-1.5, -.05), (1.35, -.95), (2.1, -.95), (2.75, -.80)):
                H.cask(g, H.At((x, y + rng.normal(0, .03), .47), (np.cos(i), np.sin(i), 0)), rng, r=.35, h=.90, col=(.45, .85)); i += 1
            for x, y, yaw in ((-2.2, .98, .02), (-1.15, .97, -.05)):
                crate(g, (x, y, .47), rng, .95, .62, .52, yaw)
            crate(g, (-1.65, .98, 1.02), rng, .85, .55, .44, .06)
            for k in range(5):
                bale(g, (1.35 + .85 * (k % 2) + .1 * (k > 1), .25 + .62 * (k // 2 % 2), .47 + (.40 if k == 4 else 0)), rng, .82, .56, .42, rng.normal(0, .1), col=((.62, .52, .40), (.50, .42, .33), (.72, .62, .5))[k % 3])
            for k in range(3):
                bale(g, (4.75 + k * .62, .55 + .1 * (k % 2), 1.455), rng, .6, .5, .36, .3 + k, col=((.62, .52, .40), (.45, .28, .20), (.72, .62, .5))[k])
        # lashings over the casks
        for x in (-2.35, -1.5, 2.1):
            R_((x, -1.75, 1.2), (x + .1, .0 if x < 0 else -.4, 1.42), .02, .0, HEMP, (.6, .52, .42))
    return g


def wattle(g, rng, a, b, h, sp=.17, r=.008):
    """Hurdle: upright rods, withies woven round them"""
    a, b = np.asarray(a, float), np.asarray(b, float); L = np.linalg.norm(b - a); d = (b - a) / L; q = np.cross(d, Z3)
    n = max(3, int(L / sp) + 1); x = np.linspace(0, L, n)
    for i in range(n):
        p = a + d * x[i]
        st.tube(g, H.LB, [p, p + Z3 * h * .5 + q * rng.normal(0, .005), p + Z3 * (h + rng.uniform(.02, .10))], .015, 7, H.withy(rng, .45, .8), cap=True, uoff=rng.random(), tmat=H.LB)
    m = int(h / .024)
    t = np.linspace(-.05, L + .05, n * 4)
    for j in range(m):
        z = .03 + j * .024 + .006 * NY(np.column_stack([t * 2, 0 * t + j * 3, 0 * t]), 1.0, 1)
        w = np.cos(np.pi * (t / L * (n - 1)) + (np.pi if j % 2 else 0)) * (.014 + r) * .95
        P = a + d * t[:, None] + q * w[:, None] + Z3 * z[:, None]
        st.tube(g, H.LB, P, r * rng.uniform(.7, 1.2) * np.linspace(1.1, .75, len(t))[:: rng.choice([-1, 1])], 5, H.withy(rng, .4, .95), cap=True, uoff=rng.random())


REG = dict(faering_a=(faering_a, "village"), oar_a=(oar_a, "village"), sexaering_a=(sexaering_a, "village"), knarr_a=(lambda r: knarr(r, "net"), "village"), knarr_b=(lambda r: knarr(r, "supply"), "village"))

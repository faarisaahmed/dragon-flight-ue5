import numpy as np

import boats as O
import hb as H
from hb import B, Geo, HEMP, HW, IRON, TROPE, X, frame, norm, rotz, smooth, st, tint, Z3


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
    return g


def sexaering_a(rng):
    b, hu = O.sexaering(rng)
    # two harpoons in a forked rest at the bow, their line tub and seal floats
    for x in (2.62, 3.45):
        z = hu.sheer(x)[0][2]
        y = -.30
        B.log(b, (x, y, .62 if x > 3 else .2), (x, y, 1.40), .05, .05, rng, HW, checks=1, col=tint(rng, .7, .9), taper=.1)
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
    O.steering(b, rng, (-3.45, hu.sheer(-3.45)[0][1] + .085, 1.12), 1, L=1.15, bw=.13, top=.48, tiller=.62)
    return b


REG = dict(faering_a=(faering_a, "village"), oar_a=(oar_a, "village"), sexaering_a=(sexaering_a, "village"))

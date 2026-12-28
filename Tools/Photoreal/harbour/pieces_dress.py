"""Dressing for yards and shore (Data/Photoreal/Village/dress_*): new small and middling pieces, origin on the ground at the middle."""
import numpy as np

import boats as O
import hb as H
import nets as N
import pieces_boats as PB
import pieces_harbour as PH
from hb import At, B, DW, EG, Geo, HEMP, HW, IRON, LB, NZ, R, SP, T, TP, TROPE, X, Z3, frame, lash, norm, rotz, smooth, st, tint
from pieces_camp import LEA, fleece, fork
from pieces_harbour import bundle, cauldron, fireplace, fishes, grass, lathe, lump, packing, post, straw, tilt

BONE = "WhaleBone"


def tri(g, x, y0, h, rng, mat=LB, spread=.75, over=.28, d=.085):
    """crossed poles, tied: the end of a drying rack; +-Y feet, crotch at h"""
    cr = None
    for s in (-1, 1):
        a = np.array([x + s * .03, y0 + s * spread, -.10]); c = np.array([x + s * .03, y0, h]); d_ = norm(c - a)
        B.log(g, a, c + d_ * over, d, d * .92, rng, mat, checks=3, col=tint(rng, .55, .9), taper=.2, bow=.01)
        cr = d_
    lash(g, (x, y0, h), norm(np.array([0, spread, h])), norm(np.array([0, -spread, h])), d * .5, rng, turns=6, d=.012)
    return h + d * .55


def codrack(rng):
    """Split cod hung in pairs over poles on crossed trestles, low enough to reach."""
    g = Geo()
    L = 3.6
    for x in (-L / 2, 0, L / 2):
        z = tri(g, x, 0, 1.78, rng)
        X.loose(g, (x + .1, .72), .2, rng); X.loose(g, (x - .1, -.74), .2, rng)
    B.log(g, (-L / 2 - .30, 0, z + .03), (L / 2 + .30, 0, z + .02), .085, .08, rng, DW, checks=2, col=tint(rng, .65, .95), taper=.15, bow=.01)
    for s in (-1, 1):                                                  # side rails lashed across the legs
        y, zz = s * .36, 1.02 + .0
        B.log(g, (-L / 2 - .22, y + s * .05, zz), (L / 2 + .22, y + s * .05, zz + .02), .07, .066, rng, DW, checks=2, col=tint(rng, .65, .95), taper=.15, bow=.01)
        for x in (-L / 2, 0, L / 2):
            lash(g, (x, y + s * .025, zz), (1, 0, 0), norm(np.array([0, -s * .75, 1.78])), .035, rng, turns=4, d=.010, r2=.042)
        fishes(g, rng, (-L / 2 + .08, y + s * .05, zz), (L / 2 - .08, y + s * .05, zz + .02), .034, step=(.10, .17), s=(.80, 1.05))
    fishes(g, rng, (-L / 2 + .06, 0, z + .03), (L / 2 - .06, 0, z + .02), .041, step=(.10, .16), s=(.85, 1.08), dens=.92)
    grass(g, [(x, s * .72) for x in (-L / 2, 0, L / 2) for s in (-1, 1)], rng, 20, .18)
    return g


def herringrack(rng):
    """Herring threaded through the gills on sticks, the sticks laid between two rails."""
    g = Geo()
    L, W, H0 = 1.7, .62, 1.55
    for x in (-L / 2, L / 2):
        for y in (-W / 2, W / 2):
            post(g, x, y, -.14, H0 + .12, .072, rng, LB, checks=2, col=(.55, .85), packed=False) if False else B.log(g, (x, y, -.14), (x + rng.normal(0, .02), y + rng.normal(0, .02), H0 + .14), .072, .068, rng, LB, checks=2, col=tint(rng, .55, .85), taper=.1)
            X.loose(g, (x + .09 * np.sign(x), y), .14, rng)
        B.log(g, (x, -W / 2 - .1, .45), (x, W / 2 + .1, .47), .05, .046, rng, LB, checks=1, col=tint(rng, .55, .85))
    for zz in (H0, H0 - .52):
        for y in (-W / 2, W / 2):
            B.log(g, (-L / 2 - .14, y, zz), (L / 2 + .14, y, zz + .01), .055, .052, rng, LB, checks=2, col=tint(rng, .55, .85), taper=.1)
            for x in (-L / 2, L / 2):
                lash(g, (x, y * 1.03, zz), (1, 0, 0), Z3, .028, rng, turns=4, d=.009, r2=.036)
        x = -L / 2 + .12
        while x < L / 2 - .08:
            a, b = np.array([x, -W / 2 - .06, zz + .035]), np.array([x + rng.normal(0, .02), W / 2 + .06, zz + .035])
            B.log(g, a, b, .014, .013, rng, LB, checks=0, col=tint(rng, .6, .9))
            fishes(g, rng, a + (b - a) * .14, b - (b - a) * .14, .007, step=(.036, .052), kind="HB_DryHerring", s=(.92, 1.12), pair=False, dens=.97)
            x += rng.uniform(.10, .15)
    grass(g, [(x, y) for x in (-L / 2, L / 2) for y in (-W / 2, W / 2)], rng, 20, .14)
    return g


def peat(rng, l=.30, w=.125, h=.085):
    """A cut peat, dried: a brick gone slightly bent and hollow, edges crumbled. Box of six sheets."""
    n = (9, 5, 4); out = []
    sz = np.array([l, w, h]) / 2 * rng.uniform(.88, 1.10, 3); sd = rng.random() * 60; bend = rng.normal(0, .010); tw = rng.normal(0, .10)
    for ax in range(3):
        i, j = [k for k in range(3) if k != ax]
        for s in (-1, 1):
            a, b = np.meshgrid(np.linspace(-1, 1, n[i]), np.linspace(-1, 1, n[j]), indexing="ij")
            q = np.zeros(a.shape + (3,)); q[..., i], q[..., j], q[..., ax] = a, b, s
            e = np.sort(np.abs(q), -1)[..., 1]                                      # how near an edge
            p = q * sz * (1 - .10 * smooth(e, .75, 1.0))[..., None]
            p = p + norm(q) * ((.0055 * NZ(p * 22 + sd, 1.0, 3) + .0030 * NZ(p * 70 + sd, 1.0, 2) - .006 * smooth(e, .8, 1) * np.clip(NZ(p * 30 + sd + 9, 1.0, 2) + .3, 0, 1)))[..., None]
            p[..., 1] *= 1 - .07 * (1 - q[..., 0] ** 2) * 1.0; p[..., 2] += bend * (1 - q[..., 0] ** 2)
            t = tw * q[..., 0]; p = np.stack([p[..., 0], p[..., 1] * np.cos(t) - p[..., 2] * np.sin(t), p[..., 1] * np.sin(t) + p[..., 2] * np.cos(t)], -1)
            nn = np.zeros(3); nn[ax] = s
            out.append((p, q[..., (i, j)] * sz[[i, j]], nn))
    return out


def peatstack(rng):
    """Dried peats: the outside built like a wall, each course leaning the other way, loose ones heaped on top; a creel of them beside."""
    g = Geo()
    temp = [peat(rng) for _ in range(24)]; fib = []

    def lay(c, M, v, k=1.0):
        c = np.asarray(c, float); o = rng.random(2)
        for p, uv, nn in temp[int(rng.integers(24))]:
            st.sheet(g, "Peat", p * k @ M.T + c, uv / st.tile("Peat") + o, v * np.array([1.0, .93, .85]), out=M @ nn)
        if rng.random() < .35:
            fib.append(c + M @ (np.array([.14 * rng.choice([-1, 1]), 0, .02]) * k))
    L, D, H0 = 2.4, 1.05, 1.12
    z, kk = .055, 0
    while z < H0:
        f = z / H0; l, d = L * (1 - .16 * f), D * (1 - .30 * f); ln = .42 * (1 if kk % 2 else -1)
        for sy in (-1, 1):                                               # headers: brick ends outward, set on edge, leaning
            x = -l / 2 + .05
            while x < l / 2 - .02:
                v = rng.uniform(1.0, 1.75) * (1 - .25 * (1 - f))
                lay([x, sy * (d / 2 - .15) + rng.normal(0, .014), z + rng.normal(0, .006)], rotz(np.pi / 2 + rng.normal(0, .06)) @ tilt(np.pi / 2 - ln + rng.normal(0, .06), rng.normal(0, .05)), v)
                x += rng.uniform(.088, .102) / np.cos(ln)
        for sx in (-1, 1):
            y = -d / 2 + .10
            while y < d / 2 - .06:
                lay([sx * (l / 2 - .13) + rng.normal(0, .014), y, z], rotz(rng.normal(0, .06)) @ tilt(np.pi / 2 - ln + rng.normal(0, .06), rng.normal(0, .05)), rng.uniform(1.0, 1.7))
                y += rng.uniform(.095, .108)
        if z > H0 * .82:
            for _ in range(26):
                lay([rng.uniform(-l / 2 + .2, l / 2 - .2), rng.uniform(-.18, .18), z], rotz(rng.random() * 6.3), rng.uniform(1, 1.6))
        z += .116; kk += 1
    for i in range(85):
        x, y = rng.uniform(-.98, .98), rng.normal(0, .17)
        lay([x, np.clip(y, -.34, .34), H0 + .02 + .15 * max(0, 1 - abs(y) / .33) * (1 - abs(x) ** 3 * .6) + rng.uniform(-.02, .03)], rotz(rng.random() * 6.3) @ tilt(rng.normal(0, .35), rng.normal(0, .30)), rng.uniform(1.1, 1.9))
    for i in range(20):
        a = rng.random() * 6.28; lay([np.cos(a) * (L * .5 + rng.uniform(.05, .28)), np.sin(a) * (D * .5 + rng.uniform(.10, .30)), .042], rotz(rng.random() * 6.3) @ tilt(rng.normal(0, .06), rng.normal(0, .06)), rng.uniform(1, 1.7), rng.uniform(.6, 1.0))
    H.basket(g, At((1.62, .30, 0), (0, 1, 0)), rng, lambda z: .18 + .06 * z, .32, n=22, r=.005, pitch=.010, stake=.0065)
    for i in range(20):
        a = rng.random() * 6.28; r = .13 * np.sqrt(rng.random())
        lay([1.62 + np.cos(a) * r, .30 + np.sin(a) * r, .10 + .014 * i], rotz(rng.random() * 6) @ tilt(rng.normal(0, .4), rng.normal(0, .5)), rng.uniform(1.0, 1.8), .85)
    F = np.array(fib); i = np.repeat(np.arange(len(F)), 8)
    T.blades(g, rng, F[i] + rng.normal(0, .02, (len(i), 3)), rng.random(len(i)) * 6.28, rng.uniform(.03, .08, len(i)), rng.uniform(.0014, .0026, len(i)), rng.uniform(.3, 1.7, len(i)), rng.uniform(.2, 1.4, len(i)), rng.choice(T.DEAD, len(i)), 3, paint=.75)
    grass(g, [(-1.25, .5), (1.25, .5), (0, .66), (-.6, .64), (.6, .64), (1.62, .3), (-.9, -.62), (.3, -.64), (1.0, -.6)], rng, 34, .22)
    return g


def firewood(rng):
    g = Geo()
    L, D, H0 = 2.1, .46, 1.12
    TP.woodpile(g, rng, At((0, 0, 0), (0, 1, 0)), L=L, H=H0, D=D)
    for i in range(5):                                                       # birch bark laid over the top, a stone or two on it
        x0 = -L / 2 + .04 + i * .40
        u, v = np.meshgrid(np.linspace(0, 1, 16), np.linspace(-1, 1, 20), indexing="ij")
        x, y = x0 + u * .50 + .02 * v, v * (D / 2 + .10)
        z = H0 + .165 + .020 * np.sin(u * np.pi) - .07 * np.abs(v) ** 3 + .02 * (i % 2) + .010 * H.nz(x * 6, y * 6) - .10 * smooth(np.abs(x) / (L / 2), .6, 1.0)
        H.shell(g, "BirchBark", np.stack([x, y, z], -1), .004, np.stack([x, y], -1) / st.tile("BirchBark") + rng.random(2), rng.uniform(.7, 1.0), col2=np.array([.62, .42, .28]))
    for x in (-.62, .15, .70):
        X.loose(g, (x, rng.normal(0, .05)), .20, rng, z=H0 + .175, sink=.05)
    PH.TP_split(g, rng, (1.45, .35), 9, yaw=.9)
    for i in range(40):
        a, r = rng.random() * 6.28, 1.0 * np.sqrt(rng.random())
        c = np.array([.9 + np.cos(a) * r, .55 + np.sin(a) * r * .5, .008]); q = rotz(rng.random() * 6) @ np.array([1.0, 0, 0]) * rng.uniform(.015, .04)
        st.tube(g, "FreshSplitWood", [c - q, c + q], rng.uniform(.002, .005), 4, rng.uniform(.6, 1), cap=True, tmat="FreshSplitWood", flat=.4)
    grass(g, [(-1.0, .3), (-.3, .3), (.5, .3), (-1.0, -.3), (1.0, -.3), (0, -.3)], rng, 26, .22)
    return g


def barrels(rng):
    g = Geo()
    y = (0, 1, 0)
    H.cask(g, At((-.42, .10, 0), y), rng, r=.27, h=.78, col=(.5, .85))
    H.cask(g, At((.20, .22, 0), (.6, 1, 0)), rng, r=.24, h=.66, col=(.45, .8))
    H.cask(g, At((.50, -.42, 0), (1, .3, 0)), rng, r=.33, h=.36, belly=-.05, staves=17, hoops=(.12, .22, .80, .90), top="open", col=(.55, .9), liquid=("ST_Water", .72, 1.0), handles=True, wet=.3)
    k = Geo(); H.cask(k, At((0, 0, 0), y), rng, r=.21, h=.56, col=(.45, .8))
    g.join(k.moved(rotz(.5) @ np.array([[0, 0, 1.0], [0, 1, 0], [-1, 0, 0]]), (-.66, -.48, .235)))
    for s in (-1, 1):
        X.loose(g, (-.40 + s * .18, -.40 + s * .22), .13, rng)
    H.place(g, H.scan("wooden_bucket_01"), (.02, -.66, 0), rotz(1.3), 1.0, (.50, .66, .84))
    grass(g, [(-.42, .1), (.2, .22), (.5, -.42), (-.5, -.45)], rng, 30, .34)
    return g


def creels(rng):
    """A back-creel with its plaited strap, a round basket, one on its side, wrack in the last."""
    g = Geo(); y = (0, 1, 0)
    H.basket(g, At((-.45, .05, 0), y), rng, lambda z: .155 + .085 * z ** .8, .54, n=26, r=.0044, pitch=.0088, open_=((.52, .70),), stake=.006)
    a = np.linspace(0, 1, 20)
    q = H.spline([(-.68, -.10, .44), (-.62, -.32, .30), (-.45, -.42, .18), (-.26, -.33, .27), (-.21, -.10, .44)], .02)
    H.sweep(g, HEMP, q, np.cross(norm(np.gradient(q, axis=0)), norm(np.array([0, -.6, .8]))), np.repeat([norm(np.array([0, -.6, .8]))], len(q), 0), H.rrect(.045, .010, .004), np.array([.60, .52, .42]))
    H.basket(g, At((.12, .22, 0), y), rng, lambda z: .20 + .05 * np.sin(z * 2.2), .27, n=26, r=.0046, pitch=.0092, stake=.006, col=(.35, .8))
    k = Geo(); H.basket(k, At((0, 0, 0), y), rng, lambda z: .15 + .07 * z, .40, n=24, r=.0046, pitch=.0092, stake=.006, col=(.5, 1.0))
    g.join(k.moved(rotz(-.5) @ tilt(0, -.17) @ np.array([[0, 0, 1.0], [0, 1, 0], [-1, 0, 0]]), (.18, -.48, .165)))
    H.place(g, H.scan("wicker_basket_01"), (.70, .12, 0), rotz(.4), 1.0, (.62, .78, .95))
    f = PH.N_fish("HB_FreshCod")
    for i in range(5):
        M = rotz(rng.uniform(-.7, .7) + 1.57) @ tilt(1.45 + rng.normal(0, .15), .1)
        g.join(f.moved(rotz(rng.uniform(-.5, .5)) @ tilt(np.pi / 2 * .96, 0) * .62, (.12 + rng.normal(0, .05), .22 + rng.normal(0, .05), .235 + .022 * i))) if False else None
    q = [[.62 + rng.normal(0, .05), -.52 + rng.normal(0, .06), .05, rng.normal(0, .3), rng.normal(0, .3), 1] for _ in range(4)]
    PH.weed(g, rng, np.array(q), s=(.35, .55))
    grass(g, [(-.45, .05), (.12, .22), (.18, -.48)], rng, 26, .24)
    return g


def ropes(rng):
    g = Geo()
    O.coil(g, (-.48, .05, 0), rng, R0=.24, d=.030, turns=5, layers=4, mat=HEMP, col=(.62, .54, .43), tail=[(-.12, -.18, .02), (.05, -.42, .015), (.30, -.50, .015)])
    O.coil(g, (.22, .28, 0), rng, R0=.18, d=.020, turns=6, layers=4, mat=TROPE)
    O.coil(g, (.52, -.22, 0), rng, R0=.15, d=.014, turns=6, layers=4, mat="TarredLeather", col=(.9, .85, .8), fuzz=0, tail=[(.75, -.36, .01), (.92, -.30, .01)])
    B.log(g, (-.1, .62, .045), (.55, .66, .045), .075, .07, rng, HW, checks=1, col=tint(rng, .5, .8))
    grass(g, [(-.48, .05), (.22, .28), (.52, -.22)], rng, 22, .28)
    return g


def netheap(rng):
    g = Geo()
    N.heap(g, (0, 0, 0), .52, .36, rng, n=(110, 76), bar=.050, r=.0013, kind="bark", floats=14, stones=12, line=True)
    N.heap(g, (.62, -.38, 0), .30, .18, rng, n=(64, 44), bar=.040, r=.0011, kind="pale", floats=6, stones=6, line=True)
    grass(g, [(0, 0), (.62, -.38)], rng, 46, .46)
    return g


def vertebra(rng, s=1.0):
    """One whale vertebra: spongy discs, a waisted drum, arch, tall spine, flat side blades. Drum along X."""
    k = Geo()
    q = H.spline(np.array([(.001, -.105, 0), (.09, -.108, 0), (.150, -.100, 0), (.160, -.085, 0), (.150, -.060, 0), (.132, 0, 0), (.150, .060, 0), (.160, .085, 0), (.150, .100, 0), (.09, .108, 0), (.001, .105, 0)]), .010)[:, :2] * s
    M = np.array([[0, 0, 1.0], [1, 0, 0], [0, 1, 0]])
    lathe(k, BONE, (0, 0, 0), q, 48, M=M, col=lambda P: ((.80 + .14 * NZ(P * 12, 1.0, 3)) * (1 - .35 * (np.abs(P[..., 0]) > .092 * s) * np.clip(.6 + NZ(P * 40, 1.0, 2), 0, 1)))[..., None] * np.array([1, .96, .88]), wob=.007 * s, seed=rng.random() * 40)

    def blade(pts, w, t, up):
        C = H.spline(np.asarray(pts, float) * s, .02); n = len(C); T_ = norm(np.gradient(C, axis=0))
        Bn = norm(np.asarray(up, float) - T_ * (T_ @ np.asarray(up, float))[:, None]); S = np.cross(Bn, T_)
        w = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(w)), w); t = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(t)), t)
        a = np.linspace(0, 6.2832, 15)[:-1]
        pr = np.stack([np.cos(a)[None] * w[:, None] / 2, np.sin(a)[None] * t[:, None] / 2], -1) * s * (1 + .10 * H.nz(np.arange(n)[:, None] * .4, a * 1.0, rng.random() * 30))[..., None]
        H.sweep(k, BONE, C, S, Bn, pr, (.84 + .10 * NZ(C * 9, 1.0, 2))[:, None] * np.array([1, .96, .88]), uoff=rng.random(2), capmat=BONE)
    for sd in (-1, 1):
        blade([(0, sd * .085, .115), (0, sd * .100, .185), (0, sd * .045, .245), (0, 0, .270)], [.10, .085, .09, .09], [.035, .028, .035, .05], (0, 1, .2))
        blade([(0, sd * .12, .02), (-.01, sd * .22, .015), (-.03, sd * .33, -.005), (-.045, sd * .385, -.015)], [.15, .105, .15, .085], [.075, .026, .014, .007], (0, 0, 1))
    blade([(0, 0, .235), (-.02, 0, .34), (-.05, 0, .46), (-.08, 0, .56)], [.16, .115, .15, .10], [.07, .026, .016, .008], (0, 1, 0))
    return k


def rib(rng, L=2.2, bend=1.65, w=.105):
    k = Geo()
    n = 64
    a = np.linspace(0, bend, n)
    r = L / bend
    C = np.stack([np.sin(a) * r, (1 - np.cos(a)) * r, .02 * np.sin(a * 5)], 1)
    T_ = norm(np.gradient(C, axis=0)); Bn = np.repeat([Z3], n, 0); S = np.cross(Bn, T_)
    t = np.linspace(0, 1, n)
    ww = w * np.interp(t, [0, .03, .10, .22, .6, .92, 1], [.50, .80, .62, .92, 1.0, .85, .62]); tt = w * np.interp(t, [0, .05, .2, .6, 1], [.52, .60, .46, .30, .20])
    th = np.linspace(0, 6.2832, 23)[:-1]
    pr = np.stack([np.cos(th)[None] * ww[:, None] / 2, np.sin(th)[None] * tt[:, None] / 2 * (1 - .15 * np.cos(th))[None]], -1) * (1 + .035 * H.nz(t[:, None] * 14, np.cos(th), np.sin(th)))[..., None]
    c = (.82 + .13 * H.nz(t[:, None] * 9, np.cos(th) * 1.5, np.sin(th) * 1.5, 3))[..., None] * np.array([1, .96, .88])
    H.sweep(k, BONE, C, S, Bn, pr, np.clip(c, 0, 1), uoff=rng.random(2), capmat=BONE)
    return k


def whalebone(rng):
    g = Geo()
    g.join(rib(rng).moved(rotz(.25) @ tilt(.06, -.01), (-1.05, -.50, .055)))
    g.join(rib(rng, 1.7, 1.5, .09).moved(rotz(2.6) @ tilt(-.08, -.05), (.95, .62, .05)))
    g.join(vertebra(rng).moved(rotz(.5) @ tilt(.30, .05), (.30, .02, .150)))
    g.join(vertebra(rng, .92).moved(rotz(-.6) @ tilt(np.pi / 2 + .25, 0) , (-.42, .36, .15)))
    g.join(vertebra(rng, .85).moved(rotz(1.9) @ tilt(0, np.pi / 2), (.86, -.42, .085)))
    grass(g, [(-.8, -.45), (-.2, -.3), (.3, .02), (-.42, .36), (.86, -.42), (.5, .7), (0, .8)], rng, 34, .26)
    for m in (BONE,):                                                        # green where the ground keeps it damp
        g.paint(lambda P, N_: 1 - (smooth(P[:, 2], .13, .0) * np.clip(.55 + .8 * NZ(P * 7, 1.0, 3), 0, 1))[:, None] * np.array([.62, .42, .66]), (m,))
    return g


def quern(rng):
    """Hand-mill on a flat stone, meal round it, a bowl of barley."""
    g = Geo(); S_ = "ST_GreyFieldstone"
    R.slab(g, (0, 0), .78, .70, .16, rng, z=.10, tilt=.0)
    c1 = lambda P: ((.75 + .16 * NZ(P * 11, 1.0, 3)))[..., None] * np.array([1, .98, .95])  # noqa: E731
    pr = lambda r, h, e, hole: H.spline(np.array([(hole, 0, 0), (r * .96, 0, 0), (r, e, 0), (r * 1.005, h * .6, 0), (r * .97, h - e, 0), (r * .90, h, 0), (hole * 2.2, h * 1.02, 0), (hole * 1.15, h * .93, 0), (hole, h * .75, 0), (hole, 0, 0)]), .010)[:, :2]  # noqa: E731
    z0 = .108
    lathe(g, S_, (0, 0, z0), pr(.245, .105, .014, .012), 60, col=c1, wob=.005)
    lathe(g, S_, (.004, .002, z0 + .118), pr(.225, .085, .014, .042), 60, col=lambda P: c1(P) * .92, wob=.005, seed=9)
    z1 = z0 + .118 + .080
    B.log(g, (.155, .05, z1 - .03), (.163, .055, z1 + .15), .034, .032, rng, HW, checks=0, col=tint(rng, .7, .95), taper=-.2)
    B.log(g, (-.048, 0, z1 - .010), (.048, 0, z1 - .010), .020, .014, rng, HW, checks=0, col=(.7, .68, .64), nc=8)
    a = np.linspace(0, 6.2832, 80)                                              # meal in the seam and on the slab
    rr = np.array([.225, .25, .275, .31, .335])[:, None]
    zz = np.array([.004, .016, .013, .004, -.006])[:, None] + z0
    q = np.stack([rr * (1 + .06 * H.nz(np.cos(a) * 2, np.sin(a) * 2, rr * 3)) * np.cos(a), rr * (1 + .06 * H.nz(np.cos(a) * 2, np.sin(a) * 2, rr * 3)) * np.sin(a), zz + 0 * a], -1); q[2:, :, 2] += .012 * np.maximum(0, H.nz(np.cos(a) * 3, np.sin(a) * 3, rr[2:] * 0)); q[:, -1] = q[:, 0]
    st.sheet(g, "HB_Clay", q, q[..., :2] / .5, np.array([1.0, 1.0, .92]), out=(0, 0, 1))
    H.place(g, H.scan("wooden_bowl_01"), (.36, -.40, 0), rotz(.4), .85, (.60, .74, .88))
    b = Geo()
    n = 420; t = rng.random(n) * 6.28; r = .088 * np.sqrt(rng.random(n)); p = np.stack([.36 + np.cos(t) * r, -.40 + np.sin(t) * r, .066 + .012 * (1 - (r / .088) ** 2) + rng.random(n) * .006], 1)
    H.knots(b, "FreshSplitWood", p, .0036, rng, np.array([.95, .78, .48])); g.join(b)
    u = np.linspace(0, 6.2832, 25); w = np.array([0, .5, 1])[:, None]; q = np.stack([.36 + w * .088 * np.cos(u), -.40 + w * .088 * np.sin(u), .064 + .010 * (1 - w ** 2) + 0 * u], -1)
    st.sheet(g, "HB_Clay", q, q[..., :2] / .5, np.array([.62, .50, .30]), out=(0, 0, 1))
    grass(g, [(0, 0), (.36, -.4)], rng, 40, .40)
    return g


def cooking(rng):
    """Small fire, pot on a tripod, a griddle, trencher, ladle, a stool of a log."""
    g = Geo()
    fireplace(g, (0, 0, 0), .42, rng, w=(.18, .27), wood=5, coals=70)
    top = np.array([0, 0, 1.55])
    for i in range(3):
        a = .5 + i * 2.094; f = np.array([np.cos(a) * .72, np.sin(a) * .72, -.04]); d = norm(top - f)
        H.rod(g, [f, f + (top - f) * .5, top + d * .06 + [np.cos(a + 1.8) * .03, np.sin(a + 1.8) * .03, 0]], .012, rng, sides=8, ds=.05)
    H.ring(g, top + [0, 0, .005], (0, 0, 1), .038, .007, rng)
    PH.chain(g, (0, 0, 1.50), (0, 0, .86), rng, r=.0045, pitch=.040)
    k = Geo(); cauldron(k, np.zeros(3), .55, rng, H_=.52, t=.014, bail=True); k = k.moved(np.eye(3) * .37, (0, 0, 0)); lo = min(p[0][:, 2].min() for v in k.p.values() for p in v); hi = max(p[0][:, 2].max() for v in k.p.values() for p in v)
    g.join(k.moved(np.eye(3), (0, 0, .865 - hi)))
    a = np.linspace(0, 6.2832, 30); w = np.array([0, .5, 1])[:, None]
    # griddle on its long handle, leaning on the stones
    kk = Geo(); lathe(kk, IRON, (0, 0, 0), [(.001, 0), (.15, 0), (.155, .008), (.147, .008), (.001, .005)], 40, col=.7, wob=.0015)
    H.bar(kk, [(.14, 0, .005), (.30, 0, .03), (.52, 0, .05), (.60, 0, .05)], .024, .007, rng)
    g.join(kk.moved(rotz(-.9) @ tilt(.03, .10), (.36, -.60, .10)))
    B.log(g, (-.86, -.42, 0), (-.85, -.42, .36), .30, .29, rng, LB, checks=5, col=tint(rng, .6, .85), nc=30)
    H.place(g, H.scan("wooden_bowl_01"), (-.84, -.42, .362), rotz(.4), .9, (.60, .74, .88))
    H.place(g, H.scan("wooden_spoon"), (-.72, .52, .012), rotz(1.4), 1.0)
    H.place(g, H.scan("wooden_bucket_01"), (.82, .52, 0), rotz(.7), .95, (.50, .66, .84))
    TP.split_wood(g, rng, (.56, .60, .05), (-.44, .12, .0), .05); TP.split_wood(g, rng, (.50, .72, .05), (-.40, .10, .0), .05); TP.split_wood(g, rng, (.52, .66, .125), (-.42, .08, .0), .045)
    grass(g, [(-.86, -.42), (.82, .52), (.4, .7)], rng, 24, .22)
    return g


def rake(rng, L=1.75):
    k = Geo(); B.log(k, (0, 0, 0), (0, 0, L), .031, .030, rng, HW, checks=0, col=tint(rng, .75, .95), bow=.006, nc=12)
    B.log(k, (-.33, .0, L + .012), (.33, 0, L + .012), .045, .040, rng, HW, checks=0, col=tint(rng, .7, .9), nc=12)
    for i in range(10):
        x = -.295 + .0655 * i; B.log(k, (x, .015, L + .012), (x + rng.normal(0, .004), -.105, L + .004), .015, .013, rng, HW, checks=0, col=tint(rng, .6, .9), taper=.5, nc=8)
    for s in (-1, 1):
        B.log(k, (0, 0, L - .22), (s * .16, 0, L + .005), .016, .015, rng, HW, checks=0, col=tint(rng, .7, .9), nc=8)
    return k


def spade(rng, L=1.25):
    """Peat and turf spade: ash shaft, broad wooden blade shod with an iron rim"""
    k = Geo(); B.log(k, (0, 0, .28), (0, 0, L), .036, .034, rng, HW, checks=0, col=tint(rng, .75, .95), bow=.004, nc=12)
    B.log(k, (-.075, 0, L), (.075, 0, L), .036, .034, rng, HW, checks=0, col=tint(rng, .7, .9), nc=12)
    B.plank(k, (0, 0, .02), (0, 0, .36), .17, .024, (0, 1, 0), rng, HW, tint(rng, .6, .85), splits=0, wane=.003, ds=.04, endmat=HW)
    H.bar(k, [(-.088, 0, .17), (-.090, 0, .06), (-.080, 0, .010), (0, 0, -.004), (.080, 0, .010), (.090, 0, .06), (.088, 0, .17)], .034, .012, rng, up=(0, 0, 1) if False else (.001, .0, .002), taper=[.7, 1, 1.3, 1.5, 1.3, 1, .7])
    return k


def hayfork(rng, L=1.8):
    k = Geo(); B.log(k, (0, 0, 0), (0, 0, L - .42), .035, .033, rng, HW, checks=0, col=tint(rng, .75, .95), bow=.008, nc=12)
    for s in (-1, 1):
        q = H.spline([(0, 0, L - .50), (s * .03, 0, L - .36), (s * .09, .01, L - .18), (s * .10, .05, L)], .02)
        st.tube(k, HW, q, np.linspace(.015, .008, len(q)), 9, tint(rng, .75, .95), wob=.05, tmat=HW)
    H.seizing(k, (0, 0, L - .43), Z3, .018, .05, .005, rng)
    return k


def tools(rng):
    """Leans on a wall whose face is the plane y = 0; everything stands at -Y."""
    g = Geo()

    def lean(k, x, L, foot, roll=0.0, yaw=0.0, z=0.0, turn=False):
        a = np.arcsin(min(foot / L, .9))
        M = np.array([[np.cos(roll), 0, np.sin(roll)], [0, 1, 0], [-np.sin(roll), 0, np.cos(roll)]]) @ np.array([[1, 0, 0], [0, np.cos(a), np.sin(a)], [0, -np.sin(a), np.cos(a)]]) @ rotz(yaw)
        g.join(k.moved(M, (x, -foot - .03, z)))
    lean(rake(rng), -.62, 1.76, .40, .05)
    lean(hayfork(rng), -.18, 1.8, .42, -.07, .3)
    lean(spade(rng), .22, 1.25, .34, .03, .1, z=.01)
    k = Geo(); PO = O.oar(k, rng, np.eye(3), np.zeros(3)) if False else None
    k = Geo(); B.log(k, (0, 0, 0), (0, 0, 2.15), .05, .046, rng, LB, checks=1, col=tint(rng, .6, .85), taper=.3, bow=.01); lean(k, .55, 2.15, .46, .10)
    k = Geo(); B.log(k, (0, 0, 0), (0, 0, 1.45), .034, .032, rng, HW, checks=0, col=tint(rng, .7, .9), nc=12)               # flail
    H.ring(k, (0, 0, 1.47), (0, 1, 0), .022, .005, rng, mat=LEA, col=.95); B.log(k, (.03, 0, 1.44), (.09, -.02, .86), .042, .040, rng, HW, checks=0, col=tint(rng, .6, .8), taper=-.2, nc=12)
    lean(k, .86, 1.45, .32, -.04)
    H.place(g, H.scan("wooden_bucket_01"), (-1.0, -.30, 0), rotz(.4), 1.0, (.50, .66, .84))
    O.coil(g, (.98, -.34, 0), rng, R0=.13, d=.016, turns=5, layers=3, mat=HEMP, col=(.62, .54, .43))
    X.loose(g, (.40, -.52), .20, rng); X.loose(g, (-.36, -.56), .15, rng)
    grass(g, [(-.62, -.4), (-.18, -.42), (.22, -.36), (.55, -.45), (.86, -.33), (-1.0, -.1), (0, -.05), (.4, -.05)], rng, 26, .2)
    return g


def hayrack(rng):
    """Hesje: hay hung to dry over poles and lines between stakes."""
    g = Geo()
    L = 5.2; hs = (.62, 1.06, 1.50)
    for i, x in enumerate(np.linspace(-L / 2, L / 2, 5)):
        B.log(g, (x, 0, -.25), (x + rng.normal(0, .04), rng.normal(0, .03), 1.80 + rng.uniform(-.05, .1)), .075, .07, rng, LB, checks=2, col=tint(rng, .55, .9), taper=.15)
        if i in (0, 4):
            s = -1 if i == 0 else 1
            B.log(g, (x + s * .95, 0, -.1), (x + s * .04, .03, 1.42), .065, .06, rng, LB, checks=1, col=tint(rng, .55, .9), taper=.15); lash(g, (x + s * .06, .02, 1.36), Z3, (s * .9, 0, -1.5), .036, rng, turns=5, d=.010)
    B.log(g, (-L / 2 - .2, .05, hs[2] + .03), (L / 2 + .2, .05, hs[2] + .05), .06, .056, rng, LB, checks=2, col=tint(rng, .55, .9), taper=.15)
    for h in hs[:2]:
        t = np.linspace(-L / 2, L / 2, 40); st.rope(g, np.stack([t, 0 * t + .04, h - .02 * np.abs(np.sin(t / L * 4 * np.pi))], 1), .012, HEMP, 6, (.62, .54, .43))
    for lv, h in enumerate(hs):
        nx = 150
        x = np.linspace(-L / 2 + .12, L / 2 - .12, nx)
        v = np.linspace(-1, 1, 23)
        Xg, V = np.meshgrid(x, v, indexing="ij")
        full = np.clip(.75 + .75 * NZ(np.stack([x * 1.7, 0 * x + lv * 9, 0 * x], -1), 1.0, 2), .25, 1.15)[:, None] * smooth(np.minimum(x + L / 2, L / 2 - x), .05, .35)[:, None]
        drop = (.50 + .16 * NZ(np.stack([Xg * 2.5, np.sign(V) * 3 + lv, 0 * V], -1), 1.0, 3)) * (.5 + .5 * full)
        a = np.abs(V)
        th = (.055 + .085 * np.sin(np.clip(a * 1.15, 0, 1) * np.pi) ** .8) * full
        y = .04 + np.sign(V) * (th * (.35 + .65 * smooth(a, 0, .4)) + .012 * H.nz(Xg * 9, V * 5, lv))
        z = h + .055 * full * (1 - a * 3).clip(0, 1) + .03 - drop * np.clip((a - .12) / .88, 0, 1) + .012 * H.nz(Xg * 8, V * 4, lv + 5)
        P = np.stack([Xg, y, z], -1)
        st.sheet(g, "ReedThatch", P, np.stack([Xg * 2, z * 2], -1) / st.tile("ReedThatch"), np.array([.95, .88, .60]), away=(0, .04, h - .25) if False else None, out=np.stack([0 * V, np.sign(V) + (V == 0) * 0, .3 + 0 * V + (a < .2) * 2], -1))
        o_ = np.stack([0 * V, np.sign(V), .3 + (a < .2) * 2.0], -1)                          # the underside of the hay, in shade
        st.sheet(g, "ReedThatch", P - np.sign(V)[..., None] * np.array([0, .002, 0]) + np.array([0, 0, .002]), np.stack([Xg * 2, z * 2], -1) / st.tile("ReedThatch"), np.array([.42, .38, .26]), out=-o_)
        n = 9500
        i, j = rng.integers(1, nx - 1, n), rng.integers(1, 22, n)
        p = P[i, j] + np.stack([rng.normal(0, .015, n), np.sign(v[j]) * rng.uniform(-.01, .012, n), rng.normal(0, .01, n)], 1)
        topn = np.abs(v[j]) < .25
        az = np.where(rng.random(n) < .5, np.sign(v[j] + 1e-6) * np.pi / 2 + rng.normal(0, .5, n), rng.random(n) * 6.283)
        p0 = np.where(topn, rng.uniform(1.0, 1.7, n), rng.uniform(1.9, 3.0, n))
        T.blades(g, rng, p, az, rng.uniform(.10, .34, n), rng.uniform(.0018, .0040, n), p0, rng.uniform(-.2, .9, n), np.where(rng.random(n) < .16, rng.choice(T.GREEN, n), rng.choice(T.DEAD, n)), 3, tint=1.0, ao=1.0)
    straw(g, rng, (0, 0, 0), 2.4, 500, h=.02)
    grass(g, [(x, 0) for x in np.linspace(-L / 2, L / 2, 5)], rng, 40, .25)
    return g


def cloth(g, rng, a, b, drop, over, stripes=None, col=(.8, .7, .55), mat="HB_Sail", nu=50, t=.004, k0=0.0):
    """a web of cloth thrown over the line a-b, settled"""
    a, b = np.asarray(a, float), np.asarray(b, float); W = np.linalg.norm(b - a); d = (b - a) / W; q = np.cross(d, Z3)
    Lc = drop + over; nv = int(Lc / .035); nu = int(W / .035)
    u, v = np.linspace(0, 1, nu), np.linspace(0, 1, nv); U, V = np.meshgrid(u, v, indexing="ij")
    s = V * Lc - over
    P = a + d * (U * W * .93 + W * .035)[..., None] + q * (np.sign(s) * np.minimum(np.abs(s), .03) + .02 * np.sin(U * 19 + V * 3) * np.minimum(1, np.abs(s) * 4))[..., None] + Z3 * (.03 - np.abs(s))[..., None]
    rest = np.stack([U * W, V * Lc, 0 * U], -1)
    S = H.Sim(thick=.010, pad=.006); S.flat(-5); S.cap(a - d * .3, b + d * .3, .010, .9)
    fx = np.zeros(nu * nv, bool); fx.reshape(nu, nv)[:, np.abs(v * Lc - over).argmin()] = True       # held where it lies over the line
    S.cloth(P, rest=rest, fixed=fx); S.run(130, 12, damp=2.5)
    x = S.x.reshape(nu, nv, 3)
    c = np.ones((nu, nv, 1)) * np.asarray(col, float)
    if stripes is not None:
        for v0, w, cc in stripes:
            m = smooth(np.abs(V - v0), w, w * .75)[..., None]; c = c * (1 - m) + np.asarray(cc) * m
    c = c * (.90 + .10 * H.nz(U * 3, V * 3, k0, 3))[..., None]
    H.shell(g, mat, x, t, np.stack([U * W, V * Lc], -1) / st.tile(mat), np.clip(c, 0, 1))
    for vv, sg in ((0, -1), (-1, 1)):                                     # fringe
        e = x[:, vv]; m = nu * 3
        i = np.linspace(0, nu - 1, m); p = np.stack([np.interp(i, np.arange(nu), e[:, j]) for j in range(3)], 1)
        H.bars(g, mat, p, p + np.stack([rng.normal(0, .006, m), rng.normal(0, .006, m), -rng.uniform(.03, .055, m)], 1), .0016, 3, col=np.clip(np.asarray(col) * .95, 0, 1), segs=2, sag=np.full(m, .003))
    return x


def woolline(rng):
    """Cloth, dyed hanks and washed fleeces drying on a hide line between posts."""
    g = Geo(); L = 4.2; z0 = 1.72
    for s in (-1, 1):
        post(g, s * L / 2, 0, -.2, 1.95, .095, rng, LB, lean=(s * .05, 0), checks=3, col=(.55, .85)); packing(g, (s * L / 2, 0), rng, 5, .16, (.1, .18))
        st.rope(g, H.spline([(s * (L / 2 + .06), 0, z0 + .06), (s * (L / 2 + .55), .02, .85), (s * (L / 2 + 1.05), .03, .04)], .05), .013, HEMP, 6, (.62, .54, .43)); PH.stake(g, (s * (L / 2 + 1.07), .03, 0), rng) if False else B.log(g, (s * (L / 2 + 1.14), .03, -.12), (s * (L / 2 + 1.04), .03, .17), .035, .033, rng, LB, checks=0, col=tint(rng, .6, .85))
        H.seizing(g, (s * (L / 2 + .045), 0, z0 + .06), Z3, .050, .035, .012, rng)
    t = np.linspace(-1, 1, 60); ln = np.stack([t * L / 2, 0 * t, z0 + .06 - .10 * (1 - t ** 2)], 1); st.rope(g, ln, .013, TROPE, 6, .95)
    at = lambda x: np.array([x, 0, z0 + .06 - .10 * (1 - (x / (L / 2)) ** 2)])  # noqa: E731
    madder, weld, woad, wht = (.62, .20, .12), (.72, .58, .24), (.25, .32, .40), (.86, .80, .68)
    cloth(g, rng, at(-1.85), at(-1.00), .92, .62, [(.10, .035, madder), (.18, .012, woad), (.90, .035, madder), (.82, .012, woad)], wht)
    cloth(g, rng, at(-.86), at(-.30), .70, .55, None, madder, k0=5)
    x = -.16
    for i, c in enumerate((weld, weld, wht, madder, woad, wht)):               # hanks of yarn: loops hung over the line
        n = 130; p0 = at(x)
        a = rng.normal(0, 1, n); h = .46 + rng.normal(0, .012, n); w = .014 + .020 * rng.random(n); tw = rng.random(n) * 6.28
        for sg in (-1, 1):
            A = p0 + np.stack([a * .012, sg * (.006 + .008 * rng.random(n)), .010 + .006 * rng.random(n)], 1); C = A * [1, 1, 0] + np.stack([a * .016 + 0 * h, sg * w * .3, p0[2] - h], 1) - [0, 0, 0]
            H.bars(g, "Wadmal", A, C, .0019, 3, sag=np.abs(a) * .012 + .006, col=np.clip(np.array(c) * 1.1 * rng.uniform(.8, 1.1, (n, 1)), 0, 1), segs=6, fall=.1, seed=i)
        H.seizing(g, p0 - [0, 0, .06], Z3, .024, .014, .004, rng, mat="Wadmal", col=np.array(c) * .8)
        x += .125
    for x, c in ((.82, (1, .96, .86)), (1.42, (.62, .54, .46))):                  # fleeces over the line, wool out
        kk = Geo(); fleece(kk, rng, np.zeros(3), 1.15, .56, 0, c, h=.06, n=12000)
        p0 = at(x + .10)
        for m in kk.p:
            q = []
            for (P, n, uv, col, tr, w1) in [(v[0], v[1], v[2], v[3], v[4], v[5]) for v in kk.p[m]]:
                q.append((P, n, uv, col, tr, w1))
            kk.p[m] = q

        def fold(P):
            s_, w_, h_ = P[:, 0], P[:, 1], P[:, 2]; r = .02
            th = np.clip(s_ / r, -np.pi / 2, np.pi / 2); ex = np.abs(s_) - r * np.pi / 2
            y = np.where(ex > 0, np.sign(s_) * (r + h_ + .02 * np.sin(w_ * 14)), np.sin(th) * (r + h_)); z = np.where(ex > 0, -np.maximum(ex, 0), np.cos(th) * (r + h_))
            return np.stack([w_, y, z], 1) + p0
        for m in list(kk.p):
            for v in kk.p[m]:
                P = np.asarray(v[0], float); e = 1e-3; Q = fold(P); Nq = norm(fold(P + np.asarray(v[1], float) * e) - Q)
                tr = v[4]; g.add(m, Q, tr if np.cross(Q[tr[:, 1]] - Q[tr[:, 0]], Q[tr[:, 2]] - Q[tr[:, 0]]).ravel() @ Nq[tr[:, 0]].ravel() > 0 else tr[:, ::-1], v[2], v[3], Nq)
        u, w = np.meshgrid(np.linspace(-.49, .49, 60), np.linspace(-.19, .19, 16), indexing="ij")
        H.shell(g, "HB_Skin", fold(np.stack([u, w * (1 - .3 * (np.abs(u) / .49) ** 4), 0 * u - .003], -1).reshape(-1, 3)).reshape(60, 16, 3), .003, np.stack([u, w], -1), .8)
    H.basket(g, At((.35, .55, 0), (0, 1, 0)), rng, lambda z: .20 + .07 * z, .28, n=26, r=.0046, pitch=.0092, stake=.006)
    fleece(g, rng, np.array([.35, .55, .20]), .46, .42, .3, (1, .96, .86), h=.10, n=5000)
    grass(g, [(-L / 2, 0), (L / 2, 0), (.35, .55)], rng, 34, .24)
    return g


def hurdle(rng):
    """Woven sheep hurdle, 1.9 m, pushed into the ground; along X."""
    g = Geo(); W, H0 = 1.90, 1.00; n = 11
    x = np.linspace(-W / 2, W / 2, n)
    for i, xx in enumerate(x):
        d = .038 if i in (0, n - 1) else .028
        B.log(g, (xx, 0, -.16), (xx + rng.normal(0, .01), rng.normal(0, .008), H0 + rng.uniform(.05, .16)), d, d * .95, rng, LB, checks=0, col=H.withy(rng, .5, .85) * .95, taper=.15, nc=9)
    m = int(H0 / .030); t = np.linspace(-.03, 1.03, n * 5)
    for j in range(m):
        z = .05 + j * .030
        r = .0125 * rng.uniform(.75, 1.2)
        w = np.cos(np.pi * (t * (n - 1)) + (np.pi if j % 2 else 0)) * (.018 + r) * .9
        P = np.stack([-W / 2 + t * W, w, z + .008 * NZ(np.stack([t * 6, 0 * t + j * 3, 0 * t], -1), 1.0, 2)], 1)
        st.tube(g, LB, P, r * np.linspace(1.12, .72, len(t))[:: rng.choice([-1, 1])], 7, H.withy(rng, .45, .95), cap=True, uoff=rng.random(), tmat=EG, wob=.05)
    for _ in range(26):                                                        # tufts of wool caught in it
        p = np.array([rng.uniform(-W / 2, W / 2), rng.choice([-1, 1]) * .035, rng.uniform(.2, .75)]); k = 14
        q = p + rng.normal(0, .010, (k, 3)); H.bars(g, "HB_Fleece", q, q + rng.normal(0, .022, (k, 3)) - [0, 0, .012], .0018, 3, col=.9, segs=3, sag=np.full(k, .008))
    grass(g, [(xx, 0) for xx in x], rng, 20, .13)
    return g


def pengate(rng):
    """Bar gate for the pen: five rails tenoned in two stiles, a brace, withy hoops for hinges. Along X."""
    g = Geo(); W = 1.55
    for s in (-1, 1):
        B.log(g, (s * W / 2, 0, -.02 if s > 0 else .02), (s * W / 2, 0, 1.18), .085, .07, rng, HW, checks=2, col=tint(rng, .6, .9), up=(0, 1, 0))
        post(g, s * (W / 2 + .14), .02, -.3, 1.36, .125, rng, LB, checks=3, col=(.55, .85)); packing(g, (s * (W / 2 + .16), .02), rng, 5, .19)
    for i, z in enumerate((.18, .40, .62, .85, 1.08)):
        B.plank(g, (-W / 2 - .05, .0, z), (W / 2 + .05, 0, z + rng.normal(0, .008)), .085, .026, (0, 1, 0), rng, HW, tint(rng, .6, .95), splits=1, wane=.008, ds=.06, endmat=EG)
        for s in (-1, 1):
            B.trenail(g, (s * W / 2, -.037, z), (0, -1, 0), rng, .011, .012, mat=HW)
    B.plank(g, (-W / 2 + .06, -.028, .20), (W / 2 - .06, -.028, 1.05), .075, .022, (0, -1, 0), rng, HW, tint(rng, .6, .9), splits=1, wane=.006, ds=.06, endmat=EG)
    for z in (.30, .98):
        for o in (0, .014):
            a = np.linspace(0, 6.2832, 36); q = np.stack([-W / 2 - .075 + np.cos(a) * .165, .01 + np.sin(a) * .088, z + o + .006 * np.sin(a * 2)], 1); st.tube(g, LB, q, .0075, 6, H.withy(rng, .5, .8), cap=False)
    a = np.linspace(0, 6.2832, 30); H.laid(g, np.stack([W / 2 + .072 + np.cos(a) * .135, .01 + np.sin(a) * .070, 1.135 + .035 * np.cos(a) + .01 * np.sin(a * 3)], 1), .014, HEMP, rng, (.62, .54, .43), sides=9, per=.4)
    grass(g, [(-W / 2 - .14, 0), (W / 2 + .14, 0)], rng, 40, .24)
    return g


def walkway(rng):
    """Split planks on sleepers over soft ground, 4 m along X."""
    g = Geo(); L = 4.2
    T.mud(g, rng, (0, 0), 1.25, h=.02, seed=int(rng.integers(90)), stretch=(1.75, .85), col=.8)
    for x in np.linspace(-L / 2 + .25, L / 2 - .25, 5):
        B.log(g, (x, -.56, .045), (x + rng.normal(0, .04), .56, .045), .12, .11, rng, LB, checks=2, col=tint(rng, .4, .65))
    y = -.42
    for i in range(4):
        w = rng.uniform(.19, .235); x0 = -L / 2 + rng.uniform(0, .38); x1 = L / 2 - rng.uniform(0, .38); br = rng.uniform(-.5, .5)
        for a, b in ((x0, br - .008), (br + .008, x1)):
            B.plank(g, (a, y + w / 2 + rng.normal(0, .008), .125 + rng.normal(0, .004)), (b, y + w / 2 + rng.normal(0, .012), .125 + rng.normal(0, .004)), w - .022, .045, Z3 + np.array([0, rng.normal(0, .07), 0]), rng, HW, tint(rng, .42, .95), splits=2, wane=.012, ds=.07, endmat=EG, cup=rng.choice([-1, 1]) * .004)
        y += w + .004
    g.paint(lambda P, N_: 1 - (np.clip(.25 + .7 * NZ(P * 2.4, 1.0, 3), 0, .75) * smooth(P[:, 2], .02, .10))[:, None] * np.array([.35, .42, .52]), (HW,))
    grass(g, [(x, s * .60) for x in np.linspace(-1.9, 1.9, 9) for s in (-1, 1)], rng, 26, .22)
    return g


def steppingstones(rng):
    g = Geo()
    T.mud(g, rng, (0, 0), 1.2, h=.015, seed=int(rng.integers(90)), stretch=(1.9, .75), col=.75)
    x = -2.0; i = 0
    while x < 2.1:
        w = rng.uniform(.42, .60)
        R.slab(g, (x, (.13 if i % 2 else -.13) + rng.normal(0, .04)), w, w * rng.uniform(.75, .95), .16, rng, z=.075 + rng.normal(0, .008), yaw=rng.random() * 3, tilt=.03)
        x += rng.uniform(.56, .66); i += 1
    for _ in range(14):
        X.loose(g, (rng.uniform(-2, 2), rng.choice([-1, 1]) * rng.uniform(.45, .7)), rng.uniform(.06, .15), rng)
    grass(g, [(rng.uniform(-2.1, 2.1), rng.choice([-1, 1]) * rng.uniform(.4, .75)) for _ in range(24)], rng, 24, .2)
    return g


def dungheap(rng):
    """Byre dung and old bedding thrown in a heap, steaming earth round it, the fork left in."""
    g = Geo()
    T.mud(g, rng, (0, 0), 1.75, h=.03, seed=int(rng.integers(90)), mat="MudStraw", col=np.array([.90, .74, .58]))
    n = 150
    x, y = np.meshgrid(np.linspace(-1.3, 1.3, n), np.linspace(-1.1, 1.1, n), indexing="ij")
    r = np.hypot(x / 1.15, y / .92); r = r * (1 + .10 * H.nz(x * 1.5, y * 1.5, 3, 2))
    z = .78 * np.clip(1 - r ** 1.6, 0, 1) ** .85 * (1 + .12 * H.nz(x * 2, y * 2, 8, 2)) + (.045 * H.nz(x * 6, y * 6, 0, 3) + .028 * np.abs(H.nz(x * 16, y * 16, 5, 2))) * smooth(r, 1.05, .8) - .08 * smooth(r, .95, 1.1) + .01
    P = np.stack([x, y, z], -1)
    c = (.72 + .35 * H.nz(x * 5, y * 5, 2, 3))[..., None] * np.array([1.0, .88, .70])
    st.sheet(g, "MudStraw", P, np.stack([x, y + z * .7], -1) / st.tile("MudStraw"), np.clip(c, .15, 1), out=(0, 0, 1))
    from scipy.interpolate import RegularGridInterpolator
    f = RegularGridInterpolator((x[:, 0], y[0]), z)
    m = 5200; a = rng.random(m) * 6.283; q = np.sqrt(rng.random(m)); p = np.stack([np.cos(a) * q * 1.12, np.sin(a) * q * .92], 1); pz = f(p)
    T.blades(g, rng, np.column_stack([p, pz + .004]), rng.random(m) * 6.283, rng.uniform(.05, .22, m), rng.uniform(.0018, .0038, m), rng.uniform(1.0, 1.75, m), rng.uniform(-.2, .8, m), rng.choice(T.DEAD, m), 3, tint=.62, ao=.9, paint=.85)
    for i in range(46):
        a, q = rng.random() * 6.283, .95 * np.sqrt(rng.random()); u = np.array([np.cos(a) * q * 1.05, np.sin(a) * q * .85])
        lump(g, np.array([*u, float(f(u)) + .012]), rng.uniform(.035, .085), rng, "MudStraw", rng.uniform(.45, .8))
    k = hayfork(rng, 1.7); g.join(k.moved(tilt(np.pi + .35, .15), (.10, -.55, 2.02)))
    grass(g, [(np.cos(t) * 1.45, np.sin(t) * 1.25) for t in np.linspace(0, 6.1, 18)], rng, 26, .25)
    return g


def mud(rng):
    """A trodden, puddled patch to lay in a yard or a gateway"""
    g = Geo()
    n = 200; Rr = 2.0
    x, y = np.meshgrid(np.linspace(-1.2, 1.2, n) * Rr, np.linspace(-1.2, 1.2, n) * Rr * .8, indexing="ij")
    r = np.hypot(x / Rr, y / Rr / .8) + .16 * H.nz(x * .9, y * .9, 4, 3)
    z = .035 * (1 - smooth(r, .5, 1.0)) - .06 * smooth(r, .85, 1.1) + .020 * H.nz(x * 1.6, y * 1.6, 1, 3) * smooth(r, 1.0, .7) + .006 * H.nz(x * 9, y * 9, 0, 3)
    for i in range(95):                                                        # feet and hooves
        a, q = rng.random() * 6.283, .85 * np.sqrt(rng.random()); c = np.array([np.cos(a) * q * Rr, np.sin(a) * q * Rr * .8]); th = rng.normal(.4, .7) + np.pi * (rng.random() < .5); hoof = rng.random() < .6
        u, v = (x - c[0]) * np.cos(th) + (y - c[1]) * np.sin(th), -(x - c[0]) * np.sin(th) + (y - c[1]) * np.cos(th)
        d = np.minimum(np.hypot(u / .045, (v - .024) / .020), np.hypot(u / .045, (v + .024) / .020)) if hoof else np.minimum(np.hypot((u - .05) / .085, v / .046), np.hypot((u + .10) / .040, v / .033))
        z = z - (.030 if hoof else .022) * smooth(d, 1.15, .8) + .010 * np.exp(-((d - 1.4) / .25) ** 2)
    low = smooth(z, .024, .008) * smooth(r, .85, .6)
    P = np.stack([x, y, z], -1)
    st.sheet(g, "ST_Trodden", P, P[..., :2] / st.tile("ST_Trodden"), ((.80 - .42 * low + .08 * H.nz(x * 3, y * 3, 6, 3)))[..., None] * np.array([1, .95, .88]), out=(0, 0, 1))
    g.p["ST_Trodden"][-1] = (lambda e: tuple(e[:4]) + (e[4][(np.asarray(e[0])[e[4]][:, :, 2].max(1) > -.03)],) + tuple(e[5:]))(g.p["ST_Trodden"][-1])
    # water stands where it is lowest: a flat sheet just under the ridges, cut to where the mud is below it
    w = .010; f = np.where((z < w + .003) & (r < .72), 1, 0)
    t = st.grid_tris(n, n); keep = f.ravel()[t].sum(1) >= 1
    Q = np.stack([x, y, 0 * x + w], -1).reshape(-1, 3); tt = t[keep]; ix = np.unique(tt); mp = np.zeros(len(Q), int); mp[ix] = np.arange(len(ix)); tt = mp[tt]; Q = Q[ix]
    if len(tt) and np.cross(Q[tt[0, 1]] - Q[tt[0, 0]], Q[tt[0, 2]] - Q[tt[0, 0]])[2] < 0:
        tt = tt[:, ::-1]
    if len(tt):
        g.add("ST_Water", Q, tt, Q[:, :2], .9, np.repeat([Z3], len(Q), 0))
    straw(g, rng, (0, 0, .015), 1.5, 260, h=.012)
    m = 2600; a = rng.random(m) * 6.283; q = rng.uniform(.72, 1.12, m); p = np.stack([np.cos(a) * q * Rr, np.sin(a) * q * Rr * .8, np.full(m, -.012)], 1)
    T.blades(g, rng, p, rng.random(m) * 6.283, rng.gamma(6, .015, m), rng.uniform(.003, .0055, m), rng.uniform(.1, 1, m), rng.uniform(.4, 1.5, m), np.where(rng.random(m) < .25, rng.choice(T.DEAD, m), rng.choice(T.GREEN, m)), tint=.65)
    for _ in range(18):
        X.loose(g, (rng.uniform(-1.5, 1.5), rng.uniform(-1.2, 1.2)), rng.uniform(.04, .11), rng)
    return g


def shellgeo(rng, kind):
    """limpet: a ribbed cone; mussel: a cupped blue drop"""
    k = Geo()
    if kind == "limpet":
        t, a = np.meshgrid(np.linspace(.02, 1, 7), np.linspace(0, 6.2832, 17), indexing="ij"); r = rng.uniform(.016, .026)
        rr = r * t * (1 + .05 * np.cos(a * 8)) ; P = np.stack([np.cos(a) * rr * 1.18, np.sin(a) * rr, r * .75 * (1 - t ** 1.3)], -1); P[:, -1] = P[:, 0]
        c = np.array([.92, .84, .70]) * rng.uniform(.55, 1.0) * (1 - .2 * np.cos(a * 8)[..., None] * .5)
        st.sheet(k, "HB_Shell", P, np.stack([a / 6.28, t * r / .06], -1), np.clip(c, 0, 1), out=(0, 0, 1))
    else:
        L = rng.uniform(.045, .070); u, v = np.meshgrid(np.linspace(0, 1, 9), np.linspace(-1, 1, 9), indexing="ij"); wd = .27 * L * np.sin(np.pi * np.clip(u * .93 + .04, 0, 1)) ** .6 * (.6 + .5 * u)
        P = np.stack([(u - .5) * L, v * wd, .20 * L * np.sqrt(np.clip(1 - v ** 2, 0, 1)) * np.sin(np.pi * np.clip(u * .9 + .06, 0, 1)) ** .7], -1)
        st.sheet(k, "HB_Shell", P, np.stack([v * wd / .06, u * L / .06], -1), np.array([.20, .22, .33]) * rng.uniform(.7, 1.5), out=(0, 0, 1))
    return k


def midden(rng):
    """Kitchen heap: limpets, mussels, fishbone, ash and black earth, a broken crock."""
    g = Geo(); n = 120
    x, y = np.meshgrid(np.linspace(-1.1, 1.1, n), np.linspace(-.9, .9, n), indexing="ij")
    r = np.hypot(x / .95, y / .75) * (1 + .12 * H.nz(x * 1.7, y * 1.7, 3, 2))
    z = .30 * np.clip(1 - r ** 1.7, 0, 1) + (.030 * H.nz(x * 5, y * 5, 0, 3) + .010 * H.nz(x * 18, y * 18, 0, 2)) * smooth(r, 1.1, .8) + .012 - .07 * smooth(r, .95, 1.12)
    P = np.stack([x, y, z], -1)
    ash = smooth(H.nz(x * 1.6, y * 1.6, 12, 3), .0, .9)[..., None]
    st.sheet(g, "ShingleShell", P, P[..., :2] / st.tile("ShingleShell"), np.array([.50, .45, .40]) * (1 - ash) + np.array([.82, .80, .78]) * ash, out=(0, 0, 1))
    from scipy.interpolate import RegularGridInterpolator
    f = RegularGridInterpolator((x[:, 0], y[0]), z)
    kinds = [shellgeo(rng, "limpet") for _ in range(8)] + [shellgeo(rng, "mussel") for _ in range(8)]
    for i in range(1500):
        a, q = rng.random() * 6.283, min(1.12, abs(rng.normal(0, .5))); u = np.array([np.cos(a) * q * .95, np.sin(a) * q * .75]); u = np.clip(u, [-1.05, -.85], [1.05, .85])
        M = rotz(rng.random() * 6.28) @ tilt(rng.normal(0, .5) + np.pi * (rng.random() < .35), rng.normal(0, .5))
        g.join(kinds[int(rng.integers(16)) if rng.random() < .7 else int(rng.integers(8))].moved(M * rng.uniform(.85, 1.2), (*u, float(f(u)) + .010)))
    for i in range(26):                                                        # backbones and loose bones
        a, q = rng.random() * 6.283, .75 * np.sqrt(rng.random()); u = np.array([np.cos(a) * q * .9, np.sin(a) * q * .7]); c = np.array([*u, float(f(u)) + .012]); d = rotz(rng.random() * 6.28) @ np.array([1.0, 0, 0]); w = np.cross(d, Z3)
        L = rng.uniform(.10, .24); m = 12; t = np.linspace(-.5, .5, m)[:, None]; C = c + d * t * L + Z3 * (.012 * np.sin(t * 5)); 
        if i < 12:
            st.tube(g, BONE, C, .0022, 5, .9); A = np.repeat(C, 2, 0); s = np.tile([1, -1], m)[:, None]; H.bars(g, BONE, A, A + (w * s * .75 + d * .55) * (.034 * (1 - np.abs(np.repeat(t, 2, 0)) * .9)) + [0, 0, .004], .0007, 3, col=.95)
        else:
            st.tube(g, BONE, C[:8], np.interp(np.arange(8), [0, 1, 4, 6, 7], [.0085, .007, .0045, .007, .009]) * rng.uniform(.7, 1.2), 8, rng.uniform(.7, 1), tmat=BONE)
    m = 700; a = rng.random(m) * 6.283; q = rng.uniform(.9, 1.2, m); T.blades(g, rng, np.stack([np.cos(a) * q * .95, np.sin(a) * q * .75, np.full(m, -.01)], 1), rng.random(m) * 6.283, rng.gamma(7, .02, m), rng.uniform(.003, .0055, m), rng.uniform(.1, .9, m), rng.uniform(.4, 1.4, m), np.where(rng.random(m) < .2, rng.choice(T.DEAD, m), rng.choice(T.GREEN, m)), tint=.8)
    return g


REG = {"dress_" + k: (v, "dress") for k, v in dict(codrack_a=codrack, herringrack_a=herringrack, peatstack_a=peatstack, firewood_a=firewood, barrels_a=barrels, creels_a=creels, ropes_a=ropes, netheap_a=netheap, whalebone_a=whalebone,
       quern_a=quern, cooking_a=cooking, tools_a=tools, hayrack_a=hayrack, woolline_a=woolline, hurdle_a=hurdle, pengate_a=pengate, walkway_a=walkway, steppingstones_a=steppingstones, dungheap_a=dungheap, mud_a=mud, midden_a=midden).items()}

"""Dressing for yards and shore (Data/Photoreal/Village/dress_*): new small and middling pieces, origin on the ground at the middle."""
import numpy as np

import boats as O
import bind as BD
import round3 as R3
import hb as H
import nets as N
import pieces_boats as PB
import pieces_harbour as PH
from hb import At, B, DW, EG, Geo, HEMP, HW, IRON, LB, NZ, R, SP, T, TP, TROPE, X, Z3, frame, lash, norm, rotz, smooth, st, tint
import furs
import grounds as GR
import scankit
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
    P, Q = BD.rail(g, (-L / 2 - .30, 0, z + .24), (L / 2 + .30, 0, z + .24), (0, 0, -1), .041, reach=.45); ridge = (P, Q); side = []
    for s in (-1, 1):                                                  # side rails lashed across the legs
        p, q = BD.rail(g, (-L / 2 - .22, s * .50, 1.02), (L / 2 + .22, s * .50, 1.04), (0, -s, 0), .034, reach=.3); side.append((p, q))
    B.log(g, *ridge, .085, .08, rng, DW, checks=2, col=tint(rng, .65, .95), taper=.06, bow=0)
    for s, (p, q) in zip((-1, 1), side):
        B.log(g, p, q, .07, .066, rng, DW, checks=2, col=tint(rng, .65, .95), taper=.06, bow=0); at = lambda x: p + (q - p) * (x - p[0]) / (q[0] - p[0])  # noqa: E731
        for x in (-L / 2, 0, L / 2):
            lash(g, at(x), (1, 0, 0), norm(np.array([0, -s * .75, 1.78])), .035, rng, turns=4, d=.010, r2=.042)
        fishes(g, rng, at(-L / 2 + .08), at(L / 2 - .08), .034, step=(.10, .17), s=(.80, 1.05))
    p, q = ridge; at = lambda x: p + (q - p) * (x - p[0]) / (q[0] - p[0])  # noqa: E731
    fishes(g, rng, at(-L / 2 + .06), at(L / 2 - .06), .041, step=(.10, .16), s=(.85, 1.08), dens=.92)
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
    tops = {}
    for zz in (H0, H0 - .52):
        for y in (-W / 2, W / 2):
            _, _, at_ = H.lay(g, (-L / 2 - .14, y * 1.2, zz), (L / 2 + .14, y * 1.2, zz + .01), .055, .052, rng, LB, (0, -np.sign(y), 0), checks=2, col=tint(rng, .55, .85))
            for x in (-L / 2, L / 2):
                lash(g, at_(x, 0), (1, 0, 0), Z3, .027, rng, turns=4, d=.009, r2=.034)
            tops[(zz, y > 0)] = at_
        x = -L / 2 + .12
        while x < L / 2 - .08:
            u, w = tops[(zz, False)](x, 0) + [0, 0, .033], tops[(zz, True)](x, 0) + [rng.normal(0, .02), 0, .033]; e = norm(w - u) * .07; a, b = u - e, w + e
            B.log(g, a, b, .014, .013, rng, LB, checks=0, col=tint(rng, .6, .9), bow=0)
            fishes(g, rng, a + (b - a) * .16, b - (b - a) * .16, .007, step=(.036, .052), kind="HB_DryHerring", s=(.92, 1.12), pair=False, dens=.97)
            x += rng.uniform(.10, .15)
    grass(g, [(x, y) for x in (-L / 2, L / 2) for y in (-W / 2, W / 2)], rng, 20, .14)
    return g


def peat(rng, l=.30, w=.125, h=.085):
    """A cut peat, dried: a brick gone bent, twisted and hollow, corners knocked off, splits along its layers. Box of six sheets."""
    n = (17, 9, 7); out = []
    sz = np.array([l, w, h]) / 2 * rng.uniform(.80, 1.14, 3); sd = rng.random() * 60; bend = rng.normal(0, .014); tw = rng.normal(0, .16); tp = rng.normal(0, .08, 2); cut = rng.normal(size=3) * [1, .7, .5]; cut = norm(cut); lim = rng.uniform(.80, 1.15)
    for ax in range(3):
        i, j = [k for k in range(3) if k != ax]
        for s in (-1, 1):
            a, b = np.meshgrid(np.linspace(-1, 1, n[i]), np.linspace(-1, 1, n[j]), indexing="ij")
            q = np.zeros(a.shape + (3,)); q[..., i], q[..., j], q[..., ax] = a, b, s
            e = np.sort(np.abs(q), -1)[..., 1]                                      # how near an edge
            k = q @ cut / 1.3; q = q - cut * np.maximum(0, k - lim)[..., None] * 1.3                          # a corner lost
            p = q * sz * (1 - .13 * smooth(e, .70, 1.0))[..., None]; p[..., 1] *= 1 + tp[0] * q[..., 0]; p[..., 2] *= 1 + tp[1] * q[..., 0]
            lay_ = .0035 * np.abs(np.sin(p[..., 2] * 260 + 4 * NZ(p * 14 + sd, 1.0, 1))) * (np.abs(q[..., 2]) < .97)
            p = p + norm(q) * ((.0085 * NZ(p * 16 + sd, 1.0, 3) + .0045 * NZ(p * 60 + sd, 1.0, 2) - lay_ - .010 * smooth(e, .75, 1) * np.clip(NZ(p * 26 + sd + 9, 1.0, 2) + .35, 0, 1)))[..., None]
            p[..., 1] *= 1 - .09 * (1 - q[..., 0] ** 2); p[..., 2] += bend * (1 - q[..., 0] ** 2)
            t = tw * q[..., 0]; p = np.stack([p[..., 0], p[..., 1] * np.cos(t) - p[..., 2] * np.sin(t), p[..., 1] * np.sin(t) + p[..., 2] * np.cos(t)], -1)
            nn = np.zeros(3); nn[ax] = s
            out.append((p, q[..., (i, j)] * sz[[i, j]], nn))
    return out


def peatstack(rng):
    """Dried peats: the outside built like a wall, each course leaning the other way, loose ones heaped on top; a creel of them beside."""
    g = Geo()
    temp = [peat(rng) for _ in range(30)]; fib = []; PF = "HB_PeatFace"

    def lay(c, M, v, k=1.0):
        c = np.asarray(c, float); o = rng.random(2); M = np.asarray(M) @ rotz(rng.normal(0, .07)); hue = np.array([1.0, rng.uniform(.88, 1.0), rng.uniform(.72, .95)])
        for p, uv, nn in temp[int(rng.integers(30))]:
            st.sheet(g, PF, p * k @ M.T + c, uv / st.tile(PF) + o, np.clip(v * .62, .3, 1.1) * hue, out=M @ nn)
        if rng.random() < .35:
            fib.append(c + M @ (np.array([.14 * rng.choice([-1, 1]), 0, .02]) * k))
    L, D, H0 = 2.5, 1.25, 1.16
    # peats stand on edge against the heap, long faces out, course over course; the slant drifts along the wall and now and then turns over, as in a hand-built stack
    prof = lambda f: (1 - .10 * f - .34 * f ** 4)  # noqa: E731
    plan = lambda t, l, d: np.array([np.sign(np.cos(t)) * abs(np.cos(t)) ** .72 * l / 2, np.sign(np.sin(t)) * abs(np.sin(t)) ** .72 * d / 2])  # noqa: E731
    z, kk, s0 = .085, 0, rng.random() * 40
    while z < H0:
        f = z / H0; l, d = L * prof(f), D * prof(f) * (1 - .14 * f); tt_ = np.linspace(0, 2 * np.pi, 1400); C = np.array([plan(t, l, d) for t in tt_]); arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]; u = rng.uniform(0, .05)
        while u < arc[-1] - .03:
            j = min(int(np.searchsorted(arc, u)), 1398); T_ = norm(np.append(C[min(j + 1, 1399)] - C[max(j - 1, 0)], 0)); O_ = np.cross(T_, Z3)
            ph = np.pi / 2 - (.62 + .22 * float(NZ(np.array([[C[j, 0] * .9, C[j, 1] * .9, z * .8 + s0]]), 1.0, 2)[0])) * (1 if (kk % 5) < 3 else -1) + rng.normal(0, .09)
            ax = norm(T_ * np.cos(ph) + Z3 * np.sin(ph) - O_ * (.12 + .5 * f ** 3 + rng.normal(0, .05))); yy = norm(O_ - ax * (O_ @ ax)); M = np.stack([ax, yy, np.cross(ax, yy)], 1)
            lay(np.append(C[j] - O_[:2] * (.085 + rng.normal(0, .014)), z + rng.normal(0, .016)), M, rng.uniform(.52, .95) * (1 - .15 * (1 - f)))
            u += rng.uniform(.084, .106) / abs(np.sin(ph))
        z += .150; kk += 1
    for zz, q_ in ((.36, .72), (.74, .64), (.98, .46)):                                                                                              # no light through the heap
        B.beam(g, (-L * q_ * .5, 0, zz * .82), (L * q_ * .5, 0, zz * .82), D * q_ * .92, .42, rng, mat="Peat", col=(.08, .07, .06), checks=0)
    for i in range(230):                                                         # the top thrown on loose and rounded over
        a, r = rng.random() * 6.283, np.sqrt(rng.random()); x, y = np.cos(a) * r * L * .315, np.sin(a) * r * D * .23
        lay([x, y, H0 - .10 + .25 * (1 - r ** 2) + rng.uniform(-.05, .02)], rotz(rng.random() * 6.3) @ tilt(rng.normal(0, .34), rng.normal(0, .28)), rng.uniform(.60, 1.1))
    for i in range(20):
        a = rng.random() * 6.28; lay([np.cos(a) * (L * .5 + rng.uniform(.05, .22)), np.sin(a) * (D * .5 + rng.uniform(.06, .20)), .042], rotz(rng.random() * 6.3) @ tilt(rng.normal(0, .06), rng.normal(0, .06)), rng.uniform(.75, 1.2), rng.uniform(.6, 1.0))
    H.basket(g, At((1.62, .30, 0), (0, 1, 0)), rng, lambda z: .18 + .06 * z, .32, n=22, r=.005, pitch=.010, stake=.0065)
    for i in range(20):
        a = rng.random() * 6.28; r = .13 * np.sqrt(rng.random())
        lay([1.62 + np.cos(a) * r, .30 + np.sin(a) * r, .10 + .014 * i], rotz(rng.random() * 6) @ tilt(rng.normal(0, .4), rng.normal(0, .5)), rng.uniform(.8, 1.25), .85)
    F = np.array(fib); i = np.repeat(np.arange(len(F)), 8)
    T.blades(g, rng, F[i] + rng.normal(0, .02, (len(i), 3)), rng.random(len(i)) * 6.28, rng.uniform(.03, .08, len(i)), rng.uniform(.0014, .0026, len(i)), rng.uniform(.3, 1.7, len(i)), rng.uniform(.2, 1.4, len(i)), rng.choice(T.DEAD, len(i)), 3, paint=.75)
    grass(g, [(-1.25, .5), (1.25, .5), (0, .66), (-.6, .64), (.6, .64), (1.62, .3), (-.9, -.62), (.3, -.64), (1.0, -.6)], rng, 34, .22)
    return g


def firewood(rng):
    """Split billets, two rows deep, on four bearer poles between leaning stakes; bark and stones on top against the rain. The billets were let fall and settle: settle.py."""
    g = Geo(); L, D, H0 = 2.1, .64, 1.12
    for y in (-.24, -.08, .08, .24):
        B.log(g, (-L / 2 - .10, y, .05), (L / 2 + .10, y, .05), .092, .090, rng, LB, checks=1, col=tint(rng, .45, .65), bow=0, wob=.02)
    V_ = PH.settled(g, rng, "stack")
    for sg in (-1, 1):
        for y in (-.20, .20):
            B.log(g, (sg * (L / 2 + .036), y, -.12), (sg * (L / 2 + .040), y + rng.normal(0, .01), H0 + rng.uniform(.10, .28)), .070, .066, rng, LB, checks=1, col=tint(rng, .5, .8), taper=.10, bow=0)
        N.withyband(g, [(sg * (L / 2 + .036 + .045 * np.cos(a)), .245 * np.sin(a), .86 + .01 * np.sin(3 * a)) for a in np.linspace(0, 6.6, 26)], .006, rng, (.5, .75))          # the pair of stakes held together
    G = .03; ix, iy = np.round((V_[:, 0] + 1.3) / G).astype(int), np.round((V_[:, 1] + .5) / G).astype(int); Z = np.full((88, 34), .0); np.maximum.at(Z, (np.clip(ix, 0, 87), np.clip(iy, 0, 33)), V_[:, 2])
    from scipy.ndimage import gaussian_filter, map_coordinates, maximum_filter
    Zm = np.maximum(gaussian_filter(maximum_filter(Z, 5), 1.0), Z); zat = lambda x, y: map_coordinates(Zm, [np.atleast_1d((np.asarray(x) + 1.3) / G).ravel(), np.atleast_1d((np.asarray(y) + .5) / G).ravel()], order=1, mode="nearest").reshape(np.shape(x))  # noqa: E731
    tops = []
    for i in range(6):                                                       # birch bark laid over the top like shingles, bent over the edge, a stone or two on it
        x0 = -L / 2 + .01 + i * .345; nu, nv = 22, 34; w_, l_ = rng.uniform(.40, .50), rng.uniform(.70, .82); u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(-1, 1, nv), indexing="ij"); yaw = rng.normal(0, .05); y0 = rng.normal(0, .02)
        x, y = x0 + u * w_ + v * yaw * .3 + .012 * NZ(np.stack([v * 5, u * 0 + i, 0 * u], -1), 1.0, 2) * (u - .5) * 2, y0 + v * l_ / 2 + .02 * NZ(np.stack([u * 5, v * 0 + i * 3, 0 * u], -1), 1.0, 2) * np.abs(v)
        x = np.clip(x, -5, 5); x = -.985 + (x + 1.03) * 1.955 / 2.25                                              # between the stakes
        zt = zat(np.clip(x, -1.04, 1.04), np.clip(y, -.30, .30)); xm = x - x.mean(); A = np.stack([xm * 0 + 1, xm, y, y ** 2], -1).reshape(-1, 4)       # bark is stiff: it takes the run of the top, not every billet
        c = np.linalg.lstsq(A, zt.ravel(), rcond=None)[0]; c[3] = min(c[3], -.18) - rng.uniform(0, .12); z = (A @ c).reshape(x.shape)
        z += .020 * (1 - u) + .045 * rng.uniform(.4, 1.2) * smooth(u, .72, 1) ** 2 * (.55 + .8 * NZ(np.stack([v * 1.6, 0 * u + i * 7, 0 * u], -1), 1.0, 1)) + .010 * NZ(np.stack([u * 1.7, v * 2.2, 0 * u + i * 5], -1), 1.0, 2) + .0025 * NZ(np.stack([u * 5, v * 14, 0 * u + i], -1), 1.0, 2)
        P = np.stack([x, y, z + .10], -1)
        dz = H.rest(g, lambda k_: H.shell(k_, "BirchBark", P, .004, np.stack([x, y], -1) / st.tile("BirchBark") + rng.random(2), rng.uniform(.62, .95) * (1 - .3 * smooth(np.abs(v), .8, 1))[..., None] * np.ones(3), col2=np.array([.62, .42, .28])), bite=.016, most=.30, low=9)  # noqa: B023
        tops.append(P.reshape(-1, 3) + [0, 0, dz])
    tp = np.concatenate(tops)
    for x, y in ((-.72, .05), (-.22, -.09), (.30, .10), (.80, -.02)):
        d = np.hypot(tp[:, 0] - x, tp[:, 1] - y) < .05; w_ = rng.uniform(.15, .22); H.rest(g, lambda k_: X.loose(k_, (x, y), w_, rng, z=np.quantile(tp[d, 2], .5) + .02, sink=.0), bite=.010, low=.03)  # noqa: B023
    PH.TP_split(g, rng, (1.62, .35), 9, yaw=.9)
    for i in range(70):
        a, r = rng.random() * 6.28, 1.0 * np.sqrt(rng.random())
        c = np.array([.9 + np.cos(a) * r, .62 + np.sin(a) * r * .5, .008]); q = rotz(rng.random() * 6) @ np.array([1.0, 0, 0]) * rng.uniform(.012, .045)
        st.tube(g, "FreshSplitWood", [c - q, c + q], rng.uniform(.002, .005), 4, np.array([1, .95, .88]) * rng.uniform(.4, .95), cap=True, tmat="FreshSplitWood", flat=.4)
    grass(g, [(-1.0, .42), (-.3, .42), (.5, .42), (-1.0, -.42), (1.0, -.42), (0, -.42)], rng, 26, .22)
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
    q = H.spline([(-.66, -.02, .43), (-.685, -.10, .40), (-.63, -.25, .22), (-.52, -.32, .06), (-.42, -.34, .014), (-.31, -.31, .05), (-.22, -.22, .22), (-.215, -.10, .40), (-.24, -.02, .43)], .02)                    # the breast band, plaited, fallen slack
    c_ = np.array([-.45, .05, .25]); o_ = q - c_; N.plait(g, q, norm(o_ + [0, 0, .001]), .050, rng, 5, .0125)
    H.basket(g, At((.12, .22, 0), y), rng, lambda z: .20 + .05 * np.sin(z * 2.2), .27, n=26, r=.0046, pitch=.0092, stake=.006, col=(.35, .8))
    k = Geo(); H.basket(k, At((0, 0, 0), y), rng, lambda z: .15 + .07 * z, .40, n=24, r=.0046, pitch=.0092, stake=.006, col=(.5, 1.0))
    g.join(k.moved(rotz(-.5) @ tilt(0, -.17) @ np.array([[0, 0, 1.0], [0, 1, 0], [-1, 0, 0]]), (.18, -.48, .165)))
    H.place(g, H.scan("wicker_basket_01"), (.70, .12, 0), rotz(.4), 1.0, (.62, .78, .95))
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
    N.heap(g, (0, 0, 0), .60, .30, rng, bar=.052, r=.0012, kind="bark", floats=12, stones=10, layers=7)
    N.heap(g, (.68, -.42, 0), .32, .15, rng, bar=.040, r=.0010, kind="pale", floats=6, stones=5)
    grass(g, [(0, 0), (.62, -.38)], rng, 46, .46)
    return g


def rib(rng, L=2.2, bend=1.65, w=.105):
    """One whale rib: flat blade, knuckled head, the photographed face of a real one wrapped round it."""
    k = Geo(); n = 220; m = 40
    t = np.linspace(0, 1, n); a = bend * (t + .10 * np.sin(np.pi * t) * (1 - t)); r = L / bend
    C = np.stack([np.sin(a) * r, (1 - np.cos(a)) * r, .035 * np.sin(a * 2.2) + .012 * np.sin(a * 5)], 1)
    T_ = norm(np.gradient(C, axis=0)); tw = np.interp(t, [0, .25, 1], [.5, .1, -.35]); up = np.stack([0 * t, np.sin(tw), np.cos(tw)], 1); Bn = norm(up - T_ * (up * T_).sum(1, keepdims=True)); S = np.cross(Bn, T_)
    ww = w * np.interp(t, [0, .02, .055, .09, .15, .22, .45, .75, .93, .985, 1], [.30, .62, .78, .60, .70, .92, .96, 1.06, .92, .72, .40]); tt = w * np.interp(t, [0, .02, .055, .10, .2, .5, .9, .985, 1], [.34, .62, .72, .52, .46, .36, .24, .18, .10])
    th = np.linspace(-np.pi / 2, 1.5 * np.pi, m + 1); c, s_ = np.cos(th), np.sin(th); q = np.stack([t[:, None] * L * 5 + 0 * th, np.cos(th)[None] * 1.4 + 0 * t[:, None], np.sin(th)[None] * 1.4 + 0 * t[:, None] + rng.random() * 40], -1)
    f = 1 + .055 * NZ(q, 1.0, 3) + .02 * NZ(q * 4, 1.0, 2) + .030 * NZ(q * [.55, .8, .8] + 20, 1.0, 2) - .16 * np.clip(NZ(q * [1.6, 1, 1] + 70, 1.0, 3) - .25, 0, 1) * np.abs(c) ** 3
    P = C[:, None] + S[:, None] * (np.sign(c) * np.abs(c) ** .9 * ww[:, None] / 2 * f)[..., None] + Bn[:, None] * (np.sign(s_) * np.abs(s_) ** .85 * tt[:, None] / 2 * f * (1 - .14 * c))[..., None]; P[:, -1] = P[:, 0]
    cc = (1 - .30 * smooth(t, .05, .0) - .25 * smooth(t, .95, 1.0))[:, None, None] * (1 + .10 * NZ(q * 1.5, 1.0, 2))[..., None] * np.array([.80, .755, .66]) * (1 - .34 * smooth(NZ(q * [.7, 1, 1] + 90, 1.0, 3), .05, .55)[..., None] * np.array([.7, .95, 1.25])); per = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2), 1)], 1); per = per - per[:, m // 2: m // 2 + 1]; cc = cc * (1 - .5 * np.clip(NZ(q * [2.2, 1, 1] + 50, 1.0, 3) - .15, 0, 1))[..., None]
    st.sheet(k, "HB_BoneGrain", P, np.stack([per / .5 + rng.random(), np.broadcast_to((t * L / .5)[:, None] + rng.random() * 5, (n, m + 1))], -1), np.clip(cc, 0, 1), out=P - C[:, None])
    for e, sg in ((0, -1), (-1, 1)):                                            # spongy broken ends
        rr = np.linspace(0, 1, 5)[:, None, None]; Q = C[e] + (P[e][None] - C[e]) * rr + T_[e] * sg * (.010 * (1 - rr[..., 0] ** 2) + .003 * NZ(np.repeat(P[e][None], 5, 0) * rr * 90, 1.0, 2))[..., None]
        st.sheet(k, BONE, Q, (Q @ np.stack([S[e], Bn[e]], 1)) / st.tile(BONE), .55, out=T_[e] * sg)
    return k


def whalebone(rng):
    """Ribs and vertebrae of a stranded whale, brought up from the shore and left in the grass."""
    g = Geo(); flat = lambda x, y: .008 * NZ(np.stack([x * 2, y * 2, 0 * x], -1), 1.0, 2)  # noqa: E731
    g.join(rib(rng).moved(rotz(.25) @ tilt(.05, .0), (-1.05, -.52, .030)))
    g.join(rib(rng, 1.7, 1.45, .088).moved(rotz(2.6) @ tilt(-.06, -.03), (.95, .62, .028)))
    GR.lying(g, rng, scankit.geo("vert_b"), .34, -.12, flat, rotz(.6) @ tilt(np.pi + .10, .08), 1.0, sink=.10)
    GR.lying(g, rng, scankit.geo("vert_a"), -.40, .34, flat, rotz(-.7) @ tilt(.22, .10), .92, sink=.16)
    GR.lying(g, rng, scankit.geo("vert_a"), 1.12, -.36, flat, rotz(1.9) @ tilt(np.pi / 2 - .35, .3), .80, sink=.24)
    g.paint(lambda P, N_: 1 - (smooth(P[:, 2], .10, .0) * np.clip(.35 + .8 * NZ(P * 7, 1.0, 3), 0, 1))[:, None] * np.array([.55, .42, .62]), ("HB_RealBone", "HB_BoneGrain", BONE))
    g.paint(lambda P, N_: 1 - (smooth(N_[:, 2], .1, .8) * smooth(NZ(P * [9, 9, 9] + 4, 1.0, 3), .18, .55))[:, None] * np.array([.10, .16, .42]), ("HB_BoneGrain",))                      # yellow-grey lichen on what faces the sky      # green where the ground keeps it damp
    grass(g, [(-1.2, -.7), (-.8, -.5), (-.2, -.36), (.3, -.1), (.36, -.3), (-.42, .36), (-.2, .4), (1.1, -.4), (.95, -.3), (.2, .75), (.7, .55), (1.2, .4), (0, .1), (-1.0, .1)], rng, 60, .26)
    return g


def quern(rng):
    """Hand-mill on a flat stone, meal round it, a bowl of barley."""
    g = Geo(); S_ = "ST_GreyFieldstone"
    R.slab(g, (0, 0), .78, .70, .16, rng, z=.062, tilt=.0)
    z0 = .066; q = scankit.geo("quern"); lo, hi = q.bounds(); th = hi[2] - lo[2]
    H.place(g, q, (0, 0, z0 - lo[2] * 1.15), rotz(.8) @ np.diag([1.02, 1.02, 1.15]), 1.0, (.80, .84, .86))                                # nether stone
    z1 = z0 + th * 1.15 - .021; H.place(g, q, (.004, .003, z1 - lo[2] * 1.0), rotz(2.5) @ np.diag([-.92, .92, 1.0]), 1.0, (.92, .94, .94)); z1 += th
    B.log(g, (.150, .062, z1 - .04), (.158, .066, z1 + .15), .032, .030, rng, HW, checks=0, col=tint(rng, .7, .95), taper=-.2)
    B.log(g, (-.046, 0, z1 - .016), (.046, 0, z1 - .016), .020, .014, rng, HW, checks=0, col=(.7, .68, .64), nc=8)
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
    grass(g, [(np.cos(a_) * r_, np.sin(a_) * r_) for a_, r_ in zip(np.linspace(0, 6.0, 9), (.60, .56, .62, .58, .60, .57, .66, .74, .60))], rng, 9, .09)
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
    kk = kk.moved(rotz(-.9) @ tilt(.03, .02), (.36, -.60, 0)); g.join(kk.moved(np.eye(3), (0, 0, .004 - kk.bounds()[0][2])))
    ck = scankit.geo("chop"); lo_, hi_ = (np.array(v_) for v_ in ck.bounds()); sc_ = .36 / (hi_[2] - .0); g.join(ck.moved(np.eye(3) * sc_, (-.86, -.42, 0)))
    H.place(g, H.scan("wooden_bowl_01"), (-.84, -.42, .352), rotz(.4), .9, (.60, .74, .88))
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
    for x in (-1.12, 1.16):                                                      # a rail to lean on: the piece stands by itself too
        B.log(g, (x, -.050, -.25), (x + rng.normal(0, .02), -.050, 1.16), .085, .08, rng, LB, checks=2, col=tint(rng, .6, .9), taper=.08); pass
    _, _, at_ = H.lay(g, (-1.34, -.085, .925), (1.38, -.080, .915), .062, .058, rng, LB, (0, 1, 0), checks=2, col=tint(rng, .6, .9))
    for x in (-1.12, 1.16):
        lash(g, at_(x, 0), (1, 0, 0), Z3, .031, rng, turns=5, d=.010, r2=.042)
    ft = lambda L: .105 / (1 - .92 / L)  # noqa: E731
    lean(rake(rng), -.66, 1.76, ft(1.72), .05)
    lean(hayfork(rng), -.20, 1.8, ft(1.76), -.07, .3)
    lean(spade(rng), .22, 1.25, ft(1.25), .03, .1, z=.01)
    k = Geo(); B.log(k, (0, 0, 0), (0, 0, 2.15), .05, .046, rng, LB, checks=1, col=tint(rng, .6, .85), taper=.3, bow=.01); lean(k, .52, 2.15, ft(2.15), .06)
    k = Geo(); B.log(k, (0, 0, 0), (0, 0, 1.45), .034, .032, rng, HW, checks=0, col=tint(rng, .7, .9), nc=12)               # flail
    H.ring(k, (0, 0, 1.47), (0, 1, 0), .022, .005, rng, mat=LEA, col=.95); B.log(k, (.03, 0, 1.44), (.09, -.02, .86), .042, .040, rng, HW, checks=0, col=tint(rng, .6, .8), taper=-.2, nc=12)
    lean(k, .84, 1.45, ft(1.45), -.04)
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
    nx, nz = 190, 78; x, w = np.meshgrid(np.linspace(-L / 2 + .06, L / 2 - .06, nx), np.linspace(-1, 1, 2 * nz + 1), indexing="ij"); a = np.abs(w); sd = np.where(w < 0, -1.0, 1.0); s0 = rng.random() * 40
    q = np.stack([x * 1.5, sd * 3 + s0, 0 * x], -1); end = smooth(np.minimum(x + L / 2, L / 2 - x), .0, .30); ztop = hs[2] + .11 + .045 * NZ(q * .9, 1.0, 2); zb = .30 + .10 * NZ(q * 1.3 + 5, 1.0, 3) + .05 * NZ(q * 6, 1.0, 1) + .35 * (1 - end)
    z = ztop - (ztop - zb) * np.clip((a - .06) / .94, 0, 1); p3 = np.stack([x * 2.2, z * 2.6, sd * 5 + s0], -1)
    sag = sum(np.exp(-((z - h + .16 + .06 * NZ(p3 * .5 + 20 * h, 1.0, 1)) / .15) ** 2) for h in hs)                                                                       # it bellies out under every rail it hangs on
    th = (.135 + .022 * sag * (.5 + .9 * NZ(p3 * .6, 1.0, 2)) + .038 * NZ(p3 * [.9, .45, 1], 1.0, 3) + .018 * NZ(p3 * 4, 1.0, 2)) * (.62 + .75 * np.clip(NZ(np.stack([x * 1.15 + s0, 0 * x + 3 * sd, z * .5], -1), 1.0, 2) + .25, 0, 1) - .40 * smooth(np.abs(x - 1.05) + .12 * NZ(p3 * 2, 1.0, 2), .26, .10) * smooth(z, .7, .9)) * np.sqrt(np.clip(np.minimum(x + L / 2, L / 2 - x) / .16, 0, 1)) * np.clip(a / .10, 0, 1) ** .5 * (1 - .45 * smooth(a, .85, 1.0))
    P = np.stack([x, .04 + sd * th, z], -1); tone = (1 + .16 * NZ(p3 * [.8, .4, 1] + 7, 1.0, 3))[..., None]; Nh = norm(np.stack([0 * x, sd * 1.0, .35 + 2.2 * smooth(a, .08, .0)], -1))
    st.sheet(g, "HB_Hay", P, np.stack([x, z + sd * th * .5], -1) / st.tile("HB_Hay") + .37 * (sd[..., None] > 0), np.clip(tone, .3, 1) * np.array([1, .97, .92]), out=Nh)
    n = 46000; p, Np, uv, ti, tj = furs.on(P, rng, n); ii, jj = (uv[:, 0] * (nx - 1)).astype(int), (uv[:, 1] * 2 * nz).astype(int); Ns = Nh[ii, jj]; tp = a[ii, jj] < .07
    lk = rng.integers(0, 2600, n); la = rng.normal(0, .42, 2600)[(np.floor(p[:, 0] * 9) * 131 + np.floor(p[:, 2] * 7) * 17 + (Ns[:, 1] > 0) * 977).astype(int) % 2600]                                 # wisps lie together
    wild = rng.random(n) < .55
    az = np.sign(Ns[:, 1]) * np.pi / 2 + np.where(wild, rng.uniform(-1.62, 1.62, n), la + rng.normal(0, .35, n)); p0 = np.where(tp, rng.uniform(1.2, 1.75, n), np.where(wild, rng.uniform(1.35, 2.6, n), rng.uniform(2.15, 3.0, n)))
    T.blades(g, rng, p - Ns * .016, az, rng.uniform(.10, .34, n), rng.uniform(.0016, .0040, n), p0, np.where(wild, rng.uniform(.2, 2.2, n), rng.uniform(-.3, .9, n)), np.where(rng.random(n) < .06, rng.choice(T.GREEN, n), rng.choice(T.DEAD, n)), 4, tint=rng.uniform(.6, 1.0, n), ao=1.0, paint=1.0, ao0=.85, aoh=.10)
    e = g.p["pl_grass"][-1]; q_ = np.asarray(e[0]); nn_ = np.asarray(e[1]) * .45 + np.stack([0 * q_[:, 0], np.sign(q_[:, 1] - .04) * .75, 0 * q_[:, 0] + .65], 1); g.p["pl_grass"][-1] = (e[0], norm(nn_).astype("f4"), e[2], e[3], e[4], *e[5:])                # lit as a mass, not blade by blade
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
    x = S.x.reshape(nu, nv, 3); o = (x - (a + (b - a) * U[..., None] + np.array([0, 0, 0]))) @ q; w_ = .010 * np.clip(np.abs(s) / .03, 0, 1); x = x + q * (np.where(s > 0, np.maximum(o, w_), np.minimum(o, -w_)) - o)[..., None]                      # each fall stays on its own side of the line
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
    t = np.linspace(-1, 1, 60); ln = np.stack([t * L / 2, 0 * t, z0 + .06 - .17 * (1 - np.abs(t) ** 2.2)], 1); st.rope(g, ln, .013, TROPE, 6, .95)
    at = lambda x: np.array([x, 0, z0 + .06 - .17 * (1 - abs(x / (L / 2)) ** 2.2)])  # noqa: E731
    madder, weld, woad, wht = (.62, .20, .12), (.72, .58, .24), (.25, .32, .40), (.86, .80, .68)
    cloth(g, rng, at(-1.85), at(-1.00), .92, .62, [(.10, .035, madder), (.18, .012, woad), (.90, .035, madder), (.82, .012, woad)], wht)
    cloth(g, rng, at(-.86), at(-.30), .70, .55, None, madder, k0=5)
    x = -.15
    for i, (c, tie) in enumerate(((weld, wht), (np.array(weld) * [1.05, 1.12, 1.2], wht), (wht, madder), (madder, wht), (woad, weld), (wht, woad))):
        R3.hank(g, rng, at(x), np.minimum(np.array(c) * 1.25, 1), h=.44 + rng.normal(0, .025), tie=tie); x += .125 + rng.normal(0, .008)
    for x, c, dp in ((.72, (1, .96, .86), .10), (1.42, (.42, .34, .28), -.06)):       # fleeces over the line, wool out, still heavy with water at the lower ends
        p0 = at(x + .10); ph = rng.random() * 9

        def place(s_, w_, h_):
            s_, w_, h_ = np.broadcast_arrays(np.asarray(s_, float) + dp, np.asarray(w_, float), np.asarray(h_, float)); r = .016
            th = np.clip(s_ / r, -np.pi / 2, np.pi / 2); ex = np.maximum(np.abs(s_) - r * np.pi / 2, 0); w2 = w_ * (1 - .16 * smooth(ex, .0, .35)) + .012 * np.sin(ex * 9 + ph)
            wave = (.022 * np.sin(w_ * 15 + ph + 2.2 * ex) + .014 * np.sin(w_ * 31 + 2 * ph)) * smooth(ex, .02, .30) + .030 * smooth(ex, .3, .6) * np.sin(w_ * 6 + ph)
            y = np.where(ex > 0, np.sign(s_) * (r + h_ + .012 + wave * 1.0 + .010), np.sin(th) * (r + h_)); z = np.where(ex > 0, -ex, np.cos(th) * (r + h_))
            return np.stack([w2, y, z], -1) + p0
        furs.pelt(g, rng, place, 1.12, .60, c, wool=.052, h=.024, n=2400, dirt=.45)
        q = g.p["HB_HairCards"][-1]; low = np.clip((p0[2] - .25 - np.asarray(q[0])[:, 2]) / .35, 0, 1)[:, None]                      # wool hangs: tips drawn down, darker where wet
        P_ = np.asarray(q[0], float); tip = np.tile(np.array([0, 0, .33, .33, .66, .66, 1, 1]), len(P_) // 8)[:, None]; P_ = P_ + tip ** 1.5 * np.array([0, 0, -.022]); g.p["HB_HairCards"][-1] = (P_.astype("f4"), q[1], q[2], (np.asarray(q[3]) * (1 - .28 * low)).astype("f4"), q[4], q[5])
    H.basket(g, At((.35, .55, 0), (0, 1, 0)), rng, lambda z: .20 + .07 * z, .28, n=26, r=.0046, pitch=.0092, stake=.006)
    fleece(g, rng, np.array([.35, .55, .20]), .46, .42, .3, (1, .96, .86), h=.10, n=900)
    grass(g, [(-L / 2, 0), (L / 2, 0), (.35, .55)], rng, 34, .24)
    return g


def hurdle(rng):
    """Woven sheep hurdle, 1.9 m, pushed into the ground; along X."""
    g = Geo(); W, H0 = 1.90, 1.00; n = 11
    x = np.linspace(-W / 2, W / 2, n)
    for i, xx in enumerate(x):
        d = .038 if i in (0, n - 1) else .028
        B.log(g, (xx, 0, -.16), (xx + rng.normal(0, .01), rng.normal(0, .008), H0 + rng.uniform(.05, .16)), d, d * .95, rng, LB, checks=0, col=H.withy(rng, .5, .85) * .95, taper=.15, nc=9)
    z = .035; j = 0
    while z < H0:                                                               # hazel as it grows: thick and thin, butt and tip, some short with a second rod let in beside
        r = .0098 * np.exp(rng.normal(0, .24)); t0, t1 = (-.045 + rng.normal(0, .012), 1.045 + rng.normal(0, .012)); cuts = [(t0, t1)] if rng.random() < .55 else [(t0, (m_ := rng.uniform(.3, .7)) + .06), (m_ - .07, t1)]
        for ci, (a0, a1) in enumerate(cuts):
            t = np.linspace(a0, a1, max(12, int((a1 - a0) * n * 6))); sg = np.pi if j % 2 else 0; w = np.cos(np.pi * (t * (n - 1)) + sg); w = np.sign(w) * np.abs(w) ** .8 * (.016 + r); rr = r * (1 if ci == 0 else rng.uniform(.75, 1.15)); out_ = np.clip(np.maximum(-t, t - 1), 0, None)
            P = np.stack([-W / 2 + t * W, w + rng.normal(0, .3) * out_ + .003 * NZ(np.stack([t * 9, 0 * t + j * 5, 0 * t], -1), 1.0, 2), z + (.006 if ci else 0) + (.011 * NZ(np.stack([t * 5, 0 * t + j * .9, 0 * t], -1), 1.0, 2)) + rng.normal(0, .4) * out_], 1)
            st.tube(g, LB, P, rr * np.linspace(1.18, .70, len(t))[:: rng.choice([-1, 1])], 8, H.withy(rng, .35, 1.0), cap=True, uoff=rng.random(), tmat="HB_LogEndC", wob=.07)
        z += r * 2 * rng.uniform(.86, 1.12); j += 1
    m = 60; p = np.column_stack([rng.uniform(-W / 2, W / 2, m), rng.choice([-1, 1], m) * .026, rng.uniform(.15, .8, m)]); p = p[rng.integers(0, 16, m) if False else np.arange(m)]; kk = rng.integers(0, 13, m); p = p[kk] + rng.normal(0, .012, (m, 3)) * [1, .2, 1]                       # wool the sheep left in it
    furs.cards(g, rng, p, np.column_stack([0 * kk, np.sign(p[:, 1]), 0 * kk]), np.column_stack([rng.normal(0, .5, m), 0 * kk, -np.ones(m)]), rng.uniform(.03, .08, m), rng.uniform(.018, .035, m), (1, 2, 3), lift=.5, droop=.6, col=(.92, .87, .77))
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
    for z in (.30, .98):                                                        # withy hinges: twisted twice round post and stile
        a = np.linspace(0, 6.2832 * 2.15, 60) + 2.2; tl = .035 * np.cos(a - .5); q = np.stack([-W / 2 - .072 + np.sign(np.cos(a)) * np.abs(np.cos(a)) ** .8 * .150, .01 + np.sign(np.sin(a)) * np.abs(np.sin(a)) ** .9 * .083, z + .030 * (a - 2.2) / 6.283 + tl + .008 * NZ(np.column_stack([a, 0 * a + z, 0 * a]), 1.0, 1)], 1); N.withyband(g, q, .0085, rng, (.45, .75))
    a = np.linspace(0, 6.2832 * 1.12, 44) - .8; N.withyband(g, np.stack([W / 2 + .072 + np.sign(np.cos(a)) * np.abs(np.cos(a)) ** .8 * .150, .01 + np.sin(a) * .085, 1.13 + .060 * np.cos(a) + .012 * (a + .8)], 1), .010, rng, (.5, .8))
    grass(g, [(-W / 2 - .14, 0), (W / 2 + .14, 0)], rng, 40, .24)
    return g


def walkway(rng):
    """Split planks on sleepers over soft ground, 4 m along X."""
    g = Geo(); L = 4.2
    f = GR.patch(g, rng, (0, 0), 2.45, .92, "HB_MudWet", h=.030, col=np.array([1.1, 1.0, .86]), k=.6, tufts=1.5, ragged=1.25)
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
    """Flat stones sunk in a soft path: only their backs show, mud trodden round them, grass over the rims."""
    g = Geo(); f = GR.patch(g, rng, (0, 0), 2.45, .82, "HB_MudWet", h=.034, col=np.array([1.12, 1.0, .86]), k=.7, tufts=1.6, ragged=1.3)
    x = -2.0; i = 0; at_ = []
    while x < 2.1:
        w = rng.uniform(.38, .62); y = (.13 if i % 2 else -.13) + rng.normal(0, .05); z = float(f(x, y))
        R.slab(g, (x, y), w, w * rng.uniform(.68, .95), .18, rng, z=z + .030 + rng.normal(0, .008), yaw=rng.random() * 3, tilt=.045); at_.append((x, y, w)); x += rng.uniform(.54, .70); i += 1
    pts = []
    for (x, y, w) in at_:                                                       # turf and crumbs against the edges
        for a in rng.random(7) * 6.283:
            pts.append((x + np.cos(a) * w * .50, y + np.sin(a) * w * .43))
    for _ in range(30):
        a, b = rng.uniform(-2.1, 2.1), rng.normal(0, .42); X.loose(g, (a, b), rng.uniform(.03, .11), rng, z=float(f(a, b)), sink=.55)
    for p in pts[::2]:
        grass(g, [(p[0], p[1], float(f(*p)))], rng, 16, .045, L=.10)
    return g


def dungheap(rng):
    """Byre dung and old bedding thrown in a heap, forkful on forkful, straw hanging out of it, the ground round it soaked."""
    g = Geo()
    lobes = [(-.10, .04, .50, 1.02), (.30, -.10, .46, .74)] + [(np.cos(a) * r, np.sin(a) * r * .8, rng.uniform(.10, .16) + .36 * (1 - r) ** .8, rng.uniform(.24, .44)) for a, r in zip(rng.random(26) * 6.283, rng.uniform(.15, .80, 26))]

    def form(u, v):
        z = 0 * u
        for x, y, h, r in lobes:
            d = np.hypot((u - x) / (r * 1.15), (v - y) / (r * .95)); z = np.maximum(z, h * np.clip(1 - d ** 2.6, 0, 1) ** .8) + (.12 * h * np.clip(1 - d ** 2, 0, 1) if h < .5 else 0)
        q = np.stack([u, v, 0 * u + 3], -1); b = smooth(z, .02, .15)
        return z + b * (.040 * NZ(q * 6, 1.0, 3) + .022 * np.abs(NZ(q * 15, 1.0, 2)))
    wet = lambda u, v, z: (.62 + .55 * smooth(z, .0, .30))[..., None] * (1 + .30 * NZ(np.stack([u * 4, v * 4, z * 4], -1), 1.0, 3))[..., None] * np.array([1, .84, .62])  # noqa: E731
    GR.patch(g, rng, (0, -.05), 1.75, 1.45, "HB_MudWet", h=.030, col=np.array([1.05, .90, .72]), tufts=1.2)
    f = GR.patch(g, rng, (0, 0), 1.18, .98, "HB_MudWet", h=.035, form=form, res=.013, k=.55, col=np.array([1.30, 1.06, .74]), shade=wet, tufts=0, ragged=.8, sink=.10, steep=True, face="MudStraw")
    for _ in range(420):                                                        # wet clods off the fork
        a, q = rng.random() * 6.283, 1.0 * np.sqrt(rng.random()); x, y = np.cos(a) * q * 1.15, np.sin(a) * q * .95; s_ = .016 + .05 * rng.random() ** 2; lump(g, (x, y, float(f(x, y)) + s_ * .15), s_, rng, "MudStraw", np.array([1.0, .80, .54]) * rng.uniform(.55, 1.1))
    m = 5200; cl = rng.integers(0, 150, m); a, q = rng.random(150) * 6.283, np.sqrt(rng.random(150)); cx, cy, ct = np.cos(a) * q * 1.02, np.sin(a) * q * .84, rng.random(150) * 6.283; lying = rng.random(m) < .80              # bedding: forkfuls laid one way, matted flat, their ends sticking out
    x = np.where(lying, cx[cl] + rng.normal(0, .065, m), rng.normal(0, .55, m)); y = np.where(lying, cy[cl] + rng.normal(0, .065, m), rng.normal(0, .45, m)); th = np.where(lying, ct[cl] + rng.normal(0, .30, m), rng.random(m) * 6.283); l = rng.uniform(.06, .30, m); t = np.linspace(-.5, .5, 6); b_ = rng.normal(0, .5, m)
    X_, Y_ = x[:, None] + np.cos(th[:, None] + b_[:, None] * t) * l[:, None] * t, y[:, None] + np.sin(th[:, None] + b_[:, None] * t) * l[:, None] * t; Z_ = f(X_, Y_); up = np.where(lying, rng.gamma(1.4, .005, m), rng.gamma(1.2, .003, m)); lift = np.where(rng.random(m) < .16, rng.uniform(.02, .10, m), 0); Z_ = Z_ + up[:, None] + lift[:, None] * np.clip(t + .1, 0, 1) ** 1.5 * 2; ok = f(x, y) > -.01
    fresh = np.where(np.isin(cl, np.arange(0, 150, 9)), .85, rng.uniform(.20, .48, m))[:, None]; R3.stems(g, np.stack([X_, Y_, Z_], -1)[ok], rng, r=(.0014, .0027), col=(np.array([1.0, .86, .66]) * fresh)[ok])
    k = hayfork(rng, 1.7); g.join(k.moved(tilt(np.pi + .35, .15), (.10, -.55, 1.80)))
    return g


def mud(rng):
    """A trodden, puddled patch to lay in a yard or a gateway: poached soil, prints that have slumped, water standing where they meet."""
    g = Geo(); Rx, Ry = 2.0, 1.6; pr = []
    for i in range(26):                                                         # beasts and people walk in lines: hoof after hoof along a few tracks
        x, y, th = rng.uniform(-1.6, 1.6), rng.uniform(-1.2, 1.2), rng.normal(.35, .35) + np.pi * (rng.random() < .5); hoof = rng.random() < .62
        for j in range(int(rng.integers(4, 11))):
            sd = 1 if j % 2 else -1; st_ = .30 if hoof else .36
            pr.append((x + np.cos(th) * st_ * j - np.sin(th) * sd * .09 + rng.normal(0, .025), y + np.sin(th) * st_ * j + np.cos(th) * sd * .09 + rng.normal(0, .025), th + rng.normal(0, .16), hoof, rng.uniform(.55, 1.25), rng.uniform(.9, 1.35)))

    def form(u, v):
        q = np.stack([u, v, 0 * u + 5], -1); w = .010 * NZ(q * 12, 1.0, 2); z = .034 * NZ(q * 1.1, 1.0, 2) + .012 * NZ(q * 3.4, 1.0, 2) + .004 * NZ(q * 18, 1.0, 2)
        for x, y, th, hoof, dp, big in pr:
            m = (np.abs(u - x) < .26) & (np.abs(v - y) < .26)
            if not m.any():
                continue
            du, dv = u[m] - x + w[m], v[m] - y + w[m]; a, b = (du * np.cos(th) + dv * np.sin(th)) / big, (-du * np.sin(th) + dv * np.cos(th)) / big
            d = np.minimum(np.hypot(a / .058, (b - .024) / .022), np.hypot(a / .058, (b + .024) / .022)) if hoof else np.minimum(np.hypot((a - .050) / .090, b / .046), np.hypot((a + .085) / .052, b / .035))
            z[m] += dp * (-(.030 if hoof else .022) * smooth(d, 1.35, .55) + .011 * np.exp(-((d - 1.55) / .35) ** 2) * (1 + .6 * np.sign(a)))
        return z
    f = GR.patch(g, rng, (0, 0), Rx, Ry, "HB_MudWet", h=.045, form=form, res=.0145, k=.55, col=np.array([1.12, 1.0, .86]), tufts=1.0, shade=lambda u, v, z: (.60 + .50 * smooth(z, .004, .045))[..., None])
    # water: one level, seen only where the mud lies lower, so every puddle ends where the ground rises out of it
    n = 230; x, y = np.meshgrid(np.linspace(-Rx, Rx, n), np.linspace(-Ry, Ry, n), indexing="ij"); z, d = f(x, y, True); w = float(np.quantile(z[d < .75], .20)); f_ = (z < w + .004) & (d < .80)
    from scipy.ndimage import label
    lb, nl = label(f_); bad = np.unique(lb[f_ & (d > .765)]); f_ &= ~np.isin(lb, bad)                    # nothing that would run out over the rim
    t = st.grid_tris(n, n); t = t[f_.ravel()[t].any(1)]; j = np.unique(t); r = np.zeros(n * n, int); r[j] = np.arange(len(j)); Q = np.stack([x, y, 0 * x + w], -1).reshape(-1, 3)[j]; t = r[t]
    if np.cross(Q[t[0, 1]] - Q[t[0, 0]], Q[t[0, 2]] - Q[t[0, 0]])[2] < 0:
        t = t[:, ::-1]
    g.add("ST_Water", Q, t, Q[:, :2], np.array([.80, .72, .60]), np.repeat([Z3], len(Q), 0))
    m = 420; q = rng.uniform(-1, 1, (m, 2)) * [Rx * .85, Ry * .85]; zz = np.maximum(f(q[:, 0], q[:, 1]), w)
    T.blades(g, rng, np.column_stack([q, zz + .002]), rng.random(m) * 6.28, rng.uniform(.05, .22, m), rng.uniform(.0018, .0036, m), rng.uniform(1.45, 1.68, m), rng.uniform(-.05, .3, m), rng.choice(T.DEAD, m), 3, tint=.6, paint=.7)
    for _ in range(26):
        a, b = rng.uniform(-1.6, 1.6), rng.uniform(-1.25, 1.25); X.loose(g, (a, b), rng.uniform(.03, .10), rng, z=float(f(a, b)), sink=.55)
    return g


def midden(rng):
    """Kitchen heap: limpets, mussels, cockles whole and broken, bones, ash and black earth."""
    g = Geo()
    form = lambda u, v: .30 * np.clip(1 - (np.hypot(u / .92, v / .72)) ** 1.8, 0, 1) + .020 * NZ(np.stack([u * 4, v * 4, 0 * u], -1), 1.0, 3)  # noqa: E731

    def shade(u, v, z):
        a = smooth(NZ(np.stack([u * 1.9, v * 1.9, 0 * u + 12], -1), 1.0, 3), .10, .75)[..., None]                             # tipped ash
        return (1 - a) * np.array([1.0, .96, .90]) + a * np.array([3.4, 3.4, 3.5])
    f = GR.patch(g, rng, (0, 0), 1.12, .92, "HB_Muck", h=.03, col=.95, form=form, k=.55, res=.016, shade=shade, tufts=1.4, steep=True)
    # shells lie in drifts, hollow side down more often than not; thousands small, so they are thinned copies
    names, pr = ("limpet", "mussel", "cockle"), (.55, .36, .09)
    n = 1700; dr = rng.normal(0, .42, (14, 2)) * [.95, .75]
    for i in range(n):
        c = dr[int(rng.integers(14))] + rng.normal(0, .17, 2) if rng.random() < .75 else rng.normal(0, .5, 2) * [1, .8]
        if np.hypot(c[0] / 1.15, c[1] / .95) > 1:
            continue
        nm = names[int(rng.choice(3, p=pr))]; k = scankit.geo(nm); e = 1e-2; gx = float(f(c[0] + e, c[1]) - f(c[0] - e, c[1])) / (2 * e); gy = float(f(c[0], c[1] + e) - f(c[0], c[1] - e)) / (2 * e); up = norm(np.array([-gx, -gy, 1.0]))
        M = frame(z=up, x=(1, 0, 0)); x_ = norm(np.array([1.0, 0, 0]) - up * up[0]); M = np.stack([x_, np.cross(up, x_), up], 1) @ rotz(rng.random() * 6.28) @ tilt(rng.normal(0, .33) + np.pi * (rng.random() < .42), rng.normal(0, .33))
        lo, hi = k.bounds(); s_ = rng.uniform(.72, 1.18); wear = rng.uniform(.50, 1.0) * (np.array([1, .80, .56]) if nm == 'mussel' else np.array([1, .93, .80])); mid = (lo + hi) / 2
        if rng.random() < .30:                                                                 # a broken one: only part of it is there
            v = k.p["HB_RealShell"][0]; q = Geo(); cut_ = rng.normal(size=2); P_ = np.asarray(v[0]); b = P_[v[4]].mean(1)[:, :2] @ norm(cut_); kp = b + .002 * np.sin(b * 0 + P_[v[4]].mean(1)[:, 0] * 900) > rng.uniform(-.006, .006)
            if kp.sum() < 40:
                continue
            q.p["HB_RealShell"] = [(v[0], v[1], v[2], v[3], v[4][kp], v[5])]; k = q
        H.place(g, k, np.array([c[0], c[1], float(f(c[0], c[1])) + .0045]) - M @ mid * s_, M, s_, wear)
    for i in range(30):                                                        # backbones, ribs and split long bones
        a, q = rng.random() * 6.283, .80 * np.sqrt(rng.random()); u = np.array([np.cos(a) * q * .95, np.sin(a) * q * .75]); d = rotz(rng.random() * 6.28) @ np.array([1.0, 0, 0]); w = np.cross(d, Z3)
        L = rng.uniform(.09, .22); m = 14; t = np.linspace(-.5, .5, m)[:, None]; C = np.append(u, 0) + d * t * L; zz = f(C[:, 0], C[:, 1]); C[:, 2] = np.polyval(np.polyfit(t[:, 0], zz, 1), t[:, 0]) + .35 * max(0, (zz - np.polyval(np.polyfit(t[:, 0], zz, 1), t[:, 0])).max()) + .004 + .012 * L * np.sin(t[:, 0] * 4)
        if i < 11:
            st.tube(g, BONE, C, .0022 * (1 + .25 * np.cos(np.arange(m) * np.pi)), 6, .9); A = np.repeat(C, 2, 0); s = np.tile([1, -1], m)[:, None]; H.bars(g, BONE, A, A + (w * s * .75 + d * .55) * (.034 * (1 - np.abs(np.repeat(t, 2, 0)) * .9)) + [0, 0, .003], .0007, 3, col=.95)
        else:
            sc = rng.uniform(.6, 1.15); st.tube(g, BONE, C, np.interp(t[:, 0], [-.5, -.44, -.34, 0, .34, .44, .5], [.0050, .0105, .0068, .0055, .0070, .0115, .0055]) * sc, 9, rng.uniform(.42, .85) * np.array([1, .90, .72]), tmat=BONE, uoff=rng.random())
    for i in range(60):                                                        # fire-cracked stones, charcoal, a sherd or two
        a, q = rng.random() * 6.28, 1.05 * np.sqrt(rng.random()); u = (np.cos(a) * q, np.sin(a) * q * .8); z = float(f(*u))
        X.loose(g, u, rng.uniform(.03, .10), rng, z=z, sink=.35) if i < 26 else lump(g, (*u, z + .004), rng.uniform(.010, .030), rng, "HB_Embers", rng.uniform(.6, 1))
    return g


REG = {"dress_" + k: (v, "dress") for k, v in dict(codrack_a=codrack, herringrack_a=herringrack, peatstack_a=peatstack, firewood_a=firewood, barrels_a=barrels, creels_a=creels, ropes_a=ropes, netheap_a=netheap, whalebone_a=whalebone,
       quern_a=quern, cooking_a=cooking, tools_a=tools, hayrack_a=hayrack, woolline_a=woolline, hurdle_a=hurdle, pengate_a=pengate, walkway_a=walkway, steppingstones_a=steppingstones, dungheap_a=dungheap, mud_a=mud, midden_a=midden).items()}

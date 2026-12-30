"""The pieces. Every wall is cut from one shared pile of lava (LAVA), whose contacts pass through the walls' ends at the same
heights, so any two walls stand side by side with their bands in line."""
import numpy as np
import torch

import erode
import rock as R
import strata as X
from geo import DEV, V, ss
from strata import T

PIECES = {}


def piece(f):
    PIECES[f.__name__] = f
    return f


# contact height, rock set, tone, mauve, tuff on top (m), panels
LAVA = [(10., "Jointed", .92, .1, 1.0, dict(width=(1.2, 4.), tall=(2., 7.), depth=.6, quiet=.4)),
        (27., "Sheet", 1.10, 0., .5, dict(width=(2.5, 9.), tall=(4., 13.), depth=.6, quiet=.8)),
        (35., "Block", .92, .3, 1.4, dict(width=(1., 3.4), tall=(1.2, 5.), depth=.6, quiet=.35)),
        (53., "Jointed", 1.02, .45, .8, dict(width=(2., 8.), tall=(3., 12.), depth=.7, quiet=.7)),
        (62., "Ledge", .95, .05, .6, dict(width=(1.2, 4.), tall=(1.5, 6.), depth=.6, quiet=.4)),
        (80., "Sheet", 1., .25, 0., dict(width=(2., 7.), tall=(4., 12.), depth=.6, quiet=.7)),
        (94., "Block", .95, .3, 0., dict(width=(1., 3.4), tall=(1.2, 5.), depth=.6, quiet=.35)), (130., "Jointed", 1., .2, 0., dict(width=(1.2, 4.), tall=(2., 7.), depth=.6, quiet=.4))]


def pile(top, back, tuff=1., swap=None):
    """Flows up to the contact at `top`. back: step back of each flow above the first."""
    out = []
    for i, (z, s, tone, mv, tf, pn) in enumerate(LAVA):
        s = (swap or {}).get(i, s)
        out.append(dict(set=s, top=z, tone=tone, mauve=mv, panels=pn, back=0. if i == 0 else back[i - 1] if i <= len(back) else .8))
        if z >= top - .1:
            break
        if tf:
            out.append(dict(set="Tuff", kind="tuff", top=z, thick=tf * tuff, ))
    return out


# ------------------------------------------------------------------------------------------------ rockfall
def _n(K, x, y, f, salt, o=3):
    return K.N.fbm(V(T(x * f), T(y * f), .37 * salt), o, 700 + salt).cpu().numpy() * 2


def fall(A=5., w=4., bias=.1, size=3., spots=(), sh=(), win=None, f=.055, wob=2.2):
    """Blocks gone from the crest. A: most metres lost along the rim, over w metres inwards, where the noise (+ bias) says so.
    spots (x, y, rx, ry, height, slope per metre outwards from the middle): a place that stands lower, as the top of a buttress.
    sh (degrees, d0, height, slope): everything further than d0 that way stands lower and lower: a stack's broken shoulder."""
    def top(x, y, d, base, r, K):
        rnd = r.random(len(x))
        k = ss_np(-.12, .42, _n(K, x, y, f, 1) + bias)
        W = win(x, y) if win else 1.
        drop = A * k * W * np.clip(1.15 - d / w, 0, 1.4) * (.35 + .9 * rnd)
        t = np.where(drop > .8, base - drop, 200.)
        # neighbours go together: a few big steps, not a flight of stairs
        g = _n(K, x, y, .13, 2)
        c = np.round(g * 2.2) / 2.2 * wob * 1.5 + (rnd - .5) * wob * np.where(r.random(len(x)) < .3, 1.6, .35)
        for sx, sy, rx, ry, h, sl in spots:
            e = np.hypot((x - sx) / rx, (y - sy) / ry)
            q = h - sl * np.maximum(sy - y, 0) + c
            t = np.where((e < 1) & (q < base - .8), np.minimum(t, q), t)
        for an, d0, h, sl in sh:
            q = np.cos(np.radians(an)) * x + np.sin(np.radians(an)) * y - d0 + c * .6
            u = h - sl * q + c
            t = np.where((q > 0) & (u < base - .8), np.minimum(t, u), t)
        return t
    return dict(size=size, top=top)


def wall(b, W, top, back, gullies=(), seed=1, depth=26., h=.085, tris=1_600_000, look=None, crest=1.6, land=.30, cover=.55, face=(6., 17.), step=(.4, 1.5), lean=(-.01, .05), foot=0., swap=None, green=.5, jit=.55, foots=24, butts=(), rim=None, caves=(), notch=1.7, slabs=(.0, .09), hinge=(.7, .98),
         brow=(.1, .45), most=None, wedges=5, faults=(), widths=(5., 17.), blocky=(.16, .24), steep=(38., 50.), saddle=.55, rough=1., tide=True, flows=None, low=None, foot_y=(-5., 3.), end=(.8, .085, .72, .55), dens=1.):
    """gullies, caves: erode.Face. butts (x, width, out, height): buttresses standing before the face, lower than it."""
    rng = np.random.default_rng(seed)
    fl = flows or pile(top, back, swap=swap)
    m = R.wall_plan(W, depth, rng, sorted([(x, w, -o) for x, w, o, z in butts]), face, step)
    out = max([0.] + [q[2] for q in butts])
    rings, sh = R.stackup(m, fl, rng, back=depth, lean=lean, jit=jit, dirs=R.landward(W, depth))
    win = lambda x, y: 1 - ss(W / 2 - 9, W / 2 - 2, x.abs())
    F = erode.Face(W, top, seed, gullies, slabs=slabs, widths=widths, hinge=hinge, brow=brow, notch=notch, caves=caves, most=most or depth - 10.5, wedges=wedges, tide=tide, end=end)

    def topfn(x, y, K):
        t = top + land * y.clamp(0, 16) + win(x, y) * crest * (K.N.fbm(V(x * .035, y * .02, 1.7), 2, 74) * 3.2 + K.N.fbm(V(x * .09, y * .07, 4.4), 3, 72) * 1.1)
        for gx, sk, w0, w1, d0, b0, b1, hz in gullies:          # the crest comes down to a saddle at the head of a gully
            t = t - win(x, y) * saddle * w1 * torch.exp(-((x - gx - sk * top) / (.75 * w1)) ** 2) * ss(26., 13., y)
        if low:                     # the crest runs down into the slope at one end or both
            t = t - low(x)
        return t
    fa = fall(**{**dict(A=5.5, w=4.5, bias=.12, win=lambda x, y: (1 - ss_np(W / 2 - 9, W / 2 - 2, np.abs(x))) * (y < depth - 10), spots=[(x, .8, w * .62, o + 6., z, 1.2) for x, w, o, z in butts]), **(rim or {})})
    K = R.Rock(rings, sh, fl, seed, win=win, warp=(.45, .05) if tide else (.3, .05), foot=foot, topfn=topfn, fall=fa, face=F, faults=faults, blocky=blocky)
    b.rock(K, (-W / 2 - 7, -10 - out, -4.5), (W / 2 + 7, depth + 1.5, top + 8), h, tris, dict(look or {}, tide=tide), buried=depth - 2.)
    b.turf(K, "ledge", dens, green=green, cover=cover, steep=steep, rough=rough, zmin=9. if tide else .4, skirt=6., back_y=depth, crest=lambda x, y: topfn(x, y, K) - 3.5)
    if foots:
        blocks(b, W, foots, rng, dict(look or {}, tide=tide), y=(foot_y[0] - out, foot_y[1]))
    return K


def blocks(b, W, n, rng, look, y=(-7., -.5), z=(-1.6, .2), size=(1.0, 3.6)):
    from make import rotm
    it = []
    for _ in range(n):
        s = size[0] + (size[1] - size[0]) * rng.random() ** 2.4
        k = rng.choice(list("KABCF"), p=[.55, .16, .13, .08, .08])
        yy = rng.uniform(*y)
        it.append((k, int(rng.integers(6)), 12000 if s > 2.6 else 5000 if s > 1.6 and k == "K" else 3000, (rng.uniform(-W / 2 + 2, W / 2 - 2), yy, rng.uniform(*z)), s, rotm(rng, .4), np.array([1, rng.uniform(.75, 1.1), rng.uniform(.7, 1.1)]), .12))
    b.stones(it, dict(look or {}, tide=True))


@piece
def cliff_wall_a(b, h, t):
    """53 m, the plain Vestmanna face: a great quiet sheet over jointed rock, one deep gully."""
    wall(b, 56., 53., (.6, .3, 1.1), [(-14., .11, 3., 14., 3.5, .13, .85, 33.), (7., -.04, 1.2, 10., .5, .06, 1.0, 37.), (20., .05, .8, 8., .3, .04, .9, 37.)], caves=[(-12.5, 3., 8., 6.), (13., 1.8, 4.5, 4.)], seed=1, h=h or .085, tris=t or 1_500_000,
         faults=[(-3., .1, 1.4), (15., -.08, -1.4)])


@piece
def cliff_wall_b(b, h, t):
    """62 m: grass slopes and benches between rock ribs over a sheer foot, as on the upper Vestmanna cliffs."""
    wall(b, 58., 62., (.4, 1.0, .4, .8), [(-17., .08, 2., 11., 1., .10, 1.05, 24.), (0., -.05, .8, 11., .5, .07, 1.1, 30.), (16., .06, 3.2, 13., 2.5, .14, .95, 20.)], caves=[(15.5, 2.6, 6., 5.)], rim=dict(A=6., bias=.15), seed=22, h=h or .09, tris=t or 1_600_000, depth=40., most=31.,
         cover=.95, steep=(54., 63.), rough=2.2, slabs=(.02, .10), brow=(.9, 1.4), hinge=(.44, .68), look=dict(green=.5, pale=.4), faults=[(4., .06, -1.6), (-12., .1, 1.6)])


@piece
def cliff_wall_c(b, h, t):
    """35 m, sheer: bird ledges white under a turf brow, two sea caves."""
    wall(b, 60., 35., (.2, .4), [(19., .04, 2.6, 9., 2., .10, .62, 11.), (-8., -.08, .8, 7., .4, .05, .80, 19.)], caves=[(18.5, 3.2, 9., 7.), (-15., 2.4, 5., 6.), (3., 1.6, 4., 3.5)], seed=33, h=h or .08, tris=t or 1_500_000, lean=(-.04, .02), notch=2.5, cover=.5,
         slabs=(-.03, .06), look=dict(guano=.95, pale=.45, ochre=.4), faults=[(8., -.05, 1.2), (-17., .1, -1.2)])


@piece
def cliff_wall_d(b, h, t):
    """27 m, a low broken headland with many fallen blocks."""
    wall(b, 58., 27., (1.6,), [(-15., .08, 3., 10., 2., .22, .62, 8.), (11., -.1, 2., 9., 1., .15, .7, 9.), (24., 0., .8, 5., .4, .1, .8, 12.)], caves=[(-15., 2.2, 4., 4.)], butts=[(-2., 9., 4., 14.)], rim=dict(A=6., bias=.25), seed=47, h=h or .075, tris=t or 1_500_000, lean=(.0, .09),
         jit=.8, cover=.85, steep=(42., 54.), slabs=(.05, .3), brow=(.4, .9), hinge=(.4, .8), wedges=9, foots=60, look=dict(green=.5, ochre=.45))


@piece
def cliff_wall_e(b, h, t):
    """80 m, the tall face: long slabs, one great gully, hardly a ledge, dark wet curtains."""
    wall(b, 52., 80., (.3, .2, .6, .2, 1.0), [(-7., .07, 2.6, 13., 3., .07, .42, 30.), (13., -.03, 1., 9., .4, .03, .62, 52.)], caves=[(-6., 3.2, 10., 7.), (17., 2., 5., 4.)], butts=[(4., 11., 4.5, 44.)], rim=dict(A=9., w=5., bias=.2, size=3.6), seed=58, h=h or .10, tris=t or 1_700_000,
         lean=(-.01, .035), cover=.45, slabs=(.0, .075), wedges=8, look=dict(wet=.9, mauve=.5, guano=.4), faults=[(-14., .06, 1.8), (9., -.05, -1.8)])


# six more, lighter, so that a mountain side is not the same few walls again: other widths, heights, gullies and buttresses
@piece
def cliff_wall_g(b, h, t):
    """44 m, narrow: a blunt buttress between two wet clefts."""
    wall(b, 42., 44., (.5, .3, .8), [(-13., .10, 2.2, 9., 2., .12, .70, 12.), (12., -.09, 1.6, 9., 1., .09, .75, 16.)], butts=[(0., 10., 5., 36.)], rim=dict(A=5., bias=.2), seed=211, h=h or .11, tris=t or 900_000, cover=.7, steep=(46., 58.), slabs=(.0, .12), look=dict(green=.4, wet=.7), faults=[(5., .07, 1.3)])


@piece
def cliff_wall_h(b, h, t):
    """48 m and 70 wide: a long face with a grassy bench half way and a broken top."""
    wall(b, 70., 48., (.3, 1.2, .5), [(-24., -.06, 1.4, 9., .8, .08, .8, 22.), (-3., .09, 2.8, 12., 2.6, .13, .7, 14.), (21., -.03, 1., 8., .4, .05, .9, 28.)], rim=dict(A=7., bias=.1), seed=223, h=h or .115, tris=t or 1_000_000, depth=36., cover=.9, steep=(50., 61.), rough=1.8, slabs=(.02, .16), brow=(.6, 1.2), look=dict(green=.5, pale=.5),
         faults=[(-14., .08, -1.5), (12., -.06, 1.5)])


@piece
def cliff_wall_i(b, h, t):
    """58 m, narrow and sheer: one slab, a chimney down its left side."""
    wall(b, 40., 58., (.2, .3, .2), [(-10., .03, 1.8, 11., 1.2, .05, .30, 6.), (14., .06, .8, 7., .4, .05, .9, 40.)], rim=dict(A=4., bias=.3), seed=239, h=h or .11, tris=t or 900_000, lean=(-.02, .03), cover=.4, slabs=(-.02, .06), look=dict(pale=.35, mauve=.55, wet=.5), faults=[(3., -.07, 1.6)])


@piece
def cliff_wall_j(b, h, t):
    """70 m, 62 wide: three ribs with deep shaded gullies between them, turf on every step."""
    wall(b, 62., 70., (.5, .6, 1.0, .4), [(-19., .05, 3., 13., 3., .11, .55, 14.), (2., -.06, 3.2, 14., 2.8, .12, .5, 10.), (22., .03, 1.6, 10., 1.4, .07, .75, 26.)], butts=[(-9., 7., 4., 60.), (12., 8., 5., 48.)], rim=dict(A=8., w=5., bias=.1, size=3.6), seed=251, h=h or .125, tris=t or 1_050_000, depth=40., most=31., cover=.85, steep=(52., 62.),
         rough=1.7, slabs=(.0, .12), look=dict(green=.5, wet=.6, ochre=.35))


@piece
def cliff_wall_k(b, h, t):
    """38 m, 46 wide: jointed and shattered, blocks below."""
    wall(b, 46., 38., (.9, .5), [(8., .12, 2.6, 10., 2.2, .18, .6, 9.), (-14., -.05, 1., 7., .5, .07, .9, 20.)], butts=[(-4., 8., 3.5, 24.)], rim=dict(A=6., bias=.0), seed=263, h=h or .10, tris=t or 900_000, lean=(.0, .08), jit=.8, cover=.8, steep=(44., 56.), slabs=(.04, .26), brow=(.4, .9), wedges=8, foots=30, look=dict(green=.45, ochre=.45),
         faults=[(0., .1, -1.4)])


@piece
def cliff_wall_l(b, h, t):
    """52 m, 54 wide: hollowed in the middle, its two shoulders stand forward."""
    wall(b, 54., 52., (.4, .7, .5), [(-2., .04, 2., 16., 3.4, .10, .45, 8.), (-21., -.05, .9, 8., .5, .06, .9, 30.)], butts=[(-15., 9., 5., 46.), (17., 10., 5., 40.)], rim=dict(A=7., bias=.2, size=3.), seed=277, h=h or .115, tris=t or 950_000, cover=.65, steep=(48., 60.), slabs=(.0, .14), look=dict(green=.4, mauve=.4, pale=.45),
         faults=[(9., -.08, 1.5)])


def band(b, W, top, seed, h, t, n=2, depth=16., **k):
    """A low ledge of one or two flows on a hillside: the strata of the land coming out; both ends run down into the slope."""
    rng = np.random.default_rng(seed)
    sets = ["Jointed", "Ledge", "Block"]
    lo = lambda x: (top + 2.) * ss(W / 2 - .30 * W, W / 2 - 1., (x + .06 * W * torch.sin(x * .3)).abs())
    q = dict(dict(cover=.85, steep=(44., 56.), slabs=(.0, .16), brow=(.4, 1.), hinge=(.55, .95), widths=(3., 9.), wedges=8, crest=.35, land=.16, notch=0., most=6., face=(3., 9.), step=(.4, 1.6), foots=46, foot_y=(-4.5, 1.),
              look=dict(guano=.05, green=.5, pale=.5, orange=.12), rim=dict(A=2.6, w=2., bias=.25, size=1.3, f=.16, wob=1.)), **k)
    wall(b, W, top, (), seed=seed, h=h, tris=t, depth=depth, tide=False, low=lo, end=(.5, .1, .5, .6), flows=thin(top + 3, n, rng, sets, .3), **q)


@piece
def band_a(b, h, t):
    """46 m long, 6 m high."""
    band(b, 46., 6., 811, h or .055, t or 900_000, gullies=[(-6., .1, .8, 3., .4, .3, .8, 3.)])


@piece
def band_b(b, h, t):
    """58 m long, 9 m high, two flows with a grass shelf between."""
    band(b, 58., 9., 822, h or .065, t or 1_100_000, n=3, depth=18., most=8., gullies=[(9., -.1, 1., 4.5, .6, .3, .9, 4.), (-14., .1, .6, 3., .3, .3, .9, 5.)])


@piece
def band_c(b, h, t):
    """32 m long, 4 m high, broken."""
    band(b, 32., 4., 833, h or .045, t or 700_000, n=1, depth=13., wedges=10, most=4.5, foots=60)


@piece
def cliff_wall_f(b, h, t):
    """76 m, broken above: a leaning shoulder of grass on one side, a deep chimney, a buttress that stops halfway."""
    wall(b, 60., 76., (.5, .8, .3, 1.4, .4), [(17., -.06, 1.8, 10., 2., .06, .50, 40.), (-20., .10, .8, 12., .4, .05, .95, 44.), (1., .03, .6, 7., .3, .03, .7, 58.)], caves=[(16., 2.4, 8., 6.), (-9., 1.6, 4., 4.)], butts=[(-6., 13., 3.5, 38.)], rim=dict(A=7., w=5., bias=.2, size=3.4), seed=139, h=h or .10, tris=t or 1_700_000,
         depth=30., lean=(-.02, .05), cover=.75, steep=(46., 57.), rough=1.6, slabs=(.0, .11), brow=(.35, .9), hinge=(.5, .9), wedges=9, saddle=.4, look=dict(wet=.6, mauve=.35, guano=.45, green=.45), faults=[(8., .08, -2.2), (-24., -.05, 1.8)])


def low_cliff(b, W, top, seed, h, t, **k):
    """A low rocky shore: one or two flows over the sea, half of it fallen."""
    rng = np.random.default_rng(seed)
    wall(b, W, top, (), seed=seed, h=h, tris=t, depth=22., most=11., flows=thin(top + 4., 2, rng, ["Jointed", "Ledge", "Block"], .35), crest=.7, land=.16, notch=2., face=(3., 10.), step=(.6, 2.4), cover=.85, steep=(44., 56.), slabs=(.03, .32), brow=(.5, 1.2), hinge=(.4, .85), widths=(3., 11.), wedges=9, foots=60,
         rim=dict(A=3.2, w=2.4, bias=.25, size=1.7), end=(.8, .12, .5, .6), look=dict(green=.5, ochre=.4, pale=.45), **k)


@piece
def cliff_low_a(b, h, t):
    """58 m long, 16 m high, with a geo."""
    low_cliff(b, 58., 16., 866, h or .065, t or 1_200_000, gullies=[(-11., .1, 1.6, 6., 3., .3, .9, 6.), (13., -.1, .8, 5., .5, .2, .9, 7.)], caves=[(-11., 1.6, 3.5, 4.)])


@piece
def cliff_low_b(b, h, t):
    """54 m long, 11 m high."""
    low_cliff(b, 54., 11., 877, h or .06, t or 1_100_000, gullies=[(6., .12, 1., 5., 1., .3, .9, 4.)])


def tail(b, side, seed, h, t):
    """46 m: where a wall ends. 35 m high at one side, down to nothing at the other."""
    lo = lambda x: 40. * ss(-9., 23., side * x + 2.5 * torch.sin(x * .31 + seed)) ** 1.25
    wall(b, 48., 35., (.5, .6), [(side * -6., side * .1, 1.2, 9., 1., .1, .8, 14.)], caves=[], rim=dict(A=5., bias=.2), seed=seed, h=h or .075, tris=t or 1_300_000, cover=.9, steep=(48., 58.), rough=1.6, slabs=(.03, .2), brow=(.5, 1.), hinge=(.4, .8), foots=40, low=lo, look=dict(green=.5, pale=.45))


@piece
def cliff_end_r(b, h, t):
    """35 m on its left (seen from the sea), running out on its right."""
    tail(b, 1, 844, h, t)


@piece
def cliff_end_l(b, h, t):
    """The other hand of cliff_end_r."""
    tail(b, -1, 855, h, t)


def spur(top, az=-90., r=0.):
    """The two planes every wall has at its ends (erode.Face: end), for a face that looks to az and stands r metres out."""
    z = .72 * top
    return [(az, np.degrees(np.arctan(1 / .085)), 0., r - .8), (az, np.degrees(np.arctan(1 / .635)), z, r - .8 - .085 * z)]


# ------------------------------------------------------------------------------------------------ joins: corners, nose, gullies
def shaped(b, ring, top, back, seed, h, tris, land_dir=None, look=None, crest=1.6, cover=.6, face=(5., 13.), step=(.7, 2.6), lean=(-.01, .05), foot=1., slope=(.4, .85), rise=2.6, jit=.5, foots=0, swap=None, green=.5, keep=None, back_y=None, closed=False, topfn=None, pad=6., sods=None, tide=True, fstep=(.25, .8),
           zmin=-4.5, tuff=1., win=None, cut=None, cap=1., skirt=0., dens=1., flows=None, prism=None, warp=(.45, .05), bare=.5, rim=None, planes=(), steep=(38., 50.), rough=1., buried=None, blocky=(.16, .24)):
    """Any outline (n, 2) counter-clockwise raised to `top` through the shared pile."""
    rng = np.random.default_rng(seed)
    fl = flows or pile(top, back, tuff=tuff, swap=swap)
    m = X.clean(X.ragged(np.array(ring, float), rng, face, step, keep=keep))
    rings, sh = R.stackup(m, fl, rng, back=back_y, lean=lean, jit=jit, fstep=fstep, dirs=R.landward(*land_dir) if land_dir else None)
    base = topfn or (lambda x, y, K: top + crest * (K.N.fbm(V(x * .035, y * .035, 1.7), 2, 74) * 2.4 + K.N.fbm(V(x * .09, y * .09, 4.4), 3, 72) * 1.1))
    K = R.Rock(rings, sh, fl, seed, win=win, warp=warp, foot=foot, topfn=base, closed=closed, cut=cut, prism=prism, fall=rim, planes=erode.Planes(planes) if len(planes) else None, blocky=blocky)
    a = np.concatenate(rings)
    z1 = float(K.smooth[-1].max()) + 2.5
    b.rock(K, (*(a.min(0) - pad), zmin), (*(a.max(0) + (pad if back_y is None else np.array([pad, 1.5]))), z1), h, tris, dict(look or {}, tide=tide), buried=buried)
    zt = 9. if tide else .5
    if prism:
        zt = fl[prism["flow"]]["top"] * .92
    b.turf(K, "ledge", dens, green=green, cover=cover, steep=steep, rough=rough, skirt=skirt, back_y=back_y, zmin=zt, bare=bare, rise=min(rise, 1.2), crest=(lambda x, y: base(x, y, K) - 2.5) if cap >= .9 else None)
    if foots:
        blocks(b, a[:, 0].max() - a[:, 0].min(), foots, rng, dict(look or {}, tide=tide))
    return K


def ends(z0, x_edges):
    """1 inside, 0 near the edges x where another piece joins on."""
    def f(x, y):
        w = 1.
        for e in x_edges:
            w = w * ss(2., 9., (x - e).abs())
        return w
    return f


@piece
def cliff_corner_a(b, h, t):
    """53 m, an outward corner: the coast turns 90 degrees. Joins a wall on its left (x = -16) and one on its back (y = +36, facing +x)."""
    r = [(-16, 0), (10, 0), (16, 6), (16, 36), (-4, 36), (-4, 20), (-16, 20)]
    shaped(b, r, 53., (1.2, .8, 2.0), 71, h or .09, t or 1_450_000, planes=spur(53.) + spur(53., 0., 16.) + [(-42., 58., 30., 8.)], buried=34., win=lambda x, y: ss(2., 9., x + 16) * ss(2., 9., 36 - y), topfn=lambda x, y, K: 53. + .30 * torch.minimum(y.clamp(min=0), (16 - x).clamp(min=0)).clamp(0, 16) + 3. * K.N.fbm(V(x * .06, y * .06, 2.), 3, 72),
           keep=lambda a, b_: a[0] <= -3.9 and b_[0] <= -3.9 and max(a[1], b_[1]) > 19, foots=10,
           rim=fall(A=7., w=5., bias=.15, win=lambda x, y: (x > -9) * (y < 29), sh=[(-38., 17.5, 38., 1.2)]))


@piece
def cliff_nose_a(b, h, t):
    """35 m, the nose of a headland: rock on three sides, 34 m wide, runs back 40 m. Ends a wall without showing a cut face."""
    r = [(-17, 40), (-17, 12), (-9, 1), (4, -2), (14, 5), (17, 16), (17, 40)]
    shaped(b, r, 35., (2.4, 1.2), 83, h or .085, t or 1_450_000, planes=[(-98., 64., 11., 1.), (-28., 71., 17., 13.), (207., 73., 17., 13.), (-60., 52., 24., 1.)], win=lambda x, y: ss(2., 9., 40 - y), topfn=lambda x, y, K: 24. + 11. * ss(-4., 32., y) + (2.6 * K.N.fbm(V(x * .06, y * .06, 2.), 3, 72)) * ss(2., 9., 40 - y) - .012 * x * x, keep=lambda a, b_: a[1] > 39 and b_[1] > 39, cover=.8, slope=(.5, .95), rise=3.4, foots=26, rim=fall(A=6., bias=.2, win=lambda x, y: 1. * (y < 32), sh=[(-100., 1.5, 19., .9)]))


@piece
def cliff_gully_a(b, h, t):
    """A narrow cleft 13 m wide to set between two walls: dark, wet, choked with blocks; hides the join. 62 m at the sides."""
    r = [(-6.5, 0), (-3.2, .8), (-1.6, 9.5), (.9, 10.2), (2.6, .4), (6.5, 0), (6.5, 20), (-6.5, 20)]
    shaped(b, r, 62., (.5, .6, .8, .8), 91, h or .07, t or 1_300_000, land_dir=(13., 20., .0), face=(3., 7.), step=(.4, 1.2), planes=spur(62.), look=dict(wet=1.1, green=.65, pale=.2), win=lambda x, y: ss(1., 4., 6.5 - x.abs()), topfn=lambda x, y, K: 62. + .3 * y.clamp(0, 16) - 7. * torch.exp(-((x + .5) / 2.6) ** 2) * ss(17., 6., y), keep=lambda a, b_: a[1] > 19 and b_[1] > 19, back_y=20., foots=10, skirt=6.)


@piece
def cliff_gully_b(b, h, t):
    """A broad grassy chute 18 m wide between two walls (35 m): the way down to the shore."""
    r = [(-9, 0), (-6, .5), (-4.6, 7), (-1.5, 13), (2.2, 13.5), (5.4, 6), (6.4, .3), (9, 0), (9, 20), (-9, 20)]
    shaped(b, r, 35., (.8, 1.0), 97, h or .07, t or 1_300_000, land_dir=(18., 20., .0), face=(3., 7.), step=(.4, 1.4), planes=spur(35.), steep=(48., 58.), rough=1.6, look=dict(green=.7), win=lambda x, y: ss(1., 4., 9 - x.abs()), topfn=lambda x, y, K: 35. + .3 * y.clamp(0, 16) - (26. - 1.35 * y).clamp(min=0) * torch.exp(-((x - .3) / 4.6) ** 4) + 1.2 * K.N.fbm(V(x * .12, y * .12, 2.), 3, 72), keep=lambda a, b_: a[1] > 19 and b_[1] > 19, back_y=20., foots=12, skirt=6., cover=.95, slope=(.7, 1.1), rise=6.)


# ------------------------------------------------------------------------------------------------ stacks
def blob(a, bb, n, rng, p=2.6, rough=.12, turn=0.):
    """An angular closed outline of n corners inside a (rounded) box of half sizes a, bb."""
    t = np.sort((np.arange(n) + rng.uniform(-.3, .3, n)) / n * 2 * np.pi)
    r = (np.abs(np.cos(t) / a) ** p + np.abs(np.sin(t) / bb) ** p) ** (-1 / p) * (1 + rng.normal(size=n) * rough)
    q = np.stack([np.cos(t) * r, np.sin(t) * r], 1)
    c, s_ = np.cos(turn), np.sin(turn)
    return q @ np.array([[c, s_], [-s_, c]])


def stack(b, top, a, bb, back, seed, h, tris, tilt=(.25, 0.), n=9, turn=0., foot=1.1, lean=(.02, .08), capr=1.4, dome=0., rim=None, **k):
    rng = np.random.default_rng(seed)
    r = blob(a, bb, n, rng, turn=turn)
    tf = lambda x, y, K: top + tilt[0] * x + tilt[1] * y - dome * (x * x + y * y) / max(a, bb) + capr * (K.N.fbm(V(x * .06, y * .06, 1.7), 2, 74) * 1.8 + K.N.fbm(V(x * .16, y * .16, 4.4), 3, 72))
    k = dict(dict(fstep=(.10, .40), jit=.28, cover=.45, rise=1.8, slope=(.4, .8), foots=8, face=(4., 9.), step=(.5, 2.)), **k)
    return shaped(b, r, top, back, seed, h, tris, lean=lean, foot=foot, closed=True, topfn=k.pop("topfn", tf), rim=fall(**(rim or {})), **k)


@piece
def sea_stack_a(b, h, t):
    """27 m, a broad block with one long grass roof tilted towards the land (the outer Drangar)."""
    stack(b, 29., 15., 10., (1.4,), 101, h or .065, t or 1_500_000, tilt=(.30, .08), n=8, rim=dict(A=4., w=3.5, bias=.1, size=2.4), planes=[(188., 40., 17., 6.), (-84., 80., 12., 8.5), (100., 74., 12., 8.), (14., 94., 12., 12.5), (-150., 62., 12., 11.)], cover=.8, steep=(44., 55.), look=dict(guano=.4, green=.5, gold=.6))


@piece
def sea_stack_b(b, h, t):
    """38 m, a blade (Reynisdrangar): two great fractures meet in a ragged edge that rises to one end."""
    stack(b, 40., 11.5, 8.5, (.5, .4, .4), 112, h or .065, t or 1_500_000, tilt=(.0, .0), n=8, lean=(.0, .05), swap={0: "Block", 3: "Ledge"}, rim=dict(A=5., w=3., bias=.2, size=2.4, wob=2.4), planes=[(8., 80., 19., 7.), (176., 62., 20., 6.), (96., 80., 18., 5.6), (-82., 75., 18., 5.4), (-140., 66., 22., 6.5)], cap=.4, cover=.3, look=dict(guano=.55, ochre=.5, gold=.95, cap=.5))


@piece
def sea_stack_c(b, h, t):
    """53 m, tall, leaning out to sea, its landward corner gone (Risin)."""
    stack(b, 55., 14., 11., (.7, .4, .6), 123, h or .075, t or 1_450_000, tilt=(.42, -.10), n=9, lean=(.0, .05), rim=dict(A=6., w=4., bias=.1, size=2.8), planes=[(204., 66., 34., 7.), (178., 82., 20., 10.5), (-62., 81., 26., 9.), (88., 80., 26., 8.5), (6., 95., 26., 11.), (212., 38., 47., 2.)], look=dict(guano=.6, mauve=.45, gold=.65))


@piece
def sea_stack_d(b, h, t):
    """72 m, the witch (Kellingin): a long wall of rock whose back climbs to a narrow leaning peak, with a lower head at its foot."""
    stack(b, 74., 21., 11., (.8, .4, .6, .6, .4), 134, h or .095, t or 1_700_000, tilt=(.1, .05), n=10, lean=(.0, .05), face=(5., 12.), step=(.6, 2.4), rim=dict(A=8., w=4., bias=.2, size=3.4, wob=3.4, sh=[(180., 10., 34., .5)]), planes=[(182., 55., 42., 4.), (4., 84., 36., 15.5), (92., 79., 34., 7.6), (-88., 77., 34., 7.4), (-130., 68., 44., 7.), (60., 72., 56., 9.)], cap=.4, cover=.4, look=dict(guano=.5, wet=.6, gold=.7, cap=.5))


@piece
def sea_stack_e(b, h, t):
    """102 m, the landmark (Stac Lee): a blunt leaning wedge, sheer on one side, its broad slanting back white with gannets."""
    stack(b, 104., 34., 23., (1.0, .5, .6, .8, .4, .5, .4), 157, h or .125, t or 1_900_000, tilt=(.16, .10), n=11, lean=(.0, .045), face=(6., 17.), step=(1., 4.), rim=dict(A=9., w=6., bias=.1, size=4.6, wob=5.), planes=[(184., 60., 58., 16.), (2., 93., 50., 28.), (88., 77., 50., 17.5), (-86., 74., 50., 17.), (-140., 64., 62., 17.), (40., 70., 84., 20.), (190., 32., 97., -4.)], look=dict(guano=1.0, pale=.4, wet=.6, gold=.35, cap=.8), cap=.35, cover=.25, capr=2.0, foots=8)


@piece
def sea_arch(b, h, t):
    """64 m, Drangarnir: one wedge of rock, its whole back a single grass slope, with the sea running through its foot."""
    rng = np.random.default_rng(166)
    r = np.array([(-33, -4.5), (-22, -8), (-6, -8.8), (10, -9.2), (24, -8.4), (31, -4), (32.5, 3), (25, 8), (8, 9), (-10, 8), (-26, 6.2), (-33.5, 1.)])
    hole = np.array([(-15.2, -9.), (-3.6, -9.), (-3.2, 4.), (-3.9, 9.2), (-5.2, 13.0), (-7.4, 15.6), (-11.0, 15.0), (-13.2, 11.2), (-14.6, 6.), (-15.4, 0.)])
    hole = X.clean(X.ragged(hole, rng, (2., 4.5), (.3, .9)))
    O = X.Outline([hole], [np.stack([rng.normal(size=len(hole)) * .03, rng.normal(size=len(hole)) * .03], 1)])

    def cut(p, x, y, z, K):
        d, u, _ = O(x, z, y, torch.zeros(len(x), device=DEV))
        return -d - R.relief("Ledge", torch.stack([u, y], 1) + 2.) * 1.0
    tf = lambda x, y, K: 40. + .62 * x + .006 * x * x - .012 * (x - 18).clamp(min=0) ** 2 - .035 * y * y + 2.6 * K.N.fbm(V(x * .07, y * .07, 2.), 3, 72)
    shaped(b, r, 80., (1.2, .5, .9, .5, .6), 166, h or .085, t or 1_750_000, lean=(.02, .07), foot=1.4, closed=True, topfn=tf, cut=cut, cover=.35, rise=1.6, foots=6, face=(5., 12.), step=(.8, 3.4), look=dict(guano=.45, green=.45), bare=.35,
           rim=fall(A=6., w=2.8, bias=.12, size=2.4, wob=2.8, sh=[(0., 24., 50., 1.7), (180., 25., 17., .8)]))


# ------------------------------------------------------------------------------------------------ crags on land
def thin(top, n, rng, sets, tuff=.4):
    """A small pile of its own: n flows up to top."""
    z = np.sort(np.concatenate([np.cumsum(rng.uniform(.7, 1.3, n))]))
    z = z / z[-1] * top
    out = []
    for i, q in enumerate(z):
        s = sets[i % len(sets)]
        out.append(dict(set=s, top=float(q), tone=rng.uniform(.95, 1.15), mauve=rng.uniform(0, .4), back=0. if i == 0 else rng.uniform(.3, 1.), panels=dict(width=(.7, 2.4), tall=(.8, 3.5), depth=.42, quiet=.4, height=float(top / n))))
        if i < n - 1 and tuff:
            out.append(dict(set="Tuff", kind="tuff", top=float(q), thick=tuff, **{"in": .4}))
    return out


def crag(b, top, a, bb, seed, h, tris, n, sets, tilt=(.2, .1), turn=0., foots=0, **k):
    rng = np.random.default_rng(seed)
    r = blob(a, bb, 8, rng, turn=turn)
    tf = lambda x, y, K: top + tilt[0] * x + tilt[1] * y + .6 * K.N.fbm(V(x * .16, y * .16, 4.4), 3, 72)
    K = shaped(b, r, top, (), seed, h, tris, flows=thin(top + 3, n, rng, sets), lean=(.0, .08), foot=0., closed=True, topfn=tf, tide=False, zmin=-1.5, face=(2.5, 6.), step=(.3, 1.3), cover=.75, rise=1.2, look=dict(dict(guano=.1, green=.5, pale=.5, orange=.12), **k.pop("look", {})), warp=(.3, .05), pad=3., jit=.35, rim=fall(**dict(dict(A=3., w=2., bias=.2, size=1.35, f=.16, wob=1.), **k.pop('rim', {}))), **k)
    from make import rotm
    it = []
    for _ in range(foots):
        an, s = rng.uniform(0, 2 * np.pi), .4 + 1.8 * rng.random() ** 2.5
        q = np.array([np.cos(an) * (a + 1.2), np.sin(an) * (bb + 1.2)]) * rng.uniform(.95, 1.5)
        it.append((rng.choice(list("KAC"), p=[.8, .1, .1]), int(rng.integers(6)), 12000 if s > 1.2 else 3000, (*q, .0), s, rotm(rng, .4), np.array([1, rng.uniform(.75, 1.1), rng.uniform(.7, 1.1)]), .25))
    if it:
        b.stones(it, dict(green=.45, pale=.45))
    return K


@piece
def crag_a(b, h, t):
    """12 m, a broken buttress with a grass shelf."""
    crag(b, 12., 7., 5.5, 201, h or .04, t or 900_000, 3, ["Jointed", "Ledge"], foots=40, tilt=(.12, .22), planes=[(196., 58., 7., 4.), (-82., 76., 6., 4.6), (88., 58., 8., 3.6), (12., 80., 6., 6.)])


@piece
def crag_b(b, h, t):
    """17 m, a tall narrow buttress."""
    crag(b, 17., 5.6, 4.6, 212, h or .04, t or 1_000_000, 3, ["Jointed", "Ledge", "Block"], foots=36, tilt=(-.3, .15), rim=dict(A=4.), planes=[(8., 62., 10., 3.6), (172., 84., 8., 4.8), (-85., 77., 8., 3.8), (95., 66., 10., 3.), (-40., 66., 11., 4.)])


@piece
def crag_d(b, h, t):
    """7 m, a long low scarp."""
    crag(b, 6.5, 11., 4.2, 234, h or .036, t or 900_000, 2, ["Ledge", "Jointed"], foots=50, tilt=(.04, .16), rim=dict(A=2.4), planes=[(-92., 74., 3., 3.4), (90., 40., 5., 1.), (184., 50., 3., 7.5), (-4., 56., 3., 8.)])


# ------------------------------------------------------------------------------------------------ columns
def columns(b, ring, top, zc, size, seed, h, tris, bend=None, apron=9., jit=.42, tilt=0., tide=True, stub=.45, drum=(1.1, 3.4), rag=.35, **k):
    """Regular columns from below the sea to zc under a hackly upper flow (entablature) to `top`. Columns in front of the face are broken
    off lower and lower: a causeway."""
    rng = np.random.default_rng(seed)
    fl = [dict(set="Dark", top=zc, tone=1.05, mauve=.15, back=0.), dict(set=k.pop("cover_set", "Block"), top=top, tone=.95, mauve=.2, back=-.4, gain=.85, panels=dict(width=(.45, 1.5), tall=(.6, 2.4), depth=.45, quiet=.15, broken=.3))]
    out = np.array(ring, float)
    m = X.clean(X.ragged(out, rng, (3., 8.), (.4, 1.8), keep=k.get("keep")))
    O = X.Outline([m], [np.zeros_like(m)])
    a = m
    lo, hi = a.min(0) - apron - 3, a.max(0) + 3

    def tops(x, y, r):
        d, u, _ = O(T(x), T(y), T(x * 0), T(x * 0))
        d, u = d.cpu().numpy(), u.cpu().numpy()
        t_ = np.full(len(x), 200.)
        n = np.sin(u * .23 + 1.) * .5 + np.sin(u * .61) * .3
        w = apron * (.55 + .45 * n)
        o = d > 0
        # broken lower and lower; steps in clumps
        t_[o] = np.clip(1. - (d / np.maximum(w, .5))[o], 0, 1) ** 1.5 * zc * stub * (1 + .25 * n[o]) + r.normal(size=o.sum()) * .5 - 1.2
        t_[o & (d > w)] = -99
        e = (d <= 0) & (d > -1.1 * size) & (r.random(len(x)) < rag)        # some of the front row have lost their upper part
        t_[e] = r.uniform(.25, .95, e.sum()) * zc
        return np.full(len(x), -50.), t_
    P = X.Prisms(lo, hi, size, jit, rng, tops)
    K = shaped(b, a, top, (), seed, h, tris, flows=fl, prism=dict(flow=0, P=P, bend=bend, drum=drum), keep=lambda p, q: True, tide=tide, foot=0., warp=(.10, .02), pad=apron + 2, **{q: v for q, v in k.items() if q != "keep"})
    return K


@piece
def columnar_wall_a(b, h, t):
    """35 m, a colonnade 25 m tall under a hackly entablature (Svartifoss, Gerduberg, Staffa), stepping down into the sea as a causeway."""
    r = [(-24, 0), (24, 0), (24, 18), (-24, 18)]
    columns(b, r, 35., 25., 1.15, 301, h or .07, t or 1_700_000, keep=lambda a, b_: a[1] > 17 and b_[1] > 17, back_y=18., skirt=6., topfn=lambda x, y, K: 35. + .25 * y.clamp(0, 16) + 2. * ss(24, 15, x.abs()) * K.N.fbm(V(x * .06, y * .06, 2.), 3, 72), look=dict(wet=.4, pale=.35, ochre=.3), foots=14, rim=fall(A=6., w=4., bias=.15, size=2., win=lambda x, y: (np.abs(x) < 19) * (y < 12)))


@piece
def columnar_wall_b(b, h, t):
    """27 m, leaning, sweeping columns (Staffa's Clamshell)."""
    r = [(-22, 1), (-8, -2), (8, 0), (22, 3), (22, 18), (-22, 18)]

    def bend(z):
        q = z / 20.
        return .5 * (z - 18.) - .30 * (z * q - 16.2), .0 * z
    columns(b, r, 27., 18., .95, 312, h or .065, t or 1_700_000, bend=bend, apron=11., keep=lambda a, b_: a[1] > 17 and b_[1] > 17, back_y=18., skirt=6., topfn=lambda x, y, K: 27. + .25 * y.clamp(0, 16) + 2. * ss(22, 14, x.abs()) * K.N.fbm(V(x * .06, y * .06, 2.), 3, 72), look=dict(wet=.5, pale=.3), foots=14, rim=fall(A=5., w=4., bias=.15, size=2., win=lambda x, y: (np.abs(x) < 17) * (y < 12)))


@piece
def crag_c(b, h, t):
    """11 m, a stand of columns on land with a heap of drums below."""
    rng = np.random.default_rng(223)
    r = blob(7., 4.5, 8, rng)
    columns(b, r, 11., 8.2, .72, 223, h or .035, t or 1_000_000, apron=3.4, tide=False, stub=.6, zmin=-1.5, topfn=lambda x, y, K: 11. + .10 * x + .12 * y + .8 * K.N.fbm(V(x * .16, y * .16, 2.), 3, 72), look=dict(green=.5, pale=.45, guano=.1, orange=.12), closed=True, drum=(.8, 2.4), rim=fall(A=2.2, w=1.6, bias=.2, size=1.2, f=.16, wob=.8))


# ------------------------------------------------------------------------------------------------ the shelter
@piece
def rock_shelter(b, h, t):
    """35 m wall on land with a cave worn into the soft band and the rock under it: mouth 17 m wide and 8 m high, 16 m deep, for a 15 m dragon."""
    rng = np.random.default_rng(401)
    ring = X.clean(X.ragged(np.array([(-8.6, -9.), (8.4, -9.), (8.8, 1.), (7.4, 8.), (5., 13.5), (.5, 16.), (-4.6, 14.6), (-7.6, 9.), (-9., 2.)]), rng, (1.8, 4.5), (.25, .9)))
    O = X.Outline([ring], [np.zeros_like(ring)])

    def cut(p, x, y, z, K):
        d, u, _ = O(x, y, z * 0, torch.zeros(len(x), device=DEV))
        # the roof hangs in slabs, lower towards the back; the walls spread upwards a little
        s1 = R.relief("Ledge", torch.stack([x, y], 1) * 1.3 + 5.) * 1.6
        n = K.N.fbm(torch.stack([torch.floor(x / 2.6 + .3 * y), torch.floor(y / 3.1), 0 * x + .5], 1) * .77, 1, 81) * 1.1
        roof = 8.6 - .24 * (y + 1.).clamp(min=0) - .012 * x * x + n - s1
        side = d + R.relief("Block", torch.stack([u, z], 1) + 7.) * 1.2 + .10 * (z - 4.)
        floor = -.9
        return -torch.maximum(torch.maximum(side, z - roof), floor - z)
    K = shaped(b, [(-23, 0), (23, 0), (23, 24), (-23, 24)], 27., (1.6,), 402, h or .07, t or 1_360_000, face=(5., 12.), step=(.6, 2.4), tide=False, foot=0., zmin=-1.5, back_y=24., skirt=6., cut=cut, keep=lambda a, b_: a[1] > 23 and b_[1] > 23, topfn=lambda x, y, K: 27. + .3 * y.clamp(0, 16) + 3. * ss(23, 14, x.abs()) * K.N.fbm(V(x * .06, y * .06, 2.), 3, 72),
               cover=.8, slope=(.5, .9), rise=3., look=dict(green=.55, wet=.55, pale=.4), flows=[dict(q, **({"top": 13.} if q["top"] == 10. else {})) for q in pile(27., (1.6,))], rim=fall(A=6., w=4., bias=.15, win=lambda x, y: (np.abs(x) < 17) * (y < 16)))
    # the floor: trodden grit and dust, turf outside, blocks from the roof along the walls
    ground(b, K, (-24, 24), (-13, 17), lambda x, y: .30 - .75 * ss(-8.5, -13., y) - .6 * ss(18., 24., x.abs()) * ss(2., -3., y) + .13 * K.N.fbm(V(x * .16, y * .16, 9.), 4, 90) * 2 + .035 * (y - 4).clamp(min=0) + .9 * ss(6.2, 10.5, x.abs()) * ss(-3., 3., y) + .55 * ss(9., 16., y), lambda x, y: ss(-4.5, -8.5, y + 1.5 * K.N.fbm(V(x * .3, y * .3, 3.), 3, 91) * 2 - .10 * (x.abs() - 6).clamp(min=0) * 2), inside=lambda x, y: (O(x, y, x * 0, torch.zeros(len(x), device=DEV))[0] < 1.6) | (y < 1.5))
    from make import rotm
    it = []
    for _ in range(150):
        s = .18 + 1.7 * rng.random() ** 3
        x = rng.choice([-1, 1]) * rng.uniform(6.6, 10.8) if rng.random() < .75 else rng.uniform(-6, 6)
        y = rng.uniform(-6, 12.) if abs(x) > 6.5 else rng.uniform(12.2, 15.5)
        if abs(x) > 8.8 and y > 0:
            continue
        it.append((rng.choice(list("KCDE"), p=[.6, .06, .17, .17]), int(rng.integers(7)), 12000 if s > 1.1 else 3000 if s > .5 else 700, (x, y, .25 + .9 * ss_np(6.2, 10.5, abs(x)) * (y > -3) * .8 + (.4 if y > 12 else 0)), s, rotm(rng, .4), np.array([1, rng.uniform(.75, 1.1), rng.uniform(.6, 1.)]), .25))
    b.stones(it, dict(green=.25, pale=.35))


def ss_np(a, b, x):
    t_ = np.clip((x - a) / (b - a), 0, 1)
    return t_ * t_ * (3 - 2 * t_)


def ground(b, K, xr, yr, zf, turf, inside=None, step=.12, scree="Scree", dark=False):
    """An open sheet of ground; turf(x, y) 0..1 picks turf over grit."""
    import sod
    import fast
    from make import NAMES
    xs, ys = np.arange(*xr, step), np.arange(*yr, step)
    x, y = [q.reshape(-1) for q in torch.meshgrid(T(xs), T(ys), indexing="ij")]
    z = zf(x, y) + .035 * K.N.fbm(V(x * 1.6, y * 1.6, 0.), 3, 92) * 2
    tf = turf(x, y)
    z = z + .12 * tf + .10 * tf * K.N.fbm(V(x * 1.1, y * 1.1, 0.), 3, 93) * 2
    P = torch.stack([x, y, z], 1)
    I = np.arange(len(x)).reshape(len(xs), len(ys))
    q = np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 4)
    if inside is not None:
        ok = inside(x, y).cpu().numpy()
        q = q[ok[q].all(1)]
    u, inv = np.unique(q, return_inverse=True)
    P, tf = P[T(u, torch.long)], tf[T(u, torch.long)]
    q = inv.reshape(-1, 4)
    F = T(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), torch.int32).contiguous()
    N = fast.vnormals(P, F)
    fb = lambda s_, o, salt: K.N.fbm(P * s_, o, salt) * 2
    gr = T([.066, .061, .055] if dark else [.088, .078, .066]) * (1 + .3 * fb(.5, 4, 94) + .15 * fb(2.5, 3, 95))[:, None]
    gn = T([.046, .058, .018]) * (1 + .3 * fb(.6, 4, 96))[:, None] * .7 + T([.098, .088, .040]) * .3
    w = tf[F.long()].mean(1) + .12 * fb(1.5, 3, 97)[F[:, 0].long()]
    c = gr * (1 - tf[:, None]) + gn * tf[:, None]
    b.parts.append(dict(P=P, N=N, UV=P[:, :2] + 1., F=F, tint=c.clamp(.01, .5), wet=torch.zeros(len(P), device=DEV), mat=torch.where(w > .5, NAMES.index("Turf"), NAMES.index(scree))))
    S = dict(P=P, F=F, rim=tf * 5, m=tf, over=torch.full_like(tf, -9.), lush=tf, back=torch.full_like(tf, 9.))
    b.plants += [p for p in sod.plants(K, S, b.rng, "ledge", .8) if "edge" not in p[0]]


# ------------------------------------------------------------------------------------------------ shore platforms
def platform(b, ring, tops, back, seed, h, tris, dip=(.0, .02), foot=0., look=None, plants=True):
    rng = np.random.default_rng(seed)
    sets = ["Ledge", "Block", "Ledge", "Jointed", "Ledge", "Block"]
    fl = [dict(set=sets[i % 6], top=z, tone=rng.uniform(.9, 1.1), mauve=rng.uniform(0, .5), back=0. if i == 0 else back[i - 1], wob=.14, gain=.55, panels=dict(width=(.8, 3.), tall=(3., 9.), depth=.4, quiet=.3, broken=0., under=0.)) for i, z in enumerate(tops)]
    a0 = np.array(ring, float)
    m = X.clean(X.ragged(a0, rng, (2.5, 7.), (.5, 2.4), keep=lambda p, q: p[1] > a0[:, 1].max() - .1 and q[1] > a0[:, 1].max() - .1))
    yb = a0[:, 1].max()
    rings, sh = R.stackup(m, fl, rng, lean=(.02, .25), jit=.9, fine=(1.2, 3.6), fstep=(.2, .8), back=yb, dirs=R.landward(np.ptp(a0[:, 0]), yb, .6))

    def pave(x, y, d, base, r, K):
        # a pavement of joint blocks: most stand level, the sea has plucked some out, mostly along the edges of the steps
        h, e = np.full(len(x), -9.), np.full(len(x), 9.)
        for k in range(len(fl)):
            z0 = torch.zeros(len(x), device=DEV)
            dk = K.O(T(x), T(y), z0, torch.full((len(x),), k, device=DEV))[0].cpu().numpy()
            i = ((T(x) - K.glo[0]) / K.gst).clamp(0, K.gn[0] - 1).long() * int(K.gn[1]) + ((T(y) - K.glo[1]) / K.gst).clamp(0, K.gn[1] - 1).long()
            q = dk < 0
            h[q] = K.smooth[k].cpu().numpy()[i.cpu().numpy()][q]
            e = np.where(q, -dk, e)
        n = _n(K, x, y, .11, 5)
        p_ = np.clip(.16 + .75 * n + .35 * np.exp(-e / 1.2), .04, .85)
        dr = np.where(r.random(len(x)) < p_, .14 + .45 * r.random(len(x)) ** 1.6, 0.)
        lift = np.where(dr == 0, (r.random(len(x)) - .5) * .07, 0)
        return np.where(h > -8, h - dr + lift, 200.)
    K = R.Rock(rings, sh, fl, seed, dip=dip, warp=(.30, .03), foot=foot, zmin=-2.2, closed=True, rough=.30, fall=dict(size=1.9, jit=.95, top=pave))
    # pools: hollows worn along the joints of the upper steps, water standing in them
    x, y = torch.meshgrid(T(K.glo[0] + np.arange(K.gn[0]) * K.gst), T(K.glo[1] + np.arange(K.gn[1]) * K.gst), indexing="ij")
    x, y = x.reshape(-1), y.reshape(-1)
    n = K.N.fbm(V(x * .16, y * .24, 5.), 3, 98) * 2 + .25 * K.N.fbm(V(x * .9, y * .9, 6.), 2, 99) * 2
    dp = .75 * ss(.30, .62, n)
    nk = len(fl)
    g = K.C.g.view(nk, -1)
    gs = K.Cs.g.view(nk, -1)
    g -= dp[None]
    gs -= dp[None]
    K.smooth = [q - dp for q in K.smooth]
    a = np.concatenate(rings)
    b.rock(K, (*(a.min(0) - 4), -2.6), (*(a.max(0) + 4), tops[-1] + 2.5), h, tris, dict(dict(tide=True, orange=.25, green=.2, wet=.6, black=.55, bare=1.7), **(look or {})))
    # still water: one level per hollow, just under its lip
    import fast
    from scipy import ndimage as ndi
    from make import NAMES
    M = b.parts[-1]
    P = M["P"].cpu().numpy()
    st = .10
    lo = a.min(0) - 4
    nx, ny = np.ceil((a.max(0) + 4 - lo) / st).astype(int)
    H = np.full(nx * ny, -9., "f4")
    ix = np.clip(((P[:, :2] - lo) / st).astype(int), 0, [nx - 1, ny - 1])
    np.maximum.at(H, ix[:, 0] * ny + ix[:, 1], P[:, 2])
    H = H.reshape(nx, ny)
    hole = H < -8
    H = np.where(hole, ndi.maximum_filter(H, 5), H)
    W_ = fill(H)
    dp_ = W_ - H
    lb, k = ndi.label(dp_ > .004)
    ar = np.bincount(lb.ravel()) * st * st
    mx = ndi.maximum(dp_, lb, np.arange(k + 1))
    lev = ndi.maximum(W_, lb, np.arange(k + 1))
    ok = (ar > .5) & (mx > .10) & (lev > .35)
    ok[0] = False
    mask = ok[lb]
    lv = np.where(mask, lev[lb], -9)
    for _ in range(3):              # under the rock all round, but never out over the lip
        g_ = ndi.maximum_filter(lv, 3)
        new = ~mask & (g_ > -8) & (H > g_ - .004)
        lv = np.where(new, g_, lv)
        mask |= new
    W_ = lv
    I = np.full((nx, ny), -1)
    I[mask] = np.arange(mask.sum())
    q = np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 4)
    q = q[(q >= 0).all(1)]
    if len(q):
        i, j = np.nonzero(mask)
        Pw = T(np.stack([lo[0] + (i + .5) * st, lo[1] + (j + .5) * st, W_[mask] - .012], 1))
        Fw = T(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), torch.int32).contiguous()
        up = torch.zeros_like(Pw)
        up[:, 2] = 1
        b.parts.append(dict(P=Pw, N=up, UV=Pw[:, :2], F=Fw, tint=torch.full_like(Pw, .02), wet=torch.ones(len(Pw), device=DEV), mat=torch.full((len(Fw),), NAMES.index("Pool"), device=DEV)))
    if plants:
        weed(b, K, M, rng)
    return K


def fill(H):
    """Water level of every point: the lowest rim it can run out over (priority flood)."""
    import heapq
    W_ = np.full(H.shape, 1e9, "f4")
    pq = []
    nx, ny = H.shape
    for i in range(nx):
        for j in (0, ny - 1):
            W_[i, j] = H[i, j]; pq.append((float(H[i, j]), i, j))
    for j in range(ny):
        for i in (0, nx - 1):
            W_[i, j] = H[i, j]; pq.append((float(H[i, j]), i, j))
    heapq.heapify(pq)
    while pq:
        w, i, j = heapq.heappop(pq)
        if w > W_[i, j]:
            continue
        for a, c in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < nx and 0 <= c < ny:
                v = max(w, float(H[a, c]))
                if v < W_[a, c]:
                    W_[a, c] = v
                    heapq.heappush(pq, (v, a, c))
    return W_


def weed(b, K, M, rng, dens=1.):
    """Kelp and wrack where the tide leaves them."""
    P, N = M["P"].cpu().numpy(), M["N"].cpu().numpy()
    f = M["F"].cpu().numpy()
    ar = np.linalg.norm(np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]), axis=1) / 2
    c, n = P[f].mean(1), N[f].mean(1)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    pat = K.N.fbm(T(c * .4), 3, 331).cpu().numpy() * 2

    def add(mask, per, names, sc):
        p = ar * mask * per * dens
        i = np.flatnonzero(rng.random(len(p)) < p)
        for j in i:
            b.plants.append((names[rng.integers(len(names))], *np.round(c[j] + n[j] * .01, 3).tolist(), round(rng.uniform(0, 360), 1), round(rng.uniform(*sc), 3), *np.round(n[j], 3).tolist()))
    z = c[:, 2]
    up = n[:, 2]
    add((z > -.2) & (z < 1.15) & (up > .45) & (pat > -.25), 3.2, ["PL_bladderwrack_a", "PL_bladderwrack_b", "PL_bladderwrack_c"], (.8, 1.4))
    add((z > -.8) & (z < .25) & (up > .5) & (pat > -.1), .8, ["PL_kelp_oarweed_a", "PL_kelp_oarweed_b", "PL_kelp_sugar_a", "PL_kelp_sugar_b"], (.8, 1.2))


@piece
def shore_platform_a(b, h, t):
    """44 x 26 m, a wave-cut bench in low steps, with pools."""
    platform(b, [(-21, -9), (-8, -13), (9, -12), (22, -7), (22, 12), (-22, 12)], [.35, .85, 1.35, 1.95, 2.7], (2.6, 3.4, 4.2, 4.), 501, h or .055, t or 1_450_000)


@piece
def shore_platform_b(b, h, t):
    """36 x 20 m, lower and more broken: long blocks between channels."""
    platform(b, [(-17, -7), (-11, -10), (-9.5, -1), (-7.6, -1), (-6, -10.5), (3, -9.5), (4.4, 1), (6.4, 1), (8, -9), (17, -6), (17, 9), (-17, 9)], [.1, .6, 1.2, 1.9], (2.2, 3.4, 4.6), 512, h or .055, t or 1_500_000, dip=(-.02, .03))


# ------------------------------------------------------------------------------------------------ talus
def talus(b, top, W, D, seed, n, lobes=2, grass=.4, tide=False, gully=0.):
    """A scree apron leaning on a cliff at y = 0 and running out to y = -D: fine stuff high up, blocks at the foot, slope near 35 degrees."""
    from make import rotm
    rng = np.random.default_rng(seed)
    b.N = R.Noise(seed)

    class K:
        N = b.N
    ax = np.linspace(-W * .30, W * .30, lobes) + rng.uniform(-W * .05, W * .05, lobes) if lobes > 1 else np.array([rng.uniform(-2, 2)])
    at = rng.uniform(.72, 1., lobes) * top
    at[rng.integers(lobes)] = top

    def zf(x, y):
        # below each cleft a cone at the angle of repose, blunt at its head; between them the apron that lies all along the wall
        x = x + 1.4 * K.N.fbm(V(x * .10, y * .10, 8.), 2, 506) * 2
        y = y + 1.2 * K.N.fbm(V(x * .10, y * .10, 9.), 2, 507) * 2
        L = [t_ - .73 * torch.sqrt(((x - a_).abs() - .9).clamp(min=0) ** 2 * .42 + y * y + .3) for a_, t_ in zip(ax, at)]
        if lobes > 1:
            L.append(top * .55 - .70 * torch.sqrt((x.abs() - W * .36).clamp(min=0) ** 2 * .5 + y * y + .3))
        z = torch.stack(L) / .55
        z = .55 * torch.logsumexp(z, 0)
        z = z + .10 * (2.2 - z).clamp(min=0) ** 1.5       # the foot runs out flatter
        z = z + (.55 * K.N.fbm(V(x * .14, y * .07, 1.), 4, 501) + .20 * K.N.fbm(V(x * .7, y * .35, 2.), 3, 502)) * 2 * ss(-1., 1.5, z)
        if gully:           # a run-out channel between two low levees
            q = x - ax[0] - 1.2 * torch.sin(y * .3)
            z = z + gully * (.45 * torch.exp(-((q.abs() - 2.1) / .8) ** 2) - torch.exp(-(q / 1.2) ** 2)) * ss(0., 3., z)
        return z
    D, W0 = top * 2.05, W
    W1 = 2 * max((np.abs(ax) + 1.5 + at / .73 / .65).max(), W0 * .36 + top * .55 / .5 if lobes > 1 else 0) + 3
    pat = lambda x, y: (K.N.fbm(V(x * .12, y * .09, 4.), 4, 503) * 2)
    turf = lambda x, y: ss(.25, .5, pat(x, y) + (grass - .5)) * ss(.4, 2., zf(x, y))
    ground(b, K, (-W1 / 2, W1 / 2), (-D, 1.4), zf, turf, inside=lambda x, y: zf(x, y) > -.7, step=.15 if W1 < 40 else .20, dark=True)
    it = []
    xs = rng.uniform(-W1 / 2, W1 / 2, n * 12)
    ys = -D * rng.random(n * 12) ** .85
    zs = zf(T(xs), T(ys)).cpu().numpy()
    tu = turf(T(xs), T(ys)).cpu().numpy()
    g = (zf(T(xs), T(ys - .3)).cpu().numpy() - zs) / .3
    k = 0
    grid = {}
    for x, y, z, w in zip(xs, ys, zs, tu):
        if z < -.35 or rng.random() < w * .85:
            continue
        low = np.clip(1 - z / top, 0, 1)
        s = np.exp(rng.normal() * .62) * (.17 + .74 * low ** 2.6)
        if rng.random() < .012 + .03 * low ** 3:
            s *= rng.uniform(2., 3.4)
        s = min(s, 3.4)
        c = (int(x // 1.), int(y // 1.))
        # stones lie against each other but not inside each other
        if any((x - q[0]) ** 2 + (y - q[1]) ** 2 < (.30 * (s + q[2])) ** 2 for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2) for q in grid.get((c[0] + dx, c[1] + dy), ())):
            continue
        grid.setdefault(c, []).append((x, y, s))
        kind = rng.choice(list("DEK"), p=[.4, .3, .3]) if s < .6 else rng.choice(list("KCAB"), p=[.80, .08, .06, .06])
        it.append((kind, int(rng.integers(7)), 12000 if s > 2.0 else 3000 if s > 1.15 else 700 if s > .60 else 220, (x, y, z), s, rotm(rng, .45), np.array([1, rng.uniform(.75, 1.15), rng.uniform(.6, 1.)]), rng.uniform(.18, .38)))
        k += 1
        if k >= n:
            break
    b.stones(it, dict(green=.35, pale=.45, tide=tide))
    print("   stones", len(it))


@piece
def talus_fan_a(b, h, t):
    """24 m wide, 11 m high: two cones run together under a gully."""
    talus(b, 11., 30., 17., 601, 5250, lobes=2, grass=.35, gully=.8)


@piece
def talus_fan_b(b, h, t):
    """16 m wide, 8 m high: one steep cone of coarse blocks."""
    talus(b, 8., 22., 12.5, 612, 3600, lobes=1, grass=.15)


@piece
def talus_fan_c(b, h, t):
    """44 m apron, 9 m high, half grown over: to lie along a wall."""
    talus(b, 9.5, 46., 15., 623, 5600, lobes=4, grass=.62)


# ------------------------------------------------------------------------------------------------ boulders
def polyhedron(rng, size, n=13, skew=.25):
    """Half-spaces of a joint block: three near-square pairs and a few corner breaks."""
    q = []
    A = np.linalg.qr(np.eye(3) + rng.normal(size=(3, 3)) * skew)[0]
    for i in range(3):
        for s_ in (-1, 1):
            v = A[i] * s_ + rng.normal(size=3) * .10
            q.append((v / np.linalg.norm(v), size[i] / 2 * rng.uniform(.92, 1.05)))
    for _ in range(n - 6):
        v = rng.normal(size=3)
        v /= np.linalg.norm(v)
        r = sum(abs(v @ A[i]) * size[i] / 2 for i in range(3))
        q.append((v, r * rng.uniform(.68, .86)))
    return q


BLOCKS = [("Dark", (2., 1.5, 1.2)), ("Ledge", (2., 1.3, .8)), ("Dark", (2., 1.1, 1.0)), ("Dark", (2., 1.7, .7)), ("Ledge", (2., 1.6, 1.5)), ("Dark", (2., .9, .6))]


def broken(part, t, _c={}):
    """Freshly broken basalt block number `part` with about t triangles, 2 m long: P, UV (metres on the rock), F, texture set."""
    from types import SimpleNamespace
    k = part % len(BLOCKS), t
    if k not in _c:
        tex, size = BLOCKS[k[0]]
        q = SimpleNamespace(parts=[], plants=[])
        boulder(q, 900 + k[0], size, .030 if t > 5000 else .05, t, tex=tex, scale=.45, sink=0.)
        M = q.parts[0]
        _c[k] = M["P"].cpu().numpy(), M["UV"].cpu().numpy(), M["F"].cpu().numpy(), tex
    return _c[k]


def rest(P, most=50.):
    """Rotation that lays a body on the face it would lie on: of the hull faces it can stand on, the one with the lowest centre of mass,
    at most `most` degrees from how it was made."""
    from scipy.spatial import ConvexHull
    q = P[np.random.default_rng(1).permutation(len(P))[:6000]]
    H = ConvexHull(q)
    n, d = H.equations[:, :3], H.equations[:, 3]
    v = q[H.simplices]
    ar = np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1) / 2
    ct = v.mean(1)
    com = (ct * (ar * (ct * n).sum(1))[:, None]).sum(0) * .75 / (ar * (ct * n).sum(1)).sum() if True else q.mean(0)
    best, R_ = 1e9, np.eye(3)
    for i in np.argsort(-ar)[:60]:
        if n[i, 2] > -np.cos(np.radians(most)):
            continue
        near = q[(q @ n[i] + d[i]) > -.03 * np.ptp(P, axis=0).max()]       # what touches the ground
        if len(near) < 4:
            continue
        a = np.cross(n[i], [0, 0, -1.])
        s_, c_ = np.linalg.norm(a), -n[i, 2]
        if s_ < 1e-6:
            M = np.eye(3)
        else:
            a = a / s_
            K_ = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
            M = np.eye(3) + s_ * K_ + (1 - c_) * K_ @ K_
        f, c = near @ M.T, M @ com
        lo, hi = f[:, :2].min(0), f[:, :2].max(0)
        m = (hi - lo) * .22
        if (c[:2] < lo + m).any() or (c[:2] > hi - m).any():
            continue
        h = c[2] - f[:, 2].min()
        if h < best:
            best, R_ = h, M
    return R_


def boulder(b, seed, size, h, tris, cuts=(), round_=0., rough=.7, look=None, tex="Dark", scale=.55, moss=False, sink=.12):
    """A block bounded by joint planes with scan relief on each face; cuts: frost splits (normal, offset, gap, slide)."""
    import make
    import skin
    import sod
    import fast
    rng = np.random.default_rng(seed)
    N = R.Noise(seed)
    pl = polyhedron(rng, size, 6 if round_ else int(rng.integers(12, 17)))
    Z = max(size) * 1.1
    kt = T(np.array([v for v, _ in pl]))
    kd = T(np.array([d for _, d in pl]))
    if cuts:
        kt = torch.cat([kt, T(np.array(cuts[0][0], float) / np.linalg.norm(cuts[0][0]))[None]])
        kd = torch.cat([kd, torch.full((1,), 99., device=DEV)])
    # a frame on every joint plane: the scan's cracks in the mesh and in the texture are laid by the same coordinates
    up = torch.where(kt[:, 2:].abs() > .95, T([[0., 1., 0.]]), T([[0., 0., 1.]])).expand_as(kt)
    f1 = torch.cross(up, kt, dim=1)
    f1 = f1 / f1.norm(dim=1, keepdim=True)
    f2 = torch.cross(kt, f1, dim=1)

    def face_uv(p, i):
        return torch.stack([(p * f1[i]).sum(1), (p * f2[i]).sum(1)], 1) + i[:, None] * 1.7

    def solid(p, sh=0.):
        p = p + .10 * torch.stack([N.fbm(p * .5 + 9 * k + sh, 3, 600 + k) for k in range(3)], -1) * 2 * min(1., max(size) / 3)
        s_ = p @ kt.T - kd[None]
        if round_:
            q = p / T(np.array(size) / 2)
            e = ((q.abs() ** 2.6).sum(1) ** (1 / 2.6) - 1) * min(size) / 2 + .12 * N.fbm(p * .8, 3, 610) * 2 * min(size) / 2
            return e - .012 * N.fbm(p * 7., 3, 611)
        d, i = s_.max(1)
        uv = face_uv(p, i)
        r = R.relief(tex, uv / scale) * scale * rough
        # worn corners: the second plane close by means an edge
        t2 = torch.topk(s_, 2, dim=1)[0]
        e = ss(.11, 0., t2[:, 0] - t2[:, 1]) * min(1., max(size) / 2.5) * (.05 + .07 * (N.fbm(p * 2.2, 3, 612) * 2 + .4).clamp(min=0))
        return d - r + e

    def S(p):
        if not cuts:
            return solid(p)
        v, o, gap, sl = cuts[0]
        v = np.array(v, float) / np.linalg.norm(v)
        t = T(v)
        rough_ = .05 * N.fbm(p * 1.4, 4, 620) * 2
        a_ = torch.maximum(solid(p), (p @ t) - o + rough_)
        q = p - T(np.array(sl)) - t * gap
        c_ = torch.maximum(solid(q), o - (q @ t) - (.05 * N.fbm(q * 1.4, 4, 620) * 2))
        return torch.minimum(a_, c_)
    P, Q = X.contour(S, [-Z * 1.15] * 3, [Z * 1.15] * 3, h, log=lambda *a: None)
    F = X.tris(P, Q)
    P, F, _ = X.biggest(P, F, 2 if cuts else 1)
    if len(F) > tris:
        for agg in ((2, 4, 7) if tris > 5000 else (3, 7, 9)):
            if len(F) > tris * 1.1:
                P, F = make.fs.simplify(np.asarray(P, "f4"), np.asarray(F, "i4"), target_reduction=1 - tris / len(F), agg=agg)
        P, F, _ = X.biggest(np.asarray(P, "f4"), np.asarray(F, "i4"), 2 if cuts else 1)
    P0 = T(P)
    P = (P @ rest(P).T).astype("f4") if sink else P.copy()
    P[:, 2] -= np.quantile(P[:, 2], .002) + sink * (P[:, 2].max() - P[:, 2].min())
    P, F = T(P), T(F, torch.int32).contiguous()
    if round_:
        M = sod.planar(P, F, small=.05)
    else:
        q = P0
        if cuts:        # the half that slid keeps its own place in the scan
            v, o, gap, sl = cuts[0]
            far = (P0 @ kt[-1]) > o + gap * .5
            q = torch.where(far[:, None], P0 - T(np.array(sl)) - kt[-1] * gap, P0)
        fl = F.long()
        gn = torch.cross(P0[fl[:, 1]] - P0[fl[:, 0]], P0[fl[:, 2]] - P0[fl[:, 0]], dim=1)
        ar = gn.norm(dim=1) / 2
        gn = gn / (2 * ar[:, None]).clamp(min=1e-12)
        n = skin.smooth(F, fast.vnormals(P0, F), 3)[fl].sum(1)
        n = n / n.norm(dim=1, keepdim=True)
        pp = q + 0.
        s_ = pp @ kt.T - kd[None]
        near = s_[fl].mean(1)
        co = n @ kt.T
        lab = (near * .6 + co * .5 * min(size) / 2).max(1)[1] if not cuts else torch.where(co[:, -1].abs() > .8, len(kt) - 1, (near * .6 + co * .5 * min(size) / 2).max(1)[1])
        ta, tb = skin.adjacency(F, len(P))
        lab = T(skin.settle(lab.cpu().numpy(), ta, tb, ar.cpu().numpy(), .02 * min(size) ** 2), torch.long)
        c_ = (gn * kt[lab]).sum(1).abs()
        lab = torch.where(c_ < .5, (gn @ kt.T).abs().max(1)[1], lab)
        key = F.cpu().numpy().reshape(-1).astype("i8") * 64 + np.repeat(lab.cpu().numpy(), 3)
        u, inv = np.unique(key, return_inverse=True)
        s0, l0 = T(u // 64, torch.long), T(u % 64, torch.long)
        M = dict(P=P[s0], N=fast.vnormals(P, F)[s0], UV=face_uv(q[s0], l0), F=T(inv.reshape(-1, 3), torch.int32).contiguous(), src=s0)
    c, w = skin.paint_stone(P, F, fast.vnormals(P, F), N, T(np.tile(rng.random(3), (len(P), 1))), dict(dict(pale=.5, green=.4), **(look or {})))
    cv = (skin.curvature(P, F, fast.vnormals(P, F), 6) / .02).clamp(-1, 1)
    c = c * (1 + .28 * cv.clamp(min=0) - .4 * (-cv).clamp(min=0))[:, None]
    M["tint"], M["wet"] = c[M["src"]], w[M["src"]]
    M["UV"] = M["UV"] / scale
    M["mat"] = torch.full((len(F),), make.NAMES.index(tex), device=DEV)
    b.parts.append(M)
    if moss:
        class S_:
            pass
        n = M["N"].cpu().numpy()
        p = M["P"].cpu().numpy()
        i = np.flatnonzero((n[:, 2] > .8) & (p[:, 2] > .55 * p[:, 2].max()))
        rng.shuffle(i)
        for j in i[: 9]:
            b.plants.append((["PL_moss_cushion_a", "PL_moss_cushion_c", "PL_woolly_cushion_b", "PL_moss_cushion_b"][rng.integers(4)], *np.round(p[j] - n[j] * .03, 3).tolist(), round(rng.uniform(0, 360), 1), round(rng.uniform(.7, 1.4), 2), *np.round(n[j], 3).tolist()))


def _b(name, doc, **k):
    def f(b, h, t):
        q = dict(k)
        boulder(b, q.pop("seed"), q.pop("size"), h or q.pop("h", max(k["size"]) / 170), t or q.pop("tris", 160_000), **{a: c for a, c in q.items() if a not in ("h", "tris")})
    f.__name__, f.__doc__ = name, doc
    PIECES[name] = f


_b("boulder_angular_a", "0.9 m block", seed=701, size=(.95, .75, .6), tris=60_000, scale=.35)
_b("boulder_angular_b", "1.6 m slab", seed=715, size=(1.7, 1.2, .75), tris=90_000, scale=.45, tex="Ledge")
_b("boulder_angular_c", "3 m block, moss on top", seed=722, size=(3.1, 2.3, 2.0), tris=200_000, scale=1.0, rough=0.8, moss=True, look=dict(green=.55))
_b("boulder_angular_d", "4.8 m, the size of a hut", seed=738, size=(4.9, 3.6, 3.1), tris=320_000, scale=1.25, rough=0.8, moss=True, look=dict(green=.55, pale=.3))
_b("boulder_split_a", "2 m, opened by frost", seed=744, size=(2.2, 1.6, 1.4), tris=150_000, scale=0.7, rough=0.55, cuts=[((1, .25, .08), .1, .16, (.0, .05, -.06))])
_b("boulder_split_b", "3.4 m, split and slid apart", seed=759, size=(3.5, 2.4, 2.1), tris=220_000, scale=1.1, rough=0.8, cuts=[((.9, .5, -.15), -.2, .32, (.05, -.12, -.16))])
_b("boulder_split_c", "4.4 m, a slab fallen from the face of a block", seed=766, size=(4.4, 2.6, 2.6), tris=260_000, scale=1.25, rough=0.8, cuts=[((.2, 1, .12), .35, .28, (.18, .0, -.22))], moss=True)
_b("boulder_sea_a", "1 m, sea-worn", seed=771, size=(1.1, .85, .65), tris=50_000, round_=1., scale=.5, look=dict(tide=True))
_b("boulder_sea_b", "2 m, sea-worn", seed=783, size=(2.2, 1.7, 1.25), tris=90_000, round_=1., scale=.6, look=dict(tide=True))
_b("boulder_sea_c", "3.6 m, sea-worn", seed=794, size=(3.7, 2.7, 2.2), tris=160_000, round_=1., scale=.7, look=dict(tide=True))

"""The forms: macro shape and lava pile of every piece. macro(p, N) is a signed distance (negative in the rock)."""
import numpy as np
import torch

from geo import DEV, V, ss
from paint import Look

F0 = torch.tensor([0.], device=DEV)


def wall(W=50., Hh=60., depth=21., seed=1, but=2.6, lean=-.05, notch=1.6, crest=2.0, top=None):
    """A stretch of sea cliff, x -W/2..W/2, face about y = 0 (looking -y), rock behind it to y = depth."""
    def macro(p, N):
        x, y, z = p[..., 0], p[..., 1], p[..., 2]
        o = seed * 13.7
        # buttresses and gullies: run up the face, wander a little, deeper towards the top
        wx = x + 3.5 * N(V(o, 3.1, z * .035), 5)
        g = N(V(wx * .052 + o, .3, z * .008), 1) * 1.3 + N(V(wx * .13 + o, .3, z * .02), 2) * .55
        gull = -(1 - (N(V(wx * .045 + o + 9, .7, z * .01), 3) * 3.2).abs()).clamp(min=0) ** 2
        face = -but * g - 2.4 * gull * ss(0, Hh * .5, z) * (1 - .6 * ss(Hh * .75, Hh, z)) + .6 * N(V(x * .12, o, z * .10), 4) * 2
        # the pile leans back a little and steps in at the tuff
        face = face - lean * z
        nt = notch * torch.exp(-((z - 2.2) / 1.7) ** 2) * (.5 + 1.2 * ss(-.3, .5, N(V(x * .08, o, 0), 6)))
        face = face + nt
        d = face - y            # > 0 in front of the face
        # crest
        ht = Hh + crest * 2.2 * N(V(x * .05 + o, y * .05, .4), 8) + .30 * (y - 3).clamp(-3, 14)
        d = torch.maximum(d * .93, (z - ht) * .8)
        # ends break back at a slant so neighbours can lap over them; the back is rough and hidden in the hill
        ex = W / 2 + 2.2 * N(V(z * .06, o, x.sign() * 3), 9) * .8 - .12 * (y - 2)
        d = torch.maximum(d, (x.abs() - ex) * .9)
        bk = depth + 1.6 * N(V(x * .09, z * .09, o), 10) * 2
        return torch.maximum(d, y - bk)
    return macro


def pile(z, seed=0, base=-8., step=(-.2, 1.3)):
    """A readable lava pile from a list of (thickness, kind), bottom up."""
    import random
    r = random.Random(seed)
    out, h, bk = [], base, 0.
    for t, k in z:
        q = dict(z0=h, rot=r.uniform(-.6, .6), lx=r.uniform(-.10, .10), ly=r.uniform(-.06, .06), tx=r.uniform(-.08, .08), ty=r.uniform(-.08, .08))
        if k == "tuff":
            q.update(kind="tuff")
        elif k == "col":        # colonnade: regular columns
            q.update(size=r.uniform(.8, 1.05), jit=.55, col=1., cross=r.uniform(1.6, 2.4), alpha=.28)
        elif k == "ent":        # entablature: small, unruly
            q.update(size=r.uniform(.8, 1.1), jit=1., col=.3, cross=r.uniform(1.1, 1.5), alpha=.75, tx=r.uniform(-.4, .4), ty=r.uniform(-.4, .4))
        elif k == "slab":       # platy
            q.update(size=r.uniform(2., 2.8), asp=.8, jit=.95, col=.2, cross=r.uniform(.8, 1.1), alpha=.9)
        else:
            q.update(size=r.uniform(1.5, 2.2), asp=r.uniform(.7, 1.), jit=1., col=.35, cross=r.uniform(1.9, 2.9), alpha=.75)
        if k != 'tuff':
            bk += r.uniform(*step)
            q.update(back=bk, lean=r.uniform(-.03, .05))
        else:
            q.update(back=bk)
        out.append(q)
        h += t
    return out


BIG = [dict(size=8., asp=.55, jit=1., cross=11., alpha=.7, A=.9, rot=.15, tx=.10, ty=.08, col=.4),
       dict(size=3.4, asp=.6, jit=1., cross=4.6, alpha=.75, A=.45, rot=-.25, tx=-.08, ty=.12, col=.4)]


def foot(xs, y=(-6., -1.), z=(-1.2, .8), size=(1.2, 3.6), n=26):
    """Blocks that have come down and lie at the foot."""
    def f(rng, rotm):
        out = []
        for _ in range(n):
            s = size[0] + (size[1] - size[0]) * rng.random() ** 2.2
            out.append(((rng.uniform(*xs), rng.uniform(*y), rng.uniform(*z)), s * np.array([1, rng.uniform(.55, .95), rng.uniform(.5, .9)]), rotm(rng, .3)))
        return out
    return f


PIECES = {}


def piece(f):
    PIECES[f.__name__] = f
    return f


def stack(H, a, b, seed=1, p=2.7, taper=.10, lean=(0., 0.), cap=(0., 0.), notch=1.5, but=1.5, turn=0., waist=0., more=None, top_rough=1.):
    """A sea stack: near-vertical sides, wave-cut notch, a flat top tilted with the flows (cap = slope in x and y)."""
    c, s = np.cos(turn), np.sin(turn)

    def macro(P, N):
        z = P[..., 2]
        x, y = P[..., 0] - lean[0] * z, P[..., 1] - lean[1] * z
        x, y = c * x + s * y, -s * x + c * y
        o = seed * 11.3
        t = (z / H).clamp(-.3, 1.2)
        k = 1 + taper * (.5 - t) * 2 - waist * torch.exp(-((t - .45) / .22) ** 2) + .22 * ss(1., -7., z)
        q = ((x.abs() / a) ** p + (y.abs() / b) ** p + 1e-6) ** (1 / p)
        m = min(a, b)
        d = (q - k) * m
        f = P * torch.tensor([.075, .075, .012], device=DEV) * (14. / max(m, 7.)) ** .5 + o
        d = d + but * (1.5 * N(f, 1) + .8 * N(f * 2.3, 2)) + 1.8 * but * (1 - (N(f * .8 + 5, 3) * 3.4).abs()).clamp(min=0) ** 2 * ss(0, H * .4, z)
        d = d + .7 * N(P * torch.tensor([.1, .1, .12], device=DEV) + o, 4)
        d = d + notch * torch.exp(-((z - 2.4) / 1.8) ** 2) * (.6 + 1.1 * ss(-.3, .5, N(V(P[..., 0] * .07, P[..., 1] * .07, o), 6)))
        ht = H + cap[0] * x + cap[1] * y + top_rough * 1.6 * N(V(P[..., 0] * .07 + o, P[..., 1] * .07, .4), 8)
        d = torch.maximum(d * .9, (z - ht) * .8)
        return more(P, d, N) if more else d
    return macro


@piece
def cliff_wall_a():
    """60 m, the plain Vestmanna face: two tuff bands, colonnade in the middle."""
    z = [(8 + 11, "block"), (1.3, "tuff"), (13, "col"), (7, "ent"), (1.8, "tuff"), (9, "block"), (1.1, "tuff"), (10, "slab"), (60, "col")]
    return dict(crown=(50, 57), lo=(-29, -11, -4), hi=(29, 25, 69.5), macro=wall(seed=1, notch=.5), flows=pile(z, 3), seed=5, dip=(.035, -.02), look=Look(),
                turf=dict(), debris=foot((-24, 24)), hidden=lambda v: (v[:, 1] > 13.) | (v[:, 2] < -3.2), h=.1)


@piece
def _crop():
    """For testing only."""
    d = cliff_wall_a()
    d.update(lo=(-7, -8, 8), hi=(7, 6, 24), h=.1, res=4096, hidden=lambda v: v[:, 1] > 4)
    pass
    return d


def lava(kinds, seed, **k):
    """thickness/kind string: 'b9 t1.2 c14 e6 s8' (block, tuff, column, entablature, slab); starts 9 m under the sea."""
    m = dict(b="block", t="tuff", c="col", e="ent", s="slab")
    return pile([(float(q[1:]), m[q[0]]) for q in kinds.split()], seed, **k)


def hide(y, z=-3.2):
    return lambda v: (v[:, 1] > y) | (v[:, 2] < z)


@piece
def cliff_wall_b():
    """72 m: thick flows with broad grassy benches between them, a gully in the middle."""
    return dict(crown=(62, 69), lo=(-28, -13, -4), hi=(28, 27, 83), macro=wall(W=50, Hh=72, seed=2, but=2.6, lean=-.03, depth=23.), flows=lava("b17 t1.6 b15 t1.2 c14 e6 t1.8 b13 s8 t1 c40", 11, step=(-.1, 1.3)), seed=21,
                dip=(-.045, -.01), look=Look(green=.45, pale=.45), turf=dict(cover=.75), debris=foot((-22, 22), n=22), hidden=hide(15), h=.11)


@piece
def cliff_wall_c():
    """42 m, sheer and undercut: Enniberg's lower wall; bird ledges white with guano under a turf brow."""
    return dict(crown=(33, 40), lo=(-32, -12, -4), hi=(32, 24, 49), macro=wall(W=56, Hh=42, seed=3, but=2., lean=.03, notch=2.6), flows=lava("e14 t1.1 s9 t.9 b10 t1.3 s11 b40", 5, step=(-1.0, .5)), seed=33, dip=(.02, .01),
                look=Look(guano=1.05, pale=.45, ochre=.45), birds=1.0, turf=dict(cover=.45, steep=.62), debris=foot((-27, 27), n=30), hidden=hide(12), h=.1, loss=.55)


@piece
def cliff_wall_d():
    """30 m, low headland: big blocks tumbling off a broken edge, much fallen rock."""
    return dict(crown=(21, 28), lo=(-31, -16, -4), hi=(31, 22, 38), macro=wall(W=54, Hh=30, seed=4, but=3.4, lean=-.16, notch=1.2), flows=lava("b16 t1.4 b12 t1.1 b40", 17, step=(.4, 2.)), seed=44, dip=(-.03, -.03),
                look=Look(pale=.7, green=.5, ochre=.4), turf=dict(cover=.7), debris=foot((-27, 27), y=(-12., -2.), n=70, size=(1., 4.6)), hidden=hide(12), h=.095, loss=.62)


@piece
def cliff_wall_e():
    """80 m, the tall face: Vestmanna's sheer wall, long vertical joints, hardly a ledge, dark wet lines."""
    f = lava("b20 t1.5 c22 e8 b18 t1.2 c40", 23, step=(-.4, .7))
    return dict(crown=(70, 77), lo=(-26, -12, -4), hi=(26, 24, 91), macro=wall(W=44, Hh=80, seed=5, but=3.4, lean=-.035, notch=2.), flows=f, seed=52, dip=(.05, .0), look=Look(mauve=.7, wet=1.3, pale=.55, green=.3),
                turf=dict(cover=.5), debris=foot((-20, 20), n=18), hidden=hide(12), h=.115, facet=.62)


def columns(z, seed):
    f = pile(z, seed, step=(0., .4))
    for q in f:
        if q.get("col") == 1.:
            q.update(size=.95, asp=.87, jit=.42, cross=1.15, alpha=.22, rag=.55, off=.12, clip=.75, lx=q["lx"] * .5, tx=q["tx"] * .4, ty=q["ty"] * .4)
    return f


@piece
def columnar_wall_a():
    """36 m: a colonnade 21 m tall under a hackly entablature (Svartifoss, Gerduberg), its broken columns stepping out into the sea."""
    w = wall(W=44, Hh=34, seed=6, but=1.7, lean=-.02, notch=0., depth=17.)

    def macro(p, N):
        d = w(p, N)
        x, y, z = p[..., 0], p[..., 1], p[..., 2]
        # causeway: stumps of columns, lower and lower outwards
        t = 3.4 + .42 * (y + 1.5) + 2.4 * N(V(x * .10, y * .10, 3.3), 12) - .004 * x * x
        ap = torch.maximum(torch.maximum(z - t, -13. - y + 2 * N(V(x * .1, 0, 1), 13)), x.abs() - 21 + .5 * (-y).clamp(min=0))
        lip = 1.6 * ss(24.5, 27., z)      # the entablature stands out over the columns
        return torch.minimum(d - lip, torch.maximum(ap, y - 6.) * .8)
    fl = columns([(9 + 25., "col"), (8.5, "ent"), (30, "slab")], 7)
    return dict(crown=(28, 33), lo=(-26, -16, -4), hi=(26, 20, 43), macro=macro, flows=fl, panels=[dict(BIG[0], A=.6), dict(BIG[1], A=.35)], facet=.42, seed=61, dip=(.02, 0.), wob=.3, look=Look(pale=.35, dark=.5, ochre=.3, mauve=.35),
                turf=dict(cover=.7), hidden=hide(10), h=.09, chips=.22, relief=.2)


@piece
def columnar_wall_b():
    """40 m: leaning, curving columns (Staffa's Clamshell) round a sea cave."""
    w = wall(W=46, Hh=38, seed=7, but=2.4, lean=.0, notch=.6, depth=19.)

    def macro(p, N):
        x, y, z = p[..., 0], p[..., 1], p[..., 2]
        d = w(p, N) - 1.4 * ss(27, 30., z)
        wx = 4.6 * (1 - (z.clamp(min=0) / 21.) ** 2.2).clamp(min=0) ** .5 + .9 * N(p * .2, 14)
        cave = torch.maximum((x + 6 + .1 * z).abs() - wx, y - 13.)
        d = torch.maximum(d, -torch.maximum(cave, z - 21.))
        t = 2.2 + .35 * (y + 1.) + 2. * N(V(x * .12, y * .12, 3.3), 12)
        ap = torch.maximum(torch.maximum(z - t, -9. - y), torch.maximum(x.abs() - 21, (3.6 - (x + 6).abs())))
        return torch.minimum(d, torch.maximum(ap, y - 5.) * .8)
    fl = columns([(9 + 28., "col"), (40, "ent")], 9)
    fl[0].update(lx=.30, ly=-.05, rot=.2)
    return dict(crown=(32, 37), lo=(-27, -13, -4), hi=(27, 22, 47), macro=macro, flows=fl, panels=[dict(BIG[0], A=.7), dict(BIG[1], A=.35)], facet=.42, seed=71, dip=(-.04, 0.), wob=.3, look=Look(pale=.3, dark=.55, ochre=.45, green=.45),
                turf=dict(cover=.7), hidden=hide(15), h=.095, chips=.22, relief=.2)


def big(k):
    return [dict(BIG[0], size=BIG[0]["size"] * k, cross=BIG[0]["cross"] * k, A=BIG[0]["A"] * k), dict(BIG[1], size=BIG[1]["size"] * k, cross=BIG[1]["cross"] * k, A=BIG[1]["A"] * k)]


@piece
def sea_stack_a():
    """26 m, squat, a thick turf cap."""
    return dict(tris=800_000, crown=(21.5, 25.5), lo=(-14, -13, -7), hi=(14, 13, 33), macro=stack(26, 8.5, 7., seed=1, cap=(.10, .06), but=1.), panels=big(.65), flows=lava("b16 t1.1 c9 b30", 3, base=-9, step=(-.3, .3)), seed=101, dip=(.08, .05),
                look=Look(), turf=dict(cover=.85), hidden=lambda v: v[:, 2] < -5, h=.085)


@piece
def sea_stack_b():
    """46 m, the leaning old woman: slender, split at the foot (Kellingin)."""
    def two(P, d, N):
        x, z = P[..., 0], P[..., 2]
        g = (x - .5 + .9 * N(V(z * .12, 1, 2), 21)).abs() - 1.5 * (1 - (z / 15.).clamp(0, 1)) ** .7
        return torch.maximum(d, torch.where(z < 15., -g, torch.full_like(z, -9)))
    return dict(crown=(42.5, 46), lo=(-14, -12, -7), hi=(15, 12, 53), macro=stack(46, 6.4, 5., seed=2, taper=.30, lean=(.06, -.02), cap=(.25, .1), but=.9, waist=.10, more=two), panels=big(.6), flows=lava("b19 t1 c12 e5 t.9 b40", 8, base=-9, step=(-.25, .3)),
                seed=112, dip=(.06, -.03), look=Look(ochre=.55, pale=.55), turf=dict(cover=.8, zmin=20), hidden=lambda v: v[:, 2] < -5, h=.09)


@piece
def sea_stack_c():
    """64 m: Trollkonufingur's finger; no soil but on its shoulder."""
    return dict(crown=(61, 66), lo=(-17, -16, -7), hi=(17, 16, 72), macro=stack(64, 9., 7.2, seed=3, taper=.26, lean=(-.03, .02), cap=(-.45, .25), but=1.4, waist=.04), panels=big(.75), flows=lava("b22 t1.4 c15 t1.1 b14 e6 t1 c40", 14, base=-9, step=(-.2, .45)),
                seed=123, dip=(-.07, .03), look=Look(mauve=.7), turf=dict(cover=.6, zmin=14), hidden=lambda v: v[:, 2] < -5, h=.105)


@piece
def sea_stack_d():
    """84 m, the giant: broad, blocky, sheer all round, a tilted meadow on top (Risin)."""
    return dict(crown=(77.5, 82.5), lo=(-25, -21, -7), hi=(25, 21, 94), macro=stack(82, 16., 11.5, seed=14, taper=.12, cap=(.14, .10), but=1.7, turn=.3), flows=lava("e22 t1.5 b17 t1.3 c16 e7 t1.6 b16 s40", 19, base=-9, step=(-.5, .6)),
                seed=134, dip=(.10, .07), look=Look(pale=.55, green=.4), turf=dict(cover=.85, zmin=14), hidden=lambda v: v[:, 2] < -5, h=.13)


@piece
def sea_stack_e():
    """110 m, the gannets' rock (Stac Lee): a leaning wedge, white with birds."""
    return dict(crown=(100, 107), lo=(-32, -26, -7), hi=(32, 26, 124), macro=stack(104, 20., 13., seed=9, taper=.16, lean=(.05, .03), cap=(.42, .12), but=2.8, turn=-.2, p=3.2), flows=lava("b26 t1.6 e20 t1.2 b20 c18 t1.4 s16 b60", 27, base=-9, step=(-.4, .8)),
                seed=145, dip=(.14, .05), look=Look(guano=1.15, pale=.42, green=.35, dark=.5, splash=8.), loss=.30, birds=1.1, turf=dict(cover=.35, steep=.75, zmin=45), hidden=lambda v: v[:, 2] < -5, h=.155, facet=.6)


@piece
def sea_arch():
    """Drangarnir: a fin 62 m long with a steep turf roof and a door cut through by the sea."""
    def door(P, d, N):
        x, y, z = P[..., 0], P[..., 1], P[..., 2]
        w = 6.3 * (1 - (z.clamp(min=0) / 25.).clamp(max=1) ** 1.8) ** .6 + 1.3 * N(P * .14, 22) + .6 * N(P * .4, 23) + .5 * ss(3, -3, z)
        x0 = 7.5 + .12 * z + .15 * y
        return torch.maximum(d, -torch.maximum((x - x0).abs() - w, z - 25.))
    return dict(crown=(18, 30), lo=(-38, -15, -7), hi=(36, 15, 58), macro=stack(36, 29., 8.4, seed=6, p=3.4, taper=.08, cap=(-.50, .16), but=1.9, more=door), flows=lava("b18 t1.4 c13 t1.2 b12 t1.1 s40", 31, base=-9, step=(-.5, .5)),
                seed=156, dip=(-.10, .06), look=Look(green=.45), turf=dict(cover=.85, steep=.42, zmin=11), hidden=lambda v: v[:, 2] < -5, h=.105)


def crag(H, a, b, seed, slope=.30, **k):
    """Inland rock: sheer to -y, its back running down into the hill."""
    st = stack(H, a, b, seed=seed, notch=0., **dict(dict(p=3., taper=.12, cap=(.10, -slope), but=.9), **k))

    def macro(P, N):
        return torch.maximum(st(P, N), (P[..., 2] - (H * 1.02 - slope * 1.2 * (P[..., 1] + b * .3).clamp(min=0))) * .8)
    return macro


def crag_look(**k):
    return Look(**dict(dict(sea=-60., splash=3., pale=.75, green=.55, ochre=.35, guano=.35, mscale=.6), **k))


@piece
def crag_a():
    """18 m buttress for the feet of big faces and the fells."""
    return dict(tris=620000, grass_tris=200000, turf_tris=110_000, crown=(11, 16), lo=(-13, -10, -3), hi=(13, 12, 23), macro=crag(18, 8.5, 6.5, 1), flows=lava("b9 t.9 c9 b30", 4, base=-6, step=(-.2, .6)), seed=201, look=crag_look(), turf=dict(cover=.8, zmin=2., thick=(.08, .2)),
                hidden=lambda v: v[:, 2] < -1.5, h=.07, res=8192, tile=2.0, panels=[dict(BIG[0], size=5., cross=7., A=.9), dict(BIG[1], size=2.4, cross=3.2, A=.5)])


@piece
def crag_b():
    """13 m, prow-shaped."""
    return dict(tris=520000, grass_tris=170000, turf_tris=110_000, crown=(9, 13), lo=(-10, -9, -3), hi=(10, 10, 17), tuff_back=.15, loss=.30, macro=crag(13, 5.6, 6., 2, slope=.42, lean=(.05, -.10), taper=.24), flows=lava("e14 t.7 b30", 6, base=-6, step=(-.2, .4)), seed=212, look=crag_look(pale=.85), turf=dict(cover=.75, zmin=1.5, thick=(.08, .2)),
                hidden=lambda v: v[:, 2] < -1.5, h=.055, res=8192, tile=2.0, panels=[dict(BIG[0], size=4., cross=6., A=.8), dict(BIG[1], size=2., cross=2.6, A=.45)])


@piece
def crag_c():
    """9 m, a broken rib of columns."""
    return dict(tris=430000, grass_tris=130000, turf_tris=110_000, crown=(6, 9), lo=(-10, -6, -3), hi=(10, 7, 13), loss=.20, macro=crag(9, 7.4, 4.3, 3, slope=.4, cap=(-.30, -.2), but=.7), flows=columns([(40, "col")], 5), seed=223, look=crag_look(pale=.8, ochre=.5), turf=dict(cover=.7, zmin=1., thick=(.08, .2)),
                hidden=lambda v: v[:, 2] < -1.5, h=.05, grid=.25, res=8192, tile=2.0, chips=.08, panels=[dict(BIG[0], size=4., cross=6., A=.7)])


@piece
def crag_d():
    """6 m tor: two or three great blocks, mossy."""
    return dict(tris=380000, grass_tris=90000, turf_tris=110_000, crown=(4, 6), lo=(-7, -6, -2.5), hi=(7, 6, 9), macro=crag(6, 4.2, 3.6, 4, slope=.2), flows=lava("b40", 2, base=-6), seed=234, look=crag_look(green=.75, pale=.8, mscale=.45), turf=dict(cover=.75, zmin=.5, thick=(.06, .16), width=.6),
                hidden=lambda v: v[:, 2] < -1.2, h=.04, res=4096, tile=1.6, chip=.5, panels=[dict(BIG[0], size=3., cross=3.4, A=.7), dict(BIG[1], size=1.6, cross=2., A=.35)])


def platform(L, B, seed, pools, edge=1.6):
    def macro(P, N):
        x, y, z = P[..., 0], P[..., 1], P[..., 2]
        o = seed * 7.7
        t = 1.55 + .055 * y + 1.0 * N(V(x * .07 + o, y * .07, .2), 31) + .6 * N(V(x * .2 + o, y * .2, .2), 32)
        ch = (1 - (N(V(x * .06 + o, y * .035, 5.), 33) * 4.2).abs()).clamp(min=0)      # surge channels
        t = t - 2.4 * ch ** 3
        for px, py, rx, ry, lv in pools:
            r = (((x - px) / rx) ** 2 + ((y - py) / ry) ** 2 + 1e-6) ** .5 + .7 * N(V(x * .35, y * .35, o), 34)
            t = torch.where(r < 1.5, torch.maximum(t, V(0 * x + lv + .22)[..., 0]), t)
            t = t - ss(1.05, .75, r) * (t - lv + .75 * (1.15 - r).clamp(0, 1))
        q = ((x.abs() / L) ** 3.2 + (y.abs() / B) ** 3.2 + 1e-6) ** (1 / 3.2)
        return torch.maximum(z - t, (q - 1) * B * .7 + 2.2 * N(V(x * .09, y * .09, o), 35) + (z + 1) * .35) * .85
    return macro


POOLS = dict(shore_platform_a=[(-9, 1, 3.4, 2.2, 1.0), (4, -4, 2.6, 1.8, .55), (11, 4, 2.8, 2.4, 1.25), (-2, 7, 1.8, 1.5, 1.5)], shore_platform_b=[(-12, -2, 2.8, 2.0, .7), (0, 3, 4.0, 2.2, 1.2), (12, -3, 2.4, 2.0, .7)])


@piece
def shore_platform_a():
    """44 x 28 m, slabby, stepping down into the sea (its back at +y butts on the cliff's foot)."""
    f = lava("s40", 41, base=-6)
    f[0].update(size=2.2, cross=.62, tx=.05, ty=.03, clip=.45)
    return dict(lo=(-27, -18, -4), hi=(27, 18, 6), macro=platform(22, 14, 1, POOLS["shore_platform_a"]), flows=f, seed=301, dip=(.03, .05), look=Look(splash=2.7, tide=1., pale=.3, green=.5, guano=.5), panels=[], loss=.34, chips=.05, firm=lambda p: .45 + 0 * p[:, 2],
                hidden=lambda v: v[:, 2] < -2.6, h=.075, pools=POOLS["shore_platform_a"], debris=foot((-18, 18), y=(-9, 12), z=(.4, 1.8), n=26, size=(.5, 1.7)))


@piece
def shore_platform_b():
    """50 x 24 m, the cut-off heads of columns (Reynisfjara, the Causeway)."""
    f = columns([(40, "col")], 43)
    f[0].update(size=.85, cross=.5, clip=.6, rag=.5, off=.05)
    return dict(lo=(-30, -16, -4), hi=(30, 16, 6), macro=platform(25, 12, 2, POOLS["shore_platform_b"]), flows=f, seed=312, dip=(-.03, .04), look=Look(splash=2.6, tide=1., pale=.25, green=.4, guano=.5, dark=.5), panels=[], loss=.36, firm=lambda p: .35 + 0 * p[:, 2],
                hidden=lambda v: v[:, 2] < -2.6, h=.075, chips=.2, relief=.2, pools=POOLS["shore_platform_b"], debris=foot((-20, 20), y=(-7, 10), z=(.4, 1.7), n=16, size=(.5, 1.5)))


@piece
def rock_shelter():
    """A cave mouth 15 m wide, 7 m high, 14 m deep, floor nearly level at z = 0.3: a 15 m dragon can lie in it."""
    w = wall(W=40, Hh=19, seed=8, but=1.4, lean=-.03, notch=0., depth=20.)

    def firm(p):
        """The floor, and the opening itself: no block of the brow may reach down into it."""
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        e = ((x.abs() / 9.2) ** 2.6 + (z.clamp(min=0) / 7.8) ** 2.2 + (y / 15.5).clamp(min=0) ** 2.4 + 1e-6) ** (1 / 2.3)
        return torch.maximum(ss(1.6, .7, z) * ss(10., 8.2, x.abs()) * ss(-9, -6.5, y), ss(1.16, 1.02, e) * (.45 + .55 * ss(5.5, 7., z)))

    def macro(p, N):
        x, y, z = p[..., 0], p[..., 1], p[..., 2]
        d = w(p, N)
        dep = (y / 15.5).clamp(min=0) * (1 + .10 * N(V(x * .5, z * .6, 4.), 45))
        e = ((x.abs() / (9.4 + .5 * N(p * .15, 41) * 2 + .8 * N(V(y * .45, z * .3, x.sign() * 3), 46))) ** 2.6 + ((z - .3).clamp(min=0) / (7.8 + 1.4 * N(V(x * .15, y * .15, 2.), 42))) ** 2.2 + dep ** 2.4 + 1e-6) ** (1 / 2.3)
        d = torch.maximum(d, -(e - 1) * 6.)
        fl = z - (.55 + .22 * N(V(x * .22, y * .22, 1.), 43) + .5 * ss(9., 15., y) + .10 * (x.abs() - 7.5).clamp(min=0) ** 2)
        ap = torch.maximum(fl, torch.maximum(x.abs() - 19 + .4 * (-y).clamp(min=0), -7.5 - y + 1.5 * N(V(x * .15, 0, 1), 44)))
        return torch.minimum(d, torch.maximum(ap, y - 18))
    return dict(crown=(15.5, 20.), firm=firm, panels=big(.4), lo=(-27, -11, -3), hi=(27, 24, 29), macro=macro, flows=lava("b11 t.8 b30", 51, base=-3.5, step=(-.8, .2)), seed=401, dip=(.02, .0), look=Look(sea=-40., splash=3., green=.6, pale=.5, guano=.5, wet=1.3), turf=dict(cover=.75, zmin=6.), facing=.58,
                hidden=lambda v: (v[:, 1] > 19) | (v[:, 2] < -1.6), h=.075, loss=.42,
                debris=lambda rng, rotm: [((sx * rng.uniform(10.5, 16.), rng.uniform(-6, 1.), rng.uniform(.2, .8)), rng.uniform(.8, 2.6) * np.array([1, .8, .7]), rotm(rng, .3)) for sx in (-1, 1) for _ in range(11)])


# --- boulders: every one its own form -----------------------------------------------------------
def rock_cut(size, seed, cuts=11, round_=.12, split=0., bias=.72):
    """A block bounded by its joints: a box cut by planes, corners knocked off; split = a frost crack through it."""
    r = np.random.default_rng(seed)
    pl = []
    sz = np.array(size, float) / 2
    for k in range(cuts):
        u = r.normal(size=3) * [1, 1, .8]
        u /= np.linalg.norm(u)
        pl.append((u, (np.abs(u) * sz).sum() * r.uniform(bias - .12, bias + .10)))
    A = np.linalg.qr(np.eye(3) + r.normal(size=(3, 3)) * .10)[0]
    A *= np.sign(np.diag(A))
    su = np.array([.92, .28, .25])
    su /= np.linalg.norm(su)

    def macro(P, N):
        o = seed * 3.1
        q = (P - torch.tensor([0, 0, sz[2] * .66], device=DEV, dtype=torch.float32)) @ torch.tensor(A.T.astype("f4"), device=DEV)
        q = q + size[0] * .022 * torch.stack([N(q * (2. / size[0]) + o, 51), N(q * (2. / size[0]) + o, 52), N(q * (2. / size[0]) + o, 53)], -1)
        d = torch.stack([q[..., i].abs() - sz[i] for i in range(3)] + [q @ torch.tensor(u.astype("f4"), device=DEV) - float(h) for u, h in pl], 0)
        k = max(round_ * size[0], 1e-3)
        d = k * torch.logsumexp(d / k, 0)
        if split:
            s_ = q @ torch.tensor(su.astype("f4"), device=DEV) + size[0] * .10 * N(q * (1.6 / size[0]) + o, 54)
            d = torch.maximum(d, split * (1 + .8 * q[..., 2] / sz[2]).clamp(min=.35) - s_.abs())
        return d
    return macro


def boulder(size, seed, kind="angular", **k):
    m = max(size)
    ms = max(m / 14., .08)
    e = m * .62
    look = dict(sea=-60., splash=3., pale=.72, green=.55, ochre=.18, guano=0., wet=.4, mscale=ms, mauve=.5)
    sp = dict(lo=(-e, -e, -m * .28), hi=(e, e, max(size[2] * 1.0, m * .62)), flows=[dict(z0=-99, kind="plain")], panels=[], seed=seed, h=m / 95., res=4096, tile=min(1.35, max(.8, m * .34)), chip=m * .13, relief=.8, chips=.24, dip=(0, 0), wob=0., grid=m / 36.)
    sp.update(tris=52_000)
    if kind == "sea":
        look.update(sea=-1.0, splash=2.4, pale=.1, green=.35, ochre=.05, tide=.75)
        sp.update(chips=0., relief=.45, macro=rock_cut(size, seed, cuts=16, round_=.075, bias=.66))
    else:
        sp.update(macro=rock_cut(size, seed, cuts=9 if kind == "angular" else 7, round_=.012, split=.022 * m if kind == "split" else 0.))
        if m > 2:
            sp["turf"] = dict(cover=.35, zmin=.3, thick=(.02, .06), width=.5, steep=.85)
            sp.update(grass_len=(.05, .20), dens=260., fat=.5, tris=30_000, turf_tris=3_500, grass_tris=26_000)
    sp["look"] = Look(**look)
    sp.update(k)
    return sp


for _n, _s, _k in (("a", (.9, .7, .6), 1), ("b", (1.7, 1.3, 1.1), 2), ("c", (3.0, 2.2, 1.9), 3), ("d", (5.0, 3.5, 3.1), 4)):
    PIECES["boulder_angular_" + _n] = lambda s=_s, k=_k: boulder(s, 500 + k)
for _n, _s, _k in (("a", (1.3, 1.0, .9), 1), ("b", (2.7, 2.0, 1.9), 2), ("c", (4.6, 3.0, 2.9), 3)):
    PIECES["boulder_split_" + _n] = lambda s=_s, k=_k: boulder(s, 520 + k, "split")
for _n, _s, _k in (("a", (.8, .66, .5), 1), ("b", (1.7, 1.35, 1.0), 2), ("c", (3.1, 2.4, 1.9), 3)):
    PIECES["boulder_sea_" + _n] = lambda s=_s, k=_k: boulder(s, 540 + k, "sea")

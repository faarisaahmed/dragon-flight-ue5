"""Turf: real blade geometry. python3 grass.py [what...]  -> Data/Photoreal/Plants/PL_*.glb"""
import sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import plib as P
import parts as A
from parts import U, euler
from plib import Geo, ribbons, tile_points, tile_noise, mat_sheet, WIND_AZ, smooth


def pick(rng, n, groups):
    """groups: [(weight, [strips])]"""
    w = np.array([g[0] for g in groups], float)
    k = rng.choice(len(groups), n, p=w / w.sum())
    out = np.zeros(n, int)
    for i, g in enumerate(groups):
        m = k == i
        out[m] = rng.choice(g[1], m.sum())
    return out


GREEN, OLIVE, DEAD = list(range(0, 12)), list(range(12, 18)), list(range(18, 26))


def combed(rng, n, k, az=WIND_AZ):
    a = rng.random(n) * 2 * np.pi
    return np.arctan2(np.sin(a) + k * np.sin(az), np.cos(a) + k * np.cos(az))


def tillers(rng, xy, k, per=(3, 6), spread=.004):
    """Blades grow in tillers: several from one point, fanned out."""
    n = rng.integers(per[0], per[1], len(xy))
    i = np.repeat(np.arange(len(xy)), n)
    r = xy[i] + rng.normal(0, spread, (len(i), 2))
    return i, np.column_stack([r, np.zeros(len(r))]), combed(rng, len(i), k)


def sprinkle(g, rng, tpls, n, size, hf, tilt=.3, s=(.8, 1.2), where=None, z=-.002, clump=.6, r=.05, nc=6):
    """Scatter small templates over a patch; where(p) thins them (0..1)."""
    p = tile_points(rng, int(n), size, clump=clump, nclump=max(1, int(nc * size * size)), r=r)
    if where is not None:
        p = p[rng.random(len(p)) < where(p)]
    k = rng.integers(0, len(tpls), len(p))
    for i, t in enumerate(tpls):
        q = p[k == i]
        g.stamp(t, euler(rng.random(len(q)) * 6.283, np.abs(rng.normal(0, tilt, len(q))), rng.uniform(*s, len(q))), np.column_stack([q, hf(q) + z]), phase=rng.random(len(q)), tint=rng.normal(.5, .12, len(q)))


def blades(g, rng, r, az, L, W, p0, bend, strips, segs=4, cols=2, **k):
    n = len(r)
    f = lambda v: v if np.ndim(v) else np.full(n, v)  # noqa: E731
    return ribbons(g, "pl_grass", r, az, f(L), f(W), f(p0), f(bend), U(strips), rng, segs=segs, cols=cols, **k)


def base(size, seed, mat="pl_thatch", old=False):
    """old: the floor of the short turf's metre tiles as first made (they were approved). mat None: no floor, for patches that lie on the land itself."""
    rng, g = np.random.default_rng(seed), Geo()
    if old:
        hf = mat_sheet(g, mat, size, res=int(24 * size), uvrep=2 * size, seed=seed)
    else:
        q = Geo()
        hf = P.floor(q if mat is None else g, mat or "pl_thatch", size, seed, res=int(20 * size) if mat else 2, amp=.014 if mat else 0)
    z = lambda r: np.column_stack([r[:, :2], hf(r[:, :2]) - .003])  # noqa: E731
    lush = lambda r: tile_noise(r[:, :2], size, seed + 9, max(3, int(3 * size)), 3)  # noqa: E731
    return rng, g, hf, z, lush


def straw(g, rng, z, n, size, L=(.025, .075), W=(.0012, .0026)):
    """Dead grass lying in the mat."""
    r = z(np.column_stack([tile_points(rng, n, size), np.zeros(n)]))
    blades(g, rng, r, combed(rng, n, .5), rng.uniform(*L, n), rng.uniform(*W, n), rng.uniform(1.15, 1.5, n), rng.uniform(-.2, .3, n), pick(rng, n, [(1, DEAD)]), 3,
           floor=.008, daz=rng.normal(0, .5, n), twist=rng.normal(0, 1.2, n), bends=.25, ao0=.45, aoh=.02)


def turf_short(size=1.0, seed=1, dens=1.0, wide=1.0, flowers=0, herbs=1.0, mat="pl_thatch"):
    """Grazed sheep turf: fine fescue and bent 2-6 cm, moss and old thatch between, a few taller wisps the sheep left."""
    rng, g, hf, z, lush = base(size, seed, mat, old=size == 1 and mat == "pl_thatch")
    A_ = size * size
    straw(g, rng, z, int(620 * A_ * dens), size)
    # fine fescue
    n = int(9200 * A_ * dens)
    i, r, az = tillers(rng, tile_points(rng, n, size, clump=.42, nclump=int(170 * A_), r=.022), .75, (2, 5))
    r = z(r)
    q, m = lush(r), len(r)
    blades(g, rng, r, az, rng.gamma(9, .0036, m) * (.62 + .80 * q) * (1.25 if wide > 1 else 1), rng.uniform(.0011, .0019, m) * wide, rng.uniform(.15, .95, m), rng.uniform(.3, 1.25, m),
           pick(rng, m, [(.90, GREEN), (.08, OLIVE), (.02, DEAD)]), 3, floor=.004, daz=rng.normal(0, .35, m), aoh=.03, tint=.35 + .3 * q)
    # broader bent and meadow grass
    n = int(1300 * A_ * dens)
    i, r, az = tillers(rng, tile_points(rng, n, size, clump=.5, nclump=int(40 * A_), r=.04), .6, (2, 5), .005)
    r = z(r)
    q, m = lush(r), len(r)
    blades(g, rng, r, az, rng.gamma(9, .0046, m) * (.7 + .6 * q), rng.uniform(.0018, .0032, m) * wide, rng.uniform(.05, .8, m), rng.uniform(.5, 1.5, m),
           pick(rng, m, [(.90, GREEN), (.10, OLIVE)]), 4, floor=.004, twist=rng.normal(0, .5, m), daz=rng.normal(0, .3, m), aoh=.03, tint=.4 + .3 * q)
    # wisps left standing, straw coloured, leaning with the wind
    n = int(70 * A_ * min(1, dens * 1.5))
    r = z(np.column_stack([tile_points(rng, n, size), np.zeros(n)]))
    blades(g, rng, r, combed(rng, n, 1.6), rng.uniform(.08, .19, n), rng.uniform(.0009, .0016, n) * wide, rng.uniform(.3, .9, n), rng.uniform(.3, 1.0, n),
           pick(rng, n, [(1, [18, 19, 22, 31, 31]), (.4, [30, 16])]), 6, floor=.02, daz=rng.normal(0, .5, n))
    if herbs <= 0:
        return g
    bare = lambda q: np.clip(1.25 - 1.1 * lush(q), 0, 1)  # noqa: E731
    sprinkle(g, rng, [A.moss_sprig(27, i, .016, n=13) for i in range(3)], 420 * A_ * dens, size, hf, .5, where=bare, clump=.8, r=.04, nc=16)
    sprinkle(g, rng, [A.clover(seed * 9 + i) for i in range(5)], 70 * A_ * herbs, size, hf, .15, clump=.85, r=.06, nc=4)
    sprinkle(g, rng, [A.tormentil(seed * 9 + i, flowers > 0) for i in range(3)], (5 + 9 * flowers) * A_ * herbs, size, hf, .2, (.7, 1.2))
    if flowers:
        sprinkle(g, rng, [A.buttercup(seed * 9 + i, .08 + .02 * i) for i in range(4)], 7 * A_, size, hf, .1, clump=.7, r=.12, nc=2)
        sprinkle(g, rng, [A.rosette(["lobed0", "lobed1", "lobed3"], 5, .024, .9, seed + i, pet=1.4) for i in range(2)], 5 * A_, size, hf, .1)
        sprinkle(g, rng, [A.daisy(seed * 9 + i, .035 + .01 * i) for i in range(4)], 14 * A_, size, hf, .15, clump=.8, r=.08, nc=3)
    return g


def panicle(g, rng, r, az, H, seed, strip=31, s=1.0, lean=.35, bend=.7, rad=.0006):
    """Culms with the scanned seed heads (two crossed cut-outs each)."""
    n = len(r)
    if not n:
        return
    P_, d = blades(g, rng, r, az, H, .0014 * s, rng.uniform(.05, lean, n), rng.uniform(.2, bend, n), np.full(n, strip), 7, rnd=.9, width=lambda t: 1 - .35 * t, aoh=.1)
    tp, td = P_[:, -1], d[:, -1]
    k = rng.integers(0, 4, n)
    for i in range(4):
        m = k == i
        if m.any():
            hd = A.leafg(f"panicle{i}", 1.0, cup=.0, droop=.18, wave=.05, seed=seed + i)
            L = rng.uniform(.09, .15, m.sum()) * s
            for roll in (0, 1.57):
                g.stamp(hd, P.basis(td[m], roll=roll + rng.random(m.sum())) * L[:, None, None], tp[m] - td[m] * (L * .32)[:, None], bend0=.85, bends=.15, phase=rng.random(m.sum()), tint=rng.normal(.5, .1, m.sum()))


def flowfield(r, size, seed, amp=.8):
    """Long grass lies in swirls: the heading drifts smoothly over the ground."""
    return WIND_AZ + amp * 2 * (tile_noise(r[:, :2], size, seed + 31, max(2, int(2 * size)), 2) - .5)


def fescue_long(size=1.0, seed=1, dens=1.0, wide=1.0, mat="pl_thatch", tall=1.0, heads=26, swirl=.8, light=0.0):
    """Ungrazed red fescue of the cliff tops: 20-40 cm, fallen over and combed by the wind into swirls, on a thick mat of its own straw."""
    rng, g, hf, z, lush = base(size, seed, mat)
    A_ = size * size
    n = int(1500 * A_ * dens)      # the straw mat, long
    i, r, az = tillers(rng, tile_points(rng, n, size), 0, (1, 3), .01)
    r = z(r)
    m = len(r)
    blades(g, rng, r, flowfield(r, size, seed, swirl) + rng.normal(0, .7, m), rng.uniform(.10, .24, m) * tall, rng.uniform(.0011, .002, m) * wide, rng.uniform(.7, 1.3, m), rng.uniform(.2, .6, m),
           pick(rng, m, [(1, DEAD)]), 4, floor=.03, daz=rng.normal(0, .8, m), twist=rng.normal(0, 1.5, m), bends=.35, ao0=.25 + light, aoh=.05, tint=rng.normal(.5 + .5 * light, .1, m))
    n = int(1750 * A_ * dens)
    i, r, az = tillers(rng, tile_points(rng, n, size, clump=.65, nclump=int(45 * A_), r=.03), 0, (3, 7), .006)
    r = z(r)
    q, m = lush(r), len(r)
    blades(g, rng, r, flowfield(r, size, seed, swirl) + rng.normal(0, .42, m), rng.gamma(14, .0185, m) * (.80 + .40 * q) * tall, rng.uniform(.0011, .0021, m) * wide, rng.uniform(.05, .55, m), rng.uniform(1.0, 1.95, m),
           pick(rng, m, [(.62, GREEN), (.22, OLIVE), (.16, DEAD)]), 7 if tall > .6 else 5, floor=.07 * tall, power=1.1, daz=rng.normal(0, .5, m), aoh=.12, ao0=.2 + light, tint=.35 + .3 * q + .6 * light)
    n = int(heads * A_)
    r = z(np.column_stack([tile_points(rng, n, size), np.zeros(n)]))
    panicle(g, rng, r, combed(rng, n, 1.8), rng.uniform(.28, .46, n) * (.4 + .6 * tall), seed, 26 + seed % 2, .62, .5, .9)
    return g


def drift(g, size, R, seed, feather=.62, greener=.10, shrink=True, uneven=0.0):
    """A patch without its ground sheet, run out into a ragged round island: towards the rim the blades stand fewer, shorter and nearer the turf's green,
    so that one kind of grass passes into another as it does where sheep have grazed. Whole blades (connected pieces) are kept, dropped or shrunk about their root."""
    r = np.random.default_rng(seed)
    out, ph = Geo(), r.random(4) * 6.28
    for m in g.p:
        if m in ("pl_thatch", "pl_heathfloor", "pl_bogfloor", "pl_moss", "pl_woolly"):
            continue
        p, n, uv, c, t = g.merged(m)
        e = np.concatenate([t[:, :2], t[:, 1:]])
        k, lab = connected_components(coo_matrix((np.ones(len(e), bool), (e[:, 0], e[:, 1])), shape=(len(p), len(p))), directed=False)
        first = np.full(k, len(p)); np.minimum.at(first, lab, np.arange(len(p)))      # the root vertex comes first in every piece
        root = p[first]
        q = root[:, :2] - size / 2
        a, d = np.arctan2(q[:, 1], q[:, 0]), np.hypot(q[:, 0], q[:, 1])
        rim = R * (1 + .16 * np.sin(2 * a + ph[0]) + .11 * np.sin(3 * a + ph[1]) + .07 * np.sin(7 * a + ph[2]))
        x = d / rim + .10 * (tile_noise(root[:, :2], size, seed + 3, max(3, int(4 * size)), 3) - .5)
        f = 1 - smooth(x, 1 - feather, 1.12)              # 1 inside .. 0 at the rim
        if uneven:                                        # thin and thick places, lower where thin
            f = f * (1 - uneven + uneven * 1.6 * smooth(tile_noise(root[:, :2], size, seed + 77, max(3, int(1.2 * size)), 3), .28, .68)).clip(0, 1)
        ok = (r.random(k) < f ** .8)[lab]
        s_ = (.30 + .70 * f if shrink else np.ones(k))[lab][:, None]
        p = root[lab] + (p - root[lab]) * np.concatenate([.45 + .55 * s_, .45 + .55 * s_, s_], 1)
        c = c.copy(); c[:, 2] = np.clip(c[:, 2] - greener * (1 - f[lab]), 0, 1); c[:, 0] *= s_[:, 0]
        w = np.cumsum(ok) - 1
        t = t[ok[t].all(1)]
        out.add(m, p[ok] - [size / 2, size / 2, 0], n[ok], uv[ok], c[ok], w[t])
    return out


def clump_xy(rng, n, R, flatk=.75):
    a, d = rng.random(n) * 6.283, R * np.sqrt(rng.random(n)) ** flatk
    return np.column_stack([np.cos(a) * d, np.sin(a) * d]), a, d / R


def fescue_clump(seed=1, R=.09, n=1000):
    rng, g = np.random.default_rng(seed), Geo()
    p, a, d = clump_xy(rng, n, R)
    r = np.column_stack([p, np.full(n, -.01)])
    dead = rng.random(n) < .26
    hd = np.arctan2(np.sin(a) * d + 1.1 * np.sin(WIND_AZ), np.cos(a) * d + 1.1 * np.cos(WIND_AZ)) + rng.normal(0, .45, n)
    blades(g, rng, r, hd, rng.gamma(14, .021, n) * np.where(dead, .7, 1), rng.uniform(.0012, .0022, n), .08 + .5 * d * rng.random(n) + .3 * dead, rng.uniform(1.0, 1.9, n),
           np.where(dead, rng.choice(DEAD, n), pick(rng, n, [(.75, GREEN), (.25, OLIVE)])), 6, floor=.012, power=1.1, daz=rng.normal(0, .5, n), aoh=.10, ao0=.2)
    m = 7
    panicle(g, rng, r[:m], combed(rng, m, 1.8), rng.uniform(.3, .5, m), seed, 26, .8, .5, .9)
    return g


def fescue_edge(seed=1, n=1650, drop=1.0):
    """Turf lip: a 1 m run of long fescue pouring over a cliff edge. The edge is the Y axis (y 0..1, tiles along Y); the drop is towards +X."""
    rng, g = np.random.default_rng(seed), Geo()
    y = np.mod(np.where(rng.random(n) < .6, rng.choice(rng.random(26), n) + rng.normal(0, .02, n), rng.random(n)), 1.0)
    x = -rng.random(n) ** 1.4 * .26
    r = np.column_stack([x, y, -.012 + 0 * x])
    dead = rng.random(n) < .38
    k = 1 + x / .30
    L = rng.gamma(14, .023, n) * (.75 + .5 * tile_noise(np.column_stack([y, y * 0]), 1.0, seed, 6, 2)) * drop * np.where(dead, 1.1, 1)
    blades(g, rng, r, rng.normal(0, .45, n) + .5 * (tile_noise(np.column_stack([y, 0 * y]), 1.0, seed + 3, 4, 2) - .5), L, rng.uniform(.0012, .0023, n), .25 + .85 * k * rng.uniform(.5, 1, n), 1.7 - .2 * k + rng.normal(0, .15, n),
           np.where(dead, rng.choice(DEAD, n), pick(rng, n, [(.72, GREEN), (.28, OLIVE)])), 7, power=.85, daz=rng.normal(0, .4, n), aoh=.05, ao0=.4)
    return g


SEDGE = [28, 28, 28, 29, 3, 7]


def sedge(size=1.0, seed=1, dens=1.0, wide=1.0, mat="pl_bogfloor"):
    """Wet flush: common sedge, arching keeled leaves 25-45 cm over sphagnum and black peat, last year's rust-brown leaves beneath."""
    rng, g, hf, z, lush = base(size, seed, mat)
    A_ = size * size
    n = int(420 * A_ * dens)
    i, r, az = tillers(rng, tile_points(rng, n, size, clump=.7, nclump=int(16 * A_), r=.06), .9, (4, 9), .007)
    r = z(r)
    q, m = lush(r), len(r)
    dead = rng.random(m) < .24
    blades(g, rng, r, az, rng.gamma(16, .020, m) * (.75 + .5 * q) * np.where(dead, .75, 1), rng.uniform(.0024, .0044, m) * wide, rng.uniform(.03, .45, m) + .5 * dead, rng.uniform(.5, 1.5, m),
           np.where(dead, rng.choice([20, 21, 24, 25, 27], m), pick(rng, m, [(.8, SEDGE), (.2, [2, 6, 12])])), 7, cols=3, fold=.45, floor=.01, power=1.6, daz=rng.normal(0, .25, m), twist=rng.normal(0, .4, m), aoh=.14, ao0=.25)
    straw(g, rng, z, int(420 * A_ * dens), size, (.06, .18), (.0016, .0032))
    n = int(16 * A_)      # spikes: dark brown catkins on stiff stems
    r = z(np.column_stack([tile_points(rng, n, size), np.zeros(n)]))
    P_, d = blades(g, rng, r, combed(rng, n, 1.2), rng.uniform(.28, .42, n), .0018, rng.uniform(.03, .3, n), rng.uniform(.1, .6, n), np.full(n, 30), 6, rnd=.9, width=lambda t: 1 - .3 * t)
    for k, (f, st) in enumerate(((0, 25), (.10, 24), (.2, 24))):
        b = A.blob("pl_grass", st, 1.0, seed + k, nu=6, nv=6, sq=5.0, v=(.1, .5))
        g.stamp(b, P.basis(d[:, -1])[:, :, [0, 2, 1]] * [-1, 1, 1] * rng.uniform(.0018, .0027, n)[:, None, None], P_[:, -1] - d[:, -1] * f * .16, bend0=.8, bends=0)
    return g


def rush(seed=1, n=230, R=.10, H=.78):
    """Soft rush: a stiff fan of round, glossy dark stems, a brown flower tuft bursting from the side below each tip, dead ones bleached."""
    rng, g = np.random.default_rng(seed), Geo()
    p, a, d = clump_xy(rng, n, R, .9)
    hd = np.arctan2(np.sin(a) * d + .35 * np.sin(WIND_AZ), np.cos(a) * d + .35 * np.cos(WIND_AZ)) + rng.normal(0, .35, n)
    dead = rng.random(n) < .22
    L = rng.normal(H, .13, n) * np.where(dead, .85, 1)
    s = np.linspace(0, 1, 8)[None]
    pit = (.02 + .46 * d + .25 * dead * rng.random(n))[:, None] + rng.uniform(.05, .65, n)[:, None] * s ** 1.6 + (dead & (rng.random(n) < .5))[:, None] * (s > rng.uniform(.4, .8, n)[:, None]) * 1.2
    dr = np.stack([np.sin(pit) * np.cos(hd)[:, None], np.sin(pit) * np.sin(hd)[:, None], np.cos(pit)], -1)
    Q = np.concatenate([np.zeros((n, 1, 3)), np.cumsum(dr[:, 1:] * (L / 7)[:, None, None], 1)], 1) + np.column_stack([p, np.full(n, -.01)])[:, None]
    rad = rng.uniform(.0011, .0017, n)[:, None] * (1 - .75 * s ** 5)
    st = np.where(dead, rng.choice([18, 20, 23, 25, 31], n), rng.choice([28, 28, 29, 7], n))
    P.tubes(g, "pl_grass", Q, rad, sides=4, uspan=U(st), v0=0, vscale=(1 / L.mean()), bend=np.broadcast_to(s ** 1.6, (n, 8)), phase=rng.random(n), tint=rng.normal(.5, .12, n), ao=np.clip(.25 + Q[..., 2] / .25, 0, 1), cap=False)
    f = np.where(~dead & (rng.random(n) < .5))[0]
    tuft = Geo()
    k = 26
    ribbons(tuft, "pl_grass", np.zeros((k, 3)), rng.random(k) * 6.28, rng.uniform(.010, .026, k), np.full(k, .0026), rng.uniform(.1, 1.5, k), rng.uniform(-.2, .6, k), U(rng.choice([24, 25, 20, 26], k)), rng, segs=2, up=0, ao0=1, bends=.1, v=(.2, .9))
    g.stamp(tuft, euler(hd[f] + rng.normal(0, .8, len(f)), np.full(len(f), .5), rng.uniform(.7, 1.25, len(f))), Q[f, 6] * .8 + Q[f, 5] * .2, bend0=.75, bends=.1, phase=rng.random(len(f)))
    m = 90      # rotten bases and lying dead stems
    q, a2, d2 = clump_xy(rng, m, R * 1.2)
    blades(g, rng, np.column_stack([q, 0 * a2]), a2 + rng.normal(0, .5, m), rng.uniform(.12, .4, m), rng.uniform(.002, .0035, m), rng.uniform(.5, 1.3, m), rng.uniform(.1, .7, m), rng.choice(DEAD, m), 4, floor=.01, bends=.3)
    return g


def tussock(seed=1, n=1000, R=.13, H=.50, gold=.72):
    """Purple moor-grass / tufted hair-grass gone gold: a fountain on a raised stool of its own dead leaves, green only at the heart."""
    rng, g = np.random.default_rng(seed), Geo()
    p, a, d = clump_xy(rng, n, R, .8)
    z0 = .07 * (1 - d ** 2) - .015
    dry = rng.random(n) < gold * (.7 + .5 * d)
    hd = np.arctan2(np.sin(a) * d + .55 * np.sin(WIND_AZ), np.cos(a) * d + .55 * np.cos(WIND_AZ)) + rng.normal(0, .35, n) + rng.normal(0, 1.4, n) * (1 - smooth(d, .2, .7))      # the heart is a tangle: seen from above it must not be a hole
    blades(g, rng, np.column_stack([p, z0]), hd, rng.normal(H, .11, n) * (1 - .25 * d), rng.uniform(.0018, .0034, n), .05 + .55 * d * rng.uniform(.5, 1.1, n) + rng.uniform(0, .75, n) * (1 - smooth(d, .2, .8)), rng.uniform(.7, 1.9, n),
           np.where(dry, rng.choice([18, 19, 22, 23, 23, 16, 14], n), rng.choice([2, 6, 10, 12, 13, 17], n)), 9, power=1.5, floor=.0, daz=rng.normal(0, .35, n), twist=rng.normal(0, .8, n), aoh=.22, ao0=.2, tint=rng.normal(.5, .1, n))
    m = n // 2   # blades that lean in and cross over the heart, so that a dragon above sees straw there and no hole
    q, a2, d2 = clump_xy(rng, m, R * 1.1, .8)
    blades(g, rng, np.column_stack([q, .07 * (1 - d2 ** 2)]), a2 + np.pi + rng.normal(0, .9, m), rng.uniform(.45, .85, m) * H, rng.uniform(.0018, .0034, m), rng.uniform(.10, .60, m), rng.uniform(.6, 1.9, m),
           rng.choice([18, 19, 22, 23, 23, 16, 14, 6, 12], m), 7, power=1.4, floor=.0, daz=rng.normal(0, .5, m), twist=rng.normal(0, .8, m), aoh=.12, ao0=.45, tint=rng.normal(.52, .1, m))
    m = 340      # the skirt: last year's leaves hanging down round the stool
    q, a2, d2 = clump_xy(rng, m, R, .3)
    blades(g, rng, np.column_stack([q, .05 * (1 - d2 ** 2)]), a2 + rng.normal(0, .5, m), rng.uniform(.14, .34, m), rng.uniform(.0018, .0036, m), rng.uniform(.7, 1.3, m), rng.uniform(.4, .9, m), rng.choice([20, 21, 24, 25, 18], m), 7,
           floor=.0, daz=rng.normal(0, .8, m), twist=rng.normal(0, 1.6, m), bends=.3, ao0=.25, aoh=.12)
    m = 11
    panicle(g, rng, np.column_stack([p[:m] * .6, 0 * z0[:m] + .03]), hd[:m], rng.uniform(.55, .85, m), seed, 31, 1.15, .3, .6)
    return g


def cover(make, D, seed, uneven=.55, greener=0.0, feather=.55, **k):
    """A ground patch for the middle distance: a ragged round island D metres across without a floor and without an edge, thick and thin inside.
    Laid 0.62 D apart with random turn and size (scene.cover) they close to an uneven cover in which nothing comes back at a fixed step."""
    return drift(make(D, seed, mat=None, **k), D, D * .50, seed, feather, greener, True, uneven)


BUILD = {}
for i, c in enumerate("abcdef"):
    BUILD[f"PL_fescue_long_1m_{c}"] = lambda i=i: fescue_long(1.0, 21 + i if i < 3 else 140 + i, swirl=.55)
    if i < 4:
        BUILD[f"PL_sedge_wet_1m_{c}"] = lambda i=i: sedge(1.0, 31 + i if i < 3 else 146, 1.35)
    if i < 2:
        BUILD[f"PL_turf_short_1m_{c}"] = lambda i=i: turf_short(1.0, 1 + i)
        BUILD[f"PL_fescue_drift_{c}"] = lambda i=i: drift(fescue_long(2.0, 25 + i, .85, 1.1, swirl=.35, light=.25), 2.0, [1.0, .80][i], 7 + i, .80, .22, uneven=.5)
        BUILD[f"PL_fescue_mid_drift_{c}"] = lambda i=i: drift(fescue_long(2.0, 28 + i, .95, 1.1, tall=.42, heads=7, swirl=.35, light=.25), 2.0, [1.0, .80][i], 17 + i, .85, .22, uneven=.5)
        BUILD[f"PL_fescue_mid_1m_{c}"] = lambda i=i: fescue_long(1.0, 81 + i, 1.05, tall=.42, heads=8)
        BUILD[f"PL_turf_short_8m_{c}"] = lambda i=i: cover(turf_short, 8.0, 111 + i, .3, dens=.10, wide=3.6, herbs=0)
        BUILD[f"PL_fescue_long_8m_{c}"] = lambda i=i: cover(fescue_long, 8.0, 123 + i, dens=.09, wide=3.4, swirl=.5, light=.15, heads=2)
        BUILD[f"PL_sedge_wet_8m_{c}"] = lambda i=i: cover(sedge, 8.0, 133 + i, dens=.20, wide=2.4)
    if i < 3:
        BUILD[f"PL_turf_short_4m_{c}"] = lambda i=i: cover(turf_short, 4.0, 101 + i, .3, dens=.24, wide=1.9, herbs=0)
        BUILD[f"PL_fescue_long_4m_{c}"] = lambda i=i: cover(fescue_long, 4.0, 121 + i, dens=.24, wide=2.0, swirl=.5, light=.15, heads=8)
        BUILD[f"PL_sedge_wet_4m_{c}"] = lambda i=i: cover(sedge, 4.0, 131 + i, dens=.55, wide=1.45)
        BUILD[f"PL_sedge_drift_{c}"] = lambda i=i: drift(sedge(2.0, 35 + i, .8, 1.2), 2.0, [1.0, .75, .9][i], 9 + i, .8, .1, uneven=.5)
        BUILD[f"PL_fescue_edge_1m_{c}"] = lambda i=i: fescue_edge(41 + i, drop=[1, 1.25, .8][i])
        BUILD[f"PL_fescue_clump_{c}"] = lambda i=i: fescue_clump(51 + i, [.09, .06, .12][i], [1000, 700, 1300][i])
        BUILD[f"PL_rush_clump_{c}"] = lambda i=i: rush(61 + i, [230, 140, 300][i], [.10, .07, .14][i], [.78, .65, .85][i])
        BUILD[f"PL_tussock_dry_{c}"] = lambda i=i: tussock(71 + i, [1000, 720, 900][i], [.13, .10, .12][i], [.50, .42, .55][i], [.72, .85, .5][i])
        BUILD[f"PL_turf_drift_{c}"] = lambda i=i: drift(turf_short([2.0, 2.0, 1.0][i], 91 + i, [.55, .5, .9][i], [1.3, 1.3, 1.0][i], herbs=.6, mat=None), [2.0, 2.0, 1.0][i], [1.0, .75, .5][i], 97 + i, .7, 0)
for i, c in enumerate("ab"):
    BUILD[f"PL_turf_short_2m_{c}"] = lambda i=i: turf_short(2.0, 11 + i, .24, 1.75, herbs=.4)
    BUILD[f"PL_fescue_long_2m_{c}"] = lambda i=i: fescue_long(2.0, 23 + 20 * i, .24, 2.0)
    BUILD[f"PL_sedge_wet_2m_{c}"] = lambda i=i: sedge(2.0, 33 + 20 * i, .52, 1.6)
BUILD["PL_turf_flower_1m_a"] = lambda: turf_short(1.0, 3, flowers=1)

if __name__ == "__main__":
    for k in sys.argv[1:] or BUILD:
        g = BUILD[k]()
        g.save(f"{P.OUT}/{k}.glb", k)
        lo, hi = g.bounds()
        print(k, g.tris, "tris", np.round(lo, 3), np.round(hi, 3))

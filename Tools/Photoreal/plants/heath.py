"""Crowberry and woolly moss, and the moss stars used elsewhere. python3 heath.py [names]"""
import sys
import numpy as np
import plib as P
import parts as A
from parts import U, euler, spun, lay
from plib import Geo, WIND_AZ, diamonds, needles, strands, mat_sheet, norm, ribbons, tile_points, tile_noise, tubes, basis
from woody import Wood, path, interp, perp
from grass import base, blades, sprinkle, straw, combed, pick, clump_xy, GREEN, OLIVE, DEAD, fescue_long, turf_short, drift

WV = np.array([np.cos(WIND_AZ), np.sin(WIND_AZ), 0])


def crow_shoot(seed, L=.05, red=.12, n=26, berry=False, lite=False):
    r = np.random.default_rng(seed)
    g = Geo()
    ax = path(r, [0, 0, 0], [.25, 0, 1], L, 5, .12, up=.2)
    tubes(g, "pl_heath", ax[None], np.linspace(.0008, .0005, 5)[None], sides=3, uspan=U(9), v0=.4, vscale=5, bend=np.linspace(0, .5, 5)[None], cap=False)
    t = (np.arange(n) + .5) / n
    c, d = [np.array(q) for q in zip(*[interp(ax, k) for k in t])]
    dr = np.stack([perp(r, d[i], 1.15 - .75 * t[i] ** 2 + r.normal(0, .1), i * 2.4) for i in range(n)])
    if lite:
        diamonds(g, "pl_heath", c, dr, d, r.uniform(.0056, .0076, n) * (1.05 - .25 * t), .0019, np.where(r.random(n) < red, 12, 11), mid=.6, fold=-.4, bend0=.5, bends=.1, tint=.38 + .3 * t + r.normal(0, .08, n), curl=.12, rnd=.8)
    else:
        needles(g, "pl_heath", c, dr, d, r.uniform(.0052, .0072, n) * (1.05 - .25 * t), .0016, np.where(r.random(n) < red, 12, 11), mid=.62, bend0=.5, bends=.1, tint=.38 + .3 * t + r.normal(0, .08, n), curl=.12)
    if berry:
        for k in range(2):
            p, dd = interp(ax, .35 + .13 * k)
            e = perp(r, dd, 1.3)
            g.stamp(A.blob("pl_heath", 13, .0036, k, nu=8, nv=6, rough=.02), np.eye(3)[None], (p + e * .005)[None], bend0=.5, bends=0)
    return g


def crowberry_mat(size=1.0, seed=1, dens=1.0):
    """A springy evergreen mat, 5-9 cm deep, shoots turned up at the tips and red where the wind burns them."""
    rng, g, hf, z, lush = base(size, seed, "pl_heathfloor")
    t = [crow_shoot(i, .045 + .008 * i, [.05, .12, .5, .1, .15][i], berry=i == 4, lite=i in (1, 2, 3)) for i in range(5)]
    n = int(2700 * dens * size * size)
    p = tile_points(rng, n, size, clump=.35, nclump=int(40 * size * size), r=.05)
    q = lush(p)
    k = np.where(rng.random(n) < .78, np.where(rng.random(n) < .16, 0, np.where(rng.random(n) < .75, 1, 3)), rng.integers(1, 5, n)); k[(k == 4) & (rng.random(n) < .5)] = 3
    dome = .028 * q
    for i in range(5):
        m = k == i
        g.stamp(t[i], spun(combed(rng, m.sum(), .8), rng.uniform(.15, 1.15, m.sum()), rng.random(m.sum()) * 6.28, rng.uniform(.75, 1.25, m.sum())), np.column_stack([p[m], hf(p[m]) + dome[m] - .004]), bends=.5, phase=rng.random(m.sum()),
                tint=rng.normal(.5, .10, m.sum()), ao=.55 + .45 * q[m])
    m = int(150 * size * size)       # trailing red-brown stems
    a = combed(rng, m, .6)
    r = z(np.column_stack([tile_points(rng, m, size), np.zeros(m)])) + [0, 0, .004]
    ribbons(g, "pl_heath", r, a, rng.uniform(.08, .2, m), np.full(m, .0022), rng.uniform(1.3, 1.5, m), rng.uniform(-.1, .15, m), U(np.full(m, 9)), rng, segs=5, daz=rng.normal(0, .8, m), rnd=.9, floor=.01, bends=.1, width=lambda s: 1 - .4 * s)
    sprinkle(g, rng, [A.moss_sprig([26, 27][i % 2], i, .02, n=16) for i in range(3)], 350 * size * size, size, hf, .5, clump=.8, r=.05, nc=9)
    m = int(110 * size * size)
    i = z(np.column_stack([tile_points(rng, m, size), np.zeros(m)]))
    blades(g, rng, i, combed(rng, m, 1.2), rng.uniform(.07, .17, m), rng.uniform(.0012, .002, m), rng.uniform(.05, .5, m), rng.uniform(.3, 1.3, m), pick(rng, m, [(.4, DEAD), (.3, OLIVE), (.4, GREEN)]), 5, aoh=.08)
    return g


def on_dome(rng, pts, nn, n, top=1.0):
    """Random points on a dome (area weighted) and their normals."""
    nr, na = pts.shape[0] - 1, pts.shape[1] - 1
    ar = np.linalg.norm(np.cross(pts[1:, :-1] - pts[:-1, :-1], pts[1:, 1:] - pts[:-1, :-1]), axis=-1)
    k = rng.choice(ar.size, n, p=(ar / ar.sum()).ravel())
    i, j = np.unravel_index(k, ar.shape)
    a, b = rng.random(n)[:, None], rng.random(n)[:, None]
    f = lambda q: (q[i, j] * (1 - a) + q[i + 1, j] * a) * (1 - b) + (q[i, j + 1] * (1 - a) + q[i + 1, j + 1] * a) * b  # noqa: E731
    return f(pts), norm(f(nn))


def star(kind, seed, L=.007, n=9):
    """The top of a moss shoot seen from above: a star of leaves on a stub."""
    r = np.random.default_rng(seed)
    g = Geo()
    t = np.linspace(.15, 1, n)
    az = np.arange(n) * 2.4 + r.random()
    el = 1.35 - 1.05 * t
    d = np.stack([np.cos(az) * np.sin(el), np.sin(az) * np.sin(el), np.cos(el)], -1)
    diamonds(g, "pl_heath", np.column_stack([0 * t, 0 * t, t * L * .7]), d, np.tile([0, 0, 1.0], (n, 1)), L * (1.05 - .45 * t) * r.uniform(.8, 1.15, n), L * .24, kind, mid=.35, bend0=.1, bends=.1, tint=.32 + .32 * t, v=(.1, 1))
    return g


def woolly_sprig(seed, L=.026):
    """Racomitrium lanuginosum: a branched shoot, olive inside, every leaf drawn out into a white hair point."""
    r = np.random.default_rng(seed)
    g = Geo()
    ax = path(r, [0, 0, 0], [.35, 0, 1], L, 4, .2, up=.1)
    R_, D_, U_, S_, W_ = [], [], [], [], []

    def dress(q, n, l):
        for i in range(n):
            t = (i + .5) / n
            p, d = interp(q, t)
            R_.append(p); D_.append(perp(r, d, .62 - .30 * t + r.normal(0, .15), i * 2.4)); U_.append(d); S_.append(l * r.uniform(.8, 1.6)); W_.append(.00075)
    dress(ax, 12, .0036)
    for i in range(5):
        p, d = interp(ax, .25 + .15 * i)
        dress(path(r, p, perp(r, d, .8), L * r.uniform(.16, .30), 3, .2, up=.3), 5, .0032)
    n = len(R_)
    diamonds(g, "pl_heath", np.array(R_), np.array(D_), np.array(U_), np.array(S_), np.array(W_), 28, mid=.30, fold=-.3, bend0=.15, bends=.15, tint=r.normal(.5, .14, n), curl=r.normal(.15, .45, n))
    return g


def woolly_mat(size=1.0, seed=1, n=2700):
    """Woolly fringe-moss heath: a soft grey-green blanket with hummocks, whitest on the crests where it is dry."""
    rng, g = np.random.default_rng(seed), Geo()
    hf0 = mat_sheet(g, "pl_woolly", size, res=int(24 * size), uvrep=2 * size)
    inside = lambda q: np.prod(P.smooth(np.minimum(q % 1.0, 1 - q % 1.0), .02, .30), axis=1)  # noqa: E731  (own relief per seed, none at the border)
    hum = lambda q: .055 * tile_noise(q, 1.0, 1234, 4, 2) ** 1.5 + .06 * inside(q) * (tile_noise(q, 1.0, 1300 + seed, 5, 2) - .35)  # noqa: E731
    m = int(n * size * size)
    p = tile_points(rng, m, size)
    e = .004
    gx, gy = (hum(p + [e, 0]) - hum(p - [e, 0])) / (2 * e), (hum(p + [0, e]) - hum(p - [0, e])) / (2 * e)
    nr = norm(np.column_stack([-gx, -gy, np.ones(m)]))
    T = [woolly_sprig(i, .026 + .003 * i) for i in range(6)]
    k = rng.integers(0, 6, m)
    hh = hum(p)
    # raise the sheet itself under the hummocks
    q = g.merged("pl_woolly"); h2 = hum(q[0][:, :2]); q[0][:, 2] += h2
    q[2][:] = q[2]
    for i in range(6):
        s = k == i
        d = norm(nr[s] + rng.normal(0, .28, (s.sum(), 3)) + WV * .25)
        g.stamp(T[i], basis(d, roll=rng.random(s.sum()) * 6.28)[:, :, [0, 2, 1]] * [-1, 1, 1] * rng.uniform(.8, 1.35, s.sum())[:, None, None], np.column_stack([p[s], hf0(p[s]) + hh[s] - .005]), bends=.3, phase=rng.random(s.sum()),
                tint=.36 + .30 * hh[s] / .045 + rng.normal(0, .08, s.sum()), ao=.5 + .5 * hh[s] / .045)
    n2 = int(60 * size * size)
    i = np.column_stack([tile_points(rng, n2, size), np.zeros(n2)]); i[:, 2] = hf0(i[:, :2]) + hum(i[:, :2])
    blades(g, rng, i, combed(rng, n2, 1.4), rng.uniform(.05, .13, n2), rng.uniform(.0010, .0017, n2), rng.uniform(.1, .7, n2), rng.uniform(.3, 1.3, n2), pick(rng, n2, [(.5, DEAD), (.3, OLIVE), (.2, GREEN)]), 5, aoh=.05)
    t = [crow_shoot(i, .04, .4, 26) for i in range(2)]
    c = tile_points(rng, int(22 * size * size), size, clump=.9, nclump=3, r=.07)
    for i in range(2):
        s = c[i::2]
        g.stamp(t[i], spun(combed(rng, len(s), .8), rng.uniform(.1, .7, len(s)), rng.random(len(s)) * 6), np.column_stack([s, hf0(s) + hum(s) + .002]), bends=.4)
    return g


BUILD = {}
for i, c in enumerate("ab"):
    BUILD[f"PL_woolly_moss_1m_{c}"] = lambda i=i: woolly_mat(1.0, 311 + i)
    BUILD[f"PL_crowberry_1m_{c}"] = lambda i=i: crowberry_mat(1.0, 241 + i)
BUILD["PL_crowberry_drift_a"] = lambda: drift(crowberry_mat(2.0, 244, .55), 2.0, .92, 3, .45, 0, False)
BUILD["PL_crowberry_drift_b"] = lambda: drift(crowberry_mat(1.0, 245), 1.0, .47, 4, .45, 0, False)

if __name__ == "__main__":
    for k in sys.argv[1:] or BUILD:
        g = BUILD[k]()
        g.save(f"{P.OUT}/{k}.glb", k)
        lo, hi = g.bounds()
        print(k, g.tris, "tris", np.round(lo, 3), np.round(hi, 3), flush=True)

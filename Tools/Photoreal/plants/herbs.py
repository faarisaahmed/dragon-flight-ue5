"""Second round of the flowers and tall herbs: thrift, scurvygrass, marsh marigold, cottongrass, bog, angelica, bracken; and the heather patches (ling.py).
python3 herbs.py [names]"""
import sys
import numpy as np
import plib as P
import parts as A
import ling as LG
from grass import cover, base, blades, straw, sprinkle, combed, pick, clump_xy, GREEN, OLIVE, DEAD
from parts import U, corolla, euler, lay, leafm, round_leaf
from plib import Geo, WIND_AZ, basis, diamonds, needles, norm, ribbons, strands, tile_points, tubes
from woody import interp, path, perp

WV = np.array([np.cos(WIND_AZ), np.sin(WIND_AZ), 0])
YZ = [0, 2, 1]


def upright(d, roll=0.0, s=1.0):
    """Matrices that take a template standing on +Z to direction d (N,3)."""
    return basis(d, roll=roll)[:, :, YZ] * [-1, 1, 1] * np.broadcast_to(np.asarray(s, float), (len(d),))[:, None, None]


# ------------------------------------------------------------------------------------------------------- heather patches
def heath_patch(size=1.0, seed=1, kinds=LG.FLOWER, n=9.5, R=(.15, .25), H=(.17, .31), dens=760, lod=1, mat="pl_heathfloor", floor=True):
    """Moor: domed bushes of uneven height that close over moss, litter and a little bare peat."""
    rng, g, hf, z, lush = base(size, seed, mat)
    p = [rng.random(2) * size]
    while len(p) < n * size * size:
        c = rng.random((20, 2)) * size
        d = np.min([np.linalg.norm(np.mod(c - q + size / 2, size) - size / 2, axis=1) for q in p], 0)
        p.append(c[np.argmax(d)])
    for i, q in enumerate(p):
        h = rng.uniform(*H)
        LG.bush(g, rng, (q[0], q[1], hf(q[None])[0]), rng.uniform(*R) * (.75 + .25 * h / H[1]), h, kinds, dens, lod, low=.22, skirt=.16)
    if floor:
        A_ = size * size
        sprinkle(g, rng, [A.moss_sprig([26, 27][i % 2], i, .022, n=[14, 7][lod - 1]) for i in range(3)], [520, 160][lod - 1] * A_, size, hf, .5, (.8, 1.5), clump=.7, r=.06, nc=9)
        m = int([110, 60][lod - 1] * A_)
        i = z(np.column_stack([tile_points(rng, m, size), np.zeros(m)]))
        blades(g, rng, i, combed(rng, m, 1.2), rng.uniform(.14, .36, m), rng.uniform(.0014, .0024, m), rng.uniform(.05, .5, m), rng.uniform(.3, 1.3, m), pick(rng, m, [(.5, DEAD), (.3, OLIVE), (.3, GREEN)]), 5, aoh=.15)
    return g


def heath_drift(seed, kinds, R=.98, dens=640, H=(.17, .30)):
    """A round, ragged island of bushes without a ground sheet; the bushes get small and few at its rim."""
    rng, g = np.random.default_rng(seed), Geo()
    ph = rng.random(3) * 6.28
    n = 27
    for i in range(n):
        d = np.sqrt((i + .5) / n)
        a = i * 2.39996 + rng.normal(0, .12)
        d = d * (1 + .13 * np.sin(2 * a + ph[0]) + .10 * np.sin(3 * a + ph[1]))
        k = 1 - P.smooth(d, .62, 1.12)
        h = rng.uniform(*H) * (.50 + .50 * k)
        LG.bush(g, rng, (np.cos(a) * d * R, np.sin(a) * d * R, 0), rng.uniform(.16, .25) * (.62 + .38 * k), h, kinds, dens, 2, low=.20, skirt=.25)
    return g


def heath_cover(seed, kinds, D=4.0, dens=760, n=6.2, H=(.16, .32), lod=3, sz=1.0, wood=False, other=.12):
    """Moor for the middle distance: a ragged island D metres across, without a floor; old tall stands, low young heather and gaps lie unevenly in it,
    and part of it is of the other kind (green among the flowering, flowering among the green)."""
    rng, g = np.random.default_rng(seed), Geo()
    ph, R = rng.random(3) * 6.28, D / 2
    m = int(n * np.pi * R * R)
    for i in range(m):
        d = np.sqrt((i + .5) / m) + rng.normal(0, .3 / np.sqrt(m))
        a = i * 2.39996 + rng.normal(0, .25)
        rim = 1 + .13 * np.sin(2 * a + ph[0]) + .10 * np.sin(3 * a + ph[1]) + .05 * np.sin(7 * a + ph[2])
        q = np.array([[np.cos(a), np.sin(a)]]) * abs(d) * R * rim
        old = P.tile_noise(q + D, 2 * D, seed + 5, max(3, int(1.5 * D)), 3)[0]
        k = (1 - P.smooth(abs(d), .55, 1.10)) * (.35 + 1.0 * P.smooth(old, .30, .62))
        if k < .12:
            continue
        h = rng.uniform(*H) * (.42 + .58 * min(1, k))
        kd = kinds if P.tile_noise(q + D, 2 * D, seed + 9, max(3, int(1.2 * D)), 3)[0] > .32 + other * .5 or not other else (LG.GREENK if kinds is LG.FLOWER else LG.FLOWER)
        LG.bush(g, rng, (q[0, 0], q[0, 1], 0), rng.uniform(.18, .29) * (.55 + .45 * min(1, k)) * sz, h, kd, dens, lod, low=.20, skirt=0, wood=wood)
    return g


# --------------------------------------------------------------------------------------------------------------- cushions
def pillow(R, H, seed, mat, nr=16, na=48, rough=.10, uvs=.16, amp=.18):
    """A cushion's body: rounded shoulders that turn under at the ground; the picture is laid along the surface, so it does not stretch down the sides."""
    r = np.random.default_rng(seed)
    ph = r.random(6) * 6.28
    a = np.linspace(0, 2 * np.pi, na + 1)
    out = 1 + rough * (np.sin(2 * a + ph[0]) + .7 * np.sin(3 * a + ph[1]) + .4 * np.sin(5 * a + ph[2]))
    s = np.linspace(0, 1, nr + 1)
    S_, A_ = np.meshgrid(s, a, indexing="ij")
    th = S_ * 1.86                      # past the equator: the edge tucks in
    rad = np.sin(np.minimum(th, 1.86)) ** .82 * R * out[None]
    x, y = rad * np.cos(A_), rad * np.sin(A_)
    bump = amp * (np.sin(x / R * 4.3 + ph[3]) * np.sin(y / R * 4.7 + ph[4]) + .55 * np.sin(x / R * 9 + ph[5]) * np.cos(y / R * 8.3 + ph[1]))
    z = H * (.62 * np.sign(np.cos(th)) * np.abs(np.cos(th)) ** .62 + .38 * np.cos(th) + bump * np.clip(np.cos(th) + .25, 0, 1)) - .002
    p = np.stack([x, y, z], -1)
    arc = np.concatenate([np.zeros((1, na + 1)), np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=-1), 0)])
    uv = np.stack([arc * np.cos(A_), arc * np.sin(A_)], -1) / uvs
    i = np.arange((nr + 1) * (na + 1)).reshape(nr + 1, na + 1)
    q = [i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()]
    t = np.concatenate([np.stack([q[0], q[1], q[2]], 1), np.stack([q[0], q[2], q[3]], 1)])
    nn = P.vnormals(p.reshape(-1, 3), t).reshape(nr + 1, na + 1, 3)
    m = norm(nn[:, 0] + nn[:, -1]); nn[:, 0] = nn[:, -1] = m; nn[0] = norm(nn[1].mean(0))
    g = Geo().add(mat, p, nn, uv, (0, 0, .5, .62), t)
    return g, p, nn


def on_pillow(rng, p, nn, n):
    from heath import on_dome
    b, d = on_dome(rng, p, nn, int(n * 1.3))
    m = b[:, 2] > -.001
    return b[m][:n], d[m][:n]


def moss_cushion(seed=1, R=.11, H=.05, kind=26, n=5200, L=.0036, grass=22):
    """A tight cushion: so many small stars that the body is hidden; paler tips, darker in the folds."""
    from heath import star
    rng = np.random.default_rng(seed)
    g, p, nn = pillow(R, H, seed, "pl_moss", amp=.24, rough=.16, uvs=.30)
    q, d = on_pillow(rng, p, nn, n)
    n = len(q)
    fold = np.clip(.5 + (q[:, 2] / H) * .5, .35, 1)
    T = [star(k, seed * 9 + i, L * (.85 + .1 * i), 7) for i, k in enumerate([kind, kind, kind, 27 if kind == 26 else kind])]
    k = rng.choice(4, n, p=[.3, .3, .25, .15])
    for i in range(4):
        m = k == i
        g.stamp(T[i], upright(norm(d[m] + rng.normal(0, .20, (m.sum(), 3))), rng.random(m.sum()) * 6.28, rng.uniform(.75, 1.35, m.sum())), q[m] - d[m] * .0012, bends=.15, phase=rng.random(m.sum()), tint=np.clip(rng.normal(.26, .14, m.sum()) + .2 * (fold[m] - .7), 0, 1), ao=fold[m])
    b, e = on_pillow(rng, p, nn, grass)
    m = len(b)
    ribbons(g, "pl_grass", b, combed(rng, m, .8), rng.uniform(.03, .10, m), np.full(m, .0014), rng.uniform(.2, 1.2, m), rng.uniform(.2, .9, m), U(pick(rng, m, [(1, DEAD), (.8, GREEN)])), rng, segs=4)
    return g


def woolly_cushion(seed=1, R=.16, H=.07):
    from heath import woolly_sprig
    rng = np.random.default_rng(seed)
    g, p, nn = pillow(R, H, seed, "pl_woolly", amp=.28, rough=.17, uvs=.30)
    q, d = on_pillow(rng, p, nn, int(4600 * (R / .16) ** 2))
    n = len(q)
    T = [woolly_sprig(20 + i, .013 + .0015 * i) for i in range(5)]
    k = rng.integers(0, 5, n)
    for i in range(5):
        m = k == i
        g.stamp(T[i], upright(norm(d[m] + rng.normal(0, .30, (m.sum(), 3)) + WV * .25), rng.random(m.sum()) * 6.28, rng.uniform(.75, 1.3, m.sum())), q[m] - d[m] * .005, bends=.3, phase=rng.random(m.sum()), tint=np.clip(.40 + .22 * q[m, 2] / H + rng.normal(0, .10, m.sum()), 0, 1), ao=np.clip(.5 + .5 * q[m, 2] / H, .4, 1))
    return g


# ---------------------------------------------------------------------------------------------------------------- thrift
def thrift_head(seed, dead=False, R=.0125, n=22, open_=1.0):
    """A dome of small flowers, each five notched petals with a dark throat and cream anthers, standing out of a flat cup of brown papery bracts."""
    r = np.random.default_rng(seed)
    g = Geo()
    i = np.arange(n)
    ct = 1 - 1.02 * (i + .5) / n                      # the upper half only: the head is a dome, not a ball
    st, a = np.sqrt(1 - ct ** 2), i * 2.39996 + r.normal(0, .15, n)
    o = norm(np.column_stack([np.cos(a) * st, np.sin(a) * st, ct * 1.15 + .12]) + r.normal(0, .10, (n, 3)))
    c = np.column_stack([np.cos(a) * st * R * .66, np.sin(a) * st * R * .66, R * (.34 + .42 * ct)]) * r.uniform(.92, 1.08, (n, 1))
    if not dead:
        sz = R * r.uniform(.46, .56, n) * (.7 + .3 * open_)
        op = np.where(r.random(n) < .14 + .5 * (1 - open_), r.uniform(.25, .5, n), r.uniform(1.15, 1.42, n))
        corolla(g, c, o, sz, np.where(r.random(n) < .7, 18, 19), 5, ((0, .07), (.38, .17), (.76, .33), (1.0, .27)), .30, op, curl=.12, cols=3, fold=.16, spin=r.random(n) * 6.28, bend0=.95, tint=r.normal(.5, .16, n), ao0=.30, rng=r, jit=.10, notch=.62)
        for j in range(4):
            e = norm(o + .55 * r.normal(0, 1, (n, 3)))
            diamonds(g, "pl_bloom", c + o * sz[:, None] * .06, e, r.normal(0, 1, (n, 3)), sz * .40, sz * .085, 20, mid=.75, bend0=.95, bends=0, tint=.45)
    else:
        corolla(g, c, o, R * r.uniform(.42, .55, n), 4, 5, ((0, .10), (.5, .24), (1, .12)), .2, .6, spin=r.random(n) * 6.28, bend0=.95, tint=r.normal(.66, .12, n), ao0=.5, rng=r, jit=.2)
    # flowers sit in pale papery tubes; under them two rings of broad brown bracts, and a sheath down the stalk
    diamonds(g, "pl_bloom", c * [.35, .35, .3], norm(c - c * [.35, .35, .3]), o, np.linalg.norm(c - c * [.35, .35, .3], axis=1) * 1.15, np.full(n, R * .20), 4, mid=.6, fold=-.4, bend0=.95, bends=0, tint=.7)
    for k, (m, el, l, w) in enumerate(((9, .34, .80, .52), (7, .02, .62, .50), (6, -.75, .50, .36))):
        a = np.arange(m) * 2 * np.pi / m + k * .4 + r.normal(0, .08, m)
        d = norm(np.column_stack([np.cos(a), np.sin(a), np.full(m, el)]))
        diamonds(g, "pl_bloom", d * [1, 1, 0] * R * .08 + [0, 0, R * .10], d, np.column_stack([-np.cos(a) * .4, -np.sin(a) * .4, 0 * a + 1.0]), R * l * r.uniform(.9, 1.1, m), R * w, 4, mid=.55, fold=-.3, bend0=.95, bends=0, tint=r.normal(.42 - .1 * k, .1, m))
    g.join(A.blob("pl_heath", 19, R * .36, seed, z=R * .32, nu=8, nv=5, rough=.05))
    return g


def thrift(seed=1, R=.12, H=.055, heads=26, dead=.08, buds=.12, hh=(.07, .15)):
    """Sea thrift: a hard dome packed with narrow fleshy leaves, brown inside, pink heads on bare stalks leaning off the wind."""
    rng = np.random.default_rng(seed)
    g, p, nn = pillow(R, H, seed, "pl_thatch", rough=.08, amp=.10, uvs=.4)
    q, d = on_pillow(rng, p, nn, int(7600 * (R / .12) ** 2))
    n = len(q)
    d = norm(d + rng.normal(0, .30, (n, 3)) + [0, 0, .30])
    az, el = np.arctan2(d[:, 1], d[:, 0]), np.arccos(np.clip(d[:, 2], -1, 1))
    low = np.clip(1 - q[:, 2] / H, 0, 1)
    old = rng.random(n) < .08 + .28 * low
    ribbons(g, "pl_heath", q - d * .008, az, rng.uniform(.015, .028, n) * (1 + .3 * low), rng.uniform(.0014, .0021, n), np.clip(el, 0, 1.45), rng.uniform(-.3, .25, n), U(np.where(old, 29, 17)), rng, segs=2, bends=.10, ao0=1, up=.1, width=lambda t: np.clip(1.02 - t ** 5, 0, 1),
            tint=np.clip(.62 + .30 * (1 - low) + rng.normal(0, .08, n), 0, 1))
    hq, hd = on_pillow(rng, p, nn, heads * 2)
    hq, hd = hq[hq[:, 2] > H * .35][:heads], hd[hq[:, 2] > H * .35][:heads]
    F = [thrift_head(seed * 7 + i, R=.0098 + .0010 * i, open_=[1, 1, .9, .35][i]) for i in range(4)] + [thrift_head(seed * 7 + 5, True, .0100)]
    bud = A.blob("pl_bloom", 19, .0046, seed, z=.004, nu=7, nv=5, sq=1.15, v=(.4, .9)).join(A.petals("pl_heath", 19, 6, .007, .005, .5, -.2, seed))
    for i in range(len(hq)):
        L = rng.uniform(*hh)
        s = np.linspace(0, 1, 8)
        lean = norm(hd[i] * [1, 1, .4] + WV * .55 + rng.normal(0, .2, 3)) * [1, 1, 0]
        c = hq[i] + np.outer(s ** 1.6, lean) * L * rng.uniform(.25, .5) + np.outer(s, [0, 0, 1]) * L * .93 + rng.normal(0, .02, 3) * np.sin(s * 3.14)[:, None] * L
        tubes(g, "pl_heath", c[None], np.linspace(.00095, .00072, 8)[None], sides=5, uspan=U(17), v0=0, vscale=1 / L, bend=(s ** 1.4 * .9)[None], phase=rng.random(), cap=False)
        u = rng.random()
        t = F[4] if u < dead else bud if u < dead + buds else F[rng.integers(4)]
        g.stamp(t, upright(norm(c[-1] - c[-2] + [0, 0, .3 * L])[None], rng.random() * 6, rng.uniform(.85, 1.12)), c[-1:], bend0=0, bends=.95, phase=rng.random(1), tint=rng.normal(.5, .1, 1))
    return g


# ---------------------------------------------------------------------------------------------- scurvygrass, marsh marigold
def scurvy(seed=1, n=70, fl=10, R=.055):
    """Common scurvygrass: a lax cushion of round, fleshy, shining leaves, the outer ones on long stalks, white flowers in rounded bunches."""
    rng = np.random.default_rng(seed)
    g = Geo()
    T = [round_leaf(.020 + .0035 * (i % 4), seed * 9 + i, .5, 0, 0, [.18, -.16, .28, -.06][i % 4], .05, 12, pet=[1.3, 1.9, 2.4][i % 3], petr=.045, droop=.12) for i in range(8)]
    k = rng.integers(0, 8, n)
    d = np.sqrt((np.arange(n) + .5) / n)
    az, el = np.arange(n) * 2.4 + rng.normal(0, .3, n), 1.35 - 1.05 * d + rng.normal(0, .15, n)
    age = rng.random(n)
    for i in range(8):
        m = k == i
        g.stamp(T[i], lay(az[m], el[m], rng.normal(0, .25, m.sum()), rng.uniform(.8, 1.3, m.sum())), np.column_stack([np.cos(az[m]) * d[m] * R * .5, np.sin(az[m]) * d[m] * R * .5, 0 * d[m] - .002]), bends=.45, phase=rng.random(m.sum()), tint=np.where(age[m] < .12, .95, rng.normal(.55, .12, m.sum())), ao=.6 + .4 * (1 - d[m]))
    m = 13
    i = np.arange(m)
    rr = .0022 * np.sqrt(i + .3)
    c = np.column_stack([np.cos(i * 2.4) * rr, np.sin(i * 2.4) * rr, .012 - .0011 * i])
    F = []
    for v in range(3):
        f = Geo()
        r = np.random.default_rng(seed * 3 + v)
        cc = c + r.normal(0, .0006, c.shape)
        tubes(f, "pl_bloom", np.stack([np.tile([0, 0, -.001], (m, 1)), cc * [.6, .6, .55], cc], 1), np.full((m, 3), .0004), sides=3, uspan=U(29), v0=.4, vscale=9, cap=False, bend=.8)
        o = norm(np.column_stack([cc[:, :2] / .008, np.full(m, 1.0)]) + r.normal(0, .15, (m, 3)))
        corolla(f, cc, o, r.uniform(.0040, .0050, m) * np.where(i < 3, .55, 1), 20, 4, ((0, .12), (.5, .30), (.85, .36), (1, .20)), .35, np.where(i < 3, .3, 1.25), curl=.1, spin=r.random(m) * 6.28, bend0=.8, rng=r, jit=.06, ao0=.6)
        f.stamp(A.blob("pl_heath", 22, .0008, v, nu=5, nv=3), np.eye(3)[None].repeat(m, 0), cc + o * .0006, bend0=.8, bends=0)
        F.append(f)
    for i in range(fl):
        h = rng.uniform(.06, .12)
        g.join(A.headed(F[i % 3], 20 if i % 2 else 30, h, .0009, seed * 31 + i, lean=.45, hs=rng.uniform(.9, 1.3)))
        for j in range(2):      # small leaves up the stem
            a = rng.random() * 6.28
            g.stamp(T[0], lay(np.array([a]), np.array([.5]), 0, .5), np.array([[0, 0, h * rng.uniform(.2, .5)]]), bend0=.3, bends=.3)
    return g


def marigold_flower(seed):
    """Five or six separate, broad, glossy golden sepals spread nearly flat round a full ring of stamens and a few green carpels."""
    r = np.random.default_rng(seed)
    g = Geo()
    z = np.array([[0, 0, 1.0]])
    n5 = 5 if r.random() < .75 else 6
    corolla(g, np.zeros((1, 3)), z, r.uniform(.0165, .0205), 17, n5, ((0, .10), (.16, .19), (.36, .31), (.60, .385), (.80, .34), (.93, .20), (1, .07)), 1.02 + r.normal(0, .07), r.uniform(1.30, 1.50), curl=-.16, cols=3, fold=.13, spin=r.random() * 6, bend0=.8, ao0=.55, rng=r, jit=.07)
    n = 56
    a, e = r.random(n) * 6.28, r.uniform(.12, 1.12, n)
    ribbons(g, "pl_bloom", np.column_stack([np.cos(a), np.sin(a), 0 * a]) * .0014, a, r.uniform(.0050, .0078, n), np.full(n, .00115), e, -.25, U(np.full(n, 17)), r, segs=2, up=0, ao0=.55, bends=0, bend0=.8, v=(.05, .30), width=lambda t: .28 + 1.1 * t ** 4, tint=.5)
    for k in range(7):
        q = k * .9
        g.stamp(A.blob("pl_bloom", 13, .0011, seed + k, nu=5, nv=4, sq=1.6), upright(norm(np.array([[np.cos(q) * .5, np.sin(q) * .5, 1.0]])), 0, 1), np.array([[np.cos(q) * .0012, np.sin(q) * .0012, .0016]]), bend0=.8, bends=0)
    return g


def marigold(seed=1, n=34, fl=16, R=.055):
    rng = np.random.default_rng(seed)
    g = Geo()
    T = [round_leaf(.046 + .010 * (i % 3), seed * 7 + i, .80, 25, .014, [.22, .10, .34, -.06][i % 4], .06, pet=[1.0, 1.5, 1.9][i % 3], petr=.024, droop=.10) for i in range(6)]
    d = np.sqrt((np.arange(n) + .5) / n)
    for i in range(n):
        a = i * 2.4 + rng.normal(0, .25)
        g.stamp(T[i % 6], lay(np.array([a]), np.array([1.25 - .95 * d[i] + rng.normal(0, .1)]), rng.normal(0, .2, 1), rng.uniform(.75, 1.15)), np.array([[np.cos(a) * R * d[i], np.sin(a) * R * d[i], -.004]]), bends=.4, phase=rng.random(1), tint=rng.normal(.5, .10, 1), ao=.65 + .35 * (1 - d[i]))
    F = [marigold_flower(seed * 5 + i) for i in range(5)]
    for i in range(max(4, int(fl / 2.6))):          # a stout stem parts once or twice and carries three to five flowers at different heights, a bud or two among them
        a = i * 2.4 + rng.normal(0, .3)
        h = rng.uniform(.14, .23)
        s = np.linspace(0, 1, 7)
        k = rng.uniform(.25, .75) * np.sqrt((i + .5) / (fl / 2.6))
        c = np.column_stack([np.cos(a) * (R * .4 + k * h * s ** 1.5), np.sin(a) * (R * .4 + k * h * s ** 1.5), h * .62 * s])
        ph = rng.random()
        tubes(g, "pl_bloom", c[None], np.linspace(.0027, .0021, 7)[None], sides=6, uspan=U(15), v0=.3, vscale=3, bend=(s ** 1.5 * .5)[None], cap=False, phase=ph)
        m = int(rng.integers(3, 6))
        for j in range(m):
            b = a + (j - (m - 1) / 2) * 1.15 + rng.normal(0, .25)
            t0 = 1.0 if j else .72
            p0, d0 = interp(c, t0)
            o = norm(d0 * .8 + np.array([np.cos(b), np.sin(b), 0]) * rng.uniform(.35, .75) + [0, 0, .5])
            l = h * rng.uniform(.28, .62)
            q = path(rng, p0, o, l, 6, .10, up=.35)
            tubes(g, "pl_bloom", q[None], np.linspace(.0017, .0012, 6)[None], sides=5, uspan=U(29), v0=0, vscale=4, bend=np.linspace(.5, .8, 6)[None], cap=False, phase=ph)
            f = norm(norm(q[-1] - q[-2]) * .7 + WV * .1 + [0, 0, .35] + rng.normal(0, .22, 3))
            if rng.random() < .14:
                g.stamp(A.blob("pl_bloom", 17, .0050, seed + j, z=.004, nu=8, nv=6, sq=1.1, v=(.0, .5)), upright(f[None], 0, 1), q[-1:], bend0=.8, bends=0, tint=.35)
            else:
                g.stamp(F[rng.integers(5)], upright(f[None], rng.random() * 6, rng.uniform(.8, 1.12)), q[-1:], bend0=.0, bends=1, phase=rng.random(1), tint=rng.normal(.5, .08, 1))
        e = norm(np.array([np.cos(a + 1.5), np.sin(a + 1.5), .5]))
        g.stamp(T[3], lay(np.array([a + rng.normal(0, .8)]), np.array([.35]), 0, .62), c[-1:] - [0, 0, .002], bend0=.4, bends=.3)
        _ = e
    return g


# ----------------------------------------------------------------------------------------------------------- cottongrass
def cotton_tuft(seed, L=.036, form=0, hairs=80):
    """One spikelet of silk, running along +Y: sheets of drawn hair round a soft core, and loose hairs that catch the light. form 0 tight .. 3 blown."""
    r = np.random.default_rng(seed)
    g = Geo()
    cu, cv = (form % 2) * .5, .5 - (form // 2) * .5
    n = [7, 8, 8, 9][form]
    S, X = np.meshgrid(np.linspace(0, 1, 5), np.linspace(-1, 1, 3), indexing="ij")
    sag = [.10, .16, .22, .30][form]
    for k in range(n):
        ro = k * np.pi / n + r.normal(0, .1)
        x, y = X * .5 * L * 1.15, S * L * 1.12
        z = (r.normal(0, .07) + .10 * np.cos(X * 1.5) * r.choice([-1, 1])) * L * np.sin(S * np.pi * .8)
        c, s = np.cos(ro), np.sin(ro)
        p = np.stack([x * c - z * s, y * r.uniform(.88, 1.06), x * s + z * c], -1)
        p[..., 2] -= sag * L * S ** 2
        rad = np.stack([p[..., 0], 0 * S + L * .12, p[..., 2] + sag * L * S ** 2], -1)
        i = np.arange(15).reshape(5, 3)
        a, b, e, f = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
        flip = r.random() < .5
        uv = np.stack([cu + .25 + .249 * X * (-1 if flip else 1), cv + .5 * (.05 + .94 * S)], -1)
        nn, tr = norm(rad + [0, 0, L * .25]), np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, f], 1)])
        q, m = p.reshape(-1, 3), nn.reshape(-1, 3)
        fl = (np.cross(q[tr[:, 1]] - q[tr[:, 0]], q[tr[:, 2]] - q[tr[:, 0]]) * m[tr].sum(1)).sum(1) < 0       # every face looks outwards, as its normals do
        tr[fl] = tr[fl][:, ::-1]
        g.add("pl_cotton", p, nn, uv, np.stack([.8 + .2 * S, 0 * S + .5, 0 * S + .5, .72 + .28 * S], -1).reshape(-1, 4), tr)
    sp = [.45, .75, 1.05, 1.45][form]
    a, q = r.random(hairs) * 6.28, r.random(hairs) ** .6
    d = np.column_stack([np.cos(a) * np.sin(sp * q), np.cos(sp * q), np.sin(a) * np.sin(sp * q)])
    Q = [0 * d]
    w = r.normal(0, .35, (hairs, 3))
    ln = L * r.uniform(.75, 1.25, hairs)
    for k in range(4):
        d = norm(d + w * .4 + np.array([0, .10, -sag * .9]) * (k / 3))
        Q.append(Q[-1] + d * (ln / 4)[:, None])
    strands(g, "pl_heath", np.stack(Q, 1), r.uniform(.00022, .00042, hairs), 25, up=r.normal(0, 1, (hairs, 3)), bend=np.linspace(.8, 1, 5)[None].repeat(hairs, 0), tint=.55, width=lambda t: 1 - .7 * t, rnd=.9, v=(.3, 1))
    m = 6
    b = np.arange(m) * 1.05
    diamonds(g, "pl_heath", np.zeros((m, 3)), norm(np.column_stack([np.cos(b) * .4, 0 * b + 1, np.sin(b) * .4])), np.tile([0, 1.0, 0], (m, 1)), .011, .0042, 29, bend0=.8, bends=0)
    return g


COT = {}


def cotton(seed=1, n=9, leaves=90, R=.10, H=.34, g=None, at=None):
    """Common cottongrass: 3-5 nodding tufts of silk to a stem; leaves channelled, wine-red towards the tip."""
    rng = np.random.default_rng(seed)
    g = g or Geo()
    p, a, d = clump_xy(rng, leaves, R)
    p = p if at is None else p + at[:2]
    z0 = 0 if at is None else at[2]
    blades(g, rng, np.column_stack([p, np.full(leaves, z0 - .005)]), combed(rng, leaves, .9), rng.uniform(.12, .32, leaves), rng.uniform(.0018, .0034, leaves), rng.uniform(.05, .5, leaves), rng.uniform(.3, 1.3, leaves), pick(rng, leaves, [(.4, [28, 3, 7]), (.4, [26, 27, 13]), (.2, DEAD)]), 6, cols=3, aoh=.14, ao0=.25)
    if not COT:
        COT.update({(f, i): cotton_tuft(40 + 7 * f + i, .031 + .002 * i, f) for f in range(4) for i in range(2)})
    for i in range(n):
        h = rng.normal(H, .05)
        s = np.linspace(0, 1, 8)
        k = rng.uniform(.15, .4)
        q0 = np.append(p[rng.integers(leaves)], z0 - .005)
        c = q0 + np.outer(s ** 2.2, WV * k + rng.normal(0, .06, 3) * [1, 1, 0]) * h + np.outer(s, [0, 0, h])
        ph = rng.random()
        tubes(g, "pl_heath", c[None], np.linspace(.0013, .0009, 8)[None], sides=5, uspan=U(20), v0=0, vscale=1 / h, bend=(s ** 1.5 * .8)[None], phase=ph, cap=False)
        form = rng.choice(4, p=[.25, .35, .28, .12])
        for j in range(rng.integers(3, 5)):
            hd = WIND_AZ + rng.normal(0, .55)
            st = c[-1] + np.array([np.cos(hd), np.sin(hd), -.45 - .5 * rng.random()]) * rng.uniform(.004, .018)
            tubes(g, "pl_heath", np.array([c[-1], (c[-1] + st) / 2 + [0, 0, .003], st])[None], np.full((1, 3), .0005), sides=3, uspan=U(20), v0=.6, vscale=5, bend=.8, phase=ph, cap=False)
            g.stamp(COT[int(np.clip(form + rng.integers(-1, 2), 0, 3)), rng.integers(2)], lay(np.array([hd]), np.array([rng.uniform(-.75, .10)]), rng.random(1) * 6.28, rng.uniform(.8, 1.15)), st[None], bend0=0, bends=1, phase=np.array([ph]))
    return g


def deergrass(seed=1, n=150, R=.045, H=.20, tawny=.5):
    """Trichophorum: a tight tuft of wiry stems, each with a tiny brown head; green in July, fox-red by September. It colours whole bogs."""
    rng, g = np.random.default_rng(seed), Geo()
    p, a, d = clump_xy(rng, n, R, .8)
    hd = np.arctan2(np.sin(a) * d + .35 * np.sin(WIND_AZ), np.cos(a) * d + .35 * np.cos(WIND_AZ)) + rng.normal(0, .5, n)
    dry = rng.random(n) < tawny
    blades(g, rng, np.column_stack([p, np.full(n, -.008)]), hd, rng.normal(H, .035, n) * (1 - .25 * d), rng.uniform(.0010, .0017, n), .04 + .6 * d * rng.uniform(.5, 1.1, n), rng.uniform(.1, .9, n),
           np.where(dry, rng.choice([24, 25, 20, 21, 19], n), rng.choice([28, 3, 12, 13, 16], n)), 4, width=lambda t: 1 - .55 * t, aoh=.10, ao0=.25)
    return g


def asphodel(seed=1, H=.20):
    """Bog asphodel: an upright spike of starry yellow flowers, orange when spent, over a fan of small sword leaves."""
    rng, g = np.random.default_rng(seed), Geo()
    m = 7
    blades(g, rng, np.zeros((m, 3)), rng.normal(0, .2, m) + np.pi * (np.arange(m) % 2), rng.uniform(.06, .13, m), rng.uniform(.0030, .0045, m), rng.uniform(.1, .7, m), rng.uniform(.2, .8, m), rng.choice([2, 6, 28, 24], m), 4, cols=3)
    ax = path(rng, [0, 0, 0], [.08, 0, 1], H, 6, .05)
    tubes(g, "pl_heath", ax[None], np.linspace(.0011, .0008, 6)[None], sides=3, uspan=U(30), v0=0, vscale=1 / H, bend=np.linspace(0, 1, 6)[None], cap=False)
    k = 13
    t = np.linspace(.62, .99, k)
    c, d = [np.array(q) for q in zip(*[interp(ax, x) for x in t])]
    o = np.stack([perp(rng, d[i], 1.05 - .5 * (t[i] - .62) / .37, i * 2.4) for i in range(k)])
    for q in range(k):
        B = basis(o[q:q + 1])[0]
        an = np.arange(6) * np.pi / 3
        dr = norm(np.cos(an)[:, None] * B[:, 0] + np.sin(an)[:, None] * B[:, 2] + o[q] * .45)
        diamonds(g, "pl_heath", np.repeat((c[q] + o[q] * .004)[None], 6, 0), dr, np.repeat(o[q:q + 1], 6, 0), .0068 * (1.1 - .5 * (t[q] - .62) / .37), .0024, 22, mid=.5, bend0=.8, bends=0)
    return g


def bog_patch(size=1.0, seed=1, dens=1.0, mat="pl_bogfloor", wide=1.0, stars=1.0):
    """Peat bog without its cotton (that is scattered on top, never tiled): a wet lawn of sphagnum, loose sedge, deergrass, a little straw."""
    from heath import star
    rng, g, hf, z, lush = base(size, seed, mat)
    A_ = size * size
    m = int(420 * A_ * dens)
    r = z(np.column_stack([tile_points(rng, m, size, clump=.6, nclump=max(1, int(5 * A_)), r=.09), np.zeros(m)]))
    blades(g, rng, r, combed(rng, m, .5), rng.uniform(.08, .26, m), rng.uniform(.0016, .003, m) * wide, rng.uniform(.05, .6, m), rng.uniform(.3, 1.4, m), pick(rng, m, [(.58, [28, 3, 7, 6]), (.28, [26, 27, 13, 12]), (.14, DEAD)]), 5 if wide < 2 else 3, aoh=.12)
    straw(g, rng, z, int(190 * A_ * dens), size, (.05, .15), (.0014 * wide, .003 * wide))
    T_ = [deergrass(seed * 5 + i, int([150, 100, 130][i] / wide ** .9), [.045, .032, .055][i], [.20, .15, .23][i], [.2, .35, .6][i]) for i in range(3)]
    if wide > 1.2:
        for t in T_:      # fewer, wider wires for the middle distance
            q = t.merged("pl_grass"); c0 = q[0][:, :2].copy(); q[0][:, :2] = c0 * (1 + .25 * (wide - 1))
    p = tile_points(rng, int(3.6 * A_ * min(1, dens * 1.5)), size, clump=.7, nclump=max(1, int(.8 * A_)), r=.16)
    k = rng.integers(0, 3, len(p))
    for i in range(3):
        q = p[k == i]
        g.stamp(T_[i], euler(rng.random(len(q)) * 6.283, np.abs(rng.normal(0, .08, len(q))), rng.uniform(.7, 1.3, len(q)) * (1 + .12 * (wide - 1))), np.column_stack([q, hf(q)]), phase=rng.random(len(q)), tint=rng.normal(.5, .1, len(q)))
    if stars:
        S_ = [star(27, 60 + i, .011, 8) for i in range(2)] + [star(26, 70, .010, 8)]
        sprinkle(g, rng, S_, 900 * A_ * stars, size, hf, .3, (.8, 1.4), where=lambda q: np.clip(1.5 * lush(q) - .1, 0, 1), clump=.5, r=.06, nc=9)
        sprinkle(g, rng, [asphodel(seed * 3 + i, [.17, .22][i]) for i in range(2)], 2.5 * A_, size, hf, .1, (.8, 1.2), clump=.8, r=.10, nc=1)
    return g


# --------------------------------------------------------------------------------------------------------------- angelica
LFT = {}


def leaflet(seed, i):
    k = (seed, i)
    if k not in LFT:
        LFT[k] = leafm(f"angel{i % 3}", teeth=8, tooth=.20, wide=[.92, 1.05, .85][i % 3], cup=.16, droop=.16 + .06 * i, wave=.018, twist=(-1) ** i * .10, seed=seed * 7 + i)
    return LFT[k]


def angelica_leaf(seed, L=.55, order=3):
    """Two or three times divided: 30-55 sharp-toothed leaflets, the last of each spray three-lobed; an inflated sheath at the foot. +Y."""
    r = np.random.default_rng(seed)
    g = Geo()
    q = path(r, [0, 0, 0], [0, 1, .40], L, 11, .05, gravity=.40)
    s = np.linspace(0, 1, 11)
    tubes(g, "pl_bloom", q[None], (np.interp(s, [0, .3, .5, .8, 1], [.0062, .0052, .0040, .0024, .0014]) * L / .5)[None], sides=7, uspan=U(15), v0=.42, vscale=.7, bend=(s * .4)[None], cap=False)
    tubes(g, "pl_bloom", q[:4][None] + [0, 0, .003], (np.array([.55, 1.25, .95, .30]) * .017 * L / .5)[None], sides=9, uspan=U(26), v0=0, vscale=3.2, bend=.03, cap=False)     # sheath

    def spray(p, d, l, lv, upv):
        """A stalk with pairs of leaflets (lv 0) or pairs of smaller sprays (lv 1)."""
        x = norm(np.cross(d, upv))
        qq = path(r, p, d, l, 5, .05, gravity=.12)
        tubes(g, "pl_bloom", qq[None], (np.linspace(.0024, .0012, 5) * (l / .16) ** .5)[None], sides=4, uspan=U(29), v0=.4, vscale=2, bend=.45, cap=False)
        n = 2 if lv == 0 else 2
        for i in range(n):
            u = (.38 + .34 * i) if lv == 0 else (.30 + .36 * i)
            pp, dd = interp(qq, u)
            for sg in (-1, 1):
                e = norm(x * sg + dd * (.55 + .2 * i) + upv * r.normal(0, .06))
                if lv == 1 and i == 0:
                    spray(pp, e, l * .62, 0, upv)
                else:
                    lf(pp, e, l * (.50 if lv == 0 else .44) * (1 - .12 * i), upv)
        pp, dd = interp(qq, 1.0)
        m = l * (.62 if lv == 0 else .46)
        lf(pp, dd, m, upv)
        for sg in (-1, 1):       # side lobes of the end leaflet
            lf(pp - dd * .004, norm(dd + x * sg * .85), m * .66, upv)

    def lf(p, d, l, upv):
        g.stamp(leaflet(seed % 3, r.integers(5)), basis(d[None], norm(upv + r.normal(0, .16, 3))) * np.clip(l, .028, .095) * r.uniform(.9, 1.12), p[None], bend0=.5, bends=.4, phase=r.random(1), tint=r.normal(.5, .10, 1))
    for i, u in enumerate((.46, .66, .82)):
        p, d = interp(q, u)
        x = norm(np.cross(d, [0, 0, 1.0]))
        upv = norm(np.cross(x, d))
        for sg in (-1, 1):
            spray(p, norm(x * sg + d * .50 + [0, 0, .05]), L * (.42 - .11 * i) * r.uniform(.92, 1.08), 1 if i < order - 1 else 0, upv)
    p, d = interp(q, 1.0)
    spray(p, d, L * .24, 0, norm(np.cross(norm(np.cross(d, [0, 0, 1.0])), d)))
    return g


def umbel(seed, R=.075, rays=36, kind="flower"):
    """A dome of tight round umbellets. kind: flower (greenish white), green (swelling fruit), seed (brown ribbed fruits, rays bare)."""
    r = np.random.default_rng(seed)
    g = Geo()
    i = np.arange(rays)
    ct = 1 - 1.12 * (i + .5) / rays
    st, a = np.sqrt(1 - ct ** 2), i * 2.39996
    o = norm(np.column_stack([np.cos(a) * st, np.sin(a) * st, ct]) + r.normal(0, .045, (rays, 3)))
    e = o * R * r.uniform(.93, 1.05, rays)[:, None]
    dead = kind == "seed"
    t = np.linspace(0, 1, 4)[None, :, None]
    m = e[:, None] * t + np.array([0, 0, .06 * R]) * np.sin(np.pi * t)
    tubes(g, "pl_bloom", m, np.full((rays, 4), .0010) * [1.2, 1, .9, .8], sides=4, uspan=U(16 if dead else 29), v0=.4, vscale=3, bend=.85, cap=False)
    T = []
    rr = R * (.165 if kind != "seed" else .19)
    for k in range(4):
        u = Geo()
        nf = {"flower": 40, "green": 26, "seed": 15}[kind]
        j = np.arange(nf)
        cz = 1 - 1.55 * (j + .5) / nf
        s2, b = np.sqrt(1 - cz ** 2), j * 2.4 + k
        f = norm(np.column_stack([np.cos(b) * s2, np.sin(b) * s2, cz]) + r.normal(0, .08, (nf, 3)))
        if kind == "flower":
            LG.bells(u, f * rr * r.uniform(.72, .92, nf)[:, None], f, rr * .34, 12, r.uniform(.6, 1.0, nf), 2, bend0=0, tint=r.normal(.55, .15, nf), n=5, wid=1.3, twist=r.random(nf) * 6)
            diamonds(u, "pl_bloom", f * rr * .35, f, r.normal(0, 1, (nf, 3)), rr * .5, rr * .24, 13, mid=.6, bends=0, tint=.45)
            u.join(A.blob("pl_bloom", 13, rr * .62, k, nu=8, nv=6, rough=.10, v=(.2, .9)))
        elif kind == "green":
            needles(u, "pl_bloom", f * rr * .30, f, r.normal(0, 1, (nf, 3)), rr * .85, rr * .42, 13, mid=.55, bends=0, tint=r.normal(.5, .15, nf), thick=.7)
        else:
            keep = r.random(nf) < .8
            tubes(u, "pl_bloom", np.stack([0 * f, f * rr * .72], 1), np.full((nf, 2), .0005), sides=3, uspan=U(16), v0=.6, vscale=3, cap=False)
            needles(u, "pl_bloom", f[keep] * rr * .68, norm(f[keep] + r.normal(0, .2, (keep.sum(), 3))), r.normal(0, 1, (keep.sum(), 3)), .0075, .0046, 14, mid=.5, bends=0, tint=r.normal(.5, .16, keep.sum()), thick=.45)
        T.append(u)
    k = r.integers(0, 4, rays)
    for w in range(4):
        q = k == w
        g.stamp(T[w], upright(norm(o[q] + [0, 0, .25]), r.random(q.sum()) * 6.28, r.uniform(.88, 1.12, q.sum())), e[q], bend0=.9, bends=0, tint=r.normal(.5, .08, q.sum()), ao=np.clip(.7 + .4 * o[q, 2], .5, 1))
    return g


def angelica(seed=1, H=1.35, heads=5, leaves=10, kind="flower"):
    """Garden angelica, the hvonn of the Faroes: a ribbed, wine-flushed stem, big divided leaves from swollen sheaths, domed green-white umbels."""
    rng = np.random.default_rng(seed)
    g = Geo()
    S = 26
    t = np.linspace(0, 1, S)
    k = H / 1.35
    c = np.outer(t ** 1.6, WV) * H * .10 + np.outer(t, [0, 0, H * .84]) - [0, 0, .03] + np.column_stack([np.sin(t * 7 + seed) * .008, np.cos(t * 6 + seed) * .008, 0 * t]) * H
    dead = kind == "seed"
    st = 16 if dead else 15
    N_ = [.24, .46, .66, .84]
    if heads:
        th = np.linspace(0, 2 * np.pi, 23)
        rib = 1 + .035 * np.cos(th * 11)[None].repeat(S, 0)
        nd = np.exp(-((t[:, None] - np.array(N_)) / .018) ** 2).sum(1)
        tubes(g, "pl_bloom", c[None], (np.interp(t, [0, .06, .3, .7, 1], [.024, .0195, .0165, .0115, .0065]) * (1 + .22 * nd) * k)[None], sides=22, uspan=U(st), v0=0, vscale=1 / H, wob=rib[None], bend=(t ** 2 * .35)[None])
    nb = leaves if not heads else int(leaves * .6)
    for i in range(leaves):
        basal = i < nb
        if dead and (not basal or i % 2):
            continue
        L = (rng.uniform(.52, .72) if basal else [.42, .34, .26, .20][(i - nb) % 4] * rng.uniform(.9, 1.1)) * k
        p = c[0] + [0, 0, .035] if basal else interp(c, N_[(i - nb) % 4])[0]
        a = i * 2.4 + rng.normal(0, .25)
        g.stamp(angelica_leaf(seed * 11 + i, L, 3 if L > .4 * k else 2), lay(np.array([a]), np.array([rng.uniform(.30, .75) - (.5 if dead else 0) if basal else .45])), p[None], bend0=0 if basal else .2, bends=.7, phase=rng.random(1), tint=(.05 if dead else .5) + rng.normal(0, .06, 1))
    form = {"flower": ["flower", "flower", "green", "flower", "green", "flower"], "seed": ["seed"] * 6}[kind]
    for i in range(heads):
        if i == 0:
            p, d = c[-1], norm(c[-1] - c[-3]); q = path(rng, p, d, H * .13, 6, .04); R = .090
        else:
            j = [3, 2, 3, 1, 2][i - 1]
            p, d = interp(c, N_[j])
            az = i * 2.2 + seed
            q = path(rng, p, perp(rng, d, .60, az), H * rng.uniform(.24, .36) * (1.25 - .3 * j / 3), 9, .05, up=.40); R = rng.uniform(.055, .078)
            tubes(g, "pl_bloom", q[:4][None], (np.array([.5, 1.2, 1.0, .4]) * .015 * k)[None], sides=9, uspan=U(16 if dead else 26), v0=0, vscale=4, bend=.25, cap=False)
        s = np.linspace(0, 1, len(q))
        tubes(g, "pl_bloom", q[None], np.linspace(.0062, .0040, len(q))[None] * k, sides=9, uspan=U(st), v0=.55 + .1 * i % .3, vscale=.6, bend=(.35 + .4 * s)[None])
        g.stamp(umbel(seed * 13 + i, R * k, 42 if i == 0 else 32, form[i]), upright(norm(q[-1] - q[-2])[None]), q[-1:], bend0=.0, bends=1, phase=rng.random(1))
    return g


# ---------------------------------------------------------------------------------------------------------------- bracken
def pinnules(g, root, d, nr, L, W, age, strip, bend, phase, tint, curl, lobes=0):
    """Flat, blunt segments on a pinna's midrib, broadest where they join it. lobes > 0: their own margins are cut into round lobes."""
    N = len(root)
    if N == 0:
        return
    x = norm(np.cross(d, nr))
    if lobes == 0:
        t = np.array([0, .55, .86, 1.0]); w = np.array([1.0, .82, .50, .12])
    else:
        n = lobes * 2 + 2
        t = np.linspace(0, 1, n); w = (1 - t) ** .75 * np.where(np.arange(n) % 2, 1.0, .52); w[0], w[-1] = .7, .05
    n = len(t)
    c = -curl[:, None] * t[None] ** 2
    mid = root[:, None] + d[:, None] * (L[:, None] * t[None])[..., None] + nr[:, None] * (c * L[:, None])[..., None]
    hw = W[:, None] * w[None] / 2
    dn = -hw * .22                       # margins turned down a little
    P3 = np.stack([mid - x[:, None] * hw[..., None] + nr[:, None] * dn[..., None], mid + x[:, None] * hw[..., None] + nr[:, None] * dn[..., None]], 2)
    N3 = np.stack([norm(nr[:, None] - x[:, None] * .35 + d[:, None] * (2 * curl[:, None] * t[None])[..., None]), norm(nr[:, None] + x[:, None] * .35 + d[:, None] * (2 * curl[:, None] * t[None])[..., None])], 2)
    u = U(np.broadcast_to(np.asarray(strip), (N,)))
    um, ud = u.mean(1)[:, None], (u[:, 1:] - u[:, :1]) / 2
    v = np.clip(age[:, None] + .035 * t[None], .004, .996)
    uv = np.stack([np.stack([um - ud * w[None] * .95, v], -1), np.stack([um + ud * w[None] * .95, v], -1)], 2)
    f = lambda a: np.broadcast_to(np.asarray(a, float), (N,))[:, None] + 0 * t[None]  # noqa: E731
    col = np.repeat(np.stack([f(bend), f(phase), f(tint), 1 - .25 * (1 - t[None]) + 0 * f(0)], -1)[:, :, None], 2, 2)
    i = np.arange(n * 2).reshape(n, 2)
    a, b, e, h = i[:-1, 0], i[:-1, 1], i[1:, 1], i[1:, 0]
    tr = np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, h], 1)])
    g.add("pl_bloom", P3, N3, uv, col.reshape(-1, 4), (tr[None] + (np.arange(N) * n * 2)[:, None, None]).reshape(-1, 3))


def frond(seed, H=.95, mode="green", pairs=15):
    """One bracken frond: a stiff bare stalk, then a flat triangle held nearly level, straight tapering pinnae in pairs, the lowest divided again."""
    r = np.random.default_rng(seed)
    g = Geo()
    S = 26
    dead = mode == "dead"
    t = np.linspace(0, 1, S)
    st = r.uniform(.25, .36)                     # share of the length that is bare stalk
    flat_ = r.uniform(.80, 1.30)                 # how far the blade is laid over from the vertical
    pit = r.uniform(.04, .16) + flat_ * P.smooth(t, st - .16, st + .14) + (r.uniform(.25, .60) if not dead else .9) * P.smooth(t, .60, 1.05)
    LL = H * 1.75
    d = np.column_stack([np.sin(pit), r.uniform(.05, .16) * np.sin(4 * t + seed), np.cos(pit)])
    q = np.vstack([[0, 0, -.02], np.cumsum(norm(d[1:]) * LL / (S - 1), 0)])
    str_ = 28 if dead or mode == "autumn" and r.random() < .5 else 29
    tubes(g, "pl_bloom", q[None], (np.interp(t, [0, .08, st, .8, 1], [.0050, .0036, .0028, .0012, .0005]) * H / .95)[None], sides=6, uspan=U(str_), v0=0, vscale=1.2, bend=(t ** 1.5 * .6)[None], phase=.5, cap=False)
    B = LL * (1 - st)
    ph = r.random()
    age0 = {"green": r.choice([.03, .06, .11, .19, .28], p=[.33, .32, .2, .1, .05]), "young": .02, "autumn": r.uniform(.22, .50), "dead": r.uniform(.74, .90)}[mode]
    A1 = dict(root=[], d=[], nr=[], L=[], W=[], age=[], bend=[], phase=[], tint=[], curl=[]); A2 = {k: [] for k in A1}
    ribs = []
    for i in range(pairs):
        s = (i / pairs) ** .90
        l = B * (.47 * (1 - s) ** .92 + .012) * r.uniform(.92, 1.05)
        for sg in (-1, 1):
            if r.random() < (.15 if dead else .02):
                continue
            l1 = l * (r.uniform(.86, 1.08) if dead or r.random() < .92 else r.uniform(.45, .7))      # one in twelve is bitten or broken short
            u = st + (1 - st) * np.clip(s * .97 + .006 * sg + r.normal(0, .006), 0, .985)
            p, dd = interp(q, u)
            x = norm(np.cross(dd, [0, 0, 1.0])) * sg
            up = norm(np.cross(x * sg, dd))
            e = norm(x + dd * (.22 + .55 * s) + up * r.normal(.10, .10) + dd * r.normal(0, .09))
            n = int(np.clip(l1 / .0135, 4, 24))
            tt = np.linspace(0, 1, 6)
            dr = r.uniform(.14, .36) if not dead else r.uniform(.4, .9)
            sw = r.normal(.05, .07)          # the tip swings towards the frond's own
            c = p + np.outer(tt, e) * l1 + np.outer(tt ** 2, dd) * l1 * sw - np.outer(tt ** 2.2, up) * l1 * dr
            if dead:
                c = c + np.outer(tt ** 2, r.normal(0, .12, 3)) * l1
            ribs.append((c, l1, u))
            pa = r.normal(0, .06) + (.18 * r.random() if mode == "autumn" else 0)
            uu = (np.arange(n) + .6) / (n + .4)
            pc = np.stack([np.interp(uu, tt, c[:, k]) for k in range(3)], 1)
            pd = norm(np.stack([np.interp(uu + .03, tt, c[:, k]) - np.interp(uu - .03, tt, c[:, k]) for k in range(3)], 1))
            xx = norm(np.cross(pd, up))
            nn = norm(np.cross(xx, pd))
            for s2 in (-1, 1):
                k = r.random(n) < (.86 if dead else .985)
                m = k.sum()
                w = l1 / n
                pl = np.maximum((.27 * l1 * (1 - uu) ** .85 * np.minimum(1, .72 + 1.4 * uu) + .0045), .005)[k] * r.uniform(.92, 1.06, m)
                big = l1 > .085
                D = A2 if big else A1
                D["root"].append(pc[k]); D["d"].append(norm(xx[k] * s2 + pd[k] * (.30 + .45 * uu[k][:, None]) + nn[k] * r.normal(0, .05 + .18 * dead, (m, 1)))); D["nr"].append(norm(nn[k] + r.normal(0, .06 + .30 * dead, (m, 3))))
                D["L"].append(pl); D["W"].append(np.full(m, w * (.98 if not dead else .72)))
                grad = {"young": 0 * uu[k], "green": .10 * uu[k] ** 3 * r.random(), "autumn": .20 * uu[k] ** 1.3 + .22 * s, "dead": .06 * uu[k]}[mode]
                D["age"].append(np.clip(age0 + pa + grad + r.normal(0, .018 if mode in ("green", "young") else .035, m), .005, .955))
                D["bend"].append(.6 * u ** 1.5 + .3 * uu[k]); D["phase"].append(np.full(m, (ph + .13 * i + .3 * (sg > 0)) % 1)); D["tint"].append(r.normal(.5, .08, m)); D["curl"].append(r.uniform(.02, .16, m) + (.5 * r.random(m) if dead else .12 * (mode == "autumn")))
    for l_, D in ((0, A1), (2, A2)):
        if D["root"]:
            Z = {k: np.concatenate(v) for k, v in D.items()}
            pinnules(g, strip=np.where(r.random(len(Z["L"])) < .5, 9, 10) if mode not in ("green", "young") else (9 if seed % 3 else 10), lobes=l_, **Z)
    Q = np.array([c for c, _, _ in ribs])
    strands(g, "pl_bloom", Q, np.array([.0012 + .006 * l for _, l, _ in ribs]), str_, up=[0, 0, 1.0], bend=np.array([.6 * u ** 1.5 for _, _, u in ribs])[:, None] + np.linspace(0, .3, 6)[None], width=lambda x: 1 - .7 * x)
    m = 11                                  # the last hand's breadth: plain segments straight on the stalk, shrinking to the point
    for sg in (-1, 1):
        uu = np.linspace(.90, .995, m) + sg * .002
        z = [interp(q, x) for x in uu]
        pc, pd = np.array([a_ for a_, _ in z]), np.array([b_ for _, b_ in z])
        x = norm(np.cross(pd, [0, 0, 1.0])) * sg
        pinnules(g, pc, norm(x + pd * np.linspace(.5, 1.0, m)[:, None]), norm(np.cross(x * sg, pd)), np.linspace(.040, .010, m) * H, np.full(m, .0115 * H), np.clip(age0 + r.normal(.02, .02, m), .005, .95), 9 if mode not in ("green", "young") or seed % 3 else 10, .6, ph, .5, np.full(m, .1))
    e = q[-4:]
    pinnules(g, e[-1:], norm(e[-1] - e[-2])[None], np.array([[0, 0, 1.0]]), np.array([.02]), np.array([.007]), np.array([min(.95, age0 + .1)]), 9, .6, ph, .5, np.array([.1]))
    return g


PRESS = np.array([[[1.0, 0, .75], [0, 1, 0], [0, 0, .13]]])       # last year's frond, pressed down over its foot by the snow


def bracken(seed=1, n=8, H=(.7, 1.05), kind="green", R=.30, fallen=2, young=2):
    """A clump, never one height: tall fronds, half-grown ones between, last year's brown ones fallen flat underneath."""
    rng = np.random.default_rng(seed)
    g = Geo()
    K = {"green": ["green"], "autumn": ["autumn", "autumn", "autumn", "green", "dead"], "dead": ["dead"]}[kind]

    def put(f, xy, h, m=None):
        M = P.rot_z(np.array([h]))
        g.stamp(f, M if m is None else M @ m, np.array([[*xy, 0.0]]), phase=rng.random(1), tint=rng.normal(.5, .09, 1))
    for i in range(n):
        hh = rng.uniform(*H) * (rng.uniform(.45, .75) if i % 3 == 2 else 1)
        f = frond(seed * 20 + i, hh, K[i % len(K)], pairs=int(rng.integers(12, 18)))
        a = i * 2.39996 + rng.normal(0, .5)
        d = R * np.sqrt((i + .3) / n) * rng.uniform(.6, 1.15)
        put(f, (np.cos(a) * d, np.sin(a) * d), np.arctan2(np.sin(a) + .45 * np.sin(WIND_AZ), np.cos(a) + .45 * np.cos(WIND_AZ)) + rng.normal(0, .35))
    for i in range(young if kind == "green" else 0):
        put(frond(seed * 20 + 300 + i, rng.uniform(.24, .42), "young", pairs=10), rng.normal(0, R * .8, 2), rng.random() * 6.28)
    for i in range(fallen):                 # laid down: the whole frond turned over its foot
        f = frond(seed * 20 + 400 + i, rng.uniform(.5, .8), "dead", pairs=11)
        put(f, rng.normal(0, R * .7, 2), rng.random() * 6.28, PRESS)
    return g


def bracken_stand(seed=1, D=1.6, n=34, kind="green"):
    """A closed stand about D across that overlaps its neighbours: fronds shoulder to shoulder over dead litter, the canopy .5 to 1.15 m high and uneven,
    thinning to young fronds at the rim."""
    rng = np.random.default_rng(seed)
    g = Geo()
    F = [frond(seed * 50 + i, h, m, pairs=p) for i, (h, m, p) in enumerate(((1.10, "green", 16), (.98, "green", 15), (.88, "green", 15), (.80, "green", 14), (.70, "green", 13), (.60, "green", 13), (.36, "young", 10)))]
    Dd = [frond(seed * 50 + 20 + i, .62, "dead", pairs=11) for i in range(3)]
    R = D / 2
    for i in range(n):
        a = i * 2.39996 + rng.normal(0, .3)
        r_ = R * np.sqrt((i + .5) / n)
        k = int(np.clip(rng.normal(1.2 + 3.6 * (r_ / R) ** 2.5, 1.3), 0, 6))
        h = WIND_AZ + rng.normal(0, 1.15) if r_ < R * .6 else np.arctan2(np.sin(a) + .5 * np.sin(WIND_AZ), np.cos(a) + .5 * np.cos(WIND_AZ)) + rng.normal(0, .5)
        g.stamp(F[k], P.rot_z(np.array([h])) * rng.uniform(.88, 1.1), np.array([[np.cos(a) * r_, np.sin(a) * r_, 0]]), phase=rng.random(1), tint=rng.normal(.5, .10, 1))
    for i in range(n // 3):
        a, r_ = rng.random() * 6.28, R * np.sqrt(rng.random()) * .8
        g.stamp(Dd[i % 3], P.rot_z(np.array([rng.random() * 6.28])) @ PRESS, np.array([[np.cos(a) * r_, np.sin(a) * r_, rng.uniform(.01, .10)]]), phase=rng.random(1), tint=rng.normal(.5, .1, 1))
    return g


BUILD = {}
for i, c in enumerate("abc"):
    BUILD[f"PL_heather_flower_{c}"] = lambda i=i: LG.bush(Geo(), np.random.default_rng(201 + i), (0, 0, 0), [.25, .17, .33][i], [.30, .21, .36][i], LG.FLOWER, [950, 1350, 1050][i], 0 if i < 1 else 1, low=.18, skirt=1.4)
    BUILD[f"PL_moss_cushion_{c}"] = lambda i=i: moss_cushion(301 + i, [.11, .07, .16][i], [.055, .038, .070][i], [26, 26, 27][i], [13000, 5600, 21000][i])
    BUILD[f"PL_thrift_{c}"] = lambda i=i: thrift(401 + i, [.12, .085, .17][i], [.055, .042, .068][i], [32, 17, 60][i])
    BUILD[f"PL_bracken_green_{c}"] = lambda i=i: bracken(571 + i, [8, 5, 9][i], [(.42, .92), (.30, .66), (.50, 1.05)][i])
for i, c in enumerate("ab"):
    BUILD[f"PL_heather_green_{c}"] = lambda i=i: LG.bush(Geo(), np.random.default_rng(211 + i), (0, 0, 0), [.25, .18][i], [.28, .21][i], LG.GREENK, [820, 1100][i], 1 if i else 0, low=.18, skirt=1.2)
    BUILD[f"PL_heather_winter_{c}"] = lambda i=i: LG.bush(Geo(), np.random.default_rng(221 + i), (0, 0, 0), [.25, .18][i], [.28, .21][i], LG.WINTER, [900, 1000][i], 1, low=.18, skirt=1.0)
    BUILD[f"PL_heather_flower_8m_{c}"] = lambda i=i: heath_cover(265 + i, LG.FLOWER, 8.0, 270, 3.4, (.20, .36), 3, 1.30)
    BUILD[f"PL_heather_green_8m_{c}"] = lambda i=i: heath_cover(275 + i, LG.GREENK, 8.0, 270, 3.4, (.18, .32), 3, 1.30, other=.05)
    BUILD[f"PL_bog_8m_{c}"] = lambda i=i: cover(bog_patch, 8.0, 475 + i, dens=.34, wide=2.2, stars=0)
    BUILD[f"PL_heather_flower_drift_{c}"] = lambda i=i: heath_drift(239 + 7 * i, LG.FLOWER)
    BUILD[f"PL_heather_green_drift_{c}"] = lambda i=i: heath_drift(240 + 7 * i, LG.GREENK)
    BUILD[f"PL_heather_green_2m_{c}"] = lambda i=i: heath_patch(2.0, 238 + 9 * i, LG.GREENK, 7.5, (.17, .28), (.17, .30), 560, 2)
    BUILD[f"PL_woolly_cushion_{c}"] = lambda i=i: woolly_cushion(321 + i, [.16, .10][i], [.075, .055][i])
    BUILD[f"PL_scurvygrass_{c}"] = lambda i=i: scurvy(421 + i, [80, 46][i], [11, 5][i], [.055, .040][i])
    BUILD[f"PL_marigold_{c}"] = lambda i=i: marigold(431 + i, [38, 22][i], [24, 12][i])
    BUILD[f"PL_cottongrass_{c}"] = lambda i=i: cotton(441 + i, [9, 5][i], [90, 60][i])
    BUILD[f"PL_bracken_autumn_{c}"] = lambda i=i: bracken(581 + i, [8, 6][i], [(.55, 1.0), (.4, .85)][i], "autumn")
    BUILD[f"PL_angelica_flower_{c}"] = lambda i=i: angelica(591 + i, [1.45, 1.05][i], [6, 4][i], [12, 9][i])
    BUILD[f"PL_bog_2m_{c}"] = lambda i=i: bog_patch(2.0, 455 + i, .75)
for i, c in enumerate("abc"):
    BUILD[f"PL_heather_flower_4m_{c}"] = lambda i=i: heath_cover(261 + i, LG.FLOWER)
    BUILD[f"PL_heather_green_4m_{c}"] = lambda i=i: heath_cover(271 + i, LG.GREENK, other=.05)
    BUILD[f"PL_bog_4m_{c}"] = lambda i=i: cover(bog_patch, 4.0, 471 + i, dens=.85, wide=1.25, stars=0)
for i, c in enumerate("abcdef"):
    BUILD[f"PL_bog_1m_{c}"] = lambda i=i: bog_patch(1.0, 451 + i)
    if i < 4:
        BUILD[f"PL_heather_flower_1m_{c}"] = lambda i=i: heath_patch(1.0, [231, 232, 281, 282][i], LG.FLOWER)
        BUILD[f"PL_heather_green_1m_{c}"] = lambda i=i: heath_patch(1.0, [235, 244, 283, 284][i], LG.GREENK)
BUILD["PL_heather_winter_1m_a"] = lambda: heath_patch(1.0, 236, LG.WINTER)
BUILD["PL_heather_flower_2m_a"] = lambda: heath_patch(2.0, 237, LG.FLOWER, 7.5, (.17, .28), (.18, .31), 560, 2)
BUILD["PL_thrift_seed_a"] = lambda: thrift(411, .12, .05, 26, dead=.95, buds=0)
BUILD["PL_bracken_dead_a"] = lambda: bracken(585, 8, (.5, .95), "dead")
for i, c in enumerate("abc"):
    BUILD[f"PL_bracken_stand_{c}"] = lambda i=i: bracken_stand(591 + i, [1.6, 1.8, 1.4][i], [34, 40, 27][i])
BUILD["PL_angelica_seed_a"] = lambda: angelica(595, 1.5, 6, 12, "seed")
BUILD["PL_angelica_leaves_a"] = lambda: angelica(596, 1.1, 0, 12)

if __name__ == "__main__":
    for k in sys.argv[1:] or BUILD:
        g = BUILD[k]()
        g.save(f"{P.OUT}/{k}.glb", k)
        lo, hi = g.bounds()
        print(k, g.tris, "tris", np.round(lo, 3), np.round(hi, 3), flush=True)

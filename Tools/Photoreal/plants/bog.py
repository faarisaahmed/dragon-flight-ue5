"""The wet of the bog: sphagnum hummocks and peat pools. python3 bog.py [names]
A pool brings its own ground: a lip of moss 4-6 cm above the land with the water lying in it 1-2 cm above the land, so nothing has to be dug;
it wants ground flatter than 3 degrees."""
import sys
import numpy as np
import plib as P
import parts as A
from grass import blades, combed, pick, sprinkle, OLIVE, DEAD, WIND_AZ
from herbs import cotton, deergrass, asphodel
from parts import U, euler
from plib import Geo, norm, smooth, strands, vnormals

CELL = .75     # metres of moss in one quarter of pl_sphagnum


def heads(g, rng, p, n, uv, s=.0062, k=9, tint=.5, sink=.25):
    """Capitula: at every point p (normal n) a little star of k pointed branches, coloured by the picture just where it stands."""
    N = len(p)
    B = P.basis(n, roll=rng.random(N) * 6.28)          # Y = normal
    x, z = B[..., 0], B[..., 2]
    a = np.arange(k) * 2.39996
    el = np.linspace(1.15, .25, k)                     # rising to the middle
    sc = s * rng.uniform(.75, 1.25, N)
    P_, N_, U_, T_ = [], [], [], []
    for i in range(k):
        d = (x * np.cos(a[i]) + z * np.sin(a[i])) * np.sin(el[i]) + n * np.cos(el[i])
        t = np.cross(n, d); t = norm(t + 1e-6)
        r = sc[:, None] * (.75 + .25 * np.sin(el[i]))
        o = p - n * sc[:, None] * sink
        m = o + d * r * .55
        w = r * .22
        up = norm(np.cross(t, d)); up *= np.sign((up * n).sum(1, keepdims=True))
        q = np.stack([o, m - t * w, m + t * w, o + d * r + n * r * .06], 1)
        P_.append(q); N_.append(np.stack([n, norm(up - t * .5 + n * .5), norm(up + t * .5 + n * .5), norm(d + n)], 1))
        c = uv + np.stack([np.cos(a[i]) * .0022 * np.ones(N), np.sin(a[i]) * .0022 * np.ones(N)], 1)
        U_.append(np.stack([uv, c, c, c], 1)); T_.append(np.array([[0, 1, 2], [1, 3, 2]]) + 4 * i)
    q, nn, u, t = np.concatenate(P_, 1), np.concatenate(N_, 1), np.concatenate(U_, 1), np.concatenate(T_)
    ao = np.tile([.7, .9, .9, 1.0], k)
    c = np.stack(np.broadcast_arrays(np.zeros((N, 4 * k)), rng.random((N, 1)), rng.normal(tint, .10, (N, 1)), ao[None]), -1)
    g.add("pl_sphagnum", q, nn, u, c.reshape(-1, 4), (t[None] + (np.arange(N) * 4 * k)[:, None, None]).reshape(-1, 3))


def hummock(seed=1, R=.30, H=.13, cell=0, nh=2600, grass=40):
    """A soft hump of sphagnum with sedge, deergrass and a cranberry thread or two growing through it."""
    rng, g = np.random.default_rng(seed), Geo()
    ph = rng.random(6) * 6.28
    n, m = 22, 56
    th = np.linspace(0, 2 * np.pi, m + 1)
    r = np.linspace(0, 1, n + 1) ** .8
    rim = 1 + .16 * np.sin(th + ph[0]) + .12 * np.sin(2 * th + ph[1]) + .07 * np.sin(3 * th + ph[2]) + .04 * np.sin(7 * th + ph[3])
    rim[-1] = rim[0]

    def surf(q, t):
        x = np.column_stack([np.cos(t), np.sin(t)]) * (q * np.interp(np.mod(t, 2 * np.pi), th, rim))[:, None] * R
        b = P.tile_noise(x + 1, 2.0, seed + 3, 14, 3)
        z = H * (1 - q ** 2) ** 1.25 * (.55 + .95 * b) - .03 * q ** 6
        return np.column_stack([x, z])
    Q, TT = np.meshgrid(r, th, indexing="ij")
    p = surf(Q.ravel(), TT.ravel())
    i = np.arange(p.shape[0]).reshape(n + 1, m + 1)
    a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
    tri = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    nr = vnormals(p, tri)
    nr[i[:, -1]] = nr[i[:, 0]] = norm(nr[i[:, -1]] + nr[i[:, 0]]); nr[i[0]] = nr[i[0]].mean(0) / np.linalg.norm(nr[i[0]].mean(0))
    cx, cy = (cell % 2) * .5 + .25, .5 - (cell // 2) * .5 + .25          # v runs up in our files
    UV = lambda x: np.column_stack([cx + np.clip(x[:, 0] / CELL * .5, -.24, .24), cy + np.clip(x[:, 1] / CELL * .5, -.24, .24)])  # noqa: E731
    ao = np.clip(.55 + .45 * p[:, 2] / H, .35, 1)
    g.add("pl_sphagnum", p, nr, UV(p), np.column_stack([0 * ao, 0 * ao, 0 * ao + .5, ao]), tri)
    q, t = np.sqrt(rng.random(nh)) * .97, rng.random(nh) * 2 * np.pi
    s = surf(q, t); e = .006
    fx, fy = surf(np.clip(q + e, 0, 1), t), surf(q, t + e)
    nn = np.cross(fx - s, fy - s); nn = norm(np.where(np.linalg.norm(nn, axis=1, keepdims=True) < 1e-12, [0, 0, 1.0], nn)); nn *= np.sign(nn[:, 2:] + 1e-9)
    heads(g, rng, s, nn, UV(s))
    k = grass
    s = surf(np.sqrt(rng.random(k)) * .95, rng.random(k) * 6.28)
    blades(g, rng, s - [0, 0, .004], combed(rng, k, .6), rng.uniform(.08, .24, k), rng.uniform(.0014, .0028, k), rng.uniform(.05, .6, k), rng.uniform(.3, 1.4, k), pick(rng, k, [(.5, [28, 3, 7, 6]), (.2, OLIVE), (.3, DEAD)]), 5, aoh=.10)
    for j in range(2):
        s = surf(rng.uniform(.2, .8, 1), rng.random(1) * 6.28)
        g.stamp(deergrass(seed * 9 + j, 80, .028, .17, .6), euler(rng.random(1) * 6, np.array([.1])), s)
    return g


def pool(seed=1, R=.8, rows=0):
    """A peat pool: still brown water with a bitten edge, black peat below the lip, a rim of moss with sedge and cotton leaning over it."""
    rng, g = np.random.default_rng(seed), Geo()
    ph = rng.random(8) * 6.28
    m = 144
    th = np.linspace(0, 2 * np.pi, m + 1)
    w = 1 + .24 * np.sin(2 * th + ph[0]) + .15 * np.sin(3 * th + ph[1]) + .09 * np.sin(5 * th + ph[2]) + .045 * np.sin(9 * th + ph[3]) + .025 * np.sin(17 * th + ph[4])
    w[-1] = w[0]
    edge = np.column_stack([np.cos(th), np.sin(th)]) * (R * w)[:, None]
    out = norm(edge)
    # water: a flat sheet that runs under the lip
    rr = np.array([0, .35, .7, .9, 1.0, 1.06])
    p = np.stack([np.column_stack([edge * k, np.full(m + 1, .014)]) for k in rr])
    i = np.arange(p.shape[0] * (m + 1)).reshape(p.shape[0], m + 1)

    def quads(i):
        a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
        return np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    q = p.reshape(-1, 3)
    g.add("pl_bogwater", q, np.tile([0, 0, 1.0], (len(q), 1)), q[:, :2] / 1.1, (0, 0, .5, 1), quads(i))
    # the lip: from under the water up to the moss and out to the land
    do = np.array([-.035, -.004, .008, .020, .045, .085, .14, .20, .28, .38, .50]) * (.8 + .25 * R)
    hz = np.array([-.004, .012, .030, .046, .056, .058, .050, .036, .018, -.004, -.030])
    b = P.tile_noise(edge / R * .8 + 2, 4.0, seed + 5, 12, 3)
    L = np.stack([np.column_stack([edge + out * (d * (.75 + .5 * b))[:, None], h * (.70 + .6 * b) if h > .012 else 0 * b + h]) for d, h in zip(do, hz)])
    L[3:9, :, 2] += .010 * (P.tile_noise(L[3:9, :, :2].reshape(-1, 2) + 4, 8.0, seed + 8, 80, 2).reshape(6, m + 1) - .5)
    j = np.arange(L.shape[0] * (m + 1)).reshape(L.shape[0], m + 1)
    lq, lt = L.reshape(-1, 3), quads(j)
    ln = vnormals(lq, lt); ln[j[:, -1]] = ln[j[:, 0]] = norm(ln[j[:, -1]] + ln[j[:, 0]])
    ao = np.repeat(np.array([.3, .4, .55, .8, 1, 1, 1, 1, .9, .8, .7]), m + 1)
    g.add("pl_bogfloor", lq, ln, lq[:, :2] / 1.5 + rng.random(2), np.column_stack([0 * ao, 0 * ao, 0 * ao + .5, ao]), lt)

    def on_lip(n, lo, hi):      # rows lo..hi of the lip
        k, f = rng.integers(0, m, n), rng.uniform(lo, hi, n)
        a, t = np.floor(f).astype(int), (f % 1)[:, None]
        s = (rng.random(n))[:, None]
        return (L[a, k] * (1 - t) + L[a + 1, k] * t) * (1 - s) + (L[a, k + 1] * (1 - t) + L[a + 1, k + 1] * t) * s, ln[j[a, k]], th[k]
    # moss heads thick on the lip, thinning outwards; every hand's breadth its own kind
    area = 2 * np.pi * R * .24
    n = int(area * 8200)
    s, nn, t = on_lip(n, 2.2, 7.6)
    kind = P.tile_noise(s[:, :2] + 4, 8.0, seed + 21, 26, 2)
    kind = (kind.argsort().argsort() / n * 4).astype(int).clip(0, 3)
    c = np.column_stack([(kind % 2) * .5 + .25, .5 - (kind // 2) * .5 + .25]) + np.mod(s[:, :2] / CELL * .5 + 9, .44) - .22
    heads(g, rng, s - nn * .001, norm(nn + [0, 0, .3]), c, k=7)
    # floating moss and drowned stems at the edge
    f = int(70 * R)
    k = rng.integers(0, m, f)
    q = np.column_stack([edge[k] * (1 - np.abs(rng.normal(0, .10, f)))[:, None], np.full(f, .0155)])
    c = np.column_stack([np.full(f, .25), np.full(f, .75)]) + rng.uniform(-.2, .2, (f, 2))
    heads(g, rng, q, np.tile([0, 0, 1.0], (f, 1)), c, s=.009, k=8, sink=0)
    # sedge along the edge, half of it leaning out over the water
    n = int(260 * R)
    cl = rng.integers(0, m, max(4, int(9 * R)))
    k = np.where(rng.random(n) < .7, cl[rng.integers(0, len(cl), n)] + rng.integers(-5, 6, n), rng.integers(0, m, n)) % m
    s = L[3, k] + np.column_stack([out[k] * rng.uniform(-.01, .10, n)[:, None], np.zeros(n)]); s[:, 2] = np.minimum(s[:, 2], .05)
    hd = np.where(rng.random(n) < .5, th[k] + np.pi, WIND_AZ) + rng.normal(0, .7, n)
    blades(g, rng, s, hd, rng.uniform(.14, .40, n), rng.uniform(.0018, .0036, n), rng.uniform(.05, .6, n), rng.uniform(.4, 1.6, n), pick(rng, n, [(.6, [28, 3, 7, 6]), (.18, [26, 27, 13]), (.22, DEAD)]), 6, cols=3, aoh=.14)
    n = int(16 * R)
    s, _, _ = on_lip(n, 4, 8)
    for a in range(3):
        q = s[a::3]
        g.stamp(deergrass(seed * 7 + a, 100, [.04, .03, .035][a], [.20, .15, .23][a], [.35, .5, .7][a]), euler(rng.random(len(q)) * 6.28, .1 * rng.random(len(q)), rng.uniform(.7, 1.2, len(q))), q - [0, 0, .004], phase=rng.random(len(q)))
    for a in range(int(2.5 * R + 1)):
        q, _, _ = on_lip(1, 4, 7)
        cotton(seed * 11 + a, rng.integers(0, 4), 26, .05, .30, g, q[0])
    q, _, _ = on_lip(int(6 * R), 4, 8)
    g.stamp(asphodel(seed), euler(rng.random(len(q)) * 6.28, .1 * rng.random(len(q))), q)
    return g


BUILD = {}
for i, c in enumerate("abcd"):
    BUILD[f"PL_bog_hummock_{c}"] = lambda i=i: hummock(811 + i, [.36, .26, .32, .42][i], [.15, .11, .18, .13][i], [2, 1, 0, 3][i], [5200, 2900, 4300, 6800][i], [40, 22, 30, 55][i])
    if i < 3:
        BUILD[f"PL_bog_pool_{c}"] = lambda i=i: pool(821 + i, [.62, 1.0, 1.45][i])

if __name__ == "__main__":
    for k in sys.argv[1:] or BUILD:
        g = BUILD[k]()
        g.save(f"{P.OUT}/{k}.glb", k)
        lo, hi = g.bounds()
        print(k, g.tris, "tris", np.round(lo, 3), np.round(hi, 3), flush=True)

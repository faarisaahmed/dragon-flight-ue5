"""Floors of heath and bog, tiling, 2K = 1.5 m: pl_heathfloor (litter, moss, a little peat) and pl_bogfloor (sphagnum lawn between wet black peat).
Every patch of the kit shows its own cut of these pictures (turned and shifted, plib.floor), and they carry no light or dark blotch wider than about
25 cm: a blotch that comes back in every tile is what the eye finds from the air. Moss001, Moss003 and Moss004 of ambientCG (CC0); straws painted.
python3 tex_floor.py"""
import numpy as np
from scipy import ndimage as ndi
import texlib as T
from tex_ground import straws
S = 2048


def even(c, sig=150, k=.92):
    """Takes the slow variation of brightness and hue out of a tiling picture."""
    m = c.reshape(-1, 3).mean(0)
    b = np.stack([ndi.gaussian_filter(c[..., i], sig, mode="wrap") for i in range(3)], -1)
    return c * (m / np.maximum(b, 1e-4)) ** k


def scan(n, rep=3):
    """A scan repeated so that it lies at its true size (one scan is about 0.5 m), each copy turned."""
    s = S // rep
    c, h = T.acg(n, "Color", size=(s, s)), T.acg(n, "Displacement", data=True, size=(s, s))
    r = np.random.default_rng(5)
    C, H = np.zeros((S, S, 3), np.float32), np.zeros((S, S), np.float32)
    W = np.zeros((S, S), np.float32)
    # overlapping turned copies, blended by height, so that the scan's own repeat is gone
    for i in range(rep + 1):
        for j in range(rep + 1):
            k = r.integers(4)
            a, b = np.rot90(c, k), np.rot90(h, k)
            q = 2 * s
            a, b = np.tile(a, (2, 2, 1)), np.tile(b, (2, 2))
            y, x = np.mgrid[0:q, 0:q] / q * 2 - 1
            w = np.clip(1.0 - np.hypot(x, y), 0, 1) ** 2 * np.exp(2.2 * (b - b.mean()) * 2) + 1e-6
            iy, ix = (np.arange(q) + int(i * S / (rep + 1)) + r.integers(-60, 60)) % S, (np.arange(q) + int(j * S / (rep + 1)) + r.integers(-60, 60)) % S
            g = np.ix_(iy, ix)
            W[g] += w ** 3; C[g] += a * (w ** 3)[..., None]; H[g] += b * w ** 3
    return C / W[..., None], H / W


def heads(rng, sz, step, wrap=True):
    """A lawn of sphagnum from above: thousands of little heads (capitula) about 1 cm wide. -> which head, height 0..1, shape between the heads"""
    from scipy.spatial import cKDTree
    m = int((sz / step) ** 2 * 1.15)
    q = rng.random((m, 2)) * sz
    tr = cKDTree(q, boxsize=sz)
    for _ in range(3):       # even the spacing a little
        d, j = tr.query(q, k=2); v = q - q[j[:, 1]]; v = (v + sz / 2) % sz - sz / 2
        q = (q + v / np.maximum(d[:, 1:], 1e-3) * np.clip(step * .66 - d[:, 1:], 0, step) * .5) % sz; tr = cKDTree(q, boxsize=sz)
    Y, X = np.mgrid[0:sz, 0:sz].astype(np.float32)
    d, j = tr.query(np.column_stack([Y.ravel(), X.ravel()]), k=2, workers=4)
    f1, f2, id_ = d[:, 0].reshape(sz, sz), d[:, 1].reshape(sz, sz), j[:, 0].reshape(sz, sz)
    dy, dx = Y - q[id_, 0], X - q[id_, 1]
    dy, dx = (dy + sz / 2) % sz - sz / 2, (dx + sz / 2) % sz - sz / 2
    head = np.clip((f2 - f1) / (step * .51), 0, 1) ** .6                                  # 0 between the heads
    ray = .80 + .20 * np.cos(7 * np.arctan2(dy, dx) + rng.random(m)[id_] * 6.28) * np.clip(f1 / 5, 0, 1)
    return q, id_, head, head * (.55 + .45 * np.exp(-(f1 / (step * .234)) ** 2)) * ray


RED, OCHRE, OLIVE, GREEN, LIME = [np.array(c) for c in ((.130, .050, .034), (.150, .112, .040), (.118, .118, .036), (.082, .098, .034), (.150, .165, .050))]


def bog(rng, n, lm, c1, h1):
    q, id_, head, hc = heads(rng, S, S / 150)
    m = len(q)
    iq = tuple(np.clip(q.astype(int), 0, S - 1).T)
    a, e = n(230, 21, 5)[iq] + rng.normal(0, .55, m), n(240, 22, 5)[iq] + rng.normal(0, .45, m)
    pal = np.where(e[:, None] > 1.15, RED, np.where(a[:, None] > .45, OCHRE, np.where(a[:, None] > -.75, OLIVE, GREEN)))
    pal = pal * rng.uniform(.75, 1.25, (m, 1))
    sp = pal[id_] * (.25 + 1.0 * hc)[..., None]
    pt = lm(c1) * np.array([.026, .018, .0115])
    w = T.smooth_(n(210, 23, 6) + .8 * (head - .5), -1.0, -.35)[..., None]                 # open black peat, in the dips only
    b = even(np.clip(sp * w + pt * (1 - w), .006, .4), 150, .8)
    hh = ((hc * .35 + .3 + .10 * n(210, 23, 6)) * w[..., 0] + h1 * .10 * (1 - w[..., 0])).astype(np.float32)
    col, hh = straws(b.astype(np.float32), hh, 1900, [(.19, .135, .066), (.115, .072, .040), (.24, .185, .10), (.055, .037, .024)], rng, L=(60, 260), W=(2, 4))
    ro = .34 + .18 * ndi.gaussian_filter(np.asarray(h1), 2) + (.24 + .24 * head) * w[..., 0]      # the peat is under a film of water, the dips between the heads are wet
    T.save("pl_bogfloor", np.clip(col, .006, .6).astype(np.float32), T.normal(ndi.gaussian_filter(hh, .8, mode="wrap") * 24 * (.25 + .75 * w[..., 0]), 1.4, wrap=True), ro.astype(np.float32), ao=np.clip(.5 + .6 * hh, .3, 1))


def hummocks():
    """pl_sphagnum: four cells of 0.75 m (lime, ochre, wine red, all mixed), for the hummocks and pool edges; pl_bogwater: still brown water."""
    C = S // 2
    col, nor, ro, ao = np.zeros((S, S, 3), np.float32), np.zeros((S, S, 3), np.float32), np.zeros((S, S), np.float32), np.zeros((S, S), np.float32)
    mixes = [((LIME, .62), (GREEN, .22), (OLIVE, .16)), ((OCHRE, .66), (OLIVE, .22), (RED, .12)), ((np.array([.150, .068, .042]), .50), (RED * .8, .16), (OCHRE, .22), (OLIVE, .12)), ((OLIVE, .40), (OCHRE, .24), (RED, .18), (LIME, .18))]
    for i, mx in enumerate(mixes):
        rng = np.random.default_rng(50 + i)
        q, id_, head, hc = heads(rng, C, C / 68)
        m = len(q)
        big = T.noise((C, C), 330, 60 + i, 4)[tuple(np.clip(q.astype(int), 0, C - 1).T)] * .5 + rng.normal(0, .6, m)      # kinds stand in groups
        big = big.argsort().argsort() / m
        k = np.searchsorted(np.cumsum([w for _, w in mx])[:-1], big)
        pal = np.array([c for c, _ in mx])[k] * rng.uniform(.72, 1.25, (m, 1))
        s = np.s_[(i // 2) * C:(i // 2 + 1) * C, (i % 2) * C:(i % 2 + 1) * C]
        col[s] = pal[id_] * (.42 + .92 * hc)[..., None] * (1 + .10 * T.noise((C, C), 200, 70 + i, 4))[..., None]
        nor[s] = T.normal(ndi.gaussian_filter(hc, .8, mode="wrap") * 9, 1.4, wrap=True); ro[s] = .50 + .28 * head; ao[s] = .45 + .55 * hc
    T.save("pl_sphagnum", np.clip(col, .006, .6), nor, ro, ao=ao)
    r = T.noise((1024, 1024), 260, 90, 5)
    w = np.array([.0105, .0066, .0038]) * (1 + .25 * T.noise((1024, 1024), 300, 91, 4))[..., None]
    T.save("pl_bogwater", np.clip(w, .003, .05).astype(np.float32), T.normal(r.astype(np.float32) * .55, 1.0, wrap=True), np.full((1024, 1024), .06, np.float32) + .02 * np.clip(r, 0, 1), res="1k")


if __name__ == "__main__":
    rng = np.random.default_rng(11)
    c1, h1 = scan("Moss001"); c4, h4 = scan("Moss004"); c3, h3 = scan("Moss003")
    n = lambda px, s, o=4: T.noise((S, S), px, s, o)  # noqa: E731
    lm = lambda c: np.clip(T.lum(c) / T.lum(c).mean(), .15, 3)[..., None]  # noqa: E731
    # heath: old needles and leaf litter (grey-brown), cushions of green and golden moss a hand wide, peat in between
    lit = lm(c1) ** 1.1 * np.array([.078, .055, .032])
    g = T.smooth_(n(200, 3), -.6, 1.1)[..., None]
    ms = lm(c3) * (np.array([.070, .076, .024]) * (1 - g) + np.array([.100, .078, .030]) * g)
    w = T.smooth_(n(190, 4, 6) + (h3 - h3.mean()) * 4, .1, 1.3)[..., None] * .8
    b = even(np.clip(lit * (1 - w) + ms * w, .008, .4))
    hh = ((h1 * .5 - .1) * (1 - w[..., 0]) + h3 * w[..., 0]).astype(np.float32)
    col, hh = straws(b.astype(np.float32), hh, 5200, [(.17, .120, .064), (.12, .075, .042), (.22, .17, .10), (.085, .054, .032), (.13, .11, .075)], rng, L=(40, 190), W=(2, 5))
    T.save("pl_heathfloor", np.clip(col * .62, .008, .6).astype(np.float32), T.normal(ndi.gaussian_filter(hh, 1, mode="wrap") * 26, 1.4, wrap=True), np.full((S, S), .9, np.float32), ao=np.clip(.45 + .7 * hh, .3, 1))
    bog(rng, n, lm, c1, h1)
    hummocks()

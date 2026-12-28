"""Turf as a real layer: grown as a soft volume on every ledge wide and flat enough to hold soil, thick, bulging over the lip,
then grass as real blades."""
import numpy as np
import torch
from scipy import ndimage as ndi

from geo import DEV, Grid


def grow(S, lo, h, N, thick=(.08, .24), zmin=9., cover=.62, width=1.25, log=print, steep=.68):
    """-> volume (negative inside the turf) or None. N: the piece's noise."""
    occ = S < 0
    n = np.array(S.shape)
    top = occ.copy()
    top[:, :, :-1] &= ~occ[:, :, 1:]
    top[:, :, -1] = False
    m = min(int(1.1 / h), n[2] - 3)         # room above for grass
    I = np.argwhere(top)
    fl = occ.reshape(-1)
    base = (I[:, 0] * n[1] + I[:, 1]) * n[2] + I[:, 2]
    above = sum(fl[base + np.minimum(k, n[2] - 1 - I[:, 2])].astype("i2") for k in range(2, m + 1))
    I = I[above <= m * .12]
    # a ledge: enough up-facing rock about it (on a coarser grid)
    k = 2
    c = np.zeros(-(-n // k), "f4")
    np.add.at(c, tuple((I // k).T), 1. / k ** 3)
    w = ndi.gaussian_filter(c, (width * .5 / h / k, width * .5 / h / k, .35 / h / k), truncate=2.2) * k * np.sqrt(2 * np.pi) * .35 / h / k * k
    P = torch.tensor(I.astype("f4") * h + np.array(lo, "f4"), device=DEV)
    g = Grid([q + h * (k - 1) / 2 for q in lo], h * k, torch.tensor(w.astype("f4"), device=DEV))
    wide = g(P).cpu().numpy()
    f = lambda s, salt: (N.fbm(P * s, 3, salt) * 4.2).cpu().numpy()          # about unit spread
    z = P[:, 2].cpu().numpy()
    pat = f(.14, 800)
    want = wide + .16 * pat + (cover - .5) * .6 + np.clip((z - zmin) / 25, -.4, .12)
    ok = (want > steep) & (z > zmin + 2 * pat)
    log("turf seeds", int(ok.sum()), f"{ok.sum() * h * h:.0f} m2")
    if ok.sum() < 200:
        return None
    t = thick[0] + (thick[1] - thick[0]) * np.clip(.5 + .28 * f(.25, 810) + .22 * f(.45, 820), 0, 1)
    t = np.maximum(t, 1.05 * h)[ok]
    I = I[ok]
    A = np.zeros(tuple(n), bool)

    def put(J):
        J = J[((J >= 0) & (J < n)).all(1)]
        A[J[:, 0], J[:, 1], J[:, 2]] = True
    for q in range(int(np.ceil(thick[1] / h)) + 1):
        s = t > q * h
        put(I[s] + [0, 0, 1 + q])
    # over the lip: out a hand's breadth, and hanging down a little
    r = max(1, int(round(.08 / h)))
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if (dx or dy) and dx * dx + dy * dy <= r * r + .5:
                put(I + [dx, dy, 1])
                put(I[pat[ok] > -.3] + [dx, dy, 0])
    A &= ~occ
    T = ndi.gaussian_filter((A | (occ & ndi.binary_dilation(A, iterations=2))).astype("f4"), .85, truncate=2.5)
    return .5 - T


def tufts(P, N, area, rng, dens=32., length=(.12, .42), keep=None, colour=None, droop=1., most=None, fat=1.):
    """Blades of grass standing on turf samples. P, N, area per turf face -> verts, normals, faces, uv."""
    w = area.copy()
    rim = np.clip(1 - np.abs(N[:, 2] - .45) / .4, 0, 1)      # the lip of the turf: long, hanging
    w = w * (1 + 2.2 * rim)
    if keep is not None:
        w = w * keep
    tot = w.sum()
    k = int(tot * dens)
    if most:
        k = min(k, int(most / 27))
    if k < 1:
        return None
    pick = rng.choice(len(w), k, p=w / tot)
    p, n = P[pick] + rng.normal(size=(k, 3)) * .04, N[pick]
    nb = 9
    p = np.repeat(p, nb, 0)
    n = np.repeat(n, nb, 0)
    big = np.repeat(np.clip(rng.random(k) ** 1.5 + .45 * rim[pick], 0, 1.3), nb)
    M = len(p)
    a = rng.uniform(0, 2 * np.pi, M)
    out = np.stack([np.cos(a), np.sin(a), np.zeros(M)], 1)
    p = p + out * rng.uniform(0, .09, M)[:, None]
    L = (length[0] + (length[1] - length[0]) * big) * rng.uniform(.6, 1.25, M)
    wind = np.array([.35, .22, 0]) * droop
    # start along the ground's normal (never straight down), lean out, bend by weight and wind
    d0 = n * .55 + np.array([0, 0, .7]) + out * rng.uniform(.15, .8, M)[:, None] + wind * rng.uniform(.3, 1, M)[:, None]
    d0 /= np.linalg.norm(d0, axis=1, keepdims=True)
    side = np.cross(d0, rng.normal(size=(M, 3)))
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    Wd = fat * rng.uniform(.0042, .0085, M) * (1 + .8 * big)
    g = np.array([0, 0, -1.])
    bend = rng.uniform(.45, 1.5, M) * droop * (1 + .9 * np.repeat(rim[pick], nb))
    pts = [p + d0 * (L * s)[:, None] + (g + wind * .7) * (L * bend * s * s * .6)[:, None] - n * .02 * (s == 0) for s in (0., .55, 1.)]
    v = np.stack([pts[0] - side * Wd[:, None], pts[0] + side * Wd[:, None], pts[1] - side * Wd[:, None] * .8, pts[1] + side * Wd[:, None] * .8, pts[2]], 1).reshape(-1, 3)
    b = np.arange(M)[:, None, None] * 5
    f = (np.array([[0, 1, 3], [0, 3, 2], [2, 3, 4]])[None] + b).reshape(-1, 3)
    # the face that is lit from above is the front one
    q = np.einsum("ij,ij->i", np.cross(pts[1] - pts[0], side), np.array([0, 0, .8]) + n * .5) > 0
    f = np.where(np.repeat(q, 3)[:, None], f[:, ::-1], f)
    nn = np.repeat(d0 * .25 + np.array([0, 0, .8]) + n * .5, 5, 0)
    nn /= np.linalg.norm(nn, axis=1, keepdims=True)
    tint = rng.integers(0, 64, k) if colour is None else np.clip(colour[pick] * 40 + rng.normal(size=k) * 9, 0, 63).astype(int)
    u = np.repeat((np.clip(np.repeat(tint, nb) + rng.integers(-3, 4, M), 0, 63) + .5) / 64, 5)
    t = np.tile(np.array([1, 1, .45, .45, 0.]) * .94 + .03, M)
    return v.astype("f4"), nn.astype("f4"), f.astype("i4"), np.stack([u, t], 1).astype("f4")


def blade_strip(path, seed=3):
    """64 blade colours side by side, base (dark, brown) to tip (bleached): the palette is measured from sea-cliff turf photographs."""
    from PIL import Image
    rng = np.random.default_rng(seed)
    H, W = 128, 512
    im = np.zeros((H, W, 3), "f4")
    g = np.array([[.070, .105, .022], [.095, .125, .030], [.125, .145, .042], [.150, .150, .050], [.185, .160, .065], [.250, .205, .095], [.330, .280, .155]])
    pr = np.array([.20, .22, .20, .14, .10, .08, .06])
    order = np.sort(rng.choice(len(g), 64, p=pr))
    for k in range(64):
        c = g[order[k]] * rng.uniform(.8, 1.2)
        tip = c * 1.15 + np.array([.07, .05, .015]) * rng.uniform(.2, 1.2)
        base = c * .55 + np.array([.02, .012, .004])
        s = np.linspace(0, 1, H)[:, None]       # 0 at the picture's top = tip
        col = tip * (1 - s) ** 1.5 + c * (1 - (1 - s) ** 1.5 - s ** 2.5) + base * s ** 2.5
        x = np.abs(np.linspace(-1, 1, W // 64))
        im[:, k * 8:k * 8 + 8] = col[:, None] * (1.08 - .16 * x)[None, :, None] * rng.uniform(.92, 1.08, (H, 1, 1))
    s = np.where(im <= .0031308, im * 12.92, 1.055 * np.clip(im, 1e-9, 1) ** (1 / 2.4) - .055)
    Image.fromarray((np.clip(s, 0, 1) * 255 + .5).astype("u1")).save(path, quality=95)

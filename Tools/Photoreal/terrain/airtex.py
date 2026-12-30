"""Textures of the low land out of CC0 drone scans (Poly Haven) -> Data/Photoreal/Ground/Low/.   bl.py --cmd python3 airtex.py [name ...]

T_Low<Name>_diff.jpg    what the scan adds to a colour: linear mean 0.35 everywhere (nothing wider than 9 m is left in it), so BaseColor = palette * texture / 0.35
T_Low<Name>_nor_gl.jpg  its normals (OpenGL)        T_Low<Name>_disp.png   its relief, 16 bit, metres in low.json
T_LowFell_rock.jpg      where Fell shows rock       T_LowHag.png           peat hags: R height (0 floor of the gutter, 1 top), G the bare face, B the pools on the floor"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(ROOT, "Data", "Photoreal", "_cache", "polyhaven", "tex")
OUT = os.path.join(ROOT, "Data", "Photoreal", "Ground", "Low")
MEAN = .35
#         scan, metres a tile, stones left in, most relief in metres
SETS = dict(Turf=("rocky_terrain_02", 90.0, False), Tussock=("aerial_rocks_01", 80.0, False), Heath=("aerial_rocks_04", 80.0, False), Fell=("aerial_rocks_04", 80.0, True))
N = 4096
G = lambda a, s: ndimage.gaussian_filter(a, (s, s) + (0,) * (a.ndim - 2), mode="wrap")  # noqa: E731
lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype(np.float32)  # noqa: E731
srgb = lambda a: np.where(a <= .0031308, a * 12.92, 1.055 * np.clip(a, 0, None) ** (1 / 2.4) - .055)  # noqa: E731
sm = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))  # noqa: E731


def big(a, s):
    """a wide blur, cheaply"""
    q = 16; n = a.shape[0] // q
    b = a.reshape(n, q, n, q, -1).mean((1, 3)); b = G(b, s / q)
    o = ndimage.zoom(np.pad(b, ((1, 1), (1, 1), (0, 0)), mode="wrap"), (q, q, 1), order=1, grid_mode=True, mode="nearest")[q:-q, q:-q]
    return o.reshape(a.shape)


def image(scan, k, mode="RGB"):
    d = os.path.join(SRC, scan); f = next(os.path.join(d, k + e) for e in (".jpg", ".png") if os.path.exists(os.path.join(d, k + e)))
    im = Image.open(f)
    if k == "disp":
        a = np.asarray(im).astype(np.float32); a = a[..., 0] if a.ndim == 3 else a
        return (a - a.min()) / (a.max() - a.min())
    return np.asarray(im.convert(mode).resize((N, N)), np.float32) / 255


def bake(name):
    scan, tile, stones = SETS[name]; px = N / tile
    c = lin(image(scan, "diff")); n = image(scan, "nor_gl") * 2 - 1; h = image(scan, "disp")
    # stone or plant: plants have little blue
    bg = G(c[..., 2], 2) / np.maximum(G(c[..., 1], 2), 1e-3)
    lo, hi = dict(rocky_terrain_02=(.30, .52), aerial_rocks_01=(.70, .86), aerial_rocks_04=(.42, .62))[scan]
    rock = sm(lo, hi, bg)
    if scan == "rocky_terrain_02":
        rock = np.maximum(rock, sm(1.02, 1.25, G(c[..., 0], 2) / np.maximum(G(c[..., 1], 2), 1e-3)))
    rock = sm(.35, .75, G(rock, 3))
    plant = 1 - rock
    # relief: tussocks and mounds, nothing narrower than a foot (the scan's own noise would stand up as needles) or wider than a hummock; as steep as such ground is
    w = plant[..., None]
    lum = c @ np.array([.21, .72, .07], np.float32)
    s = 3.2 * px
    base = big(c * w, s) / np.maximum(big(w, s), .02)                                  # the plants' colour round about
    r = c / np.maximum(base, .004)
    lr = lum / np.maximum(base @ np.array([.21, .72, .07], np.float32), .004)
    r = lr[..., None] * (1 + .75 * (r / np.maximum(lr[..., None], .05) - 1))           # some of its hues: the palette has the say
    if stones:
        rl = big((lum * rock)[..., None], s)[..., 0] / np.maximum(big(rock[..., None], s)[..., 0], .02)
        rr = (lum / np.maximum(rl, .01))[..., None] * (1 + .5 * (c / np.maximum(lum[..., None], .01) / (c[rock > .8].mean(0) / lum[rock > .8].mean()) - 1))
        r = r * w + rr * (1 - w)
    else:                                                                             # the stones go: plants from elsewhere in the picture over them
        hole = np.clip(G(ndimage.maximum_filter((rock > .25).astype(np.float32), 13, mode="wrap"), 3) * 1.6, 0, 1); bad = hole > .02
        rng = np.random.default_rng(3); left = hole.copy(); R, NN = r.copy(), n.copy()
        for _ in range(26):
            dj, di = rng.integers(300, N - 300, 2)
            src = np.roll(hole, (dj, di), (0, 1))
            t = left * (1 - np.clip(G((src > .02).astype(np.float32), 5) * 3, 0, 1))
            t = np.where(bad, t, 0)[..., None]
            R += (np.roll(r, (dj, di), (0, 1)) - R) * t; NN += (np.roll(n, (dj, di), (0, 1)) - NN) * t
            left = left * (1 - t[..., 0])
            if left.max() < .05:
                break
        print(name, "stones left", round(float((left > .3).mean()), 4))
        r, n = R, NN
        # heights are filled from the ground round the stone: a piece from elsewhere would stand on a cliff
        far = np.clip(G((hole > .02).astype(np.float32), .35 * px) * 2.2, 0, 1); keep = 1 - far; s = .8 * px
        round_ = big((h * keep)[..., None], s)[..., 0] / np.maximum(big(keep[..., None], s)[..., 0], .02); h = h * keep + round_ * far
    r = np.clip(r, .12, 2.75)
    r /= r.mean((0, 1)); r = np.clip(r, 0, 2.8); r /= r.mean((0, 1))
    r /= np.maximum(big(r @ np.array([.21, .72, .07], np.float32)[:, None], 9 * px), .2) ** .85
    r /= r.mean((0, 1))
    n[..., :2] -= big(n, 4 * px)[..., :2]; n /= np.linalg.norm(n, axis=-1, keepdims=True)
    q = lambda a, f, **k: Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, f), quality=92, subsampling=0, **k)  # noqa: E731
    q(srgb(r * MEAN), f"T_Low{name}_diff.jpg"); q(n * .5 + .5, f"T_Low{name}_nor_gl.jpg")
    if stones:
        q(rock, f"T_Low{name}_rock.jpg")
    h = G(h, .17 * px); h = h - big(h[..., None], 4.5 * px)[..., 0]; s = 2.2 * float(h.std()); h = s * np.tanh(h / s)
    gy, gx = np.gradient(h); h *= dict(Turf=.13, Tussock=.34, Heath=.34, Fell=.50)[name] / float(np.percentile(np.hypot(gx, gy), 80) * px)
    if name != "Tussock":                                                            # one relief serves all: see lowland.tussocks()
        return dict(tile_m=tile, scan=scan, source=f"https://polyhaven.com/a/{scan}", licence="CC0")
    h = h.reshape(2048, 2, 2048, 2).mean((1, 3)); lo, hi = float(np.percentile(h, .05)), float(np.percentile(h, 99.95))
    Image.fromarray((np.clip((h - lo) / (hi - lo), 0, 1) * 65535 + .5).astype(np.uint16)).save(os.path.join(OUT, f"T_Low{name}_disp.png"))
    gy, gx = np.gradient(h); print(name, "slope 50 80 99.9 %", np.percentile(np.hypot(gx, gy) * px / 2, [50, 80, 99.9]).round(2))
    print(name, "metres a tile", tile, "relief", round(lo, 2), round(hi, 2), "rock", round(float(rock.mean()), 3), "mean", r.mean((0, 1)).round(3) * MEAN, flush=True)
    return dict(tile_m=tile, low_m=round(lo, 3), span_m=round(hi - lo, 3), scan=scan, source=f"https://polyhaven.com/a/{scan}", licence="CC0")


def hag():
    n = 1024
    def field(beta, lo, hi, seed):
        g = np.random.default_rng(seed); k = np.sqrt(np.fft.fftfreq(n, 1 / n)[:, None] ** 2 + np.fft.rfftfreq(n, 1 / n)[None] ** 2)
        f = np.fft.irfft2((g.normal(size=k.shape) + 1j * g.normal(size=k.shape)) * np.where((k >= lo) & (k <= hi), np.maximum(k, 1.) ** -beta, 0), (n, n)); return (f / f.std()).astype(np.float32)
    # gutters: the zero lines of a rough field, wide and narrow, joining; islands of peat stand between them
    a, b, w = field(1.7, 3, 60, 1), field(1.5, 5, 90, 2), field(1.4, 2, 24, 3)
    gy, gx = np.gradient(a); d = np.abs(a) / np.maximum(np.hypot(gx, gy), 1e-3) * 64 / n          # metres to a zero line, about
    gy, gx = np.gradient(b); d2 = np.abs(b) / np.maximum(np.hypot(gx, gy), 1e-3) * 64 / n
    wide = np.clip(.10 + .55 * w, -.3, 2.0)
    d = np.minimum(d - wide, d2 - wide * .55 + .8 * (w < 0))
    d = G(np.clip(d, -3, 4), 1.0)
    top = sm(-.15, .55, d + .12 * field(.9, 20, 300, 4)); face = np.exp(-((d - .15) / .38) ** 2); pool = sm(.9, 1.7, -d + .35 * field(1., 6, 60, 5))
    top = G(top, 4.5)                                                                 # a peat face is a bank one can climb, not a row of organ pipes
    # hummocks: rounded heads 0.7 to 1.6 m across, packed, some missing
    g = np.random.default_rng(9); q = 3400; c = g.uniform(0, n, (q, 2)); rad = g.uniform(.38, .85, q) * n / 64; tall = np.where(g.random(q) < .3, 0, g.uniform(.45, 1, q)); K = np.zeros((n, n), np.float32)
    for (y0, x0), r, t in zip(c, rad, tall):
        k = int(r * 1.5) + 1; yy, xx = np.mgrid[-k:k + 1, -k:k + 1]; j, i = (int(y0) + yy) % n, (int(x0) + xx) % n
        a_ = g.uniform(0, 3.14); u, v = xx * np.cos(a_) + yy * np.sin(a_), (yy * np.cos(a_) - xx * np.sin(a_)) * 1.25
        K[j, i] = np.maximum(K[j, i], t * np.clip(1 - (u * u + v * v) / (r * 1.25) ** 2, 0, 1) ** .8)
    K = G(K, .9)
    Image.fromarray((np.clip(np.stack([top, face, pool, K], 2), 0, 1) * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, "T_LowHag.png"))
    print("hag: top", round(float(top.mean()), 2), "pool", round(float(pool.mean()), 2))
    return dict(tile_m=64.0, note="made here")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    f = os.path.join(OUT, "low.json"); J = json.load(open(f)) if os.path.exists(f) else {}
    for k in sys.argv[1:] or [*SETS, "Hag"]:
        J[k] = hag() if k == "Hag" else bake(k)
        json.dump(J, open(f, "w"), indent=1)

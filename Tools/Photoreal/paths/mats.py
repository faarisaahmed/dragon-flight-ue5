"""The ground that feet have made, as tiling and decal materials with height (numpy, scipy, PIL; about a minute, 1.5 GB).   python3 mats.py [names ...]

  PT_Mud      black-brown peaty mud, poached: shoes, bare feet, cows, sheep and dogs, old prints blurred, new ones sharp              2.6 m
  PT_Earth    trodden earth, half dry: polished where one steps, stones pressed into it                                                2.6 m
  PT_Wash     what rain leaves on a slope: dark basalt grit and stones, the earth gone from between them                               2.6 m
  PT_Trample  turf trodden flat: bruised blades, moss and earth showing through (the half metre beside a path, little-used ways)       2.0 m
  PT_Prints   decal atlas, 4 x 4 cells of 0.40 m: single prints to lay in rows (see CELLS); alpha = where the print works              0.40 m a cell
  PT_Rut      decal strip, 4 m long and 1.0 m wide: one wheel's rut, for the drag-road of the cage cart only
Each: BaseColor, Normal (+Y up the picture), ORM (occlusion, roughness of the DRY ground, 0), Height (16 bit, `height_m` from black to white, `height_zero` = the level of the ground).
Scans: Poly Haven, CC0 (SRC). Prints and stones are made here; colours are set to dark peaty soil, measured against photographs (see MANIFEST_paths.json)."""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal")
M, T = os.path.join(PR, "Materials"), os.path.join(PR, "_cache", "polyhaven", "tex")
Image.MAX_IMAGE_PIXELS = None
N = 2048
SRC = {"brown_mud_02": "Rob Tuytel", "brown_mud_03": "Rob Tuytel", "brown_mud_rocks_01": "Rob Tuytel", "sparse_grass": "Amal Kumar"}


def lin(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype("f4")


def srgb(a):
    a = np.clip(a, 0, 1); return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055).astype("f4")


def blur(a, s):
    return ndi.gaussian_filter(a, s, mode="wrap")


def scan(name, n, k):
    """a scan of n pixels laid k times: colour (linear, the photo's own slow light taken out), slopes, height in metres about 0, roughness"""
    d = os.path.join(T, name); m = n // k
    c = lin(np.asarray(Image.open(os.path.join(d, "diff.jpg")).convert("RGB").resize((m, m), Image.LANCZOS), "f4") / 255); l = c.mean(-1); c = c / (blur(l, m * .16) / l.mean())[..., None] ** .8
    v = np.asarray(Image.open(os.path.join(d, "nor_gl.png")).convert("RGB").resize((m, m), Image.BOX), "f4") / 127.5 - 1; sx, sy = -v[..., 0] / np.maximum(v[..., 2], .2), -v[..., 1] / np.maximum(v[..., 2], .2)          # dh/dx, dh/d(up)
    h = np.asarray(Image.open(os.path.join(d, "disp.png"))); h = (h[..., 0] if h.ndim == 3 else h).astype("f4"); h = np.asarray(Image.fromarray(h / (65535. if h.max() > 255 else 255.)).resize((m, m), Image.BOX)); h = h - h.mean()
    r = np.asarray(Image.open(os.path.join(d, "arm.jpg")).convert("RGB").resize((m, m), Image.BOX), "f4") / 255
    t = lambda a: np.tile(a, (k, k) + (1,) * (a.ndim - 2))  # noqa: E731
    return t(c), t(sx), t(sy), t(h), t(r)


def nz(seed, wl, n=N, octaves=1):
    """wrapping noise, mean 0, spread 1; wl in parts of the tile"""
    r = np.random.default_rng(seed); out = 0
    for o in range(octaves):
        m = 256; x = blur(r.standard_normal((m, m)).astype("f4"), max(.6, wl / 2 ** o * m * .42)); out = out + ndi.zoom(np.pad(x / x.std(), 1, mode="wrap"), (n / m), order=1)[int(n / m):int(n / m) + n, int(n / m):int(n / m) + n] * .55 ** o
    return ((out - out.mean()) / out.std()).astype("f4")


def put(name, col, h, sx, sy, rough, ao, tile, zero, note, src, alpha=None, size=N, extra=None):
    """h in metres; sx, sy: slopes that are finer than h (already without h's own)"""
    d = os.path.join(M, name); os.makedirs(d, exist_ok=True); w = tile if isinstance(tile, tuple) else (tile, tile); px = w[0] / h.shape[1]
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * px) + sx; gy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) / (2 * px) + sy; v = np.stack([-gx, -gy, np.ones_like(h)], -1); v /= np.linalg.norm(v, axis=-1, keepdims=True)
    lo, hi = float(h.min()), float(h.max()); im = {"BaseColor": srgb(np.clip(col, .004, .7)), "Normal": v * .5 + .5, "ORM": np.stack([np.clip(ao, 0, 1), np.clip(rough, .04, 1), np.zeros_like(h)], -1)}
    for k, a in im.items():
        a = (np.clip(a, 0, 1) * 255 + .5).astype("u1")
        if alpha is not None and k != "ORM":
            q = Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype("u1")])); q.save(os.path.join(d, f"T_{name}_{k}_2K.png"))
        else:
            q = Image.fromarray(a); q.save(os.path.join(d, f"T_{name}_{k}_2K.jpg"), quality=92 if k != "Normal" else 95, subsampling=0); q.resize((q.width // 2, q.height // 2), Image.LANCZOS).save(os.path.join(d, f"T_{name}_{k}_1K.jpg"), quality=92, subsampling=0)
    q = Image.fromarray(h.astype("f4")).resize((h.shape[1] // 2, h.shape[0] // 2), Image.BOX); q = (np.clip((np.asarray(q) - lo) / (hi - lo), 0, 1) * 65535 + .5).astype("u2"); Image.fromarray(q).save(os.path.join(d, f"T_{name}_Height_1K.png"))
    l = col.mean(-1) if alpha is None else col.mean(-1)[alpha > .5]
    rec = dict(tile_m=tile, height_m=round(hi - lo, 4), height_zero=round((zero - lo) / (hi - lo), 4), mean_linear_albedo=round(float(l.mean()), 4), mean_linear_rgb=[round(float(q), 4) for q in col.reshape(-1, 3).mean(0)], albedo_p05_p95=[round(float(np.percentile(l, q)), 4) for q in (5, 95)], mean_roughness_dry=round(float(rough.mean()), 3),
               files=sorted(f for f in os.listdir(d)), normal="OpenGL (+Y)", tileable=alpha is None, note=note, sources=[dict(id=s, author=SRC[s], page="https://polyhaven.com/a/" + s, licence="CC0") for s in src], **(extra or {}))
    f = os.path.join(HERE, "mats.json"); J = json.load(open(f)) if os.path.exists(f) else {}; J[name] = rec; json.dump(J, open(f, "w"), indent=1); print(name, rec["mean_linear_albedo"], rec["albedo_p05_p95"], "height", rec["height_m"], "zero", rec["height_zero"], flush=True)


# ------------------------------------------------------------------------------------------------ prints
PC = .0016                                                                                   # a print is drawn on cells of 1.6 mm, 0.40 m wide
K = 250


def _xy():
    g = (np.arange(K) + .5) * PC - K * PC / 2; x, y = np.meshgrid(g, -g); return x, y               # y up the picture: the way it walks


def ell(x, y, cx, cy, a, b, t=0.):
    c, s = np.cos(t), np.sin(t); u, v = (x - cx) * c + (y - cy) * s, -(x - cx) * s + (y - cy) * c; return np.hypot(u / a, v / b) < 1


def shape(kind):
    """-> mask of the sole, depth of each part (1 = full)"""
    x, y = _xy(); d = np.ones(x.shape, "f4")
    if kind == "shoe":                                                                       # a turnshoe of cow hide: flat, no heel, pressed most under ball and heel
        t = (y + .128) / .256; w = .0285 + .0195 * np.exp(-((t - .70) / .20) ** 2) + .003 * np.exp(-((t - .12) / .13) ** 2); cx = .010 * np.sin((t - .35) * 2.3); m = (t > 0) & (t < 1) & (np.abs(x - cx) < w * np.sqrt(np.clip(1 - np.clip((t - .74) / .26, 0, 1) ** 2.3, 0, 1)) * np.sqrt(np.clip(1 - np.clip((.13 - t) / .13, 0, 1) ** 2.2, 0, 1))); d = .62 + .38 * np.clip(np.exp(-((t - .72) / .17) ** 2) + 1.05 * np.exp(-((t - .10) / .12) ** 2), 0, 1)
    elif kind == "bare":
        m = ell(x, y, .004, -.088, .029, .036) | ell(x, y, .019, -.030, .020, .062, .05) | ell(x, y, 0., .042, .041, .034, -.25); d = .55 + .45 * np.clip(np.exp(-(((x) / .03) ** 2 + ((y + .088) / .03) ** 2)) + np.exp(-(((x + .012) / .035) ** 2 + ((y - .045) / .03) ** 2)), 0, 1)
        for cx, cy, r in ((-.029, .094, .0135), (-.007, .102, .0088), (.0095, .097, .0080), (.0235, .088, .0076), (.036, .075, .0074)):
            q = ell(x, y, cx, cy, r, r * 1.22); d = np.where(q, .8, d); m |= q
    elif kind == "cow":
        m = (ell(x, y, -.026, 0., .027, .058, -.12) | ell(x, y, .026, 0., .027, .058, .12)) & (np.abs(x) > .0045 + .004 * np.clip(y / .05, -1, 1)); d = .6 + .4 * np.clip((y + .05) / .08, 0, 1)
    elif kind == "sheep":
        m = (ell(x, y, -.0125, 0., .0122, .029, -.10) | ell(x, y, .0125, 0., .0122, .029, .10)) & (np.abs(x) > .003); d = .65 + .35 * np.clip((y + .025) / .04, 0, 1)
    elif kind == "horse":                                                                    # unshod: the wall presses deepest, the frog stands up in the middle
        m = ell(x, y, 0., 0., .056, .062); r = np.hypot(x / .056, y / .062); frog = (np.abs(x) < .020 * np.clip((.016 - y) / .07, 0, 1)) & (y < .016); d = np.where(frog, .45, .55 + .45 * np.clip((r - .55) / .3, 0, 1)); m &= ~((np.abs(x) < .008) & (y < -.050))
    else:                                                                                    # dog
        m = ell(x, y, 0., -.018, .021, .016); d = np.ones_like(d)
        for s in (-1, 1):
            m |= ell(x, y, s * .0125, .019, .0085, .0125, s * .1) | ell(x, y, s * .0285, .002, .0080, .0115, s * .35) | ell(x, y, s * .0135, .0375, .0022, .0042) | ell(x, y, s * .033, .0175, .0020, .0040, s * .4)
    return m, d.astype("f4")


DEEP = dict(shoe=.020, bare=.021, cow=.040, sheep=.020, horse=.030, dog=.011)


def stamp(kind, age, seed):
    """height (metres about 0) and alpha of one print: pressed in with a steep wall, the mud pushed up round it, a little thrown forward; age 0 fresh .. 1 weeks old"""
    m, d = shape(kind); r = np.random.default_rng(seed); w = ndi.gaussian_filter(r.standard_normal((K, K)).astype("f4"), 9); w = w / w.std() * .0016; inn, out = ndi.distance_transform_edt(m) * PC, ndi.distance_transform_edt(~m) * PC
    sd = np.where(m, -inn, out) + w * (1 + age); wall = .0035 + .010 * age; k = np.clip(.5 - sd / wall, 0, 1); k = k * k * (3 - 2 * k); D = DEEP[kind] * (1 - .55 * age); x, y = _xy()
    h = -D * k * ndi.gaussian_filter(d, 3) + D * .30 * np.exp(-((np.maximum(sd, 0) - .004) / (.008 + .007 * age)) ** 2) * (1 - k) * (.75 + .5 * np.clip(y / .1, -1, 1) + 120 * w)
    fine = ndi.gaussian_filter(r.standard_normal((K, K)).astype("f4"), 1.6); h += fine / fine.std() * .0006 * k; h = ndi.gaussian_filter(h, .5 + 3.5 * age); a = np.clip(1.2 - np.maximum(sd, 0) / (.017 + .01 * age), 0, 1)
    return h.astype("f4"), a.astype("f4")


def lay(h, tile, kind, x, y, yaw, age, seed, mark=None, k=1., over=.75):
    """a print set into a wrapping height field (metres), turned; `over`: how far it wipes out what was there"""
    s, a = stamp(kind, age, seed); n = h.shape[0]; px = tile / n; R = int(.5 * K * PC * 1.42 / px) + 1; i0, j0 = int(x / px), int(y / px); I, J = np.meshgrid(np.arange(i0 - R, i0 + R), np.arange(j0 - R, j0 + R)); u, v = (I + .5) * px - x, -((J + .5) * px - y); c, q = np.cos(yaw), np.sin(yaw); p, w = u * c + v * q, -u * q + v * c
    at = [K / 2 - w / PC - .5, K / 2 + p / PC - .5]; s, a = (ndi.map_coordinates(b, at, order=1, cval=0.) for b in (s, a)); I, J = I % n, J % n; old = h[J, I]; h[J, I] = old * (1 - a * over) + blurred(old) * a * over * .8 + s * k
    if mark is not None:
        mark[J, I] = np.maximum(mark[J, I], a * (s < -.004) * (1 - .6 * age))


def blurred(a):
    return ndi.uniform_filter(a, 9)


# ------------------------------------------------------------------------------------------------ the materials
HUE = np.array([1.30, .985, .715], "f4")                                                       # dark peaty brown; x the scan's grey mean


def tone(c, mean, hue=HUE, own=.45, gain=1.0):
    """the scan's light and dark, its own colour by `own`, about a set mean"""
    l = c.mean(-1, keepdims=True); k = (l / l.mean()) ** gain; q = c / np.maximum(l, 1e-4); q = q / q.reshape(-1, 3).mean(0); q = 1 + (q - 1) * own; out = k * q * hue; return (out / out.mean() * mean).astype("f4")


def mud():
    t = 2.6; c3, x3, y3, h3, r3 = scan("brown_mud_03", N, 2); c2, x2, y2, h2, r2 = scan("brown_mud_02", N, 2); k = np.clip(nz(4, .22, octaves=3) * 1.1 + .15, 0, 1)
    f = lambda a, b, r=(331, 707): a * (1 - (k if a.ndim == 2 else k[..., None])) + np.roll(b, r, (0, 1)) * (k if a.ndim == 2 else k[..., None])  # noqa: E731
    c, sx, sy, r = f(c3, c2), f(x3, x2), f(y3, y2), f(r3, r2); base = f(h3 * .052, h2 * .032); h = base - blur(base, 90) * .5 + nz(9, .16, octaves=3) * .0065; own = h.copy(); mark = np.zeros((N, N), "f4"); g = np.random.default_rng(12)
    for age, n in ((1., 74), (.55, 44), (.12, 20)):                                                # weeks of them, over each other
        for _ in range(n):
            kd = g.choice(["shoe", "bare", "cow", "sheep", "horse", "dog"], p=[.34, .13, .17, .22, .06, .08] if age < .3 else [.36, .10, .28, .16, .08, .02]); lay(h, t, kd, *g.uniform(0, t, 2), g.choice([0, np.pi]) + g.normal(0, .55), age, int(g.integers(1 << 30)), mark, g.uniform(.6, 1.25))
    low = np.clip(-(h - blur(h, 26)) / .012, -1, 1); pol = np.clip((blur(h, 5) - blur(h, 60)) / .012, 0, 1) * np.clip(1 - np.hypot(sx, sy) * 1.6, 0, 1)
    c = tone(c, .034, own=.35, gain=.85) * (1 - .30 * np.clip(low, 0, 1) - .16 * mark)[..., None] * (1 + .10 * nz(21, .3, octaves=2))[..., None] * (1 + .22 * np.clip(-low, 0, 1))[..., None]
    s = np.clip(1 - .5 * mark, 0, 1); put("PT_Mud", c, h, sx * .55 * s, sy * .55 * s, .80 - .26 * pol - .10 * mark + (r[..., 1] - r[..., 1].mean()) * .5, 1 - .55 * np.clip(low, 0, 1), t, float(np.median(h)), "Poached black-brown mud full of prints, old ones blurred and fresh ones sharp.", ["brown_mud_03", "brown_mud_02"])
    del own


def stones(n, t, seed, count, big, lo=.011):
    """flat stones pressed into the ground: height above it, mask, shade of each, its rim"""
    g = np.random.default_rng(seed); px = t / n; H, W, S = np.zeros((n, n), "f4"), np.zeros((n, n), "f4"), np.ones((n, n), "f4")
    for q in range(count):
        r = float(np.clip(lo * (1 - g.random()) ** (-.62), lo, big)); R = int(r * 1.7 / px) + 2; x, y = g.uniform(0, n, 2).astype(int); I, J = np.meshgrid(np.arange(-R, R), np.arange(-R, R)); u, v = I * px / r, J * px / r; a = g.uniform(0, 6.28); c, s = np.cos(a), np.sin(a); u, v = u * c + v * s, (-u * s + v * c) * g.uniform(1.15, 1.9)
        m = 11; A = np.sort(g.uniform(0, 6.28, m)); D = g.uniform(.80, 1.02, m); th = np.arctan2(v, u); q_ = np.stack([(u * np.cos(b) + v * np.sin(b)) / e for b, e in zip(A, D)], 0); f = np.log(np.exp(7. * q_).sum(0) + np.exp(7. * (np.hypot(u, v) - .12))) / 7. - .05 + .05 * np.sin(3 * th + a) + .03 * np.sin(5 * th + 2 * a); k = np.clip((1 - f) / .22, 0, 1); top = np.clip(1 - f, 0, .30) * 1.3 + .62; tx, ty = g.normal(0, .18, 2); z = r * .30 * (top * np.sqrt(k) + u * tx + v * ty) * g.uniform(.35, 1.); J, I = (J + y) % n, (I + x) % n; z = np.where(k > 0, z, 0); on = z > H[J, I]; H[J, I] = np.where(on, z, H[J, I]); W[J, I] = np.maximum(W[J, I], k); S[J, I] = np.where(on & (k > .05), g.uniform(.55, 1.5), S[J, I])
    return H, W, S


def earth():
    t = 2.6; c, sx, sy, h0, r = scan("brown_mud_02", N, 2); c3, x3, y3, h3, _ = scan("brown_mud_03", N, 2); k = np.clip(nz(41, .26, octaves=3) * .9 - .1, 0, 1); q = k[..., None]; c = c * (1 - q) + np.roll(c3, (600, 210), (0, 1)) * q; sx, sy = sx * (1 - k) + np.roll(x3, (600, 210), (0, 1)) * k, sy * (1 - k) + np.roll(y3, (600, 210), (0, 1)) * k
    b = h0 * .030 * (1 - k) + np.roll(h3, (600, 210), (0, 1)) * .045 * k; h = b + nz(44, .2, octaves=3) * .0055; g = np.random.default_rng(5); mark = np.zeros((N, N), "f4")
    for age, n in ((1., 50), (.7, 16)):
        for _ in range(n):
            lay(h, t, g.choice(["shoe", "bare", "cow", "sheep"], p=[.5, .15, .15, .2]), *g.uniform(0, t, 2), g.choice([0, np.pi]) + g.normal(0, .5), age, int(g.integers(1 << 30)), mark, g.uniform(.3, .7), .5)
    H, W, S = stones(N, t, 8, 420, .050); grit, GW, GS = stones(N, t, 9, 2600, .012, .0035); H, W, S = np.maximum(H, grit), np.maximum(W, GW), np.where(grit > H, GS, S)
    step = np.clip((blur(h, 14) - blur(h, 120)) / .010 + .3 + .5 * nz(47, .14, octaves=2), 0, 1); calm = 1 - .72 * step; h = blur(h, 2) * step + h * (1 - step) + H; c = tone(c, .050, hue=np.array([1.30, .985, .715], "f4"), own=.4, gain=.9) * (.84 + .34 * step)[..., None]
    sc, ax, ay, _, _ = scan("brown_mud_rocks_01", N, 2); st = tone(sc, .060, hue=np.array([1.10, 1., .88], "f4"), own=.25, gain=.45) * S[..., None]; w = np.clip(W * 1.4, 0, 1)[..., None]; rim = np.clip(ndi.maximum_filter(W, 7, mode="wrap") - W, 0, 1)
    dust = np.clip(.48 + .25 * nz(50, .05), 0, .8)[..., None]; c = c * (1 - .35 * rim)[..., None] * (1 - w) + (st * (1 - dust) + c * 1.1 * dust) * w; c = c * (1 + .12 * nz(51, .33, octaves=2))[..., None]
    low = np.clip(-(h - blur(h, 20)) / .008, 0, 1); put("PT_Earth", c, h, sx * .6 * calm * (1 - W * .7), sy * .6 * calm * (1 - W * .7), .88 - .22 * step * (1 - W) - .12 * W, 1 - .5 * low, t, float(np.median(h)), "Trodden earth, half dry: polished where people step, stones and grit pressed in, old prints almost gone.", ["brown_mud_02", "brown_mud_03", "brown_mud_rocks_01"])


def wash():
    t = 2.6; c, sx, sy, h0, r = scan("brown_mud_rocks_01", N, 2); c2, x2, y2, h2, _ = scan("brown_mud_02", N, 2); k = np.clip(nz(61, .24, octaves=3) * .8 + .05, 0, 1); q = k[..., None]; H, W, S = stones(N, t, 15, 620, .075, .012)
    h = (h0 * .050) * (1 - k) + np.roll(h2, 400, 0) * .03 * k + nz(63, .18, octaves=2) * .006 + H * 1.15; g = tone(c, .055, hue=np.array([1.14, .99, .84], "f4"), own=.5, gain=.8); e = tone(np.roll(c2, 400, 0), .055, own=.4); c = g * (1 - q) + e * q
    sc = tone(scan("brown_mud_rocks_01", N, 1)[0], .066, hue=np.array([1.08, 1., .90], "f4"), own=.2, gain=.4) * S[..., None]; w = np.clip(W * 1.5, 0, 1)[..., None]; rim = np.clip(ndi.maximum_filter(W, 9, mode="wrap") - W, 0, 1); c = c * (1 - .4 * rim)[..., None] * (1 - w) + sc * w
    low = np.clip(-(h - blur(h, 18)) / .012, 0, 1); put("PT_Wash", c, h, (sx * (1 - k) + np.roll(x2, 400, 0) * k) * .7 * (1 - W * .6), (sy * (1 - k) + np.roll(y2, 400, 0) * k) * .7 * (1 - W * .6), .86 - .10 * W + 0 * r[..., 1], 1 - .55 * low, t, float(np.median(h)), "A slope the rain has washed: basalt grit and stones standing out, the fine earth gone.", ["brown_mud_rocks_01", "brown_mud_02"])


def trample():
    t = 2.0; c, sx, sy, h0, r = scan("sparse_grass", N, 1); g = np.clip((c[..., 1] - c[..., 0]) / np.maximum(c.mean(-1), 1e-3) * 2.2 + .45, 0, 1); g = np.clip(blur(g, 2) * 1.0 + .46 + .30 * nz(71, .12, octaves=3), 0, 1); l = (c.mean(-1) / blur(c.mean(-1), 60))[..., None]
    green, straw, soil = np.array([.052, .060, .0200], "f4"), np.array([.108, .088, .038], "f4"), np.array([.046, .034, .023], "f4"); s = np.clip(.42 + .40 * nz(72, .05, octaves=3), 0, 1)[..., None]; q = g[..., None]; c = (soil * (1 - q) + (green * (1 - s) + straw * s) * q) * np.clip(l, .35, 2.2) ** 1.15; c *= .052 / c.mean()
    h = h0 * .022 + nz(74, .12, octaves=3) * .005; put("PT_Trample", c, h, sx * .9, sy * .9, .90 - .10 * (1 - g), np.clip(.55 + .45 * (l[..., 0] / 1.3), .4, 1), t, float(np.median(h)), "Turf trodden flat: bruised and dead blades, moss, earth showing through.", ["sparse_grass"])


CELLS = [("shoe", 0.), ("shoe", .15), ("shoe", .55), ("shoe", 1.), ("bare", 0.), ("bare", .5), ("cow", .05), ("cow", .6), ("horse", .1), ("horse", .7), ("sheep", 0.), ("sheep", .25), ("sheep", .7), ("dog", 0.), ("dog", .4), ("cow", 1.)]


def prints():
    n = N // 4; H, A = np.zeros((N, N), "f4"), np.zeros((N, N), "f4")
    for i, (k, age) in enumerate(CELLS):
        h, a = stamp(k, age, 100 + i); q = (slice(i // 4 * n, i // 4 * n + n), slice(i % 4 * n, i % 4 * n + n)); H[q], A[q] = (ndi.zoom(b, n / K, order=1)[:n, :n] for b in (h, a))
    c = np.broadcast_to(np.array([.034, .0255, .0185], "f4") * .9, (N, N, 3)) * (1 - .35 * np.clip(-H / .02, 0, 1))[..., None]
    put("PT_Prints", c, H, 0., 0., .62 - .22 * np.clip(-H / .02, 0, 1), 1 - .5 * np.clip(-H / .02, 0, 1), 1.6, 0., "Decal atlas of single prints, 4 x 4 cells, toes up the picture; row by row from the top left.", [], alpha=A, extra=dict(cell_m=.40, cells=[dict(kind=k, age=a) for k, a in CELLS]))


def rut():
    """one wheel (1.3 m high, a hand wide, a load of a ton) in wet moor; laid twice, 1.9 m apart"""
    L, B = 4.0, 1.0; nx, ny = 2048, 512; px = L / nx; X, Y = np.meshgrid((np.arange(nx) + .5) * px, (np.arange(ny) + .5) * px - B / 2); wv = lambda s, a, k: a * sum(np.sin(2 * np.pi * (j * X / L) + p) / j for j, p in zip(range(1, k), np.random.default_rng(s).uniform(0, 6.28, k)))  # noqa: E731
    y = Y - wv(1, .018, 4); w = .060 + wv(2, .006, 6); d = np.abs(y) - w; k = np.clip(.5 - d / .035, 0, 1); k = k * k * (3 - 2 * k); D = .085 + wv(3, .012, 7); h = -D * k + .034 * np.exp(-((np.maximum(d, 0) - .030) / .038) ** 2) * (1 - k) * (1 + wv(5, .35, 12)); g = np.random.default_rng(6); q = ndi.gaussian_filter(g.standard_normal((ny, nx)).astype("f4"), 3, mode="wrap"); h += q / q.std() * .0022; cl = ndi.gaussian_filter(g.standard_normal((ny, nx)).astype("f4"), 11, mode="wrap"); h += cl / cl.std() * .007 * np.exp(-(d / .07) ** 2) * (1 - k)
    a = np.clip(1.15 - np.maximum(d, 0) / .16, 0, 1) * np.clip((B / 2 - np.abs(Y)) / .06, 0, 1); c = np.broadcast_to(np.array([.036, .027, .019], "f4"), (ny, nx, 3)) * (1 - .4 * k)[..., None] * (1 + .12 * q / q.std())[..., None]; put("PT_Rut", c, h, 0., 0., .66 - .3 * k, 1 - .5 * k, (L, B), 0., "One wheel's rut, runs along the picture and repeats there. Drag-road of the cage cart only, twice, 1.9 m apart.", [], alpha=a)


if __name__ == "__main__":
    for f in sys.argv[1:] or ["mud", "earth", "wash", "trample", "prints", "rut"]:
        globals()[f]()

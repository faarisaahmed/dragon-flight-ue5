"""Two own material sets for old timber, made from the shared scans plus a grown grain field.
  TB_OldLog : silver log face, furrowed along the grain, knots that push the grain aside, long checks (tiles, 1 m)
  TB_LogEnd : weathered log end, rings standing proud, dozens of radial checks (one disc, centre .5 .5, radius .44, sheet .45 m)
python3 bl.py --cmd python3 timber/mats.py [size]      (default 4096; small sizes go to the scratch folder given as the second word)"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
MD = os.path.join(ROOT, "Data", "Photoreal", "Materials")
Image.MAX_IMAGE_PIXELS = None
S = int(sys.argv[1]) if len(sys.argv) > 1 else 4096
OUT = sys.argv[2] if len(sys.argv) > 2 else MD


def lin(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype("f4")


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055)


def load(n, m="BaseColor"):
    f = f"{MD}/{n}/T_{n}_{m}" + ("" if S > 2048 else "_2K" if S > 1024 else "_1K") + ".jpg"
    return lin(np.asarray(Image.open(f).convert("RGB").resize((S, S), Image.LANCZOS), "f4") / 255)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(rng, fx, fy, slope=0.0, sharp=2.0):
    """Tiling noise, unit variance: a band about fx cycles across and fy cycles along the sheet."""
    k = np.fft.fftfreq(S, 1 / S).astype("f4")
    kx, ky = k[None, :S // 2 + 1], k[:, None]
    kx = np.abs(kx)
    r = np.sqrt((kx / fx) ** 2 + (ky / fy) ** 2)
    A = np.exp(-(r ** sharp)) * (r > 0) if not slope else (r / (.15 + r)) / (1 + r ** 2) ** slope
    F = A * np.exp(2j * np.pi * rng.random((S, S // 2 + 1), dtype="f4")) * rng.normal(1, .3, (S, S // 2 + 1)).astype("f4")
    n = np.fft.irfft2(F, s=(S, S)).astype("f4")
    return (n - n.mean()) / n.std()


def normal(h, px, strength=1.0):
    """h, px in metres -> OpenGL normal picture"""
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * px) * strength
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * px) * strength
    n = np.stack([-gx, gy, np.ones_like(h)], -1)                                            # the picture's rows run down, green points up
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * .5 + .5


def save(name, col, nrm, occ, rough, h, hm, tile, note, tiles):
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    orm = np.stack([occ, rough, 0 * occ], -1)
    for m, a in (("BaseColor", srgb(col)), ("Normal", nrm), ("ORM", orm)):
        im = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype("u1"))
        for suf, s in (("", S), ("_2K", 2048), ("_1K", 1024)):
            if s <= S:
                (im if s == S else im.resize((s, s), Image.LANCZOS)).save(f"{d}/T_{name}_{m}{suf}.jpg", quality=92, subsampling=0)
    q = (h - h.min()) / np.ptp(h)
    Image.fromarray((q * 65535).astype("u2")).resize((min(S, 2048),) * 2).save(f"{d}/T_{name}_Height.png")
    L = col @ np.array([.2126, .7152, .0722])
    return dict(name=name, unreal_name="MI_PR_" + name, files={m: f"T_{name}_{m}" + (".png" if m == "Height" else ".jpg") for m in ("BaseColor", "Normal", "ORM", "Height")},
                smaller="same names with _2K and _1K before .jpg (not Height)", tile_m=tile, tileable=tiles, overlay=False, height_m=round(float(hm), 4), normal="OpenGL (+Y)",
                orm="R occlusion, G roughness, B metal", mean_linear_albedo=round(float(L.mean()), 4), albedo_p05_p95=[round(float(v), 4) for v in np.percentile(L, (5, 95))], note=note)


def old_log():
    rng = np.random.default_rng(61)
    y, x = np.mgrid[0:S, 0:S].astype("f4") / S
    # the grain wanders, and knots push it aside
    u = x + .010 * noise(rng, 3, 1.2) + .0022 * noise(rng, 12, 3)
    kn = np.zeros_like(x)
    core = np.zeros_like(x)
    kr = np.zeros_like(x)
    kd = np.full_like(x, 9)
    for i in range(9):
        cx, cy, r = rng.random(), rng.random(), rng.uniform(.007, .017)
        dx = (x - cx + .5) % 1 - .5
        dy = (y - cy + .5) % 1 - .5
        a = np.arctan2(dy, dx)
        d = np.sqrt((dx / r) ** 2 + (dy / (r * rng.uniform(1.1, 1.7))) ** 2) * (1 + .07 * np.sin(2 * a + i) + .05 * np.sin(3 * a + 2 * i) + .03 * np.sin(7 * a + i))
        side = np.tanh(dx / (r * .35))
        u -= side * r * .95 * np.exp(-(np.abs(dx) / (r * 3.2)) ** 1.3 - (np.abs(dy) / (r * 4.8)) ** 1.6)       # lines crowd round it
        w = smooth(-d, -1.25, -.75)
        kn = np.maximum(kn, np.exp(-(d / 2.2) ** 2))
        core = np.maximum(core, w)
        kd = np.minimum(kd, d)
        a = np.arctan2(dy, dx)
        kr = np.where(d < 1.6, d * 5.2 + .8 * np.sin(a * 2 + i) + .4 * np.sin(a * 5 + 2 * i) + 10 * i, kr)
    n0 = noise(rng, 130, 130)
    # one-dimensional ring pattern read through the bent coordinate
    N1 = S * 4
    t = np.arange(N1) / N1

    def line(bands):
        v = np.zeros(N1)
        for f, a in bands:
            F = np.zeros(N1 // 2 + 1, complex)
            k = np.arange(1, int(f * 2.6))
            F[k] = np.exp(-((k - f) / (f * .45)) ** 2) * np.exp(2j * np.pi * rng.random(len(k)))
            q = np.fft.irfft(F, N1)
            v += a * q / q.std()
        return v.astype("f4")
    rings = line([(90, .5), (190, 1.0), (330, .6)])
    look = lambda v, c: np.interp((c % 1).ravel(), t, v, period=1).reshape(c.shape).astype("f4")  # noqa: E731
    R = look(rings, u)
    R = np.where(core > 0, R * (1 - core) + core * (np.sin(kr * 2 * np.pi / 3.1) * .7 + .5 * n0), R)
    late = smooth(R, .15, 1.15)                                                              # hard latewood stands proud
    fib = noise(rng, 900, 7) * .6 + noise(rng, 420, 5) * .6
    # follow the bend: shift the fibre picture sideways by u - x
    sh = (u - x) * S
    yy, xx = np.mgrid[0:S, 0:S].astype("f4")
    fib = map_coordinates(fib, [yy, xx + sh], order=1, mode="grid-wrap")
    rot = smooth(noise(rng, 7, 1.6) + .35 * noise(rng, 40, 4), -.4, 1.3)                    # where the soft wood has washed out most
    chk, chk2 = np.zeros_like(x), np.zeros_like(x)

    def cut(dst, x0, y0, ln, wd, dep):
        """one check: a spindle-shaped split that follows the grain and steps sideways now and then"""
        i0, n = int((y0 - ln / 2) * S), int(ln * S)
        iy = np.arange(i0, i0 + n) % S
        half = int((wd * 4 + .035) * S)
        ix = np.arange(int(x0 * S) - half, int(x0 * S) + half) % S
        t = np.linspace(-1, 1, n)
        w = wd * np.clip(1 - np.abs(t) ** 1.7, 0, 1) ** .8 * (1 + .25 * np.sin(t * 9 + x0 * 90))
        ce = min(ln / .3, 1.2) * (.0012 * np.sin(t * 4 + y0 * 40) + .0004 * np.sin(t * 15 + x0 * 70))
        d = (u[np.ix_(iy, ix)] - x0 - ce[:, None] + .5) % 1 - .5
        q = dep * np.exp(-(np.abs(d) / np.maximum(w, 1e-5)[:, None]) ** 2.4) * (w > wd * .04)[:, None]
        dst[np.ix_(iy, ix)] = np.maximum(dst[np.ix_(iy, ix)], q)
    clus = noise(rng, 5, 2)
    for k in range(3000):
        x0, y0 = rng.random(2)
        if rng.random() > .10 + .9 * smooth(clus[int(y0 * S), int(x0 * S)], -.3, 1.6):
            continue
        cut(chk2, x0, y0, rng.uniform(.02, .11), rng.uniform(.00035, .0009), rng.uniform(.5, 1))
    for k in range(46):
        x0, y0 = rng.random(2)
        cut(chk, x0, y0, rng.uniform(.10, .42), rng.uniform(.0008, .0026), rng.uniform(.7, 1))
    chk, chk2 = chk * (1 - core * .8), chk2 * (1 - core)
    star = np.zeros_like(x)
    h = (.0011 + .0016 * rot) * (late - .5) + .00028 * fib * (.6 + rot) - .0046 * chk - .0017 * chk2 + .0016 * kn * (1 - core) + .0012 * core + .0010 * noise(rng, 9, 2)
    h -= star
    px = 1.0 / S
    # colour: the scans carry it, the relief darkens and warms the hollows
    a, b, c = load("SilverPine"), load("LogBarkless"), load("Driftwood")

    def flat(p, s):                                                                          # large differences out, fine ones kept
        g = p @ np.array([.2126, .7152, .0722], "f4")
        lo = gaussian_filter(g, s, mode="wrap")
        return p / (lo[..., None] + .02) * (lo.mean() + .02)
    a, b, c = flat(a, S / 14), flat(b, S / 14), flat(c, S / 14)
    m = smooth(noise(rng, 9, 1.4), -.2, 1.5)[..., None]
    m2 = smooth(noise(rng, 6, 1.1) + .4 * noise(rng, 60, 5), .2, 1.6)[..., None]
    col = a * (1 - m) + c * .92 * m
    col = col * (1 - .60 * m2) + b * 1.05 * .60 * m2
    hol = 1 - late
    lo = gaussian_filter(h, S / 500, mode="wrap")
    cav = np.clip((lo - h) / .0011, -1, 1)
    col = col * (1.13 - .30 * hol * (.35 + .65 * rot) - .30 * np.clip(cav, 0, 1) + .16 * np.clip(-cav, 0, 1))[..., None]
    warm = np.array([1.10, .96, .78], "f4")
    q = (hol * rot * .55)[..., None]
    col = col * (1 - q + q * warm)
    dk = np.clip(chk * 1.15 + .62 * chk2, 0, 1)[..., None]
    col = col * (1 - dk * np.array([.86, .88, .90], "f4"))
    kc = np.array([.082, .055, .036], "f4") * (1 + .22 * np.sin(kr * 2 * np.pi / 3.1) + .12 * n0)[..., None] * (.8 + .4 * a.mean(-1, keepdims=True) / a.mean())
    col = col * (1 - core[..., None] * .80) + kc * core[..., None] * .80 - .05 * (np.exp(-((kd - 1.12) / .10) ** 2))[..., None]
    col = col * (1 - .25 * (kn * (1 - core))[..., None])
    col = np.clip(col, .028, .72)
    occ = np.clip(1 - .55 * np.clip(cav, 0, 1) - .75 * chk - .35 * chk2, .15, 1)
    rough = np.clip(.80 + .08 * hol - .07 * late + .05 * noise(rng, 30, 30) * .4 + .05 * chk, .55, .97)
    return save("TB_OldLog", col, normal(h, px, 1.15), occ, rough, h, np.ptp(h), 1.0,
                "Old log face: silver, furrowed along the grain, knots, long checks. Colour from the shared scans SilverPine, Driftwood, LogBarkless; relief grown in timber/mats.py.", True)


def log_end():
    rng = np.random.default_rng(77)
    y, x = np.mgrid[0:S, 0:S].astype("f4") / S - .5
    cx, cy = .032, -.021                                                                     # the pith sits off the middle
    n1, n2, n3 = noise(rng, 4, 4), noise(rng, 14, 14), noise(rng, 220, 220)
    X_, Y_ = x - cx, y - cy
    r = np.sqrt(X_ ** 2 + Y_ ** 2)
    a = np.arctan2(Y_, X_)
    ro = np.sqrt(x ** 2 + y ** 2)
    edge = .44 * (1 + 0 * a)
    # share of the way from the pith to the rim along this ray
    bq = x * 0 + (cx * np.cos(a) + cy * np.sin(a))
    far = -bq + np.sqrt(np.maximum(bq ** 2 + .44 ** 2 - cx ** 2 - cy ** 2, 1e-6))
    s = r / far
    s2 = s * (1 + .020 * n1 + .004 * n2)
    ringn = 34
    w = np.cumsum(rng.uniform(.5, 1.6, ringn)[::-1] ** 1.0 * np.linspace(.75, 1.35, ringn)[::-1])
    w = np.concatenate([[0], w / w[-1]])
    i = np.clip(np.searchsorted(w, np.clip(s2, 0, .9999), side="right") - 1, 0, ringn - 1)
    f = (s2 - w[i]) / (w[i + 1] - w[i])
    late = smooth(f, .35, .92) * (1 - smooth(f, .93, 1.0))
    # radial checks: many short at the rim, a few to the pith
    chk = np.zeros_like(x)
    wide = np.zeros_like(x)
    ang = lambda q: (a - q + np.pi) % (2 * np.pi) - np.pi  # noqa: E731
    for k in range(230):
        big = k < 9
        q = rng.random() * 2 * np.pi if not big else (k + rng.uniform(-.3, .3)) * 2 * np.pi / 9
        s0 = rng.uniform(.10, .45) if big else 1 - rng.uniform(.10, .62) ** 1.25
        s1 = 1.02 if big or rng.random() < .75 else s0 + rng.uniform(.1, .3)
        wob = (.018 * np.sin(s * 5 + k) + .006 * np.sin(s * 23 + 2.7 * k) + .007 * n2) * (.5 + .5 * s)
        d = np.abs(ang(q) + wob * (1 if big else .8)) * r
        ww = ((.0022 + .0030 * (k % 3 == 0)) if big else rng.uniform(.0010, .0026)) * smooth(s, s0, s0 + (.5 if big else .3)) * (1 - smooth(s, s1 - .02, s1 + .04))
        c = np.where(ww > 1e-5, np.exp(-(d / np.maximum(ww, 1e-5)) ** 2), 0)
        chk = np.maximum(chk, c * (1 if big else .85))
    ra = np.fft.irfft(np.where((np.arange(4097) > 60) & (np.arange(4097) < 420), np.exp(2j * np.pi * rng.random(4097)), 0), 8192)
    ray = np.interp((a + .010 * n2) % (2 * np.pi), np.arange(8192) / 8192 * 2 * np.pi, ra / ra.std(), period=2 * np.pi).astype('f4').clip(-1.6, 1.6) * .30                       # medullary fibre, seen as fine furrows from the pith
    wash = smooth(s, .25, 1.0)                                                                # weather bites most at the rim
    h = .0011 * (.4 + wash) * (late - .5) + .0007 * wash * ray - .0095 * chk + .0005 * n2 + .00022 * n3 - .004 * smooth(s, .90, 1.02) * (.5 + .5 * ray)
    px = .45 / S
    e = load("EndGrain")
    g = e @ np.array([.2126, .7152, .0722], "f4")
    inside = smooth(-ro, -.455, -.425)
    lo = gaussian_filter(np.where(ro < .43, g, .22), S / 20)
    det = np.clip(e / (lo[..., None] + .02), .3, 1.9)
    base = np.array([.300, .280, .245], "f4") * (1 + .10 * n1)[..., None]
    base = base * (1 - .45 * smooth(-s, -.75, -.1)[..., None] * np.array([.35, .55, .85], "f4"))   # honey-brown heart
    col = base * (.55 + .45 * det)
    lo = gaussian_filter(h, S / 420)
    cav = np.clip((lo - h) / .0010, -1, 1)
    col = col * (1.10 - .26 * (1 - late) * (.5 + .5 * wash) + .12 * ray * wash - .30 * np.clip(cav, 0, 1) + .22 * np.clip(-cav, 0, 1))[..., None]
    col = col * (1 - .30 * smooth(n1 + .5 * n2, .2, 1.8))[..., None]
    col = col * (1 - .93 * np.clip(chk * 1.2, 0, 1))[..., None]
    rim = np.array([.20, .185, .16], "f4") * (.6 + .4 * det)
    col = col * inside[..., None] + rim * (1 - inside)[..., None]
    col = np.clip(col, .012, .72)
    occ = np.clip(1 - .5 * np.clip(cav, 0, 1) - .85 * chk, .08, 1)
    rough = np.clip(.88 - .05 * late + .03 * n2, .6, .98)
    h2 = np.where(ro < .47, h, 0)
    return save("TB_LogEnd", col, normal(h2, px, 1.0), occ, rough, h2, np.ptp(h2), .45,
                "Weathered log end: rings and radial furrows in relief, some 150 checks. Colour detail from the shared scan EndGrain; relief grown in timber/mats.py. Disc centre .5 .5 radius .44.", False)


if __name__ == "__main__":
    e = [old_log(), log_end()]
    for q in e:
        q["licence"] = "CC0 (derived from CC0 scans listed in Materials/MANIFEST.json, plus own work)"
    json.dump(dict(sets={q["name"]: q for q in e}), open(os.path.join(OUT, "MANIFEST_timber.json"), "w"), indent=1)
    print([(q["name"], q["mean_linear_albedo"], q["height_m"]) for q in e])

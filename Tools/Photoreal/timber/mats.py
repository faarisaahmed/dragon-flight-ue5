"""The timber kit's own material sets (2K and 1K), made from CC0 scans plus grown grain. Sheets are 1 m across the grain and 2 m along it.
  TB_OldLog : the round or hewn face of an old log: ridged silver latewood, washed-out hollows, knots that push the grain aside, long checks
  TB_Board  : riven and split boards: finer, straighter grain with drawn-out arches, few knots, fine splits
  TB_LogEnd : four different weathered log ends in one square (2 x 2; each disc has radius .22 of the sheet = .198 m)
  TB_Trodden: dry trodden earth floor, opaque (a frozen, lighter copy of the stone kit's ST_Earth / ST_Trodden)
The wood is kept light and nearly neutral (mean about .33 linear): silver, sunburnt brown and tar all come from the vertex paint.
python3 bl.py --cmd python3 timber/mats.py [set ...]"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates, maximum_filter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PR = os.path.join(ROOT, "Data", "Photoreal")
MD = os.path.join(PR, "Materials")
Image.MAX_IMAGE_PIXELS = None
S = 2048
LUM = np.array([.2126, .7152, .0722], "f4")


def lin(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype("f4")


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055)


def photo(path, size=S):
    return lin(np.asarray(Image.open(path).convert("RGB").resize((size, size), Image.LANCZOS), "f4") / 255)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(rng, fx, fy, n=None, slope=2.0):
    """Tiling noise, unit variance: a band up to about fx cycles across and fy along the sheet."""
    n = n or S
    k = np.fft.fftfreq(n, 1 / n).astype("f4")
    r = np.sqrt((np.abs(k[None, :n // 2 + 1]) / fx) ** 2 + (k[:, None] / fy) ** 2)
    A = np.exp(-(r ** slope)) * (r > 0)
    q = np.fft.irfft2(A * np.exp(2j * np.pi * rng.random((n, n // 2 + 1), dtype="f4")), s=(n, n)).astype("f4")
    return (q - q.mean()) / q.std()


def normal(h, px, py, k=1.0):
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * px) * k
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * py) * k
    n = np.stack([-gx, gy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5


def save(name, col, nrm, occ, rough, hm, tile, note, tiles, src):
    d = os.path.join(MD, name)
    os.makedirs(d, exist_ok=True)
    for f in glob.glob(d + "/T_*"):
        os.remove(f)
    for m, a in (("BaseColor", srgb(col)), ("Normal", nrm), ("ORM", np.stack([occ, rough, 0 * occ], -1))):
        im = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype("u1"))
        im.save(f"{d}/T_{name}_{m}_2K.jpg", quality=93, subsampling=0)
        im.resize((1024, 1024), Image.LANCZOS).save(f"{d}/T_{name}_{m}_1K.jpg", quality=92, subsampling=0)
    L = col @ LUM
    e = dict(name=name, unreal_name="MI_PR_" + name, files={m: f"T_{name}_{m}_2K.jpg" for m in ("BaseColor", "Normal", "ORM")}, smaller="same names with _1K", tile_m=tile, tileable=tiles, overlay=False,
             height_m=round(float(hm), 4), normal="OpenGL (+Y)", orm="R occlusion, G roughness, B metal", mean_linear_albedo=round(float(L.mean()), 4), albedo_p05_p95=[round(float(v), 4) for v in np.percentile(L, (5, 95))], note=note, licence="CC0 (" + src + ")")
    p = os.path.join(MD, "MANIFEST_timber.json")
    j = json.load(open(p)) if os.path.exists(p) else dict(sets={})
    j["sets"][name] = e
    json.dump(j, open(p, "w"), indent=1)
    print(name, e["mean_linear_albedo"], e["albedo_p05_p95"], flush=True)


def detail(p, wide=S // 24):
    """a photograph's fine structure as a factor round 1: large tones out, pale chips and nails out"""
    g = p @ LUM
    lo = gaussian_filter(g, wide, mode="wrap")
    q = p / (lo[..., None] + .012) * (lo.mean() + .012)
    q /= q.mean((0, 1))
    L = q @ LUM
    al = gaussian_filter1d(gaussian_filter1d(L, 60, axis=0, mode="wrap"), 1.2, axis=1, mode="wrap")
    bad = np.clip(gaussian_filter(L - al, 2) - .16, 0, None) * 8
    bad = np.clip(gaussian_filter(maximum_filter(np.clip(bad, 0, 1), 13), 5), 0, 1)[..., None]
    along = np.stack([gaussian_filter1d(q[..., k], 70, axis=0, mode="wrap") for k in range(3)], -1)
    return q * (1 - bad) + along * bad


def grain(name, seed, knots, rings, wash, arch, nchk, nfine, mean, note):
    rng = np.random.default_rng(seed)
    iy, ix = np.mgrid[0:S, 0:S].astype("f4")
    x, y = ix / S, iy / S * 2                                                                   # metres
    u = x + .010 * noise(rng, 3, 1.6) + .0020 * noise(rng, 11, 5) + arch * noise(rng, 4.5, 1.3)
    core, kn, kr, kd = np.zeros_like(x), np.zeros_like(x), np.zeros_like(x), np.full_like(x, 9)
    for i in range(knots):
        cx, cy, r = rng.random(), rng.random() * 2, rng.uniform(.006, .016)
        dx, dy = (x - cx + .5) % 1 - .5, (y - cy + 1) % 2 - 1
        a = np.arctan2(dy, dx)
        d = np.sqrt((dx / r) ** 2 + (dy / (r * rng.uniform(1.1, 1.8))) ** 2) * (1 + .07 * np.sin(2 * a + i) + .05 * np.sin(3 * a + 2 * i) + .03 * np.sin(7 * a + i))
        u -= np.tanh(dx / (r * .35)) * r * .95 * np.exp(-(np.abs(dx) / (r * 3.2)) ** 1.3 - (np.abs(dy) / (r * 5.5)) ** 1.6)
        core = np.maximum(core, smooth(-d, -1.25, -.75)); kn = np.maximum(kn, np.exp(-(d / 2.2) ** 2)); kd = np.minimum(kd, d)
        kr = np.where(d < 1.6, d * 5.2 + .8 * np.sin(a * 2 + i) + .4 * np.sin(a * 5 + 2 * i) + 10 * i, kr)
    n0 = noise(rng, 130, 260)
    N1 = S * 4
    v = np.zeros(N1)
    for f, w in rings:
        k = np.arange(1, int(f * 2.6)); F = np.zeros(N1 // 2 + 1, complex)
        F[k] = np.exp(-((k - f) / (f * .45)) ** 2) * np.exp(2j * np.pi * rng.random(len(k)))
        q = np.fft.irfft(F, N1); v += w * q / q.std()
    look = lambda c: np.interp((c % 1).ravel(), np.arange(N1) / N1, v, period=1).reshape(c.shape).astype("f4")  # noqa: E731
    R = look(u)
    R = R * (1 - core) + core * (np.sin(kr * 2 * np.pi / 3.1) * .7 + .5 * n0)
    late = smooth(R, .05, 1.10)                                                                 # hard latewood stands proud
    sh = (u - x) * S
    fib = map_coordinates(noise(rng, 900, 12) * .6 + noise(rng, 420, 8) * .6, [iy, ix + sh], order=1, mode="grid-wrap")
    rot = smooth(noise(rng, 8, 2.6) + .35 * noise(rng, 40, 8), -.4, 1.3)                       # where the soft wood has washed out most
    chk, chk2 = np.zeros_like(x), np.zeros_like(x)

    def cut(dst, x0, y0, ln, wd, dep):
        """a spindle-shaped split that follows the grain; ln, wd in metres"""
        n = int(ln / 2 * S)
        yy = np.arange(int((y0 - ln / 2) / 2 * S), int((y0 - ln / 2) / 2 * S) + n) % S
        half = int((wd * 4 + .035) * S)
        xx = np.arange(int(x0 * S) - half, int(x0 * S) + half) % S
        t = np.linspace(-1, 1, n)
        w = wd * np.clip(1 - np.abs(t) ** 1.7, 0, 1) ** .8 * (1 + .25 * np.sin(t * 9 + x0 * 90))
        ce = min(ln / .3, 1.6) * (.0012 * np.sin(t * 4 + y0 * 40) + .0004 * np.sin(t * 15 + x0 * 70))
        d = (u[np.ix_(yy, xx)] - x0 - ce[:, None] + .5) % 1 - .5
        q = dep * np.exp(-(np.abs(d) / np.maximum(w, 1e-5)[:, None]) ** 2.4) * (w > wd * .04)[:, None]
        dst[np.ix_(yy, xx)] = np.maximum(dst[np.ix_(yy, xx)], q)
    clus = noise(rng, 6, 3)
    for _ in range(nfine):
        x0, y0 = rng.random(), rng.random() * 2
        if rng.random() < .10 + .9 * smooth(clus[int(y0 / 2 * S), int(x0 * S)], -.3, 1.6):
            cut(chk2, x0, y0, rng.uniform(.03, .16), rng.uniform(.0004, .0010), rng.uniform(.5, 1))
    for _ in range(nchk):
        cut(chk, rng.random(), rng.random() * 2, rng.uniform(.14, .75), rng.uniform(.0008, .0026), rng.uniform(.7, 1))
    chk, chk2 = chk * (1 - core * .8), chk2 * (1 - core)
    h = wash * (.0010 + .0016 * rot) * (late - .5) + .00026 * fib * (.6 + rot) - .0046 * chk - .0017 * chk2 + .0014 * kn * (1 - core) + .0010 * core + .0008 * noise(rng, 9, 4)
    # colour: fine structure of three photographs, each used where the others are not, laid along the bent grain
    P = os.path.join(PR, "_cache", "polyhaven", "tex")
    A = [detail(photo(f"{MD}/Driftwood/T_Driftwood_BaseColor_2K.jpg")), detail(photo(P + "/old_planks_02/diff.jpg")), detail(photo(f"{MD}/LogBarkless/T_LogBarkless_BaseColor_2K.jpg"))]
    col = np.zeros((S, S, 3), "f4"); W = np.full((S, S), 1e-6, "f4")
    for q, k in zip(A, (1.0, .9, .6)):
        for _ in range(2):                                                                      # two lays each, so that nothing comes back at 1 m
            ox, oy = rng.integers(0, S, 2)
            f = map_coordinates(noise(rng, 7, 2.6), [iy, ix], order=0) * 1.0
            w = k * np.exp(1.6 * f)
            sx = rng.choice([-1, 1])
            c = [iy * 2 * rng.choice([-1, 1]) + oy, sx * (ix + sh * .5) + ox]
            col += w[..., None] * np.stack([map_coordinates(q[..., j], c, order=1, mode="grid-wrap") for j in range(3)], -1)
            W += w
    col /= W[..., None]
    L = col @ LUM
    col = 1 + (col - 1) * 1.15 + (L / L.mean() - 1)[..., None] * .25
    tone = 1 + .11 * noise(rng, 16, 1.6) + .06 * noise(rng, 60, 2.2)                             # long pale and dark bands
    hue = noise(rng, 9, 1.8)[..., None] * np.array([.035, 0, -.055], "f4")
    hol = 1 - late
    cav = np.clip((gaussian_filter(h, S / 420, mode="wrap") - h) / .0011, -1, 1)
    col = col * (np.array([1.02, .995, .945], "f4") + hue) * tone[..., None]
    col = col * (1.16 - .34 * hol * (.35 + .65 * rot) - .30 * np.clip(cav, 0, 1) + .20 * np.clip(-cav, 0, 1))[..., None]
    q = (hol * rot * .6)[..., None]
    col = col * (1 - q + q * np.array([1.10, .95, .74], "f4"))
    col = col * mean / (col @ LUM).mean()
    col = col * (1 - np.clip(chk * 1.1 + .60 * chk2, 0, 1)[..., None] * np.array([.86, .88, .90], "f4"))
    kc = np.array([.135, .085, .052], "f4") * (1 + .25 * np.sin(kr * 2 * np.pi / 3.1) + .12 * n0)[..., None]
    col = col * (1 - core[..., None] * .78) + kc * core[..., None] * .78 - .07 * np.exp(-((kd - 1.12) / .10) ** 2)[..., None]
    col = col * (1 - .22 * (kn * (1 - core))[..., None])
    col[..., 1] = np.minimum(col[..., 1], col[..., 0] * .99); col[..., 2] = np.minimum(col[..., 2], col[..., 0] * .965)   # the photographs' blue-violet patches: old pine is grey, never lavender
    col = np.clip(col, .045, .74)
    occ = np.clip(1 - .45 * np.clip(cav, 0, 1) - .65 * chk - .30 * chk2, .2, 1)
    rough = np.clip(.82 + .08 * hol - .08 * late + .02 * noise(rng, 30, 60) + .05 * chk, .58, .97)
    save(name, col, normal(h, 1 / S, 2 / S, 1.1), occ, rough, np.ptp(h), 1.0, note + " Sheet 1 m across the grain, 2 m along it (UV: u in metres, v in metres / 2).", True, "fine colour from the Poly Haven / ambientCG scans behind Driftwood, LogBarkless and old_planks_02; relief grown in timber/mats.py")


def one_end(rng, n, kind):
    """A weathered log end on n x n pixels, .45 m. kind 0 round, 1 pith far off, 2 axed, 3 brown rotten heart"""
    y, x = np.mgrid[0:n, 0:n].astype("f4") / n - .5
    N = lambda a, b: noise(rng, a, b, n)  # noqa: E731
    cx, cy = {0: (.02, -.015), 1: (.13, .07), 2: (-.05, .06), 3: (-.03, -.04)}[kind]
    n1, n2, n3 = N(4, 4), N(14, 14), N(200, 200)
    X_, Y_ = x - cx, y - cy
    r, a, ro = np.hypot(X_, Y_), np.arctan2(Y_, X_), np.hypot(x, y)
    b = cx * np.cos(a) + cy * np.sin(a)
    s = r / (-b + np.sqrt(np.maximum(b ** 2 + .44 ** 2 - cx ** 2 - cy ** 2, 1e-6)))
    s2 = s * (1 + .022 * n1 + .005 * n2)
    rn = int(rng.integers(26, 44))
    w = np.cumsum(rng.uniform(.5, 1.7, rn) * np.linspace(1.35, .7, rn)); w = np.r_[0, w / w[-1]]
    i = np.clip(np.searchsorted(w, np.clip(s2, 0, .9999), side="right") - 1, 0, rn - 1)
    f = (s2 - w[i]) / (w[i + 1] - w[i])
    late = smooth(f, .30, .90) * (1 - smooth(f, .93, 1.0))
    chk = np.zeros_like(x)
    big = int(rng.integers(2, 5))
    for k in range(big + 70):
        q = rng.random() * 6.283 if k >= big else (k + rng.uniform(-.35, .35)) * 6.283 / big
        s0 = rng.uniform(.0, .18) if k < big else 1 - rng.uniform(.12, .75) ** 1.2
        wob = (.030 * np.sin(s * 4 + k) + .010 * np.sin(s * 17 + 2.7 * k) + .012 * n2) * (.4 + .6 * s)
        d = np.abs((a - q + wob + np.pi) % (2 * np.pi) - np.pi) * r
        ww = (rng.uniform(.0035, .0075) if k < big else rng.uniform(.0008, .0024)) * smooth(s, s0, s0 + (.7 if k < big else .35))
        chk = np.maximum(chk, np.where(ww > 1e-5, np.exp(-(d / np.maximum(ww, 1e-5)) ** 2.6), 0) * (1 if k < big else .85))
    ra = np.fft.irfft(np.where((np.arange(4097) > 40) & (np.arange(4097) < 300), np.exp(2j * np.pi * rng.random(4097)), 0), 8192)
    ray = np.interp((a + .02 * n2) % (2 * np.pi), np.arange(8192) / 8192 * 2 * np.pi, ra / ra.std(), period=2 * np.pi).astype("f4").clip(-1.8, 1.8) * .5
    wash = smooth(s, .12, .9)
    h = .0019 * (.45 + wash) * (late - .5) + .0013 * wash * ray * (.5 + .5 * late) - .010 * chk + .0006 * n2 + .0003 * n3
    if kind == 2:                                                                               # the axe's facets
        t = (x * .8 + y * .6) * 15 + .5 * n1
        saw = t - np.floor(t)
        h += .0045 * (saw - .5) * smooth(-s, -1, -.8)
    e = photo(f"{MD}/EndGrain/T_EndGrain_BaseColor_2K.jpg", n)
    g = e @ LUM
    lo = gaussian_filter(np.where(ro < .43, g, .22), n / 20)
    det = np.clip(e / (lo[..., None] + .02), .35, 1.8); det = det / (det @ LUM).mean()
    det = det @ LUM[:, None] * .78 + det * .22                                                   # weathered grey: only the heart keeps some brown
    base = np.array([.365, .350, .320], "f4") * (1 + .10 * n1 + .05 * n2)[..., None]
    ht = smooth(-s, -.62, -.1)[..., None] * (.75 if kind == 3 else .16)
    base = base * (1 - ht * np.array([.38, .56, .74], "f4"))
    cav = np.clip((gaussian_filter(h, n / 330) - h) / .0011, -1, 1)
    col = base * (.45 + .55 * det) * (1.12 - .34 * (1 - late) * (.4 + .6 * wash) + .14 * ray * wash - .34 * np.clip(cav, 0, 1) + .26 * np.clip(-cav, 0, 1))[..., None]
    col = col * (1 - .28 * smooth(n1 + .5 * n2, .2, 1.8))[..., None]
    if kind in (1, 3):                                                                          # algae in the lower half
        m = (smooth(y + .10 * n1, .05, .35) * .55)[..., None]
        col = col * (1 - m) + col * m * np.array([.62, .74, .36], "f4")
    col = np.clip(col * (1 - .88 * np.clip(chk * 1.15, 0, 1))[..., None], .02, .74)
    ins = smooth(-ro, -.462, -.436)[..., None]
    col = col * ins + np.array([.27, .255, .225], "f4") * (1 - ins)
    h = np.where(ro < .47, h, 0)
    return col, normal(h, .45 / n, .45 / n), np.clip(1 - .45 * np.clip(cav, 0, 1) - .75 * chk, .12, 1), np.clip(.88 - .05 * late + .02 * n2, .6, .98), np.ptp(h)


def log_end():
    q = [one_end(np.random.default_rng(770 + k), S // 2, k) for k in range(4)]
    put = lambda j: np.vstack([np.hstack([q[0][j], q[1][j]]), np.hstack([q[2][j], q[3][j]])])  # noqa: E731
    save("TB_LogEnd", put(0), put(1), put(2), put(3), max(r[4] for r in q), .90, "Four weathered log ends, 2 x 2; disc centres at .25 / .75, disc radius .22 of the sheet (.198 m). Not tileable.", False, "fine colour from the scan behind EndGrain; relief grown in timber/mats.py")


def trodden():
    n = "ST_Earth" if os.path.exists(f"{MD}/ST_Earth/T_ST_Earth_BaseColor_2K.png") else "ST_Trodden"
    im = np.asarray(Image.open(glob.glob(f"{MD}/{n}/T_{n}_BaseColor_2K.*")[0]).convert("RGBA"), "f4")[..., :3] / 255
    c = lin(im); L = c @ LUM
    c = c * (.21 / L.mean()) * np.array([1.03, 1.0, .93], "f4")
    c = np.clip(c * (1 - .35 * smooth(L / L.mean(), 1.8, 3.2))[..., None], .05, .6)                # a dry, dusty indoor floor
    rd = lambda m: np.asarray(Image.open(glob.glob(f"{MD}/{n}/T_{n}_{m}_2K.*")[0]).convert("RGB"), "f4") / 255  # noqa: E731
    o = rd("ORM")
    save("TB_Trodden", c, rd("Normal"), o[..., 0], np.clip(o[..., 1], .75, 1), .02, 1.9, "Dry trodden earth for floors, opaque.", True, f"a lighter copy of {n}, see MANIFEST_stone_turf.json")


SETS = dict(
    TB_OldLog=lambda: grain("TB_OldLog", 61, 15, [(75, .6), (170, 1.0), (330, .5)], 1.0, 0.0, 60, 4200, .33, "Old log face: silver, furrowed along the grain, knots, long checks."),
    TB_Board=lambda: grain("TB_Board", 88, 7, [(45, .8), (120, 1.0), (260, .6)], .62, .012, 34, 2600, .345, "Riven or split board face: arched and straight grain, few knots, fine splits; no chips or nails that would repeat."),
    TB_LogEnd=log_end, TB_Trodden=trodden)

if __name__ == "__main__":
    p = os.path.join(MD, "MANIFEST_timber.json")
    j = json.load(open(p)); j["sets"] = {k: v for k, v in j["sets"].items() if k in SETS or k == "TB_Carve"}; json.dump(j, open(p, "w"), indent=1)
    for k in sys.argv[1:] or SETS:
        SETS[k]()

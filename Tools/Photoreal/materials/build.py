#!/usr/bin/env python3
"""Builds the shared material sets from CC0 scans:  Data/Photoreal/Materials/<Set>/T_<Set>_{BaseColor,Normal,ORM,Height}.* + MANIFEST.json

  python3 Tools/Photoreal/bl.py --cmd python3 Tools/Photoreal/materials/build.py [Set ...]      (no names = all)
  python3 Tools/Photoreal/materials/build.py --fetch        downloads the scans it needs into the cache first

Every recipe works in linear light and in surface slopes, keeps the scan's own detail, and ends in tone(), which sets the measured mean
albedo. Everything procedural (noise, straws, roots, hairs, dents) wraps at the tile border by construction.
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
from scipy.spatial import cKDTree
from scipy.special import erf

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache")
OUT = os.path.join(ROOT, "Data", "Photoreal", "Materials")
N = 4096
LUM = np.array([0.2126, 0.7152, 0.0722], "f4")
PH = "rough_wood brown_planks_03 brown_planks_08 mossy_rock rock_3 rock_boulder_dry burned_ground_01 brown_mud_dry excavated_soil_wall reed_roof_04 sakura_bark brown_leather fabric_leather_02 leather_white".split()
AC = "Rock050 Ground048 Grass004 Ground037 Moss002 ThatchedRoof001B TreeEnd005 Metal025 Shells001 Wood096 Wood060 Rocks022 Fabric077".split()


# ---------------------------------------------------------------- basics
def lin(a):
    a = np.asarray(a, "f4") / 255
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4).astype("f4")


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def grey(path, n=N):
    im = Image.open(path)
    a = np.asarray(im, "f4")
    if a.ndim == 3:
        a = a[..., 0]
    a = a / (65535 if im.mode.startswith("I") else 255)
    return size(a, n, n)


def size(a, h, w):
    if a.shape[:2] == (h, w):
        return a.astype("f4")
    f = lambda c: np.asarray(Image.fromarray(c.astype("f4"), "F").resize((w, h), Image.LANCZOS if h < c.shape[0] else Image.BICUBIC), "f4")
    return f(a) if a.ndim == 2 else np.dstack([f(a[..., i]) for i in range(a.shape[2])])


def scan(i):
    """dict c (linear colour), s (normal slopes x right, y up), h (height 0..1), r, ao, m"""
    p = os.path.join(CACHE, "polyhaven", "tex", i)
    if os.path.isdir(p):
        f = {os.path.splitext(x)[0]: os.path.join(p, x) for x in os.listdir(p)}
        c, nr, h = f["diff"], f["nor_gl"], f.get("disp")
        arm = size(np.asarray(Image.open(f["arm"]).convert("RGB"), "f4") / 255, N, N)
        ao, r, m = arm[..., 0], arm[..., 1], arm[..., 2]
    else:
        p = os.path.join(CACHE, "ambientcg", i)
        g = lambda k: next((os.path.join(p, x) for x in os.listdir(p) if x.endswith("_" + k + ".jpg")), None)
        c, nr, h = g("Color"), g("NormalGL"), g("Displacement")
        r = grey(g("Roughness"))
        m = grey(g("Metalness")) if g("Metalness") else np.zeros((N, N), "f4")
        ao = grey(g("AmbientOcclusion")) if g("AmbientOcclusion") else None
    c = size(lin(Image.open(c).convert("RGB")), N, N)
    v = np.asarray(Image.open(nr).convert("RGB"), "f4") / 127.5 - 1
    s = size(v[..., :2] / np.maximum(v[..., 2:], 0.15), N, N)
    s -= s.mean((0, 1))
    h = norm(grey(h)) if h else norm(blur((c @ LUM), 2))
    d = dict(c=np.maximum(c, 0), s=s, h=h, r=r, m=m)
    d["ao"] = ao if ao is not None else cavity(h)
    return d


def norm(h, lo=0.5, hi=99.5):
    a, b = np.percentile(h[::7, ::7], (lo, hi))
    return np.clip((h - a) / max(b - a, 1e-6), 0, 1).astype("f4")


def blur(a, s):
    if s > 24:       # cheap: blur a small copy, still wrapping
        k = 512
        b = size(a, k, k)
        b = nd.gaussian_filter(b, [s * k / a.shape[0]] * 2 + [0] * (a.ndim - 2), mode="wrap")
        b = np.pad(b, [(4, 4), (4, 4)] + [(0, 0)] * (a.ndim - 2), mode="wrap")
        q = a.shape[0] // k
        return size(b, a.shape[0] + 8 * q, a.shape[1] + 8 * q)[4 * q:-4 * q, 4 * q:-4 * q]
    return nd.gaussian_filter(a, [s] * 2 + [0] * (a.ndim - 2), mode="wrap")


def cavity(h, k=2.2):
    return np.clip(1 + k * np.minimum(h - blur(h, 12), 0) + k * np.minimum(h - blur(h, 60), 0), 0.25, 1).astype("f4")


def noise(seed, cells=6, beta=2.2, ax=1.0, ay=1.0, n=N):
    """wrapping fractal noise with a flat histogram 0..1. cells = biggest features per tile; ay < 1 stretches it along y."""
    k = min(n, 2048) if cells < 200 else n
    fy, fx = np.fft.fftfreq(k)[:, None] * k, np.fft.rfftfreq(k)[None] * k
    q = np.sqrt((fx / ax) ** 2 + (fy / ay) ** 2)
    rng = np.random.default_rng(seed)
    sp = (rng.normal(size=q.shape) + 1j * rng.normal(size=q.shape)) * np.where(q >= 0.5, (1 + (q / cells) ** 2) ** (-beta / 2), 0) * (q > 0)
    a = np.fft.irfft2(sp, (k, k)).astype("f4")
    a = 0.5 + 0.5 * erf((a - a.mean()) / a.std() / 1.4142).astype("f4")
    if k != n:
        a = np.pad(a, 4, mode="wrap")
        q = n // k
        a = size(a, n + 8 * q, n + 8 * q)[4 * q:-4 * q, 4 * q:-4 * q]
    return a


def step(a, lo, hi):
    t = np.clip((a - lo) / (hi - lo), 0, 1)
    return (t * t * (3 - 2 * t)).astype("f4")


def slope(h, tile):
    """slopes of a height given in metres"""
    px = tile / h.shape[0]
    return np.dstack([(np.roll(h, 1, 1) - np.roll(h, -1, 1)) / (2 * px), (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * px)]).astype("f4")


def apply(d, f):
    return {k: f(v) for k, v in d.items()}


def roll(d, y, x):
    return apply(d, lambda v: np.roll(v, (y, x), (0, 1)))


def rot(d):
    """a quarter turn counter-clockwise"""
    d = apply(d, lambda v: np.rot90(v).copy())
    d["s"] = np.dstack([-d["s"][..., 1], d["s"][..., 0]])
    return d


def mirror(d):
    d = apply(d, lambda v: v[:, ::-1].copy())
    d["s"][..., 0] *= -1
    return d


def mix(a, b, m, only=None):
    """a where m = 0, b where m = 1"""
    o = {}
    for k in a:
        w = m if a[k].ndim == 2 else m[..., None]
        o[k] = a[k] * (1 - w) + b[k] * w if (only is None or k in only) else a[k]
    return o


def hmix(a, b, m, soft=0.18, bias=1.0):
    """mix that follows the relief: b shows first where it stands proud of a"""
    w = step((b["h"] - a["h"]) * 0.5 * bias + (m - 0.5) * (1 + soft + bias), -soft / 2, soft / 2)
    return mix(a, b, w), w


def crop(d, x0, y0, x1, y1, seed=1, margin=0.16):
    """a window (fractions of the tile) of a scan, made seamless again by a noisy cross-fade over the margin"""
    M = int(N * margin)
    L = N + M
    box = [int(round(v * N)) for v in (x0, y0, x1, y1)]
    e = apply(d, lambda v: size(v[box[1]:box[3], box[0]:box[2]], L, L))
    ramp = 1 - np.arange(M, dtype="f4") / (M - 1)
    nz = (noise(seed, 40, 1.8)[:, :M] - 0.5) * 0.9 * (4 * ramp * (1 - ramp))
    w = step(ramp[None] + nz, 0.25, 0.75)

    def f(v):
        def one(v, w):      # along x
            W = w[:v.shape[0]] if v.ndim == 2 else w[:v.shape[0], :, None]
            o = v[:, :N].copy()
            o[:, :M] = v[:, N:] * W + v[:, :M] * (1 - W)
            return o
        big = np.vstack([w, w[:M]])
        v = one(v, big)
        return one(v.swapaxes(0, 1), np.roll(w, 700, 0)).swapaxes(0, 1)
    return apply(e, f)


def spread(d, seed=1, ay=0.25, cells=7, flip=True):
    """2 x 2 tiles of a scan in one, broken up with a shifted, mirrored second copy so the repeat cannot be seen"""
    q = apply(d, lambda v: np.tile(size(v, N // 2, N // 2), (2, 2) if v.ndim == 2 else (2, 2, 1)))
    e = roll(mirror(q) if flip else q, 730, 1210)
    f = roll(q, 1400, 517)
    o = mix(q, e, step(noise(seed, cells, 2.4, 1, ay), 0.42, 0.52))
    return mix(o, f, step(noise(seed + 50, cells, 2.4, 1, ay), 0.62, 0.72))


def lum(c):
    return (c @ LUM).astype("f4")


def even(c, s, amt=0.8):
    """takes out broad light and shade that the photo baked in"""
    Y = lum(c)
    b = blur(Y, s)
    return c * ((b.mean() / np.maximum(b, 1e-3)) ** amt)[..., None]


def tone(c, target, sat=1.0, con=1.0, lo=0.012, hi=0.8, gain=1.0):
    """contrast and saturation in linear light, then the mean colour is moved to target (linear RGB). gain < 1 keeps some scan tint."""
    Y = np.maximum(lum(c), 1e-4)
    m = Y.mean()
    o = (m * (Y / m) ** con)[..., None] * np.maximum(1 + (c / Y[..., None] - 1) * sat, 0)
    t = np.array(target, "f4")
    for _ in range(4):
        o = np.clip(o * (t / np.maximum(o.mean((0, 1)), 1e-5)) ** gain, lo, hi)
    return o.astype("f4")


def strokes(seed, n, length, width, angle=0.0, spread_=3.14, curve=0.3, density=None, profile=True, seg=6):
    """n wrapping strokes. length, width in pixels (lo, hi); angle 0 = along +y (down). Returns value 0..1 per stroke (0 = none), height 0..1"""
    rng = np.random.default_rng(seed)
    val, hgt = Image.new("F", (N, N)), Image.new("F", (N, N))
    dv, dh = ImageDraw.Draw(val), ImageDraw.Draw(hgt)
    for i in range(n):
        x, y = rng.uniform(0, N, 2)
        if density is not None and rng.uniform() > density[int(y), int(x)]:
            continue
        L, w = rng.uniform(*length), rng.uniform(*width)
        a = angle + rng.normal() * spread_ if spread_ < 3 else rng.uniform(0, 6.283)
        b = rng.normal() * curve / seg
        P = [(x, y)]
        for _ in range(seg):
            a += b + rng.normal() * curve * 0.25 / seg
            P.append((P[-1][0] + np.sin(a) * L / seg, P[-1][1] + np.cos(a) * L / seg))
        v, base = rng.uniform(0.15, 1), 0.35 + 0.3 * i / n
        xs, ys = [p[0] for p in P], [p[1] for p in P]
        for ox in [o for o in (-N, 0, N) if max(xs) + o > -20 and min(xs) + o < N + 20]:
            for oy in [o for o in (-N, 0, N) if max(ys) + o > -20 and min(ys) + o < N + 20]:
                Q = [(p[0] + ox, p[1] + oy) for p in P]
                dv.line(Q, fill=float(v), width=max(1, round(w)), joint="curve" if w > 3 else None)
                for k, z in ((1.0, 0.0), (0.72, 0.2), (0.42, 0.35)) if profile and w > 3 else ((1.0, 0.2),):
                    dh.line(Q, fill=float(base + z), width=max(1, round(w * k)))
    return np.asarray(val, "f4"), nd.gaussian_filter(np.asarray(hgt, "f4"), 0.8, mode="wrap")


def lay(d, val, hgt, cols, tile, high, rough, edge=0.7):
    """lays drawn strokes (straws, roots) on a surface: colour ramp by stroke, own slopes, a dark contact line round them"""
    m = np.clip(nd.gaussian_filter((val > 0).astype("f4"), edge, mode="wrap") * 1.6 - 0.3, 0, 1)
    sh = nd.gaussian_filter(np.roll((val > 0).astype("f4"), (3, 1), (0, 1)), 3.5, mode="wrap") * (1 - m)
    cols = np.array(cols, "f4")
    t = np.clip(val, 0, 1) * (len(cols) - 1)
    i = np.minimum(t.astype(int), len(cols) - 2)
    c = cols[i] * (1 - (t - i))[..., None] + cols[i + 1] * (t - i)[..., None]
    c = c * (0.55 + 0.6 * noise(901, 700, 1.0))[..., None] * (0.7 + 0.5 * hgt)[..., None]
    o = dict(d)
    o["c"] = (d["c"] * (1 - 0.55 * sh)[..., None]) * (1 - m[..., None]) + c * m[..., None]
    o["s"] = d["s"] * (1 - m[..., None]) + np.clip(slope(hgt * high, tile), -1.6, 1.6) * np.maximum(m, 0.25 * (val > 0))[..., None]
    o["r"] = d["r"] * (1 - m) + rough * m
    o["ao"] = d["ao"] * (1 - 0.45 * sh) * (1 - m) + m
    o["h"] = np.maximum(d["h"], m * (d["h"] * 0.7 + 0.35 * hgt))
    return o


def relief(d, tile, amp, keep=6):
    """fine relief the scan only holds as colour: dark grain and pits lie deeper. amp in metres"""
    Y = lum(d["c"])
    q = np.clip(blur(Y, 1.0) / np.maximum(blur(Y, keep), 1e-3), 0.4, 1.6)
    d["s"] = d["s"] + np.clip(slope(q * amp, tile), -0.9, 0.9)
    return d


def rmap(r, lo, hi):
    return lo + (hi - lo) * norm(r, 1, 99)


# ---------------------------------------------------------------- the sets
# Look at the normal map of every ground scan first: brown_mud_02 and brown_mud_03 are full of modern boot-sole prints.
SETS = {}


def mset(name, tile, amp, src, note="", **kw):
    def deco(f):
        SETS[name] = dict(fn=f, tile=tile, amp=amp, src=src, note=note, **kw)
        return f
    return deco


@mset("BasaltFieldstoneA", 1.0, 0.012, ["Rock050"], "Fine-grained dark basalt, frost-worn skin with a few pale crust lichens. Skin of single stones, no joints.", size_from="estimate")
def _(t):
    d = scan("Rock050")
    c = even(d["c"], 500, 0.5)
    Y = lum(c)
    yl = step((c[..., 0] + c[..., 1]) / 2 / np.maximum(c[..., 2], 1e-3), 1.6, 2.6)
    c = c * (1 - yl[..., None] * 0.45) + yl[..., None] * 0.45 * Y[..., None] * np.array([1.05, 1.02, 0.86], "f4")
    n = noise(11, 4, 2.0)
    c = c * (0.72 + 0.56 * n)[..., None] * (0.72 + 0.28 * d["ao"])[..., None]
    c *= 1 + (np.array([0.16, 0.02, -0.2], "f4") * step(noise(12, 5, 1.8), 0.62, 0.9)[..., None])   # iron stain
    d["c"] = tone(c, (0.076, 0.073, 0.069), 0.7, 1.1)
    d["r"] = np.clip(rmap(d["r"], 0.62, 0.92) - 0.1 * (1 - n), 0.4, 1)
    d["s"] *= 1.1
    return d


@mset("BasaltFieldstoneB", 1.5, 0.014, ["rock_3"], "Vesicular (gas-pocked) basalt with crusts of grey and rusty lichen. Skin of single stones, no joints.")
def _(t):
    d = scan("rock_3")
    c = even(d["c"], 400, 0.6)
    Y = np.maximum(lum(c), 1e-3)
    crust = step(Y / blur(Y, 40), 1.35, 2.2)
    rust = step(c[..., 0] / np.maximum(c[..., 2], 1e-3), 3.2, 6.0) * step(Y, 0.08, 0.2)
    base = Y[..., None] * (1 + (c / Y[..., None] - 1) * 0.28)
    c = base * (0.75 + 0.5 * noise(21, 4, 2.0))[..., None]
    c = c * (1 - 0.35 * crust[..., None]) + 0.35 * crust[..., None] * np.array([0.2, 0.2, 0.18], "f4")
    c = c * (1 - 0.35 * rust[..., None]) + 0.35 * rust[..., None] * np.array([0.22, 0.11, 0.045], "f4")
    d["c"] = tone(c, (0.074, 0.068, 0.062), 1.0, 0.95)
    d["r"] = rmap(d["r"], 0.68, 0.95)
    return d


@mset("GneissLichen", 3.0, 0.03, ["mossy_rock"], "Grey gneiss crusted with map lichen, crottle and black lichen. Upward and west faces of old stone.")
def _(t):
    d = scan("mossy_rock")
    c = even(d["c"], 500, 0.4)
    Y = np.maximum(lum(c), 1e-3)
    green = step(c[..., 1] / np.maximum(c[..., 2], 1e-3), 1.5, 3.0)
    keep = step(noise(31, 5, 2.0), 0.35, 0.75)      # only some patches stay yellow-green, the rest go to grey-white crottle
    pale = Y[..., None] * np.array([1.25, 1.3, 1.12], "f4")
    w = (green * (0.35 + 0.6 * (1 - keep)))[..., None]
    c = c * (1 - w) + pale * w
    band = noise(32, 9, 1.6, 0.35, 1.6)
    c = c * (1 - 0.35 * (1 - green) * step(band, 0.55, 0.8))[..., None]
    d["c"] = tone(c, (0.170, 0.172, 0.142), 0.85, 1.05)
    d["r"] = rmap(d["r"], 0.72, 0.96)
    return d


@mset("TurfBlock", 1.4, 0.022, ["Ground048", "brown_mud_dry"], "Cut side of old turf: dry grey-brown skin over dark humus, thin level layers, matted with fine roots. Joints between blocks are geometry. V up = up.")
def _(t):
    a, b = scan("Ground048"), scan("brown_mud_dry")
    band = noise(41, 26, 1.9, 0.16, 1.3)                                # thin level layers
    wob, n = noise(42, 9, 1.8, 0.6, 1.4), noise(45, 5, 2.0)
    d, _w = hmix(a, b, 0.36 * wob + 0.22 * band, 0.35, 0.8)
    Y = lum(even(d["c"], 160, 0.8))
    k = np.clip(0.55 * band + 0.45 * wob + 0.35 * (n - 0.5) + 0.25 * (d["h"] - 0.5), 0, 1)
    pal = np.array([(0.030, 0.021, 0.015), (0.066, 0.047, 0.032), (0.112, 0.082, 0.057), (0.175, 0.138, 0.102)], "f4")
    q = k * 3
    i = np.minimum(q.astype(int), 2)
    c = pal[i] * (1 - (q - i))[..., None] + pal[i + 1] * (q - i)[..., None]
    d["c"] = (c * (np.clip(Y / Y.mean(), 0.15, 2.6) ** 0.75)[..., None]).astype("f4")
    d["s"] = d["s"] * 0.9 + np.clip(slope(blur(band, 5) * 0.008 + blur(wob, 9) * 0.008, t), -0.7, 0.7)
    v, h = strokes(43, 24000, (60, 260), (1, 2.2), 1.57, 0.75, 1.6, np.clip(0.3 + 0.8 * wob, 0, 1), False, 7)
    d = lay(d, v, h, [(0.075, 0.053, 0.036), (0.16, 0.122, 0.085), (0.27, 0.218, 0.155)], t, 0.0007, 0.9)
    v, h = strokes(44, 420, (160, 620), (2.4, 5), 0.3, 1.0, 1.8, np.clip(n * 1.2, 0, 1), True, 12)
    d = lay(d, v, h, [(0.045, 0.03, 0.02), (0.15, 0.105, 0.068)], t, 0.002, 0.85)
    d["c"] = tone(d["c"], (0.094, 0.069, 0.047), 1, 1)
    d["r"] = np.clip(rmap(d["r"], 0.82, 0.98), 0.75, 1)
    return d


@mset("LivingTurf", 1.4, 0.014, ["Grass004", "Ground037"], "Ground under the grass cards of a roof or home-field: short grass, moss, dead blades. Do not use bare close to the player: put grass cards on it.")
def _(t):
    a, b = scan("Grass004"), crop(scan("Ground037"), 0.05, 0.1, 0.72, 0.77, 5)
    n = noise(51, 5, 2.2)
    a["c"] = tone(a["c"] * (0.7 + 0.6 * n)[..., None], (0.080, 0.096, 0.036), 0.85, 0.9)
    dry = step(noise(52, 6, 1.9), 0.55, 0.9)[..., None]
    a["c"] = a["c"] * (1 - 0.6 * dry) + 0.6 * dry * lum(a["c"])[..., None] * np.array([1.45, 1.12, 0.55], "f4")
    b["c"] = tone(even(b["c"], 300, 0.6), (0.088, 0.090, 0.036), 0.75, 1.1)
    d, _w = hmix(a, b, noise(53, 6, 1.9) * 0.9, 0.3, 0.5)
    v, h = strokes(54, 5200, (90, 260), (1.4, 3.2), 0.2, 9, 0.9, np.clip(noise(55, 5) * 1.3 - 0.15, 0, 1), False, 6)
    d = lay(d, v, h, [(0.07, 0.075, 0.025), (0.16, 0.125, 0.06), (0.27, 0.21, 0.115)], t, 0.0012, 0.75)
    d["c"] = tone(d["c"], (0.082, 0.088, 0.035), 1, 1)
    d["r"] = np.clip(rmap(d["r"], 0.7, 0.95), 0, 1)
    return d


@mset("Moss", 0.6, 0.02, ["Moss002"], "Cushion moss, olive to dark green with browned tips.", size_from="estimate")
def _(t):
    d = scan("Moss002")
    c = even(d["c"], 250, 0.7)
    n, k = noise(61, 6, 1.9), step(noise(62, 9, 1.7), 0.6, 0.92)[..., None]
    c = c * (0.6 + 0.8 * n)[..., None] * (0.35 + 0.95 * d["h"])[..., None]
    c = c * (1 - 0.6 * k) + 0.6 * k * lum(c)[..., None] * np.array([1.7, 1.0, 0.35], "f4")
    d["c"] = tone(c, (0.062, 0.074, 0.017), 0.8, 1.0)
    d["r"] = rmap(d["r"], 0.75, 0.97)
    return d


@mset("ReedThatch", 1.6, 0.022, ["reed_roof_04"], "Weathered grey-gold reed or straw thatch, cut ends down the slope. V up = up the roof.")
def _(t):
    d = crop(scan("reed_roof_04"), 0.02, 0.16, 0.98, 0.99, 7, 0.14)
    n = noise(71, 4, 2.0, 1.4, 0.8)
    c = even(d["c"], 400, 0.5) * (0.65 + 0.7 * n)[..., None]
    g = step(noise(72, 6, 1.8, 1.5, 0.7), 0.6, 0.92)[..., None]     # algae in the damp streaks
    c = c * (1 - 0.35 * g) + 0.35 * g * lum(c)[..., None] * np.array([0.85, 1.08, 0.45], "f4")
    d["c"] = tone(c, (0.160, 0.127, 0.082), 0.85, 0.95)
    d["r"] = rmap(d["r"], 0.72, 0.95)
    return d


@mset("HeatherThatch", 1.0, 0.014, ["ThatchedRoof001B"], "Dark heather and ling stems with moss in them. V up = up the roof.", size_from="estimate")
def _(t):
    d = scan("ThatchedRoof001B")
    c = even(d["c"], 300, 0.5) * (0.72 + 0.56 * noise(81, 5, 2.0))[..., None]
    c *= 1 + np.array([0.22, 0, -0.18], "f4") * step(noise(82, 30, 1.6, 2, 0.2), 0.5, 0.9)[..., None]
    d["c"] = tone(c, (0.078, 0.060, 0.041), 0.9, 1.15)
    d["r"] = rmap(d["r"], 0.72, 0.95)
    return d


def silver(seed=91):
    return relief(spread(scan("rough_wood"), seed), 1.0, 0.0007)


@mset("SilverPine", 1.0, 0.006, ["rough_wood"], "One piece of pine gone silver-grey: grain, checks, knots, no board joints. Grain runs along V. Shift the UVs of every board.")
def _(t):
    d = silver()
    c = even(d["c"], 260, 0.45)
    br = step(noise(92, 5, 1.9, 1.6, 0.35), 0.6, 0.95)[..., None]
    c = c * (0.78 + 0.44 * noise(93, 8, 1.8, 3, 0.2))[..., None]
    c = c * (1 - 0.5 * br) + 0.5 * br * lum(c)[..., None] * np.array([1.22, 0.98, 0.72], "f4")
    d["c"] = tone(c, (0.225, 0.212, 0.190), 0.85, 0.82)
    d["r"] = rmap(d["r"], 0.7, 0.92)
    return d


@mset("SilverPineBoards", 1.0, 0.012, ["brown_planks_03"], "Nine silver-grey boards side by side with gaps, along V. For distant or flat walls; close up use SilverPine on modelled boards.")
def _(t):
    d = relief(scan("brown_planks_03"), t, 0.0008)
    c = d["c"] * (0.75 + 0.5 * noise(101, 5, 1.9, 1.3, 0.4))[..., None]
    d["c"] = tone(c, (0.200, 0.186, 0.166), 0.95, 0.85)
    d["r"] = rmap(d["r"], 0.7, 0.93)
    return d


def tar(d, seed, target):
    """old pine tar: black-brown, glossy where it lies thick, worn to brown wood on the high grain"""
    Y = lum(d["c"])
    n = noise(seed, 7, 1.9, 2.2, 0.35)
    thick = step(n, 0.1, 0.9)
    worn = step(d["h"] + 0.5 * (noise(seed + 1, 9, 1.6, 2.5, 0.3) - 0.5), 0.60, 1.05) * (1 - thick)
    c = np.array([0.036, 0.027, 0.021], "f4") * (0.45 + 0.8 * Y / Y.mean())[..., None] * (0.7 + 0.6 * n)[..., None]
    c = c * (1 - worn[..., None]) + worn[..., None] * np.array([0.082, 0.052, 0.032], "f4") * (0.5 + 0.7 * Y / Y.mean())[..., None]
    d["c"] = tone(c, target, 1.0, 1.0, 0.010)
    d["r"] = np.clip(0.74 - 0.30 * thick + 0.16 * worn + 0.14 * (norm(d["r"]) - 0.5) - 0.06 * step(noise(seed + 2, 60, 1.4, 2, 0.5), 0.7, 0.95), 0.33, 0.95)
    d["s"] *= (1 - 0.35 * thick)[..., None]
    return d


@mset("TarredPine", 1.0, 0.006, ["Wood060", "rough_wood"], "One piece of pine under many coats of pine tar, worn brown on the high grain. Grain along V.")
def _(t):
    d = mix(rot(scan("Wood060")), roll(mirror(silver(111)), 900, 300), step(noise(112, 5, 2.0, 2, 0.3), 0.4, 0.6))
    return tar(d, 113, (0.046, 0.034, 0.026))


@mset("TarredPineBoards", 1.0, 0.012, ["brown_planks_03"], "Nine tarred boards side by side with gaps, along V. For distant or flat walls; close up use TarredPine on modelled boards.")
def _(t):
    return tar(roll(mirror(relief(scan("brown_planks_03"), t, 0.0008)), 1500, 0), 121, (0.042, 0.032, 0.025))


@mset("LogBarkless", 1.0, 0.015, ["brown_planks_08"], "Riven or adzed log without bark: long flowing grain, soft furrows, grey over honey-brown. Grain along V.")
def _(t):
    d = relief(rot(scan("brown_planks_08")), t, 0.0008)
    c = even(d["c"], 300, 0.4)
    g = step(noise(131, 6, 1.9, 1.8, 0.35), 0.25, 0.8)[..., None]
    c = c * (1 - 0.75 * g) + 0.75 * g * lum(c)[..., None] * np.array([1.13, 1.0, 0.86], "f4") * 1.1
    d["c"] = tone(c, (0.215, 0.180, 0.137), 0.95, 1.1)
    d["r"] = rmap(d["r"], 0.66, 0.9)
    return d


@mset("Driftwood", 1.0, 0.008, ["brown_planks_08", "rough_wood"], "Sea-bleached softwood: rounded grain, salt-pale, ship-worm holes. Grain along V.")
def _(t):
    a, b = relief(rot(scan("brown_planks_08")), t, 0.0010), roll(mirror(silver(141)), 300, 1700)
    a = mix(a, roll(mirror(a), 1300, 811), step(noise(142, 6, 2.2, 1.8, 0.25), 0.35, 0.65))
    d = mix(a, b, 0.75 * step(noise(146, 5, 2.4, 1.8, 0.25), 0.45, 0.95))
    s = d["s"]
    d["s"] = 0.75 * blur(s, 1.6) + 0.45 * s
    c = even(d["c"], 90, 0.8)
    rng = np.random.default_rng(143)
    im = Image.new("L", (N, N))
    dr = ImageDraw.Draw(im)
    den = step(noise(144, 9, 1.8, 1.4, 0.5), 0.72, 1.0)
    for _i in range(1600):
        x, y = rng.uniform(0, N, 2)
        if rng.uniform() < den[int(y), int(x)]:
            r = 2.5 + rng.gamma(2.0, 1.3)
            k = rng.uniform(0.9, 1.5)
            for ox in (-N, 0, N):
                for oy in (-N, 0, N):
                    if -30 < x + ox < N + 30 and -30 < y + oy < N + 30:
                        dr.ellipse([x + ox - r, y + oy - r * k, x + ox + r, y + oy + r * k], fill=255)
    hole = nd.gaussian_filter(np.asarray(im, "f4") / 255, 1.3, mode="wrap")
    c = c * (0.84 + 0.32 * noise(145, 7, 2.2, 2, 0.4))[..., None]
    d["c"] = tone(c, (0.350, 0.326, 0.288), 0.32, 0.9) * (1 - 0.85 * hole)[..., None]
    d["s"] = d["s"] + np.clip(slope(-hole * 0.003, t), -1.5, 1.5)
    d["h"] = np.clip(d["h"] - 0.5 * hole, 0, 1)
    d["ao"] = d["ao"] * (1 - 0.7 * hole)
    d["r"] = rmap(d["r"], 0.74, 0.92)
    return d


@mset("BirchBark", 0.8, 0.006, ["sakura_bark"], "Old downy birch: grey-white papery plates over pink-brown inner bark, dark level cracks, some lichen. V = up the trunk. Relief and pattern from a real lenticelled bark (cherry), coloured from birch photos.")
def _(t):
    d = scan("sakura_bark")
    Y = lum(even(d["c"], 120, 1.0))
    f = blur(Y / blur(Y, 70), 0.8)
    rough = noise(151, 5, 2.6, 0.8, 1.0)                                  # rough old bark against smoother paper
    lo, mid, hi = np.percentile(f[::9, ::9], (3, 22, 60))
    q = np.where(f < mid, 0.4 * (f - lo) / (mid - lo), 0.4 + 0.6 * (f - mid) / (hi - mid))
    q = np.clip(q + (0.75 - rough) * 0.55, 0, 1.25)
    pal = np.array([(0.040, 0.032, 0.027), (0.115, 0.070, 0.050), (0.300, 0.205, 0.150), (0.440, 0.395, 0.340), (0.545, 0.515, 0.460)], "f4")
    z = np.clip(q / 1.25, 0, 1) * 4
    i = np.minimum(z.astype(int), 3)
    c = pal[i] * (1 - (z - i))[..., None] + pal[i + 1] * (z - i)[..., None]
    c = c * (0.84 + 0.32 * noise(152, 9, 2.4, 0.4, 1.6))[..., None] * np.clip(0.55 + 0.45 * f, 0.5, 1.3)[..., None]
    den = np.clip(1.2 - 1.4 * rough, 0, 1)
    v, h = strokes(157, 3000, (24, 110), (2, 5), 1.5708, 0.04, 0.05, den, False, 3)
    lent = blur(((v > 0) * (0.35 + 0.5 * v)).astype("f4"), 1.8)[..., None]
    c = c * (1 - lent) + lent * np.array([0.115, 0.078, 0.056], "f4")
    li = (step(noise(155, 16, 2.0) + 0.25 * (rough - 0.5), 0.86, 0.98) * np.clip(f * 0.8, 0, 1))[..., None]
    c = c * (1 - 0.7 * li) + 0.7 * li * np.array([0.225, 0.245, 0.185], "f4") * (0.4 + 0.7 * f)[..., None]
    d["c"] = tone(c, (0.300, 0.246, 0.192), 1, 1.0)
    d["s"] = d["s"] * (0.45 + 0.9 * rough)[..., None]
    d["r"] = np.clip(0.60 + 0.30 * (1 - np.clip(q, 0, 1)) + 0.1 * (rough - 0.5), 0.45, 0.95)
    d["ao"] = d["ao"] * np.clip(0.55 + 0.6 * q, 0, 1)
    return d


@mset("EndGrain", 0.45, 0.01, ["TreeEnd005"], "Sawn or axed log end: rings, radial checks, weathered grey. NOT tileable: one disc, centre at UV 0.5,0.5, radius 0.44. Scale the UVs to the log.", tileable=False)
def _(t):
    d = scan("TreeEnd005")
    c = d["c"]
    Y = np.maximum(lum(c), 1e-3)
    f = Y / blur(Y, 60)
    crack = step(-blur(f, 1.5), -0.56, -0.30)
    d["h"] = np.clip(norm(blur(f, 1.2)) * 0.5 + 0.5 - 0.5 * crack, 0, 1)
    g = (0.62 + 0.38 * noise(161, 5, 2.6))[..., None]
    c = c * (1 - 0.8 * g) + 0.8 * g * Y[..., None] * np.array([0.98, 0.95, 0.88], "f4")
    c = c * (0.78 + 0.44 * noise(162, 5, 2.6))[..., None] * (1 - 0.75 * crack)[..., None]
    yy, xx = np.mgrid[0:N, 0:N].astype("f4") / N - 0.5
    rad = np.sqrt(xx * xx + yy * yy)
    c = c * (1 - 0.35 * step(rad, 0.33, 0.46))[..., None]
    d["c"] = tone(c, (0.245, 0.205, 0.150), 0.75, 1.15)
    d["r"] = rmap(d["r"], 0.75, 0.95)
    d["ao"] = 1 - 0.7 * crack
    return d


@mset("FreshSplitWood", 0.5, 0.004, ["Wood096", "Wood060"], "Newly split pine: pale, resin-streaked, torn fibres. Grain along V.")
def _(t):
    d, e = scan("Wood096"), rot(scan("Wood060"))
    tear = noise(171, 26, 1.7, 3.0, 0.12)
    s2 = np.clip(slope((tear + 0.35 * noise(172, 120, 1.4, 4, 0.1)) * 0.0022, t), -0.9, 0.9)
    d["s"] = d["s"] + 0.55 * e["s"] + 0.8 * s2
    fib = 0.75 + 0.3 * e["h"] + 0.2 * (tear - 0.5)
    c = d["c"] * fib[..., None]
    res = step(noise(173, 8, 1.8, 2.5, 0.25), 0.72, 0.98)[..., None]
    c = c * (1 - 0.5 * res) + 0.5 * res * lum(c)[..., None] * np.array([1.35, 0.92, 0.42], "f4")
    d["c"] = tone(c, (0.500, 0.392, 0.235), 1.25, 1.25)
    d["r"] = np.clip(0.8 - 0.25 * res[..., 0] + 0.1 * (tear - 0.5), 0.4, 0.95)
    d["h"] = norm(tear * 0.6 + e["h"] * 0.4)
    d["ao"] = cavity(d["h"], 1.2)
    return d


@mset("HammeredIron", 0.3, 0.0012, ["Metal025"], "Forged bog iron: overlapping hammer flats, black scale rubbed bright on the ridges, rust in the hollows.", size_from="estimate")
def _(t):
    d = scan("Metal025")
    rng = np.random.default_rng(181)
    k = 1024
    p = rng.uniform(0, k, (520, 2))
    kp = np.vstack([p + np.array([a, b]) * k for a in (-1, 0, 1) for b in (-1, 0, 1)])
    R = np.tile(rng.uniform(0.7, 1.3, 520), 9)
    yy, xx = np.mgrid[0:k, 0:k]
    q = np.dstack([xx, yy]).reshape(-1, 2) + np.dstack([noise(182, 8, 2, n=k), noise(183, 8, 2, n=k)]).reshape(-1, 2) * 22
    dd, ii = cKDTree(kp).query(q, k=5)
    h = (6.5 * R[ii] * (dd * t / k) ** 2 + 0.00012 * (R[ii] - 1)).min(1).reshape(k, k).astype("f4")      # each blow a shallow bowl, in metres
    h = nd.gaussian_filter(h, 2.6, mode="wrap")
    edge = nd.gaussian_filter(np.maximum(-nd.laplace(h, mode="wrap"), 0), 3.5, mode="wrap")
    up = lambda a: size(np.pad(a, 4, mode="wrap"), N + 32, N + 32)[16:-16, 16:-16]
    hm, edge = up(h), norm(up(edge), 60, 99.5)
    h = norm(hm, 0.2, 99.8)
    c, Y = d["c"], np.maximum(lum(d["c"]), 1e-3)
    rust = step(c[..., 0] / np.maximum(c[..., 2], 1e-3), 1.3, 3.2)
    rust = np.clip(rust * step(noise(184, 6, 2.2) + 0.3 * (0.5 - h), 0.35, 0.85), 0, 1)
    rub = edge * (1 - rust) * step(noise(185, 6, 2.4), 0.3, 0.9)
    q = (Y / Y.mean())[..., None]
    o = q * np.array([0.062, 0.059, 0.058], "f4") * (1 - rub[..., None]) + q * np.array([0.115, 0.109, 0.104], "f4") * rub[..., None]
    o = o * (1 - rust[..., None]) + q * np.array([0.108, 0.053, 0.029], "f4") * rust[..., None]
    d["c"] = np.clip(o, 0.02, 0.8)
    d["m"] = (0.55 + 0.45 * rub) * (1 - rust)
    d["r"] = np.clip((0.52 - 0.17 * rub + 0.12 * (noise(187, 40, 1.4) - 0.5)) * (1 - rust) + 0.9 * rust, 0.3, 0.95)
    d["s"] = d["s"] * (0.35 + 0.65 * rust)[..., None] + slope(hm, t) * 1.15
    d["h"] = h
    d["ao"] = 1 - 0.2 * rust
    return d


def rope(t, seed):
    """a three-strand laid rope unrolled: U = once round, V = along; both one tile = pi x diameter"""
    y, x = np.mgrid[0:N, 0:N].astype("f4") / N
    w1, w2 = noise(seed, 5, 2.2) - 0.5, noise(seed + 1, 60, 1.6) - 0.5
    ph = 3 * (x + y) + 0.035 * w1
    f = ph - np.floor(ph)
    u = 2 * f - 1
    strand = np.sqrt(np.clip(1 - (0.985 * u) ** 2, 0, 1))
    # yarns run the other way round inside the strand, so on the outside they lie nearly along the rope
    yn = 18 * (x + 0.055 * u) + 0.18 * w1 + 0.10 * w2 + 0.15 * (noise(seed + 6, 14, 2.4, 1, 0.5) - 0.5)
    fl = np.floor(yn)
    g = np.abs(2 * (yn - fl) - 1)
    rnd = np.random.default_rng(seed).uniform(0, 1, 54)[((fl.astype(int) % 18) + 18 * (np.floor(ph).astype(int) % 3))]        # every yarn has its own shade
    loose = noise(seed + 7, 24, 2.0, 1, 0.4)                                                   # and the grooves close where the yarns are fluffy
    yarn = np.sqrt(np.clip(1 - (0.96 * g) ** 2, 0, 1))
    yarn = yarn * (1 - 0.25 * loose) + 0.25 * loose
    fib = noise(seed + 2, 420, 0.9, 2.2, 0.16)
    fib2 = noise(seed + 3, 160, 1.1, 2.0, 0.2)
    h = strand * 0.74 + 0.22 * yarn * strand + 0.035 * fib + 0.03 * fib2
    s = np.clip(slope(nd.gaussian_filter(h, 1.0, mode="wrap") * t / np.pi / 2 * 0.30, t), -2.2, 2.2)
    ao = np.clip(0.12 + 1.0 * strand, 0, 1) * (0.6 + 0.4 * yarn)
    Y = (0.45 + 0.75 * fib) * (0.8 + 0.4 * fib2) * (0.32 + 0.68 * yarn) * (0.72 + 0.56 * rnd) * (0.12 + 0.88 * step(strand, 0.0, 0.7)) * (0.75 + 0.5 * noise(seed + 4, 7, 1.8))
    d = dict(c=np.repeat(Y[..., None], 3, 2).astype("f4"), s=s, h=norm(h), r=np.full((N, N), 0.88, "f4"), m=np.zeros((N, N), "f4"), ao=ao.astype("f4"))
    v, hh = strokes(seed + 5, 2600, (90, 380), (1.0, 2.4), 0, 0.30, 0.5, None, False, 7)
    return d, v, hh


@mset("HempRope", 0.0785, 0.004, [], "Three-strand laid hemp for a TUBE of 25 mm (any rope: map U once round, V = length / (pi x diameter); strands follow 3 x (U - V); matlib.rope() builds it). Give the tube 9+ sides and a twisted outline if it is close. Made here: no scan of a laid rope was free to use.", size_from="definition")
def _(t):
    d, v, h = rope(t, 191)
    d["c"] = d["c"] * (np.array([0.30, 0.225, 0.135], "f4") * 2)
    d = lay(d, v, h, [(0.16, 0.115, 0.065), (0.40, 0.31, 0.20)], t, 0.00012, 0.85)
    d["c"] = tone(d["c"], (0.262, 0.192, 0.112), 1.1, 1)
    return d


@mset("TarredRope", 0.0785, 0.004, [], "The same rope soaked in pine tar. UVs as HempRope.", size_from="definition")
def _(t):
    d, v, h = rope(t, 201)
    d["c"] = d["c"] * (np.array([0.05, 0.034, 0.022], "f4") * 2)
    d = lay(d, v, h, [(0.02, 0.014, 0.01), (0.12, 0.08, 0.048)], t, 0.0001, 0.7)
    d["c"] = tone(d["c"], (0.048, 0.034, 0.023), 1, 0.9)
    d["r"] = np.clip(0.82 - 0.35 * step(noise(207, 6, 2.4), 0.3, 1.0) * (0.4 + 0.6 * d["h"]) + 0.12 * (noise(208, 300, 1.0) - 0.5), 0.35, 0.95)
    return d


@mset("RawHide", 0.5, 0.002, ["leather_white", "fabric_leather_02"], "Scraped raw hide, dried stiff: horn-yellow, cloudy, veined, a little shiny.")
def _(t):
    a, b = scan("leather_white"), crop(scan("fabric_leather_02"), 0.42, 0.03, 0.97, 0.58, 9)
    n, n2 = noise(211, 4, 2.8), noise(212, 14, 2.4)
    vein = step(-b["h"], -0.42, -0.1)
    c = np.array([0.50, 0.375, 0.215], "f4") * (0.80 + 0.32 * n)[..., None] * (0.90 + 0.2 * n2)[..., None]
    cl = step(noise(213, 4, 2.8), 0.45, 1.0)[..., None]
    c = c * (1 - 0.35 * cl) + 0.35 * cl * np.array([0.56, 0.47, 0.325], "f4")
    Ya, Yb = lum(a["c"]), lum(even(b["c"], 120, 0.9))
    c = c * (Ya / Ya.mean())[..., None] ** 1.5 * (0.55 + 0.45 * Yb / Yb.mean())[..., None] * (1 - 0.35 * vein)[..., None]
    br = step(noise(214, 6, 2.6), 0.6, 1.05)[..., None]
    c = c * (1 - 0.32 * br) + 0.32 * br * np.array([0.25, 0.15, 0.075], "f4")
    a["c"] = tone(c, (0.400, 0.305, 0.180), 1, 1)
    a["s"] = a["s"] * 0.8 + b["s"] * 0.9 + slope(blur(noise(215, 7, 2.6), 6) * 0.004, t)
    a["r"] = np.clip(0.5 + 0.18 * (n2 - 0.5) + 0.2 * cl[..., 0], 0.35, 0.8)
    a["h"] = norm(a["h"] * 0.3 + b["h"] * 0.7)
    a["ao"] = np.minimum(a["ao"], b["ao"])
    return a


@mset("Sealskin", 0.5, 0.002, ["leather_white"], "Short stiff seal fur, silver-grey over buff, small dark spots that crowd and run together. The hair lies along V, tips down (-V). Hair and spots drawn here; add a short fur shell or cards at outlines if it is close.", size_from="definition")
def _(t):
    v1, h1 = strokes(223, 60000, (50, 110), (1.4, 3.0), 0, 0.15, 0.22, None, False, 3)
    v2, h2 = strokes(224, 34000, (60, 125), (1.2, 2.2), 0, 0.2, 0.3, None, False, 3)
    v = np.where(v2 > 0, v2, v1 * 0.85)
    h = np.where(v2 > 0, h2 + 0.3, h1)
    big, crowd = noise(221, 34, 3.4, 0.9, 0.75), noise(222, 5, 2.6)
    sp = step(big + 0.42 * (crowd - 0.5) + 0.10 * (noise(227, 60, 2.4) - 0.5), 0.66, 0.86)
    yy, xx = np.mgrid[0:N, 0:N]
    k = sp[(yy + ((v - 0.5) * 70).astype(int)) % N, (xx + ((h1 - 0.5) * 24).astype(int)) % N]        # each hair takes its colour from its root
    k = blur(k, 0.7)
    lo = np.array([0.225, 0.205, 0.172], "f4") * (1 - 0.42 * crowd)[..., None]
    lo = lo * (1 + np.array([0.10, 0.0, -0.13], "f4") * step(noise(228, 4, 2.8), 0.4, 1)[..., None])
    kk = (0.92 * k)[..., None]
    c = (lo * (1 - kk) + np.array([0.034, 0.030, 0.027], "f4") * kk) * (0.52 + 0.72 * v)[..., None]
    b = scan("leather_white")
    return dict(c=tone(c, (0.128, 0.115, 0.096), 1, 1), s=np.clip(slope(nd.gaussian_filter(h, 0.9, mode="wrap") * 0.00030, t), -0.9, 0.9) + slope(blur(noise(226, 6, 2.8), 14) * 0.004, t) + 0.1 * b["s"],
                h=norm(h), r=np.clip(0.56 + 0.22 * (0.6 - v), 0.42, 0.85).astype("f4"), m=np.zeros((N, N), "f4"), ao=np.clip(0.65 + 0.5 * v, 0, 1).astype("f4"))


@mset("TarredLeather", 0.45, 0.002, ["brown_leather", "fabric_leather_02"], "Hide dressed with tar and fish oil: black-brown, creased, greasy shine, rubbed brown on folds.")
def _(t):
    a, b = scan("brown_leather"), crop(scan("fabric_leather_02"), 0.42, 0.40, 0.98, 0.96, 13)
    Ya, Yb = lum(even(a["c"], 200, 0.8)), lum(even(b["c"], 90, 1.0))
    cr = step(Yb / Yb.mean(), 1.12, 1.9)
    n = noise(231, 5, 2.0)
    c = np.array([0.036, 0.026, 0.019], "f4") * (0.55 + 0.5 * Ya / Ya.mean())[..., None] * (0.65 + 0.7 * n)[..., None]
    w = np.clip(cr * step(n, 0.35, 0.8) + 0.4 * step(noise(232, 8, 1.8), 0.8, 1.0), 0, 1)[..., None]
    c = c * (1 - 0.7 * w) + 0.7 * w * np.array([0.135, 0.075, 0.04], "f4")
    a["c"] = tone(c, (0.042, 0.030, 0.022), 1, 1)
    a["s"] = a["s"] * 0.7 + b["s"] * 0.75 + slope(blur(noise(233, 7, 2.8), 10) * 0.003, t)
    a["r"] = np.clip(0.5 + 0.22 * (n - 0.5) + 0.25 * w[..., 0] + 0.12 * (norm(b["r"]) - 0.5), 0.32, 0.85)
    a["h"] = norm(a["h"] * 0.35 + b["h"] * 0.65)
    a["ao"] = np.minimum(a["ao"], b["ao"])
    return a


@mset("Wadmal", 0.45, 0.0012, ["Fabric077"], "Vadmal: thick 2/2 wool twill, fulled and hairy, undyed grey-brown. Tint it with vertex colour for dyes. Twill lines run diagonally.", size_from="estimate")
def _(t):
    d = scan("Fabric077")
    Y = lum(d["c"])
    f = norm(blur(Y, 1.4), 1, 99)
    warp = noise(241, 260, 1.0, 1, 0.05)
    c = (0.55 + 0.55 * f)[..., None] * np.array([0.175, 0.142, 0.108], "f4") * (0.8 + 0.4 * warp)[..., None] * (0.9 + 0.2 * noise(242, 5, 2.8))[..., None]
    d["c"] = c.astype("f4")
    d["s"] = blur(d["s"], 1.2) * 0.8 + slope(blur(noise(243, 7, 2.6), 10) * 0.004, t)
    for sd, n, cols in ((244, 16000, [(0.07, 0.055, 0.04), (0.17, 0.14, 0.11), (0.30, 0.26, 0.21)]),):
        v, h = strokes(sd, n, (30, 130), (1, 1.7), 0, 9, 2.4, None, False, 6)
        e = lay(d, v, h, cols, t, 0.00006, 0.95)
        d = mix(d, e, np.full((N, N), 0.55, "f4"))
    d["c"] = tone(d["c"], (0.150, 0.123, 0.096), 1, 1)
    d["r"] = np.full((N, N), 0.94, "f4")
    return d


@mset("MudStraw", 1.3, 0.025, ["brown_mud_dry", "burned_ground_01"], "Trodden wet yard mud with straw, chaff and small stones.")
def _(t):
    d, e = scan("brown_mud_dry"), scan("burned_ground_01")
    tread = noise(257, 9, 3.0)                                             # trodden hollows, puddled and smeared smooth
    d["h"] = norm(0.55 * d["h"] + 0.75 * tread)
    wet = step(-d["h"], -0.42, -0.2)
    slick = step(-d["h"] + 0.25 * (noise(251, 6, 2.4) - 0.5), -0.62, -0.3)
    d["s"] = d["s"] * (1 - 0.65 * slick)[..., None] + slope(blur(tread, 12) * 0.022, t)
    d["c"] = d["c"] * (1 - 0.5 * slick[..., None]) + 0.5 * slick[..., None] * blur(d["c"], 8)
    d["c"] = tone(d["c"] * (0.8 + 0.4 * noise(252, 5, 2))[..., None], (0.060, 0.046, 0.033), 1.0, 1.05) * (1 - 0.38 * wet)[..., None]
    d["r"] = rmap(d["r"], 0.7, 0.92) * (1 - wet) + 0.26 * wet
    d["s"] *= (1 - 0.6 * wet)[..., None]
    needle = step(lum(e["c"]), 0.12, 0.24) * step(e["c"][..., 0] / np.maximum(e["c"][..., 2], 1e-3), 1.7, 2.6) * step(noise(253, 5, 2), 0.35, 0.6)
    e["c"] = tone(e["c"], (0.10, 0.075, 0.045), 0.9, 0.9)
    d = mix(d, e, needle, ("c", "s", "r"))
    den = np.clip(noise(254, 5, 2.0) * 1.3 - 0.2, 0, 1)
    v, h = strokes(255, 1500, (90, 520), (4, 9), 0, 9, 0.10, den, True, 3)
    h = blur(h, 2.2)
    d = lay(d, v, h, [(0.09, 0.062, 0.035), (0.21, 0.155, 0.085), (0.32, 0.25, 0.145)], t, 0.0022, 0.62)
    mud = step(noise(256, 40, 1.5), 0.55, 0.8) * (v > 0)     # trodden in: mud over parts of every straw
    d["c"] = d["c"] * (1 - 0.75 * mud[..., None]) + 0.75 * mud[..., None] * np.array([0.05, 0.039, 0.028], "f4")
    d["c"] = tone(d["c"], (0.068, 0.052, 0.036), 1, 1)
    return d


@mset("Peat", 1.4, 0.022, ["Ground048", "excavated_soil_wall"], "Cut peat: black-brown, damp, with spade cuts along V and half-rotted fibres.")
def _(t):
    a, b = crop(scan("excavated_soil_wall"), 0.04, 0.1, 0.74, 0.8, 21), scan("Ground048")
    a["s"] *= 0.7
    d, _w = hmix(b, a, 0.35 + 0.6 * noise(261, 5, 2.4), 0.5, 0.5)
    Y = lum(even(d["c"], 200, 0.7))
    n = noise(262, 5, 2)
    c = (Y / Y.mean())[..., None] * np.array([0.036, 0.025, 0.018], "f4") * (0.7 + 0.6 * n)[..., None]
    d["c"] = c.astype("f4")
    v, h = strokes(263, 2600, (60, 300), (1, 2.6), 1.4, 0.6, 1.2, np.clip(noise(264, 7) * 1.2 - 0.2, 0, 1), False, 7)
    d = lay(d, v, h, [(0.03, 0.02, 0.013), (0.10, 0.06, 0.034)], t, 0.0008, 0.8)
    d["c"] = tone(d["c"], (0.038, 0.027, 0.019), 1, 1)
    d["r"] = np.clip(rmap(d["r"], 0.6, 0.92) - 0.22 * step(n, 0.6, 0.95), 0.35, 1)
    return d


@mset("SootOverlay", 1.0, 0.001, ["brown_mud_dry"], "A LAYER, not a surface: lay it over other sets with its Mask map (soot density). For smoke holes, lintels, hearth walls, roof ridges. In matlib.bake use mask='map'.", overlay=True)
def _(t):
    d = scan("brown_mud_dry")
    Y = lum(even(d["c"], 200, 0.8))
    n = noise(271, 5, 2.0)
    d["c"] = tone((Y / Y.mean())[..., None] ** 0.6 * np.array([0.030, 0.027, 0.025], "f4") * (0.75 + 0.5 * n)[..., None], (0.030, 0.027, 0.025), 1, 1)
    d["r"] = np.clip(0.93 - 0.35 * step(noise(272, 8, 1.7), 0.72, 0.95), 0.5, 1)
    d["s"] *= 0.3
    d["mask"] = np.clip(0.15 + 0.95 * step(0.6 * n + 0.25 * noise(273, 40, 1.5) + 0.25 * norm(Y), 0.2, 0.8), 0, 1)
    return d


@mset("ShingleShell", 1.0, 0.014, ["Rocks022", "Shells001"], "Sea-rounded basalt and gneiss shingle with crushed cockle, limpet and mussel shell in the gaps.")
def _(t):
    d, e = spread(scan("Rocks022"), 281, 1.0, 9), crop(scan("Shells001"), 0.1, 0.1, 0.68, 0.68, 15)
    c = d["c"]
    Y = np.maximum(lum(c), 1e-3)
    dk = noise(282, 34, 2.6)
    c = Y[..., None] * (1 + (c / Y[..., None] - 1) * 0.45)
    c = c * (0.34 + 0.66 * step(dk, 0.45, 1.0))[..., None]
    d["c"] = tone(c, (0.108, 0.104, 0.097), 1, 0.85)
    e["c"] = tone(e["c"], (0.27, 0.245, 0.212), 0.9, 0.95)
    gap = step(noise(283, 6, 1.9) + 0.75 * (0.5 - blur(d["h"], 3)), 0.74, 0.92)
    d = mix(d, e, gap)
    wet = step(noise(284, 4, 2.2), 0.55, 0.85)
    d["c"] = tone(d["c"] * (1 - 0.35 * wet)[..., None], (0.125, 0.119, 0.109), 1, 1)
    d["r"] = np.clip(rmap(d["r"], 0.6, 0.88) - 0.3 * wet, 0.25, 0.95)
    return d


@mset("WhaleBone", 0.9, 0.006, ["rock_boulder_dry"], "Whale rib or jaw left in the weather: grey-cream, streaked and pored along the bone, cracks, green algae. Bone runs along V.")
def _(t):
    d = crop(scan("rock_boulder_dry"), 0.05, 0.05, 0.6, 0.6, 17)
    st, st2 = noise(291, 150, 1.1, 1.6, 0.06), noise(292, 24, 1.6, 2, 0.08)
    rng = np.random.default_rng(293)
    v, _h = strokes(294, 26000, (3, 34), (1.4, 5), 0, 0.12, 0.2, np.clip(noise(295, 6, 1.9) * 1.7 - 0.55, 0, 1), False, 2)
    pore = nd.gaussian_filter((v > 0) * v ** 1.6, 1.2, mode="wrap").astype("f4")
    v, _h = strokes(296, 60, (500, 2200), (2, 4), 0, 0.05, 0.12, None, False, 14)
    pore = np.maximum(pore, nd.gaussian_filter((v > 0).astype("f4"), 1.0, mode="wrap"))
    Y = lum(even(d["c"], 400, 0.6))
    c = (Y / Y.mean())[..., None] ** 0.8 * np.array([0.50, 0.46, 0.375], "f4") * (0.78 + 0.28 * st + 0.2 * st2)[..., None]
    al = step(noise(297, 6, 1.8, 1.3, 0.5), 0.62, 0.95)[..., None]
    c = c * (1 - 0.5 * al) + 0.5 * al * np.array([0.20, 0.215, 0.115], "f4") * (0.6 + 0.6 * st)[..., None]
    c = c * (1 - 0.72 * pore)[..., None]
    d["c"] = tone(c, (0.405, 0.362, 0.278), 1, 1)
    h = 0.35 * d["h"] + 0.35 * st2 + 0.2 * st - 0.6 * pore
    d["s"] = d["s"] * 0.55 + np.clip(slope((0.25 * st + 0.8 * st2 - 0.9 * pore) * 0.0011, t), -1, 1)
    d["h"] = norm(h)
    d["ao"] = 1 - 0.6 * pore
    d["r"] = np.clip(0.68 + 0.2 * (st - 0.5) + 0.15 * al[..., 0], 0.5, 0.95)
    return d


@mset("AshCharcoal", 1.0, 0.014, ["burned_ground_01", "rough_wood"], "Hearth floor: pale wood ash, trodden grey, with broken charcoal and crumbs. The charcoal pieces are cut here from a wood scan.")
def _(t):
    d, w1 = scan("burned_ground_01"), scan("rough_wood")
    c = d["c"]
    Y = np.maximum(lum(c), 1e-3)
    Y = Y * (1 - 0.6 * step(c[..., 0] / np.maximum(c[..., 2], 1e-3), 1.5, 2.3))
    Y = even(np.repeat(np.minimum(Y, 1.2 * blur(Y, 14))[..., None], 3, 2), 60, 0.8)[..., 0]          # the burnt needles sink into the ash
    n = 0.65 * noise(301, 5, 2.8) + 0.35 * noise(304, 30, 2.2)
    ash = step(n + 0.3 * (0.5 - d["h"]), 0.15, 0.85)
    c = np.clip(Y / Y.mean(), 0.2, 2.2)[..., None] ** 0.6 * (np.array([0.105, 0.096, 0.086], "f4") * (1 - ash[..., None]) + np.array([0.31, 0.295, 0.268], "f4") * ash[..., None])
    d["c"] = c.astype("f4")
    d["s"] *= (0.55 - 0.3 * ash)[..., None]
    w1 = apply(w1, lambda v: np.tile(size(v, N // 2, N // 2), (2, 2) if v.ndim == 2 else (2, 2, 1)))
    w2 = rot(w1)
    for q in (w1, w2):
        q["h"] = norm(q["h"] + 0.4 * norm(lum(q["c"])))
    lump = np.zeros((N, N), "f4")
    e = {q: v.copy() for q, v in w1.items()}
    clus = noise(302, 6, 2.6)
    k = N // 2
    yy, xx = np.mgrid[0:k, 0:k]
    Q = np.dstack([xx, yy]).reshape(-1, 2) + np.dstack([noise(305, 60, 1.8, n=k), noise(306, 60, 1.8, n=k)]).reshape(-1, 2) * 9
    up = lambda v: size(np.pad(v.astype("f4"), 4, mode="wrap"), N + 16, N + 16)[8:-8, 8:-8]
    for cnt, share, high, sd in ((9000, 0.62, 0.45, 307), (1500, 0.50, 1.0, 308)):          # crumbs of 1 cm, then pieces of 2-3 cm on top
        rng = np.random.default_rng(sd)
        p = rng.uniform(0, k, (cnt, 2))
        kp = np.vstack([p + np.array([a, b]) * k for a in (-1, 0, 1) for b in (-1, 0, 1)])
        dd, ii = cKDTree(kp).query(Q, k=2)
        cell = np.sqrt(k * k / cnt)
        i0 = (ii[:, 0] % cnt).reshape(k, k)
        gap = ((dd[:, 1] - dd[:, 0]) / cell).reshape(k, k).astype("f4")
        on = clus[(p[:, 1].astype(int) * 2) % N, (p[:, 0].astype(int) * 2) % N] > share + 0.35 * rng.uniform(-0.5, 1, cnt)
        tilt = rng.normal(0, 0.35, (cnt, 2))
        face = ((Q - kp[ii[:, 0]]) / cell * tilt[ii[:, 0] % cnt]).sum(1).reshape(k, k).astype("f4")
        z = up(step(gap, 0.10, 0.34) * on[i0] * (0.75 + 0.5 * face) * high)
        turn = up((rng.uniform(0, 1, cnt) > 0.5)[i0]) > 0.5
        take = z > lump
        for q in e:
            three = e[q].ndim == 3
            e[q] = np.where(take[..., None] if three else take, np.where(turn[..., None] if three else turn, w2[q], w1[q]), e[q])
        lump = np.maximum(lump, z)
    m = step(lump, 0.06, 0.22)
    e["c"] = tone(np.repeat((0.45 + 0.8 * e["h"])[..., None], 3, 2), (0.030, 0.029, 0.029), 1, 1.2)
    e["r"] = np.clip(0.62 - 0.25 * step(e["h"], 0.45, 0.9), 0.35, 0.9)
    e["s"] = e["s"] * 1.5 + np.clip(slope(nd.gaussian_filter(lump, 2, mode="wrap") * 0.011, t), -1.6, 1.6)
    e["h"] = np.clip(0.35 + 0.65 * lump, 0, 1)
    sh = nd.gaussian_filter(m, 9, mode="wrap") * (1 - m)
    d["c"] = d["c"] * (1 - 0.55 * sh)[..., None]
    d["h"] = 0.35 * d["h"]
    dust = (m * 0.30 * noise(303, 500, 0.8) * step(lump, 0.4, 1.0))[..., None]
    d = mix(d, e, m)
    d["ao"] = d["ao"] * (1 - 0.5 * sh)
    d["c"] = d["c"] * (1 - dust) + dust * np.array([0.25, 0.24, 0.225], "f4")
    d["c"] = tone(d["c"], (0.160, 0.148, 0.130), 1, 1, 0.015)
    d["r"] = np.maximum(d["r"] * m, np.where(m > 0.5, 0.0, 0.95)).astype("f4")
    return d


# ---------------------------------------------------------------- output
def save(name, d, s):
    p = os.path.join(OUT, name)
    os.makedirs(p, exist_ok=True)
    z = 1 / np.sqrt(1 + (d["s"] ** 2).sum(2))
    maps = {
        "BaseColor": (srgb(d["c"]) * 255, 92),
        "Normal": ((np.dstack([d["s"][..., 0] * z, d["s"][..., 1] * z, z]) * 0.5 + 0.5) * 255, 92),
        "ORM": (np.dstack([d["ao"], d["r"], d["m"]]) * 255, 91)}
    if "mask" in d:
        maps["Mask"] = (d["mask"] * 255, 92)
    files = {}
    for k, (a, q) in maps.items():
        im = Image.fromarray(np.clip(a + 0.5, 0, 255).astype("u1"))
        for res in (4096, 2048, 1024):
            f = f"T_{name}_{k}" + ("" if res == 4096 else f"_{res // 1024}K") + ".jpg"
            (im if res == N else im.resize((res, res), Image.LANCZOS)).save(os.path.join(p, f), quality=q, subsampling=0)
            if res == 4096:
                files[k] = f
    h = (np.clip(d["h"], 0, 1) * 65535).astype("u2")
    files["Height"] = f"T_{name}_Height.png"
    Image.fromarray(h).save(os.path.join(p, files["Height"]), compress_level=6)
    c = d["c"]
    m = c.mean((0, 1))
    seam = float(max(np.abs(c[0] - c[-1]).mean() / np.abs(c[N // 2] - c[N // 2 + 1]).mean(), np.abs(c[:, 0] - c[:, -1]).mean() / np.abs(c[:, N // 2] - c[:, N // 2 + 1]).mean()))
    src = [dict(id=i, page=("https://polyhaven.com/a/" if i in PH else "https://ambientcg.com/view?id=") + i, licence="CC0") for i in s["src"]] or [dict(id="made by build.py", licence="own work")]
    return {
        "name": name, "unreal_name": "MI_PR_" + name, "files": files, "smaller": "same names with _2K and _1K before .jpg (not Height)",
        "tile_m": s["tile"], "tile_size_from": s.get("size_from", "scan"), "px_per_cm_at_4K": round(N / s["tile"] / 100, 1), "tileable": s.get("tileable", True), "overlay": s.get("overlay", False),
        "height_m": s["amp"], "normal": "OpenGL (+Y)", "orm": "R occlusion, G roughness, B metal",
        "mean_linear_albedo": round(float(m @ LUM), 4), "mean_linear_rgb": [round(float(v), 4) for v in m],
        "albedo_p05_p95": [round(float(v), 4) for v in np.percentile(lum(c)[::9, ::9], (5, 95))],
        "roughness_mean": round(float(d["r"].mean()), 3), "metal_mean": round(float(d["m"].mean()), 3), "seam_ratio": round(seam, 2),
        "note": s["note"], "sources": src}


def main():
    a = sys.argv[1:]
    if a == ["--fetch"]:
        for k, ids in (("tex", PH), ("acg", AC)):
            subprocess.run([sys.executable, os.path.join(ROOT, "Tools", "Photoreal", "fetch.py"), k] + ids, check=True)
        return
    os.makedirs(OUT, exist_ok=True)
    mf = os.path.join(OUT, "MANIFEST.json")
    for n in a or list(SETS):
        s = SETS[n]
        d = s["fn"](s["tile"])
        e = save(n, d, s)
        try:
            M = json.load(open(mf))
        except (OSError, ValueError):
            M = {"about": "Shared material sets for buildings, boats and props. See README.md; use Tools/Photoreal/materials/matlib.py.", "sets": {}}
        M["sets"][n] = e
        M["sets"] = {k: M["sets"][k] for k in SETS if k in M["sets"]}
        json.dump(M, open(mf + ".tmp", "w"), indent=1)
        os.replace(mf + ".tmp", mf)
        print(n, "albedo", e["mean_linear_albedo"], e["mean_linear_rgb"], "p5-95", e["albedo_p05_p95"], "rough", e["roughness_mean"], "seam", e["seam_ratio"], flush=True)


if __name__ == "__main__":
    main()

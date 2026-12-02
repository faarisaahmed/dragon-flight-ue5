#!/usr/bin/env python3
"""map_ink.py - Mór's Chart: the archipelago inked by hand on calfskin (IMPL_M3 §6.6, SYS_UI §8.1-8.4).

Writes (Content/UI unless noted):
    Map_Ink_4096.jpg      the inked chart (q88, <= 4 MB): vellum, verdigris sea wash with wavy woad hatching,
                          five ochre elevation bands under a NW hillshade, contours, pooled coast ink, peaks,
                          stippled glaciers, rivers, Mór's compass rose, runic captions under each isle's label
    Map_Charcoal_2048.jpg the same coast and hillshade as her charcoal sketch (before chart_inked; <= 1.5 MB)
    Map_Blank_1024.png    the bare hide with faint cloud whorls (under the charcoal, and the fog's RGB; <= 2 MB)
    Hatch.png             96x32: three 32 px tiles (single 45° hatch, cross-hatch, dense + stipple), white on clear
    ChartIcons.png/.json  1024x512 ink glyphs in 64 px cells (Icons.json's schema) + the baked sheet's metadata
    Data/World/MapPreview/ink_sheet.png   a contact sheet with a 1:1 crop of Varðvík (not tracked); look at it

    python3 Tools/WorldBake/map_ink.py [--res 4096] [--labels runic|both|none] [--only ink,charcoal,blank,hatch,icons]

The look is Mór's own working chart, not a copy of any printed or film map: a cream calfskin (fibre, hair-
follicle stipple, uneven tanning, a darker deckled edge) inked in iron-gall brown-black, with woad for water
lines and ice. Ornament is only the rose; there are no beasts, ships, cartouches or mottoes on it. Every icon
(cairns, settlements, stones, camps) is drawn live by the chart, so discovery and the charcoal hand can hide
them; only cartography is baked. The Latin island names are drawn live too (crisp, localisable, "Unknown
isle" until discovered); the sheet carries Mór's small runic captions, a Younger Futhark long-branch
transliteration of each Places.csv display name, set below the live label's anchor (the isle's centre).

Geometry is the world's own: the 8129 r16 heightmap is read through np.memmap (only the rows needed for each
block of output rows; nothing is ever written back) and sampled bilinearly at the sheet's pixel centres, as
map.py does: UV (0,0) is the north-west corner = web (-S/2, -S/2); +U east (web x), +V south (web z).

Determinism: every noise field is seeded, and the hand wobble on every line is a function of position (the
web chart's trick), so neighbouring segments of a contour share their wobbled endpoints and stay joined, and
a re-run makes the same sheet.

Runs here (dev Mac, Python 3 + numpy/PIL/scipy). --res other than 4096 writes test sheets to
Data/World/MapPreview instead of Content/UI; --labels both (Latin captions baked too, for a still/press
export only) also goes there, so the game's sheet never carries baked Latin names.
"""
import argparse
import csv
import json
import math
import os
import sys
import time
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WDIR = os.path.join(ROOT, "Data", "World")
UI = os.path.join(ROOT, "Content", "UI")
FONTS = os.path.join(UI, "Fonts")
PREVIEW = os.path.join(WDIR, "MapPreview")
FONT_RUNIC = os.path.join(FONTS, "NotoSansRunic-Regular.ttf")
FONT_LATIN = os.path.join(FONTS, "EBGaramond-Italic.ttf")

SS = 3                      # supersampling of the line layers (box-reduced: exact coverage anti-aliasing)
ICON_SS = 4                 # the chart icons are drawn at 4x and box-reduced (ui_art_m1c's rule)


def rgb(*c):
    return np.array(c, np.float32) / 255.0


# --- Mór's palette (SYS_UI §1.3 Codex tokens, warmed toward real materials) -----------------------
VELLUM = rgb(233, 221, 195)          # Vellum #E8DCC2, a touch warmer: a calfskin, not a paper
VELLUM_EDGE = rgb(176, 142, 98)      # the darker, handled hide at the deckled edge
INK = rgb(40, 32, 24)                # Ink #2A2219: iron-gall, fresh and black-brown
INK_THIN = rgb(98, 68, 42)           # iron-gall where the nib ran thin (it browns as it ages)
WOAD = rgb(47, 78, 115)              # WoadInk #2F4E73: sea hatching, rivers, glacier stipple
VERDIGRIS = rgb(79, 138, 122)        # Verdigris #4F8A7A: the sea and lake wash
OCHRE = rgb(199, 154, 74)            # OchreWash #C79A4A: the land wash
CHARCOAL = rgb(34, 32, 31)

# Five elevation bands (lower bound in metres, wash strength) and the contour levels (SYS_UI §8.1).
# (M3 round 2: at z1 the land read as white plaster relief) a real ochre wash from the shore up, under a
# hillshade at ~0.35 of its old weight; contours in sepia, heavy enough to survive the z1 downsample
BANDS = ((0.0, 0.30), (140.0, 0.40), (360.0, 0.50), (600.0, 0.60), (820.0, 0.70))
CONTOURS = ((260.0, 3.0, 0.62), (560.0, 2.8, 0.58), (820.0, 2.6, 0.55))   # level m, width px at 4096 (~1.2-1.6 px on screen at z2), alpha
SEPIA = rgb(59, 42, 26)              # #3B2A1A: the contours' brown ink
HILLSHADE_W = 0.35
COAST_W = 2.2                         # coast line width at 4096 (px)
LIGHT = np.array([-0.62, -0.66, 0.86], np.float32) / np.linalg.norm([-0.62, -0.66, 0.86])  # from the NW
RELIEF = 2.6                          # hillshade exaggeration
HATCH_PITCH = 21.0                    # sea rules every 21 px (at 4096), three sines each (the web chart's)
MARGIN = 40.0                         # deckled margin (px at 4096)

# --- Younger Futhark, long-branch (Danish) runes: Mór writes what she hears ---------------------------
# Inscriptional conventions: no doubled letters; a nasal before its stop is left out (Lundr = ᛚᚢᛏᛦ);
# the diphthongs ey/au are ᛅᚢ and ei is ᛅᛁ; final -r after a consonant (the nominative ending) is ᛦ;
# voiced and voiceless pairs share a rune (b/p ᛒ, d/t ᛏ, g/k ᚴ); words are parted by ᛫.
RUNE = {
    "a": "ᛅ", "á": "ᛅ", "à": "ᛅ", "ä": "ᛅ", "æ": "ᛅ",
    "b": "ᛒ", "p": "ᛒ",
    "c": "ᚴ", "g": "ᚴ", "k": "ᚴ", "q": "ᚴ",
    "d": "ᛏ", "t": "ᛏ",
    "ð": "ᚦ", "þ": "ᚦ",
    "e": "ᛁ", "é": "ᛁ", "i": "ᛁ", "í": "ᛁ", "j": "ᛁ",
    "f": "ᚠ", "v": "ᚠ",
    "h": "ᚼ",
    "l": "ᛚ", "m": "ᛘ", "n": "ᚾ",
    "o": "ᚬ", "ó": "ᚬ", "ǫ": "ᚬ", "ö": "ᚬ", "ø": "ᚬ", "œ": "ᚬ",
    "r": "ᚱ",
    "s": "ᛋ", "z": "ᛋ",
    "u": "ᚢ", "ú": "ᚢ", "w": "ᚢ", "y": "ᚢ", "ý": "ᚢ",
    "x": "ᚴᛋ",
}
DIGRAPHS = (("ey", "ᛅᚢ"), ("au", "ᛅᚢ"), ("ei", "ᛅᛁ"), ("ng", "ᚴ"), ("nk", "ᚴ"), ("nd", "ᛏ"), ("nt", "ᛏ"),
            ("mb", "ᛒ"), ("ch", "ᚼ"), ("th", "ᚦ"))
VOWELS = set("aáàäæeéiíjoóǫöøœuúyýw")
WORD_SEP = "᛫"


def runic(name):
    """A display name in Younger Futhark long-branch runes (the table above)."""
    words = []
    for word in name.lower().replace("-", " ").split():
        out, i, prev = [], 0, ""
        while i < len(word):
            ch = word[i]
            if ch == prev and ch not in VOWELS:          # gemination is not written
                i += 1
                continue
            pair = word[i:i + 2]
            hit = next((r for d, r in DIGRAPHS if pair == d), None)
            if hit is not None:
                out.append(hit)
                prev = pair[1]
                i += 2
                continue
            if ch == "r" and i == len(word) - 1 and prev and prev not in VOWELS:
                out.append("ᛦ")                          # the nominative -R
            elif ch in RUNE:
                out.append(RUNE[ch])
            prev = ch
            i += 1
        s = "".join(out)
        # the same rune twice in a row is written once (Varða + ey would be ᛅᛅᚢ)
        dedup = "".join(c for k, c in enumerate(s) if k == 0 or c != s[k - 1])
        if dedup:
            words.append(dedup)
    return WORD_SEP.join(words)


# ================================================================================================
# Small helpers
# ================================================================================================

def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def fbm(R, wl, seed, octaves=4, gain=0.55):
    """Fractal value noise (zero mean, unit std) with its largest wavelength wl pixels. Grids are blown up
    with PIL's bicubic resize, which is far faster than ndimage.zoom at 4096."""
    rng = np.random.default_rng(seed)
    out = np.zeros((R, R), np.float32)
    amp = 1.0
    for o in range(octaves):
        w = max(2.0, wl / (2 ** o))
        k = max(3, int(math.ceil(R / w)) + 1)
        g = rng.standard_normal((k, k)).astype(np.float32)
        out += amp * np.asarray(Image.fromarray(g, "F").resize((R, R), Image.BICUBIC), np.float32)
        amp *= gain
    out -= out.mean()
    out /= out.std() + 1e-6
    return out


def block_mean(a, f):
    """Box-reduce a 2-D or 3-D array by an integer factor f."""
    if f == 1:
        return a
    R = a.shape[0] // f
    if a.ndim == 2:
        return a[:R * f, :R * f].reshape(R, f, R, f).mean(axis=(1, 3), dtype=np.float32)
    return a[:R * f, :R * f].reshape(R, f, R, f, a.shape[2]).mean(axis=(1, 3), dtype=np.float32)


def hand(x, y, amp, seed=0):
    """Hand wobble hashed by position (vectorised): a smooth tremor from three unrelated sines per axis plus a
    small per-point hash, so any two segments that share an endpoint move it identically and stay joined."""
    s = seed * 1.618
    dx = (np.sin(x * 0.051 + y * 0.017 + 1.3 + s) * 0.55 + np.sin(x * 0.013 - y * 0.029 + 4.1 + s) * 0.35
          + np.sin(x * 0.11 + y * 0.083 + s) * 0.18)
    dy = (np.sin(y * 0.047 - x * 0.021 + 2.7 + s) * 0.55 + np.sin(y * 0.011 + x * 0.031 + 0.4 + s) * 0.35
          + np.sin(y * 0.097 - x * 0.071 + s) * 0.18)
    h = np.sin(x * 127.1 + y * 311.7 + s) * 43758.5453
    h = (h - np.floor(h)) * 2.0 - 1.0
    return dx * amp + h * amp * 0.18, dy * amp - h * amp * 0.12


def pressure(x, y, seed=0):
    """Nib pressure 0..1, smooth along a stroke (a function of position like the wobble)."""
    return 0.5 + 0.5 * (np.sin(x * 0.021 + y * 0.034 + seed) * 0.6 + np.sin(x * 0.0071 - y * 0.0093 + 2 * seed) * 0.4)


def multiply(img, a, colour):
    """Translucent pigment over the sheet: subtractive, so washes and inks darken and never glow."""
    col = colour if colour.ndim == 3 else colour[None, None, :]
    img *= 1.0 - a[..., None] * (1.0 - col)


def save_jpg(img01, path, quality, cap_bytes):
    """Saves at the given quality, stepping it down only if the file would break its size cap."""
    im = Image.fromarray(np.clip(img01 * 255.0 + 0.5, 0, 255).astype(np.uint8), "RGB")
    q = quality
    while True:
        im.save(path, quality=q, optimize=True, progressive=False)
        size = os.path.getsize(path)
        if size <= cap_bytes or q <= 70:
            break
        q -= 3
    if q != quality:
        print(f"  note: {os.path.basename(path)} saved at q{q} to stay under {cap_bytes // 1024} KB")
    return size, q


# ================================================================================================
# World data
# ================================================================================================

class World:
    """World.json, the heightmap (memmap) and the masks, all on the sheet's pixel grid."""

    def __init__(self, path):
        self.js = json.load(open(path, encoding="utf-8"))
        self.S = float(self.js["terrainSize"])
        hm = self.js["heightmap"]
        self.n = int(hm["res"])
        self.zero = float(hm.get("zeroValue", 32768))
        self.kz = float(hm["zScalePercent"]) / 100.0 / 128.0        # metres per r16 step
        self.hpath = os.path.join(WDIR, f"Heightmap_{self.n}.r16")

    def uv_px(self, x, z, R):
        """Web metres -> sheet pixels (continuous; pixel centres at +0.5)."""
        return (np.asarray(x) + self.S / 2) / self.S * R, (np.asarray(z) + self.S / 2) / self.S * R

    def heights(self, R):
        """Metres at the R x R pixel centres. Bilinear on the memmapped r16, read a band of rows at a time."""
        raw = np.memmap(self.hpath, dtype="<u2", mode="r", shape=(self.n, self.n))
        c = ((np.arange(R) + 0.5) * self.S / R) / (self.S / (self.n - 1))
        out = np.empty((R, R), np.float32)
        B = 256
        for r0 in range(0, R, B):
            rows = c[r0:r0 + B]
            i0 = max(0, int(math.floor(rows.min())))
            i1 = min(self.n, int(math.ceil(rows.max())) + 2)
            band = np.asarray(raw[i0:i1], dtype=np.float32)
            rr, cc = np.meshgrid(rows - i0, c, indexing="ij")
            out[r0:r0 + B] = ndimage.map_coordinates(band, [rr, cc], order=1, mode="nearest")
        del raw
        return (out - self.zero) * self.kz

    def lakes(self, R):
        """Lake surfaces 0..1 on the R grid from World.json "lakes2" (lakes.py's priority flood, RLE on its
        grid). Masks A is not used for this: its lake boxes are clipped square, which inks as straight shores."""
        L = self.js.get("lakes2") or []
        if not L:
            return None
        n = int(L[0].get("res", 4033))
        cell = float(L[0].get("cell", self.S / (n - 1)))
        grid = np.zeros((n, n), np.float32)
        for lk in L:
            runs = np.asarray(lk["rle"], np.int64)
            vals = (np.arange(len(runs)) % 2).astype(np.float32)          # dry first
            m = np.repeat(vals, runs)[: lk["w"] * lk["h"]].reshape(lk["h"], lk["w"])
            grid[lk["j0"]:lk["j0"] + lk["h"], lk["i0"]:lk["i0"] + lk["w"]] = np.maximum(
                grid[lk["j0"]:lk["j0"] + lk["h"], lk["i0"]:lk["i0"] + lk["w"]], m)
        c = ((np.arange(R) + 0.5) * self.S / R) / cell
        out = np.empty((R, R), np.float32)
        for r0 in range(0, R, 512):
            rr, cc = np.meshgrid(c[r0:r0 + 512], c, indexing="ij")
            out[r0:r0 + 512] = ndimage.map_coordinates(grid, [rr, cc], order=1, mode="constant")
        return out

    def masks(self, R):
        """ice (Masks B + Masks2 firn G) and inland water (lakes2, else Masks A), 0..1 on the R grid."""
        def load(name):
            im = Image.open(os.path.join(WDIR, name))
            if im.size[0] != R:
                im = im.resize((R, R), Image.BILINEAR)
            return np.asarray(im, np.float32) / 255.0
        m1 = load("Masks_4096.png")
        m2 = load("Masks2_4096.png")
        ice = np.maximum(m1[..., 2], m2[..., 1])
        water = self.lakes(R)
        if water is None:
            water = m1[..., 3]
        return ice, water


def read_places_csv():
    """id -> display name (Places.csv is the only source of display names)."""
    out = {}
    with open(os.path.join(UI, "Strings", "Places.csv"), encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out[row["id"]] = row["display"]
    return out


def read_world_keys():
    out = {}
    path = os.path.join(UI, "Strings", "WorldKeys.csv")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                out[row["world_key"]] = row["id"]
    return out


def island_id(isl, keys):
    """World.json island -> Places.csv id, before or after the rename stage (names -> ids)."""
    for k in ("id", "name"):
        v = isl.get(k, "")
        if isinstance(v, str) and v.startswith("isle_"):
            return v
    return keys.get(isl.get("name", ""), "")


def caption_targets(world, display):
    """(id, display, x, z, radius m, tier) for each island, plus named cairns/stacks when Places.json exists."""
    keys = read_world_keys()
    out, missing = [], []
    for isl in world.js["islands"]:
        pid = island_id(isl, keys)
        if pid not in display:
            missing.append(isl.get("name", "?"))
            continue
        out.append((pid, display[pid], float(isl["x"]), float(isl["z"]), float(isl["r"]), 0))
    if missing:
        print("  warning: no Places.csv id for", ", ".join(missing), "(left without a caption)")
    pj = os.path.join(WDIR, "Places.json")
    if os.path.exists(pj):
        try:
            places = json.load(open(pj, encoding="utf-8")).get("places", [])
        except (OSError, ValueError):
            places = []
        # Minor captions thin out greedily (stacks first, then cairns, then the rest) so Varðvík's dozen
        # landmarks don't pile their runes on one another: Mór names one thing per ~1.5 km of her chart.
        minor = [p for p in places if p.get("kind") in ("cairn", "landmark")
                 and (p.get("name") or "") in display and not (p.get("name") or "").startswith("isle_")]
        rank = lambda p: (0 if p["name"].startswith("stack_") else 1 if p.get("kind") == "cairn" else 2, p["name"])
        kept = []
        for p in sorted(minor, key=rank):
            x, z = float(p["x"]), float(p["z"])
            if all((x - kx) ** 2 + (z - kz) ** 2 >= 1500.0 ** 2 for kx, kz in kept):
                kept.append((x, z))
                out.append((p["name"], display[p["name"]], x, z, 0.0, 1))
    return out


# ================================================================================================
# Marching squares (vectorised) and the supersampled ink layer
# ================================================================================================

# edges: 0 top (a-b), 1 right (b-c), 2 bottom (d-c), 3 left (a-d); a=TL, b=TR, c=BR, d=BL
_CASE_SEGS = {1: (3, 0), 2: (0, 1), 3: (3, 1), 4: (1, 2), 6: (0, 2), 7: (3, 2), 8: (2, 3),
              9: (0, 2), 11: (1, 2), 12: (1, 3), 13: (0, 1), 14: (0, 3)}


def march(h, level):
    """Contour segments of h at level as arrays (x0, y0, x1, y1) in pixel coordinates (centres at +0.5)."""
    a, b, c, d = h[:-1, :-1], h[:-1, 1:], h[1:, 1:], h[1:, :-1]
    case = ((a > level).astype(np.uint8) | ((b > level).astype(np.uint8) << 1)
            | ((c > level).astype(np.uint8) << 2) | ((d > level).astype(np.uint8) << 3))
    ii, jj = np.nonzero((case != 0) & (case != 15))
    cs = case[ii, jj]
    A, B, C, D = a[ii, jj], b[ii, jj], c[ii, jj], d[ii, jj]

    def t(p, q):
        den = q - p
        return np.clip(np.where(np.abs(den) < 1e-9, 0.5, (level - p) / np.where(np.abs(den) < 1e-9, 1, den)), 0, 1)

    x = jj.astype(np.float32) + 0.5
    y = ii.astype(np.float32) + 0.5
    E = [(x + t(A, B), y), (x + 1, y + t(B, C)), (x + t(D, C), y + 1), (x, y + t(A, D))]
    segs = []
    for k, (e0, e1) in _CASE_SEGS.items():
        m = cs == k
        if m.any():
            segs.append((E[e0][0][m], E[e0][1][m], E[e1][0][m], E[e1][1][m]))
    # saddles: the centre decides which corners join
    centre = (A + B + C + D) * 0.25
    for k in (5, 10):
        m = cs == k
        if not m.any():
            continue
        up = centre[m] > level
        cut_ac = up if k == 10 else ~up                  # True -> segments cut off corners a and c
        for (e0, e1, sel) in ((3, 0, cut_ac), (1, 2, cut_ac), (0, 1, ~cut_ac), (2, 3, ~cut_ac)):
            mm = np.zeros_like(m)
            mm[np.nonzero(m)[0][sel]] = True
            if mm.any():
                segs.append((E[e0][0][mm], E[e0][1][mm], E[e1][0][mm], E[e1][1][mm]))
    if not segs:
        z = np.zeros(0, np.float32)
        return z, z, z, z
    return tuple(np.concatenate([s[i] for s in segs]) for i in range(4))


class Layer:
    """One ink, drawn into an 8-bit coverage mask at SS x the sheet and box-reduced: value = alpha."""

    def __init__(self, R, ss=SS):
        self.R, self.ss = R, ss
        self.im = Image.new("L", (R * ss, R * ss), 0)
        self.d = ImageDraw.Draw(self.im)

    def segments(self, x0, y0, x1, y1, w, alpha, caps=True):
        """Many independent segments; w and alpha may be arrays (pen pressure)."""
        s = self.ss
        n = len(x0)
        w = np.broadcast_to(np.asarray(w, np.float32), (n,))
        alpha = np.broadcast_to(np.asarray(alpha, np.float32), (n,))
        wi = np.maximum(1, np.round(w * s)).astype(int).tolist()
        fi = np.clip(np.round(alpha * 255), 0, 255).astype(int).tolist()
        X0, Y0, X1, Y1 = (np.asarray(v) * s for v in (x0, y0, x1, y1))
        X0, Y0, X1, Y1 = X0.tolist(), Y0.tolist(), X1.tolist(), Y1.tolist()
        line, ell = self.d.line, self.d.ellipse
        for k in range(n):
            line((X0[k], Y0[k], X1[k], Y1[k]), fill=fi[k], width=wi[k])
            if caps and wi[k] >= 4:
                r = wi[k] * 0.5
                ell((X0[k] - r, Y0[k] - r, X0[k] + r, Y0[k] + r), fill=fi[k])
                ell((X1[k] - r, Y1[k] - r, X1[k] + r, Y1[k] + r), fill=fi[k])

    def polyline(self, pts, w, alpha, caps=True):
        p = np.asarray(pts, np.float32)
        if len(p) < 2:
            return
        self.segments(p[:-1, 0], p[:-1, 1], p[1:, 0], p[1:, 1], w, alpha, caps)

    def polygon(self, pts, alpha):
        s = self.ss
        self.d.polygon([(x * s, y * s) for x, y in pts], fill=int(round(alpha * 255)))

    def disc(self, cx, cy, r, alpha):
        s = self.ss
        self.d.ellipse(((cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s), fill=int(round(alpha * 255)))

    def glyphs(self, text, font_path, px, cx, top, alpha, track=0.0, jitter=0.0, seed=0):
        """Text centred on cx, its ink box's top at `top`; letters laid one by one (tracking, hand jitter)."""
        s = self.ss
        f = ImageFont.truetype(font_path, max(4, int(round(px * s))))
        widths = [self.d.textlength(ch, font=f) for ch in text]
        gap = track * px * s
        total = sum(widths) + gap * max(0, len(text) - 1)
        bx0, by0, bx1, by1 = self.d.textbbox((0, 0), text, font=f)
        x = cx * s - total / 2.0
        rng = np.random.default_rng(seed)
        fill = int(round(alpha * 255))
        for ch, wd in zip(text, widths):
            dy = rng.uniform(-jitter, jitter) * s
            self.d.text((x, top * s - by0 + dy), ch, font=f, fill=fill)
            x += wd + gap
        return total / s, (by1 - by0) / s

    def coverage(self):
        """Box-reduced to the sheet, 0..1. Frees the supersampled image."""
        out = np.asarray(self.im.reduce(self.ss), np.float32) / 255.0
        self.im = None
        self.d = None
        return out


# ================================================================================================
# The calfskin
# ================================================================================================

def vellum(R, seed=11):
    """The bare hide at R: tanning blotches, fibre, grain, hair-follicle stipple, faint veins, deckled edge."""
    K = R / 4096.0
    rng = np.random.default_rng(seed)
    img = np.empty((R, R, 3), np.float32)
    img[:] = VELLUM
    # uneven tanning: broad blotches (browner) and a few paler patches where the hide was scraped thinner
    blot = fbm(R, 1100 * K, seed + 1, octaves=4)
    pale = smooth(fbm(R, 700 * K, seed + 2, octaves=3), 0.9, 2.2)
    tone = 1.0 - 0.045 * blot + 0.035 * pale
    warm = np.clip(blot, 0, None)
    img *= tone[..., None]
    multiply(img, 0.07 * smooth(warm, 0.2, 1.8), rgb(196, 160, 112))
    # fibre: long anisotropic streaks running with the spine (rotated a little off the sheet's axes)
    n = rng.standard_normal((R, R)).astype(np.float32)
    fib = ndimage.gaussian_filter(n, sigma=(0.7 * max(K, 0.5), 7.0 * max(K, 0.5)))
    fib = np.array(Image.fromarray(fib, "F").rotate(23, resample=Image.BILINEAR), np.float32)
    fib /= fib.std() + 1e-6
    grain = ndimage.gaussian_filter(rng.standard_normal((R, R)).astype(np.float32), 0.55)
    grain /= grain.std() + 1e-6
    img *= (1.0 + 0.006 * fib + 0.008 * grain)[..., None]
    # hair-follicle stipple: tiny dark pores in twos and threes, denser in patches (the hair side)
    dens = smooth(fbm(R, 600 * K, seed + 3, octaves=2), -0.6, 1.4)
    pores = np.zeros((R, R), np.float32)
    count = int(R * R / 1400)
    py = rng.uniform(0, R, count)
    px = rng.uniform(0, R, count)
    keep = rng.uniform(0, 1, count) < dens[py.astype(int), px.astype(int)]
    py, px = py[keep], px[keep]
    for _ in range(3):                                         # a follicle group: up to three pores
        jy = np.clip((py + rng.normal(0, 1.6 * K, len(py))).astype(int), 0, R - 1)
        jx = np.clip((px + rng.normal(0, 1.6 * K, len(px))).astype(int), 0, R - 1)
        np.add.at(pores, (jy, jx), rng.uniform(0.4, 1.0, len(jy)).astype(np.float32))
        sel = rng.uniform(0, 1, len(py)) < 0.6
        py, px = py[sel], px[sel]
    pores = ndimage.gaussian_filter(pores, 0.6 * max(K, 0.6))
    multiply(img, np.clip(pores * 0.55, 0, 0.22), rgb(120, 92, 62))
    # veins: a few faint branching blood-vessel marks, the tell of real calfskin
    vim = Image.new("L", (R, R), 0)
    vd = ImageDraw.Draw(vim)
    for v in range(7):
        x, y = rng.uniform(0.1, 0.9) * R, rng.uniform(0.1, 0.9) * R
        ang = rng.uniform(0, 2 * math.pi)
        width = rng.uniform(5, 11) * K
        for branch in range(3):
            bx, by, ba, bw = x, y, ang + rng.normal(0, 0.8) * (branch > 0), width * (0.6 ** branch)
            pts = [(bx, by)]
            for _ in range(int(rng.uniform(40, 90))):
                ba += rng.normal(0, 0.12)
                bx += math.cos(ba) * 9 * K
                by += math.sin(ba) * 9 * K
                pts.append((bx, by))
            vd.line(pts, fill=int(40 + 30 * (branch == 0)), width=max(1, int(bw)), joint="curve")
    vein = ndimage.gaussian_filter(np.asarray(vim, np.float32) / 255.0, 3.5 * K)
    multiply(img, vein * 0.30, rgb(170, 128, 96))
    # the deckled, handled margin: an irregular edge band, darker and browner toward the cut
    d = edge_distance(R)
    deck = MARGIN * K * (1.0 + 0.35 * fbm(R, 260 * K, seed + 4, octaves=3))
    edge = 1.0 - smooth(d, 0.0, np.maximum(deck, 4 * K))
    edge = np.clip(edge + 0.15 * (1.0 - smooth(d, 0, 140 * K)), 0, 1)        # a soft handling stain beyond it
    img[:] = img * (1.0 - edge[..., None] * 0.55) + VELLUM_EDGE * (edge[..., None] * 0.55)
    img *= (1.0 - 0.35 * (1.0 - smooth(d, 0, 3.0 * K)))[..., None]          # the cut edge itself
    return np.clip(img, 0, 1)


def edge_distance(R):
    i = np.arange(R, dtype=np.float32) + 0.5
    e = np.minimum(i, R - i)
    return np.minimum(e[:, None], e[None, :])


# ================================================================================================
# Map_Ink_4096.jpg
# ================================================================================================

def find_peaks(h, R, land):
    """Real summits: local maxima over ~300 m, standing proud of their surroundings, thinned to keep apart."""
    K = R / 4096.0
    hs = ndimage.gaussian_filter(h, 2.0 * K)
    rad = max(3, int(26 * K))
    mx = ndimage.maximum_filter(hs, size=2 * rad + 1)
    mean = ndimage.uniform_filter(hs, size=int(120 * K) | 1)
    cand = (hs >= mx) & (hs > 170.0) & (hs - mean > 70.0) & land
    ys, xs = np.nonzero(cand)
    order = np.argsort(-hs[ys, xs])
    kept = []
    min_d = 78.0 * K
    cell = {}
    for o in order:
        y, x = ys[o], xs[o]
        gy, gx = int(y // min_d), int(x // min_d)
        ok = True
        for yy in (gy - 1, gy, gy + 1):
            for xx in (gx - 1, gx, gx + 1):
                for (py, px) in cell.get((yy, xx), ()):
                    if (py - y) ** 2 + (px - x) ** 2 < min_d * min_d:
                        ok = False
        if ok:
            cell.setdefault((gy, gx), []).append((y, x))
            kept.append((float(x) + 0.5, float(y) + 0.5, float(hs[y, x])))
    return kept


def clip_convex(p0, p1, poly):
    """Cyrus-Beck: the part of segment p0-p1 inside a convex polygon (counter-clockwise or clockwise)."""
    t0, t1 = 0.0, 1.0
    d = (p1[0] - p0[0], p1[1] - p0[1])
    n = len(poly)
    area = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))
    sgn = 1.0 if area > 0 else -1.0
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        nx, ny = -(b[1] - a[1]) * sgn, (b[0] - a[0]) * sgn         # inward normal
        num = nx * (p0[0] - a[0]) + ny * (p0[1] - a[1])
        den = nx * d[0] + ny * d[1]
        if abs(den) < 1e-9:
            if num < 0:
                return None
            continue
        t = -num / den
        if den > 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (p0[0] + d[0] * t0, p0[1] + d[1] * t0), (p0[0] + d[0] * t1, p0[1] + d[1] * t1)


def draw_peak(iron, fill, x, y, hm, K, seed):
    """A cartographer's peak: a stroked, paper-filled outline with hatching down its shaded (east) flank."""
    s = smooth(np.float32(hm), 170.0, 900.0)
    w = (9.0 + 7.0 * float(s)) * K
    h = w * 1.45
    yb = y + h * 0.45
    rng = np.random.default_rng(seed)
    kx = rng.uniform(-0.06, 0.06)
    pts = [(x - w, yb), (x - w * (0.30 + kx), yb - h * 0.70), (x, yb - h), (x + w * (0.34 - kx), yb - h * 0.62),
           (x + w, yb)]
    fill.polygon(pts, 0.82)
    jx, jy = hand(np.array([p[0] for p in pts]), np.array([p[1] for p in pts]), 0.35 * K, 3)
    wp = [(p[0] + a, p[1] + b) for p, a, b in zip(pts, jx, jy)]
    iron.polyline(wp, 1.25 * K, 0.92)
    flank = [(x, yb - h), (x + w * (0.34 - kx), yb - h * 0.62), (x + w, yb), (x, yb)]
    step = 2.6 * K
    k = -h
    while k < w * 2:
        seg = clip_convex((x + k, yb), (x + k + h * 0.5, yb - h), flank)
        if seg is not None:
            iron.polyline([seg[0], seg[1]], 0.72 * K, 0.55, caps=False)
        k += step


def draw_rose(lab, cx, cy, r, K):
    """Mór's rose (original): a double ring with 32 tally-notches cut outward, long at the cardinals; slim
    needles, the north one inked solid; the north mark is the rune ᛏ standing on the ring. No fleur-de-lis."""
    lab.polyline(circle_pts(cx, cy, r, 240, K, 7), 2.1 * K, 0.95)
    lab.polyline(circle_pts(cx, cy, r * 0.90, 220, K, 8), 1.0 * K, 0.8)
    for i in range(32):
        a = i * 2 * math.pi / 32 - math.pi / 2                # 0 = north (up), clockwise
        if i == 0:
            continue                                            # north carries the rune instead
        if i % 8 == 0:
            ln, wd = 0.32, 2.3
        elif i % 4 == 0:
            ln, wd = 0.19, 1.9
        elif i % 2 == 0:
            ln, wd = 0.12, 1.5
        else:
            ln, wd = 0.075, 1.3
        c, s = math.cos(a), math.sin(a)
        j = 0.012 * math.sin(i * 2.7)                          # tally marks are cut, not ruled
        lab.polyline([(cx + c * r * 1.0, cy + s * r * 1.0), (cx + c * r * (1.0 + ln + j), cy + s * r * (1.0 + ln + j))],
                     wd * K, 0.92)
    # ᛏ: a stem standing on the ring and two arms falling from its head (Tiwaz, the rune of the right way)
    top = cy - r * 1.62
    lab.polyline([(cx, cy - r), (cx, top)], 2.4 * K, 0.95)
    arm = r * 0.30
    for sgn in (-1, 1):
        lab.polyline([(cx, top + 0.5 * K), (cx + sgn * arm * 0.70, top + arm * 0.80)], 2.2 * K, 0.95)
    # needles: four slim kites to the cardinals (north solid), four shorter hairline ones to the quarters
    for i in range(8):
        a = i * math.pi / 4 - math.pi / 2
        c, s = math.cos(a), math.sin(a)
        n_, e_ = (c, s), (-s, c)
        long_ = i % 2 == 0
        L = r * (0.84 if long_ else 0.52)
        hw = r * (0.075 if long_ else 0.05)
        tip = (cx + n_[0] * L, cy + n_[1] * L)
        sh = r * 0.16
        left = (cx + n_[0] * sh + e_[0] * hw, cy + n_[1] * sh + e_[1] * hw)
        right = (cx + n_[0] * sh - e_[0] * hw, cy + n_[1] * sh - e_[1] * hw)
        if i == 0:
            lab.polygon([tip, left, (cx, cy), right], 0.95)
        elif long_:
            lab.polygon([tip, left, (cx, cy)], 0.55)            # one half shaded, the other open
        lab.polyline([left, tip, right, (cx, cy), left], (1.3 if long_ else 0.9) * K, 0.9)
    lab.disc(cx, cy, r * 0.045, 0.95)


def circle_pts(cx, cy, r, n, K, seed):
    t = np.linspace(0, 2 * math.pi, n + 1)
    x = cx + r * np.cos(t)
    y = cy + r * np.sin(t)
    dx, dy = hand(x, y, 0.5 * K, seed)
    dx[-1], dy[-1] = dx[0], dy[0]
    return list(zip(x + dx, y + dy))


def place_rose(d_sea, R):
    """The rose's centre: the most south-easterly open water in the SE corner that clears every coast."""
    K = R / 4096.0
    r = 150.0 * K
    need = r * 1.75
    lo = int(R * 0.66)
    hi = int(R - MARGIN * K - r * 1.8)
    best, best_s = None, -1e9
    step = max(4, int(8 * K))
    for y in range(lo, hi, step):
        for x in range(lo, hi, step):
            dd = d_sea[y, x]
            if dd < need:
                continue
            sc = (x + y) / R
            if sc > best_s:
                best, best_s = (x + 0.5, y + 0.5), sc
    if best is None:                                            # no clear water: the openest place in the corner
        sub = d_sea[lo:hi, lo:hi]
        y, x = np.unravel_index(np.argmax(sub), sub.shape)
        best = (lo + x + 0.5, lo + y + 0.5)
        r = min(r, float(sub[y, x]) / 1.75)
        print("  warning: no open water for the rose in the SE corner; shrunk to", round(r), "px")
    return best[0], best[1], r


def make_ink(world, R, labels, vell, h, ice, water):
    K = R / 4096.0
    t0 = time.time()
    img = vell.copy()
    land = h > 0.0
    d_sea = ndimage.distance_transform_edt(~land).astype(np.float32)      # px out to sea from the coast
    d_land = ndimage.distance_transform_edt(land).astype(np.float32)      # px inland from the coast
    edge_d = edge_distance(R)
    ink_var = smooth(fbm(R, 500 * K, 31, octaves=3), -0.8, 1.6)
    ink_col = INK[None, None, :] * (1 - 0.40 * ink_var[..., None]) + INK_THIN[None, None, :] * (0.40 * ink_var[..., None])
    print(f"  ink: fields {time.time() - t0:.1f}s")

    # --- the sea: a verdigris wash, pooled along the shore with a watercolour edge, deeper further out ----
    depth = np.clip(-h, 0, None)
    band_edge = (70.0 + 28.0 * fbm(R, 300 * K, 41, octaves=3)) * K
    inband = 1.0 - smooth(d_sea, band_edge - 6 * K, band_edge)
    rim = np.exp(-((d_sea - band_edge + 3 * K) / (2.6 * K)) ** 2)
    gran = 1.0 + 0.18 * fbm(R, 40 * K, 42, octaves=3)
    wash = (0.06 + 0.05 * smooth(depth, 15, 160) + 0.10 * inband + 0.07 * rim * (d_sea > 0)
            + 0.08 * np.exp(-d_sea / (14 * K))) * gran
    wash *= ~land
    wash *= smooth(edge_d, MARGIN * K * 0.6, MARGIN * K * 1.6)
    multiply(img, wash, VERDIGRIS)

    # --- the land: five ochre bands (wobbled, painted edges), then the NW hillshade ------------------------
    hb = h + 16.0 * fbm(R, 90 * K, 43, octaves=3)
    a = np.full((R, R), BANDS[0][1], np.float32)
    rims = np.zeros((R, R), np.float32)
    for (lv, st), (_, st_prev) in zip(BANDS[1:], BANDS[:-1]):
        a += (st - st_prev) * smooth(hb, lv - 5.0, lv + 5.0)
        rims += np.exp(-((hb - lv - 6.0) / 9.0) ** 2)
    a = (a + 0.05 * rims) * (1.0 + 0.10 * fbm(R, 36 * K, 44, octaves=3))
    glacier = smooth(ndimage.gaussian_filter(ice, 1.0 * K), 0.25, 0.6) * land
    lake = smooth(ndimage.gaussian_filter(water, 1.2 * K), 0.35, 0.65) * land
    landf = land.astype(np.float32)
    multiply(img, a * landf * (1.0 - glacier) * (1.0 - lake), OCHRE)
    multiply(img, (0.30 + 0.05 * gran) * lake, VERDIGRIS)

    px_m = world.S / R
    # smoothed to ~35 m first: a hand shades the form of a hill, not every hummock
    hs = ndimage.gaussian_filter(np.maximum(h, 0), 3.0 * K)
    gy, gx = np.gradient(hs, px_m)
    nx, ny = -gx * RELIEF, -gy * RELIEF
    lit = (nx * LIGHT[0] + ny * LIGHT[1] + LIGHT[2]) / np.sqrt(nx * nx + ny * ny + 1.0)
    del gx, gy, nx, ny
    flat = float(LIGHT[2])
    # lit slopes lift a little, shaded ones drop a lot (the asymmetry makes ridges read); flat ground = 1.0
    # (round 2) the lit slopes no longer lift toward white; the shaded ones darken at ~0.35 of the old weight
    shade = np.where(land, 1.0 + 0.10 * (np.clip(lit, 0, None) - flat) - HILLSHADE_W * 0.55 * np.clip(flat - lit, 0, None), 1.0)
    shade = 1.0 + (shade - 1.0) * (1.0 - 0.55 * glacier)          # ice keeps a gentler relief
    img *= np.clip(shade, 0.80, 1.03)[..., None]
    shadow = np.clip((flat - lit) * 2.2, 0, 1) * landf
    print(f"  ink: washes {time.time() - t0:.1f}s")

    # --- coast ink pooling: three wide faint strokes, heaviest at the waterline -------------------------
    var = 1.0 + 0.25 * fbm(R, 220 * K, 45, octaves=2)
    pool = np.zeros((R, R), np.float32)
    for hw, al in ((23.0, 0.045), (15.0, 0.055), (8.0, 0.075)):
        hwv = hw * K * var
        pool += al * (1.0 - smooth(d_sea, hwv * 0.55, hwv)) * (~land)
        pool += 0.22 * al * (1.0 - smooth(d_land, hwv * 0.25, hwv * 0.5)) * land
    multiply(img, pool * smooth(edge_d, MARGIN * K * 0.6, MARGIN * K * 1.4), ink_col)

    # --- woad: the sea's wavy rules (3 sines each, every 21 px), broken where the pen lifted ----------------
    hatch = Layer(R)
    rng = np.random.default_rng(51)
    pitch = HATCH_PITCH * K
    xs = np.arange(0.0, R + 3, 3.0 * max(K, 0.5))
    xc = xs / K
    y = 20.0 * K
    while y < R:
        yc = y / K
        yy = y + K * (np.sin(xc * 0.026 + yc * 0.09) * 3.1 + np.sin(xc * 0.0091 + yc * 0.031) * 3.6
                      + np.sin(xc * 0.0037 + yc * 0.007) * 2.4)
        # gaps: the pen lifts every few hundred pixels for a short stretch
        keep = np.ones(len(xs), bool)
        pos = rng.uniform(0, 500) * K
        while pos < R:
            g0 = pos
            g1 = pos + rng.uniform(6, 22) * K
            keep &= ~((xs >= g0) & (xs < g1))
            pos = g1 + rng.uniform(260, 900) * K
        run = []
        for k in range(len(xs)):
            if keep[k]:
                run.append((xs[k], yy[k]))
            elif len(run) > 1:
                hatch.polyline(run, 1.05 * K, 1.0, caps=False)
                run = []
            else:
                run = []
        if len(run) > 1:
            hatch.polyline(run, 1.05 * K, 1.0, caps=False)
        y += pitch
    hcov = hatch.coverage()
    del hatch
    gap = smooth(d_sea, 4.0 * K, 10.0 * K)
    h_alpha = (0.17 + 0.17 * np.exp(-d_sea / (110 * K))) * (0.8 + 0.4 * ink_var) * gap
    h_alpha *= smooth(edge_d + 18 * K * fbm(R, 200 * K, 52, octaves=2), MARGIN * K * 1.2, MARGIN * K * 2.2)
    print(f"  ink: hatching {time.time() - t0:.1f}s")

    # --- woad: rivers (single fine strokes) and the glaciers' stipple ------------------------------------
    woad = Layer(R)
    for riv in world.js.get("rivers", []):
        pts = np.asarray(riv.get("pts", []), np.float32)
        if len(pts) < 2:
            continue
        x, z = world.uv_px(pts[:, 0], pts[:, 1], R)
        dx, dy = hand(x, z, 0.6 * K, 9)
        x, z = x + dx, z + dy
        n = len(x)
        t = np.linspace(0, 1, n - 1)
        w = (0.75 + 0.75 * t) * K
        woad.segments(x[:-1], z[:-1], x[1:], z[1:], w, 0.85, caps=True)
    wcov = woad.coverage()
    del woad
    wcov *= np.where(land, 1.0, (d_sea < 2.0 * K).astype(np.float32))      # rivers end at the coast
    st_rng = np.random.default_rng(53)
    p = glacier * (0.008 + 0.055 * shadow ** 1.5) + 0.10 * np.clip(ndimage.gaussian_gradient_magnitude(glacier, 1.0) * 3.0, 0, 1)
    dots = (st_rng.uniform(0, 1, (R, R)).astype(np.float32) < p * (0.55 + 0.45 * K)).astype(np.float32)
    stip = np.clip(ndimage.gaussian_filter(dots, 0.45 * max(K, 0.7)) * 2.6, 0, 1) * 0.62
    del dots, p
    multiply(img, np.clip(hcov * h_alpha + wcov + stip, 0, 1), WOAD)
    del hcov, wcov, stip
    print(f"  ink: rivers, ice {time.time() - t0:.1f}s")

    # --- iron-gall: contours (0 m = the coast, then 260 / 560 / 820), lake shores, peaks --------------------
    iron = Layer(R)
    fill = Layer(R, ss=2)
    hc = ndimage.gaussian_filter(h, 0.9 * K)
    sep = Layer(R)
    for level, w0, al in CONTOURS:
        x0, y0, x1, y1 = march(hc, level)
        a0, b0 = hand(x0, y0, 1.6 * K, 2)          # (round 2) a looser, wobblier hand
        a1, b1 = hand(x1, y1, 1.6 * K, 2)
        mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        pr = pressure(mx, my, 5)
        sep.segments(x0 + a0, y0 + b0, x1 + a1, y1 + b1, w0 * K * (0.8 + 0.4 * pr), al * (0.8 + 0.25 * pr), caps=False)
    scov = sep.coverage()
    del sep
    multiply(img, scov * smooth(edge_d, MARGIN * K * 0.5, MARGIN * K * 0.9), SEPIA)
    del scov
    lw = ndimage.gaussian_filter(water * landf, 1.0 * K)
    x0, y0, x1, y1 = march(lw, 0.5)
    a0, b0 = hand(x0, y0, 0.6 * K, 4)
    a1, b1 = hand(x1, y1, 0.6 * K, 4)
    iron.segments(x0 + a0, y0 + b0, x1 + a1, y1 + b1, 1.1 * K, 0.75, caps=False)
    x0, y0, x1, y1 = march(hc, 0.0)
    a0, b0 = hand(x0, y0, 1.3 * K, 1)
    a1, b1 = hand(x1, y1, 1.3 * K, 1)
    pr = pressure((x0 + x1) * 0.5, (y0 + y1) * 0.5, 7)
    iron.segments(x0 + a0, y0 + b0, x1 + a1, y1 + b1, COAST_W * K * 1.5 * (0.75 + 0.45 * pr), 0.97, caps=True)
    # (round 2) the coast in three strokes: the pen went round twice more, a little off the first line, lighter
    for k, (off, wk, al) in enumerate(((2.6, 0.75, 0.55), (5.4, 0.55, 0.35))):
        hc_off = march(ndimage.gaussian_filter(h + off * 1.2, 1.1 * K), 0.0)
        b0x, b0y = hand(hc_off[0], hc_off[1], 1.8 * K, 11 + k)
        b1x, b1y = hand(hc_off[2], hc_off[3], 1.8 * K, 11 + k)
        iron.segments(hc_off[0] + b0x, hc_off[1] + b0y, hc_off[2] + b1x, hc_off[3] + b1y, COAST_W * K * wk, al, caps=False)
    print(f"  ink: contours ({len(x0)} coast segments) {time.time() - t0:.1f}s")
    peaks = find_peaks(h, R, land & (glacier < 0.5))
    for i, (x, y, hm) in enumerate(peaks):
        draw_peak(iron, fill, x, y, hm, K, 100 + i)
    pfill = fill.coverage()
    if pfill.shape[0] != R:
        pfill = np.asarray(Image.fromarray(pfill, "F").resize((R, R), Image.BILINEAR), np.float32)
    del fill
    img[:] = img * (1 - pfill[..., None] * 0.85) + (vell * 1.02) * (pfill[..., None] * 0.85)
    icov = iron.coverage()
    del iron
    icov *= smooth(edge_d, MARGIN * K * 0.5, MARGIN * K * 0.9)
    multiply(img, icov, ink_col)
    del icov
    print(f"  ink: {len(peaks)} peaks {time.time() - t0:.1f}s")

    # --- the rose and the captions: knock the wash back behind them, then ink them --------------------------
    lab = Layer(R)
    cx, cy, rr = place_rose(d_sea, R)
    draw_rose(lab, cx, cy, rr, K)
    yy, xx = np.ogrid[0:R, 0:R]
    rose_clear = 1.0 - smooth(np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2), rr * 1.30, rr * 1.55)
    rose_clear = np.maximum(rose_clear, 1.0 - smooth(np.sqrt((xx - cx) ** 2 + (yy - (cy - rr * 1.35)) ** 2),
                                                     rr * 0.42, rr * 0.62))
    captions = []
    display = read_places_csv()
    if labels != "none":
        for (pid, name, x, z, r, tier) in caption_targets(world, display):
            u, v = world.uv_px(x, z, R)
            if tier == 0:
                off_m = float(np.clip(0.30 * r, 800.0, 1500.0))
                size = float(np.clip(30.0 + 14.0 * (r - 1300.0) / 3500.0, 30.0, 44.0)) * K
            else:
                off_m = 160.0
                size = 24.0 * K
            top = v + off_m / world.S * R
            runes = runic(name)
            if labels == "both":
                lab.glyphs(name, FONT_LATIN, size * 1.25, u, top - size * 1.55, 0.92, track=0.02, jitter=0.0)
            wd, ht = lab.glyphs(runes, FONT_RUNIC, size, u, top, 0.92, track=0.16, jitter=0.6 * K,
                                seed=zlib.crc32(pid.encode()) % 9973)
            captions.append({"id": pid, "runes": runes, "uv": [round(float(u) / R, 5), round(float(top) / R, 5)],
                             "sizeUV": [round(wd / R, 5), round(ht / R, 5)]})
    lcov = lab.coverage()
    del lab
    halo = ndimage.gaussian_filter(ndimage.maximum_filter(lcov, size=max(3, int(5 * K)) | 1), 2.0 * K)
    knock = np.clip(np.maximum(np.clip(halo * 1.6, 0, 1) * 0.62, rose_clear * 0.92), 0, 1)
    img[:] = img * (1 - knock[..., None]) + vell * knock[..., None]
    multiply(img, lcov, ink_col)
    print(f"  ink: rose + {len(captions)} captions {time.time() - t0:.1f}s")
    meta = {"res": R, "rose": {"uv": [round(cx / R, 5), round(cy / R, 5)], "radiusUV": round(rr / R, 5)},
            "captions": captions,
            "captionRule": "runic caption centred under the isle's live-label anchor (its centre), its top "
                           "clamp(0.30 r, 800, 1500) m south of it; cairns/stacks 160 m south"}
    return np.clip(img, 0, 1), meta


# ================================================================================================
# Map_Charcoal_2048.jpg
# ================================================================================================

def make_charcoal(world, R, vell, h):
    """Her charcoal hand: the coast as a soft, toothy, re-stroked line with a finger smudge, the shadowed
    slopes rubbed in. No labels, no rose, no hatching, no wash."""
    K = R / 2048.0
    img = vell.copy()
    land = h > 0.0
    d_sea = ndimage.distance_transform_edt(~land).astype(np.float32)
    d_land = ndimage.distance_transform_edt(land).astype(np.float32)
    sd = np.where(land, -(d_land - 0.5), d_sea - 0.5)                   # signed px from the coast (+ sea)
    rng = np.random.default_rng(71)
    tooth = ndimage.gaussian_filter(rng.standard_normal((R, R)).astype(np.float32), 0.6)
    tooth = np.clip((tooth / (tooth.std() + 1e-6)) * 0.30 + 0.72, 0.30, 1.0)   # the hide's tooth catches it
    press = np.clip(0.62 + 0.38 * fbm(R, 260 * K, 72, octaves=3), 0.18, 1.0)
    # (M3 round 1: the coast smudges had ~5 % contrast in the game) a heavier stick: wider, darker strokes
    w1 = 2.0 * K * (0.8 + 0.4 * press)
    n1 = 0.9 * K * fbm(R, 90 * K, 73, octaves=3)
    line1 = np.exp(-((sd + n1) / w1) ** 2) * press
    n2 = 2.0 * K * fbm(R, 150 * K, 74, octaves=3) + 1.0 * K
    line2 = np.exp(-((sd + n2) / (1.3 * K)) ** 2) * np.clip(press - 0.15, 0, 1) * 0.75   # the second, lighter pass
    stroke = np.clip(line1 * 0.78 + line2 * 0.45, 0, 1) * (0.45 + 0.55 * tooth)
    smudge = ndimage.gaussian_filter(np.roll(np.roll(stroke, int(2 * K), 0), int(2 * K), 1), 4.5 * K) * 0.55
    # shading: rubbed charcoal on the slopes turned from the light
    px_m = world.S / R
    hs = ndimage.gaussian_filter(np.maximum(h, 0), 1.2 * K)
    gy, gx = np.gradient(hs, px_m)
    nx, ny = -gx * RELIEF, -gy * RELIEF
    lit = (nx * LIGHT[0] + ny * LIGHT[1] + LIGHT[2]) / np.sqrt(nx * nx + ny * ny + 1.0)
    dark = smooth(float(LIGHT[2]) - lit, 0.04, 0.55) * land
    # the side of the stick: rubbed tone with a directional grain (one way, like a hand's stroke), not hatching
    streak = ndimage.gaussian_filter(rng.standard_normal((R, R)).astype(np.float32), sigma=(1.6 * K, 4.0 * K))
    streak = np.array(Image.fromarray(streak, "F").rotate(-38, resample=Image.BILINEAR), np.float32)
    streak /= streak.std() + 1e-6
    dark = ndimage.gaussian_filter(dark, 2.4 * K) * np.clip(0.80 + 0.16 * streak, 0.4, 1.0) * (0.7 + 0.3 * tooth)
    # (M3 round 2: the islands read as grey blotches) the shaded slopes are LIGHT diagonal hatching, the
    # stick's point drawn in quick parallel strokes, not a rubbed tone; no rub over the whole land
    yy, xx = np.mgrid[0:R, 0:R].astype(np.float32)
    ph = (xx * 0.62 + yy * 0.78) / (5.5 * K) + 0.8 * fbm(R, 40 * K, 76, octaves=2)
    lines = np.clip(1.0 - np.abs(((ph % 1.0) - 0.5) * 2.0) * 3.2, 0, 1) * (0.55 + 0.45 * tooth)
    hatch = lines * smooth(dark, 0.08, 0.45) * 0.55
    tone = np.clip(stroke * 1.30 + smudge * 0.35 + dark * 0.10 + hatch, 0, 0.95)
    tone *= smooth(edge_distance(R), MARGIN * K * 0.25, MARGIN * K * 0.55)
    img = img * (1.0 - tone[..., None]) + CHARCOAL * tone[..., None]
    return np.clip(img, 0, 1)


# ================================================================================================
# Map_Blank_1024.png
# ================================================================================================

def make_blank(vell):
    """The bare hide with faint cloud whorls (what the veil shows where he has not flown)."""
    R = vell.shape[0]
    K = R / 1024.0
    rng = np.random.default_rng(81)
    pen = Image.new("L", (R * 4, R * 4), 0)
    d = ImageDraw.Draw(pen)
    centres = []
    tries = 0
    while len(centres) < 26 and tries < 4000:
        tries += 1
        c = rng.uniform(70 * K, R - 70 * K, 2)
        if all(math.hypot(c[0] - p[0], c[1] - p[1]) > 120 * K for p in centres):
            centres.append(c)
    for (cx, cy) in centres:
        # (M3 round 2: the whorls repeated as identical stamps) each its own: size, turns, squash, tilt, weight
        r0 = rng.uniform(7, 21) * K
        turn = rng.choice([-1, 1])
        a0 = rng.uniform(0, 2 * math.pi)
        turns = rng.uniform(0.8, 2.1)
        squash = rng.uniform(0.55, 0.95)
        tilt = rng.uniform(-0.6, 0.6)
        ink = int(rng.uniform(120, 255))
        # the whorl: an inward spiral ...
        t = np.linspace(0, turns * 2 * math.pi, 160)
        rr = r0 * (0.15 + t / t[-1])
        ux, uy = rr * np.cos(a0 + turn * t), rr * np.sin(a0 + turn * t) * squash
        xs = cx + ux * math.cos(tilt) - uy * math.sin(tilt)
        ys = cy + ux * math.sin(tilt) + uy * math.cos(tilt)
        pts = [(4 * x, 4 * y) for x, y in zip(xs, ys)]
        d.line(pts, fill=ink, width=int(4 * rng.uniform(0.7, 1.3) * K) or 1, joint="curve")
        if rng.uniform() < 0.35:
            continue                     # some are a lone curl, no cloud edge
        # ... trailing a cloud's edge: three or four scallops running off downwind
        ex, ey = xs[-1], ys[-1]
        dirx = rng.uniform(0.8, 1.0) * turn
        for k in range(int(rng.integers(3, 5))):
            sr = r0 * rng.uniform(0.55, 0.85)
            ccx = ex + dirx * sr
            box = [4 * (ccx - sr), 4 * (ey - sr), 4 * (ccx + sr), 4 * (ey + sr)]
            d.arc(box, 180, 360, fill=200, width=int(4 * 0.9 * K) or 1)
            ex = ccx + dirx * sr
            ey += rng.uniform(-2, 2) * K
    m = np.asarray(pen.reduce(4), np.float32) / 255.0
    m = ndimage.gaussian_filter(m, 0.4)
    img = vell.copy()
    mist = 0.03 * smooth(fbm(R, 260 * K, 82, octaves=3), 0.0, 2.0)
    img = img * (1 - mist[..., None]) + np.array([0.97, 0.95, 0.90], np.float32) * mist[..., None]
    multiply(img, m * 0.13, INK_THIN)
    return np.clip(img, 0, 1)


# ================================================================================================
# Hatch.png
# ================================================================================================

def make_hatch():
    """96x32: three seamless 32 px tiles (single 45°, cross, dense + stipple), white on transparent."""
    S = 8
    N = 32 * S
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / S + 0.5 / S
    wob = 0.35 * np.sin((xx + yy) * 2 * math.pi / 32 * 2) + 0.2 * np.sin((xx - yy) * 2 * math.pi / 32 * 3)

    def rules(u, pitch, w):
        p = np.mod(u, pitch)
        d = np.minimum(p, pitch - p)
        return (d < w / 2).astype(np.float32)

    single = rules(xx + yy + wob, 8.0, 1.5)
    cross = np.maximum(rules(xx + yy + wob, 8.0, 1.4), rules(xx - yy + wob * 0.8, 8.0, 1.25))
    dense = np.maximum(rules(xx + yy + wob, 4.0, 1.25), rules(xx - yy + wob * 0.8, 8.0, 1.3))
    rng = np.random.default_rng(91)
    for _ in range(26):
        cx, cy = rng.uniform(0, 32, 2)
        r = rng.uniform(0.55, 0.9)
        for ox in (-32, 0, 32):
            for oy in (-32, 0, 32):
                dense = np.maximum(dense, (((xx - cx - ox) ** 2 + (yy - cy - oy) ** 2) < r * r).astype(np.float32))
    tiles = [Image.fromarray((t * 255).astype(np.uint8), "L").reduce(S) for t in (single, cross, dense)]
    a = np.concatenate([np.asarray(t, np.uint8) for t in tiles], axis=1)
    out = Image.new("RGBA", (96, 32), (255, 255, 255, 0))
    out.putalpha(Image.fromarray(a, "L"))
    return out


# ================================================================================================
# ChartIcons.png / .json
# ================================================================================================

class IconPen:
    """An ink nib over a 4x mask for one 64 px cell: strokes swell and taper, wobble a little, and are laid
    as overlapping discs so the edge is a pen's, not a ruler's. ink=0 knocks out (over-under gaps)."""

    def __init__(self, seed):
        self.k = ICON_SS
        self.img = Image.new("L", (64 * ICON_SS, 64 * ICON_SS), 0)
        self.d = ImageDraw.Draw(self.img)
        self.seed = seed

    def stroke(self, pts, w=3.4, ink=255, taper=True, closed=False, wob=0.25):
        p = np.asarray(pts, np.float32)
        if closed:
            p = np.vstack([p, p[:1]])
        seg = np.hypot(*(p[1:] - p[:-1]).T)
        L = float(seg.sum())
        if L < 1e-6:
            return
        n = max(2, int(L / 0.35))
        cum = np.concatenate([[0], np.cumsum(seg)])
        t = np.linspace(0, L, n)
        x = np.interp(t, cum, p[:, 0])
        y = np.interp(t, cum, p[:, 1])
        dx, dy = hand(x * 4 + self.seed * 13, y * 4 + self.seed * 7, wob, self.seed)
        u = t / L
        prof = 0.88 + 0.12 * np.sin(u * math.pi * 2.0 + self.seed)
        if taper and not closed:
            prof *= 0.55 + 0.45 * smooth(np.minimum(u, 1 - u) * L, 0.0, 3.0)
        k = self.k
        for xi, yi, ri in zip((x + dx) * k, (y + dy) * k, prof * w * 0.5 * k):
            self.d.ellipse((xi - ri, yi - ri, xi + ri, yi + ri), fill=ink)

    def fill(self, pts, ink=255):
        k = self.k
        self.d.polygon([(x * k, y * k) for x, y in pts], fill=ink)

    def disc(self, cx, cy, r, ink=255):
        k = self.k
        self.d.ellipse(((cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k), fill=ink)

    def arc(self, cx, cy, r, a0, a1, w=3.4, ink=255, ry=None, taper=True):
        t = np.linspace(math.radians(a0), math.radians(a1), max(8, int(abs(a1 - a0) / 3)))
        ry = r if ry is None else ry
        self.stroke(list(zip(cx + r * np.cos(t), cy + ry * np.sin(t))), w, ink, taper)

    def mask(self):
        return np.asarray(self.img.reduce(self.k), np.float32) / 255.0


def _house(p, x0, x1, base, wall, apex_y, w=3.2, knock=False):
    ax = (x0 + x1) / 2
    outline = [(x0, base), (x0, wall), (ax, apex_y), (x1, wall), (x1, base)]
    if knock:
        p.fill(outline + [(x1, base + 2), (x0, base + 2)], ink=0)
    p.stroke([(x0 - 2.5, wall + 2.2), (ax, apex_y), (x1 + 2.5, wall + 2.2)], w, taper=True)   # eaves overhang
    p.stroke([(x0, wall + 1.0), (x0, base)], w * 0.9, taper=False)
    p.stroke([(x1, wall + 1.0), (x1, base)], w * 0.9, taper=False)


def _cairn(p, cx, base, top, half, w=3.2):
    """A dry-stone cone in courses."""
    hgt = base - top
    outline = [(cx - half, base), (cx - half * 0.42, top + hgt * 0.18), (cx, top), (cx + half * 0.42, top + hgt * 0.18),
               (cx + half, base)]
    p.stroke(outline, w, taper=True)
    p.stroke([(cx - half - 3, base), (cx + half + 3, base)], w * 0.9, taper=True)
    for k, f in enumerate((0.30, 0.55, 0.78)):
        yy = top + hgt * f
        hw = half * (0.42 + 0.58 * (f - 0.18) / 0.82) - 1.2
        p.stroke([(cx - hw, yy), (cx, yy + 1.2), (cx + hw, yy)], w * 0.55, taper=True)
        for j in range(-2, 3):
            xx = cx + j * hw * 0.42 + (k % 2) * hw * 0.2
            if abs(xx - cx) < hw - 1.5:
                y_next = top + hgt * (f + 0.23 if f < 0.78 else 1.0)
                p.stroke([(xx, yy + 1.2), (xx, min(y_next, base) - 1.0)], w * 0.42, taper=False)


def _flame(p, cx, base, hgt, half, solid=True, w=3.0):
    pts = []
    for t in np.linspace(0, 1, 40):
        y = base - hgt * t
        r = half * math.sin(math.pi * (t ** 0.75)) * (1 - 0.15 * t)
        pts.append((cx + r + 1.2 * math.sin(t * 5), y))
    left = []
    for t in np.linspace(1, 0, 40):
        y = base - hgt * t * 0.95
        r = half * math.sin(math.pi * (t ** 0.8)) * 0.95
        left.append((cx - r - 1.0 * math.sin(t * 4), y))
    shape = pts + left
    if solid:
        p.fill(shape)
        p.stroke(shape, 1.6, closed=True, taper=False)
        inner = [(cx + (x - cx) * 0.4, base - (base - y) * 0.55) for x, y in shape]
        p.fill(inner, ink=0)
    else:
        p.stroke(shape, w, closed=True, taper=False)


def _tent(p, cx, base, apex, half, w=3.2, pole=True):
    p.stroke([(cx - half, base), (cx, apex), (cx + half, base)], w, taper=True)
    p.stroke([(cx - half - 2, base), (cx + half + 2, base)], w * 0.85, taper=True)
    p.stroke([(cx, apex + 4), (cx + half * 0.28, base)], w * 0.6, taper=True)          # the door flap
    if pole:
        p.stroke([(cx, apex), (cx, apex - 14)], w * 0.9, taper=False)
        p.fill([(cx + 0.8, apex - 14), (cx + 10, apex - 11.5), (cx + 0.8, apex - 8.5)])  # a pennant


def _eye(p, cx, cy, half, ht, w=3.2, pupil=4.2):
    t = np.linspace(0, math.pi, 30)
    top = [(cx - half * math.cos(a), cy - ht * math.sin(a)) for a in t]
    bot = [(cx + half * math.cos(a), cy + ht * math.sin(a) * 0.85) for a in t]
    p.stroke(top, w, taper=True)
    p.stroke(bot, w * 0.85, taper=True)
    p.disc(cx, cy - ht * 0.05, pupil)                           # round pupil, always


def _knot(p, cx, cy, s, w=3.0):
    """A trefoil knot drawn as one line with over-under gaps."""
    t = np.linspace(0, 2 * math.pi, 300)
    x = cx + s * (np.sin(t) + 2 * np.sin(2 * t)) / 3.0
    y = cy + s * (np.cos(t) - 2 * np.cos(2 * t)) / 3.0 + s * 0.1
    pts = list(zip(x, y))
    p.stroke(pts, w, taper=False, wob=0.1)
    # the over-strands: re-ink three short spans with a knocked-out halo so the crossings read
    for c in (0.0, 2 * math.pi / 3, 4 * math.pi / 3):
        idx = (np.abs(((t - (c + 0.52)) + math.pi) % (2 * math.pi) - math.pi) < 0.22)
        seg = [pts[i] for i in np.nonzero(idx)[0]]
        if len(seg) > 2:
            p.stroke(seg, w + 3.0, ink=0, taper=False, wob=0.1)
            p.stroke(seg, w, taper=False, wob=0.1)


def _question(p, cx, cy, s, w=3.6):
    t = np.linspace(math.radians(200), math.radians(400), 40)
    hook = [(cx + s * 0.55 * math.cos(a), cy - s * 0.42 + s * 0.45 * math.sin(a)) for a in t]
    hook += [(cx + s * 0.05, cy + s * 0.10), (cx, cy + s * 0.32)]
    p.stroke(hook, w, taper=True)
    p.disc(cx, cy + s * 0.62, w * 0.62)


def _arch(p, cx, base, top, half, w=3.2):
    r = half
    t = np.linspace(math.pi, 2 * math.pi, 40)
    spring = top + r
    pts = [(cx - half, base)] + [(cx + r * math.cos(a), spring + r * math.sin(a)) for a in t] + [(cx + half, base)]
    p.stroke(pts, w, taper=True)


def _ring_dashed(p, cx, cy, r, n, w=3.2, duty=0.55):
    for i in range(n):
        a0 = i * 360.0 / n
        p.arc(cx, cy, r, a0, a0 + 360.0 / n * duty, w, taper=True)


def _chevron_ring(p, cx, cy, r, w=3.2):
    p.arc(cx, cy, r, 0, 360, w * 0.8, taper=False)
    for i in range(4):
        a = i * math.pi / 2 - math.pi / 2                     # wide, flat Vs at the cardinals, pointing in
        c, s = math.cos(a), math.sin(a)
        e = (-s, c)
        tip = (cx + c * (r + 4.0), cy + s * (r + 4.0))
        back = r + 9.0
        pts = [(cx + c * back + e[0] * 9.0, cy + s * back + e[1] * 9.0), tip, (cx + c * back - e[0] * 9.0, cy + s * back - e[1] * 9.0)]
        p.stroke(pts, w, taper=True)


ICON_ORDER = [
    "chart.settlement", "chart.cairn", "chart.cairn_lit", "chart.stone", "chart.viewpoint", "chart.lair",
    "chart.lair_story", "chart.landmark", "chart.camp_unknown", "chart.camp", "chart.camp_disrupted",
    "chart.objective", "chart.search", "chart.track",
    "pin.stone", "pin.eye", "pin.knot", "pin.flame", "pin.tree", "pin.wave", "pin.question", "pin.cross",
    "legend.story", "legend.places", "legend.hunters", "legend.trail", "legend.pins", "legend.grid",
    "legend.ink", "legend.eagle",
]


def draw_icon(name, seed):
    p = IconPen(seed)
    if name == "chart.settlement":                          # three roofs
        _house(p, 7, 25, 54, 41, 29)
        _house(p, 39, 57, 54, 41, 29)
        _house(p, 20, 44, 55, 36, 18, knock=True)
        p.fill([(29.5, 55), (29.5, 46), (34.5, 46), (34.5, 55)])
    elif name in ("chart.cairn", "chart.cairn_lit"):
        if name == "chart.cairn":
            _cairn(p, 32, 55, 12, 21)
        else:
            _cairn(p, 32, 57, 27, 18)
            p.stroke([(25, 27), (39, 27)], 2.4)                   # the fire-basket's rim
            _flame(p, 32, 25, 22, 8.5)
    elif name == "chart.stone":                            # a keyhole (picture) stone
        t = np.linspace(math.radians(160), math.radians(380), 50)
        head = [(32 + 15 * math.cos(a), 24 + 15 * math.sin(a)) for a in t]
        outline = [(22, 57)] + [(19.5, 40), (21, 34)] + head + [(43, 34), (44.5, 40), (42, 57)]
        p.stroke(outline, 3.3, taper=True)
        p.stroke([(17, 57), (47, 57)], 3.0)
        p.stroke([(22.5, 34.5), (41.5, 34.5)], 2.0)
        p.arc(32, 22, 6.5, 0, 300, 2.0, taper=True)              # a carved whorl in the head
        p.stroke([(27, 44), (37, 44)], 1.8)
        p.stroke([(26, 50), (38, 50)], 1.8)
    elif name == "chart.viewpoint":                        # an eye on a crag
        crag = [(6, 58), (15, 45), (20, 48), (28, 34), (33, 39), (38, 31), (45, 42), (50, 40), (58, 58)]
        p.stroke(crag, 3.3, taper=True)
        p.stroke([(4, 58), (60, 58)], 2.6)
        p.stroke([(28, 34), (30, 46)], 1.6)
        p.stroke([(38, 31), (41, 44)], 1.6)
        _eye(p, 32, 15, 14, 7.5, 3.0, 3.6)
    elif name in ("chart.lair", "chart.lair_story"):       # a knot in an arch
        _arch(p, 32, 57, 10, 21)
        p.stroke([(6, 57), (58, 57)], 2.8)
        if name == "chart.lair_story":
            _arch(p, 32, 57, 4, 27, 2.2)
            p.fill([(32, 0.5), (36, 5), (32, 9.5), (28, 5)])
        _knot(p, 32, 40, 11, 2.8)
    elif name == "chart.landmark":                         # a tidal stack
        stack = [(23, 50), (24.5, 34), (27, 22), (29, 13), (35, 11), (38, 19), (39, 31), (42, 50)]
        p.stroke(stack, 3.3, taper=True)
        p.stroke([(26, 28), (36, 27)], 1.7)
        p.stroke([(25, 38), (39, 37.5)], 1.7)
        for yb, amp in ((52.5, 2.2), (58.5, 1.8)):
            xs = np.linspace(6, 58, 60)
            p.stroke(list(zip(xs, yb + amp * np.sin(xs * 0.55))), 2.4, taper=True)
    elif name == "chart.camp_unknown":
        _question(p, 32, 30, 30, 4.0)
    elif name in ("chart.camp", "chart.camp_disrupted"):
        _tent(p, 31, 56, 24, 21)
        if name == "chart.camp_disrupted":
            p.stroke([(7, 61), (57, 5)], 9.5, ink=0, taper=False)
            p.stroke([(8, 60), (56, 6)], 4.2, taper=True)
    elif name == "chart.objective":
        p.arc(32, 32, 22, -90, 270, 4.2, taper=False)
    elif name == "chart.search":
        _ring_dashed(p, 32, 32, 23, 12, 3.4)
    elif name == "chart.track":
        _chevron_ring(p, 32, 32, 14, 3.2)
    elif name == "pin.stone":                              # a standing stone
        t = np.linspace(math.radians(180), math.radians(360), 30)
        shape = [(20, 58)] + [(32 + 12 * math.cos(a), 18 + 12 * math.sin(a) * 1.1) for a in t] + [(45, 58)]
        p.fill(shape)
        p.stroke(shape, 2.2, closed=True, taper=False)
        p.stroke([(14, 59), (51, 59)], 3.0)
        p.stroke([(27, 26), (37, 26)], 1.8, ink=0)
        p.stroke([(26, 36), (38, 36)], 1.8, ink=0)
    elif name == "pin.eye":
        _eye(p, 32, 33, 24, 13, 4.2, 7.0)
    elif name == "pin.knot":
        _knot(p, 32, 31, 25, 4.4)
    elif name == "pin.flame":
        _flame(p, 32, 58, 52, 15)
    elif name == "pin.tree":
        p.stroke([(32, 60), (32, 34)], 4.6, taper=False)
        crown = []
        for i, a in enumerate(np.linspace(0, 2 * math.pi, 60)):
            rr = 18 + 2.4 * math.sin(a * 6)
            crown.append((32 + rr * math.cos(a), 25 + rr * 0.85 * math.sin(a)))
        p.fill(crown)
        p.stroke([(32, 42), (24, 33)], 2.0, ink=0)
        p.stroke([(32, 38), (40, 29)], 2.0, ink=0)
        p.stroke([(22, 60), (42, 60)], 3.0)
    elif name == "pin.wave":
        for yb in (24, 42):
            t = np.linspace(0, 1, 60)
            xs = 6 + 52 * t
            ys = yb + 6 * np.sin(t * 2 * math.pi * 1.5)
            p.stroke(list(zip(xs, ys)), 4.4, taper=True)
            p.arc(xs[14] + 3.5, ys[14] - 0.5, 3.5, 180, 450, 3.0)     # a curl on the first crest
    elif name == "pin.question":
        _question(p, 32, 28, 34, 6.0)
    elif name == "pin.cross":
        p.stroke([(12, 12), (52, 52)], 6.4, taper=True)
        p.stroke([(52, 12), (12, 52)], 6.4, taper=True)
    elif name == "legend.story":
        p.arc(32, 32, 20, -90, 270, 3.6, taper=False)
        p.disc(32, 32, 6.5)
    elif name == "legend.places":
        _house(p, 6, 28, 54, 38, 22)
        _cairn(p, 45, 54, 26, 13, 2.8)
    elif name == "legend.hunters":
        _tent(p, 32, 44, 14, 18, pole=False)
        for k in range(6):
            x = 6 + k * 9
            p.stroke([(x, 58), (x + 7, 50)], 2.4, taper=True)
    elif name == "legend.trail":
        t = np.linspace(0, 1, 120)
        xs = 8 + 44 * t
        ys = 54 - 40 * t + 8 * np.sin(t * math.pi * 2)
        for k in range(0, 120, 20):
            p.stroke(list(zip(xs[k:k + 11], ys[k:k + 11])), 3.4, taper=True)
        p.disc(xs[-1] + 2, ys[-1] - 1.5, 4.5)
    elif name == "legend.pins":
        p.arc(32, 17, 9, 0, 360, 3.6, taper=False)
        p.fill([(28.5, 26), (35.5, 26), (32, 60)])
        p.stroke([(20, 60), (44, 60)], 2.6)
    elif name == "legend.grid":
        for k in range(4):
            v = 10 + k * 14.67
            p.stroke([(v, 10), (v, 54)], 2.6 if k in (0, 3) else 1.8, taper=False)
            p.stroke([(10, v), (54, v)], 2.6 if k in (0, 3) else 1.8, taper=False)
    elif name == "legend.ink":                             # a quill
        t = np.linspace(0, 1, 60)
        sx, sy = 10 + 44 * t, 56 - 50 * t - 6 * np.sin(t * math.pi)
        p.stroke(list(zip(sx, sy)), 2.6, taper=True)
        for k in range(10, 56, 4):
            x, y = sx[k], sy[k]
            ln = 11 * math.sin(math.pi * (k - 8) / 52)
            p.stroke([(x, y), (x + ln * 0.55, y + ln * 0.80)], 1.7, taper=True)
        p.fill([(7, 60), (12.5, 53), (14.5, 55.5)])
    elif name == "legend.eagle":                           # a soaring bird over a ridge
        wing = [(4, 24), (14, 17), (24, 18), (31, 25), (32, 27), (33, 25), (40, 18), (50, 17), (60, 24),
                (50, 21), (41, 23), (34, 30), (32, 33), (30, 30), (23, 23), (14, 21)]
        p.fill(wing)
        p.stroke(wing, 1.4, closed=True, taper=False)
        p.stroke([(4, 57), (16, 46), (22, 50), (32, 40), (42, 50), (48, 45), (60, 57)], 3.0, taper=True)
    else:
        raise ValueError(name)
    return p.mask()


def make_icons():
    W, H, C = 1024, 512, 64
    cols = W // C
    sheet = np.zeros((H, W), np.float32)
    cells = {}
    row_of = {"chart": 0, "pin": 1, "legend": 2}
    used = {0: 0, 1: 0, 2: 0}
    for i, name in enumerate(ICON_ORDER):
        r = row_of[name.split(".")[0]]
        c = used[r]
        if c >= cols:
            r += 3
            c = used.setdefault(r, 0)
        used[r] = c + 1
        m = draw_icon(name, seed=i + 1)
        sheet[r * C:(r + 1) * C, c * C:(c + 1) * C] = m
        cells[name] = [c, r, 1, 1]
    a = (np.clip(sheet, 0, 1) * 255 + 0.5).astype(np.uint8)
    img = Image.new("RGBA", (W, H), (255, 255, 255, 0))
    img.putalpha(Image.fromarray(a, "L"))
    doc = {"cell": C, "size": [W, H], "cells": dict(sorted(cells.items())), "labels": {},
           "notes": "Mor's chart glyphs, ink-drawn, white on transparent, 1x1 cells (64 px); tinted by the "
                    "chart (Ink/Woad/Madder/Ochre on the Ink sheet, Frost on Eagle). No bola, dart, ballista, "
                    "cave or treasure icons. Eye pupils are round."}
    return img, doc


# ================================================================================================
# Preview sheet
# ================================================================================================

def make_preview(ink, charcoal, blank, hatch, icons, world, R, path):
    """The four images, the hatch and icon strips, and a 1:1 crop of Varðvík (around web x 0, z -2050)."""
    pad = 24
    Wd = pad * 4 + 1024 * 2 + 640
    Hd = pad * 4 + 1024 + 760
    sheet = Image.new("RGB", (Wd, Hd), (24, 22, 20))
    dr = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(FONT_LATIN, 22)

    def tag(x, y, s):
        dr.text((x, y - 24), s, fill=(220, 210, 190), font=font)

    x = pad
    if ink is not None:
        sheet.paste(ink.resize((1024, 1024), Image.LANCZOS), (x, pad + 24))
        tag(x, pad + 24, "Map_Ink (1/4)")
    x += 1024 + pad
    if charcoal is not None:
        sheet.paste(charcoal.resize((1024, 1024), Image.LANCZOS), (x, pad + 24))
        tag(x, pad + 24, "Map_Charcoal (1/2)")
    x += 1024 + pad
    if blank is not None:
        sheet.paste(blank.resize((512, 512), Image.LANCZOS), (x, pad + 24))
        tag(x, pad + 24, "Map_Blank (1/2)")
    if hatch is not None:
        vel = Image.new("RGBA", (96 * 5, 32 * 5), (233, 221, 195, 255))
        tint = Image.new("RGBA", (96, 32), (156, 59, 42, 255))
        tint.putalpha(hatch.getchannel("A"))
        vel.alpha_composite(tint.resize((96 * 5, 32 * 5), Image.NEAREST))
        sheet.paste(vel.convert("RGB"), (x, pad + 24 + 512 + 40))
        tag(x, pad + 24 + 512 + 40, "Hatch x5 (MadderInk)")
        tiled = Image.new("RGBA", (480, 160), (233, 221, 195, 255))
        for k in range(3):
            tile = tint.crop((32 * k, 0, 32 * k + 32, 32))
            for ty in range(0, 160, 32):
                for tx in range(0, 160, 32):
                    tiled.alpha_composite(tile, (k * 160 + tx, ty))
        sheet.paste(tiled.convert("RGB"), (x, pad + 24 + 512 + 40 + 160 + 36))
        tag(x, pad + 24 + 512 + 40 + 160 + 36, "Hatch tiled 1:1")
    y2 = pad * 2 + 1024 + 24
    if ink is not None:
        cxp, cyp = world.uv_px(0.0, -2050.0, R)
        half = 320
        crop = ink.crop((int(cxp) - half, int(cyp) - half, int(cxp) + half, int(cyp) + half))
        sheet.paste(crop, (pad, y2 + 24))
        tag(pad, y2 + 24, "Varðvík 1:1 (web x -800..800, z -2700..-1400 in the box)")
        x0, z0 = world.uv_px(-800.0, -2700.0, R)
        x1, z1 = world.uv_px(800.0, -1400.0, R)
        ox, oy = pad - (int(cxp) - half), y2 + 24 - (int(cyp) - half)
        dr.rectangle((x0 + ox, z0 + oy, x1 + ox, z1 + oy), outline=(200, 60, 40), width=1)
    if icons is not None:
        bg = Image.new("RGBA", icons.size, (233, 221, 195, 255))
        tint = Image.new("RGBA", icons.size, (42, 34, 25, 255))
        tint.putalpha(icons.getchannel("A"))
        bg.alpha_composite(tint)
        g = ImageDraw.Draw(bg)
        for k in range(1, 16):
            g.line((k * 64, 0, k * 64, 512), fill=(200, 186, 160, 255))
        for k in range(1, 8):
            g.line((0, k * 64, 1024, k * 64), fill=(200, 186, 160, 255))
        bg.alpha_composite(tint)
        sheet.paste(bg.crop((0, 0, 1024, 192)).convert("RGB"), (pad * 2 + 640, y2 + 24))
        tag(pad * 2 + 640, y2 + 24, "ChartIcons (Ink on vellum)")
        dark = Image.new("RGBA", (1024, 192), (5, 8, 12, 255))
        fr = Image.new("RGBA", (1024, 192), (237, 242, 245, 255))
        fr.putalpha(icons.getchannel("A").crop((0, 0, 1024, 192)))
        dark.alpha_composite(fr)
        sheet.paste(dark.convert("RGB"), (pad * 2 + 640, y2 + 24 + 192 + 36))
        tag(pad * 2 + 640, y2 + 24 + 192 + 36, "ChartIcons (Frost on Night, Eagle)")
        small = bg.crop((0, 0, 1024, 192)).resize((512, 96), Image.LANCZOS)
        sheet.paste(small.convert("RGB"), (pad * 2 + 640, y2 + 24 + 384 + 72))
        tag(pad * 2 + 640, y2 + 24 + 384 + 72, "ChartIcons at 32 px")
    if charcoal is not None:
        cxp, cyp = world.uv_px(0.0, -2050.0, charcoal.size[0])
        half = 160
        crop = charcoal.crop((int(cxp) - half, int(cyp) - half, int(cxp) + half, int(cyp) + half))
        sheet.paste(crop.resize((320, 320), Image.NEAREST), (pad * 3 + 640 + 1024 + 24, y2 + 24 + 384 + 72))
        tag(pad * 3 + 640 + 1024 + 24, y2 + 24 + 384 + 72, "Charcoal 1:1, same place")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sheet.save(path, optimize=True)
    return sheet.size


# ================================================================================================

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--res", type=int, default=4096, help="the ink sheet's side (charcoal = res/2, blank = res/4)")
    ap.add_argument("--labels", choices=("runic", "both", "none"), default="none")   # (round 1: SYS_UI §8.1 "no runes" won)
    ap.add_argument("--only", default="ink,charcoal,blank,hatch,icons")
    ap.add_argument("--world", default=os.path.join(WDIR, "World.json"))
    ap.add_argument("--no-preview", action="store_true")
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    bad = only - {"ink", "charcoal", "blank", "hatch", "icons"}
    if bad:
        ap.error("unknown --only parts: " + ", ".join(sorted(bad)))
    R = args.res
    if R % 4 or R < 512:
        ap.error("--res must be a multiple of 4 and >= 512")
    # A test resolution or a press bake never overwrites the game's sheets.
    press = R != 4096 or args.labels == "both"
    out_dir = PREVIEW if press else UI
    os.makedirs(out_dir, exist_ok=True)
    tag = "" if not press else ("_press" if args.labels == "both" else "")
    T = time.time()
    world = World(args.world)
    report = []
    ink_img = charcoal_img = blank_img = hatch_img = icons_img = None
    meta = None

    if only & {"ink", "charcoal", "blank"}:
        t = time.time()
        vell = vellum(R)
        print(f"vellum {R}: {time.time() - t:.1f}s")
        h = None
        if only & {"ink", "charcoal"}:
            t = time.time()
            h = world.heights(R)
            print(f"heights {R} (memmap {os.path.basename(world.hpath)}): {time.time() - t:.1f}s, "
                  f"{h.min():.0f}..{h.max():.0f} m")
        if "ink" in only:
            t = time.time()
            ice, water = world.masks(R)
            img, meta = make_ink(world, R, args.labels, vell, h, ice, water)
            del ice, water
            path = os.path.join(out_dir, f"Map_Ink_{R}{tag}.jpg")
            size, q = save_jpg(img, path, 88, 4 * 1024 * 1024)
            ink_img = Image.open(path)
            report.append((path, size, time.time() - t))
            del img
        if "charcoal" in only:
            t = time.time()
            Rc = R // 2
            img = make_charcoal(world, Rc, block_mean(vell, 2), block_mean(h, 2))
            path = os.path.join(out_dir, f"Map_Charcoal_{Rc}.jpg")
            size, q = save_jpg(img, path, 88, int(1.5 * 1024 * 1024))
            charcoal_img = Image.open(path)
            report.append((path, size, time.time() - t))
            del img
        if "blank" in only:
            t = time.time()
            img = make_blank(block_mean(vell, 4))
            path = os.path.join(out_dir, f"Map_Blank_{R // 4}.png")
            blank_img = Image.fromarray(np.clip(img * 255 + 0.5, 0, 255).astype(np.uint8), "RGB")
            blank_img.save(path, optimize=True)
            report.append((path, os.path.getsize(path), time.time() - t))
        del vell, h
    if "hatch" in only:
        t = time.time()
        hatch_img = make_hatch()
        path = os.path.join(out_dir, "Hatch.png")
        hatch_img.save(path, optimize=True)
        report.append((path, os.path.getsize(path), time.time() - t))
    if "icons" in only:
        t = time.time()
        icons_img, doc = make_icons()
        old = os.path.join(UI, "ChartIcons.json")
        if meta is None and os.path.exists(old):
            try:
                meta = json.load(open(old, encoding="utf-8")).get("inkSheet")
            except (OSError, ValueError):
                meta = None
        if meta is not None:
            doc["inkSheet"] = meta
        path = os.path.join(out_dir, "ChartIcons.png")
        icons_img.save(path, optimize=True)
        jpath = os.path.join(out_dir, "ChartIcons.json")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
            f.write("\n")
        report.append((path, os.path.getsize(path), time.time() - t))
        report.append((jpath, os.path.getsize(jpath), 0.0))
    elif "ink" in only and meta is not None and not press:
        # the ink sheet moved (the rose, the captions): keep ChartIcons.json's sheet metadata in step
        jpath = os.path.join(UI, "ChartIcons.json")
        if os.path.exists(jpath):
            doc = json.load(open(jpath, encoding="utf-8"))
            doc["inkSheet"] = meta
            with open(jpath, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=1)
                f.write("\n")
    if not args.no_preview:
        load = lambda n: Image.open(os.path.join(out_dir, n)).convert("RGB") if os.path.exists(os.path.join(out_dir, n)) else None
        loada = lambda n: Image.open(os.path.join(out_dir, n)).convert("RGBA") if os.path.exists(os.path.join(out_dir, n)) else None
        ink_p = ink_img.convert("RGB") if ink_img else load(f"Map_Ink_{R}{tag}.jpg")
        ch_p = charcoal_img.convert("RGB") if charcoal_img else load(f"Map_Charcoal_{R // 2}.jpg")
        bl_p = blank_img if blank_img else load(f"Map_Blank_{R // 4}.png")
        ha_p = hatch_img if hatch_img else loada("Hatch.png")
        ic_p = icons_img if icons_img else loada("ChartIcons.png")
        ppath = os.path.join(PREVIEW, "ink_sheet.png")
        make_preview(ink_p, ch_p, bl_p, ha_p, ic_p, world, ink_p.size[0] if ink_p else R, ppath)
        print("preview", os.path.relpath(ppath, ROOT))
    for path, size, dt in report:
        print(f"wrote {os.path.relpath(path, ROOT)}  {size / 1024:.0f} KB  {dt:.1f}s")
    print(f"total {time.time() - T:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

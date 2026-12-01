#!/usr/bin/env python3
"""ui_art_m1c.py - the M1C interface art, drawn procedurally (white on transparent; tinted in game).

    Content/UI/Glyphs.png + .json   1024x512 input-glyph atlas, 64 px cells (IMPL_M1C §9.6)
    Content/UI/Icons.png + .json    1024x1024 icon atlas; every icon is a 2x2 cell (128 px)
    Content/UI/RopeEdge.png         1024x1024 laid three-strand rope round the frame (Taken card)
    Content/UI/Keyhole.png          300x420 Gotland picture-stone silhouette (chapter-card mask)
    Content/UI/Beast.png            2048x256 Urnes ribbon beast: one long S, an interlaced tail
    Content/UI/KnotDraw.png         2048x256 eight frames of the triquetra drawn stroke by stroke

Rules (SYS_UI §1.2): historical North Atlantic ornament redrawn from scratch; generic shapes for
pad and mouse glyphs (no platform logos); no weapons, nets, bolas or darts among the icons; runes
never appear here (they are only ever real transliterations, set in Noto Sans Runic).

How it is drawn: everything is rendered at 4x (SS) as an alpha mask and reduced with a box
filter, which gives exact coverage anti-aliasing and no ringing on hairlines (Lanczos halos read
as dirty edges once the game tints the art). RGB is white everywhere, transparent pixels too, so
bilinear filtering in game never pulls a dark fringe into the tint.

Stroke weights are tokens (STROKE_*) so every glyph and icon shares one pen. Interlace (the knot
frames, the beast, the chain link) uses the depth-ordered weave of ui_art.py: a strand that
passes over another cuts a gap in it; KnotDraw imports ui_art's zweave/trefoil directly, the
beast uses a distance-field version of the same idea so its ribbon can swell and taper.

Atlas JSON (read by UDragonUIAssets::LoadAtlas):
    { "cell": 64, "size": [W, H], "cells": { "<name>": [col, row, wCells, hCells] },
      "labels": { "<keycap>": [x0, y0, x1, y1] } }
wCells may be fractional (the 1.5u keycap is 1.5 cells wide inside a 2-cell slot); label rects
are in the keycap's own pixels at 64 px per cell.

    python3 Tools/WorldBake/ui_art_m1c.py [--only glyphs,icons,rope,keyhole,beast,knotdraw]
"""
import argparse
import importlib.util
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "Content", "UI")
FONT_COND = os.path.join(OUT, "Fonts", "BarlowCondensed-SemiBold.ttf")
SS = 4

# ui_art.py is imported by path (it is a script, not a package) so its weave and trefoil stay the
# one definition of the knot: KnotDraw's last frame must be the same knot as Knot.png.
_spec = importlib.util.spec_from_file_location("ui_art", os.path.join(HERE, "ui_art.py"))
ui_art = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui_art)

# --- pen tokens (final pixels at 64 px per cell) ----------------------------------------------
STROKE_GLYPH = 3.6      # outlines of keycaps, sticks, the d-pad
STROKE_KNOCK = 3.4      # symbols knocked out of filled buttons
STROKE_ICON = 3.6       # icons (drawn at 128 px, so 7.2 there)
STROKE_HAIR = 2.2


# ================================================================================================
# A tiny vector pen over a supersampled 8-bit mask
# ================================================================================================

class Pen:
    """Draws into an 'L' mask at SS x the given unit size. ink=255 paints, ink=0 knocks out."""

    def __init__(self, w, h, unit=1.0):
        self.k = SS * unit
        self.img = Image.new("L", (int(round(w * self.k)), int(round(h * self.k))), 0)
        self.d = ImageDraw.Draw(self.img)

    def P(self, x, y):
        return (x * self.k, y * self.k)

    def circle(self, cx, cy, r, ink=255):
        k = self.k
        self.d.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=ink)

    def ring(self, cx, cy, r, w, ink=255):
        self.circle(cx, cy, r + w / 2, ink)
        self.circle(cx, cy, r - w / 2, 255 - ink if ink in (0, 255) else 0)

    def ring_over(self, cx, cy, r, w, ink=255):
        """A ring that does not erase what is inside it."""
        k = self.k
        self.d.ellipse([(cx - r - w / 2) * k, (cy - r - w / 2) * k, (cx + r + w / 2) * k, (cy + r + w / 2) * k],
                       outline=ink, width=max(1, int(round(w * k))))

    def arc(self, cx, cy, r, a0, a1, w, ink=255, n=90):
        pts = [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in np.linspace(math.radians(a0), math.radians(a1), n)]
        self.line(pts, w, ink)

    def rrect(self, x0, y0, x1, y1, rad, ink=255):
        k = self.k
        self.d.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=rad * k, fill=ink)

    def rrect_stroke(self, x0, y0, x1, y1, rad, w, ink=255):
        self.rrect(x0, y0, x1, y1, rad, ink)
        self.rrect(x0 + w, y0 + w, x1 - w, y1 - w, max(0.0, rad - w), 255 - ink)

    def poly(self, pts, ink=255):
        self.d.polygon([self.P(x, y) for x, y in pts], fill=ink)

    def line(self, pts, w, ink=255, closed=False, caps=True):
        """A polyline as quads with round joins and caps. PIL's own wide lines notch and wobble at
        4x on curves; quads plus a disc per vertex give a clean, even pen."""
        k = self.k
        pts = [self.P(x, y) for x, y in pts]
        if closed:
            pts = pts + [pts[0]]
        r = w * k / 2
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            dx, dy = bx - ax, by - ay
            L = math.hypot(dx, dy)
            if L < 1e-6:
                continue
            nx, ny = -dy / L * r, dx / L * r
            self.d.polygon([(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)], fill=ink)
        joints = pts if (caps or closed) else pts[1:-1]
        for (x, y) in joints:
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=ink)

    def arr(self):
        return np.asarray(self.img, dtype=np.float32) / 255.0

    def set_arr(self, a):
        self.img = Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), "L")
        self.d = ImageDraw.Draw(self.img)

    def text(self, s, cx, cy, px, ink=255, font=FONT_COND, track=0.0):
        """Text centred on its ink box (not on the font's line box), so caps sit optically centred."""
        f = ImageFont.truetype(font, int(round(px * self.k)))
        if track == 0.0:
            x0, y0, x1, y1 = self.d.textbbox((0, 0), s, font=f)
            self.d.text((cx * self.k - (x0 + x1) / 2, cy * self.k - (y0 + y1) / 2), s, font=f, fill=ink)
            return
        # Tracked: lay the letters out one by one.
        widths = [self.d.textlength(ch, font=f) for ch in s]
        gap = track * px * self.k
        total = sum(widths) + gap * (len(s) - 1)
        x0, y0, x1, y1 = self.d.textbbox((0, 0), s, font=f)
        x = cx * self.k - total / 2
        y = cy * self.k - (y0 + y1) / 2
        for ch, wd in zip(s, widths):
            self.d.text((x, y), ch, font=f, fill=ink)
            x += wd + gap

    def mask(self):
        """Box-reduced to final size, as float 0..1."""
        small = self.img.reduce(SS)
        return np.asarray(small, dtype=np.float32) / 255.0


def mask_to_rgba(m):
    a = (np.clip(m, 0, 1) * 255.0 + 0.5).astype(np.uint8)
    img = Image.new("RGBA", (m.shape[1], m.shape[0]), (255, 255, 255, 0))
    img.putalpha(Image.fromarray(a, "L"))
    return img


def dilate(a, px):
    """Dilates a supersampled mask by px final pixels (round kernel when scipy is present)."""
    n = int(round(px * SS))
    if n <= 0:
        return a
    try:
        from scipy import ndimage
        return (ndimage.distance_transform_edt(a < 0.5) <= n).astype(np.float32)
    except ImportError:
        img = Image.fromarray(((a > 0.5) * 255).astype(np.uint8), "L")
        from PIL import ImageFilter
        for _ in range(n):
            img = img.filter(ImageFilter.MaxFilter(3))
        return np.asarray(img, np.float32) / 255.0


def over(base, top, gap):
    """top laid over base with a gap cut round it (the carved over-under of ui_art.py)."""
    return np.maximum(base * (1.0 - dilate(top, gap)), top)


def clip_box(a, k, x0, y0, x1, y1):
    m = np.zeros_like(a)
    m[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)] = 1.0
    return a * m


def reduce_arr(a):
    img = Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), "L").reduce(SS)
    return np.asarray(img, np.float32) / 255.0


def write_png(img, name):
    path = os.path.join(OUT, name)
    img.save(path, optimize=True)
    print("wrote", name, img.size)


# ================================================================================================
# Glyphs (1024x512, 64 px cells)
# ================================================================================================

CELL = 64


def keycap(w_units):
    """A blank keycap: hairline body with a heavier lower lip (it reads as a key, not a box)."""
    W = w_units * CELL
    p = Pen(W, CELL)
    x0, y0, x1, y1 = 3.5, 6.0, W - 3.5, 58.0
    p.rrect(x0, y0, x1, y1, 10.0)
    # inner face: thinner at the top and sides, a 2.6x lip at the bottom
    p.rrect(x0 + STROKE_GLYPH, y0 + STROKE_GLYPH, x1 - STROKE_GLYPH, y1 - STROKE_GLYPH * 2.6, 7.0, 0)
    label = [x0 + STROKE_GLYPH + 4.0, y0 + STROKE_GLYPH + 2.0, x1 - STROKE_GLYPH - 4.0, y1 - STROKE_GLYPH * 2.6 - 1.0]
    return p.mask(), [round(v, 1) for v in label]


def face_letter(letter):
    p = Pen(CELL, CELL)
    p.circle(32, 32, 26.5)
    p.text(letter, 32, 32.4, 30, ink=0)
    return p.mask()


def face_shape(shape):
    p = Pen(CELL, CELL)
    p.circle(32, 32, 26.5)
    w = STROKE_KNOCK + 0.6
    if shape == "cross":
        s = 10.0
        p.line([(32 - s, 32 - s), (32 + s, 32 + s)], w, 0)
        p.line([(32 - s, 32 + s), (32 + s, 32 - s)], w, 0)
    elif shape == "circle":
        p.ring_over(32, 32, 11.5, w, 0)
    elif shape == "square":
        p.line([(22, 22), (42, 22), (42, 42), (22, 42)], w, 0, closed=True)
    elif shape == "triangle":
        r = 13.0
        pts = [(32 + r * math.cos(math.radians(a)), 33.5 + r * math.sin(math.radians(a))) for a in (-90, 30, 150)]
        p.line(pts, w, 0, closed=True)
    return p.mask()


def bumper(label, left):
    """Shoulder button: a flat lozenge with the outer top corner swept, label knocked out."""
    p = Pen(CELL, CELL)
    if left:
        pts = [(6, 44), (6, 30), (14, 20), (58, 20), (58, 44)]
    else:
        pts = [(6, 44), (6, 20), (50, 20), (58, 30), (58, 44)]
    p.poly(pts)
    # round every corner a little: re-stroke the outline with a round pen
    p.line(pts, 4.0, closed=True)
    p.text(label, 32, 32.3, 19, ink=0, track=0.06)
    return p.mask()


def trigger(label, left):
    """Trigger: taller, with a rounded top swept towards the outside."""
    p = Pen(CELL, CELL)
    # a quarter-ellipse sweeps the outer top corner; the inner side stays upright
    sweep = [(12 + 22 * (1 - math.cos(t)), 32 - 22 * math.sin(t)) for t in np.linspace(0, math.pi / 2, 24)]
    pts = [(12, 56)] + sweep + [(52, 10), (52, 56)]
    if not left:
        pts = [(64 - x, y) for x, y in pts]
    p.poly(pts)
    p.line(pts, 4.0, closed=True)
    p.text(label, 32, 38, 19, ink=0, track=0.06)
    return p.mask()


def stick(letter, click=False, with_arrows=True):
    p = Pen(CELL, CELL)
    if click:
        # pressed: a solid cap, a halo ring around it
        p.ring_over(32, 32, 26.0, STROKE_HAIR)
        p.circle(32, 32, 19.0)
        p.text(letter, 32, 32.4, 22 if len(letter) == 1 else 18, ink=0, track=0.04)
    else:
        p.ring_over(32, 32, 24.5, STROKE_GLYPH)
        p.circle(32, 32, 14.5)
        p.text(letter, 32, 32.4, 18, ink=0)
        if with_arrows:
            for a in (0, 90, 180, 270):
                c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
                tip = (32 + c * 29.5, 32 + s * 29.5)
                b1 = (32 + c * 25.5 - s * 3.6, 32 + s * 25.5 + c * 3.6)
                b2 = (32 + c * 25.5 + s * 3.6, 32 + s * 25.5 - c * 3.6)
                p.poly([tip, b1, b2])
    return p.mask()


def small_button(kind):
    p = Pen(CELL, CELL)
    w = STROKE_KNOCK - 0.4
    if kind == "view":
        p.circle(32, 32, 24.0)
        p.line([(21, 26), (35, 26), (35, 38), (21, 38)], w, 0, closed=True)
        p.line([(29, 22), (43, 22)], w, 0)
        p.line([(43, 22), (43, 32)], w, 0)
    elif kind == "menu":
        p.circle(32, 32, 24.0)
        for y in (24.5, 32, 39.5):
            p.line([(22, y), (42, y)], w, 0)
    elif kind == "create":
        p.rrect(20, 8, 44, 56, 12)
        p.line([(32, 44), (32, 22)], w, 0)
        p.line([(25, 29), (32, 21.5), (39, 29)], w, 0)
    elif kind == "options":
        p.rrect(20, 8, 44, 56, 12)
        for y in (24, 32, 40):
            p.line([(27, y), (37, y)], w, 0)
    elif kind == "touchpad":
        p.rrect_stroke(5, 14, 59, 50, 8, STROKE_GLYPH)
        p.circle(38, 30, 5.0)
        p.ring_over(38, 30, 10.0, STROKE_HAIR - 0.4)
    return p.mask()


def dpad(active, ps=False):
    p = Pen(CELL, CELL)
    arm, half = 25.0, 8.5
    dirs = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
    if not ps:
        # one plus-shaped outline, the active arm filled
        pts = [(32 - half, 32 - arm), (32 + half, 32 - arm), (32 + half, 32 - half), (32 + arm, 32 - half), (32 + arm, 32 + half),
               (32 + half, 32 + half), (32 + half, 32 + arm), (32 - half, 32 + arm), (32 - half, 32 + half), (32 - arm, 32 + half),
               (32 - arm, 32 - half), (32 - half, 32 - half)]
        p.line(pts, STROKE_GLYPH - 0.6, closed=True)
        dx, dy = dirs[active]
        if dx == 0:
            y0, y1 = (32 - arm, 32 - half) if dy < 0 else (32 + half, 32 + arm)
            p.rrect(32 - half, y0, 32 + half, y1, 1.5)
        else:
            x0, x1 = (32 - arm, 32 - half) if dx < 0 else (32 + half, 32 + arm)
            p.rrect(x0, 32 - half, x1, 32 + half, 1.5)
    else:
        # four separate keys, each pointed at its inner end, a clear gap in the middle
        for name, (dx, dy) in dirs.items():
            nx, ny = -dy, dx
            hw = 6.6
            pts = [(32 + dx * 13.0, 32 + dy * 13.0),
                   (32 + dx * 17.5 + nx * hw, 32 + dy * 17.5 + ny * hw),
                   (32 + dx * 29.0 + nx * hw, 32 + dy * 29.0 + ny * hw),
                   (32 + dx * 29.0 - nx * hw, 32 + dy * 29.0 - ny * hw),
                   (32 + dx * 17.5 - nx * hw, 32 + dy * 17.5 - ny * hw)]
            if name == active:
                p.poly(pts)
                p.line(pts, 1.6, closed=True)
            else:
                p.line(pts, STROKE_HAIR, closed=True)
    return p.mask()


def mouse(kind):
    p = Pen(CELL, CELL)
    small = kind in ("wheel_up", "wheel_down", "move")
    if small:
        x0, y0, x1, y1 = 21, 21, 43, 55
    else:
        x0, y0, x1, y1 = 16, 6, 48, 58
    cx = (x0 + x1) / 2
    w = STROKE_GLYPH - 0.4
    rad = (x1 - x0) / 2
    p.rrect_stroke(x0, y0, x1, y1, rad, w)
    split = y0 + (y1 - y0) * 0.42
    p.line([(x0 + w * 0.5, split), (x1 - w * 0.5, split)], w * 0.8)
    p.line([(cx, y0 + w * 0.5), (cx, split)], w * 0.8)
    if kind == "lmb":
        p.d.pieslice([x0 * SS, y0 * SS, x1 * SS, (y0 + 2 * rad) * SS], 180, 270, fill=255)
        p.rrect(x0, y0 + rad, cx, split, 0)
    elif kind == "rmb":
        p.d.pieslice([x0 * SS, y0 * SS, x1 * SS, (y0 + 2 * rad) * SS], 270, 360, fill=255)
        p.rrect(cx, y0 + rad, x1, split, 0)
    if kind in ("mmb", "wheel_up", "wheel_down"):
        ww = 5.5 if not small else 4.6
        wy0, wy1 = y0 + (y1 - y0) * 0.12, split + 2.0
        p.rrect(cx - ww / 2 - 1.5, wy0 - 1.5, cx + ww / 2 + 1.5, wy1 + 1.5, 4.0, 0)
        p.rrect(cx - ww / 2, wy0, cx + ww / 2, wy1, ww / 2)
    if kind == "wheel_up":
        p.poly([(32, 4), (24, 14), (40, 14)])
    elif kind == "wheel_down":
        p.poly([(32, 18), (24, 8), (40, 8)])
    elif kind == "move":
        for (tx, ty, bx1, by1, bx2, by2) in ((32, 4, 26.5, 12, 37.5, 12), (8, 38, 15, 32.5, 15, 43.5), (56, 38, 49, 32.5, 49, 43.5)):
            p.poly([(tx, ty), (bx1, by1), (bx2, by2)])
    return p.mask()


def modifier(kind):
    p = Pen(CELL, CELL)
    if kind == "hold":
        # a ring meant to sit around another glyph; the gap at 12 o'clock is where the fill starts
        p.arc(32, 32, 28.0, -84, 264, STROKE_HAIR + 0.4)
        p.poly([(32, 0.8), (36.5, 4), (32, 7.2)])
    elif kind == "double":
        p.text("×2", 32, 32, 38)
    elif kind == "alternate":
        p.poly([(6, 32), (24, 20), (24, 44)])
        p.poly([(58, 32), (40, 20), (40, 44)])
    return p.mask()


def build_glyphs():
    W, H = 1024, 512
    cols, rows = W // CELL, H // CELL
    atlas = np.zeros((H, W), np.float32)
    cells, labels = {}, {}
    taken = np.zeros((rows, cols), bool)

    def place(name, m, w_cells, slot_w=None):
        slot_w = slot_w or int(math.ceil(w_cells))
        for r in range(rows):
            for c in range(cols - slot_w + 1):
                if not taken[r, c:c + slot_w].any():
                    taken[r, c:c + slot_w] = True
                    atlas[r * CELL:(r + 1) * CELL, c * CELL:c * CELL + m.shape[1]] = m
                    cells[name] = [c, r, w_cells, 1]
                    return
        raise RuntimeError("glyph atlas full at " + name)

    # keyboard: blank caps, the label is set live (FDragonActions::KeyLabel)
    for name, u in (("key.1u", 1.0), ("key.1_5u", 1.5), ("key.2u", 2.0), ("key.space", 3.0)):
        m, lab = keycap(u)
        place(name, m, u)
        labels[name] = lab
    # mouse
    for k in ("lmb", "rmb", "mmb", "wheel_up", "wheel_down", "move"):
        place("mouse." + k, mouse(k), 1)
    # Xbox-style
    for k in "abxy":
        place("xbox." + k, face_letter(k.upper()), 1)
    place("xbox.lb", bumper("LB", True), 1)
    place("xbox.rb", bumper("RB", False), 1)
    place("xbox.lt", trigger("LT", True), 1)
    place("xbox.rt", trigger("RT", False), 1)
    place("xbox.ls_click", stick("L", click=True), 1)
    place("xbox.rs_click", stick("R", click=True), 1)
    place("xbox.view", small_button("view"), 1)
    place("xbox.menu", small_button("menu"), 1)
    # PlayStation-style
    for k in ("cross", "circle", "square", "triangle"):
        place("ps." + k, face_shape(k), 1)
    place("ps.l1", bumper("L1", True), 1)
    place("ps.r1", bumper("R1", False), 1)
    place("ps.l2", trigger("L2", True), 1)
    place("ps.r2", trigger("R2", False), 1)
    place("ps.l3", stick("L3", click=True), 1)
    place("ps.r3", stick("R3", click=True), 1)
    place("ps.create", small_button("create"), 1)
    place("ps.options", small_button("options"), 1)
    place("ps.touchpad", small_button("touchpad"), 1)
    for d in ("up", "down", "left", "right"):
        place("ps.dpad_" + d, dpad(d, ps=True), 1)
    # generic pad
    for d in ("up", "down", "left", "right"):
        place("pad.dpad_" + d, dpad(d), 1)
    place("pad.ls", stick("L"), 1)
    place("pad.rs", stick("R"), 1)
    place("pad.ls_click", stick("L", click=True), 1)
    place("pad.rs_click", stick("R", click=True), 1)
    # modifiers
    place("mod.hold", modifier("hold"), 1)
    place("mod.double", modifier("double"), 1)
    place("mod.alternate", modifier("alternate"), 1)

    write_png(mask_to_rgba(atlas), "Glyphs.png")
    doc = {"cell": CELL, "size": [W, H], "cells": cells, "labels": labels,
           "notes": "white on transparent, tinted in game; keycap labels are drawn live inside 'labels' rects (cap pixels)"}
    with open(os.path.join(OUT, "Glyphs.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
    print("wrote Glyphs.json", len(cells), "cells")


# ================================================================================================
# Icons (1024x1024; every icon 2x2 cells = 128 px so the codex can draw them large)
# ================================================================================================

IC = 128
LW = STROKE_ICON * 2.0      # icon line at 128 px
HW = STROKE_HAIR * 2.0


def icon_pen():
    return Pen(IC, IC)


def ic_marker_objective():
    p = icon_pen()
    p.ring_over(64, 64, 36, LW)
    s = 15
    p.poly([(64, 64 - s), (64 + s, 64), (64, 64 + s), (64 - s, 64)])
    for a in (0, 90, 180, 270):
        c, sn = math.cos(math.radians(a)), math.sin(math.radians(a))
        p.line([(64 + c * 46, 64 + sn * 46), (64 + c * 58, 64 + sn * 58)], LW * 0.8)
    return p.mask()


def ic_marker_pin():
    p = icon_pen()
    # a dress-pin head: a ring on a tapering shank (the chart's own pins)
    p.ring_over(64, 44, 26, LW)
    p.circle(64, 44, 9)
    p.poly([(56, 66), (72, 66), (64, 120)])
    return p.mask()


def ic_marker_place():
    p = icon_pen()
    # a cairn: four stones stacked, each a little off-centre like real dry-stacking
    stones = [(64, 102, 46, 15), (60, 76, 34, 13), (67, 53, 24, 11), (63, 34, 14, 9)]
    for cx, cy, rx, ry in stones:
        p.d.ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS], fill=255)
    # the dry joints between stones
    for cx, cy, rx, ry in stones[1:]:
        p.d.ellipse([(cx - rx - 2) * SS, (cy + ry - 3.5) * SS, (cx + rx + 2) * SS, (cy + ry + 0.5) * SS], fill=0)
        p.d.ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS], fill=255)
    return p.mask()


def ic_marker_lair():
    p = icon_pen()
    # a cave mouth over a sleeping curl (rest)
    pts = [(18, 112)] + [(64 + 44 * math.cos(t), 70 + 44 * math.sin(t)) for t in np.linspace(math.pi, 2 * math.pi, 60)] + [(110, 112)]
    p.line(pts, LW)
    p.line([(8, 112), (120, 112)], LW * 0.7)
    # the curl: a crescent
    p.circle(64, 82, 20)
    p.circle(71, 76, 17, 0)
    return p.mask()


def ic_codex_saga():
    p = icon_pen()
    k = p.k
    # Pictish crescent and V-rod: the rod's left arm passes over the crescent, the right one under.
    # Round 2 (art direction item 12): straight arms ending in a lozenge and a knob read as two
    # crossed swords (pommels and all) over a crescent. As on the stones, each arm is a BENT shaft
    # (an elbow a third of the way up) and ends in a floriate spiral that curls outward, so the
    # shape reads as a sceptre-like symbol, never a blade.
    cres = Pen(IC, IC)
    cres.circle(64, 74, 40)
    cres.circle(64, 52, 37, 0)
    vl, vr = Pen(IC, IC), Pen(IC, IC)
    # the left arm, then its mirror image (x -> 128 - x) for the right one
    arm = [(64, 104), (44, 72), (38, 34)]
    r0 = 11.0
    cx, cy = arm[-1][0] - r0, arm[-1][1]
    curl = []
    n = 40
    for i in range(n + 1):
        t = i / n
        ang = -t * 1.7 * math.pi          # up, over to the outside, down and back in
        r = r0 * (1.0 - 0.6 * t)
        curl.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    for pen, mx in ((vl, lambda x: x), (vr, lambda x: 128 - x)):
        pen.line([(mx(x), y) for (x, y) in arm], LW)
        for i in range(0, n, 4):
            w = LW * (0.9 - 0.4 * (i / n))   # the stroke thins toward the eye
            pen.line([(mx(x), y) for (x, y) in curl[i:i + 5]], w)
        pen.circle(mx(curl[-1][0]), curl[-1][1], LW * 0.4)
    a = over(cres.arr(), vl.arr(), 4.0)
    b = over(vr.arr(), cres.arr(), 4.0)
    m = np.maximum(a * (1.0 - dilate(clip_box(cres.arr(), k, 64, 0, 128, 128), 4.0) * (vr.arr() < 0.5)), clip_box(b, k, 64, 0, 128, 128))
    m = np.maximum(m, clip_box(np.maximum(a, 0), k, 0, 0, 64, 128))
    p.set_arr(m)
    return p.mask()


def ic_codex_lore():
    p = icon_pen()
    k = p.k
    # Pictish double disc and Z-rod: the rod crosses over the left disc and under the right
    dd = Pen(IC, IC)
    for cx in (38, 90):
        dd.ring_over(cx, 62, 21, LW)
        dd.circle(cx, 62, 6.5)
    # the bar between the discs (the "spectacles" of the symbol stones)
    dd.line([(59, 62), (69, 62)], LW * 0.8)
    z = Pen(IC, IC)
    pts = [(14, 104), (40, 104), (88, 22), (114, 22)]
    z.line(pts, LW * 0.9)
    for (x, y) in (pts[0], pts[-1]):
        z.poly([(x - 9, y), (x, y - 7), (x + 9, y), (x, y + 7)])
    left = over(clip_box(dd.arr(), k, 0, 0, 64, 128), z.arr(), 4.0)
    right = over(z.arr(), clip_box(dd.arr(), k, 64, 0, 128, 128), 4.0)
    m = np.maximum(clip_box(left, k, 0, 0, 64, 128), clip_box(right, k, 64, 0, 128, 128))
    p.set_arr(m)
    return p.mask()


def ic_codex_hoard():
    p = icon_pen()
    # a penannular brooch: an open ring with knobbed terminals, the pin hung from its top
    ring = Pen(IC, IC)
    ring.arc(64, 58, 36, 120, 420, LW + 2)
    for a in (120, 60):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        ring.circle(64 + 36 * c, 58 + 36 * s, 9.5)
    pin = Pen(IC, IC)
    pin.line([(64, 30), (64, 118)], LW * 0.8)
    pin.poly([(58, 112), (70, 112), (64, 124)])
    loop = Pen(IC, IC)
    loop.ring_over(64, 22, 9, LW * 0.75)
    m = over(ring.arr(), pin.arr(), 3.5)
    m = over(m, loop.arr(), 3.0)
    p.set_arr(m)
    return p.mask()


def ic_codex_folk():
    p = icon_pen()
    # a turf-roofed hall: bowed ridge, crossed gable boards, a door
    roof = [(14, 66)] + [(64 + (t - 0.5) * 100, 56 - 26 * math.sin(math.pi * t)) for t in np.linspace(0, 1, 40)] + [(114, 66)]
    p.poly(roof + [(114, 70), (14, 70)])
    p.rrect(24, 70, 104, 108, 3)
    p.rrect(56, 82, 72, 108, 3, 0)
    p.line([(20, 30), (34, 46)], LW * 0.7)
    p.line([(108, 30), (94, 46)], LW * 0.7)
    p.line([(8, 112), (120, 112)], LW * 0.7)
    return p.mask()


def ic_codex_wildlife():
    p = icon_pen()
    # the Pictish salmon: a lens body, forked tail, a scroll on the flank
    top = [(16 + t * 82, 64 - 26 * math.sin(math.pi * t) ** 0.9) for t in np.linspace(0, 1, 50)]
    bot = [(16 + t * 82, 64 + 22 * math.sin(math.pi * t) ** 0.9) for t in np.linspace(0, 1, 50)]
    p.line(top + bot[::-1], LW, closed=True)
    p.poly([(96, 64), (118, 40), (112, 64), (118, 88)])
    p.circle(32, 58, 4.5)
    sc = [(56 + 14 * math.cos(t) * (t / 9), 66 + 10 * math.sin(t) * (t / 9)) for t in np.linspace(0.6, 9, 60)]
    p.line(sc, HW)
    p.line([(40, 84), (52, 92)], HW)
    return p.mask()


def ic_injury_torn():
    p = icon_pen()
    # a wing from the wrist: three fingers and a scalloped membrane, torn through the middle panel
    wrist = (22, 26)
    tips = [(114, 22), (110, 72), (74, 114)]
    mem = Pen(IC, IC)
    edge = []
    prev = None
    for t in tips:
        if prev is not None:
            mx, my = (prev[0] + t[0]) / 2, (prev[1] + t[1]) / 2
            # the scallop bows in towards the wrist
            edge.append((mx - (mx - wrist[0]) * 0.18, my - (my - wrist[1]) * 0.18))
        edge.append(t)
        prev = t
    mem.poly([wrist] + edge + [(20, 70)])
    bones = Pen(IC, IC)
    for t in tips:
        bones.line([wrist, t], LW * 0.7)
    tear = Pen(IC, IC)
    tear.line([(104, 52), (88, 60), (96, 70), (78, 76), (84, 86)], LW * 0.9)
    m = np.maximum(mem.arr() * 0.55, bones.arr())
    m = m * (1.0 - dilate(tear.arr(), 1.0))
    m = np.maximum(m, 0)
    p.set_arr(m)
    return p.mask()


def ic_injury_bruised():
    p = icon_pen()
    p.circle(64, 64, 22)
    for r, a0, a1 in ((36, -60, 60), (36, 120, 240), (50, -40, 40), (50, 140, 220)):
        p.arc(64, 64, r, a0, a1, HW + 0.5)
    return p.mask()


def ic_injury_dazed():
    p = icon_pen()
    sp = [(64 + 2.6 * t * math.cos(t), 70 + 2.0 * t * math.sin(t)) for t in np.linspace(0.3, 15.5, 160)]
    p.line(sp, LW * 0.8)
    for a in (210, 270, 330):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        p.circle(64 + 50 * c, 70 + 40 * s, 6)
    return p.mask()


def ic_injury_soaked():
    p = icon_pen()
    cx, cy, r, apex = 64, 78, 32, (64, 14)
    beta = math.degrees(math.asin(r / (cy - apex[1])))
    a0, a1 = -90 + (90 - beta), 270 - (90 - beta)
    arc = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in np.linspace(a0, a1, 80)]
    p.poly([apex] + arc)
    p.arc(cx, cy, 20, 110, 165, HW + 0.8, 0)
    p.circle(104, 36, 6.5)
    p.circle(24, 50, 5)
    return p.mask()


def eye_shape(p, cx, cy, w, h):
    top = [(cx + (t - 0.5) * w, cy - h * math.sin(math.pi * t)) for t in np.linspace(0, 1, 50)]
    bot = [(cx + (t - 0.5) * w, cy + h * math.sin(math.pi * t)) for t in np.linspace(0, 1, 50)]
    return top, bot


def ic_eye(state):
    p = icon_pen()
    cx, cy = 64, 70 if state == "rays" else 64
    w, h = (88, 30) if state != "rays" else (78, 26)
    top, bot = eye_shape(p, cx, cy, w, h)
    if state == "closed":
        p.line(bot, LW)
        for t in (0.25, 0.42, 0.58, 0.75):
            x = cx + (t - 0.5) * w
            y = cy + h * math.sin(math.pi * t)
            p.line([(x, y + 2), (x + (t - 0.5) * 18, y + 13)], HW + 0.6)
        return p.mask()
    p.line(top + bot[::-1], LW * 0.85, closed=True)
    # a round pupil, never slit (STORY_BIBLE §3.3: his eyes are a falcon's)
    p.ring_over(cx, cy, 15, HW + 0.8)
    p.circle(cx, cy, 8)
    if state == "lidded":
        # the lid down to the middle
        lid = [(cx + (t - 0.5) * w, cy - h * math.sin(math.pi * t)) for t in np.linspace(0, 1, 50)]
        p.poly(lid + [(cx + w / 2, cy - 2), (cx - w / 2, cy - 2)])
        p.line([(cx - w / 2, cy - 1), (cx + w / 2, cy - 1)], LW * 0.85)
    if state == "rays":
        for a in (-150, -120, -90, -60, -30):
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            p.line([(cx + c * 42, cy - 6 + s * 34), (cx + c * 56, cy - 6 + s * 48)], HW + 1)
    return p.mask()


def ic_lock_chain():
    """Two links of chain, interlaced: each passes over the other once."""
    p = icon_pen()
    k = p.k
    def link(cx, cy):
        q = Pen(IC, IC)
        q.d.rounded_rectangle([(cx - 30) * k, (cy - 15) * k, (cx + 30) * k, (cy + 15) * k], radius=15 * k,
                              outline=255, width=int(LW * k))
        return q.arr()
    A = link(44, 64)
    B = link(84, 64)
    # upper crossing: B over A; lower crossing: A over B
    upper = clip_box(over(A, B, 3.5), k, 0, 0, 128, 64)
    lower = clip_box(over(B, A, 3.5), k, 0, 64, 128, 128)
    m = np.maximum(upper, lower)
    img = Image.fromarray((m * 255).astype(np.uint8), "L").rotate(28, resample=Image.BICUBIC, center=(64 * k, 64 * k))
    p.img = img
    p.d = ImageDraw.Draw(p.img)
    return p.mask()


def ic_check_knot():
    p = icon_pen()
    # a tick whose foot is tied: the cord loops once round the corner
    loop = [(48 + 15 * math.cos(t), 82 + 15 * math.sin(t)) for t in np.linspace(math.radians(160), math.radians(160 + 310), 70)]
    a = Pen(IC, IC)
    a.line([(12, 60), (34, 78)] + loop[:36], LW * 0.9)
    b = Pen(IC, IC)
    b.line(loop[35:] + [(66, 94), (114, 30)], LW * 0.9)
    p.set_arr(over(a.arr(), b.arr(), 3.0))
    return p.mask()


def ic_chevron():
    p = icon_pen()
    # pointing right (0 rad); the painter rotates it to the edge direction
    p.poly([(34, 22), (100, 64), (34, 106), (54, 64)])
    p.line([(34, 22), (100, 64), (34, 106), (54, 64)], 3.0, closed=True)
    return p.mask()


def ic_caret(up):
    p = icon_pen()
    if up:
        pts = [(64, 38), (98, 86), (30, 86)]
    else:
        pts = [(64, 90), (98, 42), (30, 42)]
    p.poly(pts)
    p.line(pts, 5.0, closed=True)
    return p.mask()


def ic_sigil(i):
    """Six speaker marks: plain shapes that never look like letters or runes."""
    p = icon_pen()
    w = LW + 1
    if i == 0:      # lozenge with a dot
        pts = [(64, 20), (104, 64), (64, 108), (24, 64)]
        p.line(pts, w, closed=True)
        p.circle(64, 64, 8)
    elif i == 1:    # ring and dot
        p.ring_over(64, 64, 34, w)
        p.circle(64, 64, 10)
    elif i == 2:    # crescent
        p.circle(64, 64, 40)
        p.circle(78, 54, 34, 0)
    elif i == 3:    # sun wheel
        p.ring_over(64, 64, 36, w)
        p.line([(64, 28), (64, 100)], w * 0.8)
        p.line([(28, 64), (100, 64)], w * 0.8)
    elif i == 4:    # three dots
        for a in (-90, 30, 150):
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            p.circle(64 + 26 * c, 68 + 26 * s, 13)
    elif i == 5:    # two waves
        for y in (50, 80):
            pts = [(22 + t * 84, y + 9 * math.sin(t * 2 * math.pi)) for t in np.linspace(0, 1, 60)]
            p.line(pts, w)
    return p.mask()


def build_icons():
    W = H = 1024
    atlas = np.zeros((H, W), np.float32)
    cells = {}
    items = [
        ("marker.objective", ic_marker_objective), ("marker.pin", ic_marker_pin), ("marker.place", ic_marker_place),
        ("marker.lair", ic_marker_lair), ("codex.saga", ic_codex_saga), ("codex.hoard", ic_codex_hoard),
        ("codex.folk", ic_codex_folk), ("codex.wildlife", ic_codex_wildlife), ("codex.lore", ic_codex_lore),
        ("injury.torn", ic_injury_torn), ("injury.bruised", ic_injury_bruised), ("injury.dazed", ic_injury_dazed),
        ("injury.soaked", ic_injury_soaked), ("eye.closed", lambda: ic_eye("closed")), ("eye.lidded", lambda: ic_eye("lidded")),
        ("eye.open", lambda: ic_eye("open")), ("eye.rays", lambda: ic_eye("rays")), ("lock.chain", ic_lock_chain),
        ("check.knot", ic_check_knot), ("chevron", ic_chevron), ("caret.up", lambda: ic_caret(True)),
        ("caret.down", lambda: ic_caret(False)),
    ] + [("sigil.%d" % i, (lambda i=i: ic_sigil(i))) for i in range(6)]
    per_row = W // IC
    for i, (name, fn) in enumerate(items):
        c, r = (i % per_row), (i // per_row)
        m = fn()
        atlas[r * IC:(r + 1) * IC, c * IC:(c + 1) * IC] = np.maximum(atlas[r * IC:(r + 1) * IC, c * IC:(c + 1) * IC], m)
        cells[name] = [c * 2, r * 2, 2, 2]
    write_png(mask_to_rgba(atlas), "Icons.png")
    doc = {"cell": CELL, "size": [W, H], "cells": cells, "labels": {},
           "notes": "every icon is 2x2 cells (128 px); chevron points right (0 rad); no weapon, net, bola or dart icons"}
    with open(os.path.join(OUT, "Icons.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
    print("wrote Icons.json", len(cells), "icons")


# ================================================================================================
# Distance-field ribbons with over/under (the beast)
# ================================================================================================

class Ribbon:
    """Polyline with per-point half-width r and depth z, in supersampled pixels."""

    def __init__(self, pts, r, z):
        self.p = np.asarray(pts, np.float32)
        self.r = np.asarray(r, np.float32)
        self.z = np.asarray(z, np.float32)


def ribbon_fields(rib, W, H, pad):
    """Distance to the centreline, and the half-width and depth at the nearest point."""
    D = np.full((H, W), 1e9, np.float32)
    R = np.zeros((H, W), np.float32)
    Z = np.full((H, W), -9.0, np.float32)
    P, Rr, Zz = rib.p, rib.r, rib.z
    for i in range(len(P) - 1):
        a, b = P[i], P[i + 1]
        m = float(max(Rr[i], Rr[i + 1])) + pad
        x0 = int(max(0, math.floor(min(a[0], b[0]) - m))); x1 = int(min(W, math.ceil(max(a[0], b[0]) + m)))
        y0 = int(max(0, math.floor(min(a[1], b[1]) - m))); y1 = int(min(H, math.ceil(max(a[1], b[1]) + m)))
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        ab = b - a
        L2 = float(ab[0] * ab[0] + ab[1] * ab[1]) or 1e-6
        t = np.clip(((xx - a[0]) * ab[0] + (yy - a[1]) * ab[1]) / L2, 0.0, 1.0)
        dx = xx - (a[0] + t * ab[0]); dy = yy - (a[1] + t * ab[1])
        d = np.sqrt(dx * dx + dy * dy)
        sub = D[y0:y1, x0:x1]
        better = d < sub
        sub[better] = d[better]
        R[y0:y1, x0:x1][better] = (Rr[i] + t * (Rr[i + 1] - Rr[i]))[better]
        Z[y0:y1, x0:x1][better] = (Zz[i] + t * (Zz[i + 1] - Zz[i]))[better]
    return D, R, Z


def weave_ribbons(ribbons, W, H, gap, groove=0.0, groove_min=0.0, chunk=0):
    """Composites ribbons: a strand is cut (gap px) wherever a strand at least 0.5 higher passes over.
    Long ribbons are split into chunks so a strand may also cross itself. groove: a knocked-out
    centre line (the Urnes double contour) where the ribbon is wider than groove_min."""
    parts = []
    for rb in ribbons:
        n = len(rb.p)
        if chunk and n > chunk:
            for s in range(0, n - 1, chunk):
                e = min(n, s + chunk + 1)
                parts.append(Ribbon(rb.p[s:e], rb.r[s:e], rb.z[s:e]))
        else:
            parts.append(rb)
    fields = [ribbon_fields(rb, W, H, gap + 2) for rb in parts]
    ink = np.zeros((H, W), np.float32)
    for i, (D, R, Z) in enumerate(fields):
        cov = D <= R
        if groove > 0:
            cov &= ~((D < groove * 0.5) & (R > groove_min))
        hidden = np.zeros_like(cov)
        for j, (D2, R2, Z2) in enumerate(fields):
            if j == i:
                continue
            hidden |= (D2 <= R2 + gap) & (Z2 > Z + 0.5)
        ink = np.maximum(ink, (cov & ~hidden).astype(np.float32))
    return ink


def smooth_curve(ctrl, n):
    """Catmull-Rom through control points, resampled to n points by arc length."""
    c = np.asarray(ctrl, np.float64)
    c = np.vstack([c[0] * 2 - c[1], c, c[-1] * 2 - c[-2]])
    dense = []
    for i in range(1, len(c) - 2):
        p0, p1, p2, p3 = c[i - 1], c[i], c[i + 1], c[i + 2]
        for t in np.linspace(0, 1, 40, endpoint=False):
            t2, t3 = t * t, t * t * t
            dense.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    dense.append(c[-2])
    dense = np.asarray(dense)
    seg = np.hypot(*np.diff(dense, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    u = np.linspace(0, s[-1], n)
    return np.stack([np.interp(u, s, dense[:, 0]), np.interp(u, s, dense[:, 1])], axis=1)


def alternate_z(path, others, others_r, rad, start_over=True):
    """Depth along path: +1 / -1 alternating at each crossing with the other ribbons (true weave)."""
    hits = []
    for q, qr in zip(others, others_r):
        d = np.hypot(path[:, None, 0] - q[None, :, 0], path[:, None, 1] - q[None, :, 1])
        near = d.min(axis=1) < (rad + np.max(qr)) * 0.6
        i = 0
        while i < len(near):
            if near[i]:
                j = i
                while j < len(near) and near[j]:
                    j += 1
                hits.append((i + j) // 2)
                i = j
            else:
                i += 1
    hits = sorted(set(hits))
    z = np.zeros(len(path), np.float32)
    if not hits:
        return z
    vals = [(1.0 if (k % 2 == 0) == start_over else -1.0) for k in range(len(hits))]
    xs = [0] + hits + [len(path) - 1]
    ys = [vals[0]] + vals + [vals[-1]]
    z[:] = np.interp(np.arange(len(path)), xs, ys)
    return z


def seg_crossings(P, Q):
    """Indices along P where it crosses polyline Q (proper segment intersections), merged."""
    a = P[:-1][:, None, :]
    b = P[1:][:, None, :]
    c = Q[:-1][None, :, :]
    d = Q[1:][None, :, :]
    r = b - a
    s = d - c
    den = r[..., 0] * s[..., 1] - r[..., 1] * s[..., 0]
    qp = c - a
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (qp[..., 0] * s[..., 1] - qp[..., 1] * s[..., 0]) / den
        u = (qp[..., 0] * r[..., 1] - qp[..., 1] * r[..., 0]) / den
    hit = (np.abs(den) > 1e-9) & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)
    idx = sorted(set(np.nonzero(hit)[0].tolist()))
    merged = []
    for i in idx:
        if not merged or i - merged[-1] > 6:
            merged.append(i)
    return merged


def weave_depth(path, others, start_over=True, mag=1.0, from_level=False):
    """Depth along a tendril: over, under, over... at each crossing with the other strands.
    from_level: the tendril grows out of a strand at depth 0 (the tail out of the body), so it
    starts level with it instead of cutting a gap where they join."""
    hits = sorted(set(i for q in others for i in seg_crossings(path, q)))
    z = np.zeros(len(path), np.float32)
    if not hits:
        return z, 0
    vals = [mag * (1.0 if (j % 2 == 0) == start_over else -1.0) for j in range(len(hits))]
    xs = [0] + hits + [len(path) - 1]
    ys = [0.0 if from_level else vals[0]] + vals + [vals[-1]]
    z[:] = np.interp(np.arange(len(path)), xs, ys)
    return z, len(hits)


def build_beast():
    """The Urnes great beast: a long S of a body (slim neck, full flank, thinning tail) with an
    almond-eyed head; the tail runs on as a tendril that loops back through the body, and a thin
    snake winds through both, every crossing over-under-over along each tendril."""
    W, H = 2048 * SS, 256 * SS
    k = SS
    n = 1600
    body_ctrl = [(176, 92), (250, 150), (360, 206), (520, 212), (700, 150), (880, 74), (1060, 46), (1240, 70),
                 (1420, 150), (1580, 206), (1730, 196), (1850, 140), (1930, 92)]
    body = smooth_curve([(x * k, y * k) for x, y in body_ctrl], n)
    u = np.linspace(0, 1, n)
    # the Urnes swell: slim at the neck, full through the flank, a long taper into the tail
    neck = np.clip(u / 0.12, 0, 1)
    swell = np.sin(np.clip((u - 0.04) / 0.92, 0, 1) * math.pi) ** 0.7
    r_body = (5.5 + 3.0 * neck + 13.0 * swell * (1.0 - 0.45 * u)) * k
    r_body[-int(n * 0.08):] *= np.linspace(1.0, 0.55, int(n * 0.08))

    # the tail tendril leaves the tail end and loops back through the body three times
    tail_ctrl = [(1930, 92), (1990, 60), (2010, 110), (1960, 176), (1860, 228), (1740, 226), (1650, 160), (1600, 80),
                 (1520, 38), (1420, 44), (1330, 96), (1300, 164), (1220, 222), (1110, 220), (1050, 150), (1030, 96),
                 (980, 120), (1000, 150), (1036, 140)]
    tail = smooth_curve([(x * k, y * k) for x, y in tail_ctrl], 1500)
    ut = np.linspace(0, 1, len(tail))
    r_tail = (4.2 - 2.0 * ut) * k

    # a thin snake through the fore half (the beast's adversary on every Urnes panel)
    snake_ctrl = [(330, 120), (420, 70), (540, 52), (640, 110), (700, 196), (790, 230), (900, 200), (960, 120),
                  (930, 60), (860, 40), (800, 70)]
    snake = smooth_curve([(x * k, y * k) for x, y in snake_ctrl], 1100)
    us = np.linspace(0, 1, len(snake))
    r_snake = (1.6 + 1.6 * np.sin(us * math.pi) ** 0.6) * k

    z_tail, nt = weave_depth(tail, [body], start_over=True, mag=1.0, from_level=True)
    # the tail leaves the body level with it: no depth (and so no cut) until it is clear of the tip
    z_tail *= np.clip(np.arange(len(tail)) / 260.0, 0.0, 1.0)
    z_snake, ns = weave_depth(snake, [body, tail], start_over=False, mag=1.6)
    print("  beast crossings: tail", nt, "snake", ns)
    gap = 3.6 * k
    fb = ribbon_fields(Ribbon(body, r_body, np.zeros(n)), W, H, gap + 2)
    parts = []
    for rb, ch in ((Ribbon(tail, r_tail, z_tail), 300), (Ribbon(snake, r_snake, z_snake), 0)):
        if ch:
            for s0 in range(0, len(rb.p) - 1, ch):
                e = min(len(rb.p), s0 + ch + 1)
                parts.append(ribbon_fields(Ribbon(rb.p[s0:e], rb.r[s0:e], rb.z[s0:e]), W, H, gap + 2))
        else:
            parts.append(ribbon_fields(rb, W, H, gap + 2))
    fields = [fb] + parts
    ink = np.zeros((H, W), np.float32)
    for i, (D, R, Z) in enumerate(fields):
        cov = D <= R
        if i == 0:
            # the double contour: a groove down the body where it is wide enough to carry one
            cov &= ~((D < 1.3 * k) & (R > 9.0 * k))
        hidden = np.zeros_like(cov)
        for j, (D2, R2, Z2) in enumerate(fields):
            if j != i:
                hidden |= (D2 <= R2 + gap) & (Z2 > Z + 0.5)
        ink = np.maximum(ink, (cov & ~hidden).astype(np.float32))

    img = Image.fromarray((ink * 255).astype(np.uint8), "L")
    d = ImageDraw.Draw(img)
    # the head: a long almond turned back over the neck, an almond eye, a lip lappet and a crest
    hx, hy = 176.0, 92.0
    ang = math.radians(198)
    ca, sa = math.cos(ang), math.sin(ang)
    def T(x, y, ox=None, oy=None, c=ca, s_=sa):
        bx = hx if ox is None else ox
        by = hy if oy is None else oy
        return ((bx + x * c - y * s_) * k, (by + x * s_ + y * c) * k)
    top = [T(-8 + 120 * t, -20 * math.sin(math.pi * min(1.0, t * 1.15)) ** 0.8 - 2) for t in np.linspace(0, 1, 40)]
    bot = [T(-8 + 120 * t, 15 * math.sin(math.pi * min(1.0, t * 1.08)) ** 0.9 + 2) for t in np.linspace(0, 1, 40)]
    d.polygon(top + bot[::-1], fill=255)
    d.polygon([T(26, -3), T(46, -12), T(70, -3), T(46, 6)], fill=0)
    ex, ey = T(47, -3)
    d.ellipse([ex - 3.8 * k, ey - 3.8 * k, ex + 3.8 * k, ey + 3.8 * k], fill=255)
    # the lip lappet: from under the snout, curling down and back on itself
    lap = [T(104 - 34 * (t / 6.0) + 9 * math.sin(t) * (1 - t / 7.5), 6 + 10 * (t / 6.0) * 2.2 + 9 * (1 - math.cos(t)) * (1 - t / 7.5)) for t in np.linspace(0.0, 6.0, 90)]
    d.line(lap, fill=0, width=int(8.0 * k), joint="curve")
    d.line(lap, fill=255, width=int(3.2 * k), joint="curve")
    # the crest: swept back from the crown over the neck, ending in a small curl
    crest = [T(-6 - 130 * t, -12 - 34 * math.sin(math.pi * t * 0.9)) for t in np.linspace(0, 1, 90)]
    cx_, cy_ = crest[-1]
    curl = [(cx_ + (7 - 6 * t) * math.cos(4.0 + t * 5.5) * k, cy_ + (7 - 6 * t) * math.sin(4.0 + t * 5.5) * k) for t in np.linspace(0, 1, 40)]
    d.line(crest + curl, fill=0, width=int(9.0 * k), joint="curve")
    d.line(crest + curl, fill=255, width=int(3.2 * k), joint="curve")
    # the snake's own small head at its start, and a curl at its end
    p0, p1 = snake[0] / k, snake[6] / k
    sang = math.atan2(p0[1] - p1[1], p0[0] - p1[0])
    sc, ss_ = math.cos(sang), math.sin(sang)
    shead = [T(-4 + 30 * t, -6.5 * math.sin(math.pi * min(1.0, t * 1.1)) - 0.5, p0[0], p0[1], sc, ss_) for t in np.linspace(0, 1, 24)]
    shead += [T(-4 + 30 * t, 5.5 * math.sin(math.pi * min(1.0, t * 1.1)) + 0.5, p0[0], p0[1], sc, ss_) for t in np.linspace(1, 0, 24)]
    d.polygon(shead, fill=255)
    se = T(12, -1, p0[0], p0[1], sc, ss_)
    d.ellipse([se[0] - 1.8 * k, se[1] - 1.8 * k, se[0] + 1.8 * k, se[1] + 1.8 * k], fill=0)
    # the hip spiral where the flank is fullest
    sx, sy = body[int(n * 0.42)]
    sp = [(sx + 2.0 * t * math.cos(t) * k, sy + 1.6 * t * math.sin(t) * k) for t in np.linspace(0.8, 10.0, 160)]
    d.line(sp, fill=0, width=int(2.6 * k), joint="curve")
    m = np.asarray(img.reduce(SS), np.float32) / 255.0
    write_png(mask_to_rgba(m), "Beast.png")


# ================================================================================================
# KnotDraw (8 frames of the triquetra, drawn stroke by stroke), Rope, Keyhole
# ================================================================================================

def build_knotdraw():
    N = 256 * SS
    frames = []
    full = ui_art.trefoil(N / 2, N / 2, N * 0.135, n=5000, rot=math.pi)
    for f in range(8):
        # ease the reveal so the pen slows into the end, as a hand does
        t = (f + 1) / 8.0
        frac = 1 - (1 - t) ** 1.6
        cut = max(2, int(len(full) * frac))
        ink = ui_art.zweave(N, [full[:cut]], width=N * 0.07, gap=N * 0.024, edge=N * 0.014)
        img = ui_art.to_img(ink)
        d = ImageDraw.Draw(img)
        r = N * 0.47
        # the ring follows the strand round, at Knot.png's weight and alpha
        sweep = 360.0 * frac
        if sweep > 1:
            d.arc([N / 2 - r, N / 2 - r, N / 2 + r, N / 2 + r], -90, -90 + sweep, fill=(255, 255, 255, 150), width=int(N * 0.010))
        frames.append(img.resize((256, 256), Image.LANCZOS))
    strip = Image.new("RGBA", (2048, 256), (255, 255, 255, 0))
    for i, fr in enumerate(frames):
        strip.alpha_composite(fr, (i * 256, 0))
    write_png(strip, "KnotDraw.png")


def rope_path(W, inset, rad, n):
    """A rounded rectangle, clockwise, resampled by arc length."""
    x0, y0, x1, y1 = inset, inset, W - inset, W - inset
    pts = []
    corners = [(x1 - rad, y0 + rad, -90), (x1 - rad, y1 - rad, 0), (x0 + rad, y1 - rad, 90), (x0 + rad, y0 + rad, 180)]
    for cx, cy, a0 in corners:
        for a in np.linspace(a0, a0 + 90, 40):
            pts.append((cx + rad * math.cos(math.radians(a)), cy + rad * math.sin(math.radians(a))))
    pts.append(pts[0])
    pts = np.asarray(pts)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    u = np.linspace(0, s[-1], n, endpoint=False)
    return np.stack([np.interp(u, s, pts[:, 0]), np.interp(u, s, pts[:, 1])], axis=1), s[-1]


def build_rope():
    """A laid rope round the frame, shaded procedurally from (s, n): s runs along the rope, n across
    it. Strands are slanted bands in (s, n) space, each shaded as a round strand inside a round
    rope, so the corners come out as clean as the sides and the loop closes without a seam."""
    S = 1024
    k = SS
    N = S * k
    inset, rad, dia = 46.0, 150.0, 30.0
    x0, y0, x1, y1 = (inset + rad) * k, (inset + rad) * k, (S - inset - rad) * k, (S - inset - rad) * k
    R = rad * k
    half = dia * 0.5 * k
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    cx = np.clip(xx, x0, x1)
    cy = np.clip(yy, y0, y1)
    vx, vy = xx - cx, yy - cy
    L = np.hypot(vx, vy)
    # pixels inside the inner rect have no direction; they are far from the rope anyway
    n = (L - R) / half
    ang = np.arctan2(vy, vx)
    side_len_x, side_len_y = (x1 - x0), (y1 - y0)
    arc = 0.5 * math.pi * R
    # arc length, clockwise from the top edge's left end
    s = np.zeros_like(xx)
    top = (cy == y0) & (cx > x0) & (cx < x1)
    right = (cx == x1) & (cy > y0) & (cy < y1)
    bottom = (cy == y1) & (cx > x0) & (cx < x1)
    left = (cx == x0) & (cy > y0) & (cy < y1)
    s[top] = (cx - x0)[top]
    s[right] = (side_len_x + arc + (cy - y0))[right]
    s[bottom] = (2 * side_len_x + side_len_y + 2 * arc - (cx - x0) - side_len_x * 0 + 0)[bottom] - 0
    s[bottom] = (side_len_x + arc + side_len_y + arc + (x1 - cx))[bottom]
    s[left] = (2 * side_len_x + 2 * arc + side_len_y + arc + (y1 - cy))[left]
    tr = (cx == x1) & (cy == y0)
    br = (cx == x1) & (cy == y1)
    bl = (cx == x0) & (cy == y1)
    tl = (cx == x0) & (cy == y0)
    s[tr] = (side_len_x + R * (ang + math.pi / 2))[tr]
    s[br] = (side_len_x + arc + side_len_y + R * ang)[br]
    s[bl] = (2 * side_len_x + arc * 2 + side_len_y + R * (ang - math.pi / 2))[bl]
    a_tl = np.where(ang < 0, ang + 2 * math.pi, ang)
    s[tl] = (2 * side_len_x + 2 * side_len_y + 3 * arc + R * (a_tl - math.pi))[tl]
    total = 2 * side_len_x + 2 * side_len_y + 4 * arc
    pitch = dia * 0.82 * k
    pitch = total / round(total / pitch)          # a whole number of lays: no seam where the loop closes
    inside = np.abs(n) < 1.0
    cyl = np.sqrt(np.clip(1.0 - n * n, 0.0, 1.0))
    phase = np.mod((s + n * half * 1.05) / pitch, 1.0)
    strand = np.sin(np.pi * phase) ** 0.55          # each lay rounded; dark seams where lays meet
    seam = np.clip((np.minimum(phase, 1 - phase) - 0.035) / 0.05, 0.0, 1.0)
    a = inside * (0.30 + 0.70 * strand * cyl ** 0.6) * seam
    # anti-aliased rope silhouette (the box reduce does the rest)
    a *= np.clip((1.0 - np.abs(n)) * half / (0.8 * k), 0.0, 1.0)
    # a few loose fibres on the outside edge
    rng = np.random.default_rng(11)
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "L")
    d = ImageDraw.Draw(img)
    for _ in range(420):
        t = rng.random() * 2 * math.pi
        side = rng.integers(0, 4)
        u = rng.random()
        if side == 0:
            px, py, nx, ny = (inset + rad + u * (S - 2 * inset - 2 * rad)), inset + rad - rad, 0.0, -1.0
        elif side == 1:
            px, py, nx, ny = S - inset, inset + rad + u * (S - 2 * inset - 2 * rad), 1.0, 0.0
        elif side == 2:
            px, py, nx, ny = inset + rad + u * (S - 2 * inset - 2 * rad), S - inset, 0.0, 1.0
        else:
            px, py, nx, ny = inset, inset + rad + u * (S - 2 * inset - 2 * rad), -1.0, 0.0
        off = dia * 0.5 * (rng.random() * 0.4 + 0.75)
        bx, by = px + nx * off * (1 if side in (1, 2) else 1) - nx * dia * 0.0, py + ny * off
        ln = 3 + rng.random() * 7
        tx, ty = -ny, nx
        a2 = rng.normal(0.0, 0.6)
        dx, dy = tx * math.cos(a2) + nx * math.sin(abs(a2)), ty * math.cos(a2) + ny * math.sin(abs(a2))
        d.line([(bx * k, by * k), ((bx + dx * ln) * k, (by + dy * ln) * k)], fill=int(40 + rng.random() * 50), width=max(1, int(0.5 * k)))
    m = np.asarray(img.reduce(SS), np.float32) / 255.0
    write_png(mask_to_rgba(m), "RopeEdge.png")


def build_keyhole():
    W, H = 300, 420
    k = SS
    # the right edge as half-widths down the stone: a round head, a waisted neck, a straight shaft
    head_cy, head_r = 132.0, 148.0
    ys = np.linspace(0, H, 600)
    hw = np.zeros_like(ys)
    for i, y in enumerate(ys):
        if y <= head_cy:
            t = (head_cy - y) / (head_cy - 1.0)
            hw[i] = head_r * math.sqrt(max(0.0, 1 - min(1.0, t) ** 2))
        else:
            # the head turns in to the neck (y ~ 236) and the shaft swells a little to the foot
            neck_y, neck_w, foot_w = 236.0, 109.0, 121.0
            if y < neck_y:
                t = (y - head_cy) / (neck_y - head_cy)
                e = 0.5 - 0.5 * math.cos(math.pi * t)
                hw[i] = head_r + (neck_w - head_r) * e
            else:
                t = (y - neck_y) / (H - neck_y)
                hw[i] = neck_w + (foot_w - neck_w) * (t ** 1.2)
    right = [(W / 2 + w, y) for w, y in zip(hw, ys)]
    left = [(W / 2 - w, y) for w, y in zip(hw[::-1], ys[::-1])]
    img = Image.new("L", (W * k, H * k), 0)
    d = ImageDraw.Draw(img)
    d.polygon([(x * k, y * k) for x, y in right + left], fill=255)
    m = np.asarray(img.reduce(SS), np.float32) / 255.0
    write_png(mask_to_rgba(m), "Keyhole.png")


BUILDERS = {
    "glyphs": build_glyphs,
    "icons": build_icons,
    "rope": build_rope,
    "keyhole": build_keyhole,
    "beast": build_beast,
    "knotdraw": build_knotdraw,
}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", default="", help="comma list of: " + ",".join(BUILDERS))
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    if not os.path.isfile(FONT_COND):
        print("missing", FONT_COND, file=sys.stderr)
        return 1
    names = [s.strip() for s in a.only.split(",") if s.strip()] or list(BUILDERS)
    for nme in names:
        if nme not in BUILDERS:
            print("unknown", nme, file=sys.stderr)
            return 2
        BUILDERS[nme]()
    return 0


if __name__ == "__main__":
    sys.exit(main())

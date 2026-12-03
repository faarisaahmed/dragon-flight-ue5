"""
The Norse kit for Dragon Flight (UE5, ROADMAP M3; IMPL_M3 §6.5): the Brimeyjar's own building kinds
next to the village kit (build_kit.py) - cairns, blackhouses, shieling bothies, the rope-walk, net and
fish racks, mews and the Great Mew going up, the torsion sling frame, Hettuskáli with its stick-wall,
boathouses, Austrvarða, garth walls and Mór's deed-post - generated from scratch.

Run headless (Blender 4.5 LTS):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/VillageKit/kit_norse.py -- [options]

Options (after the "--"):
  --only a,b,c       build only these models (e.g. cairn_b,austrvarda_a); default: all 19
  --no-render        skip preview renders
  --no-export        skip .glb export
  --samples N        Cycles samples for previews (default 96; 64 when time is short)
  --res WxH          preview resolution (default 1600x1000)
  --sheet            also (re)build norse_sheet.png after an --only build
  --sheet-only       just rebuild norse_sheet.png from the previews on disk
  --quick            previews without the hair-grass field (iteration only: ~4x faster)
  --seed N           base random seed (default 7); same seed -> identical models

Outputs (glbs, previews and textures are gitignored; the two JSON files are tracked):
  Data/Village/<name>.glb                     one mesh object named <name>, textures embedded
  Data/Village/Previews/norse_<name>.png      3/4 daylight Cycles preview with a 1.8 m figure for scale
  Data/Village/Previews/norse_sheet.png       all previews tiled
  Data/Village/Textures/T_Norse_*.jpg         compact re-encodes of the village scans + the derived
                                              thatch / rope / soot / oak maps
  Data/Village/kit_norse_stats.json           tris, verts, bounds, materials, glb MB per model
  Data/Village/kit_norse_sockets.json         { mesh: { fire, smoke, door: [x, y, z] | null, ridgeH } }
                                              (metres, local, after the door turn): ADragonHearths,
                                              places.py and vardvik_layout.py read it

Conventions as build_kit.py: metres, Z up, origin at ground centre, main door to local +X (the
open shore end of a naust, a gate's opening, the walkway foot of Austrvarða). garth_a/b run along
local Y (-4 .. +4 m). glTF export uses Blender's +Y-up conversion, so UE Interchange brings it back
X forward, Z up.

Textures: the village's CC0 scans (fetch_textures.py), but compact. A glb embeds its textures, and
the full-quality scans alone (stone 12 MB, turf 8 MB, wood 4 MB) would break the 25 MB per-glb
budget before any geometry, so the Norse kit embeds re-encoded copies (2K colour and stone normal,
1K for the softer normal and ARM maps). Same scans, same material names for the shared five.

IP guardrails (STORY_BIBLE §13): one cairn, Austrvarða, a squat cone that holds nothing (no figure,
no statue, no twin); no horned ornament (the hall's gable carries a falcon hood); no metal cage
(the mews and the Great Mew are oak and rope); no smelter or forge at the Tíund works; the sling
frame throws a net (no bolt, no trough, no spear).
"""
import bpy
import json
import math
import os
import random
import sys
import time

import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_kit as BK  # noqa: E402  (its main() is guarded)
import fetch_textures  # noqa: E402
import kit_geom  # noqa: E402
from kit_geom import (V, MB, MATS, WOOD, GREY, STONE, TURF, GRASS, rock, board, log, sweep, prism,  # noqa: E402
                      prof_rect, prof_circle, frame_from, grass_tuft, line_pts, grid, fbm)
from kit_parts import (GableRoof, roof_frame, turf_roof, bargeboards, board_wall, door, woodpile, barrel,  # noqa: E402
                       ladder, fish_rack, net_drape, lean_poles, wall_base_grass, ground_grass, fillet_path,
                       turf_wall, smoke_louvre, boat, flagstones, smooth)
from kit_houses import face_front, wall_frame  # noqa: E402
import norse_parts as NP  # noqa: E402
from kit_tiund import TIUND_RECIPES, TIUND_VIEW  # noqa: E402  (M6b: the Tíund's ships, Ketill's works, the set gear)
from norse_parts import (THATCH, ROPE, IRON, SOOT, OAK, BASALT, NORSE_MATS, UP, StoneLib, Path, Thatch, drystone_wall,  # noqa: E402
                         superellipse, basis, face_frame, rope, sag, ring, lashing, skein, beam, post, peat_stack,
                         rubble, course_heights, clamp, turf_cap)

REPO = BK.REPO
OUT = BK.OUT
PREV = BK.PREV
TEXOUT = BK.TEXOUT
T0 = time.time()
ARGV = BK.ARGV
opt = BK.opt


def log_(*a):
    print('[norse %6.1fs]' % (time.time() - T0), *a, flush=True)


_LIB = None


def LIB():
    """The stone library (one per run, fixed seed: every model draws from the same stones)."""
    global _LIB
    if _LIB is None:
        _LIB = StoneLib(seed=11)
    return _LIB


# ---------------------------------------------------------------------------
# Textures and materials

def _load(path, size=None):
    im = bpy.data.images.load(path, check_existing=False)
    if size and im.size[0] != size:
        im.scale(size, size)
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    bpy.data.images.remove(im)
    return px.reshape(h, w, 4)


def _save(px, name, quality):
    path = os.path.join(TEXOUT, name)
    BK.save_px(px, path, name.split('.')[0], quality)
    return path


def _s2l(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _l2s(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)


def _tile_noise(h, w, cells, seed, octaves=3):
    """Tileable value noise in [0, 1) (bilinear on a wrapped lattice), a few octaves."""
    rs = np.random.RandomState(seed)
    out, amp, tot = np.zeros((h, w)), 1.0, 0.0
    for o in range(octaves):
        c = cells * (2 ** o)
        g = rs.rand(c, c)
        ys = np.arange(h) * c / h
        xs = np.arange(w) * c / w
        y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
        ty, tx = (ys - y0)[:, None], (xs - x0)[None, :]
        ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
        y1, x1 = (y0 + 1) % c, (x0 + 1) % c
        a = g[y0][:, x0] * (1 - tx) + g[y0][:, x1] * tx
        b = g[y1][:, x0] * (1 - tx) + g[y1][:, x1] * tx
        out += amp * (a * (1 - ty) + b * ty)
        tot += amp
        amp *= 0.5
    return out / tot


def _grade(px, fn):
    """Apply fn to the linear RGB of a pixel block (Blender's byte-image pixels are sRGB-encoded)."""
    out = px.copy()
    out[..., :3] = _l2s(fn(_s2l(px[..., :3])))
    return out


def norse_textures():
    """Compact copies of the scans and the derived Norse colour maps (deterministic; rebuilt
    every run, a few seconds).

    Critique round 1 (the kit read fantasy or Norway, not North Atlantic turf-and-stone): one material
    pass here, so every Norse model shares it - the stone dark drystone/basalt (albedo ~0.14) with
    orange and pale crustose lichen, the turf mottled green and brown, the thatch weathered grey-brown,
    the oak silvered (no fresh orange pine)."""
    ft = fetch_textures
    os.makedirs(TEXOUT, exist_ok=True)
    T = {}
    st0 = _load(ft.tex_path('stone', 'diff'))
    h_, w_ = st0.shape[:2]

    def dark_stone(lin):
        lum = (lin * np.array([0.2126, 0.7152, 0.0722])).sum(-1, keepdims=True)
        k = 0.12 / max(float(lum.mean()), 1e-4)
        base = lum * k * np.array([0.95, 1.0, 1.04]) * 0.7 + lin * k * 0.3
        # lichen: sparse orange (Xanthoria) and pale grey-green crusts, in blotches
        n1 = _tile_noise(h_, w_, 6, 31)[..., None]
        n2 = _tile_noise(h_, w_, 9, 37)[..., None]
        orange = np.clip((n1 - 0.68) / 0.06, 0, 1) * (0.6 + 0.4 * lum * k / 0.14)
        pale = np.clip((n2 - 0.70) / 0.08, 0, 1)
        base = base * (1 - 0.75 * orange) + np.array([0.42, 0.20, 0.05]) * 0.75 * orange
        base = base * (1 - 0.6 * pale) + np.array([0.24, 0.26, 0.22]) * 0.6 * pale
        return base
    T['stone_d'] = _save(_grade(st0, dark_stone), 'T_Norse_Stone_D.jpg', 84)

    def basalt(lin):
        # (M3 round 2: Austrvarða read as a white lighthouse) dark basalt, linear ~0.07, with grey-green
        # crustose lichen in blotches (no orange: the beacon's stone is weathered sea-side basalt)
        lum = (lin * np.array([0.2126, 0.7152, 0.0722])).sum(-1, keepdims=True)
        k = 0.07 / max(float(lum.mean()), 1e-4)
        base = lum * k * np.array([0.96, 1.0, 1.03]) * 0.8 + lin * k * 0.2
        n2 = _tile_noise(h_, w_, 7, 43)[..., None]
        n3 = _tile_noise(h_, w_, 13, 47)[..., None]
        lich = np.clip((n2 - 0.58) / 0.12, 0, 1) * (0.55 + 0.45 * np.clip((n3 - 0.4) / 0.3, 0, 1))
        return base * (1 - 0.55 * lich) + np.array([0.15, 0.17, 0.13]) * 0.55 * lich
    T['basalt_d'] = _save(_grade(st0, basalt), 'T_Norse_Basalt_D.jpg', 84)
    T['stone_n'] = _save(_load(ft.tex_path('stone', 'nor_gl')), 'T_Norse_Stone_N.jpg', 86)
    T['stone_arm'] = _save(_load(ft.tex_path('stone', 'arm'), 1024), 'T_Norse_Stone_ARM.jpg', 88)
    T['turf_n'] = _save(_load(ft.tex_path('turf', 'nor_gl'), 1024), 'T_Norse_Turf_N.jpg', 88)
    T['turf_arm'] = _save(_load(ft.tex_path('turf', 'arm'), 1024), 'T_Norse_Turf_ARM.jpg', 88)
    T['wood_n'] = _save(_load(ft.tex_path('wood', 'nor_gl'), 1024), 'T_Norse_Wood_N.jpg', 90)
    T['wood_arm'] = _save(_load(ft.tex_path('wood', 'arm'), 1024), 'T_Norse_Wood_ARM.jpg', 90)
    wood = _load(ft.tex_path('wood', 'diff'))
    rgb = wood[..., :3]
    lum = (rgb * np.array([0.3, 0.59, 0.11])).sum(-1, keepdims=True)
    # Weathered straw thatch: the board grain becomes combed straw; old thatch greys at the surface.
    straw = np.power(lum, 0.95) * np.array([0.70, 0.56, 0.36])
    grey = np.power(lum, 1.0) * np.array([0.50, 0.47, 0.42])
    out = wood.copy()
    out[..., :3] = np.clip(straw * 0.7 + grey * 0.3, 0, 1)
    # (round 1: weathered grey-brown, not pale beige bread loaves)
    tl = _s2l(np.clip(straw * 0.3 + grey * 0.7, 0, 1))
    out[..., :3] = _l2s(tl * (0.035 / max(float(tl.mean()), 1e-4)))     # linear mean ~0.035 (sunlit, ~0.06 read as pale beige)
    T['thatch_d'] = _save(out, 'T_Norse_Thatch_D.jpg', 86)
    # Oak (the mews, frames, the Ketill works): weathered silver-grey, as old driftwood and posts go in
    # salt wind (round 1: the fresh orange pine read new and Norwegian)
    out[..., :3] = np.clip(np.power(lum, 1.05) * np.array([0.66, 0.66, 0.64]) + 0.02, 0, 1)
    T['oak_d'] = _save(out, 'T_Norse_Oak_D.jpg', 86)
    # Turf: the village's green, mottled with brown (dead grass, earth, heather) in low-frequency patches
    tf = _load(os.path.join(TEXOUT, 'T_Village_Turf_D.jpg'))
    th_, tw_ = tf.shape[:2]
    nb = _tile_noise(th_, tw_, 5, 41)[..., None]

    def mottle(lin):
        lum = (lin * np.array([0.2126, 0.7152, 0.0722])).sum(-1, keepdims=True)
        brown = lum * np.array([1.25, 0.95, 0.55])
        k = np.clip((nb - 0.38) / 0.3, 0, 1) * 0.7
        g = lin * np.array([0.92, 0.95, 0.85])
        return (g * (1 - k) + brown * k) * 0.85
    T['turf_d'] = _save(_grade(tf, mottle), 'T_Norse_Turf_D.jpg', 86)
    small = _load(ft.tex_path('wood', 'diff'), 1024)
    l2 = (small[..., :3] * np.array([0.3, 0.59, 0.11])).sum(-1, keepdims=True)
    small[..., :3] = np.clip(np.power(l2, 1.1) * np.array([0.50, 0.40, 0.27]) + 0.01, 0, 1)
    T['rope_d'] = _save(small, 'T_Norse_Rope_D.jpg', 88)
    st = _load(ft.tex_path('stone', 'diff'), 1024)
    st[..., :3] = np.clip(st[..., :3] * np.array([0.17, 0.16, 0.15]) + 0.012, 0, 1)
    T['soot_d'] = _save(st, 'T_Norse_Soot_D.jpg', 88)
    return T


def flat_material(name, colour, rough, metal):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (*colour, 1.0)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return mat


def make_materials(T):
    """Slots in kit_geom.MATS order, then norse_parts.NORSE_MATS."""
    mm = BK.make_material
    wood_d = os.path.join(TEXOUT, 'T_Village_WoodTar_D.jpg')
    grey_d = os.path.join(TEXOUT, 'T_Village_WoodGrey_D.jpg')
    mats = [
        mm(MATS[WOOD], wood_d, T['wood_n'], T['wood_arm']),
        mm(MATS[GREY], grey_d, T['wood_n'], T['wood_arm']),
        mm(MATS[STONE], T['stone_d'], T['stone_n'], T['stone_arm']),
        mm(MATS[TURF], T['turf_d'], T['turf_n'], T['turf_arm']),
        mm(MATS[GRASS], os.path.join(TEXOUT, 'T_Village_Grass_D.jpg'), rough=0.75, double=True),
        mm(NORSE_MATS[0], T['thatch_d'], T['wood_n'], rough=0.93, nor_strength=1.6),
        mm(NORSE_MATS[1], T['rope_d'], T['wood_n'], rough=0.9, nor_strength=0.6),
        flat_material(NORSE_MATS[2], (0.045, 0.040, 0.036), 0.62, 0.85),
        mm(NORSE_MATS[3], T['soot_d'], T['stone_n'], T['stone_arm']),
        mm(NORSE_MATS[4], T['oak_d'], T['wood_n'], T['wood_arm']),
        mm(NORSE_MATS[5], T['basalt_d'], T['stone_n'], T['stone_arm']),
        flat_material(NORSE_MATS[6], (0.36, 0.31, 0.235), 0.95, 0.0),   # undyed wadmal, weathered
        flat_material(NORSE_MATS[7], (0.30, 0.045, 0.03), 0.93, 0.0),    # madder red
        flat_material(NORSE_MATS[8], (0.075, 0.05, 0.035), 0.42, 0.0),   # a soaked ox-hide (glossy, dark)
    ]
    return mats


# ---------------------------------------------------------------------------
# Shared bits

def finish(m, dress, door_dir, sock):
    """Turn the model so its door faces +X (kit_houses.face_front) and turn the sockets with it."""
    face_front([m, dress], door_dir)
    ang = {'+x': 0.0, '+y': -math.pi / 2, '-x': math.pi, '-y': math.pi / 2}[door_dir]
    R = Matrix.Rotation(ang, 3, 'Z')
    out = {}
    for k in ('fire', 'smoke', 'door'):
        p = sock.get(k)
        out[k] = None if p is None else [round(c, 2) + 0.0 for c in (R @ V(p))]
    out['ridgeH'] = round(sock['ridgeH'], 2)
    return m, dress, out


def path_s_near(path, q):
    """Arc length of the path sample nearest to the plan point q."""
    q = V((q[0], q[1], 0))
    best = min(range(len(path.P)), key=lambda i: (path.P[i] - q).length)
    return path.S[best]


def offset_ring(ring, d):
    """Offset a closed CCW ring inward (d > 0) along its normals."""
    n = len(ring)
    out = []
    for k in range(n):
        t = (ring[(k + 1) % n] - ring[k - 1]).normalized()
        out.append(ring[k] - V((t.y, -t.x, 0)) * d)
    return out


def ring_grass(dress, rng, pts, closed=True, band=0.6, density=22, h=0.35):
    """Preview-only: long grass at the foot of a wall (pts CCW, outward = right of travel)."""
    seq = [V((p[0], p[1], 0)) for p in pts] + ([V((pts[0][0], pts[0][1], 0))] if closed else [])

    def on(a, b):
        d = (b - a).normalized()
        return V((d.y, -d.x, 0))
    wall_base_grass(dress, seq, rng, on, band=band, density=density, h=h)


def pent_roof(mb, x0, x1, y_hi, z_hi, y_lo, z_lo, rng, cover='turf', grass=30.0, deck_mat=GREY, thick=0.2):
    """A single-pitch roof between x0..x1 falling from (y_hi, z_hi) to (y_lo, z_lo): boards running
    down the slope, then either turf (lumpy sod with grass and a turf-retaining log at the low
    eave) or a second, overlapping layer of boards."""
    hi, lo = V((0, y_hi, z_hi)), V((0, y_lo, z_lo))
    dn = (lo - hi).normalized()
    nrm = V((1, 0, 0)).cross(dn)
    if nrm.z < 0:
        nrm = -nrm
    x = x0
    while x < x1 - 0.05:
        w = 0.18 + rng.random() * 0.1
        xc = min(x + w / 2, x1 - w / 2)
        board(mb, V((xc, y_hi, z_hi)) - dn * 0.05, V((xc, y_lo, z_lo)) + dn * 0.1, w - 0.008, 0.035, deck_mat, up=nrm,
              rng=rng, chamfer=0.005)
        x += w
    if cover == 'boards':
        x = x0 - 0.04
        while x < x1:
            w = 0.2 + rng.random() * 0.08
            xc = x + w / 2
            board(mb, V((xc, y_hi, z_hi)) + nrm * 0.05 - dn * 0.05, V((xc, y_lo, z_lo)) + nrm * 0.05 + dn * 0.18, w * 0.55,
                  0.03, deck_mat, up=nrm, rng=rng, chamfer=0.004)
            x += w
        return
    seed = rng.random() * 30
    nu = max(3, int((x1 - x0) / 0.16))
    span = (lo - hi).length
    nv = max(3, int(span / 0.16))

    def P(i, j):
        xx = x0 - 0.05 + (x1 - x0 + 0.1) * i / nu
        t = j / nv
        p = V((xx, 0, 0)) + hi.lerp(lo, t) + dn * (0.12 * t)
        e = smooth(min(1.0, min(i, nu - i) / 2.0)) * 0.7 + 0.3
        th = thick * e * (1 + 0.35 * fbm(V((xx * 0.7, t * span * 0.7, seed)), 2))
        if j == nv:
            th *= 0.4
        return p + nrm * (0.04 + th)
    f0 = len(mb.F)
    grid(mb, nu, nv, P, TURF, uv=lambda i, j: (P(i, j).x, P(i, j).y + P(i, j).z * 0.3), flip=True)
    f1 = len(mb.F)
    log(mb, V((x0, y_lo, z_lo)) + nrm * 0.12 + dn * 0.05, V((x1, y_lo, z_lo)) + nrm * 0.12 + dn * 0.05, 0.07, WOOD, rng, n=8)
    if grass > 0:
        for p, n in kit_geom.scatter_on_faces(mb, f0, f1, grass, rng):
            grass_tuft(mb, p - n * 0.01, n, rng, height=0.2 * (0.6 + rng.random() * 0.8), blades=rng.randint(4, 8),
                       lean=0.6)


def hood_finial(mb, base, rng, s=1.0, mat=WOOD):
    """A carved falcon hood on a short post (the Tíund's crest on Hettuskáli's gables): a rounded
    leather-hood dome, its beak opening to the front (+X), a braided top-knot and the two braces
    falling down the back. Nothing on it points up but the knot."""
    b = V(base)
    log(mb, b - V((0, 0, 0.5 * s)), b + V((0, 0, 0.18 * s)), 0.07 * s, mat, rng, n=8, taper=0.1, rough=0.02)
    pts = [b + V((0, 0, 0.18 * s + 0.42 * s * k / 10)) for k in range(11)]

    def pf(i, t):
        r = math.sin(math.pi * min(1.0, 0.12 + t * 0.95)) ** 0.7
        return [(a * r, c * r) for (a, c) in base_prof]
    base_prof = [(0.2 * s * math.cos(a), 0.17 * s * math.sin(a)) for a in [2 * math.pi * k / 16 for k in range(16)]]
    sweep(mb, pts, base_prof, mat, up=V((1, 0, 0)), prof_fn=pf, rng=rng)
    # beak opening: a recess band on the front
    beam(mb, b + V((0.17 * s, -0.08 * s, 0.24 * s)), b + V((0.17 * s, 0.08 * s, 0.24 * s)), 0.07 * s, 0.03 * s, mat, rng,
         up=V((1, 0, 0)))
    # top-knot: a short braided plume
    ring(mb, b + V((0, 0, 0.6 * s)), V((0, 0, 1)), 0.035 * s, 0.014 * s, rng, n=8, mat=mat)
    log(mb, b + V((0, 0, 0.58 * s)), b + V((0, 0, 0.74 * s)), 0.03 * s, mat, rng, n=6, taper=-0.6, rough=0.1)
    # the braces (two straps) down the back
    for sy in (-1, 1):
        beam(mb, b + V((-0.12 * s, sy * 0.06 * s, 0.4 * s)), b + V((-0.2 * s, sy * 0.08 * s, 0.05 * s)), 0.03 * s, 0.012 * s,
             mat, rng, up=V((-1, 0, 0.2)))


def make_person():
    """Preview-only 1.8 m figure (dark, matte) for scale: legs under a knee-length tunic, arms at
    the sides, a hooded head."""
    mb = MB()
    rng = random.Random(5)
    for sy in (-1, 1):
        log(mb, V((0, sy * 0.09, 0.0)), V((0, sy * 0.09, 0.7)), 0.065, STONE, rng, n=8, taper=-0.2, rough=0.0, wobble=0)
        log(mb, V((0, sy * 0.25, 1.4)), V((0.04, sy * 0.27, 0.78)), 0.05, STONE, rng, n=8, taper=0.2, rough=0.0, wobble=0)
    tun = [(0.55, 0.25, 0.2), (0.8, 0.21, 0.16), (1.05, 0.18, 0.13), (1.3, 0.2, 0.13), (1.44, 0.17, 0.11), (1.5, 0.07, 0.07)]
    base = prof_circle(1.0, 14)
    pts = [V((0, 0, z)) for (z, _, _) in tun]
    sweep(mb, pts, base, STONE, prof_fn=lambda i, t: [(a * tun[i][1], b * tun[i][2]) for (a, b) in base])
    hz = [(1.5, 0.05), (1.56, 0.08), (1.64, 0.105), (1.72, 0.105), (1.78, 0.08), (1.805, 0.03)]
    sweep(mb, [V((0, 0, z)) for (z, _) in hz], base, STONE, prof_fn=lambda i, t: [(a * hz[i][1], b * hz[i][1]) for (a, b) in base])
    mat = bpy.data.materials.get('PreviewPerson') or bpy.data.materials.new('PreviewPerson')
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value = (0.03, 0.03, 0.035, 1)
    bs.inputs['Roughness'].default_value = 0.8
    me = bpy.data.meshes.new('PreviewPerson')
    me.from_pydata(mb.V, [], mb.F)
    me.materials.append(mat)
    ob = bpy.data.objects.new('PreviewPerson', me)
    bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    return ob


# ---------------------------------------------------------------------------
# Cairns and Austrvarða

def cone_courses(mb, lib, r_fn, z0, z1, rng, course=(0.25, 0.4), length=(0.55, 1.15), depth=0.5, mat=STONE,
                 fine_fn=None, mat_fn=None, skip_fn=None, base=1.3, gap=0.03, core=True, core_segments=64, size_fn=None,
                 course_out=None, core_mat=STONE):
    """Coursed dry stone round a solid of revolution r_fn(z) from z0 to z1 (a cairn, Austrvarða):
    level courses, joints staggered course to course, each stone's face tipped back with the
    local batter. size_fn(z) scales stone length and course height with height (the big stones
    at the foot). Returns the course list [(z_bottom, h)]."""
    if size_fn is None:
        hs = course_heights(z1 - z0, rng, course, base)
    else:
        hs, z = [], z0
        while z < z1 - 0.06:
            h = rng.uniform(*course) * size_fn(z) * (base if not hs else 1.0)
            hs.append(h)
            z += h
        k_ = (z1 - z0) / (z - z0)
        hs = [h * k_ for h in hs]
    zb = z0
    courses = []
    for k, h in enumerate(hs):
        courses.append((zb, h))
        zc = zb + h / 2
        r = r_fn(zc) + (course_out(k) if course_out else 0.0)   # (round 2) corbelled: alternate courses stand proud
        dr = (r_fn(min(z1, zc + 0.25)) - r_fn(max(z0, zc - 0.25))) / (min(z1, zc + 0.25) - max(z0, zc - 0.25))
        lean = math.atan(-dr)
        circ = 2 * math.pi * r
        fine = fine_fn(zc) if fine_fn else True
        s = rng.random() * 0.6
        s_end = s + circ - gap
        while s < s_end - 0.12:
            ln = min(rng.uniform(*length) * (1.15 if k == 0 else 1.0) * (size_fn(zc) if size_fn else 1.0), 0.3 * r + 0.25, s_end - s)
            if ln < 0.15:
                break
            ang = (s + ln / 2) / r
            s += ln + gap
            if skip_fn and skip_fn(zc, ang):
                continue
            out = V((math.cos(ang), math.sin(ang), 0))
            dep = depth * (0.85 + rng.random() * 0.3)
            c = out * (r - dep / 2 * math.cos(lean) + (rng.random() - 0.5) * 0.03) + V((0, 0, zc))
            M = face_frame(out, lean, c, (rng.random() - 0.5) * 0.05, (rng.random() - 0.5) * 0.04)
            m_ = mat_fn(zc, ang) if mat_fn else mat
            lib.put(mb, lib.pick(rng, 'block', fine), M, (ln * (1 + dep / (2 * r)) + 0.02, dep, h * 1.05), m_, rng)
        zb += h
    if core:
        n, rows = core_segments, max(4, int((z1 - z0) / 1.0))
        su, sv = kit_geom.uvs_scale(core_mat)
        idx = [[mb.v(V((math.cos(2 * math.pi * i / n) * (r_fn(z0 + (z1 - z0) * j / rows) - depth * 0.75),
                         math.sin(2 * math.pi * i / n) * (r_fn(z0 + (z1 - z0) * j / rows) - depth * 0.75),
                         z0 + (z1 - z0) * j / rows))) for j in range(rows + 1)] for i in range(n)]
        for i in range(n):
            i1 = (i + 1) % n
            for j in range(rows):
                q = (idx[i][j], idx[i1][j], idx[i1][j + 1], idx[i][j + 1])
                uv = tuple((mb.V[k][0] * su + mb.V[k][1] * su, mb.V[k][2] * sv) for k in q)
                mb.face(q, uv, core_mat)
    return courses


def pile(mb, lib, r_fn, H, rng, size=(0.32, 0.55), fine=True, z_top=None):
    """A heap of rounded field stones round the profile r_fn(z), layer by layer (a waymarker)."""
    z = 0.0
    while z < H - 0.15:
        r = r_fn(z)
        s_mean = size[1] - (size[1] - size[0]) * (z / H)
        h = s_mean * 0.62
        circ = 2 * math.pi * max(r, 0.05)
        n = max(3, int(circ / (s_mean * 0.85)))
        ph = rng.random() * 6.28
        for i in range(n):
            ang = ph + 2 * math.pi * (i + rng.random() * 0.3) / n
            s = s_mean * (0.8 + rng.random() * 0.45)
            out = V((math.cos(ang), math.sin(ang), 0))
            c = out * max(0.0, r - s * 0.32) + V((0, 0, z + h * 0.5))
            M = Matrix.Translation(c) @ Matrix.Rotation(ang + (rng.random() - 0.5) * 0.8, 4, 'Z') @ \
                Matrix.Rotation((rng.random() - 0.5) * 0.4, 4, 'X')
            lib.put(mb, lib.pick(rng, 'round', fine), M, (s * 1.1, s * 0.85, s * 0.66), STONE, rng)
        z += h * 0.82


def cairn_a(rng):
    """A 2.5 m waymarker of rounded field stones, a flat offering stone at its foot."""
    m, dress = MB(), MB()
    lib = LIB()
    H = 2.5

    def r_fn(z):
        return 1.25 * (1 - z / (H + 0.25)) ** 0.85
    pile(m, lib, r_fn, H - 0.3, rng)
    # core (never seen; closes the gaps)
    pts = [V((0, 0, z)) for z in np.linspace(0.0, H - 0.4, 8)]
    sweep(m, pts, prof_circle(1.0, 16), STONE, prof_fn=lambda i, t: [(a * max(0.05, r_fn(t * (H - 0.4)) - 0.25),
                                                                      b * max(0.05, r_fn(t * (H - 0.4)) - 0.25))
                                                                     for (a, b) in prof_circle(1.0, 16)], rng=rng)
    # the top: a pointed upright stone on a ring of small ones
    lib.put(m, lib.pick(rng, 'round', True), Matrix.Translation((0.02, 0, H - 0.25)) @ Matrix.Rotation(0.3, 4, 'Z'),
            (0.34, 0.28, 0.5), STONE, rng)
    # offering stone: a flat slab on two chocks at the foot, to the front
    for y in (-0.28, 0.28):
        lib.put(m, lib.pick(rng, 'round', True), Matrix.Translation((1.75, y, 0.08)), (0.22, 0.2, 0.18), STONE, rng)
    lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation((1.75, 0, 0.22)) @ Matrix.Rotation(math.pi / 2, 4, 'Z'),
            (0.85, 0.6, 0.11), STONE, rng)
    rubble(dress, lib, (0, 0, 0), 2.2, 10, rng, 0.12, 0.3)
    ground_grass(dress, V((0, 0, 0)), 2.6, rng, density=18, h=0.35, avoid=lambda p: p.length < 1.3 or (p.x > 1.4 and abs(p.y) < 0.6))
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=None, ridgeH=H))


def cairn_b(rng):
    """A 5 m settlement cairn: coursed dry stone round a battered cone, a fire-pit of upright
    kerb stones on the paved top (fire at 5.2 m), a few soot marks on the lee side, step stones
    up the front for the fire's keeper."""
    m, dress = MB(), MB()
    lib = LIB()
    Ht = 4.95
    lee = math.radians(200)

    def r_fn(z):
        return 1.15 + 1.45 * (1 - z / Ht) ** 1.25

    def mat_fn(z, ang):
        if z > Ht - 1.3 and math.cos(ang - lee) > 0.45 - (z - Ht + 1.3) * 0.25:
            return SOOT if rng.random() < 0.85 else STONE
        return STONE
    cone_courses(m, lib, r_fn, 0.0, Ht, rng, course=(0.22, 0.32), length=(0.4, 0.85), depth=0.42, mat_fn=mat_fn)
    # paving and the pit
    flagstones(m, V((0, 0, Ht + 0.02)), 1.15, rng, size=0.55)
    n = 9
    for i in range(n):
        a = 2 * math.pi * i / n + rng.random() * 0.15
        out = V((math.cos(a), math.sin(a), 0))
        M = face_frame(out, -0.15, out * 0.66 + V((0, 0, Ht + 0.15)), (rng.random() - 0.5) * 0.2)
        lib.put(m, lib.pick(rng, 'round', True), M, (0.46, 0.3, 0.3), SOOT if i % 3 == 0 else STONE, rng)
    # ash and charcoal bed
    pts = [V((0, 0, Ht + 0.06)), V((0, 0, Ht + 0.16))]
    sweep(m, pts, prof_circle(0.5, 14, rng, 0.05), SOOT, rng=rng)
    for k in range(5):  # charred stick ends
        a = rng.random() * 6.28
        p0 = V((math.cos(a) * 0.35, math.sin(a) * 0.35, Ht + 0.2))
        log(m, p0, p0 * -0.2 + V((0, 0, Ht + 0.24)), 0.035, SOOT, rng, n=6)
    # step stones up the front (+X), a gentle spiral
    for i, z in enumerate((0.55, 1.15, 1.75, 2.35, 2.95, 3.55, 4.15)):
        a = math.radians(-24 + i * 9)
        out = V((math.cos(a), math.sin(a), 0))
        r = r_fn(z)
        M = face_frame(out, 0.0, out * (r + 0.05) + V((0, 0, z + 0.07)), math.pi / 2)
        lib.put(m, lib.pick(rng, 'block', True), M, (0.5, 0.75, 0.14), STONE, rng)
    rubble(dress, lib, (0, 0, 0), 3.4, 14, rng, 0.12, 0.35)
    ground_grass(dress, V((0, 0, 0)), 3.6, rng, density=14, h=0.35, avoid=lambda p: p.length < 2.35)
    return finish(m, dress, '+x', dict(fire=(0, 0, 5.2), smoke=None, door=None, ridgeH=Ht + 0.3))


def austrvarda_a(rng):
    """Austrvarða: a 40 m tapering dry-stone cone in broch courses (base 24 m across, top 6 m,
    mean batter ~12 deg) standing on a turfed ring terrace, a timber walkway spiralling two turns
    round it on cantilevered beams with a rope rail, an iron fire-basket on a short mast at the top
    (fire at 41.5 m). Cold: no soot, no fire, nothing inside. One squat cone, no figure."""
    m, dress = MB(), MB()
    lib = LIB()
    # (critique round 1: the first cone was a tall 3:1 pale bullet; the brief is a single squat,
    # wide-based cone) (round 2: still a white lighthouse or beehive) base 48 m across for 37 m of height,
    # a STEPPED profile: corbelled ledges every ~6 m and alternate courses standing 10 cm proud so every
    # course casts a shadow line; dark basalt with grey-green lichen; a 10 m top
    H, R0, R1 = 37.0, 24.0, 5.0
    STEP, LEDGE = 6.2, 0.32

    def r_smooth(z):
        return R1 + (R0 - R1) * max(0.0, 1 - z / H) ** 1.15

    def r_fn(z):
        # the cone's own batter, with a corbelled ledge every 6.2 m: each tier starts LEDGE proud and draws
        # back in to the batter by its top (a sawtooth on the profile, not a stack of drums)
        k = math.floor(z / STEP)
        return r_smooth(z) + LEDGE * (1.0 - (z - k * STEP) / STEP)
    phi0 = math.radians(-8.0)              # the walkway's foot, just right of the front (+X)
    turns = 1.5
    Ht = 1.15                              # the ring terrace round the foot (a broch's apron)
    zw0, zw1 = Ht + 0.42, H
    width = 1.8

    def walk(u):
        """Walkway centre-line parameter u in [0, 1] -> (angle, deck z)."""
        return phi0 + 2 * math.pi * turns * u, zw0 + (zw1 - zw0) * u

    def skip(zc, ang):
        return zc < Ht - 0.1               # buried in the terrace
    def mat_fn(z, ang):
        # moss creeping up the shaded foot (turf on the lowest courses, thinning upward)
        if z < 3.0 and rng.random() < 0.45 * (1 - z / 3.0) * (0.6 + 0.4 * math.cos(ang - math.pi * 0.75)):
            return TURF
        return BASALT
    # irregular slab courses (0.18-0.55 m), wider joints, so it reads laid by hand and not as brick
    cone_courses(m, lib, r_fn, 0.0, H, rng, course=(0.18, 0.55), length=(0.6, 1.6), depth=0.6, gap=0.07,
                 fine_fn=lambda z: z < Ht + 0.8, skip_fn=skip, base=1.25, size_fn=lambda z: 1.35 - 0.45 * z / H,
                 mat_fn=mat_fn, core_segments=64, course_out=lambda k: 0.10 if k % 2 else 0.0, core_mat=BASALT)
    # the terrace: a battered dry-stone revetment ringing the foot, turf on top; it widens the base
    # the eye reads (24 m cone on a 29 m platform) and the walkway starts from it
    Ra = R0 + 1.2
    ring_ = [V((math.cos(2 * math.pi * k / 256) * Ra, math.sin(2 * math.pi * k / 256) * Ra, 0)) for k in range(256)]
    phi_s = phi0 - 0.16
    s_steps = (phi_s % (2 * math.pi)) * Ra
    drystone_wall(m, lib, Path(ring_, closed=True), rng, Ht, 2.7, 2.5, faces=(1,), course=(0.24, 0.34),
                  length=(0.55, 1.1), depth=0.5, top='turf', grass=5.0, cheeks=False, mat=BASALT, core_mat=BASALT)
    # steps up the terrace face, beside the walkway's foot
    out_s = V((math.cos(phi_s), math.sin(phi_s), 0))
    tg_s = V((-out_s.y, out_s.x, 0))
    for k in range(4):
        r = Ra + 1.3 + 0.46 * (3 - k)
        hk = (k + 1) * Ht / 4
        c = out_s * (r + 0.25) + V((0, 0, hk / 2))
        lib.put(m, lib.pick(rng, 'block', True), basis(-tg_s, out_s, UP, c), (1.5, 0.56, hk * 1.02), STONE, rng)
    rubble(dress, lib, (0, 0, 0), R0 + 4.0, 40, rng, 0.2, 0.6)
    # a rubble skirt over the old plinth's flat disc: fallen and spare stones out to ~10 m from the foot
    for _ in range(80):
        a = rng.random() * 6.283
        r = Ra + 2.2 + 7.0 * rng.random() ** 1.6
        sz = 0.25 + 0.7 * rng.random() ** 2
        M = Matrix.Translation(V((math.cos(a) * r, math.sin(a) * r, sz * 0.16))) @ Matrix.Rotation(rng.random() * 6.28, 4, 'Z')
        lib.put(m, lib.pick(rng, 'round', False), M, (sz, sz * (0.6 + rng.random() * 0.4), sz * 0.5), STONE, rng)
    # top: paving, a low kerb with a gap where the walkway lands
    flagstones(m, V((0, 0, H + 0.02)), R1 - 0.3, rng, size=0.8)
    land = walk(1.0)[0]
    k = 0.0
    while k < 2 * math.pi - 0.05:
        a = k + 0.09
        da = abs(math.atan2(math.sin(a - land), math.cos(a - land)))
        if da > 0.42:
            out = V((math.cos(a), math.sin(a), 0))
            M = face_frame(out, 0.0, out * (R1 - 0.18) + V((0, 0, H + 0.2)), (rng.random() - 0.5) * 0.1)
            lib.put(m, lib.pick(rng, 'block', True), M, (0.5, 0.32, 0.4), STONE, rng)
        k += 0.19
    # mast and fire-basket (wrought iron), empty and cold
    zb, zt = H + 1.32, H + 2.6
    sweep(m, [V((0, 0, H - 0.1)), V((0, 0, zb))], prof_circle(0.075, 12), IRON, rng=rng)
    lib.put(m, lib.pick(rng, 'round', True), Matrix.Translation((0, 0, H + 0.12)), (0.6, 0.6, 0.3), STONE, rng)
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        out = V((math.cos(a), math.sin(a), 0))
        sweep(m, [out * 0.75 + V((0, 0, H + 0.04)), out * 0.05 + V((0, 0, zb - 0.32))], prof_rect(0.035, 0.035), IRON, rng=rng)
    rb, rt = 0.6, 1.25                     # a 2.5 m iron basket (round 1: the first read as a candle)
    for z, r in ((zb, rb), (zb + 0.42, (rb + rt) / 2 + 0.03), (zt, rt)):
        pts = [V((math.cos(2 * math.pi * k / 28) * r, math.sin(2 * math.pi * k / 28) * r, z)) for k in range(29)]
        sweep(m, pts, prof_rect(0.04, 0.025), IRON, rng=rng, cap0=False, cap1=False)
    for i in range(14):
        a = 2 * math.pi * i / 14
        out = V((math.cos(a), math.sin(a), 0))
        pts = [out * (rb + (rt - rb) * (t ** 0.8)) + V((0, 0, zb + (zt - zb) * t)) for t in np.linspace(0, 1, 7)]
        sweep(m, pts, prof_rect(0.028, 0.028), IRON, rng=rng)
    for i in range(6):  # the grate
        a = 2 * math.pi * i / 6
        out = V((math.cos(a), math.sin(a), 0))
        sweep(m, [out * rb + V((0, 0, zb)), -out * rb + V((0, 0, zb))], prof_rect(0.03, 0.03), IRON, rng=rng)
    # the walkway
    L_mid = sum(2 * math.pi * (r_fn(walk(u)[1]) + width / 2) * turns / 200 for u in np.linspace(0, 1, 200))
    nb = int(L_mid / 1.45)
    beams = []
    for i in range(nb + 1):
        u = i / nb
        a, z = walk(u)
        out = V((math.cos(a), math.sin(a), 0))
        r = r_fn(z)
        zb_ = z - 0.16
        beam(m, out * (r - 0.6) + V((0, 0, zb_)), out * (r + width + 0.16) + V((0, 0, zb_)), 0.16, 0.2, WOOD, rng)
        # knee brace back into the stone
        zs = max(0.2, zb_ - 1.0)
        beam(m, out * (r + width * 0.75) + V((0, 0, zb_ - 0.1)), out * (r_fn(zs) - 0.05) + V((0, 0, zs)), 0.11, 0.11, WOOD, rng,
             up=V((0, 0, 1)).cross(out))
        beams.append((u, a, z, out, r))
    nseg = int(L_mid / 0.6)
    for b in range(5):
        pts, ups = [], []
        for i in range(nseg + 1):
            u = i / nseg
            a, z = walk(u)
            out = V((math.cos(a), math.sin(a), 0))
            pts.append(out * (r_fn(z) + 0.1 + (b + 0.5) * (width - 0.12) / 5) + V((0, 0, z - 0.035)))
        sweep(m, pts, prof_rect(width / 5 - 0.03, 0.05, 0.006), WOOD, rng=rng)
    # cleats across the deck (footing on the slope)
    ncl = int(L_mid / 0.42)
    for i in range(1, ncl):
        u = i / ncl
        a, z = walk(u)
        out = V((math.cos(a), math.sin(a), 0))
        r = r_fn(z)
        board(m, out * (r + 0.12) + V((0, 0, z + 0.01)), out * (r + width - 0.06) + V((0, 0, z + 0.01)), 0.05, 0.035, GREY,
              rng=rng, chamfer=0.004)
    # rail: posts at the beam ends, two rope rails threaded along them
    tops, mids = [], []
    for (u, a, z, out, r) in beams:
        p = out * (r + width + 0.05)
        post(m, p, z - 0.35, z + 1.05, 0.09, WOOD, rng)
        tops.append(p + V((0, 0, z + 0.98)))
        mids.append(p + V((0, 0, z + 0.5)))
    for line in (tops, mids):
        pts = []
        for a_, b_ in zip(line, line[1:]):
            pts += sag(a_, b_, 0.06, 4)[:-1]
        pts.append(line[-1])
        rope(m, pts, 0.02, rng)
    door_p = out_s * (Ra + 3.5)
    ground_grass(dress, V((0, 0, 0)), Ra + 6, rng, density=1.0, h=0.4, avoid=lambda p: p.length < Ra + 1.4)
    return finish(m, dress, '+x', dict(fire=(0, 0, zb + 0.2), smoke=None, door=(door_p.x, door_p.y, 0.0), ridgeH=H))


# ---------------------------------------------------------------------------
# Blackhouses and bothies

def blackhouse_unit(m, dress, lib, rng, a, b, x0=0.0, H=1.9, T_base=1.8, T_top=1.5, z_ridge=3.45, n=3.2,
                    doors=(), clip=None, cover='thatch', thick=0.42, course_fn=None):
    """One blackhouse cell centred at x0: a battered outer skin of dry stone round an earth core
    (the wall top a grassed ledge), rounded ends, a hipped thatch resting on the wall's inner edge,
    roped down with stone weights. doors: (x, width, height) on the +y side. clip(p) -> True drops
    wall where another cell already stands. Returns the wall Path and the Thatch."""
    ring = superellipse(a - T_base / 2, b - T_base / 2, n, 160)
    ring = [p + V((x0, 0, 0)) for p in ring]
    if clip:
        keep = [not clip(p) for p in ring]
        if not all(keep):
            k0 = keep.index(False)
            # rotate so the run of kept points is contiguous: start right after the clipped run
            k1 = k0
            while not keep[k1 % len(ring)]:
                k1 += 1
            seq = [ring[(k1 + i) % len(ring)] for i in range(len(ring)) if keep[(k1 + i) % len(ring)]]
            path = Path(seq, closed=False)
        else:
            path = Path(ring, closed=True)
    else:
        path = Path(ring, closed=True)
    ops = []
    for (dx, w, h) in doors:
        s = path_s_near(path, (dx, b))
        ops.append((s, w, h))
    wall = drystone_wall(m, lib, path, rng, H, T_base, T_top, faces=(1,), course=(0.22, 0.34), length=(0.45, 0.95),
                         depth=0.45, openings=ops, top='turf', grass=28.0, cheeks=False, course_fn=course_fn)
    ring_grass(dress, rng, offset_ring(ring, -T_base / 2 - 0.05), closed=True, band=0.6, density=16)
    # thatch on the inner edge of the wall top
    inner = superellipse(a - T_base / 2 - T_top / 2 + 0.3, b - T_base / 2 - T_top / 2 + 0.3, n, 200)
    inner = [p + V((x0, 0, 0)) for p in NP.resample(inner, 0.07, closed=True)]
    bi = b - T_base / 2 - T_top / 2 + 0.3
    th = Thatch(inner, H + 0.06, (a - T_base / 2 - T_top / 2 + 0.3) - bi * 1.05, z_ridge, rng, thick=thick, x0=x0,
                mat=TURF if cover == 'turf' else None)
    f0 = len(m.F)
    th.build(m, rng)
    if cover == 'turf':
        # (M3 round 2: the turf roofs read as oatmeal ribbed thatch) living turf: grass all over the sod,
        # and a fringe of longer grass hanging off the eaves
        f1 = len(m.F)
        for p_, n_ in kit_geom.scatter_on_faces(m, f0, f1, 14.0, rng):
            if n_.z > 0.15:
                grass_tuft(dress, p_ - n_ * 0.01, n_, rng, height=0.16 * (0.6 + rng.random() * 0.9), blades=rng.randint(4, 7), lean=0.5)
        for k in range(0, th.n, 2):
            e, o = th.E[k], th.out[k]
            p_ = V((e.x, e.y, th.z_e + th.thick * 0.55)) + o * (th.thick * 0.55 + 0.05)
            grass_tuft(dress, p_, (o * 0.8 + V((0, 0, -0.35))).normalized(), rng, height=0.24 + 0.16 * rng.random(),
                       blades=rng.randint(5, 9), lean=0.9)
    if cover != 'turf':
        th.ropes(m, lib, rng, spacing=0.55, ledge_out=0.42, z_ledge=H + 0.14)
    # door passages: leaf set back in the thick wall, flag threshold
    for (s, w, h) in ops:
        p, tg, nrm = path.at(s)
        out = p + nrm * (wall['T'](0.6) / 2)
        door(m, wall_frame(out - nrm * 0.45, nrm), w - 0.18, h - 0.06, rng, depth=0.35, lintel_ext=0.05)
        lib.put(m, lib.pick(rng, 'block', True), basis(-tg, nrm, UP, out - nrm * 0.1 + V((0, 0, 0.04))),
                (w + 0.1, 0.9, 0.1), STONE, rng)
    return path, th, wall, ops


def blackhouse_a(rng):
    """Blackhouse: thick double dry-stone walls round an earth core, rounded ends, a low thatch roped
    down with stone weights, one low door in the long side, no chimney (the smoke finds its way
    through the thatch)."""
    m, dress = MB(), MB()
    lib = LIB()
    a, b = 6.2, 3.5
    door_x = 1.1
    path, th, wall, ops = blackhouse_unit(m, dress, lib, rng, a, b, doors=((door_x, 0.95, 1.5),))
    p, tg, nrm = path.at(ops[0][0])
    door_p = p + nrm * (wall['T'](0.0) / 2 + 0.05)
    peat_stack(m, lib, V((-a - 0.9, -0.3, 0)), math.pi / 2, rng, L=1.8, D=0.9, H=1.05)
    barrel(m, V((door_x + 1.0, b + 0.45, 0)), rng, r=0.26, h=0.7)
    rubble(dress, lib, (0, 0, 0), 9.0, 12, rng, 0.12, 0.35)
    return finish(m, dress, '+y', dict(fire=None, smoke=(-1.0, 0, th.z_r), door=(door_p.x, door_p.y, 0.0), ridgeH=th.z_r))


def blackhouse_b(rng):
    """The long blackhouse with its byre: the dwelling and, against its east end, a lower byre cell
    sharing the end wall, its own hipped thatch, a wider byre door."""
    m, dress = MB(), MB()
    lib = LIB()
    a, b, n = 6.6, 3.5, 3.2
    ab, bb = 4.4, 3.15
    xb = a + ab - 1.75

    def inside_main(p):
        return (abs(p.x / a) ** n + abs(p.y / b) ** n) < 0.97
    path, th, wall, ops = blackhouse_unit(m, dress, lib, rng, a, b, doors=((-1.4, 0.95, 1.5),))
    pb, thb, wallb, opsb = blackhouse_unit(m, dress, lib, rng, ab, bb, x0=xb, H=1.7, z_ridge=3.0, doors=((xb + 0.5, 1.25, 1.45),),
                                           clip=inside_main)
    p, tg, nrm = path.at(ops[0][0])
    door_p = p + nrm * (wall['T'](0.0) / 2 + 0.05)
    peat_stack(m, lib, V((-a - 0.95, 0.6, 0)), math.pi / 2, rng, L=2.2, D=1.0, H=1.15)
    rubble(dress, lib, (4, 0, 0), 13.0, 16, rng, 0.12, 0.35)
    return finish(m, dress, '+y', dict(fire=None, smoke=(-1.8, 0, th.z_r), door=(door_p.x, door_p.y, 0.0), ridgeH=th.z_r))


def kailyard(m, dress, lib, rng, c, r=2.6):
    """A kailyard: a small round dry-stone enclosure, turf-topped, for kale out of the wind."""
    ring_ = [V((c[0] + math.cos(2 * math.pi * k / 72) * r, c[1] + math.sin(2 * math.pi * k / 72) * r, 0)) for k in range(72)]
    drystone_wall(m, lib, Path(ring_, closed=True), rng, 1.0, 0.65, 0.5, faces=(1, -1), course=(0.18, 0.3),
                  length=(0.3, 0.7), depth=0.3, top='turf', grass=20.0, cheeks=False)
    for k in range(9):   # rows of kale stumps
        p = V((c[0] + (k % 3 - 1) * 0.9, c[1] + (k // 3 - 1) * 0.9, 0.0))
        sweep(m, [p, p + V((0, 0, 0.35))], prof_circle(0.12, 6), TURF, rng=rng)


def midden(m, lib, rng, c):
    """The midden by the door: a low heap of shell, bone, ash and turf."""
    for _ in range(14):
        a = rng.random() * 6.283
        r = 1.1 * math.sqrt(rng.random())
        sz = 0.35 + 0.35 * rng.random()
        M = Matrix.Translation(V((c[0] + math.cos(a) * r, c[1] + math.sin(a) * r, 0.05))) @ Matrix.Rotation(rng.random() * 6.28, 4, 'Z')
        lib.put(m, lib.pick(rng, 'round', False), M, (sz, sz * 0.8, sz * 0.45), SOOT if rng.random() < 0.5 else TURF, rng)


def turfhouse(rng, a, b, door_x, byre=False):
    """The turf longhouse (round 1: in place of the open-stilt halls and the log cabins): bow-sided dry-
    stone walls round an earth core with a grassed top, a heavy hipped turf roof with thick layered
    eaves, a low door in the long side, a peat stack, a kailyard and a midden."""
    m, dress = MB(), MB()
    lib = LIB()
    # (M3 round 2: the walls read as uniform pale "pillow" stones) turf-and-stone: a stone footing, then
    # courses of slanting turf sods, herringbone (alternate courses lean opposite ways), every third a
    # stone course again
    def turf_courses(k):
        if k == 0 or k % 3 == 0:
            return None
        return (TURF, 0.55 if (k // 3 + k) % 2 else -0.55)
    path, th, wall, ops = blackhouse_unit(m, dress, lib, rng, a, b, H=1.75, T_base=1.6, T_top=1.35, z_ridge=4.3 if not byre else 4.6,
                                          n=2.3, doors=((door_x, 1.0, 1.6),), cover='turf', thick=0.62, course_fn=turf_courses)
    p, tg, nrm = path.at(ops[0][0])
    door_p = p + nrm * (wall['T'](0.0) / 2 + 0.05)
    peat_stack(m, lib, V((-a - 1.0, -0.4, 0)), math.pi / 2, rng, L=2.0, D=0.95, H=1.1)
    kailyard(m, dress, lib, rng, (-a * 0.3, -b - 2.6), r=1.8 if not byre else 2.3)   # behind, out of the door's way
    midden(m, lib, rng, (door_x + 2.6, b + 1.3))
    if byre:
        barrel(m, V((door_x - 1.2, b + 0.5, 0)), rng, r=0.26, h=0.7)
    rubble(dress, lib, (0, 0, 0), a + 3.0, 14, rng, 0.12, 0.35)
    return finish(m, dress, '+y', dict(fire=None, smoke=(-1.0, 0, th.z_r), door=(door_p.x, door_p.y, 0.0), ridgeH=th.z_r))


def turfhouse_a(rng):
    return turfhouse(rng, 7.2, 3.7, 1.2)


def turfhouse_b(rng):
    return turfhouse(rng, 10.0, 4.1, -1.6, byre=True)


def bothy(m, dress, lib, rng, Lc=3.9, Wc=2.9, He=1.5, Hr=2.3, T=0.8, door_w=0.75, door_h=1.25):
    """A shieling bothy: a tiny dry-stone hut with rounded corners and stone gables, a turf roof
    on a board deck, a low door in the front (+X) gable."""
    hl, hw = Lc / 2, Wc / 2
    rf = GableRoof(Lc + T * 0.6, Wc, He, Hr, oe=T / 2 + 0.12, og=0.22, sag=0.05, rng=rng)
    corners = [V((hl, -hw, 0)), V((hl, hw, 0)), V((-hl, hw, 0)), V((-hl, -hw, 0))]
    # closed CCW ring through the wall centre, corners rounded
    ring = fillet_path(corners + [corners[0]], 0.55, ds=0.1, closed=False)
    path = Path(ring[:-1], closed=True)

    def H_fn(s):
        p, _, _ = path.at(s)
        if abs(p.x) > hl - 0.35:
            return max(He, rf.z(p.x, p.y) - 0.14)
        return He
    s_door = path_s_near(path, (hl, 0.0))
    wall = drystone_wall(m, lib, path, rng, He, T + 0.12, T - 0.1, faces=(1, -1), course=(0.18, 0.3), length=(0.35, 0.75),
                         depth=0.36, openings=[(s_door, door_w + 0.2, door_h)], H_fn=H_fn, top=None, cheeks=False)
    roof_frame(m, rf, rng)
    turf_roof(m, rf, rng, thick=0.24, grass_density=60, grass_h=0.2)
    p, tg, nrm = path.at(s_door)
    door(m, wall_frame(p + nrm * (wall['T'](0.5) / 2 - 0.12), nrm), door_w, door_h - 0.05, rng, depth=0.4, lintel_ext=0.05)
    ring_grass(dress, rng, offset_ring(ring[:-1], -T / 2 - 0.05), band=0.5, density=18)
    return rf, path, wall, p + nrm * (wall['T'](0.0) / 2 + 0.05)


def bothy_a(rng):
    """The shieling bothy: a tiny dry-stone hut with a turf roof and a peat stack by the door."""
    m, dress = MB(), MB()
    lib = LIB()
    rf, path, wall, door_p = bothy(m, dress, lib, rng)
    peat_stack(m, lib, V((3.0, 1.1, 0)), 0.0, rng, L=1.5, D=0.85, H=1.0)
    for i in range(3):
        rock(m, V((2.55 + i * 0.3, (rng.random() - 0.5) * 0.25, 0.0)), (0.5, 0.7, 0.16), rng)
    rubble(dress, lib, (0, 0, 0), 5.0, 10, rng, 0.1, 0.3)
    top = rf.Hr0 + 0.3
    return finish(m, dress, '+x', dict(fire=None, smoke=(-0.4, 0, top), door=(door_p.x, door_p.y, 0.0), ridgeH=top))


def bothy_b(rng):
    """The bothy with a lean-to on its long side: the lookout's (or a picket's) shelter - a turfed
    pent roof on posts, a stone windbreak, a log bench and a signal horn on a peg."""
    m, dress = MB(), MB()
    lib = LIB()
    Lc, Wc = 4.3, 3.0
    rf, path, wall, door_p = bothy(m, dress, lib, rng, Lc=Lc, Wc=Wc, He=1.65, Hr=2.45)
    y_hi, z_hi = -Wc / 2 - 0.35, 1.72
    y_lo, z_lo = -Wc / 2 - 2.3, 1.38
    x0, x1 = -Lc / 2 - 0.1, Lc / 2 - 0.3
    for x in (x0 + 0.15, (x0 + x1) / 2, x1 - 0.1):
        log(m, V((x, y_lo + 0.12, -0.1)), V((x, y_lo + 0.12, z_lo - 0.02)), 0.07, WOOD, rng, n=8)
    log(m, V((x0 - 0.1, y_lo + 0.12, z_lo - 0.02)), V((x1 + 0.1, y_lo + 0.12, z_lo - 0.02)), 0.07, WOOD, rng, n=8)
    pent_roof(m, x0, x1, y_hi, z_hi, y_lo, z_lo, rng, cover='turf', grass=40)
    # windbreak: a low dry-stone wall closing the lean-to's west end
    wb = Path([V((x0 - 0.2, -Wc / 2 - 0.55, 0)), V((x0 - 0.2, y_lo - 0.1, 0))])
    drystone_wall(m, lib, wb, rng, 1.05, 0.6, 0.45, faces=(1, -1), course=(0.18, 0.28), length=(0.3, 0.6), depth=0.3, top='turf')
    log(m, V((x0 + 0.5, -Wc / 2 - 0.9, 0.42)), V((x1 - 0.6, -Wc / 2 - 0.9, 0.42)), 0.13, WOOD, rng, n=10, flat=0.3)
    for x in (x0 + 0.7, x1 - 0.8):
        rock(m, V((x, -Wc / 2 - 0.9, 0.15)), (0.35, 0.35, 0.32), rng)
    # the horn on a peg in the post
    hp = V((x1 - 0.1, y_lo + 0.25, 1.15))
    pts = [hp + V((0, 0.02 * k, -0.04 * k * k)) for k in range(7)]
    sweep(m, pts, prof_circle(0.04, 8), GREY, prof_fn=lambda i, t: [(a * (0.4 + 1.2 * t), b * (0.4 + 1.2 * t)) for (a, b) in prof_circle(0.04, 8)], rng=rng)
    peat_stack(m, lib, V((3.1, 1.3, 0)), 0.0, rng, L=1.3, D=0.8, H=0.9)
    rubble(dress, lib, (0, 0, 0), 5.5, 10, rng, 0.1, 0.3)
    top = rf.Hr0 + 0.3
    return finish(m, dress, '+x', dict(fire=None, smoke=(-0.4, 0, top), door=(door_p.x, door_p.y, 0.0), ridgeH=top))


# ---------------------------------------------------------------------------
# Working buildings

def ropewalk_a(rng):
    """A 60 m rope-walk: a long, low, open-sided shed on posts under a turf-on-board roof, the
    spinning wheel and its whirl-post at the door end (+X), strands and a laid rope running the
    length over T-trestles, coils of finished rope."""
    m, dress = MB(), MB()
    lib = LIB()
    L, W, He, Hr = 60.0, 4.0, 2.15, 2.85
    hl, hw = L / 2, W / 2
    rf = GableRoof(L, W, He, Hr, oe=0.45, og=0.35, sag=0.08, rng=rng)
    xs = [-hl + 3.0 * i for i in range(21)]
    for x in xs:
        for sy in (-1, 1):
            p = V((x, sy * (hw - 0.12), 0))
            lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation(p + V((0, 0, 0.08))), (0.42, 0.42, 0.2), STONE, rng)
            post(m, p, 0.17, He - 0.14, 0.17, WOOD, rng)
            if abs(x) < hl - 0.1:
                for dx in (-1, 1):
                    beam(m, p + V((dx * 0.08, 0, He - 0.75)), p + V((dx * 0.6, 0, He - 0.16)), 0.09, 0.09, WOOD, rng,
                         up=V((0, 1, 0)))
        if int(round((x + hl) / 3.0)) % 2 == 0:
            beam(m, V((x, -hw - 0.1, He - 0.05)), V((x, hw + 0.1, He - 0.05)), 0.15, 0.18, WOOD, rng)
    roof_frame(m, rf, rng)
    turf_roof(m, rf, rng, thick=0.22, res=0.2, grass_density=11, grass_h=0.2)
    # trestles down the middle; strands and the laid rope over them
    tx = [-hl + 2.0 + 4.5 * i for i in range(13)]
    for x in tx:
        post(m, V((x, 0, 0)), -0.1, 1.05, 0.1, GREY, rng)
        beam(m, V((x, -0.45, 1.08)), V((x, 0.45, 1.08)), 0.08, 0.06, GREY, rng)
        for k in range(5):
            y = -0.36 + 0.18 * k
            log(m, V((x, y, 1.1)), V((x, y, 1.24)), 0.012, GREY, rng, n=5, taper=0, rough=0, wobble=0)
        for sy in (-1, 1):
            beam(m, V((x, 0, 0.35)), V((x, sy * 0.35, -0.05)), 0.06, 0.06, GREY, rng, up=V((1, 0, 0)))
    x_wheel = hl - 1.2
    for k, (y, r) in enumerate(((-0.27, 0.012), (-0.09, 0.012), (0.09, 0.012), (0.27, 0.026))):
        pts = [V((x_wheel - 0.6, y * 0.4, 1.32))]
        for a_, b_ in zip(tx[::-1], tx[::-1][1:]):
            pts += sag(V((a_, y, 1.14 + r)), V((b_, y, 1.14 + r)), 0.05, 4)[:-1]
        pts.append(V((tx[0] - 1.5, 0, 0.75)))
        rope(m, pts, r, rng, sides=6 if r > 0.02 else 4)
    # the spinning wheel: a big wheel on an A-frame, a band to the whirls on the whirl-post
    wc = V((hl + 0.4, -0.9, 1.15))
    R = 0.85
    pts = [wc + V((0, math.cos(t) * R, math.sin(t) * R)) for t in np.linspace(0, 2 * math.pi, 41)]
    sweep(m, pts, prof_rect(0.08, 0.06, 0.008), WOOD, up=V((1, 0, 0)), rng=rng, cap0=False, cap1=False)
    for k in range(8):
        t = math.pi * k / 4
        beam(m, wc, wc + V((0, math.cos(t) * R, math.sin(t) * R)), 0.04, 0.03, WOOD, rng, up=V((1, 0, 0)))
    log(m, wc - V((0.25, 0, 0)), wc + V((0.3, 0, 0)), 0.06, WOOD, rng, n=8, taper=0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            beam(m, wc + V((sx * 0.2, 0, 0)), wc + V((sx * 0.35, sy * 0.55, -1.15)), 0.08, 0.08, WOOD, rng, up=V((1, 0, 0)))
    beam(m, wc + V((0.3, 0, 0)), wc + V((0.3, 0.0, -0.32)), 0.04, 0.04, WOOD, rng, up=V((1, 0, 0)))
    beam(m, wc + V((0.3, 0, -0.32)), wc + V((0.55, 0.0, -0.32)), 0.04, 0.04, WOOD, rng)
    wp = V((x_wheel - 0.6, 0.0, 0.0))
    post(m, wp, 0.0, 1.6, 0.16, WOOD, rng)
    beam(m, wp + V((0, -0.5, 1.32)), wp + V((0, 0.5, 1.32)), 0.06, 0.28, WOOD, rng, up=V((1, 0, 0)))
    for y in (-0.27, -0.09, 0.09, 0.27):
        log(m, wp + V((-0.04, y * 0.4, 1.32)), wp + V((-0.25, y * 0.4, 1.32)), 0.018, GREY, rng, n=6, taper=0, wobble=0)
    rope(m, [wc + V((0, 0, R + 0.02)), wp + V((0.04, -0.38, 1.5)), wp + V((0.04, 0.38, 1.5)), wp + V((0.04, 0.38, 1.14)),
             wp + V((0.04, -0.38, 1.14)), wc + V((0, 0, -R - 0.02))], 0.008, rng, sides=4)
    # coils of finished rope and a barrel of tar-water at the door end
    for (cx, cy) in ((hl - 4.0, 1.25), (hl - 5.2, 1.05), (-hl + 2.5, -1.2)):
        pts = []
        for k in range(60):
            t = k / 59
            a = t * 2 * math.pi * 5
            r = 0.18 + 0.22 * t
            pts.append(V((cx + math.cos(a) * r, cy + math.sin(a) * r, 0.03 + 0.04 * (k % 12 == 0))))
        rope(m, pts, 0.028, rng)
    barrel(m, V((hl - 2.6, -1.45, 0)), rng, r=0.3, h=0.8)
    lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation((-hl + 1.0, 0, 0.18)), (1.2, 0.8, 0.36), STONE, rng)
    ground_grass(dress, V((0, -hw - 1.2, 0)), 3.0, rng, density=8)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=(hl + 0.5, 0.0, 0.0), ridgeH=rf.Hr0 + 0.3))


def netrack_a(rng):
    """A net-drying rack: a line of tall poles with a top rail and props, tarred nets hung over it
    to dry, floats along the rail."""
    m, dress = MB(), MB()
    lib = LIB()
    xs = [-6.0, -3.0, 0.0, 3.0, 6.0]
    H = 3.0
    for i, x in enumerate(xs):
        p = V((x + (rng.random() - 0.5) * 0.15, 0, 0))
        log(m, p - V((0, 0, 0.3)), p + V((0, 0, H + 0.25)), 0.085, GREY, rng, n=8, taper=0.25)
        sy = 1 if i % 2 else -1
        log(m, p + V((0, sy * 1.6, -0.1)), p + V((0, sy * 0.08, H - 0.4)), 0.055, GREY, rng, n=7)
        lashing(m, p + V((0, 0, H - 0.05)), (0, 0, 1), 0.08, rng, b_dir=(1, 0, 0), r_b=0.06, turns=2)
        for k in range(4):
            rock(m, p + V(((rng.random() - 0.5) * 0.4, (rng.random() - 0.5) * 0.4, 0.05)), (0.25, 0.22, 0.18), rng)
    log(m, V((xs[0] - 0.5, 0.1, H - 0.02)), V((xs[-1] + 0.5, 0.1, H - 0.02)), 0.06, GREY, rng, n=8, wobble=0.03,
        bend=lambda t: V((0, 0, -0.06 * math.sin(math.pi * t * 4) ** 2)))
    log(m, V((xs[0] - 0.3, 0.1, 1.55)), V((xs[-1] + 0.3, 0.1, 1.55)), 0.05, GREY, rng, n=8, wobble=0.03)
    for (a_, b_, drop) in ((-5.7, -3.2, 2.2), (-2.8, 0.8, 2.6), (1.3, 5.8, 2.35)):
        net_drape(m, V((a_, 0.18, H + 0.04)), V((b_, 0.18, H + 0.04)), drop, rng, mesh=0.13, mat=ROPE, strand=0.012)
    # a net hung low over the lower rail, the other side
    net_drape(m, V((2.8, -0.08, 1.59)), V((0.3, -0.08, 1.59)), 1.2, rng, mesh=0.13, mat=ROPE, strand=0.012)
    barrel(m, V((6.8, 1.0, 0)), rng, r=0.26, h=0.7)
    ground_grass(dress, V((0, 0, 0)), 8.0, rng, density=6, h=0.35)
    return finish(m, dress, '+y', dict(fire=None, smoke=None, door=None, ridgeH=H + 0.25))


def netrack_b(rng):
    """A fish-drying rack (hjallr): a slatted, open frame under a pent board roof, cod hung in pairs
    over its rails on four levels, slatted screens on the weather side."""
    m, dress = MB(), MB()
    lib = LIB()
    L, D, H = 6.0, 1.6, 2.6
    hl, hd = L / 2, D / 2
    posts = [(-hl, -hd), (0.0, -hd), (hl, -hd), (-hl, hd), (0.0, hd), (hl, hd)]
    for (x, y) in posts:
        lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation((x, y, 0.12)), (0.4, 0.4, 0.28), STONE, rng)
        post(m, (x, y), 0.25, H + (0.25 if y > 0 else 0.0), 0.13, GREY, rng)
    for y in (-hd, hd):
        beam(m, V((-hl - 0.2, y, H + (0.25 if y > 0 else 0.0))), V((hl + 0.2, y, H + (0.25 if y > 0 else 0.0))), 0.12, 0.14, GREY, rng)
    levels = (2.25, 1.75, 1.25)
    for z in levels:
        for y in (-hd * 0.45, hd * 0.45):
            beam(m, V((-hl - 0.05, y, z)), V((hl + 0.05, y, z)), 0.06, 0.06, GREY, rng)
        for x in (-hl, 0.0, hl):
            beam(m, V((x, -hd, z - 0.07)), V((x, hd, z - 0.07)), 0.07, 0.07, GREY, rng)
    # slatted screen on the weather side (+y), with gaps the wind goes through
    x = -hl + 0.05
    while x < hl - 0.04:
        beam(m, V((x, hd + 0.08, 0.5)), V((x, hd + 0.08, H + 0.2)), 0.07, 0.022, GREY, rng, up=V((0, 1, 0)))
        x += 0.13
    for z in (0.6, 1.6, H + 0.1):
        beam(m, V((-hl - 0.05, hd + 0.05, z)), V((hl + 0.05, hd + 0.05, z)), 0.08, 0.05, GREY, rng, up=V((0, 1, 0)))
    pent_roof(m, -hl - 0.35, hl + 0.35, hd + 0.4, H + 0.42, -hd - 0.45, H + 0.12, rng, cover='boards')
    # cod in pairs: two fish tied tail to tail, one each side of a rail
    fish = prof_circle(0.055, 8, None, 0, ry=0.018)
    for z in levels:
        for yr in (-hd * 0.45, hd * 0.45):
            x = -hl + 0.15
            while x < hl - 0.12:
                if abs(x) < 0.12:
                    x += 0.2
                    continue
                for s in (-1, 1):
                    top = V((x, yr + s * 0.04, z + 0.02))
                    bot = V((x + (rng.random() - 0.5) * 0.04, yr + s * 0.07, z - 0.42 - rng.random() * 0.1))
                    pts = line_pts(top, bot, 0.07)

                    def pf(i, t):
                        f = 0.3 + 0.7 * math.sin(math.pi * min(1.0, t * 1.1)) if t < 0.9 else 0.45 + (t - 0.9) * 5
                        return [(a * f, b * f) for (a, b) in fish]
                    sweep(m, pts, fish, GREY, up=V((0, 1, 0)), prof_fn=pf, rng=rng)
                x += 0.17 + rng.random() * 0.04
    ground_grass(dress, V((0, 0, 0)), 5.0, rng, density=8, h=0.3)
    return finish(m, dress, '-y', dict(fire=None, smoke=None, door=None, ridgeH=H + 0.45))


def slat_wall(m, rng, p0, p1, z0, z1, rails, spacing=0.16, w=0.075, t=0.03, mat=OAK, out=None, lash_every=3,
              rail_r=0.06, skip=None):
    """Vertical oak slats from z0 to z1 along p0 -> p1, lashed to horizontal rails (heights)."""
    p0, p1 = V((p0[0], p0[1], 0)), V((p1[0], p1[1], 0))
    d = p1 - p0
    Ln = d.length
    dn = d / Ln
    out = V(out) if out is not None else V((dn.y, -dn.x, 0))
    n = int(Ln / spacing)
    for i in range(n + 1):
        s = Ln * i / n
        p = p0 + dn * s + out * (rail_r + t / 2)
        if skip and skip(s):
            continue
        beam(m, p + V((0, 0, z0)), p + V((0, 0, z1)), w, t, mat, rng, up=out, chamfer=0.006, seg=1.2)
        if lash_every and i % lash_every == 0:
            for z in rails:
                if z0 < z < z1:
                    ring(m, p + V((0, 0, z)) - out * (rail_r * 0.6), dn, rail_r + 0.03, 0.008, rng, n=8)


def mew_a(rng):
    """A mew cage: oak posts and lashed slats, 4 x 4 x 3 m, a board roof, a perch bar inside, a door
    under a little hood (pent roof) in the front. No iron."""
    m, dress = MB(), MB()
    lib = LIB()
    S, Hw, Hr = 4.0, 2.45, 3.0
    h = S / 2
    rails = (0.25, 1.25, 2.3)
    for x in (-h, 0.0, h):
        for y in (-h, 0.0, h):
            if x == 0.0 and y == 0.0:
                continue
            lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation((x, y, 0.06)), (0.36, 0.36, 0.16), STONE, rng)
            post(m, (x, y), 0.13, Hw, 0.17, OAK, rng)
    for z in rails:
        for (a_, b_) in (((-h, -h), (h, -h)), ((h, -h), (h, h)), ((h, h), (-h, h)), ((-h, h), (-h, -h))):
            beam(m, V((a_[0], a_[1], z)), V((b_[0], b_[1], z)), 0.1, 0.1, OAK, rng)
    for (a_, b_) in (((-h, -h), (h, -h)), ((h, -h), (h, h)), ((h, h), (-h, h)), ((-h, h), (-h, -h))):
        for c in (a_,):
            lashing(m, V((c[0], c[1], 1.25)), (0, 0, 1), 0.09, rng, b_dir=(b_[0] - a_[0], b_[1] - a_[1], 0), r_b=0.05, turns=2)
    door_w = 0.9
    # slats on four sides (the front leaves the door)
    slat_wall(m, rng, (-h, -h), (h, -h), 0.12, Hw - 0.02, rails, out=(0, -1, 0))
    slat_wall(m, rng, (h, h), (-h, h), 0.12, Hw - 0.02, rails, out=(0, 1, 0))
    slat_wall(m, rng, (-h, h), (-h, -h), 0.12, Hw - 0.02, rails, out=(-1, 0, 0))
    slat_wall(m, rng, (h, -h), (h, h), 0.12, Hw - 0.02, rails, out=(1, 0, 0),
              skip=lambda s: abs(s - h - 0.6) < door_w / 2 + 0.08)
    # door: slatted leaf, oak frame, wooden toggle; the hood over it
    dy = 0.6
    for sy in (-1, 1):
        post(m, (h + 0.1, dy + sy * (door_w / 2 + 0.06)), 0.1, 2.05, 0.1, OAK, rng)
    beam(m, V((h + 0.1, dy - door_w / 2 - 0.2, 2.05)), V((h + 0.1, dy + door_w / 2 + 0.2, 2.05)), 0.12, 0.12, OAK, rng)
    for k in range(5):
        y = dy - door_w / 2 + 0.09 + k * (door_w - 0.18) / 4
        beam(m, V((h + 0.2, y, 0.15)), V((h + 0.2, y, 1.98)), 0.08, 0.03, OAK, rng, up=V((1, 0, 0)))
    for z in (0.4, 1.7):
        beam(m, V((h + 0.24, dy - door_w / 2 + 0.03, z)), V((h + 0.24, dy + door_w / 2 - 0.03, z)), 0.1, 0.03, OAK, rng, up=V((1, 0, 0)))
    beam(m, V((h + 0.25, dy - door_w / 2 + 0.05, 0.4)), V((h + 0.25, dy + door_w / 2 - 0.05, 1.7)), 0.08, 0.03, OAK, rng,
         up=V((1, 0, 0)))
    log(m, V((h + 0.3, dy + door_w / 2 - 0.1, 1.05)), V((h + 0.3, dy + door_w / 2 + 0.08, 1.05)), 0.02, OAK, rng, n=6)
    for sy in (-1, 1):
        beam(m, V((h + 0.1, dy + sy * 0.62, 2.05)), V((h + 0.85, dy + sy * 0.62, 2.2)), 0.07, 0.07, OAK, rng)
    hood = V((h + 0.05, dy, 2.38))
    for sy in (-1, 1):
        board(m, hood + V((0, sy * 0.02, 0)), hood + V((0.85, sy * 0.6, -0.32)), 0.06, 0.04, OAK, rng=rng)
    for k in range(7):
        t = k / 6
        board(m, hood + V((0.02 + 0.8 * t, -0.68 + 0.1 * t, -0.3 * t)), hood + V((0.02 + 0.8 * t, 0.68 - 0.1 * t, -0.3 * t)),
              0.15, 0.025, GREY, rng=rng, up=V((0.35, 0, 1)).normalized(), bend=lambda tt: V((0, 0, 0.12 * math.sin(math.pi * tt))))
    # perch bar and a block perch inside
    log(m, V((-h + 0.1, -0.2, 1.4)), V((h - 0.1, -0.2, 1.45)), 0.04, OAK, rng, n=8)
    log(m, V((-0.8, 0.9, 0.0)), V((-0.8, 0.9, 0.55)), 0.13, OAK, rng, n=10, taper=0.05)
    # board roof (gable along x)
    rf = GableRoof(S, S, Hw, Hr, oe=0.3, og=0.25, sag=0.02, rng=rng)
    roof_frame(m, rf, rng, mat=GREY, purlin_mat=OAK)
    ground_grass(dress, V((0, 0, 0)), 4.0, rng, density=10, h=0.3, avoid=lambda p: abs(p.x) < h + 0.1 and abs(p.y) < h + 0.1)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=(h + 0.3, dy, 0.0), ridgeH=Hr + 0.05))


def mew_b(rng):
    """The Great Mew under construction: a 24 x 16 x 12 m oak cage frame on stone pads, slatted at the
    finished west end and half of the long sides, its tie-beams half in place; a post being raised
    by shear-legs with a tackle and a windlass; scaffolding of lashed poles at the door end;
    timber piles. Oak and rope only."""
    m, dress = MB(), MB()
    lib = LIB()
    Lx, Wy, H = 24.0, 16.0, 12.0
    hx, hy = Lx / 2, Wy / 2
    girts = (4.0, 8.0)
    raising = (8.0, -hy)                 # the post going up
    pw = 0.38
    pads = []
    posts = [(x, y) for x in (-12, -8, -4, 0, 4, 8, 12) for y in (-hy, hy)] + [(x, y) for x in (-hx, hx) for y in (-4, 0, 4)]
    for (x, y) in posts:
        lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation((x, y, 0.15)), (0.8, 0.8, 0.36), STONE, rng)
        if (x, y) == raising:
            continue
        if x == hx and y == 0:
            continue                      # the door opening
        post(m, (x, y), 0.3, H, pw, OAK, rng)
    # sills
    for (a_, b_) in (((-hx, -hy), (hx, -hy)), ((-hx, hy), (hx, hy)), ((-hx, -hy), (-hx, hy)), ((hx, -hy), (hx, hy))):
        beam(m, V((a_[0], a_[1], 0.45)), V((b_[0], b_[1], 0.45)), 0.34, 0.3, OAK, rng)
    # girts and plates; on the -y side they stop short of the raising post
    for z in girts + (H - 0.2,):
        beam(m, V((-hx, hy, z)), V((hx, hy, z)), 0.28, 0.28, OAK, rng)
        beam(m, V((-hx, -hy, z)), V((hx, -hy, z)) if z < 5 else V((4.15, -hy, z)), 0.28, 0.28, OAK, rng)
        beam(m, V((-hx, -hy, z)), V((-hx, hy, z)), 0.28, 0.28, OAK, rng)
        if z < 5 or z > 11:
            beam(m, V((hx, -hy, z)), V((hx, hy, z)), 0.28, 0.28, OAK, rng)
    # tie-beams across the top: in place over the west half only
    for x in (-12, -8, -4, 0):
        beam(m, V((x, -hy, H + 0.12)), V((x, hy, H + 0.12)), 0.32, 0.34, OAK, rng)
    for x in (-10, -6, -2):
        beam(m, V((x, -hy, H + 0.4)), V((x, hy, H + 0.4)), 0.2, 0.22, OAK, rng)
    for y in (-4, 0, 4):
        beam(m, V((-hx, y, H + 0.45)), V((0.2, y, H + 0.45)), 0.22, 0.22, OAK, rng)
    # corner braces
    for (x, y, dx) in ((-hx, -hy, 1), (-hx, hy, 1), (hx, hy, -1), (-4, -hy, 1), (-4, hy, -1)):
        beam(m, V((x, y, 1.6)), V((x + dx * 2.6, y, 3.85)), 0.2, 0.2, OAK, rng, up=V((0, 1, 0)))
    # the door frame at the east end: twin door posts, a lintel
    for y in (-3.0, 3.0):
        post(m, (hx + 0.05, y), 0.3, 9.0, 0.42, OAK, rng)
    beam(m, V((hx + 0.05, -4.2, 9.1)), V((hx + 0.05, 4.2, 9.1)), 0.4, 0.45, OAK, rng)
    # slats
    rails = girts + (H - 0.2,)
    slat_wall(m, rng, (-hx, hy), (-hx, -hy), 0.6, H - 0.05, rails, spacing=0.3, w=0.18, t=0.06, out=(-1, 0, 0), lash_every=2,
              rail_r=0.14)
    slat_wall(m, rng, (-hx, -hy), (-1.0, -hy), 0.6, H - 0.05, rails, spacing=0.3, w=0.18, t=0.06, out=(0, -1, 0), lash_every=2,
              rail_r=0.14)
    slat_wall(m, rng, (-1.0, -hy), (3.4, -hy), 0.6, 4.1, rails, spacing=0.3, w=0.18, t=0.06, out=(0, -1, 0), lash_every=2,
              rail_r=0.14)
    slat_wall(m, rng, (-4.0, hy), (-hx, hy), 0.6, 8.1, rails, spacing=0.3, w=0.18, t=0.06, out=(0, 1, 0), lash_every=2,
              rail_r=0.14)
    # the post being raised: foot at its pad, leaning out to the tackle
    foot = V((raising[0], raising[1] + 0.1, 0.45))
    top = foot + (V((0, -0.62, 0.78)).normalized()) * 11.5
    beam(m, foot, top, pw, pw, OAK, rng, up=V((1, 0, 0)))
    lashing(m, foot.lerp(top, 0.72), top - foot, pw * 0.6, rng, turns=4, r=0.02)
    # shear-legs: two long poles lashed at the apex, standing outside the -y side
    apex = V((raising[0], -hy - 4.6, 15.2))
    for sx in (-1, 1):
        log(m, V((raising[0] + sx * 2.8, -hy - 7.8, 0.0)), apex + V((sx * 0.25, 0, 0.35)), 0.17, OAK, rng, n=10, taper=0.3)
        lib.put(m, lib.pick(rng, 'round', True), Matrix.Translation((raising[0] + sx * 2.8, -hy - 7.8, 0.1)), (0.7, 0.7, 0.3), STONE, rng)
    lashing(m, apex, (1, 0, 0), 0.16, rng, turns=5, r=0.025)
    # tackle: a block hanging from the apex, ropes to the post and down to the windlass
    blk = apex - V((0, 0, 1.0))
    rope(m, [apex, blk], 0.025, rng)
    sweep(m, [blk + V((0, 0, -0.18)), blk + V((0, 0, 0.18))], prof_circle(0.12, 10, ry=0.08), OAK, rng=rng)
    hook = foot.lerp(top, 0.72)
    for dy in (-0.06, 0.06):
        rope(m, [blk + V((0.03, dy, -0.18)), hook + V((0.0, dy, 0.25))], 0.022, rng)
    wl = V((raising[0], -hy - 12.5, 0.0))
    rope(m, [blk + V((-0.05, 0, -0.1)), wl + V((0, 0.0, 0.75))], 0.022, rng)
    for sx in (-1, 1):
        for dy in (-0.35, 0.35):
            beam(m, wl + V((sx * 0.7, dy, 0.0)), wl + V((sx * 0.7, 0.0, 0.95)), 0.1, 0.1, OAK, rng, up=V((1, 0, 0)))
    log(m, wl + V((-0.85, 0, 0.75)), wl + V((0.85, 0, 0.75)), 0.14, OAK, rng, n=10, taper=0)
    for sx in (-1, 1):
        for k in range(4):
            t = k * math.pi / 2 + 0.4
            beam(m, wl + V((sx * 0.95, 0, 0.75)), wl + V((sx * 0.95, math.cos(t) * 0.6, 0.75 + math.sin(t) * 0.6)), 0.05, 0.05, OAK, rng,
                 up=V((1, 0, 0)))
    # guys from the apex to stakes
    for g in (V((raising[0] - 4, -hy - 13, 0.1)), V((raising[0] + 4, -hy - 13, 0.1)), V((4.0, -hy + 0.05, H - 0.1))):
        rope(m, sag(apex, g, 0.15, 10), 0.016, rng, sides=4)
        if g.z < 1:
            log(m, g - V((0, 0, 0.2)), g + V((0.1, 0.25, 0.5)), 0.05, OAK, rng, n=6)
    # scaffolding at the east (door) end: two rows of standards, ledgers, putlogs, planks, ladders
    sx_rows = (hx + 0.9, hx + 2.2)
    ys = [-hy + 0.6 + 2.6 * i for i in range(7)]
    levels = (2.2, 4.4, 6.6, 8.8, 11.0)
    for xr in sx_rows:
        for y in ys:
            log(m, V((xr, y, -0.2)), V((xr, y, 12.4 + rng.random() * 0.8)), 0.075, GREY, rng, n=7, taper=0.25)
        for z in levels:
            log(m, V((xr, ys[0] - 0.4, z)), V((xr, ys[-1] + 0.4, z)), 0.06, GREY, rng, n=7, taper=0.1)
            for y in ys:
                lashing(m, V((xr, y, z)), (0, 0, 1), 0.075, rng, b_dir=(0, 1, 0), r_b=0.06, turns=1, r=0.014)
    for z in levels:
        for y in ys[::2]:
            log(m, V((hx + 0.2, y + 0.15, z + 0.08)), V((sx_rows[1] + 0.3, y + 0.15, z + 0.08)), 0.05, GREY, rng, n=6)
    for z in (4.4, 8.8):
        for k in range(4):
            x = sx_rows[0] - 0.1 + k * 0.38
            board(m, V((x, ys[0] - 0.2, z + 0.16)), V((x, ys[-1] + 0.2, z + 0.16)), 0.34, 0.05, GREY, rng=rng, seg_len=1.5)
    for (y, z0, z1) in ((ys[1] + 1.3, 0.0, 4.4), (ys[4] + 1.3, 4.4, 8.8)):
        ladder(m, V((sx_rows[1] + 0.9, y, z0)), V((sx_rows[1] - 0.1, y, z1 + 0.9)), rng, w=0.5, mat=GREY)
    # timber piles: squared beams on bearers, slats, unhewn logs
    def pile_beams(c, n_w, n_h, length, size, mat, yaw):
        R = Matrix.Rotation(yaw, 4, 'Z')
        for x in (-length * 0.35, length * 0.35):
            board(m, c + R @ V((x, -n_w * size / 2 - 0.2, 0.08)), c + R @ V((x, n_w * size / 2 + 0.2, 0.08)), 0.15, 0.15, OAK,
                  rng=rng)
        for j in range(n_h):
            for i in range(n_w - (j % 2)):
                y = (i - (n_w - 1 - (j % 2)) / 2) * (size + 0.03)
                z = 0.16 + size / 2 + j * (size + 0.01)
                board(m, c + R @ V((-length / 2 + rng.random() * 0.3, y, z)), c + R @ V((length / 2 - rng.random() * 0.3, y, z)),
                      size, size, mat, rng=rng, seg_len=1.5)
    pile_beams(V((-5.0, -hy - 3.0, 0)), 4, 3, 8.0, 0.32, OAK, 0.0)
    pile_beams(V((2.0, -hy - 4.5, 0)), 6, 4, 6.0, 0.12, OAK, 0.05)
    for k in range(5):
        y = -hy - 8.5 + k * 0.5
        log(m, V((-9.0, y, 0.26 + (k % 2) * 0.05)), V((-1.0, y + (rng.random() - 0.5) * 0.3, 0.24)), 0.24, WOOD, rng, n=10, taper=0.2)
    for k in range(3):
        y = -hy - 8.25 + k * 0.5
        log(m, V((-8.6, y, 0.68)), V((-1.6, y, 0.66)), 0.22, WOOD, rng, n=10, taper=0.2)
    # a sawing trestle with a log on it
    for x in (-12.0, -10.0):
        for sy in (-1, 1):
            beam(m, V((x, -hy - 5.0, 0.9)), V((x + 0.2, -hy - 5.0 + sy * 0.5, 0.0)), 0.08, 0.08, OAK, rng, up=V((1, 0, 0)))
    log(m, V((-13.0, -hy - 5.0, 1.05)), V((-9.0, -hy - 5.0, 1.0)), 0.2, WOOD, rng, n=10)
    ground_grass(dress, V((0, -hy - 6, 0)), 9.0, rng, density=2, h=0.3)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=(hx + 0.3, 0.0, 0.0), ridgeH=H + 0.5))


def slingframe_a(rng):
    """The torsion sling frame (the fleyg-net frame's yard version): a low oak frame on a turning
    sill, a horizontal skein of twisted rope between the side beams with its twisting levers, the
    throwing arm wound back through the skein to the windlass, a rope net cradle at its end
    holding a folded, weighted net, and the padded stop-beam on oak A-frames. It throws a net:
    no bolt, no trough, no spear."""
    m, dress = MB(), MB()
    lib = LIB()
    hy = 0.95
    zb = 0.55
    # turning sill: an octagon of beams on stone pads round a pivot stub
    R = 2.6
    oct_ = [V((math.cos(math.pi / 8 + k * math.pi / 4) * R, math.sin(math.pi / 8 + k * math.pi / 4) * R, 0.2)) for k in range(8)]
    for k in range(8):
        a_, b_ = oct_[k], oct_[(k + 1) % 8]
        beam(m, a_, b_, 0.24, 0.22, OAK, rng)
        lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation(a_ - V((0, 0, 0.12))), (0.45, 0.45, 0.2), STONE, rng)
    log(m, V((0, 0, 0.0)), V((0, 0, zb - 0.1)), 0.22, OAK, rng, n=12, taper=0)
    # base frame
    for sy in (-1, 1):
        beam(m, V((-2.9, sy * hy, zb)), V((2.3, sy * hy, zb)), 0.3, 0.32, OAK, rng)
    for x in (-2.6, -0.9, 0.9, 2.0):
        beam(m, V((x, -hy - 0.15, zb + 0.02)), V((x, hy + 0.15, zb + 0.02)), 0.24, 0.24, OAK, rng)
    # skein through the side beams at the pivot, washers and twisting levers outside
    piv = V((-0.15, 0, zb + 0.25))
    skein(m, piv + V((0, -hy - 0.35, 0)), piv + V((0, hy + 0.35, 0)), 0.27, rng, strands=12, twist=1.1)
    for sy in (-1, 1):
        c = piv + V((0, sy * (hy + 0.22), 0))
        sweep(m, [c - V((0, 0.09, 0)), c + V((0, 0.09, 0))], prof_circle(0.3, 14), OAK, up=V((1, 0, 0)), rng=rng)
        beam(m, c + V((0, sy * 0.13, 0)) + V((-0.5, 0, 0.3)), c + V((0, sy * 0.13, 0)) + V((0.5, 0, -0.3)), 0.09, 0.09, OAK, rng,
             up=V((0, 1, 0)))
        ring(m, c + V((0, sy * 0.13, 0)), (0, 1, 0), 0.32, 0.02, rng, n=14)
    # A-frames and the padded stop-beam
    apex_z = 2.55
    for sy in (-1, 1):
        y = sy * hy
        beam(m, V((-0.55, y, zb + 0.1)), V((0.65, y, apex_z)), 0.2, 0.2, OAK, rng, up=V((0, 1, 0)))
        beam(m, V((1.85, y, zb + 0.1)), V((0.65, y, apex_z)), 0.2, 0.2, OAK, rng, up=V((0, 1, 0)))
        beam(m, V((-0.15, y, 1.35)), V((1.25, y, 1.35)), 0.12, 0.12, OAK, rng)
    stop = V((0.65, 0, apex_z + 0.05))
    beam(m, stop - V((0, hy + 0.25, 0)), stop + V((0, hy + 0.25, 0)), 0.26, 0.26, OAK, rng)
    for k in range(9):
        ring(m, stop + V((0, -0.32 + k * 0.08, 0)), (0, 1, 0), 0.2, 0.03, rng, n=12, sides=5)
    # the arm, wound back to the rear and held on the trigger
    ang = math.radians(16)
    arm_dir = V((-math.cos(ang), 0, math.sin(ang)))
    tip = piv + arm_dir * 3.4
    beam(m, piv - arm_dir * 0.25, tip, 0.2, 0.22, OAK, rng, up=V((0, 1, 0)).cross(arm_dir).normalized())
    for t in (0.35, 0.55):
        lashing(m, piv.lerp(tip, t), arm_dir, 0.12, rng, turns=4, r=0.014)
    # net cradle: a shallow rope bag hung under a forked end, a folded net inside with sinkers
    up = V((0, 0, 1))
    side = V((0, 1, 0))
    fork = tip + arm_dir * 0.05
    for sy in (-1, 1):
        beam(m, tip - arm_dir * 0.3, fork + side * sy * 0.35 + arm_dir * 0.3, 0.08, 0.08, OAK, rng, up=up)
    cr = fork + arm_dir * 0.3 - up * 0.08
    for k in range(7):
        u = -1 + 2 * k / 6
        pts = [cr + side * (u * 0.33) + arm_dir * (-0.32 + 0.64 * j / 6) - up * (0.22 * math.sin(math.pi * j / 6) * (1 - 0.5 * u * u))
               for j in range(7)]
        rope(m, pts, 0.012, rng, sides=4)
    for j in range(7):
        pts = [cr + side * (-0.33 + 0.66 * k / 6) + arm_dir * (-0.32 + 0.64 * j / 6)
               - up * (0.22 * math.sin(math.pi * j / 6) * (1 - 0.5 * (-1 + 2 * k / 6) ** 2)) for k in range(7)]
        rope(m, pts, 0.012, rng, sides=4)
    # the folded net: a lumpy bundle of tarred mesh, sinker stones on its cords
    pts = [cr + arm_dir * (-0.22 + 0.44 * k / 6) - up * 0.06 for k in range(7)]
    sweep(m, pts, prof_circle(0.2, 12, rng, 0.25, ry=0.13), ROPE, rng=rng,
          prof_fn=lambda i, t: [(a * (0.5 + 0.5 * math.sin(math.pi * (0.1 + 0.8 * t))), b * (0.5 + 0.5 * math.sin(math.pi * (0.1 + 0.8 * t))))
                                for (a, b) in prof_circle(0.2, 12, rng, 0.25, ry=0.13)])
    for k in range(6):
        a = k * math.pi / 3
        p = cr + side * math.cos(a) * 0.34 + arm_dir * math.sin(a) * 0.34 - up * 0.05
        q = p - up * (0.25 + 0.1 * (k % 2))
        rope(m, [p, q], 0.008, rng, sides=4)
        rock(m, q - up * 0.04, (0.09, 0.07, 0.07), rng, sub=1)
    # windlass at the rear: drum, two cranks, a ratchet wheel and pawl; rope to the arm's trigger
    wd = V((-2.45, 0, zb + 0.55))
    for sy in (-1, 1):
        beam(m, V((-2.45, sy * hy, zb + 0.15)), V((-2.45, sy * hy, zb + 0.75)), 0.16, 0.16, OAK, rng, up=V((1, 0, 0)))
    log(m, wd - V((0, hy + 0.3, 0)), wd + V((0, hy + 0.3, 0)), 0.16, OAK, rng, n=12, taper=0)
    for sy in (-1, 1):
        c = wd + V((0, sy * (hy + 0.3), 0))
        beam(m, c, c + V((0, 0, 0.45)), 0.06, 0.06, OAK, rng, up=V((1, 0, 0)))
        log(m, c + V((0, 0, 0.45)), c + V((0, sy * 0.3, 0.45)), 0.03, OAK, rng, n=6, taper=0)
    rw = wd + V((0, hy + 0.12, 0))
    teeth = []
    for k in range(16):
        a = 2 * math.pi * k / 16
        r = 0.3 if k % 2 == 0 else 0.25
        teeth.append((math.cos(a) * r, math.sin(a) * r))
    prism(m, teeth, frame_from(rw, V((1, 0, 0)), V((0, 0, 1))), 0.06, OAK, rng)
    beam(m, rw + V((0.35, 0.05, 0.5)), rw + V((0.12, 0.05, 0.27)), 0.05, 0.05, OAK, rng, up=V((0, 1, 0)))
    rope(m, [wd + V((0, 0.0, 0.16)), tip - arm_dir * 0.2 - up * 0.1], 0.02, rng)
    for k in range(5):
        ring(m, wd + V((0, -0.2 + k * 0.1, 0)), (0, 1, 0), 0.18, 0.02, rng, n=12)
    ground_grass(dress, V((0, 0, 0)), 4.5, rng, density=6, h=0.3, avoid=lambda p: p.length < R + 0.3)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=None, ridgeH=apex_z + 0.2))


def stickhall_a(rng):
    """Hettuskáli: a 30 x 10 m turf-and-timber hall, turf walls round three sides and the ends of the
    fourth; along that long side a deep porch under the main roof (a roofed gallery, the wall set
    back 3 m behind a row of posts) where the stick-wall - racks of notched tally-sticks and knotted
    cords - is half seen in the shade; a carved falcon hood on each gable."""
    m, dress = MB(), MB()
    lib = LIB()
    L, W_in = 30.0, 8.4
    hl = L / 2
    cy = W_in / 2 + 0.55
    Hw = 2.6
    He = Hw + 0.1
    rf = GableRoof(L, 2 * cy, He, 6.72, oe=0.45 + 0.08, og=0.45, sag=0.12, rng=rng)
    xp = 10.0
    depth = 3.0
    corners = [V((-xp, cy, 0)), V((-hl, cy, 0)), V((-hl, -cy, 0)), V((hl, -cy, 0)), V((hl, cy, 0)), V((xp, cy, 0))]
    path = fillet_path(corners, 1.6, ds=0.16)
    turf_wall(m, path, rng, lambda p: Hw, 1.6, 0.9, dh=0.07, grass_top=10, grass_face=1.5)
    # porch: posts at the wall line, the wall set back, board ends closing the porch
    yb = cy - depth
    for i in range(7):
        x = -xp + 1.6 + i * (2 * xp - 3.2) / 6
        lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation((x, cy, 0.08)), (0.45, 0.45, 0.2), STONE, rng)
        post(m, (x, cy), 0.17, He - 0.22, 0.24, WOOD, rng)
        for dx in (-1, 1):
            beam(m, V((x + dx * 0.1, cy, He - 0.95)), V((x + dx * 0.75, cy, He - 0.25)), 0.12, 0.12, WOOD, rng, up=V((0, 1, 0)))
    door_x = 6.6
    board_wall(m, (xp - 0.75, yb), (-xp + 0.75, yb), 0.0, lambda s_: rf.z(xp - s_, yb) - 0.06, rng, (0, 1),
               openings=[(xp - 0.75 - door_x, 1.25, 0.0, 2.05)])
    # porch ends: boards from the turf wall's end to the set-back wall (outward = into the porch)
    board_wall(m, (xp - 0.75, cy - 0.75), (xp - 0.75, yb), 0.0, lambda s_: rf.z(xp, cy - 0.75 - s_) - 0.06, rng, (-1, 0),
               plate=False, post=0.14)
    board_wall(m, (-xp + 0.75, yb), (-xp + 0.75, cy - 0.75), 0.0, lambda s_: rf.z(-xp, yb + s_) - 0.06, rng, (1, 0),
               plate=False, post=0.14)
    door(m, wall_frame(V((door_x, yb + 0.07, 0.0)), V((0, 1, 0))), 1.05, 1.95, rng, depth=0.3)
    flagstones(m, V((door_x, yb + 1.3, 0)), 1.2, rng, size=0.6)
    # gables: boards above the turf wall, a hood finial on each
    for sx in (-1, 1):
        xg = sx * (hl - 0.05)
        top = lambda s_, xg=xg: rf.z(xg, -cy + s_) - 0.08
        if sx > 0:
            board_wall(m, (xg, -cy), (xg, cy), Hw - 0.15, top, rng, (1, 0), plate=False, post=0.12,
                       openings=[(cy, 0.55, He + 1.3, He + 1.8)])
        else:
            board_wall(m, (xg, cy), (xg, -cy), Hw - 0.15, lambda s_, xg=xg: rf.z(xg, cy - s_) - 0.08, rng, (-1, 0), plate=False,
                       post=0.12)
    roof_frame(m, rf, rng)
    turf_roof(m, rf, rng, thick=0.28, res=0.22, grass_density=6, grass_h=0.22)
    bargeboards(m, rf, rng, carve='none', ext=0.1, top_lift=0.3)
    for sx in (-1, 1):
        a = rf.a1 + 0.05 if sx > 0 else rf.a0 - 0.05
        hood_finial(m, V((a, 0, rf.z(a, 0) + 0.45)), rng, s=1.1)
    smoke_louvre(m, rf, -3.0, rng)
    # the stick-wall: rails on brackets along the set-back wall, tally-sticks hung on pegs, cords
    y_sw = yb + 0.12
    x0, x1 = -xp + 1.4, door_x - 1.3
    rails_z = (0.75, 1.25, 1.75, 2.25)
    for z in rails_z:
        beam(m, V((x0, y_sw + 0.06, z)), V((x1, y_sw + 0.06, z)), 0.06, 0.07, GREY, rng)
    for x in np.arange(x0 + 0.2, x1, 1.6):
        beam(m, V((x, y_sw, 0.55)), V((x, y_sw, 2.45)), 0.08, 0.05, GREY, rng, up=V((0, 1, 0)))
    for z in rails_z:
        x = x0 + 0.08
        while x < x1 - 0.06:
            ln = 0.3 + rng.random() * 0.2
            tilt = (rng.random() - 0.5) * 0.12
            p0 = V((x, y_sw + 0.12, z - 0.02))
            board(m, p0, p0 + V((tilt, 0.01, -ln)), 0.026, 0.016, GREY if rng.random() < 0.8 else WOOD, rng=rng, seg_len=1.0,
                  up=V((0, 1, 0)), chamfer=0.003)
            if rng.random() < 0.12:
                rope(m, [p0 + V((0, 0.015, 0)), p0 + V((0.04, 0.03, -0.15)), p0 + V((0.02, 0.03, -0.4 - rng.random() * 0.3))], 0.006,
                     rng, sides=4)
            x += 0.045 + rng.random() * 0.03
    for k in range(5):  # cords strung between the rails with knots
        xa = x0 + 0.5 + rng.random() * (x1 - x0 - 1.5)
        za = rails_z[rng.randrange(1, 4)]
        pts = sag(V((xa, y_sw + 0.15, za - 0.05)), V((xa + 0.8 + rng.random(), y_sw + 0.15, za - 0.05)), 0.12, 8)
        rope(m, pts, 0.006, rng, sides=4)
    corners2 = [V((-hl - 0.8, -cy - 0.8, 0)), V((hl + 0.8, -cy - 0.8, 0)), V((hl + 0.8, cy + 0.8, 0)), V((-hl - 0.8, cy + 0.8, 0))]
    ring_grass(dress, rng, corners2, band=0.6, density=10)
    return finish(m, dress, '+y', dict(fire=None, smoke=(-3.0, 0.0, rf.z(-3.0, 0) + 0.7), door=(door_x, cy + 0.3, 0.0),
                                       ridgeH=rf.Hr0 + 0.3))


def naust(m, dress, lib, rng, Lc, Wc, H, Hr, T):
    """A boathouse: dry-stone side walls and a stone back gable on a U-shaped plan, a turf roof on
    a board deck running out over the open shore end (+X)."""
    hl, hw = Lc / 2, Wc / 2
    rf = GableRoof(Lc, Wc, H + 0.05, Hr, oe=T / 2 + 0.12, og=0.45, og0=0.2, sag=0.06, rng=rng)
    corners = [V((hl, hw, 0)), V((-hl, hw, 0)), V((-hl, -hw, 0)), V((hl, -hw, 0))]
    path = Path(fillet_path(corners, 0.9, ds=0.08), closed=False)

    def H_fn(s):
        p, _, _ = path.at(s)
        if p.x < -hl + 0.4:
            return max(H, rf.z(-hl, p.y) - 0.12)
        return H - 0.12 * clamp((p.x + hl) / Lc, 0, 1)
    wall = drystone_wall(m, lib, path, rng, H, T + 0.15, T - 0.1, faces=(1, -1), course=(0.2, 0.32), length=(0.4, 0.85),
                         depth=0.38, H_fn=H_fn, top=None, cheeks=True)
    roof_frame(m, rf, rng)
    turf_roof(m, rf, rng, thick=0.24, grass_density=40, grass_h=0.2)
    # a tie-beam across the open end; skids running out to the shore
    beam(m, V((hl - 0.1, -hw - T / 2, H - 0.05)), V((hl - 0.1, hw + T / 2, H - 0.05)), 0.2, 0.2, WOOD, rng)
    for sy in (-1, 1):
        log(m, V((-hl + 0.6, sy * 0.45, 0.05)), V((hl + 2.2, sy * 0.45, -0.03)), 0.08, WOOD, rng, n=8, flat=0.3)
    for x in np.arange(-hl + 1.0, hl + 2.0, 1.5):
        log(m, V((x, -0.75, 0.0)), V((x, 0.75, 0.0)), 0.06, WOOD, rng, n=7, flat=0.3)
    for x in np.arange(hl + 0.5, hl + 4.0, 0.5):
        for k in range(3):
            rock(m, V((x + rng.random() * 0.4, (rng.random() - 0.5) * 3.0, 0.0)), (0.3, 0.25, 0.14), rng, sub=1)
    ring_grass(dress, rng, [V((hl, hw + T / 2 + 0.1, 0)), V((-hl - T / 2 - 0.1, hw + T / 2 + 0.1, 0)), V((-hl - T / 2 - 0.1, -hw - T / 2 - 0.1, 0)),
                            V((hl, -hw - T / 2 - 0.1, 0))], closed=False, band=0.5, density=18)
    return rf, path, wall


def naust_a(rng):
    """The boathouse: dry-stone side walls, a turf roof, open to the shore (+X); oars on pegs."""
    m, dress = MB(), MB()
    lib = LIB()
    Lc, Wc = 8.0, 3.6
    rf, path, wall = naust(m, dress, lib, rng, Lc, Wc, 1.4, 2.72, 0.95)
    for k in range(3):
        y = Wc / 2 - 0.25
        log(m, V((-2.4 + k * 0.1, y, 1.0 + k * 0.08)), V((1.6 + k * 0.1, y - 0.02, 1.05 + k * 0.08)), 0.025, GREY, rng, n=6, taper=0)
        board(m, V((1.2 + k * 0.1, y, 1.05 + k * 0.08)), V((1.9 + k * 0.1, y, 1.06 + k * 0.08)), 0.12, 0.02, GREY, rng=rng,
              up=V((0, 1, 0)))
    barrel(m, V((-Lc / 2 + 1.0, -0.9, 0)), rng, r=0.25, h=0.65)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=(Lc / 2 + 0.6, 0.0, 0.0), ridgeH=rf.Hr0 + 0.28))


def naust_b(rng):
    """The broader boathouse with a færing (a four-oared boat) on its skids inside."""
    m, dress = MB(), MB()
    lib = LIB()
    Lc, Wc = 10.5, 5.0
    rf, path, wall = naust(m, dress, lib, rng, Lc, Wc, 1.6, 3.2, 1.05)
    boat(m, frame_from(V((0.6, 0.0, 0.12)), V((1, 0, 0)), V((0, 1, 0))), rng, L=6.4, B=1.6, D=0.62, strakes=5, upturned=False)
    for k in range(4):
        y = Wc / 2 - 0.25
        log(m, V((-3.4 + k * 0.1, y, 1.1 + k * 0.08)), V((1.2 + k * 0.1, y - 0.02, 1.15 + k * 0.08)), 0.025, GREY, rng, n=6, taper=0)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=(Lc / 2 + 0.6, 0.0, 0.0), ridgeH=rf.Hr0 + 0.28))


def faering_a(rng):
    """(M3 round 2) A færing drawn up on the strand: a four-oared clinker boat, bow up the beach (+X),
    resting on two driftwood rollers and heeled a little, its oars laid across the thwarts, a bailer."""
    m, dress = MB(), MB()
    lib = LIB()
    heel = 0.08
    M = frame_from(V((0.0, 0.0, 0.16)), V((1, 0, 0.03)).normalized(), V((0, math.cos(heel), math.sin(heel))))
    boat(m, M, rng, L=6.2, B=1.55, D=0.6, strakes=5, upturned=False)
    for x in (-1.6, 1.4):
        log(m, V((x, -1.0, 0.09)), V((x + 0.05, 1.0, 0.09)), 0.09, GREY, rng, n=8)
    for k in range(2):
        y = -0.35 + 0.7 * k
        log(m, V((-2.0, y, 0.62)), V((1.9, y + 0.05, 0.66)), 0.03, GREY, rng, n=6, taper=0)
        board(m, V((1.6, y + 0.04, 0.66)), V((2.3, y + 0.05, 0.67)), 0.13, 0.02, GREY, rng=rng, up=V((0, 0, 1)))
    rubble(dress, lib, (0.0, 0.0, 0.0), 4.0, 10, rng, 0.08, 0.25)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=None, ridgeH=1.1))


def jetty_a(rng):
    """(M3 round 2) The harbour's stone jetty: a dry-stone pier 24 m out from the shore (+X), 3.4 m wide,
    battered faces from 3 m under the water to a flagged top 1.2 m above the ground at its root, a step
    down at the end, mooring posts."""
    m, dress = MB(), MB()
    lib = LIB()
    Lj, Wj, z0, ztop = 24.0, 3.4, -3.2, 1.2
    pts = [V((0.0, 0.0, 0)), V((Lj * 0.5, 0.08, 0)), V((Lj, 0.0, 0))]
    path = Path(NP.resample(pts, 0.25), closed=False)
    drystone_wall(m, lib, path, rng, ztop - z0, Wj + 0.8, Wj, z0=z0, faces=(1, -1), course=(0.26, 0.42),
                  length=(0.6, 1.3), depth=0.55, top=None, cheeks=True, mat=STONE, H_fn=lambda s_: ztop)
    # the flagged deck
    x = 0.1
    while x < Lj - 0.2:
        ln = 0.7 + 0.5 * rng.random()
        y = -Wj / 2 + 0.05
        while y < Wj / 2 - 0.1:
            w = 0.5 + 0.4 * rng.random()
            w = min(w, Wj / 2 - y)
            c = V((x + ln / 2, y + w / 2, ztop + 0.04))
            lib.put(m, lib.pick(rng, 'block', True), basis(V((1, 0, 0)), V((0, 1, 0)), UP, c), (ln - 0.03, w - 0.03, 0.12), STONE, rng)
            y += w
        x += ln
    for x in (5.0, 13.0, 21.5):
        for sy in (-1, 1):
            post(m, V((x, sy * (Wj / 2 - 0.25), 0)), ztop, ztop + 1.0, 0.2, OAK, rng)
    rubble(dress, lib, (0.0, 0.0, 0.0), 3.0, 12, rng, 0.15, 0.45)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=None, ridgeH=ztop + 1.0))


# ---------------------------------------------------------------------------
# Garths and the deed-post

def garth_a(rng):
    """An 8 m dry-stone garth wall segment, turf-topped, square ends (runs along local Y)."""
    m, dress = MB(), MB()
    lib = LIB()
    pts = [V((0.12 * math.sin(math.pi * t), -4.0 + 8.0 * t, 0)) for t in np.linspace(0, 1, 9)]
    path = Path(pts)
    drystone_wall(m, lib, path, rng, 1.3, 0.95, 0.6, faces=(1, -1), course=(0.18, 0.3), length=(0.35, 0.8), depth=0.36,
                  top='turf', grass=40)
    rubble(dress, lib, (0.9, 0, 0), 1.5, 5, rng, 0.12, 0.3)
    rubble(dress, lib, (-0.9, -2, 0), 1.2, 4, rng, 0.12, 0.3)
    for sx in (-1, 1):
        ring_grass(dress, rng, [V((sx * 0.55, -4.2 * sx, 0)), V((sx * 0.55, 4.2 * sx, 0))], closed=False, band=0.6, density=25)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=None, ridgeH=1.5))


def garth_b(rng):
    """The garth wall with a wooden sheep-gate: two wall lengths to tall stone gate-posts, a
    braced hurdle gate on rope hinges, closed with a wooden pin."""
    m, dress = MB(), MB()
    lib = LIB()
    gw = 2.1
    for sgn in (-1, 1):
        a, b = sgn * 4.0, sgn * (gw / 2 + 0.32)
        pts = [V((0, a, 0)), V((0, b, 0))] if sgn < 0 else [V((0, b, 0)), V((0, a, 0))]
        drystone_wall(m, lib, Path(pts), rng, 1.3, 0.95, 0.6, faces=(1, -1), course=(0.18, 0.3), length=(0.35, 0.8), depth=0.36,
                      top='turf', grass=40)
    for sgn in (-1, 1):
        M = Matrix.Translation((0, sgn * (gw / 2 + 0.17), 0.8)) @ Matrix.Rotation(math.pi / 2 if sgn > 0 else -math.pi / 2, 4, 'Z')
        lib.put(m, lib.pick(rng, 'block', True), M, (0.62, 0.3, 1.75), STONE, rng)
    # hurdle gate: frame, five rails, a brace; hung from the -y post, its latch at +y
    g0, g1 = -gw / 2 + 0.06, gw / 2 - 0.08
    for y in (g0, g1):
        beam(m, V((0.0, y, 0.12)), V((0.0, y, 1.22)), 0.08, 0.08, GREY, rng, up=V((1, 0, 0)))
    for z in (0.22, 0.45, 0.68, 0.92, 1.16):
        beam(m, V((0.0, g0 - 0.03, z)), V((0.0, g1 + 0.03, z)), 0.07, 0.035, GREY, rng, up=V((1, 0, 0)))
    beam(m, V((0.04, g0 + 0.05, 0.22)), V((0.04, g1 - 0.05, 1.16)), 0.07, 0.03, GREY, rng, up=V((1, 0, 0)))
    for z in (0.35, 1.05):
        ring(m, V((0.0, g0 - 0.12, z)), (0, 0, 1), 0.1, 0.014, rng, n=10, wobble=0.15)
    log(m, V((0.0, g1 + 0.02, 0.8)), V((0.0, g1 + 0.24, 0.82)), 0.022, WOOD, rng, n=6, taper=0)
    for i in range(6):  # trodden ground in the gateway
        rock(m, V(((rng.random() - 0.5) * 1.4, (rng.random() - 0.5) * gw * 0.8, -0.04)), (0.5, 0.4, 0.1), rng, sub=1)
    for sx in (-1, 1):
        ring_grass(dress, rng, [V((sx * 0.55, -4.2 * sx, 0)), V((sx * 0.55, 4.2 * sx, 0))], closed=False, band=0.6, density=25)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=(0.6, 0.0, 0.0), ridgeH=1.92))


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = clamp(((px - ax) * dx + (py - ay) * dy) / max(1e-12, dx * dx + dy * dy), 0.0, 1.0)
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _carvings():
    """Mór's scenes as incised lines in face coordinates (u across the face, z up), metres."""
    lines = []

    def poly(pts, closed=False):
        seq = pts + ([pts[0]] if closed else [])
        lines.extend(zip(seq, seq[1:]))
    # the fire lit: a cairn (stepped courses) with a flame on top, z 1.52 .. 1.9
    poly([(-0.08, 1.52), (0.08, 1.52), (0.05, 1.62), (0.035, 1.7), (-0.035, 1.7), (-0.05, 1.62)], True)
    poly([(-0.065, 1.57), (0.065, 1.57)])
    poly([(-0.045, 1.66), (0.045, 1.66)])
    poly([(0.0, 1.71), (0.03, 1.77), (0.012, 1.81), (0.0, 1.89), (-0.012, 1.81), (-0.03, 1.77)], True)
    # the boat towed: a hull with high stems, a mast, the tow line rising to the right, z 1.08 .. 1.4
    hull = [(-0.1, 1.2), (-0.085, 1.15), (-0.04, 1.12), (0.04, 1.12), (0.085, 1.15), (0.1, 1.2)]
    poly(hull)
    poly([(-0.1, 1.2), (-0.08, 1.17), (0.08, 1.17), (0.1, 1.2)])
    poly([(0.0, 1.17), (0.0, 1.36)])
    poly([(0.1, 1.2), (0.11, 1.32), (0.115, 1.4)])
    # the herring driven in: a fish, an eye, the shoal's arcs, z 0.68 .. 0.98
    body = [(-0.08, 0.83), (-0.04, 0.87), (0.03, 0.87), (0.07, 0.83), (0.03, 0.79), (-0.04, 0.79)]
    poly(body, True)
    poly([(0.07, 0.83), (0.105, 0.87), (0.105, 0.79)], True)
    poly([(-0.06, 0.84), (-0.055, 0.84)])
    for k in range(3):
        poly([(-0.09 + k * 0.06, 0.73), (-0.07 + k * 0.06, 0.71), (-0.05 + k * 0.06, 0.73)])
    return lines


def deedpost_a(rng):
    """Mór's deed-post on Varðfell: a 2.2 m oak post set in packing stones, fifty tally notches down
    its front face (every tenth longer), and small carved scenes on its side: the fire lit on a
    cairn, a boat on a tow line, the herring driven in. Silvered oak, the notches cut through it."""
    m, dress = MB(), MB()
    lib = LIB()
    Hp, wx, wy = 2.2, 0.15, 0.13
    n_ring = 64
    sec = superellipse(wx, wy, 3.4, n_ring)
    notch_z = [0.32 + 1.6 * k / 49 for k in range(50)]
    lines = _carvings()
    zs = sorted(set([round(z, 4) for z in np.arange(-0.4, Hp - 0.06, 0.02)] +
                    [round(z + dz, 4) for z in notch_z for dz in (-0.009, -0.0045, 0.0, 0.0045, 0.009)] +
                    [round(z, 4) for z in np.arange(0.66, 1.93, 0.006)]))

    def disp(q, z):
        """Inward cut depth at section point q (x, y) and height z."""
        d = 0.0
        if q.x > wx * 0.8 and abs(q.y) < wy * 0.8:
            for k, zn in enumerate(notch_z):
                dz = abs(z - zn)
                if dz < 0.009:
                    half = wy * (0.72 if k % 10 == 9 else 0.5)
                    if abs(q.y) < half:
                        d = max(d, 0.012 * (1 - dz / 0.009) * (1.0 if k % 10 == 9 else 0.8) * min(1.0, (half - abs(q.y)) / 0.01))
        if q.y < -wy * 0.8 and abs(q.x) < wx * 0.85 and 0.66 < z < 1.93:
            dist = min(_seg_dist(q.x, z, a[0], a[1], b[0], b[1]) for a, b in lines)
            if dist < 0.011:
                d = max(d, 0.016 * (1 - dist / 0.011) ** 0.5)
        return d
    rows = []
    for z in zs:
        w = (1.0 + 0.02 * math.sin(z * 3.1)) * (1.0 - 0.06 * max(0.0, z) / Hp)   # not quite true, tapering
        ring_ = []
        for q in sec:
            q2 = V((q.x * w, q.y * w, 0))
            nrm = V((q2.x / wx ** 2, q2.y / wy ** 2, 0)).normalized()
            dd = disp(q2, z)
            p = q2 - nrm * dd + V((0, 0, z))
            ring_.append(m.v(p))
        rows.append(ring_)
    su, sv = kit_geom.uvs_scale(GREY)
    per = [0.0]
    for a, b in zip(sec, sec[1:] + sec[:1]):
        per.append(per[-1] + (b - a).length)
    for j in range(len(rows) - 1):
        for i in range(n_ring):
            i1 = (i + 1) % n_ring
            q = (rows[j][i], rows[j][i1], rows[j + 1][i1], rows[j + 1][i])
            m.face(q, ((per[i] * su, zs[j] * sv), (per[i + 1] * su, zs[j] * sv), (per[i + 1] * su, zs[j + 1] * sv),
                       (per[i] * su, zs[j + 1] * sv)), GREY)
    # weathered pyramid top
    apex = m.v(V((0.0, 0.0, Hp)))
    for i in range(n_ring):
        i1 = (i + 1) % n_ring
        m.face((rows[-1][i], rows[-1][i1], apex), ((per[i] * su, 0), (per[i + 1] * su, 0), (per[i] * su, 0.2)), GREY)
    # packing stones round its foot, a flat stone in front
    for k in range(11):
        a = 2 * math.pi * k / 11 + rng.random() * 0.2
        out = V((math.cos(a), math.sin(a), 0))
        s = 0.28 + rng.random() * 0.14
        lib.put(m, lib.pick(rng, 'round', True), Matrix.Translation(out * (0.28 + s * 0.3) + V((0, 0, 0.06))) @
                Matrix.Rotation(a, 4, 'Z'), (s, s * 0.8, s * 0.55), STONE, rng)
    lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation((0.75, 0, 0.04)) @ Matrix.Rotation(math.pi / 2, 4, 'Z'),
            (0.7, 0.5, 0.1), STONE, rng)
    ground_grass(dress, V((0, 0, 0)), 1.8, rng, density=30, h=0.3, avoid=lambda p: p.length < 0.5)
    return finish(m, dress, '+x', dict(fire=None, smoke=None, door=None, ridgeH=Hp))


RECIPES = {
    'cairn_a': cairn_a,
    'cairn_b': cairn_b,
    'blackhouse_a': blackhouse_a,
    'blackhouse_b': blackhouse_b,
    'turfhouse_a': turfhouse_a,
    'turfhouse_b': turfhouse_b,
    'bothy_a': bothy_a,
    'bothy_b': bothy_b,
    'ropewalk_a': ropewalk_a,
    'netrack_a': netrack_a,
    'netrack_b': netrack_b,
    'mew_a': mew_a,
    'mew_b': mew_b,
    'slingframe_a': slingframe_a,
    'stickhall_a': stickhall_a,
    'naust_a': naust_a,
    'naust_b': naust_b,
    'austrvarda_a': austrvarda_a,
    'garth_a': garth_a,
    'garth_b': garth_b,
    'deedpost_a': deedpost_a,
    'faering_a': faering_a,
    'jetty_a': jetty_a,
    **TIUND_RECIPES,
}

# Preview framing per model (build_kit.frame_camera az / el / margin): the 60 m rope-walk is framed
# tight along its length, Austrvarða with room above the basket.
VIEW = {'ropewalk_a': dict(az=-30.0, el=10.0, margin=0.8), 'austrvarda_a': dict(el=10.0, margin=1.3),
        'mew_b': dict(margin=0.95), 'stickhall_a': dict(margin=0.95), 'deedpost_a': dict(el=10.0, margin=1.6),
        'cairn_a': dict(margin=1.3), 'garth_b': dict(margin=1.2), **TIUND_VIEW}
BUDGET_TRIS = {'austrvarda_a': 1200000}
BUDGET_TRIS_DEFAULT = 400000
BUDGET_MB = 25.0


# ---------------------------------------------------------------------------
# Previews

def frame_with(ob, extra, view=None):
    """Frame the camera (build_kit.frame_camera) on the model plus extra objects (the figure)."""
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    for e in extra:
        pts += [e.matrix_world @ Vector(c) for c in e.bound_box]
    me = bpy.data.meshes.new('FrameProxy')
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    me.from_pydata([tuple(mn), tuple(mx)], [], [])
    px = bpy.data.objects.new('FrameProxy', me)
    bpy.context.scene.collection.objects.link(px)
    v = view or {}
    BK.frame_camera(px, az=opt('--az', v.get('az', -38.0), float), el=opt('--el', v.get('el', 8.0), float),
                    margin=v.get('margin', 1.12))
    bpy.data.objects.remove(px)
    bpy.data.meshes.remove(me)


def place_person(person, ob):
    """Stand the figure just off the model's (-x, -y) corner: from az -38 that is the left edge
    of the silhouette, so the figure stands beside the model and hides none of it."""
    bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    mnx, mxx = min(p.x for p in bb), max(p.x for p in bb)
    mny = min(p.y for p in bb)
    person.location = (mnx - 0.6, mny - 0.6, 0.0)
    person.rotation_euler = (0, 0, math.radians(-60))


def norse_sheet(names):
    files = [os.path.join(PREV, 'norse_' + n + '.png') for n in names if os.path.exists(os.path.join(PREV, 'norse_' + n + '.png'))]
    if not files:
        return
    C = 4
    tw, th = 640, 400
    R = (len(files) + C - 1) // C
    sheet = np.zeros((R * th, C * tw, 4), np.float32)
    sheet[..., 3] = 1
    for i, f in enumerate(files):
        im = bpy.data.images.load(f)
        im.colorspace_settings.name = 'Non-Color'
        im.scale(tw, th)
        px = np.empty(tw * th * 4, np.float32)
        im.pixels.foreach_get(px)
        r, c = divmod(i, C)
        y0 = (R - 1 - r) * th
        sheet[y0:y0 + th, c * tw:(c + 1) * tw] = px.reshape(th, tw, 4)
        bpy.data.images.remove(im)
    im = bpy.data.images.new('norse_sheet', C * tw, R * th)
    im.colorspace_settings.name = 'Non-Color'
    im.pixels.foreach_set(sheet.ravel())
    im.filepath_raw = os.path.join(PREV, 'norse_sheet.png')
    im.file_format = 'PNG'
    im.save()
    log_('sheet:', [os.path.basename(f) for f in files])


# ---------------------------------------------------------------------------

def main():
    if opt('--sheet-only', False):
        norse_sheet(list(RECIPES))
        return
    only = opt('--only', None)
    names = list(RECIPES) if not only else only.split(',')
    for n in names:
        if n not in RECIPES:
            raise SystemExit('unknown model %s (have: %s)' % (n, ', '.join(RECIPES)))
    samples = opt('--samples', 96, int)
    res = tuple(int(x) for x in opt('--res', '1600x1000').split('x'))
    seed = opt('--seed', 7, int)
    os.makedirs(PREV, exist_ok=True)
    fetch_textures.fetch()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    BK.derive_textures()
    mats = make_materials(norse_textures())
    rendering = not opt('--no-render', False)
    if rendering:
        BK.setup_scene(samples, res)
    stats_path = os.path.join(OUT, 'kit_norse_stats.json')
    sock_path = os.path.join(OUT, 'kit_norse_sockets.json')
    stats = json.load(open(stats_path)) if os.path.exists(stats_path) else {}
    socks = json.load(open(sock_path)) if os.path.exists(sock_path) else {}
    over = []
    for name in names:
        t0 = time.time()
        rng = random.Random(seed * 1000 + sum(map(ord, name)))
        log_('building', name)
        model, dress, sock = RECIPES[name](rng)
        ob = BK.mb_to_object(model, name, mats)
        bb = [Vector(c) for c in ob.bound_box]
        st = {'tris': BK.tri_count(ob), 'verts': len(ob.data.vertices),
              'min': [round(min(p[k] for p in bb), 2) for k in range(3)],
              'max': [round(max(p[k] for p in bb), 2) for k in range(3)],
              'materials': [mt.name for mt in ob.data.materials]}
        glb = os.path.join(OUT, name + '.glb')
        if not opt('--no-export', False):
            BK.export_glb(ob, glb)
        st['glbMB'] = round(os.path.getsize(glb) / 1e6, 2) if os.path.exists(glb) else None
        st['buildS'] = round(time.time() - t0, 1)
        stats[name] = st
        socks[name] = sock
        tb = BUDGET_TRIS.get(name, BUDGET_TRIS_DEFAULT)
        if st['tris'] > tb or (st['glbMB'] or 0) > BUDGET_MB:
            over.append(name)
        log_(name, st, sock)
        if rendering:
            dob = BK.mb_to_object(dress, name + '_dress', mats, weighted=False) if dress.F else None
            person = make_person()
            place_person(person, ob)
            ext = max(max(abs(p.x) for p in bb), max(abs(p.y) for p in bb))
            if not opt('--quick', False):
                BK.make_field(ob, radius=max(45.0, ext + 14.0))
            frame_with(ob, [person], VIEW.get(name))
            BK.render(os.path.join(PREV, 'norse_' + name + '.png'))
            log_('rendered', name, '%.0fs' % (time.time() - t0))
            if dob:
                bpy.data.objects.remove(dob)
            bpy.data.objects.remove(person)
        bpy.data.objects.remove(ob)
    with open(stats_path, 'w') as f:
        json.dump(dict(sorted(stats.items())), f, indent=1)
        f.write('\n')
    with open(sock_path, 'w') as f:
        json.dump(dict(sorted(socks.items())), f, indent=1)
        f.write('\n')
    if opt('--sheet', False) or (not only and rendering):
        norse_sheet(list(RECIPES))
    if over:
        log_('OVER BUDGET:', over)
    log_('done')


if __name__ == '__main__':
    main()

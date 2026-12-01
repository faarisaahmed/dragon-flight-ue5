"""
Gestr's look on the stand-in mesh (ROADMAP M3, C35; STORY_BIBLE §3.3, §13; IMPL_M3 §5.2): the textures
FDragonLook (Source/DragonFlight/Private/DragonLook.cpp) puts on SK_DragonFulo, made from the mesh's own
skinning and geometry, so the marks land where the animal's anatomy says and not where the fan's
painting happened to put things.

Run headless (Blender 4.5 LTS; the bake half runs in the system python3 with numpy, PIL and scipy,
because Blender's python has no PIL):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/DragonModel/gestr_look.py -- [options]
  python3 Tools/DragonModel/gestr_look.py --bake <mesh.npz>          (the second half on its own)

Options (after the "--"):
  --preview          also render the Cycles previews (head, left wing, tail) and the UV sheets
  --preview-only     only the previews, from the textures already on disk
  --samples N        Cycles samples for previews (default 64)
  --res N            preview size in pixels (default 1024)
  --keep             keep the intermediate mesh cache (Data/Dragon/Previews/_gestr_mesh.npz)

Reads   Data/Dragon/Fulo/SK_DragonFulo.glb, Data/Dragon/Fulo/Textures/T_Fulo_*.png, Data/Dragon/look.json
Writes  Data/Dragon/Fulo/Textures/ (gitignored)
          T_Gestr_Body_D.png         2048²  the hide re-graded to wet basalt, stroke-bars, the tide-mark throat
          T_Gestr_Body_Glow.png      2048²  the spine glow white-gold at the core, copper at the falloff
          T_Gestr_Eye_D.png          1024²  peat-amber iris, dark limbal ring, FIXED ROUND pupil
          T_Gestr_Fin_Basalt.png     2048²  the fin cloth as natural hide, no emblem
          T_Gestr_Fin_Tideworn.png   2048²  paler, salt-weathered edges
          T_Gestr_Fin_Storm.png      2048²  darker, a blue-black cast
        Data/Dragon/Previews/ (gitignored)
          gestr_head.png, gestr_wing.png, gestr_tail.png   Cycles, the prosthetic slots hidden
          gestr_uv_body.png          the body map x10 with the bars (yellow) and the tide-mark (cyan) outlined
          gestr_uv_crops.png         1:1 crops of the marks, gestr_uv_fin.png the three fins x8, gestr_eye.png

The look, as STORY_BIBLE §3.3 has it:
  hide         dark as wet basalt; luma kept from the stand-in's paint, a cool grey-green cast, never
               the lavender the blue-black paint turned under a real sky
  stroke-bars  pale bone-grey tally notches along each wing's leading edge: vertices skinned mostly to
               the wing's arm chain (WElbow*, WArm, WHand*, the first finger) and within 8 cm of the
               leading edge, cut into 9 bars (6 cm bar, 9 cm gap) centred on the forearm, each ending in
               a notch point like a knife cut on a tally stick
  tide-mark    under the jaw and down the throat from the jaw hinge 0.25 m back along the neck: pale and
               mottled (2-octave noise) with a ragged upper "high-water" edge
  eyes         peat-amber with a dark ring and round pupils at the stand-in pupil's centre and scale
  fins         the prosthetic's hardware (Metal, Metal2, Material.016, Main.*, Lining.002) is hidden at
               runtime; the fin cloth becomes natural hide (no emblem, no red), faint bars on its edge

Masks are evaluated per texel, not per vertex: each Body/Fin triangle near a mark is rasterised through
its UVs with its rest-pose positions, normals and skin weights interpolated, and the mark is decided at
every texel from those, so bar edges are crisp whatever the mesh density and both sides of a UV seam
agree (the 3D position is the same there). Texels round the islands are bled outward for the mips.
"""
import json
import math
import os
import shutil
import subprocess
import sys
import time

import numpy as np

try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FULO = os.path.join(REPO, 'Data', 'Dragon', 'Fulo')
GLB = os.path.join(FULO, 'SK_DragonFulo.glb')
TEX = os.path.join(FULO, 'Textures')
PREV = os.path.join(REPO, 'Data', 'Dragon', 'Previews')
LOOK = os.path.join(REPO, 'Data', 'Dragon', 'look.json')
CACHE = os.path.join(PREV, '_gestr_mesh.npz')
T0 = time.time()

# ---- the look's numbers (STORY_BIBLE §3.3; IMPL_M3 §5.2) -------------------------------------------
BODY_SIZE = 2048
EYE_SIZE = 1024
FIN_SIZE = 2048

BONE_GREY = (168, 162, 150)          # sRGB, the stroke-bars
BARS = 9                             # per wing
BAR_W = 0.06                         # m along the edge
BAR_GAP = 0.09                       # m between bars
BAR_DEPTH = 0.08                     # m from the leading edge
TIDE = (150, 146, 134)               # sRGB, the throat's tide-mark
TIDE_BACK = 0.25                     # m back from the jaw hinge along the neck
TIDE_HEIGHT = 0.085                  # m above the throat's keel, the mean "high-water" line

IRIS_IN = (176, 112, 38)             # sRGB at the pupil
IRIS_OUT = (120, 66, 18)             # sRGB at the ring
LIMBAL = (30, 20, 12)                # sRGB, the dark ring, 6 % of the iris radius
PUPIL_OF_IRIS = 0.30                 # pupil radius / iris radius

# the hide's cast: linear gains on luma (grey-green, cool; R < B < G, all near 1 so the luma stays)
HIDE_CAST = (0.93, 1.04, 0.99)

# Arm chain and first finger (FuloRig.json names); the throat's head/neck/jaw groups; the ears to keep out.
ARM_GROUPS = r'^(WElbow|WElbow2|WArm|WHand\d|Knuckle1|Bone\.059|Bone\.060|Bone\.078|Mem22|Tip1)\.[LR]$'
THROAT_GROUPS = r'^(Head\.1|HeadControl\.1|Jaw\.\d|JawSup\d\.[LR]|Throat.*|ThroatMid.*|ThroatStart.*|ThroatFull.*|neck.*|Neck.*)$'
EAR_GROUPS = r'^(BigEar|SmallEar|SideEar|TopEar).*'
BONES_WANTED = ('WingShoulder.L', 'WElbow.L', 'WElbow2.L', 'WArm.L', 'WHand1.L', 'WHand3.L', 'Knuckle1.L',
                'Bone.059.L', 'Jaw.1', 'Jaw.2', 'Head.1', 'Throat.3')

# The prosthetic's hardware (IMPL_M3 §5.1: hidden at runtime). The previews delete these faces.
HIDDEN_SLOTS = ('Metal', 'Metal2', 'Material.016', 'Main.001', 'Main.002', 'Main.005', 'Lining.002')


def log(*a):
    print('[gestr %5.1fs]' % (time.time() - T0), *a, flush=True)


def argv():
    return sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]


def opt(name, default=None, cast=str):
    a = argv()
    if name not in a:
        return default
    if default is False or default is True:
        return True
    i = a.index(name)
    return cast(a[i + 1]) if i + 1 < len(a) else default


# ---- small numerics shared by both halves ------------------------------------------------------------

def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def srgb_to_lin(c):
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(np.asarray(c, np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)


def _hash3(ix, iy, iz, seed):
    # integer lattice hash -> [0, 1); wraps in uint32 like a shader hash, so it is the same on every machine
    h = (ix.astype(np.int64) * 73856093) ^ (iy.astype(np.int64) * 19349663) ^ (iz.astype(np.int64) * 83492791) ^ (seed * 2654435761)
    h = h & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF) / float(0x1000000)


def vnoise3(p, freq, seed=0):
    """Value noise in 3D (trilinear on a smoothstepped lattice), p (n, 3) in metres, freq in cycles per metre. -> [0, 1)."""
    q = p * freq
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3.0 - 2.0 * f)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out = out + w * _hash3(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out


def fbm3(p, freq, octaves, seed=0):
    amp, tot, s = 1.0, 0.0, 0.0
    for o in range(octaves):
        s = s + amp * vnoise3(p, freq * (2.0 ** o), seed + 17 * o)
        tot += amp
        amp *= 0.5
    return s / tot


# =====================================================================================================
# Bake half (system python3: numpy + PIL + scipy)
# =====================================================================================================

def _img(path, mode='RGBA'):
    from PIL import Image
    return np.asarray(Image.open(path).convert(mode)).astype(np.float32) / 255.0


def _save(arr01, path):
    from PIL import Image
    a = np.clip(arr01 * 255.0 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(a).save(path, optimize=True)
    log('wrote', os.path.relpath(path, REPO), '%.1f MB' % (os.path.getsize(path) / 1e6))


def group_weight(W, names, pattern):
    import re
    idx = [i for i, n in enumerate(names) if re.match(pattern, n)]
    return W[:, idx].sum(1) if idx else np.zeros(W.shape[0], np.float32)


def raster(uv_px, attrs, size):
    """
    Rasterises triangles in texel space. uv_px (n, 3, 2) texel coordinates (x right, y down), attrs
    (n, 3, k) per-corner values. Returns (ys, xs, values (m, k)) for every texel centre inside a triangle
    (an edge texel is kept by both neighbours; the later triangle wins, harmlessly: both interpolate the
    same surface there).
    """
    ys_all, xs_all, vs_all = [], [], []
    for t in range(uv_px.shape[0]):
        P = uv_px[t]
        x0 = max(int(np.floor(P[:, 0].min() - 0.5)), 0)
        x1 = min(int(np.ceil(P[:, 0].max() + 0.5)), size - 1)
        y0 = max(int(np.floor(P[:, 1].min() - 0.5)), 0)
        y1 = min(int(np.ceil(P[:, 1].max() + 0.5)), size - 1)
        if x1 < x0 or y1 < y0:
            continue
        gy, gx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        cx, cy = gx.ravel() + 0.5, gy.ravel() + 0.5
        (ax, ay), (bx, by), (qx, qy) = P
        den = (by - qy) * (ax - qx) + (qx - bx) * (ay - qy)
        if abs(den) < 1e-12:
            continue
        w0 = ((by - qy) * (cx - qx) + (qx - bx) * (cy - qy)) / den
        w1 = ((qy - ay) * (cx - qx) + (ax - qx) * (cy - qy)) / den
        w2 = 1.0 - w0 - w1
        # conservative by 0.75 texel: a texel centre just outside an edge still takes this triangle's
        # (slightly extrapolated) surface, so no hide-coloured line is left along an island's border or
        # a seam (w_i times the height over edge i is the texel's distance from that edge)
        e0 = math.hypot(bx - qx, by - qy)
        e1 = math.hypot(qx - ax, qy - ay)
        e2 = math.hypot(ax - bx, ay - by)
        area2 = abs(den)
        inside = (w0 * area2 / max(e0, 1e-9) >= -0.75) & (w1 * area2 / max(e1, 1e-9) >= -0.75) & (w2 * area2 / max(e2, 1e-9) >= -0.75)
        if not inside.any():
            continue
        w = np.stack([w0[inside], w1[inside], w2[inside]], 1)
        ys_all.append(gy.ravel()[inside])
        xs_all.append(gx.ravel()[inside])
        vs_all.append(w @ attrs[t])
    if not ys_all:
        return np.zeros(0, int), np.zeros(0, int), np.zeros((0, attrs.shape[2]))
    return np.concatenate(ys_all), np.concatenate(xs_all), np.concatenate(vs_all)


def coverage(uv_px_all, size):
    """Island coverage (every triangle of a material), drawn by PIL so 90k triangles cost nothing."""
    from PIL import Image, ImageDraw
    im = Image.new('L', (size, size), 0)
    dr = ImageDraw.Draw(im)
    for P in uv_px_all:
        dr.polygon([(float(P[0, 0]), float(P[0, 1])), (float(P[1, 0]), float(P[1, 1])), (float(P[2, 0]), float(P[2, 1]))], fill=255)
    return np.asarray(im) > 0


def bleed(rgb, alpha, covered, px):
    """
    Spreads an overlay (rgb premultiplied by alpha) px texels outward into texels no island covers, so the
    mips and bilinear lookups at an island's border don't pull in the bare hide around a mark.
    """
    from scipy import ndimage
    a = alpha.copy()
    c = rgb * alpha[..., None]
    for _ in range(px):
        grown_a = ndimage.maximum_filter(a, size=3)
        num = np.stack([ndimage.uniform_filter(c[..., k], size=3) for k in range(3)], -1)
        den = ndimage.uniform_filter(a, size=3)
        take = (~covered) & (grown_a > a)
        safe = np.maximum(den, 1e-6)
        c[take] = (num[take] / safe[take, None]) * grown_a[take, None]
        a[take] = grown_a[take]
    out = np.where(a[..., None] > 1e-6, c / np.maximum(a[..., None], 1e-6), rgb)
    return out, a


def front_curve(P, step=0.02, smooth=5):
    """
    The leading edge of a sheet that runs along +x (a wing's arm, the tail fin): per x slice the front-most
    point (min y, nose is -y), smoothed, resampled to 5 mm. -> (pts (m, 3), arc length (m,)).
    """
    xs = np.arange(P[:, 0].min(), P[:, 0].max() + step, step)
    pts = []
    for x0 in xs:
        b = (P[:, 0] >= x0) & (P[:, 0] < x0 + step)
        if b.sum() < 2:
            continue
        q = P[b]
        i = np.argmin(q[:, 1])
        pts.append([x0 + step * 0.5, q[i, 1], q[i, 2]])
    pts = np.array(pts)
    if len(pts) >= smooth:
        k = np.ones(smooth) / smooth
        for c in (1, 2):
            pad = np.pad(pts[:, c], (smooth // 2, smooth // 2), mode='edge')
            pts[:, c] = np.convolve(pad, k, mode='valid')
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    fine = np.arange(0.0, s[-1], 0.005)
    out = np.stack([np.interp(fine, s, pts[:, c]) for c in range(3)], 1)
    return out, fine


def tally_bars(u_s, d, starts, bar_w, depth, seed, aa):
    """
    The stroke-bar mask at texels with arc length u_s along the edge and in-plane distance d back from it:
    bars bar_w wide at the edge, starting at each of starts, reaching depth (jittered 85-100 % per bar) and
    narrowing to a point, the V of a knife notch cut across a tally stick. Each wraps round the edge (d is
    ~0 on its front) so it reads from above, below and ahead. aa is the anti-alias width in metres.
    """
    rng = np.random.RandomState(seed)
    m = np.zeros_like(u_s)
    for s0 in starts:
        dk = depth * (0.85 + 0.15 * rng.rand())
        lean = (rng.rand() - 0.5) * 0.25 * bar_w      # a hand-cut notch is never quite square to the edge
        c = s0 + bar_w * 0.5 + lean * np.clip(d / dk, 0, 1)
        taper = np.clip((dk - d) / dk, 0.0, 1.0) ** 0.7
        hw = bar_w * 0.5 * np.minimum(1.0, taper * 1.25)
        m = np.maximum(m, np.clip((hw - np.abs(u_s - c)) / aa + 0.5, 0.0, 1.0) * (d < dk))
    return m


def bake_body(mesh, look):
    from scipy.spatial import cKDTree
    co, no, uv, tl, tv, tm, W = (mesh[k] for k in ('co', 'no', 'uv', 'tl', 'tv', 'tm', 'W'))
    names = [str(n) for n in mesh['names']]
    mats = [str(m) for m in mesh['mats']]
    bones = json.loads(str(mesh['bones']))
    S = BODY_SIZE
    body_i = mats.index('Body')
    tris = np.where(tm == body_i)[0]
    uvp = np.stack([uv[tl[tris], 0] * S, (1.0 - uv[tl[tris], 1]) * S], -1)       # (n, 3, 2), y down
    cov = coverage(uvp, S)

    src = _img(os.path.join(TEX, 'T_Fulo_Body_D.png'))
    rgb_lin = srgb_to_lin(src[..., :3])
    luma = rgb_lin @ np.array([0.2126, 0.7152, 0.0722])
    # Wet basalt: the stand-in's paint keeps its value (scales, spots, cavities) but loses its blue: a cool
    # grey-green cast on the luma. Texels of other colour (the gums' pink, the teeth) keep theirs.
    chroma = rgb_lin.max(-1) - rgb_lin.min(-1)
    warm = (rgb_lin[..., 0] > rgb_lin[..., 2] * 1.15) & (chroma > 0.02)
    hide = luma[..., None] * np.array(HIDE_CAST)[None, None, :]
    hide = np.where(warm[..., None], rgb_lin, hide)
    # the scale detail, 0..1 around its local mean, for modulating the marks so they sit IN the hide
    from scipy import ndimage
    lo = ndimage.gaussian_filter(luma, 12)
    detail = np.clip(0.5 + (luma - lo) / (np.maximum(lo, 1e-4) * 4.0), 0.0, 1.0)

    tot = W.sum(1) + 1e-9
    arm = group_weight(W, names, ARM_GROUPS) / tot
    throat_w = group_weight(W, names, THROAT_GROUPS) / tot
    ear_w = group_weight(W, names, EAR_GROUPS) / tot

    overlay = np.zeros((S, S, 3))
    alpha = np.zeros((S, S))
    masks = {}

    # ---- stroke-bars --------------------------------------------------------------------------------
    is_body_v = np.zeros(len(co), bool)
    is_body_v[tv[tris].ravel()] = True
    q = co.copy()
    q[:, 0] = np.abs(q[:, 0])                     # both wings share the left wing's edge (the mesh is symmetric)
    armv = is_body_v & (arm > 0.5) & (q[:, 0] > 0.25)
    curve, s_curve = front_curve(q[armv])
    tree = cKDTree(curve)
    plane = cKDTree(curve[:, :2])                  # depth back from the edge in the wing's plane (x, y)
    # the run of bars, centred on the forearm: from the elbow joint to the wrist
    elbow = np.array(bones['WElbow.L'][1])
    wrist = np.array(bones['Knuckle1.L'][0])
    s_el = s_curve[tree.query(elbow)[1]]
    s_wr = s_curve[tree.query(wrist)[1]]
    run = BARS * BAR_W + (BARS - 1) * BAR_GAP
    s0 = 0.5 * (s_el + s_wr) - run * 0.5
    starts = [s0 + k * (BAR_W + BAR_GAP) for k in range(BARS)]
    log('stroke-bars: edge %.2f m, elbow s=%.2f wrist s=%.2f, run %.2f m from s=%.2f' % (s_curve[-1], s_el, s_wr, run, s0))
    near = arm[tv[tris]].max(1) > 0.2
    near &= q[tv[tris], 0].max(1) > 0.25
    sel = tris[near]
    uvs = np.stack([uv[tl[sel], 0] * S, (1.0 - uv[tl[sel], 1]) * S], -1)
    at = np.concatenate([q[tv[sel]], arm[tv[sel]][..., None]], -1)
    ys, xs, val = raster(uvs, at, S)
    d, j = plane.query(val[:, :2])
    u_s = s_curve[j]
    texel_m = 0.004
    m = tally_bars(u_s, d, starts, BAR_W, BAR_DEPTH, 11, texel_m)
    m *= smoothstep(0.35, 0.55, val[:, 3])        # on the arm chain only, not the membrane or the flank
    bar_mask = np.zeros((S, S))
    np.maximum.at(bar_mask, (ys, xs), m)
    bone = srgb_to_lin(np.array(BONE_GREY) / 255.0)
    # natural, not painted: the scales show through, and the pigment is a touch uneven
    grain = fbm3(val[:, :3], 40.0, 2, seed=5)
    tone = np.zeros((S, S))
    tone[ys, xs] = 0.82 + 0.22 * grain
    bar_rgb = bone[None, None, :] * (tone * (0.80 + 0.30 * detail))[..., None]
    overlay = np.where(bar_mask[..., None] > alpha[..., None], bar_rgb, overlay)
    alpha = np.maximum(alpha, bar_mask)
    masks['bars'] = bar_mask

    # ---- the tide-mark throat --------------------------------------------------------------------------
    hinge = np.array(bones['Jaw.1'][0])
    y_front, y_back = hinge[1] - 0.06, hinge[1] + TIDE_BACK
    keel_v = is_body_v & (np.abs(co[:, 0]) < 0.04) & (co[:, 1] > y_front - 0.1) & (co[:, 1] < y_back + 0.1) & (co[:, 2] < hinge[2])
    kv = co[keel_v]
    ybins = np.arange(y_front - 0.1, y_back + 0.1, 0.02)
    keel = []
    for y0 in ybins:
        b = (kv[:, 1] >= y0) & (kv[:, 1] < y0 + 0.02)
        keel.append(kv[b, 2].min() if b.any() else np.nan)
    keel = np.array(keel)
    ok = ~np.isnan(keel)
    keel = np.interp(ybins, ybins[ok], keel[ok])
    cen = tris[(np.abs(co[tv[tris], 0]).min(1) < 0.30) & (co[tv[tris], 1].max(1) > y_front - 0.08)
               & (co[tv[tris], 1].min(1) < y_back + 0.08) & (co[tv[tris], 2].min(1) < hinge[2])]
    uvs = np.stack([uv[tl[cen], 0] * S, (1.0 - uv[tl[cen], 1]) * S], -1)
    at = np.concatenate([co[tv[cen]], no[tv[cen]], throat_w[tv[cen]][..., None], ear_w[tv[cen]][..., None]], -1)
    ys, xs, val = raster(uvs, at, S)
    p, n = val[:, :3], val[:, 3:6]
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    zk = np.interp(p[:, 1], ybins + 0.01, keel)
    h = p[:, 2] - zk
    # the high-water line: ragged (two octaves), lower at the ends of the patch
    rag = fbm3(p * np.array([1.0, 1.0, 0.6]), 18.0, 2, seed=23) - 0.5
    along = smoothstep(y_front, y_front + 0.07, p[:, 1]) * (1.0 - smoothstep(y_back - 0.08, y_back + 0.02, p[:, 1]))
    line = TIDE_HEIGHT * (0.55 + 0.45 * along) + 0.045 * rag
    m = np.clip((line - h) / 0.006 + 0.5, 0.0, 1.0)
    m *= smoothstep(y_front - 0.02, y_front + 0.04, p[:, 1] + 0.03 * rag)
    m *= 1.0 - smoothstep(y_back - 0.04, y_back + 0.03, p[:, 1] + 0.05 * rag)
    m *= smoothstep(0.30, 0.55, val[:, 6]) * (1.0 - smoothstep(0.15, 0.35, val[:, 7]))
    m *= 1.0 - smoothstep(0.1, 0.45, n[:, 2])      # under the jaw and throat, never on top
    # mottled: two octaves of blotches and a scatter of darker flecks; the patch thins towards its edge
    mot = fbm3(p, 26.0, 2, seed=31)
    fleck = (vnoise3(p, 140.0, seed=37) > 0.78).astype(np.float64)
    edge_thin = np.clip((line - h) / 0.03, 0.0, 1.0)
    m *= 0.55 + 0.45 * edge_thin
    tide_mask = np.zeros((S, S))
    np.maximum.at(tide_mask, (ys, xs), m)
    tone = np.zeros((S, S))
    tone[ys, xs] = (0.72 + 0.42 * mot) * (1.0 - 0.45 * fleck)
    tide = srgb_to_lin(np.array(TIDE) / 255.0)
    tide_rgb = tide[None, None, :] * (tone * (0.85 + 0.25 * detail))[..., None]
    overlay = np.where(tide_mask[..., None] > alpha[..., None], tide_rgb, overlay)
    alpha = np.maximum(alpha, tide_mask * 0.92)
    masks['tide'] = tide_mask
    log('tide-mark: hinge y=%.3f, patch y %.3f .. %.3f, %d texels' % (hinge[1], y_front, y_back, int((tide_mask > 0.5).sum())))

    overlay, alpha = bleed(overlay, alpha, cov, 6)
    out = hide * (1.0 - alpha[..., None]) + overlay * alpha[..., None]
    rgba = np.concatenate([lin_to_srgb(out), src[..., 3:4]], -1)
    _save(rgba, os.path.join(TEX, 'T_Gestr_Body_D.png'))
    return masks


def bake_glow():
    src = _img(os.path.join(TEX, 'T_Fulo_Body_Glow.png'))
    lin = srgb_to_lin(src[..., :3])
    lum = lin.max(-1)            # the stand-in's glow is pure blue: its brightest channel is the glow
    peak = np.percentile(lum[lum > 0.01], 99.5) if (lum > 0.01).any() else 1.0
    t = np.clip(lum / max(peak, 1e-4), 0.0, 1.0)
    core = srgb_to_lin(np.array([255, 246, 222]) / 255.0)      # white-gold
    gold = srgb_to_lin(np.array([246, 196, 110]) / 255.0)
    copper = srgb_to_lin(np.array([196, 104, 46]) / 255.0)     # the falloff
    a = smoothstep(0.0, 0.55, t)[..., None]
    b = smoothstep(0.55, 1.0, t)[..., None]
    col = copper * (1 - a) + gold * a
    col = col * (1 - b) + core * b
    out = col * t[..., None]
    _save(np.concatenate([lin_to_srgb(out), src[..., 3:4]], -1), os.path.join(TEX, 'T_Gestr_Body_Glow.png'))


def bake_eye():
    """Peat-amber, a dark limbal ring, and a round pupil at the stand-in pupil's centre and scale."""
    from scipy import ndimage
    ref = _img(os.path.join(TEX, 'T_Fulo_Eye_D.png'), 'RGB')
    N = EYE_SIZE
    if ref.shape[0] != N:
        from PIL import Image
        ref = np.asarray(Image.fromarray((ref * 255).astype(np.uint8)).resize((N, N), Image.LANCZOS)).astype(np.float32) / 255.0
    dark = ref.mean(-1) < 20 / 255.0
    lab, nl = ndimage.label(dark)
    if nl == 0:
        cx, cy, pr = N * 0.5, N * 0.5, N * 0.109
    else:
        # the pupil is the dark blob nearest the centre (not the vignette in the corners)
        best, bd = 1, 1e9
        for k in range(1, nl + 1):
            yy, xx = np.where(lab == k)
            dd = math.hypot(xx.mean() - N * 0.5, yy.mean() - N * 0.5)
            if len(xx) > 200 and dd < bd:
                best, bd = k, dd
        yy, xx = np.where(lab == best)
        cx, cy = xx.mean() + 0.5, yy.mean() + 0.5
        pr = math.sqrt(len(xx) / math.pi)     # equal area: the round pupil is as big as the oval it replaces
    R = pr / PUPIL_OF_IRIS
    log('eye: pupil centre (%.1f, %.1f) radius %.1f px, iris radius %.1f px' % (cx, cy, pr, R))
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    dx, dy = xx + 0.5 - cx, yy + 0.5 - cy
    r = np.hypot(dx, dy)
    ang = np.arctan2(dy, dx)
    t = np.clip((r - pr) / (R - pr), 0.0, 1.0)
    cin = srgb_to_lin(np.array(IRIS_IN) / 255.0)
    cout = srgb_to_lin(np.array(IRIS_OUT) / 255.0)
    iris = cin * (1 - t[..., None]) + cout * t[..., None]
    # fine radial fibres: angular noise stretched along the radius, two scales; a collarette ring
    # a third of the way out; a few darker crypts
    rng = np.random.RandomState(3)
    fib = np.zeros_like(r)
    for k, (cnt, amp) in enumerate(((180, 0.55), (420, 0.35), (900, 0.2))):
        ph = rng.rand(cnt) * 2 * math.pi
        a_idx = ((ang + math.pi) / (2 * math.pi) * cnt).astype(int) % cnt
        frac = ((ang + math.pi) / (2 * math.pi) * cnt) % 1.0
        v0 = np.sin(ph[a_idx] + r / R * (3.0 + k))
        v1 = np.sin(ph[(a_idx + 1) % cnt] + r / R * (3.0 + k))
        fib += amp * (v0 * (1 - frac) + v1 * frac)
    fib /= 1.1
    coll = np.exp(-((t - 0.32) / 0.05) ** 2)
    pts = np.stack([dx / R, dy / R, np.zeros_like(r)], -1).reshape(-1, 3)
    crypt = fbm3(pts, 9.0, 2, seed=41).reshape(N, N)
    shade = 1.0 + 0.16 * fib + 0.18 * coll - 0.35 * smoothstep(0.62, 0.8, crypt) * (t > 0.15) * (t < 0.9)
    iris = iris * shade[..., None]
    # the dark limbal ring (6 % of the radius) and the dark outside the iris
    ring = srgb_to_lin(np.array(LIMBAL) / 255.0)
    rw = 0.06 * R
    to_ring = smoothstep(R - rw * 1.6, R - rw * 0.4, r)
    col = iris * (1 - to_ring[..., None]) + ring * to_ring[..., None]
    outside = smoothstep(R, R + 0.25 * R, r)
    beyond = ring * 0.9
    col = col * (1 - outside[..., None]) + beyond * outside[..., None]
    # the pupil: black, round, a soft 1.5 px edge
    pup = 1.0 - np.clip((r - pr) / 1.5 + 0.5, 0.0, 1.0)
    col = col * (1 - pup[..., None]) + np.array([0.002, 0.0015, 0.001]) * pup[..., None]
    rgba = np.concatenate([lin_to_srgb(col), np.ones((N, N, 1))], -1)
    _save(rgba, os.path.join(TEX, 'T_Gestr_Eye_D.png'))


def bake_fins(mesh, look):
    """
    The fin cloth (the 'Fin' slot) as natural hide: its shape from T_Fulo_Fin_Red (every texel that is not
    black; the file's alpha is opaque), filled with the hide's own scale detail tiled from T_Fulo_Body_D, the
    folds of the stand-in's plain fin (T_Fulo_Fin_Black's low frequencies), faint bars on the leading edge.
    No emblem: nothing of Fin_Red but its outline is used.
    """
    from scipy import ndimage
    from scipy.spatial import cKDTree
    S = FIN_SIZE
    red = _img(os.path.join(TEX, 'T_Fulo_Fin_Red.png'))
    shape = np.clip((red[..., :3].max(-1) - 0.04) / 0.08, 0.0, 1.0)
    shape = ndimage.binary_fill_holes(shape > 0.5).astype(np.float64)   # the emblem's texels are inside the shape too
    shape = ndimage.gaussian_filter(shape, 0.8)
    black = _img(os.path.join(TEX, 'T_Fulo_Fin_Black.png'))
    bl = srgb_to_lin(black[..., :3]).mean(-1)
    folds = ndimage.gaussian_filter(bl, 10.0)
    folds = folds / max(np.percentile(folds[shape > 0.5], 90), 1e-5)
    rim = np.clip(ndimage.gaussian_filter(bl, 1.0) - folds * np.percentile(bl[shape > 0.5], 50), 0, None)
    rim = rim / max(np.percentile(rim[shape > 0.5], 99), 1e-5)

    body = srgb_to_lin(_img(os.path.join(TEX, 'T_Fulo_Body_D.png'))[..., :3]) @ np.array([0.2126, 0.7152, 0.0722])
    BS = body.shape[0]
    co, no, uv, tl, tv, tm = (mesh[k] for k in ('co', 'no', 'uv', 'tl', 'tv', 'tm'))
    mats = [str(m) for m in mesh['mats']]
    bi = mats.index('Body')
    cen = co[tv].mean(1)

    def texels(tris):
        return coverage(np.stack([uv[tl[tris], 0] * BS, (1.0 - uv[tl[tris], 1]) * BS], -1), BS)

    # the natural fin (the right one is part of Body): its paint's level, which the cloth must match
    nat = texels(np.where((tm == bi) & (cen[:, 1] > 3.0) & (cen[:, 0] < -0.1))[0])
    nat_mean = float(np.median(body[nat])) if nat.any() else 0.0006
    # the hide's detail, from the wing membrane's upper face (spots and scale, no ribs): the largest square
    # inside that island, tiled with random flips
    mem = texels(np.where((tm == bi) & (np.abs(cen[:, 0]) > 2.3) & (no[tv].mean(1)[:, 2] > 0.3))[0])
    inner = ndimage.distance_transform_edt(mem)
    cy, cx = np.unravel_index(np.argmax(inner), inner.shape)
    half = int(min(inner[cy, cx] / math.sqrt(2.0) - 2, 256))
    tile = body[cy - half:cy + half, cx - half:cx + half]
    log('fin: natural fin paint median linear %.5f over %d texels; hide tile %d² at (%d, %d)' % (nat_mean, int(nat.sum()), 2 * half, cx, cy))
    tile = tile / max(float(np.median(tile)), 1e-6)
    tile = np.clip(tile, 0.3, 3.0)
    th, tw = tile.shape
    rng = np.random.RandomState(9)
    hide_d = np.ones((S, S))
    for y in range(0, S, th):
        for x in range(0, S, tw):
            t = tile[::-1] if rng.rand() < 0.5 else tile
            t = t[:, ::-1] if rng.rand() < 0.5 else t
            hide_d[y:y + th, x:x + tw] = t[:min(th, S - y), :min(tw, S - x)]
    hide_d = ndimage.gaussian_filter(hide_d, 0.6)

    # faint bars on the fin's leading edge: per texel 3D position from the Fin triangles (two faces)
    fi = mats.index('Fin')
    ft = np.where(tm == fi)[0]
    uvs = np.stack([uv[tl[ft], 0] * S, (1.0 - uv[tl[ft], 1]) * S], -1)
    ys, xs, val = raster(uvs, co[tv[ft]].astype(np.float64), S)
    fin_v = np.unique(tv[ft].ravel())
    curve, s_curve = front_curve(co[fin_v], step=0.03)
    d, j = cKDTree(curve[:, :2]).query(val[:, :2])
    run_n = 7
    pitch = (s_curve[-1] - 0.1) / run_n
    starts = [0.05 + k * pitch for k in range(run_n)]
    bm = tally_bars(s_curve[j], d, starts, 0.04, 0.07, 13, 0.004)
    fin_bars = np.zeros((S, S))
    np.maximum.at(fin_bars, (ys, xs), bm)
    fin_bars = ndimage.grey_dilation(fin_bars, size=3) * shape     # texel-centre gaps on thin triangles

    body_tint = np.array(look_slot(look, 'Body').get('tint', [0.62, 0.64, 0.62]))
    fin_tint = np.array(look_slot(look, 'Fin').get('tint', [1, 1, 1]))
    # match the natural fin on the other side: its paint times the Body tint, through the Fin tint
    base_lin = nat_mean * body_tint / np.maximum(fin_tint, 1e-3) * np.array(HIDE_CAST)
    dist_in = ndimage.distance_transform_edt(shape > 0.5)
    edge = np.exp(-dist_in / 9.0)

    def make(name, base_gain, cast, edge_col, edge_amt, bar_amt, salt):
        col = base_lin * base_gain * np.array(cast)
        v = (0.55 + 0.45 * np.clip(folds, 0, 1.6)) * hide_d
        rgb = col[None, None, :] * v[..., None]
        rgb = rgb * (1.0 + 1.6 * rim[..., None])                       # the scalloped rim reads a little paler
        if edge_amt > 0:
            nz = fbm3(np.stack([xs_full, ys_full, np.zeros_like(xs_full)], -1).reshape(-1, 3) / S, 22.0, 2, seed=salt).reshape(S, S)
            e = np.clip(edge * (0.6 + 0.8 * nz) * edge_amt, 0, 1)
            rgb = rgb * (1 - e[..., None]) + np.array(edge_col)[None, None, :] * (0.8 + 0.4 * nz[..., None]) * e[..., None]
        # faint: a paler streak of the same hide (bone-grey itself would be fifty times the cloth's value)
        b = fin_bars * bar_amt
        rgb = rgb * (1 - b[..., None]) + rgb * 6.0 * b[..., None]
        # outside the shape: the hide's colour, so the mips at the cloth's edge stay dark
        rgb = rgb * shape[..., None] + col[None, None, :] * (1 - shape[..., None])
        _save(np.concatenate([lin_to_srgb(rgb), np.ones((S, S, 1))], -1), os.path.join(TEX, 'T_Gestr_Fin_%s.png' % name))

    ys_full, xs_full = np.mgrid[0:S, 0:S].astype(np.float64)
    salt_lin = srgb_to_lin(np.array([150, 150, 142]) / 255.0) * body_tint / np.maximum(fin_tint, 1e-3)
    make('Basalt', 1.0, (1.0, 1.0, 1.0), None, 0.0, 0.6, 0)
    make('Tideworn', 1.2, (1.02, 1.0, 0.96), salt_lin * 0.30, 0.40, 0.6, 51)
    make('Storm', 0.72, (0.88, 0.93, 1.10), None, 0.0, 0.4, 0)


def look_slot(look, slot):
    for s in look.get('slots', []):
        if s.get('slot') == slot:
            return s
    return {}


def uv_sheets(masks):
    """UV sheets: the new body map brightened (it is near-black) with the marks outlined, the fin, the eye."""
    from PIL import Image, ImageDraw
    from scipy import ndimage
    os.makedirs(PREV, exist_ok=True)
    b = _img(os.path.join(TEX, 'T_Gestr_Body_D.png'))[..., :3]
    vis = np.clip(lin_to_srgb(np.clip(srgb_to_lin(b) * 10.0, 0, 1)), 0, 1)
    for k, col in (('bars', (1.0, 0.85, 0.2)), ('tide', (0.2, 0.9, 1.0))):
        m = masks[k] > 0.5
        edge = m ^ ndimage.binary_erosion(m, iterations=2)
        vis[edge] = col
    im = Image.fromarray((vis * 255).astype(np.uint8)).resize((1024, 1024), Image.LANCZOS)
    dr = ImageDraw.Draw(im)
    dr.text((10, 10), 'T_Gestr_Body_D x10 (bars yellow, tide-mark cyan)', fill=(255, 255, 255))
    im.save(os.path.join(PREV, 'gestr_uv_body.png'))
    # 1:1 crops round the largest pieces of each mark (each wing's upper and lower face, the throat's
    # islands), for judging the shapes
    crops = []
    for k in ('bars', 'tide'):
        lab, n = ndimage.label(ndimage.binary_dilation(masks[k] > 0.5, iterations=24))
        if n == 0:
            continue
        sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
        for c in (np.argsort(-sizes)[:3] + 1):
            ys, xs = np.where(lab == c)
            cx, cy = int(xs.mean()), int(ys.mean())
            x0, y0 = min(max(cx - 256, 0), BODY_SIZE - 512), min(max(cy - 256, 0), BODY_SIZE - 512)
            crops.append(Image.fromarray((vis[y0:y0 + 512, x0:x0 + 512] * 255).astype(np.uint8)))
    if crops:
        sheet = Image.new('RGB', (512 * len(crops), 512))
        for i, c in enumerate(crops):
            sheet.paste(c, (512 * i, 0))
        sheet.resize((256 * len(crops), 256), Image.LANCZOS).save(os.path.join(PREV, 'gestr_uv_crops.png'))
    fins = [Image.open(os.path.join(TEX, 'T_Gestr_Fin_%s.png' % n)).convert('RGB') for n in ('Basalt', 'Tideworn', 'Storm')]
    sheet = Image.new('RGB', (1536, 512))
    for i, f in enumerate(fins):
        a = np.asarray(f).astype(np.float32) / 255.0
        a = lin_to_srgb(np.clip(srgb_to_lin(a) * 8.0, 0, 1))
        sheet.paste(Image.fromarray((a * 255).astype(np.uint8)).resize((512, 512), Image.LANCZOS), (512 * i, 0))
    ImageDraw.Draw(sheet).text((10, 10), 'T_Gestr_Fin_{Basalt,Tideworn,Storm} x8', fill=(255, 255, 255))
    sheet.save(os.path.join(PREV, 'gestr_uv_fin.png'))
    e = Image.open(os.path.join(TEX, 'T_Gestr_Eye_D.png')).convert('RGB').resize((512, 512), Image.LANCZOS)
    e.save(os.path.join(PREV, 'gestr_eye.png'))


def bake_main(npz):
    from PIL import Image  # noqa: F401  (fail early, with a clear message, when PIL is missing)
    mesh = np.load(npz)
    look = json.load(open(LOOK, encoding='utf-8')) if os.path.exists(LOOK) else {}
    os.makedirs(TEX, exist_ok=True)
    masks = bake_body(mesh, look)
    bake_glow()
    bake_eye()
    bake_fins(mesh, look)
    if opt('--sheets', False):
        uv_sheets(masks)
    total = sum(os.path.getsize(os.path.join(TEX, f)) for f in os.listdir(TEX) if f.startswith('T_Gestr_'))
    log('T_Gestr_* total %.1f MB (budget 80 MB)' % (total / 1e6))
    if total > 80e6:
        raise SystemExit('T_Gestr_* textures exceed the 80 MB budget')


# =====================================================================================================
# Blender half
# =====================================================================================================

def import_fulo():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=GLB)
    mesh_ob = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('DragonFulo'))
    # the glb carries a stray icosphere (the rig's widget); it is not part of the skinned mesh
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o is not mesh_ob:
            bpy.data.objects.remove(o, do_unlink=True)
    arm_ob = next((o for o in bpy.data.objects if o.type == 'ARMATURE'), None)
    return mesh_ob, arm_ob


def extract(mesh_ob, arm_ob, path):
    """Rest-pose positions (world, metres), normals, UVs, loop triangles, materials, skin weights, a few bones."""
    me = mesh_ob.data
    me.calc_loop_triangles()
    nv, nl, nt = len(me.vertices), len(me.loops), len(me.loop_triangles)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get('co', co)
    M = np.array(mesh_ob.matrix_world, dtype=np.float64)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    no = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get('normal', no)
    no = no.reshape(-1, 3) @ np.linalg.inv(M[:3, :3])     # normals by the inverse transpose
    no /= np.maximum(np.linalg.norm(no, axis=1, keepdims=True), 1e-9)
    uv = np.empty(nl * 2, np.float32)
    me.uv_layers[0].data.foreach_get('uv', uv)
    tl = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get('loops', tl)
    tv = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get('vertices', tv)
    tm = np.empty(nt, np.int32)
    me.loop_triangles.foreach_get('material_index', tm)
    names = [g.name for g in mesh_ob.vertex_groups]
    W = np.zeros((nv, len(names)), np.float32)
    for v in me.vertices:
        for g in v.groups:
            W[v.index, g.group] = g.weight
    bones = {}
    if arm_ob:
        A = arm_ob.matrix_world
        for b in arm_ob.data.bones:
            if b.name in BONES_WANTED:
                bones[b.name] = [list(A @ b.head_local), list(A @ b.tail_local)]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez_compressed(path, co=co.astype(np.float32), no=no.astype(np.float32), uv=uv.reshape(-1, 2), tl=tl.reshape(-1, 3),
                        tv=tv.reshape(-1, 3), tm=tm, W=W, names=np.array(names), mats=np.array([m.name for m in me.materials]),
                        bones=json.dumps(bones))
    log('extracted %d verts, %d tris, %d groups, %d bones -> %s' % (nv, nt, len(names), len(bones), os.path.relpath(path, REPO)))


# ---- previews ------------------------------------------------------------------------------------------

def _tex_node(nt, name, colour=True):
    import bpy
    path = os.path.join(TEX, name + '.png')
    if not os.path.exists(path):
        return None
    im = bpy.data.images.get(name + '.png') or bpy.data.images.load(path)
    im.colorspace_settings.name = 'sRGB' if colour else 'Non-Color'
    n = nt.nodes.new('ShaderNodeTexImage')
    n.image = im
    return n


def _surface(name, tex, tint, rough, sheen, sheen_col, sat=1.0, normal=None, nstr=1.0, uvscale=1.0, emis=None, emis_col=None, spec=0.5):
    """A Principled stand-in for M_FuloSurface: colour map x Tint, saturation, roughness floor, the sheen."""
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes['Principled BSDF']
    col = None
    if tex:
        t = _tex_node(nt, tex)
        if t:
            mul = nt.nodes.new('ShaderNodeMix')
            mul.data_type = 'RGBA'
            mul.blend_type = 'MULTIPLY'
            mul.inputs['Factor'].default_value = 1.0
            nt.links.new(t.outputs['Color'], mul.inputs[6])
            mul.inputs[7].default_value = (*tint, 1.0)
            col = mul.outputs[2]
    if col is None:
        bs.inputs['Base Color'].default_value = (*tint, 1.0)
    else:
        hs = nt.nodes.new('ShaderNodeHueSaturation')
        hs.inputs['Saturation'].default_value = sat
        nt.links.new(col, hs.inputs['Color'])
        nt.links.new(hs.outputs['Color'], bs.inputs['Base Color'])
    bs.inputs['Roughness'].default_value = rough
    bs.inputs['Specular IOR Level'].default_value = spec
    if sheen > 0:
        bs.inputs['Sheen Weight'].default_value = min(1.0, sheen * 2.0)
        bs.inputs['Sheen Tint'].default_value = (*sheen_col, 1.0)
        bs.inputs['Sheen Roughness'].default_value = 0.35
    if normal:
        nm = _tex_node(nt, normal, colour=False)
        if nm:
            if uvscale != 1.0:
                tc = nt.nodes.new('ShaderNodeTexCoord')
                mp = nt.nodes.new('ShaderNodeMapping')
                mp.inputs['Scale'].default_value = (uvscale, uvscale, 1)
                nt.links.new(tc.outputs['UV'], mp.inputs['Vector'])
                nt.links.new(mp.outputs['Vector'], nm.inputs['Vector'])
            nn = nt.nodes.new('ShaderNodeNormalMap')
            nn.inputs['Strength'].default_value = nstr
            nt.links.new(nm.outputs['Color'], nn.inputs['Color'])
            nt.links.new(nn.outputs['Normal'], bs.inputs['Normal'])
    if emis and emis_col:
        e = _tex_node(nt, emis)
        if e:
            nt.links.new(e.outputs['Color'], bs.inputs['Emission Color'])
            bs.inputs['Emission Strength'].default_value = emis_col
    return m


def dress(mesh_ob, look, wet):
    """The preview materials, from look.json like FDragonLook::Apply, and the hidden slots deleted."""
    import bmesh
    me = mesh_ob.data
    slots = {s['slot']: s for s in look.get('slots', [])}

    def lerp(a, b, t):
        return a + (b - a) * t

    def sl(name, key, default):
        return slots.get(name, {}).get(key, default)

    def sheen_of(name, default):
        d, w = sl(name, 'sheenDry', -1), sl(name, 'sheenWet', -1)
        return default if d < 0 else lerp(d, w if w >= 0 else d, wet)

    def rough_of(name, default):
        d, w = sl(name, 'roughMinDry', -1), sl(name, 'roughMinWet', -1)
        return default if d < 0 else lerp(d, w if w >= 0 else d, wet)

    sc = tuple(sl('Body', 'sheenColour', [1, 1, 1]))
    built = {
        'Body': _surface('P_Body', sl('Body', 'texture', 'T_Gestr_Body_D'), tuple(sl('Body', 'tint', [0.62, 0.64, 0.62])),
                         rough_of('Body', 0.55), sheen_of('Body', 0.08), sc, sat=0.4, normal='T_Fulo_Body_N', spec=0.22),
        'Claws': _surface('P_Claws', 'T_Gestr_Body_D', tuple(sl('Claws', 'tint', [0.95, 0.92, 0.86])), 0.45, 0.05, sc, sat=0.4,
                          normal='T_Fulo_Body_N', nstr=1.5, spec=0.4),
        'Fin': _surface('P_Fin', sl('Fin', 'texture', 'T_Gestr_Fin_Basalt'), tuple(sl('Fin', 'tint', [1, 1, 1])), 0.6,
                        sheen_of('Fin', 0.05), tuple(sl('Fin', 'sheenColour', [1, 1, 1])), normal='T_Fulo_Leather_N', nstr=0.5, uvscale=3.0,
                        spec=0.33),
        'Eyes': _surface('P_Eyes', sl('Eyes', 'texture', 'T_Gestr_Eye_D'), tuple(sl('Eyes', 'tint', [1, 1, 1])), 0.14, 0.0, sc, sat=1.35,
                         spec=0.45),
        'EarBumps': _surface('P_Ear', None, tuple(sl('EarBumps', 'tint', [0.02, 0.022, 0.02])), 0.6, 0.1, sc, spec=0.4),
        'Mouth': _surface('P_Mouth', 'T_Fulo_Mouth_D', (1, 1, 1), 0.25, 0.0, sc),
        'Teeth': _surface('P_Teeth', 'T_Fulo_Teeth_D', (1, 1, 1), 0.35, 0.0, sc),
        'Tongue': _surface('P_Tongue', None, (0.435, 0.195, 0.212), 0.3, 0.0, sc),
    }
    hidden = [i for i, m in enumerate(me.materials) if m and m.name in HIDDEN_SLOTS]
    for i, m in enumerate(list(me.materials)):
        if m and m.name in built:
            me.materials[i] = built[m.name]
    bm = bmesh.new()
    bm.from_mesh(me)
    kill = [f for f in bm.faces if f.material_index in hidden]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context='VERTS')
    bm.to_mesh(me)
    bm.free()
    log('preview: hid %d faces of %s' % (len(kill), ', '.join(me.materials[i].name for i in hidden) if hidden else 'nothing'))


def setup_scene(samples, res):
    import bpy
    from mathutils import Vector
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = 'GPU'
    except Exception as ex:  # noqa: BLE001
        log('GPU unavailable:', ex)
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 6
    sc.render.resolution_x = sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.render.image_settings.file_format = 'PNG'
    w = bpy.data.worlds.new('Sky')
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    o = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    sky = nt.nodes.new('ShaderNodeTexSky')
    try:
        sky.sky_type = 'NISHITA'
        sky.sun_elevation = math.radians(28)
        sky.sun_rotation = math.radians(60)
        sky.sun_disc = False
        bg.inputs['Strength'].default_value = 0.3
    except Exception:  # noqa: BLE001
        bg.inputs['Strength'].default_value = 1.0
    # a northern sky: the physical sky's colour half way to a neutral grey, so the hide's own cast shows
    mix = nt.nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.inputs['Factor'].default_value = 0.5
    nt.links.new(sky.outputs['Color'], mix.inputs[6])
    mix.inputs[7].default_value = (0.32, 0.33, 0.34, 1.0)
    nt.links.new(mix.outputs[2], bg.inputs['Color'])
    nt.links.new(bg.outputs[0], o.inputs[0])
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -0.78))
    gm = bpy.data.materials.new('PreviewGround')
    gm.use_nodes = True
    gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.09, 0.09, 0.075, 1)
    gm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.95
    bpy.context.active_object.data.materials.append(gm)
    ld = bpy.data.lights.new('Sun', 'SUN')
    ld.energy = 3.5
    ld.angle = math.radians(2.0)
    ld.color = (1.0, 0.96, 0.9)
    lo = bpy.data.objects.new('Sun', ld)
    sc.collection.objects.link(lo)
    d = Vector((-0.45, -0.7, 0.55)).normalized()
    lo.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    cd = bpy.data.cameras.new('Cam')
    cd.lens = 50
    cd.clip_start = 0.02
    cd.clip_end = 200
    co = bpy.data.objects.new('Cam', cd)
    sc.collection.objects.link(co)
    sc.camera = co


def shoot(path, target, frm, lens=50):
    import bpy
    from mathutils import Vector
    co = bpy.data.objects['Cam']
    co.data.lens = lens
    co.location = Vector(frm)
    d = (Vector(target) - Vector(frm)).normalized()
    co.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def compose(path, parts):
    """Panels side by side into one PNG (Blender's own image I/O: its python has no PIL)."""
    import bpy
    ims = [bpy.data.images.load(p) for p in parts]
    w, h = ims[0].size
    px = []
    for im in ims:
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        px.append(a.reshape(h, w, 4))
    out = np.concatenate(px, 1)
    o = bpy.data.images.new(os.path.basename(path), w * len(ims), h, alpha=False)
    o.pixels.foreach_set(out.ravel())
    o.filepath_raw = path
    o.file_format = 'PNG'
    o.save()
    for im in ims:
        bpy.data.images.remove(im)
    for p in parts:
        os.remove(p)
    log('rendered', os.path.relpath(path, REPO), '(%d panels)' % len(parts))


def previews(mesh_ob, look, samples, res):
    """
    Three sheets of two panels each (Blender world, metres: nose -Y, his left wing +X, up +Z; the head
    y -0.85 .. -1.37, the left eye at (0.09, -1.21, -0.15), the throat under y -0.96 .. -0.65, the tail fins
    y 3.1 .. 4.8, the fin cloth on the left):
      gestr_head   3/4 from below (the throat's tide-mark, both eyes) | the left eye close (amber, round pupil)
      gestr_wing   the left wing's leading edge from ahead and above | from below
      gestr_tail   the tail from above and behind | from the left at fin height (nothing may float)
    """
    os.makedirs(PREV, exist_ok=True)
    dress(mesh_ob, look, wet=0.0)
    setup_scene(samples, res)
    tmp = lambda n: os.path.join(PREV, '_gestr_%s.png' % n)  # noqa: E731
    shoot(tmp('h1'), (0.0, -0.95, -0.22), (0.85, -2.3, -0.72), lens=50)
    shoot(tmp('h2'), (0.13, -1.22, -0.14), (0.62, -1.48, -0.06), lens=85)
    compose(os.path.join(PREV, 'gestr_head.png'), [tmp('h1'), tmp('h2')])
    shoot(tmp('w1'), (1.3, -0.35, 0.45), (1.9, -2.3, 1.5), lens=40)
    shoot(tmp('w2'), (1.3, -0.3, 0.4), (1.6, -2.0, -0.55), lens=40)
    compose(os.path.join(PREV, 'gestr_wing.png'), [tmp('w1'), tmp('w2')])
    shoot(tmp('t1'), (0.1, 3.7, -0.22), (0.9, 5.9, 1.3), lens=40)
    shoot(tmp('t2'), (0.1, 3.6, -0.22), (2.6, 3.3, -0.05), lens=40)
    compose(os.path.join(PREV, 'gestr_tail.png'), [tmp('t1'), tmp('t2')])


def blender_main():
    preview = opt('--preview', False)
    preview_only = opt('--preview-only', False)
    samples = opt('--samples', 64, int)
    res = opt('--res', 1024, int)
    look = json.load(open(LOOK, encoding='utf-8')) if os.path.exists(LOOK) else {}
    mesh_ob, arm_ob = import_fulo()
    if not preview_only:
        extract(mesh_ob, arm_ob, CACHE)
        py = shutil.which('python3') or '/usr/bin/python3'
        cmd = [py, '-I', os.path.abspath(__file__), '--bake', CACHE] + (['--sheets'] if (preview or opt('--sheets', False)) else [])
        log('bake:', ' '.join(cmd))
        r = subprocess.run(cmd)
        if r.returncode != 0:
            raise SystemExit('bake failed (%d)' % r.returncode)
        if not opt('--keep', False) and os.path.exists(CACHE):
            os.remove(CACHE)
    if preview or preview_only:
        previews(mesh_ob, look, samples, res)
    log('done')


if __name__ == '__main__':
    if IN_BLENDER:
        blender_main()
    else:
        a = argv()
        if '--bake' not in a:
            raise SystemExit(__doc__)
        bake_main(a[a.index('--bake') + 1])

# Bakes T_CampWear for the landscape material (FIX_Terrain.md F8): the hunt camp's worn ground, from
# the camp's own spots in Hunt.json, so the clearing reads as lived-in (trodden paths, flattened grass,
# bare earth and ash round the hearth) instead of bald.
#
#   python3 -I Staging/Terrain/camp_wear.py --hunt Data/World/Hunt.json --noise Staging/Terrain/T_GroundNoise.png \
#       --camp camp_lundr --out Staging/Terrain/CampWear_camp_lundr.png [--half 80] [--px 512]
#
# Output: RGBA8, LINEAR (import with SRGB off, no mips, clamp), covering centre +- half metres:
#   R trampled (flattened, bleached turf; grass thinned)    G trodden path / bare earth (no grass)
#   B hearth ash and charcoal                                A unused (255)
# and <out>.json {"x0", "y0", "size"} in metres (UE axes) for the material's CampRect parameter.
# Routes: the few lines people really walk - hearth to beds, racks, wood and nets, the gate to the posts
# and on to the drag-road - each a gentle curve, worn hardest near the hearth.
import argparse, json, os
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument('--hunt', required=True)
ap.add_argument('--noise', required=True)
ap.add_argument('--camp', default='camp_lundr')
ap.add_argument('--out', required=True)
ap.add_argument('--half', type=float, default=80.0)
ap.add_argument('--px', type=int, default=512)
a = ap.parse_args()

hunt = json.load(open(a.hunt))
camp = next(c for c in hunt['camps'] if c['id'] == a.camp)
spots = {s['id']: np.array([float(s['x']), float(s['y'])]) for s in camp['spots']}
cx, cy = camp['centre']
x0, y0, size = cx - a.half, cy - a.half, 2 * a.half
g = (np.arange(a.px) + 0.5) / a.px * size
X, Y = np.meshgrid(x0 + g, y0 + g)           # row j = y, column i = x (UE axes), as the shader samples it

noise = np.asarray(Image.open(a.noise)).astype(np.float32) / 255.0
def gn(u, v, ch):
    n = noise.shape[0]
    x = (u * n - 0.5) % n; y = (v * n - 0.5) % n
    i = np.floor(x).astype(int); j = np.floor(y).astype(int); fx = x - i; fy = y - j
    i1 = (i + 1) % n; j1 = (j + 1) % n
    c = noise[..., ch]
    return (c[j, i] * (1 - fx) + c[j, i1] * fx) * (1 - fy) + (c[j1, i] * (1 - fx) + c[j1, i1] * fx) * fy
def ss(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

def mid(p, q, bend):
    m = (p + q) / 2; d = q - p; n = np.array([-d[1], d[0]]) / (np.linalg.norm(d) + 1e-6)
    return m + n * bend
# (from, to, how worn 0..1, sideways bend of the curve in metres)
ROUTES = [('fire', 'leanto_a1', 1.0, 1.2), ('fire', 'leanto_b1', 1.0, -1.5), ('fire', 'mend_2', 0.9, 0.8),
          ('mend_2', 'mend_1', 0.6, 0.3), ('fire', 'wood_pile', 0.8, -1.0), ('fire', 'gate', 1.0, 2.0),
          ('gate', 'post_horn', 0.5, 0.8), ('gate', 'post_watch', 0.45, -1.2), ('fire', 'net_pile', 0.6, 1.0),
          ('fire', 'splice', 0.5, -0.6)]
segs = []
for p, q, strength, bend in ROUTES:
    if p in spots and q in spots:
        P, Q = spots[p], spots[q]; M = mid(P, Q, bend)
        segs += [(P, M, strength, 0.0), (M, Q, strength, 0.5)]
if 'gate' in spots:
    G = spots['gate']; R1 = G + np.array([6.0, -25.0]); R2 = G + np.array([18.0, -70.0])   # toward the drag-road (north)
    segs += [(G, R1, 1.0, 0.0), (R1, R2, 0.9, 0.5)]

jx = (gn(X / 60.0, Y / 60.0, 3) - 0.5) * 4.0
jy = (gn(X / 60.0 + 0.37, Y / 60.0 + 0.61, 3) - 0.5) * 4.0
xx = X + jx * 0.6; yy = Y + jy * 0.6
path = np.zeros_like(X)
for A, B, strength, t0 in segs:
    ab = B - A; L2 = float((ab ** 2).sum())
    t = np.clip(((xx - A[0]) * ab[0] + (yy - A[1]) * ab[1]) / L2, 0, 1)
    d = np.hypot(xx - (A[0] + ab[0] * t), yy - (A[1] + ab[1] * t))
    tt = t0 + t * 0.5
    w = 0.45 + 0.25 * np.sin(tt * 11.0 + A[0]) + 0.35 * strength
    path = np.maximum(path, strength * (1 - 0.45 * tt) * (1 - ss(w * 0.35, w * 1.3, d)))
n = gn(X / 70.0, Y / 70.0, 2)
dc = np.hypot(X - cx, Y - cy)
wear = (1 - ss(camp['radius'] * 0.45, camp['radius'] * 1.1, dc + (n - 0.5) * 18)) * (0.35 + 0.5 * ss(0.35, 0.65, n))
for k in ('leanto_a1', 'leanto_b1', 'mend_1', 'mend_2', 'net_pile', 'wood_pile', 'splice', 'gate'):
    if k in spots:
        dd = np.hypot(X - spots[k][0], Y - spots[k][1]) + (n - 0.5) * 3.0
        wear = np.maximum(wear, 0.9 * (1 - ss(1.5, 4.5, dd)))
hearth = np.zeros_like(X)
if 'fire' in spots:
    df = np.hypot(X - spots['fire'][0], Y - spots['fire'][1])
    hearth = 1 - ss(1.2, 2.6, df + (n - 0.5) * 0.8)
    path = np.maximum(path, 1 - ss(2.0, 4.5, df + (n - 0.5) * 1.5))     # bare earth round the hearth
wear = np.maximum(wear, path)
img = np.dstack([wear, path, hearth, np.ones_like(X)])
Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(a.out)
meta = {'camp': a.camp, 'x0': x0, 'y0': y0, 'size': size, 'px': a.px,
        'note': 'T_CampWear: R trampled, G path/bare earth, B hearth ash; linear; material CampRect = (x0, y0, 1/size, 1) metres'}
json.dump(meta, open(os.path.splitext(a.out)[0] + '.json', 'w'), indent=1)
print('wrote', a.out, meta)

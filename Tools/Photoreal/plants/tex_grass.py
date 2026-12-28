"""pl_grass: the blade atlas. 32 upright strips (v 0 root .. 1 tip), cut out of scanned grass blades (ambientCG Foliage001 and
Foliage005, Poly Haven grass_medium_02, all CC0), straightened, then set to the colours measured for North Atlantic turf."""
import numpy as np
from scipy import ndimage as ndi
import texlib as T

W, H, N = 64, 2048, 32
F1, O1 = T.acg("Foliage001", "Color"), T.acg("Foliage001", "Opacity", data=True)
F5, O5 = T.acg("Foliage005", "Color"), T.acg("Foliage005", "Opacity", data=True)
xs = [(0.02, .10), (.13, .19), (.19, .30), (.33, .385), (.40, .50), (.53, .585), (.62, .71), (.72, .795)]
scans = [T.straighten(F1, O1, (a, 0.03, b, 0.93), W, H) for a, b in xs]
f5 = []
for y0, y1 in ((.13, .30), (.42, .56), (.70, .84)):
    f5.append(T.straighten(F5, O5, (0.05, y0, 0.98, y1), W, H, horizontal=True))
wide = [s for s in f5]                     # olive, dark, straw
v = np.linspace(1, 0, H)[:, None]          # image row 0 = tip
x = np.linspace(-1, 1, W)[None]
C = lambda *p: np.array(p, np.float32)     # linear albedo  # noqa: E731


def ramp(stops):
    return np.stack([np.interp(v[:, 0], [s[0] for s in stops], [s[1][k] for s in stops]) for k in range(3)], -1)[:, None]


# measured from photographs of grazed and ungrazed sea-cliff turf, set back to albedo
G1, G2, G3, G4 = C(.078, .130, .022), C(.105, .165, .030), C(.135, .180, .036), C(.056, .100, .024)
OL, YE = C(.170, .175, .045), C(.330, .270, .080)
ST, ST2, DB, DK = C(.460, .370, .190), C(.560, .480, .290), C(.230, .155, .075), C(.110, .070, .038)
PU, PA, RD = C(.190, .110, .085), C(.350, .340, .160), C(.230, .080, .040)
strips = []
rng = np.random.default_rng(4)


def strip(src, stops, dry=0.0, keep=0.8, seed=0):
    d = src / np.maximum(T.lum(src)[..., None], 1e-3)
    l = T.lum(src)
    l = l / ndi.gaussian_filter(l, (220, 30))
    d = d / ndi.gaussian_filter(d, (220, 30, 0))
    c = ramp(stops) * np.clip(l, 0.35, 1.9)[..., None] ** keep * np.clip(d, 0.6, 1.6) ** 0.5
    c = c * (1 + 0.10 * T.noise((H, W), (90, 10), seed, 3)[..., None] * C(1.2, .8, 1))
    vein = 0.5 + 0.5 * np.cos(x * np.pi * 5.5)
    c = c * (0.90 + 0.16 * vein[..., None])
    c = c * (1 + 0.18 * np.exp(-(x / 0.10) ** 2))[..., None]        # pale midrib
    if dry:                                                         # brown nibbled and withered patches
        k = T.smooth_(T.noise((H, W), (260, 40), seed + 7, 4), 1.1, 2.0)[..., None] * dry
        c = c * (1 - k) + DB * 1.2 * k
    return c


g = scans
# 0-11 living green, no two alike
for i, (m, base, tip) in enumerate([(G1, PA, G2), (G2, PU, G3), (G3, PA, OL), (G4, PU, G1), (G2, PA, OL), (G1, PU, G2), (G3, PA, YE), (G4, PA, G2), (G2, PU, ST), (G1, PA, DB), (G3, PU, OL), (G2, PA, G3)]):
    te = 0.93 if i % 3 else 0.86
    strips.append(strip(g[i % 8], [(0, base * .55), (.05, base * .7), (.16, (m + base) / 2.2), (.32, m), (te - .12, m * 1.08), (te, tip), (1, tip * .9 if i % 4 else ST * .8)], .5 if i % 3 == 0 else .15, seed=i))
# 12-17 turning: olive to yellow, straw at the tip
for i in range(6):
    m = [OL, OL * .8, YE * .8, (OL + G2) / 2, YE, OL * 1.1][i]
    strips.append(strip([wide[0], g[2], g[4], g[6], wide[1], g[0]][i], [(0, DB), (.15, (m + G2) / 2), (.45, m), (.62 + .05 * i, YE), (.85, ST), (1, DB)], .6, seed=20 + i))
# 18-25 dead: straw, bleached, brown
for i in range(8):
    m = [ST, ST2, ST * .8, DB * 1.4, ST2 * .92, ST, DB, (ST + DB) / 2][i]
    strips.append(strip([wide[2], g[1], wide[2], g[4], g[7], wide[0], g[2], wide[2]][i], [(0, DK), (.12, DB), (.3, m), (.8, m * 1.05), (1, m * .7)], .5, keep=.6, seed=40 + i))
# 26, 27 red-purple sheaths; 28, 29 sedge/rush dark and glossy; 30 green culm; 31 straw culm
strips.append(strip(g[4], [(0, PU), (.3, RD), (.7, (RD + OL) / 2), (1, ST)], .3, seed=60))
strips.append(strip(g[1], [(0, RD), (.4, PU * 1.2), (.7, OL), (1, YE)], .3, seed=61))
SG = C(.068, .112, .022)
strips.append(strip(wide[1], [(0, DB * .7), (.10, PA * .6), (.25, SG), (.86, SG * 1.15), (.94, YE), (1, RD * .8)], .1, keep=.5, seed=62))
strips.append(strip(g[3], [(0, RD * .6), (.10, SG * .8), (.30, SG * .85), (.90, SG * 1.1), (.97, DB), (1, DK)], .0, keep=.4, seed=63))
strips.append(strip(g[5], [(0, PA * .8), (.3, G3), (.8, OL), (1, PU)], .0, keep=.4, seed=64))
strips.append(strip(g[5], [(0, DB), (.3, ST * .85), (.8, ST), (1, ST * .7)], .1, keep=.4, seed=65))
col = np.concatenate(strips, 1)
dead = np.zeros(N); dead[12:18] = .45; dead[18:26] = 1; dead[26:28] = .5; dead[31] = .9
dd = np.repeat(dead, W)[None]
XX = np.tile(np.linspace(-1, 1, W), N)[None]
h = 0.9 * np.cos(XX * np.pi * 5.5) - 2.2 * np.exp(-(XX / .12) ** 2) + 0.5 * T.noise((H, W * N), (60, 5), 9, 3)
h = np.broadcast_to(h, (H, W * N)).astype(np.float32)
rough = 0.50 + 0.28 * dd + 0.05 * T.noise((H, W * N), (120, 12), 3, 3)
rough[:, 28 * W:30 * W] -= .12
# light that comes through a blade: the leaf's own colour, more yellow; dead ones pass a warm light
tr = np.clip(col, 0, 1) ** 0.80 * np.where(dd[..., None] > .7, C(.95, .85, .6), C(1.25, 1.30, .45))
T.save("pl_grass", np.clip(col, .008, .8), T.normal(ndi.gaussian_filter(h, .6), 1.3), np.clip(rough, .3, .95), trans=np.clip(tr, 0, .8))

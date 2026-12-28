"""pl_leaf: every broad leaf and flat flower of the kit in one 4K atlas, cut from CC0 scans (see leafcut.py); templates go to _cache/plants_leaves.npz.
Birch, rowan, willow, marigold, buttercup, clover, angelica, bracken pinnae (green, turning, dead), daisy, buttercup/marigold flower."""
import os
import numpy as np
from scipy import ndimage as ndi
import texlib as T
from leafcut import Atlas, blobs, cut, green
from plib import CACHE

A = Atlas(4096)
out = {}


def src(a, b=None):
    if b:
        d = f"{T.DL}/ground/{b}/textures/{b}_"
        return T.load(d + "diff_2k.jpg"), T.load(d + "alpha_2k.png", data=True)
    return T.acg(a, "Color"), T.acg(a, "Opacity", data=True)


def group(name, S, idx, px, lab=None, **k):
    c, o = S
    lb, bl = blobs(o)
    for n, i in enumerate(idx):
        kk = {q: (v[n] if isinstance(v, list) else v) for q, v in k.items()}
        out[f"{name}{n}"] = cut(A, c, o, lb, bl[i][0], bl[i][1], px, **kk)


def box(name, S, boxes, px, col_ok=None, **k):
    """Leaves whose scan has no clean outline: a box (fractions) and a colour test."""
    c, o = S
    h, w = o.shape
    for n, b in enumerate(boxes):
        m = np.zeros((h, w), bool)
        s = np.s_[int(b[1] * h):int(b[3] * h), int(b[0] * w):int(b[2] * w)]
        m[s] = (o[s] > .5) & (col_ok(c[s]) if col_ok else True)
        m = ndi.binary_opening(m, iterations=2)
        lb, q = ndi.label(m)
        m = lb == 1 + np.argmax(ndi.sum(m, lb, range(1, q + 1)))
        ys, xs = np.where(m)
        sl = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
        kk = {q_: (v[n] if isinstance(v, list) else v) for q_, v in k.items()}
        out[f"{name}{n}"] = cut(A, c, o, None, None, sl, px, mask=m, **kk)


H, W13, B, G5, V22 = src("LeafSet014"), src("LeafSet013"), src("LeafSet024"), src("LeafSet025"), src("LeafSet022")
CE, S4, FE, DN = src("ph", "celandine_01"), src("ph", "shrub_04"), src("ph", "fern_02"), src("ph", "dandelion_01")
# bracken pinnae: a fern frond is the very shape of one bracken pinna. Green, turning, dead.
fr = [2, 0, 3, 1]
group("brackG", FE, fr, 1000, edge=13, inside=60, lo=30, trim=.05, grade=green((.100, .150, .026), .75, .8), rough=.55, relief=None, flat=.4)
group("brackY", FE, fr[:3], 800, edge=13, inside=60, lo=30, trim=.05, grade=green((.330, .200, .045), .9, .9), rough=.7, trans=(1.2, 1.0, .5), flat=.4)
group("brackD", FE, fr[:3], 800, edge=13, inside=60, lo=30, trim=.05, grade=green((.230, .098, .036), .95, .8), rough=.8, trans=(1.1, .8, .5), flat=.4)
# birch
group("birch", H, [1, 3, 5, 2], 420, edge=17, inside=90, trim=.10, lo=58, grade=green((.075, .130, .024), .85), rough=.42, flat=.5)
group("birchy", H, [3, 5], 420, edge=17, inside=90, trim=.10, lo=58, grade=green((.420, .260, .035), .9), rough=.55, flat=.5)
# angelica leaflets: big, serrate, paler underneath
group("angel", H, [0, 4, 3], 560, edge=16, inside=110, lo=40, trim=.11, grade=green((.095, .165, .030), .8), rough=.45, flat=.5)
# rowan leaflets
group("rowan", W13, [0, 1, 2, 3], 480, edge=14, inside=60, lo=92, trim=.03, grade=green((.062, .115, .030), .85, .5), rough=.45, flat=.4)
# round leaves: dwarf willow, clover, blaeberry
group("round", B, [0, 1, 4, 5], 330, edge=26, inside=90, lo=66, trim=.06, grade=green((.095, .165, .028), .85), rough=.38, flat=.5)
# grey willow leaves
group("willow", S4, [7, 8, 9, 2], 380, edge=22, inside=80, lo=66, trim=.06, angle=[0, 0, 0, -22], grade=green((.135, .180, .085), .6), rough=.6)
# lobed: buttercup, tormentil, cranesbill; base = the stalk in the middle of the leaf
group("lobed", G5, [0, 2, 4, 6], 460, edge=15, inside=70, base=.5, grade=green((.070, .130, .022), .8), rough=.45)
# kidney leaves with shine: marsh marigold (large), scurvygrass (small)
isg = lambda c: (c[..., 1] > c[..., 0] * 1.02) & (T.lum(c) < .20)  # noqa: E731
box("kidney", CE, [(.02, .0, .22, .235), (.42, .03, .61, .25), (.74, .12, .96, .36), (.55, .28, .72, .45)], 430, isg, edge=20, inside=90, grade=green((.060, .125, .020), .75), rough=.32)
# flowers
box("yellow", CE, [(.27, .73, .42, .88), (.06, .82, .19, .96), (.45, .80, .57, .93)], 300, None, edge=12, inside=60, base=.5, rough=.35, trans=(1.1, 1.05, .6))
group("daisy", src("FlowerSet001"), [1, 3, 5], 420, edge=13, inside=60, base=.5, rough=.55, trans=(1, 1, .95))
box("dandl", DN, [(.02, .2, .17, .94)], 700, None, edge=22, inside=70, rough=.5, grade=green((.085, .135, .024), .6))
# seed heads of grasses, cut to shape
group("panicle", src("Foliage002"), [0, 1, 2, 3], 1000, edge=20, inside=80, grade=green((.36, .25, .13), .6), rough=.75, trans=(1, .85, .6), flat=.2)
print({k: (len(v["tri"]), len(v.get("triL", ()))) for k, v in out.items()})
A.finish("pl_leaf", 1.1, q=92)
np.savez_compressed(os.path.join(CACHE, "plants_leaves.npz"), **{f"{k}/{q}": a for k, v in out.items() for q, a in v.items()})

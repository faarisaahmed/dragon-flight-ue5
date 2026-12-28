"""The close-range tiling sets, made once from CC0 scans -> Data/Photoreal/Cliffs/detail/
T_BasaltDetail_{D,N,ORM}: 2.7 m per repeat (rock_face_03's fractures + tiger_rock's grain, recoloured to weathered basalt, colour
is centred on mid grey 0.5 linear-ish so an importer can multiply it: base * D * 2). T_CliffTurf, T_CliffPeat: 1.4 m."""
import io
import os

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import lib
import turf

OUT = os.path.join(lib.ROOT, "Data/Photoreal/Cliffs/detail")


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - .055)


def save(a, name, q=92):
    Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype("u1")).save(os.path.join(OUT, name), quality=q, subsampling=0)


def main(n=4096):
    os.makedirs(OUT, exist_ok=True)
    a, b = (lib._img(lib._find(i, "nor_gl"), n) * 2 - 1 for i in ("rock_face_03", "tiger_rock"))
    sa, sb = a[..., :2] / np.clip(a[..., 2:], .2, 1), b[..., :2] / np.clip(b[..., 2:], .2, 1)
    # a third, tighter octave of the fractures so that a boulder's face has joints of its own
    s = sa * 1.15 + sb * .75
    nn = np.dstack([s, np.ones((n, n), "f4")])
    nn /= np.linalg.norm(nn, axis=2, keepdims=True)
    save(nn * .5 + .5, "T_BasaltDetail_N.jpg", 91)
    r = 1
    for i, p in (("rock_face_03", .75), ("tiger_rock", .55)):
        c = lib.lin(lib._img(lib._find(i, "diff"), n)) @ np.array([.2126, .7152, .0722], "f4")
        k = ndi.zoom(ndi.gaussian_filter(lib.lin(lib._img(lib._find(i, "diff"), 512)) @ np.array([.2126, .7152, .0722], "f4"), 57, mode="wrap"), n // 512, order=1)
        r = r * np.clip(c / k, .15, 3.5) ** p
    save(srgb(np.repeat((r * .214)[..., None], 3, 2)), "T_BasaltDetail_D.jpg")
    h, _ = lib.height("rock_face_03", 1024)
    cav = np.clip(1 + (h - ndi.gaussian_filter(h, 12, mode="wrap")) * 60, .25, 1)
    cav = ndi.zoom(cav, n // 1024, order=1)
    ro = np.clip(.86 - .10 * (np.clip(r, .4, 1.8) - 1), .6, .97)
    save(np.dstack([cav, ro, ro * 0]).astype("f4"), "T_BasaltDetail_ORM.jpg", 88)
    # the sod and the peat under it: the kit's shared scans (ambientCG CC0), the sod lifted so that a vertex colour can tint it up and down
    M = os.path.join(lib.ROOT, "Data/Photoreal/Materials")
    for a, b, k in (("LivingTurf", "Turf", 2.5), ("Peat", "Peat", 2.0)):
        c = lib.lin(lib._img(os.path.join(M, a, f"T_{a}_BaseColor_2K.jpg"), 2048))
        save(srgb(c * k), f"T_Cliff{b}_D.jpg", 91)
        for q, o in (("Normal", "N"), ("ORM", "ORM")):
            save(lib._img(os.path.join(M, a, f"T_{a}_{q}_2K.jpg"), 2048 if a == "LivingTurf" and o == "N" else 1024), f"T_Cliff{b}_{o}.jpg", 90)
    turf.blade_strip(os.path.join(OUT, "T_GrassBlade_D.png").replace(".png", ".jpg"))
    print("detail sets done", os.listdir(OUT))


if __name__ == "__main__":
    main()

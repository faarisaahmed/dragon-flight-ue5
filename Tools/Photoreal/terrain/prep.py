"""(No longer needed for pictures: view.py reads the shipped maps itself since round three.) Cut the pieces a Blender view needs out of a heightmap.  prep.py out_dir heightmap.r16|old x z [radius_m] [--tile name]
near: the game's own grid (5.54 m) for radius_m round (x, z); far: the whole world at 44 m; both with layer weights as PNGs."""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import common as C
import splat
import land as LD


def fields(H, cell, x0, z0, up, masks, tex):
    """heights -> layer weight images at `tex` pixels over the same square"""
    n = H.shape[0]
    g = (np.arange(tex) + 0.5) / tex * (n - 1)
    yy, xx = np.meshgrid(g, g, indexing="ij")
    h = ndimage.map_coordinates(H, [yy, xx], order=3 if up else 1, mode="nearest").astype(np.float32)
    span = (n - 1) * cell
    X, Z = x0 + xx * cell, z0 + yy * cell
    sea = H <= 0
    _, _, acc, _ = LD.drainage(np.where(sea, 0, H), sea)
    ha = ndimage.map_coordinates(ndimage.maximum_filter(acc, 2), [yy, xx], order=1) * cell ** 2 / 1e4
    sd = (ndimage.distance_transform_edt(~sea) - ndimage.distance_transform_edt(sea)) * cell
    sd = ndimage.map_coordinates(sd.astype(np.float32), [yy, xx], order=1)
    u, v = (X / C.S + 0.5) * 4096 - 0.5, (Z / C.S + 0.5) * 4096 - 0.5
    M = lambda a: ndimage.map_coordinates(a, [v, u], order=1, mode="nearest").astype(np.float32) / 255.0  # noqa: E731
    m1, m3 = masks
    f = M(m1[..., 0])
    w, wet, green = splat.cover(h, span / tex, X.astype(np.float32), Z.astype(np.float32), ha, sd, None, np.maximum(f, 0.8 * M(m3[..., 0])) * (1 - M(m3[..., 1])) * (1 - 0.95 * M(m3[..., 2])), M(m3[..., 1]), M(m3[..., 2]), M(m1[..., 2]))
    return w, wet, green, sd, h


def main():
    out, hm, x, z = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
    r = float(sys.argv[5]) if len(sys.argv) > 5 and not sys.argv[5].startswith("--") else 3000.0
    os.makedirs(out, exist_ok=True)
    H = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16"))
    mdir = C.OLD
    if hm != "old":
        if hm == "new":
            hm = os.path.join(C.OUT, "Heightmap_8129.r16"); mdir = C.OUT if os.path.exists(os.path.join(C.OUT, "Masks_4096.png")) else C.OLD
        if os.path.dirname(os.path.abspath(hm)) in (os.path.abspath(C.OUT), os.path.abspath(C.CACHE)):            # a map of this pass goes with the masks of this pass
            mdir = C.OUT
        if hm.endswith(".r16"):
            H = C.read_r16(hm)
        else:                                               # tiles from the cache, dropped into today's map
            from isles import tiles
            T, big = tiles(H)
            for t in T:
                nm = t["names"][0] if t["names"] else f"skerry_{t['k']}"
                f = os.path.join(C.CACHE, f"tile_{nm}.npz")
                if os.path.exists(f):
                    a, b, c, d = t["box"]
                    H[a:b, c:d] = np.where(big[a:b, c:d] == t["k"], np.load(f)["h"], H[a:b, c:d])
    masks = [np.asarray(Image.open(os.path.join(mdir, m)).convert("RGBA")) for m in ("Masks_4096.png", "Masks3_4096.png")]
    k = int(r / C.CELL)
    j, i = C.ij(x, z)
    j0, i0 = int(np.clip(round(j) - k, 0, C.N - 2 * k - 1)), int(np.clip(round(i) - k, 0, C.N - 2 * k - 1))
    near = H[j0:j0 + 2 * k + 1, i0:i0 + 2 * k + 1]
    x0, z0 = i0 * C.CELL - C.S / 2, j0 * C.CELL - C.S / 2
    meta = {}
    for name, h, cell, xa, za, tex, up in (("near", near, C.CELL, x0, z0, int(os.environ.get("TEX", 4096)), True), ("far", H[::8, ::8], C.CELL * 8, -C.S / 2, -C.S / 2, 2048, False)):
        w, wet, green, sd, _ = fields(h, cell, xa, za, up, masks, tex)
        np.save(os.path.join(out, name + ".npy"), h.astype(np.float32))
        L = splat.LAYERS
        w["wet"], w["green"], w["foam"] = wet, green, np.clip(1 - np.abs(sd + 8) / 60, 0, 1)
        names = L + ["wet", "green", "foam"]
        for q in range(0, len(names), 3):
            im = np.stack([w[c] if c in w else np.zeros((tex, tex)) for c in (names[q:q + 3] + [None] * 3)[:3]], 2)
            Image.fromarray((np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, f"{name}_w{q // 3}.png"))
        meta[name] = dict(x0=xa, z0=za, cell=cell, n=h.shape[0])
    meta["names"] = names
    json.dump(meta, open(os.path.join(out, "meta.json"), "w"))
    np.save(os.path.join(out, "H4.npy"), H[::4, ::4])


main()

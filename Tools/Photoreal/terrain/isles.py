"""The islands as tiles of the 8129 grid: connected land of today's map, grouped with the skerries near it."""
import numpy as np
from scipy import ndimage

import common as C

COLD = {"isle_hrimey", "isle_fuglabjarg", "isle_isasandr", "isle_kopey", "isle_rostungsey", "isle_myrey", "isle_jadarey"}
SOURCES = {  # which country lends its relief
    "isle_glodfell": ["snaef", "austf"], "isle_brennisteinsey": ["snaef", "austf", "dyra"], "isle_hvitserkr": ["lofoten"],
    "isle_hrimey": ["lofoten", "horn", "dyra"], "isle_fuglabjarg": ["horn", "faroe"], "isle_hjallnes": ["faroe", "lofoten"],
    "isle_vardey": ["faroe"], "isle_ketill": ["faroe", "austf"],
}


def tiles(H, margin=500.0):
    """-> [{name, box (j0, j1, i0, i1), label mask inside the box}]; every land cell belongs to exactly one tile"""
    land = H > 0
    near = ndimage.binary_dilation(land[::4, ::4], iterations=5)
    lab, n = ndimage.label(near)
    big = np.repeat(np.repeat(lab, 4, 0), 4, 1)[:C.N, :C.N]
    isl = C.world()["islands"]
    owner = {}
    for o in isl:
        j, i = C.ij(o["x"], o["z"])
        k = big[int(j), int(i)]
        owner.setdefault(k, []).append(o["name"])
    out = []
    m = int(margin / C.CELL)
    for k, sl in enumerate(ndimage.find_objects(lab), start=1):
        mask = lab[sl] == k
        area = (land[::4, ::4][sl] & mask).sum() * (4 * C.CELL) ** 2 / 1e6
        if area <= 0:
            continue
        j0, j1 = max(0, sl[0].start * 4 - m), min(C.N, sl[0].stop * 4 + m)
        i0, i1 = max(0, sl[1].start * 4 - m), min(C.N, sl[1].stop * 4 + m)
        out.append(dict(k=k, names=owner.get(k, []), box=(j0, j1, i0, i1), area=round(float(area), 2)))
    out.sort(key=lambda t: -t["area"])
    return out, big


if __name__ == "__main__":
    import os
    T, big = tiles(C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16")))
    for t in T:
        print(t)

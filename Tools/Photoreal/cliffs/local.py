"""What is different in one named place only, and nowhere else. The general code (crust.py, beds.py, placements.py) stays as it is: a tile or a row that is not named here comes out as before.

 TILES    options of crust.build for single tiles of the rock skin (the same names as in CRUST_TRY, and `tall`: see beds.Beds)
 ADD      pieces of the kit set by hand in front of a fault, with the picture they are for
 crest()  loose boulders over 2 m on a crest against the sky: one alone up there reads as a small building

    python3 cliffs/local.py            the rows into World/cliff_placements.json; after placements.py and crust.py rows. Running it again changes nothing"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "terrain")]

# the camp's outcrop (pictures 6a, 6b): broken off at the land's own height everywhere it was a heap of blocks of one size. Here blocks stand up out of it by up to .7 of their bed, half of the joints never opened (columns of 1 to 7 m), all lean one way, and three times as many fallen blocks lie at the foot
_CAMP = dict(size=1.5, step=2.8, loss=.16, fallen=3., tall=dict(up=.7, big=.5, lean=(.24, -.10)))
TILES = {"crust_147_163": _CAMP, "crust_147_164": _CAMP,
         "crust_146_163": dict(off=[(3859., 6954., 9.)])}                        # a ragged clump on the outline of the hill (6a at 1390,495). The single tooth at 1447,545 (3891, 6941.5) stays: without it the fallen blocks came to lie on the crest
ADD = [
    # picture 2, right edge: the square end of cliff_wall_b and of the lower wall before it, with a lid of turf over a black gap. Broken noses of rock close both, with a fan of fallen blocks on the grass
    dict(piece="buttress_a", x=248., z=-1479., base=37., yaw=20., scale=.52, set="nose"), dict(piece="buttress_b", x=246., z=-1497., base=46., yaw=50., scale=.3, set="nose"), dict(piece="buttress_a", x=224., z=-1478., base=33., yaw=-20., scale=.3, set="nose"),
    dict(piece="talus_fan_b", x=243., z=-1486., base=50., yaw=90., scale=.32, set="talus"),
    # picture 3, top right: a wall in even courses, and left of it a sharp green peak of the land. One broad broken buttress before the wall, a smaller one beside it, a nose before the peak
    dict(piece="buttress_a", x=13096., z=17558., base=34., yaw=15., scale=.5, set="nose"), dict(piece="buttress_b", x=13073., z=17553., base=34., yaw=-25., scale=.42, set="nose"), dict(piece="buttress_c", x=13050., z=17536., base=42., yaw=0., scale=.28, set="nose"), dict(piece="buttress_a", x=13016., z=17508., base=53., yaw=10., scale=.3, set="nose"),
    # picture 4, front right: a straight black slot between cliff_wall_i and cliff_wall_j, and the square corner of cliff_wall_j. A gully of rock closes the slot, a broken buttress from the sea up stands before the corner, fallen blocks are caught in what is left
    dict(piece="cliff_gully_a", x=-6171.5, z=-16252., base=0., yaw=5., scale=.97, set="nose"), dict(piece="buttress_a", x=-6164., z=-16272., base=-1.5, yaw=-10., scale=1.16, set="nose"),
    dict(piece="boulder_angular_d", x=-6173., z=-16268., base=61., yaw=40., scale=.8, set="talus"), dict(piece="boulder_split_b", x=-6170., z=-16266., base=60., yaw=120., scale=.8, set="talus"), dict(piece="boulder_split_c", x=-6176.5, z=-16266., base=59.5, yaw=200., scale=.7, set="talus"), dict(piece="boulder_angular_c", x=-6168.5, z=-16270., base=62.5, yaw=10., scale=.8, set="talus"),
    # picture 2, right edge (1905,605): behind the turf of cliff_wall_b the land drops into a dark slot. Blocks of uneven size fill it up to the turf
    dict(piece="boulder_angular_c", x=285.6, z=-1498.3, base=67.5, yaw=70., scale=0.78, set="talus"), dict(piece="boulder_angular_d", x=288.0, z=-1498.9, base=67.0, yaw=25., scale=0.78, set="talus"), dict(piece="boulder_split_c", x=290.6, z=-1499.0, base=66.8, yaw=110., scale=0.90, set="talus"), dict(piece="boulder_angular_c", x=293.4, z=-1498.9, base=66.5, yaw=200., scale=1.19, set="talus"),
    dict(piece="boulder_split_b", x=296.2, z=-1499.1, base=66.5, yaw=320., scale=0.78, set="talus"), dict(piece="boulder_angular_b", x=291.9, z=-1497.6, base=67.4, yaw=15., scale=1.31, set="talus"), dict(piece="boulder_split_a", x=298.6, z=-1499.0, base=66.7, yaw=75., scale=1.00, set="talus"), dict(piece="boulder_angular_b", x=287.0, z=-1497.4, base=68.0, yaw=140., scale=1.00, set="talus")]

SIZE = dict(boulder_angular_a=(1.02, .62), boulder_angular_b=(1.70, .78), boulder_angular_c=(3.06, 2.34), boulder_angular_d=(5.57, 3.34), boulder_sea_a=(1.11, .64), boulder_sea_b=(2.29, 1.25), boulder_sea_c=(3.91, 2.39), boulder_split_a=(2.48, 1.58), boulder_split_b=(4.34, 2.61), boulder_split_c=(4.44, 2.79))          # longest side, height


def crest(A, H, C):
    """numbers of the rows to take out. A boulder counts when the land 20 m round it lies lower by 2 m in the mean and on half of the circle at least, and when from two of sixteen sides somebody below sees it with only sky behind (looked at from 40, 80 and 150 m, the land behind followed for 400 m).
    Blocks of the shore and of a wall's foot stay: they lie among others"""
    from scipy import ndimage as ndi
    k = np.array([i for i, p in enumerate(A) if p["set"] in ("fallen", "apron") and p["piece"] in SIZE and SIZE[p["piece"]][0] * p["scale"] >= 2.]); x, z, top = (np.array(v, float) for v in zip(*[(A[i]["x"], A[i]["z"], .4 * SIZE[A[i]["piece"]][1] * A[i]["scale"]) for i in k]))
    h = lambda x, z: ndi.map_coordinates(H, [(z + C.S / 2) / C.CELL, (x + C.S / 2) / C.CELL], order=1, mode="nearest"); h0 = h(x, z); t = np.linspace(0, 2 * np.pi, 24, endpoint=False)  # noqa: E731
    d = h0 - np.array([h(x + 20 * np.cos(a), z + 20 * np.sin(a)) for a in t]); on = (d.mean(0) >= 2.) & ((d > 1).mean(0) >= .5); n = np.zeros(len(k))
    for a in np.linspace(0, 2 * np.pi, 16, endpoint=False):
        c, s = np.cos(a), np.sin(a); falls = (h0 - h(x + 20 * c, z + 20 * s) > 3) & (h0 - h(x + 30 * c, z + 30 * s) > 5); ok = np.zeros(len(k), bool)
        for e in (40, 80, 150):
            up = h0 + top - h(x + e * c, z + e * s) - 1.7; o = falls & (up / e > .12)
            for r in (20, 30):
                o &= h(x + r * c, z + r * s) < h0 + top - up * r / e + .3
            for r in (6, 12, 20, 30, 45, 70, 110, 170, 260, 400):
                o &= h(x - r * c, z - r * s) < h0 + top + up * r / e
            ok |= o
        n += ok
    import buried
    from scipy.spatial import cKDTree
    free = cKDTree(np.array([q[:2] for q in buried.spots()], float)).query(np.stack([x, z], 1))[0] > 4.                    # a place where something sits keeps its stone
    return set(k[on & (n >= 2) & free].tolist())


def check(H, C):
    """metres from what shows of the pieces in ADD to houses, paths and places where something stands. A path runs under the crag of picture 3"""
    import buried
    import near
    from scipy import ndimage as ndi
    from scipy.spatial import cKDTree
    Z = np.array([q[:2] for q in buried.spots()], float)
    for p in ADD:
        P = np.concatenate(list(near.points(os.path.join(near.PR, "Cliffs", p["piece"] + ".glb"))))[::10] * p["scale"]; y = np.radians(p["yaw"]); x, z = p["x"] + P[:, 0] * np.cos(y) - P[:, 2] * np.sin(y), p["z"] + P[:, 0] * np.sin(y) + P[:, 2] * np.cos(y)
        m = p["base"] + P[:, 1] > ndi.map_coordinates(H, [(z + C.S / 2) / C.CELL, (x + C.S / 2) / C.CELL], order=1) + .3; x, z = x[m], z[m]; d = [round(float(v), 1) for v in (min([near.gap(h, x, z).min() for h in near.houses() if np.hypot(h[0] - p["x"], h[1] - p["z"]) < 200] + [99.]), near.paths(x, z, 99.).min(), min(cKDTree(Z).query(np.stack([x, z], 1))[0].min(), 99.))]; print("  ", p["piece"], "house", d[0], "path", d[1], "place", d[2], "" if d[0] > 5 and d[1] > 2.5 and d[2] > 3 else "TOO NEAR")


def main():
    import common as C
    f = os.path.join(C.OUT, "cliff_placements.json"); J = json.load(open(f)); A = J["placements"]; gone = crest(A, C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")), C); sets = {}
    for i in gone:
        sets[A[i]["set"]] = sets.get(A[i]["set"], 0) + 1
    A = [p for i, p in enumerate(A) if i not in gone]; same = lambda p, q: p["piece"] == q["piece"] and abs(p["x"] - q["x"]) < .5 and abs(p["z"] - q["z"]) < .5; new = [q for q in ADD if not any(same(p, q) for p in A)]; A += [dict(dict(yaw=0., scale=1., sink=0.), **q) for q in new]  # noqa: E731
    J["placements"] = A; J["counts"] = {}
    for p in A:
        J["counts"][p["piece"]] = J["counts"].get(p["piece"], 0) + 1
    json.dump(J, open(f + ".tmp", "w"), separators=(",", ":")); os.replace(f + ".tmp", f); print(len(gone), "boulders on a crest taken out", sets, "|", len(new), "of", len(ADD), "pieces added |", len(A), "rows"); check(C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")), C)


if __name__ == "__main__":
    main()

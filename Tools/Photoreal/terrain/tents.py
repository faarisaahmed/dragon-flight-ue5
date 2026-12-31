"""Smooth convex land that is too steep for soil and has no rock on it: the witch's hats and tents between the walls, also where they lean on one (reform.summits only sees those that stand free).
find(H, placements) -> list of dict(x, z, h top, n cells, w metres across, tall metres, dir way it falls). A cell counts if the land under it, evened out over 8 m, is steeper than 40 degrees, its
contour bends outward with a radius under 60 m, and no piece covers it.   python3 tents.py   prints the count and the largest for the world and the two showpieces"""
import json
import os

import numpy as np
from scipy import ndimage

import buried
import common as C
import placements as P

CELL, S, G = C.CELL, C.S, ndimage.gaussian_filter


def cover(H, A, grow=1, tops=False):
    """cells of the map that a piece covers, seen from above (tops: how high it stands there, -99: nothing)"""
    m = np.full(H.shape, -99., np.float32)
    for p in A:
        if p["piece"].startswith(("boulder", "talus")):
            continue
        hero = p["set"] in ("hero", "crust"); g = P.hero(p)["top"] if hero else buried.grid(p["piece"]); k = g.shape[0] // 2; r = int((k if hero else min(k, 62)) * p["scale"] * 1.1 / CELL) + 1
        j, i = C.ij(p["x"], p["z"]); a, b = int(j), int(i); s0, s1 = slice(max(0, a - r), min(C.N, a + r + 2)), slice(max(0, b - r), min(C.N, b + r + 2)); yy, xx = np.mgrid[s0, s1]
        dz, dx = (yy - j) * CELL, (xx - i) * CELL; y = np.radians(p["yaw"]); sc = p["scale"]; u, v = (dx * np.cos(y) + dz * np.sin(y)) / sc * (-1 if p.get("mirror") else 1), (-dx * np.sin(y) + dz * np.cos(y)) / sc
        jj, ii = np.round(v).astype(int) + k, np.round(u).astype(int) + k; ok = (jj >= 0) & (ii >= 0) & (jj < g.shape[0]) & (ii < g.shape[1]); t = np.where(ok, g[np.clip(jj, 0, g.shape[0] - 1), np.clip(ii, 0, g.shape[1] - 1)], -99.)
        q = m[s0, s1]; np.maximum(q, np.where(t > -50, t * sc + p["base"] - p["sink"], -99.), out=q)
    if tops:
        return m
    c = m > H - .5
    return ndimage.binary_closing(c, iterations=grow) if grow else c


def field(H, sg=1.5):
    h = G(np.maximum(H, -2), sg); gz, gx = np.gradient(h, CELL); s = np.hypot(gx, gz); n = np.maximum(s, 1e-3)
    bend = np.gradient(-gz / n, CELL, axis=0) + np.gradient(-gx / n, CELL, axis=1)                         # 1 / radius of the contour, > 0: outward
    return s, G(bend, 1.0), gx, gz


def find(H, A, keep=None, least=24, slope=.84, radius=60.):
    s, bend, gx, gz = field(H); cov = cover(H, A); bad = (s > slope) & (bend > 1 / radius) & ~cov & (H > 4)
    if keep is not None:
        bad &= keep <= 0
    # the cap of a cone is flat: it belongs to the flanks round it
    grown = ndimage.binary_closing(bad, iterations=2) & (H > 4); lb, n = ndimage.label(grown); ar = np.bincount(lb.ravel()); out = []
    ob = ndimage.find_objects(lb)
    for k in np.nonzero(ar >= least)[0]:
        if k == 0:
            continue
        sl = ob[k - 1]; me = lb[sl] == k; h = np.where(me, H[sl], -99); j, i = np.unravel_index(int(h.argmax()), h.shape); J, I = j + sl[0].start, i + sl[1].start; yy, xx = np.nonzero(me)
        tall = float(h.max() - H[sl][me].min())
        if tall < 14:
            continue
        cj, ci = yy.mean() + sl[0].start, xx.mean() + sl[1].start; out.append(dict(x=round(float(I * CELL - S / 2), 1), z=round(float(J * CELL - S / 2), 1), cx=round(float(ci * CELL - S / 2), 1), cz=round(float(cj * CELL - S / 2), 1), h=round(float(h.max()), 1), n=int(ar[k]), tall=round(tall, 1),
                                                                                    w=round(float(np.sqrt(ar[k]) * CELL), 1), dir=[round(float(-gx[sl][me].mean()), 3), round(float(-gz[sl][me].mean()), 3)], open=int((me & ~cov[sl]).sum())))
    return sorted(out, key=lambda q: -q["n"] * q["tall"]), bad


def main():
    H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")); A = json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"]; keep = np.load(os.path.join(C.CACHE, "keep.npy")); T, bad = find(H, A, keep)
    inn = lambda q, b: b[0] < q["x"] < b[1] and b[2] < q["z"] < b[3]  # noqa: E731
    areas = {"home bay": (-1500, 1900, -3900, -700), "Fuglabjarg": (-9500, -3600, -20500, -15600)}; r = dict(world=dict(n=len(T), ha=round(float(bad.sum() * CELL ** 2 / 1e4), 1)), **{k: dict(n=sum(inn(q, b) for q in T), largest=[(q["x"], q["z"], q["tall"], q["n"]) for q in T if inn(q, b)][:14]) for k, b in areas.items()})
    json.dump(dict(r, all=T), open(os.path.join(C.CACHE, "tents.json"), "w")); return r


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))

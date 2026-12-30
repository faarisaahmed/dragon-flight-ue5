"""Rays from above against pieces and land together: a slot more than 1 m wide and 2 m deep that is open at the top and shows bare ground at its bottom, beside or between pieces, is a fault.
bl.py --cmd python3 slots.py   -> prints; _cache/terrain/slots.json (places, square metres). Straight down on every metre; a slot that a ray at 45 degrees can see is one of these too."""
import json
import os

import numpy as np
from scipy import ndimage

import buried
import common as C
import placements as P

AREAS = {"home bay": (-1500, 1900, -3900, -700), "Fuglabjarg": (-7400, -3600, -19400, -15600)}


def top(H, A, box):
    x0, x1, z0, z1 = box; x, z = np.arange(x0, x1, 1.), np.arange(z0, z1, 1.); land = ndimage.map_coordinates(H, np.meshgrid((z + C.S / 2) / C.CELL, (x + C.S / 2) / C.CELL, indexing="ij"), order=1); mesh = np.full(land.shape, -99., np.float32)
    for p in A:
        r = 80 * p["scale"] * 1.42 if p["set"] != "hero" else 200
        if not (x0 - r < p["x"] < x1 + r and z0 - r < p["z"] < z1 + r):
            continue
        a, b, c, d = max(0, int(p["z"] - r - z0)), min(len(z), int(p["z"] + r - z0)), max(0, int(p["x"] - r - x0)), min(len(x), int(p["x"] + r - x0))
        if b <= a or d <= c:
            continue
        dz, dx = np.meshgrid(z[a:b] - p["z"], x[c:d] - p["x"], indexing="ij"); y = np.radians(p["yaw"]); sc = p["scale"]; u, m = (dx * np.cos(y) + dz * np.sin(y)) / sc * (-1 if p.get("mirror") else 1), (-dx * np.sin(y) + dz * np.cos(y)) / sc
        g = P.hero(p)["top"] if p["set"] == "hero" else buried.grid(p["piece"]); k = g.shape[0] // 2; t = ndimage.map_coordinates(g, [m + k, u + k], order=0, cval=-99.); q = mesh[a:b, c:d]; np.maximum(q, np.where(t > -50, t * sc + p["base"] - p["sink"], -99), out=q)
    return land, mesh


def main():
    H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")); A = [p for p in json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"] if not p["piece"].startswith("boulder")]; out = {}
    for name, box in AREAS.items():
        land, mesh = top(H, A, box); t = np.maximum(land, mesh); gap = ndimage.grey_closing(t, 9) - t; bad = (gap > 2) & (mesh < land) & (land > .5) & (ndimage.maximum_filter(mesh, 9) > land + 1.5)
        bad = ndimage.binary_opening(bad, np.ones((2, 2))); lb, n = ndimage.label(bad); ar = np.bincount(lb.ravel())[1:]; c = ndimage.center_of_mass(bad, lb, np.argsort(-ar)[:12] + 1) if n else []
        out[name] = dict(slots=int(n), m2=int(ar.sum()), deepest=round(float(gap[bad].max()), 1) if n else 0., pieces=int(sum(box[0] < p["x"] < box[1] and box[2] < p["z"] < box[3] for p in A)), largest=[[round(v[1] + box[0]), round(v[0] + box[2]), int(q)] for v, q in zip(c, np.sort(ar)[::-1])]); print(name, out[name], flush=True)
    json.dump(out, open(os.path.join(C.CACHE, "slots.json"), "w")); return out


if __name__ == "__main__":
    main()

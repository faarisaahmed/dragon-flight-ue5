#!/usr/bin/env python3
"""The lakes the game fills, for the landscape material's grass map (FIX_Pass2 §2).

Masks_4096 A marks the web game's lake boxes; the lakes the game actually fills are World.json "lakes2" (lakes.py),
and some of those (Ketill's pit lake at 86 m among them) are not in Masks A. The landscape grass grew in full on
those beds: unseen under the water, every blade still rasterized (30 ms of the kettle_night bench).

Writes Masks2_4096.png's ALPHA (unused until now: 255 everywhere) as "dry": 255 on land, 0 on a lake's bed (a wet
cell of lakes2, or Masks A's lake water). 255 is the old value, so a Masks2 without this pass (a fresh
bake.mjs writes RGB) means "no lakes": the material falls back to its old behaviour. R, G and B are not touched.
Idempotent. Run after lakes.py (and after naturalise.py, which keeps the alpha).

    python3 Tools/WorldBake/lake_mask.py
"""
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.join(ROOT, "Data", "World")


def main():
    world = json.load(open(os.path.join(W, "World.json")))
    S = float(world["terrainSize"])
    m2p = os.path.join(W, "Masks2_4096.png")
    m2 = np.asarray(Image.open(m2p).convert("RGBA")).copy()
    M = m2.shape[0]
    mk = np.asarray(Image.open(os.path.join(W, "Masks_4096.png")).convert("RGBA"))
    # web (x, z) of every pixel centre (the masks' convention: pixel p covers [p, p+1) * S / M - S / 2)
    c = (np.arange(M, dtype=np.float64) + 0.5) / M * S - S / 2
    wet = mk[:, :, 3] > 127
    n_lakes = 0
    for L in world.get("lakes2", []) or []:
        w, h, cell = int(L["w"]), int(L["h"]), float(L["cell"])
        i0, j0 = int(L["i0"]), int(L["j0"])
        flat = np.zeros(w * h, dtype=bool)
        pos, run_wet = 0, False
        for n in L["rle"]:
            if run_wet:
                flat[pos:pos + n] = True
            pos += n
            run_wet = not run_wet
        grown = flat.reshape(h, w)   # not grown: the grass comes down to the water line (the cells are 11 m)
        # the mask's pixels inside the lake's box
        x0, x1 = i0 * cell - S / 2 - cell, (i0 + w) * cell - S / 2 + cell
        z0, z1 = j0 * cell - S / 2 - cell, (j0 + h) * cell - S / 2 + cell
        ps = np.nonzero((c >= x0) & (c <= x1))[0]
        qs = np.nonzero((c >= z0) & (c <= z1))[0]
        if len(ps) == 0 or len(qs) == 0:
            continue
        X, Z = np.meshgrid(c[ps], c[qs])
        i = np.rint((X + S / 2) / cell).astype(np.int64) - i0
        j = np.rint((Z + S / 2) / cell).astype(np.int64) - j0
        inside = (i >= 0) & (i < w) & (j >= 0) & (j < h)
        hit = inside & grown[np.clip(j, 0, h - 1), np.clip(i, 0, w - 1)]
        wet[np.ix_(qs, ps)] |= hit
        n_lakes += 1
    before = int((m2[:, :, 3] < 128).sum())
    m2[:, :, 3] = np.where(wet, 0, 255).astype(np.uint8)
    Image.fromarray(m2).save(m2p)
    print(f"lake_mask: {n_lakes} lakes2 + Masks A -> {int(wet.sum())} wet px of {M * M} ({wet.sum() * (S / M) ** 2 / 1e6:.1f} km2); was {before}")


if __name__ == "__main__":
    main()

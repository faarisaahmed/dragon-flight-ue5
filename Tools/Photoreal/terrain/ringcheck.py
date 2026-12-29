"""Closed rings round protected spots: the slope all the way round at 10 to 25 m outside the footprint against that at 60 m.
A ring = 25 degrees steeper than its surroundings on at least seven of eight sides, all falling (pillar) or all rising (pit).
python3 ringcheck.py [old]   -> prints counts; also single-cell pits deeper than 4 m (3 x 3 median)"""
import collections
import os
import sys

import numpy as np
from scipy import ndimage

import common as C
import constraints

P = [p for p in constraints.pins() if p[4] not in ("road", "river")]
for tag, d in (("today", C.OLD), ("new", C.OUT)):
    H = C.read_r16(os.path.join(d, "Heightmap_8129.r16"))
    at = lambda x, z: ndimage.map_coordinates(H, [(np.asarray(z) + C.S / 2) / C.CELL, (np.asarray(x) + C.S / 2) / C.CELL], order=1, mode="nearest")  # noqa: E731,B023
    a = np.arange(8) * np.pi / 4
    out, seen = collections.Counter(), []
    for x, z, r, b, k in P:
        r = min(r, 60)
        q = [at(x + np.cos(a) * (r + e), z + np.sin(a) * (r + e)) for e in (0, 10, 25, 50, 70)]
        near = np.degrees(np.arctan((q[2] - q[0]) / 25))
        far = np.degrees(np.arctan((q[4] - q[3]) / 20))
        dry = q[2] > 0.5
        for sgn, nm in ((-1, "pillar"), (1, "pit")):
            hit = (sgn * near - np.abs(far) > 25) & (sgn * near > 25) & dry
            if hit.sum() >= 7 and not any(np.hypot(x - u, z - v) < 25 for u, v, _ in seen):
                out[nm] += 1; seen.append((x, z, k))
    pit = (ndimage.median_filter(H, 3) - H > 4) & (H > 0)
    print(tag, dict(out), "of", len(P), "spots; single-cell pits over 4 m:", int(pit.sum()), "needles:", int(((H - ndimage.median_filter(H, 3) > 4) & (H > 0)).sum()), seen[:12])

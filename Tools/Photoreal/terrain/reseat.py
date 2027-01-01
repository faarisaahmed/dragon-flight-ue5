"""The small stones of World/stone_placements.json back on the ground: their third number is the height of the 8129 map at x, z. Last step of chain.sh, after everything that changes the maps.
bl.py --cmd python3 reseat.py"""
import json
import os

import numpy as np

import common as C

f = os.path.join(C.OUT, "stone_placements.json"); J = json.load(open(f)); H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16"))
R = np.array([r[:3] for r in J["rows"]], float); u, v = (R[:, 0] + C.S / 2) / C.CELL, (R[:, 1] + C.S / 2) / C.CELL
i, j = np.clip(u.astype(int), 0, C.N - 2), np.clip(v.astype(int), 0, C.N - 2); u, v = u - i, v - j
g = (H[j, i] * (1 - u) + H[j, i + 1] * u) * (1 - v) + (H[j + 1, i] * (1 - u) + H[j + 1, i + 1] * u) * v; d = R[:, 2] - g
for r, y in zip(J["rows"], g):
    r[2] = round(float(y), 2)
json.dump(J, open(f, "w"), separators=(",", ":"))
print(len(R), "stones; off the ground by more than 0.1 m before:", int((np.abs(d) > .1).sum()), "| over 1 m:", int((d > 1).sum()), "| worst", round(float(np.abs(d).max()), 1), "m")

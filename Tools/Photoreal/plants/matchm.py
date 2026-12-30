"""Mean linear colour of the five fields of scene.py match_<kind> (1 m, 2 m, 4 m, 8 m, far), under each light and from three heights, as a ratio to the 1 m tiles.
python3 matchm.py <folder with match_*.png> [kind ...]; --gain writes far_gain.json so that the far sheet agrees with the tiles."""
import json
import os
import sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
VIEW = {"m": ((0, -.01, 60), 34), "g": ((0, -46, 46), 34), "l": ((0, -62, 17), 34)}
FIELD = [(-28, -20), (-16, -8), (-4, 4), (9, 15), (20, 29)]


def field(img, v, xs, ys=(-7, 7)):
    e, lens = np.array(VIEW[v][0], float), VIEW[v][1]
    f = -e / np.linalg.norm(e); r = np.cross(f, [0, 0, 1.]); r /= np.linalg.norm(r); u = np.cross(r, f)
    X, Y = np.meshgrid(np.linspace(*xs, 60), np.linspace(*ys, 90))
    d = np.stack([X, Y, 0 * X], -1) - e
    z = d @ f; h, w = img.shape[:2]; k = lens / 36 * w
    i, j = (w / 2 + k * (d @ r) / z).astype(int), (h / 2 - k * (d @ u) / z).astype(int)
    ok = (i >= 0) & (i < w) & (j >= 0) & (j < h)
    return img[j[ok], i[ok]].mean(0)


if __name__ == "__main__":
    D = sys.argv[1]; ks = [a for a in sys.argv[2:] if a[0] != "-"] or ["turf", "fescue", "moor", "heath", "bog", "sedge"]
    G = json.load(open(HERE + "/far_gain.json"))
    for k in ks:
        q = []
        for l in ("overcast", "sun"):
            for v in "mgl":
                a = np.asarray(Image.open(f"{D}/match_{k}_{l}_{v}.png").convert("RGB"), np.float32) / 255
                a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
                c = np.array([field(a, v, x) for x in FIELD])
                q.append(c / c[0])
                print(k, l, v, "1m", np.round(c[0], 3), *[n + " " + str(np.round(r, 2)) for n, r in zip(("2m", "4m", "8m", "far"), q[-1][1:])])
        if "--gain" in sys.argv:
            m = np.exp(np.mean(np.log([x[4] for x in q]), 0))
            G[k] = [round(float(a / b), 4) for a, b in zip(G[k], m)]
    if "--gain" in sys.argv:
        json.dump(G, open(HERE + "/far_gain.json", "w"))

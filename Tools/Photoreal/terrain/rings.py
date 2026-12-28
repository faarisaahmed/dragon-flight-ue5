"""How the land meets each protected footprint: steepest and mean slope in a 40 m ring outside it, today against new."""
import collections, os
import numpy as np
import common as C, constraints
o, n = [C.read_r16(os.path.join(d, "Heightmap_8129.r16")) for d in (C.OLD, C.OUT)]
R = collections.defaultdict(list)
for x, z, r, b, k in constraints.pins():
    if k == "road" or k == "river": continue
    j, i = C.ij(x, z); q = int((r + 45) / C.CELL) + 2; a, c = int(j) - q, int(i) - q
    v = []
    for H in (o, n):
        w = H[a:a + 2 * q, c:c + 2 * q]; s = np.hypot(*np.gradient(w, C.CELL))
        yy, xx = np.ogrid[a:a + w.shape[0], c:c + w.shape[1]]; d = np.hypot(yy - j, xx - i) * C.CELL
        m = (d > r) & (d < r + 40) & (w > 0)
        v += [s[m].mean(), np.percentile(s[m], 95)] if m.sum() > 5 else [np.nan, np.nan]
    R["site" if k.startswith("site") else k].append(v + [x, z])
for k, v in sorted(R.items()):
    v = np.array(v); m = np.nanmedian(v[:, :4], 0)
    ex = (v[:, 3] > 1.0) & (v[:, 1] < 0.6)
    w = v[np.argsort(-np.nan_to_num(v[:, 3] - v[:, 1]))[:3]]
    print(f"{k:15s} n{len(v):5d} mean slope {m[0]:.2f}>{m[2]:.2f}  p95 {m[1]:.2f}>{m[3]:.2f}  newly steep (>45deg) {int(ex.sum())}  worst", [(int(q[4]), int(q[5]), round(q[1], 2), round(q[3], 2)) for q in w])

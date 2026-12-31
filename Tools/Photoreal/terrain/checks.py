"""Numbers for the manifest: python3 checks.py -> prints, writes _cache/terrain/checks.json, and runs the game's validators on my copy."""
import json
import os
import subprocess
import sys

import numpy as np
from scipy import ndimage

import common as C
import constraints

old, new = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16")), C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16"))
P = constraints.pins()
R = {}
worst = {}
bad = []
for x, z, r, b, kind in P:
    j, i = C.ij(x, z)
    q = max(1, int(r / C.CELL))
    a, c = slice(max(0, int(j) - q), int(j) + q + 2), slice(max(0, int(i) - q), int(i) + q + 2)
    yy, xx = np.ogrid[a, c]
    m = np.hypot(yy - j, xx - i) * C.CELL <= r
    d = np.abs(new[a, c] - old[a, c])[m]
    v = float(d.max()) if d.size else 0.0
    k = "site" if kind.startswith("site") else kind
    w = worst.setdefault(k, [0, 0.0, 0])
    w[0] += 1; w[1] = max(w[1], v); w[2] += v > 0.5
R["pins"] = {k: dict(n=v[0], worst_m=round(v[1], 2), over_half_metre=v[2]) for k, v in sorted(worst.items())}
# the same on the ground each thing really stands on: a building's own box, the road's width, the spot itself on steep ground (evolve.foot)
import evolve  # noqa: E402
so = np.hypot(*np.gradient(old, C.CELL))
F = {}
for x, z, r, b, kind in P:
    if kind in evolve.SOFT:
        continue
    j, i = C.ij(x, z); a, c = int(round(j)), int(round(i))
    q = int(r / C.CELL) + 3
    yy, xx = np.mgrid[max(0, a - q):min(C.N, a + q + 1), max(0, c - q):min(C.N, c + q + 1)]
    bx = constraints.BOX.get((round(x, 2), round(z, 2))) if kind == "plot" else None
    if bx:
        dx, dz = xx * C.CELL - C.S / 2 - bx[0], yy * C.CELL - C.S / 2 - bx[1]
        m = (np.abs(dx * bx[2] + dz * bx[3]) <= bx[4]) & (np.abs(-dx * bx[3] + dz * bx[2]) <= bx[5])
    else:
        m = np.hypot(yy - j, xx - i) * C.CELL <= evolve.foot(kind, r, so[max(0, a - 1):a + 2, max(0, c - 1):c + 2].max() > 0.55)
    m &= old[yy, xx] > 0.05
    v = float(np.abs(new[yy, xx] - old[yy, xx])[m].max()) if m.any() else 0.0
    k = "site" if kind.startswith("site") else kind
    w = F.setdefault(k, [0, 0.0, 0]); w[0] += 1; w[1] = max(w[1], v); w[2] += v > 0.5
R["footprints"] = {k: dict(n=v[0], worst_m=round(v[1], 2), over_half_metre=v[2]) for k, v in sorted(F.items())}
la, lb = old > 0, new > 0
da, db = ndimage.distance_transform_edt(~la) * C.CELL, ndimage.distance_transform_edt(la) * C.CELL
ch = la != lb
edge = lb & ~ndimage.binary_erosion(lb)
sd = np.where(la, db, da)[edge]
R["coast"] = dict(changed_km2=round(float(ch.sum() * C.CELL ** 2 / 1e6), 3), shift_mean_m=round(float(sd.mean()), 1), shift_p99_m=round(float(np.percentile(sd, 99)), 1), shift_max_m=round(float(sd.max()), 1), share_over_30m=round(float((sd > 30).mean()), 5))
R["land_km2"] = [round(float(q.sum() * C.CELL ** 2 / 1e6), 2) for q in (la, lb)]
j, i = map(int, C.ij(4230, 6962))
yy, xx = np.ogrid[:C.N, :C.N]
m = np.hypot(yy - j, xx - i) * C.CELL < 140
R["lundr_within_140m_worst"] = round(float(np.abs(new - old)[m].max()), 3)
s = [np.hypot(*np.gradient(q, C.CELL)) for q in (old, new)]
R["slope_share_over_45deg"] = [round(float((a[l] > 1).mean()), 4) for a, l in zip(s, (la, lb))]
R["highest_m"] = [round(float(old.max()), 1), round(float(new.max()), 1)]
f = new - ndimage.gaussian_filter(new, 40 / C.CELL)
keep = np.load(os.path.join(C.CACHE, "keep.npy")) > 0
g = lb & (ndimage.gaussian_filter(s[1], 20) < 0.25) & ~keep
R["gentle_land_relief_std_m"] = round(float(f[g].std()), 2)
W = json.load(open(os.path.join(C.OUT, "World.json")))
pt = [np.array([p[:2] for p in r["pts"]]) for r in W["rivers"]]
R["falls"] = dict(n=len(W["falls"]), tallest=max(q["top"] - q["bottom"] for q in W["falls"]), over_80m=sum(q["top"] - q["bottom"] > 80 for q in W["falls"]))
end = np.array([p[-1] for p in pt]); allp = np.concatenate(pt); own = np.repeat(np.arange(len(pt)), [len(p) for p in pt])
from scipy.spatial import cKDTree  # noqa: E402
tr = cKDTree(allp)
R["streams"] = dict(n=len(pt), joining=sum(any(own[q] != k for q in tr.query_ball_point(e, 14)) for k, e in enumerate(end)))
import placements  # noqa: E402
P_ = json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"]
R["hill_pieces_hanging_over_half_metre"] = {n: int((placements.gaps(C.read_r16(os.path.join(C.OUT, f"Heightmap_{n}.r16")), P_) > .5).sum()) for n in ("8129", "4033")}
import buried  # noqa: E402
R["places_under_a_piece"] = len(buried.over([p for p in P_ if not p["piece"].startswith("boulder")], C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")), buried.spots()))
# the soft spots (reform.SOFT) stand on the finished surface now, so their old height is no longer a promise: they are counted under `pins` but not judged
import reform  # noqa: E402
import slots  # noqa: E402
R["soft_kinds"] = list(reform.SOFT)
_J, _I, _E, _M = reform.summits(new); _on = _M > 1.5; _hero = [(p["x"], p["z"]) for p in P_ if p["set"] == "hero"]; _st = np.array([(p["x"], p["z"]) for p in P_ if p["set"] in ("tor", "stack", "named_stack", "butte")]); _bad = []
for j, i, m in zip(_J[_on], _I[_on], _M[_on]):
    x, z = i * C.CELL - C.S / 2, j * C.CELL - C.S / 2
    if any(np.hypot(x - a, z - b) < 130 for a, b in _hero) or np.hypot(_st[:, 0] - x, _st[:, 1] - z).min() < 25 or new[j, i] > 260 and new[j, i] - m < 36:
        continue                                                              # a whole rock or a stack covers it, or it is the peak of a real mountain
    _bad.append([round(x), round(z), round(float(new[j, i] - m), 1)])
R["summits_15m_over_their_60m_ring_uncovered"] = dict(n=len(_bad), of=int(len(_J)), worst=sorted(_bad, key=lambda q: -q[2])[:25])
R["slots_seen_from_above"] = slots.main()
import tents  # noqa: E402
_t = tents.main(); R["bare_convex_land_over_40_degrees"] = {k: (dict(n=v["n"], largest=v["largest"][:8]) if "largest" in v else v) for k, v in _t.items()}      # cones and tents without rock, whatever stands beside them
print(json.dumps(R, indent=1))
V = {}
D = C.OUT
cmds = dict(places=[sys.executable, os.path.join(C.ROOT, "Tools/WorldBake/validate_places.py"), "--world", D + "/World.json", "--settlements", D + "/Settlements.json", "--places", D + "/Places.json", "--data", D],
            places_today=[sys.executable, os.path.join(C.ROOT, "Tools/WorldBake/validate_places.py")],
            hunt=[sys.executable, "-c", f"import sys; sys.path.insert(0, {os.path.join(C.ROOT, 'Tools/HuntKit')!r}); import validate_hunt as v; v.HMAP={D + '/Heightmap_4033.r16'!r}; v.WORLD={D + '/World.json'!r}; v.HUNT={D + '/Hunt.json'!r}; sys.argv=['validate_hunt.py', v.HUNT]; sys.exit(v.main([]))"],
            hunt_today=[sys.executable, os.path.join(C.ROOT, "Tools/HuntKit/validate_hunt.py")])
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
for k, c in cmds.items():
    p = subprocess.run(c, capture_output=True, text=True, cwd=C.ROOT, env=env)
    t = [q for q in (p.stdout + p.stderr).splitlines() if q.strip() and "blake" not in q]
    V[k] = dict(exit=p.returncode, lines=len(t), tail=t[-14:])
    print("==", k, p.returncode); print("\n".join(t[-14:])[:3000])
R["validators"] = V
json.dump(R, open(os.path.join(C.CACHE, "checks.json"), "w"), indent=1)

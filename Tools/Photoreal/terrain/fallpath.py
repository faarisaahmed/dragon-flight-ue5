"""Where the water of every fall really hangs: in front of the placed cliff pieces, not inside them. Run after placements.py.
bl.py --cpu terrain/fallpath.py      adds falls[].path = [[x, z, y], ...] (lip to foot) to Data/Photoreal/World/World.json"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
W_, LITE = os.path.join(ROOT, "Data/Photoreal/World"), os.path.join(ROOT, "Data/Photoreal/_cache/terrain/kitlite")
N, S = 8129, 45000.0
CELL = S / (N - 1)
H = (np.memmap(os.path.join(W_, "Heightmap_8129.r16"), "<u2", "r", shape=(N, N)))
P = [p for p in json.load(open(os.path.join(W_, "cliff_placements.json")))["placements"] if not p["piece"].startswith("boulder")]
XZ = np.array([(p["x"], p["z"]) for p in P])
W = json.load(open(os.path.join(W_, "World.json")))
trees = {}


def ground(x, z):
    u, v = (x + S / 2) / CELL, (z + S / 2) / CELL
    i, j = int(u), int(v); u -= i; v -= j
    q = (H[j:j + 2, i:i + 2].astype(float) - 32768) / 32
    return (q[0, 0] * (1 - u) + q[0, 1] * u) * (1 - v) + (q[1, 0] * (1 - u) + q[1, 1] * u) * v


def tree(k):
    if k not in trees:
        f = os.path.join(LITE, k + ".blend")
        if not os.path.exists(f):
            trees[k] = None; print("no light copy of", k); return None
        with bpy.data.libraries.load(f) as (a, b):
            b.objects = a.objects
        o = max((q for q in b.objects if q and q.type == "MESH"), key=lambda q: len(q.data.polygons))
        trees[k] = BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons])
    return trees[k]


def below(x, z, y, near):
    """the top of whatever lies under a point: ground, piece or sea"""
    best = max(ground(x, z), 0.0)
    for t, m, mi in near:
        hit = t.ray_cast(mi @ Vector((x, -z, y)), (mi.to_3x3() @ Vector((0, 0, -1))).normalized(), 400)[0]
        if hit is not None:
            best = max(best, (m @ hit).z)
    return best


OUT, moved, low = 22.0, [], []
for f in W["falls"]:
    if f["top"] - f["bottom"] < 5:
        f.pop("path", None); continue
    d = np.array([f["x1"] - f["x"], f["z1"] - f["z"]]); run = float(np.hypot(*d))
    if run < 3:
        d = np.array([f["dx"], f["dz"]])
    d /= max(np.hypot(*d), 1e-6)
    x, z, lat = f["x"], f["z"], np.array([-d[1], d[0]])
    near = []
    for i in np.nonzero(np.hypot(XZ[:, 0] - x, XZ[:, 1] - z) < 48 + run)[0]:
        p = P[i]; t = tree(p["piece"])
        if t:
            m = Matrix.Translation((p["x"], -p["z"], p["base"] - p["sink"])) @ Matrix.Rotation(math.radians(-p["yaw"]), 4, "Z") @ Matrix.Scale(p["scale"], 4) @ Matrix.Diagonal((-1 if p.get("mirror") else 1, 1, 1, 1))
            near.append((t, m, m.inverted()))
    ys = np.append(np.arange(f["top"] - 0.6, f["bottom"] + 0.5, -2.0), f["bottom"] + 0.2)
    s, last = [], 0.0
    for y in ys:
        e = run * (f["top"] - y) / (f["top"] - f["bottom"]); best = e - 8.0                   # where the bare slope is at this height
        for off in (-0.4, 0, 0.4):
            q = np.array([x, z]) + lat * off * f["w"]
            for a in np.arange(e + OUT, e - 8, -0.5):                       # the ground itself
                if ground(*(q + d * a)) >= y:
                    if a < e + OUT: best = max(best, a)
                    break
            o, v = Vector((q[0] + d[0] * (e + OUT), -(q[1] + d[1] * (e + OUT)), y)), Vector((-d[0], d[1], 0))
            for t, m, mi in near:
                lo = mi @ o; lv = (mi.to_3x3() @ v)
                hit = t.ray_cast(lo, lv.normalized(), 200)[0]
                if hit is not None:
                    a = e + OUT - (m @ hit - o).dot(v)
                    if e - 8 < a < e + OUT - 0.5: best = max(best, a)
        s.append(best)
    s = np.maximum.accumulate(np.maximum(np.array(s) + 0.7, 0.55 * np.sqrt(np.maximum(f["top"] - ys, 0))))
    if len(s) > 5:                                                      # water falls in one curve: the kinks go, but never back into the rock
        k = np.convolve(np.pad(s, 4, mode="edge"), np.hanning(11)[1:-1] / np.hanning(11).sum(), "valid"); s = np.maximum.accumulate(np.maximum(k, s - .3))
    q = np.array([x, z]) + d * (s[0] - 1.6)
    brow = float(np.clip(below(*q, f["top"] + 7, near), f["top"] - 1, f["top"] + 6.5)) + 0.2                          # over the rock's own brow
    path = [[*q, brow]] + [[x + d[0] * a, z + d[1] * a, y] for a, y in zip(s, ys)]
    foot = below(*path[-1][:2], path[-1][2] + 1.0, near)                                                              # and down until it lands
    if foot < path[-1][2] - 0.5:
        low.append(path[-1][2] - foot)
        path += [[*path[-1][:2], y] for y in np.append(np.arange(path[-1][2] - 2, foot + 0.6, -2.0), foot + 0.1)]
    f["path"] = [[round(float(v), 1) for v in p] for p in path]
    moved.append(s[-1] - run)
W["fallsNote"] = "path: [x, z, y] from lip to foot, in front of the pieces of cliff_placements.json (fallpath.py); x1/z1 lie on the bare height map"
json.dump(W, open(os.path.join(W_, "World.json"), "w"), separators=(",", ":"))
print(len(moved), "falls traced;", len(low), "go on below their old foot, by", np.percentile(low, [50, 90, 100]).round(1), "m; foot stands out from the bare slope", np.percentile(moved, [10, 50, 90, 100]).round(1), "m"); sys.stdout.flush()

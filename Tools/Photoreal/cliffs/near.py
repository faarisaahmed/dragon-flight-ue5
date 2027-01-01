"""Rock of the skin (crust.py) that comes too near a house, a path or a spot where something stands.   bl.py --cmd python3 cliffs/near.py [--limit 5]
Measured on the exported tiles: every point of rock or turf more than .4 m over the land, against the footprints in World.json (size of the house's own .glb), the nodes of the paths and buried.spots(). Ends with 1 if a house is nearer than the limit."""
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(os.path.dirname(HERE), "terrain"), HERE]
import buried  # noqa: E402
import common as C  # noqa: E402

PR = os.path.join(C.ROOT, "Data", "Photoreal")


def header(f):
    with open(f, "rb") as q:
        b = q.read(20); n = struct.unpack("<I", b[12:16])[0]; return json.loads(q.read(n)), 28 + n


def points(f):
    G, o = header(f); b = np.memmap(f, "u1", "r")
    for m in G["meshes"]:
        for u in m["primitives"]:
            a = G["accessors"][u["attributes"]["POSITION"]]; v = G["bufferViews"][a["bufferView"]]; s = o + v.get("byteOffset", 0) + a.get("byteOffset", 0); yield np.frombuffer(b[s:s + a["count"] * 12].tobytes(), "<f4").reshape(-1, 3)


def half(mesh, r):
    """half the length and the width of a house"""
    f = os.path.join(PR, "Village", f"{mesh}.glb")
    if not mesh or not os.path.exists(f):
        return (max(2., min(r, 9.)),) * 2
    G, _ = header(f); A = [G["accessors"][u["attributes"]["POSITION"]] for m in G["meshes"] for u in m["primitives"]]; lo, hi = np.min([a["min"] for a in A], 0), np.max([a["max"] for a in A], 0); return max(-lo[0], hi[0]), max(-lo[2], hi[2])


_V = []


def houses():
    """x, z, half length, half width, yaw, entry of every building of the villages"""
    if not _V:
        _V.extend((h["x"], h["z"], *half(h.get("mesh"), h.get("r", 6)), h.get("yaw", 0.), h) for h in json.load(open(os.path.join(C.OUT, "World.json")))["village"] if h["kind"] != "square")
    return _V


def gap(h, x, z):
    """metres from places to the walls of one house. A yaw is written down in two ways: the nearer one counts"""
    dx, dz = x - h[0], z - h[1]; co, si = np.cos(h[4]), np.sin(h[4]); best = np.full(np.shape(x), 1e9)
    for s in (1, -1):
        u, v = np.abs(dx * co + s * dz * si) - h[2], np.abs(-s * dx * si + dz * co) - h[3]; best = np.minimum(best, np.hypot(np.maximum(u, 0), np.maximum(v, 0)))
    return best


def clear(X, Z, far=20.):
    """metres from every place of a plan to the nearest house, `far` at the most"""
    out = np.full(X.shape, far, "f4")
    for h in houses():
        r = np.hypot(h[2], h[3]) + far
        if X.min() - r < h[0] < X.max() + r and Z.min() - r < h[1] < Z.max() + r:
            np.minimum(out, gap(h, X, Z), out=out)
    return out


def main(lim):
    from scipy.spatial import cKDTree
    H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")); J = json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"]; K = []
    for p in J:
        if p["set"] == "crust":
            P = np.concatenate(list(points(os.path.join(PR, "Cliffs", p["piece"] + ".glb")))); x, z = P[:, 0] + p["x"], P[:, 2] + p["z"]; c = C.S / (C.N - 1); u, v = (x + C.S / 2) / c, (z + C.S / 2) / c; i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
            g = (H[j, i] * (1 - u) + H[j, i + 1] * u) * (1 - v) + (H[j + 1, i] * (1 - u) + H[j + 1, i + 1] * u) * v; m = P[:, 1] > g + .4; K.append(np.stack([x[m], z[m]], 1))
    K = np.concatenate(K); K = K[np.unique(np.round(K / .25).astype("i8"), axis=0, return_index=True)[1]]; T = cKDTree(K); print(len(K), "points of skin over the land"); bad = []
    for h in houses():
        q = T.query_ball_point(h[:2], np.hypot(h[2], h[3]) + lim); d = float(gap(h, *K[q].T).min()) if q else 1e9
        if d < lim:
            bad.append((round(d, 1), h[5]["kind"], h[5].get("mesh"), h[0], h[1]))
    print("houses with rock nearer than", lim, "m:", len(bad), "of", len(houses())); [print("  ", *b) for b in sorted(bad, key=str)[:30]]
    N_ = np.array([n[:2] for s in json.load(open(os.path.join(C.OUT, "Settlements.json")))["settlements"] for n in s["paths"]["nodes"]], float); d = T.query(N_)[0]; print("nodes of paths with rock nearer than 2 m:", int((d < 2).sum()), "of", len(N_), N_[d < 2][:12].round().tolist())
    Z = np.array([q[:2] for q in buried.spots()], float); d = T.query(Z)[0]; print("places (camps, spots) with rock nearer than 2 m:", int((d < 2).sum()), "of", len(Z)); return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(float(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 5.))

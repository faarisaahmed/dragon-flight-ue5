"""Takes triangles off an exported rock without touching its look: first what lies under the land for good, then points in flat places, each drawn onto one of its neighbours.
    bl.py --cpu --cmd python3 cliffs/trim.py klakkr 1980000 [--out FILE]
A triangle whose corner has moved keeps its own way of laying the texture (carried on over its plane) and its normals, and takes the colour of the place it reaches. Edges between materials stay as they are; materials and pictures of the file are copied."""
import json
import os
import struct
import sys

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "terrain")]
import common as C  # noqa: E402

KIT = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs"); DEEP = .6


def read(f):
    b = np.fromfile(f, "u1"); n = struct.unpack("<I", b[12:16].tobytes())[0]; G = json.loads(b[20:20 + n].tobytes()); o = 28 + n; T = {5126: "<f4", 5121: "u1", 5125: "<u4", 5123: "<u2"}; W = {"VEC2": 2, "VEC3": 3, "VEC4": 4, "SCALAR": 1}

    def arr(k):
        a = G["accessors"][k]; v = G["bufferViews"][a["bufferView"]]; c = W[a["type"]]; return np.frombuffer(b, T[a["componentType"]], a["count"] * c, o + v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, c)
    return G, [({k: arr(i) for k, i in u["attributes"].items()}, arr(u["indices"]).reshape(-1, 3).astype("i8"), u["material"]) for u in G["meshes"][0]["primitives"]]


def unit(a):
    n = np.linalg.norm(a, axis=1); return a / np.maximum(n, 1e-20)[:, None], n


def round_(P, F, M_, most, far):
    """one round: points that leave the surface where it is (nothing moves by more than `far` metres), none beside another"""
    n, N = len(P), None; E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); key = np.sort(E, 1); key = key[:, 0] * n + key[:, 1]; u, k = np.unique(key, return_counts=True); rim = np.zeros(n, bool); e = u[k != 2]; rim[e // n] = rim[e % n] = True; lo, hi = np.full(n, 99), np.zeros(n, 'i8'); np.minimum.at(lo, F.ravel(), np.repeat(M_, 3)); np.maximum.at(hi, F.ravel(), np.repeat(M_, 3)); rim |= lo != hi
    N, a2 = unit(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])); mean = np.stack([np.bincount(F.ravel(), np.repeat(N[:, i], 3), n) for i in range(3)], 1); deg = np.bincount(F.ravel(), minlength=n); long = np.sqrt(np.maximum.reduce([((P[F[:, i]] - P[F[:, i - 1]]) ** 2).sum(1) for i in range(3)])); rim[F[a2 < .002 * long ** 2].ravel()] = True; bend = 1 - np.linalg.norm(mean, axis=1) / np.maximum(deg, 1); ok = ~rim & (deg >= 4) & (deg <= 10); i = np.nonzero(ok)[0]; i = i[np.argsort(bend[i])[:int(most * 8)]]; cand = np.zeros(n, bool); cand[i] = True
    # every way out of a point: along each of its edges; against every triangle round it
    c = np.nonzero(cand[F.ravel()])[0]; f, k = c // 3, c % 3; v, p, q = F[f, k], F[f, (k + 1) % 3], F[f, (k + 2) % 3]; s = np.argsort(v, kind="stable"); v, p, q, f = v[s], p[s], q[s], f[s]; st = np.r_[0, np.nonzero(np.diff(v))[0] + 1]; d = np.diff(np.r_[st, len(v)]); g = np.repeat(np.arange(len(st)), d)
    a = np.repeat(np.arange(len(v)), d[g]); b = np.arange(len(a)) - np.repeat(np.r_[0, np.cumsum(d[g])[:-1]], d[g]) + st[g[a]]                  # a: the edge v -> p[a] taken; b: the triangle looked at
    w = p[a]; mine = (p[b] == w) | (q[b] == w); off = np.abs(((P[w] - P[v[a]]) * N[f[b]]).sum(1)); M, _a = unit(np.cross(P[p[b]] - P[w], P[q[b]] - P[w])); h = _a / np.maximum(np.linalg.norm(P[p[b]] - P[q[b]], axis=1), 1e-9); bad = ~mine & (((M * N[f[b]]).sum(1) < .90) | (h < .012)); cost = np.zeros(len(v)); np.maximum.at(cost, a, np.where(mine, 0, off)); cost[np.bincount(a, bad, len(v)) > 0] = 9.
    near = np.isin(np.minimum(w, p[b]) * n + np.maximum(w, p[b]), u) & (p[b] != w); cost[np.bincount(a, near, len(v)) != 2] = 9.                  # no fold: the two points have just two neighbours in common
    o = np.lexsort((cost, v)); o = o[np.r_[True, np.diff(v[o]) != 0]]; o = o[cost[o] < far]; best = np.full(n, 9.); best[v[o]] = cost[o] + 1e-7 * (v[o] * 2654435761 % 4096) + 1e-12 * v[o]; low = np.full(n, 9.); np.minimum.at(low, E[:, 0], best[E[:, 1]]); np.minimum.at(low, E[:, 1], best[E[:, 0]]); o = o[best[v[o]] < low[v[o]]]; o = o[np.argsort(cost[o], kind="stable")][:most]
    to = np.arange(n); to[v[o]] = p[o]; return to, len(o)


def main(name, goal, out):
    G, U = read(os.path.join(KIT, name + ".glb")); R = [p for p in json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"] if p["piece"] == name]; n0 = sum(len(F) for _, F, _ in U)
    if len(R) == 1 and not R[0]["yaw"] and R[0]["scale"] == 1. and not R[0].get("mirror"):                    # it stands once: what both maps of the land cover
        H = [C.read_r16(os.path.join(C.OUT, f"Heightmap_{k}.r16")) for k in (8129, 4033)]
        for k, (A, F, m) in enumerate(U):
            P = A["POSITION"]; g = np.min([ndi.map_coordinates(h, [(P[:, 2] + R[0]["z"] + C.S / 2) * (len(h) - 1) / C.S, (P[:, 0] + R[0]["x"] + C.S / 2) * (len(h) - 1) / C.S], order=1) for h in H], 0); U[k] = (A, F[(P[:, 1] + R[0]["base"] - R[0]["sink"] - g)[F].max(1) > -DEEP], m)
    n1 = sum(len(F) for _, F, _ in U); print(name, n0, "triangles;", n0 - n1, "of them under the land", flush=True); far = .008
    # one body: points by their place, everything else by the corner of the triangle
    P = np.concatenate([A["POSITION"][F.ravel()] for A, F, _ in U]); _, i, inv = np.unique(np.ascontiguousarray(P).view("V12").ravel(), return_index=True, return_inverse=True); X = P[i].astype("f8"); T = inv.reshape(-1, 3); m = np.repeat(np.arange(len(U)), [len(F) for _, F, _ in U]); K = {k: np.concatenate([A[k][F] for A, F, _ in U]) for k in U[0][0] if k != "POSITION"}; tint = np.zeros((len(X), K["COLOR_0"].shape[2]), "u1"); tint[T.ravel()] = K["COLOR_0"].reshape(-1, K["COLOR_0"].shape[2])
    while len(T) > goal and far < .12:
        left = len(T) - goal; to, gone = round_(X, T, m, int(left / 2) + 1, far); N = to[T]; f, c = np.nonzero(N != T); a, b, d = (X[T[f, k]] for k in range(3)); e1, e2, q = b - a, d - a, X[N[f, c]] - a; n = np.cross(e1, e2); w = (n * n).sum(1); v1 = (np.cross(q, e2) * n).sum(1) / w; v2 = (np.cross(e1, q) * n).sum(1) / w
        uv = K["TEXCOORD_0"]; t = uv[f].astype("f8"); uv[f, c] = t[:, 0] + v1[:, None] * (t[:, 1] - t[:, 0]) + v2[:, None] * (t[:, 2] - t[:, 0]); K["COLOR_0"][f, c] = tint[N[f, c]]; ok = (N[:, 0] != N[:, 1]) & (N[:, 1] != N[:, 2]) & (N[:, 2] != N[:, 0]); T, m, K = N[ok], m[ok], {k: v[ok] for k, v in K.items()}
        print("  ", gone, "points drawn in, none off the surface by more than", round(far, 4), "m;", len(T), "triangles", flush=True); far = far if gone > left / 12 else far * 1.5
    for k, (A, F, mat) in enumerate(U):                                          # corners that are the same become one point again
        q = m == k; row = np.concatenate([X[T[q]].astype("<f4").reshape(-1, 3).view("u1").reshape(-1, 12), *(np.ascontiguousarray(v[q].reshape(-1, v.shape[2])).view("u1").reshape(len(T[q]) * 3, -1) for v in K.values())], 1); _, i, inv = np.unique(np.ascontiguousarray(row).view(f"V{row.shape[1]}").ravel(), return_index=True, return_inverse=True); U[k] = ({"POSITION": X[T[q]].astype("<f4").reshape(-1, 3)[i], **{j: v[q].reshape(-1, v.shape[2])[i] for j, v in K.items()}}, inv.reshape(-1, 3), mat)
    acc, views, blob, prims = [], [], [], []; at = 0

    def put(a, kind, ct, target, box=False, norm=False):
        nonlocal at
        b = a.tobytes(); b += b"\0" * (-len(b) % 4); views.append(dict(buffer=0, byteOffset=at, byteLength=a.nbytes, target=target)); blob.append(b); at += len(b); acc.append(dict(bufferView=len(views) - 1, componentType=ct, count=len(a), type=kind, **(dict(min=[float(v) for v in a.min(0)], max=[float(v) for v in a.max(0)]) if box else {}), **(dict(normalized=True) if norm else {}))); return len(acc) - 1
    for A, F, m in U:
        u, i = np.unique(F, return_inverse=True); t = {}
        for k, a in A.items():
            a = a[u]; t[k] = put(a, {2: "VEC2", 3: "VEC3", 4: "VEC4"}[a.shape[1]], 5121 if a.dtype == np.uint8 else 5126, 34962, k == "POSITION", a.dtype == np.uint8)
        prims.append(dict(attributes=t, indices=put(i.reshape(-1).astype("<u2" if len(u) < 65535 else "<u4"), "SCALAR", 5123 if len(u) < 65535 else 5125, 34963), material=m))
    G["meshes"][0]["primitives"] = prims; G["accessors"], G["bufferViews"], G["buffers"] = acc, views, [dict(byteLength=at)]; j = json.dumps(G, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
    with open(out + ".tmp", "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + at) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", at, 0x004E4942)); [f.write(b) for b in blob]
    os.replace(out + ".tmp", out); print("->", out.split("/")[-1], sum(len(F) for _, F, _ in U), "triangles,", round(os.path.getsize(out) / 1e6), "MB")


if __name__ == "__main__":
    a = sys.argv[1:]; main(a[0], int(a[1]), a[a.index("--out") + 1] if "--out" in a else os.path.join(KIT, a[0] + ".glb"))

"""Tests on the exported files themselves: bl.py --cmd python3 tests.py -> Data/Photoreal/Cliffs/tests.json
stretch: share of the area of tiled slots whose texture is drawn out over 2:1; bodies: loose bodies of living rock; albedo range."""
import glob
import json
import os
import struct

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
OUT = os.path.join(ROOT, "Data/Photoreal/Cliffs")
TILE = {}


def read(p):
    b = open(p, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    g = json.loads(b[20:20 + n])
    o = 28 + n
    ty = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}
    w = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def acc(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        return np.frombuffer(b, ty[a["componentType"]], a["count"] * w[a["type"]], o + v["byteOffset"]).reshape(a["count"], -1)
    for q in g["meshes"][0]["primitives"]:
        A = q["attributes"]
        yield g["materials"][q["material"]]["name"], acc(A["POSITION"]), acc(A["TEXCOORD_0"]), acc(A["COLOR_0"]) if "COLOR_0" in A else None, acc(q["indices"]).reshape(-1, 3).astype("i8")


def main():
    from make import SLOTS
    tile = {m: t for m, _, t in SLOTS.values()}
    R = {}
    for f in sorted(glob.glob(OUT + "/*.glb")):
        n = os.path.basename(f)[:-4]
        bad = tot = tiny = rock = 0.
        Ps, Fs, o, lo, hi, nan = [], [], 0, 9., 0., 0
        for m, P, U, C, F in read(f):
            nan += int((~np.isfinite(P)).sum() + (~np.isfinite(U)).sum())
            if C is not None:
                c = C[:, :3].mean(1) / 255 * .40
                lo, hi = min(lo, np.percentile(c, 1)), max(hi, np.percentile(c, 99))
            if m.startswith("M_Basalt"):
                Ps.append(P); Fs.append(F + o); o += len(P)
            if m.startswith("M_Stone") or m == "M_TidePool":
                continue
            U = U * tile[m]
            e1, e2, d1, d2 = P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]], U[F[:, 1]] - U[F[:, 0]], U[F[:, 2]] - U[F[:, 0]]
            l1 = np.maximum(np.linalg.norm(e1, axis=1), 1e-6)
            x2 = (e2 * e1).sum(1) / l1
            y2 = np.maximum(np.linalg.norm(e2 - e1 * (x2 / l1)[:, None], axis=1), 1e-6)
            a = d1 / l1[:, None]
            b = (d2 - a * x2[:, None]) / y2[:, None]
            s, dt = (a ** 2).sum(1) + (b ** 2).sum(1), np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
            r = np.sqrt(np.maximum(s ** 2 - 4 * dt ** 2, 0))
            q = np.sqrt((s + r) / np.maximum(s - r, 1e-9))
            ar = l1 * y2 / 2
            bad += ar[q > 2].sum(); tot += ar.sum()
            if m.startswith("M_Basalt"):                       # texture islands too small to read as rock: shards
                k = len(P)
                c = connected_components(coo_matrix((np.ones(len(F) * 2, "i1"), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), shape=(k, k)), directed=False)[1][F[:, 0]]
                n_, a_ = np.bincount(c), np.bincount(c, ar)
                tiny += a_[(n_ < 200) & (a_ < .3)].sum(); rock += ar.sum()
        d = dict(nan=nan, vertex_albedo=[round(float(lo), 3), round(float(hi), 3)])
        if tot:
            d["stretched_over_2to1_pct"] = round(float(bad / tot * 100), 2)
        if rock:
            d["shards_pct"] = round(float(tiny / rock * 100), 2)
        if Ps:
            P, F = np.concatenate(Ps), np.concatenate(Fs)
            _, w = np.unique(np.round(P.astype("f8") * 5000).astype("i8"), axis=0, return_inverse=True)
            w = w.reshape(-1)[F]
            k = int(w.max()) + 1
            c = connected_components(coo_matrix((np.ones(len(w) * 2, "i1"), (np.r_[w[:, 0], w[:, 1]], np.r_[w[:, 1], w[:, 2]])), shape=(k, k)), directed=False)
            d["rock_bodies"] = int(np.sum(np.bincount(c[1][w[:, 0]], minlength=c[0]) > 20))
        R[n] = d
        print(n, d, flush=True)
    json.dump(R, open(OUT + "/tests.json", "w"), indent=1)


if __name__ == "__main__":
    main()

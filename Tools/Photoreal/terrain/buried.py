"""Is a protected place inside a piece? Every spot of Places.json and Hunt.json, and every plot, against the top of the meshes standing over it.
bl.py --cmd python3 buried.py   -> _cache/terrain/buried.json"""
import json
import os
import struct

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

import common as C
import placements as P


def grid(k, _c={}):
    """highest vertex on every metre, 161 x 161, rows = glTF z, columns = x"""
    if k not in _c:
        b = open(os.path.join(P.KIT, k + ".glb"), "rb").read(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); o = 28 + n
        g = np.full((161, 161), -99., np.float32)
        for m in J["meshes"]:
            for q in m["primitives"]:
                a = J["accessors"][q["attributes"]["POSITION"]]; v = J["bufferViews"][a["bufferView"]]
                V = np.frombuffer(b, "<f4", a["count"] * 3, o + v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3)
                np.maximum.at(g, (np.clip(np.round(V[:, 2]).astype(int) + 80, 0, 160), np.clip(np.round(V[:, 0]).astype(int) + 80, 0, 160)), V[:, 1])
        _c[k] = ndimage.grey_closing(g, 3)
    return _c[k]


def spots():
    out = []

    def walk(o, kind):
        if isinstance(o, dict):
            if isinstance(o.get("x"), (int, float)) and isinstance(o.get("z"), (int, float)):
                out.append((o["x"], o["y"] if kind == "beacons" else o["z"], o.get("kind") or o.get("type") or kind))        # (a beacon writes its ground place as x, y)
            for k, v in o.items():
                walk(v, k)
        elif isinstance(o, list):
            for v in o:
                walk(v, kind)
    for f in ("Places.json", "Hunt.json", "Settlements.json"):
        walk(json.load(open(os.path.join(C.OUT, f))), f[:-5])
    return out


def over(A, H, S):
    """[(place in S, index in A, metres of rock over it)]"""
    T = cKDTree([(p["x"], p["z"]) for p in A]); bad = []; skin = [n for n, p in enumerate(A) if p["set"] == "crust"]
    for s, (x, z, kind) in enumerate(S):
        h = float(P.at(H, np.array([x]), np.array([z]))[0])
        for n in skin:
            p = A[n]
            if max(abs(x - p["x"]), abs(z - p["z"])) < 91:
                t = float(P.hero(p)["top"][int(round(z - p["z"])) + 200, int(round(x - p["x"])) + 200])
                if t > h + .6:
                    bad.append((s, n, t - h))
        for n in T.query_ball_point((x, z), 75):
            p = A[n]
            if p["set"] in ("tor", "hero", "crust"):                                  # these carry the spot on their top (world.spots, placements.massif)
                continue
            y = np.radians(p["yaw"]); dx, dz = x - p["x"], z - p["z"]; sc = p["scale"]
            a, m = (dx * np.cos(y) + dz * np.sin(y)) / sc * (-1 if p.get("mirror") else 1), (-dx * np.sin(y) + dz * np.cos(y)) / sc
            t = float(ndimage.map_coordinates(grid(p["piece"]), [[m + 80], [a + 80]], order=0, mode="constant", cval=-99.)[0])
            top = t * sc + p["base"] - p["sink"]
            if t > -50 and top > h + .6 and p["base"] - p["sink"] < h + 1:
                bad.append((s, n, top - h))
    return bad


def main():
    A = [p for p in json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"] if not p["piece"].startswith("boulder")]
    S = spots()
    bad = [dict(x=round(S[s][0], 1), z=round(S[s][1], 1), kind=str(S[s][2]), over=round(t, 1), piece=A[n]["piece"], set=A[n]["set"]) for s, n, t in over(A, C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")), S)]
    json.dump(bad, open(os.path.join(C.CACHE, "buried.json"), "w"))
    by = {}
    for q in bad:
        by.setdefault((q["kind"], q["set"]), []).append(q["over"])
    print(len(S), "spots;", len(bad), "under a mesh:", {k: (len(v), "deepest %.1f" % max(v)) for k, v in by.items()})


if __name__ == "__main__":
    main()

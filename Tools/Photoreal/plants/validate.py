"""Reads every exported .glb back from its bytes: indices in range, finite numbers, unit normals facing the winding, triangles without area, texture files present, COLOR_0 present."""
import glob, json, os, struct, sys
import numpy as np
import plib as P
CT = {5126: ("<f4", 4), 5125: ("<u4", 4), 5123: ("<u2", 2), 5121: ("u1", 1), 5120: ("i1", 1), 5122: ("<i2", 2)}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
bad = tot = 0
for f in sorted(glob.glob(P.OUT + "/" + (sys.argv[1] if len(sys.argv) > 1 else "*") + ".glb")):
    b = open(f, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    d, B = json.loads(b[20:20 + n]), b[28 + n:]

    def acc(i):
        a = d["accessors"][i]; v = d["bufferViews"][a["bufferView"]]; t, s = CT[a["componentType"]]; k = NC[a["type"]]
        o, st = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", s * k)
        r = np.frombuffer(B, "u1", st * a["count"] if st * a["count"] + o <= len(B) else len(B) - o, o)
        x = np.lib.stride_tricks.as_strided(r, (a["count"], s * k), (st, 1)).copy().view(t).reshape(-1, k)
        return x / np.iinfo(t).max if a.get("normalized") else x
    msg = []
    tr = 0
    for m in d["meshes"]:
        for p in m["primitives"]:
            A = p["attributes"]; x, nn, uv, t = acc(A["POSITION"]), acc(A["NORMAL"]), acc(A["TEXCOORD_0"]), acc(p["indices"]).reshape(-1, 3).astype(int)
            tr += len(t); nm = d["materials"][p["material"]]["name"]
            if "COLOR_0" not in A: msg.append(nm + " no COLOR_0")
            if t.max() >= len(x): msg.append(nm + " index out of range")
            for q in (x, nn, uv):
                if not np.isfinite(q).all(): msg.append(nm + " not finite")
            l = np.linalg.norm(nn, axis=1)
            if abs(l - 1).max() > .05: msg.append(f"{nm} normals {l.min():.2f}..{l.max():.2f}")
            g = np.cross(x[t[:, 1]] - x[t[:, 0]], x[t[:, 2]] - x[t[:, 0]]).astype(float); ar = np.linalg.norm(g, axis=1) / 2
            z = (ar < 1e-12).mean()
            if z > .02: msg.append(f"{nm} {z:.1%} without area")
            fl = ((g * nn[t].sum(1)).sum(1) < 0)[ar > 1e-12].mean()
            if fl > .15: msg.append(f"{nm} {fl:.0%} wound against normals")
    for im in d.get("images", []):
        if not os.path.exists(os.path.join(P.OUT, im["uri"])): msg.append("missing " + im["uri"])
    tot += tr
    if msg: bad += 1; print(os.path.basename(f), tr, "|", "; ".join(msg))
print("files", len(glob.glob(P.OUT + "/*.glb")), "tris", tot, "with remarks", bad)

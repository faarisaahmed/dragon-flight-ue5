"""The gannets on the ledges: the neck drawn slimmer between shoulders and head (the mount it was made from is stuffed too full).   bl.py --cmd python3 birds/neck.py
Changes the positions in gannet_standing.glb and gannet_sitting.glb in place, once: the file is marked in asset.extras. Run again after mount.py/ship.py have made the birds anew."""
import json
import os
import struct

import numpy as np

D = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "Data", "Photoreal", "Animals")
Z, K = [.27, .345, .42, .48, .535, .58, .70], [1., .87, .735, .72, .84, 1., 1.]                     # height in the standing bird, share of the width


def main():
    for name, low in (("gannet_standing", 0.), ("gannet_sitting", .096)):
        p = os.path.join(D, name + ".glb"); b = bytearray(open(p, "rb").read()); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); o = 20 + n + 8
        if J["asset"].get("extras", {}).get("neck"):
            print(name, "done before"); continue
        P = []
        for a in sorted({q["attributes"]["POSITION"] for m in J["meshes"] for q in m["primitives"]}):
            A = J["accessors"][a]; V = J["bufferViews"][A["bufferView"]]; assert A["componentType"] == 5126 and V.get("byteStride", 12) == 12; s = o + V.get("byteOffset", 0) + A.get("byteOffset", 0); P.append((a, s, np.frombuffer(bytes(b[s:s + 12 * A["count"]]), "<f4").reshape(-1, 3).copy()))
        al = np.concatenate([q[2] for q in P]); h = np.arange(.25, .60, .01) - low; mid = []
        for z in h:
            q = al[np.abs(al[:, 1] - z) < .012]; mid.append((q[:, 0].min() + q[:, 0].max()) / 2 if z + low < .53 else np.nan)                                            # the middle of the neck at that height, the bill left out
        mid = np.array(mid); ok = np.isfinite(mid); mid = np.interp(h, h[ok], mid[ok]); mid = np.convolve(np.pad(mid, 3, mode="edge"), np.ones(7) / 7, "valid")
        for a, s, q in P:
            y = q[:, 1] + low; k = np.interp(y, Z, K).astype("f4"); c = np.interp(q[:, 1], h, mid); back = (q[:, 0] < c - .16); k = np.where(back, 1., k); q[:, 0] = c + (q[:, 0] - c) * k; q[:, 2] *= k; b[s:s + q.size * 4] = q.astype("<f4").tobytes(); J["accessors"][a].update(min=[float(v) for v in q.min(0)], max=[float(v) for v in q.max(0)])
        J["asset"].setdefault("extras", {})["neck"] = 1; j = json.dumps(J, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); rest = bytes(b[20 + n:]); open(p, "wb").write(b"glTF" + struct.pack("<II", 2, 20 + len(j) + len(rest)) + struct.pack("<I", len(j)) + b"JSON" + j + rest); print(name, "slimmed")


main()

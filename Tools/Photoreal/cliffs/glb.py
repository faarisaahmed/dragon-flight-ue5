"""A small glTF-binary writer (numpy only). z-up metres in, y-up glTF out (x, z, -y), as Blender's exporter writes it."""
import json
import os
import struct

import numpy as np


def yup(a):
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype("<f4")


def write(path, prims, materials, images, samplers=None, name="piece"):
    """prims: dicts(P, N, F, UV0, [UV1], [T], [C], mat). materials: glTF dicts. images: (name, uri) - shared files beside the glb, or (name, mime, bytes)."""
    blob, views, acc = bytearray(), [], []

    def view(b, target=None):
        while len(blob) % 4:
            blob.append(0)
        v = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(b)}
        if target:
            v["target"] = target
        blob.extend(b)
        views.append(v)
        return len(views) - 1

    def accessor(a, kind, ct, target, mm=False, norm=False):
        d = {"bufferView": view(a.tobytes(), target), "componentType": ct, "count": len(a), "type": kind}
        if mm:
            d["min"], d["max"] = [float(q) for q in a.min(0)], [float(q) for q in a.max(0)]
        if norm:
            d["normalized"] = True
        acc.append(d)
        return len(acc) - 1
    ps = []
    for p in prims:
        at = {"POSITION": accessor(yup(p["P"]), "VEC3", 5126, 34962, True), "NORMAL": accessor(yup(p["N"]), "VEC3", 5126, 34962)}
        for k, s in (("UV0", "TEXCOORD_0"), ("UV1", "TEXCOORD_1")):
            if p.get(k) is not None:
                at[s] = accessor(p[k].astype("<f4"), "VEC2", 5126, 34962)
        if p.get("T") is not None:
            t = yup(p["T"][:, :3])
            at["TANGENT"] = accessor(np.concatenate([t, p["T"][:, 3:4].astype("<f4")], 1), "VEC4", 5126, 34962)
        if p.get("C") is not None:
            at["COLOR_0"] = accessor((np.clip(p["C"], 0, 1) * 255 + .5).astype("u1"), "VEC4", 5121, 34962, norm=True)
        ps.append({"attributes": at, "indices": accessor(p["F"].astype("<u2" if len(p["P"]) < 65535 else "<u4").reshape(-1), "SCALAR", 5123 if len(p["P"]) < 65535 else 5125, 34963), "material": p["mat"]})
    im = [{"name": q[0], "uri": q[1]} if len(q) == 2 else {"name": q[0], "mimeType": q[1], "bufferView": view(q[2])} for q in images]
    g = {"asset": {"version": "2.0", "generator": "cliffs kit"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}],
         "meshes": [{"name": name, "primitives": ps}], "materials": materials, "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
         "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]}
    if im:
        g["images"] = im
        g["textures"] = [{"source": i, "sampler": 0} for i in range(len(im))]
    while len(blob) % 4:
        blob.append(0)
    g["buffers"][0]["byteLength"] = len(blob)
    j = json.dumps(g, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    with open(path + ".tmp", "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(blob)))
        f.write(struct.pack("<II", len(j), 0x4E4F534A) + j)
        f.write(struct.pack("<II", len(blob), 0x004E4942))
        f.write(blob)
    os.replace(path + ".tmp", path)

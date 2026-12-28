"""Slims finished files without baking again: the embedded turf maps at 1K (the full ones are in detail/), the atlas' ORM at 4K,
at most N grass triangles, and every JPEG repacked without loss (jpegtran, same pixels).
python3 slim.py file.glb ... (writes in place)"""
import io
import json
import os
import struct
import subprocess
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
NMAX = 318_000
SZ = {5126: "<f4", 5125: "<u4", 5121: "u1"}
CN = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def slim(path):
    b = open(path, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    g, o = json.loads(b[20:20 + n]), 28 + n
    A, V = g["accessors"], g["bufferViews"]
    raw = [b[o + v["byteOffset"]:o + v["byteOffset"] + v["byteLength"]] for v in V]
    for i in g["images"]:
        if i["name"] in ("T_CliffTurf_N", "T_CliffTurf_D"):
            im = Image.open(io.BytesIO(raw[i["bufferView"]]))
            if im.size[0] > 1024:
                f = io.BytesIO()
                im.resize((1024, 1024), Image.BOX).save(f, "JPEG", quality=91, subsampling=0)
                raw[i["bufferView"]] = f.getvalue()
        if i["name"].endswith("_ORM"):
            im = Image.open(io.BytesIO(raw[i["bufferView"]]))
            if im.size[0] > 4096:
                f = io.BytesIO()
                im.resize((4096, 4096), Image.BOX).save(f, "JPEG", quality=91, subsampling=0)
                raw[i["bufferView"]] = f.getvalue()
        r = subprocess.run(["jpegtran", "-copy", "none", "-progressive"], input=raw[i["bufferView"]], capture_output=True, check=True).stdout
        if len(r) < len(raw[i["bufferView"]]):
            raw[i["bufferView"]] = r
    for p in g["meshes"][0]["primitives"]:
        if g["materials"][p["material"]]["name"] != "M_CliffGrass":
            continue
        t = A[p["indices"]]["count"] // 3
        tufts = t // 27
        if t <= NMAX * 1.02:
            continue
        keep = np.sort(np.random.default_rng(3).permutation(tufts)[:NMAX // 27])
        for k, a in list(p["attributes"].items()):
            c = np.frombuffer(raw[A[a]["bufferView"]], SZ[A[a]["componentType"]]).reshape(tufts, 45, CN[A[a]["type"]])[keep].reshape(-1, CN[A[a]["type"]])
            raw[A[a]["bufferView"]] = c.tobytes()
            A[a]["count"] = len(c)
            if "min" in A[a]:
                A[a]["min"], A[a]["max"] = [float(q) for q in c.min(0)], [float(q) for q in c.max(0)]
        a = A[p["indices"]]
        c = np.frombuffer(raw[a["bufferView"]], "<u4").reshape(tufts, 81)[keep].astype("i8")
        c = c - keep[:, None] * 45 + np.arange(len(keep))[:, None] * 45
        assert c.min() >= 0 and c.max() < len(keep) * 45
        raw[a["bufferView"]], a["count"] = c.astype("<u4").tobytes(), c.size
    blob = bytearray()
    for v, r in zip(V, raw):
        while len(blob) % 4:
            blob.append(0)
        v["byteOffset"], v["byteLength"] = len(blob), len(r)
        blob += r
    while len(blob) % 4:
        blob.append(0)
    g["buffers"][0]["byteLength"] = len(blob)
    j = json.dumps(g, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    with open(path + ".tmp", "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(blob)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
    os.replace(path + ".tmp", path)
    print(os.path.basename(path), round(len(b) / 1e6), "->", round(os.path.getsize(path) / 1e6), "MB")


for q in sys.argv[1:]:
    slim(q)

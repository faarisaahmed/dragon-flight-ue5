"""Real scans used by the harbour pieces: open Objaverse mirror of Sketchfab models under CC0 or CC BY.   python3 scans.py fetch [name ...]
SCANS holds origin, maker and licence; get(name) -> positions (Z up), triangles, uv, colour picture, normal picture."""
import gzip
import io
import json
import os
import struct
import sys
import urllib.request

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal")
C = os.path.join(PR, "_cache", "harbour", "scans")
HF = "https://huggingface.co/datasets/allenai/objaverse/resolve/main/"
UA = {"User-Agent": "cc0-asset-fetch/1.0"}
SCANS = json.load(open(os.path.join(HERE, "scans.json"))) if os.path.exists(os.path.join(HERE, "scans.json")) else {}


def fetch(names):
    os.makedirs(C, exist_ok=True)
    idx = os.path.join(C, "paths.json")
    if not os.path.exists(idx):
        op = json.loads(gzip.decompress(urllib.request.urlopen(urllib.request.Request(HF + "object-paths.json.gz", headers=UA), timeout=200).read()))
        json.dump(op, open(idx, "w"))
    op = json.load(open(idx))
    for n in names:
        p = os.path.join(C, n + ".glb")
        if os.path.exists(p):
            continue
        u = SCANS[n]["uid"]; full = next(k for k in op if k.startswith(u))
        SCANS[n]["uid"] = full
        if "title" not in SCANS[n]:
            d = json.loads(urllib.request.urlopen(urllib.request.Request("https://api.sketchfab.com/v3/models/" + full, headers=UA), timeout=60).read())
            SCANS[n].update(title=d["name"], maker=d["user"]["displayName"], licence=(d.get("license") or {}).get("label"), page="https://sketchfab.com/3d-models/" + full)
        with open(p, "wb") as f:
            f.write(urllib.request.urlopen(urllib.request.Request(HF + op[full], headers=UA), timeout=900).read())
        print(n, SCANS[n], os.path.getsize(p) // 1000, "kB", flush=True)
        json.dump(SCANS, open(os.path.join(HERE, "scans.json"), "w"), indent=1, ensure_ascii=False)


def get(name, path=None):
    """[(P (n,3) Z up, F, uv (V up), colour image or None, normal image or None)] per primitive, all nodes applied"""
    b = open(path or os.path.join(C, name + ".glb"), "rb").read()
    n = struct.unpack("<I", b[12:16])[0]; d = json.loads(b[20:20 + n]); base = 28 + n

    def acc(i):
        a = d["accessors"][i]; v = d["bufferViews"][a["bufferView"]]
        t = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]; k = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4)[a["type"]]
        o = base + v.get("byteOffset", 0) + a.get("byteOffset", 0); w = np.dtype(t).itemsize * k; s = v.get("byteStride") or w
        r = np.frombuffer(b, "u1", s * (a["count"] - 1) + w, o)
        r = np.lib.stride_tricks.as_strided(r, (a["count"], w), (s, 1)) if s != w else r.reshape(-1, w)
        return np.frombuffer(np.ascontiguousarray(r).tobytes(), t).reshape(-1, k)

    def pic(ti):
        if ti is None:
            return None
        v = d["bufferViews"][d["images"][d["textures"][ti["index"]]["source"]]["bufferView"]]
        return Image.open(io.BytesIO(b[base + v.get("byteOffset", 0):base + v.get("byteOffset", 0) + v["byteLength"]])).convert("RGB")
    out = []

    def walk(i, M):
        nd = d["nodes"][i]; L = np.eye(4)
        if "matrix" in nd:
            L = np.array(nd["matrix"], float).reshape(4, 4).T
        else:
            x, y, z, w = nd.get("rotation", (0, 0, 0, 1))
            L[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(nd.get("scale", (1, 1, 1)))
            L[:3, 3] = nd.get("translation", (0, 0, 0))
        M = M @ L
        for q in d["meshes"][nd["mesh"]]["primitives"] if "mesh" in nd else ():
            if q.get("mode", 4) != 4:
                continue
            at = q["attributes"]; p = acc(at["POSITION"]) @ M[:3, :3].T + M[:3, 3]
            p = np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)
            uv = acc(at["TEXCOORD_0"]).astype(float) * [1, -1] + [0, 1] if "TEXCOORD_0" in at else np.zeros((len(p), 2))
            m = d["materials"][q["material"]] if "material" in q else {}
            pb = m.get("pbrMetallicRoughness", {}); ct = pb.get("baseColorTexture") or m.get("emissiveTexture") or (m.get("extensions", {}).get("KHR_materials_pbrSpecularGlossiness", {}) or {}).get("diffuseTexture")
            f = acc(q["indices"]).reshape(-1, 3).astype(int) if "indices" in q else np.arange(len(p)).reshape(-1, 3)
            out.append((p, f, uv, pic(ct), pic(m.get("normalTexture")), acc(at["COLOR_0"])[:, :3] if "COLOR_0" in at else None))
        for c in nd.get("children", ()):
            walk(c, M)
    for r in d["scenes"][d.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    return out


if __name__ == "__main__":
    fetch(sys.argv[2:] or list(SCANS))

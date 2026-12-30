"""Takes the soil sheet out of the exported ground tiles: only what grows is left, so a tile has no edge, no floor and no underside; the landscape is the floor.
python3 floorless.py [files]       (last step of run_ground.sh; a file that has none is left alone; pools keep their peat bowl)"""
import glob
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLANTS = os.path.join(HERE, "..", "..", "..", "Data", "Photoreal", "Plants")
FLOORS = {"pl_thatch", "pl_heathfloor", "pl_bogfloor", "pl_moss"}


def refs(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k.endswith("Texture") and isinstance(v, dict) and "index" in v:
                yield v
            yield from refs(v)
    elif isinstance(o, list):
        for v in o:
            yield from refs(v)


def strip(path):
    b = open(path, "rb").read()
    n, = struct.unpack_from("<I", b, 12); J = json.loads(b[20:20 + n]); B = b[28 + n:]
    keep, found = [], False
    for m in J["meshes"]:
        k = [p for p in m["primitives"] if J["materials"][p["material"]]["name"] not in FLOORS]
        found |= len(k) < len(m["primitives"]); m["primitives"] = k; keep += k
    if not found or not keep:
        return 0

    def shrink(name, used):
        order = sorted(used); J[name] = [J[name][i] for i in order]; return {o: k for k, o in enumerate(order)}
    ma = shrink("materials", {p["material"] for p in keep})
    ac = shrink("accessors", {v for p in keep for v in [*p["attributes"].values(), p["indices"]]})
    for p in keep:
        p["material"] = ma[p["material"]]; p["indices"] = ac[p["indices"]]; p["attributes"] = {k: ac[v] for k, v in p["attributes"].items()}
    vi = shrink("bufferViews", {a["bufferView"] for a in J["accessors"]}); out, at = [], 0
    for a in J["accessors"]:
        a["bufferView"] = vi[a["bufferView"]]
    for v in J["bufferViews"]:
        o = v.get("byteOffset", 0); q = B[o:o + v["byteLength"]]; q += b"\0" * (-len(q) % 4); v["byteOffset"] = at; out.append(q); at += len(q)
    if "textures" in J:
        R = list(refs(J["materials"])); tx = shrink("textures", {r["index"] for r in R})
        for r in R:
            r["index"] = tx[r["index"]]
        im = shrink("images", {t["source"] for t in J["textures"]})
        for t in J["textures"]:
            t["source"] = im[t["source"]]
    B = b"".join(out); J["buffers"] = [dict(byteLength=len(B))]
    j = json.dumps(J, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
    with open(path + ".new", "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(j) + len(B)) + struct.pack("<I4s", len(j), b"JSON") + j + struct.pack("<I4s", len(B), b"BIN\0") + B)
    os.replace(path + ".new", path)
    return 1


if __name__ == "__main__":
    fs = sys.argv[1:] or [f for n in "12" for f in glob.glob(os.path.join(PLANTS, f"PL_*_{n}m_*.glb"))]              # the square tiles only: cushions and domes stand on their own mound
    print("floors taken out of", sum(strip(f) for f in fs), "of", len(fs), "files")

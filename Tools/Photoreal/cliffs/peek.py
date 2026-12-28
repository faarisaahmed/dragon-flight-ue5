"""peek.py file.glb out.png eye tgt [fov]: quick coloured picture of an exported piece (reads the glb itself)."""
import io, json, struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
import lib, quick
Image.MAX_IMAGE_PIXELS = None


def read(path):
    b = open(path, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    g = json.loads(b[20:20 + n])
    d = b[20 + n + 8:]
    def acc(i):
        a = g["accessors"][i]; v = g["bufferViews"][a["bufferView"]]
        t = {5126: "f4", 5125: "u4", 5121: "u1"}[a["componentType"]]; k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        return np.frombuffer(d, t, a["count"] * k, v["byteOffset"]).reshape(-1, k)
    def img(i):
        v = g["bufferViews"][g["images"][i]["bufferView"]]
        return Image.open(io.BytesIO(d[v["byteOffset"]:v["byteOffset"] + v["byteLength"]]))
    return g, acc, img


def soup(path):
    g, acc, img = read(path)
    Ps, Fs, Cs, k = [], [], [], 0
    cache = {}
    for m in g["meshes"]:
        for p in m["primitives"]:
            P = acc(p["attributes"]["POSITION"]); P = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)
            F = acc(p["indices"]).reshape(-1, 3).astype("i8"); uv = acc(p["attributes"]["TEXCOORD_0"])
            t = g["textures"][g["materials"][p["material"]]["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]
            if t not in cache:
                im = img(t); im.draft("RGB", (2048, 2048)); im = im.convert("RGB")
                if im.size[0] > 2048: im = im.resize((2048, 2048), Image.BOX)
                cache[t] = lib.lin(np.asarray(im).astype("f4") / 255)
            a = cache[t]; c = uv[F].mean(1) % 1
            Cs.append(a[(c[:, 1] * a.shape[0]).astype(int), (c[:, 0] * a.shape[1]).astype(int)])
            Ps.append(P); Fs.append(F + k); k += len(P)
    return np.concatenate(Ps), np.concatenate(Fs), np.concatenate(Cs)


if __name__ == "__main__":
    P, F, C = soup(sys.argv[1])
    quick.picture(sys.argv[2], P, F, eval(sys.argv[3]), eval(sys.argv[4]), fov=float(sys.argv[5]) if len(sys.argv) > 5 else 40, col=C)

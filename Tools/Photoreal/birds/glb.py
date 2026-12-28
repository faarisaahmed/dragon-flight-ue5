"""Workshop mesh (npz) -> static binary glTF, without Blender. Same axes as Blender's exporter: (x, y, z) -> (x, z, -y), metres.

    python3 glb.py <npz> <out.glb> [--size 2048] [--cut 0.4]
"""
import json
import os
import struct
import sys

import cv2
import numpy as np


def write(npz, out, size=None, cut=0.4, name=None, quality=93):
    z = np.load(npz)
    meta = json.loads(str(z["meta"]))
    v, n, uv, f, mi = (z[k] for k in ("v", "n", "uv", "f", "m"))
    ax = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype("<f4")  # noqa: E731
    v, n = ax(v), ax(n)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    uv = np.stack([uv[:, 0], 1 - uv[:, 1]], 1).astype("<f4")
    blob, views, acc = bytearray(), [], []

    def view(b, target=None):
        while len(blob) % 4:
            blob.append(0)
        views.append(dict(buffer=0, byteOffset=len(blob), byteLength=len(b), **({"target": target} if target else {})))
        blob.extend(b)
        return len(views) - 1

    def accessor(a, typ, comp, target, mm=False):
        d = dict(bufferView=view(a.tobytes(), target), componentType=comp, count=len(a), type=typ)
        if mm:
            d["min"], d["max"] = a.min(0).tolist(), a.max(0).tolist()
        acc.append(d)
        return len(acc) - 1
    images, textures, mats, prims = [], [], [], []

    def image(path, kind):
        im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if kind == "rgba" and im.shape[2] == 3:
            kind = "rgb"
        if size and im.shape[0] > size:
            if kind == "rgba":
                a = im[..., 3:4].astype(np.float32) / 255
                c = cv2.resize(im[..., :3], (size, size), interpolation=cv2.INTER_AREA)
                al = cv2.resize(im[..., 3], (size, size), interpolation=cv2.INTER_AREA).astype(np.float32)
                del a
                im = np.dstack([c, np.clip(al * 1.15, 0, 255).astype(np.uint8)])       # keep thin barbs above the cut
            else:
                im = cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA)
        if kind == "rgba" and im.shape[2] == 4 and im[..., 3].min() > 250:
            im, kind = im[..., :3], "rgb"
        if kind == "rgba":
            ok, b = cv2.imencode(".png", im, [cv2.IMWRITE_PNG_COMPRESSION, 6])
        else:
            ok, b = cv2.imencode(".jpg", im[..., :3], [cv2.IMWRITE_JPEG_QUALITY, 95 if kind == "n" else quality, cv2.IMWRITE_JPEG_SAMPLING_FACTOR,
                                                        cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
        images.append(dict(name=os.path.basename(path)[:-4], mimeType="image/png" if kind == "rgba" else "image/jpeg", bufferView=view(b.tobytes())))
        textures.append(dict(source=len(images) - 1, sampler=0))
        return len(textures) - 1, kind
    at = dict(POSITION=accessor(v, "VEC3", 5126, 34962, True), NORMAL=accessor(n, "VEC3", 5126, 34962), TEXCOORD_0=accessor(uv, "VEC2", 5126, 34962))
    for i, (m, t) in enumerate(zip(meta["mats"], meta["tex"])):
        if not (mi == i).any():                                                 # a wing cut from a bird has no use for the head's material
            continue
        c, k = image(t + "_BaseColor.png", "rgba")
        o, nn = image(t + "_ORM.png", "orm")[0], image(t + "_Normal.png", "n")[0]
        d = dict(name=m, doubleSided=True, pbrMetallicRoughness=dict(baseColorTexture=dict(index=c), metallicRoughnessTexture=dict(index=o), metallicFactor=1.0, roughnessFactor=1.0),
                 normalTexture=dict(index=nn), occlusionTexture=dict(index=o))
        if k == "rgba":
            d.update(alphaMode="MASK", alphaCutoff=cut)
        mats.append(d)
        prims.append(dict(attributes=at, indices=accessor(f[mi == i].astype("<u4").ravel(), "SCALAR", 5125, 34963), material=len(mats) - 1))
    name = name or os.path.splitext(os.path.basename(out))[0]
    g = dict(asset=dict(version="2.0", generator="bird workshop"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, name=name)], meshes=[dict(name=name, primitives=prims)],
             materials=mats, textures=textures, images=images, samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)], accessors=acc, bufferViews=views,
             buffers=[dict(byteLength=len(blob) + (-len(blob) % 4))])
    blob.extend(b"\0" * (-len(blob) % 4))
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as fh:
        fh.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
    print("[glb]", out, len(f), "tris", round(os.path.getsize(out) / 1e6, 1), "MB", flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    k = {}
    if "--size" in a:
        i = a.index("--size")
        k["size"] = int(a[i + 1])
        del a[i:i + 2]
    if "--cut" in a:
        i = a.index("--cut")
        k["cut"] = float(a[i + 1])
        del a[i:i + 2]
    write(a[0], a[1], **k)

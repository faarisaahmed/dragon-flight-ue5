"""Quick look (no Blender): python3 peek.py prep_dir out.jpg x,z,height,heading,pitch[,fov] ...  needs prep.py's folder"""
import ctypes
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import common as C

lib = ctypes.CDLL(os.path.join(C.CACHE, "peek.dylib"))
P = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_float))  # noqa: E731
KEY = dict(Rock="Basalt", Scree="Scree", Grass="Grass", Heath="Heath", Bog="Mud", Forest="Forest", Sand="Sand", Shingle="Shingle", Boulder="Boulder", Snow="Snow", Peat="Peat")
d, out = sys.argv[1:3]
M = json.load(open(os.path.join(d, "meta.json")))
gd = next(p for p in (os.environ.get("GOUT", ""), C.GROUND) if p and os.path.exists(os.path.join(p, "layers.json")))
J = json.load(open(os.path.join(gd, "layers.json")))
m = M["near"]
H = np.load(os.path.join(d, "near.npy")).astype(np.float32)
W = {}
for q in range(0, len(M["names"]), 3):
    a = np.asarray(Image.open(os.path.join(d, f"near_w{q // 3}.png")), np.float32) / 255
    for k, nm in enumerate(M["names"][q:q + 3]):
        W[nm] = a[..., k]
n = a.shape[0]
rng = np.random.default_rng(1)
fine = ndimage.zoom(rng.standard_normal((n // 4, n // 4)).astype(np.float32), 4, order=1)[:n, :n] * 0.12 + rng.standard_normal((n, n)).astype(np.float32) * 0.10
g = np.clip(W["green"] + fine * 0.6, 0, 1)[..., None]
A = np.zeros((n, n, 3), np.float32)
for k, key in KEY.items():
    c = np.array(J[key]["mean_linear"], np.float32) * (1 + fine[..., None] * 0.9)
    if k in ("Grass", "Heath", "Bog"):
        c = c * (np.array([1.28, 1.00, 0.86]) * (1 - g) + np.array([0.84, 1.08, 0.80]) * g)
    A += (c * W[k][..., None]).astype(np.float32)
A *= (1 - 0.25 * W["wet"])[..., None]
ao = np.clip(1 - 0.035 * (ndimage.gaussian_filter(H, 5) - H) , 0.45, 1.15).astype(np.float32).copy()
az, el = np.radians(float(os.environ.get("AZ", 235))), np.radians(float(os.environ.get("EL", 32)))
sun = np.array([np.sin(az) * np.cos(el), np.sin(el), -np.cos(az) * np.cos(el)], np.float32)
ims = []
w, h = 1280, 720
for v in sys.argv[3:]:
    x, z, y, hd, pt, *fv = map(float, v.split(","))
    o = np.zeros((h, w, 3), np.float32)
    f = ctypes.c_float
    lib.peek(P(H), H.shape[0], H.shape[1], f(m["cell"]), P(A), n, P(ao), f(x - m["x0"]), f(z - m["z0"]), f(y), f(np.radians(hd)), f(np.radians(pt)), f(np.radians(fv[0] if fv else 62)), P(sun), w, h, f(26000), P(o))
    o = o * 0.85
    o = (o * (2.51 * o + 0.03)) / (o * (2.43 * o + 0.59) + 0.14)
    ims.append(np.clip(np.clip(o, 0, 1) ** (1 / 2.2) * 255, 0, 255).astype(np.uint8))
k = 2 if len(ims) > 1 else 1
while len(ims) % k:
    ims.append(np.zeros_like(ims[0]))
Image.fromarray(np.concatenate([np.concatenate(ims[i:i + k], 1) for i in range(0, len(ims), k)], 0)).save(out, quality=88)

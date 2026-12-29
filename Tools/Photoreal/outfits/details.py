"""The tiling thread-scale detail maps for the game: at 16-20 px/cm the person's 4K atlas holds folds, dirt and tone, but no single thread. These small
maps are laid over it by the second UV set ("metric": metres on the cloth) and chosen per face by the vertex colour "detail".

  .../venv/bin/python Tools/Photoreal/outfits/details.py
Writes People/parts/textures/OD_<Wadmal|Linen|Hide>_{Normal,Tone}.png, 1024 each: Normal is OpenGL (+Y), Tone is a neutral multiplier
(R = colour, 0.5 = unchanged, sRGB off; G = roughness, 0.5 = unchanged).
"""
import json
import os

import numpy as np
from PIL import Image

import cloths as M
from body import ROOT

OUT = os.path.join(ROOT, "Data", "Photoreal", "People", "parts", "textures")
N = 1024


def write(name, h, tone, size, amp=1.0):
    px = size / N
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * px) * amp
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * px) * amp           # rows run downwards in the picture
    n = np.stack([-gx, gy, np.ones_like(h)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    Image.fromarray((n * 127.5 + 128).clip(0, 255).astype(np.uint8)).save(os.path.join(OUT, f"OD_{name}_Normal.png"), compress_level=9)
    t = tone / tone.mean()
    lo = M.gaussian_filter(t, 90, mode="wrap"); t = t / lo
    cav = (h - h.mean()) / max(h.std(), 1e-9)
    im = np.stack([t * 0.5, 0.5 - 0.035 * np.clip(cav, -2, 2), 0 * t + 0.5], -1)
    Image.fromarray((im * 255 + 0.5).clip(0, 255).astype(np.uint8)).save(os.path.join(OUT, f"OD_{name}_Tone.png"), compress_level=9)
    return dict(normal=f"OD_{name}_Normal.png", tone=f"OD_{name}_Tone.png", tile_metres=round(float(size), 4))


rep = {}
for name, src in (("Wadmal", "wadmal"), ("Linen", "linen")):
    c, h, _, sz = M.tile(src, 0.0 + np.load(os.path.join(M.CACHE, "tiles", src + ".npz"))["size"][0] / N)
    rep[name] = write(name, h, c.mean(-1), sz[0])
S = 0.25
u, v = np.meshgrid((np.arange(N) + 0.5) / N * S, (np.arange(N) + 0.5) / N * S)
C, H, sz = M.scan("hide", S / N)
k = int(round(sz[0] / S * N)); C, H = C[:N, :N], H[:N, :N]
w = np.clip(np.minimum(np.arange(N), N - 1 - np.arange(N)) / 90.0, 0, 1); w = np.minimum(w[:, None], w[None])      # crossfaded with itself shifted by half, so it tiles
mix = lambda a: a * w + np.roll(a, (N // 2, N // 2), (0, 1)) * (1 - w)
rep["Hide"] = write("Hide", mix(H), mix(C.mean(-1)), S, 0.9)
json.dump(rep, open(os.path.join(M.CACHE, "geo", "details.json"), "w"))
print(rep)

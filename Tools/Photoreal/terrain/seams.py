"""Do the ground layers tile?  Step across the wrap edge against the steps inside the picture (1.0 = the same)."""
import os, sys
import numpy as np
from PIL import Image
import common as C
Image.MAX_IMAGE_PIXELS = None
G = os.path.join(C.ROOT, "Data", "Photoreal", "Ground")
for k in sorted(os.listdir(G)):
    d = os.path.join(G, k)
    if not os.path.isdir(d) or len(os.listdir(d)) < 4:
        continue
    r = []
    for t in ("diff.jpg", "nor_gl.jpg", "arm.jpg", "disp.png"):
        im = Image.open(os.path.join(d, f"T_{k}_{t}")); a = np.asarray(im).astype(np.float32)
        if a.ndim == 2: a = a[..., None]
        ex, ey = np.abs(a[:, 0] - a[:, -1]).mean() / np.abs(np.diff(a[:, 1000:1040], axis=1)).mean(), np.abs(a[0] - a[-1]).mean() / np.abs(np.diff(a[1000:1040], axis=0)).mean()
        r.append(f"{t[:4]} {im.size[0]} {im.mode} x{ex:.2f} y{ey:.2f}")
    print(f"{k:9s}", " | ".join(r))

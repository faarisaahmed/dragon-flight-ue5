"""Light check (no Blender): the draped, weighted garments and kit in frames of the game's clips.

  .../venv/bin/python Tools/Photoreal/outfits/motion.py <id> out.png [clip:frame ...]
Prints for every clip the share of body points that stick out through the clothes.
"""
import json
import os
import sys

import numpy as np

np.seterr(all="ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from body import CACHE, Body, lbs, vnormals  # noqa: E402
from rast import look  # noqa: E402

av = [a for a in sys.argv[1:] if a != "--high"]
cid, out = av[:2]
fr = av[2:] or ["idle:0", "walk:8", "walk:20", "run:5", "run:14", "sit:0", "net_throw:20", "creep:10", "cower:20", "fall_back:25"]
B = Body(cid)
q = np.load(os.path.join(CACHE, "geo", cid + "_low.npz")) if "--high" not in sys.argv else dict(x=0, F=0, W=np.ones((1, 4)), part=0)
meta = json.loads(str(np.load(os.path.join(CACHE, "geo", cid + ".npz"))["meta"]))
x, F, W, part = q["x"], q["F"], q["W"].astype(float), q["part"]
if "--high" in sys.argv:                # straight from the pattern stage, before the meshes are thinned
    z = np.load(os.path.join(CACHE, "geo", cid + ".npz"))
    o = np.cumsum([0] + [len(z[f"{i}.x"]) for i in range(len(meta))])
    fs = [z[f"{i}.F"][m["ref"]:] + o[i] for i, m in enumerate(meta)]
    x, F, W = np.vstack([z[f"{i}.x"] for i in range(len(meta))]), np.vstack(fs), np.vstack([z[f"{i}.W"] for i in range(len(meta))]).astype(float)
    part = np.repeat(np.arange(len(meta)), [len(f) for f in fs])
# skin the joiner deletes under clothes
dom = np.array(B.bones)[B.W.argmax(1)]
if any(m["name"] == "hose" for m in meta):
    dom = np.array([d.replace("calf", "thigh") for d in dom])        # hose covers the shins
gone = np.array([d.startswith(("pelvis", "spine", "thigh", "upperarm", "foot", "ball", "clavicle")) for d in dom])
skin = B.tri[~gone[B.tri].all(1)]
vp = 0
i4 = np.argsort(-W, 1)[:, :4]; w4 = np.take_along_axis(W, i4, 1); W = np.zeros_like(W); np.put_along_axis(W, i4, w4 / w4.sum(1, keepdims=True), 1)
C = np.array([np.clip(np.array(m["col"]) * 1.15 + 0.05, 0, 1) for m in meta])
vp = np.zeros(len(x), int); vp[F.ravel()] = np.repeat(part, 3)
ims = []
from PIL import Image
for f in fr:
    c, _, k = f.partition(":")
    S = B.skinmats(B.clip_loc(c, int(k or 0)))
    sk = {k: (q[f"sh_{k}"] if "sh_" + k in getattr(q, "files", q) else 0) for k in ("sit", "cower", "kneel_tend")}.get(c, 0)
    P, X = lbs(S, B.W, B.co), lbs(S, W, x + sk)
    cen = 0.5 * (P.min(0) + P.max(0))
    p = os.path.join(CACHE, "_m.png")
    look([(P, skin, np.tile([0.95, 0.35, 0.75], (len(P), 1))), (X, F, C[vp])], p, views=(-35, 145), cen=cen, span=2.0, size=(420, 560))
    ims.append(Image.open(p).convert("RGB"))
n = 5
w, h = ims[0].size
s = Image.new("RGB", (n * w // 1, (len(ims) + n - 1) // n * h))
for i, im in enumerate(ims):
    s.paste(im, (i % n * w, i // n * h))
s.save(out)
print(out, s.size)

"""Quick look without the render queue: the pieces of <id>_c.npz (or _g) in flat colours per garment, backs of cloth in stripes of black.
  <venv python> peek.py <id> out.png <where> <span m> <az,az..> [clip:frame] [el] [c|g]     where as in view.py (head bust chest waist feet hand_l full arm_l arm_r)"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
from body import Body  # noqa: E402
from rast import raster  # noqa: E402
from seen import pose4, sparse  # noqa: E402

np.seterr(all="ignore")
cid, out, where, span, az = C.full(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4]), [float(v) for v in sys.argv[5].split(",")]
clip, _, f = (sys.argv[6] if len(sys.argv) > 6 else "idle:0").partition(":"); el = float(sys.argv[7]) if len(sys.argv) > 7 else 5
B = Body(cid)
if len(sys.argv) > 8 and sys.argv[8] == "g":
    import cull
    P = cull.load(cid)[0]
elif len(sys.argv) > 8 and sys.argv[8].startswith("m"):                                           # a level of detail after mend
    import cull
    P = cull.load(cid, int(sys.argv[8][1:] or 0))[0]
elif len(sys.argv) > 8 and sys.argv[8] in ("hi", "low"):                                                    # the outfit artist's full or thinned mesh
    G = os.path.join(C.ROOT, "Data/Photoreal/_cache/outfits/geo", cid); z = np.load(G + ".npz"); me = json.loads(str(z["meta"]))
    if sys.argv[8] == "hi":
        fs = [z[f"{i}.F"][m["ref"]:] for i, m in enumerate(me)]; o = np.cumsum([0] + [len(z[f"{i}.x"]) for i in range(len(me))])
        P = {"outfit": dict(x=np.vstack([z[f"{i}.x"] for i in range(len(me))]), F=np.vstack([f_ + k for f_, k in zip(fs, o)]), W=np.vstack([z[f"{i}.W"] for i in range(len(me))]), part=np.repeat(np.arange(len(me)), [len(f_) for f_ in fs]), parts=json.dumps([m["name"] for m in me]))}
    else:
        z = np.load(G + "_low.npz"); k = ~z["drop"]; P = {"outfit": dict(x=z["x"], F=z["F"][k], W=z["W"], part=z["part"][k], parts=json.dumps([m["name"] for m in me]))}
else:
    P = np.load(os.path.join(C.CACHE, cid + "_c.npz"), allow_pickle=True)["P"].item()
S = B.skinmats(B.clip_loc(clip, int(f or 0))) if clip != "bind" else np.tile(np.eye(4), (len(B.bones), 1, 1))
rng = np.random.default_rng(5)
X, F, Col, off, leg = [], [], [], 0, {}
FIX = dict(body=(.95, .6, .5), hair=(.35, .2, .1), beard=(.4, .25, .1), eyes=(1, 1, 1), mouth=(1, 0, 1), brows=(.2, .1, 0), lashes=(.1, .1, .1))
for n, p in P.items():
    x = p["x"].astype(float) + (p[clip] if clip in p else 0)
    i, w = sparse(p["W"].astype(float)); X.append(pose4(S, i, w, x)); F.append(p["F"] + off); off += len(x)
    if n == "outfit":
        ps = json.loads(str(p["parts"])); c = np.array([rng.uniform(.25, 1, 3) for _ in ps]); Col.append(c[p["part"]]); leg.update({ps[k]: c[k] for k in np.unique(p["part"])})
    else:
        Col.append(np.tile(FIX[n], (len(p["F"]), 1)))
X, F, Col = np.vstack(X), np.vstack(F).astype(np.int64), np.vstack(Col)
M = B.world(B.clip_loc(clip, int(f or 0)) if clip != "bind" else B.loc)[:, :3, 3]; Pt = lambda b: M[B.bi[b]]
T = dict(head=lambda: Pt("head") + [0, -.02, .05], bust=lambda: Pt("neck_01") + [0, -.02, 0], chest=lambda: .5 * (Pt("spine_03") + Pt("neck_01")), waist=lambda: Pt("pelvis") + [0, 0, .06], full=lambda: np.array([Pt("pelvis")[0], Pt("pelvis")[1], .9]),
         feet=lambda: .5 * (Pt("foot_l") + Pt("foot_r")) + [0, 0, .1], hand_l=lambda: Pt("hand_l"), hand_r=lambda: Pt("hand_r"), arm_l=lambda: Pt("upperarm_l"), arm_r=lambda: Pt("upperarm_r"), elbow_l=lambda: Pt("lowerarm_l"), elbow_r=lambda: Pt("lowerarm_r"))
c = T[where]() if where in T else np.array([float(v) for v in where.split(",")])
W = H = 760; k = W / span; n = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
ims, vis = [], set()
near = (np.linalg.norm(X - c, axis=1) < span * 1.5)[F].any(1); ids = np.nonzero(near)[0]
for a_ in az:
    a, e = np.radians(a_), np.radians(el)
    d = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)]); r = np.array([np.cos(a), np.sin(a), 0.]); u = np.cross(d, r); q = X - c
    t, ba, _ = raster(np.stack([W / 2 + q @ r * k, H / 2 - q @ u * k, -(q @ d)], 1), F[ids], H, W)
    m = t >= 0; im = np.full((H, W, 3), .55); i = ids[t[m]]; s = n[i] @ d; l = d * .6 + r * -.5 + np.array([0, 0, .6]); l /= np.linalg.norm(l)
    sh = .35 + .65 * np.abs(n[i] @ l); im[m] = Col[i] * sh[:, None] * np.where(s > 0, 1, .28)[:, None]
    ims.append((np.clip(im, 0, 1) ** (1 / 1.6) * 255).astype(np.uint8)); vis |= {tuple(v) for v in Col[np.unique(i)]}
im = Image.fromarray(np.concatenate(ims, 1)); dr = ImageDraw.Draw(im); y = 4
for nme, cc in leg.items():
    if tuple(cc) in vis:
        dr.rectangle([4, y, 16, y + 11], fill=tuple(int(255 * v ** .62) for v in cc)); dr.text((20, y), nme, fill=(255, 255, 255)); y += 13
im.save(out)

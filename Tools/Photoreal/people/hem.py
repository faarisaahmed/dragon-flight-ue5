"""New bone weights for the front of a woman's skirt and apron near the hem (2 January): in the walk the strip between the shins was torn, because the cloth changed from one leg to the other within
a hand's breadth and its last part turned with the foot, so that it folded through itself. Here it changes over more widely below the knee and follows the shin more than the foot.
Only the shares of left and right thigh, calf and foot are dealt out anew; cut, faces, maps and the other bones stay. The pose shapes are written again for the new weights, so that seated, cowering and
kneeling the cloth lies where settle.py laid it.

  <C.PY> hem.py <id> <in _c.npz> <out _c.npz>           (then export.py and skirt_check.py)"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
from body import Body, lbs, unlbs  # noqa: E402
from fold import soft4  # noqa: E402
from poses import POSES  # noqa: E402

ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
# height over the knee: half the width in which left passes into right, in front and behind; foot: share of the foot's part that stays; top: where the change begins (over the knee)
SET = dict(front=((-0.45, 0.07), (-0.04, 0.07), (0.10, 0.12), (0.39, 0.15)), back=((-0.45, 0.20), (-0.20, 0.18), (-0.04, 0.11), (0.10, 0.168), (0.39, 0.21)), foot=0.6, top=(0.12, 0.02), over=(0.025, -0.015), much=0.45)      # much: how far from the old weights to the new; the whole way the knee comes through the front in walk and run


def again(B, o, q=SET, names=("kirtle", "apron")):
    n = [k["name"] if isinstance(k, dict) else k for k in json.loads(str(o["parts"]))]; v = np.unique(o["F"][np.isin(o["part"], [i for i, k in enumerate(n) if k in names])]); W = o["W"].astype(float); y = lbs(B.skinmats(B.clip_loc("idle_f", 0)), W, o["x"].astype(float))[v]; kz = B.H("calf_l")[2]; left = np.sign(B.H("calf_l")[0])
    I = {(b, s): B.bi[f"{b}_{s}"] for b in ("thigh", "calf", "foot", "ball") for s in "lr"}; z = y[:, 2] - kz; bk = ss((y[:, 1] + 0.02) / 0.12); w = W[v].copy(); k = ss((q["top"][0] - z) / (q["top"][0] - q["top"][1]))
    b = np.interp(z, *zip(*q["front"])) * (1 - bk) + np.interp(z, *zip(*q["back"])) * bk; l = ss((y[:, 0] * left - q["over"][0] * (1 - bk) - q["over"][1] * bk + b) / (2 * b)); T = w.copy(); tot = {c: w[:, I[c, "l"]] + w[:, I[c, "r"]] for c in ("thigh", "calf", "foot", "ball")}
    ft = tot["foot"] + tot["ball"]; tot["calf"] = tot["calf"] + ft * (1 - q["foot"]); tot["foot"] = ft * q["foot"]; tot["ball"] = 0 * ft
    for c in tot:
        T[:, I[c, "l"]] = tot[c] * l; T[:, I[c, "r"]] = tot[c] * (1 - l)
    o = dict(o); W2 = W.copy(); k = (k * q['much'])[:, None]; W2[v] = soft4(w * (1 - k) + T * k); o["W"] = W2.astype(o["W"].dtype); x = o["x"].astype(float); m = np.abs(W2 - W).max(1) > 1e-4
    for c, f in POSES.items():
        if c in o:
            S = B.skinmats(B.clip_loc(c, f)); d = o[c].astype(float).copy(); n = unlbs(S, W2[m], lbs(S, W[m], x[m] + d[m])) - x[m]; far = np.linalg.norm(n, axis=1); n *= np.minimum(1, 0.5 / np.maximum(far, 1e-9))[:, None]; d[m] = n; o[c] = d.astype(o[c].dtype)
    return o


if __name__ == "__main__":
    cid, a, b = sys.argv[1:4]; z = np.load(a, allow_pickle=True); P = z["P"].item(); B = Body(cid); q = dict(SET, **eval(os.environ.get("HEM", "{}")))
    for k in ("outfit", "outfit1", "outfit2"):
        P[k] = again(B, P[k], q)
    np.savez_compressed(b, **{k: z[k] for k in z.files if k != "P"}, P=np.array(P, dtype=object)); print("[hem]", cid, "done")

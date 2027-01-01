"""Skirt against legs in EVERY frame of the clips, before and after: what of the stockings shows that the skirt should hide, and how much of the skirt's inside.

  bl.py --cmd <C.PY> Tools/Photoreal/people/skirt_check.py <old _c.npz> <new _c.npz> <id> <out.json>
The pose shapes of settle.py are taken along as poses.py drives them; 'bones' for the old file is the new one without them; 'game|' before a file: with the game's clips, without those of stance.py. For the men it is the coat or tunic.
cm2 as seen level from front, left, back and right: 'leg' = stocking more than 30 cm over the ground when she stands (worst frame, mean over the clip), 'shin' = all of the
stocking (mean), 'inside' = the skirt seen from within (mean), 'stretch' = 99th percentile of the edges' length against idle (worst frame)."""
import json
import multiprocessing as mp
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import body as BODY  # noqa: E402
from body import Body, clips, lbs  # noqa: E402
from poses import share  # noqa: E402
from rast import raster  # noqa: E402

np.seterr(all="ignore")
CLIPS = ("idle_f", "walk_f", "run_f", "walk", "run", "creep", "cower", "kneel_tend", "fall_back", "rope_haul", "sit", "call_wave", "carry")


def load(p):
    p = p.split("|")[-1]; o = np.load(p, allow_pickle=True)["P"].item()["outfit"]; n = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(o["parts"]))]; i = lambda *w: np.isin(o["part"], [k for k, q in enumerate(n) if q in w])
    return o["x"].astype(float), o["W"].astype(float), o["F"][i("kirtle", "apron", "coat", "tunic")].astype(np.int64), o["F"][i("breeks")].astype(np.int64), {c: o[c].astype(float) for c in ("sit", "cower", "kneel_tend") if c in o}


def one(a):
    p, cid, clip = a; BODY._CL = BODY.Clips(BODY.raw()) if p.startswith("game|") else {}          # game|file: played with the game's own clips, not with those of stance.py
    x, W, K, L, sh = load(p); B = Body(cid); sh = {} if p.startswith("bones|") else sh; T = lbs(B.skinmats(B.clip_loc("idle_f", 0)), W, x); e = np.unique(np.sort(np.concatenate([K[:, [0, 1]], K[:, [1, 2]], K[:, [2, 0]]]), 1), axis=0); e = e[(T[e][:, :, 2] < 0.88).all(1)]; l0 = np.linalg.norm(T[e[:, 0]] - T[e[:, 1]], axis=1); e, l0 = e[l0 > 0.004], l0[l0 > 0.004]
    F = np.vstack([K, L]); leg = np.arange(len(F)) >= len(K); hi = leg & (x[F][:, :, 2].min(1) > 0.30); low = ~leg & (T[F][:, :, 2].max(1) < 0.88); k = 180.0; r = []
    for f in range(len(clips()[clip])):
        S = B.skinmats(B.clip_loc(clip, f)); g = share(B.bi, S) if sh else {}; X = lbs(S, W, x + sum(g.get(k_, 0) * v_ for k_, v_ in sh.items())); N = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]); c = np.r_[X[np.unique(K)].mean(0)[:2], 0.6]; q = X - c; v = []
        for az in (0, 90, 180, 270):
            s, el = np.radians(az), 0.09; d = np.array([np.sin(s) * np.cos(el), -np.cos(s) * np.cos(el), np.sin(el)]); u = np.array([np.cos(s), np.sin(s), 0]); t = raster(np.stack([200 + q @ u * k, 160 - q @ np.cross(d, u) * k, -(q @ d)], 1), F, 320, 400)[0]; t = t[t >= 0]; v.append([hi[t].sum(), leg[t].sum(), (low[t] & (N[t] @ d < 0)).sum()])
        r.append([*(np.array(v) * (100 / k) ** 2).T, np.percentile(np.linalg.norm(X[e[:, 0]] - X[e[:, 1]], axis=1) / l0, 99)])
    h = np.array([q[0] for q in r]); s = np.array([q[1] for q in r]); n = np.array([q[2] for q in r])
    return clip, dict(frames=len(r), leg_worst=round(float(h.max()), 1), leg_mean=round(float(h.mean()), 1), leg_mean_front_left_back_right=h.mean(0).round(1).tolist(), shin_mean=round(float(s.mean()), 1), inside_mean=round(float(n.mean()), 1), stretch=round(float(max(q[3] for q in r)), 2))


if __name__ == "__main__":
    old, new, cid, out = sys.argv[1:5]; old = "bones|" + new if old == "bones" else old; J = json.load(open(out)) if os.path.exists(out) else {}; J[cid] = {}
    with mp.get_context("fork").Pool(4) as pool:
        for k, p in (("before", old), ("after", new)):
            J[cid][k] = dict(pool.map(one, [(p, cid, c) for c in CLIPS], chunksize=1))
    json.dump(J, open(out, "w"), indent=1)
    for c in CLIPS:
        a, b = J[cid]["before"][c], J[cid]["after"][c]; print(f"{c:11s} " + "  ".join(f"{k} {a[k]} -> {b[k]}" for k in ("leg_worst", "leg_mean", "shin_mean", "inside_mean", "stretch")))

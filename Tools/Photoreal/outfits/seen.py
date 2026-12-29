"""What is ever seen, and what pushes through: every garment is drawn (ids and depths) from ten sides in the clips' frames.

A pixel is a poke when an under layer is the nearest thing there while the outside of the layer that is worn over it lies less than 3 cm
behind. scan(...) returns per triangle how often it was properly seen and how often it poked, and the poked area per clip in cm2 (the mean
over the ten sides).
"""
import numpy as np

from body import lbs
from rast import raster

FR = [("idle", 0), ("idle", 120), ("walk", 0), ("walk", 11), ("walk", 22), ("walk", 33), ("walk", 45), ("walk", 56), ("run", 0), ("run", 7), ("run", 15), ("run", 22), ("run", 30), ("run", 37), ("creep", 5), ("creep", 30), ("creep", 55),
      ("net_throw", 15), ("net_throw", 35), ("net_throw", 55), ("fall_back", 20), ("guard", 40), ("carry", 10), ("rope_haul", 10), ("rope_haul", 30), ("horn_blow", 40), ("sit", 60), ("cower", 60), ("kneel_tend", 20)]
VIEWS = [(a, e) for a, e in ((0, 0), (60, 0), (120, 0), (180, 0), (240, 0), (300, 0), (30, 38), (210, 38), (0, -30), (180, -30))]
RANK = dict(skin=0, breeks=1, shift=1, hose=1, coat=2, tunic=2, kirtle=2, jerkin=3, mail=3, apron=3, sash=4, bandolier=4, cloak=5, cape=5, aventail=6, hood=6)
NOT = ("skin",)


def sparse(W):
    i = np.argsort(-W, 1)[:, :4]
    w = np.take_along_axis(W, i, 1)
    return i, w / w.sum(1, keepdims=True)


def pose4(S, i, w, x):
    M = (S[i][:, :, :3, :] * w[:, :, None, None]).sum(1)
    return np.einsum("nij,nj->ni", M[:, :, :3], x) + M[:, :, 3]


def scan(B, parts, frames=FR, views=VIEWS, res=(420, 760), span=2.05, log=None):
    """parts: list of dict(name, x, F, W, shape)."""
    x = np.vstack([p["x"] for p in parts]); W = np.vstack([p["W"] for p in parts])
    off = np.r_[0, np.cumsum([len(p["x"]) for p in parts])]
    F = np.vstack([p["F"] + o for p, o in zip(parts, off)]).astype(np.int64)
    rank = np.concatenate([np.full(len(p["F"]), RANK.get(p["name"], 9)) for p in parts])
    arm = np.isin(np.array([b.split("_")[0] for b in B.bones])[W[F].sum(1).argmax(1)], ["upperarm", "lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb"])
    idx, w4 = sparse(W)
    seen, poke = np.zeros(len(F), np.int64), np.zeros(len(F), np.int64)
    sets = {k: np.nonzero((rank >= k) & (rank < 9) if k > 2 else rank == 2)[0] for k in (2, 3, 4, 5)}
    sets = {k: v for k, v in sets.items() if len(v)}
    Wp, Hp = res
    area, best = {}, {}
    pair = {}
    for clip, f in frames:
        X = x
        sh = [p.get("shape", {}).get(clip) for p in parts]
        if any(s is not None for s in sh):
            X = x + np.vstack([s if s is not None else np.zeros((len(p["x"]), 3)) for s, p in zip(sh, parts)])
        X = pose4(B.skinmats(B.clip_loc(clip, f)), idx, w4, X)
        c = np.r_[0.5 * (X[:, :2].min(0) + X[:, :2].max(0)), 0.5 * (X[:, 2].min() + X[:, 2].max())]
        k = Hp / max(span, np.ptp(X[:, 2]) * 1.05)
        n = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]])
        tot = 0
        for az, el in views:
            a, e = np.radians(az), np.radians(el)
            d = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])                # towards the eye
            r = np.array([np.cos(a), np.sin(a), 0.0]); u = np.cross(d, r)
            q = X - c
            P = np.stack([Wp / 2 + q @ r * k, Hp / 2 - q @ u * k, -(q @ d)], 1)
            tid, _, zb = raster(P, F, Hp, Wp)
            m = tid >= 0
            bad = np.zeros_like(m)
            face = n @ d > 0
            for s, ids in sets.items():
                t2, _, z2 = raster(P, F[ids], Hp, Wp)
                h = m & (t2 >= 0)
                i1, i2 = tid[h], ids[t2[h]]
                dz = z2[h] - zb[h]
                b = (rank[i1] < s) & (rank[i1] < rank[i2]) & (rank[i1] > 0) & face[i2] & face[i1] & (dz > 0.0002) & (dz < 0.03) & (arm[i1] == arm[i2])
                hh = np.zeros_like(m); hh[h] = b
                for p1, p2 in zip(rank[i1][b], rank[i2][b]):
                    pair[(int(p1), int(p2))] = pair.get((int(p1), int(p2)), 0) + 1
                bad |= hh
            seen += np.bincount(tid[m & ~bad], minlength=len(F)); poke += np.bincount(tid[bad], minlength=len(F))
            tot += bad.sum()
        cm2 = tot / len(views) / (k / 100) ** 2
        area[clip] = max(area.get(clip, 0), round(float(cm2), 2))
    if log:
        print(f"   {log} pushed through, cm2 per side view, worst frame of each clip: {area}   layer pairs (under, over): {pair}", flush=True)
    return seen, poke, area


def unseen(B, parts, keep=3):
    """Per garment the faces to keep: those that are properly seen in some frame and a border of `keep` rings; not what only pokes out."""
    seen, poke, area = scan(B, parts, log="before cutting:")
    o, out = 0, []
    for p in parts:
        n = len(p["F"]); k = poke[o:o + n]; s = seen[o:o + n] > 0.15 * k; o += n      # what pokes out more than it is rightly seen is better gone
        v = np.zeros(len(p["x"]), bool); v[p["F"][s].ravel()] = True
        for _ in range(keep):
            f = v[p["F"]].any(1); v[p["F"][f].ravel()] = True
        out.append(s | (v[p["F"]].all(1) & (k == 0)))
    return out

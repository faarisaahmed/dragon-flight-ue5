"""Shapes for the poses in which skinning alone cannot fold a skirt: the cloth is draped from standing into the pose by the solver, over
the moving body and the ground, and the difference to plain skinning is kept as a morph target (bind space).

seated(cid, D, g, K): adds q["shape"][pose] (n, 3) to every garment and to what hangs on the belt.
"""
import hashlib
import os
import time

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as R
from scipy.spatial.transform import Slerp

from body import CACHE, lbs, lbs_n, unlbs, vnormals
from cloth import Cloth

POSES = {"sit": 60, "cower": 60, "kneel_tend": 20}


def between(a, b, t):
    out = a * (1 - t) + b * t
    for i in range(len(a)):
        q = Slerp([0, 1], R.from_matrix(np.stack([a[i, :3, :3], b[i, :3, :3]])))
        out[i, :3, :3] = q(t).as_matrix()
    return out


def floor(c, half=0.85, d=0.028):
    a = np.arange(-half, half, d)
    x, y = np.meshgrid(a + c[0], a + c[1])
    P = np.stack([x.ravel(), y.ravel(), np.zeros(x.size)], 1)
    return P, np.tile([0, 0, 1.0], (len(P), 1))


def fold(B, D, q, hold, pose, frame, under=(), thick=0.007, bend=2e-5, density=0.5, move=64, rest=46, name="", start=None, mu=0.35, ground=True):
    """q: garment (bind, W, F, uv, uvv). hold (n) bool: goes with the body. under: [(X0 path fn)] extra colliders f -> (P, N).
    Returns the posed positions and a function giving them along the way."""
    t0 = time.time()
    la, lb = B.clip_loc("idle", 0) if start is None else start, B.clip_loc(pose, frame)
    memo = {}

    def S(f):
        t = min(1.0, max(0.0, f / move)); t = t * t * (3 - 2 * t)
        k = round(t, 5)
        if k not in memo:
            if len(memo) > 6:
                memo.clear()
            memo[k] = B.skinmats(between(la, lb, k))
        return memo[k]
    x, W, F = q["bind"], q["W"], q["F"]
    c = Cloth.worn(lbs(S(0), W, x), F, q["uv"], q["uvv"], np.zeros(len(x), int), thick=thick, bend=bend, density=density, h=0.0095, mu=mu, self_t=0.007)
    ids = np.nonzero(hold)[0]
    c.w[ids] = 0
    c.pins = (ids, lambda f: lbs(S(f), W[ids], x[ids]))
    end = B.skinmats(lb)[B.bi["pelvis"]] @ np.r_[B.H("pelvis"), 1]
    G = [floor(np.zeros(2)), floor(0.5 * end[:2] + 0.0)]
    P0 = np.vstack([G[0][0], G[1][0]]); N0 = np.vstack([G[0][1], G[1][1]])
    path = []

    def coll(f):
        s = S(f)
        Ps, Ns = [lbs(s, D.W, D.co), P0], [lbs_n(s, D.W, D.no), N0]
        for u in under:
            p, n = u(f); Ps.append(p); Ns.append(n)
        path.append(c.x.copy())
        return np.vstack(Ps), np.vstack(Ns)
    c.run(move + rest, coll, sub=14, sew_speed=50, damp=0.985, vmax=4.0)
    path.append(c.x.copy())
    X = c.x
    X[:, 2] = np.maximum(X[:, 2], 0.003)
    l = np.linalg.norm(X[c.E[:, 0]] - X[c.E[:, 1]], axis=1) / c.L
    print(f"   {name} folded for {pose}: stretch p50 {np.median(l):.3f} p99 {np.percentile(l, 99):.3f}  v {np.abs(c.v).mean():.3f}  {time.time() - t0:.0f} s", flush=True)
    Fs = F

    def along(f):
        p = path[min(int(f), len(path) - 1)]
        return p, vnormals(p, Fs)
    return X, along


def standing(cid, D, g):
    """The garments were cut and draped over the body at rest; the game's people stand as the idle clip has them. Here the legs and arms go
    there under the cloth, which settles once more: skirt first, then the cloak over it. The new bind shape is what stands right in idle."""
    B, L = D.B, D.B.L
    main = next(n for n in ("coat", "tunic", "kirtle") if n in g)
    m = g[main]
    f = os.path.join(CACHE, "geo", cid + "_stand.npz")
    key = hashlib.md5(b"4" + m["bind"].round(4).tobytes() + (g["cloak"]["bind"].round(4).tobytes() if "cloak" in g else b"") + (b"a1" + g["apron"]["bind"].round(4).tobytes() if "apron" in g else b"")).hexdigest()
    old = np.load(f) if os.path.exists(f) else None
    have = {k: old[k] for k in old.files} if old is not None and str(old["key"]) == key else {}
    S1, a = B.skinmats(B.clip_loc("idle", 0)), B.drape_loc(D.k)
    along = None
    if "main" not in have:
        hold = (m["bind"][:, 2] > L["waist_z"] - 0.024) | (arms(B, m["W"]) > 0.25)
        coat = main == "coat"
        X, along = fold(B, D, m, hold, "idle", 0, start=a, move=36, rest=60, thick=0.010 if coat else 0.0085, bend=7e-5 if coat else 1.6e-5, density=0.9 if coat else 0.45, name=main)
        have["main"] = X.astype("f4")
        if "cloak" in g:
            q = g["cloak"]; fur = cid == "islander_oldman"
            n0 = B.H("neck_01")
            hc = (np.linalg.norm(q["bind"] - n0, axis=1) < 0.12) | ((q["bind"][:, 1] < n0[1] - 0.02) & (np.abs(q["bind"][:, 0]) < 0.07))
            Xc, _ = fold(B, D, q, hc, "idle", 0, under=[along], start=a, move=40, rest=130, mu=0.5, thick=0.013 if fur else 0.008, bend=2.6e-4 if fur else 9e-5, density=2.0 if fur else 0.55, name="cloak")
            have["cloak"] = Xc.astype("f4")
        if "apron" in g:                                          # its own piece of cloth, hung from the belt over the skirt
            q = g["apron"]
            have["apron"] = fold(B, D, q, q["bind"][:, 2] > L["waist_z"] - 0.020, "idle", 0, under=[along], start=a, move=36, rest=90, thick=0.006, bend=3e-5, density=0.5, name="apron")[0].astype("f4")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        np.savez_compressed(f, key=key, **{k: v for k, v in have.items() if k != "key"})
    b0 = m["bind"].copy()
    m["bind"] = unlbs(S1, m["W"], have["main"].astype(float))
    if "cloak" in g:
        g["cloak"]["bind"] = unlbs(S1, g["cloak"]["W"], have["cloak"].astype(float))
    if "apron" in g:
        g["apron"]["bind"] = unlbs(S1, g["apron"]["W"], have["apron"].astype(float))
    t = cKDTree(b0)
    for n in ("jerkin", "mail"):                                 # the skirts of what is worn over it go along
        if n in g:
            d, i = t.query(g[n]["bind"], k=6)
            w = 1 / (d + 0.004); w /= w.sum(1, keepdims=True)
            g[n]["bind"] = g[n]["bind"] + np.einsum("nk,nkd->nd", w, (m["bind"] - b0)[i]) * np.clip((L["waist_z"] - 0.03 - g[n]["bind"][:, 2]) / 0.05, 0, 1)[:, None]


def arms(B, W):
    a = [i for b, i in B.bi.items() if b.startswith(("upperarm", "lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb"))]
    return W[:, a].sum(1)


def seated(cid, D, g, K, poses=POSES):
    B, L = D.B, D.B.L
    main = next(n for n in ("coat", "tunic", "kirtle") if n in g)
    m = g[main]
    f = os.path.join(CACHE, "geo", cid + "_seat.npz")
    key = hashlib.md5(b"5" + m["bind"].round(4).tobytes() + m["W"].round(3).tobytes() + (g["cloak"]["bind"].round(4).tobytes() if "cloak" in g else b"") + (b"a2" + g["apron"]["bind"].round(4).tobytes() if "apron" in g else b"")).hexdigest()
    old = np.load(f) if os.path.exists(f) else None
    have = {k: old[k] for k in old.files} if old is not None and str(old["key"]) == key else {}
    save = {"key": key}
    for q in list(g.values()) + K.parts:
        q["shape"] = {}
    w0 = L["waist_z"] - 0.012
    for pose, frame in poses.items():
        S = B.skinmats(B.clip_loc(pose, frame))
        S0 = B.skinmats(B.clip_loc("idle", 0))
        if f"{pose}.main" in have:
            X = have[f"{pose}.main"].astype(float); Xc = have.get(f"{pose}.cloak"); Xa = have.get(f"{pose}.apron")
        else:
            hold = (m["bind"][:, 2] > w0 - 0.012) | (arms(B, m["W"]) > 0.25)
            X, along = fold(B, D, m, hold, pose, frame, thick=0.010 if main == "coat" else 0.0085, bend=5e-5 if main == "coat" else 1.6e-5, density=0.8 if main == "coat" else 0.45, name=main)
            Xc = Xa = None
            if "apron" in g:
                q = g["apron"]
                Xa, _ = fold(B, D, q, q["bind"][:, 2] > w0 - 0.012, pose, frame, under=[along], thick=0.011, rest=110, bend=3e-5, density=0.5, name="apron")
            if "cloak" in g:
                q = g["cloak"]
                fur = cid == "islander_oldman"
                n0 = B.H("neck_01")
                near = (np.linalg.norm(q["bind"] - n0, axis=1) < 0.15) | ((q["bind"][:, 1] < n0[1] - 0.02) & (np.abs(q["bind"][:, 0]) < 0.08))
                Xc, _ = fold(B, D, q, near, pose, frame, under=[along], thick=0.013 if fur else 0.009, bend=2e-4 if fur else 6e-5, density=1.6 if fur else 0.55, name="cloak")
        save[f"{pose}.main"] = X.astype("f4")
        q = m
        P = lbs(S, m["W"], m["bind"])
        dX = X - P                                                       # what the solver adds to skinning, in the pose
        m["shape"][pose] = unlbs(S, m["W"], X) - m["bind"]
        t = cKDTree(lbs(S0, m["W"], m["bind"]))
        if Xa is not None:
            q = g["apron"]
            save[f"{pose}.apron"] = Xa.astype("f4")
            q["shape"][pose] = unlbs(S, q["W"], Xa.astype(float)) - q["bind"]
        for n in ("jerkin", "mail", "sash"):                    # layers on it take the same difference, so their order stays
            if n not in g:
                continue
            q = g[n]
            d, i = t.query(lbs(S0, q["W"], q["bind"]), k=6)
            w = 1 / (d + 0.004); w /= w.sum(1, keepdims=True)
            mv = np.einsum("nk,nkd->nd", w, dX[i]) * np.clip((w0 + 0.01 - q["bind"][:, 2]) / 0.05, 0, 1)[:, None]
            Y = lbs(S, q["W"], q["bind"]) + mv
            Y[:, 2] = np.maximum(Y[:, 2], 0.006)
            q["shape"][pose] = unlbs(S, q["W"], Y) - q["bind"]
        for p in K.parts:                                                # knife, pouch, horn: each moves as one piece
            if p["bind_z"] if False else (p["x"][:, 2].min() > w0 - 0.012 or p["x"][:, 2].max() < w0 - 0.35 or p["name"].startswith(("cord_l", "cord_r", "guard", "wrap", "garter", "shoe", "hose"))):
                continue
            x0 = lbs(S0, p["W"], p["x"])
            tail = p["name"].startswith(("belt_tail", "sash_end"))
            d, i = t.query(x0, k=6)
            low = np.clip((w0 - p["x"][:, 2]) / 0.05, 0, 1)
            if tail:
                mv = dX[i].mean(1) * low[:, None]
            else:
                mv = np.tile((dX[i].mean(1) * low[:, None]).mean(0) , (len(x0), 1))
            Y = lbs(S, p["W"], p["x"]) + mv
            lift = max(0.0, 0.004 - Y[:, 2].min())
            Y[:, 2] = np.maximum(Y[:, 2], 0.004) if tail else Y[:, 2] + lift
            p["shape"][pose] = unlbs(S, p["W"], Y) - p["x"]
        if Xc is not None:
            q = g["cloak"]
            save[f"{pose}.cloak"] = Xc.astype("f4")
            q["shape"][pose] = unlbs(S, q["W"], Xc.astype(float)) - q["bind"]
    os.makedirs(os.path.dirname(f), exist_ok=True)
    np.savez_compressed(f, **save)

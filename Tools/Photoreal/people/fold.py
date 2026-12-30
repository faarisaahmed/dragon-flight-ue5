"""Round three: bone weights for cloth that hangs, found by playing the clips (called by wear.py).

A skirt, a coat tail or a shawl has no bones of its own. Its weights are written as a smooth field (a softmax over a few hundred control points a hand's
breadth apart, so neighbouring threads can never follow different limbs) and that field is moved, by gradient descent over some thirty frames of the clips
the person really plays, until
  the cloth is neither torn nor crushed (edges keep about their length), no leg, arm or lower garment stands out through it, it is not under the ground,
  and where he sits, kneels or cowers it lies as low as it can.
"""
import time

import numpy as np
from scipy import sparse as SP
from scipy.spatial import cKDTree

import fitw
from body import lbs, unlbs, vnormals

SKIRT = ("pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r")
unit = lambda a: a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)
# clip, frame, weight, how strongly it falls
KEYS = [("idle", 0, 3, 0), ("walk", 0, 1, 0), ("walk", 11, 1, 0), ("walk", 22, 1, 0), ("walk", 33, 1, 0), ("walk", 45, 1, 0), ("walk", 56, 1, 0), ("run", 0, 1, 0), ("run", 7, 1, 0), ("run", 15, 1, 0), ("run", 22, 1, 0), ("run", 29, 1, 0), ("run", 37, 1, 0),
        ("creep", 5, 1, 0), ("creep", 30, 1, 0), ("creep", 55, 1, 0), ("net_throw", 15, .7, 0), ("net_throw", 35, .7, 0), ("net_throw", 55, .7, 0), ("fall_back", 10, .5, 0), ("fall_back", 25, .5, .3), ("fall_back", 60, .5, 1), ("rope_haul", 30, 1.2, 0), ("rope_haul", 120, 1.2, 0),
        ("sit", 30, .7, .5), ("sit", 60, 2, 1), ("sit", 110, 1, 1), ("cower", 25, .7, .5), ("cower", 60, 2, 1), ("cower", 100, 1, 1), ("kneel_tend", 5, 1, 1), ("kneel_tend", 20, 1.5, 1), ("kneel_tend", 38, 1, 1)]
KEYS_F = [k for k in KEYS if k[0] not in ("walk", "run", "idle")] + [("idle_f", 0, 3, 0)] + [("walk_f", f, 1, 0) for f in (0, 11, 22, 32, 43, 54)] + [("run_f", f, 2.2, 0) for f in range(0, 23, 2)] + [("run", f, .5, 0) for f in (0, 15, 29)]


def control(y, r):
    """Points of the cloth about r apart, and for every point of the cloth its share of the nearest ones."""
    left = np.ones(len(y), bool); t = cKDTree(y); at = []
    for i in np.random.default_rng(1).permutation(len(y)):
        if left[i]:
            at.append(i); left[t.query_ball_point(y[i], r)] = False
    d, j = cKDTree(y[at]).query(y, k=min(14, len(at))); g = np.exp(-(d / r) ** 2) + 1e-6; g /= g.sum(1, keepdims=True)
    return np.array(at), SP.csr_matrix((g.ravel(), (np.repeat(np.arange(len(y)), j.shape[1]), j.ravel())), (len(y), len(at)))


def legs(B, bones=("pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r"), extra=()):
    """The body (and sheets worn below: (x, F, W)) as a cloud that goes with the bones."""
    m = np.asarray(B.W)[:, [B.bi[b] for b in bones]].sum(1) > 0.5; t = B.tri[m[B.tri].all(1)]; P, W = [B.co[m], B.co[t].mean(1)], [B.W[m], B.W[t].mean(1)]
    for x, F, V in extra:
        P += [x, x[F].mean(1)]; W += [V, V[F].mean(1)]
    P, W = np.vstack(P), np.vstack(W)
    return lambda S: lbs(S, W, P)


def fit(B, idle, y, F, W0, f, bones, keys, cloud, r=0.055, it=420, fall=1.0, hit=14.0, tear=1.0, gap=0.008, reach=0.16, rad=0.022, hi=1.03, lo=0.72, cap=None, prior=0.0, name="", log=True):
    """y: the cloth as worn in the pose with bone matrices `idle`; W0: weights now; f: 0..1 per point, how far they are free. Returns weights (4 bones)."""
    t0 = time.time(); bi = [B.bi[b] for b in bones]; act = np.nonzero(f > 0)[0]; n = len(y); m = len(act); at, Phi = control(y[act], r); fr = f[act][:, None]; A = fitw.adj(F, n)
    V0 = W0[act][:, bi] + 0.02; V0 = V0 / V0.sum(1, keepdims=True); th = np.log(V0[at]); th0 = th.copy(); Ss = np.stack([B.skinmats(B.clip_loc(c, k)) for c, k, *_ in keys]); v = np.array([k[2] for k in keys], float); v /= v.sum(); g_ = np.array([k[3] for k in keys], float) * fall
    e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); loc = np.full(n, -1); loc[act] = np.arange(m); e = e[(loc[e] >= 0).any(1)]; use = np.unique(e); L = np.linalg.norm(y[e[:, 0]] - y[e[:, 1]], axis=1)
    N0 = vnormals(y, F)
    for _ in range(25):
        N0 = 0.4 * N0 + 0.6 * A(N0)
    N0 = unit(N0); P = [cloud(S) for S in Ss]; push = np.zeros((len(keys), m, 3)); has = np.zeros((len(keys), m), bool); M1, M2 = np.zeros_like(th), np.zeros_like(th); W = W0.copy(); inv = np.linalg.inv
    ea, eb = e.T; Ea = SP.csr_matrix((np.r_[np.ones(len(e)), -np.ones(len(e))], (np.r_[ea, eb], np.r_[np.arange(len(e))] * 1 if False else np.r_[np.arange(len(e)), np.arange(len(e))])), (n, len(e)))
    def weights():
        z = Phi @ th; z = np.exp(z - z.max(1, keepdims=True)); return z / z.sum(1, keepdims=True)
    for t in range(it):
        w = weights(); Wa = W0[act] * (1 - fr); Wa[:, bi] += fr * w; W[act] = Wa
        if t % 60 == 0:                                                          # the cloth in the bones' rest pose belongs to the weights
            x = unlbs(idle, W, y); xh = np.column_stack([x, np.ones(n)]); D = np.einsum("kbij,nj->knbi", Ss[:, bi][:, :, :3], xh[act]); X = np.stack([lbs(S, W, x) for S in Ss])
            fix = np.einsum("nb,kbij,nj->kni", W0[act] * (1 - fr), Ss[:, :, :3], xh[act], optimize=True)
        X[:, act] = fix + np.einsum("nb,knbi->kni", fr * w, D); Gx = np.zeros((len(keys), m, 3)); loss = {}
        d = X[:, ea] - X[:, eb]; l = np.linalg.norm(d, axis=2); s = l / L; over = np.maximum(s - hi, 0) - 0.35 * np.maximum(lo - s, 0); loss["tear"] = float((v[:, None] * over ** 2).sum()) / len(e); c = tear * over[..., None] * d / np.maximum(l, 1e-6)[..., None]
        for k in range(len(keys)):
            Gx[k] += v[k] * (Ea @ c[k])[act]
        if t % 12 == 0:
            out = 0
            for k, S in enumerate(Ss):
                M = np.einsum("nb,bij->nij", W[act], S[:, :3, :3]) @ inv(np.einsum("nb,bij->nij", W[act], idle[:, :3, :3])); nn = unit(np.einsum("nij,nj->ni", M, N0[act])); u = np.zeros(n); u[act] = fitw.poke(X[k, act], nn, P[k], gap, rad, reach); u = u[:, None]; h = u.copy()
                for _ in range(5):
                    h = np.maximum(0.9 * A(h), u)
                push[k] = X[k, act] + nn * h[act]; has[k] = h[act, 0] > 1e-4; out += v[k] * float((u[act] > gap).mean())
            loss_hit = out
        q = np.where(has[..., None], X[:, act] - push, 0); Gx += (hit * v)[:, None, None] * q; z = X[:, act, 2]; low = np.minimum(z - 0.012, 0); Gx[..., 2] += (hit * v)[:, None] * low + (0.0022 * v * g_)[:, None] * (z > 0.015)
        gw = np.einsum("kni,knbi->nb", Gx, D) * fr; gz = w * (gw - (gw * w).sum(1, keepdims=True)); g = Phi.T @ gz
        g = g + prior * (th - th0) / len(th) * 1e-2
        if cap:
            for b, lim in cap.items():
                j = bones.index(b); ex = np.maximum(w[:, j] - lim, 0); gz = np.zeros_like(w); gz[:, j] = ex; g += 0.6 * (Phi.T @ (w * (gz - (gz * w).sum(1, keepdims=True))))
        M1 = 0.9 * M1 + 0.1 * g; M2 = 0.98 * M2 + 0.02 * g * g; th = th - (0.06 if t < it * 0.7 else 0.02) * (M1 / (1 - 0.9 ** (t + 1))) / (np.sqrt(M2 / (1 - 0.98 ** (t + 1))) + 1e-7); th = np.clip(th, th.max(1, keepdims=True) - 7, None)
    w = weights(); Wa = W0[act] * (1 - fr); Wa[:, bi] += fr * w; W[act] = Wa; W = soft4(W); x = unlbs(idle, W, y)
    if log:
        nb = {}
        for (c, k, *_), S, Pk in zip(keys, Ss, P):
            X_ = lbs(S, W, x); N_ = vnormals(X_, F); s = np.linalg.norm(X_[ea] - X_[eb], axis=1) / L; o = fitw.poke(X_[act], N_[act], Pk, 0, 0.02, 0.12); a = nb.setdefault(c, [0, 0, 0]); a[0] = max(a[0], np.percentile(s, 99)); a[1] = max(a[1], 100 * float((o > 0.003).mean())); a[2] = min(a[2], X_[:, 2].min())
        print(f"   {name} folds: {len(at)} control points, {time.time() - t0:.0f} s; stretch p99 / % of points with something through / lowest: " + ", ".join(f"{c} {a:.2f}/{b:.1f}/{z:.2f}" for c, (a, b, z) in nb.items()), flush=True)
    return W, x


def soft4(W):
    """Four bones a point; the fifth fades out instead of dropping out."""
    W = np.maximum(W - np.sort(W, 1)[:, -5][:, None], 0); return W / W.sum(1, keepdims=True)

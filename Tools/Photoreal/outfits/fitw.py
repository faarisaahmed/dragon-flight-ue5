"""Skirt weights that survive the game's clips.

The cloth has no bones of its own, so a leg that swings goes through it. Here the clips are played, every place where a leg (or the
garment underneath) comes out through the cloth is pushed back outside, and the leg/pelvis weights that best reproduce those corrected
shapes are solved per vertex (a small skinning decomposition), kept smooth over the cloth.
"""
import numpy as np
from numba import njit, prange

from body import lbs, vnormals

FRAMES = [("idle", 0), ("idle", 120), ("idle", 240), ("idle_f", 60), ("walk", 0), ("walk", 8), ("walk", 16), ("walk", 24), ("walk", 33), ("walk", 42), ("walk", 50), ("walk", 58),
          ("run", 0), ("run", 5), ("run", 11), ("run", 16), ("run", 22), ("run", 33), ("creep", 10), ("creep", 40), ("net_throw", 20), ("net_throw", 50), ("fall_back", 25), ("guard", 60),
          ("kneel_tend", 20), ("sit", 0), ("cower", 60)]
WGT = dict(idle=2.0, idle_f=2.0, walk=1.6, run=1.0, creep=1.0, sit=0.08, cower=0.10, kneel_tend=0.10)


@njit(parallel=True, fastmath=True, cache=True)
def poke(X, N, P, off, rad, reach):
    """How far each cloth point must move along its outward normal so that no body point stands out near it."""
    out = np.zeros(len(X))
    r2 = rad * rad
    for i in prange(len(X)):
        best = 0.0
        x0, x1, x2 = X[i]; n0, n1, n2 = N[i]
        for j in range(len(P)):
            a = P[j, 0] - x0
            if a > reach or a < -reach:
                continue
            b = P[j, 1] - x1
            if b > reach or b < -reach:
                continue
            c = P[j, 2] - x2
            if c > reach or c < -reach:
                continue
            t = a * n0 + b * n1 + c * n2
            if t < -off or t > reach:
                continue
            d2 = a * a + b * b + c * c - t * t
            if d2 < r2:
                v = (t + off) * (1 - 0.35 * d2 / r2)
                if v > best:
                    best = v
        out[i] = best
    return out


def adj(F, n):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]])
    c = np.maximum(np.bincount(e[:, 0], minlength=n), 1)[:, None]
    return lambda q: np.stack([np.bincount(e[:, 0], q[e[:, 1], k], n) for k in range(q.shape[1])], 1) / c


@njit(parallel=True, fastmath=True, cache=True)
def solve(H, g, w, it):
    """Projected gradient on the simplex, per vertex."""
    n, k = w.shape
    for i in prange(n):
        L = 0.0
        for a in range(k):
            L += H[i, a, a]
        st = 1.0 / max(L, 1e-9)
        for _ in range(it):
            y = np.empty(k)
            for a in range(k):
                s = -g[i, a]
                for b in range(k):
                    s += H[i, a, b] * w[i, b]
                y[a] = w[i, a] - st * s
            u = np.sort(y)[::-1]
            c = 0.0; th = 0.0
            for a in range(k):
                c += u[a]
                t = (c - 1.0) / (a + 1)
                if u[a] - t > 0:
                    th = t
            for a in range(k):
                w[i, a] = max(y[a] - th, 0.0)
    return w


SKIRT = ("pelvis", "spine_01", "thigh_l", "calf_l", "thigh_r", "calf_r")
CLOAK = ("pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "thigh_l", "thigh_r")


def fit(B, x, F, W, under=(), top=None, rounds=7, lam=0.0016, off=0.009, name="", log=True, bset=SKIRT, body=True, frames=None, hold=None, rad=0.016, reach=0.11, keep_n=None):
    """x bind-pose cloth, W weights over all bones; under = [(x, W)] of layers worn beneath. Returns new weights.
    bset: the bones it may use; hold (n): 0 = weights stay, 1 = free."""
    bones = [B.bi[b] for b in bset]
    nb = len(bones)
    W = W / W.sum(1, keepdims=True)
    own = W[:, bones].sum(1) > 0.97
    if top is not None:
        own &= x[:, 2] < top
    if own.sum() < 50:
        return W
    # leg and hip surface, dense enough
    m = np.asarray(B.W)[:, [B.bi[b] for b in ("pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r")]].sum(1) > 0.5
    t = B.tri[m[B.tri].all(1)]
    P = np.vstack([B.co[m], B.co[t].mean(1)]); PW = np.vstack([B.W[m], B.W[t].mean(1)])
    n = len(x)
    A = adj(F, n)
    N0 = vnormals(x, F)
    for _ in range(25):                                     # the garment's broad outward direction, not that of each pleat
        N0 = 0.4 * N0 + 0.6 * A(N0)
    N0 /= np.maximum(np.linalg.norm(N0, axis=1, keepdims=True), 1e-9)
    use = np.unique(F[own[F].any(1)])
    w0 = W[:, bones].copy(); w0 /= np.maximum(w0.sum(1, keepdims=True), 1e-9)
    w = w0.copy()
    f = np.clip(((top if top is not None else x[:, 2].max()) - x[:, 2]) / 0.16, 0, 1) if hold is None else hold
    f = (f * f * (3 - 2 * f))[:, None]                      # nothing changes at the belt
    Ss = [(B.skinmats(B.clip_loc(c, f)), WGT.get(c, 1.0)) for c, f in (frames or FRAMES)]
    xh = np.column_stack([x, np.ones(n)])
    act = np.unique(np.linspace(0, len(use) - 1, len(use)).astype(int)); act = use
    first = last = None
    for r in range(rounds):
        H = np.zeros((n, nb, nb)); g = np.zeros((n, nb)); tot = 0.0; bad = 0.0
        for S, q in Ss:
            Pb = np.einsum("bij,nj->nbi", S[bones][:, :3, :], xh)                  # each bone's own idea of the vertex
            X = np.einsum("nb,nbi->ni", w, Pb)
            R = np.einsum("nb,bij->nij", w, S[bones][:, :3, :3])
            Nn = np.einsum("nij,nj->ni", R, N0); Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-9)
            Q = lbs(S, PW, P)
            pts = ([(Q, off)] if body else []) + [(lbs(S, w_, y), 0.0035) for y, w_ in under]
            d = np.zeros(n)
            for Y, o in pts:
                d[act] = np.maximum(d[act], poke(X[act], Nn[act], Y, o, rad, reach))
            bad += q * (d > 0.008).mean(); tot += q
            sm = d[:, None]
            for _ in range(16):
                sm = np.maximum(sm * 0.0 + A(sm) * 0.98, d[:, None])
            T = X + Nn * sm
            gd = np.maximum(0.012 - T[:, 2], 0); T[:, 2] += gd              # nor through the ground
            c = Pb.mean(1, keepdims=True)
            Pc = Pb - c; Tc = T - c[:, 0]
            qv = q * (1 + 5 * np.clip(d / 0.02, 0, 1) + 25 * np.clip(gd / 0.05, 0, 1))[:, None]
            H += np.einsum("nbi,nci->nbc", Pc * qv[..., None], Pc); g += np.einsum("nbi,ni->nb", Pc * qv[..., None], Tc)
        last = bad / tot; first = last if first is None else first
        nf = len(Ss)
        H += np.eye(nb) * lam * nf; g += lam * nf * (0.5 * w0 + 0.5 * w)
        w2 = solve(H, g, w.copy(), 60)
        w2 = w0 + (w2 - w0) * f
        for _ in range(16):
            w2 = np.where(own[:, None], 0.5 * w2 + 0.5 * A(w2), w0)
        w = np.where(own[:, None], w2 / w2.sum(1, keepdims=True), w0)
    if log:
        print(f"   fit {name}: cloth with something through it {100 * first:.1f}% -> {100 * last:.1f}% of the skirt over {len(Ss)} frames", flush=True)
    out = W.copy()
    out[own] = 0
    out[np.ix_(own, bones)] = w[own]
    return out

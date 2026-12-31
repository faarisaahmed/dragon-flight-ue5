"""Round two, step 1 (numpy, outfits venv): the clothes made anew from the clean draped sheets, worn through the game's clips.

  bl.py --cmd <C.PY> Tools/Photoreal/people/wear.py <id>[,<id>]      _cache/outfits/drape/<id>.npz -> _cache/people/<id>_w.npz

For every garment: even triangles in its flat pattern (remesh.py); the main garment, the apron and the cloak are then moved as real cloth (outfits/cloth.py,
belt and pin held, body, ground and the layers below in the way) through idle, walk, run, creep, throw, fall, sit, cower and kneel. From those shapes the
bone weights are solved that come nearest to them (4 bones, smooth over the cloth), so that plain skinning folds a skirt; what is left over in sit, cower and
kneel becomes the pose shape. Tight layers (jerkin, mail, sash, cape, hood) take the weights of the very cloth they lie on.
"""
import json
import os
import sys
import time

import numpy as np
from numba import njit, prange
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import build as BD  # noqa: E402
import common as C  # noqa: E402
import fitw  # noqa: E402
import fold as FO  # noqa: E402
import headwear as HW  # noqa: E402
import remesh as RM  # noqa: E402
from body import lbs, lbs_n, unlbs, vnormals  # noqa: E402
from cloth import Cloth  # noqa: E402
from drape import Dresser  # noqa: E402
from seat import between, floor  # noqa: E402

np.seterr(all="ignore")
MAIN = ("coat", "tunic", "kirtle")
# clip, frames kept, how it is played: "loop" = a cycle that is warmed up; "to" = blended into and held; "play" = from its start
SEQ = [("idle", (0,), "hold"), ("walk", (0, 11, 22, 33, 45, 56), "loop"), ("run", (0, 7, 15, 22, 29, 37), "loop"), ("creep", (5, 30, 55), "loop"), ("net_throw", (15, 35, 55, 75), "play"), ("fall_back", (10, 25, 60), "play"),
       ("sit", (60,), "to"), ("cower", (60,), "to"), ("kneel_tend", (20,), "to")]
WGT = dict(idle=4, walk=2.0, run=0.3, creep=1.0, net_throw=0.15, fall_back=0.1, sit=2.6, cower=1.8, kneel_tend=1.8)
KEYS = ("sit", "cower", "kneel_tend")
SKIRT = ("pelvis", "spine_01", "thigh_l", "thigh_r", "calf_l", "calf_r")
CLOAK = ("pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "thigh_l", "thigh_r")            # it falls off the arms
BONES = ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "thigh_l", "thigh_r", "calf_l", "calf_r")


def path(B, clip, frames, how, first):
    """f -> local bone matrices, the length, and at which f which clip frame is reached. Starts from `first`."""
    if how == "hold":
        return (lambda f: between(first, B.clip_loc(clip, 0), min(1, f / 26))), 70, {69: 0}
    if how == "to":
        end = B.clip_loc(clip, frames[0])
        def go(f):
            t = min(1.0, f / 66); t = t * t * (3 - 2 * t); return between(first, end, t)
        return go, 116, {115: frames[0]}
    n = {"loop": 1, "play": 0}[how]; from body import clips
    L = len(clips()[clip]); warm = L // 2 if n else 0; b = 24
    def go(f):
        a = B.clip_loc(clip, (f - b - warm) % L if n else max(0, f - b)); return between(first, a, f / b) if f < b else a
    return go, b + warm + max(frames) + 1, {b + warm + k: k for k in frames}


SELF = None
FS = 100                    # rounds of smoothing of the solved weights: they may only change over a hand's breadth or more, or folds shear into splinters


def one(job):
    """One clip for one garment (in a child process): the cloth's shape at every frame."""
    s, i = job; s = s or SELF; clip, frames, how = s.seq[i]; J = s.job; q = s.g[J["n"]]; D, B, ids = s.D, s.B, J["ids"]
    go, L, at = path(B, clip, frames, how, s.start if i == 0 else s.idle); memo = {}; fore = np.array([b.startswith(("lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb")) for b in B.bones]); off = D.W[:, fore].sum(1) > 0.3

    def S(f):
        k = round(float(f), 4)
        if k not in memo:
            if len(memo) > 4:
                memo.clear()
            memo[k] = B.skinmats(go(k))
        return memo[k]
    x0 = q["x"] if i == 0 else J["x0"]; c = Cloth.worn(x0.copy(), q["F"], q["uv"], q["X2"], np.zeros(len(x0), int), thick=J["thick"], bend=J["bend"], density=J["density"], h=0.0095, mu=0.4, self_t=0.008)
    if J["sew"] is not None:
        c.S, c.gap = J["sew"]
    c.w[ids] = 0; bi = q["bind"][ids]; wi = q["W"][ids]; c.pins = (ids, lambda f: lbs(S(f), wi, bi)); trail = np.zeros((L + 1, len(x0), 3), "f4")

    def coll(f):
        trail[min(f, L)] = c.x; m = S(min(f, L)); P, N = lbs(m, D.W, D.co), lbs_n(m, D.W, D.no)
        if f < J["arms"] or J["arms"] < 0:
            P = np.where(off[:, None], [0, 0, -9.0], P)
        P, N = [P, s.G[0]], [N, s.G[1]]
        for u in J["under"]:
            y = s.P[u][clip if i else "idle"][min(f, L)].astype(float); P.append(y); N.append(vnormals(y, s.g[u]["F"]))
        return np.vstack(P), np.vstack(N)
    c.run(L, coll, sub=J["sub"], sew_speed=50, damp=0.990 if how != "to" else 0.985, vmax=4.0); trail[L] = c.x
    l = np.linalg.norm(c.x[c.E[:, 0]] - c.x[c.E[:, 1]], axis=1) / c.L
    return clip, trail, at, f"{np.percentile(l, 99):.2f}"


def mend_holes(F, uv, pid, x, most=0.13):
    """Tiny holes the triangulation leaves (a few threads wide; a hem would be sewn round each of them) are closed."""
    e = RM.border(F); nx = {}; bad = set()
    for a, b in e.tolist():
        bad |= {a} if a in nx else set(); nx[a] = b
    seen = set(); fs, us, ps = [], [], []
    for a in list(nx):
        if a in seen:
            continue
        l = [a]; seen.add(a)
        while nx.get(l[-1]) is not None and nx[l[-1]] not in seen and len(l) < 40:
            l.append(nx[l[-1]]); seen.add(l[-1])
        if nx.get(l[-1]) != a or len(l) > 12 or len(l) < 3 or np.linalg.norm(x[l] - x[np.roll(l, 1)], axis=1).sum() > most:
            continue
        near = np.nonzero(np.isin(F, l).any(1))[0]; p = np.bincount(pid[near]).argmax(); at = {}
        for f in near[pid[near] == p]:
            for c in range(3):
                at.setdefault(int(F[f, c]), uv[f, c])
        known = [i for i in l if i in at]
        if len(known) < 2:
            continue
        g = lambda i: at[i] if i in at else at[min(known, key=lambda k: np.linalg.norm(x[k] - x[i]))]
        while len(l) > 2:                                                         # the flattest corner first
            m = len(l); d = [np.linalg.norm(x[l[k - 1]] - x[l[(k + 1) % m]]) for k in range(m)]; k = int(np.argmin(d)); t = [l[(k + 1) % m], l[k], l[k - 1]]; fs.append(t); us.append([g(i) for i in t]); ps.append(p); l.pop(k)
    if fs:
        F, uv, pid = np.vstack([F, fs]), np.concatenate([uv, us]), np.r_[pid, ps]
    return F, uv, pid


class Wear:
    def __init__(s, cid):
        s.cid = cid; s.D = Dresser(cid); s.D.use_real_head(); s.B = s.D.B; s.g = {}; s.P = {}
        f = "_f" if cid in ("islander_woman", "islander_gaelwoman") else ""; s.note = []; s.seq = [(c + (f if c in ("idle", "walk", "run") else ""), k if not (f and c == "run") else (0, 4, 8, 12, 16, 20), h) for c, k, h in SEQ]
        s.i0 = (s.seq[0][0], 0); s.seq = s.seq if cid.endswith('gaelwoman') else [q for q in s.seq if q[2] != 'loop' and q[2] != 'play']; s.idle = s.B.clip_loc(*s.i0); s.start = s.B.drape_loc(s.D.k); P0, N0 = floor(np.zeros(2), 1.1, 0.03); s.G = P0, N0

    def sheet(s, n, q, h, size=None):
        F, uv, pid, A = RM.remesh(q["F"], q["uv"], q["pid"], dict(x=q["x"], W=q["W"]), h, size=size); F, uv, pid = mend_holes(F, uv, pid, A["x"]); W = A["W"]; W /= W.sum(1, keepdims=True)
        X2 = np.zeros((len(W), 2)); X2[F.ravel()] = (uv + pid[:, None, None] * [10.0, 0]).reshape(-1, 2)
        s.g[n] = dict(F=F, uv=uv, pid=pid, W=W, x=A["x"], X2=X2, panels=[str(p) for p in q["panels"]], edges=q["edges"], thick=q["thick"], src=q); return s.g[n]

    def sim(s, n, hold, under=(), bend=2.2e-5, density=0.5, thick=None, sub=14, arms=0, first=None, only_idle=False, sew=None):
        """All sequences for one garment, four at a time. hold: points that go with their bones; under: sheets already simulated; arms: frames during
        which the forearms are not in the way (-1: never)."""
        q = s.g[n]; s.job = dict(n=n, ids=np.nonzero(hold)[0], under=under, bend=bend, density=density, thick=thick or q["thick"] + 0.0015, sub=sub, arms=arms, sew=sew)
        q["bind"] = unlbs(s.B.skinmats(s.start), q["W"], q["x"]); out, s.P[n] = {}, {}; t0 = time.time()
        s.job["ids"] = s.job["ids"] if first is None else np.nonzero(first)[0]; _, tr, at, _ = one((s, 0)); s.job["ids"] = np.nonzero(hold)[0]; s.P[n]["idle"] = tr; T0 = tr[-1].astype(float); out[(s.seq[0][0], s.seq[0][1][0])] = T0; q["bind"] = unlbs(s.B.skinmats(s.idle), q["W"], T0); s.job["x0"] = T0; q["T"] = out
        if only_idle:
            return
        import multiprocessing as mp
        global SELF
        SELF = s
        with mp.get_context("fork").Pool(4) as pool:
            for clip, tr, at, note in pool.imap(one, [(None, i) for i in range(1, len(s.seq))]):
                s.P[n][clip] = tr; s.note.append(f"{clip} {note}"); out.update({(clip, k): tr[f + 1].astype(float) for f, k in at.items()})
        print(f"   {n} worn: stretch p99 " + ", ".join(s.note) + f"  {time.time() - t0:.0f} s", flush=True); s.note.clear(); q["T"] = out

    def solve(s, n, free, bones=SKIRT, it=240, ns=6, through=True, long=False):
        """The weights of the free points on the given bones, smooth over the cloth, that come nearest to the simulated shapes. Where a leg still comes out
        in one of the frames the cloth is asked to lie outside it, and the weights are solved again."""
        q = s.g[n]; B = s.B; F = q["F"]; T = q["T"]; m = len(q["W"]); bi = [B.bi[b] for b in bones]; A = fitw.adj(F, m); Si = B.skinmats(s.idle); W0 = q["W"].copy(); Ss = {k: B.skinmats(B.clip_loc(*k)) for k in T}
        w = W0[:, bi] + 1e-3; w /= w.sum(1, keepdims=True); fr = free[:, None].astype(float); extra = {}

        def full(w):
            X = W0.copy(); X[free] = 0; X[np.ix_(free, bi)] = w[free]; return X
        leg = np.asarray(B.W)[:, [B.bi[b] for b in ("pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r")]].sum(1) > 0.5; t = B.tri[leg[B.tri].all(1)]; P = np.vstack([B.co[leg], B.co[t].mean(1)]); PW = np.vstack([B.W[leg], B.W[t].mean(1)])
        N0 = vnormals(T[s.i0], F)
        for _ in range(20):
            N0 = 0.4 * N0 + 0.6 * A(N0)
        N0 = BD.unit(N0); act = np.nonzero(free)[0]; rounds = 6 if through else 3
        for r in range(rounds):
            Wf = full(w); x = unlbs(Si, Wf, T[s.i0]); xh = np.column_stack([x, np.ones(m)]); H = np.zeros((m, len(bi), len(bi))); bad = {}
            for k, S in Ss.items():
                v = WGT[k[0].removesuffix("_f")] / sum(z[0] == k[0] for z in Ss); Pb = np.einsum("bij,nj->nbi", S[bi][:, :3], xh); d = Pb - T[k][:, None]; H += v * np.einsum("nbi,nci->nbc", d, d)
                if through and r > 1:
                    X = np.einsum("nb,nbi->ni", w, Pb); R = np.einsum("nb,bij->nij", w, S[bi][:, :3, :3]) @ np.linalg.inv(np.einsum("nb,bij->nij", w, Si[bi][:, :3, :3])); Nn = BD.unit(np.einsum("nij,nj->ni", R, N0)); u = np.zeros(m)
                    u[act] = fitw.poke(X[act], Nn[act], lbs(S, PW, P), 0.007, 0.020, 0.13); bad[k[0]] = max(bad.get(k[0], 0), 100 * float((u[act] > 0.007).mean())); sm = u[:, None]
                    for _ in range(10):
                        sm = np.maximum(0.97 * A(sm), u[:, None])
                    y = X + Nn * sm; y[:, 2] = np.maximum(y[:, 2], 0.01); z = np.clip(u / 0.02, 0, 1) + np.clip((0.0 - X[:, 2]) / 0.03, 0, 1); z = np.maximum(z, A(z[:, None])[:, 0]) * 6 * v; d = Pb - y[:, None]; h = np.einsum("nbi,nci->nbc", d, d) * z[:, None, None]; extra[k] = extra.get(k, 0) * 0.6 + h; H += extra[k]
            tr = np.trace(H, axis1=1, axis2=2)[:, None]; y, tk = w.copy(), 1.0
            for t in range(it):
                g = np.einsum("nbc,nc->nb", H, y) / tr * 1.5
                for _ in range(ns):
                    g = 0.4 * g + 0.6 * A(g * fr)
                w2 = project(y - g * fr); tk2 = (1 + (1 + 4 * tk * tk) ** 0.5) / 2; y = w2 + (tk - 1) / tk2 * (w2 - w) * 0.9; w = w2; tk = tk2 if t % 60 else 1.0
        for _ in range(FS):
            w = np.where(free[:, None], 0.5 * w + 0.5 * A(w), w)
        W = full(w); 
        for _ in range(10):                                                  # one field from the free part into the part that goes with the body
            band = (A(free[:, None].astype(float))[:, 0] > 0.02) & (A((~free)[:, None].astype(float))[:, 0] > 0.02); W = np.where(band[:, None], A(W), W)
        q["W"] = top4(W); q["bind"] = unlbs(Si, q["W"], T[s.i0]); e = {}
        for k, S in Ss.items():
            e.setdefault(k[0], []).append(np.linalg.norm(lbs(S, q["W"], q["bind"]) - T[k], axis=1)[free])
        print(f"   {n} weights: mm from the cloth, mean/p95 " + ", ".join(f"{k} {1000 * np.mean(v):.0f}/{1000 * np.percentile(v, 95):.0f}" for k, v in e.items()) + "; % with a leg through " + ", ".join(f"{k} {v:.1f}" for k, v in bad.items()), flush=True)

    def skirt(s, n, free, wz, wide=0.18, top=0.20, calf=0.3, side=0.48, back=0.74, sag=0.2):
        """Weights of a skirt. Solved ones (below) come nearer to the simulated cloth on average but let the thighs out; this field never does: each half goes
        fully with its own thigh in front (sides and back less, they hang down when he sits), the change from left to right is a hand's breadth wide, below the knee the calf has a share."""
        q = s.g[n]; B = s.B; x = q["T"][s.i0]; S = B.skinmats(s.idle); at = lambda b: (S[B.bi[b]] @ np.r_[B.H(b), 1])[:3]; hl, hr, kn = at("thigh_l"), at("thigh_r"), at("calf_l")[2]; ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
        cy = (hl[1] + hr[1]) / 2; e = np.stack([x[:, 0] - (hl[0] + hr[0]) / 2, x[:, 1] - cy], 1); fr = -e[:, 1] / np.linalg.norm(e, axis=1)            # 1 in front, -1 behind
        g = ss((wz - 0.02 - x[:, 2]) / top) * np.where(fr > 0, side + (1 - side) * ss(fr * 1.6), side + (back - side) * ss(-fr * 1.3)); r = ss(((x[:, 0] - (hl[0] + hr[0]) / 2) / wide + 1) / 2); c = ss((kn + (0.11 if calf > 0.5 else 0.05) - x[:, 2]) / (0.17 if calf > 0.5 else 0.25)) * (calf + (0.98 - calf) * np.clip(fr * 2, 0, 1) * (calf > 0.5))
        g = g * (1 - sag * np.exp(-((x[:, 0] - (hl[0] + hr[0]) / 2) / 0.085) ** 2) * np.clip(fr * 1.5, 0, 1)); V = np.zeros_like(q["W"]); V[:, B.bi["pelvis"]] = 1 - g          # between the legs it sags instead of rising with the thighs
        for d, k in (("l", r), ("r", 1 - r)):
            V[:, B.bi["thigh_" + d]] = g * k * (1 - c); V[:, B.bi["calf_" + d]] = g * k * c
        W = np.where(free[:, None], V, q["W"]); A = fitw.adj(q["F"], len(x))
        for _ in range(20):
            W = np.where(free[:, None], 0.5 * W + 0.5 * A(W), W)
        W = np.where(free[:, None], np.maximum(W - np.sort(W, 1)[:, -5][:, None], 0), W)         # the fifth bone fades out instead of dropping out: no crease where it changes
        q["W"] = top4(W); q["bind"] = unlbs(S, q["W"], x)

    def slim(s, n, hem, k=0.60):
        """Breeches are drawn in where the coat hangs over them."""
        q = s.g[n]; B = s.B; S = B.skinmats(s.idle); x = q["T"][s.i0].copy(); u = np.clip((x[:, 2] - hem + 0.01) / 0.05, 0, 1) * (1 - k); at = lambda b: (S[B.bi[b]] @ np.r_[B.H(b), 1])[:3]; y = x.copy()
        for d in "lr":
            a, b = at("thigh_" + d), at("calf_" + d); m = x[:, 0] * np.sign(a[0]) > 0; e = (b - a) / np.linalg.norm(b - a); t = ((x - a) @ e).clip(0, None)[:, None]; v = np.clip((a[2] + 0.02 - x[:, 2]) / 0.10, 0, 1); y[m] = (x + (a + e * t - x) * (u * v)[:, None])[m]
        q["T"][s.i0] = y; q["bind"] = unlbs(S, q["W"], y)

    def unfold(s, n, above, rounds=2, more=36, keep=None):
        """Small creases pressed flat onto themselves (neckline, armholes) read as tears: the upper part is calmed a little everywhere, much where cloth lies
        folded over, and kept clear of the skin. The fine folds stay in the normal map."""
        q = s.g[n]; F = q["F"]; x = q["T"][s.i0].copy(); m = len(x); e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); r = np.unique(np.sort(RM.border(F), 1), axis=0); rim = np.zeros(m, bool); rim[r.ravel()] = True
        def mean(p, E, only=None):
            a, c = np.zeros_like(p), np.zeros(m)
            for i, j in ((0, 1), (1, 0)):
                np.add.at(a, E[:, i], p[E[:, j]]); np.add.at(c, E[:, i], 1)
            return a / np.maximum(c, 1)[:, None]
        A = fitw.adj(F, m); up = np.clip((x[:, 2] - above) / 0.12, 0, 1); S = s.B.skinmats(s.idle); hand = s.B.W[:, [s.B.bi[b] for b in s.B.bones if b.startswith(("hand", "thumb", "index", "middle", "ring", "pinky"))]].sum(1) > 0.3
        P, N = lbs(S, s.D.W, s.D.co), lbs_n(S, s.D.W, s.D.no); t = cKDTree(P); fn = BD.unit(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]])); vn = vnormals(x, F)
        for _ in range(3):
            vn = 0.4 * vn + 0.6 * A(vn)
        vn = BD.unit(vn); bad = np.zeros(m); f = (fn * vn[F].mean(1)).sum(1) < 0.1; bad[F[f]] = 1; l = np.linalg.norm(x[e[:, 0]] - x[e[:, 1]], axis=1); u = q["X2"]; w = np.zeros(m)
        for v in (1.0, 1.0, 0.6, 0.3):
            bad = np.maximum(bad, (A(bad[:, None])[:, 0] > 0.05) * v)
        bad *= up > 0
        if keep is not None:
            bad[keep | rim] = 0
        for k in range(rounds + more):
            g = (up * 0.5 if k < rounds else bad * 0.6)[:, None]; y = np.where(rim[:, None], mean(x, r), A(x)); x = x + g * (y - x)
            if k % 4 == 3 or k > rounds + more - 3:
                d, i = t.query(x, k=4); nn = BD.unit(N[i].mean(1)); h = ((x - P[i].mean(1)) * nn).sum(1); x += nn * (np.where((h < 0.006) & (h > -0.04), 0.006 - h, 0) * (up > 0))[:, None]
        q["T"][s.i0] = x; q["bind"] = unlbs(S, q["W"], x); print(f"   {n}: {int(bad.sum())} of {m} points lay folded over", flush=True)

    def carry(s, n):
        """Tight layers keep the shape they were draped in; only the arms come down with their bones."""
        q = s.g[n]; q["bind"] = unlbs(s.B.skinmats(s.start), q["W"], q["x"]); q["T"] = {s.i0: lbs(s.B.skinmats(s.idle), q["W"], q["bind"])}
        go, L, _ = path(s.B, *s.seq[0], s.start); s.P[n] = {"idle": np.stack([lbs(s.B.skinmats(go(min(f, 26))), q["W"], q["bind"]) if f <= 26 else 0 * q["x"] for f in range(27)] + [q["T"][s.i0]] * (L - 26)).astype("f4")}

    def armholes(s, n, rings=6, rounds=60):
        """Across the armhole seam the weights change over a hand's breadth, not from one thread to the next."""
        q = s.g[n]; F = q["F"]; sl = np.array([p.startswith("sleeve") for p in q["panels"]])[q["pid"]]; a, b = np.zeros(len(q["W"]), bool), np.zeros(len(q["W"]), bool); a[F[sl].ravel()] = True; b[F[~sl].ravel()] = True; m = a & b
        if not m.any():
            return
        A = fitw.adj(F, len(m)); f = m.astype(float)[:, None]
        for _ in range(rings):
            f = np.maximum(f, A(f) * 0.0 + (A(f) > 0.01) * np.maximum(f, 0.0) + (A(f) > 0.01) * 1.0)
        f = np.minimum(f, 1); g = f.copy()
        for _ in range(6):
            g = A(g) * f
        W = q["W"]
        for _ in range(rounds):
            W = W + g * 0.6 * (A(W) - W)
        q["W"] = top4(W)

    def shapes(s, n, most=0.6):
        """What skinning leaves over in the three crouched clips, as offsets of the bind pose."""
        q = s.g[n]; B = s.B; q["shape"] = {k: unlbs(B.skinmats(B.clip_loc(k, f)), q["W"], q["T"][(k, f)]) - q["bind"] for k, f in (("sit", 60), ("cower", 60), ("kneel_tend", 20))}

    def sleeve(s, n):
        q = s.g[n]; f = np.array([p.startswith("sleeve") for p in q["panels"]])[q["pid"]]; m = np.zeros(len(q["W"]), bool); m[q["F"][f].ravel()] = True; return m

    def lie(s, n, below, reach=0.05, smooth=10):
        """A sheet that lies on others goes with the very cloth under it."""
        q = s.g[n]; x = q["T"][s.i0]; V, d = np.zeros_like(q["W"]), np.zeros((len(x), 8)); mine = s.sleeve(n)
        for k in (False, True):                                              # what hangs beside the trunk must not take after the arm next to it
            if not (mine == k).any():
                continue
            X, W = (np.vstack([s.g[u][z] if z == "W" else s.g[u]["T"][s.i0] for u in below for sl in [s.sleeve(u)] for _ in [0]]) for z in ("T", "W")); sl = np.concatenate([s.sleeve(u) for u in below]); m = sl == k if n != "cape" else np.ones(len(sl), bool)
            m = m if m.any() else ~m; dd, i = cKDTree(X[m]).query(x[mine == k], k=8); w = 1 / (dd + 0.006); w /= w.sum(1, keepdims=True); V[mine == k] = np.einsum("nk,nkb->nb", w, W[m][i]); d[mine == k] = dd
        a = np.clip((reach + 0.03 - d[:, :1]) / 0.03, 0, 1); V = q["W"] * (1 - a) + V * a; A = fitw.adj(q["F"], len(x))
        for _ in range(smooth):
            V = 0.5 * V + 0.5 * A(V)
        q["W"] = top4(V); q["bind"] = unlbs(s.B.skinmats(s.idle), q["W"], x)


def top4(W):
    t = np.sort(W, 1)[:, -4][:, None]; W = np.where(W >= t, W, 0); return W / W.sum(1, keepdims=True)


@njit(parallel=True, fastmath=True, cache=True)
def project(w):
    n, k = w.shape
    for i in prange(n):
        u = np.sort(w[i])[::-1]; c = 0.0; th = 0.0
        for a in range(k):
            c += u[a]; t = (c - 1.0) / (a + 1)
            if u[a] - t > 0:
                th = t
        for a in range(k):
            w[i, a] = max(w[i, a] - th, 0.0)
    return w


def ring(B, J, name):
    """Points of a piece of gear in idle, and its height there."""
    names = [p["name"] if isinstance(p, dict) else p for p in json.loads(str(J["outfit0.parts"]))]; f = np.isin(J["outfit0.part"], [i for i, n in enumerate(names) if n == name]); v = np.unique(J["outfit0.F"][f]); return J["outfit0.x"][v].astype(float), J["outfit0.W"][v].astype(float)


def unpleat(m, wz, least=0.006, sew=False):
    """The draped fronts hung in one deep box pleat that a coat with a belt does not have. The hidden middle layer goes: what is left is a coat that laps over in
    front (and, where it lay so, behind) and is open from the belt down, so that each tail can fall with its own thigh. With sew the pleat is taken out of the
    cut altogether and the two sides are joined by a seam: a plain skirt."""
    x, F = m["x"], m["F"]; N = vnormals(x, F); some = np.random.default_rng(2).permutation(len(x))[:9000]; t = cKDTree(x[some]); u = BD.unit; N0 = N
    for _ in range(2):
        d, j = t.query(x, k=40); g = np.exp(-(d / 0.05) ** 2); N0 = u(np.einsum("nk,nkj->nj", g, N0[some][j]))
    turned = (u(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]])) * N0[F].mean(1)).sum(1) < 0; pan = np.zeros(len(x), int); pan[F.ravel()] = np.repeat(m["pid"], 3); f = np.ones(len(x)); uvv = np.zeros((len(x), 2)); uvv[F.ravel()] = m["uv"].reshape(-1, 2); done = []; both = []
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    for i, p in enumerate(m["panels"]):
        if str(p) not in ("front", "back"):
            continue
        on = np.nonzero(turned & (m["pid"] == i) & (x[F].mean(1)[:, 2] < wz + 0.02))[0]
        if not len(on):
            continue
        T = F[on]; _, l = connected_components(coo_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), (len(x),) * 2), directed=False); l = l[T[:, 0]]; vt = uvv[(pan == i) & (np.abs(x[:, 2] - (wz - 0.015)) < 0.01), 1].mean(); lowest = uvv[pan == i, 1].min()
        for k in np.unique(l):
            U = m["uv"][on[l == k]]; e1, e2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]; area = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum(); q = U.reshape(-1, 2)
            if area < least or np.ptp(q[:, 1]) < 0.18:
                continue
            c = np.arange(max(q[:, 1].min(), lowest) + 0.02, min(q[:, 1].max(), vt + 0.02) - 0.02, 0.012); a, b = [], []
            for v in c:
                r = q[np.abs(q[:, 1] - v) < 0.012, 0]; a.append(np.percentile(r, 1)); b.append(np.percentile(r, 99))
            A, B_ = (np.polyfit(c, np.array(z), 2, w=1.0 / (0.004 + np.abs(np.array(z) - np.polyval(np.polyfit(c, z, 2), c)))) for z in (a, b)); v = np.clip(uvv[:, 1], c[0], c[-1]); w = (pan == i); both.append((i, A, B_, c[0], c[-1], vt)); g = np.maximum(np.maximum(np.polyval(A, v) + 0.004 - uvv[:, 0], uvv[:, 0] - np.polyval(B_, v) + 0.004), uvv[:, 1] - vt); f[w] = np.minimum(f[w], g[w]); done.append(f"{p} {100 * (np.mean(b) - np.mean(a)):.0f} cm")
    if done and not sew:
        BD.trim(m, f, pan, 0.0095)
    for i, A, B_, c0, c1, vt in both if sew else ():
        F, uv = m["F"].copy(), m["uv"].copy(); pan = np.zeros(len(m["x"]), int); pan[F.ravel()] = np.repeat(m["pid"], 3); uvv = m["uvv"]; on = pan == i; low, st = uvv[on, 1].min(), 0.02; top = vt + 0.05; under = m["x"][:, 1]
        lo = lambda v: np.polyval(A, np.clip(v, c0, c1)); wd = lambda v: np.maximum(np.polyval(B_, np.clip(v, c0, c1)) - lo(v), 0) * np.clip((top - v) / 0.05, 0, 1)
        r = [np.median((m["x"][on & (np.abs(uvv[:, 1] - v) < 0.02) & (np.abs(uvv[:, 0] - e) < 0.02)] * [0, 1, 0]).sum(1)) for v in (0.5 * (c0 + c1),) for e in (lo(v) - 0.01, lo(v) + wd(v) + 0.01)]; left = (r[0] < r[1]) == (str(m["panels"][i]) == "front")            # which of the two folds lies outside
        a = (lambda v: lo(v)) if left else (lambda v: lo(v) - wd(v)); b = (lambda v: lo(v) + 2 * wd(v)) if left else (lambda v: lo(v) + wd(v))
        u, v = uvv.T; inn = on & (v < top) & (u > a(v)) & (u < b(v)); k = np.round((v - low) / st).astype(int); K = np.unique(k[inn]); new = {int(q): len(uvv) + j for j, q in enumerate(K)}; vk = low + K * st; vk[0] = low; T = F.copy(); T[inn[F]] = [new[int(q)] for q in k[F[inn[F]]]]; side = np.where(inn[F], np.nan, u[F] - 0.5 * (a(v[F]) + b(v[F]))); side = np.sign(np.nansum(side, 1)); side[inn[F].all(1)] = np.nan; X = {}
        for key in ("x", "bind", "W"):                                          # the seam lies where the two edges lay
            t = cKDTree(uvv[on]); near = lambda e: m[key][on][t.query(np.column_stack([e(vk), vk]), k=3)[1]].mean(1); X[key] = 0.5 * near(a) + 0.5 * near(b)
        vv = np.where(inn[F], low + k[F] * st, 0); vv = np.maximum(vv, low); nu = np.where((side < 0)[:, None], a(vv), b(vv)); uv = np.where(inn[F][..., None], np.stack([nu, vv], -1), uv); ok = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2]) & np.isfinite(side); T, uv, pid = T[ok], uv[ok], m["pid"][ok]; _, first = np.unique(np.sort(T, 1), axis=0, return_index=True); T, uv, pid = T[first], uv[first], pid[first]
        q = {key: np.vstack([m[key], X[key]]) for key in X}; q["uvv"] = np.vstack([uvv, np.column_stack([a(vk), vk])]); use, inv = np.unique(T, return_inverse=True); m.update({key: z[use] for key, z in q.items()}); m.update(F=inv.reshape(-1, 3), uv=uv, pid=pid)
    print("   pleats opened: " + (", ".join(done) or "none"), flush=True); return m


def gusset(m, half=0.043, h=0.0095):
    """The hood cut anew: two sides and a gusset of a hand's breadth from the brow over the crown to the nape (as the hood from Skjoldehamn has one). A dome cannot
    be laid flat in two halves; in three pieces the hair lies the same length everywhere. The shape stays."""
    from drape import clip, edge_lines
    X = np.hstack([m["x"], m["bind"], m["W"]]); nw = m["W"].shape[1]; x = m["x"]; z0 = x[:, 2].max() - 0.20; w = half * (1 + 0.25 * np.clip((x[:, 2] - z0) / 0.2, 0, 1)); f = w - np.abs(x[:, 0])
    f = np.minimum(f, np.where(x[:, 1] < 0.5 * (x[:, 1].min() + x[:, 1].max()), x[:, 2] - z0 - 0.05, 1.0)); out = []; UV = []; names = ["hood_l", "hood_r", "gusset"]; c = np.array([0, 0.5 * (x[:, 1].min() + x[:, 1].max()), z0 + 0.06])
    for k, g in ((2, f), (0, np.minimum(-f, x[:, 0])), (1, np.minimum(-f, -x[:, 0]))):
        q, F, _, _, _, _ = clip(X, m["F"], np.zeros((len(m["F"]), 3, 2)), np.zeros((len(X), 2)), np.zeros(len(X), int), g, h); y = q[:, :3]
        if k == 2:
            a = np.arctan2(y[:, 1] - c[1], y[:, 2] - c[2]); a = np.where(a < -2.2, a + 2 * np.pi, a); u0 = np.column_stack([-y[:, 0], -a * 0.125])          # the hair runs back from the brow
        else:
            u0 = HW.side_uv(y, 1 if k == 0 else -1)
        e1, e2 = y[F[:, 1]] - y[F[:, 0]], y[F[:, 2]] - y[F[:, 0]]; u, r = HW.flat(y, F, u0, 1500); out.append((q, F, u, np.full(len(F), k))); d1, d2 = u[F[:, 1]] - u[F[:, 0]], u[F[:, 2]] - u[F[:, 0]]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; UV.append(f"{names[k]} {r.round(2)}, turned {100 * min((det > 0).mean(), (det < 0).mean()):.1f} %")
    print("   hood laid flat, length on the cloth over length on the body p2 p50 p98: " + "; ".join(UV), flush=True); o = 0; P, T, U, I = [], [], [], []
    for q, F, u, k in out:
        P.append(q); T.append(F + o); U.append(u[F] + [0.8 * k[0], 0]); I.append(k); o += len(q)
    P, T, U, I = np.vstack(P), np.vstack(T), np.concatenate(U), np.concatenate(I); _, first, inv = np.unique(np.round(P[:, :3], 6), axis=0, return_index=True, return_inverse=True); inv = inv.ravel(); T = inv[T]; ok = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2]); T, U, I = T[ok], U[ok], I[ok]; P = P[first]
    g_ = np.zeros((len(P), 2), bool); g_[T[I == 2].ravel(), 0] = True; g_[T[I != 2].ravel(), 1] = True; on = g_.all(1); wd = half * (1 + 0.25 * np.clip((P[:, 2] - z0) / 0.2, 0, 1)); dx = np.where(on & (np.abs(np.abs(P[:, 0]) - wd) < 0.4 * h), np.sign(P[:, 0]) * wd - P[:, 0], 0); P[:, 0] += dx; P[:, 3] += dx          # the seam runs straight
    T, U, I = mend_holes(T, U, I, P[:, :3])
    pts, edge, _ = edge_lines(names, T, U, I); m.update(x=P[:, :3], bind=P[:, 3:6], W=P[:, 6:6 + nw], F=T, uv=U, pid=I, panels=np.array(names), edges={f"{p}/{e}": (pts[i].tolist(), "open" if e.startswith("cut") else "seam") for (p, e), i in edge.items()}); return m


def pinafore(s, main, wz, half=0.225, drop=0.60, r=0.07, off=0.008):
    """The apron: cut out of the very surface of the skirt, 8 mm over it, with the skirt's own weights: it cannot part from it in any pose.
    It reaches a hand below the knee, so that it hangs over the knees when she sits."""
    m = s.g[main]; B = s.B; F, y, W = m["F"], m["T"][s.i0], m["W"]; pn = np.array([str(p).startswith("sleeve") for p in m["panels"]])[m["pid"]]; F = F[~pn & (y[F][..., 2].max(1) < wz + 0.03)]; v = np.unique(F); A = fitw.adj(m["F"], len(y)); c = np.array([0.0, np.median(y[v, 1])]); z = y[v, 2]; th = np.arctan2(y[v, 0] - c[0], -(y[v, 1] - c[1])); rr = np.hypot(y[v, 0] - c[0], y[v, 1] - c[1])
    zs = np.arange(z.min(), wz + 0.03, 0.02); ts = np.linspace(-2.2, 2.2, 89); R = np.zeros((len(zs), len(ts))); tr = cKDTree(np.column_stack([z / 0.02, th / 0.05])); d, j = tr.query(np.stack(np.meshgrid(zs / 0.02, ts / 0.05, indexing="ij"), -1).reshape(-1, 2), k=5); R = rr[j].max(1).reshape(R.shape); from scipy import ndimage as ND; from scipy.interpolate import RegularGridInterpolator as RG
    R = ND.gaussian_filter(R, (1.2, 2.0)); X, Y = R * np.sin(ts), -R * np.cos(ts); S = np.concatenate([np.zeros((len(zs), 1)), np.cumsum(np.hypot(np.diff(X, axis=1), np.diff(Y, axis=1)), 1)], 1); S -= S[:, [44]]; cen = R[:, 44]; L = np.r_[0, np.cumsum(np.hypot(np.diff(zs), np.diff(cen)))]; L = L - np.interp(wz, zs, L)             # metres round the body and down the front
    zz, tt = np.meshgrid(np.linspace(zs[0], zs[-1], 160), np.linspace(-1.9, 1.9, 220), indexing="ij"); at = np.column_stack([zz.ravel(), tt.ravel()]); r_ = RG((zs, ts), R)(at) + off; u = RG((zs, ts), S)(at); t = np.interp(at[:, 0], zs, L); x = np.column_stack([c[0] + r_ * np.sin(at[:, 1]), c[1] - r_ * np.cos(at[:, 1]), at[:, 0]])
    ny = vnormals(y, m["F"]); ty = cKDTree(y[v])
    for _ in range(6):                                                           # nowhere under the cloth of the skirt, also where that turns away at the side
        dd, jj = ty.query(x, k=10); ww = 1 / (dd + 0.004) ** 2; ww /= ww.sum(1, keepdims=True); nn = (ny[v][jj] * ww[..., None]).sum(1); nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9); h_ = ((x - (y[v][jj] * ww[..., None]).sum(1)) * nn).sum(1); p_ = np.where(h_ > -0.05, np.maximum(off + 0.001 - h_, 0), 0).reshape(160, 220); p_ = np.maximum(ND.gaussian_filter(ND.maximum_filter(p_, 5), 2.0), 0.6 * p_); x = x + nn * p_.reshape(-1, 1)
    # a clean pattern: rows across and columns down, straight sides that widen a little downwards, round corners
    Xg, Ug, zg, ag = x.reshape(160, 220, 3), u.reshape(160, 220), zz[:, 0], tt[0]; nr, nc = 70, 57; tr_ = np.linspace(-drop, np.interp(wz + 0.004, zs, L), nr); U = np.zeros((nr, nc)); X_ = np.zeros((nr, nc, 3))
    for i, t_ in enumerate(tr_):
        low = np.clip(t_ + drop, 0, r); w_ = half * (1 - 0.16 * np.clip(1 + t_ / drop, 0, 1)) - r + np.sqrt(max(r * r - (r - low) ** 2, 0)); U[i] = np.linspace(-1, 1, nc) * w_; fz = np.interp(np.interp(t_, L, zs), zg, np.arange(160)); i0 = min(int(fz), 158); fz -= i0; ur, xr = Ug[i0] * (1 - fz) + Ug[i0 + 1] * fz, Xg[i0] * (1 - fz) + Xg[i0 + 1] * fz; X_[i] = np.stack([np.interp(U[i], ur, xr[:, k]) for k in range(3)], 1)
    x = X_.reshape(-1, 3); u = U.ravel(); t = np.repeat(tr_, nc); G = np.arange(nr * nc).reshape(nr, nc); T = np.concatenate([np.stack([G[:-1, :-1], G[:-1, 1:], G[1:, 1:]], -1).reshape(-1, 3), np.stack([G[:-1, :-1], G[1:, 1:], G[1:, :-1]], -1).reshape(-1, 3)])
    if (np.cross(x[T[:, 1]] - x[T[:, 0]], x[T[:, 2]] - x[T[:, 0]])[:, 1] * (np.abs(u[T].mean(1)) < 0.1)).sum() > 0:
        T = T[:, ::-1]
    d, j = cKDTree(y[v]).query(x, k=16); w = np.exp(-((d - d[:, :1]) / 0.012) ** 2); w /= w.sum(1, keepdims=True); V = np.einsum("nk,nkb->nb", w, W[v][j])          # smooth over the skirt's surface: small creases are bridged, the weights are the skirt's
    g = dict(x=x, bind=x, W=V, uvv=np.column_stack([u, t]), F=T, uv=np.column_stack([u, t])[T], pid=np.zeros(len(T), int), panels=np.array(["apron"]), edges={}, thick=0.0035)
    q = s.sheet("apron", g, 0.0165); q["T"] = {s.i0: q["x"].copy()}; q["W"] = FO.soft4(q["W"]); S_ = B.skinmats(s.idle); q["bind"] = unlbs(S_, q["W"], q["x"]); print(f"   apron: {len(q['F'])} tris cut out of the skirt's surface, {np.ptp(q['uv'].reshape(-1, 2), 0).round(2)} m", flush=True)


def stockings(s, top=0.55, n=36):
    """Her stockings: a knitted tube round each leg from the shoe up into the skirt, drawn round the skin (the old ones were a crumpled close cover that the long skirt had hidden)."""
    B = s.B; X, F, uv, pid, W = [], [], [], [], []; o = 0; zs = np.arange(B.L["ankle_z"] - 0.012, top, 0.012); A = np.linspace(0, 2 * np.pi, n, endpoint=False) + np.pi / 2
    for k, h in enumerate("lr"):
        own = np.array([b.endswith("_" + h) and b.startswith(("thigh", "calf", "foot", "ball")) for b in B.bones]); T = B.tri[(B.W[:, own].sum(1) > 0.25)[B.tri].all(1)]; q = B.co[T]; R = np.zeros((len(zs), n)); C_ = np.zeros((len(zs), 2))
        for i, z in enumerate(zs):
            e = np.concatenate([np.stack([q[:, a], q[:, (a + 1) % 3]], 1) for a in range(3)]); up = (e[:, 0, 2] - z) * (e[:, 1, 2] - z) < 0; e = e[up]; t = (z - e[:, 0, 2]) / (e[:, 1, 2] - e[:, 0, 2]); p = e[:, 0, :2] + (e[:, 1, :2] - e[:, 0, :2]) * t[:, None]; near = np.linalg.norm(p - np.median(p, 0), axis=1) < 0.11; p = p[near]; c = 0.5 * (p.min(0) + p.max(0)); a = np.arctan2(p[:, 1] - c[1], p[:, 0] - c[0]); r = np.hypot(*(p - c).T); j = np.argsort(a); C_[i] = c; R[i] = np.interp(A, a[j], r[j], period=2 * np.pi)
        from scipy import ndimage as ND
        R = ND.gaussian_filter1d(ND.gaussian_filter1d(R, 1.0, axis=1, mode="wrap"), 1.2, axis=0) + 0.0032; C_ = ND.gaussian_filter1d(C_, 1.0, axis=0); sag = 0.0011 * np.sin(zs[:, None] * 190 + 2.2 * np.sin(A + k) + 1.3 * np.sin(2 * A)) * np.exp(-((zs[:, None] - zs[0] - 0.05) / 0.055) ** 2) * 1.6; R = (R + sag) * (1 - 0.45 * np.clip((zs[:, None] - top + 0.075) / 0.07, 0, 1) ** 1.5)          # it slips into small rings above the shoe
        x = np.column_stack([(C_[:, :1] + R * np.cos(A)).ravel(), (C_[:, 1:] + R * np.sin(A)).ravel(), np.repeat(zs, n)]); d, j = cKDTree(B.co[np.unique(T)]).query(x, k=5); w = 1 / (d + 0.002) ** 2; w /= w.sum(1, keepdims=True); w = np.einsum("nk,nkb->nb", w, B.W[np.unique(T)][j]); G = np.arange(len(zs) * n).reshape(-1, n); u = np.arange(n + 1) / n * 0.31
        for i in range(len(zs) - 1):
            for a in range(n):
                b = (a + 1) % n; F += [[o + G[i, a], o + G[i, b], o + G[i + 1, b]], [o + G[i, a], o + G[i + 1, b], o + G[i + 1, a]]]; U = lambda aa, ii: (u[aa] + 0.5 * k, zs[ii]); uv += [[U(a, i), U(a + 1, i), U(a + 1, i + 1)], [U(a, i), U(a + 1, i + 1), U(a, i + 1)]]; pid += [k, k]
        X.append(x); W.append(w); o += len(x)
    X, W = np.vstack(X), np.vstack(W); m = dict(x=X.copy(), bind=X.copy(), W=W / W.sum(1, keepdims=True), F=np.array(F), uv=np.array(uv), uvv=np.zeros((len(X), 2)), pid=np.array(pid), panels=np.array(["leg_l", "leg_r"]), edges={}, thick=0.003)
    q = s.sheet("breeks", m, 0.0150); q["bind"] = q["x"]; q["T"] = {s.i0: lbs(B.skinmats(s.idle), q["W"], q["x"])}


def hang(s, n, wz, fem, short=False):
    """Skirt (skirt.py) or coat tails (fold.py)."""
    q = s.g[n]; B = s.B; y = q["T"][s.i0]; arms = [B.bi[b] for b in B.bones if b.startswith(("upperarm", "lowerarm", "hand"))]; free = q["W"][:, arms].sum(1) < 0.2; ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1)); f = ss((wz - 0.015 - y[:, 2]) / 0.09) * free
    if short:                                                                    # the round skirt of before (see dress)
        low = free & (y[:, 2] < wz - 0.3); c = np.array([0, np.median(y[low, 1])]); y[:, :2] += (y[:, :2] - c) * (0.22 * ss((wz - y[:, 2]) / (wz - y[low, 2].min())) * free)[:, None]
    elif fem:                                                                    # her skirt has a cut and weights of its own
        import skirt as SK
        q["T"][s.i0] = y = SK.cut(B, y, free, wz); q["W"] = SK.weights(B, y, q["W"], f); q["bind"] = unlbs(B.skinmats(s.idle), q["W"], y); return
    q["W"], q["bind"] = FO.iron(B, B.skinmats(s.idle), y, q["F"], FO.over_the_knee(B, y, q["W"], f), np.clip(f * 3, 0, 1), FO.KEYS_F if fem else FO.KEYS, rounds=6)


def drawn(s, n, under, fem):
    """A shawl or a fleece on the shoulders: it starts with the weights of the dress under it and is then fitted over dress and arms through the clips."""
    q = s.g[n]; B = s.B; y = q["T"][s.i0]; m = s.g[under]; z = m["T"][s.i0]; A = fitw.adj(q["F"], len(y)); S = B.skinmats(s.idle); d, i = cKDTree(z).query(y, k=24); w = np.exp(-((d - d[:, :1]) / 0.03) ** 2); w /= w.sum(1, keepdims=True); V = np.einsum("nk,nkb->nb", w, m["W"][i]); fore = [B.bi[b] for b in B.bones if b.startswith(("lowerarm", "hand"))]
    for h in "lr":                                                               # never with the forearm
        k = [i_ for i_ in fore if B.bones[i_].endswith("_" + h)]; V[:, B.bi["upperarm_" + h]] += V[:, k].sum(1); V[:, k] = 0
    for _ in range(40):
        V = 0.5 * V + 0.5 * A(V)
    free = np.ones(len(y))
    if fem:                                                                      # where the brooch holds the two laps together they are one piece on the breast: nothing pulls them apart
        dp = np.linalg.norm(y - s.pin, axis=1); t = np.clip((dp - 0.045) / 0.13, 0, 1); free = t * t * (3 - 2 * t); br = np.zeros(V.shape[1]); br[B.bi["spine_03"]] = 1; V = V * free[:, None] + br * (1 - free[:, None])
    bones = ["pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "neck_01"]; V[:, [B.bi[b] for b in B.bones if b not in bones]] = 0; V /= V.sum(1, keepdims=True); q["W"] = V
    q["W"], q["bind"] = FO.fit(B, S, y, q["F"], V, free, bones, FO.KEYS_F if fem else FO.KEYS, FO.legs(B, ("upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r"), [(m["bind"], m["F"], m["W"])]), r=0.06, hit=40, fall=0.4, tear=2.0, it=220, reach=0.12, rad=0.025, gap=0.009, name=n, exact=True, prior=1.0)


def dress(cid, shawl=None, short=False):
    """short: only the shawl is wanted, draped and fitted over the plain round kirtle; that drape was looked at and approved, and must not change with the skirt."""
    if cid == "islander_gaelwoman" and shawl is None and not short:
        shawl = dress(cid, short=True)
    s = Wear(cid); g = BD.load_drape(cid); B, L = s.B, s.B.L; J = np.load(os.path.join(C.CACHE, cid + "_m.npz")); arms = [B.bi[b] for b in B.bones if b.startswith(("upperarm", "lowerarm", "hand"))]; t0 = time.time(); nk = B.H("neck_01"); fem = "kirtle" in g
    by, bw = ring(B, J, "belt"); wz = float(np.median(by[:, 2])); kn = B.H("calf_l")[2]
    for n in ("mask", "kerchief", "kertail"):
        g.pop(n, None)
    g.pop("apron", None) if cid != "islander_woman" else None
    if "jerkin" in g:
        BD.round_hem(g["jerkin"])
    main = next(n for n in MAIN if n in g); S0 = B.skinmats(s.start); m = g[main]
    unpleat(m, wz, sew=fem)
    hem = L["ankle_z"] + (0.17 if short else 0.075) if fem else kn + 0.07                               # a kirtle to the ankle bone (shorter, it cannot reach over the knees and down the shins when she sits); the men's coats a hand above the knee
    pan = np.zeros(len(m["x"]), int); pan[m["F"].ravel()] = np.repeat(m["pid"], 3); sk = np.array([not str(p).startswith("sleeve") for p in m["panels"]]); BD.trim(m, np.where(sk[pan], m["bind"][:, 2] - hem, 1.0), pan, 0.0040)
    q = s.sheet(main, m, 0.0165 if fem else 0.0155); s.armholes(main); x, W = q["x"], q["W"]; arm = W[:, arms].sum(1); belt = (np.abs(x[:, 2] - wz) < 0.014) & (arm < 0.2); neck = (np.hypot(x[:, 0], x[:, 1] - nk[1]) < 0.12) & (x[:, 2] > nk[2] - 0.05)
    s.sim(main, (x[:, 2] > wz - 0.014) | (arm > 0.2), first=belt | neck, only_idle=True); s.unfold(main, wz + 0.03); hang(s, main, wz, fem, short); lay = [main]; free = (q["T"][s.i0][:, 2] < wz - 0.03) & (arm < 0.2); hem = np.percentile(q["T"][s.i0][free][:, 2], 3)
    for n in ("jerkin", "mail"):
        if n in g:
            q = s.sheet(n, g[n], 0.0165); s.carry(n); s.lie(n, lay, reach=0.07, smooth=16); lay.append(n)
    if "apron" in g:
        pinafore(s, main, wz)
    for n in ("sash", "bandolier"):
        if n in g:
            q = s.sheet(n, g[n], 0.0140 if n == "sash" else 0.0120); s.carry(n); s.lie(n, [k for k in lay if k != "sash"], reach=0.06, smooth=12); lay.append(n)
    if "cape" in g:
        q = s.sheet("cape", g["cape"], 0.0150); s.carry("cape"); s.lie("cape", lay, reach=0.06, smooth=26)
        import scarf as SC
        q = s.sheet("hood", gusset(SC.slack(g["hood"], B)), 0.0110); s.carry("hood"); y = q["T"][s.i0]; H = q["W"].copy(); s.lie("hood", ("cape",), reach=0.02, smooth=10); hz = (B.skinmats(s.idle)[B.bi["head"]] @ np.r_[B.H("head"), 1])[2]; a = np.clip((y[:, 2] - (hz - 0.06)) / 0.05, 0, 1)[:, None]; h = np.zeros_like(H); h[:, B.bi["head"]] = 1; V = q["W"] * (1 - a) + h * a; A = fitw.adj(q["F"], len(V))
        for _ in range(8):
            V = 0.5 * V + 0.5 * A(V)
        q["W"] = top4(V); q["bind"] = unlbs(B.skinmats(s.idle), q["W"], y)
    if "aventail" in g:
        q = s.sheet("aventail", g["aventail"], 0.0110); x = q["x"]; q["W"][:] = 0; q["W"][:, B.bi["head"]] = 1; s.sim("aventail", x[:, 2] > np.quantile(x[:, 2], 0.90), under=tuple(lay), only_idle=True, bend=2e-6, density=6.0); s.unfold("aventail", -9.0, rounds=8, more=40)          # its corners had rolled up
        low = q["T"][s.i0][:, 2]; H = q["W"].copy(); s.lie("aventail", lay, reach=0.02, smooth=6); a = np.clip((low - np.quantile(low, 0.05)) / 0.07, 0, 1)[:, None]; q["W"] = top4(q["W"] * (1 - a) * 0.6 + H * (0.4 + 0.6 * a)); q["bind"] = unlbs(B.skinmats(s.idle), q["W"], q["T"][s.i0])
    if "breeks" in g:
        BD.slim_breeks(s.D, g, np.percentile(g[main]["bind"][:, 2], 0.5)); m = g["breeks"]; m["x"] = lbs(S0, m["W"], m["bind"]); q = s.sheet("breeks", m, 0.0170); q["bind"] = unlbs(S0, q["W"], q["x"]); q["T"] = {s.i0: lbs(B.skinmats(s.idle), q["W"], q["bind"])}; s.slim("breeks", hem, 0.85)
    if shawl:
        s.g["cloak"] = shawl
    elif "cloak" in g:
        px, pw = ring(B, J, "brooch" if fem else "cloak_toggle"); pin = lbs(S0, pw, px).mean(0); s.pin = lbs(B.skinmats(s.idle), pw, px).mean(0); m = g["cloak"]
        if fem:                                                                  # no long cloak: a shawl to the elbow, its corners rounded, pinned on the breast
            u = m["uvv"]; top = u[:, 1].max(); f = 0.47 - (top - u[:, 1]) - 0.13 * np.clip((np.abs(u[:, 0]) - 0.18) / 0.35, 0, 1) ** 2; BD.trim(m, f, np.zeros(len(u), int), 0.0040)
        c = s.sheet("cloak", m, 0.0165 if fem else 0.020); x = c["x"]; m = s.g[main]; d, i = cKDTree(m["x"]).query(x, k=8); w = 1 / (d + 0.01); w /= w.sum(1, keepdims=True); c["W"] = top4(np.einsum("nk,nkb->nb", w, m["W"][i])); hold = (np.linalg.norm(x - pin, axis=1) < 0.055) | (x[:, 2] > nk[2] + 0.005) & (x[:, 1] > nk[1])
        s.sim("cloak", hold, under=(main,), arms=30, bend=5e-5, density=0.7, only_idle=True); s.unfold("cloak", -9.0, rounds=0, more=16, keep=np.linalg.norm(x - pin, axis=1) < 0.17); drawn(s, "cloak", main, fem)
    if short:
        return s.g["cloak"]
    if fem:
        stockings(s)
        import scarf as SC
        q = s.sheet("kerchief", SC.scarf(B, gusset), 0.0064); q["T"] = {s.i0: lbs(B.skinmats(s.idle), q["W"], q["x"])}; q["bind"] = q["x"]
    P = {}
    for n, q in s.g.items():
        for k in ("F", "uv", "pid", "W", "bind", "x"):
            P[f"{n}.{k}"] = q[k]
        P[f"{n}.idle"] = q["T"][s.i0]; P[f"{n}.panels"] = np.array(q["panels"]); P[f"{n}.edges"] = np.array(json.dumps(q["edges"])); P[f"{n}.thick"] = np.array(q["thick"])
        for k in ("x", "F", "uv", "pid", "bind"):                                 # the dense sheet, for the finest folds
            P[f"{n}.hi_{k}"] = q["src"][k]
    np.savez_compressed(os.path.join(C.CACHE, cid + "_w.npz"), names=np.array(list(s.g)), i0=np.array(s.i0[0]), **P); print(f"[wear] {cid} {time.time() - t0:.0f} s  " + ", ".join(f"{n} {len(q['F'])}" for n, q in s.g.items()), flush=True)
    return s


if __name__ == "__main__":
    for c_ in sys.argv[1].split(","):
        dress(C.full(c_))

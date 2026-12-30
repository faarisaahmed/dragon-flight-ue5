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


class Wear:
    def __init__(s, cid):
        s.cid = cid; s.D = Dresser(cid); s.D.use_real_head(); s.B = s.D.B; s.g = {}; s.P = {}
        f = "_f" if cid in ("islander_woman", "islander_gaelwoman") else ""; s.note = []; s.seq = [(c + (f if c in ("idle", "walk", "run") else ""), k if not (f and c == "run") else (0, 4, 8, 12, 16, 20), h) for c, k, h in SEQ]
        s.i0 = (s.seq[0][0], 0); s.seq = s.seq if cid.endswith('gaelwoman') else [q for q in s.seq if q[2] != 'loop' and q[2] != 'play']; s.idle = s.B.clip_loc(*s.i0); s.start = s.B.drape_loc(s.D.k); P0, N0 = floor(np.zeros(2), 1.1, 0.03); s.G = P0, N0

    def sheet(s, n, q, h, size=None):
        F, uv, pid, A = RM.remesh(q["F"], q["uv"], q["pid"], dict(x=q["x"], W=q["W"]), h, size=size); W = A["W"]; W /= W.sum(1, keepdims=True)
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


def dress(cid):
    s = Wear(cid); g = BD.load_drape(cid); B, L = s.B, s.B.L; J = np.load(os.path.join(C.CACHE, cid + "_m.npz")); arms = [B.bi[b] for b in B.bones if b.startswith(("upperarm", "lowerarm", "hand"))]; t0 = time.time(); nk = B.H("neck_01")
    by, bw = ring(B, J, "belt"); wz = float(np.median(by[:, 2])); at = lambda b: (B.skinmats(s.start)[B.bi[b]] @ np.r_[B.H(b), 1])[:3]
    if "jerkin" in g:
        BD.round_hem(g["jerkin"])
    if "mask" in g:
        g.pop("mask")
    if "kirtle" in g:                                                           # a working woman's kirtle ends over the ankle bone, clear of heel and grass
        m = g["kirtle"]; pan = np.zeros(len(m["x"]), int); pan[m["F"].ravel()] = np.repeat(m["pid"], 3); sk = np.array([not str(p).startswith("sleeve") for p in m["panels"]]); BD.trim(m, np.where(sk[pan], m["bind"][:, 2] - (L["ankle_z"] + 0.085), 1.0), pan, 0.0095)
    if "apron" in g:
        m = g["apron"]; pan = np.zeros(len(m["x"]), int); pan[m["F"].ravel()] = np.repeat(m["pid"], 3); BD.trim(m, wz + 0.006 - m["bind"][:, 2], pan, 0.0095)
    main = next(n for n in MAIN if n in g); S0 = B.skinmats(s.start)
    q = s.sheet(main, g[main], 0.0165 if main == "kirtle" else 0.0155); s.armholes(main); x, W = q["x"], q["W"]; arm = W[:, arms].sum(1); belt = (np.abs(x[:, 2] - wz) < 0.014) & (arm < 0.2); neck = (np.hypot(x[:, 0], x[:, 1] - nk[1]) < 0.12) & (x[:, 2] > nk[2] - 0.05)
    s.sim(main, (x[:, 2] > wz - 0.014) | (arm > 0.2), first=belt | neck); s.unfold(main, wz + 0.03)
    free = (q["T"][s.i0][:, 2] < wz - 0.03) & (arm < 0.2); s.skirt(main, free, wz, **(dict(calf=0.85, back=0.96, side=0.75) if main == "kirtle" else dict(calf=0.25, sag=0.16))); hem = np.percentile(q["T"][s.i0][free][:, 2], 3); s.shapes(main); lay = [main]
    for n in ("jerkin", "mail"):
        if n in g:
            q = s.sheet(n, g[n], 0.0165); s.carry(n); s.lie(n, lay, reach=0.07, smooth=16); lay.append(n)
    if "apron" in g:
        q = s.sheet("apron", g["apron"], 0.0175); s.sim("apron", q["x"][:, 2] > wz - 0.012, under=(main,)); s.skirt("apron", np.ones(len(q["x"]), bool), wz, calf=0.85, back=0.96, side=0.75)
        m = s.g[main]; y = q["T"][s.i0]; z = m["T"][s.i0]; leg = np.nonzero(m["W"][:, [B.bi[b] for b in B.bones if b.split("_")[0] not in ("pelvis", "spine", "thigh", "calf")]].sum(1) < 0.01)[0]; d, i = cKDTree(z[leg]).query(y, k=6); i = leg[i]; w = 1 / (d + 0.004); w /= w.sum(1, keepdims=True); W = np.einsum("nk,nkb->nb", w, m["W"][i]); A = fitw.adj(q["F"], len(y))
        for _ in range(8):
            W = 0.5 * W + 0.5 * A(W)
        W = np.maximum(W - np.sort(W, 1)[:, -5][:, None], 0); n = BD.unit(np.einsum("nk,nkj->nj", w, vnormals(z, m["F"])[i]))          # it lies on the skirt: one field of weights for both, and some ease
        y = y + n * (0.012 * np.clip((wz - 0.03 - y[:, 2]) / 0.12, 0, 1))[:, None]; q["T"][s.i0] = y; q["W"] = top4(W); q["bind"] = unlbs(B.skinmats(s.idle), q["W"], y); s.shapes("apron")
    for n in ("sash", "bandolier"):
        if n in g:
            q = s.sheet(n, g[n], 0.0140 if n == "sash" else 0.0120); s.carry(n); s.lie(n, [k for k in lay if k != "sash"], reach=0.06, smooth=12); lay.append(n)
    if "cape" in g:
        q = s.sheet("cape", g["cape"], 0.0150); s.carry("cape"); s.lie("cape", lay, reach=0.06, smooth=26)
        q = s.sheet("hood", g["hood"], 0.0120); s.carry("hood"); y = q["T"][s.i0]; H = q["W"].copy(); s.lie("hood", ("cape",), reach=0.02, smooth=10); hz = (B.skinmats(s.idle)[B.bi["head"]] @ np.r_[B.H("head"), 1])[2]; a = np.clip((y[:, 2] - (hz - 0.06)) / 0.05, 0, 1)[:, None]; h = np.zeros_like(H); h[:, B.bi["head"]] = 1; V = q["W"] * (1 - a) + h * a; A = fitw.adj(q["F"], len(V))
        for _ in range(8):
            V = 0.5 * V + 0.5 * A(V)
        q["W"] = top4(V); q["bind"] = unlbs(B.skinmats(s.idle), q["W"], y)
    if "aventail" in g:
        q = s.sheet("aventail", g["aventail"], 0.0110); x = q["x"]; q["W"][:] = 0; q["W"][:, B.bi["head"]] = 1; s.sim("aventail", x[:, 2] > np.quantile(x[:, 2], 0.90), under=tuple(lay), only_idle=True, bend=2e-6, density=6.0); s.unfold("aventail", -9.0, rounds=8, more=40)          # its corners had rolled up
        low = q["T"][s.i0][:, 2]; H = q["W"].copy(); s.lie("aventail", lay, reach=0.02, smooth=6); a = np.clip((low - np.quantile(low, 0.05)) / 0.07, 0, 1)[:, None]; q["W"] = top4(q["W"] * (1 - a) * 0.6 + H * (0.4 + 0.6 * a)); q["bind"] = unlbs(B.skinmats(s.idle), q["W"], q["T"][s.i0])
    if "breeks" in g:
        BD.slim_breeks(s.D, g, np.percentile(g[main]["bind"][:, 2], 0.5)); m = g["breeks"]; m["x"] = lbs(S0, m["W"], m["bind"]); q = s.sheet("breeks", m, 0.0170); q["bind"] = unlbs(S0, q["W"], q["x"]); q["T"] = {s.i0: lbs(B.skinmats(s.idle), q["W"], q["bind"])}; s.slim("breeks", hem)
    if "cloak" in g:
        px, pw = ring(B, J, "brooch" if cid.endswith("gaelwoman") else "cloak_toggle"); pin = lbs(S0, pw, px).mean(0); c = s.sheet("cloak", g["cloak"], 0.020); x = c["x"]; m = s.g[main]; d, i = cKDTree(m["x"]).query(x, k=8); w = 1 / (d + 0.01); w /= w.sum(1, keepdims=True); c["W"] = np.einsum("nk,nkb->nb", w, m["W"][i]); A = fitw.adj(c["F"], len(x))
        for _ in range(12):
            c["W"] = 0.5 * c["W"] + 0.5 * A(c["W"])
        c["W"] = top4(c["W"]); hold = (np.linalg.norm(x - pin, axis=1) < 0.055) | (x[:, 2] > nk[2] + 0.005) & (x[:, 1] > nk[1])
        s.sim("cloak", hold, under=(main,), arms=30, bend=5e-5, density=0.7); s.unfold("cloak", -9.0, rounds=0, more=16, keep=np.linalg.norm(x - pin, axis=1) < 0.17); s.solve("cloak", np.ones(len(x), bool), CLOAK, through=False); V = c["W"].copy(); y = c["T"][s.i0]; s.lie("cloak", (main,), reach=0.03, smooth=30); sz = (B.skinmats(s.idle)[B.bi["upperarm_l"]] @ np.r_[B.H("upperarm_l"), 1])[2]
        a = np.clip((y[:, 2] - (sz - 0.15)) / 0.13, 0, 1); a = (a * a * (3 - 2 * a))[:, None]; V = V * (1 - a) + c["W"] * a                                    # on the shoulders it goes with the dress under it
        for d, k in (("l", 1), ("r", -1)):                                       # its sides give way to the elbows
            e = (B.skinmats(s.idle)[B.bi["lowerarm_" + d]] @ np.r_[B.H("lowerarm_" + d), 1])[:3]; t = np.clip((y[:, 0] * k - 0.10) / 0.13, 0, 1) * np.clip((sz + 0.02 - y[:, 2]) / 0.12, 0, 1) * np.clip((y[:, 2] - e[2] + 0.30) / 0.22, 0, 1); t = (0.22 * t * t * (3 - 2 * t))[:, None]; V *= 1 - t; V[:, B.bi["upperarm_" + d]] += t[:, 0]
        # it lies on the dress and the sleeves: near them it goes with them, a little with the arm under it, and has 2 cm of ease
        Sx = B.skinmats(s.idle); z = m["T"][s.i0]; ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1)); arm = [B.bi[b + d] for b in ("upperarm_", "lowerarm_") for d in "lr"]; near = lambda ids, k: (lambda d, i: (d[:, 0], (lambda w: w / w.sum(1, keepdims=True))(1 / (d + 0.01)), ids[i]))(*cKDTree(z[ids]).query(y, k=k))
        de, we, ie = near(np.arange(len(z)), 16); da, wa, ia = near(np.nonzero(m["W"][:, arm].sum(1) > 0.5)[0], 12); D_, A_ = np.einsum("nk,nkb->nb", we, m["W"][ie]), np.einsum("nk,nkb->nb", wa, m["W"][ia]); u = y - (z[ie] * we[..., None]).sum(1); u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-6)
        t = (0.3 * ss((0.09 - da) / 0.075))[:, None]; V = V * (1 - t) + A_ * t; h = ss((y[:, 2] - (sz - 0.35)) / 0.15); t = (ss((0.07 - de) / 0.05) * (0.5 + 0.4 * h))[:, None]; V = V * (1 - t) + D_ * t; nd, nj = cKDTree(y).query(y, k=60); g_ = np.exp(-(nd / 0.03) ** 2); g_ /= g_.sum(1, keepdims=True)
        for _ in range(2):
            V, u = np.einsum("nk,nkb->nb", g_, V[nj]), np.einsum("nk,nkb->nb", g_, u[nj])
        y = y + u * (0.02 * ss((0.10 - de) / 0.08))[:, None]; c["T"][s.i0] = y; V = np.maximum(V - np.sort(V, 1)[:, -5][:, None], 0)
        c["W"] = top4(V); c["bind"] = unlbs(B.skinmats(s.idle), c["W"], y); s.shapes("cloak")
    for n in ("kerchief", "kertail"):
        if n in g:                                                              # they sit well: kept as they are (make.py)
            pass
    P = {}
    for n, q in s.g.items():
        for k in ("F", "uv", "pid", "W", "bind", "x"):
            P[f"{n}.{k}"] = q[k]
        P[f"{n}.idle"] = q["T"][s.i0]; P[f"{n}.panels"] = np.array(q["panels"]); P[f"{n}.edges"] = np.array(json.dumps(q["edges"])); P[f"{n}.thick"] = np.array(q["thick"])
        for k, v in q.get("shape", {}).items():
            P[f"{n}.sh_{k}"] = v
        for k in ("x", "F", "uv", "pid", "bind"):                                 # the dense sheet, for the finest folds
            P[f"{n}.hi_{k}"] = q["src"][k]
    np.savez_compressed(os.path.join(C.CACHE, cid + "_w.npz"), names=np.array(list(s.g)), i0=np.array(s.i0[0]), **P); print(f"[wear] {cid} {time.time() - t0:.0f} s  " + ", ".join(f"{n} {len(q['F'])}" for n, q in s.g.items()), flush=True)
    return s


if __name__ == "__main__":
    for c_ in sys.argv[1].split(","):
        dress(C.full(c_))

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
WGT = dict(idle=4, walk=1.6, run=0.7, creep=1.0, net_throw=0.6, fall_back=0.35, sit=2.6, cower=1.8, kneel_tend=1.8)
KEYS = ("sit", "cower", "kneel_tend")
SKIRT = ("pelvis", "spine_01", "thigh_l", "thigh_r", "calf_l", "calf_r")
CLOAK = ("pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "thigh_l", "thigh_r")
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
        s.i0 = (s.seq[0][0], 0); s.idle = s.B.clip_loc(*s.i0); s.start = s.B.drape_loc(s.D.k); P0, N0 = floor(np.zeros(2), 1.1, 0.03); s.G = P0, N0

    def sheet(s, n, q, h, size=None):
        F, uv, pid, A = RM.remesh(q["F"], q["uv"], q["pid"], dict(x=q["x"], W=q["W"]), h, size=size); W = A["W"]; W /= W.sum(1, keepdims=True)
        X2 = np.zeros((len(W), 2)); X2[F.ravel()] = (uv + pid[:, None, None] * [10.0, 0]).reshape(-1, 2)
        s.g[n] = dict(F=F, uv=uv, pid=pid, W=W, x=A["x"], X2=X2, panels=[str(p) for p in q["panels"]], edges=q["edges"], thick=q["thick"], src=q); return s.g[n]

    def sim(s, n, hold, under=(), bend=2.2e-5, density=0.5, thick=None, sub=14, arms=0, first=None):
        """All sequences for one garment, four at a time. hold: points that go with their bones; under: sheets already simulated; arms: frames during
        which the forearms are not in the way (-1: never)."""
        q = s.g[n]; s.job = dict(n=n, ids=np.nonzero(hold)[0], under=under, bend=bend, density=density, thick=thick or q["thick"] + 0.0015, sub=sub, arms=arms)
        q["bind"] = unlbs(s.B.skinmats(s.start), q["W"], q["x"]); out, s.P[n] = {}, {}; t0 = time.time()
        s.job["ids"] = s.job["ids"] if first is None else np.nonzero(first)[0]; _, tr, at, _ = one((s, 0)); s.job["ids"] = np.nonzero(hold)[0]; s.P[n]["idle"] = tr; T0 = tr[-1].astype(float); out[(s.seq[0][0], s.seq[0][1][0])] = T0; q["bind"] = unlbs(s.B.skinmats(s.idle), q["W"], T0); s.job["x0"] = T0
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
        w = W0[:, bi].copy(); w /= np.maximum(w.sum(1, keepdims=True), 1e-9); fr = free[:, None].astype(float); extra = {}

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
        for _ in range(3):
            w = np.where(free[:, None], 0.5 * w + 0.5 * A(w), w)
        W = full(w); 
        for _ in range(10):                                                  # one field from the free part into the part that goes with the body
            band = (A(free[:, None].astype(float))[:, 0] > 0.02) & (A((~free)[:, None].astype(float))[:, 0] > 0.02); W = np.where(band[:, None], A(W), W)
        q["W"] = top4(W); q["bind"] = unlbs(Si, q["W"], T[s.i0]); e = {}
        for k, S in Ss.items():
            e.setdefault(k[0], []).append(np.linalg.norm(lbs(S, q["W"], q["bind"]) - T[k], axis=1)[free])
        print(f"   {n} weights: mm from the cloth, mean/p95 " + ", ".join(f"{k} {1000 * np.mean(v):.0f}/{1000 * np.percentile(v, 95):.0f}" for k, v in e.items()) + "; % with a leg through " + ", ".join(f"{k} {v:.1f}" for k, v in bad.items()), flush=True)

    def shapes(s, n, most=0.6):
        """What skinning leaves over in the three crouched clips, as offsets of the bind pose."""
        q = s.g[n]; B = s.B; q["shape"] = {k: unlbs(B.skinmats(B.clip_loc(k, f)), q["W"], q["T"][(k, f)]) - q["bind"] for k, f in (("sit", 60), ("cower", 60), ("kneel_tend", 20))}

    def lie(s, n, below, reach=0.05, smooth=10):
        """A sheet that lies on others goes with the very cloth under it."""
        q = s.g[n]; X = np.vstack([s.g[u]["T"][s.i0] for u in below]); W = np.vstack([s.g[u]["W"] for u in below]); x = q["T"][s.i0]; d, i = cKDTree(X).query(x, k=8); w = 1 / (d + 0.006); w /= w.sum(1, keepdims=True); V = np.einsum("nk,nkb->nb", w, W[i])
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


def dress(cid):
    s = Wear(cid); g = BD.load_drape(cid); B, L = s.B, s.B.L; J = np.load(os.path.join(C.CACHE, cid + "_m.npz")); arms = [B.bi[b] for b in B.bones if b.startswith(("upperarm", "lowerarm", "hand"))]; wz = L["waist_z"] - 0.012; t0 = time.time()
    main = next(n for n in MAIN if n in g); q = s.sheet(main, g[main], 0.0165); x, W = q["x"], q["W"]; arm = W[:, arms].sum(1); nk = B.H("neck_01"); belt = (np.abs(x[:, 2] - wz) < 0.014) & (arm < 0.2)
    neck = (np.hypot(x[:, 0], x[:, 1] - nk[1]) < 0.12) & (x[:, 2] > nk[2] - 0.05)
    s.sim(main, (x[:, 2] > wz - 0.014) | (arm > 0.2), first=belt | neck)
    free = (q["T"][s.i0][:, 2] < wz - 0.03) & (arm < 0.2); s.solve(main, free); s.shapes(main)
    if "cloak" in g:
        names = [p["name"] if isinstance(p, dict) else p for p in json.loads(str(J["outfit0.parts"]))]; f = np.isin(J["outfit0.part"], [i for i, n in enumerate(names) if n in ("brooch", "cloak_toggle")]); pin = J["outfit0.x"][np.unique(J["outfit0.F"][f])].mean(0); pw = J["outfit0.W"][np.unique(J["outfit0.F"][f])].mean(0); pin = lbs(B.skinmats(s.start), pw[None].astype(float), pin[None].astype(float))[0]
        c = s.sheet("cloak", g["cloak"], 0.020); x = c["x"]; m = s.g[main]; my = unlbs(B.skinmats(s.start), m["W"], m["x"]); 
        d, i = cKDTree(m["x"]).query(x, k=8); w = 1 / (d + 0.01); w /= w.sum(1, keepdims=True); c["W"] = top4(np.einsum("nk,nkb->nb", w, m["W"][i])); A = fitw.adj(c["F"], len(x))
        for _ in range(12):
            c["W"] = 0.5 * c["W"] + 0.5 * A(c["W"])
        c["W"] = top4(c["W"]); hold = (np.linalg.norm(x - pin, axis=1) < 0.055) | (x[:, 2] > nk[2] + 0.005) & (x[:, 1] > nk[1])
        print("   cloak held:", int(hold.sum()))
        s.sim("cloak", hold, under=(main,), arms=-1 if False else 30, bend=5e-5, density=0.7); s.solve("cloak", ~hold, CLOAK, through=False); s.shapes("cloak")
    print(f"[wear] {cid} {time.time() - t0:.0f} s", flush=True)
    return s

"""Round four: how the skirt or the coat really lies when somebody sits, crouches or kneels.

  bl.py --cmd <C.PY> Tools/Photoreal/people/settle.py <id>[,<id>] [--look folder]      <id>_w.npz (wear.py) + <id>_c.npz (cull.py) -> <id>_c.npz with pose shapes

Bones alone turn a skirt like a board: it stands off the thigh, is drawn like rubber between a raised and a lowered knee, and does not lie on the ground.
Here the garment is let down as cloth from standing into each of the three poses, over body, breeches, forearms, hands and ground (the arms come last, so that they
lie on the cloth and not in it), and what plain skinning leaves over is kept as a shape in the bones' rest pose: pose_sit, pose_cower, pose_kneel_tend. All that lies
on the garment (apron, hem, jerkin's edge) is carried by it, and what hangs at the belt goes along as a stiff piece. poses.py says how much of each shape a
pose of the bones asks for; without the shapes the files play as before.
"""
import json
import os
import sys
import time

import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
import fitw  # noqa: E402
from body import lbs, lbs_n, unlbs, vnormals  # noqa: E402
from cloth import Cloth  # noqa: E402
from drape import Dresser  # noqa: E402
from seat import between  # noqa: E402

np.seterr(all="ignore")
POSES = {"sit": 60, "cower": 60, "kneel_tend": 20}
ARM = ("clavicle", "upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")
unit = lambda a: a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


def flat(x, F):
    """Every triangle laid flat by itself: the rest shape is the cloth as it hangs in idle, without its folds' bends."""
    a, b, c = x[F[:, 0]], x[F[:, 1]], x[F[:, 2]]; e = b - a; l = np.linalg.norm(e, axis=1); u = e / np.maximum(l, 1e-9)[:, None]; d = c - a; p = (d * u).sum(1); q = np.linalg.norm(d - u * p[:, None], axis=1)
    return np.stack([np.zeros((len(F), 2)), np.column_stack([l, 0 * l]), np.column_stack([p, np.maximum(q, 1e-5)])], 1)


def ground(B, S, pose, D):
    """Cloud of the ground. Seated he is let down until his seat touches it (kit.py and the game do so), so for the cloth it lies at the seat, and at the feet where they stand."""
    P = lbs(S, D.W, D.co); c = (S[B.bi["pelvis"]] @ np.r_[B.H("pelvis"), 1])[:3]; k = np.hypot(P[:, 0] - c[0], P[:, 1] - c[1]) < 0.16; hs = max(np.percentile(P[k, 2], 0.5) - 0.012, 0.0) if pose == "sit" else 0.0; f = 0.5 * sum((S[B.bi["foot_" + d]] @ np.r_[B.H("foot_" + d), 1])[:3] for d in "lr")
    a = np.arange(-1.15, 1.15, 0.025); X, Y = np.meshgrid(a + c[0], a + c[1]); v = f[:2] - c[:2]; L = max(np.linalg.norm(v), 0.2); t = np.clip(((X - c[0]) * v[0] + (Y - c[1]) * v[1]) / L / L, 0, 1); Z = hs * (1 - t * t * (3 - 2 * t))
    return np.column_stack([X.ravel(), Y.ravel(), Z.ravel()]), np.tile([0, 0, 1.0], (X.size, 1)), hs


def pose_path(B, clip, frame):
    """From idle into the pose: the legs go down while the hands are held high before the face, then the arms come down to their place."""
    a, e, up = B.clip_loc("idle", 0), B.clip_loc(clip, frame), B.clip_loc("cower", 60); arm = np.array([b.startswith(ARM) for b in B.bones]); s = lambda t: (lambda u: u * u * (3 - 2 * u))(np.clip(t, 0, 1)); memo = {}

    def S(f):
        k = round(float(f), 3)
        if k not in memo:
            if len(memo) > 6:
                memo.clear()
            legs = between(a, e, s((k - 12) / 62)); hands = between(a, up, s(k / 24)) if k < 76 else between(up, e, s((k - 76) / 30)); legs[arm] = hands[arm]; memo[k] = B.skinmats(legs)
        return memo[k]
    return S, 150


def let_down(D, w, main, pose, wz, bend, density, thick):
    B = D.B; q = w[main]; F, W, x = q["F"], q["W"], q["x"]; S, L = pose_path(B, pose, POSES[pose]); x0 = lbs(S(0), W, x); arms = [B.bi[b] for b in B.bones if b.startswith(ARM[1:])]
    hold = (q["idle"][:, 2] > wz - 0.012) | (W[:, arms].sum(1) > 0.2); ids = np.nonzero(hold)[0]; c = Cloth.worn(x0.copy(), F, flat(q["idle"], F), np.column_stack([q["idle"][:, 0] * 50, np.arange(len(x)) * 1.0]), np.zeros(len(x), int), thick=thick, bend=bend, density=density, h=0.0095, mu=0.45, self_t=0.0085)
    R = np.linalg.norm(q["uv"] - np.roll(q["uv"], -1, 1), axis=2); k = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); k = k[:, 0] * len(x) + k[:, 1]; u, inv = np.unique(k, return_inverse=True); cut = np.bincount(inv.ravel(), R.T.ravel()) / np.bincount(inv.ravel()); c.L = np.maximum(c.L, 0.95 * cut[np.searchsorted(u, c.E[:, 0] * len(x) + c.E[:, 1])])          # where the cloth is crushed together in idle its cut says how long it is
    # two layers that hang on each other keep off; neighbours in the cloth do not
    e = c.E; nb = [set() for _ in range(len(x))]
    for i, j in e:
        nb[i].add(int(j)); nb[j].add(int(i))
    ring2 = set()
    for i in range(len(x)):
        for j in nb[i]:
            ring2.add((min(i, j), max(i, j)))
            for k in nb[j]:
                if k != i:
                    ring2.add((min(i, k), max(i, k)))
    code = np.sort(np.array([a * len(x) + b for a, b in ring2]))

    def pairs(margin):
        P = cKDTree(c.x).query_pairs(c.st + margin, output_type="ndarray").astype(np.int64)
        if not len(P):
            return P, np.zeros(0)
        P = np.sort(P, 1); z = P[:, 0] * len(x) + P[:, 1]; P = P[~np.isin(z, code)]; return P, np.full(len(P), c.st)
    c.pairs = pairs; c.w[ids] = 0; c.pins = (ids, lambda f: lbs(S(f), W[ids], x[ids])); Pg, Ng, hs = ground(B, S(L), pose, D); br = w.get("breeks"); lay = []; own = np.ones(len(D.co), bool); free = np.zeros(len(x), int)
    if br is not None:
        lay.append(br); lg = D.W[:, [B.bi[b] for b in ("thigh_l", "thigh_r", "calf_l", "calf_r")]].sum(1) > 0.6; zb = br["x"][:, 2]; own = ~(lg & (D.co[:, 2] > np.percentile(zb, 2)) & (D.co[:, 2] < np.percentile(zb, 90)))          # the legs are felt through what is worn on them, not twice

    def coll(f):
        nonlocal free
        l = np.linalg.norm(c.x[e[:, 0]] - c.x[e[:, 1]], axis=1) / c.L; t = np.zeros(len(x), bool); t[e[l > 1.35].ravel()] = True; free = np.maximum(free - 1, 0); free[t] = 6; c.on = free == 0          # cloth pinched between thigh and belly, or in the hollow of a knee, slips through instead of being drawn out like gum
        m = S(min(f, L)); P, N = [lbs(m, D.W, D.co)[own]], [lbs_n(m, D.W, D.no)[own]]; u = np.clip((f - 20) / 40, 0, 1); G = Pg * [1, 1, u]
        for b in lay:
            y = lbs(m, b["W"], b["x"]); P.append(y); N.append(vnormals(y, b["F"]))
        return np.vstack([*P, G]), np.vstack([*N, Ng])
    t0 = time.time(); c.run(L, coll, sub=14, damp=0.985, vmax=4.0); X = c.x; X[:, 2] = np.maximum(X[:, 2], 0.004); l = np.linalg.norm(X[e[:, 0]] - X[e[:, 1]], axis=1) / c.L
    l = l[~hold[e].any(1)]; bad = e[~hold[e].any(1)][l > 1.5]; print(f"   {pose}: ground at the seat {hs:.3f}, stretch p50 {np.median(l):.2f} p95 {np.percentile(l, 95):.2f} p99 {np.percentile(l, 99):.2f}, over 1.5: {len(bad)} edges at heights {np.percentile(q['idle'][bad[:, 0], 2] - wz, [10, 50, 90]).round(2) if len(bad) else '-'}, still moving {np.abs(c.v).mean():.3f} m/s, {time.time() - t0:.0f} s", flush=True)
    A = fitw.adj(F, len(x))
    for _ in range(2):                                                            # the last tremble goes
        X = np.where(hold[:, None], X, 0.6 * X + 0.4 * A(X))
    return X, S(L)


def frames(x, F, sm=0):
    """A right-angled frame per point: the normal and a direction in the cloth that both states have (from the same edges)."""
    N = vnormals(x, F); return N


def carry(xi, F, X, P, k=6, n=None):
    """Points P near the sheet xi (idle) carried to the sheet X: each goes with the triangles beside it, turned as they are. n: the points' normals; where the sheet lies in folds they tell its layers apart."""
    c = xi[F].mean(1); fn = unit(np.cross(xi[F[:, 1]] - xi[F[:, 0]], xi[F[:, 2]] - xi[F[:, 0]])); t = cKDTree(c); d, i = t.query(P, k=24)
    a = xi[F[i]]; e1, e2 = a[:, :, 1] - a[:, :, 0], a[:, :, 2] - a[:, :, 0]; r = P[:, None] - a[:, :, 0]; d11, d12, d22 = (e1 * e1).sum(-1), (e1 * e2).sum(-1), (e2 * e2).sum(-1); r1, r2 = (r * e1).sum(-1), (r * e2).sum(-1); det = np.maximum(d11 * d22 - d12 * d12, 1e-14); u, v = (d22 * r1 - d12 * r2) / det, (d11 * r2 - d12 * r1) / det
    out = np.maximum(np.maximum(-u, -v), u + v - 1).clip(0); uc, vc = u.clip(-0.25, 1.25), v.clip(-0.25, 1.25); q = a[:, :, 0] + e1 * uc[..., None] + e2 * vc[..., None]; h = ((P[:, None] - a[:, :, 0]) * fn[i]).sum(-1); dist = np.linalg.norm(P[:, None] - q, axis=2) + 0.02 * out
    if n is not None:
        dist = dist + 0.012 * (1 - (n[:, None] * fn[i]).sum(-1))
    j = np.argsort(dist, 1)[:, :k]; g = lambda z: np.take_along_axis(z, j if z.ndim == 2 else j[..., None], 1); dj = g(dist); w = np.exp(-((dj - dj[:, :1]) / 0.004) ** 2); w /= w.sum(1, keepdims=True); f = g(i); A = X[F[f]]; E1, E2 = A[:, :, 1] - A[:, :, 0], A[:, :, 2] - A[:, :, 0]; N = unit(np.cross(E1, E2))
    Y = A[:, :, 0] + E1 * g(uc)[..., None] + E2 * g(vc)[..., None] + N * g(h)[..., None]; return (Y * w[..., None]).sum(1), dj[:, 0]


def mend(x, F, S, W, d, free):
    """Points that went with another fold than their neighbours: found by the edges they stretch, and moved as the points round them do."""
    w = np.unique(np.round(x, 5), axis=0, return_inverse=True)[1].reshape(-1); m = w.max() + 1; first = np.zeros(m, int); first[w] = np.arange(len(x)); xx, ww = x[first], W[first]; dd = np.zeros((m, 3)); np.add.at(dd, w, d); dd /= np.bincount(w, minlength=m)[:, None]
    E = np.sort(w[F][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), 1); E = np.unique(E[E[:, 0] != E[:, 1]], axis=0); l0 = np.linalg.norm(xx[E[:, 0]] - xx[E[:, 1]], axis=1); fr = np.zeros(m, bool); fr[w[free]] = True; every = np.zeros(m, bool); A = csr_matrix((np.ones(2 * len(E)), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), (m, m)); deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)[:, None]
    for it in range(6):
        y = lbs(S, ww, xx + dd); l = np.linalg.norm(y[E[:, 0]] - y[E[:, 1]], axis=1); b = l > 2.4 * l0 + 0.022; new = np.zeros(m, bool); new[E[b].ravel()] = True
        if not (new & fr).any():
            break
        every |= new & fr
        for _ in range(60):
            dd = np.where(every[:, None], A @ dd / deg, dd)
    return np.where((every[w] & free)[:, None], dd[w], d), int(every.sum()), int(b.sum())


def dangle(Q, belt, S, X, F, D, clear, gz=0.0, soft=False):
    """What hangs at the belt is stiff: it turns about the place where it is tied until it hangs as low as cloth, limbs and ground let it. Q: its points in idle; belt: (idle, x, W); gz: height of the ground. soft: ends of cloth and strap: they hang, and what is too long lies along the ground."""
    bi, bx, bw = belt; top = Q[Q[:, 2] > np.quantile(Q[:, 2], 0.93)].mean(0); j = cKDTree(bi).query(top, k=12)[1]; M = np.einsum("nb,bij->nij", bw[j], S[:, :3, :3]).mean(0); U, _, V = np.linalg.svd(M); R0 = U @ V; at = lbs(S, bw[j], bx[j]).mean(0) + R0 @ (top - bi[j].mean(0)); q = (Q - top) @ R0.T; low = Q[:, 2] < np.quantile(Q[:, 2], 0.15); u = unit((q[low]).mean(0)); L = np.linalg.norm(q[low].mean(0)); q = q[:: max(1, len(q) // 160)]
    N = vnormals(X, F); m = np.linalg.norm(X - at, axis=1) < L + 0.15; P1, N1 = [X[m]], [N[m]]; Y = lbs(S, D.W, D.co); k = np.linalg.norm(Y - at, axis=1) < L + 0.15; P1.append(Y[k]); N1.append(lbs_n(S, D.W, D.no)[k]); P1, N1 = np.vstack(P1), np.vstack(N1); t = cKDTree(P1); best = None
    for el in np.radians(np.arange(-90, 21, 11)):
        for az in np.radians(np.arange(0, 360, 15)) if el > -1.5 else (0.0,):
            d = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)]); v = np.cross(u, d); c = u @ d
            if c < -0.7:
                continue
            K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); R = np.eye(3) + K + K @ K / (1 + c); y = at + q @ R.T; w, i = t.query(y); h = ((y - P1[i]) * N1[i]).sum(1); far = np.linalg.norm(y - at, axis=1); pen = np.where((w < 0.06) & (far > 0.02), np.maximum(clear - h, 0), 0) + (0 if soft else np.maximum(gz + 0.006 - y[:, 2], 0)); cost = L * d[2] + 60 * pen.mean() * L + 0.10 * L * np.arccos(np.clip(c, -1, 1))
            if best is None or cost < best[0]:
                best = cost, R
    y = at + (Q - top) @ (best[1] @ R0).T
    if soft and y[:, 2].min() < gz + 0.008:
        hip = lbs(S, D.W, D.co); near = hip[np.linalg.norm(hip - at, axis=1) < 0.35].mean(0); out = at - near; out[2] = 0; out = unit(out) + 0.6 * unit(np.r_[(y[y[:, 2].argmin()] - at)[:2], 0]); out = unit(out); side = np.array([-out[1], out[0], 0]); foot = y[np.abs(y[:, 2] - gz) < 0.06].mean(0) if (np.abs(y[:, 2] - gz) < 0.06).any() else at * [1, 1, 0]
        e = np.clip(gz + 0.05 - y[:, 2], 0, None); a = np.minimum(e / 0.075, np.pi / 2); rest = np.maximum(e - 0.075 * np.pi / 2, 0); r3 = y - foot; th = r3 @ out                      # round a bend of 7.5 cm, then flat; what was its thickness outward becomes height
        b = e > 0; y2 = y.copy(); run_ = 0.075 * (1 - np.cos(a)) + rest; z = gz + 0.05 - 0.075 * np.sin(a) * (0.05 - 0.010) / 0.075; y2[b] = (foot + np.outer(th * np.cos(a) + run_, out) + np.outer(r3 @ side, side))[b]; y2[b, 2] = (z - np.clip(th, -0.02, 0.02) * np.sin(a) * 0.5 + 0.002)[b]; y = y2
    return y


# what hangs at the belt, piece by piece: names that begin so go together
HANG = (("sheath", "chape", "knife"), ("spindle", "whorl", "cop"), ("spoon",), ("belt_tail",), ("pouch", "toggle"), ("horn",), ("line",), ("sash_end0",), ("sash_end1",), ("float",), *((f"sinker{k}", f"sinker_thong{k}") for k in range(5)))


JOB = None


def work(pose):
    return JOB(pose)


def run(cid, look=None):
    t0 = time.time(); D = Dresser(cid); D.use_real_head(); B = D.B; z = np.load(os.path.join(C.CACHE, cid + "_w.npz")); w = {}
    for n in z["names"]:
        n = str(n); w[n] = dict(F=z[f"{n}.F"].astype(np.int64), uv=z[f"{n}.uv"].astype(float), W=z[f"{n}.W"].astype(float), x=z[f"{n}.x"].astype(float), idle=z[f"{n}.idle"].astype(float))
    f = os.path.join(C.CACHE, cid + "_c.npz"); P = np.load(f, allow_pickle=True); bones = P["bones"]; P = P["P"].item(); main = next(n for n in ("coat", "tunic", "kirtle") if n in w); q = w[main]; Si = B.skinmats(B.clip_loc(str(z["i0"]), 0)); o = P["outfit"]; pn = [p["name"] if isinstance(p, dict) else p for p in json.loads(str(o["parts"]))]
    v = np.unique(o["F"][o["part"] == pn.index("belt")]); wz = float(np.median(lbs(Si, o["W"][v].astype(float), o["x"][v].astype(float))[:, 2])); quilt = cid in ("tiund_smokeman", "tiund_hornman"); X = {}
    import multiprocessing as mp
    global JOB
    JOB = lambda pose: let_down(D, w, main, pose, wz, *((6e-5, 0.8, 0.0085) if quilt else (1.6e-5, 0.45, 0.0070)))
    with mp.get_context("fork").Pool(3) as pool:
        X = dict(zip(POSES, pool.map(work, POSES, chunksize=1)))
    for l in ("outfit", "outfit1", "outfit2"):
        o = P[l]; x, W = o["x"].astype(float), o["W"].astype(float); xi = lbs(Si, W, x); pn = [p["name"] if isinstance(p, dict) else p for p in json.loads(str(o["parts"]))]; part = np.full(len(x), -1); part[o["F"].ravel()] = np.repeat(o["part"], 3); up = np.clip((wz + 0.03 - xi[:, 2]) / 0.03, 0, 1); lies = np.isin(part, [i for i, n in enumerate(pn) if n in (main, "apron", "jerkin", "mail", "sash", "bandolier")]); arm = W[:, [B.bi[b] for b in B.bones if b.startswith(ARM[1:])]].sum(1) > 0.2
        ni = vnormals(xi, o["F"].astype(int)); said = []
        for pose, (Y, S) in X.items():
            d = np.zeros_like(x); m = lies & (up > 0) & ~arm; y, far = carry(q["idle"], q["F"], Y, xi[m], n=ni[m] * (part[m] != pn.index(main))[:, None]); a = up[m] * np.clip((0.06 - far) / 0.03, 0, 1); d[m] = (unlbs(S, W[m], y) - x[m]) * a[:, None]
            keep = np.isin(o["part"], np.unique(part[m])); d, nm, left = mend(x, o["F"][keep].astype(int), S, W, d, m); said.append(f"{pose} {nm}/{left}")
            v = np.unique(o["F"][o["part"] == pn.index("belt")]); belt = xi[v], x[v], W[v]
            for names in HANG:                                                    # what hangs down from the belt lies on the cloth as a stiff piece
                g = np.isin(part, [k for k, r in enumerate(pn) if r.startswith(names)])
                if g.sum() < 4 or np.quantile(xi[g, 2], 0.3) > wz or np.ptp(xi[g, 2]) < 0.03:
                    continue
                d[g] = unlbs(S, W[g], dangle(xi[g], belt, S, Y, q["F"], D, 0.013 if "apron" in pn else 0.006, ground(B, S, pose, D)[2], names[0].startswith(("sash_end", "belt_tail")))) - x[g]
            o[pose] = d.astype("f4")
        print(f"   {l}: points mended / edges still long: {', '.join(said)}", flush=True); print(f"   {l}: moved by the shapes, mm p50/p99 " + ", ".join(f"{p} {1000 * np.median(k[k > 1e-4]):.0f}/{1000 * np.percentile(k[k > 1e-4], 99):.0f}" for p in POSES for k in [np.linalg.norm(o[p], axis=1)]), flush=True)
    np.savez_compressed(f, P=np.array(P, dtype=object), bones=bones); print(f"[settle] {cid} {time.time() - t0:.0f} s", flush=True)
    if look:
        picture(B, P, os.path.join(look, cid + "_settle.jpg"))


def picture(B, P, path, clips=(("sit", 60), ("cower", 60), ("kneel_tend", 20)), shapes=(0, 1)):
    from glance import shot
    from PIL import Image
    o = P["outfit"]; b = P["body"]; pn = [p["name"] if isinstance(p, dict) else p for p in json.loads(str(o["parts"]))]; col = np.array([(0.46, 0.24, 0.20) if n in ("kirtle", "coat", "tunic") else (0.62, 0.58, 0.48) if n in ("apron", "sash", "kerchief", "mail") else (0.30, 0.28, 0.27) if n in ("breeks",) else (0.42, 0.34, 0.22) for n in pn]); rows = []
    for v in shapes:
        row = []
        for clip, f in clips:
            S = B.skinmats(B.clip_loc(clip, f)); x = lbs(S, o["W"].astype(float), o["x"].astype(float) + v * o.get(clip, 0)); ms = [(x, o["F"][o["part"] == i].astype(np.int64), col[i]) for i in np.unique(o["part"])]; ms.append((lbs(S, b["W"].astype(float), b["x"].astype(float)), b["F"].astype(np.int64), (0.72, 0.52, 0.42))); c = (S[B.bi["pelvis"]] @ np.r_[B.H("pelvis"), 1])[:3]; h = (S[B.bi["head"]] @ np.r_[B.H("head"), 1])[2] + 0.2; g = np.array([[-1, -1.2, 0], [1, -1.2, 0], [1, 1, 0], [-1, 1, 0]]) + [c[0], c[1], 0]; ms.append((g, np.array([[0, 1, 2], [0, 2, 3]]), (0.42, 0.45, 0.36)))
            row += [shot(ms, az, 12, np.array([c[0], c[1] - 0.12, h * 0.46]), max(h * 1.1, 1.05), (620, 520)) for az in (35, -55)]
        rows.append(row)
    Image.fromarray(np.concatenate([np.concatenate([r[i] for r in rows], 0) for i in range(6)], 1)).save(path, quality=88)


if __name__ == "__main__":
    for c_ in sys.argv[1].split(","):
        run(C.full(c_), sys.argv[sys.argv.index("--look") + 1] if "--look" in sys.argv else None)

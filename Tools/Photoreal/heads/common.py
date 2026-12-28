"""Shared names, paths and small helpers of the heads pipeline."""
import json, os
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
CACHE = os.path.join(ROOT, "Data/Photoreal/_cache/heads"); BASE = os.path.join(CACHE, "base")
PARTS = os.path.join(ROOT, "Data/Photoreal/People/parts") if not os.environ.get("HEADS_WORK") else os.path.join(CACHE, "work"); TEX = os.path.join(PARTS, "textures")      # HEADS_WORK=1: try things out without touching the shipped parts
REVIEW = os.path.join(ROOT, "Data/Photoreal/_review/heads")
IDS = ["tiund_lagleader", "tiund_netthrower", "tiund_thrownetter", "tiund_hornman", "tiund_smokeman", "tiund_watch",
       "islander_woman", "islander_oldman", "islander_gaelwoman"]


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def weights(ob, W, bones, top=4):
    """Vertex groups in rig order, at most `top` influences, normalised."""
    W = np.where(W >= -np.sort(-W, 1)[:, top - 1:top], W, 0); W = np.where(W < 0.01, 0, W); W = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    for i, b in enumerate(bones):
        g = ob.vertex_groups.new(name=b)
        for v in np.nonzero(W[:, i])[0]:
            g.add([int(v)], float(W[v, i]), "REPLACE")


def hide_groups(ob, V, W, bones, heads):
    """hide_*: skin that may be deleted when clothing covers it (weight 1 = inside the region)."""
    ix = {b: i for i, b in enumerate(bones)}
    def s(names): return W[:, [ix[n] for n in names if n in ix]].sum(1)
    hz = lambda b: heads[ix[b]]
    fingers = [b for b in bones if b.split("_")[0] in ("index", "middle", "ring", "pinky", "thumb")]
    head = s(["head"]); neckz = hz("neck_01")[2]
    arm_t = np.zeros(len(V)); fore_t = np.zeros(len(V))
    for sd in "lr":
        a, b = hz("lowerarm_" + sd), hz("hand_" + sd); ax = (b - a) / np.dot(b - a, b - a)
        side = V[:, 0] * a[0] > 0
        t = (V - a) @ ax; fore_t = np.where(side, t, fore_t)
    hand = s(["hand_l", "hand_r"] + fingers)
    armw = s(["upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r"]) + hand
    leg = s(["thigh_l", "thigh_r", "calf_l", "calf_r"]); foot = s(["foot_l", "foot_r", "ball_l", "ball_r"])
    knee = (hz("calf_l")[2] + hz("calf_r")[2]) / 2
    torso = s(["pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r"])
    isarm = armw > .5
    R = {"hide_torso": (torso > .5) & (V[:, 2] < neckz - .02), "hide_collar": (V[:, 2] >= neckz - .02) & (head < .5) & ~isarm & (V[:, 2] < neckz + .035),
         "hide_upperarm": isarm & (fore_t < 0.05), "hide_forearm": isarm & (fore_t >= 0.05) & (fore_t < 0.86),
         "hide_wrist": isarm & (fore_t >= .86) & (fore_t < .97), "hide_hand": isarm & (fore_t >= .97),
         "hide_thigh": (leg > .5) & (V[:, 2] > knee) & (torso <= .5), "hide_shin": (leg > .5) & (V[:, 2] <= knee), "hide_foot": foot > .5}
    for k, m in R.items():
        g = ob.vertex_groups.new(name=k); g.add([int(i) for i in np.nonzero(m)[0]], 1.0, "REPLACE")


def tipfaces(F, isl, D):
    """faces of the last finger joints: refined, so that finger ends are round and nails can be modelled"""
    b = [str(x) for x in D["bones"]]; W = D["W"][:F.max() + 1]; w = W[:, [i for i, x in enumerate(b) if "_03_" in x]].sum(1); return ((isl == 5) | (isl == 6)) & (w[F].min(1) > .55)


HANDS = {"young": (-.0004, -.0003, .0), "man": (.0003, .0004, .0004), "thick": (.0012, .0013, .0011), "old": (-.0006, .0012, .0004)}          # metres outwards: finger shafts, joints, back and palm


def handshape(P, N, D, S, isl_v):
    """thin young hand, plain, thick-fingered fisherman, or old hand with swollen joints: at most 2 mm along the normals, wrist unchanged"""
    b = [str(x) for x in D["bones"]]; hd = D["heads"]; W = D["W"][:len(P)]; sh, jo, pa = HANDS[S.get("hand", "man")]; o = np.zeros(len(P))
    for s in "lr":
        fi = [f"{f}_0{i}_{s}" for f in ("thumb", "index", "middle", "ring", "pinky") for i in (1, 2, 3)]; fw = W[:, [b.index(x) for x in fi]].sum(1); hw = W[:, b.index("hand_" + s)]; j = np.zeros(len(P))
        for x in fi: j = np.maximum(j, np.exp(-(np.linalg.norm(P - hd[b.index(x)], axis=1) / .0105) ** 2 * .7) * (x[-4] in "23"))
        o += fw * (sh * (1 - j) + jo * j) + hw * pa * smooth(.02, .06, np.linalg.norm(P - hd[b.index("hand_" + s)], axis=1))
    return P + N * o[:, None] * isl_v[:, None]


def fingers(D, V, N, nv):
    """frame of every finger end: name -> joint, along, back, lateral, ids of the nail vertices"""
    b = [str(x) for x in D["bones"]]; hd = D["heads"]; o = {}
    for s in "lr":
        for f in ("thumb", "index", "middle", "ring", "pinky"):
            k = np.nonzero(nv & (D["W"][:len(V), b.index(f"{f}_03_{s}")] > .5))[0]; j2, j3 = hd[b.index(f"{f}_02_{s}")], hd[b.index(f"{f}_03_{s}")]; a = j3 - j2; a /= np.linalg.norm(a); bk = N[k].mean(0); bk -= a * (bk @ a); bk /= np.linalg.norm(bk); o[f + "_" + s] = (j3, a, bk, np.cross(a, bk), k)
    return o


def nailplane(fr, V):
    j, a, bk, la, k = fr; r = V[k] - j; x, y, h = r @ a, r @ la, r @ bk; yc = (y.max() + y.min()) / 2; return x, y - yc, h, yc, x.min(), x.max(), (y.max() - y.min()) / 2


def nailplates(V, UVv, D, fr):
    """a curved plate per nail with a free edge that stands 1 mm past the bed. UVv: uv of every base vertex. -> V, T, uv, W"""
    Vs, Ts, Us, Ws = [], [], [], []; n0 = 0; b = [str(x) for x in D["bones"]]
    for nm, f in fr.items():
        j, a, bk, la, k = f; x, y, h, yc, x0, x1, w = nailplane(f, V); A = lambda x, y: np.stack([np.ones_like(x), x, x * x, y, y * y, x * y * y], -1); sc = 100.; co = np.linalg.lstsq(A(x * sc, y * sc), h, rcond=None)[0]; cu = np.linalg.lstsq(np.c_[np.ones(len(k)), x * sc, y * sc], UVv[k], rcond=None)[0]; su = np.linspace(-1, 1, 7); w *= .93; L = x1 - x0; rows = []
        for i, t in enumerate((0, .10, .35, .62, .86, 1., 1.0)):
            s = su; xx = x0 + L * .06 + (L * .92 + .0010) * t; xx = xx + (1 - t) ** 3 * .0016 * s ** 2 - t ** 4 * .0013 * s ** 2; yy = w * s * (1 - .10 * (1 - t) ** 4 - .05 * t ** 6); xb = np.minimum(xx, x1 - .0004); hh = A(xb * sc, yy * sc) @ co; sl = (A((xb) * sc, yy * sc) @ co - A((xb - .001) * sc, yy * sc) @ co) / .001; hh = hh + (xx - xb) * np.clip(sl, -.35, .1); hh = hh + .00042 * (1 - s ** 4) - .00022 * s ** 6 - .0005 * (1 - t) ** 8 - (.00055 if i == 6 else 0); xx = xx - (.0001 if i == 6 else 0); rows.append((np.stack([xx, yy, hh], -1)))
        q = np.concatenate(rows); P = j + q[:, :1] * a + (q[:, 1:2] + yc) * la + q[:, 2:] * bk; T = []
        for i in range(6):
            for m in range(6): p = i * 7 + m; T += [[p, p + 1, p + 8], [p, p + 8, p + 7]]
        n1 = len(P); P = np.vstack([P, P.mean(0) - bk * .0022]); q = np.vstack([q, q.mean(0)]); lo = list(range(7)) + [7 * i + 6 for i in range(1, 7)] + list(range(47, 41, -1)) + [7 * i for i in range(5, 0, -1)]; T = np.array(T); T2 = np.array([[lo[(m + 1) % len(lo)], lo[m], n1] for m in range(len(lo))]); nn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]).sum(0)
        T = np.vstack([T, T2])                                             # closed underneath, or light leaks out of the open sheet
        if nn @ bk < 0: T = T[:, ::-1]
        W = np.zeros((len(P), len(b)), "f4"); W[:, b.index(nm.replace("_", "_03_"))] = 1; Vs.append(P); Ts.append(T + n0); Us.append(np.c_[np.ones(len(P)), q[:, 0] * sc, q[:, 1] * sc] @ cu); Ws.append(W); n0 += len(P)
    return np.vstack(Vs), np.vstack(Ts), np.vstack(Us), np.vstack(Ws)

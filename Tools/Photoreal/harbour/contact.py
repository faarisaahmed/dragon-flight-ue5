"""Contact test of exported harbour files: what hangs in the air, and what runs through something else.
   bl.py --cmd python3 harbour/contact.py [--draft] [--json out.json] name [name ...] | all
FLOAT  a group of parts that touch each other but neither the ground (z < 2 cm) nor anything that does. Gap allowed: TOL.
CROSS  points of one part deeper than DEEP inside another solid part, and out again on the far side (joints and seizings are listed too: read, do not count).
ROPE   a rope longer than 0.6 m one end of which touches nothing (more than 1.5 cm clear, not on the ground): a guy that misses what it holds.
Grass (pl_*) and hair or net cards are left out: they are rooted or laid by their own code."""
import json
import os
import sys
import zlib

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal")
TOL, DEEP = .006, .015
SKIP = ("pl_", "HB_HairCards", "HB_NetCloth")
SOFT = ("Rope", "Hemp", "Skin", "Sail", "Wadmal", "Leather", "Fleece", "Trodden", "Mud", "Muck", "Turf", "Tar", "Water", "Embers", "Straw", "Chart", "LogEnd", "LogCut", "EndGrain", "RealFire")          # ends are separate discs inside their own log


def load(f):
    import hb as H
    P, T, M, o, names = [], [], [], 0, []
    for _, m, p, n, uv, c, t in H.read_glb(f)[2]:
        nm = m["name"].replace("PR_", "")
        if nm.startswith(SKIP):
            continue
        P.append(p); T.append(t + o); M.append(np.full(len(t), len(names))); names.append(nm); o += len(p)
    return np.concatenate(P).astype("f8"), np.concatenate(T), np.concatenate(M), names


def parts(P, T):
    """weld to 0.05 mm, then connected shells -> triangle labels"""
    k = np.round(P * 20000).astype("i8")
    key = (k[:, 0] * 73856093) ^ (k[:, 1] * 19349663) ^ (k[:, 2] * 83492791)
    _, inv = np.unique(key, return_inverse=True)
    t = inv[T]; n = inv.max() + 1
    e = np.concatenate([t[:, :2], t[:, 1:]])
    _, lab = connected_components(coo_matrix((np.ones(len(e), "i1"), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
    lt = lab[t[:, 0]]
    _, lt = np.unique(lt, return_inverse=True)
    return lt


def sample(P, T, L, h, rng):
    """points on the surface about h apart; corners always"""
    A, B, C = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    cr = np.cross(B - A, C - A); ar = np.linalg.norm(cr, axis=1) / 2
    n = np.minimum(ar / (h * h) * 1.4, 4000); n = (n + rng.random(len(n))).astype(int)
    i = np.repeat(np.arange(len(T)), n); u = np.sqrt(rng.random(len(i))); v = rng.random(len(i))
    q = A[i] * (1 - u)[:, None] + B[i] * (u * (1 - v))[:, None] + C[i] * (u * v)[:, None]
    N = cr / np.maximum(2 * ar, 1e-12)[:, None]
    return np.concatenate([A, q]), np.concatenate([L, L[i]]), np.concatenate([N, N[i]])


def test(f, verbose=True):
    rng = np.random.default_rng(1)
    P, T, M, names = load(f)
    L = parts(P, T); nl = L.max() + 1
    mat = np.zeros(nl, int); mat[L] = M
    ar = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1).sum() / 2; h0 = max(.005, float(np.sqrt(ar * 1.4 / 3.5e6)))            # big pieces: coarser, or the points fill the memory
    Q, ql, qn = sample(P, T, L, h0, rng)
    lo = np.full((nl, 3), 1e9); hi = -lo
    np.minimum.at(lo, ql, Q); np.maximum.at(hi, ql, Q)
    # touching: two parts in one cell of any of 8 shifted grids
    rows, cols, nc = [], [], nl
    h = TOL * 2
    for s in range(8):
        k = np.floor((Q + np.array([s & 1, s >> 1 & 1, s >> 2 & 1]) * h / 2 + 200) / h).astype("i8")
        key = (k[:, 0] << 42) | (k[:, 1] << 21) | k[:, 2]
        _, c = np.unique(key, return_inverse=True)
        pr = np.unique(c.astype("i8") * nl + ql)
        rows.append(pr % nl); cols.append(pr // nl + nc); nc += c.max() + 1
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    _, g = connected_components(coo_matrix((np.ones(len(rows), "i1"), (rows, cols)), shape=(nc, nc)), directed=False)
    g = g[:nl]
    down = np.zeros(g.max() + 1, bool); down[g[lo[:, 2] < .02]] = True
    name = os.path.basename(f)[:-4]
    if not down.any() or name.startswith(("prop_", "gear_", "cage_cart", "oar_", "drogue_float")):            # hand pieces and cart parts: the biggest group stands for the ground
        sz = np.bincount(g, weights=(np.linalg.norm(hi - lo, axis=1)) ** 2); down[sz.argmax()] = True
    out = dict(name=name, parts=int(nl), floats=[], cross=[])
    gl = g[ql]
    for k in np.nonzero(~down)[0]:
        i = np.nonzero(g == k)[0]; a, b = lo[i].min(0), hi[i].max(0)
        if np.linalg.norm(b - a) < .012:
            continue
        out["floats"].append(dict(size=round(float(np.linalg.norm(b - a)), 3), n=len(i), at=np.round((a + b) / 2, 2).tolist(), mats=sorted({names[mat[j]] for j in i})[:4], k=int(k)))
    out["floats"].sort(key=lambda d: -d["size"])
    for d in out["floats"][:25]:                                                                        # how wide is the gap really
        own = gl == d["k"]; q = Q[own]; q = q[rng.permutation(len(q))[:300]]; m = q.mean(0); r = 1.0 + d["size"]
        w = np.nonzero(~own & (np.abs(Q - m) < r).all(1))[0]; w = w if len(w) < 200000 else w[rng.permutation(len(w))[:200000]]
        d["gap"] = round(float(cKDTree(Q[w]).query(q)[0].min()), 3) if len(w) else 9
    out["floats"] = [d for d in out["floats"] if d.get("gap", 9) > max(TOL, h0 * .8) and not (d["size"] < .07 and d["mats"] == ["HammeredIron"])]         # a rivet's head and rove, 1.5 cm apart through a plank, are not a fault
    size = np.linalg.norm(hi - lo, axis=1); out["ropes"] = []
    line = [i for i in np.nonzero(size > .6)[0] if any(s in names[mat[i]] for s in ("Rope", "Hemp"))]
    if line:
        od = np.argsort(ql, kind="stable"); a0, a1 = np.searchsorted(ql[od], line), np.searchsorted(ql[od], line, "right")
        for i, u, v in zip(line, a0, a1):
            q = Q[od[u:v]]; c = q.mean(0); w_ = np.linalg.eigh(np.cov((q - c).T))[1][:, 2]; s_ = (q - c) @ w_
            if np.ptp(s_) < .9 * size[i]:
                continue                                                                                 # a coil, a loop
            for e in (q[s_.argmin()], q[s_.argmax()]):
                if e[2] < .03:
                    continue
                m = (np.abs(Q - e) < .06).all(1) & (ql != i); d_ = float(np.linalg.norm(Q[m] - e, axis=1).min()) if m.any() else .06
                near = np.nonzero(m)[0][np.argsort(np.linalg.norm(Q[m] - e, axis=1))[:6]]
                if d_ > max(.015, h0) and not (len(near) and (((e - Q[near]) * qn[near]).sum(1) < 0).mean() > .8):            # inside a stake or a mast is tied
                    out["ropes"].append(dict(size=round(float(size[i]), 2), gap=round(d_, 3), at=np.round(e, 2).tolist()))
    # crossing: only solid, larger parts
    hard = np.array([not any(s in names[m] for s in SOFT) for m in mat]) & (size > .08)
    cand = np.nonzero(hard)[0]
    if len(cand) > 350:
        cand = cand[np.argsort(-size[cand])[:350]]
    sel = np.isin(ql, cand); Qs, ls, ns = Q[sel], ql[sel], qn[sel]
    if len(Qs):
        od = np.argsort(ls, kind="stable"); lo_, hi_ = np.searchsorted(ls[od], cand), np.searchsorted(ls[od], cand, "right"); IX, TR = {}, {}
        for c, u, v in zip(cand, lo_, hi_):
            w = od[u:v]; IX[c] = w if len(w) <= 25000 else w[rng.permutation(len(w))[:25000]]
        for i in cand:
            q = Qs[IX[i]]
            if len(q) > 1500:
                q = q[rng.permutation(len(q))[:350]]
            box = np.nonzero((lo[cand] < hi[i] - DEEP).all(1) & (hi[cand] > lo[i] + DEEP).all(1))[0]
            box = [cand[j] for j in box if cand[j] != i]
            if not box:
                continue
            for j in box:
                ins = ((q > lo[j]) & (q < hi[j])).all(1)
                if ins.sum() < 8:
                    continue
                w = IX[j]
                if j not in TR:
                    TR[j] = cKDTree(Qs[w])
                d, a = TR[j].query(q[ins], k=4)
                dep = -np.einsum("ijk,ijk->ij", q[ins][:, None] - Qs[w][a], ns[w][a]); dp = np.where((dep > 0).all(1) & (d[:, 0] < .16), d[:, 0], 0)               # farther in: an open sheet or bowl, not a solid
                if (dp > DEEP).sum() >= 6:
                    out["cross"].append(dict(a=names[mat[i]], b=names[mat[j]], deep=round(float(dp.max()), 3), share=round(float((dp > DEEP).sum() / len(q)), 3), sa=round(float(size[i]), 2), sb=round(float(size[j]), 2),
                                             at=np.round(q[ins][dp > DEEP].mean(0), 2).tolist()))
        out["cross"].sort(key=lambda d: -d["deep"] * d["share"])
    if verbose:
        fl = out["floats"]
        print(f"[contact] {name}: {nl} parts, {len(fl)} floating groups, {len(out['ropes'])} loose rope ends, {len(out['cross'])} crossings", flush=True)
        for d in out["ropes"][:4]:
            print(f"   ROPE {d['size']} m, end {d['gap'] * 100:.0f} cm clear at {d['at']}")
        for d in fl[:8]:
            print(f"   FLOAT size {d['size']:.2f} gap {d.get('gap')} n{d['n']} at {d['at']} {d['mats']}")
        for d in out["cross"][:5]:
            print(f"   CROSS {d['a']}({d['sa']}) in {d['b']}({d['sb']}) {d['deep'] * 100:.1f} cm, {d['share'] * 100:.0f} % at {d['at']}", flush=True)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]; dr = "--draft" in a; a = [x for x in a if x != "--draft"]; js = None
    if "--json" in a:
        i = a.index("--json"); js = a[i + 1]; del a[i:i + 2]
    F = {}
    for d in ("Village", "Hunt"):
        for n in json.load(open(os.path.join(PR, d, "MANIFEST_harbour.json")))["files"]:
            F[n[:-4]] = os.path.join(PR, d, n)
    R = []
    for n in (F if a == ["all"] else a):
        f = os.path.join(PR, "_cache", "harbour", "draft", n + ".glb") if dr else F.get(n)
        try:
            R.append(test(f))
        except Exception as e:  # noqa: BLE001
            print("[contact] FAILED", n, repr(e), flush=True)
    if js:
        json.dump(R, open(js, "w"))

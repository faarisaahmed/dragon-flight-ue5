"""Photo scans -> light meshes that carry the scan's own photograph.   python3 scankit.py [set ...]
A scan is cropped, welded and thinned by shape alone; the thin mesh gets new flat charts, and colour, normal and hollow shade are read off the full scan point by point.
Several things share one HB_Real* sheet. geo(name) gives a finished thing to the builders as a Geo (metres, Z up, resting on z = 0 unless said otherwise)."""
import ctypes
import os
import sys

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

import capture as K
import hb as H
import qem
import scans
from sim import CACHE

st = H.st
norm = st.norm
OUT = os.path.join(CACHE, "real")


def weld(P, F, eps=None):
    eps = eps or np.ptp(P, axis=0).max() * 1e-5
    _, i, j = np.unique(np.round(P / eps).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    F = j.reshape(-1)[F]; ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    return P[i], F[ok], ok


def comps(F, n):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]]])
    c, l = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)), False)
    return l


def thin(P, F, n):
    X = np.zeros((len(P), 8)); X[:, :3] = P; X = np.ascontiguousarray(X); T = np.ascontiguousarray(F, np.int32).copy()
    q = qem._lib().qem(X.ctypes.data, len(X), T.ctypes.data, len(T), int(n), 1.0)
    T = T[:q].astype(np.int64); u = np.unique(T); r = np.zeros(len(P), np.int64); r[u] = np.arange(len(u))
    return P[u], r[T]


def charts(P, F, rounds=6):
    """flat charts: every triangle looks along the axis it faces most, small islands are given to their neighbours. -> list of (triangles, axis, sign)"""
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); A = np.linalg.norm(n, axis=1); n = norm(n)
    S = np.concatenate([n, -n], 1)                                             # +x +y +z -x -y -z
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); t = np.tile(np.arange(len(F)), 3)
    o = np.lexsort((e[:, 1], e[:, 0])); e, t = e[o], t[o]; m = (e[1:] == e[:-1]).all(1); a, b = t[:-1][m], t[1:][m]
    W = S.copy()
    for _ in range(rounds):                                                    # neighbours smooth the choice
        N = W.copy()
        for i in range(6):
            N[:, i] += .5 * np.bincount(a, W[b, i], len(F)) + .5 * np.bincount(b, W[a, i], len(F))
        W = N / 2.5
    k = np.where(S > .12, W + .4 * S, -9).argmax(1)
    for _ in range(4):
        s = k[a] == k[b]; c, l = connected_components(coo_matrix((np.ones(s.sum()), (a[s], b[s])), (len(F),) * 2), False)
        ar = np.bincount(l, A); small = ar[l] < A.sum() * .002
        d = ~s; x = np.concatenate([a[d], b[d]]); y = np.concatenate([b[d], a[d]]); g = small[x] & (S[x, k[y]] > .10)
        k2 = k.copy(); k2[x[g]] = k[y[g]]; k = k2
    s = k[a] == k[b]; c, l = connected_components(coo_matrix((np.ones(s.sum()), (a[s], b[s])), (len(F),) * 2), False)
    return [(np.nonzero(l == i)[0], int(k[np.argmax(l == i)])) for i in range(c)]



AX = [((0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1)), ((1, 0, 0), (0, 1, 0)), ((0, -1, 0), (0, 0, 1)), ((1, 0, 0), (0, 0, 1)), ((-1, 0, 0), (0, 1, 0))]


def pack(R, n, pad=6):
    """shelf packing of rectangles (w, h) in pixels into n x n; None when they do not fit"""
    o = np.argsort(-R[:, 1]); x = y = sh = 0; at = np.zeros_like(R)
    for i in o:
        w, h = R[i] + 2 * pad
        if x + w > n:
            x, y, sh = 0, y + sh, 0
        if w > n or y + h > n:
            return None
        at[i] = x + pad, y + pad; x += w; sh = max(sh, h)
    return at


def bake(name, things, n=2048, note="", rough=.8, tune=None, px=2.2e6):
    """things: list of dict(id, scan, keep(P) -> bool per point, tris, scale or size, R 3x3, rest=True, gain colour, res relative sharpness)"""
    os.makedirs(OUT, exist_ok=True)
    low, src = [], []
    for t in things:
        P, F, uv, part, pics, vc = K.joined(t["scan"])
        if "R" in t:
            P = P @ np.asarray(t["R"], float).T
        else:
            R, c = K.principal(P); P = (P - c) @ R.T
        Pw, Fw, ok = weld(P, F); uvt, pt = uv[F][ok], part[ok]
        if "keep" in t:
            k = t["keep"](Pw)[Fw].all(1); Fw, uvt, pt = Fw[k], uvt[k], pt[k]
        if "skip" in t:                                                              # what is not the thing itself, told by colour (linear), then small holes left alone
            u = uvt.mean(1); cc = np.zeros((len(Fw), 3), "f4")
            for i, pc in enumerate(pics):
                q = pt == i; hh, ww = pc.shape[:2]; cc[q] = pc[np.clip(((1 - u[q, 1] % 1.0) * hh).astype(int), 0, hh - 1), np.clip((u[q, 0] % 1.0 * ww).astype(int), 0, ww - 1)]
            e = np.sort(np.concatenate([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]), 1); f_ = np.tile(np.arange(len(Fw)), 3); o = np.lexsort((e[:, 1], e[:, 0])); e, f_ = e[o], f_[o]; m = (e[1:] == e[:-1]).all(1); a, b = f_[:-1][m], f_[1:][m]
            w = t["skip"](cc).astype(float); dg = 1 + np.bincount(a, minlength=len(Fw)) + np.bincount(b, minlength=len(Fw))
            for _ in range(25):                                                      # the votes of the neighbourhood, not of one speck
                w = (w + np.bincount(a, w[b], len(Fw)) + np.bincount(b, w[a], len(Fw))) / dg
            k = w < .5; Fw, uvt, pt = Fw[k], uvt[k], pt[k]
        if t.get("level"):                                                           # stand it on the plane it lies in
            l = comps(Fw, len(Pw)); big = np.bincount(l[Fw[:, 0]]).argmax(); v = np.unique(Fw[l[Fw[:, 0]] == big]); q = Pw[v]; c = q.mean(0)
            z = np.linalg.eigh(np.cov((q - c).T))[1][:, 0]; z = z * np.sign(z[2]); x = norm(np.array([1.0, 0, 0]) - z * z[0]); Pw = (Pw - c) @ np.stack([x, np.cross(z, x), z], 1)
        if t.get("flip"):                                                            # the scan's principal frame has it upside down
            Pw = Pw * [1, -1, -1]
        if "yaw" in t:
            Pw = Pw @ st.rotz(t["yaw"]).T
        l = comps(Fw, len(Pw)); big = np.bincount(l[Fw[:, 0]]).argmax()             # the largest piece only
        k = l[Fw[:, 0]] == big; Fw, uvt, pt = Fw[k], uvt[k], pt[k]
        s = t["size"] / np.ptp(Pw[np.unique(Fw)], axis=0).max() if "size" in t else t.get("scale", 1.0)
        Pw = Pw * s
        lp, lf = thin(Pw, Fw, t["tris"])
        c = (lp.max(0) + lp.min(0)) / 2
        if t.get("rest", True):
            c[2] = lp[:, 2].min()
        lp, Pw = lp - c, Pw - c
        N = st.vnormals(Pw, Fw)
        # the full scan as a cloud of coloured points
        a = np.linalg.norm(np.cross(Pw[Fw[:, 1]] - Pw[Fw[:, 0]], Pw[Fw[:, 2]] - Pw[Fw[:, 0]]), axis=1); rng = np.random.default_rng(1)
        m = int(t.get("pts", 1.1e6)); j = np.searchsorted(np.cumsum(a), rng.random(m) * a.sum()).clip(0, len(a) - 1); w = rng.random((m, 2)); w = np.where(w.sum(1)[:, None] > 1, 1 - w, w); w = np.column_stack([w, 1 - w.sum(1)])
        Q = (Pw[Fw[j]] * w[..., None]).sum(1); QN = norm((N[Fw[j]] * w[..., None]).sum(1)); u = (uvt[j] * w[..., None]).sum(1); col = np.zeros((m, 3), "f4")
        for i, pc in enumerate(pics):
            q = pt[j] == i
            if pc is not None and q.any():
                hh, ww = pc.shape[:2]; col[q] = pc[np.clip(((1 - u[q, 1] % 1.0) * hh).astype(int), 0, hh - 1), np.clip((u[q, 0] % 1.0 * ww).astype(int), 0, ww - 1)]
        col = np.where(col <= .04045, col / 12.92, ((col + .055) / 1.055) ** 2.4)
        if "clean" in t:                                                            # stickers and scale bars: covered with colour from close by
            bad = t["clean"](Q, col)
            if bad.any():
                g = np.nonzero(~bad)[0]; _, ii = cKDTree(Q[g]).query(Q[bad] + rng.normal(0, t.get("spread", .02), (bad.sum(), 3))); col[bad] = col[g[ii]]
        col = col * np.asarray(t.get("gain", 1.0), "f4")
        low.append((lp, lf)); src.append((Q, QN, col)); print("  ", t["id"], len(Fw), "->", len(lf), np.round(np.ptp(lp, axis=0), 3), flush=True)
    # charts and packing
    isl = []
    for i, (t, (p, f)) in enumerate(zip(things, low)):
        for tri, ax in charts(p, f):
            U, V = AX[ax]; q = np.stack([p @ np.array(U, float), p @ np.array(V, float)], 1); v = np.unique(f[tri]); lo = q[v].min(0); isl.append([i, tri, ax, q, lo, np.ptp(q[v], axis=0), t.get("res", 1.0)])
    rt = np.array([a[6] for a in isl]); wh = np.array([a[5] for a in isl]); lo_, hi_ = 10.0, 1e6
    for _ in range(26):
        d = np.sqrt(lo_ * hi_); at = pack(np.ceil(wh * (rt * d)[:, None]), n)
        lo_, hi_ = (d, hi_) if at is not None else (lo_, d)
    d = lo_; at = pack(np.ceil(wh * (rt * d)[:, None]), n)
    C, Nn, O = np.zeros((n, n, 3), "f4"), np.zeros((n, n, 3), "f4"), np.ones((n, n), "f4"); M = np.zeros((n, n), bool); Nn[..., 2] = 1
    trees = [cKDTree(s[0]) for s in src]; res = {}
    for i, t in enumerate(things):
        p, f = low[i]; ln = st.vnormals(p, f); PP, NN, UV, FF, off = [], [], [], [], 0
        for a, xy in zip(isl, at):
            if a[0] != i:
                continue
            v, inv = np.unique(f[a[1]], return_inverse=True); ff = inv.reshape(-1, 3)
            px_ = (a[3][v] - a[4]) * (a[6] * d) + xy                                  # pixels, y up from the sheet's bottom
            PP.append(p[v]); NN.append(ln[v]); UV.append(px_ / n); FF.append(ff + off); off += len(v)
            s = np.ascontiguousarray(np.stack([px_[:, 0], n - px_[:, 1], np.ones(len(v)), np.zeros(len(v))], 1).astype("f4")); T = np.ascontiguousarray(ff.astype("i4")); Z = np.zeros(n * n, "f4"); I = np.full(n * n, -1, "i4"); B = np.zeros((n * n, 2), "f4")
            K.L.vis(K.ptr(s), K.ptr(T), len(T), n, n, K.ptr(Z), K.ptr(I), K.ptr(B), 0)
            k = np.nonzero(I >= 0)[0]
            if not len(k):
                continue
            b = np.column_stack([B[k], 1 - B[k].sum(1)])[..., None]; q = (p[v][ff[I[k]]] * b).sum(1); nn = norm((ln[v][ff[I[k]]] * b).sum(1))
            dd, ii = trees[i].query(q, k=3); w = 1 / (dd + 1e-6); w = np.where((src[i][1][ii] * nn[:, None]).sum(-1) > -.1, w, w * 1e-3); w /= w.sum(1, keepdims=True)
            col = (src[i][2][ii] * w[..., None]).sum(1); hn = norm((src[i][1][ii] * w[..., None]).sum(1)); hp = (src[i][0][ii] * w[..., None]).sum(1)
            U = np.array(AX[a[2]][0], float); tx = norm(U - nn * (nn @ U)[:, None]); ty = np.cross(nn, tx); ty = ty * np.sign(ty @ np.array(AX[a[2]][1], float))[:, None]
            r = np.stack([(hn * tx).sum(1), (hn * ty).sum(1), np.maximum((hn * nn).sum(1), .25)], 1)
            yy, xx = k // n, k % n; C[yy, xx] = col; Nn[yy, xx] = norm(r); M[yy, xx] = True; O[yy, xx] = np.clip(1 + ((hp - q) * nn).sum(1) / (t.get("deep", .010)), .35, 1)
        res[t["id"]] = dict(P=np.concatenate(PP), N=np.concatenate(NN), uv=np.concatenate(UV), F=np.concatenate(FF))
    i = distance_transform_edt(~M, return_distances=False, return_indices=True); C, Nn, O = C[tuple(i)], Nn[tuple(i)], gaussian_filter(O[tuple(i)], .7)
    if tune:
        C = tune(C)
    import mats2 as M2
    L = C @ M2.W3; rg = np.clip(rough + .12 * (.5 - np.clip(L / max(np.median(L), 1e-3) * .5, 0, 1)), .3, .98)
    ids = {t["scan"] for t in things}
    M2.save(name, np.clip(C, .02, .82).astype("f4"), nor=Nn * .5 + .5, occ=O, rough=rg, tile=1.0, tiles=False, two=name in ("HB_RealShell", "HB_RealFire", "HB_RealBone"), note=note + f" Fits only the meshes baked with it; {d:.0f} px per metre.",
            src=[dict(id=scans.SCANS[k]["title"], maker=scans.SCANS[k]["maker"], licence=scans.SCANS[k]["licence"], page=scans.SCANS[k]["page"]) for k in sorted(ids)])
    for k, v in res.items():
        np.savez(os.path.join(OUT, k + ".npz"), mat=name, **{a: b.astype("f4") if a != "F" else b.astype("i4") for a, b in v.items()})
    print("  ", name, "px/m", round(d), "charts", len(isl), "used", round(float(M.mean()), 2), flush=True)


_G = {}


def geo(k):
    if k not in _G:
        z = np.load(os.path.join(OUT, k + ".npz")); g = st.Geo(); g.add(str(z["mat"]), z["P"], z["F"], z["uv"], 1.0, z["N"]); _G[k] = g
    return _G[k]


def box(x0=-9e9, x1=9e9, y0=-9e9, y1=9e9, z0=-9e9, z1=9e9):
    return lambda P: (P[:, 0] > x0) & (P[:, 0] < x1) & (P[:, 1] > y0) & (P[:, 1] < y1) & (P[:, 2] > z0) & (P[:, 2] < z1)


def along(pts, hw, z0=-9e9, z1=9e9):
    """strip of half-width hw (number or one per point) round a line seen from above"""
    L_ = np.asarray(pts, float); hw = np.broadcast_to(hw, len(L_)).astype(float)

    def f(P):
        r = np.zeros(len(P), bool)
        for a, b, h0, h1 in zip(L_[:-1], L_[1:], hw[:-1], hw[1:]):
            d = b - a; t = np.clip(((P[:, :2] - a) @ d) / (d @ d), 0, 1); r |= np.linalg.norm(P[:, :2] - a - t[:, None] * d, axis=1) < h0 + (h1 - h0) * t
        return r & (P[:, 2] > z0) & (P[:, 2] < z1)
    return f


I3 = np.eye(3)
GREEN = lambda c: (c[:, 1] > c[:, 0] * 1.03) | (c.mean(1) < .30)  # noqa: E731   sRGB: moss, soil and shade round the pale bone
gray = lambda c: c @ np.array([.2126, .7152, .0722], "f4")  # noqa: E731
SETS = dict(
    HB_RealWood=lambda: bake("HB_RealWood", [
        dict(id="chop", scan="chop", R=I3, tris=26000, scale=.72, res=.62, pts=1.6e6), dict(id="billet_a", scan="split_axe", R=I3, tris=1100, scale=1.0, res=1.15), dict(id="billet_b", scan="birchwood", R=I3, tris=1000, scale=1.55, res=.9)],
        note="Oak chopping block and split billets, photo scans."),
    HB_RealShell=lambda: bake("HB_RealShell", [
        dict(id="mussel", scan="mussel", tris=380, size=.068, pts=5e5), dict(id="limpet", scan="patella", tris=340, size=.046, pts=5e5, res=1.1), dict(id="cockle", scan="cockle", tris=420, size=.042, pts=5e5)], n=1024, rough=.55, note="Mussel, limpet, cockle, photo scans.",
        ),
    HB_RealStone=lambda: bake("HB_RealStone", [
        dict(id="quern", scan="quern", tris=30000, size=.50, res=1.0, pts=1.8e6), dict(id="peat", scan="peat", tris=800, size=.36, res=.8, clean=lambda Q, c: (gray(c) > .16) | (c[:, 2] > c[:, 0] * .8), spread=.02)],
        note="Quern stone and a dried peat, photo scans."),
)
SETS["HB_RealBone"] = lambda: bake("HB_RealBone", [
    dict(id="vert_a", scan="vert_a", tris=9000, size=.62, pts=1.2e6), dict(id="vert_b", scan="vert_b", flip=True, tris=9000, size=.60, keep=lambda P: P[:, 2] < .1175 + .2508 * P[:, 1] - .014, pts=1.2e6)],
    rough=.86, note="Whale vertebrae and ribs, photo scans.")
SETS["HB_RealFire"] = lambda: bake("HB_RealFire", [
    dict(id="charbed", scan="campfire", flip=True, tris=9000, scale=1.0, res=1.0, keep=lambda P: np.hypot((P[:, 0] + .06) / .42, (P[:, 1] - .02) / .42) < 1 + .06 * np.sin(np.arctan2(P[:, 1], P[:, 0]) * 7), pts=1.8e6),
    dict(id="burnt_a", scan="campfire", flip=True, tris=3500, scale=1.0, res=1.1, keep=along([(.445, -.32), (.475, -.10), (.495, .11)], [.028, .052, .055])),
    dict(id="burnt_b", scan="campfire", flip=True, tris=2500, scale=1.0, res=1.1, keep=along([(-.525, -.28), (-.53, -.06)], .030)),
    dict(id="burnt_c", scan="campfire", flip=True, tris=2000, scale=1.0, res=1.1, keep=lambda P: (P[:, 0] > -.23) & (P[:, 0] < -.03) & (P[:, 1] > .01) & (P[:, 1] < .22))],
    rough=.88, note="Charcoal bed and burnt logs, photo scan.")
if __name__ == "__main__":
    for k in sys.argv[1:] or SETS:
        SETS[k]()

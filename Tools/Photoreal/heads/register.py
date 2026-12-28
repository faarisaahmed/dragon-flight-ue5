"""Step 2: wrap the MakeHuman head topology onto four real heads (non-rigid ICP).
   venv/bin/python register.py        -> _cache/heads/reg/<scan>.npz : X (head verts on the scan, brought back to MH pose and size),
                                         tri/bary (point on the scan), w (how far to trust it), plus reg/<scan>.png to look at.
 lps    Infinite 3D Head Scan by Lee Perry-Smith, CC BY 3.0      mills  Lincoln life mask 1865, Smithsonian NPG.71.26, CC0
 volk   Lincoln life mask 1860, Smithsonian NPG.71.24, CC0        keller Helen Keller cast, Smithsonian NPG.75.16, CC0"""
import sys, os
import numpy as np, scipy.sparse as sp
from scipy.sparse.linalg import splu
from PIL import Image
import common as K, geo as G

SC = {"lps": ("/lps/head.OBJ", (0, 0, -.04), .17), "mills": ("/masks/mills/abraham-lincoln-mills-life-mask-150k.obj", (0, 0, 0), 125),
      "volk": ("/masks/volk/npg_71_24_mesh-100k.obj", (0, 0, 5), 120), "keller": ("/masks/keller/HK_NPG_75_16-150k.obj", (0, -2, 7), 3.6)}
N = ["inR", "outR", "inL", "outL", "alaR", "alaL", "sub", "lipT", "sto", "corR", "corL", "lipB", "chin", "browR", "browL"]
FRONT = {  # pixels in the 750 px orthographic front view
    "mh": [(290, 167), (157, 165), (460, 167), (596, 163), (290, 385), (458, 385), (376, 420), (376, 488), (376, 515), (252, 522), (497, 522), (376, 575), (376, 665), (215, 95), (535, 95)],
    "lps": [(340, 294), (262, 295), (411, 296), (488, 300), (333, 378), (413, 376), (374, 392), (377, 428), (380, 443), (330, 451), (432, 448), (378, 475), (378, 522), (300, 256), (455, 256)],
    "mills": [(328, 322), (218, 345), (408, 318), (520, 342), (314, 415), (430, 415), (372, 415), (372, 470), (375, 487), (285, 532), (478, 520), (375, 522), None, (260, 270), (475, 228)],
    "volk": [(330, 295), (213, 285), (425, 285), (548, 297), (320, 410), (440, 410), (380, 418), (382, 475), (382, 500), (272, 505), (462, 505), (377, 535), (385, 590), (265, 225), (480, 218)],
    "keller": [(195, 295), None, (298, 290), (465, 288), (163, 470), (322, 485), (250, 502), (237, 562), (242, 588), (95, 592), (390, 580), (238, 640), (245, 735), (100, 232), (355, 222)]}
SIDE = {"mh": ((0, -.03, 1.66), .15, [(330, 350), (365, 405), (300, 485), (305, 410)]), "lps": ((0, 0, -.04), .17, [(540, 277), (586, 330), (515, 420), (518, 345)]),
        "mills": ((0, 0, 0), 125, [(480, 392), (508, 440), (390, 592), (440, 495)])}


def pick(V, F, c, h, az, px):
    _, tid, bw = G.ortho(V, F, az, np.array(c, float), h, 750); o = []
    for p in px:
        if p is None: o.append([np.nan] * 3); continue
        x, y = p; best = None
        for r in range(12):  # nearest covered pixel
            q = [(i, j) for i in range(y - r, y + r + 1) for j in range(x - r, x + r + 1) if 0 <= i < 750 and 0 <= j < 750 and tid[i, j] >= 0]
            if q: best = min(q, key=lambda t: (t[0] - y) ** 2 + (t[1] - x) ** 2); break
        o.append((V[F[tid[best]]] * bw[best][:, None]).sum(0) if best else [np.nan] * 3)
    return np.array(o)


def similarity(A, B):
    """s R a + t = b"""
    ma, mb = A.mean(0), B.mean(0); U, S, Vt = np.linalg.svd((B - mb).T @ (A - ma)); d = np.sign(np.linalg.det(U @ Vt)); Dg = np.diag([1, 1, d])
    R = U @ Dg @ Vt; s = (S * [1, 1, d]).sum() / ((A - ma) ** 2).sum(); return s, R, mb - s * R @ ma


def tps(P, Q, X, reg=1e-3):
    def k(a, b): return np.linalg.norm(a[:, None] - b[None], axis=2)
    n = len(P); L = np.zeros((n + 4, n + 4)); s = np.linalg.norm(P - P.mean(0), axis=1).mean()
    L[:n, :n] = k(P, P) + reg * s * np.eye(n); L[:n, n:] = np.c_[np.ones(n), P]; L[n:, :n] = L[:n, n:].T
    c = np.linalg.solve(L, np.r_[Q - P, np.zeros((4, 3))]); return X + k(X, P) @ c[:n] + np.c_[np.ones(len(X)), X] @ c[n:]


T = np.load(K.BASE + "/topo.npz"); F = T["F"]; uv = T["uv"]; keep = (F < 13380).all(1); F, uv = F[keep], uv[keep]
isl = np.load(K.CACHE + "/isl.npz")["isl"]; HF = F[isl == 1]; hv = np.unique(HF)     # skin of head and neck
if __name__ == "__main__":
    os.makedirs(K.CACHE + "/reg", exist_ok=True)
    V = np.load(K.BASE + "/tiund_smokeman.npz")["V"][:13380]
    if len(sys.argv) > 1 and sys.argv[1] == "women": pass
    lut = np.full(13380, -1); lut[hv] = np.arange(len(hv)); X0 = V[hv]; f = lut[HF]; ft = G.tri(f)
    E = np.unique(np.sort(np.vstack([f[:, [i, (i + 1) % 4]] for i in range(4)] + [f[:, [0, 2]], f[:, [1, 3]]]), 1), axis=0)
    LF = pick(V, G.tri(F), (0, 0, 1.62), .075, 0, FRONT["mh"]); c, h, px = SIDE["mh"]
    LSl = pick(V, G.tri(F), c, h, 90, px); LSr = LSl * [-1, 1, 1]
    print("head verts", len(hv)); dMH = dict(zip(N, LF)); eyec = [(dMH["inR"] + dMH["outR"]) / 2, (dMH["inL"] + dMH["outL"]) / 2]
    low = 1 - K.smooth(1.50, 1.56, X0[:, 2] - .25 * np.clip(X0[:, 1] + .03, 0, 1))      # the base of the neck keeps its shape (clothes are fitted to it)
    # trust: eyelids of the scans are shut (or broken), so the lids keep MakeHuman's shape
    lid = np.zeros(len(X0)); el = .021
    for e in eyec: lid = np.maximum(lid, 1 - K.smooth(.75, 1.25, np.sqrt(((X0[:, 0] - e[0]) / .0215) ** 2 + ((X0[:, 2] - e[2] - .001) / .0135) ** 2)))
    for name in (sys.argv[1:] or SC):
        p, c, h = SC[name]; SV, _, SF, _ = G.load_obj(K.CACHE + p); S = G.Surf(SV, SF)
        A, B = [LF], [pick(SV, SF, c, h, 0, FRONT[name])]
        if name in SIDE:
            c2, h2, px2 = SIDE[name]; A += [LSl]; B += [pick(SV, SF, c2, h2, 90, px2)]
            m = [(750 - x, y) for x, y in px2]
            if name == "lps": A += [LSr]; B += [pick(SV, SF, c2, h2, -90, m)]
        A, B = np.vstack(A), np.vstack(B); ok = np.isfinite(B[:, 0]); A, B = A[ok], B[ok]
        s, R, t = similarity(A, B); Xa = s * X0 @ R.T + t; Aa = s * A @ R.T + t
        print(name, "scale", s, "landmark rms (mm at head size)", 1000 / s * np.sqrt(((Aa - B) ** 2).sum(1).mean()))
        Y = tps(Aa, B, Xa); near = np.linalg.norm(A[:, None] - X0[None], axis=2).argmin(1)
        n = len(Y); Eg = sp.coo_matrix((np.r_[np.ones(len(E)), -np.ones(len(E))], (np.r_[np.arange(len(E))] * 2 if False else np.r_[np.arange(len(E)), np.arange(len(E))], np.r_[E[:, 0], E[:, 1]])), shape=(len(E), n)).tocsr()
        e = np.sort(np.vstack([SF[:, [0, 1]], SF[:, [1, 2]], SF[:, [2, 0]]]), 1); ue, cnt = np.unique(e, axis=0, return_counts=True); be = np.unique(ue[cnt == 1])
        # the casts are open shells or have a rough back face: nothing near a border or a sharp rim is skin
        fnn = S.fn; from scipy.spatial import cKDTree
        if name != "lps":
            o_ = np.argsort(e[:, 0] * 10 ** 7 + e[:, 1]); es_, fi = e[o_], np.tile(np.arange(len(SF)), 3)[o_]; same = (es_[1:] == es_[:-1]).all(1); dot = (fnn[fi[1:]] * fnn[fi[:-1]]).sum(1); sharp = es_[1:][same & (dot < .2)]
            back = np.nonzero((S.N @ (R @ np.array([0, -1., 0]))) < -.25)[0]; bt = cKDTree(SV[np.unique(np.r_[be, back])])
        X = Y.copy(); u = s  # one metre in scan units
        for it, al in enumerate(np.geomspace(30, .25, 26)):
            q, tr, ba, nn = S.closest(X); d = np.linalg.norm(q - X, axis=1) / u; Nx = G.vnormals(X, ft)
            lim = .03 if it < 8 else .012
            w = ((Nx * nn).sum(1) > (.35 if it < 14 else .6)) * (d < lim) * (1 - lid) * (1 - low * .98)


            w = np.maximum(w, 0)
            if name != 'lps' and it > 6: w = w * K.smooth(.003, .016, bt.query(q)[0] / u)
            D0 = Eg @ Y if it < 12 else Eg @ Yl
            L = Eg.T @ Eg; M = sp.diags(w + 1e-6) + al * L; lw = 3.0 if it < 14 else .3
            Pl = sp.coo_matrix((np.full(len(near), lw), (near, near)), shape=(n, n)); sol = splu((M + Pl).tocsc())
            rhs = (w[:, None] * q) + 1e-6 * X + al * (Eg.T @ D0); np.add.at(rhs, near, lw * B); X = sol.solve(rhs); Yl = X.copy()
        q, tr, ba, nn = S.closest(X); d = np.linalg.norm(q - X, axis=1) / u; Nx = G.vnormals(X, ft)
        good = ((Nx * nn).sum(1) > .6) * (d < .003) * (1 - lid)
        print("   fitted", int((good > .5).sum()), "of", n, " median distance mm", 1000 * np.median(d[good > .5]))
        if name != 'lps': good = good * K.smooth(.003, .016, bt.query(q)[0] / u)
        # back to MakeHuman pose/size: rigid+scale on trusted points of the skull base (inner face)
        g = good > .5; s2, R2, t2 = similarity(X[g], X0[g]); Xb = s2 * X @ R2.T + t2
        np.savez_compressed(K.CACHE + f"/reg/{name}.npz", X=Xb, X0=X0, hv=hv, tri=tr, bary=ba, w=good, lid=lid, low=low, scale=s2, R=R2, t=t2)
        im = [G.ortho(P, ft, az, np.array([0, -.03, 1.655]), .15, 640, sh)[0] for P, sh in ((X0, None), (Xb, None), (Xb, np.c_[1 - good, good, good * 0 + .2])) for az in (0, 50)]
        im += [G.ortho(s2 * SV @ R2.T + t2, SF, az, np.array([0, -.03, 1.655]), .15, 640)[0] for az in (0, 50)]
        o = Image.fromarray(np.vstack([np.hstack(im[0::2]), np.hstack(im[1::2])])); o.save(K.CACHE + f"/reg/{name}.png")

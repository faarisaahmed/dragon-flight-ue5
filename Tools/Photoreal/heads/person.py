"""Shape of one person: MakeHuman base + blends of the wrapped scans + targets + asymmetry. Imported by build.py."""
import gzip, json, os, zlib
import numpy as np, scipy.sparse as sp
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
import common as K, geo as G, register as RG
TG = os.path.join(K.ROOT, "Data/Downloads/BlenderUser/extensions/user_default/mpfb/data/targets")
U = np.load(K.CACHE + "/uv.npz"); F, UV, MAT, ISL = U["F"], U["uv"], U["mat"], U["isl"]
TOPO = np.load(K.BASE + "/topo.npz"); MHUV = TOPO["uv"][(TOPO["F"] < 13380).all(1)]
HV = np.unique(F[ISL == 1]); N = 13380
_v = lambda i: np.load(K.BASE + f"/{i}.npz")["V"]
VM, VW = _v("tiund_smokeman"), _v("islander_woman")
MIR = cKDTree(VM[:N]).query(VM[:N] * [-1, 1, 1])[1]                      # left-right partner of every vertex
E = np.unique(np.sort(np.vstack([F[:, [i, (i + 1) % 4]] for i in range(4)]), 1), axis=0)
L = sp.coo_matrix((np.r_[np.ones(len(E)), -np.ones(len(E))], (np.r_[np.arange(len(E)), np.arange(len(E))], np.r_[E[:, 0], E[:, 1]])), shape=(len(E), N)).tocsr(); LAP = (L.T @ L).tocsc()


def target(name):
    for d in os.listdir(TG):
        p = os.path.join(TG, d, name + ".target.gz")
        if os.path.exists(p):
            o = np.zeros((19158, 3))
            for l in gzip.open(p, "rt"):
                if l[0] != "#" and l.strip():
                    i, x, y, z = l.split(); o[int(i)] = float(x), -float(z), float(y)
            return o * .1
    raise SystemExit("no target " + name)


def noise3(P, seed, scale, octaves=3):
    """Smooth random vector field (sum of random plane waves)."""
    r = np.random.default_rng(seed); o = np.zeros(P.shape)
    for k in range(octaves):
        for _ in range(14):
            d = r.normal(size=3); d *= 2 * np.pi / (scale / 2 ** k) / np.linalg.norm(d) * r.uniform(.6, 1.3); o += .5 ** k * r.normal(size=3) * np.sin(P @ d + r.uniform(0, 6.28))[:, None]
    return o / np.sqrt(14)


def harmonic(fix, D, soft=1e-9):
    """Spread displacements of the fixed vertices over the rest of the body mesh."""
    m = np.zeros(N, bool); m[fix] = True; a, b = np.nonzero(~m)[0], np.nonzero(m)[0]; A = LAP[a][:, a] + soft * sp.eye(len(a))
    o = np.zeros((N, 3)); o[b] = D[b]; o[a] = splu(A.tocsc()).solve(-(LAP[a][:, b] @ D[b])); return o


def shape(cid, S):
    """S: recipe (see people.json). Returns V (13380), eyes [(centre, radius, scale)], info"""
    D = np.load(K.BASE + f"/{cid}.npz"); V0 = D["V"]; V = V0[:N].copy(); ref = (VW if S["sex"] == "f" else VM)[:N]
    r0 = np.load(K.CACHE + "/reg/lps.npz"); low = np.zeros(N); low[r0["hv"]] = r0["low"]; low[np.setdiff1d(np.arange(N), HV)] = 1
    w = 1 - low[HV]; tot = sum(abs(v) for v in S["mix"].values()); kap = S.get("own", .8)
    A = (1 - tot) * V[HV] + kap * (V[HV] - ref[HV] - (V[HV] - ref[HV]).mean(0) * 1.0)
    core = w > .9
    for s, a in S["mix"].items():
        X = np.zeros((N, 3)); X[HV] = np.load(K.CACHE + f"/reg/{s.lstrip('-')}.npz")["X"]
        if s[0] == "-": X = X[MIR] * [-1, 1, 1]
        X = X[HV]; k, R, t = RG.similarity(X[core], V[HV][core]); k = 1 + (k - 1) * .85; X = (k * X @ R.T); X += (V[HV][core] - X[core]).mean(0); A += a * X
    for k, v in S.get("targets", {}).items(): A += v * target(k)[HV]
    A += (V[HV][core] - A[core]).mean(0) * [1, 1, 0]
    rng = zlib.crc32(cid.encode()); A += noise3(A, rng, .16, 3) * S.get("asym", .0009)
    for f in S.get("sculpt", []):                                       # local pushes: [x, y, z] of the point, radius, [dx, dy, dz]; metres, on the head frame
        c, rad, d = np.array(f[0]), f[1], np.array(f[2]); c = c + [0, 0, V[:, 2].max() - VM[:, 2].max()]
        g = np.exp(-((A - c) ** 2).sum(1) / rad ** 2 * 2)[:, None]; A += g * d
    P = V.copy(); full = np.zeros((N, 3)); full[HV] = (A - V[HV]) * w[:, None]
    body = np.unique(F[(ISL == 0) | (ISL > 4)]); fix = np.union1d(HV, body); full[np.setdiff1d(body, HV)] = 0
    P += harmonic(fix, full)
    # eyes to human measure: a 12.2 mm ball, a fissure of about 28 mm, lids lying on the ball, the upper lid over the top of the iris
    eyes = []; es = S.get("eye", {}); wid = es.get("width", 28.) / 1000
    for side in (1, -1):
        i = 3 if np.sign(V[F[ISL == 3]][..., 0].mean()) == side else 4; nm = "l" if side > 0 else "r"
        sock = np.unique(F[ISL == i]); rim = np.intersect1d(sock, HV); p = P[rim]; r = 12.2e-3
        xi, xo = p[:, 0][np.argmin(p[:, 0] * side)], p[:, 0][np.argmax(p[:, 0] * side)]; ci, co = p[np.argmin(p[:, 0] * side)], p[np.argmax(p[:, 0] * side)]
        cx = (xi + xo) / 2 + side * es.get("apart", 0) / 1000; u = (p[:, 0] - (xi + xo) / 2) / abs(xo - xi) * wid                                   # new x about the centre
        line = ci[2] + (co[2] - ci[2]) * np.clip((p[:, 0] - xi) / (xo - xi), 0, 1); up = p[:, 2] > line; dz = p[:, 2] - line
        top, bot = np.percentile(dz[up], 95), -np.percentile(dz[~up], 5); tilt = es.get("tilt", 1.2) / 1000; line2 = (np.clip((u * side) / wid + .5, 0, 1) - .5) * tilt
        hu = es.get("up", 4.2) / 1000 + es.get("up_" + nm, 0) / 1000; hl = es.get("low", 5.2) / 1000
        zc = (ci[2] + co[2]) / 2 + .0006; z = line2 + np.where(up, dz / top * (hu + .0002), dz / bot * hl)
        # ball centre: so that the lid margins keep their mean depth
        d2 = np.clip((r + .0004) ** 2 - u ** 2 * .82 - z ** 2, 1e-7, None); dep = np.sqrt(d2); cy = np.median(p[:, 1] + dep) + es.get("deep", .6) / 1000; c = np.array([cx, cy, zc])
        q = np.c_[cx + u, cy - dep, zc + z]; q[:, 1] = np.maximum(q[:, 1], cy - dep)
        # corners beyond the ball: keep them just in front of its side
        d = np.linalg.norm(q - c, axis=1); near = d < r + .0004; q[near] = c + (q[near] - c) / d[near][:, None] * (r + .0004)
        D3 = np.zeros((N, 3)); D3[rim] = q - P[rim]; far = np.linalg.norm((P - c)[:, [0, 2]] / [1.0, .8], axis=1) > .0235; far |= P[:, 1] > c[1] + .012; far[sock] = False; far[rim] = False
        P = P + harmonic(np.union1d(np.nonzero(far)[0], rim), D3)
        eyes.append(dict(side=nm, c=c, r=r, rim=rim, sock=sock, up=up, w0=abs(xo - xi), h0=top + bot))
    # nothing of the lids may dip into the ball
    for e in eyes:
        k = np.setdiff1d(np.nonzero(np.linalg.norm(P - e["c"], axis=1) < e["r"] + .0005)[0], e["sock"]); v = P[k] - e["c"]; P[k] = e["c"] + v / np.linalg.norm(v, axis=1)[:, None] * (e["r"] + .0005)
    return P, eyes, D

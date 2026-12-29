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
def _rings():
    """for both eyes (ISL 3 and 4): chains of 28 vertices from the lid edge outwards over the skin: [k][ring 0..5] vertex ids, matched one to one"""
    E_ = np.unique(np.sort(np.vstack([F[:, [i, (i + 1) % 4]] for i in range(4)]), 1), axis=0); adj = [set() for _ in range(N)]; [(adj[a].add(int(b)), adj[b].add(int(a))) for a, b in E_]; hv = set(HV.tolist()); out = []
    for i in (3, 4):
        r0 = [int(v) for v in np.intersect1d(F[ISL == i], HV)]; R = [r0]; seen = set(r0)
        for _ in range(5):
            nx = [[w for w in adj[v] if w in hv and w not in seen] for v in R[-1]]; assert all(len(x) == 1 for x in nx), [len(x) for x in nx]; R.append([x[0] for x in nx]); seen |= set(R[-1])
        out.append(np.array(R))
    return out
RINGS = _rings()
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


def bulge(v, r, side):
    """how much further out than the ball the wet surface stands in direction v (from the centre of the eye): cornea and the widened white"""
    import eyes as EY
    d = v / np.linalg.norm(v, axis=-1, keepdims=True); lo, hi = np.full(d.shape[:-1], r * .98), np.full(d.shape[:-1], r * 1.32); ok = (d[..., 1] < -.12) & (np.abs(d[..., 2]) < .75)
    for _ in range(16): m = (lo + hi) / 2; inside = d[..., 1] * m > EY.front(d[..., 0] * m * side, np.clip(d[..., 2] * m, -r * .98, r * .98), r); lo, hi = np.where(inside, m, lo), np.where(inside, hi, m)
    return np.where(ok, np.maximum(lo - r, 0), 0)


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
    P0 = P.copy()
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
        for g_ in (up, ~up):                                              # an even arc instead of the kinks of the base mesh
            k_ = g_ | (np.abs(u) > wid * .47); co_ = np.polyfit(u[k_] / wid, z[k_], 6, w=1 + 4 * (np.abs(u[k_]) > wid * .47)); z[g_] = z[g_] * .15 + .85 * np.polyval(co_, u[g_] / wid)
        # ball centre: so that the lid margins keep their mean depth
        d2 = np.clip((r + .00012) ** 2 - u ** 2 * (1 - .20 * K.smooth(.0075, .0135, np.abs(u))) - z ** 2, 1e-7, None); import eyes as EY; dep = .00018 - EY.front(u * side, z, r); cy = np.median(p[:, 1] + dep) + es.get("deep", .6) / 1000; c = np.array([cx, cy, zc])
        q = np.c_[cx + u, cy - dep, zc + z]; q[:, 1] = np.maximum(q[:, 1], cy - dep)
        # corners beyond the ball: keep them just in front of its side
        d = np.linalg.norm(q - c, axis=1); q = c + (q - c) / d[:, None] * d[:, None]
        # a lid has thickness: a flat wet edge of 1.5-2 mm standing on the ball, then the lashes, then skin lying over the curve of the ball
        ri = RINGS[i - 3]; o_ = {int(v): k for k, v in enumerate(rim)}; j = np.array([o_[int(v)] for v in ri[0]]); q0, u0, up0 = q[j], u[j], up[j]; nr = q0 - c; dn = np.linalg.norm(nr, axis=1, keepdims=True); nr = nr / dn; ce = np.clip(np.abs(u0) / wid * 2, 0, 1); taper = 1 - .72 * ce ** 5
        tv = np.stack([.55 * u0 / (wid / 2), 0 * u0, np.where(up0, 1., -1.) * (1 - .55 * ce ** 4)], 1); tv = tv - nr * (tv * nr).sum(1, keepdims=True); tv /= np.linalg.norm(tv, axis=1, keepdims=True); thk = es.get("thick", .62) * taper
        Q1 = q0 + nr * (np.where(up0, .0015, .0014) * thk)[:, None] + tv * (np.where(up0, .00025, .00055) * taper)[:, None]; Q2 = q0 + nr * (np.where(up0, .0019, .0019) * thk)[:, None] + tv * (np.where(up0, .0013, .0017) * taper)[:, None]; Q3 = q0 + nr * (.0021 * thk)[:, None] + tv * (np.where(up0, .0031, .0036) * taper)[:, None]
        # rings follow the ball: drop back with distance along it
        for Q_, tt in ((Q2, np.where(up0, .0013, .0017)), (Q3, np.where(up0, .0031, .0036))): Q_ -= nr * (tt * taper)[:, None] ** 2 / (2 * (r + .0015))
        D3 = np.zeros((N, 3)); D3[rim] = q - P[rim]; D3[ri[1]] = Q1 - P[ri[1]]; D3[ri[2]] = Q2 - P[ri[2]]; D3[ri[3]] = (Q3 - P[ri[3]]) * .8; far = np.linalg.norm((P - c)[:, [0, 2]] / [1.0, .8], axis=1) > .0235; far |= P[:, 1] > c[1] + .012; far[sock] = False; far[rim] = False; far[ri[1:4].ravel()] = False
        fx = np.unique(np.concatenate([np.nonzero(far)[0], rim, ri[1], ri[2], ri[3]])); P = P + harmonic(fx, D3)
        for _ in range(3):                                                # no corners along the lids
            nb = {k_: P[ri[k_]].copy() for k_ in (2, 3)}; ord_ = np.argsort(np.arctan2(P[ri[0]][:, 2] - c[2], P[ri[0]][:, 0] - c[0]))
            for k_, w_ in ((2, .25), (3, .4)): a_ = nb[k_][ord_]; P[ri[k_][ord_]] = a_ * (1 - w_) + w_ * (np.roll(a_, 1, 0) + np.roll(a_, -1, 0)) / 2
        eyes.append(dict(ring1=ri[1], ring0=ri[0], upr=up0, side=nm, c=c, r=r, rim=rim, sock=sock, up=up, w0=abs(xo - xi), h0=top + bot))
    # nothing of the lids may dip into the ball
    for e in eyes:
        a_ = P - e["c"]; ne = np.nonzero(np.linalg.norm(a_, axis=1) < .017)[0]; rq = e["r"] + .0011 + bulge(a_[ne], e["r"], 1 if e["side"] == "l" else -1); k = ne[np.linalg.norm(a_[ne], axis=1) < rq]; k = np.setdiff1d(k, np.r_[e["sock"], e["ring1"]]); v = P[k] - e["c"]; P[k] = e["c"] + v / np.linalg.norm(v, axis=1)[:, None] * (e["r"] + .0011 + bulge(v, e["r"], 1 if e["side"] == "l" else -1))[:, None]
    # skin round the lids: positions relaxed in the front view so that no ring overlaps the next; depth from the face as it was, eased into the new lids
    from scipy.interpolate import LinearNDInterpolator; from scipy.sparse.csgraph import dijkstra
    hvm = np.zeros(N, bool); hvm[HV] = True; ek = E[hvm[E].all(1)]; Gr = sp.coo_matrix((np.ones(len(ek)), (ek[:, 0], ek[:, 1])), shape=(N, N)).tocsr()
    for e in eyes:
        ri = next(q for q in RINGS if q[1][0] in e["ring1"]); c, r = e["c"], e["r"]; dist = dijkstra(Gr, directed=False, indices=ri[0], unweighted=True, min_only=True, limit=13); free = np.nonzero((dist >= 2) & (dist <= 9))[0]; fix = np.nonzero((dist == 1) | (dist == 10))[0]; near = np.nonzero((dist >= 6) & (dist <= 12))[0]; sd = 1. if c[0] > 0 else -1.
        lu = splu(LAP[free][:, free].tocsc()); rh = -(LAP[free][:, fix]); sq = np.array([1., .5]); b_ = (P[fix][:, [0, 2]] - c[[0, 2]]) / sq; rb = np.linalg.norm(b_, axis=1); rho = np.exp(lu.solve(rh @ np.log(rb))); dv = np.stack([lu.solve(rh @ (b_[:, k] / rb)) for k in (0, 1)], 1); xz = c[[0, 2]] + dv / np.linalg.norm(dv, axis=1, keepdims=True) * rho[:, None] * sq
        f0 = LinearNDInterpolator(P0[near][:, [0, 2]], P0[near][:, 1]); so = np.argsort(P[ri[0]][:, 0])
        def skin(xz, old):
            """depth of the skin at (x, z): the lid lies as a shell on the ball and melts into the face, with a crease where they meet and loose skin above it"""
            yf = f0(xz); yf = np.where(np.isfinite(yf), yf, old); u, z = xz[:, 0] - c[0], xz[:, 1] - c[2]; upz = z > np.interp(u, P[ri[0]][so, 0] - c[0], P[ri[0]][so, 2] - c[2]); hood = es.get("hood", .4) + es.get("hood_" + e["side"], 0)
            yf = yf + upz * es.get("sulcus", 2.4) / 1000 * np.exp(-((z - 7.2e-3) / 3.6e-3) ** 2) * np.clip(1.25 - (u / .019) ** 2, 0, 1) - upz * hood / 1000 * np.exp(-((z - 8.5e-3) / 4.5e-3) ** 2) * (.7 + .3 * np.clip(u * sd / .012, -1, 1))
            q2 = (u / 1.12) ** 2 + z ** 2; R_ = r + .00135; ys = c[1] - np.sqrt(np.maximum(R_ ** 2 - q2, 0)) + 40 * np.maximum(q2 - (.8 * R_) ** 2, 0); d_ = (ys - yf) * 1000; k = .55; y = -k * np.logaddexp(-yf * 1000 / k, -ys * 1000 / k) / 1000; cr = np.where(upz, es.get("crease", .75), .10) * np.clip(1 - (np.abs(u) / .0165) ** 4, 0, 1); return y + cr / 1000 * np.exp(-(d_ / .9) ** 2), yf
        y, yf = skin(xz, P[free][:, 1]); gap = (P[fix][:, 1] - skin(P[fix][:, [0, 2]], P[fix][:, 1])[0]) * (dist[fix] == 1); f1 = np.nonzero(dist[fix] == 1)[0]; f1 = f1[np.argsort(np.arctan2(P[fix[f1]][:, 2] - c[2], P[fix[f1]][:, 0] - c[0]))]; from scipy.ndimage import gaussian_filter1d; G_ = gap[f1]; print("gap", e["side"], "outer %.1f inner %.1f up %.1f low %.1f" % tuple(1000 * G_[k] for k in (np.argmax((P[fix[f1]][:, 0] - c[0]) * sd), np.argmin((P[fix[f1]][:, 0] - c[0]) * sd), np.argmax(P[fix[f1]][:, 2]), np.argmin(P[fix[f1]][:, 2])))); gap[f1] = gaussian_filter1d(gap[f1], 1.6, mode="wrap"); y = y + lu.solve(rh @ gap); w = np.interp(dist[free], [7, 8, 9], [1., .7, .35]); P[free] = np.c_[xz[:, 0], y * w + (1 - w) * yf, xz[:, 1]]          # gap: the corners of the eye lie deeper than the face, the skin around them sinks with them
        a_ = P[free] - c; l = np.linalg.norm(a_, axis=1); rq = r + .0009 + bulge(a_, r, sd); k = l < rq; P[free[k]] = c + (a_ / l[:, None] * rq[:, None])[k]
    return P, eyes, D

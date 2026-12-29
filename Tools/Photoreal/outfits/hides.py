"""Stiff things are shaped, not draped: the laced walrus-hide jerkin is a taut shell over the coat (boiled hide bridges hollows and buckles
broadly; it does not crumple like wool)."""
import time
from types import SimpleNamespace

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import ConvexHull, cKDTree

from body import vnormals
from headwear import TAU, flat, nbr, soft_rim, st


def polar_hull(q, c, th):
    """Radius of the convex hull of the points q (n, 2) round c in the directions th (0 = front, wearer's left +)."""
    h = ConvexHull(q)
    d = np.stack([np.sin(th), -np.cos(th)], 1)
    den = d @ h.equations[:, :2].T
    num = -(h.equations[:, :2] @ c + h.equations[:, 2])
    return np.where(den > 1e-9, num[None] / np.maximum(den, 1e-9), 1e9).min(1)


def vest(D, hem_z, wz, h=0.0095, off=0.0085, seed=1):
    from cloths import fbm
    from drape import clip
    t0 = time.time()
    B, L = D.B, D.B.L
    J = B.world(B.drape_loc(D.k))[:, :3, 3]
    ua = 0.5 * (J[B.bi["upperarm_l"]] * [1, 1, 1] + J[B.bi["upperarm_r"]] * [-1, 1, 1])     # shoulder joint, wearer's left
    n0 = J[B.bi["neck_01"]]
    # what it is worn over: the coat's trunk and the caps of the shoulders
    P = [D.cloud(D.k)[0][D.keep]] + [l["x"][l["keep"]] for l in D.layers if l["name"] in ("coat",)]
    W = [D.W[D.keep]] + [l["W"][l["keep"]] for l in D.layers if l["name"] in ("coat",)]
    P, W = np.vstack(P), np.vstack(W)
    low = [i for b, i in B.bi.items() if b.startswith(("lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb"))]
    up = [B.bi["upperarm_l"], B.bi["upperarm_r"]]
    ok = (W[:, low].sum(1) < 0.02) & ((W[:, up].sum(1) < 0.35) | (P[:, 2] > ua[2] - 0.02)) & (np.abs(P[:, 0]) < ua[0] + 0.030) & (W[:, B.bi["head"]] < 0.05)
    ok &= ~((np.hypot(P[:, 0], P[:, 1] - n0[1]) < 0.105) & (P[:, 2] > n0[2] + 0.005))
    P = P[ok]
    zc = ua[2] - 0.115                                          # below: slices; above: one cap over both shoulders
    c = np.array([0.0, float(np.median(P[np.abs(P[:, 2] - zc) < 0.03][:, 1]))])
    nt = int(TAU * 0.165 / h); th = np.arange(nt) / nt * TAU
    zs = np.arange(hem_z - 0.02, zc, h * 0.9)
    R = np.zeros((len(zs), nt))
    for i, z in enumerate(zs):
        q = P[np.abs(P[:, 2] - z) < 0.014][:, :2]
        R[i] = polar_hull(q, c, th)
    # hide is stiff: small hollows are bridged up the body too, the belt draws it in
    for _ in range(2):
        R = np.maximum(R, gaussian_filter(R, (3.0, 1.5), mode=("nearest", "wrap")))
    R = gaussian_filter(R, (2.2, 1.2), mode=("nearest", "wrap")) + off
    rng = np.random.default_rng(seed + sum(map(ord, B.id)))
    k1, k2, k3 = rng.uniform(0, TAU, 3)
    b = zs[:, None] - wz
    girt = np.exp(-(b / 0.022) ** 2)
    R -= 0.004 * girt
    buck = np.sin(5 * th + k1 + 1.4 * np.sin(2 * th + k2)) * 0.6 + np.sin(9 * th + k3) * 0.4        # broad buckles standing on the belt
    R += (0.0052 * np.exp(-((b - 0.055) / 0.036) ** 2) * (b > 0) + 0.0045 * np.exp(-((b + 0.05) / 0.04) ** 2) * (b < 0)) * np.maximum(buck, -0.35)
    # the cap
    Q = P[P[:, 2] > zc - 0.03]
    H = ConvexHull(Q); C = np.array([c[0], c[1], zc])
    el = np.arange(1, int(np.pi / 2 * 0.20 / h)) / int(np.pi / 2 * 0.20 / h) * np.pi / 2
    E, T_ = np.meshgrid(el, th, indexing="ij")
    d = np.stack([np.sin(T_) * np.cos(E), -np.cos(T_) * np.cos(E), np.sin(E)], -1)
    den = d @ H.equations[:, :3].T; num = -(H.equations[:, :3] @ C + H.equations[:, 3])
    rc = np.where(den > 1e-9, num / np.maximum(den, 1e-9), 1e9).min(-1) + off
    m = st(0.0, 0.75, E); rc = rc * m + R[-1][None] * (1 - m)
    full = np.vstack([R, rc]); k = np.exp(-((np.arange(len(full)) - len(zs)) / 7.0) ** 2)[:, None]
    full = gaussian_filter(full, (1.2, 1.0), mode=("nearest", "wrap")) * (1 - k) + gaussian_filter(full, (5.0, 1.5), mode=("nearest", "wrap")) * k
    R, rc = full[:len(zs)], full[len(zs):]
    X = np.concatenate([np.stack([c[0] + R * np.sin(th), c[1] - R * np.cos(th), np.repeat(zs[:, None], nt, 1)], -1), C + d * rc[..., None]])
    m, n = X.shape[:2]
    x = X.reshape(-1, 3)
    i, j = np.meshgrid(np.arange(m - 1), np.arange(n), indexing="ij"); j2 = (j + 1) % n
    a, b_, c_, d_ = i * n + j, i * n + j2, (i + 1) * n + j2, (i + 1) * n + j
    e = ((i + j) % 2 == 0)[..., None]
    F = np.concatenate([np.where(e, np.stack([a, b_, c_], -1), np.stack([a, b_, d_], -1)).reshape(-1, 3), np.where(e, np.stack([a, c_, d_], -1), np.stack([b_, c_, d_], -1)).reshape(-1, 3)]).astype(np.int64)
    f = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]])
    if (f * (x[F].mean(1) - C)).sum() < 0:
        F = F[:, ::-1]
    N = vnormals(x, F)
    x = x + N * (0.0030 * fbm(x, 0.11, 2, seed + 5) + 0.0012 * fbm(x, 0.045, 2, seed + 6))[:, None]
    # ---- the cut
    ang = np.arctan2(x[:, 0], c[1] - x[:, 1])                         # 0 front
    neck = np.hypot(x[:, 0] / 1.0, x[:, 1] - (n0[1] - 0.012)) - 0.090
    front = x[:, 1] < n0[1]
    scoop = np.where(front, np.hypot(x[:, 0], np.maximum(x[:, 2] - 0, 0) * 0 + (x[:, 2] - (L["shoulder_z"] + 0.062))) - 0.074, 1.0)
    fld = np.minimum(np.where(x[:, 2] > zc, neck, 1.0), np.where(x[:, 2] > zc - 0.03, scoop, 1.0))
    sd = np.abs(x[:, 0]) > 0.085
    ah = (np.hypot((x[:, 1] - (ua[1] + 0.004)) / 0.080, (x[:, 2] - (ua[2] - 0.048)) / 0.098) - 1) * 0.085           # deep armholes, reaching under the arm
    out = np.abs(x[:, 0]) - (ua[0] + 0.012)                                                                     # and the shoulder ends where the arm begins
    fld = np.where(sd, np.minimum(fld, np.minimum(ah, np.where(x[:, 2] > ua[2] - 0.05, -out, 1.0))), fld)
    a_side = np.abs(np.abs(ang) - np.pi / 2)
    s = a_side * np.hypot(x[:, 0], x[:, 1] - c[1])
    gap = 0.0055 + 0.012 * np.clip((wz - 0.045 - x[:, 2]) / 0.06, 0, 1)                                          # laced sides; below the belt they spread
    fld = np.where(x[:, 2] < zc + 0.03, np.minimum(fld, s - gap), fld)
    q = np.clip(s / 0.10, 0, 1)
    hem = hem_z + 0.040 * (1 - q) ** 3 + 0.007 * np.sin(2.3 * ang + 1.0) * q + 0.010 * np.cos(ang) * q                # corners cut round, not dead level
    fld = np.minimum(fld, x[:, 2] - hem)
    x, F, _, _, _, src = clip(x, F, np.zeros((len(F), 3, 2)), x[:, :2], np.zeros(len(x), int), fld, h)
    x = soft_rim(x, F, 26)
    # biggest two pieces: front and back
    par = np.arange(len(x))
    for _ in range(600):
        lo = par[F].min(1); p2 = par.copy()
        for k in range(3):
            np.minimum.at(p2, F[:, k], lo)
        if (p2 == par).all():
            break
        par = p2
    # the panels meet on the shoulder in a whipped seam
    yc = n0[1] + 0.004
    pid = (x[F].mean(1)[:, 1] > np.where(x[F].mean(1)[:, 2] > zc, yc, c[1])).astype(int)
    ids, cnt = np.unique(par[F[:, 0]], return_counts=True)
    keep = np.isin(par[F[:, 0]], ids[cnt > 400]); F, pid = F[keep], pid[keep]
    u, inv = np.unique(F, return_inverse=True); x, F = x[u], inv.reshape(-1, 3)
    UV = np.zeros((len(F), 3, 2))
    for k in (0, 1):
        t = pid == k
        v, inv = np.unique(F[t], return_inverse=True)
        y = x[v]
        an = np.arctan2(y[:, 0], c[1] - y[:, 1]) if k == 0 else np.arctan2(-y[:, 0], y[:, 1] - c[1])
        w = np.clip((y[:, 2] - zc) / 0.12, 0, 1)
        g0 = np.stack([an * 0.17 * (1 - w) + (y[:, 0] if k == 0 else -y[:, 0]) * 1.15 * w, y[:, 2]], 1)
        uv, rep = flat(y, inv.reshape(-1, 3), g0, 900)
        uv -= [uv[:, 0].mean(), uv[:, 1].min()]
        UV[t] = uv[inv.reshape(-1, 3)] + [0.8 * k, 0]
        print("   hide panel unfolded, edge length ratio p2 p50 p98", rep.round(3))
    names = ["front", "back"]
    from drape import edge_lines
    pts, edge, seams = edge_lines(names, F, UV, pid)
    # the side edges are laced: split them off the open outline
    e_ = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); cuv = np.concatenate([np.stack([UV[:, a_], UV[:, b2]], 1) for a_, b2 in ((0, 1), (1, 2), (2, 0))]); tp = np.tile(pid, 3)
    _, inv, cn = np.unique(np.sort(e_, 1), axis=0, return_inverse=True, return_counts=True)
    op = cn[inv.ravel()] == 1
    mid = x[e_].mean(1)
    aa = np.abs(np.abs(np.arctan2(mid[:, 0], c[1] - mid[:, 1])) - np.pi / 2) * np.hypot(mid[:, 0], mid[:, 1] - c[1])
    dz = np.abs(x[e_[:, 0], 2] - x[e_[:, 1], 2]) / np.maximum(np.linalg.norm(x[e_[:, 0]] - x[e_[:, 1]], axis=1), 1e-9)
    side = op & (aa < 0.030) & (dz > 0.75) & (mid[:, 2] < zc + 0.02) & (mid[:, 2] > hem_z + 0.03)
    E2, S2, PT, k0 = {}, [s_ for s_ in seams], [pts], len(pts)
    E2 = {kk: v for kk, v in edge.items() if kk[1].startswith("seam")}
    for p in (0, 1):
        for nm, sg in (("l", 1), ("r", -1)):
            sel = side & (tp == p) & (np.sign(mid[:, 0]) == sg)
            q_ = cuv[sel].mean(1); o = np.argsort(q_[:, 1]); q_ = q_[o]
            key = "side_" + (nm if p == 0 else ("r" if nm == "l" else "l"))
            E2[(names[p], key)] = k0 + np.arange(len(q_)); PT.append(q_); k0 += len(q_)
        sel = op & ~side & (tp == p)
        nxt = {int(a_): (int(b2), tuple(k)) for (a_, b2), k in zip(e_[sel], cuv[sel].tolist())}
        starts = [a_ for a_ in nxt if a_ not in {b2 for b2, _ in nxt.values()}]
        r = 0
        while nxt:
            a_ = starts.pop() if starts else next(iter(nxt)); run = []
            while a_ in nxt:
                b2, k = nxt.pop(a_); run = run or [k[0]]; run.append(k[1]); a_ = b2
            E2[(names[p], f"cut{r}")] = k0 + np.arange(len(run)); PT.append(np.array(run)); k0 += len(run); r += 1
    S2 += [(("front", f"side_{s_}"), ("back", f"side_{'r' if s_ == 'l' else 'l'}"), False, 0.011, "lace") for s_ in "lr"]
    pan = np.zeros(len(x), int); pan[F.ravel()] = np.repeat(pid, 3)
    X2 = np.zeros((len(x), 2)); X2[F.ravel()] = UV.reshape(-1, 2)
    g = SimpleNamespace(names=names, F=np.arange(len(F))[:, None], pid=pid, X2=np.vstack(PT), edge=E2, seams=S2, h=h)
    w = SimpleNamespace(x=x, F=F, R2=UV, X2=X2, panel=pan)
    print(f"[{B.id}/jerkin] hide shell {len(x)} verts {len(F)} tris  z {x[:, 2].min():.2f}..{x[:, 2].max():.2f}  {time.time() - t0:.0f} s", flush=True)
    return g, w

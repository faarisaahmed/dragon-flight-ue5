"""Hoods, head-cloths and the brat: cloth that is shaped on the finished heads (headscan.py) and then settled by the solver."""
import os
import time
from types import SimpleNamespace

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial import ConvexHull, cKDTree

from body import CACHE, vnormals
from cloth import Cloth

TAU = 2 * np.pi


def st(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def nbr(F, n, border=False):
    """Neighbour averaging over a mesh; with border=True the rim vertices only listen to the rim (it stays a line)."""
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    k, inv, c = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    rim = np.zeros(n, bool); rim[k[c == 1].ravel()] = True
    if border:
        b = c[inv.ravel()] == 1
        inner = np.concatenate([e, e[:, ::-1]]); inner = inner[~rim[inner[:, 0]]]
        e = np.concatenate([inner, e[b], e[b][:, ::-1]])
    else:
        e = np.concatenate([e, e[:, ::-1]])
    c = np.maximum(np.bincount(e[:, 0], minlength=n), 1)[:, None]
    f = lambda q: np.stack([np.bincount(e[:, 0], q[e[:, 1], k_], n) for k_ in range(q.shape[1])], 1) / c
    return f, rim


def real_head(cid, zmin):
    """The finished skull and neck (the heads artist's), with normals, ears left in."""
    z = np.load(os.path.join(CACHE, "heads", cid + ".npz"))
    x, F = z["body.x"].astype(float), z["body.F"].astype(np.int64)
    n = vnormals(x, F)
    m = (x[:, 2] > zmin) & (np.hypot(x[:, 0], x[:, 1] + 0.05) < 0.17)
    return x[m], n[m]


def sphere(h, R=0.135):
    n = int(4 * np.pi * R ** 2 / (h * h * 0.87))
    i = np.arange(n) + 0.5
    ph, th = np.arccos(1 - 2 * i / n), np.pi * (1 + 5 ** 0.5) * i
    d = np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1)
    d = d[np.abs(d[:, 0]) > 0.62 * h / R]
    a = np.linspace(0, TAU, int(TAU * R / h), endpoint=False)
    d = np.vstack([d, np.column_stack([0 * a, np.cos(a), np.sin(a)])])            # the middle seam is a line of points
    T = ConvexHull(d).simplices.astype(np.int64)
    f = np.cross(d[T[:, 1]] - d[T[:, 0]], d[T[:, 2]] - d[T[:, 0]])
    w = (f * d[T[:, 0]]).sum(1) < 0
    T[w] = T[w][:, ::-1]
    return d, T


def shell(P, c, h):
    """A tight, hull-smooth surface round the points P, as rays from c."""
    d, T = sphere(h)
    H = ConvexHull(P)
    den = d @ H.equations[:, :3].T
    num = -(H.equations[:, :3] @ c + H.equations[:, 3])
    r = np.where(den > 1e-9, num[None] / np.maximum(den, 1e-9), 1e9).min(1)
    f, _ = nbr(T, len(d))
    for _ in range(4):
        r = 0.5 * r + 0.5 * f(r[:, None])[:, 0]
    return d, T, r


def flat(x, F, uv, it=600):
    """Relax a rough unfolding until its edges have the lengths they have on the body (no stretched grain)."""
    e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0)
    L = np.linalg.norm(x[e[:, 0]] - x[e[:, 1]], axis=1)
    n = len(x); dg = np.maximum(np.bincount(e.ravel(), minlength=n), 1)[:, None]
    u = uv.copy()
    for _ in range(it):
        d = u[e[:, 0]] - u[e[:, 1]]
        l = np.maximum(np.linalg.norm(d, axis=1), 1e-9)
        g = (0.5 * (L - l) / l)[:, None] * d
        mv = np.stack([np.bincount(e[:, 0], g[:, k], n) - np.bincount(e[:, 1], g[:, k], n) for k in range(2)], 1)
        u += 1.2 * mv / dg
    d = np.linalg.norm(u[e[:, 0]] - u[e[:, 1]], axis=1) / L
    return u, np.percentile(d, [2, 50, 98])


def flat_halves(x, F, sign_uv):
    """Unfold the left and the right half separately. Returns corner uvs and the panel id per triangle."""
    pid = (x[F].mean(1)[:, 0] < 0).astype(int)
    UV = np.zeros((len(F), 3, 2))
    for k in (0, 1):
        t = pid == k
        v, inv = np.unique(F[t], return_inverse=True)
        u, q = flat(x[v], inv.reshape(-1, 3), sign_uv(x[v], 1 if k == 0 else -1))
        print("   unfolded, edge length ratio p2 p50 p98", q.round(3))
        u = u - u.min(0) + [0.6 * k, 0]
        UV[t] = u[inv.reshape(-1, 3)]
    return UV, pid


def rest(x, F, k=1.0):
    e1, e2 = x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]
    l1 = np.maximum(np.linalg.norm(e1, axis=1), 1e-9); u2 = (e2 * e1).sum(1) / l1; v2 = np.linalg.norm(np.cross(e1, e2), axis=1) / l1
    return np.stack([np.zeros((len(F), 2)), np.column_stack([l1, 0 * l1]), np.column_stack([u2, v2])], 1) * k


def side_uv(x, s):
    return np.stack([s * x[:, 1], x[:, 2]], 1) * 1.15


def garment(names, F, UV, pid, w):
    from drape import edge_lines
    pts, edge, seams = edge_lines(names, F, UV, pid)
    w.R2 = UV
    return SimpleNamespace(names=names, F=np.arange(len(F))[:, None], pid=pid, X2=pts, edge=edge, seams=seams), w


def hood(D, h=0.0085, settle=40):
    """Sealskin hood: closed under the chin, its rim two fingers over the brows, at the temples and along the jaw."""
    from drape import clip
    t0 = time.time()
    B, L = D.B, D.B.L
    Hx, Hn = real_head(B.id, L["neck_z"] - 0.02)
    yf, nz, cz, top = L["nose_y"], L["nose_z"], L["chin_z"], L["top"]
    q = Hx + Hn * 0.0105
    keep = ~((q[:, 2] < nz + 0.040) & (q[:, 1] < yf + 0.060))                        # nose, mouth and chin stay in the open
    q = q[keep & (np.abs(q[:, 0]) < np.percentile(np.abs(q[:, 0]), 98.8))]
    zn = L["neck_z"] - 0.008
    a = np.linspace(0, TAU, 40, endpoint=False)
    P = D.outer_cloud()
    nk = P[(np.abs(P[:, 2] - zn) < 0.014) & (np.hypot(P[:, 0], P[:, 1] - B.H("neck_01")[1]) < 0.135)]
    nc, nr = 0.5 * (nk[:, :2].min(0) + nk[:, :2].max(0)), 0.5 * np.ptp(nk[:, :2], axis=0) + 0.013
    ring = np.concatenate([np.column_stack([nc[0] + nr[0] * k * np.sin(a), nc[1] - nr[1] * k * np.cos(a), np.full(40, z)]) for z, k in ((zn + 0.012, 1.0), (zn - 0.05, 1.22))])
    yb = q[:, 1].max()
    crest = np.array([[0, yb + 0.022, top - 0.072], [0, yb + 0.006, top - 0.018], [0, 0.02, top + 0.030], [0, -0.05, top + 0.027], [0, yb + 0.012, nz]])
    c = np.array([0, 0.5 * (yf + yb) + 0.01, nz])
    d, T, r = shell(np.vstack([q, ring, crest]), c, h)
    x = c + d * r[:, None]
    zc = nz - 0.006
    hw = 0.80 * np.abs(Hx[np.abs(Hx[:, 2] - nz) < 0.012][:, 0]).max()
    b = np.where(x[:, 2] > zc, nz + 0.076 - zc, zc - (cz - 0.012))
    e = ((np.abs(x[:, 0]) / hw) ** 2.5 + (np.abs(x[:, 2] - zc) / b) ** 2.5) ** 0.4 - 1
    face = np.where(x[:, 1] < c[1], e * 0.075, 0.05)
    fld = np.minimum(face, x[:, 2] - (zn - 0.012))
    x, F, _, _, _, src = clip(x, T, np.zeros((len(T), 3, 2)), d[:, :2], np.zeros(len(x), int), fld, h)
    x = soft_rim(x, F, 12)
    UV, pid = flat_halves(x, F, side_uv)
    w = Cloth.worn(x, F, rest(x, F, 1.012), np.column_stack([x[:, 0], x[:, 2]]), np.zeros(len(x), int), h=h, thick=0.007, bend=1.6e-4, density=1.0, mu=0.6, k=1500)
    _, rim = nbr(F, len(x))
    # the skull part is moulded and stays; the face edge is rolled over a cord and keeps its line; only the neck part settles into folds
    ids = np.nonzero((rim & (x[:, 2] > cz - 0.02) & (x[:, 1] < c[1])) | (x[:, 2] > nz + 0.005 + 0.06 * np.clip((c[1] - x[:, 1]) / 0.05, 0, 1)))[0]
    x0 = x[ids].copy(); w.w[ids] = 0; w.pins = (ids, lambda f_: x0)
    still = D.layers_at(D.k)
    w.run(settle, lambda i_: still, sub=16, sew_speed=50, damp=0.95, vmax=1.0)
    print(f"[{B.id}/hood] {len(w.x)} verts {len(F)} tris  z {w.x[:, 2].min():.2f}..{w.x[:, 2].max():.2f}  {time.time() - t0:.0f} s", flush=True)
    return garment(["hood_l", "hood_r"], F, UV, pid, w)


def soft_rim(x, F, n=12, lam=0.5, inner=0.25):
    """The cut edge follows the scissors, not the triangles: smooth it along itself (without shrinking), its neighbours follow."""
    f, rim = nbr(F, len(x), True)
    x = x.copy()
    x0 = x.copy()
    for k in range(n):
        for s in (lam, -lam * 1.04):
            d = f(x) - x
            x[rim] += s * d[rim]
    g, _ = nbr(F, len(x))
    mv = np.where(rim[:, None], x - x0, 0)
    for _ in range(6):
        mv = np.where(rim[:, None], x - x0, 0.92 * g(mv))
    return x0 + mv


def scarf(D, h=0.0075, seed=5, settle=36, folds=15):
    """A linen square folded to a triangle and tied at the nape: smooth over the crown, creases running together into the knot,
    the loose point hanging over the back of the neck."""
    from drape import clip
    t0 = time.time()
    B, L = D.B, D.B.L
    rng = np.random.default_rng(seed + sum(map(ord, B.id)))
    nz, yf, top = L["nose_z"], L["nose_y"], L["top"]
    Hx, Hn = real_head(B.id, L["neck_z"] - 0.005)
    c = np.array([0, 0.5 * (yf + Hx[:, 1].max()) + 0.012, nz + 0.03])
    back = st(-0.06, 0.03, Hx[:, 1])
    up = st(nz + 0.02, nz + 0.10, Hx[:, 2])
    q = Hx + Hn * (0.0065 + 0.0125 * back + 0.007 * up * (1 - back))[:, None]            # hair lies under it, a coil of it behind
    q = q[~((q[:, 2] < nz + 0.05) & (q[:, 1] < yf + 0.085))]
    q = q[q[:, 2] > nz - 0.085]
    yb = q[:, 1].max()
    bun = np.array([[sx * 0.034, yb + 0.012, nz + z] for sx in (-1, 1) for z in (-0.005, 0.035, 0.06)])
    d, T, r = shell(np.vstack([q, bun]), c, h)
    x = c + d * r[:, None]
    th = np.degrees(np.arctan2(np.abs(x[:, 0]), -(x[:, 1] - c[1])))
    edge = PchipInterpolator([0, 25, 50, 78, 100, 125, 150, 180], nz + np.array([0.086, 0.083, 0.066, 0.016, -0.026, -0.050, -0.066, -0.070]))
    wob = 0.0022 * np.sin(np.radians(th) * 5 + 1.0) * np.sign(x[:, 0]) * st(10, 40, th)
    fld = x[:, 2] - edge(np.clip(th, 0, 180)) - wob
    x, F, _, _, _, src = clip(x, T, np.zeros((len(T), 3, 2)), x[:, :2], np.zeros(len(x), int), fld, h)
    x = soft_rim(x, F, 14)
    UV, pid = flat_halves(x, F, side_uv)
    # creases: they start at the knot and fan out over the back and the sides
    kz = edge(180.0) + 0.012
    K = np.array([0, x[(np.abs(x[:, 0]) < 0.02) & (np.abs(x[:, 2] - kz) < 0.012)][:, 1].max(), kz])
    N = vnormals(x, F)
    s = np.arctan2(x[:, 0], x[:, 1] - c[1]) * 0.095                                      # arc round the head from the nape
    dz = x[:, 2] - K[2]
    rr = np.hypot(s, dz)
    ph = np.arctan2(dz, s)
    amp = 0
    for k in range(folds):
        p0 = np.pi * (k + 0.5 + rng.uniform(-0.3, 0.3)) / folds
        wd = rng.uniform(0.045, 0.085)
        ln = rng.uniform(0.09, 0.20)
        bend = rng.uniform(-0.5, 0.5)
        dp = ph - p0 - bend * rr
        amp = amp + rng.uniform(0.6, 1.25) * np.exp(-(dp / wd) ** 2) * st(0.004, 0.03, rr) * st(ln, ln * 0.35, rr)
    x = x + N * (0.0075 * amp)[:, None] * st(0.0, 0.012, x[:, 2] - edge(np.clip(np.degrees(np.arctan2(np.abs(x[:, 0]), -(x[:, 1] - c[1]))), 0, 180)) + 0.006)[:, None]
    low = 0.0016 * (np.sin(x[:, 0] * 95 + 3 * np.sin(x[:, 2] * 40)) + np.sin(x[:, 1] * 70 + x[:, 2] * 60))
    x = x + N * low[:, None]
    w = Cloth.worn(x, F, rest(x, F, 1.006), x[:, :2], np.zeros(len(x), int), h=h, thick=0.004, bend=9e-6, density=0.25, mu=0.7)
    _, rim = nbr(F, len(x))
    ids = np.nonzero((rr < 0.026) | (rim & (x[:, 1] < c[1] + 0.02)))[0]
    x0 = x[ids].copy(); w.w[ids] = 0; w.pins = (ids, lambda f_: x0)
    still = D.layers_at(D.k)
    w.run(settle, lambda i_: still, sub=16, sew_speed=50, damp=0.97)
    print(f"[{B.id}/kerchief] {len(w.x)} verts {len(F)} tris  {time.time() - t0:.0f} s", flush=True)
    return garment(["scarf_l", "scarf_r"], F, UV, pid, w), K


def scarf_tail(D, K, width=0.25, length=0.17, h=0.0075):
    """The loose point of the triangle under the knot: gathered by the tie, hanging free over the back."""
    from drape import drape, sheet
    n = 24
    t = np.linspace(-1, 1, n)
    out = [("top", np.column_stack([-t * width / 2, 0 * t])), ("l", [(-width / 2, 0), (-0.018, -length)]), ("tip", [(-0.018, -length), (0.018, -length)]), ("r", [(0.018, -length), (width / 2, 0)])]
    g0 = 0.052                                                            # width it is gathered to

    def pl(q):
        v = -q[:, 1] / length
        k = g0 / width * (1 - v) + 0.75 * v
        pleat = 0.0065 * np.sin(q[:, 0] / width * TAU * 4.5) * (1 - 0.6 * v)
        return np.column_stack([-q[:, 0] * k, K[1] + 0.004 + pleat + 0.05 * v, K[2] + 0.004 + q[:, 1] * 0.96])
    g = sheet(D, "tail", out, pl, h)
    g.pin_ids = np.nonzero(g.X2[:, 1] > -0.010)[0]
    g.pin_to = g.X[g.pin_ids]
    c = drape(D, g, "tail", thick=0.004, start=D.k, pins=(g.pin_ids, lambda f, t_=g.pin_to: t_, 20), bend=9e-6, density=0.25, settle=70, mu=0.6)
    return g, c


def mantle(D, W=0.76, H=0.98, pu=0.30, pin=-0.045, h=0.0115, log=0, Wh=1.34, skin=False):
    """The brat: heavy wool cut a little wider towards the hem (two gores), lying on the shoulders, its upper edge drawn together on the breast by the ring-pin;
    the arms come out in front of it, the rest falls down the back in long folds."""
    from drape import drape, sheet
    from pattern import arc
    B, L = D.B, D.B.L
    rd = 0.05
    a = np.linspace(0, np.pi / 2, 9)
    cr = np.column_stack([W / 2 - rd + rd * np.sin(a), -rd + rd * np.cos(a)])               # the upper corners are worn round
    out = [("top", np.vstack([[W / 2 - rd, 0], [-W / 2 + rd, 0]])), ("cl", (cr * [-1, 1])), ("left", [(-W / 2, -rd), (-Wh / 2, -H + 0.05)]), ("hem", arc((-Wh / 2, -H + 0.05), (Wh / 2, -H + 0.05), 0.06)), ("right", [(Wh / 2, -H + 0.05), (W / 2, -rd)]), ("cr", cr[::-1])]
    if skin:                                              # one whole sheepskin: legs and flanks still show in its outline
        ring = np.vstack([np.asarray(q)[:-1] for _, q in out]); from pattern import resample
        ring = resample(np.vstack([ring, ring[:1]]), 300)[:-1]
        c0 = np.array([0, -H * 0.45]); a_ = np.arctan2(ring[:, 0], ring[:, 1] - c0[1])
        w_ = 0.030 * np.sin(5 * a_ + 0.6) + 0.018 * np.sin(11 * a_ + 2) + 0.008 * np.sin(23 * a_)
        ring = ring + (ring - c0) / np.linalg.norm(ring - c0, axis=1, keepdims=True) * (w_ * (ring[:, 1] < -0.16))[:, None]
        k_ = int(np.argmin(np.abs(ring[:, 1]) + (ring[:, 0] < 0) * 0 + np.abs(ring[:, 0] - W / 2 + rd)))
        ring = np.roll(ring, -k_, 0); n_ = int(np.argmin(np.abs(ring[:, 1]) + np.abs(ring[:, 0] + W / 2 - rd)))
        out = [("top", ring[:n_ + 1]), ("edge", np.vstack([ring[n_:], ring[:1]]))]
    P = D.outer_cloud()
    zt = L["shoulder_z"] + 0.135
    n0 = B.H("neck_01")
    # u is laid along a horseshoe: round the nape, over both shoulders, ends forward
    def pl(q):
        u, v = q[:, 0], q[:, 1]
        R = 0.205
        s = np.abs(u); an = np.minimum(s / R, np.radians(118)); ex = np.maximum(s - R * np.radians(118), 0)
        x = R * 1.12 * np.sin(an) - 0.25 * ex; y = n0[1] + 0.005 + R * 0.72 * np.cos(an) - 0.95 * ex
        z = zt + v * 0.985 + 0.0 * s
        back = 0.10 * np.clip(-v / 0.3, 0, 1)
        return np.column_stack([np.sign(u) * -x, y + back, z])
    g = sheet(D, "cloak", out, pl, h)
    f = np.cross(g.X[g.F[:, 1]] - g.X[g.F[:, 0]], g.X[g.F[:, 2]] - g.X[g.F[:, 0]])
    if (f * (g.X[g.F].mean(1) - [0, n0[1], zt - 0.4])).sum() < 0:
        g.F = g.F[:, ::-1]
    zp = L["shoulder_z"] - 0.070
    q = P[(np.abs(P[:, 0] - pin) < 0.02) & (np.abs(P[:, 2] - zp) < 0.015)]
    yp = q[:, 1].min() - 0.010
    ids, tg = [], []
    for k, s in enumerate((-1, 1)):
        j = int(np.argmin(np.hypot(g.X2[:, 0] - s * pu, g.X2[:, 1] + 0.016)))
        n = np.nonzero(np.linalg.norm(g.X2 - g.X2[j], axis=1) < h * 1.9)[0]
        sx = np.sign(g.X[j, 0])
        d = (g.X2[n] - g.X2[j]) * 0.45                                    # a finger-wide gather held by the ring
        ids += list(n); tg += [[pin + sx * 0.007 + sx * abs(d_[0]) * 0.8, yp - (0.005 if s > 0 else 0), zp + d_[1]] for d_ in d]
    ids, tg = np.array(ids), np.array(tg)
    s0 = g.X[ids]
    mid = np.column_stack([np.sign(s0[:, 0]) * 0.13, np.full(len(ids), yp - 0.07), np.full(len(ids), L["shoulder_z"] + 0.09)])

    def path(f, n=55):
        t = min(1, f / n); t = t * t * (3 - 2 * t)
        return (1 - t) ** 2 * s0 + 2 * t * (1 - t) * mid + t * t * tg
    kw = dict(thick=0.013, bend=2.6e-4, density=2.0, self_t=0.010) if skin else dict(thick=0.006, bend=9e-5, density=0.55, self_t=0.010)
    c = drape(D, g, "cloak", start=D.k, pins=(ids, path, 65), settle=150, mu=0.5, log=log, **kw)
    return g, c

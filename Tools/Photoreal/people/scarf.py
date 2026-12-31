"""Round four: a tied cloth, not a cap: it stands a little off the head, sags behind, its front hem waves and shows some hair at the brow (brow_hair), and long folds run
from the temples into the knot. Round three: the head-cloth lies on the skull. A sheet is stretched over head and pressed hair like a membrane (it touches brow, temple and ear and spans the
hollows between them), its edge lies on the skin, and it is drawn back into the knot at the nape by tension folds."""
import os

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

import build as BD
import common as C
import headwear as HW
from body import vnormals

st = HW.st
EDGE = np.array([0.0985, 0.0935, 0.072, 0.032, -0.006, -0.026, -0.043, -0.054, -0.057])                    # height of its edge over the nose, from the brow round to the nape
AT = [0, 25, 50, 70, 88, 104, 125, 150, 180]


def brow_hair(B, like):
    """The hair in front of the cloth: short strips from the hair line back under it, and some loose ones at the temples. like: the person's hair piece (its fields)."""
    L = B.L; nz, yf = L["nose_z"], L["nose_y"]; rng = np.random.default_rng(sum(map(ord, B.id)) + 3); z = np.load(os.path.join(C.ROOT, "Data/Photoreal/_cache/outfits/heads", B.id + ".npz")); P, F = z["body.x"].astype(float), z["body.F"].astype(np.int64); N = vnormals(P, F); m = (P[:, 2] > nz - 0.08) & (np.hypot(P[:, 0], P[:, 1] + 0.05) < 0.17); P, N = P[m], N[m]; t = cKDTree(P); c = np.array([0, 0.5 * (yf + P[:, 1].max()) + 0.012, nz + 0.03]); edge = PchipInterpolator(AT, nz + EDGE)
    def on(p, h):                                                                # onto the skin, h above it
        for _ in range(4):
            d, i = t.query(p, k=6); w = 1 / (d + 0.001) ** 2; w /= w.sum(1, keepdims=True); n = (N[i] * w[..., None]).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True); p = p - n * (((p - (P[i] * w[..., None]).sum(1)) * n).sum(1) - h)[:, None]
        return p, n
    X, NN, U = [], [], []; seg = 5
    for row, (n_, w0, ln, off) in enumerate(((104, 0.0105, 0.048, 0.0135), (104, 0.0100, 0.044, 0.0105), (84, 0.0100, 0.040, 0.0065), (16, 0.0050, 0.055, 0.0120))):
        a = np.linspace(-1, 1, n_) * 79 + rng.normal(0, 1.2, n_)
        if row == 3:
            a = np.sign(a) * rng.uniform(58, 76, n_)
        th = np.abs(a); sg = np.sign(a); o = off * np.interp(th, [0, 40, 66, 84, 96], [1.0, 1.05, 1.25, 0.9, 0.3]) + rng.normal(0, 0.0034, n_) - 0.004 * (rng.random(n_) < 0.2); o = o * np.interp(th, [0, 7, 24, 45], [0.42, 0.55, 0.88, 1.0]) - 0.0016 * np.sin(a * 0.21 + 1.0) - 0.0011 * np.sin(a * 0.47); zr = edge(th) - o; q = c + np.column_stack([np.sin(np.radians(a)), -np.cos(np.radians(a)), 0 * a]) * 0.10; q[:, 2] = zr; q, nn = on(q, 0.0003)
        back = np.column_stack([sg * np.interp(th, [0, 4, 14, 35, 60, 90], [0.05, 0.30, 0.75, 0.75, 0.20, 0]), np.interp(th, [0, 30, 60, 90], [0.45, 0.6, 0.95, 1.0]), np.interp(th, [0, 30, 60, 90], [1.0, 0.85, 0.40, 0.05])])
        if row == 3:
            back = np.column_stack([0 * a, rng.uniform(0.0, 0.7, n_), -np.ones(n_)])                             # wisps that hang before the ear
        l = ln * rng.uniform(0.8, 1.15, n_); lean = rng.normal(0, 0.10 if row < 3 else 0.3, n_); prof = np.array([0.0, 0.0011, 0.0019, 0.0021, 0.0019, 0.0016]) + (0.0004 * (2 - row) if row < 3 else 0.0010); pts = [q]; no = [nn]
        for k in range(seg):
            d = back - nn * (back * nn).sum(1, keepdims=True); d /= np.linalg.norm(d, axis=1, keepdims=True); sd = np.cross(nn, d); d = d + sd * (lean * (1 + k * 0.3))[:, None]; q, nn = on(q + d * (l / seg)[:, None], prof[k + 1] * rng.uniform(0.8, 1.25)); pts.append(q); no.append(nn)
        pts, no = np.stack(pts, 1), np.stack(no, 1); ax = np.gradient(pts, axis=1); sd = np.cross(no, ax); sd /= np.maximum(np.linalg.norm(sd, axis=2, keepdims=True), 1e-9); w = w0 * rng.uniform(0.8, 1.2, n_)[:, None, None] * 0.5 * np.array([0.85, 1, 1, 1, 0.95, 0.85])[None, :, None]; e = np.stack([pts - sd * w, pts + sd * w], 2); X.append(e.reshape(n_, -1, 3)); round_ = np.stack([no - 0.35 * sd, no + 0.35 * sd], 2); NN.append(round_.reshape(n_, -1, 3))
        cell = rng.integers(0, 5, n_) if row < 3 else rng.integers(8, 11, n_); flip = rng.random(n_) < 0.5; u0, u1 = (cell + 0.04) / 20, (cell + 0.96) / 20; u0, u1 = np.where(flip, u1, u0), np.where(flip, u0, u1); v = np.linspace(0.63, 0.93, seg + 1) if row < 3 else np.linspace(0.985, 0.62, seg + 1); U.append(np.stack([np.stack([np.tile(u0[:, None], seg + 1), np.tile(v, (n_, 1))], 2), np.stack([np.tile(u1[:, None], seg + 1), np.tile(v, (n_, 1))], 2)], 2).reshape(n_, -1, 2))
    X, NN, U = np.concatenate(X), np.concatenate(NN), np.concatenate(U); m, k = X.shape[:2]; T = np.array([q for j in range(seg) for q in ((2 * j, 2 * j + 3, 2 * j + 1), (2 * j, 2 * j + 2, 2 * j + 3))]); F = (T[None] + k * np.arange(m)[:, None, None]).reshape(-1, 3); NN = NN.reshape(-1, 3); NN /= np.linalg.norm(NN, axis=1, keepdims=True); W = np.zeros((m * k, len(B.bones)), "f4"); W[:, B.bi["head"]] = 1; o = len(like["x"]); r = dict(like)
    add = dict(x=X.reshape(-1, 3), W=W, F=F + o, N=NN[F], uv=U.reshape(-1, 2)[F])
    for q, v in like.items():
        if not isinstance(v, np.ndarray) or not v.ndim:
            continue
        w = add.get(q)
        if w is None:
            w = np.repeat(v[:1], len(F) if len(v) == len(like["F"]) else m * k, axis=0)
        r[q] = np.concatenate([v, w.astype(v.dtype)])
    print(f"   hair at the brow: {m} strips, {len(F)} tris", flush=True); return r


def one_piece(F, uv, pid):
    """Scraps beside the cloth go."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = F.max() + 1; _, l = connected_components(coo_matrix((np.ones(2 * len(F)), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), (n, n)), directed=False); l = l[F[:, 0]]; k = l == np.bincount(l).argmax(); return F[k], uv[k], pid[k]


def scarf(B, gusset, h=0.0046):
    L = B.L; nz, yf, top = L["nose_z"], L["nose_y"], L["top"]; K = np.load(os.path.join(C.ROOT, "Data/Photoreal/_cache/outfits/drape", B.id + "_knot.npy")); rng = np.random.default_rng(sum(map(ord, B.id)))
    P, N = HW.real_head(B.id, L["neck_z"] - 0.01); m = (P[:, 2] > nz - 0.10) & ~((P[:, 2] < nz + 0.05) & (P[:, 1] < yf + 0.055)); P, N = P[m], N[m]; c = np.array([0, 0.5 * (yf + P[:, 1].max()) + 0.012, nz + 0.03])
    d, T = HW.sphere(h, 0.115); q = P + N * 0.0012; u = q - c; rho = np.linalg.norm(u, axis=1); t = cKDTree(u / rho[:, None]); dd, i = t.query(d, k=14); near = dd < np.maximum(0.055, dd[:, 1:2] * 1.05); skin = np.where(near, rho[i], 0).max(1); skin = np.where(dd[:, 0] > 0.12, 0.0, skin)
    x = c + d * np.maximum(skin, 0.06)[:, None]; th = np.degrees(np.arctan2(np.abs(x[:, 0]), -(x[:, 1] - c[1]))); edge = PchipInterpolator(AT, nz + EDGE)
    tilt = 0.0045 * np.sin(np.radians(th) * 2) * np.sign(x[:, 0]) + 0.0016 * np.sin(np.radians(th) * 9 + 2 * np.sign(x[:, 0])) * st(12, 40, th) * st(112, 96, th); fld = x[:, 2] - edge(np.clip(th, 0, 180)) - tilt; fld = np.where(d[:, 2] < 0, np.minimum(fld, np.hypot(x[:, 0], x[:, 1] - c[1]) - 0.050), fld)          # tied by hand: a little lower on one side
    from drape import clip
    X, F, _, _, _, _ = clip(np.column_stack([d, skin]), T, np.zeros((len(T), 3, 2)), d[:, :2], np.zeros(len(d), int), fld, 0.05); dr = BD.unit(X[:, :3]); skin = np.maximum(X[:, 3], 0.05); f, rim = HW.nbr(F, len(X), True)
    x = c + dr * skin[:, None]; back = st(-0.05, 0.04, x[:, 1]); crown = st(nz + 0.075, nz + 0.125, x[:, 2]); edge_d = cKDTree(x[rim]).query(x)[0]; sx = np.sign(rng.uniform(-1, 1)); wob = lambda f, k: np.sin(x[:, 0] * f + 1.3 * k + 1.7 * np.sin(x[:, 2] * f * 0.6 + k)) * np.sin(x[:, 1] * f * 0.8 + 2.1 * k + 1.1 * np.sin(x[:, 0] * f * 0.5))
    bun = 0.014 * np.exp(-((x[:, 2] - nz - 0.018) / 0.038) ** 2 - (x[:, 0] / 0.050) ** 2) * st(0.02, 0.06, x[:, 1]); air = 0.0055 * crown + 0.0100 * back + bun + (0.0020 + 0.0030 * back) * wob(26, 1.0) + 0.0030 * back * sx * np.clip(x[:, 0] / 0.07, -1, 1)          # hair under it, and air: the cloth is not drawn tight everywhere
    ob = skin + 0.0030 + np.maximum(air, 0) * np.clip(edge_d / 0.035, 0, 1)
    r = ob.copy(); g, _ = HW.nbr(F, len(X)); th = np.degrees(np.arctan2(np.abs(x[:, 0]), -(x[:, 1] - c[1]))); loose = 0.0030 + 0.0014 * np.sin(np.radians(th) * 5 + np.sign(x[:, 0]) * 1.9) + 0.0016 * st(35, 70, th) * st(110, 85, th); r0 = np.where(rim, skin + loose, 0)
    for _ in range(12):                                                         # the edge spans the small hollows of temple and ear
        r0 = np.where(rim, np.maximum(f(r0[:, None])[:, 0], skin + 0.8 * loose), 0)
    for _ in range(200):
        r = np.where(rim, r0, np.maximum(ob, g(r[:, None])[:, 0]))
    for _ in range(4):
        r = np.where(rim, r, 0.5 * r + 0.5 * g(r[:, None])[:, 0])
    x = c + dr * r[:, None]; x = HW.soft_rim(x, F, 10); dome = x.copy()
    # drawn into the knot: folds that start sharp at the nape and run out wide and shallow over ear, temple and crown; no two alike
    s = np.arctan2(x[:, 0], x[:, 1] - c[1]) * 0.09; dz = x[:, 2] - K[2]; rr = np.hypot(s, dz); ph = np.arctan2(dz, s); pull = np.exp(-(rr / 0.036) ** 2)[:, None]; x = x + pull * (K + [0, -0.004, 0] - x) * [0.25, 1, 0.45]; nn = vnormals(x, F); amp = np.zeros(len(x))
    A0 = np.r_[np.linspace(-0.05, 0.62, 5), 0.95, 1.30, 1.72, 2.12, np.linspace(2.50, 3.18, 5)] + rng.uniform(-0.05, 0.05, 14)
    for p0 in A0:
        side = min(abs(p0), abs(np.pi - p0)); ln = np.interp(side, [0, 0.6, 1.0, 1.6], [0.25, 0.22, 0.15, 0.10]) * rng.uniform(0.75, 1.15); a = rng.uniform(0.0045, 0.0075) * np.interp(side, [0, 0.7, 1.5], [1.0, 0.9, 0.7]); bend = rng.uniform(-1.0, 1.0); D = (ph - p0 - bend * rr - 1.8 * rng.uniform(-1, 1) * np.clip(rr - 0.08, 0, 1) ** 1.5) * np.maximum(rr, 0.01); w = 0.0042 + 0.034 * rr * rng.uniform(0.8, 1.3); u = D / w; lee = np.where(u > 0, 0.72, 1.25)          # one flank steeper than the other
        amp += a * (np.exp(-np.abs(u / lee) ** 1.6) - 0.42 * np.exp(-((u - 1.9) / 1.0) ** 2)) * st(0.008, 0.030, rr) * st(ln, ln * 0.35, rr)
    for z0, dep, hw in ((nz - 0.010, 0.020, 0.0052), (nz + 0.016, 0.028, 0.0070), (nz + 0.050, 0.026, 0.0085)):          # the slack behind hangs in shallow bows from ear to ear
        u = (x[:, 2] - z0 - dep * (x[:, 0] / 0.075) ** 2 - 0.12 * sx * x[:, 0]) / hw; amp += 0.0042 * (np.exp(-u * u) - 0.4 * np.exp(-((u + 1.8) / 1.0) ** 2)) * st(0.0, 0.05, x[:, 1]) * st(0.045, 0.065, rr) * st(0.085, 0.055, np.abs(x[:, 0]))
    for k in range(5):                                                          # shallow ones over the crown, front to back, where the cloth was laid on
        x0 = (k - 2) * 0.030 + rng.uniform(-0.008, 0.008); u = (x[:, 0] - x0 - 0.10 * rng.uniform(-1, 1) * (x[:, 1] - c[1]) - 0.004 * np.sin(x[:, 1] * 45 + k)) / rng.uniform(0.0050, 0.0085); amp += rng.uniform(0.0016, 0.0032) * (np.exp(-u * u) - 0.4 * np.exp(-((u - 1.9) / 1.0) ** 2)) * st(nz + 0.075, nz + 0.10, x[:, 2]) * st(0.006, 0.03, edge_d)
    roll = 0.0016 * np.exp(-((edge_d - 0.004) / 0.0045) ** 2) - 0.0011 * np.exp(-((edge_d - 0.0145) / 0.0045) ** 2)          # the turned hem, stitched down behind
    keep = 0.55 + 0.45 * np.clip(edge_d / 0.02, 0, 1); x = x + nn * (amp * keep + roll + 0.0007 * wob(85, 2.0) * np.clip(edge_d / 0.02, 0, 1))[:, None]; inn = np.linalg.norm(x - c, axis=1) - skin; x = x + dr * np.maximum(0.0022 - inn, 0)[:, None]
    # the flat pattern: a strip over the crown and two sides, so that no thread is stretched; the threads run on from one to the other and no seam is drawn
    from wear import mend_holes
    print(f"   head-cloth {len(F)} tris, edge {1000 * np.median((r - skin)[rim]):.1f} mm off the skin", flush=True)
    W = np.zeros((len(x), len(B.bones))); W[:, B.bi["head"]] = 1; m = gusset(dict(x=dome, bind=x, W=W, F=F), 0.046, 0.0062); m["x"] = m["bind"].copy(); m["F"], m["uv"], m["pid"] = one_piece(*mend_holes(m["F"], m["uv"], m["pid"], m["x"], 0.09)); m["edges"] = {k: v for k, v in m["edges"].items() if v[1] == "open"}; m["uvv"] = np.zeros((len(m["x"]), 2)); m["uvv"][m["F"].ravel()] = m["uv"].reshape(-1, 2); m["thick"] = 0.003
    return m


def slack(m, B):
    """The hides' hoods stood like a mould of felt. Folds as soft leather lies: bows round the neck where it meets the cape, a crease from the cheek up to the crown on
    each side (never the same), the peak fallen a little back and to one side, and a rim that waves. m: the hood of the drape (x and bind move alike)."""
    L = B.L; rng = np.random.default_rng(sum(map(ord, B.id)) + 11); x = m["x"].copy(); F = m["F"]; nz, cz, top = L["nose_z"], L["chin_z"], L["top"]; N = vnormals(x, F); f, rim = HW.nbr(F, len(x), True); g, _ = HW.nbr(F, len(x))
    for _ in range(6):
        N = 0.4 * N + 0.6 * g(N)
    N = HW.unit(N); y0, y1 = x[:, 1].min(), x[:, 1].max(); c = np.array([0, 0.5 * (y0 + y1)]); a = np.arctan2(x[:, 0], -(x[:, 1] - c[1])); sx = rng.choice([-1, 1]); u = np.zeros(len(x)); front = st(0.35, 0.75, np.abs(a)); z = x[:, 2]
    ridge = lambda t: np.exp(-np.abs(t / np.where(t > 0, 0.75, 1.25)) ** 1.7) - 0.45 * np.exp(-((t - 1.9) / 1.0) ** 2)
    for k, (z0, dep, w, h) in enumerate(((cz + 0.030, 0.030, 0.0100, 0.0075), (cz - 0.004, 0.036, 0.0110, 0.0095), (cz - 0.034, 0.030, 0.0120, 0.0080), (nz + 0.035, 0.024, 0.0110, 0.0050))):          # lowest behind, rising to the cheeks
        w *= rng.uniform(0.85, 1.2); lane = z0 - dep * (np.abs(a) / np.pi) ** 1.5 + 0.007 * np.sin(2 * a + k + rng.uniform(0, 6)) + 0.012 * sx * np.sin(a); u += h * ridge((z - lane) / w) * front * (0.75 + 0.35 * np.sin(a * 2.5 + rng.uniform(0, 6)))
    for sg in (-1, 1):
        for k in range(3):                                                        # from the cheek and the temple back over the head
            y_ = y0 + 0.030 + 0.030 * k + rng.uniform(-0.008, 0.008); sl = rng.uniform(0.35, 0.75); t = (x[:, 1] - y_ - sl * (z - nz)) / rng.uniform(0.0085, 0.0125); u += rng.uniform(0.0030, 0.0055) * ridge(t) * st(0.02, 0.05, x[:, 0] * sg) * st(nz - 0.03, nz + 0.02, z) * st(top + 0.02, top - 0.05, z)
    dr = np.minimum(np.linalg.norm(x[:, None] - x[rim][None, ::4], axis=2).min(1), 0.05) if rim.sum() < 4000 else np.full(len(x), 0.05); u *= st(0.0, 0.030, dr) * 0.75 + 0.25
    y = x + N * u[:, None]; t = st(top - 0.045, top + 0.03, z)[:, None]; y = y + t * np.array([0.009 * sx, 0.012, -0.014]) + t * (0.006 * np.sin(x[:, 1] * 95 + 2 * sx))[:, None] * [0, 0, 1]
    r = rim & (z > cz - 0.02) & (x[:, 1] < c[1]); w = np.zeros((len(x), 3)); w[r] = N[r] * (0.0035 * np.sin(a[r] * 7 + z[r] * 38 + rng.uniform(0, 6)))[:, None]
    for _ in range(5):
        w = np.where(r[:, None], w, 0.93 * g(w))
    P, Nn = HW.real_head(B.id, cz - 0.02); y = y + w; d, i = cKDTree(P).query(y); h = ((y - P[i]) * Nn[i]).sum(1); y = y + Nn[i] * np.where((d < 0.02) & (h < 0.006), 0.006 - h, 0)[:, None]; m = dict(m); m["bind"] = m["bind"] + (y - m["x"]); m["x"] = y; return m

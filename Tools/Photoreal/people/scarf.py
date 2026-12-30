"""Round three: the head-cloth lies on the skull. A sheet is stretched over head and pressed hair like a membrane (it touches brow, temple and ear and spans the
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


def scarf(B, gusset, h=0.0062):
    L = B.L; nz, yf, top = L["nose_z"], L["nose_y"], L["top"]; K = np.load(os.path.join(C.ROOT, "Data/Photoreal/_cache/outfits/drape", B.id + "_knot.npy")); rng = np.random.default_rng(sum(map(ord, B.id)))
    P, N = HW.real_head(B.id, L["neck_z"] - 0.01); m = (P[:, 2] > nz - 0.10) & ~((P[:, 2] < nz + 0.05) & (P[:, 1] < yf + 0.055)); P, N = P[m], N[m]; c = np.array([0, 0.5 * (yf + P[:, 1].max()) + 0.012, nz + 0.03])
    d, T = HW.sphere(h, 0.115); q = P + N * 0.0012; u = q - c; rho = np.linalg.norm(u, axis=1); t = cKDTree(u / rho[:, None]); dd, i = t.query(d, k=14); near = dd < np.maximum(0.055, dd[:, 1:2] * 1.05); skin = np.where(near, rho[i], 0).max(1); skin = np.where(dd[:, 0] > 0.12, 0.0, skin)
    x = c + d * np.maximum(skin, 0.06)[:, None]; th = np.degrees(np.arctan2(np.abs(x[:, 0]), -(x[:, 1] - c[1]))); edge = PchipInterpolator([0, 25, 50, 70, 88, 104, 125, 150, 180], nz + np.array([0.086, 0.082, 0.063, 0.026, -0.008, -0.026, -0.044, -0.058, -0.064]))
    tilt = 0.0035 * np.sin(np.radians(th) * 2) * np.sign(x[:, 0]); fld = x[:, 2] - edge(np.clip(th, 0, 180)) - tilt; fld = np.where(d[:, 2] < 0, np.minimum(fld, np.hypot(x[:, 0], x[:, 1] - c[1]) - 0.050), fld)          # tied by hand: a little lower on one side
    from drape import clip
    X, F, _, _, _, _ = clip(np.column_stack([d, skin]), T, np.zeros((len(T), 3, 2)), d[:, :2], np.zeros(len(d), int), fld, 0.05); dr = BD.unit(X[:, :3]); skin = np.maximum(X[:, 3], 0.05); f, rim = HW.nbr(F, len(X), True)
    x = c + dr * skin[:, None]; back = st(-0.05, 0.04, x[:, 1]); crown = st(nz + 0.075, nz + 0.125, x[:, 2]); hair = 0.0045 * crown + 0.0085 * back + 0.010 * np.exp(-((x[:, 2] - nz - 0.025) / 0.035) ** 2 - (x[:, 0] / 0.045) ** 2) * st(0.02, 0.06, x[:, 1]); edge_d = cKDTree(x[rim]).query(x)[0]; ob = skin + hair * np.clip(edge_d / 0.03, 0, 1)
    r = ob.copy(); g, _ = HW.nbr(F, len(X)); r0 = np.where(rim, skin + 0.0008 + 0.003 * back, 0)
    for _ in range(12):                                                         # the edge spans the small hollows of temple and ear
        r0 = np.where(rim, np.maximum(f(r0[:, None])[:, 0], skin + 0.0008), 0)
    for _ in range(160):
        r = np.where(rim, r0, np.maximum(ob, g(r[:, None])[:, 0]))
    for _ in range(3):
        r = np.where(rim, r, 0.5 * r + 0.5 * g(r[:, None])[:, 0])
    x = c + dr * r[:, None]; x = HW.soft_rim(x, F, 10); dome = x.copy()
    # drawn into the knot: long folds from brow and temple over the ear to the nape, short ones round the knot
    s = np.arctan2(x[:, 0], x[:, 1] - c[1]) * 0.09; dz = x[:, 2] - K[2]; rr = np.hypot(s, dz); ph = np.arctan2(dz, s); pull = np.exp(-(rr / 0.042) ** 2)[:, None]; x = x + pull * (K + [0, -0.004, 0] - x) * [0.25, 1, 0.45]; nn = vnormals(x, F); amp = np.zeros(len(x))
    for k, (p0, ln, w, a) in enumerate(((0.10, 0.23, 0.050, 1.0), (0.36, 0.24, 0.055, 0.9), (0.66, 0.21, 0.060, 0.8), (1.05, 0.12, 0.075, 0.55), (1.55, 0.09, 0.08, 0.4), (2.02, 0.12, 0.075, 0.55), (2.45, 0.21, 0.060, 0.85), (2.75, 0.24, 0.055, 0.9), (3.02, 0.23, 0.050, 1.0))):
        p0 += rng.uniform(-0.05, 0.05); ln *= rng.uniform(0.85, 1.12); D = ph - p0 - rng.uniform(-0.6, 0.6) * rr; e = np.exp(-(D / w) ** 2) - 0.45 * np.exp(-((D - 1.5 * w) / w) ** 2); amp += a * e * st(0.012, 0.045, rr) * st(ln, ln * 0.45, rr)
    keep = 0.45 + 0.55 * np.clip(edge_d / 0.02, 0, 1); x = x + nn * (0.0075 * amp * keep + 0.0010 * (np.sin(x[:, 0] * 90 + 3 * np.sin(x[:, 2] * 42)) * np.sin(x[:, 1] * 65 + x[:, 2] * 55)) * np.clip(edge_d / 0.03, 0, 1))[:, None]
    # the flat pattern: a strip over the crown and two sides, so that no thread is stretched; the threads run on from one to the other and no seam is drawn
    print(f"   head-cloth {len(F)} tris, edge {1000 * np.median((r - skin)[rim]):.1f} mm off the skin", flush=True)
    W = np.zeros((len(x), len(B.bones))); W[:, B.bi["head"]] = 1; m = gusset(dict(x=dome, bind=x, W=W, F=F), 0.046, 0.0062); m["x"] = m["bind"].copy(); m["edges"] = {k: v for k, v in m["edges"].items() if v[1] == "open"}; m["uvv"] = np.zeros((len(m["x"]), 2)); m["uvv"][m["F"].ravel()] = m["uv"].reshape(-1, 2); m["thick"] = 0.003
    return m

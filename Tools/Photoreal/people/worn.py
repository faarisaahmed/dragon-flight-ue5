"""Last round (2 January), numpy in the outfits venv: clothes that are worn, not fitted. Legs, sleeves, trunk and hems of a finished person get creases, slack and dirt, in mesh and maps.

  bl.py --cmd <C.PY> Tools/Photoreal/people/worn.py <id>[,<id>] [--nopaint]
      src8/<id>_c.npz and src8/<id>_outfit_*.png (the files before this step, copied there once) -> <id>_c.npz, textures/<id>_outfit_{BaseColor,Normal,ORM}.png (and _b_BaseColor)

One height h(p), metres, over the cloth as a function of the place p in the rest pose: rows of creases (crest round, valley narrow) that run across the limb where it bends and where the cloth is
tied, and slacken between. What is tight (belt, garters, cords) holds it down. The mesh takes h as far as its triangles can; the normal map takes the whole of it, so coarse and fine agree.
slack(): the large shape: the trunk garment hangs over a belt that sags a little to one side, the leg narrows to the ankle and swells at the calf. All layers move by the same field.
Faces, uv, weights, pose shapes, names stay."""
import json
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
import paint as PT  # noqa: E402
import wool as W  # noqa: E402
from body import Body, vnormals  # noqa: E402

ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
nz = W.nz
MUD = PT.MUD
# blouse: how far the garment stands over the belt (m); dip: how far the belt sags in front and at one side (m); trunk, arm, leg, wrap: strength of the creases; hem: how uneven the lower edge (m);
# dirt: how dirty the hems, knees and seat are
WHO = {"tiund_hornman": dict(blouse=0.013, dip=0.014, trunk=1.0, arm=1.0, leg=1.1, wrap=1.0, hem=0.010, dirt=1.0), "tiund_netthrower": dict(blouse=0.012, dip=0.012, trunk=0.9, arm=0.9, leg=1.2, wrap=1.0, hem=0.010, dirt=1.0),
       "tiund_thrownetter": dict(blouse=0.010, dip=0.012, trunk=0.8, arm=0.8, leg=1.2, wrap=1.0, hem=0.008, dirt=1.0), "tiund_smokeman": dict(blouse=0.011, dip=0.012, trunk=0.9, arm=0.8, leg=1.2, wrap=1.0, hem=0.008, dirt=1.0),
       "tiund_lagleader": dict(blouse=0.006, dip=0.010, trunk=0.5, arm=0.5, leg=1.2, wrap=1.0, hem=0.006, dirt=1.0), "tiund_watch": dict(blouse=0.010, dip=0.012, trunk=0.8, arm=0.8, leg=1.2, wrap=1.0, hem=0.008, dirt=1.0),
       "islander_woman": dict(blouse=0.016, dip=0.010, trunk=0.8, arm=1.0, leg=0.0, wrap=0.0, hem=0.0, dirt=0.7)}
TIED = ("belt", "garter_l", "garter_r", "cord_", "guard_", "float_lash")          # what presses the cloth down
TRUNK = ("coat", "tunic", "kirtle", "jerkin", "mail")
_G = {}


def cn(p, scale, seed):
    """soft noise, mean 0, spread about 1, with an even slope (cubic), for heights"""
    from scipy import ndimage as ND
    n = 40
    if seed not in _G:
        _G[seed] = ND.spline_filter(np.random.default_rng(seed).standard_normal((n, n, n)), order=3, mode="grid-wrap").astype("f4")
    return ND.map_coordinates(_G[seed], ((p / scale + 500.37) % n).T, order=3, mode="grid-wrap", prefilter=False) * 1.9


def crest(u):
    """0..1, period 1: a round crest, a narrow valley"""
    f = 0.5 + 0.5 * np.cos(2 * np.pi * u); return f ** 0.65


def row(p, d, lam, warp, seed, full=0.35):
    """a row of creases lam apart, crests across the direction d, bent by noise, running out and coming again"""
    m = ss((cn(p * [1, 1, 1.5], lam * 1.9, seed + 1) + full) / 1.1); u = (p @ d) / lam + warp * cn(p, lam * 2.4, seed) + 0.9 * warp * cn(p, lam * 5.0, seed + 2); return crest(u) * m * (1 + 0.28 * cn(p, lam * 1.3, seed + 4)).clip(0.3, 1.6), m


class Shape:
    """the places on one person that the creases go by"""
    def __init__(s, cid, B, o, n):
        s.q = WHO[cid]; s.B = B; H = B.H; s.H = H; x = o["x"].astype(float); s.n = n; s.k = (H("head")[2] - H("foot_l")[2]) / 1.5
        v = lambda *w: np.unique(o["F"][np.isin(o["part"], [i for i, k in enumerate(n) if k.startswith(w)])])
        b = x[v("belt")] if len(v("belt")) else x[:0]; b = b[np.abs(b[:, 2] - np.median(b[:, 2])) < 0.045]; s.zb = float(np.median(b[:, 2])); s.by = float(0.5 * (b[:, 1].min() + b[:, 1].max()))
        g = x[v("garter_l", "garter_r")]; s.zg = float(np.median(g[:, 2])) if len(g) else H("calf_l")[2] - 0.05; s.tied = x[v(*TIED)]; s.seed = 7 + sum(map(ord, cid)) % 50
        sh = x[v("shoe_l", "shoe_r")]; s.zs = float(sh[:, 2].max()) if len(sh) else 0.2
        s.arm = np.array([[B.bi[a + e] for a in ("upperarm", "lowerarm", "hand")] for e in ("_l", "_r")])

    def share(s, w):
        return w[:, s.arm.ravel()].sum(1)

    def slack(s, p, arm):
        """where every layer goes, as one field"""
        q, H = s.q, s.H; d = np.zeros_like(p); tr = 1 - ss((arm - 0.15) / 0.5); z = p[:, 2] - s.zb; r = p[:, :2] - [0, s.by]; rr = np.maximum(np.linalg.norm(r, axis=1), 1e-6); u = r / rr[:, None]; front = ss((-u[:, 1] + 0.3) / 1.2)
        over = np.exp(-((z - 0.055) / 0.030) ** 2) * (z > 0.008) * ss((z - 0.008) / 0.03); k = np.clip(0.72 + 0.55 * cn(p * [1, 1, 0.25], 0.055, s.seed + 3), 0.05, 1.7); d[:, :2] += u * (q["blouse"] * over * k * tr)[:, None]; d[:, 2] -= q["blouse"] * 0.55 * over * k * tr
        w = np.exp(-(z / 0.085) ** 4) * tr; d[:, 2] -= q["dip"] * w * (0.95 * front - 0.25 + 0.45 * np.clip(r[:, 0] / 0.17, -1, 1) * (1 if s.seed % 2 else -1))
        if q["leg"] or q["wrap"]:                                                     # a leg is no pipe: calf behind, hollow above the ankle
            for e, sg in (("_l", 1), ("_r", -1)):
                a, b = H("calf" + e), H("foot" + e); t = (a[2] - p[:, 2]) / (a[2] - b[2]); ax = a + np.clip(t, -0.5, 1)[:, None] * (b - a); c = (p - ax)[:, :2]; m = (p[:, 0] * sg > 0) & (t > -0.3) & (arm < 0.3); bk = ss((c[:, 1] / np.maximum(np.linalg.norm(c, axis=1), 1e-6) + 0.2) / 1.1)
                f = 0.11 * np.exp(-((t - 0.30) / 0.17) ** 2) * bk - 0.10 * np.exp(-((t - 0.70) / 0.17) ** 2) - 0.035 * np.exp(-((t - 0.02) / 0.08) ** 2); d[:, :2] += np.where(m[:, None], c * f[:, None], 0)
        return d

    def height(s, p, kind, arm, hold):
        """h (metres, 0 and up) and its shade for the colour: -1 in a valley, towards +0.5 on a crest, 0 where nothing is creased"""
        q, H, k = s.q, s.H, s.seed * 10; h = np.zeros(len(p)); t_ = np.zeros(len(p)); near = lambda z, m, w: np.exp(-((z - m) / w) ** 2); free = ss((hold - 0.002) / 0.020)
        def add(amp, zone, f):
            nonlocal h, t_
            f, m = f if isinstance(f, tuple) else (f, np.ones(len(p))); z = amp * zone * free; h = h + z * f; t_ = t_ + z / 0.006 * (f - 0.62 * m)
        D = lambda *v: np.array(v) / np.linalg.norm(v)
        if kind == "breeks" and q["leg"]:
            zk = H("calf_l")[2]; z = p[:, 2]; g = z - s.zg; A = q["leg"]; sx = np.sign(p[:, 0]); bag = near(g, 0.045, 0.045); m = p.copy(); m[:, 0] = np.abs(m[:, 0]); back = ss((p[:, 1] - H("calf_l")[1] + 0.03) / 0.07)
            add(0.0095 * A, bag * (0.75 + 0.5 * back), row(m + [0, 0, 1] * (sx * 0.013)[:, None], D(0.25, 0.30, 1), 0.036, 0.34, k + 1, 0.9)); add(0.0085 * A, near(z, zk + 0.10, 0.09), row(p, D(0.5, -0.35, 1), 0.058, 0.42, k + 3, 0.5)); add(0.0072 * A, ss((z - zk - 0.10) / 0.10), row(p, D(0.7, 0.3, 0.75), 0.070, 0.45, k + 5)); h = h + 0.006 * A * near(g, 0.030, 0.022) * free
        elif kind in ("wrap", "hose") and q["wrap"]:
            A = q["wrap"]; z = p[:, 2]; c = p[:, :2] - np.where(p[:, :1] > 0, 1, -1) * [H("calf_l")[0] * 0.5 + H("foot_l")[0] * 0.5, 0] - [0, H("calf_l")[1] * 0.5 + H("foot_l")[1] * 0.5]; th = np.arctan2(c[:, 1], c[:, 0]) / (2 * np.pi) * np.where(p[:, 0] > 0, 1, -1)
            t = z / 0.050 + th + 0.16 * cn(p, 0.06, k + 11); fr = t % 1.0; st = np.where(fr < 0.88, 0.35 + 0.65 * fr / 0.88, 0.35 + 0.65 * (1 - fr) / 0.12); loose = 0.55 + 0.45 * np.clip(cn(p, 0.075, k + 12), -1, 1.4)          # a strip wound round the leg: every turn lies over the last one, its edge stands off
            add(0.0042 * A, np.ones(len(p)) * loose, st); add(0.0036 * A, 0.35 + near(z, s.zs + 0.02, 0.05), row(p, D(0.35, -0.5, 1), 0.026, 0.36, k + 13, 0.45)); add(0.0040 * A, near(z, s.zg - 0.035, 0.03), row(p, D(-0.3, 0.4, 1), 0.024, 0.3, k + 15, 0.5))
        elif kind == "shoe" and q["wrap"]:
            z = p[:, 2]; add(0.0034, near(z, 0.125, 0.045), row(p, D(0.15, 0.35, 1), 0.020, 0.35, k + 21, 0.7)); add(0.0022, near(z, 0.05, 0.03) * ss((H("foot_l")[1] - 0.03 - p[:, 1]) / 0.05), row(p, D(0.1, 1, 0.3), 0.021, 0.35, k + 23, 0.4)); add(0.0030, near(z, s.zs - 0.02, 0.03), row(p, D(1, 0.6, 0.35), 0.034, 0.3, k + 25, 0.6))
        elif kind in TRUNK:
            z = p[:, 2] - s.zb; zs = H("upperarm_l")[2] - s.zb; tr = 1 - ss((arm - 0.15) / 0.45); A = q["trunk"] * (0.8 if kind == "jerkin" else 1.0); sx = np.sign(p[:, 0]) + (p[:, 0] == 0); m = p.copy(); m[:, 0] = np.abs(m[:, 0]); m = m + np.array([0.0, 0.011, 0.017]) * sx[:, None]; r = p[:, :2] - [0, s.by]; side = np.clip(np.abs(r[:, 0]) / np.maximum(np.linalg.norm(r, axis=1), 1e-6), 0, 1)
            add(0.0070 * A, tr * near(z, 0.055, 0.050), row(p, D(0.45, 0.45, 1.0), 0.046, 0.5, k + 31, 0.55)); add(0.0075 * A, tr * ss((z - 0.04) / 0.06) * ss((zs - 0.02 - z) / 0.10) * ((0.35 + 0.65 * side) if kind != "kirtle" else 0.85), row(m, D(-0.62, 0.25, 1.0), 0.062, 0.5, k + 33, 0.3))          # out of the gathering over the belt, and up to the armpit
            add(0.0065 * A, tr * near(z, zs - 0.07, 0.07) * ss((np.abs(p[:, 0]) - 0.07) / 0.07), row(m, D(0.9, 0.3, 0.75), 0.040, 0.35, k + 35, 0.6)); flute = np.stack([np.arctan2(p[:, 0], -p[:, 1] + s.by) * 0.17, np.zeros(len(p)), p[:, 2] * 0.22], 1)
            add(0.0070 * A, tr * near(z, -0.055, 0.055) * (kind != "kirtle"), (lambda m: (crest(flute[:, 0] / 0.056 + 0.6 * cn(p * [1, 1, 0.3], 0.08, k + 37)) * m, m))(ss((cn(p * [1, 1, 0.4], 0.08, k + 38) + 0.6) / 1.2)))
            if (arm > 0.02).any():
                wa = ss((arm - 0.25) / 0.5) * q["arm"]
                for e, sg in (("_l", 1), ("_r", -1)):
                    a, b, c = H("upperarm" + e), H("lowerarm" + e), H("hand" + e); on = (p[:, 0] * sg > 0) * wa; u, v = nz(b - a), nz(c - b); l1, l2 = np.linalg.norm(b - a), np.linalg.norm(c - b); up = (p - b) @ u; lo = (p - b) @ v; t = np.where(lo > 0, lo, np.minimum(up, 0)); f = nz(u + v); inner = nz(np.cross(u, np.cross(v, u)) + 1e-9); bend = np.clip((p - b) @ inner / 0.045, -1, 1)          # inner: the side towards which the elbow closes
                    add(0.0095, on * near(t, 0.005, 0.060) * (0.60 + 0.40 * bend), row(p, nz(f + 0.28 * inner), 0.036, 0.50, k + 41 + sg, 0.6)); add(0.0060, on * near(t, l2 * 0.62, 0.075), row(p, nz(v + 0.75 * inner), 0.040, 0.60, k + 45 + sg, 0.15)); add(0.0062, on * near(t, -l1 * 0.60, 0.085), row(p, nz(u + np.array([0.0, 0.55, 0.25])), 0.050, 0.42, k + 49 + sg, 0.45))
        elif kind == "cape":
            r = np.arctan2(p[:, 0], -p[:, 1] + H("neck_01")[1]) * 0.22; low = ss((H("neck_01")[2] - 0.02 - p[:, 2]) / 0.12); add(0.0055, low, (lambda m: (crest(r / 0.060 + 0.31 + 0.7 * cn(p * [1, 1, 0.4], 0.11, k + 51)) * m, m))(ss((cn(p, 0.11, k + 52) + 0.5) / 1.3)))
        elif kind == "hood":
            add(0.0030, near(p[:, 2], H("neck_01")[2] + 0.02, 0.05), row(p, D(0.3, 0.4, 1), 0.050, 0.6, k + 55, 0.0))
        elif kind == "sash":
            add(0.0016, np.ones(len(p)) * (p[:, 2] > s.zb + 0.03), row(p, D(0.75, 0.1, 0.75), 0.040, 0.6, k + 57, -0.1))
        return h, np.clip(t_, -1, 0.6)


def kind_of(name):
    for k in ("breeks", "hose", "wrap", "cape", "hood", *TRUNK):
        if name == k or (k == "wrap" and name in ("wrap_l", "wrap_r")):
            return k
    return "shoe" if name in ("shoe_l", "shoe_r") else "sash" if name == "sash" else None


def weld(x):
    return np.unique(np.round(x, 5), axis=0, return_inverse=True)[1].reshape(-1)


def normals(x, F, w):
    """per point, the same on both sides of a seam"""
    c = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); g = np.zeros((w.max() + 1, 3))
    for j in range(3):
        np.add.at(g, w[F[:, j]], c)
    return nz(g)[w]


def rim_dist(x, F, sel):
    """metres from every point of these faces to the open edge of their sheet, lower edges only"""
    from scipy.spatial import cKDTree
    f = F[sel]; w = weld(x)[f]; e = np.sort(np.concatenate([w[:, [0, 1]], w[:, [1, 2]], w[:, [2, 0]]]), 1); ids = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); u, i, c = np.unique(e, axis=0, return_inverse=True, return_counts=True); r = np.unique(ids[c[i.reshape(-1)] == 1]); d = np.full(len(x), 9.0); v = np.unique(f)
    if len(r):
        d[v] = cKDTree(x[r]).query(x[v])[0]
    return d


def shaped(S, o, hold_tree, lod):
    """the mesh of one level: -> new piece and, per point, arm share and distance to what ties"""
    n = S.n; x = o["x"].astype(float); F = o["F"]; w = weld(x); arm = S.share(o["W"].astype(float)); hold = hold_tree.query(x)[0] if hold_tree is not None else np.full(len(x), 9.0); lay = np.full(len(x), -1); lay[F.ravel()] = np.repeat(o["part"], 3); kinds = [kind_of(k) for k in n]
    n0 = np.zeros_like(x); h = np.zeros(len(x)); main = np.zeros(len(x), bool)
    for i, k in enumerate(kinds):
        f = F[o["part"] == i]
        if not len(f):
            continue
        v = np.unique(f); n0[v] = normals(x, f, w)[v]
        if k:
            h[v] = S.height(x[v], k, arm[v], hold[v])[0]; main[v] = True
    if lod:
        h *= (1, 0.8, 0.55)[lod]
    m = np.zeros(w.max() + 1); c = np.zeros(w.max() + 1); np.add.at(m, w, h); np.add.at(c, w, 1)          # one height where two corners meet
    d = np.where(main[:, None], n0 * (m / c)[w][:, None], 0); slack = S.slack(x, arm); y = x + d + slack
    for i, k in enumerate(kinds):                                                     # hems hang unevenly
        if k in ("coat", "cape", "jerkin", "tunic") and S.q["hem"]:
            r = rim_dist(x, F, o["part"] == i); v = np.nonzero(r < 1)[0]; lim = 0.10; low = ss((lim - r[v]) / lim) * (x[v, 2] < (S.zb if k != "cape" else 9)) * (arm[v] < 0.4); y[v, 2] += S.q["hem"] * low * np.clip(cn(x[v] * [1, 1, 0.2], 0.075, S.seed + 91), -1.5, 1.5) * (0.6 if k == "cape" else 0.3 if k == "jerkin" else 1)
    go = ~main                                                                        # what lies on the cloth goes along
    if go.any():
        for i, k in enumerate(n):
            v = np.unique(F[o["part"] == i])
            if kinds[i] or not len(v) or k.startswith(("shift", "mask", "cap", "spout", "kerchief", "kertail")):
                continue
            under = main & np.isin(lay, [j for j, q in enumerate(kinds) if q]); y[v] += W.carry(x[v], x[under], d[under])
    q = dict(o); q["x"] = y.astype("f4"); N = o["N"].astype(float)
    for i in range(len(n)):
        fs = o["part"] == i
        if fs.any():
            f = F[fs]; N[fs] = nz(N[fs] + normals(y, f, w)[f] - normals(x, f, w)[f])
    q["N"] = N.astype("f4"); return q, arm, hold


def under(B, o, old, rounds=3):
    """cloth that now comes through what is worn over it is laid in under it there, as cull.py does it: measured in the frames of cull.py, for every level of its own"""
    import cull as CU
    import fitw
    from scipy.spatial import cKDTree
    o = dict(o); F = o["F"].astype(np.int64); w = weld(old["x"]); m = w.max() + 1; T = w[F]; T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]; A = fitw.adj(T, m); co = np.asarray(B.co, float); bt = cKDTree(co); was = sum(sum(v) for v in CU.layers(B, {"outfit": old})[2].values()); best = None; said = []
    for k in range(rounds + 1):
        ok, ko, per, _ = CU.layers(B, {"outfit": o}); s_ = sum(sum(v) for v in per.values()); said.append(round(s_)); best = (s_, o["x"].copy()) if best is None or s_ < best[0] else best
        if k == rounds or s_ < was * 0.97:
            break
        x = o["x"].astype(float); a = np.zeros(m); c = np.zeros(m); q = ko / np.maximum(ok + ko, 1)
        for j in range(3):
            np.add.at(a, w[F[:, j]], q); np.add.at(c, w[F[:, j]], 1)
        v = np.minimum(1, 2 * a / np.maximum(c, 1))[:, None]; u = v.copy()
        for _ in range(4):
            u = np.maximum(0.85 * A(u), v)
        d, i = bt.query(x); n = (x - co[i]) / np.maximum(d, 1e-6)[:, None]; far = np.clip((d - 0.004) / 0.008, 0, 1); o["x"] = (x - n * (far * u[w, 0] * 0.008)[:, None]).astype("f4")
    o["x"] = best[1]; x0, x1 = old["x"].astype(float), o["x"].astype(float); N = old["N"].astype(float)
    for i in np.unique(o["part"]):
        fs = o["part"] == i; f = F[fs]; N[fs] = nz(N[fs] + normals(x1, f, w)[f] - normals(x0, f, w)[f])
    o["N"] = N.astype("f4"); print(f"   cloth through cloth, cm2 over all clips: before this step {was:.0f}, after the creases {said}", flush=True); return o


def frames_of(x, F, uv):
    X = x[F]; e1, e2, d1, d2 = X[:, 1] - X[:, 0], X[:, 2] - X[:, 0], uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]; det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]; det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]; return nz((e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det), nz((e2 * d1[:, :1] - e1 * d2[:, :1]) / det)


def basis(nn, tg, bt):
    t = nz(tg - nn * (tg * nn).sum(1, keepdims=True)); b = np.cross(nn, t); return t, b * np.sign((b * bt).sum(1, keepdims=True))


def keep_old(cid):
    d = os.path.join(C.CACHE, "src8"); os.makedirs(d, exist_ok=True)
    for a, b in [(os.path.join(C.CACHE, cid + "_c.npz"), cid + "_c.npz")] + [(os.path.join(C.SHIPPED, "textures", f"{cid}_outfit{k}.png"), f"{cid}_outfit{k}.png") for k in ("_BaseColor", "_Normal", "_ORM", "_b_BaseColor")]:
        if os.path.exists(a) and not os.path.exists(os.path.join(d, b)):
            shutil.copy2(a, os.path.join(d, b))
    return d


def run(cid, paint=True):
    from PIL import Image
    from scipy import ndimage as ND
    from scipy.spatial import cKDTree
    Image.MAX_IMAGE_PIXELS = None
    src = keep_old(cid); z = np.load(os.path.join(src, cid + "_c.npz"), allow_pickle=True); P = z["P"].item(); o = P["outfit"]; n = W.names(o); B = Body(cid); S = Shape(cid, B, o, n); tree = cKDTree(S.tied) if len(S.tied) else None; q, arm, hold = shaped(S, o, tree, 0)
    for l, k in ((1, "outfit1"), (2, "outfit2")):
        P[k] = under(B, shaped(S, P[k], tree, l)[0], P[k])
    q = under(B, q, o); P["outfit"] = q; np.savez_compressed(os.path.join(C.CACHE, cid + "_c.npz"), P=np.array(P, dtype=object), bones=z["bones"]); d = np.linalg.norm(q["x"] - o["x"], axis=1) * 1000; print(f"[worn] {cid} belt {S.zb:.3f} garter {S.zg:.3f}; moved, mm: mean {d.mean():.1f}, 95% {np.percentile(d, 95):.1f}, most {d.max():.1f}", flush=True)
    if not paint:
        return
    I = {k: np.asarray(Image.open(os.path.join(src, f"{cid}_outfit_{k}.png"))) for k in ("BaseColor", "Normal", "ORM")}; R = I["Normal"].shape[0]; F, uv = o["F"], o["uv"].astype(float); x0, x1 = o["x"].astype(float), q["x"].astype(float); tid, bar = W.atlas(None, uv, R); kinds = [kind_of(k) for k in n]
    tg0, bt0 = frames_of(x0, F, uv); tg1, bt1 = frames_of(x1, F, uv); Nm = I["Normal"][..., :3].copy(); more = [I["BaseColor"]] + ([np.asarray(Image.open(os.path.join(src, f"{cid}_outfit_b_BaseColor.png")))] if os.path.exists(os.path.join(src, f"{cid}_outfit_b_BaseColor.png")) else []); BC = [b.copy() for b in more]; orm = I["ORM"].copy(); ro = orm.shape[0]; e = 0.0006; ys = np.zeros((R, R), "f4") + 0.5; done = np.zeros((R, R), bool)
    for i, k in enumerate(kinds):
        if not k or not (o["part"] == i).any():
            continue
        on = np.nonzero((tid >= 0) & np.isin(tid, np.nonzero(o["part"] == i)[0])); rim = rim_dist(x0, F, o["part"] == i)
        for c in range(0, len(on[0]), 400000):
            r, s = on[0][c:c + 400000], on[1][c:c + 400000]; t = tid[r, s]; w = bar[r, s].astype(float); f = F[t]; mix = lambda a: np.einsum("nk,nk...->n...", w, a[f]); p = mix(x0); nn = nz(np.einsum("nk,nkj->nj", w, o["N"][t].astype(float))); ta, ba = basis(nn, tg0[t], bt0[t]); a, hd, rm = mix(arm), mix(hold), mix(rim); m = I["Normal"][r, s, :3] / 127.5 - 1
            H = lambda v: S.height(v, k, a, hd); h0, dark = H(p); gt, gb = (H(p + e * ta)[0] - h0) / e, (H(p + e * ba)[0] - h0) / e; old = ta * m[:, :1] + ba * m[:, 1:2] + nn * np.maximum(m[:, 2:], 0.2); g = np.stack([gt, gb], 1); g *= (1 / np.sqrt(1 + (np.linalg.norm(g, axis=1) / 1.1) ** 2))[:, None]; new = nz(old - ta * g[:, :1] - ba * g[:, 1:])
            n1 = nz(np.einsum("nk,nkj->nj", w, q["N"][t].astype(float))); tb, bb = basis(n1, tg1[t], bt1[t]); v = np.stack([(new * tb).sum(1), (new * bb).sum(1), np.maximum((new * n1).sum(1), 0.15)], 1); Nm[r, s] = np.clip((nz(v) + 1) * 127.5, 0, 255).round().astype(np.uint8)
            dark = -dark; cm = PT.cloud(p, 0.05, S.seed + 61); cs = PT.cloud(p, 0.014, S.seed + 63); u2 = np.einsum("nk,nkj->nj", w, o["uv2"][t].astype(float)); slub = PT.noise(np.c_[u2[:, 0] / 0.0026, u2[:, 1] / 0.045, 0 * a], 1.0, 71) + PT.noise(np.c_[u2[:, 0] / 0.045, u2[:, 1] / 0.0026, 0 * a + 5], 1.0, 73); wool_ = k not in ("jerkin", "shoe", "hood", "cape") or cid == "islander_woman"
            sh = 1 - 0.27 * np.clip(dark, 0, 1) + 0.09 * np.clip(-dark, 0, 1); lo = p[:, 2]; leg = k in ("breeks", "wrap", "hose", "shoe"); D_ = S.q["dirt"]
            hem = ss((0.035 * (1 + 0.5 * cm + 0.3 * cs) - rm) / 0.030) * (lo < S.zb - 0.05) if k in ("coat", "tunic", "kirtle") else ss((0.018 * (1 + 0.5 * cm) - rm) / 0.016) * 0.7 if k in ("cape", "jerkin", "sash") else 0 * lo; cuff = ss((0.05 * (1 + 0.5 * cm) - rm) / 0.04) * (a > 0.6) * (k in TRUNK)
            knee = np.exp(-((lo - S.H("calf_l")[2] - 0.015) / 0.06) ** 2) * ss((S.H("calf_l")[1] + 0.01 - p[:, 1]) / 0.05) * np.clip(0.75 + 0.5 * cm, 0, 1.2) * (k == "breeks"); seat = np.exp(-((lo - S.zb + 0.20) / 0.09) ** 2) * ss((p[:, 1] - S.by - 0.03) / 0.06) * np.clip(0.55 + 0.5 * cm, 0, 1) * (k in ("coat", "tunic")); foot = ss((0.24 + 0.07 * cm + 0.03 * cs - lo) / 0.16) * leg
            grime = np.clip(D_ * (0.62 * hem + 0.50 * cuff + 0.45 * knee + 0.30 * seat + 0.42 * foot + 0.18 * np.clip(dark, 0, 1) * ss((0.75 - lo) / 0.4)), 0, 0.72)
            for b in BC:
                col = b[r, s, :3] / 255.0; col = col * (sh * (1 + (0.030 if wool_ else 0.014) * slub + 0.035 * cs))[:, None]; tint = MUD * (0.78 + 0.16 * cm + 0.10 * cs)[:, None]; col = col * (1 - grime[:, None]) + (0.55 * tint + 0.45 * col * tint / 0.24) * grime[:, None]
                if k in ("jerkin", "shoe"):                                           # leather rubs pale on the crests
                    rub = np.clip(-dark * 1.8, 0, 1) * np.clip(0.5 + 0.6 * cs, 0, 1) * 0.16; col = col + rub[:, None] * (np.array([0.50, 0.40, 0.30]) - col)
                b[r, s, :3] = np.clip(col * 255, 0, 255).round().astype(np.uint8)
            ys[r, s] = np.clip(0.5 - 0.5 * np.clip(dark, -1, 1) * 0.9 - 0 * lo, 0, 1); done[r, s] = True
    near = ND.distance_transform_edt(~done, return_distances=True, return_indices=True); k = (near[0] > 0) & (near[0] < 7) & (tid < 0); j = near[1][0][k], near[1][1][k]; Nm[k] = Nm[j]
    for b in BC:
        b[k] = b[j]
    f = R // ro; occ = ys[::f, ::f][:ro, :ro]; on = done[::f, ::f][:ro, :ro]; v = orm[..., 0].astype("f4"); orm[..., 0] = np.where(on, np.clip(v * (0.72 + 0.56 * occ), 0, 255), v).astype(np.uint8); v = orm[..., 1].astype("f4"); orm[..., 1] = np.where(on, np.clip(v + 14 * (0.5 - occ), 40, 255), v).astype(np.uint8)
    os.makedirs(C.TEX, exist_ok=True)
    for name, v in (("Normal", Nm), ("BaseColor", BC[0]), ("ORM", orm), *((("b_BaseColor", BC[1]),) if len(BC) > 1 else ())):
        Image.fromarray(v).save(os.path.join(C.TEX, f"{cid}_outfit_{name}.png"), compress_level=6)
    print(f"[worn] {cid} maps written, {int(done.sum())} texels", flush=True)


if __name__ == "__main__":
    for c in sys.argv[1].split(","):
        run(C.full(c), "--nopaint" not in sys.argv)

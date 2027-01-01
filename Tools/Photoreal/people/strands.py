"""Round five: hair that got loose. A head-cloth or a braid keeps nobody's hair like a cap: short ends stand along the hair line, and some longer strands have come out at brow, temple and
nape and hang or blow where they like. Called by wool.py for the two women; thin strips with the lone hairs of the strand atlas (cells 8 to 11 of 20)."""
import numpy as np
from scipy.spatial import cKDTree

from body import vnormals

WHO = {"islander_woman": dict(n=(40, 14, 18), wind=0.25, seed=5), "islander_gaelwoman": dict(n=(30, 11, 14), wind=0.15, seed=9)}
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def loose(cid, P, B):
    w = WHO[cid]; rng = np.random.default_rng(w["seed"]); h, b = P["hair"], P["body"]; x = h["x"].astype(float); bx = b["x"].astype(float); N = vnormals(bx, b["F"]); m = bx[:, 2] > B.H("neck_01")[2] - 0.02; S, N = bx[m], N[m]; t = cKDTree(S); c = B.H("head") + [0, -0.01, 0.07]; ey = P["eyes"]["x"]; ze = float(np.median(ey[:, 2])); yf = float(ey[:, 1].min())
    d, _ = t.query(x); near = (d < 0.006) & (x[:, 2] > ze - 0.01); r = x - c; az = np.degrees(np.arctan2(r[:, 0], -r[:, 1])); pool = {"brow": near & (np.abs(az) < 50) & (x[:, 2] > ze + 0.03), "temple": near & (np.abs(az) > 50) & (np.abs(az) < 105), "nape": (d < 0.012) & (np.abs(az) > 120) & (x[:, 2] < ze)}
    X, NN, U = [], [], []; seg = 7
    for (k, q), n in zip(pool.items(), w["n"]):
        i = np.nonzero(q)[0]
        if len(i) < 10:
            continue
        lo, hi = np.percentile(az[i] % 360 if k == "nape" else az[i], [2, 98]); want = rng.uniform(lo, hi, n) if k != "temple" else rng.choice([-1, 1], n) * rng.uniform(52, 100, n); ai = az[i] % 360 if k == "nape" else az[i]; p = x[[i[rng.choice(np.argsort(np.abs(ai - a_))[:25])] for a_ in want]] + rng.normal(0, 0.001, (n, 3)); out = unit((p - c) * [1, 1, 0.3]); side = np.sign(p[:, 0] + 1e-6)[:, None] * np.array([[1.0, 0, 0]]); L = {"brow": rng.uniform(0.022, 0.060, n), "temple": rng.uniform(0.04, 0.115, n), "nape": rng.uniform(0.035, 0.10, n)}[k]
        v = {"brow": out * 0.10 + side * rng.uniform(0.3, 1.1, (n, 1)) + [0, -0.05, -0.10], "temple": out * 0.25 + [0, -0.10, -0.55], "nape": out * 0.5 + side * rng.uniform(-0.3, 0.8, (n, 1)) + [0, 0, -0.5]}[k]; v = unit(v + rng.normal(0, 0.28, (n, 3))); curl = unit(rng.normal(0, 1, (n, 3))); ph = rng.uniform(0, 6.3, n); pts = [p]
        for s in range(seg):
            f = (s + 1) / seg; v = unit(v + np.array([w["wind"] * 0.25, 0.05, -0.34]) * f + curl * (0.22 * np.sin(ph + 4.5 * f))[:, None]); p = p + v * (L / seg)[:, None]; dd, j = t.query(p, k=4); g = 1 / (dd + 1e-3) ** 2; g /= g.sum(1, keepdims=True); nn = unit((N[j] * g[..., None]).sum(1)); e = ((p - (S[j] * g[..., None]).sum(1)) * nn).sum(1); p = p + nn * np.where(dd[:, 0] < 0.02, np.maximum(0.0016 - e, 0), 0)[:, None]; pts.append(p)
        pts = np.stack(pts, 1); ax = unit(np.gradient(pts, axis=1)); no = unit(pts - c); sd = unit(np.cross(no, ax)); wd = rng.uniform(0.0035, 0.0075, n)[:, None, None] * 0.5 * np.linspace(1, 0.75, seg + 1)[None, :, None]; X.append(np.stack([pts - sd * wd, pts + sd * wd], 2).reshape(n, -1, 3)); NN.append(np.repeat(no[:, :, None], 2, 2).reshape(n, -1, 3))
        cell = rng.integers(8, 11, n); fl = rng.random(n) < 0.5; u0, u1 = (cell + 0.04) / 20, (cell + 0.96) / 20; u0, u1 = np.where(fl, u1, u0), np.where(fl, u0, u1); vv = np.tile(np.linspace(0.985, 0.62, seg + 1), (n, 1)); U.append(np.stack([np.stack([np.repeat(u0[:, None], seg + 1, 1), vv], 2), np.stack([np.repeat(u1[:, None], seg + 1, 1), vv], 2)], 2).reshape(n, -1, 2))
    X, NN, U = map(np.concatenate, (X, NN, U)); m, k = X.shape[:2]; T = np.array([q for j in range(seg) for q in ((2 * j, 2 * j + 3, 2 * j + 1), (2 * j, 2 * j + 2, 2 * j + 3))]); F = (T[None] + k * np.arange(m)[:, None, None]).reshape(-1, 3); W = np.zeros((m * k, h["W"].shape[1]), "f4"); W[:, B.bi["head"]] = 1; X, NN, U = X.reshape(-1, 3), NN.reshape(-1, 3), U.reshape(-1, 2); q = dict(h); o = len(h["x"])
    q.update(x=np.concatenate([h["x"], X]).astype("f4"), W=np.concatenate([h["W"], W]), F=np.concatenate([h["F"], F + o]).astype(h["F"].dtype), N=np.concatenate([h["N"], NN[F]]).astype("f4"), uv=np.concatenate([h["uv"], U[F]]).astype("f4"), uv2=np.concatenate([h["uv2"], np.zeros((len(F), 3, 2), "f4")]), col=np.concatenate([h["col"], np.ones((len(F), 3, 4), h["col"].dtype)]), mi=np.concatenate([h["mi"], np.full(len(F), h["mi"][0], h["mi"].dtype)]))
    P["hair"] = q; print(f"   {m} loose strands, {len(F)} tris", flush=True)

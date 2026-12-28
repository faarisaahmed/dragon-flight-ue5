"""Talus fans: a heap of fine scree with real fallen blocks lying on it, coarse at the foot and fine at the top, every stone
set down where it touches. All fans share one atlas of 20 stones ("rubble"). python3 talus.py [fan ...] (through bl.py --cmd)"""
import json
import os
import pickle
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation as Ro

import build as B
import detail
import glb
import lib
import mesh as M
import pieces
import turf as TF

CACHE = os.path.join(lib.ROOT, "Data/Photoreal/_cache/cliffs_lib/rubble.pkl")
SIZES = [((2.9, 2.0, 1.7), 34), ((2.5, 1.8, 1.2), 34), ((2.2, 1.7, 1.6), 32), ((3.3, 1.9, 1.6), 34), ((1.9, 1.5, 1.1), 30)] + \
        [((a, a * b, a * c), 17) for a, b, c in ((.95, .75, .6), (.8, .7, .5), (1.1, .6, .55), (.9, .8, .75), (.75, .5, .4), (1.2, .8, .5), (.85, .6, .6))] + \
        [((a, a * b, a * c), 9) for a, b, c in ((.42, .75, .6), (.36, .7, .5), (.45, .6, .55), (.3, .8, .75), (.4, .5, .35), (.34, .8, .5), (.38, .6, .6), (.32, .7, .45))]


def rubble(res=4096):
    if os.path.exists(CACHE):
        return pickle.load(open(CACHE, "rb"))
    parts = []
    for i, (s, div) in enumerate(SIZES):
        sp = pieces.boulder(s, 700 + i, chips=.10 if div > 20 else 0.)
        sp.pop("turf", None)
        sp["tris"] = 4200 if div > 20 else 1100 if div > 12 else 300
        # one tile size and one pattern scale for all, so that they sit in one material
        sp["look"] = pieces.Look(**dict(sp["look"].__dict__, pale=.62, green=.5, ochre=.25))
        sh = B.shape(sp, max(s) / div)
        sh["part"] = np.full(len(sh["v"]), i)
        sh["v"] = sh["v"] + np.array([i * 5., 0, 0], "f4")
        parts.append(sh)
    n = np.cumsum([0] + [len(p["v"]) for p in parts])
    al = dict(f=np.concatenate([p["f"] + k for p, k in zip(parts, n)]), A={k: np.concatenate([p["A"][k] for p in parts]) for k in parts[0]["A"]}, tv=None, tf=None, rk=parts[0]["rk"])
    for k in ("v", "n", "kind", "back", "part"):
        al[k] = np.concatenate([p[k] for p in parts])
    sp = pieces.boulder((2., 1.5, 1.2), 1)
    sp["tile"] = 1.2
    r = B.finish("rubble", sp, al, res, keep_parts=True)
    st = []
    for i in range(len(SIZES)):
        fm = r["part"][r["F"][:, 0]] == i
        P, F, N, u0, u1 = M.compact(r["P"], r["F"][fm], r["N"], r["uv0"], r["uv1"])
        P = P - [i * 5., 0, 0]
        P = P - (P.max(0) + P.min(0)) / 2
        st.append((P.astype("f4"), F, N, u0, u1, float(max(SIZES[i][0])), 0 if SIZES[i][1] > 20 else 1 if SIZES[i][1] > 12 else 2))
    out = dict(stones=st, col=B.jpg(r["col"], 90), orm=B.jpg(r["orm"], 88))
    pickle.dump(out, open(CACHE, "wb"))
    return out


def scree():
    """The fine stuff: gray_rocks (CC0 scan) in basalt's colour."""
    c = lib.lin(lib._img(lib._find("gray_rocks", "diff"), 2048))
    l = c @ np.array([.2126, .7152, .0722], "f4")
    l = l / l.mean()
    g = c / (c.mean((0, 1)) + 1e-6)
    col = np.array([.150, .134, .124]) * (.75 * l[..., None] + .25 * g) ** 1.05
    n = lib._img(lib._find("gray_rocks", "nor_gl"), 2048)
    a = lib._img(lib._find("gray_rocks", "arm"), 2048)
    im = lambda x, q=90: B.jpg((np.clip(x, 0, 1) * 255 + .5).astype("u1"), q)
    return im(detail.srgb(col)), im(n), im(np.dstack([a[..., 0], np.clip(a[..., 1], .7, 1), a[..., 0] * 0]))


FANS = dict(talus_fan_a=dict(cones=[(0, 2., 17., 27.)], x=(-33, 33), y=(-31, 3), n=(60, 620, 3000), seed=1, moss=.35),
            talus_fan_b=dict(cones=[(0, 1.5, 9., 14.5)], x=(-18, 18), y=(-17.5, 3), n=(20, 240, 1700), seed=2, moss=.9),
            talus_fan_c=dict(cones=[(-17, 2, 11., 17.), (1, 2.5, 14., 21.), (18, 2, 9.5, 15.)], x=(-39, 39), y=(-24.5, 3), n=(62, 640, 3000), seed=3, moss=.6))


def heap(c, X, Y, rng):
    z = np.full(X.shape, -9.)
    for x0, y0, h, r in c["cones"]:
        d = np.hypot((X - x0) * .92, Y - y0) / r
        a = np.arctan2(Y - y0, X - x0)
        rr = 1 + .10 * np.sin(a * 5 + x0) + .06 * np.sin(a * 11 + 1.3 * x0)     # chutes
        t = np.clip(d / rr, 0, 1.3)
        z = np.logaddexp(z * 1.6, (h * (1 - t) ** 1.12 if False else h * np.sign(1 - t) * np.abs(1 - t) ** 1.10) * 1.6) / 1.6
    return z


def lay(name):
    c = FANS[name]
    rng = np.random.default_rng(c["seed"])
    R = rubble()
    g = .10
    xs, ys = np.arange(c["x"][0], c["x"][1], g), np.arange(c["y"][0], c["y"][1], g)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    from scipy import ndimage as ndi
    base = heap(c, X, Y, rng)
    r = ndi.gaussian_filter(rng.normal(size=X.shape), 9)
    r2 = ndi.gaussian_filter(rng.normal(size=X.shape), 2.5)
    base = base + .22 * r / r.std() + .05 * r2 / r2.std()
    H = base.copy()
    gx, gy = (ndi.gaussian_filter(q, 4) for q in np.gradient(base, g))
    top = max(q[2] for q in c["cones"])
    P_, F_, N_, U0, U1 = [], [], [], [], []
    nv = 0
    for cls, n in enumerate(c["n"]):
        pool = [s for s in R["stones"] if s[6] == cls]
        for _ in range(n):
            P, F, N, u0, u1, m, _c = pool[rng.integers(len(pool))]
            best = None
            sc = {0: rng.uniform(.5, 1.25), 1: rng.uniform(.55, 1.2), 2: rng.uniform(.5, 1.15)}[cls]
            for _t in range(14 if cls < 2 else 8):
                # big blocks run furthest
                while True:
                    i, j = rng.integers(3, X.shape[0] - 3), rng.integers(3, X.shape[1] - 3)
                    b = base[i, j]
                    if b < -.35 or b > top or Y[i, j] > 2.2:
                        continue
                    q = 1 - np.clip(b / top, 0, 1)
                    if rng.random() < (q ** 2.6 + .015, q ** .9 * .9 + .06, .55 + .2 * q)[cls]:
                        break
                # lying along the slope, a little askew
                sl = np.array([gx[i, j], gy[i, j]])
                ax = np.array([sl[1], -sl[0], 0.])
                tilt = Ro.from_rotvec(ax / (np.linalg.norm(sl) + 1e-6) * np.arctan(np.linalg.norm(sl)) * rng.uniform(.5, 1.1))
                ro = (tilt * Ro.from_euler("zxy", [rng.uniform(0, 6.28), rng.normal() * .22, rng.normal() * .22])).as_matrix()
                Q = P @ ro.T * sc
                a, bb = np.round(Q[:, 0] / g).astype(int) + i, np.round(Q[:, 1] / g).astype(int) + j
                ok = (a >= 0) & (a < X.shape[0]) & (bb >= 0) & (bb < X.shape[1])
                if ok.mean() < .98:
                    continue
                low = Q[:, 2] < 0
                hgt = (H[a[ok & low], bb[ok & low]] - Q[ok & low, 2])
                z0 = np.percentile(hgt, 62) - (.20, .16, .10)[cls] * m * sc
                over = np.clip(H[a[ok], bb[ok]] - base[a[ok], bb[ok]], 0, None)
                lift = np.percentile(over, 85) / (m * sc)       # lying on other stones?
                if best is None or lift < best[0]:
                    best = (lift, i, j, ro, Q, a, bb, ok, z0)
            if best is None or best[0] > (.22, .30, .45)[cls]:
                continue
            _l, i, j, ro, Q, a, bb, ok, z0 = best
            np.maximum.at(H, (a[ok], bb[ok]), Q[ok, 2] + z0)
            P_.append(Q + [xs[i], ys[j], z0])
            N_.append(N @ ro.T)
            F_.append(F + nv)
            U0.append(u0)
            U1.append(u1)
            nv += len(Q)
    P, N, F, u0, u1 = (np.concatenate(q).astype(t) for q, t in ((P_, "f4"), (N_, "f4"), (F_, "i4"), (U0, "f4"), (U1, "f4")))
    B.log(name, "stones", len(P_), "tris", len(F))
    # the heap under them
    k = 3
    hx, hy, hz = X[::k, ::k], Y[::k, ::k], base[::k, ::k]
    a, b = hx.shape
    I = np.arange(a * b).reshape(a, b)
    q = np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 4)
    q = q[(hz.reshape(-1)[q] > -.9).any(1)]
    hp = np.stack([hx, hy, hz], -1).reshape(-1, 3)
    uv = np.stack([hp[:, 0], (hp[:, 1]) * 1.18 + .2 * hp[:, 2]], 1) / 2.3
    uv = uv + .05 * np.sin(hp[:, [1, 0]] * .35)
    hf = M.tris(q)
    hp, hf, uv = M.compact(hp.astype("f4"), hf, uv)
    hn = M.vert_n(hp, hf)
    prims = [dict(P=P, N=N, F=F, UV0=u0, UV1=u1, mat=0), dict(P=hp, N=hn, F=hf, UV0=uv * [1, -1], mat=1)]
    fn, ar = M.face_n(hp, hf)
    ce = hp[hf].mean(1)
    pat = np.sin(ce[:, 0] * .5 + 2 * np.sin(ce[:, 1] * .23)) + np.sin(ce[:, 1] * .61 + 1.7 * np.sin(ce[:, 0] * .31))
    G = TF.tufts(ce, fn, ar, rng, dens=26., keep=np.clip(pat * .5 + c["moss"] - .55, 0, 1) * (ce[:, 2] > 1.2), length=(.12, .4), fat=.7)
    if G:
        prims.append(dict(P=G[0], N=G[1], F=G[2], UV0=G[3], mat=2))
    sc_, sn, so = scree()
    half = lambda s, n=2048: B.jpg(np.asarray(Image.open(os.path.join(detail.OUT, s)).resize((n, n), Image.BOX)), 90)
    imgs = [("T_Rubble_D", "image/jpeg", R["col"]), ("T_Rubble_ORM", "image/jpeg", R["orm"]), ("T_BasaltDetail_N", "image/jpeg", half("T_BasaltDetail_N.jpg")),
            ("T_ScreeFine_D", "image/jpeg", sc_), ("T_ScreeFine_N", "image/jpeg", sn), ("T_ScreeFine_ORM", "image/jpeg", so), ("T_GrassBlade_D", "image/jpeg", open(os.path.join(detail.OUT, "T_GrassBlade_D.jpg"), "rb").read())]
    p = lambda a, b: {"baseColorTexture": {"index": a}, "metallicRoughnessTexture": {"index": b}, "metallicFactor": 1., "roughnessFactor": 1.}
    mats = [{"name": "M_CliffRubble", "pbrMetallicRoughness": p(0, 1), "occlusionTexture": {"index": 1, "strength": .7}, "normalTexture": {"index": 2, "texCoord": 1}},
            {"name": "M_CliffScree", "pbrMetallicRoughness": p(3, 5), "occlusionTexture": {"index": 5}, "normalTexture": {"index": 4, "scale": 1.2}},
            {"name": "M_CliffGrass", "doubleSided": True, "pbrMetallicRoughness": {"baseColorTexture": {"index": 6}, "metallicFactor": 0., "roughnessFactor": .85}}]
    if not G:
        mats, imgs = mats[:2], imgs[:6]
    out = os.path.join(sys.argv[sys.argv.index("--dir") + 1] if "--dir" in sys.argv else B.OUTDIR, name + ".glb")
    glb.write(out, prims, mats, imgs, name=name)
    al = np.concatenate([P, hp])
    json.dump(dict(tris=int(sum(len(q["F"]) for q in prims)), size=[round(float(q), 2) for q in al.max(0) - al.min(0)], lo=[round(float(q), 2) for q in al.min(0)], hi=[round(float(q), 2) for q in al.max(0)],
                   px_per_cm=2.5, res=4096, detail_tile_m=1.2, MB=round(os.path.getsize(out) / 1e6, 1), materials=[m["name"] for m in mats], stones=len(P_)), open(out[:-4] + ".meta.json", "w"))
    B.log("wrote", out)


if __name__ == "__main__":
    n = [a for a in sys.argv[1:] if a in FANS] or list(FANS)
    for q in n:
        lay(q)

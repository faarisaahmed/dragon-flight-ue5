"""Step 5f, last on the head maps: collar seam blended into the body map, tapered nape, no stray mole, calmer lids and creases, scalp in the real mean hair colour.  venv python finish.py id[,id]   (after eyes/groom: needs the hair colour map)"""
import json, sys, numpy as np, common as K, build as BD, geo as G
from PIL import Image
from scipy.spatial import cKDTree
R = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json")); mp = None; up = lambda a, s: np.asarray(Image.fromarray(a.astype("f4")).resize((s, s), Image.BICUBIC)); dn = lambda a, s: np.asarray(Image.fromarray(a.astype("f4")).resize((s, s), Image.BOX)); img = lambda a: Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype("u1"))
up3 = lambda a, s: np.dstack([up(a[..., i], s) for i in range(a.shape[2])]); dn3 = lambda a, s: np.dstack([dn(a[..., i], s) for i in range(a.shape[2])])
for cid in sys.argv[1].split(","):
    p, pb, S = K.TEX + f"/{cid}_skin_head_", K.TEX + f"/{cid}_skin_body_", R[cid]; im = Image.open(p + "BaseColor.jpg"); cm = im.info.get("comment", b"")
    if b"finish" in cm: print("already", cid); continue
    A = BD.lin(np.asarray(im.convert("RGB")).astype("f4") / 255); SZ = A.shape[0]; rng = np.random.default_rng(sum(map(ord, cid)))
    if mp is None: mp = BD.Maps(SZ)
    X, Y, Z = (mp.Pf[..., i] for i in range(3)); f = K.smooth(-.05, -.07, Y); mask = lambda S_: sum(BD.hairline(X, Y, Z - d * f, S_) for d in (.001, .004, .008, .013)) / 4
    # --- nape: skin comes back where the old square hairline was painted
    old, new = mask(dict(S, taper=0)), mask(S); gone = np.clip(old * 1.6, 0, 1) * (1 - np.clip(new * 1.3, 0, 1)) * K.smooth(-.03, -.015, Y); q = 1024; w = dn(((old < .02) & (Z < 1.66) & (Y > -.05)).astype("f4"), q); lo = up3(G.blur(dn3(A, q), .016 * mp.px * q / SZ, w + 1e-5), SZ); n1, n2 = mp.noise(rng, 1.4, 2), mp.noise(rng, 7, 2); n1 /= n1.std(); n2 /= n2.std()
    sk = lo * (1 + .045 * n1 + .05 * n2)[..., None] * np.stack([1 + 0 * n1, 1 - .03 * n2, 1 - .035 * n2], -1); A = A * (1 - gone[..., None]) + sk * gone[..., None]
    h = np.asarray(Image.open(K.TEX + f"/{cid}_hair_BaseColor.png").resize((1024, 512), Image.BOX)).astype("f4") / 255; hc = (BD.lin(h[..., :3]) * h[..., 3:]).sum((0, 1)) / h[..., 3].sum(); strand = np.clip(.5 + .28 * BD.aniso(mp, rng, .30, 6, 90), 0, 1); rim = new * (1 - new) * 4 * K.smooth(-.03, -.01, Y) * (Z < 1.70); k = np.clip(rim * strand * 1.1, 0, .8)[..., None]; A = A * (1 - k) + hc * .5 * k
    deep = G.blur(BD.hairline(X, Y, Z - .020 * f - .004, S).astype("f4"), .0025 * mp.px) * np.clip(new * 1.6 - .6, 0, 1); k = (deep * .97)[..., None]; A = A * (1 - k) + np.maximum(hc * (.26 + .42 * strand[..., None]), .010) * k
    # --- one mole for everybody was one too many
    b = G.blur(A, .004 * mp.px); dark = K.smooth(.62, .45, A.mean(-1) / np.maximum(b.mean(-1), 1e-4)) * (Z < 1.545) * (new < .02); dark = np.clip(G.blur(dark.astype("f4"), .0005 * mp.px) * 3, 0, 1)[..., None]; A = A * (1 - dark) + G.blur(A, .006 * mp.px, 1 - dark[..., 0] + 1e-4) * dark
    # --- creases are shadow, not orange paint
    fr = (K.smooth(1.686, 1.694, Z) * K.smooth(-.080, -.092, Y) * K.smooth(.060, .050, np.abs(X)) * (1 - np.clip(new * 3, 0, 1)))[..., None]; b = G.blur(A, .005 * mp.px); r = A / np.maximum(b, 1e-4); g = r.mean(-1, keepdims=True); r2 = np.where(r < 1, (.5 * r + .5 * g) ** .62, r); A = A * (1 - fr) + b * r2 * fr
    # --- real position of every texel
    D = np.load(K.CACHE + f"/out/{cid}.npz"); V, T, uv, mt = D["V"], D["T"], D["uv"], D["mat"]; m0 = mt == 0; t, _, tid, bw = G.uv_raster(T[m0], uv[m0], q); M = tid >= 0; P = np.full((q, q, 3), 9., "f4"); P[M] = G.interp(V, t, tid, bw)[M]
    # --- lids: the low tone moves towards the cheek below
    d = np.min([np.linalg.norm(P - e, axis=-1) for e in D["eyec"]], 0); ch = np.any([(np.abs(P[..., 0] - e[0]) < .010) & (np.abs(P[..., 2] - e[2] + .032) < .007) & (P[..., 1] < e[1] + .02) for e in D["eyec"]], 0); assert ch.sum() > 50; L = dn3(A, q); cheek = np.median(L[ch], 0); b = G.blur(L, .0022 * mp.px * q / SZ); nose = np.min(np.abs(P[..., :1] - D["eyec"][:, 0]), -1) > .0125; k = K.smooth(.0215, .0165, d) * .72 * np.where(nose, .55, 1); k = up(G.blur((k * M).astype("f4"), 2.5), SZ).clip(0, 1)[..., None]; ratio = up3(np.clip(cheek * np.array([.90, .88, .87]) / np.maximum(b, 1e-3), .5, 2.2), SZ); A = A * (1 - k) + A * ratio * k
    # --- collar: colour, gloss and relief run into the body map
    eh, eb = set(), {}
    for a_, b_, c_ in T[m0]: eh |= {(min(a_, b_), max(a_, b_)), (min(b_, c_), max(b_, c_)), (min(a_, c_), max(a_, c_))}
    for tri, u in zip(T[mt == 1], uv[mt == 1]):
        for i in range(3):
            a_, b_ = tri[i], tri[(i + 1) % 3]; e = (min(a_, b_), max(a_, b_))
            if e in eh: ua, ub = u[i], u[(i + 1) % 3]; eb[e] = (V[a_], V[b_], ua, ub, u.mean(0))
    s = np.linspace(0, 1, 9)[:, None]; pos, ub_ = [], []
    for a_, b_, ua, ub, uc in eb.values():
        if a_[2] > D["heads"][list(D["bones"]).index("neck_01")][2] + .08 or np.abs(a_[0]) > .25: continue
        pos.append(a_ * (1 - s) + b_ * s); ub_.append((ua * (1 - s) + ub * s) * .7 + uc * .3)
    pos, ub_ = np.vstack(pos), np.vstack(ub_); dist, nb = cKDTree(pos).query(P[M], k=12); wt = 1 / (dist + .002) ** 2; wt /= wt.sum(1, keepdims=True); wm = np.zeros((q, q), "f4"); wm[M] = K.smooth(.030, .0035, dist[:, 0]); wm = np.where(M, wm, 0)
    def field(name, lin):
        o = np.asarray(Image.open(pb + name).convert("RGB")).astype("f4") / 255; o = BD.lin(o) if lin else o; o = dn3(o, 1024); c = G.sample(G.blur(o, 2.0), ub_); F = np.zeros((q, q, 3), "f4"); F[M] = (c[nb] * wt[..., None]).sum(1); return G.fill(F, M)
    wf = G.fill(wm[..., None], M)[..., 0]; W = np.clip(up(wf, SZ), 0, 1)[..., None]; tone = up3(field("BaseColor.jpg", True), SZ); b = G.blur(A, .004 * mp.px); hi = np.clip(A / np.maximum(b, 1e-4), .6, 1.4); B = tone * (1 + (hi - 1) * .45); A = A * (1 - W) + B * W
    img(BD.srgb(np.clip(A, 0, 1))).save(p + "BaseColor.jpg", quality=95, subsampling=0, comment=cm + b" finish")
    o = np.asarray(Image.open(p + "ORM.jpg").convert("RGB")).astype("f4") / 255; z = o.shape[0]; w2 = np.clip(up(wf, z), 0, 1)[..., None]; g2 = dn(gone, z)[..., None]; dp = dn(deep, z)[..., None]; o = o * (1 - g2) + np.array([.92, .50, 0]) * g2; o = o * (1 - dp) + np.array([.34, .82, 0]) * dp; o = o * (1 - w2) + up3(field("ORM.jpg", False), z) * w2; img(o).save(p + "ORM.jpg", quality=93, subsampling=0)
    n = np.asarray(Image.open(p + "Normal.png").convert("RGB")).astype("f4") / 255; n = n * (1 - .85 * W) + np.array([.5, .5, 1.]) * .85 * W; img(n).save(p + "Normal.png", compress_level=6); print("[finish]", cid, "edges", len(eb), "cheek", cheek.round(3), "hair", hc.round(3), flush=True)

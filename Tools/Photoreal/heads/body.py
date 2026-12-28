"""Step 5b: body skin maps; the hands are the point: knuckle folds, skin-line network, veins, tendons, nails, wear.  venv python body.py id[,id] [size]"""
import json, sys, time, zlib
import numpy as np, common as K, geo as G, person as PP, build as BD
from PIL import Image
from scipy.spatial import cKDTree
lin, srgb, g_ = BD.lin, BD.srgb, BD.g_
F, UV, ISL = PP.F, PP.UV, PP.ISL


def body(cid, SZ):
    t0 = time.time(); S = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))[cid]; rng = np.random.default_rng(zlib.crc32(cid.encode()) + 9); D = np.load(K.BASE + f"/{cid}.npz"); V = D["V"][:PP.N]; bones = [str(b) for b in D["bones"]]; hd = D["heads"]; ix = {b: i for i, b in enumerate(bones)}; age = S.get("age", .3)
    m = (ISL == 0) | (ISL >= 5); f, uv, mu = F[m], UV[m], PP.MHUV[m]; t, ut, tid, bw = G.uv_raster(f, uv, SZ); M = tid >= 0; T, B = t[tid[M]], bw[M][..., None]; N = BD.vn_angle(V, G.tri(F)); P = (V[T] * B).sum(1); n = (N[T] * B).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True)
    W = D["W"][:PP.N]; w = (W[T] * B).sum(1).astype("f4"); isl = np.concatenate([ISL[m], ISL[m]])[tid[M]]
    J = np.stack([ut[:, 1] - ut[:, 0], ut[:, 2] - ut[:, 0]], -1); e = np.stack([V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]], -1) @ np.linalg.inv(J); mpt = np.sqrt(np.linalg.norm(np.cross(e[..., 0], e[..., 1]), axis=1)) / SZ          # metres per texel
    H, A3 = np.zeros(M.sum(), "f8"), None; full = lambda a: (lambda o: (o.__setitem__(M, a), o)[1])(np.zeros((SZ, SZ) + a.shape[1:], "f4"))
    mp = type("M", (), {})(); mp.SZ, mp.px, mp.M = SZ, 1 / np.median(mpt[(np.concatenate([ISL[m], ISL[m]]) == 5)]), M; noise = lambda mm, o=1: BD.Maps.noise(mp, rng, mm, o)[M]
    hand = np.zeros(len(P)); dorsal = np.zeros(len(P)); knuck = np.zeros(len(P)); nail = np.zeros(len(P)); vein = np.zeros(len(P)); fold = np.zeros(len(P)); fore = np.zeros(len(P)); tipm = np.zeros(len(P))
    gr = json.load(open(K.BASE + "/groups.json")); nv = np.zeros(PP.N); nv[[i for i in gr["fingernails"] if i < PP.N]] = 1; nail = K.smooth(.45, .75, (nv[T] * B[..., 0]).sum(1))
    for s in "lr":
        sx = 1 if s == "l" else -1; side = P[:, 0] * sx > 0; wr = hd[ix["hand_" + s]]; el = hd[ix["lowerarm_" + s]]; ax = wr - el; L = np.linalg.norm(ax); ax /= L; tf = ((P - el) @ ax) / L; armw = w[:, [ix["lowerarm_" + s], ix["hand_" + s]] + [ix[b] for b in bones if b.endswith("_" + s) and b.split("_")[0] in ("index", "middle", "ring", "pinky", "thumb")]].sum(1); on = side & (armw > .4)
        fore = np.where(on, np.maximum(fore, K.smooth(.45, .90, tf)), fore); hand = np.where(on, np.maximum(hand, K.smooth(.93, 1.0, tf)), hand)
        kn = {b: hd[ix[f"{b}_01_{s}"]] for b in ("index", "middle", "ring", "pinky")}; u = kn["middle"] - wr; u /= np.linalg.norm(u); q = kn["index"] - kn["pinky"]; back = np.cross(u, q); back /= np.linalg.norm(back)
        hv = np.unique(F[ISL == (5 if np.sign(V[F[ISL == 5]][..., 0].mean()) == sx else 6)]); nn_ = N[np.intersect1d(hv, np.array([i for i in gr["fingernails"] if i < PP.N]))].mean(0); back *= np.sign(back @ nn_)
        q = np.nonzero(on & (hand > .01))[0]; p, nq = P[q], n[q]; do = np.zeros(len(q)); kq = np.zeros(len(q)); hq = np.zeros(len(q)); fq = np.zeros(len(q)); tq = np.zeros(len(q)); base_d = nq @ back
        jitter = noise(2.5)[q]; warp = noise(6.0)[q]
        for b in ("index", "middle", "ring", "pinky", "thumb"):
            j = [hd[ix[f"{b}_0{i}_{s}"]] for i in (1, 2, 3)]; j.append(j[2] + (j[2] - j[1]) * .82); fw = w[q][:, [ix[f"{b}_0{i}_{s}"] for i in (1, 2, 3)]].sum(1); onf = fw > .5
            a2 = j[2] - j[1]; a2 /= np.linalg.norm(a2); bk = back - a2 * (back @ a2)
            if b == "thumb": nt = N[np.intersect1d(np.nonzero(nv)[0], np.nonzero(W[:, ix[f"thumb_03_{s}"]] > .5)[0])]; bk = nt.mean(0) if len(nt) else bk; bk = bk - a2 * (bk @ a2)
            bk /= np.linalg.norm(bk); lat = np.cross(a2, bk); base_d = np.where(onf, nq @ bk, base_d)
            for k in (0, 1, 2):
                a = j[min(k + 1, 3)] - j[k]; a /= np.linalg.norm(a); r = p - j[k]; x = r @ a; y = r @ lat; near = np.linalg.norm(r, axis=1) < .024; dm = K.smooth(.05, .5, nq @ bk) * near; size = (.0075, .0066, .0048)[k] * (1.15 if b == "thumb" else 1); xb = x + (y / .0075) ** 2 * .0011 * np.sign(x) + warp * .00022
                env = np.exp(-(x / size) ** 2) * np.exp(-(y / .0085) ** 2) * dm; per = (.0021, .0016, .0012)[k]; ph = xb / per * np.pi; groove = -np.abs(np.cos(ph + jitter * .25)) ** 5
                hq += env * groove * (.00030, .00036, .00022)[k] * (.75 + .6 * age); kq = np.maximum(kq, np.exp(-(x / (size * 1.25)) ** 2) * np.exp(-(y / .008) ** 2) * dm); fq = np.maximum(fq, env * -groove)
                pm = K.smooth(-.15, -.5, nq @ bk) * near * (k > 0 or b != "thumb"); d0 = xb - (0 if k else .019); cr = np.exp(-(d0 / .00055) ** 2) + .6 * np.exp(-((d0 - .0021) / .0004) ** 2) * (k == 1); hq -= pm * cr * .00035; fq = np.maximum(fq, pm * cr * .8)
            tq = np.maximum(tq, onf * K.smooth(-.003, .012, (p - j[2]) @ a2))
            if b != "thumb":                                              # tendon to every finger
                a = j[0] - wr; l = np.linalg.norm(a); a /= l; r = p - wr; x = r @ a; off = r - x[:, None] * a; y = off @ np.cross(a, back); hq += .00075 * (.45 + .8 * age) * np.exp(-(y / .0021) ** 2) * K.smooth(.12, .40, x / l) * K.smooth(1.05, .88, x / l) * K.smooth(.2, .7, nq @ back) * (1 - onf)
        # veins on the back of the hand: from the gaps between the knuckles towards the wrist, joining
        ks = [kn[b] for b in ("index", "middle", "ring", "pinky")]; paths = []
        for a_, b_ in zip(ks[:-1], ks[1:]): g0 = (a_ + b_) / 2; paths.append([g0, g0 * .66 + wr * .34 + rng.normal(0, .003, 3), g0 * .28 + wr * .72 + rng.normal(0, .0035, 3), wr - ax * .035 + rng.normal(0, .005, 3)])
        c0, c1 = paths[0][1], paths[2][2]; paths += [[c0, (c0 + c1) / 2 + rng.normal(0, .004, 3), c1], [paths[1][1], paths[2][1] + rng.normal(0, .003, 3), ks[3] * .5 + wr * .5]]
        for pa in paths:
            pa = np.array(pa); tt = np.linspace(0, 1, 160); c = np.stack([np.interp(tt, np.linspace(0, 1, len(pa)), pa[:, i]) for i in range(3)], 1); c = np.stack([g_(c[:, i], 12) + g_(rng.standard_normal(160), 7) * .0042 for i in range(3)], 1); r = c @ back; tr = cKDTree(c - r[:, None] * back); dd, _ = tr.query(p - (p @ back)[:, None] * back, distance_upper_bound=.008); dd = np.where(np.isfinite(dd), dd, 9); v = np.exp(-(dd / .00125) ** 2) * K.smooth(.25, .7, nq @ back); hq += v * .00085 * S.get("veins", .7) * (.5 + .7 * age); vein[q] = np.maximum(vein[q], v)
        H[q] += hq * hand[q]; dorsal[q] = K.smooth(-.1, .35, base_d); knuck[q] = kq; fold[q] = fq; tipm[q] = tq
    # skin-line network: cells about 0.9 mm on the back, ridges (finger prints) are too small to matter
    hi = np.nonzero(hand > .02)[0]; yy, xx = np.nonzero(M); pt = np.c_[xx[hi], yy[hi]].astype("f4"); st = .00105 * mp.px; lo_, hi_ = pt.min(0), pt.max(0); gx, gy = np.meshgrid(np.arange(lo_[0], hi_[0], st), np.arange(lo_[1], hi_[1], st)); sd = np.c_[gx.ravel(), gy.ravel()] + rng.uniform(-.48, .48, (gx.size, 2)) * st; dk, _ = cKDTree(sd).query(pt, k=2, workers=4); net = K.smooth(.30, .02, (dk[:, 1] - dk[:, 0]) / st)
    nt = np.zeros(len(P)); nt[hi] = net; H -= nt * hand * (.4 + .6 * dorsal) * (1 - nail) * (1 - tipm * .5) * 5.5e-5 * (1 + .9 * age); n1, n2, n3 = noise(1.0, 2), noise(4, 2), noise(16, 2); H += (n1 * 1.0e-5 + n2 * 2.6e-5 * (1 + age)) * (1 - nail * .9)
    H += nail * (.00012 + 1.2e-5 * noise(.9)); crk = np.exp(-np.abs(noise(2.2, 2)) * 9) * np.clip(noise(9) - .4, 0, 1) * hand * (1 - nail) * S.get("chapped", .6); H -= crk * .00009
    Hi = G.fill(full(H), M); Hi = Hi
    # colour
    sk = S.get("bodyskin", "middleage_caucasian_male" if S["sex"] == "m" else "middleage_caucasian_female"); import glob; d = K.ROOT + "/Data/Downloads/BlenderUser/extensions/.user/user_default/mpfb/data/skins/"; im = lin(np.array(Image.open([x for x in glob.glob(d + sk + "/*.png") if "NRM" not in x and "SPEC" not in x][0]).convert("RGB")).astype("f4") / 255); muv = np.concatenate([mu[:, [0, 1, 2]], mu[:, [0, 2, 3]]])
    ph = full(G.sample(im, (muv[tid[M]] * B).sum(1))); ph = G.fill(ph, M); r = ph / np.maximum(np.stack([g_(ph[..., i], .010 * mp.px * .5) for i in range(3)], -1), 1e-3); A = lin(np.array(S["tone"], "f4"))[None] * np.exp(np.log(r[M].clip(.55, 1.6)) * .75)
    tan = S.get("tan", .5); wind = S.get("wind", .6); ex = np.clip(hand * (.45 + .55 * dorsal) + fore * .55 * (1 - hand), 0, 1); mel = -.26 * (.4 + tan) * (1 - ex) + ex * tan * .42 * (1 + .05 * n3) + S.get("grime", .35) * .10 * hand; blood = hand * (.18 + .30 * wind * knuck * dorsal + .22 * tipm + .10 * (1 - dorsal)) + .025 * n3 + .04 * n2 + fold * .22 * hand + crk * .5
    M_ = np.zeros((SZ, SZ), "f4"); M_[M] = hand * dorsal * (1 - nail); mp.P = None; sp = BD.spots(mp, rng, 1.6 + 4 * S.get("freckles", 0), (.3, 1.1), M_)[M] * (.10 + .34 * S.get("freckles", 0)) + BD.spots(mp, rng, .30, (1.0, 3.4), M_)[M] * .38 * S.get("agespots", 0); mel += sp
    dirt = S.get("grime", .35) * hand * (.55 * fold + .30 * nt * (.5 + .5 * np.clip(n3, 0, 2)) + .08 * np.clip(n2 + .4, 0, 2)); A = A * np.exp(-blood[:, None] * np.array([.12, .62, .52]) - mel[:, None] * np.array([.42, .72, 1.05]) - dirt[:, None] * np.array([.85, .95, 1.05]) - (vein * hand * .22)[:, None] * np.array([.42, .10, .02]))
    nc = lin(np.array(S["tone"], "f4")) * np.array([.92, .80, .82]); edge = nail * K.smooth(.98, .60, nail) ; A = A * (1 - nail[:, None] * .8) + nail[:, None] * .8 * nc * (1 + .05 * n1[:, None] + .07 * n3[:, None]);  A *= (1 - .55 * S.get("grime", .35) * 1.4 * K.smooth(.05, .5, nail) * K.smooth(.98, .55, nail))[:, None]; A = np.clip(A, .012, .8)
    Rg = .49 + .05 * n3 * .5 + .04 * nt * hand + .06 * fold - .20 * nail - .05 * hand * (1 - dorsal) + .05 * crk; ao = np.clip(1 - .45 * fold - .2 * nt * hand - .4 * crk, .2, 1)
    # normal map (LOD0 = base mesh)
    dv = np.zeros((PP.N, 3, 2)); c = np.zeros(PP.N); 
    for i in range(3): np.add.at(dv, t[:, i], e); np.add.at(c, t[:, i], 1)
    De = e[tid[M]]; a11, a22, a12 = (De[..., 0] ** 2).sum(1), (De[..., 1] ** 2).sum(1), (De[..., 0] * De[..., 1]).sum(1); de = a11 * a22 - a12 ** 2; gu = np.zeros((SZ, SZ)); gv = np.zeros((SZ, SZ)); gu[:, 1:-1] = (Hi[:, 2:] - Hi[:, :-2]) * SZ / 2; gv[1:-1] = -(Hi[2:] - Hi[:-2]) * SZ / 2; gu, gv = gu[M], gv[M]
    gd = De[..., 0] * ((a22 * gu - a12 * gv) / de)[:, None] + De[..., 1] * ((a11 * gv - a12 * gu) / de)[:, None]; gl = np.linalg.norm(gd, axis=1); gd *= np.minimum(1, 1.2 / np.maximum(gl, 1e-6))[:, None]; tg = De[..., 0]; tg = tg - (tg * n).sum(1, keepdims=True) * n; tg /= np.linalg.norm(tg, axis=1, keepdims=True); bt = np.cross(n, tg); v = np.stack([-(gd * tg).sum(1), -(gd * bt).sum(1), np.ones(len(gd))], -1); v /= np.linalg.norm(v, axis=1, keepdims=True)
    s8 = lambda x: (np.clip(x, 0, 1) * 255 + rng.random(x.shape[:2] + (1,))).clip(0, 255).astype("u1"); pre = K.TEX + f"/{cid}_skin_body_"; F_ = lambda a: G.fill(full(a.astype("f4")), M)
    Image.fromarray(s8(srgb(F_(A)))).save(pre + "BaseColor.jpg", quality=94, subsampling=0); Image.fromarray(s8(F_(v * .5 + .5))).save(pre + "Normal.png"); Image.fromarray(s8(F_(np.stack([ao, np.clip(Rg, .15, .9), 0 * ao], -1)))).resize((SZ // 2,) * 2, Image.LANCZOS).save(pre + "ORM.jpg", quality=94); print("[body]", cid, f"{time.time() - t0:.0f} s", "px/cm hands", round(mp.px / 100), flush=True)


if __name__ == "__main__":
    for c in sys.argv[1].split(","): body(c, int(sys.argv[2]) if len(sys.argv) > 2 else 4096)

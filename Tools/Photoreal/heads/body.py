"""Step 5b: body skin maps; the hands are the point: knuckle folds, skin-line network, veins, tendons, nails, wear.  venv python body.py id[,id] [size]"""
import json, sys, time, zlib
import numpy as np, common as K, geo as G, person as PP, masks as MK, skin as SK, tx as X_
from PIL import Image
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d
lin, srgb, sm = MK.lin, MK.srgb, MK.sm
g_ = lambda a, s: gaussian_filter1d(a, s, mode="nearest") if a.ndim == 1 else X_.blur(a.astype("f4"), s)
F, UV, ISL = PP.F, PP.UV, PP.ISL


def body(cid, SZ):
    t0 = time.time(); S = dict(json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))[cid], id=cid); hk = S.get("hand", "man"); od = {"young": 0, "man": .35, "thick": .75, "old": 1.25}[hk]; rng = np.random.default_rng(zlib.crc32(cid.encode()) + 9); D = np.load(K.BASE + f"/{cid}.npz"); V = D["V"][:PP.N]; bones = [str(b) for b in D["bones"]]; hd = D["heads"]; ix = {b: i for i, b in enumerate(bones)}; age = S.get("age", .3)
    m = (ISL == 0) | (ISL >= 5); f, uv, mu = F[m], UV[m], PP.MHUV[m]; t, ut, tid, bw = G.uv_raster(f, uv, SZ); M = tid >= 0; T, B = t[tid[M]], bw[M][..., None]; N = SK.vn_angle(V, G.tri(F)); P = (V[T] * B).sum(1); n = (N[T] * B).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True)
    W = D["W"][:PP.N]; w = (W[T] * B).sum(1).astype("f4"); isl = np.concatenate([ISL[m], ISL[m]])[tid[M]]
    J = np.stack([ut[:, 1] - ut[:, 0], ut[:, 2] - ut[:, 0]], -1); e = np.stack([V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]], -1) @ np.linalg.inv(J); mpt = np.sqrt(np.linalg.norm(np.cross(e[..., 0], e[..., 1]), axis=1)) / SZ          # metres per texel
    H, A3 = np.zeros(M.sum(), "f8"), None; full = lambda a: (lambda o: (o.__setitem__(M, a), o)[1])(np.zeros((SZ, SZ) + a.shape[1:], "f4"))
    mp = type("M", (), {})(); mp.SZ, mp.px, mp.M = SZ, 1 / np.median(mpt[(np.concatenate([ISL[m], ISL[m]]) == 5)]), M; noise = lambda mm, o=1: MK.Maps.noise(mp, rng, mm, o)[M]
    hand = np.zeros(len(P)); dorsal = np.zeros(len(P)); knuck = np.zeros(len(P)); nail = np.zeros(len(P)); vein = np.zeros(len(P)); fold = np.zeros(len(P)); fore = np.zeros(len(P)); tipm = np.zeros(len(P))
    gr = json.load(open(K.BASE + "/groups.json")); nv = np.zeros(PP.N); nv[[i for i in gr["fingernails"] if i < PP.N]] = 1; nail = np.zeros(len(P)); free = np.zeros(len(P)); luna = np.zeros(len(P)); cut = np.zeros(len(P)); ridge = np.zeros(len(P)); crease = np.zeros(len(P)); fr = K.fingers(D, V, N, nv > 0)
    for s in "lr":
        sx = 1 if s == "l" else -1; side = P[:, 0] * sx > 0; wr = hd[ix["hand_" + s]]; el = hd[ix["lowerarm_" + s]]; ax = wr - el; L = np.linalg.norm(ax); ax /= L; tf = ((P - el) @ ax) / L; armw = w[:, [ix["lowerarm_" + s], ix["hand_" + s]] + [ix[b] for b in bones if b.endswith("_" + s) and b.split("_")[0] in ("index", "middle", "ring", "pinky", "thumb")]].sum(1); on = side & (armw > .4)
        tfn = tf + .10 * SK.noise3(P, 77, .05) + .05 * SK.noise3(P, 78, .014); fore = np.where(on, np.maximum(fore, K.smooth(.42, .92, tfn)), fore); hand = np.where(on, np.maximum(hand, K.smooth(.93, 1.0, tf)), hand)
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
                hq += env * groove * (.00034, .00044, .00026)[k] * (.70 + .75 * od); kq = np.maximum(kq, np.exp(-(x / (size * 1.25)) ** 2) * np.exp(-(y / .008) ** 2) * dm); fq = np.maximum(fq, env * -groove)
                pm = K.smooth(-.15, -.5, nq @ bk) * near * (k > 0 or b != "thumb"); d0 = xb - (0 if k else .019); cr = np.exp(-(d0 / .00055) ** 2) + .6 * np.exp(-((d0 - .0021) / .0004) ** 2) * (k == 1); hq -= pm * cr * .00035; fq = np.maximum(fq, pm * cr * .8)
            tq = np.maximum(tq, onf * K.smooth(-.003, .012, (p - j[2]) @ a2))
            if b != "thumb":                                              # tendon to every finger
                a = j[0] - wr; l = np.linalg.norm(a); a /= l; r = p - wr; x = r @ a; off = r - x[:, None] * a; y = off @ np.cross(a, back); hq += .00060 * (.30 + .8 * od) * np.exp(-(y / .0021) ** 2) * K.smooth(.12, .40, x / l) * K.smooth(1.05, .88, x / l) * K.smooth(.2, .7, nq @ back) * (1 - onf)
        # veins on the back of the hand: from the gaps between the knuckles towards the wrist, joining
        ks = [kn[b] for b in ("index", "middle", "ring", "pinky")]; paths = []
        for a_, b_ in zip(ks[:-1], ks[1:]): g0 = (a_ + b_) / 2; paths.append([g0, g0 * .66 + wr * .34 + rng.normal(0, .003, 3), g0 * .28 + wr * .72 + rng.normal(0, .0035, 3), wr - ax * .035 + rng.normal(0, .005, 3)])
        c0, c1 = paths[0][1], paths[2][2]; paths += [[c0, (c0 + c1) / 2 + rng.normal(0, .004, 3), c1], [paths[1][1], paths[2][1] + rng.normal(0, .003, 3), ks[3] * .5 + wr * .5]]
        for pa in paths:
            pa = np.array(pa); tt = np.linspace(0, 1, 160); c = np.stack([np.interp(tt, np.linspace(0, 1, len(pa)), pa[:, i]) for i in range(3)], 1); c = np.stack([g_(c[:, i], 12) + g_(rng.standard_normal(160), 9) * .0075 for i in range(3)], 1); r = c @ back; tr = cKDTree(c - r[:, None] * back); dd, _ = tr.query(p - (p @ back)[:, None] * back, distance_upper_bound=.008); dd = np.where(np.isfinite(dd), dd, 9); v = np.exp(-(dd / .00125) ** 2) * K.smooth(.25, .7, nq @ back); hq += v * .00042 * S.get("veins", .7) * (.4 + .9 * od); vein[q] = np.maximum(vein[q], v)
        # palm: heart, head and life line with a few branches, wrist lines; from the frame of the hand
        Lh = np.linalg.norm(kn["middle"] - wr); la = kn["index"] - kn["pinky"]; Wh = np.linalg.norm(la); la = la / Wh; la -= u * (la @ u); la /= np.linalg.norm(la); r_ = p - wr; X, Y = r_ @ u / Lh, (r_ - (kn["middle"] - wr)) @ la / Wh; X = X + warp * .006; Y = Y + jitter * .004; pal = K.smooth(-.05, -.45, nq @ back) * (w[q][:, ix["hand_" + s]] > .3); lines = [([(.74, -.72), (.80, -.45), (.84, -.10), (.93, .22), (1.0, .32)], 1.), ([(.74, .62), (.72, .30), (.64, -.10), (.52, -.48)], .9), ([(.76, .60), (.66, .28), (.46, .10), (.24, .06), (.08, .10)], 1.15), ([(.60, .02), (.72, -.02), (.86, -.05)], .45), ([(.03, -.45), (.01, 0), (.03, .45)], .8), ([(-.05, -.45), (-.07, 0), (-.05, .42)], .55)]
        for _ in range(int(9 + 10 * od)): a_, b_ = rng.uniform(.15, .95), rng.uniform(-.6, .5); an, l_ = rng.uniform(0, 3.1), rng.uniform(.06, .2); lines.append(([(a_, b_), (a_ + np.cos(an) * l_, b_ + np.sin(an) * l_ * 1.2)], rng.uniform(.18, .42)))
        for pt_, st_ in lines:
            c_ = np.array(pt_); tt = np.linspace(0, 1, 500); c_ = np.stack([g_(np.interp(tt, np.linspace(0, 1, len(c_)), c_[:, i]), 45) + g_(rng.standard_normal(500), 24) * .026 for i in (0, 1)], 1) * [Lh, Wh]; dd, i_ = cKDTree(c_).query(np.c_[X * Lh, Y * Wh], distance_upper_bound=.006); ok = np.isfinite(dd); dd = np.where(ok, dd, 9); e_ = np.sin(np.pi * np.clip(np.where(ok, i_, 0) / 499 * .92 + .04, 0, 1)) ** .5; g0 = e_ * st_ * pal; hq -= g0 * (np.exp(-(dd / .00055) ** 2) * .00038 + np.exp(-(dd / .0020) ** 2) * .00022); fq = np.maximum(fq, g0 * np.exp(-(dd / .0006) ** 2) * .9); crease[q] = np.maximum(crease[q], g0 * np.exp(-(dd / .0009) ** 2))
        H[q] += hq * hand[q]; dorsal[q] = K.smooth(-.1, .35, base_d); knuck[q] = kq; fold[q] = fq; tipm[q] = tq
    for nm, f in fr.items():                                              # nails: plate, pale half-moon, free edge, cuticle, folds at the sides
        x, y, h_, yc, x0, x1, wn = K.nailplane(f, V); fw = w[:, ix[nm.replace("_", "_03_")]]; q = np.nonzero(fw > .4)[0]; rr = P[q] - f[0]; X, Y, up = rr @ f[1], (rr @ f[3] - yc) / wn, n[q] @ f[2]; tl = (X - x0) / (x1 - x0); s2 = Y ** 2; e0 = .10 + .20 * s2; dn = np.minimum((1 - np.abs(Y)) * wn, (tl - e0) * (x1 - x0)) * 1000; k = K.smooth(-.25, .25, dn) * (up > .15) * (tl < 1.25); nail[q] = np.maximum(nail[q], k); jn = noise(1.2)[q]
        free[q] = np.maximum(free[q], k * K.smooth(.93, .975, tl + .10 * s2 + .014 * jn)); luna[q] = np.maximum(luna[q], k * K.smooth(.34, .22, tl + .30 * s2) * (.9 if nm[0] in "tim" else .35)); cut[q] = np.maximum(cut[q], np.exp(-(dn / .45) ** 2) * (up > .1) * (tl < .95)); ridge[q] += k * (np.sin(Y * wn * 1000 * 5.2 + 1.5 * np.sin(Y * 9)) * .5 + np.sin(Y * wn * 1000 * 2.3)); H[q] += (.00030 * np.exp(-((dn + .8) / .7) ** 2) - .00016 * np.exp(-(dn / .35) ** 2)) * (up > -.2) * (tl < 1.02)
    # skin-line network: cells about 0.9 mm on the back, ridges (finger prints) are too small to matter
    hi = np.nonzero(hand > .02)[0]; yy, xx = np.nonzero(M); pt = np.c_[xx[hi], yy[hi]].astype("f4"); st = .00105 * mp.px; lo_, hi_ = pt.min(0), pt.max(0); gx, gy = np.meshgrid(np.arange(lo_[0], hi_[0], st), np.arange(lo_[1], hi_[1], st)); sd = np.c_[gx.ravel(), gy.ravel()] + rng.uniform(-.48, .48, (gx.size, 2)) * st; dk, _ = cKDTree(sd).query(pt, k=2, workers=4); net = K.smooth(.30, .02, (dk[:, 1] - dk[:, 0]) / st)
    nt = np.zeros(len(P)); nt[hi] = net; H -= nt * hand * (.4 + .6 * dorsal) * (1 - nail) * (1 - tipm * .5) * 6.5e-5 * (.7 + .9 * od); n1, n2, n3 = noise(1.0, 2), noise(4, 2), noise(16, 2); H += (n1 * 1.0e-5 + n2 * 2.6e-5 * (1 + age)) * (1 - nail * .9)
    H += ridge * 5e-6 * (.4 + 1.2 * od) + nail * 4e-6 * noise(1.5); crk = np.exp(-np.abs(noise(2.2, 2)) * 9) * np.clip(noise(9) - .4, 0, 1) * hand * (1 - nail) * S.get("chapped", .6); H -= crk * .00009
    Hi = G.fill(full(H), M); Hi = Hi
    # colour
    sk = S.get("bodyskin", "middleage_caucasian_male" if S["sex"] == "m" else "middleage_caucasian_female"); import glob; d = K.ROOT + "/Data/Downloads/BlenderUser/extensions/.user/user_default/mpfb/data/skins/"; im = lin(np.array(Image.open([x for x in glob.glob(d + sk + "/*.png") if "NRM" not in x and "SPEC" not in x][0]).convert("RGB")).astype("f4") / 255); muv = np.concatenate([mu[:, [0, 1, 2]], mu[:, [0, 2, 3]]])
    ph = full(G.sample(im, (muv[tid[M]] * B).sum(1))); ph = G.fill(ph, M); r = ph / np.maximum(np.stack([g_(ph[..., i], .010 * mp.px * .5) for i in range(3)], -1), 1e-3); A = lin(np.array(S["tone"], "f4"))[None] * np.exp(np.log(r[M].clip(.55, 1.6)) * .75)
    neck = hd[ix["neck_01"]]; tan3, red3 = SK.weather(P, neck, S); tan3 = tan3 * (hand + fore < .01); red3 = red3 * (hand + fore < .01); nm3 = SK.noise3(P, 5, .03, 3); gr_ = S.get("grime", .35); fk = S.get("freckles", 0)
    tan = S.get("tan", .5); wind = S.get("wind", .6); ex = np.clip(hand * (.50 + .50 * dorsal) + fore * (.55 + .30 * nm3 * .3) * (1 - hand), 0, 1); un = 1 - np.maximum(ex, tan3); mel = -.10 * un + ex * tan * .50 * (1 + .10 * nm3) + tan3 * tan * .46 + .018 * n2
    blood = hand * (.13 + .34 * wind * knuck * dorsal * (1 + .25 * n2) + .20 * tipm * (1 - nail) + .14 * (1 - dorsal) * (1 + .3 * n2) + .04 * nm3) + .30 * wind * red3 + .05 * n3 * (.3 + ex) + .025 * n2 + fold * .16 * hand + crk * .45 + crease * .30 + .10 * fore * (1 + nm3)
    M_ = np.zeros((SZ, SZ), "f4"); M_[M] = np.clip(hand * dorsal * (1 - nail) + .6 * fore * (1 - hand), 0, 1); sp = SK.spots(mp, rng, 1.0 + 6 * fk, (.3, 1.1), M_)[M] * (.12 + .40 * fk) + SK.spots(mp, rng, .55, (.8, 2.8), M_, .5)[M] * .42 * S.get("agespots", 0); mel += sp; M_[M] = hand * dorsal * (1 - nail); vn = SK.veins(mp, rng, M_, .5 * od, (.08, .16), (3, 8))[M]; blood += vn * .3
    # wear: calluses, pitch in the creases, scabs and old cuts of a rope-and-knife trade
    call = np.clip(np.exp(-((crease - 0) / .3) ** 2) * hand * (1 - dorsal) * np.clip(n2 * .5 + nm3 * .5 - .1, 0, 1), 0, 1) * S.get("work", .6); cuts, scab = np.zeros((SZ, SZ), "f4"), np.zeros((SZ, SZ), "f4"); hy, hx = np.nonzero(M_ > .7)
    for i in range(int(3 + 8 * S.get("work", .6)) * 2):
        j_ = rng.integers(len(hy)); an = rng.uniform(0, 3.14); l_ = rng.uniform(.003, .012) * mp.px; tt = np.linspace(-.5, .5, 12); c_ = np.c_[hx[j_] + np.cos(an) * l_ * tt, hy[j_] + np.sin(an) * l_ * tt] + g_(rng.standard_normal(12), 2)[:, None] * l_ * .06; X_.strokes(cuts if i % 4 else scab, c_[None], np.full((1, 12), rng.uniform(.25, .6) / 1000 * mp.px) * np.sin(np.linspace(.3, 2.9, 12)), np.full((1, 12), rng.uniform(.5, 1.)))
    cuts, scab = cuts[M], scab[M]; H += scab * .00012 - cuts * .00006; Hi = G.fill(full(H), M); blood += scab * 1.1 + cuts * .05
    dirt = gr_ * hand * (.95 * fold + .9 * crease + .40 * nt * (.45 + .55 * np.clip(nm3 + .5 * n2, 0, 2)) + .16 * np.clip(n2 + .2, 0, 2) + .75 * cut + .22 * np.clip(nm3 - .2, 0, 1)); A = A * np.exp(-blood[:, None] * np.array([.12, .60, .55]) - mel[:, None] * np.array([.42, .72, 1.02]) - dirt[:, None] * np.array([.80, .92, 1.02]) - (vein * hand * dorsal * (.10 + .10 * od))[:, None] * np.array([.42, .12, .02])); A = A * (1 - .25 * call[:, None]) + .25 * call[:, None] * np.array([.50, .38, .24]); A = A * (1 - .30 * cuts[:, None]) + .30 * cuts[:, None] * np.array([.62, .44, .37])
    tn = lin(np.array(S["tone"], "f4")); bed = tn * np.array([1.0, .82, .84]) * np.exp(-.10 * n2[:, None] * np.array([.2, 1, 1])); bed = bed * (1 - .35 * luna[:, None]) + .35 * luna[:, None] * np.array([.72, .60, .54]); bed = bed * (1 + .018 * ridge[:, None]); fe = np.array([.52, .40, .29]) * (1 - .10 * od); bed = bed * (1 - free[:, None]) + free[:, None] * fe; bk_ = np.exp(-((free - .45) / .28) ** 2) * (free > .02) * (free < .98); dw = np.array([.75, 1.05, 1.45]); bed = bed * (1 - (np.clip(1.0 * gr_, 0, .55) * bk_)[:, None] * np.clip(dw, 0, 1.3)); bed = bed * np.exp(-(gr_ * .35 * np.clip(n2 * .4 + cut, 0, 2))[:, None] * dw);          # dirt under and round the nail is brown, not grey
    A = A * (1 - nail[:, None]) + nail[:, None] * bed; g0 = A @ np.array([.30, .59, .11]); A = np.clip(g0[:, None] + (A - g0[:, None]) * S.get("sat", .86), .012, .8)
    Rg = .475 + .022 * n3 + .06 * nt * hand + .06 * fold + .05 * crk + .06 * od * hand - .06 * hand * (1 - dorsal) + .10 * call - .07 * scab; Rg = Rg * (1 - nail) + nail * (.30 + .08 * od + .02 * n1 + .15 * free); ao = np.clip(1 - .50 * fold - .55 * crease - .22 * nt * hand - .4 * crk - .5 * cut, .2, 1)
    # normal map (LOD0 = base mesh)
    dv = np.zeros((PP.N, 3, 2)); c = np.zeros(PP.N); 
    for i in range(3): np.add.at(dv, t[:, i], e); np.add.at(c, t[:, i], 1)
    De = e[tid[M]]; a11, a22, a12 = (De[..., 0] ** 2).sum(1), (De[..., 1] ** 2).sum(1), (De[..., 0] * De[..., 1]).sum(1); de = a11 * a22 - a12 ** 2; gu = np.zeros((SZ, SZ)); gv = np.zeros((SZ, SZ)); gu[:, 1:-1] = (Hi[:, 2:] - Hi[:, :-2]) * SZ / 2; gv[1:-1] = -(Hi[2:] - Hi[:-2]) * SZ / 2; gu, gv = gu[M], gv[M]
    gd = De[..., 0] * ((a22 * gu - a12 * gv) / de)[:, None] + De[..., 1] * ((a11 * gv - a12 * gu) / de)[:, None]; gl = np.linalg.norm(gd, axis=1); gd *= np.minimum(1, 1.2 / np.maximum(gl, 1e-6))[:, None]; tg = De[..., 0]; tg = tg - (tg * n).sum(1, keepdims=True) * n; tg /= np.linalg.norm(tg, axis=1, keepdims=True); bt = np.cross(n, tg); v = np.stack([-(gd * tg).sum(1), -(gd * bt).sum(1), np.ones(len(gd))], -1); v /= np.linalg.norm(v, axis=1, keepdims=True)
    s8 = lambda x: (np.clip(x, 0, 1) * 255 + rng.random(x.shape[:2] + (1,))).clip(0, 255).astype("u1"); pre = K.TEX + f"/{cid}_skin_body_"; F_ = lambda a: G.fill(full(a.astype("f4")), M)
    Image.fromarray(s8(srgb(F_(A)))).save(pre + "BaseColor.jpg", quality=94, subsampling=0); Image.fromarray(s8(F_(v * .5 + .5))).save(pre + "Normal.png"); Image.fromarray(s8(F_(np.stack([ao, np.clip(Rg, .15, .9), 0 * ao], -1)))).resize((SZ // 2,) * 2, Image.LANCZOS).save(pre + "ORM.jpg", quality=94); th_ = np.clip(1 - .85 * nail - .35 * tipm * hand * (1 - nail) - .5 * cut, .08, 1); Image.fromarray(s8(F_(np.stack([th_, np.clip(.5 - .5 * fold, 0, 1), np.clip(blood, 0, 1)], -1)))).resize((1024, 1024), Image.LANCZOS).save(pre + "Scatter.jpg", quality=92); print("[body]", cid, f"{time.time() - t0:.0f} s", "px/cm hands", round(mp.px / 100), flush=True)


def nailfix(cid):
    """on the finished map: the free edge of the nail is horn-coloured (skin around it takes the red away and grey turned green), the groove round the nail is a soft shade, not a drawn line"""
    from scipy.ndimage import gaussian_filter, binary_dilation, zoom
    p = K.TEX + f"/{cid}_skin_body_"; b = np.asarray(Image.open(p + "BaseColor.jpg")).astype("f4"); th = np.asarray(Image.open(p + "Scatter.jpg").resize((b.shape[1], b.shape[0]), Image.BILINEAR))[..., 0]; nail = th < 70; h = b.copy()
    g = (nail & (b[..., 0] - b[..., 1] < 20))[..., None]; m = gaussian_filter(g[..., 0].astype("f4"), 1.5)[..., None]; h = h * (1 - m) + m * h * np.array([1.075, .965, .90], "f4")
    near = gaussian_filter(binary_dilation(nail, iterations=16).astype("f4"), 4)[..., None]; w = gaussian_filter(near[..., 0], 9)[..., None] + 1e-3; S = np.stack([gaussian_filter(h[..., k] * near[..., 0], 9) for k in range(3)], -1) / w; r = h / np.maximum(S, 1); dk = np.minimum(r, 1) ** .42 / np.minimum(r, 1).clip(.05); h = np.where(near > .01, h * (1 - near) + near * h * dk * np.where(r < 1, np.array([1.02, 1, .97], "f4"), 1), h)
    Image.fromarray(h.clip(0, 255).round().astype("u1")).save(p + "BaseColor.jpg", quality=95, subsampling=0); print("[nails]", cid, round(float(nail.mean() * 100), 2), "%")


def calm(cid, k=.45):
    """evens out the large red patches of the hands on the finished map by the share k; skin lines, pores and spots keep their contrast"""
    from scipy.ndimage import gaussian_filter
    from PIL import ImageDraw
    p = K.TEX + f"/{cid}_skin_body_BaseColor.jpg"; im = Image.open(p); Z = im.width; D = np.load(K.CACHE + f"/out/{cid}.npz"); bn = [str(b) for b in D["bones"]]; hb = [i for i, b in enumerate(bn) if any(q in b for q in ("hand_", "thumb_", "index_", "middle_", "ring_", "pinky_"))]; w = D["W"][:, hb].sum(1); m = (D["mat"] == 1) & (w[D["T"]].min(1) > .6); mk = Image.new("L", (Z, Z)); dr = ImageDraw.Draw(mk); uv = D["uv"][m] * Z; uv[..., 1] = Z - uv[..., 1]
    for t in uv: dr.polygon([tuple(q) for q in t], fill=255)
    M = np.asarray(mk) > 0; h = np.asarray(im).astype("f4"); nail = np.asarray(Image.open(p.replace("BaseColor", "Scatter")).resize((Z, Z), Image.BILINEAR))[..., 0] < 70; M &= ~nail; Mf = M.astype("f4"); q = Z // 8; dn = lambda a: np.asarray(Image.fromarray(a).resize((q, q), Image.BOX)); up = lambda a: np.asarray(Image.fromarray(a.astype("f4")).resize((Z, Z), Image.BILINEAR)); e = np.clip(gaussian_filter(Mf, 8) * 2 - 1, 0, 1); L = np.log(h + 4); m8 = dn(Mf)
    for c in range(3): l8 = dn(L[..., c] * Mf); L[..., c] -= k * e * M * up(gaussian_filter(l8, 2.75) / (gaussian_filter(m8, 2.75) + 1e-3) - gaussian_filter(l8, 17.5) / (gaussian_filter(m8, 17.5) + 1e-3))
    Image.fromarray(np.where(M[..., None], np.exp(L) - 4, h).clip(0, 255).round().astype("u1")).save(p, quality=95, subsampling=0); print("[calm]", cid, round(float(M.mean() * 100), 1), "%")


if __name__ == "__main__":
    for c in sys.argv[1].split(","): body(c, int(sys.argv[2]) if len(sys.argv) > 2 else 4096); nailfix(c); calm(c)

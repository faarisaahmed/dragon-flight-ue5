"""Step 5: one person's head mesh + skin maps.  venv python build.py <id> [size=4096]   (through bl.py --cmd)
Writes _cache/heads/out/<id>.npz (LOD0 triangles, uv, weights, eyes) and textures <id>_skin_head_*.{jpg,png}."""
import json, os, sys, time, zlib
import numpy as np, common as K, geo as G, person as PP
from PIL import Image
from scipy.ndimage import gaussian_filter, distance_transform_edt, grey_closing, minimum_filter, maximum_filter, map_coordinates
from scipy.spatial import cKDTree
g_ = lambda a, s: gaussian_filter(a, s, mode="nearest", truncate=3)
lin = lambda x: np.where(x <= .04045, x / 12.92, ((np.maximum(x, 0) + .055) / 1.055) ** 2.4)
srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
OUT = K.CACHE + "/out"; os.makedirs(OUT, exist_ok=True); os.makedirs(K.TEX, exist_ok=True); CN = K.CACHE + "/canon/"


class Maps:
    """Canonical arrays at the working size."""
    def __init__(s, SZ):
        s.SZ, s.px = SZ, 8000 * SZ / 4096; M = np.load(CN + "mask.npy"); k = M.shape[0] // SZ; s.k = k
        pn = np.load(CN + "canon_pn.npz"); P = np.zeros(M.shape + (3,), "f4"); P[M] = pn["P"]; s.P = P[::k, ::k].copy(); P[M] = pn["N"]; s.N = P[::k, ::k].copy(); s.M = M[::k, ::k]; s.Pf = G.fill(s.P, s.M)
    def pool(s, a):
        k = s.k; a = a.astype("f4"); return a if k == 1 else a.reshape(s.SZ, k, s.SZ, k, *a.shape[2:]).mean((1, 3))
    def load(s, n): return s.pool(np.load(CN + n + ".npy", mmap_mode="r"))
    def blob(s, c, r, p=1.0): return np.exp(-(((s.Pf - np.array(c, "f4")) / np.array(r, "f4")) ** 2).sum(-1) ** p)
    def noise(s, rng, mm, oct=1):
        """band-limited noise, features of about mm millimetres, unit variance"""
        o = np.zeros((s.SZ, s.SZ), "f4")
        for i in range(oct):
            sg = mm / 1000 * s.px / 2.6 / 2 ** i; f = max(1, int(sg / 3)); n = s.SZ // f + 2 if f > 1 else s.SZ; a = g_(rng.standard_normal((n, n)).astype("f4"), sg / f); a /= a.std()
            if f > 1: yy, xx = np.mgrid[0:s.SZ, 0:s.SZ].astype("f4") / f; a = map_coordinates(a, [yy, xx], order=1)
            o += a * .6 ** i
        return o / o.std()


def strokes(mp, S, rng):
    """Procedural wrinkle lines given in the canonical face frame. Returns a height map in metres."""
    H = np.zeros((mp.SZ, mp.SZ), "f4"); a = S.get("age", .3); front = mp.M & (mp.P[..., 1] < -.075); yy, xx = np.nonzero(front[::4, ::4]); yy, xx = yy * 4, xx * 4
    tr = cKDTree(mp.P[yy, xx][:, [0, 2]]); L = []; r = rng.uniform; EY = 1.6625
    def add(pts, dep, wid):
        pts = np.array(pts); t = np.linspace(0, 1, 60); q = np.stack([np.interp(t, np.linspace(0, 1, len(pts)), pts[:, i]) for i in (0, 1)], 1)
        for i in (0, 1): q[:, i] = gaussian_filter(q[:, i], 60 / len(pts) * .55, mode="nearest")
        j = gaussian_filter(rng.standard_normal((60, 2)), (5, 0)) * .0011; q += j; _, k = tr.query(q); L.append((np.c_[xx[k], yy[k]].astype("f4"), dep * np.sin(np.pi * np.clip(t * .94 + .03, 0, 1)) ** .7 * (1 + .45 * np.interp(t, np.linspace(0, 1, 9), rng.standard_normal(9))).clip(.15), wid))
    cf, fh, gl, ue, lp, nk = (S.get("lines", {}).get(k, a) for k in ("crow", "forehead", "glabella", "undereye", "lip", "neck"))
    for sd in (-1, 1):
        for ang in np.linspace(38, -48, 7):
            if r() < .15: continue
            ang = np.radians(ang + r(-6, 6)); l = r(.012, .030) * (.6 + .6 * cf); s0 = np.array([sd * (.0475 + r(0, .003)), EY + np.sin(ang) * .006 - .001]); d = np.array([sd * np.cos(ang), np.sin(ang)]); b = np.array([-d[1], d[0]]) * r(-.18, .18) * l
            add([s0, s0 + d * l * .5 + b, s0 + d * l], r(.00016, .00036) * cf, r(.0006, .0011))
        for q in range(3):
            R = .0165 + .0042 * q + r(-.001, .001); th = np.radians(np.linspace(200 if sd < 0 else 215, 325 if sd < 0 else 340, 7)); add(np.c_[sd * .0325 + R * 1.12 * np.cos(th), EY + .003 + R * .82 * np.sin(th)], r(.00012, .00028) * ue, r(.0007, .0012))
        x0 = sd * r(.006, .0095); add([[x0, 1.672], [x0 * .9, 1.683], [x0 * 1.15, 1.695]], r(.0003, .0006) * gl, r(.0009, .0015))
        for q in range(4): x0 = sd * r(.004, .022); add([[x0, 1.6045 + r(0, .002)], [x0 * 1.03, 1.611 + r(0, .003)]], r(.0001, .00022) * lp, r(.0005, .0009))
        add([[sd * .031, 1.598], [sd * .0335, 1.588], [sd * .032, 1.577]], r(.0002, .0004) * max(a - .25, 0), .0013)
    for i, z in enumerate(np.linspace(1.692, 1.727, 5)):
        z += r(-.002, .002); w = r(.032, .050); x0 = r(-.008, .008); br = r(-.7, .7) * w; seg = [(-w, br), (br + r(.001, .006), w)] if r() < .55 else [(-w, w)]
        for a0, a1 in seg: xs = np.linspace(a0, a1, 7) + x0; add(np.c_[xs, z + .0035 * np.cos(xs / .024 + r(-.6, .6)) + .3 * r(-.004, .004)], r(.00025, .00055) * fh, r(.0010, .0017))
    for z in (1.497, 1.519): xs = np.linspace(-.045, .045, 7); add(np.c_[xs, z + 6 * xs ** 2 + r(-.002, .002)], r(.0003, .0006) * nk, r(.0011, .0018))
    for q, dep, w in L:
        if dep.max() < 2e-5: continue
        w *= mp.px; m = int(w * 6 + 4); lo = np.maximum(q.min(0).astype(int) - m, 0); hi = np.minimum(q.max(0).astype(int) + m, mp.SZ - 1); n = max(2, int(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())) * 2; tt = np.linspace(0, 1, n); u = np.linspace(0, 1, len(q))
        qq = np.stack([np.interp(tt, u, q[:, 0]), np.interp(tt, u, q[:, 1])], 1); dd = np.interp(tt, u, dep)
        if (hi - lo).max() > mp.SZ * .5: continue
        Y, X = np.mgrid[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]; d, k = cKDTree(qq).query(np.c_[X.ravel(), Y.ravel()], distance_upper_bound=m); ok = np.isfinite(d); v = np.zeros(X.size, "f4"); s = d[ok] / w
        v[ok] = dd[k[ok]] * (-np.exp(-(s * 1.25) ** 2) + .33 * np.exp(-((s - 1.75) / .85) ** 2)); H[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1] += v.reshape(X.shape)
    return H


def spots(mp, rng, dens, size, mask, irr=.35):
    """Irregular flat spots: dens per cm2 (scaled by mask), radius range in mm. Returns coverage 0..1."""
    A = mp.M & (mask > .02); ys, xs = np.nonzero(A[::2, ::2]); w = mask[ys * 2, xs * 2]; n = rng.poisson(w.sum() * 4 / (mp.px / 100) ** 2 * dens); o = np.zeros((mp.SZ, mp.SZ), "f4")
    if n == 0: return o
    j = rng.choice(len(ys), n, p=w / w.sum()); r = np.exp(rng.normal(np.log(np.sqrt(size[0] * size[1])), np.log(size[1] / size[0]) / 3.2, n)) / 1000 * mp.px
    for y, x, q, s in zip(ys[j] * 2, xs[j] * 2, r, rng.uniform(.35, 1, n)):
        m = int(q * 2.4 + 3); y0, y1, x0, x1 = max(y - m, 0), min(y + m, mp.SZ - 1), max(x - m, 0), min(x + m, mp.SZ - 1); Y, X = np.mgrid[y0:y1, x0:x1].astype("f4"); th = np.arctan2(Y - y, X - x); e = rng.uniform(.7, 1.35); ph = rng.uniform(0, 6.3, 3)
        d = np.hypot((X - x) * e, (Y - y) / e) / (q * (1 + irr * (.5 * np.sin(2 * th + ph[0]) + .35 * np.sin(3 * th + ph[1]) + .3 * np.sin(5 * th + ph[2])))); o[y0:y1, x0:x1] = np.maximum(o[y0:y1, x0:x1], s * K.smooth(1.7, .15, d) ** 1.3)
    return o


def head(cid, SZ):
    t0 = time.time(); S = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))[cid]; rng = np.random.default_rng(zlib.crc32(cid.encode())); a = S.get("age", .3); mp = Maps(SZ); P, eyes, D = PP.shape(cid, S); F, isl = PP.F, PP.ISL
    fem = S["sex"] == "f"; flip = S.get("flip", False); fl = (lambda im: im[:, ::-1]) if flip else (lambda im: im)
    # ---------------- region masks (canonical frame: MakeHuman reference head)
    B = mp.blob; X = mp.Pf[..., 0]; Yc = mp.Pf[..., 1]; Z = mp.Pf[..., 2]; sx = np.abs(X); EY = 1.6625
    eyeR = np.sqrt(((sx - .0325) / .0165) ** 2 + ((Z - EY) / .0095) ** 2) + np.where(Yc > -.10, 9, 0); lid = K.smooth(1.55, .95, eyeR); lidrim = K.smooth(.98, .80, eyeR)
    lips = lipmask(mp); nose = np.clip(B((0, -.168, 1.623), (.017, .022, .013)) + B((0, -.160, 1.64), (.009, .02, .02)) * .6, 0, 1); alar = sum(B((s * .0155, -.150, 1.618), (.007, .012, .008)) for s in (1, -1))
    cheek = np.clip(sum(B((s * .047, -.125, 1.632), (.020, .034, .020)) for s in (1, -1)), 0, 1); ear = K.smooth(.070, .078, sx) * K.smooth(1.60, 1.612, Z) * K.smooth(1.71, 1.70, Z) * K.smooth(-.066, -.058, Yc) * K.smooth(.012, .002, Yc)
    fore = B((0, -.13, 1.712), (.055, .05, .022)); beard = beardmask(mp); bd = Z - browline(sx); brow = K.smooth(.0115, .0075, bd) * K.smooth(-.0088, -.0062, bd) * K.smooth(.002, .006, sx) * K.smooth(.066, .060, sx) * (Yc < -.07)
    front = K.smooth(-.03, -.075, Yc) * K.smooth(1.545, 1.57, Z); under = K.smooth(1.556, 1.535, Z + .25 * (Yc + .10)); collar = K.smooth(1.500, 1.478, Z - .30 * np.clip(Yc + .03, 0, 1)); scalp = np.clip(K.smooth(1.735, 1.75, Z + .35 * np.minimum(Yc + .07, .15) * -1) + K.smooth(-.045, -.025, Yc) * (1 - ear) * K.smooth(1.60, 1.63, Z), 0, 1)
    # ---------------- height (metres)
    lh = fl(mp.load("lps_h")); fine = lh - g_(lh, .0011 * mp.px); mid = lh - fine; keepm = 1 - np.clip(lid * .85 + brow + ear * .5 + (scalp > .5) * .3 + collar, 0, 1)
    H = fine * (S.get("pores", 1.) * (1 + .5 * nose + .3 * cheek)) * (1 - .7 * collar) * (1 - .6 * lid) * (1 - .72 * beard * (1 - min(1, S.get("stubble", 0) * 1.6))) + mid * .55 * keepm
    for k, w in S.get("wrinkles", {}).items():
        m = mp.load(k.lstrip("-") + "_h"); m = m[:, ::-1] if k[0] == "-" else m; m = m if k.lstrip("-") == "mills" else m * K.smooth(1.737, 1.722, Z) * K.smooth(.062, .050, sx + .6 * np.clip(Z - 1.69, 0, 1)); H += np.clip(m, -.0011, .0011) * w * (1 - lid) * (1 - brow * .7) * (1 - ear) * (1 - collar) * (1 - .75 * lips)
    st = strokes(mp, S, rng) * (1 - lidrim); H += st
    n1, n2, n3, n4 = mp.noise(rng, 1.1, 2), mp.noise(rng, 3.2, 2), mp.noise(rng, 14, 2), mp.noise(rng, 6.5, 2)
    H += n1 * 9e-6 + n2 * 2.2e-5 * (1 + a)                                                        # skin is never smooth between the pores
    if a > .5:                                                                                   # crazed old skin: criss-cross of fine lines
        c1 = np.abs(aniso(mp, rng, .9, 5, 35)); c2 = np.abs(aniso(mp, rng, .9, 5, -40)); H -= (np.exp(-c1 * 6) + np.exp(-c2 * 6)) * 4.5e-5 * (a - .4) * 1.6 * (cheek + .5 * front + .7 * under) * (1 - lips)
    crk = np.exp(-np.abs(aniso(mp, rng, .75, 7, 90)) * 5); H -= crk * lips * 7e-5 * S.get("chapped", .6); lipn = np.abs(aniso(mp, rng, 1.4, 9, 90)); H -= np.exp(-lipn * 3) * lips * 8e-5
    scar = np.zeros_like(H)
    for x0, z0, x1, z1, w in S.get("scars", []):
        d, t = seg(mp, x0, z0, x1, z1); m = np.exp(-(d / w) ** 2) * K.smooth(-.03, .06, t) * K.smooth(1.03, .94, t) * (Yc < -.07); scar = np.maximum(scar, m); H += -m * .00028 + np.exp(-((d - 1.5 * w) / w) ** 2) * m * .0001
    H[~mp.M] = 0; H = G.fill(H, mp.M)
    # ---------------- colour: photographed skin, then blood and melanin as absorption
    al = np.maximum(fl(mp.load("lps_albedo")), .004); lum = al @ np.array([.3, .5, .2], "f4"); q = max(3, int(.0010 * mp.px) | 1)
    # clean skin under the stubble and brows of the photograph: closing removes thin dark hairs, then the blue shade is lifted
    cl = np.stack([g_(grey_closing(al[..., i], (q, q)), .0002 * mp.px) for i in range(3)], -1); cl = cl * (al / np.maximum(np.stack([g_(al[..., i], .0010 * mp.px) for i in range(3)], -1), 1e-3)).clip(.93, 1.05)
    bm = np.clip(beard + brow, 0, 1); hole = np.clip(bm * 1.4, 0, 1); lowall = G.blur(cl, .006 * mp.px, (1 - np.clip(hole + lips + lid, 0, 1)) * mp.M + 1e-3)
    cll = np.stack([g_(cl[..., i], .006 * mp.px) for i in range(3)], -1); fixd = cl * (lowall / np.maximum(cll, 1e-3)) ** .92; clean = cl * (1 - hole[..., None]) + fixd * hole[..., None]
    nb = (beard * (1 - min(1, S.get("stubble", 0) * 1.6)) * .78)[..., None]; clean = clean * (1 - nb) + lowall * np.exp(.035 * n2 + .03 * n1)[..., None] * nb                # beardless people lose the photographed man's shaved shadow entirely
    stub = S.get("stubble", 0.) * (1 - brow); A = np.exp(np.log(clean) * (1 - (bm * stub)[..., None]) + np.log(al) * (bm * stub)[..., None])
    A = np.where((brow > 0)[..., None], np.exp(np.log(clean) * brow[..., None] * 1. + np.log(A) * (1 - brow[..., None])), A)
    # even out the redness of the one photographed man, keep a part of it
    lo = np.stack([g_(A[..., i], .010 * mp.px) for i in range(3)], -1); md = np.median(lo[mp.M & (front > .8) & (lips < .1)], 0); ev = S.get("even", .55) * (1 - lips * .6); ev = ev + (1 - ev) * collar; A = A * (md / lo) ** ev[..., None]; A = A / md
    if "photo" in S:                                                                             # CC0 MakeHuman skin: real age marks at the few-millimetre scale
        ph = mhskin(mp, S["photo"][0]); ph = ph[:, ::-1] if len(S["photo"]) > 2 else ph; r = ph / np.maximum(np.stack([g_(ph[..., i], .008 * mp.px) for i in range(3)], -1), 1e-3); w = S["photo"][1] * (1 - np.clip(lid * .6 + brow + lips + scalp + beard * S.get("photo_beard", .8), 0, 1)); A = A * np.exp(np.log(r.clip(.5, 1.5)) * w[..., None])
    A = A * lin(np.array(S["tone"], "f4"))
    blood, mel = np.zeros_like(H), np.zeros_like(H); w = S.get("wind", .6)
    blood += w * (.36 * cheek * np.clip(.42 + .30 * n3 + .22 * n4 + .16 * n2, 0, 1.4) + .46 * nose + .42 * alar + .40 * ear + .15 * fore + .10 * front + .22 * B((0, -.16, 1.566), (.016, .02, .012))) + .10 * n3 * front + .05 * n2 + .08 * lid
    cap = capillaries(mp, rng); blood += cap * S.get("capillaries", .5) * np.clip(cheek * 1.1 + alar * 1.3 + nose * .8, 0, 1.2); blood += scar * .5 + S.get("redrim", .5) * lidrim * 1.0
    tan = S.get("tan", .5); mel += tan * (.34 * fore + .34 * cheek + .30 * nose + .36 * front + .10 * ear) * (1 + .15 * n3) - .22 * under - .26 * collar * (.4 + tan) - .02 * lid
    mel += S.get("freckles", 0) * (spots(mp, rng, 11, (.35, 1.15), np.clip(cheek + nose + .55 * fore + .25 * front * (1 - beard), 0, 1) * (1 - lips)) * .62 + spots(mp, rng, 16, (.2, .55), np.clip(front + .3 * under, 0, 1) * (1 - lips)) * .38)
    mel += S.get("agespots", 0) * (spots(mp, rng, .22, (1.8, 5.5), np.clip(fore + cheek * .8 + scalp * .5, 0, 1)) * .55 + spots(mp, rng, 1.0, (.7, 1.8), np.clip(front, 0, 1) * (1 - lips)) * .4)
    mel += spots(mp, rng, .035, (.6, 1.6), np.clip(front + under, 0, 1) * (1 - lips) * (1 - lid)) * 1.6                                                   # a few moles
    cavs = np.clip((g_(H, .00035 * mp.px) - g_(H, .0022 * mp.px)) / 1.6e-4, -1.5, 1.5); crease = np.clip(-cavs, 0, 1.5)
    fo = S.get("follicles", 0) * spots(mp, rng, 30, (.09, .15), beard * (.75 + .25 * np.clip(n3, -1, 1)), .15) if S.get("follicles", 0) else np.zeros_like(H)
    grime = S.get("grime", .35) * (crease * .30 * (1 - lips) + .07 * np.clip(n3 + .5 * n2, 0, 3) * (front + under * .8)) ; blood += crease * .10
    A *= np.exp(-blood[..., None] * np.array([.12, .62, .52], "f4") - mel[..., None] * np.array([.42, .72, 1.05], "f4") - grime[..., None] * np.array([.75, .85, .95], "f4") - (.16 * beard * S.get("follicles", 0))[..., None] * np.array([1.0, .92, .80], "f4")); fc = lin(np.array(S.get("groom", {}).get("beard", {}).get("color", S["hair"]), "f4")) * .45; fk = np.clip(fo, 0, .85)[..., None]; A = A * (1 - fk) + fc * fk
    pale = S.get("chapped", .6) * crk * lips; lc = lin(np.array(S.get("lipcolor", [.64, .40, .36]), "f4")); lm = np.stack([g_(A[..., i], .004 * mp.px) for i in range(3)], -1); A = A * (1 - .75 * lips[..., None]) + A / np.maximum(lm, 1e-3) * lc * .75 * lips[..., None]; A = A * (1 - .20 * pale[..., None]) + .20 * pale[..., None] * np.array([.62, .50, .43])
    # wet pink lid margins and corners, darker lash line and nostrils
    A = A * (1 - .55 * lidrim[..., None]) + .55 * lidrim[..., None] * np.array([.50, .20, .16]) * (.9 + .1 * n2[..., None]); nostril = sum(B((s * .0085, -.150, 1.6125), (.0052, .008, .0045), 2) for s in (1, -1)) * (mp.N[..., 2] < .2); A *= (1 - .6 * nostril)[..., None]
    if S.get("scalphair", 0) > 0:                                                                # short hair roots drawn into the scalp, so that cards never show bald skin
        hc = lin(np.array(S["hair"], "f4")); hm = scalphair(mp, S, scalp) ; rt = np.clip(np.abs(aniso(mp, rng, .42, 4, 90)) - .55, 0, 1) * 1.6; k = np.clip(hm * (.72 + .5 * rt), 0, .95) * S["scalphair"]; A = A * (1 - k[..., None]) + hc * .8 * k[..., None]
    A = np.clip(A, .012, .80); A = G.fill(A, mp.M)
    # ---------------- roughness: oily T-zone, wind-dry cheeks, wet lid rim; pores and creases are matt
    Rg = .47 - .09 * nose - .05 * fore + .05 * cheek * w - .06 * alar + .06 * under + .06 * scalp + .035 * n3 + .025 * n2 + .05 * crease - .03 * np.clip(cavs, 0, 1) + S.get("chapped", .6) * .10 * lips * crk - .06 * lips - .30 * lidrim + S.get("dry", 0) * .06; Rg = np.clip(G.fill(Rg, mp.M), .14, .85)
    ao = np.clip(1 - .55 * crease - .5 * nostril, .2, 1); ao = G.fill(ao, mp.M); thick = np.clip(1 - .75 * ear - .55 * alar - .35 * lips - .3 * lid - .2 * nose, .1, 1); thick = G.fill(thick, mp.M)
    # ---------------- mesh
    hf = isl == 1; Sm, F2, E, inv = G.catmull(F, PP.N); V2 = Sm @ P; r0 = np.load(K.CACHE + "/reg/lps.npz"); low = np.ones(PP.N); low[r0["hv"]] = r0["low"]; low2 = np.asarray(Sm @ low); V2[:PP.N] += (P - V2[:PP.N]) * low[:, None]
    nE = len(E); eo = V2[PP.N:PP.N + nE]; eo += (P[E].mean(1) - eo) * low2[PP.N:PP.N + nE, None]
    cen = PP.VM[:PP.N][F].mean(1); ln = np.linalg.norm(PP.VM[:PP.N][F] - np.roll(PP.VM[:PP.N][F], 1, 1), axis=2).mean(1); ref = hf & (ln > .0021) & (cen[:, 1] < -.035) & (cen[:, 2] > 1.515) & (cen[:, 2] < 1.752) & (low[F].max(1) < .6)
    er = np.zeros(nE, bool); er[inv[ref].ravel()] = True; keep = ~((isl == 3) | (isl == 4)); sk = np.zeros(PP.N, bool)
    for e in eyes: sk[e["sock"]] = np.linalg.norm(P[e["sock"]] - e["c"], axis=1) < 99; pass
    rimv = np.zeros(PP.N, bool); rimv[np.concatenate([e["rim"] for e in eyes])] = True; keep |= ((isl == 3) | (isl == 4)) & rimv[F].any(1)
    tris, tuv, tm, src = [], [], [], []; UV = PP.UV.copy(); MAT = PP.MAT.copy(); hc_ = PP.VM[:PP.N][F].mean(1)
    chin = np.nonzero((isl == 0) & (np.abs(hc_[:, 0]) < .02) & (hc_[:, 1] < -.06) & (hc_[:, 2] > 1.52))[0]; huv = np.full((PP.N, 2), np.nan); huv[F[hf].ravel()] = UV[hf].reshape(-1, 2)      # MakeHuman keeps four faces under the chin in the body's island
    for f in chin:
        if np.isfinite(huv[F[f]]).all(): UV[f] = huv[F[f]]; MAT[f] = 0
    print("chin faces moved to the head map", int((MAT != PP.MAT).sum())); mu = (UV + np.roll(UV, -1, 1)) / 2; cu = UV.mean(1); hu = PP.MHUV
    for f in np.nonzero(keep)[0]:
        if ref[f]:
            for i in range(4): q4 = F2[f * 4 + i]; u4 = [UV[f, i], mu[f, i], cu[f], mu[f, i - 1]]; tris += [[q4[0], q4[1], q4[2]], [q4[0], q4[2], q4[3]]]; tuv += [[u4[0], u4[1], u4[2]], [u4[0], u4[2], u4[3]]]; tm += [MAT[f]] * 2; src += [f] * 2
        else:
            v, u = [], []
            for i in range(4):
                v.append(F[f, i]); u.append(UV[f, i])
                if er[inv[f, i]]: v.append(PP.N + inv[f, i]); u.append(mu[f, i])
            s0 = 1 if len(v) > 4 and v[1] >= PP.N else 0; v = v[s0:] + v[:s0]; u = u[s0:] + u[:s0]
            for i in range(1, len(v) - 1): tris.append([v[0], v[i], v[i + 1]]); tuv.append([u[0], u[i], u[i + 1]]); tm.append(MAT[f]); src.append(f)
    tris, tuv, tm, src = np.array(tris), np.array(tuv), np.array(tm), np.array(src)
    # the coarse half of the height moves real vertices
    hl = g_(H, .0009 * mp.px); Hf = H - hl; N2 = G.vnormals(V2, tris); hd = tris[tm == 0]; hu_ = tuv[tm == 0]; dv = np.zeros(len(V2)); cn = np.zeros(len(V2)); val = G.sample(hl, hu_.reshape(-1, 2))[:, 0]; np.add.at(dv, hd.ravel(), val); np.add.at(cn, hd.ravel(), 1); dv = dv / np.maximum(cn, 1); fade = np.r_[1 - low, np.zeros(len(V2) - PP.N)]; fade[PP.N:] = 1 - low2[PP.N:]
    used = np.unique(tris); V3 = V2 + N2 * (dv * np.clip(fade, 0, 1))[:, None]
    ht = tris[(tm == 0)]; rimset = np.concatenate([e["rim"] for e in eyes]); hv_ = np.setdiff1d(np.unique(ht), np.concatenate([rimset] + [e["sock"] for e in eyes])); ht = ht[~np.isin(ht, np.concatenate([np.setdiff1d(e["sock"], rimset) for e in eyes])).any(1)]
    for e in eyes:                                                                               # lids lie on the ball: margins exact, the skin above them clears it (triangle middles too)
        V3[e["rim"]] = P[e["rim"]]; ring = np.setdiff1d(np.intersect1d(e["sock"], used), rimset); q = V3[ring] - e["c"]; V3[ring] = e["c"] + q / np.linalg.norm(q, axis=1)[:, None] * (e["r"] + .0003)      # inner lid, hidden between ball and skin
        for _ in range(6):
            q = V3[hv_] - e["c"]; l = np.linalg.norm(q, axis=1); k = l < e["r"] + .0008; V3[hv_[k]] = e["c"] + q[k] / l[k][:, None] * (e["r"] + .0008)
            m = V3[ht].mean(1) - e["c"]; l = np.linalg.norm(m, axis=1); k = l < e["r"] + .00045
            if not k.any(): break
            i = np.setdiff1d(np.unique(ht[k]), rimset); q = V3[i] - e["c"]; V3[i] += q / np.linalg.norm(q, axis=1)[:, None] * .0003
    # ---------------- normal map: true displaced surface seen from the LOD0 mesh
    fh = F[hf]; lut = np.full(PP.N, -1); hv = PP.HV; lut[hv] = np.arange(len(hv)); f0 = lut[fh]; S1, f1, _, _ = G.catmull(f0, len(hv)); S2_, f2, _, _ = G.catmull(f1, S1.shape[0]); uv2 = G.cc_uv(G.cc_uv(UV[hf])); Pd = S2_ @ (S1 @ P[hv])
    t, ut, tid, bw = G.uv_raster(f2, uv2, SZ); M = tid >= 0; T = t[tid[M]]; Bw = bw[M][..., None]; Nd = G.vnormals(Pd, t); n0 = (Nd[T] * Bw).sum(1); n0 /= np.linalg.norm(n0, axis=1, keepdims=True)
    J = np.stack([ut[:, 1] - ut[:, 0], ut[:, 2] - ut[:, 0]], -1); e = np.stack([Pd[t[:, 1]] - Pd[t[:, 0]], Pd[t[:, 2]] - Pd[t[:, 0]]], -1) @ np.linalg.inv(J); dvv = np.zeros((len(Pd), 3, 2)); c = np.zeros(len(Pd))
    for i in range(3): np.add.at(dvv, t[:, i], e); np.add.at(c, t[:, i], 1)
    De = ((dvv / c[:, None, None])[T] * Bw[..., None]).sum(1); a11, a22, a12 = (De[..., 0] ** 2).sum(1), (De[..., 1] ** 2).sum(1), (De[..., 0] * De[..., 1]).sum(1); de = a11 * a22 - a12 ** 2
    gu = np.zeros_like(H); gv = np.zeros_like(H); gu[:, 1:-1] = (H[:, 2:] - H[:, :-2]) * SZ / 2; gv[1:-1] = -(H[2:] - H[:-2]) * SZ / 2; gu, gv = gu[M], gv[M]
    grad = De[..., 0] * ((a22 * gu - a12 * gv) / de)[:, None] + De[..., 1] * ((a11 * gv - a12 * gu) / de)[:, None]; gl = np.linalg.norm(grad, axis=1); grad *= np.minimum(1, 1.3 / np.maximum(gl, 1e-6))[:, None]; nh = n0 - grad; nh /= np.linalg.norm(nh, axis=1, keepdims=True)
    N3 = vn_angle(V3, tris); ui, tv = np.unique(np.c_[tris[tm == 0].reshape(-1), np.round(tuv[tm == 0].reshape(-1, 2) * 1e6).astype("i8")], axis=0, return_inverse=True); tv = tv.reshape(-1, 3); p3 = V3[ui[:, 0]]; u3 = ui[:, 1:] / 1e6; n3v = N3[ui[:, 0]]
    J = np.stack([u3[tv[:, 1]] - u3[tv[:, 0]], u3[tv[:, 2]] - u3[tv[:, 0]]], -1); jd = np.linalg.det(J); J[np.abs(jd) < 1e-14] = np.eye(2); e = (np.stack([p3[tv[:, 1]] - p3[tv[:, 0]], p3[tv[:, 2]] - p3[tv[:, 0]]], -1) @ np.linalg.inv(J))[..., 0]; tg = np.zeros_like(p3)
    for i in range(3): np.add.at(tg, tv[:, i], e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-9))
    tg -= (tg * n3v).sum(1, keepdims=True) * n3v; tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
    Pp = np.stack([u3[tv][..., 0] * SZ - .5, (1 - u3[tv][..., 1]) * SZ - .5], -1); ti, bb, _ = G.rasterise(Pp, np.zeros(Pp.shape[:2]), SZ, SZ); Mb = M & (ti >= 0); sel = Mb[M]; T3 = tv[ti[Mb]]; b3 = bb[Mb][..., None]; nn = (n3v[T3] * b3).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True); tt = (tg[T3] * b3).sum(1); bt = np.cross(nn, tt)
    nh = nh[sel]; nm = np.zeros((SZ, SZ, 3), "f4"); v = np.stack([(nh * tt).sum(1), (nh * bt).sum(1), np.maximum((nh * nn).sum(1), .08)], -1); nm[Mb] = v / np.linalg.norm(v, axis=1, keepdims=True); nm = G.fill(nm, Mb)
    gx, gy = np.meshgrid((np.arange(SZ) + .5) / SZ, (np.arange(SZ) + .5) / SZ); fw = (K.smooth(.120, .098, np.abs(gx - .5)) * K.smooth(.7600, .7650, gy) * K.smooth(.7950, .7900, gy))[..., None].astype("f4"); nm = nm * (1 - fw) + np.array([0, 0, 1], "f4") * fw; nm /= np.linalg.norm(nm, axis=2, keepdims=True)      # folded strip of the unwrap under the chin
    # ---------------- save
    s8 = lambda x: (np.clip(x, 0, 1) * 255 + rng.random(x.shape[:2] + ((1,) if x.ndim == 3 else ()))).clip(0, 255).astype("u1"); pre = K.TEX + f"/{cid}_skin_head_"; GEO = bool(os.environ.get("GEO_ONLY"))       # GEO_ONLY: new lids or shape, maps stay
    if not GEO: Image.fromarray(s8(srgb(A))).save(pre + "BaseColor.jpg", quality=95, subsampling=0)
    if not GEO: Image.fromarray(s8(nm * .5 + .5)).save(pre + "Normal.png", compress_level=6)
    orm = np.stack([ao, Rg, np.zeros_like(ao)], -1); h2 = SZ // 2
    if not GEO: Image.fromarray(s8(orm)).resize((h2, h2), Image.LANCZOS).save(pre + "ORM.jpg", quality=95, subsampling=0)
    if not GEO: Image.fromarray(s8(np.stack([thick, np.clip(.5 + cavs * .33, 0, 1), np.clip(blood, 0, 1)], -1))).resize((SZ // 4, SZ // 4), Image.LANCZOS).save(pre + "Scatter.jpg", quality=92)
    # weights and vertex data for Blender; drop unused vertices
    W = np.asarray(Sm @ D["W"][:PP.N]); lut = np.full(len(V3), -1); lut[used] = np.arange(len(used)); base = np.concatenate([np.arange(PP.N), np.full(len(V3) - PP.N, -1)])[used]
    np.savez_compressed(OUT + f"/{cid}.npz", V=V3[used], T=lut[tris], uv=tuv, mat=tm, W=W[used].astype("f4"), base=base, bones=D["bones"], heads=D["heads"], P=P, eyec=np.array([e["c"] for e in eyes]), eyer=np.array([e["r"] for e in eyes]), rim0=eyes[0]["rim"], rim1=eyes[1]["rim"], up0=eyes[0]["up"], up1=eyes[1]["up"], island=isl[src], used=used)
    print("[build]", cid, SZ, "tris", {int(k): int((tm == k).sum()) for k in np.unique(tm)}, "refined", int(ref.sum()), "albedo mean", A[mp.M & (front > .8)].mean(0).round(3), f"{time.time() - t0:.0f} s", flush=True)


def vn_angle(V, t):
    N = np.zeros_like(V); f = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]); f /= np.linalg.norm(f, axis=1, keepdims=True) + 1e-20
    for i in range(3):
        a, b = V[t[:, (i + 1) % 3]] - V[t[:, i]], V[t[:, (i + 2) % 3]] - V[t[:, i]]; an = np.arccos(np.clip((a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) + 1e-20), -1, 1)); np.add.at(N, t[:, i], f * an[:, None])
    return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-20)


def aniso(mp, rng, mm, ratio, deg):
    """Stretched noise in UV (which is upright on the face): mm across, ratio times longer along deg from horizontal."""
    s = mm / 1000 * mp.px / 2.6; n = mp.SZ // 2; a = rng.standard_normal((n, n)).astype("f4"); fy, fx = np.fft.fftfreq(n)[:, None], np.fft.rfftfreq(n)[None]; t = np.radians(deg); u = fx * np.cos(t) - fy * np.sin(t); v = fx * np.sin(t) + fy * np.cos(t); s /= 2
    a = np.fft.irfft2(np.fft.rfft2(a) * np.exp(-2 * np.pi ** 2 * ((u * s * ratio) ** 2 + (v * s) ** 2)), s=(n, n)); a = np.kron(a, np.ones((2, 2))).astype("f4"); a = g_(a, .7); w = (mp.noise(rng, 12) * 0); return a / a.std() + w


def capillaries(mp, rng):
    """Broken veins: thin winding ridges of warped noise at two scales."""
    o = np.zeros((mp.SZ, mp.SZ), "f4")
    for mm, w in ((3.2, .07), (1.9, .09)):
        a = mp.noise(rng, mm, 2); r = np.exp(-(a / w) ** 2); o = np.maximum(o, r * np.clip(mp.noise(rng, mm * 2.2) + .25, 0, 1))
    return g_(o, .00008 * mp.px)


def seg(mp, x0, z0, x1, z1):
    p = np.stack([mp.Pf[..., 0] - x0, mp.Pf[..., 2] - z0], -1); d = np.array([x1 - x0, z1 - z0]); l2 = d @ d; t = p @ d / l2; b = np.array([-d[1], d[0]]) / np.sqrt(l2); return np.abs(p @ b + .0012 * np.sin(t * 7)), t


def browline(sx):
    """middle of the brow (z over |x|, canonical frame), measured on the photographed man"""
    return np.interp(sx, [.006, .014, .020, .030, .042, .048, .054, .060, .066], [1.6708, 1.6715, 1.6730, 1.6740, 1.6742, 1.6728, 1.6700, 1.6668, 1.664])


def beardmask(mp):
    X, Y, Z = mp.Pf[..., 0], mp.Pf[..., 1], mp.Pf[..., 2]; sx = np.abs(X); lipd = np.sqrt((sx / .027) ** 2 + ((Z - 1.5945) / np.where(Z > 1.5945, .0105, .0098 - .0022 * np.exp(-(sx / .007) ** 2))) ** 2)
    top = np.interp(sx, [0, .012, .022, .030, .042, .056, .066, .072, .08], [1.612, 1.612, 1.609, 1.601, 1.598, 1.606, 1.624, 1.650, 1.665]); m = K.smooth(.004, -.004, Z - top - .0015 * np.sin(sx * 900)) * K.smooth(.96, 1.12, lipd + (Y > -.10) * 9)
    neck = 1.512 + .35 * np.clip(Y + .095, 0, .1) + .2 * sx; m *= K.smooth(neck - .008, neck + .008, Z) * K.smooth(-.047, -.058, Y - .10 * np.clip(1.64 - Z, 0, .1)); return m


def lipmask(mp):
    X, Y, Z = mp.Pf[..., 0], mp.Pf[..., 1], mp.Pf[..., 2]; g = json.load(open(K.BASE + "/groups.json"))["lips"]; f = PP.F[PP.ISL == 1]; m = np.zeros(PP.N); m[[i for i in g if i < PP.N]] = 1
    size = mp.SZ // 2; t, u, tid, bw = G.uv_raster(f, PP.UV[PP.ISL == 1], size); o = G.interp(m[:, None], t, tid, bw)[..., 0]; o = np.kron(g_(o, .0005 * mp.px / 2), np.ones((2, 2), "f4")); return np.clip(K.smooth(.35, .75, g_(o, 1)), 0, 1).astype("f4")


def scalphair(mp, S, scalp):
    X, Y, Z = mp.Pf[..., 0], mp.Pf[..., 1], mp.Pf[..., 2]; f = K.smooth(-.05, -.07, Y); return sum(hairline(X, Y, Z - d * f, S) for d in (.001, .004, .008, .013)) / 4


def hairline(X, Y, Z, S):
    """1 inside the hair-growing scalp (canonical frame); 'recede' pulls the temples and forehead back."""
    sx = np.abs(X); rc = S.get("recede", 0.); Z = Z - S.get("hl", 0) * K.smooth(-.05, -.075, Y); zf = np.interp(sx, [0, .02, .04, .052, .060, .068, .074, .08], [1.744, 1.746, 1.742 + rc * .020, 1.728 + rc * .030, 1.705 + rc * .018, 1.690, 1.672, 1.650]) + rc * .010
    f = K.smooth(-.003, .005, Z + .30 * np.clip(-(Y + .10), -.02, .06) * 0 - zf + .0016 * np.sin(sx * 700)); side = K.smooth(-.074, -.064, Y) ; back = K.smooth(-.012, 0, Y - S.get("taper", .55) * np.clip(1.645 - Z, 0, .1)); nape = K.smooth(1.545, 1.565, Z + .1 * sx)
    e = ((np.abs(Y + .038) / .026) ** 2 + ((Z - 1.650) / .029) ** 2) ** .5; ear = K.smooth(1.0, 1.18, e + (sx < .060) * 9)
    m = np.where(Y < -.066, f, np.where(Y < -.004, K.smooth(1.655, 1.668, Z), nape)); m = np.maximum(m, back * nape); m = np.where((sx < .055) & (Y < -.066), f, m); top = K.smooth(1.745, 1.76, Z); m = np.maximum(m, top * f)
    if S.get("bald", 0): m = m * (1 - S["bald"] * K.smooth(1.755, 1.775, Z) * K.smooth(.05, .02, Y))
    return m * ear * (1 - ((Y > -.0655) & (Y < -.019) & (Z < 1.680) & (Z > 1.595)))                     # nothing grows on or in the ear itself


def mhskin(mp, name):
    import glob
    d = K.ROOT + "/Data/Downloads/BlenderUser/extensions/.user/user_default/mpfb/data/skins/"; f = [x for x in glob.glob(d + name + "/*.png") if "NRM" not in x and "SPEC" not in x][0]; im = lin(np.array(Image.open(f).convert("RGB")).astype("f4") / 255)
    m = PP.ISL == 1; n = m.sum(); t, u, tid, bw = G.uv_raster(np.arange(n * 4).reshape(-1, 4), PP.UV[m], mp.SZ); uv = G.interp(PP.MHUV[m].reshape(-1, 2), t, tid, bw); M = tid >= 0; o = np.zeros((mp.SZ, mp.SZ, 3), "f4"); o[M] = G.sample(im, uv[M]); return np.maximum(G.fill(o, M), .003)


if __name__ == "__main__":
    for c in sys.argv[1].split(","): head(c, int(sys.argv[2]) if len(sys.argv) > 2 else 4096)

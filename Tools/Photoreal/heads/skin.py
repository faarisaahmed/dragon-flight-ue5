"""Step 5: one person's head: relief, LOD0 mesh, normal map, colour, gloss.   venv python skin.py id[,id] [size]   (4096 only through bl.py --cmd)
Relief and colour detail come from the scan photograph (canon2.py); people differ by shape, wrinkles, blood, tan, spots, stubble. Hair roots are drawn as short strokes that follow the groom.
-> _cache/heads/out/<id>.npz  and  textures/<id>_skin_head_{BaseColor.jpg,Normal.png,ORM.jpg,Scatter.jpg}"""
import json, os, sys, time, zlib
import numpy as np, common as K, geo as G, person as PP, masks as MK, tx as X_
from numba import njit
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree
sm, lin, srgb = MK.sm, MK.lin, MK.srgb; OUT = K.CACHE + "/out"; os.makedirs(OUT, exist_ok=True); os.makedirs(K.TEX, exist_ok=True)
REC = lambda: json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))
BL, ML, GR = np.array([.10, .60, .56], "f4"), np.array([.42, .72, 1.02], "f4"), np.array([.75, .85, .95], "f4")          # absorption of blood, melanin and grime per unit
smooth1 = lambda a, s: gaussian_filter1d(a, s, axis=0, mode="nearest")


@njit(cache=True)
def groove(H, q, dep, w, asym):
    """one crease: polyline q (n,2) texels, depth and half width per point; soft furrow with raised shoulders"""
    m = w.max() * 4.5 + 2; x0, x1, y0, y1 = int(max(q[:, 0].min() - m, 0)), int(min(q[:, 0].max() + m, H.shape[1] - 1)), int(max(q[:, 1].min() - m, 0)), int(min(q[:, 1].max() + m, H.shape[0] - 1)); n = len(q)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            b, bi, bt, bs = 1e18, 0, 0., 0.
            for i in range(n - 1):
                dx, dy = q[i + 1, 0] - q[i, 0], q[i + 1, 1] - q[i, 1]; t = min(1., max(0., ((x - q[i, 0]) * dx + (y - q[i, 1]) * dy) / (dx * dx + dy * dy + 1e-9))); ex, ey = x - q[i, 0] - t * dx, y - q[i, 1] - t * dy; d = ex * ex + ey * ey
                if d < b: b, bi, bt, bs = d, i, t, dx * ey - dy * ex
            ww = w[bi] * (1 - bt) + w[bi + 1] * bt; s = b ** .5 / ww
            if s > 4.5: continue
            k = 1 + (asym if bs > 0 else -asym); H[y, x] += (dep[bi] * (1 - bt) + dep[bi + 1] * bt) * (-.62 * np.exp(-(s * .95) ** 2) - .38 * np.exp(-(s * 2.6) ** 2) + .30 * k * np.exp(-((s - 2.1) / .95) ** 2))


def on_face(mp):
    if not hasattr(mp, "tr"): f = mp.M & (mp.P[..., 1] < -.060); yy, xx = np.nonzero(f[::4, ::4]); mp.txy = np.c_[xx * 4, yy * 4]; mp.tr = cKDTree(mp.P[yy * 4, xx * 4][:, [0, 2]])
    return lambda q: mp.txy[mp.tr.query(q)[1]].astype("f8")


def wrinkles(mp, S, rng):
    """creases where faces have them, canonical frame (x, z) in metres; strength per zone from S['lines'] or from the age"""
    H = np.zeros((mp.SZ, mp.SZ), "f4"); a = S.get("age", .3); r = rng.uniform; EY = MK.EY; tx = on_face(mp); L = S.get("lines", {}); g = lambda k: L.get(k, a)
    def add(pts, dep, wid, wob=.0009, asym=.35):
        if dep < 2.2e-5: return
        pts = np.array(pts, float); t = np.linspace(0, 1, 40); q = np.stack([np.interp(t, np.linspace(0, 1, len(pts)), pts[:, i]) for i in (0, 1)], 1); q = smooth1(q, 40 / len(pts) * .5); q += smooth1(rng.standard_normal((40, 2)), 4) * wob * 2; z = smooth1(tx(q), 1.5)
        e = np.clip(np.sin(np.pi * np.clip(t * .96 + .02, 0, 1)), 0, 1) ** .8 * (1 + smooth1(rng.standard_normal(40), 4)).clip(.2, 1.8); groove(H, z, dep * e, np.maximum(wid * mp.px * (.55 + .45 * e), .8), asym)
    for sd in (-1, 1):
        c = g("crow")
        for ang in np.linspace(34, -50, 6 + int(4 * c)):
            if r() < .15: continue
            t = np.radians(ang + r(-7, 7)); l = r(.010, .026) * (.55 + .7 * c); s0 = np.array([sd * (.0480 + r(0, .004)), EY - .001 + np.sin(t) * .008]); d = np.array([sd * np.cos(t), np.sin(t)]); b = np.array([-d[1], d[0]]) * r(-.2, .2) * l; add([s0, s0 + d * l * .5 + b, s0 + d * l], r(.00010, .00030) * c, r(.00045, .0009))
        u = g("undereye")
        for q in range(4):
            R = .0150 + .0032 * q + r(-.0008, .0008); th = np.radians(np.linspace(r(195, 230), r(300, 342), 7)); th = th if sd > 0 else np.pi - th; add(np.c_[sd * .0325 + R * 1.10 * np.cos(th), EY + .0035 + R * .80 * np.sin(th)], r(.00008, .00022) * u, r(.0005, .0010))
        for q in range(int(10 * u)): x0 = sd * r(.024, .046); z0 = EY - r(.0125, .024); add([[x0, z0], [x0 + sd * r(.004, .008), z0 - r(-.0005, .003)]], r(.00003, .00009) * u, .00035)
        gl = g("glabella"); x0 = sd * r(.0055, .0095); add([[x0, 1.670], [x0 * .9, 1.681], [x0 * r(1., 1.3), r(1.690, 1.698)]], r(.00022, .0005) * gl, r(.0009, .0014))
        if gl > .5: x0 = sd * r(.012, .016); add([[x0, 1.678], [x0 * 1.08, 1.690]], .00018 * gl, .0008)
        lp = g("lip")
        for q in range(int(2 + 6 * lp)): x0 = sd * r(.002, .024); add([[x0, 1.6030 + r(0, .0015)], [x0 * 1.04, 1.6085 + r(0, .004)]], r(.00006, .00016) * lp, r(.0004, .0007))
        add([[sd * .030, 1.597], [sd * .0325, 1.588], [sd * .0315, 1.578]], r(.00015, .0004) * max(a - .3, 0), .0014); add([[sd * .0185, 1.619], [sd * .027, 1.611], [sd * .0315, 1.600]], r(.00025, .00045) * max(a - .2, 0) * S.get("fold", 1), .0016)
    fh = g("forehead"); n = 5
    for i, z in enumerate(np.linspace(1.691, 1.7265, n)):                  # brow furrows: long arcs broken into overlapping pieces, with weaker ones between
        z += r(-.0022, .0022); w = r(.026, .046) * (1 - .12 * i / n); x0 = r(-.007, .007); arc = lambda x: z + .0035 * np.cos(x / .024 + .3); k = [(-w, -w * r(.05, .3)), (-w * r(.0, .25), w * r(.5, .7)), (w * r(.3, .45), w)] if r() < .6 else [(-w, w * r(.1, .3)), (-r(0, .1) * w, w)]
        for j, (p, q) in enumerate(k): xs = np.linspace(p, q, 7) + x0; add(np.c_[xs, arc(xs) + (j % 2) * r(.0008, .0022)], r(.00016, .00042) * fh * (1.15 if i in (1, 2, 3) else .7), r(.0009, .0016))
        for _ in range(int(3 * fh)): p = r(-.036, .030); xs = np.linspace(p, p + r(.006, .016), 4); add(np.c_[xs, arc(xs) + r(.0022, .0052)], r(.00004, .00011) * fh, .0005)
    nk = g("neck")
    for z, k in ((1.531, .6), (1.517, .9)): xs = np.linspace(-r(.03, .05), r(.03, .05), 9); add(np.c_[xs, z + 5 * xs ** 2 + r(-.003, .003)], r(.00018, .00042) * nk * k, r(.0009, .0016))
    return H


@njit(cache=True)
def _spots(o, ys, xs, r, st, el, ph, irr):
    for i in range(len(ys)):
        m = int(r[i] * 2.4 + 3)
        for y in range(max(ys[i] - m, 0), min(ys[i] + m, o.shape[0] - 1)):
            for x in range(max(xs[i] - m, 0), min(xs[i] + m, o.shape[1] - 1)):
                dy, dx = y - ys[i], x - xs[i]; th = np.arctan2(dy, dx); d = ((dx * el[i]) ** 2 + (dy / el[i]) ** 2) ** .5 / (r[i] * (1 + irr * (.5 * np.sin(2 * th + ph[i, 0]) + .35 * np.sin(3 * th + ph[i, 1]) + .3 * np.sin(5 * th + ph[i, 2])))); t = min(1., max(0., (1.7 - d) / 1.55)); v = st[i] * (t * t * (3 - 2 * t)) ** 1.3
                if v > o[y, x]: o[y, x] = v


def spots(mp, rng, dens, size, mask, irr=.35):
    """irregular flat spots, dens per cm2 (scaled by the mask), radius range in mm -> coverage 0..1"""
    A = mp.M & (mask > .02); ys, xs = np.nonzero(A[::2, ::2]); w = mask[ys * 2, xs * 2]; o = np.zeros((mp.SZ, mp.SZ), "f4"); n = rng.poisson(w.sum() * 4 / (mp.px / 100) ** 2 * dens) if len(w) else 0
    if n == 0: return o
    j = rng.choice(len(ys), n, p=w / w.sum()); r = np.exp(rng.normal(np.log(np.sqrt(size[0] * size[1])), np.log(size[1] / size[0]) / 3.2, n)) / 1000 * mp.px; _spots(o, (ys[j] * 2).astype("i4"), (xs[j] * 2).astype("i4"), r, rng.uniform(.3, 1, n), rng.uniform(.7, 1.35, n), rng.uniform(0, 6.3, (n, 3)), irr); return o


def veins(mp, rng, mask, dens, width=(.07, .17), length=(3, 11)):
    """broken capillaries: thin red threads that wander and branch. dens per cm2"""
    A = mp.M & (mask > .05); ys, xs = np.nonzero(A[::4, ::4]); w = mask[ys * 4, xs * 4]; n = rng.poisson(w.sum() * 16 / (mp.px / 100) ** 2 * dens) if len(w) else 0; o = np.zeros((mp.SZ, mp.SZ), "f4")
    if n == 0: return o
    j = rng.choice(len(ys), n, p=w / w.sum()); st = np.c_[xs[j] * 4, ys[j] * 4].astype("f8") + rng.uniform(0, 4, (n, 2)); k = 26; a = rng.normal(0, 1.0, n) + rng.choice([0, np.pi], n); L = rng.uniform(*length, n) / 1000 * mp.px; W = rng.uniform(*width, n) / 1000 * mp.px
    def walk(p, a, L): t = a[:, None] + np.cumsum(rng.normal(0, .26, (len(p), k)), 1); s = L[:, None] / k; return p[:, None] + np.stack([np.cumsum(np.cos(t) * s, 1), np.cumsum(np.sin(t) * s, 1)], -1), t
    P, t = walk(st, a, L); al = rng.uniform(.25, 1, n)[:, None] * np.sin(np.linspace(.35, np.pi - .1, k)); X_.strokes(o, P, W[:, None] * np.linspace(1, .55, k), al)
    for _ in range(2): i = rng.integers(5, k - 6, n); q, _t = walk(P[np.arange(n), i], t[np.arange(n), i] + rng.choice([-1, 1], n) * rng.uniform(.5, 1.1, n), L * rng.uniform(.25, .6, n)); X_.strokes(o, q, W[:, None] * .7 * np.linspace(1, .5, k), al * .75 * np.linspace(1, .3, k))
    return o


def noise3(P, seed, scale, octaves=2):
    """smooth scalar noise in space (sum of plane waves): the same value on both sides of a texture seam"""
    r = np.random.default_rng(seed); o = np.zeros(P.shape[:-1], "f4")
    for k in range(octaves):
        for _ in range(9): d = r.normal(size=3); d *= 2 * np.pi / (scale / 2 ** k) / np.linalg.norm(d) * r.uniform(.6, 1.4); o += .55 ** k * np.sin(P @ d.astype("f4") + r.uniform(0, 6.28)).astype("f4")
    return o / 2.4


def weather(P, neck, S):
    """sun and wind on neck and chest from the real position in the rest pose: (tan 0..1, blood). Used by the head map and by the body map, so they meet without a line"""
    x, y, h = P[..., 0], P[..., 1], P[..., 2] - neck[2]; sd = zlib.crc32(S["id"].encode()); n1, n2, n3 = noise3(P, sd, .07), noise3(P, sd + 1, .022), noise3(P, sd + 2, .0075, 2)
    f = sm(.045, -.075, y - neck[1] + .02); lo = -.085 * f * np.clip(1 - (np.abs(x) / .075) ** 2, 0, 1) + .022 * (1 - f)                 # the open collar lets the sun in lower at the throat
    t = sm(lo - .045, lo + .062, h + .014 * n1 + .006 * n2); red = t * (.55 + .30 * n1 + .22 * n2 + .12 * n3) * (.5 + .5 * f) + .10 * n1 * sm(-.25, 0, h); return t.astype("f4"), np.clip(red, -.1, 1.4).astype("f4")


def border(mp):
    """0 along the collar where the head map meets the body map, 1 from 18 mm inside: nothing that belongs to one map alone may reach the joint"""
    if not hasattr(mp, "bd"): from scipy.ndimage import distance_transform_edt as edt; q = 4; d = edt(mp.M[::q, ::q]) * q / mp.px * 1000; d = np.asarray(Image.fromarray(d.astype("f4")).resize((mp.SZ, mp.SZ), Image.BILINEAR)); mp.bd = np.maximum(sm(3, 18, d), sm(1.575, 1.60, mp.Z)).astype("f4")
    return mp.bd


def height(cid, S, mp, R, rng):
    a = S.get("age", .3); X, Y, Z, sx = mp.X, mp.Y, mp.Z, mp.sx; fl = (lambda im: im[:, ::-1]) if S.get("flip") else (lambda im: im); lid, lips, ear, brow = (R[k] for k in ("lid", "lips", "ear", "brow")); young = 1 - .35 * (S["sex"] == "f")
    H = fl(mp.load("fine")).copy() * S.get("pores", 1.) * young * (1 + .45 * R["nose"] + .25 * R["alar"] + .15 * R["cheek"] - .25 * R["fore"]) * (1 - .55 * lid) * (1 - .45 * R["under"]) + fl(mp.load("mid")) * .5 * (.6 + .8 * a) * (1 - lid) * (1 - brow)
    H = 8.5e-5 * np.tanh(H / 8.5e-5)                                    # the scan steps at the nose wing and lip edge: folds belong to the mesh, not to the relief
    for k, w in S.get("wrinkles", {}).items():                            # real wrinkle relief of the casts, without their own hair and plaster edges
        n = k.lstrip("-"); m = mp.load(n + "_h"); m = m[:, ::-1] if k[0] == "-" else m; m = np.clip(m, -.0011, .0011) * sm(1.737, 1.722, Z) * sm(.062, .050, sx + .6 * np.clip(Z - 1.69, 0, 1)) * (sm(1.588, 1.598, Z) if n == "mills" else 1); H += m * w * (1 - lid) * (1 - .7 * brow) * (1 - ear) * (1 - .8 * lips) * (1 - .6 * R["nose"])
    H += wrinkles(mp, S, rng) * border(mp) * (1 - .8 * lid) * (1 - lips); H += mp.noise(rng, 1.0, 2) * 5e-6 + mp.noise(rng, 3.0, 2) * 1.3e-5 * (1 + a); old = max(a - .35, 0) * 1.5; W = lambda mm, st, ang: (lambda d: d[1] - d[0])(X_.worley(mp.SZ, mm / 1000 * mp.px, rng, .9, (st, ang)))
    if old: H -= (sm(.24, .0, W(1.6, 2.3, 28)) + sm(.24, .0, W(1.5, 2.3, -38))) * 3.2e-5 * old * np.clip(.75 * R["cheek"] + .45 * R["front"] + .6 * R["under"], 0, 1) * (1 - lips) * (1 - .5 * lid)          # crossed fine lines of weathered skin
    lz = sm(2.6, 1.3, R["eyer"]) * (Y < -.09); H -= sm(.22, 0, W(1.1, 3.6, 4)) * 3.0e-5 * (.5 + a) * lz                    # crepe of the lids
    lc = sm(.24, 0, W(1.3, 4.5, 90)); H -= lc * lips * 7.5e-5 * (.6 + .8 * S.get("chapped", .6)); H += X_.blur(lips * (1 - lips) * 4, .0004 * mp.px) * 1.0e-4; scar = np.zeros_like(H)
    for x0, z0, x1, z1, w in S.get("scars", []):                          # healed cut: slightly sunk, pale, shiny, crooked, of uneven width
        t = np.linspace(0, 1, 30); q = np.c_[x0 + (x1 - x0) * t, z0 + (z1 - z0) * t] + smooth1(rng.standard_normal((30, 2)), 4) * .0022; p = smooth1(on_face(mp)(q), 1.2); o = np.zeros_like(H); W_ = w * mp.px * (1.5 + 2 * smooth1(rng.standard_normal(30), 3)).clip(.5, 2.6) * np.sin(np.linspace(.15, np.pi - .15, 30)) ** .5; X_.strokes(o, p[None], W_[None], np.ones((1, 30))); scar = np.maximum(scar, X_.blur(o, .00022 * mp.px))
    H = H * (1 - .7 * scar) - scar * .00016; return G.fill(np.where(mp.M, H, 0).astype("f4"), mp.M), dict(lipcrack=lc, scar=scar)


def vn_angle(V, t):
    N = np.zeros_like(V); f = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]); f /= np.linalg.norm(f, axis=1, keepdims=True) + 1e-20
    for i in range(3): a, b = V[t[:, (i + 1) % 3]] - V[t[:, i]], V[t[:, (i + 2) % 3]] - V[t[:, i]]; an = np.arccos(np.clip((a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) + 1e-20), -1, 1)); np.add.at(N, t[:, i], f * an[:, None])
    return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-20)


def mesh(cid, S, mp, H, P, eyes, D):
    """LOD0 triangles, displaced by the coarse relief, and the tangent-space normal map of the fully displaced surface"""
    F, isl, SZ = PP.F, PP.ISL, mp.SZ; hf = isl == 1; Sm, F2, E, inv = G.catmull(F, PP.N); V2 = Sm @ P; r0 = np.load(K.CACHE + "/reg/lps.npz"); low = np.ones(PP.N); low[r0["hv"]] = r0["low"]; low2 = np.asarray(Sm @ low); V2[:PP.N] += (P - V2[:PP.N]) * low[:, None]; nE = len(E); eo = V2[PP.N:PP.N + nE]; eo += (P[E].mean(1) - eo) * low2[PP.N:PP.N + nE, None]
    cen = PP.VM[:PP.N][F].mean(1); ln = np.linalg.norm(PP.VM[:PP.N][F] - np.roll(PP.VM[:PP.N][F], 1, 1), axis=2).mean(1); lidv = np.zeros(PP.N, bool); [lidv.__setitem__(r[:4].ravel(), True) for r in PP.RINGS]; nl = lidv[F].any(1) & hf
    tips = K.tipfaces(F, isl, D); ref = (hf & (ln > .0026) & (cen[:, 1] < -.055) & (cen[:, 2] > 1.535) & (cen[:, 2] < 1.752) & (low[F].max(1) < .6)) | nl | tips
    er = np.zeros(nE, bool); er[inv[ref].ravel()] = True; keep = ~((isl == 3) | (isl == 4)); rimv = np.zeros(PP.N, bool); rimv[np.concatenate([e["rim"] for e in eyes])] = True; keep |= ((isl == 3) | (isl == 4)) & rimv[F].any(1)
    tris, tuv, tm, src = [], [], [], []; UV = PP.UV.copy(); MAT = PP.MAT.copy(); chin = np.nonzero((isl == 0) & (np.abs(cen[:, 0]) < .02) & (cen[:, 1] < -.06) & (cen[:, 2] > 1.52))[0]; huv = np.full((PP.N, 2), np.nan); huv[F[hf].ravel()] = UV[hf].reshape(-1, 2)
    for f in chin:                                                        # MakeHuman keeps four faces under the chin in the body's island
        if np.isfinite(huv[F[f]]).all(): UV[f] = huv[F[f]]; MAT[f] = 0
    mu = (UV + np.roll(UV, -1, 1)) / 2; cu = UV.mean(1)
    for f in np.nonzero(keep)[0]:
        if ref[f]:
            for i in range(4): q4 = F2[f * 4 + i]; u4 = [UV[f, i], mu[f, i], cu[f], mu[f, i - 1]]; tris += [[q4[0], q4[1], q4[2]], [q4[0], q4[2], q4[3]]]; tuv += [[u4[0], u4[1], u4[2]], [u4[0], u4[2], u4[3]]]; tm += [MAT[f]] * 2; src += [f] * 2
        else:
            v, u = [], []
            for i in range(4):
                v.append(F[f, i]); u.append(UV[f, i])
                if er[inv[f, i]]: v.append(PP.N + inv[f, i]); u.append(mu[f, i])
            s0 = next((k for k, q in enumerate(v) if q >= PP.N), 0); v = v[s0:] + v[:s0]; u = u[s0:] + u[:s0]
            for i in range(1, len(v) - 1): tris.append([v[0], v[i], v[i + 1]]); tuv.append([u[0], u[i], u[i + 1]]); tm.append(MAT[f]); src.append(f)
    tris, tuv, tm, src = np.array(tris), np.array(tuv), np.array(tm), np.array(src); used = np.unique(tris)
    lid6 = np.zeros(PP.N, bool); [lid6.__setitem__(r[:6].ravel(), True) for r in PP.RINGS]; lv = np.nonzero(lid6)[0]; V2[lv] = P[lv]; le = lid6[E].all(1); lv = np.r_[lv, PP.N + np.nonzero(le)[0], PP.N + nE + np.nonzero(lid6[F].all(1))[0]]; fc = lid6[F].all(1); V2[PP.N + nE:PP.N + nE + len(F)][fc] = P[F[fc]].mean(1); V2[PP.N:PP.N + nE][le] = P[E[le]].mean(1)          # Catmull-Clark would round the wet shelf of the lids away
    from scipy.interpolate import CubicSpline; eix = {(int(a), int(b)): i for i, (a, b) in enumerate(E)}; cnt = {}
    for e in eyes:                                                        # round lids: the new points between two ring vertices lie on a smooth curve from corner to corner, not on the chord
        R6 = next(r for r in PP.RINGS if r[1][0] in e["ring1"]); w0 = P[R6[0]]; o_ = np.argsort(np.arctan2(w0[:, 2] - e["c"][2], w0[:, 0] - e["c"][0])); k0, k1 = int(np.argmin(w0[o_][:, 0])), int(np.argmax(w0[o_][:, 0])); n_ = len(o_)
        for a_, b_ in ((k0, k1), (k1, k0)):
            ch = [o_[(a_ + i) % n_] for i in range((b_ - a_) % n_ + 1)]
            for k in range(6):
                v = R6[k][ch]; q = P[v]; t_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1) ** .5)]; m_ = CubicSpline(t_, q, bc_type="natural")((t_[1:] + t_[:-1]) / 2)
                for i in range(len(v) - 1):
                    j = eix.get((int(min(v[i], v[i + 1])), int(max(v[i], v[i + 1]))))
                    if j is not None: V2[PP.N + j] = m_[i]; cnt[j] = 1
    fl_ = np.nonzero(fc)[0]; me_ = PP.N + inv[fl_]; on_ = np.isin(inv[fl_], list(cnt)); V2[PP.N + nE + fl_] = np.where((on_.sum(1) == 2)[:, None], (V2[me_] * on_[..., None]).sum(1) / np.maximum(on_.sum(1), 1)[:, None], V2[PP.N + nE + fl_])
    hl = X_.blur(H, .0009 * mp.px); N2 = G.vnormals(V2, tris); hd = tris[tm == 0]; hu_ = tuv[tm == 0]; dv = np.zeros(len(V2)); cn = np.zeros(len(V2)); val = G.sample(hl, hu_.reshape(-1, 2))[:, 0]; np.add.at(dv, hd.ravel(), val); np.add.at(cn, hd.ravel(), 1); dv = dv / np.maximum(cn, 1); fade = np.r_[1 - low, np.zeros(len(V2) - PP.N)]; fade[PP.N:] = 1 - low2[PP.N:]; fade[lv] = 0; V3 = V2 + N2 * (dv * np.clip(fade, 0, 1))[:, None]
    nvi = np.array([i for i in json.load(open(K.BASE + "/groups.json"))["fingernails"] if i < PP.N]); V3[nvi] -= N2[nvi] * .0005
    rimset = np.concatenate([e["rim"] for e in eyes]); hv_ = np.setdiff1d(np.unique(tris[tm == 0]), np.concatenate([rimset, lv] + [e["sock"] for e in eyes]))
    for e in eyes:
        V3[e["rim"]] = P[e["rim"]]; ring = np.setdiff1d(np.intersect1d(e["sock"], used), rimset); q = V3[ring] - e["c"]; V3[ring] = e["c"] + q / np.linalg.norm(q, axis=1)[:, None] * (e["r"] - .0006); q = V3[hv_] - e["c"]; l = np.linalg.norm(q, axis=1); rq = e["r"] + .0009 + np.where(l < .018, PP.bulge(q, e["r"], 1 if e["side"] == "l" else -1), 0); k = l < rq; V3[hv_[k]] = e["c"] + (q / l[:, None] * rq[:, None])[k]
    # --- normals of the smooth, displaced surface seen from the LOD0 mesh
    lut = np.full(PP.N, -1); hv = PP.HV; lut[hv] = np.arange(len(hv)); S1, f1, _, _ = G.catmull(lut[F[hf]], len(hv)); S2_, f2, _, _ = G.catmull(f1, S1.shape[0]); uv2 = G.cc_uv(G.cc_uv(UV[hf])); Pd = S2_ @ (S1 @ P[hv]); t, ut, tid, bw = G.uv_raster(f2, uv2, SZ); M = tid >= 0; T = t[tid[M]]; Bw = bw[M][..., None]; Nd = G.vnormals(Pd, t); n0 = (Nd[T] * Bw).sum(1); n0 /= np.linalg.norm(n0, axis=1, keepdims=True)
    J = np.stack([ut[:, 1] - ut[:, 0], ut[:, 2] - ut[:, 0]], -1); e = np.stack([Pd[t[:, 1]] - Pd[t[:, 0]], Pd[t[:, 2]] - Pd[t[:, 0]]], -1) @ np.linalg.inv(J); dvv = np.zeros((len(Pd), 3, 2)); c = np.zeros(len(Pd))
    for i in range(3): np.add.at(dvv, t[:, i], e); np.add.at(c, t[:, i], 1)
    De = ((dvv / c[:, None, None])[T] * Bw[..., None]).sum(1).astype("f4"); a11, a22, a12 = (De[..., 0] ** 2).sum(1), (De[..., 1] ** 2).sum(1), (De[..., 0] * De[..., 1]).sum(1); de = a11 * a22 - a12 ** 2; gu = np.zeros_like(H); gv = np.zeros_like(H); gu[:, 1:-1] = (H[:, 2:] - H[:, :-2]) * SZ / 2; gv[1:-1] = -(H[2:] - H[:-2]) * SZ / 2; gu, gv = gu[M], gv[M]
    grad = De[..., 0] * ((a22 * gu - a12 * gv) / de)[:, None] + De[..., 1] * ((a11 * gv - a12 * gu) / de)[:, None]; gl = np.linalg.norm(grad, axis=1); grad *= np.minimum(1, 1.2 / np.maximum(gl, 1e-6))[:, None]; del De, a11, a22, a12, gu, gv
    N3 = vn_angle(V3, tris); ui, tv = np.unique(np.c_[tris[tm == 0].reshape(-1), np.round(tuv[tm == 0].reshape(-1, 2) * 1e6).astype("i8")], axis=0, return_inverse=True); tv = tv.reshape(-1, 3); p3 = V3[ui[:, 0]]; u3 = ui[:, 1:] / 1e6; n3v = N3[ui[:, 0]]
    J = np.stack([u3[tv[:, 1]] - u3[tv[:, 0]], u3[tv[:, 2]] - u3[tv[:, 0]]], -1); jd = np.linalg.det(J); J[np.abs(jd) < 1e-14] = np.eye(2); e = (np.stack([p3[tv[:, 1]] - p3[tv[:, 0]], p3[tv[:, 2]] - p3[tv[:, 0]]], -1) @ np.linalg.inv(J))[..., 0]; tg = np.zeros_like(p3)
    for i in range(3): np.add.at(tg, tv[:, i], e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-9))
    tg -= (tg * n3v).sum(1, keepdims=True) * n3v; tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
    Pp = np.stack([u3[tv][..., 0] * SZ - .5, (1 - u3[tv][..., 1]) * SZ - .5], -1); ti, bb, _ = G.rasterise(Pp, np.zeros(Pp.shape[:2]), SZ, SZ); Mb = M & (ti >= 0); sel = Mb[M]; T3 = tv[ti[Mb]]; b3 = bb[Mb][..., None]; nn = (n3v[T3] * b3).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True); tt = (tg[T3] * b3).sum(1); bt = np.cross(nn, tt); pos = np.zeros((SZ, SZ, 3), "f4"); pos[Mb] = (p3[T3] * b3).sum(1); pos = G.fill(pos, Mb)
    lr = np.zeros(PP.N); [lr.__setitem__(r[k], 6 - k) for r in PP.RINGS for k in range(6)]; lrv = np.asarray(Sm @ lr); lrv[:PP.N] = lr; lidz = np.full((SZ, SZ), 6., "f4"); lidz[Mb] = 6 - (lrv[ui[:, 0]][T3] * b3[..., 0]).sum(1)        # 0 on the lid edge, 1 at the lash line, 2, 3 ... outwards
    nb = n0[sel]; k = sm(5.8, 2.6, lidz[Mb])[:, None]; nb = nb * (1 - k) + nn * k; nh = nb - grad[sel]; nh /= np.linalg.norm(nh, axis=1, keepdims=True)
    nm = np.zeros((SZ, SZ, 3), "f4"); v = np.stack([(nh * tt).sum(1), (nh * bt).sum(1), np.maximum((nh * nn).sum(1), .08)], -1); nm[Mb] = v / np.linalg.norm(v, axis=1, keepdims=True); nm = G.fill(nm, Mb); gx, gy = np.meshgrid((np.arange(SZ) + .5) / SZ, (np.arange(SZ) + .5) / SZ); fw = (sm(.120, .098, np.abs(gx - .5)) * sm(.7600, .7650, gy) * sm(.7950, .7900, gy))[..., None].astype("f4"); nm = nm * (1 - fw) + np.array([0, 0, 1], "f4") * fw; nm /= np.linalg.norm(nm, axis=2, keepdims=True)      # folded strip of the unwrap under the chin
    ref_ = PP.VM[:PP.N].copy(); ref_[r0["hv"]] = r0["X"]; C = np.asarray(Sm @ ref_); W = np.asarray(Sm @ D["W"][:PP.N]); lut = np.full(len(V3), -1); lut[used] = np.arange(len(used))
    o = dict(V=V3[used], T=lut[tris], uv=tuv, mat=tm, W=W[used].astype("f4"), C=C[used], bones=D["bones"], heads=D["heads"], P=P, eyec=np.array([e["c"] for e in eyes]), eyer=np.array([e["r"] for e in eyes]), island=isl[src], used=used)
    for i, e in enumerate(eyes): o[f"rim{i}"] = e["ring0"]; o[f"lash{i}"] = e["ring1"]; o[f"skin{i}"] = PP.RINGS[i][2]; o[f"up{i}"] = e["upr"]
    nv = np.zeros(PP.N, bool); nv[[i for i in json.load(open(K.BASE + "/groups.json"))["fingernails"] if i < PP.N]] = True; uvv = np.zeros((PP.N, 2)); uvv[F.ravel()] = UV.reshape(-1, 2); fr = K.fingers(D, P, G.vnormals(P, G.tri(F)), nv); Vn, Tn, Un, Wn = K.nailplates(P, uvv, D, fr); n0 = len(o["V"]); o["V"] = np.vstack([o["V"], Vn]); o["T"] = np.vstack([o["T"], Tn + n0]); o["uv"] = np.concatenate([o["uv"], Un[Tn]]); o["mat"] = np.r_[o["mat"], np.ones(len(Tn), o["mat"].dtype)]; o["W"] = np.vstack([o["W"], Wn]); o["C"] = np.vstack([o["C"], Vn]); o["island"] = np.r_[o["island"], np.full(len(Tn), 9)]; o["nails"] = np.array([n0, len(Vn)])
    np.savez_compressed(OUT + f"/{cid}.npz", **o); print("[mesh]", cid, "tris", {int(k): int((tm == k).sum()) for k in np.unique(tm)}, flush=True); return o, nm, pos, lidz


def up3(a, n):
    import torch.nn.functional as F
    return X_.N(F.interpolate(X_.T(a).permute(2, 0, 1)[None], size=(n, n), mode="bicubic", align_corners=False)[0].permute(1, 2, 0)) if a.shape[0] != n else a


def colour(cid, S, mp, R, H, ex, o, pos, lidz, rng):
    a = S.get("age", .3); X, Y, Z, sx = mp.X, mp.Y, mp.Z, mp.sx; fl = (lambda im: im[:, ::-1]) if S.get("flip") else (lambda im: im); SZ, px = mp.SZ, mp.px; cheek, nose, alar, ear, fore, lips, lid, beard, front, under = (R[k] for k in ("cheek", "nose", "alar", "ear", "fore", "lips", "lid", "beard", "front", "under")); neck = o["heads"][[str(b) for b in o["bones"]].index("neck_01")]
    low = np.log(up3(fl(np.load(MK.CN + "low.npy")), SZ).clip(.01)); med = np.median(low[mp.M & (front > .8)], 0); det = fl(mp.load("det")); tone = np.log(lin(np.array(S["tone"], "f4"))).astype("f4"); A = tone + (low - med) * S.get("lps", .45) * ((1 - .8 * ear) * border(mp))[..., None] + np.clip(det, -.35, .30) * 1.25
    fb = border(mp); n3, n8, n20, n1 = mp.noise(rng, 3.0, 3, warp=.6), mp.noise(rng, 8, 3, warp=.7) * fb, mp.noise(rng, 22, 2, warp=.5) * fb, mp.noise(rng, 1.1, 2); tan3, red3 = weather(pos, neck, S); w, tan = S.get("wind", .6), S.get("tan", .5)
    # blood: where wind and drink show; broken by 3-20 mm mottling, never a flat patch
    zone = .52 * cheek + .50 * nose + .42 * alar + .46 * ear + .10 * fore + .26 * mp.blob((0, -.16, 1.566), (.016, .02, .012)) + .10 * front + .10 * mp.blob((0, -.14, 1.683), (.02, .02, .010)); blood = w * zone * np.clip(.78 + .20 * n20 + .20 * n8 + .13 * n3, .1, 1.7) + (.045 * n20 + .035 * n8 + .018 * n3) + .30 * w * red3 * (1 - .75 * front)
    c = S.get("capillaries", .5); vm = np.clip(cheek * .9 * np.clip(.6 + .6 * n8, 0, 1.4) + alar * 1.5 + .35 * mp.blob((0, -.17, 1.625), (.016, .015, .01)), 0, 1.4); vn = veins(mp, rng, vm, 5.5 * c, (.06, .15), (2.5, 9)); blood += vn * .62 + X_.blur(vn, .0008 * px) * .35 - ex["scar"] * .10
    mel = tan * (tan3 * .46 + .20 * fore + .16 * cheek + .12 * nose) * (1 + .10 * n20 + .06 * n8) - .10 * (1 - tan3) + .018 * n3 + .010 * n1; mel -= .20 * tan * np.clip(mp.blob((0, -.12, 1.535), (.045, .05, .018)) + under * .35, 0, 1)
    fr = S.get("freckles", 0); M_ = np.clip(cheek * 1.1 + nose + .65 * fore + .35 * front * (1 - .5 * beard) + .12 * tan3, 0, 1) * (1 - lips) * np.clip(.65 + .45 * n20, .05, 1.4)
    if fr: mel += fr * (spots(mp, rng, 9, (.30, 1.0), M_) * .60 + spots(mp, rng, 15, (.18, .5), M_) * .34 + spots(mp, rng, .5, (1.0, 1.9), M_) * .30)
    ag = S.get("agespots", 0)
    if ag: q = np.clip(fore + cheek * .7 + .5 * (Z > 1.735) * S.get("bald", 0) + .3 * front, 0, 1) * (1 - lips) * (1 - lid); mel += ag * (spots(mp, rng, .26, (1.5, 4.6), q, .5) * (.40 + .10 * n3).clip(0, 1) + spots(mp, rng, 1.3, (.5, 1.5), q) * .34)
    mel += spots(mp, rng, .022, (.6, 1.5), np.clip(front + under + .5 * tan3, 0, 1) * (1 - lips) * (1 - lid)) * 1.5
    fineH = H - X_.blur(H, .0010 * px); pore = np.clip(-fineH / 3.6e-5 - .6, 0, 2.2); cr = X_.blur(H, .00035 * px) - X_.blur(H, .0022 * px); crease = np.clip(-cr / 1.3e-4, 0, 1.6)
    g = S.get("grime", .35); nl_ = 1 - .85 * np.clip(X_.blur(lips.astype("f4"), .006 * px) * 2.2, 0, 1); grime = g * nl_ * (crease * .10 * (1 - lips) * (1 + 1.2 * under) + pore * .05 * (1 + nose) + .06 * np.clip(n8 + .4 * n3 - .3, 0, 3) * (front + .8 * tan3 * (1 - front))) + pore * .035 * nose; mel -= crease * .10 * tan * sm(.040, .05, sx) * (Z > 1.64) * (Z < 1.69); blood += crease * .06 * (1 - lid)
    A = A - blood[..., None] * BL - mel[..., None] * ML - grime[..., None] * GR
    # lids: the tone of the cheek, a little cooler and darker; blood only on the wet edge and in the inner corner
    ck = np.median(A[mp.M & (np.abs(Z - 1.640) < .004) & (sx > .028) & (sx < .042) & (Y < -.09)], 0); lz = sm(2.4, 1.25, R["eyer"]); bag = np.exp(-((R["eyer"] - 1.75) / .5) ** 2) * (Z < MK.EY); A = A * (1 - .75 * lz[..., None]) + (ck + np.array([-.06, -.10, -.06], "f4") + (A - X_.blur(A, .002 * px))) * .75 * lz[..., None]; A = np.exp(A - bag[..., None] * np.array([.06, .055, .025], "f4") * S.get("bags", .5 + a))
    ip = [o["P"][o["rim0"]][np.argmin(o["P"][o["rim0"]][:, 0])], o["P"][o["rim1"]][np.argmax(o["P"][o["rim1"]][:, 0])]]; inner = np.minimum(np.linalg.norm(pos - ip[0], axis=-1), np.linalg.norm(pos - ip[1], axis=-1)); wet = sm(1.05, .35, lidz + .12 * n3); cor = sm(.0065, .0025, inner) * sm(3.2, 1.2, lidz); rr = S.get("redrim", .5)
    k = np.clip(wet * .80 + cor * .5, 0, .9)[..., None]; A = A * (1 - k) + k * np.array([.56 - .06 * rr, .255 - .07 * rr, .20 - .05 * rr]) * np.exp(.07 * n1 + .05 * n3)[..., None]; hal = (sm(2.3, 1.0, lidz) * (1 - wet) * (.10 + .22 * rr))[..., None]; A = A * np.exp(-hal * BL * .9)
    # lips: own colour, dry flakes, edge that dissolves into the skin
    le = np.clip(X_.blur(lips.astype("f4"), .0007 * px) * (1 + .22 * n3 * (lips < .97)), 0, 1)[..., None]; lc = lin(np.array(S.get("lipcolor", [.64, .43, .385]), "f4")); lm = X_.blur(A.astype("f4"), .004 * px, lips + 1e-3); B = A / np.maximum(lm, 1e-3) * lc * np.exp(-.14 * n8[..., None] * BL - .22 * ex["lipcrack"][..., None] * np.array([.5, 1, .9])); A = A * (1 - .85 * le) + B * .85 * le; fk = (np.clip(mp.noise(rng, 1.6, 2, warp=.4) - 1.15, 0, 1) * S.get("chapped", .6) * lips * .30)[..., None]; A = A * (1 - fk) + fk * np.array([.66, .52, .45])
    A = A * (1 - .55 * R["nostril"])[..., None]; gm_ = A @ np.array([.30, .59, .11], "f4"); A = gm_[..., None] + (A - gm_[..., None]) * S.get("sat", .86); sc = np.clip(ex["scar"], 0, 1)[..., None] * .5; A = A * (1 - sc) + sc * np.exp(tone + np.array([.10, .10, .06])) * .95
    return A.astype("f4"), dict(blood=blood, crease=crease, pore=pore, n3=n3, n8=n8, n20=n20, wet=np.clip(wet + .6 * cor, 0, 1), tan3=tan3)


def roots(cid, S, mp, A, o, rng):
    """hair roots and stubble drawn one by one along the direction of growth -> colour, coverage"""
    import groom as GM
    H_ = GM.Head(cid, o); uf = X_.UVFrame(H_.V, H_.T, H_.uv, mp.SZ); st_ = {"A": A, "cov": np.zeros((mp.SZ, mp.SZ), "f4")}; hc = lin(np.array(S["hair"], "f4")); g = S.get("groom", {})
    def paint(dens, n, L, W, flow, al, col):
        p, nn, q, d, t = H_.roots(rng, dens, n)
        if not len(p): return
        f = flow(p, q); f = f - nn * (f * nn).sum(1, keepdims=True); f /= np.linalg.norm(f, axis=1, keepdims=True) + 1e-9; sd = np.cross(nn, f); f = f + sd * rng.normal(0, .30, (len(p), 1)); l = rng.uniform(*L, len(p)) / 1000; b = rng.normal(0, .25, len(p)); s = np.linspace(0, 1, 5); P = p[:, None] + f[:, None] * (l[:, None] * s)[..., None] + sd[:, None] * (b[:, None] * l[:, None] * s ** 2)[..., None]; c = np.zeros_like(st_["cov"]); w = rng.uniform(*W, len(p)) / 1000 * mp.px
        X_.strokes(c, uf.paths(t, P), w[:, None] * np.linspace(1, .55, 5), (al * rng.uniform(.45, 1, len(p)) * np.clip(d * 1.3, .15, 1))[:, None] * np.linspace(1, .55, 5)); k = np.clip(c, 0, 1)[..., None]; st_["A"] = (st_["A"] * (1 - k) + col * k).astype("f4"); np.maximum(st_["cov"], c, out=st_["cov"])
    ba = np.clip(MK.hairf(mp.X, mp.Y, mp.Z, S, 1.8), 0, 1).astype("f4") ** 1.6 * .62 * min(S.get("scalphair", 1), 1) * mp.M; st_["A"] = (st_["A"] * (1 - ba[..., None]) + ba[..., None] * hc * .55).astype("f4")          # hair lies over hair: the skin between the roots is in shade
    if S.get("scalphair", 1): f = GM.scalp_dir(S, H_); paint(lambda x, y, z: MK.hairf(x, y, z, S, 1.6) ** 1.3, int(62000 * S.get("scalphair", 1)), (3.5, 8.5), (.07, .12), f, .92, hc * .62); paint(lambda x, y, z: MK.hairf(x, y, z, S, 3.) * (1 - MK.hairf(x, y, z, S, .6)) + 1e-9, 5200, (2, 7), (.05, .09), f, .55, hc * .75)
    if S["sex"] == "m":
        bg = g.get("beard", {}); bc = lin(np.array(bg.get("color", S["hair"]), "f4")); st = S.get("stubble", 0); f = GM.beard_dir(S, H_); full = bool(bg) and not bg.get("only_must"); bd = MK.beardf
        if st: paint(bd, int(15000 * min(1.3, .35 + st)), (.45, 1.9) if st < .9 else (.7, 2.6), (.07, .12), f, .35 + .5 * min(st, 1), bc * .45)
        if full: paint(bd, 34000, (2.5, 6), (.08, .13), f, .85, bc * .6); paint(lambda x, y, z: bd(x, y, z) ** .5, 5000, (2, 5), (.07, .11), f, .8, bc * .7)
        if st and S.get("grey", 0) > .2: paint(bd, int(9000 * S["grey"]), (.6, 2.2), (.07, .11), f, .6, np.array([.52, .48, .42]))
    b = g.get("brows", {}); paint(GM.brow_dens(S), int(1500 * b.get("thick", 1)), (2.0, 5.5), (.06, .10), GM.brow_dir(S), .62, lin(np.array(b.get("color", [x * .85 for x in S["hair"]]), "f4")) * .55); return st_["A"], st_["cov"]


MAPS = {}


def run(cid, SZ=4096, what="all"):
    t0 = time.time(); S = dict(REC()[cid], id=cid)
    if SZ not in MAPS: mp = MK.Maps(SZ); MAPS[SZ] = (mp, MK.regions(mp))
    mp, R = MAPS[SZ]; rng = np.random.default_rng(zlib.crc32(cid.encode())); P, eyes, D = PP.shape(cid, S); P = K.handshape(P, G.vnormals(P, G.tri(PP.F)), D, S, np.isin(np.arange(PP.N), PP.F[(PP.ISL == 5) | (PP.ISL == 6)]).astype(float)); H, ex = height(cid, S, mp, R, rng); print("  height", round(time.time() - t0), flush=True)
    o, nm, pos, lidz = mesh(cid, S, mp, H, P, eyes, D); print("  mesh", round(time.time() - t0), flush=True)
    if what == "mesh": return
    A, q = colour(cid, S, mp, R, H, ex, o, pos, lidz, rng); print("  colour", round(time.time() - t0), flush=True); A, cov = roots(cid, S, mp, A, o, rng); A = G.fill(np.clip(A, .015, .80), mp.M); w = S.get("wind", .6)
    Rg = .455 - .085 * R["nose"] - .055 * R["fore"] * (1 - S.get("dry", 0)) - .05 * R["alar"] + .085 * R["cheek"] * w + .05 * R["under"] + .055 * (1 - q["tan3"]) + .030 * q["n20"] + .022 * q["n3"] + .055 * np.clip(q["pore"], 0, 1.5) + .06 * q["crease"] - .035 * R["lips"] + .16 * R["lips"] * ex["lipcrack"] * S.get("chapped", .6) - .10 * ex["scar"] + .12 * np.clip(cov, 0, 1); Rg = Rg * (1 - q["wet"]) + .17 * q["wet"]; Rg = np.clip(G.fill(Rg.astype("f4"), mp.M), .12, .85)
    ao = np.clip(1 - .30 * q["crease"] - .16 * np.clip(q["pore"], 0, 2) - .55 * R["nostril"] - .35 * np.clip(cov, 0, 1), .15, 1); ao = G.fill(ao.astype("f4"), mp.M); thick = np.clip(1 - .75 * R["ear"] - .5 * R["alar"] - .35 * R["lips"] - .35 * R["lid"] - .2 * R["nose"] - .55 * sm(3.2, 1.6, lidz), .08, 1); s8 = lambda x: (np.clip(x, 0, 1) * 255 + rng.random(x.shape[:2] + ((1,) if x.ndim == 3 else ()))).clip(0, 255).astype("u1"); pre = K.TEX + f"/{cid}_skin_head_"; h2 = min(SZ, 2048)
    Image.fromarray(s8(srgb(A))).save(pre + "BaseColor.jpg", quality=95, subsampling=0); Image.fromarray(s8(nm * .5 + .5)).save(pre + "Normal.png", compress_level=4); Image.fromarray(s8(np.stack([ao, Rg, 0 * ao], -1))).resize((h2, h2), Image.LANCZOS).save(pre + "ORM.jpg", quality=95, subsampling=0); Image.fromarray(s8(np.stack([thick, np.clip(.5 - q["crease"] * .3, 0, 1), np.clip(q["blood"], 0, 1)], -1))).resize((1024, 1024), Image.LANCZOS).save(pre + "Scatter.jpg", quality=92); print("[skin]", cid, SZ, "face albedo", A[mp.M & (R["front"] > .8)].mean(0).round(3), f"{time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    for c in (K.IDS if sys.argv[1] == "all" else sys.argv[1].split(",")): run(c, int(sys.argv[2]) if len(sys.argv) > 2 else 4096, sys.argv[3] if len(sys.argv) > 3 else "all")

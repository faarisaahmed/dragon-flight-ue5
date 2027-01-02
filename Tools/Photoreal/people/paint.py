"""Round five: use and weather on cloth (wool.py) and skin (tex.py). Everything is placed by where a texel sits on the person in the standing pose, so it runs over seams as dirt does.

Cloth: wool dyed in the fleece is never one colour: threads lighter and darker, clouds from the dye, faded where sun and hands come, greasy at belt, cuff and lap, paler on the ridges of
the folds, and from the hem up mud: a wet edge, dried splashes, more behind, with a broken upper line."""
import numpy as np
from scipy import ndimage as ND

ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
MUD = np.array([0.265, 0.200, 0.132])                                                  # sRGB, wet peat and clay; dry it is paler
# fade: how much the dye has gone; var: how uneven; mud: how high it goes (m above the ground) ; tint: (colour, how much) laid into the dye
WEAR = {"islander_woman": dict(fade=0.22, var=1.0, mud=0.34), "islander_gaelwoman": dict(fade=0.16, var=0.9, mud=0.30), "islander_oldman": dict(fade=0.20, var=1.0, mud=0.55), "tiund_lagleader": dict(fade=0.10, var=0.8, mud=0.42, fold=0.7),
        "tiund_netthrower": dict(fade=0.16, var=0.9, mud=0.44, fold=0.5), "tiund_thrownetter": dict(fade=0.18, var=1.0, mud=0.46, fold=0.7), "tiund_hornman": dict(fade=0.12, var=0.7, mud=0.40, fold=0.5), "tiund_smokeman": dict(fade=0.20, var=1.0, mud=0.48, fold=0.7), "tiund_watch": dict(fade=0.10, var=0.8, mud=0.50, fold=0.7)}
# other cloth in a new colour: part -> (sRGB mean, how much of the old pattern stays). Her head-cloth was the brown of hair and read as a smooth cap of it; the hunters' breeches and jerkins were all alike
_K = ((0.43, 0.435, 0.37), 0.8)
DYE = {"islander_woman": {"kerchief": _K, "kertail": _K}, "tiund_lagleader": {"breeks": ((0.265, 0.245, 0.20), 1)}, "tiund_netthrower": {"breeks": ((0.45, 0.405, 0.335), 1), "coat": ((0.440, 0.350, 0.250), 1)}, "tiund_hornman": {"breeks": ((0.335, 0.275, 0.215), 1), "jerkin": ((0.285, 0.175, 0.115), 1)},
       "tiund_thrownetter": {"jerkin": ((0.185, 0.17, 0.155), 1)}, "tiund_watch": {"jerkin": ((0.355, 0.265, 0.18), 1), "coat": ((0.355, 0.360, 0.325), 1)}}
# a second man of the same kind in the same picture: <id>_outfit_b_BaseColor.png, the other maps are shared. His coat is undyed, greasy and muddier, his hood of brown sheep
SECOND = {"tiund_netthrower": dict(dye={"breeks": ((0.300, 0.265, 0.215), 1), "coat": ((0.545, 0.500, 0.425), 1.25), "hood": ((0.250, 0.195, 0.150), 1), "cape": ((0.255, 0.200, 0.155), 1), "sash": ((0.400, 0.245, 0.170), 1)}, wear=dict(fade=0.24, var=1.25, mud=0.62, fold=0.6), seed=500)}


def noise(p, scale, seed):
    """smooth noise in space, mean 0, spread 1; scale in metres (number or three)"""
    n = 48; g = np.random.default_rng(seed).standard_normal((n, n, n)).astype("f4"); c = (np.asarray(p) / np.asarray(scale) + 1000.37) % n
    return ND.map_coordinates(g, c.T.astype("f4"), order=1, mode="grid-wrap") * 1.55


def cloud(p, s, seed):
    return (noise(p, s, seed) + 0.55 * noise(p, s * 0.47, seed + 1) + 0.3 * noise(p, s * 0.21, seed + 2)) / 1.18


def cloth(cid, bc, orm, q, n, on, pos, fold, S, B, dye=None, wear=None, seed=0):
    from wool import WHO, atlas
    cloud = lambda p, s, k: globals()["cloud"](p, s, k + seed); w = wear or WEAR.get(cid, {}); t, b = atlas(None, q["uv"].astype(float), S); m = t >= 0; x = q["x"].astype(float)
    a = bc[..., :3].astype("f4") / 255; lay = np.full((S, S), -1); lay[m] = q["part"][t[m]]; P = np.zeros((S, S, 3), "f4"); P[m] = np.einsum("nk,nkj->nj", b[m], x[q["F"][t[m]]]); P[on] = pos; isin = lambda *w_: np.isin(lay, [i for i, k in enumerate(n) if k.startswith(w_)])
    for k, (c, keep) in (dye or DYE.get(cid, {})).items():
        r = isin(k) & m
        if r.any():
            o = a[r]; L = o @ np.array([.3, .55, .15]); a[r] = np.clip(np.array(c) * (1 + keep * (L / L.mean() - 1))[:, None], 0, 1)
    woolen = isin(*WHO[cid]["main"]) & m; linen = isin("kerchief", "kertail", "shift", "apron") & m; other = isin("breeks", "sash", "wrap", "cape", "hood", "cloak", "jerkin", "shoe") & m; F = np.zeros((S, S, 2), "f4"); F[on] = fold * w.get("fold", 1.0); lo = 0.5 * (x[:, 0].min() + x[:, 0].max())
    for r, k in ((woolen, 1.0), (linen, 0.55), (other, 0.45)):
        if not r.any():
            continue
        p = P[r]; c = a[r]; v = w.get("var", 1.0) * k; L = (c @ np.array([.3, .55, .15]))[:, None]; big, mid = cloud(p, 0.16, 11), cloud(p, 0.045, 23); fine = noise(p, (0.0028, 0.0028, 0.022), 31) + noise(p, (0.022, 0.014, 0.0028), 37)
        f1, f2 = F[r][:, 0] / 0.0022, F[r][:, 1] / 0.007; f2 = np.minimum(f2, 0.25) if r is woolen else f2; up = ss((p[:, 2] - 1.02) / 0.3)                                            # shoulders and upper arms: sun
        fade = np.clip(w.get("fade", 0.15) * (0.55 + 0.45 * big + 0.55 * up + 0.35 * np.clip(f1, 0, 1.5)), 0, 0.6)[:, None] * k; grey = L * np.array([1.06, 1.0, 0.90]); c = c * (1 - fade) + (grey * 1.16 + 0.018) * fade
        c = c * (1 + v * (0.060 * big + 0.045 * mid + 0.026 * fine))[:, None] * (1 + np.stack([0.018 * big, 0 * big, -0.022 * mid], 1) * v); c = c * (1 + 0.07 * np.clip(f1, -1.6, 1.2) * k + 0.11 * np.clip(f2, -1.8, 0.8) * k)[:, None]
        grease = (0.30 * ss((np.abs(p[:, 0] - lo) - 0.50) / 0.12) * (r is woolen) + 0.16 * ss((0.16 - np.abs(p[:, 2] - 0.80)) / 0.14) * ss((-p[:, 1] - 0.02) / 0.08)) * (0.7 + 0.5 * mid); c = c * (1 - np.clip(grease, 0, 0.5)[:, None] * np.array([0.72, 0.85, 1.0]))
        top = w.get("mud", 0.0)
        if top:
            z, edge = p[:, 2] - 0.095, cloud(p, 0.05, 41); hi = 1.35 * top * (0.62 + 0.25 * cloud(p * [1, 1, 0.3], 0.07, 47) + 0.3 * ss((p[:, 1] + 0.02) / 0.16)); cake = ss((0.055 + 0.035 * edge - z) / 0.045); dust = np.clip(ss((hi - z) / np.maximum(hi, 0.02)) * (0.66 + 0.30 * edge + 0.16 * big) * 1.15, 0, 0.95)
            dots = ss((noise(p, 0.0065, 53) + 0.55 * edge - 1.55) / 0.35) * ss((hi * 1.35 - z) / (hi * 0.7 + 0.01)); dry = MUD * np.array([1.62, 1.60, 1.55]); mk = np.clip(np.maximum(dust * 0.92, dots * 0.70), 0, 1)[:, None]; c = c * (1 - mk) + (dry * (1 + 0.10 * mid)[:, None]) * mk; wet = (cake * 0.90)[:, None]; c = c * (1 - wet) + MUD * (1 + 0.16 * edge)[:, None] * wet
            orm[..., 1][r] = np.clip(orm[..., 1][r] * (1 - 0.20 * cake), 0, 255).astype(np.uint8)
        a[r] = c; ao = np.clip(1 + 0.20 * np.clip(f1, -2, 0) + 0.24 * np.clip(f2, -2, 0), 0.45, 1); orm[..., 0][r] = (orm[..., 0][r] * ao).astype(np.uint8)
    i = ND.distance_transform_edt(~m, return_indices=True, return_distances=True); k = (i[0] > 0) & (i[0] < 7); a[k] = a[i[1][0][k], i[1][1][k]]; bc[..., :3] = np.clip(a * 255, 0, 255).round().astype(np.uint8); return bc, orm


# red: wind-burnt cheeks, nose, ears; tan: what the collar does not cover; frec: freckles; sal: sallow or grey between; cap: fine broken veins; lips: how chapped; sun: the brow under a hood or cloth stays paler
SKIN = {"tiund_lagleader": dict(red=0.55, tan=0.10, frec=0.0, sal=0.5, cap=0.7), "tiund_netthrower": dict(red=0.85, tan=0.02, frec=0.55, sal=0.2, cap=0.5), "tiund_thrownetter": dict(red=0.45, tan=0.20, frec=0.0, sal=0.5, cap=0.3),
        "tiund_hornman": dict(red=0.72, tan=0.07, frec=0.0, sal=0.7, cap=0.9), "tiund_smokeman": dict(red=0.35, tan=0.16, frec=0.0, sal=0.9, cap=0.3), "tiund_watch": dict(red=0.75, tan=0.0, frec=0.7, sal=0.1, cap=0.3),
        "islander_woman": dict(red=0.8, tan=0.06, frec=0.8, sal=0.3, cap=0.5), "islander_gaelwoman": dict(red=0.60, tan=0.12, frec=0.15, sal=0.4, cap=0.3), "islander_oldman": dict(red=0.7, tan=0.10, frec=0.0, sal=0.6, cap=1.0)}


# how much shorn beard shows on cheek, jaw and throat
STUBBLE = {"tiund_lagleader": 0.55, "tiund_netthrower": 0.45, "tiund_thrownetter": 0.95, "tiund_hornman": 0.55, "tiund_smokeman": 0.8, "tiund_watch": 0.22}


def skin(cid, a, P):
    """a: BaseColor of the head map (S, S, 3), uint8. Weather, as people have it who are out all day: patches with a broken edge, never a soft round blush."""
    from wool import atlas
    w = SKIN[cid]; S = a.shape[0]; b, e = P["body"], P["eyes"]; k = b["mi"] == 0; x = b["x"].astype(float); F = b["F"][k]; t, c = atlas(None, b["uv"][k].astype(float), S); m = t >= 0; p = np.einsum("nk,nkj->nj", c[m], x[F[t[m]]]); ball = e["x"][np.unique(e["F"][e["mi"] == 0])].astype(float)
    ey = [np.r_[0.5 * (g[:, 0].min() + g[:, 0].max()), g[:, 1].min(), 0.5 * (g[:, 2].min() + g[:, 2].max())] for g in (ball[ball[:, 0] > np.median(ball[:, 0])], ball[ball[:, 0] <= np.median(ball[:, 0])])]; mid = 0.5 * (ey[0] + ey[1]); half = 0.5 * np.linalg.norm(ey[0] - ey[1])
    v = x[np.unique(F)]; n = v[(np.abs(v[:, 0] - mid[0]) < 0.012) & (v[:, 2] < mid[2] - 0.018) & (v[:, 2] > mid[2] - 0.055)]; tip = n[np.argmin(n[:, 1])]; q = v[(np.abs(v[:, 0] - mid[0]) < 0.02) & (v[:, 2] < tip[2] - 0.055)]; chin = tip + [0, 0.012, -0.062]
    G = lambda cen, r: np.exp(-(((p - cen) / np.asarray(r)) ** 2).sum(1)); big, sml, tiny = cloud(p, 0.030, 61), cloud(p, 0.009, 67), noise(p, 0.0028, 71); face = ss((mid[1] + 0.075 - p[:, 1]) / 0.03) * ss((p[:, 2] - (chin[2] - 0.03)) / 0.02)
    ch = sum(G(y + [s * 0.010, 0.006, -0.036], (0.019, 0.05, 0.016)) + 0.55 * G(y + [s * 0.021, 0.02, -0.022], (0.016, 0.05, 0.014)) for y, s in zip(ey, (1, -1))); no = G(tip, (0.011, 0.016, 0.011)) + 0.55 * G(tip + [0, 0.008, 0.018], (0.009, 0.03, 0.016)); ear = ss((np.abs(p[:, 0] - mid[0]) - 2.15 * half) / 0.008) * ss((p[:, 1] - mid[1] - 0.05) / 0.02) * ss((p[:, 2] - tip[2] + 0.03) / 0.02)
    r = np.clip(0.85 * ch + 0.80 * no + 0.45 * ear + 0.35 * G(chin, (0.014, 0.03, 0.012)) + 0.10 * face, 0, 1.3) * np.clip(0.80 + 0.34 * big + 0.26 * sml, 0.12, 1.5); vein = np.clip(1 - np.abs(noise(p, 0.0048, 79) + 0.5 * noise(p, 0.0021, 83)) / 0.16, 0, 1) * np.clip(ch + no, 0, 1) * ss((sml + 0.2) / 0.8) * w["cap"]
    A = a[m].astype("f4") / 255; A = A * (1 - w["tan"] * np.array([0.72, 0.95, 1.12]) * (0.35 + 0.65 * face)[:, None]); A = A * (1 - w["red"] * r[:, None] * np.array([0.045, 0.175, 0.150])); A = A * (1 - 0.5 * vein[:, None] * np.array([0.04, 0.17, 0.14]))
    br = G(mid + [0, 0, 0.045], (0.06, 0.06, 0.024)) + sum(0.8 * G(y + [s * 0.004, 0.02, -0.075], (0.02, 0.05, 0.02)) for y, s in zip(ey, (1, -1))); A = A * (1 - w["sal"] * (br * (0.75 + 0.35 * big))[:, None] * np.array([0.020, 0.018, 0.055])); ring = sum(G(y + [0, 0, -0.015], (0.017, 0.03, 0.006)) for y in ey); A = A * (1 - (0.35 + 0.5 * w["sal"]) * ring[:, None] * np.array([0.07, 0.10, 0.06]))
    A = A * (1 + 0.016 * big + 0.018 * sml + 0.012 * tiny)[:, None] * np.stack([1 + 0 * big, 1 - 0.012 * sml, 1 - 0.006 * big - 0.010 * sml], 1)
    if w["frec"]:
        f = ss((noise(p, 0.0015, 89) + 0.35 * sml - 1.35) / 0.5) * np.clip(1.15 * ch + 1.2 * no + 0.45 * br + 0.22, 0, 1) * face; A = A * (1 - w["frec"] * f[:, None] * np.array([0.10, 0.17, 0.22]))
    li = np.zeros(len(x), bool); inner = np.unique(b["F"][b["mi"] == 2])
    if len(inner):
        from scipy.spatial import cKDTree
        d = cKDTree(x[inner]).query(p)[0]; l = ss((0.0060 - d) / 0.003) * face; L = (A @ np.array([.3, .55, .15]))[:, None]; A = A * (1 - 0.38 * l[:, None]) + (L * np.array([1.22, 0.94, 0.87])) * 0.38 * l[:, None]; A = A * (1 + 0.04 * l * noise(p, 0.0016, 97))[:, None]
        mc = x[inner].mean(0); A = A * (1 - 0.20 * (G([mc[0], mc[1], mc[2] - 0.0135], (0.015, 0.03, 0.0048)) * (1 - l))[:, None] * np.array([0.85, 1.0, 1.0]))          # under the lower lip
        if STUBBLE.get(cid):
            jaw = ss((tip[2] - 0.006 + 0.25 * np.maximum(np.abs(p[:, 0] - mid[0]) - 0.03, 0) + 0.004 * sml - p[:, 2]) / 0.016) * ss((p[:, 2] - chin[2] + 0.055 + 0.01 * big) / 0.03) * ss((mid[1] + 0.085 - p[:, 1]) / 0.03) * (1 - l) * (1 - 0.8 * G(tip + [0, 0.004, -0.008], (0.011, 0.03, 0.007))); dot = ss((noise(p, 0.00075, 101) + 0.25 * sml - 0.15) / 0.9); A = A * (1 - STUBBLE[cid] * (jaw * (0.13 + 0.30 * dot))[:, None] * np.array([1.0, 0.93, 0.80]))
    A = A * (1 - sum(0.24 * G(y + [0, 0, 0.0115], (0.017, 0.03, 0.0052)) + 0.16 * G(y + [-s * 0.016, 0.004, 0.006], (0.007, 0.03, 0.010)) for y, s in zip(ey, (1, -1)))[:, None] * np.array([0.85, 1.0, 1.05]))          # the hollow between brow and lid, and beside the root of the nose
    A = A * (1 - w["red"] * 0.25 * np.clip(G(tip, (0.010, 0.016, 0.010)) + 0.6 * ch, 0, 1)[:, None] * np.clip(0.75 + 0.3 * sml, 0.2, 1.3)[:, None] * np.array([0.02, 0.13, 0.11]))
    out = a.copy(); out[m] = np.clip(A * 255, 0, 255).round().astype(np.uint8); return out

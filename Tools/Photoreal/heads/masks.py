"""Region masks of the face in the canonical frame (MakeHuman reference head, metres) and small colour helpers."""
import json
import numpy as np, common as K, geo as G, person as PP, tx as X_
lin = lambda x: np.where(np.asarray(x) <= .04045, np.asarray(x) / 12.92, ((np.maximum(np.asarray(x), 0) + .055) / 1.055) ** 2.4)
srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
CN = K.CACHE + "/canon/"; EY = 1.6625
sm = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


class Maps:
    """Canonical position and normal of every texel at the working size."""
    def __init__(s, SZ):
        s.SZ, s.px = SZ, 8000 * SZ / 4096; M = np.load(CN + "mask.npy"); k = M.shape[0] // SZ; s.k = k
        pn = np.load(CN + "canon_pn.npz"); P = np.zeros(M.shape + (3,), "f4"); P[M] = pn["P"]; s.P = P[::k, ::k].copy(); P[M] = pn["N"]; s.N = P[::k, ::k].copy(); s.M = M[::k, ::k]; s.Pf = G.fill(s.P, s.M)
        s.X, s.Y, s.Z = (s.Pf[..., i] for i in range(3)); s.sx = np.abs(s.X)
    def load(s, n):
        a = np.load(CN + n + ".npy", mmap_mode="r"); k = a.shape[0] // s.SZ
        return np.asarray(a).astype("f4") if k <= 1 else np.asarray(a).astype("f4").reshape(s.SZ, k, s.SZ, k, *a.shape[2:]).mean((1, 3))
    def blob(s, c, r, p=1.0): return np.exp(-(((s.Pf - np.array(c, "f4")) / np.array(r, "f4")) ** 2).sum(-1) ** p)
    def two(s, c, r, p=1.0): return s.blob(c, r, p) + s.blob([-c[0], c[1], c[2]], r, p)
    def noise(s, rng, mm, oct=1, warp=0.): return X_.noise(s.SZ, mm / 1000 * s.px, rng, oct, warp=warp)


def browline(sx):
    """middle of the brow (z over |x|, canonical frame), measured on the photographed man"""
    return np.interp(sx, [.006, .014, .020, .030, .042, .048, .054, .060, .066], [1.6708, 1.6715, 1.6730, 1.6740, 1.6742, 1.6728, 1.6700, 1.6668, 1.664])


def beardf(x, y, z):
    """1 where a beard grows (men)"""
    sx = np.abs(x); lipd = np.sqrt((sx / .027) ** 2 + ((z - 1.5945) / np.where(z > 1.5945, .0105, .0098 - .0022 * np.exp(-(sx / .007) ** 2))) ** 2)
    top = np.interp(sx, [0, .012, .022, .030, .042, .056, .066, .072, .08], [1.612, 1.612, 1.609, 1.601, 1.598, 1.606, 1.624, 1.650, 1.665]); m = sm(.004, -.004, z - top) * sm(.96, 1.12, lipd + (y > -.10) * 9)
    neck = 1.512 + .35 * np.clip(y + .095, 0, .1) + .2 * sx; return m * sm(neck - .008, neck + .008, z) * sm(-.047, -.058, y - .10 * np.clip(1.64 - z, 0, .1)) * (1 - earf(x, y, z))


def earf(x, y, z):
    """1 on the ear and its lobe: nothing grows there"""
    sx = np.abs(x); return sm(.0675, .0735, sx) * (np.sqrt(((y + .036 - .10 * (z - 1.65)) / .024) ** 2 + ((z - 1.650) / .036) ** 2) < 1.05)


def hairf(x, y, z, S, soft=1.):
    """hair density of the scalp 0..1. Outline as real people have it: rounded forehead, pointed temple, sideburn in front of the ear, an arch behind it, two soft points at the nape.
    S keys: hl (front line up/down m), recede 0..1, bald 0..1, nape (z of the nape line), peak (widow's peak m), burn (sideburn length m)"""
    sx = np.abs(x); rc = S.get("recede", 0.); sd = np.where(x > 0, 1., -1.) * S.get("hlasym", .0012)
    wob = .0022 * np.sin(x * 210 + 1.) + .0016 * np.sin(x * 480 + z * 390) + .0011 * np.sin(z * 900 + x * 300)
    # signed distance (metres, + inside) to the front line, given as z over |x| on the forehead and y over z at the temple
    zf = np.interp(sx, [0, .012, .026, .040, .050, .058, .064], [1.7400 - S.get("peak", 0), 1.7415, 1.7445 + .006 * rc, 1.7440 + .024 * rc, 1.7360 + .032 * rc, 1.7200 + .030 * rc, 1.700 + .012 * rc]) + S.get("hl", 0) + sd + .012 * rc
    front = (z - zf) * .85
    yt = np.interp(z, [1.655, 1.668, 1.685, 1.700, 1.715, 1.735], [-.066, -.070, -.083, -.082, -.090, -.110]) + .014 * rc * sm(1.67, 1.70, z) - S.get("temple", 0) * sm(1.655, 1.675, z)      # temple edge
    side = np.minimum((y - yt) * .9, z - (1.652 - S.get("burn", .012)))
    f = np.where(y < -.055, np.where(sx > .056, np.maximum(side, np.minimum(front, y - yt + .02)), front), .03)
    # over and behind the ear
    ar = np.interp(y, [-.066, -.050, -.034, -.020, -.010, .000, .012], [1.660, 1.690, 1.694, 1.690, 1.674, 1.640, 1.600]); back = z - ar
    nz = S.get("nape", 1.582) + .012 * np.cos(np.clip(sx / .020, 0, 2.2) * np.pi / 1.1) * .5 + .28 * np.clip(sx - .040, 0, .05); b2 = np.minimum(np.where(y > .012, .03, back), z - nz)
    f = np.where(y > -.058, np.where(y > -.055, b2, np.minimum(f, np.maximum(b2, side))), f); f = f + wob
    d = sm(-.0045 * soft, .0085 * soft, f)
    if rc: d = d * (1 - .55 * rc * sm(.03, .0, front) * (y < -.06) * sm(1.72, 1.735, z))
    if S.get("bald"): d = d * (1 - S["bald"] * sm(1.722, 1.752, z + .25 * np.clip(-(y + .03), -.2, .2) * .4 + wob * 2) * sm(.075, .035, y))
    return d * (1 - earf(x, y, z))


def lipmask(mp):
    g = json.load(open(K.BASE + "/groups.json"))["lips"]; f = PP.F[PP.ISL == 1]; m = np.zeros(PP.N); m[[i for i in g if i < PP.N]] = 1; t, u, tid, bw = G.uv_raster(f, PP.UV[PP.ISL == 1], 2048); o = G.interp(m[:, None], t, tid, bw)[..., 0]; o = X_.blur(o, 3.)
    import torch, torch.nn.functional as F
    q = X_.T(o)[None, None]; o = X_.N(F.interpolate(q, size=(mp.SZ, mp.SZ), mode="bilinear", align_corners=False)[0, 0]); return np.clip(sm(.35, .75, o), 0, 1).astype("f4")


def regions(mp):
    """named soft masks used by the skin painter"""
    X, Y, Z, sx = mp.X, mp.Y, mp.Z, mp.sx; o = {}
    r = np.sqrt(((sx - .0325) / .0165) ** 2 + ((Z - EY) / .0095) ** 2) + np.where(Y > -.10, 9, 0); o["eyer"] = r; o["lid"] = sm(1.75, 1.05, r); o["lips"] = lipmask(mp)
    o["nose"] = np.clip(mp.blob((0, -.168, 1.623), (.017, .022, .013)) + mp.blob((0, -.160, 1.64), (.009, .02, .02)) * .6, 0, 1); o["alar"] = np.clip(mp.two((.0155, -.150, 1.618), (.007, .012, .008)), 0, 1)
    o["cheek"] = np.clip(mp.two((.047, -.125, 1.632), (.020, .034, .020)), 0, 1); o["ear"] = X_.blur(earf(X, Y, Z).astype("f4"), .002 * mp.px); o["fore"] = mp.blob((0, -.13, 1.712), (.055, .05, .022)); o["beard"] = beardf(X, Y, Z)
    b = Z - browline(sx); o["brow"] = sm(.0115, .0075, b) * sm(-.0088, -.0062, b) * sm(.002, .006, sx) * sm(.066, .060, sx) * (Y < -.07); o["front"] = sm(-.03, -.075, Y) * sm(1.545, 1.57, Z); o["under"] = sm(1.556, 1.535, Z + .25 * (Y + .10))
    o["nostril"] = np.clip(mp.two((.0085, -.150, 1.6125), (.0052, .008, .0045), 2), 0, 1) * (mp.N[..., 2] < .2); return {k: np.asarray(v, "f4") for k, v in o.items()}

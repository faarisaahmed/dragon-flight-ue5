"""Hair card atlas rasterised from strands. 16 columns x 2 rows; root at the top of every cell.
venv python atlas.py -> _cache/heads/atlas.npz (alpha, id, root, depth, across) + shared maps in parts/textures/hair_atlas_*.png; colour() tints it per person."""
import numpy as np, common as K
from numba import njit
from PIL import Image
CW, CH, NC = 256, 1024, 16; SS = 2
R16 = lambda a, b: range(a, b)
KIND = {"dense": (0, R16(0, 5)), "medium": (0, R16(5, 8)), "wisp": (0, R16(8, 10)), "rope": (0, R16(10, 13)), "solid": (0, R16(13, 14)), "fine": (0, R16(14, 16)), "beard": (1, R16(0, 5)), "beardmed": (1, R16(5, 8)), "beardwisp": (1, R16(8, 10)), "finebeard": (1, R16(10, 12)), "brow": (1, R16(12, 14)), "lash": (1, R16(14, 16))}
# kind: hairs, width mm, length mm, thickness mm, locks, pull of the locks, wave mm, waves, stray mm, end of the hairs (share of the cell), start
SPEC = {"dense": (300, 14, 80, .078, 8, .50, .55, 1.6, .75, (.62, 1), (0, .10)), "medium": (120, 12, 80, .078, 6, .55, .8, 1.7, 1.1, (.5, 1), (0, .12)), "wisp": (30, 10, 80, .080, 4, .55, 1.1, 1.5, 1.6, (.45, 1), (0, .10)), "rope": (330, 14, 80, .080, 1, .0, .35, 1.2, .45, (1, 1), (0, 0)), "solid": (900, 14, 80, .085, 1, .0, .2, 1, .3, (1, 1), (0, 0)), "fine": (5, 4, 60, .060, 2, .3, .5, 1.4, .8, (.5, 1), (0, .12)),
        "beard": (190, 11, 55, .095, 7, .45, .75, 2.4, 1.0, (.50, 1), (0, .22)), "beardmed": (80, 10, 55, .095, 6, .45, 1.0, 2.4, 1.3, (.45, 1), (0, .26)), "beardwisp": (20, 9, 50, .095, 4, .4, 1.3, 2.3, 1.7, (.4, 1), (0, .1)), "finebeard": (9, 5, 14, .085, 4, .15, .25, .8, .5, (.4, 1), (0, .35)), "brow": (6, 2.2, 10, .068, 3, .15, .14, .5, .20, (.5, 1), (0, .35)), "lash": (2, 1.0, 8, .075, 1, .35, .03, .4, .10, (.75, 1), (0, .02))}
LEN = {k: v[2] / 1000 for k, v in SPEC.items()}


@njit(cache=True)
def paint(X, W, beg, end, dep, idv, al, ID, DP, AC, H, WI):
    for s in range(X.shape[0]):
        n = int(end[s] * (H - 1))
        for y in range(int(beg[s] * (H - 1)), n):
            c, w = X[s, y], W[s, y]; a, b = int(np.floor(c - w / 2)), int(np.floor(c + w / 2))
            for x in range(max(a, 0), min(b, WI - 1) + 1):
                cov = min(x + 1, c + w / 2) - max(x, c - w / 2)
                if cov <= 0: continue
                cov = min(1., cov)
                if cov > .5 and dep[s] > DP[y, x]: DP[y, x] = dep[s]; ID[y, x] = idv[s]; AC[y, x] = min(1., max(-1., (x + .5 - c) / (w / 2 + 1e-6)))
                al[y, x] = max(al[y, x], cov)


def cell(rng, n, w_mm, len_mm, th_mm, locks, conv, wave, wn, stray, endr, start):
    """one strip w_mm wide and len_mm long: every hair wanders on its own, locks draw together towards pointed tips"""
    H, WI = CH * SS, CW * SS; t = np.linspace(0, 1, H)[None]; mm = WI / w_mm; W2 = w_mm / 2; x0 = rng.uniform(-.93, .93, n)[:, None] * W2; edge = np.sort(rng.uniform(-1, 1, locks - 1)) * W2 if locks > 1 else np.zeros(0); k = np.searchsorted(edge, x0[:, 0]); lo, hi = np.r_[-W2, edge], np.r_[edge, W2]; cc = ((lo + hi) / 2 + rng.normal(0, .06, locks) * w_mm)[k][:, None]; hw = np.maximum((hi - lo) / 2, w_mm * .03)[k][:, None]
    x = x0 + (cc - x0) * conv * t ** 1.6 * rng.uniform(.5, 1.15, (n, 1)); ph = rng.uniform(0, 6.3, locks)[k][:, None]; f = wn * rng.uniform(.6, 1.3, locks)[k][:, None]; x = x + wave * .55 * rng.uniform(.4, 1.2, locks)[k][:, None] * (np.sin(6.28 * f * t + ph) - np.sin(ph)) * sm(0, .5, t)
    for q, a in ((.8, .8), (1.9, .42), (4.3, .16)): p = rng.uniform(0, 6.3, (n, 1)); x = x + stray * a * rng.normal(0, .55, (n, 1)) * (np.sin(6.28 * q * rng.uniform(.6, 1.4, (n, 1)) * t + p) - np.sin(p)) * sm(0, .35, t) ** .8
    far = rng.random((n, 1)) < .07; x = x + far * rng.normal(0, stray * 1.6, (n, 1)) * t ** 1.4; x = np.clip(x, -W2 * .985, W2 * .985); le = rng.uniform(endr[0], endr[1], locks)[k]; r = np.abs(x0 - cc)[:, 0] / hw[:, 0]; end = np.clip(le - .28 * r * (le - endr[0] + .05) * rng.uniform(.3, 1.5, n) - np.where(rng.random(n) < .25, rng.uniform(0, .3, n), 0) * (endr[0] < 1), .12, .995); end = np.where(endr[0] >= 1, .9999, end); beg = rng.uniform(start[0], start[1], n); end = np.maximum(end, np.minimum(beg + .3, .995))
    w = th_mm * mm * rng.uniform(.65, 1.3, (n, 1)) * (np.clip(1.1 - .95 * (t / end[:, None]) ** 3, .16, 1) if endr[0] < 1 else np.ones_like(t)); al, ID, AC = np.zeros((H, WI)), np.zeros((H, WI)), np.zeros((H, WI)); DP = np.full((H, WI), -1.); dep = rng.random(n); paint((x + W2) * mm, w.astype("f8") * np.ones((n, H)), beg, end, dep, rng.random(n), al, ID, DP, AC, H, WI)
    m = al > .5; r = lambda a: np.asarray(Image.fromarray(a.astype("f4")).resize((CW, CH), Image.BOX)); wg = r(m.astype("f4")); f = lambda a: r(np.where(m, a, 0)) / np.maximum(wg, 1e-3); return r(al), f(ID), f(np.maximum(DP, 0)), f(AC)


sm = K.smooth


def build():
    rng = np.random.default_rng(11); A = np.zeros((2 * CH, NC * CW, 4), "f4")     # alpha, id, depth, across
    for k, (r, cs) in KIND.items():
        for c in cs: a, i, d, ac = cell(rng, *SPEC[k]); A[r * CH:(r + 1) * CH, c * CW:(c + 1) * CW] = np.stack([np.ones_like(a) if k == "solid" else a, i, d, ac], -1)
    from scipy.ndimage import distance_transform_edt
    e = A[..., 0] < .25; j = distance_transform_edt(e, return_distances=False, return_indices=True)
    for q in (1, 2): A[..., q] = A[..., q][tuple(j)]
    root = np.tile(np.linspace(0, 1, CH)[:, None], (2, NC * CW)).astype("f4"); np.savez_compressed(K.CACHE + "/atlas.npz", A=A.astype("f2"), root=root)
    s8 = lambda x: (np.clip(x, 0, 1) * 255).astype("u1"); Image.fromarray(s8(np.stack([A[..., 0], A[..., 1], root, A[..., 2]], -1)[..., [1, 2, 3, 0]])).save(K.TEX + "/hair_atlas_IdRootDepthAlpha.png")
    N = np.stack([A[..., 3] * .75, np.zeros_like(root), np.sqrt(1 - (A[..., 3] * .75) ** 2)], -1); N[e] = (0, 0, 1); Image.fromarray(s8(N * .5 + .5)).save(K.TEX + "/hair_atlas_Normal.png"); print("atlas", {k: round(float(A[r * CH:r * CH + CH // 3, cs[0] * CW:(cs[-1] + 1) * CW, 0].mean()), 2) for k, (r, cs) in KIND.items()})


def colour(cid, S, name="hair", tone=None, grey=None):
    """per-person colour map (RGBA) of the shared atlas"""
    lin = lambda x: np.where(np.asarray(x, "f4") <= .04045, np.asarray(x, "f4") / 12.92, ((np.asarray(x, "f4") + .055) / 1.055) ** 2.4); srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
    D = np.load(K.CACHE + "/atlas.npz"); A = D["A"].astype("f4"); r = D["root"]; h = lin(tone or S["hair"]); g = S.get("grey", 0) if grey is None else grey; i = A[..., 1]; j = (i * 7.31) % 1; k = (i * 3.77 + .31) % 1
    c = h[None, None] * np.exp((j[..., None] - .5) * .95) * (1 + (k[..., None] - .5) * np.array([.16, 0, -.14])); w = np.array([.68, .625, .535]) * (.72 + .45 * j[..., None]) * (1 if g > .7 else .62); gm = K.smooth(g + .04, g - .04, k)[..., None] if g > 0 else np.zeros(k.shape + (1,)); c = c * (1 - gm) + w * gm
    bl = S.get("bleach", .35); c = c * (1 + bl * r[..., None] ** 1.5 * np.array([1.0, .85, .6])) * (.72 + .28 * K.smooth(0, .22, r))[..., None] * (.70 + .30 * A[..., 2:3])          # sun-bleached tips, dark roots, depth shade
    cl = np.random.default_rng(3).uniform(.92, 1.07, (2, NC)); ct = np.random.default_rng(4).normal(0, .020, (2, NC)); f = np.kron(cl, np.ones((CH, CW)))[..., None]; t_ = np.kron(ct, np.ones((CH, CW)))[..., None]; c = c * min(1.75, .46 / float(h @ np.array([.3, .59, .11]) + .02)) * f * (1 + t_ * np.array([1, 0, -1.2]))          # every card strip a little different
    o = np.dstack([srgb(np.clip(c, 0, .85)), np.clip(A[..., 0] * 1.35, 0, 1)]); p = K.TEX + f"/{cid}_{name}_BaseColor.png"; im = Image.fromarray((np.clip(o, 0, 1) * 255).astype("u1")); im = im.resize((2048, 1024), Image.BOX) if name in ("brows", "lashes") else im; im.save(p); return p


if __name__ == "__main__":
    build(); Image.fromarray((np.load(K.CACHE + "/atlas.npz")["A"][..., 0].astype("f4") * 255).clip(0, 255).astype("u1")).resize((2048, 1024)).save(K.CACHE + "/atlas.png")

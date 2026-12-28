"""Hair card atlas rasterised from strands. 16 columns x 2 rows; root at the top of every cell.
venv python atlas.py -> _cache/heads/atlas.npz (alpha, id, root, depth, across) + shared maps in parts/textures/hair_atlas_*.png; colour() tints it per person."""
import numpy as np, common as K
from numba import njit
from PIL import Image
CW, CH, NC = 256, 1024, 16; SS = 2
# row 0: 0-5 dense head hair, 6-9 medium, 10-13 wavy, 14-15 wisps;  row 1: 0-4 beard dense curly, 5-7 beard medium, 8-9 beard wisps, 10-12 brow, 13-14 lash, 15 short tuft
KIND = {"dense": (0, range(0, 6)), "medium": (0, range(6, 10)), "wavy": (0, range(10, 14)), "wisp": (0, range(14, 16)), "beard": (1, range(0, 5)), "beardmed": (1, range(5, 8)), "beardwisp": (1, range(8, 10)), "brow": (1, range(10, 13)), "lash": (1, range(13, 15)), "tuft": (1, range(15, 16))}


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


def cell(rng, n, w_mm, len_mm, th_mm, clump, wave, wn, fray, endr, spread=.9, start=(0, .06)):
    """one strip of a card w_mm wide and len_mm long, painted at SS x size"""
    H, WI = CH * SS, CW * SS; t = np.linspace(0, 1, H)[None]; mm = WI / w_mm; x0 = rng.uniform(.5 - spread / 2, .5 + spread / 2, n)[:, None]
    nc = max(1, int(n / 9)); cc = rng.uniform(.5 - spread * .42, .5 + spread * .42, nc); k = np.abs(x0 - cc[None]).argmin(1); g = cc[k][:, None]; pull = clump * t ** .9 * rng.uniform(.6, 1.05, (n, 1)); x = x0 + (g - x0) * pull
    ph = rng.uniform(0, 6.3, (nc, 1))[k]; fr = wn * rng.uniform(.8, 1.2, (nc, 1))[k]; amp = wave * rng.uniform(.6, 1.2, (nc, 1))[k]; x = x + amp * np.sin(2 * np.pi * fr * t + ph) * t ** .6 - amp * np.sin(ph) * 0
    for q in (1.7, 3.9): x = x + fray * rng.normal(0, 1, (n, 1)) * np.sin(2 * np.pi * q * t * rng.uniform(.7, 1.3, (n, 1)) + rng.uniform(0, 6.3, (n, 1))) * t ** 1.2 / q
    x = x + fray * .6 * rng.normal(0, 1, (n, 1)) * t ** 2; x = .5 + (x - .5) * min(1, .47 / np.abs(x - .5).max()); end = np.clip(rng.uniform(endr[0], endr[1], n), 0, .995)
    beg = rng.uniform(start[0], start[1], n); end = np.maximum(end, np.minimum(beg + .3, .995)); w = th_mm * mm * rng.uniform(.75, 1.25, (n, 1)) * np.clip(1.1 - .9 * (t / end[:, None]) ** 3, .12, 1); al, ID, AC = np.zeros((H, WI)), np.zeros((H, WI)), np.zeros((H, WI)); DP = np.full((H, WI), -1.)
    dep = rng.random(n); paint((x * WI).astype("f8"), w.astype("f8"), beg, end, dep, rng.random(n), al, ID, DP, AC, H, WI)
    from PIL import Image as I
    m = al > .5; r = lambda a: np.asarray(I.fromarray(a.astype("f4")).resize((CW, CH), I.BOX)); wgt = r(m.astype("f4")); f = lambda a: r(np.where(m, a, 0)) / np.maximum(wgt, 1e-3); return r(al), f(ID), f(np.maximum(DP, 0)), f(AC), wgt


def build():
    rng = np.random.default_rng(7); A = np.zeros((2 * CH, NC * CW, 4), "f4")     # alpha, id, depth, across
    spec = [[(54, 7, 70, .046, .20, .035, .9, .10, (.75, 1))] * 6 + [(26, 7, 70, .046, .25, .05, 1.0, .13, (.6, 1))] * 4 + [(40, 7, 80, .046, .32, .11, 1.4, .10, (.6, 1))] * 4 + [(6, 7, 70, .050, .2, .12, 1.1, .16, (.5, 1))] * 2,
            [(46, 7, 50, .056, .22, .055, 1.7, .15, (.6, 1), .9, (0, .26))] * 5 + [(24, 7, 50, .056, .20, .07, 1.6, .18, (.5, 1), .9, (0, .34))] * 3 + [(7, 7, 45, .058, .1, .14, 2.0, .18, (.4, 1))] * 2 + [(9, 2.6, 10, .062, .22, .03, .5, .10, (.5, 1), .9, (0, .25))] * 3 + [(4, 1.8, 9, .072, .25, .02, .5, .05, (.7, 1))] * 2 + [(17, 7, 12, .056, .06, .04, .7, .10, (.45, 1), .9, (0, .55))]]
    for r in (0, 1):
        for c, s in enumerate(spec[r]): a, i, d, ac, w = cell(rng, *s); A[r * CH:(r + 1) * CH, c * CW:(c + 1) * CW] = np.stack([a, i, d, ac], -1)
    from scipy.ndimage import distance_transform_edt
    e = A[..., 0] < .25; j = distance_transform_edt(e, return_distances=False, return_indices=True)
    for q in (1, 2): A[..., q] = A[..., q][tuple(j)]
    root = np.tile(np.linspace(0, 1, CH)[:, None], (2, NC * CW)).astype("f4"); np.savez_compressed(K.CACHE + "/atlas.npz", A=A.astype("f2"), root=root)
    s8 = lambda x: (np.clip(x, 0, 1) * 255).astype("u1"); Image.fromarray(s8(np.stack([A[..., 0], A[..., 1], root, A[..., 2]], -1)[..., [1, 2, 3, 0]])).save(K.TEX + "/hair_atlas_IdRootDepthAlpha.png")
    N = np.stack([A[..., 3] * .75, np.zeros_like(root), np.sqrt(1 - (A[..., 3] * .75) ** 2)], -1); N[e] = (0, 0, 1); Image.fromarray(s8(N * .5 + .5)).save(K.TEX + "/hair_atlas_Normal.png"); print("atlas", A.shape, "coverage per cell", [round(float(A[r * CH:r * CH + CH // 2, c * CW:(c + 1) * CW, 0].mean()), 2) for r in (0, 1) for c in range(NC)])


def colour(cid, S, name="hair", tone=None, grey=None):
    """per-person colour map (RGBA) of the shared atlas"""
    lin = lambda x: np.where(np.asarray(x, "f4") <= .04045, np.asarray(x, "f4") / 12.92, ((np.asarray(x, "f4") + .055) / 1.055) ** 2.4); srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
    D = np.load(K.CACHE + "/atlas.npz"); A = D["A"].astype("f4"); r = D["root"]; h = lin(tone or S["hair"]); g = S.get("grey", 0) if grey is None else grey; i = A[..., 1]; j = (i * 7.31) % 1; k = (i * 3.77 + .31) % 1
    c = h[None, None] * np.exp((j[..., None] - .5) * .75) * (1 + (k[..., None] - .5) * np.array([.16, 0, -.14])); w = np.array([.68, .625, .535]) * (.72 + .45 * j[..., None]) * (1 if g > .7 else .62); gm = K.smooth(g + .04, g - .04, k)[..., None] if g > 0 else np.zeros(k.shape + (1,)); c = c * (1 - gm) + w * gm
    bl = S.get("bleach", .35); c = c * (1 + bl * r[..., None] ** 1.5 * np.array([1.0, .85, .6])) * (.72 + .28 * K.smooth(0, .22, r))[..., None] * (.70 + .30 * A[..., 2:3])          # sun-bleached tips, dark roots, depth shade
    cl = np.random.default_rng(3).uniform(.72, 1.18, (2, NC)); ct = np.random.default_rng(4).normal(0, .06, (2, NC)); f = np.kron(cl, np.ones((CH, CW)))[..., None]; t_ = np.kron(ct, np.ones((CH, CW)))[..., None]; c = c * S.get("hairgain", 1.75) * f * (1 + t_ * np.array([1, 0, -1.2]))          # every card strip a little different
    o = np.dstack([srgb(np.clip(c, 0, .85)), np.clip(A[..., 0] * 1.25, 0, 1)]); p = K.TEX + f"/{cid}_{name}_BaseColor.png"; im = Image.fromarray((np.clip(o, 0, 1) * 255).astype("u1")); im = im.resize((2048, 1024), Image.BOX) if name in ("brows", "lashes") else im; im.save(p); return p


if __name__ == "__main__":
    build(); Image.fromarray((np.load(K.CACHE + "/atlas.npz")["A"][..., 0].astype("f4") * 255).clip(0, 255).astype("u1")).resize((2048, 1024)).save(K.CACHE + "/atlas.png")

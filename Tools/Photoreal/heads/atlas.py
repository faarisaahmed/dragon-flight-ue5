"""Hair card atlas rasterised from strands. 16 columns x 2 rows; root at the top of every cell.
venv python atlas.py -> _cache/heads/atlas.npz (alpha, id, root, depth, across) + shared maps in parts/textures/hair_atlas_*.png; colour() tints it per person."""
import numpy as np, common as K
from numba import njit
from PIL import Image
CW, CH, NC = 256, 1024, 16; SS = 2
R16 = lambda a, b: range(a, b)
KIND = {"dense": (0, R16(0, 4)), "short": (0, R16(4, 6)), "medium": (0, R16(6, 8)), "wisp": (0, R16(8, 10)), "rope": (0, R16(10, 13)), "solid": (0, R16(13, 14)), "fine": (0, R16(14, 16)), "beard": (1, R16(0, 3)), "beardshort": (1, R16(3, 6)), "beardmed": (1, R16(6, 8)), "beardwisp": (1, R16(8, 10)), "finebeard": (1, R16(10, 12)), "brow": (1, R16(12, 14)), "lash": (1, R16(14, 16))}
# kind: hairs, width mm, length mm, thickness mm, locks, pull of the locks, wave mm, waves, stray mm, end of the hairs (share of the cell), start, crowding towards the middle (0 even .. 1 strongly)
# no strip is solid from edge to edge, and hairs begin and end one by one: strips fray at every side, so that where one lies on the next no border shows
SPEC = {"dense": (190, 10, 80, .078, 5, .30, .50, 1.5, 1.0, (.50, 1), (0, .20), .75), "medium": (85, 8, 80, .078, 4, .40, .8, 1.6, 1.3, (.42, 1), (0, .25), .8), "wisp": (22, 8, 80, .078, 3, .45, 1.1, 1.5, 1.6, (.40, 1), (0, .12), .6), "rope": (200, 9, 80, .080, 1, .0, .35, 1.2, .6, (1, 1), (0, 0), .45), "solid": (900, 14, 80, .085, 1, .0, .2, 1, .3, (1, 1), (0, 0), 0), "fine": (3, 4, 60, .062, 2, .2, .6, 1.4, 1.0, (.45, 1), (0, .12), 0),
        "beard": (95, 8, 50, .098, 6, .28, .7, 2.0, 1.5, (.40, 1), (0, .28), .7), "beardshort": (30, 8, 16, .092, 5, .12, .35, .8, 1.3, (.28, 1), (0, .60), .30), "short": (72, 8, 30, .080, 5, .18, .40, .9, 1.2, (.30, 1), (0, .45), .45), "beardmed": (42, 8, 50, .098, 5, .30, .9, 2.2, 1.8, (.35, 1), (0, .30), .6), "beardwisp": (12, 8, 50, .095, 4, .3, 1.2, 2.2, 2.0, (.35, 1), (0, .1), .3), "finebeard": (8, 5, 14, .085, 4, .15, .30, .8, .8, (.35, 1), (0, .35), .2), "brow": (5, 2.2, 10, .062, 3, .15, .14, .5, .25, (.45, 1), (0, .35), 0), "lash": (2, 1.0, 8, .070, 1, .35, .03, .4, .10, (.75, 1), (0, .02), 0)}
LEN = {k: v[2] / 1000 for k, v in SPEC.items()}; GAIN = {"hair": 1.35, "beard": 1.35, "brows": 1.0, "lashes": 1.0}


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


def cell(rng, n, w_mm, len_mm, th_mm, locks, conv, wave, wn, stray, endr, start, crowd):
    """one strip w_mm wide and len_mm long: every hair wanders on its own, locks draw together towards pointed tips"""
    H, WI = CH * SS, CW * SS; t = np.linspace(0, 1, H)[None]; mm = WI / w_mm; W2 = w_mm / 2; r_ = rng.uniform(-1, 1, n); x0 = (np.sign(r_) * (np.abs(r_) * (1 - crowd) + crowd * np.abs(r_) ** 1.7) * .93)[:, None] * W2; edge = np.sort(rng.uniform(-1, 1, locks - 1)) * W2 if locks > 1 else np.zeros(0); k = np.searchsorted(edge, x0[:, 0]); lo, hi = np.r_[-W2, edge], np.r_[edge, W2]; cc = ((lo + hi) / 2 + rng.normal(0, .06, locks) * w_mm)[k][:, None]; hw = np.maximum((hi - lo) / 2, w_mm * .03)[k][:, None]
    x = x0 + (cc - x0) * conv * t ** 1.6 * rng.uniform(.5, 1.15, (n, 1)); ph = rng.uniform(0, 6.3, locks)[k][:, None]; f = wn * rng.uniform(.6, 1.3, locks)[k][:, None]; x = x + wave * .55 * rng.uniform(.4, 1.2, locks)[k][:, None] * (np.sin(6.28 * f * t + ph) - np.sin(ph)) * sm(0, .5, t)
    for q, a in ((.7, .85), (1.7, .45), (3.9, .15)): p = rng.uniform(0, 6.3, (n, 1)); x = x + stray * a * rng.normal(0, .55, (n, 1)) * (np.sin(6.28 * q * rng.uniform(.6, 1.4, (n, 1)) * t + p) - np.sin(p)) * sm(0, .35, t) ** .8
    far = rng.random((n, 1)) < .12; x = x + far * rng.normal(0, stray * 1.6, (n, 1)) * t ** 1.4; x = W2 * .985 * np.tanh(x / W2 * 1.35) / np.tanh(1.35) if w_mm > 3 else np.clip(x, -W2 * .985, W2 * .985); x = np.clip(x, -W2 * .99, W2 * .99); le = rng.uniform(endr[0], endr[1], locks)[k]; r = np.abs(x0 - cc)[:, 0] / hw[:, 0]; end = np.clip(.45 * le + .55 * (endr[0] + (endr[1] - endr[0]) * rng.beta(2.2, 1.3, n)) - .20 * r * (le - endr[0] + .05) * rng.uniform(.3, 1.5, n) - np.where(rng.random(n) < .22, rng.uniform(0, .35, n), 0) * (endr[0] < 1), .12, .995); end = np.where(endr[0] >= 1, .9999, end); beg = start[0] + (start[1] - start[0]) * rng.beta(1., 1.7, n); end = np.maximum(end, np.minimum(beg + .3, .995))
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


_A = []


def _atlas():
    if not _A: D = np.load(K.CACHE + "/atlas.npz"); _A.extend([D["A"].astype("f4"), D["root"].astype("f4")])
    return _A


def colour(cid, S, name="hair", tone=None, grey=None):
    """per-person colour map (RGBA) of the shared atlas"""
    lin = lambda x: np.where(np.asarray(x, "f4") <= .04045, np.asarray(x, "f4") / 12.92, ((np.asarray(x, "f4") + .055) / 1.055) ** 2.4); srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
    D = _atlas(); A, r = D; h = lin(tone or S["hair"]); g = S.get("grey", 0) if grey is None else grey; i = A[..., 1]; j = (i * 7.31) % 1; k = (i * 3.77 + .31) % 1
    c = h[None, None] * np.exp((j[..., None] - .5) * .80) * (1 + (k[..., None] - .5) * np.array([.12, 0, -.12], 'f4')); w = np.array([.70, .66, .58], 'f4') * (.80 + .25 * j[..., None]) * (1 if g > .7 else .80); gm = K.smooth(g + .04, g - .04, k)[..., None] if g > 0 else np.zeros(k.shape + (1,)); c = c * (1 - gm) + w * gm
    bl = S.get("bleach", .30); c = c * (1 + bl * r[..., None] ** 1.5 * np.array([.9, .75, .5], 'f4')) * (.84 + .16 * K.smooth(0, .22, r))[..., None] * (.66 + .40 * A[..., 2:3])          # sun-bleached tips, darker roots, depth shade
    cl = np.random.default_rng(3).uniform(.95, 1.05, (2, NC)); f = cl.astype('f4').repeat(CH, 0).repeat(CW, 1)[..., None]; c = c * f * GAIN.get(name, 1.)          # every card strip a little different
    o = np.dstack([srgb(np.clip(c, 0, .85)), np.clip(A[..., 0] * 1.25, 0, 1)]); p = K.TEX + f"/{cid}_{name}_BaseColor.png"; im = Image.fromarray((np.clip(o, 0, 1) * 255).astype("u1")); im = im.resize((2048, 1024), Image.BOX) if name in ("brows", "lashes") else im; im.save(p, compress_level=2); return p


if __name__ == "__main__":
    build(); Image.fromarray((np.load(K.CACHE + "/atlas.npz")["A"][..., 0].astype("f4") * 255).clip(0, 255).astype("u1")).resize((2048, 1024)).save(K.CACHE + "/atlas.png")

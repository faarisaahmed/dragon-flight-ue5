"""The shared rock texture sets, 8K, from Poly Haven scans (CC0) turned into basalt: bl.py --cmd python3 sets.py [set...]
The scan keeps its cracks, chips, stains and grain; its tile-sized light and dark is evened out, its colour drawn almost to grey,
and basalt grain and crustose lichen are laid over it. Colour is stored bright (mean 0.40 linear): the mesh's vertex colour is the
rock's true tone and multiplies it. The normal map holds only what the mesh does not (relief finer than about 12 cm).
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import lib
import rock

Image.MAX_IMAGE_PIXELS = None
OUT = os.path.join(lib.ROOT, "Data/Photoreal/Cliffs/rock")
C8 = os.path.join(lib.ROOT, "Data/Photoreal/_cache/cliffs8k")
R = 8192


def find(i, k):
    p = os.path.join(C8, i, k + ".jpg")
    return p if os.path.exists(p) else lib._find(i, k)


def load(i, k, r=R, gray=False):
    im = Image.open(find(i, k)).convert("RGB")
    if im.size[0] != r:
        im = im.resize((r, r), Image.LANCZOS)
    a = np.asarray(im)
    return a


def lin8(a):
    return np.interp(np.arange(256) / 255., np.linspace(0, 1, 1025), lib.lin(np.linspace(0, 1, 1025))).astype("f4")[a]


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4, dtype="f4") - .055)


def low(a, sig, n=512):
    """Wrapping blur of a big map, sigma in fractions of the tile."""
    s = a.reshape(n, a.shape[0] // n, n, a.shape[1] // n).mean((1, 3))
    s = ndi.gaussian_filter(s, sig * n, mode="wrap")
    s = np.pad(s, 1, mode="wrap")
    k = a.shape[0] // n
    c = (np.arange(a.shape[0]) + .5) / k - .5 + 1
    t = ndi.map_coordinates(s, np.meshgrid(c, np.arange(n + 2), indexing="ij"), order=1).astype("f4")       # rows
    o = np.empty_like(a, dtype="f4")
    i0 = np.floor(c).astype(int)
    f = (c - i0).astype("f4")
    for r in range(0, a.shape[0], 1024):
        q = t[r:r + 1024]
        o[r:r + 1024] = q[:, i0] * (1 - f) + q[:, i0 + 1] * f
    return o


def tile_noise(n, beta, lo, hi, seed):
    """Smooth random field that wraps; wave numbers lo..hi per tile."""
    g = np.random.default_rng(seed)
    k = np.sqrt(np.fft.fftfreq(n, 1 / n)[:, None] ** 2 + np.fft.rfftfreq(n, 1 / n)[None] ** 2)
    w = np.where((k >= lo) & (k <= hi), np.maximum(k, 1.) ** -beta, 0)
    f = np.fft.irfft2((g.normal(size=k.shape) + 1j * g.normal(size=k.shape)) * w, (n, n))
    return (f / f.std()).astype("f4")


def up(a, r=R):
    return np.asarray(Image.fromarray(np.pad(a, 1, mode="wrap")).resize((r, r), Image.BICUBIC, box=(1, 1, a.shape[1] + 1, a.shape[0] + 1)), "f4")


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# how much of the scan's own colour stays, contrast, lichen cover, micro strength
LOOK = {"Sheet": (.45, .95, .55, 1.), "Jointed": (.22, .8, .45, 1.), "Block": (.30, .85, .5, 1.), "Ledge": (.28, .85, .6, 1.), "Rib": (.28, .8, .35, 1.), "Dark": (.5, 1.1, .5, .8), "Tuff": (.35, 1., 0., .8)}


def build(name):
    scan, size, gain = rock.SETS[name]
    chroma, con, lich, micro = LOOK[name]
    sd = sum(map(ord, name))
    d = lin8(load(scan, "diff"))
    L = d @ np.array([.2126, .7152, .0722], "f4")
    lo = low(L, .13)
    m = L.mean()
    rel = L / (lo ** .75 * m ** .25)
    rel /= rel.mean()
    c = d / np.maximum(L, 1e-4)[..., None]
    del d
    cm = np.array([np.average(c[::8, ::8, k], weights=L[::8, ::8]) for k in range(3)])
    c = 1 + (c / cm.astype("f4") - 1) * chroma
    rel = np.power(rel, con)
    # basalt grain: fine crystals and pits from a sea-worn scan, repeated so that its real size is kept
    n = max(1, int(round(size / 2.)))
    g = lin8(load("seaside_rock", "diff", R // n)).mean(-1)
    g = np.pad(np.tile(g, (n, n)), ((0, R - R // n * n), (0, R - R // n * n)), mode="wrap")
    g = g / low(g, .02)
    rel *= 1 + (g - 1) * .55 * micro
    del g
    # crusts of lichen in patches, from the lichen scan
    if lich:
        q = lin8(load("lichen_rock", "diff", R // n))
        ql = q.mean(-1)
        t = step(np.percentile(ql, 62), np.percentile(ql, 88), ql)
        t = np.pad(np.tile(t, (n, n)), ((0, R - R // n * n), (0, R - R // n * n)), mode="wrap")
        w = up(tile_noise(1024, 1.25, 2, 260, sd))
        t = t * step(.25, 1.5, w + (rel - 1) * .6) * lich
        hue = up(tile_noise(256, 1., 1, 30, sd + 1))[..., None]
        lc = np.array([1.02, 1.03, .92], "f4") + hue * np.array([.05, .01, -.09], "f4")
        rel = rel * (1 - t * .8) + 2.1 * t * .8
        c = c * (1 - t[..., None]) + lc * t[..., None]
        del t, w, q
    rel = np.clip(rel, .12, 3.2)
    rel /= rel.mean()
    os.makedirs(OUT, exist_ok=True)
    out = np.empty((R, R, 3), "u1")
    for r in range(0, R, 1024):
        x = .40 * rel[r:r + 1024, :, None] * c[r:r + 1024]
        x = np.where(x > .6, .6 + (x - .6) / (1 + (x - .6) * 2.2), x)
        out[r:r + 1024] = (srgb(x) * 255 + .5).astype("u1")
    Image.fromarray(out).save(os.path.join(OUT, f"T_Basalt{name}_D.jpg"), quality=91, subsampling=0)
    print(name, "colour mean", lib.lin(out[::16, ::16].astype("f4") / 255).mean((0, 1)).round(3), flush=True)
    del out, c
    # normals: the part of the slopes the mesh cannot hold
    a = load(scan, "nor_gl")
    s = []
    for k in range(2):
        v = a[..., k].astype("f4") / 127.5 - 1
        z = np.maximum(a[..., 2].astype("f4") / 127.5 - 1, .2)
        v = v / z
        s.append((v - low(v, .055 / size, 2048 if size > 5 else 1024)) * 1.25)
    del a, v, z
    b = load("seaside_rock", "nor_gl", R // n)
    for k in range(2):
        v = b[..., k].astype("f4") / 127.5 - 1
        s[k] += np.pad(np.tile(v, (n, n)), ((0, R - R // n * n), (0, R - R // n * n)), mode="wrap") * .8 * micro
    q = 1 / np.sqrt(1 + s[0] ** 2 + s[1] ** 2)
    nm = np.stack([s[0] * q, s[1] * q, q], -1)
    Image.fromarray((np.clip(nm * .5 + .5, 0, 1) * 255 + .5).astype("u1")).save(os.path.join(OUT, f"T_Basalt{name}_N.jpg"), quality=91, subsampling=0)
    del nm, s, q
    o = load(scan, "arm", R // 2).astype("f4") / 255
    ro = np.clip(.80 + (o[..., 1] - o[..., 1].mean()) * .8 - (rel.reshape(R // 2, 2, R // 2, 2).mean((1, 3)) - 1) * .04, .5, 1)
    ao = np.clip(o[..., 0], .25, 1)
    Image.fromarray((np.stack([ao, ro, ro * 0], -1) * 255 + .5).astype("u1")).save(os.path.join(OUT, f"T_Basalt{name}_ORM.jpg"), quality=90, subsampling=0)


GR, MT = os.path.join(lib.ROOT, "Data/Photoreal/Ground"), os.path.join(lib.ROOT, "Data/Photoreal/Materials")


def soft(name, tile, layers, norm):
    """Turf, peat and scree, 4K: layers of the ground sets already made for the land, mixed by a noise so no two metres are alike,
    brought to a mean of `norm` in every channel (the vertex colour is the true tone). layers: (colour, normal, orm, tiles)."""
    n = 4096
    D, M, O, W = [], [], [], []
    for i, (d, m, o, k) in enumerate(layers):
        q = n // k
        ld = lambda f: np.pad(np.tile(np.asarray(Image.open(f).convert("RGB").resize((q, q), Image.LANCZOS)), (k, k, 1)), ((0, n - q * k), (0, n - q * k), (0, 0)), mode="wrap")
        x = lin8(ld(d))
        x /= x.mean((0, 1))
        for c in range(3):
            x[..., c] /= low(x[..., c], .10) ** .6
        D.append(x)
        M.append(ld(m).astype("f4") / 127.5 - 1)
        O.append(ld(o).astype("f4") / 255)
        W.append(up(tile_noise(512, 1.1, 2, 80, 11 * i + len(name)), n) * 1.6 + (x.mean(-1) - 1) * .5)
    w = np.exp(np.stack(W) * 2.2)
    w /= w.sum(0)
    mix = lambda a: sum(a[i] * w[i][..., None] for i in range(len(a)))
    d = mix(D)
    d *= norm / d.mean((0, 1))
    Image.fromarray((srgb(np.where(d > .7, .7 + (d - .7) * .3, d)) * 255 + .5).astype("u1")).save(os.path.join(OUT, f"T_Cliff{name}_D.jpg"), quality=91, subsampling=0)
    m = mix(M)
    m /= np.linalg.norm(m, axis=-1, keepdims=True)
    Image.fromarray(((m * .5 + .5) * 255 + .5).astype("u1")).save(os.path.join(OUT, f"T_Cliff{name}_N.jpg"), quality=91, subsampling=0)
    o = mix(O)
    o[..., 2] = 0
    Image.fromarray((o * 255 + .5).astype("u1")).resize((2048, 2048), Image.BOX).save(os.path.join(OUT, f"T_Cliff{name}_ORM.jpg"), quality=90, subsampling=0)
    print(name, flush=True)


def softs():
    g = lambda s, k: (f"{GR}/{s}/T_{s}_diff.jpg", f"{GR}/{s}/T_{s}_nor_gl.jpg", f"{GR}/{s}/T_{s}_arm.jpg", k)
    a = lambda s, k: (f"{MT}/{s}/T_{s}_BaseColor.jpg", f"{MT}/{s}/T_{s}_Normal.jpg", f"{MT}/{s}/T_{s}_ORM.jpg", k)
    soft("Turf", 4., [a("LivingTurf", 3), g("Grass", 1), g("Heath", 1)], .40)
    soft("Peat", 3., [a("ST_TurfCrumb", 2), a("Peat", 2)], .40)
    soft("Scree", 5., [g("Scree", 1)], .40)


def crag(n=8192):
    """The skin of the whole rocks (crag.py): weathered basalt at the scans' true size (rock_face_03 2.7 m, dark_rock_02 and rock_face_04 2 m, rock_boulder_dry 1.8 m, Poly Haven, CC0), three or four times over an 8.1 m
    tile and mixed by a noise so that no metre comes back; no scan's own large light and dark, nearly grey, relief at 0.6 of the scans': the mesh has the breaks, this only the grain."""
    P = [("rock_face_03", 3, 1.0), ("dark_rock_02", 4, .75), ("rock_face_04", 4, .55), ("rock_boulder_dry", 5, .55)]; W = []; Ds, Ns, Os = [], [], []
    for i, (s_, k, w_) in enumerate(P):
        q = n // k; tl = lambda a: np.pad(np.tile(a, (k, k, 1)), ((0, n - q * k), (0, n - q * k), (0, 0)), mode="wrap")  # noqa: E731,B023
        d = lin8(np.asarray(Image.open(lib._find(s_, "diff")).convert("RGB").resize((q, q), Image.LANCZOS))); L = d @ np.array([.2126, .7152, .0722], "f4"); lo = ndi.gaussian_filter(L, q * .11, mode="wrap", truncate=2.5) if q < 1500 else ndi.zoom(ndi.gaussian_filter(L[::8, ::8], q * .11 / 8, mode="wrap"), q / L[::8, ::8].shape[0], order=1, mode="grid-wrap", grid_mode=True)[:q, :q]
        r = np.clip(L / np.maximum(lo, 1e-3), .25, 2.6) ** .85; c = d / np.maximum(L, 1e-4)[..., None]; c = 1 + (c / c.reshape(-1, 3).mean(0) - 1) * .30; Ds.append(tl((r / r.mean())[..., None] * c)); del d, L, lo, r, c
        a = np.asarray(Image.open(lib._find(s_, "nor_gl")).convert("RGB").resize((q, q), Image.LANCZOS), "f4") / 127.5 - 1; Ns.append(tl(a[..., :2] / np.maximum(a[..., 2:], .3) * .62)); del a
        f = lib._find(s_, "arm"); o = np.asarray(Image.open(f).convert("RGB").resize((q // 2, q // 2), Image.BOX), "f4") / 255 if f else np.ones((q // 2, q // 2, 3), "f4") * .85; m = n // 2; h = q // 2; Os.append(np.pad(np.tile(o, (k, k, 1)), ((0, m - h * k), (0, m - h * k), (0, 0)), mode="wrap"))
        W.append(up(tile_noise(1024, 1.2, 2, 120, 41 + 7 * i), n) * 1.5 + w_ + (Ds[-1].mean(-1) - 1) * .7); print(s_, flush=True)
    W = np.stack(W); W = np.exp((W - W.max(0)) * 2.6); W /= W.sum(0); big = up(tile_noise(256, 1.4, 1, 24, 5), n)[..., None]
    d = sum(D * w[..., None] for D, w in zip(Ds, W)); del Ds; d *= 1 + .10 * big; d *= .40 / d.mean((0, 1)); Image.fromarray((srgb(np.where(d > .7, .7 + (d - .7) * .3, d)) * 255 + .5).astype("u1")).save(os.path.join(OUT, "T_BasaltCrag_D.jpg"), quality=91, subsampling=0); del d
    s = sum(N * w[..., None] for N, w in zip(Ns, W)); del Ns; z = 1 / np.sqrt(1 + (s ** 2).sum(-1)); Image.fromarray((np.clip(np.stack([s[..., 0] * z, s[..., 1] * z, z], -1) * .5 + .5, 0, 1) * 255 + .5).astype("u1")).save(os.path.join(OUT, "T_BasaltCrag_N.jpg"), quality=91, subsampling=0); del s, z
    w = W[:, ::2, ::2]; o = sum(O * v[..., None] for O, v in zip(Os, w)); ro = np.clip(.84 + (o[..., 1] - o[..., 1].mean()) * .8, .55, 1); Image.fromarray((np.stack([np.clip(o[..., 0], .4, 1), ro, ro * 0], -1) * 255 + .5).astype("u1")).save(os.path.join(OUT, "T_BasaltCrag_ORM.jpg"), quality=90, subsampling=0); print("Crag", flush=True)


STONES = {"StoneA": "namaqualand_boulder_03", "StoneB": "namaqualand_boulder_04", "StoneC": "boulder_01", "StoneD": "rock_moss_set_01", "StoneE": "rock_moss_set_02", "StoneF": "namaqualand_boulder_02", "StoneG": "namaqualand_boulder_05"}


def stones(r=4096):
    """The scanned boulders' own maps, their granite and sandstone colours drawn to basalt grey."""
    import glob
    for name, i in STONES.items():
        f = [q for q in glob.glob(f"{lib.ROOT}/Data/Photoreal/_cache/polyhaven/model/{i}/textures/*") + glob.glob(f"{lib.ROOT}/Data/Downloads/Models/rocks/{i}/textures/*")]
        g = lambda k: Image.open([q for q in f if k in q][0]).convert("RGB")
        im = g("_diff")
        n = min(r, im.size[0]) if i.startswith("nama") else 2048
        d = lin8(np.asarray(im.resize((n, n), Image.LANCZOS)))
        L = d @ np.array([.2126, .7152, .0722], "f4")
        ok = L > np.percentile(L, 3)
        c = d / np.maximum(L, 1e-4)[..., None]
        cm = np.median(c[ok], 0)
        rel = np.power(L / np.median(L[ok]), .8 if i.startswith("nama") else .65)
        x = .37 * np.clip(rel, .1, 2.4)[..., None] * (1 + (c / cm - 1) * .30)
        Image.fromarray((srgb(np.where(x > .6, .6 + (x - .6) * .4, x)) * 255 + .5).astype("u1")).save(os.path.join(OUT, f"T_{name}_D.jpg"), quality=91, subsampling=0)
        g("_nor_gl").resize((n, n), Image.LANCZOS).save(os.path.join(OUT, f"T_{name}_N.jpg"), quality=92, subsampling=0)
        if any("_arm" in q for q in f):
            o = np.asarray(g("_arm").resize((n // 2, n // 2), Image.BOX)).copy()
        else:
            o = np.asarray(g("_rough").resize((n // 2, n // 2), Image.BOX)).copy()
            o[..., 0] = 255
        o[..., 1] = np.clip(o[..., 1].astype(int) * .5 + 105, 0, 255)
        o[..., 2] = 0
        Image.fromarray(o).save(os.path.join(OUT, f"T_{name}_ORM.jpg"), quality=90, subsampling=0)
        print(name, i, n, flush=True)


def small(names=("Ledge", "Rib", "Dark", "Tuff")):
    """The sets with short tiles need no 8K: 4K still gives them 5-14 px/cm. Their ORM goes to 2K."""
    for n in names:
        for k, r in (("D", 4096), ("N", 4096), ("ORM", 2048)):
            f = os.path.join(OUT, f"T_Basalt{n}_{k}.jpg")
            im = Image.open(f)
            if im.size[0] <= r:
                continue
            a = np.asarray(im, "f4") / 255
            q = im.size[0] // r
            if k == "D":
                a = lib.lin(a)
            a = a.reshape(r, q, r, q, 3).mean((1, 3))
            if k == "N":
                a = a * 2 - 1
                a[..., :2] *= 1.15      # averaging flattens the slopes a little
                a = a / np.linalg.norm(a, axis=-1, keepdims=True) * .5 + .5
            if k == "D":
                a = srgb(a)
            Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype("u1")).save(f, quality=92, subsampling=0)
            print(n, k, r, flush=True)


def light(sizes=(4096, 2048)):
    """Smaller copies for the review pictures (cache only)."""
    for f in sorted(os.listdir(OUT)):
        for n in sizes:
            d = os.path.join(lib.ROOT, "Data/Photoreal/_cache/cliffs_tex", str(n))
            os.makedirs(d, exist_ok=True)
            im = Image.open(os.path.join(OUT, f)).convert("RGB")
            if im.size[0] > n:
                im = im.reduce(im.size[0] // n)
            im.save(os.path.join(d, f), quality=93, subsampling=0)


if __name__ == "__main__":
    if sys.argv[1:] == ["light"]:
        light()
        sys.exit()
    if sys.argv[1:] == ["small"]:
        small()
        sys.exit()
    if sys.argv[1:] == ["stones"]:
        stones()
        sys.exit()
    for n in sys.argv[1:] or rock.ORDER + ["soft"]:
        softs() if n == "soft" else crag() if n == "Crag" else build(n)
    small()

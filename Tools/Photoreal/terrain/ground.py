"""The ground layers: T_<Key>_{diff,nor_gl,arm,disp} in Data/Photoreal/Ground/<Key>/, 4K, seamless, from CC0 scans, colour-matched.

Grass, Heath, Mud, Shingle and Boulder are straight-down pictures of the exported plants and of scanned stones lying in a heap
(bakeground.py); Basalt is the cliff kit's own rock. For the others a recipe quilts one or more scans (each at its true size) over the layer's tile and lets them meet by height, then the colour is
moved to the layer's target (linear albedo measured off photographs) keeping the scan's own variation.  python3 ground.py [Key ...]"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import common as C
import land as LD

if "GOUT" in os.environ:
    C.GROUND = os.environ["GOUT"]

Image.MAX_IMAGE_PIXELS = None
N = int(os.environ.get("GN", 4096))
LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)
SIZE = dict(leafy_grass=2.0, withered_grass=2.0, sparse_grass=2.0, brown_mud_leaves_01=1.3, forrest_ground_01=2.0, forest_leaves_02=3.0, gray_rocks=1.8, rocks_ground_01=2.0,
            rock_ground_02=3.0, ganges_river_pebbles=2.2, dry_river_pebbles=2.0, damp_beach_sand_02=1.9, coast_sand_05=2.0, lichen_rock=2.0, forrest_ground_03=2.0, mud_forest=2.3,
            aerial_rocks_01=80.0, aerial_rocks_02=50.0, coast_land_rocks_01=20.0, snow_02=2.0, snow_field_aerial=80.0, dark_rock_02=2.0, aerial_grass_rock=15.0, grass_ground=2.5, coast_sand_rocks_02=15.0, coast_sand_03=3.0, damp_sand=2.04, sand_03=2.0, brown_mud_03=2.0, brown_mud_02=2.0, excavated_soil_wall=2.0, coast_sand_01=15.0)
# key: tile (m), [(scan, share, enlarge, seed, turn)], target linear albedo, how much of the scan's colour variation stays, contrast, rough range
R = {
    "Peat": (3.0, [("brown_mud_03", 0.62, 1.0, 1, 3.1), ("brown_mud_02", 0.38, 1.0, 2, 3.1)], (0.024, 0.0165, 0.0115), 0.35, 1.25, (0.22, 0.80)),
    "Scree": (5.0, [("rocks_ground_01", 0.45, 1.0, 1, 3.1), ("gray_rocks", 0.35, 1.6, 2, 3.1), ("rock_ground_02", 0.20, 1.0, 3, 3.1)], (0.098, 0.092, 0.084), 0.60, 1.3, (0.70, 0.95)),
    "Sand": (6.0, [("coast_sand_03", 0.62, 1.0, 1, 3.1), ("damp_beach_sand_02", 0.38, 1.0, 3, 0.4)], (0.052, 0.0505, 0.0455), 1.0, 1.45, (0.66, 0.96)),
    "Forest": (4.0, [("forrest_ground_03", 0.55, 1.0, 1, 3.1), ("forest_leaves_02", 0.25, 0.8, 2, 3.1), ("forrest_ground_01", 0.20, 1.0, 3, 3.1)], (0.062, 0.052, 0.029), 0.45, 1.2, (0.75, 0.97)),
    "Snow": (9.0, [("snow_02", 0.6, 2.0, 2, 0.4), ("snow_02", 0.4, 3.2, 5, 3.1)], (0.655, 0.675, 0.705), 0.15, 0.75, (0.45, 0.80)),
}


def srgb2lin(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def lin2srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def scan(i, px):
    """a scan at px pixels across: channels lin RGB, nx, ny, nz, ao, rough, metal, height (0..1)"""
    d = os.path.join(C.CACHE, "tex", i)
    if not os.path.isdir(d):
        d = os.path.join(C.ROOT, "Data", "Photoreal", "_cache", "polyhaven", "tex", i)
    F = {os.path.splitext(f)[0]: os.path.join(d, f) for f in os.listdir(d)}

    def im(k, mode):
        a = Image.open(F[k])
        if a.mode.startswith("I"):
            a = Image.fromarray((np.asarray(a, np.float32) / 65535.0).astype(np.float32), "F")
            return np.asarray(a.resize((px, px), Image.LANCZOS))
        return np.asarray(a.convert(mode).resize((px, px), Image.LANCZOS), np.float32) / 255.0
    c = srgb2lin(im("diff", "RGB"))
    n = im("nor_gl", "RGB") * 2 - 1
    a = im("arm", "RGB")
    h = im("disp", "L")
    lo, hi = np.percentile(h, (1, 99))
    h = np.clip((h - lo) / max(hi - lo, 1e-4), 0, 1)
    c = c / np.maximum(ndimage.gaussian_filter(c, (px / 5, px / 5, 0), mode="wrap") / c.mean((0, 1)), 0.25) ** 0.65   # flatten its big blotches
    return np.concatenate([c, n, a, h[..., None]], 2).astype(np.float32)


def tnoise(wl, seed, oct=4):
    """seamless noise, unit variance; wl in pixels"""
    rng = np.random.default_rng(seed)
    w = np.fft.rfft2(rng.standard_normal((N, N)).astype(np.float32))
    fy, fx = np.fft.fftfreq(N)[:, None], np.fft.rfftfreq(N)[None]
    fr = np.hypot(fy, fx)
    f0 = 1.0 / wl
    w *= (1.0 / (1 + (fr / f0) ** 2) ** 1.05) * (fr > 0)
    q = np.fft.irfft2(w, (N, N)).astype(np.float32)
    return (q - q.mean()) / q.std()


BAKED = {   # key: target mean linear albedo, share of the way there, contrast, roughness (top, hollows)
    "Grass": ((0.096, 0.101, 0.033), 0.85, 1.05, (0.92, 0.99)), "Heath": ((0.070, 0.066, 0.030), 0.8, 1.05, (0.92, 0.99)), "Mud": ((0.070, 0.062, 0.025), 0.8, 1.05, (0.66, 0.95)),
    "Shingle": ((0.088, 0.085, 0.080), 0.8, 0.95, (0.74, 0.96)), "Boulder": ((0.074, 0.071, 0.066), 0.8, 0.95, (0.74, 0.96)),
}


def save(key, c, n, ao, r, h, T, src, **more):
    d = os.path.join(C.GROUND, key)
    os.makedirs(d, exist_ok=True)
    u8 = lambda a: np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)  # noqa: E731
    f = os.path.join(d, f"T_{key}_")
    Image.fromarray(u8(lin2srgb(c))).save(f + "diff.jpg", quality=93, subsampling=0)
    Image.fromarray(u8(n * 0.5 + 0.5)).save(f + "nor_gl.jpg", quality=95, subsampling=0)
    Image.fromarray(u8(np.stack([np.clip(ao, 0, 1), r, np.zeros_like(r)], 2))).save(f + "arm.jpg", quality=92, subsampling=0)
    Image.fromarray(u8(h)).save(f + "disp.png")
    lin = srgb2lin(np.asarray(Image.open(f + "diff.jpg"), np.float32)[::4, ::4] / 255)
    info = dict(tile_m=T, mean_linear=[round(float(v), 4) for v in lin.mean((0, 1))], IML=round(1 / float((lin @ np.array([0.299, 0.587, 0.114])).mean()), 2), scans=src, **more)
    p = os.path.join(C.GROUND, "layers.json")
    J = json.load(open(p)) if os.path.exists(p) else {}
    J[key] = info
    json.dump(J, open(p, "w"), indent=1)
    print(key, info, flush=True)


def baked(key):
    z = np.load(os.path.join(C.CACHE, f"bake_{key}.npz"))
    target, way, con, rr = BAKED[key]
    c, n, h, v = (z[k].astype(np.float32) for k in "cnhv")
    T = float(z["tile"])
    L_ = np.maximum(c @ LUM, 1e-4)
    c = c * (np.clip(L_ / L_.mean(), 0.05, 6) ** (con - 1))[..., None]
    k = v.shape[0] / T
    big = wide(c, 0.45 * k)                 # no dark or light patch big enough to be counted as the tile repeats
    c = c / np.maximum(big / big.mean((0, 1)), 0.3) ** 0.55
    c = c * (0.45 + 0.55 * np.clip(v / max(v.mean(), 0.05), 0, 1.35))[..., None]              # the shade between the stems and stones, which the shader cannot know from far
    if key in ("Heath", "Grass", "Mud"):                                                       # once more with the shade in it: heather patches come from the splat, not from the tile
        big = wide(c, 0.55 * k)
        c = c / np.maximum(big / big.mean((0, 1)), 0.3) ** 0.8
    c = np.clip(c * (np.array(target) / c.mean((0, 1))) ** way, 0.002, 0.92)
    lo, hi = np.percentile(h, (0.5, 99.7))
    q = np.clip((h - lo) / (hi - lo), 0, 1)
    r = rr[1] + (rr[0] - rr[1]) * np.clip(v * 1.2, 0, 1)
    save(key, c, n, np.clip(v * 1.15, 0, 1), r, q, T, [], made_from="Data/Photoreal/" + ("Plants" if key in ("Grass", "Heath", "Mud") else "Cliffs (boulder_*)"), disp_m=round(float(hi - lo), 3))


def wide(c, sg):
    """a very wide wrapped blur, done on an eighth of the picture"""
    q = c.reshape(c.shape[0] // 8, 8, c.shape[1] // 8, 8, -1).mean((1, 3))
    q = ndimage.gaussian_filter(q, (sg / 8, sg / 8, 0), mode="wrap")
    n = q.shape[0]; g = (np.arange(c.shape[0]) + .5) / 8 - .5; i = np.floor(g).astype(int); f = (g - i).astype(np.float32)[:, None, None]
    q = q[i % n] * (1 - f) + q[(i + 1) % n] * f; f = f[:, 0][None]
    return q[:, i % n] * (1 - f) + q[:, (i + 1) % n] * f


def again(key):
    """the shipped turf layers without their bakes: matt (grass has no sheen from above), and no patch over a metre and a half to be counted"""
    f = os.path.join(C.GROUND, key, f"T_{key}_"); J = json.load(open(os.path.join(C.GROUND, "layers.json")))[key]
    if J.get("matt"):
        return
    c = srgb2lin(np.asarray(Image.open(f + "diff.jpg").convert("RGB"), np.float32) / 255); k = c.shape[0] / J["tile_m"]; m = c.mean((0, 1))
    for sg, p in ((.8, .85), (.35, .5)):
        big = wide(c, sg * k); c = c / np.maximum(big / big.mean((0, 1)), .3) ** p
    c *= m / c.mean((0, 1))
    Image.fromarray(np.clip(lin2srgb(c) * 255 + .5, 0, 255).astype(np.uint8)).save(f + "diff.jpg", quality=93, subsampling=0)
    a = np.asarray(Image.open(f + "arm.jpg").convert("RGB"), np.float32) / 255; g = a[..., 1]; lo, hi = np.percentile(g, (1, 99)); r0, r1 = BAKED[key][3]
    a[..., 1] = r0 + np.clip((g - lo) / max(hi - lo, .02), 0, 1) * (r1 - r0)
    Image.fromarray(np.clip(a * 255 + .5, 0, 255).astype(np.uint8)).save(f + "arm.jpg", quality=92, subsampling=0)
    p = os.path.join(C.GROUND, "layers.json"); q = json.load(open(p)); q[key]["matt"] = True; json.dump(q, open(p, "w"), indent=1); print(key, "matt and flat")


def dry(key):
    """roughness only: a dry beach does not shine; the shader makes it wet at the waterline"""
    f = os.path.join(C.GROUND, key, f"T_{key}_arm.jpg"); r0, r1 = R[key][5] if key in R else BAKED[key][3]
    a = np.asarray(Image.open(f).convert("RGB"), np.float32) / 255; g = a[..., 1]; lo, hi = np.percentile(g, (1, 99))
    a[..., 1] = r0 + np.clip((g - lo) / max(hi - lo, .02), 0, 1) * (r1 - r0)
    Image.fromarray(np.clip(a * 255 + .5, 0, 255).astype(np.uint8)).save(f, quality=92, subsampling=0); print(key, "dry")


def basalt():
    """the cliff kit's rock, toned as the kit's materials tone it, so ground and cliff are one stone"""
    d = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs", "rock", "T_BasaltBlock_")
    im = lambda k: np.asarray(Image.open(d + k + ".jpg").convert("RGB").resize((N, N), Image.LANCZOS), np.float32) / 255  # noqa: E731
    c, n, o = srgb2lin(im("D")), im("N") * 2 - 1, im("ORM")
    L_ = c @ LUM
    ch = c / np.maximum(L_, 1e-4)[..., None]; cm = c.mean((0, 1)) / L_.mean()
    t = np.array((0.074, 0.070, 0.065), np.float32); tl = float(t @ LUM)
    c = np.clip((t / tl) * (1 + 0.6 * (ch / cm - 1)) * (np.clip(L_ / L_.mean(), 0.05, 4) ** 1.15)[..., None] * tl, 0.004, 0.9)
    k = N / 7.0                                                              # no block bigger than half a metre may be counted across a hillside
    for sg, p in ((1.0, .8), (.45, .55)):
        big = wide(c, sg * k); c = c / np.maximum(big / big.mean((0, 1)), .3) ** p
    h = np.clip(0.75 * o[..., 0] + 0.25 * np.clip(L_ / L_.mean() / 2, 0, 1), 0, 1)
    save("Basalt", c, n, o[..., 0], np.clip(o[..., 1], 0.5, 0.95), h, 7.0, [], made_from="Data/Photoreal/Cliffs/rock/T_BasaltBlock")


def make(key):
    if key in ("Grass", "Heath", "Mud") and not os.path.exists(os.path.join(C.CACHE, f"bake_{key}.npz")):
        return again(key)
    if key in BAKED:
        return baked(key)
    if key == "Basalt":
        return basalt()
    T, parts, target, keepc, contrast, rr = R[key]
    lay, ws = [], []
    for scanid, share, big, seed, turn in parts:
        px = int(round(SIZE[scanid] * big / T * N))
        s = scan(scanid, min(px, 4096)) if px <= 4096 else ndimage.zoom(scan(scanid, 4096), (px / 4096, px / 4096, 1), order=1)
        cells = max(2 if turn < 1 else 3, int(round(T / (SIZE[scanid] * big * (0.9 if turn < 1 else 0.55)))))
        q = LD.quilt(s, N, cells, seed + sum(map(ord, key)), turn, sharp=9.0, hk=7.0) if (cells < 40) else None
        m = q[..., :3].mean((0, 1))
        q[..., :3] *= (np.array(target) / np.maximum(m, 1e-4)) ** (1 - 0.0) * 1.0 if keepc < 0 else 1.0
        # to the target: mean moved, the scan's own light and dark kept, its hue variation kept in part
        L_ = q[..., :3] @ LUM
        Lm = L_.mean()
        chroma = q[..., :3] / np.maximum(L_, 1e-4)[..., None]
        cm = q[..., :3].mean((0, 1)) / Lm
        tgt = np.array(target, np.float32)
        tl = float(tgt @ LUM)
        ch2 = (tgt / tl) * (1 + keepc * (chroma / cm - 1))
        q[..., :3] = ch2 * (np.clip(L_ / Lm, 0.03, 6) ** contrast)[..., None] * tl
        lay.append(q)
        ws.append((share, tnoise(N * 0.16, seed * 31 + 5) * 0.75 + tnoise(N * 0.03, seed * 31 + 6) * 0.45))
        del s
    # each scan holds the ground where its noise and its height win
    sc = [np.log(max(w, 1e-3)) * 1.1 + n * 1.0 + (q[..., 9] - 0.5) * 2.6 for (w, n), q in zip(ws, lay)]
    e = np.exp(6.0 * (np.stack(sc) - np.max(sc, 0)))
    e /= e.sum(0)
    o = sum(q * a[..., None] for q, a in zip(lay, e))
    del lay, sc, e
    c = o[..., :3]
    L_ = c @ LUM
    c = c * (float(np.array(target) @ LUM) / L_.mean())
    if key in ("Grass", "Heath", "Mud", "Forest"):                       # living ground: fresher and drier drifts within a tile
        v = tnoise(N * 0.10, 77)[..., None]
        c = c * (1 + np.array([0.07, 0.02, 0.02], np.float32) * np.clip(v, -2, 2))
    c = c * (0.55 + 0.45 * np.clip(o[..., 6:7] / max(o[..., 6].mean(), 0.05), 0, 1.4))
    c = np.clip(c, 0.004, 0.92)
    n = o[..., 3:6].copy()
    n[..., 2] = np.maximum(n[..., 2], 0.15)
    if key == "Snow":
        n[..., :2] *= 0.5
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    r = o[..., 7]
    lo, hi = np.percentile(r, (2, 98))
    r = rr[0] + np.clip((r - lo) / max(hi - lo, 0.02), 0, 1) * (rr[1] - rr[0])
    arm = np.stack([np.clip(o[..., 6], 0, 1), r, np.zeros_like(r)], 2)
    save(key, c, n, arm[..., 0], r, o[..., 9], T, [p[0] for p in parts])


if __name__ == "__main__":
    os.makedirs(C.GROUND, exist_ok=True)
    if sys.argv[1:2] == ["dry"]:
        [dry(k) for k in sys.argv[2:]]; sys.exit()
    for k in sys.argv[1:] or [*R, *BAKED, "Basalt"]:
        make(k)

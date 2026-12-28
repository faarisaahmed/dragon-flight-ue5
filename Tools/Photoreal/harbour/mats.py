"""Own material sets of the harbour, from the shared CC0 scans plus grown patterns.   bl.py --cmd python3 harbour/mats.py [set ...]
  HB_HullTar   planking under many coats of pine tar: black film in the hollows, thin red-brown over the grain, bare where it is worn
  HB_HullWorn  the same pine inside a boat: brown, handled, tar only in the pores
Seen as one plank: grain along V, 1 m tile, not as many boards."""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
MD = os.path.join(ROOT, "Data", "Photoreal", "Materials")
CA = os.path.join(ROOT, "Data", "Photoreal", "_cache")
Image.MAX_IMAGE_PIXELS = None
S = int(os.environ.get("HB_SIZE", 4096))
MAN = os.path.join(MD, "MANIFEST_harbour.json")


def lin(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype("f4")


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055)


def rd(p, n=None, col=True):
    n = n or S
    a = np.asarray(Image.open(p).convert("RGB").resize((n, n), Image.LANCZOS), "f4") / 255
    return lin(a) if col else a


def hg(n):
    im = np.asarray(Image.open(f"{MD}/{n}/T_{n}_Height.png"), "f4")
    im = (im - im.min()) / np.ptp(im)
    return np.asarray(Image.fromarray(im).resize((S, S), Image.BICUBIC), "f4")


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(rng, fx, fy, slope=0.0):
    """tiling noise, unit variance: about fx features across, fy down"""
    k = np.fft.fftfreq(S, 1 / S).astype("f4")
    r = np.sqrt((k[None, :S // 2 + 1] / fx) ** 2 + (k[:, None] / fy) ** 2)
    A = np.exp(-r ** 2) * (r > 0) if not slope else (r > 0) * (1 + r ** 2) ** (-slope)
    F = A * np.exp(2j * np.pi * rng.random((S, S // 2 + 1), dtype="f4"))
    n = np.fft.irfft2(F, s=(S, S)).astype("f4")
    return (n - n.mean()) / n.std()


def normal(h, px, k=1.0):
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * px) * k
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * px) * k
    n = np.stack([-gx, gy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5


def save(name, col, nrm, occ, rough, h=None, hm=.001, tile=1.0, note="", sources=(), tiles=True, metal=None, two=False, size=None):
    d = os.path.join(MD, name)
    os.makedirs(d, exist_ok=True)
    orm = np.stack([occ, rough, 0 * occ if metal is None else metal], -1)
    n = col.shape[0]
    for m, a in (("BaseColor", srgb(col)), ("Normal", nrm), ("ORM", orm)):
        im = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype("u1"))
        for suf, s in (("", n), ("_2K", 2048), ("_1K", 1024)):
            if s <= n:
                (im if s == n else im.resize((s, s), Image.LANCZOS)).save(f"{d}/T_{name}_{m}{suf}.jpg", quality=92, subsampling=0)
    if h is not None:
        q = (h - h.min()) / np.ptp(h)
        Image.fromarray((q * 65535).astype("u2")).resize((min(n, 2048),) * 2).save(f"{d}/T_{name}_Height.png")
    L = col @ np.array([.2126, .7152, .0722], "f4")
    e = dict(name=name, unreal_name="MI_PR_" + name, files={m: f"T_{name}_{m}.jpg" for m in ("BaseColor", "Normal", "ORM")}, smaller="same names with _2K and _1K before .jpg",
             tile_m=tile, tileable=tiles, overlay=False, height_m=round(float(hm), 4), normal="OpenGL (+Y)", orm="R occlusion, G roughness, B metal", two_sided=two,
             mean_linear_albedo=round(float(L.mean()), 4), albedo_p05_p95=[round(float(v), 4) for v in np.percentile(L, (5, 95))], note=note, sources=list(sources))
    man = json.load(open(MAN)) if os.path.exists(MAN) else dict(about="Material sets added by the harbour artist (Tools/Photoreal/harbour/mats.py). Same format as MANIFEST.json.", sets={})
    man["sets"][name] = e
    json.dump(man, open(MAN, "w"), indent=1)
    print(name, "albedo", e["mean_linear_albedo"], e["albedo_p05_p95"], flush=True)


SRC = lambda *n: [dict(id=k, licence="CC0", page=("https://polyhaven.com/a/" + k) if k.islower() else "https://ambientcg.com/view?id=" + k) for k in n]  # noqa: E731


def pine(rng):
    """one wide pine plank without a repeat: grain luminance (0 dark latewood .. 1 pale) and a height, 1 m sheet"""
    f = f"{MD}/FreshSplitWood/T_FreshSplitWood_BaseColor.jpg"
    a = rd(f, S // 2)
    L = a @ np.array([.3, .6, .1], "f4")
    L = L / gaussian_filter(L, S / 40, mode="wrap")
    bb = gaussian_filter(L, (9, 5), mode="wrap")
    L = L * np.clip(bb, None, 1.0) ** -.85                                      # the scan's few knots would show as a repeat
    L = np.tile(L, (2, 2))
    L2 = np.roll(L[:, ::-1], (S // 5, S // 3), (0, 1))
    k = smooth(noise(rng, 5, 1.2), -.12, .12)
    g = L * k + L2 * (1 - k)
    return np.clip((g - .55) / .75, 0, 1.2)


def hull():
    rng = np.random.default_rng(83)
    g = pine(rng)
    old = hg("SilverPine")
    old = old - gaussian_filter(old, S / 60, mode="wrap")
    old = old / old.std()
    thin = hg("SilverPine")
    thin = thin - gaussian_filter(thin, (S / 60, S / 400), mode="wrap")      # only what is narrow across the grain, not the axe marks and knots
    chk = smooth(-thin / thin.std(), 1.8, 4.5) * .75 * smooth(gaussian_filter(np.clip(-thin / thin.std() - 1.5, 0, 1), (S / 50, 2), mode="wrap"), .05, .30)
    old = np.clip(old, -1.2, 2.0)                                              # the cracks of the weathered scan
    fib = noise(rng, 700, 6) * .6 + noise(rng, 260, 4) * .5
    cloud, blot = noise(rng, 5, 2.2, 1.1), noise(rng, 26, 9, 1.0)
    strk = noise(rng, 90, 3.0)
    late = 1 - np.clip(g, 0, 1)
    h0 = .0005 * (g - .6) + .00016 * fib + .00022 * np.clip(old, -3, 2) - .0010 * chk
    fine = noise(rng, 900, 900, .8)
    crackle = np.abs(noise(rng, 75, 48))                                     # tar shrinks into a skin of small plates
    crack = np.exp(-(crackle / .05) ** 2) * smooth(noise(rng, 8, 5), .1, 1.3)

    def make(name, cover, wear, bare, thin, film, rf, note, mott=1.0):
        t = cover + mott * (.55 * cloud * .5 + .34 * blot * .5) + .22 * strk * .6 - wear * .42 * (g - .6) * 2 + .12 * fib * .5 - .10 * np.clip(old, -2, 2)
        a = smooth(t, -.05, .85)                                             # thin stain
        b = smooth(t, .55, 1.15)                                            # thick film
        col = np.array(bare, "f4") * (.26 + .96 * g[..., None]) * (1 + .13 * cloud + .07 * strk)[..., None]
        ct = np.array(thin, "f4") * (.38 + .82 * g[..., None]) * (1 + .15 * blot)[..., None]
        cf = np.array(film, "f4") * (.80 + .30 * g[..., None]) * (1 + .10 * fib + .16 * blot)[..., None]
        col = col * (1 - a[..., None]) + ct * a[..., None]
        col = col * (1 - b[..., None]) + cf * b[..., None]
        col = col * (1 - .72 * chk * (1 - .6 * b))[..., None] * (1 - .35 * crack * b)[..., None]
        h = h0 * (1 - .55 * b) + .00022 * b + .00012 * gaussian_filter(fine, 1.2, mode="wrap") * b - .00025 * crack * b + .00012 * strk * b
        rough = (.80 + .05 * fib * .5) * (1 - a) + (.60 + .06 * fib * .5) * a
        rough = rough * (1 - b) + (rf + .07 * blot + .06 * fine * .5 + .15 * crack) * b
        occ = np.clip(1 - .6 * chk - .10 * late * (1 - b), 0, 1)
        save(name, np.clip(col, .008, .8), normal(h, 1.0 / S, 1.35), occ, np.clip(rough, .25, .97), h, np.ptp(h), 1.0, note, SRC(*["Wood060", "rough_wood"]))
    make("HB_HullTar", 1.13, .52, (.150, .098, .060), (.070, .040, .023), (.030, .0205, .014), .44, "Boat planking under pine tar. ONE plank, grain along V. Vertex colour darkens.", .55)
    make("HB_HullWorn", .10, .95, (.235, .172, .112), (.120, .072, .040), (.036, .025, .017), .50, "Inside of a boat, thwarts, oars: brown, handled pine with tar left in the pores. ONE plank, grain along V.")


def glb_images(path):
    import struct
    b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]
    d = json.loads(b[20:20 + n]); bb = b[28 + n:]
    import io
    out = []
    for i in d["images"]:
        v = d["bufferViews"][i["bufferView"]]
        out.append(Image.open(io.BytesIO(bb[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])).convert("RGB"))
    m = d["materials"][0]; p = m["pbrMetallicRoughness"]
    ix = lambda t: d["textures"][t["index"]]["source"]  # noqa: E731
    return out[ix(p["baseColorTexture"])], out[ix(m["normalTexture"])], out[ix(p["metallicRoughnessTexture"])]


def unit(name, base, nor, orm, note, sources, two=False, cmul=1.0, cadd=None, size=None):
    """a set that fits one object's own UVs"""
    f = lambda im: np.asarray(im.convert("RGB") if size is None else im.convert("RGB").resize((size, size), Image.LANCZOS), "f4") / 255  # noqa: E731
    c, n, o = f(base), f(nor), f(orm)
    save(name, np.clip(lin(c) * np.array(cmul, "f4"), .015, .8), n, np.clip(o[..., 0], .2, 1), np.clip(o[..., 1], .2, 1), None, 0, 1.0, note, sources, tiles=False, metal=o[..., 2], two=two)


def fish():
    for k, n, m in (("cod_dried", "HB_DryCod", (.92, .86, .78)), ("herring_dried", "HB_DryHerring", (.95, .84, .70)), ("cod_dead", "HB_FreshCod", 1.0)):
        a, b, c = glb_images(os.path.join(ROOT, "Data", "Photoreal", "Animals", k + ".glb"))
        if n != "HB_FreshCod":                                                                 # weeks in the wind: bleached, leathery, drawn into long folds
            global S
            S = 2048; rng = np.random.default_rng(71)
            f = lambda im: np.asarray(im.convert("RGB").resize((S, S), Image.LANCZOS), "f4") / 255  # noqa: E731
            q = lin(f(a)); lum = (q @ np.array([.3, .6, .1], "f4"))[..., None]
            cod = n == "HB_DryCod"
            q = q * (.38 if cod else .6) + lum * np.array([1.13, 1.0, .78], "f4") * (.80 if cod else .45)
            fold = noise(rng, 3, 46, 1.0); fine = noise(rng, 14, 190, 1.0); bl = noise(rng, 7, 11); salt = smooth(noise(rng, 60, 90, .8) + .6 * bl, 1.1, 2.4)
            h = -np.abs(fold) * .0011 + fine * .00016
            occ = np.exp(-(fold / .16) ** 2)
            q = q * (1 + .16 * bl + .05 * fine)[..., None] * (1 - .0 * occ[..., None]) * (1 + .22 * np.clip(np.abs(fold), 0, 1.5) - .16)[..., None]
            q = q * (1 - .35 * salt[..., None]) + salt[..., None] * .35 * np.array([.52, .49, .43], "f4")
            n2 = normal(h, 1.0 / S, 1.0) * 2 - 1; n1 = f(b) * 2 - 1
            nn = np.stack([n1[..., 0] + n2[..., 0], n1[..., 1] + n2[..., 1], n1[..., 2]], -1); nn = nn / np.linalg.norm(nn, axis=-1, keepdims=True) * .5 + .5
            o = f(c); o[..., 1] = np.clip(o[..., 1] * .5 + .42 + .06 * bl, .45, .95)
            G = lambda x: np.where(x < .0031308, x * 12.92, 1.055 * np.clip(x, 1e-6, None) ** (1 / 2.4) - .055)  # noqa: E731
            I = lambda x: Image.fromarray((np.clip(x, 0, 1) * 255 + .5).astype("u1"))  # noqa: E731
            a, b, c, m = I(G(np.clip(q, .012, .7))), I(nn), I(o), 1.0
        unit(n, a, b, c, f"The hung fish of the drying racks: the skin of Data/Photoreal/Animals/{k}.glb, toned. Fits that mesh's UVs only.", [dict(id=k, licence="own work (animals domain)", page="see Data/Photoreal/Animals manifest")], two=True, cmul=m)


def scans():
    tone = dict(wooden_bowl_01=(.70, .72, .74), wooden_spoon=(.9, .9, .9), wooden_bucket_01=(.62, .66, .70), wooden_axe=(.62, .60, .58), wicker_basket_01=(.95, .9, .85))
    for k, m in tone.items():
        d = f"{CA}/polyhaven/model/{k}/textures/{k}_"
        unit("HB_Scan_" + k, Image.open(d + "diff_2k.jpg"), Image.open(d + "nor_gl_2k.jpg"), Image.open(d + "arm_2k.jpg"), "Scanned prop, fits its own UVs only.", SRC(k), cmul=m)


def small():
    global S
    S = 2048
    rng = np.random.default_rng(29)
    # ---- undyed wool sail: the shared wadmal's own threads, bleached by salt and sun, greased with tallow
    d = f"{MD}/Wadmal/T_Wadmal_"
    a = rd(d + "BaseColor.jpg"); nn = rd(d + "Normal.jpg", col=False); o = rd(d + "ORM.jpg", col=False)
    L = a @ np.array([.3, .6, .1], "f4"); L = L / L.mean()
    c = np.array([.40, .345, .262], "f4") * (.45 + .55 * L)[..., None] * (1 + .06 * noise(rng, 4, 4) + .05 * noise(rng, 60, 2))[..., None]
    c = c * (1 - .10 * smooth(noise(rng, 6, 5), .6, 1.8)[..., None] * np.array([.6, .8, 1.0]))
    save("HB_Sail", c, nn, o[..., 0], np.clip(o[..., 1] * 1.0, .7, .97), None, 0, .45, "Undyed, weathered wool sailcloth; vertex colour dyes it (madder stripes, dirt).", SRC("Fabric") and [dict(id="Wadmal", licence="CC0", page="shared set, recoloured")], two=True)
    # ---- clay: puddled, thumbed, dried and cracked
    h = .0016 * noise(rng, 6, 6, 1.0) + .0007 * noise(rng, 40, 40, 1.0) + .00010 * noise(rng, 500, 500, .5)
    x = noise(rng, 9, 9); y = noise(rng, 9, 9)
    cr = np.exp(-(np.abs(noise(rng, 7, 7) + .08 * noise(rng, 60, 60)) / .012) ** 2) * smooth(x, .2, 1.0)
    h = h - .0016 * cr
    c = np.array([.215, .165, .118], "f4") * (1 + .10 * noise(rng, 5, 5) + .05 * noise(rng, 300, 300, .5) + 90 * (h - gaussian_filter(h, 30, mode="wrap")))[..., None]
    save("HB_Clay", c * (1 - .7 * cr[..., None]), normal(h, .5 / S), 1 - .6 * cr, .90 + .03 * y, h, np.ptp(h), .5, "Drying boulder clay.", [dict(id="grown pattern", licence="own work", page="")])
    # ---- soapstone: soft grey-green stone, tool marks, talc flecks
    t = noise(rng, 260, 14) * .5 + noise(rng, 34, 3)
    h = .00020 * t + .0005 * noise(rng, 8, 8, 1.1) + .00005 * noise(rng, 700, 700, .4)
    c = np.array([.150, .152, .140], "f4") * (1 + .16 * noise(rng, 14, 14, 1.0) + .10 * t * .4)[..., None]
    c = c + (smooth(noise(rng, 180, 180, .8), 2.0, 3.2) * .10)[..., None] - (smooth(noise(rng, 90, 90, .8), 1.8, 3.0) * .05)[..., None]
    save("HB_Soapstone", c, normal(h, .5 / S, 1.4), np.ones((S, S), "f4"), .62 + .08 * noise(rng, 30, 30, 1.0) * .5, h, np.ptp(h), .5, "Carved soapstone; the chisel runs along V.", [dict(id="grown pattern", licence="own work", page="")])
    # ---- wool: raw fleece and the nap on homespun
    from scipy.ndimage import map_coordinates
    yy, xx = np.meshgrid(np.arange(S, dtype="f4"), np.arange(S, dtype="f4"), indexing="ij")
    wx, wy = noise(rng, 9, 9) * 70 + noise(rng, 34, 34) * 16, noise(rng, 9, 9) * 70 + noise(rng, 34, 34) * 16
    f1 = map_coordinates(noise(rng, 190, 16) * .8 + noise(rng, 60, 9) * .7, [yy + wy, xx + wx], order=1, mode="wrap") + .8 * noise(rng, 26, 26, 1.0)
    h = .0030 * f1 / 2 + .0006 * noise(rng, 420, 60)
    c = np.array([.80, .745, .63], "f4") * (.84 + .11 * f1 + .05 * noise(rng, 500, 80))[..., None] * (1 - .22 * smooth(noise(rng, 7, 7), .5, 1.6)[..., None] * np.array([.5, .8, 1.0]))
    save("HB_Fleece", np.clip(c, .25, .84), normal(h, .4 / S, .8), np.clip(.95 + .1 * f1, .75, 1), np.full((S, S), .95, "f4"), h, np.ptp(h), .4, "Raw wool in locks.", [dict(id="grown pattern", licence="own work", page="")], two=True)
    # ---- coals: charcoal with a skin of ash; the glow lives in the cracks (extra Emissive map)
    a = rd(f"{MD}/AshCharcoal/T_AshCharcoal_BaseColor.jpg"); nn = rd(f"{MD}/AshCharcoal/T_AshCharcoal_Normal.jpg", col=False); o = rd(f"{MD}/AshCharcoal/T_AshCharcoal_ORM.jpg", col=False)
    ash = smooth(noise(rng, 24, 24, 1.0), .1, 1.2)
    c = a * .22 * (1 - ash[..., None] * .5) + np.array([.25, .235, .215]) * ash[..., None] * .55
    save("HB_Coals", np.clip(c, .012, .6), nn, o[..., 0], np.clip(o[..., 1], .75, .97), None, 0, .35, "Embers. Own slot for the game to light: T_HB_Coals_Emissive.jpg is where the heat shows (cracks and undersides).", SRC("Ground") and [dict(id="AshCharcoal", licence="CC0", page="shared set, recoloured")])
    ck = np.exp(-(np.abs(noise(rng, 16, 16) + .15 * noise(rng, 110, 110)) / .16) ** 2) * (1 - ash) * (.55 + .45 * smooth(noise(rng, 6, 6), -.6, .8))
    em = np.stack([ck, ck ** 1.9 * .42, ck ** 3.2 * .10], -1)
    for suf, n in (("", 2048), ("_1K", 1024)):
        Image.fromarray((np.clip(em, 0, 1) * 255).astype("u1")).resize((n, n), Image.LANCZOS).save(f"{MD}/HB_Coals/T_HB_Coals_Emissive{suf}.jpg", quality=92)
    # ---- shell: growth rings along V, for limpets and mussels (vertex colour makes them blue or pale)
    v = np.arange(S)[:, None] / S
    rg = np.sin(2 * np.pi * (22 * v + .10 * noise(rng, 6, 3))) * .5 + np.sin(2 * np.pi * (61 * v + .18 * noise(rng, 7, 4))) * .3
    ri = np.sin(2 * np.pi * (np.arange(S)[None] / S * 34 + .12 * noise(rng, 4, 6)))
    h = .0002 * rg + .00005 * ri
    c = np.array([.46, .42, .36], "f4") * (.86 + .13 * rg + .018 * ri + .08 * noise(rng, 10, 10, 1.0))[..., None]
    save("HB_Shell", np.clip(c, .08, .75), normal(h, .06 / S), np.ones((S, S), "f4"), .52 + .10 * noise(rng, 20, 20, 1.0) * .5, h, np.ptp(h), .06, "Limpet and mussel shell: growth rings along V, ribs along U. Vertex colour gives the kind.", [dict(id="grown pattern", licence="own work", page="")], two=True)


def horn():
    global S
    S = 1024
    rng = np.random.default_rng(31)
    st_ = noise(rng, 60, 2.2) * .7 + noise(rng, 170, 3) * .35
    v = np.arange(S)[:, None] / S
    c = np.array([.33, .245, .150], "f4") * (1 + .22 * st_ + .10 * noise(rng, 6, 3))[..., None]
    dk = smooth(noise(rng, 5, 1.6) + .35 * st_, .2, 1.3)[..., None]
    c = c * (1 - dk) + np.array([.045, .033, .026]) * dk
    h = .00006 * st_ + .00010 * noise(rng, 4, 40) + .00003 * noise(rng, 300, 60)
    save("HB_Horn", np.clip(c, .02, .7), normal(h, .2 / S), np.ones((S, S), "f4"), .34 + .06 * noise(rng, 30, 30, 1.0), h, np.ptp(h), .2, "Cow horn: streaks along V, scraped and handled.", [dict(id="grown pattern", licence="own work", page="")])


def skin():
    """scraped, half-tanned hide: thin, taut, faintly see-through; grain, hair roots, creases, the marks of the scraper"""
    global S
    S = 2048
    rng = np.random.default_rng(37)
    grain = 1 - np.abs(noise(rng, 330, 260))
    root = smooth(noise(rng, 520, 300, 1.0), 1.7, 2.8)
    a, b = noise(rng, 9, 26, 1.6), noise(rng, 24, 10, 1.6)
    cr = np.exp(-(a / .055) ** 2) * smooth(noise(rng, 5, 5), -.2, 1.2) + .7 * np.exp(-(b / .05) ** 2) * smooth(noise(rng, 6, 6), .2, 1.4)
    vein = np.exp(-(noise(rng, 5, 4, 1.7) / .022) ** 2) * smooth(noise(rng, 3, 3), .1, 1.4)
    cloud, mid = noise(rng, 3.5, 3, 1.4), noise(rng, 22, 18, 1.1)
    scr = noise(rng, 14, 150) * smooth(noise(rng, 7, 7), 0, 1.5)
    c = np.array([.47, .365, .235], "f4") * (1 + .13 * cloud + .07 * mid + .045 * grain + .05 * scr)[..., None]
    c = c * (1 - .20 * smooth(cloud + .5 * mid, .6, 2.2)[..., None] * np.array([.6, .9, 1.1]))
    c = c * (1 - .30 * cr[..., None] * np.array([.8, 1, 1.1])) * (1 - .22 * vein[..., None] * np.array([1.1, 1, .7])) * (1 - .42 * root[..., None])
    h = .00010 * gaussian_filter(grain, 1, mode="wrap") - .00035 * cr + .00025 * vein + .00006 * scr + .0004 * noise(rng, 7, 6, 1.6) - .00005 * root
    save("HB_Skin", np.clip(c, .03, .75), normal(h, 1.0 / S, 1.2), np.clip(1 - .35 * cr, 0, 1), np.clip(.60 + .07 * mid + .05 * grain + .08 * cr, .35, .95), h, np.ptp(h), 1.0, "Scraped hide, laced covers and charts. Vertex colour tones each skin.", [dict(id="drawn", licence="own work", page="")], two=True)


def ground():
    """Own copies of five stone-and-turf sets, so that these pieces do not change or break when that artist rebuilds theirs."""
    m = json.load(open(os.path.join(MD, "MANIFEST_stone_turf.json")))["sets"]
    for o, n in (("ST_GreyFieldstone", "HB_GreyStone"), ("ST_Trodden", "HB_Trodden"), ("ST_TurfMossy", "HB_TurfMossy"), ("ST_TurfCrumb", "HB_TurfCrumb"), ("ST_Water", "HB_Water")):
        f = lambda k: next(p for p in (os.path.join(MD, o, f"T_{o}_{k}_2K{e}") for e in (".jpg", ".png")) if os.path.exists(p))  # noqa: E731
        a = {k: np.asarray(Image.open(f(k)).convert("RGB"), "f4") / 255 for k in ("BaseColor", "Normal", "ORM")}
        warm = np.array((.98, .82, .64) if n == "HB_Trodden" else (1, 1, 1), "f4")                    # wet northern earth is brown, not blue-grey
        save(n, np.clip(lin(a["BaseColor"]) * warm, .01, .8), a["Normal"], a["ORM"][..., 0], a["ORM"][..., 1], None, m[o].get("height_m", 0), m[o]["tile_m"], m[o].get("note", ""), m[o].get("sources", []), metal=a["ORM"][..., 2])


SETS = dict(ground=ground, skin=skin, horn=horn, hull=hull, fish=fish, scans=scans, small=small)
if __name__ == "__main__":
    for k in sys.argv[1:] or SETS:
        SETS[k]()

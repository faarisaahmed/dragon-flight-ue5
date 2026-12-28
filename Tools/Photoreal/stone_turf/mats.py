"""Two extra material sets under our own prefix (the shared ones are not touched):
  ST_GreyFieldstone  the skin of one grey, lichen-stained field stone (Poly Haven rock_boulder_dry, a scanned boulder)
  ST_TurfMossy       TurfBlock (shared set) half grown over by rust-brown and olive wall moss, as on the old walls at Laufas
python3 mats.py"""
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

PR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "Data", "Photoreal")
M = os.path.join(PR, "Materials")
T = os.path.join(PR, "_cache", "polyhaven", "tex")
Image.MAX_IMAGE_PIXELS = None


def lin(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype("f4")


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055).astype("f4")


def rd(p, n=4096):
    im = Image.open(p)
    if im.mode.startswith("I"):
        return np.asarray(im).astype("f4") / 65535
    return np.asarray(im.convert("RGB").resize((n, n), Image.LANCZOS) if im.size[0] != n else im.convert("RGB")).astype("f4") / 255


def out(name, col, nor, orm, hgt, note, tile, src, hm):
    d = os.path.join(M, name)
    os.makedirs(d, exist_ok=True)
    for k, a in (("BaseColor", srgb(col)), ("Normal", nor), ("ORM", orm)):
        im = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype("u1"))
        for r, s in ((4096, ""), (2048, "_2K"), (1024, "_1K")):
            (im if r == 4096 else im.resize((r, r), Image.LANCZOS)).save(os.path.join(d, f"T_{name}_{k}{s}.jpg"), quality=93 if k != "Normal" else 95, subsampling=0)
    Image.fromarray((np.clip(hgt, 0, 1) * 65535).astype("u2")).save(os.path.join(d, f"T_{name}_Height.png"))
    lum = col.mean(-1)
    return dict(name=name, unreal_name="MI_PR_" + name, tile_m=tile, height_m=hm, mean_linear_albedo=round(float(lum.mean()), 4), albedo_p05_p95=[round(float(np.percentile(lum, q)), 4) for q in (5, 95)],
                files={k: f"T_{name}_{k}." + ("png" if k == "Height" else "jpg") for k in ("BaseColor", "Normal", "ORM", "Height")}, normal="OpenGL (+Y)", orm="R occlusion, G roughness, B metal", tileable=True, note=note, sources=src)


def grey():
    d = os.path.join(T, "rock_boulder_dry")
    f = {os.path.splitext(x)[0]: os.path.join(d, x) for x in os.listdir(d)}
    c, n, a = lin(rd(f["diff"])), rd(f["nor_gl"]), rd(f["arm"])
    h = rd(f["disp"]) if "disp" in f else a[..., 0]
    h = h.mean(-1) if h.ndim == 3 else h
    l = c.mean(-1, keepdims=True)
    lo = ndi.gaussian_filter(l[..., 0], 420, mode="wrap")[..., None]
    c = c / lo * .19 * (lo / lo.mean()) ** .35                                  # even out the light of the photo
    g = c.mean(-1, keepdims=True)
    c = g + (c - g) * .85
    c = .19 * (c / .19) ** 1.18                                                    # a little of the contrast back
    c = c * np.array([.985, 1.0, .985], "f4")
    a[..., 1] = np.clip(a[..., 1] * .25 + .66, 0, 1)
    a[..., 2] = 0
    return out("ST_GreyFieldstone", np.clip(c, .02, .62), n, a, h, "Skin of one grey field stone (gneiss, weathered dolerite) with crust lichen. No joints.", 1.3, [dict(id="rock_boulder_dry", page="https://polyhaven.com/a/rock_boulder_dry", licence="CC0")], .02)


def mossy():
    g = lambda s, k: rd(os.path.join(M, s, f"T_{s}_{k}" + (".png" if k == "Height" else ".jpg")))  # noqa: E731
    tc, tn, to, th = lin(g("TurfBlock", "BaseColor")), g("TurfBlock", "Normal"), g("TurfBlock", "ORM"), g("TurfBlock", "Height")
    mc, mn, mo, mh = lin(g("Moss", "BaseColor")), g("Moss", "Normal"), g("Moss", "ORM"), g("Moss", "Height")
    r = np.random.default_rng(3)

    def nz(s):
        x = ndi.gaussian_filter(r.random((1024, 1024)), s, mode="wrap")
        x = (x - x.mean()) / x.std()
        return ndi.zoom(x, 4, order=1).astype("f4")
    k = .65 * nz(38) + .5 * nz(13) + .25 * nz(4) + 1.0 * (th - th.mean()) / th.std() * .35
    w = np.clip((k - .28) / .35, 0, 1)[..., None]
    age = np.clip(.5 + .33 * nz(70), 0, 1)[..., None]                            # rust to olive
    ml = mc.mean(-1, keepdims=True) / mc.mean()
    rust, olive = np.array([.165, .090, .018], "f4"), np.array([.100, .105, .026], "f4")
    mcol = ml ** .9 * (rust * (1 - age) + olive * age)
    c = tc * 1.12 * (1 - w) + mcol * w
    n = tn * (1 - w) + mn * w
    o = to * (1 - w) + mo * w
    o[..., 1] = np.clip(o[..., 1], .8, 1)
    return out("ST_TurfMossy", c, n, o, th * .7 + w[..., 0] * mh * .3, "Old turf block face grown over in patches by rust-brown and olive wall moss.", 1.4,
               [dict(id="Ground048", page="https://ambientcg.com/view?id=Ground048", licence="CC0"), dict(id="brown_mud_dry", page="https://polyhaven.com/a/brown_mud_dry", licence="CC0"), dict(id="Moss002", page="https://ambientcg.com/view?id=Moss002", licence="CC0")], .022)


def water():
    r = np.random.default_rng(1)
    c = np.full((4096, 4096, 3), 1, "f4") * np.array([.012, .013, .011], "f4")
    n = np.zeros_like(c); n[..., 0] = n[..., 1] = .5; n[..., 2] = 1
    o = np.zeros_like(c); o[..., 0] = 1; o[..., 1] = .045
    return out("ST_Water", c, n, o, c[..., 0] * 0, "Dark still water in a tub or a well.", 1.0, [], .0)


if __name__ == "__main__":
    s = {x["name"]: x for x in (water(), grey(), mossy())}
    json.dump(dict(about="Two sets of the stone-and-turf buildings; made by Tools/Photoreal/stone_turf/mats.py.", sets=s), open(os.path.join(M, "MANIFEST_stone_turf.json"), "w"), indent=1)
    for k, v in s.items():
        print(k, v["mean_linear_albedo"], v["albedo_p05_p95"])

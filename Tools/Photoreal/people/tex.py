"""Step 3 (numpy, outfits venv): the game textures of a person, names as the importer looks for them (Data/People/textures).

  bl.py --cmd bash each.sh tex.py "<id> .."      needs <id>_c.npz
<id>_skin_{BaseColor,Normal}.png 8192 x 4096, _ORM 4096 x 2048, _Scatter 2048 x 1024: left half head, right half body, with teeth, gums and tongue in
the corner that belonged to the legs. <id>_eyes.png, <id>_{hair,beard,brows,lashes}.png (alpha ready for a clip at 0.35 or a dither), outfit maps unchanged.
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ND

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
from rast import raster  # noqa: E402
import look as LK  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
SRC = os.path.join(C.PARTS, "textures")


def im(name, size=None):
    p = next(os.path.join(SRC, name + e) for e in (".png", ".jpg") if os.path.exists(os.path.join(SRC, name + e)))
    i = Image.open(p)
    if size and i.size != size:
        i = i.resize(size, Image.LANCZOS)
    return np.asarray(i)


def used(uv, w, h):
    """Texels under these triangles (n,3,2 in 0..1, v up)."""
    n = len(uv)
    P = np.zeros((n * 3, 3)); P[:, 0] = uv.reshape(-1, 2)[:, 0] * w; P[:, 1] = (1 - uv.reshape(-1, 2)[:, 1]) * h
    return raster(P, np.arange(n * 3).reshape(-1, 3).astype(np.int64), h, w)[0] >= 0


def calm(a, m, r=24):
    """Texels far from any used one become the mean of the used ones (they only cost disk space and bleed in low mips)."""
    s = 4
    d = ND.distance_transform_edt(~m[::s, ::s]) * s
    far = np.repeat(np.repeat(d > r, s, 0), s, 1)[: a.shape[0], : a.shape[1]]
    out = a.copy(); out[far] = a[m].reshape(-1, a.shape[2]).mean(0).astype(a.dtype)
    return out


def save(a, name):
    p = os.path.join(C.TEX, name)
    Image.fromarray(a).save(p, compress_level=6)
    return os.path.getsize(p) / 1e6


def clone(src, name):
    d = os.path.join(C.TEX, name)
    if os.path.exists(d):
        os.remove(d)
    subprocess.run(["cp", "-c", src, d], check=True)                       # an APFS clone: takes no disk space


def linen(cid, z):
    """The new neck of the linen shift, painted into the free box of the clothes' atlas (mend.py laid its map there): worn cloth, a hem with stitches,
    sweat and dirt at the edge, shade where it goes in under the garment."""
    import json
    x0, y0, w, h = z["linen"]; g = np.load(os.path.join(C.CACHE, cid + "_g.npz")); ps = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(g["outfit0.parts"]))]
    if "shift" not in ps:
        return
    q = g["outfit0.uv"][g["outfit0.part"] == ps.index("shift")].reshape(-1, 2); rng = np.random.default_rng(len(cid) * 7)
    od = {k: im(f"OD_Linen_{k}", (512, 512))[..., :3].astype(float) / 255 for k in ("Tone", "Normal")}
    for k in ("BaseColor", "Normal", "ORM"):
        a = im(f"{cid}_outfit_{k}").copy(); S = a.shape[0]; X, Y, W_, H_ = int(x0 * S), int((1 - y0 - h) * S), int(w * S), int(h * S)
        t = np.clip((np.linspace(0, 1, H_)[:, None] - 0.03) / 0.94, 0, 1) * 0.19; u = np.linspace(0, 1, W_)[None] * 0.46                    # metres down from the edge, round the neck
        tu, tv = ((u / 0.1 % 1) * 512).astype(int) % 512, ((t / 0.1 % 1) * 512).astype(int) % 512
        n = lambda s, m: ND.zoom(rng.random((max(2, int(H_ / s)) + 3, max(2, int(W_ / s)) + 3)), (H_ / (int(H_ / s) + 1), W_ / (int(W_ / s) + 1)), order=3)[:H_, :W_] * m
        if k == "BaseColor":
            c = np.median(a[((1 - q[:, 1]) * S).astype(int).clip(0, S - 1), (q[:, 0] * S).astype(int).clip(0, S - 1), :3], 0) / 255.0
            f = 0.90 + n(S / 40, 0.16) + n(S / 130, 0.10) + (od["Tone"][tv, tu].mean(2) - od["Tone"].mean()) * 0.9; e = np.exp(-(t / (0.009 + 0.006 * n(S / 60, 1))) ** 1.6)
            r = c[None, None] * f[..., None]; r = r * (1 - e[..., None] * np.array([0.30, 0.37, 0.48])); r *= (1 - 0.35 * np.clip((t - 0.10) / 0.09, 0, 1))[..., None]
            st = (np.abs(t - 0.0085) < 0.0006) * ((u / 0.0042 % 1) < 0.55); r *= (1 - 0.35 * st - 0.18 * (np.abs(t - 0.0068) < 0.0009))[..., None]
            a[Y:Y + H_, X:X + W_, :3] = np.clip(r * 255, 0, 255)
            if a.shape[2] == 4:
                a[Y:Y + H_, X:X + W_, 3] = 255
        elif k == "Normal":
            r = 0.5 + (od["Normal"][tv, tu] - 0.5) * np.array([0.7, 0.7, 1.0]); r[..., 1] += (np.exp(-((t - 0.0065) / 0.0008) ** 2) - np.exp(-((t - 0.0080) / 0.0008) ** 2)) * 0.12
            a[Y:Y + H_, X:X + W_, :3] = np.clip(r * 255, 0, 255)
        else:
            a[Y:Y + H_, X:X + W_, 0] = np.clip(255 * (1 - 0.3 * np.clip((t - 0.08) / 0.08, 0, 1) - 0.2 * (t < 0.001)) + 0 * u, 0, 255); a[Y:Y + H_, X:X + W_, 1] = 228; a[Y:Y + H_, X:X + W_, 2] = 0
        d = os.path.join(C.TEX, f"{cid}_outfit_{k}.png"); os.remove(d); save(a, f"{cid}_outfit_{k}.png")


def run(cid):
    os.makedirs(C.TEX, exist_ok=True)
    P = np.load(os.path.join(C.CACHE, cid + "_c.npz"), allow_pickle=True)["P"].item()
    b = P["body"]
    H, Bd = b["uv"][b["mi"] == 0], b["uv"][b["mi"] == 1]
    tot = 0
    for kind, S in (("BaseColor", 4096), ("Normal", 4096), ("ORM", 2048), ("Scatter", 1024)):
        h, d = im(f"{cid}_skin_head_{kind}", (S, S))[..., :3].copy(), im(f"{cid}_skin_body_{kind}", (S, S))[..., :3].copy()
        h, d = LK.skin(cid, kind, h, d, S, P)
        mh, md = used(H, S, S), used(Bd, S, S)
        h, d = calm(h, mh, 24 * S // 2048), calm(d, md, 24 * S // 2048)
        q = S // 4
        if kind == "BaseColor":
            t, lip = im(f"{cid}_mouth_BaseColor", (S // 2, q))[..., :3], (152, 88, 79)
        else:
            v = dict(Normal=(128, 128, 255), ORM=(255, 46, 0), Scatter=(128, 128, 128))[kind]
            t, lip = np.full((q, S // 2, 3), v, np.uint8), (128, 128, 255) if kind == "Normal" else (255, 64, 0) if kind == "ORM" else (128, 128, 128)
        assert not md[: S // 2, S // 2:].any(), "legs are still there"
        d[q: S // 2, S // 2:] = lip
        d[:q, S // 2:] = t
        tot += save(np.concatenate([h, d], 1), f"{cid}_skin_{kind}.png")
    clone(os.path.join(SRC, f"{cid}_eye_Normal.png"), f"{cid}_eyes_Normal.png")
    e = im(f"{cid}_eye_BaseColor")[..., :3].copy()
    save(LK.eye(cid, e), f"{cid}_eyes.png")
    for k in ("hair", "beard", "brows", "lashes"):
        if k not in P or not len(P[k]["F"]):
            continue
        a = im(f"{cid}_{k}_BaseColor").copy()
        lo, hi = (0.12, 0.55) if k in ("brows", "lashes") else (0.28, 0.85)
        f = np.clip((a[..., 3] / 255.0 - lo) / (hi - lo), 0, 1)
        a[..., 3] = np.round(f * 255)
        tot += save(LK.hair(cid, k, a), f"{cid}_{k}.png")
    for k in ("BaseColor", "Normal", "ORM"):
        clone(os.path.join(SRC, f"{cid}_outfit_{k}.png"), f"{cid}_outfit_{k}.png")
    linen(cid, np.load(os.path.join(C.CACHE, cid + "_m.npz")))
    for f in ("hair_atlas_IdRootDepthAlpha.png", "hair_atlas_Normal.png", *(f"OD_{a}_{b_}.png" for a in ("Wadmal", "Linen", "Hide") for b_ in ("Normal", "Tone"))):
        clone(os.path.join(SRC, f), f)
    print(f"[tex] {cid} {tot:.0f} MB of new maps", flush=True)


for c in sys.argv[1].split(","):
    run(c)

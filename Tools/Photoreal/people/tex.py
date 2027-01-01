"""Step 4 (numpy, outfits venv): the game textures of a person, names as the importer looks for them (Data/People/textures).

  bl.py --cmd bash each.sh tex.py "<id> .."      needs <id>_c.npz
<id>_skin_{BaseColor,Normal}.png 8192 x 4096, _ORM 4096 x 2048, _Scatter 2048 x 1024: left half head, right half body, with teeth, gums and tongue in
the corner that belonged to the legs. <id>_eyes.png, <id>_{hair,beard,brows,lashes}.png (alpha ready for a clip at 0.35 or a dither). The outfit maps are make.py's.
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
import brow as BW  # noqa: E402
import look as LK  # noqa: E402
import paint as PT  # noqa: E402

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


def run(cid):
    os.makedirs(C.TEX, exist_ok=True)
    P = np.load(os.path.join(C.CACHE, cid + "_c.npz"), allow_pickle=True)["P"].item()
    b = P["body"]
    H, Bd = b["uv"][b["mi"] == 0], b["uv"][b["mi"] == 1]
    tot = 0
    for kind, S in (("BaseColor", 4096), ("Normal", 4096), ("ORM", 2048), ("Scatter", 1024)):
        h, d = im(f"{cid}_skin_head_{kind}", (S, S))[..., :3].copy(), im(f"{cid}_skin_body_{kind}", (S, S))[..., :3].copy()
        h, d = LK.skin(cid, kind, h, d, S, P)
        if kind == "BaseColor":
            h = BW.on_skin(cid, PT.skin(cid, h, P), P)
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
        if k == "brows":
            tot += save(BW.texture(cid), f"{cid}_brows.png"); continue
        a = im(f"{cid}_{k}_BaseColor").copy()
        lo, hi = (0.12, 0.55) if k == "lashes" else (0.28, 0.85)          # thin hairs that end in a point
        f = np.clip((a[..., 3] / 255.0 - lo) / (hi - lo), 0, 1)
        a[..., 3] = np.round(f * 255)
        tot += save(LK.hair(cid, k, a), f"{cid}_{k}.png")
    for f in ("hair_atlas_IdRootDepthAlpha.png", "hair_atlas_Normal.png", *(f"OD_{a}_{b_}.png" for a in ("Wadmal", "Linen", "Hide") for b_ in ("Normal", "Tone"))):
        clone(os.path.join(SRC, f), f)
    print(f"[tex] {cid} {tot:.0f} MB of new maps", flush=True)


if __name__ == "__main__":
    for c in sys.argv[1].split(","):
        run(c)

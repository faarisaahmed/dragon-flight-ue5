"""Step 5c: the photographed man's own brows are taken out of the finished colour maps: tone from the skin around, pores and spots from the strip above.  venv python nobrow.py id[,id]"""
import json, sys, numpy as np, common as K, build as BD, geo as G
from PIL import Image
R = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json")); mp = None
for cid in sys.argv[1].split(","):
    p = K.TEX + f"/{cid}_skin_head_BaseColor.jpg"; im = Image.open(p)
    if b"nobrow" in im.info.get("comment", b""): print("already", cid); continue
    im = np.asarray(im.convert("RGB")).astype("f4") / 255; SZ = im.shape[0]
    if mp is None or mp.SZ != SZ:
        mp = BD.Maps(SZ); X, Y, Z = (mp.Pf[..., i] for i in range(3)); sx = np.abs(X); d = Z - BD.browline(sx); w = K.smooth(.0125, .0085, d) * K.smooth(-.0085, -.0058, d) * K.smooth(.003, .007, sx) * K.smooth(.070, .063, sx) * (Y < -.055); core = np.exp(-(d / .0036) ** 2) * K.smooth(.007, .014, sx) * K.smooth(.060, .050, sx) * (Y < -.07); ys, xs = np.nonzero(w > .003); m = int(.03 * mp.px); sl = np.s_[max(ys.min() - m, 0):ys.max() + m, max(xs.min() - m, 0):xs.max() + m]; w, core = w[sl][..., None], core[sl][..., None]
    A = BD.lin(im[sl]); lo = G.blur(A, .0050 * mp.px, 1 - np.clip(w[..., 0] * 1.6, 0, 1) + 1e-4); hi = A / np.maximum(G.blur(A, .0030 * mp.px), 1e-4); s = int(.0205 * mp.px); hi = np.roll(hi, s, 0).clip(.75, 1.25); B = lo * hi; A = A * (1 - w) + B * w
    h = R[cid].get("groom", {}).get("brows", {}).get("color", [x * .82 for x in R[cid]["hair"]]); k = core * .26; A = A * (1 - k) + BD.lin(np.array(h, "f4")) * k; im = im.copy(); im[sl] = BD.srgb(np.clip(A, 0, 1)); Image.fromarray((im * 255 + .5).clip(0, 255).astype("u1")).save(p, quality=95, subsampling=0, comment="nobrow"); print("[nobrow]", cid)

"""Step 5d: the scalp under the hair is painted as dense dark roots, rough and without glow, so that a thin place between two cards shows depth and not bare skin.  venv python scalp.py id[,id]"""
import json, sys, numpy as np, common as K, build as BD, geo as G
from PIL import Image
R = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json")); mp = None
for cid in sys.argv[1].split(","):
    p = K.TEX + f"/{cid}_skin_head_"; im = Image.open(p + "BaseColor.jpg"); cm = im.info.get("comment", b"")
    if b"scalp" in cm: print("already", cid); continue
    A = BD.lin(np.asarray(im.convert("RGB")).astype("f4") / 255); SZ = A.shape[0]; S = R[cid]; rng = np.random.default_rng(abs(hash(cid)) % 9999 if False else sum(map(ord, cid)))
    if mp is None or mp.SZ != SZ: mp = BD.Maps(SZ)
    X, Y, Z = (mp.Pf[..., i] for i in range(3)); f = K.smooth(-.05, -.07, Y)
    base = sum(BD.hairline(X, Y, Z - d * f, S) for d in (.001, .004, .008, .013)) / 4                     # soft rim, also behind the ear
    deep = BD.hairline(X, Y, Z - .020 * f - .004, S); deep = G.blur(deep.astype("f4"), .0025 * mp.px) * np.clip(base * 1.6 - .6, 0, 1); strand = np.clip(.5 + .28 * BD.aniso(mp, rng, .30, 6, 90), 0, 1)
    hc = BD.lin(np.array(S["hair"], "f4")); k0 = np.clip(base * (.45 + .6 * strand), 0, .9) * (1 - deep); k1 = deep * (.90 + .08 * strand); tone = np.maximum(hc * (.22 + .30 * strand[..., None]), .012)
    old = np.clip(1 - np.abs(A - hc * .8).sum(-1) / .12, 0, 1); k0 = k0 * (1 - .6 * old)                    # roots painted before are not painted twice
    A = A * (1 - k0[..., None]) + hc * .7 * k0[..., None]; A = A * (1 - k1[..., None]) + tone * k1[..., None]
    Image.fromarray((BD.srgb(np.clip(A, 0, 1)) * 255 + .5).clip(0, 255).astype("u1")).save(p + "BaseColor.jpg", quality=95, subsampling=0, comment=cm + b" scalp")
    for n, ch in (("ORM", ((0, .34), (1, .82))), ("Scatter", ((0, 1.), (2, 0.)))):
        q = Image.open(p + n + ".jpg").convert("RGB"); a = np.asarray(q).astype("f4") / 255; m = np.asarray(Image.fromarray(deep.astype("f4")).resize(q.size, Image.BOX)); a = a.copy()
        for c, v in ch: a[..., c] = a[..., c] * (1 - m) + v * m
        Image.fromarray((a * 255 + .5).clip(0, 255).astype("u1")).save(p + n + ".jpg", quality=93, subsampling=0)
    print("[scalp]", cid, round(float(deep.mean()), 3), flush=True)

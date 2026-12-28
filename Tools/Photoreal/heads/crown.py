"""Step 5e: a bald crown: forehead skin carried over the skull, sun-mottled, with age spots and a ragged rim of thin roots.  venv python crown.py id"""
import json, sys, numpy as np, common as K, build as BD, geo as G
from PIL import Image
cid = sys.argv[1]; S = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))[cid]; p = K.TEX + f"/{cid}_skin_head_"; im = Image.open(p + "BaseColor.jpg"); cm = im.info.get("comment", b""); assert b"crown" not in cm, "already done"
A = BD.lin(np.asarray(im.convert("RGB")).astype("f4") / 255); mp = BD.Maps(A.shape[0]); rng = np.random.default_rng(5); X, Y, Z = (mp.Pf[..., i] for i in range(3)); n1, n2, n3, n4 = mp.noise(rng, 2.2, 2), mp.noise(rng, 9, 2), mp.noise(rng, 26, 2), mp.noise(rng, .8, 2)
for n in (n1, n2, n3, n4): n /= max(float(n.std()), 1e-6)
fore = (Z > 1.700) & (Z < 1.726) & (Y < -.09) & (np.abs(X) < .042); tone = np.median(A[fore], 0); print("forehead", tone.round(3))
c = K.smooth(1.733, 1.753, Z + .0045 * n2 + .002 * n1) * K.smooth(.062, .030, Y + .004 * n2); own = np.clip(1 - np.abs(A - tone).sum(-1) / .30, 0, 1) * K.smooth(-.070, -.095, Y) * (BD.hairline(X, Y, Z, dict(S, bald=0)) < .3); c = c * (1 - own)
B = tone * (1.06 + .035 * n1 + .05 * n2 + .05 * n3)[..., None] * np.stack([1 + .02 * n3, 1 - .035 * n3 - .02 * n2, 1 - .045 * n3 - .02 * n2], -1); spot = K.smooth(1.75, 2.15, .75 * n1 + .8 * n2)[..., None]; B = B * (1 - spot * np.array([.22, .36, .46])); pore = K.smooth(1.3, 2.4, n4)[..., None]; B = B * (1 - .10 * pore)
hair = BD.lin(np.array(S["hair"], "f4")); rim = c * (1 - c) * 4; st = np.clip(BD.aniso(mp, rng, .25, 7, 90) - .9, 0, 1) * rim * .5; A = A * (1 - c[..., None]) + B * c[..., None]; A = A * (1 - st[..., None]) + hair * .8 * st[..., None]
Image.fromarray((BD.srgb(np.clip(A, 0, 1)) * 255 + .5).clip(0, 255).astype("u1")).save(p + "BaseColor.jpg", quality=95, subsampling=0, comment=cm + b" crown")
for n, ch in (("ORM", ((0, .9), (1, None))), ("Scatter", ((0, 1.), (1, .5), (2, .35)))):
    q = Image.open(p + n + ".jpg").convert("RGB"); a = np.array(q).astype("f4") / 255; r = lambda v: np.asarray(Image.fromarray(v.astype("f4")).resize(q.size, Image.BOX)); m = r(c)
    for k, v in ch: a[..., k] = a[..., k] * (1 - m) + (r(.44 + .03 * n1 + .05 * pore[..., 0]) if v is None else v) * m
    Image.fromarray((a * 255 + .5).clip(0, 255).astype("u1")).save(p + n + ".jpg", quality=93, subsampling=0)

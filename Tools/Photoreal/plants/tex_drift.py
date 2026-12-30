"""pl_driftwood: the scanned rough_wood of Poly Haven (CC0), bleached by sun and salt: silver crests, dark open checks, a breath of warm wood, no green."""
import os
import numpy as np
from scipy import ndimage as ndi
import texlib as T
d = os.path.join(T.CACHE, "polyhaven", "tex", "rough_wood")
f = {os.path.splitext(x)[0]: os.path.join(d, x) for x in os.listdir(d)}
W = 2048
rw, h = T.load(f["diff"], size=(W, W)), T.load(f["disp"], data=True, size=(W, W))
# the scan is of boards: their ends, nails and the open joint would come round as crosswise seams on a log. Lay it anew from long clean pieces only,
# each slid along the grain, the overlaps feathered along ragged lines; wraps both ways.
bad = np.zeros((W, W), bool)
for y0, y1, x0, x1 in ((0, .09, .64, .86), (.10, 1, .20, .44), (.33, .40, .28, .46), (.47, .56, .06, .24), (.49, .56, .40, .52), (.87, .96, .34, .53), (.74, 1, 0, .28), (.18, .26, .92, 1), (.76, .96, .58, .74), (0, 1, .97, 1), (.45, .66, .72, .94)):
    bad[int(y0 * W):int(y1 * W), int(x0 * W):int(x1 * W)] = True
I = np.pad(np.cumsum(np.cumsum(bad.astype(np.int64), 0), 1), ((1, 0), (1, 0)))
R = np.random.default_rng(64)
flatten = lambda a: a - ndi.gaussian_filter(a, [110, 110] + [0] * (a.ndim - 2), mode="wrap") + a.mean((0, 1))  # noqa: E731
sa, sh = flatten(rw), flatten(h)
lo_ = T.lum(sa); sa = sa * (np.maximum(lo_, lo_.mean() * .50) / np.maximum(lo_, 1e-3))[..., None].clip(1, 4)
oa, oh, done = np.zeros_like(sa), np.zeros_like(sh), np.zeros((W, W), bool)
jag = T.noise((W, W), (300, 40), 65, 4)
k = 0
while k < 900 and (k < 420 or not done.all()):
    hh_, ww = int(R.uniform(560, 900)), int(R.uniform(150, 300))
    y, x = int(R.integers(0, W - hh_)), int(R.integers(0, W - ww))
    if I[y + hh_, x + ww] - I[y, x + ww] - I[y + hh_, x] + I[y, x]:
        continue
    k += 1
    Y, X = (np.arange(hh_) + R.integers(0, W)) % W, (np.arange(ww) + R.integers(0, W)) % W
    if not done.all():
        j = np.argwhere(~done)[0]; Y, X = (np.arange(hh_) + j[0] - hh_ // 2) % W, (np.arange(ww) + j[1] - ww // 2) % W
    ey, ex = np.minimum(np.arange(hh_), hh_ - 1 - np.arange(hh_))[:, None] / 170, np.minimum(np.arange(ww), ww - 1 - np.arange(ww))[None] / 34
    m = np.clip(np.minimum(ey, ex) * 1.5 + .35 * jag[np.ix_(Y, X)] - .3, 0, 1)
    m = np.where(done[np.ix_(Y, X)], m, 1.0)
    s_ = np.ix_(Y, X)
    oa[s_] = oa[s_] * (1 - m[..., None]) + sa[y:y + hh_, x:x + ww] * m[..., None]
    oh[s_] = oh[s_] * (1 - m) + sh[y:y + hh_, x:x + ww] * m
    done[s_] = True
rw, h = np.clip(oa, .01, 1), oh
z = lambda a: np.clip((a - np.percentile(a, 1)) / (np.percentile(a, 99) - np.percentile(a, 1)), 0, 1)  # noqa: E731
l, hh = z(T.lum(rw)), z(h - ndi.gaussian_filter(h, 160, mode="wrap"))
q, q2 = T.noise((W, W), (1100, 260), 61, 5), T.noise((W, W), 420, 62, 5)
hue = rw / (T.lum(rw)[..., None] + 1e-3) * .30 + .70
c = hue * (np.array([.355, .338, .312]) * (.18 + 1.0 * l ** 1.1)[..., None])
k = (T.smooth_(q, .5, 1.7) * .55)[..., None]
c = c * (1 - k) + np.array([.36, .27, .185]) * (.35 + .9 * l)[..., None] * k
s = (T.smooth_(q2, .7, 1.8) * .5 * hh)[..., None]
c = c * (1 - s) + np.array([.50, .49, .47]) * s * (.35 + .9 * l)[..., None]
c = c * (.42 + .58 * T.smooth_(hh, .05, .42))[..., None]
T.save("pl_driftwood", np.clip(c, .02, .7), T.normal(ndi.gaussian_filter(z(h) * 60, .8), 1.5, wrap=True), np.clip(.82 + .05 * q, .6, .95), ao=np.clip(.4 + .8 * hh, .3, 1))

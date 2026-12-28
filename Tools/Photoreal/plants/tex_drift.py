"""pl_driftwood: the scanned rough_wood of Poly Haven (CC0), bleached by sun and salt: silver crests, dark open checks, a breath of warm wood, no green."""
import os
import numpy as np
from scipy import ndimage as ndi
import texlib as T
d = os.path.join(T.CACHE, "polyhaven", "tex", "rough_wood")
f = {os.path.splitext(x)[0]: os.path.join(d, x) for x in os.listdir(d)}
W = 2048
rw, h = T.load(f["diff"], size=(W, W)), T.load(f["disp"], data=True, size=(W, W))
z = lambda a: np.clip((a - np.percentile(a, 1)) / (np.percentile(a, 99) - np.percentile(a, 1)), 0, 1)  # noqa: E731
l, hh = z(T.lum(rw)), z(h - ndi.gaussian_filter(h, 160, mode="wrap"))
q, q2 = T.noise((W, W), (1100, 260), 61, 5), T.noise((W, W), 420, 62, 5)
hue = rw / (T.lum(rw)[..., None] + 1e-3) * .30 + .70
c = hue * (np.array([.355, .338, .312]) * (.18 + 1.0 * l ** 1.1)[..., None])
k = (T.smooth_(q, .5, 1.7) * .55)[..., None]
c = c * (1 - k) + np.array([.36, .27, .185]) * (.35 + .9 * l)[..., None] * k
s = (T.smooth_(q2, .7, 1.8) * .5 * hh)[..., None]
c = c * (1 - s) + np.array([.50, .49, .47]) * s
c = c * (.42 + .58 * T.smooth_(hh, .05, .42))[..., None]
T.save("pl_driftwood", np.clip(c, .02, .7), T.normal(ndi.gaussian_filter(z(h) * 60, .8), 1.5, wrap=True), np.clip(.82 + .05 * q, .6, .95), ao=np.clip(.4 + .8 * hh, .3, 1))

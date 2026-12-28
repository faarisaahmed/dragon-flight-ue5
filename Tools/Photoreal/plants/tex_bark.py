"""Barks and dead wood, 2048 x 4096 (or tiling 2K). In the *_birch and *_pine sets v runs up the whole tree: 0-.15 the old rough foot,
.15-.6 the trunk, .6-1 the young limbs; u repeats. Sources, all CC0 scans: Poly Haven sakura_bark (its lenticels make birch and rowan),
bark_willow_02, pine_bark, fir_tree_01 bark, rough_wood."""
import os
import numpy as np
from scipy import ndimage as ndi
import texlib as T
PH = os.path.join(T.CACHE, "polyhaven", "tex")
W, H = 2048, 4096


def ph(i, size=(W, W)):
    d = os.path.join(PH, i)
    f = {os.path.splitext(x)[0]: os.path.join(d, x) for x in os.listdir(d)}
    return T.load(f["diff"], size=size), T.load(f["disp"], data=True, size=size) if "disp" in f else None


two = lambda a: np.concatenate([a, a], 0)  # noqa: E731
v = np.linspace(1, 0, H)[:, None]
n1, n2, n3 = T.noise((H, W), 700, 1, 5), T.noise((H, W), (420, 160), 2, 5), T.noise((H, W), 90, 3, 4)
hp = lambda a, s: a - ndi.gaussian_filter(a, s, mode="wrap")  # noqa: E731
C = lambda *a: np.array(a, np.float32)  # noqa: E731
mix = lambda a, b, k: a * (1 - k[..., None]) + b * k[..., None]  # noqa: E731


def z01(a):
    lo, hi = np.percentile(a[::8, ::8], (1, 99))
    return np.clip((a - lo) / (hi - lo), 0, 1)


sk, skh = ph("sakura_bark")
wl, wlh = ph("bark_willow_02")
pb, pbh = ph("pine_bark")
rw, rwh = ph("rough_wood")
# ---- birch: chalk white to pinkish grey with dark lenticels, black diamond scars, grey-green algae and lichen on the weather side
ls = two(z01(hp(T.lum(sk), 40)))
sh = two(skh)
len_ = T.smooth_(1 - ls, .52, .80)
white = C(.43, .41, .37) * (1 + .10 * n1 + .05 * n3)[..., None] * (.86 + .22 * ls)[..., None]
white = mix(white, C(.34, .24, .18), T.smooth_(n2, .9, 1.9) * .6)
white = mix(white, C(.075, .060, .050), len_ * .62)
sc = T.smooth_(T.noise((H, W), (110, 330), 7, 4), 1.55, 2.0)
white = mix(white, C(.040, .034, .030), sc)
white = mix(white, C(.20, .22, .12), T.smooth_(n1 + .4 * n3, .8, 1.8) * .55)
twig = C(.15, .095, .070) * (1 + .15 * n1)[..., None] * (.7 + .6 * ls)[..., None]
twig = mix(twig, C(.36, .33, .29), T.smooth_(n2, .1, 1.0) * .7)
foot = two(wl) * C(.55, .55, .55) * (1 + .15 * n1)[..., None]
foot = mix(foot, C(.085, .100, .028), T.smooth_(n1 + .5 * n3, .3, 1.3) * .7)
kf = T.smooth_(.14 + .05 * n2 - v, -.03, .05)
ku = T.smooth_(v - .62 + .06 * n1, -.06, .10)
c = mix(mix(white, foot, kf), twig, ku)
h = (hp(sh, 60) * 40 - sc * 5 - len_ * 1.5) * (1 - kf) + hp(two(wlh), 200) * 70 * kf
T.save("pl_bark_birch", np.clip(c, .015, .7), T.normal(ndi.gaussian_filter(h, .8), 1.0, wrap=True), np.clip(.62 + .2 * kf + .12 * sc + .04 * n3, .4, .95), ao=np.clip(1 - .4 * kf * (1 - z01(two(wlh))), .3, 1))
# ---- rowan and willow: smooth shining grey with the same lenticels
l2 = z01(hp(T.lum(sk), 60))
m1 = T.noise((W, W), 500, 11, 5)
c = C(.185, .170, .150) * (.72 + .5 * l2)[..., None] * (1 + .12 * m1)[..., None]
c = mix(c, C(.33, .35, .28), T.smooth_(T.noise((W, W), 170, 13, 5), .9, 1.5) * .75)
c = mix(c, C(.095, .115, .035), T.smooth_(m1, .9, 1.9) * .6)
T.save("pl_bark_rowan", np.clip(c, .02, .6), T.normal(ndi.gaussian_filter(hp(skh, 60) * 45, .8), 1.0, wrap=True), np.clip(.6 + .05 * m1, .4, .9))
# ---- Scots pine: grey-brown plates below, fox-red papery bark above
lb = two(z01(T.lum(pb)))
hb = two(z01(pbh))
low = two(pb) * C(.80, .92, 1.05) * (1 + .12 * n1)[..., None]
low = mix(low, two(T.lum(pb))[..., None] * C(1.0, .92, .84), np.full((H, W), .55))
low = mix(low, C(.060, .075, .030), T.smooth_(n1 + .5 * n3, .7, 1.7) * .5)
upp = C(.335, .165, .085) * (.50 + .75 * lb)[..., None] * (1 + .15 * n1)[..., None]
upp = mix(upp, C(.30, .24, .19), T.smooth_(n2, .5, 1.5) * .5)
k = T.smooth_(v - .42 + .10 * n1, -.12, .12)
c = mix(low, upp, k)
c = mix(c, C(.120, .090, .055) * (.55 + .8 * lb)[..., None] * (1 + .2 * n1)[..., None], T.smooth_(v, .70, .76))        # this and last year's twigs: grey-brown
T.save("pl_bark_pine", np.clip(c, .015, .6), T.normal(ndi.gaussian_filter(hp(hb, 200) * (46 - 26 * k), .8), 1.2, wrap=True), np.clip(.85 - .18 * k, .4, .95), ao=np.clip(.45 + .75 * hb, .3, 1))
# ---- dead wood: silver-grey checked timber, salt-bleached
l3 = z01(T.lum(rw))
c = rw / (T.lum(rw)[..., None] + 1e-3) * .35 + .65
c = c * (l3 ** 1.15)[..., None] * C(.44, .415, .375) + C(.03, .027, .023)
q = T.noise((W, W), (900, 260), 21, 5)
c = mix(c, C(.26, .185, .12) * (.4 + l3)[..., None], T.smooth_(q, .4, 1.6) * .6)
c = mix(c, C(.12, .135, .06), T.smooth_(T.noise((W, W), 300, 22, 5), 1.0, 1.9) * .4)
T.save("pl_deadwood", np.clip(c, .015, .6), T.normal(ndi.gaussian_filter(hp(z01(rwh), 160) * 60, .8), 1.4, wrap=True), np.clip(.78 + .06 * q, .5, .95), ao=np.clip(.4 + .8 * z01(rwh), .3, 1))
# ---- spruce twigs (masked) and bark: Poly Haven fir_tree_01
d = f"{T.DL}/trees/fir_tree_01/textures/fir_tree_01_"
c, a = T.load(d + "twig_diff_2k.jpg"), T.load(d + "twig_alpha_2k.png", data=True)
l4 = T.lum(c)[..., None]
c2 = c * .5 + l4 * C(.62, 1.05, .42) * .5
i = ndi.distance_transform_edt(a < .5, return_distances=False, return_indices=True)
c2 = c2[i[0], i[1]] * C(.95, 1.0, .85)
from PIL import Image  # noqa: E402
nr = np.asarray(Image.open(d + "twig_nor_gl_2k.jpg").convert("RGB"), np.float32) / 255
T.save("pl_spruce", np.clip(c2, .010, .5).astype(np.float32), nr, np.full(a.shape, .55, np.float32), trans=np.clip(c2 ** .85 * C(1.1, 1.2, .5), 0, .6), alpha=a)
c, hh = T.load(d + "bark_diff_2k.jpg"), None
m = T.noise((W, W), 300, 31, 5)
c = c * 1.5 * (1 + .12 * m)[..., None]
c = mix(c, C(.30, .32, .25), T.smooth_(T.noise((W, W), 150, 32, 5), 1.0, 1.6) * .6)
nr = np.asarray(Image.open(d + "bark_nor_gl_2k.jpg").convert("RGB"), np.float32) / 255
T.save("pl_bark_spruce", np.clip(c, .02, .5).astype(np.float32), nr, np.full((W, W), .85, np.float32))

"""pl_needle: 32 strips for pine needles, berries and lichens. pl_kelp: four columns of wet seaweed skin. pl_lichen: masked crust rosettes for decals.
Painted; colours measured from the reference photographs (_refs/plants) and set back to albedo."""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
import texlib as T

W, H, N = 32, 1024, 32
v = np.linspace(1, 0, H)
x = np.linspace(-1, 1, W)[None]
S = {
 0: ([(0, (.12, .10, .05)), (.10, (.052, .098, .026)), (.9, (.060, .122, .034)), (1, (.15, .14, .06))], .10, .45, (.8, 1.1, .3)),      # Scots pine needle, glaucous
 1: ([(0, (.12, .10, .05)), (.10, (.074, .112, .030)), (.9, (.088, .134, .034)), (1, (.17, .15, .06))], .10, .45, (.7, .9, .3)),
 2: ([(0, (.12, .10, .05)), (.10, (.042, .080, .026)), (.9, (.048, .096, .032)), (1, (.13, .11, .06))], .10, .45, (.7, .9, .3)),
 3: ([(0, (.16, .09, .04)), (1, (.24, .13, .05))], .15, .7, (.4, .3, .2)),                                                               # dead needle
 5: ([(0, (.20, .10, .06)), (1, (.30, .19, .12))], .20, .6, (.1, .1, .1)),                                                               # bud
 8: ([(0, (.16, .05, .015)), (.12, (.50, .070, .012)), (.8, (.55, .095, .014)), (.94, (.42, .05, .010)), (1, (.05, .02, .01))], .06, .28, (.5, .1, .03)),   # rowan berry
 10: ([(0, (.13, .13, .08)), (.3, (.29, .31, .22)), (1, (.40, .42, .30))], .12, .75, (.4, .45, .3)),                                     # Ramalina
 11: ([(0, (.20, .21, .15)), (.4, (.33, .35, .26)), (1, (.46, .47, .37))], .12, .75, (.4, .45, .3)),
 12: ([(0, (.14, .09, .02)), (.5, (.42, .22, .022)), (1, (.58, .35, .05))], .12, .70, (.3, .2, .04)),                                    # Xanthoria lobe
 13: ([(0, (.52, .20, .015)), (.6, (.62, .24, .02)), (1, (.64, .40, .08))], .10, .60, (.3, .2, .04)),                                    # its fruit cups
 14: ([(0, (.07, .075, .06)), (.5, (.17, .185, .15)), (1, (.31, .33, .28))], .15, .80, (.2, .2, .2)),                                      # grey Parmelia lobe
 15: ([(0, (.09, .055, .03)), (1, (.16, .085, .045))], .15, .55, (.1, .1, .1)),                                                          # its brown cups
}
col, tr, ro, h = [np.full((H, W * N) + s, .1, np.float32) for s in ((3,), (3,), (), ())]
for i in range(N):
    st, mot, r, t = S.get(i, S[0])
    s = np.s_[:, i * W:(i + 1) * W]
    c = np.stack([np.interp(v, [q[0] for q in st], [q[1][k] for q in st]) for k in range(3)], -1)[:, None]
    n, f = T.noise((H, W), (60, 12), 900 + i, 4)[..., None], T.noise((H, W), (260, 3), 950 + i, 2)[..., None]
    c = c * np.clip(1 + mot * n + mot * .5 * f, .4, 1.8)
    if i < 3:       # pale lines of stomata
        c = c * (1 + .28 * np.exp(-((np.abs(x) - .45) / .12) ** 2))[..., None]
    col[s], ro[s], h[s], tr[s] = c, r + .05 * n[..., 0], f[..., 0] * .4 + n[..., 0] * .6, np.clip(c, 0, 1) ** .8 * np.array(t)
T.save("pl_needle", np.clip(col, .008, .8), T.normal(ndi.gaussian_filter(h, .7), .8), np.clip(ro, .2, .95), trans=np.clip(tr, 0, .8))

# ---- seaweed: u .00-.25 oarweed dark, .25-.50 sugar kelp yellow-olive and puckered, .50-.75 bladderwrack with midrib, .75-1 old wrack, black-brown, salt-specked
S_ = 2048
C = S_ // 4
yy = np.linspace(0, 1, S_, endpoint=False)[:, None]
xx = np.linspace(-1, 1, C)[None]
out = [np.zeros((S_, S_) + s, np.float32) for s in ((3,), (3,), (), ())]
P = [((.022, .015, .007), (.044, .030, .010), .13, (.22, .14, .02)), ((.046, .032, .009), (.090, .064, .016), .15, (.34, .24, .035)), ((.040, .030, .010), (.120, .086, .018), .19, (.30, .21, .03)), ((.020, .014, .009), (.050, .032, .017), .42, (.12, .07, .02))]
for i, (a, b, r, t) in enumerate(P):
    s = np.s_[:, i * C:(i + 1) * C]
    n, f, g = T.noise((S_, C), 330, 70 + i, 5), T.noise((S_, C), 40, 80 + i, 4), T.noise((S_, C), (420, 60), 90 + i, 3)
    k = np.clip(.45 + .22 * n + .05 * g, 0, 1)[..., None]
    c = np.array(a) * (1 - k) + np.array(b) * k
    hh = g * .35 + f * .30
    bl = T.smooth_(T.noise((S_, C), 120, 60 + i, 5), 1.1, 2.0)[..., None]        # worn, paler blotches where the skin goes
    c = c * (1 - .5 * bl) + np.array(b) * 1.7 * .5 * bl
    if i == 1:      # sugar kelp's double row of dimples
        d = np.sin(yy * 2 * np.pi * 26 + 2 * np.sign(xx) + n * .8) * np.exp(-((np.abs(xx) - .33) / .17) ** 2)
        hh = hh * .5 + d * 5; c = c * (1 + .08 * d)[..., None]
    if i == 2:      # v 0 the old brown foot .. 1 the olive-gold tip; midrib; pale warts where it swells
        vv = 1 - yy
        ramp = np.stack([np.interp(vv[:, 0], [0, .25, .55, .8, .97, 1], q) for q in ((.022, .026, .044, .080, .175, .175), (.015, .018, .031, .057, .125, .125), (.007, .007, .009, .012, .022, .022))], -1)[:, None]
        c = ramp * (.72 + .56 * k) * (1 + .10 * f[..., None])
        w = T.smooth_(T.noise((S_, C), 26, 66, 2), .9, 1.6) * T.smooth_(vv, .80, .88)
        c = c * (1 + .35 * w[..., None]); hh = hh + 2.5 * w
        m = np.exp(-(xx / .13) ** 2)
        hh = hh + m * 5; c = c * (1 - .42 * m)[..., None]
        t = np.array(t) * np.interp(vv, [0, .3, 1], [.25, .5, 1.5])[..., None]
    if i == 3:      # half dry: a thin bloom of salt, no flakes
        sp = T.smooth_(n * .7 + .6 * f, .5, 2.2)[..., None] * .5; c = c * (1 - sp) + np.array([.15, .125, .10]) * sp
        r = r + .3 * sp[..., 0]
    e = T.smooth_(np.abs(xx), .80, 1.0)[..., None] * (.55 if i != 3 else 0)
    c = c * (1 - e) + (np.array(b) * 1.7 if i != 2 else c * 1.5) * e
    out[0][s], out[1][s], out[2][s], out[3][s] = c, np.clip(c, 0, 1) ** .7 * np.array(t) * 1.2, np.clip(r + .03 * f + .05 * np.clip(n, 0, 2), .08, .95), hh
T.save("pl_kelp", np.clip(out[0], .010, .6), T.normal(ndi.gaussian_filter(out[3], 1.2, mode="wrap"), 1.1, wrap=True), out[2], trans=np.clip(out[1], 0, .6))

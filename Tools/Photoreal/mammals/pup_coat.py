"""The white pup's lanugo: long soft hair in small tufts over a dense short under layer; short on the face, thin on the hands."""
import os, numpy as np
from sd import *; import coat, seal_shape as Q
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); C = os.path.join(ROOT, 'Data/Photoreal/_cache/mammals'); PRE = os.path.join(C, 'pup_fur')
w1, w2, w3 = (.80, .755, .655), (.74, .68, .56), (.70, .63, .50); y1, y2 = (.70, .62, .48), (.64, .55, .41); g1, g2 = (.52, .48, .41), (.60, .56, .48)
LONG = dict(n=34, w=2.3, n2=46, w2=1.7, len2=.72, clumps=3, pinch=.60, wave=3.5, waves=1.3, kink=1.2, tint=.07, deep=.88, root=.92, lmin=.6, lmax=.98, spread=.80, lean=.07)
ROWS = [dict(LONG, stops=[(0, w3), (.4, w2), (1, w1)]), dict(LONG, stops=[(0, w3), (.4, w2), (1, w1)], clumps=2, pinch=.78, wave=5), dict(LONG, stops=[(0, y2), (.5, y1), (1, w2)], clumps=2, pinch=.82), dict(n=60, w=2.4, n2=40, w2=1.8, len2=.8, clumps=6, pinch=.2, wave=1., waves=1., tint=.08, deep=.9, root=.95, lmin=.45, lmax=.98, spread=.9, stops=[(0, w2), (1, w1)]), dict(n=60, w=2.4, n2=40, w2=1.8, len2=.8, clumps=6, pinch=.2, wave=1., waves=1., tint=.16, deep=.85, root=.95, lmin=.45, lmax=.98, spread=.9, stops=[(0, g1), (1, g2)])]


def make_atlas(): coat.atlas(PRE, ROWS + [ROWS[0]] * 3, 8, 256, 512, 21, rough=.72, nstr=.7)
def material(name): return dict(name=name + '_fur', bc=PRE + '_BaseColor.png', nr=PRE + '_Normal.png', orm=PRE + '_ORM.png', mask=True, cut=.35)


def cards(p, v, f, vn, pose, deform, flow, fast=False):
    if not os.path.exists(PRE + '_ORM.png') or os.path.getmtime(PRE + '_ORM.png') < os.path.getmtime(__file__): make_atlas()
    rng = np.random.default_rng(3); m = p[8]; s = m[2]; fc = v[f].mean(1); fn = nrm(vn[f].mean(1)); mk = Q.marks(fc, p)

    def length(P, k):
        u = k[:, 7]; face = S(-.10 * s, .05 * s, u); L = .026 * (1 - .60 * face) * (1 - .35 * S(.05 * s, .10 * s, u)); fl = S(.022, .0, np.minimum(k[:, 5], k[:, 6])); L = L * (1 - .62 * fl); ld = np.maximum(k[:, 0], 0) + 1. * (k[:, 1] < -.004); L = np.minimum(L, .0035 + np.maximum(ld - .004, 0) * .55); nd = np.maximum(k[:, 2] - .006 * s, 0); L = np.minimum(L, .003 + nd * .5); lip = np.abs(k[:, 3]) + .5 * (u < .012 * s); return np.minimum(L, .0032 + np.maximum(lip - .001, 0) * .8)

    def no(P, k): return (np.where(k[:, 1] > -.004, k[:, 0], 1.) < .0042) | (k[:, 2] < .0135 * s) | ((np.abs(k[:, 3]) < .0016) & (k[:, 7] > .022 * s))
    L = length(fc, mk); W = np.interp(L, [.004, .012, .026], [.0045, .0060, .0085]); d = np.where(no(fc, mk), 0, 1 / (L * W)); a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 2; n = int((a * d).sum() * (6.5 if not fast else 4.)); P, N, fi, b = coat.scatter(v, f, vn, d, n, rng); k = Q.marks(P, p); keep = ~no(P, k); P, N, k = P[keep], N[keep], k[keep]; n = len(P); L = length(P, k) * rng.uniform(.72, 1.18, n) * (1 + .18 * noise(P, .035, 5, 2)); W = np.interp(L, [.004, .012, .026], [.0045, .0060, .0085]) * rng.uniform(.8, 1.2, n)
    T, tx = p[0], p[1]; w = np.maximum(np.interp(P[:, 0], tx[0] + np.arange(len(T)) * tx[1], T[:, 2]), .02); t = P[:, 2] / w; u = k[:, 7]; damp = S(-.35, -1.15, t + .55 * noise(P, .08, 6, 3)) * (u < 0) + rng.normal(0, .12, n); face = S(-.03 * s, .06 * s, u); gm = S(.045 * s, .125 * s, u); mo = noise(P, .0085, 551, 3) + .5 * noise(P, .020, 552, 2); mz = gm * S(-.35, .35, mo + 1.1 * gm - .55) * .95 + .45 * S(.026, .008, np.where(k[:, 1] > -.004, k[:, 0], 1.)); fl = S(.012, .0, np.minimum(k[:, 5], k[:, 6])); r = rng.random(n); row = np.where(r < .55, 0, 1); row = np.where(damp * .85 > rng.random(n), 2, row); row = np.where(face > r, 3, row); row = np.where((mz > rng.random(n)) | (fl < 0), 4, row); row = np.where(fl * .9 > rng.random(n), np.where(rng.random(n) < .3, 2, 3), row)
    D = flow(P, N, p); g = coat.surface_points(v, f, vn, .0035); fd = coat.Field(*g, h=.005, pad=.045); lift = np.interp(L, [.004, .012, .026], [16, 20, 26]); seg = np.where(L < .010, 1, np.where(L < .018, 2, 3)); print('  cards', n, 'tris', int((seg * 2).sum()), flush=True)
    cv, cn, cu, cf, ci = coat.cards(fd, P, N, D, L, W, lift, seg, rng, row, 8, 8, fly=.06, roll=9, bend=.75, droop=.10, hug=.10, curl=.10); ff = ~no(fc, mk); coat.coverage(fc[ff], length(fc, mk)[ff], cv, cf); cv, cn = deform(pose, cv, cn); return dict(v=cv, n=cn, uv=cu, f=cf, mat=1)

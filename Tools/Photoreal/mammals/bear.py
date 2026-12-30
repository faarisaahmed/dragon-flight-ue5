"""White bear in mid-stride: the bear sculpture by teruaoi (scans.json) brought to a polar bear's measures (long neck, low straight skull, small ears, big paws), own coat and skin.
python bear.py atlas | skin glb [--fast]"""
import os, sys, numpy as np
from anim import *
import scans
from fuse import Eye
WC = os.path.join(C, 'bear_fur'); HJ = np.array([.33, 0, .42]); K_ = 1.98  # skull base in the sculpture (its length 1), head scale
SRC = dict(pelvis=(-.36, 0, .44), spine_01=(-.22, 0, .45), spine_02=(-.05, 0, .44), chest=(.09, 0, .44), neck_01=(.20, 0, .42), neck_02=(.27, 0, .42), head=HJ, head_t=(.4965, 0, .40))
LEGS = dict(arm=(.20, .11, .33), fore=(.08, .125, .235), hand=(.133, .125, .05), hand_t=(.225, .135, .013), thigh=(-.36, .12, .36), shin=(-.30, .135, .205), foot=(-.345, .143, .058), foot_t=(-.233, .148, .013))
DST = dict(pelvis=(-.80, 0, 1.0), spine_01=(-.50, 0, 1.02), spine_02=(-.15, 0, 1.00), chest=(.18, 0, 1.01), neck_01=(.44, .0, 1.00), neck_02=(.65, .02, .98), head=(.83, .06, .985))
DL = dict(arm_l=(.44, .22, .76), fore_l=(.20, .27, .54), hand_l=(.45, .27, .125), hand_t_l=(.67, .275, .03), thigh_l=(-.83, .26, .84), shin_l=(-.74, .30, .48), foot_l=(-.99, .30, .14), foot_t_l=(-.72, .30, .032),
          arm_r=(.40, -.22, .75), fore_r=(.12, -.26, .55), hand_r=(.13, -.265, .125), hand_t_r=(.35, -.265, .03), thigh_r=(-.80, -.26, .84), shin_r=(-.52, -.30, .49), foot_r=(-.61, -.30, .14), foot_t_r=(-.34, -.305, .032))
CH = [('pelvis', 'spine_01', 'root'), ('spine_01', 'spine_02', 'pelvis'), ('spine_02', 'chest', 'spine_01'), ('chest', 'neck_01', 'spine_02'), ('neck_01', 'neck_02', 'chest'), ('neck_02', 'head', 'neck_01'), ('head', 'head_t', 'neck_02')]
def bones(j):
    B = {'root': (np.zeros(3), np.array([0, 0, .1]), None)}; B.update({a: (np.array(j[a], float), np.array(j[b], float), p) for a, b, p in CH})
    for e in ('_l', '_r'):
        for a, b, p in (('arm', 'fore', 'chest'), ('fore', 'hand', 'arm'), ('hand', 'hand_t', 'fore'), ('thigh', 'shin', 'pelvis'), ('shin', 'foot', 'thigh'), ('foot', 'foot_t', 'shin')): B[a + e] = (np.array(j[a + e], float), np.array(j[b + e], float), p if p in ('chest', 'pelvis') else p + e)
    return B


def fur(c, k=.90, **q): c = np.array(c, float); d = dict(n=78, w=2.0, n2=40, w2=1.9, len2=.85, clumps=4, pinch=.55, pp=.9, wave=7, waves=1.3, coh=.8, tint=.08, deep=.88, root=.95, lmin=.72, lmax=.98, spread=.88, lean=.05, taper=.35, stops=[(0, c * k), (.6, c), (1, np.minimum(c * 1.08, .8))], stops2=[(0, c * k), (1, c)]); d.update(q); return d
def short(c, **q): return fur(c, n=70, clumps=9, pinch=.16, wave=1.5, waves=1., lmin=.5, **q)
ROWS = [fur((.70, .645, .515)), fur((.66, .59, .445)), fur((.60, .52, .37)), fur((.52, .43, .285)), short((.68, .63, .51)), short((.58, .52, .41)), short((.40, .35, .28)), short((.14, .12, .10))]


class Bear(Animal):
    atlas = WC; nrow = 8; slot = '_fur'; bones = {'root': (np.zeros(3), np.array([0, 0, .1]), None)}; scatter = .15; fh = .009; fstep = .008; s = 1.; wsmax = (1.8, 2.4, 4.)

    def __init__(s):
        V, F, _ = scans.load('bear'); F = F.astype('i8'); P = (V - [200, 0, -29.28]) / 379.4; h = P - HJ; x, y, z = h.T; ay = np.abs(y); eye = np.linalg.norm(np.stack([x - .107, ay - .0347, z - .019], 1), axis=1); keep = S(.011, .017, eye)
        P = U.smooth(P, F, np.exp(-((x - .100) / .026) ** 4 - ((z - .042) / .020) ** 4) * keep, 260, .7); P = U.smooth(P, F, np.exp(-((x - .112) / .020) ** 4) * S(.018, .030, ay) * S(.024, .012, z) * S(-.075, -.05, z) * keep * .8, 140, .7); h = P - HJ; s.h = h; x, y, z = h.T; ay = np.abs(y); s.ear = S(.0, .012, (z - .072) + (ay - .060) * .6) * (ay > .042) * (np.abs(x - .005) < .05)
        SJ, DJ = dict(SRC), dict(DST); SJ.update({k + e: np.array(v) * [1, m, 1] for k, v in LEGS.items() for e, m in (('_l', 1), ('_r', -1))}); DJ.update(DL); up = lambda q: np.array(q, float) + [.20, 0, .10 * np.interp(q[2], [.15, .5, .8], [0, .5, 1])]; DJ = {k: up(q) for k, q in DJ.items()}; a, b = np.radians(15), np.radians(6); Rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]]); Ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]]); s.R = Rz @ Ry; s.o = np.array(DJ['head']); DJ['head_t'] = s.o + s.R @ (np.array(SRC['head_t']) - HJ) * K_ * 1.2; B, D = bones(SJ), bones(DJ)
        g = dict(pelvis=1.80, spine_01=1.78, spine_02=1.78, chest=1.84, neck_01=1.78, neck_02=1.72, head=K_); g.update({k + e: v for k, v in dict(arm=2.05, fore=2.1, hand=2.45, thigh=2.05, shin=2.1, foot=2.35).items() for e in ('_l', '_r')}); O, W, names = refit(P, F, B, D, g); s.W0, s.n0, s.D = W, names, D
        r = S(-.075, .02, x + .25 * z) * S(-.15, -.09, z); O = O * (1 - r[:, None]) + s.hx(h) * r[:, None]; O = U.smooth(O, F, S(.98, .8, r) * S(.03, .10, P[:, 2]), 40, .6); s.hd = r; q = S(-.015, -.004, (z - .072) + (ay - .060) * .6) * S(.022, .010, (z - .072) + (ay - .060) * .6) * (np.abs(x - .005) < .06) * (ay > .03); O = U.smooth(O, F, q, 60, .6); O[:, 2] -= np.percentile(O[O[:, 2] < .1, 2], 2); O[:, 2] = np.where(O[:, 2] < .012, .012 * np.exp(np.clip((O[:, 2] - .012) / .012, -6, 0)), O[:, 2])
        N = U.vnormals(O, F); no = s.nostril(h); O = O - N * (.006 * no)[:, None]; s.eyes = []; tr = cKDTree(O)
        for sg in (1, -1):
            at = s.hx(np.array([[.107, .0347 * sg, .019]]))[0]; d, i_ = tr.query(at, k=60); c = O[i_[:15]].mean(0); n = nrm(U.vnormals(O, F)[i_].mean(0) + s.R @ [.25, .1 * sg, .05]); e = Eye(c, n, s.R @ [0, 0, 1], .0145, .0118, .0072, .0066, slant=-.30, lid=.0010); e.f = e.f * np.sign(e.f @ (s.R @ [1, 0, 0])); O = e.set(O, F, soft=.0085, fold=.0009); s.eyes.append(e)
        s.V, s.F = O, F; s.N = U.vnormals(O, F); s.names = ['root']; s.A = dict(w=np.ones((len(O), 1), 'f4')); s.fields(); s.spots = [(q.c + q.n * q.r, .025, 3.) for q in s.eyes] + [(s.hx(np.array([[.15, 0, -.03]]))[0], .10, 2.)]; s.sizes = dict(tris=70000, tex=4096); s.patch = dict(horn=(.030, .026, .022), black=(.10, .09, .075)); s.card_kw = dict(fly=.05, nmix=.10, round_=.24, sink=.002)

    def hx(s, h, vec=False):
        """head units of the sculpture -> world, a brown bear's face made long, low and narrow"""
        h = np.asarray(h, float)
        if vec: return h @ s.R.T
        x, y, z = h.T; ay = np.abs(y); sy = np.sign(y); er = S(-.008, .016, (z - .072) + (ay - .060) * .6) * (ay > .042) * (np.abs(x - .005) < .05); q = S(.085, .125, x); ky = .72 + .30 * q; y2 = y * ky; x2 = np.where(x > .095, .095 + (x - .095) * 1.32, x); sf = .008 * np.logaddexp(0, (z - .024) / .008); z2 = (z - sf) * (.88 + .12 * q) + sf * (.60 + .28 * q); z2 = z2 + .0085 * np.exp(-((x - .120) / .018) ** 2) * S(-.02, .012, z) * S(.028, .012, ay)
        b = np.array([-.012, .056, .050]); ex, ey, ez = -.012 + (x - .002) * .62, sy * (.057 + (ay - .066) * .66), .044 + (z - .070) * .66; x2, y2, z2 = [p * (1 - er) + e * er for p, e in ((x2, ex), (y2, ey), (z2, ez))]; return s.o + np.stack([x2, y2, z2], 1) @ s.R.T * K_
    def nostril(s, h): x, y, z = h.T; return S(1., .5, np.hypot((np.abs(y) - .0068) / .0036, (z + .0215) / .0042)) * (x > .152)
    def zoom(s, P): d, = s.at(P, ['hd']); return 1 + 1.6 * d

    def fields(s):
        V, N, A, h = s.V, s.N, s.A, s.h; n = len(V); x, y, z = h.T; ay = np.abs(y); W = lambda q: s.W0[:, s.n0.index(q)]; limb = np.clip(sum(W(q + e) for q in ('arm', 'fore', 'hand', 'thigh', 'shin', 'foot') for e in ('_l', '_r')), 0, 1); low = np.clip(sum(W(q + e) for q in ('fore', 'hand', 'shin', 'foot') for e in ('_l', '_r')), 0, 1); paw = np.clip(sum(W(q + e) for q in ('hand', 'foot') for e in ('_l', '_r')), 0, 1); A['hd'] = s.hd; hd = s.hd; D = np.zeros((n, 3))
        for i, q in enumerate(s.n0): a, b = s.D[q][:2]; d = nrm(b - a); D += s.W0[:, i, None] * (d if q[-2:] in ('_l', '_r') else -d)
        nz = lambda a, i, o=3: noise(V, a, 300 + i, o); pn = np.stack([nz(.14, 31 + q, 2) for q in range(3)], 1); side = 1 - np.abs(N[:, 2]); D = nrm(D) + np.array([0, 0, -1.]) * (.55 * side * (1 - hd) + .8 * low * (1 - .7 * paw))[:, None] + .34 * pn; hb = s.hx(np.stack([-np.ones(n), .40 * np.sign(y) * S(.0, .02, ay), .30 * S(.0, .03, z) - .15 * S(-.02, -.06, z)], 1), 1); D = D * (1 - hd[:, None]) + hb * hd[:, None]; D = np.where((s.ear > .4)[:, None], s.R @ [0, 0, 1.] + .5 * np.sign(y)[:, None] * (s.R @ [0, 1., 0]), D)
        eo = np.minimum(*[q.o(V) for q in s.eyes]); s.eo = eo; no = (np.linalg.norm(np.stack([(x - .1615) / .0125, ay / .0150, (z + .0205) / .0125], 1), axis=1) - 1) * .0135; no = np.where(x > .14, no, .05); s.no = no; ld = np.where((x > .108) & (hd > .5), np.abs(z + .0437 + .010 * S(.128, .108, x)), .05); s.ld = ld; muz = hd * S(.02, .115, x); s.muz = muz
        belly = S(-.3, -.85, N[:, 2]) * (1 - hd) * (V[:, 2] > .3); L = .052 + .016 * nz(.25, 3) + .040 * belly + .018 * low * (1 - paw); L = L * (1 - .55 * paw); L = L * (1 - hd) + (.030 * (1 - S(-.03, .06, x)) + .010) * hd; L = L * (1 - .60 * muz); L = np.where(s.ear > .4, .016, L); L = np.minimum(L, .0030 + np.maximum(eo, 0) * .45 + (hd < .4)); L = np.minimum(L, .0030 + np.maximum(no, 0) * 1.0 + (hd < .4)); L = np.minimum(L, .0040 + ld * 1.2 + (hd < .5)); L = np.minimum(L, np.maximum(V[:, 2] - .004, .006) * 1.1); sole = (V[:, 2] < .014) & (N[:, 2] < -.5)
        bare = np.maximum.reduce([S(.0014, .0004, eo) * (hd > .3), S(.0010, -.0004, no), S(.0016, .0008, ld) * (hd > .5), sole * 1.]); wl = S(.012, .05, L); A.update(D=nrm(D), L=np.maximum(L, .004), lift=np.interp(L, [.004, .02, .05], [6, 7, 8.]), bare=bare); A['W'] = np.interp(L, [.004, .012, .04, .09], [.0070, .0110, .0180, .026]); A['cov'] = np.interp(L, [.004, .012, .04, .09], [2.8, 3.6, 5.2, 5.6]); A['hold'] = .09 + .03 * wl + .25 * belly; A['hug'] = .02 + .02 * wl; A['roll'] = 3 + 0 * wl; A['curl'] = .05 + .18 * wl; A['droop'] = .16 * wl; A['bend'] = np.full(n, .55)
        t = np.clip(.42 + .75 * nz(.30, 4) + .35 * nz(.07, 5) + .55 * S(.55, .15, V[:, 2]) + .55 * belly - .35 * S(.3, .9, N[:, 2]) - .3 * hd, 0, 1) * 3; R = np.zeros((n, 8)); sh = np.maximum(hd * S(.0, .07, x), (s.ear > .4) * 1.); [R.__setitem__((slice(None), i), (1 - sh) * np.maximum(0, 1 - np.abs(t - i))) for i in range(4)]; grey = np.clip(muz * S(.10, .165, x) * (.75 + .8 * nz(.012, 6)) + .7 * hd * S(.010, .003, eo) + .8 * hd * S(.012, .004, ld), 0, 1); inn = (s.ear > .4) & (N @ (s.R @ [1., 0, 0]) > .3); g2 = np.clip(grey * 2, 0, 1); g3 = np.clip(grey * 2 - 1, 0, 1); R[:, 4] = sh * (1 - g2); R[:, 5] = sh * g2 * (1 - g3); R[:, 6] = sh * g3; R[inn] = 0; R[inn, 5] = 1.; A['row'] = R + 1e-9; s.inn = inn; s.paint(paw, sole)

    def paint(s, paw, sole):
        A, V, h = s.A, s.V, s.h; n = len(V); x, y, z = h.T; RC = rowcol(s.atlas, 8) if os.path.exists(s.atlas + '_BaseColor.png') else np.full((8, 3), .5); col = (A['row'] / A['row'].sum(1, keepdims=True)) @ RC; mix = lambda c, w: col * (1 - w[:, None]) + np.asarray(c, float) * w[:, None]; rough = np.full(n, .80); hs = np.full(n, .8); n3 = noise(V, .004, 41, 2)
        col = mix((.20, .165, .135), s.muz * S(.09, .16, x) * np.clip(.35 + .6 * n3, 0, .7)); col = mix((.17, .125, .105), s.inn * .45); rim = S(.0050, .0010, s.eo) * (s.hd > .3); col = mix((.014, .012, .011), rim); rough = rough * (1 - rim) + .30 * rim; hs = hs * (1 - rim); no = S(.0008, -.0008, s.no); a, b, _ = cells(V, .0022, 5).T; col = mix((.017, .0155, .015), no); rough = rough * (1 - no) + (.36 + .12 * a) * no; hs = hs * (1 - no); col = mix((.004, .003, .003), S(.4, .9, s.nostril(h))); lip = S(.0026, .0012, s.ld) * (s.hd > .5); col = mix((.016, .0135, .0125), lip); rough = rough * (1 - lip) + .38 * lip; hs = hs * (1 - lip); col[sole] = (.035, .030, .027); A.update(col=np.clip(col, .004, .8), rough=np.clip(rough, .2, .95), hs=hs)

    def eye_tex(s): return eye_disc(384, (.030, .017, .010), (.005, .004, .003), (.42, .42, 2.), np.random.default_rng(5), sclera=(.014, .010, .009), rad=1., shadow=.4)
    def parts(s, rng, lod):
        o = s.eyeparts(lod); t = cKDTree(s.V); r2 = np.random.default_rng(3)
        for q in ('hand', 'foot'):
            for e in ('_l', '_r'):
                i = s.n0.index(q + e); m = s.W0[:, i] > .6; a, b = s.D[q + e][:2]; d = nrm((b - a) * [1, 1, 0]); P = s.V[m]; sd = np.array([-d[1], d[0], 0]); u, w = P @ d, P @ sd; f_ = u > np.percentile(u, 70); lo, hi = np.percentile(w[f_], [2, 98])
                for f in np.linspace(.10, .90, 5):
                    c = np.nonzero((np.abs(w - (lo + f * (hi - lo))) < (hi - lo) * .06) & (P[:, 2] > .02) & (P[:, 2] < .075))[0]
                    if len(c) < 3: continue
                    c = c[np.argsort(-u[c])[:4]]; tip = P[c].mean(0); tip[2] = .046; d2 = nrm(d + sd * (f - .5) * .4); L = .052 if q == 'hand' else .038; z_ = np.array([0, 0, 1.]); pt = np.array([tip - d2 * L * .5 + z_ * .004, tip + z_ * .004, tip + d2 * L * .35 - z_ * .004, tip + d2 * L * .68 - z_ * .018, tip + d2 * L * .85 - z_ * .034]); pt[:, 2] = np.maximum(pt[:, 2], .003); o.append((PT.tube(pt, np.array([.0088, .0088, .0074, .0045, .0008]), PT.PATCH['horn'], 9, squash=1.25), 'root'))
        for sg in (1, -1):
            for i in range(14): a, b = i % 5, i // 5; p0 = s.V[t.query(s.hx(np.array([[.150 - .008 * a, .030 * sg, -.028 - .005 * b]]))[0])[1]]; l = r2.uniform(.03, .06); d = nrm(s.R @ (np.array([.05 - .15 * a, .9 * sg, -.25 - .1 * b]) + r2.normal(0, .1, 3))); q = np.linspace(0, 1, 6)[:, None]; o.append((PT.tube(p0 + q * l * d + q ** 2 * l * np.array([0, 0, -.25]), .00035 * (1 - q[:, 0]) ** .7 + .00007, PT.PATCH['black'], 4), 'root'))
        return o


if __name__ == '__main__':
    a = sys.argv[1:]; fast = '--fast' in a
    if 'atlas' in a: coat.atlas(WC, ROWS, 8, 256, 512, seed=12, rough=.78, nstr=.7, gain=1.3)
    if 'skin' in a or 'glb' in a:
        s = Bear(); 'skin' in a and s.skin('white_bear', fast)
        if 'glb' in a: s.static(os.path.join(os.environ.get('PR_OUT', OUT), 'white_bear.glb'), 'white_bear', 'white_bear', 300000 if not fast else 110000)

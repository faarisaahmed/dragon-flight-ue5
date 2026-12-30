"""Grey seals (two cows, two bulls) and the white pup: the seal sculpture by calder84 (scans.json) on the measures and in the poses of real grey seals, own heads, coats and skin.
python seal.py atlas | <cow_a|cow_b|bull_a|bull_b|pup> skin glb [--fast]"""
import os, sys, numpy as np
from anim import *
import scans
from fuse import Eye
WC = os.path.join(C, 'seal_fur')
# joints of the sculpture, its length 1, nose +X
SRC = dict(pelvis=(-.29, 0, .11), spine_01=(-.18, 0, .17), spine_02=(-.05, 0, .21), chest=(.08, 0, .23), neck_01=(.20, 0, .30), neck_02=(.25, 0, .38), head=(.28, 0, .46), head_t=(.50, 0, .445), arm=(.17, .15, .17), hand=(.09, .235, .055), hand_t=(-.07, .285, .015), foot=(-.32, .065, .055), foot_t=(-.50, .175, .055))
CH = [('pelvis', 'spine_01', 'root'), ('spine_01', 'spine_02', 'pelvis'), ('spine_02', 'chest', 'spine_01'), ('chest', 'neck_01', 'spine_02'), ('neck_01', 'neck_02', 'chest'), ('neck_02', 'head', 'neck_01'), ('head', 'head_t', 'neck_02')]
def bones(j):
    B = {'root': (np.zeros(3), np.array([0, 0, .1]), None)}; B.update({a: (np.array(j[a], float), np.array(j[b], float), p) for a, b, p in CH})
    for s, k in (('_l', 1), ('_r', -1)):
        for a, b, p in (('arm', 'hand', 'chest'), ('hand', 'hand_t', 'arm'), ('foot', 'foot_t', 'pelvis')): J = lambda n: np.array(j.get(n + s, np.array(j[n]) * [1, k, 1]), float); B[a + s] = (J(a), J(b), p if p in ('chest', 'pelvis') else p + s)
    return B


# target joints in metres; girth of trunk, neck, limbs; head scale; muzzle stretch, bridge height, muzzle width, neck wrinkles (m)
cow_a = dict(j=dict(pelvis=(-.60, 0, .145), spine_01=(-.36, 0, .205), spine_02=(-.08, 0, .240), chest=(.20, 0, .235), neck_01=(.43, .01, .27), neck_02=(.54, .03, .36), head=(.61, .05, .45), arm=(.27, .17, .15), hand=(.20, .27, .055), hand_t=(.02, .33, .018), foot=(-.68, .07, .072), foot_t=(-.96, .10, .060)), yaw=22, pitch=2, g=(1.42, 1.16, 1.15), hs=.80, m=(1.22, .012, .90), wr=.0020, len=1.82)
cow_b = dict(j=dict(pelvis=(-.62, 0, .155), spine_01=(-.36, 0, .215), spine_02=(-.08, 0, .245), chest=(.21, 0, .225), neck_01=(.47, -.01, .185), neck_02=(.60, -.04, .165), head=(.70, -.07, .165), arm=(.29, .19, .12), hand=(.20, .28, .045), hand_t=(.01, .33, .018), foot=(-.70, .075, .075), foot_t=(-.98, .14, .058)), yaw=-24, pitch=6, g=(1.46, 1.20, 1.15), hs=.80, m=(1.22, .012, .90), wr=.0020, len=1.82)
bull_a = dict(j=dict(pelvis=(-.74, 0, .20), spine_01=(-.44, 0, .28), spine_02=(-.10, 0, .33), chest=(.25, 0, .34), neck_01=(.52, .02, .41), neck_02=(.65, .05, .50), head=(.74, .08, .58), arm=(.34, .26, .21), hand=(.30, .40, .07), hand_t=(.13, .53, .022), foot=(-.84, .09, .095), foot_t=(-1.19, .13, .075)), yaw=26, pitch=4, g=(2.02, 1.90, 1.45), hs=1.0, m=(1.52, .034, 1.10), wr=.0075, len=2.3)
bull_b = dict(j=dict(pelvis=(-.76, 0, .20), spine_01=(-.45, 0, .29), spine_02=(-.10, 0, .335), chest=(.26, 0, .30), neck_01=(.56, 0, .25), neck_02=(.72, .02, .225), head=(.84, .05, .215), arm=(.36, .27, .17), hand=(.36, .42, .055), hand_t=(.24, .58, .022), foot=(-.86, .10, .095), foot_t=(-1.21, .17, .075)), yaw=16, pitch=5, g=(2.06, 1.86, 1.45), hs=1.0, m=(1.52, .034, 1.10), wr=.0085, len=2.3)
pup = dict(j=dict(pelvis=(-.36, 0, .085), spine_01=(-.22, 0, .125), spine_02=(-.05, 0, .150), chest=(.12, 0, .150), neck_01=(.265, .005, .165), neck_02=(.33, .015, .195), head=(.375, .03, .225), arm=(.17, .115, .10), hand=(.135, .18, .038), hand_t=(.03, .235, .014), foot=(-.40, .042, .045), foot_t=(-.575, .08, .036)), yaw=24, pitch=3, g=(1.06, .82, .74), hs=.53, m=(1.06, .0, .86), wr=.0018, len=1.13)
KIND = dict(cow_a=cow_a, cow_b=cow_b, bull_a=bull_a, bull_b=bull_b, pup=pup); HJ = np.array(SRC['head'])


def hair(c, k=.86, **q):
    c = np.array(c); d = dict(n=70, w=2.2, n2=36, w2=2., len2=.85, clumps=10, pinch=.14, wave=1.5, waves=1., tint=.10, deep=.88, root=.95, lmin=.5, lmax=.98, spread=.94, stops=[(0, c * k), (.6, c), (1, np.minimum(c * 1.08, .8))], stops2=[(0, c * k), (1, c)]); d.update(q); return d
def fluff(c, **q): return hair(c, .90, n=84, w=1.9, clumps=6, pinch=.42, wave=5, waves=1.3, lean=.06, lmin=.7, tint=.08, **q)
LAD = np.geomspace(.026, .50, 11); TINT = lambda l: np.array([1.14, .98, .77]) if l > .12 else np.array([1.16, .975, .78])
ROWS = [hair(TINT(l) * l) for l in LAD] + [fluff((.66, .605, .49)), fluff((.60, .53, .395)), fluff((.52, .44, .31)), hair((.60, .54, .43)), hair((.30, .265, .215))]


class Seal(Animal):
    atlas = WC; nrow = 16; slot = '_fur'; bones = {'root': (np.zeros(3), np.array([0, 0, .1]), None)}; jl = (.75, 1.2); scatter = .13; fh = .009; fstep = .008; s = 1.

    def __init__(s, kind):
        s.kind = kind; p = s.p = KIND[kind]; s.pup = kind == 'pup'; s.bull = kind[:4] == 'bull'; s.sd = sum(map(ord, kind)); q = os.path.join(C, 'seal_bcl.npz')
        if not os.path.exists(q):
            V, F, _ = scans.load('seal_bcl'); import trimesh; m = trimesh.Trimesh(V, F, process=False); m.merge_vertices(merge_tex=True, merge_norm=True); V, F = np.asarray(m.vertices), np.asarray(m.faces).astype('i8'); P = np.stack([-V[:, 1], V[:, 0], V[:, 2]], 1); P -= [(P[:, 0].min() + P[:, 0].max()) / 2, (P[:, 1].min() + P[:, 1].max()) / 2, P[:, 2].min()]; P /= np.ptp(P[:, 0]); P, F = U.poisson(*U.sample(P, F, .0022)[:2], 9, samples=1.2); print('seal surface', len(P), len(F), P.min(0), P.max(0)); np.savez(q, V=P, F=F)
        z = np.load(q); P, F = z['V'], z['F'].astype('i8'); h = P - HJ; s.h = h; x, y, z_ = h.T; sm = np.exp(-((np.linalg.norm((np.stack([x, np.abs(y), z_], 1) - [.109, .046, .04]), axis=1)) / .034) ** 4); P = U.smooth(P, F, sm, 260, .7) # the sculptor's eye holes closed
        nb = S(.02, -.04, x) * S(-.30, -.16, z_ + x) * (np.abs(y) < .13); P = U.smooth(P, F, nb * (.45 if s.bull else .8), 400, .7); mz = S(.05, .09, x) * S(.03, -.02, z_); P = U.smooth(P, F, mz * (.5 if s.pup else .75), 60, .6); sm = S(.03, .07, x) * S(.16, .12, x) * S(-.03, -.05, z_); P = U.smooth(P, F, sm, 160, .6); h = P - HJ
        B = bones(SRC); J = dict(p['j']); a, b = np.radians(p['yaw']), np.radians(-p['pitch']); Rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]]); Ry = np.array([[np.cos(b), 0, -np.sin(b)], [0, 1, 0], [np.sin(b), 0, np.cos(b)]]); s.R = Rz @ Ry; s.o = np.array(J['head']); s.ks = p['hs']; J['head_t'] = s.o + s.R @ (np.array(SRC['head_t']) - HJ) * s.ks; D = bones(J); gt, gn, gl = p['g']; g = dict(pelvis=gt * .94, spine_01=gt, spine_02=gt, chest=gt, neck_01=(gt + gn) / 2, neck_02=gn, head=s.ks)
        for e in '_l', '_r': g['arm' + e], g['hand' + e], g['foot' + e] = gl, gl, gl
        O, W, names = refit(P, F, B, D, g); i = names.index('head'); r = S(-.10, .03, x + .45 * (z_ + .02)) * S(-.20, -.11, z_) ; O = O * (1 - r[:, None]) + s.hx(h) * r[:, None]; O = U.smooth(O, F, S(.97, .8, r) * S(.0, .25, r + W[:, [names.index(q) for q in ('neck_01', 'neck_02', 'chest', 'spine_01', 'spine_02', 'pelvis')]].sum(1)), 40, .5); s.W0, s.n0, s.D = W, names, D; s.hd = r
        # the trunk rests on the ground: wide and flat below
        t = .085 * (gt / 1.4); dz = O[(np.abs(P[:, 0] + .05) < .12) & (np.abs(P[:, 1]) < .06), 2].min() + t * .55; O[:, 2] -= dz; s.o = s.o - [0, 0, dz]; s.D = {q: (a_ - [0, 0, dz], b_ - [0, 0, dz], c_) for q, (a_, b_, c_) in D.items()}; print('  sunk by', round(float(dz), 3)); O[:, 2] = np.where(O[:, 2] < t, t * np.exp(np.clip((O[:, 2] - t) / t, -8, 0)), O[:, 2]); s.lift0 = 0
        N = U.vnormals(O, F); nk = W[:, names.index('neck_01')] + W[:, names.index('neck_02')] + .55 * W[:, names.index('chest')] * S(.02, .14, P[:, 0]) + .5 * W[:, i] * S(.0, -.10, x); nk = np.clip(nk, 0, 1) * (1 - S(-.06, .02, x) * r) * S(-.9, -.2, N[:, 2]); u = P @ nrm(np.array([.55, 0, .83])); sc = P / 1.; ph = u / .034 + 1.5 * noise(sc, .11, s.sd + 3, 2) + .5 * noise(sc, .04, s.sd + 4, 2); w1 = np.abs((ph % 1) - .5) * 2; am = S(-.35, .35, noise(sc, .07, s.sd + 5, 2)); ph2 = u / .017 + 2.2 * noise(sc, .07, s.sd + 6, 2); w2 = np.abs((ph2 % 1) - .5) * 2; dsp = -(np.exp(-(w1 / .28) ** 2) * am + .35 * np.exp(-(w2 / .35) ** 2) * S(0, .4, noise(sc, .06, s.sd + 7, 2))) * p['wr'] * 1.6 + .5 * p['wr'] * w1 * am; s.fold = -dsp / p['wr'] * nk; O = U.smooth(O, F, np.clip(nk * 1.4, 0, 1) if s.pup else 0 * nk, 500, .7); O = O + N * (dsp * nk)[:, None]; O = O + N * (.0035 * (p['len'] / 1.8) * noise(O, .16 * p['len'] / 1.8, s.sd + 8, 2) * (1 - r) * S(.02, .10, O[:, 2]))[:, None]
        # nostrils: two slits that close towards each other below
        slit = s.slit(h); O = O - N * (.0052 * s.ks * slit)[:, None]; k = s.ks; s.eyes = []; ay = .0475; rr = (.0235 if s.pup else .0215) / .80 * k * (1.0 if not s.pup else 1.06) * (.92 if s.bull else 1.); a0 = rr * .72; tr = cKDTree(O)
        for sg in (1, -1):
            at = s.hx(np.array([[.108, ay * sg, .041]]))[0]; d, i_ = tr.query(at, k=500); c = O[i_[:80]].mean(0); n = nrm(U.vnormals(O, F)[i_].mean(0) + s.R @ [.20, 0, .10]); e = Eye(c, n, s.R @ [0, 0, 1], rr, a0, a0 * .66, a0 * .60, slant=-.22, lid=.0010 * k / .8, pw=1.9); e.f = e.f * np.sign(e.f @ (s.R @ [1, 0, 0])); O = e.set(O, F, soft=.0095 * k, fold=.0010 * k); s.eyes.append(e)
        s.V, s.F = O, F; s.N = U.vnormals(O, F); s.names = ['root']; s.A = dict(w=np.ones((len(O), 1), 'f4')); s.fields(); s.spots = [(q.c + q.n * q.r, .030 * k, 3.) for q in s.eyes] + [(s.hx(np.array([[.215, 0, -.02]]))[0], .055 * k, 2.)]; s.sizes = dict(tris=70000, tex=4096); s.patch = dict(horn=(.045, .037, .030), black=(.35, .32, .27) if not s.bull else (.12, .10, .08)); s.card_kw = dict(fly=.03, nmix=.10, round_=.25, sink=.0012)

    def hx(s, h, vec=False):
        """head units of the sculpture -> world, with this animal's muzzle"""
        h = np.asarray(h, float)
        if vec: return h @ s.R.T
        x, y, z = h.T; m, br, mw = s.p['m']; q = S(.085, .15, x); x2 = np.where(x > .085, .085 + (x - .085) * m, x); y2 = y * (1 + (mw - 1) * q); z2 = z + br * np.exp(-((x - .150) / .055) ** 2) * S(-.045, .03, z) * np.exp(-(y / .055) ** 2) - (.010 * S(.10, .2, x) if s.bull else 0); return s.o + np.stack([x2, y2, z2], 1) @ s.R.T * s.ks
    def slit(s, h):
        x, y, z = h.T; ay = np.abs(y); a = np.array([.0050, -.021]); b = np.array([.0165, -.001]); d = b - a; L = np.linalg.norm(d); d = d / L; t = np.clip((ay - a[0]) * d[0] + (z - a[1]) * d[1], 0, L); t = t / L; q = np.hypot(ay - a[0] - t * L * d[0] - .003 * np.sin(np.pi * t), z - a[1] - t * L * d[1]); return S(.0052, .0012, q) * (x > .16)

    def zoom(s, P): d, = s.at(P, ['hd']); return 1 + 1.2 * d

    def fields(s):
        V, N, A, h = s.V, s.N, s.A, s.h; n = len(V); x, y, z = h.T; ay = np.abs(y); W = lambda q: s.W0[:, s.n0.index(q)]; k = s.p['len'] / 1.82; A['hd'] = s.hd; D = np.zeros((n, 3))
        for i, q in enumerate(s.n0): a, b = s.D[q][:2]; d = nrm(b - a); D += s.W0[:, i, None] * (d if q[:4] in ('arm_', 'hand', 'foot') else -d)
        hb = s.hx(np.stack([-np.ones(n), .45 * np.sign(y) * S(.0, .02, ay), .25 * S(-.05, .05, z) - .05], 1), 1); D = D * (1 - s.hd[:, None]) + hb * s.hd[:, None]; sc = V / k; pn = np.stack([noise(sc, .10, s.sd + 31 + q, 2) for q in range(3)], 1); D = nrm(D) + .30 * pn + np.array([0, 0, -.18]); fl = np.clip(sum(W(q + e) for q in ('hand', 'foot') for e in ('_l', '_r')), 0, 1); s.fl = fl
        eo = np.minimum(*[q.o(V) for q in s.eyes]); s.eo = eo; no = np.hypot(ay / 1.35, (z + .010) / .95) - .0165; no = np.where(x > .17, no, .05); s.no = no
        L0 = .026 if s.pup else .0085; L = np.full(n, L0); L = L * (1 - .55 * fl); face = s.hd * S(-.07, .12, x); s.face = face; L = L * (1 - face * (.72 if s.pup else .45)); L = np.minimum(L, .0025 + np.maximum(eo, 0) * .45 + (s.hd < .5)); L = np.minimum(L, .0022 + np.maximum(no, 0) * s.ks * .5 + (s.hd < .5)); L = np.maximum(L, .003); lift = np.where(L > .015, 11, 8.); bare = np.maximum.reduce([S(.0012, .0003, eo) * (s.hd > .3), S(.0012, -.0004, no), (V[:, 2] < .012 * k) * (N[:, 2] < -.6) * 1.]); A.update(D=nrm(D), L=L, lift=lift, bare=bare)
        A['W'] = np.interp(L, [.003, .009, .026], [.0060, .0110, .0170]) * (1 if s.pup else 1.25); A['cov'] = np.interp(L, [.003, .009, .026], [1.9, 2.0, 5.]) * np.where(s.pup, 1.5, 1.); A['hold'] = np.full(n, .12 if s.pup else .16); A['hug'] = np.full(n, .03 if s.pup else .05); A['roll'] = np.full(n, 3. if s.pup else 5.); A['curl'] = np.full(n, .12 if s.pup else .05); A['droop'] = np.full(n, .10 if s.pup else 0.); A['bend'] = np.full(n, .5); s.tone(V, N, sc, k); s.paint()

    def tone(s, V, N, sc, k):
        """albedo of the coat as one smooth map with hair-broken spots, then the two nearest tones of the ladder"""
        n = len(V); up = N[:, 2]; nz = lambda a, i, o=3: noise(sc, a, s.sd + i, o); wp = np.stack([nz(.03, 50 + i, 2) for i in range(3)], 1) * .010; P2 = sc + wp; nw = lambda a, i, o=2: noise(P2, a, s.sd + i, o); back = S(-.5, .85, up + .35 * nz(.3, 12)); R = np.zeros((n, 16)); fine = .30 * nz(.006, 60, 2)
        if s.pup:
            t = np.clip(.45 + .8 * nz(.10, 21) - .35 * back + .5 * S(.10, .02, V[:, 2]), 0, 1); R[:, 11] = np.maximum(0, 1 - 2 * t); R[:, 12] = 1 - np.abs(2 * t - 1); R[:, 13] = np.maximum(0, 2 * t - 1) * .8; sh = np.maximum(s.face, s.fl); R[:, 11:14] *= (1 - sh)[:, None]; R[:, 14] = sh; g = np.clip(s.face * S(.08, .20, s.h[:, 0]) * (.50 + .8 * nz(.012, 5)) + s.fl * .25 * (1 + nz(.03, 6)), 0, .8); R[:, 15] = g; R[:, 14] *= 1 - g; s.lum = None; s.spot = 0 * up
        else:
            clus = S(-.25, .45, nz(.26, 13, 2)); s1 = S(.41, .63, nw(.050, 14) + fine * .4 + .16 * clus); s2 = S(.40, .60, nw(.030, 15) + fine * .6 + .20 * clus); s3 = S(.44, .60, nw(.014, 16) + fine * .8 + .20 * clus); sp = np.clip(np.maximum.reduce([s1, .9 * s2, .75 * s3]), 0, 1); s.spot = sp
            if s.bull: base = .046 + .018 * nz(.4, 17) + .085 * S(.45, -.80, up + .35 * nz(.2, 12) + .2 * nz(.05, 25)); pale = .26 + .06 * nz(.05, 18); w = sp * (.75 if s.kind == 'bull_a' else .95) * S(.95, .1, back * .6 + .35 * nz(.35, 19)) * (1 - .8 * s.hd); lum = base * (1 - w) + pale * w; lum = lum * (1 + .5 * s.hd * nz(.05, 20)); lum = np.where(s.fold > .2, lum * (1 - .35 * np.clip(s.fold, 0, 1)), lum)
            else: g = S(-.75, .85, up + .40 * nz(.22, 12) + .22 * nz(.05, 25)); base = (.50 if s.kind == 'cow_a' else .42) * (1 - g) + (.15 if s.kind == 'cow_a' else .115) * g + .03 * nz(.4, 17); dark = .30 * base * (1 + .55 * nz(.07, 18, 2)) + .022; w = sp * (.55 + .45 * S(.9, .0, up)) * (1 - .55 * s.hd); lum = base * (1 - w) + dark * w; lum = lum * (1 - .25 * np.clip(s.fold, 0, 1))
            lum = lum * (1 - .50 * s.fl * (.8 + .5 * nz(.05, 22))) * (1 - .35 * s.face * S(.12, .2, s.h[:, 0])) * np.exp(.10 * nz(.012, 23, 2)); wet = S(.05, .35, nz(.30, 24) + .55 * S(.14, .02, sc[:, 2] ) + .2 * s.fl); s.wet = wet; lum = lum * (1 - .38 * wet); s.lum = np.clip(lum, .024, .52); q = np.interp(np.log(s.lum), np.log(LAD), np.arange(11.))
            for i in range(11): R[:, i] = np.maximum(0, 1 - np.abs(q - i))
        s.A['row'] = R + 1e-9

    def paint(s):
        A, V, h = s.A, s.V, s.h; n = len(V); x, y, z = h.T; RC = rowcol(s.atlas, 16) if os.path.exists(s.atlas + '_BaseColor.png') else np.full((16, 3), .3); col = (A['row'] / A['row'].sum(1, keepdims=True)) @ RC; mix = lambda c, w: col * (1 - w[:, None]) + np.asarray(c, float) * w[:, None]; k = s.p['len'] / 1.82; n3 = noise(V, .004, 41, 2); wet = 0 * x if s.pup else s.wet; rough = .78 - .15 * wet * S(-.2, .4, n3 + wet - .3); rough = rough * (1 - s.fl) + (.50 if not s.pup else .74) * s.fl; hs = np.full(n, .9) - .2 * wet
        L = U.smooth(V, s.F, 1., 6, .5) - V; cv = (L * s.N).sum(1) / (.0011 * k); cr = S(.10, .6, cv); col = col * (1 - .55 * cr * (1 - .5 * s.pup))[:, None]
        ear = np.exp(-((np.hypot(x - .030, (z - .018) * 1.2)) / .0052) ** 4) * (s.hd > .5); col = mix((.02, .016, .014), ear * .9)
        rim = S(.0045 * s.ks, .0008, s.eo) * (s.hd > .3); tear = np.exp(-((z - (.030 - .55 * (x - .118))) / .008) ** 2) * S(.112, .122, x) * S(.165, .128, x) * (np.abs(y) > .02) * s.hd; col = mix((.018, .014, .012), np.clip(rim * .95, 0, 1)); col = col * (1 - (.45 if s.pup else .55) * tear)[:, None]; rough = rough * (1 - rim) + .22 * rim; rough = rough * (1 - .35 * tear); hs = hs * (1 - rim)
        no = S(.0010, -.0010, s.no); a, b, _ = cells(V, .0022, 5).T; col = mix(np.array((.024, .020, .018)), no * (.92 if s.pup or s.bull else .75)); rough = rough * (1 - no) + (.44 + .10 * a) * no; hs = hs * (1 - no); sl = s.slit(h); col = mix((.004, .003, .003), S(.4, .9, sl)); lip = S(.12, .45, cv) * (s.hd > .5) * S(.10, .15, x) * S(-.030, -.045, z); col = mix((.030, .022, .020), lip * .85); rough = rough * (1 - lip * .5)
        fr = .5 + .5 * noise(V * 1., .010, 43, 2); rough = rough + s.fl * .06 * (fr - .5); A.update(col=np.clip(col, .008, .8), rough=np.clip(rough, .18, .92), hs=hs)

    def eye_tex(s): return eye_disc(384, (.020, .012, .008), (.006, .004, .003), (.46, .50, 2.), np.random.default_rng(5), sclera=(.016, .010, .009), rad=1.0, fibre=.4, shadow=.35)
    def parts(s, rng, lod):
        o = s.eyeparts(lod); k = s.ks / .8; t = cKDTree(s.V); r2 = np.random.default_rng(3)
        for sg in (1, -1):
            for i in range(26): # whiskers
                a, b = i % 6, i // 6; p0 = s.V[t.query(s.hx(np.array([[.200 - .010 * a, (.030 + .0045 * a) * sg, -.022 - .0075 * b]]))[0])[1]]; l = r2.uniform(.045, .095) * k * (.8 if s.pup else 1.) * (1.1 - .06 * b); d = nrm(s.R @ (np.array([.10 - .20 * a, .95 * sg, -.10 - .12 * b]) + r2.normal(0, .09, 3))); q = np.linspace(0, 1, 7)[:, None]; pt = p0 - d * .002 + q * l * d + q ** 2 * l * (s.R @ np.array([-.18, 0, -.26])); o.append((PT.tube(pt, .00042 * k * (1 - q[:, 0]) ** .7 + .00008, PT.PATCH['black'], 4), 'root'))
            for i in range(4): p0 = s.V[t.query(s.hx(np.array([[.112 + .004 * i, (.036 + .003 * i) * sg, .066]]))[0])[1]]; q = np.linspace(0, 1, 5)[:, None]; l = r2.uniform(.02, .04) * k; o.append((PT.tube(p0 + q * l * (s.R @ nrm(np.array([.25, .5 * sg, .8]))) + q ** 2 * l * (s.R @ np.array([-.35, .2 * sg, -.1])), .0003 * k * (1 - q[:, 0]) ** .7 + .00006, PT.PATCH['black'], 4), 'root'))
        for q in ('hand', 'foot'):
            for e in ('_l', '_r'): # nails at the digit tips
                i = s.n0.index(q + e); m = s.W0[:, i] > .8; a, b = s.D[q + e][:2]; d = nrm(b - a); P, N = s.V[m], s.N[m]; sd = nrm(np.cross(d, [0, 0, 1.])); u, w = P @ d, P @ sd; lo, hi = np.percentile(w[u > np.percentile(u, 60)], [2, 98])
                for f in np.linspace(.08, .92, 5):
                    c = np.abs(w - (lo + f * (hi - lo))) < (hi - lo) * .06; c = np.nonzero(c)[0]
                    if len(c) < 5: continue
                    c = c[np.argsort(-u[c])[:12]]; tip = P[c].mean(0); z_ = np.array([0, 0, 1.]); L = (.030 if q == 'hand' else .016) * s.p['g'][2] / 1.15 * (1 if not s.pup else 1.); pt = np.array([tip - d * L * .45 + z_ * .15 * L, tip + z_ * .16 * L, tip + d * L * .4 + z_ * .06 * L, tip + d * L * .8 - z_ * .22 * L]); pt[:, 2] = np.maximum(pt[:, 2], .003); o.append((PT.tube(pt, np.array([.13, .13, .10, .02]) * L, PT.PATCH['horn'], 8, squash=1.3), 'root'))
        return o


if __name__ == '__main__':
    a = sys.argv[1:]; fast = '--fast' in a; a = [x for x in a if x != '--fast']
    if a[0] == 'atlas': coat.atlas(WC, ROWS, 8, 256, 256, seed=9, rough=[.72] * 11 + [.80] * 5, nstr=.7, gain=1.3); sys.exit()
    s = Seal(a[0]); nm = 'seal_pup' if a[0] == 'pup' else 'grey_seal_' + a[0]
    if 'skin' in a: s.skin(nm, fast)
    if 'glb' in a: s.static(os.path.join(os.environ.get('PR_OUT', OUT), nm + '.glb'), nm, nm, 190000 if not fast else 90000)

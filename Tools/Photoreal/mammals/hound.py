"""Norwegian elkhound: the akita by Stereocat (scans.json) moved onto the game's own hound skeleton, tail closed over the back, elkhound coat.
python hound.py atlas | [skin] [lods] [view:<pose> ...] [--fast]"""
import os, sys, numpy as np
from anim import *
from groom import Guides
import scans
from fuse import Eye
WC = os.path.join(C, 'hound_fur')


def _bones():
    src = open(os.path.join(ROOT, 'Tools/Hound/build_hound.py')).read(); i = src.index('SPINE = ['); j = src.index('# --- the body: metaballs')

    class V(np.ndarray): # stands in for mathutils.Vector
        def __new__(c, a): return np.asarray(a, float).view(c)
        x = property(lambda s: float(s[0])); y = property(lambda s: float(s[1])); z = property(lambda s: float(s[2]))
    ns = {'V': V}; exec(src[i:j], ns); return {n: (np.array(h, float), np.array(t, float), q) for n, h, t, q in ns['bones']()}
BONES = _bones()
SA = dict(pelvis=(-.42, 0, .62), spine_01=(-.22, 0, .64), spine_02=(-.047, 0, .645), chest=(.097, 0, .65), neck_01=(.236, 0, .607), neck_02=(.29, 0, .71), head=(.342, 0, .812), jaw=(.404, 0, .775), tail_01=(-.44, 0, .665), tail_02=(-.44, 0, .72), tail_03=(-.38, 0, .77), tail_04=(-.27, 0, .77),
          ear=(.325, .085, .905), scapula=(.137, .08, .68), upperarm=(.236, .10, .507), forearm=(.093, .105, .364), hand=(.10, .092, .103), toe_f=(.150, .097, .030), thigh=(-.43, .09, .55), shin=(-.355, .11, .395), foot=(-.49, .097, .197), toe_h=(-.480, .105, .032))  # joints of the akita, height 1
TA = dict(head=(.545, 0, .82), jaw=(.51, 0, .75), tail_04=(-.2, 0, .74), ear=(.359, .105, .99), toe_f=(.205, .097, .012), toe_h=(-.423, .105, .012))
HK = .84; HA, HW = np.array(SA['head']), BONES['head'][0]  # the head keeps its shape: akita head units -> world
hw = lambda P: HW + (np.asarray(P, float) - HA) * HK
ha = lambda P: HA + (np.asarray(P, float) - HW) / HK


def raw():
    """akita on the hound's joints, one closed surface. V, F, tag 0 body 1 head 2 tail"""
    p = os.path.join(C, 'hound_raw.npz')
    if os.path.exists(p): z = np.load(p); return z['V'], z['F'], z['tag']
    V, F, _ = scans.load('akita'); P = np.stack([-(V[:, 1] - 100), V[:, 0] - 100, V[:, 2]], 1) / 100; F = F.astype('i8'); B = {}
    for n, (h, t, par) in BONES.items():
        k = n[:-2] if n[-2:] in ('_l', '_r') else n; m = np.array([1, -1 if n.endswith('_r') else 1, 1.])
        if k == 'root': B[n] = (h, t, par); continue
        ch = dict(pelvis='spine_01', spine_01='spine_02', spine_02='chest', chest='neck_01', neck_01='neck_02', neck_02='head', tail_01='tail_02', tail_02='tail_03', tail_03='tail_04', scapula='upperarm', upperarm='forearm', forearm='hand', hand='toe_f', thigh='shin', shin='foot', foot='toe_h').get(k); B[n] = (np.array(SA[k]) * m, np.array(SA[ch] if ch else TA[k]) * m, par)
    D = {}
    for n in B: # the target runs from joint to joint like the source
        k = n[:-2] if n[-2:] in ('_l', '_r') else n; kid = [q for q in BONES if BONES[q][2] == n and np.allclose(B[q][0], B[n][1])]; D[n] = (BONES[n][0], BONES[kid[0]][0] if kid else BONES[n][1], BONES[n][2])
    names = [b for b in B if b != 'root' and b[:4] != 'tail']; v, f = simplify(P, F, 26000); W = heat(v, f, B, names); d, i = cKDTree(v).query(P, k=8, workers=8); w = np.maximum(1 - d / (d[:, -1:] + 1e-6), 1e-4) ** 2 / (d + 1e-3); W = (W[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1); I = names.index
    r = S(.29, .37, P[:, 0] + .10 * (P[:, 2] - .80)) * S(.62, .73, P[:, 2] + .25 * (P[:, 0] - .36)); hd = [I(q) for q in ('head', 'jaw', 'ear_l', 'ear_r')]; W[:, hd[0]] = W[:, hd].sum(1); W[:, hd[1:]] = 0; T = np.zeros_like(W); T[:, hd[0]] = 1; W = W * (1 - r[:, None]) + T * r[:, None]; q = np.linspace(0, 1, 1)
    g = {n: .74 for n in names}; g.update(pelvis=.70, spine_01=.71, spine_02=.71, chest=.70, neck_01=.66, neck_02=.68); g.update({n + '_' + e: k for n, k in dict(scapula=.68, upperarm=.70, forearm=.78, hand=.86, toe_f=.86, thigh=.70, shin=.76, foot=.84, toe_h=.86).items() for e in 'lr'}); O = W[:, hd[0]][:, None] * hw(P); rest = [n for n in names if n != 'head' and n != 'jaw' and n[:3] != 'ear']; O += U.bonefit(P, W[:, [I(n) for n in rest]], rest, B, D, g); O /= W.sum(1, keepdims=True)
    O = U.smooth(O, F, S(.98, .85, r) * S(.05, .12, P[:, 2]), 90, .6); N = U.vnormals(O, F); tail = (P[:, 0] < -.175) & (P[:, 2] > .640 + .045 * np.clip((P[:, 0] + .44) / .24, 0, 1)) & ((np.abs(P[:, 1]) < .085) | (P[:, 2] > .70)); tail |= (P[:, 0] < -.14) & (P[:, 0] > -.43) & (P[:, 2] > .60) & (np.abs(P[:, 1]) < .13) & (N[:, 2] < .30 * S(.05, .10, np.abs(P[:, 1])) * 0 + .15) & (P[:, 2] > .655); pits = np.exp(-(((P[:, 0] - .497) / .020) ** 4 + ((P[:, 2] - .802) / .016) ** 4)); O = U.smooth(O, F, .5 * pits * (P[:, 0] < .518), 12, .5); k = ~tail; h = W[:, hd[0]] > .6; p1, n1 = U.thin(O[k & h], N[k & h], .0006)[:2]; p2, n2 = U.thin(O[k & ~h], N[k & ~h], .0015)[:2]; v, f = U.tube(TAIL, TR, 40); q, m = U.sample(v, f, .0016); a = q[:, 2] > .468; Pp, Nn, T = np.r_[p1, p2, q[a]], np.r_[n1, n2, m[a]], np.r_[np.full(len(p1), 1), np.full(len(p2), 0), np.full(a.sum(), 2)]; V, F = U.poisson(Pp, Nn, 11, samples=1.); tg = T[cKDTree(Pp).query(V, workers=8)[1]]; rj = np.exp(-(np.linalg.norm(V - [-.215, 0, .468], axis=1) / .075) ** 4); V = U.smooth(V, F, rj, 200, .65); print('fused', len(V), len(F), V.min(0).round(3), V.max(0).round(3)); np.savez(p, V=V, F=F.astype('i4'), tag=tg.astype('i1')); return V, F, tg


def spline(P, n):
    from scipy.interpolate import CubicSpline
    P = np.array(P, float); t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; return CubicSpline(t, P)(np.linspace(0, t[-1], n))


# the tail runs along its own bones, then closes the ring to the left
TAIL = spline([(-.200, 0, .438), (-.235, 0, .462), (-.266, 0, .515), (-.252, .004, .568), (-.212, .010, .592), (-.170, .016, .588), (-.140, .026, .562), (-.142, .038, .528), (-.172, .048, .508), (-.205, .052, .520)], 90); TR = np.interp(np.linspace(0, 1, 90), [0, .12, .5, .9, 1], [.024, .021, .017, .011, .003]); TT = nrm(np.gradient(TAIL, axis=0)); TC = np.array([-.200, .02, .545])
GUIDES = [ # pos, dir, length mm, lift deg
 ((.535,0,.601),(-1,0,.1),3,12),((.500,0,.609),(-1,0,.25),5,12),((.50,.024,.582),(-1,.1,-.12),6,12),((.525,.020,.565),(-1,.15,-.25),5,14),((.47,.026,.57),(-1,.15,-.35),9,14),((.47,0,.622),(-.8,0,.6),6,14),
 ((.445,.018,.645),(-.9,.1,.35),10,16),((.41,0,.660),(-1,0,.05),15,18),((.375,0,.660),(-1,0,-.15),24,22),((.445,.040,.632),(-.7,.6,.35),9,14),((.44,.042,.605),(-.9,.3,-.25),11,16),((.415,.053,.60),(-.85,.3,-.35),21,24),
 ((.395,.05,.57),(-.7,.25,-.65),32,28),((.43,.035,.55),(-.85,.15,-.5),17,20),((.47,0,.535),(-1,0,-.15),9,16),((.42,0,.530),(-.8,0,-.6),24,24),
 ((.372,.060,.718),(-.05,0,1),7,14),((.362,.064,.690),(-.25,.05,1),9,12),((.352,.062,.660),(-.55,.1,.75),15,16),((.390,.040,.672),(0,-.1,1),8,14),((.376,.058,.675),(.25,.45,.8),20,30),((.382,.055,.650),(.2,.5,.75),22,32),
 ((.33,0,.637),(-.75,0,-.55),56,40),((.275,0,.582),(-.85,0,-.45),70,40),((.350,.058,.59),(-.6,.35,-.65),48,38),((.325,.061,.545),(-.6,.3,-.72),64,42),((.27,.074,.48),(-.65,.25,-.75),66,34),((.375,0,.485),(-.30,0,-.95),58,42),((.335,.03,.44),(-.30,.15,-.95),70,40),((.375,.045,.52),(-.45,.3,-.8),56,42),
 ((.30,0,.39),(-.3,0,-.95),66,32),((.27,.05,.37),(-.4,.1,-.9),54,24),((.25,0,.31),(-.6,0,-.8),46,22),((.205,0,.512),(-1,0,-.05),58,22),((.21,.04,.488),(-.95,.2,-.25),52,17),
 ((.12,0,.488),(-1,0,0),48,14),((.03,0,.482),(-1,0,0),44,13),((-.06,0,.476),(-1,0,0),44,13),((-.16,0,.474),(-1,0,-.15),48,16),((.08,.05,.475),(-.95,.12,-.3),44,13),((-.10,.05,.465),(-.95,.12,-.3),42,13),
 ((.08,.092,.40),(-.88,0,-.46),40,13),((-.04,.075,.40),(-.92,0,-.36),36,13),((.10,.075,.31),(-.85,0,-.52),44,17),((.02,.06,.30),(-.85,0,-.5),50,28),((.12,0,.262),(-.85,0,-.5),50,30),((.0,0,.29),(-.8,0,-.55),58,36),((-.06,0,.312),(-.8,0,-.5),52,36),
 ((.225,.088,.42),(-.6,0,-.8),42,16),((.215,.086,.35),(-.45,0,-.9),32,15),((.245,.07,.31),(-.3,0,-.95),30,15),((.160,.085,.285),(-.6,0,-.8),32,20),((.19,.04,.30),(-.4,0,-.9),24,15),
 ((.200,.079,.20),(-.12,0,-1),19,10),((.160,.081,.21),(-.6,.1,-.8),34,28),((.166,.077,.13),(-.5,.1,-.85),26,24),((.195,.074,.10),(0,0,-1),15,10),((.172,.075,.075),(-.3,0,-.95),13,18),((.180,.095,.18),(-.2,.1,-1),19,11),((.180,.062,.18),(-.2,-.1,-1),17,11),
 ((.215,.072,.042),(.55,0,-.8),10,14),((.240,.072,.026),(.8,0,-.55),8,14),((.225,.095,.018),(.3,.4,-.85),9,18),((.200,.071,.008),(-.3,0,-1),8,20),
 ((-.15,.090,.41),(-.75,0,-.65),42,16),((-.13,.088,.33),(-.6,0,-.8),34,15),((-.10,.083,.27),(-.5,0,-.85),26,14),((-.19,.088,.32),(-.7,.05,-.7),42,20),((-.225,0,.45),(-.85,0,-.5),60,28),((-.245,.05,.39),(-.8,.15,-.6),78,44),((-.238,.06,.31),(-.65,.15,-.75),82,42),((-.225,.075,.24),(-.55,.1,-.8),58,34),
 ((-.17,.04,.30),(-.3,-.1,-1),26,15),((-.17,.088,.21),(-.45,0,-.9),25,13),((-.215,.085,.17),(-.4,0,-.9),21,13),((-.262,.076,.135),(-.25,0,-1),17,14),((-.222,.076,.12),(0,0,-1),15,11),((-.256,.072,.07),(-.2,0,-1),15,18),((-.228,.072,.07),(.1,0,-1),10,11),
 ((-.215,.072,.040),(.55,0,-.8),10,14),((-.200,.072,.025),(.8,0,-.55),8,14),((-.215,.095,.018),(.3,.4,-.85),9,18),((-.240,.071,.008),(-.3,0,-1),8,20)]
G_ = Guides(GUIDES)
ZU = lambda x: np.interp(x, [.44, .449, .478, .51, .527], [.797, .793, .778, .7765, .785]); ZL = lambda x: np.interp(x, [.449, .455, .487, .515, .520], [.793, .773, .760, .763, .766])  # upper and lower lip line, akita units

# hairs: pale with a black tip. rows 0-9 run from silver to the saddle
def band(t):
    lo, hi = np.array((.40, .365, .305)), np.array((.135, .122, .104)); c = lo * (hi / lo) ** t; k = np.array((.030, .027, .025)); a = .94 - .32 * t; return dict(n=96, w=1.7, n2=90, w2=1.8, len2=.76, clumps=12, pinch=.17, wave=2., waves=1., tint=.09, deep=.90, root=.95, lmin=.72, lmax=.99, spread=.96, lean=.04, jit=.10, plain=.55 - .50 * t, stops=[(0, c), (max(a - .30, .1), c * 1.08), (a, k * 2.2), (min(a + .12, .99), k), (1, k)], stops2=[(0, c * .95), (1, c)])
def plain(c, **q): c = np.array(c); d = dict(band(0), plain=0, tint=.10, stops=[(0, c * .88), (.5, c), (1, c * 1.08)], stops2=[(0, c * .84), (1, c * .96)]); d.update(q); return d
ROWS = [band(t) for t in np.linspace(0, 1, 10)] + [plain((.47, .425, .345)), plain((.41, .355, .265)), plain((.52, .48, .405)), plain((.028, .024, .0215), tint=.2, lmin=.5), plain((.052, .044, .037), tint=.2, lmin=.5), plain((.13, .115, .097), tint=.3, lmin=.5)]


class Hound(Animal):
    atlas = WC; nrow = 16; slot = '_fur'; jl = (.80, 1.16); scatter = .09; bones = BONES; fstep = .0035; s = 1.
    hair = (('streak', .018, .0010, 13), ('fine', .009, .00045, 9))

    def __init__(s):
        V, F, s.tag = raw(); F = F.astype('i8'); s.h = ha(V); N = U.vnormals(V, F); s.eyes = []; at0 = hw((.428, .043, .857)); d, i = cKDTree(V).query(at0, k=600); n = nrm(N[i].mean(0) + np.array([.15, .15, 0])); at = V[i[:60]].mean(0)
        e = Eye(at, n, (0, 0, 1), .0128, .0112, .0062, .0054, slant=-.30, lid=.0009)
        for q in (e, e.mirror()): V = q.set(V, F, soft=.0055, fold=.0007); s.eyes.append(q)
        s.V, s.F = V, F; s.N = U.vnormals(V, F); s.A = {}; s.skel(); s.fields(); s.spots = [(q.c + q.n * q.r, .016, 3.) for q in s.eyes] + [(hw((.52, 0, .79)), .034, 2.2)] + [(BONES[t][0] + [.012, 0, -.01], .035, 1.5) for t in ('toe_f_l', 'toe_f_r', 'toe_h_l', 'toe_h_r')]; s.sizes = dict(tris=70000, tex=4096); s.patch = dict(horn=(.020, .017, .015), black=(.010, .009, .0085), tooth=(.55, .49, .37), tongue=(.42, .16, .15)); s.card_kw = dict(fly=.05, nmix=.12, round_=.22, sink=.0010)

    def ears(s):
        x, y, z = s.h.T; a = np.abs(y); return S(0, .055, (z - .940 + (a - .042) * .62) * (z > .86) * (a > .036) * (x > .24)), None
    def weights(s, W, names):
        x, y, z = s.h.T; I = names.index; hd = S(.31, .37, x + .10 * (z - .80)) * S(.64, .74, z + .25 * (x - .36)); below = S(.0015, -.0025, z - np.where(x > .449, ZU(x) - .003, .793 - .9 * (.449 - x))); j = below * S(.385, .462, x) * S(.60, .70, z); T = np.zeros_like(W); T[:, I('jaw')] = j; T[:, I('head')] = 1 - j; K = W.copy(); K[:, [I('jaw'), I('ear_l'), I('ear_r')]] = 0; K /= np.maximum(K.sum(1, keepdims=True), 1e-6); W = K * (1 - hd)[:, None] + T * hd[:, None]; e, _ = s.ears(); e = S(.05, .5, e); E = np.zeros_like(W); E[y > 0, I('ear_l')] = 1; E[y <= 0, I('ear_r')] = 1; W = W * (1 - e[:, None]) + E * e[:, None]
        t = s.tag == 2; i = cKDTree(TAIL).query(s.V, workers=8)[1]; jt = [np.linalg.norm(TAIL - BONES[f'tail_0{k}'][0], axis=1).argmin() for k in (1, 2, 3, 4)]; X = np.zeros_like(W); u = i.astype(float); c = np.stack([S(jt[k] - 5, jt[k] + 5, u) for k in range(4)], 1); X[:, I('pelvis')] = 1 - c[:, 0]
        for k in range(4): X[:, I(f'tail_0{k + 1}')] = c[:, k] - (c[:, k + 1] if k < 3 else 0)
        return np.where(t[:, None], X, W)

    def zoom(s, P): d, = s.at(P, ['hd']); return 1 + .9 * d + .35 * S(.09, .04, P[:, 2])

    def fields(s):
        V, N, A, h = s.V, s.N, s.A, s.h; n = len(V); X, Y, Z = h.T; ay = np.abs(Y); sy = np.sign(Y + 1e-9); x, y, z = V.T; W = lambda q: A['w'][:, s.names.index(q)]; hd = np.clip(W('head') + W('jaw') + W('ear_l') + W('ear_r'), 0, 1) * (s.tag != 2); A['hd'] = hd; u, w = .72 * (X - .424), .72 * (Z - .857); n1, n2, n3 = noise(V, .085, 1, 3), noise(V, .035, 2, 2), noise(V, .012, 3, 2); tail = s.tag == 2
        D, a = G_(V); L, lift = a[:, 0] / 1000, a[:, 1] * .55; body = 1 - S(-.11, -.05, u) * hd; ruff = S(.20, .27, x) * S(.33, .42, z) * body; crest = S(.35, .9, N[:, 2]) * S(.15, .22, x) * body; L = L * (1 + .02 * body) * (1 - .30 * crest) * (1 + .05 * ruff); lg = S(.27, .20, z); L = L * (1 - .20 * lg - .25 * S(.075, .045, z)); lift = np.minimum(lift, 20) * (1 + .3 * ruff)
        f = np.stack([-1 + 0 * u, .30 * sy * S(.0, .02, ay), .16 * S(-.02, .03, w) - .12 * S(-.01, -.04, w)], 1); hf = (S(-.105, -.045, u) * hd); D = D * (1 - hf[:, None]) + f * hf[:, None]; fl = .0032 + .0022 * S(.05, .015, u) + .0060 * S(.012, -.018, u) + .026 * S(-.004, -.055, u) * S(.040, .0, w); fl = np.where(w > .012, np.minimum(fl, .0050 + .006 * S(.0, -.03, u) + .016 * S(-.030, -.075, u)), fl); chin = S(-.055, -.075, w) * S(.05, -.02, u); fl = fl + .012 * chin; L = L * (1 - hf) + fl * hf; lift = lift * (1 - hf) + (9 + 7 * S(-.005, -.055, u)) * hf
        e, _ = s.ears(); on = e > .05; inner = on & (N[:, 0] * .8 + N[:, 1] * sy * .35 > .30); tipn = S(.055, .11, Z - .87); L = np.where(on, np.where(inner, .012 * (1 - .65 * tipn) + .003, .0055), L); D = np.where(on[:, None], np.where(inner[:, None], np.stack([.35 + 0 * u, sy * .75, .8 + 0 * u], 1), np.stack([-.1 + 0 * u, sy * .15, 1. + 0 * u], 1)), D); lift = np.where(on, np.where(inner, 16, 7), lift); tuft = S(.0, .12, e) * S(.30, .12, e) * inner; L = L + .010 * tuft
        eo = np.minimum(*[q.o(V) for q in s.eyes]); s.eo = eo; L = np.minimum(L, .0018 + np.maximum(eo, 0) * .35 + (hd < .5)); no = (np.linalg.norm((np.stack([X, ay, Z], 1) - [.533, 0, .8195]) / [.0165, .0232, .0185], axis=1) - 1) * .0165; no = np.where(X > .515, no, .05); s.no = no; L = np.minimum(L, .0022 + np.maximum(no, 0) * .30 + (hd < .5)); zu, zl = ZU(X), ZL(X); inside = (X > .447) & (Z < zu + .0005) & (Z > zl + .0008) & (Z < .80); s.inside = inside; ld = np.where(X > .444, np.minimum(np.abs(Z - zu), np.abs(Z - zl)), .05) * (hd > .5); s.ld = np.where(hd > .5, ld, .05); L = np.where(hd > .5, np.minimum(L, .0022 + s.ld * .5), L)
        d, i = cKDTree(TAIL).query(V, workers=8); t = i / (len(TAIL) - 1); r = nrm(V - TAIL[i]); out = nrm(TAIL[i] - TC); o = (r * out).sum(1); LT = (.072 - .006 * S(-.3, .8, o)) * (1 - .35 * S(.75, 1, t)) * (.72 + .28 * S(0, .12, t)); D = np.where(tail[:, None], nrm(TT[i] * 1. + r * .55 + out * .25), D); L = np.where(tail, LT, L); lift = np.where(tail, 30, lift)
        pad = (z < .012) & (N[:, 2] < -.35) & (hd < .5); bare = np.maximum.reduce([inside * 1., S(.0010, .0002, eo) * (hd > .5), S(.0008, -.0004, no), pad * 1., S(.0008, .0002, s.ld)]); A.update(D=nrm(D), L=np.maximum(L, .0028), lift=lift, bare=bare)
        A['W'] = np.interp(L, [.003, .010, .03, .07], [.0045, .0070, .0125, .0180]); A['cov'] = np.interp(L, [.003, .010, .03, .07], [2.4, 3.2, 4.4, 5.0]) * np.where(tail, 2.4, 1.); wl = S(.010, .04, L); A['hold'] = .12 + .26 * wl + .22 * ruff + .5 * S(-.3, -.9, N[:, 2]) * (z > .2) * body + np.where(tail, .60, 0); A['hug'] = .04 + .14 * wl + .06 * ruff + np.where(tail, .26, 0); A['roll'] = 5 + 5 * wl; A['curl'] = .03 + .08 * wl; A['droop'] = .05 * wl; A['bend'] = np.full(n, .6)
        # ---- colour: one smooth tone map 0 silver .. 1 saddle, plus cream and black
        m = lambda a, b, k: a * (1 - k) + b * k; T = np.full(n, .30); T = m(T, .12, S(.40, .27, z + .02 * n1) * .85); T = m(T, .80, S(.375, .455, z + .025 * n1) * S(.23, .15, x + .03 * n1) * S(-.23, -.17, x) * .92); T = m(T, .85, S(.05, .012, ay * .7 + .010 * n1) * S(.44, .47, z) * S(.24, .16, x) * .5); s_ = x + .30 * (z - .42) + .010 * n2; T = m(T, .05, np.exp(-((s_ - .155) / .020) ** 2) * S(.32, .38, z) * .85); T = m(T, .95, np.exp(-((s_ - .112) / .017) ** 2) * S(.33, .39, z) * .75); ru = S(.20, .27, x + .02 * n1) * S(.31, .37, z); T = m(T, .10 + .22 * n1, ru * .9); T = m(T, .80, ru * S(.52, .62, z + .01 * n1) * S(.05, .0, ay * .7) * .7)
        cr = np.maximum(S(.235, .185, z + .012 * n1), S(-.17, -.215, x + .010 * n1) * S(.42, .37, z)) * .95; cr = np.maximum(cr, S(-.35, -.85, N[:, 2] + .15 * n1) * S(.36, .30, z) * (x < .2) * .8); cr = np.where(hd > .5, 0, cr); o2 = o + .25 * n2; T = np.where(tail, .15 + .8 * S(.45, -.1, -o2) * S(.02, .2, t) * .0 + .80 * S(-.35, .35, o2) * S(1.02, .8, t), T); cr = np.where(tail, .75 * S(.35, -.25, o2), cr)
        ft = S(-.055, -.125, u + .020 * n2); hh = hd * (1 - ft); T = m(T, .50 + .15 * n2, hh); T = m(T, .10, hh * S(-.045, -.090, u + .012 * n2) * S(.03, -.01, w) * .9); T = m(T, .25, hh * np.exp(-(((u + .000) / .013) ** 2 + ((w - .020) / .007) ** 2)) * .8)
        bk = hh * S(-.060, .006, u + .012 * n2 + .20 * np.minimum(w + .030, 0)) * (1 - .55 * S(.004, .030, w + .005 * n2) * S(.030, -.01, u)); bk = np.maximum(bk, S(.05, .30, e) * hd * np.where(inner, .25 + .6 * S(.85, .6, np.abs(N[:, 0])), .97)); s.bk = np.clip(bk, 0, .97); s.cr = np.clip(cr, 0, 1); T = np.clip(T + .05 * n2 + .04 * n3, 0, 1); s.T = T
        R = np.zeros((n, 16)); q = T * 9 * (1 - s.bk) + 12 * s.bk # one ladder from silver to the black mask, only neighbours mix
        for k, r_ in enumerate([*range(10), 15, 14, 13]): R[:, r_] = (1 - s.cr * (1 - s.bk)) * np.maximum(0, 1 - np.abs(q - k))
        cc = np.clip(.5 + .8 * n2, 0, 1); R[:, 10] = s.cr * (1 - s.bk) * cc; R[:, 11] = s.cr * (1 - s.bk) * (1 - cc) * .7; R[:, 12] = s.cr * (1 - s.bk) * (1 - cc) * .3; ip = inner & (tipn < .7); R[ip] = 0; R[ip, 11] = 1.; A['row'] = R; s.paint(u, w, ay, hd, inner, e, n2, n3)

    def paint(s, u, w, ay, hd, inner, e, n2, n3):
        A, V, h, N = s.A, s.V, s.h, s.N; X, Y, Z = h.T; n = len(V); RC = rowcol(s.atlas, 16) if os.path.exists(s.atlas + '_BaseColor.png') else np.full((16, 3), .2); W = A['row'] / A['row'].sum(1, keepdims=True); col = W @ RC; mix = lambda c, k: col * (1 - k[:, None]) + np.asarray(c, float) * k[:, None]; rough = np.full(n, .72); hs = np.where(A['L'] > .02, .5, .9)
        col = mix((.23, .15, .125), inner * S(.10, .3, e) * .55); rim = S(.0024, .0006, s.eo) * hd; col = mix((.012, .010, .0095), rim); rough = rough * (1 - rim) + .24 * rim; hs = hs * (1 - rim)
        no = S(.0006, -.0006, s.no); a, b, _ = cells(h, .0016, 5).T; col = mix((.016, .0145, .014), no); rough = rough * (1 - no) + (.30 + .12 * a) * no; hs = hs * (1 - no); lip = S(.0030, .0010, s.ld) * hd * ~s.inside; col = mix((.014, .012, .011), lip * .95); rough = rough * (1 - lip) + .34 * lip; hs = hs * (1 - lip)
        i = s.inside; zl = ZL(X); up = (Z - zl); ton = i & (X > .500) & (ay < .0245) & (Z > .7625) & (Z < ZU(X) - .0045) | ((X > .521) & (Z < .778) & (Z > .760) & (ay < .024)); teeth = i & ~ton & (up > .0035) & (up < .0125) & (ay > .017) & (X < .519); gum = i & ~ton & ~teeth; col[gum] = (.020, .014, .013); col[teeth | ton] = (.020, .014, .013); rough[i | ton] = .30; hs[i | ton] = 0; A['bare'][ton] = 1; A['in'] = i * 1.; A['ton'] = ton * 1.
        pad = (V[:, 2] < .012) & (N[:, 2] < -.35) & (hd < .5); col[pad] = (.030, .026, .024); rough[pad] = .75; A.update(col=np.clip(col, .008, .8), rough=np.clip(rough, .16, .95), hs=hs)

    def eye_tex(s): return eye_disc(384, (.040, .019, .009), (.006, .004, .003), (.40, .40, 2.), np.random.default_rng(5), sclera=(.012, .008, .007), rad=.99, shadow=.45)
    def parts(s, rng, lod):
        o = s.eyeparts(lod) + s.mouth(lod); k = 7 if lod == 0 else 4
        if lod < 2: # claws
            for toe, b in (('toe_f_l', 'toe_f_'), ('toe_h_l', 'toe_h_')):
                q = s.V[(np.abs(s.V[:, 0] - BONES[toe][0][0] - .02) < .06) & (s.V[:, 1] > 0) & (s.V[:, 2] < .022)]; yc = (q[:, 1].min() + q[:, 1].max()) / 2; hwid = np.ptp(q[:, 1]) / 2
                for f in (-.68, -.24, .24, .68):
                    c = q[np.abs(q[:, 1] - yc - f * hwid) < .003]; c = c[(c[:, 2] > .006) & (c[:, 2] < .014)]; tip = np.array([c[:, 0].max(), yc + f * hwid, .0105]); d = nrm(np.array([1, f * .35, 0]))
                    for sg in (1, -1): m = np.array([1, sg, 1]); o.append((PT.tube(np.array([tip - d * .005 + [0, 0, .001], tip + d * .002 + [0, 0, .0006], tip + d * .0065 + [0, 0, -.0022], tip + d * .0095 + [0, 0, -.0066]]) * m, [.0026, .0024, .0016, .0004], PT.PATCH['horn'], k, squash=1.25), b + ('l' if sg > 0 else 'r')))
        if lod == 0: # whiskers
            r2 = np.random.default_rng(3); t = cKDTree(s.V)
            for i in range(18):
                a, b = i % 5, i // 5; p0 = s.V[t.query(hw((.515 - .010 * a, .035, .806 - .0062 * b)))[1]]; L = r2.uniform(.026, .048); d = nrm(np.array([-.45 - .12 * a, .95, -.10 - .14 * b]) + r2.normal(0, .08, 3)); q = np.linspace(0, 1, 6)[:, None]; pt = p0 - d * .001 + q * L * d + q ** 2 * L * np.array([-.15, 0, -.22])
                for sg in (1, -1): o.append((PT.tube(pt * [1, sg, 1], .00022 * (1 - q[:, 0]) ** .8 + .00005, PT.PATCH['black'], 3), 'head'))
        return o

    def trim(s, sk):
        """the scan's mouth is one sheet from lip to lip, which would tear into webs when the jaw opens: it goes, mouth() takes its place"""
        q, t = s.at(sk['v'], ['in', 'ton']); f = sk['f']; bad = (np.maximum(q, t) > .6)[f].all(1); j = sk['w'][:, s.names.index('jaw')]; bad |= (np.ptp(j[f], axis=1) > .16) & ((q + t > .1)[f].any(1)); sk['f'] = f[~bad]; return sk
    def mouth(s, lod):
        """palate and floor on their own bones, joined at the throat; two rows of teeth"""
        o = []; YI = lambda x: np.interp(x, [.440, .450, .46, .47, .48, .50, .51, .52, .53, .536], [.052, .056, .053, .048, .042, .039, .034, .030, .023, .012]); nx, ny = ((13, 9), (8, 7), (5, 5))[lod]; xs = np.linspace(.536, .425, nx); u = np.linspace(-1, 1, ny); V, J = [], []
        for x in xs: V.append(np.stack([np.full(ny, x), u * YI(x), (ZU(x) + .0035 + .011 * (1 - u ** 2))], 1)); J.append(np.zeros(ny))
        for k in (.25, .5, .75): V.append(np.stack([np.full(ny, .425 - .006 * np.sin(np.pi * k)), u * .050, .8005 + .011 * (1 - u ** 2) - k * (.018 + .011 * (1 - u ** 2))], 1)); J.append(np.full(ny, k))
        for x in np.minimum(xs[::-1], .5135): V.append(np.stack([np.full(ny, x), u * YI(x + .006) * .97, np.minimum(ZL(x), .782) - .003 - .005 * (1 - u ** 2)], 1)); J.append(np.ones(ny))
        m = len(V); V, J = np.concatenate(V), np.concatenate(J); f = np.array([t for i in range(m - 1) for k in range(ny - 1) for a in [i * ny + k] for t in ((a, a + 1, a + ny + 1), (a, a + ny + 1, a + ny))]); v = hw(V); n = U.vnormals(v, f); c = hw((.48, 0, .776)); f, n = (f[:, ::-1], -n) if ((c - v) * n).sum() < 0 else (f, n); g = PT.PATCH['gum']; o.append(((v, n, f, np.stack([g[0] + .012 * V[:, 1] / .06, g[1] + .012 * (J * 2 - 1)], 1)), dict(head=1 - J, jaw=J)))
        t = np.linspace(0, 1, (12, 7, 4)[lod]); x = .452 + .071 * t; v, n, f, u_ = PT.tube(hw(np.stack([x, 0 * x, np.minimum(ZL(x), .776) + .0035 + .0045 * np.sin(np.pi * t) - .0045 * S(.85, 1., t)], 1)), HK * .0225 * np.sqrt(np.clip(1 - S(.55, 1.04, t) ** 2, .02, 1)), PT.PATCH['tongue'], (12, 8, 5)[lod]); zc = hw(np.array([[0, 0, .770]]))[0, 2]; mid = np.repeat(hw(np.stack([x, 0 * x, np.minimum(ZL(x), .776) + .0035 + .0045 * np.sin(np.pi * t) - .0045 * S(.85, 1., t)], 1)), (12, 8, 5)[lod], 0); v = mid + (v - mid) * [1, 1, .22]; v[:, 2] -= .0016 * np.exp(-(v[:, 1] / .0035) ** 2) * (v[:, 2] > mid[:, 2]); n = U.vnormals(v, f); n = n if ((v - mid) * n).sum() > 0 else -n; o.append(((v, n, f, u_), 'jaw'))
        if lod == 2: return o
        k = (7, 4)[lod]
        def tooth(x, y, z, l, r, up, bone, sq=1., lean=0.): b = np.array([x, y, z + (.0045 if up < 0 else -.0030)]); t = np.linspace(0, 1, (5, 3)[lod]); p = b + np.stack([lean * l * t ** 2, -.10 * np.sign(y) * l * t ** 2, up * (l * t - .0015)], 1); a = PT.tube(hw(p), r * HK * np.array([1, 1.02, .82, .52, .10])[::(1, 2)[lod]], PT.PATCH['tooth'], k, squash=sq); o.append((a, bone))
        for sg in (1, -1):
            for y in (.0028, .0082, .0132): tooth(.5330 - 12 * y * y, sg * y, ZU(.527) - .0025, .0052, .0028, -1, 'head', .7); tooth(.5185 - 12 * y * y, sg * y * .86, ZL(.52) + .0005, .0046, .0024, 1, 'jaw', .7)
            tooth(.5235, sg * .0205, ZU(.52) - .0010, .0145, .0042, -1, 'head', 1., -.18); tooth(.5125, sg * .0182, ZL(.52) + .0005, .0125, .0040, 1, 'jaw', 1., -.14)
            for i, x in enumerate((.510, .501, .490, .478, .466)): a = YI(x); tooth(x, sg * (a - .0085), ZU(x) + .0010, .0050 + .0012 * i, .0034 + .0008 * i, -1, 'head', 1.5 if abs(sg) else 1); tooth(x + .003, sg * (a - .0135), ZL(x) - .0005, .0048 + .0010 * i, .0032 + .0007 * i, 1, 'jaw', 1.5)
        return o

    def seg(s, L, lod): return (np.where(L < .012, 1, np.where(L < .040, 2, 3)) if lod == 0 else np.where(L < .045, 1, 2)).astype(int)


def pose(r, name):
    if name == 'trot':
        ph = .32; sw = min(.5, 3.4 * .5 / 2.6) * .8; r.move('pelvis', (0, 0, .006))
        for h, sd, off in ((0, 'l', 0.), (0, 'r', .5), (1, 'l', .5), (1, 'r', 0.)):
            u = (ph - off) % 1
            if u < .5: x, z = sw * (.5 - u / .5), 0
            else: t = (u - .5) / .5; x = -.5 * sw + sw * (t * t * (3 - 2 * t)); z = .075 * math.sin(math.pi * t)
            r.leg(h, sd, x, z)
        r.pitch('neck_01', 6); r.pitch('head', -3); r.yaw('tail_01', 5); curl(r)
    elif name == 'bay':
        r.move('pelvis', (0, 0, -.02)); r.pitch('pelvis', 2.5); r.pitch('neck_01', -14.3); r.pitch('neck_02', -11.7); r.pitch('head', -32); r.pitch('jaw', 24); [r.leg(h, sd, 0, 0) for h in (0, 1) for sd in 'lr']; curl(r)
    elif name == 'curl': curl(r); r.yaw('neck_02', 10); r.yaw('head', 14); r.leg(0, 'l', .03); r.leg(0, 'r', -.02); r.leg(1, 'l', -.03); r.leg(1, 'r', .02)
    elif name == 'lie':
        r.move('pelvis', (0, 0, -.262)); r.pitch('pelvis', -3)
        for sd, y, dx in (('l', 1, 0), ('r', -1, -.035)):
            U = r.head('upperarm_' + sd); r.aim('scapula_' + sd, 'upperarm_' + sd, U + [-.01, .012 * y, .012]); U = r.head('upperarm_' + sd); r.aim('upperarm_' + sd, 'forearm_' + sd, (U[0] - .075, U[1] + .02 * y, .040)); E = r.head('forearm_' + sd); r.aim('forearm_' + sd, 'hand_' + sd, (E[0] + .2 + dx, E[1] - .012 * y, .022)); H = r.head('hand_' + sd); r.aim('hand_' + sd, 'toe_f_' + sd, (H[0] + .1, H[1], .013)); r.aim('toe_f_' + sd, r.tail('toe_f_' + sd), (H[0] + .3, H[1], .008)); K = r.head('thigh_' + sd); r.aim('thigh_' + sd, 'shin_' + sd, (K[0] + .155, K[1] + .055 * y, .085)); K = r.head('shin_' + sd); r.aim('shin_' + sd, 'foot_' + sd, (K[0] - .18, K[1] + .012 * y, .026)); F = r.head('foot_' + sd); r.aim('foot_' + sd, 'toe_h_' + sd, (F[0] + .1, F[1] + .01 * y, .016)); T = r.head('toe_h_' + sd); r.aim('toe_h_' + sd, r.tail('toe_h_' + sd), (T[0] + .1, T[1], .006))
        r.pitch('neck_01', -4); r.yaw('neck_02', 12); r.yaw('head', 18); r.pitch('head', 4); curl(r)


def curl(r): r.yaw('tail_01', 3)  # the tail is closed in the bind pose; nothing to add


if __name__ == '__main__':
    a = sys.argv[1:]; fast = '--fast' in a; a = [x for x in a if x != '--fast']
    if 'atlas' in a: coat.atlas(WC, ROWS, 8, 256, 256, seed=31, rough=.66, nstr=.7, gain=1.3); a.remove('atlas')
    if a: s = Hound()
    for q in a:
        if q == 'skin': s.skin('hound', fast)
        elif q == 'lods': s.lods('hound', 'SK_Elkhound', 'hound', ['elkhound_outfit', 'elkhound_hair'])
        elif q[:5] == 'view:': s.static(os.path.join(os.environ.get('PR_OUT', C), f'hound_{q[5:]}.glb'), 'hound', 'hound', 40000 if not fast else 60000, (lambda r, k=q[5:]: pose(r, k)))

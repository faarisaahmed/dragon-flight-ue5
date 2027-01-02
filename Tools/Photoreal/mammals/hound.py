"""Norwegian elkhound: the akita by Stereocat (scans.json) moved onto the game's own hound skeleton, tail closed over the back, elkhound coat.
python hound.py [atlas] [skin] [lods] [--fast]"""
import os, sys, numpy as np
from anim import *
from groom import Guides
import scans
from fuse import Eye
WC = os.path.join(C, 'hound_coat')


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
_X = np.linspace(.40, .62, 400); _X2 = _X + .009 * S(.450, .500, _X)
def _fy(x, z): return 1 + (np.interp(x, [.19, .27, .34, .42, .445, .47, .50, .57], [1, .87, .81, .83, .87, .92, .97, 1.]) - 1) * S(.40, .47, z) - .17 * S(.640, .705, z) * S(.47, .42, x) * S(.24, .30, x)
def warp(P):
    """an elkhound's wedge from the akita's round head: narrow skull and neck, muzzle 9 mm longer (world)"""
    P = np.array(P, float); P[..., 1] *= _fy(P[..., 0], P[..., 2]); P[..., 0] = np.where(P[..., 0] > .44, np.interp(P[..., 0], _X, _X2), P[..., 0]); return P
def unwarp(P): P = np.array(P, float); P[..., 0] = np.where(P[..., 0] > .44, np.interp(P[..., 0], _X2, _X), P[..., 0]); P[..., 1] /= _fy(P[..., 0], P[..., 2]); return P


def fluff(O, h, N):
    """thickness of the woolly undercoat over the skin (m): the mesh is the surface of the undercoat, the cards are only the outer hair"""
    x, y, z = O.T; ay = np.abs(y); u, w = .72 * (h[:, 0] - .424), .72 * (h[:, 2] - .857); neck = S(.19, .27, x) * S(.40, .47, z) * S(-.045, -.10, u); d = .0075 * S(.22, .32, z) * S(-.045, -.10, u); d = d + .0085 * neck * (1 - .35 * S(.3, .9, N[:, 2])) + .007 * S(.15, .22, x) * S(.40, .34, z) * S(.24, .30, z)
    d = d + .010 * S(-.17, -.23, x) * S(.23, .30, z) * S(.44, .38, z) * S(.25, -.35, N[:, 0]); d = d + .004 * S(.30, .24, z) * S(.10, .16, z) * S(.1, -.6, N[:, 0]); ear = S(.915, .945, h[:, 2] + .25 * (np.abs(h[:, 1]) - .06)) * S(.22, .27, h[:, 0]); d = d * (1 - ear)
    s_ = x + .30 * (z - .42); d = d - .0045 * np.exp(-((s_ - .195) / .012) ** 2) * S(.34, .42, z) + .003 * np.exp(-((s_ - .155) / .020) ** 2) * S(.34, .42, z); return np.maximum(d, 0)


unwarp_h = lambda P: ha(unwarp(P))
def paws(O):
    """feet of a hound: a seventh smaller than the akita's"""
    O = O.copy()
    for t in ('toe_f_l', 'toe_f_r', 'toe_h_l', 'toe_h_r'): c = BONES[t][0] + [.004, 0, 0]; q = O - c; k = S(.075, .045, O[:, 2]) * (np.abs(q[:, 0]) < .075) * (np.sign(O[:, 1]) == np.sign(c[1])); O[:, 0] = c[0] + q[:, 0] * (1 - .13 * k); O[:, 1] = c[1] + q[:, 1] * (1 - .16 * k); O[:, 2] = O[:, 2] * (1 - .08 * k)
    return O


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
    O = U.smooth(O, F, S(.98, .85, r) * S(.05, .12, P[:, 2]), 90, .6); O = warp(O); N = U.vnormals(O, F); fl = fluff(O, unwarp_h(O), N); fl = U.smooth(np.stack([fl] * 3, 1), F, 1., 40, .6)[:, 0]; O = O + U.nrm(U.smooth(N, F, S(.001, .004, fl), 40, .6)) * fl[:, None]; O = U.smooth(O, F, S(.002, .006, fl), 60, .6); O = paws(O); N = U.vnormals(O, F); tail = (P[:, 0] < -.175) & (P[:, 2] > .640 + .045 * np.clip((P[:, 0] + .44) / .24, 0, 1)) & ((np.abs(P[:, 1]) < .085) | (P[:, 2] > .70)); tail |= (P[:, 0] < -.14) & (P[:, 0] > -.43) & (P[:, 2] > .60) & (np.abs(P[:, 1]) < .13) & (N[:, 2] < .30 * S(.05, .10, np.abs(P[:, 1])) * 0 + .15) & (P[:, 2] > .655); pits = np.exp(-(((P[:, 0] - .497) / .020) ** 4 + ((P[:, 2] - .802) / .016) ** 4)); O = U.smooth(O, F, .5 * pits * (P[:, 0] < .518), 12, .5); mouth = (P[:, 0] > .4475) & (P[:, 2] < ZU(P[:, 0]) + .0002) & (P[:, 2] > ZL(P[:, 0]) + .0006) & (P[:, 2] < .80); mouth |= (P[:, 0] > .485) & (np.abs(P[:, 1]) < .028) & (P[:, 2] > .752) & (P[:, 2] < ZU(P[:, 0]) + .003) & (N[:, 0] * 0 + 1 > 0); k = ~tail & ~mouth; h = W[:, hd[0]] > .6; p1, n1 = U.thin(O[k & h], N[k & h], .0006)[:2]; p2, n2 = U.thin(O[k & ~h], N[k & ~h], .0015)[:2]; v, f = U.tube(TAIL, TR, 40); q, m = U.sample(v, f, .0016); a = q[:, 2] > .474; Pp, Nn, T = np.r_[p1, p2, q[a]], np.r_[n1, n2, m[a]], np.r_[np.full(len(p1), 1), np.full(len(p2), 0), np.full(a.sum(), 2)]; V, F = U.poisson(Pp, Nn, 11, samples=1.); tg = T[cKDTree(Pp).query(V, workers=8)[1]]; rj = np.exp(-(np.linalg.norm(V - [-.215, 0, .468], axis=1) / .075) ** 4); V = U.smooth(V, F, rj, 200, .65); print('fused', len(V), len(F), V.min(0).round(3), V.max(0).round(3)); np.savez(p, V=V, F=F.astype('i4'), tag=tg.astype('i1')); return V, F, tg


def spline(P, n):
    from scipy.interpolate import CubicSpline
    P = np.array(P, float); t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; return CubicSpline(t, P)(np.linspace(0, t[-1], n))


# the tail runs along its own bones, then closes the ring to the left
TAIL = spline([(-.198, 0, .440), (-.235, 0, .462), (-.266, 0, .515), (-.253, .004, .568), (-.212, .010, .594), (-.170, .016, .590), (-.143, .020, .565), (-.147, .025, .533), (-.174, .028, .514), (-.207, .029, .520), (-.217, .028, .543), (-.199, .026, .553)], 100); TR = np.interp(np.linspace(0, 1, 100), [0, .10, .22, .60, .82, .93, 1], [.026, .025, .029, .031, .033, .036, .035]); TT = nrm(np.gradient(TAIL, axis=0)); TC = np.array([-.200, .02, .545])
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
ZU = lambda x: np.interp(x, [.44, .449, .478, .51, .527], [.797, .793, .778, .7765, .785]); ZL = lambda x: np.interp(x, [.449, .455, .487, .515, .520], [.793, .773, .760, .763, .766])  # upper and lower lip line of the open mouth, akita units
YI = lambda x: np.interp(x, [.440, .450, .46, .47, .48, .50, .51, .52, .53, .536], [.052, .056, .053, .048, .042, .039, .034, .030, .023, .012])  # half width of the mouth
ZC = lambda x: np.interp(x, [.44, .449, .478, .51, .54], [.797, .793, .778, .7755, .7755])  # the line where they meet when the mouth is shut
GAP = lambda x: np.where(x > .447, np.maximum(ZC(x) - ZL(x), 0), 0); FWD = lambda x: .005 * S(.460, .505, x)
SWING = lambda x: np.interp(x, [.39, .42, .447, .465, .487, .51, .53, .56], [0, .0025, .0085, .0155, .018, .0140, .0140, .0140])  # how far the jaw itself comes up


def closing(h):
    """akita units -> the way every point goes when the mouth shuts: jaw up, lower lip a little inside the upper one, the sheet between the lips folded in"""
    X, Y, Z = h.T; zu, zl, zc, g = ZU(X), ZL(X), ZC(X), GAP(X); f = X > .447; o = np.stack([-(YI(X + .002) - YI(X - .002)) / .004, np.clip(Y / np.maximum(YI(X), .008), -1, 1), 0 * X], 1); o = nrm(o); s_ = np.clip((Z - zl) / np.maximum(zu - zl, 1e-4), 0, 1); d = np.maximum(zl - Z, 0); low = SWING(X) + (g - SWING(X)) * np.exp(-d / .010); v = S(.815, .772, Z); lap = .0020 * S(.447, .458, X); dn = zc - lap - zu; out = .0040 * S(.450, .462, X)
    low = low + .0075 * np.exp(-(Y / .017) ** 2 - d / .014) * S(.492, .508, X)
    m = f & (Z > zl) & (Z < zu); lo = m & (s_ < .5); hi = m & (s_ >= .5); up = f & (Z >= zu); k = np.where(s_ < .5, 2 * s_, 2 * (1 - s_)); dz = np.where(f, low, SWING(X) * v); ins = np.where(f, -out * np.exp(-d / .012), 0.); dx = FWD(X) * np.where(up | hi, 0, 1)
    dz = np.where(lo, zc - .0004 - .0040 * k - Z, dz); ins = np.where(lo, -out + .004 * k, ins); dz = np.where(hi, zc - lap + .0060 * k - Z, dz); ins = np.where(hi, .0045 * k, ins); dz = np.where(f & (Z <= zl), np.minimum(dz, zc - .0004 - Z), dz); dz = np.where(up, dn * np.exp(-(Z - zu) / .014), dz); ins = np.where(up, 0, ins)
    return np.c_[-o[:, 0] * ins + dx, -o[:, 1] * ins, dz] * HK


# hairs of the atlas, 32 rows. 0-13 long coat, silver to saddle: pale hair, more and more of it with a black tip. 14-16 cream. 17-28 short hair, pale to black. 29 short cream, 30 inside of the ear, 31 black-tipped cream
K_ = np.array((.017, .015, .014)); LO, HI = np.array((.48, .428, .340)), np.array((.108, .100, .088))
def coatrow(t, lo=LO, tips=None, **q):
    c = lo * (HI / LO) ** t; p = np.clip(.02 + .80 * t, 0, 1) if tips is None else tips; a = .90 - .42 * t; d = dict(n=170, w=3.4, n2=90, w2=3.4, len2=.62, clumps=7, cl=.58, pinch=.80, pp=1.05, wave=5., waves=.8, coh=.6, tint=.12, deep=.80, root=.74, lmin=.45, lmax=1., spread=.95, lean=.06, jit=.13, taper=.72, dome=.3, plain=1 - p, stops=[(0, c), (max(a - .38, .1), c * 1.04), (min(a + .10, .97), K_ * 1.6), (1, K_)], stops2=[(0, c * .90), (1, c * 1.03)]); d.update(q); return d
SH = np.array((.50, .432, .318)), np.array((.0165, .0145, .013))
def shortrow(t, c=None, **q): c = SH[0] * (SH[1] / SH[0]) ** t if c is None else np.array(c); d = dict(n=26, w=7.5, n2=26, w2=7., len2=.7, clumps=8, cl=.6, pinch=.25, pp=1.5, wave=4., waves=.6, tint=.16 + .38 * t, deep=.84 - .3 * t, root=.85, lmin=.45, lmax=1., spread=.92, lean=.07, jit=.10, taper=.7, plain=1 - .5 * np.sin(np.pi * min(t * 1.2, 1)), stops=[(0, c * 1.25), (.55, c * 1.2), (.9, np.maximum(c * .25, K_ * .7)), (1, np.maximum(c * .2, K_ * .6))], stops2=[(0, c * .9), (1, c * 1.05)]); d.update(q); return d
NL, NS = 14, 12
ROWS = [coatrow(t) for t in np.linspace(0, 1, NL)] + [coatrow(0, np.array(c), .02) for c in ((.375, .325, .245), (.345, .29, .21), (.415, .37, .295))] + [shortrow(t) for t in np.linspace(0, 1, NS)] + [shortrow(0, (.345, .295, .215), tint=.10, deep=.84), shortrow(0, (.15, .122, .098), n=12, w=7., n2=6, lmin=.35, tint=.25), coatrow(.15, np.array((.52, .47, .385)), .45)]


def slim(V):
    """the forelegs of a dog that runs all day: a third thinner than the akita's from the wrist to below the elbow, a smaller paw; round the leg's own middle at each height"""
    V = V.copy()
    for sg in (1, -1):
        k = (V[:, 1] * sg > .010) & (V[:, 0] > .10) & (V[:, 0] < .27) & (V[:, 2] < .33); q = V[k]; zs = np.arange(.01, .25, .01); c = np.array([[(q[i, 0].min() + q[i, 0].max()) / 2, (q[i, 1].min() + q[i, 1].max()) / 2] for i in (np.abs(q[:, 2] - z) < .006 for z in zs)]); z = q[:, 2]; ax = np.stack([np.interp(z, zs, c[:, j]) for j in (0, 1)], 1)
        ax[:, 0] += (q[:, 0] - ax[:, 0]) * 0; f = np.interp(z, [0, .030, .060, .200, .250, .310], [.90, .88, .70, .70, .84, 1.]); f = 1 - (1 - f) * S(.085, .060, np.linalg.norm(q[:, :2] - ax, axis=1)); q = q.copy(); q[:, :2] = ax + (q[:, :2] - ax) * f[:, None]; V[k] = q
    return V


class Hound(Animal):
    atlas = WC; nrow = 32; slot = '_fur'; jl = (.70, 1.25); scatter = .20; bones = BONES; fstep = .003; fh = .0033; s = 1.
    hair = (('streak', .012, .0008, 13), ('fine', .007, .00042, 9))

    def __init__(s):
        V, F, s.tag = raw(); F = F.astype('i8'); V = slim(V); s.h = unwarp_h(V); N = U.vnormals(V, F); s.eyes = []; at0 = warp(hw((.428, .043, .857))); d, i = cKDTree(V).query(at0, k=600); n = nrm(N[i].mean(0) + np.array([.15, .15, 0])); at = V[i[:60]].mean(0)
        e = Eye(at, n, (0, 0, 1), .0118, .0102, .0053, .0043, slant=-.34, lid=.0009)
        for q in (e, e.mirror()): V = q.set(V, F, soft=.0055, fold=.0007); s.eyes.append(q)
        s.V, s.F = V, F; s.N = U.vnormals(V, F); s.A = {}; s.skel(); s.fields(); lip = warp(hw((.492, .040, .770))); s.spots = [(q.c + q.n * q.r, .016, 3.) for q in s.eyes] + [(warp(hw((.52, 0, .79))), .034, 2.0)] + [(lip * [1, k, 1], .036, 1.8) for k in (1, -1)] + [(BONES[t][0] + [.012, 0, -.01], .035, 1.5) for t in ('toe_f_l', 'toe_f_r', 'toe_h_l', 'toe_h_r')]; s.sizes = dict(tris=90000, tex=4096); s.patch = dict(horn=(.030, .026, .023), black=(.010, .009, .0085), tooth=(.55, .48, .35), tongue=(.42, .16, .15)); s.card_kw = dict(fly=.05, nmix=.05, round_=.08, sink=.0012); s.lockshare = .62; s.lockq = {'static': (4, 3), 0: (3, 3), 1: (2, 2), 2: (1, 2)}; s.lock = dict(clump=.022, gather=.42, wild=10., wave=.10, waves=.9, bow=.16, twist=16., root=.85, tip=.75, fly=.07, round_=.25, nbody=.85)

    def ears(s):
        x, y, z = s.h.T; a = np.abs(y); return S(0, .055, (z - .940 + (a - .042) * .62) * (z > .86) * (a > .036) * (x > .24)), None
    def weights(s, W, names):
        x, y, z = s.h.T; I = names.index; hd = S(.275, .37, x + .10 * (z - .80) + .45 * np.maximum(z - .86, 0)) * S(.64, .74, z + .25 * (x - .36)); f = x > .449; back = np.maximum(.449 - x, 0); wd = .0007 + .45 * back; mid = np.where(f, (ZU(x) + ZL(x)) / 2, .793 - .9 * back); below = np.clip(.5 - (z - mid) / (2 * wd), 0, 1); below = below * below * (3 - 2 * below); j = below * S(.385, .462, x) * S(.60, .70, z); T = np.zeros_like(W); T[:, I('jaw')] = j; T[:, I('head')] = 1 - j; K = W.copy(); K[:, [I('jaw'), I('ear_l'), I('ear_r')]] = 0; K /= np.maximum(K.sum(1, keepdims=True), 1e-6); W = K * (1 - hd)[:, None] + T * hd[:, None]; e, _ = s.ears(); e = S(.15, .65, e); E = np.zeros_like(W); E[y > 0, I('ear_l')] = 1; E[y <= 0, I('ear_r')] = 1; W = W * (1 - e[:, None]) + E * e[:, None]
        t = s.tag == 2; i = cKDTree(TAIL).query(s.V, workers=8)[1]; jt = [np.linalg.norm(TAIL - BONES[f'tail_0{k}'][0], axis=1).argmin() for k in (1, 2, 3, 4)]; X = np.zeros_like(W); u = i.astype(float); c = np.stack([S(jt[k] - 5, jt[k] + 5, u) for k in range(4)], 1); X[:, I('pelvis')] = 1 - c[:, 0]
        for k in range(4): X[:, I(f'tail_0{k + 1}')] = c[:, k] - (c[:, k + 1] if k < 3 else 0)
        return np.where(t[:, None], X, W)

    def zoom(s, P): d, = s.at(P, ['hd']); return 1 + .9 * d + .25 * S(.09, .04, P[:, 2])

    def fields(s):
        V, N, A, h = s.V, s.N, s.A, s.h; n = len(V); X, Y, Z = h.T; ay = np.abs(Y); sy = np.sign(Y + 1e-9); x, y, z = V.T; W = lambda q: A['w'][:, s.names.index(q)]; hd = np.clip(W('head') + W('jaw') + W('ear_l') + W('ear_r'), 0, 1) * (s.tag != 2); A['hd'] = hd; u, w = .72 * (X - .424), .72 * (Z - .857); n1, n2, n3 = noise(V, .085, 1, 3), noise(V, .030, 2, 2), noise(V, .010, 3, 2); tail = s.tag == 2
        # ---- lie, length (the undercoat is already in the mesh: only the outer hair stands on it), lift
        D, a = G_(V); D0 = D.copy(); L, lift = a[:, 0] / 1000, a[:, 1]; body = 1 - S(-.11, -.05, u) * hd; ruff = S(.20, .27, x) * S(.33, .42, z) * body; lg = S(.27, .20, z); br = S(-.17, -.23, x) * S(.22, .28, z); L = L * (.58 - .12 * ruff + .28 * lg * (1 - br) - .04 * br); L = np.where(z < .05, np.minimum(L, .0085), L); lift = 16 + 8 * ruff + 7 * br + 2 * lg + 3 * S(.5, .9, N[:, 2]) * body
        f = np.stack([-1 + 0 * u, .30 * sy * S(.0, .02, ay), .16 * S(-.02, .03, w) - .12 * S(-.01, -.04, w)], 1); hf = S(-.105, -.045, u) * hd; D = D * (1 - hf[:, None]) + f * hf[:, None]; fl = .0062 + .0012 * S(.05, .015, u) + .0055 * S(.012, -.018, u) + .016 * S(-.004, -.060, u) * S(.035, .0, w); fl = np.where(w > .012, np.minimum(fl, .0065 + .006 * S(.0, -.03, u) + .010 * S(-.030, -.075, u)), fl); chin = S(-.055, -.075, w) * S(.05, -.02, u); fl = fl + .010 * chin; L = L * (1 - hf) + fl * hf; lift = lift * (1 - hf) + (24 - 3 * S(-.005, -.055, u)) * hf
        e, _ = s.ears(); on = e > .05; inner = on & (N[:, 0] * .8 + N[:, 1] * sy * .35 > .30); tipn = S(.055, .11, Z - .87); L = np.where(on, np.where(inner, .013 * (1 - .45 * tipn), .0060), L); D = np.where(on[:, None], np.where(inner[:, None], np.stack([.35 + 0 * u, sy * .55, .8 + 0 * u], 1), np.stack([-.1 + 0 * u, sy * .15, 1. + 0 * u], 1)), D); lift = np.where(on, np.where(inner, 20, 17), lift); tuft = S(.0, .12, e) * S(.30, .12, e) * inner; L = L + .008 * tuft
        eo = np.minimum(*[q.o(V) for q in s.eyes]); s.eo = eo; L = np.minimum(L, .0020 + np.maximum(eo, 0) * .40 + (hd < .5)); no = (np.linalg.norm((np.stack([X, ay, Z], 1) - [.533, 0, .8195]) / [.0165, .0232, .0185], axis=1) - 1) * .0165; no = np.where(X > .515, no, .05); s.no = no; L = np.minimum(L, .0030 + np.maximum(no, 0) * .35 + (hd < .5)); zu, zl = ZU(X), ZL(X); inside = (X > .447) & (Z < zu - .0003) & (Z > zl + .0003) & (Z < .80); s.inside = inside; ld = np.where(X > .444, np.minimum(np.abs(Z - zu), np.abs(Z - zl)), .05); s.ld = np.where(hd > .5, ld, .05); L = np.where(hd > .5, np.minimum(L, .0030 + s.ld * .5), L)
        d, i = cKDTree(TAIL).query(V, workers=8); t = i / (len(TAIL) - 1); r = nrm(V - TAIL[i]); out = nrm(TAIL[i] - TC); o = (r * out).sum(1); LT = (.044 - .004 * S(-.2, .8, o)) * (.70 + .30 * S(0, .14, t)); D = np.where(tail[:, None], nrm(TT[i] * .75 + r * .55 + out * .30), D); L = np.where(tail, LT, L); lift = np.where(tail, 34, lift)
        pad = (z < .010) & (N[:, 2] < -.35) & (hd < .5); bare = np.maximum.reduce([inside * 1., S(.0010, .0002, eo) * (hd > .5), S(.0008, -.0004, no), pad * 1.]); A.update(D=nrm(D), L=np.maximum(L, .0030), lift=lift, bare=bare)
        q = [.004, .010, .02, .045]; A['W'] = np.interp(L, q, [.0044, .0062, .0088, .0115]); A['cov'] = np.interp(L, q, [3.2, 3.8, 4.2, 4.2]) * np.where(tail, 1.6, 1.); wl = S(.010, .035, L); A['hold'] = .30 + .20 * (hd > .5) * (1 - wl) - .04 * wl + .12 * ruff + .10 * br + np.where(tail, .60, 0); A['hug'] = .06 + .24 * (hd > .5) * S(.012, .007, L) + .04 * wl + np.where(tail, .20, 0); A['roll'] = 8 + 4 * wl; A['curl'] = .08 + .10 * wl; A['droop'] = .05 * wl; A['bend'] = np.full(n, .7); mz = hd * S(-.02, .02, u); A['sink'] = .0012 - .0009 * mz; A['cov'] = A['cov'] * (1 + .7 * mz)
        cl = closing(h); far = S(.0025, .009, s.ld) * ~inside; cl = U.smooth(cl, s.F, far * (np.abs(cl).sum(1) + S(.36, .39, X) * S(.84, .80, Z) > 0), 60, .6); A['cl'] = cl * (hd > .3)[:, None] * (s.tag != 2)[:, None]
        # ---- the long outer coat: ruff, chest, breeches and tail of the breed, shorter on back and ribs, none on face and lower legs
        neck = S(.155, .24, x + .25 * (z - .45)) * S(.30, .40, z) * body; fr = S(.20, .28, x) * S(.24, .33, z) * body; brc = S(-.150, -.215, x) * S(.17, .27, z) * (1 - tail) * (hd < .3); back = S(.24, .33, z) * body * (hd < .5); cheek = hd * S(-.055, -.105, u) * S(.045, .010, w) * (1 - S(.02, .08, s.ears()[0])); elb = S(.16, .22, z) * S(.02, .07, x) * S(.19, .15, x)
        LL = .040 * back; LL = np.maximum(LL, .074 * neck); LL = np.maximum(LL, .070 * fr); LL = np.maximum(LL, .078 * brc); LL = np.maximum(LL, .046 * elb); low = (hd < .5) * (1 - tail); fore = S(.03, .07, x); LL = np.maximum(LL, .0235 * (1 - .6 * fore) * S(.030, .060, z) * S(.27, .22, z) * low); s.feath = S(.040, .085, z) * S(.30, .22, z) * S(-.15, .55, -N[:, 0]) * low; LL = np.maximum(LL, (.047 + .012 * S(.10, .20, z) + .010 * fore) * s.feath)          # the backs of all four legs are feathered from elbow and hock down to the wrist and the heel
        LL = np.maximum(LL, .046 * cheek); LL = np.where(hd > .5, LL * S(-.045, -.080, u), LL); LL = np.where(tail, .072 * (.75 + .25 * S(0, .12, t)), LL); LL = LL * (1 + .22 * n2 + .12 * n1); s.LLz = (neck, fr, brc, cheek)
        A['LL'] = LL; A['LW'] = np.interp(LL, [.03, .08], [.0165, .0235]) * (1 - .25 * s.feath); A['Lcov'] = np.where(tail, 7.0, 4.6 + .8 * np.maximum(neck, fr)); A['Llift'] = np.where(tail, 40., 24 + 12 * np.maximum(neck, brc) + 12 * s.feath); A['Lgrav'] = np.where(tail, .15, .35 + .25 * np.maximum(fr, brc)); A['Llay'] = .004 + .005 * np.maximum(neck, fr) + .003 * brc + .004 * tail; A['Lhmax'] = np.where(tail, .050, .010 + .014 * np.maximum(neck, fr) + .020 * brc + .016 * s.feath); ld_ = np.where(tail[:, None], nrm(TT[i] * .80 + r * .45 + out * .25), D0); ld_ = np.where((hd > .3)[:, None], nrm(np.stack([-1. + 0 * u, .55 * sy, -.45 + 0 * u], 1)), ld_); A['LD'] = nrm(ld_ + .16 * np.stack([noise(V, .035, 60 + q_, 2) for q_ in range(3)], 1))
        # ---- colour: one smooth tone map, 0 pale .. 1 black tips everywhere, and cream (cr). after elk_river.jpg: pale ruff, dark stripe before the shoulder, pale harness band behind it, dark saddle fading down the ribs, cream breeches and legs
        m = lambda a, b, k: a * (1 - k) + b * k; zz = z + .022 * n1 + .006 * n2; xx = x + .018 * n1 + .006 * n2; sad = S(.33, .465, zz); T = .20 + .62 * sad; T = m(T, .26, S(.17, .24, xx)); s_ = x + .30 * (z - .42) + .008 * n1 + .004 * n2; s_ = s_ + .020 * n1 + .012 * n2; T = m(T, .66, np.exp(-((s_ - .205) / .030) ** 2) * S(.35, .48, zz) * (.85 + .3 * n2)); T = m(T, .24, np.exp(-((s_ - .150) / .034) ** 2) * S(.29, .40, zz) * np.clip(.62 + .5 * n2 + .4 * n3, .1, .9)); ru = S(.225, .275, xx) * S(.36, .42, z); T = m(T, .13, ru * .85); T = m(T, .45, ru * S(.030, .004, ay * .7 + .006 * n2) * S(.3, .8, N[:, 2]) * .6); T = m(T, .18, S(-.15, -.20, xx) * S(.03, .06, ay) * .8)
        T = np.where((hd < .5) & ~tail, m(T, .36 + .16 * n2 + .10 * n1, S(.27, .17, zz)), T); cr = np.maximum(S(.27, .19, zz) * np.clip(.66 + .30 * n2 - .25 * S(.0, .8, N[:, 0]), .2, .9), S(-.17, -.225, xx) * S(.46, .38, z) * .97); cr = np.maximum(cr, S(-.30, -.85, N[:, 2] + .15 * n1) * S(.38, .31, z) * (x < .2) * .85); cr = np.where(hd > .5, 0, cr); dk = S(.235, .045, zz + .010 * n3) * (.72 + .28 * S(.03, .07, x)) * (hd < .5) * ~tail * (1 - .45 * S(.1, .6, -N[:, 0])); T = m(T, .56 + .14 * n2 + .05 * n3, dk * .9); cr = cr * (1 - .85 * dk); o2 = o + .22 * n2; T = np.where(tail, .10 + .20 * np.maximum(S(-.15, -.65, o2), .6 * S(.80, .92, t)), T); cr = np.where(tail, .0, cr)
        ft = S(-.050, -.110, u + .016 * n2); hh = hd * (1 - ft); T = m(T, .50 + .14 * n2 + .08 * S(.03, .0, ay) * S(.0, .03, w), hh); T = m(T, .33 + .10 * n2, hh * S(-.045, -.100, u + .018 * n2) * S(.03, -.020, w) * .9); T = m(T, .66, hh * S(.016, .003, ay * .8 + .004 * n2) * S(.012, .030, w) * S(-.085, -.050, u) * .5); T = m(T, .14, hh * np.exp(-(((u + .002) / .012) ** 2 + ((w - .019) / .0065) ** 2 + ((ay - .036) / .013) ** 2)) * .95); s.brow = hh * np.exp(-(((u + .004) / .012) ** 2 + ((w - .020) / .0065) ** 2 + ((ay - .034) / .012) ** 2)); T = m(T, .44, hh * np.exp(-((np.maximum(eo - .001, 0)) / .0055) ** 2) * .9)
        q = u - .60 * np.maximum(w - .004, 0) - .30 * np.maximum(-w - .040, 0) - .020 * S(.030, .060, ay) + .011 * n2 + .004 * n3; q = q + .010 * n1 + .012 * noise(V * [.35, 1, 1], .007, 12, 2); bk = np.where(hd > .3, S(-.082, .032, q) ** 1.25 * (.93 + .07 * n3), 0); throat = S(-.035, -.080, w) * S(-.13, -.045, u) * S(.02, -.03, u) * hd; bk = np.maximum(bk, .12 * throat); bk = np.maximum(bk, S(.20, .60, e + .05 * n2) * hd * np.where(inner, .78, .93)); fz = hd * (e < .05); ck = S(-.030, -.075, u + .014 * n2) * S(.010, -.015, w + .010 * n3); eyes = np.exp(-(np.maximum(eo - .0012, 0) / .0060) ** 2); frost = np.clip(.5 + .9 * noise(V * [.45, 1, 1], .0085, 21, 2), 0, 1)          # grey hairs in the mask: most on cheek, brow and round the eye, few on the bridge, none at nose and lips
        gr = fz * np.clip(.20 + .75 * ck + .55 * S(.016, .030, w) + .60 * eyes + .30 * S(.030, .046, ay), 0, 1) * S(.075, .035, u) * S(.002, .008, s.ld); bk = bk * (1 - .62 * gr * frost); s.grey = gr * frost; s.bk = np.clip(bk * (1 - .80 * s.brow), 0, 1); s.cr = np.clip(cr, 0, 1); T = np.clip(T + .035 * n2, 0, 1); s.T = T
        RC = rowcol(s.atlas, 32, .35, .95) if os.path.exists(s.atlas + '_BaseColor.png') else np.ones((32, 3)) * np.linspace(.5, .05, 32)[:, None]; lum = lambda c: np.log(np.maximum(c @ [.3, .59, .11], 1e-4)); a, b = lum(RC[:NL]), lum(RC[17:17 + NS]); a = np.minimum.accumulate(a) - 1e-6 * np.arange(NL); b = np.minimum.accumulate(b) - 1e-6 * np.arange(NS); tone = np.interp(T, np.linspace(0, 1, NL), a) * (1 - s.bk) + b[-1] * s.bk; tone = tone * (1 - s.cr) + a[0] * s.cr
        # the same tone from the long rows or, where the hair is short, from the short rows
        R = np.zeros((n, 32)); sh = S(.0145, .0105, L); ql = np.interp(-tone, -a, np.arange(NL)); qs = np.interp(-tone, -b, np.arange(NS)); cr_ = s.cr * (1 - s.bk)
        for k in range(NL): R[:, k] = (1 - sh) * (1 - cr_) * np.maximum(0, 1 - np.abs(ql - k))
        for k in range(NS): R[:, 17 + k] = sh * (1 - cr_) * np.maximum(0, 1 - np.abs(qs - k))
        R[:, 21] += .16 * s.grey * sh * s.bk; R[:, 23] += .42 * s.grey * sh * s.bk; cc = np.clip(.5 + .8 * n1, 0, 1); R[:, 14] = (1 - sh) * cr_ * (1 - cc) * .8; R[:, 16] = (1 - sh) * cr_ * cc; R[:, 15] = (1 - sh) * cr_ * (1 - cc) * .2; R[:, 29] = sh * cr_; ip = inner * S(1., .5, tipn) * .8; R *= (1 - ip)[:, None]; R[:, 30] += ip; tp = tail & (o2 > -.1); R[tp] *= .94; R[tp, 31] = .06; mu = s.mud(n1, n2, n3, N, z, hd, tail); R *= (1 - .85 * mu)[:, None]; R[:, 30] += .85 * mu * sh; R[:, 15] += .30 * mu * sh + 1.0 * mu * (1 - sh); A['row'] = R; LR = np.zeros((n, 32)); tj = ql + 0; LR[np.arange(n), np.clip(np.round(tj), 0, NL - 1).astype(int)] = .8 * (1 - cr_); LR[np.arange(n), np.clip(np.round(tj) + 2, 0, NL - 1).astype(int)] += .2 * (1 - cr_); LR[:, 14] = .50 * cr_; LR[:, 16] = .46 * cr_; LR[:, 31] = .04 * cr_; LR *= (1 - .8 * mu)[:, None]; LR[:, 15] += .8 * mu; A['Lrow'] = np.maximum(LR, 0); s.paint(u, w, ay, hd, inner, e, n2, n3, RC)

    def mud(s, n1, n2, n3, N, z, hd, tail):
        """grey-brown earth: paws all round, then thinning up the leg with a broken edge, more behind and below"""
        s.mu = np.clip(S(.085, .012, z + .030 * n1 + .016 * n2) * (.80 + .25 * n3) + .45 * S(.20, .06, z + .05 * n1) * np.clip(.35 + .8 * n2, 0, 1), 0, 1) * (hd < .3) * (~tail); return s.mu

    def paint(s, u, w, ay, hd, inner, e, n2, n3, RC):
        A, V, h, N = s.A, s.V, s.h, s.N; X, Y, Z = h.T; n = len(V); W = A['row'] / A['row'].sum(1, keepdims=True); col = (W @ RC) * (1 - .30 * s.bk * (ay < .2))[:, None]; mix = lambda c, k: col * (1 - k[:, None]) + np.asarray(c, float) * k[:, None]; rough = np.full(n, .88); hs = np.where(A['L'] > .02, .5, .9)
        col = mix((.075, .056, .049), inner * S(.10, .3, e) * .55); rim = S(.0026, .0006, s.eo) * hd; col = mix((.012, .010, .0095), rim); rough = rough * (1 - rim) + .24 * rim; hs = hs * (1 - rim)
        no = S(.0006, -.0006, s.no); a, b, _ = cells(h, .0016, 5).T; col = mix((.016, .0145, .014), no); rough = rough * (1 - no) + (.20 + .16 * a) * no; hs = hs * (1 - no); lip = S(.0030, .0008, s.ld) * hd * ~s.inside; col = mix((.013, .011, .0105), lip * .95); rough = rough * (1 - lip) + .42 * lip; hs = hs * (1 - lip); i = s.inside; col[i] = (.020, .014, .013); rough[i] = .34; hs[i] = 0; A['in'] = i * 1.
        k = np.clip(s.mu * (.70 + .25 * n3), 0, .9); col = mix((.125, .100, .072), k * .85)
        pad = (V[:, 2] < .010) & (N[:, 2] < -.35) & (hd < .5); col[pad] = (.030, .026, .024); rough[pad] = .75; A.update(col=np.clip(col, .008, .8), rough=np.clip(rough, .16, .95), hs=hs)

    def texel(s, tx, col, rough, n, H, L):
        """woolly undercoat between the cards: strands with depth, not a smooth skin"""
        k = S(.006, .018, L); a = .65 * H['streak'] + .35 * H['fine']; return col * (1 + k * np.clip(1.5 * (a - .56), -.62, .5))[:, None], rough + .06 * k, n

    def eye_tex(s): return eye_disc(384, (.046, .019, .0075), (.008, .0045, .003), (.40, .40, 2.), np.random.default_rng(5), sclera=(.030, .020, .016), rad=.90, shadow=.35)
    def parts(s, rng, lod):
        o = [((v, nrm(n + [0, 0, -.38]), f, q), b) for (v, n, f, q), b in s.eyeparts(lod)] + s.mouth(lod); k = 7 if lod == 0 else 4
        if lod < 2: # claws: short, blunt, half in the hair
            for toe, b in (('toe_f_l', 'toe_f_'), ('toe_h_l', 'toe_h_')):
                q = s.V[(np.abs(s.V[:, 0] - BONES[toe][0][0] - .02) < .06) & (s.V[:, 1] > 0) & (s.V[:, 2] < .022)]; yc = (q[:, 1].min() + q[:, 1].max()) / 2; hwid = np.ptp(q[:, 1]) / 2
                for f in (-.68, -.24, .24, .68):
                    c = q[np.abs(q[:, 1] - yc - f * hwid) < .003]; c = c[(c[:, 2] > .006) & (c[:, 2] < .013)]; tip = np.array([c[:, 0].max(), yc + f * hwid, .0095]); d = nrm(np.array([1, f * .35, 0]))
                    for sg in (1, -1): m = np.array([1, sg, 1]); o.append((PT.tube(np.array([tip - d * .006 + [0, 0, .001], tip + d * .001 + [0, 0, .0002], tip + d * .0045 + [0, 0, -.0022], tip + d * .0066 + [0, 0, -.0052]]) * m, [.0024, .0022, .0016, .0007], PT.PATCH['horn'], k, squash=1.25), b + ('l' if sg > 0 else 'r')))
        if lod == 0: # whiskers
            r2 = np.random.default_rng(3); t = cKDTree(s.V)
            for i in range(18):
                a, b = i % 5, i // 5; p0 = s.V[t.query(warp(hw((.515 - .010 * a, .035, .806 - .0062 * b))))[1]]; L = r2.uniform(.022, .046); d = nrm(np.array([-.45 - .12 * a, .95, -.10 - .14 * b]) + r2.normal(0, .08, 3)); q = np.linspace(0, 1, 6)[:, None]; pt = p0 - d * .001 + q * L * d + q ** 2 * L * np.array([-.15, 0, -.22])
                for sg in (1, -1): o.append((PT.tube(pt * [1, sg, 1], .00020 * (1 - q[:, 0]) ** .8 + .00005, PT.PATCH['black'], 3), 'head'))
        return o

    def trim(s, sk):
        """cut the sheet between the lips along its middle, then shut the mouth; the jaw bone opens it"""
        n = nrm(sk['n']); q, cl = s.at(sk['v'], ['in', 'cl'], n, 4); f = sk['f']; j = sk['w'][:, s.names.index('jaw')]; jj = j[f]; cut = (np.ptp(jj, axis=1) > .30) & ((q > .1)[f].any(1)); sk['f'] = f = f[~cut]; sk['vc'] = sk['v'] + cl; g = U.vnormals_w(sk['vc'], f, np.unique(sk['v'].round(6), axis=0, return_inverse=True)[1].ravel()); mv = np.linalg.norm(cl, axis=1) > 1e-4; sk['nc'] = np.where(mv[:, None], g, n); return sk
    def mouth(s, lod):
        """palate and floor on their own bones, joined at the throat; two rows of teeth. everything of the jaw is lifted by the closing of the mouth"""
        o = []; hW = lambda P: warp(hw(P)); nx, ny = ((13, 9), (8, 7), (5, 5))[lod]; xs = np.linspace(.5335, .425, nx); u = np.linspace(-1, 1, ny); V, J = [], []; YN = lambda x: np.maximum(YI(x) - .0065, .006)
        for x in xs: V.append(np.stack([np.full(ny, x), u * YN(x), (ZC(x) + .0022 + .012 * (1 - u ** 2))], 1)); J.append(np.zeros(ny))
        for k in (.25, .5, .75): V.append(np.stack([np.full(ny, .425 - .006 * np.sin(np.pi * k)), u * .044, .8005 + .011 * (1 - u ** 2) - k * (.004 + .013 * (1 - u ** 2))], 1)); J.append(np.full(ny, k))
        for x in np.minimum(xs[::-1], .5125): V.append(np.stack([np.full(ny, x + FWD(x)), u * (YN(x + .004) - .0062), np.where(x > .447, ZC(x), .7965) - .0045 - .007 * (1 - u ** 2)], 1)); J.append(np.ones(ny))
        m = len(V); V, J = np.concatenate(V), np.concatenate(J); f = np.array([t for i in range(m - 1) for k in range(ny - 1) for a in [i * ny + k] for t in ((a, a + 1, a + ny + 1), (a, a + ny + 1, a + ny))]); v = hW(V); n = U.vnormals(v, f); c = hW((.48, 0, .783)); f, n = (f[:, ::-1], -n) if ((c - v) * n).sum() < 0 else (f, n); g = PT.PATCH['gum']; o.append(((v, n, f, np.stack([g[0] + .012 * V[:, 1] / .06, g[1] + .012 * (J * 2 - 1)], 1)), dict(head=1 - J, jaw=J)))
        t = np.linspace(0, 1, (12, 7, 4)[lod]); x = .452 + .056 * t; ns = (12, 8, 5)[lod]; line = np.stack([x, 0 * x, ZC(x) - .0020 - .004 * S(.8, 1., t)], 1); v, n, f, u_ = PT.tube(hW(line), HK * .0170 * np.sqrt(np.clip(1 - S(.55, 1.04, t) ** 2, .02, 1)), PT.PATCH['tongue'], ns); mid = np.repeat(hW(line), ns, 0); v = mid + (v - mid) * [1, 1, .22]; v[:, 2] -= .0016 * np.exp(-(v[:, 1] / .0035) ** 2) * (v[:, 2] > mid[:, 2]); n = U.vnormals(v, f); n = n if ((v - mid) * n).sum() > 0 else -n; o.append(((v, n, f, u_), 'jaw'))
        if lod == 2: return o
        k = (7, 4)[lod]
        def tooth(x, y, z, l, r, up, bone, sq=1., lean=0.): b = np.array([x, y, z + (.0045 if up < 0 else -.0030)]); t = np.linspace(0, 1, (5, 3)[lod]); p = b + np.stack([lean * l * t ** 2, -.10 * np.sign(y) * l * t ** 2, up * (l * t - .0015)], 1); a = PT.tube(hW(p), r * HK * np.array([1, 1.02, .82, .52, .10])[::(1, 2)[lod]], PT.PATCH['tooth'], k, squash=sq); o.append((a, bone))
        for sg in (1, -1): # incisors, canines, a gap, then low premolars growing towards the back
            for i, y in enumerate((.0024, .0072, .0118)): tooth(.5170 - 12 * y * y, sg * y, ZC(.52) - .0010, .0042 + .0005 * i, .0022 + .0003 * i, -1, 'head', .7); tooth(.5110 - 12 * y * y, sg * y * .84, ZC(.51) - .0005, .0036 + .0004 * i, .0019 + .0002 * i, 1, 'jaw', .7)
            tooth(.5045, sg * .0160, ZC(.505) + .0010, .0140, .0036, -1, 'head', 1., -.18); tooth(.5095, sg * .0138, ZC(.5075) - .0010, .0120, .0034, 1, 'jaw', 1., -.14)
            for i, x in enumerate((.490, .481, .471, .460)): a = YN(x) - .0080; tooth(x, sg * a, ZC(x) + .0020, .0036 + .0014 * i, .0026 + .0011 * i, -1, 'head', 1.6); tooth(x + .003, sg * (a - .0045), ZC(x) - .0020, .0034 + .0012 * i, .0025 + .0010 * i, 1, 'jaw', 1.6)
        return o

    def seg(s, L, lod): return (np.where(L < .0085, 1, np.where(L < .030, 2, 3)) if lod == 0 else np.where(L < .030, 1, 2)).astype(int)
    lodL = (0, .0045, .0065); wsmax = (1.8, 2.6, 4.5)


if __name__ == '__main__':
    a = sys.argv[1:]; fast = '--fast' in a; a = [x for x in a if x != '--fast']
    if 'atlas' in a: coat.atlas(WC, ROWS, 8, 256, 128, seed=31, rough=[.74] * 17 + [.80] * 12 + [.74] * 3, nstr=.65, gain=1.25); a.remove('atlas')
    if a: s = Hound()
    for q in a:
        if q == 'skin': s.skin('hound', fast)
        elif q == 'lods': s.lods('hound', 'SK_Elkhound', 'hound', ['elkhound_outfit', 'elkhound_hair'], (30000, 10500, 3400), (119000, 39000, 11800))

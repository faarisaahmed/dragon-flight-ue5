"""The elkhound's coat, colours and parts on hound_shape. Grey spitz: every guard hair is pale with a black tip, over a dense light undercoat;
black muzzle, ears and tail tip line; silver ruff, breeches, legs and the inside of the curl."""
import sys, os
from beast import *
import hound_shape as HS
from hound_shape import J_ as J, spline
kind = 'hound'; p = HS.make(); hair = (('streak', .020, .0011, 14), ('fine', .009, .00045, 10)); fur_slot = '_fur'; atlas = os.path.join(C, 'hound_fur'); scatter = .10; jl = (.80, 1.16); fstep = .0035; fh = .0045
patch = dict(horn=(.020, .017, .015), black=(.010, .009, .0085), tooth=(.62, .56, .43), tongue=(.42, .16, .15))
# pos, direction, length mm, lift deg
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
_G = Guides(GUIDES); SP = spline(HS.TAIL, 80); ST = nrm(np.gradient(SP, axis=0)); CURL = np.array([-.195, .012, .535])
from scipy.spatial import cKDTree; STREE = cKDTree(SP)
KS = HS.KS
def unit(mk):
    """marks in head measures at scale 1"""
    mk = np.array(mk); mk[:, [0, 2, 3, 4, 5, 10, 11]] /= KS; return mk
COR = p[14][6] / KS


def _bones():
    src = open(os.path.join(ROOT, 'Tools/Hound/build_hound.py')).read(); i = src.index('SPINE = ['); j = src.index('# --- the body: metaballs')

    class V(np.ndarray): # stands in for mathutils.Vector
        def __new__(c, a): return np.asarray(a, float).view(c)
        x = property(lambda s: float(s[0])); y = property(lambda s: float(s[1])); z = property(lambda s: float(s[2]))
    ns = {'V': V}; exec(src[i:j], ns); return {n: (np.array(h, float), np.array(t, float), q) for n, h, t, q in ns['bones']()}
bones = _bones()


def sculpt(q=1.): return HS.mesh_(.0036 * q)[1:]
def zoom(P, m): return .45 * (m[:, 6] > 0) + .25 * S(.10, .04, P[:, 2])


def tail(P):
    d, i = STREE.query(P, workers=8); on = (d < .030) & (P[:, 2] > .470) & (P[:, 0] < -.09); return on, i / (len(SP) - 1), ST[i], SP[i]


def fields(P, N, mk):
    mk = unit(mk); D, a = _G(P); L, lift = a[:, 0] / 1000, a[:, 1]; u, w = mk[:, 4], mk[:, 5]; hd = mk[:, 11] < .19; sy = np.sign(P[:, 1] + 1e-9); body = ~hd | (u < -.10)
    # stand-off coat: neck and chest roots stand up
    ruff = S(.20, .27, P[:, 0]) * S(.33, .42, P[:, 2]) * body; crest = S(.35, .9, N[:, 2]) * S(.15, .22, P[:, 0]) * body; L = L * (1 - .20 * body) * (1 - .34 * crest) * (1 - .10 * ruff); lift = lift * (1 + .35 * body) * (1 + .30 * ruff) * (1 - .45 * crest); lg = S(.27, .20, P[:, 2]) * (P[:, 2] < .30); L = L * (1 - .25 * lg - .28 * S(.075, .045, P[:, 2]))
    f = Q.wdir(p, np.array([-1., 0, .10])); hf = np.where(hd, S(-.035, .010, u), 0.); D = D * (1 - hf[:, None]) + (f + np.stack([0 * u, .22 * sy, -.10 * (w < -.01)], 1)) * hf[:, None]
    # short on the muzzle, growing to the cheek
    fl = .0030 + .0020 * S(.05, .015, u) + .0090 * S(.012, -.018, u) + .026 * S(-.006, -.045, u) * S(.040, .004, w) ; fl = np.where(w > .012, np.minimum(fl, .0042 + .018 * S(-.020, -.060, u)), fl); k = np.where(hd, S(-.10, -.055, u), 0.); L = L * (1 - k) + fl * k; lift = lift * (1 - k) + (10 + 24 * S(-.005, -.055, u)) * k
    e = mk[:, 6]; on = (e > .10) & hd; ax = Q.wdir(p, p[11][1]); inner = on & (mk[:, 7] > .0004) & (e < .62); L = np.where(on, np.where(inner, .0045 + .017 * S(.62, .12, e), .0045), L); D = np.where(on[:, None], ax * np.stack([1 + 0 * u, sy, 1 + 0 * u], 1), D); lift = np.where(on, np.where(inner, 24, 10), lift); L = np.where(on & ~inner & (np.abs(edge(P)) > .80), .0055, L)
    ld = np.where(mk[:, 1] > -.004, np.maximum(mk[:, 0], 0), .1); L = np.minimum(L, .0020 + ld * .35); L = np.minimum(L, .0022 + np.maximum(mk[:, 2] - .004, 0) * .4 + (u < .03)); L = np.where(hd & (u > COR), np.minimum(L, .0026 + np.abs(mk[:, 3]) * .5), L)
    on, t, tg, c = tail(P); r = nrm(P - c); out = nrm(c - CURL); o = (r * out).sum(1); d = nrm(tg * .95 + r * (.60 + .55 * S(-.1, -.8, o))[:, None] + out * .20); LT = (.072 - .006 * S(-.3, .8, o)) * (1 - .30 * S(.80, 1, t)) * (.72 + .28 * S(0, .12, t)); D = np.where(on[:, None], d, D); L = np.where(on, LT, L); lift = np.where(on, 40 + 14 * S(-.2, .8, o), lift); return D, L, lift


def nofur(P, N, mk):
    mk = unit(mk); u = mk[:, 4]; hd = mk[:, 11] < .19; mzl = hd & (u > .012); ear = hd & (mk[:, 6] > .16) & (mk[:, 6] < .98) & (np.abs(edge(P)) < .86) & ~((mk[:, 7] > .0004) & (mk[:, 6] < .55)) ; brow = hd & (mk[:, 5] > .006) & (u > -.020); lid = (mk[:, 0] < .0085) & (mk[:, 1] > -.004) & hd; mouth = hd & (np.abs(mk[:, 3]) < .004) & (u > COR - .004); inside = hd & (u > .0) & (np.abs(P[:, 1]) < .0195 * KS) & (np.abs(mk[:, 3]) < .012); sole = (P[:, 2] < .011) & (N[:, 2] < -.3); return mzl | ear | brow | lid | mouth | inside | sole


def edge(P):
    """-1..1 across the ear"""
    H = p[3]; E = p[11]; q = refl(P) - H[0]; h = np.stack([q @ H[1], q[:, 1], q @ H[2]], 1) - E[0]; a = h @ E[1] / p[14][9]; W = np.interp(a, np.linspace(0, 1, len(p[12])), p[12][:, 0]); return (h @ E[2]) / np.maximum(W, 1e-3)


def classes(P, N, mk):
    """0 body grey, 1 pale grey, 2 dark saddle, 3 cream, 4 ruff silver, 5 black face, 6 ticked cheek, 7 warm grey"""
    mk = unit(mk); x, y, z = P[:, 0], np.abs(P[:, 1]), P[:, 2]; u, w = mk[:, 4], mk[:, 5]; hd = mk[:, 11] < .19; n1 = noise(P, .085, 1, 3); n2 = noise(P, .035, 2, 2); W = np.zeros((len(P), 8)); K = lambda r, k: (W.__imul__((1 - k)[:, None]), W[:, r].__iadd__(k))
    W[:, 0] = 1; K(1, S(.40, .27, z + .02 * n1) * .85); K(2, S(.055, .012, y + .012 * n1) * S(.44, .47, z) * S(.24, .16, x) * .85); K(2, S(.375, .455, z + .030 * n1) * S(.23, .15, x + .03 * n1) * S(-.23, -.17, x) * .92); K(1, S(.35, .8, -n1) * .28 * (z > .33))
    # harness line: a pale stripe behind the shoulder with a dark one after it
    s_ = x + .30 * (z - .42) + .012 * n2; K(4, np.exp(-((s_ - .150) / .017) ** 2) * S(.32, .38, z) * .85); K(2, np.exp(-((s_ - .112) / .015) ** 2) * S(.33, .39, z) * .7)
    ru = S(.20, .27, x + .02 * n1) * S(.31, .37, z); K(4, ru * .70); K(0, ru * S(.05, .7, n1) * .75); K(2, ru * S(.60, .66, z + .01 * n1) * S(.03, .0, y) * .5)
    K(3, np.maximum(S(.245, .20, z + .012 * n1), S(-.17, -.215, x + .010 * n1) * S(.42, .37, z)) * .95); K(3, S(-.35, -.85, N[:, 2] + .15 * n1) * S(.36, .30, z) * (x < .2) * .8); K(5, np.exp(-(((x - .188) / .016) ** 2 + ((z - .125) / .030) ** 2)) * .25)
    lg = S(.24, .17, z); K(7, np.clip(lg * (.10 + .3 * n1), 0, .4)); K(1, np.clip(lg * (.18 - .4 * n2), 0, .4))
    on, t, tg, c = tail(P); o = (nrm(P - c) * nrm(c - CURL)).sum(1) + .25 * n2; K(3, on * 1.); K(2, on * S(.35, -.35, o) * .75 * S(.02, .2, t)); K(0, on * S(-.4, .1, o) * S(.6, .1, o) * .5)
    if hd.any():
        h = hd * 1.; back = S(-.055, -.125, u + .020 * n2); f = h * (1 - back); K(6, f); K(1, f * S(-.066, -.092, u + .012 * n2) * .8); K(5, f * np.clip(S(-.074, -.030, u + .014 * n2 + .20 * np.minimum(w + .030, 0)) * (.93 - .45 * S(.010, .030, w + .005 * n2) * S(.030, .004, u)), 0, .96)); K(5, h * S(.10, .30, mk[:, 6]) * .97)
        sp = np.exp(-((np.maximum(mk[:, 0], 0) - .0095) / .0045) ** 2) * (mk[:, 1] > -.004) * S(.012, -.012, u); K(6, h * sp * .55); br = np.exp(-(((u - .000) / .011) ** 2 + ((w - .023) / .006) ** 2)); K(1, h * br * .22); K(5, h * S(.012, .003, np.abs(P[:, 1]) + .004 * n2) * S(.015, .035, w) * S(.0, -.05, u) * .55); K(6, h * S(-.030, -.055, w + .006 * n2) * S(-.02, -.06, u) * .4)
    return np.maximum(W, 0)


k1, k2, k3 = (.036, .032, .029), (.022, .0195, .018), (.085, .077, .067); g1, g2, g3 = (.34, .315, .270), (.26, .238, .203), (.185, .168, .143); c1, c2, c3 = (.50, .455, .375), (.44, .398, .325), (.37, .334, .272)
OWN = (5,) # the bare black mask and ears keep their own, darker tone
ROWCOL = np.array([(.170, .155, .132), (.285, .262, .222), (.082, .074, .064), (.40, .36, .295), (.34, .312, .262), (.033, .028, .0245), (.115, .105, .092), (.20, .182, .152)])
BANDED = dict(n=96, w=1.7, n2=90, w2=1.8, len2=.74, clumps=13, pinch=.20, wave=2., waves=1., tint=.15, deep=.86, root=.94, lmin=.70, lmax=.99, spread=.96, lean=.04, jit=.14, plain=.30)
ROWS = [dict(BANDED, stops=[(0, g2), (.35, c3), (.60, g1), (.80, k3), (.92, k1), (1, k1)], stops2=[(0, g1), (1, c3)]), dict(BANDED, plain=.55, stops=[(0, g1), (.55, c3), (.78, g1), (.95, k3), (1, k1)], stops2=[(0, g1), (1, c3)]), dict(BANDED, plain=.12, stops=[(0, g3), (.25, g3), (.48, k3), (.64, k1), (1, k2)], stops2=[(0, k3), (1, g3)]),
 dict(BANDED, plain=0, stops=[(0, c3), (.4, c2), (1, c1)], stops2=[(0, c3), (1, c2)]), dict(BANDED, plain=.60, stops=[(0, g1), (.35, c3), (.75, c2), (.93, g2), (1, k3)], stops2=[(0, g1), (1, c2)], clumps=11, pinch=.24), dict(BANDED, n=100, clumps=12, pinch=.12, plain=0, stops=[(0, k3), (.3, k1), (1, k2)], stops2=[(0, k3), (1, k1)], tint=.25, lmin=.4), dict(BANDED, plain=.25, stops=[(0, g2), (.35, g2), (.62, g3), (.80, k3), (.93, k1), (1, k2)], stops2=[(0, g3), (1, g2)], tint=.18, lmin=.6), dict(BANDED, stops=[(0, g2), (.5, (.29, .25, .195)), (.8, (.18, .155, .125)), (1, k1)], stops2=[(0, g2), (1, g1)])]


def width(L, P, N, mk): return np.interp(L, [.003, .010, .03, .07], [.0045, .0068, .0120, .0165]), np.interp(L, [.003, .010, .03, .07], [2.2, 3.0, 4.4, 5.2]) * np.where(tail(P)[0], 2.6, 1.)
def seg(L, lod): return (np.where(L < .014, 1, np.where(L < .050, 2, 3)) if lod == 0 else np.where(L < .045, 1, 2)).astype(int)


_LAD = []
def ladder(w, rng):
    """a card takes one of the two atlas rows whose tones enclose the local mixture, so the coat grades instead of being a patchwork"""
    if not _LAD: rc = rowcol(atlas); t = np.log(rc @ [.3, .6, .1]); o = np.argsort(t); _LAD.extend([o, t[o], rc @ [.3, .6, .1]]); print('  tone ladder', o, np.exp(t[o]).round(3))
    o, t, lum = _LAD; x = np.log(np.maximum((w @ lum) / w.sum(1), 1e-4)) + rng.normal(0, .06, len(w)); i = np.clip(np.searchsorted(t, x) - 1, 0, len(t) - 2); f = np.clip((x - t[i]) / np.maximum(t[i + 1] - t[i], 1e-6), 0, 1); return o[i + (rng.random(len(w)) < f)]


def card(P, N, mk, L, W, rng):
    n = len(P); fz = (mk[:, 11] < .19 * KS) * S(-.110, -.070, mk[:, 4]); w = classes(P + rng.normal(0, .010, (n, 3)) * (np.minimum(1, L / .03) * (1 - .75 * fz))[:, None], N, mk); W = W * (1 - .35 * fz); row = ladder(w, rng); dark = (w @ (ROWCOL @ [.3, .6, .1])) / w.sum(1); row = np.where((fz > .25) & (dark < .15 - .05 * rng.random(n)) & (row != 5), 5, row) # grey rows have pale roots, which show as squares on the dark face
    L = L * (1 + .10 * noise(P, .03, 7, 2)); return row, L, W, dict(fly=.03, roll=np.interp(L, [.01, .05], [6, 13]), bend=.62, droop=.04, hug=np.interp(L, [.01, .06], [.10, .20]), curl=.10, nmix=.12, round_=.20)


def eye_tex(): return eye_disc(384, (.024, .0125, .0070), (.006, .004, .003), (.30, .30, 2.), np.random.default_rng(5), sclera=(.055, .035, .025), rad=.66)


def paint(P, N, mk, col, rough, hs, H):
    over, hw = Q.slit(P, mk, p)
    mk = unit(mk)
    u, w = mk[:, 4], mk[:, 5]; hd = mk[:, 11] < .19; mix = lambda c, k: col * (1 - k[:, None]) + np.array(c) * k[:, None]; n = noise(P, .0016, 31, 1); s = .8; fz = hd * (mk[:, 6] < .1); salt = S(.62, .92, H['fine']) * fz * S(.055, .0, u); col = mix((.33, .30, .25), salt * .17); pep = S(.42, .12, H['fine']) * fz * S(.0, -.05, u); col = mix((.05, .044, .038), pep * .5); rough = rough + .12 * hd
    ld = mk[:, 0]; near = (mk[:, 1] > -.002) & hd; rim = S(.0026, .0008, ld) * near; col = mix((.012, .010, .0095), rim); rough = rough * (1 - rim) + .16 * rim; hs = hs * (1 - rim)
    # nose leather: cobbled, moist
    q = np.linalg.norm(np.stack([(u - .0865) / 1.05, np.abs(P[:, 1]) / KS * .86, (w + .0085) * 1.05], 1), axis=1); nose = S(.0148, .0128, q + .0006 * n) * hd * (u > .076); a, b, _ = cells(P, .0013, 5).T; col = mix((.013, .0115, .011), nose); rough = rough * (1 - nose) + (.30 + .10 * a) * nose; hs = hs * (1 - nose); hole = S(.0004, -.0010, mk[:, 2]) * hd; col = mix((.002, .0015, .0015), hole)
    lip = np.exp(-(mk[:, 3] / .0020) ** 2) * hd * S(COR - .004, COR + .002, u); col = mix((.012, .010, .0095), lip * .95); rough = rough * (1 - lip) + .28 * lip; hs = hs * (1 - lip); ins = hd & (u > -.004) & (np.abs(P[:, 1]) < hw + .0025) & (np.abs(over) < .0080) & (u < .081); up = ins & (np.abs(P[:, 1]) < hw + .0004) & (u < .0775); col[up] = np.array([.21, .075, .068]) * (.75 + .5 * noise(P[up], .004, 8, 2))[:, None].clip(.6, 1.3); rough[up] = .30; hs = np.where(up, 0, hs)
    inn = hd & (mk[:, 6] > .05) & (mk[:, 7] > 0); k = S(.0, .0012, mk[:, 7]) * inn * S(.92, .6, np.abs(edge(P))); col = mix((.075, .058, .050), k * .75); hs = hs * (1 - .5 * k)
    pad = (P[:, 2] < .013) & (N[:, 2] < -.45); col[pad] = (.030, .026, .024); rough[pad] = .75; hs = np.where(pad, .2, hs); return col, rough, hs


def head2w(q): return Q.world(p, np.asarray(q, float) * KS)


def parts(rng, lod):
    o = []; E = p[7]; s = (30, 12) if lod == 0 else (14, 5) if lod == 1 else (8, 3); mz = lambda u: Q.mouth_z(u * KS, p[10]) / KS
    for sg in (1, -1):
        m = np.array([1, sg, 1]); o.append((tuck(p, PT.eyeball(Q.world(p, E[0]) * m, Q.wdir(p, E[3]) * m, (0, 0, 1), p[14][4], PT.PATCH['eye'], *s, bulge=.05)), 'head'))
        if lod < 2:
            def T(u, y, dz, L, r, lean=0, b='head', sg=sg): a = np.array([[u, y, mz(u) + .0030 + dz], [u + lean * .6, y, mz(u) + .0030 + dz + L * .6], [u + lean, y + .0004, mz(u) + .0030 + dz + L]]); o.append((PT.tube(head2w(a) * [1, sg, 1], [r * KS, r * .72 * KS, r * .12 * KS], PT.PATCH['tooth'], 7 if lod == 0 else 4), b))
            T(.0650, .0106, .0050, -.0128, .0024, -.0018); T(.0700, .0096, -.0052, .0110, .0022, -.0012, 'jaw')
            if lod == 0:
                for i, y in enumerate((.0014, .0038, .0062)): T(.0742 - .0011 * i, y * 1.25, .0042, -.0050, .0015); T(.0730 - .0010 * i, y * 1.15, -.0045, .0048, .0013, 0, 'jaw')
                for i, x in enumerate((.055, .046, .036, .025, .014)): T(x, .0116 + .0005 * i, .0050, -.0068 - .0007 * i, .0024 + .0003 * i); T(x + .004, .0106 + .0005 * i, -.0050, .0060 + .0006 * i, .0022 + .0003 * i, 0, 'jaw')
            for toe, b in ((J['toe_f_l'], 'toe_f_'), (J['toe_h_l'], 'toe_h_')):
                for a, c in ((.004, -.0188), (.0185, -.0067), (.0185, .0067), (.004, .0188)):
                    q = np.array([toe[0] + a + .0185, toe[1] + c * 1.05, .0100]); d = nrm(np.array([1, c * 6, 0.])); o.append((PT.tube(np.array([q - d * .003, q + d * .004 + [0, 0, .0004], q + d * .0085 + [0, 0, -.0020], q + d * .0115 + [0, 0, -.0060]]) * m, [.0022, .0020, .0013, .0003], PT.PATCH['horn'], 7 if lod == 0 else 4, squash=1.25), b + ('l' if sg > 0 else 'r')))
        if lod == 0:
            r2 = np.random.default_rng(3)
            for i in range(20):
                a = i % 5; b = i // 5; q0 = np.array([.066 - .008 * a, .0245, -.0165 - .0045 * b]); W0 = project(Q.quad, head2w(q0)[None], p, 10, maxd=.02)[0]; L = r2.uniform(.026, .050); d = nrm(np.array([-.45 - .12 * a, .95, -.10 - .14 * b]) + r2.normal(0, .08, 3)); t = np.linspace(0, 1, 6)[:, None]; pts = W0 + t * L * d + t ** 2 * L * np.array([-.15, 0, -.22]); o.append((PT.tube(pts * m, .00020 * (1 - t[:, 0]) ** .8 + .00005, PT.PATCH['black'], 3), 'head'))
            for i in range(3): W0 = project(Q.quad, head2w([.004 + .002 * i, .024 + .003 * i, .024])[None], p, 10, maxd=.02)[0]; t = np.linspace(0, 1, 5)[:, None]; o.append((PT.tube((W0 + t * .012 * np.array([.35, .45, .8]) + t ** 2 * .006 * np.array([-1, .3, 0])) * m, .00013 * (1 - t[:, 0]) ** .8 + .00004, PT.PATCH['black'], 3), 'head'))
    if lod < 2: u = np.linspace(.006, .062, 6); a = np.stack([u, 0 * u, np.array([mz(k) for k in u]) - .0016], 1); o.append((PT.tube(head2w(a), [.0090, .0100, .0100, .0094, .0080, .0044], PT.PATCH['tongue'], 12, squash=.36), 'jaw'))
    return o


def fix_weights(v, mk, W, names):
    B = v - .0022 * nrm(grad(Q.quad, v, p, .0006)); over = Q.slit(B, Q.marks(B, p), p)[0]; mk = unit(mk) # which lip: by the flesh behind the vertex
    u, w = mk[:, 4], mk[:, 5]; hd = S(-.105, -.045, u) * S(.185, .125, mk[:, 11]); I = names.index; below = (over < 0) * 1.; fr = S(COR - .012, COR + .006, u) * below + 0; cor = S(-.050, -.008, u) * S(-.030, -.056, w) * (u <= COR + .006); j = np.clip(np.maximum(fr, cor), 0, 1); T = np.zeros_like(W); T[:, I('jaw')] = j; T[:, I('head')] = 1 - j; K = W.copy(); K[:, [I('jaw'), I('ear_l'), I('ear_r')]] = 0; K /= np.maximum(K.sum(1, keepdims=True), 1e-6); W = K * (1 - hd)[:, None] + T * hd[:, None]; e = np.where(mk[:, 11] < .2, S(.02, .30, mk[:, 6]), 0.); E = np.zeros_like(W); E[v[:, 1] > 0, I('ear_l')] = 1; E[v[:, 1] <= 0, I('ear_r')] = 1; return W * (1 - e[:, None]) + E * e[:, None]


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


TAIL_CURL = dict(tail_01=(16, 0), tail_02=(14, 3), tail_03=(24, 5), tail_04=(38, 8))     # degrees: pitch forward over the back, yaw to the left; each about the bone's own head in world axes
def curl(r):
    for n, (a, b) in TAIL_CURL.items(): r.pitch(n, a); r.yaw(n, b)

"""The white bear: the warped sculpt (cache/bear_low.npz, base by Pat Crandley, CC-BY) held as a distance grid; lids, nose leather, nostrils, lips and claws new;
coat, paint and pose in one file.  bear_make.py [size] [--fast] [--out DIR] [--noskin]"""
import sys, os, json
from beast import *
LM = json.load(open(os.path.join(C, 'bear_lm.json'))); kind = 'white_bear'
GUIDES = [((1.345,0,.795),(-1,0,.55),5,10),((1.29,0,.822),(-1,0,.45),7,10),((1.20,0,.880),(-.85,0,.5),10,12),((1.33,.044,.745),(-1,.1,-.1),6,10),((1.24,.057,.79),(-1,.15,-.1),9,12),((1.27,.040,.690),(-1,.1,-.3),10,14),((1.15,0,.925),(-.85,0,.45),14,14),((1.14,.065,.905),(-.85,.45,.25),12,12),((1.06,.118,.885),(-.9,.35,-.2),24,16),
 ((1.08,0,.965),(-.9,0,.4),20,16),((1.00,0,1.01),(-.95,0,.2),28,18),((1.0,.148,.865),(-.9,.15,-.45),40,22),((1.02,.06,.73),(-.85,.1,-.55),48,26),((.97,.132,1.035),(-.35,.25,.9),16,20),((.982,.120,1.005),(-.1,.6,.75),26,30),((.945,.135,1.01),(-.6,.3,.6),22,20),
 ((.88,0,1.06),(-1,0,.0),46,18),((.80,.185,.90),(-.88,.1,-.5),58,20),((.85,.03,.75),(-.65,0,-.8),78,26),((.70,0,.71),(-.5,0,-.9),92,26),((.60,0,1.15),(-1,0,.1),58,16),((.32,0,1.245),(-1,0,0),64,15),((.05,0,1.24),(-1,0,.1),62,13),((-.35,0,1.31),(-1,0,-.05),60,13),((-.70,0,1.17),(-.65,0,-.8),62,14),((-.84,0,.97),(-.25,0,-1),70,16),
 ((.36,.25,1.13),(-.85,.25,-.5),60,14),((.34,.335,.90),(-.55,.05,-.85),58,14),((.10,.345,.86),(-.85,0,-.55),58,13),((-.10,.25,1.12),(-.9,.2,-.4),60,13),((-.38,.365,.85),(-.55,0,-.85),62,14),((-.62,.25,.95),(-.45,.05,-.9),64,16),((-.74,.10,.68),(-.2,0,-1),82,20),
 ((.1,.12,.52),(-.65,0,-.8),105,34),((-.1,0,.51),(-.7,0,-.75),110,36),((.35,0,.54),(-.5,0,-.9),100,30),((.15,.28,.62),(-.7,0,-.75),85,22),
 ((.50,.28,.60),(-.25,.05,-1),52,14),((.33,.24,.55),(-.6,.1,-.8),88,26),((.55,.225,.42),(-.05,0,-1),40,12),((.36,.225,.34),(-.5,0,-.9),80,28),((.40,.225,.18),(-.45,0,-.9),70,26),((.54,.24,.22),(.05,0,-1),36,14),((.46,.31,.25),(-.15,.15,-1),44,16),((.46,.14,.25),(-.15,-.15,-1),44,16),
 ((.60,.2275,.12),(.75,0,-.65),34,18),((.68,.2275,.06),(.85,0,-.5),30,16),((.58,.32,.05),(.45,.6,-.6),36,24),((.58,.135,.05),(.45,-.6,-.6),36,24),((.41,.225,.05),(-.5,0,-.85),44,26),
 ((-.22,.27,.62),(-.1,.05,-1),58,15),((-.50,.27,.50),(-.35,0,-.95),84,24),((-.30,.25,.32),(.0,0,-1),42,14),((-.52,.25,.25),(-.35,0,-.95),72,26),((-.42,.33,.25),(-.15,.15,-1),46,16),((-.42,.16,.25),(-.15,-.15,-1),46,16),((-.26,.2425,.12),(.75,0,-.65),34,18),((-.18,.2425,.06),(.85,0,-.5),30,16),((-.32,.33,.05),(.45,.6,-.6),36,24),((-.32,.155,.05),(.45,-.6,-.6),36,24),((-.55,.245,.05),(-.5,0,-.85),46,26)]
_G = Guides(GUIDES); O = np.array([1.143, 0, .888]); PITCH = 27.


def base():
    f = os.path.join(C, 'bear_grid.npz')
    if not os.path.exists(f): z = np.load(os.path.join(C, 'bear_low.npz')); v, inv = np.unique(z['v'].astype('f8').round(5), axis=0, return_inverse=True); t = inv.ravel()[z['f']]; t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]; P, N = coat.surface_points(v, t, rast.vnormals(v, t), .0032); F = coat.Field(P, N, h=.005, pad=.07); np.savez(f, D=F.D, g=np.r_[F.lo, F.h])
    z = np.load(f); D = z['D'].astype('f8'); g = z['g']; from scipy.ndimage import gaussian_filter as gf
    # the old sculpt's own eyes, nostrils and lips would show through beside the new ones: smooth them away
    X = np.stack(np.meshgrid(*[np.arange(n) * g[3] + g[i] for i, n in enumerate(D.shape)], indexing='ij'), -1); ey = np.array(LM['eye'][0]); r = np.minimum(np.linalg.norm(X - ey, axis=-1), np.linalg.norm(X - ey * [1, -1, 1], axis=-1)); w = S(.060, .032, r); D = D * (1 - w) + gf(D, 3.6) * w; w = S(.110, .070, np.linalg.norm(X - [LM['nose'][0] - .015, 0, LM['nose'][2] - .02], axis=-1)); return D * (1 - w) + gf(D, 2.0) * w, g


a_ = math.radians(PITCH); toh = lambda x, z: ((x - O[0]) * math.cos(a_) - (z - O[2]) * math.sin(a_), (x - O[0]) * math.sin(a_) + (z - O[2]) * math.cos(a_))
mou = [tuple(1e3 * k for k in toh(x, z)) for x, z in LM['mouth']]; NU, NW = [1e3 * k for k in toh(LM['nose'][0], LM['nose'][2])]; CU = 1e3 * toh(LM['mouth_corner'], np.interp(LM['mouth_corner'], [q[0] for q in LM['mouth']], [q[1] for q in LM['mouth']]))[0]
print('  nose', round(NU), round(NW), 'mouth', [(round(a), round(b)) for a, b in mou], 'corner', round(CU))
HEAD = dict(s=1.35, o=O, pitch=PITCH, R=14.5, op=(12.2, 7.2, 6.2), axis=LM['eye'][1], eye=(0, 0, 0), tilt=12, sink=.60, lidk=17, corner=CU, over=2.0, nk=2.6, groove=1.6, reach=330, hk=4, lidfold=1.1, mouth=mou, nos_u=NU + 60,
 ell=[(NU - 6, 0, NW + 2, 22, 28, 22, -12, 0, 7), (NU - 4, 18, NW - 4, 17, 13, 15, 0, -10, 6)], nos=[(0, 11, NW + 9, 1.6), (0, 14.5, NW + 3, 4.6), (0, 20, NW - 3, 3.0), (0, 26, NW - 5, 1.2)])
p = Q.pack(None, [], HEAD, base()); s_ = HEAD['s']; hair = (('streak', .040, .0018, 14), ('fine', .016, .0008, 10)); fur_slot = '_fur'; atlas = os.path.join(C, 'bear_fur'); scatter = .16; jl = (.75, 1.18); fstep = .007; fh = .010
patch = dict(horn=(.030, .025, .021), black=(.014, .012, .011)); E_ = p[7]


def sculpt(q=1.): return Q.sculpt(p, .0085 * q, (-.90, -.375, -.012), (1.40, .375, 1.33), .0016, .07)
def zoom(P, m): return .35 * S(.36, .22, m[:, 11]) + .35 * S(.10, .05, P[:, 2])


def fields(P, N, mk):
    D, a = _G(P); L, lift = a[:, 0] / 1000 * 1.05, a[:, 1]; u, w = mk[:, 4], mk[:, 5]; hd = mk[:, 11] < .32; L = L * (1 + .16 * noise(P, .11, 5, 2)); ld = np.where((mk[:, 1] > -.005) & hd, np.maximum(mk[:, 0], 0), .2); L = np.minimum(L, .0035 + np.maximum(ld - .006, 0) * .30); L = np.where(hd, np.minimum(L, .0040 + np.maximum(nosed(P, mk), 0) * .35), L); L = np.where(hd & (u > p[14][6]), np.minimum(L, .0045 + np.abs(mk[:, 3]) * .6), L); return D, np.maximum(L, .0035), np.where(hd & (u > .02), np.minimum(lift, 11), lift)


def nosed(P, mk):
    """distance from the edge of the nose leather"""
    u, w = mk[:, 4] - NU / 1e3, mk[:, 5] - NW / 1e3; return np.where(mk[:, 11] < .33, (np.sqrt((np.minimum(u - .012, 0) / .026) ** 2 + (P[:, 1] / .0305) ** 2 + ((w - .003 + .45 * np.minimum(u, 0)) / .0225) ** 2) - 1) * .025, 1.)


def nofur(P, N, mk): hd = mk[:, 11] < .32; return hd & (fields(P, N, mk)[1] < .0080 + .0016 * noise(P, .010, 23, 2)) | ((P[:, 2] < .018) & (N[:, 2] < -.4)) | hd & ((nosed(P, mk) < .0015) | (mk[:, 0] < .021 + .006 * noise(P, .012, 19, 2)) & (mk[:, 1] > -.012) | (np.abs(mk[:, 3]) < .006) & (mk[:, 4] > p[14][6]) | (mk[:, 4] > .135 + .03 * noise(P, .02, 9, 2)))


def classes(P, N, mk):
    """0 long ivory 1 yellow-stained 2 damp, clumped 3 short white face 4 grey muzzle 5 long pale straw"""
    x, y, z = P[:, 0], np.abs(P[:, 1]), P[:, 2]; u, w = mk[:, 4], mk[:, 5]; n1 = noise(P, .16, 1, 3); n2 = noise(P, .06, 2, 2); W = np.zeros((len(P), 8)); face = S(-.10, .04, u + .03 * n2) * (mk[:, 11] < .40); low = S(.30, .0, z + .05 * n1 + .04 * n2); bel = S(-.45, -.9, N[:, 2]) * S(.75, .55, z) * (z > .3); wet = np.clip(np.maximum(low * .60, bel * .5) + .15 * n1 * S(.7, .4, z), 0, .8) * (1 - face); yel = np.clip(.30 * S(1.15, .6, z) + .32 * n1 + .35 * S(-.45, -.75, x) + .25 * S(.5, .8, x) * S(.85, .75, z) + .12 * n2, 0, .9) * (1 - wet) * (1 - .75 * face); gm = S(.060, .165, u + .02 * n2 + .35 * np.maximum(0, w * 0)) * (.45 + .55 * S(.05, .025, y + .008 * n2)); W[:, 2] = wet; W[:, 1] = yel; r = np.clip(1 - wet - yel, 0, 1); W[:, 3] = r * face * (1 - gm); W[:, 4] = r * face * gm; W[:, 5] = r * (1 - face) * np.clip(.45 + .6 * n2, 0, 1); W[:, 0] = r * (1 - face) - W[:, 5]; return W


i1, i2, i3 = (.74, .665, .52), (.68, .595, .44), (.59, .50, .35); y1, y2 = (.70, .59, .405), (.60, .485, .305); d1, d2 = (.50, .415, .285), (.42, .34, .225)
ROWCOL = np.array([(.66, .59, .45), (.57, .47, .31), (.42, .345, .235), (.66, .60, .49), (.55, .50, .415), (.60, .515, .37), (.6, .5, .4), (.6, .5, .4)])
G_ = dict(n=36, w=2.2, n2=50, w2=1.8, len2=.72, clumps=4, pinch=.55, wave=4., waves=1.4, kink=1., tint=.08, deep=.86, root=.92, lmin=.6, lmax=.98, spread=.82, lean=.07)
ROWS = [dict(G_, stops=[(0, i3), (.4, i2), (1, i1)]), dict(G_, stops=[(0, y2), (.5, y1), (1, i2)]), dict(G_, clumps=2, pinch=.84, wave=6, stops=[(0, d2), (.5, d1), (1, y2)], tint=.14), dict(G_, n=66, w=2.3, clumps=7, pinch=.2, wave=1.2, waves=1., kink=0, lmin=.45, stops=[(0, i2), (1, i1)]), dict(G_, n=66, w=2.3, clumps=7, pinch=.2, wave=1.2, waves=1., kink=0, lmin=.45, stops=[(0, (.56, .505, .415)), (1, (.645, .585, .48))], tint=.10), dict(G_, clumps=2, pinch=.76, stops=[(0, y2), (.4, i3), (1, i2)])]; ROWS += [ROWS[0]] * 2


def width(L, P, N, mk): return np.interp(L, [.004, .015, .04, .09], [.007, .013, .024, .034]), np.interp(L, [.004, .015, .04, .09], [2.6, 3.4, 4.6, 5.2])
def seg(L, lod): return np.where(L < .016, 1, np.where(L < .055, 2, 3)).astype(int)
def card(P, N, mk, L, W, rng): c = np.cumsum(classes(P + rng.normal(0, .02, P.shape), N, mk), 1); row = (rng.random(len(P))[:, None] * c[:, -1:] > c).sum(1).clip(0, 7); return row, L, W, dict(fly=.06, roll=np.interp(L, [.015, .06], [5, 12]), bend=.70, droop=.10, hug=.10, curl=.12, nmix=.10, round_=.18)
def eye_tex(): return eye_disc(384, (.040, .021, .011), (.006, .004, .003), (.30, .30, 2.), np.random.default_rng(5), sclera=(.040, .026, .020), rad=.68)


def paint(P, N, mk, col, rough, hs, H):
    u, w = mk[:, 4], mk[:, 5]; hd = mk[:, 11] < .33; mix = lambda c, k: col * (1 - k[:, None]) + np.array(c) * k[:, None]; n = noise(P, .0022, 31, 1); n3 = noise(P, .008, 32, 3); ld = np.maximum(mk[:, 0], 0); near = (mk[:, 1] > -.002) & hd; dk = (.015, .0125, .0115); rim = S(.0050, .0018, ld) * near; col = mix((.09, .078, .066), S(.017, .005, ld) * near * .50 * (1 + .5 * n3)); col = mix(dk, rim); rough = rough * (1 - rim) + .16 * rim; hs = hs * (1 - rim); eu, ev = eye_uv_(P); tr = np.exp(-((ev + .003) / .0035) ** 2) * S(-.010, -.015, -eu) * 0; q = nosed(P, mk); a, b, _ = cells(P, .0021, 5).T; nz = S(.0026, -.0012, q + .0007 * n3 + .0016 * (H['fine'] - .5)); col = mix((.017, .0145, .0135), nz); col *= (1 - .3 * nz * S(.6, .8, b))[:, None]; rough = rough * (1 - nz) + (.28 + .12 * a) * nz; hs = hs * (1 - nz); fz = S(.016, .0, q + .004 * n3) * (1 - nz) * hd; col = mix((.11, .10, .088), fz * .6); hole = S(.0008, -.0014, mk[:, 2]) * hd; col = mix((.0025, .002, .002), hole); wob = mk[:, 3] + .0012 * n3; lip = np.exp(-(wob / .0036) ** 2) * hd * S(p[14][6] - .006, p[14][6] + .010, u); col = mix(dk, lip * .92); rough = rough * (1 - lip) + .30 * lip; hs = hs * (1 - lip); lb = np.exp(-((wob + .006) / .006) ** 2) * hd * S(p[14][6] + .01, p[14][6] + .05, u); col = mix((.10, .088, .078), lb * .6); pad = (P[:, 2] < .018) & (N[:, 2] < -.4); col[pad] = (.045, .038, .033); return col, rough, hs


def eye_uv_(P): H, E = p[3], p[7]; q = refl(P) - H[0]; h = np.stack([q @ H[1], q[:, 1], q @ H[2]], 1) - E[0]; return h @ E[1], h @ E[2]


def parts(rng, lod):
    o = []; E = p[7]
    for sg in (1, -1):
        m = np.array([1, sg, 1]); o.append((tuck(p, PT.eyeball(Q.world(p, E[0]) * m, Q.wdir(p, E[3]) * m, (0, 0, 1), p[14][4], PT.PATCH['eye'], 40, 18, bulge=.05)), 'root'))
        for x, y, z, a in LM['claws']: q = np.array([x + .010, sg * y, z + .004]); d = np.array([1, sg * a * .18, 0]); o.append((PT.tube([q - d * .016, q + d * .008, q + d * .022 + [0, 0, -.003], q + d * .034 + [0, 0, -.010], q + d * .043 + [0, 0, -.021]], [.0088, .0084, .0066, .0042, .0009], PT.PATCH['horn'], 12, squash=1.25), 'root'))
        for i in range(11): a, b = i % 4, i // 4; q = np.array([NU / 1e3 - .030 - .011 * a, .06, NW / 1e3 - .018 - .010 * b]); W0 = project(Q.quad, Q.world(p, q)[None], p, 14, maxd=.08)[0]; L = rng.uniform(.025, .050); d = nrm(np.array([-.3 - .1 * a, .95, -.15 - .15 * b]) + rng.normal(0, .1, 3)); t = np.linspace(0, 1, 6)[:, None]; o.append((PT.tube((W0 + t * L * d + t ** 2 * L * np.array([-.1, 0, -.25])) * m, .00030 * (1 - t[:, 0]) ** .8 + .00006, PT.PATCH['black'], 3), 'root'))
    return o


def pose(V):
    """walking: opposite legs swung, head turned a little to its left"""
    V = V.copy(); x, y, z = V.T; s = np.sign(y); k = np.clip(np.abs(y) / .09, 0, 1); w = S(.86, .10, z); V[:, 0] = x + np.where(x > .12, .115 * s, -.105 * s) * k * w * np.where(x > .12, S(.95, .80, x), 1); a = .20 * S(.62, 1.15, x); dx, dy = V[:, 0] - .62, y; ca, sa = np.cos(a), np.sin(a); V[:, 0] = .62 + dx * ca - dy * sa; V[:, 1] = dx * sa + dy * ca; return V


def main():
    a = sys.argv[1:]; fast = '--fast' in a; size = next((int(q) for q in a if q.isdigit()), 4096); out = a[a.index('--out') + 1] if '--out' in a else OUT; M = sys.modules[__name__]; coat.atlas(atlas, ROWS, 8, 256, 512, 61, rough=.66, nstr=.7, gain=1.25)
    if '--noskin' in a: z = np.load(os.path.join(C, kind + '_skin.npz')); sk = {k: z[k] for k in z}
    else: sk = skin(M, size, fast, 110000, kind)
    A = merge([sk] + [dict(v=v, n=n, uv=u, f=np.asarray(f)) for (v, n, f, u), _ in parts(np.random.default_rng(11), 0)]); K = groom(M, sk, 420000 // (2 if fast else 1)); from seal_build import deform; o = []
    for q in (A, K): v, n = deform(pose, q['v'], q['n']); v[:, 2] = np.where(v[:, 2] < .004, .004 * np.exp(np.clip(v[:, 2] / .004 - 1, -4, 0)), v[:, 2]); o.append(dict(q, v=v, n=n))
    write_glb(os.path.join(out, 'white_bear.glb'), 'white_bear', M, *o, kind)
if __name__ == '__main__': main()

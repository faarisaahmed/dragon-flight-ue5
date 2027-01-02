"""Faroese ewe, Soay ram and lamb on the scanned shape of sheep_scan.py.   python sheep.py atlas | <ewe|ram|lamb> [skin] [stand|graze|lie ...] [lods] [--fast]"""
import os, sys, numpy as np
from anim import *
import sheep_scan as SC
from fuse import Eye
WC = os.path.join(C, 'fleece')
lin = lambda *c: np.array(c, float)
ML = lambda x: np.interp(x, [-.015, .0, .03, .06, .07, .077], [-.034, -.0362, -.0375, -.0363, -.0345, -.0268])  # where the lips meet, read off the scan
# hair recipes; colours are linear albedo. every light row keeps its root at 75 % or more of the tip
def lock(c, k=1.12, **q):
    """a staple of long wool: a few crimped locks side by side, each of many fine fibres, open and uneven at the tip"""
    c = np.array(c); d = dict(n=130, w=1.9, n2=90, w2=1.7, len2=.86, clumps=5, cl=.62, pinch=.58, pp=1.2, wave=13., waves=3.6, coh=.86, kink=1.0, tint=.07, deep=.86, root=.94, lmin=.70, lmax=1., spread=.88, lean=.07, taper=.55, dome=.45, stops=[(0, c * .90), (.4, c), (.85, c * k), (1, c * k)], stops2=[(0, c * .88), (1, c)]); d.update(q); return d
def short(c, tip=1.10, **q):
    c = np.array(c); d = dict(n=26, w=7.0, n2=26, w2=6.5, len2=.75, clumps=8, cl=.6, pinch=.22, pp=1.5, wave=4., waves=.7, tint=.09, deep=.88, root=.92, lmin=.45, lmax=1., spread=.92, lean=.07, taper=.7, stops=[(0, c * .92), (.6, c), (1, np.minimum(c * tip, .8))], stops2=[(0, c * .88), (1, c)]); d.update(q); return d
def curl(c, **q): d = dict(c=c, curls=4, rad=46, band=26, n=46, w=2.9, tint=.14, wob=.42, turns=(.40, .95), slope=.5); d.update(q); return d
def staple(c, k=1.15, **q):
    """two or three thick wavy staples with a closed core and split tips: they still read as locks when the picture is shrunk to a quarter"""
    c = np.array(c); d = dict(n=150, w=3.3, n2=40, w2=2.2, len2=1.05, clumps=3, cl=.66, pinch=.90, pp=.6, wave=17., waves=3.1, coh=.92, kink=2.4, tint=.17, deep=.48, root=.52, lmin=.66, lmax=1., spread=.74, lean=.05, taper=.42, dome=.75, stops=[(0, c * .66), (.3, c * .92), (.75, c * k), (1, c * k * 1.04)], stops2=[(0, c * .62), (1, c * .95)]); d.update(q); return d
DK = dict(k=1.9, clumps=5, waves=3., wave=15, pinch=.62, tint=.14)
DS = dict(k=1.8, clumps=4, waves=2.1, wave=15., tint=.20, pinch=.88)
ROWS = [staple((.66, .565, .405)), staple((.60, .495, .335), clumps=2, wave=20), staple((.52, .42, .28)), staple((.36, .275, .17), clumps=4, pinch=.9), staple((.64, .55, .40), clumps=4, waves=2., spread=.84),
        curl((.67, .565, .405)), lock((.62, .515, .36), n=44, w=3.4, n2=50, w2=3.2, wave=27, waves=1.7, clumps=5, cl=.75, pinch=.45, spread=.92, tint=.12, dome=.35, lmin=.6, taper=.7), short((.66, .575, .44)), short((.50, .395, .265)), short((.60, .49, .40), n=16, n2=8, lmin=.35),
        staple((.066, .038, .024), **DS), staple((.044, .028, .019), **DS), staple((.098, .056, .033), **DS), dict(lock((.026, .021, .018)), stops=[(0, (.02, .017, .015)), (.55, (.05, .038, .03)), (1, (.24, .18, .125))], clumps=6, pinch=.45, wave=5, waves=1.3, tint=.25), short((.044, .032, .024), 1.8, tint=.22), short((.35, .285, .20))]
KIND = dict(ewe=dict(s=1., seed=0), ram=dict(s=1.04, seed=40), lamb=dict(s=.55, seed=80))


class Sheep(Animal):
    atlas = WC; nrow = 16; slot = '_wool'; jl = (.75, 1.15)

    def __init__(s, kind):
        s.kind = kind; s.s = KIND[kind]['s']; s.sd = KIND[kind]['seed']; z = SC.raw(); V, F = z['V'], z['F'].astype('i8'); s.K = z['K'].astype(float); s.tag = z['tag']; h = SC.from_world(V); V, s.rimd = SC.earturn(V, h, s.tag, dict(ewe=4, ram=0, lamb=8)[kind], dict(ewe=1.12, ram=1.05, lamb=1.18)[kind]); V, s.bones, s.hx, s.hs = SC.shape(kind, V, F); s.h = h; V = s.knobs(V) if kind == 'lamb' else V; V = s.fleece(V, F)
        e = Eye((-.0470, .0605, .0525), (.66, .74, .10), (0, 0, 1), .0145, .0112, .0078, .0064, slant=-.20); s.eyes = []
        for q in (e, e.mirror()):
            k = s.hs * (1.22 if kind == 'lamb' else 1.10); q.c0 = q.c.copy(); at = q.c + q.n * q.r; q.n, q.u, q.f = s.hx(q.n[None], 1)[0], s.hx(q.u[None], 1)[0], s.hx(q.f[None], 1)[0]; q.r, q.a, q.b, q.b2 = q.r * k, q.a * k, q.b * k * (1.12 if kind == 'lamb' else 1), q.b2 * k * (1.12 if kind == 'lamb' else 1); q.lid *= k; at = s.hx(at[None])[0]; d, i = cKDTree(V).query(at + q.n * .001, k=30); at = at + q.n * (np.median((V[i] - at) @ q.n) + .0012 * k); q.c = at - q.n * q.r; V = q.set(V, F, soft=.0075 * k, fold=.0010 * k); s.eyes.append(q)
        
        if kind == 'ram': V, F = s.horns(V, F)
        s.V, s.F = V, F; s.N = U.vnormals(V, F); s.A = {}; s.skel(); s.fields(); nose = s.hx(np.array([[.070, 0, -.012]]))[0]; s.spots = [(q.c + q.n * q.r, .017 * s.s ** .7, 3.0) for q in s.eyes] + [(nose, .022 * s.s ** .7, 2.2)]
        s.sizes = dict(tris=60000, tex=4096)
        s.patch = dict(tooth=(.42, .35, .23) if kind != 'ram' else (.05, .04, .03), horn=(.030, .023, .017), black=(.05, .04, .032)); s.card_kw = dict(fly=.05, nmix=.06, round_=.08); s.lock = dict(clump=.045 * s.s, gather=.55, wild=17., wave=.42, waves=1.9, bow=.30, twist=36., root=.75, tip=.85) if kind != 'lamb' else dict(clump=.0140, gather=.85, wild=70., wave=1.45, waves=1.10, bow=.40, twist=8., root=.85, tip=.50, geo=.22, mound=.0035, deep=(1, 2)); s.lockmin = .018 if kind != 'lamb' else .009
        if kind == 'lamb': s.lockshare = .60; s.sizes['static'] = 36000; s.lockq = {'static': (3, 3), 0: (3, 3), 1: (2, 2), 2: (1, 2)}

    def knobs(s, V):
        """a lamb's legs: thin cannon bones between big knees, hocks and fetlocks"""
        V = V.copy(); j = s.bones
        for sd, sg in (('l', 1), ('r', -1)):
            for ns, xs in ((('forearm', 'hand', 'toe_f'), .5), (('shin', 'foot', 'toe_h'), .5)):
                a, b, c = (j[n + '_' + sd][0] for n in ns); fore = ns[0] == 'forearm'; z = V[:, 2]; k = (V[:, 1] * sg > 0) & ((V[:, 0] > .055) == fore) & (z < a[2] + .02) & (z > .004); ax = np.stack([np.interp(z, [c[2], b[2], a[2]], [c[i], b[i], a[i]]) for i in (0, 1)], 1); g = lambda z0, w: np.exp(-((z - z0) / w) ** 2); f = 1 + .25 * g(b[2], .019) * (1.25 if fore else .9) + .20 * g(c[2] + .002, .012) - .17 * S(c[2] + .010, c[2] + .026, z) * S(b[2] - .014, b[2] - .032, z) - .10 * S(b[2] + .018, b[2] + .036, z) * S(a[2] + .005, a[2] - .035, z); f = np.where(k, f, 1.); V[:, :2] = np.where(k[:, None], ax + (V[:, :2] - ax) * f[:, None], V[:, :2])
        return V

    def fleece(s, V, F):
        """the felted inner half of the fleece belongs to the body, the cards are only its outer locks; brow and ear rims rounded"""
        k, sc, h = s.kind, s.s, s.h; hd = np.isin(s.tag, (1, 2, 3)); X = V / sc; N = U.vnormals(V, F); w = S(.25, .36, X[:, 2]) * (1 - hd * S(-.17, -.12, h[:, 0])) * (1 - .55 * S(-.4, -.9, N[:, 2])); d = w * dict(ewe=.030, ram=.016, lamb=.0085)[k] * (1 - .35 * S(.6, .95, N[:, 2])); d = U.smooth(np.stack([d] * 3, 1), F, 1., 60, .6)[:, 0]; V = V + nrm(U.smooth(N, F, S(.0005, .003, d), 60, .6)) * d[:, None]; V = U.smooth(V, F, S(.002, .008, d), 80, .6); lm = S(.004, .014, d) * dict(ewe=1., ram=.8, lamb=.0)[k]; s.lump = S(.002, .007, d) if k == 'lamb' else 0 * d; c_ = np.clip(noise(V, .017, 92 + s.sd, 2), -.6, .7); s.cav = S(.15, -.40, c_) * s.lump; V = V + U.vnormals(V, F) * (lm * (.0085 * noise(X, .055, 90 + s.sd, 2) + .006 * noise(X, .13, 91 + s.sd, 2)) + s.lump * (.0048 * c_ + .0035 * noise(V, .05, 93 + s.sd, 2)))[:, None]
        hx, hy, hz = h.T; ay = np.abs(hy); e = np.isin(s.tag, (2, 3)) * S(.072, .078, ay); hd = hd * (1 - e); up = hd * S(.064, .092, hz) * S(-.150, -.110, hx); m = 1. if k != 'ram' else .35; dl = np.stack([-.026 * up * S(-.075, -.022, hx) * m, -.36 * hy * up * m, -.012 * up * S(-.10, -.03, hx) * m], 1); V = V + s.hx(dl, 1) * s.hs # the scan's skull carries a ram's broad horn shelf: a hornless head is narrow and round there
        lids = S(.032, .044, ay) * S(.084, .070, hz) * S(-.095, -.080, hx) * S(.005, -.010, hx); brow = hd * S(.050, .066, hz) * S(-.150, -.120, hx) * (1 - lids) * (hx < .02); V = U.smooth(V, F, brow, 300 if k != 'ram' else 120, .7); base = np.isin(s.tag, (1, 2, 3)) * np.exp(-((ay - .074) / .007) ** 2) * S(-.060, -.075, hx) * S(-.03, 0, hz); V = U.smooth(V, F, base, 150, .6); return U.smooth(V, F, e * .8, 30, .5)

    def texel(s, tx, col, rough, n, H, L):
        """felt between the locks, not a smooth skin"""
        k = S(.012, .030, L); a = .6 * H['streak'] + .4 * H['fine']; return np.minimum(col * (1.16 if s.kind != 'ram' else 1.1) ** k[:, None], .74) * (1 + k * np.clip(.9 * (a - .54), -.30, .3))[:, None], rough + .05 * k, n

    def horns(s, V, F):
        """swept back, down past the cheek and forward again; yearly rings and fine ridges in the mesh"""
        n, m = 420, 44; t = np.linspace(0, 1, n); a = np.radians(np.interp(t, [0, .04, 1], [31, 42, 348])); r = np.interp(t, [0, .3, .7, 1], [.088, .098, .100, .108]); c = np.stack([-.130 + r * np.cos(a), np.interp(t, [0, .12, .35, .6, .85, 1], [.029, .058, .110, .136, .146, .172]), .020 + r * np.sin(a)], 1)
        from scipy.ndimage import gaussian_filter1d as G; c[:, 1] = G(c[:, 1], 24, mode='nearest'); d = nrm(np.gradient(c, axis=0)); up = nrm(np.cross(d, [0, 1., 0])); sd = np.cross(up, d); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]; rad = .0265 * (1 - t) ** .62 * (1 - .10 * t) + .0012; ph = np.interp(L, [0, .15, .35, L[-1]], [0, 13, 33, 62]) + .3 * noise(np.c_[L, 0 * L, 0 * L], .03, 5, 2); fr = ph % 1; ring = np.where(fr < .72, fr / .72, (1 - fr) / .28); ring = ring * (1 - S(.75, .95, t)) * (.6 + .4 * noise(np.c_[L, 0 * L + .3, 0 * L], .016, 6, 2)); q = np.linspace(0, 2 * np.pi, m, False); B = []; info = []
        for i in range(n): k = 1 + .16 * np.cos(q - .5) - .10 * np.cos(2 * q); rr = rad[i] * k + (.0011 + .0016 * rad[i] / .026) * (ring[i] - .5) * (.75 + .25 * np.cos(q)); B.append(c[i] + up[i] * (rr * np.cos(q) * 1.05)[:, None] + sd[i] * (rr * np.sin(q) * .86)[:, None]); info.append(np.stack([0 * q + t[i], 0 * q + ring[i], q], 1))
        B = np.r_[np.concatenate(B), c[:1], c[-1:]]; I = np.r_[np.concatenate(info), [[0, 0, 0], [1, 0, 0]]]; f = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m) for i in range(n - 1) for j in range(m)] + [(i * m + j, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n - 1) for j in range(m)] + [((j + 1) % m, j, n * m) for j in range(m)] + [((n - 1) * m + j, (n - 1) * m + (j + 1) % m, n * m + 1) for j in range(m)]; f = np.array(f); s.hinfo = np.zeros((len(V), 3))
        if ((U.vnormals(B, f)[:m] * (B[:m] - c[0])).sum(1)).mean() < 0: f = f[:, ::-1]
        for sg in (1, -1): k = np.array([1, sg, 1.]); F = np.r_[F, (f if sg > 0 else f[:, ::-1]) + len(V)]; V = np.r_[V, s.hx(B * k)]; s.h = np.r_[s.h, B * k]; s.tag = np.r_[s.tag, np.full(len(B), 5, s.tag.dtype)]; s.K = np.r_[s.K, np.full((len(B), 3), .3)]; s.hinfo = np.r_[s.hinfo, I]
        return V, F

    def ramrows(s, R, q, n2, soft, hd, leg, face, inn, X):
        h = s.h; hx, hy, hz = h.T; sh = 1 - soft; t = np.clip(.5 + 1.1 * q + .5 * n2, 0, 1); b = s.mane; R[:, 12] = soft * (1 - b) * np.maximum(0, 1 - 2 * t) + .15 * soft * (1 - b); R[:, 10] = soft * (1 - b) * (1 - np.abs(2 * t - 1)); R[:, 11] = soft * (1 - b) * np.maximum(0, 2 * t - 1); R[:, 13] = 1.6 * soft * b + 1.2 * s.hornhair; up = np.abs(s.eo) * 0
        ml = ML(hx); e = s.eyes[0]; ay = np.abs(hy); lip = S(.012, -.002, hz - ml + .006 * n2) * S(.000, .030, hx + .01 * n2) + S(.0, -.006, hz - ml) * S(-.05, -.01, hx) * .9; ex, ez = hx + .042, hz - .0495 + .0025 * n2; r_ = np.hypot(ex, ez); ca = (.80 * ex - .60 * ez) / np.maximum(r_, 1e-6); cres = np.exp(-((r_ - .0165 - .004 * np.maximum(-ca, 0)) / (.0052 + .0016 * n2)) ** 2) * S(-.10, .55, ca + .25 * n2) * (ay > .028); s.pale = np.clip((lip + 1.1 * cres) * np.isin(s.tag, (1, 2, 3)) * (1 - soft), 0, 1); R[:, 14] = sh * (1 - s.pale); R[:, 15] = sh * s.pale

    def rampaint(s, col, face, leg, n1, n2, n3, n4, eo, inn, ear):
        s.col_ = col * (1 + .25 * n4 * leg)[:, None]

    def weights(s, W, names):
        """the skull is stiff; jaw below the lips; ears from the scan's own ear points"""
        I = names.index; h = s.h; hd = np.isin(s.tag, (1, 2, 3)) * S(-.135, -.100, h[:, 0] - .25 * np.minimum(h[:, 2], 0)); W = W.copy(); ml = ML(h[:, 0]); j = .85 * S(.0015, -.0015, h[:, 2] - ml) * S(-.035, .005, h[:, 0]) * hd; T = np.zeros_like(W); T[:, I('head')] = 1 - j; T[:, I('jaw')] = j; W[:, [I('jaw'), I('ear_l'), I('ear_r')]] = 0; W /= np.maximum(W.sum(1, keepdims=True), 1e-6); W = W * (1 - hd[:, None]) + T * hd[:, None]; e = np.isin(s.tag, (2, 3)) * S(.074, .092, np.abs(h[:, 1])); E = np.zeros_like(W); E[h[:, 1] > 0, I('ear_l')] = 1; E[h[:, 1] <= 0, I('ear_r')] = 1; T = np.zeros_like(W); T[:, I('head')] = 1; W = np.where((s.tag == 5)[:, None], T, W); return W * (1 - e[:, None]) + E * e[:, None]

    def zoom(s, P):
        d, = s.at(P, ['hd']); return 1 + 1.1 * d + .5 * S(.10, .05, P[:, 2] / s.s)

    def fields(s):
        k = s.kind; V, N, h, sc, A = s.V, s.N, s.h, s.s, s.A; n = len(V); x, y, z = V.T; X = V / sc; hx, hy, hz = h.T; ay = np.abs(hy); sy = np.sign(y + 1e-9); sg = np.clip(y / (.02 * sc), -1, 1); hdt = np.isin(s.tag, (1, 2, 3)); hd = hdt * S(-.150, -.105, hx); ear = np.isin(s.tag, (2, 3)) * S(.071, .080, ay); inn = (s.tag == 2) & (s.hN()[:, 0] > .2); A['hd'] = hd.astype(float); s.ear = ear
        nz = lambda a, i, o=3: noise(X, a, s.sd + i, o); n1, n2, n3 = nz(.05, 1), nz(.014, 2), nz(.10, 3, 2); eo = np.minimum(*[q.o(V) for q in s.eyes]) / s.hs
        # where wool starts: u metres behind the line on the cheek, over the brow, up the legs
        u = (-.082 - .22 * hz - hx) + .012 * n1 + .004 * n2; top = np.where(hx < .005, hz - (dict(ewe=.057, lamb=.066, ram=.090)[k]) - .5 * np.maximum(hx + .045, 0), -.1) + .008 * n1; u = np.where(hdt, np.maximum(u, top * 1.3), .1); u = np.where(ear > .3, -.03, u); zf, zh = (.215, .235) if k == 'lamb' else (.160, .172); fore = X[:, 0] > .10; hoofz = z / sc; j = s.bones; legw = s.A['w'][:, [s.names.index(q + '_' + e) for q in ('forearm', 'hand', 'toe_f', 'shin', 'foot', 'toe_h') for e in 'lr']].sum(1); lg = np.where(fore, X[:, 2] - zf, X[:, 2] - zh) + .025 * n1 + .010 * n2; lg = np.where(legw > .12, lg, .1)
        L0, r0 = dict(ewe=(.074, .060), ram=(.044, .050), lamb=(.0225, .022))[k]; ls = dict(ewe=.0085, ram=.0065, lamb=.0082)[k] * (1 + .35 * n2 * (k != 'ram')); wu, wl = S(-.004, r0, u), S(-.01, .075, lg); wool = wu * wl; soft = S(.0, .30, wool); L = ls + (L0 - ls) * wool ** .85 * (1 + .18 * n1); face = hd * (1 - S(0, .15, wu)); leg = (1 - S(0, .2, wl)) * (1 - hd); L = L + (k == 'ewe') * .0028 * leg * (1 + .5 * n2)
        # lie of the hair
        topn = S(.45, .95, N[:, 2]); sg = np.clip(y / (.045 * sc) + 1.6 * noise(X, .05, s.sd + 77, 2), -1, 1); D = np.stack([-.32 - .35 * topn, .75 * sg * (.30 + topn), -1. + .85 * topn], 1); pn = np.stack([noise(X, .045, s.sd + 31 + q, 2) for q in range(3)], 1); neck = S(j['neck_01'][0][0] - .02 * sc, j['neck_02'][0][0], x) * (1 - hd); D = D * (1 - .5 * neck[:, None]) + .5 * neck[:, None] * np.array([-.5, 0, -.6]); D = nrm(D) + pn * (dict(ewe=.45, ram=.9, lamb=2.4)[k] + (k == 'ewe') * .45 * topn)[:, None]
        back = s.hx(np.stack([-np.ones(n), .35 * sg * S(.06, -.03, hx), .10 + .2 * S(.03, -.04, hx)], 1), 1); tk = hdt * S(.0, .014, top) if k != 'ram' else 0 * u; fr = s.hx(np.stack([.75 * np.ones(n), .85 * np.clip(hy / .03, -1, 1), -.15 * np.ones(n)], 1), 1); H = back * (1 - tk[:, None]) + (fr + .5 * pn) * tk[:, None]; H = np.where((ear > .3)[:, None], s.hx(np.stack([-.62 * np.ones(n), sy * .8, .0 * n1], 1), 1), H); D = D * (1 - hd[:, None]) + H * hd[:, None]; D = D * (1 - leg[:, None]) + np.array([-.06, 0, -1]) * leg[:, None]
        if k == 'ewe': L = L * (1 - tk) + (.044 * tk + .006) * tk
        L = L * (1 - .38 * topn * wool * (k == 'ewe')) * (1 - .55 * S(-.45, -.9, N[:, 2]) * wool * (k == 'ewe')); lift = np.interp(L, [.005, .010, .03, .09], [21, 21, 15, 12]).astype(float) * np.where((k == 'lamb') & (wool > .3), .65, 1.) + 3 * topn * wool
        if k == 'ram': b = wool * neck_under(s, x, N) ; L = L * (1 - b) + .115 * b; D = D * (1 - b[:, None]) + np.array([-.02, 0, -1.]) * b[:, None]; s.mane = b; hb = h - np.stack([0 * hx - .062, sy * .031, 0 * hx + .074], 1); d0 = nrm(np.stack([0 * hx - .55, sy * .35, 0 * hx + .76], 1)); ax_ = (hb * d0).sum(1); rad = hb - ax_[:, None] * d0; rr = np.linalg.norm(rad, axis=1); hz_ = S(.047, .034, rr + .003 * n2) * S(-.045, -.015, ax_) * hdt; hz_ = hz_ * S(.006, .016, eo) * S(.058, .070, hz); s.hornhair = hz_; L = np.maximum(L, .016 * hz_); D = D * (1 - hz_[:, None]) + s.hx(d0 * 1. + nrm(rad) * .35, 1) * hz_[:, None]; lift = lift + 8 * hz_; soft = np.maximum(soft, hz_ * .8)
        # short on lids and lips, a little longer behind the ear and at the jaw
        s.eo = eo; L = np.minimum(L, .0022 + np.maximum(eo, 0) * .35 + (~hdt) * 1); nd = s.nosedist(); L = np.minimum(L, .0025 + np.maximum(nd, 0) * .30 + (~hdt) * 1); rim = ear * S(.095, .112, ay); L = np.where(inn & (ear > .3), (.0075 + .004 * n2) * (1 - .4 * rim), L * (1 - .45 * ear) * (1 - .25 * rim) + .0020 * ear); lift = np.where(inn & (ear > .3), 18, np.where(ear > .3, 11, lift))
        claw = S(.036, .032, (z / sc + .0012 * n2) * (1 if k != 'lamb' else 1.)); claw = np.where(hd > .1, 0, claw); s.claw = claw; bare = np.maximum.reduce([claw, S(.0012, .0004, eo) * hd, S(.0010, -.0004, nd) * hdt, S(.0014, .0006, s.lipdist()) * hdt, 1. * (s.tag == 5), s.edge(ear)]); tuft = np.isin(s.tag, (1, 2, 3)) * S(.056, .062, ay) * S(.090, .080, ay) * S(-.062, -.070, hx) * S(.025, .035, hz) * (bare < .5) * (k != 'ram'); L = np.maximum(L, tuft * dict(ewe=.022, lamb=.011, ram=0)[k]); lift = lift + 28 * s.rim; L = L + .002 * s.rim; A.update(D=nrm(D), L=np.maximum(L, .003), lift=lift, bare=bare)
        # cards: how wide, how many layers, which tone
        A['W'] = np.interp(L, [.003, .007, .02, .05, .09], [.0044, .0052, .0125, .020, .024]); A['W'] = np.where((k == 'lamb') & (soft > .5), .0205, A['W']); A['cov'] = np.interp(L, [.003, .007, .02, .05, .09], [4.2, 4.6, 4.6, 5.0, 5.2]) * (1 - .70 * (inn & (ear > .3))) * (1 + .4 * ear * ~inn) * np.where(soft > .5, 1.25 if k == 'lamb' else 1.45, 1.); R = np.zeros((n, 16)); q = nz(.12, 21, 3)
        if k == 'ewe': dirty = np.clip(.30 + .9 * q + .9 * S(.34, .20, X[:, 2]) + .5 * S(-.3, -.9, N[:, 2]) - .4 * hd, 0, 1); t = dirty * 3; [R.__setitem__((slice(None), i), wool_(soft) * np.maximum(0, 1 - np.abs(t - i))) for i in range(4)]; R[:, 4] = 3 * tk * soft; sh = 1 - soft; mu = s.soil(X, N, hx, hz, hd, leg, n1, n2); tan = np.clip(.22 + .65 * n2 + .75 * leg * S(.24, .06, X[:, 2]) + .35 * n1 + .5 * mu, 0, 1); R[:, 7] = sh * (1 - tan) * (1 - .6 * mu); R[:, 8] = sh * tan * (1 - .5 * mu); R[:, 15] = 1.0 * sh * mu
        elif k == 'lamb': mk = s.dirt(X, N, n1, n2, n3, q); s.mk = mk; t = np.clip(.35 + .9 * q + .4 * n2, 0, 1); R[:, 5] = soft * (1 - t) * (1 - mk); R[:, 6] = soft * t * (1 - mk); R[:, 1] = .6 * soft * mk; R[:, 2] = .7 * soft * mk; sh = 1 - soft; tan = np.clip(.16 + .6 * n2 + .35 * n1 + .6 * leg * S(.24, .05, X[:, 2]) + .8 * mk * leg, 0, 1); R[:, 7] = sh * (1 - tan); R[:, 8] = sh * tan; R[:, 15] = sh * np.clip(1.1 * mk * leg - .25, 0, 1)
        else: s.ramrows(R, q, n2, soft, hd, leg, face, inn, X)
        if k != 'ram': R[inn & (ear > .3)] = np.eye(16)[9]
        if k == 'ewe': wet = S(.35, .95, mu) * sh; R *= (1 - .45 * wet)[:, None]; R[:, 14] += .50 * wet; R[:, 15] += .30 * wet          # wet bog earth on the short hair, darkest at the feet
        A['row'] = np.maximum(R, 0); wl_ = S(.012, .03, L); s.wool = soft
        A['droop'] = wl_ * dict(ewe=.42, ram=.12, lamb=.05)[k]; A['curl'] = .05 + wl_ * dict(ewe=.50, ram=.55, lamb=.0)[k]; A['roll'] = 5 + wl_ * dict(ewe=8, ram=12, lamb=5)[k]; A['sink'] = .0003 + .0009 * soft; A['hug'] = .025 + .22 * (1 - soft) + wl_ * dict(ewe=.02, ram=.10, lamb=.02)[k]; A['bend'] = np.full(n, .55); A['hold'] = np.where(ear > .3, .22, dict(ewe=.055, ram=.12, lamb=.07)[k] + .33 * (1 - soft) + dict(ewe=.02, ram=.08, lamb=.07)[k] * wl_) + dict(ewe=.35, ram=.2, lamb=.05)[k] * S(-.3, -.8, N[:, 2]) * soft
        if k != 'lamb':
            # the hanging outer fleece: longest on flank, neck and breech, shorter on the back, where it parts along the spine and falls to both sides
            und = S(-.35, -.85, N[:, 2]); br = S(-.16, -.28, X[:, 0]) * (1 - hd); long = S(.35, .85, wool) * (1 - .38 * hdt) * (1 - S(.2, .5, ear)); LL = dict(ewe=.128, ram=.098)[k] * (1 - .34 * topn) * (1 - .42 * und) * (1 - .22 * neck) * (1 + .22 * n1 + .10 * n3) * (1 - .25 * S(.24, .17, X[:, 2])); A['LL'] = LL * long; A['LL'] = np.where(hdt & (k == 'ewe'), A['LL'] * (1 - tk) + .066 * S(.25, .7, tk) * (1 - S(.2, .5, ear)) * (.8 + .5 * np.abs(n1)), A['LL'])
            if k == 'ram': A['LL'] = np.maximum(A['LL'], .135 * s.mane * long)
            part = np.clip(y / (.030 * sc) + 2.2 * noise(X, .07, s.sd + 78, 2), -1, 1); G = np.stack([-.38 - .25 * topn - .25 * br, .95 * part * (.18 + topn), -1. + .75 * topn], 1); G = G * (1 - .6 * neck[:, None]) + .6 * neck[:, None] * np.array([-.35, 0, -.9]); G = np.where(hdt[:, None], nrm(G) * (1 - tk[:, None]) + H * tk[:, None], nrm(G)); A['LD'] = nrm(G + .40 * pn); A['LW'] = .0255 * np.interp(A['LL'], [.03, .12], [.6, 1.]); A['Lcov'] = 4.4 * (1 + .25 * topn) * np.ones(n); A['Llift'] = 30 + 8 * topn - 6 * und; A['Lgrav'] = 1.5 + .7 * topn; A['Llay'] = .014 - .008 * hdt; A['Lhmax'] = np.where(und > .3, .09, .022 + .045 * S(.36, .24, X[:, 2]) - .010 * hdt); Lr = R.copy()
            if k == 'ewe': mk = np.clip(.16 + .65 * q + .5 * n3 + .85 * S(.40, .22, X[:, 2] + .03 * n1) + .35 * br * S(.1, .6, n1 + .3), 0, 1); Lr[:] = 0; Lr[:, 0] = .50 * (1 - mk); Lr[:, 1] = .42 * (1 - .5 * mk); Lr[:, 2] = .10 + .75 * mk; Lr[:, 3] = .02 + .55 * mk ** 2
            A['Lrow'] = np.maximum(Lr, 1e-6 * np.eye(16)[0 if k == 'ewe' else 10])
        else:
            # short tight curls, 1 to 3 cm, drawn together in tufts of a finger's breadth; longest on neck, shoulder and rump, closest on the back; the brow carries a cap of them
            und = S(-.35, -.85, N[:, 2]); long = S(.30, .75, wool) * (1 - S(.1, .3, ear)); LL = .0185 * (1 - .18 * topn) * (1 + .30 * n1 + .15 * n3) * (1 - .25 * hdt) * (1 + .15 * neck); A['LL'] = np.clip(LL, .010, .026) * (long > .35) * np.clip(long * 1.25, .5, 1); A['LD'] = nrm(nrm(D) + 1.1 * pn); A['LW'] = np.interp(A['LL'], [.010, .025], [.0056, .0088]); A['Lcov'] = np.full(n, 4.6); A['Llift'] = np.full(n, 20.); A['Lgrav'] = np.where(topn > .5, .15, .35); A['Llay'] = np.full(n, .0045); A['Lhmax'] = .0045 + .002 * n1          # the curls lie down: whoever sees a curl from below sees a side that turns from the light, and that was the black in the lambs' wool
            mk = s.dirt(X, N, n1, n2, n3, q); Lr = np.zeros((n, 16)); Lr[:, 5] = .55 * (1 - mk); Lr[:, 0] = .75 * (1 - .8 * mk); Lr[:, 1] = .06 + .55 * mk; Lr[:, 2] = .9 * mk ** 1.5; Lr[:, 3] = .25 * mk ** 3; A['Lrow'] = Lr
        s.paint(n1, n2, face, leg, soft, inn, ear, eo, nd)

    def soil(s, X, N, hx, hz, hd, leg, n1, n2):
        """a grown sheep that has walked through bog: splashes up the legs, thick at the feet and knees; earth on chin and bridge where it grazes"""
        kz = s.bones['hand_l'][0][2] / s.s; up = S(kz + .07, .035, X[:, 2] + .045 * n2 + .05 * n1); kn = np.exp(-((X[:, 2] - kz) / .040) ** 2) * S(-.2, .6, N[:, 0]) * (X[:, 0] > .10); s.mu = np.clip(leg * (1.15 * up + .6 * kn + .25 * n2) + hd * (.50 * S(.02, .065, hx) * S(-.035, -.06, hz + .010 * n2) + .30 * S(.1, .7, n1 + .5 * n2)), 0, 1); return s.mu

    def dirt(s, X, N, n1, n2, n3, q):
        """where a lamb gets dirty: belly, knees and hocks, breech, one flank it lay on"""
        j = s.bones; kz = j['hand_l'][0][2] / s.s; hz = j['foot_l'][0][2] / s.s; fore = X[:, 0] > .10; be = S(-.25, -.85, N[:, 2]) * (X[:, 2] > .28); leg = (X[:, 2] < .33) * np.where(fore, np.exp(-((X[:, 2] - kz) / .045) ** 2) * S(-.3, .5, N[:, 0]), np.exp(-((X[:, 2] - hz) / .05) ** 2) * S(.3, -.5, N[:, 0])); br = S(-.24, -.33, X[:, 0]) * S(.52, .40, X[:, 2]); fl = S(.50, .40, X[:, 2]) * S(.0, .5, n3 + .4 * q) * .6; return np.clip(.02 + .25 * np.maximum(q, 0) + (.75 * be + .85 * leg + .5 * br + fl) * (.75 + .6 * n2), 0, 1)

    def hN(s):
        if not hasattr(s, '_hn'): s._hn = U.vnormals(s.h, s.F)
        return s._hn
    def edge(s, ear):
        """1 in the band beside the ears' outline: a card there would show its unlit back from the other side. the outline itself grows hair straight outward"""
        d = np.r_[s.rimd, np.ones(len(s.V) - len(s.rimd))]; s.rim = (ear > .3) * S(.0016, .0010, d); return (ear > .3) * S(.0060, .0045, d) * (1 - s.rim)
    def nosedist(s):
        """metres outside the naked nose: wings of the nostrils, the bridge between, the cleft down to the lip"""
        x, y, z = s.h.T; ay = np.abs(y); a = np.hypot((ay - .0105) / 1.35, (z + .0085) / .85) - .0060; b = np.maximum(ay - .0085, np.abs(z + .0120) - .0055); c = np.maximum(ay - .0016 - .10 * np.maximum(-.0175 - z, 0), np.abs(z + .0195) - .0065); d = np.minimum(np.minimum(a, b), c); return np.where(x > .045, d, .05)
    def lipdist(s):
        x, y, z = s.h.T; ml = ML(x); return np.where(x > -.013, np.abs(z - ml), .05)

    def paint(s, n1, n2, face, leg, soft, inn, ear, eo, nd):
        k = s.kind; V, h, A, sc = s.V, s.h, s.A, s.s; n = len(V); hx, hy, hz = h.T; X = V / sc; hdt = np.isin(s.tag, (1, 2, 3)); RC = rowcol(s.atlas, 16) if os.path.exists(s.atlas + '_BaseColor.png') else np.full((16, 3), .4); W = A['row'] / np.maximum(A['row'].sum(1, keepdims=True), 1e-9); col = W @ RC; mix = lambda c, w: col * (1 - w[:, None]) + np.asarray(c) * w[:, None]; n3 = noise(h, .0022, 71 + s.sd, 2); n4 = noise(X * [1, 1, .22], .006, 72 + s.sd, 2)
        # what the scan's own colour says beyond its broad shading: hair texture, creases, freckles
        lum = np.log(np.maximum(s.K @ [.3, .6, .1], .01)); g = s.lowpass(lum); det = np.clip(lum - g, -.7, .5) * (1 - (hy > .03) * np.exp(-((hx + .030) / .007) ** 2)) * (1 - (hx < -.028) * np.exp(-((hy - .040) / .007) ** 2)) * hdt * (ear < .3); col = col * np.exp(.22 * det * (1 - .5 * soft))[:, None]
        pink = lin(.55, .33, .27) if k == 'ewe' else lin(.62, .36, .29); rough = np.full(n, .78); hs = np.where(soft > .5, .45, .9)
        if k != 'ram':
            thin = face * np.clip(.55 * S(.03, .075, hx) + .6 * S(.016, .003, eo) + .25 * S(.0, .5, n1), 0, .85); col = mix(pink, thin * (.38 if k != 'ewe' else .10)); col = mix(lin(.60, .345, .275), inn * (ear > .3) * .75); col = mix(lin(.33, .24, .15), face * S(.35, .7, n3 + .35 * n4) * (.05 if k == 'ewe' else .02)); col = mix(lin(.30, .22, .135), leg * np.clip(.10 + .5 * n4 + .7 * S(.11, .05, X[:, 2]), 0, .8) * (.7 if k == 'ewe' else .35))
        else: s.rampaint(col, face, leg, n1, n2, n3, n4, eo, inn, ear); col = s.col_
        # tear track from the inner corner, lids, nose, mouth, claws
        q = s.eyes[0]; e = (h * [1, np.where(hy.mean() > 9, 1, 1), 1]); ax = np.abs(hy); tr = np.exp(-(((hz - .044) - .75 * (hx + .035)) / .0035) ** 2) * 0 + np.exp(-((hz - (.047 - .55 * (hx + .036))) / .0032) ** 2) * S(-.037, -.034, hx) * S(-.012, -.030, hx) * hdt * (ax > .03); dk = lin(.075, .045, .034) if k != 'ram' else lin(.016, .013, .012); col = mix(lin(.20, .125, .075) if k != 'ram' else lin(.02, .016, .014), tr * (.55 if k == 'ewe' else .25)); rough = rough - .25 * tr
        rim = S(.0030, .0010, eo) * hdt; col = mix(dk, rim * .92); rough = rough * (1 - rim) + .30 * rim; hs = hs * (1 - rim); w = S(.0010, -.0006, nd) * hdt; a, b, _ = cells(h, .0013, 5).T; nc = dict(ewe=lin(.105, .070, .060), ram=lin(.030, .026, .025), lamb=lin(.50, .275, .225))[k]; col = mix(nc * (1 + .0), w * .92); mot = S(.1, .5, n4 + .3 * n3) * w * (.55 if k == 'ewe' else .0); col = mix(lin(.10, .065, .055), mot); col = col * (1 - .25 * w * S(.5, .8, b))[:, None]; rough = rough * (1 - w) + (.36 + .10 * a) * w; hs = hs * (1 - w)
        hole = np.minimum(np.exp(det * 0), 1) * S(-.0005, -.0030, np.hypot((np.abs(hy) - .0105) / 1.35, (hz + .0085) / .85) - .0060) * (hx > .045) * hdt * S(.05, -.25, lum - g + .15); col = mix(lin(.020, .011, .009), hole * .9); lip = S(.0022, .0006, s.lipdist()) * hdt; col = mix(dict(ewe=lin(.16, .085, .07), ram=lin(.022, .018, .016), lamb=lin(.28, .15, .12))[k], lip * .75); rough = rough * (1 - .4 * lip); hs = hs * (1 - lip)
        c = s.claw; zc = X[:, 2]; rg = .5 + .5 * np.sin(zc * 2100 + 2.5 * n2); horn = lin(.095, .072, .050) if k != 'ram' else lin(.085, .068, .050); horn = horn[None] * (1 - .30 * rg + .5 * n4)[:, None]; col = col * (1 - c[:, None]) + horn * c[:, None]; mud = (k != 'ram') * c * S(.0, .5, n4 + .4 * S(.02, .0, zc)); col = mix(lin(.13, .095, .06), mud * .7); rough = rough * (1 - c) + (.66 + .12 * n4) * c; hs = hs * (1 - c)
        con = (np.isin(s.tag, (1, 2, 3)) & (hx < -.070) & (hx > -.125)) * S(.060, .064, ax) * S(.096, .078, ax) * S(.030, .038, hz) * S(.085, .070, hz) * (s.hN()[:, 0] > .15); col = mix(lin(.30, .16, .125) if k != 'ram' else lin(.03, .02, .018), con * .6)
        if k == 'ram': g = (s.tag == 5).astype(float); t, rg, _ = s.hinfo.T; n5 = noise(h, .004, 9, 3); c5 = np.stack([np.interp(t, [0, .15, .8, 1], [a_, b_, c_, d_]) for a_, b_, c_, d_ in ((.17, .30, .33, .10), (.135, .24, .255, .075), (.095, .165, .165, .05))], 1) * (.55 + .55 * rg * (1 - S(.75, .95, t)) + .55 * S(.75, .95, t) + .30 * n5)[:, None] * (1 - .45 * S(.10, .0, t) - .35 * S(.1, .6, n5 + .5 * n4))[:, None]; col = col * (1 - g[:, None]) + c5 * g[:, None]; rough = rough * (1 - g) + (.60 - .12 * rg) * g; hs = hs * (1 - g)
        if k == 'ewe': col = mix(lin(.155, .112, .070), np.clip(s.mu * (.70 + .55 * n4), 0, .9) * (1 - c) * .82)
        if k == 'lamb': col = col * (1 - .34 * s.cav)[:, None]; w = np.clip(s.mk * (.55 + .5 * n4) + leg * S(.16, .03, X[:, 2] + .05 * n2) * (.30 + .5 * n4), 0, .8) * (1 - s.claw) * (1 - hdt); col = mix(lin(.25, .18, .11), w * .7)
        A.update(col=np.clip(col, .006, .8), rough=np.clip(rough, .2, .95), hs=hs)

    def lowpass(s, a, r=.006):
        """average over about r metres on the head"""
        i = np.nonzero(np.isin(s.tag, (1, 2, 3)))[0]; o = a.copy(); q = np.floor(s.h[i] / r).astype('i8'); _, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel(); m = np.bincount(inv); ce = np.stack([np.bincount(inv, s.h[i][:, c]) for c in range(3)], 1) / m[:, None]; me = np.bincount(inv, a[i]) / m; d, j = cKDTree(ce).query(s.h[i], k=12, workers=8); w = np.exp(-(d / (r * 1.1)) ** 2) * m[j]; o[i] = (me[j] * w).sum(1) / w.sum(1); return o

    def eye_tex(s): return eye_disc(384, dict(ewe=(.27, .155, .055), ram=(.21, .115, .030), lamb=(.055, .034, .020))[s.kind], (.012, .008, .006), dict(ewe=(.52, .20, 2.8), ram=(.52, .19, 2.8), lamb=(.50, .30, 2.6))[s.kind], np.random.default_rng(5 + s.sd), sclera=(.030, .020, .016), rad=.92, fibre=.30, shadow=.45)

    def repose(s, P, N, D, L, lift, root):
        """long wool hangs; nothing grows into the ground"""
        w = S(.02, .05, L)[:, None]; g = tangential(np.tile([0, 0, -1.], (len(P), 1)) + 1e-3 * D, N); st = S(.1, .5, np.abs(1 - N[:, 2:3])) * w; D = nrm(D + .9 * g * st * (N[:, 2:3] > -.9)); D = tangential(D, N); low = P[:, 2] < .10 * s.s; room = np.maximum(P[:, 2] - .008 * s.s, .003); L = np.where(low & (D[:, 2] < -.3), np.minimum(L, room / np.maximum(-D[:, 2], .3)), L); return D, L, lift


def wool_(x): return x
def neck_under(s, x, N): j = s.bones; return S(j['neck_01'][0][0] - .05 * s.s, j['neck_02'][0][0], x) * S(-.15, -.7, N[:, 2] - .6 * N[:, 0])


def pose(s, name):
    """returns f(rig). bind pose: standing square"""
    k = s.s; j = s.bones; kind = s.kind
    def f(g):
        if name == 'stand': g.pitch('neck_01', -3); g.yaw('neck_02', 6); g.yaw('head', 12); g.roll('head', 3); g.pitch('head', 4); g.leg(0, 'l', .035 * k); g.leg(0, 'r', -.030 * k); g.leg(1, 'l', -.030 * k); g.leg(1, 'r', .035 * k)
        elif name == 'trot':
            for h, sd, x, z in ((0, 'l', .09, 0), (0, 'r', -.06, .05), (1, 'l', -.09, .03), (1, 'r', .07, 0)): g.leg(h, sd, x * k, z * k)
        elif name == 'look': g.pitch('neck_01', -11); g.yaw('neck_01', -12); g.yaw('neck_02', -20); g.yaw('head', -30); g.roll('head', -4); g.pitch('head', 3); g.leg(0, 'l', -.045 * k); g.leg(0, 'r', .050 * k); g.leg(1, 'l', .060 * k); g.leg(1, 'r', -.045 * k)
        elif name.startswith('graze'):
            g.move('pelvis', (0, 0, -.022 * k)); g.pitch('spine_02', 9); dr = dict(ewe=.090, ram=.090, lamb=.130)[kind]; g.pitch('chest', 13); g.move('neck_01', (.030 * k, 0, -dr * k)); lip = s.hx(np.array([[.066, 0, -.036]]))[0]; nz = g.pt('head', lip); p = [np.array([q[0], q[2]]) for q in (g.head('neck_01'), g.head('neck_02'), g.head('head'), nz)]; rt = lambda v, a: np.array([v[0] * np.cos(a) + v[1] * np.sin(a), -v[0] * np.sin(a) + v[1] * np.cos(a)]); best = (1e9,)
            for a in range(10, 118, 3):
                for b in range(-30, 50, 4):
                    for c in range(-64, 40, 4):
                        A, B, D = np.radians([a, a + b, a + b + c]); h = p[0] + rt(p[1] - p[0], A) + rt(p[2] - p[1], B); e = rt(p[3] - p[2], D); q = h + e; f = np.degrees(np.arctan2(-e[1], e[0])); w = ((q[1] - .016 * k) / (.007 * k)) ** 2 + ((f - 62) / 14) ** 2 + (np.minimum(q[0] - p[0][0] - .21 * k, 0) / (.04 * k)) ** 2 + (b / 22) ** 2 + (c / 25) ** 2 + ((h - p[0])[0] < .05 * k) * 4
                        if w < best[0]: best = (w, a, b, c, q[1])
            print('  graze', kind, 'neck, neck, head %d %d %d lip height %.0f mm' % (best[1], best[2], best[3], 1e3 * best[4]), flush=True); assert best[4] < .034 * k, 'mouth does not reach the grass'; g.pitch('neck_01', best[1]); g.pitch('neck_02', best[2]); g.pitch('head', best[3]); 
            if name == 'graze': g.yaw('neck_01', 8); g.yaw('head', 6); g.leg(0, 'l', .040 * k); g.leg(0, 'r', -.070 * k); g.leg(1, 'l', -.035 * k); g.leg(1, 'r', .03 * k)
            else: g.yaw('neck_01', -24); g.yaw('neck_02', -12); g.yaw('head', -12); g.leg(0, 'l', -.095 * k); g.leg(0, 'r', .065 * k); g.leg(1, 'l', .080 * k); g.leg(1, 'r', -.075 * k)
        elif name in ('lie', 'rest'):
            g.move('pelvis', (0, 0, -j['pelvis'][0][2] + .235 * k + (.012 * k if kind == 'lamb' else 0))); g.pitch('pelvis', -2)
            for sd, y in (('l', 1), ('r', -1)):
                U = g.head('upperarm_' + sd); g.aim('upperarm_' + sd, 'forearm_' + sd, (U[0] - .075 * k, U[1] + .02 * y * k, .060 * k)); E = g.head('forearm_' + sd); L = float(np.linalg.norm(j['hand_l'][0] - j['forearm_l'][0])); g.aim('forearm_' + sd, 'hand_' + sd, (E[0] + L, E[1] - .01 * y * k, .044 * k + (.01 * k if sd == 'l' else 0))); H = g.head('hand_' + sd); fw = -1; g.aim('hand_' + sd, 'toe_f_' + sd, (H[0] + fw * .11 * k, H[1] - .018 * y * k, .036 * k if fw < 0 else .026 * k)); T = g.head('toe_f_' + sd); g.aim('toe_f_' + sd, g.tail('toe_f_' + sd), (T[0] + fw * .06 * k, T[1] - .005 * y * k, .030 * k if fw < 0 else .016 * k))
                K = g.head('thigh_' + sd); g.aim('thigh_' + sd, 'shin_' + sd, (K[0] + .115 * k, K[1] + .065 * y * k, .105 * k)); K = g.head('shin_' + sd); g.aim('shin_' + sd, 'foot_' + sd, (K[0] - .17 * k, K[1] + .012 * y * k, .034 * k)); F = g.head('foot_' + sd); g.aim('foot_' + sd, 'toe_h_' + sd, (F[0] + .14 * k, F[1] + .012 * y * k, .034 * k)); T = g.head('toe_h_' + sd); g.aim('toe_h_' + sd, g.tail('toe_h_' + sd), (T[0] + .07 * k, T[1], .028 * k))
            if name == 'lie': g.pitch('neck_01', -6); g.yaw('neck_01', 10); g.yaw('neck_02', 12); g.yaw('head', 14); g.pitch('head', 4); g.yaw('tail_01', 12)
            else: g.pitch('neck_01', 24); g.pitch('neck_02', 10); g.yaw('neck_01', -20); g.yaw('neck_02', -20); g.yaw('head', -16); g.pitch('head', -4); g.roll('head', 5)
    return f


def flat(t):
    """the belly of a lying animal spreads on the ground instead of going into it"""
    def f(q): q = q.copy(); q[:, 2] = np.where(q[:, 2] < t, t * np.exp(np.clip((q[:, 2] - t) / t, -6, 0)), q[:, 2]) - t * .10; return q
    return f


if __name__ == '__main__':
    a = sys.argv[1:]; fast = '--fast' in a; a = [x for x in a if x != '--fast']
    if a[0] == 'atlas': coat.atlas(WC, ROWS, 8, 256, 256, seed=4, rough=[.82] * 7 + [.74] * 3 + [.80] * 4 + [.70] * 2); sys.exit()
    s = Sheep(a[0]); t = 'sheep_' + a[0]
    for q in a[1:]:
        if q == 'skin': s.skin(t, fast)
        elif q == 'lods': s.lods(t, 'SK_Sheep_' + a[0].capitalize(), t, ['sheep_outfit', 'sheep_hair'])
        else: out = os.environ.get('PR_OUT', OUT); s.static(os.path.join(out, f'{t}_{q}.glb'), f'{t}_{q}', t, dict(lamb=110000).get(a[0], 170000) if not fast else 90000, pose(s, q), flat=flat(.030 * s.s) if q in ('lie', 'rest') else None)

"""Coats of the sheep on sheep_shape: Ewe (Faroese: long hanging ringlets, topknot, cream), Ram (Soay: chocolate, tight tufts, black face with pale eye crescent
and jaw, dark throat mane, horns), Lamb (white, small tight curls, pink nose). One card atlas serves all three."""
import sys, os
from beast import *
import sheep_shape as SS, sheep_rig as R
WC = os.path.join(C, 'sheep_fur')
cr1, cr2, cr3, cr4 = (.62, .545, .405), (.54, .455, .315), (.42, .34, .215), (.33, .255, .15); br1, br2, br3, br4 = (.205, .120, .066), (.120, .066, .036), (.060, .034, .021), (.030, .019, .014); w1, w2, w3 = (.70, .64, .53), (.62, .55, .43), (.52, .44, .32); bk1, bk2 = (.020, .0165, .0145), (.050, .040, .033)
LOCK = dict(n=44, w=2.0, n2=22, w2=1.7, len2=.75, clumps=2, pinch=.86, pp=.8, wave=24., waves=3.0, coh=.95, kink=1.6, tint=.12, deep=.62, root=.78, lmin=.78, lmax=.98, spread=.76, lean=.05, taper=.30)
ROWS = [dict(LOCK, stops=[(0, cr3), (.35, cr2), (.8, cr1), (1, cr2)], stops2=[(0, cr4), (1, cr3)]), dict(LOCK, stops=[(0, cr4), (.4, cr3), (.85, cr2), (1, cr3)], stops2=[(0, cr4), (1, cr3)], clumps=1, pinch=.90, wave=34, waves=2.6, spread=.55), dict(LOCK, stops=[(0, br4), (.40, br3), (.72, br2), (1, br1)], stops2=[(0, br4), (1, br3)], clumps=2, n=56, w=2.2, wave=16, waves=2.4, pinch=.70, kink=3., tint=.16, taper=.14, lmin=.72, spread=.84), dict(LOCK, stops=[(0, bk1), (.4, br4), (.75, br3), (1, br2)], stops2=[(0, bk1), (1, br4)], clumps=2, n=56, w=2.2, wave=16, waves=2.2, pinch=.68, kink=3., tint=.16, taper=.14, lmin=.72, spread=.84),
 dict(n=46, w=1.9, n2=22, w2=1.6, len2=.7, clumps=4, pinch=.55, wave=5, waves=1.3, tint=.30, deep=.7, root=.9, lmin=.5, lmax=.98, spread=.84, lean=.10, stops=[(0, bk1), (.45, bk2), (.8, (.13, .095, .066)), (1, (.26, .20, .145))], stops2=[(0, bk1), (1, bk2)]), dict(LOCK, stops=[(0, w3), (.45, w2), (1, w1)], stops2=[(0, w3), (1, w2)], clumps=2, n=52, w=2.2, wave=20, waves=2.8, pinch=.62, kink=4., taper=.12, lmin=.74, spread=.84, deep=.76, tint=.08),
 dict(n=70, w=2.2, n2=40, w2=1.8, len2=.8, clumps=7, pinch=.2, wave=1.5, waves=1., tint=.12, deep=.85, root=.92, lmin=.45, lmax=.98, spread=.9, stops=[(0, w3), (.5, w2), (1, w1)]), dict(n=70, w=2.2, n2=40, w2=1.8, len2=.8, clumps=7, pinch=.2, wave=1.5, waves=1., tint=.30, deep=.8, root=.92, lmin=.45, lmax=.98, spread=.9, stops=[(0, bk1), (.6, br4), (1, br3)])]


class Sheep:
    hair = (('streak', .014, .0010, 12), ('fine', .007, .00042, 8)); fur_slot = '_wool'; atlas = WC; scatter = .30; jl = (.72, 1.18); fstep = .0045; ROWCOL = np.array([(.40, .325, .210), (.31, .24, .145), (.062, .036, .022), (.034, .021, .015), (.040, .030, .024), (.52, .45, .335), (.52, .455, .345), (.030, .021, .016)])

    def __init__(s, kind):
        s.kind = kind; s.p = SS.make(kind); s.P = R.P[kind]; s.s = s.P['s']; s.j = R.J(kind); s.bones = {n: (h, t, q) for n, h, t, q in R.bones(kind)}; s.fh = .0055 * s.s ** .5; s.hl = .100 if kind != 'lamb' else .058; s.sd = dict(ewe=0, ram=40, lamb=80)[kind]
        b, l = s.p[11][0], s.p[14][9]; e0, e1 = Q.world(s.p, b), Q.world(s.p, b + s.p[11][1] * l)
        for sd, g in (('l', 1), ('r', -1)): s.bones['ear_' + sd] = (e0 * [1, g, 1], e1 * [1, g, 1], 'head')
        s.patch = dict(tooth=(.36, .285, .155) if kind != 'lamb' else (.50, .43, .30), horn=(.030, .023, .017), black=(.10, .085, .07) if kind != 'ram' else (.014, .012, .011))

    def sculpt(s, q=1.): return SS.mesh_(s.kind, .0046 * s.s ** .6 * q)[1:]
    def zoom(s, P, m): return .3 * (m[:, 6] > 0) + .5 * S(.14, .06, P[:, 2] / s.s) - .25 * (m[:, 11] > .24 * s.s) * S(.2, .3, P[:, 2] / s.s)

    def zones(s, P, N, mk):
        """wool, face, leg weights; the border wanders"""
        s_ = s.s; j = s.j; u, w = mk[:, 4] / s.hl, mk[:, 5] / s.hl; n = noise(P, .030 * s_, s.sd + 3, 3); n2 = noise(P, .010 * s_, s.sd + 4, 2); hd = mk[:, 11] < s.p[14][0] * .8; line = (-.40 if s.kind != 'lamb' else -.42) + .28 * np.maximum(0, w - .10) * (s.kind == 'ewe') + .18 * np.minimum(0, w + .35); q = np.minimum(u - line, 1.4 * (w + ((1.02 if s.kind == 'ram' else .98) - .36 * S(.15, -.30, u)))) + (.24 if s.kind == 'ewe' else .16) * n + .10 * n2; face = S(-.05, .20, q) * hd; ear = np.where(mk[:, 6] > .04, 1., 0.) * hd; face = np.maximum(face, ear); z, x = P[:, 2] / s_, P[:, 0] / s_; zf = np.where(x > -.02, j['forearm'][2] / s_ * .74, (j['shin'][2] * .30 + j['foot'][2] * .70) / s_); q2 = z - zf + .030 * n + .014 * n2; leg = S(.018, -.012, q2) * (1 - face); down = S(.285, .325, x) if R.DOWN else 0. * x; leg = leg * (1 - down); q2 = np.where(down > .5, .3, q2); near = np.where(hd, np.clip(-q, 0, 1), 1.); return face, leg, np.clip(1 - face - leg, 0, 1), near, np.maximum(q2, 0), ear, u, w, hd

    def fields(s, P, N, mk):
        s_ = s.s; j = s.j; face, leg, wool, near, dl, ear, u, w, hd = s.zones(P, N, mk); x, y, z = P.T; sy = np.sign(y + 1e-9); top = S(.55, .95, N[:, 2]) * (z > .40 * s_); D = np.stack([-.30 - .30 * top, .55 * sy * (.35 + top), -1 + .80 * top], 1); nk = S(j['neck_01'][0] - .02 * s_, j['neck_02'][0], x) * wool; D = D * (1 - nk[:, None]) + np.stack([-.42 + 0 * x, .30 * sy, -.9 + 0 * x], 1) * nk[:, None]; pn = np.stack([noise(P, .055 * s_, s.sd + 31 + k, 2) for k in range(3)], 1); cr = np.exp(-(y / (.040 * s_)) ** 2) * S(.05, .55, N[:, 2]) * nk; D = nrm(D) * (1 - cr[:, None]) + nrm(j['neck_01'] - j['head'])[None] * cr[:, None]; D = D + pn * dict(ewe=.38, ram=.9, lamb=1.1)[s.kind]
        F = Q.wdir(s.p, np.array([-1, 0, .10])) + np.stack([0 * x, .28 * sy, 0 * x], 1); D = D * (1 - face[:, None]) + F * face[:, None]; ax = Q.wdir(s.p, s.p[11][1]); D = np.where(ear[:, None] > .5, ax * np.stack([1 + 0 * x, sy, 1 + 0 * x], 1), D); D = D * (1 - leg[:, None]) + np.array([-.10, 0, -1]) * leg[:, None]
        L0 = dict(ewe=.086, ram=.040, lamb=.0175)[s.kind]; L = L0 * (1 + .20 * noise(P, .09 * s_, s.sd + 8, 2)); lift = np.full(len(P), dict(ewe=22., ram=36., lamb=24.)[s.kind])
        # the fleece thins out to the face and down the legs instead of stopping
        ramp = np.minimum(.18 + 1.9 * near, .10 + 9 * dl); L = L * np.clip(ramp, .13, 1)
        if s.kind == 'ewe': tk = wool * S(-.95, -.50, u) * S(.12, .34, w) * hd; L = L * (1 - tk) + .056 * tk; D = D * (1 - tk[:, None]) + R.tip(np.stack([.80 + 0 * x, .55 * sy * np.minimum(1, np.abs(y) / .02), -.30 + 0 * x], 1), R.DOWN['ewe'] if R.DOWN else 0) * tk[:, None]; lift = lift + 14 * tk; L = L * (1 - .22 * S(.35, .95, N[:, 2]) * (1 - nk) * (1 - tk))
        if s.kind == 'ram': b = wool * nk * S(-.25, -.8, N[:, 2] - .55 * N[:, 0]); L = L * (1 - b) + .120 * b * np.clip(near * 2.5, .3, 1); D = D * (1 - b[:, None]) + np.array([-.05, 0, -1]) * b[:, None]; lift = lift * (1 - b) + 20 * b
        fa = .0055 * s_ ** .6 * (1 - .35 * S(.6, 1.1, u)); lg = .0080 * s_ ** .5; L = L * wool + fa * face + lg * leg; lift = lift * wool + 9 * face + 8 * leg; ld = np.where(mk[:, 1] > -.004, np.maximum(mk[:, 0], 0), .1); L = np.minimum(L, .0018 + ld * .32); h = S(.002, .016, mk[:, 8]); L = L * h + .003 * (1 - h)
        if R.DOWN: L = np.where(z < .30 * s_, np.minimum(L, np.maximum(.75 * (z - .020 * s_), .004)), L) # the throat wool stays off the ground
        return D, L, lift

    def nofur(s, P, N, mk):
        face, leg, wool, near, dl, ear, u, w, hd = s.zones(P, N, mk); hoof = P[:, 2] < .030 * s.s; bare = hd & ((u > .55) & (face > .5) | (ear > .5) & (np.abs(s.edge(P)) < .86) | ((mk[:, 0] < .0055) & (mk[:, 1] > -.004)) | (mk[:, 8] < .0015)); front = hd & (face > .66 + .5 * noise(P, .006 * s.s, s.sd + 91, 2)) & (u > -.10); return hoof | bare | front

    def edge(s, P):
        H, E = s.p[3], s.p[11]; q = refl(P) - H[0]; h = np.stack([q @ H[1], q[:, 1], q @ H[2]], 1) - E[0]; a = h @ E[1] / s.p[14][9]; W = np.interp(a, np.linspace(0, 1, len(s.p[12])), s.p[12][:, 0]); return (h @ E[2]) / np.maximum(W, 1e-3)

    def classes(s, P, N, mk):
        face, leg, wool, near, dl, ear, u, w, hd = s.zones(P, N, mk); W = np.zeros((len(P), 8)); n1 = noise(P, .10 * s.s, s.sd + 21, 3); z = P[:, 2] / s.s
        if s.kind == 'ewe': k = np.clip(.28 + .5 * n1 + .35 * S(.38, .26, z) + .3 * S(-.3, -.8, N[:, 2]), 0, .9); W[:, 0] = wool * (1 - k) + .45 * face; W[:, 1] = wool * k; W[:, 6] = .55 * face + leg
        elif s.kind == 'lamb': W[:, 5] = wool; W[:, 6] = face + leg
        else: k = np.clip(.30 + .8 * n1 + .5 * S(.42, .28, z), 0, 1); b = S(s.j['neck_01'][0] - .02 * s.s, s.j['neck_02'][0], P[:, 0]) * S(-.25, -.8, N[:, 2] - .55 * N[:, 0]); k = np.maximum(k, S(.35, .0, near) * hd); W[:, 2] = wool * (1 - k) * (1 - b); W[:, 3] = wool * k * (1 - b); W[:, 4] = wool * b; W[:, 7] = face + leg
        return W

    def width(s, L, P, N, mk):
        W, c = s._width(L, P, N, mk); j = s.j; nk = S(j['neck_01'][0] - .06 * s.s, j['neck_01'][0] + .02 * s.s, P[:, 0]); return W, c * (1 + 2.2 * nk * np.exp(-(P[:, 1] / (.045 * s.s)) ** 2) * S(.0, .5, N[:, 2])) # the crest stretches when the neck goes down to graze

    def _width(s, L, P, N, mk):
        face, leg, wool, near, dl, ear, u, w, hd = s.zones(P, N, mk)
        if s.kind == 'ewe': return np.interp(L, [.003, .010, .03, .09], [.0055, .0085, .018, .027]), np.interp(L, [.003, .010, .03, .09], [2.4, 3.2, 4.4, 5.4])
        if s.kind == 'ram': return np.interp(L, [.003, .010, .03, .05, .12], [.0055, .0085, .019, .023, .022]), np.interp(L, [.003, .010, .03, .05, .12], [2.4, 3.2, 5.0, 5.4, 5.0])
        return np.interp(L, [.003, .008, .018], [.0045, .0070, .0125]), np.interp(L, [.003, .008, .018], [2.4, 3.4, 5.4])

    def seg(s, L, lod): return (np.where(L < .012, 1, np.where(L < .055, 2, 3)) if lod == 0 else np.where(L < .05, 1, 2)).astype(int)
    def card(s, P, N, mk, L, W, rng):
        w = s.classes(P + rng.normal(0, .008 * s.s, (len(P), 3)), N, mk); c = np.cumsum(w, 1); row = (rng.random(len(P))[:, None] * c[:, -1:] > c).sum(1).clip(0, 7); wl = row < 6; k = s.kind; return row, L, W, dict(fly=.05, roll=np.where(wl, dict(ewe=17, ram=22, lamb=15)[k], 6), bend=np.where(wl, dict(ewe=.8, ram=.5, lamb=.4)[k], .6), droop=np.where(wl, dict(ewe=.28, ram=.12, lamb=.05)[k], .03), hug=np.where(wl, dict(ewe=.16, ram=.28, lamb=.30)[k], .08), curl=np.where(wl, dict(ewe=.50, ram=.60, lamb=.40)[k], .06), nmix=.14, round_=.26)

    def eye_tex(s): return eye_disc(384, dict(ewe=(.120, .072, .030), ram=(.085, .052, .026), lamb=(.060, .038, .022))[s.kind], (.012, .008, .006), dict(ewe=(.42, .125, 2.8), ram=(.42, .12, 2.8), lamb=(.42, .20, 2.6))[s.kind], np.random.default_rng(5 + s.sd), sclera=(.030, .022, .018), rad=.80, fibre=.30, shadow=.70)

    def paint(s, P, N, mk, col, rough, hs, H):
        face, leg, wool, near, dl, ear, u, w, hd = s.zones(P, N, mk); mix = lambda c, k: col * (1 - k[:, None]) + np.array(c) * k[:, None]; s_ = s.s; x, y, z = P.T; ay = np.abs(y); n = noise(P, .012 * s_, s.sd + 51, 3); n2 = noise(P, .035 * s_, s.sd + 52, 2); st = H['streak']; ld = np.maximum(mk[:, 0], 0); nr = (mk[:, 1] > -.002) & hd; jag = .5 * (st - .5) + .3 * n; k = s.kind; q = s.hl
        if k == 'ram':
            col = mix((.060, .034, .020), face * S(.28, .02, np.abs(ay / q) + .25 * jag) * S(-.35, .1, u) * S(1.15, .8, u) * .75); col = mix((.052, .030, .019), face * S(.20, .45, w + .2 * jag) * .5)                             # brown nose bridge and brow
            # pale crescent: from over the inner corner to below the eye; pale lower jaw and lip margin
            eu, ev = s.eye_uv(P); rr = np.hypot((eu - .010) / .020, (ev + .003) / .0125); an = np.arctan2(ev, -(eu - .010)); cr = np.exp(-((rr - 1.05 + .30 * jag) / .30) ** 2) * S(1.5, .8, np.abs(an + .15)); col = mix((.38, .315, .235), cr * nr * .78 * np.clip(.7 + .9 * (st - .4), .3, 1)); jw = S(-.24, -.62, w - .12 * S(.35, .8, u) * 0 + .55 * jag + .18 * n2 + .20 * S(.75, .25, u) - .16 * S(.6, 1., u)) * S(.32, .62, u + .3 * jag) * S(-1.10, -.85, w + .2 * jag) * face; col = mix((.36, .30, .225), jw * .80 * np.clip(.75 + .8 * (st - .4), .3, 1)); lm = np.exp(-(((mk[:, 3] - .0035) / .0045)) ** 2) * S(.72, .95, u) * hd; col = mix((.45, .39, .32), lm * .75); col = mix((.30, .24, .185), (ear > .5) * S(.0, .001, mk[:, 7]) * .8)
            lz = z / s_; col = mix((.095, .058, .034), leg * S(.12, .22, lz + .02 * n2) * .7); mud = S(.17, .05, lz + .05 * n) * leg; col = mix((.105, .078, .050), mud * np.clip(.35 + .9 * n + .3 * (st - .5), 0, .85))
        else:
            pk = (.50, .29, .225) if k == 'ewe' else (.56, .33, .27); base = (.56, .485, .375) if k == 'ewe' else (.64, .57, .455); col = mix(np.array(base), face * .55 * np.clip(.7 + .5 * n2, 0, 1)); col *= (1 - .07 * face * S(.0, .6, n))[:, None]; sk = face * np.clip(S(.62, 1.05, u) * .75 + .55 * S(.0125 * s_, .004 * s_, ld) * nr + .25 * S(.2, .8, n2), 0, .9); col = mix(pk, sk * .55); fr = face * S(.35, .75, noise(P, .0032, 77 + s.sd, 2) + .25 * S(.4, 1., u)); col = mix((.30, .215, .135), fr * (.10 if k == 'ewe' else .05)); col = mix((.50, .28, .215), (ear > .5) * S(.0, .001, mk[:, 7]) * S(.95, .5, np.abs(s.edge(P))) * .65)
            lz = z / s_; mud = S(.16, .04, lz + .05 * n) * leg; col = mix((.20, .145, .085), mud * np.clip(.45 + 1.0 * n + .3 * (st - .5), 0, .8)); col = mix((.40, .32, .215), leg * np.clip(.40 + .5 * n2, 0, .7) * (1 if k == 'ewe' else .45)); col = mix((.36, .27, .17), wool * S(.30, .22, lz) * .4)
        # under the fleece: skin in the wool's own shade
        rough = rough * (1 - .25 * face * 0); hs = hs * np.where(wool > .5, .5, 1.)
        # lids, tear line
        rim = S(.0030, .0009, ld) * nr; dk = (.014, .011, .010) if k == 'ram' else (.052, .034, .028); col = mix(dk, rim * .95); col = mix(np.array(dk) * 1.8, S(.0070, .0025, ld) * nr * (1 - rim) * (.45 if k != 'lamb' else .30)); rough = rough * (1 - rim) + .24 * rim; hs = hs * (1 - rim); eu, ev = s.eye_uv(P); tr = np.exp(-((ev + .10 * (eu - .012) + .004) / .0028) ** 2) * S(-.012, -.016, eu) * S(-.045, -.022, eu) * nr; col *= (1 - .22 * tr)[:, None]; rough = rough * (1 - .6 * tr) + .25 * .6 * tr
        # nose and lips: naked, moist, finely grooved
        nd = mk[:, 2]; ns = S(.0060 * s_, .0018 * s_, nd + .0016 * s_ * n) * hd; mid = (1. if k == 'ram' else .38) * S(.0085 * s_, .0020 * s_, ay) * S(.010 * s_, .002 * s_, np.abs(w * q - .5 * (s.p[9][:, 2].min() - .002) - .5 * s.p[10][-1, 1]) - .004 * s_) * S(.95, 1.10, u) * hd; ns = np.maximum(ns, mid); a, b, _ = cells(P, .0016 * s_ ** .5, 5).T; nc = dict(ewe=(.30, .185, .155), ram=(.040, .035, .034), lamb=(.47, .27, .225))[k]; col = mix(np.array(nc), ns * .92); col *= (1 - .25 * ns * S(.55, .75, b))[:, None]; rough = rough * (1 - ns) + (.27 + .08 * a) * ns; hs = hs * (1 - ns); hole = S(.0017 * s_ ** .5, .0003, nd) * hd; col = mix((.012, .007, .006), hole)
        lip = np.exp(-(mk[:, 3] / (.0026 * s_ ** .5)) ** 2) * hd * S(s.p[14][6] - .004, s.p[14][6] + .004, mk[:, 4]); col = mix(dict(ewe=(.17, .080, .065), ram=(.030, .024, .022), lamb=(.27, .155, .125))[k], lip * .75); rough = rough * (1 - lip) + .26 * lip; hs = hs * (1 - lip)
        # hooves
        hz = P[:, 2] / s_; hf = S(.031, .027, hz + .002 * n); rg = .5 + .5 * np.sin(hz * 1900 + 2 * n); col = mix(np.array((.050, .038, .028) if k != 'lamb' else (.10, .078, .055)), hf); col *= (1 - .22 * hf * rg)[:, None]; col = mix((.16, .12, .075), hf * S(.2, .8, n) * .5); rough = rough * (1 - hf) + .52 * hf; hs = hs * (1 - hf)
        if len(s.p[13]) > 2: # horn: grey-buff, dark in the grooves, worn pale on the crests
            hn = S(.0040, .0016, mk[:, 8]) * hd; f = mk[:, 9]; g = noise(P * [1, 1, 1], .0035, 91, 2); g2 = noise(P, .022, 92, 2); hc = np.array([(.215, .170, .115)]) * (1 - .35 * S(.0, .25, .25 - f))[:, None] * (1 + .22 * g2 + .16 * g)[:, None]; val_ = Q.marks(P + N * .0015, s.p)[:, 8]; cv = np.clip((mk[:, 8] - val_ + .0015) * 0, 0, 1); hc = hc * (1 - .30 * S(.75, 1., f))[:, None]; col = col * (1 - hn[:, None]) + hc * hn[:, None]; rough = rough * (1 - hn) + (.50 + .08 * g) * hn; hs = hs * (1 - hn)
        return np.maximum(col, .003), rough, hs

    def eye_uv(s, P): H, E = s.p[3], s.p[7]; q = refl(P) - H[0]; h = np.stack([q @ H[1], q[:, 1], q @ H[2]], 1) - E[0]; return h @ E[1], h @ E[2]

    def parts(s, rng, lod):
        o = []; E = s.p[7]; g = (30, 12) if lod == 0 else (14, 5) if lod == 1 else (8, 3)
        for sg in (1, -1):
            m = np.array([1, sg, 1]); o.append((tuck(s.p, PT.eyeball(Q.world(s.p, E[0]) * m, Q.wdir(s.p, E[3]) * m, Q.wdir(s.p, E[2]) * m, s.p[14][4], PT.PATCH['eye'], *g, bulge=.05)), 'head'))
            if lod == 0: # lashes: a pale or dark fringe on the upper lid
                op = s.p[8]; r = np.random.default_rng(4)
                for a in np.linspace(-.85, .9, 26):
                    u = a * op[0]; v = op[1] * (1 - a * a) + .0008; b = E[0] + E[1] * u + E[2] * v; b = b + E[3] * math.sqrt(max((s.p[14][4] * 1.04) ** 2 - u * u - v * v, 1e-8)); b = Q.world(s.p, b); L = .0085 * s.s ** .5 * r.uniform(.7, 1.1); d = nrm(Q.wdir(s.p, E[3] * 1. + E[2] * .10 + E[1] * a * .5) + r.normal(0, .08, 3)); t = np.linspace(0, 1, 4)[:, None]; up = Q.wdir(s.p, E[2]); pts = b + t * L * d - t * (1 - t) * L * .5 * up; o.append((PT.tube(pts * m, .00022 * (1 - t[:, 0]) ** .7 + .00004, PT.PATCH['black' if s.kind == 'ram' else 'tooth'], 3), 'head'))
        return o

    def fix_weights(s, v, mk, W, names):
        I = names.index; u, w = mk[:, 4] / s.hl, mk[:, 5] / s.hl; near = mk[:, 11] < s.p[14][0]; hd = S(-1.0, -.50, u) * S(.95, .65, mk[:, 11] / s.p[14][0]); hd = np.maximum(hd, S(.010, .002, mk[:, 8])); j = .75 * S(.002, -.002, mk[:, 3]) * S(.45, .72, u); T = np.zeros_like(W); T[:, I('jaw')] = j; T[:, I('head')] = 1 - j; K = W.copy(); K[:, [I('jaw'), I('ear_l'), I('ear_r')]] = 0; K /= np.maximum(K.sum(1, keepdims=True), 1e-6); W = K * (1 - hd)[:, None] + T * hd[:, None]; e = np.where(near, S(.02, .30, mk[:, 6]), 0.) * S(.002, .010, mk[:, 8]); E = np.zeros_like(W); E[v[:, 1] > 0, I('ear_l')] = 1; E[v[:, 1] <= 0, I('ear_r')] = 1; return W * (1 - e[:, None]) + E * e[:, None]

    def straws(s, c, n, rng):
        """hay caught in the wool: each piece lies on a card in the outer half of the coat, half sunk"""
        F = c['f']; a = c['v'][F]; ce = a.mean(1); mk = Q.marks(ce, s.p); wool = s.zones(ce, c['n'][F[:, 0]], mk)[2] * (mk[:, 11] > .16 * s.s); vv = c['uv'][F][:, :, 1].mean(1) * 8 % 1; ok = np.nonzero((wool > .9) & (vv > .45) & (vv < .85) & (ce[:, 2] > .22 * s.s))[0]; o = []
        for i in rng.choice(ok, n): d = nrm(a[i, 2] - a[i, 0] + rng.normal(0, .010, 3)); nn = nrm(np.cross(a[i, 1] - a[i, 0], a[i, 2] - a[i, 0])); nn = nn if nn @ c['n'][F[i, 0]] > 0 else -nn; L = rng.uniform(.014, .034) * s.s ** .5; t = np.linspace(-.5, .5, 4)[:, None]; pts = ce[i] + t * L * d - nn * (.0010 + .004 * (t + .5) ** 2) + np.cross(nn, d) * t ** 2 * L * rng.normal(0, .10); o.append((PT.tube(pts, np.full(4, rng.uniform(.0005, .0009)), PT.PATCH['tooth'], 3), None))
        return o

    def flat(s, name):
        t = .030 * s.s
        def f(q):
            q = q.copy()
            if name == 'lie': q[:, 2] = np.where(q[:, 2] < t, t * np.exp(np.clip((q[:, 2] - t) / t, -6, 0)), q[:, 2]) - t * .14
            return q
        return f

    def pose(s, r, name):
        k = s.s; g = r; kind = s.kind
        if name == 'stand': g.pitch('neck_01', -6); g.pitch('head', 5); g.yaw('neck_02', 7); g.yaw('head', 10); g.leg(0, 'l', .03 * k); g.leg(0, 'r', -.025 * k); g.leg(1, 'l', -.012 * k); g.leg(1, 'r', .030 * k)
        elif name == 'trot':
            for h, sd, x, z in ((0, 'l', .09, 0), (0, 'r', -.06, .05), (1, 'l', -.09, .03), (1, 'r', .07, 0)): g.leg(h, sd, x * k, z * k)
        elif name == 'graze' and R.DOWN: g.yaw('neck_01', 5); g.yaw('neck_02', 5); g.yaw('head', 5); g.leg(0, 'l', .040 * k); g.leg(0, 'r', -.050 * k); g.leg(1, 'l', -.035 * k); g.leg(1, 'r', .03 * k)
        elif name == 'graze': # by skinning alone, as a game's rig would do it
            g.move('pelvis', (0, 0, -.022 * k)); g.pitch('spine_02', 9); dr = dict(ewe=.090, ram=.090, lamb=.130)[kind]; g.pitch('chest', 13); g.move('neck_01', (.030 * k, 0, -dr * k)); lip = Q.world(s.p, [s.p[10][-1, 0], 0, s.p[10][-1, 1]]); nz = g.pt('head', lip); p = [np.array([q[0], q[2]]) for q in (g.head('neck_01'), g.head('neck_02'), g.head('head'), nz)]; rt = lambda v, a: np.array([v[0] * np.cos(a) + v[1] * np.sin(a), -v[0] * np.sin(a) + v[1] * np.cos(a)]); best = (1e9,)
            for a in range(10, 118, 3):
                for b in range(-30, 50, 4):
                    for c in range(-64, 40, 4):
                        A, B, D = np.radians([a, a + b, a + b + c]); h = p[0] + rt(p[1] - p[0], A) + rt(p[2] - p[1], B); e = rt(p[3] - p[2], D); q = h + e; f = np.degrees(np.arctan2(-e[1], e[0])); w = ((q[1] - .016 * k) / (.007 * k)) ** 2 + ((f - 62) / 14) ** 2 + (np.minimum(q[0] - p[0][0] - .21 * k, 0) / (.04 * k)) ** 2 + (b / 22) ** 2 + (c / 25) ** 2 + ((h - p[0])[0] < .05 * k) * 4
                        if w < best[0]: best = (w, a, b, c, q[1])
            print('  graze', kind, 'neck, neck, head %d %d %d lip height %.0f mm' % (best[1], best[2], best[3], 1e3 * best[4]), flush=True); assert best[4] < .034 * k, 'mouth does not reach the grass'; g.pitch('neck_01', best[1]); g.pitch('neck_02', best[2]); g.pitch('head', best[3]); g.yaw('neck_01', 8); g.yaw('head', 6); g.leg(0, 'l', .040 * k); g.leg(0, 'r', -.070 * k); g.leg(1, 'l', -.035 * k); g.leg(1, 'r', .03 * k)
        elif name == 'lie':
            j = s.j; g.move('pelvis', (0, 0, -j['pelvis'][2] + .235 * k + (.012 * k if kind == 'lamb' else 0))); g.pitch('pelvis', -2)
            for sd, y in (('l', 1), ('r', -1)):
                U = g.head('upperarm_' + sd); g.aim('upperarm_' + sd, 'forearm_' + sd, (U[0] - .075 * k, U[1] + .02 * y * k, .060 * k)); E = g.head('forearm_' + sd); L = float(np.linalg.norm(j['hand'] - j['forearm'])); g.aim('forearm_' + sd, 'hand_' + sd, (E[0] + L, E[1] - .01 * y * k, .044 * k + (.01 * k if sd == 'l' else 0))); H = g.head('hand_' + sd); fw = 1 if sd == 'r' else -1; g.aim('hand_' + sd, 'toe_f_' + sd, (H[0] + fw * .11 * k, H[1] - .018 * y * k, .036 * k if fw < 0 else .026 * k)); T = g.head('toe_f_' + sd); g.aim('toe_f_' + sd, g.tail('toe_f_' + sd), (T[0] + fw * .06 * k, T[1] - .005 * y * k, .030 * k if fw < 0 else .016 * k))
                K = g.head('thigh_' + sd); g.aim('thigh_' + sd, 'shin_' + sd, (K[0] + .115 * k, K[1] + .065 * y * k, .105 * k)); K = g.head('shin_' + sd); g.aim('shin_' + sd, 'foot_' + sd, (K[0] - .17 * k, K[1] + .012 * y * k, .034 * k)); F = g.head('foot_' + sd); g.aim('foot_' + sd, 'toe_h_' + sd, (F[0] + .14 * k, F[1] + .012 * y * k, .034 * k)); T = g.head('toe_h_' + sd); g.aim('toe_h_' + sd, g.tail('toe_h_' + sd), (T[0] + .07 * k, T[1], .028 * k))
            g.pitch('neck_01', -6); g.yaw('neck_01', 10); g.yaw('neck_02', 12); g.yaw('head', 14); g.pitch('head', 4); g.yaw('tail_01', 12)


def make_atlas(): coat.atlas(WC, ROWS, 8, 256, 512, 51, rough=.80, nstr=.8, gain=1.3)

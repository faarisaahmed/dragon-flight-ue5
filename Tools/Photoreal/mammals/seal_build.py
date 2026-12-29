"""Grey seals, sculpt to game file:  seal_build.py cow_a|cow_b|bull_a|bull_b|pup [tex size] [--fast]
shape (seal_shape) -> graded marching cubes -> simplified, snapped to the exact surface -> charts -> normal, colour, roughness painted per texel in 3-D
-> eyes, claws, whiskers (and lanugo cards on the pup) -> posed on flat ground -> Data/Photoreal/Animals/*.glb. Run through bl.py --cmd for the full size."""
import sys, os, time, math, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sd import *; import seal_shape as Q, parts as PT, glb, rast
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C = os.path.join(ROOT, 'Data/Photoreal/_cache/mammals'); OUT = os.path.join(ROOT, 'Data/Photoreal/Animals')
POSES = dict( # knots (station, degrees): pitch nose up, yaw to the left, roll onto the right side; lift = station where the chest leaves the ground
 cow_a=dict(arm='splay', pitch=[(-.16, 0), (.04, 9), (.20, 25), (.36, 40), (.50, 38), (.64, 10), (.80, -6)], yaw=[(-.8, -14), (-.2, 0), (.4, 0), (.55, 12), (.72, 26)], roll=[(-1, 0), (1, 0)], sink=.045, lift=.12),
 cow_b=dict(arm='tuck', pitch=[(.2, 0), (.45, 5), (.6, 9), (.75, 4)], yaw=[(-.8, 20), (-.2, 4), (.4, -4), (.75, -16)], roll=[(-.8, 40), (-.3, 62), (.30, 58), (.55, 34), (.72, 18)], sink=.040, lift=.52),
 bull_a=dict(arm='splay', pitch=[(-.10, 0), (.14, 8), (.36, 22), (.56, 36), (.72, 30), (.86, 8), (.98, 0)], yaw=[(-1, 16), (-.3, 0), (.45, 4), (.70, 20), (.95, 42)], roll=[(-1, 0), (1, 0)], sink=.060, lift=.22),
 bull_b=dict(arm='tuck', pitch=[(.2, 0), (.55, -2), (.75, -5), (.95, -1)], yaw=[(-1, -24), (-.3, 0), (.4, 6), (.95, 24)], roll=[(-.9, 4), (0, 12), (.9, 4)], sink=.055, lift=.66),
 pup=dict(arm='splay', pitch=[(-.05, 0), (.08, 4), (.17, 15), (.26, 24), (.33, 10), (.42, -4)], yaw=[(-.4, -14), (.05, 0), (.22, 8), (.38, 30)], roll=[(-1, 4), (.1, 4), (.3, 0)], sink=.030, lift=.12, scale=1.13))
B_DARK = np.array([.020, .0165, .0145])


def refl(P): return P * [1, 0, 1] + np.abs(P) * [0, 1, 0]


def poser(which, p, body):
    P = POSES[which]; T, tx = p[0], p[1]; st = np.linspace(-1.5, 1.5, 1501); ds = st[1] - st[0]; ker = np.hanning(61); ker /= ker.sum()
    kn = lambda k: np.convolve(np.pad(np.interp(st, *np.array(P[k], float).T), 30, 'edge'), ker, 'valid'); a, y, r = [np.radians(kn(k)) for k in ('pitch', 'yaw', 'roll')]; t = np.stack([np.cos(a) * np.cos(y), np.cos(a) * np.sin(y), np.sin(a)], 1); pos = np.cumsum((t + np.roll(t, 1, 0)) / 2 * ds, 0); b = np.stack([-np.sin(y), np.cos(y), 0 * y], 1); n = np.cross(t, b); cr, sr = np.cos(r)[:, None], np.sin(r)[:, None]; b2 = b * cr - n * sr; n2 = n * cr + b * sr; pos -= pos[750]; xs = tx[0] + np.arange(len(T)) * tx[1]; wd = np.interp(st, xs, T[:, 2]); prone = np.clip(np.cos(r) * 1.6 - .6, 0, 1); bx = (p[6][..., 0].min() + p[6][..., 0].max()) / 2 if P['arm'] == 'splay' else None; bx = P['lift'] - .02 - .12 * p[8][2] if bx is not None else None

    def raw(V):
        x = V[:, 0]; xe = x
        if bx is not None: # the hand stays flat on the ground while the neck rises
            d = Q.marks(V, p)[:, 5]; w = S(.05 * p[8][31], .0, d) * S(p[8][35] * 1.6, p[8][36] * 1.02, np.abs(V[:, 1])); xe = x * (1 - w) + bx * w
        i = np.clip((xe + 1.5) / ds, 0, 1499.999); k = i.astype(int); f = (i - k)[:, None]; g = lambda q: q[k] * (1 - f) + q[k + 1] * f; pr = g(prone[:, None])[:, 0]; w_ = np.maximum(g(wd[:, None])[:, 0], .05); yy = V[:, 1] * (1 + .12 * pr * S(.02, -.7, V[:, 2] / w_) * S(1.35, 1.0, np.abs(V[:, 1]) / w_)); return g(pos) + g(b2) * yy[:, None] + g(n2) * V[:, 2:3] + g(t) * (x - xe)[:, None]
    w0 = np.interp(body[:, 0], xs, T[:, 2]); tr = (np.hypot(body[:, 1], body[:, 2]) < 1.12 * np.maximum(w0, .03)) & (body[:, 0] > tx[0] + .02); q = raw(body); ce = (np.arange(150) + .5) * .02 - 1.5; ib = np.clip(((body[:, 0] + 1.5) / .02).astype(int), 0, 149); env = np.full(150, 9.); np.minimum.at(env, ib[tr], q[tr, 2]); ok = (env < 9) & (ce < P['lift']); e = np.interp(ce, ce[ok], env[ok]); e = np.convolve(np.pad(e, 6, 'edge'), np.hanning(13) / np.hanning(13).sum(), 'valid'); dn = (e - e.min()) * 1.; tl = np.clip((tx[0] - ce) / .25, 0, 1); dn = dn - .02 * tl

    def r2(V): u = raw(V); u[:, 2] -= np.interp(V[:, 0], ce, dn); return u
    q = r2(body); z0 = np.percentile(q[tr, 2], .5); lo, hi = q.min(0), q.max(0); c = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, z0 + P['sink']]); tt = P['sink'] * 1.3

    def pose(V): u = r2(V) - c; z = u[:, 2]; u[:, 2] = np.where(z < tt, tt * np.exp(np.clip((z - tt) / tt, -7, 0)), z) - tt * .09; return u * P.get('scale', 1.)
    return pose


def deform(pose, V, N):
    e = 2e-4; V2 = pose(V); J = np.stack([(pose(V + np.eye(3)[k] * e) - pose(V - np.eye(3)[k] * e)) / (2 * e) for k in range(3)], 2); return V2, nrm(np.einsum('nji,nj->ni', np.linalg.inv(J + np.eye(3) * 1e-9), N))


def flow(P, N, p, mk=None):
    """direction in which the hair lies"""
    m = p[8]; s = m[2]; q = refl(P); D = np.zeros_like(P); D[:, 0] = -1; D[:, 2] = -.20; E = p[2]; d = q - E[0]; r = np.linalg.norm(d, axis=1); k = np.exp(-(r / (.045 * s)) ** 2)[:, None] * .7; o = nrm(d); o[:, 1] *= np.sign(P[:, 1] + 1e-9); muz = S(.10 * s, .13 * s, P[:, 0] - m[0]); D = nrm(D + o * k + np.array([0, 0, .35]) * (muz * (P[:, 2] > m[1] - .02))[:, None] + np.stack([0 * r, np.sign(P[:, 1]) * .5, -.4 + 0 * r], 1) * (muz * (P[:, 2] < m[1] - .03))[:, None])
    mk = Q.marks(P, p) if mk is None else mk
    for F, c, w in ((p[6], 5, 1.), (p[7], 6, 1.)): # along the fingers
        t = nrm(F[:, -1, :3].mean(0) - F[:, 1, :3].mean(0)); a = (S(.045 * m[31], .0, mk[:, c]) * w)[:, None]; t = np.stack([np.full(len(P), t[0]), t[1] * np.sign(P[:, 1]), np.full(len(P), t[2])], 1); D = nrm(D * (1 - a) + t * a)
    return nrm(D - (D * N).sum(1, keepdims=True) * N)


def paint(which, kind, p, P, N, D, mk, seed, ts):
    """linear colour, roughness, hair height scale for every texel"""
    m = p[8]; s = m[2]; T, tx = p[0], p[1]; n = len(P); xs = tx[0] + np.arange(len(T)) * tx[1]; w = np.maximum(np.interp(P[:, 0], xs, T[:, 2]), .04); u = mk[:, 7]; t = P[:, 2] / w; face = S(-.09 * s, .02 * s, u); muz = S(.06 * s, .13 * s, u); fl = S(.010, -.002, mk[:, 5]); hf = np.maximum(S(.012, .0, mk[:, 6]) * (P[:, 0] < tx[0] + .06), 0); fl = np.maximum(fl, hf)
    streak = hair3t(P, D, .013 * s, .0010, seed + 1, ts, 12); fine = hair3t(P, D, .008 * s, .00045, seed + 2, ts, 12); clump = hair3t(P, D, .026 * s, .0040, seed + 3, ts, 12) # a seal's hair is about a centimetre long
    jag = (streak - .5) * .50 + (clump - .5) * .45; big = noise(P, .30, seed + 4, 3); mid = noise(P, .09, seed + 5, 3); col = np.zeros((n, 3)); mix = lambda c, k: col * (1 - k[:, None]) + np.array(c) * k[:, None]
    sp = noise(P * [.62, 1, 1], .070, seed + 11, 3) + .22 * jag; sp2 = noise(P * [.6, 1, 1], .034, seed + 12, 2) + .16 * jag
    if kind == 'cow':
        col[:] = (.285, .215, .128); col = mix((.43, .355, .240), S(-.05, -.75, t + .25 * big)); col = mix((.118, .096, .070), S(.05, .85, t + .35 * big + .12 * jag) * .90); col = mix((.33, .27, .185), np.clip(.5 * mid * S(.7, -.2, t), 0, .5))
        den = .16 + .26 * S(.2, -.9, t) - .50 * noise(P * [.8, 1, 1], .22, seed + 14, 2); k = S(den - .05, den + .26, sp) * (1 - .75 * face); k2 = S(.36, .66, sp2 - .10 * S(-.2, -.8, t)) * (1 - .55 * face); dk = np.clip(k * .74 + k2 * .50, 0, .82); col = mix((.062, .049, .036), dk)
        col = mix((.120, .092, .060), face * (.62 + .3 * mid)); col = mix((.085, .064, .044), muz * S(-.055 * s, -.02 * s, P[:, 2] - m[1]) * .75 + .35 * muz)
    elif kind == 'bull':
        col[:] = (.062, .052, .043); col = mix((.036, .031, .028), S(.0, .8, t + .3 * big) * .8); col = mix((.110, .088, .066), S(-.05, -.8, t + .3 * big) * .75)
        mb = noise(P * [.7, 1, 1], .050, seed + 13, 4) + .30 * jag; k = S(.10, .65, mb + .55 * big + .35 * mid - .55 * S(-.1, .8, t) - .15); col = mix((.105, .086, .066), k * .50); k = S(.62, .85, sp2); col = mix((.020, .017, .015), k * .7)
        nk = S(m[5] - .06, m[5] + .24, P[:, 0] + .16 * mid + .10 * jag) * (1 - S(-.01, .05, u)); fo = mk[:, 4] / max(m[4], 1e-6); col = mix((.140, .106, .069), nk * np.clip(.42 + .9 * mid + .55 * jag + .35 * fo, 0, .85)); col = mix((.035, .028, .022), nk * S(-.15, -.9, fo) * .8); col = mix((.125, .083, .046), nk * S(.1, .8, noise(P, .11, seed + 21, 2)) * .40)
        col = mix((.115, .089, .062), face * (.55 + .4 * mid)); col = mix((.045, .037, .032), muz * .75)
    else:
        col[:] = (.60, .54, .43); col = mix((.62, .53, .375), S(-.2, -.9, t + .3 * big) * .75); mo = noise(P, .0085, seed + 51, 3) + .5 * noise(P, .020, seed + 52, 2); gm = S(.045 * s, .125 * s, u); col = mix((.115, .108, .100), np.clip(gm * S(-.35, .35, mo + 1.1 * gm - .55) * .85, 0, .88)); col = mix((.40, .36, .30), face * np.clip(.3 * mid, 0, 1))
    if kind != 'pup':
        col *= (1 + .20 * big + .16 * mid)[:, None]; col *= (.84 + .20 * streak + .12 * fine)[:, None]; col *= (1 - .06 * S(.45, .15, clump))[:, None]; pale = S(.80, 1.0, fine) * .12; col = col * (1 - pale[:, None]) + (col * 1.7 + .015) * pale[:, None]
    else: col *= (.86 + .28 * streak)[:, None]
    # flippers: darker, thinly haired leather between the fingers
    lea = noise(P, .008 * m[31], seed + 31, 3); f1 = dict(cow=(.150, .115, .078), bull=(.040, .033, .027), pup=(.64, .57, .44))[kind]; col = mix(f1, fl * (.70 if kind != 'pup' else .9)); col *= (1 + fl * .16 * lea)[:, None]
    # wet: belly, chest and hands have been in the sea; water draws the hair into darker points
    wet = np.clip(S(-.10, -.75, t + .35 * mid) * .85 + .35 * fl + dict(cow=.0, bull=.30, pup=-.25)[kind] * (1 - face) + .25 * mid, 0, 1); col *= (1 - (.36 if kind != 'pup' else .06) * wet)[:, None]; col *= (1 - .20 * wet * S(.55, .2, clump))[:, None]; rough = .56 - .24 * wet - .05 * (streak - .5) + .04 * mid
    # sand and grit where it lay
    grit = noise(P, .0016, seed + 41, 1); patch = S(.0, .8, noise(P, .13, seed + 42, 2) + S(-.2, -.8, t) * .8 - .5); g = S(.60, .95, grit) * patch * (.40 if kind != 'pup' else .25) * (1 - .9 * fl); col = mix((.33, .27, .19), g); rough = rough * (1 - g) + .85 * g
    # face: lids, nostrils, lips, whisker roots
    ld = mk[:, 0]; near = mk[:, 1] > -.002; rim = S(.0055 * s, .0012 * s, ld) * near; ring = S(.030 * s, .004 * s, ld) * near; col = mix(B_DARK * 1.2, rim); col = mix((.05, .04, .032) if kind != 'pup' else (.10, .088, .075), ring * (1 - rim) * (.30 if kind != 'pup' else .35)); rough = rough * (1 - rim) + .26 * rim
    E = p[2][0]; q = refl(P); tear = np.exp(-((q[:, 0] - E[0] - .012 * s - .30 * (E[2] - q[:, 2])) / (.0085 * s)) ** 2) * S(E[2] + .002, E[2] - .014 * s, q[:, 2]) * S(E[2] - .070 * s, E[2] - .025 * s, q[:, 2]) * (u > -.01 * s) * (.55 + .4 * mid); col *= (1 - .55 * tear)[:, None]; rough = rough * (1 - tear) + .22 * tear
    nd = mk[:, 2]; nose = S(.0135 * s, .0045 * s, nd + .002 * s * mid); col = mix(np.array([.030, .025, .022]), nose * .95); hole = S(.0012 * s, -.0012 * s, nd); col = mix((.004, .003, .003), hole); rough = rough * (1 - nose) + .36 * nose
    lip = np.exp(-(mk[:, 3] / (.0032 * s)) ** 2) * S(m[17] - .010 * s, m[17] + .006 * s, u); col = mix((.022, .017, .015), lip * .92); rough = rough * (1 - lip) + .22 * lip; hs = np.clip(1 - rim - nose - lip - .35 * fl, 0, 1)
    return col, rough, hs, wet, dict(streak=streak, fine=fine, clump=clump)


def follicles(p, kind):
    """whisker roots on the pads, in rows, snapped to the skin"""
    m = p[8]; s = m[2]; R = []; c = m[10:13]; r = m[13:16]
    for b in range(6):
        for a in range(8 - (b == 0) - (b == 5) * 2):
            th = -.35 + a * .235 + (b % 2) * .10; ph = .42 - b * .235; d = np.array([math.cos(ph) * math.cos(th + .15), math.cos(ph) * max(.25, math.sin(th + .75)), math.sin(ph)]); R.append((np.array([m[0], 0, m[1]]) + c + d * r * 1.02, a, b))
    P = np.array([q[0] for q in R]); P = project(Q.seal, P, p, 12, maxd=.05); return P, R


def whiskers(p, kind, rng):
    P, R = follicles(p, kind); N = nrm(grad(Q.seal, P, p)); s = p[8][2]; o = []
    for (q, a, b), v, n in zip(R, P, N):
        if rng.random() < (.55 if kind == 'pup' else .25): continue
        L = (.020 + .0085 * a + .003 * b) * dict(bull=1.25, cow=1.15, pup=.80)[kind] * s ** .3 * rng.uniform(.5, 1.1); w = dict(bull=.00050, cow=.00042, pup=.00020)[kind] * (.8 + .06 * a)
        for sg in (1, -1):
            f = np.array([1, sg, 1.]); d = nrm(n * [.55, 1.0, .5] + np.array([.10 - .10 * a, 0, .10 - .11 * b]) + rng.normal(0, .10, 3)); side = nrm(np.cross(d, [0, 0, 1])); up = np.cross(side, d); t = np.linspace(0, 1, 8); bend = rng.uniform(.10, .42); pts = v * 1. - n * .001 + np.outer(t * L, d) + np.outer(-t ** 2 * L * bend, up * .8 + np.array([.5, 0, 0])) + np.outer(t ** 2 * L * rng.normal(0, .10), side); u = 'horn' if kind != 'pup' and (rng.random() < .72) else 'black'; o.append(PT.tube(pts * f, w * (1 - t) ** .75 + .00007, PT.PATCH[u], 3, jitter=.004))
    return o, np.concatenate([P, P * [1, -1, 1]])


def claws(p, kind):
    o = []; u = p[8][31]
    for F, L_, R_, al in ((p[6], .036, .0052, 1.), (p[7], .013, .0032, .4)):
        for i in range(5):
            t = F[i, -1, :3]; d = nrm(F[i, -1, :3] - F[i, -2, :3]); d = nrm(d * [1, 1, .4]); s = np.linspace(0, 1, 7); l = L_ * u * (1 - .10 * abs(i - 1.5)); pts = t - d * .010 * u + np.outer(s * l, d) + np.outer(np.sin(s * 2.2) * l * .16 - s ** 2 * l * .32 * al, [0, 0, 1]) + np.array([0, 0, .0035 * u])
            for sg in (1, -1): o.append(PT.tube(pts * [1, sg, 1], R_ * u * np.sqrt(np.clip(1 - s ** 1.7, .015, 1)), PT.PATCH['black'], 8, squash=1.25))
    return o


def ao_bake(V, F, N, P, Nt, ground=True, n=72, res=700):
    """share of the sky each point sees (cosine weighted), from n shadow maps"""
    i = np.arange(n) + .5; z = 1 - 2 * i / n; a = np.pi * (1 + 5 ** .5) * i; D = np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], 1); 
    if ground: D = D[D[:, 2] > -.05]
    c = (V.min(0) + V.max(0)) / 2; R = np.linalg.norm(np.ptp(V, 0)) / 2 * 1.02; k = res / (2 * R); am = np.zeros(len(F), bool); al = np.full((2, 2), 255, 'u1'); uv = np.zeros((len(V), 2), 'f4'); num = np.zeros(len(P)); den = np.zeros(len(P)); b_ = 2 * R / res * 1.6
    for d in D:
        a1 = nrm(np.cross(d, [0, 0, 1.] if abs(d[2]) < .9 else [1., 0, 0])); a2 = np.cross(d, a1); q = np.stack([(V - c) @ a1 * k + res / 2, (V - c) @ a2 * k + res / 2, 2 * R - (V - c) @ d], 1).astype('f4'); Z, _, _ = rast.raster(q, F.astype('i4'), res, res, uv, am, al, 1.); w = np.maximum(0, Nt @ d); u = P + Nt * b_ - c; x = np.clip((u @ a1 * k + res / 2).astype(int), 0, res - 1); y = np.clip((u @ a2 * k + res / 2).astype(int), 0, res - 1); num += w * (Z[y, x] > 2 * R - u @ d - b_); den += w
    return num / np.maximum(den, 1e-6)


def save(path, a, q=93):
    im = Image.fromarray((np.clip(a, 0, 1)[::-1] * 255 + .5).astype('u1')); im.save(path, **(dict(quality=q, subsampling=0) if path.endswith('jpg') else {}))


def build(which, size=4096, fast=False, out=None):
    t0 = time.time(); kind = which.split('_')[0]; p = Q.make(kind, POSES[which]['arm']); s = p[8][2]; h = dict(bull=.0042, cow=.0040, pup=.0026)[kind] * (1.5 if fast else 1.); v, f = Q.sculpt(p, h); print(which, 'sculpt', len(f), '%.0fs' % (time.time() - t0), flush=True)
    _E = p[2][0]; _N = np.array([p[8][0], 0, p[8][1]]) + p[4][:, :3].mean(0) * [1, 0, 1]; v, f = simplify(v, f, dict(bull=130000, cow=120000, pup=60000)[kind] // (2 if fast else 1), spots=[(_E * [1, sg, 1], .034 * s, 2.6) for sg in (1, -1)] + [(_N, .036 * s, 2.4)]); v = project(Q.seal, v, p, 5); N0 = nrm(grad(Q.seal, v, p, .0012)); from beast import closed, eye_clear; closed(v, f); eye_clear(v, f, lambda X: Q.marks(X, p)); hx, hz = p[8][0], p[8][1]; E = p[2]
    zoom = lambda P: 1 + 1.1 * S(hx - .16 * s, hx - .03 * s, P[:, 0]) + 1.2 * S(.055 * s, .02 * s, np.linalg.norm(refl(P) - E[0], axis=1)) + .3 * S(.03, .0, Q.marks(P, p)[:, 5]); mi, fu, uv = unwrap(v, f, zoom, size); v = v[mi]; f = fu; vn = rast.vnormals(v, f); g = nrm(N0[mi]); vn = np.where((vn * g).sum(1, keepdims=True) > .5, g, vn); print('  low', len(f), '%.0fs' % (time.time() - t0), flush=True)
    tx = Texels(v, vn, f, uv, size); P = project(Q.seal, tx.P, p, 3, maxd=.004); n = nrm(grad(Q.seal, P, p, .0005)); bad = (n * tx.N).sum(1) < .2; n[bad] = tx.N[bad]; mk = Q.marks(P, p); D = flow(P, tx.N, p, mk); ts = tx.size; seed = dict(cow_a=100, cow_b=200, bull_a=300, bull_b=400, pup=500)[which]; col, rough, hs, wet, H = paint(which, kind, p, P, tx.N, D, mk, seed, ts); print('  painted', len(P), '%.0fs' % (time.time() - t0), flush=True)
    # hair relief: height differences across and along the coat
    e = np.maximum(.00055, .8 * ts); side = np.cross(tx.N, D); hgt = lambda X: .15 * np.maximum(.0010, 2.3 * ts) * hair3t(X, D, .013 * s, .0010, seed + 1, ts, 12) + .15 * np.maximum(.00045, 2.3 * ts) * hair3t(X, D, .008 * s, .00045, seed + 2, ts, 12) + .0042 * .20 * wet * hair3t(X, D, .026 * s, .0040, seed + 3, ts, 12)
    dh = (hgt(P + side * e[:, None]) - hgt(P - side * e[:, None])) / (2 * e); k = hs * (1. if kind != 'pup' else .6); n = nrm(n - side * (np.clip(dh, -1.2, 1.2) * k)[:, None]); rng = np.random.default_rng(seed); wh, fol = whiskers(p, kind, rng)
    from scipy.spatial import cKDTree
    d, _ = cKDTree(fol).query(P, distance_upper_bound=.006 * s); pit = np.exp(-(np.minimum(d, 1) / (.0017 * s)) ** 2); col = col * (1 - .85 * pit[:, None]) + B_DARK * .85 * pit[:, None]
    if kind == 'bull': # old bites
        r2 = np.random.default_rng(seed + 9); cand = np.nonzero((P[:, 0] > p[8][5]) & (mk[:, 7] < .10 * s))[0]
        for i in range(15): c = cand[r2.integers(len(cand))]; dd = nrm(np.cross(tx.N[c], r2.normal(size=3))); l = r2.uniform(.010, .040); q = P - P[c]; t = np.clip(q @ dd, -l, l); r = np.linalg.norm(q - np.outer(t, dd) - np.outer(.006 * np.sin(t / l * 2 + i), tx.N[c] * 0 + np.cross(tx.N[c], dd)), axis=1); a = np.exp(-(r / r2.uniform(.0014, .0032)) ** 2) * (r < .02) * r2.uniform(.3, .65); fresh = r2.random() < .07; col = col * (1 - a[:, None]) + np.array((.105, .040, .030) if fresh else (.15, .115, .092)) * a[:, None]; hs = hs * (1 - a)
    pose = poser(which, p, v); V2, N2 = deform(pose, v, vn); P2 = V2[f[tx.t]]; aos = 1024 if size >= 2048 else size // 2; ta = Texels(V2, N2, f, uv, aos); ao = ao_bake(V2, f, N2, ta.P, ta.N); ao_i = ta.image(ao, 1., 12)[..., 0]; ao_i = np.asarray(Image.fromarray(ao_i).resize((size // 2, size // 2), Image.BILINEAR)); print('  ao', '%.0fs' % (time.time() - t0), flush=True)
    bc = tx.image(np.clip(col, .004, .8), .1); ro = tx.image(rough, .6)[..., 0]; nm = tx.image(tx.tangent(n), 0); nm[(nm == 0).all(-1)] = (0, 0, 1); rr = np.random.default_rng(4)
    import texbake as X
    iris = dict(cow=(.020, .013, .008), bull=(.024, .016, .010), pup=(.016, .011, .008))[kind]; eye = X.eye_disc(384, iris, .56, .92, rng=rr, sclera=(.030, .022, .018)); bcs = bc[..., :3]; PT.paint_strip(bcs, ro, eye, size, horn=(.42, .35, .25), black=(.014, .012, .011)); y0 = int(.94 * size); nm[y0:] = (0, 0, 1); ORM = np.stack([np.clip(.12 + .88 * ao_i, 0, 1), ro[::2, ::2], 0 * ao_i], 2); ORM[y0 // 2:, :, 0] = 1
    name = 'seal_pup' if kind == 'pup' else 'grey_seal_' + which; cb = os.path.join(C, which); save(cb + '_BC.jpg', l2s(bcs)); save(cb + '_NRM.png' if size < 4096 else cb + '_NRM.jpg', nm * .5 + .5, 95); save(cb + '_ORM.jpg', ORM, 92); nrf = cb + ('_NRM.png' if size < 4096 else '_NRM.jpg')
    # eyes
    R = p[8][30]; ex = []
    for sg in (1, -1): ex.append(PT.eyeball(E[0] * [1, sg, 1], E[3] * [1, sg, 1], (0, 0, 1), R, PT.PATCH['eye'], 48, 20, bulge=.035))
    ex += claws(p, kind) + wh; ev, en, ef, eu = PT.merge(ex); ev, en = deform(pose, ev, en); parts = [dict(v=np.r_[V2, ev], n=np.r_[N2, en], uv=np.r_[uv, eu], f=np.r_[f, ef + len(V2)], mat=0)]; mats = [dict(name=name + '_skin', bc=cb + '_BC.jpg', nr=nrf, orm=cb + '_ORM.jpg')]
    if kind == 'pup':
        import pup_coat; parts.append(pup_coat.cards(p, v, f, vn, pose, deform, flow, fast)); mats.append(pup_coat.material(name))
    path = os.path.join(out or OUT, name + '.glb'); glb.write(path, name, parts, mats); V = parts[0]['v']; print('DATA', name, 'tris', [len(q['f']) for q in parts], 'bounds', V.min(0).round(3), V.max(0).round(3), 'MB %.1f' % (os.path.getsize(path) / 1e6), '%.0fs' % (time.time() - t0), flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]; fast = '--fast' in a; a = [q for q in a if q != '--fast']; o = None
    if '--out' in a: i = a.index('--out'); o = a[i + 1]; a = a[:i] + a[i + 2:]
    sz = next((int(q) for q in a if q.isdigit()), 2048 if fast else 4096)
    for w in [q for q in a if not q.isdigit()]: build(w, sz, fast, o)

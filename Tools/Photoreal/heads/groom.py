"""Step 6: hair, beard, brows and lashes of one person: strands combed over a smooth distance field of the head, turned into strips of the strand atlas.
venv python groom.py id[,id] -> _cache/heads/out/<id>_hair.npz + colour maps.   Recipe: people.json -> "groom" {"hair": {style...}, "beard", "brows", "lashes"}
hair styles: swept (combed back), crop (short, ragged), bowl (cut round, fringe), tied (gathered at the nape, short tail), long (centre or side parted, hanging), plait, bun"""
import json, os, sys, zlib
import numpy as np, common as K, geo as G, person as PP, masks as MK, atlas as AT
from numba import njit, prange
from scipy.ndimage import gaussian_filter, gaussian_filter1d
sm = MK.sm; nrm = lambda a: a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)

ORD = lambda A, B, C, D: ((A, B, C), (A, C, D))


@njit(parallel=True, cache=True)
def _tri(F, o, h, P, out):
    nx, ny, nz, c = F.shape
    for i in prange(len(P)):
        a = [0., 0., 0.]; b = [0, 0, 0]; n = (nx, ny, nz)
        for k in range(3): v = min(max((P[i, k] - o[k]) / h, 0.), n[k] - 1.001); b[k] = int(v); a[k] = v - b[k]
        for q in range(c):
            s = 0.
            for u in range(2):
                for v in range(2):
                    for w in range(2): s += (a[0] if u else 1 - a[0]) * (a[1] if v else 1 - a[1]) * (a[2] if w else 1 - a[2]) * F[b[0] + u, b[1] + v, b[2] + w, q]
            out[i, q] = s


class Head:
    def __init__(s, cid, D=None):
        D = dict(np.load(K.CACHE + f"/out/{cid}.npz")) if D is None else D; s.cid, s.D = cid, D; m = D["mat"] == 0; s.V, s.T, s.uv, s.C = D["V"], D["T"][m], D["uv"][m], D["C"]; s.N = G.vnormals(s.V, s.T); a = s.V[s.T]; s.area = np.linalg.norm(np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]), axis=1) / 2; s.eyec = D["eyec"]; s.top = float(s.V[:, 2].max()); s.neck = D["heads"][[str(b) for b in D["bones"]].index("neck_01")]; s.F = None
        c = s.eyec.mean(0); q = s.V[(np.abs(s.V[:, 0]) > np.abs(s.V[:, 0])[s.V[:, 2] > c[2] - .06].max() - .010) & (s.V[:, 2] > c[2] - .06)]; s.ear = np.array([0, q[:, 1].mean() + .002, c[2] - .012]); s.eye = c; k = s.V[np.abs(s.V[:, 0]) < .02]; s.back = float(k[k[:, 2] > c[2] - .02][:, 1].max())
    def roots(s, rng, dens, n):
        """n roots spread by dens(canonical x, y, z) and area -> position, normal, canonical position, density, triangle"""
        c = s.C[s.T].mean(1); w = np.maximum(dens(c[:, 0], c[:, 1], c[:, 2]), 0) * s.area
        if w.sum() <= 0: return (np.zeros((0, 3)),) * 3 + (np.zeros(0),) * 2
        w = w / w.sum(); t = np.searchsorted(np.cumsum(w), (np.arange(n) + rng.random(n)) / n).clip(0, len(w) - 1); b = rng.dirichlet((1, 1, 1), n); p = (s.V[s.T[t]] * b[..., None]).sum(1); q = (s.C[s.T[t]] * b[..., None]).sum(1); nn = nrm((s.N[s.T[t]] * b[..., None]).sum(1)); d = np.maximum(dens(q[:, 0], q[:, 1], q[:, 2]), 0); m = np.maximum(dens(c[t][:, 0], c[t][:, 1], c[t][:, 2]), 1e-6); k = rng.random(n) < d / m; return p[k], nn[k], q[k], d[k], t[k]
    def field(s):
        """smooth signed distance (metres) and gradient on a 4 mm grid; ears and neck included, small folds blurred"""
        if s.F is not None: return
        h = .004; o = np.array([-.20, s.eye[1] - .10, s.neck[2] - .26]); n = np.array([101, 97, int((s.top + .06 - o[2]) / h) + 2]); g = np.stack(np.meshgrid(*[o[i] + h * np.arange(n[i]) for i in range(3)], indexing="ij"), -1).reshape(-1, 3); f = PP.F[(PP.ISL != 2) & (PP.ISL != 3) & (PP.ISL != 4)]; S_ = G.Surf(s.D["P"], G.tri(f)); d = np.empty(len(g), "f4")
        for i in range(0, len(g), 1 << 18): a, _, _, nn = S_.closest(g[i:i + (1 << 18)], 6); r = g[i:i + (1 << 18)] - a; l = np.linalg.norm(r, axis=1); d[i:i + (1 << 18)] = l * np.where((r * nn).sum(1) < 0, -1, 1)
        d = gaussian_filter(d.reshape(n), 1.1); s.F = np.concatenate([d[..., None], np.stack(np.gradient(d, h), -1)], -1).astype("f4"); s.o, s.h = o, h
    def sdf(s, P):
        s.field(); q = P.reshape(-1, 3); o = np.empty((len(q), 4), "f4"); _tri(s.F, s.o, s.h, q.astype("f8"), o); o = o.reshape(P.shape[:-1] + (4,)); return o[..., 0], nrm(o[..., 1:])
    def onear(s, Q, beard):
        """strands that would hang on the ear or its lobe (short ones only: long hair may be combed over the top of it)"""
        y, z = (Q[..., 1] - s.ear[1] + .002) / .021, (Q[..., 2] - s.ear[2] + .004) / (.040 if beard else .032); h = (y ** 4 + z ** 4 < 1) & (np.abs(Q[..., 0]) > .058); return h[:, 0:].any(1) if beard else h[:, 1:].mean(1) > .34
    def on_back(s, dz, out):
        """point on the midline at the back of the head, dz above the eyes, out metres off the skin"""
        p = np.array([0., s.back + .03, s.eye[2] + dz])
        for _ in range(12): d, g = s.sdf(p[None]); p = p - g[0] * (d[0] - out); p[0] = 0; p[2] = s.eye[2] + dz
        return p


def grow(H, p, n, L, flow, off, k=26, lift=.5, stiff=.80, grav=.4, rise=.016, hug=.4, sway=.10, rng=None, stop=None, side=None):
    """strands (m, k+1, 3): p roots, n normals, L lengths (m), off distance from the skin (m). No abrupt turns: everything is integrated, then smoothed"""
    m = len(p); off = np.broadcast_to(off, (m,)); st = (L / k)[:, None]; f0 = flow(p, 0.); d = nrm(n * lift + f0 * (1 - lift)); x = p + n * .0001; P = [x.copy()]; ph, fr, am = rng.uniform(0, 6.3, m), rng.uniform(.5, 1.3, m), rng.normal(0, sway, m); done = np.zeros(m, bool); b0 = H.sdf(p)[0]      # the grid is smoothed: correct it by its own error at the root
    for i in range(k):
        t = (i + 1) / k; f = nrm(flow(x, t) + np.array([0, 0, -grav * t])); s_, g = H.sdf(x); fd = np.clip(1.25 - t * L / .040, 0, 1) * b0; s_ = s_ - fd; sd = nrm(np.cross(f, g) + 1e-9); f = f + sd * (am * np.sin(fr * 6.28 * t + ph))[:, None]; o = off * sm(0, 1, t * L / rise * .5 + .25); inn = (f * g).sum(1, keepdims=True); f = np.where((s_ < o * 1.3)[:, None] & (inn < 0), f - g * inn, f); d = nrm(d * stiff + nrm(f) * (1 - stiff)); y = x + d * st; s_, g = H.sdf(y); s_ = s_ - fd; y = y + g * (np.maximum(o - s_, 0) * .85)[:, None]
        if hug: y = y - g * (np.maximum(s_ - o * 1.35, 0) * hug * min(1, 3 * t))[:, None]
        if stop is not None: near = np.linalg.norm(y - stop, axis=1) < .007; y[done] = x[done]; done |= near
        d = nrm(np.where(done[:, None], d, y - x)); x = y; P.append(x.copy())
    return np.stack(P, 1)


def tame(H, Q, lim=50):
    """strands with an elbow: round it off at the same height over the skin; what still turns by more than lim degrees between two pieces is left out. The others stay as they are"""
    turn = lambda A: (lambda t: np.degrees(np.arccos(np.clip((t[:, 1:] * t[:, :-1]).sum(-1).min(1), -1, 1))))(nrm(np.diff(A, axis=1))); Q = Q.copy(); k = np.nonzero(turn(Q) > lim * .6)[0]
    if len(k) and Q.shape[1] > 4:
        A = Q[k]; h = H.sdf(A)[0]
        for _ in range(3):
            A[:, 2:-1] = .5 * A[:, 2:-1] + .25 * (A[:, 1:-2] + A[:, 3:]); d, g = H.sdf(A); A = A + g * np.maximum(np.minimum(h, .006) - d, 0)[..., None]
        Q[k] = A
    return Q, turn(Q) < lim


ROOT = .016          # length over which a strip frays in at its root


def resample(P, seg, cut=None, s=1.4):
    """smooth, trim where cut(P) says so, even spacing with seg pieces"""
    Q = gaussian_filter1d(P, s, axis=1, mode="nearest"); Q[:, 0] = P[:, 0]; l = np.linalg.norm(np.diff(Q, axis=1), axis=2); a = np.concatenate([np.zeros((len(Q), 1)), np.cumsum(l, 1)], 1); e = a[:, -1].copy()
    if cut is not None: c = cut(Q); c[:, :3] = False; j = np.where(c.any(1), c.argmax(1), Q.shape[1] - 1); e = a[np.arange(len(Q)), j]
    u = np.linspace(0, 1, seg + 1)[None] * np.maximum(e, 1e-4)[:, None]; lg = e > ROOT * 2.8
    if seg >= 5 and lg.any(): u[lg] = np.concatenate([np.tile([[0, .0055, ROOT]], (lg.sum(), 1)), ROOT + (e[lg] - ROOT)[:, None] * np.linspace(0, 1, seg - 1)[None, 1:]], 1)          # close steps where the strand leaves the skin: a long first step would cut under the curved skull and come out as a square edge
    o = np.empty((len(Q), seg + 1, 3))
    for i in range(len(Q)): aa = a[i] + np.arange(a.shape[1]) * 1e-9; o[i] = np.stack([np.interp(u[i], aa, Q[i, :, k]) for k in range(3)], 1)
    return o, e


def cards(H, G_, kind, width, rng, roll=.25, taper=.8, cup=0., vlen=None, flat=None):
    """strips along the strands; width in metres; vlen = strand length (m) for the part of the atlas cell to use"""
    m, k, _ = G_.shape; tan = nrm(np.gradient(G_, axis=1)); g = H.sdf(G_)[1] if flat is None else np.broadcast_to(flat, G_.shape); g = nrm(gaussian_filter1d(g, 1.0, axis=1, mode="nearest")); side = nrm(np.cross(tan, g) + 1e-7); side = nrm(gaussian_filter1d(side, 1.0, axis=1, mode="nearest")); up = nrm(np.cross(side, tan)); a = rng.normal(0, roll, m)[:, None, None]; side = nrm(side * np.cos(a) + up * np.sin(a)); up = nrm(np.cross(side, tan)); t = np.linspace(0, 1, k)
    w = np.broadcast_to(np.asarray(width, float), (m,))[:, None] * (.70 + .30 * sm(0, .30, t))[None] * (1 - (1 - taper) * t ** 1.5)[None]; cols = [-.5, 0, .5] if cup else [-.5, .5]; P = np.stack([G_ + side * (w * c)[..., None] + (up * (w * cup * (.25 - c * c))[..., None] if cup else 0) for c in cols], 2); r, cs = AT.KIND[kind]; c0 = rng.choice(list(cs), m); fl = rng.random(m) < .5
    u = np.stack([np.where(fl, c0 + 1 - (c + .5), c0 + (c + .5)) for c in cols], 1) / AT.NC; u = (u - (c0[:, None] + .5) / AT.NC) * .97 + (c0[:, None] + .5) / AT.NC; full = AT.LEN[kind]; vm = np.clip((np.asarray(vlen) if vlen is not None else np.full(m, full)) / full, .45, 1.); v0 = 1 - vm; sl = np.concatenate([np.zeros((m, 1)), np.cumsum(np.linalg.norm(np.diff(G_, axis=1), axis=2), 1)], 1); el = sl[:, -1:] + 1e-9; tv = np.where((el > ROOT * 2.8) & (kind in ("dense", "medium", "wisp", "beard", "beardmed", "beardwisp")), np.where(sl < ROOT, .22 * sl / ROOT, .22 + .78 * (sl - ROOT) / np.maximum(el - ROOT, 1e-6)), sl / el); v = .003 + .990 * tv; v = 1 - (r + v) / 2; nc = len(cols); idx = np.arange(m * k * nc).reshape(m, k, nc); T = []
    UV = np.stack([np.broadcast_to(u[:, None, :], (m, k, nc)), np.broadcast_to(v[:, :, None], (m, k, nc))], -1).reshape(-1, 2)
    for i in range(k - 1):
        for j in range(nc - 1): A, B, C, D = idx[:, i, j], idx[:, i, j + 1], idx[:, i + 1, j + 1], idx[:, i + 1, j]; T += [np.stack(ORD(A, B, C, D)[0], 1), np.stack(ORD(A, B, C, D)[1], 1)]
    vn = nrm(g[:, :, None] * .85 + up[:, :, None] * .30 * np.sign((up * g).sum(-1))[:, :, None, None] + side[:, :, None] * np.array(cols)[None, None, :, None] * .8); return P.reshape(-1, 3), np.concatenate(T), UV, vn.reshape(-1, 3)


class Bag:
    """collects strips; R = canonical height of the root (for under_cap), A = distance along a plait or tail (weights)"""
    def __init__(s): s.V, s.T, s.U, s.N, s.R, s.A, s.n = [], [], [], [], [], [], 0
    def add(s, c, root=None, along=None):
        V, T, U, N = c; n = len(V)
        if not n: return
        s.V.append(V); s.T.append(T + s.n); s.U.append(U); s.N.append(N); s.n += n; f = lambda a: np.zeros(n) if a is None else np.repeat(np.asarray(a, float), n // len(a)); s.R.append(f(root)); s.A.append(f(along))
    def out(s): return dict(V=np.vstack(s.V).astype("f4"), T=np.vstack(s.T).astype("i4"), U=np.vstack(s.U).astype("f4"), N=np.vstack(s.N).astype("f4"), R=np.concatenate(s.R).astype("f4"), A=np.concatenate(s.A).astype("f4")) if s.V else None


# ---------------------------------------------------------------- directions of growth
def flow_hair(S, H, g):
    st = g.get("style", "crop"); top, e = H.top, H.eye; cr = np.array([g.get("whorl", .008), e[1] + .125, top]); part = g.get("part", 0.); n = np.random.default_rng(zlib.crc32(H.cid.encode())).uniform(0, 6.3, 6); wild = g.get("wild", .22)
    def ripple(P): return np.stack([np.sin(P[:, 1] * 55 + n[0]) * np.sin(P[:, 2] * 40 + n[1]), .7 * np.sin(P[:, 2] * 50 + n[2]) * np.cos(P[:, 0] * 45 + n[3]), .5 * np.sin(P[:, 0] * 50 + n[4]) * np.sin(P[:, 1] * 38 + n[5])], 1) * wild
    def radial(P): r = P - cr; r = r * [1, 1, .30]; l = np.linalg.norm(r[:, :2], axis=1); return nrm(r) + np.stack([-r[:, 1], r[:, 0], 0 * l], 1) / (l[:, None] + 1e-4) * (sm(.045, .008, l) * .9)[:, None]
    def crop(P, t): fr = sm(e[1] + .055, e[1] + .015, P[:, 1])[:, None]; return nrm(radial(P) + fr * np.array(g.get("fringe", [.25, -.3, -.25])) + np.array([0, 0, -.75]) * sm(top - .03, top - .09, P[:, 2])[:, None] + ripple(P))
    def around(P, d):
        """hair in front of the ear is combed over the top of it: it aims at a place just above the ear, then goes on its way"""
        y, z = P[:, 1] - H.ear[1], P[:, 2] - H.ear[2]; h = .041 + .45 * np.maximum(z - .030, 0); a = nrm(np.stack([0 * y, .010 - y, h - z], 1)); w = (sm(.006, -.016, y) * sm(.080, .045, z) * (np.abs(P[:, 0]) > .045))[:, None]; l = np.linalg.norm(d, axis=1, keepdims=True); d = d / (l + 1e-9); top_ = (sm(.024, .012, np.abs(y - .002)) * sm(.040, .030, z) * (z > 0) * (np.abs(P[:, 0]) > .05))[:, None]; return nrm(d * (1 - w) + a * w + np.array([0, .1, 1.]) * top_ * .4) * l
    def swept(P, t):
        y = P[:, 1] - e[1]; sx = np.sign(P[:, 0]); o = np.stack([sx * np.clip(np.abs(P[:, 0]) * 7, 0, .5) + part * .5 * np.exp(-(P[:, 0] / .03) ** 2), 1 - .95 * sm(.12, .20, y), .30 * sm(.06, .02, y) * sm(e[2] + .055, e[2] + .085, P[:, 2]) - .15 - .9 * sm(.09, .17, y) - .45 * sm(top - .04, top - .11, P[:, 2])], 1); o = around(P, o); return nrm(o + ripple(P) * .8)
    def long(P, t):
        x = P[:, 0] - part; s_ = np.where(np.abs(x) < 1e-5, 1, np.sign(x)); o = np.stack([s_ * (1.0 - .8 * sm(top - .02, top - .08, P[:, 2])), .25 + .5 * sm(top - .02, top - .10, P[:, 2]) * sm(e[1] + .11, e[1] + .02, P[:, 1]), -.35 - 1.0 * sm(top - .015, top - .07, P[:, 2])], 1); return nrm(o + ripple(P) * .6)
    ga = H.gather
    def tied(P, t):
        r = ga - P; d = nrm(r); up = sm(top - .10, top - .04, P[:, 2]) * sm(e[1] + .14, e[1] + .04, P[:, 1]); pt = np.exp(-((P[:, 0] - part) / .02) ** 2) * sm(e[1] + .10, e[1] + .02, P[:, 1]) * (abs(g.get("parting", 0))); low = sm(ga[2] - .005, ga[2] - .03, P[:, 2]); d = around(P, d); return nrm(d + np.stack([np.sign(P[:, 0] - part + 1e-6) * pt * .9, .35 * up, .25 * up - .25 * pt + .55 * low], 1) + ripple(P) * .35)
    return {"crop": crop, "bowl": crop, "swept": swept, "long": long}.get(st, tied)


def set_gather(S, H, g): H.gather = H.on_back(g.get("tie", -.048), g.get("tieoff", .0070)) + np.array([g.get("tiex", 0.), 0, 0])
def scalp_dir(S, H): g = S.get("groom", {}).get("hair", {}); set_gather(S, H, g); f = flow_hair(S, H, g); return lambda p, q: f(p, 0.)


def flow_beard(q, rng=None):
    x, y, z = q.T; sx = np.abs(x); rj = rng.normal(0, .0025, len(x)) if rng is not None else 0; mo = moust(x, y, z)[:, None]
    def f(P, t):
        o = np.stack([np.sign(P[:, 0]) * .22 * (1 - t), np.full(len(P), -.42 * (1 - t) - .02), np.full(len(P), -1.)], 1); m_ = np.stack([np.sign(x + rj) * (.85 - .45 * t) * np.clip((sx + .004) / .014, .35, 1), np.full(len(P), -.20), np.full(len(P), -.50 - .9 * t * sm(.014, .03, sx))], 1); return nrm(o * (1 - mo) + m_ * mo)
    return f


moust = lambda x, y, z: sm(1.5925, 1.598, z) * sm(.036, .028, np.abs(x)) * (y < -.12)
def beard_dir(S, H): return lambda p, q: flow_beard(q)(p, 0.)


def brow_dens(S):
    b = S.get("groom", {}).get("brows", {}); up, th, asy = b.get("up", 0), b.get("thick", 1.), b.get("asym", .0006); L1 = b.get("end", .057); gap = b.get("gap", .010)
    def d(x, y, z):
        s = np.abs(x); sd = np.sign(x); c = MK.browline(s) + .0010 + asy * sd + up * sm(.012, .035, s) + b.get("arch", 0) * np.exp(-((s - .038) / .012) ** 2); w = .0050 * th * np.interp(s, [.008, .014, .026, .042, .058], [.62, .95, 1., .62, .22]); return np.exp(-np.abs((z - c) / w) ** 3) * sm(gap - .004, gap + .004, s) * sm(L1 + .005, L1 - .008, s) * (y < -.085) * np.interp(s, [.008, .016, .045, .06], [.55, 1, .9, .5])
    return lambda x, y, z: d(x, y, z) + 1e-9


def brow_dir(S):
    def f(p, q): s = np.abs(q[:, 0]); sd = np.sign(q[:, 0]); a = np.interp(s, [.008, .014, .026, .045, .058], [1.35, .95, .30, -.18, -.40]) - .55 * np.clip((q[:, 2] - MK.browline(s) - .001) / .004, -.7, 1) * (s > .014); return np.stack([np.cos(a) * sd, .10 + 0 * a, np.sin(a)], 1)
    return f


# ---------------------------------------------------------------- parts
def layers(H, B, p, nn, q, L, flow, spec, rng, cut=None, wmax=.015, edge=None, **kw):
    """spec: (share, atlas kind, distance from the skin, width, segments, length factor, lift, roll)"""
    o = rng.random(len(p)); a = 0.
    for sh, kind, off, wd, seg, lk, lf, rl in spec:
        s = (o >= a) & (o < a + sh); a += sh
        if edge is not None and kind == "dense": layer(H, B, p, nn, q, L, flow, s & (edge < .8), "medium", off * .8, wd * .62, seg, lk, lf, rl * 1.5, rng, cut, wmax, kw); s = s & (edge >= .8)      # thin strips where the hair begins
        layer(H, B, p, nn, q, L, flow, s, kind, off, wd, seg, lk, lf, rl, rng, cut, wmax, kw)


def layer(H, B, p, nn, q, L, flow, s, kind, off, wd, seg, lk, lf, rl, rng, cut, wmax, kw):
        if not s.any(): return
        P = grow(H, p[s], nn[s], L[s] * lk, (lambda f, i: lambda x, t: f(x, t, i))(flow, s) if flow.__code__.co_argcount == 3 else flow, off, rng=rng, lift=lf, **kw); Q, e = resample(P, seg, cut); Q, soft = (Q, True) if kind[0] == "b" else tame(H, Q); ok = (e > .006) & soft; ok &= ~H.onear(Q, kind.startswith(("beard", "fineb"))); Q, e, r = Q[ok], e[ok], q[s][ok][:, 2]; w_ = np.minimum(np.minimum(wd * np.clip(e / .035, .45, 1.1), wmax), .30 * e) * rng.uniform(.8, 1.15, len(e))
        lim = {"beard": .026, "beardmed": .026, "dense": .042, "medium": .042}.get(kind, 0); sh = e < lim          # short hair gets strips on which every hair is drawn at its true thickness
        if sh.any(): kd = "beardshort" if kind[0] == "b" or np.median(e[sh]) < .018 else "short"; B.add(cards(H, Q[sh][:, np.unique(np.linspace(0, seg, 4).round().astype(int))], kd, (np.clip(.55 * e[sh], .0035, .0078) if kind[0] == "b" else np.clip(.34 * e[sh], .0040, .0090)) * rng.uniform(.8, 1.15, sh.sum()), rng, roll=rl, vlen=e[sh], taper=1.), r[sh])
        if (~sh).any(): B.add(cards(H, Q[~sh], kind, w_[~sh], rng, roll=rl, vlen=e[~sh]), r[~sh])



def hairline(H, B, S, g, rng, flow, n=230, L=(.006, .026)):
    """single fine hairs of uneven length along the whole edge of the hair, so that it thins out instead of ending"""
    ed = lambda x, y, z: MK.hairf(x, y, z, S, 2.6) * (1 - MK.hairf(x, y, z, S, .8)) + 1e-9; p, nn, q, d, _ = H.roots(rng, ed, n); P = grow(H, p, nn, rng.uniform(*L, len(p)), flow, .0012, k=12, rng=rng, lift=.35, grav=.1, sway=.35, hug=.3); Q, e = resample(P, 3); B.add(cards(H, Q, "finebeard", rng.uniform(.0026, .0046, len(e)), rng, roll=.5, taper=1.), q[:, 2])


radial_ = lambda P, c: (P - c) * [1, 1, 0] + [0, 0, -.004]


def hair(H, S, g, rng):
    B = Bag(); st = g.get("style", "crop"); L0 = g.get("len", .05); n = g.get("cards", 700); set_gather(S, H, g); flow = flow_hair(S, H, g); e, top = H.eye, H.top; so = g.get("side_only", 0.); wx = np.array(g.get("wind", [.35, .25, .1])); thin = g.get("thin", 0.); up_ = np.nonzero(H.V[:, 2] > top - .05)[0]; wh = H.C[up_[np.argmin(np.hypot(H.V[up_, 0] - g.get("whorl", .008), H.V[up_, 1] - e[1] - .125))]][:2]          # canonical place of the whorl
    dens = lambda x, y, z: MK.hairf(x, y, z, S) * (1 - so * sm(1.722, 1.752, z)) * (1 - thin * sm(1.745, 1.765, z) * sm(.10, .06, np.hypot(x, y - .02) + .03)) * (1 + 1.5 * MK.hairf(x, y, z, S) * (1 - MK.hairf(x, y, z - .016, S)) * (y < -.05)) * (1 + (3. if st in ("crop", "bowl") else 1.6) * np.exp(-(np.hypot(x - wh[0], y - wh[1]) / (.036 if st in ("crop", "bowl") else .022)) ** 2) * (z > 1.75)) + 1e-9; p, nn, q, d, _ = H.roots(rng, dens, n); V_ = g.get("vol", 1.)
    ql = q[:, 2]; j = rng.uniform(.80, 1.15, len(p)); kw = dict(stiff=g.get("stiff", .80), sway=g.get("sway", .12))
    if st in ("crop", "bowl"):
        L = L0 * j * np.interp(ql, [1.56, 1.59, 1.64, 1.69, 1.72], [.34, .40, .54, .82, 1.]) * (.6 + .4 * np.clip(d, 0, 1)); cut = None
        if st == "bowl": L = np.full(len(p), .155) * j; jz = rng.normal(0, .0045, len(p)); zf, zs, zb = e[2] + g.get("fringe_z", .024), e[2] + g.get("side_z", -.012), e[2] + g.get("back_z", -.048); cut = lambda Q: Q[..., 2] < np.interp(Q[..., 1] - e[1], [.02, .06, .10, .15], [zf, zs, zs, zb]) + np.random.default_rng(1).normal(0, .005, (len(Q), 1))
        layers(H, B, p, nn, q, L, flow, ((.32, "dense", .0016 * V_, .0082, 4, .92, .22, .15), (.30, "dense", .0040 * V_, .0074, 5, 1.0, .32, .28), (.28, "medium", .0065 * V_, .0068, 5, 1.08, .42, .42), (.10, "wisp", .0085 * V_, .0065, 5, 1.22, .55, .6)), rng, cut, edge=d, grav=g.get("grav", .35), hug=.25, **kw)
    elif st in ("swept", "long"):
        cz = g.get("cut_z", -.115); r_ = np.random.default_rng(2); L = np.minimum(L0 * j, .30); cut = lambda Q: Q[..., 2] < e[2] + cz + r_.normal(0, .010, (len(Q), 1)); layers(H, B, p, nn, q, L, flow, ((.32, "dense", .0018 * V_, .0105, 7, .95, .20, .12), (.30, "dense", .0046 * V_, .0098, 8, 1., .28, .20), (.28, "medium", .0074 * V_, .0085, 8, 1.05, .34, .32), (.10, "wisp", .0098 * V_, .0078, 8, 1.10, .45, .55)), rng, cut, edge=d, wmax=.011, grav=g.get("grav", .55), hug=.45, **kw)
    else:
        ga = H.gather; L = np.linalg.norm(ga - p, axis=1) * 1.55 + .03; layers(H, B, p, nn, q, L, flow, ((.40, "dense", .0018 * V_, .0110, 9, 1., .16, .08), (.28, "dense", .0040 * V_, .0100, 9, 1., .20, .14), (.24, "medium", .0060 * V_, .0085, 9, 1., .24, .22), (.08, "wisp", .0078 * V_, .0075, 8, 1., .32, .4)), rng, None, edge=d, wmax=.0115, k=40, grav=0., hug=.75, stop=ga, stiff=.72, sway=.05)
        if st == "plait": plait(H, B, S, g, rng)
        if st == "bun": bun(H, B, S, g, rng)
        if st == "tied": tail(H, B, S, g, rng)
    hairline(H, B, S, g, rng, flow, g.get("edge", 240))
    if st in ("crop", "bowl"):          # the whorl: hair also turns in across its middle, no bare star
        cd = lambda x, y, z: (np.hypot(x - wh[0], y - wh[1]) < .034) * (z > 1.74) * MK.hairf(x, y, z, S) + 1e-9; p, nn, q, d, _ = H.roots(rng, cd, 130); c0 = p[np.argmin(np.hypot(q[:, 0] - wh[0], q[:, 1] - wh[1]))]; r = (p - c0) * [1, 1, 0]; l = np.linalg.norm(r, axis=1, keepdims=True); f0 = nrm(np.stack([-r[:, 1], r[:, 0], 0 * r[:, 0]], 1) / (l + 1e-6) - r / .020 + rng.normal(0, .25, r.shape) * [1, 1, 0]); layer(H, B, p, nn, q, rng.uniform(.024, .042, len(p)), lambda P, t, i: f0[i] * (1 - .6 * t) + .9 * t * nrm(radial_(P, c0)), np.ones(len(p), bool), "medium", .0028, .0080, 4, 1., .22, .25, rng, None, .010, dict(grav=.2, hug=.3, sway=.2))
    if st not in ("swept", "long") and not so:          # the nape: short single hairs under the rest, thinning out downwards
        nz = S.get("nape", 1.582); na = lambda x, y, z: MK.hairf(x, y, z, S, 2.2) * sm(nz + .040, nz + .012, z) * (y > .0) + 1e-9; p, nn, q, d, _ = H.roots(rng, na, 260); P = grow(H, p, nn, rng.uniform(.008, .020, len(p)) * (1.5 if st in ("tied", "plait", "bun") else 1), flow, .0012, k=12, rng=rng, lift=.3, grav=.1, sway=.3, hug=.3); Q, e_ = resample(P, 3); B.add(cards(H, Q, "beardshort", rng.uniform(.0035, .0060, len(e_)), rng, roll=.35, taper=1., vlen=e_), q[:, 2])
    # strands the wind has pulled out: smooth arcs, more on the weather side
    lo = lambda x, y, z: MK.hairf(x, y, z, S) * (1 - MK.hairf(x, y, z - .012, S) * .85) * (1 + np.sign(x) * np.sign(wx[0] + 1e-6) * .5) + 1e-9; p, nn, q, d, _ = H.roots(rng, lo, g.get("loose", 40)); lf = lambda P, t: nrm(np.stack([np.sign(P[:, 0]) * .25 + wx[0] * 1.6 * t, .15 + wx[1] * 1.6 * t + 0 * P[:, 0], -.8 + wx[2] * 2 * t + 0 * P[:, 0]], 1)); P = grow(H, p, nn, rng.uniform(.035, .10, len(p)) * g.get("loose_len", 1.), lf, .005, k=22, rng=rng, lift=.55, stiff=.86, grav=.1, hug=0, sway=.35); Q, e_ = resample(P, 7, None, 3.5); Q, soft = tame(H, Q, 35); Q, e_, p = Q[soft], e_[soft], p[soft]; B.add(cards(H, Q, "fine", .0045, rng, roll=.8, taper=1., vlen=e_), np.full(len(p), 1.70)); return B


def beard(H, S, g, rng):
    B = Bag(); L0, La = g.get("len", .05), g.get("sides", .5); must = g.get("must", 1.); only = g.get("only_must"); wx = g.get("wind", .15); chk = g.get("cheek", .8); n = int(g.get("cards", 520) * 1.45); BF = MK.beardf
    chin_ = lambda x, z: sm(.050, .034, np.abs(x)) * sm(1.594, 1.588, z); low = g.get("low", 0.)
    def dens(x, y, z): sx = np.abs(x); c = chin_(x, z); m = BF(x, y, z); up = 1 - low * sm(1.590, 1.612, z) * (sx > .030); mo = moust(x, y, z); return m * np.maximum(np.maximum(c, 0 * mo), (1 - np.maximum(c, mo)) * chk * up) * (1 - mo) + 1e-9
    def length(q): x, y, z = q.T; sx = np.abs(x); c = sm(.052, .018, sx) * sm(1.592, 1.572, z); l = L0 * (La + (1 - La) * c) * (.45 + .55 * sm(1.530, 1.555, z)); e_ = BF(x, y, z + .014) * .5 + BF(x, y, z + .007) * .5; return l * (.22 + .78 * e_)
    if not only:
        p, nn, q, d, _ = H.roots(rng, dens, n); L = length(q) * rng.uniform(.75, 1.15, len(p)); fl = flow_beard(q, rng); f3 = lambda P, t, i: nrm(flow_beard(q[i])(P, t) + np.array([wx, .10 * wx, 0]) * t + .16 * np.stack([np.sin(P[:, 2] * 70 + P[:, 0] * 40), 0 * P[:, 0], 0 * P[:, 0]], 1) * g.get("curl", .4)); tail_ = BF(q[:, 0], q[:, 1], q[:, 2] + .009) ; ok = rng.random(len(p)) < .25 + .75 * tail_; p, nn, q, L = p[ok], nn[ok], q[ok], L[ok]
        layers(H, B, p, nn, q, L, f3, ((.30, "beard", .0012, .0072, 4, .85, .30, .20), (.28, "beard", .0034, .0068, 5, 1., .42, .35), (.30, "beardmed", .0056, .0068, 5, 1.08, .50, .5), (.12, "beardwisp", .0072, .0068, 5, 1.20, .6, .7)), rng, None, wmax=.0095, grav=.30, hug=.12, stiff=.80, sway=.22 * (.5 + g.get("curl", .4)), rise=.022)
        # the edge towards the cheek and under the jaw: single short hairs, denser towards the beard
        ed = lambda x, y, z: BF(x, y, z) * (1 - .75 * BF(x, y, z + .011)) * (1 - moust(x, y, z)) + .22 * BF(x, y, z) * chk + 1e-9; p, nn, q, d, _ = H.roots(rng, ed, int(n * .85)); L = rng.uniform(.005, .012, len(p)) * (1 + 6 * L0) ; f = flow_beard(q); P = grow(H, p, nn, L, f, .0016, k=10, rng=rng, lift=.4, grav=.2, hug=.2, sway=.4); Q, e = resample(P, 2); k_ = ~H.onear(Q, True); Q, e = Q[k_], e[k_]; B.add(cards(H, Q, "finebeard", rng.uniform(.0030, .0048, len(e)), rng, roll=.5, taper=1.))
    if must:
        mo = lambda x, y, z: BF(x, y, z) * moust(x, y, z) + 1e-9; m = int(g.get("must_cards", 150)); p, nn, q, _, _ = H.roots(rng, mo, m); sx = np.abs(q[:, 0]); L = np.minimum(.011 + .50 * max(L0, .035) * must * sm(.001, .024, sx), .062) * rng.uniform(.78, 1.12, len(p)); f3 = lambda P, t, i: flow_beard(q[i], np.random.default_rng(4))(P, t)
        layers(H, B, p, nn, q, L, f3, ((.40, "beard", .0010, .0058, 5, .92, .28, .2), (.40, "beardmed", .0026, .0056, 5, 1., .34, .32), (.20, "beardwisp", .0040, .0055, 5, 1.08, .42, .5)), rng, None, wmax=.0078, grav=.35, hug=.10, stiff=.78, sway=.16, rise=.012)
    return B


def brows(H, S, g, rng):
    B = Bag(); L0 = g.get("len", .0092); n = int(g.get("cards", 210)); p, nn, q, d, _ = H.roots(rng, brow_dens(S), n); s = np.abs(q[:, 0]); L = L0 * rng.uniform(.6, 1.1, len(p)) * np.interp(s, [.010, .024, .058], [.75, 1.05, .70]); wild = rng.random(len(p)) < g.get("wild", .08); L = np.where(wild, L * rng.uniform(1.2, 1.7, len(p)), L); f0 = brow_dir(S)(p, q) + np.c_[rng.normal(0, .16, (len(p), 1)), 0 * s, rng.normal(0, .20, len(p))]; f = lambda P, t: f0 - np.array([0, 0, .30]) * t * wild[:, None]
    P = grow(H, p, nn, L, f, .0009, k=10, rng=rng, lift=.34, stiff=.7, grav=0, hug=.3, rise=.008, sway=.12); Q, e = resample(P, 3); B.add(cards(H, Q, "brow", rng.uniform(.0014, .0024, len(e)), rng, roll=.4, taper=1.)); return B


def lashes(H, S, g, rng):
    """one or two hairs per strip, rooted on the outer edge of the lid, curving down-out and up again"""
    B = Bag(); P = H.D["P"]; Lu = g.get("len", .0080); curl = g.get("curl", 1.)
    for i, sd in enumerate((1, -1)):
        rim, edge, up = P[H.D[f"rim{i}"]], P[H.D[f"lash{i}"]], H.D[f"up{i}"]; c = H.eyec[i]
        for u, n, L0 in ((True, g.get("up_n", 84), Lu), (False, g.get("low_n", 40), Lu * .52)):
            q, r = edge[up == u], rim[up == u]; o_ = np.argsort(q[:, 0] * sd); q, r = q[o_], r[o_]; s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]; t = np.linspace(.10 if u else .20, .97, n) + rng.normal(0, .25 / n, n); t = np.clip(t, .05, .985); row = rng.random(n); at = lambda A: np.stack([np.interp(t * s[-1], s, gaussian_filter1d(A[:, k], .8, mode="nearest")) for k in range(3)], 1); x = at(q); y = at(r); x = x + (y - x) * (row * .28)[:, None]; o = nrm(x - c); f = 2 * t - 1; zz = 1. if u else -1.; l = L0 * rng.uniform(.62, 1.08, n) * np.interp(f, [-1, -.3, .5, .85, 1], [.45, .85, 1.08, 1.0, .7])
            cl = np.round(f * n / 5); dx = (sd * (.18 + .62 * f)) + rng.normal(0, .07, n) - .035 * np.sin(cl * 12.9) ; fw = o * [.6, 1, .25]; d0 = nrm(fw + np.c_[dx * .7, 0 * f - .15, np.full(n, -.30 * zz) + rng.normal(0, .06, n)]); d1 = nrm(fw * .75 + np.c_[dx, 0 * f, np.full(n, (.95 * curl if u else -.55))]); k = np.linspace(0, 1, 5)[None, :, None]; G_ = x[:, None] - o[:, None] * .0004 + (d0[:, None] * (k - .5 * k ** 2) + d1[:, None] * .5 * k ** 2) * l[:, None, None]; tan = nrm(np.gradient(G_, axis=1)); ref = nrm(np.cross(np.cross(tan, np.array([0, -1., 0])), tan) + 1e-7); B.add(cards(H, G_, "lash", rng.uniform(.0008, .0013, n), rng, roll=.35, taper=1., flat=ref))
    return B


# ---------------------------------------------------------------- plait, knot, tail
def tube(B, C, rad, rng, along, n=6, kind="rope", core=.86, wmul=1.32, squash=None, m=8):
    """a lock with a closed core and strips laid over it; C centre line (k,3), rad (k); squash = (direction (k,3), factor)"""
    tan = nrm(np.gradient(C, axis=0)); a = nrm(np.cross(tan[0], [1., .2, 0])); As = []
    for t_ in tan: a = nrm(a - t_ * (a @ t_)); As.append(a)
    a = np.array(As); b = np.cross(tan, a); k = len(C); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    def ring(th, r):
        v = (a * np.cos(th)[:, None] + b * np.sin(th)[:, None]) * r[:, None]
        if squash is not None: dr, fa = squash; v = v - dr * ((v * dr).sum(1, keepdims=True)) * (1 - fa)
        return C + v
    P = np.stack([ring(np.full(k, 2 * np.pi * j / m), rad * core) for j in range(m)], 1); NN = nrm(P - C[:, None]); idx = np.arange(k * m).reshape(k, m); T = []
    for j in range(m): A_, B_, C_, D_ = idx[:-1, j], idx[:-1, (j + 1) % m], idx[1:, (j + 1) % m], idx[1:, j]; T += [np.stack(ORD(A_, B_, C_, D_)[0], 1), np.stack(ORD(A_, B_, C_, D_)[1], 1)]
    for e, o in ((0, 1), (k - 1, -1)): T.append(np.array([[idx[e, 0], idx[e, j + 1], idx[e, j]][::o] for j in range(1, m - 1)]))
    r_, cs = AT.KIND["solid"]; c0 = rng.choice(list(cs)); uu = (c0 + .04 + .92 * np.abs(((np.arange(m) / m * 2 + .3) % 2) - 1)) / AT.NC; vv = 1 - (r_ + .02 + .96 * np.abs(((s / .09 + rng.random()) % 2) - 1)) / 2; B.add((P.reshape(-1, 3), np.concatenate(T), np.stack([np.broadcast_to(uu[None], (k, m)), np.broadcast_to(vv[:, None], (k, m))], -1).reshape(-1, 2), NN.reshape(-1, 3)), None, np.repeat(along, m))
    r_, cs = AT.KIND[kind]
    for j in range(n):
        th = 2 * np.pi * j / n + .30 * s / .03 * .35; hw = np.pi / n * wmul; rr = rad * (1.0 + .04 * rng.normal() + .03 * np.sin(s / .013 + j * 2)); Vs, N = [], []
        for c in (-1, 0, 1): x = ring(th + c * hw, rr * (1 - .035 * abs(c))); Vs.append(x); N.append(nrm(x - C))
        c0 = rng.choice(list(cs)); v = 1 - (r_ + .03 + .90 * np.abs(((s / .085 + rng.random() * 2) % 2) - 1)) / 2; P = np.stack(Vs, 1); NN = np.stack(N, 1); uu = (c0 + .5 + np.array([-.47, 0, .47])) / AT.NC; UV = np.stack([np.broadcast_to(uu, (k, 3)), np.broadcast_to(v[:, None], (k, 3))], -1); idx = np.arange(k * 3).reshape(k, 3); T = []
        for q in (0, 1): A_, B_, C_, D_ = idx[:-1, q], idx[:-1, q + 1], idx[1:, q + 1], idx[1:, q]; T += [np.stack(ORD(A_, B_, C_, D_)[0], 1), np.stack(ORD(A_, B_, C_, D_)[1], 1)]
        B.add((P.reshape(-1, 3), np.concatenate(T), UV.reshape(-1, 2), NN.reshape(-1, 3)), None, np.repeat(along, 3))


def hang(H, start, L, k, side, clear=.014):
    """centre line of a plait: leaves the knot, drops, lies on neck and back or comes over the shoulder"""
    x = start.copy(); P = [x.copy()]; st = L / (k - 1); d = nrm(np.array([0, .55, -.9]))
    for i in range(k - 1):
        t = i / k; w = nrm(np.array([side[0] * sm(.05, .45, t), side[1] * sm(.12, .5, t), -1.])); d = nrm(d * .90 + w * .10); y = x + d * st; s_, g = H.sdf(y[None]); o = clear; y = y + g[0] * max(o - s_[0], 0); d = nrm(d * .4 + nrm(y - x) * .6); x = y; P.append(x.copy())
    return gaussian_filter1d(np.array(P), 2.5, axis=0, mode="nearest")


def cord(B, C, tan, r, rng, along, turns=4, thick=.0011):
    """a wool cord wound round the hair (drawn with the solid strip)"""
    a = nrm(np.cross(tan, [1., .1, 0])); b = np.cross(tan, a); t = np.linspace(0, turns * 2 * np.pi, turns * 12); X = C + (a * np.cos(t)[:, None] + b * np.sin(t)[:, None]) * r + tan * ((t / t[-1] - .5) * turns * thick * 1.9)[:, None]; tube(B, X, np.full(len(t), thick), rng, np.full(len(t), along), n=0, m=5, core=1.)


def plait(H, B, S, g, rng):
    L = g.get("plait_len", .40); ga = H.gather; C = hang(H, ga + np.array([0, -.003, .004]), L, 90, g.get("over", [.42, .02])); t = np.linspace(0, 1, len(C)); s = t * L; tan = nrm(np.gradient(C, axis=0)); nn = H.sdf(C)[1]; nn = nrm(gaussian_filter1d(nn - tan * (nn * tan).sum(1, keepdims=True), 3, axis=0, mode="nearest")); sd = np.cross(tan, nn); R = g.get("thick", .0125) * (1 - .42 * t) * (.80 + .20 * sm(0, .06, t)); sp = sm(.010, .042, s); ph = 2 * np.pi * np.cumsum(np.r_[0, np.diff(s)] / (.050 - .014 * t))
    for j in range(3): a = ph + 2 * np.pi * j / 3; c = C + sd * (R * .88 * np.sin(a) * sp)[:, None] + nn * (R * .46 * np.sin(2 * a) * sp)[:, None]; tube(B, c, R * (.74 + .10 * (1 - sp)), rng, s, n=4, kind="rope")
    i = len(C) - 5; cord(B, C[i], tan[i], R[i] * 1.18, rng, L); cord(B, C[2], tan[2], R[2] * 1.30, rng, 0., turns=5, thick=.0013); m = 14; e = C[i]; G_ = np.stack([e + (tan[i] * .052 * rng.uniform(.6, 1.1) + sd[i] * rng.normal(0, .007) + nn[i] * rng.normal(0, .005)) * u ** 1. for u in np.linspace(-.12, 1, 6) for _ in (0,)]) if False else np.stack([e + np.linspace(-.12, 1, 6)[:, None] * (tan[i] * .050 * rng.uniform(.6, 1.1)) + np.linspace(0, 1, 6)[:, None] ** 1.6 * (sd[i] * rng.normal(0, .008) + nn[i] * rng.normal(.001, .005)) for _ in range(m)]); B.add(cards(H, G_, "medium", .010, rng, roll=1.1, taper=.7), None, np.full(m, L))
    m = 70; i = rng.integers(4, len(C) - 8, m); o = nrm(nn[i] * rng.uniform(-.1, 1, (m, 1)) + sd[i] * rng.uniform(-1, 1, (m, 1))); k = np.linspace(0, 1, 5); G_ = C[i][:, None] + o[:, None] * (R[i] * 1.10)[:, None, None] + o[:, None] * (.007 * rng.uniform(.2, 1.5, m)[:, None] * k ** 1.6)[..., None] + tan[i][:, None] * (rng.uniform(.012, .034, m)[:, None] * k)[..., None]; B.add(cards(H, G_, "fine", .0034, rng, roll=.8, taper=1.), None, s[i])


def bun(H, B, S, g, rng):
    """a twisted rope of hair wound on itself low on the back of the head; its first turn comes out of the gathered hair"""
    ga = H.gather; _, n = H.sdf(ga[None]); n = nrm(n[0] * [0, 1, 1]); ex = np.array([1., 0, 0]); ez = np.cross(ex, n) * -1; ez = ez * np.sign(ez[2]); a = np.linspace(-1.2, 2 * np.pi * 2.2, 76); u = np.clip(a / a.max(), 0, 1); R = g.get("bun", .021); r = R * (1 - .84 * u ** 1.2); c0 = ga + n * .002; C = c0 + ex * (r * np.cos(a))[:, None] + ez * (r * np.sin(a) * 1.02)[:, None] + n * (.002 + .013 * u ** .8 + .0015 * np.sin(a * 1.3))[:, None]; rad = np.interp(u, [0, .55, 1], [.0118, .0108, .0085]); tube(B, C, rad, rng, 0 * a, n=6, kind="rope", core=.90)
    m = 46; th = rng.uniform(0, 6.28, m); k = np.linspace(0, 1, 6); p0 = c0 + (ex * np.cos(th)[:, None] + ez * np.sin(th)[:, None]) * (R + .022) - n * .006; p2 = c0 + (ex * np.cos(th + .7)[:, None] + ez * np.sin(th + .7)[:, None]) * (R * .75) + n * .012; p1 = c0 + (ex * np.cos(th + .3)[:, None] + ez * np.sin(th + .3)[:, None]) * (R + .016) + n * .010; G_ = p0[:, None] * ((1 - k) ** 2)[None, :, None] + p1[:, None] * (2 * k * (1 - k))[None, :, None] + p2[:, None] * (k ** 2)[None, :, None]; B.add(cards(H, G_, "medium", .011, rng, roll=.2, taper=.8, flat=n[None, None]))
    m = 40; i = rng.integers(4, 64, m); o = nrm(C[i] - c0 + rng.normal(0, .006, (m, 3)) + n * .005); tn = nrm(np.gradient(C, axis=0))[i]; G_ = C[i][:, None] + o[:, None] * (rad[i] * 1.02)[:, None, None] + o[:, None] * (.008 * rng.uniform(.2, 1.5, m)[:, None] * k ** 1.6)[..., None] + tn[:, None] * (rng.uniform(.010, .030, m)[:, None] * k)[..., None]; B.add(cards(H, G_, "fine", .0034, rng, roll=.8, taper=1.))


def tail(H, B, S, g, rng):
    """hair tied with a cord at the nape, the ends hanging free"""
    ga = H.gather; L = g.get("tail", .10); C = hang(H, ga, L, 16, [0, 0], .010); tan = nrm(np.gradient(C, axis=0)); cord(B, C[1], tan[1], .0105, rng, 0., 4, .0012); m = 46; k = np.linspace(0, 1, 16); _, nn = H.sdf(C); sd = nrm(np.cross(tan, nn)); a, b = rng.normal(0, .0055, m), rng.uniform(-.002, .010, m); G_ = C[None] + sd[None] * (a[:, None] * (.7 + 1.5 * k ** 1.3))[..., None] + nn[None] * (b[:, None] * (.6 + .7 * k))[..., None]; Q, e = resample(G_, 7, None); u = rng.uniform(.65, 1., m); Q, e = resample(np.stack([Q[i, 0] + (np.array([np.interp(np.linspace(0, u[i], 12), np.linspace(0, 1, 8), Q[i, :, j]) for j in range(3)]).T - Q[i, 0]) for i in range(m)]), 7, None, .6); B.add(cards(H, Q, "medium", .012, rng, roll=.5, taper=.7, vlen=e), None, np.linspace(0, 0, m))


def run(cid):
    S = dict(json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))[cid], id=cid); g = S.get("groom", {}); rng = np.random.default_rng(zlib.crc32(cid.encode()) + 5); H = Head(cid); o = {}
    for k, f in (("beard", beard), ("hair", hair), ("brows", brows), ("lashes", lashes)):
        if k in g or k in ("brows", "lashes"):
            r = f(H, S, g.get(k, {}), rng).out()
            if r: [o.__setitem__(f"{k}_{q}", v) for q, v in r.items()]; print("[groom]", cid, k, "tris", len(r["T"]))
    np.savez(K.CACHE + f"/out/{cid}_hair.npz", **o)
    if not os.environ.get("NOCOL"): colours(cid, S)


def colours(cid, S):
    g = S.get("groom", {}); AT.colour(cid, S, "hair"); old = S.get("age", 0) >= .8
    if "beard" in g: AT.colour(cid, S, "beard", g["beard"].get("color"), g["beard"].get("grey", S.get("grey", 0)))
    AT.colour(cid, S, "lashes", g.get("lashes", {}).get("color", [.62, .56, .48] if old else [x * .55 for x in S["hair"]]), .5 if old else 0); AT.colour(cid, S, "brows", g.get("brows", {}).get("color", [x * .88 for x in S["hair"]]), g.get("brows", {}).get("grey", S.get("grey", 0) * .8))

if __name__ == "__main__":
    for c in (K.IDS if sys.argv[1] == "all" else sys.argv[1].split(",")): run(c)

"""Step 6: groom one person: guides grown on the finished head, turned into layered cards. venv python groom.py id[,id] -> _cache/heads/out/<id>_hair.npz + colour maps.
Recipe keys in people.json -> "groom": {"beard": {...}, "hair": {...}, "brows": {...}, "lashes": {...}}"""
import json, sys, zlib
import numpy as np, common as K, geo as G, person as PP, atlas as AT, build as BD
CELLS = {k: (r, list(c)) for k, (r, c) in AT.KIND.items()}


class Head:
    def __init__(s, cid):
        D = np.load(K.CACHE + f"/out/{cid}.npz"); s.D = D; m = D["mat"] == 0; s.V, s.T, s.uv = D["V"], D["T"][m], D["uv"][m]; s.S = G.Surf(s.V, s.T); s.eyec = D["eyec"]
        # canonical position of every vertex (masks are written in that frame): base vertices are the MakeHuman reference, refined ones by nearest base vertex blend
        Sm, _, E, _ = G.catmull(PP.F, PP.N); C2 = np.asarray(Sm @ np.load(K.CACHE + "/reg/lps.npz")["X0"][0:0].reshape(-1, 3)) if False else None
        ref = canon_base(); C = np.asarray(Sm @ ref); N3 = len(C); used = np.unique(BDT(cid, D)); s.C = C[used] if len(used) == len(s.V) else None
        a = s.V[s.T]; s.area = np.linalg.norm(np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]), axis=1) / 2; s.top = s.V[:, 2].max()

    def roots(s, rng, dens_fn, n):
        """n roots distributed by dens_fn(canonical xyz)"""
        c = s.C[s.T].mean(1); w = np.maximum(dens_fn(c[:, 0], c[:, 1], c[:, 2]), 0) * s.area; w = w / w.sum(); u = (np.arange(n) + rng.random(n)) / n; t = np.searchsorted(np.cumsum(w), u).clip(0, len(w) - 1); b = rng.dirichlet((1, 1, 1), n)
        p = (s.V[s.T[t]] * b[..., None]).sum(1); q = (s.C[s.T[t]] * b[..., None]).sum(1); nn = (s.S.N[s.S.F[t]] * b[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True); d = np.maximum(dens_fn(q[:, 0], q[:, 1], q[:, 2]), 0); k = rng.random(n) < d / max(d.max(), 1e-6) * 3; return p[k], nn[k], q[k], d[k]


def canon_base():
    r = np.load(K.CACHE + "/reg/lps.npz"); A = np.zeros((PP.N, 3)); hv = r["hv"]; A[:] = PP.VM[:PP.N]; A[hv] = r["X"]; return A


def BDT(cid, D): return D["used"]


def nrm(a): return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


def grow(H, p, n, L, flow, seg, off, lift=.6, stiff=.75, grav=.0, wind=None, curl=0., hug=0., rng=None, sub=3):
    """p roots, n normals, L lengths; flow(P, t) -> wanted direction. Returns guides (n, seg + 1, 3)."""
    m = len(p); d = nrm(n * lift + flow(p, 0) * (1 - lift)); P = []; Q0 = p - n * .0006; x = p + d * 2e-4; st = L / (seg * sub); ph = rng.uniform(0, 6.3, (m, 2)); fr = rng.uniform(.8, 1.3, m)
    for i in range(seg * sub):
        t = (i + 1) / (seg * sub); w = flow(x, t) + np.array([0, 0, -1.]) * grav * t; w = w + (wind(x, t) if wind else 0); d = nrm(d * stiff + nrm(w) * (1 - stiff)); e = d
        if curl: a = nrm(np.cross(d, n)); b = np.cross(d, a); k = 2 * np.pi * fr * t * 1.0; e = nrm(d + curl * (a * np.sin(k + ph[:, 0])[:, None] + b * np.cos(k + ph[:, 1])[:, None]))
        x = x + e * st[:, None]; q, _, _, nn = H.S.closest(x, 10); h = ((x - q) * nn).sum(1); o = off * np.minimum(1, t * L / .014 + .08); x = x + nn * np.maximum(o - h, 0)[:, None]
        if hug: x = x - nn * (np.maximum(h - o * 1.6, 0) * hug)[:, None]
        P.append(x.copy())
    P = np.stack([Q0] + P, 1); k = np.array([.06, .24, .40, .24, .06]); E = np.concatenate([2 * P[:, :1] - P[:, 1:3][:, ::-1], P, 2 * P[:, -1:] - P[:, -3:-1][:, ::-1]], 1); P = sum(k[j] * E[:, j:E.shape[1] - 4 + j] for j in range(5)); return P[:, ::sub]


def cards(H, G_, kind, width, rng, roll=.35, taper=.75, cup=0., vmax=1.0, flat=1.0):
    """guides -> strips. Card normal follows the skull (flat) with some roll; cup > 0 adds a middle row, bent like a gutter."""
    m, k, _ = G_.shape; tan = np.gradient(G_, axis=1); tan = nrm(tan); q, _, _, nn = H.S.closest(G_.reshape(-1, 3), 8); nn = nn.reshape(m, k, 3); side = nrm(np.cross(tan, nn)); s0 = side[:, :1]; side = nrm(side * flat + s0 * (1 - flat) + 1e-6)
    a = rng.normal(0, roll, m)[:, None, None]; up = nrm(np.cross(side, tan)); side = nrm(side * np.cos(a) + up * np.sin(a)); w = np.broadcast_to(np.asarray(width), (m,))[:, None] * (1 - (1 - taper) * np.linspace(0, 1, k)[None]); cols = [-.5, 0, .5] if cup else [-.5, .5]; up = nrm(np.cross(side, tan))
    P = np.stack([G_ + side * (w * c)[..., None] + (up * (w * cup * (.25 - c * c))[..., None] if cup else 0) for c in cols], 2); r, cs = CELLS[kind]; c0 = rng.choice(cs, m); fl = rng.random(m) < .5
    u = np.stack([np.where(fl, c0 + 1 - (c + .5), c0 + (c + .5)) for c in cols], 1) / AT.NC; u = (u - (c0[:, None] + .5) / AT.NC) * .96 + (c0[:, None] + .5) / AT.NC; v = 1 - (r + np.linspace(.004, .985 * vmax, k)) / 2; nc = len(cols); idx = np.arange(m * k * nc).reshape(m, k, nc); T, U = [], []
    UV = np.stack([np.broadcast_to(u[:, None, :], (m, k, nc)), np.broadcast_to(v[None, :, None], (m, k, nc))], -1).reshape(-1, 2)
    for i in range(k - 1):
        for j in range(nc - 1): A, B, C, D = idx[:, i, j], idx[:, i, j + 1], idx[:, i + 1, j + 1], idx[:, i + 1, j]; T += [np.stack([A, B, C], 1), np.stack([A, C, D], 1)]
    # soft normals: hair is lit like the volume it forms, not like flat paper
    vn = nrm(nn[:, :, None] * .75 + up[:, :, None] * .35 * np.sign((up * nn).sum(-1))[:, :, None, None] + side[:, :, None] * np.array(cols)[None, None, :, None] * .9); return P.reshape(-1, 3), np.concatenate(T), UV, vn.reshape(-1, 3)


class Bag:
    def __init__(s): s.V, s.T, s.U, s.N, s.R, s.n = [], [], [], [], [], 0
    def add(s, c, root=None):
        V, T, U, N = c; s.V.append(V); s.T.append(T + s.n); s.U.append(U); s.N.append(N); s.n += len(V); s.R.append(np.zeros(len(V)) if root is None else np.repeat(root, len(V) // len(root)))
    def out(s): return dict(V=np.vstack(s.V).astype("f4"), T=np.vstack(s.T).astype("i4"), U=np.vstack(s.U).astype("f4"), N=np.vstack(s.N).astype("f4"), R=np.concatenate(s.R).astype("f4")) if s.V else None


def beard(H, S, g, rng):
    B = Bag(); L0, La = g.get("len", .05), g.get("sides", .5); must = g.get("must", 1.); full = g.get("full", 1.); curl = g.get("curl", .35); wx = g.get("wind", .25)
    def dens(x, y, z):
        m = MK.beard(x, y, z); sx = np.abs(x); chin = K.smooth(.050, .034, sx) * K.smooth(1.594, 1.588, z); mo = K.smooth(1.5925, 1.598, z) * K.smooth(.036, .028, sx) * (y < -.12); side = (1 - np.maximum(chin, mo)); patch = K.smooth(.030, .040, sx) * K.smooth(1.598, 1.592, z) * K.smooth(.052, .042, sx) * .30
        k = np.maximum(np.maximum(chin * full, mo * 1.7 * (must > 0)), side * g.get("cheek", .8) * (1 - patch)); return m * k * (1 if not g.get("only_must") else mo)
    def length(q):
        x, y, z = q.T; sx = np.abs(x); chin = K.smooth(.052, .020, sx) * K.smooth(1.590, 1.572, z); mo = K.smooth(1.592, 1.5975, z) * K.smooth(.036, .028, sx) * (y < -.12); low = K.smooth(1.535, 1.555, z); l = L0 * (La + (1 - La) * chin) * (.45 + .55 * low); l = np.where(mo > .5, np.minimum(.013 + .50 * L0 * must * K.smooth(.002, .024, sx), .062), l); up = K.smooth(1.598, 1.640, z) * K.smooth(.030, .05, sx) * (mo < .5); ed = MK.beard(x, y, z + .010) * .5 + MK.beard(x, y, z + .005) * .5; return l * (1 - .72 * up) * np.where(mo > .5, 1, .30 + .70 * ed)
    def flow(q0, must_only=False):
        if must_only: q0 = q0.copy()
        x, y, z = q0.T; sx = np.abs(x); rj = rng.normal(0, .0025, len(x)); mo = (K.smooth(1.592, 1.5975, z) * K.smooth(.036, .028, sx) * (y < -.12))[:, None]
        def f(P, t):
            out = np.stack([np.sign(P[:, 0]) * .25 * (1 - t), np.full(len(P), -.32 * (1 - t) + .02), np.full(len(P), -1.)], 1); m_ = np.stack([np.sign(x + rj) * (.80 - .45 * t) * np.clip((sx + .003) / .014, .30, 1), np.full(len(P), -.25), np.full(len(P), -.55 - .9 * t * K.smooth(.016, .03, sx))], 1); return nrm(out * (1 - mo) + m_ * mo)
        return f
    wv = np.array([wx, .10 * wx, .10 * wx]); wind = lambda P, t: (wv * (1 + .6 * np.sin(P[:, 2] * 45 + P[:, 0] * 60))[:, None]) * t
    n = int(g.get("cards", 620)); soft = lambda x, y, z: dens(x, y, z) * (.18 + .82 * MK.beard(x, y, z + .007)); p, nn, q, d = H.roots(rng, soft, int(n * 1.5)); l = length(q) * rng.uniform(.72, 1.12, len(p)); o = rng.random(len(p)); 
    edge = MK.beard(q[:, 0] - np.sign(q[:, 0]) * -.004, q[:, 1], q[:, 2] + .011) < rng.uniform(.25, .9, len(q)); edge &= q[:, 2] > 1.560; o = np.where(edge, 2., o)
    if edge.any():                                                       # the rim of the beard: single short hairs, never a clump
        ll = l[edge] * .62; ee = np.nonzero(edge)[0]; hh = rng.random(len(ee)) < .5
        for kind, s_ in (("tuft", ee[hh]), ("beardmed", ee[~hh])): B.add(cards(H, grow(H, p[s_], nn[s_], np.maximum(l[s_] * .55, .0065), flow(q[s_]), 3, .0014, .35, .6, grav=.3, curl=curl, rng=rng), kind, .0095, rng, roll=.4, taper=.8))
    for lay, kind, off, wd, lf, sel, lk in ((0, "beard", .0012, .0098, .28, o < .42, .82), (1, "beard", .0034, .0090, .5, (o >= .42) & (o < .72), 1.0), (2, "beardmed", .0056, .0085, .55, (o >= .72) & (o < .93), 1.08), (3, "beardwisp", .0065, .0090, .7, (o >= .93) & (o < 1.5), 1.25)):
        if not sel.any(): continue
        ll = l[sel] * lk; seg = (6, 6, 5, 4)[lay] if L0 > .05 else (5, 4, 4, 3)[lay]; G_ = grow(H, p[sel], nn[sel], ll, flow(q[sel]), seg, off, lf, .62, grav=.35, wind=wind, curl=curl * (1 + .5 * (lay == 3)), rng=rng); w = wd * np.clip(ll / .035, .45, 1.15) * (.7 + .3 * np.clip(d[sel], 0, 1)); B.add(cards(H, G_, kind, w, rng, roll=.35 + .2 * lay, taper=.55, vmax=np.clip(1.0, 0, 1)))
    if must > 0:                                                         # moustache: its own pass, so that the lip under the nose is properly covered
        mo = lambda x, y, z: MK.beard(x, y, z) * K.smooth(1.5925, 1.597, z) * K.smooth(.036, .029, np.abs(x)) * (y < -.12) + 1e-9; pm, nm, qm, _ = H.roots(rng, mo, int(g.get("must_cards", 210))); lm = length(qm) * rng.uniform(.75, 1.15, len(pm)); om = rng.random(len(pm))
        for kind, off, sel in (("beard", .0010, om < .5), ("beardmed", .0026, (om >= .5) & (om < .92)), ("beardwisp", .0040, om >= .92)): G_ = grow(H, pm[sel], nm[sel], lm[sel], flow(qm[sel]), 5, off, .30, .55, grav=.35, wind=wind, curl=curl * .5, rng=rng); B.add(cards(H, G_, kind, .0062, rng, roll=.3, taper=.6))
    # short dense hairs at the root, so that the edge of the beard thins out like a real one
    p, nn, q, d = H.roots(rng, lambda x, y, z: MK.beard(x, y, z) * (dens(x, y, z) > .02), int(n * .75)); l = np.clip(length(q) * .4, .0060, .011) * rng.uniform(.6, 1.1, len(p)); G_ = grow(H, p, nn, l, flow(q), 2, .0006, .45, .6, rng=rng); B.add(cards(H, G_, "tuft", .0085, rng, roll=.3, taper=.95)); return B


def scalp(H, S, g, rng):
    """styles: short (men's cropped or shaggy hair), back (drawn back to a knot or plait at the nape)"""
    B = Bag(); st = g.get("style", "short"); L0 = g.get("len", .06); n = int(g.get("cards", 700) * (1.45 if st == "short" else 1)); cw = np.array([.012, .02, 0]) ; top = H.top; wx = g.get("wind", .5); gather = np.array(g.get("gather", [0, .062, -.150])) + [0, 0, top]
    dens = lambda x, y, z: BD.hairline(x, y, z, S) * (g.get("side_only", 0) * K.smooth(1.752, 1.735, z) + 1 - g.get("side_only", 0)) * (1 + 3.2 * (1 - BD.hairline(x, y, z - .018, S)) * (y < -.05)) * (1 + 1.5 * K.smooth(-.01, .03, y) * K.smooth(1.745, 1.72, z) * (st == "short")) + 1e-9; cr = np.array([.008, .035, top])
    def short(P, t):
        r = P - cr; r[:, 2] *= .3; h = nrm(r) * K.smooth(.004, .060, np.linalg.norm(r[:, :2], axis=1))[:, None] + np.array([.12, -.55, 0]) * K.smooth(.075, .015, np.linalg.norm(r[:, :2], axis=1))[:, None]; fr = K.smooth(-.02, -.08, P[:, 1])[:, None]; d = h * .75 + np.array([.10, -.05, -.85]) * K.smooth(top - .03, top - .09, P[:, 2])[:, None] + fr * np.array(g.get("fringe", [.35, -.35, -.15])); s = np.sin(P[:, 0] * 60 + 1.3) * np.sin(P[:, 1] * 50) ; d[:, 0] += .30 * s; d[:, 1] += .18 * np.cos(P[:, 2] * 60); return nrm(d)
    def back(P, t):
        r = gather - P; d = nrm(r); mid = K.smooth(.026, .0, np.abs(P[:, 0]))[:, None] * K.smooth(-.02, -.09, P[:, 1])[:, None] * g.get("part", 0); d = d + mid * np.sign(P[:, :1] + 1e-6) * np.array([.9, .2, -.15]) + np.array([0, .25, .10]) * K.smooth(top - .10, top - .05, P[:, 2])[:, None]; return nrm(d)
    p, nn, q, d = H.roots(rng, dens, int(n * 1.35)); o = rng.random(len(p)); wind = lambda P, t: np.array([wx * .8, .12, wx * .25]) * t * (1 + .7 * np.sin(P[:, 1] * 120))[:, None]
    if st == "short":
        l = L0 * rng.uniform(.65, 1.2, len(p)) * (.58 + .42 * K.smooth(1.57, 1.66, q[:, 2])) * (.55 + .45 * np.clip(d, 0, 1))
        for lay, kind, off, wd, lf, sel, lk in ((0, "dense", .0026, .0110, .30, o < .45, .9), (1, "dense", .0070, .0105, .45, (o >= .45) & (o < .74), 1.), (2, "medium", .0110, .0095, .55, (o >= .74) & (o < .92), 1.1), (3, "wisp", .0140, .0095, .70, o >= .92, 1.35)):
            if not sel.any(): continue
            G_ = grow(H, p[sel], nn[sel], l[sel] * lk, short, 5 if L0 > .05 else 4, off, lf + g.get("lift", 0) * (lay > 0), .55, grav=.5, wind=wind if lay > 0 else None, curl=g.get("curl", .15), hug=.35 if lay < 2 else 0, rng=rng); B.add(cards(H, G_, kind, wd * np.clip(l[sel] / .03, .5, 1.1), rng, roll=.22 + .12 * lay, taper=.7), q[sel][:, 2])
    else:
        dist = np.linalg.norm(gather - p, axis=1); arc = dist * 1.28 + .012
        for lay, kind, off, wd, sel, k in ((0, "dense", .0032, .0135, o < .50, 1.), (1, "dense", .0072, .0125, (o >= .50) & (o < .80), 1.), (2, "medium", .0108, .0110, (o >= .80) & (o < .93), .97), (3, "wisp", .0085, .0100, o >= .93, .62)):
            if not sel.any(): continue
            edge = (1 - BD.hairline(*(q[sel] - [0, 0, .008]).T, S)) * (q[sel][:, 1] < -.03); wd = wd * (1 - .45 * edge); G_ = grow(H, p[sel], nn[sel], arc[sel] * k, back, 8, off, .30 if lay < 3 else .3, .55 if lay < 3 else .8, hug=.8 if lay < 3 else .15, wind=None if lay < 3 else wind, rng=rng); B.add(cards(H, G_, kind, wd, rng, roll=.10 + .06 * lay, taper=.55), q[sel][:, 2])
        # loose strands the wind has pulled out at temples and nape
        lo = lambda x, y, z: BD.hairline(x, y, z, S) * (1 - BD.hairline(x * 1.0, y, z - .009, S)) * (K.smooth(.03, .045, np.abs(x))) + 1e-9; p, nn, q, d = H.roots(rng, lo, int(g.get("loose", 46))); l = rng.uniform(.05, .15, len(p)); f = lambda P, t: nrm(np.stack([np.sign(P[:, 0]) * .35 + wx * t, .25 - .2 * t + 0 * P[:, 0], -.75 + .5 * wx * t + 0 * P[:, 0]], 1)); G_ = grow(H, p, nn, l, f, 7, .0045, .5, .72, curl=.35, rng=rng); B.add(cards(H, G_, "wisp", .008, rng, roll=.6, taper=.8), np.zeros(len(p)))
        if g.get("plait"): plait(H, B, gather, g, rng)
        if g.get("bun"): bun(H, B, gather, g, rng)
    # baby hair along the hairline
    ed = lambda x, y, z: BD.hairline(x, y, z, S) * (1 - BD.hairline(x, y, z - .007, S)) + 1e-9; p, nn, q, d = H.roots(rng, ed, int(n * .22)); l = rng.uniform(.010, .024, len(p)); G_ = grow(H, p, nn, l, short if st == "short" else back, 3, .0012, .30, .5, curl=.2, rng=rng); B.add(cards(H, G_, "tuft", .0065, rng, roll=.3, taper=.9), q[:, 2]); return B


_SPOT = []


def solid_uv(rng):
    """a texel deep inside an opaque strand: a closed core under strips shows depth, never daylight"""
    if not _SPOT:
        from scipy.ndimage import minimum_filter
        A = np.load(K.CACHE + "/atlas.npz")["A"]; a = np.clip(A[..., 0].astype("f4") * 1.25, 0, 1); H_, W_ = a.shape; m = minimum_filter(a[:H_ // 2, :W_ * 6 // 16], 7) > .97; y, x = np.nonzero(m); k = (y > H_ * .12) & (y < H_ * .36); y, x = y[k], x[k]; dp = A[y, x, 2]; o = np.argsort(dp)[:max(40, len(y) // 5)]; _SPOT.append(np.c_[(x[o] + .5) / W_, 1 - (y[o] + .5) / H_])
    return _SPOT[0][rng.integers(len(_SPOT[0]))]


def tube_cards(B, H, C, rad, rng, n=7, kind="wavy", rep=.09, seg_per=1, wmul=1.35, core=.84, sq=1.0):
    """a lock: a closed core with round strips laid over it, along a centre line C (k,3) with radius rad(k); the texture repeats every rep metres"""
    tan = nrm(np.gradient(C, axis=0)); a = np.cross(tan[0], [1., .2, 0]); a = a / np.linalg.norm(a); As = []
    for t_ in tan: a = a - t_ * (a @ t_); a = a / np.linalg.norm(a); As.append(a)
    a = np.array(As); b = np.cross(tan, a); k = len(C); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]; r_, cs = CELLS[kind]; ring = lambda th, r: C + (a * np.cos(th)[:, None] + b * np.sin(th)[:, None]) * r[:, None]
    if core:
        m = 7; P = np.stack([ring(np.full(k, 2 * np.pi * j / m), rad * core) for j in range(m)], 1); NN = nrm(P - C[:, None]); idx = np.arange(k * m).reshape(k, m); T = []
        for j in range(m): A_, B_, C_, D_ = idx[:-1, j], idx[:-1, (j + 1) % m], idx[1:, (j + 1) % m], idx[1:, j]; T += [np.stack([A_, B_, C_], 1), np.stack([A_, C_, D_], 1)]
        for e, o in ((0, 1), (k - 1, -1)): T.append(np.array([[idx[e, 0], idx[e, j + 1], idx[e, j]][::o] for j in range(1, m - 1)]))
        B.add((P.reshape(-1, 3), np.concatenate(T), np.broadcast_to(solid_uv(rng), (k * m, 2)).copy(), NN.reshape(-1, 3)))
    for j in range(n):
        th = 2 * np.pi * j / n + .55 * s / .03 * .35; hw = np.pi / n * wmul; rr = rad * (1 + .05 * rng.normal() + .03 * np.sin(s / .013 + j * 2)); Vs, N = [], []
        for c in (-1, 0, 1): x = ring(th + c * hw, rr * (1 - .03 * abs(c))); Vs.append(x); N.append(nrm(x - C))
        c0 = rng.choice(cs); v = 1 - (r_ + .03 + .52 * np.abs(((s / rep + rng.random()) % 2) - 1)) / 2; P = np.stack(Vs, 1); NN = np.stack(N, 1); uu = (c0 + .5 + np.array([-.46, 0, .46])) / AT.NC; UV = np.stack([np.broadcast_to(uu, (k, 3)), np.broadcast_to(v[:, None], (k, 3))], -1); idx = np.arange(k * 3).reshape(k, 3); T = []
        for q in (0, 1): A_, B_, C_, D_ = idx[:-1, q], idx[:-1, q + 1], idx[1:, q + 1], idx[1:, q]; T += [np.stack([A_, B_, C_], 1), np.stack([A_, C_, D_], 1)]
        B.add((P.reshape(-1, 3), np.concatenate(T), UV.reshape(-1, 2), NN.reshape(-1, 3)))


def path_down(H, start, L, k, fwd):
    """hangs from start over the back or the shoulder, lying on the body surface"""
    x = start.copy(); P = [x.copy()]; st = L / (k - 1); d = np.array([0, .25, -1.])
    for i in range(k - 1):
        w = np.array([fwd[0] * K.smooth(.0, .35, i / k), fwd[1] * K.smooth(.1, .5, i / k), -1.]); d = nrm(d * .6 + nrm(w) * .4); x = x + d * st; q, _, _, nn = H.B.closest(x[None], 12); h = ((x - q[0]) * nn[0]).sum(); x = x + nn[0] * max(.016 - h, 0) if np.linalg.norm(x - q[0]) < .05 else x; P.append(x.copy())
    return np.array(P)


def plait(H, B, g0, g, rng):
    L = g.get("plait_len", .42); C = path_down(H, g0 + [0, .004, .002], L, 96, g.get("over", [.55, -.30])); C = np.stack([np.convolve(np.pad(C[:, i], 4, mode="edge"), np.ones(9) / 9, "valid") for i in range(3)], 1); t = np.linspace(0, 1, len(C)); tan = nrm(np.gradient(C, axis=0)); q, _, _, nn = H.B.closest(C, 12); nn = nrm(nn - tan * (nn * tan).sum(1, keepdims=True)); sd = np.cross(tan, nn); R = .0125 * (1 - .45 * t) * K.smooth(1.02, .90, t) * (.62 + .38 * K.smooth(0, .07, t)) + .002; sp = K.smooth(0, .05, t); ph = 2 * np.pi * t * L / .052
    for j in range(3): a = ph + 2 * np.pi * j / 3; c = C + sd * (R * .92 * np.sin(a) * sp)[:, None] + nn * (R * .50 * np.sin(2 * a) * sp)[:, None]; tube_cards(B, H, c, R * .70, rng, n=5, kind="dense", rep=.10)
    e = C[-1]; m = 16; G_ = np.stack([e + (rng.normal(0, .3, 3) * .03 + np.array([0, -.01, -.075 * rng.uniform(.6, 1)])) * u for u in np.linspace(-.25, 1, 5)[None].repeat(m, 0).reshape(m, 5, 1)[0:m].reshape(-1)[:0]] or [0]) if False else np.stack([np.stack([e + np.array([rng.normal(0, .010), rng.normal(-.004, .006), -.07]) * u for u in np.linspace(-.3, 1, 5)]) for _ in range(m)]); B.add(cards(H, G_, "wavy", .009, rng, roll=1.2, taper=.6))
    m = 60; i = rng.integers(3, len(C) - 6, m); o = nrm(nn[i] * rng.uniform(-.2, 1, (m, 1)) + sd[i] * rng.uniform(-1, 1, (m, 1))); G_ = np.stack([C[i] + o * (R[i] * 1.15 + .006 * u ** 1.4 * rng.uniform(.3, 1.6, m))[:, None] + tan[i] * .032 * u for u in np.linspace(0, 1, 4)], 1); B.add(cards(H, G_, "wisp", .007, rng, roll=.8, taper=.8))


def bun(H, B, g0, g, rng):
    """a twisted rope wound two and a half times on itself, closed in the middle"""
    a = np.linspace(-.9, 2 * np.pi * 2.35, 72); u = np.clip(a / a.max(), 0, 1); r = .0195 * (1 - .86 * u ** 1.25); c0 = g0 + np.array([0, .006, .002]); C = np.stack([c0[0] + r * np.cos(a), c0[1] + .001 + .015 * u ** .8 + .002 * np.sin(a * 1.3), c0[2] + r * np.sin(a) * 1.08], 1); rad = np.interp(u, [0, .6, 1], [.0118, .0110, .0088]); tube_cards(B, H, C, rad, rng, n=7, kind="dense", rep=.10)
    m = 26; i = rng.integers(4, 60, m); o = nrm(C[i] - c0 + rng.normal(0, .006, (m, 3)) + [0, .004, 0]); tn = nrm(np.gradient(C, axis=0))[i]; G_ = np.stack([C[i] + o * (rad[i] * 1.05 + .006 * k ** 1.5 * rng.uniform(.3, 1.6, m))[:, None] + tn * .03 * k for k in np.linspace(0, 1, 4)], 1); B.add(cards(H, G_, "wisp", .006, rng, roll=.8, taper=.8))


def brows(H, S, g, rng):
    B = Bag(); L0 = g.get("len", .0095); n = g.get("cards", 120)
    for sd in (-1, 1):
        th = g.get("thick", 1.) * (1 + .08 * sd); lift = g.get("asym", .0006) * sd
        def dens(x, y, z):
            s = x * sd; c = BD.browline(s) + .0012 + lift + g.get("up", 0); w = .0052 * th * np.interp(s, [.008, .016, .04, .058], [.75, 1, .75, .22]); return (np.exp(-((z - c) / w) ** 4) * K.smooth(.007, .013, s) * K.smooth(.062, .050, s) * (y < -.09)) + 1e-9
        p, nn, q, d = H.roots(rng, dens, int(n * 1.6)); s = q[:, 0] * sd; l = L0 * rng.uniform(.65, 1.15, len(p)) * np.interp(s, [.01, .03, .058], [.85, 1.1, .75]); wild = rng.random(len(p)) < g.get("wild", .12); l = np.where(wild, l * rng.uniform(1.3, 1.9, len(p)), l)
        a = np.interp(s, [.008, .015, .028, .05], [1.25, .80, .25, -.35]) + rng.normal(0, .22, len(p)) - .5 * np.clip((q[:, 2] - BD.browline(s) - .0012) / .004, -.6, 1) * (s > .015); a = np.where(s < .013, np.minimum(a, 1.2), a); D = np.stack([np.cos(a) * sd, .10 + 0 * a, np.sin(a)], 1); G_ = grow(H, p, nn, l, lambda P, t: D - np.array([0, 0, .35]) * t * wild[:, None], 3, .0007, .30, .55, curl=.10, rng=rng); B.add(cards(H, G_, "brow", .0026, rng, roll=.35, taper=.8))
    return B


def lashes(H, S, g, rng):
    B = Bag(); D = H.D; P = D["P"]
    for i, sd in enumerate((1, -1)):
        rim = P[D[f"rim{i}"]]; up = D[f"up{i}"]; c = H.eyec[i]
        for u, n, L0, ang in ((True, g.get("up", 62), g.get("len", .0085), .5), (False, g.get("low", 40), g.get("len", .0085) * .62, -.5)):
            q = rim[up == u]; q = q[np.argsort(q[:, 0])]; s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]; t = np.sort(rng.uniform(.06, .97, n)); t = t if sd > 0 else 1 - t; x = np.stack([np.interp(t * s[-1], s, q[:, k]) for k in range(3)], 1); o = nrm(x - c); f = (x[:, 0] - c[0]) * sd / .014; zz = 1 if u else -1; x = x + o * .0003; l = (L0 + .0012) * rng.uniform(.7, 1.1, n) * np.interp(f, [-1, 0, .7, 1], [.55, .95, 1.1, .85]); zz = 1 if u else -1
            d0 = nrm(o * 1.0 + np.array([0, -.35, -.02 * zz]) + np.c_[sd * f * .55 + rng.normal(0, .12, n), 0 * f, rng.normal(0, .10, n)]); d1 = nrm(d0 * .75 + np.array([0, -.25, .80 * zz])); k = np.linspace(0, 1, 4)[None, :, None]; G_ = x[:, None] + (d0[:, None] * (k - .5 * k ** 2) + d1[:, None] * .5 * k ** 2) * l[:, None, None]; r, cs = CELLS["lash"]; tan = nrm(np.gradient(G_, axis=1)); side = nrm(np.cross(tan, np.array([0, 0, 1.]))); w = .0017
            Pp = np.stack([G_ - side * w / 2, G_ + side * w / 2], 2); m = n; idx = np.arange(m * 8).reshape(m, 4, 2); c0 = rng.choice(cs, m); uu = np.stack([(c0 + .03) / AT.NC, (c0 + .97) / AT.NC], 1); v = 1 - (r + np.linspace(.01, .98, 4)) / 2; UV = np.stack([np.broadcast_to(uu[:, None], (m, 4, 2)), np.broadcast_to(v[None, :, None], (m, 4, 2))], -1); T = []
            for j in range(3): A_, B_, C_, D_ = idx[:, j, 0], idx[:, j, 1], idx[:, j + 1, 1], idx[:, j + 1, 0]; T += [np.stack([A_, B_, C_], 1), np.stack([A_, C_, D_], 1)]
            N = np.broadcast_to(o[:, None, None], Pp.shape); B.add((Pp.reshape(-1, 3), np.concatenate(T), UV.reshape(-1, 2), N.reshape(-1, 3)))
    return B


class MK:
    @staticmethod
    def beard(x, y, z):
        class M: pass
        M.Pf = np.stack([x, y, z], -1)[None]; return BD.beardmask(M)[0]


def run(cid):
    S = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))[cid]; g = S.get("groom", {}); rng = np.random.default_rng(zlib.crc32(cid.encode()) + 5); H = Head(cid); b = PP.F[PP.ISL != 2]; H.B = G.Surf(H.D["P"], G.tri(b)); o = {}
    for k, f in (("beard", beard), ("hair", scalp), ("brows", brows), ("lashes", lashes)):
        if k in g or k in ("brows", "lashes"):
            r = f(H, S, g.get(k, {}), rng).out()
            if r:
                for q, v in r.items(): o[f"{k}_{q}"] = v
                print("[groom]", cid, k, "tris", len(r["T"]))
    # headgear line: cards rooted above it are under_cap
    np.savez_compressed(K.CACHE + f"/out/{cid}_hair.npz", **o); AT.colour(cid, S, "hair")
    if "beard" in g: AT.colour(cid, S, "beard", g["beard"].get("color"), g["beard"].get("grey", S.get("grey", 0)))
    AT.colour(cid, S, "lashes", [x * .42 for x in S["hair"]] if S.get("age", 0) < .8 else [.30, .26, .22], 0); AT.colour(cid, S, "brows", g.get("brows", {}).get("color", [x * .82 for x in S["hair"]]), g.get("brows", {}).get("grey", S.get("grey", 0) * .8))


if __name__ == "__main__":
    for c in sys.argv[1].split(","): run(c)

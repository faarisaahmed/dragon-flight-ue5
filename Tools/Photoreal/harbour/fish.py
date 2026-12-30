"""Stockfish: cod beheaded, gutted and dried in the wind, hung in pairs by the tail. Shape after photographs of the thing (Data/Photoreal/_refs/harbour/torrfisk.jpg): a flat grey-skinned tail
strap over the pole, a stiff narrow body folded lengthwise along the back, the belly open, a wide torn collar whose flaps dried into horns."""
import numpy as np

import hb as H
from hb import Geo, HEMP, NZ, Z3, norm, smooth, st

MAT = "HB_StockFish"
_C = {}


def fish(i, low=False):
    """Local frame: hangs down -Z from z = 0 (where it is tied), X across the strap, +Y the outer (skin) side. A strap of .11 runs on above z = 0. -> P, F, uv, colour"""
    if (i, low) in _C:
        return _C[(i, low)]
    r = np.random.default_rng(900 + i); L = r.uniform(.44, .60); top = .11; ns, nt = (15, 30) if low else (27, 56); s = np.linspace(-1, 1, ns); t = np.linspace(-top / L, 1, nt)
    S, T = np.meshgrid(s, t, indexing="ij"); z = T * L; f = np.clip(T, 0, 1); sd = r.random() * 60
    W = np.interp(T, [-.25, -.02, .12, .40, .62, .82, 1.0], np.array([.044, .040, .050, .078, .100, .150, .205]) * r.uniform(.85, 1.15))                                   # width of the opened skin
    fold = np.interp(T, [-.25, 0, .15, .45, .75, 1.0], [.10, .25, 1.0, 2.05, 1.75, r.uniform(.5, 1.0)]) * r.uniform(.85, 1.15)                                         # how far it is folded together, radians each side
    asym = r.normal(0, .18); th = fold * (S + asym * f); a = W / 2 / np.maximum(fold, .05)                                                                          # a gutter: arc of radius a, back outward
    X, Y = a * np.sin(th), a * (np.cos(th) - 1); X = X - X[ns // 2] * 1.0; Y = Y - Y.mean(0) * 1.0
    cr = NZ(np.stack([S * 4.2 + sd, T * 1.1, 0 * S], -1), 1.0, 2); cr2 = NZ(np.stack([S * 11 + sd, T * 2.2 + 9, 0 * S], -1), 1.0, 1); am = smooth(T, .05, .4)                      # it shrank round its bones: folds along the fish
    n_ = np.stack([np.sin(th), np.cos(th)], -1); q = (.0095 * cr * W / .1 + .0018 * cr2) * am; X, Y = X + n_[..., 0] * q, Y + n_[..., 1] * q
    # the collar: horns and tears
    ph = np.sort(r.uniform(-1, 1, 5)) * .35 + np.linspace(-.92, .92, 5) * .75; ho = np.zeros(ns); fl = np.zeros(ns)
    for p_ in ph:
        h_, w_ = r.uniform(.03, .125), r.uniform(.09, .20); k = np.clip(1 - np.abs(s - p_) / w_, 0, 1); ho += h_ * k ** 1.4; fl += r.normal(.6, 1.0) * k * h_ * .6
    ho += .010 * NZ(np.stack([s * 9 + sd, 0 * s, 0 * s], -1), 1.0, 2) - .025 * (np.abs(s) > .8); e = smooth(T, .72, 1.0)
    z = z + (ho[:, None] - .02) * e ** 1.3; out = n_ * (fl[:, None] * e ** 2)[..., None]; X, Y = X + out[..., 0], Y + out[..., 1]
    X = X + X * .25 * e ** 2; bow, tw = r.normal(0, .022), 0
    X, Y = X + bow * np.sin(f * 2.6) + .008 * np.sin(f * 7 + sd), Y + r.normal(.004, .014) * np.sin(f * 3.0)
    P = np.stack([X, Y, -z], -1); N = st.vnormals(P.reshape(-1, 3), st.grid_tris(ns, nt)).reshape(ns, nt, 3)
    if (N[ns // 2, nt // 2] @ [0, 1, 0]) < 0:
        N = -N
    tk = (.0060 + .0160 * np.exp(-(S / .42) ** 2) * smooth(T, -.15, .2)) * (1 - .55 * e) * (1 - .55 * np.abs(S) ** 6) + .0010; tk = np.where(T < 0, .0042, tk)
    A, B_ = P + N * (tk * .5)[..., None], P - N * (tk * .5)[..., None]                                      # skin, flesh
    # a torn fin: thin rays along the back edge
    mot = NZ(np.stack([S * 3 + sd, T * 5, 0 * S + 3], -1), 1.0, 3); ca = np.clip(.88 + .16 * mot - .28 * smooth(T, .16, -.05), .4, 1.1); cb = np.clip(.92 + .12 * mot - .22 * np.exp(-(S / .10) ** 2) * smooth(T, .15, .4), .4, 1.1)
    u = (S + 1) / 2; v = (T + top / L) / (1 + top / L); uv = np.stack([.02 + .45 * u, 1 - v], -1); uw = np.stack([.98 - .45 * u, 1 - v], -1)
    g = Geo(); st.sheet(g, MAT, A, uv, ca[..., None] * np.ones(3), out=N); st.sheet(g, MAT, B_, uw, cb[..., None] * np.ones(3), out=-N)
    ii = np.concatenate([np.arange(ns), np.full(nt - 1, ns - 1), np.arange(ns - 2, -1, -1), np.zeros(nt - 1, int)]); jj = np.concatenate([np.zeros(ns, int), np.arange(1, nt), np.full(ns - 1, nt - 1), np.arange(nt - 2, -1, -1)])
    E = np.stack([A[ii, jj], B_[ii, jj]], 1); st.sheet(g, MAT, E, np.stack([uw[ii, jj], uw[ii, jj] + [.012, 0]], 1), cb[ii, jj][:, None, None] * np.ones((1, 2, 3)) * .9, out=np.repeat((E.mean(1) - np.array([0, P[..., 1].mean(), 0]) - E.mean(1) * [0, 0, 1] + Z3 * 0)[:, None], 2, 1))
    if not low:                                                                   # bone stubs and fin rays that stick out of the torn edge
        m = 9; k = r.integers(0, ns, m); b0 = P[k, -2]; d = norm(np.stack([X[k, -1] * 4, Y[k, -1] * 4, -.25 - .5 * r.random(m)], 1) + r.normal(0, .35, (m, 3))); H.bars(g, MAT, b0, b0 + d * r.uniform(.02, .055, (m, 1)), .0011, 4, segs=2, sag=np.full(m, .004), col=np.array([1, .95, .85]))
    _C[(i, low)] = g
    return g


def hang(g, rng, a, b, r, step=(.085, .14), s=(.95, 1.25), dens=.96, low=False, kinds=14):
    """pairs over the pole a-b (radius r): the straps bent over it, tied together with twine just below"""
    a, b = np.asarray(a, float), np.asarray(b, float); ax = norm(b - a); L = np.linalg.norm(b - a); q = norm(np.cross(ax, Z3)); up = np.cross(q, ax); x = .05; bunch = rng.random() * 9
    while x < L - .04:
        if rng.random() < dens:
            c0 = a + ax * x; R_ = r + .0045; tie = r + .028; tone = np.array([1, rng.uniform(.95, 1.0), rng.uniform(.84, .98)]) * rng.uniform(.52, 1.0) ** .8
            for sd in (1, -1):
                k = fish(int(rng.integers(kinds)), low); sc = rng.uniform(*s); yaw = rng.normal(0, 1.1) if rng.random() < .75 else rng.uniform(-3, 3); lean = rng.normal(.02, .06); sl = rng.normal(0, .06); ln = rng.uniform(.93, 1.07)
                for m, ps in k.p.items():
                    for P, N_, uv, c, F, _ in ps:
                        P = P.astype(float) * sc * [1, 1, ln]; h = P[:, 2] + tie * 0; w = smooth(-h, .015, .15) * yaw; ca, sa = np.cos(w), np.sin(w); X, Y = P[:, 0] * ca - P[:, 1] * sa, P[:, 0] * sa + P[:, 1] * ca; n = N_.astype(float); nx, ny = n[:, 0] * ca - n[:, 1] * sa, n[:, 0] * sa + n[:, 1] * ca
                        h = h - tie; d = Y + np.interp(-h, [0, r * .6, tie, tie + .05, tie + .20, 1], [R_, R_, .0045, .012, .026, .036]) * 1.0 + np.maximum(-h - tie, 0) * lean        # pulled in under the pole, then free
                        ang = np.maximum(h, 0) / R_; D = np.where(h > 0, d * np.cos(ang), d); hh = np.where(h > 0, d * np.sin(ang), h); nz = np.where(h > 0, ny * np.sin(ang) + n[:, 2] * np.cos(ang), n[:, 2]); nd = np.where(h > 0, ny * np.cos(ang) - n[:, 2] * np.sin(ang), ny)
                        over = np.where(h > 0, .0042 * (sd > 0), 0); D, hh = D + over * np.cos(ang), hh + over * np.sin(ang)                                                # one strap lies on the other
                        W_ = c0 + ax * (X + np.maximum(-h - tie, 0) * sl)[:, None] + q * (sd * D)[:, None] + up * hh[:, None]; NN = ax * nx[:, None] + q * (sd * nd)[:, None] + up * nz[:, None]
                        g.add(m, W_, F[:, ::-1] if sd > 0 else F, uv, np.clip(c * tone, 0, 1), NN)
            t = np.linspace(0, 2 * np.pi * 3.2, 46); wv = .024 * np.mean(s); st.rope(g, c0 + ax * (np.cos(t) * wv)[:, None] + q * (np.sin(t) * (.0125 + .002 * np.sin(t * 2.7)))[:, None] - up * (tie + .007 * (t / t[-1] - .5) * 2.0)[:, None], .0032, HEMP, 5, np.array([.66, .56, .42]) * rng.uniform(.7, 1.1))
            e = c0 + ax * wv - up * tie; H.bars(g, HEMP, [e, e], [e + ax * .01 - Z3 * .05 + q * .02, e + ax * .03 - Z3 * .035 - q * .01], .0015, 4, segs=3, sag=[.006, .008], col=(.62, .53, .40))
        x += rng.uniform(*step) * (1 + .5 * np.clip(NZ(np.array([[x * 1.6 + bunch, 0, 0]]), 1.0, 1)[0], -.6, 1.2))

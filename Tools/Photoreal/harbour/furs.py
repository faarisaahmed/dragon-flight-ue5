"""Wool and coat hair: a skin with the locks laid on it as masked cards (HB_HairCards), over a mat of the same locks (HB_WoolMat, HB_CoatMat)."""
import numpy as np

import hb as H

st = H.st
norm, NZ, smooth = H.norm, H.NZ, H.smooth
CARD, WOOL, COAT = "HB_HairCards", "HB_WoolMat", "HB_CoatMat"


def cards(g, rng, P, N, D, L, W, rows=(1, 2, 3), lift=.45, droop=.8, col=(1, 1, 1), segs=3, soft=.75, thin=False, mat=None, roll=.35):
    """locks rooted at P on a surface with normal N, lying along D (any vectors, flattened to the surface). rows: 0 straight, 1 wavy, 2 single locks, 3 double locks.
    lift: how steeply they leave the skin; droop: how far they bend back to it; soft: share of the skin's own normal in the shading."""
    P, N = np.asarray(P, float), norm(np.asarray(N, float)); n = len(P)
    D = np.asarray(D, float); D = norm(D - N * (D * N).sum(1, keepdims=True)); S = np.cross(D, N)
    L, W, lift = (np.broadcast_to(np.asarray(a, float), n) for a in (L, W, lift))
    t = np.linspace(0, 1, segs + 1); a0 = np.arcsin(np.clip(lift, 0, .98))
    x = np.zeros((n, segs + 1)); z = np.zeros((n, segs + 1)); an = np.zeros((n, segs + 1))
    for i in range(segs):
        a = a0 * (1 - droop * (i + .5) / segs); an[:, i] = a
        x[:, i + 1] = x[:, i] + np.cos(a) / segs; z[:, i + 1] = z[:, i] + np.sin(a) / segs
    an[:, -1] = a0 * (1 - droop)
    C = P[:, None] + D[:, None] * (x * L[:, None])[..., None] + N[:, None] * (z * L[:, None] - .0015)[..., None]
    w = W[:, None, None] * .5 * np.array([-1, 1])[None, None]
    ro = rng.normal(0, roll, n)[:, None]; S2 = S * np.cos(ro) + N * np.sin(ro)          # hair lying close (roll small) never shows the back of a card: that comes out black
    V = C[:, :, None] + S2[:, None, None] * w[..., None]
    k = rng.integers(0, 7 if not thin else 8, n); r = rng.choice(rows, n); fl = rng.random(n) < .5
    u = np.stack([np.where(fl, k + .97, k + .03), np.where(fl, k + .03, k + .97)], 1) / 8
    v0, v1 = 1 - (r + 1 - .004) / 4, 1 - (r + .02) / 4
    UV = np.stack([np.broadcast_to(u[:, None], (n, segs + 1, 2)), np.broadcast_to((v0[:, None] + (v1 - v0)[:, None] * t)[..., None], (n, segs + 1, 2))], -1)
    fN = norm(N[:, None] * np.cos(an)[..., None] - D[:, None] * np.sin(an)[..., None])
    nn = norm(fN * (1 - soft) + N[:, None] * soft)
    i = np.arange(n)[:, None, None] * (segs + 1) * 2 + (np.arange(segs) * 2)[None, :, None]
    T = np.concatenate([i + np.array([0, 1, 3]), i + np.array([0, 3, 2])], 1).reshape(-1, 3)
    c = np.asarray(col, float); c = np.broadcast_to(c, (n, 3))[:, None, None] * np.ones((1, segs + 1, 2, 1))
    a = V.reshape(-1, 3)
    f = np.cross(a[T[0, 1]] - a[T[0, 0]], a[T[0, 2]] - a[T[0, 0]]) @ N[0]
    g.add(mat or CARD, a, T if f > 0 else T[:, ::-1], UV.reshape(-1, 2), np.clip(c, 0, 1).reshape(-1, 3), np.repeat(nn, 2, 1).reshape(-1, 3))


def on(P, rng, n, keep=None):
    """n random places on a grid sheet P (i, j, 3): position, normal, grid coordinates (0..1, 0..1), tangents along i and j"""
    a, b = P.shape[:2]; A = np.linalg.norm(np.cross(P[1:, :-1] - P[:-1, :-1], P[:-1, 1:] - P[:-1, :-1]), axis=-1)
    if keep is not None:
        A = A * keep[:-1, :-1]
    c = np.cumsum(A.ravel()); k = np.searchsorted(c, rng.random(n) * c[-1]).clip(0, A.size - 1); i, j = k // (b - 1), k % (b - 1); f = rng.random((n, 2))
    q = lambda M: ((M[i, j] * (1 - f[:, :1]) + M[i + 1, j] * f[:, :1]) * (1 - f[:, 1:]) + (M[i, j + 1] * (1 - f[:, :1]) + M[i + 1, j + 1] * f[:, :1]) * f[:, 1:])  # noqa: E731
    ti, tj = np.gradient(P, axis=0), np.gradient(P, axis=1)
    return q(P), norm(q(np.cross(ti, tj))), np.stack([(i + f[:, 0]) / (a - 1), (j + f[:, 1]) / (b - 1)], 1), norm(q(ti)), norm(q(tj))


def pelt_outline(v, wob=0.0):
    """sheepskin: neck, four shanks, waisted flanks, a tail end; radius over angle"""
    r = .90 - .10 * np.cos(2 * v) ** 2 + .05 * np.cos(4 * v)
    for a, h, w in ((.62, .24, .13), (-.62, .24, .13), (2.42, .20, .12), (-2.42, .20, .12), (np.pi, .17, .26), (0, .07, .16)):
        d = np.angle(np.exp(1j * (v - a))); r = r + h * np.exp(-(d / w) ** 2)
    return r * (1 + .025 * np.sin(5 * v + wob) + .015 * np.sin(11 * v + 2 * wob))


def pelt(g, rng, place, L=1.1, W=.75, col=(1, .95, .85), wool=.045, h=.022, n=2600, dirt=.35, wash=0.0, rows=(1, 2, 3), under=True, skin=(.66, .58, .47), comb=None):
    """A sheepskin in its own flat frame (x along the back, y across), carried onto a surface by place(x, y, height) -> point.
    Wool in locks that fall away from the backbone; thinner on the belly edge, dirty at the ends."""
    ph = rng.random() * 6
    u, v = np.meshgrid(np.linspace(0, 1, 30), np.linspace(0, 2 * np.pi, 97), indexing="ij")
    r = pelt_outline(v, ph)
    x, y = np.cos(v) * r * u * L / 2, np.sin(v) * r * u * W / 2
    q = np.stack([x, y, 0 * x + ph], -1)
    puff = h * (1 - u ** 4) * (1 + .45 * NZ(q * 7, 1.0, 2)) + .006 * NZ(q * 22, 1.0, 2) * (1 - u ** 8)
    P = place(x, y, puff + .004); P[:, -1] = P[:, 0]
    tone = lambda X, Y, U: (np.asarray(col) * (1 + .10 * NZ(np.stack([X * 5, Y * 5, 0 * X + ph], -1), 1.0, 3))[..., None]  # noqa: E731
                            * (1 - dirt * np.clip(smooth(U, .55, 1.02) * .8 + .5 * NZ(np.stack([X * 3, Y * 3, 0 * X + 9 + ph], -1), 1.0, 3), 0, 1)[..., None] * np.array([.55, .68, .85])))
    c = tone(x, y, u) * (.72 - .25 * smooth(u, .85, 1))[..., None]
    n0 = norm(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)) + 1e-12)
    top = place(x[8:9, :1], y[8:9, :1], np.array([[.05]])) - place(x[8:9, :1], y[8:9, :1], np.array([[0.0]])); s = np.sign((n0[8, 0] * top[0, 0]).sum()) or 1
    st.sheet(g, WOOL, P, np.stack([y, x], -1) / .30, np.clip(c, 0, 1), out=n0 * s)
    if under:
        Q = place(x * .985, y * .985, 0 * x); Q[:, -1] = Q[:, 0]
        st.sheet(g, "HB_Skin", Q, np.stack([x, y], -1), np.array(skin) * (1 + .12 * NZ(q * 6, 1.0, 3))[..., None], out=-n0 * s)
    p, N, uv, ti, tj = on(P, rng, n); N = N * s
    a = uv[:, 1] * 2 * np.pi; rr = uv[:, 0] * np.interp(a, v[0], r[0]); X, Y = np.cos(a) * rr * L / 2, np.sin(a) * rr * W / 2
    e = 1e-3; f = lambda X_, Y_: place(X_[:, None], Y_[:, None], np.full((n, 1), .004))[:, 0]  # noqa: E731
    p0 = f(X, Y); ex, ey = norm(f(X + e, Y) - p0), norm(f(X, Y + e) - p0)
    if comb is None:
        sw = 1.5 * NZ(np.column_stack([X * 4, Y * 4, 0 * X + ph]), 1.0, 2) + 1.2 * NZ(np.column_stack([X * 13, Y * 13, 0 * X + ph]), 1.0, 1)
        an = np.arctan2(Y * 2.2, X * .9 - .25 * L) + sw
        D = ex * np.cos(an)[:, None] + ey * np.sin(an)[:, None]
    else:
        D = np.asarray(comb, float) + rng.normal(0, .35, (n, 3))
    k = wool * rng.uniform(.70, 1.30, n) * (1 - .30 * smooth(uv[:, 0], .8, 1))
    cards(g, rng, p, N, D, k, k * rng.uniform(.55, .85, n), rows, lift=rng.uniform(.25, .75, n), droop=rng.uniform(.5, 1.3), col=np.clip(tone(X, Y, uv[:, 0]) * rng.uniform(.86, 1.12, (n, 1)), 0, 1))


def coat(g, rng, P, col, n, L=.045, W=.030, lay=None, s=1, lift=(.02, .10), soft=.90, dens=None, uv=None, mat=None, cmat=None, rows=(0,), tile=.30, base=None, clear=.0025):
    """short straight hair on a grid sheet P: the photographed-looking mat underneath (uv in metres, hair lying toward -v), cards on top of it.
    col: (i, j, 3) or one colour; lay(p, N) -> direction"""
    c = np.asarray(col, float); a, b = P.shape[:2]
    if uv is not None:
        N0 = norm(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)) + 1e-12) * s
        st.sheet(g, mat or COAT, P + N0 * .0022, np.asarray(uv, float) / tile, np.clip(np.broadcast_to(c if base is None else base, P.shape) * .92, 0, 1), out=N0)
    p, N, q, ti, tj = on(P, rng, n, dens); N = N * s
    if c.ndim == 3:
        c = c[(q[:, 0] * (a - 1)).round().astype(int), (q[:, 1] * (b - 1)).round().astype(int)]
    c = np.clip(np.broadcast_to(c, (n, 3)) * rng.uniform(.93, 1.06, (n, 1)), 0, 1)
    D = norm(lay(p, N)) + rng.normal(0, .13, (n, 3))
    k = L * rng.uniform(.7, 1.3, n)
    cards(g, rng, p + N * .002, N, D, k, W * rng.uniform(.7, 1.3, n), rows, lift=rng.uniform(*lift, n), droop=1.0, col=c, segs=2 if cmat is None else 3, soft=soft, mat=cmat, roll=.07)
    from scipy.spatial import cKDTree                                            # no hair through the skin: what would lie behind the sheet is laid on it
    e = g.p[cmat or CARD][-1]; q = np.asarray(e[0], float); S_ = norm(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)) + 1e-12).reshape(-1, 3) * s; d_, i = cKDTree(P.reshape(-1, 3)).query(q); h = ((q - P.reshape(-1, 3)[i]) * S_[i]).sum(1)
    q = q + S_[i] * np.where(d_ < .05, np.maximum(clear - h, 0), 0)[:, None]; g.p[cmat or CARD][-1] = (q.astype("f4"),) + tuple(e[1:])

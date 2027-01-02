"""Hanging locks and long outer hair (numba, no Blender): strips that leave the body, fall under their own weight, draw together in staples and end free,
so that they break the outline. coat.cards() keeps every hair on the skin; this is the layer above it."""
import math, numpy as np
from numba import njit, prange
from scipy.spatial import cKDTree
import coat
from coat import _sd
from sd import nrm


@njit(parallel=True, fastmath=True, cache=True)
def _hang(D, lo, h, P, N, T, L, lift, grav, lay, seg, wa, wn, wp, K, zmin, far, hmax):
    n = len(P); Q = np.zeros((n, K + 1, 3)); M = np.zeros((n, K + 1, 3))
    for i in prange(n):
        x, y, z = P[i] - N[i] * .001; nx, ny, nz = N[i]; c, s = math.cos(lift[i]), math.sin(lift[i]); dx, dy, dz = T[i, 0] * c + nx * s, T[i, 1] * c + ny * s, T[i, 2] * c + nz * s; Q[i, 0] = (x, y, z); M[i, 0] = N[i]; sub = 3; st = L[i] / (seg[i] * sub)
        for j in range(1, K + 1):
            if j > seg[i]: Q[i, j] = Q[i, j - 1]; M[i, j] = M[i, j - 1]; continue
            for q in range(sub):
                u = (j - 1 + (q + .5) / sub) / seg[i]; dz -= grav[i] / (seg[i] * sub); g = 1 / math.sqrt(dx * dx + dy * dy + dz * dz + 1e-12); dx *= g; dy *= g; dz *= g
                bx = ny * dz - nz * dy; by = nz * dx - nx * dz; bz = nx * dy - ny * dx; k = wa[i] * (.35 + 1.3 * u) * math.cos(wp[i] + 6.283 * wn[i] * u); ex, ey, ez = dx + bx * k, dy + by * k, dz + bz * k; g = st / math.sqrt(ex * ex + ey * ey + ez * ez + 1e-12); x += ex * g; y += ey * g; z += ez * g
                e = h * .8; d = _sd(D, lo, h, x, y, z)
                if d < far:
                    gx = _sd(D, lo, h, x + e, y, z) - _sd(D, lo, h, x - e, y, z); gy = _sd(D, lo, h, x, y + e, z) - _sd(D, lo, h, x, y - e, z); gz = _sd(D, lo, h, x, y, z + e) - _sd(D, lo, h, x, y, z - e); g = math.sqrt(gx * gx + gy * gy + gz * gz)
                    if g > e * .3:
                        gx /= g; gy /= g; gz /= g; w = lay[i] * min(1., u / .35)
                        if d < w: x += gx * (w - d); y += gy * (w - d); z += gz * (w - d)
                        k = dx * gx + dy * gy + dz * gz
                        if d < w * 1.15 and k < 0: dx -= gx * k; dy -= gy * k; dz -= gz * k
                        w = lay[i] + hmax[i] * (.3 + .7 * u)        # combed coats do not stand off further than this
                        if d > w: k = .6 * (d - w); x -= gx * k; y -= gy * k; z -= gz * k; k = dx * gx + dy * gy + dz * gz; k = max(k, 0.) * .7; dx -= gx * k; dy -= gy * k; dz -= gz * k
                        nx = nx * .5 + gx * .5; ny = ny * .5 + gy * .5; nz = nz * .5 + gz * .5; g = 1 / math.sqrt(nx * nx + ny * ny + nz * nz + 1e-12); nx *= g; ny *= g; nz *= g
                if z < zmin: z = zmin + .2 * (zmin - z) * 0; dz = max(dz, 0.) + .02
            Q[i, j] = (x, y, z); M[i, j] = (nx, ny, nz)
    return Q, M


def locks(fd, P, N, T, L, W, lift, grav, lay, rng, row, nrow, cols, seg=5, across=3, clump=.05, gather=.55, wild=16., wave=.25, waves=1.6, bow=.22, twist=25., zmin=-9., hmax=9., root=1., tip=.8, sparse=1, fly=.10, round_=.35, nbody=.8, tone=0, colpick=None, geo=0., mound=0., deep=None):
    """P, N roots; T lie; L, W metres; lift degrees; grav: how soon it falls; lay: height of its bed over the skin (metres); hmax: how far beyond its bed it may stand off. clump: spacing of the staples' centres; gather: how far tips close in on them; wild: degrees by which staples differ in direction. geo: share of the sheet's own normal, turned to the side that looks away from the body (tight curls: a normal of the body alone stands against the side of the curl one sees, and a renderer paints that side black); then every triangle also fronts that way. mound: metres by which the middle of a tuft stands over its rim; deep: the two rows (shade, darkest) for locks that lie low in the coat or in the gap between two tufts. returns v, n, uv, f, card id"""
    n = len(P); b_ = lambda a: np.broadcast_to(np.asarray(a, float), n).astype('f8').copy(); L, W, lift, grav, lay, hmax = map(b_, (L, W, lift, grav, lay, hmax)); m = max(4, int(n * min(1., (np.sqrt(np.median(L * W) / 5) / clump) ** 2)))
    # staples: every root belongs to the nearest centre that faces the same way
    o = rng.permutation(n); keep = []; t = cKDTree(P); dead = np.zeros(n, bool)
    for i in o:
        if dead[i]: continue
        keep.append(i); q = np.array(t.query_ball_point(P[i], clump)); dead[q[(N[q] @ N[i]) > .2]] = True
    c = np.array(keep); d, k = cKDTree(np.c_[P[c], N[c] * clump * .7]).query(np.c_[P, N * clump * .7]); own = c[k]; m = len(c); yaw = np.radians(rng.normal(0, wild, m))[k] + np.radians(rng.normal(0, wild * .35, n)); L = L * rng.uniform(.80, 1.18, m)[k]; lift = np.radians(lift * rng.uniform(.5, 1.5, m)[k] * rng.uniform(.8, 1.2, n)); fl = rng.random(n) < fly; lift = np.where(fl, lift * 1.5, lift); hmax = np.where(fl, hmax * 1.6, hmax)
    T = nrm(T - (T * N).sum(1, keepdims=True) * N); B = np.cross(N, T); T = T * np.cos(yaw)[:, None] + B * np.sin(yaw)[:, None]; u_ = rng.uniform(.25, 1., n); lay = lay * u_; mid = np.clip(1 - (d / (.62 * clump)) ** 2, 0, 1); lay = lay + mound * mid; wp = rng.uniform(0, 6.28, m)[k] + rng.normal(0, .5, n); sg = np.full(n, seg); Q, M = _hang(fd.D, fd.lo, fd.h, P.astype('f8'), N.astype('f8'), T, L, lift, grav, lay, sg, b_(wave) * rng.uniform(.5, 1.3, n), b_(waves) * rng.uniform(.8, 1.2, n), wp, seg, float(zmin), float(fd.D.max() * .98), hmax)
    t_ = np.linspace(0, 1, seg + 1); off = Q[own][:, -1] - Q[:, -1]; off *= np.minimum(1, .8 * L / np.maximum(np.linalg.norm(off, axis=1), 1e-6))[:, None]; Q = Q + off[:, None] * (gather * rng.uniform(.5, 1.25, n))[:, None, None] * t_[None, :, None] ** 1.5
    if deep is not None: z = .55 * (u_ - .25) / .75 + .75 * mid + rng.normal(0, .10, n); row = np.where(z < .30, deep[1], np.where(z < .52, deep[0], row))          # no light reaches them: in an engine nothing else would tell it
    dl = nrm(np.gradient(Q, axis=1)); sd = nrm(np.cross(M, dl)); up = nrm(np.cross(dl, sd)); a = np.radians(rng.normal(0, 9, n))[:, None] + np.radians(rng.normal(0, twist, n))[:, None] * t_[None]; s2 = sd * np.cos(a)[..., None] + up * np.sin(a)[..., None]; u2 = up * np.cos(a)[..., None] - sd * np.sin(a)[..., None]; w = W[:, None] * np.interp(t_, [0, .35, 1], [root, 1, tip])[None]; xs = np.linspace(-1, 1, across); bw = bow * W[:, None] * np.minimum(1, t_ * 4)[None]
    v = np.stack([Q + s2 * (w * x / 2)[..., None] + u2 * (bw * (.5 - x * x))[..., None] for x in xs], 2); nn = np.stack([nrm(M * nbody + u2 * (1 - nbody) + s2 * x * round_) for x in xs], 2)
    if geo: g = np.gradient(v, axis=1); h = np.gradient(v, axis=2); g = nrm(np.cross(h, g)); g = g * np.where((g * M[:, :, None]).sum(3, keepdims=True) < 0, -1., 1.); nn = nrm(nn * (1 - geo) + g * geo)
    col = np.where(fl, rng.integers(cols - sparse, cols, n), rng.integers(0, cols - sparse, n)) if colpick is None else colpick; fm = rng.random(n) < .5
    uv = np.empty((n, seg + 1, across, 2)); ux = .015 + .97 * (xs + 1) / 2; uv[..., 0] = ((col[:, None] + np.where(fm[:, None], 1 - ux, ux)) / cols)[:, None]; uv[..., 1] = ((row[:, None] + .004 + .990 * t_[None]) / nrow)[..., None]
    A = across; q = np.array([f for j in range(seg) for i in range(A - 1) for f in ((j * A + i, j * A + i + 1, (j + 1) * A + i + 1), (j * A + i, (j + 1) * A + i + 1, (j + 1) * A + i))]); nv = A * (seg + 1); V = v.reshape(n, nv, 3); g = np.cross(V[:, 1] - V[:, 0], V[:, A] - V[:, 0]); bad = (g * M[:, 0]).sum(1) < 0; F = q[None] + (np.arange(n) * nv)[:, None, None]; F[bad] = F[bad][:, :, ::-1]
    if geo: F = F.reshape(-1, 3); V = V.reshape(-1, 3); m = nn.reshape(-1, 3); k = (np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]) * m[F].mean(1)).sum(1) < 0; F[k] = F[k][:, ::-1]
    return V.reshape(-1, 3), nn.reshape(-1, 3), uv.reshape(-1, 2), F.reshape(-1, 3), np.repeat(np.arange(n), nv)


def grow(s, sk, budget, rng, fd, lod, rig, w, dqs, quality):
    """the long layer of an Animal: fields LL length (0: none), LW width, Lcov layers, Llift, Lgrav, Llay, Lhmax, LD lie, Lrow tones. s.lock: keyword arguments of locks()"""
    v, vn, f = sk['v'], sk['n'], sk['f']; ce = v[f].mean(1); fn = nrm(vn[f].mean(1)); LL, LW, cov, bare = s.at(ce, ['LL', 'LW', 'Lcov', 'bare'], fn); seg, across = quality; a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 2; d = np.where((bare > .3) | (LL < getattr(s, 'lockmin', .018)), 0, cov / np.maximum(LL * LW, 1e-6)); tot = (a * d).sum() * seg * 2 * (across - 1); k = min(1.5, budget / max(tot, 1)); ws = float(np.clip(k ** -.5, .85, (1.5, 2.2, 3.2)[lod])); d = d * k; n = int((a * d).sum())
    P, N, fi, b = coat.even(v, f, vn, d, n, rng); q = dict(zip(['LL', 'LW', 'Llift', 'Lgrav', 'Llay', 'Lhmax', 'LD', 'Lrow', 'bare'], s.at(P, ['LL', 'LW', 'Llift', 'Lgrav', 'Llay', 'Lhmax', 'LD', 'Lrow', 'bare'], N))); ok = (q['LL'] > getattr(s, 'lockmin', .018)) & (q['bare'] < .3); P, N, fi, b = P[ok], N[ok], fi[ok], b[ok]; q = {k_: x[ok] for k_, x in q.items()}; n = len(P); wr = (w[f[fi]] * b[..., None]).sum(1); root = P; T = q['LD']; P = P + s.at(P, ['cl'], N)[0] if 'cl' in s.A else P
    if rig is not None: P, N = dqs(rig, s.names, wr, P, N); _, T = dqs(rig, s.names, wr, root, T); N = nrm(N)
    if rig is not None:        # what an animal lies on is pressed flat: no locks grow there
        ok = (P[:, 2] > .040) | (N[:, 2] > -.25); P, N, T, root, wr = P[ok], N[ok], T[ok], root[ok], wr[ok]; q = {k_: x[ok] for k_, x in q.items()}; n = len(P)
    c = np.cumsum(np.maximum(q['Lrow'], 0), 1); kw = dict(s.lock); cl = kw.get('clump', .05); g = np.floor(root / cl).astype('i8'); _, inv = np.unique(g, axis=0, return_inverse=True); r = .7 * rng.random(inv.max() + 1)[inv.ravel()] + .3 * rng.random(n); row = (r[:, None] * c[:, -1:] > c).sum(1).clip(0, s.nrow - 1); zmin = (.004 if rig is not None else -9.); V, M, U, F, I = locks(fd, P, N, T, q['LL'], q['LW'] * ws, q['Llift'], q['Lgrav'], q['Llay'], rng, row, s.nrow, s.cols, seg=seg, across=across, zmin=zmin, hmax=q['Lhmax'], **kw); print('  locks', n, 'tris', len(F), 'cover x%.2f' % (k * ws), flush=True)
    return dict(v=V, n=M, uv=U, f=F, root=root[I], id=I, w=wr[I])

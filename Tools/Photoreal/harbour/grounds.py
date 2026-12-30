"""Bare ground with the photographed height of its own material: soil, mud, dung. The rim breaks up and dives under the turf, so that no patch ends in a line."""
import os

import numpy as np
from scipy.ndimage import map_coordinates

import hb as H
from sim import CACHE

st, NZ, smooth, T, X = H.st, H.NZ, H.smooth, H.T, H.X
_R = {}
LOW = .015


def relief(mat, x, y):
    """height in metres of the material's own relief under world x, y (the sheet lies with u = x / tile, v = y / tile)"""
    if mat not in _R:
        z = np.load(os.path.join(CACHE, "relief_" + mat + ".npz")); _R[mat] = z["h"].astype("f4"), float(z["tile"])
    h, t = _R[mat]; n = h.shape[0]
    x, y = np.asarray(x, float), np.asarray(y, float)
    return map_coordinates(h, [np.atleast_1d(((1 - y / t) * n) % n), np.atleast_1d((x / t * n) % n)], order=1, mode="wrap").reshape(x.shape)


def drop(g, mat, keep):
    """cut the last sheet of mat down to the triangles whose corners satisfy keep(P) (any corner)"""
    e = g.p[mat][-1]; k = keep(np.asarray(e[0], float)); tt = e[4][k[e[4]].any(1)]; j = np.unique(tt); r = np.zeros(len(e[0]), int); r[j] = np.arange(len(j))
    g.p[mat][-1] = tuple(a[j] for a in e[:4]) + (r[tt], None)


def drop_(g, mat, k):
    """the same by a mask per vertex; a triangle belongs to the side most of its corners are on"""
    e = g.p[mat][-1]; tt = e[4][k[e[4]].sum(1) >= 2]; j = np.unique(tt); r = np.zeros(len(e[0]), int); r[j] = np.arange(len(j)); g.p[mat][-1] = tuple(a[j] for a in e[:4]) + (r[tt], None)


def patch(g, rng, c, rx, ry, mat="HB_MudWet", h=.03, res=.022, col=1.0, form=None, k=1.0, off=None, tufts=1.0, ragged=1.0, yaw=0.0, shade=None, sink=.055, steep=False, face=None):
    """form(x, y) adds height (metres) in the patch's own frame. -> f(x, y) world height"""
    nx, ny = int(2.7 * rx / res), int(2.7 * ry / res); s = rng.random() * 60; c = np.asarray(c, float)[:2]; off = rng.random(2) * 3 if off is None else np.asarray(off, float); cs, sn = np.cos(yaw), np.sin(yaw)

    up_ = [0.0]; rel = mat

    def f(x, y, full=False, raw=False):
        x, y = np.asarray(x, float), np.asarray(y, float)
        if x.ndim == 0:
            return float(f(x[None], y[None])[0])
        u, v = (x - c[0]) * cs + (y - c[1]) * sn, -(x - c[0]) * sn + (y - c[1]) * cs
        q = np.stack([x, y, 0 * x + s], -1)
        d = np.hypot(u / rx, v / ry) + ragged * (.17 * NZ(q * .8, 1.0, 2) + .13 * NZ(q * 2.7, 1.0, 2) + .10 * NZ(q * 8, 1.0, 2))
        z = h * (1 - smooth(d, .45, 1.0)) + .012 * NZ(q * 1.7, 1.0, 2) * smooth(d, 1.0, .6) + k * relief(rel, x + off[0], y + off[1]) * (1 - .55 * smooth(d, .6, 1.0))
        if form is not None:
            z = z + form(u, v)
        if raw:
            return z, d
        z = z + up_[0]; t = z - LOW; z = np.where(d < 1.0, LOW + np.where(t > .012, t, .012 * np.exp(np.clip(t, -.4, .012) / .012 - 1)), z) - sink * smooth(d, .86, 1.14)      # nothing inside the rim lies lower than LOW: a level lawn never shows through
        return (z, d) if full else z
    u, v = np.meshgrid(np.linspace(-1.35 * rx, 1.35 * rx, nx), np.linspace(-1.35 * ry, 1.35 * ry, ny), indexing="ij")
    x, y = c[0] + u * cs - v * sn, c[1] + u * sn + v * cs
    z, d = f(x, y, raw=True); up_[0] = max(0.0, LOW + .004 - float(np.quantile(z[d < .86], .02))); z, d = f(x, y, True); mat = face or mat; P = np.stack([x, y, z], -1); t = st.tile(mat)
    cc = (1 + .16 * NZ(np.stack([x * 1.3, y * 1.3, 0 * x + s], -1), 1.0, 3) - .22 * smooth(d, .65, 1.0))[..., None] * np.broadcast_to(np.asarray(col, float), (3,)) * .85
    if shade is not None:
        cc = cc * shade(u, v, z)
    st.sheet(g, mat, P, np.stack([x + off[0], y + off[1]], -1) / t, np.clip(cc, .05, 1), out=(0, 0, 1))
    drop(g, mat, lambda Q: Q[:, 2] > -.020)
    if steep:                                                                    # heaps: the picture is laid on each side from that side, not stretched down it
        e = g.p[mat][-1]; p_, n_, t_, sd = st.split_box(np.asarray(e[0], float), np.column_stack([np.asarray(e[1], float), np.asarray(e[3], float)]), e[4]); q = p_ + [off[0], off[1], .37]
        uv = np.where((sd == 0)[:, None], q[:, [1, 2]], np.where((sd == 1)[:, None], q[:, [0, 2]], q[:, :2])) / t; g.p[mat][-1] = (p_.astype("f4"), n_[:, :3].astype("f4"), uv.astype("f4"), n_[:, 3:].astype("f4"), t_, None)
    if tufts:                                                                    # the turf closing in, in clumps, never in a ring
        n = int(900 * rx * ry * tufts); a, b = rng.uniform(-1.3, 1.3, (2, n)); xx, yy = c[0] + a * rx * cs - b * ry * sn, c[1] + a * rx * sn + b * ry * cs; zz, dd = f(xx, yy, True)
        cl = NZ(np.column_stack([xx * 3, yy * 3, 0 * xx + s + 9]), 1.0, 2); ok = (dd < 1.22) & (rng.random(n) < smooth(dd + .28 * cl, .74, 1.02)); xx, yy, zz = xx[ok], yy[ok], zz[ok]
        i = np.repeat(np.arange(len(xx)), 9); m = len(i); q = np.column_stack([xx[i] + rng.normal(0, .020, m), yy[i] + rng.normal(0, .020, m), np.maximum(zz[i], -.012) - .006])
        ln = np.repeat(rng.gamma(5, .017, len(xx)), 9) * rng.uniform(.5, 1.3, m)
        T.blades(g, rng, q, rng.random(m) * 6.28, ln, rng.uniform(.0028, .0055, m), rng.uniform(.1, 1.0, m), rng.uniform(.4, 1.5, m), np.where(rng.random(m) < .22, rng.choice(T.DEAD, m), rng.choice(T.GREEN, m)), 3, tint=.68)
    return f


def lying(g, rng, k, x, y, f, M=np.eye(3), s=1.0, sink=.3, col=None, lift=0.0):
    """put a thing on the ground f at x, y so that its lowest part is let in by sink of its height"""
    q = k.moved(np.asarray(M) * s, (0, 0, 0)); lo, hi = q.bounds()
    H.place(g, q, (x, y, float(f(np.array([x]), np.array([y]))[0]) - lo[2] - sink * (hi[2] - lo[2]) + lift), col=col)

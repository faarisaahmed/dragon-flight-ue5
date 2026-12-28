"""Mesh work: normals, thinning the hidden back, UV charts, packing by shape, rasterising the atlas on the GPU."""
import ctypes
import os
import subprocess

import numpy as np
import scipy.fft as sfft
import scipy.sparse as sp
import torch
from scipy.sparse.csgraph import connected_components

from geo import DEV, nz


def tris(q):
    return np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])


def face_n(P, F):
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    a = np.linalg.norm(n, axis=1)
    return n / (a[:, None] + 1e-20), a / 2


def vert_n(P, F):
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    r = np.stack([sum(np.bincount(F[:, k], n[:, c], len(P)) for k in range(3)) for c in range(3)], 1)
    return (r / (np.linalg.norm(r, axis=1, keepdims=True) + 1e-20)).astype("f4")


def compact(P, F, *attrs):
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    u, inv = np.unique(F, return_inverse=True)
    return (P[u], inv.reshape(-1, 3).astype("i4")) + tuple(a[u] for a in attrs)


def thin(P, F, hidden, cell=.7):
    """Collapse the vertices of the hidden side onto a coarse grid."""
    h = np.flatnonzero(hidden)
    if len(h) == 0:
        return P, F
    k = np.floor(P[h] / cell).astype("i8")
    key = (k[:, 0] + 4096) << 40 | (k[:, 1] + 4096) << 20 | (k[:, 2] + 4096)
    u, inv = np.unique(key, return_inverse=True)
    c = np.stack([np.bincount(inv, P[h, a]) for a in range(3)], 1) / np.bincount(inv)[:, None]
    m = np.arange(len(P))
    m[h] = len(P) + inv
    P2 = np.concatenate([P, c.astype("f4")])
    F2 = m[F]
    F2 = F2[(F2[:, 0] != F2[:, 1]) & (F2[:, 1] != F2[:, 2]) & (F2[:, 0] != F2[:, 2])]
    _, i = np.unique(np.sort(F2, 1), axis=0, return_index=True)
    return compact(P2, F2[np.sort(i)])


DIRS = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1], [1, 1, 0], [1, -1, 0], [-1, 1, 0], [-1, -1, 0],
                 [0, -1, 1], [0, 1, 1], [1, 0, 1], [-1, 0, 1], [0, -1, -1], [0, 1, -1], [1, 0, -1], [-1, 0, -1]], float)
DIRS /= np.linalg.norm(DIRS, axis=1, keepdims=True)
UAX, VAX = [], []
for d in DIRS:
    u = np.cross([0, 0, 1.], d) if abs(d[2]) < .9 else np.array([1. if d[2] > 0 else -1., 0, 0])
    u = u / np.linalg.norm(u)
    UAX.append(u)
    VAX.append(np.cross(d, u))
UAX, VAX = np.array(UAX), np.array(VAX)


def adjacency(F):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    f = np.tile(np.arange(len(F)), 3)
    k = np.sort(e, 1).astype("i8")
    k = k[:, 0] << 32 | k[:, 1]
    o = np.argsort(k, kind="stable")
    s = k[o][:-1] == k[o][1:]
    return f[o][:-1][s], f[o][1:][s]


def charts(P, F, log=print, facing=.34):
    fn, ar = face_n(P, F)
    a, b = adjacency(F)
    nf = len(F)
    A = sp.csr_matrix((np.ones(2 * len(a), "f4"), (np.r_[a, b], np.r_[b, a])), (nf, nf))
    s = (fn * ar[:, None]).astype("f4")
    for _ in range(60):
        s = s + A @ s
        s /= np.abs(s).max() + 1e-20
    s /= np.linalg.norm(s, axis=1, keepdims=True) + 1e-20
    fd = fn @ DIRS.T
    ok = fd > facing
    ok[np.arange(nf), fd.argmax(1)] = True
    cost = np.where(ok, (s @ DIRS.T) * .8 + fd * .2 + .08 * (np.arange(len(DIRS)) < 4), -9)
    lab = cost.argmax(1)
    for _ in range(10):         # straighten the borders
        one = sp.csr_matrix((np.ones(nf, "f4"), (np.arange(nf), lab)), (nf, len(DIRS)))
        lab = np.where(ok, (A @ one).toarray() * .35 + cost, -9).argmax(1)
    for it in range(9):         # swallow crumbs (the smallest even where they fold over a little: crevices)
        same = lab[a] == lab[b]
        n, comp = connected_components(sp.coo_matrix((np.ones(same.sum()), (a[same], b[same])), (nf, nf)), directed=False)
        sz = np.bincount(comp)
        crumb = sz[comp] < (60, 120, 250, 400, 400, 12, 12, 12, 12)[it]
        if not crumb.any():
            break
        one = sp.csr_matrix(((~crumb).astype("f4"), (np.arange(nf), lab)), (nf, len(DIRS)))
        v = A @ one
        # let the winner of the crumb's whole border take it, where it does not fold over
        g = sp.csr_matrix((np.ones(nf, "f4"), (comp, np.arange(nf))), (n, nf)) @ v
        g = g.toarray()
        has = g.max(1) > 0
        new = g.argmax(1)[comp]
        take = crumb & has[comp] & (fd[np.arange(nf), new] > (facing - .04 if it < 5 else -.1))
        lab[take] = new[take]
    same = lab[a] == lab[b]
    n, comp = connected_components(sp.coo_matrix((np.ones(same.sum()), (a[same], b[same])), (nf, nf)), directed=False)
    sz, ca = np.bincount(comp), np.bincount(comp, ar)
    log("charts", n, "of them under 60 tris", int((sz < 60).sum()), f"with {ca[sz < 60].sum() / ca.sum():.3f} of the area")
    return lab, comp


def split_verts(P, F, comp, lab, *attrs):
    """Give every chart its own vertices. -> P, F, chart per vertex, dir per vertex, projected uv (m), attrs"""
    key = F.reshape(-1).astype("i8") << 24 | np.repeat(comp, 3)
    u, inv = np.unique(key, return_inverse=True)
    vi, ch = (u >> 24).astype("i4"), (u & 0xFFFFFF).astype("i4")
    cd = np.zeros(comp.max() + 1, "i4")
    cd[comp] = lab
    d = cd[ch]
    Q = P[vi]
    uv = np.stack([(Q * UAX[d]).sum(1), (Q * VAX[d]).sum(1)], 1)
    return (Q, inv.reshape(-1, 3).astype("i4"), ch, d, uv) + tuple(x[vi] for x in attrs)


def _masks(uv, F, ch_f, n, cell, scale):
    """Coarse cover of every chart, in cells of `cell` pixels."""
    lo = np.full((n, 2), 1e9)
    np.minimum.at(lo, ch_f.repeat(3), uv[F.reshape(-1)])
    q = (uv[F] - lo[ch_f][:, None]) * scale / cell
    a = q.min(1)
    b = q.max(1)
    pts = [q[:, 0], q[:, 1], q[:, 2], (q[:, 0] + q[:, 1]) / 2, (q[:, 1] + q[:, 2]) / 2, (q[:, 0] + q[:, 2]) / 2, q.mean(1)]
    pts += [a, b, np.stack([a[:, 0], b[:, 1]], 1), np.stack([b[:, 0], a[:, 1]], 1)]
    ids = np.concatenate([ch_f] * len(pts))
    key = lambda ids, p: np.unique(ids.astype("i8") << 40 | np.floor(p[:, 0]).astype("i8") << 20 | np.floor(p[:, 1]).astype("i8"))
    U = [key(ids, np.concatenate(pts))]
    ext, prev = (b - a).max(1), 1.
    for w in (2, 4, 8, 16, 32, 64, 128, 256, 512):      # triangles larger than a cell: fill them, each at a density of its own size
        big = np.flatnonzero((ext > prev) & (ext <= w))
        prev = w
        if not len(big):
            continue
        g = np.linspace(0, 1, 2 * w + 1)
        s, t = np.meshgrid(g, g)
        k = (s + t) <= 1.001
        s, t = s[k].astype("f4"), t[k].astype("f4")
        for p in np.array_split(big, len(big) * len(s) // 4_000_000 + 1):
            Q = q[p]
            e = (Q[:, None, 0] * (1 - s - t)[None, :, None] + Q[:, None, 1] * s[None, :, None] + Q[:, None, 2] * t[None, :, None]).reshape(-1, 2)
            U.append(key(np.repeat(ch_f[p], len(s)), e))
    u = np.unique(np.concatenate(U))
    return lo, (u >> 40).astype("i4"), ((u >> 20) & 0xFFFFF).astype("i4"), (u & 0xFFFFF).astype("i4")


def _clib():
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pack.c")
    so = os.path.abspath(os.path.join(os.path.dirname(src), "../../../Data/Photoreal/_cache/cliffs_lib/pack.dylib"))
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        subprocess.run(["cc", "-O3", "-shared", "-o", so, src], check=True)
    return ctypes.CDLL(so)


def outside(P, F, small=.02):
    """Drop what is never seen: closed hollows inside the rock (their shells are inside out) and crumbs hanging in the air."""
    n, c = connected_components(sp.coo_matrix((np.ones(len(F) * 2), (F[:, [0, 1]].reshape(-1), F[:, [1, 2]].reshape(-1))), (len(P), len(P))), directed=False)
    c = c[F[:, 0]]
    vol = np.bincount(c, np.einsum("ij,ij->i", P[F[:, 0]].astype("f8"), np.cross(P[F[:, 1]].astype("f8"), P[F[:, 2]].astype("f8"))) / 6, minlength=n)
    return F[vol[c] > small]


def pack(uv, F, ch_f, res, cell=16, log=print, start=None):
    """Lay the charts' real outlines out in the square, as large as they fit. -> per chart origin (uv metres, pixels), pixels per metre."""
    n = ch_f.max() + 1
    d1, d2 = uv[F[:, 1]] - uv[F[:, 0]], uv[F[:, 2]] - uv[F[:, 0]]
    area = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum() / 2
    scale = start or res * np.sqrt(.80 / area)
    G = res // cell
    while True:
        lo, c, i, j = _masks(uv, F, ch_f, n, cell, scale)
        i, j = i + 0, j + 0
        order = np.argsort(c, kind="stable")
        c, i, j = c[order], i[order], j[order]
        st = np.searchsorted(c, np.arange(n + 1))
        cnt = np.diff(st)
        if cnt.sum() * 1.02 > G * G:
            scale *= np.sqrt(G * G / (cnt.sum() * 1.02)) * .985
            continue
        occ, pos = np.zeros((G, G), "u1"), np.zeros((n, 2), "i4")
        r = np.random.default_rng(1).permutation(len(c))        # the cells in random order: a clash shows at once
        r = r[np.argsort(c[r], kind="stable")]
        i4 = lambda x: np.ascontiguousarray(x, "i4")
        od, s4, a4, b4 = i4(np.argsort(-cnt, kind="stable")), i4(st), i4(i[r]), i4(j[r])
        ptr = lambda x: x.ctypes.data_as(ctypes.c_void_p)
        good = _clib().place(int(G), int(n), ptr(od), ptr(s4), ptr(a4), ptr(b4), ptr(occ), ptr(pos)) == n
        if good:
            log(f"packed {n} charts, {scale:.0f} px/m, cover {occ.mean():.2f}, true {area * scale ** 2 / res ** 2:.2f}")
            return lo, pos * cell, scale
        scale *= .965


def raster(uvp, F, res, chunk=6_000_000):
    """Triangle id per texel (-1 empty). uvp in pixels."""
    fid = torch.full((res * res + 1,), -1, dtype=torch.int32, device=DEV)
    t = torch.tensor(uvp.astype("f4"), device=DEV)
    f = torch.tensor(F.astype("i8"), device=DEV)
    q = t[f]
    lo, hi = torch.floor(q.amin(1) - .5), torch.ceil(q.amax(1) + .5)
    sz = (hi - lo).amax(1)
    prev = 0
    for s in (4, 6, 9, 14, 22, 40, 80, 160, 400):
        m = nz((sz > prev) & (sz <= s))
        prev = s
        if not len(m):
            continue
        g = torch.stack(torch.meshgrid(torch.arange(s, device=DEV), torch.arange(s, device=DEV), indexing="ij"), -1).reshape(-1, 2).float() + .5
        for p in m.split(max(1, chunk // (s * s))):
            a, b, c = q[p, 0][:, None], q[p, 1][:, None], q[p, 2][:, None]
            x = lo[p][:, None] + g[None]
            e = lambda u, v: (v[..., 0] - u[..., 0]) * (x[..., 1] - u[..., 1]) - (v[..., 1] - u[..., 1]) * (x[..., 0] - u[..., 0])
            w0, w1, w2 = e(b, c), e(c, a), e(a, b)
            A = w0 + w1 + w2
            sg = torch.sign(A)
            eps = -1e-3 * A.abs()
            ins = (w0 * sg >= eps) & (w1 * sg >= eps) & (w2 * sg >= eps) & (A.abs() > 1e-9)
            xi = x.long()
            ins &= (xi[..., 0] >= 0) & (xi[..., 0] < res) & (xi[..., 1] >= 0) & (xi[..., 1] < res)
            to = torch.where(ins, xi[..., 1] * res + xi[..., 0], torch.full_like(xi[..., 0], res * res))
            fid.scatter_(0, to.reshape(-1), p[:, None].expand(-1, to.shape[1]).reshape(-1).int())
    fid = fid[:-1]
    return fid.view(res, res)


def bary(uvp, F, fid_flat, idx, res):
    """Barycentrics of the texels idx."""
    f = F[fid_flat[idx].long()]
    x = torch.stack([(idx % res).float() + .5, torch.div(idx, res, rounding_mode="floor").float() + .5], -1)
    a, b, c = uvp[f[:, 0]], uvp[f[:, 1]], uvp[f[:, 2]]
    cr = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    A = cr(b - a, c - a)
    A = torch.where(A.abs() < 1e-9, torch.full_like(A, 1e-9), A)
    w1, w2 = cr(x - a, c - a) / A, cr(b - a, x - a) / A
    w = torch.stack([1 - w1 - w2, w1, w2], -1).clamp(0, 1)
    return f, w / w.sum(-1, keepdim=True)


def dilate(img, mask, n=12):
    """Grow the painted texels into the gutters. img (H, W, c) torch, mask (H, W) bool."""
    img, mask = img.clone(), mask.clone()
    for _ in range(n):
        for d, ax in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            r, m = torch.roll(img, d, ax), torch.roll(mask, d, ax)
            t = m & ~mask
            img = torch.where(t[..., None], r, img)
            mask |= t
    mean = (img * mask[..., None]).sum((0, 1)) / mask.sum()
    return torch.where(mask[..., None], img, mean.expand_as(img))


def tangents(N, d):
    """The tangent a planar chart gives (as MikkTSpace would): the chart's u axis laid along the surface. w = handedness."""
    U, D = UAX[d], DIRS[d]
    nd = (N * D).sum(1, keepdims=True)
    nd = np.where(np.abs(nd) < .12, np.where(nd < 0, -.12, .12), nd)
    t = U - (N * U).sum(1, keepdims=True) / nd * D
    t -= N * (N * t).sum(1, keepdims=True)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-12
    return np.concatenate([t, np.ones((len(t), 1))], 1).astype("f4")

"""Animal, sculpt to game files (numpy and numba; Blender only writes the FBX in fbx_out.py). The shape comes from fuse.py (real scans on one watertight surface).
 A species is a subclass of Animal: it has the dense bind-pose mesh V, F, per-vertex colour K, bones, eyes, and fills self.A, per-vertex fields on the dense mesh:
   D lie of the hair (3), L length, lift degrees, W card width, cov layers of cards, row (n rows) card tones, bare 0..1, col skin colour (3), rough, hs strength of the hair relief.
 skin(): low mesh, charts, textures from the dense mesh.  groom(): cards, rooted on the skin in any pose.  Everything is looked up on the bind pose."""
import math, os, sys, time, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from numba import njit, prange
from scipy.spatial import cKDTree
from PIL import Image
import coat, glb, rast, parts as PT, fuse as U, locks as LK
from sd import nrm, S, l2s, s2l, simplify, unwrap, uvraster, Texels, hair3t, noise, cells, magnify
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C = os.path.join(ROOT, 'Data/Photoreal/_cache/mammals'); OUT = os.path.join(ROOT, 'Data/Photoreal/Animals')


def tangential(D, N): return nrm(D - (D * N).sum(1, keepdims=True) * N)
def save(path, a, q=93):
    im = Image.fromarray((np.clip(a, 0, 1)[::-1] * 255 + .5).astype('u1')); im.save(path, **(dict(quality=q, subsampling=0) if path.endswith('jpg') else {}))


def ao_bake(V, F, N, P, Nt, ground=True, n=72, res=700):
    """share of the sky each point sees (cosine weighted), from n shadow maps"""
    i = np.arange(n) + .5; z = 1 - 2 * i / n; a = np.pi * (1 + 5 ** .5) * i; D = np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], 1); 
    if ground: D = D[D[:, 2] > -.05]
    c = (V.min(0) + V.max(0)) / 2; R = np.linalg.norm(np.ptp(V, 0)) / 2 * 1.02; k = res / (2 * R); am = np.zeros(len(F), bool); al = np.full((2, 2), 255, 'u1'); uv = np.zeros((len(V), 2), 'f4'); num = np.zeros(len(P)); den = np.zeros(len(P)); b_ = 2 * R / res * 1.6
    for d in D:
        a1 = nrm(np.cross(d, [0, 0, 1.] if abs(d[2]) < .9 else [1., 0, 0])); a2 = np.cross(d, a1); q = np.stack([(V - c) @ a1 * k + res / 2, (V - c) @ a2 * k + res / 2, 2 * R - (V - c) @ d], 1).astype('f4'); Z, _, _ = rast.raster(q, F.astype('i4'), res, res, uv, am, al, 1.); w = np.maximum(0, Nt @ d); u = P + Nt * b_ - c; x = np.clip((u @ a1 * k + res / 2).astype(int), 0, res - 1); y = np.clip((u @ a2 * k + res / 2).astype(int), 0, res - 1); num += w * (Z[y, x] > 2 * R - u @ d - b_); den += w
    return num / np.maximum(den, 1e-6)


def eye_disc(n, iris, ring, pupil, rng, sclera=(.10, .07, .05), rad=.62, fibre=.35, shadow=.55, soft=.02):
    """linear colours of the ball seen from the front, 1 = its rim. pupil: (half width, half height, exponent) in units of the disc"""
    g = (np.arange(n) + .5) / n * 2 - 1; x, y = np.meshgrid(g, g); r = np.hypot(x, y); a = np.arctan2(y, x); f = np.zeros_like(r); 
    for k in range(5): w = rng.integers(20, 90); f += np.sin(a * w + rng.uniform(0, 6) + 3 * np.sin(r * rng.uniform(4, 11) + rng.uniform(0, 6))) / 5
    c = np.array(iris)[None, None] * (1 + fibre * f * S(.1, .4, r) + .25 * S(.25, .45, r) - .1)[..., None]; k = S(rad * .74, rad * .98, r)[..., None]; c = c * (1 - k) + np.array(ring) * k; k = S(rad - soft, rad + soft * 2, r)[..., None]; c = c * (1 - k) + np.array(sclera) * k; d = (np.abs(x / pupil[0]) ** pupil[2] + np.abs(y / pupil[1]) ** pupil[2]) ** (1 / pupil[2]); k = S(1.10, .92, d)[..., None]; c = c * (1 - k) + np.array((.0025, .002, .002)) * k; return np.clip(c * (1 - shadow * S(-.05, .55, y))[..., None], .0015, 1)


def affine(v, uv, f, ch, K):
    """the plain projection behind each chart, recovered: uv = [x y z 1] @ A[k]"""
    A = np.zeros((K, 4, 2)); o = np.argsort(ch, kind='stable'); st = np.r_[0, np.cumsum(np.bincount(ch, minlength=K))]
    for k in range(K): i = np.unique(f[o[st[k]:st[k + 1]]]); X = np.c_[v[i], np.ones(len(i))]; c = X[:, :3].mean(0); X[:, :3] -= c; M = np.linalg.lstsq(X.T @ X + np.diag([1e-12] * 3 + [0]), X.T @ uv[i], rcond=None)[0]; M[3] -= c @ M[:3]; A[k] = M
    return A


def lod_mesh(sk, tris, spots):
    """a coarser skin on the master's texture"""
    from scipy.spatial import cKDTree
    v0, inv = np.unique(sk['v'].round(6), axis=0, return_inverse=True); f0 = inv.ravel()[sk['f']]; f0 = f0[(f0[:, 0] != f0[:, 1]) & (f0[:, 1] != f0[:, 2]) & (f0[:, 0] != f0[:, 2])]; v, f = simplify(v0, f0, tris, spots=spots); ce = sk['v'][sk['f']].mean(1); fn = nrm(np.cross(sk['v'][sk['f'][:, 1]] - sk['v'][sk['f'][:, 0]], sk['v'][sk['f'][:, 2]] - sk['v'][sk['f'][:, 0]])); t = cKDTree(np.c_[ce, fn * .01]); g = v[f]; n = nrm(np.cross(g[:, 1] - g[:, 0], g[:, 2] - g[:, 0])); w = np.zeros((len(f), 7), int)
    for i, b in enumerate(([1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4], [3, 3, 1], [1, 3, 3], [3, 1, 3])): b = np.array(b, float) / sum(b); w[:, i] = sk['ch'][t.query(np.c_[(g * b[None, :, None]).sum(1), n * .01])[1]]
    # the right chart is one whose projection puts the whole triangle on paint of that chart: count sample points that land there
    A = sk['A']; M = 2048; T_ = uvraster(np.asarray(sk['uv'], 'f8'), np.asarray(sk['f']), M)[0]; T_ = T_.reshape(M, M); raw = np.where(T_ >= 0, sk['ch'][np.maximum(T_, 0)], -1); idm = raw
    from scipy.ndimage import distance_transform_edt as edt
    d_, (iy, ix) = edt(idm < 0, return_indices=True); idm = np.where(d_ <= 1.6, idm[iy, ix], -1); tc = cKDTree(ce); cand = np.c_[w, sk['ch'][tc.query(g.mean(1), k=24)[1]]]; bs = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [0, 1, 1], [1, 0, 1], [1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4]], float); bs /= bs.sum(1, keepdims=True); sp = np.einsum('sb,tbk->tsk', bs, g); best = np.full(len(f), -9.); ch = w[:, 0].copy(); cn = nrm(np.stack([np.bincount(sk['ch'], np.cross(sk['v'][sk['f'][:, 1]] - sk['v'][sk['f'][:, 0]], sk['v'][sk['f'][:, 2]] - sk['v'][sk['f'][:, 0]])[:, i], minlength=len(A)) for i in range(3)], 1)) # which way each chart faces
    for c in range(cand.shape[1]):
        k = cand[:, c]; u_ = np.einsum('tsk,tkj->tsj', sp, A[k][:, :3]) + A[k][:, 3][:, None]; px = np.clip((u_ * M).astype(int), 0, M - 1); hit = (idm[px[..., 1], px[..., 0]] == k[:, None]).mean(1) + (.05 * (c == 0)) - 2. * ((cn[k] * n).sum(1) < .15); up = hit > best; best = np.where(up, hit, best); ch = np.where(up, k, ch)
    f0_ = f; key = f.ravel() * len(A) + np.repeat(ch, 3); u, i = np.unique(key, return_inverse=True); V = v[u // len(A)]; k = u % len(A); uv = np.einsum('ni,nij->nj', np.c_[V, np.ones(len(V))], A[k])
    # a corner that hangs over the edge of its chart would read the neighbour: pull it back onto its own paint
    f = i.ravel().reshape(-1, 3); px = np.clip((uv * M).astype(int), 0, M - 1); off = np.nonzero(idm[px[:, 1], px[:, 0]] != k)[0]
    for c in np.unique(k[off]):
        y_, x_ = np.nonzero(raw == c)
        if len(x_): o_ = off[k[off] == c]; uv[o_] = (np.c_[x_, y_][cKDTree(np.c_[x_, y_]).query(uv[o_] * M - .5)[1]] + .5) / M
    sp = np.einsum('sb,tbk->tsk', bs, uv[f]); px = np.clip((sp * M).astype(int), 0, M - 1); miss = (idm[px[..., 1], px[..., 0]] != k[f[:, 0]][:, None]); print('  lod', len(f), 'corners pulled in', len(off), 'triangles with any sample off their paint', int(miss.any(1).sum()), 'samples off %.3f%%' % (100 * miss.mean()), flush=True)
    vn = rast.vnormals(v, f0_)[u // len(A)]; return dict(v=V, n=vn, uv=np.clip(uv, 0, 1), f=f)


def closed(v, f):
    """the welded body must have no open edge"""
    inv = np.unique(v.round(5), axis=0, return_inverse=True)[1].ravel(); W = inv[f]; W = W[(W[:, 0] != W[:, 1]) & (W[:, 1] != W[:, 2]) & (W[:, 0] != W[:, 2])]; e = np.sort(np.r_[W[:, [0, 1]], W[:, [1, 2]], W[:, [2, 0]]], 1); c = np.unique(e, axis=0, return_counts=True)[1]; print('  open edges', int((c == 1).sum()), flush=True); assert (c == 1).sum() <= 4, 'the body has a hole'


def rowcol(path, rows=8, lo=0., hi=1.):
    """linear mean colour of the solid texels of each atlas row (row 0 is the bottom row), between two heights of the cell: the skin under a card has the colour of the card"""
    a = np.asarray(Image.open(path + '_BaseColor.png').convert('RGBA'), 'f4')[::-1] / 255; h = a.shape[0] // rows; o = []
    for i in range(rows): c = a[i * h + int(lo * h):i * h + int(hi * h)]; c = c[c[..., 3] > .35][:, :3]; o.append(np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4).mean(0))
    return np.array(o)


def comp_faces(f, n):
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    return connected_components(coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (n, n)), directed=False)[1][f[:, 0]]


def heat(v, f, bones, names):
    """bone heat: (L + A/d^2) w = A/d^2 nearest"""
    from scipy.sparse import coo_matrix, diags; from scipy.sparse.linalg import splu
    n = len(v); W = []; I = []; J = []
    for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1)): u, w = v[f[:, a]] - v[f[:, c]], v[f[:, b]] - v[f[:, c]]; ct = np.clip((u * w).sum(1) / np.maximum(np.linalg.norm(np.cross(u, w), axis=1), 1e-12), -5, 20) / 2; I += [f[:, a], f[:, b]]; J += [f[:, b], f[:, a]]; W += [ct, ct]
    M = coo_matrix((np.concatenate(W), (np.concatenate(I), np.concatenate(J))), (n, n)).tocsr(); M.data = np.maximum(M.data, 1e-3); La = diags(np.asarray(M.sum(1)).ravel()) - M; ar = np.zeros(n); fa = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 6; [np.add.at(ar, f[:, k], fa) for k in range(3)]
    d = np.full((n, len(names)), 9.)
    for j, nm in enumerate(names):
        a, b = bones[nm][:2]; ab = b - a; t = np.clip((v - a) @ ab / (ab @ ab), 0, 1); r = v - a - t[:, None] * ab
        if nm.startswith(('pelvis', 'spine', 'chest')): # the spine lies near the back: let it reach down through the trunk, or the belly hangs on the legs
            c = (a + b) / 2; k = (np.abs(v[:, 0] - c[0]) < .035) & (np.abs(v[:, 1]) < .02) & (v[:, 2] > .35 * c[2]); D = .72 * (c[2] - v[k, 2].min()) if k.any() else 0.; r[:, 2] += np.clip(-r[:, 2], 0, D)
        d[:, j] = np.linalg.norm(r, axis=1)
        if nm.endswith('_l'): d[v[:, 1] < -.004, j] = 9
        if nm.endswith('_r'): d[v[:, 1] > .004, j] = 9
    m = d.min(1); near = d < m[:, None] * 1.0001; h = ar / np.maximum(m, .004) ** 2; lu = splu((La + diags(h)).tocsc()); X = lu.solve(near / near.sum(1, keepdims=True) * h[:, None]); return np.clip(X, 0, 1)


def limit(W):
    """at most four bones; the fifth weight is taken off all of them, so a bone fades out instead of dropping out"""
    k = np.argsort(-W, 1); q = np.take_along_axis(W, k[:, 4:5], 1); W = np.maximum(W - q, 0); np.put_along_axis(W, k[:, 4:], 0, 1); W[W < .003] = 0; return W / np.maximum(W.sum(1, keepdims=True), 1e-9)


def rot(ax, deg): ax = nrm(np.array(ax, float)); a = math.radians(deg); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def between(a, b):
    a, b = nrm(np.asarray(a, float)), nrm(np.asarray(b, float)); c = np.cross(a, b); s = np.linalg.norm(c); return np.eye(3) if s < 1e-9 else rot(c / s, math.degrees(math.atan2(s, a @ b)))


class Rig:
    """world transforms (R, t) of every bone relative to rest; same calls as shots.Rig"""
    def __init__(s, bones): s.b = bones; s.M = {n: np.eye(4) for n in bones}; s.kids = {n: [m for m in bones if bones[m][2] == n] for n in bones}
    def pt(s, n, q): return s.M[n][:3, :3] @ np.asarray(q, float) + s.M[n][:3, 3]
    def head(s, n): return s.pt(n, s.b[n][0])
    def tail(s, n): return s.pt(n, s.b[n][1])
    def app(s, n, X):
        s.M[n] = X @ s.M[n]
        for k in s.kids[n]: s.app(k, X)
    def rot(s, n, R): h = s.head(n); X = np.eye(4); X[:3, :3] = R; X[:3, 3] = h - R @ h; s.app(n, X)
    def pitch(s, n, d): s.rot(n, rot((0, 1, 0), d))
    def yaw(s, n, d): s.rot(n, rot((0, 0, 1), d))
    def roll(s, n, d): s.rot(n, rot((1, 0, 0), d))
    def aim(s, n, child, tgt): h = s.head(n); c = s.head(child) if isinstance(child, str) else np.asarray(child); s.rot(n, between(c - h, np.asarray(tgt, float) - h))
    def move(s, n, d): X = np.eye(4); X[:3, 3] = d; s.app(n, X)
    def foot_rest(s, n, extra=0): R = rot((0, 1, 0), extra) @ s.M[n][:3, :3].T; s.rot(n, R)
    def leg(s, hind, sd, fx, fz=0.):
        U, Lw, Ft, To = [k + '_' + sd for k in (('thigh', 'shin', 'foot', 'toe_h') if hind else ('upperarm', 'forearm', 'hand', 'toe_f'))]; rs = lambda n: s.b[n][0]; hock = rs(To) + [fx, 0, fz] - (rs(To) - rs(Ft)); A, B, Cc = s.head(U), s.head(Lw), s.head(Ft); la, lb = np.linalg.norm(B - A), np.linalg.norm(Cc - B); d = hock - A; Dd = min(max(np.linalg.norm(d), abs(la - lb) + .01), (la + lb) * .999); u = nrm(d); X = (la * la - lb * lb + Dd * Dd) / (2 * Dd); H = math.sqrt(max(0, la * la - X * X)); pole = np.array([1. if hind else -1., 0, 0]); pole = nrm(pole - u * (pole @ u)); s.aim(U, Lw, A + u * X + pole * H); s.aim(Lw, Ft, A + u * Dd); s.foot_rest(Ft, (-18 if hind else 25) * min(1, max(0, fz / .1)))


def dqs(rig, names, W, V, N):
    """dual-quaternion skinning"""
    from scipy.spatial.transform import Rotation as Ro
    q = np.array([Ro.from_matrix(rig.M[n][:3, :3]).as_quat() for n in names]); t = np.array([rig.M[n][:3, 3] for n in names]); q = np.where((q @ q[0])[:, None] < 0, -q, q)
    d = np.empty_like(q); d[:, :3] = .5 * (t * q[:, 3:] + np.cross(t, q[:, :3])); d[:, 3] = -.5 * (t * q[:, :3]).sum(1); piv = W.argmax(1); sg = np.sign((q[piv] @ q.T)); sg[sg == 0] = 1; w = W * sg; Q0 = w @ q; D0 = w @ d; l = np.linalg.norm(Q0, axis=1, keepdims=True); Q0 /= l; D0 /= l; qv, qw = Q0[:, :3], Q0[:, 3:]; dv, dw = D0[:, :3], D0[:, 3:]; T = 2 * (qw * dv - dw * qv + np.cross(qv, dv)); R = lambda X: X + 2 * np.cross(qv, np.cross(qv, X) + qw * X); return R(V) + T, R(N)


def merge(L):
    V, N, U, F, k = [], [], [], [], 0
    for a in L: V.append(a['v']); N.append(a['n']); U.append(a['uv']); F.append(a['f'] + k); k += len(a['v'])
    return dict(v=np.concatenate(V), n=np.concatenate(N), uv=np.concatenate(U), f=np.concatenate(F))


def refit(P, F, B, D, g, tris=24000):
    """move a mesh from the joints it was made with (B) to other joints (D) with bone-heat weights; returns the new points and the weights"""
    names = [b for b in B if b != 'root']; v, f = simplify(P, F, tris); W = heat(v, f, B, names); d, i = cKDTree(v).query(P, k=8, workers=8); w = np.maximum(1 - d / (d[:, -1:] + 1e-6), 1e-4) ** 2 / (d + 1e-3 * np.ptp(P[:, 0])); W = (W[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1); return U.bonefit(P, W, names, B, D, g) / W.sum(1, keepdims=True), W, names


class Animal:
    hair = (('streak', .014, .0009, 12), ('fine', .007, .00040, 8)); nrow = 8; cols = 8; scatter = .20; jl = (.72, 1.18); sizes = dict(tris=60000, tex=4096); slot = '_fur'; patch = dict(); card_kw = dict(); fh = .0045; fstep = .004; spots = (); lodL = (0, .010, .014); wsmax = (1.6, 2.4, 4.5); weights = None; lash = None; lockshare = .55; under = .35; lock = {}; lockq = {'static': (8, 3), 0: (4, 3), 1: (2, 2), 2: (1, 2)}

    def zoom(s, P): return np.ones(len(P))

    # ---- lookup of the dense mesh
    def tree(s):
        if not hasattr(s, '_t'): s._t = cKDTree(s.V); s.N = U.vnormals(s.V, s.F) if getattr(s, 'N', None) is None else s.N
        return s._t
    def at(s, P, keys, N=None, k=4):
        """fields of the dense mesh at P; where N is given, only from surface that faces the same way (ears, lips)"""
        d, i = s.tree().query(P, k=k if N is None else 12, workers=8); w = 1 / (d + 1.5e-4) ** 2
        if N is not None: w = w * np.where((s.N[i] * N[:, None]).sum(2) > .2, 1, 1e-4)
        w /= w.sum(1, keepdims=True); o = []
        for q in keys: a = s.N if q == 'N' else s.V if q == 'V' else s.A[q]; o.append(np.einsum('nk,nk...->n...', w, a[i]))
        return o

    def skel(s, tris=24000):
        """bone-heat weights on the dense mesh, at most four per vertex"""
        names = [b for b in s.bones if b != 'root']; v, f = simplify(s.V, s.F, tris); W = heat(v, f, s.bones, names); d, i = cKDTree(v).query(s.V, k=8, workers=8); w = np.maximum(1 - d / (d[:, -1:] + 1e-6), 1e-4) ** 2 / (d + 1e-3); W = (W[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1)
        if s.weights: W = s.weights(W, names)
        s.A['w'] = limit(np.maximum(W, 0)).astype('f4'); s.names = names

    # ---- skin
    def skin(s, name, fast=False):
        t0 = time.time(); s.tree(); size = s.sizes['tex'] // (2 if fast else 1); v, f = simplify(s.V, s.F, s.sizes['tris'], spots=s.spots); closed(v, f); vn0, = s.at(v, ['N'], U.vnormals(v, f)); vn0 = nrm(vn0); mi, fu, uv = unwrap(v, f, s.zoom, size); ch = comp_faces(fu, len(mi)); K = ch.max() + 1; v = v[mi]; f = fu; vn = vn0[mi]; g = rast.vnormals(v, f); vn = np.where((vn * U.vnormals_w(v, f, mi)).sum(1, keepdims=True) > .3, vn, U.vnormals_w(v, f, mi)); A = affine(v, uv, f, ch, K); print('  low', len(f), 'charts', K, '%.0fs' % (time.time() - t0), flush=True)
        tx = Texels(v, vn, f, uv, size); n, D, L, col, rough, hs, bare = s.at(tx.P, ['N', 'D', 'L', 'col', 'rough', 'hs', 'bare'], tx.N); n = nrm(n); bad = (n * tx.N).sum(1) < .2; n[bad] = tx.N[bad]; D = tangential(D, tx.N); ts = tx.size; H = {k: hair3t(tx.P, D, l, w, 40 + i, ts, m) for i, (k, l, w, m) in enumerate(s.hair)}
        a = H['streak']; k_ = np.clip(hs, 0, 1); col = col * (1 + k_ * (.42 * (a - .5) + .20 * (H['fine'] - .5)))[:, None]; rough = rough - .08 * (a - .5) * k_; col, rough, n = s.texel(tx, col, rough, n, H, L); side = np.cross(tx.N, D); hg = lambda X: sum(np.maximum(w, 2.3 * ts) * .15 * hair3t(X, D, l, w, 40 + i, ts, m) for i, (k, l, w, m) in enumerate(s.hair)); e = np.maximum(.0005, .8 * ts)[:, None]; dh = (hg(tx.P + side * e) - hg(tx.P - side * e)) / (2 * e[:, 0]); n = nrm(n - side * (np.clip(dh, -1.2, 1.2) * hs)[:, None]); print('  painted', len(n), '%.0fs' % (time.time() - t0), flush=True)
        aos = 1024 if size >= 2048 else 512; ta = Texels(v, vn, f, uv, aos); ao = ao_bake(v, f, vn, ta.P, ta.N); ao_i = np.asarray(Image.fromarray(ta.image(ao, 1., 12)[..., 0]).resize((size // 2, size // 2), Image.BILINEAR)); bc = tx.image(np.clip(col, .003, .85), .1, 24)[..., :3]; ro = tx.image(np.clip(rough, .05, 1), .6, 24)[..., 0]; nm = tx.image(tx.tangent(n), 0, 24); nm[(nm == 0).all(-1)] = (0, 0, 1)
        PT.paint_strip(bc, ro, s.eye_tex(), size, **s.patch); y0 = int(.94 * size); nm[y0:] = (0, 0, 1); ORM = np.stack([np.clip(.15 + .85 * ao_i, 0, 1), ro[::2, ::2], 0 * ao_i], 2); ORM[y0 // 2:, :, 0] = 1; cb = os.path.join(C, name); save(cb + '_BC.jpg', l2s(bc), 94); save(cb + '_NRM.jpg', nm * .5 + .5, 95); save(cb + '_ORM.jpg', ORM, 92); sk = dict(v=v, n=vn, uv=uv, f=f, ch=ch, A=A); np.savez(cb + '_skin.npz', **sk); print('  skin', name, '%.0fs' % (time.time() - t0), flush=True); return sk
    def texel(s, tx, col, rough, n, H, L): return col, rough, n

    def spec(s, sk):
        """bind-pose fields at the vertices of a skin"""
        n = nrm(sk['n']); q = s.at(sk['v'], ['w'], n); w = limit(q[0]); return w

    def eyeparts(s, lod=0):
        """balls, lashes: ((v,n,f,uv), bone)"""
        o = []; cu, cv, r = PT.PATCH['eye']
        for e in s.eyes:
            v, n, f, xy = e.ball(*((20,) if lod == 0 else (9,) if lod == 1 else (4,))); o.append(((v, n, f, np.stack([cu + r * .97 * xy[:, 0] * np.sign(e.f[0]), cv + r * .97 * xy[:, 1]], 1)), 'head'))
        return o
    def parts(s, rng, lod): return s.eyeparts(lod)

    # ---- coat
    def groom(s, sk, budget, lod=0, seed=3, rig=None, w=None, check=True, dens=1.):
        """cards rooted on skin sk (bind pose). rig: pose them; the hair is then combed in the pose (gravity, flattening on the ground). field cl: the way a scan's open mouth has to go to shut"""
        long_ = int(budget * s.lockshare) if 'LL' in s.A and w is not None else 0; budget -= long_; rng = np.random.default_rng(seed); v, vn, f = sk['v'], sk['n'], sk['f']; ce = v[f].mean(1); fn = nrm(vn[f].mean(1)); L, W, cov, bare = s.at(ce, ['L', 'W', 'cov', 'bare'], fn); sg = s.seg(L, lod); no = (bare > .5) | (L < s.lodL[lod]); a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 2; d = np.where(no, 0, cov / (L * W)); d = d * (1 - s.under * S(.03, .05, s.at(ce, ['LL'], fn)[0])) if long_ else d; tot = (a * d * sg * 2).sum(); k = min(1.6, budget / tot); ws = float(np.clip(k ** -.5, .8, s.wsmax[lod])); d = d * k; n = int((a * d).sum())
        P, N, fi, b = coat.even(v, f, vn, d, n, rng); keys = ['L', 'W', 'bare', 'D', 'lift', 'row'] + [q for q in ('droop', 'curl', 'roll', 'hug', 'bend', 'hold', 'sink') if q in s.A]; q = s.at(P, keys, N); keep = (q[2] < .45) & (q[0] > .8 * s.lodL[lod]); P, N, fi, b = P[keep], N[keep], fi[keep], b[keep]; q = {k_: a_[keep] for k_, a_ in zip(keys, q)}; n = len(P); L = q['L'] * rng.uniform(*s.jl, n); W = q['W'] * ws * rng.uniform(.8, 1.25, n); D = tangential(q['D'], N); D = nrm(D + tangential(rng.normal(size=(n, 3)), N) * s.scatter); c = np.cumsum(np.maximum(q['row'], 0), 1); row = (rng.random(n)[:, None] * c[:, -1:] > c).sum(1).clip(0, s.nrow - 1); root = P; pv, pn = sk.get('vc', v), sk.get('nc', vn); P = P + s.at(P, ['cl'], N)[0] if 'cl' in s.A else P; wr = (w[f[fi]] * b[..., None]).sum(1) if w is not None else None; lift = q['lift']
        if rig is not None: P, N = dqs(rig, s.names, wr, P, N); _, D = dqs(rig, s.names, wr, root, D); N = nrm(N); D = tangential(D, N); pv, pn = dqs(rig, s.names, w, v, vn); D, L, lift = s.repose(P, N, D, L, lift, root)
        gp = coat.surface_points(pv, f, nrm(pn), s.fstep); fd = coat.Field(*gp, h=s.fh, pad=max(.03, L.max() * .9, .045 if long_ else 0)); seg = s.seg(L, lod); kw = dict(s.card_kw); [kw.__setitem__(k_, q[k_]) for k_ in ('droop', 'curl', 'roll', 'hug', 'bend', 'hold', 'sink') if k_ in q]; print('  cards', n, 'tris', int(seg.sum() * 2), 'coverage x%.2f' % (k * ws), flush=True); cv, cn, cu, cf, ci = coat.cards(fd, P, N, D, L, W, lift, seg, rng, row, s.nrow, s.cols, **kw)
        o = dict(v=cv, n=cn, uv=cu, f=cf, root=root[ci], id=ci)
        if wr is not None: o['w'] = wr[ci]
        if long_:
            e = LK.grow(s, sk, long_, rng, fd, lod, rig, w, dqs, s.lockq['static' if rig is not None else lod]); k = len(o['v']); o = dict(v=np.concatenate([o['v'], e['v']]), n=np.concatenate([o['n'], e['n']]), uv=np.concatenate([o['uv'], e['uv']]), f=np.concatenate([o['f'], e['f'] + k]), root=np.concatenate([o['root'], e['root']]), id=np.concatenate([o['id'], e['id'] + n]), **(dict(w=np.concatenate([o['w'], e['w']])) if 'w' in o else {}))
        if check: ff = ~no; ln = L.max() if rig is not None else s.at(ce[ff], ['L'])[0]; cc = ce if rig is None and 'vc' not in sk else pv[f].mean(1); coat.coverage(cc[ff], np.broadcast_to(ln, ff.sum()), o['v'], o['f'], (.006, .03, .08)[lod])
        return o
    def repose(s, P, N, D, L, lift, root): return D, L, lift
    def seg(s, L, lod): return (np.where(L < .010, 1, np.where(L < .016, 2, np.where(L < .045, 3, 4))) if lod == 0 else np.where(L < .05, 1, 2)).astype(int)

    # ---- files
    def static(s, path, name, tex, budget, pose=None, seed=3, flat=None, extra=None):
        """one posed glb: skin, parts, coat"""
        z = np.load(os.path.join(C, tex + '_skin.npz')); sk = {k: z[k] for k in z.files}; sk = lod_mesh(sk, s.sizes['static'], s.spots) if 'static' in s.sizes else sk; w = s.spec(sk); rig = None
        if pose: rig = Rig(s.bones); pose(rig)
        c = s.groom(sk, budget, 0, seed, rig, w, check=False); L = [dict(sk)]; pv, pn = (sk['v'], sk['n']) if rig is None else dqs(rig, s.names, w, sk['v'], sk['n']); L[0].update(v=pv, n=nrm(pn))
        for (v, n, f, u), bone in s.parts(np.random.default_rng(11), 0):
            if rig is not None: M = rig.M[bone]; v, n = v @ M[:3, :3].T + M[:3, 3], n @ M[:3, :3].T
            L.append(dict(v=v, n=n, uv=u, f=np.asarray(f)))
        a = merge(L); P = [dict(v=a['v'], n=a['n'], uv=a['uv'], f=a['f'], mat=0), dict(v=c['v'], n=c['n'], uv=c['uv'], f=c['f'], mat=1)]
        if flat is not None: [q.__setitem__('v', flat(q['v'])) for q in P]
        cb = os.path.join(C, tex); mats = [dict(name=name + '_skin', bc=cb + '_BC.jpg', nr=cb + '_NRM.jpg', orm=cb + '_ORM.jpg'), dict(name=name + s.slot, bc=s.atlas + '_BaseColor.png', nr=s.atlas + '_Normal.png', orm=s.atlas + '_ORM.png', mask=True, cut=.35)]; glb.write(path, name, P, mats); V = np.concatenate([q['v'] for q in P]); print('DATA', os.path.basename(path), 'tris', [len(q['f']) for q in P], 'bounds', V.min(0).round(3), V.max(0).round(3), 'MB %.1f' % (os.path.getsize(path) / 1e6), flush=True)

    def trim(s, sk): return sk
    def lods(s, key, name, tex, mats, skin_tris=(18000, 7000, 2400), total=(59000, 20000, 6500)):
        """cache/<key>_LOD<n>.npz for fbx_out.py"""
        z = np.load(os.path.join(C, tex + '_skin.npz')); sk0 = {k: z[k] for k in z.files}
        for l in (0, 1, 2):
            sk = lod_mesh(sk0, skin_tris[l], s.spots); sk['w'] = s.spec(sk); sk = s.trim(sk); L = [sk]
            for (v, n, f, u), bone in s.parts(np.random.default_rng(11), l): w = np.zeros((len(v), len(s.names))); [w.__setitem__((slice(None), s.names.index(b_)), k_) for b_, k_ in (bone.items() if isinstance(bone, dict) else ((bone, 1),))]; L.append(dict(v=v, n=n, uv=u, f=np.asarray(f), w=w))
            L[0] = dict(sk, v=sk.get('vc', sk['v']), n=sk.get('nc', sk['n'])); a = merge(L); a['w'] = np.concatenate([q['w'] for q in L]); c = s.groom(sk, total[l] - len(a['f']), l, w=sk['w']); s.npz(key, name, l, a, c, mats)
    def npz(s, key, name, l, a, c, mats):
        b = s.bones; ns = list(b); np.savez(os.path.join(C, f'{key}_LOD{l}.npz'), name=name, mats=mats, bones=ns, parents=[b[n][2] or '' for n in ns], heads=[b[n][0] for n in ns], tails=[b[n][1] for n in ns], names=s.names, v=np.concatenate([a['v'], c['v']]).astype('f4'), n=nrm(np.concatenate([a['n'], c['n']])).astype('f4'), uv=np.concatenate([a['uv'], c['uv']]).astype('f4'), f=np.concatenate([a['f'], c['f'] + len(a['v'])]).astype('i4'), m=np.r_[np.zeros(len(a['f']), 'i4'), np.ones(len(c['f']), 'i4')], w=np.concatenate([a['w'], c['w']]).astype('f4'))

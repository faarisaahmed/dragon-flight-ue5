"""Quadruped, sculpt to game files (numpy and numba; Blender only writes the FBX in fbx_out.py).
 skin(): sculpt -> master mesh, charts, colour, normal and roughness painted per texel on the exact surface
 weights(): bone heat. Rig: the pose helpers of shots.py without Blender. dqs(): volume-keeping skinning
 groom(): cards from the species' fields. A species is a module object with: kind, p, sculpt(h), bones, tex size, fields(P,N,mk), nofur(P,N,mk), classes(P,N,mk), ROWCOL,
 paint(P,N,mk,col,rough,H), WIDTH(L), SEG(L), eye, parts(rng, lod), atlas prefix, head/jaw/ear weights."""
import math, os, sys, time, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sd import *; import coat, glb, quad as Q, parts as PT, rast
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C = os.path.join(ROOT, 'Data/Photoreal/_cache/mammals'); OUT = os.path.join(ROOT, 'Data/Photoreal/Animals')
refl = lambda P: P * [1, 0, 1] + np.abs(P) * [0, 1, 0]


class Guides:
    """rows (pos, dir, length mm, lift deg), mirrored; inverse-distance blended"""
    def __init__(s, rows, power=5.):
        R = []
        for p, d, *k in rows:
            p, d = np.array(p, float), nrm(np.array(d, float)); R.append((*p, *d, *k))
            if abs(p[1]) > 1e-6: R.append((p[0], -p[1], p[2], d[0], -d[1], d[2], *k))
        s.a = np.array(R); s.pw = power
    def __call__(s, P): D, r = _guide(np.ascontiguousarray(P, 'f8'), s.a, s.pw); return nrm(D), r


@njit(parallel=True, fastmath=True, cache=True)
def _guide(P, A, pw):
    k = A.shape[1] - 6; D = np.zeros((len(P), 3)); R = np.zeros((len(P), k))
    for i in prange(len(P)):
        t = 0.
        for j in range(len(A)):
            d = (P[i, 0] - A[j, 0]) ** 2 + (P[i, 1] - A[j, 1]) ** 2 + (P[i, 2] - A[j, 2]) ** 2; w = (d + 1e-6) ** (-pw / 2); t += w
            for c in range(3): D[i, c] += w * A[j, 3 + c]
            for c in range(k): R[i, c] += w * A[j, 6 + c]
        for c in range(k): R[i, c] /= t
    return D, R


def tangential(D, N): return nrm(D - (D * N).sum(1, keepdims=True) * N)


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


def lod_mesh(sk, tris, S_):
    """a coarser skin on the master's texture"""
    from scipy.spatial import cKDTree
    v0, inv = np.unique(sk['v'].round(6), axis=0, return_inverse=True); f0 = inv.ravel()[sk['f']]; f0 = f0[(f0[:, 0] != f0[:, 1]) & (f0[:, 1] != f0[:, 2]) & (f0[:, 0] != f0[:, 2])]; v, f = simplify(v0, f0, tris, spots=face_spots(S_.p)); ce = sk['v'][sk['f']].mean(1); fn = nrm(np.cross(sk['v'][sk['f'][:, 1]] - sk['v'][sk['f'][:, 0]], sk['v'][sk['f'][:, 2]] - sk['v'][sk['f'][:, 0]])); t = cKDTree(np.c_[ce, fn * .01]); g = v[f]; n = nrm(np.cross(g[:, 1] - g[:, 0], g[:, 2] - g[:, 0])); w = np.zeros((len(f), 7), int)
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


def tuck(p, e, gap=.0009):
    """push every part of an eyeball that is outside the lid opening under the skin; the skull falls away behind the ball and would let it through"""
    v, n, f, uv = e; v = np.array(v, float); hid = Q.marks(v, p)[:, 0] > .0010; on = project(Q.quad, v, p, 8); g = nrm(grad(Q.quad, on, p, .0006)); d = ((v - on) * g).sum(1); k = hid & (d > -gap); v[k] = on[k] - g[k] * gap; return v, n, f, uv


def eye_clear(v, f, marks):
    """inside the lid opening the skin must lie behind the ball, else the eye is a patch of hide"""
    r = np.random.default_rng(1).dirichlet((1, 1, 1), 12); m = marks(np.einsum('sb,tbk->tsk', r, v[f]).reshape(-1, 3)); i = m[:, 0] < -.0012; bad = i & (m[:, 1] > -.0002); print('  eye opening: samples', int(i.sum()), 'in front of the ball', int(bad.sum()), flush=True); assert i.sum() > 50 and bad.sum() <= .005 * i.sum(), 'skin covers the eye'
def closed(v, f):
    """the welded body must have no open edge"""
    inv = np.unique(v.round(5), axis=0, return_inverse=True)[1].ravel(); W = inv[f]; W = W[(W[:, 0] != W[:, 1]) & (W[:, 1] != W[:, 2]) & (W[:, 0] != W[:, 2])]; e = np.sort(np.r_[W[:, [0, 1]], W[:, [1, 2]], W[:, [2, 0]]], 1); c = np.unique(e, axis=0, return_counts=True)[1]; print('  open edges', int((c == 1).sum()), flush=True); assert (c == 1).sum() <= 4, 'the body has a hole'


def rowcol(path, rows=8):
    """linear mean colour of the solid texels of each atlas row (row 0 is the bottom row): the skin under a card has the colour of the card"""
    a = np.asarray(Image.open(path + '_BaseColor.png').convert('RGBA'), 'f4')[::-1] / 255; h = a.shape[0] // rows; o = []
    for i in range(rows): c = a[i * h:(i + 1) * h]; c = c[c[..., 3] > .35][:, :3]; o.append(np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4).mean(0))
    return np.array(o)


def face_spots(p):
    """eyes, nose and lips keep small triangles"""
    s = p[14][5]; E = Q.world(p, p[7][0]); N = Q.world(p, p[9][:, :3].mean(0) * [1, 0, 1]); return [(E * [1, sg, 1], .024 * s ** .6, 2.6) for sg in (1, -1)] + [(N, .034 * s, 2.2)] + ([(Q.world(p, np.array([u, .020, Q.mouth_z(u, p[10])])) * [1, sg, 1], .020, 1.9) for u in (.012, .046) for sg in (1, -1)] if p[14][8] > 0 else []) # lips that open


def skin(S_, size=4096, fast=False, tris=60000, name=None):
    t0 = time.time(); p = S_.p; name = name or S_.kind; v, f = S_.sculpt(1.35 if fast else 1.); print(name, 'sculpt', len(f), '%.0fs' % (time.time() - t0), flush=True); v, f = simplify(v, f, tris, spots=face_spots(p)); v = project(Q.quad, v, p, 5); N0 = nrm(grad(Q.quad, v, p, .0008)); s = p[14][5]; closed(v, f); eye_clear(v, f, lambda X: Q.marks(X, p))
    def zoom(P): m = Q.marks(P, p); near = np.where(m[:, 11] < .2 * s, 1., 0.); return 1 + near * (.9 * S(-.10 * s, -.03 * s, m[:, 4]) + 1.1 * S(.045 * s, .012 * s, np.where(m[:, 1] < .06, m[:, 0], 1)) + .5 * S(.03 * s, .006 * s, m[:, 2])) + S_.zoom(P, m)
    mi, fu, uv = unwrap(v, f, zoom, size); ch = comp_faces(fu, len(mi)); K = ch.max() + 1; v = v[mi]; f = fu; vn = rast.vnormals(v, f); g = nrm(N0[mi]); vn = np.where((vn * g).sum(1, keepdims=True) > .5, g, vn); A = affine(v, uv, f, ch, K); print('  low', len(f), 'charts', K, '%.0fs' % (time.time() - t0), flush=True)
    tx = Texels(v, vn, f, uv, size); P = project(Q.quad, tx.P, p, 3, maxd=.003); n = nrm(grad(Q.quad, P, p, .0004)); bad = (n * tx.N).sum(1) < .2; n[bad] = tx.N[bad]; mk = Q.marks(P, p); D, L, lift = S_.fields(P, tx.N, mk); D = tangential(D, tx.N); q = S_.hair; ts = tx.size; H = {k: hair3t(P, D, l, w, 40 + i, ts, m) for i, (k, l, w, m) in enumerate(q)}
    W = S_.classes(P, tx.N, mk); RC = rowcol(S_.atlas); own = list(getattr(S_, 'OWN', ())); RC[own] = np.asarray(S_.ROWCOL)[own]; col = W @ RC; a = H['streak']; col = col * (.62 + .55 * a + .22 * H['fine'])[:, None]; rough = .72 - .10 * (a - .5); hs = np.ones(len(P)); col, rough, hs = S_.paint(P, tx.N, mk, col, rough, hs, H); print('  painted', len(P), '%.0fs' % (time.time() - t0), flush=True)
    side = np.cross(tx.N, D); hg = lambda X, sg=1: sum(np.maximum(w, 2.3 * ts) * .15 * hair3t(X, D, l, w, 40 + i, ts, m) for i, (k, l, w, m) in enumerate(q)); e = np.maximum(.0005, .8 * ts)[:, None]; dh = (hg(P + side * e) - hg(P - side * e)) / (2 * e[:, 0]); n = nrm(n - side * (np.clip(dh, -1.2, 1.2) * hs)[:, None])
    from seal_build import ao_bake, save
    aos = 1024 if size >= 2048 else 512; ta = Texels(v, vn, f, uv, aos); ao = ao_bake(v, f, vn, ta.P, ta.N); ao_i = np.asarray(Image.fromarray(ta.image(ao, 1., 12)[..., 0]).resize((size // 2, size // 2), Image.BILINEAR)); bc = tx.image(np.clip(col, .003, .85), .1, 24)[..., :3]; ro = tx.image(rough, .6, 24)[..., 0]; nm = tx.image(tx.tangent(n), 0, 24); nm[(nm == 0).all(-1)] = (0, 0, 1)
    PT.paint_strip(bc, ro, S_.eye_tex(), size, **S_.patch); y0 = int(.94 * size); nm[y0:] = (0, 0, 1); ORM = np.stack([np.clip(.15 + .85 * ao_i, 0, 1), ro[::2, ::2], 0 * ao_i], 2); ORM[y0 // 2:, :, 0] = 1; cb = os.path.join(C, name); save(cb + '_BC.jpg', l2s(bc), 94); save(cb + '_NRM.jpg', nm * .5 + .5, 95); save(cb + '_ORM.jpg', ORM, 92); sk = dict(v=v, n=vn, uv=uv, f=f, ch=ch, A=A); np.savez(cb + '_skin.npz', **sk); print('  skin', '%.0fs' % (time.time() - t0), flush=True); return sk


def comp_faces(f, n):
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    return connected_components(coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (n, n)), directed=False)[1][f[:, 0]]


def groom(S_, sk, budget, lod=0, seed=3, dens=None, check=True):
    """cards rooted on the skin sk (the mesh they will be shown with). budget: card triangles"""
    v, vn, f = sk['v'], sk['n'], sk['f']; rng = np.random.default_rng(seed); p = S_.p; fc = v[f].mean(1); fn = nrm(vn[f].mean(1)); mk = Q.marks(fc, p); D, L, lift = S_.fields(fc, fn, mk); no = S_.nofur(fc, fn, mk); no = no | (L < (0, .012, .016)[lod]) # far away short hair is paint, the cards go to the long coat
    W, cov = S_.width(L, fc, fn, mk); sg = S_.seg(L, lod); a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 2; d = np.where(no, 0, cov / (L * W)); tot = (a * d * sg * 2).sum(); k = budget / tot; ws = float(np.clip(k ** -.5, .8, (2.4, 2.4, 4.5)[lod])); d = d * k; n = int((a * d).sum())
    P, N, fi, b = coat.scatter(v, f, vn, d, n, rng); mk = Q.marks(P, p); keep = ~S_.nofur(P, N, mk) & (S_.fields(P, N, mk)[1] >= (0, .010, .013)[lod]); P, N, fi, b, mk = P[keep], N[keep], fi[keep], b[keep], mk[keep]; n = len(P); D, L, lift = S_.fields(P, N, mk); W, _ = S_.width(L, P, N, mk); D = D + tangential(rng.normal(size=(n, 3)), N) * S_.scatter; jl = rng.uniform(*S_.jl, n); row, L, W, kw = S_.card(P, N, mk, L, W, rng); L = L * jl; W = W * ws * rng.uniform(.8, 1.25, n); gp = coat.surface_points(v, f, vn, S_.fstep); fd = coat.Field(*gp, h=S_.fh, pad=max(.03, L.max() * .9)); seg = S_.seg(L, lod); print('  cards', n, 'tris', int(seg.sum() * 2), 'coverage x%.2f' % (k * ws), flush=True)
    cv, cn, cu, cf, ci = coat.cards(fd, P, N, D, L, W, lift, seg, rng, row, 8, 8, **kw)
    if check: ff = ~no; ln = S_.fields(fc[ff], fn[ff], Q.marks(fc[ff], p))[1]; coat.coverage(fc[ff], ln, cv, cf, (.004, .02, .05)[lod])
    return dict(v=cv, n=cn, uv=cu, f=cf, root=P[ci])


# ---- skeleton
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


class Weights:
    def __init__(s, S_, sk):
        from scipy.spatial import cKDTree
        v0, inv = np.unique(sk['v'].round(6), axis=0, return_inverse=True); f0 = inv.ravel()[sk['f']]; f0 = f0[(f0[:, 0] != f0[:, 1]) & (f0[:, 1] != f0[:, 2]) & (f0[:, 0] != f0[:, 2])]; v, f = simplify(v0, f0, 22000); s.names = [b for b in S_.bones if b != 'root']; W = heat(v, f, S_.bones, s.names); s.W = W; s.t = cKDTree(v); s.S = S_
    def __call__(s, P): d, i = s.t.query(P, k=10); w = np.maximum(1 - d / (d[:, -1:] + 1e-6), 1e-4) ** 2 / (d + 1e-3); P = np.asarray(P, float); return limit(s.S.fix_weights(P, Q.marks(P, s.S.p), (s.W[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1), s.names)) # lips and ears are decided on the vertex itself, never blended across the gap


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


def assemble(S_, sk, budget, lod, wt, seed=3, dens=None):
    """skin + parts, cards, weights of both"""
    rng = np.random.default_rng(11); P = S_.parts(rng, lod); names = wt.names; vs = [dict(sk, w=wt(sk['v']))]
    for (v, n, f, u), bone in P: w = np.zeros((len(v), len(names))); w = wt(np.repeat(v.mean(0)[None], len(v), 0)) if bone is None else w; (None if bone is None else w.__setitem__((slice(None), names.index(bone)), 1.)); vs.append(dict(v=v, n=n, uv=u, f=np.asarray(f), w=w))
    a = merge(vs); a['w'] = np.concatenate([q['w'] for q in vs]); c = groom(S_, sk, budget, lod, seed); c['w'] = wt(c['root']); return a, c


def write_glb(path, name, S_, a, c, tex, rig=None, names=None, flat=None, half=False):
    P = []
    for q, m in ((a, 0), (c, 1)): v, n = (q['v'], q['n']) if rig is None else dqs(rig, names, q['w'], q['v'], q['n']); v = v if flat is None else flat(v); P.append(dict(v=v, n=nrm(n), uv=q['uv'], f=q['f'], mat=m))
    cb = os.path.join(C, tex); mats = [dict(name=name + '_skin', bc=cb + '_BC.jpg', nr=cb + '_NRM.jpg', orm=cb + '_ORM.jpg'), dict(name=name + S_.fur_slot, bc=S_.atlas + '_BaseColor.png', nr=S_.atlas + '_Normal.png', orm=S_.atlas + '_ORM.png', mask=True, cut=.35)]; glb.write(path, name, P, mats); V = np.concatenate([q['v'] for q in P]); print('DATA', os.path.basename(path), 'tris', [len(q['f']) for q in P], 'bounds', V.min(0).round(3), V.max(0).round(3), 'MB %.1f' % (os.path.getsize(path) / 1e6), flush=True)


def write_npz(path, name, S_, a, c, names, mats):
    b = S_.bones; ns = list(b); np.savez(path, name=name, mats=mats, bones=ns, parents=[b[n][2] or '' for n in ns], heads=[b[n][0] for n in ns], tails=[b[n][1] for n in ns], names=names, v=np.concatenate([a['v'], c['v']]).astype('f4'), n=nrm(np.concatenate([a['n'], c['n']])).astype('f4'), uv=np.concatenate([a['uv'], c['uv']]).astype('f4'), f=np.concatenate([a['f'], c['f'] + len(a['v'])]).astype('i4'), m=np.r_[np.zeros(len(a['f']), 'i4'), np.ones(len(c['f']), 'i4')], w=np.concatenate([a['w'], c['w']]).astype('f4'))

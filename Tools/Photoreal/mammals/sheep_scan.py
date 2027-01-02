"""The naked sheep (ewe, ram, lamb): the scanned mouflon's head (Marek Simonik) on a primitive short-tailed sheep's body (body and legs: goat model by hendrikReyneke, re-proportioned),
real cloven claws, one watertight surface. raw() caches the fused animal; shape(kind) gives the re-proportioned one with its joints and eyes."""
import os, sys, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import scans, fuse as U
from fuse import S, nrm, Eye
C = os.path.join(scans.ROOT, 'Data/Photoreal/_cache/mammals')
G = 1.12  # goat model -> bare ewe, withers about 0.60 m
g = lambda px, py, y=0.: (G * (.05 + (px - 550) * .00103), G * y, G * (.36 - (py - 360) * .00103))  # read off a side view of the body
HEAD = dict(s=.97, pitch=np.radians(21), eye=np.array(g(985, 152)))  # where the eye axis sits, nose turned down
J0 = dict(pelvis=g(285, 262), spine_01=g(400, 262), spine_02=g(530, 266), chest=g(655, 262), neck_01=g(775, 285), neck_02=g(862, 215), head=g(935, 160), head_t=g(1068, 268), jaw=g(962, 205), jaw_t=g(1040, 285), tail_01=g(228, 268), tail_02=g(208, 320), tail_t=g(206, 385),
          scapula=g(700, 262, .055), upperarm=g(742, 398, .072), forearm=g(676, 440, .062), hand=g(692, 556, .056), toe_f=g(690, 654, .055), toe_f_t=g(726, 698, .055), thigh=g(290, 320, .058), shin=g(350, 440, .080), foot=g(238, 528, .054), toe_h=g(252, 648, .055), toe_h_t=g(286, 698, .055), ear=(0, 0, 0), ear_t=(0, 0, 0))
CHAIN = [('pelvis', 'spine_01', 'root'), ('spine_01', 'spine_02', 'pelvis'), ('spine_02', 'chest', 'spine_01'), ('chest', 'neck_01', 'spine_02'), ('neck_01', 'neck_02', 'chest'), ('neck_02', 'head', 'neck_01'), ('head', 'head_t', 'neck_02'), ('jaw', 'jaw_t', 'head'), ('tail_01', 'tail_02', 'pelvis'), ('tail_02', 'tail_t', 'tail_01')]
SIDE = [('ear', 'ear_t', 'head'), ('scapula', 'upperarm', 'chest'), ('upperarm', 'forearm', 'scapula'), ('forearm', 'hand', 'upperarm'), ('hand', 'toe_f', 'forearm'), ('toe_f', 'toe_f_t', 'hand'), ('thigh', 'shin', 'pelvis'), ('shin', 'foot', 'thigh'), ('foot', 'toe_h', 'shin'), ('toe_h', 'toe_h_t', 'foot')]


def bones(j):
    B = {'root': (np.zeros(3), np.array([0, 0, .1]), None)}
    for a, b, p in CHAIN: B[a] = (np.array(j[a], float), np.array(j[b], float), p)
    for s, k in (('l', 1), ('r', -1)):
        for a, b, p in SIDE: B[a + '_' + s] = (np.array(j[a], float) * [1, k, 1], np.array(j[b], float) * [1, k, 1], p if p in ('chest', 'pelvis', 'head') else p + '_' + s)
    return B


def to_world(P, n=False):
    """aligned mouflon frame -> body frame"""
    c, s = np.cos(HEAD['pitch']), np.sin(HEAD['pitch']); R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]); return P @ R.T if n else (P - [-.0487, 0, .0518]) @ R.T * HEAD['s'] + HEAD['eye']


def from_world(P):
    c, s = np.cos(HEAD['pitch']), np.sin(HEAD['pitch']); R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]); return (P - HEAD['eye']) / HEAD['s'] @ R + [-.0487, 0, .0518]


def mouflon():
    """the scan turned to its own plane of symmetry (nose +X), cached"""
    p = os.path.join(C, 'mouflon_aligned.npz')
    if not os.path.exists(p):
        V, F, K = scans.load('mouflon'); V = np.stack([-V[:, 1], V[:, 0], V[:, 2]], 1); y = nrm(np.array([.02642611, .99954308, -.01467289])); x = nrm(np.cross(y, [0, 0, 1.])); R = np.stack([x, y, np.cross(x, y)]); np.savez(p, V=(V - [-.00996054, .04806291, -.27645563]) @ R.T, F=F, K=K)
    z = np.load(p); return z['V'], z['F'], z['K']


def cleft(P, N, V, F, yc, x0, x1, top):
    """two claws out of one hoof: a wedge between them, open to the front and to the ground. P, N points of the hoof; V, F its closed mesh"""
    import trimesh; w = lambda x, z: (.0004 + .0046 * np.clip((x - x0) / (x1 - x0), 0, 1) ** .8) * np.sqrt(np.clip(1.02 - z / top, 0, 1)); dep = lambda x, z: x > x0 + .010 * np.clip(z / top, 0, 1) ** 2
    k = (np.abs(P[:, 1] - yc) < w(P[:, 0], P[:, 2])) & dep(P[:, 0], P[:, 2]) & (P[:, 2] < top); P, N = P[~k], N[~k]; X, Z = np.meshgrid(np.arange(x0, x1, .0009), np.arange(.0004, top, .0009)); X, Z = X.ravel(), Z.ravel(); q = dep(X, Z); X, Z = X[q], Z[q]; r = trimesh.ray.ray_pyembree.RayMeshIntersector(trimesh.Trimesh(V, F, process=False)) if hasattr(trimesh.ray, 'ray_pyembree') else trimesh.Trimesh(V, F, process=False).ray; o = np.stack([X, 0 * X + yc, Z], 1); ins = np.ones(len(o), bool)
    for d in ((1, 0, 0.), (0, 1, 0.), (0, -1, 0.)): ins &= r.intersects_any(o, np.tile(d, (len(o), 1)))
    o = o[ins]; h = w(o[:, 0], o[:, 2]); L = [(P, N)] + [(o + np.stack([0 * h, sg * h, 0 * h], 1), np.tile([.12, -sg, 0.], (len(o), 1))) for sg in (1, -1)]; return np.concatenate([q[0] for q in L]), nrm(np.concatenate([q[1] for q in L]))


def raw():
    p = os.path.join(C, 'sheep_raw.npz')
    if os.path.exists(p): z = np.load(p); return {k: z[k] for k in z}
    P, N, K, T = [], [], [], []; add = lambda p_, n_, c_, t_: (P.append(p_), N.append(n_), K.append(c_), T.append(np.full(len(p_), t_)))
    # head, both real halves; holes of one side filled from the other
    V, F, Kc = mouflon(); Nv = U.vnormals(V, F); x, y, z = V.T; jaw = np.interp(x, [-.13, -.03, .0, .05], [-.012, -.052, -.075, -.075]); horn = ((z > .080) & (np.abs(y) > .012) & (x < -.018)) | (z > .086) | ((np.abs(y) > .050) & (z > .080) & (x < -.03)); earzone = (np.abs(y) > .0715) & (x < -.080) & (z > .015); face = (x > -.118) & (np.abs(y) < .080) & (z > jaw) & ~horn & ~earzone & ~((y > .040) & (x < -.030) & (z > -.045)) & ~((y < -.066) & (x < -.066) & (z > .02))
    p1, n1, c1 = U.thin(V[face], Nv[face], .0006, Kc[face]); ok = n1[:, 1] * np.sign(p1[:, 1]) > -.5; p1, n1, c1 = p1[ok], n1[ok], c1[ok]; m = np.array([1, -1, 1.]); r = p1[:, 1] < 0; d = cKDT(p1).query(p1[r] * m)[0]; f = d > .0035; p1, n1, c1 = np.r_[p1, (p1[r] * m)[f]], np.r_[n1, (n1[r] * m)[f]], np.r_[c1, c1[r][f]]; add(to_world(p1), to_world(n1, 1), c1, 1)
    # ear: the scanned inside, a back 3-4 mm behind it; both sides from the good one
    e = (y < -.0715) & (y > -.16) & (x < -.080) & (x > -.135) & (z > .015) & (z < .128) & ~((z > .088 + .0 * y) & (y > -.075)); Ve, Fe, Ke, Ne = U.keep(V, F, e, Kc, Nv); ne = len(Ve)
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    cc = connected_components(coo_matrix((np.ones(len(Fe) * 2), (np.r_[Fe[:, 0], Fe[:, 1]], np.r_[Fe[:, 1], Fe[:, 2]])), (ne, ne)), directed=False)[1]; tip = np.argmin(np.linalg.norm(Ve - [-.10, -.125, .108], axis=1)); k = (cc == cc[tip]) & (Ne[:, 0] > .05); pe, n_e, ke = U.thin(Ve[k], Ne[k], .0008, Ke[k]); print('ear points', len(pe), pe.min(0), pe.max(0)); nb = nrm(n_e * [1, .6, .6]); back = pe - nb * .0036
    for sg in (np.ones(3), m): add(to_world(pe * sg), to_world(n_e * sg, 1), ke, 2); add(to_world(back * sg), to_world(-nb * sg, 1), ke, 3)
    # crown and nape where the horns hide the skull
    v, f = U.tube([(-.165, 0, .012), (-.135, 0, .034), (-.105, 0, .050), (-.070, 0, .058), (-.036, 0, .056)], np.array([(.036, .030), (.050, .038), (.055, .038), (.054, .034), (.046, .027)]), 40); q, n = U.sample(v, f, .002); k = (q[:, 2] > np.interp(q[:, 0], [-.14, -.08, -.05], [.040, .070, .078])) & (q[:, 0] < -.038); add(to_world(q[k]), to_world(n[k], 1), np.full((k.sum(), 3), .4), 1)
    # body and legs
    V, F, _ = scans.load('goat'); V = np.stack([-V[:, 1], V[:, 0], V[:, 2]], 1) * .7 / .22101; V, F = U.loop(V, F, 3); V = V * G; Nv = U.vnormals(V, F); hz = to_world(np.array([[-.135, 0, .0], [-.10, 0, -.10]])); x, y, z = V.T
    tail = (x < J0['tail_01'][0] - .004) & (z > J0['foot'][2] + .22); lim = np.interp(z, [.45, .56, .72], [.425, .435, .450]); body = ~tail & (x < lim) & (z > .054); p_, n_, = U.thin(V[body], Nv[body], .0028); ok = ~((np.abs(p_[:, 1]) < .02) & (p_[:, 0] > .30) & (p_[:, 2] < .40)); add(p_[ok], n_[ok], np.full((ok.sum(), 3), .4), 0)
    t = np.array([J0['tail_01'], J0['tail_02'], J0['tail_t']]) + [[.03, 0, .0], [0, 0, 0], [0, 0, 0]]; tt = np.linspace(0, 1, 12); t = np.stack([np.interp(tt, [0, .5, 1], t[:, i]) for i in range(3)], 1); v, f = U.tube(t, np.interp(tt, [0, .5, 1], [.024, .017, .007]), 24); q, n = U.sample(v, f, .0028); k = q[:, 0] < J0['tail_01'][0]; add(q[k], n[k], np.full((k.sum(), 3), .4), 0)
    # feet: the model's own hooves with dewclaws, split by a cleft
    f0 = z < .062; Vh, Fh = U.keep(V, F, z < .10)[:2]
    for sd in (1, -1):
        for fore in (1, 0):
            k = f0 & (y * sd > 0) & ((x > .1) == bool(fore)) & (z <= .054); q, n = V[k], Nv[k]; lo = q[:, 2] < .03; c = np.median(q[lo], 0); yc = (q[lo, 1].min() + q[lo, 1].max()) / 2; x1 = q[lo, 0].max(); x0 = x1 - .042; q, n = U.thin(q, n, .0011); q, n = cleft(q, n, V, F, yc, x0, x1 + .002, .034); add(q, n, np.full((len(q), 3), .2), 4)
    P, N, K, T = map(np.concatenate, (P, N, K, T)); print('points', len(P)); V, F = U.poisson(P, N, 11, samples=1.); print('poisson', len(V), len(F), V.min(0), V.max(0))
    h = from_world(V); x, y, z = h.T; ay = np.abs(y); crown = np.exp(-((x + .075) / .060) ** 6) * S(.066, .078, z) * S(.078, .066, ay); nape = S(.05, .0, np.abs(x + .145)) * (z > -.03); base = S(-.060, -.070, x) * S(.045, .055, ay) * S(.080, .070, ay) * S(-.03, -.01, z) * (x > -.17); V = U.smooth(V, F, np.maximum(crown, nape), 260, .7); seam = np.maximum((y > .030) * S(.012, .004, np.abs(x + .030)), (x < -.022) * (y > 0) * S(.012, .004, np.abs(y - .040))) * (z > -.055) * (z < .09); V = U.smooth(V, F, seam, 160, .6); V = U.smooth(V, F, np.maximum(base, S(.070, .078, ay) * (z > -.02) * (x < -.06) * .5), 40, .6); t = cKDT(P); d, i = t.query(V, k=5, workers=8); w = 1 / (d + 3e-4) ** 2; Kv = (K[i] * w[..., None]).sum(1) / w.sum(1, keepdims=True); tag = T[i[:, 0]]; np.savez(p, V=V, F=F.astype('i4'), K=Kv.astype('f4'), tag=tag.astype('i1'), gap=d[:, 0].astype('f4')); return raw()


def earturn(V, h, tag, deg, grow=1., half=.021):
    """ears of the raw animal: the scan's torn outline made a leaf (narrow at the base, pointed), lengthened, lowered about the base to `deg` over the horizontal; and how far each point is from the ear's outline"""
    th = np.radians(50); y, z = np.abs(h[:, 1]) - .072, h[:, 2] - .045; e = np.isin(tag, (2, 3)) & (y > -.002); a, c = y * np.cos(th) + z * np.sin(th), -y * np.sin(th) + z * np.cos(th); q = np.nonzero(e & (a > .004))[0]; A = a[q].max(); b = np.linspace(.004, A, 40); lo, hi = np.zeros(39), np.zeros(39)
    for k in range(39): m = q[(a[q] >= b[k]) & (a[q] <= b[k + 1])]; lo[k], hi[k] = (c[m].min(), c[m].max()) if len(m) > 4 else (lo[k - 1], hi[k - 1])
    from scipy.ndimage import gaussian_filter1d as gf
    bc = (b[1:] + b[:-1]) / 2; mid, hw = np.interp(a, bc, gf((lo + hi) / 2, 2)), np.maximum(np.interp(a, bc, gf((hi - lo) / 2, 1.2)), .003); t = np.clip(a / A, 0, 1); leaf = half * (.52 + .48 * S(0, .38, t)) * np.clip((1 - t) / .62, 0, 1) ** .62 + .0008; c2 = np.clip((c - mid) / hw, -1.05, 1.05) * leaf; w = S(.000, .012, a) * e; a2 = a * (1 + (grow - 1) * w); c2 = c * (1 - w) + c2 * w; r = np.radians(deg); y2, z2 = a2 * np.cos(r) - c2 * np.sin(r), a2 * np.sin(r) + c2 * np.cos(r); y3, z3 = y * (1 - w) + y2 * w, z * (1 - w) + z2 * w; o = h.copy(); o[:, 0] = np.where(e, h[:, 0] - .62 * np.maximum(y3 - .004, 0), h[:, 0]); sg = np.sign(h[:, 1]); o[:, 1] = np.where(e, sg * (.072 + np.minimum(y3, .004) + .80 * np.maximum(y3 - .004, 0)), h[:, 1]); o[:, 2] = np.where(e, .045 + z3, h[:, 2]); return to_world(o), np.where(w > .5, np.minimum((1 - np.abs(np.clip((c - mid) / hw, -1, 1))) * leaf, (1 - t) * A * .5), 1.)


def headness(h, V): return S(-.155, -.100, h[:, 0]) * S(-.150, -.095, h[:, 2]) * (V[:, 0] > .30)


def shape(kind, V, F):
    """the fused animal re-proportioned: V, bones, hx(P, vector=False) mouflon frame -> world, head scale"""
    from anim import heat, limit, between; from sd import simplify
    p = os.path.join(C, 'sheep_raw_w.npy'); B = bones(ears(J0)); names = [b for b in B if b != 'root']
    if not os.path.exists(p) or len(np.load(p, mmap_mode='r')) != len(V):
        v, f = simplify(V, F, 24000); W = heat(v, f, B, names); d, i = cKDT(v).query(V, k=8, workers=8); w = np.maximum(1 - d / (d[:, -1:] + 1e-6), 1e-4) ** 2 / (d + 1e-3); W = (W[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1); h = from_world(V); r = headness(h, V); q = [names.index(x) for x in ('head', 'jaw', 'ear_l', 'ear_r')]; W[:, q[0]] = W[:, q].sum(1); W[:, q[1:]] = 0; T = np.zeros_like(W); T[:, q[0]] = 1; W = W * (1 - r[:, None]) + T * r[:, None]; np.save(p, W.astype('f4'))
    W = np.load(p).astype(float); j = {k: np.array(v, float) for k, v in J0.items()}; s_, tl, leg, neck, hs, gt, gl, gn = dict(ewe=(1., .96, .90, .92, 1., 1.26, .92, 1.32), ram=(1.03, .95, .92, .88, 1.08, 1.22, .98, 1.45), lamb=(.545, .84, 1.27, 1.00, .645, .93, .95, .86))[kind]
    # trunk about the shoulder, legs from the ground, neck from its root, head from its joint
    ref = j['neck_01'][0]; lz = .40; o = {}
    for k, v in j.items():
        v = v.copy(); v[2] = np.where(v[2] < lz, v[2] * leg, v[2] + lz * (leg - 1)); v[0] = v[0] + (0 if v[0] > .1 else (v[0] - .1) * (tl - 1)); o[k] = v
    n0 = o['neck_01'].copy(); [o.__setitem__(k, n0 + (o[k] - n0) * neck) for k in ('neck_02', 'head')]; hd = o['head']; dz = J0['head']; [o.__setitem__(k, hd + (j[k] - np.array(dz)) * hs / s_) for k in ('head_t', 'jaw', 'jaw_t')]; o = {k: v * s_ for k, v in o.items()}; e0 = {k: np.array(v, float) for k, v in ears(J0).items()}; hw = lambda P: o['head'] + (P - np.array(dz)) * hs; o['ear'], o['ear_t'] = hw(e0['ear']), hw(e0['ear_t']); D = bones(o); g = {n: gt * s_ for n in ('pelvis', 'spine_01', 'spine_02', 'chest')}; g.update({n + '_' + q: gl * s_ for n in ('forearm', 'hand', 'toe_f', 'shin', 'foot', 'toe_h') for q in 'lr'}); g.update({n + '_' + q: gt * s_ for n in ('scapula', 'upperarm', 'thigh') for q in 'lr'}); g.update(neck_01=gn * s_, neck_02=gn * s_, tail_01=s_, tail_02=s_)
    V2 = np.zeros_like(V); i = names.index('head'); k = W[:, i] > 0; V2[k] = W[k, i, None] * hw(V[k]); rest = [n for n in names if n not in ('head', 'jaw', 'ear_l', 'ear_r')]; V2 += U.bonefit(V, W[:, [names.index(n) for n in rest]], rest, B, D, g); V2 /= W.sum(1, keepdims=True)
    h = from_world(V); V2 = U.smooth(V2, F, S(.995, .90, headness(h, V)) * S(.22, .30, V[:, 2]), 60, .6)
    if kind == 'lamb': # a lamb's face: short muzzle, domed forehead
        f = lambda P: lambface(P)
    else: f = lambda P: P
    def hx(P, vec=False):
        if vec: return to_world(P, True)
        return hw(to_world(f(P)))
    if kind == 'lamb': h = from_world(V); r = headness(h, V)[:, None]; V2 = V2 + r * (hw(to_world(f(h))) - hw(to_world(h)))
    lo = V2[V2[:, 2] < .1 * s_, 2].min(); V2[:, 2] -= lo; D = {k: (a - [0, 0, lo] if k != 'root' else a, b - [0, 0, lo] if k != 'root' else b, c) for k, (a, b, c) in D.items()}; hx2 = lambda P, vec=False: hx(P, True) if vec else hx(P) - [0, 0, lo]; return V2, D, hx2, hs * HEAD['s']


def lambface(h):
    x, y, z = h.T; m = S(-.045, .02, x); x2 = np.where(x > -.03, -.03 + (x + .03) * (1 - .36 * S(-.03, .03, x)), x); dome = np.exp(-((x + .045) / .045) ** 2) * S(.03, .09, z) * np.exp(-(y / .045) ** 2); y2 = y * (1 - .20 * m - .05 * S(-.12, -.05, x)); low = np.minimum(z + .010, 0) * S(-.06, .0, x); return np.stack([x2, y2, z * (1 - .10 * m) + .013 * dome - .004 * m - .26 * low], 1)


def ears(j): j = dict(j); j['ear'] = to_world(np.array([-.098, .076, .040])); j['ear_t'] = to_world(np.array([-.105, .140, .100])); return j


def cKDT(P):
    from scipy.spatial import cKDTree; return cKDTree(P)


if __name__ == '__main__':
    import pv; z = raw(); o = sys.argv[1]; V, F, K = z['V'], z['F'].astype('i8'), z['K'] ** 1.6
    pv.sheet([(V, F, None)], o + '_a.jpg', views=('side', 'front', 'back', '3q'), size=(640, 520), cols=2); e = HEAD['eye']; pv.sheet([(V, F, K), (V, F, None)], o + '_b.jpg', views=('side', 'front', ((-.8, -.6, .5), None)), size=(560, 480), box=(e[0] - .13, -.13, e[2] - .15, e[0] + .13, .13, e[2] + .10)); t = J0['toe_f_t']; pv.sheet([(V, F, None)], o + '_c.jpg', views=('side', 'front', 'back', 'under'), size=(400, 400), box=(t[0] - .09, .02, 0, t[0] + .04, .11, .12))

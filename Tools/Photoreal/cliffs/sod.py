"""Turf, peat and loose earth lying on the ledges and tops: a sheet grown from each ledge's own shape (its depth, what stands over
it, where it breaks off), banked against the wall behind and hanging ragged over the edge. Plus the list of real plants to put on it."""
import math

import numpy as np
import torch
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

import fast
import skin
from geo import DEV, V, ss
from strata import T


def side(K, x, y, z, f):
    """Distance in front of flow f's face at these points, whatever lies above or below."""
    q = K.warped(torch.stack([x, y, z], 1))
    ff = f if torch.is_tensor(f) else torch.full((len(x),), f, device=DEV)
    zr = q[:, 2] - K.zref[ff]
    d, u, seg = K.O(q[:, 0], q[:, 1], zr, ff)
    o, _ = K.pan(u, zr, ff)
    import rock as R
    return d + o - R.relief(K.kset[ff], torch.stack([u * K.uscale[ff], q[:, 2]], 1) + K.off[ff]) * K.gain[ff]


sod_holes = []        # hollows bridged, for the log


def ledge(K, k, cover=.6, slope=(.35, .8), rise=2.6, step=.18, skirt=0., bare=.5, seed=0, zmin=9., lip=(.12, .30), box=None, capbank=.10, solid=None):
    """The sheet on top of flow k. Returns P, F (numpy) with per-vertex rim (metres in from the edge) and lushness, or None."""
    n = len(K.f)
    last = k == n - 1
    lo, hi = K.glo.copy(), K.glo + (K.gn - 1) * K.gst
    if skirt:
        hi[1] += skirt
    xs, ys = np.arange(lo[0], hi[0], step), np.arange(lo[1], hi[1], step)
    X_, Y_ = torch.meshgrid(T(xs), T(ys), indexing="ij")
    x, y = X_.reshape(-1), Y_.reshape(-1)
    sh = X_.shape
    zz = torch.zeros_like(x)
    # height of the ledge
    from geo import DEV as D_
    q = torch.stack([x, y, zz], 1)
    gi = lambda g: _grid(K, g, x, y)
    zc = gi(K.smooth[k])
    # a sloping top cuts several flows: ask the flow that is really there
    kf = K.Cs(K.warped(torch.stack([x, y, zc - .45], 1)))[0] if last else k
    b = -side(K, x, y, zc - .45, kf)
    ys_back = float(np.max([r[:, 1].max() for r in K.O.rings]))
    if last:
        a = torch.full_like(x, 99.)
        if skirt:
            xr = K.O.rings[-1][:, 0].max(), K.O.rings[-1][:, 0].min()
            b = torch.maximum(b, torch.minimum(y - ys_back + 3., torch.minimum(xr[0] - x, x - xr[1]) - 1.5 - .75 * (y - ys_back + 1.).clamp(min=0) + .4 * torch.sin(y * 1.3)))          # the land joins on behind
    else:
        up = k + 1
        while up < n - 1 and K.f[up].get("kind") == "tuff":
            up += 1
        zt = gi(K.smooth[up - 1]) if up - 1 > k else zc
        a = side(K, x, y, torch.maximum(zt, zc) + .9, up)
        if K.f[up].get("kind") == "tuff":
            a = side(K, x, y, zc + .3, up)
    # blocks gone from the top: their steps are ledges of their own
    if last and K.fall:
        w2 = K.warped(torch.stack([x, y, zc], 1))
        lo_, hi_ = w2.clone(), w2.clone()
        lo_[:, 2] -= .45; hi_[:, 2] += .9
        b = torch.minimum(b, -K.fell(lo_, False))
        c_ = K.fell(hi_, False)
        a = torch.where(c_ > 0, torch.minimum(a, c_), a)         # blocks still standing beside a broken one are the wall behind it
    if K.cut:
        w3 = K.warped(torch.stack([x, y, zc], 1))
        c3 = K.cut(torch.stack([x, y, zc], 1), w3[:, 0], w3[:, 1], w3[:, 2], K)
        b = torch.minimum(b, -c3)
    bs = torch.tensor(ndi.gaussian_filter(b.view(sh).cpu().numpy(), 1.25), device=DEV).reshape(-1)
    as_ = torch.tensor(ndi.gaussian_filter(a.clamp(max=99).view(sh).cpu().numpy(), 1.25), device=DEV).reshape(-1)
    N = K.N
    fb = lambda s, o, salt: N.fbm(torch.stack([x * s, y * s, zz + k * 5.3 + seed], 1), o, salt) * 2
    w = as_ + bs
    ztop = gi(K.smooth[n - 1])
    m = ss(-.12, .18, fb(.11, 4, 300) + (cover - .5) * 1.5) * ss(.35, .8, w) * ss(zmin - 1., zmin + 1., zc)
    if last and K.fall:
        zv = zc.view(sh).cpu().numpy()
        m = m * torch.tensor(((ndi.maximum_filter(zv, 3) - ndi.minimum_filter(zv, 3)) < 1.0).astype("f4"), device=DEV).reshape(-1)
    if not last:
        m = m * ss(.6, 1.6, ztop - zc)
    mw = torch.tensor(ndi.gaussian_filter((m * (bs > 0)).view(sh).cpu().numpy(), 1.3 / step), device=DEV).reshape(-1)
    if last:
        # bare rock shows along the rim in places
        m = m * ss(0., .9, bs - bare * ss(-.1, .5, fb(.22, 3, 301)) * 1.6 + .5)
        t = lip[0] + (lip[1] - lip[0]) * (fb(.3, 3, 302) + .5).clamp(0, 1) + capbank * bs.clamp(0, 5) + .30 * fb(.10, 3, 303) * ss(.5, 4., bs)
    else:
        sl = slope[0] + (slope[1] - slope[0]) * (fb(.09, 2, 304) * .8 + .5).clamp(0, 1)
        t = lip[0] + (lip[1] - lip[0]) * (fb(.4, 3, 302) + .5).clamp(0, 1) + (sl * bs.clamp(min=0) * ss(.12, .55, mw)).clamp(max=rise)
    # tussocks, little terraces where the slope is steep
    tus = fb(1.7, 3, 305) * .05 + fb(.6, 2, 306) * .10
    t = t + tus * ss(-.1, .5, bs)
    st = .34
    t = t + .07 * torch.sin((zc + t) / st * 2 * np.pi + 2 * fb(.4, 2, 307)) * ss(.5, 1.4, t)
    # over the edge it hangs down, ragged
    hang = (.05 + .08 * fb(1.3, 3, 308) - bs).clamp(min=0) / .30
    z = zc + t * m - .5 * (1 - m) - hang.clamp(max=1.) ** 1.6 * (.42 + .20 * fb(.9, 3, 309))
    if skirt and last:
        o = (y - ys_back).clamp(min=0)
        z = z - .05 * o ** 2 - .15 * o
    keep = (m > .03) & (bs > -.24) & (as_ > -.45) & ((m > .45) | (bs > .25))
    if solid is not None:           # rock that fell for want of support took its sod along: there must be rock right under the sheet
        bed = torch.zeros_like(keep)
        for dz in (.12, .24, .35):
            bed |= solid(torch.stack([x, y, zc - dz], 1)) < 0
        k1 = keep & (bed | ((y > ys_back - .6) if last and skirt else torch.zeros_like(keep)))
        # sod bridges a hollow it closes over: only what is open to the rim, or wide, goes
        a_, b_ = k1.view(sh).cpu().numpy(), keep.view(sh).cpu().numpy()
        lh, nh = ndi.label(ndi.binary_fill_holes(a_) & b_ & ~a_)
        if nh:
            ok_ = np.bincount(lh.ravel()) * step * step < 5.
            ok_[0] = False
            a_ = a_ | ok_[lh]
            sod_holes.append(int(ok_.sum()))
        keep = torch.tensor(a_, device=DEV).reshape(-1)
    if box:
        keep = keep & box(x, y)
    kk = keep.view(sh).cpu().numpy()
    kk &= ndi.uniform_filter(kk.astype("f4"), 5) > .3
    lb, c = ndi.label(kk)
    if c:
        ar = np.bincount(lb.ravel()) * step * step
        ar[0] = 0
        kk &= ar[lb] > .9
    if kk.sum() < 40:
        return None
    # the rim of the sheet turns down: over the edge of the rock as a thick torn lip, elsewhere into the ground
    ed = ndi.distance_transform_edt(np.pad(kk, 1))[1:-1, 1:-1] * step
    out = np.exp(-((ed - step) / .22) ** 2) * (.22 + .30 * np.clip(1 - bs.view(sh).cpu().numpy() / .8, 0, 1))
    z = z - torch.tensor(out.astype("f4"), device=DEV).reshape(-1)
    id_ = np.full(kk.shape, -1, "i4")
    id_[kk] = np.arange(kk.sum())
    i0, i1, i2, i3 = id_[:-1, :-1], id_[1:, :-1], id_[1:, 1:], id_[:-1, 1:]
    ok = (i0 >= 0) & (i1 >= 0) & (i2 >= 0) & (i3 >= 0)
    Q = np.stack([i0[ok], i1[ok], i2[ok], i3[ok]], 1)
    sel = torch.tensor(np.flatnonzero(kk.ravel()), device=DEV)
    # no saw teeth: the rim follows a smooth line, not the grid
    xy = torch.stack([x[sel], y[sel], z[sel]], 1).cpu().numpy()
    E = np.sort(np.concatenate([Q[:, [0, 1]], Q[:, [1, 2]], Q[:, [2, 3]], Q[:, [3, 0]]]), 1)
    ue, ce = np.unique(E, axis=0, return_counts=True)
    be = ue[ce == 1]
    for _ in range(8):
        a_ = np.zeros_like(xy); n_ = np.zeros(len(xy))
        for i_, j_ in ((0, 1), (1, 0)):
            for c_ in range(3):
                a_[:, c_] += np.bincount(be[:, i_], xy[be[:, j_], c_], len(xy))
            n_ += np.bincount(be[:, i_], minlength=len(xy))
        k_ = n_ > 0
        xy[k_] = xy[k_] * .5 + a_[k_] / n_[k_, None] * .5
    # the vertices behind the rim follow half way, so that no fold is left
    P = T(xy)
    lush = (.5 + .45 * fb(.16, 4, 310)[sel] - .1 * ss(2., 9., bs[sel])).clamp(0, 1)
    F = np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]]).astype("i4")
    # the torn lip is a hand thick: a strip turns in under the rim, towards the rock
    De = np.concatenate([Q[:, [0, 1]], Q[:, [1, 2]], Q[:, [2, 3]], Q[:, [3, 0]]]).astype("i8")
    kd = np.minimum(De[:, 0], De[:, 1]) * len(xy) + np.maximum(De[:, 0], De[:, 1])
    kb = be[:, 0].astype("i8") * len(xy) + be[:, 1]
    De = De[np.isin(kd, kb)]
    bv = np.unique(De)
    t_ = xy[De[:, 1]] - xy[De[:, 0]]
    nn = np.zeros((len(xy), 2))
    for e_ in (0, 1):               # left of a directed edge of an upward facing sheet is inside
        nn[:, 0] += np.bincount(De[:, e_], -t_[:, 1], len(xy)); nn[:, 1] += np.bincount(De[:, e_], t_[:, 0], len(xy))
    nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-6)
    new = xy[bv].copy()
    new[:, :2] += nn[bv] * .30
    new[:, 2] -= .10
    id2 = np.full(len(xy), -1)
    id2[bv] = np.arange(len(bv)) + len(xy)
    a_, b_ = De[:, 0], De[:, 1]
    F = np.concatenate([F, np.stack([b_, a_, id2[a_]], 1), np.stack([b_, id2[a_], id2[b_]], 1)]).astype("i4")
    P = torch.cat([P, T(new)])
    more = T(bv, torch.long)
    ext = lambda q: torch.cat([q, q[more]])
    q0 = dict(rim=bs[sel], m=m[sel], lush=lush, back=as_[sel], over=(y[sel] - ys_back) if last and skirt else torch.full_like(bs[sel], -9.))
    lip_ = torch.zeros(len(P), device=DEV)
    lip_[len(xy):] = 1
    return dict(P=P, F=T(F, torch.int32).contiguous(), cap=last, lip=lip_, **{k_: ext(v_) for k_, v_ in q0.items()})


def settle(S, Pr, Fr):
    """Each patch of turf is laid on the finished rock mesh (Pr, Fr): lowered until its rim touches, or taken away if nothing is under it."""
    P, F, lip = S["P"].cpu().numpy().copy(), S["F"].cpu().numpy(), S["lip"].cpu().numpy() > 0
    front = S["over"].cpu().numpy() < -.8          # behind the piece the sheet runs on over the land
    A = coo_matrix((np.ones(len(F) * 2, "i1"), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), shape=(len(P), len(P)))
    nc, c = connected_components(A, directed=False)
    t = Pr[Fr]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    t = t[n[:, 2] > .25 * np.linalg.norm(n, axis=1)]          # what one can lie on
    lo, hi, ok = t.min(1), t.max(1), np.ones(nc, bool)
    rng = np.random.default_rng(1)
    for i in range(nc):
        v = np.flatnonzero((c == i) & lip & front)
        if len(v) < 8:          # a crumb, or a sheet that lies on the land behind
            ok[i] = (c == i).sum() > 60
            continue
        q = P[v if len(v) < 300 else rng.choice(v, 300, False)]
        a, b = q.min(0) - [.2, .2, 2.5], q.max(0) + [.2, .2, .4]
        w = t[np.all((hi > a) & (lo < b), 1)]
        g = np.full(len(q), 9.)
        if len(w):
            ar = np.linalg.norm(np.cross(w[:, 1] - w[:, 0], w[:, 2] - w[:, 0]), axis=1)
            m = int(min(ar.sum() * 300, 400000)) + 500
            u, k = rng.random((m, 2)), rng.choice(len(w), m, p=ar / ar.sum())
            u = np.where(u.sum(1, keepdims=True) > 1, 1 - u, u)
            s = w[k, 0] + (w[k, 1] - w[k, 0]) * u[:, :1] + (w[k, 2] - w[k, 0]) * u[:, 1:]
            for j, near in enumerate(cKDTree(s[:, :2]).query_ball_point(q[:, :2], .12)):
                z = s[near, 2]
                z = z[z < q[j, 2] + .3]
                if len(z):
                    g[j] = q[j, 2] - z.max()
        on = g < 9              # the rim may well hang over an edge: only what has rock below it counts
        gap = float(np.percentile(g[on], 20)) if on.any() else 9.
        if on.mean() < .08 or gap > 1.2:
            ok[i] = False
        elif gap > .02:
            P[c == i, 2] -= gap + .04
    keep = ok[c]
    if not keep.any():
        return None
    new = np.cumsum(keep) - 1
    F = new[F[keep[F[:, 0]]]].astype("i4")
    S = {k: (q[T(np.flatnonzero(keep), torch.long)] if torch.is_tensor(q) and k not in ("P", "F") else q) for k, q in S.items()}
    S["P"], S["F"] = T(P[keep]), T(F, torch.int32).contiguous()
    return S


def _grid(K, g, x, y):
    """Bilinear look-up in one of K's plan maps, clamped."""
    n = K.gn
    i, j = ((x - K.glo[0]) / K.gst).clamp(0, n[0] - 1.001), ((y - K.glo[1]) / K.gst).clamp(0, n[1] - 1.001)
    a, b = i.floor().long(), j.floor().long()
    fa, fb = i - a, j - b
    q = lambda u, v: g[u * int(n[1]) + v]
    return (q(a, b) * (1 - fb) + q(a, b + 1) * fb) * (1 - fa) + (q(a + 1, b) * (1 - fb) + q(a + 1, b + 1) * fb) * fa


def planar(P, F, N=None, level=1.0, small=.25):
    """Broad islands of upright and level planes for any mesh, relaxed. Returns split mesh, as skin.split."""
    N = fast.vnormals(P, F) if N is None else N
    f = F.long()
    n = skin.smooth(F, N, 4)[f].sum(1)
    n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-9)
    az = torch.floor((torch.atan2(n[:, 1], n[:, 0]) / (2 * np.pi) + 1) * skin.NAZ + .5).long() % skin.NAZ
    lab = 100 + torch.where(n[:, 2].abs() > n[:, :2].norm(dim=1) * level, torch.full_like(az, skin.LEVEL + skin.STEP), az)
    a, b, c = P[f[:, 0]], P[f[:, 1]], P[f[:, 2]]
    ar = torch.cross(b - a, c - a, dim=1).norm(dim=1) / 2
    ta, tb = skin.adjacency(F, len(P))
    isl, il = skin.regions(lab.cpu().numpy(), np.zeros(len(f), bool), ta, tb, ar.cpu().numpy(), small, 12, 4)
    n_ = len(il)
    u, inv = np.unique(f.cpu().numpy().reshape(-1) * n_ + np.repeat(isl, 3), return_inverse=True)
    s, l = T(u // n_, torch.long), T(il[u % n_], torch.long)
    p, Fn = P[s], T(inv.reshape(-1, 3), torch.int32).contiguous()
    uv = skin.relax(p, Fn, skin.plane_uv(p, p, l), T(isl, torch.long), .5, it=80)
    return dict(P=p, N=N[s], UV=uv, F=Fn, src=s, lab=il[isl])


def blanket(K, P, F, cover=.7, steep=(38., 50.), rise=.8, step=.15, skirt=0., seed=0., zmin=9., green=.5, crest=None, bank=.32, bare=.5, back_y=None, keep=None, lip=(.10, .26), rough=1.):
    """Turf laid on the finished rock (P, F), wherever it lies gentle enough over a metre or so for soil to hold: tops, benches, the beds of gullies
    and leaning slopes. The rock's noses stand out of it, it is banked against what rises behind, thins out towards the drop and ends on the
    rock itself. crest(x, y): height from which on it is the turf of the land above (whole cover). Returns the dict of ledge()."""
    lo, hi = P.min(0)[0].cpu().numpy(), P.max(0)[0].cpu().numpy()
    lo, hi = np.floor(lo / step) * step - step, hi + step
    if skirt:
        hi[1] = back_y + skirt
    n = np.ceil((hi[:2] - lo[:2]) / step).astype(int) + 1
    w, h = int(n[0]) * 2, int(n[1]) * 2
    q = torch.stack([(P[:, 0] - float(lo[0])) / step * 2, (P[:, 1] - float(lo[1])) / step * 2, (float(hi[2]) + 1 - P[:, 2]) / float(hi[2] - lo[2] + 2)], 1).contiguous()
    z = fast.raster(q, F, w, h, False).view(h, w).cpu().numpy()
    z = np.where(z >= .9999, -99., hi[2] + 1 - z * (hi[2] - lo[2] + 2)).reshape(h // 2, 2, w // 2, 2).max((1, 3)).T      # x, y
    Hr = z.astype("f4")
    H = np.where(Hr < -50, ndi.maximum_filter(Hr, 3), Hr)              # pinholes of the raster
    if skirt:
        j = int((back_y - .8 - lo[1]) / step)
        o = np.arange(n[1] - j) * step
        H[:, j:] = H[:, j - 4:j].max(1, keepdims=True) - .16 * o - .045 * o ** 2
    on = H > -50
    xs, ys = lo[0] + (np.arange(n[0])) * step + step / 2, lo[1] + np.arange(n[1]) * step + step / 2
    X_, Y_ = np.meshgrid(xs, ys, indexing="ij")
    x, y = T(X_.reshape(-1)), T(Y_.reshape(-1))
    zz = torch.zeros_like(x)
    num = lambda t: t.view(n[0], n[1]).cpu().numpy()
    fb = lambda s, o, salt: num(K.N.fbm(torch.stack([x * s, y * s, zz + 5.3 + seed], 1), o, salt) * 2)
    def blur(a, m, sg):
        k = ndi.gaussian_filter(m.astype("f4"), sg / step)
        return ndi.gaussian_filter(np.where(m, a, 0).astype("f4"), sg / step) / np.maximum(k, 1e-3)
    # a drop of more than a metre and a half within half a metre is an edge: nothing is averaged across it
    lowr = ndi.minimum_filter(np.where(on, H, -99), 5)
    B1 = blur(H, on, .75)
    sl = np.hypot(*np.gradient(B1, step))
    tan = np.tan(np.radians(steep[0] + (steep[1] - steep[0]) * np.clip(.5 + .8 * fb(.09, 3, 340), 0, 1)))
    gentle = on & (sl < tan) & (np.abs(H - B1) < 1.1 * rough)
    gentle = ndi.binary_opening(gentle, iterations=2) | (gentle & (ndi.uniform_filter(gentle.astype("f4"), 7) > .6))
    # distance in from where it breaks off, and from what stands over it
    low_ = ndi.minimum_filter(np.where(on, B1, -99), 7)
    drop = ~gentle & (~on | (B1 < ndi.maximum_filter(np.where(gentle, B1, -99), 9) - .25))
    rim = ndi.distance_transform_edt(~drop) * step
    wall = ~gentle & on & ~drop
    back = ndi.distance_transform_edt(~wall) * step if wall.any() else np.full(H.shape, 99.)
    cr = (H > num(crest(x, y))) if crest else np.zeros(H.shape, bool)
    zv = ndi.gaussian_filter(np.where(on, H, 0), 2)
    zs = 1 / (1 + np.exp(-(zv - zmin + 1.5 * fb(.12, 3, 341)) * 1.6))
    c_ = np.where(cr, 1., cover)
    m = np.clip((fb(.13, 4, 300) + (c_ - .5) * 1.7) / .30 + .4, 0, 1) * zs
    m = m * np.clip((rim - bare * np.clip(fb(.22, 3, 301) + .25, 0, 1) * 1.3) / .5, 0, 1)
    soil = blur(H, on & (ndi.binary_dilation(gentle, iterations=3)), .30 * rough)
    t = lip[0] + (lip[1] - lip[0]) * np.clip(fb(.4, 3, 302) + .5, 0, 1) + np.minimum(bank * np.clip(rim, 0, 4) * np.clip(1.6 - back / 2.2, .15, 1), rise)
    t = t + (fb(1.7, 3, 305) * .05 + fb(.6, 2, 306) * .11) * np.clip(rim, 0, 1)
    zt = soil + t
    st = .36            # sheep walks where it is steep
    zt = zt + .10 * np.sin((zt) / st * 2 * np.pi + 2.2 * fb(.4, 2, 307)) * np.clip((sl - .45) / .35, 0, 1) * np.clip(rim - .3, 0, 1)
    ok = ndi.binary_dilation(gentle, iterations=1) & (m > .45)
    # only where it lies on the rock or just over a hollow; where the rock stands higher than the soil it shows, and the sheet ends inside it
    proud = H - zt
    ok &= proud < .30 * rough
    if keep is not None:
        ok &= num(keep(x, y)) > .5
    ok &= ndi.uniform_filter(ok.astype("f4"), 5) > .35
    lb, c = ndi.label(ok)
    if c:
        ar = np.bincount(lb.ravel()) * step * step
        ar[0] = 0
        ok &= ar[lb] > 1.1
    if ok.sum() < 60:
        return None
    ok = ndi.binary_fill_holes(ok) & on & (proud < .9)
    # towards its edge the sheet comes down onto the rock
    ed = ndi.distance_transform_edt(np.pad(ok, 1))[1:-1, 1:-1] * step
    e = np.clip((ed - step * .5) / .42, 0, 1)
    e = np.sqrt(np.clip(1 - (1 - e) ** 2, 0, 1))                  # a rounded shoulder
    Hl = ndi.minimum_filter(np.where(on, H, 99), 3)
    zt = np.where(ed < .55, Hl - .10 + (zt - Hl + .10) * e, zt).astype("f4")
    id_ = np.full(ok.shape, -1, "i4")
    id_[ok] = np.arange(ok.sum())
    i0, i1, i2, i3 = id_[:-1, :-1], id_[1:, :-1], id_[1:, 1:], id_[:-1, 1:]
    k = (i0 >= 0) & (i1 >= 0) & (i2 >= 0) & (i3 >= 0)
    Q = np.stack([i0[k], i1[k], i2[k], i3[k]], 1)
    u, inv = np.unique(Q, return_inverse=True)
    Q = inv.reshape(-1, 4)
    i, j = [v[u] for v in np.nonzero(ok)]
    xy = np.stack([xs[i], ys[j], zt[i, j]], 1)
    # the rim follows a smooth line, not the grid
    E = np.sort(np.concatenate([Q[:, [0, 1]], Q[:, [1, 2]], Q[:, [2, 3]], Q[:, [3, 0]]]), 1)
    ue, ce = np.unique(E, axis=0, return_counts=True)
    be = ue[ce == 1]
    for _ in range(6):
        a_, n_ = np.zeros_like(xy), np.zeros(len(xy))
        for p_, q_ in ((0, 1), (1, 0)):
            for v in range(3):
                a_[:, v] += np.bincount(be[:, p_], xy[be[:, q_], v], len(xy))
            n_ += np.bincount(be[:, p_], minlength=len(xy))
        g = n_ > 0
        xy[g] = xy[g] * .5 + a_[g] / n_[g, None] * .5
    F_ = np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]]).astype("i4")
    lush = np.clip(.5 + .45 * fb(.16, 4, 310) + .25 * np.clip(.8 - back / 3, 0, 1) - .12 * np.clip((rim - 2) / 7, 0, 1), 0, 1)
    L = lambda a: T(a[i, j].astype("f4"))
    over = ys[j] - back_y if skirt else np.full(len(i), -9.)
    return dict(P=T(xy), F=T(F_, torch.int32).contiguous(), cap=False, rim=L(np.minimum(rim, ed)), m=L(m), lush=L(lush), back=L(back), over=T(over), lip=torch.zeros(len(i), device=DEV), top=L(cr.astype("f4")))


def dress(K, S, green=.5):
    """Colour of the sheet and which triangles are peat. Adds tint, wet, mat (0 turf, 1 peat)."""
    M = planar(S["P"], S["F"])
    P, N = S["P"], fast.vnormals(S["P"], S["F"])
    fb = lambda s, o, salt: K.N.fbm(P * s, o, salt) * 2
    l = (S["lush"] + (green - .5) + .25 * fb(.9, 3, 320))[:, None].clamp(0, 1)
    lush, straw, brown = T([.043, .054, .013]), T([.072, .064, .022]), T([.046, .037, .017])
    c = straw * (1 - l) + lush * l
    w = ss(.35, .9, fb(.35, 4, 321))[:, None]
    c = c * (1 - .6 * w) + brown * .6 * w
    c = c * (1 + .25 * fb(2.2, 3, 322) + .15 * fb(.25, 2, 323))[:, None]
    f = S["F"].long()
    nz = N[f].sum(1)[:, 2] / 3
    peat = nz < .60
    pt = T([.050, .034, .021]) * (1 + .4 * fb(1.2, 3, 324))[:, None]
    # near the steep edge the turf browns
    e = ss(.80, .55, N[:, 2])[:, None]
    c = c * (1 - .55 * e) + pt * .55 * e
    M["tint"] = c[M["src"]].clamp(.01, .5)
    M["wet"] = torch.zeros(len(M["src"]), device=DEV)
    M["mat"] = torch.where(peat, 1, 0)
    # peat vertices keep the turf's colour only where shared; good enough, the hanging grass covers it
    return M


def plants(K, S, rng, kind="ledge", dens=1.):
    """Real plants from Data/Photoreal/Plants for one sheet: list of (name, x, y, z, yaw deg, scale, nx, ny, nz)."""
    P, N = S["P"].cpu().numpy(), fast.vnormals(S["P"], S["F"]).cpu().numpy()
    rim, m, over = S["rim"].cpu().numpy(), S["m"].cpu().numpy(), S["over"].cpu().numpy()
    ok = np.flatnonzero((S["lip"].cpu().numpy() < 1 if "lip" in S else True) & (m > .5) & (N[:, 2] > .25) & (over < 0))
    out = []
    if not len(ok):
        return out
    f = S["F"].cpu().numpy()
    cell = .18 ** 2
    # outward direction: down the rim distance
    ga = np.zeros((len(P), 2))
    for a, b in ((0, 1), (1, 2), (2, 0)):
        d = P[f[:, b], :2] - P[f[:, a], :2]
        g = (rim[f[:, b]] - rim[f[:, a]])[:, None] * d / np.maximum((d * d).sum(1), 1e-6)[:, None]
        for c in range(2):
            ga[:, c] += np.bincount(f[:, a], g[:, c], len(P)) + np.bincount(f[:, b], g[:, c], len(P))
    yo = np.degrees(np.arctan2(-ga[:, 1], -ga[:, 0]))

    # grass grows in patches: thick here, grazed and thin there
    pt = K.N.fbm(S["P"] * .55, 3, 332).cpu().numpy() * 2 + .8 * K.N.fbm(S["P"] * .13, 2, 333).cpu().numpy() * 2
    thick = np.clip(.75 + 2.2 * pt, .12, 2.4)

    def pick(mask, per_m2, gap, even=False):
        i = ok[mask[ok]]
        i = i[rng.random(len(i)) < per_m2 * cell * 3 * (1. if even else thick[i])]
        rng.shuffle(i)
        take, grid = [], {}
        for j in i:
            c = (int(P[j, 0] // gap), int(P[j, 1] // gap), int(P[j, 2] // gap))
            if any(np.hypot(*(P[j] - P[q])[:2]) < gap and abs(P[j, 2] - P[q, 2]) < gap for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1) for q in grid.get((c[0] + dx, c[1] + dy, c[2] + dz), ())):
                continue
            grid.setdefault(c, []).append(j)
            take.append(j)
        return take

    def add(idx, names, yaw, sc, up=.5, sink=.03):
        for j in idx:
            n = N[j] * (1 - up) + np.array([0, 0, up])
            n = n / np.linalg.norm(n)
            out.append((names[rng.integers(len(names))], *np.round(P[j] - n * sink, 3).tolist(), round(float(yaw(j)), 1), round(float(rng.uniform(*sc)), 3), *np.round(n, 3).tolist()))
    tree = cKDTree(P[ok])

    def patches(idx, names, yaw, sc):
        """Mats up to 2 m wide lie on the mean plane of the turf under them, or their blades drown in it; not where it is too rough."""
        for j in idx:
            s = float(rng.uniform(*sc))
            q = P[ok[tree.query_ball_point(P[j], .85 * s)]]
            if len(q) < 12:
                continue
            c = q.mean(0)
            _, w, vt = np.linalg.svd(q - c, full_matrices=False)
            n = vt[2] * np.sign(vt[2][2] or 1.)
            if n[2] < .45 or w[2] / math.sqrt(len(q)) > .11:
                continue
            out.append((names[rng.integers(len(names))], *np.round(c + n * .015, 3).tolist(), round(float(yaw(j)), 1), round(s, 3), *np.round(n, 3).tolist()))
    wind = lambda j: rng.normal() * 22
    free = lambda j: rng.uniform(0, 360)
    add(pick((rim > -.05) & (rim < .45), 20 * dens, .33, True), ["PL_fescue_edge_1m_a", "PL_fescue_edge_1m_b", "PL_fescue_edge_1m_c"], lambda j: yo[j] + rng.normal() * 12, (.75, 1.1), .3)
    # a carpet of half-long fescue over everything, thin only where it is grazed or trodden; long clumps and dry tussocks stand in it
    back, lush = S["back"].cpu().numpy(), S["lush"].cpu().numpy()
    cap = kind == "cap"
    dr = ["PL_fescue_mid_drift_a", "PL_fescue_drift_b", "PL_fescue_mid_drift_b", "PL_fescue_drift_b"]
    patches(pick((rim > (.7 if cap else .45)) & (back > .3), 9. * dens, .95 if cap else .70, True), dr, wind, (.85, 1.15) if cap else (.6, .9))
    add(pick((rim > .2), (2.0 if cap else 7.) * dens, .55 if cap else .34), ["PL_fescue_clump_a", "PL_fescue_clump_b", "PL_fescue_clump_c"], wind, (.8, 1.3) if cap else (.55, 1.1), .4)
    add(pick((rim > .8) & (lush < .5), .14 * dens, 1.4), ["PL_tussock_dry_a", "PL_tussock_dry_b", "PL_tussock_dry_c"], wind, (.5, .9), .6)
    if not cap:
        add(pick((rim > .5), .05 * dens, 2.), ["PL_angelica_leaves_a"], free, (.7, 1.), .8)
    pat = K.N.fbm(S["P"] * T([.35, .35, .35]), 3, 330).cpu().numpy()
    add(pick((rim > .1) & (rim < 5.) & (pat > .08), 1.3 * dens, .42), ["PL_thrift_b", "PL_thrift_b", "PL_thrift_seed_a", "PL_thrift_a"], free, (.8, 1.25), .4, .01)
    add(pick((rim > .05) & (rim < 3.) & (pat < -.12), .8 * dens, .35), ["PL_scurvygrass_a", "PL_scurvygrass_b"], free, (.9, 1.6), .4, .01)
    return out

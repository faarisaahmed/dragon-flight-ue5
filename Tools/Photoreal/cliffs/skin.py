"""From the bare mesh to a game mesh: texture charts, normals, and the rock's colour from its geology and its weather."""
import numpy as np
import torch

import fast
import rock as R
from geo import DEV, V, ss
from strata import T


def edges(F):
    e = torch.cat([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).long()
    return e


def smooth(F, a, it):
    """Mean over mesh neighbours, it times. a (n, k)."""
    e = edges(F)
    n = len(a)
    c = torch.zeros(n, device=DEV).index_add_(0, e[:, 0], torch.ones(len(e), device=DEV))[:, None] + 1
    for _ in range(it):
        a = (torch.zeros_like(a).index_add_(0, e[:, 0], a[e[:, 1]]) + a) / c
    return a


def curvature(P, F, N, it):
    """> 0 on edges that stick out, < 0 in corners; metres of offset from the neighbourhood's mean."""
    return ((P - smooth(F, P, it)) * N).sum(1)


def adjacency(F, nv):
    """Triangle neighbours over edges: pairs (a, b)."""
    f = F.cpu().numpy().astype("i8")
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    t = np.tile(np.arange(len(f)), 3)
    k = np.minimum(e[:, 0], e[:, 1]) * nv + np.maximum(e[:, 0], e[:, 1])
    o = np.argsort(k, kind="stable")
    k, t = k[o], t[o]
    s = k[1:] == k[:-1]
    return t[:-1][s], t[1:][s]


def settle(lab, a, b, area, min_area, rounds=3, smooth_it=4):
    """Majority vote along the borders, then swallow patches smaller than min_area. Labels int numpy."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = len(lab)
    A, B = np.concatenate([a, b]), np.concatenate([b, a])
    for _ in range(smooth_it):
        same = np.bincount(A, lab[A] == lab[B], minlength=n)
        q = lab[A] != lab[B]
        # a triangle with at least two foreign neighbours that agree changes over
        k = A[q] * MUL + lab[B][q]
        u, c = np.unique(k, return_counts=True)
        win = c >= 2
        t, l = u[win] // MUL, u[win] % MUL
        ch = same[t] < 2
        lab = lab.copy()
        lab[t[ch]] = l[ch]
    for _ in range(rounds):
        s = lab[a] == lab[b]
        g = coo_matrix((np.ones(s.sum(), "i1"), (a[s], b[s])), shape=(n, n))
        k, c = connected_components(g, directed=False)
        ar = np.bincount(c, area, minlength=k)
        small = ar[c] < min_area
        if not small.any():
            break
        # the commonest neighbour label outside the patch, by border length
        q = ~s
        x, y = np.concatenate([a[q], b[q]]), np.concatenate([b[q], a[q]])
        m = small[x] & (ar[c[y]] > ar[c[x]])
        x, y = x[m], y[m]
        if not len(x):
            break
        key = c[x].astype("i8") * MUL + lab[y]
        u, cn = np.unique(key, return_counts=True)
        o = np.lexsort((cn, u // MUL))
        cc, ll = u[o] // MUL, u[o] % MUL
        last = np.r_[cc[1:] != cc[:-1], True]
        new = np.full(k, -1)
        new[cc[last]] = ll[last]
        z = new[c]
        lab = np.where((z >= 0) & small, z, lab)
    return lab


NAZ = 12
LEVEL, STEP, MUL = 20, 32, 4096       # codes from 100 up: class * 32 + direction (0..11) or level (20)


def charts(K, P, F, side_min=.18):
    """Chart per triangle: 0..99 flow fronts; from 100 upright planes by direction and level ones. Returns labels, tri flow, vertex parts."""
    x, y, z, f, d, u, seg, o, pid, uv, top = K.parts(P)
    Fl = F.long()
    a, b, c = P[Fl[:, 0]], P[Fl[:, 1]], P[Fl[:, 2]]
    g = torch.cross(b - a, c - a, dim=1)
    ar = g.norm(dim=1) / 2
    # judge direction from a slightly calmed normal
    N = fast.vnormals(P, F)
    Ns = smooth(F, N, 2)
    n = Ns[Fl].sum(1)
    n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-9)
    n = n * .6 + g / (2 * ar[:, None].clamp(min=1e-12)) * .4
    n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-9)
    tf = f[Fl].median(1)[0]
    # way the flow's front looks here
    pv = K.O.pv.view(-1, 6)
    first, cnt = K.O.tab.view(-1, 2)[:, 0].long(), K.O.tab.view(-1, 2)[:, 1].long()
    sg = seg[Fl[:, 0]].long().clamp(max=cnt[tf] - 1)
    A, B = pv[first[tf] + sg, :2], pv[first[tf] + (sg + 1) % cnt[tf], :2]
    e = B - A
    e = e / e.norm(dim=1, keepdim=True).clamp(min=1e-6)
    m = torch.stack([e[:, 1], -e[:, 0]], 1)
    fr = (n[:, :2] * m).sum(1)
    uu = u[Fl]
    jump = (uu.max(1)[0] - uu.min(1)[0]) > 1.2 * (P[Fl].max(1)[0] - P[Fl].min(1)[0]).norm(dim=1) + .1
    hz = n[:, :2].norm(dim=1)
    az = torch.floor((torch.atan2(n[:, 1], n[:, 0]) / (2 * np.pi) + 1) * NAZ + .5).long() % NAZ
    # a level face belongs to the contact it lies at (its cracks are that contact's relief); a column's side to its column
    zc = torch.stack([_look(K, g, x, y) for g in K.smooth])
    kc = (zc - z[None]).abs().min(0)[1][Fl].median(1)[0]
    up = LEVEL + STEP * (kc + 1)
    cls = torch.zeros_like(tf)
    if K.prism:
        cp = pid[Fl].median(1)[0].long()
        cls = torch.where(tf == K.prism["flow"], 1 + (cp * 7919) % 29, cls)
    flat = 100 + torch.where(n[:, 2].abs() > hz * 1.15, up, az + STEP * cls)
    lab = flat
    ok = (fr > .52) & (n[:, 2].abs() < .80) & ~jump
    if K.prism:
        ok = ok & (tf != K.prism["flow"])
    if K.fall:              # broken faces behind the front carry the scan by their own plane
        ok = ok & (K.fell(K.warped((a + b + c) / 3)) < -.12)
    lab = torch.where(ok, tf, lab)
    # what the scan would look like on it: how much a metre of rock is squeezed or drawn out
    q = torch.stack([x, y, z], 1)
    uu = torch.stack([K.O(q[Fl[:, i], 0], q[Fl[:, i], 1], q[Fl[:, i], 2] - K.zref[tf], tf)[1] for i in range(3)], 1) * K.uscale[tf][:, None]
    vv = q[Fl][:, :, 2]
    e1, e2 = b - a, c - a
    l1 = e1.norm(dim=1).clamp(min=1e-6)
    t1 = e1 / l1[:, None]
    x2 = (e2 * t1).sum(1)
    y2 = (e2 - t1 * x2[:, None]).norm(dim=1).clamp(min=1e-6)
    du1, dv1, du2, dv2 = uu[:, 1] - uu[:, 0], vv[:, 1] - vv[:, 0], uu[:, 2] - uu[:, 0], vv[:, 2] - vv[:, 0]
    a11, a21 = du1 / l1, dv1 / l1
    a12, a22 = (du2 - a11 * x2) / y2, (dv2 - a21 * x2) / y2
    s_, dt = a11 ** 2 + a12 ** 2 + a21 ** 2 + a22 ** 2, (a11 * a22 - a12 * a21).abs()
    r_ = (s_ ** 2 - 4 * dt ** 2).clamp(min=0).sqrt()
    smax, smin = ((s_ + r_) / 2).sqrt(), ((s_ - r_) / 2).clamp(min=0).sqrt()
    bad = (smin < .42) | (smax > 2.4) | (smax > 1.9 * smin)
    lab = torch.where((lab < 100) & bad, flat, lab)
    ta, tb = adjacency(F, len(P))
    lab = settle(lab.cpu().numpy(), ta, tb, ar.cpu().numpy(), side_min)
    # a small patch may have been given to a front although the scan is torn or drawn out in it: put such triangles back on a plane
    j = (jump | bad).cpu().numpy() & (lab < 100)
    lab[j] = flat.cpu().numpy()[j]
    lab = repair(lab, g, up, cls)
    return lab, tf, dict(x=x, y=y, z=z, f=f, d=d, u=u, o=o, pid=pid, top=top, area=ar)


def repair(lab, g, up, cls, lim=.5):
    """A triangle that stands steeply to its plane goes to the plane it really faces. g: face normals, any length."""
    l = T(lab, torch.long)
    code = (l - 100) % STEP
    an = code.float() / NAZ * 2 * np.pi
    gn = g / g.norm(dim=1, keepdim=True).clamp(min=1e-12)
    co = torch.where(code == LEVEL, gn[:, 2].abs(), (gn[:, 0] * torch.cos(an) + gn[:, 1] * torch.sin(an)).abs())
    ra = torch.floor((torch.atan2(gn[:, 1], gn[:, 0]) / (2 * np.pi) + 1) * NAZ + .5).long() % NAZ
    rl = 100 + torch.where(gn[:, 2].abs() > gn[:, :2].norm(dim=1), up, ra + STEP * cls)
    return torch.where((l >= 100) & (co < lim), rl, l).cpu().numpy()


def plane_uv(p, q, l):
    code, cls = (l - 100) % STEP, (l - 100) // STEP
    a = code.float() / NAZ * 2 * np.pi
    c = cls.float()
    side = torch.stack([-p[:, 0] * torch.sin(a) + p[:, 1] * torch.cos(a) + 5.3 * a + 1.37 * c, p[:, 2] + 2.7 * a + .83 * c], 1)
    return torch.where((code == LEVEL)[:, None], q[:, :2] + 3.3 * (c - 1)[:, None], side)


def _look(K, g, x, y):
    from sod import _grid
    return _grid(K, g, x, y)


def split(K, P, F, lab, tf, info):
    """Vertices doubled along chart borders. Returns dict(P, N, UV metres, F, src, lab per tri)."""
    f = F.cpu().numpy().astype("i8")
    # planes and level charts take the flow too, so that they keep its rock
    key = f.reshape(-1) * MUL + np.repeat(lab, 3)
    u, inv = np.unique(key, return_inverse=True)
    src, vl = u // MUL, u % MUL
    F2 = inv.reshape(-1, 3).astype("i4")
    s = T(src, torch.long)
    l = T(vl, torch.long)
    p = P[s]
    q = torch.stack([info["x"][s], info["y"][s], info["z"][s]], 1)
    uv = torch.zeros(len(s), 2, device=DEV)
    m = torch.nonzero(l < 100)[:, 0]
    if len(m):
        ff = l[m]
        _, uu, _ = K.O(q[m, 0], q[m, 1], q[m, 2] - K.zref[ff], ff)
        uv[m] = torch.stack([uu * K.uscale[ff], q[m, 2]], 1) + K.off[ff]
    m = torch.nonzero(l >= 100)[:, 0]
    uv[m] = plane_uv(p[m], q[m], l[m])
    Fn = T(F2, torch.int32).contiguous()
    Nc = fast.vnormals(p, Fn)
    Na = fast.vnormals(P, F)[s]
    c = (Nc * Na).sum(1, keepdim=True)
    w = ss(.94, .80, c)
    n = Na * (1 - w) + Nc * w
    n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-9)
    return dict(P=p, N=n, UV=uv, F=Fn, src=s, q=q)


def paint(K, P, F, info, look):
    """The rock's albedo and wetness at each vertex (linear), before the texture. Everything has a cause: which flow, which
    block, what runs down over it, what grows where the spray and the birds reach."""
    L = dict(dict(tone=1., mauve=.35, pale=.35, ochre=.3, guano=.25, wet=.5, green=.35, tide=True, orange=.4, gold=.45, sheltered=0.), **look)
    N, S = fast.vnormals(P, F), K.N
    x, y, z, f, u, pid = P[:, 0], P[:, 1], P[:, 2], info["f"], info["u"], info["pid"]
    zd = z if L["tide"] else z + 14.          # height above the splash: on land everything is above it
    fb = lambda sx, sy, sz, o, s, off=0.: S.fbm(torch.stack([x * sx + off, y * sy, z * sz], 1), o, s) * 2     # about -1..1
    h1 = torch.frac(torch.sin(pid.float() * 12.9898 + f.float() * 3.1) * 43758.5453)
    h2 = torch.frac(torch.sin(pid.float() * 78.233 + f.float() * 1.7) * 24634.6345)
    slow, mid, fine = fb(.05, .05, .07, 3, 200), fb(.28, .28, .22, 4, 201), fb(1.6, 1.6, 1.4, 3, 202)
    tuff = T(np.array([q.get("kind") == "tuff" for q in K.f]), torch.bool)[f]
    ft = T(np.array([q.get("tone", 1.) for q in K.f]))[f]
    fm = T(np.array([q.get("mauve", 0.) for q in K.f]))[f]
    grey, mauve, pale, ochre = [T(c) for c in ([.110, .102, .093], [.110, .088, .079], [.188, .178, .163], [.140, .096, .058])]
    mix = lambda a, b, t: a + (b - a) * t.clamp(0, 1)[:, None]
    c = grey.expand(len(z), 3).clone()
    c = mix(c, mauve.expand_as(c), (L["mauve"] + fm + .5 * slow + .25 * (h1 - .5)))
    c = mix(c, pale.expand_as(c), L["pale"] * (.5 + .9 * mid + .6 * (h2 - .5) + .4 * fine))
    c = mix(c, ochre.expand_as(c), L["ochre"] * (ss(.72, .98, h1 * .6 + .4 * (.5 + mid)) + .5 * ss(.35, .9, fb(.13, .13, .3, 4, 203))))
    big = fb(.022, .022, .03, 3, 205)
    c = c * (1 + .16 * mid + .10 * fine + .14 * (h2 - .5) + .16 * slow + .30 * big)[:, None] * ft[:, None]
    tf_ = T([.092, .056, .045]) * (1 + .3 * mid + .15 * fine)[:, None]
    c = torch.where(tuff[:, None], mix(tf_, c, .30 + .5 * mid + .4 * slow), c)
    # corners hold dirt and stay dark, edges are rubbed pale
    k1, k2 = curvature(P, F, N, 3), curvature(P, F, N, 14)
    cv = (k1 / .05).clamp(-1, 1) * .5 + (k2 / .16).clamp(-1, 1) * .5
    c = c * (1 + .30 * cv.clamp(min=0) - .42 * (-cv).clamp(min=0))[:, None]
    # water: drips in lines down the face, thicker under ledges and in corners
    drip = S.fbm(torch.stack([x * .75 + .55 * mid * .3, y * .75, z * .035], 1), 4, 210) * 2
    under = ss(6., 0., info["top"] - z) * .35
    # great dark curtains where water comes over the edge all year
    cur = S.fbm(torch.stack([x * .16 + .12 * mid, y * .16, z * .010], 1), 4, 219) * 2
    drip = torch.maximum(drip, ss(.15, .6, cur) * (.75 + .5 * drip))
    wet = ss(.35, .85, drip + under + .5 * slow + (L["wet"] - .5) * .9 - .25 * cv) * (N[:, 2] < .75).float()
    c = c * (1 - .50 * wet)[:, None]
    # red wash under the tuff bands
    nk = len(K.f)
    ab = T(np.array([1. if k + 1 < nk and K.f[k + 1].get("kind") == "tuff" else 0. for k in range(nk)]))[f]
    run = ab * ss(5.5, .3, info["top"] - z) * ss(-.1, .7, S.fbm(torch.stack([x * .9, y * .9, z * .06], 1), 3, 211) * 2 + .2)
    c = mix(c, (T([.118, .072, .054]) * (1 + .25 * fine)[:, None]), run * .55 * (~tuff).float())
    # algae and moss in wet corners and on small sills
    moss = ss(.25, .8, N[:, 2] * .7 + mid * .5 + .3 * wet - .35 * cv + (L["green"] - .5)) * ss(6., 11., zd + 2 * mid) * (.45 + .55 * L["green"])
    c = mix(c, T([.052, .068, .022]) * (1 + .5 * fine + .3 * mid)[:, None], moss * .75)
    # lichen: grey-yellow on the dry upper rock, orange where spray and birds feed it
    dry = (1 - wet) * ss(5., 10., zd + 3 * mid)
    c = mix(c, T([.225, .222, .160]).expand_as(c), dry * ss(.30, 1.05, fb(.5, .5, .4, 5, 212) + .3 * N[:, 2] + .25 * cv) * .55 * L["pale"] * 1.6)
    org = ss(.45, .95, fb(.35, .35, .3, 5, 213) + .25 * cv + .15 * N[:, 2]) * ss(3.5, 6., z + mid) * ss(22., 9., z + 6 * slow)
    c = mix(c, T([.30, .165, .040]).expand_as(c), org * L["orange"] * .75)
    # whole faces go gold-brown under crustose lichen, broken up finely by the rock's edges and by what has flaked off
    gp = ss(-.05, .55, fb(.045, .045, .07, 3, 221, 3.) + (L["gold"] - .5)) * ss(.0, .75, fb(.7, .7, .55, 5, 222) + .45 * cv + .35 * (h1 - .5) + .10)
    c = mix(c, T([.200, .138, .052]) * (1 + .35 * fine + .2 * mid)[:, None], dry * gp * .62)
    # and red-purple where the lava is weathered through
    pu = ss(.10, .6, fb(.055, .055, .05, 4, 223, 11.) + .3 * (h2 - .5)) * (1 - .6 * wet)
    c = mix(c, T([.098, .066, .062]) * (1 + .25 * fine + .2 * mid)[:, None], pu * (.25 + .6 * L["mauve"]))
    # thin grass and moss creeping down out of the ledges in broken streaks
    gs = ss(.18, .70, S.fbm(torch.stack([x * .55 + .3 * mid, y * .55, z * .06], 1), 4, 224) * 2 + .30 * ss(7., .5, info["top"] - z) + .35 * N[:, 2] + .4 * fine - .1) * ss(9., 14., zd)
    c = mix(c, T([.088, .092, .030]) * (1 + .4 * fine)[:, None], gs * .7 * L["green"] * 1.4)
    # birds: white on sills and in runs below them
    if L["guano"] > 0:
        zone = ss(-.1, .5, fb(.06, .06, .09, 3, 214, 7.) + (L["guano"] - .5)) * ss(9., 15., zd + 3 * mid)
        sill = ss(.35, .8, N[:, 2]) * ss(-.35, .55, mid + .5 * fine) * torch.where(f == len(K.f) - 1, .25, 1.)     # ledges, in blotches; rain keeps the open tops grey
        runs = ss(.30, .75, S.fbm(torch.stack([x * 1.7, y * 1.7, z * .16], 1), 4, 215) * 2 + .4 * ss(2.8, .2, info["top"] - z)) * ss(.55, .2, N[:, 2])
        spk = ss(.52, .8, S.fbm(torch.stack([x * 4.2, y * 4.2, z * 2.2], 1), 2, 225) * 2 + .25 * cv) * .8
        g = zone * (sill * .75 + runs * .75 + spk) * (.7 + .3 * fine)
        c = mix(c, T([.46, .45, .41]).expand_as(c), g * min(1., L["guano"] * 1.3))
    w = wet * .75
    if L["tide"]:
        c, w = tide(c, w, z, N, fb, mid, fine, L.get("black", 1.), L.get("bare", 1.))
    return c.clamp(.008, .6) * L["tone"], w.clamp(0, 1), dict(cv=cv, N=N, moss=moss)


def _mix(a, b, t):
    return a + (b - a) * t.clamp(0, 1)[:, None]


def tide(c, w, z, N, fb, mid, fine, black=1., bare=1.):
    """What the sea does to rock: weed below, barnacles, the black lichen belt, then a grey zone the spray keeps bare."""
    e = 1.3 * fb(.16, .16, .1, 4, 216) + .5 * fine
    zz = z + e
    c = c * (1 - .38 * ss(15., 5., zz))[:, None]
    c = _mix(c, T([.021, .020, .020]) * (1 + .5 * fine + .3 * mid)[:, None], ss(8.2, 4.2, zz) * .95 * black * (1 - .5 * ss(-.2, .8, mid) * (black < 1)))
    bar = ss(.1, .7, zz) * ss(2.0, 1.4, zz) * ss(-.1, .45, fb(.9, .9, .9, 4, 217) + .1)
    c = _mix(c, T([.120, .112, .095]) * (1 + .3 * fine)[:, None], bar * min(1., .5 * bare))
    c = _mix(c, T([.026, .023, .009]) * (1 + .6 * fine)[:, None], ss(.35, -.35, zz + .4 * fine) * .92)
    al = ss(.40, 1.0, fb(.3, .3, .3, 4, 218) + .5 * N[:, 2]) * ss(3.4, 1.6, zz) * ss(-.6, .2, zz)
    c = _mix(c, T([.036, .043, .014]) * (1 + .5 * fine)[:, None], al * .6)
    return c, torch.maximum(w, ss(4.2, .8, zz) * (.35 + .65 * ss(-.35, .45, fb(.45, .45, .45, 4, 220) + ss(1., -.2, zz))))


def paint_stone(P, F, N, S, hue, look, wear=.5):
    """Loose blocks: P in place, hue (n, 3) random numbers constant per stone."""
    L = dict(dict(tone=1., tide=False, green=.3, pale=.4, orange=.2), **look)
    x, y, z = P.T
    fb = lambda sx, sy, sz, o, s, off=0.: S.fbm(torch.stack([x * sx + off, y * sy, z * sz], 1), o, s) * 2
    mid, fine = fb(.6, .6, .6, 4, 401), fb(3., 3., 3., 3, 402)
    c = _mix(T([.098, .094, .090]).expand(len(z), 3), T([.100, .080, .076]).expand(len(z), 3), hue[:, 0] * .9)
    c = _mix(c, T([.150, .145, .138]).expand_as(c), L["pale"] * (hue[:, 1] ** 2 * 1.0 + .3 * mid))
    c = _mix(c, T([.165, .112, .066]).expand_as(c), ss(.86, 1., hue[:, 2]) * .5)
    c = c * (.68 + .34 * hue[:, 1] + .15 * mid + .1 * fine)[:, None]
    c = _mix(c, T([.225, .222, .160]).expand_as(c), ss(.2, .9, fb(1.3, 1.3, 1.3, 4, 403) + .5 * N[:, 2]) * .35 * L["pale"])
    c = _mix(c, T([.052, .068, .022]) * (1 + .5 * fine)[:, None], ss(.35, .95, N[:, 2] * .8 + mid * .5 + L["green"] - .5) * .8 * L["green"] * 1.4)
    c = _mix(c, T([.30, .165, .040]).expand_as(c), ss(.5, 1., fb(.8, .8, .8, 4, 404) + .2 * N[:, 2]) * L["orange"])
    c = _mix(c, T([.195, .135, .055]) * (1 + .3 * fine)[:, None], ss(.25, .85, fb(.5, .5, .5, 4, 405) + .3 * fine) * .45 * L.get("gold", .5) * (hue[:, 1] > .4))
    w = torch.zeros_like(z)
    if L["tide"]:
        c, w = tide(c, w, z, N, fb, mid, fine, L.get("black", 1.), L.get("bare", 1.))
    return c.clamp(.008, .6) * L["tone"], w

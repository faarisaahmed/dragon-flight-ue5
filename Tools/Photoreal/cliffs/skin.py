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


def regions(lab, jump, a, b, area, min_area=.5, min_tris=200, smooth_it=8):
    """One texture island per region: labels calmed by majority, then every patch that is small, and every triangle over which the projection
    tears (jump), is given to the neighbour it shares most border with. Returns island per triangle and label per island."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = len(lab)
    lab = settle(lab, a, b, area, 0., rounds=0, smooth_it=smooth_it)
    jump = jump & (lab < 100)
    s = (lab[a] == lab[b]) & ~jump[a] & ~jump[b]
    c = connected_components(coo_matrix((np.ones(s.sum(), "i1"), (a[s], b[s])), shape=(n, n)), directed=False)[1]
    cl = np.zeros(c.max() + 1, "i8")
    cl[c] = lab
    for _ in range(40):
        ar, ct = np.bincount(c, area, minlength=len(cl)), np.bincount(c, minlength=len(cl))
        small = (ct > 0) & ((ar < min_area) | (ct < min_tris))
        if not small.any():
            break
        x, y = np.concatenate([c[a], c[b]]), np.concatenate([c[b], c[a]])
        m = (x != y) & small[x] & ((ar[y] > ar[x]) | ((ar[y] == ar[x]) & (y > x)))
        if not m.any():
            break
        u, cn = np.unique(x[m] * len(cl) + y[m], return_counts=True)
        x, y = u // len(cl), u % len(cl)
        o = np.lexsort((cn * np.where(cl[x] == cl[y], 3., 1.), x))          # rather to its own kind across a tear
        x, y = x[o], y[o]
        last = np.r_[x[1:] != x[:-1], True]
        to = np.arange(len(cl))
        to[x[last]] = y[last]
        for _ in range(12):
            to = to[to]
        c = to[c]
    u, c = np.unique(c, return_inverse=True)
    return c.reshape(-1), cl[u]


def relax(P, F, uv, isl, anchor, free=None, it=160):
    """Every triangle asks for its true size of texture; the projection it came from holds the island in place over `anchor` metres.
    A step's side takes its texture from the metre round it instead of drawing out one line of pixels."""
    f = F.long()
    a, b, c = P[f[:, 0]], P[f[:, 1]], P[f[:, 2]]
    l1 = (b - a).norm(dim=1).clamp(min=1e-4)
    t1 = (b - a) / l1[:, None]
    x2 = ((c - a) * t1).sum(1)
    y2 = ((c - a) - t1 * x2[:, None]).norm(dim=1).clamp(min=1e-4)
    A = l1 * y2 / 2
    d1, d2 = uv[f[:, 1]] - uv[f[:, 0]], uv[f[:, 2]] - uv[f[:, 0]]
    sg = torch.zeros(int(isl.max()) + 1, device=DEV).index_add_(0, isl, (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]))
    y2 = y2 * torch.where(sg[isl] < 0, -1., 1.)             # ceilings are seen from the other side
    gb, gc = torch.stack([1 / l1, -x2 / (l1 * y2)], 1), torch.stack([torch.zeros_like(l1), 1 / y2], 1)
    g = [-(gb + gc), gb, gc]
    n = len(P)
    lim = 40.                                                # slivers may not shout down their neighbours
    A = A * (lim / torch.stack([q.pow(2).sum(1).sqrt() for q in g]).max(0)[0]).clamp(max=1.)
    D, m = torch.full((n,), 1e-9, device=DEV), torch.zeros(n, device=DEV)
    for i in range(3):
        D.index_add_(0, f[:, i], A * g[i].pow(2).sum(1))
        m.index_add_(0, f[:, i], A / 3)
    lam = m / anchor ** 2
    if free is not None:
        lam = torch.where(free, lam * 1e-3, lam)
    x, uv0, v = uv.clone(), uv, torch.zeros_like(uv)
    for k in range(it):
        y = x + .88 * v
        J1, J2 = [sum(y[f[:, i]] * g[i][:, j:j + 1] for i in range(3)) for j in range(2)]      # columns of the Jacobian
        p, q = J1[:, 0] + J2[:, 1], J1[:, 1] - J2[:, 0]
        r = (p * p + q * q).sqrt().clamp(min=1e-6)
        p, q = p / r, q / r
        e1, e2 = J1 - torch.stack([p, q], 1), J2 - torch.stack([-q, p], 1)
        G = lam[:, None] * (y - uv0)
        for i in range(3):
            G.index_add_(0, f[:, i], (A[:, None] * (e1 * g[i][:, :1] + e2 * g[i][:, 1:])))
        nx = y - .33 * G / (D + lam)[:, None]                 # a triangle's stiffness is at most 3 x its diagonal: a larger step can run away
        nx = uv0 + (nx - uv0).clamp(-5 * anchor, 5 * anchor)
        v, x = nx - x, nx
    return x


def charts(K, P, F, min_area=.5, min_tris=200):
    """Island per triangle: broad regions that carry the flow's own front (labels 0..99) or a plane, upright by direction or level (100 up)."""
    x, y, z, f, d, u, seg, o, pid, uv, top = K.parts(P)
    Fl = F.long()
    a, b, c = P[Fl[:, 0]], P[Fl[:, 1]], P[Fl[:, 2]]
    g = torch.cross(b - a, c - a, dim=1)
    ar = g.norm(dim=1) / 2
    # the direction is that of the metre round a triangle, not its own
    N = fast.vnormals(P, F)
    n = smooth(F, N, 7 if K.prism else 26)[Fl].sum(1)
    n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-9)
    tf = f[Fl].median(1)[0]
    pv = K.O.pv.view(-1, 6)
    first, cnt = K.O.tab.view(-1, 2)[:, 0].long(), K.O.tab.view(-1, 2)[:, 1].long()
    sg = seg[Fl[:, 0]].long().clamp(max=cnt[tf] - 1)
    A, B = pv[first[tf] + sg, :2], pv[first[tf] + (sg + 1) % cnt[tf], :2]
    e = B - A
    e = e / e.norm(dim=1, keepdim=True).clamp(min=1e-6)
    m = torch.stack([e[:, 1], -e[:, 0]], 1)
    fr = (n[:, :2] * m).sum(1)
    hz = n[:, :2].norm(dim=1)
    az = torch.floor((torch.atan2(n[:, 1], n[:, 0]) / (2 * np.pi) + 1) * NAZ + .5).long() % NAZ
    zc = torch.stack([_look(K, q, x, y) for q in K.smooth])
    kc = (zc - z[None]).abs().min(0)[1][Fl].median(1)[0]
    up = LEVEL + STEP * (kc + 1)
    cls = torch.zeros_like(tf)
    if K.prism:
        cp = pid[Fl].median(1)[0].long()
        cls = torch.where(tf == K.prism["flow"], 1 + (cp * 7919) % 29, cls)
    flat = 100 + torch.where(n[:, 2].abs() > hz * 1.25, up, az + STEP * cls)
    ok = (fr > .55) & (n[:, 2].abs() < .72)
    if K.prism:
        ok = ok & (tf != K.prism["flow"])
    q = K.warped((a + b + c) / 3)
    if K.fall:              # broken faces behind the front carry the scan by their own plane
        ok = ok & (K.fell(q) < -.12)
    if K.face or K.planes:  # and so do the faces erosion has laid bare
        ok = ok & (K.eroded(q[:, 0], q[:, 1], q[:, 2], tf) < -.15)
    q = torch.stack([x, y, z], 1)
    U = torch.stack([K.O(q[Fl[:, i], 0], q[Fl[:, i], 1], q[Fl[:, i], 2] - K.zref[tf], tf)[1] for i in range(3)], 1) * K.uscale[tf][:, None]
    jump = (U.max(1)[0] - U.min(1)[0]) > 1.6 * (P[Fl].max(1)[0] - P[Fl].min(1)[0]).norm(dim=1) + .12
    ta, tb = adjacency(F, len(P))
    A_ = ar.cpu().numpy()
    k = settle(ok.cpu().numpy().astype("i8"), ta, tb, A_, min_area, rounds=3, smooth_it=8).astype(bool)
    lab = np.where(k, tf.cpu().numpy(), flat.cpu().numpy())
    isl, il = regions(lab, jump.cpu().numpy(), ta, tb, A_, min_area, min_tris)
    return isl, il, tf, dict(x=x, y=y, z=z, f=f, d=d, u=u, o=o, pid=pid, top=top, area=ar, jump=jump)


def plane_uv(p, q, l):
    code, cls = (l - 100) % STEP, (l - 100) // STEP
    a = code.float() / NAZ * 2 * np.pi
    c = cls.float()
    side = torch.stack([-p[:, 0] * torch.sin(a) + p[:, 1] * torch.cos(a) + 5.3 * a + 1.37 * c, p[:, 2] + 2.7 * a + .83 * c], 1)
    return torch.where((code == LEVEL)[:, None], q[:, :2] + 3.3 * (c - 1)[:, None], side)


def majority(m, isl):
    """One rock set per island (area does not matter much: most triangles)."""
    k = int(m.max()) + 1
    n = int(isl.max()) + 1
    c = np.bincount(isl * k + m.cpu().numpy(), minlength=n * k).reshape(n, k)
    return T(c.argmax(1)[isl], torch.long)


def _look(K, g, x, y):
    from sod import _grid
    return _grid(K, g, x, y)


def split(K, P, F, isl, il, info):
    """Vertices doubled along the islands' borders, texture coordinates laid and relaxed. Returns dict(P, N, UV metres, F, src, lab per tri)."""
    f = F.cpu().numpy().astype("i8")
    n = len(il)
    u, inv = np.unique(f.reshape(-1) * n + np.repeat(isl, 3), return_inverse=True)
    src, vi = u // n, u % n
    Fn = T(inv.reshape(-1, 3).astype("i4"), torch.int32).contiguous()
    s, l = T(src, torch.long), T(il[vi], torch.long)
    p = P[s]
    q = torch.stack([info["x"][s], info["y"][s], info["z"][s]], 1)
    uv = plane_uv(p, q, l.clamp(min=100))
    fr = l < 100
    ff = l.clamp(max=len(K.f) - 1)
    uu = K.O(q[:, 0], q[:, 1], q[:, 2] - K.zref[ff], ff)[1]
    uv = torch.where(fr[:, None], torch.stack([uu * K.uscale[ff], q[:, 2]], 1) + K.off[ff], uv)
    # corners that only tearing triangles use have no true place on the front: they find one from their neighbours
    calm = torch.zeros(len(s), device=DEV)
    j = (~info["jump"]).float()
    for i in range(3):
        calm.index_add_(0, Fn[:, i].long(), j)
    free = fr & (calm < .5)
    if free.any():
        uv = fill_in(Fn, uv, free)
    uv = relax(p, Fn, uv, T(isl, torch.long), 1.6, free, it=500)
    Nc, Na = fast.vnormals(p, Fn), fast.vnormals(P, F)[s]
    w = ss(.94, .80, (Nc * Na).sum(1, keepdim=True))
    nn = Na * (1 - w) + Nc * w
    return dict(P=p, N=nn / nn.norm(dim=1, keepdim=True).clamp(min=1e-9), UV=uv, F=Fn, src=s, q=q, isl=isl, lab=il[isl])


def fill_in(F, uv, free, it=30):
    e = edges(F)
    e = torch.cat([e, e.flip(1)])
    known = ~free
    for _ in range(it):
        w = torch.zeros(len(uv), device=DEV).index_add_(0, e[:, 0], known[e[:, 1]].float())
        m = torch.zeros_like(uv).index_add_(0, e[:, 0], uv[e[:, 1]] * known[e[:, 1]][:, None]) / w.clamp(min=1)[:, None]
        new = ~known & (w > 0)
        if not new.any():
            break
        uv = torch.where(new[:, None], m, uv)
        known = known | new
    return uv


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
    c = c * (1 + .28 * cv.clamp(min=0) - .16 * (-cv).clamp(min=0))[:, None]        # the shade in a corner is the light's business
    # water: drips in lines down the face, thicker under ledges and in corners
    drip = S.fbm(torch.stack([x * .75 + .55 * mid * .3, y * .75, z * .035], 1), 4, 210) * 2
    under = ss(6., 0., info["top"] - z) * .35
    # great dark curtains where water comes over the edge all year
    cur = S.fbm(torch.stack([x * .16 + .12 * mid, y * .16, z * .010], 1), 4, 219) * 2
    drip = torch.maximum(drip, ss(.15, .6, cur) * (.75 + .5 * drip))
    wet = ss(.35, .85, drip + under + .5 * slow + (L["wet"] - .5) * .9 - .25 * cv) * (N[:, 2] < .75).float()
    c = c * (1 - .34 * wet)[:, None]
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
        # they sit on sills and block tops: white there, and in fans that run down from each and fade over a few metres
        seat = ss(.45, .85, N[:, 2]) * ss(-.25, .45, fb(.22, .22, .22, 3, 226)) * torch.where(f == len(K.f) - 1, L.get("cap", .06), 1.)
        dn = droppings(P, seat * zone)
        lines = .35 + .65 * ss(-.25, .5, S.fbm(torch.stack([x * 1.9, y * 1.9, z * .13], 1), 4, 215) * 2)
        g = torch.maximum(seat * zone * (.75 + .25 * fine), dn * lines * ss(.65, .3, N[:, 2]))
        c = mix(c, T([.46, .45, .41]).expand_as(c), g * min(1., L["guano"] * 1.3))
    w = wet * .75
    if L["tide"]:
        c, w = tide(c, w, z, N, fb, mid, fine, L.get("black", 1.), L.get("bare", 1.))
    return floor_(c * L["tone"]), w.clamp(0, 1), dict(cv=cv, N=N, moss=moss)


def _mix(a, b, t):
    return a + (b - a) * t.clamp(0, 1)[:, None]


def floor_(c, least=.047):
    """No rock is darker than wet basalt: the hue stays, the value is held up (the maps' own darkest grain still goes a third below this)."""
    l = (c * T([.2126, .7152, .0722])).sum(1, keepdim=True).clamp(min=1e-4)
    k = torch.maximum(l, least * (.72 + .28 * torch.tanh(l / least)))
    return (c * k / l).clamp(.012, .6)


def droppings(P, seat, h=.5, reach=6.):
    """What falls from the seats: carried down a coarse grid, a little to each side, fading over `reach` metres."""
    from scipy import ndimage as ndi
    p = P.cpu().numpy()
    lo = p.min(0) - h
    n = ((p.max(0) - lo) / h).astype(int) + 2
    i = ((p - lo) / h).astype(int)
    G = np.zeros(n, "f4")
    np.maximum.at(G, tuple(i.T), seat.cpu().numpy())
    solid = np.zeros(n, bool)
    solid[tuple(i.T)] = True
    k = np.exp(-h / reach)
    run = np.zeros(n[:2], "f4")
    for z in range(n[2] - 1, -1, -1):
        run = np.maximum(run * k, ndi.uniform_filter(run, 3) * .6 * k)
        run = np.where(solid[:, :, z], np.maximum(run, G[:, :, z]), run * .75)
        G[:, :, z] = run
    G = ndi.gaussian_filter(G, .6)
    return T(G[tuple(i.T)])


def tide(c, w, z, N, fb, mid, fine, black=1., bare=1.):
    """What the sea does to rock, in belts one can read from a boat: wrack to the low water, a pale crust of barnacles, green film on the
    treads and seeps, the black lichen above it, then rock the spray keeps bare."""
    e = 1.1 * fb(.16, .16, .1, 4, 216) + .35 * fine
    zz = z + e
    v = (1 + .30 * fine + .25 * mid)[:, None]
    c = c * (1 - .20 * ss(13., 5., zz))[:, None]
    blk = ss(5.6, 3.6, zz + .8 * fb(.5, .5, .25, 4, 227)) * ss(1.5, 2.6, zz)
    c = _mix(c, T([.050, .048, .045]) * v, blk * .88 * black)
    low = ss(2.6, 1.6, zz)
    c = _mix(c, T([.088, .076, .058]) * v, low * .75)               # brown film over everything the sea reaches
    bar = low * ss(.0, .7, zz) * ss(-.42, .12, fb(.8, .8, .8, 4, 217) + .35 * fine)
    c = _mix(c, T([.285, .265, .215]) * (1 + .22 * fine)[:, None], bar * min(1., .74 * bare))
    al = ss(-.05, .55, fb(.22, .22, .30, 4, 218) + .55 * N[:, 2] + .15 * fine) * ss(4.4, 3.0, zz) * ss(1.0, 1.9, zz)
    c = _mix(c, T([.092, .125, .024]) * v, al * .80)
    c = _mix(c, T([.074, .050, .020]) * (1 + .5 * fine + .3 * mid)[:, None], ss(.75, .15, zz + .4 * fine) * .92)
    wet = ss(4.4, 1.2, zz) * (.30 + .70 * ss(-.35, .45, fb(.45, .45, .45, 4, 220) + ss(1.2, -.2, zz)))
    return c, torch.maximum(w, wet)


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
    return floor_(c * L["tone"]), w

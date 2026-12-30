"""The repaired shared parts of pass 2, used by BOTH building kits (stone_turf/r2/build.py and timber/tparts.py), so that every building gets the same repair:
  firewood, billet      split wood packed by cells: billets touch and never pass through each other, growth rings centred on the pith
  cod, cod_rail         wind-dried cod: skin, side line, open belly, flared collar, folded fins
  klambra               herringbone turf: blocks that stand out unevenly, flat torn strips between them, root hair, no stretched sides
  band, sod_edge        the grass skin turned down over the cut edge (no slit, no open tube at a gable), crumbling sods below it
  peat_stack            dried peats: tapered, bent, cracked, shaggy
  lash                  a rope drawn tight round any two poles, knot and frayed tail
Everything works on the st / turf / stones modules of the kit that imports it."""
import numpy as np
from scipy import ndimage as ndi

import st
import stones as X
import turf as T
from st import Geo, norm, smooth

SOD, MOSS, PEAT, COD = "ST_SodCut", "ST_SodMoss", "ST_Peat", "ST_Cod"
NZ = st.Noise(2201)
st.BAND.update({SOD: (.08, .16), MOSS: (.08, .16), PEAT: (.035, .075), COD: (.10, .32), "ST_Straw": (.10, .21), "ST_Planks": (.13, .28)})


def _sheet(g, mat, P, uv, col=1.0, **k):
    col = np.asarray(col, float)
    st.sheet(g, mat, P, uv, np.broadcast_to(col, P.shape[:2] + (3,)).copy() if col.ndim >= 2 else col, **k)


def child(rng):
    """an own stream for a repaired part: one draw from the building's stream, whatever the part itself uses"""
    return np.random.default_rng(int(rng.integers(1 << 31)))


# ------------------------------------------------------------------------------------------------ firewood
def _discs(sheet):
    """(centres in UV, radius) of the log ends drawn on a sheet"""
    return (np.array([[.25, .25], [.75, .25], [.25, .75], [.75, .75]]), .208) if sheet == "TB_LogEnd" else (np.array([[.5, .5]]), .42)


def billet(g, rng, a, d, ring, pith, R, bark, mats, tone=None, fresh=None, back=True):
    """One piece of split wood from a along d. ring (n, 2): its section in the plane (s, u) across d, pith and R: centre and radius of the log it came from, in that plane; bark (n,) True where
    the ring still is the log's round outside. mats: (split face, round side, end sheet)"""
    a, d = np.asarray(a, float), np.asarray(d, float)
    L = np.linalg.norm(d); D = d / L
    up = np.array([0, 0, 1.0]) if abs(D[2]) < .8 else np.array([1.0, 0, 0])
    s = norm(np.cross(up, D)); u = np.cross(D, s)
    n = len(ring)
    c = ring.mean(0)
    q = ring - c
    fresh = rng.random() < .30 if fresh is None else fresh
    v = rng.uniform(.78, 1.0)
    tone = (np.array([1.0, .84, .62]) * v if fresh else np.array([.86, .82, .76]) * rng.uniform(.55, .95)) if tone is None else np.asarray(tone, float)
    m = max(3, int(L / .11) + 1)
    t = np.linspace(0, 1, m)
    sd = rng.random() * 90
    w = 1 - .10 * np.clip(.5 + .9 * NZ(np.stack([np.repeat(t[:, None], n, 1) * L * 7 + sd, np.repeat(q[None, :, 0], m, 0) * 26, np.repeat(q[None, :, 1], m, 0) * 26], -1), 1.0, 2), 0, 1)
    w = w * (1 - .05 * rng.random() * t[:, None])                                                  # never outside its own cell
    e = .005 * np.clip(NZ(np.column_stack([q * 40, 0 * q[:, 0] + sd]), 1.0, 2), -1, 1)              # sawn and axed: the end is not a plane
    tl1, tl2 = rng.normal(0, .10, 2)
    P = a + D * (t * L)[:, None, None] + s * ((c[0] + q[None, :, 0] * w)[..., None]) + u * ((c[1] + q[None, :, 1] * w)[..., None])
    sl = q[:, 0] * tl1 + q[:, 1] * tl2
    P[0] += D * (sl + e * .5)[:, None]; P[-1] += D * (sl * -1 + e * .5)[:, None]
    per = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([ring, ring[:1]]), axis=0), axis=1))]
    k = np.arange(n); k1 = (k + 1) % n
    side = bark[k] & bark[k1]
    o = rng.random(2)
    ccw = np.sum(q[:, 0] * q[k1, 1] - q[k1, 0] * q[:, 1]) > 0
    for on, mat, col in ((~side, "FreshSplitWood" if fresh else mats[0], tone * [1.02, .98, .94]), (side, mats[1], np.array([.62, .55, .48]) * rng.uniform(.6, 1.0))):
        i = np.nonzero(on)[0]
        if not len(i):
            continue
        tl = st.tile(mat)
        # flat shaded: every split face its own; round side: smooth
        V = np.stack([P[:-1, i], P[1:, i], P[1:, (i + 1) % n], P[:-1, (i + 1) % n]], 2).reshape(-1, 3)
        f = np.arange(len(V)).reshape(-1, 4)
        f = np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]])
        lv = t * L
        U_ = np.stack([np.stack(np.broadcast_arrays(per[i][None], lv[:-1, None]), -1), np.stack(np.broadcast_arrays(per[i][None], lv[1:, None]), -1), np.stack(np.broadcast_arrays(per[i + 1][None], lv[1:, None]), -1),
                       np.stack(np.broadcast_arrays(per[i + 1][None], lv[:-1, None]), -1)], 2).reshape(-1, 2) / tl + o
        nr = None
        if mat == mats[1]:
            r = V - (a + s * pith[0] + u * pith[1]); r = r - D * (r @ D)[:, None]; nr = norm(r)
        if not ccw:
            f = f[:, ::-1]
        fn = np.cross(V[f[:, 1]] - V[f[:, 0]], V[f[:, 2]] - V[f[:, 0]])
        if ((V[f[:, 0]] - (a + s * c[0] + u * c[1])) * fn).sum() < 0:
            f = f[:, ::-1]
        g.add(mat, V, f, U_, np.clip(col * np.ones((len(V), 1)), 0, 1), nr)
    # the ends: rings round the pith, a radial check, splinters at the rim
    cen, dr = _discs(mats[2])
    cc = cen[rng.integers(len(cen))]
    ra = rng.random() * 6.283
    Ro = np.array([[np.cos(ra), -np.sin(ra)], [np.sin(ra), np.cos(ra)]])
    for on, i, sg in ((True, -1, 1), (back, 0, -1)):
        if not on:
            continue
        rho = np.array([1.0, .93, .55, 0.0])[:, None]
        pl_ = q @ np.linalg.lstsq(np.column_stack([q, np.ones(n)]), (P[i] - a) @ D, rcond=None)[0][:2] + ((P[i] - a) @ D).mean()      # the plane of the cut
        ax = pl_[None] * rho + ((P[i] - a) @ D).mean() * (1 - rho) + ((P[i] - a) @ D - pl_)[None] * rho ** 8
        q2 = q[None] * rho[..., None] * w[i][None, :, None]
        rel = .0016 * NZ(np.concatenate([q2 * 40, np.full(q2.shape[:2] + (1,), sd)], -1), 1.0, 2) + np.array([-.0015, .0012, .003, .003])[:, None]
        rel = rel * (rho < 1)
        rr = np.hypot(q2[..., 0] + c[0] - pith[0], q2[..., 1] + c[1] - pith[1])
        rel = rel + .0012 * np.sin(rr / .0055) * (rho < 1)
        Q = a + D * (ax + sg * rel)[..., None] + s * (q2[..., 0] + c[0])[..., None] + u * (q2[..., 1] + c[1])[..., None]
        uv = cc + ((q2 + c - pith) / R * dr) @ Ro.T
        wr = lambda x: np.concatenate([x, x[:, :1]], 1)  # noqa: E731
        col = np.clip(tone * (1.06 if fresh else .96), 0, 1) * np.array([.62, .92, 1, 1])[:, None, None] * np.ones((4, n + 1, 3))
        _sheet(g, mats[2], wr(Q), wr(uv), np.clip(col, 0, 1), out=D * sg)


def _wedge(rng, poly):
    """a cell of the stack -> (ring, pith, R, bark): a quarter, a half or a whole round that fits in it"""
    from scipy.spatial import ConvexHull
    p = poly[ConvexHull(poly).vertices]
    c = p.mean(0)
    p = c + (p - c) * (1 - .0032 / max(np.linalg.norm(p - c, axis=1).min(), .02))
    # points along the outline, the corners kept
    pts = []
    for a, b in zip(p, np.roll(p, -1, 0)):
        l = np.linalg.norm(b - a); k = max(1, int(np.ceil(l / .016)))
        x = np.linspace(0, 1, k, endpoint=False)[:, None]
        pts.append(a + (b - a) * x)
    q = np.vstack(pts)
    r = np.linalg.norm(q - c, axis=1)
    if rng.random() < .16 and r.min() > .030:                                   # a round, not split
        R = min(r.min() * 1.12, .075); pith = c + rng.normal(0, .004, 2)
        full = True
    else:                                                                        # the pith lies at a corner, or just outside it
        d = np.linalg.norm(p[:, None] - p[None], axis=-1)
        i = np.unravel_index(d.argmax(), d.shape)[rng.integers(2)] if rng.random() < .75 else rng.integers(len(p))
        out = norm(p[i] - c)
        pith = p[i] + out * rng.uniform(-.012, .020)
        dm = np.linalg.norm(q - pith, axis=1).max()
        R = dm * rng.uniform(.80, .93)
        full = False
    v = q - pith
    l = np.linalg.norm(v, axis=1)
    bark = l > R
    q = np.where(bark[:, None], pith + v / np.maximum(l, 1e-6)[:, None] * R, q)
    if full:
        bark[:] = True
    # splitting leaves the arrises a little eaten
    q = .82 * q + .09 * (np.roll(q, 1, 0) + np.roll(q, -1, 0))
    return q, pith, R * 1.02, bark


def pack(rng, w, top, step=.108):
    """the front of a stack: cells over x in -w/2..w/2, z in 0..top(x) -> polygons"""
    from scipy.spatial import Voronoi
    p = []
    z, k = step * .5, 0
    H = float(np.max(top(np.linspace(-w / 2, w / 2, 40))))
    while z < H + step:
        x = np.arange(-w / 2 + step * (.25 + .5 * (k % 2)), w / 2, step)
        p.append(np.column_stack([x, 0 * x + z])); z += step * .84; k += 1
    p = np.vstack(p)
    p = p + rng.normal(0, step * .24, p.shape)
    drop = rng.random(len(p)) < .16                                               # where one is missing a bigger one lies
    p = p[~drop]
    p[:, 0] = p[:, 0].clip(-w / 2 + .02, w / 2 - .02); p[:, 1] = p[:, 1].clip(.02, None)
    p = p[p[:, 1] < top(p[:, 0]) - step * .30]
    for it in range(2):
        T_ = np.repeat(top(p[:, 0])[:, None], 1, 1)[:, 0]
        q = np.vstack([p, p * [1, -1], np.column_stack([-w - p[:, 0], p[:, 1]]), np.column_stack([w - p[:, 0], p[:, 1]]), np.column_stack([p[:, 0], 2 * T_ - p[:, 1]])])
        V = Voronoi(q)
        cells = [V.vertices[V.regions[V.point_region[i]]] for i in range(len(p))]
        if it == 0:
            p = .55 * p + .45 * np.array([c.mean(0) for c in cells])
    return cells


def firewood(g, rng, at, L=2.0, H=1.1, D=.46, mats=("SilverPine", "LogBarkless", "EndGrain"), z0=.09, step=.108, sag=1.0, loose=5):
    """Split wood stacked close, its cut ends to the front (at: middle of the foot, x along, y towards you)."""
    r = child(rng)
    ph = r.random() * 40
    top = lambda x: (H - z0) * (1 - .22 * np.clip(np.abs(np.asarray(x, float)) / (L / 2) - .55, 0, 1) ** 1.2 * sag) + .055 * NZ(np.stack([np.asarray(x, float) * 1.7 + ph, 0 * np.asarray(x, float), 0 * np.asarray(x, float)], -1), 1.0, 2)  # noqa: E731
    ex, ey = at.v(1, 0, 0), at.v(0, 1, 0)
    for y in (-D * .28, D * .26):                                                 # kept off the wet ground on two poles
        st.pole(g, mats[1], at(-L / 2 - .05, y, z0 * .42), at(L / 2 + .04, y, z0 * .42), z0 * .52, r, sides=12, col=(.62, .56, .50), tmat=mats[2])
    n = 0
    for c in pack(r, L, top, step):
        if not np.isfinite(c).all() or len(c) < 3 or np.ptp(c[:, 0]) > .4 or np.ptp(c[:, 1]) > .4 or np.ptp(c, axis=0).min() < .025:
            continue
        ring, pith, R, bark = _wedge(r, c)
        y0 = r.normal(0, .014) + (r.random() < .06) * r.uniform(.02, .07)
        l = D * r.uniform(.90, 1.06)
        # billet() takes the section in (s, u) with s = up x D: along y that is -x
        s = norm(np.cross([0, 0, 1.0], ey)); fx = 1 if s @ ex > 0 else -1
        f = np.array([fx, 1])
        billet(g, r, at(0, y0 - l / 2, z0), ey * l, ring * f, pith * f, R, bark, mats)
        n += 1
    for _ in range(loose):                                                        # thrown on top, not stacked yet
        x = r.uniform(-.36, .36) * L
        c = np.array([[-.05, -.035], [.05, -.03], [.045, .03], [-.03, .045]]) * r.uniform(.8, 1.1)
        ring, pith, R, bark = _wedge(r, c)
        a = r.normal(0, .5); zt = z0 + float(top(np.array([x]))[0]) + .035
        d = (ey * np.cos(a) + ex * np.sin(a)) * D * .9 + np.array([0, 0, r.normal(0, .02)])
        billet(g, r, at(x, 0, zt) - d / 2, d, ring, pith, R, bark, mats)
    return n


def chunk(g, rng, a, d, r=.06, mats=("SilverPine", "LogBarkless", "EndGrain"), **k):
    """one loose split billet of about radius r"""
    q = child(rng)
    n = int(q.integers(4, 6)); t = np.sort(q.random(n) * .7 + np.arange(n)) / n * 6.283
    c = np.column_stack([np.cos(t), np.sin(t)]) * r * q.uniform(.8, 1.15, (n, 1))
    ring, pith, R, bark = _wedge(q, c)
    billet(g, q, a, d, ring, pith, R, bark, mats, **k)


# ------------------------------------------------------------------------------------------------ dried cod
_cod = {}


def cod(i):
    """Hangs from the origin (the tie round the tail stock) down -Z, back to -X."""
    if i not in _cod:
        _cod[i] = _make_cod(i)
    return _cod[i]


def _make_cod(i):
    r = np.random.default_rng(3300 + i)
    nz = st.Noise(3310 + i)
    g = Geo()
    L = r.uniform(.50, .66)
    n, m = 40, 27
    t = np.linspace(0, 1, n)
    v = np.linspace(-1, 1, m)
    T_, V = np.meshgrid(t, v, indexing="ij")
    dep = np.interp(t, [0, .05, .14, .32, .55, .78, .93, 1], np.array([.013, .012, .017, .030, .043, .050, .050, .046])) * r.uniform(.9, 1.12)     # half height, back to belly
    wid = np.interp(t, [0, .05, .14, .32, .55, .78, .93, 1], np.array([.007, .007, .010, .017, .022, .024, .024, .022])) * r.uniform(.8, 1.15)      # half thickness
    a0 = r.uniform(.30, .40)
    gape = smooth(t, a0, a0 + r.uniform(.28, .40)) * r.uniform(.55, 1.15)                          # the slit belly, dried open
    a = V * (np.pi - .02 - gape[:, None])                                                         # 0 = the back
    P0 = np.stack([-np.cos(a) * dep[:, None], np.sin(a) * wid[:, None], -T_ * L], -1)
    # it shrank on its bones: the flanks fall in between back and belly, a groove along the side line, dents
    q = np.stack([np.sin(a) * 1.4, -np.cos(a) * 1.4, T_ * 4.5], -1)
    fall = np.exp(-((np.abs(a) - 1.05) / .42) ** 2) * smooth(T_, .10, .35)
    y = P0[..., 1] * (1 - (.30 + .25 * nz(q + 40, .8, 2)) * fall)
    k = 1 + smooth(T_, .02, .2) * (.13 * nz(q, 1.0, 3) + .08 * nz(q * [2.4, 2.4, 1.3] + 9, 1.0, 2))
    x = P0[..., 0] * k; y = y * k
    # the belly walls: thin flaps that rolled in or out, the collar behind the missing head flares into horns
    fl = smooth(np.abs(V), .60, 1.0) * smooth(gape, .1, .8)[:, None]
    o1, o2 = r.uniform(-.5, 1.3, 2)
    oo = np.where(V > 0, o1, o2) + .7 * nz(np.stack([V * 2, T_ * 3.2, 0 * T_ + 30], -1), 1.0, 2)
    sgn = np.sign(V)
    y = y + sgn * fl * wid[:, None] * 1.15 * oo
    x = x - fl * dep[:, None] * .20 * (1 + nz(q + 60, 1.2, 2))
    col = smooth(T_, .80, 1.0)
    y = y * (1 + .55 * col * r.uniform(.3, 1.2)); x = x * (1 + .16 * col)
    horn = np.exp(-((np.abs(V) - .62) / .17) ** 2) * r.uniform(.03, .075) * np.where(V > 0, r.uniform(.5, 1.2), r.uniform(.5, 1.2))
    z = P0[..., 2] - smooth(T_, .78, 1.0) * (horn - .020 * np.exp(-(V / .3) ** 2) + .014 * nz(np.stack([V * 6, 0 * V, 0 * V + 7], -1), 1.0, 2))
    b, b2, tw = r.normal(0, .022), r.normal(0, .015), r.normal(0, .55)
    th = tw * T_ ** 1.3
    c, s = np.cos(th), np.sin(th)
    P = np.stack([x * c - y * s + b * np.sin(np.pi * T_), x * s + y * c + b2 * np.sin(np.pi * T_ * 1.3), z], -1)
    N = norm(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)))
    if ((P - P.mean(1, keepdims=True)) * N).sum() < 0:
        N = -N
    tone = r.uniform(.80, 1.0) * np.array([1.0, r.uniform(.96, 1.0), r.uniform(.90, .99)])
    vv = lambda T_: T_ * .955 + .02  # noqa: E731
    dent = np.clip(1 + 1.1 * nz(q, 1.0, 3), .72, 1.0)
    _sheet(g, COD, P, np.stack([.25 + V * .245, vv(T_)], -1), dent[..., None] * tone, out=N)
    s0 = int(n * a0)
    th_ = (.0018 + .0065 * smooth(T_, .1, .5) * (1 - .8 * np.abs(V) ** 2.5))[..., None]
    I = P - N * th_
    dk = (1 - .30 * (1 - smooth(gape, .0, .6))[:, None] - .16 * (1 - np.abs(V)))[..., None] * tone
    _sheet(g, COD, I[s0:], np.stack([.70 + V * .195, vv(T_)], -1)[s0:], dk[s0:], out=-N[s0:])
    for e, sg in ((0, -1), (-1, 1)):                                                              # the cut edges
        E = np.stack([P[s0:, e], I[s0:, e]], 1)
        _sheet(g, COD, E, np.stack([np.stack([np.full(n - s0, .515), vv(t[s0:])], -1), np.stack([np.full(n - s0, .525), vv(t[s0:])], -1)], 1), .92 * tone, out=np.repeat(np.gradient(P, axis=1)[s0:, e][:, None] * sg, 2, 1))
    E = np.stack([P[-1], I[-1]], 1)
    _sheet(g, COD, E, np.stack([np.stack([.70 + v * .19, 0 * v + .955], -1), np.stack([.70 + v * .19, 0 * v + .97], -1)], 1), .85 * tone, out=(0, 0, -1))

    def fin(root, dirs, h, v0, sw, stiff=.010):
        """a dried fin: lies back along the body, crumpled, its edge torn"""
        k_ = len(root)
        j = np.linspace(0, 1, 5)
        cr = np.stack([nz(np.stack([np.arange(k_) * 1.1 + v0 * 50, 0 * np.arange(k_) + w * 1.6, 0 * np.arange(k_) + i], -1), 1.0, 2) for w in j], 1)
        h = h * (1 + .30 * nz(np.stack([np.arange(k_) * 2.3, 0 * np.arange(k_) + v0 * 30, 0 * np.arange(k_)], -1), 1.0, 1))
        sd = norm(np.cross(dirs, np.gradient(root, axis=0)))
        Q = root[:, None] + dirs[:, None] * (j[None] * h[:, None])[..., None] + sd[:, None] * (cr * stiff * j[None])[..., None] + np.array([0, 0, -1.0]) * (sw * j[None] * h[:, None])[..., None]
        uv = np.stack(np.broadcast_arrays(.905 + .09 * j[None], (v0 + .20 * np.arange(k_) / k_)[:, None]), -1)
        nn = norm(np.cross(np.gradient(Q, axis=0), np.gradient(Q, axis=1)))
        for sg in (1, -1):
            _sheet(g, COD, Q + nn * .0011 * sg, uv, tone * np.linspace(1, .86, 5)[None, :, None], out=nn * sg)
    mid = m // 2
    for (p0, p1, h) in ((.17, .33, .020), (.37, .58, .024), (.63, .80, .026)):                      # on the back, folded down against it
        j = np.where((t > p0) & (t < p1))[0]
        w = np.sin(np.linspace(.5, 2.7, len(j)))
        fin(P[j, mid] - N[j, mid] * .003, norm(N[j, mid] + np.array([0, r.normal(0, .5), 0])), h * w * r.uniform(.5, 1.0), p0, r.uniform(.5, 1.3))
    for (p0, p1, h) in ((.15, .27, .017),):
        j = np.where((t > p0) & (t < p1))[0]
        p = (P[j, 0] + P[j, -1]) / 2
        fin(p, norm(np.stack([0 * j + 1.0, 0 * j + r.normal(0, .4), 0 * j], -1)), h * np.sin(np.linspace(.5, 2.7, len(j))), .5, r.uniform(.5, 1.2))
    f = np.linspace(-1, 1, 9)                                                                       # the tail above the tie: closed like a fan, its lobes curling
    root = np.stack([f * .012, .003 * np.sin(f * 3), 0 * f - .012], -1)
    d = norm(np.stack([f * r.uniform(.25, .50), .16 * np.sin(f * 4 + i) + r.normal(0, .1), 0 * f + 1.0], -1))
    fin(root, d, .062 + .022 * np.abs(f), .75, 0, .014)
    return g


def cod_rail(g, rng, a, b, r, step=(.12, .19), s=(.85, 1.15), dens=.92, d=.005, mat="HempRope", **_):
    """Pairs tied by the tail stock and thrown over the pole a-b, close together, each pair at its own height."""
    q_ = child(rng)
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a); ax = (b - a) / L
    q = np.array([-ax[1], ax[0], 0]) / np.hypot(*ax[:2])
    up = np.array([0, 0, 1.0])
    x = .06
    while x < L - .05:
        if q_.random() < dens:
            dz = q_.uniform(.015, .055)
            base = q_.normal(0, .5)
            for sd in (1, -1):
                z = q_.uniform(*s)
                p = a + ax * (x + q_.normal(0, .008)) + q * sd * (r + .010) - up * (dz + q_.uniform(0, .02))
                A, B = q_.normal(0, .05, 2)
                ca, sa, cb, sb = np.cos(A), np.sin(A), np.cos(B), np.sin(B)
                M = st.rotz(np.arctan2(ax[1], ax[0]) + sd * np.pi / 2 + base + q_.normal(0, .45)) @ np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
                o = cod(int(q_.integers(9))).moved(M * z, p)
                c = q_.uniform(.82, 1.0) * np.array([1, 1 + q_.normal(0, .012), 1 + q_.normal(0, .03)])
                for m in o.p:
                    o.p[m] = [w[:3] + (np.clip(w[3] * c, 0, 1),) + tuple(w[4:]) for w in o.p[m]]
                g.join(o)
                # two turns of twine round the tail stock
                k = np.linspace(0, 2 * np.pi * 2.2, 26)
                st.rope(g, p + np.column_stack([np.cos(k) * .0135, np.sin(k) * .0095, -.004 - k * .0007]) @ st.rotz(np.arctan2(M[1, 0], M[0, 0])).T, d * .8, mat, 5, (.72, .66, .55))
            k = np.linspace(-.5 * np.pi, .5 * np.pi, 9)                               # and the bight over the pole, down to both tails
            for o_ in (-.005, .005):
                top = a + ax * (x + o_) + q * (np.sin(k) * (r + d * .5))[:, None] + up * (np.cos(k) * (r + d * .5))[:, None]
                st.rope(g, np.vstack([[top[0] - up * (dz + .01)], top, [top[-1] - up * (dz + .01)]]), d, mat, 5, (.80, .74, .62))
        x += q_.uniform(*step)
    return g


# ------------------------------------------------------------------------------------------------ turf walls
def klambra(g, place, L, H, rng, z0=.0, hc=(.22, .28), wb=(.17, .36), strip=(.040, .062), tufts=1.0, res=1.0, skip=None, seed=0, mossy=-.42):
    """Herringbone turf (klambra) after Laufas: leaning spade-cut blocks, each standing out or back by a few centimetres, joints that have opened and crumbled, long flat strips of sod with
    torn edges between the courses, dead grass and root hair hanging out of every joint."""
    Hf = (lambda s: np.asarray(H(np.ravel(s)), float).reshape(np.shape(s))) if callable(H) else (lambda s: np.full(np.shape(s), float(H)))
    rng = child(rng)
    z, k = z0, 0
    W = T.Turfy(seed)
    nz = st.Noise(int(rng.integers(1e6)))
    Hm = float(np.max(Hf(np.linspace(0, L, 200))))
    ed, bl = [], []
    while z < Hm - .02:
        h = rng.uniform(*hc)
        if Hm - z < h * 1.5:
            h = Hm - z
        lean0 = rng.uniform(.42, .75) * (1 if k % 2 else -1)
        s = -rng.random() * .3 - abs(lean0) * h
        l0 = lean0 * h
        while s < L + abs(lean0) * h:
            w = rng.uniform(*wb) * (1.35 if rng.random() < .08 else 1)
            l1 = (lean0 + rng.normal(0, .10)) * h
            y = _block(g, place, rng, nz, W, s, w, z, h, l0, l1, L, Hf, res, skip, mossy)
            if y is not None:
                bl.append((s, w, z, h, l0, y))
            s += w; l0 = l1
        ed.append((z + h * .02, .35, .0))
        z += h
        hs = rng.uniform(*strip)
        s = -rng.random() * .8
        while s < L:
            w = rng.uniform(.35, .95)
            if rng.random() < .94:
                _strip(g, place, rng, nz, W, s, min(s + w, L), z, hs, L, Hf, skip, res, mossy)
            s += w * rng.uniform(.97, 1.0)
        ed.append((z + hs * .15, 1.0, .012))                                       # hangs from under the strip, over the course below
        z += hs
        k += 1
    hd = lambda p, o: np.arctan2(o[:, 1], o[:, 0])  # noqa: E731
    for z, f, y in ed:                                                            # dead grass in beards along the strips, green tufts here and there
        m = int(L * 60 * tufts * f)
        q = rng.random(m) * L
        q = q[nz(np.column_stack([q, q * 0 + z * 3]), 1.3, 3) + rng.normal(0, .12, len(q)) > .02]
        ok = z < Hf(q) - .02
        if skip:
            ok &= ~skip(q, np.full(len(q), z))
        q = q[ok]
        if not len(q):
            continue
        p = place(q, np.full(len(q), y - .010), np.full(len(q), z) + rng.normal(0, .010, len(q)))
        o = place(q, np.full(len(q), 1.0), np.full(len(q), z)) - p
        T.fringe(g, rng, p, o[:, :2], 9, .10, .0030, .90, 1.05)
        j = rng.random(len(q)) < .14
        if j.any():
            i = np.repeat(np.nonzero(j)[0], 16)
            T.blades(g, rng, p[i] + rng.normal(0, .012, (len(i), 3)), hd(p, o)[i] + rng.normal(0, .8, len(i)), rng.gamma(9, .014, len(i)), .0036 * rng.uniform(.7, 1.3, len(i)),
                     rng.uniform(.3, 1.1, len(i)), rng.uniform(.3, 1.4, len(i)), rng.choice(T.GREEN, len(i)), 3, tint=.8)
    if bl and tufts > 0:                                                          # root hair: a short fuzz along the arrises of the blocks, thinner on their faces
        b = np.array(bl)
        m = int(len(b) * 30 * min(tufts, 1.0))
        i = rng.integers(0, len(b), m)
        v = rng.random(m); e = rng.random(m)
        u = np.where(e < .55, rng.choice([.03, .97], m), rng.random(m)); v = np.where((e > .55) & (e < .8), rng.choice([.03, .96], m), v)
        q = b[i, 0] + b[i, 1] * u + b[i, 4] * (v - .5); z = b[i, 2] + b[i, 3] * v
        ok = (q > 0) & (q < L) & (z < Hf(np.clip(q, 0, L)) - .02)
        if skip:
            ok &= ~skip(q, z)
        q, z, y = q[ok], z[ok], b[i[ok], 5]; m = len(q)
        p = place(q, y - .012, z); o = place(q, np.full(m, 1.0), z) - p
        T.blades(g, rng, p, hd(p, o) + rng.normal(0, 1.0, m), rng.uniform(.015, .055, m), rng.uniform(.0008, .0016, m), rng.uniform(.7, 1.9, m), rng.uniform(.1, 1.3, m), rng.choice(T.DEAD, m), 2, tint=.62)


def courses(g, place, a, b, H, rng, seed=0, h=(.065, .11), mossy=-.30, tufts=1.0):
    """Levelling sods: flat layers from z = 0 up to H(s), each sod with its own thickness, length and torn lower edge."""
    Hf = lambda s: np.asarray(H(np.ravel(s)), float).reshape(np.shape(s))  # noqa: E731
    W = T.Turfy(seed); nz = st.Noise(int(rng.integers(1e6)))
    Hm = float(Hf(np.linspace(a, b, 300)).max())
    z = 0.0
    while z < Hm:
        t = rng.uniform(*h)
        s = a - rng.random() * .4
        while s < b:
            w = rng.uniform(.28, .70)
            _strip(g, place, rng, nz, W, max(s, a), min(s + w, b), z, t * rng.uniform(.95, 1.2), b, Hf, None, .62, mossy)
            s += w * rng.uniform(.97, 1.0)
        m = int((b - a) * 22 * tufts)
        q = a + rng.random(m) * (b - a); q = q[z < Hf(q) - .02]
        if len(q):
            p = place(q, 0 * q - .008, 0 * q + z + .01); o = place(q, 0 * q + 1.0, 0 * q + z) - p
            T.fringe(g, rng, p, o[:, :2], 5, .09, .0030, .92, 1.1)
        z += t


def _relief(nz, q, a=1.0):
    """a cut turf face: soft hollows, washed-out beds, crumbs; nothing sharp but the holes where crumbs fell out"""
    return a * (.010 * nz(q, 5.0, 2) + .006 * nz(q + 30, 17.0, 2) + .0035 * nz(q + 90, 46.0, 2) - .016 * smooth(nz(q + 60, 9.0, 3), .38, .85))


def _uvd(uvS, uvZ, Y, a, b):
    """carries the texture round the sides: how far a point lies back is added to the way it has gone sideways or up. a, b: -1..1 where in the piece"""
    d = np.clip(np.quantile(Y, .7) - Y, 0, .12)
    s = np.abs(a) > np.abs(b)
    return uvS + np.where(s, np.sign(a) * d, 0), uvZ + np.where(~s, np.sign(b) * d, 0)


def _block(g, place, rng, nz, W, s, w, z, h, l0, l1, L, Hf, res, skip, mossy):
    sc, zc = s + w / 2, z + h / 2
    if sc < -.02 or sc > L + .02:
        return None
    top = float(Hf(np.array([np.clip(sc, 0, L)]))[0])
    if z > top - .03 or (skip and skip(np.array([sc]), np.array([zc]))[0]):
        return None
    nu, nv = max(8, int(w / .0185 * res)) + 4, max(8, int(h / .0185 * res)) + 4
    a = np.r_[-1.0, -1.0, np.linspace(-1, 1, nu - 4), 1.0, 1.0]; b = np.r_[-1.0, -1.0, np.linspace(-1, 1, nv - 4), 1.0, 1.0]
    u, vb = np.meshgrid(a, b, indexing="ij"); v = (vb + 1) / 2
    r1 = np.zeros_like(u); r1[0] = r1[-1] = 1; r1[:, 0] = r1[:, -1] = 1                    # the last two rings turn back into the joint
    r2 = np.zeros_like(u); r2[1] = r2[-2] = 1; r2[:, 1] = r2[:, -2] = 1; r2 = np.maximum(r2, r1)
    lean = (l0 + l1) / 2
    gp = .006                                                                          # the joints have opened
    S = s + gp / 2 + (w - gp) * (u + 1) / 2 + (l0 * (1 - u) / 2 + l1 * (1 + u) / 2) * (v - .5)
    Z = z + v * (h + .008) - .004
    S = S + .016 * nz(np.stack([S * 1.5, Z * 3, 0 * u], -1), 1.6, 2)
    Z = Z + .012 * nz(np.stack([S * 1.2, Z * 2, 0 * u + 7], -1), 1.2, 2)
    q = np.stack([S, Z, 0 * S + s * .37], -1)
    e = np.minimum((1 - np.abs(u)) * w / 2, np.minimum(v, 1 - v) * h)
    er = np.maximum(.013 + .013 * nz(q, 5.0, 2) + .005 * nz(q, 21.0, 2), .003)
    crumble = -.030 * np.exp(-(e / er) ** 1.25)
    slump = -.045 * smooth(nz(np.array([[s * 1.3, z * 2, 5.0]]), 1.0, 2)[0], .45, .95) * (.3 + .7 * np.abs(nz(q + 9, 2.0, 2)))
    out = float(np.clip(rng.normal(.004, .018), -.032, .036))                          # no two stand in one plane
    tip = rng.normal(0, .016) * u + (rng.uniform(.0, .030) * (v - .45))                  # and each hangs over a little, leaving its foot in the shade
    beds = .0030 * np.sin(((S - sc) * -.45 + (Z - z) * .9) * 210 + 6 * nz(q, 3.0, 2))
    Y = out + tip + crumble + slump + beds + _relief(nz, q) - r2 * .030 - r1 * .050
    S = np.clip(S, 0, L); Z = np.minimum(Z, Hf(S))
    P = place(np.array([sc]), np.array([0.]), np.array([zc]))
    m = MOSS if W.moss(P)[0] + mossy + rng.normal(0, .16) > 0 else SOD
    us, uz = _uvd(S - sc, Z - z, Y, u, vb)
    T._surf(g, m, place, S, Y, Z, us, uz, np.arctan2(h, lean) - np.pi / 2 + rng.normal(0, .25), rng, W, .38 * r1 + .22 * r2 + .20 * np.exp(-e / .010) - .05 * rng.random())
    return out


def _strip(g, place, rng, nz, W, a, b, z, h, L, Hf, skip, res, mossy):
    """A long flat sod: a straight-faced thin layer, its lower edge torn, ends where the next begins."""
    a, b = max(a, 0), min(b, L)
    if b - a < .06:
        return
    n = max(5, int((b - a) / .015 * max(res, .5)))
    if skip is not None:
        k = ~skip(np.linspace(a, b, n), np.full(n, z))
        if not k.any():
            return
        i = np.where(k)[0]; r = max(np.split(i, np.where(np.diff(i) != 1)[0] + 1), key=len)
        x = np.linspace(a, b, n); a, b = x[r[0]], x[r[-1]]
        if b - a < .06:
            return
        n = max(5, int((b - a) / .015 * max(res, .5)))
    x = np.r_[a, np.linspace(a, b, n), b]; w = np.r_[-1.0, -1.0, np.linspace(-1, 1, 6), 1.0, 1.0]
    s, vb = np.meshgrid(x, w, indexing="ij")
    r1 = np.zeros_like(s); r1[0] = r1[-1] = 1; r1[:, 0] = r1[:, -1] = 1
    r2 = r1.copy(); r2[:, 1] = r2[:, -2] = 1
    v = (vb + 1) / 2
    q = np.stack([s, v * h * .8 + z, 0 * s + 3], -1)
    one = lambda f, k_: nz(np.stack([s * f, 0 * s + z * 5, 0 * s + k_], -1), 1.0, 2)  # noqa: E731
    out = rng.uniform(.000, .020)
    Y = out + .010 * one(3.0, 0) + _relief(nz, q + 7, .8) - r2 * .022 - r1 * .040 - .034 * smooth(one(2.4, 50), .40, .85) - .007 * np.exp(-((s - a) / .02) ** 2) - .007 * np.exp(-((b - s) / .02) ** 2)
    lo = -.10 - .35 * np.clip(one(11.0, 20), -.4, 1) - .16 * one(37.0, 25)                # torn along the bottom, straighter on top
    hi = 1.12 + .16 * one(5.0, 28)
    Z = z + h * (lo + (hi - lo) * v)
    Z = Z + .012 * nz(np.stack([s * 1.2, Z * 2, 0 * s + 7], -1), 1.2, 2)
    H = Hf(s)
    if z > H.mean() - .01:
        return
    Z = np.minimum(Z, H)
    P = place(np.array([(a + b) / 2]), np.array([0.]), np.array([z]))
    m = MOSS if W.moss(P)[0] + mossy + rng.normal(0, .2) > 0 else SOD
    us, uz = _uvd(s, Z, Y, np.zeros_like(s), vb)
    T._surf(g, m, place, s, Y, Z, us, uz, rng.normal(0, .06), rng, W, .40 * r1 + .20 * r2 + .10 * (v < .2) - .06)


# ------------------------------------------------------------------------------------------------ the edge of a sod roof
def _fields(F, P, dark):
    """the paint of the grass skin (as in turf.sod_sheet), so that what is turned down over the edge has the colour of what it hangs from"""
    if F is None:
        return np.full(P.shape[:-1] + (3,), .8) * dark
    gr, mo = F.green(P)[..., None], F.moss(P)[..., None]
    c = np.array([1.0, .95, .84]) * (1 - gr) + np.array([.74, .88, .52]) * gr
    return (c * (1 - mo) + np.array([.62, .74, .30]) * mo) * dark


def band(g, rng, E, out, drop=.055, proud=.030, F=None, dark=.80, back=.06, seed=0):
    """The skin of matted grass turned down over its edge E (n, 3), out (n, 2): it closes the gap to the sods below, and with a big drop the open end of a ridge. drop: scalar or per point"""
    E, out = np.asarray(E, float), norm(np.asarray(out, float))
    l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))]
    n = max(4, int(l[-1] / .022))
    s = np.linspace(0, l[-1], n)
    f = lambda a: np.stack([np.interp(s, l, a[:, k]) for k in range(a.shape[1])], 1)  # noqa: E731
    e, o = f(E), norm(f(out))
    dr = np.interp(s, l, np.broadcast_to(np.asarray(drop, float), (len(E),)))
    q = np.column_stack([s, 0 * s + seed, 0 * s])
    pr = proud * (1 + .5 * NZ(q * 3.1, 1.0, 2)); rag = 1 + .45 * NZ(q * 9 + 5, 1.0, 2) + .25 * NZ(q * 31 + 5, 1.0, 1)
    dd = np.clip(dr * rag, dr * .35, None)
    ys = np.stack([0 * s - .004, pr * .55, pr * .95, pr, pr * .85, pr * .55, 0 * s - back], 1)
    zs = np.stack([0 * s, 0 * s - .004, -.16 * dd, -.50 * dd, -.82 * dd, -1.0 * dd, -.92 * dd], 1)
    P = np.concatenate([e[:, None, :2] + o[:, None] * ys[..., None], (e[:, None, 2] + zs)[..., None]], -1)
    P[:, 2:6] += .004 * NZ(P[:, 2:6] * 40, 1.0, 2)[..., None] * np.concatenate([o, 0 * s[:, None]], 1)[:, None]
    v = np.concatenate([0 * s[:, None], np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=-1), 1)], 1)
    c = _fields(F, P, dark) * np.array([1.0, 1.0, .95, .80, .62, .48, .30])[None, :, None]
    d3 = np.concatenate([o, 0 * s[:, None] + .5], 1)
    _sheet(g, "ST_SodMat", P, np.stack([np.repeat(s[:, None], 7, 1), v], -1) / st.tile("ST_SodMat") + rng.random(2), np.clip(c, 0, 1), out=np.repeat(d3[:, None], 7, 1))


def sod_edge(g, rng, E, out, h=.2, depth=.30, rows=None, proud=.03, closed=False, sag=.0, seed=0, layer=(.055, .095), fr=1.0, green=.4, F=None, dark=.80):
    """The cut edge of a sod roof: the grass skin turned down over it, below it separate cut sods stacked two or three deep: crumbling soil with roots, upright faces, open joints, stones and dead grass in them."""
    E, out = np.asarray(E, float), norm(np.asarray(out, float))
    r_ = child(rng)
    band(g, r_, E, out, .046, proud + .014, F, dark, back=.08)
    rng = r_
    l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))]
    nz = st.Noise(800 + int(rng.integers(9e5)))
    f = lambda a, s: np.stack([np.interp(s, l, a[:, k]) for k in range(a.shape[1])], 1)  # noqa: E731
    z, r = .012, 0
    W = T.Turfy(seed)
    pf, of = [], []
    # section ring of one sod: back top, along its top to the front, down a nearly upright face, back under
    yy = np.array([-1, -.45, -.14, -.045, -.012, 0, .002, .001, -.001, -.004, -.014, -.05, -.16, -1.0]); zz = np.array([1.12, 1.10, 1.07, 1.03, .97, .86, .70, .54, .38, .22, .08, -.02, -.07, -.08])
    m = len(yy)
    while z < h - .02:
        t = min(rng.uniform(*layer), h - z)
        if h - z - t < .03:
            t = h - z
        s = -rng.random() * .4 if not closed else 0.0
        while s < l[-1]:
            w = rng.uniform(.22, .55)
            a, b = max(s, 0) - (.004 if s > 0 else 0), min(s + w, l[-1]) + .004
            if l[-1] - b < .12:
                b = l[-1]
            if b - a > .05:
                n = max(6, int((b - a) / .025))
                x = np.r_[a, a, np.linspace(a, b, n), b, b]
                X_, J = np.meshgrid(x, np.arange(m + 1) % m, indexing="ij")
                fp = f(E, np.clip(x, 0, l[-1])); fo = norm(f(out, np.clip(x, 0, l[-1])))
                q = np.stack([X_, yy[J] * depth * .8 + 5 * r, zz[J] * t + z], -1)
                pr = proud * (1 - .45 * r) + rng.normal(0, .010) + .014 * nz(np.stack([x, 0 * x + r, 0 * x], -1), 2.4, 2)
                front = np.exp(-((yy[J]) / .12) ** 2)
                ed = np.minimum(X_ - a, b - X_)
                Y = yy[J] * depth + pr[:, None] + front * (_relief(nz, q, 1.25) + .006 * nz(q * [1, 1, 1], 24.0, 2) - .026 * smooth(nz(q + 77, 3.4, 2), .35, .9) - .020 * np.exp(-(ed / .012) ** 1.3))
                Zz = -z - (1 - zz[J]) * t + front * (.009 * nz(np.stack([X_, 0 * X_ + 8, 0 * X_], -1), 2.2, 2) + .007 * nz(q + 8, 19.0, 2) * (np.abs(zz[J] - .5) > .3)) - sag * r * .01
                cap = np.zeros(len(x)); cap[0] = cap[-1] = 1
                Y = Y * (1 - cap[:, None]) + (-.5 * depth) * cap[:, None]; Zz = Zz * (1 - cap[:, None]) + (-z - .5 * t) * cap[:, None]
                P_ = np.concatenate([(fp[:, None, :2] + fo[:, None] * Y[..., None]), (fp[:, 2][:, None] + Zz)[..., None]], -1)
                per = np.r_[0, np.cumsum(np.hypot(np.diff(yy[np.r_[0:m, 0]]) * depth, np.diff(zz[np.r_[0:m, 0]]) * t))]
                mt = MOSS if W.moss(P_[n // 2, 4][None])[0] + rng.normal(0, .2) > .42 else SOD
                tl = st.tile(mt); o = rng.random(2)
                c = W.paint(P_) * rng.uniform(.84, 1.0) * (1 - .30 * smooth(-yy[J], .02, .4) - .18 * front * smooth(-_relief(nz, q, 1.0), .004, .02))[..., None]
                c = np.clip(c * (1 - .06 * r), 0, 1)
                _sheet(g, mt, P_[1:-1], np.stack([X_ / tl + o[0], per[None] / tl + o[1] + 0 * X_], -1)[1:-1], c[1:-1], away=P_.mean((0, 1)))
                for e, q_ in ((0, 1), (-1, -2)):
                    tg = P_[e, 0] - P_[len(x) // 2, 0]
                    Q = np.stack([P_[q_], P_[q_] * .5 + P_[e] * .5, P_[e]]); y_ = np.stack([Y[q_], (Y[q_] + Y[e]) / 2, Y[e]]); z_ = np.stack([Zz[q_], (Zz[q_] + Zz[e]) / 2, Zz[e]])
                    _sheet(g, mt, Q, np.stack([y_, z_], -1) / tl + o + .37, np.stack([c[q_], c[q_] * .92, c[q_] * .85]), out=tg)
                k = np.linspace(2, len(x) - 3, max(2, int((b - a) / .02))).astype(int)
                pf.append(P_[k, 5]); of.append(fo[k])
            s += w * rng.uniform(.98, 1.0)
        z += t; r += 1
    if fr and pf:
        p, o = np.concatenate(pf), np.concatenate(of)
        T.fringe(g, rng, p, o, max(1, int(round(3 * fr))), .085, .0032, dead=1 - green * .35, droop=1.1)
        q = p[rng.integers(0, len(p), int(len(p) * 3.0 * fr))]                       # roots out of the cut face
        n = len(q)
        T.blades(g, rng, q - [0, 0, 1] * rng.uniform(0, .08, (n, 1)), rng.random(n) * 6.28, rng.uniform(.02, .09, n), rng.uniform(.0008, .0016, n), rng.uniform(1.6, 2.7, n), rng.uniform(-.3, .6, n), rng.choice(T.DEAD, n), 2, tint=.6)
    return h


# ------------------------------------------------------------------------------------------------ peat
def _brick(rng, nz):
    """A dried peat: cut with the iron as a long brick, then shrunk: narrower at one end, bent, its edges crumbled, a crack or two. Centred, long along x."""
    n = (13, 7, 6)
    P, F, m = [], [], 0
    for ax in range(3):
        for s in (-1, 1):
            i, j = [k for k in range(3) if k != ax]
            a, b = np.meshgrid(np.linspace(-1, 1, n[i]), np.linspace(-1, 1, n[j]), indexing="ij")
            q = np.zeros(a.shape + (3,)); q[..., i], q[..., j], q[..., ax] = a, b, s
            t = st.grid_tris(n[i], n[j])
            F.append((t[:, ::-1] if (s < 0) ^ (ax == 1) else t) + m)
            P.append(q.reshape(-1, 3)); m += a.size
    P, F = np.vstack(P), np.vstack(F)
    sz = np.array([rng.uniform(.20, .35), rng.uniform(.095, .135), rng.uniform(.060, .090)]) / 2
    tp = rng.uniform(-.24, .24)
    p = P * sz
    p[:, 1:] *= (1 + tp * P[:, :1])
    rd = rng.uniform(.012, .024)
    lim = np.maximum(sz * [1, 1 - abs(tp), 1 - abs(tp)] - rd, .004)
    c = np.clip(p, -lim, lim); v = p - c
    l = np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    p = c + v / l * np.minimum(l, rd * 1.15)
    o = rng.random(3) * 50
    d = norm(p / sz)
    p = p + d * (.009 * nz(p * 13 + o, 1.0, 2) + .0055 * nz(p * 42 + o, 1.0, 2) - .010 * smooth(nz(p * 24 + o + 9, 1.0, 2), .35, .8))[:, None]
    for _ in range(int(rng.integers(0, 3))):                                    # drying cracks right across
        x0, sl = rng.uniform(-.6, .6) * sz[0], rng.normal(0, .4)
        g_ = p[:, 0] - x0 - sl * p[:, 1] - .006 * nz(p * 30 + o, 1.0, 2)
        k = np.exp(-(g_ / .0055) ** 2)
        p = p - d * [0, 1, 1] * (k * rng.uniform(.007, .016))[:, None]
    x = p[:, 0] / sz[0]
    p[:, 2] += rng.normal(0, .010) * x ** 2 + rng.normal(0, .003) * x
    p[:, 1] += rng.normal(0, .010) * x ** 2
    return p, F


def peat_stack(g, at, rng, L=1.9, D=.95, H=1.05, tufts=1.0):
    """A peat stack as on Lewis: outer peats laid slanting, course against course, but none quite like the next: slips, gaps, broken and fallen ones, a heaped top; brown, shaggy with rootlets.
    at: middle of the front foot, X along."""
    rng = child(rng)
    nz = st.Noise(int(rng.integers(9e5)))
    temp = [_brick(rng, nz) for _ in range(26)]
    fib, fdir = [], []
    tl = st.tile(PEAT)

    def lay(c, X_, N_, k=1.0):
        p, f = temp[int(rng.integers(len(temp)))]
        X_ = norm(np.asarray(X_, float)); N_ = np.asarray(N_, float); N_ = norm(N_ - X_ * (N_ @ X_)); Y_ = np.cross(N_, X_)
        R_ = np.column_stack([X_, Y_, N_]) * rng.choice([-1, 1], 3)
        if np.linalg.det(R_) < 0:
            R_[:, 1] *= -1
        q, n, t, sd = st.split_box(p, st.vnormals(p, f), f)
        o = rng.random(2)
        uv = np.stack([np.where(sd == 0, q[:, 1], q[:, 0]), np.where(sd == 2, q[:, 1], q[:, 2])], 1) / tl + o
        w = np.array(at.o) + (q * k @ R_.T + c) @ at.M.T
        v = rng.uniform(.70, 1.0) * (1 if rng.random() < .85 else .72)
        dry = rng.uniform(0, 1)
        col = v * (np.array([1.0, .93, .86]) * (1 - dry) + np.array([1.12, 1.03, .92]) * dry)
        col = np.clip(col * (1 - .35 * smooth(-(np.linalg.norm(q * [0, 1, 1], axis=1) - .048), 0, .02))[:, None], 0, 1)
        g.add(PEAT, w, t, uv, col, n @ R_.T @ at.M.T)
        j = rng.integers(0, len(q), int(7 * tufts))
        fib.append(w[j]); fdir.append(n[j] @ R_.T @ at.M.T)
    pth = st.Path(st.rounded([(-L / 2, -D), (L / 2, -D), (L / 2, 0), (-L / 2, 0)], .26, True, 8), True)
    z, k = 0.0, 0
    while z < H - .12:
        lean = rng.uniform(.62, 1.02)
        ch = .275 * np.sin(lean) + .03
        s = rng.random() * .05
        ins = .055 + (z / H) ** 1.6 * .16
        while s < pth.L:
            c, t, n = (v[0] for v in pth.at(np.array([s])))
            t3, n3 = np.append(t, 0), np.append(n, 0)
            d = (1 if k % 2 else -1)
            a = lean + rng.normal(0, .15)
            if rng.random() < .05:                                              # one laid flat to fill a hole
                X_ = n3 + t3 * rng.normal(0, .4)
            else:
                X_ = np.array([0, 0, 1]) * np.sin(a) + t3 * d * np.cos(a) - n3 * rng.normal(.08, .10)
            if rng.random() > .035:
                lay(np.append(c - n * (ins + rng.normal(0, .020)), z + ch / 2 + rng.normal(0, .020)), X_, np.cross(X_, n3) + rng.normal(0, .16, 3), rng.uniform(.92, 1.08))
            s += .086 / np.sin(lean) * rng.uniform(.80, 1.16)
        z += ch * .90; k += 1
    top = z
    a = np.linspace(0, pth.L, 90)                                               # the dark heart
    c, _, n = pth.at(a)
    zz = np.linspace(-.05, top + .02, 6)
    Q = np.concatenate([np.repeat((c - n * .13)[:, None], 6, 1) - n[:, None] * (.16 * (zz / H).clip(0, 1) ** 1.6)[None, :, None], np.repeat(zz[None], 90, 0)[..., None]], -1)
    w = lambda q: np.array(at.o) + q @ at.M.T  # noqa: E731
    _sheet(g, PEAT, w(Q), Q[..., [0, 2]] / tl, .40, out=np.concatenate([np.repeat(n[:, None], 6, 1), np.zeros((90, 6, 1))], -1) @ at.M.T)
    C = Q[:, -1]
    _sheet(g, PEAT, w(np.stack([C, C * .0 + [0, -D / 2, top + .10]], 1)), np.stack([C[:, :2], 0 * C[:, :2]], 1) / tl, .45, out=(0, 0, 1))
    for _ in range(int(66 * L * D)):                                             # what was thrown on last
        x, y = rng.uniform(-.46, .46) * L, rng.uniform(-.42, .42) * D
        f = max(0, 1 - (abs(2 * x / L)) ** 2.5) * max(0, 1 - abs(2 * y / D) ** 2)
        a = rng.random() * 6.28
        lay([x * .9, y * .9 - D / 2, top + .02 + f * rng.uniform(.02, .22)], [np.cos(a), np.sin(a), rng.normal(0, .30)], [rng.normal(0, .45), rng.normal(0, .45), 1])
    for _ in range(int(11 * L)):
        a, b = rng.random(2) * 6.28
        lay([np.cos(a) * (L * .5 + rng.uniform(.06, .34)), -D * .5 + np.sin(a) * (D * .5 + rng.uniform(.06, .34)), .034], [np.cos(b), np.sin(b), rng.normal(0, .06)], [rng.normal(0, .1), rng.normal(0, .1), 1], rng.uniform(.45, 1.0))
    q = at(0, -D / 2, 0)
    ax = at.v(1, 0, 0)[:2]
    T.earth(g, rng, [(tuple(q[:2] - ax * (L / 2 - D / 2)), tuple(q[:2] + ax * (L / 2 - D / 2)), D / 2 + .02)], seed=5, fade=.55, col=np.array([.62, .57, .52]), tufts=.5)
    g.wear.pop()
    f, d = np.concatenate(fib), np.concatenate(fdir)                               # rootlets
    m = len(f)
    if m:
        T.blades(g, rng, f - d * .003, np.arctan2(d[:, 1], d[:, 0]) + rng.normal(0, .8, m), rng.uniform(.015, .055, m), rng.uniform(.0008, .0016, m), np.arccos(np.clip(d[:, 2], -1, 1)) + rng.normal(0, .5, m), rng.uniform(.2, 1.4, m), rng.choice(T.DEAD, m), 2, tint=.55, paint=.8)


# ------------------------------------------------------------------------------------------------ rope
def lash(g, rng, c, sec, u, w, turns=4, d=.012, mat="HempRope", col=(.72, .64, .52), tail=.11, tilt=0.0):
    """One unbroken rope round the outline sec (n, 2) (a section through everything it holds, in the plane of the unit vectors u and w at c): the taut line round it, wound along u x w, tucked under itself and its frayed
    tail hanging out of a knot."""
    from scipy.spatial import ConvexHull
    c, u, w = np.asarray(c, float), norm(np.asarray(u, float)), norm(np.asarray(w, float))
    ax = np.cross(u, w)
    p = np.asarray(sec, float); p = p[ConvexHull(p).vertices]
    m = p.mean(0)
    # offset by half the rope, corners rounded
    k = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    dr = np.column_stack([np.cos(k), np.sin(k)])
    h = (p @ dr.T).max(0) + d * .48                                              # support function: taut by definition
    dh = np.gradient(np.r_[h[-1], h, h[0]], k[1])[1:-1]
    q = dr * h[:, None] + np.column_stack([-dr[:, 1], dr[:, 0]]) * dh[:, None]
    l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([q, q[:1]]), axis=0), axis=1))]
    q = np.vstack([q, q[:1]])
    N_ = 26
    t = np.linspace(0, turns, N_ * turns + 1); f = (t % 1) * l[-1]
    P = np.column_stack([np.interp(f, l, q[:, 0]), np.interp(f, l, q[:, 1])])
    off = (t - turns / 2) * d * 1.02 + rng.normal(0, .0005, len(t)) + tilt * (P[:, 0] - m[0])
    Q = c + u * P[:, :1] + w * P[:, 1:] + ax * off[:, None]
    cc = np.asarray(col, float) * rng.uniform(.9, 1.06)
    st.rope(g, Q, d, mat, 7, cc)
    # the knot: a round turn across the lashing, then the tail
    i = int(N_ * (turns - 1) + N_ * .25)
    b = Q[i]; n_ = norm(b - c - ax * ((b - c) @ ax))
    a = np.linspace(0, 6.283 * 1.6, 20)
    wd = turns * d * .55
    tg = np.cross(ax, n_)
    kn = b - ax * ((b - c) @ ax) + ax * (np.cos(a) * wd)[:, None] + n_ * (d * .55 + np.sin(a) * d * .75)[:, None] + tg * (a * d * .10)[:, None]
    st.rope(g, kn, d * .95, mat, 6, cc)
    if tail:
        e = kn[-1]
        dn = norm(n_ * .35 + tg * rng.normal(0, .3) + np.array([0, 0, -1.0]))
        T0 = np.array([e, e + n_ * d * .7 + dn * tail * .35, e + n_ * d * .6 + dn * tail * .8])
        st.rope(g, T0, d * .92, mat, 6, cc)
        for _ in range(6):                                                    # frayed
            v = norm(dn + rng.normal(0, .28, 3))
            st.rope(g, np.array([T0[-1] - dn * d * .4, T0[-1] + v * d * 1.2, T0[-1] + v * d * 2.6 + [0, 0, -d * .4]]), d * .26, mat, 4, cc)
    return Q


def circle(r, c=(0, 0), n=20, e=1.0):
    k = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.column_stack([c[0] + np.cos(k) * r, c[1] + np.sin(k) * r * e])


def xlash(g, rng, c, a, b, ra, rb, n=3, d=.012, mat="HempRope", col=(.72, .64, .52)):
    """Two crossing round poles at c (directions a and b, radii ra and rb): a cross of diagonal turns over both, taut, the second one knotted."""
    a, b = norm(np.asarray(a, float)), norm(np.asarray(b, float))
    k = norm(np.cross(a, b))                                                      # through both poles
    for sg in (1, -1):
        e = norm(a + b * sg)                                                       # the plane of one loop: k and the diagonal
        ca, cb = abs(e @ a), abs(e @ b)
        # a cylinder cut at a slant is an ellipse, longer by 1 / sin
        wa, wb = ra / max(np.sqrt(1 - ca ** 2), .3), rb / max(np.sqrt(1 - cb ** 2), .3)
        t = np.linspace(0, 6.283, 24, endpoint=False)
        sec = np.vstack([np.column_stack([np.cos(t) * wa, np.sin(t) * ra]), np.column_stack([np.cos(t) * wb, np.sin(t) * rb])])
        lash(g, rng, c, sec + [0, 0], e, k, n, d, mat, col, tail=.10 if sg < 0 else 0)


def around(V, z, h=.035, extra=None):
    """the outline (x, y) at height z of what has the vertices V, for lash()"""
    q = V[np.abs(V[:, 2] - z) < h][:, :2]
    return q if extra is None else np.vstack([q] + list(extra))


# ------------------------------------------------------------------------------------------------ birch bark under the sods
def bark(g, rng, E, out):
    """Separate sheets of bark, each lapped over the last: torn ends that curl, no two the same length out."""
    E, out = np.asarray(E, float), norm(np.asarray(out, float))
    l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))]
    f = lambda q, a: np.stack([np.interp(q, l, a[:, k]) for k in range(a.shape[1])], 1)  # noqa: E731
    s, k = 0.0, 0
    tl = st.tile("BirchBark")
    while s < l[-1] - .12:
        w = rng.uniform(.20, .55)
        if rng.random() < .82:
            u = np.linspace(0, 1, 15); q = s + u * min(w, l[-1] - s)
            e, o = f(q, E), norm(f(q, out))
            sd = rng.random() * 60
            L_ = rng.uniform(.012, .075) * (1 + .9 * rng.normal(0, .35) * (u - .5))
            n1 = NZ(np.stack([q * 7, 0 * q + sd, 0 * q], -1), 1.0, 2); n2 = NZ(np.stack([q * 45, 0 * q + sd, 0 * q + 3], -1), 1.0, 2)
            L_ = np.clip(L_ * (1 + .55 * n1) + .006 * n2, .004, .10)
            v = np.linspace(0, 1, 9)
            y = -.10 + (L_[:, None] + .10) * v
            c = rng.uniform(-.9, 1.5)                                               # curls up or hangs
            y0 = np.clip(y, 0, None)
            z = c * y0 ** 2 * 7 - .10 * y0 + .012 * (NZ(np.stack([q * 5, 0 * q + sd, 0 * q + 9], -1), 1.0, 1))[:, None] * v
            z = z + (.018 * rng.random() * np.abs(2 * u - 1) ** 6)[:, None] * smooth(y, -.02, .03) + .0022 * (k % 3) - .004
            P = np.concatenate([e[:, None, :2] + o[:, None] * y[..., None], (e[:, 2][:, None] + z)[..., None]], -1)
            uv = np.stack(np.broadcast_arrays(y / tl + rng.random(), q[:, None] / tl), -1)
            t = np.array(st.wood_tint(rng, .50, .85))
            cc = np.clip(t * (1 - .30 * v[None, :, None] ** 6) * (1 + .0 * P), 0, 1)
            _sheet(g, "BirchBark", P, uv, cc, out=(0, 0, 1)); _sheet(g, "BirchBark", P - [0, 0, .0022], uv, cc * [.95, .74, .55], out=(0, 0, -1))
            i = slice(None)
            _sheet(g, "BirchBark", np.stack([P[i, -1], P[i, -1] - [0, 0, .0022]], 1), np.stack([uv[i, -1], uv[i, -1] + [.002, 0]], 1), cc.mean((0, 1)) * [.95, .74, .55], out=np.concatenate([np.repeat(o[:, None], 2, 1), np.zeros((15, 2, 1))], -1))
        s += w * rng.uniform(.70, .95) + (rng.random() < .25) * rng.uniform(.05, .35); k += 1


# ------------------------------------------------------------------------------------------------ putting the parts in place of the old ones
_F = [None, .80]


def fork(rng, old=None):
    """a copy of the stream for a repaired part, while `old` (what stood there) uses up the building's own stream: so everything built after it stays as it was"""
    import copy
    own = copy.deepcopy(rng)
    if old:
        old(Geo())
    return own


def swap(old, new, pos=1):
    """new in place of old, the building's random stream moving on as if nothing had changed. pos: where rng stands among the arguments"""
    def f(g, *a, **k):
        a = list(a)
        i = pos - 1
        own = fork(a[i], lambda q: old(q, *a, **k))
        a[i] = own
        return new(g, *a, **k)
    f.old, f.new = old, new
    return f


def install(dark=.80):
    """puts the repaired parts into the kit's modules (once)"""
    import borrow as BO
    import fish as FI
    import props as R
    if getattr(T, "mended", False):
        return
    T.mended = True
    X.core.__defaults__ = tuple(SOD if d == "ST_TurfOld" else d for d in X.core.__defaults__)

    ss = T.sod_sheet

    def sod_sheet(*a, **k):
        r = ss(*a, **k)
        _F[0] = r[2]
        return r
    T.sod_sheet = sod_sheet
    T.klambra = swap(T.klambra, klambra, 4)
    T.sod_edge = swap(T.sod_edge, lambda *a, **k: sod_edge(*a, **{"F": _F[0], "dark": dark, **k}), 1)
    R.peat_stack = swap(R.peat_stack, peat_stack, 2)
    FI.rail = swap(FI.rail, cod_rail, 1)
    BO.cod_rail = swap(BO.cod_rail, cod_rail, 1)
    FI.cod = cod


# ------------------------------------------------------------------------------------------------ for the big roofs, the benches
def sward_mat(g, rng, S, F, per=650, wide=1.0, L=1.0, **k):
    """The felt of last year's grass a sod roof lives in: broad blades lying in tufts, combed down the slope, green ones among them. One face each, so that sixty metres of roof can have it."""
    ar = np.linalg.norm(np.cross(S[1:, 1:] - S[:-1, :-1], S[:-1, 1:] - S[1:, :-1]), axis=-1).sum() / 2
    p, N, _ = T.scatter(rng, S, int(ar * per))
    p = T.clumped(rng, p, r=.045, share=.75, k=14)
    n = len(p)
    sl, sa = np.hypot(N[:, 0], N[:, 1]), np.arctan2(N[:, 1], N[:, 0])
    a = 3.0 * NZ(p * .55 + 70, 1.0, 2)
    vx = sl * 1.5 * np.cos(sa) + .45 * np.cos(a) + rng.normal(0, .40, n); vy = sl * 1.5 * np.sin(sa) + .45 * np.sin(a) + rng.normal(0, .40, n)
    az = np.arctan2(vy, vx)
    lim = np.pi / 2 + np.arctan(sl / np.maximum(N[:, 2], .2)) * np.cos(az - sa)
    gr, tl = F.green(p), F.tall(p)
    dd = rng.random(n) > .18 + .62 * gr
    T.blades(g, rng, p - N * .004, az, L * rng.gamma(10, .0185, n) * (.75 + .5 * tl), rng.uniform(.0060, .0105, n) * wide, lim - rng.uniform(.06, .75, n), rng.uniform(-.1, .45, n), np.where(dd, rng.choice(T.DEAD, n), rng.choice(T.GREEN + T.OLIVE, n)), 1,
             tint=np.clip(.60 + .28 * gr + rng.normal(0, .15, n), 0, 1), ao0=.62, paint=.96, **{**({"lie": N} if k.get("lie") else {})})


def fleece(g, rng, at, l=1.0, w=.62, drop=.34):
    """A sheepskin over a bench: neck, four leg flaps, hanging over the front edge, its wool in curved locks. at: middle of the seat, y towards the room."""
    n, m = 46, 44
    U, V = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, m), indexing="ij")
    r = np.maximum(np.abs(U), np.abs(V)); a = np.arctan2(V, U)
    rr = np.hypot(U, V)
    sd = rng.random() * 40
    # outline: a hide lying across the bench, legs at the corners, neck and tail at the ends
    f = .80 + .24 * np.exp(-((np.abs(np.abs(a) - np.pi / 2) - .82) / .20) ** 2) + .14 * np.exp(-(a / .25) ** 2) + .06 * NZ(np.stack([np.cos(a) * 1.6, np.sin(a) * 1.6, 0 * a + sd], -1), 1.0, 2) + .03 * NZ(np.stack([np.cos(a) * 9, np.sin(a) * 9, 0 * a + sd], -1), 1.0, 2)
    k = np.where(rr > 0, r / np.maximum(rr, 1e-6), 1) * f
    x, s = U * k * l / 2, V * k * (w + drop) / 2 + drop * .42
    e = w * .33                                                                       # the bench's front edge
    c = .035                                                                          # it bends round the edge
    t = np.clip((s - e) / c, 0, np.pi / 2)
    y = np.where(s < e, s, e + c * np.sin(t)); z = np.where(s < e, 0, -c * (1 - np.cos(t))) - np.maximum(s - e - c * np.pi / 2, 0)
    hang = smooth(-z, .02, .22)
    y = y + hang * (.030 * np.sin(x * 15 + sd) + .012 * NZ(np.stack([x * 6, z * 5, 0 * x], -1), 1.0, 2)) + .012
    z = z + .012 + .010 * NZ(np.stack([x * 6, s * 6, 0 * x + sd], -1), 1.0, 2)
    P = at.o + np.stack([x, y, z], -1) @ at.M.T
    N = norm(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)))
    if (N * at.v(0, .5, 1)).sum() < 0:
        N = -N
    brown = smooth(NZ(np.stack([x * 2.2, s * 2.2, 0 * x + sd], -1), 1.0, 2), .10, .45)[..., None]
    col = np.array([1.0, .93, .80]) * (1 - .45 * brown) * np.where(brown > .3, [1, .88, .72], [1, 1, 1])
    tl = st.tile("HB_Fleece")
    uv = np.stack([x, s], -1) / tl
    _sheet(g, "HB_Fleece", P + N * .006, uv, col * .62, out=N); _sheet(g, "HB_Fleece", P, uv, col * .5, out=-N)
    q = 5200                                                                          # the locks
    i, j = rng.random(q) * (n - 1), rng.random(q) * (m - 1)
    p = T.bilerp(P, i, j); nn = norm(T.bilerp(N, i, j)); cc = T.bilerp(col, i, j)
    dn = np.array([0, 0, -1.0]) + nn * nn[:, 2:]
    h = norm(np.column_stack([rng.normal(size=(q, 3))]) * .75 + dn * 1.0 + at.v(1, 0, 0) * .3)
    h = norm(h - nn * (h * nn).sum(1, keepdims=True))
    L = rng.uniform(.020, .042, q)[:, None]
    sv = np.cross(nn, h)
    cur = rng.normal(0, .35, (q, 1))
    C = np.stack([p, p + nn * L * .42 + h * L * .22, p + nn * L * .50 + h * L * .72 + sv * L * cur * .4, p + nn * L * .22 + h * L * 1.15 + sv * L * cur], 1)
    R_ = np.array([.0052, .0058, .0042, .0006]) * rng.uniform(.8, 1.3, (q, 1))
    D = norm(np.gradient(C, axis=1)); A = norm(np.cross(D, sv[:, None] + 1e-3)); B_ = np.cross(D, A)
    an = np.arange(5) * 2 * np.pi / 5
    ring = C[:, :, None] + (A[:, :, None] * np.cos(an)[None, None, :, None] + B_[:, :, None] * np.sin(an)[None, None, :, None]) * R_[:, :, None, None]
    nr = norm(ring - C[:, :, None]) * .55 + nn[:, None, None] * .45
    a_ = np.arange(5); b_ = (a_ + 1) % 5
    F_ = np.concatenate([np.concatenate([np.stack([a_ + 5 * r_, b_ + 5 * r_, b_ + 5 * r_ + 5], 1), np.stack([a_ + 5 * r_, b_ + 5 * r_ + 5, a_ + 5 * r_ + 5], 1)]) for r_ in range(3)])
    f0 = np.cross(ring[0].reshape(-1, 3)[F_[0, 1]] - ring[0].reshape(-1, 3)[F_[0, 0]], ring[0].reshape(-1, 3)[F_[0, 2]] - ring[0].reshape(-1, 3)[F_[0, 0]])
    if f0 @ (ring[0].reshape(-1, 3)[F_[0]].mean(0) - C[0, :2].mean(0)) < 0:
        F_ = F_[:, ::-1]
    T_ = (F_[None] + np.arange(q)[:, None, None] * 20).reshape(-1, 3)
    o = rng.random((q, 1, 1, 2))
    uvl = np.stack(np.broadcast_arrays(an[None, None] * .005, (np.arange(4) * .012)[None, :, None]), -1) / tl + o
    sh = np.array([.60, .80, 1.0, 1.06])[None, :, None, None]
    g.add("HB_Fleece", ring.reshape(-1, 3), T_, uvl.reshape(-1, 2), np.clip(np.broadcast_to(cc[:, None, None] * sh * rng.uniform(.82, 1.05, (q, 1, 1, 1)), ring.shape), 0, 1).reshape(-1, 3), norm(nr).reshape(-1, 3))

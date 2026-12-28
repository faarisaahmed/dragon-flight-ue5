"""Standing birds rebuilt from museum scans. For each: PREP (clean, cut the plinth off, pose, scale), retopo.py, PAINT (living colours, barbs, eyes, loose feathers).

    python3 scanbirds.py prep <name>...        -> _cache/birds/<name>_hi.npz, and the retopo command
    python3 scanbirds.py paint <name>...       -> _cache/birds/<name>.npz + textures (then ship.py static <name>)
    python3 scanbirds.py look <name> <out.jpg> az el x y z size [...]    quick picture of the cleaned scan, centimetre rules
"""
import subprocess
import sys

import numba as nb
from scipy.spatial import cKDTree

from scanbake import *  # noqa: F403
from scanbake import Bake, Flow, Parts, fix_winding, join, lic, lin, lum, mix, noise, smooth, srgb, unit
from scanlib import *  # noqa: F403
from scanlib import ROOT, W, Scan, cv2, euler, np, os, views

PREP, PAINT, OPT = {}, {}, {}
CM = 0.01
con = lambda n=96, base=0.3, rnd=2.4, peak=1.0: peak * np.clip(np.linspace(0, 1, n) / base, 0, 1) ** 0.7 * np.clip(1 - np.clip((np.linspace(0, 1, n) - 0.35) / 0.65, 0, 1) ** rnd, 0, 1) ** 0.55  # noqa: E731


def reg(d, name, **k):
    def f(g):
        d[name] = g
        if k:
            OPT[name] = k
        return g
    return f


def loft(st, n=40, m=28):
    """A closed plug through ellipses (x, y, z, half width y, half depth along the normal) to fill what the plinth hid. -> V, F"""
    st = np.asarray(st, float)
    t = np.linspace(0, 1, n)
    k = np.linspace(0, 1, len(st))
    q = np.stack([np.interp(t, k, st[:, i]) for i in range(5)], 1)
    c = q[:, :3]
    d = unit(np.gradient(c, axis=0))
    s = np.array([0, 1.0, 0])
    u = unit(np.cross(d, s))
    a = np.linspace(0, 2 * np.pi, m, endpoint=False)
    V = c[:, None] + s * (np.cos(a)[None] * q[:, 3:4])[..., None] + u[:, None] * (np.sin(a)[None] * q[:, 4:5])[..., None]
    i = np.arange(n * m).reshape(n, m)
    j = np.roll(i, -1, 1)
    F = np.concatenate([np.stack([i[:-1], j[:-1], j[1:]], -1).reshape(-1, 3), np.stack([i[:-1], j[1:], i[1:]], -1).reshape(-1, 3)])
    V = V.reshape(-1, 3)
    F = np.concatenate([F, np.stack([i[0], np.roll(i[0], 1), np.full(m, i[0, 0])], 1), np.stack([i[-1], j[-1], np.full(m, i[-1, 0])], 1)])
    return V, fix_winding(V, unit(V - np.repeat(c, m, 0)), F)


def colour(s):
    """Per-vertex scan colour."""
    c = np.zeros((len(s.V), 3), np.float32)
    for i, im in enumerate(s.ims):
        m = s.im == i
        c[s.F[m].ravel()] = tex(im, s.uv[m].reshape(-1, 2))  # noqa: F405
    return c


def hard(fn, size=2048):
    """Feet, straps and other parts painted by code (parts.py) as their own small texture. fn(paint, shelf) -> npz arrays + canvas"""
    import avian as A
    cv, mb = A.Canvas(size), A.Mesh(size)
    fn(A.Paint(mb, cv, 0), A.Shelf(4, 4, size - 8, size - 8))
    v, n, uv, f = (np.concatenate(x) for x in (mb.v, mb.n, mb.uv, mb.f))
    uv = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
    return v.astype(float), n.astype(float), uv, fix_winding(v, n, f), cv


def palette(c, w=None, k=22, seed=1):
    r = np.random.default_rng(seed)
    x = c[r.choice(len(c), 6000, p=None if w is None else w / w.sum())].astype(np.float32)
    _, _, cen = cv2.kmeans(x, k, None, (3, 60, 1e-4), 3, cv2.KMEANS_PP_CENTERS)
    return cen[np.argsort(cen.sum(1))]


def scatter(b, n, w, seed=4, gap=None):
    """n texels chosen with weight w (per texel), not closer than gap: places for loose feathers."""
    r = np.random.default_rng(seed)
    i = r.choice(len(b.P), min(n * 6, len(b.P)), replace=False, p=w / w.sum())
    if gap is not None:
        g = np.broadcast_to(gap(b.P[i]) if callable(gap) else gap, (len(i),))
        t = cKDTree(b.P[i])  # noqa: F405
        dead = np.zeros(len(i), bool)
        for q in range(len(i)):
            if not dead[q]:
                nb_ = np.array(t.query_ball_point(b.P[i[q]], g[q]))
                dead[nb_[nb_ > q]] = True
        i = i[~dead]
    return i[:n]


def level(s):
    """Stand the scan upright by the flat underside of its plinth."""
    a, b, c = (s.V[s.F[:, i]] for i in range(3))
    n = np.cross(b - a, c - a)
    ar = np.linalg.norm(n, axis=1)
    m = n[:, 2] < -0.85 * ar
    lo = (a[:, 2] < np.percentile(s.V[:, 2], 25)) & m
    d = unit(n[lo].sum(0))
    d = unit(n[lo & (n @ d > 0.985 * ar)].sum(0))
    v = np.cross(d, [0, 0, -1.0])
    k = -d[2]
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    s.V = s.V @ (np.eye(3) + K + K @ K / (1 + k)).T
    return s


def turnabout(P, piv, axis, deg, w):
    """Rotate points about a pivot (m) by deg * w: necks, heads, whole bodies over their legs."""
    k = np.asarray(axis, float) / np.linalg.norm(axis)
    a = np.radians(deg) * np.asarray(w)
    q = P - piv
    c, s_ = np.cos(a)[:, None], np.sin(a)[:, None]
    return piv + q * c + np.cross(k, q) * s_ + k * (q @ k)[:, None] * (1 - c)


def eye_at(V, x, z, side, r=0.55, N=None):
    """The scan's surface at side-view (x, z) cm: point (cm) and the outward direction of the head around it."""
    P = V / CM
    m = (abs(P[:, 0] - x) < 0.16) & (abs(P[:, 2] - z) < 0.16)
    y = P[m, 1].max() if side > 0 else P[m, 1].min()
    c = np.array([x, y, z])
    k = (np.linalg.norm(P - c, axis=1) < r * 2.6) & (np.linalg.norm(P - c, axis=1) > r * 1.0)
    q = P[k] - P[k].mean(0)
    n = np.linalg.svd(q, full_matrices=False)[2][2]
    n = n * np.sign(n[1] * side)
    rim = P[k][np.linalg.norm(P[k] - c, axis=1) < r * 1.6]
    c = c + n * max(0.0, ((rim - c) @ n).mean())                      # the dark glass scans as a pit: come back out to the lids
    return c, n


def webbed_feet(pt, sh, ankles, size, col, claw=(0.05, 0.05, 0.05), webcol=None, r=0.0026, tilt=0.0, out=12, up=None, hind=0.28, rough=0.45, spread=(-27, 0, 27), lift=0.0, clawlen=0.0075, count=16, leg_to=None, flat=1.25):
    """Tarsus, three toes with webs, a small hind toe. ankles: [(left xyz), (right xyz)] cm where the leg leaves the feathers; the foot lands at leg_to (cm) or straight below."""
    import parts as B
    leg_r, toe_r, web_r, cl_r = sh.put(420, 260), sh.put(420, 220), sh.put(420, 420), sh.put(150, 90)
    fb = B.fbm

    def skin(c):
        c = np.asarray(c, float)

        def f(u, v, p):
            n = fb(u * 6, v * 4, 77)
            return c * (0.82 + 0.36 * n)[..., None]
        return f
    webcol = np.asarray(col) * 0.88 if webcol is None else webcol
    for i, a in enumerate(ankles):
        sg = 1 if i == 0 else -1
        a = np.asarray(a, float)
        g = np.asarray(leg_to[i] if leg_to is not None else (a[0] + 0.4, a[1], 0.0), float)
        ank = g + [0, 0, r / CM * 1.35]
        mid = (a + ank) / 2 + [-0.12, 0, 0]
        B.leg(pt, leg_r, np.array([a, mid, ank + [-0.05, 0, 0.35], ank]) * CM, r * 1.05, r * 1.15, skin(col), count=count, flat=flat, rough=rough)
        tips, lines = [], []
        for j, (an, L) in enumerate(zip(spread, (0.86, 1.0, 0.90) if sg > 0 else (0.90, 1.0, 0.86))):
            th = np.radians(an + out * sg)
            d = np.array([np.cos(th), np.sin(th), 0])
            f = np.linspace(0, 1, 6)
            z = r / CM * np.array([1.25, 1.30, 0.92, 0.80, 0.66, 0.52]) + lift * f
            pts = g * [1, 1, 0] + d * (f * L * size / CM)[:, None] + np.stack([0 * z, 0 * z, z + g[2]], 1)
            B.toe(pt, toe_r, pts * CM, r * 0.98, r * 0.55, skin(col), joints=(2, 3, 4)[j], count=16, rough=rough)
            B.claw(pt, cl_r, pts[-1] * CM - d * 0.001, d + np.array([0, 0, 0.25]), np.array([0, 0, -1.0]), clawlen, r * 0.55, claw, curl=0.9)
            lines.append(pts * CM)
        for p_, q_ in ((0, 1), (1, 2)):
            B.web(pt, web_r, lines[p_] - [0, 0, r * 0.35], lines[q_] - [0, 0, r * 0.35], skin(webcol), sag=0.30, thick=0.0004, rough=rough)
        if hind:
            th = np.radians(180 - 25 * sg)
            d = np.array([np.cos(th), np.sin(th), 0])
            f = np.linspace(0, 1, 4)
            pts = ank + [0, 0, 0.15] + d * (f * hind * size / CM)[:, None] + np.stack([0 * f, 0 * f, -f * r / CM * 0.9], 1)
            B.toe(pt, toe_r, pts * CM, r * 0.6, r * 0.4, skin(col), joints=1, count=8, n=10, m=9, rough=rough)
            B.claw(pt, cl_r, pts[-1] * CM, d, np.array([0, 0, -1.0]), clawlen * 0.6, r * 0.38, claw, curl=0.9)


CONTOUR = [dict(wl=con(peak=0.17), wr=con(peak=0.16), barbs=74, slope=1.9, tsep=0.55, ragged=0.30, down=0.25, splits=0.12, mott=0.08, shaft=0.002), dict(wl=con(peak=0.11, rnd=1.6), wr=con(peak=0.11, rnd=1.6), barbs=80, slope=2.1, tsep=0.4, ragged=0.35, down=0.25, splits=0.15, mott=0.08, shaft=0.002),
           dict(wl=con(peak=0.15), wr=con(peak=0.17), barbs=70, slope=1.8, tsep=0.5, ragged=0.35, down=0.3, splits=0.2, mott=0.08, shaft=0.002)]


def retopo_cmd(n):
    o = OPT.get(n, {})
    a = [os.path.join(W, n + "_hi.npz"), os.path.join(W, n + "_lo.npz"), str(o.get("tris", 60000))]
    for k, v in o.items():
        if k not in ("tris", "pose", "of"):
            a += ["--" + k, str(v)]
    return ["python3", os.path.join(ROOT, "Tools", "Photoreal", "bl.py"), "--cpu", os.path.join(ROOT, "Tools", "Photoreal", "birds", "retopo.py"), "--"] + a


# ================================================================================================================ gyrfalcon
@reg(PREP, "gyr_perched", tris=70000)
def gyr_prep():
    s = Scan.load("gyr").turn((0, 0, -45))
    x, y, z = s.V.T
    legs = (z < 9.262) & (x > 10.60) & (((y - 9.775) ** 2 + (x - 10.70) ** 2 < 0.07 ** 2) | ((y - 9.97) ** 2 + (x - 10.70) ** 2 < 0.07 ** 2))
    front = np.interp(z, [8.38, 8.6, 9.0, 9.1, 9.20, 9.27], [10.43, 10.45, 10.50, 10.56, 10.62, 10.70])
    c = colour(s)
    sat = (c.max(1) - c.min(1)) / np.maximum(c.max(1), 1e-3)
    s.cut(legs | ((z < 9.27) & (x > front)) | (z < 8.405) | ((z < 9.0) & ((y < 9.735) | (y > 10.20))) | ((z < 9.27) & (x > 10.45) & (sat > 0.42))).largest(1)
    k = 0.272
    s.V = (s.V - [10.665, 9.8725, 9.165]) * k
    t = np.array([10.55, -2.95, 30.0]) * CM                          # the mount's bill has lost its hook: draw it out again
    d = np.linalg.norm((s.V - t) * [1, 1, 0.8], axis=1) / (1.15 * CM)
    m = np.clip(1 - d, 0, 1) ** 1.6
    s.V = s.V + np.stack([-0.10 * m, 0 * m, -0.62 * m], 1) * CM - np.stack([0 * m, (s.V[:, 1] - t[1]) * m * 0.55, 0 * m], 1)
    return s


# ------------------------------------------------------------------------------------------------------------ painting, shared
def start(name, lines, size=4096, count=4_000_000, sharp=0.75, power=3.0):
    s = PREP[name]()
    cl = s.cloud(count)
    b = Bake(os.path.join(W, name + "_lo.npz"), size).take(cl, sharp=sharp)
    b.Q = s.cq[b.I]
    del cl
    b.L = lin(b.C)
    b.flow = Flow(lines, power)
    b.F = b.flow(b.P, b.N)
    b.X = np.cross(b.N, b.F)
    b.name = name
    return b


def barbs(b, cell=0.00032, length=0.007, spread=0.38, chev=0.006, seed=3):
    """Barb relief -1..1: fine combed lines that part either way from the shafts, as contour feathers do."""
    side = smooth(0.42, 0.58, noise(b.P, chev, seed + 9, 2))[:, None] * 2 - 1
    d = unit(b.F + b.X * side * spread).astype(np.float32)
    a, c = lic(b.P, d, cell, length, seed), lic(b.P, d, cell * 2.6, length * 1.8, seed + 1)
    return np.clip((a * 0.6 + c * 0.6 - 0.6) * 2.4, -1, 1)


def ball(P, c, r0, r1):
    """1 inside r0 cm of c (cm), 0 beyond r1."""
    return smooth(r1 * CM, r0 * CM, np.linalg.norm(P - np.asarray(c) * CM, axis=1))


def near(P, pts, r0, r1, scale=(1, 1, 1)):
    """1 within r0 cm of a polyline (cm), 0 beyond r1."""
    pts = np.asarray(pts, float) * CM
    k = np.asarray(scale, float)
    d = np.full(len(P), 9.0, np.float32)
    for a, e in zip(pts[:-1], pts[1:]):
        ab = (e - a) * k
        t = np.clip(((P - a) * k @ ab) / (ab @ ab), 0, 1)
        d = np.minimum(d, np.linalg.norm((P - a) * k - t[:, None] * ab, axis=1))
    return smooth(r1 * CM, r0 * CM, d)


def flatten_light(b, L, mm=25, amount=0.6, floor=0.35):
    """Take out part of the shade the scan's own light left in the hollows."""
    g = b.blur(L, mm)
    ref = np.median(g)
    return L * np.clip(ref / np.maximum(g, 1e-4), floor, 1.6) ** amount


def living(b, v, white, gamma, keep, tint):
    """Scan tones back to a clean bird: v = brightness against the plumage's white; keep: how much of the scan's own hue stays."""
    h = b.L / np.maximum(lum(b.L), 1e-4)[:, None]
    h = 1 + (h - 1) * keep
    return (white * np.clip(v, 0, 1.08) ** gamma)[:, None] * h * np.asarray(tint, np.float32)


def eye_pair(pt, sh, c, axis, r, iris, pupil, rim, skin, opens=(58, 42, 46), tilt=0.0, reach=1.25, sink=0.45, rimw=0.0004, rim_share=0.14, limbus=0.95):
    """c, axis: lists of (left, right) places on the eye's surface (cm) and outward directions."""
    import avian as A
    er, lr = sh.put(256, 256), sh.put(512, 128)
    for ci, ax, sg in zip(c, axis, (1, -1)):
        ax = unit(np.asarray(ax, float))
        o = np.asarray(ci) * CM - ax * r * CM * 0.96
        A.eye(pt, o, ax, r * CM, er, iris, pupil=pupil, limbus=limbus)
        A.lids(pt, o, ax, r * CM, lr, rim, skin, *opens, tilt=tilt * sg, reach=reach, sink=sink, rimw=rimw, rim_share=rim_share)


def ship(b, name, plum, rgb, rough, height, fe=None, hd=None, ao=None, hard_mat="feet", drop=None, metal=None, bump=1.0):
    """Write textures and join body, loose feathers and hard parts."""
    base = os.path.join(W, name)
    L = lin(rgb)
    rgb = srgb(np.clip(L, 0.022, 0.83))
    b.write(base, rgb, np.clip(rough, 0.05, 1), height, ao=ao, metal=metal, bump=bump)
    f = b.f if drop is None else b.f[~drop[b.f].any(1)]
    pieces = [(b.v, b.n, b.uv, f, plum + "_plumage", base)]
    if fe is not None and fe.v:
        fe.write(base + "_feathers")
        v, n, uv, ff = fe.mesh()
        pieces.append((v, n, uv, fix_winding(v, n, ff), plum + "_feathers", base + "_feathers"))
    if hd is not None:
        v, n, uv, ff, cv = hd
        cv.save(base + "_parts")
        pieces.append((v, n, uv, ff, plum + "_parts", base + "_parts"))
    join(base + ".npz", pieces)


def loose(b, rgb, w, n, L, asp=0.36, lift=(0.10, 0.35), gap=None, seed=4, palette_k=22, shape=None, fe=None, wob=0.16, shapes=CONTOUR, nv=3, fluff=0.8):
    """n loose contour feathers. w: weight per texel, L(P): length in m."""
    fe = fe or Parts(seed)
    r = np.random.default_rng(seed)
    if not fe.cells:
        fe.stamps(palette(rgb, w, palette_k), shapes, x0=4)
    i = scatter(b, n, w, seed, gap)
    P, N, F = b.P[i], b.N[i], b.F[i]
    a = r.normal(0, wob, len(i))
    S = np.cross(N, F)
    D = unit(F * np.cos(a)[:, None] + S * np.sin(a)[:, None])
    ln = np.asarray(L(P)) * r.uniform(0.7, 1.25, len(i))
    fe.cards(P.astype(float), N.astype(float), D.astype(float), ln, ln * asp * r.uniform(0.8, 1.2, len(i)), rgb[i], r.uniform(*lift, len(i)), shape=r.integers(0, len(shapes), len(i)) if shape is None else shape, nv=nv, fluff=fluff)
    return fe


@nb.njit(cache=True, parallel=True)  # noqa: F405
def _tile(P, I, R, F, X, L, W, tip, o_i, o_t, o_s, o_e):
    for q in nb.prange(len(P)):  # noqa: F405
        best = -1.0
        for j in I[q]:
            dx, dy, dz = P[q, 0] - R[j, 0], P[q, 1] - R[j, 1], P[q, 2] - R[j, 2]
            t = (dx * F[j, 0] + dy * F[j, 1] + dz * F[j, 2]) / L[j]
            if t < 0 or t >= 1 or t <= best:
                continue
            s = (dx * X[j, 0] + dy * X[j, 1] + dz * X[j, 2]) / (0.5 * W[j])
            u = max(0.0, (t - tip) / (1 - tip))
            w = np.sqrt(max(0.0, 1 - u * u)) * min(1.0, 0.45 + 1.6 * t)
            if abs(s) >= w:
                continue
            best = t
            o_i[q], o_t[q], o_s[q], o_e[q] = j, t, s, (1 - abs(s) / w) * w


def tiles(b, L, asp=0.62, tip=0.55, gap=0.36, k=26, seed=5, mask=None, jit=0.10):
    """Lay contour feathers over the surface like roof tiles. L(P): length (m). -> per texel: feather index (-1 none), place along (0..1) and across (-1..1), distance to its edge."""
    m = np.ones(len(b.P), bool) if mask is None else mask
    r = np.random.default_rng(seed)
    sub = np.nonzero(m)[0]
    ln = L(b.P[sub[:: max(1, len(sub) // 20000)]])
    n = int((m.sum() * b.px ** 2) / np.mean((ln * gap) ** 2) * 1.3)
    w = np.zeros(len(b.P))
    w[sub] = 1 / np.maximum(L(b.P[sub]), 1e-4) ** 2
    i = scatter(b, n, w, seed, lambda p: L(p) * gap)
    R, N = b.P[i].astype(np.float32), b.N[i]
    a = r.normal(0, jit, len(i))[:, None]
    F = unit(b.F[i] * np.cos(a) + b.X[i] * np.sin(a)).astype(np.float32)
    X = np.cross(N, F).astype(np.float32)
    ll = (L(R) * r.uniform(0.88, 1.12, len(i))).astype(np.float32)
    R = R - F * (ll * 0.5)[:, None]                                    # roots: the drawn half lies behind the point
    tr = cKDTree(R + F * (ll * 0.55)[:, None])  # noqa: F405
    n = len(b.P)
    oi, ot, os_, oe = np.full(n, -1, np.int32), np.full(n, 0.5, np.float32), np.zeros(n, np.float32), np.zeros(n, np.float32)
    for s in range(0, len(sub), 1_500_000):
        e = sub[s:s + 1_500_000]
        _, I = tr.query(b.P[e], k=k, workers=-1)
        a_, b_, c_, d_ = oi[e], ot[e], os_[e], oe[e]
        _tile(b.P[e].astype(np.float32), I, R, F, X, ll, ll * asp, tip, a_, b_, c_, d_)
        oi[e], ot[e], os_[e], oe[e] = a_, b_, c_, d_
    print(f"[tiles] {len(i)} feathers, {np.mean(oi[sub] >= 0):.2f} covered", flush=True)
    return dict(i=oi, t=ot, s=os_, e=oe, F=F, X=X, R=R, N=N, L=ll)


def vane(b, T, cell=0.00028, length=0.006, spread=0.55, seed=3):
    """Barbs that leave each tile's own shaft. -> (barbs -1..1, step height mm-ish 0..1, shaft 0..1, shade under the overlaps 0..1)"""
    j = np.maximum(T["i"], 0)
    on = T["i"] >= 0
    F = np.where(on[:, None], T["F"][j], b.F)
    X = np.cross(b.N, F)
    d = unit(F + X * (np.tanh(T["s"] * 6) * spread * on)[:, None]).astype(np.float32)
    a, c = lic(b.P, d, cell, length, seed), lic(b.P, d, cell * 2.6, length * 1.7, seed + 1)
    h = np.clip((a * 0.6 + c * 0.6 - 0.6) * 2.4, -1, 1)
    step = np.where(on, T["t"] * smooth(0.0, 0.10, T["e"]), 0.0).astype(np.float32)
    shaft = np.exp(-(T["s"] / 0.045) ** 2) * smooth(0.98, 0.7, T["t"]) * on
    lo = b.blur(step, 1.6)
    return h, step, shaft, np.clip((lo - step) * 1.6, 0, 1)


def evenlight(b, L, k, mm=22, amount=0.55, lo=0.4, hi=1.7):
    """flatten_light inside one colour class (k = share of each texel that belongs to it), so dark and white plumage do not bleed into each other."""
    g = b.blur(L * k, mm) / np.maximum(b.blur(k, mm), 1e-3)
    ref = np.median(g[k > 0.7]) if (k > 0.7).any() else np.median(g)
    return L * (1 + k * (np.clip(ref / np.maximum(g, 1e-4), lo, hi) ** amount - 1)), ref


def balance(b, m, white):
    """White balance and exposure from texels m that should be plain white of that value."""
    b.L = b.L / np.median(b.L[m], 0) * white
    return b


def hue(c, keep):
    y = lum(c)[:, None]
    return y + (c - y) * keep


def flip(lines):
    return lines + [[(x, -y, z) for x, y, z in l] for l in lines if any(abs(p[1]) > 0.5 for p in l)]


def posed(name, lines):
    f = OPT[name].get("pose")
    return lines if f is None else [f(np.asarray(l, float) * CM) / CM for l in lines]


def moved(hd, fn):
    """Move the painted parts: fn(points in m) -> points."""
    v, n, uv, f, cv = hd
    e = 1e-4
    q = fn(v)
    return q, unit((fn(v + n * e) - q) / e), uv, f, cv


GYR_FLOW = [[(10, -2.6, 31.2), (6, -2.4, 32.8), (1.5, -1.5, 31), (-3.5, 0, 26), (-7, 0, 18), (-9.5, 0, 8), (-10.5, 0, -8), (-10, 0, -20)],
            [(9.5, -2.6, 29.6), (7.5, -2.4, 26.5), (8.3, -1, 21), (6.5, -1, 14), (2, -1, 5), (-3, -1, -3), (-7, -1, -12)],
            [(8.5, -4, 30.2), (4, -5, 28.5), (2, -7.5, 24), (0, -9, 17), (-4, -8, 8), (-9, -4, -4), (-12, -1, -14)],
            [(8.5, -0.5, 30.2), (4, 2.2, 28.5), (2, 5.5, 24), (0, 7.5, 17), (-4, 7, 8), (-9, 4, -4), (-12, 0, -14)],
            [(3, -2.5, 8), (1, -2.6, 3)], [(3, 2.6, 8), (1, 2.6, 3)]]


@reg(PAINT, "gyr_perched")
def gyr_paint():
    b = start("gyr_perched", GYR_FLOW, sharp=0.9)
    P = b.P / CM
    x, y, z = P.T
    L = lum(b.L)
    warm = np.clip((b.C.max(1) - b.C.min(1)) / np.maximum(b.C.max(1), 0.05), 0, 1)
    g = flatten_light(b, L, 30, 0.55)
    ref = np.percentile(g[(z > 8) & (z < 28)], 80)
    v = g / ref
    mark = smooth(0.55, 0.20, v) * smooth(0.10, 0.30, warm + 0.12)                     # the dark bars and streaks, browned with age in the mount
    c = living(b, v, 0.80, 1.35, 0.35, (1.0, 0.985, 0.94))
    c = mix(c, np.array([0.050, 0.043, 0.042]) * (0.7 + 1.6 * np.clip(v, 0, 1))[:, None], mark * 0.85)
    # front of the tail and what the rock hid: plain underside
    hid = smooth(-1.0, -3.5, z) * smooth(0.05, 0.35, (b.N[:, 0])) + ((warm > 0.45) & (z < 3.0))
    c = mix(c, np.array([0.60, 0.585, 0.55]) * (0.85 + 0.3 * noise(b.P, 0.003, 4, 3))[:, None], np.clip(hid, 0, 1))
    # bill: horn blue, cere and gape yellow. Along the bill's own axis, which looks 12 degrees to the right
    ax = np.array([np.cos(np.radians(-13)), np.sin(np.radians(-13)), 0])
    u = (P - [8.6, -2.55, 30.6]) @ ax
    n1, n2 = noise(b.P, 0.002, 21, 3), noise(b.P, 0.0005, 22, 2)
    lat = np.abs((P - [8.6, -2.55, 30.6]) @ np.array([-ax[1], ax[0], 0]))
    bill = smooth(0.30, 0.46, u + 0.10 * (n1 - 0.5) - 0.10 * lat) * (z > 29.2)
    horn = mix(np.array([0.23, 0.28, 0.335]) * np.ones((len(u), 1)), (0.018, 0.02, 0.026), smooth(1.05, 1.95, u + 0.25 * (31.0 - z) * 0.4 + 0.2 * (n1 - 0.5)))
    horn = horn * (0.72 + 0.5 * noise(b.P * [1, 1, 0.25], 0.0008, 23, 2))[:, None]
    cere = mix(horn, np.array([0.66, 0.46, 0.085]) * (0.8 + 0.4 * n1)[:, None], smooth(0.93, 0.80, u + 0.08 * (n2 - 0.5)))
    nos = ball(b.P, (9.33, -3.35, 31.42), 0.10, 0.17) + ball(b.P, (9.62, -2.12, 31.42), 0.10, 0.17)
    cere = cere * (1 - 0.93 * np.clip(nos, 0, 1))[:, None]
    c = mix(c, cere, bill)
    # bare lores: short grey bristly feathers, dark round the eye
    eyeL, eyeR = np.array([6.65, -0.12, 31.45]), np.array([5.75, -4.25, 31.28])
    er = np.minimum(np.linalg.norm(P - eyeL, axis=1), np.linalg.norm(P - eyeR, axis=1))
    c = mix(c, np.array([0.055, 0.052, 0.052]), smooth(0.86, 0.66, er + 0.12 * (n1 - 0.5)) * 0.8)
    h = barbs(b, 0.00030, 0.006)
    soft = 1 - bill
    c = c * (1 + 0.10 * h * soft)[:, None]
    rough = 0.72 - 0.05 * h - 0.10 * mark
    rough = rough * soft + bill * (0.30 + 0.25 * n2 + 0.10 * smooth(0.9, 0.8, u))
    height = 0.050 * h * soft + bill * (0.05 * n2 + 0.05 * n1)
    rgb = srgb(c)
    # loose feathers: small on the head, longer down the body
    ln = lambda p: np.interp(p[:, 2] / CM, [-20, 0, 10, 24, 28, 33], [0.030, 0.026, 0.022, 0.016, 0.009, 0.0055])  # noqa: E731
    w = soft * smooth(1.3, 2.2, er) * np.where(z < 2.5, 0.15, 1) * np.where(z > 28, 1.2, 1) * smooth(0.2, -0.6, u) * (1 - np.clip(hid, 0, 1))
    fe = loose(b, rgb, w, 1900, ln, lift=(0.02, 0.15), gap=lambda p: ln(p) * 0.25)
    # trousers and under-tail coverts over the gap the rock left
    r = np.random.default_rng(8)
    k = 260
    px, py = r.uniform(-7.5, 1.5, k), r.uniform(-3.6, 3.6, k)
    pz = np.interp(px, [-7.5, -3, 1.5], [-5.5, -0.5, 4.2]) + r.uniform(-0.5, 0.8, k) - 0.10 * py ** 2 * 0.3
    N = unit(np.stack([np.full(k, 0.75), py * 0.12, np.full(k, -0.55)], 1))
    D = unit(np.stack([np.full(k, -0.55), r.normal(0, 0.12, k), np.full(k, -0.9)], 1))
    fe.cards(np.stack([px, py, pz], 1) * CM, N, D, r.uniform(0.030, 0.046, k), r.uniform(0.012, 0.017, k), np.tile([[0.90, 0.89, 0.86]], (k, 1)), r.uniform(0.0, 0.15, k), shape=0)

    def parts(pt, sh):
        import gyr as G
        pt.shift = np.array([0.003, 0.0, 0.0])
        G.feet(pt, sh)
        pt.shift = None
        eye_pair(pt, sh, (eyeL + [0.03, 0.06, 0.02], eyeR + [0.0, -0.05, 0.02]), ((0.42, 0.90, 0.05), (0.05, -1.0, 0.05)), 0.78, (0.10, 0.058, 0.036), 0.66, (0.40, 0.42, 0.42), (0.10, 0.10, 0.105), opens=(62, 42, 48), tilt=-0.12, reach=1.06, sink=0.25)
    ship(b, "gyr_perched", "gyrfalcon", rgb, rough, height, fe, hard(parts))


# =================================================================================================================== puffin
def swim_puffin(P):
    """The standing bird tipped forward onto its belly, the head kept level, the water line at z = 0."""
    q = P - np.array([-0.012, -0.012, 0.075])
    w = smooth(0.150, 0.185, P[:, 2] - 0.25 * P[:, 0])
    out = turnabout(q, np.array([0, 0, 0.0]), (0, 1, 0), 46, np.ones(len(q)))
    neck = turnabout(np.array([[0.035, 0, 0.095]]), np.array([0, 0, 0.0]), (0, 1, 0), 46, np.ones(1))[0]
    out = turnabout(out, neck, (0, 1, 0), -44, w)
    return out + np.array([0.0, 0.0, 0.008])


@reg(PREP, "puffin_standing", tris=70000)
def puffin_prep():
    s = Scan.load("puffin").turn((0, 0, 45), 0.001 * 0.95)
    s.cut(s.V[:, 2] < 0.040).largest(1)
    return s


@reg(PREP, "puffin_swimming", tris=60000, pose=swim_puffin, voxel=0.0011)
def puffin_swim_prep():
    s = puffin_prep()
    s.cut(s.V[:, 2] < 0.0445).largest(1)
    s.Q, s.V = s.V, swim_puffin(s.V)
    return s


PUFFIN_FLOW = [[(6.2, -0.4, 22.0), (3, -1.2, 23.3), (0.5, -1.5, 20), (-1, -1.5, 17.5), (-4, -1.4, 13.5), (-5.5, -1.2, 10), (-8.5, -1, 6)],
               [(6, -0.6, 18.2), (4.7, -1, 17), (5.6, -1.4, 15), (5.0, -1.6, 12), (3.5, -1.6, 8.5), (1, -1.5, 5.5), (-3, -1.4, 4.6), (-7, -1.2, 5.2)],
               [(6.0, 1.0, 20.5), (2.6, 1.4, 20), (1, 1.8, 16.5), (0, 3.2, 13), (-2, 3.0, 9.5), (-5, 1.5, 7), (-8, 0, 6)],
               [(6.8, -2.6, 20.5), (3.4, -3.6, 20), (1, -4.6, 16.5), (0, -6.2, 13), (-2, -5.8, 9.5), (-5, -4.2, 7), (-8, -2, 6)]]


def puffin_paint(name):
    b = start(name, [np.asarray(l) for l in posed(name, PUFFIN_FLOW)], sharp=0.9)
    # work in the standing bird's frame whatever the pose: the scan point behind each texel
    P = b.Q / CM
    x, y, z = P.T
    L0 = lum(b.L)
    front = (x > 3) & (z > 8) & (z < 15)
    balance(b, front & (L0 > np.percentile(L0[front], 40)), 0.72)
    L = lum(b.L)
    sat = 1 - b.L.min(1) / np.maximum(b.L.max(1), 1e-3)
    n1, n2, n3 = noise(b.P, 0.003, 21, 3), noise(b.P, 0.0006, 22, 2), noise(b.P, 0.012, 23, 3)
    ang = 0.30
    u = (x - 6.55) * np.cos(ang) + (y + 0.6) * np.sin(ang)              # along the bill
    bill = smooth(-0.12, 0.10, u + 0.35 * ((z - 20.0) / 1.7) ** 2 - 0.30 * smooth(18.5, 20.5, z) + 0.05) * smooth(17.7, 18.1, z) * smooth(22.3, 21.7, z)
    bill = np.maximum(bill, smooth(0.62, 0.78, sat) * (z > 17.5) * (x > 5) * smooth(0.05, 0.09, L))
    horn = smooth(0.62, 0.78, sat) * (z < 5.4)
    white = smooth(0.10, 0.24, L) * (1 - bill)
    dark = (1 - white) * (1 - bill)
    Lw, rw = evenlight(b, L, white, 22, 0.55)
    Ld, rd = evenlight(b, L, dark, 22, 0.5)
    face = smooth(16.8, 18.3, z + 0.35 * (x - 3)) * white
    tone = mix(np.array([0.73, 0.725, 0.70])[None], np.array([0.60, 0.60, 0.585]), face)
    c = tone * (np.clip(Lw / rw, 0.02, 1.12) ** 0.8)[:, None]
    blk = np.array([0.0315, 0.0300, 0.0305]) * (np.clip(Ld / rd, 0.3, 2.6) ** 0.75)[:, None]
    c = mix(blk, c, white)
    T = tiles(b, lambda p: np.full(len(p), 0.016), mask=(z < 17.5) & (white < 0.6), seed=3)
    h, step, shaft, under = vane(b, T)
    hb = barbs(b, 0.00030, 0.006)
    on = (T["i"] >= 0) * dark
    fringe = smooth(0.16, 0.03, T["e"]) * on
    c = c * (1 + 0.45 * fringe - 0.40 * under * on + 0.25 * shaft * on)[:, None]
    rel = h * on + hb * (1 - on)
    c = c * (1 + (0.09 + 0.10 * dark) * rel * (1 - bill))[:, None]
    # the bill keeps the scan's own bands, with the colour of a living bird
    k = np.clip(L, 0, 1)
    raw = hue(b.L / np.maximum(k, 1e-3)[:, None], 1.12) * k[:, None]
    orange = smooth(0.70, 0.86, sat)
    bc = mix(np.clip(raw * 1.45, 0.02, 0.8), np.array([0.66, 0.085, 0.022]) * (0.55 + 0.65 * np.clip(L / 0.14, 0, 1.3))[:, None], orange * smooth(0.35, 0.8, u) * 0.75)
    bc = np.clip(bc, 0.018, 0.75) * (0.93 + 0.14 * noise(b.P * [1, 1, 0.3], 0.0008, 24, 2))[:, None]
    c = mix(c, bc, np.clip(bill, 0, 1))
    c = mix(c, np.array([0.60, 0.13, 0.03]) * (0.7 + 0.5 * n1)[:, None], horn)
    rough = 0.66 + 0.04 * rel - 0.16 * dark * (0.5 + 0.6 * n3)
    rough = rough * (1 - bill) + bill * (0.26 + 0.22 * n2)
    height = (0.045 * rel + 0.09 * step * on + 0.03 * shaft * on) * (1 - bill) + bill * 0.03 * n2
    rgb = srgb(c)
    ln = lambda q: np.full(len(q), 0.012)  # noqa: E731
    edge = b.blur(white, 2.0)
    w = (1 - bill) * np.where(z > 17.5, 0.0, 1.0) * (1 + 5 * np.exp(-((edge - 0.5) / 0.25) ** 2)) * (z > 5)
    fe = loose(b, rgb, w, 900, ln, asp=0.30, lift=(0.0, 0.10), gap=0.003, fluff=0.9)
    pose = OPT[name].get("pose") or (lambda p: p)
    ql, qr = eye_at(b.Q, 4.70, 21.30, 1, 0.42), eye_at(b.Q, 6.03, 21.42, -1, 0.42)
    pt3 = lambda c, n: (pose(c[None] * CM)[0] / CM, unit(pose((c[None] + n) * CM)[0] - pose(c[None] * CM)[0]))  # noqa: E731
    (cl, nl), (cr, nr) = pt3(*ql), pt3(*qr)

    def parts(pt, sh):
        if name == "puffin_standing":
            webbed_feet(pt, sh, [(-0.35, 0.36, 4.9), (-0.35, -4.05, 4.9)], 0.050, (0.86, 0.33, 0.07), claw=(0.07, 0.06, 0.055), webcol=(0.80, 0.27, 0.06), r=0.0030, hind=0, leg_to=[(0.1, 0.5, 0), (0.1, -4.2, 0)], clawlen=0.0085)
        eye_pair(pt, sh, (cl, cr), (nl, nr), 0.36, (0.16, 0.10, 0.07), 0.55, (0.62, 0.17, 0.08), (0.42, 0.43, 0.44), opens=(58, 50, 50), reach=1.10, sink=0.3, rim_share=0.3)
    ship(b, name, "puffin", rgb, rough, height, fe, hard(parts))


for _n in ("puffin_standing", "puffin_swimming"):
    PAINT[_n] = lambda _n=_n: puffin_paint(_n)


# ==================================================================================================================== eider
@reg(PREP, "eider_male_standing", tris=48946)
def eider_prep():
    s = level(Scan.load("eider"))
    s.turn((0, 0, 151), 1.06)
    return s


@reg(PREP, "gull", tris=49016)
def gull_prep():
    return level(Scan.load("gull")).turn((0, 0, 43), 0.86)


@reg(PREP, "guillemot_standing", tris=38082)
def murre_prep():
    return Scan.load("murre").turn((0, 0, 151), 1.45)


@reg(PREP, "raven_perched", tris=80000)
def raven_prep():
    return Scan.load("raven").turn((0, 0, 40))


# =================================================================================================================== driver
def scan_cloud(n, count=4_000_000):
    s = PREP[n]()
    return s, s.cloud(count)


def main():
    what, names = sys.argv[1], sys.argv[2:]
    if what == "look":
        _, cl = scan_cloud(names[0], 5_000_000)
        a = list(map(float, names[2:]))
        views(cl, names[1], shots=[(a[i], a[i + 1], (np.array(a[i + 2:i + 5]) * CM, a[i + 5] * CM) + ((a[6] * CM,) if False else ())) for i in range(0, len(a), 6)], size=700, grid=a[5] / 10 * CM, shade=0.35)
        return
    for n in names:
        if what in ("prep", "all"):
            s = PREP[n]()
            np.savez(os.path.join(W, n + "_hi.npz"), V=s.V.astype(np.float32), F=s.F.astype(np.int32))
            print("[prep]", n, len(s.F), "tris", s.V.min(0).round(3), s.V.max(0).round(3), flush=True)
            subprocess.run(retopo_cmd(n), check=True)
        if what in ("paint", "all"):
            PAINT[n]()


if __name__ == "__main__":
    main()

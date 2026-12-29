"""Standing birds rebuilt from museum scans. For each: PREP (clean, cut the plinth off, pose, scale), retopo.py, PAINT (living colours, barbs, eyes, loose feathers).

Run through scanmain.py:  prep|paint|all <name>...  then ship.py static <name>
"""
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
    e = 0.16
    while True:
        m = (abs(P[:, 0] - x) < e) & (abs(P[:, 2] - z) < e)
        if m.sum() > 8:
            break
        e *= 1.4
    y = P[m, 1].max() if side > 0 else P[m, 1].min()
    c = np.array([x, y, z])
    k = (np.linalg.norm(P - c, axis=1) < r * 2.6) & (np.linalg.norm(P - c, axis=1) > r * 1.0)
    q = P[k] - P[k].mean(0)
    n = np.linalg.svd(q, full_matrices=False)[2][2]
    n = n * np.sign(n @ (c - P[np.linalg.norm(P - c, axis=1) < r * 9].mean(0)))              # away from the middle of the head
    rim = P[k][np.linalg.norm(P[k] - c, axis=1) < r * 1.6]
    c = c + n * max(0.0, ((rim - c) @ n).mean())                      # the dark glass scans as a pit: come back out to the lids
    return c, n


def webbed_feet(pt, sh, ankles, size, col, claw=(0.05, 0.05, 0.05), webcol=None, r=0.0026, tilt=0.0, out=12, up=None, hind=0.28, rough=0.45, spread=(-27, 0, 27), lift=0.0, clawlen=0.0075, count=16, leg_to=None, flat=1.25, web=True, stripe=None):
    """Tarsus, three toes with webs, a small hind toe. ankles: [(left xyz), (right xyz)] cm where the leg leaves the feathers; the foot lands at leg_to (cm) or straight below."""
    import parts as B
    leg_r, toe_r, web_r, cl_r = sh.put(420, 260), sh.put(420, 220), sh.put(420, 420), sh.put(150, 90)
    fb = B.fbm

    def skin(c):
        c = np.asarray(c, float)

        def f(u, v, p):
            n = fb(u * 6, v * 4, 77)
            o = c * (0.82 + 0.36 * n)[..., None]
            if stripe is not None:                                     # the gannet's green lines down the front of leg and toes
                k = np.exp(-(((v - 0.5) / 0.075) ** 2))[..., None] * 0.9
                o = o * (1 - k) + np.asarray(stripe) * k
            return o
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
            B.claw(pt, cl_r, pts[-1] * CM - d * 0.001 + [0, 0, 0.0006], d + np.array([0, 0, 0.45]), np.array([0, 0, -1.0]), clawlen, r * 0.55, claw, curl=0.8)
            lines.append(pts * CM)
        for p_, q_ in ((0, 1), (1, 2)) if web else ():
            B.web(pt, web_r, lines[p_] - [0, 0, r * 0.35], lines[q_] - [0, 0, r * 0.35], skin(webcol), sag=0.30, thick=0.0004, rough=rough)
        if hind:
            th = np.radians(180 - 25 * sg)
            d = np.array([np.cos(th), np.sin(th), 0])
            f = np.linspace(0, 1, 4)
            pts = ank + [0, 0, 0.15] + d * (f * hind * size / CM)[:, None] + np.stack([0 * f, 0 * f, -f * r / CM * 0.9], 1)
            B.toe(pt, toe_r, pts * CM, r * 0.6, r * 0.4, skin(col), joints=1, count=8, n=10, m=9, rough=rough)
            B.claw(pt, cl_r, pts[-1] * CM, d + np.array([0, 0, 0.35]), np.array([0, 0, -1.0]), clawlen * 0.7, r * 0.45, claw, curl=0.8)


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
    size = int(os.environ.get("BIRD_SIZE", size))                    # 2048 for a quick look
    s = PREP[name]()
    if callable(lines):
        lines, count = lines(s), 1_500_000                             # a loft from a photograph: the cloud only says which part lies where
    cl = s.cloud(count if size > 3000 else count // 3)
    b = Bake(os.path.join(W, name + "_lo.npz"), size).take(cl, sharp=sharp, Q=s.cq)
    b.Q = b.Qm if getattr(s, "lofts", None) else s.cq[b.I]
    del cl
    b.L = lin(b.C)
    b.lofts = getattr(s, "lofts", None)
    if b.lofts:                                                     # heads from photographs (profile.py): keep their picture place, and tell the painter of the body it is the neck next to the joint
        b.K, b.PQ = (b.Q[:, 0] // 100).astype(int), b.Q.copy()
        if hasattr(s, "stand"):
            m = b.K > 0
            b.Q[m] = s.stand
            near_ = ~m & (np.linalg.norm(b.Q - s.stand, axis=1) < 0.05)
            b.L[m] = np.median(b.L[near_], 0)
    b.flow = Flow([np.asarray(l, float) * CM for l in lines], power)      # the lines are drawn in cm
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
    if getattr(b, "lofts", None) and hasattr(b, "over"):
        rgb, rough, height = b.over(rgb, rough, height)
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


def by_feather(b, T, m, sharp=0.15):
    """A mask made to change colour from feather to feather instead of across them: each tile takes its own mean."""
    k = T["i"] >= 0
    n = np.bincount(T["i"][k], minlength=T["i"].max() + 1)
    a = np.bincount(T["i"][k], m[k], minlength=len(n)) / np.maximum(n, 1)
    o = m.copy()
    o[k] = smooth(0.5 - sharp, 0.5 + sharp, a[T["i"][k]])
    return o.astype(np.float32)


def clumps(b, cell=0.0035, length=0.036, seed=61):
    """Feathers lie in soft clumps: long low ripples along the flow, 0..1."""
    return lic(b.P, b.F, cell, length, seed)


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
    edge = 0.52 + 0.50 * smooth(30.2, 31.7, z)                                          # the cere is deep round the nostrils and thin at the gape
    cere = mix(horn, np.array([0.60, 0.44, 0.13]) * (0.72 + 0.35 * n1 + 0.25 * n2)[:, None], smooth(edge + 0.13, edge - 0.07, u + 0.10 * (n1 - 0.5)))
    nd = np.hypot(u - 0.70, (z - 31.30) * 0.9) + 9 * (lat < 0.25)
    cere = mix(cere, np.array([0.74, 0.60, 0.26]), 0.5 * smooth(0.26, 0.18, nd))
    cere = cere * (1 - 0.95 * smooth(0.15, 0.09, nd))[:, None]
    tom = z - (30.42 - 0.10 * u)                                                         # the line where the mandibles meet
    cere = cere * (1 - 0.75 * smooth(0.055, 0.015, np.abs(tom)) * smooth(1.75, 1.45, u))[:, None]
    cere = cere * (1 - 0.25 * smooth(0, -0.1, tom))[:, None]
    c = mix(c, cere, bill)
    # bare lores: short grey bristly feathers, dark round the eye
    if b.lofts:                                                                       # the photographed head (photobirds.py)
        (eyeL, eyeR), (axL, axR) = crown_eyes(b)
        eyeL, eyeR = eyeL + 0.10 * axL, eyeR + 0.10 * axR
    else:
        (eyeL, eyeR), (axL, axR) = eyes(b, "gyr_perched", (6.38, 31.43), (5.75, 31.28), 0.74)
        axL, axR = unit(axL * [1, 1, 0.35]), unit(axR * [1.6, 1, 0.35])
    print('eyes', eyeL, eyeR, axL, axR)
    er = np.minimum(np.linalg.norm(P - eyeL, axis=1), np.linalg.norm(P - eyeR, axis=1))
    c = mix(c, np.array([0.055, 0.052, 0.052]), smooth(0.80, 0.60, er + 0.16 * (n1 - 0.5)) * 0.45)
    soft = 1 - bill
    ln = lambda p: np.interp(p[:, 2] / CM, [-20, 0, 10, 24, 28, 33], [0.030, 0.026, 0.022, 0.016, 0.009, 0.0055])  # noqa: E731
    T = tiles(b, lambda p: ln(p) * 1.05, asp=0.60, gap=0.34, mask=(bill < 0.5))
    h, step, shaft, under = vane(b, T, 0.00030, 0.006)
    body = soft * smooth(33, 27, z)
    c = c * (1 + 0.09 * h * soft - 0.22 * under * body + 0.05 * (step - 0.5) * body)[:, None]
    rough = 0.72 - 0.05 * h - 0.10 * mark
    rough = rough * soft + bill * (0.30 + 0.25 * n2 + 0.10 * smooth(0.9, 0.8, u))
    height = 0.045 * h * soft + 0.16 * step * body + bill * (0.05 * n2 + 0.05 * n1)
    rgb = srgb(c)
    # loose feathers: small on the head, longer down the body
    w = soft * smooth(1.3, 2.2, er) * np.where(z < 2.5, 0.15, 1) * smooth(26, 20, z) * smooth(0.2, -0.6, u) * (1 - np.clip(hid, 0, 1))
    fe = loose(b, rgb, w, 620, ln, lift=(0.0, 0.08), gap=lambda p: ln(p) * 0.25)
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
        eye_pair(pt, sh, (eyeL + 0.05 * axL, eyeR + 0.05 * axR), (axL, axR), 0.76, (0.10, 0.058, 0.036), 0.66, (0.40, 0.42, 0.42), (0.10, 0.10, 0.105), opens=(62, 42, 48), tilt=-0.12, reach=1.06, sink=0.25)
    ship(b, "gyr_perched", "gyrfalcon", rgb, rough, height, fe, hard(parts))


# =================================================================================================================== puffin
def swim_puffin(P):
    """The standing bird tipped forward onto its belly, the head kept level, the water line at z = 0."""
    q = P - np.array([-0.012, -0.012, 0.075])
    w = smooth(0.158, 0.185, P[:, 2] + 0.3 * (P[:, 0] - 0.03))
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
    horn = smooth(0.62, 0.78, sat) * (z < 5.4) * ("standing" in name)
    cheek = smooth(17.3, 18.3, z + 0.3 * (x - 4))
    white = smooth(0.10 - 0.055 * cheek, 0.24 - 0.13 * cheek, L) * (1 - bill)
    dark = (1 - white) * (1 - bill)
    Lw, rw = evenlight(b, L, white, 14, 0.75, 0.3, 3.0)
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
    w = (1 - bill) * smooth(8.0, 6.5, z) * (z > 5) * (np.maximum(white, dark) > 0.85)
    fe = loose(b, rgb, w, 110, ln, asp=0.26, lift=(0.0, 0.07), gap=0.004, fluff=0.9)
    pose = OPT[name].get("pose") or (lambda p: p)
    ql, qr = eye_at(b.Q, 4.70, 21.30, 1, 0.42), eye_at(b.Q, 6.03, 21.42, -1, 0.42)
    pt3 = lambda c, n: (pose(c[None] * CM)[0] / CM, unit(pose((c[None] + n) * CM)[0] - pose(c[None] * CM)[0]))  # noqa: E731
    (cl, nl), (cr, nr) = pt3(*ql), pt3(*qr)

    def parts(pt, sh):
        if name == "puffin_standing":
            webbed_feet(pt, sh, [(-0.35, 0.36, 4.9), (-0.35, -4.05, 4.9)], 0.050, (0.86, 0.33, 0.07), claw=(0.07, 0.06, 0.055), webcol=(0.80, 0.27, 0.06), r=0.0027, hind=0, leg_to=[(0.1, 0.5, 0), (0.1, -4.2, 0)], clawlen=0.0085)
        eye_pair(pt, sh, (cl, cr), (nl, nr), 0.36, (0.16, 0.10, 0.07), 0.55, (0.62, 0.17, 0.08), (0.42, 0.43, 0.44), opens=(58, 50, 50), reach=1.10, sink=0.3, rim_share=0.3)
    ship(b, name, "puffin", rgb, rough, height, fe, hard(parts))


for _n in ("puffin_standing", "puffin_swimming"):
    PAINT[_n] = lambda _n=_n: puffin_paint(_n)


# ---------------------------------------------------------------------------------------------------------- posing, shared
def tilt(P, piv, deg, neck, head, w, yaw=0.0):
    """Body pitched by deg (nose down +) about piv (m); the head (weight w) turned back by head degrees about the neck, and round by yaw."""
    o = turnabout(P, np.asarray(piv), (0, 1, 0), deg, np.ones(len(P)))
    nk = turnabout(np.asarray(neck)[None], np.asarray(piv), (0, 1, 0), deg, np.ones(1))[0]
    o = turnabout(o, nk, (0, 1, 0), head, w)
    return turnabout(o, nk, (0, 0, 1), yaw, w) if yaw else o


def pose_scan(s, fn):
    s.Q, s.V = s.V, fn(s.V)
    return s


def eyes(b, name, l, r, rad):
    """Eye places (x, z cm in the rest pose) -> (centres), (directions) in the final pose."""
    pose = OPT[name].get("pose") or (lambda p: p)
    out = []
    for (x, z), sg in ((l, 1), (r, -1)):
        c, n = eye_at(b.Q, x, z, sg, rad)
        q = pose(c[None] * CM)[0]
        out.append((q / CM, unit(pose((c[None] + n) * CM)[0] - q)))
    return (out[0][0], out[1][0]), (out[0][1], out[1][1])


def crown_eyes(b):
    """The eyes of a head from a photograph (profile.py)."""
    o = [b.lofts[-1].find(b.lofts[-1].eye, sg) for sg in (1, -1)]
    return [q[0] for q in o], [q[1] for q in o]


def on_head(name, base, yaw, pitch, scale, frm):
    """Placement for a bill built in the old flying frame: frm (cm) there lands on base (cm, rest pose), turned with the head."""
    pose = OPT[name].get("pose") or (lambda p: p)
    R = euler(0, -pitch, yaw)

    def f(v):
        q = np.asarray(base, float) * CM + ((np.asarray(v, float) - np.asarray(frm, float) * CM) * scale) @ R.T
        return pose(q) if not isinstance(q, tuple) else q
    return f


def rigid(fn, at):
    """The rigid motion a smooth pose makes at one place (cm): so bills are carried, not bent."""
    p0 = np.asarray(at, float) * CM
    e = 0.004
    J = np.stack([(fn((p0 + d)[None])[0] - fn((p0 - d)[None])[0]) / (2 * e) for d in np.eye(3) * e], 1)
    U, _, Vt = np.linalg.svd(J)
    R = U @ Vt
    t = fn(p0[None])[0]
    return lambda v: t + (np.asarray(v, float) - p0) @ R.T


# ==================================================================================================================== eider
def eider_swim(P):
    w = smooth(0.225, 0.275, P[:, 2] + 0.2 * (P[:, 0] - 0.12))
    return tilt(P, (0, 0, 0.12), 13, (0.125, 0, 0.245), -9, w) - np.array([0, 0, 0.092])


def eider_stand(P):
    w = smooth(0.225, 0.275, P[:, 2] + 0.2 * (P[:, 0] - 0.12))
    return tilt(P, (-0.03, 0, 0.055), 6, (0.125, 0, 0.245), -8, w, 0) + np.array([0, 0, 0.002])


def eider_base():
    s = level(Scan.load("eider"))
    s.turn((0, 0, 162), 1.06, (0.0, -0.052, 0.055))
    x, y, z = s.V.T
    return s.cut((z < 0.028) | ((z < 0.043) & (x > -0.16))).largest(1)


for _n, _p in (("eider_male_standing", eider_stand), ("eider_male_swimming", eider_swim), ("eider_female_standing", eider_stand), ("eider_female_swimming", eider_swim)):
    PREP[_n] = lambda _p=_p: pose_scan(eider_base(), _p)
    OPT[_n] = dict(tris=60000, pose=_p)

EIDER_FLOW = flip([[(24, 0, 33.5), (20, 0, 35), (16, 0, 33), (12, 0, 28.5), (10.5, 0, 24), (6, 0, 22.5), (-6, 0, 21.5), (-14, 0, 17.5), (-20, 0, 11), (-25, 0, 4.5)],
                   [(23, 0, 30.5), (17, 0, 28), (15.5, 0, 25), (15.5, 0, 20), (14.5, 0, 14.5), (9, 0, 9.5), (0, 0, 6), (-10, 0, 5), (-20, 0, 5)],
                   [(22, 1.4, 32.5), (17, 2.2, 31), (12, 2.4, 27), (10, 5, 21), (5, 8.5, 17), (-5, 9, 13), (-14, 6, 10), (-21, 3, 7)], [(8, 5, 21.5), (-4, 6, 20.5), (-12, 5.5, 16), (-17, 6, 10)]])


def eider_paint(name):
    female, standing = "female" in name, "standing" in name
    b = start(name, posed(name, EIDER_FLOW), sharp=0.85)
    P = b.Q / CM
    nrm = np.array([-np.sin(np.radians(11)), np.cos(np.radians(11)), 0])                 # the scan's left cheek is badly lit: paint it as the mirror of the right
    d = (P - np.array([28.0, 0.8, 0])) @ nrm
    hd = P[:, 2] > 25.5
    src, dst = np.nonzero(hd & (d < 0.1))[0], np.nonzero(hd & (d > 0))[0]
    if len(src):
        b.L[dst] = b.L[src[cKDTree(P[src]).query(P[dst] - 2 * d[dst][:, None] * nrm, workers=-1)[1]]]
    x, y, z = P.T
    L0 = lum(b.L)
    back = (z > 19) & (x < 4) & (L0 > np.percentile(L0[(z > 19) & (x < 4)], 50))
    balance(b, back, 0.72)
    L = lum(b.L)
    sat = 1 - b.L.min(1) / np.maximum(b.L.max(1), 1e-3)
    n1, n2, n3 = noise(b.P, 0.004, 21, 3), noise(b.P, 0.0007, 22, 2), noise(b.P, 0.015, 23, 3)
    head = smooth(24.0, 26.5, z + 0.2 * (x - 12))
    yellow = smooth(0.42, 0.62, 1 - b.L[:, 2] / np.maximum(b.L[:, :2].max(1), 1e-3)) * (z > 30.5 + 0.9 * (x < 23.9)) * (x > 19.8) * smooth(0.05, 0.10, L)
    bill = np.maximum(smooth(23.9, 24.35, x + 0.10 * (n1 - 0.5) - 0.25 * np.abs(z - 32.2) * 0.3), yellow * (x > 20))
    white = smooth(0.09, 0.24, L) * (1 - bill)
    dark = (1 - white) * (1 - bill)
    Lw, rw = evenlight(b, L, white, 30, 0.55)
    Ld, rd = evenlight(b, L, dark, 30, 0.5)
    ln = lambda q: np.interp(q[:, 2], *((np.array([-0.05, 0.02, 0.12, 0.20]), [0.030, 0.030, 0.026, 0.010]) if not standing else (np.array([0.0, 0.1, 0.22, 0.28]), [0.030, 0.030, 0.026, 0.010])))  # noqa: E731
    if female:                                                                  # feathers grow small up the neck and turn into streaks bit by bit
        head = smooth(21.0, 28.0, z + 0.2 * (x - 12) + 2.6 * (n1 - 0.5) + 2.0 * (n3 - 0.5))
        ln = (lambda q: np.interp(q[:, 2], [0.0, 0.08, 0.16, 0.215, 0.25], [0.027, 0.027, 0.022, 0.015, 0.009])) if standing else (lambda q: np.interp(q[:, 2], [-0.05, 0.02, 0.09, 0.14, 0.17], [0.027, 0.027, 0.022, 0.015, 0.009]))  # noqa: E731
    T = tiles(b, ln, mask=(head < (0.93 if female else 0.6)), seed=3, asp=0.72 if female else 0.62, gap=0.34)
    h, step, shaft, under = vane(b, T)
    hb = barbs(b, 0.00030, 0.006)
    on = (T["i"] >= 0) * (1 - head) * (1 - bill)
    rel = h * on + hb * (1 - on)
    fringe = smooth(0.16, 0.03, T["e"]) * on
    r_ = np.random.default_rng(5).random(int(T["i"].max()) + 2)[T["i"]]
    if not female:
        tone = np.array([0.76, 0.755, 0.735])[None] * np.ones((len(x), 1), np.float32)
        pink = smooth(8.5, 12.5, x) * smooth(9.5, 13, z) * smooth(26, 22, z)
        tone = mix(tone, np.array([0.78, 0.665, 0.565]), pink * 0.75)
        green = head * smooth(0.02, 0.09, (b.L[:, 1] - 0.5 * (b.L[:, 0] + b.L[:, 2])) / np.maximum(L, 0.02) + 0.02) * smooth(20.0, 17.0, x)
        green = np.maximum(green, ball(b.Q, (13.2, 0, 29.0), 2.6, 4.6) * smooth(1.0, 2.0, np.abs(y)) * 0.8)
        tone = mix(tone, np.array([0.47, 0.60, 0.33]), np.clip(b.blur(np.clip(green, 0, 1).astype(np.float32), 5), 0, 1) * 0.62)
        c = tone * (np.clip(Lw / rw, 0.02, 1.10) ** 0.75)[:, None]
        blk = np.array([0.030, 0.0275, 0.027]) * (np.clip(Ld / rd, 0.4, 2.5) ** 0.7)[:, None]
        blk = mix(blk, blk * np.array([1.6, 1.35, 1.15]), smooth(-13, -18, x))                 # tail and primaries: brown-black
        c = mix(blk, c, white)
        c = c * (1 + 0.35 * dark * fringe - (0.05 + 0.32 * dark) * under * on + 0.15 * dark * shaft * on + 0.05 * (r_ - 0.5) * on)[:, None]
        lobe = np.array([0.40, 0.375, 0.085])
        tipc = np.array([0.34, 0.35, 0.24])
    else:
        t, s_ = T["t"], T["s"]
        q = t + 0.16 * s_ ** 2 + 0.10 * (n1 - 0.5) + 0.07 * (n2 - 0.5) + 0.035 * hb + 0.08 * (r_ - 0.5)
        buff = mix(np.array([0.285, 0.168, 0.080])[None] * np.ones((len(x), 1)), np.array([0.40, 0.285, 0.160]), np.clip(r_ * 0.9 + 0.5 * (n3 - 0.5), 0, 1))
        buff = mix(buff, np.array([0.46, 0.36, 0.235]), 0.55 * smooth(0.86, 0.98, t))                              # worn pale tips
        buff = mix(buff, np.array([0.30, 0.175, 0.085]), smooth(10, 6, z) * 0.6)
        ink = np.array([0.042, 0.031, 0.025]) * (0.75 + 0.6 * n1)[:, None]
        bar = np.maximum(0.93 * smooth(0.50, 0.59, q) * smooth(0.80, 0.71, q), 0.84 * smooth(0.21, 0.29, q) * smooth(0.45, 0.37, q))
        c = mix(buff, ink, bar)
        # the head: fine dark streaks on buff grey
        st = 0.6 * lic(b.P, b.F, 0.0005, 0.006, 41) + 0.4 * lic(b.P, b.F, 0.0011, 0.009, 42)
        hd_ = mix(np.array([0.265, 0.185, 0.112])[None] * np.ones((len(x), 1)), np.array([0.088, 0.062, 0.046]), smooth(0.36, 0.64, st + 0.10 * (n1 - 0.5) + 0.16 * smooth(33, 35, z)))
        c = mix(c, hd_, np.maximum(head, 1 - (T["i"] >= 0)))
        # folded wing: plain dark flight feathers with pale edges, two thin white lines
        wing = smooth(-11, -14.5, x) * smooth(6.5, 9.0, z)
        fl = np.array([0.075, 0.056, 0.044]) * (0.8 + 0.5 * n1)[:, None] * (np.clip(Ld / rd, 0.5, 2.0) ** 0.5)[:, None]
        fl = mix(fl, np.array([0.26, 0.19, 0.125]), fringe * 0.8)
        c = mix(c, fl, wing)
        for x0 in (-11.6, -14.2):
            line = np.exp(-((x - x0 + 0.45 * (z - 14) * -0.35 + 0.35 * (n1 - 0.5)) / 0.16) ** 2) * smooth(9.5, 11, z) * smooth(20, 17.5, z) * smooth(2.0, 3.4, np.abs(y))
            c = mix(c, np.array([0.72, 0.70, 0.66]), line * 0.9)
        shade = 0.80 + 0.20 * np.clip(np.where(white > 0.5, Lw / rw, 1), 0.5, 1.1)
        c = c * shade[:, None] * (1 - 0.45 * under * on)[:, None]
        lobe = np.array([0.135, 0.145, 0.085])
        tipc = np.array([0.26, 0.27, 0.215])
    c = c * (1 + (0.09 + 0.07 * dark) * rel * (1 - bill))[:, None]
    cl_ = clumps(b) - 0.5
    c = c * (1 + (0.12 + 0.30 * dark) * cl_ * (1 - bill))[:, None]
    lit = np.clip(L / 0.45, 0.45, 1.15)
    bc = mix(lobe * np.ones((len(x), 1)), tipc, smooth(24.8, 27.4, x + 0.4 * (n1 - 0.5))) * (lit * (0.86 + 0.28 * noise(b.P * [0.35, 1, 1], 0.0009, 24, 2)))[:, None]
    mouth = np.exp(-((z - (31.55 + 0.10 * (x - 24.3))) / 0.07) ** 2) * smooth(24.0, 24.6, x) * smooth(28.2, 27.6, x)
    bc = bc * (1 - 0.75 * mouth)[:, None]
    c = mix(c, bc, np.clip(bill, 0, 1))
    rough = 0.64 + 0.04 * rel - 0.12 * dark
    rough = rough * (1 - bill) + bill * (0.33 + 0.2 * n2)
    height = (0.050 * rel + (0.13 if female else 0.08 + 0.06 * dark) * step * on + 0.03 * shaft * on + 0.26 * cl_) * (1 - bill) + bill * (0.03 * n2 - 0.10 * mouth)
    rgb = srgb(c)
    edge = b.blur(white, 2.5)
    w = (1 - bill) * (1 - head) * ((0.3 + smooth(9, 7, z)) if female else smooth(7.5, 6, z) * (dark > 0.8)) * (z > 4.6)
    if female:
        w = w * (bar < 0.2) * 0.6
    fe = loose(b, rgb, w, 120, lambda q: ln(q) * 0.7, asp=0.34, lift=(0.0, 0.05), gap=0.006, fluff=0.95)
    (cl, cr), (nl, nr) = crown_eyes(b) if b.lofts else eyes(b, name, (18.2, 32.2), (19.0, 32.1), 0.45)

    def parts(pt, sh):
        if standing:
            col = (0.46, 0.43, 0.22) if not female else (0.34, 0.33, 0.24)
            webbed_feet(pt, sh, [(-3.4, 4.4, 5.6), (-3.4, -4.4, 5.6)], 0.066, col, webcol=(0.13, 0.13, 0.10), r=0.0046, hind=0.22, leg_to=[(-2.6, 4.3, 0), (-3.6, -4.3, 0)], clawlen=0.009, flat=1.2)
        eye_pair(pt, sh, (cl + 0.05 * nl, cr + 0.05 * nr), (nl, nr), 0.58, (0.10, 0.065, 0.045), 0.5, (0.05, 0.045, 0.045) if not female else (0.18, 0.14, 0.11), (0.035, 0.035, 0.04) if not female else (0.22, 0.17, 0.13), opens=(52, 44, 50), reach=1.08, sink=0.3)
    ship(b, name, "eider_female" if female else "eider_male", rgb, rough, height, fe, hard(parts))


for _n in ("eider_male_standing", "eider_male_swimming", "eider_female_standing", "eider_female_swimming"):
    PAINT[_n] = lambda _n=_n: eider_paint(_n)


# ================================================================================================================ guillemot
MB = np.array([23.82, -1.24, 32.9])                                    # where the murre's bill leaves the feathers (cm), looking 25 degrees to its right
MD = np.array([np.cos(np.radians(-25)), np.sin(np.radians(-25)), -0.06])


def murre_pose(P):
    w = smooth(0.225, 0.275, P[:, 2])
    return tilt(P, (-0.015, 0, 0.045), -17, (0.155, 0.01, 0.25), 13, w, 6)


@reg(PREP, "guillemot_standing", tris=44000, pose=murre_pose)
def murre_prep():
    s = Scan.load("murre").turn((0, 0, 151), 1.45, (0.06, 0, 0.178))
    u = (s.V / CM - MB) @ MD
    s.cut((s.V[:, 2] < 0.040) | ((u > 0.0) & (s.V[:, 2] > 0.29) & (np.linalg.norm(s.V / CM - MB, axis=1) < 6))).largest(1)
    p = s.V / CM - MB
    u = p @ unit(MD)
    r = p - u[:, None] * unit(MD)
    k = smooth(-2.4, -0.1, u) * smooth(4.0, 2.4, np.linalg.norm(r, axis=1))                     # the mount's bill is swollen: draw the face in to a guillemot's
    s.V = (MB + u[:, None] * unit(MD) + r * (1 - 0.26 * k)[:, None]) * CM
    return pose_scan(s, murre_pose)


MURRE_FLOW = [[(22, -1.6, 34), (18.5, 0.5, 36), (15, 2, 34), (13, 1.5, 29), (9, 1, 26), (2, 0.5, 23.5), (-4, 0, 20), (-10, -1, 14.5), (-14, -2, 10)],
              [(22, -1.6, 32), (20, -0.5, 27), (20, 0, 22), (17, 0, 15), (9, 0, 8.5), (0, 0, 5.5), (-8, -0.5, 6.5), (-13, -2, 9)],
              [(20, -2, 33.5), (15.5, -2, 30), (14, -4, 24.5), (9, -7, 19), (0, -9, 15), (-7, -6.5, 12), (-13, -3, 10)], [(20, 3.5, 33.5), (16, 5, 30), (13, 7, 24.5), (9, 9, 19), (0, 9, 15), (-7, 4.5, 12), (-13, -0.5, 10)]]


@reg(PAINT, "guillemot_standing")
def murre_paint(name="guillemot_standing"):
    b = start(name, posed(name, MURRE_FLOW), sharp=0.85)
    P = b.Q / CM
    x, y, z = P.T
    L0 = lum(b.L)
    front = (x > 6) & (z > 8) & (z < 20)
    balance(b, front & (L0 > np.percentile(L0[front], 50)), 0.73)
    L = lum(b.L)
    n1, n2, n3 = noise(b.P, 0.004, 21, 3), noise(b.P, 0.0007, 22, 2), noise(b.P, 0.015, 23, 3)
    white = smooth(0.24, 0.42, L) * smooth(28.0, 25.5, z)
    dark = 1 - white
    Lw, rw = evenlight(b, L, white, 25, 0.5)
    Ld, rd = evenlight(b, L, dark, 25, 0.5)
    c = np.array([0.70, 0.695, 0.675]) * (np.clip(Lw / rw, 0.03, 1.12) ** 1.05)[:, None] * np.array([1, 1, 1.0])
    c = mix(c, c * np.array([0.92, 0.80, 0.62]), smooth(0.9, 0.55, Lw / rw) * 0.55)
    # flank streaks: brown-tipped feathers under the folded wing
    fl = b.blur(dark, 14) * smooth(0.02, 0.25, b.blur(dark, 14)) * 1.6 * smooth(4, 0, x) * smooth(4.0, 6.0, np.abs(y - 0.3)) * white
    st = smooth(0.62, 0.78, lic(b.P, b.F, 0.0013, 0.026, 51) + 0.5 * (n3 - 0.5)) * fl
    c = mix(c, np.array([0.150, 0.115, 0.092]), st * 0.45)
    sooty = np.array([0.0400, 0.0315, 0.0285]) * (np.clip(Ld / rd, 0.35, 2.4) ** 0.9)[:, None]
    hd = smooth(25, 30, z)
    sooty = mix(sooty, sooty * np.array([1.18, 1.0, 0.90]), hd)
    c = mix(sooty, c, white)
    T = tiles(b, lambda q: np.full(len(q), 0.021), mask=(hd < 0.4) & (white < 0.6), seed=3, asp=0.58)
    h, step, shaft, under = vane(b, T)
    hb = barbs(b, 0.00030, 0.006)
    on = (T["i"] >= 0) * dark * (1 - hd)
    rel = h * on + hb * (1 - on)
    fringe = smooth(0.18, 0.03, T["e"]) * on
    c = c * (1 + 0.55 * fringe - 0.40 * under * on + 0.22 * shaft * on)[:, None]
    c = c * (1 + (0.09 + 0.08 * dark) * rel)[:, None]
    cl_ = clumps(b) - 0.5
    c = c * (1 + (0.12 + 0.30 * dark) * cl_)[:, None]
    gape = near(b.Q, [(23.4, -2.6, 33.1), (21.6, -2.3, 33.0), (20.6, -1.4, 33.15)], 0.02, 0.10)
    c = c * (1 - 0.6 * gape)[:, None]
    rough = 0.64 + 0.04 * rel - 0.10 * dark
    height = 0.045 * rel + 0.11 * step * on + 0.03 * shaft * on - 0.12 * gape + 0.24 * cl_
    rgb = srgb(c)
    edge = b.blur(white, 2.5)
    w = smooth(29, 27, z) * smooth(7.5, 6, z) * (z > 5) * (white > 0.8)
    fe = loose(b, rgb, w, 90, lambda q: np.full(len(q), 0.013), asp=0.30, lift=(0.0, 0.05), gap=0.004, fluff=0.95)
    (cl, cr), (nl, nr) = crown_eyes(b) if b.lofts else eyes(b, name, (19.8, 34.5), (17.8, 34.65), 0.42)
    g0 = murre_pose(np.array([[-0.018, 0.022, 0.048], [-0.018, -0.045, 0.048]])) / CM
    mv = rigid(murre_pose, MB)
    raw = OPT[name]["pose"]

    def parts(pt, sh):
        import species as SP
        n0 = len(pt.mesh.v)
        if not b.lofts:
            SP.guille_bill(pt, sh, "head")
        OPT[name]["pose"] = None
        f = on_head(name, MB - MD * 1.05, -25, -4, 1.0, (16.9, 0, 0.80))
        OPT[name]["pose"] = raw
        for i in range(n0, len(pt.mesh.v)):
            v, n = np.asarray(pt.mesh.v[i], float), np.asarray(pt.mesh.n[i], float)
            q = mv(f(v))
            pt.mesh.n[i] = unit((mv(f(v + n * 1e-4)) - q) / 1e-4).astype(np.float32)
            pt.mesh.v[i] = q.astype(np.float32)
        webbed_feet(pt, sh, [g0[0] + [0, 0, 0.7], g0[1] + [0, 0, 0.7]], 0.050, (0.19, 0.17, 0.15), webcol=(0.12, 0.11, 0.105), r=0.0034, hind=0, leg_to=[(g0[0][0] + 0.9, g0[0][1], 0), (g0[1][0] + 0.2, g0[1][1], 0)], clawlen=0.008)
        eye_pair(pt, sh, (cl + 0.10 * nl, cr + 0.10 * nr), (nl, nr), 0.42, (0.085, 0.055, 0.04), 0.55, (0.07, 0.06, 0.055), (0.10, 0.08, 0.07), opens=(56, 48, 50), reach=1.10, sink=0.3)
    ship(b, name, "guillemot", rgb, rough, height, fe, hard(parts))


# ==================================================================================================================== raven
def raven_pose(P):
    w = smooth(0.42, 0.52, P[:, 2] + 0.35 * P[:, 0])
    return tilt(P, (-0.02, 0, 0.27), 14, (0.07, 0, 0.46), -9, w) + np.array([0.015, 0, -0.172])


@reg(PREP, "raven_standing", tris=80000, pose=raven_pose)
def raven_prep():
    s = Scan.load("raven").turn((0, 0, 40), 0.78)
    x, y, z = s.V.T
    s.cut(((z < 0.256) & (x > -0.14)) | ((z < 0.273) & (y > 0.035) & (x > -0.06)) | (z < 0.05)).largest(1)
    return pose_scan(s, raven_pose)


RAVEN_FLOW = [[(20, -0.3, 54), (15, -0.5, 57.5), (8, -0.5, 58), (0, -0.5, 52), (-8, 0, 43), (-16, 1, 36), (-26, 3, 28), (-38, 4, 23)],
              [(16, -0.3, 51), (14, -0.3, 47), (9, 0, 41), (4, 0.5, 34), (-3, 0.8, 28), (-12, 1.5, 26.5), (-22, 6, 20), (-31, 9, 13)],
              [(17, -3, 53.5), (10, -4, 52), (5, -8, 45), (-3, -10, 38), (-14, -7, 32), (-26, -2, 25), (-38, 2, 20)], [(17, 3, 53.5), (10, 4, 52), (5, 9, 45), (-3, 10.5, 38), (-14, 8.5, 32), (-26, 7, 27), (-38, 5, 22)]]


@reg(PAINT, "raven_standing")
def raven_paint(name="raven_standing"):
    b = start(name, posed(name, RAVEN_FLOW), sharp=1.0)
    P = b.Q / CM
    x, y, z = P.T
    L = lum(b.L)
    n1, n2, n3 = noise(b.P, 0.004, 21, 3), noise(b.P, 0.0008, 22, 2), noise(b.P, 0.02, 23, 3)
    g = flatten_light(b, L, 40, 0.65)
    v = g / np.median(g)
    v = np.where(v > 1.35, 1.35 + (v - 1.35) * 0.10, v)                # dust, bald and worn patches of the mount
    u = x - 17.6 - 0.55 * (54.2 - z) * 0.35
    bill = smooth(0.0, 0.8, u + 0.5 * (n1 - 0.5)) * smooth(47.5, 48.5, z)
    h = barbs(b, 0.00034, 0.009, spread=0.30)
    c = np.array([0.0330, 0.0325, 0.0375]) * (np.clip(v, 0.25, 2.0) ** 1.15)[:, None]
    sheen = smooth(0.35, 0.65, n3) * smooth(0.0, 0.5, b.N[:, 2])
    c = c * mix(np.ones((len(x), 3), np.float32), np.array([0.94, 0.97, 1.30]), sheen)
    c = c * (1 + 0.16 * h * (1 - bill))[:, None]
    bc = np.array([0.050, 0.052, 0.058]) * (np.clip(v, 0.5, 2.2) ** 0.6 * (0.8 + 0.4 * n1))[:, None]
    c = mix(c, bc, bill)
    rough = np.clip(0.56 - 0.08 * sheen + 0.05 * h + 0.12 * (n1 - 0.5) + 0.12 * smooth(1.0, 0.6, v), 0.54, 0.74)
    rough = rough * (1 - bill) + bill * (0.34 + 0.22 * n2)
    height = 0.055 * h * (1 - bill) + 0.03 * bill * n2
    rgb = srgb(c)
    ln = lambda q: np.interp(q[:, 2], [0.02, 0.15, 0.30, 0.38], [0.035, 0.032, 0.026, 0.012])  # noqa: E731
    beard = ball(b.Q, (14.5, 0, 48.5), 3.5, 6.0) * smooth(0, 0.2, b.N[:, 0] - b.N[:, 2])
    legs = smooth(33, 29, z) * smooth(-9, -5, x)
    w = (0.4 + 6 * beard + 5 * legs) * (1 - bill) * smooth(56, 54, z + 0.2 * (x - 14))
    fe = loose(b, rgb, w, 520, lambda q: ln(q) * 0.9, asp=0.26, lift=(0.02, 0.18), gap=0.005, fluff=0.7)
    (cl, cr), (nl, nr) = eyes(b, name, (15.35, 54.15), (15.55, 54.5), 0.62)
    g0 = raven_pose(np.array([[-0.015, 0.062, 0.285], [-0.030, -0.034, 0.268]])) / CM

    def parts(pt, sh):
        webbed_feet(pt, sh, [g0[0] + [-0.6, -0.9, 4.2], g0[1] + [-1.4, 0.4, 3.4]], 0.050, (0.105, 0.103, 0.108), claw=(0.06, 0.058, 0.06), r=0.0040, hind=0.78, leg_to=[(g0[0][0] + 1.6, g0[0][1] - 0.4, 0), (g0[1][0] - 1.2, g0[1][1], 0)], clawlen=0.017, web=False, spread=(-34, 0, 30), out=8, rough=0.5)
        eye_pair(pt, sh, (cl + 0.16 * nl, cr + 0.16 * nr), (nl, nr), 0.68, (0.17, 0.105, 0.07), 0.50, (0.13, 0.125, 0.13), (0.075, 0.072, 0.078), opens=(56, 48, 50), reach=1.10, sink=0.3)
    ship(b, name, "raven", rgb, rough, height, fe, hard(parts))


# ================================================================================================================ kittiwake
KB = np.array([13.3, 3.75, 23.9])                                     # bill root on the gull scan (cm); the head looks 34 degrees to its left
KD = np.array([np.cos(np.radians(34)), np.sin(np.radians(34)), -0.16])
KD = KD / np.linalg.norm(KD)


def gull_base():
    s = level(Scan.load("gull")).turn((0, 0, 48), 0.86, (0, 0, 0.145))
    p = s.V / CM
    u = (p - KB) @ KD
    x, y, z = p.T
    r = p - KB - u[:, None] * KD
    lowjaw = np.clip(-r[:, 2] - 0.15, 0.0, 1.5)
    s.cut(((u + 0.95 * lowjaw > 0.0) & (np.linalg.norm(r, axis=1) < 2.9 + 0.35 * np.maximum(u, 0)) & (u < 7) & (z > 19.5)) | ((z < 8.0) & (x > -5.5)) | ((x < -13.2) & (z < np.interp(x, [-18, -15, -13.2], [4.9, 5.75, 4.6])))).largest(1)      # the bill, the stand, and the wing tip that hangs under the tail
    p = s.V / CM
    u = (p - KB) @ KD
    r = p - KB - u[:, None] * KD
    d = np.linalg.norm(r, axis=1)
    k = smooth(-3.6, -0.2, u) * smooth(5.5, 3.0, d)                  # draw the face in to the kittiwake's small bill
    s.V = (KB + u[:, None] * KD + r * (1 - 0.44 * k)[:, None]) * CM
    return s


def kitti_base():
    """The gull, with the chin made good that went with its big lower jaw."""
    s = gull_base()
    at = lambda u, dz, w, h: (*(KB + KD * u + [0, 0, dz]), w, h)  # noqa: E731
    V, F = loft([at(-3.4, -1.0, 1.1, 1.0), at(-2.0, -0.95, 1.12, 0.95), at(-0.9, -0.72, 0.86, 0.72), at(0.0, -0.52, 0.56, 0.50), at(0.55, -0.42, 0.34, 0.33), at(0.95, -0.36, 0.13, 0.14)], 60, 40)
    c = s.V[s.F].mean(1) / CM
    ok = np.nonzero(np.linalg.norm(c - (KB - KD * 3.0 - [0, 0, 1.6]), axis=1) < 1.6)[0]              # its colour: the throat's
    _, i = cKDTree(c[ok]).query(V[F].mean(1))
    i = ok[i]
    s.uv, s.im = np.concatenate([s.uv, s.uv[i]]), np.concatenate([s.im, s.im[i]])
    s.F = np.concatenate([s.F, F + len(s.V)])
    s.V = np.concatenate([s.V, V * CM])
    return s


def kitti_shape(P):
    q = P * np.array([1, 0.84, 1.0])
    return q


def kitti_stand(P):
    w = smooth(0.195, 0.235, P[:, 2] + 0.3 * (P[:, 0] - 0.09))
    return tilt(kitti_shape(P), (-0.01, 0, 0.09), 11, (0.085, 0, 0.21), -12, w, -10) + np.array([0.01, 0, -0.038])


def kitti_sit(P):
    w = smooth(0.195, 0.235, P[:, 2] + 0.3 * (P[:, 0] - 0.09))
    q = tilt(kitti_shape(P), (-0.01, 0, 0.09), 24, (0.085, 0, 0.21), -25, w, -4) + np.array([0.0, 0, -0.066])
    q[:, 2] = np.where(q[:, 2] < 0.02, 0.02 - 0.55 * (0.02 - q[:, 2]), q[:, 2])          # the belly spreads on what it lies on
    return q


for _n, _p in (("kittiwake_standing", kitti_stand), ("kittiwake_sitting", kitti_sit)):
    PREP[_n] = lambda _p=_p: pose_scan(kitti_base(), _p)
    OPT[_n] = dict(tris=56000, pose=_p)

GULL_FLOW = [[(13, 3.6, 25.5), (11, 2.6, 28), (7, 1, 26.5), (3, 0.5, 23), (-3, 0.5, 20), (-9, 0.5, 14.5), (-14, 0.5, 9.5), (-19, 0.5, 7)],
             [(13, 3.4, 22.5), (11.5, 2, 20), (11, 1, 17), (8, 0, 12.5), (1, 0, 9.5), (-4, 0, 8.5), (-12, 0.5, 6), (-17, 0.5, 4.5)],
             [(12, 0.8, 25), (8, -2.6, 24), (6, -6, 21), (0, -7.6, 16), (-7, -5, 11), (-14, -2, 6.5), (-18, 0, 4)], [(10, 5, 25), (7, 5, 23), (5, 6.8, 20.5), (0, 7.2, 16), (-7, 5, 11.5), (-14, 3, 8), (-18, 1.5, 6)]]


GULL_TIP = ([-19.6, -17.5, -15.0, -12.5, -10.0], [6.2, 6.85, 7.25, 6.6, 6.2])       # over this line the folded wing tips, under it the tail


def gull_masks(P, n1):
    """Wing and mantle, and folded primaries, on the gull scan. P in cm (rest pose)."""
    x, y, z = P.T
    low = np.interp(x, [-20, -17, -9, -3.9, -1.8, 1.2, 4.6, 6.4], [3.0, 4.2, 7.2, 9.0, 11.0, 13.8, 16.4, 19.5])
    low = low + 1.2 * smooth(3.5, 1.5, np.abs(y)) * 0
    top = smooth(-0.25, 0.25, z - low + 0.5 * (n1 - 0.5)) * smooth(8.25, 7.95, x + 0.25 * np.maximum(z - 20.5, 0) + 0.35 * (n1 - 0.5))
    nape = np.interp(x, [2.0, 4.6, 6.8], [25.5, 23.2, 20.6])
    return top * smooth(0.3, -0.3, z - nape - 0.5 * (n1 - 0.5))


def kitti_paint(name):
    standing = "standing" in name
    b = start(name, posed(name, GULL_FLOW), sharp=0.7)
    P = b.Q / CM
    x, y, z = P.T
    n1, n2, n3 = noise(b.P, 0.004, 21, 3), noise(b.P, 0.0007, 22, 2), noise(b.P, 0.015, 23, 3)
    L0 = lum(b.L)
    front = (x > 7) & (z > 12) & (z < 20)
    balance(b, front & (L0 > np.percentile(L0[front], 50)), 0.74)
    L = lum(b.L)
    mant = gull_masks(P, n1)
    tipline = z - np.interp(x, GULL_TIP[0], GULL_TIP[1])
    prim = smooth(-13.2, -14.2, x + 0.35 * (n1 - 0.5))
    T = tiles(b, lambda q: np.full(len(q), 0.021), mask=(mant > 0.3) | (x < -8), seed=3, asp=0.60, gap=0.36)
    over = smooth(-0.12, 0.12, tipline + 0.25 * (n1 - 0.5))
    prim = by_feather(b, T, prim) * over
    tail = smooth(-12.8, -13.8, x) * (1 - over)
    mant = mant * (1 - prim) * (1 - tail)
    Lw, rw = evenlight(b, L, 1 - np.maximum(mant, prim), 18, 0.80, 0.25, 3.0)
    Lm, rm = evenlight(b, L, mant, 14, 0.85, 0.25, 3.0)
    c = np.array([0.715, 0.715, 0.705]) * (np.clip(Lw / rw, 0.3, 1.12) ** 0.60)[:, None]
    grey = np.array([0.262, 0.290, 0.335]) * (np.clip(Lm / rm, 0.4, 1.6) ** 0.35)[:, None]
    c = mix(c, grey, mant)
    c = mix(c, np.array([0.030, 0.030, 0.032]) * (0.8 + 0.4 * n1)[:, None], prim)
    h, step, shaft, under = vane(b, T)
    hb = barbs(b, 0.00030, 0.006)
    on = (T["i"] >= 0) * np.clip(mant + prim + tail, 0, 1)
    rel = h * on + hb * (1 - on)
    r_ = np.random.default_rng(5).random(int(T["i"].max()) + 2)[T["i"]]
    fringe = smooth(0.12, 0.02, T["e"]) * on
    c = c * (1 + 0.10 * fringe - 0.22 * under * on - 0.05 * shaft * on + 0.10 * (r_ - 0.5) * on)[:, None]
    c = c * (1 + (0.08 + 0.05 * prim) * rel)[:, None]
    line = np.exp(-((z - np.interp(x, [-17, -9, -3.9, -1.8], [4.6, 7.8, 9.6, 11.4])) / 0.22) ** 2) * smooth(-1.5, -3, x) * smooth(-15, -13, x) * (1 - prim)
    c = mix(c, np.array([0.74, 0.74, 0.74]), 0.75 * line)
    cl_ = clumps(b, 0.003, 0.028) - 0.5
    c = c * (1 + 0.12 * cl_)[:, None]
    rough = 0.66 + 0.04 * rel - 0.14 * prim
    height = (0.050 + 0.045 * (1 - on)) * rel + 0.12 * step * on + 0.03 * shaft * on + 0.26 * cl_
    rgb = srgb(c)
    w = smooth(25, 22, z) * smooth(10, 8.5, z) * (x > -9) * (1 - prim) * (1 - mant)
    fe = loose(b, rgb, w, 90, lambda q: np.full(len(q), 0.014), asp=0.30, lift=(0.0, 0.05), gap=0.005, fluff=0.95)
    (cl, cr), (nl, nr) = eyes(b, name, (10.1, 25.5), (12.65, 26.3), 0.45)
    raw = OPT[name]["pose"]
    mv = rigid(raw, KB - KD * 0.8)
    k0 = raw(np.array([[-0.004, 0.024, 0.088], [-0.018, -0.026, 0.085]])) / CM

    def parts(pt, sh):
        import species as SP
        SP.kitti_bill(pt, sh, "head")
        R = euler(0, 9, 34)
        f = lambda v: KB * CM - KD * 0.0070 + np.array([0, 0, -0.0012]) + ((v - np.array([0.1385, 0, 0.0098])) * 0.98) @ R.T  # noqa: E731
        for i in range(len(pt.mesh.v)):
            v, n = np.asarray(pt.mesh.v[i], float), np.asarray(pt.mesh.n[i], float)
            q = mv(f(v))
            pt.mesh.n[i] = unit((mv(f(v + n * 1e-4)) - q) / 1e-4).astype(np.float32)
            pt.mesh.v[i] = q.astype(np.float32)
        if standing:
            webbed_feet(pt, sh, [k0[0] + [0, 0, 0.8], k0[1] + [0, 0, 0.8]], 0.040, (0.085, 0.08, 0.078), webcol=(0.075, 0.07, 0.07), r=0.0025, hind=0, leg_to=[(k0[0][0] + 0.5, k0[0][1], 0), (k0[1][0] + 0.2, k0[1][1], 0)], clawlen=0.007)
        out = []
        for c_, n_ in ((cl, nl), (cr, nr)):                                          # both balls seated to the same depth in the skin around them
            q = b.v / CM - c_
            t = q @ n_
            d = np.linalg.norm(q - t[:, None] * n_, axis=1)
            k = (np.abs(t) < 0.8) & (d > 0.34) & (d < 0.60)
            out.append(c_ + n_ * (np.median(t[k]) + 0.12))
            print("eye seat", np.round(np.median(t[k]), 3), int(k.sum()))
        eye_pair(pt, sh, out, (nl, nr), 0.40, (0.075, 0.05, 0.038), 0.55, (0.30, 0.065, 0.035), (0.50, 0.48, 0.47), opens=(52, 42, 46), reach=1.05, sink=0.35, rim_share=0.16)
    ship(b, name, "kittiwake", rgb, rough, height, fe, hard(parts))


for _n in ("kittiwake_standing", "kittiwake_sitting"):
    PAINT[_n] = lambda _n=_n: kitti_paint(_n)

"""The buildings.  bl.py --cmd python3 Tools/Photoreal/stone_turf/build.py turfhouse_a [blackhouse_a ...] | all
Writes Data/Photoreal/Village/<name>.glb and its line in kit_stone_turf_sockets.json / _stats.json (same format as Data/Village/*.json).
Each recipe works in its own axes; finish() turns the front to +X, as in the old kit."""
import json
import os
import sys
import time
import zlib

import numpy as np
from scipy.interpolate import PchipInterpolator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import props as R  # noqa: E402
import st  # noqa: E402
import stones as X  # noqa: E402
import turf as T  # noqa: E402
import borrow as BO  # noqa: E402
import fish as FI  # noqa: E402
import mend as M_  # noqa: E402
from st import Geo, Path, norm, smooth  # noqa: E402


M_.install()
OUTDIR = os.environ.get("ST_OUT", st.OUT)                  # trial builds go elsewhere


def finish(g, name, front, fire=None, smoke=None, door=None, ridge=None):
    wear = getattr(g, "wear", [])
    a = {"+x": 0, "+y": -np.pi / 2, "-y": np.pi / 2}[front]
    M = st.rotz(a)
    if front != "+x":
        g = g.moved(M)
    # splash and damp in the lowest hand's breadth only; everything else is the light's business
    g.paint(lambda P, N: 1 - (1 - smooth(P[:, 2] + .05 * st.NZ(P, 3.0, 2), .0, .16))[:, None] * np.array([.12, .10, .14]), "PR")
    al = st.albedo(g)
    bad = {m: round(v, 3) for m, v in al.items() if m in st.BAND and not st.BAND[m][0] <= v <= st.BAND[m][1]}
    print(name, "albedo", {k: round(v, 3) for k, v in al.items()}, "OUT OF BAND" if bad else "ok", bad or "", flush=True)
    if bad and OUTDIR == st.OUT:
        raise SystemExit(f"{name}: too dark or too light: {bad}")
    f = lambda q: None if q is None else [round(float(v), 2) for v in M @ np.asarray(q, float)]  # noqa: E731
    t = time.time()
    os.makedirs(OUTDIR, exist_ok=True)
    n = st.write(os.path.join(OUTDIR, name + ".glb"), name, g)
    lo, hi = g.bounds()
    wr = [dict(kind=m[3:].lower(), fade_m=fd, strokes=[dict(a=[round(float(x), 2) for x in (M[:2, :2] @ np.asarray(p, float))], b=[round(float(x), 2) for x in (M[:2, :2] @ np.asarray(q, float))], r=round(float(r), 2))
               for p, q, r in bl]) for m, bl, fd in wear]
    for fn, v in (("sockets", dict(fire=f(fire), smoke=f(smoke), door=f(door), ridgeH=round(float(ridge), 2))), ("wear", wr),
                  ("stats", dict(tris=n, min=[round(float(x), 2) for x in lo], max=[round(float(x), 2) for x in hi], materials=[st.slot(m) for m in sorted(g.p)],
                                 glbMB=round(os.path.getsize(os.path.join(OUTDIR, name + ".glb")) / 1e6, 2), slots={st.slot(k): c for k, c in g.tris(True).items()},
                                 visible_albedo={st.slot(k): round(c, 3) for k, c in al.items()}))):
        import fcntl
        lk = open(os.path.join(st.PR, "_cache", "stone_turf", "json.lock"), "w"); fcntl.flock(lk, fcntl.LOCK_EX)      # several builds run side by side
        p = os.path.join(OUTDIR, f"kit_stone_turf_{fn}.json")
        d = json.load(open(p)) if os.path.exists(p) else {}
        d[name] = v
        json.dump(d, open(p + f".{os.getpid()}.tmp", "w"), indent=1); os.replace(p + f".{os.getpid()}.tmp", p)
        lk.close()
    print(name, n, "tris", lo.round(2), hi.round(2), round(time.time() - t, 1), flush=True)


def resample(P, n):
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    s = np.linspace(0, l[-1], n)
    return np.stack([np.interp(s, l, P[:, k]) for k in range(P.shape[1])], 1)


# ---------------------------------------------------------------------------------------------------------------- turf longhouse
def hip_roof(a, b, n, z0, zr, prof, over=.0, half=None, ns=420, nt=46, sag=.10, seed=0, x0=0.0, lump=.05):
    """Roof as a sheet from an oval outline (t = 0) to a spine (t = 1). prof: [(t, height share)]. The outline is one quarter mirrored twice, so
    that both long sides meet at the very same points of the spine."""
    m = ns // 4
    q4 = st.superellipse(a + over, b + over, n, 2880)
    q4 = resample(np.vstack([q4[(q4[:, 0] > 1e-6) & (q4[:, 1] > 1e-6)], [[0, b + over]]]), m + 1)
    q4 = np.vstack([[a + over, 0], q4[1:]])
    h = np.vstack([q4, (q4 * [-1, 1])[::-1][1:]])
    o = np.vstack([h, (h * [1, -1])[::-1][1:]])
    ns = len(o)
    hs = a - b * .98 if half is None else half
    sp = np.column_stack([np.clip(o[:, 0], -hs, hs), np.zeros(ns)])
    f = PchipInterpolator(*zip(*prof))
    t = np.linspace(0, 1, nt)
    t = t ** .92
    q = o[:, None] * (1 - t[None, :, None]) + sp[:, None] * t[None, :, None]
    q[:, -1] = sp
    nz = st.Noise(60 + seed)
    rx = zr - sag * (1 - (np.clip(q[..., 0] / max(hs, .1), -1, 1)) ** 2) + .05 * nz(np.stack([q[..., 0], 0 * q[..., 0]], -1), .35, 2)
    Z = z0 + (rx - z0) * f(t)[None] + lump * nz(q, .55, 2) * smooth(t, .0, .25)[None]
    q = q + [x0, 0]
    return np.concatenate([q, Z[..., None]], -1), o + [x0, 0]


def drape(S, k=3):
    """-> z(x, y) on the sheet S (highest point there)"""
    from scipy.spatial import cKDTree
    p = S.reshape(-1, 3)
    T_ = cKDTree(p[:, :2])

    def z(q):
        q = np.asarray(q, float)
        d, i = T_.query(q.reshape(-1, 2), k=6)
        w = 1 / (d + .008) ** 2
        return ((p[i, 2] * w).sum(1) / w.sum(1)).reshape(q.shape[:-1])
    return z


def ridge_sods(g, rng, S, line, F, w=.30, h=.055, seed=0, tall=1.6, wide=1.0, ends=True):
    """A row of sods laid astride the ridge, grass side up, as the last thing a roofer does. line: (n, 2) along the ridge"""
    z = drape(S)
    p = Path(line)
    s = np.linspace(0, p.L, max(6, int(p.L / .06)))
    c, t, N = p.at(s)
    u = np.linspace(-1, 1, 13)
    nz = st.Noise(3000 + seed)
    W = w * (1 + .16 * nz(np.column_stack([s, 0 * s]), 1.3, 2)[:, None] + .05 * np.sign(np.sin(s * 9))[:, None])
    q = c[:, None] + N[:, None] * (u[None] * W)[..., None]
    j = np.abs(((s + .06 * nz(np.column_stack([s, 0 * s + 3]), .8, 1)) / .55) % 1 - .5)[:, None]                      # one sod ends, the next begins
    Z = z(q) + h * (1 - np.abs(u[None]) ** 5 * 1.35) - .030 * np.exp(-((.5 - j) / .045) ** 2)
    P2, N2, _ = T.sod_sheet(g, rng, np.concatenate([q, Z[..., None]], -1), F=F, d=.04, amp=.6)
    T.grow(g, rng, P2, F, 1.5, L=1.15, wide=wide, tall=tall, flowers=.6)
    for e, sg in ((0, -1), (-1, 1)):                                      # what hangs down from it hides the step
        E = P2[:, e]
        o = norm((P2[:, e] - P2[:, 6])[:, :2])
        T.lip(g, rng, E, o, L=.17, per=70 / wide, wide=wide)
    own = M_.fork(rng)
    for e, q in ((0, 1), (-1, -2)):                                       # the open ends of the row: the skin turned down on to the roof
        E, o = P2[e], norm((P2[e] - P2[q])[:, :2].mean(0))
        M_.band(g, own, E, np.repeat(o[None], len(E), 0), np.clip(E[:, 2] - z(E[:, :2] - o * .03) + .05, .03, .3), .022, F, seed=e)
    return P2


def gable_sheet(yf, yb, hw, zp, ze, nu=70, nv=60, sag=.05, seed=0):
    """A small gabled roof running along -Y from its front yf to yb: u across, v back. round-topped"""
    u = np.linspace(-1, 1, nu)
    v = np.linspace(0, 1, nv)
    x = u * hw
    h = zp - (np.sqrt((np.abs(u) * (zp - ze)) ** 2 + .10 ** 2) - .10)
    U, V = np.meshgrid(x, yf + (yb - yf) * v, indexing="ij")
    Z = np.repeat(h[:, None], nv, 1) - sag * np.sin(np.pi * v)[None] + .03 * st.Noise(80 + seed)(np.stack([U, V], -1), .9, 2)
    return np.stack([U, V, Z], -1)


GB = "ST_Planks"


def gable_boards(g, rng, at, x0, x1, z0, top, col=(.55, .95), dirt=True, gap=.012, w=(.13, .24), new=.10, t=.026):
    """Upright boards of a gable that has stood in the weather: no two alike, lapped, some slipped, split or rotted at the foot, one replaced."""
    x, i = x0, 0
    zf = z0 if callable(z0) else (lambda x: z0)
    while x < x1 - .02:
        ww = min(rng.uniform(*w), x1 - x)
        if x1 - x - ww < .07:
            ww = x1 - x
        c = x + ww / 2
        lap = i % 2
        wd = ww - gap + (.034 if lap else 0)
        zb = zf(c) + abs(rng.normal(0, .010)) + (rng.random() < .22) * rng.uniform(.02, .07)
        yy = rng.normal(0, .004) + (t * .9 if lap else 0)
        zl, zr = top(c - wd / 2), top(c + wd / 2)
        tn = np.array(st.wood_tint(rng, *col)) * (1.25 if rng.random() < new else 1)
        if max(zl, zr) - zb > .10:
            def rot(P, zb=zb, k=rng.uniform(.10, .45), c=c):
                l = P[..., 2] - at.o[2] - zb
                e = smooth(l + .05 * st.NZ(P * [9, 9, 1], 1.0, 2), 0, .10 + k * .5)
                return (1 - .38 * k * (1 - e))[..., None] * (1 - (1 - e)[..., None] * np.array([0, -.02, .10]))
            R.bevel_board(g, GB, at, c, yy, zb, zl, zr, wd, t * rng.uniform(.85, 1.1), rng, None, rot if dirt else None, tint=np.clip(tn, .3, 1))
        x += ww
        i += 1


def turf_porch(g, rng, xc, yf, hw, zp, ze, back, F, dw=.86, dh=1.45, seed=0, z0=.0, wide=1.0):
    """The entrance of a turf house: a low timber gable set in the turf, with its own little turf roof running back into the big one."""
    at = R.At((xc, yf, z0), (0, 1, 0))
    slope = (zp - ze) / hw
    under = lambda x: zp - z0 - .11 - max(0.0, abs(x) - .02) * slope  # noqa: E731
    gable_boards(g, rng, at, -hw + .10, -dw / 2 - .12, .02, under)
    gable_boards(g, rng, at, dw / 2 + .12, hw - .10, .02, under)
    gable_boards(g, rng, at, -dw / 2 - .12, dw / 2 + .12, dh + .03, under, dirt=False)
    R.door(g, at.moved(0, .02, .02), dw, dh, rng, jamb=.12)
    G = gable_sheet(yf + .16, yf - back, hw + .16, zp, ze - .16 * slope, seed=seed) + [xc, 0, 0]
    S, N, _ = T.sod_sheet(g, rng, G, F=F, amp=.6, uv="arc")
    T.grow(g, rng, S[:, : int(S.shape[1] * .85)], F, 1.0, L=.9, wide=wide)
    e = S[:, 0]
    o = np.repeat([[0, 1.0]], len(e), 0)
    T.sod_edge(g, rng, e, o, h=.17, seed=seed)
    T.lip(g, rng, e, o, L=.15, per=150)
    for s in (0, -1):                                                      # where the little roof dies into the big one
        q = S[s, : int(S.shape[1] * .5)]
        T.lip(g, rng, q, np.repeat([[-1.0 if s == 0 else 1.0, 0]], len(q), 0), L=.2, per=90)
    for s in (-1, 1):
        a = np.array([xc + s * -.03, yf + .185, zp - .10]); b = np.array([xc + s * (hw + .20), yf + .185, ze - .16 * slope - .13])
        st.board(g, GB, a, b, .17, .032, (0, 1, 0), rng, col=st.wood_tint(rng, .62, .8), nw=5, endwear=.02)
    st.beam(g, "LogBarkless", (xc, yf + .24, zp - .22), (xc, yf - .8, zp - .24), .11, .12, (0, 0, 1), rng, col=(.8, .77, .70))
    for s in (-1, 1):                                                         # wall plates looking out
        x = xc + s * (hw - .04)
        st.pole(g, "LogBarkless", (x, yf + .22, ze - .10), (x, yf - .7, ze - .10), .06, rng, col=(.82, .78, .72))
        a2 = R.At((xc + s * (hw - .08), yf - .02, z0), (s, 0, 0))              # side cheeks between timber front and turf wall
        gable_boards(g, rng, a2, *((-.02, .80) if s > 0 else (-.80, .02)), .02, lambda x: ze - z0 - .10)
        st.beam(g, "LogBarkless", (xc + s * (hw - .055), yf + .005, z0), (xc + s * (hw - .055), yf + .005, ze - .13), .10, .10, (0, 1, 0), rng, col=(.84, .81, .76))   # corner post
    return at, S, N


def turfhouse(name, a, b, door_x, ridge, byre=False):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    n = 2.35
    sid = len(name) + int(a * 10)
    wide = 1.25 if not byre else 1.6
    mix = X.Mix(X.BA, ["ST_BasaltCrust"], seed=sid, top=.6, odds=.03)
    F = T.Sward(sid)
    ring = st.superellipse(a - .06, b - .06, n, 720)
    path = Path(ring, closed=True)
    Hw = 1.50
    nz = st.Noise(11 + sid)
    fz = lambda s: .46 + .10 * nz(np.column_stack([np.cos(s / path.L * 6.283), np.sin(s / path.L * 6.283)]) * 2.2, 1.0, 2)  # noqa: E731
    sd = path.near((door_x, b))
    pw = 1.06                                                        # half width of the timber front
    gap = (sd - pw + .16, sd + pw - .16)
    place = X.OnPath(path, 0, .10)
    gp = lambda s, z=0: (s > gap[0]) & (s < gap[1])  # noqa: E731
    # the footing, with a proper corner stone on either side of the entrance
    cs = []
    for sg, s0 in ((-1, gap[0]), (1, gap[1])):
        c, t, nn = (q[0] for q in path.at(np.array([s0])))
        for (l, _d, z0, z1) in X.quoins(g, c, t * sg, -nn, -.08, .46, rng, mix, batter=.05, first=(sg + 1) // 2, long=(.42, .6), h=(.20, .28), maxv=.5):
            cs.append((s0 - l, s0, z0, z1) if sg < 0 else (s0, s0 + l, z0, z1))
    Fc = X.Face(path.L, fz, rng, closed=True, blocked=[(gap[0], gap[1], 9.0)], obst=cs, size=lambda z: (.40, .3), maxh=.42, big=.22)
    Fc.build(g, place, rng, mix, depth=(.32, .5))
    X.core(g, place, path.L, lambda s: fz(s) + .02, rng, back=.22, closed=True, skip=gp)
    # the turf wall, set a little back on the stones
    inn = X.OnPath(path, -.055, .10)
    hw_ = lambda s: Hw + .07 * nz(np.column_stack([np.cos(s / path.L * 6.283), np.sin(s / path.L * 6.283)]) * 3 + 9, 1.0, 2)  # noqa: E731
    skip = lambda s, z: (s > gap[0] + .02) & (s < gap[1] - .02)  # noqa: E731
    T.klambra(g, inn, path.L, hw_, rng, z0=.38, skip=skip, seed=sid)
    X.core(g, X.OnPath(path, -.115, .10), path.L, lambda s: hw_(s) + .06, rng, back=.0, closed=True, skip=gp, inset=.10)
    # the roof
    prof = [(0, 0), (.08, .055), (.20, .165), (.5, .52), (.78, .825), (.92, .955), (1, 1)]
    Pg, o = hip_roof(a, b, n, Hw + .13, ridge - .05, prof, over=.07 - Hw * .10, seed=sid, sag=.10)
    S, N, _ = T.sod_sheet(g, rng, _notch(Pg, door_x, pw - .12, b - .75), F=F, weld=-1, wrap=True)
    gap_ = np.linalg.norm(S[:, -1] - S[::-1, -1], axis=1).max()              # the two sides of the roof must share their ridge
    assert gap_ < 2e-3, f"{name}: ridge open by {gap_ * 1000:.1f} mm"
    E = S[:, 0]
    outw = norm(E[:, :2] - np.column_stack([np.clip(E[:, 0], -(a - b), a - b), 0 * E[:, 0]]))
    keep = (np.abs(E[:, 0] - door_x) > pw - .10) | (E[:, 1] < 0)
    for r in _runs(keep, closed=True):
        T.sod_edge(g, rng, E[r], outw[r], h=.21, seed=sid + int(r[0]))
        T.lip(g, rng, E[r], outw[r], L=.27, per=150 / wide, wide=wide)
        _bark(g, rng, E[r] - [0, 0, .20], outw[r])
    at, Sp, Np = turf_porch(g, rng, door_x, b + .20, pw, 2.62, 1.62, 2.6, F, seed=sid, wide=wide)
    ok = lambda p: ~((np.abs(p[:, 0] - door_x) < pw + .02) & (p[:, 1] > b - 1.9) & (p[:, 2] < 2.62 - np.abs(p[:, 0] - door_x) * .93 + .0))  # noqa: E731
    T.grow(g, rng, S, F, 1.0, ok, wide=wide)
    hs = a - b * .98
    xs = np.linspace(-hs - .35, hs + .35, 60)
    sx = -1.0
    ln = lambda k: np.column_stack([xs[k], .05 * nz(np.column_stack([xs[k], 0 * xs[k]]), .4, 2)])  # noqa: E731
    for k in (xs < sx - .30, xs > sx + .30):
        ridge_sods(g, rng, S, ln(k), F, seed=sid, wide=wide)
    _smoke_box(g, rng, (sx, 0, ridge - .16))
    # foot of the wall
    fp, _, fo = path.at(np.linspace(0, path.L, 500))
    clear = lambda q: (np.abs(q[:, 0] - door_x) < .95) & (q[:, 1] > b - .6)  # noqa: E731
    T.foot(g, rng, fp, fo, 1.0, .19, avoid=clear, nettles=.22 if not byre else .18)
    # the threshold: trodden earth, flags
    T.earth(g, rng, [((door_x, b + .25), (door_x + .15, b + 1.9), .62), ((door_x - 1.4, b + .75), (door_x + 2.4, b + 1.2), .30)], seed=sid)
    R.flags(g, [(door_x + rng.normal(0, .12), b + .55 + .60 * i) for i in range(4)], rng, (.55, .85), .16, .004, mix)
    # farm things
    R.peat_stack(g, R.At((-a - .55, -.4, 0), (-1, 0, 0)), rng, 2.0, .95, 1.15)
    _kailyard(g, rng, (-a * .3, -b - 2.6 + (.0 if not byre else -.2)), 1.8 if not byre else 2.3, mix, F)
    _midden(g, rng, (door_x + 2.7, b + 1.25), mix=mix)
    R.tub(g, R.At((door_x - 1.45, b + .42, 0), (0, 1, 0)), rng, r=.26, h=.60, water=.86)
    _leaning(g, rng, (door_x + 1.38, b + .30, 0), n=3)
    if byre:
        R.tub(g, R.At((door_x - 2.05, b + .62, 0), (0, 1, 0)), rng, r=.21, h=.42)
    _strewn(g, rng, a + 1.0, b + 1.0, 14, lambda q: np.hypot(q[0] - door_x, q[1] - b - 1.2) < 1.9, mix)
    finish(g, name, "+y", smoke=(sx, 0, ridge), door=(door_x, b + .22, 0), ridge=ridge)


def _notch(Pg, xc, hw, yb):
    """Pull the main roof down out of the way of a porch in front of y = yb."""
    P_ = Pg.copy()
    m = smooth(hw - np.abs(P_[..., 0] - xc), -.05, .12) * smooth(P_[..., 1], yb - .02, yb + .10)
    P_[..., 2] -= m * 1.3
    return P_


def _runs(k, closed=False):
    i = np.where(k)[0]
    r = np.split(i, np.where(np.diff(i) != 1)[0] + 1)
    if closed and len(r) > 1 and k[0] and k[-1]:
        r = [np.concatenate([r[-1], r[0][1:]])] + r[1:-1]
    return [q for q in r if len(q) > 3]


def _bark(g, rng, E, out):
    """Birch bark sheets under the sods: overlapping curled plates."""
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))])
    s = 0.0
    f = lambda q, a: np.stack([np.interp(q, l, a[:, k]) for k in range(a.shape[1])], 1)  # noqa: E731
    while s < l[-1] - .1:
        w = rng.uniform(.25, .6)
        q = np.linspace(s, min(s + w, l[-1]), 8)
        e, o = f(q, E), norm(f(q, out))
        v = np.linspace(-.10, rng.uniform(.0, .06), 5)
        jag = 1 + .5 * st.NZ(np.stack([q * 9, 0 * q, 0 * q + s], -1), 1.0, 2)
        dz = -.35 * np.maximum(v, 0) - rng.uniform(.0, .02)
        P_ = e[:, None] + np.concatenate([o[:, None] * (np.where(v > 0, v, 0)[None] * jag[:, None] + np.minimum(v, 0)[None])[..., None], (dz + .006 * np.sin(q * 30)[:, None])[..., None]], -1)
        P_[..., 2] += rng.uniform(-.008, .008)
        uv_, tn = np.stack(np.broadcast_arrays(v[None] / .8 + rng.random(), q[:, None] / .8), -1), st.wood_tint(rng, .45, .8)
        st.sheet(g, "BirchBark", P_, uv_, tn, out=(0, 0, 1)); st.sheet(g, "BirchBark", P_ - [0, 0, .004], uv_, tn * .8, out=(0, 0, -1))
        s += w * rng.uniform(.8, .97) + (rng.random() < .45) * rng.uniform(.15, .8)


_bark = M_.swap(_bark, M_.bark)


def _smoke_box(g, rng, c, s=.52, h=.30):
    """Smoke hole: a low frame of blackened boards on the ridge, propped flagstone beside it."""
    c = np.asarray(c, float)
    ya = rng.normal(0, .1)
    M = st.rotz(ya)
    for k in range(4):
        d = st.rotz(k * np.pi / 2) @ np.array([0, 1.0, 0])
        at = R.At(c + M @ (d * s / 2), M @ d)
        for j, z in enumerate((.02, .17)):
            st.board(g, "TarredPine", at(-s / 2 - .05, 0, z), at(s / 2 + .05, 0, z + rng.normal(0, .008)), .155, .035, at.v(0, 1, 0), rng, col=(.8, .78, .75))
    q = np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0.0]]) * s / 2 @ M.T + c + [0, 0, .03]
    g.add("Peat", q, [(0, 1, 2), (0, 2, 3)], q[:, :2], .30, np.repeat([[0, 0, 1.0]], 4, 0))
    # soot licking down the sods on the lee side is in the paint
    g.paint(lambda P, N: (1 - .45 * np.exp(-((P[:, 0] - c[0] - .25) ** 2 + (P[:, 1] - c[1] + .15) ** 2) / .30) * (P[:, 2] > c[2] - .6))[:, None])


def _kailyard(g, rng, c, r, mix=None, F_=None):
    """A little ring of dry stone, sods on its top, kale in it."""
    th = np.linspace(0, 2 * np.pi, 200)[:-1]
    ring = np.array([c]) + np.stack([np.cos(th) * r, np.sin(th) * r * .94], 1)
    p = Path(ring, closed=True)
    nz = st.Noise(int(rng.integers(9e5)))
    h = lambda s: .82 + .14 * nz(np.column_stack([np.cos(s / p.L * 6.283), np.sin(s / p.L * 6.283)]) * 2, 1, 2)  # noqa: E731
    gs = p.L * .24
    ends = {}
    for sg in (-1, 1):                                                        # the two ends of the gap: built corners
        q, t, n = (v[0] for v in p.at(np.array([gs + sg * .42])))
        ends[sg] = [X.quoins(g, q + n * f * .27, t * sg, -n * f, -.06, float(h(gs)) - .02, rng, mix, .05, first=(f + 1) // 2, long=(.36, .52), short=(.22, .30), h=(.16, .24), maxv=.30, lod=1) for f in (1, -1)]
    for i, sg in enumerate((1, -1)):
        f = (lambda s: s) if sg > 0 else (lambda s: p.L - s)
        ob = []
        for k in (-1, 1):
            for (l, _d, z0, z1) in ends[k][i]:
                a, b = sorted((f(gs + k * .42), f(gs + k * (.42 + l))))
                ob.append((a, b, z0, z1))
        F = X.Face(p.L, lambda s: h(f(np.asarray(s))), rng, closed=True, blocked=[tuple(sorted((f(gs - .42), f(gs + .42)))) + (9.0,)], obst=ob, tries=110, size=lambda z: (.30, .2), maxh=.26)
        pl = X.OnPath(p, .27, .07, sg)
        F.build(g, pl, rng, mix, depth=(.20, .28), boost=1)
        X.core(g, pl, p.L, lambda s: h(f(np.asarray(s))) - .05, rng, back=.17, closed=True, skip=lambda s: np.abs(f(s) - gs) < .42)
    turf_cap(g, rng, p, .25, h, closed=True, skip=lambda s: np.abs(s - gs) < .44, dens=.8, F=F_)
    T.earth(g, rng, [(c[0], c[1], r - .55)], seed=3, fade=.5, tufts=.6)
    for k in range(9):
        q = np.array([c[0] + (k % 3 - 1) * .62 + rng.normal(0, .06), c[1] + (k // 3 - 1) * .62 + rng.normal(0, .06)])
        T.plant(g, "PL_scurvygrass_a", (*q, .01), rng, s=rng.uniform(1.5, 2.2), tint=1.0)


def turf_cap(g, rng, path, hw, H, closed=False, skip=None, dens=1.0, thick=.12, L=.9, over=.0, seed=0, F=None, tall=1.0, wide=1.0):
    """Sods laid along the top of a wall, grown together. hw: half width of the wall top; H(s): height of the stones"""
    n = int(path.L / .07)
    s = np.linspace(0, path.L, n)
    ok = np.ones(n, bool) if skip is None else ~skip(s)
    nz = st.Noise(77 + int(rng.integers(999)))
    F = F or T.Sward(int(rng.integers(999)))
    for r in _runs(ok, closed):
        whole = closed and ok.all()
        c, t, N = path.at(s[r])
        hh = np.convolve(np.pad(np.broadcast_to(H(s[r]), (len(r),)), 6, mode="wrap" if whole else "edge"), np.ones(13) / 13, "valid")
        u = np.linspace(-1, 1, 15)
        x = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
        W = (hw + over) * (1 + .10 * nz(c, .9, 2))
        e = np.ones(len(r)) if whole else smooth(np.minimum(x, x[-1] - x), -.02, .16)                     # rounded off at its ends
        P_ = np.zeros((len(r), 15, 3))
        P_[..., :2] = c[:, None] + N[:, None] * (u[None] * (W * (.72 + .28 * e))[:, None])[..., None]
        P_[..., 2] = hh[:, None] + thick * (.42 + .58 * np.sqrt(np.clip(1 - np.abs(u) ** 2.6, 0, 1))[None] * e[:, None]) + .02 * nz(P_[..., :2], 1.7, 3)
        S, _, _ = T.sod_sheet(g, rng, P_, F=F, amp=.55, d=.04, uv="arc", wrap=whole)
        ij = np.linspace(0, 1, S.shape[0])
        Nn = np.stack([np.interp(ij, np.linspace(0, 1, len(r)), N[:, k]) for k in (0, 1)], 1)
        T.grow(g, rng, S, F, dens, L=L, tall=tall, wide=wide)
        for e_, sg in ((0, -1), (-1, 1)):
            E, o = S[:, e_], Nn * sg
            T.sod_edge(g, rng, E, o, h=thick, seed=e_ + seed, depth=min(.26, hw * .8), layer=(.05, .075), proud=.012)
            T.lip(g, rng, E, o, L=.20 * L, per=110 * dens / wide, wide=wide)
        if not whole:
            for e_ in (0, -1):
                q = S[e_]
                d = t[e_] * (1 if e_ else -1)
                T.sod_edge(g, rng, q, np.repeat(d[None], len(q), 0), h=thick, seed=9 + e_, depth=.25, layer=(.05, .075))
                T.lip(g, rng, q, np.repeat(d[None], len(q), 0), L=.17 * L, per=120 * dens)


def _midden(g, rng, c, R_=1.0, mix=None):
    P_ = R.heap(g, c, R_, .30, rng, mat="ST_Earth", seed=5, amp=.05)
    R.heap(g, (c[0] + .25, c[1] + .15), .42, .34, rng, mat="AshCharcoal", col=1.0, seed=8, amp=.03)
    R.heap(g, (c[0] - .40, c[1] + .1), .36, .25, rng, mat="ShingleShell", col=1.0, seed=9, amp=.03)
    q = P_[P_[..., 2] > .05]
    for i in rng.choice(len(q), 26):
        X.loose(g, q[i][:2], rng.uniform(.05, .16), rng, mix, z=q[i][2] - .02)
    for i in rng.choice(len(q), 14):                                              # bones and broken wood
        a = rng.random() * 6.28
        l = rng.uniform(.07, .2)
        p = q[i] + [0, 0, .012]
        st.tube(g, "WhaleBone", [p, p + [np.cos(a) * l * .5, np.sin(a) * l * .5, .01], p + [np.cos(a) * l, np.sin(a) * l, 0]], [.012, .008, .013], 6, .95, wob=.2, tmat="WhaleBone")
    a = np.linspace(0, 2 * np.pi, 60)
    T.foot(g, rng, np.asarray(c) + np.stack([np.cos(a), np.sin(a)], 1) * R_ * .95, np.stack([np.cos(a), np.sin(a)], 1), .7, .17, nettles=.9)


def _leaning(g, rng, at, n=3, h=1.5, out=(0, 1)):
    """Tools and poles left leaning on the wall."""
    at = np.asarray(at, float)
    o = np.array([out[0], out[1], 0.0]); s = np.array([-o[1], o[0], 0])
    for i in range(n):
        x = at + s * (i * .13 + rng.normal(0, .03))
        l = h * rng.uniform(.85, 1.15)
        st.pole(g, "Driftwood" if i % 2 else "LogBarkless", x + o * rng.uniform(.30, .42), x + o * -.02 + [0, 0, l] + s * rng.normal(0, .1), .019, rng, r1=.014, sides=8, col=st.wood_tint(rng, .6, .9))
        if i == 0:                                                                   # a wooden spade with an iron shoe
            b = x + o * .36
            st.board(g, "SilverPine", b + [0, 0, .30], b + o * .06 + [0, 0, .0], .19, .025, o, rng, col=(.95, .92, .86))
            st.board(g, "HammeredIron", b + o * .055 + [0, 0, .045], b + o * .062 + [0, 0, -.01], .20, .031, o, rng, col=.8 * np.ones(3), endwear=.002)


def _strewn(g, rng, a, b, n, bad=None, mix=None):
    k = 0
    while k < n:
        t = rng.random() * 6.28
        d = rng.uniform(.92, 1.06)
        q = np.array([np.cos(t) * a * d, np.sin(t) * b * d])
        if bad and bad(q):
            continue
        w = rng.uniform(.10, .38)
        X.loose(g, q, w, rng, mix, sink=rng.uniform(.2, .4))
        e = np.linspace(0, 6.28, 14)
        T.foot(g, rng, q + np.stack([np.cos(e), np.sin(e)], 1) * w * .45, np.stack([np.cos(e), np.sin(e)], 1), .55, .11)
        k += 1


# ---------------------------------------------------------------------------------------------------------------- stone houses
def outline(path, h, seed=0, amp=.05, k=3.0):
    """a wall-head height that wanders a little along a closed path"""
    nz = st.Noise(200 + seed)
    def H(s):
        s = np.asarray(s, float)
        p, _, _ = path.at(s)
        return (h(p) if callable(h) else h) + amp * nz(p * k / 3, .8, 2)
    return H


def jambs(g, rng, path, s0, hw, h, deep, mix, off=0.0, batter=.0, sign=1):
    """The two sides of a doorway: long and short stones by turns, each showing in the wall and in the passage. -> obstacles for the wall face
    [(a, b, z0, z1)] in path metres, and per side the pieces that reach into the passage"""
    c, t, n = (v[0] for v in path.at(np.array([s0])))
    c = c + n * off
    ob, inn = [], []
    for sg in (-1, 1):
        r = X.quoins(g, c + t * sg * hw, t * sg, -n, -.08, h + .03, rng, mix, batter=batter, long=(.40, .58), short=(.22, .30), h=(.16, .27), first=(sg + 1) // 2, maxv=deep)
        ob += [tuple(sorted((s0 + sg * hw, s0 + sg * (hw + l)))) + (z0, z1) for l, d, z0, z1 in r]
        inn.append([(d, z0, z1) for l, d, z0, z1 in r])
    return ob, inn


def stone_ring(g, rng, path, H, batter=.10, ops=(), mix=None, off=0.0, depth=(.32, .5), sign=1, size=None, maxh=.36, tries=190, boost=0, pins=True, core=.2, big=.12, shade=None, obst=()):
    """The skin of a wall along a closed or open path. ops: (centre s, half width, top of the lintel); obst: stones already set (jambs, corners)"""
    pl = X.OnPath(path, off, batter, sign)
    f = (lambda s: s) if sign > 0 else (lambda s: path.L - s)
    ob = [tuple(sorted((f(a), f(b)))) + (z0, z1) for a, b, z0, z1 in obst]
    F = X.Face(path.L, lambda s: H(f(s)), rng, closed=path.closed, blocked=[(f(c) - w, f(c) + w, z) for c, w, z in ops], obst=ob, size=size, maxh=maxh, tries=tries, big=big)
    F.build(g, pl, rng, mix, depth=depth, boost=boost, pins=pins, shade=shade)
    if core:
        op = lambda s: np.any([np.abs(f(s) - c) < w for c, w, z in ops], 0) if ops else np.zeros(np.shape(s), bool)  # noqa: E731
        # above the lintel the packing goes on
        X.core(g, pl, path.L, lambda s: H(f(s)) - .03, rng, back=core, closed=path.closed, skip=op, inset=.28)
        for c, w, z in ops:
            X.core(g, pl, path.L, lambda s: np.where(np.abs(f(s) - c) < w + .5, H(f(s)) - .03, -.5), rng, back=core, closed=path.closed, z0=z - .12, inset=0 if path.closed else .3)
    return pl


def _passage(g, rng, path, s0, hw, h, deep, mix=None, dw=.80, off=0.0, inn=None, frame=.10, fix=True, batter=.0):
    """A doorway through a thick stone wall: reveals fitted to the jamb stones, lintel slabs one behind the other, the door set back."""
    c, t, n = path.at(np.array([s0]))
    c, t, n = c[0] + n[0] * off, t[0], n[0]
    for i, sg in enumerate((-1, 1)):                                            # reveals
        a = c + t * sg * hw - n * .03
        b = a - n * deep
        p = Path([a, b])
        d = -t * sg                                                         # looks across the passage
        sn = 1 if p.nn[0] @ d > 0 else -1
        f = (lambda s: s) if sn > 0 else (lambda s: p.L - s)
        # a return face that ends within .40 of the frame closes the reveal: the packer used to fill the strip left over with a string of slivers
        full = (lambda q: p.L if fix and p.L - q < .40 else min(q, p.L))
        ob = [tuple(sorted((f(0), f(full(q))))) + (z0, z1) for q, z0, z1 in inn[i]] if inn else []
        F = X.Face(p.L, h + .05, rng, obst=ob, tries=90, size=lambda z: (.30, .2), maxh=.26)
        pl = X.OnPath(p, .0, batter if fix else 0, sn)                      # the reveal leans back with the corner stones, or it steps out in front of them
        if fix:
            F.slim = .13
        F.build(g, pl, rng, mix, depth=(.18, .26))
        k = f(0)
        X.core(g, pl, p.L, h + .1, rng, back=.15, skip=None if fix else (lambda s: np.abs(s - k) < .02), inset=.02 if fix else .32, z0=-.05)
    L = X.lib()
    k, d = 0, .17
    ks = np.where((L["K"][:L["n0"]] == 1))[0]
    while k * .30 < deep:
        i = rng.choice(ks)
        q = c - n * (.12 + k * .30)
        M = np.column_stack([np.append(t, 0), np.append(-n, 0), [0, 0, 1.0]])
        if np.linalg.det(M) < 0:
            M[:, 1] *= -1
        ys = .38 / np.ptp(L[f"p{i}_0"][:, 1])
        X.put(g, i, 0, np.array([hw * 2 + (.64 if k == 0 else .5), ys, d / L["H"][i]]), M, np.array([q[0], q[1], h + d * .5 - .01 + rng.normal(0, .006)]), rng, mix, mirror=rng.choice([-1, 1]))
        k += 1
    for k in range(2):                                            # worn sill stones in the passage
        R.slab(g, c - n * (.12 + .42 * k), hw * 2 + .10, .46, .16, rng, .018, np.arctan2(n[0], -n[1]) + rng.normal(0, .05), mix, tilt=.01)
    at = R.At((*(c - n * (deep - .22)), .02), (*n, 0))
    R.door(g, at, dw, h - .24, rng, jamb=frame)
    if fix:                                                       # earth behind the corner stones and the ends of the lintel: no looking into the wall
        for sg in (-1, 1):
            u, v = np.meshgrid(np.linspace(hw + .08, hw + .55, 14), np.linspace(-.05, h + .22, 36), indexing="ij")
            y = -.19 - batter * v + .02 * st.NZ(np.stack([u, v, 0 * u + sg + s0], -1), 7.0, 3)
            q = np.append(c, 0) + np.append(t, 0) * (sg * u)[..., None] + np.append(n, 0) * y[..., None] + np.array([0, 0, 1.0]) * v[..., None]
            st.sheet(g, M_.SOD, q, np.stack([u, v], -1) / st.tile(M_.SOD), .62, out=(*n, 0))
    # turf packed round the frame
    x0, x1, z1 = -hw - (.24 if fix else .10), hw + (.24 if fix else .10), h + .06
    fx, fz = dw / 2 + frame * .8, h - .24 + .13
    for (xa, xb, za, zb) in ((x0, -fx, 0, z1), (fx, x1, 0, z1), (x0, x1, fz, z1)):
        if xb - xa > .02 and zb - za > .02:
            u, v = np.meshgrid(np.linspace(xa, xb, max(3, int((xb - xa) / .04))), np.linspace(za, zb, max(3, int((zb - za) / .04))), indexing="ij")
            y = -.05 + .02 * st.NZ(np.stack([u, v, 0 * u + s0], -1), 9.0, 3)
            q = at.o + np.stack([u, y, v], -1) @ at.M.T
            st.sheet(g, M_.SOD, q, np.stack([u, v], -1) / st.tile(M_.SOD), .92, out=(*n, 0))
    return c, t, n


def passage(g, rng, *a, **k):
    return _passage(g, M_.fork(rng, lambda q: _passage(q, rng, *a, fix=False, **k)), *a, **k)


def thatch(g, rng, S, N, dens=850, seed=0, L=.30, wide=1.0, lines=None, hole=None):
    """Loose straw over the thatch, combed down the slope; more of it pulled out by the wind near the eaves and in patches."""
    ar = np.linalg.norm(np.cross(S[1:, 1:] - S[:-1, :-1], S[:-1, 1:] - S[1:, :-1]), axis=-1).sum() / 2
    m = int(ar * dens)
    nz = st.Noise(400 + seed)
    p, n, _ = T.scatter(rng, S, m)
    dn = np.array([0, 0, -1.0]) + n * n[:, 2:]                        # down the slope
    flat = np.linalg.norm(dn, axis=1) < .12
    dn = norm(dn + 1e-3 * rng.normal(size=dn.shape))
    sd = np.cross(n, dn)
    a = rng.normal(0, .13, m) + .22 * nz(p, 1.1, 2) + (rng.random(m) < .05) * rng.normal(0, .8, m) + flat * rng.normal(0, 1.0, m)
    d = dn * np.cos(a)[:, None] + sd * np.sin(a)[:, None]
    l = L * rng.gamma(8, 1 / 8, m)
    ruf = smooth(nz(p + 5, .8, 2), .25, .7)
    if lines is not None:                                                        # the straw lies under the ropes: none on top of a cross rope, flat near the long ones
        e = p + d * l[:, None]
        k = np.ones(m, bool)
        for x in lines:
            k &= (np.abs(p[:, 0] - x) > .022) & ((p[:, 0] - x) * (e[:, 0] - x) > 0)
        if hole:
            k &= (np.hypot(p[:, 0] - hole[0], p[:, 1] - hole[1]) > .20) & (np.hypot(e[:, 0] - hole[0], e[:, 1] - hole[1]) > .20)
        p, n, dn, sd, d, l, ruf = (q[k] for q in (p, n, dn, sd, d, l, ruf)); m = len(p)
        ruf = ruf * .3
    up = rng.gamma(1.5, .0035, m) * (1 + 3 * ruf) + .003
    q = np.stack([p - n * .008, p + d * (l * .35)[:, None] + n * up[:, None], p + d * (l * .7)[:, None] + n * (up * 1.1)[:, None], p + d * l[:, None] + n * (up * rng.uniform(-.8, 1.8, m))[:, None]], 1)
    if lines is not None:
        q[:, 1:] -= n[:, None] * .004
    o = T.P.Geo()
    old = rng.random(m) < .10 + .35 * smooth(nz(p + 9, .7, 3), .2, .8)
    T.P.strands(o, "pl_grass", q, wide * rng.uniform(.0030, .0060, m), np.where(old, rng.choice([20, 24, 25], m), rng.choice([18, 19, 21, 22, 23], m)), up=n, tint=np.clip(.62 + .25 * nz(p + 3, 1.2, 3) + rng.normal(0, .10, m), 0, 1), ao=np.clip(rng.normal(.92, .08, m), .5, 1), width=lambda t: 1 - .45 * t)
    k = st.Geo()
    T.take(k, o, 1.0, .30)
    k.paint(lambda P, _: (.90 + .10 * nz(P, .9, 3))[:, None] * np.array([1, .96, .86]))
    g.join(k)


def thatch_sheet(g, S, lines=(), rows=(), seed=0, d=.05, x0=0.0, hole=None):
    """The thatch itself: smooth, a little sunk between the rafters, pressed in under every rope. lines: x of the ropes that cross the ridge;
    rows: shares of the slope with a rope along the roof"""
    P0_ = T.refine(S, d, True)
    N = T.normals(P0_)
    N[:, -1] = [0, 0, 1]
    nz = st.Noise(4100 + seed)
    ln = np.asarray(lines, float)
    pr = np.zeros(P0_.shape[:2])
    for x in ln:
        pr = np.maximum(pr, np.exp(-((P0_[..., 0] - x) / .055) ** 2))
    v = np.linspace(0, 1, P0_.shape[1]); vl = np.linalg.norm(np.diff(P0_, axis=1), axis=-1).sum(1).mean()
    for f in rows:
        pr = np.maximum(pr, np.exp(-((v - f)[None] * vl / .055) ** 2))
    h = .014 * nz(P0_, .9, 2) + .007 * nz(P0_, 4.5, 2) + .003 * nz(P0_ * [3, 1, 1], 11.0, 1) - .020 * pr
    P2 = P0_ + N * h[..., None]
    P2[-1] = P2[0]
    if hole:                                                             # the smoke hole: the straw goes down into it
        dr = np.hypot(P2[..., 0] - hole[0], P2[..., 1] - hole[1])
        P2[..., 2] -= .42 * (1 - smooth(dr, .105, .175))
    N = T.normals(P2)
    tl = st.tile("ST_Straw")
    lu = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P2[:, P2.shape[1] // 4], axis=0), axis=1))]
    lv = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P2, axis=1), axis=-1).mean(0))]
    uv = np.stack(np.broadcast_arrays(lu[:, None], lv[None]), -1) / tl
    c = (.90 + .10 * nz(P2 + 7, .7, 3))[..., None] * (1 - .10 * smooth(nz(P2 + 20, .5, 2), .2, .7)[..., None] * np.array([.6, .4, 1.4])) * (1 - .12 * pr[..., None])
    fl = np.cross(P2[1, 0] - P2[0, 0], P2[0, 1] - P2[0, 0])[2] < 0
    st.sheet(g, "ST_Straw", P2, uv, np.clip(c, 0, 1), flip=fl)
    return P2, N


def _smoke_ring(g, rng, S, c, zr):
    """The rim of the smoke hole: a roll of straw bound with rope, sunk into the thatch, black inside."""
    zf = drape(S)
    a = np.linspace(0, 2 * np.pi, 41)
    q = np.column_stack([c[0] + np.cos(a) * .185, c[1] + np.sin(a) * .185])
    o = np.column_stack([np.cos(a), np.sin(a)])
    z = zf(q + o * .06) + .030
    z = .5 * z + .5 * z.mean() + .008 * st.NZ(np.column_stack([o * 2, 0 * a]), 1.0, 2)
    z[-1] = z[0]
    p = np.column_stack([q, z])
    st.tube(g, "ST_Straw", p, .055 + .006 * np.sin(a * 5), 16, .85, cap=False, wob=.10)
    for k in range(13):                                                       # the binding
        t = 2 * np.pi * (k + rng.normal(0, .12)) / 13
        e = np.array([np.cos(t), np.sin(t), 0]); m = np.array([c[0], c[1], float(np.interp(t % 6.283, a, z))]) + e * .185
        b = np.linspace(-1.9, 2 * np.pi - 1.9, 15)
        st.rope(g, m + e * (np.cos(b) * .060)[:, None] + np.array([0, 0, 1.0]) * (np.sin(b) * .060)[:, None] + np.cross([0, 0, 1.0], e) * (b * .004)[:, None], .012, "HempRope", 6, (.55, .50, .42))
    m = 420                                                                    # straw ends sticking out of the roll
    t = rng.random(m) * 6.283; r = .185 + rng.normal(0, .035, m)
    T.blades(g, rng, np.column_stack([c[0] + np.cos(t) * r, c[1] + np.sin(t) * r, np.interp(t, a, z) + .035]), t + np.pi / 2 + rng.normal(0, .5, m), rng.uniform(.05, .13, m), rng.uniform(.002, .0035, m), rng.uniform(1.1, 1.7, m), rng.uniform(-.2, .7, m), rng.choice(T.DEAD, m), 3, tint=.6, paint=.8)
    k = np.linspace(0, 2 * np.pi, 21)[:-1]                                     # the dark under it
    q = np.vstack([np.column_stack([c[0] + np.cos(k) * .22, c[1] + np.sin(k) * .22, np.full(20, zr - .40)]), [[c[0], c[1], zr - .40]]])
    g.add("Peat", q, [(i, (i + 1) % 20, 20) for i in range(20)], q[:, :2], .22)


def rope_over(S, i, side, bump=(), r=.010, tail=True):
    """One rope line across the roof: up the slope at outline index i, over the ridge, down to its mirror. It bears on the high points and
    bridges the hollows between. -> points"""
    ns, nt = S.shape[:2]
    j = np.linspace(0, nt - 1, 46)
    a = T.bilerp(S, np.full(46, float(i)), j)
    if side:
        b = T.bilerp(S, np.full(46, float(ns - 1 - i)), j)[::-1]
        a = np.vstack([a, b[1:]])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(a[:, :2], axis=0), axis=1))]
    z = a[:, 2].copy()
    # taut string over the profile
    hull = [0]
    for k in range(1, len(s)):
        while len(hull) > 1 and (z[hull[-1]] - z[hull[-2]]) * (s[k] - s[hull[-2]]) <= (z[k] - z[hull[-2]]) * (s[hull[-1]] - s[hull[-2]]):
            hull.pop()
        hull.append(k)
    zh = np.interp(s, s[hull], z[hull])
    a[:, 2] = np.maximum(z, np.minimum(zh, z + .022)) + r * .75
    return a


def ropes(g, rng, S, N, lines, rows, x0, hs, d=.018, stones=(.21, .33), mix=None, second=.5, hip=9, seed=0):
    """Heather rope over the thatch: from eave to eave across the ridge, fanned over the hips and made fast to the last cross rope; long ropes round
    the roof hold them. In every end hangs a stone, resting on the thatch above the wall head; some carry a second one higher up."""
    ns, nt = S.shape[:2]
    E = S[:, 0]
    half = (ns - 1) // 2
    L = X.lib()
    col = lambda: np.clip(np.array([.80, .72, .58]) * rng.uniform(.75, 1.15), 0, 1)  # noqa: E731
    lib_ = np.where(np.isin(L["K"][:L["n0"]], (0, 2, 3)) & (L["H"][:L["n0"]] > .30))[0]

    def weight(q, n, dn, w):
        """a stone lashed into the rope at q -> its height above the thatch"""
        i = int(rng.choice(lib_))
        X_ = norm(np.cross(n, dn)) if rng.random() < .7 else dn
        X_ = norm(X_ + rng.normal(0, .12, 3) * [1, 1, .3])
        M = st.frame(x=X_, z=n)
        th = min(L["H"][i] * w * .75, .15); dy = w * rng.uniform(.55, .8)
        C = q + n * (th * .42)
        p0 = L[f"p{i}_0"]
        X.put(g, i, 1, np.array([w, dy / np.ptp(p0[:, 1]), th / L["H"][i]]), M, C, rng, mix, mirror=rng.choice([-1, 1]))
        y = M[:, 1]
        a = np.linspace(0, 2 * np.pi, 19)
        for off, tw in ((rng.uniform(-.12, -.02) * w, .10), (rng.uniform(.05, .16) * w, -.12)):                    # two turns of rope round it
            ca, sa = np.sign(np.cos(a)) * np.abs(np.cos(a)) ** .75, np.sign(np.sin(a)) * np.abs(np.sin(a)) ** .75
            e = 1.0 - .8 * (abs(off) / w) ** 1.2
            st.rope(g, C + M[:, 0] * (off + tw * w * np.sin(a))[:, None] + ca[:, None] * y * (dy * .50 * e + d * .3) + sa[:, None] * n * (th * .52 * e + d * .3), d * .8, "HempRope", 6, col())
        return th

    def hang(P_, k0, n_, second_):
        """puts stones into the end of rope P_ (its first points) and lifts the rope over them"""
        l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P_, axis=0), axis=1))]
        for at_, w in [(rng.uniform(.06, .16), rng.uniform(*stones))] + ([(rng.uniform(.62, .95), rng.uniform(stones[0], stones[1]) * .88)] if second_ else []):
            q = np.array([np.interp(at_, l, P_[:, k]) for k in range(3)]) - n_ * d * .7
            m = np.searchsorted(l, at_)
            dn = norm(P_[max(m - 1, 0)] - P_[min(m + 2, len(P_) - 1)])
            th = weight(q, n_, dn, w)
            b = np.exp(-((l - at_) / (w * .42)) ** 4)
            P_ += n_ * (b * (th * .93))[:, None]
        return P_
    kn = []
    for x in lines:
        i = np.interp(-x, -E[: half + 1, 0], np.arange(half + 1))                       # outline runs from +x over +y to -x
        P_ = rope_over(S, i, True, r=d / 2)
        P_[:, 0] += .012 * np.sin(np.linspace(0, 6, len(P_)) + rng.random() * 6)
        for rev in (False, True):
            Q = P_[::-1] if rev else P_
            ii = int(round(ns - 1 - i if rev else i))
            n_ = N[int(np.clip(ii * (len(N) - 1) / (ns - 1), 0, len(N) - 1)), 2]
            Q[:] = hang(Q.copy(), 0, n_, rng.random() < second)
        st.rope(g, _taut(P_), d, "HempRope", 7, col())
        kn.append(P_)
    for sg in (1, -1):                                                                 # hips
        # spine end; the cross rope nearest to it carries them
        xe = max(lines) if sg > 0 else min(lines)
        for f in np.linspace(-1, 1, hip):
            y = f * .86
            s0 = np.interp(y, [-1, 0, 1], [-1.0, 0, 1.0])
            if sg > 0:
                i = s0 * half * .5 * _hipshare(E, half, xe)
                i = i % (ns - 1)
            else:
                i = half - s0 * half * .5 * _hipshare(E, half, xe)
            a = T.bilerp(S, np.full(40, i), np.linspace(0, nt - 1.001, 40))
            c = kn[-1 if (sg > 0) == (lines[-1] > lines[0]) else 0]                       # tie to that rope near the ridge
            c = c[len(c) // 2 + int(round(f * 7))] + [0, 0, d * .5]
            z = a.copy()
            k = np.linspace(0, 1, 40)
            blend = smooth(k, .55, 1.0)[:, None]
            z = z * (1 - blend) + (a[-1] + (c - a[-1]) * smooth(k, .55, 1)[:, None]) * blend
            z[:, 2] = np.maximum(z[:, 2], 0) + d * .4
            n_ = N[int(np.clip(i * (len(N) - 1) / (ns - 1), 0, len(N) - 1)), 2]
            z = hang(z, 0, n_, rng.random() < second)
            z[:, 2] += .006
            st.rope(g, _taut(z), d, "HempRope", 7, col())
            b = np.linspace(0, 6.283 * 1.6, 14)
            st.rope(g, c + np.stack([.010 * (b - 5), np.cos(b) * d * .9, np.sin(b) * d * .9], 1), d * .8, "HempRope", 5, col())
    for f in rows:
        i = np.linspace(0, ns - 1.001, ns // 2)
        jj = f * (nt - 1) + .25 * st.NZ(np.stack([i * .05, 0 * i, 0 * i + f * 9], 1), 1, 2)
        n2 = T.bilerp(T.normals(S), i, jj)
        st.rope(g, T.bilerp(S, i, jj) + n2 * d * .95, d * .95, "HempRope", 6, col())


def _hipshare(E, half, xe):
    """share of the quarter outline that belongs to the hip, beyond the last cross rope"""
    k = np.where(np.abs(E[: half // 2 + 1, 0] - E[: half + 1, 0].mean()) > abs(xe - E[: half + 1, 0].mean()))[0]
    return (k.max() if len(k) else 1) / (half / 2) * .98


def _taut(P_):
    return resample(P_, max(8, int(np.linalg.norm(np.diff(P_, axis=0), axis=1).sum() / .055)))


def _halfpath(ring, keep):
    """The part of a closed outline where keep is True, as one open line."""
    k = np.where(~keep)[0]
    if not len(k):
        return ring, True
    r = np.roll(ring, -k[0], 0); q = np.roll(keep, -k[0])
    return r[q], False


def blackhouse_cell(g, rng, a, b, x0, H, Tw, zr, n, door=None, cut=None, seed=0, soot=None, dens=850, mix=None, F=None, wide=1.0):
    """One cell: double stone skin (the outer one seen), grassed wall head, thatch springing from the inner edge."""
    ring = st.superellipse(a - .05, b - .05, n, 900, (x0, 0))
    closed = True
    if cut is not None:
        ring, closed = _halfpath(ring, ~cut(ring))
    path = Path(ring, closed)
    Hs = outline(path, H, seed, .045)
    ops, ob, inn = [], [], None
    if door:
        sd = path.near((door[0], b))
        ops = [(sd, door[1] / 2 - .03, door[2] + .16)]
        ob, inn = jambs(g, rng, path, sd, door[1] / 2, door[2], .85, mix, batter=.09)
    stone_ring(g, rng, path, Hs, batter=.09, ops=ops, obst=ob, size=lambda z: (.40, .27) if z < .3 else (.27, .18), big=.14, mix=mix)
    if door:
        passage(g, rng, path, sd, door[1] / 2, door[2], .85, mix, dw=door[1] - .20, inn=inn, batter=.09)
    # grass on the wall head
    cap = Path(st.superellipse(a - .05 - .10 - Tw / 2, b - .05 - .10 - Tw / 2, n, 900, (x0, 0)) if closed else _inset(path, .10 + Tw / 2), closed)
    turf_cap(g, rng, cap, Tw / 2 - .02, lambda s: Hs(s / cap.L * path.L) - .03, closed=closed, dens=.85, thick=.10, L=.75, over=.0, seed=seed, F=F, tall=.5, wide=wide)
    # thatch
    ai, bi = a - .15 - Tw + .20, b - .15 - Tw + .20
    prof = [(0, 0), (.10, .15), (.30, .42), (.6, .76), (.85, .955), (1, 1)]
    Pg, _ = hip_roof(ai, bi, 2.7, H + .16, zr - .03, prof, seed=seed, x0=x0, sag=.05, lump=.05, ns=360, nt=44)
    hs = ai - bi * .98
    lines = np.linspace(-hs - .05, hs + .05, max(4, int(round((2 * hs) / .345)))) + x0
    lines = lines + np.r_[0, rng.normal(0, .035, len(lines) - 2), 0] * 2.1          # no two the same distance apart
    if soot:                                                                    # and none across the smoke hole
        near = np.abs(lines - soot[0]) < .27
        lines[near] = soot[0] + np.where(lines[near] < soot[0], -.27, .27)
    rows = (.155, .455, .735)
    S, N = thatch_sheet(g, Pg, lines, rows, seed, hole=soot)
    # the thick eave: cut straw ends, tucked under
    e = S[:, 0]
    o_ = norm((S[:, 0] - S[:, 3]) * [1, 1, 0])
    v = np.linspace(0, 1, 7)
    nz = st.Noise(seed + 70)
    Q = e[:, None] + o_[:, None] * (.035 * np.sin(np.pi * v ** .7) - .12 * v ** 2)[None, :, None] + np.array([0, 0, -.17]) * v[None, :, None]
    Q = Q + (o_ * (.015 * nz(e, 5, 2))[:, None])[:, None] * np.sin(np.pi * v)[None, :, None]
    lu = np.r_[0, np.cumsum(np.linalg.norm(np.diff(e, axis=0), axis=1))]
    st.sheet(g, "ST_Straw", Q, np.stack(np.broadcast_arrays(lu[:, None], -v[None] * .19), -1) / st.tile("ST_Straw"), .92, out=np.concatenate([np.repeat(o_[:, None, :], 7, 1)[..., :2], np.full((len(e), 7, 1), -.2)], -1))
    k = np.arange(0, len(e))
    T.fringe(g, rng, e[k] - [0, 0, .03] + o_[k] * .02, o_[k][:, :2], max(3, int(np.linalg.norm(np.diff(e, axis=0), axis=1).mean() * 210 / wide)), .10, .0040 * wide, dead=1.0, paint=1.0, droop=.7)
    own = M_.fork(rng, lambda q: thatch(q, rng, S, N, dens / wide, seed, wide=wide))
    thatch(g, own, S, N, dens / wide, seed, wide=wide, lines=lines, hole=soot)
    if soot:
        _smoke_ring(g, own, S, soot, zr)
    ropes(g, rng, S, N, lines, rows, x0, hs, mix=mix, seed=seed)
    if soot:                                                                     # tar and soot: black in the throat, a brown stain drawn out down the wind
        def stain(P, _n):
            dx, dy = P[:, 0] - soot[0], P[:, 1] - soot[1]
            r = np.hypot(dx, dy)
            w = np.exp(-(r / .30) ** 2) + .85 * np.exp(-((dx - .55) / .62) ** 2 - ((dy + .20) / .34) ** 2)
            k = np.clip(w * (.85 + .5 * st.NZ(P, 2.4, 3)), 0, 1) * (P[:, 2] > zr - .75)
            return 1 - k[:, None] * np.array([.62, .68, .74])
        g.paint(stain)
    return path, Hs, (sd if door else None), S


def _inset(path, d):
    return path.p - path.nn * d


def _foot_ring(g, rng, path, doors, dens=1.0, L=.19, nettles=.25, r=.75):
    s = np.linspace(0, path.L, 500)
    p, _, o = path.at(s)
    c = [path.at(np.array([d]))[0][0] for d in doors]
    T.foot(g, rng, p, o, dens, L, avoid=lambda q: np.any([np.hypot(*(q - k).T) < r for k in c], 0) if c else np.zeros(len(q), bool), nettles=nettles)


def _threshold(g, rng, c, n, R_=1.1, flags=3, seed=2, mix=None):
    c, n = np.asarray(c), np.asarray(n)
    t = np.array([-n[1], n[0]])
    T.earth(g, rng, [(tuple(c + n * .05), tuple(c + n * R_ * 1.6), R_ * .48), (tuple(c + n * .8 - t * R_ * 1.3), tuple(c + n * .9 + t * R_ * 1.1), R_ * .24)], seed=seed)
    for i in range(flags):
        R.slab(g, c + n * (.32 + .60 * i) + rng.normal(0, .06, 2), rng.uniform(.55, .85), rng.uniform(.42, .58), .15, rng, .004, np.arctan2(n[0], -n[1]) + rng.normal(0, .25), mix)


def blackhouse_a(name="blackhouse_a"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    a, b = 6.2, 3.5
    mix, F = X.Mix(X.GN, ["ST_Basalt"], seed=41, top=1.8, odds=.03), T.Sward(41)
    path, Hs, sd, S = blackhouse_cell(g, rng, a, b, 0, 1.78, 1.05, 3.45, 3.2, (1.1, .96, 1.42), seed=1, soot=(-1.0, 0), mix=mix, F=F)
    c, _, n = (q[0] for q in path.at(np.array([sd])))
    _foot_ring(g, rng, path, [sd])
    _threshold(g, rng, c, n, mix=mix)
    R.peat_stack(g, R.At((-a - .42, -.3, 0), (-1, 0, 0)), rng, 1.8, .9, 1.10)
    R.tub(g, R.At((2.15, b + .42, 0), (0, 1, 0)), rng, r=.26, h=.62, water=.84)
    _leaning(g, rng, (-.15, b + .03, 0), 2, 1.45)
    _strewn(g, rng, a + .7, b + .7, 12, lambda q: np.hypot(q[0] - 1.1, q[1] - b - 1) < 1.8, mix)
    finish(g, name, "+y", smoke=(-1.0, 0, 3.45), door=(c[0], c[1] + .05, 0), ridge=3.45)


def blackhouse_b(name="blackhouse_b"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    a, b, n_ = 6.6, 3.5, 3.2
    ab, bb = 4.4, 3.15
    xb = a + ab - 1.75
    mix, F = X.Mix(X.GN, ["ST_Basalt"], seed=43, top=1.8, odds=.03), T.Sward(43)
    path, Hs, sd, S = blackhouse_cell(g, rng, a, b, 0, 1.78, 1.05, 3.45, n_, (-1.4, .96, 1.42), seed=2, soot=(-1.8, 0), mix=mix, F=F, wide=1.2)
    inside = lambda p: (np.abs(p[:, 0] / a) ** n_ + np.abs(p[:, 1] / b) ** n_) < .985  # noqa: E731
    p2, H2, sd2, S2 = blackhouse_cell(g, rng, ab, bb, xb, 1.60, 1.0, 3.0, n_, (xb + .5, 1.20, 1.36), cut=inside, seed=3, mix=mix, F=F, wide=1.2)
    for pt, s in ((path, sd), (p2, sd2)):
        c, _, n = (q[0] for q in pt.at(np.array([s])))
        _threshold(g, rng, c, n, 1.0 if pt is path else 1.25, seed=int(s), mix=mix)
        _foot_ring(g, rng, pt, [s])
    R.peat_stack(g, R.At((-a - .45, .6, 0), (-1, 0, 0)), rng, 2.2, 1.0, 1.2)
    R.tub(g, R.At((-2.45, b + .42, 0), (0, 1, 0)), rng, r=.27, h=.62, water=.84)
    _leaning(g, rng, (xb - 1.1, bb + .03, 0), 3, 1.4)
    c_ = np.array([xb + 1.9, bb + 1.15])                                                  # the dung heap: straw sticking out, growth round it
    P_ = R.heap(g, c_, .85, .45, rng, seed=12, amp=.07, col=np.array([.85, .80, .72]))
    q = P_[P_[..., 2] > .02]
    q = q[rng.integers(0, len(q), 1500)] + np.column_stack([rng.normal(0, .02, (1500, 2)), np.full(1500, -.012)])
    T.blades(g, rng, q, rng.random(1500) * 6.28, .16 * rng.gamma(5, 1 / 5, 1500), rng.uniform(.0025, .0045, 1500), rng.uniform(1.0, 1.7, 1500), rng.uniform(-.2, .8, 1500), rng.choice(T.DEAD, 1500), 3, tint=.75)
    a_ = np.linspace(0, 2 * np.pi, 60)
    o_ = np.stack([np.cos(a_), np.sin(a_)], 1)
    T.foot(g, rng, c_ + o_ * .80, o_, 1.0, .20, nettles=.8)
    _strewn(g, rng, a + 1.2, b + .8, 12, lambda q: q[1] > b - .2 and abs(q[0]) < 10 and abs(q[1]) < b + 1.8, mix)
    c, _, n = (q[0] for q in path.at(np.array([sd])))
    finish(g, name, "+y", smoke=(-1.8, 0, 3.45), door=(c[0], c[1] + .05, 0), ridge=3.45)


def gable_roof(g, rng, x0, x1, hy, ze, zr, seed=0, thick=.20, dens=1.0, L=1.0, nu=80, nv=None, bark=True, ends=(True, True), sag=.06, poles=True, under=False, F=None, wide=1.0, ridge=True, y0=0.0, skip=None):
    """Turf roof with its ridge along X. ze: height of the sod surface at the eave |y| = hy. The ends show the cut sods."""
    F = F or T.Sward(seed)
    nv = nv or int((x1 - x0) / .10)
    u = np.linspace(-1, 1, nu + 1)
    x = np.linspace(x0, x1, nv)
    zr = zr - .04 * ridge
    h = zr - (np.sqrt((np.abs(u) * (zr - ze)) ** 2 + .13 ** 2) - .13) - .05 * np.sin(np.pi * np.abs(u)) * (zr - ze)
    V, U = np.meshgrid(x, np.where(u < 0, u * hy if np.ndim(hy) == 0 else u * hy[0], u * hy if np.ndim(hy) == 0 else u * hy[-1]), indexing="ij")      # hy: one half width, or one for each side
    t = (x - x0) / (x1 - x0)
    nz = st.Noise(900 + seed)
    Z = h[None] - sag * np.sin(np.pi * t)[:, None] * (1 - .5 * np.abs(u))[None] + .035 * nz(np.stack([V, U], -1), .7, 2)
    U = U + (.05 * nz(np.stack([V * 1.0, U * 0 + np.sign(U)], -1), .6, 2)) * np.abs(u)[None] ** 3
    S, N, _ = T.sod_sheet(g, rng, np.stack([V, U + y0, Z], -1), F=F, uv="arc", amp=.85)
    for e, sg in ((0, -1), (-1, 1)):
        E = S[:, e]
        o = np.repeat([[0, float(sg)]], len(E), 0)
        T.sod_edge(g, rng, E, o, h=thick, seed=seed + e)
        if bark:
            _bark(g, rng, (E if sg < 0 else E[::-1]) - [0, 0, thick * .97], o)
        T.lip(g, rng, E, o, L=.25 * L, per=150 / wide, wide=wide)
        if poles:                                                     # the eaves pole that holds the sods, on wooden hooks
            q = E + o @ np.array([[1, 0, 0], [0, 1, 0]]) * .078 - [0, 0, thick * .97 - .072]             # lies on the bark, against the torn face of the sods: neither comes up through it
            from scipy.ndimage import gaussian_filter1d as gf                 # a pole is stiff: it does not follow every tussock
            q = gf(q, len(q) / 5, axis=0, mode="nearest"); q[:, 2] -= .02
            q[:, 0] = E[:, 0]
            i = np.linspace(0, len(q) - 1, 26).astype(int)
            st.tube(g, "Driftwood", q[i] + rng.normal(0, .004, (26, 3)), np.linspace(.045, .034, 26), 10, st.wood_tint(rng, .75, .95), wob=.12)
    for e, sg, on in ((0, -1, ends[0]), (-1, 1, ends[1])):
        if on:
            E = S[e]
            o = np.repeat([[float(sg), 0]], len(E), 0)
            T.sod_edge(g, rng, E, o, h=thick, seed=seed + 5 + e)
            T.lip(g, rng, E, o, L=.19 * L, per=150 / wide, wide=wide)
    if under:                                                         # birch bark lying on the rafters, closed at the eaves
        q = S - [0, 0, thick * .8]
        t_ = st.tile("BirchBark")
        st.sheet(g, "BirchBark", q, np.stack([q[..., 0] / t_, q[..., 1] / t_], -1), .80, out=(0, 0, -1))
    T.grow(g, rng, S, F, dens, L=L, wide=wide)
    if ridge:
        xs = np.linspace(x0 + .02, x1 - .02, 40)
        sk = np.zeros(40, bool) if skip is None else skip(xs)
        for r in _runs(~sk):
            ridge_sods(g, rng, S, np.column_stack([xs[r], y0 + 0 * xs[r]]), F, w=.27, seed=seed, wide=wide)
    return S, N


def ridge_z(S, x):
    m = S.shape[1] // 2
    return np.interp(x, S[:, m, 0], S[:, m, 2])


def bothy(name, hx, hy, He, zr, door_y=0.0, leanto=False):
    """Shieling hut: rough boulder walls with rounded corners, stone gables, a sod roof, a hole of a door."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    sid = int(hx * 100)
    mix, F = X.Mix(X.GN, ["ST_Basalt"], seed=sid, top=2.0, odds=.03, crust=.52), T.Sward(sid)
    path = Path(st.rounded([(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)], .75, True, 14), True)
    ze = He + .02
    rise = zr - ze - .20
    f = lambda p: np.where(np.abs(p[:, 0]) > hx - .75, np.maximum(He, He + rise * (1 - np.abs(p[:, 1]) / hy) - .02), He)  # noqa: E731
    H = outline(path, f, 4, .03)
    sd = path.near((hx, door_y))
    dh, dw = 1.16, .74
    ob, inn = jambs(g, rng, path, sd, dw / 2 + .02, dh, .52, mix, batter=.08)
    stone_ring(g, rng, path, H, batter=.08, ops=[(sd, dw / 2, dh + .16)], obst=ob, size=lambda z: (.44, .3) if z < .35 else (.29, .19), big=.2, depth=(.32, .5), mix=mix)
    c, t, n = passage(g, rng, path, sd, dw / 2 + .02, dh, .52, mix, dw=dw - .16, inn=inn, batter=.08)
    sx = -.4
    S, N = gable_roof(g, rng, -hx - .02, hx + .10, hy + .10, ze, zr, seed=sid, sag=.05, F=F, skip=lambda x: np.abs(x - sx) < .30, under=True)
    # the dark under the roof stays closed: sods packed between wall head and bark
    zs_ = drape(S)
    low = lambda s: H(np.asarray(s, float)) - .10  # noqa: E731
    top_ = lambda s: zs_(path.at(np.ravel(s))[0] * .985).reshape(np.shape(s)) - .10  # noqa: E731
    M_.courses(g, X.OnPath(path, -.115 - .08 * He, 0, 1, z=low), 0, path.L, lambda s: np.maximum(top_(s) - low(s), .05), M_.fork(rng), seed=sid)
    # sods weighted with stones along the eaves
    zf = drape(S)
    for sg in (-1, 1):
        for x in np.arange(-hx + .4, hx, rng.uniform(.7, .95)):
            q = np.array([x + rng.normal(0, .08), sg * (hy + .10) * rng.uniform(.72, .86)])
            X.loose(g, q, rng.uniform(.18, .32), rng, mix, z=float(zf(q[None])[0]) - .03, sink=.15)
    _smoke_stone(g, rng, (sx, 0, ridge_z(S, sx)), mix)
    _foot_ring(g, rng, path, [sd], 1.0, .17, .15, .62)
    _threshold(g, rng, c, n, .85, 2, seed=5, mix=mix)
    if leanto:
        _leanto(g, rng, hx, hy, He, mix, F, S)
    R.peat_stack(g, R.At((-.25, hy + 1.32, 0), (0, 1, 0)), rng, 1.35, .80, .92)               # along the side wall: the way to the door stays open
    _strewn(g, rng, hx + .6, hy + .6, 11, lambda q: (q[0] > hx - .2 and abs(q[1]) < 1.3) or (leanto and q[1] < 0), mix)
    finish(g, name, "+x", smoke=(sx, 0, zr), door=(c[0] + .05, c[1], 0), ridge=zr)


def _smoke_stone(g, rng, c, mix=None):
    """A smoke hole ringed with flat stones and a slab to shift against the wind."""
    c = np.asarray(c, float)
    for k in range(7):
        a = k * 6.283 / 7 + rng.normal(0, .1)
        X.loose(g, c[:2] + .20 * np.array([np.cos(a), np.sin(a)]), rng.uniform(.16, .24), rng, mix, z=c[2] - .045 - abs(np.sin(a)) * .10, flat=.6, sink=.1, yaw=a + 1.57)
    a = np.linspace(0, 6.283, 17)[:-1]
    q = np.vstack([np.stack([c[0] + np.cos(a) * .15, c[1] + np.sin(a) * .15, np.full(16, c[2] + .015)], 1), [[c[0], c[1], c[2] + .012]]])
    g.add("Peat", q, [(i, (i + 1) % 16, 16) for i in range(16)], q[:, :2], .30)
    R.slab(g, c[:2] + [-.24, .10], .40, .32, .055, rng, c[2] + .06, .4, mix, tilt=.12)
    g.paint(lambda P, N: (1 - .45 * np.exp(-((P[:, 0] - c[0] - .2) ** 2 + (P[:, 1] - c[1] + .1) ** 2) / .22) * (P[:, 2] > c[2] - .5))[:, None])


def _leanto(g, rng, hx, hy, He, mix=None, F=None, roof=None):
    """The lookout's lean-to on the -y side: driftwood posts, a sod pent roof tucked well under the eaves of the hut, a stone windbreak, a bench,
    a horn on its peg."""
    x0, x1 = -hx + .25, hx - .55
    yh, zh, yl, zl = -hy + .30, He + .13, -hy - 1.95, 1.33                       # the upper edge runs 18 cm in under the main eaves
    nu, nv = 40, 50
    V, U = np.meshgrid(np.linspace(x0 - .12, x1 + .12, nv), np.linspace(0, 1, nu), indexing="ij")
    Y = yl + (yh - yl) * U
    Z = zl + .16 + (zh - zl) * U - .05 * np.sin(np.pi * U) + .02 * st.NZ(np.stack([V, Y], -1), .9, 2)
    S, N, _ = T.sod_sheet(g, rng, np.stack([V, Y, Z], -1), F=F, amp=.6, uv="arc")
    e = S[:, 0]
    o = np.repeat([[0, -1.0]], len(e), 0)
    T.sod_edge(g, rng, e, o, .15, seed=3); _bark(g, rng, e - [0, 0, .145], o); T.lip(g, rng, e, o, L=.22, per=150)
    for k, sg in ((0, -1), (-1, 1)):
        E = S[k]
        oo = np.repeat([[float(sg), 0]], len(E), 0)
        T.sod_edge(g, rng, E, oo, .15, seed=7 + k); T.lip(g, rng, E, oo, L=.18, per=140)
    T.grow(g, rng, S[:, : int(S.shape[1] * .93)], F, 1.0, L=.85, tall=.6)
    # sods run on over the joint with the hut roof: one surface, no step
    xs = np.linspace(x0 - .10, x1 + .10, 40)
    ys = np.linspace(-hy - .75, -hy + .55, 26)
    XX, YY = np.meshgrid(xs, ys, indexing="ij")
    za, zb = drape(S)(np.stack([XX, YY], -1)), drape(roof)(np.stack([XX, YY], -1))
    ye = float(roof[:, 0, 1].mean())
    zb = np.where(YY > ye, zb, -9); za = np.where(YY < yh, za, -9)
    w_ = np.sin(np.pi * np.linspace(0, 1, 26)) ** .5
    from scipy.ndimage import gaussian_filter1d as gf
    ZZ = gf(np.maximum(za, zb), 2.2, axis=1, mode="nearest") + .045 * w_ - .03 * (1 - w_)
    S2, _, _ = T.sod_sheet(g, rng, np.stack([XX, YY, ZZ], -1), F=F, amp=.4, d=.04)
    T.grow(g, rng, S2, F, 1.1, L=.9, tall=.6)
    own = M_.fork(rng)
    def fall(E):                                                         # how far each point of an edge stands over the roofs below
        q = E[:, :2]
        lo = np.maximum(np.where(q[:, 1] < yh, drape(S)(q), -9), np.where(q[:, 1] > ye, drape(roof)(q), -9))
        return np.clip(np.nan_to_num(E[:, 2] - lo, nan=.1) + .06, .04, .32)
    for k, q in ((0, 1), (-1, -2)):                                       # its two ends and its lower edge are turned down on to the roofs below
        M_.band(g, own, S2[k], norm((S2[k] - S2[q])[:, :2]), fall(S2[k]), .025, F, .8, seed=k)
    M_.band(g, own, S2[:, 0], np.repeat([[0, -1.0]], len(S2), 0), fall(S2[:, 0]), .02, F, .8, seed=5)
    # under it: bark and poles
    q = S - [0, 0, .15]
    st.sheet(g, "BirchBark", q, q[..., :2] / .8, .80, out=(0, 0, -1))
    for x in np.arange(x0, x1 + .05, .42):
        st.pole(g, "LogBarkless", (x + rng.normal(0, .03), yl - .16, zl - .02), (x + rng.normal(0, .03), yh, zh - .03), .042, rng, sides=9, col=st.wood_tint(rng, .75, .95))
    ps = (x0 + .12, (x0 + x1) / 2 + .1, x1 - .08)
    st.pole(g, "Driftwood", (x0 - .2, yl + .05, zl - .10), (x1 + .2, yl + .05, zl - .09), .07, rng, sides=12, wob=.16, col=(.92, .90, .86))
    for x in ps:
        st.pole(g, "Driftwood", (x, yl + .06, -.1), (x + rng.normal(0, .05), yl + .05, zl - .13), .075, rng, r1=.06, sides=12, wob=.18, col=st.wood_tint(rng, .8, 1.0))
        M_.xlash(g, np.random.default_rng(int(x * 100) + 900), (x, yl + .05, zl - .115), (1, 0, 0), (0, 0, 1), .072, .066)
    # windbreak at the west end: a short dyke with a built end
    dy_ = lambda q, r, ye, top: dyke(q, r, [(x0 - .12, yl - .05), (x0 - .12, ye)], top, .27, 9, mix=mix, F=F, ends=(True, False), feet=False, bat=.05, capL=.7, size=.26)  # noqa: E731
    dy_(g, M_.fork(rng, lambda q: dy_(q, rng, -hy + .10, 1.04)), -hy + .55, 1.04)            # it runs into the house wall, past its rounded corner
    # bench: a drift log on two stones, pale with sitting
    yb = -hy - .42
    st.pole(g, "Driftwood", (x0 + .45, yb, .43), (x1 - .5, yb - .02, .42), .125, rng, sides=16, wob=.10, col=(1.0, .98, .94), flat=.8, tmat="EndGrain")
    for x in (x0 + .75, x1 - .85):
        X.loose(g, (x, yb), .40, rng, mix, z=0, top=.345, sink=.05, lod=1, kinds=(0, 1))
    T.earth(g, rng, [((x0 + .5, yl + .75), (x1 - .2, yl + .8), .62)], seed=8, fade=.7)
    # the horn
    hp = np.array([ps[-1] - .02, yl + .16, 1.12])
    t = np.linspace(0, 1, 16)[:, None]
    q = hp + np.concatenate([.05 + 0 * t, .10 + .10 * np.sin(t * 2.6), .16 - .42 * t], 1)
    BO._all()
    st.tube(g, "HB_Horn", q, .012 + .034 * t[:, 0] ** 1.2, 12, .95, wob=.05, tmat="HB_Horn")
    st.rope(g, [q[2], hp + [0, .02, .14], hp + [0, -.02, .20], hp + [0, .02, .13], q[11]], .007, "HempRope", 5, (.8, .7, .58))
    st.pole(g, "LogBarkless", hp + [0, -.12, .17], hp + [0, .09, .22], .013, rng, sides=7, n=4)


def naust(name, hl, hw, He, zr, boat=False):
    """Boathouse: a horseshoe of dry stone dug into the bank, sods on bark over driftwood rafters, open to the sea at +X under a rough plank gable."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    sid = int(hl * 10)
    wide = 1.2 if boat else 1.0
    mix, F_ = X.Mix(X.BA, ["ST_Gneiss"], seed=sid, top=1.8, odds=.08, crust=.42), T.Sward(sid)
    Tw = .95 if not boat else 1.05                                            # wall thickness
    ow = hw + Tw                                                              # outer half width
    cl = Path(st.rounded([(hl, hw + Tw / 2), (-hl, hw + Tw / 2), (-hl, -hw - Tw / 2), (hl, -hw - Tw / 2)], [0, 1.15, 1.15, 0], False, 16))
    ze = He + .10
    rise = zr - ze - .22
    f = lambda p: np.where(p[:, 0] < -hl + .55, np.maximum(He, He + rise * (1 - np.abs(p[:, 1]) / (hw + .5)) - .02), He)  # noqa: E731
    H = outline(cl, f, 6, .03)
    big = lambda z: (.46, .30) if z < .4 else (.33, .21)  # noqa: E731
    # wall ends to the sea: four built corners each closing one skin
    ob = {1: [], -1: []}
    for e, y in ((0, 1), (1, -1)):                                               # path starts at +y
        s_ = 0.0 if e == 0 else cl.L
        c, t, n = (v[0] for v in cl.at(np.array([s_])))
        into = t if e == 0 else -t
        wend = []
        for sk, o_, bt in ((1, Tw / 2, .07), (-1, Tw / 2 - .02, .03)):
            q = X.quoins(g, c + n * sk * o_, into, -n * sk, -.08, He, rng, mix, bt, first=(e + (sk > 0)) % 2, long=(.50, .80), short=(.28, .40), h=(.17, .30), maxv=Tw * .56)
            ob[sk] += [((0, l + bt * z0) if e == 0 else (cl.L - l - bt * z0, cl.L)) + (z0, z1) for l, d, z0, z1 in q]
            wend.append((sk, o_, q))
        p = Path([c + n * (Tw / 2), c - n * (Tw / 2 - .02)])                      # the head between them
        sg = 1 if p.nn[0] @ -into > 0 else -1
        fl = (lambda s: s) if sg > 0 else (lambda s: p.L - s)
        ob2 = []
        for sk, o_, q in wend:
            ob2 += [tuple(sorted((fl(0 if sk > 0 else p.L), fl(d + .07 * z0 if sk > 0 else p.L - d - .07 * z0)))) + (z0, z1) for l, d, z0, z1 in q]
        Fe = X.Face(p.L, He, rng, obst=ob2, tries=90, size=lambda z: (.30, .2), maxh=.28)
        Fe.build(g, X.OnPath(p, 0, .04, sg), rng, mix, depth=(.20, .32))
        X.core(g, X.OnPath(p, 0, .04, sg), p.L, He - .03, rng, back=.26, inset=.12)
    stone_ring(g, rng, cl, H, batter=.07, off=Tw / 2, size=big, big=.2, mix=mix, obst=ob[1])
    stone_ring(g, rng, cl, H, batter=.03, off=Tw / 2 - .02, sign=-1, size=big, big=.12, mix=mix, tries=130, obst=ob[-1])
    # the wall head: turf laid over the whole width up to the bark, so that no light comes in at the eaves
    s_ = np.linspace(0, cl.L, 300)
    c, _, n = cl.at(s_)
    hh = H(s_)
    u = np.linspace(-1, 1, 9)
    q = np.concatenate([c[:, None] + n[:, None] * (u * (Tw / 2 - .10))[None, :, None], np.repeat((hh + .02)[:, None], 9, 1)[..., None]], -1)
    rf = lambda y: zr - .14 - (zr - ze) / (hw + Tw * .72) * np.abs(y)  # noqa: E731
    q[..., 2] = np.where(np.abs(q[..., 1]) < hw + Tw * .70, np.maximum(q[..., 2], np.minimum(rf(q[..., 1]) - .02, q[..., 2] + .7)), q[..., 2])
    st.sheet(g, M_.SOD, q, q[..., :2] / st.tile(M_.SOD), .8, out=(0, 0, 1))
    own = M_.fork(rng)
    for u_, sk in ((-1, -1), (1, 1)):                                              # its two flanks: levelling sods, each laid on the uneven stones below it
        k_ = 0 if u_ < 0 else -1
        zt = q[:, k_, 2]
        fs = (lambda s: s) if sk > 0 else (lambda s: cl.L - s)
        low = lambda s: H(fs(np.asarray(s, float))) - .20  # noqa: E731
        pl = X.OnPath(cl, Tw / 2 - .045, .0, sk, z=low)
        for (sa, sb) in ((0, cl.L),):
            M_.courses(g, pl, sa, sb, lambda s: np.interp(fs(np.asarray(s, float)), s_, zt) + .10 - low(s), own, seed=int(sk + 5))
    rf_ = lambda q, r, x0: gable_roof(q, r, x0, hl + .28, hw + Tw * .72, ze, zr, seed=sid, dens=1.0, sag=.12, under=True, F=F_, wide=wide)  # noqa: E731
    S, N = rf_(g, M_.fork(rng, lambda q: rf_(q, rng, -hl - .15)), -hl - Tw * .5 - .04)      # the sods run out over the whole back wall
    # timbers
    zr2, zu = zr - .30, (zr - ze) / (hw + Tw * .72)
    n_ = int(2 * hl / .62)
    st.pole(g, "Driftwood", (-hl - .05, 0, zr2 - .12), (hl + .22, 0, zr2 - .12), .085, rng, r1=.07, sides=12, wob=.14, col=(.88, .85, .80), tmat="EndGrain")
    for i in range(n_ + 1):
        x = -hl + .12 + i * (2 * hl - .1) / n_
        for sg in (-1, 1):
            y = hw + Tw * .55
            st.pole(g, "LogBarkless", (x + rng.normal(0, .03), sg * y, zr2 - y * zu + .02), (x + rng.normal(0, .03), -sg * .06, zr2 + .02), .048, rng, sides=8, col=st.wood_tint(rng, .75, .95))
    for sg in (-1, 1):
        for k in (.35, .7):
            y = (hw + Tw * .5) * k
            st.pole(g, "LogBarkless", (-hl, sg * y, zr2 - y * zu + .10), (hl + .2, sg * y, zr2 - y * zu + .10), .035, rng, sides=7, col=st.wood_tint(rng, .75, .95))
        st.beam(g, "Driftwood", (-hl + .2, sg * (hw + .30), He + .03), (hl + .20, sg * (hw + .30), He + .03), .20, .11, (0, 0, 1), rng, col=(.88, .85, .80))
    # tie beam and the plank gable above it
    st.pole(g, "Driftwood", (hl - .02, -ow + .15, He + .10), (hl - .02, ow - .15, He + .12), .11, rng, r1=.095, sides=14, wob=.14, col=(.95, .92, .88), tmat="EndGrain")
    at = R.At((hl + .06, 0, He + .14), (1, 0, 0))
    un = lambda x: zr - .24 - (He + .14) - abs(x) * zu  # noqa: E731
    gable_boards(g, rng, at, -(hw + .25), hw + .25, lambda x: rng.uniform(-.13, -.075), lambda x: max(un(x), .0), col=(.72, 1.0), w=(.15, .25), gap=.016)
    for sg in (-1, 1):
        a = np.array([hl + .30, sg * .0, zr - .16]); b = np.array([hl + .30, sg * (hw + Tw * .80), zr - .16 - (hw + Tw * .80) * zu])
        st.board(g, GB, a, b, .18, .034, (1, 0, 0), rng, col=st.wood_tint(rng, .75, .95), nw=5)
    # the slip: logs half sunk, worn by keels; beach stones run in under the roof and thin out up the grass
    for x in np.arange(-hl + .7, hl + 2.5, .92):
        w = .78 if x < hl else 1.0
        st.pole(g, "Driftwood", (x + rng.normal(0, .05), -w, .015 + rng.normal(0, .01)), (x + rng.normal(0, .05), w, .02), .062, rng, sides=10, wob=.16, col=st.wood_tint(rng, .8, 1.0), tmat="EndGrain")
    T.earth(g, rng, [((-hl + .3, 0), (hl + 2.2, 0), hw - .35), ((hl + 1.2, 0), (hl + 3.0, 0), 1.15)], seed=sid, mat="ST_Shingle", fade=1.1, tufts=.8, mask=lambda q: np.where(((q[..., 0] < hl) & (np.abs(q[..., 1]) > hw + .12)) | (q[..., 0] < -hl + Tw / 2 + .06), 0, 1))
    g.wear[-1] = (g.wear[-1][0], [((-hl + Tw / 2 + hw - .35, 0), (hl + 2.2, 0), hw - .35)] + g.wear[-1][1][1:], g.wear[-1][2])      # the ground stroke must not come out behind the back wall
    for _ in range(330):                                                       # beach pebbles
        x, y = hl + rng.uniform(-3.0, 4.2), rng.normal(0, .95)
        if abs(y) < hw - .1:
            X.loose(g, (x, y), rng.uniform(.035, .11), rng, mix, z=.012, sink=.2, kinds=(0, 2, 3), lod=3)
    for _ in range(46):
        x, y = hl + rng.uniform(.2, 3.8), rng.normal(0, 1.1)
        X.loose(g, (x, y), rng.uniform(.06, .24), rng, mix, z=.0, sink=.25, kinds=(0, 2, 3))
    if boat:                                                                   # the same faering as in the harbour, drawn up on the logs
        g.join(BO.get("faering").moved(st.rotz(.02) @ np.array([[1, 0, 0], [0, np.cos(.06), -np.sin(.06)], [0, np.sin(.06), np.cos(.06)]]), (1.0, 0, .11)))
        for sg in (-1, 1):                                                     # chocks
            X.loose(g, (.9, sg * .52), .28, rng, mix, z=.0, sink=.05, lod=1)
    else:
        R.tub(g, R.At((-hl + 1.2, -hw + .55, 0), (1, 0, 0)), rng, r=.25, h=.62)
        for k in range(3):                                                    # coiled rope
            a = np.linspace(0, 6.283 * 4, 90)
            st.rope(g, np.stack([-hl + 2.3 + np.cos(a) * (.24 - a * .003), -hw + .5 + np.sin(a) * (.24 - a * .003), .05 + a * .003 + k * .055], 1), .026, "TarredRope", 7, .95)
    for k in range(3 + boat):                                                 # oars on pegs along the wall
        y, z = hw - .12 - k * .05, .92 + k * .11
        st.pole(g, "SilverPine", (-hl + 1.4 + k * .12, y, z), (hl - 1.7 + k * .1, y - .02, z + .05), .025, rng, r1=.028, sides=9)
        st.board(g, "SilverPine", (hl - 1.75 + k * .1, y, z + .05), (hl - 1.05 + k * .1, y, z + .055), .13, .02, (0, 1, 0), rng, taper=(.5, 1))
    for x in (-hl + 1.9, hl - 2.4):
        for k in range(3 + boat):
            st.pole(g, "LogBarkless", (x, hw + .06, .88 + k * .11), (x, hw - .34, .92 + k * .11), .014, rng, sides=6, n=4)
    s = np.linspace(0, cl.L, 400)
    p, _, o = cl.at(s)
    T.foot(g, rng, p + o * (Tw / 2), o, 1.0, .19, nettles=.12, avoid=lambda q: q[:, 0] > hl - .1)
    finish(g, name, "+x", door=(hl + .6, 0, 0), ridge=zr)


def dyke(g, rng, pts, H=1.28, hw=.42, seed=0, cap=True, ends=(True, True), mix=None, F=None, feet=True, bat=.11, capL=1.0, size=.30, dens=1.25):
    """Double drystone dyke with sods along the top; a free end is a built end, long and short stones by turns through both faces."""
    p = Path(pts)
    nz = st.Noise(330 + seed)
    h = lambda s: H + .06 * nz(np.column_stack([np.asarray(s, float), 0 * np.asarray(s, float) + seed]), .55, 2)  # noqa: E731
    ob = {1: [], -1: []}
    for e, on in enumerate(ends):
        if not on:
            continue
        s_ = 0.0 if e == 0 else p.L
        c, t, n = (v[0] for v in p.at(np.array([s_])))
        into = t if e == 0 else -t
        ht = float(h(np.array([s_]))[0])
        sides = []
        for sk in (1, -1):
            q = X.quoins(g, c + n * sk * hw, into, -n * sk, -.08, ht, rng, mix, bat, first=(e + (sk > 0)) % 2, long=(.46, .74), short=(.24, .34), h=(.15, .27), maxv=hw * 1.15)
            ob[sk] += [((0, l + bat * z0) if e == 0 else (p.L - l - bat * z0, p.L)) + (z0, z1) for l, d, z0, z1 in q]
            sides.append((sk, q))
        q_ = Path([c + n * hw, c - n * hw])
        sg = 1 if q_.nn[0] @ -into > 0 else -1
        fl = (lambda s: s) if sg > 0 else (lambda s: q_.L - s)
        ob2 = []
        for sk, q in sides:
            ob2 += [tuple(sorted((fl(0 if sk > 0 else q_.L), fl(bat * z0 + d if sk > 0 else q_.L - bat * z0 - d)))) + (z0, z1) for l, d, z0, z1 in q]
        E = X.Face(q_.L, ht, rng, obst=ob2, blocked=[], tries=90, size=lambda z: (.28, .2), maxh=.28)
        E.build(g, X.OnPath(q_, 0, bat, sg), rng, mix, depth=(.20, .3))
        X.core(g, X.OnPath(q_, 0, bat, sg), q_.L, ht - .03, rng, back=.30, inset=.10 + bat * ht)
    for sg in (1, -1):
        f = h if sg > 0 else (lambda s: h(p.L - np.asarray(s, float)))
        o = ob[sg] if sg > 0 else [(p.L - b, p.L - a, z0, z1) for a, b, z0, z1 in ob[sg]]
        F_ = X.Face(p.L, f, rng, obst=o, size=lambda z: (size * 1.45, .28) if z < .3 else (size, .2), maxh=.32, big=.15)
        pl = X.OnPath(p, hw, bat, sg)
        F_.build(g, pl, rng, mix, depth=(.24, .36))
        X.core(g, pl, p.L, lambda s: f(s) - .03, rng, back=.20, inset=.28)
    if cap:
        turf_cap(g, rng, p, hw - bat * H + .02, lambda s: h(s) - .02, dens=dens, L=capL, thick=.13, seed=seed, F=F)
    if feet:
        for sg in (1, -1):
            c, _, n = p.at(np.linspace(0, p.L, 200))
            T.foot(g, rng, c + n * sg * hw * .97, n * sg, 1.05, .20, nettles=.22 if sg > 0 else .1)
    return p, h


def garth_a(name="garth_a"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    mix = X.Mix(X.GN, ["ST_Basalt"], seed=51, top=1.4, odds=.03, crust=.54)
    y = np.linspace(-4, 4, 30)
    dyke(g, rng, np.stack([.12 * np.sin(np.pi * (y + 4) / 8), y], 1), 1.26, .47, 1, mix=mix)
    for _ in range(9):
        sg = rng.choice([-1, 1])
        X.loose(g, (sg * rng.uniform(.58, .78), rng.uniform(-3.8, 3.8)), rng.uniform(.10, .30), rng, mix, sink=.25)
    finish(g, name, "+x", ridge=1.5)


def garth_b(name="garth_b"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    mix = X.Mix(X.GN, ["ST_Basalt"], seed=52, top=1.4, odds=.03, crust=.54)
    gw = 2.0
    for sg in (-1, 1):
        a, b = sg * 4.0, sg * (gw / 2 + .30)
        dyke(g, rng, [(0, min(a, b)), (0, max(a, b))], 1.24, .47, 3 + sg, mix=mix)
    L = X.lib()
    posts = {}
    for sg, hh, w in ((-1, 1.92, .30), (1, 1.80, .34)):                                # standing stones for posts
        i = X.upright(rng)
        M = st.frame(x=(rng.normal(0, .02), rng.normal(0, .02), 1), z=(1, 0, 0))
        X.put(g, i, 0, np.array([hh + .15, w / np.ptp(L[f"p{i}_0"][:, 1]), .30 / L["H"][i]]), M, np.array([0, sg * (gw / 2 + .13), hh / 2 - .08]), rng, mat=("ST_GneissCrust", np.array([.95, .95, .92])))
        posts[sg] = g.p["ST_GneissCrust"][-1][0]
    g0, g1 = -gw / 2 + .10, gw / 2 - .06                                                # the hurdle
    sg_ = lambda y: -.045 * (y - g0) / (g1 - g0)  # it hangs a little  # noqa: E731
    for y in (g0, g1):
        st.pole(g, "Driftwood", (.0, y, .07 + sg_(y)), (.0, y + rng.normal(0, .02), 1.24 + sg_(y)), .043, rng, sides=10, col=st.wood_tint(rng, .8, 1.0), tmat="EndGrain")
    for z in (.21, .44, .67, .90, 1.13):
        st.board(g, GB, (.045 + rng.normal(0, .004), g0 - .07, z + sg_(g0) + rng.normal(0, .012)), (.045, g1 + .07, z + sg_(g1) + rng.normal(0, .012)), .085, .024, (1, 0, 0), rng, col=st.wood_tint(rng, .75, 1.0), dirt=R.low_dirt())
    st.board(g, GB, (.072, g0 + .02, .17), (.072, g1 - .03, 1.12), .08, .022, (1, 0, 0), rng, col=(.95, .93, .88))
    for y in (g0, g1):
        for z in (.21, .44, .67, .90, 1.13):
            st.tube(g, "SilverPine", [(-.05, y, z + sg_(y)), (.085, y, z + sg_(y))], .011, 7, .75)
    own = M_.fork(rng)
    for z in (.335, 1.03):                                                                # hide-rope hinges: taut round the stone and the stile together
        M_.lash(g, own, (0, 0, z), M_.around(posts[-1], z, extra=[M_.circle(.046, (0, g0))]), (1, 0, 0), (0, 1, 0), 4, .020, "TarredRope", (.95, .95, .95), tail=.13)
    st.pole(g, "LogBarkless", (.06, g1 - .10, .80), (.05, g1 + .26, .83), .018, rng, sides=8, n=4)
    lp = np.array([(.09, g1 + .02), (.09, g1 + .30)])                                      # the latch pole slides in a loop round the other stone
    M_.lash(g, own, (0, 0, .825), M_.around(posts[1], .825, extra=[lp, lp + [0.0, .02]]), (1, 0, 0), (0, 1, 0), 2, .014, tail=.12)
    T.earth(g, rng, [((-1.7, .1), (1.8, -.1), .42)], seed=6, fade=.8)
    R.flags(g, [(-.45, .1), (.12, -.2), (.55, .25)], rng, (.4, .6), .13, .004, mix)
    for _ in range(6):
        X.loose(g, (rng.choice([-1, 1]) * rng.uniform(.6, .8), rng.uniform(1.3, 3.8) * rng.choice([-1, 1])), rng.uniform(.1, .24), rng, mix, sink=.25)
    finish(g, name, "+x", door=(.6, 0, 0), ridge=1.92)


# ---------------------------------------------------------------------------------------------------------------- cairns
class Cone:
    """Wall-face coordinates on a cone: s is arc length at radius r0; r(z) the radius of the face at height z."""

    def __init__(self, r, z0=0.0, rref=None, c=(0, 0)):
        self.r, self.z0, self.c = r, z0, np.asarray(c, float)
        self.r0 = rref or float(r(np.array([z0]))[0])

    def __call__(self, s, y, z):
        a = np.asarray(s) / self.r0
        R_ = self.r(np.maximum(z, 0)) + y
        return np.column_stack([self.c[0] + np.cos(a) * R_, self.c[1] + np.sin(a) * R_, z])

    def turn(self, s, y, z, n):
        a = np.asarray(s) / self.r0
        e = (self.r(np.maximum(z, 0) + .05) - self.r(np.maximum(z - .05, 0))) / .1
        T_ = np.column_stack([-np.sin(a), np.cos(a), 0 * a])
        N_ = norm(np.column_stack([np.cos(a), np.sin(a), -e]))
        U_ = np.cross(N_, T_)
        U_ = np.where(U_[:, 2:] < 0, -U_, U_)
        return norm(T_ * n[:, :1] + N_ * n[:, 1:2] + U_ * n[:, 2:])


def cone_wall(g, rng, r, z0, z1, band=.9, mix=None, size=None, maxh=.34, tries=150, depth=(.3, .45), jut=.02, boost=0, core=.2, pins=True, big=.12, c=(0, 0), shade=None, base=None, lodf=None, cell=.01, pin_boost=0, cres=.12, cone=None):
    """Laid stone round a cone, in bands that hand their ragged top on to the next, so that no line shows."""
    z = z0
    sky = base
    while z < z1 - .05:
        zt = min(z + band, z1)
        if z1 - zt < band * .4:
            zt = z1
        pl = (cone or Cone)(r, (z + zt) / 2, c=c)
        L = 2 * np.pi * pl.r0
        b = None
        if sky is not None:
            t0 = (np.arange(len(sky)) + .5) / len(sky)
            b = (lambda s, L=L, sky=sky, t0=t0: np.interp(np.asarray(s) / L, t0, sky, period=1))
        F = X.Face(L, zt, rng, closed=True, base=b if b else z0 - .1, size=size, maxh=maxh, tries=tries, big=big, cell=cell)
        F.pin_boost = pin_boost
        if pin_boost:
            F.cull = .15
        if zt >= z1:
            F.open_top = zt - .30
        F.build(g, pl, rng, mix, depth=depth, boost=boost if lodf is None else lodf(z), pins=pins, shade=shade)
        if core:
            X.core(g, pl, L, zt + .02, rng, back=core, closed=True, z0=max(z - .3, z0 - .1), res=cres)
        sky = np.minimum(F.sky, zt + .3)
        z = zt
    return sky


def cairn_a(name="cairn_a"):
    """Waymarker: a man-high pile of field stones with a pointer on top, an offering slab before it."""
    rng = np.random.default_rng(zlib.crc32(b"cairn_a/3"))
    g = Geo()
    H = 2.5
    mix = X.Mix(X.GN, ["ST_Basalt"], seed=61, top=2.2, odds=.02, crust=.56)
    prof = PchipInterpolator([0, .3, .9, 1.6, 2.0, 2.25], [1.27, 1.17, .93, .60, .38, .26])
    r = lambda z: prof(np.clip(z, 0, 2.25)) * 1.0  # noqa: E731
    cone_wall(g, rng, r, 0, 2.02, band=.42, size=lambda z: (.40, .3) if z < .5 else (.31, .2), maxh=.30, depth=(.30, .42), jut=.045, core=.24, big=.2, mix=mix)
    for k in range(8):                                                                    # the crown, loosely laid
        a = k * 2.4
        X.loose(g, np.array([np.cos(a), np.sin(a)]) * rng.uniform(.06, .24), rng.uniform(.22, .34), rng, mix, z=1.93 + .02 * k, sink=.15)
    L = X.lib()
    i = rng.choice(np.where(L["K"] == 2)[0])
    M = st.frame(x=(.05, .04, 1), z=(1, .3, 0))
    own = M_.fork(rng, lambda q: X.put(q, i, 0, np.array([.62, .30, .24 / L["H"][i]]), M, np.array([.02, 0, 2.20]), rng, mat=("ST_GneissCrust", np.array([.95, .95, .92]))))
    cap = np.where((L["K"][:L["n0"]] == 0) & (L["H"][:L["n0"]] > .36) & (L["H"][:L["n0"]] < .55))[0]                     # a blunt slab on end, wedged
    i = int(own.choice(cap)); p0 = L[f"p{i}_0"]
    M = st.frame(x=(.07, .05, 1), z=(1, .3, 0))
    X.put(g, i, 0, np.array([.47, .40 / np.ptp(p0[:, 1]), .25 / L["H"][i]]), M, np.array([.02, 0, 2.22]), own, mat=("ST_GneissCrust", np.array([.95, .95, .92])))
    for k in range(4):
        t = .5 + k * 1.571
        X.loose(g, (.02 + np.cos(t) * .17, np.sin(t) * .20), own.uniform(.17, .23), own, mix, z=2.07, sink=.10)
    for y in (-.27, .27):
        X.loose(g, (1.74, y), .30, rng, mix, z=-.03, sink=.08, flat=.8, lod=1)
    R.slab(g, (1.75, 0), .86, .62, .12, rng, .225, np.pi / 2 + .05, tilt=.012, mix=mix)
    for q, w in (((1.66, .12), .07), ((1.80, -.10), .05), ((1.86, .16), .06), ((1.72, -.22), .045)):   # small white pebbles left on it
        X.loose(g, q, w, rng, z=.285, sink=.05, mat=("WhaleBone", np.array([1, 1, 1.0])), kinds=(3,), lod=3)
    for _ in range(16):
        a, d = rng.random() * 6.283, rng.uniform(1.28, 1.95)
        if not (np.cos(a) * d > 1.2 and abs(np.sin(a) * d) < .6):
            X.loose(g, (np.cos(a) * d, np.sin(a) * d), rng.uniform(.10, .34), rng, mix, sink=.3)
    a = np.linspace(0, 6.283, 90)
    o = np.stack([np.cos(a), np.sin(a)], 1)
    T.foot(g, rng, o * 1.22, o, 1.0, .19)
    finish(g, name, "+x", ridge=H)


def cairn_b(name="cairn_b"):
    """The settlement's beacon: a 5 m coursed cone, step stones up its front, a paved top with a ring of set stones round the ash of old fires."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    BO._all()
    mix = X.Mix(X.GN, ["ST_Basalt"], seed=62, top=4.5, odds=.03, crust=.50)
    Ht = 4.95
    r = lambda z: 1.15 + 1.38 * np.clip(1 - np.asarray(z, float) / Ht, 0, 1) ** 1.25  # noqa: E731
    lee = np.radians(200)

    def soot(P):
        a = np.arctan2(P[:, 1], P[:, 0])
        k = smooth(P[:, 2], Ht - 1.6, Ht - .1) * np.clip(.35 + np.cos(a - lee), 0, 1)
        return 1 - .50 * np.clip(k + .25 * st.NZ(P, 2.2, 3) * (k > .02), 0, 1)
    cone_wall(g, rng, r, 0, Ht, band=.62, size=lambda z: (.46, .32) if z < .5 else (.36, .24), maxh=.31, depth=(.32, .46), big=.16, shade=soot, mix=mix)
    pav(g, rng, (0, 0), 1.10, Ht + .02, size=.42, yaw=.4, mix=mix, earth=False, grass=.3, hole=.40)
    L = X.lib()
    ks = np.where((L["K"][:L["n0"]] == 0) & (L["H"][:L["n0"]] < .62))[0]
    n = 8                                                                                   # a kerb of set stones, each its own share of the ring
    ed = np.cumsum(rng.uniform(.82, 1.18, n)); ed = ed / ed[-1] * 2 * np.pi
    inner = lambda p, P: 1 - .62 * (1 - smooth(np.hypot(P[:, 0], P[:, 1]), .52, .72))  # noqa: E731
    for k in range(n):
        a0, a1 = ed[k - 1] - (2 * np.pi if k == 0 else 0), ed[k]
        a = (a0 + a1) / 2
        o = np.array([np.cos(a), np.sin(a), 0]); R_ = .66
        w = 2 * R_ * np.sin((a1 - a0) / 2) - .015
        i = int(rng.choice(ks)); p0 = L[f"p{i}_0"]
        M = st.frame(x=(-o[1], o[0], rng.normal(0, .04)), z=norm(np.array([o[0] * .16, o[1] * .16, 1])))
        h = rng.uniform(.25, .34)
        X.put(g, i, 0, np.array([w, .24 / np.ptp(p0[:, 1]), h / L["H"][i]]), M, o * R_ + [0, 0, Ht + h * .5 - .03], rng, mix, shade=inner)
    R.heap(g, (0, 0), .56, .10, rng, mat="AshCharcoal", res=.03, seed=4, amp=.03, z=Ht + .04)
    for k in range(9):                                                                       # charred ends of driftwood
        a, l_ = rng.random() * 6.28, rng.uniform(.13, .30)
        o = np.array([np.cos(a), np.sin(a), 0]); p0 = np.array([rng.normal(0, .15), rng.normal(0, .15), Ht + .15 + .014 * k])
        st.pole(g, "HB_Coals", p0 - o * l_ - [0, 0, rng.uniform(0, .05)], p0 + o * l_, rng.uniform(.016, .034), rng, sides=9, col=(.95, .95, .95), wob=.5, tmat="HB_Coals")
    for k in range(40):
        q = rng.normal(0, .20, 2)
        X.loose(g, q, rng.uniform(.02, .055), rng, z=Ht + .10 + .04 * rng.random(), mat=("HB_Coals", np.ones(3)), lod=3)
    for i_, z in enumerate((.55, 1.15, 1.75, 2.35, 2.95, 3.55, 4.15)):                       # step stones
        a = np.radians(-24 + i_ * 9)
        o = np.array([np.cos(a), np.sin(a)])
        R.slab(g, o * (r(z) + .10), .80, .50, .15, rng, z + .07, a, mix, tilt=.02)
    for _ in range(18):
        a, d = rng.random() * 6.283, rng.uniform(2.6, 3.35)
        X.loose(g, (np.cos(a) * d, np.sin(a) * d), rng.uniform(.10, .38), rng, mix, sink=.3)
    a = np.linspace(0, 6.283, 160)
    o = np.stack([np.cos(a), np.sin(a)], 1)
    T.foot(g, rng, o * 2.50, o, 1.0, .20, nettles=.15, avoid=lambda q: (q[:, 0] > 2.2) & (np.abs(q[:, 1] + .9) < .6))
    T.earth(g, rng, [((2.5, -1.0), (3.6, -1.4), .38)], seed=62, fade=.8)
    t, z = rng.normal(2.2, .9, 10), rng.uniform(.1, 2.2, 10)
    T.cushions(g, rng, np.stack([np.cos(t) * (r(z) + .0), np.sin(t) * r(z), z], 1), norm(np.stack([np.cos(t), np.sin(t), 0 * t + .8], 1)), (.4, .8))
    finish(g, name, "+x", fire=(0, 0, 5.2), ridge=5.25)


def austrvarda_a(name="austrvarda_a"):
    """Austrvarda: 37 m of dry stone on a base 48 m across, stepped by a corbelled ledge every 6.2 m; a turfed terrace round its foot, a timber
    walkway winding one and a half turns to the top, an iron basket on a mast. Cold: no soot, no fire. Stones are laid at 1/K scale, then enlarged."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    X.coarse()
    H, R0, R1, STEP, LEDGE, K, Ht = 37.0, 24.0, 5.0, 6.2, .32, 2.6, 1.15
    smo = lambda z: R1 + (R0 - R1) * np.clip(1 - np.asarray(z, float) / H, 0, 1) ** 1.15  # noqa: E731
    tier = lambda k: (lambda z: smo(z) + LEDGE * (1 - (np.asarray(z, float) - k * STEP) / STEP))  # noqa: E731
    r_fn = lambda z: smo(z) + LEDGE * (1 - (np.asarray(z, float) % STEP) / STEP)  # noqa: E731
    nz = st.Noise(71)
    n2 = st.Noise(72)

    def ledge(a, k):                                                      # how far the ledge of tier k still stands out at angle a: stones have gone from it
        q = np.stack([np.cos(a) * 7, np.sin(a) * 7, 0 * a + 5 * k], -1)
        return np.clip(.95 + .9 * n2(q, 1.0, 3), .12, 1.35)

    def weather(P):                                                      # broad damp streaks and pale dry shoulders over the whole height
        a = np.arctan2(P[:, 1], P[:, 0])
        q = np.stack([np.cos(a) * 9, np.sin(a) * 9, P[:, 2] * .05 * K], 1)
        f = nz(q, .8, 3)
        q2 = np.stack([np.cos(a) * 3, np.sin(a) * 3, P[:, 2] * .10 * K], 1)
        return np.clip(.97 + .10 * f, .7, 1.05)[:, None] * (1 + np.clip(n2(q2, 1.0, 2), -.6, .6)[:, None] * np.array([.05, .0, -.07]))
    w = Geo()
    dark = X.Mix(X.BA, ["ST_Gneiss", "ST_GneissCrust"], seed=71, top=9.0, odds=.10, crust=.46, warm=.035)

    class Tier(Cone):                                                       # a cone whose foot stands out unevenly
        def __init__(self, r, z0=0.0, rref=None, c=(0, 0), k=0):
            super().__init__(r, z0, rref, c)
            self.k = k

        def __call__(self, s, y, z):
            a = np.asarray(s) / self.r0
            z = np.asarray(z, float)
            L_ = LEDGE * (1 - (z * K - self.k * STEP) / STEP) * (ledge(a, self.k) - 1) * (self.k > 0) / K
            R_ = self.r(np.maximum(z, 0)) + y + L_
            return np.column_stack([np.cos(a) * R_, np.sin(a) * R_, z - .06 * (1 - ledge(a, self.k)) * (self.k > 0) * 0])
    for k in range(6):
        z0, z1 = k * STEP, min((k + 1) * STEP, H)
        if k == 0:
            z0 = .55
        f = tier(k)
        cone_wall(w, rng, lambda z, f=f: f(np.asarray(z) * K) / K, z0 / K, z1 / K, band=.80, mix=dark, size=lambda z: (.42, .33) if z < .6 else (.33, .27), maxh=.29, tries=120, depth=(.20, .28), boost=1 if k < 1 else 2 + (k > 2), pin_boost=1, cres=.4,
                  pins=k < 2, core=.12, big=.18, shade=weather, cone=lambda *q, k=k, **kw: Tier(*q, k=k, **kw))
    for m in w.p:                                                         # back to full size, the texture with it
        w.p[m] = [(q[0] * K, q[1], q[2] * K) + tuple(q[3:]) for q in w.p[m]]
    g.join(w)
    # loose blocks lying on the ledges, slipped from above
    for k in range(1, 6):
        for _ in range(int(9 - k)):
            a = rng.random() * 6.283
            X.loose(g, np.array([np.cos(a), np.sin(a)]) * (smo(k * STEP) + .16), rng.uniform(.35, .8), rng, dark, z=k * STEP - .06, sink=.12, yaw=a + 1.57 + rng.normal(0, .3), lod=1)
    F_ = T.Sward(71)
    # corbelled ledges carry grass and moss
    for k in range(1, 6):
        a = rng.random(int(smo(k * STEP) * 60)) * 6.283
        a = a[nz(np.stack([np.cos(a) * 6, np.sin(a) * 6, 0 * a + k], 1), .9, 2) > .12]
        r = smo(k * STEP) + LEDGE * ledge(a, k) - .10
        q = np.stack([np.cos(a) * r, np.sin(a) * r, np.full(len(a), k * STEP + .0)], 1) + rng.normal(0, .04, (len(a), 3))
        T.fringe(g, rng, q, np.stack([np.cos(a), np.sin(a)], 1), 4, .30, .008, dead=.45)
    # terrace
    Ra = R0 + 1.2
    t = np.linspace(0, 2 * np.pi, 1400)[:-1]
    ring = lambda r: np.stack([np.cos(t) * r, np.sin(t) * r], 1)  # noqa: E731
    pt = Path(ring(Ra + 1.25), True)
    phi0 = np.radians(-8.0)
    phis = phi0 - .16
    ss = (phis % (2 * np.pi)) / (2 * np.pi) * pt.L
    h = lambda s: Ht - .10 + .05 * nz(np.column_stack([np.cos(s / pt.L * 6.283), np.sin(s / pt.L * 6.283)]) * 26, 1, 2)  # noqa: E731
    F = X.Face(pt.L, h, rng, closed=True, size=lambda z: (.52, .3), maxh=.36, tries=90, big=.2)
    pl = X.OnPath(pt, 0, .12)
    F.pin_boost, F.cull = 1, .20
    F.build(g, pl, rng, dark, boost=2)
    X.core(g, pl, pt.L, lambda s: h(s) - .02, rng, back=.2, closed=True, res=.25)
    rr = np.linspace(R0 - 1.0, Ra + 1.17, 26)
    A, Rr = np.meshgrid(np.linspace(0, 2 * np.pi, 900), rr, indexing="ij")
    q = np.stack([np.cos(A) * Rr, np.sin(A) * Rr], -1)
    Pt = np.concatenate([q, (Ht + .10 + .10 * nz(q, .5, 3) - .10 * smooth(Rr, Ra + .7, Ra + 1.2) + .12 * smooth(-Rr, -R0 - .7, -R0 + .1))[..., None]], -1)
    S, N, _ = T.sod_sheet(g, rng, Pt, F=F_, amp=1.0, d=.085, wrap=True)
    E = S[:, -1]
    T.sod_edge(g, rng, E, norm(E[:, :2]), h=.17, seed=4, layer=(.07, .10), fr=.7)
    T.lip(g, rng, E, norm(E[:, :2]), L=.26, per=70, wide=1.7)
    # the worn way up to the walkway stays open
    T.grow(g, rng, S, F_, .8, lambda p: np.abs(np.arctan2(p[:, 1], p[:, 0]) - phis) * Ra > .8, L=1.15, wide=3.0, mat=True)
    # steps up the terrace
    o = np.array([np.cos(phis), np.sin(phis)])
    for k in range(5):
        hk = (k + 1) * (Ht + .06) / 5
        r = Ra + 1.05 + .40 * (4 - k)
        for j in range(1):
            R.slab(g, o * (r + .14), 1.55, .66, .22, rng, hk - .10, phis + np.pi / 2, dark, tilt=.01)
        for sg in (-1, 1):
            X.loose(g, o * (r + .1) + np.array([-o[1], o[0]]) * sg * .62, .52, rng, dark, z=max(0, hk - .62), sink=.05, lod=1)
    # fallen stones: mostly slabs and wedges, half grown in, in a few places where the face let go
    spots = rng.random(5) * 6.283
    for _ in range(80):
        a = rng.choice(spots) + rng.normal(0, .16) if rng.random() < .7 else rng.random() * 6.283
        d = Ra + 1.9 + 5.2 * rng.random() ** 2.4
        if abs(np.arctan2(np.sin(a - phis), np.cos(a - phis))) * d < 1.8:
            continue
        X.loose(g, (np.cos(a) * d, np.sin(a) * d), rng.uniform(.16, .5) + .6 * rng.random() ** 5, rng, dark, sink=rng.uniform(.3, .55), kinds=(1, 2))
    a = np.linspace(0, 2 * np.pi, 1200)
    o2 = np.stack([np.cos(a), np.sin(a)], 1)
    T.foot(g, rng, o2 * (Ra + 1.26), o2, .55, .30, nettles=.05, avoid=lambda q: np.abs(np.arctan2(q[:, 1], q[:, 0]) - phis) * Ra < .9)
    # the top: paving and a kerb with a gap where the walkway lands
    turns, width, zw0 = 1.5, 1.8, Ht + .42
    walk = lambda u: (phi0 + 2 * np.pi * turns * u, zw0 + (H - zw0) * u)  # noqa: E731
    pav(g, rng, (0, 0), R1 - .05, H - .02, size=.55, yaw=.4, grass=.5, earth=False, mix=dark)
    land = walk(1.0)[0]
    for a in np.arange(0, 6.283, .125):
        if abs(np.arctan2(np.sin(a - land), np.cos(a - land))) > .40:
            for lay in range(2):
                X.loose(g, np.array([np.cos(a), np.sin(a)]) * (R1 - .15 + rng.normal(0, .03)), rng.uniform(.55, .72), rng, dark, z=H - .02 + lay * .21, sink=.05, yaw=a + np.pi / 2 + rng.normal(0, .1), flat=.75, lod=1)
    # mast and basket, wrought iron, cold
    zb, zt = H + 1.32, H + 2.6
    I = "HammeredIron"
    st.tube(g, I, [(0, 0, H - .1), (0, 0, H + .6), (0, 0, zb + .02)], .075, 14, .8)
    for k in range(9):
        a = k * .698
        X.loose(g, (np.cos(a) * .42, np.sin(a) * .42), rng.uniform(.4, .55), rng, dark, z=H - .02, sink=.05)
    bar = lambda pts, r_: st.tube(g, I, pts, r_, 6, rng.uniform(.65, .95), wob=.08)  # noqa: E731
    for i in range(4):
        a = np.pi / 4 + i * np.pi / 2
        o3 = np.array([np.cos(a), np.sin(a), 0])
        bar([o3 * .85 + [0, 0, H], o3 * .42 + [0, 0, H + .52], o3 * .06 + [0, 0, zb - .28]], .022)
    rb, rt = .6, 1.25
    c = np.linspace(0, 2 * np.pi, 49)
    for z, r in ((zb, rb), (zb + .42, (rb + rt) / 2 + .03), (zt, rt)):
        for dz in (-.018, .018):
            bar(np.stack([np.cos(c) * r, np.sin(c) * r, z + dz + .006 * np.sin(c * 5)], 1), .019)
    for i in range(14):
        a = 2 * np.pi * i / 14
        t_ = np.linspace(0, 1.04, 8)
        r = rb + (rt - rb) * t_ ** .8
        bar(np.stack([np.cos(a) * r, np.sin(a) * r, zb + (zt - zb) * t_], 1), .017)
    for i in range(6):
        a = np.pi * i / 6
        bar([(np.cos(a) * rb, np.sin(a) * rb, zb), (0, 0, zb + .01 * i), (-np.cos(a) * rb, -np.sin(a) * rb, zb)], .016)
    # the walkway
    u = np.linspace(0, 1, 400)
    Lm = float(np.sum(2 * np.pi * turns * (r_fn(walk(u)[1]) + width / 2)) / 400)
    nb = int(Lm / 1.45)
    tops, mids = [], []
    for i in range(nb + 1):
        a, z = walk(i / nb)
        o3 = np.array([np.cos(a), np.sin(a), 0]); r = float(r_fn(z)); up = np.array([0, 0, 1.0])
        zb_ = z - .17
        st.beam(g, "LogBarkless", o3 * (r - .5) + up * zb_, o3 * (r + width + .16 + rng.uniform(0, .1)) + up * zb_, .17, .19, up, rng, nl=7, col=st.wood_tint(rng, .75, .95))
        zs = max(Ht + .1, zb_ - 1.05)
        st.pole(g, "LogBarkless", o3 * (r + width * .78) + up * (zb_ - .06), o3 * (float(r_fn(zs)) - .15) + up * zs, .062, rng, sides=8, n=4, col=st.wood_tint(rng, .75, .95))
        p = o3 * (r + width + .04)
        st.pole(g, "Driftwood", p + up * (z - .38), p + up * (z + 1.06) + rng.normal(0, .02, 3), .05, rng, r1=.042, sides=9, n=5, col=st.wood_tint(rng, .8, 1.0))
        tops.append(p + up * (z + .97)); mids.append(p + up * (z + .50))
        for zz in (.97, .50):
            c = np.linspace(0, 6.283, 10)
            st.rope(g, p + np.stack([np.cos(c) * .056, np.sin(c) * .056, z + zz + .012 * np.sin(c * 2)], 1), .024, "HempRope", 5, (.9, .84, .74))
    n_ = int(Lm / .205)
    for i in range(n_):
        a, z = walk((i + .5) / n_)
        o3 = np.array([np.cos(a), np.sin(a), 0]); r = float(r_fn(z))
        tg = np.array([-o3[1], o3[0], (H - zw0) / Lm])
        up = norm(np.cross(o3, tg))
        a0, a1 = o3 * (r - .02) + [0, 0, z - .04], o3 * (r + width + rng.normal(0, .035)) + [0, 0, z - .04 + rng.normal(0, .008)]
        st.board(g, GB, a0, a1, .19 * rng.uniform(.88, 1.0), .046, up, rng, nl=5, nw=3, col=st.wood_tint(rng, .72, 1.0))
    for line in (tops, mids):
        q = [line[0][None]]
        for a_, b_ in zip(line, line[1:]):
            q.append(st.catenary(a_, b_, .07, 6)[1:])
        st.rope(g, np.vstack(q), .030, "HempRope", 6, (.9, .84, .74))
    d = o * (Ra + 3.5)
    finish(g, name, "+x", fire=(0, 0, zb + .2), door=(d[0], d[1], 0), ridge=H)


def pav(g, rng, c, r, z, size=.6, yaw=.3, hole=None, grass=1.0, mix=None, lod=1, earth=True, thick=(.14, .2), L=.09, ragged=0.0, gone=0.0, keep=None):
    """Paving: the waller at work on its back. Tight irregular flags, earth and turf in the joints. ragged: how far (m) the edge of the floor wanders
    in and out; gone: share of flags that have sunk away or been taken, turf in their place; keep(q): where the feet go nothing is missing."""
    W = 2 * (r + ragged) + .1
    m = W / 2
    nz = st.Noise(int(rng.integers(9e5)))
    M = st.rotz(yaw)
    c = np.asarray(c, float)
    Rm = r + ragged
    arc = lambda s: np.sqrt(np.maximum(Rm * Rm - (np.asarray(s) - m) ** 2, 0))  # noqa: E731
    F = X.Face(W, lambda s: m + arc(s), rng, base=lambda s: m - arc(s), size=lambda _z: (size, .3), maxh=size * .95, big=.2, tries=170, slabby=.2, cell=.012)

    class Flat:
        flat = True

        def __call__(self, s, y, zz):
            q = np.column_stack([np.asarray(s) - m, np.asarray(zz) - m]) @ M[:2, :2].T + c[:2]
            return np.column_stack([q, z + np.asarray(y) + .018 * nz(q, .6, 2)])

        def turn(self, s, y, zz, n):
            q = np.column_stack([n[:, 0], n[:, 2]]) @ M[:2, :2].T
            return np.column_stack([q, n[:, 1]])
    pl = Flat()

    def lost(q):
        w = pl(np.array([q["s"]]), np.zeros(1), np.array([q["z"] + q.get("cz", .0)]))[0, :2]
        d = np.hypot(*(w - c[:2]))
        if hole and d < hole + q["w"] * .32:
            return True
        if ragged and d > r + ragged * .9 * float(nz(np.append(w * .55, 3)[None], 1.0, 2)[0]) - .1:
            return keep is None or not keep(w)
        return gone > 0 and (keep is None or not keep(w)) and float(nz(np.append(w * .5, 9)[None], 1.0, 2)[0]) * .5 + rng.random() * .75 > 1.05 - gone
    F.st, F.pins = [q for q in F.st if not lost(q)], [q for q in F.pins if not lost(q)]
    # where there is a stone now
    occ = np.zeros_like(F.occ)
    for q in F.st:
        a, b = int((q["s"] - q["w"] / 2) / F.c), int((q["s"] + q["w"] / 2) / F.c)
        z0, z1 = int((q["z"] - F.z0) / F.c) - 1, int((q["z"] + 2 * q["cz"] - F.z0) / F.c) + 1
        occ[max(a, 0):b, max(z0, 0):z1] = True
    k = Geo()
    F.build(k, pl, rng, mix, depth=thick, jut=.016, flat=.30, boost=lod)
    g.join(k)
    if earth:
        T.earth(g, rng, [(c[0], c[1], r * .96)], seed=11, res=.10, fade=1.3, rough=.45, tufts=.55, h=z - .02 if z < .2 else .01)
        if ragged:
            g.wear[-1] = ("ST_Earth", [((c[0], c[1]), (c[0], c[1]), r * .8)], 1.5)
    ij = np.argwhere(~occ)
    s_, z_ = (ij[:, 0] + .5) * F.c, F.z0 + (ij[:, 1] + .5) * F.c
    d = np.hypot(s_ - m, z_ - m)
    ok = d < (r + ragged * .6) * 1.03
    if hole:
        ok &= d > hole + .05
    ok &= nz(np.column_stack([s_, z_]), .5, 3) > -.15 - .5 * smooth(d, r * .7, r)
    s_, z_ = s_[ok], z_[ok]
    n = int(min(len(s_), np.pi * r * r * 190 * grass))
    if n:
        i = rng.choice(len(s_), n)
        q = pl(s_[i] + rng.normal(0, .004, n), np.full(n, -.05), z_[i] + rng.normal(0, .004, n))
        dd = rng.random(n) < .22
        T.blades(g, rng, q, rng.random(n) * 6.28, L * rng.gamma(7, 1 / 7, n), rng.uniform(.0022, .0042, n), rng.uniform(.05, .8, n), rng.uniform(.4, 1.6, n), np.where(dd, rng.choice(T.DEAD, n), rng.choice(T.GREEN, n)), 3)
    return F


def deedpost_a(name="deedpost_a"):
    """An oak post, silvered; fifty notches down its front, three scenes cut in its side with a chisel: a ship under sail, the beacon burning, a whale."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    mix = X.Mix(X.GN, ["ST_Basalt"], seed=81, odds=.05)
    lines = _carvings()
    Hp, wx, wy = 2.2, .15, .13
    t = np.linspace(0, 2 * np.pi, 8000, endpoint=False)
    e = np.stack([wx * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** (2 / 4.2), wy * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** (2 / 4.2)], 1)
    seg = np.linalg.norm(np.roll(e, -1, 0) - e, axis=1)
    # section: steps of 1.7 mm where the knife went
    den = np.where((e[:, 1] < -wy * .85) & (np.abs(e[:, 0]) < .128), 1 / .0017, np.where((e[:, 0] > wx * .85), 1 / .005, 1 / .012))
    cs = np.concatenate([[0], np.cumsum(seg * den)])
    m = int(cs[-1])
    idx = np.clip(np.searchsorted(cs, np.linspace(0, cs[-1], m, endpoint=False)), 0, 7999)
    ring = e[idx]
    per = np.concatenate([[0], np.cumsum(seg)])[idx]
    ring = np.vstack([ring, ring[:1]]); per = np.append(per, seg.sum())
    nz0 = [.32 + 1.6 * k / 49 for k in range(50)]
    zs = np.unique(np.round(np.concatenate([np.arange(-.4, .3, .03), np.arange(1.95, Hp - .05, .02), np.arange(.3, .68, .006), np.arange(.68, 1.93, .0019)]), 4))
    X_, Z = np.meshgrid(ring[:, 0], zs, indexing="ij"); Y_ = np.repeat(ring[:, 1][:, None], len(zs), 1)
    tp = (1 + .02 * np.sin(Z * 3.1)) * (1 - .06 * np.maximum(Z, 0) / Hp)
    Xq, Yq = X_ * tp, Y_ * tp
    d = np.zeros_like(X_)
    fr = X_ > wx * .93
    for k, zn in enumerate(nz0):
        hw = wy * (.74 if k % 10 == 9 else .5) * rng.uniform(.88, 1.06)
        zc = zn + rng.normal(0, .0015) + Y_ * rng.normal(0, .03)
        a = np.clip(1 - np.abs(Z - zc) / .0085, 0, 1) * np.clip((hw - np.abs(Y_)) / .012, 0, 1) * fr
        d = np.maximum(d, a * (.013 if k % 10 == 9 else .010))
    # V cuts: each stroke swells in the middle and runs out to nothing, as a chisel is rocked through it
    sd = np.where((Y_[:, 0] < -wy * .93) & (np.abs(X_[:, 0]) < .135))[0]
    if len(sd):
        xs, dc = Xq[sd], np.zeros((len(sd), len(zs)))
        lo, hi = np.searchsorted(zs, [.66, 1.95])
        xx, zz = xs[:, lo:hi], np.repeat(zs[None, lo:hi], len(sd), 0)
        wob = .0010 * st.NZ(np.stack([xx * 30, zz * 30, 0 * xx], -1), 1.0, 2)
        for a, b, w in lines:
            a, b = np.array(a), np.array(b)
            ab = b - a; l = np.linalg.norm(ab)
            u = np.clip(((xx - a[0]) * ab[0] + (zz - a[1]) * ab[1]) / max(ab @ ab, 1e-9), 0, 1)
            di = np.hypot(xx - a[0] - u * ab[0], zz - a[1] - u * ab[1]) + wob
            f = .55 + .45 * np.sqrt(np.clip(4 * u * (1 - u), 0, 1))
            ww = w * f
            dc[:, lo:hi] = np.maximum(dc[:, lo:hi], np.clip(1 - di / ww, 0, 1) * ww * 1.05)                                    # flat-sided V, about 90 degrees
        d[sd] = np.maximum(d[sd], dc)
    q = np.stack([X_ * 9, Y_ * 9, Z * .9], -1)
    wear = .0045 * st.NZ(q, 1.0, 3) + .0016 * st.NZ(np.stack([X_ * 60, Y_ * 60, Z * 1.6], -1), 1.0, 2) + .0007 * st.NZ(np.stack([X_ * 210, Y_ * 210, Z * 3], -1), 1.0, 2)
    ang = np.arctan2(Y_ / wy, X_ / wx)
    crack = .020 * np.exp(-((ang - (2.55 + .10 * st.NZ(np.stack([Z * 0, Z * 0 + 3, Z], -1), 1.3, 2))) / .022) ** 2) * smooth(Z, .5, 1.1) + .013 * np.exp(-((ang - (-2.7 + .1 * st.NZ(np.stack([Z * 0, Z * 0 + 8, Z], -1), 1.1, 2))) / .02) ** 2) * smooth(-Z, -1.7, -1.1)
    n2 = norm(np.stack([X_ / wx ** 2, Y_ / wy ** 2], -1))
    n2 = np.where((np.abs(Y_) > wy * .93)[..., None], np.stack([0 * X_, np.sign(Y_)], -1), n2)            # the cuts go straight in
    tot = d + wear + crack
    P_ = np.stack([Xq - n2[..., 0] * tot, Yq - n2[..., 1] * tot, Z], -1)
    tl = st.tile("SilverPine")
    uv = np.stack(np.broadcast_arrays(per[:, None] / tl, zs[None] / tl), -1)
    c = (1 - .34 * smooth(d, .001, .006)) * (1 - .55 * smooth(crack, .003, .012)) * (1 - .24 * (1 - smooth(Z + .05 * st.NZ(q, 1, 2), .05, .45))) * (1 - .12 * smooth(Z, 1.9, 2.15))
    c = np.clip(c, 0, 1)[..., None] * (1 - smooth(d, .001, .006)[..., None] * np.array([.0, .10, .24]))     # the cut wood is browner than the weathered face
    st.sheet(g, "SilverPine", P_, uv, c * np.array([1.0, .97, .92]), away=(0, 0, 1))
    top = P_[::3, -1]; top[-1] = top[0]                                                       # weathered, domed top with its end grain
    cc = np.array([.004, -.006, Hp])
    rings = [top, cc + (top - cc) * [.62, .62, .30], cc + (top - cc) * [.25, .25, .06], np.repeat(cc[None], len(top), 0)]
    Q = np.stack(rings, 1); Q[:, 1:3, 2] += .006 * st.NZ(Q[:, 1:3] * 30, 1, 2)
    st.sheet(g, "EndGrain", Q, Q[..., :2] / st.tile("EndGrain") + .5, np.array([.88, .86, .82]), out=(0, 0, 1))
    T.cushions(g, rng, np.array([[-.09, .05, Hp - .035], [-.12, -.04, Hp - .06]]), np.array([[-.4, .2, 1], [-.6, -.2, 1.0]]), (.22, .4))
    for k in range(12):
        a = 2 * np.pi * k / 12 + rng.uniform(0, .25)
        s_ = rng.uniform(.22, .40)
        X.loose(g, np.array([np.cos(a), np.sin(a)]) * (.22 + s_ * .36), s_, rng, mix, z=-.02, sink=.12, lod=1)
    R.slab(g, (.76, 0), .58, .52, .13, rng, .0, .1, mix, tilt=.01)
    T.earth(g, rng, [((.5, 0), (1.3, 0), .30)], seed=81, fade=.7)
    a = np.linspace(0, 6.283, 40)
    o = np.stack([np.cos(a), np.sin(a)], 1)
    T.foot(g, rng, o * .40, o, .8, .17, avoid=lambda q: (q[:, 0] > .3) & (np.abs(q[:, 1]) < .3))
    finish(g, name, "+x", ridge=Hp)


def _carvings():
    """Three scenes one above the other in a doubled border, as strokes [(a, b, width)] in face metres, 25 cm across."""
    L = []

    def poly(p, closed=False, w=.0052):
        q = list(p) + ([p[0]] if closed else [])
        L.extend((a, b, w) for a, b in zip(q, q[1:]))

    def arc(c, rx, rz, a0, a1, n=12):
        t = np.linspace(np.radians(a0), np.radians(a1), n)
        return [(c[0] + rx * np.cos(k), c[1] + rz * np.sin(k)) for k in t]
    for x in (-.112, .112):                                                                 # border and cross bands with a running zigzag
        poly([(x, .74), (x, 1.88)], w=.0045)
    for z in (.74, 1.125, 1.165, 1.505, 1.545, 1.88):
        poly([(-.112, z), (.112, z)], w=.0045)
    for z0, z1 in ((1.133, 1.157), (1.513, 1.537)):
        n = 11
        x = np.linspace(-.105, .105, n)
        poly([(x[k], z0 if k % 2 else z1) for k in range(n)], w=.0036)
    # the whale, blowing
    poly(arc((-.005, .90), .078, .040, 200, 20, 16), w=.0058)
    poly(arc((-.005, .905), .078, .034, 200, 350, 16), w=.0058)
    poly([(.068, .914), (.086, .945), (.102, .968)]); poly([(.070, .897), (.090, .93)])
    poly([(.102, .968), (.086, .985), (.072, .978), (.086, .945)]); poly([(.102, .968), (.106, .990), (.098, 1.004)])
    poly([(-.050, .886), (-.034, .868), (-.018, .884)], w=.004); poly([(-.055, .915), (-.050, .915)], w=.007)
    for k in range(5):
        poly([(-.040 + k * .018, .876 + .001 * k), (-.034 + k * .018, .872)], w=.003)
    for s in (-1, 1):
        poly([(-.040, .944), (-.040 + s * .004, .985), (-.040 + s * .022, 1.004), (-.040 + s * .034, .990)], w=.004)
    for z in (.785, .815):
        x = np.linspace(-.10, .10, 13)
        poly([(x[k], z + (.008 if k % 2 else -.002)) for k in range(13)], w=.0036)
    # the beacon: a coursed cairn with fire on it
    poly([(-.070, 1.185), (-.030, 1.345), (.030, 1.345), (.070, 1.185)], True, .0056)
    for z, n in ((1.217, 5), (1.249, 4), (1.281, 4), (1.313, 3)):
        h = .070 - (z - 1.185) * .25
        poly([(-h, z), (h, z)], w=.0036)
        x = np.linspace(-h, h, n + 1)[1:-1] + (.006 if n % 2 else -.004)
        for k in x:
            poly([(k, z), (k, z - .032)], w=.0032)
    for x0, h_, b in ((-.018, .070, -.010), (.0, .115, .006), (.019, .078, .010)):
        poly([(x0 - .012, 1.350), (x0 - .016 + b * .3, 1.350 + h_ * .45), (x0 + b, 1.350 + h_), (x0 + .014, 1.350 + h_ * .42), (x0 + .010, 1.350)], w=.0044)
    for s in (-1, 1):
        poly([(s * .055, 1.39), (s * .075, 1.41)], w=.0036); poly([(s * .058, 1.43), (s * .080, 1.462)], w=.0036)
    # the ship: high stems curled at the ends, lapped strakes, shields, a square sail
    keel = arc((0, 1.660), .088, .072, 200, 340, 15)
    poly(keel, w=.0060)
    up = arc((0, 1.672), .082, .046, 200, 340, 13); poly(up, w=.0040)
    poly([(-.088, 1.645), (-.084, 1.640), (.084, 1.640), (.088, 1.645)], w=.0050)
    for s in (-1, 1):
        p = [(s * .083, 1.636), (s * .095, 1.665), (s * .098, 1.692), (s * .090, 1.708), (s * .079, 1.702), (s * .080, 1.690), (s * .087, 1.690)]
        poly(p, w=.0048)
    for k in range(6):
        poly(arc((-.055 + .022 * k, 1.640), .0085, .0085, 0, 360, 9), w=.0032)
    poly([(0, 1.645), (0, 1.862)], w=.0052)
    poly([(-.062, 1.835), (.062, 1.835)], w=.0050)
    poly([(-.060, 1.832), (-.066, 1.78), (-.058, 1.722), (.058, 1.722), (.066, 1.78), (.060, 1.832)], w=.0044)
    for k in range(1, 4):
        x = -.060 + .030 * k
        poly([(x, 1.830), (x * 1.06, 1.724)], w=.0032)
    for z in (1.758, 1.796):
        poly([(-.063, z), (.063, z)], w=.0032)
    poly([(-.062, 1.835), (-.092, 1.700)], w=.0030); poly([(.062, 1.835), (.092, 1.700)], w=.0030)
    x = np.linspace(-.104, .104, 15)
    poly([(x[k], 1.572 + (.009 if k % 2 else 0)) for k in range(15)], w=.0036)
    return L


# ---------------------------------------------------------------------------------------------------------------- gabled turf houses
def gabled(g, rng, x_f, y0, L_in, W_in, Hw, pitch, front, shared=(None, None), seed=0, dens=1.0, res=1.0, horns=False, mix=None, F_=None, wide=1.0, smoke=None):
    """A turf house with a tarred timber gable to the yard. shared: (x of the neighbour's back wall on the -y / +y side) where walls are common."""
    cy = W_in / 2 + .55
    x_b = x_f - L_in - .55 - .7
    ow = [cy + (.72 if s is None else .12) for s in shared]                 # outer faces, -y and +y
    gy = W_in / 2 + .30
    rise = np.tan(np.radians(pitch)) * cy
    ze, zr = Hw + .16, Hw + .10 + rise
    hys = [cy + (.84 if s is None else .30) for s in shared]                # a free eave runs out over the whole thickness of the turf wall
    slopes = [(zr - ze) / h for h in hys]
    sl = lambda y: np.where(np.asarray(y) < 0, slopes[0], slopes[1])  # noqa: E731
    path = Path(st.rounded([(x_f, y0 + gy), (x_f, y0 + ow[1]), (x_b, y0 + ow[1]), (x_b, y0 - ow[0]), (x_f, y0 - ow[0]), (x_f, y0 - gy)], [0, .38 if shared[1] is None else .06, 1.3, 1.3, .38 if shared[0] is None else .06, 0], False, 14))
    under = lambda p: np.maximum(Hw + .10, zr - .13 - np.abs(p[:, 1] - y0) * sl(p[:, 1] - y0))      # every wall head goes up into the roof  # noqa: E731
    Hs = outline(path, under, 20 + seed, .03)

    def hid(s, z=0):
        p, _, _ = path.at(np.atleast_1d(s))
        h = np.zeros(len(p), bool)
        for sg, x in ((-1, shared[0]), (1, shared[1])):
            if x is not None:
                h |= (sg * (p[:, 1] - y0) > cy - .5) & (p[:, 0] < x_f - .75) & (p[:, 0] > x + .9)
        return h
    ss = np.linspace(0, path.L, 1500)
    hs = hid(ss)
    fz = lambda s: .44 + .08 * st.NZ(np.column_stack([np.asarray(s, float) * .5, 0 * np.asarray(s, float) + seed]), 1.0, 2)  # noqa: E731
    H0 = lambda s: np.interp(s, ss, hs * 1.0) > .5  # noqa: E731
    pl = X.OnPath(path, 0, .09)
    # corner stones at the timber front
    ob = []
    for e in (0, 1):
        s_ = 0.0 if e == 0 else path.L
        q, t, n = (v[0] for v in path.at(np.array([s_])))
        into = t if e == 0 else -t
        for (l, _d, z0, z1) in X.quoins(g, q, into, -n, -.08, .44, rng, mix, batter=.05, first=e, long=(.42, .56), h=(.20, .28), maxu=.6, maxv=.5):
            ob.append(((0, l) if e == 0 else (path.L - l, path.L)) + (z0, z1))
    F = X.Face(path.L, lambda s: np.where(H0(s), -.2, fz(s)), rng, obst=ob, size=lambda z: (.40, .3), maxh=.40, big=.2)
    F.build(g, pl, rng, mix, depth=(.3, .45))
    X.core(g, pl, path.L, lambda s: fz(s) + .02, rng, back=.22, skip=H0, inset=.12)
    kl = dict(z0=.36, res=res, seed=70 + seed)
    own = M_.fork(rng, lambda q: T.klambra.old(q, X.OnPath(path, -.05, .09), path.L, Hs, rng, skip=lambda s, z: hid(s), **kl))
    ex = .14                                                                 # the turf runs in behind the timber front
    p2 = Path(np.vstack([path.p[0] - path.at(np.array([0.0]))[1][0] * ex, path.p, path.p[-1] + path.at(np.array([path.L]))[1][0] * ex]))
    back_ = lambda s: np.clip(np.asarray(s, float) - ex, 0, path.L)  # noqa: E731
    T.klambra.new(g, X.OnPath(p2, -.05, .09), p2.L, lambda s: Hs(back_(s)), own, skip=lambda s, z: hid(back_(s)), **kl)
    X.core(g, X.OnPath(path, -.11, .09), path.L, lambda s: Hs(s) + .04, rng, back=.0, skip=H0, inset=.06)
    fe = [.36 if q is None else .12 for q in shared]                                 # stays inside the rounded corners of the turf wall
    fa = Path([(x_f - .16, y0 - ow[0] + fe[0]), (x_f - .16, y0 + ow[1] - fe[1])])      # the turf shows its end beside the timber front
    X.core(g, X.OnPath(fa, 0, .10, 1), fa.L, lambda s: np.where(np.abs(s - ow[0] + fe[0]) > gy - .30, np.maximum(Hw + .1, zr - .14 - np.abs(s - ow[0] + fe[0]) * sl(s - ow[0] + fe[0])), -.5), rng, back=.02, inset=0, z0=-.05)
    # the roof
    xr0, xr1 = x_b - .10, x_f + .28
    S, N = gable_roof(g, rng, xr0, xr1, hys, ze, zr, seed=seed, thick=.21, dens=dens, ends=(True, True), sag=.09, poles=False, under=True, F=F_, wide=wide, y0=y0, skip=smoke and (lambda x: np.abs(x - smoke) < .32))
    # timber front
    at = R.At((x_f - .02, y0, 0), (1, 0, 0))
    top = lambda x: zr - .20 - abs(x) * float(sl(-x))  # noqa: E731
    dw, dh = .86, 1.62
    for sg in (-1, 1):
        a, b = sorted((sg * (dw / 2 + .12), sg * (gy + .06)))
        gable_boards(g, rng, at, a, b, .16, top)
    if front == "door":
        gable_boards(g, rng, at, -dw / 2 - .12, dw / 2 + .12, dh + .20, top, dirt=False)
        R.door(g, at.moved(0, .02, .17), dw, dh, rng, jamb=.12)
    else:
        gable_boards(g, rng, at, -dw / 2 - .12, dw / 2 + .12, .16, lambda x: min(top(x), 1.30))
        gable_boards(g, rng, at, -dw / 2 - .12, dw / 2 + .12, 1.78, top, dirt=False)
        for sg in (-1, 1):
            gable_boards(g, rng, at, *sorted((sg * .385, sg * (dw / 2 + .125))), 1.24, lambda x: 1.86, dirt=False)
        _light(g, at.moved(0, .02, 1.28), .74, .50, rng)
    _light(g, at.moved(0, .035, Hw + .95), .40, .38, rng, shut=False)
    # sill stones, a cross rail, barge boards, plates looking out
    F2 = Path([(x_f + .03, y0 - gy - .05), (x_f + .03, y0 + gy + .05)])
    f2 = X.Face(F2.L, .20, rng, size=lambda z: (.5, .2), maxh=.26, tries=60)
    f2.build(g, X.OnPath(F2, .06, 0, 1), rng, mix, depth=(.24, .34))
    for sg in (-1, 1):
        hy, slope = hys[(sg + 1) // 2], slopes[(sg + 1) // 2]
        a = np.array([x_f + .30, y0 - sg * .04, zr - .10]); b = np.array([x_f + .30, y0 + sg * (hy + .10), zr - .10 - (hy + .10) * slope])
        if horns:
            a = a + (a - b) / np.linalg.norm(b - a) * .42
        if shared[(sg + 1) // 2] is not None:
            b = a + (b - a) * .93
        st.board(g, GB, a, b, .21, .038, (1, 0, 0), rng, col=st.wood_tint(rng, .75, .95), nw=5, endwear=.02)
        st.pole(g, "LogBarkless", (x_f + .38, y0 + sg * (gy + .02), Hw + .02), (x_f - 1.2, y0 + sg * (gy + .02), Hw + .02), .075, rng, sides=12, col=(.85, .82, .76))
    st.pole(g, "LogBarkless", (x_f + .42, y0, zr - .24), (x_f - 1.0, y0, zr - .24), .085, rng, sides=12, col=(.85, .82, .76))
    st.board(g, GB, at(-gy, .055, Hw + .10), at(gy, .055, Hw + .11), .15, .05, (1, 0, 0), rng, col=(.85, .84, .82))
    # weeds at the foot
    s = np.linspace(0, path.L, 500)
    p, _, o = path.at(s)
    keep = ~hid(s) & (p[:, 0] < x_f - .02)
    for r in _runs(keep):
        T.foot(g, rng, p[r], o[r], 1.0, .20, nettles=.2)
    return S, zr


def _light(g, at, w, h, rng, shut=True):
    """A light opening: frame, a scraped skin stretched in it, a shutter hanging open."""
    q = np.array([at(-w / 2, -.02, 0), at(w / 2, -.02, 0), at(w / 2, -.02, h), at(-w / 2, -.02, h)])
    n = at.v(0, 1, 0)
    for sg in (1, -1):                                                         # two skins back to back: each has its own normals
        front = np.dot(np.cross(q[1] - q[0], q[2] - q[0]), n) * sg > 0
        g.add("WhaleBone", q + n * .002 * sg, [(0, 1, 2), (0, 2, 3)] if front else [(0, 2, 1), (0, 3, 2)], np.array([[0, 0], [1, 0], [1, 1], [0, 1]]) * .3, (.62, .52, .38), np.repeat(n[None] * sg, 4, 0))
    for (a, b) in (((-w / 2 - .07, 0), (w / 2 + .07, 0)), ((-w / 2 - .07, h), (w / 2 + .07, h)), ((-w / 2, 0), (-w / 2, h)), ((w / 2, 0), (w / 2, h))):
        st.beam(g, "LogBarkless", at(a[0], .02, a[1]), at(b[0], .02, b[1]), .075, .09, at.v(0, 1, 0), rng, col=st.wood_tint(rng, .75, .95))
    st.beam(g, "LogBarkless", at(0, 0, 0), at(0, 0, h), .035, .04, at.v(0, 1, 0), rng, col=(.85, .8, .74))
    if shut:
        for x in (-.12, .12):
            st.board(g, "SilverPine", at(-w / 2 - .33 + x, .065, -.02), at(-w / 2 - .33 + x, .065, h + .02), .225, .025, at.v(0, 1, 0), rng, col=st.wood_tint(rng, .75, .95))
        for z in (.12, h - .12):
            st.board(g, "SilverPine", at(-w / 2 - .55, .092, z), at(-w / 2 - .10, .092, z), .07, .022, at.v(0, 1, 0), rng, col=(.9, .88, .82))


def _woodpile_old(g, rng, at, L=2.0, H=1.1, D=.48):
    """Split driftwood stacked against the wind."""
    z, k = .07, 0
    while z < H:
        x = -L / 2 + .06 * (k % 2)
        while x < L / 2:
            r = rng.uniform(.045, .085)
            zz = z + rng.normal(0, .008)
            if zz < H - .25 * max(0, abs(x) / (L / 2) - .6) * 2:
                st.tube(g, "Driftwood" if rng.random() < .5 else "LogBarkless", [at(x + rng.normal(0, .012), -D / 2 + rng.normal(0, .03), zz), at(x, 0, zz), at(x + rng.normal(0, .012), D / 2 + rng.normal(0, .03), zz)], r, 7, st.wood_tint(rng, .75, 1.0), wob=.35, seed=int(rng.integers(9999)))
            x += r * 1.95
        z += .118; k += 1
    for sg in (-1, 1):
        st.pole(g, "Driftwood", at(sg * (L / 2 + .06), 0, -.1), at(sg * (L / 2 + .10), .02, H + .15), .045, rng, sides=9)


def _woodpile(g, rng, at, L=2.0, H=1.1, D=.48):
    """Split driftwood stacked against the wind, its cut ends to the front."""
    own = M_.fork(rng, lambda q: _woodpile_old(q, rng, at, L, H, D))
    M_.firewood(g, own, at, L, H, D)
    for sg in (-1, 1):
        st.pole(g, "Driftwood", at(sg * (L / 2 + .06), 0, -.1), at(sg * (L / 2 + .10), .02, H + .15), .045, own, sides=14)


def turf_a(name="turf_a"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    mix, F_ = X.Mix(X.BA, ["ST_BasaltCrust"], seed=91, top=.6, odds=.03), T.Sward(91)
    S, zr = gabled(g, rng, 4.0, 0, 8.0, 4.6, 1.72, 40, "door", seed=5, mix=mix, F_=F_, smoke=-1.5, wide=1.1)
    _smoke_box(g, rng, (-1.5, 0, ridge_z(S, -1.5) - .10))
    R.tub(g, R.At((4.62, 1.62, 0), (1, 0, 0)), rng, r=.28, h=.74, water=.88)
    T.earth(g, rng, [((4.3, 0), (6.4, .1), .66), ((5.0, -2.2), (5.0, 1.6), .32)], seed=3)
    R.flags(g, [(4.55 + .55 * i, rng.normal(0, .12)) for i in range(4)], rng, (.55, .8), .15, .004, mix)
    _woodpile(g, rng, R.At((3.0, -4.35, 0), (0, -1, 0)), 2.0, 1.1)
    st.pole(g, "LogBarkless", (6.0, -2.3, -.05), (6.0, -2.3, .46), .23, rng, r1=.22, sides=18, wob=.12, tmat="EndGrain")   # chopping block, axe in it
    st.pole(g, "SilverPine", (6.05, -2.28, .52), (6.42, -1.95, .93), .016, rng, sides=8, col=(.9, .84, .74))
    st.board(g, "HammeredIron", (6.03, -2.33, .43), (6.03, -2.24, .60), .13, .022, (1, -1, 0), rng, col=(.9, .9, .9))
    _leaning(g, rng, (4.05, -3.0, 0), 2, 1.5, (1, 0))
    finish(g, name, "+x", smoke=(-1.5, 0, ridge_z(S, -1.5)), door=(4.0, 0, 0), ridge=round(zr, 2))


def turf_b(name="turf_b"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    mix, F_ = X.Mix(X.BA, ["ST_BasaltCrust"], seed=92, top=.6, odds=.03), T.Sward(92)
    units = [(4.2, 9.5, .3, "window", 1.6), (3.4, 7.2, 0.0, "door", 1.75), (4.6, 10.0, .5, "window", 1.65)]
    cys = [w / 2 + .55 for (w, *_r) in units]
    y = -sum(cys)
    back = [4 + u[2] - u[1] - 1.25 for u in units]
    sm = None
    for k, (w, L, xf, front, hw) in enumerate(units):
        yc = y + cys[k]
        sh = (None if k == 0 else back[k - 1], None if k == 2 else back[k + 1])
        S, zr = gabled(g, rng, 4.0 + xf, yc, L, w, hw, 40 + 2 * k, front, sh, seed=k, res=.85, horns=k == 1, mix=mix, F_=F_, wide=1.8, smoke=None if k == 1 else -1.2)
        if k != 1:
            zs = float(ridge_z(S, -1.2))
            _smoke_box(g, rng, (-1.2, yc, zs - .10))
            if k == 2:
                sm = (-1.2, yc, zs)
        else:
            dy = yc
        y += 2 * cys[k]
    own = M_.fork(rng)                                                     # the narrow necks between the fronts: the end of the forward house's turf wall is packed with flat sods, round to the next front
    for k, (x, a, b) in enumerate(((4.25, -2.95, -2.19), (4.43, 2.52, 1.97))):
        d = np.sign(b - a)
        q = [(x, a), (x, b - .10 * d), (x - .03, b - .03 * d), (x - .10, b), (3.88, b)]
        nk = Path(q if d > 0 else q[::-1])
        X.core(g, X.OnPath(nk, -.05, 0, 1), nk.L, lambda s: 0 * s + 1.80, own, back=0, inset=0, z0=-.05)
        M_.courses(g, X.OnPath(nk, 0, 0, 1), 0, nk.L, lambda s: 0 * s + 1.78, own, seed=61 + k)
    R.tub(g, R.At((4.75, dy + 1.35, 0), (1, 0, 0)), rng, r=.28, h=.74, water=.88)
    T.earth(g, rng, [((4.3, dy), (6.6, dy + .1), .68), ((5.2, dy - 4.6), (5.2, dy + 4.2), .34)], seed=3)
    R.flags(g, [(4.55 + .55 * i, dy + rng.normal(0, .12)) for i in range(4)], rng, (.55, .8), .15, .004, mix)
    fish_rack(g, rng, R.At((7.3, -4.2, 0), (1, 0, 0)), 4.0)
    finish(g, name, "+x", smoke=sm, door=(4.0, dy, 0), ridge=round(zr, 2))


def _curve(p, n):
    from scipy.interpolate import CubicSpline
    p = np.asarray(p, float)
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** .5)]
    return CubicSpline(t, p)(np.linspace(0, t[-1], n))


def fish_rack(g, rng, at, L, h=2.05):
    """Hjell: leaning pole pairs, long poles between, split cod in pairs hung over them by the tails."""
    n = max(2, int(L / 1.8) + 1)
    for i in range(n):
        x = -L / 2 + L * i / (n - 1)
        for s in (-1, 1):
            st.pole(g, "Driftwood", at(x, s * .7, -.1), at(x + rng.normal(0, .04), -s * .07, h + .18), .048, rng, r1=.034, sides=9, col=st.wood_tint(rng, .8, 1.0), tmat="EndGrain")
        yk = lambda z: .7 - .77 * (z + .1) / (h + .28)                              # half the distance between the two legs at height z  # noqa: E731
        M_.lash(g, np.random.default_rng(i + 40), at(x, 0, h - .03), np.vstack([M_.circle(.040, (0, yk(h - .03))), M_.circle(.040, (0, -yk(h - .03)))]), at.v(1, 0, 0), at.v(0, 1, 0), 5, .013)
    for z in (h - .05, h * .58):
        for s in (-1, 1):
            f = (z + .1) / (h + .25)
            y = s * .7 * (1 - f) - s * .06 * f + s * .05
            if z > h * .8:
                y = s * .16
            a, b = at(-L / 2 - .25, y, z), at(L / 2 + .25, y, z + rng.normal(0, .02))
            st.pole(g, "LogBarkless", a, b, .030, rng, sides=8, bow=.0, col=st.wood_tint(rng, .8, 1.0), tmat="EndGrain")
            d = norm(b - a)
            FI.rail(g, rng, a + d * .30, b - d * .30, .030, step=(.12, .19), dens=.88)


def _bench(g, rng, c, ang, L=2.2, z=.42, mix=None):
    d = np.array([np.cos(ang), np.sin(ang), 0]); c = np.array([c[0], c[1], 0.0])
    q = c + [0, 0, z - .11]                                                    # half a drift log, the flat side up, its ends open to the grain
    st.pole(g, "Driftwood", q - d * L / 2, q + d * L / 2, .19, rng, r1=.17, sides=22, wob=.07, col=(1.0, .97, .93), n=14, flat=.42, tmat="EndGrain")
    for s in (-1, 1):
        X.loose(g, (c + d * s * L * .33)[:2], .44, rng, mix, z=-.05, top=z - .16, sink=.03, lod=0)


def _bands(g, a, H, r, rng, rings=7):
    """A carved standing post: bands of knife work, a rope pattern, a knob."""
    n, m = 240, 48
    z = np.linspace(-.3, H, n)
    t = np.linspace(0, 2 * np.pi, m + 1)
    T_, Z = np.meshgrid(t, z, indexing="ij")
    rad = r * (1.02 - .10 * Z / H) + .008 * st.NZ(np.stack([np.cos(T_) * 1.2, np.sin(T_) * 1.2, Z * .5], -1), 1, 2)
    for k in range(rings):
        zc = H * (.30 + .62 * k / (rings - 1))
        w = np.clip(1 - np.abs(Z - zc) / .13, 0, 1) > 0
        rad = rad - w * .010 * (np.sin((T_ * 6 + (1 if k % 2 else -1) * (Z - zc) * 46)) > .1) - .016 * np.exp(-((np.abs(Z - zc) - .15) / .010) ** 2)
    rad *= np.where(Z > H - .16, np.sqrt(np.clip(1 - ((Z - H + .16) / .165) ** 2, .02, 1)), 1)
    P_ = np.stack([a[0] + np.cos(T_) * rad, a[1] + np.sin(T_) * rad, Z], -1)
    tl = st.tile("SilverPine")
    cr = np.exp(-((T_ - 4.1 - .1 * np.sin(Z * 2)) / .03) ** 2)
    P_[..., :2] -= (np.stack([np.cos(T_), np.sin(T_)], -1) * (cr * .02)[..., None])
    st.sheet(g, "SilverPine", P_, np.stack([T_ * r / tl, Z / tl], -1), (np.clip(1 - .4 * cr, 0, 1) * (1 - .4 * (1 - smooth(Z, 0, .5))))[..., None] * np.array([.98, .95, .89]), away=(a[0], a[1], H / 2))


def square_a(name="square_a"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    BO._all()
    mix = X.Mix(X.GN, ["ST_Basalt"], seed=95, top=2, odds=.10, crust=.44)
    ways = (np.radians(8), np.radians(125), np.radians(250))                # where people come and go: nothing is missing there, and the earth is bare beyond
    onway = lambda w: any(abs(np.arctan2(np.sin(np.arctan2(w[1], w[0]) - a), np.cos(np.arctan2(w[1], w[0]) - a))) * np.hypot(*w) < 1.0 for a in ways) or np.hypot(*w) < 2.6  # noqa: E731
    pav(g, rng, (0, 0), 6.5, .022, size=.52, yaw=.35, hole=1.05, mix=mix, ragged=1.0, gone=.24, keep=onway)
    T.earth(g, rng, [((np.cos(a) * 6.0, np.sin(a) * 6.0), (np.cos(a + .05) * 8.4, np.sin(a + .05) * 8.4), .55) for a in ways], seed=95, fade=1.0)
    # the well
    cone_wall(g, rng, lambda z: 1.10 - .05 * np.asarray(z, float), 0, .74, band=.4, size=lambda z: (.36, .2), maxh=.26, depth=(.28, .36), core=.18, mix=mix)
    pin = Path(np.stack([np.cos(np.linspace(0, 6.283, 80)[:-1]) * .70, np.sin(np.linspace(0, 6.283, 80)[:-1]) * .70], 1), True)
    F = X.Face(pin.L, .74, rng, closed=True, size=lambda z: (.28, .2), maxh=.2, tries=80)
    F.build(g, X.OnPath(pin, 0, 0, -1), rng, mix, depth=(.16, .22), shade=lambda P: np.clip(.45 + P[:, 2], .2, 1))
    for k in range(11):
        a = 2 * np.pi * k / 11
        R.slab(g, np.array([np.cos(a), np.sin(a)]) * .90, .58, .46, .13, rng, .79 + rng.normal(0, .006), a + np.pi / 2, mix, tilt=.012)
    a = np.linspace(0, 6.283, 33)[:-1]
    q = np.vstack([np.stack([np.cos(a) * .74, np.sin(a) * .74, 0 * a + .10], 1), [[0, 0, .10]]])
    g.add("ST_Water", q, [(i, (i + 1) % 32, 32) for i in range(32)], q[:, :2], .8)
    for s in (-1, 1):
        st.pole(g, "Driftwood", (0, s * 1.17, -.1), (0, s * 1.13, 2.38), .092, rng, sides=14, wob=.12, col=(1.0, .97, .92))
    st.pole(g, "LogBarkless", (0, -1.42, 2.14), (0, 1.30, 2.16), .085, rng, sides=14, col=(.9, .86, .8))
    st.board(g, "SilverPine", (0, -1.42, 2.14), (.38, -1.42, 1.94), .07, .04, (0, 1, 0), rng); st.pole(g, "SilverPine", (.36, -1.42, 1.95), (.36, -1.70, 1.95), .020, rng, sides=8, n=4)
    c = np.linspace(0, 6.283 * 6, 120)
    st.rope(g, np.stack([np.cos(c) * .098, -.10 + c * .0045, 2.15 + np.sin(c) * .098], 1), .022, "HempRope", 7)
    st.rope(g, [(.098, .07, 2.15), (.10, .06, 1.7), (.10, .05, 1.36)], .022, "HempRope", 7)
    R.tub(g, R.At((.10, .05, .96), (0, 1, 0)), rng, r=.155, h=.30, staves=12, hoops=(.2, .8), water=.8)
    st.tube(g, "HammeredIron", np.stack([.10 + .16 * np.cos(np.linspace(0, np.pi, 12)), np.full(12, .05), 1.25 + .13 * np.sin(np.linspace(0, np.pi, 12))], 1), .007, 6, .8)
    for i in range(3):
        st.board(g, "SilverPine", (-.86, -.62 + i * .30, .885 + rng.normal(0, .004)), (.80, -.62 + i * .30, .885), .28, .035, (0, 0, 1), rng, col=st.wood_tint(rng, .6, .9)) if i == 0 else None
    # the stall: bare poles, a board roof, a counter with the day's goods
    sx, sy = 4.2, -3.0
    for dx in (-1.2, 1.2):
        for dy in (-.8, .8):
            st.pole(g, "Driftwood", (sx + dx, sy + dy, -.1), (sx + dx, sy + dy, 2.12 if dy < 0 else 1.92), .072, rng, sides=12, wob=.14, col=st.wood_tint(rng, .8, 1.0))
    for dy, z in ((-.8, 2.14), (.8, 1.94)):
        st.pole(g, "LogBarkless", (sx - 1.5, sy + dy, z), (sx + 1.5, sy + dy, z), .052, rng, sides=10, col=(.9, .86, .8))
    x = sx - 1.55
    i = 0
    while x < sx + 1.55:
        w = rng.uniform(.17, .25)
        st.board(g, GB, (x + w / 2, sy - 1.18 + rng.normal(0, .03), 2.265 + .028 * (i % 2)), (x + w / 2, sy + 1.22 + rng.normal(0, .03), 1.905 + .028 * (i % 2)), w + .03, .026, (0, .12, 1), rng, col=st.wood_tint(rng, .75, 1.0))
        x += w - .01; i += 1
    for k in (-.55, .55):
        st.pole(g, "Driftwood", (sx - 1.5, sy + k * 1.2, 2.17 - (k + .8) * .13 + .10), (sx + 1.5, sy + k * 1.2, 2.17 - (k + .8) * .13 + .10), .032, rng, sides=8)
    for k in range(3):
        st.board(g, GB, (sx - 1.32, sy - .98 + k * .24, .93 + rng.normal(0, .003)), (sx + 1.32, sy - .98 + k * .24, .93), .235, .045, (0, 0, 1), rng, col=st.wood_tint(rng, .8, 1.0))
    for dx in (-1.05, 1.05):
        for dy in (-.95, -.52):
            st.pole(g, "LogBarkless", (sx + dx, sy + dy, -.05), (sx + dx, sy + dy, .91), .04, rng, sides=8, n=4)
    R.tub(g, R.At((sx - .85, sy - .75, .955), (0, 1, 0)), rng, r=.13, h=.20, staves=11, hoops=(.2, .8)); R.tub(g, R.At((sx - .48, sy - .80, .955), (0, 1, 0)), rng, r=.10, h=.24, staves=10, hoops=(.2, .8))
    for k in range(5):                                                      # coils of rope
        c = np.linspace(0, 6.283 * 3, 60)
        st.rope(g, np.stack([sx - .20 + (k % 2) * .27 + np.cos(c) * (.105 - .001 * c), sy - .78 + (k > 1) * .012 + rng.normal(0, .05) + np.sin(c) * (.105 - .001 * c), .968 + (k > 1) * .058 + c * .0022], 1), .020, "HempRope" if k % 2 else "TarredRope", 7, st.wood_tint(rng, .85, 1.0)) if k < 4 else None
    R.tub(g, R.At((sx + 1.75, sy + .4, 0), (0, 1, 0)), rng, r=.27, h=.70); R.tub(g, R.At((sx + 1.62, sy - .42, 0), (0, 1, 0)), rng, r=.24, h=.64, water=.9)
    for (x, y, an) in ((-3.5, 2.5, .4), (-1.0, 4.2, -.2), (2.4, 3.6, .1)):
        _bench(g, rng, (x, y), an, mix=mix)
    _trough(g, rng, (-4.5, -2.5), (-2.6, -2.9), mix=mix)
    _bands(g, (-1.8, -4.8), 4.2, .16, rng)
    st.pole(g, "Driftwood", (-2.55, -4.8, 3.42), (-1.05, -4.8, 3.44), .06, rng, sides=12)
    for k in range(8):
        a = k * .785
        X.loose(g, (-1.8 + np.cos(a) * .36, -4.8 + np.sin(a) * .36), rng.uniform(.26, .36), rng, mix, z=.0, sink=.1)
    # the day's things on the counter and round it: stockfish in a bundle, creels, a quern, a cod rail against the stall
    M_.CF.pile(g, M_.fork(rng), (sx + .60, sy - .73), (1, 0), .40, 11, z=.955)                       # between the rope and the post, all of it on the boards
    for i in range(9):                                                       # (what stood here before drew these numbers; everything after it stays as it was)
        rng.normal(0, .12); rng.choice([0, np.pi]); rng.normal(0, .15); rng.uniform(1.0, 1.2); rng.normal(0, .06); rng.normal(0, .05)
    st.pole(g, "LogBarkless", (sx - 1.28, sy + .80, 1.72), (sx + 1.28, sy + .80, 1.74), .028, rng, sides=8, bow=0, col=(.95, .9, .84), tmat="EndGrain")
    FI.rail(g, rng, (sx - 1.1, sy + .80, 1.72), (sx + .2, sy + .80, 1.73), .028, step=(.13, .20))
    for q, w_ in (((2.1, 4.35), .30), ((-3.1, 2.15), .24)):
        R.tub(g, R.At((*q, .02), (0, 1, 0)), rng, r=w_ * .8, h=w_ * 1.3, staves=12, hoops=(.2, .8))
    finish(g, name, "+x", ridge=4.2)


def _trough(g, rng, a, b, r=.26, mix=None):
    a, b = np.array([*a, .30]), np.array([*b, .30])
    d = norm(b - a); s = np.array([-d[1], d[0], 0])
    L = np.linalg.norm(b - a)
    x = np.linspace(0, L, 24)
    t = np.linspace(np.pi * .98, np.pi * 2.02, 18)
    nz = st.Noise(8)
    A, X_ = np.meshgrid(t, x, indexing="ij")
    R_ = r * (1 + .07 * nz(np.stack([np.cos(A), np.sin(A), X_ * .5], -1), 1, 3))
    o = a + X_[..., None] * d + (np.cos(A) * R_)[..., None] * s + (np.sin(A) * R_)[..., None] * np.array([0, 0, 1.0]) + [0, 0, .10]
    ri = np.where((X_ > .12) & (X_ < L - .12), .80, .0)
    i_ = a + X_[..., None] * d + (np.cos(A) * R_ * ri)[..., None] * s + (np.sin(A) * R_ * ri * .9)[..., None] * np.array([0, 0, 1.0]) + [0, 0, .10]
    tl = st.tile("LogBarkless")
    uv = np.stack([A * r / tl, X_ / tl], -1)
    st.sheet(g, "LogBarkless", o, uv, (.95, .92, .86), away=(a + b) / 2 + [0, 0, .10]); st.sheet(g, "LogBarkless", i_, uv, (.70, .70, .62), out=(0, 0, 1))
    for k, f in ((0, True), (-1, False)):
        st.sheet(g, "LogBarkless", np.stack([o[k], i_[k]], 1), np.stack([uv[k], uv[k] + [.03, 0]], 1), (.8, .77, .7), out=(0, 0, 1))
    for k, f in ((0, False), (-1, True)):
        q = o[:, k]; c = q.mean(0)
        st.sheet(g, "EndGrain", np.stack([q, np.repeat(c[None], len(q), 0)], 1), np.stack([(q - a)[:, 1:] / .5, np.zeros((len(q), 2))], 1), .7, away=(a + b) / 2)
    w = r * .74
    q = np.array([a + d * .13 - s * w, a + d * (L - .13) - s * w, a + d * (L - .13) + s * w, a + d * .13 + s * w]) + [0, 0, .05]
    g.add("ST_Water", q, [(0, 1, 2), (0, 2, 3)], q[:, :2], .8, np.repeat([[0, 0, 1.0]], 4, 0))
    for x_ in (.35, L - .35):
        for sg in (-1, 1):
            X.loose(g, (a + d * x_ + s * sg * .19)[:2], .30, rng, mix, z=-.02, sink=.1)


def square_b(name="square_b"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    BO._all()
    mix = X.Mix(X.GN, ["ST_Basalt"], seed=96, top=2, odds=.10, crust=.44)
    ways = (np.radians(-20), np.radians(160))
    onway = lambda w: any(abs(np.arctan2(np.sin(np.arctan2(w[1], w[0]) - a), np.cos(np.arctan2(w[1], w[0]) - a))) * np.hypot(*w) < .9 for a in ways) or np.hypot(*w) < 2.0  # noqa: E731
    pav(g, rng, (.5, .5), 4.1, .022, size=.55, yaw=-.25, mix=mix, ragged=1.0, gone=.26, keep=onway, hole=.55)
    T.earth(g, rng, [((np.cos(a) * 3.8, np.sin(a) * 3.8), (np.cos(a) * 6.6, np.sin(a) * 6.6), .5) for a in ways] + [((2.4, -4.0), (6.4, -4.0), .30)], seed=96, fade=1.0)
    R.heap(g, (0, 0), .80, .10, rng, mat="AshCharcoal", res=.04, seed=3, amp=.03)
    for k in range(60):
        q = rng.normal(0, .26, 2)
        X.loose(g, q, rng.uniform(.02, .06), rng, z=.07 + .04 * rng.random(), mat=("HB_Coals", np.ones(3)), lod=3)
    for k in range(13):
        a = 2 * np.pi * k / 13
        X.loose(g, np.array([np.cos(a), np.sin(a)]) * .86, rng.uniform(.34, .46), rng, mix, z=.0, sink=.08, yaw=a + 1.57, lod=1)
    for k in range(8):
        a = rng.random() * 6.28
        c = np.array([rng.normal(0, .16), rng.normal(0, .16), .13 + .03 * k * .5]); d = np.array([np.cos(a), np.sin(a), rng.uniform(-.1, .12)]) * rng.uniform(.25, .42)
        st.pole(g, "HB_Coals", c - d, c + d, rng.uniform(.030, .050), rng, sides=9, wob=.35, col=(1, 1, 1), tmat="HB_Coals")
    for k in range(3):
        a = 2 * np.pi * k / 3 + .4
        st.pole(g, "Driftwood", (np.cos(a) * 1.32, np.sin(a) * 1.32, 0), (-np.cos(a) * .10, -np.sin(a) * .10, 2.12), .040, rng, r1=.032, sides=9, col=st.wood_tint(rng, .8, 1.0))
    c = np.linspace(0, 6.283 * 3, 40)
    st.rope(g, np.stack([np.cos(c) * .085, np.sin(c) * .085, 1.96 + c * .004], 1), .016, "HempRope", 6, (.75, .68, .58))
    for k in range(17):                                                      # chain
        z = 1.93 - k * .058
        a = np.linspace(0, 6.283, 11)
        u = np.array([1, 0, 0]) if k % 2 else np.array([0, 1.0, 0])
        st.tube(g, "HammeredIron", np.cos(a)[:, None] * u * .013 + np.stack([0 * a, 0 * a, z + np.sin(a) * .034], 1), .0045, 5, .6, cap=False)
    t = np.linspace(-1.45, .70, 16)                                         # the pot: riveted iron
    rr, zz = np.cos(t) * .20, .66 + np.sin(t) * .20
    a = np.linspace(0, 6.283, 33)
    A, I_ = np.meshgrid(a, np.arange(16), indexing="ij")
    q = np.stack([np.cos(A) * rr[I_], np.sin(A) * rr[I_], zz[I_]], -1)
    tl = st.tile("HammeredIron")
    st.sheet(g, "HammeredIron", q, np.stack([A * .2 / tl, I_ * .03 / tl], -1), .8, away=(0, 0, .7)); st.sheet(g, "HammeredIron", q * [.96, .96, 1], np.stack([A * .2 / tl, I_ * .03 / tl], -1), .6, out=np.array([0, 0, .7]) - q)
    st.tube(g, "HammeredIron", np.stack([np.cos(a) * rr[-1], np.sin(a) * rr[-1], np.full(33, zz[-1])], 1), .010, 7, .6, cap=False)
    b = np.linspace(0, np.pi, 14)
    st.tube(g, "HammeredIron", np.stack([np.cos(b) * rr[-1], 0 * b, zz[-1] + np.sin(b) * .20], 1), .007, 6, .6)
    fish_rack(g, rng, R.At((-2.6, -2.95, 0), (-.29, .957, 0)), 5.0)
    for x in (2.5, 4.5, 6.5):
        st.pole(g, "Driftwood", (x, -4.5, -.15), (x + rng.normal(0, .02), -4.5, 1.12), .088, rng, sides=12, wob=.14, col=st.wood_tint(rng, .8, 1.0))
    st.pole(g, "Driftwood", (2.15, -4.42, .99), (6.85, -4.42, 1.02), .062, rng, sides=12, wob=.12, col=(1.0, .97, .92))
    for x in (2.5, 4.5, 6.5):
        c = np.linspace(0, 6.283 * 3, 40)
        st.rope(g, np.stack([x + .012 * c - .1, -4.46 + np.cos(c) * .13, 1.0 + np.sin(c) * .085], 1), .017, "TarredRope", 6)
    c = np.linspace(0, 6.283 * 3, 50)
    st.rope(g, np.stack([3.4 + c * .006, -4.42 + np.cos(c) * .075, 1.0 + np.sin(c) * .075], 1), .02, "HempRope", 6); st.rope(g, _curve([(3.5, -4.345, 1.0), (3.51, -4.335, .75), (3.52, -4.31, .40), (3.52, -4.27, .11), (3.58, -4.16, .025), (3.74, -4.03, .02), (3.95, -4.08, .02), (3.97, -4.28, .02), (3.80, -4.40, .02), (3.62, -4.33, .035), (3.68, -4.15, .04), (3.86, -4.13, .035), (4.12, -4.28, .02), (4.34, -4.22, .02)], 90), .02, "HempRope", 6)
    L = X.lib()                                                               # the standing stone
    i = X.upright(rng, .36, .22)
    M = st.frame(x=(.10, .03, 1), z=(.35, .95, 0))
    X.put(g, i, 0, np.array([2.45, .85 / np.ptp(L[f"p{i}_0"][:, 1]), .52 / L["H"][i]]), M, np.array([-3.8, 3.5, .90]), rng, mat=("ST_GneissCrust", np.array([.96, .96, .93])))
    for k in range(9):
        a = k * .7
        X.loose(g, (-3.8 + np.cos(a) * .55, 3.5 + np.sin(a) * .42), rng.uniform(.2, .36), rng, mix, z=-.02, sink=.2)
    for i, (x, y) in enumerate(((4.0, 2.5), (4.62, 2.86))):
        R.tub(g, R.At((x, y, 0), (np.cos(i), np.sin(i), 0)), rng, r=.27, h=.72, water=.92 if i else None)
    c_, w_ = np.array([3.0, 5.05, 0]), norm(np.array([1, -.2, 0]))            # the boat, keel up on two stones
    B = st.frame(x=w_, z=(0, .10, -1))
    g.join(BO.get("faering").moved(B * .86, c_ + [0, 0, .80]))
    for sg in (-1, 1):
        X.loose(g, (c_ + w_ * sg * 1.45)[:2], .5, rng, mix, z=-.05, sink=0, lod=1, flat=.8)
    for (x, y, an) in ((-2.0, -1.8, .6), (1.8, -1.6, -.5)):
        d = np.array([np.cos(an), np.sin(an), 0])
        st.pole(g, "Driftwood", np.array([x, y, .19]) - d, np.array([x, y, .19]) + d, .20, rng, r1=.18, sides=18, wob=.12, col=(1.0, .97, .92), n=12, tmat="EndGrain")
    a = np.linspace(0, 6.283, 40)
    o = np.stack([np.cos(a) * .45, np.sin(a) * .35], 1)
    T.foot(g, rng, o + [-3.8, 3.5], norm(o), 1, .2)
    finish(g, name, "+x", ridge=2.2)



RECIPES = dict(
    turfhouse_a=lambda: turfhouse("turfhouse_a", 7.2, 3.7, 1.2, 4.3),
    turfhouse_b=lambda: turfhouse("turfhouse_b", 10.0, 4.1, -1.6, 4.6, byre=True),
    blackhouse_a=blackhouse_a, blackhouse_b=blackhouse_b,
    bothy_a=lambda: bothy("bothy_a", 2.42, 1.92, 1.42, 2.6), bothy_b=lambda: bothy("bothy_b", 2.60, 1.98, 1.55, 2.75, leanto=True),
    naust_a=lambda: naust("naust_a", 4.0, 1.75, 1.42, 3.0), naust_b=lambda: naust("naust_b", 5.25, 2.40, 1.62, 3.48, boat=True),
    garth_a=garth_a, garth_b=garth_b, cairn_a=cairn_a, cairn_b=cairn_b, austrvarda_a=austrvarda_a, deedpost_a=deedpost_a,
    square_a=square_a, square_b=square_b, turf_a=turf_a, turf_b=turf_b,
)

if __name__ == "__main__":
    for n_ in (sys.argv[1:] if sys.argv[1:] != ["all"] else list(RECIPES)):
        t0 = time.time()
        RECIPES[n_]()
        print(n_, "built in", round(time.time() - t0), "s", flush=True)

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
from st import Geo, Path, norm, smooth  # noqa: E402


def finish(g, name, front, fire=None, smoke=None, door=None, ridge=None):
    a = {"+x": 0, "+y": -np.pi / 2, "-y": np.pi / 2}[front]
    M = st.rotz(a)
    if front != "+x":
        g = g.moved(M)
    # damp and dirt creeping up from the ground, on everything built (not on grass)
    g.paint(lambda P, N: (1 - .30 * (1 - smooth(P[:, 2] + .10 * st.NZ(P, 2.0, 2), .02, .42)))[:, None] * np.array([1, 1.0, .97]), "PR")
    f = lambda q: None if q is None else [round(float(v), 2) for v in M @ np.asarray(q, float)]  # noqa: E731
    t = time.time()
    n = st.write(os.path.join(st.OUT, name + ".glb"), name, g)
    lo, hi = g.bounds()
    for fn, v in (("sockets", dict(fire=f(fire), smoke=f(smoke), door=f(door), ridgeH=round(float(ridge), 2))),
                  ("stats", dict(tris=n, min=[round(float(x), 2) for x in lo], max=[round(float(x), 2) for x in hi], materials=[st.slot(m) for m in sorted(g.p)],
                                 glbMB=round(os.path.getsize(os.path.join(st.OUT, name + ".glb")) / 1e6, 2)))):
        p = os.path.join(st.OUT, f"kit_stone_turf_{fn}.json")
        d = json.load(open(p)) if os.path.exists(p) else {}
        if fn == "stats":
            v["slots"] = {st.slot(k): c for k, c in g.tris(True).items()}
        d[name] = v
        json.dump(d, open(p + ".tmp", "w"), indent=1); os.replace(p + ".tmp", p)
    print(name, n, "tris", lo.round(2), hi.round(2), round(time.time() - t, 1), flush=True)


def resample(P, n):
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    s = np.linspace(0, l[-1], n)
    return np.stack([np.interp(s, l, P[:, k]) for k in range(P.shape[1])], 1)


# ---------------------------------------------------------------------------------------------------------------- turf longhouse
def hip_roof(a, b, n, z0, zr, prof, over=.0, half=None, ns=420, nt=46, sag=.10, seed=0, x0=0.0, lump=.05):
    """Roof as a sheet from an oval outline (t = 0) to a spine (t = 1). prof: [(t, height share)]"""
    o = resample(np.vstack([st.superellipse(a + over, b + over, n, 720), st.superellipse(a + over, b + over, n, 720)[:1]]), ns)
    hs = a - b * .98 if half is None else half
    sp = np.column_stack([np.clip(o[:, 0], -hs, hs), np.zeros(ns)])
    # the ends of the spine fan out: soften so that hips are round, not creased
    f = PchipInterpolator(*zip(*prof))
    t = np.linspace(0, 1, nt)
    t = t ** .92
    q = o[:, None] * (1 - t[None, :, None]) + sp[:, None] * t[None, :, None]
    nz = st.Noise(60 + seed)
    rx = zr - sag * (1 - (np.clip(q[..., 0] / max(hs, .1), -1, 1)) ** 2) + .05 * nz(np.stack([q[..., 0], 0 * q[..., 0]], -1), .35, 2)
    Z = z0 + (rx - z0) * f(t)[None] + lump * nz(q, .55, 2) * smooth(t, .0, .25)[None]
    q = q + [x0, 0]
    return np.concatenate([q, Z[..., None]], -1), o + [x0, 0]


def gable_sheet(yf, yb, hw, zp, ze, nu=70, nv=60, sag=.05, seed=0):
    """A small gabled roof running along -Y from its front yf to yb: u across, v back. round-topped"""
    u = np.linspace(-1, 1, nu)
    v = np.linspace(0, 1, nv)
    x = u * hw
    h = zp - (np.sqrt((np.abs(u) * (zp - ze)) ** 2 + .10 ** 2) - .10)
    U, V = np.meshgrid(x, yf + (yb - yf) * v, indexing="ij")
    Z = np.repeat(h[:, None], nv, 1) - sag * np.sin(np.pi * v)[None] + .03 * st.Noise(80 + seed)(np.stack([U, V], -1), .9, 2)
    return np.stack([U, V, Z], -1)


def turf_porch(g, rng, xc, yf, hw, zp, ze, zmain, back, dw=.86, dh=1.45, mat="TarredPine", seed=0, barge=True, z0=.0, wall_h=None):
    """The entrance of a turf house: a low timber gable set in the turf, with its own little turf roof running back into the big one."""
    at = R.At((xc, yf, z0), (0, 1, 0))
    slope = (zp - ze) / hw
    under = lambda x: zp - z0 - .11 - max(0.0, abs(x) - .02) * slope  # noqa: E731
    # the timber front
    k = .085
    R.planks(g, mat, at, -hw + .10, -dw / 2 - .12, .02, 0, rng, top=under, over=True, col=(.62, 1.0))
    R.planks(g, mat, at, dw / 2 + .12, hw - .10, .02, 0, rng, top=under, over=True, col=(.62, 1.0))
    R.planks(g, mat, at, -dw / 2 - .12, dw / 2 + .12, dh + .15, 0, rng, top=under, over=True, dirt=False, col=(.62, 1.0))
    R.door(g, at.moved(0, .02, .02), dw, dh, rng, mat="SilverPine", frame_mat="LogBarkless", jamb=.12, col=(.50, .78))
    # little smoke-blackened light hole in the gable
    # turf roof on top
    G = gable_sheet(yf + .16, yf - back, hw + .16, zp, ze - .16 * slope, seed=seed) + [xc, 0, 0]
    S, N = T.sod_sheet(g, rng, G, seed=40 + seed, amp=.02)
    # its cut front, seen above the barge boards
    e = S[:, 0]
    T.sod_edge(g, rng, e, np.repeat([[0, 1.0]], len(e), 0), h=.17, seed=seed, under=.05)
    if barge:
        for s in (-1, 1):
            a = np.array([xc + s * -.03, yf + .175, zp - .10]); b = np.array([xc + s * (hw + .20), yf + .175, ze - .16 * slope - .13])
            st.board(g, mat, a + (0, 0, .0), b, .19, .035, (0, 1, 0), rng, col=st.wood_tint(rng, .6, .8), nw=5, endwear=.02)
        st.beam(g, "LogBarkless", (xc, yf + .24, zp - .22), (xc, yf - .8, zp - .24), .11, .12, (0, 0, 1), rng, col=(.5, .47, .42))
        for s in (-1, 1):                                                         # wall plates looking out
            x = xc + s * (hw - .04)
            st.pole(g, "LogBarkless", (x, yf + .22, ze - .10), (x, yf - .7, ze - .10), .06, rng, col=(.55, .52, .47))
    # side cheeks between timber front and turf wall
    for s in (-1, 1):
        a2 = R.At((xc + s * (hw - .08), yf - .02, z0), (s, 0, 0))
        R.planks(g, mat, a2, -.02 if s > 0 else -.34, .34 if s > 0 else .02, .02, ze - z0 - .10, rng, col=(.6, .9))
    return at, S, N


def turfhouse(name, a, b, door_x, ridge, byre=False):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    n = 2.35
    ring = st.superellipse(a - .06, b - .06, n, 720)
    path = Path(ring, closed=True)
    Hw = 1.50
    nz = st.Noise(11)
    fz = lambda s: .44 + .10 * nz(np.column_stack([np.cos(s / path.L * 6.283), np.sin(s / path.L * 6.283)]) * 2.2, 1.0, 2)  # noqa: E731
    sd = path.near((door_x, b))
    pw = 1.06                                                        # half width of the timber front
    gap = (sd - pw + .16, sd + pw - .16)
    place = X.OnPath(path, 0, .10)
    # the footing
    F = X.Face(path.L, fz, rng, closed=True, blocked=[(gap[0], gap[1], 9.0)], size=lambda z: (.40, .3), maxh=.42, big=.22)
    F.build(g, place, rng, X.ROCK, jut=.045, depth=(.32, .5))
    X.core(g, place, path.L, lambda s: fz(s) + .02, rng, back=.20, closed=True, col=.45)
    # the turf wall, set a little back on the stones
    inn = X.OnPath(path, -.055, .10)
    mz = st.Noise(12)
    hw_ = lambda s: Hw + .07 * nz(np.column_stack([np.cos(s / path.L * 6.283), np.sin(s / path.L * 6.283)]) * 3 + 9, 1.0, 2)  # noqa: E731
    skip = lambda s, z: (s > gap[0] + .02) & (s < gap[1] - .02)  # noqa: E731
    T.klambra(g, inn, path.L, hw_, rng, z0=.36, mossy=lambda s, z: float(np.clip(.55 + 1.0 * mz(np.array([[s * .4, z, 0]]), 1.0, 2)[0], .2, .97)), skip=skip)
    X.core(g, X.OnPath(path, -.10, .10), path.L, lambda s: np.where(skip(s, 0), .02, Hw), rng, back=.06, mat="Peat", closed=True, col=.45)
    # the roof
    prof = [(0, 0), (.08, .055), (.20, .165), (.5, .52), (.78, .825), (.92, .955), (1, 1)]
    Pg, o = hip_roof(a, b, n, Hw + .13, ridge, prof, over=.07 - Hw * .10, seed=len(name), sag=.10)
    # behind the porch the roof is untouched; in front of it, it opens
    pf = b + .20
    S, N = T.sod_sheet(g, rng, _notch(Pg, door_x, pw - .12, b - .75), seed=3, amp=.045)
    E = S[:, 0]
    outw = norm(E[:, :2] - np.column_stack([np.clip(E[:, 0], -(a - b), a - b), 0 * E[:, 0]]))
    keep = np.abs(E[:, 0] - door_x) > pw - .10
    keep |= E[:, 1] < 0
    runs = _runs(keep, closed=True)
    for r in runs:
        T.sod_edge(g, rng, E[r], outw[r], h=.21, seed=int(r[0]), under=.14)
    # birch bark under the sods, its edge showing
    for r in runs:
        _bark(g, rng, E[r] - [0, 0, .20], outw[r])
    at, Sp, Np = turf_porch(g, rng, door_x, pf, pw, 2.62, 1.62, None, 2.6, seed=len(name))
    # grass
    dens = 860 if byre else 1150
    ok = lambda p: ~((np.abs(p[:, 0] - door_x) < pw + .02) & (p[:, 1] > b - 1.9) & (p[:, 2] < 2.62 - np.abs(p[:, 0] - door_x) * .93 + .0))  # noqa: E731
    _grass_roof(g, rng, S, dens, ok, L=.26, seed=1, heads=4.0, dead=.34)
    _grass_roof(g, rng, Sp[:, : int(Sp.shape[1] * .85)], dens * 1.1, None, L=.21, seed=2, heads=4, up=.5, dead=.34)
    _eaves(g, rng, E, outw, keep, 42)
    fr = Sp[:, 0]
    T.fringe(g, rng, fr[::1] + [0, -.02, -.01], np.repeat([[0, 1.0]], len(fr), 0), 6, .13, dead=.55)
    # smoke hole
    _smoke_box(g, rng, (-1.0, 0, ridge - .16))
    # foot of the wall
    ang = np.linspace(0, path.L, 500)
    fp, _, fo = path.at(ang)
    clear = lambda q: (np.abs(q[:, 0] - door_x) < 1.0) & (q[:, 1] > b - .6)  # noqa: E731
    T.foot(g, rng, fp, fo, 1.0, .19, avoid=clear, nettles=.22 if not byre else .18)
    # the threshold: mud, flags, a drain
    T.mud(g, rng, (door_x + .1, b + 1.35), 1.35, seed=1, stretch=(.95, 1.15))
    R.flags(g, [(door_x + rng.normal(0, .14), b + .52 + .62 * i) for i in range(4)], rng, (.55, .85), .16, .012)
    # farm things
    R.peat_stack(g, R.At((-a - .55, -.4, 0), (-1, 0, 0)), rng, 2.0, .95, 1.1)
    kr = 1.8 if not byre else 2.3
    _kailyard(g, rng, (-a * .3, -b - 2.6 + (.0 if not byre else -.2)), kr)
    _midden(g, rng, (door_x + 2.7, b + 1.25))
    R.tub(g, R.At((door_x - 1.45, b + .42, 0), (0, 1, 0)), rng, r=.26, h=.60, water=.86)
    _leaning(g, rng, (door_x + 1.38, b + .30, 0), n=3)
    if byre:
        R.tub(g, R.At((door_x - 2.05, b + .62, 0), (0, 1, 0)), rng, r=.21, h=.42)
    _strewn(g, rng, a + 1.0, b + 1.0, 16, lambda q: np.hypot(q[0] - door_x, q[1] - b - 1.2) < 1.5)
    finish(g, name, "+y", smoke=(-1.0, 0, ridge), door=(door_x, b + .22, 0), ridge=ridge)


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
        uv_, tn = np.stack(np.broadcast_arrays(v[None] / .8 + rng.random(), q[:, None] / .8), -1), st.wood_tint(rng, .14, .42)
        st.sheet(g, "BirchBark", P_, uv_, tn, out=(0, 0, 1)); st.sheet(g, "BirchBark", P_ - [0, 0, .004], uv_, tn * .8, out=(0, 0, -1))
        s += w * rng.uniform(.8, .97) + (rng.random() < .45) * rng.uniform(.15, .8)


def _grass_roof(g, rng, S, dens, ok, L=.23, seed=0, heads=2.0, up=.4, dead=.2, W=.0044):
    ar = np.linalg.norm(np.cross(S[1:, 1:] - S[:-1, :-1], S[:-1, 1:] - S[1:, :-1]), axis=-1).sum() / 2
    m = int(ar * dens)
    p, N, _ = T.scatter(rng, S, m)
    if ok is not None:
        k = ok(p); p, N = p[k], N[k]
    # last year's grass lying matted at the roots, then this year's standing in tufts
    j = rng.random(len(p)) < .40
    T.sward(g, rng, p[j], N[j], L=L * .62, W=W * 2.1, dead=dead + .30, seed=seed + 1, upright=0, segs=2, paint=.80, tint=.55, sink=.004)
    p2 = T.clumped(rng, p[~j], share=.62, k=10)
    T.sward(g, rng, p2, N[~j], L=L, W=W * 1.35, dead=dead, seed=seed, upright=up, segs=3, tint=.72)
    k = rng.random(len(p)) < heads / dens
    T.seedheads(g, rng, p[k], N[k], (L * 1.1, L * 2.0))
    # flowers, clover leaves, moss sprigs
    o = T.P.Geo()
    k = rng.choice(len(p), int(ar * .22), replace=False) if len(p) > ar else []
    for i in k:
        o.stamp(T.A.buttercup(int(rng.integers(9)), rng.uniform(.16, .26)) if rng.random() < .6 else T.A.daisy(int(rng.integers(9)), rng.uniform(.10, .16)), T.A.euler(rng.random(1) * 6.28, np.array([.2])), p[i:i + 1])
    T.take(g, o)


def _eaves(g, rng, E, out, keep, per, L=.17):
    i = np.where(keep)[0]
    l = np.linalg.norm(np.diff(E, axis=0), axis=1).mean()
    n = max(1, int(round(per * 10 * l / 10)))
    T.fringe(g, rng, E[i] + [0, 0, -.005] - np.column_stack([out[i] * .03, 0 * i]), out[i], max(1, int(per * l * 9)), L * 1.25, .0056, dead=.55)
    T.fringe(g, rng, E[i] + [0, 0, -.11], out[i], max(1, int(per * l * 4)), L * .8, .0048, dead=.95, paint=.9)


def _smoke_box(g, rng, c, s=.52, h=.30):
    """Smoke hole: a low frame of blackened boards on the ridge, propped flagstone beside it."""
    c = np.asarray(c, float)
    ya = rng.normal(0, .1)
    M = st.rotz(ya)
    for k in range(4):
        d = st.rotz(k * np.pi / 2) @ np.array([0, 1.0, 0])
        at = R.At(c + M @ (d * s / 2), M @ d)
        for j, z in enumerate((.02, .17)):
            st.board(g, "TarredPine", at(-s / 2 - .05, 0, z), at(s / 2 + .05, 0, z + rng.normal(0, .008)), .155, .035, at.v(0, 1, 0), rng, col=(.55, .52, .50))
    q = np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0.0]]) * s / 2 @ M.T + c + [0, 0, .03]
    g.add("Peat", q, [(0, 1, 2), (0, 2, 3)], q[:, :2], .12, np.repeat([[0, 0, 1.0]], 4, 0))
    # soot licking down the sods on the lee side is in the paint
    g.paint(lambda P, N: (1 - .75 * np.exp(-((P[:, 0] - c[0] - .25) ** 2 + (P[:, 1] - c[1] + .15) ** 2) / .30) * (P[:, 2] > c[2] - .6))[:, None])


def _kailyard(g, rng, c, r):
    """A little ring of dry stone, turf on its top, kale stumps and angelica in it."""
    ring = np.array([c]) + np.stack([np.cos(np.linspace(0, 2 * np.pi, 200)[:-1]) * r, np.sin(np.linspace(0, 2 * np.pi, 200)[:-1]) * r * .94], 1)
    p = Path(ring, closed=True)
    nz = st.Noise(int(rng.integers(9e5)))
    h = lambda s: .82 + .14 * nz(np.column_stack([np.cos(s / p.L * 6.283), np.sin(s / p.L * 6.283)]) * 2, 1, 2)  # noqa: E731
    gs = p.L * .24
    H = lambda s: np.where(np.abs(s - gs) < .42, -.2, h(s))  # noqa: E731
    for sg in (1, -1):
        pl = X.OnPath(p, .27, .07, sg)
        Hs = H if sg > 0 else (lambda s: H(p.L - s))
        F = X.Face(p.L, Hs, rng, closed=True, tries=90, size=lambda z: (.30, .2), maxh=.26)
        F.build(g, pl, rng, X.ROCK, depth=(.22, .3), boost=1)
    X.core(g, X.OnPath(p, .27, .07), p.L, lambda s: np.maximum(H(s) - .05, 0), rng, back=.17, closed=True, col=.4)
    X.core(g, X.OnPath(p, .27, .07, -1), p.L, lambda s: np.maximum(H(p.L - s) - .05, 0), rng, back=.17, closed=True, col=.4)
    turf_cap(g, rng, p, .27, H, closed=True, skip=lambda s: np.abs(s - gs) < .48, dens=700)
    P_ = R.heap(g, c, r - .28, .06, rng, mat="MudStraw", col=.6, res=.09, seed=3, sharp=6, amp=.03)
    for k in range(9):
        q = np.array([c[0] + (k % 3 - 1) * .62 + rng.normal(0, .06), c[1] + (k // 3 - 1) * .62 + rng.normal(0, .06)])
        T.plant(g, "PL_scurvygrass_a", (*q, .04), rng, s=rng.uniform(1.5, 2.2), tint=.85)


def turf_cap(g, rng, path, hw, H, closed=False, skip=None, dens=1000, thick=.13, L=.18, over=.05, seed=0):
    """Sods laid along the top of a wall. hw: half width of the wall top; H(s): height of the stones"""
    n = int(path.L / .07)
    s = np.linspace(0, path.L, n)
    ok = np.ones(n, bool) if skip is None else ~skip(s)
    nz = st.Noise(77 + int(rng.integers(999)))
    for r in _runs(ok, closed):
        c, t, N = path.at(s[r])
        hh = np.convolve(np.pad(H(s[r]), 6, mode="edge"), np.ones(13) / 13, "valid")
        u = np.linspace(-1, 1, 15)
        W = (hw + over) * (1 + .10 * nz(np.column_stack([s[r] * 1.0, s[r] * 0]), .9, 2))
        P_ = np.zeros((len(r), 15, 3))
        P_[..., :2] = c[:, None] + N[:, None] * (u[None] * W[:, None])[..., None]
        P_[..., 2] = hh[:, None] + thick * (.35 + .65 * np.sqrt(np.clip(1 - np.abs(u) ** 2.6, 0, 1)))[None] + .02 * nz(P_[..., :2], 1.7, 3)
        S, _ = T.sod_sheet(g, rng, P_, seed=seed, amp=.02)
        for e, sg in ((0, -1), (-1, 1)):
            T.sod_edge(g, rng, S[:, e] if sg > 0 else S[::-1, e], (N * sg) if sg > 0 else (N * sg)[::-1], h=thick * 1.1, seed=e + seed, under=.08)
            T.fringe(g, rng, S[:, e], N * sg, int(np.clip(dens / 70, 1, 13)), L * .95, .0052, dead=.5)
        for e in (0, -1):
            if not closed or not ok.all():
                q = S[e] if e else S[e][::-1]
                d = (t[e] * (1 if e else -1))
                T.sod_edge(g, rng, q, np.repeat(d[None], len(q), 0), h=thick, seed=9 + e, under=.05)
        _grass_roof(g, rng, S, dens, None, L=L, seed=seed + 5, heads=3, up=.6, dead=.3)


def _midden(g, rng, c, R_=1.0):
    P_ = R.heap(g, c, R_, .32, rng, mat="ST_Trodden", col=.78, seed=5, amp=.06)
    k = P_[..., 2] > .05
    q = P_[k]
    for i in rng.choice(len(q), 26):
        X.loose(g, q[i][:2], rng.uniform(.05, .16), rng, z=q[i][2] - .02)
    R.heap(g, (c[0] + .25, c[1] + .15), .42, .36, rng, mat="AshCharcoal", col=.9, seed=8, amp=.03)
    R.heap(g, (c[0] - .45, c[1] + .1), .38, .26, rng, mat="ShingleShell", col=1.0, seed=9, amp=.03)
    for i in rng.choice(len(q), 14):                                              # bones and broken wood
        a = rng.random() * 6.28
        l = rng.uniform(.07, .2)
        p = q[i] + [0, 0, .012]
        st.tube(g, "WhaleBone", [p, p + [np.cos(a) * l * .5, np.sin(a) * l * .5, .01], p + [np.cos(a) * l, np.sin(a) * l, 0]], [.012, .008, .013], 6, .8, wob=.2, tmat="WhaleBone")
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
            st.board(g, "SilverPine", b + [0, 0, .30], b + o * .06 + [0, 0, .0], .19, .025, o, rng, col=(.7, .66, .58))
            st.board(g, "HammeredIron", b + o * .055 + [0, 0, .045], b + o * .062 + [0, 0, -.01], .20, .031, o, rng, col=.8 * np.ones(3), endwear=.002)


def _strewn(g, rng, a, b, n, bad=None):
    k = 0
    while k < n:
        t = rng.random() * 6.28
        d = rng.uniform(.92, 1.06)
        q = np.array([np.cos(t) * a * d, np.sin(t) * b * d])
        if bad and bad(q):
            continue
        w = rng.uniform(.10, .38)
        X.loose(g, q, w, rng, sink=rng.uniform(.2, .4))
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


def stone_ring(g, rng, path, H, batter=.10, ops=(), mix=X.ROCK, off=0.0, depth=(.32, .5), jut=.03, sign=1, size=None, maxh=.36, tries=190, boost=0, pins=True, core=.2, big=.12, shade=None):
    """The skin of a wall along a closed or open path. ops: (centre s, half width, top of the lintel)"""
    pl = X.OnPath(path, off, batter, sign)
    f = (lambda s: s) if sign > 0 else (lambda s: path.L - s)
    F = X.Face(path.L, lambda s: H(f(s)), rng, closed=path.closed, blocked=[(f(c) - w, f(c) + w, z) for c, w, z in ops], size=size, maxh=maxh, tries=tries, big=big)
    F.build(g, pl, rng, mix, jut=jut, depth=depth, boost=boost, pins=pins, shade=shade)
    if core:
        op = lambda s: np.any([np.abs(f(s) - c) < w for c, w, z in ops], 0) if ops else np.zeros(np.shape(s), bool)  # noqa: E731
        X.core(g, pl, path.L, lambda s: np.where(op(s), .01, H(f(s)) - .03), rng, back=core, closed=path.closed, col=.40)
    return pl


def passage(g, rng, path, s0, hw, h, deep, mix=X.ROCK, dw=.80, off=0.0, leaf=True, lintel=True):
    """A doorway through a thick stone wall: reveals, lintel slabs one behind the other, the door set back in the dark."""
    c, t, n = path.at(np.array([s0]))
    c, t, n = c[0] + n[0] * off, t[0], n[0]
    for sg in (-1, 1):                                            # reveals
        a = c + t * sg * hw - n * .03
        b = a - n * deep
        pts = [b, a] if sg < 0 else [a, b]
        p = Path(pts)
        F = X.Face(p.L, h + .05, rng, tries=70, size=lambda z: (.34, .2), maxh=.26)
        # the face looks into the opening
        F.build(g, X.OnPath(p, .0, 0, -1 if sg < 0 else -1), rng, mix, depth=(.2, .3), jut=.015)
        X.core(g, X.OnPath(p, .0, 0, -1), p.L, h + .1, rng, back=.13, col=.3)
    if lintel:
        L = X.lib()
        k = 0
        d = .16
        while k * .30 < deep:
            i = rng.choice(np.where(L["K"] == 1)[0])
            q = c - n * (.10 + k * .30)
            M = np.column_stack([np.append(t, 0), np.append(-n, 0), [0, 0, 1.0]])
            if np.linalg.det(M) < 0:
                M[:, 1] *= -1
            ys = .40 / np.ptp(L[f"p{i}_0"][:, 1])
            X.put(g, i, 0, np.array([hw * 2 + .62, ys, d / L["H"][i]]), M, np.array([q[0], q[1], h + d * .5 - .01 + rng.normal(0, .006)]), rng, mix, mirror=rng.choice([-1, 1]))
            k += 1
    for k in range(2):                                            # worn sill stones in the passage
        R.slab(g, c - n * (.12 + .42 * k), hw * 2 + .10, .46, .16, rng, .018, np.arctan2(n[0], -n[1]) + rng.normal(0, .05), tilt=.01)
    if leaf:
        at = R.At((*(c - n * (deep - .22)), .02), (*n, 0))
        R.door(g, at, dw, h - .24, rng, jamb=.10, col=(.50, .78))
        # blocking above and beside the frame
        q = np.array([at(-hw - .05, -.10, 0), at(hw + .05, -.10, 0), at(hw + .05, -.10, h), at(-hw - .05, -.10, h)])
        g.add("Peat", q, [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], np.array([[0, 0], [1, 0], [1, 1], [0, 1]]) * 1.0, .2, np.repeat(np.append(n, 0)[None], 4, 0))
    return c, t, n


def thatch(g, rng, S, N, dens=2600, seed=0, L=.34, col=.62, eave=True, brack=.12):
    """Loose straw over a thatched sheet S (outline first, ridge last), combed down the slope, tufted and slipping."""
    ar = np.linalg.norm(np.cross(S[1:, 1:] - S[:-1, :-1], S[:-1, 1:] - S[1:, :-1]), axis=-1).sum() / 2
    m = int(ar * dens)
    nz = st.Noise(400 + seed)
    p, n, _ = T.scatter(rng, S, m)
    p = T.clumped(rng, p, share=.45, k=12)
    dn = np.array([0, 0, -1.0]) + n * n[:, 2:]                        # down the slope
    dn = norm(dn + 1e-3 * rng.normal(size=dn.shape))
    sd = np.cross(n, dn)
    a = rng.normal(0, .30, m) + .55 * nz(p, 1.4, 2) + (rng.random(m) < .10) * rng.normal(0, 1.1, m)
    d = dn * np.cos(a)[:, None] + sd * np.sin(a)[:, None]
    l = L * rng.gamma(7, 1 / 7, m)
    up = rng.gamma(1.5, .006, m) + .006
    q = np.stack([p - n * .015, p + d * (l * .4)[:, None] + n * up[:, None], p + d * (l * .75)[:, None] + n * (up * 1.1)[:, None], p + d * l[:, None] + n * (up * rng.uniform(-.5, 2.2, m))[:, None]], 1)
    o = T.P.Geo()
    old = rng.random(m) < brack + .3 * smooth(nz(p + 9, .7, 3), 0, .8)
    T.P.strands(o, "pl_grass", q, rng.uniform(.0032, .0072, m), np.where(old, rng.choice([20, 24, 25], m), rng.choice([18, 19, 21, 22, 23], m)), up=n, tint=np.clip(.45 + .5 * nz(p + 3, 1.2, 3) + rng.normal(0, .12, m), 0, 1), ao=np.clip(rng.normal(.8, .15, m), .3, 1), width=lambda t: 1 - .45 * t)
    k = st.Geo()
    T.take(k, o, 1.0, .6)
    w = nz.__call__
    k.paint(lambda P, _: (col * (1 + .28 * w(P, .9, 3)))[:, None] * np.array([1, .97, .92]))
    g.join(k)
    if eave:
        e = S[:, 0]
        s = S[:, 0] - S[:, 2]
        s[:, 2] = 0
        i = np.arange(len(e))
        T.fringe(g, rng, e[i] + [0, 0, .02], norm(s[:, :2]), max(3, int(np.linalg.norm(np.diff(e, axis=0), axis=1).mean() * 170)), .16, .0040, dead=1.0, paint=col * 1.05, droop=.7)


def over_ropes(g, rng, S, spacing=.46, d=.032, tail=.35, weights=True, low=.02, rows=(.16, .40, .68), stones=(.24, .40), drop=.0):
    """Heather ropes over the roof from eave to eave, a stone in each end; two or three long ropes round the roof hold them."""
    ns, nt = S.shape[:2]
    E = S[:, 0]
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))])
    m = int(round(l[-1] / spacing))
    Nn = np.zeros_like(S)
    Nn[:, 1:-1] = np.cross(np.roll(S, -1, 0)[:, 1:-1] - np.roll(S, 1, 0)[:, 1:-1], S[:, 2:] - S[:, :-2])
    Nn[:, 0], Nn[:, -1] = Nn[:, 1], [0, 0, 1]
    Nn = norm(Nn)
    if Nn[:, 1:-1, 2].mean() < 0:
        Nn = -Nn
    ends = []
    for k in range(m):
        s = (k + .5 + rng.normal(0, .12)) * l[-1] / m
        i = np.interp(s, l, np.arange(ns))
        j = np.linspace(low * nt, nt - 1, 34)
        i2 = i + .9 * np.sin(j / nt * 5 + rng.random() * 6) + rng.normal(0, .6) * (j / nt)
        pt = T.bilerp(S, np.clip(i2, 0, ns - 1.001), j)
        nn = T.bilerp(Nn, np.clip(i2, 0, ns - 1.001), j)
        pt = pt + nn * (.030 + .008 * np.sin(j * 1.1 + k)[:, None])
        col = np.array([.50, .43, .34]) * rng.uniform(.6, 1.1)
        st.rope(g, pt, d, "HempRope", 6, np.clip(col, 0, 1))
        ends.append((pt[0], nn[0], pt[1]))
    for f in rows:
        j = f * nt
        i = np.linspace(0, ns - 1.001, ns // 2)
        jj = j + .8 * st.NZ(np.stack([i * .05, 0 * i, 0 * i + f * 9], 1), 1, 2)
        pt = T.bilerp(S, i, jj) + T.bilerp(Nn, i, jj) * .034
        st.rope(g, pt, d * .9, "HempRope", 6, (.42, .36, .29))
    if weights:
        L = X.lib()
        for (q, n, q1) in ends:
            for r in range(1 + (rng.random() < .25)):
                w = rng.uniform(*stones)
                i = int(rng.integers(L["n"]))
                dn = norm(q - q1)
                x = norm(np.cross(n, dn)) if rng.random() < .55 else dn
                M = st.frame(x=x + rng.normal(0, .15, 3), z=n)
                th = min(L["H"][i] * w * .6, .10)
                C = q + n * th * .42 + dn * rng.uniform(-.02, .05) - dn * r * .30
                X.put(g, i, 1, np.array([w, w * .75, th / L["H"][i]]), M, C, rng, X.ROCK, mirror=rng.choice([-1, 1]))
                a = np.linspace(0, 2 * np.pi, 15)
                y = np.cross(n, M[:, 0])
                st.rope(g, C + np.cos(a)[:, None] * y * w * .40 + np.sin(a)[:, None] * n * th * .56, d * .8, "HempRope", 6, (.45, .39, .31))


def _halfpath(ring, keep):
    """The part of a closed outline where keep is True, as one open line."""
    k = np.where(~keep)[0]
    if not len(k):
        return ring, True
    r = np.roll(ring, -k[0], 0); q = np.roll(keep, -k[0])
    return r[q], False


def blackhouse_cell(g, rng, a, b, x0, H, Tw, zr, n, door=None, cut=None, seed=0, soot=None, dens=2500):
    """One cell: double stone skin (the outer one seen), grassed wall head, thatch springing from the inner edge."""
    ring = st.superellipse(a - .05, b - .05, n, 900, (x0, 0))
    closed = True
    if cut is not None:
        ring, closed = _halfpath(ring, ~cut(ring))
    path = Path(ring, closed)
    Hs = outline(path, H, seed, .045)
    ops = []
    if door:
        sd = path.near((door[0], b))
        ops = [(sd, door[1] / 2 - .05, door[2] + .15)]
    stone_ring(g, rng, path, Hs, batter=.09, ops=ops, size=lambda z: (.40, .27) if z < .3 else (.27, .18), big=.14, jut=.035)
    if door:
        passage(g, rng, path, sd, door[1] / 2, door[2], .85, dw=door[1] - .20)
    # grass on the wall head
    top = lambda s: Hs(s)  # noqa: E731
    cap = Path(st.superellipse(a - .05 - .10 - Tw / 2, b - .05 - .10 - Tw / 2, n, 900, (x0, 0)) if closed else _inset(path, .10 + Tw / 2), closed)
    turf_cap(g, rng, cap, Tw / 2 - .02, lambda s: Hs(s / cap.L * path.L) - .02, closed=closed, dens=850, thick=.10, L=.15, over=.04, seed=seed)
    # thatch
    ai, bi = a - .15 - Tw + .20, b - .15 - Tw + .20
    prof = [(0, 0), (.10, .15), (.30, .42), (.6, .76), (.85, .955), (1, 1)]
    Pg, _ = hip_roof(ai, bi, 2.7, H + .10, zr - .03, prof, seed=seed, x0=x0, sag=.05, lump=.05, ns=360, nt=44)
    if cut is not None:
        pass
    S, N = T.sod_sheet(g, rng, Pg, seed=seed, col=.80, mat="ReedThatch", amp=.045)
    UVfix = None
    # the thick eave tucks under
    e = S[:, 0]
    o_ = norm((S[:, 0] - S[:, 3]) * [1, 1, 0])
    v = np.linspace(0, 1, 6)
    Q = e[:, None] + o_[:, None] * (.03 * np.sin(np.pi * v) - .10 * v)[None, :, None] + np.array([0, 0, -.18]) * v[None, :, None]
    st.sheet(g, "ReedThatch", Q, np.stack(np.broadcast_arrays(np.linspace(0, 20, len(e))[:, None], -v[None] * .11), -1), .5, out=np.concatenate([np.repeat(o_[:, None, :], 6, 1)[..., :2], np.full((len(e), 6, 1), -.2)], -1))
    thatch(g, rng, S, N, dens, seed)
    over_ropes(g, rng, S)
    if soot:
        g.paint(lambda P, _n: (1 - .55 * np.exp(-((P[:, 0] - soot[0]) ** 2 + (P[:, 1] - soot[1]) ** 2) / .35) * (P[:, 2] > zr - .7))[:, None])
    return path, Hs, (sd if door else None), S


def _inset(path, d):
    return path.p - path.nn * d


def _foot_ring(g, rng, path, doors, dens=1.0, L=.19, nettles=.25, r=.75):
    s = np.linspace(0, path.L, 500)
    p, _, o = path.at(s)
    c = [path.at(np.array([d]))[0][0] for d in doors]
    T.foot(g, rng, p, o, dens, L, avoid=lambda q: np.any([np.hypot(*(q - k).T) < r for k in c], 0) if c else np.zeros(len(q), bool), nettles=nettles)


def _threshold(g, rng, c, n, R_=1.1, flags=3, seed=2):
    c, n = np.asarray(c), np.asarray(n)
    T.mud(g, rng, c + n * R_ * .95, R_, seed=seed)
    for i in range(flags):
        R.slab(g, c + n * (.30 + .60 * i) + rng.normal(0, .06, 2), rng.uniform(.55, .85), rng.uniform(.42, .58), .15, rng, .012, np.arctan2(n[0], -n[1]) + rng.normal(0, .25))


def blackhouse_a(name="blackhouse_a"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    a, b = 6.2, 3.5
    path, Hs, sd, S = blackhouse_cell(g, rng, a, b, 0, 1.78, 1.05, 3.45, 3.2, (1.1, .96, 1.42), seed=1, soot=(-1.0, 0), dens=1350)
    c, _, n = (q[0] for q in path.at(np.array([sd])))
    _foot_ring(g, rng, path, [sd])
    _threshold(g, rng, c, n)
    R.peat_stack(g, R.At((-a - .42, -.3, 0), (-1, 0, 0)), rng, 1.8, .9, 1.05)
    R.tub(g, R.At((2.15, b + .42, 0), (0, 1, 0)), rng, r=.26, h=.62, water=.84)
    _leaning(g, rng, (-.15, b + .03, 0), 2, 1.45)
    _strewn(g, rng, a + .7, b + .7, 12, lambda q: np.hypot(q[0] - 1.1, q[1] - b - 1) < 1.4)
    finish(g, name, "+y", smoke=(-1.0, 0, 3.45), door=(c[0], c[1] + .05, 0), ridge=3.45)


def blackhouse_b(name="blackhouse_b"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    a, b, n_ = 6.6, 3.5, 3.2
    ab, bb = 4.4, 3.15
    xb = a + ab - 1.75
    path, Hs, sd, S = blackhouse_cell(g, rng, a, b, 0, 1.78, 1.05, 3.45, n_, (-1.4, .96, 1.42), seed=2, soot=(-1.8, 0), dens=800)
    inside = lambda p: (np.abs(p[:, 0] / a) ** n_ + np.abs(p[:, 1] / b) ** n_) < .985  # noqa: E731
    p2, H2, sd2, S2 = blackhouse_cell(g, rng, ab, bb, xb, 1.60, 1.0, 3.0, n_, (xb + .5, 1.20, 1.36), cut=inside, seed=3, dens=800)
    for pt, s in ((path, sd), (p2, sd2)):
        c, _, n = (q[0] for q in pt.at(np.array([s])))
        _threshold(g, rng, c, n, 1.0 if pt is path else 1.25, seed=int(s))
        _foot_ring(g, rng, pt, [s])
    R.peat_stack(g, R.At((-a - .45, .6, 0), (-1, 0, 0)), rng, 2.2, 1.0, 1.15)
    R.tub(g, R.At((-2.45, b + .42, 0), (0, 1, 0)), rng, r=.27, h=.62, water=.84)
    _leaning(g, rng, (xb - 1.1, bb + .03, 0), 3, 1.4)
    c_ = np.array([xb + 1.9, bb + 1.15])                                                  # the dung heap: straw sticking out, growth round it
    P_ = R.heap(g, c_, .85, .45, rng, mat="MudStraw", col=.85, res=.04, seed=12, amp=.07, foot=True)
    q = P_[P_[..., 2] > .02]
    q = q[rng.integers(0, len(q), 1500)] + np.column_stack([rng.normal(0, .02, (1500, 2)), np.full(1500, -.012)])
    T.blades(g, rng, q, rng.random(1500) * 6.28, .16 * rng.gamma(5, 1 / 5, 1500), rng.uniform(.0025, .0045, 1500), rng.uniform(1.0, 1.7, 1500), rng.uniform(-.2, .8, 1500), rng.choice(T.DEAD, 1500), 3, tint=.75)
    a_ = np.linspace(0, 2 * np.pi, 60)
    o_ = np.stack([np.cos(a_), np.sin(a_)], 1)
    T.foot(g, rng, c_ + o_ * .80, o_, 1.0, .20, nettles=.8)
    _strewn(g, rng, a + 1.2, b + .8, 12, lambda q: q[1] > b - .2 and abs(q[0]) < 10 and abs(q[1]) < b + 1.8)
    c, _, n = (q[0] for q in path.at(np.array([sd])))
    finish(g, name, "+y", smoke=(-1.8, 0, 3.45), door=(c[0], c[1] + .05, 0), ridge=3.45)


def gable_roof(g, rng, x0, x1, hy, ze, zr, seed=0, thick=.20, dens=900, L=.20, nu=80, nv=None, bark=True, ends=(True, True), sag=.06, over=0.0, poles=True, heads=2, under=False):
    """Turf roof with its ridge along X. ze: height of the sod surface at the eave |y| = hy. The ends show the cut sods."""
    nv = nv or int((x1 - x0) / .10)
    u = np.linspace(-1, 1, nu)
    x = np.linspace(x0, x1, nv)
    h = zr - (np.sqrt((np.abs(u) * (zr - ze)) ** 2 + .13 ** 2) - .13) - .05 * np.sin(np.pi * np.abs(u)) * (zr - ze)
    V, U = np.meshgrid(x, u * hy, indexing="ij")
    t = (x - x0) / (x1 - x0)
    nz = st.Noise(900 + seed)
    Z = h[None] - sag * np.sin(np.pi * t)[:, None] * (1 - .5 * np.abs(u))[None] + .035 * nz(np.stack([V, U], -1), .7, 2)
    U = U + (.05 * nz(np.stack([V * 1.0, U * 0 + np.sign(U)], -1), .6, 2)) * np.abs(u)[None] ** 3
    S, N = T.sod_sheet(g, rng, np.stack([V, U, Z], -1), seed=20 + seed, amp=.03)
    for e, sg in ((0, -1), (-1, 1)):
        E = S[:, e] if sg > 0 else S[:, e]
        o = np.repeat([[0, float(sg)]], len(E), 0)
        T.sod_edge(g, rng, E if sg < 0 else E[::-1], o, h=thick, seed=seed + e, under=.10)
        if bark:
            _bark(g, rng, (E if sg < 0 else E[::-1]) - [0, 0, thick * .92], o)
        T.fringe(g, rng, E - [0, 0, .005], o, 15, .21, .0054, dead=.55)
        T.fringe(g, rng, E - [0, 0, .11], o, 7, .14, .0046, dead=.95, paint=.9)
        if poles:                                                     # the eaves pole that holds the sods, on wooden hooks
            q = E + o @ np.array([[1, 0, 0], [0, 1, 0]]) * .035 - [0, 0, thick * .72]
            i = np.linspace(0, len(q) - 1, 26).astype(int)
            st.tube(g, "Driftwood", q[i] + rng.normal(0, .004, (26, 3)), np.linspace(.045, .034, 26), 10, st.wood_tint(rng, .36, .56), wob=.12)
    for e, sg, on in ((0, -1, ends[0]), (-1, 1, ends[1])):
        if on:
            E = S[e]
            o = np.repeat([[float(sg), 0]], len(E), 0)
            T.sod_edge(g, rng, E if sg > 0 else E[::-1], o, h=thick, seed=seed + 5 + e, under=.06)
            T.fringe(g, rng, E - [0, 0, .005], o, 13, .19, .0054, dead=.6); T.fringe(g, rng, E - [0, 0, .10], o, 5, .13, .0046, dead=.9)
    if under:
        q = S - [0, 0, thick * .8]
        t_ = st.tile("BirchBark")
        st.sheet(g, "BirchBark", q, np.stack([V / t_, U / t_], -1), .42, out=(0, 0, -1))
    _grass_roof(g, rng, S, dens, None, L=L, seed=seed, heads=heads, dead=.32)
    return S, N


def ridge_z(S, x):
    m = S.shape[1] // 2
    return np.interp(x, S[:, m, 0], S[:, m, 2])


def bothy(name, hx, hy, He, zr, door_y=0.0, leanto=False):
    """Shieling hut: rough boulder walls with rounded corners, stone gables, a sod roof, a hole of a door."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    path = Path(st.rounded([(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)], .75, True, 14), True)
    ze = He + .02
    rise = zr - ze - .20
    f = lambda p: np.where(np.abs(p[:, 0]) > hx - .75, np.maximum(He, He + rise * (1 - np.abs(p[:, 1]) / hy) - .02), He)  # noqa: E731
    H = outline(path, f, 4, .03)
    sd = path.near((hx, door_y))
    dh, dw = 1.16, .74
    stone_ring(g, rng, path, H, batter=.08, ops=[(sd, dw / 2 - .03, dh + .14)], size=lambda z: (.44, .3) if z < .35 else (.29, .19), big=.2, jut=.045, depth=(.32, .5))
    c, t, n = passage(g, rng, path, sd, dw / 2 + .02, dh, .52, dw=dw - .16)
    S, N = gable_roof(g, rng, -hx - .02, hx + .10, hy + .10, ze, zr, seed=len(name) + int(hx * 10), dens=1300, L=.22, sag=.05)
    # sods weighted with stones along the eaves
    for sg in (-1, 1):
        for x in np.arange(-hx + .4, hx, rng.uniform(.7, .95)):
            i = np.interp(x + rng.normal(0, .08), S[:, 0, 0], np.arange(len(S)))
            j = (S.shape[1] - 1) * (.5 + sg * rng.uniform(.36, .43))
            q = T.bilerp(S, np.array([i]), np.array([j]))[0]
            X.loose(g, q[:2], rng.uniform(.18, .32), rng, z=q[2] - .03, sink=.15)
    _smoke_stone(g, rng, (-.4, 0, ridge_z(S, -.4)))
    _foot_ring(g, rng, path, [sd], 1.0, .17, .15, .62)
    _threshold(g, rng, c, n, .85, 2, seed=5)
    if leanto:
        _leanto(g, rng, hx, hy, He)
    R.peat_stack(g, R.At((hx + .95, 1.65 if not leanto else 1.75, 0), (1, 0, 0) if False else (0, 1, 0)), rng, 1.35, .80, .92)
    _strewn(g, rng, hx + .6, hy + .6, 11, lambda q: (q[0] > hx - .2 and abs(q[1]) < 1.3) or (leanto and q[1] < 0))
    finish(g, name, "+x", smoke=(-.4, 0, zr), door=(c[0] + .05, c[1], 0), ridge=zr)


def _smoke_stone(g, rng, c):
    """A smoke hole ringed with flat stones and a slab to shift against the wind."""
    c = np.asarray(c, float)
    for k in range(7):
        a = k * 6.283 / 7 + rng.normal(0, .1)
        X.loose(g, c[:2] + .20 * np.array([np.cos(a), np.sin(a)]), rng.uniform(.16, .24), rng, z=c[2] - .045 - abs(np.sin(a)) * .10, flat=.6, sink=.1, yaw=a + 1.57)
    a = np.linspace(0, 6.283, 17)[:-1]
    q = np.vstack([np.stack([c[0] + np.cos(a) * .15, c[1] + np.sin(a) * .15, np.full(16, c[2] + .015)], 1), [[c[0], c[1], c[2] + .012]]])
    g.add("Peat", q, [(i, (i + 1) % 16, 16) for i in range(16)], q[:, :2], .08)
    R.slab(g, c[:2] + [-.24, .10], .40, .32, .055, rng, c[2] + .06, .4, tilt=.12)
    g.paint(lambda P, N: (1 - .70 * np.exp(-((P[:, 0] - c[0] - .2) ** 2 + (P[:, 1] - c[1] + .1) ** 2) / .22) * (P[:, 2] > c[2] - .5))[:, None])


def _leanto(g, rng, hx, hy, He):
    """The lookout's lean-to on the -y side: driftwood posts, a sod pent roof, a stone windbreak, a bench, a horn on its peg."""
    x0, x1 = -hx + .25, hx - .55
    yh, zh, yl, zl = -hy + .12, He + .06, -hy - 1.95, 1.33
    # sod roof
    nu, nv = 40, 50
    V, U = np.meshgrid(np.linspace(x0 - .12, x1 + .12, nv), np.linspace(0, 1, nu), indexing="ij")
    Y = yl + (yh - yl) * U
    Z = zl + .16 + (zh - zl) * U - .05 * np.sin(np.pi * U) + .03 * st.NZ(np.stack([V, Y], -1), .9, 2)
    S, N = T.sod_sheet(g, rng, np.stack([V, Y, Z], -1), seed=33, amp=.025)
    e = S[:, 0]
    o = np.repeat([[0, -1.0]], len(e), 0)
    T.sod_edge(g, rng, e, o, .15, 3, .08); _bark(g, rng, e - [0, 0, .14], o); T.fringe(g, rng, e, o, 15, .20, .0054, dead=.55)
    for k, sg in ((0, -1), (-1, 1)):
        E = S[k]
        oo = np.repeat([[float(sg), 0]], len(E), 0)
        T.sod_edge(g, rng, E if sg > 0 else E[::-1], oo, .15, 7 + k, .05); T.fringe(g, rng, E, oo, 13, .18, .0054, dead=.6)
    _grass_roof(g, rng, S, 950, None, L=.17, seed=9, heads=3)
    # under it: poles and bark
    q = S - [0, 0, .15]
    st.sheet(g, "BirchBark", q, np.stack([V / .8, Y / .8], -1), .45, out=(0, 0, -1))
    for x in np.arange(x0, x1 + .05, .42):
        st.pole(g, "LogBarkless", (x + rng.normal(0, .03), yl - .16, zl - .02), (x + rng.normal(0, .03), yh, zh - .03), .042, rng, sides=9, col=st.wood_tint(rng, .5, .75))
    ps = (x0 + .12, (x0 + x1) / 2 + .1, x1 - .08)
    st.pole(g, "Driftwood", (x0 - .2, yl + .05, zl - .10), (x1 + .2, yl + .05, zl - .09), .07, rng, sides=12, wob=.16, col=(.7, .68, .64))
    for x in ps:
        st.pole(g, "Driftwood", (x, yl + .06, -.1), (x + rng.normal(0, .05), yl + .05, zl - .13), .075, rng, r1=.06, sides=12, wob=.18, col=st.wood_tint(rng, .6, .8))
        a = np.linspace(0, 6.283 * 3, 40)
        st.rope(g, np.stack([x + np.cos(a) * .082, yl + .05 + np.sin(a) * .095, zl - .16 + a * .006], 1), .012, "HempRope", 6, (.6, .54, .44))
    # windbreak at the west end
    p = Path([(x0 - .12, yl - .05), (x0 - .12, yh + .15)])
    for sg in (1, -1):
        F = X.Face(p.L, 1.06, rng, tries=90, size=lambda z: (.30, .2), maxh=.26)
        F.build(g, X.OnPath(p, .23, .05, sg), rng, depth=(.18, .26))
        X.core(g, X.OnPath(p, .23, .05, sg), p.L, 1.0, rng, back=.14, col=.35)
    _cheek(g, rng, p, .23, 1.06, 0)
    turf_cap(g, rng, p, .22, lambda s: 1.02 + 0 * s, dens=800, L=.14, thick=.10)
    # bench: a drift log on two stones, sheepskin-pale with sitting
    yb = -hy - .42
    st.pole(g, "Driftwood", (x0 + .45, yb, .43), (x1 - .5, yb - .02, .42), .125, rng, sides=16, wob=.10, col=(.85, .82, .78), flat=.8)
    for x in (x0 + .75, x1 - .85):
        X.loose(g, (x, yb), .40, rng, z=0, top=.345, sink=.05, lod=1, kinds=(0, 1))
    T.mud(g, rng, ((x0 + x1) / 2, yl + .75), 1.15, .03, 8, stretch=(1.35, .8))
    # the horn
    hp = np.array([ps[-1] - .02, yl + .16, 1.12])
    t = np.linspace(0, 1, 16)[:, None]
    q = hp + np.concatenate([.05 + 0 * t, .10 + .10 * np.sin(t * 2.6), .16 - .42 * t], 1)
    st.tube(g, "WhaleBone", q, .012 + .034 * t[:, 0] ** 1.2, 12, (.62, .47, .30), wob=.05, tmat="Peat")
    st.rope(g, [q[2], hp + [0, .02, .14], hp + [0, -.02, .20], hp + [0, .02, .13], q[11]], .007, "HempRope", 5, (.5, .4, .3))
    st.pole(g, "LogBarkless", hp + [0, -.12, .17], hp + [0, .09, .22], .013, rng, sides=7, n=4)


def _cheek(g, rng, p, hw, H, end, mix=X.ROCK, batter=.05):
    """Closes the end of a two-faced wall. end 0 = start, -1 = end of the path"""
    c, t, n = p.at(np.array([0.0 if end == 0 else p.L]))
    c, t, n = c[0], t[0], n[0]
    a, b = c + n * hw, c - n * hw
    q = Path([b, a] if end == -1 else [a, b])
    # Path normal points right of travel
    d = t if end == -1 else -t
    if q.nn[0] @ d < 0:
        q = Path(q.p[::-1])
    h = H if not callable(H) else float(H(np.array([0.0 if end == 0 else p.L]))[0])
    F = X.Face(q.L, h, rng, tries=80, size=lambda z: (.46, .2), maxh=.30)
    F.build(g, X.OnPath(q, .04, .02), rng, mix, depth=(.22, .34), jut=.02)
    X.core(g, X.OnPath(q, .0, .02), q.L, h - .03, rng, back=.10, col=.35)


def _hull(g, rng, L=6.2, B=1.55, D=.58, strakes=5, at=None, mat="TarredPine", oars=True):
    """A small clinker boat: lapped strakes, stems, frames, thwarts. at(p) -> world; the boat lies along X, keel at z = 0."""
    n = 40
    t = np.linspace(-1, 1, n)
    at = at or (lambda p: p)
    w = lambda k: B / 2 * np.clip(1 - np.abs(t) ** 2.3, 0, 1) ** .72 * np.sin(k * np.pi / 2) ** .62  # noqa: E731
    z = lambda k: D * (k ** 1.55) * (1 + .0 * t) + .34 * np.abs(t) ** 2.6 * k + .15 * np.abs(t) ** 3.2 * (1 - k)  # noqa: E731
    xk = lambda k: t * (L / 2) * (.86 + .14 * k)  # noqa: E731
    th = .018
    for sg in (-1, 1):
        for s in range(strakes):
            k0, k1 = max(s / strakes - .035, .02), (s + 1) / strakes
            kk = np.linspace(k0, k1, 5)
            P_ = np.stack([np.stack([xk(k), sg * w(k), z(k)], -1) for k in kk], 1)
            o = np.zeros_like(P_); o[..., 1] = sg * .8; o[..., 2] = -.55
            lap = (1 - (kk - k0) / (k1 - k0)) * th * .9
            out = P_ + o * (lap[None, :, None] + th * .3)
            inn = out - o * th
            tl = st.tile(mat)
            u = np.linspace(0, .17, 5)[None] / tl + rng.random()
            uv = np.stack(np.broadcast_arrays(u, (xk(.5)[:, None] + rng.random() * 3) / tl), -1)
            c = st.wood_tint(rng, .75, 1)
            A_ = at(out.reshape(-1, 3)).reshape(out.shape); B_ = at(inn.reshape(-1, 3)).reshape(out.shape)
            st.sheet(g, mat, A_, uv, c, out=(A_ - B_)); st.sheet(g, mat, B_, uv, c * .8, out=(B_ - A_))
            for e in (0, -1):
                st.sheet(g, mat, np.stack([A_[:, e], B_[:, e]], 1), np.stack([uv[:, e], uv[:, e] + .02], 1), c * .7, away=(A_[:, 2:3] + B_[:, 2:3]).mean((0, 1)))
            for x in np.arange(-L / 2 * .9, L / 2 * .9, .17):                                   # clench nails
                i = np.interp(x, xk(k1), np.arange(n))
                q = T.bilerp(out, np.array([i]), np.array([.35]))[0]
                a_ = at(np.array([q, q + o[0, 0] * .006]))
                st.tube(g, "HammeredIron", a_, .006, 5, .6)
    for sg in (-1, 1):                                                                            # stems
        q = np.array([[sg * L / 2 * .86, 0, .13], [sg * L / 2 * .93, 0, .28], [sg * L / 2 * .985, 0, .55], [sg * L / 2 * 1.02, 0, D + .42], [sg * L / 2 * 1.04, 0, D + .60]])
        q = at(resample(q, 12)); st.tube(g, mat, q, np.linspace(.045, .035, 12), 10, (.8, .8, .8), wob=.06)
    q = at(np.stack([np.linspace(-L / 2 * .86, L / 2 * .86, 20), 0 * np.zeros(20), .02 + .13 * np.abs(np.linspace(-1, 1, 20)) ** 3.2], 1)); st.tube(g, mat, q, .038, 8, (.75, .75, .75))
    for x in np.linspace(-.62, .62, 6):                                                           # frames
        i = np.interp(x, t, np.arange(n))
        ks = np.linspace(.05, 1, 9)
        half = np.array([[np.interp(i, np.arange(n), xk(k)), np.interp(i, np.arange(n), w(k)) - .03, np.interp(i, np.arange(n), z(k)) + .03] for k in ks])
        q = np.vstack([half[::-1] * [1, -1, 1], half])
        st.tube(g, "SilverPine", at(q), .024, 8, st.wood_tint(rng, .55, .8), wob=.1)
    for x in (-.42, .0, .42):
        i = np.interp(x, t, np.arange(n))
        y = np.interp(i, np.arange(n), w(.72)) - .02
        zz = np.interp(i, np.arange(n), z(.72))
        a_ = at(np.array([[x * L / 2 * .95, -y, zz], [x * L / 2 * .95, y, zz], [x * L / 2 * .95, 0, zz + 1.0]]))
        st.board(g, "SilverPine", a_[0], a_[1], .21, .028, a_[2] - (a_[0] + a_[1]) / 2, rng, col=st.wood_tint(rng, .65, .85))
    for sg in (-1, 1):                                                                            # gunwales
        q = np.stack([xk(1), sg * (w(1) + .012), z(1) + .012], 1)
        st.tube(g, "SilverPine", at(q), .021, 7, (.62, .58, .52))
    if oars:
        for sg in (-1, 1):
            a_ = at(np.array([[-L * .36, sg * .22, D * .72 + .07], [L * .22, sg * .25, D * .72 + .09], [L * .22, sg * .25, D * .72 + 1]]))
            st.pole(g, "SilverPine", a_[0], a_[1], .024, rng, r1=.027, sides=9)
            d = norm(a_[1] - a_[0])
            st.board(g, "SilverPine", a_[1] - d * .06, a_[1] + d * .62, .12, .018, a_[2] - a_[1], rng, taper=(.5, 1.0))


def naust(name, hl, hw, He, zr, boat=False):
    """Boathouse: a horseshoe of dry stone dug into the bank, sods over driftwood rafters, open to the sea at +X under a rough plank gable."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    Tw = .95 if not boat else 1.05                                            # wall thickness
    ow = hw + Tw                                                              # outer half width
    cl = Path(st.rounded([(hl, hw + Tw / 2), (-hl, hw + Tw / 2), (-hl, -hw - Tw / 2), (hl, -hw - Tw / 2)], [0, 1.15, 1.15, 0], False, 16))
    ze = He + .10
    rise = zr - ze - .22
    f = lambda p: np.where(p[:, 0] < -hl + .55, np.maximum(He, He + rise * (1 - np.abs(p[:, 1]) / (hw + .5)) - .02), He)  # noqa: E731
    H = outline(cl, f, 6, .03)
    big = lambda z: (.46, .30) if z < .4 else (.33, .21)  # noqa: E731
    stone_ring(g, rng, cl, H, batter=.07, off=Tw / 2, size=big, big=.2, jut=.05, mix=SHORE)
    stone_ring(g, rng, cl, H, batter=.03, off=Tw / 2 - .02, sign=-1, size=big, big=.12, jut=.03, mix=SHORE, tries=120, shade=lambda P: .82)
    for e in (0, -1):
        _cheek(g, rng, cl, Tw / 2 - .02, He, e, SHORE)
    S, N = gable_roof(g, rng, -hl - .15, hl + .28, hw + Tw * .72, ze, zr, seed=len(name) + int(hl), dens=950 if boat else 1150, L=.20, sag=.12, under=True)
    # timbers
    zr2, zu = zr - .26, (zr - ze) / (hw + Tw * .72)
    n_ = int(2 * hl / .62)
    st.pole(g, "Driftwood", (-hl - .05, 0, zr2 - .10), (hl + .22, 0, zr2 - .10), .085, rng, r1=.07, sides=12, wob=.14, col=(.55, .53, .50))
    for i in range(n_ + 1):
        x = -hl + .12 + i * (2 * hl - .1) / n_
        for sg in (-1, 1):
            y = hw + Tw * .55
            st.pole(g, "LogBarkless", (x + rng.normal(0, .03), sg * y, zr2 - y * zu + .02), (x + rng.normal(0, .03), -sg * .06, zr2 + .02), .048, rng, sides=8, col=st.wood_tint(rng, .42, .66))
    for sg in (-1, 1):
        for k in (.35, .7):
            y = (hw + Tw * .5) * k
            st.pole(g, "LogBarkless", (-hl, sg * y, zr2 - y * zu + .10), (hl + .2, sg * y, zr2 - y * zu + .10), .035, rng, sides=7, col=st.wood_tint(rng, .4, .6))
        st.beam(g, "Driftwood", (-hl + .2, sg * (hw + .30), He + .03), (hl + .20, sg * (hw + .30), He + .03), .20, .11, (0, 0, 1), rng, col=(.6, .58, .54))
    # tie beam and the plank gable above it
    st.pole(g, "Driftwood", (hl - .02, -ow + .15, He + .10), (hl - .02, ow - .15, He + .12), .11, rng, r1=.095, sides=14, wob=.14, col=(.75, .72, .68))
    at = R.At((hl + .06, 0, He + .14), (1, 0, 0))
    un = lambda x: zr - .24 - (He + .14) - abs(x) * zu  # noqa: E731
    R.planks(g, "SilverPine", at, -(hw + .25), hw + .25, .0, 0, rng, top=lambda x: max(un(x), .0), over=True, w=(.14, .24), col=(.55, .95), dirt=False)
    for sg in (-1, 1):
        a = np.array([hl + .30, sg * .0, zr - .16]); b = np.array([hl + .30, sg * (hw + Tw * .80), zr - .16 - (hw + Tw * .80) * zu])
        st.board(g, "SilverPine", a, b, .18, .034, (1, 0, 0), rng, col=st.wood_tint(rng, .55, .8), nw=5)
    # the slip: logs half sunk, worn by keels, shingle around them
    for x in np.arange(-hl + .7, hl + 2.5, .92):
        w = .78 if x < hl else 1.0
        st.pole(g, "Driftwood", (x + rng.normal(0, .05), -w, .015 + rng.normal(0, .01)), (x + rng.normal(0, .05), w, .02), .062, rng, sides=10, wob=.16, col=st.wood_tint(rng, .5, .85))
    for x0_, x1_ in ((-hl + .1, hl + .4),):
        q, w_ = np.meshgrid(np.linspace(x0_, x1_, int((x1_ - x0_) / .06)), np.linspace(-hw - .1, hw + .1, int(2 * hw / .06)), indexing="ij")
        z = .022 + .014 * st.NZ(np.stack([q, w_], -1), 1.6, 3) + .012 * st.NZ(np.stack([q, w_], -1), 8, 2) + .05 * smooth(np.abs(w_), hw - .5, hw) * smooth(-q, -hl, -hl + .6) - .10 * smooth(q + .16 * st.NZ(np.stack([q, w_], -1), 1.1, 3), hl - .05, hl + .35)
        st.sheet(g, "ShingleShell", np.stack([q, w_, z], -1), np.stack([q, w_], -1) / st.tile("ShingleShell"), .72, out=(0, 0, 1))
    T.mud(g, rng, (hl + 1.9, 0), 2.1, .035, 4, mat="ShingleShell", stretch=(1.05, .95), col=.95)
    for _ in range(330):                                                       # beach pebbles
        x, y = hl + rng.uniform(-3.0, 4.0), rng.normal(0, 1.0)
        X.loose(g, (x, y), rng.uniform(.035, .11), rng, z=.022, mix=SHORE, sink=.2, kinds=(0, 2, 3), lod=3)
    for _ in range(46):
        x, y = hl + rng.uniform(.2, 3.8), rng.normal(0, 1.1)
        X.loose(g, (x, y), rng.uniform(.06, .24), rng, z=.0, mix=SHORE, sink=.25, kinds=(0, 2, 3))
    if boat:
        R_ = np.array([1.0, 0, .075])
        yaw = st.rotz(.02) @ np.array([[1, 0, 0], [0, np.cos(.06), -np.sin(.06)], [0, np.sin(.06), np.cos(.06)]])
        _hull(g, rng, 6.4, 1.6, .60, at=lambda p: p @ yaw.T + R_)
    else:
        R.tub(g, R.At((-hl + 1.2, -hw + .55, 0), (1, 0, 0)), rng, r=.25, h=.62)
        for k in range(3):                                                    # floats, coiled rope
            a = np.linspace(0, 6.283 * 4, 90)
            st.rope(g, np.stack([-hl + 2.3 + np.cos(a) * (.24 - a * .003), -hw + .5 + np.sin(a) * (.24 - a * .003), .05 + a * .003 + k * .055], 1), .026, "TarredRope", 7, .9)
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


SHORE = X.Mix({"ST_GreyFieldstone": .46, "BasaltFieldstoneA": .28, "BasaltFieldstoneB": .14, "GneissLichen": .12}, .6, 1.0)


def dyke(g, rng, pts, H=1.28, hw=.42, seed=0, cap=True, ends=(True, True), dens=2100, mix=X.ROCK):
    """Double drystone dyke with sods along the top."""
    p = Path(pts)
    nz = st.Noise(330 + seed)
    h = lambda s: H + .06 * nz(np.column_stack([np.asarray(s, float), 0 * np.asarray(s, float)]), .55, 2)  # noqa: E731
    for sg in (1, -1):
        f = h if sg > 0 else (lambda s: h(p.L - s))
        F = X.Face(p.L, f, rng, size=lambda z: (.44, .28) if z < .3 else (.30, .2), maxh=.32, big=.15)
        pl = X.OnPath(p, hw, .11, sg)
        F.build(g, pl, rng, mix, depth=(.28, .40), jut=.04)
        X.core(g, pl, p.L, lambda s: f(s) - .03, rng, back=.19, col=.38)
    for e, on in zip((0, -1), ends):
        if on:
            _cheek(g, rng, p, hw - .03, h, e, mix, .11)
    if cap:
        turf_cap(g, rng, p, hw - .11 * H + .02, lambda s: h(s) - .02, dens=dens, L=.17, thick=.13, seed=seed)
    return p, h


def garth_a(name="garth_a"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    y = np.linspace(-4, 4, 30)
    pts = np.stack([.12 * np.sin(np.pi * (y + 4) / 8), y], 1)
    p, h = dyke(g, rng, pts, 1.26, .47, 1)
    for sg in (1, -1):
        s = np.linspace(0, p.L, 200)
        c, _, n = p.at(s)
        T.foot(g, rng, c + n * sg * .46, n * sg, 1.05, .20, nettles=.22 if sg > 0 else .1)
    for _ in range(9):
        sg = rng.choice([-1, 1])
        X.loose(g, (sg * rng.uniform(.58, .78), rng.uniform(-3.8, 3.8)), rng.uniform(.10, .30), rng, sink=.25)
    finish(g, name, "+x", ridge=1.5)


def garth_b(name="garth_b"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    gw = 2.0
    for sg in (-1, 1):
        a, b = sg * 4.0, sg * (gw / 2 + .30)
        p, h = dyke(g, rng, [(0, min(a, b)), (0, max(a, b))], 1.24, .47, 3 + sg)
        for f in (1, -1):
            c, _, n = p.at(np.linspace(0, p.L, 100))
            T.foot(g, rng, c + n * f * .46, n * f, 1.0, .19, nettles=.15)
    L = X.lib()
    for sg, hh, w in ((-1, 1.92, .30), (1, 1.80, .34)):                                # standing stones for posts
        i = X.upright(rng)
        M = st.frame(x=(rng.normal(0, .02), rng.normal(0, .02), 1), z=(1, 0, 0))
        X.put(g, i, 0, np.array([hh + .15, w / np.ptp(L[f"p{i}_0"][:, 1]), .30 / L["H"][i]]), M, np.array([0, sg * (gw / 2 + .13), hh / 2 - .08]), rng, X.Mix({"GneissLichen": 1}, .85, 1))
    g0, g1 = -gw / 2 + .10, gw / 2 - .06                                                # the hurdle
    sg_ = lambda y: -.045 * (y - g0) / (g1 - g0)  # it hangs a little  # noqa: E731
    for y in (g0, g1):
        st.pole(g, "Driftwood", (.0, y, .07 + sg_(y)), (.0, y + rng.normal(0, .02), 1.24 + sg_(y)), .043, rng, sides=10, col=st.wood_tint(rng, .65, .85))
    for z in (.21, .44, .67, .90, 1.13):
        st.board(g, "SilverPine", (.045 + rng.normal(0, .004), g0 - .07, z + sg_(g0) + rng.normal(0, .012)), (.045, g1 + .07, z + sg_(g1) + rng.normal(0, .012)), .085, .024, (1, 0, 0), rng, col=st.wood_tint(rng, .6, .95), dirt=R.low_dirt())
    st.board(g, "SilverPine", (.072, g0 + .02, .17), (.072, g1 - .03, 1.12), .08, .022, (1, 0, 0), rng, col=(.72, .7, .65))
    for y in (g0, g1):
        for z in (.21, .44, .67, .90, 1.13):
            st.tube(g, "SilverPine", [(-.05, y, z + sg_(y)), (.085, y, z + sg_(y))], .011, 7, .5)
    for z in (.36, 1.02):                                                                 # hide-rope hinges round the stone
        a = np.linspace(0, 6.283 * 2, 40)
        st.rope(g, np.stack([np.cos(a) * (.10 + .08 * np.sin(a / 4)), g0 - .125 + np.sin(a) * .14, z + a * .004], 1), .020, "TarredRope", 7)
    st.pole(g, "LogBarkless", (.06, g1 - .10, .80), (.05, g1 + .26, .83), .018, rng, sides=8, n=4)
    a = np.linspace(0, 6.283, 20)
    st.rope(g, np.stack([.02 + np.cos(a) * .11, g1 + .16 + np.sin(a) * .19, .82 + .02 * np.sin(a)], 1), .014, "HempRope", 6)
    T.mud(g, rng, (0, 0), 1.0, .03, 6, stretch=(1.25, .95))
    R.flags(g, [(-.45, .1), (.12, -.2), (.55, .25)], rng, (.4, .6), .13, .01)
    for _ in range(6):
        X.loose(g, (rng.choice([-1, 1]) * rng.uniform(.6, .8), rng.uniform(1.3, 3.8) * rng.choice([-1, 1])), rng.uniform(.1, .24), rng, sink=.25)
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


def cone_wall(g, rng, r, z0, z1, band=.9, mix=X.ROCK, size=None, maxh=.34, tries=150, depth=(.3, .45), jut=.04, boost=0, core=.2, pins=True, big=.12, c=(0, 0), shade=None, base=None, lodf=None, cell=.01, pin_boost=0, cres=.12):
    """Laid stone round a cone, in bands that hand their ragged top on to the next, so that no line shows."""
    z = z0
    sky = base
    while z < z1 - .05:
        zt = min(z + band, z1)
        if z1 - zt < band * .4:
            zt = z1
        pl = Cone(r, (z + zt) / 2, c=c)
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
        F.build(g, pl, rng, mix, depth=depth, jut=jut, boost=boost if lodf is None else lodf(z), pins=pins, shade=shade)
        if core:
            X.core(g, pl, L, zt + .02, rng, back=core, closed=True, col=.34, z0=max(z - .3, z0 - .1), res=cres)
        sky = np.minimum(F.sky, zt + .3)
        z = zt
    return sky


def cairn_a(name="cairn_a"):
    """Waymarker: a man-high pile of field stones with a pointer on top, an offering slab before it."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    H = 2.5
    prof = PchipInterpolator([0, .3, .9, 1.6, 2.0, 2.25], [1.27, 1.17, .93, .60, .38, .26])
    r = lambda z: prof(np.clip(z, 0, 2.25)) * 1.0  # noqa: E731
    cone_wall(g, rng, r, 0, 2.02, band=.42, size=lambda z: (.40, .3) if z < .5 else (.31, .2), maxh=.30, depth=(.30, .42), jut=.085, core=.24, big=.2)
    for k in range(8):                                                                    # the crown, loosely laid
        a = k * 2.4
        X.loose(g, np.array([np.cos(a), np.sin(a)]) * rng.uniform(.06, .24), rng.uniform(.22, .34), rng, z=1.93 + .02 * k, sink=.15)
    L = X.lib()
    i = rng.choice(np.where(L["K"] == 2)[0])
    M = st.frame(x=(.05, .04, 1), z=(1, .3, 0))
    X.put(g, i, 0, np.array([.62, .30, .24 / L["H"][i]]), M, np.array([.02, 0, 2.20]), rng, X.Mix({"GneissLichen": 1}, .9, 1))
    for y in (-.27, .27):
        X.loose(g, (1.74, y), .30, rng, z=-.03, sink=.08, flat=.8, lod=1)
    R.slab(g, (1.75, 0), .86, .62, .12, rng, .225, np.pi / 2 + .05, tilt=.012, mix=X.Mix({"GneissLichen": 1}, .85, 1))
    for q, w in (((1.66, .12), .07), ((1.80, -.10), .05), ((1.86, .16), .06), ((1.72, -.22), .045)):   # small white pebbles left on it
        X.loose(g, q, w, rng, z=.285, sink=.05, mat=("WhaleBone", np.array([1, 1, 1.0])), kinds=(3,), lod=3)
    for _ in range(16):
        a, d = rng.random() * 6.283, rng.uniform(1.28, 1.95)
        if not (np.cos(a) * d > 1.2 and abs(np.sin(a) * d) < .6):
            X.loose(g, (np.cos(a) * d, np.sin(a) * d), rng.uniform(.10, .34), rng, sink=.3)
    a = np.linspace(0, 6.283, 90)
    o = np.stack([np.cos(a), np.sin(a)], 1)
    T.foot(g, rng, o * 1.22, o, 1.0, .19)
    # moss and grass in the lee side joints
    k = 7
    t, z = rng.normal(2.4, .8, k), rng.uniform(.1, 1.5, k)
    p = np.stack([np.cos(t) * (r(z) + .0), np.sin(t) * (r(z) + .0), z], 1)
    T.cushions(g, rng, p, norm(np.stack([np.cos(t), np.sin(t), 0 * t + .8], 1)), (.35, .7))
    finish(g, name, "+x", ridge=H)


def cairn_b(name="cairn_b"):
    """The settlement's beacon: a 5 m coursed cone, step stones up its front, a paved top with a ring of uprights round the ash of old fires."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    Ht = 4.95
    r = lambda z: 1.15 + 1.38 * np.clip(1 - np.asarray(z, float) / Ht, 0, 1) ** 1.25  # noqa: E731
    lee = np.radians(200)

    def soot(P):
        a = np.arctan2(P[:, 1], P[:, 0])
        k = smooth(P[:, 2], Ht - 1.9, Ht - .1) * np.clip(.35 + np.cos(a - lee), 0, 1)
        return 1 - .72 * np.clip(k + .25 * st.NZ(P, 2.2, 3) * (k > .02), 0, 1)
    cone_wall(g, rng, r, 0, Ht, band=.62, size=lambda z: (.46, .32) if z < .5 else (.36, .24), maxh=.31, depth=(.32, .46), jut=.045, big=.16, shade=soot)
    for _ in range(3):
        pass
    for k in range(26):                                                                     # paving
        a, d = k * 2.4, 1.02 * np.sqrt((k + .5) / 26)
        w = rng.uniform(.42, .62)
        R.slab(g, (np.cos(a) * d, np.sin(a) * d), w, w * .8, .12, rng, Ht - .02 + rng.normal(0, .008), rng.random() * 6.28)
    L = X.lib()
    for k in range(9):                                                                      # uprights
        a = 2 * np.pi * k / 9 + rng.normal(0, .06)
        o = np.array([np.cos(a), np.sin(a), 0])
        i = rng.choice(np.where(L["K"] == 1)[0])
        M = st.frame(x=(-o[1], o[0], rng.normal(0, .06)), z=norm(o + [0, 0, .22]))
        X.put(g, i, 1, np.array([.46, .42, .15 / L["H"][i]]), M, o * .66 + [0, 0, Ht + .17], rng, X.ROCK, shade=lambda p, P: np.clip(.25 + 1.0 * smooth(np.hypot(P[:, 0], P[:, 1]), .60, .76), 0, 1))
    R.heap(g, (0, 0), .50, .12, rng, mat="AshCharcoal", col=.8, res=.035, seed=4, amp=.02)
    for m in ("AshCharcoal",):
        g.p[m] = [(q[0] + np.array([0, 0, Ht + .05], "f4"),) + q[1:] for q in g.p[m]]
    for k in range(7):
        a, l_ = rng.random() * 6.28, rng.uniform(.13, .30)
        o = np.array([np.cos(a), np.sin(a), 0]); p0 = np.array([rng.normal(0, .17), rng.normal(0, .17), Ht + .17 + .016 * k])
        st.pole(g, "AshCharcoal", p0 - o * l_ - [0, 0, rng.uniform(0, .05)], p0 + o * l_, rng.uniform(.020, .038), rng, sides=9, col=(.55, .53, .52), wob=.5, tmat="AshCharcoal")
    for i_, z in enumerate((.55, 1.15, 1.75, 2.35, 2.95, 3.55, 4.15)):                       # step stones
        a = np.radians(-24 + i_ * 9)
        o = np.array([np.cos(a), np.sin(a)])
        q = o * (r(z) + .10)
        R.slab(g, q, .80, .50, .15, rng, z + .07, a, tilt=.02)
    for _ in range(18):
        a, d = rng.random() * 6.283, rng.uniform(2.6, 3.35)
        X.loose(g, (np.cos(a) * d, np.sin(a) * d), rng.uniform(.10, .38), rng, sink=.3)
    a = np.linspace(0, 6.283, 160)
    o = np.stack([np.cos(a), np.sin(a)], 1)
    T.foot(g, rng, o * 2.50, o, 1.0, .20, nettles=.15, avoid=lambda q: (q[:, 0] > 2.2) & (np.abs(q[:, 1] + .9) < .6))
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

    def weather(P):                                                      # broad damp streaks and pale dry shoulders over the whole height
        a = np.arctan2(P[:, 1], P[:, 0])
        q = np.stack([np.cos(a) * 9, np.sin(a) * 9, P[:, 2] * .05 * K], 1)
        return np.clip(.86 + .26 * nz(q, .8, 3) - .16 * smooth(-(P[:, 2] * K % STEP), -STEP * .22, 0) * (P[:, 2] * K > 2), .4, 1)
    w = Geo()
    dark = X.Mix({"BasaltFieldstoneA": .38, "BasaltFieldstoneB": .22, "ST_GreyFieldstone": .28, "GneissLichen": .12}, .62, 1.0)
    for k in range(6):
        z0, z1 = k * STEP, min((k + 1) * STEP, H)
        if k == 0:
            z0 = .55
        f = tier(k)
        cone_wall(w, rng, lambda z, f=f: f(np.asarray(z) * K) / K, z0 / K, z1 / K, band=.80, mix=dark, size=lambda z: (.40, .3) if z < .6 else (.31, .22), maxh=.27, tries=110, depth=(.24, .34), jut=.05, boost=1 if k < 1 else 2, pin_boost=1, cres=.4,
                  pins=k < 1, core=.12, big=.15, shade=weather)
    for m in w.p:                                                         # back to full size, the texture with it
        w.p[m] = [(q[0] * K, q[1], q[2] * K) + tuple(q[3:]) for q in w.p[m]]
    g.join(w)
    # corbelled ledges carry grass and moss
    for k in range(1, 6):
        r = tier(k)(k * STEP) - .10
        a = rng.random(int(r * 60)) * 6.283
        a = a[nz(np.stack([np.cos(a) * 6, np.sin(a) * 6, 0 * a + k], 1), .9, 2) > .12]
        q = np.stack([np.cos(a) * r, np.sin(a) * r, np.full(len(a), k * STEP + rng.normal(0, .05))], 1)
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
    F.build(g, pl, rng, dark, jut=.05, boost=2)
    X.core(g, pl, pt.L, lambda s: h(s) - .02, rng, back=.2, closed=True, col=.35, res=.25)
    rr = np.linspace(R0 - 1.0, Ra + 1.17, 26)
    A, Rr = np.meshgrid(np.linspace(0, 2 * np.pi, 900), rr, indexing="ij")
    q = np.stack([np.cos(A) * Rr, np.sin(A) * Rr], -1)
    Pt = np.concatenate([q, (Ht + .10 + .10 * nz(q, .5, 3) - .10 * smooth(Rr, Ra + .7, Ra + 1.2) + .12 * smooth(-Rr, -R0 - .7, -R0 + .1))[..., None]], -1)
    S, N = T.sod_sheet(g, rng, Pt, seed=3, amp=.05)
    E = S[:, -1]
    T.sod_edge(g, rng, E, norm(E[:, :2]), h=.17, seed=4, under=.1)
    T.fringe(g, rng, E - [0, 0, .02], norm(E[:, :2]), 5, .22, .006, dead=.55)
    # the worn way up to the walkway stays open
    _grass_roof(g, rng, S, 190, lambda p: np.abs(np.arctan2(p[:, 1], p[:, 0]) - phis) * Ra > .8, L=.27, seed=5, heads=3, up=.7, W=.0075)
    # steps up the terrace
    o = np.array([np.cos(phis), np.sin(phis)])
    for k in range(5):
        hk = (k + 1) * (Ht + .06) / 5
        r = Ra + 1.05 + .40 * (4 - k)
        for j in range(1):
            R.slab(g, o * (r + .14), 1.55, .66, .22, rng, hk - .10, phis + np.pi / 2, tilt=.01)
        for sg in (-1, 1):
            X.loose(g, o * (r + .1) + np.array([-o[1], o[0]]) * sg * .62, .52, rng, z=max(0, hk - .62), sink=.05, lod=1)
    # fallen stones
    for _ in range(120):
        a, d = rng.random() * 6.283, Ra + 1.9 + 6.2 * rng.random() ** 1.9
        if abs(np.arctan2(np.sin(a - phis), np.cos(a - phis))) * d < 1.6:
            continue
        X.loose(g, (np.cos(a) * d, np.sin(a) * d), rng.uniform(.18, .55) + .6 * rng.random() ** 5, rng, sink=.3)
    a = np.linspace(0, 2 * np.pi, 1200)
    o2 = np.stack([np.cos(a), np.sin(a)], 1)
    T.foot(g, rng, o2 * (Ra + 1.26), o2, .55, .30, nettles=.05, avoid=lambda q: np.abs(np.arctan2(q[:, 1], q[:, 0]) - phis) * Ra < .9)
    # the top: paving and a kerb with a gap where the walkway lands
    turns, width, zw0 = 1.5, 1.8, Ht + .42
    walk = lambda u: (phi0 + 2 * np.pi * turns * u, zw0 + (H - zw0) * u)  # noqa: E731
    pav(g, rng, (0, 0), R1 - .05, H - .02, size=.55, yaw=.4, grass=.5, earth=.76)
    land = walk(1.0)[0]
    for a in np.arange(0, 6.283, .125):
        if abs(np.arctan2(np.sin(a - land), np.cos(a - land))) > .40:
            for lay in range(2):
                X.loose(g, np.array([np.cos(a), np.sin(a)]) * (R1 - .15 + rng.normal(0, .03)), rng.uniform(.55, .72), rng, z=H - .02 + lay * .21, sink=.05, yaw=a + np.pi / 2 + rng.normal(0, .1), flat=.75, lod=1)
    # mast and basket, wrought iron, cold
    zb, zt = H + 1.32, H + 2.6
    I = "HammeredIron"
    st.tube(g, I, [(0, 0, H - .1), (0, 0, H + .6), (0, 0, zb + .02)], .075, 14, .8)
    for k in range(9):
        a = k * .698
        X.loose(g, (np.cos(a) * .42, np.sin(a) * .42), rng.uniform(.4, .55), rng, z=H - .02, sink=.05)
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
        st.beam(g, "LogBarkless", o3 * (r - .5) + up * zb_, o3 * (r + width + .16 + rng.uniform(0, .1)) + up * zb_, .17, .19, up, rng, nl=7, col=st.wood_tint(rng, .5, .8))
        zs = max(Ht + .1, zb_ - 1.05)
        st.pole(g, "LogBarkless", o3 * (r + width * .78) + up * (zb_ - .06), o3 * (float(r_fn(zs)) - .15) + up * zs, .062, rng, sides=8, n=4, col=st.wood_tint(rng, .5, .75))
        p = o3 * (r + width + .04)
        st.pole(g, "Driftwood", p + up * (z - .38), p + up * (z + 1.06) + rng.normal(0, .02, 3), .05, rng, r1=.042, sides=9, n=5, col=st.wood_tint(rng, .6, .9))
        tops.append(p + up * (z + .97)); mids.append(p + up * (z + .50))
        for zz in (.97, .50):
            c = np.linspace(0, 6.283, 10)
            st.rope(g, p + np.stack([np.cos(c) * .056, np.sin(c) * .056, z + zz + .012 * np.sin(c * 2)], 1), .024, "HempRope", 5, (.6, .55, .46))
    n_ = int(Lm / .205)
    for i in range(n_):
        a, z = walk((i + .5) / n_)
        o3 = np.array([np.cos(a), np.sin(a), 0]); r = float(r_fn(z))
        tg = np.array([-o3[1], o3[0], (H - zw0) / Lm])
        up = norm(np.cross(o3, tg))
        a0, a1 = o3 * (r - .02) + [0, 0, z - .04], o3 * (r + width + rng.normal(0, .035)) + [0, 0, z - .04 + rng.normal(0, .008)]
        st.board(g, "SilverPine", a0, a1, .19 * rng.uniform(.88, 1.0), .046, up, rng, nl=5, nw=3, col=st.wood_tint(rng, .5, 1.0))
    for line in (tops, mids):
        q = [line[0][None]]
        for a_, b_ in zip(line, line[1:]):
            q.append(st.catenary(a_, b_, .07, 6)[1:])
        st.rope(g, np.vstack(q), .030, "HempRope", 6, (.62, .57, .48))
    d = o * (Ra + 3.5)
    finish(g, name, "+x", fire=(0, 0, zb + .2), door=(d[0], d[1], 0), ridge=H)


def pav(g, rng, c, r, z, size=.6, yaw=.3, hole=None, grass=1.0, mix=None, lod=1, earth=True, thick=(.14, .2), L=.09):
    """Paving: the waller at work on its back. Tight irregular flags in a disc, earth and grass in the joints."""
    W = 2 * r + .1
    m = W / 2
    arc = lambda s: np.sqrt(np.maximum(r * r - (np.asarray(s) - m) ** 2, 0))  # noqa: E731
    nz = st.Noise(int(rng.integers(9e5)))
    ed = lambda s: arc(s) * (1 + .05 * nz(np.column_stack([np.asarray(s, float), 0 * np.asarray(s, float)]), .7, 2))  # noqa: E731
    F = X.Face(W, lambda s: m + ed(s), rng, base=lambda s: m - ed(s), size=lambda _z: (size, .3), maxh=size * .95, big=.2, tries=170, slabby=.2, cell=.012)
    if hole:
        for k in ("st", "pins"):
            q0 = getattr(F, k)
            q1 = [q for q in q0 if np.hypot(q["s"] - m, q["z"] + (0 if k == "pins" else .08) - m) > hole + q["w"] * .32]
            setattr(F, k, q1)
    M = st.rotz(yaw)
    c = np.asarray(c, float)

    class Flat:
        def __call__(self, s, y, zz):
            q = np.column_stack([np.asarray(s) - m, np.asarray(zz) - m]) @ M[:2, :2].T + c[:2]
            return np.column_stack([q, z + np.asarray(y) + .018 * nz(q, .6, 2)])

        def turn(self, s, y, zz, n):
            q = np.column_stack([n[:, 0], n[:, 2]]) @ M[:2, :2].T
            return np.column_stack([q, n[:, 1]])
    pl = Flat()
    k = Geo()
    F.build(k, pl, rng, mix or X.Mix({"ST_GreyFieldstone": .66, "BasaltFieldstoneA": .20, "GneissLichen": .14}, .85, 1.0), depth=thick, jut=.022, flat=.30, boost=lod)
    g.join(k)
    if earth:
        T.mud(g, rng, (c[0], c[1]), r * (.95 if earth is True else earth), .012, 11, res=.10 if r > 4 else .06, col=.62)
        q_ = g.p["ST_Trodden"]
        q_[-1] = (q_[-1][0] + np.array([0, 0, z - .038], "f4"),) + tuple(q_[-1][1:])
    ij = np.argwhere(~F.occ)
    s_, z_ = (ij[:, 0] + .5) * F.c, F.z0 + (ij[:, 1] + .5) * F.c
    ok = np.hypot(s_ - m, z_ - m) < r * 1.03
    if hole:
        ok &= np.hypot(s_ - m, z_ - m) > hole + .05
    ok &= nz(np.column_stack([s_, z_]), .5, 3) > -.15 - .5 * smooth(np.hypot(s_ - m, z_ - m), r * .7, r)
    s_, z_ = s_[ok], z_[ok]
    n = int(min(len(s_), np.pi * r * r * 130 * grass))
    if n:
        i = rng.choice(len(s_), n)
        q = pl(s_[i] + rng.normal(0, .004, n), np.full(n, -.05), z_[i] + rng.normal(0, .004, n))
        dd = rng.random(n) < .22
        T.blades(g, rng, q, rng.random(n) * 6.28, L * rng.gamma(7, 1 / 7, n), rng.uniform(.0022, .0042, n), rng.uniform(.05, .8, n), rng.uniform(.4, 1.6, n), np.where(dd, rng.choice(T.DEAD, n), rng.choice(T.GREEN, n)), 3)
    return F


def deedpost_a(name="deedpost_a"):
    """An oak post, silvered; fifty notches down its front, three small scenes cut in its side."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    sys.path.insert(0, os.path.join(st.ROOT, "Tools", "VillageKit"))
    lines = _carvings()
    Hp, wx, wy = 2.2, .15, .13
    # section: finer steps where the knife went
    t = np.linspace(0, 2 * np.pi, 4000, endpoint=False)
    e = np.stack([wx * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** (2 / 4.2), wy * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** (2 / 4.2)], 1)
    seg = np.linalg.norm(np.roll(e, -1, 0) - e, axis=1)
    den = np.where((e[:, 1] < -wy * .85) & (np.abs(e[:, 0]) < .125), 1 / .0036, np.where((e[:, 0] > wx * .85), 1 / .008, 1 / .014))
    cs = np.concatenate([[0], np.cumsum(seg * den)])
    m = int(cs[-1])
    idx = np.clip(np.searchsorted(cs, np.linspace(0, cs[-1], m, endpoint=False)), 0, 3999)
    ring = e[idx]
    per = np.concatenate([[0], np.cumsum(seg)])[idx]
    ring = np.vstack([ring, ring[:1]]); per = np.append(per, seg.sum())
    nz0 = [.32 + 1.6 * k / 49 for k in range(50)]
    zs = np.unique(np.round(np.concatenate([np.arange(-.4, .3, .03), np.arange(1.95, Hp - .05, .02), np.arange(.3, 1.95, .008), np.arange(.66, 1.92, .0042), np.array([z + d for z in nz0 for d in (-.009, -.0045, 0, .0045, .009)])]), 4))
    zs = zs[np.concatenate([[True], np.diff(zs) > .0016])]
    X_, Z = np.meshgrid(ring[:, 0], zs, indexing="ij"); Y_ = np.repeat(ring[:, 1][:, None], len(zs), 1)
    tp = (1 + .02 * np.sin(Z * 3.1)) * (1 - .06 * np.maximum(Z, 0) / Hp)
    Xq, Yq = X_ * tp, Y_ * tp
    d = np.zeros_like(X_)
    fr = X_ > wx * .93
    for k, zn in enumerate(nz0):
        hw = wy * (.74 if k % 10 == 9 else .5) * rng.uniform(.88, 1.06)
        zc = zn + rng.normal(0, .0015) + Y_ * rng.normal(0, .03)
        a = np.clip(1 - np.abs(Z - zc) / .0095, 0, 1) * np.clip((hw - np.abs(Y_)) / .012, 0, 1) * fr
        d = np.maximum(d, a * (.013 if k % 10 == 9 else .010))
    sd = (Y_ < -wy * .93) & (np.abs(X_) < .135)
    dist = np.full(X_.shape, 9.0)
    for a, b in lines:
        a, b = np.array(a), np.array(b)
        ab = b - a
        u = np.clip(((Xq - a[0]) * ab[0] + (Z - a[1]) * ab[1]) / max(ab @ ab, 1e-9), 0, 1)
        dist = np.minimum(dist, np.hypot(Xq - a[0] - u * ab[0], Z - a[1] - u * ab[1]))
    d = np.maximum(d, np.where(sd, .0095 * np.clip(1 - dist / .0085, 0, 1), 0))
    q = np.stack([X_ * 9, Y_ * 9, Z * .9], -1)
    wear = .0045 * st.NZ(q, 1.0, 3) + .0022 * st.NZ(np.stack([X_ * 60, Y_ * 60, Z * 1.6], -1), 1.0, 2)
    ang = np.arctan2(Y_ / wy, X_ / wx)
    crack = .020 * np.exp(-((ang - (2.55 + .10 * st.NZ(np.stack([Z * 0, Z * 0 + 3, Z], -1), 1.3, 2))) / .022) ** 2) * smooth(Z, .5, 1.1) + .013 * np.exp(-((ang - (-2.7 + .1 * st.NZ(np.stack([Z * 0, Z * 0 + 8, Z], -1), 1.1, 2))) / .02) ** 2) * smooth(-Z, -1.7, -1.1)
    n2 = norm(np.stack([X_ / wx ** 2, Y_ / wy ** 2], -1))
    tot = d + wear + crack
    P_ = np.stack([Xq - n2[..., 0] * tot, Yq - n2[..., 1] * tot, Z], -1)
    tl = st.tile("SilverPine")
    uv = np.stack(np.broadcast_arrays(per[:, None] / tl, zs[None] / tl), -1)
    c = np.clip((1 - .68 * smooth(d, .0015, .008)) * (1 - .75 * smooth(crack, .003, .012)) * (1 - .38 * (1 - smooth(Z + .05 * st.NZ(q, 1, 2), .05, .45))) * (1 - .2 * smooth(Z, 1.9, 2.15)), 0, 1)
    st.sheet(g, "SilverPine", P_, uv, c[..., None] * np.array([.88, .84, .78]), away=(0, 0, 1))
    top = P_[:, -1]                                                       # weathered, domed top with its end grain
    cc = np.array([.004, -.006, Hp])
    rings = [top, cc + (top - cc) * [.62, .62, .30], cc + (top - cc) * [.25, .25, .06], np.repeat(cc[None], len(top), 0)]
    Q = np.stack(rings, 1); Q[:, 1:3, 2] += .006 * st.NZ(Q[:, 1:3] * 30, 1, 2)
    st.sheet(g, "EndGrain", Q, Q[..., :2] / st.tile("EndGrain") + .5, np.array([.62, .60, .56]), out=(0, 0, 1))
    # moss on the shaded shoulder, packing stones, a flat stone in front, grass
    T.cushions(g, rng, np.array([[-.09, .05, Hp - .035], [-.12, -.04, Hp - .06]]), np.array([[-.4, .2, 1], [-.6, -.2, 1.0]]), (.22, .4))
    for k in range(12):
        a = 2 * np.pi * k / 12 + rng.uniform(0, .25)
        s_ = rng.uniform(.22, .40)
        X.loose(g, np.array([np.cos(a), np.sin(a)]) * (.22 + s_ * .36), s_, rng, z=-.02, sink=.12, lod=1, mix=X.ROCK)
    R.slab(g, (.76, 0), .58, .52, .13, rng, .0, .1, tilt=.01)
    a = np.linspace(0, 6.283, 40)
    o = np.stack([np.cos(a), np.sin(a)], 1)
    T.foot(g, rng, o * .40, o, .8, .17, avoid=lambda q: (q[:, 0] > .3) & (np.abs(q[:, 1]) < .3))
    finish(g, name, "+x", ridge=Hp)


def _carvings():
    """The scenes of the old post (same drawing), as segments in face coordinates."""
    L = []

    def poly(p, closed=False):
        q = p + ([p[0]] if closed else [])
        L.extend(zip(q, q[1:]))
    poly([(-.08, 1.52), (.08, 1.52), (.05, 1.62), (.035, 1.70), (-.035, 1.70), (-.05, 1.62)], True)
    poly([(-.065, 1.57), (.065, 1.57)]); poly([(-.045, 1.66), (.045, 1.66)])
    poly([(0, 1.71), (.03, 1.77), (.012, 1.81), (0, 1.89), (-.012, 1.81), (-.03, 1.77)], True)
    poly([(-.1, 1.2), (-.085, 1.15), (-.04, 1.12), (.04, 1.12), (.085, 1.15), (.1, 1.2)])
    poly([(-.1, 1.2), (-.08, 1.17), (.08, 1.17), (.1, 1.2)]); poly([(0, 1.17), (0, 1.36)]); poly([(.1, 1.2), (.11, 1.32), (.115, 1.4)])
    poly([(-.08, .83), (-.04, .87), (.03, .87), (.07, .83), (.03, .79), (-.04, .79)], True); poly([(.07, .83), (.105, .87), (.105, .79)], True)
    poly([(-.06, .84), (-.055, .84)])
    for k in range(3):
        poly([(-.09 + k * .06, .73), (-.07 + k * .06, .71), (-.05 + k * .06, .73)])
    return L


# ---------------------------------------------------------------------------------------------------------------- gabled turf houses
def gabled(g, rng, x_f, y0, L_in, W_in, Hw, pitch, front, shared=(None, None), seed=0, dens=720, res=1.0, horns=False):
    """A turf house with a tarred timber gable to the yard. shared: (x of the neighbour's back wall on the -y / +y side) where walls are common."""
    cy = W_in / 2 + .55
    x_b = x_f - L_in - .55 - .7
    ow = [cy + (.72 if s is None else .12) for s in shared]                 # outer faces, -y and +y
    gy = W_in / 2 + .30
    rise = np.tan(np.radians(pitch)) * cy
    ze, zr = Hw + .16, Hw + .10 + rise
    hy = cy + .30
    slope = (zr - ze) / hy
    path = Path(st.rounded([(x_f, y0 + gy), (x_f, y0 + ow[1]), (x_b, y0 + ow[1]), (x_b, y0 - ow[0]), (x_f, y0 - ow[0]), (x_f, y0 - gy)], [0, .38 if shared[1] is None else .06, 1.3, 1.3, .38 if shared[0] is None else .06, 0], False, 14))
    under = lambda p: np.maximum(Hw + .10, np.where(p[:, 0] < x_b + 1.5, zr - .16 - np.abs(p[:, 1] - y0) * slope, Hw) - .0)  # noqa: E731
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
    fz = lambda s: .42 + .08 * st.NZ(np.column_stack([np.asarray(s, float) * .5, 0 * np.asarray(s, float) + seed]), 1.0, 2)  # noqa: E731
    F = X.Face(path.L, lambda s: np.where(np.interp(s, ss, hs * 1.0) > .5, -.2, fz(s)), rng, size=lambda z: (.40, .3), maxh=.40, big=.2)
    pl = X.OnPath(path, 0, .09)
    F.build(g, pl, rng, X.ROCK, jut=.04, depth=(.3, .45))
    X.core(g, pl, path.L, lambda s: fz(s) + .02, rng, back=.2, col=.45)
    mz = st.Noise(31 + seed)
    T.klambra(g, X.OnPath(path, -.05, .09), path.L, Hs, rng, z0=.34, mossy=lambda s, z: float(np.clip(.5 + 1.0 * mz(np.array([[s * .4, z, 0]]), 1.0, 2)[0], .15, .95)), skip=lambda s, z: hid(s), res=res)
    X.core(g, X.OnPath(path, -.10, .09), path.L, lambda s: np.where(hid(s), .02, Hs(s)), rng, back=.06, mat="Peat", col=.45)
    # the roof
    xr0, xr1 = x_b - .02, x_f + .28
    k = Geo()
    S, N = gable_roof(k, rng, xr0 , xr1, hy, ze, zr, seed=seed, thick=.21, dens=dens, L=.24, ends=(True, True), sag=.09, poles=False, heads=3, under=True)
    g.join(k.moved(np.eye(3), (0, y0, 0)))
    # timber front
    at = R.At((x_f - .02, y0, 0), (1, 0, 0))
    top = lambda x: zr - .20 - abs(x) * slope  # noqa: E731
    dw, dh = .86, 1.62
    for sg in (-1, 1):
        a, b = sorted((sg * (dw / 2 + .12), sg * (gy + .06)))
        R.planks(g, "TarredPine", at, a, b, .16, 0, rng, top=top, over=True, col=(.62, 1.0))
    if front == "door":
        R.planks(g, "TarredPine", at, -dw / 2 - .12, dw / 2 + .12, dh + .32, 0, rng, top=top, over=True, dirt=False, col=(.62, 1.0))
        R.door(g, at.moved(0, .02, .17), dw, dh, rng, jamb=.12, col=(.5, .8))
    else:
        R.planks(g, "TarredPine", at, -dw / 2 - .12, dw / 2 + .12, .16, 0, rng, top=lambda x: min(top(x), 1.30), over=True, col=(.62, 1.0))
        R.planks(g, "TarredPine", at, -dw / 2 - .12, dw / 2 + .12, 1.78, 0, rng, top=top, over=True, dirt=False, col=(.62, 1.0))
        _light(g, at.moved(0, .02, 1.28), .74, .50, rng)
    _light(g, at.moved(0, .035, Hw + .95), .40, .38, rng, shut=False)
    # sill stones, a cross rail, barge boards, plates looking out
    F2 = Path([(x_f + .03, y0 - gy - .05), (x_f + .03, y0 + gy + .05)])
    f2 = X.Face(F2.L, .20, rng, size=lambda z: (.5, .2), maxh=.26, tries=60)
    f2.build(g, X.OnPath(F2, .06, 0, 1), rng, X.ROCK, depth=(.24, .34))
    for sg in (-1, 1):
        a = np.array([x_f + .30, y0 - sg * .04, zr - .10]); b = np.array([x_f + .30, y0 + sg * (hy + .10), zr - .10 - (hy + .10) * slope])
        if horns:
            a = a + (a - b) / np.linalg.norm(b - a) * .42
        if shared[(sg + 1) // 2] is not None:
            b = a + (b - a) * .93
        st.board(g, "TarredPine", a, b, .21, .038, (1, 0, 0), rng, col=st.wood_tint(rng, .6, .85), nw=5, endwear=.02)
        st.pole(g, "LogBarkless", (x_f + .38, y0 + sg * (gy + .02), Hw + .02), (x_f - 1.2, y0 + sg * (gy + .02), Hw + .02), .075, rng, sides=12, col=(.55, .52, .47))
    st.pole(g, "LogBarkless", (x_f + .42, y0, zr - .24), (x_f - 1.0, y0, zr - .24), .085, rng, sides=12, col=(.52, .49, .44))
    st.board(g, "TarredPine", at(-gy, .055, Hw + .10), at(gy, .055, Hw + .11), .15, .05, (1, 0, 0), rng, col=(.7, .7, .7))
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
    g.add("WhaleBone", q, [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], np.array([[0, 0], [1, 0], [1, 1], [0, 1]]) * .3, (.42, .33, .21), np.repeat(at.v(0, 1, 0)[None], 4, 0))
    for (a, b) in (((-w / 2 - .07, 0), (w / 2 + .07, 0)), ((-w / 2 - .07, h), (w / 2 + .07, h)), ((-w / 2, 0), (-w / 2, h)), ((w / 2, 0), (w / 2, h))):
        st.beam(g, "LogBarkless", at(a[0], .02, a[1]), at(b[0], .02, b[1]), .075, .09, at.v(0, 1, 0), rng, col=st.wood_tint(rng, .55, .8))
    st.beam(g, "LogBarkless", at(0, 0, 0), at(0, 0, h), .035, .04, at.v(0, 1, 0), rng, col=(.6, .56, .5))
    if shut:
        for x in (-.12, .12):
            st.board(g, "SilverPine", at(-w / 2 - .33 + x, .065, -.02), at(-w / 2 - .33 + x, .065, h + .02), .225, .025, at.v(0, 1, 0), rng, col=st.wood_tint(rng, .6, .85))
        for z in (.12, h - .12):
            st.board(g, "SilverPine", at(-w / 2 - .55, .092, z), at(-w / 2 - .10, .092, z), .07, .022, at.v(0, 1, 0), rng, col=(.7, .68, .62))


def _woodpile(g, rng, at, L=2.0, H=1.1, D=.48):
    """Split driftwood stacked against the wind."""
    z, k = .07, 0
    while z < H:
        x = -L / 2 + .06 * (k % 2)
        while x < L / 2:
            r = rng.uniform(.045, .085)
            zz = z + rng.normal(0, .008)
            if zz < H - .25 * max(0, abs(x) / (L / 2) - .6) * 2:
                st.tube(g, "Driftwood" if rng.random() < .5 else "LogBarkless", [at(x + rng.normal(0, .012), -D / 2 + rng.normal(0, .03), zz), at(x, 0, zz), at(x + rng.normal(0, .012), D / 2 + rng.normal(0, .03), zz)], r, 7, st.wood_tint(rng, .55, .95), wob=.35, seed=int(rng.integers(9999)))
            x += r * 1.95
        z += .118; k += 1
    for sg in (-1, 1):
        st.pole(g, "Driftwood", at(sg * (L / 2 + .06), 0, -.1), at(sg * (L / 2 + .10), .02, H + .15), .045, rng, sides=9)


def turf_a(name="turf_a"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    S, zr = gabled(g, rng, 4.0, 0, 8.0, 4.6, 1.72, 40, "door", dens=950)
    _smoke_box(g, rng, (-1.5, 0, ridge_z(S, -1.5) - .10))
    R.tub(g, R.At((4.62, 1.62, 0), (1, 0, 0)), rng, r=.28, h=.74, water=.88)
    T.mud(g, rng, (5.25, 0), 1.25, seed=3, stretch=(1.1, .95))
    R.flags(g, [(4.55 + .55 * i, rng.normal(0, .12)) for i in range(4)], rng, (.55, .8), .15, .012)
    _woodpile(g, rng, R.At((3.0, -4.35, 0), (0, -1, 0)), 2.0, 1.1)
    st.pole(g, "LogBarkless", (6.0, -2.3, -.05), (6.0, -2.3, .46), .23, rng, r1=.22, sides=18, wob=.12, tmat="EndGrain")   # chopping block, axe in it
    st.pole(g, "SilverPine", (6.05, -2.28, .52), (6.42, -1.95, .93), .016, rng, sides=8, col=(.7, .62, .5))
    st.board(g, "HammeredIron", (6.03, -2.33, .43), (6.03, -2.24, .60), .13, .022, (1, -1, 0), rng, col=(.9, .9, .9))
    _leaning(g, rng, (4.05, -3.0, 0), 2, 1.5, (1, 0))
    finish(g, name, "+x", smoke=(-1.5, 0, ridge_z(S, -1.5)), door=(4.0, 0, 0), ridge=round(zr, 2))


def turf_b(name="turf_b"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    units = [(4.2, 9.5, .3, "window", 1.6), (3.4, 7.2, 0.0, "door", 1.75), (4.6, 10.0, .5, "window", 1.65)]
    cys = [w / 2 + .55 for (w, *_r) in units]
    y = -sum(cys)
    back = [4 + u[2] - u[1] - 1.25 for u in units]
    sm = None
    for k, (w, L, xf, front, hw) in enumerate(units):
        yc = y + cys[k]
        sh = (None if k == 0 else back[k - 1], None if k == 2 else back[k + 1])
        S, zr = gabled(g, rng, 4.0 + xf, yc, L, w, hw, 40 + 2 * k, front, sh, seed=k, dens=640, res=.8, horns=k == 1)
        if k != 1:
            zs = float(ridge_z(S, -1.2))
            _smoke_box(g, rng, (-1.2, yc, zs - .10))
            if k == 2:
                sm = (-1.2, yc, zs)
        else:
            dy = yc
        y += 2 * cys[k]
    R.tub(g, R.At((4.75, dy + 1.35, 0), (1, 0, 0)), rng, r=.28, h=.74, water=.88)
    T.mud(g, rng, (5.2, dy), 1.3, seed=3, stretch=(1.1, .95))
    R.flags(g, [(4.55 + .55 * i, dy + rng.normal(0, .12)) for i in range(4)], rng, (.55, .8), .15, .012)
    fish_rack(g, rng, R.At((7.3, -4.2, 0), (1, 0, 0)), 4.0)
    finish(g, name, "+x", smoke=sm, door=(4.0, dy, 0), ridge=round(zr, 2))


def _curve(p, n):
    from scipy.interpolate import CubicSpline
    p = np.asarray(p, float)
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** .5)]
    return CubicSpline(t, p)(np.linspace(0, t[-1], n))


def fish_rack(g, rng, at, L, h=2.05):
    """Hjell: leaning pole pairs, long poles between, split cod hung by the tails."""
    n = max(2, int(L / 1.8) + 1)
    for i in range(n):
        x = -L / 2 + L * i / (n - 1)
        for s in (-1, 1):
            st.pole(g, "Driftwood", at(x, s * .7, -.1), at(x + rng.normal(0, .04), -s * .07, h + .18), .048, rng, r1=.034, sides=9, col=st.wood_tint(rng, .65, .95))
        c = np.linspace(0, 6.283 * 2.5, 26)
        st.rope(g, np.array([at(x + np.cos(k) * .06, np.sin(k) * .09, h + .02 + k * .004) for k in c]), .014, "HempRope", 5, (.62, .56, .46))
    for z in (h - .05, h * .62):
        for s in (-1, 1):
            f = (z + .1) / (h + .25)
            y = s * .7 * (1 - f) - s * .06 * f + s * .05
            st.pole(g, "LogBarkless", at(-L / 2 - .25, y, z), at(L / 2 + .25, y, z + rng.normal(0, .03)), .030, rng, sides=8, col=st.wood_tint(rng, .6, .85))
            x = -L / 2 + .12
            while x < L / 2 - .1:
                if rng.random() < .88:                                    # split and headless, hung by the tail: a stiff curled sheet
                    l = rng.uniform(.46, .68)
                    t = np.linspace(0, 1, 27) ** .92
                    wd = np.interp(t, [0, .03, .07, .11, .15, .22, .32, .45, .60, .74, .85, .92, .965, .99, 1], [.050, .046, .027, .015, .017, .030, .046, .061, .074, .080, .077, .068, .053, .036, .020]) * (1 + .05 * st.NZ(np.stack([t * 9, t * 0 + x * 7], -1), 1.0, 2)) * rng.uniform(.85, 1.15)
                    u = np.linspace(-1, 1, 9)
                    ya = rng.normal(0, .8)
                    cv = rng.uniform(.25, .75) * rng.choice([-1, 1])
                    lo = np.stack([u[None] * wd[:, None], cv * (np.abs(u[None]) ** 1.6) * wd[:, None] + (.05 * np.sin(t * 2.6 + ya))[:, None] * .5, np.repeat(-(t * l)[:, None], 9, 1)], -1)
                    lo += .006 * st.NZ(lo * 14 + rng.random(3) * 50, 1.0, 3)[..., None]
                    lo = lo @ st.rotz(ya).T
                    c0 = at(x, y + s * .035, z - .005)
                    P_ = c0 + lo @ at.M.T
                    n_ = norm(np.cross(P_[1:-1, 2:] - P_[1:-1, :-2], P_[2:, 1:-1] - P_[:-2, 1:-1]))
                    n_ = np.pad(n_, ((1, 1), (1, 1), (0, 0)), mode="edge")
                    th = (.011 * (1 - .75 * np.abs(u) ** 3))[None, :, None] + .003
                    tl = st.tile("RawHide")
                    uv = np.stack([lo[..., 0] / tl + rng.random(), lo[..., 2] / tl + rng.random()], -1)
                    cc = np.array([.74, .60, .40]) * rng.uniform(.55, 1.0)
                    cc = cc * (1 - .35 * (1 - np.abs(u)) ** 3)[None, :, None] * (.8 + .3 * st.NZ(lo * 20 + 5, 1.0, 2))[..., None]
                    st.sheet(g, "RawHide", P_ + n_ * th, uv, np.clip(cc, 0, 1), out=n_); st.sheet(g, "RawHide", P_ - n_ * th, uv, np.clip(cc * [.72, .70, .70], 0, 1), out=-n_)
                    for k_ in (0, -1):
                        st.sheet(g, "RawHide", np.stack([(P_ + n_ * th)[:, k_], (P_ - n_ * th)[:, k_]], 1), np.stack([uv[:, k_], uv[:, k_] + .01], 1), .5, away=P_.mean((0, 1)))
                    st.sheet(g, "RawHide", np.stack([(P_ + n_ * th)[-1], (P_ - n_ * th)[-1]], 1), np.stack([uv[-1], uv[-1] + .01], 1), .5, away=P_.mean((0, 1)))
                    a_ = np.linspace(0, 6.283, 13)
                    st.rope(g, np.array([at(x + np.sin(k) * .008, y + np.cos(k) * .036, z + .012 + np.sin(k) * .036) for k in a_]), .007, "HempRope", 4, (.6, .55, .45))
                x += rng.uniform(.13, .21)


def _bench(g, rng, c, ang, L=2.2, z=.42):
    d = np.array([np.cos(ang), np.sin(ang), 0]); c = np.array([c[0], c[1], 0.0])
    st.board(g, "Driftwood", c - d * L / 2 + [0, 0, z - .06], c + d * L / 2 + [0, 0, z - .06], .36, .13, (0, 0, 1), rng, col=(.95, .92, .88), nw=6, wear=.012, endwear=.03)
    for s in (-1, 1):
        X.loose(g, (c + d * s * L * .33)[:2], .46, rng, z=-.03, sink=.05, lod=1, flat=z / .42 * .95)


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
    st.sheet(g, "SilverPine", P_, np.stack([T_ * r / tl, Z / tl], -1), (np.clip(1 - .7 * cr, 0, 1) * (1 - .4 * (1 - smooth(Z, 0, .5))))[..., None] * np.array([.85, .81, .75]), away=(a[0], a[1], H / 2))


def square_a(name="square_a"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    pav(g, rng, (0, 0), 7.2, .045, size=.52, yaw=.35, hole=1.05)
    # the well
    cone_wall(g, rng, lambda z: 1.10 - .05 * np.asarray(z, float), 0, .74, band=.4, size=lambda z: (.36, .2), maxh=.26, depth=(.28, .36), jut=.02, core=.18)
    pin = Path(np.stack([np.cos(np.linspace(0, 6.283, 80)[:-1]) * .70, np.sin(np.linspace(0, 6.283, 80)[:-1]) * .70], 1), True)
    F = X.Face(pin.L, .74, rng, closed=True, size=lambda z: (.28, .2), maxh=.2, tries=80)
    F.build(g, X.OnPath(pin, 0, 0, -1), rng, X.ROCK, depth=(.16, .22), shade=lambda P: np.clip(.25 + P[:, 2], .2, 1))
    for k in range(11):
        a = 2 * np.pi * k / 11
        R.slab(g, np.array([np.cos(a), np.sin(a)]) * .90, .58, .46, .13, rng, .79 + rng.normal(0, .006), a + np.pi / 2, tilt=.012)
    a = np.linspace(0, 6.283, 33)[:-1]
    q = np.vstack([np.stack([np.cos(a) * .74, np.sin(a) * .74, 0 * a + .10], 1), [[0, 0, .10]]])
    g.add("ST_Water", q, [(i, (i + 1) % 32, 32) for i in range(32)], q[:, :2], .8)
    for s in (-1, 1):
        st.pole(g, "Driftwood", (0, s * 1.17, -.1), (0, s * 1.13, 2.38), .092, rng, sides=14, wob=.12, col=(.8, .77, .72))
    st.pole(g, "LogBarkless", (0, -1.42, 2.14), (0, 1.30, 2.16), .085, rng, sides=14, col=(.66, .62, .56))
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
            st.pole(g, "Driftwood", (sx + dx, sy + dy, -.1), (sx + dx, sy + dy, 2.12 if dy < 0 else 1.92), .072, rng, sides=12, wob=.14, col=st.wood_tint(rng, .65, .9))
    for dy, z in ((-.8, 2.14), (.8, 1.94)):
        st.pole(g, "LogBarkless", (sx - 1.5, sy + dy, z), (sx + 1.5, sy + dy, z), .052, rng, sides=10, col=(.68, .64, .58))
    x = sx - 1.55
    i = 0
    while x < sx + 1.55:
        w = rng.uniform(.17, .25)
        st.board(g, "SilverPine", (x + w / 2, sy - 1.18 + rng.normal(0, .03), 2.265 + .028 * (i % 2)), (x + w / 2, sy + 1.22 + rng.normal(0, .03), 1.905 + .028 * (i % 2)), w + .03, .026, (0, .12, 1), rng, col=st.wood_tint(rng, .55, .95))
        x += w - .01; i += 1
    for k in (-.55, .55):
        st.pole(g, "Driftwood", (sx - 1.5, sy + k * 1.2, 2.17 - (k + .8) * .13 + .10), (sx + 1.5, sy + k * 1.2, 2.17 - (k + .8) * .13 + .10), .032, rng, sides=8)
    for k in range(3):
        st.board(g, "SilverPine", (sx - 1.32, sy - .98 + k * .24, .93 + rng.normal(0, .003)), (sx + 1.32, sy - .98 + k * .24, .93), .235, .045, (0, 0, 1), rng, col=st.wood_tint(rng, .65, .95))
    for dx in (-1.05, 1.05):
        for dy in (-.95, -.52):
            st.pole(g, "LogBarkless", (sx + dx, sy + dy, -.05), (sx + dx, sy + dy, .91), .04, rng, sides=8, n=4)
    R.tub(g, R.At((sx - .85, sy - .75, .955), (0, 1, 0)), rng, r=.13, h=.20, staves=11, hoops=(.2, .8)); R.tub(g, R.At((sx - .48, sy - .80, .955), (0, 1, 0)), rng, r=.10, h=.24, staves=10, hoops=(.2, .8))
    for k in range(5):                                                      # coils of rope
        c = np.linspace(0, 6.283 * 3, 60)
        st.rope(g, np.stack([sx + .15 + k * .30 + np.cos(c) * (.105 - .001 * c), sy - .78 + rng.normal(0, .05) + np.sin(c) * (.105 - .001 * c), .97 + c * .0022], 1), .020, "HempRope" if k % 2 else "TarredRope", 7, st.wood_tint(rng, .6, .95)) if k < 4 else None
    R.tub(g, R.At((sx + 1.75, sy + .4, 0), (0, 1, 0)), rng, r=.27, h=.70); R.tub(g, R.At((sx + 1.62, sy - .42, 0), (0, 1, 0)), rng, r=.24, h=.64, water=.9)
    for (x, y, an) in ((-3.5, 2.5, .4), (-1.0, 4.2, -.2), (2.4, 3.6, .1)):
        _bench(g, rng, (x, y), an)
    _trough(g, rng, (-4.5, -2.5), (-2.6, -2.9))
    _bands(g, (-1.8, -4.8), 4.2, .16, rng)
    st.pole(g, "Driftwood", (-2.55, -4.8, 3.42), (-1.05, -4.8, 3.44), .06, rng, sides=12)
    for k in range(8):
        a = k * .785
        X.loose(g, (-1.8 + np.cos(a) * .36, -4.8 + np.sin(a) * .36), rng.uniform(.26, .36), rng, z=.0, sink=.1)
    finish(g, name, "+x", ridge=4.2)


def _trough(g, rng, a, b, r=.26):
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
    st.sheet(g, "LogBarkless", o, uv, (.75, .72, .66), away=(a + b) / 2 + [0, 0, .10]); st.sheet(g, "LogBarkless", i_, uv, (.42, .42, .36), out=(0, 0, 1))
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
            X.loose(g, (a + d * x_ + s * sg * .19)[:2], .30, rng, z=-.02, sink=.1)


def square_b(name="square_b"):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    g = Geo()
    pav(g, rng, (.5, .5), 4.7, .045, size=.55, yaw=-.25)
    R.heap(g, (0, 0), .80, .10, rng, mat="AshCharcoal", col=.75, res=.04, seed=3, amp=.02)
    for k in range(13):
        a = 2 * np.pi * k / 13
        X.loose(g, np.array([np.cos(a), np.sin(a)]) * .86, rng.uniform(.34, .46), rng, z=.0, sink=.08, yaw=a + 1.57, lod=1)
    for k in range(8):
        a = rng.random() * 6.28
        c = np.array([rng.normal(0, .16), rng.normal(0, .16), .13 + .03 * k * .5]); d = np.array([np.cos(a), np.sin(a), rng.uniform(-.1, .12)]) * rng.uniform(.25, .42)
        st.pole(g, "TarredPine", c - d, c + d, rng.uniform(.035, .055), rng, sides=9, wob=.25, col=(.22, .21, .20), tmat="AshCharcoal")
    for k in range(3):
        a = 2 * np.pi * k / 3 + .4
        st.pole(g, "Driftwood", (np.cos(a) * 1.32, np.sin(a) * 1.32, 0), (-np.cos(a) * .10, -np.sin(a) * .10, 2.12), .040, rng, r1=.032, sides=9, col=st.wood_tint(rng, .5, .8))
    c = np.linspace(0, 6.283 * 3, 40)
    st.rope(g, np.stack([np.cos(c) * .085, np.sin(c) * .085, 1.96 + c * .004], 1), .016, "HempRope", 6, (.45, .4, .33))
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
    st.sheet(g, "HammeredIron", q, np.stack([A * .2 / tl, I_ * .03 / tl], -1), .5, away=(0, 0, .7)); st.sheet(g, "HammeredIron", q * [.96, .96, 1], np.stack([A * .2 / tl, I_ * .03 / tl], -1), .35, out=np.array([0, 0, .7]) - q)
    st.tube(g, "HammeredIron", np.stack([np.cos(a) * rr[-1], np.sin(a) * rr[-1], np.full(33, zz[-1])], 1), .010, 7, .6, cap=False)
    b = np.linspace(0, np.pi, 14)
    st.tube(g, "HammeredIron", np.stack([np.cos(b) * rr[-1], 0 * b, zz[-1] + np.sin(b) * .20], 1), .007, 6, .6)
    fish_rack(g, rng, R.At((-2.6, -2.95, 0), (-.29, .957, 0)), 5.0)
    for x in (2.5, 4.5, 6.5):
        st.pole(g, "Driftwood", (x, -4.5, -.15), (x + rng.normal(0, .02), -4.5, 1.12), .088, rng, sides=12, wob=.14, col=st.wood_tint(rng, .65, .9))
    st.pole(g, "Driftwood", (2.15, -4.42, .99), (6.85, -4.42, 1.02), .062, rng, sides=12, wob=.12, col=(.85, .82, .77))
    for x in (2.5, 4.5, 6.5):
        c = np.linspace(0, 6.283 * 3, 40)
        st.rope(g, np.stack([x + .012 * c - .1, -4.46 + np.cos(c) * .13, 1.0 + np.sin(c) * .085], 1), .017, "TarredRope", 6)
    c = np.linspace(0, 6.283 * 3, 50)
    st.rope(g, np.stack([3.4 + c * .006, -4.42 + np.cos(c) * .075, 1.0 + np.sin(c) * .075], 1), .02, "HempRope", 6); st.rope(g, _curve([(3.5, -4.345, 1.0), (3.51, -4.335, .75), (3.52, -4.31, .40), (3.52, -4.27, .11), (3.58, -4.16, .025), (3.74, -4.03, .02), (3.95, -4.08, .02), (3.97, -4.28, .02), (3.80, -4.40, .02), (3.62, -4.33, .035), (3.68, -4.15, .04), (3.86, -4.13, .035), (4.12, -4.28, .02), (4.34, -4.22, .02)], 90), .02, "HempRope", 6)
    L = X.lib()                                                               # the standing stone
    i = X.upright(rng, .36, .22)
    M = st.frame(x=(.10, .03, 1), z=(.35, .95, 0))
    X.put(g, i, 0, np.array([2.45, .85 / np.ptp(L[f"p{i}_0"][:, 1]), .52 / L["H"][i]]), M, np.array([-3.8, 3.5, .90]), rng, X.Mix({"GneissLichen": 1}, .9, 1))
    for k in range(9):
        a = k * .7
        X.loose(g, (-3.8 + np.cos(a) * .55, 3.5 + np.sin(a) * .42), rng.uniform(.2, .36), rng, z=-.02, sink=.2)
    for i, (x, y) in enumerate(((4.0, 2.5), (4.62, 2.86))):
        R.tub(g, R.At((x, y, 0), (np.cos(i), np.sin(i), 0)), rng, r=.27, h=.72, water=.92 if i else None)
    c_, w_ = np.array([3.0, 5.05, 0]), norm(np.array([1, -.2, 0]))            # the boat, keel up on two stones
    B = st.frame(x=w_, z=(0, .10, -1))
    _hull(g, rng, 5.0, 1.45, .55, at=lambda p: p @ B.T + c_ + [0, 0, .86], oars=False)
    for sg in (-1, 1):
        X.loose(g, (c_ + w_ * sg * 1.45)[:2], .5, rng, z=-.05, sink=0, lod=1, flat=.9)
    for (x, y, an) in ((-2.0, -1.8, .6), (1.8, -1.6, -.5)):
        d = np.array([np.cos(an), np.sin(an), 0])
        st.pole(g, "Driftwood", np.array([x, y, .19]) - d, np.array([x, y, .19]) + d, .20, rng, r1=.18, sides=18, wob=.12, col=(.85, .82, .77), n=12)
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

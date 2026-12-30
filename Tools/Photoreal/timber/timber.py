"""The timber buildings.  bl.py --cmd python3 Tools/Photoreal/timber/timber.py cottage_a [shed_b ...] | all
Writes Data/Photoreal/Village/<name>.glb and its line in kit_timber_sockets.json / kit_timber_stats.json (same format as Data/Village/*.json).
House frame: ridge along X, the ground at z 0; finish() turns the front to +X like the old kit and lifts everything by GROUND, because the game sinks
every building by 0.35 m (SinkM): the ground line of the exported files is z = +0.35, footings and posts go on below it. TB_FAST=1 leaves the grass thin for quick looks."""
import fcntl
import json
import os
import sys
import time
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tb as B  # noqa: E402
from tb import LB, NZ, SP, TP, Z3, norm, smooth, st, tint  # noqa: E402
import tparts as H  # noqa: E402
import qem as Q  # noqa: E402
from tparts import BT, R, T, X, Geo, Path, Roof  # noqa: E402

FAST = bool(os.environ.get("TB_FAST"))
OUT = os.environ.get("TB_OUT", st.OUT)
GROUND = .35


def stretched(g):
    """share of the wood's surface whose grain is drawn out or squeezed more than 2.2 to 1 against its neighbour direction"""
    r = {}
    for m in B.HALFV:
        if m not in g.p:
            continue
        p, n, uv, c, t, u1 = g.merged(m)
        e1, e2, d1, d2 = p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]], uv[t[:, 1]] - uv[t[:, 0]], uv[t[:, 2]] - uv[t[:, 0]]
        det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
        ar = np.linalg.norm(np.cross(e1, e2), axis=1) / 2
        det = np.where(np.abs(det) < 1e-12, 1e-12, det)[:, None]
        U, V = np.linalg.norm((e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det, axis=1), np.linalg.norm((e2 * d1[:, :1] - e1 * d2[:, :1]) / det, axis=1)
        q = np.maximum(np.maximum(U, V), 1 / np.maximum(np.minimum(U, V), 1e-9))
        r[m] = round(float(ar[q > 2.2].sum() / ar.sum()), 3)
    return r


TRIS = float(os.environ.get("TB_TRIS", 1.45e6))


def lamps(M):
    """Point lights for a room with a hearth: the fire (one lamp for each metre of it) and, by day only, what falls in through the smoke holes and the door. watts: for a sky of radiance 1, see the manifest"""
    L, H.LIT["hearth"] = H.LIT["hearth"], None
    holes, H.LIT["holes"] = H.LIT["holes"], []
    door, H.LIT["door"] = H.LIT["door"], None
    if L is None:
        return []
    x, y, z, a = L
    n = max(1, int(round(a * 1.1)))
    r = [(f"hearth_{i + 1}", (x + (2 * (i + .5) / n - 1) * a * .7, y, z + .42), (1.0, .62, .33), FIRE * (1 + a) / n) for i in range(n)]
    r += [(f"day_smokehole_{i + 1}", (q[0], q[1], q[2]), (.86, .94, 1.0), DAY) for i, q in enumerate(holes)]
    if door is not None:
        r.append(("day_door", tuple(door), (.92, .96, 1.0), DAY * .3))
    return [(k, M @ np.asarray(p, float) + [0, 0, GROUND], c, w) for k, p, c, w in r]


FIRE, DAY = 40.0, 36.0


def finish(g, name, front, smoke=None, door=None, ridge=None, hearth=None):
    a = {"+x": 0, "+y": -np.pi / 2, "-y": np.pi / 2}[front]
    M = st.rotz(a)
    print(name, "stretched wood", stretched(g), flush=True)
    for m in B.HALFV:
        if m in g.p:
            g.p[m] = [(p, n, (uv * [1, .5]).astype("f4"), c, t, u1) for p, n, uv, c, t, u1 in g.p[m]]
    b = g.tris(True)
    pl = sum(v for m, v in b.items() if m.startswith("pl_"))
    own = {m: b.get(m, 0) for m in ("HB_Fleece", "ST_Cod")}                                              # fleeces, fish and firewood come on top: logs and stones keep the detail they had
    rest = sum(b.values()) - pl - sum(own.values()) - H.MORE[0]
    H.MORE[0] = 0
    k = float(np.clip((TRIS - .92 * pl) / max(rest, 1), .36, 1))                                 # solid parts are thinned, only as far as the budget asks
    if k < 1:
        big = {m: max(k, .5) if m in own else k for m, v in b.items() if not m.startswith("pl_") and m != "TB_Carve" and v > 9000}
        Q.thin(g, big, maxerr=2.5e-6 if sum(b.values()) > 3e6 else 7e-7)
        Q.thin(g, {"TB_Carve": .55}, maxerr=1e-7)                                                          # the cut edges must stay clean
        print(name, "thinned", {m: round(g.tris(True)[m] / b[m], 2) for m in big}, flush=True)
    g = g.moved(M, (0, 0, GROUND))
    f = lambda q: None if q is None else [round(float(v), 2) for v in M @ np.asarray(q, float) + [0, 0, GROUND]]  # noqa: E731
    p = os.path.join(OUT, name + ".glb")
    lm = lamps(M)
    n = st.write(p, name, g, lm)
    lo, hi = g.bounds()
    d = dict(fire=None, smoke=f(smoke), door=f(door), ridgeH=round(float(ridge) + GROUND, 2), groundZ=GROUND)
    if hearth is not None:
        d["hearth"] = f(hearth)
    if lm:
        d["lights"] = [dict(name=k, at=[round(float(v), 2) for v in q], color=c, watts=round(w, 1)) for k, q, c, w in lm]
    for fn, v in (("sockets", d), ("stats", dict(tris=n, min=[round(float(x), 2) for x in lo], max=[round(float(x), 2) for x in hi], groundZ=GROUND, materials=[st.slot(m) for m in sorted(g.p)],
                                                glbMB=round(os.path.getsize(p) / 1e6, 2), slots={st.slot(k): c for k, c in g.tris(True).items()}))):
        q = os.path.join(OUT, f"kit_timber_{fn}.json")
        with open(os.path.join(st.PR, "_cache", "timber", "json.lock"), "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            j = json.load(open(q)) if os.path.exists(q) else {}
            j[name] = v
            json.dump(j, open(q + ".tmp", "w"), indent=1); os.replace(q + ".tmp", q)
    print(name, n, "tris", lo.round(2), hi.round(2), {k: v // 1000 for k, v in g.tris(True).items()}, "albedo", {k: round(v, 3) for k, v in st.albedo(g).items() if k[:2] in ("TB", "pl", "ST")}, flush=True)


def box(L, W, x0=0.0):
    return Path([(x0 - L / 2, -W / 2), (x0 + L / 2, -W / 2), (x0 + L / 2, W / 2), (x0 - L / 2, W / 2)], True)


def rng_(name):
    return np.random.default_rng(zlib.crc32(name.encode()))


def dens(d):
    return d * (.25 if FAST else 1)


def sill_stones(g, rng, path, z0, seed=1, out=.10, ops=()):
    """One or two courses of field stones under the sill, their tops level, earth between."""
    BT.stone_ring(g, rng, path, BT.outline(path, z0 - .015, seed, .012), batter=.10, off=out, size=lambda z: (.46, .26), big=.18, maxh=.34, depth=(.32, .48), core=.18, ops=ops, boost=2 * int(path.L > 40))
    H.footing(g, rng, path, out)
    # tops: small flat pieces closing the gap to the sill
    s = np.arange(.2, path.L, .42)
    p, _, n = path.at(s + rng.normal(0, .08, len(s)))
    for q, o in zip(p, n):
        R.slab(g, q - o * .02 + rng.normal(0, .02, 2), rng.uniform(.26, .42), rng.uniform(.22, .32), .07, rng, z0 - .045, np.arctan2(o[0], -o[1]) + rng.normal(0, .3))


def yard(g, rng, path, doors, dens_=1.0, L=.18, nettles=.18, r=.85):
    BT._foot_ring(g, rng, path, doors, dens(dens_), L, nettles, r)


# ---------------------------------------------------------------------------------------------------------------- cottages
def cottage_a(name="cottage_a"):
    """Lafted dwelling on a low stone footing, turf roof on birch bark, door in the long wall."""
    rng = rng_(name)
    L, W, z0, He = 8.0, 5.6, .42, 2.62
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(L, W, He + .10, 3.98, oe=.55, og=.48, sag=.07, seed=1)
    ring = box(L + .10, W + .10)
    sill_stones(g, rng, ring, z0, out=.08)
    dc, dw, dh = .7, .92, 1.72
    ops = [("+y", dc, dw + .30, z0 + .0, z0 + dh + .24), ("+y", -2.3, .62, z0 + 1.02, z0 + 1.52), ("+x", .9, .56, z0 + 1.05, z0 + 1.52)]
    H.log_house(wd, rng, L, W, z0, He, rf, h=.245, w=.19, proj=.25, ops=ops)
    y = W / 2 + .095
    H.door(wd, R.At((dc, y - .02, z0), (0, 1, 0)), dw, dh, rng, ajar=1.28, hinge=1)
    H.homely(wd, rng, R.At((dc, y - .1, z0), (0, 1, 0)), -.06, side=-1)
    H.light(wd, R.At((-2.3, y - .05, z0 + 1.08), (0, 1, 0)), .46, .36, rng, "open")
    H.light(wd, R.At((L / 2 + .045, .9, z0 + 1.10), (1, 0, 0)), .40, .34, rng, "half")
    H.roof_wood(wd, rng, rf, purlins=2)
    # inside
    H.floor(wd, -L / 2, L / 2, -W / 2, W / 2, z0 - .06, rng)
    H.hearth(wd, rng, (-.6, 0), .62, .48, z0 - .05)
    for x in (-1.9, 1.8):
        B.log(wd, (x, 0, z0 - .1), (x, 0, 3.7), .17, .17, rng, up=(0, 1, 0), checks=3, col=(.84, .80, .74), ends=(False, False))
    H.barge(wd, rng, rf, w=.25, top=.20, cross=.34)
    H.turf_roof(r, rng, rf, thick=.18, seed=3, budget=.48e6)
    # yard
    H.woodpile(wd, rng, R.At((-1.9, -W / 2 - .50, 0), (0, -1, 0)), 3.4, 1.30, .46)
    BT.R.tub(wd, R.At((dc + 1.15, y + .36, .0), (0, 1, 0)), rng, r=.27, h=.62)
    B.log(wd, (dc + 2.55, W / 2 + 1.25, -.02), (dc + 2.55, W / 2 + 1.25, .44), .46, .44, rng, up=(0, 1, 0), checks=5, p=2, nc=30, endcol=1.0)
    for k in range(5):
        a = rng.random() * 6.28
        H.split_wood(wd, rng, np.array([dc + 2.2 + rng.normal(0, .35), W / 2 + 1.5 + rng.normal(0, .3), .06]), np.array([np.cos(a), np.sin(a), 0]) * .42, .06)
    H.ladder(wd, rng, (L / 2 + 1.15, -1.35, 0), (L / 2 + .32, -1.5, 3.05), .46)
    wd.paint(B.weather(north=(-.35, -1), rain=(.4, 1), shelter=rf.shelter(), base=z0 - .1), B.WOOD)
    g.join(wd).join(r)
    c = np.array([dc, W / 2 + .30]); n = np.array([0, 1.0])
    BT._threshold(g, rng, c - n * .1, n, 1.05, 3, seed=4)
    step(g, rng, c - n * .12, n, z0)
    yard(g, rng, box(L + .5, W + .5), [ring.near((dc, W / 2)) * 1.02])
    finish(g, name, "+y", smoke=(-.6, 0, 4.2), door=(dc, y, z0), ridge=4.05, hearth=(-.6, 0, z0))


def carvepaint(P, N):
    """Carved boards are the best wood, oiled now and then: honey brown in the shelter, silver where the rain gets at them."""
    P = P.astype(float)
    gr = np.clip(.55 + .6 * NZ(P, .7, 3) + .12 * NZ(P * [4, 4, .5], 1.0, 2), 0, 1)[:, None]
    return np.clip((.95 + .10 * NZ(P * [3, 3, .6], 1.0, 2))[:, None] * (np.array([.98, .82, .64]) * (1 - gr) + np.array([1.0, 1.0, .98]) * gr), 0, 1)


def step(g, rng, c, n, z0, w=1.0):
    """A worn block in front of a raised door sill."""
    n = np.asarray(n, float)
    R.slab(g, np.asarray(c, float) + n * .17, w * rng.uniform(1.0, 1.1), .46, .30, rng, z0 * .54 - .15, np.arctan2(n[1], n[0]) + np.pi / 2 + rng.normal(0, .02), tilt=.006)


def lining(wd, rng, path, rf, back=.62):
    """Upright boards inside a turf wall, up to the roof: nobody sits against bare sods."""
    s = np.linspace(0, path.L, int(path.L / .25))
    p, _, n = path.at(s)
    q = (p - n * back)[::-1]
    k = np.concatenate([[True], np.linalg.norm(np.diff(q, axis=0), axis=1) > .02])
    ip = Path(q[k])

    def top(s):
        c, _, _ = ip.at(np.array([float(np.clip(s, 0, ip.L))]))
        return float(rf.z(np.array(c[0, 0]), abs(c[0, 1]))) - .05
    H.board_wall(wd, rng, ip, .06, top, (), "stave", w=(.30, .46), t=.04, sill=(0, 0), plate=0, splits=.4)


def gable_top(rf, x):
    return lambda y: float(rf.z(np.array(x), np.array(y))) - .045


def walls4(g, rng, rf, L, W, z0, He, ops, style, x0=0.0, w=(.2, .34), col=(.70, 1.0), posts=True, sill=(.20, .22), gab=True, plate=.18, t=.045, sillcol=(.6, .85), zg=None):
    """Four boarded walls. ops: (side, centre, width, z0, z1) as in log_house."""
    hl, hw = L / 2, W / 2
    for side in ("-y", "+x", "+y", "-x"):
        sg = 1 if side[0] == "+" else -1
        if side[1] == "y":
            p = Path([(x0 - hl, -hw), (x0 + hl, -hw)] if sg < 0 else [(x0 + hl, hw), (x0 - hl, hw)])
            f = (lambda c: c - x0 + hl) if sg < 0 else (lambda c: hl - c + x0)
            top = He - .02
        else:
            p = Path([(x0 + hl, -hw), (x0 + hl, hw)] if sg > 0 else [(x0 - hl, hw), (x0 - hl, -hw)])
            f = (lambda c: c + hw) if sg > 0 else (lambda c: hw - c)
            gt = gable_top(rf, x0 + sg * hl) if gab else (lambda y: He - .02)
            top = (lambda s, gt=gt: gt(s - hw)) if sg > 0 else (lambda s, gt=gt: gt(hw - s))
        o = [(f(c), wd, a, b) for sd, c, wd, a, b in ops if sd == side]
        H.board_wall(g, rng, p, z0, top, o, style, w=w, col=col, sill=sill, plate=plate if side[1] == "y" or not gab else 0, t=t, sillcol=sillcol)
        if side[1] == "x" and gab:                                     # a cross rail at the wall head, the gable boards stand behind it
            ax = x0 + sg * (hl + .035)
            B.beam(g, (ax, -hw - .02, He - .10), (ax, hw + .02, He - .10), .10, .17, rng, col=tint(rng, .65, .9), checks=3)
    if posts:
        for sx in (-1, 1):
            for sy in (-1, 1):
                B.log(g, (x0 + sx * hl, sy * hw, z0 - .02), (x0 + sx * hl, sy * hw, He - .14), .25, .25, rng, up=(0, 1, 0), p=2.3, checks=4, col=tint(rng, .7, .95), ends=(False, False), wob=.04)


def cottage_b(name="cottage_b"):
    """Boards with cover boards, a steep roof of round-ended shakes, the door in the gable."""
    rng = rng_(name)
    L, W, z0, He = 6.8, 5.0, .48, 2.55
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(L, W, He + .06, 5.12, oe=.45, og=.40, sag=.07, seed=2)
    sill_stones(g, rng, box(L + .08, W + .08), z0, out=.08)
    dy, dw, dh = -.25, .90, 1.74
    ops = [("+x", dy, dw + .30, z0, z0 + dh + .24), ("+x", .1, .56, He + .52, He + 1.00), ("-y", -L / 2 + 1.7, .60, z0 + 1.02, z0 + 1.46), ("-y", 1.7, .60, z0 + 1.02, z0 + 1.46)]
    walls4(wd, rng, rf, L, W, z0, He, ops, "batten", w=(.17, .27))
    x = L / 2 + .03
    H.door(wd, R.At((x + .02, dy, z0), (1, 0, 0)), dw, dh, rng, ajar=1.22, hinge=-1)
    H.homely(wd, rng, R.At((x, dy, z0), (1, 0, 0)), -.02)
    H.light(wd, R.At((x + .02, .1, He + .58), (1, 0, 0)), .42, .36, rng, "ajar")
    for c in (-L / 2 + 1.7, 1.7):
        H.light(wd, R.At((c, -W / 2 - .05, z0 + 1.08), (0, -1, 0)), .46, .32, rng, "open" if c < 0 else "half")
    H.roof_wood(wd, rng, rf, purlins=2, rafters=0)
    H.floor(wd, -L / 2, L / 2, -W / 2, W / 2, z0 - .02, rng)
    H.hearth(wd, rng, (-.4, .1), .6, .5, z0 - .02)
    for q in (-1.6, 1.4):
        B.log(wd, (q, .0, z0), (q, .0, 4.6), .17, .17, rng, up=(0, 1, 0), checks=3, col=(.84, .80, .74), ends=(False, False))
        B.beam(wd, (q, -W / 2, He), (q, W / 2, He), .15, .17, rng, col=(.84, .80, .74), ends=(False, False))
    H.barge(wd, rng, rf, w=.25, top=.14, cross=.42, lift=.05)
    H.shake_roof(r, rng, rf, L=.52, expo=.18, t=.018, age=.60, seed=2, moss=.6)
    # stockfish and a coil on pegs under the eaves
    y = -W / 2 - .24
    for q in (-1.05, .95):
        B.beam(wd, (q, -W / 2 + .05, 2.06), (q, y - .10, 2.06), .07, .08, rng, col=(.7, .66, .6), checks=1)
    H.hung_fish(wd, rng, R.At((-.05, y, 0), (0, -1, 0)), 2.2, 2.13)
    H.woodpile(wd, rng, R.At((-.9, W / 2 + .50, 0), (0, 1, 0)), 4.0, 1.42, .46)
    for (px, py, rr, hh) in ((L / 2 + .58, dy + 1.15, .29, .68), (L / 2 + .52, dy + 1.84, .25, .58)):
        BT.R.tub(wd, R.At((px, py, 0), (1, 0, 0)), rng, r=rr, h=hh)
    for k in range(3):
        st.pole(wd, LB, (L / 2 + .55 + .12 * k, -W / 2 + .35 + .16 * k, 0), (L / 2 + .16, -W / 2 + .30 + .12 * k, 2.5 + .2 * k), .026, rng, sides=9)
    wd.paint(B.weather(rf.shelter(), base=z0 - .1), B.WOOD)
    g.join(wd).join(r)
    BT._threshold(g, rng, np.array([L / 2 + .18, dy]), np.array([1.0, 0]), .82, 2, seed=5)
    step(g, rng, np.array([L / 2 + .18, dy]), np.array([1.0, 0]), z0)
    ring = box(L + .5, W + .5)
    yard(g, rng, ring, [ring.near((L / 2, dy))])
    finish(g, name, "+x", smoke=(-.4, 0, 5.2), door=(L / 2 + .08, dy, z0), ridge=5.2, hearth=(-.4, .1, z0))


# ---------------------------------------------------------------------------------------------------------------- long houses
def bowed(L, wmax, wend):
    return lambda x: wmax / 2 - (wmax - wend) / 2 * np.clip(np.abs(np.asarray(x, float)) / (L / 2), 0, 1.15) ** 2


def bow_paths(L, hw):
    x = np.linspace(-L / 2, L / 2, 80)
    lo = Path(np.column_stack([x, -hw(x)]))
    hi = Path(np.column_stack([x[::-1], hw(x)]))
    w = float(hw(np.array(L / 2)))
    return dict([("-y", lo), ("+y", hi), ("+x", Path([(L / 2, -w), (L / 2, w)])), ("-x", Path([(-L / 2, w), (-L / 2, -w)]))])


def hall_frame(g, rng, rf, L, hw, z0, He, step=2.6, aisle=.48, dark=(.84, .80, .74)):
    """Two rows of roof posts, tie beams and braces: what is seen through a door."""
    for x in np.arange(-L / 2 + step * .8, L / 2 - step * .5, step):
        w = float(hw(np.array(x)))
        zt = float(rf.z(np.array(x), w * aisle)) - .28
        for s in (-1, 1):
            B.log(g, (x, s * w * aisle, z0 - .15), (x, s * w * aisle, zt), .24, .24, rng, up=(0, 1, 0), checks=1, nc=12, col=np.array(dark) * rng.uniform(.8, 1.15), ends=(False, False), ds=.3)
        B.beam(g, (x, -w * aisle - .35, zt - .28), (x, w * aisle + .35, zt - .28), .18, .22, rng, col=np.array(dark) * rng.uniform(.8, 1.1), checks=1, ds=.3, nc=12)
        B.beam(g, (x, -w + .1, He - .08), (x, w - .1, He - .08), .16, .18, rng, col=np.array(dark) * rng.uniform(.8, 1.1), checks=1, nc=10, ds=.35, ends=(False, False))


def benches(g, rng, L, hw, z0, skip=()):
    """Raised earth benches faced with planks along the long walls."""
    for s in (-1, 1):
        for a in np.arange(-L / 2 + .6, L / 2 - 3.0, 3.05):
            b = a + 3.0
            if any(sg == s and a - .9 < c < b + .9 for sg, c in skip):
                continue
            w = float(hw(np.array((a + b) / 2)))
            for k in range(3):
                B.plank(g, (a, s * (w - .35 - .33 * k), z0 + .42), (b, s * (w - .35 - .33 * k), z0 + .42), .32, .04, (0, 0, 1), rng, SP, np.array([.95, .92, .86]) * tint(rng, .8, 1.1), splits=0, ds=.5, nf=3)
            B.plank(g, (a, s * (w - 1.18), z0 + .20), (b, s * (w - 1.18), z0 + .20), .40, .04, (0, -s, 0), rng, SP, np.array([.86, .82, .76]) * tint(rng, .8, 1.1), splits=0, ds=.5, nf=3)


def longhouse_a(name="longhouse_a"):
    """Bow-sided hall in the Trelleborg manner: staves in a sill, raking posts outside, a hog-backed roof of pointed shakes, two smoke louvres."""
    B.COARSE = 1.7
    rng = rng_(name)
    L, wm, we, z0, He = 22.0, 7.8, 5.8, .40, 2.6
    hw = bowed(L, wm, we)
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(L, wm, He + .06, 5.86, oe=.55, og=.45, hw=hw, bow=.72, seed=3)
    dx, dw, dh = 2.5, 1.0, 1.72
    P = bow_paths(L, hw)
    ring = Path(np.vstack([P["-y"].p, P["+y"].p]), True)
    sill_stones(g, rng, ring, z0, seed=3, out=.10)
    s1 = P["+y"].near((dx, float(hw(np.array(dx)))))
    ops = {"+y": [(s1, dw + .32, z0, z0 + dh + .24)], "+x": [(we / 2, .88 + .30, z0, z0 + 1.72 + .24), (we / 2 + .02, .50, He + 1.02, He + 1.44)], "-x": [(we / 2, .50, He + 1.02, He + 1.44)]}
    for k, p in P.items():
        if k[1] == "y":
            H.board_wall(wd, rng, p, z0, He - .01, ops.get(k, ()), "stave", w=(.24, .38), t=.055, zp=He - .01)
        else:
            gt = gable_top(rf, L / 2 if k == "+x" else -L / 2)
            H.board_wall(wd, rng, p, z0, lambda s, gt=gt: gt(s - we / 2), ops.get(k, ()), "stave", w=(.24, .38), t=.055, plate=0)
            sg = 1 if k == "+x" else -1
            B.beam(wd, (sg * (L / 2 + .04), -we / 2 - .03, He - .12), (sg * (L / 2 + .04), we / 2 + .03, He - .12), .12, .20, rng, col=tint(rng, .7, .9), checks=4)
            H.light(wd, R.At((sg * (L / 2 + .05), .02 * sg, He + 1.05), (sg, 0, 0)), .38, .34, rng, "none")
    for sx in (-1, 1):
        for sy in (-1, 1):
            B.log(wd, (sx * L / 2, sy * we / 2, z0 - .02), (sx * L / 2, sy * we / 2, He - .17), .30, .30, rng, up=(0, 1, 0), p=2.2, checks=4, col=tint(rng, .7, .95), ends=(False, False))
    # raking posts, their feet on stones, their heads against the wall plate
    for sy in (-1, 1):
        x = -L / 2 + 1.5
        while x < L / 2 - .9:
            if not (sy > 0 and abs(x - dx) < 1.15):
                w = float(hw(np.array(x)))
                xx = x + rng.normal(0, .05)
                B.log(wd, (xx, sy * (w + 1.02), -.16), (xx, sy * (w + .10), He - .25), .23, .21, rng, up=(1, 0, 0), p=2.4, checks=4, col=tint(rng, .75, 1.0), taper=.12, bow=.006)
                for _ in range(2):
                    X.loose(g, (xx + rng.normal(0, .16), sy * (w + 1.08) + rng.normal(0, .1)), rng.uniform(.26, .44), rng, z=-.05)
            x += 2.12
    w = float(hw(np.array(dx)))
    H.door(wd, R.At((dx, w + .02, z0), (0, 1, 0)), dw, dh, rng, ajar=1.3, hinge=1, jamb=.18)
    H.homely(wd, rng, R.At((dx, w, z0), (0, 1, 0)), -.10, d=1.5, side=-1)
    H.door(wd, R.At((L / 2 + .02, 0, z0), (1, 0, 0)), .88, 1.72, rng, ajar=.0, hinge=-1, jamb=.16)
    hs = [H.hole(q) for q in (-3.0, 4.5)]
    H.roof_wood(wd, rng, rf, purlins=3, holes=hs)
    H.floor(wd, -L / 2 + .1, L / 2 - .1, -wm / 2, wm / 2, z0 - .10, rng, hw=lambda x: hw(x) - .06)
    H.hearth(wd, rng, (0, 0), 1.7, .45, z0 - .10)
    hall_frame(wd, rng, rf, L, hw, z0 - .1, He)
    benches(wd, rng, L, hw, z0 - .1, [(1, dx)])
    H.barge(wd, rng, rf, w=.30, t=.05, top=.15, cross=.62, lift=.16)
    H.shake_roof(r, rng, rf, w=(.10, .23), L=.60, expo=.215, t=.022, age=.62, seed=4, moss=.6, green=.38, holes=hs, runs=(-3.0, 4.5), nu=4)
    for q in (-3.0, 4.5):
        H.louvre(r, rng, rf, q)
    H.woodpile(wd, rng, R.At((-6.1, float(hw(np.array(-6.1))) + 1.45, 0), (0, 1, 0)), 3.0, 1.30, .46)
    for (px, rr, hh) in ((dx + 1.42, .29, .70), (dx + 2.02, .24, .56)):
        BT.R.tub(wd, R.At((px, w + .55, 0), (0, 1, 0)), rng, r=rr, h=hh)
    B.log(wd, (dx - 3.0, w + 2.55, -.02), (dx - 3.0, w + 2.55, .46), .50, .47, rng, up=(0, 1, 0), checks=5, p=2, nc=30, endcol=1.0)
    wd.paint(B.weather(north=(-.35, -1), rain=(.4, 1), shelter=rf.shelter(1.0), base=z0 - .1, green=.45), B.WOOD)
    g.join(wd).join(r)
    BT._threshold(g, rng, np.array([dx, w + .15]), np.array([0, 1.0]), 1.25, 4, seed=6)
    step(g, rng, np.array([dx, w + .15]), np.array([0, 1.0]), z0)
    BT._threshold(g, rng, np.array([L / 2 + .15, 0]), np.array([1.0, 0]), .85, 2, seed=7)
    step(g, rng, np.array([L / 2 + .15, 0]), np.array([1.0, 0]), z0)
    yard(g, rng, ring, [ring.near((dx, w)), ring.near((L / 2, 0))])
    finish(g, name, "+y", smoke=(-3.0, 0, 6.25), door=(dx, w + .07, z0), ridge=5.95, hearth=(0, 0, z0))


def longhouse_b(name="longhouse_b"):
    """Long turf house: herringbone sod walls, bowed, a grass roof, a timber gable of staves with the door."""
    B.COARSE = 1.4
    rng = rng_(name)
    g, r, wd = Geo(), Geo(), Geo()
    xf, xb, Hw = 10.3, -10.9, 1.72
    x0, Lr = (xf + xb) / 2, xf - xb
    hw = lambda x: 4.15 - .72 * np.clip(np.abs((np.asarray(x, float) - x0) / (Lr / 2)), 0, 1.1) ** 2  # noqa: E731
    We = float(hw(np.array(xf)))
    ze, zr = Hw + .02, 4.40
    rf = Roof(Lr, 8.3, ze + .10, zr - .06, oe=.10, og=.36, og0=.02, hw=hw, bow=.30, x0=x0, seed=6)
    gy = 2.55
    xs = np.linspace(xf, xb + 1.6, 60)
    side = np.column_stack([xs, hw(xs)])[1:]
    c0 = np.array([xf - .40, float(hw(np.array(xf - .40))) - .40])                          # the wall's front corners are rounded
    side = np.vstack([c0 + .40 * np.column_stack([np.sin(q), np.cos(q)]) for q in [np.linspace(np.pi / 2, 0, 9)]] + [side[side[:, 0] < xf - .45]])
    W2 = float(hw(np.array(xb + 1.6)))
    a = np.linspace(0, np.pi / 2, 16)[1:]
    c1 = np.column_stack([xb + 1.6 - 1.6 * np.sin(a), W2 - 1.6 + 1.6 * np.cos(a)])
    half = np.vstack([[[xf, gy]], side, c1])
    path = Path(np.vstack([half, half[::-1] * [1, -1]]))
    slope = lambda x: (rf.ridge(x) - rf.He) / hw(x)  # noqa: E731
    top = lambda p: np.where(p[:, 0] < xb + 1.3, np.maximum(Hw + .15, rf.z(p[:, 0] + .1, np.abs(p[:, 1])) - .02), Hw + .15)  # noqa: E731
    H.sod_wall(g, rng, path, top, foot=.40, seed=3)
    lining(wd, np.random.default_rng(71), path, rf)
    hs = [H.hole(x0 - 2.0)]
    H.roof_wood(wd, rng, rf, purlins=2, holes=hs)
    H.turf_roof(r, rng, rf, thick=.22, seed=8, hold=None, bark=False, budget=.42e6, L=1.15, holes=hs)
    # the timber front, set between the two wall ends
    z0 = .20
    p = Path([(xf - .10, -gy - .15), (xf - .10, gy + .15)])
    gt = gable_top(rf, xf)
    dw, dh = .92, 1.72
    S = gy + .15
    ops = [(S, dw + .32, z0, z0 + dh + .24), (S - 1.45, .56, z0 + 1.0, z0 + 1.44), (S, .52, 2.75, 3.20)]
    H.board_wall(wd, rng, p, z0, lambda s: min(gt(s - S), 9), ops, "stave", w=(.22, .36), t=.055, plate=0)
    B.beam(wd, (xf - .04, -We + .72, Hw + .42), (xf - .04, We - .72, Hw + .42), .14, .22, rng, col=tint(rng, .7, .9), checks=4)
    q = Path([(xf - .16, -We), (xf - .16, We)])
    H.board_wall(wd, rng, q, Hw + .3, lambda s: gt(s - We) - .02, [(We, 5.1, 0, 2.2), (We, .52, 2.75, 3.20)], "stave", sill=(0, 0), plate=0)
    H.door(wd, R.At((xf - .08, 0, z0), (1, 0, 0)), dw, dh, rng, ajar=1.3, hinge=-1, jamb=.17)
    H.homely(wd, rng, R.At((xf - .1, 0, z0), (1, 0, 0)), -.10, d=1.3)
    H.light(wd, R.At((xf - .06, -1.45, z0 + 1.05), (1, 0, 0)), .42, .34, rng, "half")
    H.light(wd, R.At((xf - .06, 0, 2.80), (1, 0, 0)), .38, .34, rng, "none")
    f2 = Path([(xf + .02, -gy - .2), (xf + .02, gy + .2)])
    F = X.Face(f2.L, .24, rng, size=lambda z: (.5, .22), maxh=.28, tries=80)
    F.build(g, X.OnPath(f2, .02, 0), rng, X.ROCK, depth=(.26, .36))
    H.barge(wd, rng, rf, w=.27, top=.26, cross=.46, ends=(False, True), lift=.06)
    H.floor(wd, xb + 1, xf - .15, -3, 3, .10, rng, hw=lambda x: hw(x) - .75)
    H.hearth(wd, rng, (3.0, 0), 1.5, .45, .10)
    fr = Roof(Lr, 6.2, rf.He, rf.Hr, sag=0, x0=x0)
    for x in np.arange(xb + 2.6, xf - 1.0, 2.7):
        for s in (-1, 1):
            B.log(wd, (x, s * 1.55, 0), (x, s * 1.55, float(rf.z(np.array(x), 1.55)) - .22), .22, .22, rng, up=(0, 1, 0), checks=3, col=(.84, .80, .74), ends=(False, False), ds=.14)
        B.beam(wd, (x, -1.95, float(rf.z(np.array(x), 1.55)) - .50), (x, 1.95, float(rf.z(np.array(x), 1.55)) - .50), .16, .2, rng, col=(.82, .78, .72), checks=2, ds=.16)
    H.louvre(r, rng, rf, x0 - 2.0, h=.40, lift=.14)
    H.fish_rack(wd, rng, R.At((xf + 3.45, 4.35, 0), (-1, 0, 0)), 4.1, 2.05, bays=3)
    BT.R.tub(wd, R.At((xf + .55, -1.55, 0), (1, 0, 0)), rng, r=.28, h=.66)
    H.woodpile(wd, rng, R.At((xf + .75, -gy - .75, 0), (1, 0, 0)), 1.7, 1.05, .46)
    rf.inset = .32
    wd.paint(B.weather(rf.shelter(1.0), base=.1, green=1.0), B.WOOD)
    g.join(wd).join(r)
    BT._threshold(g, rng, np.array([xf + .05, 0]), np.array([1.0, 0]), 1.15, 3, seed=8)
    s = np.linspace(0, path.L, 700)
    pp, _, o = path.at(s)
    k = pp[:, 0] < xf - .02
    T.foot(g, rng, pp[k][pp[k][:, 1] > 0], o[k][pp[k][:, 1] > 0], dens(1), .20, nettles=.06); T.foot(g, rng, pp[k][pp[k][:, 1] < 0], o[k][pp[k][:, 1] < 0], dens(1), .20, nettles=.06)
    finish(g, name, "+x", smoke=(x0 - 2.0, 0, 5.0), door=(xf + .02, 0, z0), ridge=4.6, hearth=(3.0, 0, .1))


# ---------------------------------------------------------------------------------------------------------------- halls
def hallhouse_a(name="hallhouse_a"):
    """The chief's hall: long, high, slightly bowed, stave walls, steep roof of pointed shakes, three louvres, a gallery along the front, carved wind
    boards and door posts."""
    B.COARSE = 1.7
    rng = rng_(name)
    L, wm, we, z0, He = 27.0, 9.4, 8.2, .50, 3.10
    hw = bowed(L, wm, we)
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(L, wm, He + .06, 7.60, oe=.58, og=.55, hw=hw, bow=.34, seed=5)
    dw, dh = 1.70, 2.22
    P = bow_paths(L, hw)
    ring = Path(np.vstack([P["-y"].p, P["+y"].p]), True)
    sill_stones(g, rng, ring, z0, seed=4, out=.10)
    ph = P["+y"]
    s0, sa, sb = (ph.near((x, float(hw(np.array(float(x)))))) for x in (0, -6, 6))
    lt = lambda s: (s, .62, z0 + 1.45, z0 + 1.93)  # noqa: E731
    lo = P["-y"]
    ops = {"+y": [(s0, dw + .44, z0, z0 + dh + .24), lt(sa), lt(sb)], "-y": [lt(lo.near((x, -float(hw(np.array(float(x))))))) for x in (-7.5, 0, 7.5)],
           "+x": [(we / 2, .92 + .32, z0, z0 + 1.86 + .24), (we / 2, .60, He + 1.42, He + 1.90)], "-x": [(we / 2, .60, He + 1.42, He + 1.90)]}
    for k, p in P.items():
        if k[1] == "y":
            H.board_wall(wd, rng, p, z0, He - .01, ops.get(k, ()), "stave", w=(.27, .42), t=.06, sill=(.24, .27), plate=.22)
        else:
            sg = 1 if k == "+x" else -1
            gt = gable_top(rf, sg * L / 2)
            H.board_wall(wd, rng, p, z0, lambda s, gt=gt: gt(s - we / 2), ops[k], "stave", w=(.27, .42), t=.06, sill=(.24, .27), plate=0)
            B.beam(wd, (sg * (L / 2 + .05), -we / 2 - .03, He - .15), (sg * (L / 2 + .05), we / 2 + .03, He - .15), .14, .24, rng, col=tint(rng, .7, .9), checks=4)
            B.beam(wd, (sg * (L / 2 + .05), -1.9, He + 2.25), (sg * (L / 2 + .05), 1.9, He + 2.25), .12, .18, rng, col=tint(rng, .7, .9), checks=3)
            H.light(wd, R.At((sg * (L / 2 + .055), 0, He + 1.47), (sg, 0, 0)), .46, .38, rng, "none")
    for sx in (-1, 1):
        for sy in (-1, 1):
            B.log(wd, (sx * L / 2, sy * we / 2, z0 - .02), (sx * L / 2, sy * we / 2, He - .20), .36, .36, rng, up=(0, 1, 0), p=2.1, checks=5, col=tint(rng, .75, .95), ends=(False, False), nc=26)
    yw = wm / 2 + .02
    # the great door: one frame with carved posts, two leaves
    at = R.At((0, yw + .03, z0), (0, 1, 0))
    for s in (-1, 1):
        q = R.At(at(s * dw / 4, 0, 0), (0, 1, 0))
        H.door(wd, q, dw / 2 - .005, dh, rng, ajar=1.3 if s > 0 else .9, hinge=s, jamb=.001, lintel=-.4, sill=False, boards=(.18, .28))
    cv, kc = H.jamb_carver(1), Geo()
    H.homely(wd, rng, R.At((0, yw, z0), (0, 1, 0)), -.06, d=1.5, w=2.2, h=2.3)
    for s in (-1, 1):
        cv(kc, at, s * (dw / 2 + .16), .34, dh, rng)
    B.beam(wd, at(-dw / 2 - .55, .03, dh + .15), at(dw / 2 + .55, .03, dh + .15), .26, .26, rng, col=tint(rng, .8, .95), checks=4)
    H.carved(kc, rng, at(-dw / 2 - .02, .175, dh + .15), at(dw / 2 + .02, .175, dh + .15), .215, .035, (0, 1, 0), 2, scale=1.0)
    B.beam(wd, at(-dw / 2, .0, .04), at(dw / 2, 0, .04), .30, .13, rng, col=(.72, .68, .60), checks=3, ds=.06, ends=(False, False), clip=lambda P: P - np.array([0, 0, .045]) * np.exp(-(P[..., :1] / .55) ** 2) * (P[..., 2:] > z0 + .04))
    H.door(wd, R.At((L / 2 + .03, 0, z0), (1, 0, 0)), .92, 1.86, rng, ajar=0, hinge=-1, jamb=.17)
    for x in (-6, 6):
        H.light(wd, R.At((x, float(hw(np.array(x))) + .03, z0 + 1.51), (0, 1, 0)), .48, .36, rng, "open" if x < 0 else "half")
    for x in (-7.5, 0, 7.5):
        H.light(wd, R.At((x, -float(hw(np.array(x))) - .03, z0 + 1.51), (0, -1, 0)), .48, .36, rng, "ajar")
    hs = [H.hole(q, 1.05, .70) for q in (-7.0, .5, 7.5)]
    H.roof_wood(wd, rng, rf, purlins=4, boards=(.20, .32), pr=.10, holes=hs)
    H.floor(wd, -L / 2 + .1, L / 2 - .1, -wm / 2, wm / 2, z0 - .06, rng, hw=lambda x: hw(x) - .06)
    for sg, spans in ((-1, ((-we / 2 + .1, we / 2 - .1),)), (1, ((-we / 2 + .1, -.66), (.66, we / 2 - .1)))):                # a floor log against each end sill: no daylight under it
        for a, b in spans:
            B.beam(wd, (sg * (L / 2 - .19), a, z0 - .01), (sg * (L / 2 - .19), b, z0 - .01), .16, .17, rng, col=tint(rng, .6, .8), checks=2)
    H.hearth(wd, rng, (0, 0), 2.6, .55, z0 - .06)
    hall_frame(wd, rng, rf, L, hw, z0 - .06, He, step=2.7)
    benches(wd, rng, L, hw, z0 - .06, [(1, 0)])
    H.carved_barge(kc, rng, rf, w=.40, t=.06, top=.17, cross=.85, len_=3.0, foot=1.1)
    H.shake_roof(r, rng, rf, w=(.11, .25), L=.66, expo=.235, t=.024, age=.62, seed=5, moss=.6, green=.38, nu=4, holes=hs, runs=(-7.0, .5, 7.5))
    for x in (-7.0, .5, 7.5):
        H.louvre(r, rng, rf, x, w=1.05, d=.70, h=.46)
    # the gallery
    gl, gd = 15.0, 2.2
    hr = H.pent_roof(r, rng, -gl / 2 - .30, gl / 2 + .30, yw - .02, He - .10, yw + gd + .35, 2.18, w=(.11, .25), L=.56, expo=.22, t=.022, age=.60, seed=9, moss=.6, green=.38, nu=4)
    zq = 2.18 + .35 * float(hr.slope(np.array(0.))) - .14
    n = 8
    for i in range(n + 1):
        x = -gl / 2 + .1 + (gl - .2) * i / n
        if abs(x) < .5:
            continue
        zb = .10
        R.slab(g, (x, yw + gd), .50, .46, .20, rng, .02, rng.random() * 6.28, tilt=.01); H.root(g, rng, (x, yw + gd), .5)
        B.log(wd, (x, yw + gd, zb), (x, yw + gd, zq), .21, .21, rng, up=(0, 1, 0), p=2.0, checks=5, col=tint(rng, .75, 1.0), ends=(False, False), taper=.10, nc=24)
        for s in (-1, 1):
            if -gl / 2 + .3 < x + s * .5 < gl / 2 - .3:
                a, b = np.array([x + s * .02, yw + gd, zq - .68]), np.array([x + s * .74, yw + gd, zq + .04])
                B.beam(wd, a, b, .10, .12, rng, up=(0, 1, 0), col=tint(rng, .7, .95), checks=1, ds=.08)
        B.beam(wd, (x, yw - .1, He - .46), (x, yw + gd + .16, zq + .02), .11, .13, rng, col=tint(rng, .6, .85), checks=2)
    B.beam(wd, (-gl / 2 - .25, yw + gd, zq + .08), (.1, yw + gd, zq + .08), .18, .18, rng, col=tint(rng, .75, .95), checks=4)
    B.beam(wd, (-.1, yw + gd, zq + .08), (gl / 2 + .25, yw + gd, zq + .08), .18, .18, rng, col=tint(rng, .75, .95), checks=4)
    for s in (-1, 1):
        B.plank(wd, (s * (gl / 2 + .34), yw, He + .0), (s * (gl / 2 + .34), yw + gd + .42, 2.17), .24, .045, (s, 0, 0), rng, SP, tint(rng, .8, 1), splits=2)
    # flags under it
    pts = [(-gl / 2 + .3 + i * .62 + rng.normal(0, .05) + (j % 2) * .3, yw + .42 + j * .60) for i in range(int(gl / .62)) for j in range(3)]
    for q in pts:
        R.slab(g, np.array(q) + rng.normal(0, .03, 2), rng.uniform(.56, .74), rng.uniform(.48, .60), .14, rng, -.005, rng.choice([0, np.pi]) + rng.normal(0, .35), tilt=.012)
    X_, Y_ = np.meshgrid(np.linspace(-gl / 2 - .35, gl / 2 + .35, 120), np.linspace(yw - .1, yw + gd + .5, 26), indexing="ij")
    st.sheet(g, "TB_Trodden", np.stack([X_, Y_, .045 + .014 * NZ(np.stack([X_, Y_], -1), 3, 3) - .09 * np.maximum(smooth(np.abs(X_), gl / 2 - .3, gl / 2 + .3), smooth(Y_, yw + gd - .1, yw + gd + .45))], -1), np.stack([X_, Y_], -1) / st.tile("TB_Trodden"), .8)
    # a bench, casks, wood
    for a, b in ((-6.8, -4.4), (3.0, 5.2)):
        B.plank(wd, (a, yw + .36, .46), (b, yw + .36, .46), .36, .06, (0, 0, 1), rng, SP, tint(rng, .85, 1), splits=2)
        for x in (a + .35, b - .35):
            B.log(wd, (x, yw + .36, .0), (x, yw + .36, .43), .30, .28, rng, up=(0, 1, 0), checks=3, col=tint(rng, .7, .9), ends=(False, False))
    for (px, rr, hh) in ((8.9, .30, .74), (9.55, .26, .60)):
        BT.R.tub(wd, R.At((px, float(hw(np.array(px))) + .55, 0), (0, 1, 0)), rng, r=rr, h=hh)
    H.woodpile(wd, rng, R.At((-11.0, float(hw(np.array(-11.0))) + .72, 0), (0, 1, 0)), 3.4, 1.40, .48)
    for k in range(3):
        st.pole(wd, LB, (10.7 + .15 * k, 4.95 + .1 * k, 0), (10.8 + .12 * k, 4.50, 2.30 + .07 * k), .028, rng, sides=9)
    sh = rf.shelter(1.2)

    def shelter(P):
        under = (np.abs(P[:, 0]) < gl / 2 + .2) & (P[:, 1] > yw - .4) & (P[:, 1] < yw + gd - .2) & (P[:, 2] < He)
        return np.maximum(sh(P), np.where(under, .30 + .28 * smooth(P[:, 2], .4, 2.2), 0))
    wd.paint(B.weather(north=(-.35, -1), rain=(.4, 1), shelter=shelter, base=z0 - .15, green=.6), B.WOOD)
    kc.paint(carvepaint, B.WOOD + ("TB_Carve",))
    g.join(kc)
    g.join(wd).join(r)
    step(g, rng, (0, yw + .10), (0, 1.0), z0, 1.9)
    H.mud(g, rng, (0, yw + gd + .55), 1.05, seed=9, stretch=(1.7, .70))
    BT._threshold(g, rng, np.array([L / 2 + .16, 0]), np.array([1.0, 0]), .9, 2, seed=11)
    step(g, rng, np.array([L / 2 + .16, 0]), np.array([1.0, 0]), z0)
    ss = np.linspace(0, ring.L, 900)
    p, _, o = ring.at(ss)
    p = p + o * .12
    for sg, k in ((1, (p[:, 1] > 0) & (p[:, 0] > gl / 2 + .3)), (1, (p[:, 1] > 0) & (p[:, 0] < -gl / 2 - .3)), (-1, p[:, 1] < 0)):
        T.foot(g, rng, p[k], o[k], dens(1), .19, nettles=.06, avoid=lambda q: np.hypot(q[:, 0] - L / 2, q[:, 1]) < .8)
    finish(g, name, "+y", smoke=(.5, 0, 8.1), door=(0, yw + .05, z0), ridge=7.7, hearth=(0, 0, z0))


def hallhouse_b(name="hallhouse_b"):
    """Long lafted hall: hewn logs butted between paired clamp posts, turf roof, two louvres, a gabled porch on posts in the long wall."""
    B.COARSE = 1.7
    rng = rng_(name)
    L, W, z0, He = 25.0, 8.4, .50, 2.95
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(L, W, He + .10, 5.32, oe=.58, og=.52, sag=.20, seed=7)
    ring = box(L + .1, W + .1)
    sill_stones(g, rng, ring, z0, seed=8, out=.09)
    dx, dw, dh = 1.5, 1.10, 1.92
    lit = (-8.5, -4.5, 6.0, 9.5)
    ops = [("+y", dx, dw + .32, z0, z0 + dh + .24), ("+x", 0, .85 + .30, z0, z0 + 1.80 + .24)] + [("+y", x, .64, z0 + 1.26, z0 + 1.76) for x in lit] + [("-y", x, .64, z0 + 1.26, z0 + 1.76) for x in (-8, 0, 8)]
    ops += [("+x", 0, .50, He + .75, He + 1.20), ("-x", 0, .50, He + .75, He + 1.20)]
    J = (-6.5, 4.0)
    ops += [(sd, x, .012, z0 - 1, He + 1) for sd in ("+y", "-y") for x in J]                # where logs are butted
    H.log_house(wd, rng, L, W, z0, He, rf, h=.272, w=.21, proj=.30, ops=ops, checks=4, ds=.13)
    y = W / 2 + .105
    for sy in (-1, 1):                                                                      # clamps: paired hewn uprights through-bolted with wooden keys
        for x in J:
            for q in (y + .06, W / 2 - .17):
                B.beam(wd, (x, sy * q, z0 - .02), (x, sy * q, He + .08), .28, .12, rng, up=(0, 1, 0), col=tint(rng, .75, .95), checks=4)
            for z in np.arange(z0 + .35, He, .72):
                B.beam(wd, (x + rng.normal(0, .02), sy * (W / 2 - .3), z), (x, sy * (y + .20), z), .055, .055, rng, col=tint(rng, .7, .9), checks=0, ds=.06)
                B.beam(wd, (x - .12, sy * (y + .155), z), (x + .12, sy * (y + .155), z + .01), .03, .05, rng, col=tint(rng, .7, .9), checks=0, ds=.06)
    H.door(wd, R.At((dx, y - .02, z0), (0, 1, 0)), dw, dh, rng, ajar=1.32, hinge=1, jamb=.19, carve=H.jamb_carver(1))
    H.homely(wd, rng, R.At((dx, y - .1, z0), (0, 1, 0)), -.06, d=1.4, side=-1, h=2.05)
    H.door(wd, R.At((L / 2 + .085, 0, z0), (1, 0, 0)), .85, 1.80, rng, ajar=0, hinge=-1, jamb=.16)
    for x in lit:
        H.light(wd, R.At((x, y - .05, z0 + 1.32), (0, 1, 0)), .48, .36, rng, "open" if x > 0 else "half")
    for x in (-8, 0, 8):
        H.light(wd, R.At((x, -y + .05, z0 + 1.32), (0, -1, 0)), .48, .36, rng, "ajar")
    for s in (-1, 1):
        H.light(wd, R.At((s * (L / 2 + .06), 0, He + .80), (s, 0, 0)), .36, .34, rng, "none")
    hs = [H.hole(q) for q in (-5.0, 5.5)]
    H.roof_wood(wd, rng, rf, purlins=4, boards=(.20, .32), pr=.10, holes=hs)
    H.floor(wd, -L / 2, L / 2, -W / 2, W / 2, z0 - .06, rng)
    H.hearth(wd, rng, (0, 0), 2.4, .5, z0 - .06)
    cw = lambda x: np.full(np.shape(x), W / 2)  # noqa: E731
    hall_frame(wd, rng, rf, L, cw, z0 - .06, He, step=3.0)
    benches(wd, rng, L, cw, z0 - .06, [(1, dx)])
    kc = Geo()
    H.carved_barge(kc, rng, rf, w=.38, t=.06, top=.25, cross=.70, len_=2.4, foot=.9, lift=.16)
    H.turf_roof(r, rng, rf, thick=.20, seed=9, budget=.34e6, L=1.15, holes=hs)
    for x in (-5.0, 5.5):
        H.louvre(r, rng, rf, x, h=.40, lift=.14)
    # porch: its own small house, ridge out of the wall
    k, kr = Geo(), Geo()
    D, Wp, ep, zp = 2.25, 2.7, 2.18, 3.22
    pf = Roof(D, Wp, ep, zp, oe=.30, og=.34, og0=.0, sag=.02, x0=D / 2, seed=11)
    for s in (-1, 1):
        ypp = s * (Wp / 2 - .10)
        R.slab(kr, (D - .12, ypp), .48, .44, .22, rng, .03, 0, tilt=.01); H.root(kr, rng, (D - .12, ypp), .48)
        B.log(k, (D - .12, ypp, .13), (D - .12, ypp, ep - .02), .22, .22, rng, up=(0, 1, 0), checks=5, col=tint(rng, .8, 1), ends=(False, False), nc=24)
        B.beam(k, (-.05, ypp, ep - .04), (D + .22, ypp, ep - .04), .17, .17, rng, col=tint(rng, .75, .95), checks=3)
        a, b = np.array([D - .12, ypp, ep - .75]), np.array([D - .12, ypp - s * .66, ep + .03])
        B.beam(k, a, b, .10, .10, rng, up=(1, 0, 0), col=tint(rng, .7, .95), checks=1, ds=.08)
        for q in range(4):                                                                  # low side walls of staves, a seat inside
            B.plank(k, (.28 + q * .46, ypp, .10), (.28 + q * .46, ypp, 1.02 + rng.normal(0, .01)), .44, .045, (0, s, 0), rng, SP, tint(rng, .75, 1), splits=1)
        B.beam(k, (.02, ypp, 1.06), (D - .16, ypp, 1.06), .12, .09, rng, col=tint(rng, .75, .95), checks=2)
        B.plank(k, (.06, ypp - s * .24, .46), (D - .28, ypp - s * .24, .46), .34, .05, (0, 0, 1), rng, SP, tint(rng, .85, 1), splits=1)
        for xx in (.35, D - .6):
            B.plank(k, (xx, ypp - s * .24, .02), (xx, ypp - s * .24, .44), .28, .05, (1, 0, 0), rng, SP, tint(rng, .7, .9), splits=0)
    B.beam(k, (D - .12, -Wp / 2 - .12, ep + .05), (D - .12, Wp / 2 + .12, ep + .05), .17, .17, rng, col=tint(rng, .75, .95), checks=3)
    q = Path([(D - .10, -Wp / 2), (D - .10, Wp / 2)])
    H.board_wall(k, rng, q, ep + .12, lambda s: float(pf.z(np.array(D), s - Wp / 2)) - .04, (), "stave", sill=(0, 0), plate=0, w=(.18, .28), t=.035)
    H.roof_wood(k, rng, pf, purlins=1, fine=.8)
    H.barge(k, rng, pf, w=.22, top=.18, cross=.38, ends=(False, True), lift=.05)
    H.turf_roof(kr, rng, pf, thick=.15, seed=12, budget=.08e6, cover=.75, ends=(False, True))
    M = st.rotz(np.pi / 2)
    wd.join(k.moved(M, (dx, y - .02, 0))); r.join(kr.moved(M, (dx, y - .02, 0)))
    for i in range(4):
        for j in range(3):
            R.slab(g, (dx - .72 + j * .72 + rng.normal(0, .04), y + .55 + i * .62), rng.uniform(.64, .78), rng.uniform(.5, .62), .15, rng, .0, rng.normal(0, .2), tilt=.012)
    H.woodpile(wd, rng, R.At((-9.9, W / 2 + .62, 0), (0, 1, 0)), 3.6, 1.40, .48)
    for (px, rr, hh) in ((dx + 2.25, .29, .72), (dx + 2.88, .25, .58)):
        BT.R.tub(wd, R.At((px, W / 2 + .62, 0), (0, 1, 0)), rng, r=rr, h=hh)
    B.log(wd, (-7.0, W / 2 + 2.95, -.02), (-7.0, W / 2 + 2.95, .46), .52, .48, rng, up=(0, 1, 0), checks=5, p=2, nc=30, endcol=1.0)
    for _ in range(9):
        a = rng.random() * 6.28
        H.split_wood(wd, rng, np.array([-7.2 + rng.normal(0, .55), W / 2 + 2.8 + rng.normal(0, .3), .06]), np.array([np.cos(a), np.sin(a), 0]) * .44, .062)
    sh = rf.shelter(1.2)
    wd.paint(B.weather(north=(-.35, -1), rain=(.4, 1), shelter=lambda P: np.maximum(sh(P), np.where((np.abs(P[:, 0] - dx) < 1.25) & (P[:, 1] > W / 2 - .3) & (P[:, 1] < W / 2 + D - .25) & (P[:, 2] < 2.6), .5 + .4 * smooth(P[:, 2], .4, 2.2), 0)), base=z0 - .15, green=.5), B.WOOD)
    kc.paint(carvepaint, B.WOOD + ("TB_Carve",))
    g.join(kc)
    g.join(wd).join(r)
    step(g, rng, (dx, y + .04), (0, 1.0), z0, 1.15)
    H.mud(g, rng, (dx, y + D + .5), 1.05, seed=12)
    BT._threshold(g, rng, np.array([L / 2 + .2, 0]), np.array([1.0, 0]), .9, 2, seed=13)
    step(g, rng, np.array([L / 2 + .2, 0]), np.array([1.0, 0]), z0)
    rr_ = box(L + .5, W + .5)
    yard(g, rng, rr_, [rr_.near((dx, W / 2)), rr_.near((dx - 1.0, W / 2)), rr_.near((dx + 1.0, W / 2)), rr_.near((L / 2, 0))])
    finish(g, name, "+y", smoke=(-5.0, 0, 6.0), door=(dx, y, z0), ridge=5.5, hearth=(0, 0, z0))


# ---------------------------------------------------------------------------------------------------------------- lofts and stores
def tall_a(name="tall_a"):
    """Loft: a lafted store below, above it a jettied storey with an open gallery on two sides, carried on the log ends."""
    rng = rng_(name)
    L, W, z0, h1 = 4.8, 4.2, .55, 2.25
    g, r, wd = Geo(), Geo(), Geo()
    zf = z0 + h1
    ov = .75
    Lu, Wu = L + 2 * ov, W + 2 * ov
    zu, He = zf + .24, zf + 2.22
    rf = Roof(Lu, Wu, He + .06, 7.52, oe=.42, og=.36, sag=.05, seed=13)
    H.corner_stones(g, rng, L, W, z0, mid=[(0, -W / 2), (0, W / 2)], s=.60)
    dw, dh = .86, 1.62
    H.log_house(wd, rng, L, W, z0, zf, None, h=.25, w=.19, proj=.24, ops=[("+x", 0, dw + .28, z0, z0 + dh + .24), ("-y", -.8, .46, z0 + 1.02, z0 + 1.40)])
    H.door(wd, R.At((L / 2 + .075, 0, z0), (1, 0, 0)), dw, dh, rng, ajar=1.15, hinge=-1)
    H.homely(wd, rng, R.At((L / 2, 0, z0), (1, 0, 0)), .02, d=.9)
    H.light(wd, R.At((-.8, -W / 2 - .05, z0 + 1.06), (0, -1, 0)), .32, .28, rng, "none")
    H.floor(wd, -L / 2, L / 2, -W / 2, W / 2, z0 + .02, rng, col=.4)
    # the upper log room
    ud = -.6
    H.log_house(wd, rng, L, W, zu + .02, He, None, h=.25, w=.17, proj=.14, ops=[("-y", ud, .84 + .28, zu, zu + 1.62 + .24)], moss=.6)
    H.door(wd, R.At((ud, -W / 2 - .07, zu + .02), (0, -1, 0)), .84, 1.60, rng, ajar=.35, hinge=1)
    # joists: hewn log ends that carry the gallery
    for x in np.linspace(-Lu / 2 + .12, Lu / 2 - .12, 9):
        B.log(wd, (x, -Wu / 2 - .16, zf + .06), (x, Wu / 2 + .16, zf + .06), .19, .21, rng, p=2.8, checks=4, col=tint(rng, .7, .95))
    y = -Wu / 2 + .02
    while y < Wu / 2 - .05:
        w = min(rng.uniform(.2, .32), Wu / 2 - y)
        B.plank(wd, (-Lu / 2 - .03, y + w / 2, zf + .19), (Lu / 2 + .03, y + w / 2, zf + .19), w - .012, .05, (0, 0, 1), rng, SP, tint(rng, .7, .95), splits=1)
        y += w
    for sx in (-1, 1):                                                                       # corner brackets grown to shape
        for sy in (-1, 1):
            a, b = np.array([sx * (L / 2 + .06), sy * (W / 2 + .06), zf - 1.05]), np.array([sx * (Lu / 2 - .12), sy * (Wu / 2 - .12), zf - .02])
            t = np.linspace(0, 1, 14)[:, None]
            st.tube(wd, LB, a + (b - a) * t + np.array([0, 0, -.16]) * np.sin(np.pi * t), np.linspace(.075, .09, 14), 12, tint(rng, .7, .9), wob=.10)
    # gallery: sill, posts, a parapet of staves, open above on the front and the stair side; closed on the others
    hx, hy = Lu / 2 - .03, Wu / 2 - .03
    cs = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    for i, side in enumerate(("-y", "+x", "+y", "-x")):
        a, b = np.array(cs[i]), np.array(cs[(i + 1) % 4])
        p = Path([a, b])
        open_ = side in ("-y", "+x")
        ops = []
        if side == "-y":
            ops = [(ud + hx, .92, zu, zu + 1.0)]
        H.board_wall(wd, rng, p, zu - .02, (lambda s: zu + .98) if open_ else (lambda s: He - .02), ops, "stave", w=(.20, .32), t=.045, sill=(.17, .18), plate=.13 if open_ else .16, zp=zu + 1.09 if open_ else None)
        n = 4 if side[1] == "y" else 3
        for k in range(1, n):
            s = p.L * k / n
            if side == "-y" and abs(s - ud - hx) < .5:
                s = ud + hx + (.55 if s > ud + hx else -.55)
            q = a + (b - a) * s / p.L
            if open_:
                B.log(wd, (*q, zu), (*q, He + .0), .15, .15, rng, up=(0, 1, 0), checks=3, col=tint(rng, .75, 1), ends=(False, False), p=2.4, neck=[(1.35, .05, .80), (1.55, .05, .80)])
        if side == "-y":
            q = a + (b - a) * (ud + hx - .52) / p.L
            B.log(wd, (*q, zu), (*q, He), .15, .15, rng, up=(0, 1, 0), checks=3, col=tint(rng, .75, 1), ends=(False, False))
        d = np.append((b - a) / p.L, 0)
        B.beam(wd, np.array([*a, He - .16]) - d * (.16 if side[1] == "y" else .0), np.array([*b, He - .16]) + d * (.16 if side[1] == "y" else 0), .16, .19, rng, col=tint(rng, .75, .95), checks=4)
    for c in cs:
        B.log(wd, (*c, zu - .05), (*c, He - .14), .21, .21, rng, up=(0, 1, 0), checks=5, col=tint(rng, .75, 1), ends=(False, False), p=2.2)
    for sx in (-1, 1):                                                                       # gables
        q = Path([(sx * hx, -hy), (sx * hx, hy)] if sx > 0 else [(-hx, hy), (-hx, -hy)])
        gt = gable_top(rf, sx * hx)
        H.board_wall(wd, rng, q, He - .11, lambda s, gt=gt: gt(s - hy), [(hy, .44, He + .72, He + 1.10)], "batten", sill=(0, 0), plate=0, w=(.18, .28))
        H.light(wd, R.At((sx * (hx + .02), 0, He + .76), (sx, 0, 0)), .32, .30, rng, "none")
    H.roof_wood(wd, rng, rf, purlins=3)
    H.barge(wd, rng, rf, w=.26, top=.14, cross=.44, lift=.08)
    H.shake_roof(r, rng, rf, L=.50, expo=.172, t=.018, age=.58, seed=14, moss=.6)
    H.steps(wd, rng, R.At((L / 2 + .55, 0, 0) if False else (L / 2 + .10, 0, 0), (1, 0, 0)), z0, w=.95, n=2, run=.30)
    # ladder-stair to the gallery
    a, b = np.array([ud, -Wu / 2 - 1.32, 0.0]), np.array([ud, -Wu / 2 - .04, zu + .06])
    d = b - a
    for s in (-1, 1):
        B.plank(wd, a + [s * .36, 0, -.05], b + [s * .36, 0, .10], .20, .06, (s, 0, 0), rng, LB, tint(rng, .75, .95), splits=2)
    n = 10
    for i in range(n):
        q = a + d * (i + .7) / n
        B.plank(wd, q + [-.40, 0, 0], q + [.40, 0, 0], .17, .042, (0, 0, 1), rng, SP, tint(rng, .85, 1), splits=1)
    BT.R.tub(wd, R.At((L / 2 + .75, 1.35, 0), (1, 0, 0)), rng, r=.27, h=.64)
    B.log(wd, (L / 2 + 2.1, -1.55, -.02), (L / 2 + 2.1, -1.55, .42), .46, .43, rng, up=(0, 1, 0), checks=5, p=2, nc=30, endcol=1.0)
    rf.floor = zu
    sh = rf.shelter(1.0)

    def shelter(P):
        low = P[:, 2] < zf + .1
        d = np.clip(1 - (zf - P[:, 2]) / 1.3, 0, 1)
        inn = (np.abs(P[:, 0]) < Lu / 2 - .15) & (np.abs(P[:, 1]) < Wu / 2 - .15)
        return np.where(low, np.where(inn, .35 + .6 * d, .1), np.where(inn, .85, sh(P)))
    wd.paint(B.weather(shelter, base=z0 - .3), B.WOOD)
    g.join(wd).join(r)
    BT._threshold(g, rng, np.array([L / 2 + .75, 0]), np.array([1.0, 0]), .9, 2, seed=15)
    rr_ = box(L + .5, W + .5)
    yard(g, rng, rr_, [rr_.near((L / 2, 0))], .9, .17)
    finish(g, name, "+x", door=(L / 2 + .1, 0, z0), ridge=7.62)


def tall_b(name="tall_b"):
    """Narrow house of two storeys, board and batten in two tiers with a drip board between, turf roof."""
    rng = rng_(name)
    L, W, z0 = 6.2, 4.6, .50
    z1, He = z0 + 2.42, z0 + 4.72
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(L, W, He + .06, 6.66, oe=.46, og=.44, sag=.06, seed=15)
    sill_stones(g, rng, box(L + .08, W + .08), z0, seed=16, out=.08)
    dw, dh = .86, 1.74
    lit = [("-y", x, .58, zz + 1.00, zz + 1.44) for x in (-1.5, 1.5) for zz in (z0, z1)]
    up = [("+x", -.9, .52, z1 + .88, z1 + 1.32), ("+x", .9, .52, z1 + .88, z1 + 1.32), ("+x", 0, .46, He + .42, He + .82)]
    walls4(wd, rng, rf, L, W, z0, z1, [("+x", 0, dw + .30, z0, z0 + dh + .24)] + [o for o in lit if o[3] < z1], "batten", gab=False, w=(.17, .27), posts=False, plate=.16)
    walls4(wd, rng, rf, L, W, z1 + .08, He, up + [o for o in lit if o[3] > z1], "batten", gab=True, w=(.17, .27), posts=False, sill=(.18, .18))
    for sx in (-1, 1):
        for sy in (-1, 1):
            B.log(wd, (sx * L / 2, sy * W / 2, z0 - .02), (sx * L / 2, sy * W / 2, He - .13), .25, .25, rng, up=(0, 1, 0), p=2.4, checks=6, col=tint(rng, .7, .95), ends=(False, False))
    for a, b, o in (((-L / 2, -W / 2), (L / 2, -W / 2), (0, -1)), ((L / 2, W / 2), (-L / 2, W / 2), (0, 1)), ((L / 2, -W / 2), (L / 2, W / 2), (1, 0)), ((-L / 2, W / 2), (-L / 2, -W / 2), (-1, 0))):
        a, b, o = np.array([*a, z1 + .09]), np.array([*b, z1 + .09]), np.array([*o, 0.0])
        d = norm(b - a)
        B.plank(wd, a + o * .15 - d * .2, b + o * .15 + d * .2, .19, .036, norm(o * .62 + Z3), rng, SP, tint(rng, .85, 1), splits=2)
    own = H.M_.fork(rng)
    for a, b, o in (((-L / 2, -W / 2), (L / 2, -W / 2), (0, -1)), ((L / 2, W / 2), (-L / 2, W / 2), (0, 1)), ((L / 2, -W / 2), (L / 2, W / 2), (1, 0)), ((-L / 2, W / 2), (-L / 2, -W / 2), (-1, 0))):
        a, b, o = np.array([*a, z1 + .005]), np.array([*b, z1 + .005]), np.array([*o, 0.0])       # the storey beam the drip board lies on: it fills the height between the two tiers of boards
        d = norm(b - a)
        B.beam(wd, a + o * .055 - d * .10, b + o * .055 + d * .10, .15, .21, own, col=tint(own, .7, .92), checks=4)
        for q in np.arange(.55, L if o[1] else W, 1.15):
            B.trenail(wd, a + d * q + o * .13 + Z3 * .02, o, own, .014, .016)
    x = L / 2 + .04
    H.door(wd, R.At((x, 0, z0), (1, 0, 0)), dw, dh, rng, ajar=1.2, hinge=-1)
    H.homely(wd, rng, R.At((x, 0, z0), (1, 0, 0)), -.02)
    for y, s in ((-.9, "open"), (.9, "ajar")):
        H.light(wd, R.At((x + .01, y, z1 + .93), (1, 0, 0)), .38, .34, rng, s)
    H.light(wd, R.At((x + .01, 0, He + .46), (1, 0, 0)), .32, .32, rng, "none")
    for q in (-1.5, 1.5):
        for zz in (z0, z1):
            H.light(wd, R.At((q, -W / 2 - .05, zz + 1.05), (0, -1, 0)), .44, .34, rng, "half" if q > 0 else "ajar")
    H.roof_wood(wd, rng, rf, purlins=2)
    H.floor(wd, -L / 2, L / 2, -W / 2, W / 2, z0 - .02, rng)
    yy = -W / 2
    while yy < W / 2 - .05:
        w = min(rng.uniform(.22, .34), W / 2 - yy)
        B.plank(wd, (-L / 2, yy + w / 2, z1 + .06), (L / 2, yy + w / 2, z1 + .06), w - .01, .045, (0, 0, 1), rng, SP, np.array([.86, .82, .76]) * tint(rng, .8, 1.2), splits=1, ds=.3, ends=(False, False))
        yy += w
    for q in np.linspace(-L / 2 + .5, L / 2 - .5, 6):
        B.beam(wd, (q, -W / 2, z1 - .06), (q, W / 2, z1 - .06), .14, .18, rng, col=(.84, .80, .74), checks=2, ds=.16, ends=(False, False))
    H.hearth(wd, rng, (-1.2, .3), .6, .45, z0 - .02)
    H.barge(wd, rng, rf, w=.25, top=.20, cross=.42, lift=.05)
    H.turf_roof(r, rng, rf, thick=.17, seed=17, budget=.36e6)
    H.ladder(wd, rng, (L / 2 + .92, W / 2 - .62, 0), (L / 2 + .24, W / 2 - .66, He + .55), .46)
    H.woodpile(wd, rng, R.At((-L / 2 + 1.5, -W / 2 - .62, 0), (0, -1, 0)), 2.4, 1.25, .46)
    BT.R.tub(wd, R.At((L / 2 + .60, -1.25, 0), (1, 0, 0)), rng, r=.28, h=.66)
    sh = rf.shelter(1.2)
    wd.paint(B.weather(lambda P: np.maximum(sh(P), np.clip(1 - (z1 + .04 - P[:, 2]) / .35, 0, 1) * (P[:, 2] < z1 + .05) * .8), base=z0 - .1), B.WOOD)
    g.join(wd).join(r)
    BT._threshold(g, rng, np.array([L / 2 + .16, 0]), np.array([1.0, 0]), .66, 2, seed=18)
    step(g, rng, np.array([L / 2 + .16, 0]), np.array([1.0, 0]), z0)
    rr_ = box(L + .5, W + .5)
    yard(g, rng, rr_, [rr_.near((L / 2, 0))])
    finish(g, name, "+x", smoke=(-1.2, 0, 6.9), door=(L / 2 + .08, 0, z0), ridge=6.8, hearth=(-1.2, .3, z0))


def shed_b(name="shed_b"):
    """Small lafted store on stacked stones, shake roof, a loose step."""
    rng = rng_(name)
    L, W, z0, He = 3.4, 3.0, .75, 2.60
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(L, W, He + .08, 3.86, oe=.42, og=.36, sag=.03, seed=19)
    H.corner_stones(g, rng, L - .1, W - .1, z0, s=.62)
    dw, dh = .74, 1.36
    H.log_house(wd, rng, L, W, z0, He, rf, h=.225, w=.18, proj=.23, ops=[("+x", 0, dw + .28, z0 + .15, z0 + dh + .24)], clipz=.055)
    H.door(wd, R.At((L / 2 + .07, 0, z0 + .16), (1, 0, 0)), dw, dh - .16, rng, ajar=1.12, hinge=-1, jamb=.14)
    y = -W / 2 + .05
    while y < W / 2 - .1:
        w = min(rng.uniform(.24, .34), W / 2 - y)
        B.plank(wd, (-L / 2, y + w / 2, z0 + .16), (L / 2, y + w / 2, z0 + .16), w - .01, .05, (0, 0, 1), rng, SP, np.array([.95, .92, .86]) * tint(rng, .8, 1.1), splits=1, ds=.3)
        y += w
    H.hung_fish(wd, rng, R.At((-.6, .5, 0), (1, 0, 0)), 1.7, 2.35)
    H.hung_fish(wd, rng, R.At((.0, -.4, 0), (1, 0, 0)), 1.5, 2.4)
    H.roof_wood(wd, rng, rf, purlins=1, pr=.075, fine=1.0)
    H.barge(wd, rng, rf, w=.22, top=.13, cross=.34, lift=.05)
    H.shake_roof(r, rng, rf, w=(.075, .185), L=.47, expo=.16, t=.017, age=.60, seed=20, moss=.7)
    R.slab(g, (L / 2 + .66, .0), .86, .62, .30, rng, .13, np.pi / 2, tilt=.01)
    R.slab(g, (L / 2 + 1.22, .06), .72, .50, .18, rng, .03, np.pi / 2 + .2, tilt=.015)
    BT.R.tub(wd, R.At((L / 2 + .55, 1.35, 0), (1, 0, 0)), rng, r=.26, h=.62)
    wd.paint(B.weather(rf.shelter(1.0), base=z0 - .3), B.WOOD)
    g.join(wd).join(r)
    H.mud(g, rng, (L / 2 + .95, 0), .85, seed=21)
    rr_ = box(L + .3, W + .3)
    T.foot(g, rng, rr_.p, rr_.nn, dens(.3), .12, avoid=lambda q: (q[:, 0] > L / 2) & (np.abs(q[:, 1]) < .7), nettles=.05)
    finish(g, name, "+x", door=(L / 2 + .08, 0, z0 + .16), ridge=3.95)


def shed_a(name="shed_a"):
    """Boathouse: dry stone walls on three sides, turf roof on driftwood, a gable of boards with a wide double door, a boat keel-up beside it."""
    rng = rng_(name)
    hl, hw, He, zr = 4.25, 2.30, 1.50, 2.94
    Tw = .80
    g, r, wd = Geo(), Geo(), Geo()
    cl = Path(st.rounded([(hl, hw + Tw / 2), (-hl, hw + Tw / 2), (-hl, -hw - Tw / 2), (hl, -hw - Tw / 2)], [0, .7, .7, 0], False, 12))
    rf = Roof(2 * hl + .2, 2 * (hw + Tw * .6), He + .10, zr, oe=.22, og=.36, og0=.24, sag=.08, seed=21)
    f = lambda p: np.where(p[:, 0] < -hl + .35, np.maximum(He, rf.z(p[:, 0], np.abs(p[:, 1])) - .10), He)  # noqa: E731
    Hs = BT.outline(cl, f, 9, .025)
    big = lambda z: (.44, .28) if z < .4 else (.31, .20)  # noqa: E731
    ob, oi = [], []                                                                          # the two wall ends: long and short stones by turns
    for sy, at_ in ((1, lambda l: (0.0, l)), (-1, lambda l: (cl.L - l, cl.L))):
        for q, face in ((ob, 1), (oi, -1)):
            c = (hl, sy * (hw + (Tw if face > 0 else 0)))
            for l, d, za, zb in X.quoins(g, np.array(c), np.array([-1.0, 0]), np.array([0, -sy * face * 1.0]), -.10, He, rng, X.ROCK, batter=.02, long=(.42, .60), short=(.24, .34), h=(.17, .28), first=(face + 1) // 2, maxv=.44):
                q.append((*at_(l), za, zb))
    BT.stone_ring(g, rng, cl, Hs, batter=.04, off=Tw / 2, size=big, big=.18, obst=ob)
    BT.stone_ring(g, rng, cl, Hs, batter=.03, off=Tw / 2 - .02, sign=-1, size=big, big=.14, tries=90, boost=2, obst=oi)
    H.footing(g, rng, cl, Tw / 2)
    H.roof_wood(wd, rng, rf, purlins=2, pr=.075)
    for sg in (-1, 1):
        B.beam(wd, (-hl, sg * (hw + .22), He + .03), (hl + .2, sg * (hw + .22), He + .03), .22, .13, rng, col=tint(rng, .6, .85), checks=3)
    H.turf_roof(r, rng, rf, thick=.19, seed=22, budget=.40e6, L=1.1)
    H.barge(wd, rng, rf, w=.23, top=.20, cross=.0, ends=(False, True))
    z0, dw, dh = .12, 2.50, 1.66
    S = hw + .38
    p = Path([(hl, -S), (hl, S)])
    gt = gable_top(rf, hl)
    H.board_wall(wd, rng, p, z0, lambda s: gt(s - S), [(S, dw + .34, z0, z0 + dh + .22)], "batten", w=(.18, .30), plate=0, sill=(.18, .18))
    for s in (-1, 1):
        H.door(wd, R.At((hl + .03, s * dw / 4, z0), (1, 0, 0)), dw / 2 - .01, dh, rng, ajar=1.15 if s > 0 else .12, hinge=-s, jamb=.001, lintel=-.6, sill=False, inward=False)
        B.beam(wd, (hl + .03, s * (dw / 2 + .08), z0 - .1), (hl + .03, s * (dw / 2 + .08), z0 + dh + .05), .16, .20, rng, up=(1, 0, 0), col=tint(rng, .7, .9), checks=3, ds=.05)
    B.beam(wd, (hl + .05, -dw / 2 - .45, z0 + dh + .13), (hl + .05, dw / 2 + .45, z0 + dh + .13), .21, .21, rng, col=tint(rng, .75, .95), checks=4)
    H.floor(wd, -hl, hl, -hw, hw, .03, rng, mat="ShingleShell", col=.6)
    for x in np.arange(-hl + .8, hl + 2.6, .95):
        st.pole(wd, "Driftwood", (x, -.85, .03), (x + rng.normal(0, .05), .85, .03), .06, rng, sides=10, wob=.14, col=tint(rng, .6, .9))
    for k in range(4):                                                                       # spars leaning at the corner
        st.pole(wd, LB, (hl + .45 + .1 * k, hw + .15 + .12 * k, 0), (hl + .18, hw - .1 + .1 * k, 2.55 + .12 * k), .028, rng, sides=9, col=tint(rng, .75, 1))
    H.coil(wd, (hl + .75, -hw - .25, .0), rng)
    q = norm(np.array([1, .22, 0]))                                                          # a faering, keel up on two poles
    n = np.array([-q[1], q[0], 0])
    boat = H.BO.get("faering")
    Bm = np.column_stack([q, -n, [0, 0, -1.0]])
    c = np.array([hl + 3.4, -3.35, 1.04])
    vb = np.concatenate([boat.merged(m)[0] for m in boat.p])
    g.join(boat.moved(Bm, c))
    for s in (-1.25, 1.25):
        k = np.abs(vb[:, 0] - s) < .12
        zg = 1.04 - float(vb[k, 2].max())
        st.pole(wd, LB, c * [1, 1, 0] + q * s - n * 1.0 + [0, 0, zg - .07], c * [1, 1, 0] + q * s + n * 1.0 + [0, 0, zg - .07], .070, rng, sides=12, wob=.12, col=tint(rng, .8, 1))
        for e in (-.80, .80):
            H.stack(g, rng, (c + q * s + n * e)[:2], 0.0, zg - .13, .34, down=0)
    wd.paint(B.weather(rf.shelter(.9), base=.0, green=1.0), (SP, LB, B.EG))
    g.join(wd).join(r)
    H.mud(g, rng, (hl + 1.5, .1), 1.6, .035, 23, mat="ST_Shingle", stretch=(1.1, .9), col=.9)
    for _ in range(120):
        X.loose(g, (hl + rng.uniform(.2, 3.4), rng.normal(0, .95)), rng.uniform(.035, .13), rng, z=.02, mix=BT.SHORE, sink=.2, kinds=(0, 2, 3), lod=3)
    s = np.linspace(0, cl.L, 400)
    p, _, o = cl.at(s)
    T.foot(g, rng, p + o * (Tw / 2), o, dens(1), .19, nettles=.15, avoid=lambda q: q[:, 0] > hl - .05)
    finish(g, name, "+x", door=(hl + .1, 0, z0), ridge=zr + .15)


# ---------------------------------------------------------------------------------------------------------------- on stilts
def stilt_a(name="stilt_a"):
    """Fishing hut on posts: tarred boards, turf roof, a deck with a pole rail, stockfish, a ladder."""
    rng = rng_(name)
    zf, PL, PW = 3.0, 8.0, 6.2
    g, r, wd = Geo(), Geo(), Geo()
    zd = H.stilts(wd, rng, PL, PW, zf, [-3.6, -1.2, 1.2, 3.6], [-2.8, 0.0, 2.8])
    L, W, xc = 5.2, 4.4, -1.2
    He = zd + 2.15
    rf = Roof(L, W, He + .06, 6.64, oe=.42, og=.40, sag=.05, x0=xc, seed=23)
    dw, dh, x1 = .86, 1.66, xc + L / 2
    ops = [("+x", -.4, dw + .30, zd, zd + dh + .24), ("+x", 1.12, .56, zd + .95, zd + 1.38), ("-y", xc + .8, .60, zd + .95, zd + 1.38)]
    walls4(wd, rng, rf, L, W, zd, He, ops, "batten", x0=xc, w=(.17, .27), sill=(.17, .16))
    H.door(wd, R.At((x1 + .03, -.4, zd), (1, 0, 0)), dw, dh, rng, ajar=1.2, hinge=-1)
    H.homely(wd, rng, R.At((x1, -.4, zd), (1, 0, 0)), .0, d=.95, fish=False)
    H.light(wd, R.At((x1 + .05, 1.12, zd + 1.0), (1, 0, 0)), .42, .33, rng, "open")
    H.light(wd, R.At((xc + .8, -W / 2 - .05, zd + 1.0), (0, -1, 0)), .46, .33, rng, "half")
    H.roof_wood(wd, rng, rf, purlins=2)
    H.barge(wd, rng, rf, w=.24, top=.18, cross=.40, lift=.05)
    H.turf_roof(r, rng, rf, thick=.16, seed=24, budget=.42e6)
    for y in (-.6, .7):
        H.hung_fish(wd, rng, R.At((xc - .6, y, 0), (0, 1, 0)), 3.2, zd + 2.05)
    e = PL / 2 - .06
    H.rail(wd, rng, [(x1 + .12, -PW / 2 + .1, zd), (e, -PW / 2 + .1, zd), (e, .95, zd)])
    H.rail(wd, rng, [(e, 2.05, zd), (e, PW / 2 - .1, zd), (x1 + .12, PW / 2 - .1, zd)])
    H.ladder(wd, rng, (PL / 2 + 1.05, 1.5, -.25), (PL / 2 + .02, 1.5, zd + 1.0), .5)
    BT.R.tub(wd, R.At((PL / 2 - .55, -PW / 2 + .62, zd), (1, 0, 0)), rng, r=.27, h=.64)
    H.coil(wd, (PL / 2 - .62, 2.45, zd + .01), rng)
    for x in (xc - 1.9, xc + .5):
        B.beam(wd, (x, W / 2 + .02, zd + 1.86), (x, PW / 2 - .05, zd + 1.86), .07, .08, rng, col=(.7, .66, .6), checks=1)
    H.hung_fish(wd, rng, R.At((xc - .7, W / 2 + .44, 0), (0, 1, 0)), 2.5, zd + 1.93)
    rf.floor = zd + .0
    sh = rf.shelter(1.1)
    under = lambda P: (P[:, 2] < zf + .10) & (np.abs(P[:, 0]) < PL / 2 - .1) & (np.abs(P[:, 1]) < PW / 2 - .1)  # noqa: E731
    wd.paint(B.weather(lambda P: np.where(P[:, 2] < zf + .10, np.where(under(P), .30 + .25 * smooth(P[:, 2], 1.5, 2.9), .05), sh(P)), base=-.3, green=1.0), B.WOOD)
    tide(wd)
    g.join(wd).join(r)
    finish(g, name, "+x", door=(x1 + .08, -.4, zd), ridge=6.8)


def tide(g):
    """Green slime and dark wet on the lowest metre of the posts."""
    def f(P, N):
        z = P[:, 2] + .25 * NZ(P, 1.4, 2)
        w = 1 - smooth(z, .15, .95)
        gr = smooth(z, .2, .7) * (1 - smooth(z, .8, 1.5))
        k = 1 - w[:, None] * np.array([.55, .52, .62])
        return k * (1 - gr[:, None] * np.array([.32, .10, .55]))
    g.paint(f, (LB, SP, B.EG))


def stilt_b(name="stilt_b"):
    """Lafted cabin on a braced platform, a roof of split planks held down by bars and stones, a stair from the gallery."""
    rng = rng_(name)
    zf, PL, PW = 2.2, 7.0, 5.6
    g, r, wd = Geo(), Geo(), Geo()
    zd = H.stilts(wd, rng, PL, PW, zf, [-3.1, 0.0, 3.1], [-2.5, 0.0, 2.5])
    L, W, xc = 4.8, 4.2, -.8
    He = zd + 2.10
    rf = Roof(L, W, He + .08, 6.16, oe=.42, og=.40, sag=.05, x0=xc, seed=25)
    dw, dh, x1 = .84, 1.60, xc + L / 2
    ops = [("+x", .3, dw + .28, zd, zd + dh + .24), ("+x", -1.3, .54, zd + .98, zd + 1.40), ("-y", xc, .58, zd + .98, zd + 1.40)]
    lh = lambda q, r_, o: H.log_house(q, r_, L, W, zd, He, rf, h=.235, w=.185, proj=.22, x0=xc, ops=o, clipz=.055)  # noqa: E731
    lh(wd, H.M_.fork(rng, lambda q: lh(q, rng, ops)), ops[:2] + [("-y", 0.0, .58, zd + .98, zd + 1.40)])       # openings are measured from the middle of the house, not from the world's zero
    H.door(wd, R.At((x1 + .075, .3, zd), (1, 0, 0)), dw, dh, rng, ajar=1.2, hinge=-1)
    H.homely(wd, rng, R.At((x1, .3, zd), (1, 0, 0)), .0, d=.9, w=1.4, fish=False)
    H.light(wd, R.At((x1 + .045, -1.3, zd + 1.03), (1, 0, 0)), .40, .32, rng, "ajar")
    H.light(wd, R.At((xc, -W / 2 - .045, zd + 1.03), (0, -1, 0)), .44, .32, rng, "open")
    H.roof_wood(wd, rng, rf, purlins=2)
    H.barge(wd, rng, rf, w=.22, top=.13, cross=.40, lift=.05)
    H.plank_roof(r, rng, rf)
    # weight poles with stones
    for sg in (-1, 1):
        for d in (.9, 2.0):
            a, b = rf.at(rf.x1 - .02, d, sg, .125), rf.at(rf.x2 + .02, d + rng.normal(0, .05), sg, .125)
            st.pole(r, LB, a, b, .04, rng, sides=10, col=tint(rng, .75, 1))
            dn, nn = rf.frame(np.array([xc]), sg)
            for x in np.arange(rf.x1 + .4, rf.x2 - .2, 1.05):
                p = rf.at(x + rng.normal(0, .15), d - .16, sg, .135)
                X.loose(r, p[:2], rng.uniform(.20, .30), rng, z=p[2] - .02, sink=.12, mix=BT.SHORE)
    r.paint(B.weather(lambda P: np.zeros(len(P)), base=-5, green=1.0, age=1.1), (SP, LB, B.EG))
    H.hung_fish(wd, rng, R.At((xc - .6, .5, 0), (0, 1, 0)), 2.6, zd + 2.0)
    # stair
    sx = PL / 2 - .02
    a = np.array([sx + 2.62, 0, -.10]); b = np.array([sx, 0, zd])
    for y in (1.27, 2.33):
        B.plank(wd, a + [0, y, 0], b + [0, y, .06], .24, .065, (0, np.sign(y - 1.8), 0), rng, LB, tint(rng, .75, 1), splits=2)
        for t in (.04, .52, .98):
            q = a + (b - a) * t + [0, y, 0]
            B.log(wd, q, q + [0, 0, .98], .075, .075, rng, up=(0, 1, 0), checks=2, col=tint(rng, .75, 1), nc=12, ends=(False, True))
        st.pole(wd, LB, a + (b - a) * -.03 + [0, y, .95], b + [.0, y, .95], .034, rng, sides=10, col=tint(rng, .8, 1))
    for i in range(9):
        q = a + (b - a) * (i + .6) / 9.4
        for k in (0, 1):
            B.plank(wd, q + [.07 - .14 * k, 1.27, .02], q + [.07 - .14 * k, 2.33, .02], .13, .045, (0, 0, 1), rng, SP, tint(rng, .85, 1), splits=1)
    H.rail(wd, rng, [(x1 + .35, -PW / 2 + .1, zd), (PL / 2 - .06, -PW / 2 + .1, zd), (PL / 2 - .06, 1.18, zd)], .95)
    H.woodpile(wd, rng, R.At((xc - .7, W / 2 + .42, zd), (0, 1, 0)), 2.5, .95, .42)
    H.coil(wd, (PL / 2 - .55, -PW / 2 + .6, zd + .01), rng)
    rf.floor = zd + .0
    sh = rf.shelter(1.0)
    under = lambda P: (np.abs(P[:, 0]) < PL / 2 - .1) & (np.abs(P[:, 1]) < PW / 2 - .1)  # noqa: E731
    wd.paint(B.weather(lambda P: np.where(P[:, 2] < zf + .10, np.where(under(P), .30 + .25 * smooth(P[:, 2], 1.0, 2.1), .05), sh(P)), base=-.3, green=1.0), B.WOOD)
    tide(wd)
    g.join(wd).join(r)
    finish(g, name, "+x", door=(x1 + .1, .3, zd), ridge=6.3)


# ---------------------------------------------------------------------------------------------------------------- halls and cages of the falconers
def _hood(g, rng, c, s=1.0, yaw=0.0):
    """A falcon's hood carved from one block on a short stem: round crown, two eye bosses, a beak opening, a tuft of cut laths."""
    c = np.asarray(c, float)
    M = st.rotz(yaw)
    st.tube(g, LB, np.array([c + [0, 0, -.35 * s], c + [0, 0, -.1 * s], c + [0, 0, .02 * s]]), np.array([.075, .070, .085]) * s, 14, tint(rng, .7, .9))
    u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 57), np.linspace(0, 1, 34), indexing="ij")
    ph = np.pi * (.06 + .90 * v)
    r = np.sin(ph) ** .85 * .185
    P = np.stack([np.cos(u) * r * 1.12, np.sin(u) * r, .17 + .17 * np.cos(np.pi - ph) * 1.05], -1)
    for sy in (-1, 1):
        d = np.linalg.norm(P - [.075, sy * .17, .19], axis=-1)
        P += np.array([.15, sy, .05]) * (.045 * np.exp(-(d / .062) ** 2) - .018 * np.exp(-((d - .085) / .016) ** 2))[..., None]
    d = np.hypot(P[..., 1] * 1.6, P[..., 2] - .11) + (P[..., 0] < 0) * 9
    P[..., 0] -= .10 * np.exp(-(d / .055) ** 4)
    P[..., 0] += .010 * np.exp(-((d - .075) / .012) ** 2)
    seam = np.exp(-(P[..., 1] / .008) ** 2) * (P[..., 2] > .2)
    P[..., 2] += seam * .010
    P = P * s @ M.T + c
    col = .92 - .5 * np.exp(-(d / .06) ** 4)
    tl = st.tile(LB)
    st.sheet(g, LB, P, np.stack([u * .17 * s / tl, (P[..., 2] - c[2]) / tl + .3], -1), col[..., None] * np.array([1, .95, .88]), out=P - c - [0, 0, .17 * s])
    for i in range(9):
        a = i / 9 * 6.283
        o = np.array([np.cos(a), np.sin(a), 0])
        q = c + [0, 0, .335 * s]
        B.plank(g, q + o * .012 * s, q + (o * rng.uniform(.05, .09) + [0, 0, rng.uniform(.17, .24)]) * s, .030 * s, .010 * s, o, rng, SP, tint(rng, .8, 1), splits=0, taper=(1, .5), nf=4, ds=.05)


def stickhall_a(name="stickhall_a"):
    """Turf hall of the falconers: sod walls on three sides, a deep porch behind posts on the fourth, where notched tally sticks hang in rows."""
    B.COARSE = 1.7
    rng = rng_(name)
    hl, cy, Hw, He, xp, depth = 15.0, 4.75, 2.45, 2.62, 10.0, 3.0
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(2 * hl, 2 * cy, He + .08, 6.70, oe=.46, og=.40, og0=.36, sag=.14, seed=31)
    pts = st.rounded([(-xp, cy), (-hl, cy), (-hl, -cy), (hl, -cy), (hl, cy), (xp, cy)], [0, 1.4, 1.4, 1.4, 1.4, 0], False, 14)
    path = Path(np.asarray(pts))
    H.sod_wall(g, rng, path, He + .10, foot=.45, seed=5, batter=.09, tufts=.40)
    lining(wd, np.random.default_rng(72), path, rf)
    for s in (0, -1):
        pass
    hs = [H.hole(-3.0)]
    H.roof_wood(wd, rng, rf, purlins=4, boards=(.20, .32), pr=.10, holes=hs)
    H.turf_roof(r, rng, rf, thick=.22, seed=33, budget=.32e6, L=1.25, tall=1.1, holes=hs)
    H.louvre(r, rng, rf, -3.0, h=.42, lift=.15)
    yb, z0 = cy - depth, .12
    dx, dw, dh = 6.6, 1.10, 1.92
    xe = xp - .45
    # the set-back wall, its two returns
    p = Path([(xe, yb), (-xe, yb)])
    H.board_wall(wd, rng, p, z0, lambda s: float(rf.z(0., yb)) - .06, [(xe - dx, dw + .32, z0, z0 + dh + .24), (xe - 8.6, .60, z0 + 1.2, z0 + 1.66)], "stave", w=(.25, .38), t=.055, zp=He - .1)
    for sx in (-1, 1):
        q = Path([(sx * xe, cy - .25), (sx * xe, yb)] if sx > 0 else [(-xe, yb), (-xe, cy - .25)])
        f = (lambda s: float(rf.z(0., cy - .25 - s)) - .06) if sx > 0 else (lambda s: float(rf.z(0., yb + s)) - .06)
        H.board_wall(wd, rng, q, z0, f, (), "stave", w=(.22, .34), t=.05, plate=0)
        B.log(wd, (sx * (xp - .28), cy + .02, .0), (sx * (xp - .28), cy + .02, He), .34, .34, rng, up=(0, 1, 0), p=2.1, checks=5, col=tint(rng, .75, .95), ends=(False, False), nc=26)
    H.door(wd, R.At((dx, yb + .04, z0), (0, 1, 0)), dw, dh, rng, ajar=1.25, hinge=1, jamb=.18)
    H.homely(wd, rng, R.At((dx, yb, z0), (0, 1, 0)), -.02, d=1.3, side=-1)
    H.light(wd, R.At((8.6, yb + .05, z0 + 1.25), (0, 1, 0)), .46, .36, rng, "half")
    for i in range(7):
        x = -8.4 + i * 2.8
        R.slab(g, (x, cy), .56, .52, .22, rng, .02, rng.random() * 6, tilt=.01); H.root(g, rng, (x, cy), .55)
        B.log(wd, (x, cy, .12), (x, cy, He - .10), .27, .27, rng, up=(0, 1, 0), p=2.1, checks=6, col=tint(rng, .78, 1.0), ends=(False, False), nc=26, taper=.08)
        for s in (-1, 1):
            a, b = np.array([x + s * .03, cy, He - 1.03]), np.array([x + s * .99, cy, He + .0])
            t = np.linspace(0, 1, 9)[:, None]
            B.beam(wd, a, b, .12, .15, rng, up=(0, 1, 0), col=tint(rng, .7, .95), checks=2, ds=.08)
        B.beam(wd, (x, yb, He + .02), (x, cy + .30, He + .02), .17, .20, rng, col=tint(rng, .6, .85), checks=3)
    for a, b in ((-xp, -2.8), (-2.8, 2.8), (2.8, xp)):
        B.beam(wd, (a, cy, He + .02), (b, cy, He + .02), .22, .24, rng, col=tint(rng, .75, .95), checks=5)
    # gables
    for sx in (-1, 1):
        xg = sx * (hl - .10)
        q = Path([(xg, -cy), (xg, cy)] if sx > 0 else [(xg, cy), (xg, -cy)])
        gt = gable_top(rf, xg)
        H.board_wall(wd, rng, q, Hw - .10, lambda s, gt=gt: gt(s - cy), [(cy, .60, He + 1.35, He + 1.83)], "stave", w=(.24, .38), t=.055, sill=(.18, .2), plate=0)
        H.light(wd, R.At((xg + sx * .03, 0, He + 1.40), (sx, 0, 0)), .46, .38, rng, "none")
        _hood(wd, rng, (sx * (hl + .30), 0, float(rf.ridge(np.array(xg))) + .48), 1.25, 0 if sx > 0 else np.pi)
    H.barge(wd, rng, rf, w=.32, t=.055, top=.26, cross=.0)
    # the stick wall
    ys, x0, x1 = yb + .10, -xe + .5, dx - 1.0
    k = Geo()
    zs = (z0 + .80, z0 + 1.32, z0 + 1.84, z0 + 2.36)
    for x in np.arange(x0 + .15, x1, 1.62):
        B.beam(k, (x, ys, z0 + .3), (x, ys, z0 + 2.5), .09, .06, rng, up=(0, 1, 0), col=tint(rng, .75, .95), checks=1)
    for z in zs:
        B.beam(k, (x0, ys + .06, z), ((x0 + x1) / 2 + .02, ys + .06, z), .055, .065, rng, col=tint(rng, .8, 1), checks=1)
        B.beam(k, ((x0 + x1) / 2 - .02, ys + .06, z), (x1, ys + .06, z), .055, .065, rng, col=tint(rng, .8, 1), checks=1)
        x = x0 + .06
        while x < x1 - .05:
            ln, tl = rng.uniform(.28, .46), rng.normal(0, .035)
            a = np.array([x, ys + .105, z - .015])
            fresh = rng.random() < .45
            w = rng.uniform(.018, .030)
            B.plank(k, a, a + [tl, .012, -ln], w, w * .75, (0, 1, 0), rng, SP, np.array([1, .90, .70]) * rng.uniform(.85, 1) if fresh else tint(rng, .72, 1.0), splits=0, nf=3, ds=.09, wane=.002)
            for j in range(rng.integers(2, 6)):                                              # the notches: dark cuts across the face
                q = a + np.array([tl, .012, -ln]) * (.25 + .11 * j)
                st.tube(k, "TarredPine", np.array([q + [-w * .46, w * .39, 0], q + [w * .46, w * .39, .003]]), np.array([.0022, .0022]), 4, .5)
            if rng.random() < .10:
                st.rope(k, st.catenary(a + [0, .015, 0], a + [rng.uniform(.1, .5), .02, 0], rng.uniform(.10, .30), 10), .007, "HempRope", 5, (.75, .66, .52))
            x += rng.uniform(.045, .085)
    k.paint(lambda P, N: np.clip(np.array([1.12, 1.02, .86]) * (.90 + .14 * NZ(P.astype(float), 1.1, 3))[:, None], 0, 1), B.WOOD)
    g.join(k)                                                                                # handled daily: polished brown, not tarred
    # the back: a lean-to against the sods, wood under it, a ladder up to the smoke hole, a patch of driftwood where the sods slipped
    xa, xb_, yb2 = 1.2, 6.6, -cy - 2.15
    k = Geo()
    H.pent_roof(k, rng, -xb_ - .25, -xa + .25, cy + .02, 2.30, cy + 2.45, 1.74, w=(.11, .25), L=.56, expo=.22, t=.022, age=.60, seed=39, moss=.7, nu=4)
    r.join(k.moved(st.rotz(np.pi), (0, 0, 0)))
    for x in (xa, (xa + xb_) / 2, xb_):
        R.slab(g, (x, yb2), .46, .42, .20, rng, .02, rng.random() * 6, tilt=.01)
        B.log(wd, (x, yb2, .12), (x, yb2, 1.70), .16, .16, rng, up=(0, 1, 0), checks=4, col=tint(rng, .75, 1), ends=(False, False))
        B.beam(wd, (x, -cy + .1, 2.16), (x, yb2 - .2, 1.68), .11, .12, rng, col=tint(rng, .65, .9), checks=2)
    B.beam(wd, (xa - .3, yb2, 1.76), (xb_ + .3, yb2, 1.76), .15, .14, rng, col=tint(rng, .7, .95), checks=4)
    H.woodpile(wd, rng, R.At((2.6, -cy - .62, 0), (0, -1, 0)), 2.7, 1.35, .48)
    B.log(wd, (5.4, -cy - 1.1, -.02), (5.4, -cy - 1.1, .48), .5, .46, rng, up=(0, 1, 0), checks=5, p=2, nc=30, endcol=1.0)
    BT.R.tub(wd, R.At((6.2, -cy - .75, 0), (0, -1, 0)), rng, r=.28, h=.66)
    p0, p1 = rf.at(np.array(-3.9), 5.0, -1, .30), rf.at(np.array(-3.9), .75, -1, .33)
    H.ladder(wd, rng, p0, p1, .46)
    H.ladder(wd, rng, (-4.75, -cy - 1.05, -.05), (-4.75, -cy - .42, 3.1), .46)
    for i in range(4):
        st.pole(wd, "Driftwood", (-9.6 + .42 * i, -cy - .75 - rng.random() * .2, -.1), (-9.7 + .40 * i, -cy + .02, 1.9 + rng.random() * .5), .055, rng, sides=12, wob=.12, col=tint(rng, .75, 1))
    # floor of the porch: flags along the front, trodden earth behind
    X_, Y_ = np.meshgrid(np.linspace(-xp + .3, xp - .3, 140), np.linspace(yb - .1, cy + .9, 34), indexing="ij")
    edge = smooth(Y_, cy + .2, cy + .9)
    st.sheet(g, "TB_Trodden", np.stack([X_, Y_, .075 - .10 * edge + .014 * NZ(np.stack([X_, Y_], -1), 3, 3)], -1), np.stack([X_, Y_], -1) / st.tile("TB_Trodden"), .85)
    for i in range(30):
        R.slab(g, (-xp + .75 + i * .64 + rng.normal(0, .04), cy + .42 + rng.normal(0, .04)), rng.uniform(.56, .72), rng.uniform(.48, .62), .16, rng, .0, rng.normal(0, .2), tilt=.012)
    for i in range(4):
        for j in range(2):
            R.slab(g, (dx - .35 + j * .70 + rng.normal(0, .03), yb + .50 + i * .60), rng.uniform(.6, .74), rng.uniform(.5, .6), .14, rng, .04, rng.normal(0, .15), tilt=.01)
    B.plank(wd, (-8.0, yb + .62, z0 + .44), (-4.6, yb + .62, z0 + .44), .36, .06, (0, 0, 1), rng, SP, tint(rng, .85, 1), splits=2)
    for x in (-7.6, -5.0):
        B.log(wd, (x, yb + .62, .05), (x, yb + .62, z0 + .41), .28, .28, rng, up=(0, 1, 0), checks=3, col=tint(rng, .7, .9), ends=(False, False))
    H.floor(wd, -hl + 1, hl - 1, -cy + .9, yb, .10, rng)
    H.hearth(wd, rng, (3.4, -1.4), 1.7, .5, .10)
    for x in np.arange(-hl + 2.6, hl - 2, 2.8):
        for yy in (-2.0, yb - .55):
            B.log(wd, (x, yy, 0), (x, yy, float(rf.z(np.array(x), yy)) - .26), .25, .25, rng, up=(0, 1, 0), checks=3, col=(.84, .80, .74), ends=(False, False), ds=.16)
    rf.floor = None
    sh = rf.shelter(1.2)

    def shelter(P):
        inp = (np.abs(P[:, 0]) < xp) & (P[:, 1] > yb - .1) & (P[:, 1] < cy - .14) & (P[:, 2] < 4.6)
        return np.where(inp, np.maximum(sh(P) * .8, .32 + .24 * smooth(P[:, 2], .3, 2.4)), sh(P))
    wd.paint(B.weather(north=(-.35, -1), rain=(.4, 1), shelter=shelter, base=.0, green=.7), B.WOOD)
    g.join(wd).join(r)
    s = np.linspace(0, path.L, 900)
    pp, _, o = path.at(s)
    T.foot(g, rng, pp, o, dens(.6), .20, nettles=.06, avoid=lambda q: (np.abs(q[:, 0]) < xp + .1) & (q[:, 1] > 0))
    H.mud(g, rng, (dx, cy + 1.0), .9, seed=35)
    finish(g, name, "+y", smoke=(-3.0, 0, 7.31), door=(dx, cy + .3, 0), ridge=7.02, hearth=(3.4, -1.4, .1))


def _reroof(g, rng, rf):
    H.roof_wood(g, rng, rf, purlins=1, pr=.06, fine=1.0)
    H.plank_roof(g, rng, rf, w=(.16, .27))


def mew_a(name="mew_a"):
    """Cage for hawks: a post frame, split laths tied on with rope, a plank roof, a perch, a small hood over the door."""
    rng = rng_(name)
    h, Hw = 2.0, 2.42
    g, wd = Geo(), Geo()
    rails = (.32, 1.28, 2.24)
    for x in (-h, 0, h):
        for y in (-h, 0, h):
            if x or y:
                R.slab(g, (x, y), .46, .42, .20, rng, .03, rng.random() * 6, tilt=.01); H.root(g, rng, (x, y), .46)
                B.log(wd, (x, y, .14), (x, y, Hw), .165, .165, rng, LB, up=(0, 1, 0), p=2.6, checks=4, col=tint(rng, .75, 1), ends=(False, False), wob=.05)
    C = [(-h, -h), (h, -h), (h, h), (-h, h)]
    dy, dw = .6, .88
    rr = .048
    for i in range(4):
        a, b = np.array(C[i], float), np.array(C[(i + 1) % 4], float)
        d = (b - a) / np.linalg.norm(b - a)
        o = np.array([d[1], -d[0]])
        q = o * (.0825 + rr - .004)
        for z0_ in rails:
            z = z0_ + 2.1 * rr * (i % 2)                                                        # rails of two sides lie one on the other at the corner
            runs_ = [(0.0, 2 * h)] if i != 1 or z > 2 else [(0.0, h + dy - dw / 2 - .02), (h + dy + dw / 2 + .02, 2 * h)]
            for s0, s1 in runs_:
                e0, e1 = .17 + rng.uniform(0, .10) if s0 == 0 else 0, .17 + rng.uniform(0, .10) if s1 == 2 * h else 0
                B.log(wd, (*(a + d * (s0 - e0) + q), z), (*(a + d * (s1 + e1) + q), z + rng.normal(0, .006)), rr * 2, rr * 2, rng, LB, checks=2, col=tint(rng, .75, .95), nc=12, ds=.12, bow=.002, wob=.07)
            for s0 in (0.0, h) + ((2 * h,) if i % 2 else ()):
                H.square_lash(wd, rng, (*(a + d * s0), z), Z3, .0825, (*(a + d * s0 + q), z), (*d, 0), rr, 4, .011)
        sk = (lambda s: abs(s - h - dy) < dw / 2 + .12) if i == 1 else None
        H.slats(wd, rng, a + q, b + q, o, .10, Hw - .02, [z + 2.1 * rr * (i % 2) for z in rails], spacing=.150, w=(.055, .115), t=.024, skip=sk, rr=rr, lash_every=2)
        B.beam(wd, np.array([*(a - d * .2), Hw + .06]), np.array([*(b + d * .2), Hw + .06]), .15, .15, rng, col=tint(rng, .75, .95), checks=3)
    x = h + .10
    for s in (-1, 1):
        B.log(wd, (x, dy + s * (dw / 2 + .07), .06), (x, dy + s * (dw / 2 + .07), 2.02), .11, .11, rng, LB, up=(0, 1, 0), p=2.6, checks=3, col=tint(rng, .75, 1), ends=(False, False))
    B.beam(wd, (x, dy - dw / 2 - .24, 2.06), (x, dy + dw / 2 + .24, 2.06), .13, .12, rng, col=tint(rng, .75, .95), checks=2)
    # slatted leaf, a little open, on willow-withe hinges
    lf = Geo()
    for k in range(6):
        y = .05 + k * (dw - .10) / 5
        B.plank(lf, (0, y, .10), (0, y, 1.94), .085, .028, (1, 0, 0), rng, SP, tint(rng, .75, 1), splits=1, nf=4, jag=.01)
    for z in (.42, 1.62):
        B.plank(lf, (.034, .01, z), (.034, dw - .01, z), .11, .032, (1, 0, 0), rng, SP, tint(rng, .75, 1), splits=1, nf=4)
        for k in range(6):
            B.trenail(lf, (.052, .05 + k * (dw - .10) / 5, z), (1, 0, 0), rng, .008, .008)
        a = np.linspace(0, 6.283 * 3, 34)
        st.rope(lf, np.stack([.0 + np.cos(a) * .065, -.03 + np.sin(a) * .085, z + a * .0022 - .02], 1), .012, "HempRope", 6, (.70, .62, .5))
    B.plank(lf, (.034, .05, .50), (.034, dw - .05, 1.55), .09, .030, (1, 0, 0), rng, SP, tint(rng, .75, 1), splits=1, nf=4)
    B.trenail(lf, (.06, dw - .12, 1.05), (.2, 1, 0), rng, .016, .22)
    wd.join(lf.moved(st.rotz(-.42), (x + .08, dy - dw / 2, .05)))
    for s in (-1, 1):                                                                        # hood on brackets
        B.beam(wd, (h + .05, dy + s * .64, 2.31), (h + .86, dy + s * .64, 1.97), .075, .085, rng, col=tint(rng, .75, .95), checks=1)
        B.beam(wd, (h + .10, dy + s * .64, 1.62), (h + .58, dy + s * .64, 2.04), .06, .07, rng, up=(0, 1, 0), col=tint(rng, .75, .95), checks=1, ds=.08)
    q = Geo()
    hr = Roof(1.52, 1.64, 2.06, 2.42, oe=.05, og=0, sag=0)
    H.shake_roof(q, rng, hr, sides=(1,), ridge=None, w=(.08, .17), L=.38, expo=.145, t=.014, seed=36, moss=.6)
    q = q.moved(st.rotz(-np.pi / 2), (h - .02, dy, 0))
    rf = Roof(2 * h, 2 * h, Hw + .13, 2.87, oe=.26, og=.24, sag=.03, seed=37)
    B.log(wd, (-h + .02, -.25, 1.42), (h - .02, -.18, 1.46), .085, .085, rng, LB, checks=2, col=(.95, .90, .82), nc=12, ds=.12)
    H.wrap(wd, (-h + .3, -.245, 1.42), (1, 0, 0), .043, 9, rng)
    B.log(wd, (-.8, .9, -.05), (-.8, .9, .58), .28, .27, rng, LB, up=(0, 1, 0), checks=5, p=2, nc=26, endcol=1.0)
    B.log(wd, (.7, -1.0, -.05), (.7, -1.0, .84), .16, .16, rng, LB, up=(0, 1, 0), checks=4, p=2, nc=20, endcol=1.0)
    for i in range(28):                                                                      # moulted straw, droppings trodden into the floor
        a, p = rng.random() * 3.14, rng.uniform(-1.7, 1.7, 2)
        st.tube(g, "MudStraw", np.array([[*p, .03], [p[0] + np.cos(a) * .2, p[1] + np.sin(a) * .2, .035]]), np.array([.004, .003]), 4, 1.0)
    H.floor(wd, -h, h, -h, h, .025, rng, col=.75)
    rr = Geo()
    _reroof(rr, rng, rf)
    rr.paint(B.weather(lambda P: np.zeros(len(P)), base=-5, green=1.0), (SP, LB, B.EG))
    rf.floor = None
    sh = rf.shelter(.9)
    wd.paint(B.weather(lambda P: sh(P) * .8, base=-.05, green=1.0), B.WOOD)
    g.join(wd).join(rr).join(q)
    BT._threshold(g, rng, np.array([h + .2, dy]), np.array([1.0, 0]), .36, 1, seed=38)
    rr_ = box(2 * h + .1, 2 * h + .1)
    T.foot(g, rng, rr_.p, rr_.nn, dens(.9), .14, avoid=lambda q: (q[:, 0] > h) & (np.abs(q[:, 1] - dy) < .75), nettles=0)
    finish(g, name, "+x", door=(h + .3, dy, 0), ridge=2.98)


def long_beam(g, rng, a, b, w, h, col=(.72, .95), piece=7.0, **k):
    """A run of hewn timber in lengths joined with a scarf (seen as a slanting seam and two pegs)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a)
    n = max(1, int(round(L / piece)))
    d = (b - a) / L
    k.setdefault("ds", .14); k.setdefault("checks", 5); k.setdefault("p", 8.0)
    for i in range(n):
        B.beam(g, a + d * (L * i / n - (.02 if i else 0)), a + d * (L * (i + 1) / n + (.0 if i < n - 1 else 0)), w, h, rng, col=tint(rng, *col), **k)


def mew_b(name="mew_b"):
    """The great mew half built: a hewn post frame 24 x 16 x 12 m on pads, laths on the finished end, a post being raised with shear-legs, tackle
    and windlass, a scaffold of lashed poles, piles of timber."""
    B.COARSE = 1.5
    rng = rng_(name)
    hx, hy, Ht = 12.0, 8.0, 12.0
    g, wd, nw = Geo(), Geo(), Geo()                                                          # nw: freshly hewn wood, paler
    N = (.82, 1.0)
    fresh = lambda: np.array([1.0, .90, .74]) * rng.uniform(.80, 1.0)  # noqa: E731
    up_ = (8.0, -hy)
    posts = [(x, y) for x in (-12, -8, -4, 0, 4, 8, 12) for y in (-hy, hy)] + [(x, y) for x in (-hx, hx) for y in (-4, 0, 4)]
    for x, y in posts:
        R.slab(g, (x, y), .95, .90, .42, rng, .12, rng.random() * 6, tilt=.01); H.root(g, rng, (x, y), .9)
        for _ in range(3):
            a = rng.random() * 6.28
            X.loose(g, (x + np.cos(a) * .55, y + np.sin(a) * .55), rng.uniform(.2, .4), rng, z=-.04)
        if (x, y) == up_ or (x == hx and y == 0):
            continue
        B.beam(nw, (x, y, .32), (x, y, Ht), .38, .38, rng, up=(0, 1, 0), col=fresh(), checks=8, ds=.13, p=9, nc=28)
    pts = lambda y: [(-hx, y), (hx, y)]  # noqa: E731
    for a, b in ((pts(-hy)), (pts(hy)), ((-hx, -hy), (-hx, hy)), ((hx, -hy), (hx, hy))):
        long_beam(nw, rng, (*a, .50), (*b, .50), .34, .30, N)
    for z in (4.0, 8.0, Ht - .2):
        long_beam(nw, rng, (-hx, hy, z), (hx, hy, z), .28, .28, N, 8)
        long_beam(nw, rng, (-hx, -hy, z), (hx if z < 5 else 4.25, -hy, z), .28, .28, N, 8)
        long_beam(nw, rng, (-hx, -hy, z), (-hx, hy, z), .28, .28, N, 8)
        if z != 8.0:
            long_beam(nw, rng, (hx, -hy, z), (hx, hy, z), .28, .28, N, 8)
        for x, y in posts:                                                                   # through-tenons with a wedge
            if abs(y) == hy and x < 5:
                s = np.sign(y)
                B.beam(nw, (x, y + s * .16, z), (x, y + s * .34, z), .10, .17, rng, col=fresh(), checks=0, ds=.06)
                B.beam(nw, (x - .11, y + s * .26, z), (x + .11, y + s * .26, z + .015), .045, .06, rng, col=fresh(), checks=0, ds=.06)
    for x in (-12, -8, -4, 0):
        long_beam(nw, rng, (x, -hy - .45, Ht + .15), (x, hy + .45, Ht + .15), .32, .34, N, 9)
    for y in (-4, 0, 4):
        long_beam(nw, rng, (-hx - .3, y, Ht + .42), (.5, y, Ht + .42), .22, .22, N, 7)
    for x, y, d in ((-hx, -hy, 1), (-hx, hy, 1), (hx, hy, -1), (-4, -hy, 1), (-4, hy, -1), (4, hy, 1), (0, -hy, 1)):
        a, b = np.array([x + d * .1, y, 1.5]), np.array([x + d * 2.55, y, 3.9])
        t = np.linspace(0, 1, 12)[:, None]
        B.beam(nw, a, b, .20, .22, rng, up=(0, 1, 0), col=fresh(), checks=3, ds=.12, bow=.02, p=9)
    for y in (-3.0, 3.0):
        B.beam(nw, (hx + .05, y, .3), (hx + .05, y, 9.0), .42, .42, rng, up=(0, 1, 0), col=fresh(), checks=8, ds=.13, p=9, nc=28)
    B.beam(nw, (hx + .05, -4.3, 9.18), (hx + .05, 4.3, 9.18), .42, .44, rng, col=fresh(), checks=6, ds=.12)
    sl = dict(spacing=.31, w=(.13, .20), t=.05, off=.20, rr=.15, lash_every=2, rope_d=.018)
    H.slats(wd, rng, (-hx, hy), (-hx, -hy), (-1, 0), .55, Ht - .05, (4, 8, Ht - .2), **sl)
    H.slats(wd, rng, (-hx, -hy), (-1.0, -hy), (0, -1), .55, Ht - .05, (4, 8, Ht - .2), **sl)
    H.slats(wd, rng, (-.7, -hy), (3.4, -hy), (0, -1), .55, 4.15, (4,), **sl)
    H.slats(wd, rng, (-4.0, hy), (-hx, hy), (0, 1), .55, 8.15, (4, 8), **sl)
    # the post going up
    foot = np.array([up_[0], up_[1] + .1, .45])
    d = norm(np.array([0, -.62, .78]))
    tip = foot + d * 11.5
    B.beam(nw, foot, tip, .38, .38, rng, up=(1, 0, 0), col=fresh(), checks=8, ds=.12, p=9, nc=28)
    hook = foot + d * 8.3

    def wrap(c, ax, r, n, rd, mat="HempRope"):
        t = np.linspace(0, 6.283 * n, 18 * n)
        F = st.frame(x=ax, y=(1, 0, 0) if abs(ax[0]) < .5 else (0, 1, 0))
        q = np.stack([(t / t[-1] - .5) * rd * n * 1.05, np.cos(t) * r, np.sin(t) * r], 1)
        m = np.maximum(np.abs(np.cos(t)), np.abs(np.sin(t)))                                 # round a square timber
        q[:, 1:] *= np.minimum(1 / m, 1.18)[:, None]
        st.rope(nw, q @ F.T + c, rd, mat, 7, (.80, .72, .58))
    wrap(hook, d, .215, 7, .034)
    apex = np.array([up_[0], -hy - 4.6, 15.2])
    for s in (-1, 1):
        a = np.array([up_[0] + s * 2.8, -hy - 7.8, -.15])
        B.log(wd, a, apex + [s * .25, 0, .35], .34, .33, rng, LB, checks=6, ds=.14, taper=.35, col=tint(rng, .8, 1), nc=20, bow=.003)
        for _ in range(4):
            q = rng.random() * 6.28
            X.loose(g, (a[0] + np.cos(q) * .35, a[1] + np.sin(q) * .35), rng.uniform(.25, .5), rng, z=-.04)
    wrap(apex - [0, 0, .05], (0, 0, 1), .30, 8, .04, "TarredRope")
    blk = apex - [0, 0, 1.15]
    for o in (-.05, .05):
        st.rope(nw, np.array([apex + [o, .0, .1], blk + [o, 0, .2]]), .035, "HempRope", 7, (.8, .72, .58), step=.2)

    def block(c):
        for s in (-1, 1):
            B.plank(nw, c + [s * .07, 0, -.24], c + [s * .07, 0, .24], .24, .05, (s, 0, 0), rng, LB, tint(rng, .75, .95), splits=0, ds=.05, ends=(True, True), taper=(.7, .7))
        st.tube(nw, LB, np.array([c + [-.045, 0, 0], c + [.045, 0, 0]]), np.array([.10, .10]), 20, (.8, .74, .64))
        st.tube(nw, LB, np.array([c + [-.13, 0, 0], c + [.13, 0, 0]]), np.array([.022, .022]), 10, (.6, .54, .46))
    block(blk)
    b2 = hook + (blk - hook) * .16
    block(b2)
    st.rope(nw, np.array([hook + (blk - hook) * .02, b2]), .035, "HempRope", 7, (.8, .72, .58), step=.2)
    for y in (-.095, .095, 0):
        st.rope(nw, np.array([blk + [.0, y, -.02], b2 + [0, y, .02]]), .026, "HempRope", 6, (.8, .72, .58), step=.3)
    wl = np.array([up_[0], -hy - 12.4, 0])
    st.rope(nw, st.catenary(blk + [0, -.1, 0], wl + [0, .12, .86], .12, 20), .026, "HempRope", 6, (.8, .72, .58))
    for s in (-1, 1):
        for y in (-.42, .42):
            B.beam(wd, wl + [s * .72, y, -.12], wl + [s * .72, y * .05, 1.0], .12, .12, rng, up=(1, 0, 0), col=tint(rng, .8, 1), checks=2)
        B.beam(wd, wl + [s * .72, -.55, .16], wl + [s * .72, .55, .16], .10, .10, rng, col=tint(rng, .8, 1), checks=1)
        for k in range(2):
            t = k * np.pi / 2 + .4
            o = np.array([0, np.cos(t), np.sin(t)]) * .66
            st.pole(wd, LB, wl + [s * .98, 0, .75] - o, wl + [s * .98, 0, .75] + o, .028, rng, sides=9, bow=0)
    B.log(wd, wl + [-1.08, 0, .75], wl + [1.08, 0, .75], .27, .27, rng, LB, checks=5, p=2, nc=22)
    H.coil(nw, wl + [0, 0, .75], rng, R0=.17, d=.026, turns=1, layers=16, mat="HempRope", up=(1, 0, 0), col=(.8, .72, .58))
    H.coil(nw, wl + [1.5, .5, 0], rng, R0=.36, d=.028, turns=8, layers=3, mat="HempRope", col=(.8, .72, .58))
    for e in ((up_[0] - 4, -hy - 12.9, .25), (up_[0] + 4, -hy - 12.9, .25), (4.0, -hy + .05, Ht - .1)):
        e = np.array(e)
        st.rope(nw, st.catenary(apex + [0, 0, -.1], e, .25, 22), .020, "HempRope", 5, (.75, .67, .54))
        if e[2] < 1:
            B.log(wd, e - [0, 0, .5], e + [.05, -.12, .42], .10, .10, rng, LB, checks=2, nc=12)
            wrap(e, (0, 0, 1), .06, 4, .02)
    # scaffold: lashed spruce poles
    rows, ys, lv = (hx + .9, hx + 2.2), [-hy + .6 + 2.6 * i for i in range(7)], (2.2, 4.4, 6.6, 8.8, 11.0)
    pk = dict(sides=9, bow=.006, wob=.10)
    for xr in rows:
        for y in ys:
            top = 12.4 + rng.random() * .8
            o = rng.normal(0, .03, 2)
            st.pole(wd, LB, (xr + o[0], y + o[1], -.3), (xr, y, top), .078, rng, r1=.052, n=26, col=tint(rng, .75, 1), **pk)
        for z in lv:
            st.pole(wd, LB, (xr + .11, ys[0] - .5, z), (xr + .11, ys[3] + .5, z + rng.normal(0, .03)), .055, rng, n=16, col=tint(rng, .75, 1), **pk)
            st.pole(wd, LB, (xr + .11, ys[3] - .5, z + .10), (xr + .11, ys[-1] + .4, z + rng.normal(0, .03)), .055, rng, n=16, col=tint(rng, .75, 1), **pk)
            for y in ys:
                H.bind(wd, (xr, y, z), Z3, (.070, .070), (xr + .118, y, z), (0, 1, 0), (.054, .054), rng, 3, .016)
    for z in lv:
        for y in ys:
            st.pole(wd, LB, (hx + .16, y + .15, z + .12), (rows[1] + .42, y + .15, z + .12), .050, rng, n=8, col=tint(rng, .75, 1), **pk)
    for a, b in ((ys[0], ys[2]), (ys[4], ys[6])):
        for z in (0, 4.4, 8.8):
            st.pole(wd, LB, (rows[1] + .20, a, z + .1), (rows[1] + .20, b, min(z + 4.4, 11.4)), .05, rng, n=18, col=tint(rng, .75, 1), **pk)
    for z in (4.4, 8.8):
        for k in range(4):
            x = rows[0] - .02 + k * .37
            for a, b in ((ys[0] - .5, ys[3] + .3), (ys[3] + .1, ys[-1] + .5)):
                lap = .0 if a < 0 else .05
                B.plank(wd, (x, a - rng.uniform(0, .3), z + .20 + lap), (x, b + rng.uniform(0, .3), z + .20 + lap * .4), .33, .048, (0, 0, 1), rng, SP, tint(rng, .75, 1), splits=2, ds=.16)
    H.ladder(wd, rng, (rows[1] + 1.35, ys[1] + 1.3, -.05), (rows[1] + .28, ys[1] + 1.3, 5.4), .5)
    H.ladder(wd, rng, (rows[1] + .05, ys[4] + 1.0, 4.65), (rows[1] - .55, ys[4] + 1.0, 9.8), .5)

    def pile(c, nw_, nh, Ln, s, yaw):
        Rm = st.rotz(yaw)
        for x in (-Ln * .35, Ln * .35):
            B.beam(wd, c + Rm @ [x, -nw_ * s / 2 - .25, .07], c + Rm @ [x, nw_ * s / 2 + .25, .07], .16, .15, rng, col=tint(rng, .6, .8), checks=1)
        for j in range(nh):
            for i in range(nw_ - j % 2):
                y = (i - (nw_ - 1 - j % 2) / 2) * (s + .035) + rng.normal(0, .008)
                z = .15 + s / 2 + j * (s + .008)
                B.beam(nw, c + Rm @ [-Ln / 2 + rng.random() * .4, y, z], c + Rm @ [Ln / 2 - rng.random() * .4, y, z], s, s, rng, col=fresh(), checks=3 if s > .2 else 1, ds=.16, nc=22 if s > .2 else 12, endcol=1.0)
    pile(np.array([-5.0, -hy - 3.0, 0]), 4, 3, 8.0, .32, 0)
    pile(np.array([2.0, -hy - 4.5, 0]), 6, 4, 6.0, .125, .05)
    for j, (n, z) in enumerate(((5, .23), (4, .62))):
        for k in range(n):
            y = -hy - 8.5 + k * .50 + j * .25
            B.log(wd, (-9.0 + rng.random() * .4, y, z), (-1.0 - rng.random() * .4, y + rng.normal(0, .05), z), .46, .45, rng, LB, checks=6, p=2, ds=.14, nc=24, taper=.14, endcol=1.0)
    for x in (-12.0, -10.0):
        for s in (-1, 1):
            B.log(wd, (x + .1 + s * .048, -hy - 5.0 + s * .62, -.08), (x + .1 + s * .048, -hy - 5.0 - s * .22, 1.30), .10, .10, rng, LB, checks=2, nc=12)
        H.bind(wd, (x + .052, -hy - 5.0, .94), (0, -.84, 1.38), (.05, .05), (x + .148, -hy - 5.0, .94), (0, .84, 1.38), (.05, .05), rng, 4, .016)
    B.log(wd, (-12.9, -hy - 5.0, 1.20), (-9.0, -hy - 5.0, 1.16), .38, .37, rng, LB, checks=6, p=2, nc=26, endcol=1.0, ds=.10)
    # chips and shavings on the ground round the hewing places
    ch = []
    for c, R_, n in (((-5, -hy - 5.9), 1.9, 420), ((-10.9, -hy - 5.0), 1.2, 420), ((2, -hy - 3.0), 1.4, 220), ((8, -hy - 1.2), 1.2, 160)):
        for _ in range(n):
            a, q = rng.random() * 6.28, abs(rng.normal(0, .55)) * R_
            ch.append((c[0] + np.cos(a) * q * 1.5, c[1] + np.sin(a) * q))
    for x, y in ch:
        a, l, w, z = rng.random() * 6.28, rng.uniform(.04, .13), rng.uniform(.015, .04), rng.uniform(.012, .03)
        e, f = np.array([np.cos(a), np.sin(a), rng.normal(0, .2)]) * l / 2, np.array([-np.sin(a), np.cos(a), rng.normal(0, .2)]) * w / 2
        p = np.array([x, y, z])
        Q = np.array([[p - e - f, p - e + f], [p + [0, 0, .006] - f * 1.1, p + [0, 0, .006] + f * 1.1], [p + e - f * .7, p + e + f * .7]])
        uv = np.array([[[0, 0], [.03, 0]], [[0, .05], [.03, .05]], [[0, .1], [.03, .1]]]) + rng.random(2)
        st.sheet(g, "FreshSplitWood", Q, uv, .95, away=p - [0, 0, 1]); st.sheet(g, "FreshSplitWood", Q - [0, 0, .004], uv, .5, flip=True)
    B.INSIDE = None
    wd.paint(B.weather(lambda P: np.zeros(len(P)), base=-.4, green=1.0, age=.75), B.WOOD)
    # new oak, some weeks out of the saw pit: pale, already greying where the rain hits, wet at the foot

    def new(P, N):
        P = P.astype(float)
        v = .60 + .10 * NZ(P * [1, 1, .3], .8, 3) + .07 * NZ(P * [6, 6, .6], 1.0, 2)
        gr = np.clip(.25 + .5 * NZ(P + 7, .5, 2) + .35 * N[:, 2], 0, 1)[:, None]
        k = v[:, None] * 1.42 * (np.array([1.06, .88, .64]) * (1 - gr) + np.array([.92, .92, .90]) * gr)
        return np.clip(k * (1 - .45 * (1 - smooth(P[:, 2], .25, .9)))[:, None], 0, 1)
    nw.paint(new, (LB, B.EG, SP))
    g.join(wd).join(nw)
    for x, y in posts:
        a = np.linspace(0, 6.283, 30)
        o = np.column_stack([np.cos(a), -np.sin(a)])
        T.foot(g, rng, np.array([x, y]) + o * .52, o, dens(.6), .15)
    H.mud(g, rng, (hx + 1.6, 0), 2.2, seed=41, stretch=(.8, 1.6)); H.mud(g, rng, (-5, -hy - 5.9), 1.8, seed=42, stretch=(1.6, .8)); H.mud(g, rng, (8, -hy - 11.4), 1.4, seed=43)
    finish(g, name, "+x", door=(hx + .3, 0, 0), ridge=12.5)


def ropewalk_a(name="ropewalk_a"):
    """Sixty metres of open shed on posts under a turf roof; trestles, strands and a laid rope the whole way, the spinning wheel at the door end."""
    B.COARSE = 1.4
    rng = rng_(name)
    L, W, He, Hr = 60.0, 4.0, 2.12, 2.70
    hl, hw = L / 2, W / 2
    g, r, wd = Geo(), Geo(), Geo()
    rf = Roof(L, W, He + .06, Hr, oe=.42, og=.34, sag=.03, seed=44)
    f0 = rf.ridge
    wv = lambda x: .05 * np.sin(np.asarray(x, float) * .31) + .03 * np.sin(np.asarray(x, float) * .83 + 1)  # noqa: E731  (sixty metres of roof never lie dead straight)
    rf.ridge = lambda x: f0(x) + wv(x)
    xs = [-hl + .02 + (L - .04) / 20 * i for i in range(21)]
    for i, x in enumerate(xs):
        for s in (-1, 1):
            R.slab(g, (x, s * (hw - .1)), .46, .44, .20, rng, .02, rng.random() * 6, tilt=.012)
            B.log(wd, (x + rng.normal(0, .025), s * (hw - .1), -.75), (x, s * (hw - .1), He - .08), .18, .18, rng, LB, up=(0, 1, 0), p=2.4, checks=4, col=tint(rng, .75, 1), ends=(False, False), wob=.06, ds=.09)
            for d in (-1, 1):
                if abs(x + d * .5) < hl:
                    B.beam(wd, (x + d * .02, s * (hw - .1), He - .78), (x + d * .68, s * (hw - .1), He - .01), .085, .10, rng, up=(0, 1, 0), col=tint(rng, .7, .95), checks=1, ds=.08)
        if i % 2 == 0:
            B.beam(wd, (x, -hw - .14, He - .02), (x, hw + .14, He - .02), .15, .17, rng, col=tint(rng, .65, .9), checks=3)
    for s in (-1, 1):
        long_beam(wd, rng, (-hl - .15, s * (hw - .1), He), (hl + .15, s * (hw - .1), He), .17, .17, (.7, .95), 6.0, ds=.12)
    H.roof_wood(wd, rng, rf, purlins=1, pr=.065, boards=(.20, .32))
    H.barge(wd, rng, rf, w=.22, top=.18, cross=.0)
    H.turf_roof(r, rng, rf, thick=.16, seed=45, budget=.42e6, L=1.1)
    tx = [-hl + 2.0 + 4.5 * i for i in range(13)]
    for x in tx:
        B.log(wd, (x, 0, -.12), (x, 0, 1.06), .115, .115, rng, LB, up=(0, 1, 0), p=2.5, checks=3, ends=(False, False), nc=16)
        B.beam(wd, (x, -.50, 1.09), (x, .50, 1.09), .09, .07, rng, col=tint(rng, .85, 1), checks=1, ds=.08)
        for k in range(5):
            y = -.36 + .18 * k
            st.pole(wd, LB, (x, y, 1.10), (x + rng.normal(0, .004), y, 1.26), .012, rng, sides=8, bow=0, col=(1, .95, .86))
        for s in (-1, 1):
            B.beam(wd, (x, s * .04, .50), (x, s * .42, -.05), .065, .075, rng, up=(1, 0, 0), col=tint(rng, .75, .95), checks=1, ds=.08)
    xw = hl - 1.2
    for y, d in ((-.27, .018), (-.09, .018), (.09, .018), (.27, .044)):
        p = [np.array([xw - .85, y * .4, 1.32])]
        for a, b in zip(tx[::-1], tx[::-1][1:]):
            p += list(st.catenary(np.array([a, y, 1.128 + d / 2]), np.array([b, y, 1.128 + d / 2]), rng.uniform(.05, .10), 9)[:-1])
        p.append(np.array([tx[0], y, 1.128 + d / 2])); p.append(np.array([tx[0] - 1.5, 0, .55]))
        st.rope(g, np.array(p), d, "HempRope", 7 if d > .03 else 5, (.92, .84, .70), step=.12 if d > .03 else .2)
    # great wheel
    wc, Rw = np.array([hl + .38, -.9, 1.15]), .85
    n = 6
    for i in range(n):                                                                       # felloes, pegged
        a = np.linspace(i / n * 6.283 + .004, (i + 1) / n * 6.283 - .004, 12)
        q = wc + np.stack([0 * a, np.cos(a) * Rw, np.sin(a) * Rw], 1)
        M_ = tint(rng, .8, 1)
        P = []
        for rr_, xx in ((Rw - .05, -.035), (Rw - .05, .035), (Rw + .045, .035), (Rw + .018, .0), (Rw + .045, -.035)):
            P.append(wc + np.stack([0 * a + xx, np.cos(a) * rr_, np.sin(a) * rr_], 1))
        P = np.stack(P + P[:1], 1)
        per = np.array([0, .07, .165, .21, .255, .35])
        for j in range(5):
            Q = P[:, j:j + 2]
            uv = np.stack([np.repeat(per[None, j:j + 2], 12, 0), np.repeat((a * Rw)[:, None], 2, 1)], -1) / st.tile(LB)
            st.sheet(wd, LB, Q, uv, M_, out=Q - q[:, None])
    for k in range(8):
        t = np.pi * k / 4
        o = np.array([0, np.cos(t), np.sin(t)])
        B.beam(wd, wc + o * .05, wc + o * (Rw - .04), .045, .035, rng, up=(1, 0, 0), col=tint(rng, .8, 1), checks=0, ds=.08)
    B.log(wd, wc - [.30, 0, 0], wc + [.34, 0, 0], .12, .12, rng, LB, p=2, checks=2, nc=16, ds=.06)
    for sx in (-1, 1):
        for sy in (-1, 1):
            B.beam(wd, wc + [sx * .22, sy * .02, .06], wc + [sx * .36, sy * .60, -1.20], .085, .095, rng, up=(1, 0, 0), col=tint(rng, .75, .95), checks=2, ds=.09)
        B.beam(wd, wc + [sx * .33, -.42, -.80], wc + [sx * .33, .42, -.80], .06, .08, rng, col=tint(rng, .75, .95), checks=1)
    B.beam(wd, wc + [.33, 0, .03], wc + [.33, 0, -.34], .045, .055, rng, up=(1, 0, 0), col=(.95, .88, .76), checks=0)
    st.pole(wd, LB, wc + [.32, 0, -.32], wc + [.56, 0, -.32], .022, rng, sides=10, bow=0, col=(1, .92, .8))
    wp = np.array([xw - .6, 0, 0])
    B.log(wd, wp + [0, 0, -.1], wp + [0, 0, 1.62], .17, .17, rng, LB, up=(0, 1, 0), p=2.6, checks=4)
    B.plank(wd, wp + [-.10, -.55, 1.32], wp + [-.10, .55, 1.32], .30, .055, (1, 0, 0), rng, SP, tint(rng, .85, 1), splits=1)
    for y in (-.27, -.09, .09, .27):
        st.pole(wd, LB, wp + [.02, y, 1.32], wp + [-.26, y * .5, 1.32], .017, rng, sides=9, bow=0)
        st.tube(wd, LB, np.array([wp + [-.02 + .0, y, 1.32], wp + [.03, y, 1.32]]), np.array([.036, .036]), 14, (.85, .78, .66))
    st.rope(g, np.array([wc + [0, 0, Rw + .02], wp + [.04, -.38, 1.5], wp + [.04, .38, 1.5], wp + [.04, .38, 1.14], wp + [.04, -.38, 1.14], wc + [0, 0, -Rw - .02]]), .012, "TarredRope", 6, .9, step=.15)
    for x, y in ((hl - 4.0, 1.25), (hl - 5.0, 1.12), (hl - 5.9, 1.3), (-hl + 2.5, -1.2), (-hl + 3.4, -1.25), (6.0, 1.3)):
        H.coil(g, (x, y, .025), rng, R0=rng.uniform(.30, .42), d=.044, turns=rng.integers(5, 8), layers=rng.integers(2, 5), mat="HempRope", col=(.88, .80, .66))
    BT.R.tub(wd, R.At((hl - 2.6, -1.40, 0), (1, 0, 0)), rng, r=.30, h=.78, water=.6)
    for i in range(9):                                                                       # hanks of combed hemp over a rail
        y = hw - .24
        x = 9.4 + i * .30
        for k in range(16):
            o = rng.normal(0, .022, 2)
            ln = rng.uniform(.55, .85)
            q = np.array([[x + o[0], y - .055 + o[1] * .4, 1.62 - ln], [x + o[0] * .8, y - .05, 1.35], [x + o[0] * .6, y, 1.675 + abs(o[1]) * .3], [x + o[0] * .8, y + .05, 1.35], [x + o[0], y + .055 + o[1] * .4, 1.62 - ln * .95]])
            st.tube(g, "HempRope", q, np.array([.004, .010, .011, .010, .004]), 5, np.array([1, .93, .78]) * rng.uniform(.75, 1))
    st.pole(wd, LB, (8.9, hw - .24, 1.63), (12.3, hw - .24, 1.63), .032, rng, sides=10)
    R.slab(g, (-hl + 1.0, 0), 1.3, .85, .55, rng, .25, .1)
    X_, Y_ = np.meshgrid(np.linspace(-hl - .2, hl + .5, 260), np.linspace(-hw - .2, hw + .2, 24), indexing="ij")
    f = np.maximum(smooth(np.abs(Y_), hw - .25, hw + .2), smooth(X_, hl + .1, hl + .5))
    f = np.maximum(f, smooth(-X_ + .25 * NZ(np.stack([Y_, 0 * Y_], -1), 1.6, 2), hl - .55, hl + .10) * 1.1)               # at the west end too it goes under the grass, not in a line
    T.earth(g, H.M_.fork(rng), [((-hl + .3, 0), (-hl - .6, .1), 1.35), ((hl - .3, 0), (hl + .7, 0), 1.3)], seed=45, fade=1.2, tufts=.5)
    st.sheet(g, "TB_Trodden", np.stack([X_, Y_, .028 - .05 * f + .012 * NZ(np.stack([X_, Y_], -1), 3, 3)], -1), np.stack([X_, Y_], -1) / st.tile("TB_Trodden"), .85)
    rf.floor = None
    sh = rf.shelter(.9)
    wd.paint(B.weather(lambda P: np.where((np.abs(P[:, 1]) < hw - .3) & (P[:, 2] < 1.9), .30, sh(P) * .85), base=.0, green=1.0), B.WOOD)
    g.join(wd).join(r)
    for s in (-1, 1):
        x = np.linspace(-hl, hl, 500)
        x = x if s < 0 else x[::-1]
        T.foot(g, rng, np.column_stack([x, 0 * x + s * (hw + .05)]), np.column_stack([0 * x, 0 * x + s]), dens(.7), .19, nettles=.06)
    finish(g, name, "+x", door=(hl + .5, 0, 0), ridge=3.05)


RECIPES = dict(cottage_a=cottage_a, cottage_b=cottage_b, longhouse_a=longhouse_a, longhouse_b=longhouse_b, hallhouse_a=hallhouse_a, hallhouse_b=hallhouse_b,
               tall_a=tall_a, tall_b=tall_b, shed_a=shed_a, shed_b=shed_b, stilt_a=stilt_a, stilt_b=stilt_b, stickhall_a=stickhall_a, mew_a=mew_a, mew_b=mew_b, ropewalk_a=ropewalk_a)

if __name__ == "__main__":
    for n_ in (sys.argv[1:] if sys.argv[1:] != ["all"] else list(RECIPES)):
        B.COARSE = 1.0
        t0 = time.time()
        RECIPES[n_]()
        print(n_, "built in", round(time.time() - t0), "s", flush=True)

"""The sward: small clumps of upright grass in layers, with real LODs.   python3 Tools/Photoreal/grass/sward.py [names]  -> Data/Photoreal/Plants/PL_sward_*.glb

A clump is a ragged island 0.6 m across (they stand 8 to 9 on a square metre and grow into each other). Its layers, from below: dead straw lying in the mat, a dense sward
of short blades, the taller blades of the tufts in it, bent dead blades and seed heads. The tufts give it hills and hollows of a hand's width: that is where the shade comes from.
Material slot pl_sward: the blade atlas of pl_grass (its textures are shared). COLOR_0: R bend, G phase, B tint, A how high in the sward (0 at the root, 1 in the light).
_lod1.._lod3: a part of the same blades, each wider, so that cover, colour and height stay the same."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plants"))
import plib as P  # noqa: E402
import parts as A  # noqa: E402
from plib import Geo, WIND_AZ, smooth  # noqa: E402

GREEN, BLUE, OLIVE, DEAD, OLD = [0, 1, 2, 4, 5, 8, 10, 11], [3, 7, 28, 9], [6, 12, 13, 15, 16, 17], [18, 19, 22, 20, 23], [20, 21, 24, 25]
R = .32


def save(g, name):
    """plib finds a slot's textures by its name: written as pl_grass, whose atlas it is, then the slot is given its own name (as long as the old one)"""
    f = os.path.join(P.OUT, name + ".glb"); g.save(f, name); b = open(f, "rb").read(); b = b.replace(b'{"name":"pl_grass","doubleSided"', b'{"name":"pl_sward","doubleSided"')
    open(f + ".tmp", "wb").write(b); os.replace(f + ".tmp", f)


def bumps(p, seed, wl):
    """hills and hollows about wl across, 0..1, without a period"""
    r = np.random.default_rng(seed); g = r.random((64, 64)); q = p / wl + 20.; i = np.floor(q).astype(int); f = q - i; f = f * f * (3 - 2 * f); i %= 63
    return (g[i[:, 0], i[:, 1]] * (1 - f[:, 0]) + g[i[:, 0] + 1, i[:, 1]] * f[:, 0]) * (1 - f[:, 1]) + (g[i[:, 0], i[:, 1] + 1] * (1 - f[:, 0]) + g[i[:, 0] + 1, i[:, 1] + 1] * f[:, 0]) * f[:, 1]


def disc(rng, n, R, clump=.6, r=.022, per=14):
    """tillers in a round island that thins out to its rim"""
    a, d = rng.random(n) * 6.283, R * rng.random(n) ** .5; p = np.column_stack([np.cos(a) * d, np.sin(a) * d]); m = max(1, n // per); c = p[:m]; k = rng.random(n) < clump
    p[k] = c[rng.integers(0, m, k.sum())] + rng.normal(0, r, (k.sum(), 2)); return p[np.hypot(*p.T) < R * (1.02 - .30 * rng.random(n) ** 2)]


class Blades:
    """a list of blades that can be drawn at any LOD"""
    def __init__(s):
        s.rows = []

    def add(s, p, L, W, pitch, bend, strip, segs, canopy, az=None, tint=.5, keep=1., lie=0.):
        n = len(p); f = lambda v: np.broadcast_to(np.asarray(v, float), (n,)).copy()  # noqa: E731
        s.rows.append(dict(p=p, L=f(L), W=f(W), pitch=f(pitch), bend=f(bend), strip=np.asarray(strip), segs=segs, canopy=f(canopy), az=f(az), tint=f(tint), keep=keep, lie=lie))

    def geo(s, seed, share=1., cut=0, wide=1.):
        """share of the blades, each with `cut` segments less and `wide` times the width"""
        g = Geo()
        for k, q in enumerate(s.rows):
            rng = np.random.default_rng(seed * 31 + k); n = len(q["p"]); m = np.sort(rng.permutation(n)[:int(round(n * min(1, share * q["keep"])))]) if share < 1 else np.arange(n)
            if not len(m):
                continue
            root = np.column_stack([q["p"][m], np.full(len(m), -.006)]); segs = max(1, q["segs"] - cut)
            strips(g, root, q["az"][m], q["L"][m], q["W"][m] * wide, q["pitch"][m], q["bend"][m], P.U(q["strip"][m]), rng, segs, q["canopy"][m], q["tint"][m], q["lie"])
        return g


def strips(g, root, az, L, W, pitch, bend, u, rng, segs, canopy, tint, lie):
    """one leaf each: widest at a third, a point at the end, two faces with normals bent outwards. segs 1: a single triangle"""
    n = len(root); t = np.linspace(0, 1, segs + 1); tm = (t[1:] + t[:-1]) / 2; pit = pitch[:, None] + bend[:, None] * tm ** 1.25; azi = az[:, None] + rng.normal(0, .35, n)[:, None] * tm
    d = np.stack([np.sin(pit) * np.cos(azi), np.sin(pit) * np.sin(azi), np.cos(pit)], -1); q = np.concatenate([np.zeros((n, 1, 3)), np.cumsum(d * (L / segs)[:, None, None], 1)], 1)
    if lie:
        q[..., 2] = np.maximum(q[..., 2], .006 + lie * rng.random((n, 1)) * np.minimum(1, t * 3))
    q += root[:, None]; roll = rng.normal(0, .8, n); side = np.stack([-np.sin(az), np.cos(az), 0 * az], -1); up = np.cross(d.mean(1), side); side = side * np.cos(roll)[:, None] + up * np.sin(roll)[:, None]
    w = (.62 + 1.5 * t * (1 - t)) * (1 - t ** 3.); w[-1] = 0; nr = np.cross(np.concatenate([d, d[:, -1:]], 1), side[:, None]); nr = P.norm(nr); P3 = np.stack([q - side[:, None] * (W[:, None] * w / 2)[..., None], q + side[:, None] * (W[:, None] * w / 2)[..., None]], 2)
    N3 = np.stack([P.norm(P.norm(nr - side[:, None] * .7) * .8 + [0, 0, .2]), P.norm(P.norm(nr + side[:, None] * .7) * .8 + [0, 0, .2])], 2); uv = np.zeros((n, segs + 1, 2, 2)); uv[..., 0, 0], uv[..., 1, 0] = u[:, :1] + (u[:, 1:] - u[:, :1]) * .06, u[:, :1] + (u[:, 1:] - u[:, :1]) * .94
    uv[:, -1, :, 0] = u.mean(1)[:, None]; uv[..., 1] = t[None, :, None]; hi = np.clip((q[..., 2] - root[:, None, 2]) / canopy[:, None], 0, 1)
    c = np.stack(np.broadcast_arrays(t[None] ** 1.5, rng.random((n, 1)), np.clip(tint[:, None] + (rng.random((n, 1)) - .5) * .5, 0, 1), hi), -1); c = np.repeat(c[:, :, None], 2, 2); f = []
    for k in range(segs):
        a = 2 * k; f += [(a, a + 3, a + 1), (a, a + 2, a + 3)] if k < segs - 1 else [(a, a + 2, a + 1)]
    m = 2 * (segs + 1); tri = (np.array(f)[None] + (np.arange(n) * m)[:, None, None]).reshape(-1, 3); g.add("pl_grass", P3, N3, uv, c.reshape(-1, 4), tri)


def pick(rng, n, *groups):
    w = np.array([q[0] for q in groups], float); k = rng.choice(len(groups), n, p=w / w.sum()); o = np.zeros(n, int)
    for i, q in enumerate(groups):
        o[k == i] = rng.choice(q[1], (k == i).sum())
    return o


def lean(rng, p, out=1., wind=.6):
    """blades lean out of their tuft, and a little with the wind"""
    a = rng.random(len(p)) * 6.283; return np.arctan2(np.sin(a) + wind * np.sin(WIND_AZ), np.cos(a) + wind * np.cos(WIND_AZ))


def clump(seed, h, n, width, dead=(120, .04), live=((.72, GREEN), (.13, OLIVE), (.10, BLUE), (.05, DEAD)), segs=3, tall=(14, 2.2), old=(12, 1.2), R=R, tufts=.55, wl=.085, droop=1., heads=0, tint=.5):
    """h: height of the sward in metres; tufts: how much higher it stands in its tufts than between them; tall, old: number and height (times h) of the lone blades and of last year's dead ones"""
    rng = np.random.default_rng(seed); b = Blades(); p = disc(rng, int(n * 1.12), R)[:n]; m = len(p); e = np.hypot(*p.T) / R; hill = np.clip(bumps(p, seed + 5, wl) * .65 + bumps(p, seed + 6, wl * 2.1) * .35, 0, 1); hill = smooth(hill, .22, .80)
    H = h * (1 - tufts + 2 * tufts * hill) * (1 - .30 * smooth(e, .55, 1.)); L = H * rng.gamma(16, 1 / 16., m) * 1.12; canopy = H * 1.02
    b.add(p, L, rng.uniform(*width, m) * (.85 + .3 * hill), rng.uniform(.0, .42, m) * droop, np.abs(rng.normal(.55, .42, m)) * droop, pick(rng, m, *live), segs, canopy, lean(rng, p), tint + .16 * (hill - .5))
    k, l = dead; q = disc(rng, k, R * .96, .2); b.add(q, rng.uniform(.6, 1.7, len(q)) * l, rng.uniform(.0014, .0030, len(q)), rng.uniform(1.0, 1.5, len(q)), rng.uniform(-.1, .35, len(q)), pick(rng, len(q), (.7, DEAD), (.5, OLD)), 2, max(h, .05), rng.random(len(q)) * 6.283, .42, .7, lie=.012)
    k, l = tall; q = disc(rng, int(k * 1.3), R * .8, .3)[:k]; b.add(q, h * l * rng.uniform(.75, 1.2, len(q)), rng.uniform(.6, .95, len(q)) * width[0], rng.uniform(.02, .35, len(q)), rng.uniform(.3, 1.3, len(q)), pick(rng, len(q), (.55, GREEN), (.30, OLIVE), (.25, [14, 31])), segs + 1, h * 1.4, lean(rng, q, wind=1.2), .55)
    k, l = old; q = disc(rng, int(k * 1.3), R * .9, .5)[:k]; b.add(q, h * l * rng.uniform(.7, 1.5, len(q)), rng.uniform(.0013, .0024, len(q)), rng.uniform(.3, 1.1, len(q)), rng.uniform(.3, 1.6, len(q)), pick(rng, len(q), (1, DEAD), (.4, OLD)), segs, h * 1.2, lean(rng, q, wind=1.), .5)
    b.heads = (heads, h); return b


def seedheads(b, g, seed, wide=1.):
    """culms with a brown or straw spike: three thin faces"""
    k, h = b.heads; rng = np.random.default_rng(seed + 77)
    if not k:
        return g
    p = disc(rng, int(k * 1.5) + 2, R * .75, .5, .05, 3)[:k]; n = len(p); az = lean(rng, p, wind=1.4); H = h * rng.uniform(1.35, 2.1, n); pit, bend = rng.uniform(.02, .25, n), rng.uniform(.15, .55, n); root = np.column_stack([p, np.full(n, -.005)]); st = rng.choice([31, 30, 14, 23], n)
    strips(g, root, az, H, np.full(n, .0015 * wide), pit, bend, P.U(st), rng, 4, H, np.full(n, .5), 0); a = pit + bend * .42; d = np.stack([np.sin(a) * np.cos(az), np.sin(a) * np.sin(az), np.cos(a)], -1); top = root + d * (H * .84)[:, None]
    for turn in (0., 1.2, 2.4):
        strips(g, top, az + turn, h * rng.uniform(.32, .5, n) * .8 + .02, np.full(n, .0052 * wide), a, bend * .8, P.U(rng.choice([26, 24, 30, 20], n)), rng, 2, np.full(n, .01), rng.uniform(.3, .7, n), 0)
    return g


KIND = {
    # name: (variants, make(seed), share of blades / segments less / width for LOD 1..3)
    "lawn": (4, lambda s: clump(s, .040, 1350, (.0024, .0042), dead=(150, .035), segs=2, tall=(26, 2.0), old=(22, 1.4), tufts=.42, wl=.11, droop=1.7)),                                       # cropped by sheep, 2-5 cm, with wisps they left
    "pasture": (4, lambda s: clump(s, .080, 780, (.0028, .0052), dead=(130, .06), tall=(18, 1.7), old=(24, 1.2), tufts=.58, wl=.10, heads=1 + s % 2)),                  # 5-14 cm
    "meadow": (4, lambda s: clump(s, .165, 580, (.0030, .0054), dead=(110, .11), segs=4, tall=(16, 1.45), old=(40, .95), tufts=.42, wl=.12, heads=5, droop=1.15)),       # hay meadow, 10-25 cm
    "rough": (4, lambda s: clump(s, .27, 480, (.0030, .0056), dead=(150, .17), live=((.50, GREEN), (.24, OLIVE), (.12, BLUE), (.14, DEAD)), segs=4, tall=(14, 1.4), old=(90, .85), tufts=.32, wl=.15, heads=7, droop=1.35)),      # nobody's grass along the walls, 25-40 cm
    "old": (3, lambda s: clump(s, .115, 640, (.0021, .0038), dead=(190, .10), live=((.52, DEAD), (.14, OLD), (.20, OLIVE), (.14, GREEN)), tall=(20, 1.5), old=(30, 1.3), tufts=.50, wl=.11, heads=3, droop=1.3)),              # last year's growth, brown and straw
    "tuft": (4, lambda s: clump(s, .135, 330, (.0030, .0054), dead=(24, .07), live=((.74, GREEN), (.20, BLUE), (.06, OLIVE)), segs=4, tall=(6, 1.35), old=(5, 1.), R=.115, tufts=.18, wl=.08, heads=0, droop=1.3, tint=.42)),   # the dark tufts that sheep leave
    # the middle distance, from 44 m: islands 3.2 m across of single leaves two fingers wide. What counts is the rough outline and the shade between the tufts
    "napshort": (3, lambda s: clump(s, .070, 1100, (.012, .022), dead=(60, .08), segs=1, tall=(90, 1.8), old=(60, 1.5), R=1.6, tufts=.72, wl=.42, heads=0)),
    "naplong": (3, lambda s: clump(s, .150, 1000, (.013, .024), dead=(60, .12), segs=1, tall=(90, 1.5), old=(120, 1.2), R=1.6, tufts=.62, wl=.50, heads=0, droop=.9)),
    "napold": (3, lambda s: clump(s, .130, 1000, (.011, .021), dead=(90, .12), live=((.50, DEAD), (.14, OLD), (.20, OLIVE), (.16, GREEN)), segs=1, tall=(120, 1.6), old=(90, 1.4), R=1.6, tufts=.68, wl=.46, heads=0, droop=.9)),
}
NAPS = ((1., 0, 1.), (.36, 0, 1.7), (.15, 0, 2.7))
LODS = ((1., 0, 1.), (.42, 1, 1.75), (.17, 2, 3.4), (.085, 9, 5.8))                                    # share of the blades, segments less, width


def build(name):
    kind, v = name.split("_"); n, make = KIND[kind]; b = make(100 * list(KIND).index(kind) + "abcdef".index(v) + 1); out = []
    for k, (share, cut, wide) in enumerate(NAPS if kind.startswith("nap") else LODS):
        g = b.geo(7, share, cut, wide)
        if k < 3:
            seedheads(b, g, 7 + "abcdef".index(v), (1, 1.4, 2.4)[k])
        f = f"PL_sward_{name}" + (f"_lod{k}" if k else ""); save(g, f); out.append(g.tris)
    lo, hi = g.bounds(); print(name, "triangles", out, "size", np.round(np.array(hi) - lo, 2), flush=True); return out


def flowers(v):
    """a few daisies, buttercups and tormentil in one place"""
    rng = np.random.default_rng(900 + v); g = Geo(); T = [A.daisy(9 + i, .035 + .01 * i) for i in range(4)] + [A.buttercup(20 + i, .08 + .02 * i) for i in range(2)] + [A.clover(40 + i) for i in range(2)]; w = np.array([[4, 4, 4, 4, 0, .5, 1, 1], [1, 1, 0, 0, 5, 5, 1, 1], [2, 2, 2, 2, 1, 1, 6, 6]][v], float); n = 11
    p = disc(rng, 2 * n, .22, .5, .05, 4)[:n]; k = rng.choice(len(T), n, p=w / w.sum())
    for i, t in enumerate(T):
        q = p[k == i]
        if len(q):
            g.stamp(t, A.euler(rng.random(len(q)) * 6.283, np.abs(rng.normal(0, .15, len(q))), rng.uniform(.8, 1.2, len(q))), np.column_stack([q, 0 * q[:, 0]]), phase=rng.random(len(q)), tint=rng.normal(.5, .1, len(q)))
    f = "PL_sward_flower_" + "abc"[v]; save(g, f); print(f, g.tris)


def mat():
    """a square metre of what lies under the sward: dead leaves lying across each other, stubs of new green, moss. Only for the ground's own picture (bake.py), it does not ship"""
    rng = np.random.default_rng(5); b = Blades(); n = 3600; p = rng.random((n, 2)); q = p[: n // 4]
    b.add(p, rng.gamma(6, .0085, n), rng.uniform(.0012, .0034, n), rng.uniform(1.15, 1.55, n), rng.uniform(-.2, .3, n), pick(rng, n, (.62, DEAD), (.55, OLD), (.12, OLIVE)), 3, .03, rng.random(n) * 6.283, rng.uniform(.1, .7, n), lie=.016)
    b.add(np.mod(q + .013, 1), rng.gamma(9, .0014, len(q)), rng.uniform(.0016, .003, len(q)), rng.uniform(0, .9, len(q)), rng.uniform(0, 1.2, len(q)), pick(rng, len(q), (.8, GREEN), (.2, OLIVE)), 2, .02, rng.random(len(q)) * 6.283, .35); b.heads = (0, 0); g = b.geo(3)
    for i in range(3):
        k = 900; r = rng.random((60, 2))[rng.integers(0, 60, k)] + rng.normal(0, .035, (k, 2)); r = np.mod(r, 1); g.stamp(A.moss_sprig(27, i, .012, n=9), A.euler(rng.random(k) * 6.283, np.abs(rng.normal(0, .4, k)), rng.uniform(.7, 1.3, k)), np.column_stack([r, 0 * r[:, 0]]), phase=rng.random(k), tint=rng.normal(.5, .1, k))
    d = os.path.join(P.CACHE, "grass"); os.makedirs(d, exist_ok=True); f = os.path.join(d, "PL_sward_mat.glb"); save(g, "PL_sward_mat"); os.replace(os.path.join(P.OUT, "PL_sward_mat.glb"), f); print("mat", g.tris, f)


def names():
    return [f"{k}_{c}" for k, (n, _) in KIND.items() for c in "abcdef"[:n]]


if __name__ == "__main__":
    want = sys.argv[1:]
    for n in names():
        if not want or any(n.startswith(q) for q in want):
            build(n)
    if "mat" in want:
        mat()
    if not want or "flower" in want:
        for v in range(3):
            flowers(v)

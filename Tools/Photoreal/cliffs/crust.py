"""Real relief for the land's own bare rock: where the height map is too steep for soil and no piece of the kit stands on it, the painted surface gets a skin of broken basalt, cut from the same lava
pile as the walls (crag.py), one mesh for every 180 m of ground; and on the green hills behind the bays single flows come out as short broken scarps of 1 to 5 m. Between the ledges lies turf.

    bl.py --cmd python3 cliffs/crust.py [plan|build|place] [--only name ...]        after terrain/placements.py, before fallpath.py, waters.py, world.py masks, scenes/plots.py

 plan    where rock is wanted -> _cache/terrain/crust_plan.npz and the list of tiles
 build   Data/Photoreal/Cliffs/crust_<i>_<j>.glb  (tiles that are already newer than the plan are kept)
 place   into cliff_placements.json as set `crust` (x, z = middle of the tile, base 0, yaw 0: heights are the world's); the ground under the skin is let down by LOW metres in both height maps, so that
         nothing of the painted land shows through. A second run puts the old ground back first (_cache/terrain/crust_undo.npz).
The small breaks are kept low (fine .1, big .45) and flat faces strong (flat .8), with sharp edges (crease .92): as deep as on the great walls they were finer than the triangles here, and the rock looked like crumpled paper. Beds and clefts carry the form.
CRUST_TRY='{"fine": .3, ...}' with CLIFFS_LOOK=<folder> draws quick pictures of one tile with other values and writes no .glb.
The skin dives under the turf along a ragged edge; a fall's bed is cut into it. Metres; Blender axes inside (x east, y north = -z of the world, z up)."""
import json
import os
import sys
import time

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "terrain")]
import common as C  # noqa: E402

CELL, S, N, sm, G = C.CELL, C.S, C.N, C.smooth, ndi.gaussian_filter
TILE, LOW, THICK, PLAN, UNDO = 180., 2.6, 7.0, os.path.join(C.CACHE, "crust_plan.npz"), os.path.join(C.CACHE, "crust_undo.npz")
# where: x0, x1, z0, z1, triangles a square metre, scarps on the green hills too, droppings of birds
AREAS = {"bay": (-1500., 1900., -3900., -700., 1.5, 1., .06), "bay round": (-3500., 3900., -5900., 1300., .6, .8, .06), "Fuglabjarg": (-9500., -3600., -20500., -15600., .5, .3, .34)}
KIT = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs")
W_ = lambda f: os.path.join(C.OUT, f)  # noqa: E731


# ------------------------------------------------------------------------------------------------ where
def segments(W):
    """the streams and falls as points every 3 m: x, z, half width, 1 on a fall"""
    out = []
    for r in W["rivers"]:
        p = np.array([q[:4] for q in r["pts"]], float); d = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
        if d[-1] > 3:
            q = np.arange(0, d[-1], 3.); out.append(np.stack([np.interp(q, d, p[:, 0]), np.interp(q, d, p[:, 1]), np.interp(q, d, p[:, 3]) / 2, q * 0], 1))
    for f in W["falls"]:
        n = max(2, int(np.hypot(f["x1"] - f["x"], f["z1"] - f["z"]) / 3) + 2); t = np.linspace(-.15, 1.1, n)[:, None]; out.append(np.c_[f["x"] + t * (f["x1"] - f["x"]), f["z"] + t * (f["z1"] - f["z"]), 0 * t + f["w"] / 2, 0 * t + 1])
    return np.concatenate(out)


def plan():
    import tents
    import world
    from splat import noise
    H = C.read_r16(W_("Heightmap_8129.r16")); A = [p for p in json.load(open(W_("cliff_placements.json")))["placements"] if p["set"] != "crust"]; W = json.load(open(W_("World.json"))); keep = np.load(os.path.join(C.CACHE, "keep.npy")) > 0
    H = undo(H, "8129"); g = H.copy()
    for ax in (0, 1):
        g = .2 * np.roll(g, 1, ax) + .6 * g + .2 * np.roll(g, -1, ax)
    s = np.hypot(*np.gradient(g, CELL)).astype("f4"); top = tents.cover(H, A, 0, True); cov = ndi.binary_closing(top > H - .5); area = np.zeros(H.shape, bool); hill = np.zeros(H.shape, "f4")
    for x0, x1, z0, z1, _, h_, _ in AREAS.values():
        j0, i0 = (int(v) for v in C.ij(x0, z0)); j1, i1 = (int(v) for v in C.ij(x1, z1)); area[j0:j1, i0:i1] = True; hill[j0:j1, i0:i1] = np.maximum(hill[j0:j1, i0:i1], h_)
    off = world.houses(6.)
    for p in W["village"]:                                                       # (also the houses plots.py has added or moved)
        j, i = (int(round(v)) for v in C.ij(p["x"], p["z"])); q = 1; off[max(0, j - q):j + q + 1, max(0, i - q):i + q + 1] = True
    for st_ in json.load(open(W_("Settlements.json")))["settlements"]:
        for nd in st_["paths"]["nodes"]:
            j, i = (int(round(v)) for v in C.ij(nd[0], nd[1])); off[max(0, j - 1):j + 2, max(0, i - 1):i + 2] = True
    import buried
    for x, z, _ in buried.spots():
        j, i = (int(round(v)) for v in C.ij(x, z)); off[max(0, j - 1):j + 2, max(0, i - 1):i + 2] = True
    near = ndi.distance_transform_edt(~off).astype("f4") * CELL
    bare = (s > 1.08) & ~cov & (H > -5) & area & (near > 1); bare = ndi.binary_closing(bare, iterations=1) & ~cov & area; lb, n = ndi.label(bare); ar = np.bincount(lb.ravel()); bare &= ar[lb] >= 4
    # one cell on into its neighbours: the turf round it, and the pieces beside it
    R = np.clip(G(ndi.binary_dilation(bare, iterations=1).astype("f4"), .8) * 1.35, 0, 1) * sm(1, 6, near) * sm(3.5, 8, H)                 # not on the beach
    # scarps: where the hills are green, 15 to 42 degrees steep, open ground
    d = ndi.distance_transform_edt(~cov).astype("f4") * CELL; import evolve  # noqa: F401
    scarp = sm(.22, .36, s) * (1 - sm(.95, 1.2, s)) * sm(9, 16, near) * sm(8, 20, d) * hill * (H > 4)
    q = segments(W); far = np.full(H.shape, 99., "f4"); fallen = np.zeros(H.shape, bool); j, i = C.ij(q[:, 0], q[:, 1]); far_ = np.ones(H.shape, bool); m = q[:, 3] < .5; far_[np.clip(j[m].round().astype(int), 0, N - 1), np.clip(i[m].round().astype(int), 0, N - 1)] = False; far = np.minimum(ndi.distance_transform_edt(far_).astype("f4") * CELL, 99)
    ff = np.ones(H.shape, bool); ff[np.clip(j[~m].round().astype(int), 0, N - 1), np.clip(i[~m].round().astype(int), 0, N - 1)] = False; ff = ndi.distance_transform_edt(ff).astype("f4") * CELL
    R *= np.maximum(sm(3, 9, far), 1 - sm(14, 24, ff)); scarp *= sm(8, 16, np.minimum(far, ff))
    far_d = np.minimum(far, ff); del far_, ff, d
    T = {}; k = int(np.ceil(S / TILE)); c = ((np.arange(N) * CELL) // TILE).astype(int); tot = np.zeros((k + 1, k + 1)); sec = np.sqrt(1 + np.minimum(s, 4) ** 2) * CELL ** 2; J, I = np.nonzero((R > .35) & area); np.add.at(tot, (c[J], c[I]), sec[J, I]); t2 = np.zeros_like(tot); J, I = np.nonzero(scarp > .3); np.add.at(t2, (c[J], c[I]), CELL ** 2)
    for a, b in np.argwhere(tot > 260):
        x, z = (b + .5) * TILE - S / 2, (a + .5) * TILE - S / 2; q = AREAS["bay"]
        if tot[a, b] < (900 if q[0] <= x <= q[1] and q[2] <= z <= q[3] else 6000):                    # small patches further off stay painted
            continue
        T[f"crust_{b}_{a}"] = [round((b + .5) * TILE - S / 2, 1), round((a + .5) * TILE - S / 2, 1), round(float(tot[a, b])), round(float(t2[a, b]))]
    cone = {f"crust_{int((q['x'] + S / 2) // TILE)}_{int((q['z'] + S / 2) // TILE)}" for q in tents.find(H, A, keep)[0]}; mine = [[(n, v) for n, v in T.items() if of(*v[:2]) is a] for a in AREAS.values()]
    T = {}                                                                         # the home bay whole; beyond it the smooth cones first (tents.py), then the largest faces, as many as a sitting builds
    for q, most in zip(mine, (999, 60, 110)):
        T.update(sorted(q, key=lambda e: -e[1][2] * (3 if e[0] in cone else 1))[:most])
    old = np.load(PLAN)["R"].astype("f4") / 255 if os.path.exists(PLAN) else None; have = {f[:-4] for f in os.listdir(KIT) if f.startswith("crust_") and f.endswith(".glb")}; redo = list(T)
    if have and "--fresh" not in sys.argv:                                         # go on from what is built: only what is wanted otherwise now, and the skin closes at the border of the last tile
        T = {n: v for n, v in T.items() if n in have or np.hypot(v[0] - 100, v[1] + 2380) < 420}
    on = np.zeros((k + 1, k + 1), bool)
    for n in T:
        on[int(n.split("_")[2]), int(n.split("_")[1])] = True
    edge = sm(2, 16, ndi.distance_transform_edt(on[c][:, c]).astype("f4") * CELL); R *= edge; free = edge * sm(4, 11, near) * sm(6, 14, H) * np.maximum(sm(4, 10, far_d), 0)                 # where a rib of rock may come out of the turf by itself
    if have and "--fresh" not in sys.argv and old is not None:
        d = np.abs(R - old) > .12; d &= np.maximum(R, old) > .3; d |= (free < .5) & (np.load(PLAN)["free"] / 255. > .5 if "free" in np.load(PLAN).files else near < 9); redo = [n for n in T if n not in have or d[c == int(n.split("_")[2])][:, c == int(n.split("_")[1])].sum() > 5]; print(len(T), "tiles stay,", len(redo), "of them to be built again")
        for n in have - set(T):
            os.remove(os.path.join(KIT, n + ".glb"))
            q = os.path.join(KIT, n + ".plants.json"); os.path.exists(q) and os.remove(q)
    np.savez_compressed(PLAN, R=(R * 255).astype("u1"), free=(np.clip(free, 0, 1) * 255).astype("u1"), tiles=json.dumps(T), redo=json.dumps(redo))
    print(len(T), "tiles; bare rock", round(sum(v[2] for v in T.values()) / 1e4), "ha; hill land with scarps", round(sum(v[3] for v in T.values()) / 1e4), "ha"); return T


# ------------------------------------------------------------------------------------------------ the shape of one tile
def undo(H, k):
    """the map as it was before `place` let it down"""
    if os.path.exists(UNDO):
        q = np.load(UNDO); i, old, new = q["i" + k], q["old" + k], q["new" + k]; same = np.abs(H.ravel()[i] - new) < .05; H = H.copy(); H.reshape(-1)[i[same]] = old[same]; print("  crust: ground put back", k, int(same.sum()), "of", len(i))
    return H


class World:
    def __init__(s):
        import flows
        import tents
        s.H = undo(C.read_r16(W_("Heightmap_8129.r16")), "8129"); z = np.load(PLAN); s.R, s.free = z["R"].astype("f4") / 255, z["free"].astype("f4") / 255; s.tiles, s.redo = json.loads(str(z["tiles"])), json.loads(str(z["redo"]))
        A = [p for p in json.load(open(W_("cliff_placements.json")))["placements"] if p["set"] != "crust"]; s.top = tents.cover(s.H, A, 0, True); s.sea = (ndi.distance_transform_edt(s.H > 0) * CELL).astype("f4"); s.seg = segments(json.load(open(W_("World.json")))); s.flows = flows

    def cut(s, a, x, z, order=1):
        """values of a map at world points of a regular tile"""
        u, v = (x + S / 2) / CELL, (z + S / 2) / CELL; i0, j0 = int(u.min()) - 4, int(v.min()) - 4; q = a[max(j0, 0):int(v.max()) + 6, max(i0, 0):int(u.max()) + 6]; return ndi.map_coordinates(q.astype("f4"), [v - max(j0, 0), u - max(i0, 0)], order=order, mode="nearest", prefilter=order != 3)


def pile(lo, hi):
    """the flows of the world's lava pile between two heights of the pile, each always the same wherever one meets it: (number, top, kind, tone, mauve, red band)"""
    import flows
    KIND = {"Jointed": ("columns", "massive", "massive"), "Sheet": ("massive", "massive", "blocky"), "Block": ("blocky", "blocky", "slabs"), "Ledge": ("slabs", "blocky", "slabs")}; out = []
    for n, (a, b, k, tone, mv, tf) in enumerate(flows.pile()):
        if b <= lo or a >= hi:
            continue
        r = np.random.default_rng(900 + n); kd = KIND[k][int(r.integers(3))]; m = max(1, int(round((b - a) / r.uniform(7, 13))))                                    # a thick flow breaks along flat partings of its own
        for q in range(m):
            t = a + (b - a) * (q + 1 + (0 if q == m - 1 else r.uniform(-.25, .25))) / m; out.append((n * 8 + q, float(t), kd if q < m - 1 or m == 1 else "blocky", tone * r.uniform(.94, 1.06), mv, max(tf, r.uniform(.3, 1.6)) if q == m - 1 else r.uniform(0, .7)))
    return out


def shape(w, x, y):
    """height of the skin over the plan (x, y Blender axes), the land it stands on, its flows and their contacts"""
    from splat import noise
    X, Z = x.astype("f4"), (-y).astype("f4"); f = lambda wl, k, o=2: noise(X, Z, wl, 5100 + k, o)  # noqa: E731
    base = w.cut(w.H, X, Z, 3); lin = w.cut(w.H, X, Z); R = w.cut(w.R, X, Z); fr = w.cut(w.free, X, Z); off = w.flows.offset(X, Z, w.cut(np.minimum(w.sea, 1200), X, Z)); gx, gy = np.gradient(G(base, 6), x[1, 0] - x[0, 0]); sl = np.hypot(gx, gy)
    fl = pile(float((base + off).min()) - 26, float((base + off).max()) + 30); E = np.stack([q[1] - off + 2.2 * noise(X, Z + 71. * (q[0] // 8), 46, 5200 + q[0] % 97, 2) + .9 * noise(X, Z, 9, 5300 + q[0] % 97, 2) for q in fl])
    for k in range(1, len(E)):
        E[k] = np.maximum(E[k], E[k - 1] + 1.2)
    # every bed a riser and a ledge that comes and goes
    E_ = np.concatenate([np.full((1, *base.shape), -60., "f4"), E]); k = np.clip((base[None] >= E_).sum(0) - 1, 0, len(E_) - 2); a = np.take_along_axis(E_, k[None], 0)[0]; h = np.take_along_axis(E_, k[None] + 1, 0)[0] - a; u = np.clip((base - a) / h, 0, 1); idx = np.array([-1] + [q[0] for q in fl])[k]
    q1, q2 = noise(X + 41. * idx, Z - 23. * idx, 38, 5401, 2), noise(X - 17. * idx, Z + 61. * idx, 62, 5402, 2); b = np.clip(.60 + .16 * q1, .3, .85); g = np.where(u < b, .20 * u / b, .20 + .80 * (u - b) / (1 - b)); o_ = json.loads(os.environ.get("CRUST_TRY", "{}")).get("step", 1.6); T = base + np.clip((g - u) * h * np.clip(.80 + .6 * q2, 0, 1.1) * o_, -3.2 * o_, 3.2 * o_)
    # gullies down it and noses between them
    T = T + sm(.7, 1.3, sl) * (2.2 * f(34, 1, 2) + .8 * f(12, 2, 2) - 2.6 * np.clip(1 - np.abs(f(58, 3, 2)) / .16, 0, 1) * sm(-.2, .3, f(120, 4, 1)))
    # its edge against the turf: tongues of grass run up into it, ribs of rock come out below
    v = .28 * f(26, 5, 2) + .20 * f(8, 6, 2) + .10 * f(2.6, 7, 2) + .10 * (q1 > .1) * (u > b); v = np.where(v > 0, v * np.maximum(fr, sm(.1, .5, R)), v * (1 - .75 * sm(.8, 1., R))); e = R + v; r = sm(.34, .62, e); nn = np.minimum(np.sqrt(1 + G(sl, 4) ** 2), 4.); T = np.maximum(T, base - .5 * nn) + r * 1.3 * nn - 6.2 * (1 - r)
    # the bed of a fall or a stream
    q = w.seg; o = (q[:, 0] > X.min() - 12) & (q[:, 0] < X.max() + 12) & (q[:, 1] > Z.min() - 12) & (q[:, 1] < Z.max() + 12)
    if o.any():
        from scipy.spatial import cKDTree
        d, i = cKDTree(q[o][:, :2]).query(np.stack([X.ravel(), Z.ravel()], 1), distance_upper_bound=14); d = np.where(np.isfinite(d), d, 99).reshape(X.shape) + .9 * f(7, 8, 2); i = np.minimum(i, o.sum() - 1).reshape(X.shape); hw, fa = q[o][i, 2], q[o][i, 3]
        T = T - np.where(fa > .5, 2.4, .9) * (1 - sm(hw * .7, hw * 1.5 + 2.6, d))
    # inside a neighbouring piece it stays under that piece's turf
    t = ndi.minimum_filter(w.cut(np.where(w.top > w.H - .5, w.top, 9e3), X, Z), 5); T = np.where(t < 4e3, np.minimum(T, t - 1.2), T)
    want = (r > .02) | (T > lin - 1.5); return T, base, lin, r, fl, E, want


def low_of(w, x, z):
    """the land as `place` leaves it"""
    return w.cut(w.H, x, z) - w.cut(inner(w), x, z)


_IN = {}


def inner(w):
    """metres the land goes down under the skin, where the skin is sure to cover it: the inside of the bare rock, a cell from its edge; LOW metres square to the face"""
    if "a" not in _IN:
        a = np.clip(w.R * 4 - 3, 0, 1) * ~ndi.binary_dilation(w.top > w.H - .5, iterations=2) * LOW * np.minimum(np.sqrt(1 + (np.square(np.gradient(w.H, CELL)[0]) + np.square(np.gradient(w.H, CELL)[1]))), 3.2)
        _IN["a"] = G(ndi.grey_closing(a, 3), .6) * (w.top < w.H - .5)                      # no single cell is left standing as a spike
    return _IN["a"]


def build(w, name, dens, guano, log=print):
    import torch

    import crag
    import forms
    import make
    import massif as M
    import strata as X_
    from geo import ss
    from strata import T as t_
    t0 = time.time(); cx, cz, rock, scarps = w.tiles[name]; o_ = json.loads(os.environ.get("CRUST_TRY", "{}")); dens = dens * o_.get("dens", 1.); h, st, m = .42 if dens > 1.2 else .6 if dens > .7 else .75, .5, 3.; n = int((TILE + 2 * m) / st) + 1; lo = np.array([cx - TILE / 2 - m, -cz - TILE / 2 - m]); x, y = np.meshgrid(lo[0] + np.arange(n) * st, lo[1] + np.arange(n) * st, indexing="ij")
    T, base, lin, r, fl, E, want = shape(w, x, y); gone = ndi.distance_transform_edt(~want) * st
    if not want.any() or (T > lin - .3).sum() * st * st < 60:
        return None
    use = gone < 6; z0, z1 = float(T[use].min()) - 9, float(T[use].max()) + 6; T_ = np.where(gone < 12, T, z0 - 5)

    class Skin(crag.Crag):
        def S(s, p):
            d = s.S0(p); d = d + .030 * s.N.fbm(p * 1.9, 3, 90) * 2 * ss(.6, .1, d.abs()); d = torch.maximum(d, -(s.M(p) + THICK)); i, j = s.A_.i(p[:, 0], p[:, 1]); d = torch.maximum(d, s.A_.a[i, j])
            return torch.maximum(d, torch.maximum((p[:, 0] - (cx)).abs(), (p[:, 1] + cz).abs()) - (TILE / 2 + 1.5))
    sd = forms.solid(T_, lo, st, z0, z1, 1.0 if z1 - z0 > 170 else .5); flows_ = [(q[1], *q[2:]) for q in fl]; K = Skin(sd, flows_, 4141, zmin=z0 - 50, scale=o_.get("scale", .6), col=.85, cleft=o_.get("cleft", .9), seam=o_.get("seam", 2.2), facets=o_.get("facets", "soft"), dev=o_.get("dev", 3.)); K.A_ = M.Map(gone - 7., lo, st); K.fine, K.big = K.fine * o_.get("fine", .1), K.big * o_.get("big", .45); K.flat = o_.get("flat", .8)
    K.crease = o_.get("crease", .92 if dens > 1.6 else .8); K.C = X_.Contacts(lo, st, t_(np.concatenate([E, np.full((1, *E.shape[1:]), 9e3, "f4")]))); K.Cm = M.Map(np.concatenate([np.full((1, *E.shape[1:]), -99.), E, np.full((1, *E.shape[1:]), 9e3)]), lo, st)
    ln = [np.random.default_rng(q[0]) for q in fl] + [np.random.default_rng(1)]; a = np.array([(r_.uniform(0, 6.28), r_.uniform(.05, .2)) for r_ in ln]); K.lean = t_(np.stack([np.cos(a[:, 0]) * a[:, 1], np.sin(a[:, 0]) * a[:, 1]], 1)); K.z0 = t_(np.array([z0] + [q[1] for q in fl]))
    b = make.Build(name, 4141); b.ground = None; ground = lambda x_, y_: low_of(w, np.asarray(x_), -np.asarray(y_))  # noqa: E731
    P, Q = X_.contour(K.S, np.array([*lo, z0]), np.array([lo[0] + TILE + 2 * m, lo[1] + TILE + 2 * m, z1]), h, log=lambda *a: None); F = X_.tris(P, Q); P, F, _ = X_.biggest(P, F, 400); F = M.crumbs(P, F, 500)

    def hidden(P, F):
        lowest = np.concatenate([ground(q[:, 0], q[:, 1]) for q in np.array_split(P, max(1, len(P) // 400000))]); o = P[:, 2] < lowest - .8; e = np.abs(P[:, :2] - np.array([cx, -cz])).max(1) > TILE / 2 + 1.0; return o[F].all(1) | e[F].all(1)
    hid = hidden(P, F); p = P[F[~hid]]; area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2; n0 = len(F); dense = P[np.unique(F[~hid])] if (~hid).any() else P[:0]
    if area < 60:
        return None
    t1 = time.time(); goal = max(area * dens, 1500); want_ = goal / max(1 - hid.mean(), .15)
    if len(F) > want_:
        for g in (1, 2, 4, 6):
            if len(F) > 1.05 * want_:
                P, F = M.fs.simplify(P, F, target_reduction=1 - want_ / len(F), agg=g); P, F = np.asarray(P, "f4"), np.asarray(F, "i4")
        ar = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1); F = F[ar > 1e-8]
    F = F[~hidden(P, F)]; F = M.crumbs(P, F, 24); u, inv = np.unique(F, return_inverse=True); P, F = P[u], inv.reshape(-1, 3).astype("i4")
    q = b.rng.choice(len(F), min(len(F), 20000), replace=False); nn = np.cross(P[F[q, 1]] - P[F[q, 0]], P[F[q, 2]] - P[F[q, 0]]); nn = nn / np.maximum(np.linalg.norm(nn, axis=1), 1e-9)[:, None]; c = P[F[q]].mean(1)
    if (K.S(t_(c + .4 * nn)) < K.S(t_(c - .4 * nn))).float().mean() > .5:                          # the normals look out of the rock
        F = F[:, ::-1].copy()
    M.dress(K, b, P, F, dict(guano=guano, green=.55, gold=.22, pale=.03, mauve=.20, ochre=.20, wet=.55, tone=.62, tide=True), ground)
    b.plants += M.turf(K, b, dense, b.rng, g=.8, cover=.92, thick=1.3, steep=1.2, ground=ground, lean=.9, rough_=1.7)
    if os.environ.get("CLIFFS_LOOK"):
        for q in b.parts:
            q["P"] = q["P"] - t_(np.array([cx, -cz, 0.]))
        mz = float(np.median(T[want])); a_ = np.gradient(G(base, 20)); u = -np.array([a_[0][n // 2, n // 2], a_[1][n // 2, n // 2]]); u = u / max(np.hypot(*u), 1e-6); g_ = lambda x_, y_: ground(np.asarray(x_) + cx, np.asarray(y_) - cz); cams = []  # noqa: E731
        for r_, t in ((190, .4), (170, -.6), (80, .1)):
            c, v = np.cos(t), np.sin(t); e = np.array([u[0] * c - u[1] * v, u[0] * v + u[1] * c]) * r_; cams.append(((*e, max(float(g_(e[:1], e[1:])[0]) + 8, mz + 5)), (0., 0., float(g_([0.], [0.])[0])), 50))
        if o_.get("cams"):                                                       # [eye x, z, height, aim x, z, height, lens] in the world's own metres
            cams = [((e[0] - cx, cz - e[1], e[2]), (e[3] - cx, cz - e[4], e[5]), e[6]) for e in o_["cams"]]
        M.look(b, cams, g_); return area
    for q in b.parts:
        q["P"] = q["P"] - t_(np.array([cx, -cz, 0.]))
    b.plants = [(v[0], round(v[1] - cx, 2), round(v[2] + cz, 2), *v[3:]) for v in b.plants]; b.write(); torch.mps.empty_cache(); log(f"{name} at {cx:.0f}, {cz:.0f}: {area:.0f} m2, {n0 / 1e6:.2f} M -> {len(F) / 1e3:.0f} k triangles, {t1 - t0:.0f} + {time.time() - t1:.0f} s", flush=True)
    return area


def of(x, z):
    for a in AREAS.values():
        if a[0] <= x <= a[1] and a[2] <= z <= a[3]:
            return a
    return list(AREAS.values())[1]


def main():
    a = sys.argv[1:]; only = a[a.index("--only") + 1:] if "--only" in a else None; todo = [q for q in a if q in ("plan", "build", "place")] or ["plan", "build", "place"]
    if "plan" in todo:
        plan()
    if "build" in todo:
        w = World(); t0 = time.time()
        size = {k: 0. for k in AREAS}; most = dict(zip(AREAS, (300., 60., 80.)))                                    # MB: the disk is short; the home bay from the harbour outwards, elsewhere the worst cones first (order of the plan)
        for n in only or sorted(w.tiles, key=lambda k: np.hypot(w.tiles[k][0] - 200, w.tiles[k][1] + 2200) if of(*w.tiles[k][:2])[4] > 1 else 1e5):
            f = os.path.join(KIT, n + ".glb"); q = of(*w.tiles[n][:2]); a_ = [k for k, v in AREAS.items() if v is q][0]
            if size[a_] > most[a_] and not only:
                continue
            if only or not (os.path.exists(f) and (n not in w.redo or os.path.getmtime(f) > os.path.getmtime(PLAN))):
                d = np.hypot(w.tiles[n][0] - 200, w.tiles[n][1] + 2200); build(w, n, q[4] * (np.clip(1100 / d, .4, 2.) * np.clip(1900 / d, 1.2, 2.5) if q[4] > 1 else 1.3), q[6])          # finest round the harbour
            size[a_] += os.path.getsize(f) / 1e6 if os.path.exists(f) else 0
        print({k: round(v) for k, v in size.items()}, "MB")
        print("built in", round(time.time() - t0), "s")
    if "place" in todo:
        place(only)


def spikes(H, free, by=1.):
    """metres to take off every point that stands like a spike over the ground round it: over 7 of its 8 neighbours by 4 m, over 6 by 5 m, or over 3 of the 4 next ones by 5 m (times `by` on a coarser map); down to the middle one of the eight"""
    h = H.copy(); o = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
    for k in range(8):
        q = np.stack([np.roll(h, v, (0, 1)) for v in o]); d = h - q; m = (((d > 4 * by).sum(0) >= 7) | ((d > 5 * by).sum(0) >= 6) | ((d[[n for n, v in enumerate(o) if 0 in v]] > 5 * by).sum(0) >= 3)) & free; n = int(m.sum())
        if k in (0, 7):
            print("  spikes", "found" if not k else "left after 7 rounds", n, flush=True)
        if not n or k == 7:
            break
        h = np.where(m, np.minimum(h, np.sort(q, 0)[4]), h)
    return H - h


def place(only=None):
    w = World(); f = W_("cliff_placements.json"); J = json.load(open(f)); A = [p for p in J["placements"] if p["set"] != "crust"]; got = [n for n in w.tiles if os.path.exists(os.path.join(KIT, n + ".glb")) and (not only or n in only)]
    A += [dict(piece=n, x=w.tiles[n][0], z=w.tiles[n][1], base=0., yaw=0., scale=1., sink=0., set="crust") for n in got]
    have = np.zeros(w.H.shape, bool)
    for n in got:
        x, z = w.tiles[n][:2]; j0, i0 = (int(np.ceil(v)) for v in C.ij(x - TILE / 2, z - TILE / 2)); j1, i1 = (int(np.ceil(v)) for v in C.ij(x + TILE / 2, z + TILE / 2)); have[j0:j1, i0:i1] = True
    import world
    import buried
    keep = {}; low = inner(w) * have; free = ~world.houses(12.) & (w.top < w.H - .3) & (w.H > 2)
    for x, z, *_ in buried.spots():                                               # nothing that stands on a height loses it
        j, i = (int(round(v)) for v in C.ij(x, z)); free[max(0, j - 2):j + 3, max(0, i - 2):i + 3] = False
    sp = spikes(w.H - low, free)
    low = low + sp; new = np.round((w.H - low) * 32) / 32; i = np.nonzero((low > .02).ravel())[0]; keep.update(i8129=i, old8129=w.H.ravel()[i], new8129=new.ravel()[i]); H4 = undo(C.read_r16(W_("Heightmap_4033.r16")), "4033"); n = H4.shape[0]; g = np.arange(n) * (N - 1) / (n - 1)
    gg = np.meshgrid(g, g, indexing="ij"); l4 = ndi.map_coordinates(ndi.minimum_filter(low - sp, 3), gg, order=1); k = np.round(g).astype(int); l4 = l4 + spikes(H4 - l4, ndi.minimum_filter(free, 5)[np.ix_(k, k)], 1.6); n4 = np.round((H4 - l4) * 32) / 32; i = np.nonzero((l4 > .02).ravel())[0]; keep.update(i4033=i, old4033=H4.ravel()[i], new4033=n4.ravel()[i])
    np.savez_compressed(UNDO, **keep); C.write_r16(W_("Heightmap_8129.r16"), new); C.write_r16(W_("Heightmap_4033.r16"), n4); world.png16(W_("Heightmap_8129.png"), new); world.png16(W_("Heightmap_4033.png"), n4)
    import placements; J["placements"] = placements.seat(new, n4, A); J["counts"] = {}
    for p in A:
        J["counts"][p["piece"]] = J["counts"].get(p["piece"], 0) + 1
    json.dump(J, open(f + ".tmp", "w"), separators=(",", ":")); os.replace(f + ".tmp", f); print(len(got), "pieces of skin placed; ground let down on", round(len(keep["i8129"]) * CELL ** 2 / 1e4), "ha")


if __name__ == "__main__":
    main()

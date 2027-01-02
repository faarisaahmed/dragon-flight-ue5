"""Real relief for the land's own bare rock: where the height map is too steep for soil and no piece of the kit stands on it, the painted surface gets a skin of broken basalt: the same lava pile as the
walls, parted into beds and cut by upright joints into blocks (beds.py), one mesh for every 180 m of ground. On the green hills behind the bays single flows come out as short broken scarps. Thick turf lies on
the ledges, fallen blocks under the faces. Nothing of it comes nearer than 5 m to a house (near.py has the footprints and the check).

    bl.py --cmd python3 cliffs/crust.py [plan|more|build|rows|place] [--only name ...]        after terrain/placements.py, before fallpath.py, waters.py, world.py masks, scenes/plots.py
    bl.py --cmd bash cliffs/skin.sh                                                           all tiles, a few to a process

 plan    where rock is wanted -> _cache/terrain/crust_plan.npz and the list of tiles
 more    adds tiles where the cameras of the scenes see bare steep ground; where the land was let down before is kept (Rlow), so the height maps stay as they are
 build   Data/Photoreal/Cliffs/crust_<i>_<j>.glb  (tiles that are already newer than the plan are kept)
 rows    the tiles into cliff_placements.json as set `crust` (x, z = middle of the tile, base 0, yaw 0: heights are the world's). Touches no height map: the one to use after `more` and `build`
 place   the same, and lets the ground under the skin down by LOW metres in both height maps. A second run puts the old ground back first (_cache/terrain/crust_undo.npz). Not after paths and plots are laid
CRUST_TRY='{"size": 1.5, ...}' with CLIFFS_LOOK=<folder> draws quick pictures of one tile with other values (size, h, cover, loss, noise, step, bay) and writes no .glb.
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
KIT = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs"); OUT = os.environ.get("CRUST_OUT")                # OUT: a folder for trial tiles (scene.py --crust looks at them)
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


# beyond the plan's own areas: what the scenes look at. x, z, heading, half angle, how far, height of the eye (below 3: over the ground)
GREEN = ("crust_90_34",)                                                                  # stays a green hillside: with rock on it, scene 4 had a field of standing blocks there
VIEWS = {"birds": (-6150., -16172., 326., 34., 1500., 92.), "camp": (4252., 6957., 266., 33., 900., 1.9), "nets": (4236.6, 6958.2, 254., 35., 900., 1.5), "lane": (13152., 17712., 317., 34., 900., 1.6), "flight": (-45., -1335., 27., 38., 1900., 126.), "farms": (330., -1490., 36., 33., 1600., 158.), "harbour": (57., -2284., 341., 33., 1100., 2.5)}


def more(least=500.):
    """tiles for the steep bare ground that is left in the scenes' views and fills more than `least` pixels of a picture 1920 wide. The height maps are not touched: there the skin stands on the land (`Rlow` in the plan says where the land was let down for it)"""
    import buried
    import tents
    import world
    z = np.load(PLAN); R0, free0, Rlow = (z[k].astype("f4") / 255 for k in ("R", "free", "Rlow" if "Rlow" in z.files else "R")); old = json.loads(str(z["old"])) if "old" in z.files else json.loads(str(z["tiles"])); have = {f[:-4] for f in os.listdir(KIT) if f.startswith("crust_") and f.endswith(".glb")}; old = {n: v for n, v in old.items() if n in have}
    H = undo(C.read_r16(W_("Heightmap_8129.r16")), "8129"); A = [p for p in json.load(open(W_("cliff_placements.json")))["placements"] if p["set"] != "crust"]; W = json.load(open(W_("World.json"))); g = H.copy()
    for ax in (0, 1):
        g = .2 * np.roll(g, 1, ax) + .6 * g + .2 * np.roll(g, -1, ax)
    s = np.hypot(*np.gradient(g, CELL)).astype("f4"); top = tents.cover(H, A, 0, True); cov = ndi.binary_closing(top > H - .5); off = world.houses(6.)
    for x, z_ in [(p["x"], p["z"]) for p in W["village"]] + [nd[:2] for st_ in json.load(open(W_("Settlements.json")))["settlements"] for nd in st_["paths"]["nodes"]] + [q[:2] for q in buried.spots()]:
        j, i = (int(round(v)) for v in C.ij(x, z_)); off[max(0, j - 1):j + 2, max(0, i - 1):i + 2] = True
    near = ndi.distance_transform_edt(~off).astype("f4") * CELL; big_ = np.maximum(H, top)
    bare = (s > 1.0) & ~cov & (H > 2) & (near > 1); bare = ndi.binary_closing(bare, iterations=1) & ~cov; lb, n = ndi.label(bare); bare &= np.bincount(lb.ravel())[lb] >= 4; R = np.clip(G(ndi.binary_dilation(bare, iterations=1).astype("f4"), .8) * 1.35, 0, 1) * sm(3, 9, near) * sm(3.5, 8, H) * (.16 + .84 * sm(1.2, 1.6, ndi.maximum_filter(s, 3)))                # below 50 degrees single outcrops in the grass, from 55 on rock
    q = segments(W); w_ = np.ones(H.shape, bool); j, i = C.ij(q[:, 0], q[:, 1]); w_[np.clip(j.round().astype(int), 0, N - 1), np.clip(i.round().astype(int), 0, N - 1)] = False; R *= sm(3, 9, ndi.distance_transform_edt(w_) * CELL); k = int(np.ceil(S / TILE)); c = ((np.arange(N) * CELL) // TILE).astype(int); tot, px = np.zeros((2, k + 1, k + 1)); J, I = np.nonzero(R > .35); np.add.at(tot, (c[J], c[I]), (np.sqrt(1 + np.minimum(s, 4) ** 2) * CELL ** 2)[J, I]); T = dict(old); gy, gx = np.gradient(g, CELL)
    for name, (x, z_, hd, half, far, eye) in VIEWS.items():                      # how large it is in the picture: cells that face the eye with nothing higher between
        dx, dz = I * CELL - S / 2 - x, J * CELL - S / 2 - z_; d = np.hypot(dx, dz); m = (d < far) & (np.abs((np.degrees(np.arctan2(dx, -dz)) - hd + 180) % 360 - 180) < half); j, i, dx, dz, d = J[m], I[m], dx[m], dz[m], d[m]; u, v = C.ij(x, z_); e = eye + (H[int(round(u)), int(round(v))] if eye < 3 else 0); hh = H[j, i] + 1.5; ok = np.ones(len(j), bool)
        for t in np.linspace(.03, .97, 90):
            ok &= (d * (1 - t) < 12) | (big_[np.round(u + (j - u) * t).astype(int), np.round(v + (i - v) * t).astype(int)] < e + (hh - e) * t + 1.)
        q = np.maximum(-(-gx[j, i] * dx - gy[j, i] * dz + (hh - e)) / np.sqrt(d * d + (hh - e) ** 2), 0) * CELL ** 2 * (1500. / d) ** 2; np.add.at(px, (c[j[ok]], c[i[ok]]), q[ok]); print(name, "bare rock in the picture", round(float(q[ok].sum())), "pixels")
    for a, b in np.argwhere((px > least) & (tot > 250)):
        T.setdefault(f"crust_{b}_{a}", [round((b + .5) * TILE - S / 2, 1), round((a + .5) * TILE - S / 2, 1), round(float(tot[a, b])), round(float(px[a, b]))])
    for n in GREEN:
        T.pop(n, None)
    on, was = np.zeros((2, k + 1, k + 1), bool)
    for n in T:
        on[int(n.split("_")[2]), int(n.split("_")[1])] = True; was[int(n.split("_")[2]), int(n.split("_")[1])] = n in old
    on, was = on[c][:, c], was[c][:, c]; new = on & ~was; by = ndi.distance_transform_edt(~new) * CELL < 18 if new.any() else new; edge = sm(2, 16, ndi.distance_transform_edt(on).astype("f4") * CELL); hill = was | by; free = edge * sm(4, 11, near) * sm(6, 14, H) * sm(.25, .45, s); Rn = np.where(was & ~by, R0, np.maximum(R * edge, R0 * was)); fn = np.where(was & ~by, free0, np.where(hill, np.maximum(free0, free), free * .7))
    np.savez_compressed(PLAN, R=(Rn * 255).astype("u1"), free=(np.clip(fn, 0, 1) * 255).astype("u1"), Rlow=(Rlow * 255 + .5).astype("u1"), tiles=json.dumps(T), redo=json.dumps(list(T)), old=json.dumps(old)); print(len(old), "tiles stay,", len(T) - len(old), "new:", {n: v for n, v in T.items() if n not in old})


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
        s.H = undo(C.read_r16(W_("Heightmap_8129.r16")), "8129"); z = np.load(PLAN); s.R, s.free, s.Rlow = (z[k].astype("f4") / 255 for k in ("R", "free", "Rlow" if "Rlow" in z.files else "R")); s.tiles, s.redo = json.loads(str(z["tiles"])), json.loads(str(z["redo"]))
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


def DISC(k):
    g = np.arange(-k, k + 1); return g[:, None] ** 2 + g ** 2 <= k * k + 1


def whole(r, st, hole=420., isle=130.):
    """the skin's own outline: no holes of turf in it smaller than `hole` m2 (a ring of rock with a pit in the middle is nothing that nature makes), no rags of it smaller than `isle` m2"""
    on = r > .35; lb, n = ndi.label(~on); a = np.bincount(lb.ravel()) * st * st; edge = np.unique(np.r_[lb[0], lb[-1], lb[:, 0], lb[:, -1]]); fill = ~on & (a[lb] < hole) & ~np.isin(lb, edge)
    lb, n = ndi.label(on | fill); a = np.bincount(lb.ravel()) * st * st; edge = np.unique(np.r_[lb[0], lb[-1], lb[:, 0], lb[:, -1]]); rag = ndi.binary_dilation((lb > 0) & (a[lb] < isle) & ~np.isin(lb, edge), iterations=3)
    return np.where(rag, 0., np.maximum(r, G(fill.astype("f4"), 1.) * 1.1)).clip(0, 1).astype("f4")


def panels(X, Z, a, b, turn, seed):
    """a number between -1 and 1 for every cell of an uneven, turned lattice of a x b metres, the same wherever one looks from"""
    c, v = np.cos(turn), np.sin(turn); u, v = (X * c + Z * v) / a, (-X * v + Z * c) / b; i, j = np.floor(u).astype("i8"), np.floor(v).astype("i8"); best, out = np.full(X.shape, 1e9), np.zeros(X.shape, "f4")

    def h(i, j, k):
        q = (i * 73856093 ^ j * 19349663 ^ (seed + k) * 83492791) & 0xFFFFFFFF; q = (q ^ (q >> 15)) * 2246822519 & 0xFFFFFFFF; q = (q ^ (q >> 13)) * 3266489917 & 0xFFFFFFFF; return ((q ^ (q >> 16)) & 0xFFFFFF) / 16777216.
    for p in (-1, 0, 1):
        for q in (-1, 0, 1):
            d = (u - i - p - .1 - .8 * h(i + p, j + q, 0)) ** 2 + (v - j - q - .1 - .8 * h(i + p, j + q, 1)) ** 2; m = d < best; best = np.where(m, d, best); out = np.where(m, h(i + p, j + q, 2) * 2 - 1, out)
    return out.astype("f4")


def opts(name):
    """values for trying out (CRUST_TRY), and what single tiles have of their own (local.py)"""
    import local
    return {**local.TILES.get(name, {}), **json.loads(os.environ.get("CRUST_TRY", "{}"))}


def shape(w, x, y, o_={}):
    """height of the skin over the plan (x, y Blender axes), the land it stands on, its flows and their contacts"""
    from splat import noise
    X, Z = x.astype("f4"), (-y).astype("f4"); f = lambda wl, k, o=2: noise(X, Z, wl, 5100 + k, o)  # noqa: E731
    base = w.cut(w.H, X, Z, 3); lin = w.cut(w.H, X, Z); R = w.cut(w.R, X, Z); fr = w.cut(w.free, X, Z); off = w.flows.offset(X, Z, w.cut(np.minimum(w.sea, 1200), X, Z)); gx, gy = np.gradient(G(base, 6), x[1, 0] - x[0, 0]); sl = np.hypot(gx, gy); import near; gap = np.minimum(near.room(X, Z, lin, sl, low_of(w, X, Z)), near.paths(X, Z) + 3.5 + 20. * sm(.70, .95, sl))          # no rock within 2 m of a path either, but where one is drawn across a steep face the face stays rock
    off = off - 15. * f(260, 21, 1) - 3. * f(85, 22, 1)                            # the pile is broken into parts that dip 4 to 12 degrees, each its own way
    R = np.maximum(R, sm(1., 1.3, sl) * sm(2.6, 4., gap) * (near.clear(X, Z) < 13) * (lin > 6))            # a steep face close over a house is rock too
    for x_, z_, r_ in o_.get("off", []):                                          # a place where this tile shall have no rock: x, z, radius
        k_ = sm(r_, r_ + 5., np.hypot(X - x_, Z - z_)); R, fr = R * k_, fr * k_
    fl = pile(float((base + off).min()) - 26, float((base + off).max()) + 30); E = np.stack([q[1] - off + 2.2 * noise(X, Z + 71. * (q[0] // 8), 46, 5200 + q[0] % 97, 2) + .9 * noise(X, Z, 9, 5300 + q[0] % 97, 2) for q in fl])
    for k in range(1, len(E)):
        E[k] = np.maximum(E[k], E[k - 1] + 1.2)
    # every bed a riser and a ledge that comes and goes; where there is little rock it stays low and broken (`much`): a small outcrop 8 m high looked like a tower
    E_ = np.concatenate([np.full((1, *base.shape), -60., "f4"), E]); k = np.clip((base[None] >= E_).sum(0) - 1, 0, len(E_) - 2); a = np.take_along_axis(E_, k[None], 0)[0]; h = np.take_along_axis(E_, k[None] + 1, 0)[0] - a; u = np.clip((base - a) / h, 0, 1); idx = np.array([-1] + [q[0] for q in fl])[k]
    q1, q2 = noise(X + 41. * idx, Z - 23. * idx, 38, 5401, 2), noise(X - 17. * idx, Z + 61. * idx, 62, 5402, 2); b = np.clip(.60 + .16 * q1, .3, .85); g = np.where(u < b, .20 * u / b, .20 + .80 * (u - b) / (1 - b)); st_ = x[1, 0] - x[0, 0]; much = .18 + .82 * sm(.42, .80, G((R > .4).astype("f4"), 7. / st_)); k_ = o_.get("step", 2.0) * much; T = base + np.clip((g - u) * h * np.clip(.80 + .6 * q2, 0, 1.1) * k_, -3.2 * k_, 3.2 * k_)
    # gullies down it and noses between them
    T = T + much * sm(.7, 1.3, sl) * (2.2 * f(34, 1, 2) + .8 * f(12, 2, 2) - 2.6 * np.clip(1 - np.abs(f(58, 3, 2)) / .16, 0, 1) * sm(-.2, .3, f(120, 4, 1)))
    # buttresses and bays between master joints 7 to 14 m apart: each part of the face stands a little before or behind its neighbour
    T = T + much * sm(.6, 1.1, sl) * (panels(X, Z, 13., 8., .5, 5501) * o_.get("bay", 2.6) + panels(X, Z, 6.5, 4.5, 1.1, 5502) * o_.get("bay", 2.6) * .45) * np.clip(sl, 1, 2.2)
    # its edge against the turf: tongues of grass run up into it, ribs of rock come out below
    v = .28 * f(26, 5, 2) + .20 * f(8, 6, 2) + .10 * f(2.6, 7, 2) + .10 * (q1 > .1) * (u > b); v = np.where(v > 0, v * np.maximum(fr, sm(.1, .5, R)), v * (1 - .75 * sm(.8, 1., R))); e = np.maximum(R + v, .66 * sm(1.1, 1.45, sl) * sm(.25, .5, R)); r = whole(sm(.34, .62, e), x[1, 0] - x[0, 0], isle=380.); r = np.minimum(r, G(ndi.grey_opening(r, footprint=DISC(5)), 1.)); r = r * sm(4.6, 6.6, gap); nn = np.minimum(np.sqrt(1 + G(sl, 4) ** 2), 4.)
    rise = 1.1 * sm(.60, 1.0, sl) - 1.1 * (1 - sm(.42, .78, sl)); T = np.maximum(T, base - .5 * nn) + r * rise * nn - 6.2 * (1 - r); T = np.minimum(T, ndi.grey_opening(T, footprint=DISC(5)) + .35)            # it dives under the turf where the hill rounds off to its crest; nothing of it is narrower than 5 m
    # the bed of a fall or a stream
    q = w.seg; o = (q[:, 0] > X.min() - 12) & (q[:, 0] < X.max() + 12) & (q[:, 1] > Z.min() - 12) & (q[:, 1] < Z.max() + 12)
    if o.any():
        from scipy.spatial import cKDTree
        d, i = cKDTree(q[o][:, :2]).query(np.stack([X.ravel(), Z.ravel()], 1), distance_upper_bound=14); d = np.where(np.isfinite(d), d, 99).reshape(X.shape) + .9 * f(7, 8, 2); i = np.minimum(i, o.sum() - 1).reshape(X.shape); hw, fa = q[o][i, 2], q[o][i, 3]
        T = T - np.where(fa > .5, 2.4, .9) * (1 - sm(hw * .7, hw * 1.5 + 2.6, d))
    # inside a neighbouring piece it stays under that piece's turf
    t = ndi.minimum_filter(w.cut(np.where(w.top > w.H - .5, w.top, 9e3), X, Z), 5); T = np.where(t < 4e3, np.minimum(T, t - 1.2), T)
    # what stands out of the ground as a small group by itself goes: on a green slope it looks like standing stones
    out = T > low_of(w, X, Z) + .7; st = x[1, 0] - x[0, 0]; lb, n = ndi.label(ndi.binary_opening(out, iterations=2)); ar = np.bincount(lb.ravel()) * st * st; edge_ = np.unique(np.r_[lb[0], lb[-1], lb[:, 0], lb[:, -1]]); big = (lb > 0) & ((ar[lb] > 300) | np.isin(lb, edge_)); gone_ = out & (ndi.distance_transform_edt(~big) * st > 5.) & (r > 0); T = np.where(gone_ & (T < t), np.minimum(T, base - 2.5), T); r = np.where(gone_, 0, r) if gone_.any() else r
    want = (r > .02) | (T > lin - 1.5)
    # no block stands up off a crest like a tooth or a turret: over the rounded form (what a disc of 4 m fits under) there is room for a step of rock, more on a steep face, hardly any where the hill turns level. In the home bay only: on the camp's low slopes, where the blocks are half as large again, it left shards
    crest = np.full_like(T, 9e3)
    if of(float(X.mean()), float(Z.mean()))[4] > 1:
        kit_ = sm(11., 6., ndi.distance_transform_edt(w.cut((w.top > w.H - .5).astype("f4"), X, Z) < .5) * st)          # the crest rule not beside a piece of the kit: there broken rock has to cover its square end
        for d in (3.5, 6.):                                                          # nor the form itself: a point higher than all eight places round it comes down to a step over the highest of them
            k = int(round(d / st)); q = [(a * k, b * k) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]; e_ = np.pad(T, k, mode="edge"); T = np.minimum(T, np.max([e_[k + a:k + a + T.shape[0], k + b:k + b + T.shape[1]] for a, b in q], 0) + .6)
        op = ndi.grey_opening(T, footprint=DISC(int(round(4. / st)))); so = ndi.minimum_filter(np.hypot(*np.gradient(G(op, 2), st)), int(round(3. / st)) | 1); crest = op + .75 + .35 * f(5, 9, 2) + .95 * np.clip(so, 0, 2.5) + np.maximum(9. * sm(.95, 1.35, so), 1.8 * kit_)
    return T, base, lin, r, fl, E, want, np.where(t < 4e3, np.minimum(t - .9, crest), crest), gap


def low_of(w, x, z):
    """the land as `place` leaves it"""
    return w.cut(w.H, x, z) - w.cut(inner(w), x, z)


_IN = {}


def inner(w):
    """metres the land goes down under the skin, where the skin is sure to cover it: the inside of the bare rock, a cell from its edge; LOW metres square to the face"""
    if "a" not in _IN:
        a = np.clip(w.Rlow * 4 - 3, 0, 1) * ~ndi.binary_dilation(w.top > w.H - .5, iterations=2) * LOW * np.minimum(np.sqrt(1 + (np.square(np.gradient(w.H, CELL)[0]) + np.square(np.gradient(w.H, CELL)[1]))), 3.2)
        _IN["a"] = G(ndi.grey_closing(a, 3), .6) * (w.top < w.H - .5)                      # no single cell is left standing as a spike
    return _IN["a"]


def sod(K, P, lo, n, g, ground, cover, thick=1.7, lean=.70, steep=.95, rough=1.5):
    """where turf lies on the finished rock: height and signed distance to its border, as plan maps. It leans on the riser behind, 35 degrees at the most, and leaves bare what is too steep, too rough or too small"""
    import massif as M
    from strata import T as t_
    H = M.tops(P, lo, n, g); no = H < -50; H = ndi.grey_closing(np.where(no, -99, H), 3); x, y = np.meshgrid(lo[0] + np.arange(n[0]) * g, lo[1] + np.arange(n[1]) * g, indexing="ij"); gH = ground(x.ravel(), y.ravel()).reshape(x.shape); bare = H > gH + .05; no |= ndi.distance_transform_edt(~ndi.binary_opening(H > gH + .6, iterations=1)) * g > 2.4; H = np.maximum(H, gH)            # the land at its foot belongs to it: earth and turf bank up against the rock
    fb = lambda sc, o, k: K.N.fbm(t_(np.stack([x.ravel() / sc, y.ravel() / sc, np.full(x.size, k * 1.)], 1)), o, 120 + k).cpu().numpy().reshape(x.shape) * 2  # noqa: E731
    env = H.copy()
    for _ in range(int(4.5 / g)):
        for dx, dy, r in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.41), (1, -1, 1.41), (-1, 1, 1.41), (-1, -1, 1.41)):
            env = np.maximum(env, np.roll(env, (dx, dy), (0, 1)) - lean * (.9 + .25 * 0) * g * r)
    low = G(ndi.grey_opening(H, 5), 1.); F = np.minimum(env, low + np.clip(thick * (.75 + .8 * fb(8., 3, 1)), .1, None)); F = np.maximum(G(F, 1.2), np.minimum(H + .05, F)); s = np.hypot(*np.gradient(G(F, 1.2), g))
    on = (F > H - .15) & (H - low < rough) & (s < steep) & (cover + .36 * fb(13., 3, 2) + .2 * fb(3., 2, 3) > .28) & ~no & (bare | ((F > gH + .15) & (ndi.maximum_filter(np.hypot(*np.gradient(G(gH, 3), g)), 5) < .75))); on = ndi.binary_closing(ndi.binary_opening(on, iterations=1), iterations=1); lb, k = ndi.label(on); on &= (np.bincount(lb.ravel()) * g * g)[lb] > 7.
    if not on.any():
        return None
    d, i = ndi.distance_transform_edt(~on, return_indices=True); e = (ndi.distance_transform_edt(on) - d) * g; B = np.where(on, H - 1.6, 0.); F = np.maximum(np.minimum(F, H + .12 + .75 * np.maximum(e, 0)), H + .12); F = np.where(on, F, F[tuple(i)]); B = np.where(on, np.minimum(B, F - 1.6), np.maximum(F - .55, H - .5))             # soil fills all between the sod and the rock: no hollow under it, and past a lip it hangs half a metre at the most
    return F, e, B


def fallen(b, r, gl, free, x, y, st, home, many=1.):
    """blocks that came off: thick under the face, then fewer and larger ones further down, half sunk in the turf; none near houses and paths"""
    import make
    rock = r > .6; d, i = ndi.distance_transform_edt(~rock, return_indices=True); d *= st; up = gl[tuple(i)] - gl; s = np.hypot(*np.gradient(G(gl, 4), st)); reach = 26. if home else 34.
    p = ((r < .2) & (d > .6) & (d < reach) & (up > .25 * d) & (s > .22) & (s < 1.) & (free > .85) & (gl > 3)) * np.exp(-d / 8.); p[:8] = p[-8:] = 0; p[:, :8] = p[:, -8:] = 0; n = b.rng.poisson(min(p.sum() * st * st * (.16 if home else .06) * many, 230 * many))
    if not n or p.sum() <= 0:
        return 0
    q = b.rng.choice(p.size, n, p=(p / p.sum()).ravel()); it = []
    for k in q:
        j, l_ = divmod(int(k), p.shape[1]); size = float(np.clip(b.rng.lognormal(-.35, .75), .25, 3.6)) * (1 + .5 * (d[j, l_] > 12)) * (1. if home else 1.4); it.append(("K", int(b.rng.integers(6)), 260, (x[j, l_] + b.rng.uniform(-.2, .2), y[j, l_] + b.rng.uniform(-.2, .2), gl[j, l_]), size, make.rotm(b.rng, .28), np.array([1., b.rng.uniform(.75, 1.1), b.rng.uniform(.7, 1.15)]), b.rng.uniform(.25, .45)))
    b.stones(it, dict(green=.45, pale=.55, tone=.80)); return n


def build(w, name, dens, guano, log=print):
    import torch

    import beds
    import crag
    import make
    import massif as M
    import strata as X_
    from geo import ss
    from strata import T as t_
    t0 = time.time(); cx, cz, rock, scarps = w.tiles[name]; o_ = opts(name); st, m, wide = .5, 3., 27.; home = AREAS["bay"][4] == of(cx, cz)[4]; size = o_.get("size", 1. if home else 1.5); h = o_.get("h", .27 if dens > 4.4 else .32 if home else .40); n = int((TILE + 2 * (m + wide)) / st) + 1; c = int(wide / st); lo = np.array([cx - TILE / 2 - m - wide, -cz - TILE / 2 - m - wide]); x, y = np.meshgrid(lo[0] + np.arange(n) * st, lo[1] + np.arange(n) * st, indexing="ij")
    T, base, lin, r, fl, E, want, roof, gap = shape(w, x, y, o_); c = slice(c, n - c); gap = gap[c, c]; T, base, lin, r, E, want, roof, x, y = T[c, c], base[c, c], lin[c, c], r[c, c], E[:, c, c], want[c, c], roof[c, c], x[c, c], y[c, c]; lo = np.array([x[0, 0], y[0, 0]]); n = len(x); gone = ndi.distance_transform_edt(~want) * st
    if not want.any() or (T > lin - .3).sum() * st * st < 60:
        return None
    ground = lambda x_, y_: low_of(w, np.asarray(x_), -np.asarray(y_)); gl = ground(x.ravel(), y.ravel()).reshape(x.shape); use = gone < 6; nn = np.minimum(np.sqrt(1 + np.square(np.gradient(G(base, 4), st)).sum(0)), 3.); T = T + sm(.55, .9, r) * np.maximum(gl + np.where(lin - gl > .5, 1.2 * nn + 1.2, sm(.5, .9, np.hypot(*np.gradient(G(base, 4), st))) * (2. * nn + 1.8) - .3) - T, 0); z0, z1 = float(min(T[use].min(), gl[use].min())) - 9, float(T[use].max()) + 7  # noqa: E731
    K = beds.Beds(np.where(gone < 12, T, T.min() - 30).astype("f4"), E, lo, st, [(q[1], *q[2:]) for q in fl], [q[0] for q in fl], 4141, z0, size=size, noise=o_.get("noise", 1.), loss=o_.get("loss", .24), roof=roof, floor=np.minimum(gl, T) - 7., tall=o_.get("tall")); K.crease = o_.get("crease", .86); b = make.Build(name, 4141); b.ground = None; hi = np.array([lo[0] + TILE + 2 * m, lo[1] + TILE + 2 * m, z1]); lo3 = np.array([*lo, z0])
    away = beds.Flat(gap.astype("f4")); wall = (lambda p: torch.maximum(torch.maximum((p[:, 0] - cx).abs(), (p[:, 1] + cz).abs()) - (TILE / 2 + 1.5), 5.6 + .5 * K.N.fbm(p * t_([.5, .5, .5]), 2, 98).abs() - away((p[:, :2] - t_(lo)) / st))) if gap.min() < 9 else (lambda p: torch.maximum((p[:, 0] - cx).abs(), (p[:, 1] + cz).abs()) - (TILE / 2 + 1.5))          # the end of the tile, and no block within 5 m of a house, whatever stands round it
    K.S = lambda p: torch.maximum(K.S0(p), wall(p))
    P, Q = X_.contour(K.S, lo3, hi, h, log=lambda *a: None); g = .4; k = np.ceil((hi[:2] - lo) / g).astype(int) + 1; q = o_.get("cover", .92 if home else .62); q = sod(K, P, lo, k, g, ground, q) if q else None
    if q:
        K.sod = (*(beds.Flat(v) for v in q), lo, g); rock_ = K.S; both = lambda p: torch.minimum(rock_(p), torch.maximum(K.turfed(p), wall(p))); P, Q = X_.contour(both, lo3, hi, h, log=lambda *a: None)  # noqa: E731
    F = X_.tris(P, Q); P, F, _ = X_.biggest(P, F, 400)

    def hidden(P, F):
        lowest = np.concatenate([ground(q[:, 0], q[:, 1]) for q in np.array_split(P, max(1, len(P) // 400000))]); o = P[:, 2] < lowest - .4; e = np.abs(P[:, :2] - np.array([cx, -cz])).max(1) > TILE / 2 + 1.0; return o[F].all(1) | e[F].all(1)

    def isles(P, F, least=4.5):
        """no crumbs: what is left alone by the cut at the ground and is smaller than `least` metres goes"""
        from scipy.sparse import coo_matrix, csgraph
        k, lb = csgraph.connected_components(coo_matrix((np.ones(len(F) * 2, "i1"), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), (len(P), len(P))), directed=False); up = P[:, 2] - np.concatenate([ground(q[:, 0], q[:, 1]) for q in np.array_split(P, max(1, len(P) // 400000))]); a, z = np.full((k, 3), 1e9), np.full((k, 3), -1e9); o = up > 0; np.minimum.at(a, lb[o], P[o]); np.maximum.at(z, lb[o], P[o]); ok = (z - a).max(1) > least; return F[ok[lb[F[:, 0]]]]
    hid = hidden(P, F); p = P[F[~hid]]; area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2; n0 = len(F)
    if area < 60:
        return None
    t1 = time.time(); goal = max(area * o_.get("dens", dens), 1500); want_ = goal / max(1 - hid.mean(), .15)
    if len(F) > want_:
        for g_ in (1, 2, 4, 6):
            if len(F) > 1.05 * want_:
                P, F = M.fs.simplify(P, F, target_reduction=1 - want_ / len(F), agg=g_); P, F = np.asarray(P, "f4"), np.asarray(F, "i4")
        ar = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1); F = F[ar > 1e-8]
    F = isles(P, F[~hidden(P, F)]); u, inv = np.unique(F, return_inverse=True); P, F = P[u], inv.reshape(-1, 3).astype("i4")
    q = b.rng.choice(len(F), min(len(F), 20000), replace=False); nn = np.cross(P[F[q, 1]] - P[F[q, 0]], P[F[q, 2]] - P[F[q, 0]]); nn = nn / np.maximum(np.linalg.norm(nn, axis=1), 1e-9)[:, None]; c = P[F[q]].mean(1); S = both if K.sod else K.S
    if (S(t_(c + .2 * nn)) < S(t_(c - .2 * nn))).float().mean() > .5:                          # the normals look out of the rock
        F = F[:, ::-1].copy()
    if K.sod:                                                                    # one body, two materials: what the sod covers, and the rock
        c = t_(P[F].mean(1)); nn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); nn = nn / np.maximum(np.linalg.norm(nn, axis=1), 1e-12)[:, None]; c = c - .03 * t_(nn); green = ((K.turfed(c) < .02) & (K.S(c) > -.10)).cpu().numpy() & (nn[:, 2] > -.35); import fast
        for _ in range(2):                                                       # no single face of the other kind
            v = np.zeros(len(P), "f4"); np.add.at(v, F.ravel(), np.repeat(green * 2. - 1., 3)); q = v[F].sum(1); green = np.where(np.abs(q) > 6, q > 0, green)
        u, inv = np.unique(F[green], return_inverse=True); p, f = t_(P[u]), t_(inv.reshape(-1, 3).astype("i4"), torch.int32).contiguous()
        if len(u):
            nv = fast.vnormals(p, f) + t_([0., 0., 1.0]); nv = nv / nv.norm(dim=1, keepdim=True); col = t_([.082, .092, .030]) * (1 + .5 * K.N.fbm(p * .5, 4, 130) * 2)[:, None]
            b.parts.append(dict(P=p, N=nv, UV=p[:, :2].clone(), F=f, tint=col, wet=torch.zeros(len(p), device=p.device), mat=torch.full((len(f),), make.NAMES.index("Turf"), device=p.device))); N_ = nv.cpu().numpy(); pick = b.rng.choice(len(u), min(len(u), int(len(u) * .2)), replace=False)
            kinds = ["PL_fescue_clump_a", "PL_fescue_clump_b", "PL_fescue_clump_c", "PL_tussock_dry_a"]; b.plants += [(kinds[b.rng.integers(4)], *(float(v) for v in P[u[i]]), int(b.rng.integers(360)), round(float(b.rng.uniform(.5, 1.05)), 2), *(round(float(v), 2) for v in N_[i])) for i in pick if N_[i, 2] > .8]
        F = F[~green]; u, inv = np.unique(F, return_inverse=True); P, F = P[u], inv.reshape(-1, 3).astype("i4")
    M.dress(K, b, P, F, dict(dict(guano=guano, green=.55, gold=.22, pale=.16, mauve=.12, ochre=.14, wet=.62, tone=.66, tide=True), **o_.get("look", {})), ground)
    q = b.parts[-1]; p, nv = q["P"], q["N"]; ao = sum(torch.cat([K.S(v) for v in (p + nv * d).split(1_500_000)]).clamp(0, d) / d for d in (.35, 1.1, 2.6)) / 3; u = crag._run("cells", p / t_([2.6, 2.6, 2.6]), 555, .9, 0.)[:, 2:3]          # cracks and corners hold dirt, damp and algae; no two faces have weathered alike
    f3 = lambda x, k: K.N.fbm(p * t_(x), 3, k) * 2; run = ss(.05, .75, f3([.55, .55, .035], 561) + .5 * f3([.12, .12, .06], 562)) * (nv[:, 2] < .6); pale = ss(.10, .8, f3([.30, .30, .22], 563) + .35 * f3([1.3, 1.3, 1.1], 564) + .25 * nv[:, 2]) * (1 - run)          # dark where water runs down, grey lichen where it is dry
    tint = q["tint"] * (1 - .58 * run)[:, None]; tint = tint + (t_([.155, .150, .128]) - tint) * (.26 * pale)[:, None]; q["tint"] = (tint * (.34 + .78 * ao.clamp(0, 1)[:, None] ** 1.3) * (.58 + .62 * u)).clamp(min=.018); q["wet"] = torch.maximum(q["wet"], .5 * run)
    fr = w.cut(w.free, x.astype("f4"), -y.astype("f4")); nf = fallen(b, r, gl, np.where(gap > 9, fr, 0), x, y, st, home, o_.get("fallen", 1.))
    for q in b.parts:
        q["P"] = q["P"] - t_(np.array([cx, -cz, 0.])); bad = ~torch.isfinite(q["N"]).all(1); q["N"][bad] = t_([0., 0., 1.]); q["tint"][~torch.isfinite(q["tint"]).all(1)] = .08; q["wet"] = torch.nan_to_num(q["wet"])
        if bad.any() or not torch.isfinite(q["P"]).all():
            print("  not finite: normals", int(bad.sum()), "points", int((~torch.isfinite(q["P"]).all(1)).sum()))
    if os.environ.get("CLIFFS_LOOK"):
        mz = float(np.median(T[want])); a_ = np.gradient(G(base, 20)); u = -np.array([a_[0][n // 2, n // 2], a_[1][n // 2, n // 2]]); u = u / max(np.hypot(*u), 1e-6); g_ = lambda x_, y_: ground(np.asarray(x_) + cx, np.asarray(y_) - cz); cams = []  # noqa: E731
        for r_, t in ((190, .4), (170, -.6), (80, .1)):
            c, v = np.cos(t), np.sin(t); e = np.array([u[0] * c - u[1] * v, u[0] * v + u[1] * c]) * r_; cams.append(((*e, max(float(g_(e[:1], e[1:])[0]) + 8, mz + 5)), (0., 0., float(g_([0.], [0.])[0])), 50))
        if o_.get("cams"):                                                       # [eye x, z, height, aim x, z, height, lens] in the world's own metres
            cams = [((e[0] - cx, cz - e[1], e[2]), (e[3] - cx, cz - e[4], e[5]), e[6]) for e in o_["cams"]]
        print(f"{name}: {area:.0f} m2, {n0 / 1e6:.2f} M -> {sum(len(q['F']) for q in b.parts) / 1e3:.0f} k triangles, {t1 - t0:.0f} + {time.time() - t1:.0f} s", flush=True); M.look(b, cams, g_, sun=o_.get("sun", (-.55, -.6, .62))); return area
    b.plants = [(v[0], round(v[1] - cx, 2), round(v[2] + cz, 2), round(v[3], 2), *v[4:]) for v in b.plants]; make.KIT = OUT or make.KIT; os.makedirs(make.KIT, exist_ok=True); b.write(); torch.mps.empty_cache(); log(f"{name} at {cx:.0f}, {cz:.0f}: {area:.0f} m2, {n0 / 1e6:.2f} M -> {sum(len(q['F']) for q in b.parts) / 1e3:.0f} k triangles, {nf} fallen blocks, {t1 - t0:.0f} + {time.time() - t1:.0f} s", flush=True)
    return area


def of(x, z):
    for a in AREAS.values():
        if a[0] <= x <= a[1] and a[2] <= z <= a[3]:
            return a
    return list(AREAS.values())[1]


def main():
    a = sys.argv[1:]; only = a[a.index("--only") + 1:] if "--only" in a else None; todo = [q for q in a if q in ("plan", "more", "build", "rows", "place")] or ["plan", "build", "place"]
    if "plan" in todo:
        plan()
    if "more" in todo:
        more()
    if "build" in todo:
        w = World(); t0 = time.time()
        size = {k: 0. for k in AREAS}; most = dict(zip(AREAS, (300., 60., 80.)))                                    # MB: the disk is short; the home bay from the harbour outwards, elsewhere the worst cones first (order of the plan)
        for n in only or sorted(w.tiles, key=lambda k: np.hypot(w.tiles[k][0] - 200, w.tiles[k][1] + 2200) if of(*w.tiles[k][:2])[4] > 1 else 1e5):
            f = os.path.join(KIT, n + ".glb"); q = of(*w.tiles[n][:2]); a_ = [k for k, v in AREAS.items() if v is q][0]
            if size[a_] > most[a_] and not only:
                continue
            if only or not (os.path.exists(f) and (n not in w.redo or os.path.getmtime(f) > os.path.getmtime(PLAN))):
                d = np.hypot(w.tiles[n][0] - 200, w.tiles[n][1] + 2200); build(w, n, (6.4 * np.clip(900 / d, .62, 1.2) if q[4] > 1 else 2.0 if any(v[0] <= w.tiles[n][0] <= v[1] and v[2] <= w.tiles[n][1] <= v[3] for v in AREAS.values()) else 3.8), q[6])          # finest round the harbour, and where one stands beside it at the camp and in the lane
            size[a_] += os.path.getsize(f) / 1e6 if os.path.exists(f) else 0
        print({k: round(v) for k, v in size.items()}, "MB")
        print("built in", round(time.time() - t0), "s")
    if "rows" in todo:
        rows()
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


# pieces of the kit set by hand in front of a fault: the square recess in cliff_wall_k above Ketilshofn looked like a doorway (scene 3, top right). A small nose of rock and its rubble close it
COVER = [dict(piece="buttress_a", x=13107., z=17560., base=39., yaw=7., scale=.22, sink=0., set="nose"), dict(piece="talus_fan_a", x=13107., z=17564., base=38.5, yaw=7., scale=.4, sink=0., set="talus")]


def rows():
    """only the list of pieces: tiles that are new, tiles that are gone. The height maps and all that is fitted to them stay as they are (a tile keeps its place whatever its shape)"""
    f = W_("cliff_placements.json"); J = json.load(open(f)); T = json.loads(str(np.load(PLAN)["tiles"])); A = [p for p in J["placements"] if p["set"] != "crust"]; got = [n for n in T if os.path.exists(os.path.join(KIT, n + ".glb"))]; was = {p["piece"]: p for p in J["placements"] if p["set"] == "crust"}
    A += [was.get(n) or dict(piece=n, x=T[n][0], z=T[n][1], base=0., yaw=0., scale=1., sink=0., set="crust") for n in got]; A += [q for q in COVER if not any(p["piece"] == q["piece"] and abs(p["x"] - q["x"]) < .5 and abs(p["z"] - q["z"]) < .5 for p in A)]; J["placements"] = A; J["counts"] = {}
    for p in A:
        J["counts"][p["piece"]] = J["counts"].get(p["piece"], 0) + 1
    json.dump(J, open(f + ".tmp", "w"), separators=(",", ":")); os.replace(f + ".tmp", f); print(len(got), "pieces of skin in the list,", len(set(got) - set(was)), "new,", len(set(was) - set(got)), "gone")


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

"""Closes the trenches behind the crests. conform() holds the height map low under the pieces so that it never comes through a face; behind the crest the map then climbs out of the rock too
late and leaves an open slot. Here the ground under the back of the pieces, which nobody sees, is lifted until the slot is full, as far as it stays under the rock's top and off its face.
bl.py --cmd python3 seal.py   does it to World/Heightmap_8129.r16 and _4033.r16 as they are (placements.py calls seal() itself)"""
import json
import os
import sys
from multiprocessing import get_context

import numpy as np
from scipy import ndimage

import common as C
import slots

CELL = C.CELL
TILE, RIM = 128, 12                                                                   # in cells of the map


def raster(P, box):
    return slots.top(np.zeros((2, 2), np.float32), P, box)[1]


def one(a):
    h, keep, P, x0, z0, c, turns = a
    n = h.shape; box = (x0, x0 + (n[1] - 1) * c, z0, z0 + (n[0] - 1) * c); mesh = raster(P, box); q = (np.arange(mesh.shape[0]) / c)[:, None], (np.arange(mesh.shape[1]) / c)[None]
    yy, xx = np.broadcast_arrays(*q); r = int(np.ceil(c)) - 1; h = h.copy(); at = [np.clip(np.round(np.arange(k) * c).astype(int), 0, s - 1) for k, s in zip(n, mesh.shape)]; was = None
    for _ in range(turns):
        land = ndimage.map_coordinates(h, [yy, xx], order=1); T, fill = slots.trench(land, mesh, deep=1., full=True)
        was = int((fill - land > 2)[T].sum()) if was is None else was
        if not T.any():
            break
        near = ndimage.binary_dilation(T, iterations=3); roof = np.where(T, fill, np.where(mesh > land, mesh - .9, land + np.where(near, 2.5, .4)))
        room = ndimage.minimum_filter(roof, 2 * r + 1)[np.ix_(*at)]; want = ndimage.maximum_filter(np.where(T, fill - .3, -99.), 2 * r + 1)[np.ix_(*at)]
        new = np.where(keep | (h <= .5), h, np.maximum(h, np.minimum(room, want)))
        if np.abs(new - h).max() < .05:
            break
        h = new.astype(np.float32)
    return h, was or 0


def seal(H, places, keep, log=print, area=None, turns=8):
    P = [p for p in places if not p["piece"].startswith(("boulder", "talus"))]; X = np.array([(p["x"], p["z"]) for p in P]); n = H.shape[0]; c = C.S / (n - 1); out = H.copy(); jobs, where = [], []
    for j in range(0, n - 1, TILE):
        for i in range(0, n - 1, TILE):
            a, b, d, e = max(0, j - RIM), min(n, j + TILE + RIM + 1), max(0, i - RIM), min(n, i + TILE + RIM + 1); x0, x1, z0, z1 = d * c - C.S / 2, e * c - C.S / 2, a * c - C.S / 2, b * c - C.S / 2
            if area and not (x1 > area[0] and x0 < area[1] and z1 > area[2] and z0 < area[3]):
                continue
            m = (X[:, 0] > x0 - 200) & (X[:, 0] < x1 + 200) & (X[:, 1] > z0 - 200) & (X[:, 1] < z1 + 200)
            if m.any():
                jobs.append((H[a:b, d:e], keep[a:b, d:e] > 0, [P[k] for k in np.nonzero(m)[0]], x0, z0, c, turns)); where.append((j, i, a, d))
    with get_context("spawn").Pool(6) as pool:
        got = pool.map(one, jobs, chunksize=2)
    for (j, i, a, d), (h, _) in zip(where, got):
        q = h[j - a:j - a + TILE, i - d:i - d + TILE]; out[j:j + q.shape[0], i:i + q.shape[1]] = q
    up = out - H; log(f"  sealed on {n}: {int((up > .3).sum())} cells lifted, by {up[up > .3].mean() if (up > .3).any() else 0:.1f} m on average, most {up.max():.1f}")
    return out


def hole(a):
    """closed hollows with walls in them on one tile (2 m raster): the cells to lift and to what, the pieces that are then under ground, and how many were left because a stream runs in them"""
    h, keep, P, ids, x0, z0, c, core, riv = a
    n = h.shape; mesh = raster(P, (x0, x0 + (n[1] - 1) * c, z0, z0 + (n[0] - 1) * c))[::2, ::2]; land = ndimage.map_coordinates(h, np.meshgrid(np.arange(mesh.shape[0]) * 2 / c, np.arange(mesh.shape[1]) * 2 / c, indexing="ij"), order=1); top = np.maximum(land, mesh)
    F = slots.flood(top); lb, k = ndimage.label((F - top > 1.) & (land > .5)); lift, gone, left = [], [], 0
    if not k:
        return lift, gone, left
    now = land.copy(); jj, ii = np.mgrid[:n[0], :n[1]]; cj, ci = (np.clip(np.round(q * c / 2).astype(int), 0, s - 1) for q, s in zip((jj, ii), mesh.shape)); kc = np.zeros(mesh.shape, bool); kc[cj[keep], ci[keep]] = True
    for m, sl in enumerate(ndimage.find_objects(lb), 1):
        me = lb[sl] == m; y, x = (np.nonzero(me)[q].mean() + sl[q].start for q in (0, 1)); deep = float((F - top)[sl][me].max()); area = me.sum() * 4
        if not (core[0] <= z0 + 2 * y < core[1] and core[2] <= x0 + 2 * x < core[3]) or deep < 5 or area < 30 or area > 7000 or (mesh[sl] > land[sl])[me].mean() < .04 or kc[sl][me].any():
            continue
        if len(riv) and any(0 <= int((q[1] - z0) / 2) < lb.shape[0] and 0 <= int((q[0] - x0) / 2) < lb.shape[1] and lb[int((q[1] - z0) / 2), int((q[0] - x0) / 2)] == m for q in riv):
            left += 1; continue
        d = ndimage.distance_transform_edt(np.pad(me, 1))[1:-1, 1:-1] * 2; to = F[sl] - .3 - np.minimum(.06 * d, 1.6); now[sl] = np.where(me, np.maximum(land[sl], to), now[sl])
    up = now - land > .2; pick = up[cj, ci] & ~keep & (h > .5); lift = [(int(j), int(i), float(now[cj[j, i], ci[j, i]])) for j, i in zip(*np.nonzero(pick))]
    if up.any():
        for p, q in zip(P, ids):
            if p["set"] in ("hero", "tor", "stack", "named_stack", "butte") or not (0 <= (p["z"] - z0) / 2 < up.shape[0] and 0 <= (p["x"] - x0) / 2 < up.shape[1]) or np.hypot(*(np.array(core).reshape(2, 2).mean(1) - (p["z"], p["x"]))) > 700:
                continue
            j, i = int((p["z"] - z0) / 2), int((p["x"] - x0) / 2); r = int(45 * p["scale"]); s = np.s_[max(0, j - r):j + r, max(0, i - r):i + r]
            if not up[s].any():
                continue
            one_ = raster([p], (x0 + 2 * s[1].start, x0 + 2 * min(s[1].stop, up.shape[1]), z0 + 2 * s[0].start, z0 + 2 * min(s[0].stop, up.shape[0])))[::2, ::2]; u = now[s][:one_.shape[0], :one_.shape[1]]; one_ = one_[:u.shape[0], :u.shape[1]]; f = one_ > -50
            if f.any() and (one_ > u + 1.)[f].mean() < .22 and (up[s][:u.shape[0], :u.shape[1]] & f).sum() > .3 * f.sum():
                gone.append(q)
    return lift, gone, left


def pits(H, H4, places, keep, rivers, log=print, area=None):
    """walls that face each other round a hole, as the fitting can leave them: the hole is filled to its lowest rim, both maps, and what is then under ground goes. -> H, H4, places"""
    T, M = 128, 32; n = H.shape[0]; c = CELL; A = [k for k, p in enumerate(places) if not p["piece"].startswith(("boulder", "talus"))]; X = np.array([(places[k]["x"], places[k]["z"]) for k in A]); jobs, at = [], []
    for j in range(0, n - 1, T):
        for i in range(0, n - 1, T):
            a, b, d, e = max(0, j - M), min(n, j + T + M + 1), max(0, i - M), min(n, i + T + M + 1); x0, x1, z0, z1 = d * c - C.S / 2, e * c - C.S / 2, a * c - C.S / 2, b * c - C.S / 2; core = (j * c - C.S / 2, (j + T) * c - C.S / 2, i * c - C.S / 2, (i + T) * c - C.S / 2)
            if area and not (x1 > area[0] and x0 < area[1] and z1 > area[2] and z0 < area[3]):
                continue
            m = np.nonzero((X[:, 0] > x0 - 90) & (X[:, 0] < x1 + 90) & (X[:, 1] > z0 - 90) & (X[:, 1] < z1 + 90))[0]
            if len(m) > 1:
                r = rivers[(rivers[:, 0] > x0) & (rivers[:, 0] < x1) & (rivers[:, 1] > z0) & (rivers[:, 1] < z1)]; jobs.append((H[a:b, d:e], keep[a:b, d:e] > 0, [places[A[k]] for k in m], [A[k] for k in m], x0, z0, c, core, r)); at.append((a, d))
    with get_context("spawn").Pool(6) as pool:
        got = pool.map(hole, jobs, chunksize=2)
    out, gone, left = H.copy(), set(), 0
    for (a, d), (lift, g, l_) in zip(at, got):
        gone |= set(g); left += l_
        for j, i, v in lift:
            out[a + j, d + i] = max(out[a + j, d + i], v)
    up = out - H; g = np.arange(H4.shape[0]) * (n - 1) / (H4.shape[0] - 1); gg = np.meshgrid(g, g, indexing="ij"); lifted = ndimage.map_coordinates((up > .5).astype(np.float32), gg, order=1) > .6; H4 = np.where(lifted, np.maximum(H4, ndimage.map_coordinates(out, gg, order=1)), H4).astype(np.float32)
    B = [k for k, p in enumerate(places) if p["piece"].startswith(("boulder", "talus"))]; q = np.array([(places[k]["z"], places[k]["x"]) for k in B]); q = (q + C.S / 2) / c; u, now = ndimage.map_coordinates(up, q.T, order=1), ndimage.map_coordinates(out, q.T, order=1)
    gone |= {k for k, v, w in zip(B, u, now) if v > 1 and places[k]["base"] - places[k]["sink"] + 2 * places[k]["scale"] < w}
    log(f"  holes between walls: {int((up > .5).sum())} cells filled, {len(gone)} pieces under them taken away, {left} left open because a stream runs through")
    return out, H4, [p for k, p in enumerate(places) if k not in gone]


def riverpoints():
    return np.array([q[:2] for r in json.load(open(os.path.join(C.OUT, "World.json")))["rivers"] for q in r["pts"]], float)


def yards(H, most=.28, log=print):
    """a house whose ground has come out steeper than the validator allows gets its old level yard back, eased into the slope over 12 m"""
    c = C.S / (H.shape[0] - 1); H = H.copy(); old = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16")); n = 0; at = lambda G, x, z: ndimage.map_coordinates(G, [(np.asarray(z) + C.S / 2) / (C.S / (G.shape[0] - 1)), (np.asarray(x) + C.S / 2) / (C.S / (G.shape[0] - 1))], order=1)  # noqa: E731
    for p in json.load(open(os.path.join(C.OUT, "World.json")))["village"]:
        r = p.get("r") or 6.
        if p.get("role") not in ("house", "byre", "store", "hall", "smithy", "workshop") or p.get("stilt") or r > 14:
            continue
        a = np.linspace(0, 6.283, 16, endpoint=False); x, z = p["x"] + np.cos(a) * r * .8, p["z"] + np.sin(a) * r * .8; h, o = at(H, x, z), at(old, x, z)
        if np.ptp(h) / (1.6 * r) <= most or np.ptp(o) >= np.ptp(h):
            continue
        q = int((r + 16) / c) + 2; j, i = int(round((p["z"] + C.S / 2) / c)), int(round((p["x"] + C.S / 2) / c)); s = np.s_[j - q:j + q + 1, i - q:i + q + 1]; yy, xx = np.mgrid[s]; X, Z = xx * c - C.S / 2, yy * c - C.S / 2
        d = np.hypot(X - p["x"], Z - p["z"]) - r - c * .7; w = 1 - C.smooth(0, 12, d) if hasattr(C, "smooth") else np.clip(1 - d / 12, 0, 1); to = float(at(old, [p["x"]], [p["z"]])[0]); H[s] = np.where(H[s] > .3, H[s] + (to - H[s]) * w, H[s]); n += 1; log("  yard levelled again at", round(p["x"]), round(p["z"]), "to", round(to, 1))
    return H


def main():
    import world
    f = lambda k: os.path.join(C.OUT, k)  # noqa: E731
    P = json.load(open(f("cliff_placements.json")))["placements"]; keep = np.load(os.path.join(C.CACHE, "keep.npy")); H = C.read_r16(f("Heightmap_8129.r16")); H4 = C.read_r16(f("Heightmap_4033.r16")); k4 = world.coarse(H, keep)[1].astype(np.float32)
    area = slots.AREAS["home bay"] if "--bay" in sys.argv else None
    if "--yards" in sys.argv:
        world.save(yards(H), keep, yards(H4)); return
    if "--pits" in sys.argv:
        J = json.load(open(f("cliff_placements.json"))); A, B, Q = pits(H, H4, P, keep, riverpoints()); J["placements"] = Q; J["counts"] = {}
        for p in Q:
            J["counts"][p["piece"]] = J["counts"].get(p["piece"], 0) + 1
        json.dump(J, open(f("cliff_placements.json"), "w"), separators=(",", ":")); world.save(A, keep, B); world.waypoints(); world.spots(Q); return
    A, B = seal(H, P, keep, area=area), seal(H4, P, k4, area=area)
    if area:
        q = [p for p in P if not p["piece"].startswith("boulder")]
        for g, n in ((H, "before"), (A, "after"), (H4, "before, 4033"), (B, "after, 4033")):
            print(n, int(slots.trench(*slots.top(g, q, area)).sum()), "m2 of trenches")
        C.write_r16(os.path.join(C.CACHE, "seal_test.r16"), A); return
    A, B = yards(A), yards(B); world.save(A, keep, B); world.waypoints(); world.spots(P)


if __name__ == "__main__":
    main()

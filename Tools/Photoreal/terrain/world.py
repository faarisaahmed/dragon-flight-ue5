"""Put the built islands together and make everything that follows from the heights: Data/Photoreal/World/ holds a full set of the
files the importer reads from Data/World.  python3 world.py [heights] [rock] [water] [masks]   (heights, water, masks by default, in that order; rock is the last part of heights)"""
import importlib
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import coast
import common as C
import flows
import hills
import land as LD
import reform
import splat
from isles import tiles

Image.MAX_IMAGE_PIXELS = None
sm, G, CELL, N, S = C.smooth, ndimage.gaussian_filter, C.CELL, C.N, C.S
O = lambda f: os.path.join(C.OUT, f)  # noqa: E731
OLD = lambda f: os.path.join(C.OLD, f)  # noqa: E731


LEAP = 7.0                                                                # metres a sheer fall stands out from the ground, in front of the cliff pieces
SPRING = 7.0                                                              # hectares a stream needs to be drawn: three or four orders of tributaries


def name(t):
    return t["names"][0] if t["names"] else f"skerry_{t['k']}"


def png16(path, H, dem=None):
    v = np.clip(np.round(H * 32 + 32768), 0, 65535).astype(np.uint16)
    Image.fromarray(v).save(path)


def pare(H, keep, most=55.0):
    """a lone tower well inland, more than 55 m clear of all ground within 90 m, is an accident of the joins, not a mountain: brought down to a tor"""
    s = H[::2, ::2]
    yy, xx = np.ogrid[-8:9, -8:9]; r = np.hypot(yy, xx)
    hi = ndimage.maximum_filter(np.maximum(s, 0), footprint=(r > 7) & (r <= 8.3))
    top = (s - hi > most) & (ndimage.minimum_filter(s, 25) > 0)                       # sea within 130 m: a stack or a headland, it stays
    lab, n = ndimage.label(ndimage.maximum_filter(top, 5))
    H = H.copy()
    for k, (j, i) in enumerate(ndimage.maximum_position(s, lab, range(1, n + 1)) if n else []):
        a, b = slice(max(0, 2 * j - 34), 2 * j + 35), slice(max(0, 2 * i - 34), 2 * i + 35)
        h = H[a, b]; L = float(hi[j, i]) + 0.55 * most
        soft = np.minimum(h, L + (h - L) * 0.30)
        free = sm(0, 5, ndimage.distance_transform_edt(~(keep[a, b] > 0.5)).astype(np.float32) - 1)
        H[a, b] = h + (soft - h) * free
        print(f"tower at {(2 * i) * CELL - S / 2:.0f},{(2 * j) * CELL - S / 2:.0f}: {s[j, i]:.0f} -> {H[a, b].max():.0f} m")
    return H


def heights():
    old = C.read_r16(OLD("Heightmap_8129.r16"))
    H, keep = old.copy(), np.zeros(old.shape, np.float32)
    T, big = tiles(old)
    done = []
    for t in T:
        f = os.path.join(C.CACHE, f"tile_{name(t)}.npz")
        a, b, c, d = t["box"]
        if os.path.exists(f):
            z = np.load(f)
            m = big[a:b, c:d] == t["k"]
            H[a:b, c:d] = np.where(m, z["h"], H[a:b, c:d])
            keep[a:b, c:d] = np.where(m, z["keep"], keep[a:b, c:d])
            done.append(name(t))
        else:
            keep[a:b, c:d] = np.where(big[a:b, c:d] == t["k"], 1, keep[a:b, c:d])
    H = pare(H, keep)
    for x, z, r0, r1 in ((246.0, -2060.0, 20.0, 42.0),):                              # Vardvik's sheepfold: its whole yard as today (validate_places: slope across the footprint)
        j, i = C.ij(x, z); q = int(r1 / CELL) + 2; a, b = slice(int(j) - q, int(j) + q + 2), slice(int(i) - q, int(i) + q + 2)
        yy, xx = np.ogrid[a, b]; w_ = 1 - sm(r0, r1, np.hypot(yy - j, xx - i) * CELL)
        H[a, b] = np.where(keep[a, b] > 0, H[a, b], H[a, b] + (old[a, b] - H[a, b]) * w_)
    j, i = C.ij(4230.0, 6962.0); q = int(165 / CELL); yy, xx = np.ogrid[-q:q + 1, -q:q + 1]            # the clearing at Lundr is a stage: as it is
    a, b = slice(int(j) - q, int(j) + q + 1), slice(int(i) - q, int(i) + q + 1); keep[a, b] = np.maximum(keep[a, b], np.hypot(yy, xx) * CELL < 160)
    H, shel = coast.shape(H, keep, T, big)
    np.save(os.path.join(C.CACHE, "keep_form.npy"), keep); np.save(os.path.join(C.CACHE, "shelter.npy"), shel.astype(np.float16))
    C.write_r16(os.path.join(C.CACHE, "form.r16"), H)                        # before the steep land gets its rock (rock)
    rock()
    print(len(done), "islands built; kept as today:", [name(t) for t in T if name(t) not in done and t["names"]], f"max {H.max():.0f} m")


def KEEP0():
    """the mask form() made; rock() narrows it to keep.npy"""
    a, b = os.path.join(C.CACHE, "keep_form.npy"), os.path.join(C.CACHE, "keep.npy"); return a if os.path.exists(a) else b


def rock():
    """the lava flows, gullies and scree of the steep land (flows.py) on the finished form"""
    H, keep = C.read_r16(os.path.join(C.CACHE, "form.r16")), np.load(KEEP0())
    T, big = tiles(C.read_r16(OLD("Heightmap_8129.r16")))
    R, hd = reform.shape(H, keep)                                            # lone tents of land taken down, the plug's ground cleared; hd: what must stay as it is
    H = flows.shape(R, hd, T, big, coast.exposure(R)); H = hills.shape(H, hd, T, big); H = reform.apron(H, R, hd)
    np.save(os.path.join(C.CACHE, "keep_form.npy"), keep); keep = hd; np.save(os.path.join(C.CACHE, "keep.npy"), hd)
    C.write_r16(os.path.join(C.CACHE, "dry.r16"), H)                         # before the streams (water) and the cliff pieces (placements.py)
    save(H, keep)
    flows.table()


def coarse(H, keep):
    """the 4033 grid the game's own code reads (11.16 m): the mean round each vertex, today's value where the ground is kept"""
    n = 4033
    g = np.arange(n) * (N - 1) / (n - 1)
    gg = np.meshgrid(g, g, indexing="ij")
    H4 = ndimage.map_coordinates(ndimage.gaussian_filter(H, 0.55), gg, order=1)
    k4 = ndimage.map_coordinates(keep, gg, order=1) > 0.97
    o4 = C.read_r16(OLD("Heightmap_4033.r16"))
    H4 = np.where(k4, o4, H4)
    return np.where((ndimage.map_coordinates(H, gg, order=1) <= 0) & (H4 > 0) & ~k4, -0.1, H4).astype(np.float32), k4


def save(H, keep, H4=None):
    """both maps, both formats"""
    C.write_r16(O("Heightmap_8129.r16"), H); png16(O("Heightmap_8129.png"), H)
    H4 = coarse(H, keep)[0] if H4 is None else H4
    C.write_r16(O("Heightmap_4033.r16"), H4); png16(O("Heightmap_4033.png"), H4)


def spots(pieces):
    """The lone spots (reform.SOFT: perches, viewpoints, cairns and so on) stand on the finished surface: the land, or the stack that carries them. What moved.json moves goes to its new place, in all three files."""
    import buried
    import constraints
    H = C.read_r16(O("Heightmap_8129.r16")); at = lambda x, z: float(ndimage.map_coordinates(H, [[(z + S / 2) / CELL], [(x + S / 2) / CELL]], order=1)[0])  # noqa: E731
    up = [p for p in pieces if p["set"] in ("tor", "stack", "named_stack", "butte", "hero")]; q = np.array([(p["x"], p["z"]) for p in up]); J = json.load(open(OLD("Places.json"))); mv = constraints.MOVED; diff = []; carried = went = 0
    for p in J["places"]:
        if p["id"] in mv["places"]:
            p.update(mv["places"][p["id"]])
        if p["kind"] in reform.SOFT and p["h"] > 1:
            h = at(p["x"], p["z"]); far = {"viewpoint": 600., "perch": 110.}.get(p["kind"], 0.); t_ = [v for v in up if v["set"] == "tor" and np.hypot(v["x"] - p["x"], v["z"] - p["z"]) < 60]
            if far and t_:
                p["x"], p["z"] = t_[0]["x"], t_[0]["z"]; went += 1
            elif far and h < p["h"] - 12:                                      # its spike is gone: it goes to the best high ground near by, not down the hole
                n_ = int(far / CELL); j, i = int(round((p["z"] + S / 2) / CELL)), int(round((p["x"] + S / 2) / CELL)); a, b = slice(max(1, j - n_), min(N - 1, j + n_ + 1)), slice(max(1, i - n_), min(N - 1, i + n_ + 1)); w_ = H[a, b]; yy, xx = np.ogrid[a, b]; r_ = np.hypot(yy - j, xx - i) * CELL
                sc_ = np.where((r_ < far) & (w_ > 2), w_ - .12 * r_ - 25 * np.clip(np.hypot(*np.gradient(w_, CELL)) - .7, 0, 2), -1e9); u, v_ = np.unravel_index(int(sc_.argmax()), sc_.shape)
                if sc_[u, v_] > h + 3:
                    p["x"], p["z"] = round((v_ + b.start) * CELL - S / 2, 1), round((u + a.start) * CELL - S / 2, 1); h = at(p["x"], p["z"]); went += 1
            for k in np.nonzero(np.hypot(q[:, 0] - p["x"], q[:, 1] - p["z"]) < 90)[0]:
                v = up[k]
                if v["set"] == "hero":
                    continue                                                 # the land goes up inside it (placements.massif)
                y = np.radians(v["yaw"]); dx, dz, sc = p["x"] - v["x"], p["z"] - v["z"], v["scale"]; t = float(ndimage.map_coordinates(buried.grid(v["piece"]), [[(-dx * np.sin(y) + dz * np.cos(y)) / sc + 80], [(dx * np.cos(y) + dz * np.sin(y)) / sc * (-1 if v.get("mirror") else 1) + 80]], order=0, cval=-99.)[0])
                if t > 0 and t * sc + v["base"] - v["sink"] > h:
                    h = t * sc + v["base"] - v["sink"]; carried += 1
            diff.append(h - p["h"]); p["h"] = round(h, 2)
    json.dump(J, open(O("Places.json"), "w"), separators=(",", ":"), ensure_ascii=False)
    w = json.load(open(O("World.json")))
    for k, v in mv["plots"].items():
        w["village"][int(k)].update(v, h=round(at(v["x"], v["z"]), 2))
    json.dump(w, open(O("World.json"), "w"), separators=(",", ":"))
    d = np.abs(diff); print(f"lone spots: {len(d)}, {int((d > 2).sum())} of them more than 2 m from the old height, largest {d.max():.0f} m; {carried} stand on a stack; {went} went to higher ground close by; {len(mv['plots'])} plots and {len(mv['places'])} places moved")


def waypoints():
    """way points of the villages' paths stand on the new ground (doors, squares, gates, racks and boats have not moved, but for moved.json's)"""
    import constraints
    old, H = C.read_r16(OLD("Heightmap_8129.r16")), C.read_r16(O("Heightmap_8129.r16"))
    p = O("Settlements.json"); J = json.load(open(OLD("Settlements.json"))); worst, steep = 0.0, [0, 0, 0]
    so, sn = (np.hypot(*np.gradient(q, CELL)) for q in (old, H))
    gone = constraints.moved_nodes()
    for s_ in J["settlements"]:
        for n_, nd in enumerate(s_["paths"]["nodes"]):
            if s_["id"] == "place_vardvik" and n_ in gone:
                nd[0], nd[1] = gone[n_]
            if nd[3] == "path" or (s_["id"] == "place_vardvik" and n_ in gone):
                j, i = C.ij(nd[0], nd[1])
                v = float(ndimage.map_coordinates(H, [[j], [i]], order=1)[0])
                worst = max(worst, abs(v - nd[2])); nd[2] = round(v, 2)
                steep = [steep[0] + 1, steep[1] + int(so[int(j), int(i)] > .675), steep[2] + int(sn[int(j), int(i)] > .675)]
    json.dump(J, open(p, "w"), separators=(",", ":"), ensure_ascii=False)
    print("path way points", steep[0], "too steep to walk (34 degrees):", steep[1], "->", steep[2], f" largest change of height {worst:.0f} m")


def tool(path, *a):
    """run a tool of the game on my copy: same code, W pointed at Data/Photoreal/World"""
    sys.path.insert(0, os.path.join(C.ROOT, "Tools", "WorldBake"))
    m = importlib.import_module(path)
    m.W = C.OUT
    return m.main(*a)


def leaps(y, g, k, e, most=62.0):
    """a tall drop comes down in leaps: parted where it is gentlest (the back of a bench), a cell of chute between two"""
    if y[k] - y[e] < 7:
        return []
    if y[k] - y[e] <= most or e - k < 4:
        return [(k, e)]
    m = np.arange(k + 1, e)
    ok = m[(y[k] - y[m] > 14) & (y[m] - y[e] > 14)]
    if not len(ok):
        return [(k, e)]
    c = int(ok[np.argmin(g[ok])])
    return leaps(y, g, k, c, most) + leaps(y, g, min(c + 1, e), e, most)


def houses(grow=0.0, n=N):
    """True on the footprints of the buildings, grown by some metres, on an n x n grid over the world"""
    import constraints
    constraints.pins()
    cell = S / (n - 1)
    m = np.zeros((n, n), bool)
    for cx, cz, ux, uz, a, b in constraints.BOX.values():
        a, b = a + grow, b + grow
        k = int(np.hypot(a, b) / cell) + 2
        j, i = int((cz + S / 2) / cell), int((cx + S / 2) / cell)
        yy, xx = np.mgrid[max(0, j - k):min(n, j + k + 1), max(0, i - k):min(n, i + k + 1)]
        dx, dz = xx * cell - S / 2 - cx, yy * cell - S / 2 - cz
        m[yy, xx] |= (np.abs(dx * ux + dz * uz) <= a) & (np.abs(-dx * uz + dz * ux) <= b)
    return m


def water():
    W = json.load(open(OLD("World.json")))
    old = C.read_r16(OLD("Heightmap_8129.r16"))
    H = C.read_r16(os.path.join(C.CACHE, "dry.r16"))
    save(H, np.load(os.path.join(C.CACHE, "keep.npy")))
    T, big = tiles(old)
    rivers, falls = [], []
    yd = houses(7.0); yard = (yd, ndimage.distance_transform_edt(yd, return_distances=False, return_indices=True))
    built = ndimage.gaussian_filter(houses(9.0).astype(np.float32), 0.7) * 9.0            # streams go round the houses
    joined = total = 0
    flow = np.zeros((N, N), np.float32)
    lakes_m = np.zeros((N, N), bool)
    for t in T:
        a, b, c, d = t["box"]
        h = H[a:b, c:d]
        mine = big[a:b, c:d] == t["k"]
        sea = (h <= 0) | ~mine
        if (~sea).sum() * CELL ** 2 < 4e4:
            continue
        fill, rec, acc, topo = LD.drainage(np.where(sea, np.minimum(h, 0), h + built[a:b, c:d]), sea)
        ha = acc * CELL ** 2 / 1e4
        flow[a:b, c:d] = np.where(sea, flow[a:b, c:d], ha)
        lakes_m[a:b, c:d] |= (fill - h > 0.25) & ~sea
        sh = h.shape
        r = rec.ravel()
        A, F, SEA = ha.ravel(), fill.ravel(), sea.ravel()
        chan = np.nonzero((A > SPRING) & ~SEA)[0]
        # stems: every channel cell with no channel cell flowing into it is a spring; the longest catchment keeps the name
        isch = np.zeros(A.size, bool); isch[chan] = True
        into = np.zeros(A.size, bool); into[r[chan][r[chan] >= 0]] = True
        heads = chan[~into[chan]]
        best = {}
        cand = []
        for q in heads:
            p, L = [q], q
            while True:
                nx = int(r[L])
                if nx < 0 or nx == L:
                    break
                p.append(nx); L = nx
                if SEA[nx] or len(p) > 6000:
                    break
            cand.append(p)
        cand.sort(key=len, reverse=True)
        taken = np.zeros(A.size, bool)
        for p in cand:
            q = []
            for v in p:
                q.append(v)
                if taken[v]:
                    break
            if len(q) < 16:                                            # shorter than about 100 m: a rill, the ground shows it
                continue
            taken[np.array(q)] = True
            q = np.array(q)
            joined += int(not SEA[q[-1]])
            total += 1
            jj, ii = np.divmod(q, sh[1])
            y = np.minimum.accumulate(np.maximum(F[q], 0))
            ww = np.clip(0.45 + 0.62 * np.maximum(A[q], 1) ** 0.36, 1.2, 7.5)
            x, z = (ii + c) * CELL - S / 2, (jj + a) * CELL - S / 2
            xs, zs = ndimage.gaussian_filter1d(x, 1.6, mode="nearest"), ndimage.gaussian_filter1d(z, 1.6, mode="nearest")
            if yard is not None:
                for _ in range(6):
                    jy, ix = np.clip(((zs + S / 2) / CELL).round().astype(int), 0, N - 1), np.clip(((xs + S / 2) / CELL).round().astype(int), 0, N - 1)
                    hit = yard[0][jy, ix]
                    if not hit.any():
                        break
                    ty, tx = yard[1][0][jy, ix], yard[1][1][jy, ix]
                    xs = np.where(hit, tx * CELL - S / 2, xs); zs = np.where(hit, ty * CELL - S / 2, zs)
            sel = sorted(set(range(0, len(q), 5)) | {len(q) - 1})
            rivers.append((float(A[q].max()), [[round(float(xs[k]), 1), round(float(zs[k]), 1), round(float(y[k]), 1), round(float(ww[k]), 1)] for k in sel]))
            # falls: a drop of 7 m or more, steeper than one in one and a bit
            st = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
            g = np.gradient(-y, np.maximum(st, np.arange(len(st)) * 1e-3)) if len(q) > 3 else np.zeros(len(q))
            k = 0
            while k < len(q):
                if g[k] > 0.8:
                    e = k
                    while e + 1 < len(q) and g[e + 1] > 0.6:
                        e += 1
                    for k_, e_ in leaps(y, g, k, e):
                        dv = np.array([x[e_] - x[k_], z[e_] - z[k_]]); dv = dv / max(np.hypot(*dv), 1e-6)
                        out_ = LEAP * float(sm(0.8, 1.6, (y[k_] - y[e_]) / max(np.hypot(x[e_] - x[k_], z[e_] - z[k_]), 1.0)))      # it leaps clear of the rock
                        falls.append(dict(x=round(float(x[k_] + dv[0] * out_ * .6), 1), z=round(float(z[k_] + dv[1] * out_ * .6), 1), x1=round(float(x[e_] + dv[0] * out_), 1), z1=round(float(z[e_] + dv[1] * out_), 1), top=round(float(y[k_]), 1), bottom=round(float(y[e_]), 1),
                                          w=round(float(ww[k_]), 1), dx=round(float(dv[0]), 2), dz=round(float(dv[1]), 2), run=int(e_ - k_), k=int(k_)))
                    k = e + 1
                else:
                    k += 1
    rivers.sort(key=lambda q: -len(q[1]))
    ford = W["rivers"][117]["pts"]                                      # Hunt.json's ford: this stream stays, under its number
    f0 = np.array([p[:2] for p in ford])
    keepers = []
    for _, p in rivers:
        q = np.array([v[:2] for v in p])
        near = min(np.hypot(f0[:, None, 0] - q[None, :, 0], f0[:, None, 1] - q[None, :, 1]).min(1).mean(), 1e9)
        if near > 25:
            keepers.append(dict(pts=p))
    keepers = keepers[:900]
    keepers.insert(117, dict(pts=ford))
    W["rivers"], W["falls"] = keepers, sorted(falls, key=lambda f: f["bottom"] - f["top"])
    W["riversNote"] = "Tools/Photoreal/terrain/world.py: streams with a catchment over 7 ha on the new land, each tributary ending on a point of the stream it joins; index 117 is the old Lundr stream (Hunt.json's ford)."
    W["landNote"] = "Relief from ArcticDEM v4.1 (Polar Geospatial Center, CC BY 4.0), bent to this world. See Data/Photoreal/World/MANIFEST_terrain.json."
    json.dump(W, open(O("World.json"), "w"), separators=(",", ":"))
    for f in ("Places.json", "Settlements.json", "Hunt.json", "Masks_4096.png", "Masks2_4096.png", "Masks3_4096.png", "GroundNoise_1024.png"):
        if os.path.exists(OLD(f)):
            shutil.copyfile(OLD(f), O(f))
    np.save(os.path.join(C.CACHE, "flow_ha.npy"), flow)
    print(total, "streams,", joined, "of them join another;", len(keepers), "kept", len(falls), "falls, tallest", max((f["top"] - f["bottom"] for f in falls), default=0), sum(len(r["pts"]) for r in keepers), "points")
    ice(H)
    tool("lakes")
    # the old "lakes" list is square water bodies for the builder's water-plugin path: rewrite it from the lakes the new land holds
    p = O("World.json"); W = json.load(open(p)); box = []
    dry, keep_ = houses(4.0, 4033), []
    for L in W["lakes2"]:                                               # no pool in a village street
        fl = np.zeros(L["w"] * L["h"], bool); pos, wet = 0, False
        for r in L["rle"]:
            fl[pos:pos + r] = wet; pos += r; wet = not wet
        if not (dry[L["j0"]:L["j0"] + L["h"], L["i0"]:L["i0"] + L["w"]] & fl.reshape(L["h"], L["w"])).any():
            keep_.append(L)
    print(len(W["lakes2"]) - len(keep_), "pools among houses left out")
    W["lakes2"] = keep_
    for L in W["lakes2"]:
        n = max(L["w"], L["h"])
        box.append(dict(level=L["level"], x0=round((L["i0"] + (L["w"] - n) / 2) * L["cell"] - S / 2, 1), z0=round((L["j0"] + (L["h"] - n) / 2) * L["cell"] - S / 2, 1), s=L["cell"], n=n, area=L["area"], depth=L["depth"]))
    W["lakes"] = box
    keep = np.load(os.path.join(C.CACHE, "keep.npy"))
    H = coast.carve(H, keep, W["rivers"])
    C.write_r16(os.path.join(C.CACHE, "wet.r16"), H)
    save(H, keep)
    waypoints()
    json.dump(W, open(p, "w"), separators=(",", ":"))


def ice(H):
    """glacier ice stays where the map has it, off the walls the new land puts there"""
    m = np.asarray(Image.open(OLD("Masks_4096.png")).convert("RGBA")).copy()
    n = 4096
    h = to_mask(H)
    s = np.hypot(*np.gradient(G(h, 1.5), S / n))
    b = m[..., 2].astype(np.float32) / 255
    b = G(b, 3) * (1 - sm(0.55, 0.95, s)) * sm(2, 30, h)
    m[..., 2] = np.clip(sm(0.25, 0.6, b) * 255, 0, 255)
    Image.fromarray(m).save(O("Masks_4096.png"))


def to_mask(a, order=1, n=4096):
    g = ((np.arange(n) + 0.5) / n) * (N - 1)
    out = np.empty((n, n), np.float32)
    for k in range(0, n, 512):
        out[k:k + 512] = ndimage.map_coordinates(a, np.meshgrid(g[k:k + 512], g, indexing="ij"), order=order, mode="nearest")
    return out


def masks():
    n = 4096
    cell = S / n
    H = C.read_r16(O("Heightmap_8129.r16"))
    h = to_mask(H)
    old = to_mask(C.read_r16(OLD("Heightmap_8129.r16")))
    m1 = np.asarray(Image.open(O("Masks_4096.png")).convert("RGBA")).copy()
    o1 = np.asarray(Image.open(OLD("Masks_4096.png")).convert("RGBA"))
    m2o = np.asarray(Image.open(OLD("Masks2_4096.png")).convert("RGBA"))
    m3 = np.asarray(Image.open(OLD("Masks3_4096.png")).convert("RGBA")).astype(np.float32) / 255
    keep = to_mask(np.load(os.path.join(C.CACHE, "keep.npy")))
    gy, gx = np.gradient(h, cell)
    s = np.hypot(gx, gy)
    ha = to_mask(ndimage.maximum_filter(np.load(os.path.join(C.CACHE, "flow_ha.npy")), 3))
    c = (np.arange(n) + 0.5) / n * S - S / 2
    X, Z = np.meshgrid(c.astype(np.float32), c.astype(np.float32))
    land = h > 0
    sd = (ndimage.distance_transform_edt(land) - ndimage.distance_transform_edt(~land)) * cell
    W = json.load(open(O("World.json")))
    # Masks A: lakes and streams
    lab = np.zeros((4033, 4033), np.uint8)
    for L in W["lakes2"]:
        flat, pos, wet = np.zeros(L["w"] * L["h"], np.uint8), 0, False
        for r in L["rle"]:
            if wet:
                flat[pos:pos + r] = 255
            pos += r; wet = not wet
        lab[L["j0"]:L["j0"] + L["h"], L["i0"]:L["i0"] + L["w"]] |= flat.reshape(L["h"], L["w"])
    lake = np.asarray(Image.fromarray(lab).resize((n, n), Image.BILINEAR), np.float32) / 255
    from PIL import ImageDraw
    im = Image.new("L", (n, n), 0)
    dr = ImageDraw.Draw(im)
    for r in W["rivers"]:
        P = [((p[0] + S / 2) / cell, (p[1] + S / 2) / cell) for p in r["pts"]]
        dr.line(P, fill=190, width=1)
    water_ = np.maximum(lake, np.where(houses(12.0, n), 0, np.asarray(im, np.float32) / 255))
    # forest: today's woods where they still have ground to stand on, creeping up the new sheltered gullies near them
    f = o1[..., 0].astype(np.float32) / 255
    curv = h - G(h, 6)
    shelter = sm(-0.5, 6, -curv)
    snowl, cold = splat.snowline(X, Z)
    fits = (1 - sm(0.62, 0.95, s)) * sm(3, 9, h) * (1 - sm(0.45, 0.62, h / snowl)) * (1 - 0.9 * lake)
    f2 = np.clip(np.maximum(f, 0.75 * sm(0.04, 0.25, G(f, 14)) * shelter) * fits, 0, 1)
    f = f * keep + f2 * (1 - keep)
    # fertility: moist, low, gentle, near the shore and the old fields
    g0 = o1[..., 1].astype(np.float32) / 255
    wet = np.clip(sm(0.6, 8, ha) * (1 - sm(0.3, 0.7, s)) + sm(0.5, 5, -curv) * 0.4, 0, 1)
    nz = splat.noise(X, Z, 700, 1)
    fert = np.clip(0.52 + 0.30 * wet + 0.12 * nz - 0.45 * sm(0.45, 1.1, h / snowl) - 0.30 * sm(0.75, 1.15, s) + 0.10 * (1 - sm(50, 400, sd)), 0, 1) * sm(0.5, 5, h)
    q = np.quantile(g0[land & (old > 0)], np.linspace(0, 1, 65)); p = np.quantile(fert[land & (old > 0)], np.linspace(0, 1, 65))
    fert = np.interp(fert, p, q) * land                                    # same spread of values as the shader was tuned for
    fert = g0 * keep + fert * (1 - keep)
    ice_ = m1[..., 2].astype(np.float32) / 255
    out = np.stack([f, fert, ice_, water_], 2)
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(O("Masks_4096.png"))
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(O("Masks_4096_web.png"))
    # Masks2: slope, firn, pads, dry
    nzv = 1 / np.sqrt(1 + s * s)
    slope = np.where(h > -2, np.minimum(1, (1 - nzv) * 2.6), 0)
    n2, n3 = splat.noise(X, Z, 210, 2), splat.noise(X, Z, 60, 3, 3)
    # G is "snow lying on the glacier ice" (WorldBake/bake.mjs), not snow in general: the shader draws that from the height
    firn = ice_ * sm(-30, 50, h + 35 * n2 * 0.6 - 250)
    a2 = np.stack([slope, np.clip(firn, 0, 1), m2o[..., 2] / 255.0, np.ones_like(slope)], 2)
    Image.fromarray((np.clip(a2, 0, 1) * 255 + 0.5).astype(np.uint8)).save(O("Masks2_4096.png"))
    tool("lake_mask")
    # flow and coast
    t = np.log1p(np.minimum(ha, 4000.0) * 40) / np.log1p(4000.0 * 40)
    Image.fromarray((np.clip(t * land, 0, 1) * 255 + 0.5).astype(np.uint8)).save(O("Flow_4096.png"))
    n8 = 8192
    fine = to_mask(H, 1, n8) > 0
    d = np.where(fine, -ndimage.distance_transform_edt(fine), ndimage.distance_transform_edt(~fine)) * S / n8
    Image.fromarray(np.clip((d + 24) * 2, 0, 255).astype(np.uint8)).save(O("Coast_8192.png"))
    # what grows where, the lines of water and tracks, the field stones: lowmaps.py (it also redraws the forest channel written above)
    import lowmaps
    lowmaps.forest(); lowmaps.cover(); lowmaps.lines(); lowmaps.stones()
    for f_, a, b in (("forest", o1[..., 0] / 255.0, f), ("fertility", g0, fert), ("ice", o1[..., 2] / 255.0, ice_), ("slope", m2o[..., 0] / 255.0, slope), ("firn", m2o[..., 1] / 255.0, a2[..., 1])):
        print(f"{f_:10s} mean on land: today {a[old > 0].mean():.3f}  new {b[land].mean():.3f}")


if __name__ == "__main__":
    os.makedirs(C.OUT, exist_ok=True)
    for k in sys.argv[1:] or ["heights", "water", "masks"]:
        {"heights": heights, "rock": rock, "water": water, "masks": masks}[k]()

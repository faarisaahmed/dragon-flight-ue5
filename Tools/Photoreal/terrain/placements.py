"""Where the cliff kit goes on the new land -> Data/Photoreal/World/cliff_placements.json.   python3 placements.py
Walls along every sea cliff (lapped, chosen by height), crags on the lips of the inland bands, platforms, stacks and sea boulders at the feet."""
import json
import os

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

import common as C
import constraints

CELL, S = C.CELL, C.S
G = ndimage.gaussian_filter
# height, width along the face (m), as modelled; the face is about y = 0 looking -y (Blender), the rock behind it
WALL = {"cliff_wall_e": (80, 44), "cliff_wall_b": (72, 48), "cliff_wall_a": (60, 50), "cliff_wall_c": (42, 56), "columnar_wall_b": (38, 46), "columnar_wall_a": (34, 44), "cliff_wall_d": (30, 54)}
STACK = {"sea_stack_e": 104, "sea_stack_d": 82, "sea_stack_c": 64, "sea_stack_b": 46, "sea_stack_a": 26}


def glb_size(k):
    """(height above its own zero, width along the face) of an exported piece"""
    import struct
    p = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs", k + ".glb")
    if not os.path.exists(p):
        return None
    b = open(p, "rb").read(1 << 22)
    n = struct.unpack("<I", b[12:16])[0]
    a = [q for q in json.loads(b[20:20 + n])["accessors"] if q.get("type") == "VEC3" and "min" in q]
    lo, hi = np.min([q["min"] for q in a if q["max"][1] > 2], 0), np.max([q["max"] for q in a if q["max"][1] > 2], 0)
    return float(hi[1]), float(hi[0] - lo[0])


def main():
    H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16"))
    keep = np.load(os.path.join(C.CACHE, "keep.npy"))
    W = json.load(open(os.path.join(C.OUT, "World.json")))
    P = constraints.pins()
    big = cKDTree(np.array([(p[0], p[1]) for p in P if p[4] not in ("perch", "road")]))
    vol = [i for i in W["islands"] if W["biomes"].get(i.get("id"), W["biomes"].get(i.get("name"))) == "volcanic"]
    rng = np.random.default_rng(11)
    out = []

    def web(j, i):
        return i * CELL - S / 2, j * CELL - S / 2

    def put(piece, x, z, base, o, scale, sink, why):
        yaw = float(np.degrees(np.arctan2(-o[0], o[1])))
        out.append(dict(piece=piece, x=round(float(x), 1), z=round(float(z), 1), base=round(float(base), 2), yaw=round(yaw, 1), scale=round(float(scale), 3), sink=round(float(sink), 2), set=why))

    # smooth signed field for clean shorelines
    land = H > 0
    f = G(np.where(land, 1.0, 0.0).astype(np.float32), 1.6)
    gy, gx = np.gradient(f)
    from contourpy import contour_generator
    lines = [q[:, ::-1] for q in contour_generator(z=f).lines(0.5)]
    top = ndimage.maximum_filter(H, 13)                                  # the brow within about 35 m
    nwall = 0
    drop_ = set()
    for L in lines:
        if len(L) < 40:
            continue
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(L, axis=0).T))]) * CELL
        s = 0.0
        last = None
        steps = []                                                        # (tier, index in out, base) of every step along the shore
        while s < d[-1]:
            j, i = np.interp(s, d, L[:, 0]), np.interp(s, d, L[:, 1])
            jj, ii = int(round(j)), int(round(i))
            if not (15 < jj < H.shape[0] - 15 and 15 < ii < H.shape[1] - 15):
                s += 40; continue
            g = np.array([-gx[jj, ii], -gy[jj, ii]]); g = g / max(np.hypot(*g), 1e-6)      # out to sea (x, z)
            q = lambda m: float(H[int(np.clip(round(j - g[1] * m / CELL), 0, H.shape[0] - 1)), int(np.clip(round(i - g[0] * m / CELL), 0, H.shape[1] - 1))])  # noqa: E731,B023
            h1, h2 = q(16), q(30)
            x, z = web(j, i)
            if h1 > 15 and h2 > 21 and h1 / 16 > 0.95:
                near = big.query((x, z))[0]
                # a wall's top must meet the ground behind it: a face that leans is climbed in tiers, each standing where the last one ended
                m0, base, w = 0.0, 0.0, 0.0
                row_ = []; steps.append((s, row_))
                for tier in range(3):
                    ht = q(m0 + 23) - base
                    if ht < (15 if tier == 0 else 20):
                        break
                    fits = [(abs(np.log(ht / v[0])), k) for k, v in WALL.items() if 0.72 < ht / v[0] < 1.32]
                    if not fits:
                        fits = [(0, "cliff_wall_e" if ht > 80 else "cliff_wall_d")]
                    fits = [(a + 0.28 * rng.random() + (0.3 if k == last else 0) + (0.25 if k.startswith("col") else 0), k) for a, k in fits]
                    k = min(fits)[1]
                    sc = float(np.clip(ht / WALL[k][0], 0.72, 1.5))
                    wt = WALL[k][1] * sc
                    if near < 0.5 * wt + 4:
                        break
                    # the face must be as broad as the piece: on a cone or a prow its ends would hang in the air
                    qs = lambda m, a: float(H[int(np.clip(round(j - (g[1] * m - g[0] * a) / CELL), 0, H.shape[0] - 1)), int(np.clip(round(i - (g[0] * m + g[1] * a) / CELL), 0, H.shape[1] - 1))])  # noqa: E731,B023
                    if min(qs(m0 + 23, 0.42 * wt), qs(m0 + 23, -0.42 * wt)) < base + 0.62 * ht:
                        break
                    last = k
                    out_ = 2.0 + 6.5 * float(np.clip(q(4) / max(ht, 1), 0, 1)) if tier == 0 else -4.5           # stand clear of ground that is itself sheer
                    put(k, x + g[0] * (out_ - m0), z + g[1] * (out_ - m0), base, g, sc, max(0.0, WALL[k][0] * sc - ht) + (3.0 if tier else 0.0), "sea_wall" if tier == 0 else "sea_wall_tier"); nwall += 1; row_.append((tier, len(out) - 1, base))
                    w = max(w, wt)
                    top_ = base + WALL[k][0] * sc
                    m1 = m0 + 6
                    while m1 < m0 + 46 and q(m1) < min(top_, base + ht) - 2:
                        m1 += 3
                    base, m0 = q(m1) - 2, m1
                if w == 0:
                    s += 25; continue
                if rng.random() < 0.30:
                    pk = "shore_platform_b" if k.startswith("col") else "shore_platform_a"
                    put(pk, x + g[0] * 13, z + g[1] * 13, 0.0, g, rng.uniform(0.8, 1.15), 0.4, "foot")
                for _ in range(rng.integers(0, 4)):
                    a = rng.uniform(-w / 2, w / 2); r = rng.uniform(5, 16)
                    put("boulder_sea_" + "abc"[rng.integers(0, 3)], x + g[0] * r - g[1] * a, z + g[1] * r + g[0] * a, 0.0, (np.cos(a), np.sin(a)), rng.uniform(0.8, 1.6), 0.6, "foot")
                s += w * 0.80
            else:
                last = None
                s += 16
        # a lone wall high on a slope reads as a tooth: upper tiers stay only where three or more stand side by side at about one level
        for tier in (1, 2):
            run = []
            for s_, row_ in steps + [(1e18, [])]:
                e = next((q for q in row_ if q[0] == tier), None)
                if e and run and s_ - run[-1][0] < 62 and abs(e[2] - run[-1][2]) < 16:
                    run.append((s_, e[1], e[2])); continue
                if len(run) < 3:
                    drop_.update(q[1] for q in run)
                run = [(s_, e[1], e[2])] if e else []
    out[:] = [p for n_, p in enumerate(out) if n_ not in drop_]
    print(len(drop_), "lone upper walls taken out"); nwall -= len(drop_)
    # inland: the lips of the hamrar
    sl = np.hypot(*np.gradient(H, CELL))
    c = H - G(H, 3)
    face = (sl > 1.15) & (H > 25) & (keep < 0.05) & (ndimage.distance_transform_edt(land) * CELL > 90)
    lip = face & (c > 1.2)
    gH = np.gradient(G(H, 2.5), CELL)
    KH = {"crag_a": (18, 30), "crag_b": (13, 24), "crag_c": (9, 18), "crag_d": (6, 13)}
    for k_, v in KH.items():                                              # real sizes when the piece is exported
        KH[k_] = glb_size(k_) or v
    drop = G(H, 0.7) - ndimage.minimum_filter(H, 7)                       # what falls away within about 17 m
    # single crags peppered over a slope look sown: they stand in rows, shoulder to shoulder, along the lip of a band
    sharp = lip & (drop > 15)
    J, I = np.nonzero(sharp)
    o = rng.permutation(len(J))
    taken = np.zeros((H.shape[0] // 2 + 2, H.shape[1] // 2 + 2), bool)
    ncr = nrow = 0
    samp = lambda A, j, i: float(ndimage.map_coordinates(A, [[j], [i]], order=1)[0])  # noqa: E731
    for k in o:
        if taken[J[k] // 2, I[k] // 2]:
            continue
        row = []
        for side in (1, -1):
            j, i = float(J[k]), float(I[k])
            for n_ in range(9):
                if not (12 < j < H.shape[0] - 12 and 12 < i < H.shape[1] - 12):
                    break
                g = np.array([-samp(gH[1], j, i), -samp(gH[0], j, i)]); m = np.hypot(*g)
                if m < 0.5:
                    break
                g /= m
                # climb or drop to the lip: the point of the steepest bend within 12 m along the fall line
                t_ = np.arange(-2.2, 2.3, 0.55)
                cv = ndimage.map_coordinates(c, [j + g[1] * t_, i + g[0] * t_], order=1)
                t0 = t_[int(cv.argmax())]; j += g[1] * t0; i += g[0] * t0
                a, b = int(round(j)), int(round(i))
                dr = float(drop[a, b])
                if dr < 11 or cv.max() < 0.9 or keep[a, b] > 0.05 or not land[a, b] or taken[a // 2, b // 2]:
                    break
                x, z = web(j, i)
                if big.query((x, z))[0] < 24:
                    break
                pc = min(KH, key=lambda q: abs(np.log(dr * 0.95 / KH[q][0])) + 0.25 * rng.random())
                sc = float(np.clip(dr * 0.95 / KH[pc][0], 0.75, 1.45))
                hh_ = KH[pc][0] * sc - 1.2                                 # how far the foot lies below the lip
                hw = 0.4 * KH[pc][1] * sc / CELL
                if min(samp(H, j + g[1] * 11 / CELL + g[0] * e, i + g[0] * 11 / CELL - g[1] * e) for e in (-hw, 0, hw)) < samp(H, j, i) - hh_ + 1:
                    break                                                 # the face is too sheer: the foot would hang in the air
                if not (n_ == 0 and side == -1):
                    row.append((pc, x, z, samp(H, j, i), g, sc, a, b))
                st = side * 0.72 * KH[pc][1] * sc / CELL
                j += g[0] * st; i -= g[1] * st
        if len(row) < 4:
            continue
        nrow += 1
        for pc, x, z, h, g, sc, a, b in row:
            put(pc, x + g[0] * 2.0, z + g[1] * 2.0, h, g, sc, KH[pc][0] * sc - 1.2, "band"); ncr += 1
            taken[max(a // 2 - 5, 0):a // 2 + 6, max(b // 2 - 5, 0):b // 2 + 6] = True
        if ncr >= 5200:
            break
    print(nrow, "rows of crags")
    # blocks fallen from the bands, lying in the turf below them
    under = ndimage.maximum_filter(face.astype(np.uint8), 45) > 0
    apron = under & (sl > 0.18) & (sl < 0.95) & (H > 5) & (keep < 0.05)
    J, I = np.nonzero(apron)
    for k in rng.choice(len(J), min(len(J), 9000), replace=False):
        x, z = web(J[k] + rng.uniform(-.5, .5), I[k] + rng.uniform(-.5, .5))
        t = rng.random()
        pc = "boulder_angular_" + ("a" if t < .5 else "b" if t < .82 else "c" if t < .96 else "d")
        if rng.random() < 0.15 and t > .5:
            pc = "boulder_split_" + "abc"[rng.integers(0, 3)]
        a = rng.uniform(0, 2 * np.pi)
        put(pc, x, z, H[J[k], I[k]], (np.cos(a), np.sin(a)), rng.uniform(0.7, 1.35), 0.35, "fallen")
    # small stones in the turf: in drifts below the bands, few big and many small, thinning out downhill
    from splat import noise
    c_ = np.arange(H.shape[0], dtype=np.float32) * CELL - S / 2
    near_ = ndimage.uniform_filter((face & (H > 5)).astype(np.float32), 31)
    pr = np.zeros(H.shape, np.float32)
    for r0 in range(0, H.shape[0], 512):
        X_, Z_ = np.meshgrid(c_, c_[r0:r0 + 512])
        drift = np.clip(noise(X_, Z_, 130, 21, 3) * 0.9 + 0.1, 0, None) ** 2
        pr[r0:r0 + 512] = drift * np.clip(near_[r0:r0 + 512] * 9, 0, 1)
    pr *= (sl > 0.12) & (sl < 0.95) & (H > 4) & (keep < 0.02)
    J, I = np.nonzero(pr > 0.02)
    p_ = pr[J, I].astype(np.float64); p_ /= p_.sum()
    ks = rng.choice(len(J), 140000, p=p_)
    jj, ii = J[ks] + rng.uniform(-.5, .5, len(ks)), I[ks] + rng.uniform(-.5, .5, len(ks))
    hh = ndimage.map_coordinates(H, (jj, ii), order=1)
    kind = rng.choice(4, len(ks), p=(.52, .33, .08, .07))
    size = np.clip(0.40 * rng.pareto(1.7, len(ks)) + 0.40, 0.40, 3.2)
    names = ["boulder_angular_a", "boulder_angular_b", "boulder_split_a", "boulder_split_b"]
    st_ = [[round(float(i * CELL - S / 2), 1), round(float(j * CELL - S / 2), 1), round(float(h), 2), int(y), round(float(q), 2), int(k)] for j, i, h, y, q, k in zip(jj, ii, hh, rng.integers(0, 360, len(ks)), size, kind)]
    json.dump(dict(version=1, note="Small stones in the turf below the crags. Each row: x, z, ground height, yaw (degrees), scale, index into pieces. Sink each by 0.3 m x scale. Same axes as cliff_placements.json.", pieces=names, rows=st_),
              open(os.path.join(C.OUT, "stone_placements.json"), "w"), separators=(",", ":"))
    # stacks the map already names, and a few more off the exposed walls
    for st in W["cliffs"].get("stacks", []):
        h = float(st.get("top", 60))
        k = min(STACK, key=lambda q: abs(np.log(STACK[q] / h)))
        put(k, st["x"], st["z"], 0.0, (0, 1), h / STACK[k], 0.0, "named_stack")
    doc = dict(version=1, generator="Tools/Photoreal/terrain/placements.py",
               note="Metres, web axes: x east, z south (= UE Y), base = height of the piece's own z = 0 before `sink` is taken off. yaw is UE yaw (degrees, x towards y) for a mesh imported so that its face looks along local +Y "
                    "(Blender -y, glTF +z). The world direction of the face is (-sin yaw, cos yaw) in (x, z). Pieces: Data/Photoreal/Cliffs.",
               counts={}, placements=out)
    for p in out:
        doc["counts"][p["piece"]] = doc["counts"].get(p["piece"], 0) + 1
    tmp = os.path.join(C.CACHE, "cliff_placements.tmp")                   # a reader never sees half a file
    json.dump(doc, open(tmp, "w"), separators=(",", ":"))
    os.replace(tmp, os.path.join(C.OUT, "cliff_placements.json"))
    print(len(out), "pieces:", nwall, "walls,", ncr, "crags", doc["counts"])


main()

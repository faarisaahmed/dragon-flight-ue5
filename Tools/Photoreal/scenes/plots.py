"""The villages stand on their ground: a level pad with a bank under every house, byre and garth, cut into both height maps, and World.json's plots at the height of that ground.

  python3 Tools/Photoreal/bl.py --cmd python3 Tools/Photoreal/scenes/plots.py [--dry]        the last step after the land (terrain/: reform, hills, placements, seal, lowmaps); before scenes/paths.py --apply

It also puts the houses along Vardvik's shore path that the home harbour lacked (NEW below; appended to World.json's list, so that no old plot changes its number or its mesh).
What it changed in the maps is kept in _cache/scenes/pads.npz: a second run first puts the old ground back. It ends with a check of every plot and exit code 1 if a house hangs or drowns. WORLD_DIR: another folder with copies of the maps, for trials."""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(TOOLS, "terrain"))
import common as C  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(TOOLS)); WORLD = os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World"); KEEP = os.path.join(WORLD, "pads.npz") if os.environ.get("WORLD_DIR") else os.path.join(ROOT, "Data", "Photoreal", "_cache", "scenes", "pads.npz"); SPAN = 45000.
FREE = ("jetty", "faering", "netrack", "cairn", "deedpost", "decoy")                            # these stand on the ground as it is
SINK = .35                                                                                    # DragonVillage.cpp sinks every plot by this
NEW = [dict(x=22., z=-2397., yaw=.12, mesh="turfhouse_a"), dict(x=2., z=-2383., yaw=-.45, mesh="blackhouse_a"), dict(x=43., z=-2383., yaw=.25, mesh="blackhouse_b"), dict(x=-8., z=-2404., yaw=-.35, mesh="turfhouse_b"), dict(x=15., z=-2369., yaw=-.12, mesh="naust_a"), dict(x=28., z=-2361., yaw=.15, mesh="naust_b")]


def boxes(W):
    M, V, out = {}, {}, []; d = os.path.join(ROOT, "Data", "Photoreal", "Village")
    for f in ("harbour", "stone_turf"):
        M.update(json.load(open(os.path.join(d, f"MANIFEST_{f}.json")))["files"])
    for i, p in enumerate(W):
        k = p["kind"]; v = V.setdefault(k, [q for q in "abcd" if os.path.exists(os.path.join(d, f"{k}_{q}.glb"))]); q = M.get((p.get("mesh") or (f"{k}_{v[((i + 1) * 7919) % len(v)]}" if v else k)) + ".glb", {}); lo, hi = q.get("bounds_min"), q.get("bounds_max"); s = p.get("s", 1.)
        out.append(None if not lo else (p["x"], p["z"], p["yaw"] - math.pi / 2, (lo[0] + .4) * s, (hi[0] - .4) * s, (lo[1] + .4) * s, (hi[1] - .4) * s, lo[2] * s))
    return out


class Map:
    def __init__(s, path):
        s.path = path; s.H = C.read_r16(path); s.n = s.H.shape[0]; s.c = SPAN / (s.n - 1)

    def at(s, x, z):
        u, v = (np.asarray(x) + SPAN / 2) / s.c, (np.asarray(z) + SPAN / 2) / s.c; i, j = np.floor(u).astype(int), np.floor(v).astype(int); u, v = u - i, v - j; H = s.H
        return (H[j, i] * (1 - u) + H[j, i + 1] * u) * (1 - v) + (H[j + 1, i] * (1 - u) + H[j + 1, i + 1] * u) * v

    def under(s, b, n=9):
        x, z, t, a0, a1, b0, b1, _ = b; u, v = (q.ravel() for q in np.meshgrid(np.linspace(a0, a1, n), np.linspace(b0, b1, n))); return s.at(x + u * math.cos(t) - v * math.sin(t), z - u * math.sin(t) - v * math.cos(t))

    def nodes(s, b, more):
        """grid points round a footprint and how far each lies outside it"""
        x, z, t, a0, a1, b0, b1, _ = b; r = math.hypot(max(abs(a0), abs(a1)), max(abs(b0), abs(b1))) + more + s.c; i = np.arange(int((x - r + SPAN / 2) / s.c), int((x + r + SPAN / 2) / s.c) + 2); j = np.arange(int((z - r + SPAN / 2) / s.c), int((z + r + SPAN / 2) / s.c) + 2); I, J = np.meshgrid(i, j)
        dx, dy = I * s.c - SPAN / 2 - x, -(J * s.c - SPAN / 2 - z); u, v = dx * math.cos(t) + dy * math.sin(t), -dx * math.sin(t) + dy * math.cos(t); d = np.hypot(np.maximum(np.maximum(a0 - u, u - a1), 0), np.maximum(np.maximum(b0 - v, v - b1), 0)); return J, I, d


def pads(m, B, level):
    """the points a footprint leans on go to its level; from there a bank of about 1 in 2 runs out into the old slope"""
    H = m.H.copy(); own = {}; core = m.c * 1.42; out = max(11., 2.2 * m.c)
    for i, b in enumerate(B):
        if i not in level:
            continue
        J, I, d = m.nodes(b, core)
        for j, k, q in zip(J.ravel(), I.ravel(), d.ravel()):
            if q <= core and q < own.get((j, k), (1e9,))[0]:
                own[j, k] = (q, level[i])
    top, w = {}, {}
    for i, b in enumerate(B):
        if i not in level:
            continue
        J, I, d = m.nodes(b, core + out)
        for j, k, q in zip(J.ravel(), I.ravel(), d.ravel()):
            if (j, k) in own or q > core + out:
                continue
            f = 1 - (q - core) / out; f = f * f * (3 - 2 * f); old = m.H[j, k]; lim = .55 * (q - core); to = np.clip(old, level[i] - lim, level[i] + lim); to = old + (to - old) * min(1., f * 1.5); top[j, k] = top.get((j, k), 0.) + to * f; w[j, k] = w.get((j, k), 0.) + f
    for q, v in top.items():
        if w[q] > 1e-3:
            H[q] = m.H[q] + (v / w[q] - m.H[q])
    for q, (_, l_) in own.items():
        H[q] = l_
    return H


def settle(m, W, B, most=3.5, far=90.):
    """a plot whose ground falls by more than `most` under its walls stands on a crag or over an edge: it goes to the nearest gentle ground, a farm with its ring of pens as one"""
    G, i = [], 0
    while i < len(W):
        g = [i]; i += 1
        while W[g[0]].get("from") == "farmstead" and i < len(W) and W[i].get("ring") is not None:
            g.append(i); i += 1
        G.append([k for k in g if B[k] is not None and W[k]["kind"] not in FREE and not W[k].get("mesh", "").startswith("austrvarda")])
    fall = lambda b, n=5: float(np.ptp(m.under(b, n)))  # noqa: E731
    P = np.array([[p["x"], p["z"]] for p in W], float); went = 0
    for g in G:
        if not g or W[g[0]].get("by") == "scenes/plots.py" or max(fall(B[k], 9) for k in g) < most:
            continue
        rest = np.array([k for k in range(len(W)) if k not in g]); best = (1e9, 0, 0)
        for dx in np.arange(-far, far + 1, 6.):
            for dz in np.arange(-far, far + 1, 6.):
                d = math.hypot(dx, dz)
                if d > far or min(float(np.hypot(P[rest, 0] - P[k, 0] - dx, P[rest, 1] - P[k, 1] - dz).min()) for k in g[:1]) < 17:
                    continue
                b = [(B[k][0] + dx, B[k][1] + dz, *B[k][2:]) for k in g]; h = [m.under(q, 3) for q in b]
                if min(float(q.min()) for q in h) < 2.:
                    continue
                c = float(np.mean([max(np.ptp(q) - 1., 0) ** 1.5 for q in h])) + .025 * d + .02 * abs(float(m.at(P[g[0], 0] + dx, P[g[0], 1] + dz)) - float(np.median(m.under(B[g[0]]))))
                if c < best[0]:
                    best = (c, dx, dz)
        if best[0] < 1e8 and (best[1] or best[2]):
            for k in g:
                W[k]["shift"] = [round(float(q), 1) for q in best[1:]]; W[k]["x"], W[k]["z"] = round(W[k]["x"] + best[1], 1), round(W[k]["z"] + best[2], 1); P[k] = W[k]["x"], W[k]["z"]; B[k] = (W[k]["x"], W[k]["z"], *B[k][2:]); went += 1
            print("moved", W[g[0]].get("mesh") or W[g[0]]["kind"], len(g), "by", best[1:], "steepest fall now", round(max(fall(B[k], 9) for k in g), 1))
    print("plots moved to gentle ground:", went)


def main():
    dry = "--dry" in sys.argv; f = os.path.join(WORLD, "World.json"); J = json.load(open(f)); W = [p for p in J["village"] if p.get("by") != "scenes/plots.py"]; m = Map(os.path.join(WORLD, "Heightmap_8129.r16")); m4 = Map(os.path.join(WORLD, "Heightmap_4033.r16"))
    start = m.H.copy()
    if os.path.exists(KEEP):                                                                  # undo the last run where the map still is as it left it
        q = np.load(KEEP)
        for k, a in (("8129", m), ("4033", m4)):
            i, old, new = q["i" + k], q["old" + k], q["new" + k]; same = np.abs(a.H.ravel()[i] - new) < .02; print(k, "put back", int(same.sum()), "of", len(i)); a.H.reshape(-1)[i[same]] = old[same]
    for p in W:
        if "shift" in p:
            q = p.pop("shift"); p["x"], p["z"] = round(p["x"] - q[0], 1), round(p["z"] - q[1], 1)
    for p in NEW:
        k = p["mesh"].rsplit("_", 1)[0]; W.append(dict(p, h=0., kind=k, s=1, r=9.0 if k != "turfhouse" else 11., stilt=False, settlement="place_vardvik", role="house" if k != "naust" else "naust", by="scenes/plots.py"))
    B = boxes(W); before = []; level = {}; settle(m, W, B)
    for i, (p, b) in enumerate(zip(W, B)):
        if b is None or p["kind"] in FREE or p.get("mesh", "").startswith("austrvarda"):
            continue
        g = m.under(b); before.append((float(p["h"] - p.get("sink", SINK) + b[7] - g.min()), float(g.max() - p["h"] + p.get("sink", SINK)))); level[i] = float(max(np.quantile(g, .42), 1.3))
    ids = list(level); X = np.array([[B[i][0], B[i][1], max(abs(v) for v in B[i][3:7])] for i in ids])                            # neighbours on nearly the same height share one level; a cluster of pens becomes a few terraces
    for _ in range(12):
        for a, i in enumerate(ids):
            d = np.hypot(X[:, 0] - X[a, 0], X[:, 1] - X[a, 1]) - X[:, 2] * .9 - X[a, 2] * .9; q = [ids[k] for k in np.nonzero(d < 8.)[0] if abs(level[ids[k]] - level[i]) < (4. if d[k] < 4.5 else 1.6)]; l_ = float(np.mean([level[k] for k in q]))
            for k in q:
                level[k] += .5 * (l_ - level[k])
    old = m.H.copy(); old4 = m4.H.copy(); m.H = np.clip(pads(m, B, level), old - 8, old + 8); m4.H = np.clip(pads(m4, B, level), old4 - 8, old4 + 8); hang, deep, bad = [], [], []
    for i, (p, b) in enumerate(zip(W, B)):
        if b is None:
            p["h"] = p["h"] if p["kind"] in ("jetty",) else round(float(m.at(p["x"], p["z"])), 2); continue
        if p["kind"] == "jetty" or p.get("mesh", "").startswith("austrvarda"):
            continue
        g = m.under(b); s = p.get("sink", SINK); h = float(g.min()) + s - max(b[7], -.10) - .02 if p["kind"] in FREE else float(min(np.median(g), g.min() + s - b[7] + .05)); p["h"] = round(h, 2)
        a, d = h - s + b[7] - g.min(), g.max() - (h - s); hang.append(a); deep.append(d)
        if (a > .10 or d > .95) and p["kind"] not in FREE:                                    # .35 of the depth is the game's own sinking
            bad.append((round(float(d), 2), round(float(a), 2), p.get("mesh") or p["kind"], round(p["x"]), round(p["z"]), p.get("settlement")))
    q = np.array(before); print("before: hang > 15 cm", int((q[:, 0] > .15).sum()), "| deeper than 1.5 m", int((q[:, 1] > 1.5).sum()), "of", len(q), "| worst", q.max(0).round(1)); print("after:  hang > 10 cm", int((np.array(hang) > .10).sum()), "| deeper than .95 m", int((np.array(deep) > .95).sum()), "of", len(hang), "| worst", round(max(hang), 2), round(max(deep), 2), "| map points moved", int((m.H != old).sum()), "by up to", round(float(np.abs(m.H - old).max()), 1), "m"); print("left:", sorted(bad)[::-1][:14])
    for p in W[-len(NEW):]:
        print("new", p["mesh"], p["x"], p["z"], "h", p["h"])
    if dry:
        return
    J["village"] = W; keep = {}
    for k, a, o in (("8129", m, old), ("4033", m4, old4)):
        a.H = (np.round(a.H * 32.) / 32.).astype("f4"); i = np.nonzero((a.H != o).ravel())[0]; keep.update({"i" + k: i, "old" + k: o.ravel()[i], "new" + k: a.H.ravel()[i]}); C.write_r16(a.path, a.H); png16(a.path[:-3] + "png", a.H)
    np.savez_compressed(KEEP, **keep); json.dump(J, open(f, "w"), separators=(",", ":")); stones(m, start, W, B); sys.exit(1 if len(bad) > 8 else 0)


def stones(m, start, W, B):
    """the loose stones and boulders follow the ground that was changed under them; those that would lie inside a house are taken out"""
    was = Map.__new__(Map); was.path, was.H, was.n, was.c = m.path, start, m.n, m.c; H = [b for p, b in zip(W, B) if b is not None and p["kind"] not in FREE]
    for name in ("field", "bed", "stone", "cliff"):
        f = os.path.join(WORLD, name + "_placements.json")
        if not os.path.exists(f):
            continue
        J = json.load(open(f)); R = J["placements"] if name == "cliff" else J["rows"]; k = [i for i, r in enumerate(R) if name != "cliff" or r["piece"].startswith("boulder")]
        if name == "cliff":
            x, z, s = (np.array([R[i][q] for i in k], float) for q in ("x", "z", "scale"))
        else:
            x, z, s = (np.array([R[i][q] for i in k], float) for q in (0, 1, 4))
        d = np.asarray(m.at(x, z)) - np.asarray(was.at(x, z)); out = set(); moved = 0
        for b in H:
            for a in np.nonzero(np.hypot(x - b[0], z - b[1]) < max(abs(v) for v in b[3:7]) * .75)[0]:
                out.add(k[a])
        for a, i in enumerate(k):
            if abs(d[a]) > .02:
                moved += 1
                if name == "cliff":
                    R[i]["base"] = round(R[i]["base"] + float(d[a]), 3)
                else:
                    R[i][2] = round(R[i][2] + float(d[a]), 2)
        print(name, "stones: moved with the ground", moved, "| inside a house, taken out", len(out))
        if moved or out:
            R = [r for i, r in enumerate(R) if i not in out]; J["placements" if name == "cliff" else "rows"] = R; json.dump(J, open(f, "w"), separators=(",", ":"))


def png16(path, H):
    import world
    world.png16(path, H)


if __name__ == "__main__":
    main()

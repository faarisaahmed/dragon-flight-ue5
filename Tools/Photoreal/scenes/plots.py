"""The villages stand on their ground: a level pad with a bank under every house, byre and garth, cut into both height maps, and World.json's plots at the height of that ground.

  python3 Tools/Photoreal/bl.py --cmd python3 Tools/Photoreal/scenes/plots.py [--dry | --back]        the last step after the land (terrain/: reform, hills, placements, seal, lowmaps); before scenes/paths.py --apply

It also puts the houses along Vardvik's shore path that the home harbour lacked (NEW below; appended to World.json's list, so that no old plot changes its number or its mesh).
What it changed in the maps is kept in _cache/scenes/pads.npz: a second run first puts the old ground back. --back does only that (before crust.py place, whose eye for spikes must see the bare land). It ends with a check of every plot and exit code 1 if a house hangs or drowns. WORLD_DIR: another folder with copies of the maps, for trials."""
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


def needs(m, b, step=1.1):
    """the grid points whose height shows under a footprint: the corners of every map cell it touches"""
    x, z, t, a0, a1, b0, b1, _ = b; u, v = (q.ravel() for q in np.meshgrid(np.linspace(a0, a1, max(3, int((a1 - a0) / step) + 2)), np.linspace(b0, b1, max(3, int((b1 - b0) / step) + 2))))
    i, j = np.floor((x + u * math.cos(t) - v * math.sin(t) + SPAN / 2) / m.c).astype(int), np.floor((z - u * math.sin(t) - v * math.cos(t) + SPAN / 2) / m.c).astype(int); return {(q + dj, k + di) for q, k in set(zip(j.tolist(), i.tolist())) for dj in (0, 1) for di in (0, 1)}


def pads(m, B, level, soft=()):
    """the points a footprint leans on go to its level (two houses on one point: between them; a pen only takes what no house needs); from there a bank of about 1 in 2 runs out into the old slope"""
    H = m.H.copy(); own = {}; core = m.c * .5; out = max(11., 2.2 * m.c)
    for pens in (False, True):
        got = {}
        for i in level:
            if (i in soft) == pens:
                for q in needs(m, B[i]):
                    if q not in own:
                        got.setdefault(q, []).append(level[i])
        own.update({q: float(np.mean(v)) for q, v in got.items()})
    top, w = {}, {}
    for i in level:
        J, I, d = m.nodes(B[i], core + out)
        for j, k, q in zip(J.ravel(), I.ravel(), d.ravel()):
            if (j, k) in own or q > core + out:
                continue
            f = 1 - max(q - core, 0) / out; f = f * f * (3 - 2 * f) * (.35 if i in soft else 1.); old = m.H[j, k]; lim = .55 * max(q - core, 0); to = np.clip(old, level[i] - lim, level[i] + lim); to = old + (to - old) * min(1., f * 1.5); top[j, k] = top.get((j, k), 0.) + to * f; w[j, k] = w.get((j, k), 0.) + f
    for q, v in top.items():
        if w[q] > 1e-3:
            H[q] = v / w[q]
    for q, l_ in own.items():
        H[q] = l_
    return H


class Site:
    """where the plots stand, and what speaks against a place: steep ground, lake water, the sea, another plot, a neighbour on another level who leans on the same points of the map"""
    def __init__(s, m, W, B, J):
        sys.path.insert(0, os.path.join(ROOT, "Tools", "WorldBake")); import places_lib as pl  # noqa: E401
        s.m, s.W, s.B, s.pl = m, W, B, pl; s.T, kit = pl.Terrain(J, WORLD, 8129), pl.Kit(); s.K = [pl.plot_box(p, kit) for p in W]
        for i, p in enumerate(W):                                                             # the sheds and mews of the old kit need level ground as well: their footprint from the game's own list
            if B[i] is None and p["kind"] in ("shed", "mew", "ropewalk", "stickhall"):
                t = p["yaw"] - math.pi / 2; q = np.array(pl.box_corners(s.K[i])) - (p["x"], p["z"]); u, v = q[:, 0] * math.cos(t) - q[:, 1] * math.sin(t), -q[:, 0] * math.sin(t) - q[:, 1] * math.cos(t); B[i] = (p["x"], p["z"], t, float(u.min()), float(u.max()), float(v.min()), float(v.max()), 0.)
        s.P = np.array([[p["x"], p["z"]] for p in W], float); s.rad = np.array([math.hypot(k[4], k[5]) for k in s.K])
        s.use = [i for i, p in enumerate(W) if B[i] is not None and p["kind"] not in FREE and not p.get("mesh", "").startswith("austrvarda")]; s.soft = {i for i in s.use if W[i]["kind"] == "garth"}; s.lev = {i: s.level(B[i]) for i in s.use}; s.need = {i: needs(m, B[i]) for i in s.use}
        s.unit, i = {}, 0
        while i < len(W):                                                                     # a farm and its ring of pens go together
            g = [i]; i += 1
            while W[g[0]].get("from") == "farmstead" and i < len(W) and W[i].get("ring") is not None:
                g.append(i); i += 1
            s.unit.update({k: g for k in g})

    def level(s, b):
        return float(max(np.quantile(s.m.under(b), .42), 1.3))

    def box(s, k, dx, dz):
        q = s.K[k]; return (q[0] + dx, q[1] + dz, *q[2:])

    def wet(s, k, dx=0., dz=0.):
        x, z = s.pl.box_samples(s.box(k, dx, dz), 3); return bool((s.T.lake_at(x, z) > .45).any())

    def hits(s, k, dx, dz, g):
        """plots it would stand on (walls may touch walls)"""
        b = s.box(k, dx, dz); w = (*b[:4], b[4] + .6, b[5] + .6); near = np.nonzero(np.hypot(s.P[:, 0] - s.P[k, 0] - dx, s.P[:, 1] - s.P[k, 1] - dz) < s.rad + s.rad[k] + 8)[0]
        return [j for j in near if j not in g and not (s.W[k]["kind"] == "garth" and s.W[j]["kind"] == "garth") and s.pl.boxes_overlap(w, s.K[j])]

    def cost(s, g, dx, dz):
        d = math.hypot(dx, dz); c = .035 * d + .002 * d * d
        for k in g:
            if k not in s.lev:
                continue
            b = (s.B[k][0] + dx, s.B[k][1] + dz, *s.B[k][2:]); h = s.m.under(b, 5); hut = k not in s.soft; shore = s.W[k]["kind"] == "naust"
            if h.min() < (.25 if shore else 1.6) or s.wet(k, dx, dz):
                c += 60.
            if k == g[0] or d:
                c += 40. * len(s.hits(k, dx, dz, g))
            if s.W[k].get("by") == "scenes/plots.py":                                         # the houses of NEW have no old place to keep to: no pit in a steep brae for them, no bastion over an edge
                c += .3 * max(float(np.ptp(s.m.under((*b[:3], b[3] - 7, b[4] + 7, b[5] - 7, b[6] + 7, 0.), 5))) - 6., 0)
            l_ = float(max(np.quantile(h, .42), 1.3)); q = needs(s.m, b); e = np.array([s.m.H[n] for n in q]); share = 0.
            for j in s.lev:
                if j not in g and abs(s.P[j, 0] - b[0]) < 45 and abs(s.P[j, 1] - b[1]) < 45 and not q.isdisjoint(s.need[j]):
                    share += max(abs(l_ - s.lev[j]) - .6, 0) * (1.6 if j not in s.soft else .25)
            c += (1. if hut else .2) * (.5 * max(float(np.ptp(h)) - 1.2, 0) ** 1.3 + 1.2 * max(l_ - float(e.min()) - 2.5, 0) + .5 * max(float(e.max()) - l_ - 3.5, 0) + share)
        return c

    def move(s, g, dx, dz):
        for k in g:
            p = s.W[k]; q = p.get("shift", [0., 0.]); p["shift"] = [round(q[0] + dx, 1), round(q[1] + dz, 1)]; p["x"], p["z"] = round(p["x"] + dx, 1), round(p["z"] + dz, 1); s.P[k] = p["x"], p["z"]; s.K[k] = s.box(k, dx, dz)
            if s.B[k] is not None:
                s.B[k] = (p["x"], p["z"], *s.B[k][2:])
            if k in s.lev:
                s.lev[k], s.need[k] = s.level(s.B[k]), needs(s.m, s.B[k])

    def better(s, k, far, step, least=.5):
        """the best place for a plot (with its pens) within `far` metres; True if it went"""
        g = s.unit[k]; best = (s.cost(g, 0., 0.) - least, 0., 0.); n = int(far / step)
        for a in range(-n, n + 1):
            for b in range(-n, n + 1):
                if 0 < math.hypot(a, b) <= n + .01 and .035 * math.hypot(a, b) * step < best[0]:
                    c = s.cost(g, a * step, b * step)
                    if c < best[0]:
                        best = (c, a * step, b * step)
        if best[1] or best[2]:
            s.move(g, *best[1:]); return True
        return False

    def terraces(s):
        """the level of every pad: near its own ground, but plots that lean on the same points of the map stay within 0.7 m of each other, pens give way first"""
        ids = list(s.use); L = {i: s.lev[i] for i in ids}; pair = [(a, b) for n, a in enumerate(ids) for b in ids[n + 1:] if abs(s.P[a, 0] - s.P[b, 0]) < 60 and abs(s.P[a, 1] - s.P[b, 1]) < 60 and not s.need[a].isdisjoint(s.need[b])]
        for _ in range(400):
            most = 0.
            for a, b in pair:
                d = L[a] - L[b]; lim = .7 if a not in s.soft and b not in s.soft else .8; e = abs(d) - lim
                if e > .01:
                    wa, wb = (.15 if k in s.soft else 1. for k in (a, b)); e = math.copysign(e, d); L[a] -= e * wb / (wa + wb); L[b] += e * wa / (wa + wb); most = max(most, abs(e))
            if most < .03:
                break
        return L


def sunk(p):
    """how deep the game lowers a plot. Where settlements.py and vardvik_layout.py wrote more, it was for a house on a slope; on a level pad it only drowns the walls"""
    return min(p.get("sink", SINK), .5 if p["kind"] == "garth" else SINK) if p["kind"] not in FREE else p.get("sink", SINK)


def stand(m, p, b):
    """-> height of a plot on the finished ground, how far its lowest edge hangs, how deep its walls stand"""
    g = m.under(b); s = sunk(p); h = float(g.min()) + s - max(b[7], -.10) - .02 if p["kind"] in FREE else float(min(np.median(g), g.min() + s - b[7] + .05)); return round(h, 2), h - s + b[7] - float(g.min()), float(g.max()) - (h - s)


def settle(m, W, B, J):
    """first the farms and houses whose ground is a crag, an edge or water: to the nearest gentle ground; then, round by round, those that would still stand too deep on their pads, by as little as helps"""
    s = Site(m, W, B, J); went = set(); fall = lambda k: float(np.ptp(m.under(B[k], 9)))  # noqa: E731
    for k in s.use:
        if s.unit[k][0] == k and (fall(k) > 3.6 or s.wet(k) or s.hits(k, 0., 0., s.unit[k])) and k not in s.soft:
            if s.better(k, 16., 2.) or (fall(k) > 3.6 or s.wet(k)) and s.better(k, 72., 6.):
                went.add(k); s.better(k, 4., 1., .1)
    old = m.H
    for r in range(7):
        L = s.terraces(); m.H = pads(m, B, L, s.soft); bad = [k for k in s.use if k not in s.soft and (lambda q: q[2] > .93 or q[1] > .09)(stand(m, W[k], B[k]))]; m.H = old; print("  round", r, "too deep:", len(bad), flush=True); n = 0
        for k in bad:                                                                         # the house itself, or the neighbour that holds it
            for j in [k] + [j for j in s.use if j not in s.soft and j != k and math.hypot(*(s.P[j] - s.P[k])) < 45 and not s.need[j].isdisjoint(s.need[k])]:
                if s.better(j, 8. + 3 * r, 2., .12):
                    went.add(j); n += 1; break
        if not n:
            break
    L = s.terraces(); m.H = pads(m, B, L, s.soft)                                             # (the racks see the finished pads of their neighbours)
    for k, p in enumerate(W):                                                                 # a rack for nets on a brae: along to where it can stand
        if p["kind"] == "netrack" and B[k] is not None and (np.ptp(m.under(B[k], 5)) / (2 * max(s.K[k][4:6])) > .27 or s.wet(k)):
            c = [(np.ptp(m.under((B[k][0] + dx, B[k][1] + dz, *B[k][2:]), 5)) + .06 * math.hypot(dx, dz) + 50 * (len(s.hits(k, dx, dz, [k])) + s.wet(k, dx, dz)), dx, dz) for dx in np.arange(-30, 31, 3.) for dz in np.arange(-30, 31, 3.)]; c = min(c); s.move([k], float(c[1]), float(c[2])); went.add(k)
    m.H = old
    d = [math.hypot(*W[k]["shift"]) for k in s.use if W[k].get("shift")]; print("plots moved:", len(d), "| by metres, median and most", round(float(np.median(d)), 1) if d else 0, round(max(d), 1) if d else 0); return L, s


def main():
    dry, back = "--dry" in sys.argv, "--back" in sys.argv; f = os.path.join(WORLD, "World.json"); J = json.load(open(f)); W = [p for p in J["village"] if p.get("by") != "scenes/plots.py"]; m = Map(os.path.join(WORLD, "Heightmap_8129.r16")); m4 = Map(os.path.join(WORLD, "Heightmap_4033.r16"))
    start = m.H.copy()
    if os.path.exists(KEEP):                                                                  # undo the last run where the map still is as it left it
        q = np.load(KEEP)
        for k, a in (("8129", m), ("4033", m4)):
            i, old, new = q["i" + k], q["old" + k], q["new" + k]; same = np.abs(a.H.ravel()[i] - new) < .02; print(k, "put back", int(same.sum()), "of", len(i)); a.H.reshape(-1)[i[same]] = old[same]
    if back:                                                                                  # only that: the land without its pads, for the steps before this one
        for a in (m, m4):
            C.write_r16(a.path, a.H); png16(a.path[:-3] + "png", a.H)
        stones(m, start, J["village"], [None] * len(J["village"])); os.path.exists(KEEP) and os.remove(KEEP); return
    for p in W:
        if "shift" in p:
            q = p.pop("shift"); p["x"], p["z"] = round(p["x"] - q[0], 1), round(p["z"] - q[1], 1)
    for p in NEW:
        k = p["mesh"].rsplit("_", 1)[0]; W.append(dict(p, h=0., kind=k, s=1, r=9.0 if k != "turfhouse" else 11., stilt=False, settlement="place_vardvik", role="house" if k != "naust" else "naust", by="scenes/plots.py"))
    B = boxes(W); level, site = settle(m, W, B, dict(J, village=W)); B = site.B
    old = m.H.copy(); old4 = m4.H.copy(); m.H = np.clip(pads(m, B, level, site.soft), old - 8, old + 8); m4.H = np.clip(pads(m4, B, level, site.soft), old4 - 8, old4 + 8); m.H = np.round(m.H * 32) / 32; R = {True: [], False: []}; bad = []
    for i, (p, b) in enumerate(zip(W, B)):
        if b is None:
            p["h"] = p["h"] if p["kind"] in ("jetty",) else round(float(m.at(p["x"], p["z"])), 2); continue
        if p["kind"] == "jetty" or p.get("mesh", "").startswith("austrvarda"):
            continue
        p["h"], a, d = stand(m, p, b)
        if "sink" in p:
            p["sink"] = sunk(p)
        if p["kind"] not in FREE:
            R[i in site.soft].append((a, d))
            if a > .10 or d > .95:                                                            # .35 of the depth is the game's own sinking
                bad.append((round(d, 2), round(a, 2), p.get("mesh") or p["kind"], round(p["x"]), round(p["z"]), p.get("settlement")))
    for k, n in ((False, "houses"), (True, "pens")):
        q = np.array(R[k]); print(n, len(q), "| hang > 10 cm", int((q[:, 0] > .10).sum()), "| deeper than .95 m", int((q[:, 1] > .95).sum()), "| worst", q.max(0).round(2))
    h = m.H; r = [(j, i) for j, i in zip(*np.nonzero(h - old > 1.5)) if np.sort([h[j, i] - h[j + a, i + b] for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b])[2] > 4.]; print("map points moved", int((h != old).sum()), "by up to", round(float(np.abs(h - old).max()), 1), "m | corners of pads that stand up like a spike:", [(round(i * m.c - SPAN / 2), round(j * m.c - SPAN / 2)) for j, i in r]); print("left:", sorted(bad)[::-1][:14])
    far = np.argwhere(np.abs(h - old) > 4.5)
    for j, i in far[:: max(1, len(far) // 8)]:
        k = int(np.argmin(np.hypot(site.P[:, 0] - i * m.c + SPAN / 2, site.P[:, 1] - j * m.c + SPAN / 2))); print("  ground moved", round(float(h[j, i] - old[j, i]), 1), "m at", round(i * m.c - SPAN / 2), round(j * m.c - SPAN / 2), "near plot", k, W[k].get("mesh") or W[k]["kind"], W[k].get("shift"))
    if dry:
        return
    J["village"] = W; keep = {}
    for k, a, o in (("8129", m, old), ("4033", m4, old4)):
        a.H = (np.round(a.H * 32.) / 32.).astype("f4"); i = np.nonzero((a.H != o).ravel())[0]; keep.update({"i" + k: i, "old" + k: o.ravel()[i], "new" + k: a.H.ravel()[i]}); C.write_r16(a.path, a.H); png16(a.path[:-3] + "png", a.H)
    np.savez_compressed(KEEP, **keep); json.dump(J, open(f, "w"), separators=(",", ":")); stones(m, start, W, B); sys.exit(1 if len([q for q in bad if not q[2].startswith("garth")]) > 8 else 0)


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

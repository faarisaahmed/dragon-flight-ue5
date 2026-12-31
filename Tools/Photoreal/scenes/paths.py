"""The footpaths of the settlements the way feet make them: by least effort over the height map of today, round houses and walls, few and shared, wide where many go.

  python3 Tools/Photoreal/bl.py --cmd python3 Tools/Photoreal/scenes/paths.py [ids ...] [--apply]

Settlements.json joins every door to its neighbours by straight lines. Here the places that matter (doors, byres, racks, boats, gates, squares, cairns and the forks between them) stay
where they are, with their tags. Of the straight joins only those are kept that people need (a tree, and a short cut where the way round would be more than twice as long); each is walked
again over a grid of 1 to 2 m: climbing costs, more than 25 degrees is hardly possible, water and houses are closed, and ground that is trodden already is cheap, so that ways join.
-> World/Paths.json: the "paths" of Settlements.json (same form), each node with a fifth number, the width of the trodden earth in metres. --apply: also into World/Settlements.json."""
import heapq
import json
import math
import os
import sys

import numpy as np
from scipy.ndimage import map_coordinates
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WORLD = os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World")
SPAN = 45000.
OPEN = ("square", "deedpost", "faering", "jetty", "cairn")                                   # what one walks over or round without a plan


def footprints(W):
    """for each plot (x, z, turn, box) of the exported mesh it gets (DragonVillage.cpp: by name, or by its place in the list)"""
    M, V, out = {}, {}, {}; d = os.path.join(ROOT, "Data", "Photoreal", "Village")
    for f in ("harbour", "stone_turf"):
        M.update(json.load(open(os.path.join(d, f"MANIFEST_{f}.json")))["files"])
    for i, p in enumerate(W):
        k = p["kind"]; v = V.setdefault(k, [q for q in "abcd" if os.path.exists(os.path.join(d, f"{k}_{q}.glb"))])
        if k in OPEN or not (v or p.get("mesh")):
            continue
        q = M.get((p.get("mesh") or f"{k}_{v[((i + 1) * 7919) % len(v)]}") + ".glb", {}); lo, hi = q.get("bounds_min"), q.get("bounds_max"); s = p.get("s", 1.)
        if lo:
            out[i] = (p["x"], p["z"], p["yaw"] - math.pi / 2, (lo[0] + .5) * s, (hi[0] - .5) * s, (lo[1] + .5) * s, (hi[1] - .5) * s)
    return out


class Land:
    def __init__(s):
        a = np.memmap(os.path.join(WORLD, "Heightmap_8129.r16"), "<u2", "r"); s.n = int(round(len(a) ** .5)); s.a = a.reshape(s.n, s.n); s.c = SPAN / (s.n - 1)

    def __call__(s, x, z):
        x, z = np.asarray(x, "f8"), np.asarray(z, "f8"); u, v = (x + SPAN / 2) / s.c, (z + SPAN / 2) / s.c; i0, i1, j0, j1 = int(u.min()) - 2, int(u.max()) + 4, int(v.min()) - 2, int(v.max()) + 4
        q = (s.a[j0:j1, i0:i1].astype("f4") - 32768.) / 32.; return map_coordinates(q, [v - j0, u - i0], order=1, mode="nearest")


def noise(x, z, wl, seed):
    x, z = x / wl + seed * 17.3, z / wl + seed * 5.1; i, j = np.floor(x), np.floor(z); u, v = x - i, z - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    h = lambda a, b: np.modf(np.abs(np.sin(a * 127.1 + b * 311.7) * 43758.5453))[0]  # noqa: E731
    return (h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v


STEPS = [(dj, di) for dj in range(-2, 3) for di in range(-2, 3) if math.gcd(dj, di) == 1]        # 16 directions, so that a way across a slope is not a staircase


def walk(L, a, b, houses, made):
    """the way from a to b as points; made: ways trodden before"""
    d = math.dist(a, b); cell = 1. if d < 160 else 2.; m = min(30. + .5 * d, 170.); x0, z0 = min(a[0], b[0]) - m, min(a[1], b[1]) - m; ni, nj = int((abs(a[0] - b[0]) + 2 * m) / cell) + 1, int((abs(a[1] - b[1]) + 2 * m) / cell) + 1
    X, Z = np.meshgrid(x0 + np.arange(ni) * cell, z0 + np.arange(nj) * cell); H = L(X, Z); gz, gx = np.gradient(H, cell); C = 1. + .9 * noise(X, Z, 23., 3) + .5 * noise(X, Z, 7., 5) + .8 * np.hypot(gx, gz)
    C = np.where(H < 1.2, C + 60., C)
    for x, z, t, a0, a1, b0, b1 in houses:
        if x0 - 20 < x < x0 + ni * cell + 20 and z0 - 20 < z < z0 + nj * cell + 20:
            u, v = X - x, -(Z - z); p, q = u * math.cos(t) + v * math.sin(t), -u * math.sin(t) + v * math.cos(t); C += 40. * ((p > a0) & (p < a1) & (q > b0) & (q < b1)) + 1.5 * ((p > a0 - 1.2) & (p < a1 + 1.2) & (q > b0 - 1.2) & (q < b1 + 1.2))
    if len(made):
        T = np.zeros(X.shape, bool); q = made[(made[:, 0] > x0) & (made[:, 0] < x0 + (ni - 1) * cell) & (made[:, 1] > z0) & (made[:, 1] < z0 + (nj - 1) * cell)]
        T[np.round((q[:, 1] - z0) / cell).astype(int), np.round((q[:, 0] - x0) / cell).astype(int)] = True; C = np.where(T, np.minimum(C, 60.) * .32, C)
    id_ = np.arange(ni * nj).reshape(nj, ni); I, J, V = [], [], []
    for dj, di in STEPS:
        s0, s1 = (slice(max(0, -dj), nj - max(0, dj)), slice(max(0, -di), ni - max(0, di))), (slice(max(0, dj), nj + min(0, dj)), slice(max(0, di), ni + min(0, di)))
        l_ = math.hypot(dj, di) * cell; g = np.abs(H[s1] - H[s0]) / l_; w = l_ * (C[s0] + C[s1]) / 2 * (1 + 9. * g * g / .09 + np.where(g > .46, 90. * (g - .46), 0)); I.append(id_[s0].ravel()); J.append(id_[s1].ravel()); V.append(w.ravel())
    n = ni * nj; G = coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), (n, n)).tocsr(); at = lambda p: int(round((p[1] - z0) / cell)) * ni + int(round((p[0] - x0) / cell))  # noqa: E731
    _, pre = dijkstra(G, indices=at(a), return_predecessors=True); k, r = at(b), []
    while k >= 0:
        r.append((x0 + (k % ni) * cell, z0 + (k // ni) * cell)); k = pre[k]
    r = np.array(r[::-1]); r[0], r[-1] = a[:2], b[:2]; return r


def even(p, step, soft=2):
    """the same way, its corners walked round, a point every `step` metres"""
    for _ in range(soft):
        if len(p) > 2:
            q = p.copy(); q[1:-1] = .25 * p[:-2] + .5 * p[1:-1] + .25 * p[2:]; p = q
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; n = max(1, int(round(s[-1] / step))); t = np.linspace(0, s[-1], n + 1); return np.stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], 1)


def settle(L, S, F, W):
    P = S.get("paths") or {}; N, K = [list(q) for q in P.get("nodes") or []], P.get("links") or []; went = [W[i] for i in S.get("plots", []) if "shift" in W[i]]
    for n in N:                                                                               # doors go with the houses that scenes/plots.py had to move
        if n[3] not in ("path", "boat", "cairn", "rack") and went:
            p = min(went, key=lambda p: math.hypot(p["x"] - p["shift"][0] - n[0], p["z"] - p["shift"][1] - n[1]))
            if math.hypot(p["x"] - p["shift"][0] - n[0], p["z"] - p["shift"][1] - n[1]) < 13:
                n[0], n[1] = round(n[0] + p["shift"][0], 1), round(n[1] + p["shift"][1], 1)
    if not K:
        return None
    nb = {}
    for a, b in K:
        nb.setdefault(a, set()).add(b); nb.setdefault(b, set()).add(a)
    key = [i for i in range(len(N)) if N[i][3] != "path" or len(nb.get(i, ())) != 2]; ks = set(key); seg = {}
    for i in key:                                                                              # the straight chains between the places that matter
        for j in nb.get(i, ()):
            p, q, l_ = i, j, math.dist(N[i][:2], N[j][:2])
            while q not in ks:
                r = next(iter(nb[q] - {p}), None)
                if r is None:
                    break
                l_ += math.dist(N[q][:2], N[r][:2]); p, q = q, r
            if q in ks and q != i:
                e = (min(i, q), max(i, q)); seg[e] = min(seg.get(e, 1e9), l_)
    for i in S.get("plots", []):
        if W[i].get("by") == "scenes/plots.py":
            q = F[i]; N.append([round(q[0] + (q[4] + 1.2) * math.cos(q[2]), 1), round(q[1] - (q[4] + 1.2) * math.sin(q[2]), 1), 0., "door"]); key.append(len(N) - 1)
    near = [k for k in key if N[k][3] != "path"]                                               # neighbours that no line joined: a yard has more sense than the old net
    for i in near:
        for j in sorted(near, key=lambda j: math.dist(N[i][:2], N[j][:2]))[1:4]:
            d = math.dist(N[i][:2], N[j][:2])
            if d < 60:
                seg.setdefault((min(i, j), max(i, j)), d)
    keep = {}

    def far(a, b, top):
        q, seen = [(0., a)], {}
        while q:
            d, i = heapq.heappop(q)
            if i == b:
                return d
            if i in seen or d > top:
                continue
            seen[i] = d
            for j, w in keep.get(i, {}).items():
                heapq.heappush(q, (d + w, j))
        return 1e9
    use = []
    for (a, b), l_ in sorted(seg.items(), key=lambda q: q[1]):
        if far(a, b, 2.4 * max(l_, 25.)) > 2.4 * max(l_, 25.):
            keep.setdefault(a, {})[b] = keep.setdefault(b, {})[a] = l_; use.append((a, b, l_))
    # who goes where: from every door to the others, to boats and racks -> how many use each piece
    adj, go = keep, {}
    for s in near:
        q, seen, pre = [(0., s, -1)], {}, {}
        while q:
            d, i, p = heapq.heappop(q)
            if i in seen:
                continue
            seen[i], pre[i] = d, p
            for j, w in adj.get(i, {}).items():
                heapq.heappush(q, (d + w, j, i))
        for t in near:
            if t in seen and t != s:
                w = math.exp(-seen[t] / 260.); i = t
                while pre[i] >= 0:
                    e = (min(i, pre[i]), max(i, pre[i])); go[e] = go.get(e, 0) + w; i = pre[i]
    houses = [F[i] for i in S.get("plots", []) if i in F]
    made, ways = np.zeros((0, 2)), []
    for a, b, l_ in sorted(use, key=lambda q: -go.get(q[:2], 0)):
        w = walk(L, N[a][:2], N[b][:2], houses, made); f = even(w, .5, 6); made = np.concatenate([made, f]); ways.append((a, b, f, go.get((a, b), 0)))
    top = max([q[3] for q in ways] + [1e-6]); nodes = [list(N[k][:4]) + [.7] for k in key]; new = {k: i for i, k in enumerate(key)}; links, grid = [], {}
    for a, b, f, g in ways:                                                                   # ways that ran together become one: a point within a metre of an older one is that one
        p = even(f, 6. if len(f) > 60 else 3., 0); w = .55 + 1.55 * (g / top) ** .5; last = new[a]; nodes[new[a]][4] = max(nodes[new[a]][4], round(w, 2)); nodes[new[b]][4] = max(nodes[new[b]][4], round(w, 2))
        for i, q in enumerate(p[1:-1], 1):
            c = (int(q[0] // 2), int(q[1] // 2)); hit = next((k for dx in (-1, 0, 1) for dz in (-1, 0, 1) for k in grid.get((c[0] + dx, c[1] + dz), ()) if math.dist(nodes[k][:2], q) < 1.9), None)
            if hit is None:
                hit = len(nodes); nodes.append([round(float(q[0]), 1), round(float(q[1]), 1), 0., "path", round(w * (.8 + .4 * float(noise(q[0], q[1], 11., 9))), 2)]); grid.setdefault(c, []).append(hit)
            else:
                nodes[hit][4] = max(nodes[hit][4], round(w, 2))
            if hit != last:
                links.append((min(hit, last), max(hit, last))); last = hit
        if last != new[b]:
            links.append((min(last, new[b]), max(last, new[b])))
    links = sorted(set(links)); h = L([q[0] for q in nodes], [q[1] for q in nodes]) if len(nodes) > 1 else [0]
    for q, z in zip(nodes, h):
        q[2] = round(float(z), 2)
    sl = np.array([abs(nodes[a][2] - nodes[b][2]) / max(math.dist(nodes[a][:2], nodes[b][:2]), .5) for a, b in links]); ln = lambda n, k: sum(math.dist(n[a][:2], n[b][:2]) for a, b in k)  # noqa: E731
    print(S["id"], "metres", round(ln(N, K)), "->", round(ln(nodes, links)), "| joins", len(seg), "->", len(use), "| steeper than 25 degrees", round(float((sl > .466).mean()) * 100, 1), "%, steepest", round(math.degrees(math.atan(sl.max()))), flush=True)
    return dict(nodes=nodes, links=[list(e) for e in links])


def main():
    a = sys.argv[1:]; apply = "--apply" in a; want = [q for q in a if not q.startswith("--")]; f = os.path.join(WORLD, "Settlements.json"); J = json.load(open(f)); W = json.load(open(os.path.join(WORLD, "World.json")))["village"]; L = Land(); F = footprints(W); new = [i for i, p in enumerate(W) if p.get("by") == "scenes/plots.py"]
    g = os.path.join(WORLD, "Paths.json"); out = json.load(open(g)) if want and os.path.exists(g) else dict(note="The paths of Settlements.json walked by least effort (scenes/paths.py). nodes: x, z, height, tag, width of the trodden earth in metres.", settlements={})
    old = os.path.join(ROOT, "Data", "World", "Settlements.json"); O = {q["id"]: q for q in json.load(open(old))["settlements"]}                                   # after --apply: again from the first net, never from an answer of this script
    for S in J["settlements"]:
        if want and S["id"] not in want:
            continue
        if S["id"] == "place_vardvik":                                                        # the new houses on the shore path
            S["plots"] = sorted(set(S["plots"]) | set(new)) if apply else S["plots"] + [i for i in new if i not in S["plots"]]
        n0 = (S.get("paths") or {}).get("nodes") or [[]]; src = O.get(S["id"], S) if len(n0[0]) > 4 else S; r = settle(L, dict(S, paths=src.get("paths")), F, W)
        if r:
            out["settlements"][S["id"]] = r
            if apply:
                S["paths"] = r
    json.dump(out, open(g, "w"), separators=(",", ":"))
    if apply:
        json.dump(J, open(f, "w"), separators=(",", ":"))


main()

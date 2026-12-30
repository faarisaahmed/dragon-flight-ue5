"""Every spot of the world whose ground must stay where it is.  -> list of (x, z, r, blend, kind).  Read only."""
import glob
import json
import math
import os
import sys

import numpy as np

import common as C

sys.path.insert(0, os.path.join(C.ROOT, "Tools", "WorldBake"))


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


BOX = {}                                                 # the true footprint of every building: (x, z) -> (cx, cz, ux, uz, half length, half width)


STACKS = []                                             # named rock stacks: (x, z)


MOVED = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "moved.json")))        # what left the plug (reform.py)


def moved_nodes():
    """the path nodes of place_vardvik that go another way now: number -> (x, z)"""
    out = {int(k): tuple(v) for k, v in MOVED["nodes"].items()}
    for c in MOVED["chains"]:
        L = np.array(c["along"], float); d = np.r_[0, np.cumsum(np.hypot(*np.diff(L, axis=0).T))]; t = np.linspace(0, d[-1], len(c["nodes"]) + 2)[1:-1]
        out.update({n: (round(float(np.interp(q, d, L[:, 0])), 1), round(float(np.interp(q, d, L[:, 1])), 1)) for n, q in zip(c["nodes"], t)})
    return out


def pins():
    import places_lib as pl
    W = C.world()
    for k, v in MOVED["plots"].items():
        W["village"][int(k)] = dict(W["village"][int(k)], **v)
    out = []

    def add(x, z, r, blend, kind):
        if abs(x) < 22400 and abs(z) < 22400:
            out.append((float(x), float(z), float(r), float(blend), kind))

    kit = pl.Kit()
    for p in W["village"]:                                   # houses, walls, posts: the footprint and a yard
        b = pl.plot_box(p, kit)
        BOX[(round(float(p["x"]), 2), round(float(p["z"]), 2))] = tuple(float(q) for q in b)
        r = max(float(np.hypot(b[4], b[5])), float(p.get("r", 0)) * float(p.get("s") or 1))
        add(p["x"], p["z"], r + 6, 34 + 0.5 * r, "plot")
    for p in W["pads"]:
        add(p["x"], p["z"], p["r"] + 10, 120, "pad")
    for s in json.load(open(os.path.join(C.OLD, "Settlements.json")))["settlements"]:
        add(s["x"], s["z"], 24, 80, "settlement")
        N = s["paths"].get("nodes", [])
        if s["id"] == "place_vardvik":
            for k, v in moved_nodes().items():
                N[k] = [*v, *N[k][2:]]
        for n in N:
            add(n[0], n[1], 5, 26, "path" if n[3] == "path" else "node")      # way points only carry a height, which world.py writes anew
        for a, b in s["paths"].get("links", []):
            (x0, z0), (x1, z1) = N[a][:2], N[b][:2]
            d = np.hypot(x1 - x0, z1 - z0)
            for t in np.arange(8, d, 8) / max(d, 1e-6):
                add(x0 + (x1 - x0) * t, z0 + (z1 - z0) * t, 6, 26, "path")
        for b in s["boats"]:
            add(b[0], b[1], 12, 40, "boat")
    for p in json.load(open(os.path.join(C.OLD, "Places.json")))["places"]:
        k = p["kind"]
        if str(p.get("id", "")).startswith("stack_"):
            STACKS.append((float(p["x"]), float(p["z"])))
        r = {"perch": 9, "viewpoint": 14, "landmark": 16, "picture_stone": 12, "lair_candidate": 24, "cairn": 14, "story_lair": 34}[k]
        add(p["x"], p["z"], max(r, p["r"] + 6), 16 if k == "perch" else 26, k)          # evolve.py keeps the spot itself (3 m) where that ground is steep
    H = json.load(open(os.path.join(C.OLD, "Hunt.json")))
    for c in H["camps"]:
        add(*c["centre"], c["clearingOuter"] + 30, 160, "camp")
        for s in c["spots"]:
            add(s["x"], s["y"], 12, 40, "spot")

    def line(pts, r, blend, kind, step=8.0):
        for (x0, z0), (x1, z1) in zip(pts[:-1], pts[1:]):
            n = max(1, int(np.hypot(x1 - x0, z1 - z0) / step))
            for t in np.linspace(0, 1, n + 1):
                add(x0 + (x1 - x0) * t, z0 + (z1 - z0) * t, r, blend, kind)

    for r in H["roads"]:
        line([q[:2] for q in r["points"]], 16, 90, "road")
    line([q[:2] for q in W["rivers"][117]["pts"]], 9, 40, "river")      # the hunt road's ford is on this stream
    for b in H["beacons"]:
        add(b["x"], b["y"], 16, 80, "beacon")

    # every coordinate in the site files and the story's points
    def walk(o, kind, r):
        if isinstance(o, dict):
            if num(o.get("x")) and num(o.get("y", o.get("z"))) and abs(o["x"]) + abs(o.get("y", o.get("z"))) > 400:
                add(o["x"], o.get("y", o.get("z")), min(max(r, float(o.get("r", 0) if num(o.get("r", 0)) else 0)), 210), 60, kind)
            for k, v in o.items():
                if k not in ("grid", "seaDir", "wind", "dir"):
                    walk(v, kind, r)
        elif isinstance(o, list):
            if 2 <= len(o) <= 4 and all(num(v) for v in o) and abs(o[0]) + abs(o[1]) > 400:
                add(o[0], o[1], r, 60, kind)
            else:
                for v in o:
                    walk(v, kind, r)

    for f in sorted(glob.glob(os.path.join(C.ROOT, "Data", "Sites", "*.json"))):
        walk(json.load(open(f)), "site:" + os.path.basename(f)[:-5], 13)
    L = json.load(open(os.path.join(C.ROOT, "Data", "Sites", "lundr.json")))["wood"]
    add(L["x"], L["y"], L["r"] + 30, 160, "site:lundr")
    add(L["openX"], L["openY"], L["openR"] + 20, 160, "site:lundr")
    for ln in json.load(open(os.path.join(C.ROOT, "Data", "Sites", "ketill.json"))).get("road", []):
        add(ln[0], ln[1], 12, 50, "site:ketill")
    for f in sorted(glob.glob(os.path.join(C.ROOT, "Data", "Story", "chapters", "*.json"))):
        walk(json.load(open(f)).get("points", {}), "story", 13)
    # the lone hut at Kaupangr's cairn: a 100 m wall would otherwise stand over it
    return [(p[0], p[1], p[2], max(p[3], 170.0), p[4]) if math.hypot(p[0] - 17672, p[1] + 5342) < 25 else p for p in out]


if __name__ == "__main__":
    import collections
    P = pins()
    print(len(P), collections.Counter(p[4] for p in P))

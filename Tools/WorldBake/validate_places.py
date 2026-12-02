#!/usr/bin/env python3
"""validate_places.py - check Settlements.json, Places.json and World.json's plots (IMPL_M3 §6.3, last bullet).

    python3 Tools/WorldBake/validate_places.py [--world Data/World/World.json] [--settlements <world dir>/Settlements.json]
                                               [--places <world dir>/Places.json] [--data Data/World] [-v]

Checks (each failure one line; warnings never fail):
  schema       both files: version 1, every field present with the right type; enums legal (settlement
               types, place kinds, flags, path tags, plot roles); ids unique; path links inside the node list
  counts       perch >= 400, viewpoint = 33 (one per World.json island), picture_stone = 20, story_lair = 3,
               lair_candidate 12-18, cairn >= 12
  names        every Places "name", every settlement id and every plot "landmark" is a Places.csv id;
               every place's "isle" and every settlement's "isle" is a World.json island id
  regard       the 12 Regard settlements (DragonCore::SettlementIds) present with their index; -1 for the rest
  plots        every settlement plot index inside World.json "village", tagged with that settlement (or
               untagged before vardvik_layout.py has run: a warning); every settlement cairn in Places.json
  ground       (every plot settlements.py wrote and every Norse-kit plot; the web layout's houses that
               vardvik_layout.py keeps are counted in a warning)
               no plot in lake water (Masks_4096 A) or in the sea; none on a slope > 0.35 (the rise across its
               footprint; stilt houses (on slopes by design) and posts are skipped; a naust's bank is
               checked as settlements.py lays it: front in the shore band, back <= 6.5 m above it)
  overlaps     no two plot footprints overlapping (kit_stats / kit_norse_stats bounds; garth walls may
               join each other)

Exit 0 when clean, 1 on any failure.
"""

import argparse
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import places_lib as pl  # noqa: E402

REGARD_IDS = ["place_vardvik", "place_skarfasker", "place_hagey", "place_saetrey", "place_kaupangr",
              "place_inis_chaorainn", "place_inis_ghiuthais", "place_hrimey", "place_hjallnes",
              "place_grasey", "place_lyngey", "place_ketilshofn"]
TYPES = {"home_port", "hamlet", "farmstead", "shieling", "market", "gaelic", "croft", "camp", "works"}
KINDS = {"perch", "viewpoint", "picture_stone", "lair_candidate", "story_lair", "cairn", "landmark"}
FLAGS = {"roof", "authored", "wind", "listen", "lit", "tithe", "gaelic"}
TAGS = {"door", "byre", "rack", "boat", "square", "gate", "cairn", "path"}
ROLES = {"house", "hall", "byre", "boatshed", "workshop", "rack", "wall", "cairn", "square", "hut", "mew", "sling",
         "post", "landmark", "depot", "jetty", "boat"}   # (M3 round 2) the shore band
BANK_RISE = 6.5


class Report:
    def __init__(self, verbose):
        self.fails = []
        self.warns = []
        self.verbose = verbose

    def fail(self, msg):
        self.fails.append(msg)

    def warn(self, msg):
        self.warns.append(msg)


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def check_settlements(doc, rep, village, isle_ids, csv_ids):
    if doc.get("version") != 1:
        rep.fail("Settlements.json: version must be 1")
    sets = doc.get("settlements")
    if not isinstance(sets, list):
        rep.fail("Settlements.json: 'settlements' must be an array")
        return []
    seen = set()
    for k, s in enumerate(sets):
        where = f"Settlements.json settlements[{k}] ({s.get('id', '?')})"
        for key, typ in (("id", str), ("isle", str), ("type", str), ("cairn", str)):
            if not isinstance(s.get(key), typ):
                rep.fail(f"{where}: '{key}' must be a string")
        for key in ("x", "z", "h", "r"):
            if not num(s.get(key)):
                rep.fail(f"{where}: '{key}' must be a number")
        if not isinstance(s.get("regard"), int):
            rep.fail(f"{where}: 'regard' must be an integer")
        sid = s.get("id", "")
        if sid in seen:
            rep.fail(f"{where}: duplicate id")
        seen.add(sid)
        if s.get("type") not in TYPES:
            rep.fail(f"{where}: type '{s.get('type')}' is not one of {sorted(TYPES)}")
        if s.get("isle") not in isle_ids:
            rep.fail(f"{where}: isle '{s.get('isle')}' is not a World.json island id")
        if csv_ids is not None and sid not in csv_ids:
            rep.fail(f"{where}: id is not in Places.csv")
        want = REGARD_IDS.index(sid) if sid in REGARD_IDS else -1
        if s.get("regard") != want:
            rep.fail(f"{where}: regard {s.get('regard')} should be {want}")
        plots = s.get("plots")
        if not isinstance(plots, list) or not all(isinstance(i, int) for i in plots):
            rep.fail(f"{where}: 'plots' must be an array of integers")
            plots = []
        untagged = 0
        for i in plots:
            if i < 0 or i >= len(village):
                rep.fail(f"{where}: plot index {i} is outside World.json village ({len(village)})")
                continue
            tag = village[i].get("settlement")
            if not tag:
                untagged += 1
            elif tag != sid:
                rep.fail(f"{where}: plot {i} is tagged '{tag}'")
        if untagged:
            rep.warn(f"{where}: {untagged} plots untagged (vardvik_layout.py not run yet?)")
        for b in s.get("boats", []):
            if not (isinstance(b, list) and len(b) == 3 and all(num(v) for v in b)):
                rep.fail(f"{where}: boats entries must be [x, z, yaw]")
                break
        paths = s.get("paths", {})
        nodes = paths.get("nodes", []) if isinstance(paths, dict) else None
        links = paths.get("links", []) if isinstance(paths, dict) else None
        if not isinstance(nodes, list) or not isinstance(links, list):
            rep.fail(f"{where}: 'paths' must be {{nodes: [], links: []}}")
            continue
        for j, n in enumerate(nodes):
            if not (isinstance(n, list) and len(n) == 4 and all(num(v) for v in n[:3]) and n[3] in TAGS):
                rep.fail(f"{where}: paths.nodes[{j}] must be [x, z, h, tag] with tag in {sorted(TAGS)}")
                break
        for j, lk in enumerate(links):
            if not (isinstance(lk, list) and len(lk) == 2 and all(isinstance(v, int) and 0 <= v < len(nodes) for v in lk)):
                rep.fail(f"{where}: paths.links[{j}] must be two node indices")
                break
    for k, rid in enumerate(REGARD_IDS):
        if rid not in seen:
            rep.fail(f"Settlements.json: Regard settlement {rid} (index {k}) is missing")
    return sets


def check_places(doc, rep, isle_ids, csv_ids, n_isles):
    if doc.get("version") != 1:
        rep.fail("Places.json: version must be 1")
    places = doc.get("places")
    if not isinstance(places, list):
        rep.fail("Places.json: 'places' must be an array")
        return []
    seen = set()
    counts = {}
    for k, q in enumerate(places):
        where = f"Places.json places[{k}] ({q.get('id', '?')})"
        for key in ("id", "kind", "isle", "name"):
            if not isinstance(q.get(key), str):
                rep.fail(f"{where}: '{key}' must be a string")
        for key in ("x", "z", "h", "yaw", "r", "prom", "fireH"):
            if not num(q.get(key)):
                rep.fail(f"{where}: '{key}' must be a number")
        if q.get("id") in seen:
            rep.fail(f"{where}: duplicate id")
        seen.add(q.get("id"))
        if q.get("kind") not in KINDS:
            rep.fail(f"{where}: kind '{q.get('kind')}' is not one of {sorted(KINDS)}")
        counts[q.get("kind")] = counts.get(q.get("kind"), 0) + 1
        fl = q.get("flags")
        if not isinstance(fl, list) or any(f not in FLAGS for f in fl):
            rep.fail(f"{where}: flags {fl} must be a subset of {sorted(FLAGS)}")
        if q.get("isle") not in isle_ids:
            rep.fail(f"{where}: isle '{q.get('isle')}' is not a World.json island id")
        nm = q.get("name", "")
        if nm and csv_ids is not None and nm not in csv_ids:
            rep.fail(f"{where}: name '{nm}' is not in Places.csv")
        if q.get("kind") == "landmark" and csv_ids is not None and q.get("id") not in csv_ids:
            rep.fail(f"{where}: landmark id is not in Places.csv")
    c = counts.get
    if c("perch", 0) < 400:
        rep.fail(f"Places.json: {c('perch', 0)} perches (>= 400)")
    if c("viewpoint", 0) != n_isles:
        rep.fail(f"Places.json: {c('viewpoint', 0)} viewpoints (= {n_isles}, one per island)")
    if c("picture_stone", 0) != 20:
        rep.fail(f"Places.json: {c('picture_stone', 0)} picture stones (= 20)")
    if c("story_lair", 0) != 3:
        rep.fail(f"Places.json: {c('story_lair', 0)} story lairs (= 3)")
    if not 12 <= c("lair_candidate", 0) <= 18:
        rep.fail(f"Places.json: {c('lair_candidate', 0)} lair candidates (12-18)")
    if c("cairn", 0) < 12:
        rep.fail(f"Places.json: {c('cairn', 0)} cairns (>= 12)")
    vis = {}
    for q in places:
        if q.get("kind") == "viewpoint":
            vis[q.get("isle")] = vis.get(q.get("isle"), 0) + 1
    for iid in isle_ids:
        if vis.get(iid, 0) != 1:
            rep.fail(f"Places.json: island {iid} has {vis.get(iid, 0)} viewpoints (1)")
    rep.counts = counts
    return places


# The web layout's kit (Varðvík before M3). Its houses were laid on terrain carved at 16k and stand on
# ground the 8129 map smooths into steep rises; vardvik_layout.py keeps most of them where they were.
LEGACY_KINDS = {"cottage", "turf", "longhouse", "hallhouse", "tall", "stilt", "shed", "square"}


def judged(p):
    """Plots whose ground and overlaps are ours to judge: everything settlements.py lays, and every Norse-kit
    plot (Varðvík's new walls, cairns, Austrvarða...). The web layout's houses, kept or re-tagged by
    vardvik_layout.py, are counted in a warning instead (validating them would fail on inherited ground)."""
    if p.get("by") == "settlements.py":
        return True
    return bool(p.get("by")) and p.get("kind") not in LEGACY_KINDS


def check_ground(T, kit, village, rep):
    bad_water = bad_slope = 0
    legacy = 0
    for i, p in enumerate(village):
        if not judged(p):
            legacy += 1
            continue
        b = pl.plot_box(p, kit)
        xs, zs = pl.box_samples(b, 3)
        where = f"World.json village[{i}] ({p.get('settlement', 'untagged')} {pl.plot_mesh(p)} at {p['x']:.0f}, {p['z']:.0f})"
        if p.get("role") is not None and p.get("role") not in ROLES:
            rep.fail(f"{where}: role '{p.get('role')}' is not one of {sorted(ROLES)}")
        if np.any(T.lake_at(xs, zs) > 0.5):
            rep.fail(f"{where}: in lake water (Masks_4096 A)")
            bad_water += 1
            continue
        hs = T.height(xs, zs)
        if p.get("role") == "boatshed":
            ux, uz = b[2], b[3]
            hf = float(T.height(b[0] + ux * b[4], b[1] + uz * b[4]))
            hb = float(T.height(b[0] - ux * b[4], b[1] - uz * b[4]))
            if hf < -0.5 or hb - hf > BANK_RISE + 0.5:
                rep.fail(f"{where}: naust off the shore (front {hf:.1f} m, back {hb:.1f} m)")
                bad_slope += 1
            continue
        if p.get("role") == "jetty":
            continue                       # (M3 round 2) a jetty stands in the sea by design (its plot is its root on the shore)
        if float(T.height(b[0], b[1])) < T.sea_level:
            rep.fail(f"{where}: in the sea")
            bad_water += 1
            continue
        if p.get("stilt") or p.get("role") in ("post", "boat"):
            continue                       # stilts stand on slopes by design; a post is a pole; a færing lies on the shingle
        if p.get("role") == "landmark":
            # (M3 round 1) a round landmark (Austrvarða's 30 m cone on its 23 m plinth) is judged on the disc
            # it stands on, not its square box, whose corners lie off the plinth by design
            a = np.linspace(0.0, 2 * np.pi, 16, endpoint=False)
            rr = 0.75 * max(b[4], b[5])
            hs = T.height(b[0] + np.cos(a) * rr, b[1] + np.sin(a) * rr)
        diag = 2.0 * max(b[4], b[5])
        rise = float(hs.max() - hs.min()) / max(diag, 1.0)
        if rise > 0.35:
            rep.fail(f"{where}: slope {rise:.2f} across the footprint (> 0.35)")
            bad_slope += 1
    if legacy:
        rep.warn(f"World.json: {legacy} plots of the web layout's kit (Varðvík's own houses): ground and overlaps not judged")
    return bad_water, bad_slope


def check_overlaps(kit, village, rep):
    idx = pl.BoxIndex()
    roles = {}
    n = 0
    for i, p in enumerate(village):
        b = pl.plot_box(p, kit)
        wall = p.get("role") == "wall"
        mine = judged(p)
        for k in idx.hits(b):
            j = idx.items[k][1]
            if wall and roles[j][0]:
                continue
            if not mine and not roles[j][1]:
                continue                   # two inherited plots: not ours to judge
            q = village[j]
            rep.fail(f"World.json village[{i}] ({pl.plot_mesh(p)} at {p['x']:.0f}, {p['z']:.0f}) overlaps village[{j}] "
                     f"({pl.plot_mesh(q)} at {q['x']:.0f}, {q['z']:.0f})")
            n += 1
        idx.add(b, i)
        roles[i] = (wall, mine)
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--world", default=os.path.join(pl.DATA_WORLD, "World.json"))
    ap.add_argument("--settlements", default=None)
    ap.add_argument("--places", default=None)
    ap.add_argument("--data", default=pl.DATA_WORLD)
    ap.add_argument("--res", type=int, default=8129)
    ap.add_argument("--csv", default=None, help="Places.csv to check names against (default Content/UI/Strings/Places.csv)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    wdir = os.path.dirname(os.path.abspath(args.world))
    spath = args.settlements or os.path.join(wdir, "Settlements.json")
    ppath = args.places or os.path.join(wdir, "Places.json")
    rep = Report(args.verbose)
    rep.counts = {}

    world = pl.load_json(args.world)
    village = world.get("village", [])
    isles = pl.islands(world)
    isle_ids = set(i["id"] for i in isles)
    csv = pl.places_csv(args.csv)
    csv_ids = set(csv) if csv else None
    if csv_ids is None:
        rep.warn("Content/UI/Strings/Places.csv not found: names not checked")
    sets, places = [], []
    for path in (spath, ppath):
        if not os.path.exists(path):
            rep.fail(f"{path}: missing (run settlements.py then places.py)")
    if os.path.exists(spath):
        sets = check_settlements(pl.load_json(spath), rep, village, isle_ids, csv_ids)
    if os.path.exists(ppath):
        places = check_places(pl.load_json(ppath), rep, isle_ids, csv_ids, len(isles))
    pids = set(q.get("id") for q in places)
    for s in sets:
        if s.get("cairn") and places and s["cairn"] not in pids:
            rep.fail(f"Settlements.json {s['id']}: cairn '{s['cairn']}' is not in Places.json")
    for i, p in enumerate(village):
        lm = p.get("landmark")
        if lm and csv_ids is not None and lm not in csv_ids:
            rep.fail(f"World.json village[{i}]: landmark '{lm}' is not in Places.csv")
    T = pl.Terrain(world, args.data, args.res)
    kit = pl.Kit()
    check_ground(T, kit, village, rep)
    check_overlaps(kit, village, rep)

    # one line per distinct missing Places.csv id (the integrator's rows), then everything else
    missing = sorted(set(m.split("'")[1] for m in rep.fails if "is not in Places.csv" in m and "'" in m)
                     | set(m.split("(")[1].split(")")[0] for m in rep.fails if m.endswith("id is not in Places.csv")))
    other = [m for m in rep.fails if "Places.csv" not in m]
    limit = None if args.verbose else 40
    for m in other[:limit]:
        print("FAIL " + m)
    if limit is not None and len(other) > limit:
        print(f"FAIL ... {len(other) - limit} more (-v for all)")
    if missing:
        print("FAIL Places.csv lacks: " + ", ".join(missing))
    for w in rep.warns[: None if args.verbose else 20]:
        print("warn " + w)
    print(f"validate_places: {len(sets)} settlements, {len(village)} plots, {len(places)} places "
          f"{dict(sorted(rep.counts.items()))}")
    if rep.fails:
        print(f"validate_places: {len(rep.fails)} failures")
        return 1
    print("validate_places: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())

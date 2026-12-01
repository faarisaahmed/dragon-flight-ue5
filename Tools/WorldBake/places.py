#!/usr/bin/env python3
"""places.py - the Brimeyjar's named and useful places (IMPL_M3 §6.3; SYS_OpenWorld §6.1, §7.3, §8).

    python3 Tools/WorldBake/places.py [--world Data/World/World.json] [--settlements <world dir>/Settlements.json]
                                      [--data Data/World] [--out DIR] [--res 8129] [--max-perches 600]
                                      [--dry-run] [--preview]

Run after settlements.py (it reads the settlements, their plots and their cairns). Writes
<out>/Places.json (format: Source/DragonFlight/Public/Core/DragonPlacesCore.h; <out> defaults to the
folder of --world) and, with --preview, <out>/SettlementsPreview/places_map.png + places_vardvik.png.

  perch           local maxima of the heightmap in a 7 x 7 window (5.5 m), prominence >= 6 m over the
                  window's ring, a top of >= 2 samples within 1.5 m of the max, >= 40 m apart. The rules
                  give ~1400 on this terrain (the cliff pass left many small knobs), so the most prominent
                  --max-perches are kept, every island keeping its best 4 (SYS_OpenWorld §7.3 asks for
                  about 600). Plus a roof perch on every hall's ridge (flags roof + listen).
  viewpoint       one per island: of its 10 highest perches (>= 60 % of its highest), the one whose 8 km fan (16 rays x 64 steps)
                  sees the most sea and land (the island's highest ground when it has no perch). The
                  chosen perch becomes the viewpoint (it is not listed twice). id view_<island>.
  picture_stone   20: Hrímey's Lost Valley, Karlinn's foot, Kistan's east shelf (authored), then one per
                  island in IMPL_M3 §6.3's order; slope < 0.2, 20-200 m from a settlement or path where the
                  island has one, carved face to the east. Gaelic isles' stones are flagged gaelic.
  lair_candidate  <= 18 by SYS_OpenWorld §6.1: a shelf >= 14 x 10 m (slope < 0.25), a face behind it
                  >= 25 m tall at >= 0.9, elevation >= 30 m, opening away from the wind (within 60 deg of
                  the downwind bearing: flag wind), no settlement within 2.5 km, >= 2 per biome where the
                  world has them; never on Kistan or Hellisey (STORY_BIBLE §4.1).
  story_lair      Mávastakkr's plateau edge in the lee, Snælda's top, Steðji's shelf (flag authored).
  cairn           every settlement's cairn (Settlements.json), Mór's cairn_vardfell (lit).
  landmark        rename.json's landmarks (else STORY_BIBLE §11.3's table) snapped to the ground (stacks to
                  their top), plus every World.json plot with a "landmark" (the plot's position wins);
                  Austrvarða carries its fire height (not lit).

fireH comes from Data/Village/kit_norse_sockets.json when present, else cairn_b 5.2 m, austrvarda_a 41.5 m.
"""

import argparse
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import places_lib as pl  # noqa: E402

TOOL = "places.py"

# STORY_BIBLE §11.3 (used when Tools/WorldBake/rename.json is absent); (x, z) web metres.
LANDMARKS = [
    ("stack_snaelda", 8550, -7200), ("stack_stedji", 9900, 9000), ("stack_kerlingin", 4500, 1800),
    ("stack_karlinn", -3375, 4275), ("stack_drangr", -6525, -675), ("stack_hestr", -1350, 8100),
    ("stack_mjostakkr", -820, -1150), ("stack_gylta", 560, -1170), ("place_sildargrunn", 9360, 10440),
    ("place_malsbud", 4190, 6953), ("place_vestrnaust", -205, -1480), ("place_austrvarda", 145, -1480),
    ("stack_klakkr", 205, -2060), ("place_fjallskali", -320, -2790), ("place_skalastigr", -70, -2378),
    ("place_vardfell", -60, -3480), ("place_laekr", -490, -2300), ("place_naust_torg", 84, -2330),
    ("place_klakkr_torg", 333, -1647), ("place_brunnr", -426, -1976), ("place_ketilshofn", 13124, 17710),
    ("place_hettuskali", 13131, 17632), ("place_great_mew", None, None), ("place_logberg", None, None),
    ("place_sundit", None, None),
]
# Snap radius for "the top" (m): sea stacks wander from their chart point; Klakkr and Varðfell less so.
TOP_SNAP = {"stack_klakkr": 60.0, "place_vardfell": 250.0}
SEA_FEATURES = {"place_sildargrunn"}
TITHE_PLACES = {"place_hettuskali", "place_great_mew", "place_malsbud"}

# IMPL_M3 §6.3 picture-stone order after the three authored anchors (gaelic isles flagged).
STONE_ISLES = ["isle_vardey", "isle_hagey", "isle_saetrey", "isle_lyngey", "isle_skarfasker", "isle_hjallnes",
               "isle_grasey", "isle_inis_chaorainn", "isle_inis_ghiuthais", "isle_eilean_nan_eas", "isle_myrey",
               "isle_lundr", "isle_skogey", "isle_urdey", "isle_selvaer", "isle_hamarsey", "isle_hvitserkr"]
GAELIC_ISLES = {"isle_inis_chaorainn", "isle_inis_ghiuthais", "isle_eilean_nan_eas"}
NO_LAIR_ISLES = {"isle_kistan", "isle_hellisey"}
ARCTIC_ISLES = {"isle_hrimey", "isle_fuglabjarg", "isle_isasandr", "isle_kopey", "isle_rostungsey", "isle_jadarey",
                "isle_hvitserkr"}
BIOMES = ["volcanic", "woodland", "moorland", "ice", "coast"]

VARDFELL = (-60.0, -3480.0)
KARLINN = (-3375.0, 4275.0)


def short(iid):
    return iid.split("_", 1)[1] if "_" in iid else iid


def place(pid, kind, x, z, h, isle, yaw=0.0, r=0.0, prom=0.0, name="", flags=(), fire=-1.0):
    return {"id": pid, "kind": kind, "x": pl.r1(x), "z": pl.r1(z), "h": pl.r2(h), "isle": isle,
            "yaw": pl.r3(yaw), "r": pl.r1(r), "prom": pl.r1(prom), "name": name, "flags": list(flags),
            "fireH": pl.r2(fire) if fire >= 0 else -1}


# --- perches -----------------------------------------------------------------------------------------

def find_perches(T, strip=1024):
    """Every perch the rules allow, as (prominence, h, x, z), scanning the heightmap in row strips."""
    N = T.N
    ring = np.ones((7, 7), dtype=bool)
    ring[1:6, 1:6] = False
    out = []
    for j0 in range(0, N, strip):
        a0, a1 = max(0, j0 - 3), min(N, j0 + strip + 3)
        h = T._metres(np.asarray(T.hm[a0:a1]))
        if T.patch.ops:
            xs = -T.S / 2 + np.arange(N) * T.cell
            zs = -T.S / 2 + np.arange(a0, a1) * T.cell
            X, Z = np.meshgrid(xs, zs)
            h = T.patch.apply(X, Z, h).astype(np.float32)
        mx = ndimage.maximum_filter(h, size=7, mode="nearest")
        rmx = ndimage.maximum_filter(h, footprint=ring, mode="nearest")
        pk = (h >= mx) & (h > T.sea_level + 0.5) & (h - rmx >= 6.0)
        # the top: at least one neighbour within 1.5 m of the max (two samples ~ 6 m^2 of standing room)
        cnt = np.zeros(h.shape, dtype=np.int32)
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                if dj or di:
                    cnt += np.roll(np.roll(h, dj, 0), di, 1) >= h - 1.5
        pk &= cnt >= 1
        pk[:3] = False
        pk[-3:] = False
        pk[:, :3] = False
        pk[:, -3:] = False
        js, is_ = np.nonzero(pk)
        for j, i in zip(js, is_):
            jj = j + a0
            if j0 <= jj < j0 + strip:
                out.append((float(h[j, i] - rmx[j, i]), float(h[j, i]), -T.S / 2 + i * T.cell, -T.S / 2 + jj * T.cell))
    return out


def thin(points, spacing):
    """Greedy: in the given order, keep a point when nothing kept is within spacing."""
    keep, grid = [], {}
    s2 = spacing * spacing
    for p in points:
        x, z = p[2], p[3]
        k = (int(math.floor(x / spacing)), int(math.floor(z / spacing)))
        ok = True
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for (x2, z2) in grid.get((k[0] + a, k[1] + b), ()):
                    if (x - x2) ** 2 + (z - z2) ** 2 < s2:
                        ok = False
        if ok:
            keep.append(p)
            grid.setdefault(k, []).append((x, z))
    return keep


def isle_of(isles, x, z):
    return pl.nearest_island(isles, x, z)["id"]


# --- stones ------------------------------------------------------------------------------------------

def flat_candidates(T, cx, cz, r, stride=1):
    g = T.window_around(cx, cz, r, stride)
    X, Z = g.coords()
    return g, X, Z, g.h.astype(np.float64), g.slope()


def lost_valley(T, world, isles):
    """Hrímey's Lost Valley: a sheltered valley floor by the island's largest lake."""
    hr = pl.island_by_id(isles, "isle_hrimey")
    lakes = [L for L in world.get("lakes", []) if isle_of(isles, L["x0"] + L["s"] * L["n"] / 2, L["z0"] + L["s"] * L["n"] / 2) == "isle_hrimey"]
    if lakes:
        L = max(lakes, key=lambda q: q.get("area", 0))
        lx, lz = L["x0"] + L["s"] * L["n"] / 2, L["z0"] + L["s"] * L["n"] / 2
    else:
        lx, lz = hr["x"], hr["z"]
    g, X, Z, h, sl = flat_candidates(T, lx, lz, 900.0)
    lake = T.lake_at(X, Z) > 0.5
    dl = ndimage.distance_transform_edt(~lake) * g.step if lake.any() else np.hypot(X - lx, Z - lz)
    shelter = ndimage.maximum_filter(h, size=int(700 / g.step) | 1) - h
    ok = (sl < 0.2) & ~lake & (h > 3.0) & (dl >= 30.0) & (dl <= 300.0)
    score = np.where(ok, shelter - 0.2 * dl, -np.inf)
    j, i = np.unravel_index(int(np.argmax(score)), score.shape)
    return float(X[j, i]), float(Z[j, i]), float(h[j, i])


def karlinn_foot(T):
    g, X, Z, h, sl = flat_candidates(T, KARLINN[0], KARLINN[1], 700.0)
    ok = (sl < 0.2) & (h >= 3.0) & (h <= 20.0) & (T.lake_at(X, Z) < 0.5)
    d = np.where(ok, np.hypot(X - KARLINN[0], Z - KARLINN[1]), np.inf)
    j, i = np.unravel_index(int(np.argmin(d)), d.shape)
    return float(X[j, i]), float(Z[j, i]), float(h[j, i])


def kistan_shelf(T, isles):
    """Kistan's east-face shelf: the flat top's eastmost ground with the cliff dropping below it."""
    k = pl.island_by_id(isles, "isle_kistan")
    g, X, Z, h, sl = flat_candidates(T, k["x"], k["z"], k["r"])
    top = np.percentile(h[h > 0], 95) if np.any(h > 0) else 0.0
    east = g.sample(X + 30.0, Z)
    ok = (sl < 0.2) & (h >= top - 40.0) & (h - east >= 15.0) & (np.hypot(X - k["x"], Z - k["z"]) <= k["r"])
    if not ok.any():
        ok = (sl < 0.25) & (h >= top - 60.0)
    score = np.where(ok, X, -np.inf)
    j, i = np.unravel_index(int(np.argmax(score)), score.shape)
    return float(X[j, i]), float(Z[j, i]), float(h[j, i])


def vardfell_saddle(T):
    """The saddle on Varðfell's ridge: along 32 bearings from the summit, the lowest point before the ground
    rises again by 10 m; the highest such low point is the col (the ridge to the next height)."""
    g, X, Z, h, sl = flat_candidates(T, VARDFELL[0], VARDFELL[1], 300.0)
    j, i = np.unravel_index(int(np.argmax(h)), h.shape)
    sx, sz = float(X[j, i]), float(Z[j, i])
    best = None
    d = np.arange(20.0, 900.0, 5.5)
    for k in range(32):
        a = 2 * math.pi * k / 32
        hs = T.height(sx + math.sin(a) * d, sz - math.cos(a) * d)
        m = int(np.argmin(hs[: len(hs) // 2 + 1]))
        if m == 0 or hs[m:].max() - hs[m] < 10.0:
            continue
        if best is None or hs[m] > best[0]:
            best = (float(hs[m]), sx + math.sin(a) * d[m], sz - math.cos(a) * d[m])
    if best is None:
        return sx, sz, float(h[j, i])
    _, bx, bz = best
    return nearest_flat(T, bx, bz, 60.0, 0.2) or (bx, bz, float(T.height(bx, bz)))


def nearest_flat(T, x, z, r, slope_max, hmin=3.0):
    g, X, Z, h, sl = flat_candidates(T, x, z, r)
    ok = (sl < slope_max) & (h >= hmin) & (T.lake_at(X, Z) < 0.5)
    if not ok.any():
        return None
    d = np.where(ok, np.hypot(X - x, Z - z), np.inf)
    j, i = np.unravel_index(int(np.argmin(d)), d.shape)
    return float(X[j, i]), float(Z[j, i]), float(h[j, i])


def island_stone(T, isles, iid, sets, camps):
    """One island's stone: 20-200 m from a settlement's paths or plots where it has them (a knoll near
    the village), else an open rise near the coast; slope < 0.2, out of the hunt's ground."""
    isle = pl.island_by_id(isles, iid)
    if isle is None:
        return None
    if iid == "isle_vardey":
        return vardfell_saddle(T)
    pts = []
    for s in sets:
        if s["isle"] != iid or not s["plots"]:
            continue                       # camp_lundr has no plots: its ground is the hunt's, kept clear
        pts += [(n[0], n[1]) for n in s["paths"]["nodes"]] + [(s["x"], s["z"])]
    r = isle["r"] if not pts else 900.0
    cx, cz = (isle["x"], isle["z"]) if not pts else (np.mean([p[0] for p in pts]), np.mean([p[1] for p in pts]))
    g, X, Z, h, sl = flat_candidates(T, cx, cz, r, stride=1 if r < 1500 else 2)
    best = np.full(X.shape, np.inf)
    own = np.zeros(X.shape, dtype=bool)
    for o in isles:
        dd = np.hypot(X - o["x"], Z - o["z"]) - o["r"]
        closer = dd < best
        best = np.where(closer, dd, best)
        own = np.where(closer, o["id"] == iid, own)
    own &= np.hypot(X - isle["x"], Z - isle["z"]) <= isle["r"]
    ok = own & (sl < 0.2) & (h > 3.0) & (T.lake_at(X, Z) < 0.5) & ~pl.in_hunt_keepout(X, Z, camps, [], 0.0)
    knoll = h - ndimage.uniform_filter(h, size=max(3, int(120 / g.step) | 1))
    if pts:
        P = np.array(pts)
        tree_d = np.full(X.shape, np.inf)
        for k in range(0, len(P), 64):
            blk = P[k:k + 64]
            dd = np.min(np.hypot(X[..., None] - blk[:, 0], Z[..., None] - blk[:, 1]), axis=-1)
            tree_d = np.minimum(tree_d, dd)
        ok &= (tree_d >= 20.0) & (tree_d <= 200.0)
        score = np.where(ok, knoll * 2.0 - np.abs(tree_d - 80.0) * 0.05, -np.inf)
    else:
        sea = h < T.sea_level
        sd = ndimage.distance_transform_edt(~sea) * g.step if sea.any() else np.full(h.shape, 1e4)
        ok &= (sd >= 40.0) & (sd <= 400.0)
        score = np.where(ok, knoll * 2.0 + 0.002 * h, -np.inf)
    if not np.isfinite(score).any():
        return None
    j, i = np.unravel_index(int(np.argmax(score)), score.shape)
    return float(X[j, i]), float(Z[j, i]), float(h[j, i])


# --- lairs -------------------------------------------------------------------------------------------

def lair_candidates(T, world, isles, sets):
    """Every site passing SYS_OpenWorld §6.1 rules 1-5, best per 600 m cell, as dicts."""
    wb = float(world.get("windBearing", 0.0))
    # terrain.js: the bearing the wind blows TOWARD is (sin b, cos b) in web (x, z); a lee shelf opens that way
    down = (math.sin(wb), math.cos(wb))
    spots = []
    for s in sets:
        spots.append((s["x"], s["z"]))
    plots = [(float(p["x"]), float(p["z"])) for p in world.get("village", [])]
    if plots:
        P = np.array(plots)
        # thin the plots to ~200 m cells: 2.5 km tests need no more
        cells = {}
        for x, z in P:
            cells.setdefault((int(x // 200), int(z // 200)), (x, z))
        spots += list(cells.values())
    S = np.array(spots) if spots else np.zeros((0, 2))
    out = []
    dirs = [(math.sin(2 * math.pi * k / 16), -math.cos(2 * math.pi * k / 16)) for k in range(16)]
    dist = np.arange(11.0, 50.0, 5.5)
    for isle in isles:
        if isle["id"] in NO_LAIR_ISLES:
            continue
        g = T.window_around(isle["x"], isle["z"], isle["r"] + 100.0)
        X, Z = g.coords()
        h = g.h.astype(np.float64)
        sl = g.slope()
        shelf = ndimage.binary_erosion(sl < 0.25, structure=np.ones((3, 3), dtype=bool))
        ok = shelf & (h >= 30.0) & (T.lake_at(X, Z) < 0.5)
        sub = np.zeros_like(ok)
        sub[::2, ::2] = True                 # every other sample (11 m): a 14 x 10 m shelf is never missed
        ok &= sub
        js, is_ = np.nonzero(ok)
        if js.size == 0:
            continue
        xs, zs, h0 = X[js, is_], Z[js, is_], h[js, is_]
        # the island's own ground
        mine = np.array([pl.nearest_island(isles, x, z)["id"] == isle["id"] for x, z in zip(xs[::1], zs[::1])]) \
            if xs.size < 4000 else None
        if mine is None:
            best = np.full(xs.shape, np.inf)
            mine = np.zeros(xs.shape, dtype=bool)
            for o in isles:
                dd = np.hypot(xs - o["x"], zs - o["z"]) - o["r"]
                closer = dd < best
                best = np.where(closer, dd, best)
                mine = np.where(closer, o["id"] == isle["id"], mine)
        keep = mine
        if S.size:
            far = np.ones(xs.shape, dtype=bool)
            for k in range(0, len(S), 256):
                blk = S[k:k + 256]
                far &= np.min(np.hypot(xs[:, None] - blk[:, 0], zs[:, None] - blk[:, 1]), axis=1) >= 2500.0
            keep &= far
        xs, zs, h0 = xs[keep], zs[keep], h0[keep]
        if xs.size == 0:
            continue
        best_rise = np.zeros(xs.shape)
        best_dir = np.full(xs.shape, -1)
        for k, (dx, dz) in enumerate(dirs):
            # the face is BEHIND the opening: look along (dx, dz) for 25 m of rise at >= 0.9
            rises = np.stack([g.sample(xs + dx * d, zs + dz * d) - h0 for d in dist], axis=1)
            grad = rises / (dist[None, :] - 7.0)
            good = (rises >= 25.0) & (grad >= 0.9)
            rise = np.where(good.any(axis=1), rises.max(axis=1), 0.0)
            ox, oz = -dx, -dz                      # the open side
            lee = math.acos(max(-1.0, min(1.0, ox * down[0] + oz * down[1]))) <= math.radians(60.0)
            if not lee:
                continue
            better = rise > best_rise
            best_rise = np.where(better, rise, best_rise)
            best_dir = np.where(better, k, best_dir)
        hit = best_dir >= 0
        for x, z, hh, rr, k in zip(xs[hit], zs[hit], h0[hit], best_rise[hit], best_dir[hit]):
            dx, dz = dirs[int(k)]
            out.append({"x": float(x), "z": float(z), "h": float(hh), "rise": float(rr), "open": (-dx, -dz),
                        "isle": isle["id"]})
    # biome of each
    for c in out:
        x, z = c["x"], c["z"]
        volc = float(T.mask_at("Masks3_4096.png", 1, x, z))
        wood = float(T.mask_at("Masks3_4096.png", 0, x, z))
        moor = float(T.mask_at("Masks3_4096.png", 2, x, z))
        ice = float(np.max(T.ice_at(x + np.array([0, 200, -200, 0, 0]), z + np.array([0, 0, 0, 200, -200]))))
        if volc > 0.5:
            c["biome"] = "volcanic"
        elif ice > 0.3 or c["isle"] in ARCTIC_ISLES:
            c["biome"] = "ice"
        elif wood > 0.5:
            c["biome"] = "woodland"
        elif moor > 0.5:
            c["biome"] = "moorland"
        elif float(T.coast_dist(x, z)) > -100.0:
            c["biome"] = "coast"
        else:
            c["biome"] = "upland"
    return out


def choose_lairs(cands, story_xy, limit=18, per_isle=2, spacing=1500.0):
    """>= 2 per biome first (the best of each), then the best of the rest; spread out, <= 2 per island."""
    cands = [c for c in cands if all(math.hypot(c["x"] - sx, c["z"] - sz) > 600.0 for sx, sz in story_xy)]
    cands.sort(key=lambda c: -c["rise"])
    chosen = []

    def fits(c):
        if sum(1 for q in chosen if q["isle"] == c["isle"]) >= per_isle:
            return False
        return all(math.hypot(c["x"] - q["x"], c["z"] - q["z"]) >= spacing for q in chosen)

    for b in BIOMES:
        n = 0
        for c in cands:
            if n >= 2 or len(chosen) >= limit:
                break
            if c["biome"] == b and fits(c):
                chosen.append(c)
                n += 1
    for c in cands:
        if len(chosen) >= limit:
            break
        if c not in chosen and fits(c):
            chosen.append(c)
    return chosen


def story_lairs(T, world, isles):
    out = []
    wb = float(world.get("windBearing", 0.0))
    down = (math.sin(wb), math.cos(wb))
    # Mávastakkr: the plateau's edge on the lee side
    mv = pl.island_by_id(isles, "isle_mavastakkr")
    g = T.window_around(mv["x"], mv["z"], mv["r"] + 100.0)
    X, Z = g.coords()
    h = g.h.astype(np.float64)
    sl = g.slope()
    top = float(np.max(h))
    plateau = (h >= top - 14.0) & (sl < 0.35)
    lab, _ = ndimage.label(plateau)
    j, i = np.unravel_index(int(np.argmax(np.where(plateau, h, -1e9))), h.shape)
    pl_mask = lab == lab[j, i]
    edge = pl_mask & ~ndimage.binary_erosion(pl_mask, iterations=2)
    px, pz = X[pl_mask].mean(), Z[pl_mask].mean()
    ex, ez = X[edge], Z[edge]
    lee = ((ex - px) * down[0] + (ez - pz) * down[1]) / np.maximum(np.hypot(ex - px, ez - pz), 1e-6)
    k = int(np.argmax(lee))
    mx, mz = float(ex[k]), float(ez[k])
    ox, oz = mx - px, mz - pz
    n = math.hypot(ox, oz) or 1.0
    out.append(("isle_mavastakkr_lair", "isle_mavastakkr", mx, mz, float(T.height(mx, mz)), (ox / n, oz / n), 8.0))
    # Snælda: the top
    g = T.window_around(8550.0, -7200.0, 150.0)
    X, Z = g.coords()
    j, i = np.unravel_index(int(np.argmax(g.h)), g.h.shape)
    sx, sz = float(X[j, i]), float(Z[j, i])
    out.append(("stack_snaelda_lair", "stack_snaelda", sx, sz, float(g.h[j, i]), down, 4.0))
    # Steðji: the shelf 17 m under its top (the closest gentle ground to that level)
    g = T.window_around(9900.0, 9000.0, 150.0)
    X, Z = g.coords()
    h = g.h.astype(np.float64)
    sl = g.slope()
    j, i = np.unravel_index(int(np.argmax(h)), h.shape)
    top = float(h[j, i])
    tx, tz = float(X[j, i]), float(Z[j, i])
    near = np.hypot(X - tx, Z - tz) <= 80.0
    score = np.where(near & (h < top - 3.0), -np.abs(h - (top - 17.0)) - 20.0 * sl, -np.inf)
    j2, i2 = np.unravel_index(int(np.argmax(score)), score.shape)
    qx, qz = float(X[j2, i2]), float(Z[j2, i2])
    ox, oz = qx - tx, qz - tz
    n = math.hypot(ox, oz) or 1.0
    out.append(("stack_stedji_lair", "stack_stedji", qx, qz, float(h[j2, i2]), (ox / n, oz / n), 6.0))
    return out


# --- landmarks ---------------------------------------------------------------------------------------

def top_near(T, x, z, r):
    g = T.window_around(x, z, r)
    X, Z = g.coords()
    m = np.hypot(X - x, Z - z) <= r
    hh = np.where(m, g.h, -1e9)
    j, i = np.unravel_index(int(np.argmax(hh)), hh.shape)
    return float(X[j, i]), float(Z[j, i]), float(g.h[j, i])


def sundit(T, pit):
    """The cut through the Kettle's rim (SSW): the lowest dry ground 300-600 m from the pit, bearing 180-250."""
    px, pz = pit
    best = None
    for b in np.linspace(math.radians(180), math.radians(250), 15):
        d = np.arange(300.0, 620.0, 10.0)
        xs, zs = px + math.sin(b) * d, pz - math.cos(b) * d
        hs = T.height(xs, zs)
        # the rim along this bearing is its highest point; the cut is the bearing with the lowest rim
        k = int(np.argmax(hs))
        if best is None or hs[k] < best[0]:
            best = (float(hs[k]), float(xs[k]), float(zs[k]))
    return best[1], best[2], max(best[0], 0.0)


# --- main --------------------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--world", default=os.path.join(pl.DATA_WORLD, "World.json"))
    ap.add_argument("--settlements", default=None)
    ap.add_argument("--data", default=pl.DATA_WORLD)
    ap.add_argument("--out", default=None)
    ap.add_argument("--res", type=int, default=8129)
    ap.add_argument("--max-perches", type=int, default=600)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    wdir = os.path.dirname(os.path.abspath(args.world))
    out_dir = args.out or wdir
    spath = args.settlements or os.path.join(wdir, "Settlements.json")

    world = pl.load_json(args.world)
    T = pl.Terrain(world, args.data, args.res)
    kit = pl.Kit()
    isles = pl.islands(world)
    camps, _, hunt_camps = pl.hunt_keepouts(args.data)
    sets = pl.load_json(spath)["settlements"] if os.path.exists(spath) else []
    if not sets:
        print(f"places.py: {spath} is missing: run settlements.py first (cairns, roofs and stones need it)")
    village = world.get("village", [])
    places = []

    # perches and viewpoints
    raw = find_perches(T)
    raw.sort(key=lambda p: (-p[0], -p[1], p[2], p[3]))
    perches = thin(raw, 40.0)
    pisle = [isle_of(isles, p[2], p[3]) for p in perches]
    t_perch = time.time() - t0
    by_isle = {}
    for p, iid in zip(perches, pisle):
        by_isle.setdefault(iid, []).append(p)
    views = {}
    for isle in isles:
        iid = isle["id"]
        mine = by_isle.get(iid, [])
        top = max((p[1] for p in mine), default=0.0)
        # "the highest perchable point" (SYS_OpenWorld §8): the high ground's perches only, so an open coastal
        # knob with a wide sea horizon never beats the island's crown
        cand = sorted((p for p in mine if p[1] >= 0.6 * top), key=lambda p: -p[1])[:10]
        if not cand:
            g = T.window_around(isle["x"], isle["z"], isle["r"])
            X, Z = g.coords()
            own = np.hypot(X - isle["x"], Z - isle["z"]) <= isle["r"]
            j, i = np.unravel_index(int(np.argmax(np.where(own, g.h, -1e9))), g.h.shape)
            ring = ndimage.maximum_filter(g.h, footprint=np.pad(np.zeros((5, 5), bool), 1, constant_values=True))
            cand = [(float(g.h[j, i] - ring[j, i]), float(g.h[j, i]), float(X[j, i]), float(Z[j, i]))]
        scored = []
        for p in cand:
            sea, land = pl.visible_cells(T, p[2], p[3], p[1] + 3.0)
            scored.append((sea + land, p[1], p))
        scored.sort(key=lambda q: (-q[0], -q[1]))
        views[iid] = scored[0][2]
        p = scored[0][2]
        places.append(place("view_" + short(iid), "viewpoint", p[2], p[3], p[1], iid, r=3.0, prom=max(p[0], 0.0)))
    used = set(id(v) for v in views.values())
    rest = [(p, iid) for p, iid in zip(perches, pisle) if id(p) not in used]
    # keep every island's best 4, then the most prominent up to the budget
    keep, count = [], {}
    for p, iid in rest:
        if count.get(iid, 0) < 4:
            keep.append((p, iid))
            count[iid] = count.get(iid, 0) + 1
    chosen = set(id(p) for p, _ in keep)
    for p, iid in rest:
        if len(keep) >= args.max_perches:
            break
        if id(p) not in chosen:
            keep.append((p, iid))
            chosen.add(id(p))
    keep.sort(key=lambda q: (q[1], -q[0][0], q[0][2], q[0][3]))
    n = 0
    for p, iid in keep:
        n += 1
        places.append(place(f"perch_{n:04d}", "perch", p[2], p[3], p[1], iid, r=3.0, prom=p[0]))
    # roof perches on the halls' ridges
    roofs = 0
    for p in village:
        if p.get("role") != "hall":
            continue
        n += 1
        roofs += 1
        mesh = pl.plot_mesh(p)
        s = float(p.get("s", 1.0))
        ridge = kit.ridge_h(mesh, p.get("kind"))
        hh = float(p["h"]) - float(p.get("sink", 0.35)) + ridge * s
        ux, uz = pl.door_dir_of_plot_yaw(float(p["yaw"]))
        places.append(place(f"perch_{n:04d}", "perch", p["x"], p["z"], hh, isle_of(isles, p["x"], p["z"]),
                            yaw=pl.place_yaw_for_facing(ux, uz), r=2.0, name=p.get("landmark", ""),
                            flags=("roof", "listen")))

    # picture stones
    stones = []
    east = pl.place_yaw_for_facing(1.0, 0.0)
    for pos, flags in ((lost_valley(T, world, isles), ("authored",)), (karlinn_foot(T), ("authored",)),
                       (kistan_shelf(T, isles), ("authored",))):
        stones.append((pos, flags))
    for iid in STONE_ISLES:
        if len(stones) >= 20:
            break
        pos = island_stone(T, isles, iid, sets, camps)
        if pos is None:
            print(f"places.py: no stone ground on {iid}")
            continue
        stones.append((pos, ("gaelic",) if iid in GAELIC_ISLES else ()))
    for k, ((x, z, hh), flags) in enumerate(stones):
        places.append(place(f"stone_{k + 1:02d}", "picture_stone", x, z, hh, isle_of(isles, x, z), yaw=east, r=1.0,
                            flags=flags))

    # lairs
    sl_list = story_lairs(T, world, isles)
    cands = lair_candidates(T, world, isles, sets)
    lairs = choose_lairs(cands, [(q[2], q[3]) for q in sl_list])
    for k, c in enumerate(lairs):
        places.append(place(f"lair_c{k + 1:02d}", "lair_candidate", c["x"], c["z"], c["h"], c["isle"],
                            yaw=pl.place_yaw_for_facing(*c["open"]), r=7.0, flags=("wind",)))
    for pid, name, x, z, hh, (ox, oz), r in sl_list:
        places.append(place(pid, "story_lair", x, z, hh, isle_of(isles, x, z), yaw=pl.place_yaw_for_facing(ox, oz), r=r,
                            name=name, flags=("authored",)))

    # cairns
    cairns = 0
    for s in sets:
        cid = s.get("cairn", "")
        if not cid:
            continue
        plots = [village[i] for i in s["plots"] if 0 <= i < len(village)]
        cp = [p for p in plots if p.get("landmark") == cid] or [p for p in plots if p.get("role") == "cairn"] \
            or [p for p in plots if p.get("kind") == "cairn"]
        if cid == "cairn_vardfell":
            # Mór's cairn on Varðfell (vardvik_layout.py lays it): the plot nearest the summit, else the summit's flat
            cp = sorted(cp, key=lambda p: math.hypot(p["x"] - VARDFELL[0], p["z"] - VARDFELL[1]))
            if cp and math.hypot(cp[0]["x"] - VARDFELL[0], cp[0]["z"] - VARDFELL[1]) > 600.0:
                cp = []
        if cp:
            p = cp[0]
            x, z, hh, mesh = float(p["x"]), float(p["z"]), float(p["h"]), pl.plot_mesh(p)
        elif cid == "cairn_vardfell":
            tx, tz, _ = top_near(T, VARDFELL[0], VARDFELL[1], 250.0)
            x, z, hh = nearest_flat(T, tx, tz, 120.0, 0.2) or (tx, tz, float(T.height(tx, tz)))
            mesh = "cairn_b"
            print("places.py: cairn_vardfell has no plot yet (vardvik_layout.py): on Varðfell's summit flat")
        else:
            continue
        fire = kit.fire_h(mesh, 5.2 if mesh == "cairn_b" else -1.0)
        flags = []
        if cid == "cairn_vardfell":
            flags.append("lit")
        if s["id"].startswith("camp_") or s["id"].startswith("works_"):
            flags.append("tithe")
        places.append(place(cid, "cairn", x, z, hh, isle_of(isles, x, z), r=kit.footprint(mesh, "cairn")[0],
                            name=cid if cid == "cairn_vardfell" else "", flags=flags, fire=fire))
        cairns += 1

    # landmarks
    table = []
    rt = pl.rename_table()
    if rt and rt.get("landmarks"):
        table = [(L["id"], L.get("x"), L.get("z")) for L in rt["landmarks"]]
        known = set(t[0] for t in table)
        table += [t for t in LANDMARKS if t[0] not in known and t[1] is None]
    else:
        table = list(LANDMARKS)
    plot_lm = {}
    for p in village:
        if p.get("landmark"):
            plot_lm.setdefault(p["landmark"], p)
    sids = set(s["id"] for s in sets)
    pit = next(((s["x"], s["z"]) for s in sets if s["id"] == "works_ketill"), None)
    have = set(q["id"] for q in places)
    lm_count = 0

    def add_lm(lid, x, z, hh, fire=-1.0, yaw=0.0):
        nonlocal lm_count
        flags = ["tithe"] if lid in TITHE_PLACES else []
        places.append(place(lid, "landmark", x, z, hh, isle_of(isles, x, z), yaw=yaw, name=lid, flags=flags, fire=fire))
        have.add(lid)
        lm_count += 1

    for lid, x, z in table:
        if lid in sids or lid in have:
            continue
        if lid in plot_lm:
            continue                       # the building itself (below)
        if x is None:
            if lid in ("place_great_mew", "place_logberg") and "place_great_mew" in plot_lm:
                p = plot_lm["place_great_mew"]
                if lid == "place_logberg":
                    add_lm(lid, p["x"], p["z"], p["h"])
            elif lid == "place_sundit" and pit:
                add_lm(lid, *sundit(T, pit))
            elif lid in ("place_great_mew", "place_logberg") and pit:
                add_lm(lid, pit[0], pit[1], float(T.height(*pit)))
            continue
        if lid.startswith("stack_") or lid in TOP_SNAP:
            tx, tz, th = top_near(T, float(x), float(z), TOP_SNAP.get(lid, 150.0))
            add_lm(lid, tx, tz, th)
        else:
            hh = float(T.height(x, z))
            add_lm(lid, x, z, max(hh, T.sea_level) if lid in SEA_FEATURES else max(hh, 0.0))
    for lid, p in sorted(plot_lm.items()):
        if lid in sids or lid in have:
            continue
        mesh = pl.plot_mesh(p)
        fire = kit.fire_h(mesh, 41.5) * float(p.get("s", 1.0)) if mesh.startswith("austrvarda") else -1.0
        ux, uz = pl.door_dir_of_plot_yaw(float(p["yaw"]))
        add_lm(lid, p["x"], p["z"], p["h"], fire=fire, yaw=pl.place_yaw_for_facing(ux, uz))
    if "place_austrvarda" not in have:
        x, z = 145.0, -1480.0
        add_lm("place_austrvarda", x, z, float(T.height(x, z)), fire=kit.fire_h("austrvarda_a", 41.5))
    for q in places:
        if q["id"] == "place_austrvarda" and q["fireH"] < 0:
            q["fireH"] = pl.r2(kit.fire_h("austrvarda_a", 41.5))

    # every id once
    seen = set()
    for q in places:
        if q["id"] in seen:
            raise SystemExit(f"places.py: duplicate id {q['id']}")
        seen.add(q["id"])
    counts = {}
    for q in places:
        counts[q["kind"]] = counts.get(q["kind"], 0) + 1
    biomes = {}
    for c in lairs:
        biomes[c["biome"]] = biomes.get(c["biome"], 0) + 1
    print(f"places.py: perches {len(raw)} found, {len(perches)} >= 40 m apart ({t_perch:.1f} s), {len(keep)} kept + {roofs} roofs")
    print(f"places.py: lair sites {len(cands)} pass §6.1 rules 1-5; chosen by biome {dict(sorted(biomes.items()))}")
    print(f"places.py: {len(places)} places {dict(sorted(counts.items()))}, {time.time() - t0:.1f} s")
    doc = {"version": 1, "tool": TOOL, "places": places}
    if args.dry_run:
        print("places.py: --dry-run, nothing written")
    else:
        os.makedirs(out_dir, exist_ok=True)
        pl.save_json(os.path.join(out_dir, "Places.json"), doc)
        print(f"places.py: wrote {os.path.join(out_dir, 'Places.json')}")
    if args.preview:
        pdir = os.path.join(out_dir, "SettlementsPreview")
        os.makedirs(pdir, exist_ok=True)
        preview_map(T, places, sets, os.path.join(pdir, "places_map.png"))
        preview_crop(T, places, village, kit, -40.0, -2300.0, 1400.0, os.path.join(pdir, "places_vardvik.png"))
        print(f"places.py: previews in {pdir}")


KIND_COLOURS = {"perch": (255, 255, 255), "viewpoint": (255, 220, 0), "picture_stone": (255, 60, 200),
                "lair_candidate": (255, 80, 0), "story_lair": (255, 0, 0), "cairn": (0, 255, 255), "landmark": (60, 255, 60)}


def preview_map(T, places, sets, path, px=2048):
    g = T.window(-T.S / 2, -T.S / 2, T.S / 2, T.S / 2, stride=4)
    rgb = pl.terrain_rgb(g.h, g.step)
    im = Image.fromarray((rgb * 255).astype(np.uint8)).resize((px, px), Image.BILINEAR)
    d = ImageDraw.Draw(im)
    sc = px / T.S

    def P(x, z):
        return ((x + T.S / 2) * sc, (z + T.S / 2) * sc)

    for s in sets:
        q = P(s["x"], s["z"])
        r = max(s["r"] * sc, 4)
        d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], outline=(200, 40, 40), width=2)
    for kind in ("perch", "picture_stone", "lair_candidate", "story_lair", "cairn", "landmark", "viewpoint"):
        for q in places:
            if q["kind"] != kind:
                continue
            x, y = P(q["x"], q["z"])
            r = 1.5 if kind == "perch" else 5
            d.ellipse([x - r, y - r, x + r, y + r], fill=KIND_COLOURS[kind], outline=(0, 0, 0))
    yy = 20
    for k, c in KIND_COLOURS.items():
        d.rectangle([20, yy, 34, yy + 14], fill=c, outline=(0, 0, 0))
        d.text((40, yy), k, fill=(255, 255, 255))
        yy += 20
    im.save(path)


def preview_crop(T, places, village, kit, cx, cz, half, path, px=1400):
    g = T.window_around(cx, cz, half)
    rgb = pl.terrain_rgb(g.h, g.step)
    im = Image.fromarray((rgb * 255).astype(np.uint8)).resize((px, px), Image.BILINEAR)
    d = ImageDraw.Draw(im)
    sc = px / (g.step * (g.h.shape[1] - 1))

    def P(x, z):
        return ((x - g.x0) * sc, (z - g.z0) * sc)

    for p in village:
        if abs(p["x"] - cx) > half or abs(p["z"] - cz) > half:
            continue
        d.polygon([P(*c) for c in pl.box_corners(pl.plot_box(p, kit))], fill=(196, 92, 52))
    for q in places:
        if abs(q["x"] - cx) > half or abs(q["z"] - cz) > half:
            continue
        x, y = P(q["x"], q["z"])
        r = 3 if q["kind"] == "perch" else 7
        d.ellipse([x - r, y - r, x + r, y + r], fill=KIND_COLOURS[q["kind"]], outline=(0, 0, 0))
        if q["kind"] != "perch":
            d.text((x + 8, y - 6), q["id"], fill=(255, 255, 255))
    im.save(path)


if __name__ == "__main__":
    main()

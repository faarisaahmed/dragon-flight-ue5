#!/usr/bin/env python3
"""vardvik_layout.py - Varðvík re-themed on the existing terrain (IMPL_M3 §6.4; STORY_BIBLE §4.2, §13).

The web bake's village (World.json "village", every plot Varðvík's until settlements.py appends others)
still carried the inherited silhouette: a village stacked up the great rock, a hundred stilt houses and a
monumental hall at the head of a grand stair. This rewrites Varðvík's plots so none of that is left, without
touching the heightmap (Tier 1); --tier2 adds three analytic terrain edits (TerrainPatches.json) and re-lays
the plots they move.

    python3 Tools/WorldBake/vardvik_layout.py [--world Data/World/World.json] [--res 8129] [--tier2]
                                              [--dry-run] [--preview] [--preview-out PNG] [--clear-ledges]

Tier 1 (IMPL_M3 §6.4.1, normative):
  Klakkr      every plot within 70 m of (205, -2060) above h 200 goes (12 today); six garth_a sheep-walls follow
              the 215-225 m contour; four netrack_b fish racks on its ledges (h 120-200, slope < 0.3); a bothy_b
              lookout hut on the crown (landmark place_klakkr_lookout). --clear-ledges also clears the houses on
              its ledges (h >= 115 within 150 m), which the table leaves (reported either way).
  Perched     (critique round 1) no building on a summit or with > 15 m of drop within 10 m of its footprint;
              stilts only as shore stages (<= 6 m above the sea); the old kit's houses swapped for the Norse kit.
  Stilts      (first pass, superseded) 21 of the 105 kept: the steepest drop under them, >= 40 m apart. Each removed one becomes a turf
              house where its footprint fits with slope < 0.25 (the stilt's own spot never does - stilts stand
              where the ground is steeper than 0.8 - so the nearest spot within 80 m that fits), with a garth_a
              ring of 3-5 segments on its downhill side: terraced home-fields stepping up from the shore.
  Austrvarða  austrvarda_a on the east plinth top (145, -1480), facing the sea (landmark place_austrvarda).
  Vestrnaust  naust_b on the west plinth top (-205, -1480) (landmark place_vestrnaust) + a turf cap: three
              garth_b wall segments round the plinth's edge.
  Fjallskáli  hall (longhouse_b x1.25, role hall, landmark place_fjallskali), byre (shed_b) and smithy
              (blackhouse_b, role workshop) round a garth-walled yard near (-320, -2790), the gate (garth_b)
              toward the stair; each building at its footprint's mean ground, sinking up to 0.8 m.
  Old shelf   (-20, -2790): a hay-garth (a garth ring, its gate toward the stair) and two shed_a barns.
  Skálastigr  garth_b sheep-gates across the stair at its bends (-34, -2490) and (-50, -2600).
  Varðfell    Mór's beacon hut (bothy_a, place_mor_hut), her cairn (cairn_b, cairn_vardfell) and her deed-post
              (deedpost_a, place_deed_post) on the summit plateau nearest (-60, -3480) with slope < 0.2.
  Squares     the three kept, tagged place_naust_torg / place_klakkr_torg / place_brunnr.
  Roles       cottage/turf/longhouse/tall/hallhouse/stilt -> house; shed -> boatshed (<= 6 m above the sea) or
              byre; square -> square; new kinds by what they are (wall, rack, hut, cairn, post, landmark...).

Tier 2 (--tier2, IMPL_M3 §6.4.2, optional): writes TerrainPatches.json beside the world file (lower_disc at the
west plinth to 3 m, lower_capsule along Klakkr's saddle to 70 m, flatten_rect under Fjallskáli at its footprint's
median ground) and lays everything on the patched heights (terrain_patch.py, the twin of DragonTerrainPatch.h).
An existing TerrainPatches.json is honoured without --tier2 too (the game applies it), with a note.

Every Varðvík plot gets settlement place_vardvik, a role and "by": "vardvik_layout.py" (IMPL_M3 §6.7). The
pre-M3 plots are kept once, verbatim, in World.json "vardvikSource", so a re-run starts from them again
(idempotent); plots other tools appended (settlements.py) are kept after Varðvík's, in their order. Varðvík's
plots come first in "village", so re-run settlements.py and places.py after this (their plot indices follow).

Heights come from Heightmap_<res>.r16 through np.memmap (never copied or written); footprints from
Data/Village/kit_stats.json + kit_norse_stats.json when present (symmetric half-extents, as places_lib.py and
validate_places.py read them), else the IMPL_M3 §6.5 sizes built in here.
--preview writes Data/World/SettlementsPreview/place_vardvik.png: before | after, hillshade + footprints.
"""

import argparse
import copy
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA_WORLD = os.path.join(ROOT, "Data", "World")
DATA_VILLAGE = os.path.join(ROOT, "Data", "Village")
sys.path.insert(0, HERE)
import terrain_patch  # noqa: E402  (the Tier 2 twin lives beside this script)

TOOL = "vardvik_layout.py"
SETTLEMENT = "place_vardvik"

# --- the web layout (Tools/WorldBake/terrain/berklayout.js; already in final world metres) --------------------
STATUE_PLINTHS = [(-205.0, -1480.0), (145.0, -1480.0)]           # west, east; plinthR 40, plinthH 18
PLINTH_R = 40.0
KLAKKR = (205.0, -2060.0)                                         # ROCK: r 150, crown ~227 m
KLAKKR_R = 150.0
KLAKKR_SADDLE = (400.0, -2100.0)
HALL_OLD = (-20.0, -2790.0)                                       # HALL: pad half-extents 54 x 72, rot 0
HALL_PAD = (54.0, 72.0)
FJALLSKALI = (-320.0, -2790.0)
STAIR = [(-70.0, -2378.0), (-34.0, -2490.0), (-50.0, -2600.0), (-20.0, -2712.0)]
STAIR_W = 12.0
STREAM = [(-640.0, -2300.0), (-560.0, -2318.0), (-500.0, -2330.0), (-440.0, -2318.0), (-390.0, -2312.0), (-340.0, -2310.0)]
STREAM_W = 10.0
VARDFELL = (-60.0, -3480.0)
HARBOUR_MOUTH = (-30.0, -1470.0)
SQUARES = [("place_naust_torg", 84.0, -2330.0), ("place_klakkr_torg", 333.0, -1647.0), ("place_brunnr", -426.0, -1976.0)]
VILLAGE_BOX = (-1350.0, -4340.0, 1230.0, -1060.0)                 # minX, minZ, maxX, maxZ round everything worked in
MAX_HOUSE_H = 215.0                                               # VILLAGE.maxH: where houses give out
MIN_HOUSE_H = 8.0                                                 # houses >= 8 m above the sea (IMPL_M3 §6.2)

# --- the rules' numbers (IMPL_M3 §6.4.1) ------------------------------------------------------------------------
KLAKKR_CROWN_R, KLAKKR_CROWN_H = 70.0, 200.0
KLAKKR_LEDGE_H = 115.0                                            # --clear-ledges: above the saddle's 95 m + 20
STILTS_KEEP, STILT_SPREAD = 21, 40.0
# Critique round 1 (the Berk silhouette was back: houses on the tips of stacks and pinnacles, because the stilt
# rule kept the most perched plots). No building may stand on a local summit or with a long drop beside it;
# stilts survive only as fish- and boat-stages on the shore.
PERCH_DROP, PERCH_RING = 15.0, 10.0     # a drop of more than 15 m within 10 m of the footprint's edge
SUMMIT_RING, SUMMIT_MARGIN = 22.0, 2.5  # ground lower all round, 22 m out from the edge, by > 2.5 m = a summit
STAGE_MAX_H = 6.0                       # stilts kept only as stages at the shoreline (<= 6 m above the sea)
TURF_SLOPE = 0.25
TURF_SEARCH = 80.0
GAP = 1.0                                                         # metres between any two footprints
DEFAULT_SINK = 0.35                                               # ADragonVillage::SinkM

# IMPL_M3 §6.5 sizes, used until P3's kit_norse_stats.json exists (the same numbers as places_lib.py):
# half-extents along local X (the door axis) and Y, and the height (m).
BUILTIN_FOOTPRINTS = {
    "cairn_a": (1.6, 1.6, 2.5), "cairn_b": (2.6, 2.6, 5.2),
    "blackhouse_a": (3.6, 6.2, 3.4), "blackhouse_b": (3.6, 9.6, 3.4),
    "bothy_a": (2.2, 2.6, 2.6), "bothy_b": (3.2, 2.6, 2.6),
    "ropewalk_a": (2.6, 30.5, 3.2), "netrack_a": (1.0, 3.2, 2.4), "netrack_b": (1.2, 3.6, 2.8),
    "mew_a": (2.2, 2.2, 3.0), "mew_b": (12.4, 8.4, 12.0), "slingframe_a": (3.0, 2.4, 4.5),
    "stickhall_a": (7.0, 15.4, 7.0), "naust_a": (5.0, 2.8, 3.0), "naust_b": (6.0, 3.6, 3.4),
    "austrvarda_a": (12.5, 12.5, 41.5), "garth_a": (0.6, 4.1, 1.3), "garth_b": (0.6, 4.1, 1.5),
    "deedpost_a": (0.4, 0.4, 2.2),
    # the pre-M3 kit (kit_stats.json normally overrides these)
    "cottage_a": (5.34, 5.28, 4.76), "cottage_b": (4.9, 3.6, 5.7), "turf_a": (6.43, 5.1, 4.73), "turf_b": (8.25, 8.92, 5.06),
    "longhouse_a": (6.88, 11.56, 6.3), "longhouse_b": (14.55, 6.8, 5.21), "hallhouse_a": (7.29, 14.16, 8.22),
    "hallhouse_b": (7.73, 13.35, 6.24), "tall_a": (5.01, 4.39, 8.26), "tall_b": (4.14, 3.44, 7.35),
    "shed_a": (9.98, 3.77, 3.52), "shed_b": (3.35, 2.01, 4.37), "stilt_a": (5.14, 3.35, 7.34), "stilt_b": (6.29, 3.1, 6.8),
    "square_a": (8.09, 7.29, 4.2), "square_b": (6.8, 6.68, 2.26),
}

HOUSE_KINDS = ("cottage", "turf", "longhouse", "tall", "hallhouse", "stilt")


# ================================================================================================================
# small helpers
# ================================================================================================================

def r1(v):
    return round(float(v), 1)


def r3(v):
    return round(float(v), 3)


def door_yaw(dx, dz):
    """Plot yaw whose door (kit local +X after DragonVillage's +90) faces web direction (dx, dz)."""
    return math.atan2(dx, dz)


def door_dir(yaw):
    return math.sin(yaw), math.cos(yaw)


def seg_dist(x, z, a, b):
    vx, vz = b[0] - a[0], b[1] - a[1]
    l2 = vx * vx + vz * vz
    t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((x - a[0]) * vx + (z - a[1]) * vz) / l2))
    return math.hypot(x - a[0] - vx * t, z - a[1] - vz * t)


def poly_dist(x, z, pts):
    return min(seg_dist(x, z, pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def hash01(*ints):
    """A small deterministic hash (no random module: the layout must be identical every run)."""
    h = 2166136261
    for v in ints:
        h ^= int(v) & 0xFFFFFFFF
        h = (h * 16777619) & 0xFFFFFFFF
        h ^= h >> 13
    return (h & 0xFFFFFF) / float(0xFFFFFF)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ================================================================================================================
# the terrain (memmap, never copied) and the kit
# ================================================================================================================

class Terrain:
    """Bilinear heights (metres) from Heightmap_<res>.r16 via np.memmap, the Tier 2 patch applied in memory."""

    def __init__(self, world, res, heightmap=None, patch=None):
        self.S = float(world["terrainSize"])
        self.zs = float(world["heightmap"]["zScalePercent"])
        self.n = int(res)
        path = heightmap or os.path.join(DATA_WORLD, f"Heightmap_{self.n}.r16")
        if not os.path.exists(path):
            raise SystemExit(f"{TOOL}: {path} missing (Tools/fetch_world.py fetches the heightmaps)")
        if os.path.getsize(path) != self.n * self.n * 2:
            raise SystemExit(f"{TOOL}: {path} is not {self.n}x{self.n} uint16 (pass --res)")
        self.raw = np.memmap(path, dtype="<u2", mode="r", shape=(self.n, self.n))
        self.cell = self.S / (self.n - 1)
        self.patch = patch if patch is not None else terrain_patch.Patch()

    def baked(self, x, z):
        x = np.asarray(x, dtype=np.float64)
        z = np.asarray(z, dtype=np.float64)
        fi = np.clip((x + self.S * 0.5) / self.cell, 0.0, self.n - 1.000001)
        fj = np.clip((z + self.S * 0.5) / self.cell, 0.0, self.n - 1.000001)
        i = np.floor(fi).astype(np.int64)
        j = np.floor(fj).astype(np.int64)
        tx, tz = fi - i, fj - j
        k = self.zs / 100.0 / 128.0
        g = lambda jj, ii: (self.raw[jj, ii].astype(np.float64) - 32768.0) * k  # noqa: E731
        return (g(j, i) * (1 - tx) + g(j, i + 1) * tx) * (1 - tz) + (g(j + 1, i) * (1 - tx) + g(j + 1, i + 1) * tx) * tz

    def h(self, x, z):
        """Ground height (m) as the game will see it (the patch applied when there is one)."""
        hb = self.baked(x, z)
        if self.patch.is_empty():
            return hb
        return terrain_patch.apply(self.patch, x, z, hb)

    def h1(self, x, z):
        return float(self.h(x, z))

    def grad(self, x, z, d=5.0):
        """(dh/dx, dh/dz) by central differences over +-d metres."""
        gx = (self.h1(x + d, z) - self.h1(x - d, z)) / (2 * d)
        gz = (self.h1(x, z + d) - self.h1(x, z - d)) / (2 * d)
        return gx, gz

    def downhill(self, x, z, d=6.0):
        gx, gz = self.grad(x, z, d)
        L = math.hypot(gx, gz)
        if L < 1e-6:
            return 0.0, 1.0
        return -gx / L, -gz / L


class Kit:
    def __init__(self):
        self.fp = dict(BUILTIN_FOOTPRINTS)
        self.sources = []
        for name in ("kit_stats.json", "kit_norse_stats.json"):
            path = os.path.join(DATA_VILLAGE, name)
            if not os.path.exists(path):
                continue
            self.sources.append(name)
            for mesh, st in load_json(path).items():
                if not isinstance(st, dict) or "min" not in st or "max" not in st:
                    continue
                mn, mx = st["min"], st["max"]
                # Symmetric half-extents: the glTF import mirrors local Y, so the box must not care which side is which.
                self.fp[mesh] = (max(abs(mn[0]), abs(mx[0])), max(abs(mn[1]), abs(mx[1])), float(mx[2]))

    def footprint(self, mesh):
        return self.fp.get(mesh, (4.0, 4.0, 4.0))


def plot_mesh(p):
    """The mesh a plot shows: its explicit 'mesh', else '<kind>_a' (what validate_places.py measures)."""
    return p.get("mesh") or f"{p.get('kind', '')}_a"


# ================================================================================================================
# oriented footprints
# ================================================================================================================

class Box:
    """An oriented footprint: centre, the unit door axis (u), half-extents along u (hx) and across it (hy)."""
    __slots__ = ("cx", "cz", "ux", "uz", "hx", "hy")

    def __init__(self, cx, cz, yaw, hx, hy):
        self.cx, self.cz = float(cx), float(cz)
        self.ux, self.uz = door_dir(yaw)
        self.hx, self.hy = float(hx), float(hy)

    @staticmethod
    def of_plot(p, kit, inflate=0.0):
        hx, hy, _ = kit.footprint(plot_mesh(p))
        s = float(p.get("s", 1.0))
        return Box(p["x"], p["z"], float(p.get("yaw", 0.0)), hx * s + inflate, hy * s + inflate)

    def radius(self):
        return math.hypot(self.hx, self.hy)

    def corners(self):
        vx, vz = -self.uz, self.ux
        return [(self.cx + sx * self.hx * self.ux + sy * self.hy * vx, self.cz + sx * self.hx * self.uz + sy * self.hy * vz)
                for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1))]

    def samples(self, n=5):
        vx, vz = -self.uz, self.ux
        t = np.linspace(-1.0, 1.0, n)
        A, B = np.meshgrid(t, t)
        xs = self.cx + A * self.hx * self.ux + B * self.hy * vx
        zs = self.cz + A * self.hx * self.uz + B * self.hy * vz
        return xs.ravel(), zs.ravel()

    def overlaps(self, o):
        """Separating axes (touching edges do not overlap), as places_lib.boxes_overlap."""
        if math.hypot(self.cx - o.cx, self.cz - o.cz) >= self.radius() + o.radius():
            return False
        ca, cb = self.corners(), o.corners()
        for ux, uz in ((self.ux, self.uz), (-self.uz, self.ux), (o.ux, o.uz), (-o.uz, o.ux)):
            pa = [x * ux + z * uz for x, z in ca]
            pb = [x * ux + z * uz for x, z in cb]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return False
        return True


class Claims:
    """Placed footprints on a coarse hash: 'does this overlap anything placed?' in O(nearby)."""

    def __init__(self, cell=40.0):
        self.cell = cell
        self.buckets = {}
        self.items = []

    def _keys(self, b):
        r = b.radius()
        x0, x1 = int(math.floor((b.cx - r) / self.cell)), int(math.floor((b.cx + r) / self.cell))
        z0, z1 = int(math.floor((b.cz - r) / self.cell)), int(math.floor((b.cz + r) / self.cell))
        return [(i, j) for i in range(x0, x1 + 1) for j in range(z0, z1 + 1)]

    def add(self, b, tag=None):
        k = len(self.items)
        self.items.append((b, tag))
        for key in self._keys(b):
            self.buckets.setdefault(key, []).append(k)
        return k

    def hits(self, b, gap=GAP):
        g = Box(b.cx, b.cz, 0.0, 0.0, 0.0)
        g.ux, g.uz, g.hx, g.hy = b.ux, b.uz, b.hx + gap, b.hy + gap
        out, seen = [], set()
        for key in self._keys(g):
            for k in self.buckets.get(key, ()):
                if k in seen:
                    continue
                seen.add(k)
                ob, tag = self.items[k]
                if tag is not None and g.overlaps(ob):
                    out.append(tag)
        return out

    def free(self, b, gap=GAP):
        return not self.hits(b, gap)


# ================================================================================================================
# the layout
# ================================================================================================================

class Layout:
    def __init__(self, world, terrain, kit, tier2, clear_ledges):
        self.world = world
        self.T = terrain
        self.kit = kit
        self.tier2 = tier2
        self.clear_ledges = clear_ledges
        self.claims = Claims()
        self.kept = []          # source plots kept (dicts, copied)
        self.new = []           # plots this tool adds
        self.removed = {}       # reason -> list of source plots
        self.notes = []
        self.report = {}

    # --- footprint measures ------------------------------------------------------------------------------------
    def ground(self, box, n=5):
        """(median, mean, min, max, plane slope, roughness) of the ground under a footprint."""
        xs, zs = box.samples(n)
        h = self.T.h(xs, zs)
        A = np.stack([np.ones_like(xs), xs - box.cx, zs - box.cz], axis=1)
        coef, *_ = np.linalg.lstsq(A, h, rcond=None)
        resid = h - A @ coef
        return (float(np.median(h)), float(np.mean(h)), float(np.min(h)), float(np.max(h)),
                float(math.hypot(coef[1], coef[2])), float(np.max(np.abs(resid))))

    def perched(self, x, z, rad, h=None):
        """'drop' or 'summit' when a building there would read as perched on a stack or pinnacle, else None."""
        h = self.T.h1(x, z) if h is None else h
        a = np.linspace(0.0, 2 * math.pi, 24, endpoint=False)
        near = self.T.h(x + np.sin(a) * (rad + PERCH_RING), z + np.cos(a) * (rad + PERCH_RING))
        if h - float(np.min(near)) > PERCH_DROP:
            return "drop"
        far = self.T.h(x + np.sin(a) * (rad + SUMMIT_RING), z + np.cos(a) * (rad + SUMMIT_RING))
        if float(np.max(far)) < h - SUMMIT_MARGIN:
            return "summit"
        return None

    def make_plot(self, kind, mesh, x, z, yaw, s=1.0, role="", landmark="", h=None, sink=None, ground="median"):
        hx, hy, _ = self.kit.footprint(mesh)
        b = Box(x, z, yaw, hx * s, hy * s)
        med, mean, lo, hi, _, _ = self.ground(b)
        if h is None:
            h = mean if ground == "mean" else med
            if sink is None:
                # Sit into the slope: the downhill edge floats less, the uphill edge is dug in (turf houses are).
                sink = min(0.8, max(DEFAULT_SINK, DEFAULT_SINK + 0.5 * (h - lo)))
        p = {"x": r1(x), "z": r1(z), "h": r1(h), "yaw": r3(yaw), "kind": kind, "s": r3(s), "r": r1(math.hypot(hx, hy) * s),
             "stilt": False, "settlement": SETTLEMENT, "role": role, "mesh": mesh}
        if landmark:
            p["landmark"] = landmark
        if sink is not None and abs(sink - DEFAULT_SINK) > 1e-6:
            p["sink"] = r1(sink)
        p["by"] = TOOL
        return p, b

    def place(self, p, b):
        self.new.append(p)
        self.claims.add(b, p)
        return p

    def kept_plot_conflicts(self, b, gap=0.5):
        return [t for t in self.claims.hits(b, gap) if t is not None and t.get("_src") is not None]

    def evict(self, plots, reason):
        """A feature wins its ground: kept plots under it go (reported)."""
        for p in plots:
            if p in self.kept:
                self.kept.remove(p)
                self.removed.setdefault(reason, []).append(p)
                for k, (bb, t) in enumerate(self.claims.items):
                    if t is p:
                        self.claims.items[k] = (bb, None)

    def place_feature(self, p, b, reason):
        """Fixed features (landmarks, the cluster): whatever kept plot is in the way goes."""
        self.evict(self.kept_plot_conflicts(b), reason)
        return self.place(p, b)

    # --- exclusions for searched placements ------------------------------------------------------------------
    def excluded(self, x, z, rad):
        if poly_dist(x, z, STAIR) < STAIR_W * 0.5 + rad + 6.0:
            return "stair"
        if poly_dist(x, z, STREAM) < STREAM_W * 0.5 + rad + 6.0:
            return "stream"
        a, b = STREAM[-2], STREAM[-1]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        fall = (b[0] + (b[0] - a[0]) / L * 200.0, b[1] + (b[1] - a[1]) / L * 200.0)
        if seg_dist(x, z, b, fall) < STREAM_W + rad + 4.0:
            return "fall"
        if abs(x - HALL_OLD[0]) < HALL_PAD[0] + rad + 8.0 and abs(z - HALL_OLD[1]) < HALL_PAD[1] + rad + 8.0:
            return "hall shelf"
        if math.hypot(x - FJALLSKALI[0], z - FJALLSKALI[1]) < 75.0 + rad:
            return "fjallskali"
        for px, pz in STATUE_PLINTHS:
            if math.hypot(x - px, z - pz) < PLINTH_R + 25.0 + rad:
                return "plinth"
        dk = math.hypot(x - KLAKKR[0], z - KLAKKR[1])
        if dk < KLAKKR_CROWN_R + rad:
            return "klakkr"
        if self.clear_ledges and dk < KLAKKR_R + rad and self.T.h1(x, z) >= KLAKKR_LEDGE_H:
            return "klakkr ledges"
        return None

    # ===========================================================================================================
    def run(self, source):
        for i, p in enumerate(source):
            q = copy.deepcopy(p)
            q["_src"] = i
            self.kept.append(q)
        # Kept plots claim their ground first (by their kit footprint, as validate_places.py measures them).
        for q in self.kept:
            self.claims.add(Box.of_plot(q, self.kit), q)

        self.klakkr_crown()
        self.choose_stilts()
        self.unperch()
        if self.tier2:
            self.relay_tier2()
        self.austrvarda()
        self.vestrnaust()
        self.fjallskali()
        self.old_shelf()
        self.stair_gates()
        self.vardfell()
        self.klakkr_hut()
        self.klakkr_walls()
        self.klakkr_racks()
        # (round 2) the round-1 terraces (a turf house per cut stilt with a 3-5 segment wall arc) read as
        # random placement: farmsteads on closed garth rings (farmsteads()) replace them
        self.tag_kept()
        self.norse_kit_swap()
        self.r2_tidy_houses()
        self.shore_band()
        self.farmsteads()
        self.fjall_ring()
        self.r2_wall_runs()
        return self.output()

    # ===========================================================================================================
    # (M3 critique round 2) From the hero approach Varðvík read as an empty fjord: no nausts, boats, jetty or
    # racks at the water, houses scattered on ledges at arbitrary angles, wall stubs enclosing nothing.
    # ===========================================================================================================
    R2_HOUSE_MAX_H = 110.0          # houses low on the slopes, not up the fells
    R2_HOUSE_MAX_SLOPE = 0.40
    SHORE_C = (84.0, -2330.0)       # Naust-torg
    SHORE_R = 260.0

    def _release(self, q):
        for k, (bb, t) in enumerate(self.claims.items):
            if t is q:
                self.claims.items[k] = (bb, None)

    def _drop(self, q, reason):
        self._release(q)
        if q in self.kept:
            self.kept.remove(q)
        elif q in self.new:
            self.new.remove(q)
        self.removed.setdefault(reason, []).append(q)

    def r2_tidy_houses(self):
        """Houses on ledges or high on the fell go; the rest turn to lie along the contour (door downhill)."""
        dropped, turned = 0, 0
        for q in list(self.kept) + list(self.new):
            if q.get("role") != "house" or q.get("landmark"):
                continue
            b = Box.of_plot(q, self.kit)
            med, mean, lo, hi, slope, rough = self.ground(b)
            if med > self.R2_HOUSE_MAX_H or slope > self.R2_HOUSE_MAX_SLOPE or hi - lo > 6.0 or self.perched(q["x"], q["z"], b.radius(), med):
                self._drop(q, "round 2: ledge or high")
                dropped += 1
                continue
            dx, dz = self.T.downhill(q["x"], q["z"], 8.0)
            yaw = door_yaw(dx, dz)
            hx, hy, _ = self.kit.footprint(plot_mesh(q))
            s_ = float(q.get("s", 1.0))
            nb = Box(q["x"], q["z"], yaw, hx * s_, hy * s_)
            self._release(q)
            if self.claims.free(nb, 0.5):
                nmed, nmean, nlo, nhi, ns, nr = self.ground(nb)
                if nhi - nlo <= 4.5:
                    q["yaw"] = r3(yaw)
                    q["h"] = r1(nmed)
                    q["sink"] = r1(min(0.8, max(DEFAULT_SINK, DEFAULT_SINK + 0.5 * (nmed - nlo))))
                    b = nb
                    turned += 1
            self.claims.add(b, q)
        self.report["r2_houses_dropped"] = dropped
        self.report["r2_houses_turned_to_contour"] = turned

    def shore_band(self):
        """Naust-torg's strand: 4-6 nausts open to the water, 6-10 færings drawn up on the shingle, a stone
        jetty, hjallur fish racks just above; whatever small stood there gives way."""
        cx, cz = self.SHORE_C
        # shore samples: ground 0.4-3 m with water within 14 m, seaward = the lowest point around
        pts = []
        for x in np.arange(cx - self.SHORE_R, cx + self.SHORE_R, 3.0):
            for z in np.arange(cz - self.SHORE_R, cz + self.SHORE_R, 3.0):
                if math.hypot(x - cx, z - cz) > self.SHORE_R:
                    continue
                h = self.T.h1(x, z)
                if not (0.3 <= h <= 4.0):
                    continue
                a = np.linspace(0, 2 * math.pi, 16, endpoint=False)
                ring = self.T.h(x + np.sin(a) * 14.0, z + np.cos(a) * 14.0)
                if float(np.min(ring)) > -0.3:
                    continue
                k = int(np.argmin(ring))
                pts.append((math.hypot(x - cx, z - cz), x, z, h, math.sin(a[k]), math.cos(a[k])))
        pts.sort()
        self.report["shore_samples"] = len(pts)
        placed = {"naust": 0, "faering": 0, "jetty": 0, "rack": 0}
        taken = []

        def spaced(x, z, d):
            return all(math.hypot(x - tx, z - tz) >= d for tx, tz in taken)

        def put(kind, mesh, x, z, yaw, role, h=None, sink=None, max_drop=2.2, evict=True):
            hx, hy, _ = self.kit.footprint(mesh)
            if mesh == "jetty_a":
                hx, hy = 12.3, 2.2          # (its origin is its root: the kit's symmetric half-extents would double it)
            b = Box(x, z, yaw, hx, hy)
            med, mean, lo, hi, slope, rough = self.ground(b)
            if h is None and hi - lo > max_drop:
                return None
            if self.excluded(x, z, b.radius()) in ("stair", "stream", "fall"):
                return None
            hits = self.claims.hits(b, 0.4)
            if hits and (not evict or any(t.get("role") in ("landmark", "square", "hall", "wall") or t.get("landmark") for t in hits)):
                return None
            for t in hits:
                self._drop(t, "round 2: the shore band")
            p, _ = self.make_plot(kind, mesh, x, z, yaw, role=role, h=h, sink=sink)
            return self.place(p, b)

        # the jetty first: where the water deepens fastest, nearest the square
        for d, x, z, h, sx, sz in pts:
            if placed["jetty"]:
                break
            if not (0.6 <= h <= 2.2):
                continue
            far = self.T.h1(x + sx * 20.0, z + sz * 20.0)
            if far > -2.0:
                continue
            if put("jetty", "jetty_a", x + sx * 12.0, z + sz * 12.0, door_yaw(sx, sz), "jetty", h=r1(h - 0.2), sink=0.0) is not None:
                # (the mesh's origin is its root: the plot sits at the root, the pier runs out along +X)
                self.new[-1]["x"], self.new[-1]["z"] = r1(x), r1(z)
                taken.append((x, z))
                taken.append((x + sx * 12.0, z + sz * 12.0))
                placed["jetty"] = 1
        # nausts: open end (+X) to the water, gable to the sea
        for d, x, z, h, sx, sz in pts:
            if placed["naust"] >= 6:
                break
            if not (1.0 <= h <= 3.5) or not spaced(x, z, 15.0):
                continue
            mesh = "naust_b" if placed["naust"] % 2 else "naust_a"
            hx, hy, _ = self.kit.footprint(mesh)
            bx, bz = x - sx * (hx * 0.6), z - sz * (hx * 0.6)        # set back up the strand
            if put("naust", mesh, bx, bz, door_yaw(sx, sz), "boatshed", max_drop=2.5) is not None:
                taken.append((x, z))
                placed["naust"] += 1
        # færings drawn up between them, bows up the beach
        for d, x, z, h, sx, sz in pts:
            if placed["faering"] >= 10:
                break
            if not (0.4 <= h <= 2.4) or not spaced(x, z, 7.0):
                continue
            jit = (hash01(int(x * 10), int(z * 10)) - 0.5) * 0.5
            if put("faering", "faering_a", x - sx * 2.0, z - sz * 2.0, door_yaw(-sx, -sz) + jit, "boat", max_drop=1.6, evict=False) is not None:
                taken.append((x, z))
                placed["faering"] += 1
        # hjallur racks a little up from the strand, across the wind
        for d, x, z, h, sx, sz in pts:
            if placed["rack"] >= 5:
                break
            rx, rz = x - sx * 22.0, z - sz * 22.0
            rh = self.T.h1(rx, rz)
            if not (3.0 <= rh <= 16.0) or not spaced(rx, rz, 13.0):
                continue
            if put("netrack", "netrack_b", rx, rz, door_yaw(-sz, sx), "rack", max_drop=2.0) is not None:
                taken.append((rx, rz))
                placed["rack"] += 1
        self.report["shore_band"] = placed

    def farm_ring(self, x, z, b, gate_dx, gate_dz, tmp=None, diag=None):
        """A closed garth ring round a farmstead's house (tún wall): all of it or None."""
        whx, why, _ = self.kit.footprint("garth_a")
        R = min(b.radius(), 11.5) + whx + 4.0
        # (round 2: the first rings read dashed, a gap at every joint) the segments close up: each chord a
        # little shorter than a segment, so neighbours meet (their ends overlap a hand's breadth)
        n = max(6, int(math.ceil(2 * math.pi * R / (2.0 * why * 0.95))))
        step = 2 * math.pi / n
        ga = math.atan2(gate_dx, gate_dz)
        gate_k = int(round(((ga % (2 * math.pi)) / step))) % n
        segs = []
        house_only = Claims()
        house_only.add(b, "house")
        missing = 0
        for k in range(n):
            a = k * step
            wx, wz = x + math.sin(a) * R, z + math.cos(a) * R
            mesh = "garth_b" if k == gate_k else "garth_a"
            wb = Box(wx, wz, a, whx, why)
            wmed, wmean, wlo, whi, ws, wr = self.ground(wb, 3)
            r_ = None
            if (whi - wlo) / (2.0 * max(whx, why)) > 0.32 or wmed < 1.5:     # validate_places.py's rule (3x3 samples)
                # a gully or an outcrop under one segment: the ring may lack two (never the gate)
                if k != gate_k and missing < 2 and wmed >= 1.5:
                    missing += 1
                    continue
                r_ = "ring ground"
            elif self.excluded(wx, wz, 4.0) in ("stair", "stream", "fall", "hall shelf", "fjallskali"):
                r_ = "ring excluded"
            elif not self.claims.free(wb, 0.2):
                r_ = "ring taken"
            elif not house_only.free(wb, 0.3):
                r_ = "ring self"
            if r_:
                if diag is not None:
                    diag[r_] = diag.get(r_, 0) + 1
                return None
            segs.append((wx, wz, a, mesh, wmed, wlo))
        return segs

    def farmsteads(self):
        """Farms low on the slopes: a turf longhouse lying along the contour (door downhill) inside a closed
        garth ring with its gate toward the door, clustered round the bay and the squares."""
        anchors = [self.SHORE_C] + [(sx, sz) for _, sx, sz in SQUARES]
        cands = []
        for x in np.arange(VILLAGE_BOX[0], VILLAGE_BOX[2], 14.0):
            for z in np.arange(VILLAGE_BOX[1], VILLAGE_BOX[3], 14.0):
                da = min(math.hypot(x - ax, z - az) for ax, az in anchors)
                if da > 700.0:
                    continue
                h = self.T.h1(x, z)
                if not (MIN_HOUSE_H <= h <= 90.0):
                    continue
                cands.append((da + 0.6 * h, x, z))
        cands.sort()
        farms, walls_total, tried = [], 0, 0
        diag = {}
        for _, x, z in cands:
            if len(farms) >= 22:
                break
            if any(math.hypot(x - fx, z - fz) < 55.0 for fx, fz in farms):
                continue
            tried += 1
            mesh = "turfhouse_b" if hash01(int(x), int(z), 3) < 0.35 else "turfhouse_a"
            hx, hy, _ = self.kit.footprint(mesh)
            if self.excluded(x, z, math.hypot(hx, hy) + 18.0):
                diag["excluded"] = diag.get("excluded", 0) + 1
                continue
            dx, dz = self.T.downhill(x, z, 10.0)
            yaw = door_yaw(dx, dz)
            b = Box(x, z, yaw, hx, hy)
            # the ground under the house's own walls (the kit box also holds its kailyard and midden)
            core = Box(x, z, yaw, 4.6, 8.0 if mesh == "turfhouse_a" else 10.5)
            med, mean, lo, hi, slope, rough = self.ground(core)
            fmed, fmean, flo, fhi, _, _ = self.ground(b, 3)
            if slope >= 0.33 or rough > 2.2 or hi - lo > 5.0 or (fhi - flo) / (2.0 * max(hx, hy)) > 0.32 \
                    or self.perched(x, z, core.radius(), med):
                diag["ground"] = diag.get("ground", 0) + 1
                continue
            if not self.claims.free(b, 1.5):
                diag["taken"] = diag.get("taken", 0) + 1
                continue
            tmp = Claims()
            tmp.add(b, "house")
            segs = self.farm_ring(x, z, b, dx, dz, tmp, diag)
            if segs is None:
                continue
            p, pb = self.make_plot(mesh.split("_")[0], mesh, x, z, yaw, role="house", h=med, sink=min(0.9, DEFAULT_SINK + 0.5 * (med - lo)))
            p["from"] = "farmstead"
            self.place(p, pb)
            for wx, wz, a, m, wmed, wlo in segs:
                w, wb = self.make_plot("garth", m, wx, wz, a, role="wall", h=wmed, sink=0.15 + 0.5 * (wmed - wlo))
                w["ring"] = len(farms)
                self.place(w, wb)
                walls_total += 1
            farms.append((x, z))
        # the houses already standing (turned to the contour above) get their own closed ring where one fits
        ringed = 0
        for q in list(self.kept) + [p_ for p_ in self.new if p_.get("from") != "farmstead"]:
            if q.get("role") != "house" or q.get("landmark"):
                continue
            if any(math.hypot(q["x"] - fx, q["z"] - fz) < 40.0 for fx, fz in farms):
                continue
            hb = Box.of_plot(q, self.kit)
            dx, dz = door_dir(float(q.get("yaw", 0.0)))
            segs = self.farm_ring(q["x"], q["z"], hb, dx, dz, None, diag)
            if segs is None:
                continue
            for wx, wz, a_, m, wmed, wlo in segs:
                w, wb = self.make_plot("garth", m, wx, wz, a_, role="wall", h=wmed, sink=0.15 + 0.5 * (wmed - wlo))
                w["ring"] = "house"
                self.place(w, wb)
                walls_total += 1
            farms.append((q["x"], q["z"]))
            ringed += 1
        self.report["r2_houses_ringed"] = ringed
        self.report["r2_farmsteads"] = len(farms) - ringed
        self.report["r2_farm_walls"] = walls_total
        self.report["r2_farm_sites_tried"] = f"{tried} {diag}"

    def fjall_ring(self):
        """Fjallskáli's whole steading walled: a ring round hall, byre and smithy, the gate toward the stair."""
        if not hasattr(self, "fjall_centre"):
            return
        cx, cz = self.fjall_centre
        whx, why, _ = self.kit.footprint("garth_a")
        R = 42.0
        n = max(8, int(math.ceil(2 * math.pi * R / (2.0 * why * 0.95))))    # closed: neighbours meet
        st = STAIR[-1]
        ga = math.atan2(st[0] - cx, st[1] - cz)
        placed = 0
        for k in range(n):
            a = ga + k * 2 * math.pi / n
            x, z = cx + math.sin(a) * R, cz + math.cos(a) * R
            mesh = "garth_b" if k == 0 else "garth_a"
            hx, hy, _ = self.kit.footprint(mesh)
            b = Box(x, z, a, hx, hy)
            med, mean, lo, hi, slope, rough = self.ground(b, 3)
            if (hi - lo) / (2.0 * max(hx, hy)) > 0.32 or med < 1.0:
                continue
            if any(t.get("role") != "wall" for t in self.claims.hits(b, 0.1)):
                continue                      # (only another wall may touch it: its neighbours in the ring)
            p, _ = self.make_plot("garth", mesh, x, z, a, role="wall", h=med, sink=0.15 + 0.5 * (med - lo))
            p["ring"] = "fjallskali"
            self.place(p, b)
            placed += 1
        self.report["fjallskali_ring_walls"] = f"{placed} of {n}"

    def r2_wall_runs(self):
        """Wall runs of fewer than three joined segments enclose nothing: they go (rings and lines of 3+ stay)."""
        walls = [q for q in self.kept + self.new if q.get("role") == "wall" and str(q.get("mesh", q.get("kind", ""))).startswith("garth")]
        whx, why, _ = self.kit.footprint("garth_a")
        link = 2.0 * why + 3.0
        parent = list(range(len(walls)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for i in range(len(walls)):
            for j in range(i + 1, len(walls)):
                if abs(walls[i]["x"] - walls[j]["x"]) < link and abs(walls[i]["z"] - walls[j]["z"]) < link \
                        and math.hypot(walls[i]["x"] - walls[j]["x"], walls[i]["z"] - walls[j]["z"]) < link:
                    parent[find(i)] = find(j)
        groups = {}
        for i in range(len(walls)):
            groups.setdefault(find(i), []).append(walls[i])
        gone = 0
        for g in groups.values():
            if len(g) < 3:
                for q in g:
                    self._drop(q, "round 2: a wall stub")
                    gone += 1
        self.report["r2_wall_stubs_dropped"] = gone
        self.report["r2_wall_groups"] = sum(1 for g in groups.values() if len(g) >= 3)

    # --- (round 1) the old kit's Norwegian log cabins, shingled halls and open sheds -> the Norse kit -------
    SWAP = {"cottage": ("turfhouse_a", "blackhouse_a"), "tall": ("turfhouse_a", "blackhouse_a"),
            "turf": ("turfhouse_a", "blackhouse_a"), "longhouse": ("turfhouse_b", "turfhouse_a", "blackhouse_b"),
            "hallhouse": ("turfhouse_b", "blackhouse_b", "turfhouse_a"), "stilt": ("naust_a",),
            "shed": ("blackhouse_b", "blackhouse_a", "bothy_a")}

    def norse_kit_swap(self):
        swapped, dropped = 0, []
        for q in list(self.kept):
            k = q.get("kind", "")
            if k not in self.SWAP:
                continue
            boatshed = q.get("role") == "boatshed"
            prefs = ("naust_a", "naust_b") if boatshed else self.SWAP[k]
            if not boatshed and k in ("cottage", "tall", "turf") and hash01(q["_src"], 5) < 0.25:
                prefs = ("blackhouse_a", "turfhouse_a")           # a few thatched blackhouses among the turf
            # free this plot's own claim, then the first mesh that fits where it stood wins
            own = [i for i, (bb, t) in enumerate(self.claims.items) if t is q]
            for i in own:
                self.claims.items[i] = (self.claims.items[i][0], None)
            yaw = float(q.get("yaw", 0.0))
            done = False
            for mesh in prefs:
                hx, hy, _ = self.kit.footprint(mesh)
                b = Box(q["x"], q["z"], yaw, hx, hy)
                if not self.claims.free(b, 0.5):
                    continue
                med, mean, lo, hi, slope, rough = self.ground(b)
                if hi - lo > 4.5 or self.perched(q["x"], q["z"], b.radius(), med):
                    continue
                q["kind"], q["mesh"], q["s"] = mesh.split("_")[0], mesh, 1.0
                q["r"] = r1(math.hypot(hx, hy))
                q["h"] = r1(med)
                q["sink"] = r1(min(0.8, max(DEFAULT_SINK, DEFAULT_SINK + 0.5 * (med - lo))))
                q["stilt"] = False
                self.claims.add(b, q)
                swapped += 1
                done = True
                break
            if not done:
                dropped.append(q)
        for q in dropped:
            self.kept.remove(q)
            self.removed.setdefault("kit swap: no fit", []).append(q)
        self.report["kit_swapped"] = swapped
        self.report["kit_swap_dropped"] = len(dropped)

    # --- Klakkr's crown ----------------------------------------------------------------------------------------
    def klakkr_crown(self):
        gone, ledges = [], []
        for q in list(self.kept):
            d = math.hypot(q["x"] - KLAKKR[0], q["z"] - KLAKKR[1])
            if d < KLAKKR_CROWN_R and q["h"] > KLAKKR_CROWN_H:
                gone.append(q)
            elif d < KLAKKR_R and q["h"] >= KLAKKR_LEDGE_H and q["kind"] != "square":
                ledges.append(q)
        self.evict(gone, "klakkr crown")
        self.report["klakkr_crown_removed"] = len(gone)
        if self.clear_ledges:
            self.evict(ledges, "klakkr ledges")
            self.report["klakkr_ledges_removed"] = len(ledges)
        else:
            self.report["klakkr_ledge_houses_left"] = len(ledges)
            if ledges:
                hs = sorted(round(q["h"]) for q in ledges)
                self.notes.append(f"Klakkr: {len(ledges)} houses stay on its ledges (h {hs[0]}-{hs[-1]} m within {KLAKKR_R:.0f} m); "
                                  f"the table clears only the crown. --clear-ledges removes them too.")

    # --- stilts --------------------------------------------------------------------------------------------------
    def stilt_drop(self, q):
        """How far the ground falls away under a stilt house: its h minus the lowest ground 6-12 m out."""
        best = 0.0
        for rr in (6.0, 9.0, 12.0):
            for k in range(16):
                a = k / 16.0 * 2 * math.pi
                best = max(best, q["h"] - self.T.h1(q["x"] + math.sin(a) * rr, q["z"] + math.cos(a) * rr))
        return best

    def choose_stilts(self):
        stilts = [q for q in self.kept if q["kind"] == "stilt"]
        # (round 1) only fish- and boat-stages at the shoreline: <= 6 m above the sea, lowest first; the
        # steepest-drop rule of the first pass picked exactly the most perched plots
        shore = [q for q in stilts if float(q["h"]) <= STAGE_MAX_H]
        scored = sorted(((float(q["h"]), q["_src"], q) for q in shore), key=lambda t: (t[0], t[1]))
        keep = []
        for _, _, q in scored:
            if len(keep) >= STILTS_KEEP:
                break
            if all(math.hypot(q["x"] - k["x"], q["z"] - k["z"]) >= STILT_SPREAD for k in keep):
                keep.append(q)
        for q in keep:
            q["role"] = "boatshed"
        cut = [q for q in stilts if q not in keep]
        self.evict(cut, "stilt cut")
        self.stilts_cut = sorted(cut, key=lambda q: q["_src"])
        self.report["stilts_before"] = len(stilts)
        self.report["stilts_kept"] = len(keep)
        self.report["stilts_removed"] = len(cut)
        if len(keep) < STILTS_KEEP:
            self.notes.append(f"stilts: only {len(keep)} could be kept >= {STILT_SPREAD:.0f} m apart")

    def unperch(self):
        """(round 1) Every kept building on a summit or a drop goes; houses are re-seated as turf houses."""
        moved = {"drop": 0, "summit": 0}
        gone = []
        for q in list(self.kept):
            k = q.get("kind", "")
            if k == "square" or (k == "stilt" and q.get("role") == "boatshed"):
                continue
            b = Box.of_plot(q, self.kit)
            why = self.perched(q["x"], q["z"], b.radius(), float(q["h"]))
            if why:
                moved[why] += 1
                gone.append(q)
        self.evict(gone, "perched")
        # houses come back as turf houses on garths nearby (sheds and the rest are just dropped)
        self.stilts_cut = sorted(self.stilts_cut + [q for q in gone if q.get("kind") in HOUSE_KINDS], key=lambda q: q["_src"])
        self.report["perched_removed"] = len(gone)
        self.report["perched_drop"] = moved["drop"]
        self.report["perched_summit"] = moved["summit"]

    # --- Tier 2: plots on ground the patch moved --------------------------------------------------------------------
    def relay_tier2(self):
        moved, dropped = 0, []
        bounds = self.T.patch.bounds()
        for q in list(self.kept):
            b = Box.of_plot(q, self.kit)
            r = b.radius()
            if bounds is None or q["x"] + r < bounds[0] or q["x"] - r > bounds[2] or q["z"] + r < bounds[1] or q["z"] - r > bounds[3]:
                continue
            xs, zs = b.samples(5)
            if float(np.max(np.abs(self.T.h(xs, zs) - self.T.baked(xs, zs)))) < 0.05:
                continue   # the patch does not reach this footprint
            med, mean, lo, hi, slope, rough = self.ground(b)
            if q["kind"] != "stilt" and (slope > 0.35 or rough > 2.0):
                dropped.append(q)
                continue
            q["h"] = r1(med)
            moved += 1
        self.evict(dropped, "tier2 slope")
        self.report["tier2_relaid"] = moved
        self.report["tier2_dropped"] = len(dropped)

    # --- Austrvarða and Vestrnaust ---------------------------------------------------------------------------------
    def sea_dir(self, x, z, r=70.0):
        """The direction to the lowest ground r metres out (where the water is)."""
        best, d = 1e9, (0.0, 1.0)
        for k in range(32):
            a = k / 32.0 * 2 * math.pi
            hh = self.T.h1(x + math.sin(a) * r, z + math.cos(a) * r)
            if hh < best:
                best, d = hh, (math.sin(a), math.cos(a))
        return d

    def plinth_top_radius(self, x, z):
        """How far from the plinth's centre the top stays within 1.5 m of its centre height."""
        hc = self.T.h1(x, z)
        for rr in np.arange(2.0, 60.0, 1.0):
            ring = [self.T.h1(x + math.sin(a) * rr, z + math.cos(a) * rr) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
            if min(ring) < hc - 1.5:
                return float(rr - 1.0)
        return 59.0

    def austrvarda(self):
        x, z = STATUE_PLINTHS[1]
        # Facing the sea: the harbour mouth opens south (+z); the spec's yaw is 0 there.
        p, b = self.make_plot("austrvarda", "austrvarda_a", x, z, 0.0, role="landmark", landmark="place_austrvarda", sink=0.6)
        self.place_feature(p, b, "austrvarda")
        self.report["austrvarda_h"] = p["h"]

    def vestrnaust(self):
        cx, cz = STATUE_PLINTHS[0]
        dx, dz = self.sea_dir(cx, cz)
        yaw = door_yaw(dx, dz)
        x, z = cx, cz
        if self.tier2:
            # The lowered skerry is 40 m across at 3 m: the naust goes to its seaward edge, open to the water.
            hx, hy, _ = self.kit.footprint("naust_b")
            off = max(0.0, self.plinth_top_radius(cx, cz) - hx - 4.0)
            x, z = cx + dx * off, cz + dz * off
        p, b = self.make_plot("naust", "naust_b", x, z, yaw, role="boatshed", landmark="place_vestrnaust")
        self.place_feature(p, b, "vestrnaust")
        # The turf cap: three garth_b segments round the top's edge, on the landward side behind the naust.
        top = self.plinth_top_radius(cx, cz)
        R = max(b.radius() + 1.8, min(top - 1.0, b.radius() + 6.0))
        placed = self.wall_arc(x, z, math.atan2(-dx, -dz), R, 3, "garth_b", role="wall", max_drop=2.5)
        self.report["vestrnaust_cap_walls"] = placed
        self.report["vestrnaust_h"] = p["h"]
        self.report["plinth_top_r"] = round(top, 1)
        if placed < 3:
            self.notes.append(f"Vestrnaust: only {placed} of 3 cap walls fit on the plinth top (r {top:.0f} m)")

    # --- walls ------------------------------------------------------------------------------------------------------
    def wall(self, x, z, yaw, mesh="garth_a", role="wall", max_drop=2.0, gap=0.3, feature=False):
        """One wall segment (long axis = local Y, across its yaw) if its ground is fit and it overlaps nothing."""
        hx, hy, _ = self.kit.footprint(mesh)
        b = Box(x, z, yaw, hx, hy)
        med, mean, lo, hi, slope, rough = self.ground(b, 3)
        if hi - lo > max_drop or med < 1.0:
            return None
        if not feature and not self.claims.free(b, gap):
            return None
        if feature and self.claims.hits(b, gap) and not all(t.get("_src") is not None for t in self.claims.hits(b, gap)):
            return None
        p, _ = self.make_plot("garth", mesh, x, z, yaw, role=role, h=med, sink=0.15 + 0.5 * (med - lo))
        if feature:
            return self.place_feature(p, b, "walls")
        return self.place(p, b)

    def arc_step(self, R, mesh, gap=0.4):
        """Angle between neighbouring wall centres on a circle of radius R so their boxes do not touch."""
        hx, hy, _ = self.kit.footprint(mesh)
        chord = 2.0 * hy + gap + 2.0 * hx * (2.0 * hy) / max(R, 1.0)   # the inner corners close in by ~ thickness * length / R
        return 2.0 * math.asin(min(1.0, chord / (2.0 * R)))

    def wall_arc(self, cx, cz, centre_ang, R, n, mesh, role="wall", max_drop=2.0, gate_toward=None, feature=False):
        """n wall segments tangent to a circle round (cx, cz), centred on the direction centre_ang (yaw-style angle)."""
        step = self.arc_step(R, mesh)
        angs = [centre_ang + (k - (n - 1) * 0.5) * step for k in range(n)]
        gate_k = None
        if gate_toward is not None:
            ga = math.atan2(gate_toward[0] - cx, gate_toward[1] - cz)
            gate_k = min(range(n), key=lambda k: abs(math.atan2(math.sin(angs[k] - ga), math.cos(angs[k] - ga))))
        placed = 0
        for k, a in enumerate(angs):
            m = "garth_b" if k == gate_k else mesh
            x, z = cx + math.sin(a) * R, cz + math.cos(a) * R
            if self.wall(x, z, a, m, role, max_drop, feature=feature):
                placed += 1
        return placed

    # --- Fjallskáli --------------------------------------------------------------------------------------------------
    def cluster_boxes(self, cx, cz, upx, upz, A):
        """The hall uphill of the yard, the byre and the smithy on its flanks, all facing into it."""
        lx, lz = upz, -upx      # left of 'up' (90 degrees)
        # (round 1: the hall was the old kit's longhouse_b, a flat khaki "canvas" roof; the byre a log shed)
        s_hall = 1.3
        hx, hy, _ = self.kit.footprint("turfhouse_b")
        bhx, bhy, _ = self.kit.footprint("blackhouse_a")
        shx, shy, _ = self.kit.footprint("blackhouse_b")
        out = []
        # The hall: door down into the yard. longhouse_b's door axis is its long one, so it lies up the slope.
        d = A + hx * s_hall + 2.0
        out.append(("turfhouse", "turfhouse_b", cx + upx * d, cz + upz * d, door_yaw(-upx, -upz), s_hall, "hall", "place_fjallskali"))
        d = A + bhx + 2.0
        out.append(("blackhouse", "blackhouse_a", cx + lx * d, cz + lz * d, door_yaw(-lx, -lz), 1.0, "byre", ""))
        d = A + shx + 2.0
        out.append(("blackhouse", "blackhouse_b", cx - lx * d, cz - lz * d, door_yaw(lx, lz), 1.0, "workshop", ""))
        return out

    def fjallskali(self):
        # Tier 1 has the natural slope (a knoll and a gully cross the spot): search the ground within 60 m of
        # (-320, -2790) for the yard whose three buildings sit flattest; Tier 2 flattens the rect under it.
        A = 13.0
        best = None
        cands = [(0.0, 0.0)] + [(r * math.sin(a), r * math.cos(a)) for r in (10.0, 20.0, 30.0, 40.0, 50.0, 60.0)
                                for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
        for ox, oz in cands:
            cx, cz = FJALLSKALI[0] + ox, FJALLSKALI[1] + oz
            dx, dz = self.T.downhill(cx, cz, 12.0)
            yb = Box(cx, cz, door_yaw(dx, dz), A, A)
            ymed, ymean, ylo, yhi, yslope, yrough = self.ground(yb)
            # The hall uphill of the yard, or lying along the contour (its long, door axis across the fall)
            # with the yard on either hand: whichever lets the long building settle into the slope.
            for turn in (0.0, math.pi * 0.5, -math.pi * 0.5):
                c, s_ = math.cos(turn), math.sin(turn)
                upx, upz = -(dx * c - dz * s_), -(dx * s_ + dz * c)
                cost = (yhi - ylo) * 1.5 + 0.02 * math.hypot(ox, oz) + (0.5 if turn else 0.0)
                for kind, mesh, x, z, yaw, s, role, lm in self.cluster_boxes(cx, cz, upx, upz, A):
                    hx, hy, _ = self.kit.footprint(mesh)
                    med, mean, lo, hi, slope, rough = self.ground(Box(x, z, yaw, hx * s, hy * s))
                    cost += (hi - lo) * (3.0 if role == "hall" else 1.0) + rough * 2.0
                if best is None or cost < best[0]:
                    best = (cost, cx, cz, upx, upz)
        if self.tier2:
            # The flattened shelf is 68 x 48 m: the cluster lies along it, the hall's long (door) axis east-west
            # at its west end, the yard 12 m east of the shelf's centre so the hall stays on the flat.
            best = (0.0, FJALLSKALI[0] + 12.0, FJALLSKALI[1], -1.0, 0.0)
        _, cx, cz, upx, upz = best
        self.fjall_centre = (cx, cz)
        spread = []
        for kind, mesh, x, z, yaw, s, role, lm in self.cluster_boxes(cx, cz, upx, upz, A):
            p, b = self.make_plot(kind, mesh, x, z, yaw, s=s, role=role, landmark=lm, ground="mean")
            self.place_feature(p, b, "fjallskali")
            hx, hy, _ = self.kit.footprint(mesh)
            med, mean, lo, hi, slope, rough = self.ground(Box(x, z, yaw, hx * s, hy * s))
            spread.append(f"{role} {hi - lo:.1f} m")
        # The yard wall: the downhill side closed, the flanks either side of the byre and the smithy, nothing
        # across the hall's front; one garth_b gate on whichever segment looks most toward the stair.
        lx, lz = upz, -upx
        stair_top = STAIR[-1]
        whx, why, _ = self.kit.footprint("garth_a")
        E = A + 0.8
        pitch = 2.0 * why + 0.7          # segment centres along a side; the corners stay clear for the next side
        segs = []
        for (nx, nz), ks in (((-upx, -upz), (-1, 0, 1)), ((lx, lz), (-1, 1)), ((-lx, -lz), (-1, 1))):
            tx, tz = -nz, nx
            for k in ks:
                segs.append((cx + nx * E + tx * k * pitch, cz + nz * E + tz * k * pitch, math.atan2(nx, nz)))
        ga = math.atan2(stair_top[0] - cx, stair_top[1] - cz)

        def off(i):
            a = math.atan2(segs[i][0] - cx, segs[i][1] - cz)
            return abs(math.atan2(math.sin(a - ga), math.cos(a - ga)))

        gate = min(range(len(segs)), key=off)
        walls = 0
        for i, (x, z, yaw) in enumerate(segs):
            if self.wall(x, z, yaw, "garth_b" if i == gate else "garth_a", "wall", max_drop=4.0, gap=0.1):
                walls += 1
        self.report["fjallskali_centre"] = [r1(cx), r1(cz)]
        self.report["fjallskali_moved_m"] = r1(math.hypot(cx - FJALLSKALI[0], cz - FJALLSKALI[1]))
        self.report["fjallskali_relief"] = ", ".join(spread)
        self.report["fjallskali_yard_walls"] = walls

    # --- the old hall shelf --------------------------------------------------------------------------------------------
    def old_shelf(self):
        cx, cz = HALL_OLD
        R = 15.0
        step = self.arc_step(R, "garth_a")
        n = int(2 * math.pi / step)
        placed = self.wall_arc(cx, cz, 0.0, R, n, "garth_a", role="wall", gate_toward=STAIR[-1])
        barns = 0
        for side in (-1.0, 1.0):
            # North of the ring (uphill, the crag behind): doors facing the ring, either side of its axis.
            a = math.pi + side * math.radians(50.0)
            hx, hy, _ = self.kit.footprint("blackhouse_b")
            d = R + 3.0 + hx
            x, z = cx + math.sin(a) * d, cz + math.cos(a) * d
            p, b = self.make_plot("blackhouse", "blackhouse_b", x, z, door_yaw(cx - x, cz - z), role="byre")
            if self.claims.free(b, 0.5):
                self.place(p, b)
                barns += 1
        self.report["hay_garth_walls"] = placed
        self.report["hay_barns"] = barns

    # --- Skálastigr --------------------------------------------------------------------------------------------------
    def stair_gates(self):
        n = 0
        for i in (1, 2):
            a, b, c = STAIR[i - 1], STAIR[i], STAIR[i + 1]
            d1 = (b[0] - a[0], b[1] - a[1])
            d2 = (c[0] - b[0], c[1] - b[1])
            L1, L2 = math.hypot(*d1), math.hypot(*d2)
            tx, tz = d1[0] / L1 + d2[0] / L2, d1[1] / L1 + d2[1] / L2
            # The gate's wall lies across the path: its thin (door) axis along the way up.
            if self.wall(b[0], b[1], math.atan2(tx, tz), "garth_b", "wall", max_drop=12.0, feature=True):
                n += 1
        self.report["stair_gates"] = n

    # --- Varðfell ------------------------------------------------------------------------------------------------------
    def flat_spot(self, cx, cz, mesh, max_slope, rmax, yaw_fn, prefer_high=False, avoid=None, rmin=0.0, s=1.0):
        """The fit spot nearest (cx, cz) (or the highest, with prefer_high) for mesh within rmax."""
        hx, hy, _ = self.kit.footprint(mesh)
        best = None
        for rr in np.arange(rmin, rmax + 0.1, 3.0):
            n = 1 if rr < 1e-6 else max(8, int(2 * math.pi * rr / 3.0))
            for k in range(n):
                a = k / n * 2 * math.pi + rr * 0.37
                x, z = cx + math.sin(a) * rr, cz + math.cos(a) * rr
                yaw = yaw_fn(x, z)
                b = Box(x, z, yaw, hx * s, hy * s)
                med, mean, lo, hi, slope, rough = self.ground(b)
                if slope >= max_slope or rough > 0.8 or not self.claims.free(b, 1.5):
                    continue
                if avoid and avoid(x, z):
                    continue
                score = -med + 0.02 * rr if prefer_high else rr + slope * 20.0
                if best is None or score < best[0]:
                    best = (score, x, z, yaw)
            if best is not None and not prefer_high:
                return best
        return best

    def vardfell(self):
        to_harbour = lambda x, z: door_yaw(HARBOUR_MOUTH[0] - x, HARBOUR_MOUTH[1] - z)  # noqa: E731
        hut = self.flat_spot(VARDFELL[0], VARDFELL[1], "bothy_a", 0.2, 220.0, to_harbour)
        if hut is None:
            self.notes.append("Varðfell: no spot with slope < 0.2 for the hut within 220 m; nothing placed")
            return
        _, hx_, hz_, hyaw = hut
        p, b = self.make_plot("bothy", "bothy_a", hx_, hz_, hyaw, role="hut", landmark="place_mor_hut")
        self.place(p, b)
        # Her deed-post 4 m in front of the door, its carved face to the door.
        dx, dz = door_dir(hyaw)
        fx, fz = hx_ + dx * (self.kit.footprint("bothy_a")[0] + 4.0), hz_ + dz * (self.kit.footprint("bothy_a")[0] + 4.0)
        # A post needs no flat ground, only firm: slope < 0.6 within 12 m of the door.
        post = self.flat_spot(fx, fz, "deedpost_a", 0.6, 12.0, lambda x, z: door_yaw(hx_ - x, hz_ - z))
        if post:
            q, qb = self.make_plot("deedpost", "deedpost_a", post[1], post[2], post[3], role="post", landmark="place_deed_post")
            self.place(q, qb)
        # Her cairn on the highest fit ground 10-40 m from the hut (it is lit every spring: seen from the bay).
        cairn = self.flat_spot(hx_, hz_, "cairn_b", 0.2, 40.0, to_harbour, prefer_high=True, rmin=10.0)
        if cairn:
            c, cb = self.make_plot("cairn", "cairn_b", cairn[1], cairn[2], cairn[3], role="cairn", landmark="cairn_vardfell")
            self.place(c, cb)
        self.report["vardfell"] = {"hut": [p["x"], p["z"], p["h"]], "post": bool(post), "cairn": [c["x"], c["z"], c["h"]] if cairn else None,
                                   "from_summit_m": r1(math.hypot(hx_ - VARDFELL[0], hz_ - VARDFELL[1]))}
        if not post or not cairn:
            self.notes.append("Varðfell: " + ("no flat ground for the deed-post by the hut; " if not post else "")
                              + ("no flat high ground for the cairn within 40 m of the hut" if not cairn else ""))

    # --- Klakkr: the lookout, the sheep-walls, the racks ------------------------------------------------------------
    def klakkr_hut(self):
        to_mouth = lambda x, z: door_yaw(HARBOUR_MOUTH[0] - x, HARBOUR_MOUTH[1] - z)  # noqa: E731
        spot = self.flat_spot(KLAKKR[0], KLAKKR[1], "bothy_b", 0.25, 36.0, to_mouth, prefer_high=True)
        if spot is None:
            self.notes.append("Klakkr: no spot for the lookout hut on the crown")
            return
        p, b = self.make_plot("bothy", "bothy_b", spot[1], spot[2], spot[3], role="hut", landmark="place_klakkr_lookout")
        self.place(p, b)
        self.report["klakkr_lookout"] = [p["x"], p["z"], p["h"]]

    def contour(self, cx, cz, level, rmax=130.0):
        """The level-m contour round a summit: (x, z, outward angle) at 1 degree steps."""
        pts = []
        for k in range(360):
            a = math.radians(k)
            rr = np.arange(2.0, rmax, 0.5)
            hs = self.T.h(cx + np.sin(a) * rr, cz + np.cos(a) * rr)
            below = np.nonzero(hs < level)[0]
            if len(below) == 0:
                continue
            j = int(below[0])
            if j == 0:
                continue
            # Linear between the last sample above and the first below.
            r0, r1_, h0, h1_ = rr[j - 1], rr[j], hs[j - 1], hs[j]
            t = (h0 - level) / max(h0 - h1_, 1e-6)
            R = r0 + (r1_ - r0) * t
            pts.append((cx + math.sin(a) * R, cz + math.cos(a) * R, a, R))
        return pts

    def klakkr_walls(self):
        """Six sheep-walls along the crown's rim, on the 215-225 m band before the cliff: walls that keep the flock
        off the drop. The rim is jagged (crags and gullies), so every candidate is measured whole: all of its
        ground inside the band, at most 3 m of fall along it, the drop within 6 m beyond its outer face. Runs of
        three, one toward the saddle and one toward the harbour mouth, each wall following on from the last."""
        whx, why, _ = self.kit.footprint("garth_a")
        cands = []
        for ad in range(0, 360, 3):
            a = math.radians(ad)
            for rr in np.arange(12.0, 80.0, 1.5):
                x, z = KLAKKR[0] + math.sin(a) * rr, KLAKKR[1] + math.cos(a) * rr
                hc = self.T.h1(x, z)
                if not 215.0 <= hc <= 226.5:
                    continue
                for dyaw in (0.0, -0.35, 0.35, -0.7, 0.7):
                    yaw = a + dyaw
                    b = Box(x, z, yaw, whx, why)
                    xs, zs = b.samples(3)
                    hs = self.T.h(xs, zs)
                    if hs.min() < 215.0 or hs.max() > 226.5 or hs.max() - hs.min() > 3.0:
                        continue
                    ux, uz = door_dir(yaw)
                    # Near the rim: the ground 5 m out from its face has fallen away.
                    out = self.T.h1(x + ux * (whx + 5.0), z + uz * (whx + 5.0))
                    if out > hc - 4.0:
                        continue
                    cands.append((x, z, yaw, a))
        placed = 0
        for anchor in (KLAKKR_SADDLE, HARBOUR_MOUTH):
            aa = math.atan2(anchor[0] - KLAKKR[0], anchor[1] - KLAKKR[1])
            angd = lambda c: abs(math.atan2(math.sin(c[3] - aa), math.cos(c[3] - aa)))  # noqa: E731
            prev, run = None, 0
            for c in sorted(cands, key=angd):
                if run >= 3:
                    break
                if prev is not None:
                    d = math.hypot(c[0] - prev[0], c[1] - prev[1])
                    if not 2.0 * why + 0.4 <= d <= 2.0 * why + 4.0:
                        continue
                if self.wall(c[0], c[1], c[2], "garth_a", "wall", max_drop=3.0):
                    prev, run = c, run + 1
                    placed += 1
            # A run that could not follow on: take the next best anywhere along the rim.
            if run < 3:
                for c in sorted(cands, key=angd):
                    if run >= 3:
                        break
                    if self.wall(c[0], c[1], c[2], "garth_a", "wall", max_drop=3.0):
                        run += 1
                        placed += 1
        self.report["klakkr_walls"] = placed
        if placed < 6:
            self.notes.append(f"Klakkr: {placed} of 6 sheep-walls fit along the crown's 215-225 m rim")

    def klakkr_racks(self):
        cands = []
        for gx in np.arange(KLAKKR[0] - 160.0, KLAKKR[0] + 160.1, 4.0):
            for gz in np.arange(KLAKKR[1] - 160.0, KLAKKR[1] + 160.1, 4.0):
                d = math.hypot(gx - KLAKKR[0], gz - KLAKKR[1])
                if d > 160.0 or d < KLAKKR_CROWN_R * 0.5:
                    continue
                hh = self.T.h1(gx, gz)
                if not 120.0 <= hh <= 200.0:
                    continue
                dx, dz = self.T.downhill(gx, gz, 4.0)
                yaw = door_yaw(dx, dz)
                hx, hy, _ = self.kit.footprint("netrack_b")
                b = Box(gx, gz, yaw, hx, hy)
                med, mean, lo, hi, slope, rough = self.ground(b)
                if slope >= 0.3 or rough > 0.6 or not 120.0 <= med <= 200.0:
                    continue
                if poly_dist(gx, gz, STAIR) < 20.0:
                    continue
                cands.append((slope, gx, gz, yaw))
        cands.sort()
        placed = []
        for slope, x, z, yaw in cands:
            if len(placed) >= 4:
                break
            if any(math.hypot(x - px, z - pz) < 25.0 for px, pz in placed):
                continue
            p, b = self.make_plot("netrack", "netrack_b", x, z, yaw, role="rack")
            if not self.claims.free(b, GAP):
                continue
            self.place(p, b)
            placed.append((x, z))
        self.report["klakkr_racks"] = len(placed)
        if len(placed) < 4:
            self.notes.append(f"Klakkr: {len(placed)} of 4 fish racks found ledges with slope < 0.3 at h 120-200")

    # --- turf houses on garths, for the cut stilts ----------------------------------------------------------------------
    def turf_try(self, x, z, mesh, s, n_walls, seed):
        """A turf house at (x, z) with its downhill garth ring, or None. Returns (score, house, walls)."""
        hx, hy, _ = self.kit.footprint(mesh)
        rad = math.hypot(hx, hy) * s
        if self.excluded(x, z, rad):
            return None
        dx, dz = self.T.downhill(x, z, 8.0)
        yaw = door_yaw(dx, dz) + (hash01(seed, 7) - 0.5) * 0.3
        b = Box(x, z, yaw, hx * s, hy * s)
        med, mean, lo, hi, slope, rough = self.ground(b)
        if slope >= TURF_SLOPE or rough > 1.2 or med < MIN_HOUSE_H or med > MAX_HOUSE_H:
            return None
        if self.perched(x, z, b.radius(), med):
            return None
        if not self.claims.free(b, GAP + 0.5):
            return None
        # The garth ring on the downhill side, every segment fit, at least three.
        whx, why, _ = self.kit.footprint("garth_a")
        R = b.radius() + whx + 1.6
        step = self.arc_step(R, "garth_a")
        base = math.atan2(dx, dz)
        walls = []
        tmp = Claims()
        tmp.add(b, "house")
        for k in range(n_walls):
            a = base + (k - (n_walls - 1) * 0.5) * step
            wx, wz = x + math.sin(a) * R, z + math.cos(a) * R
            wb = Box(wx, wz, a, whx, why)
            wmed, wmean, wlo, whi, ws, wr = self.ground(wb, 3)
            if whi - wlo > 3.0 or wmed < 2.0 or self.excluded(wx, wz, 4.0) in ("stair", "stream", "fall", "hall shelf", "fjallskali"):
                continue
            if not self.claims.free(wb, 0.3) or not tmp.free(wb, 0.3):
                continue
            tmp.add(wb, "wall")
            walls.append((wx, wz, a, wmed, wlo))
        if len(walls) < 3:
            return None
        score = slope * 40.0 + rough * 2.0
        return score, (x, z, yaw, mesh, s, b), walls

    def turf_houses(self):
        added, dropped, walls_total = 0, 0, 0
        for i, q in enumerate(self.stilts_cut):
            # (round 1) the Norse kit's turf longhouses and blackhouses, not the old kit's log-walled turf_a/b
            mesh = ("turfhouse_a", "turfhouse_a", "blackhouse_a", "turfhouse_b")[i % 4]
            s = 1.0
            n_walls = 3 + int(hash01(q["_src"], 3) * 3.0)           # 3-5
            best = None
            for rr in np.arange(0.0, TURF_SEARCH + 0.1, 4.0):
                n = 1 if rr < 1e-6 else max(8, int(2 * math.pi * rr / 6.0))
                for k in range(n):
                    a = k / n * 2 * math.pi + hash01(q["_src"], 11) * 2 * math.pi
                    x, z = q["x"] + math.sin(a) * rr, q["z"] + math.cos(a) * rr
                    t = self.turf_try(x, z, mesh, s, n_walls, q["_src"])
                    if t is None and mesh != "blackhouse_a":
                        t = self.turf_try(x, z, "blackhouse_a", 1.0, n_walls, q["_src"])
                    if t is None:
                        continue
                    score = t[0] + 0.06 * rr
                    if best is None or score < best[0]:
                        best = (score,) + t[1:]
                if best is not None and rr >= 16.0:
                    break   # the nearest ring that fits (and the one after it) is near enough: terraces stay by their lane
            if best is None:
                dropped += 1
                continue
            _, (x, z, yaw, m, sc, b), walls = best
            p, pb = self.make_plot(m.split("_")[0], m, x, z, yaw, s=sc, role="house")
            p["from"] = "stilt"
            self.place(p, pb)
            added += 1
            for wx, wz, a, wmed, wlo in walls:
                w, wb = self.make_plot("garth", "garth_a", wx, wz, a, role="wall", h=wmed, sink=0.15 + 0.5 * (wmed - wlo))
                self.place(w, wb)
                walls_total += 1
        self.report["turf_added"] = added
        self.report["turf_dropped"] = dropped
        self.report["turf_garth_walls"] = walls_total

    # --- roles for what was kept ------------------------------------------------------------------------------------
    def tag_kept(self):
        squares = 0
        for q in self.kept:
            k = q.get("kind", "")
            q["settlement"] = SETTLEMENT
            if k == "stilt" and q.get("role") == "boatshed":
                q["role"] = "boatshed"
            elif k in HOUSE_KINDS:
                q["role"] = "house"
            elif k == "shed":
                q["role"] = "boatshed" if float(q["h"]) <= 6.0 else "byre"
            elif k == "square":
                q["role"] = "square"
                lm = min(SQUARES, key=lambda s: math.hypot(q["x"] - s[1], q["z"] - s[2]))
                if math.hypot(q["x"] - lm[1], q["z"] - lm[2]) < 60.0:
                    q["landmark"] = lm[0]
                    squares += 1
            else:
                q["role"] = q.get("role") or "house"
            q["by"] = TOOL
        self.report["squares_tagged"] = squares

    def output(self):
        out = []
        for q in self.kept:
            q = dict(q)
            q.pop("_src", None)
            out.append(q)
        out += self.new
        return out


# ================================================================================================================
# World.json in and out
# ================================================================================================================

def in_vardvik(p):
    return VILLAGE_BOX[0] <= p["x"] <= VILLAGE_BOX[2] and VILLAGE_BOX[1] <= p["z"] <= VILLAGE_BOX[3]


def split_village(world):
    """(source plots, other tools' plots, note). The source is the pre-M3 village kept in vardvikSource."""
    village = world.get("village") or []
    mine = [p for p in village if p.get("settlement") == SETTLEMENT or p.get("by") == TOOL]
    mine_ids = {id(p) for p in mine}
    untagged = [p for p in village if id(p) not in mine_ids and not p.get("settlement") and not p.get("by") and in_vardvik(p)]
    taken = mine_ids | {id(p) for p in untagged}
    others = [p for p in village if id(p) not in taken]
    src = (world.get("vardvikSource") or {}).get("plots")
    if untagged:
        # A fresh (re-)bake: the untagged plots are the village as the terrain bake laid it.
        note = "source: the untagged village plots (first run or a fresh bake)" + (" (replacing vardvikSource)" if src else "")
        return untagged, others, note
    if src:
        return src, others, "source: World.json vardvikSource (a re-run)"
    if mine:
        raise SystemExit(f"{TOOL}: World.json has Varðvík plots by {TOOL} but no vardvikSource to start again from")
    raise SystemExit(f"{TOOL}: no Varðvík plots in World.json")


def counts(plots, key):
    c = {}
    for p in plots:
        c[p.get(key, "?")] = c.get(p.get(key, "?"), 0) + 1
    return dict(sorted(c.items()))


def save_world(path, world):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(world, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def tier2_patch(T, kit):
    """The §6.4.2 ops; the Fjallskáli shelf's 'to' is the median baked ground under its rectangle."""
    xs, zs = np.meshgrid(np.linspace(FJALLSKALI[0] - 34.0, FJALLSKALI[0] + 34.0, 35), np.linspace(FJALLSKALI[1] - 24.0, FJALLSKALI[1] + 24.0, 25))
    to = round(float(np.median(T.baked(xs.ravel(), zs.ravel()))), 2)
    Op = terrain_patch.Op
    return terrain_patch.Patch([
        Op("lower_disc", x=STATUE_PLINTHS[0][0], z=STATUE_PLINTHS[0][1], r=40.0, blend=25.0, to=3.0),
        Op("lower_capsule", x=330.0, z=-2085.0, bx=430.0, bz=-2110.0, r=45.0, blend=30.0, to=70.0),
        Op("flatten_rect", x=FJALLSKALI[0], z=FJALLSKALI[1], hx=34.0, hz=24.0, yaw=0.0, blend=20.0, to=to),
    ])


# ================================================================================================================
# the preview: before | after
# ================================================================================================================

ROLE_COLOURS = {
    "house": (226, 178, 92), "hall": (220, 60, 40), "byre": (150, 110, 70), "boatshed": (70, 120, 170),
    "workshop": (200, 90, 160), "wall": (245, 245, 235), "rack": (120, 200, 120), "hut": (255, 120, 0),
    "cairn": (255, 230, 40), "post": (255, 255, 255), "square": (90, 200, 90), "landmark": (40, 230, 255),
}
KIND_COLOURS = {"stilt": (230, 40, 40), "square": (90, 200, 90)}


def render_preview(path, T, before, after, removed, report, kit, window=(-900.0, 820.0, -3640.0, -1300.0), W=1000):
    from PIL import Image, ImageDraw, ImageFont
    x0, x1, z0, z1 = window
    scale = W / (x1 - x0)
    Hh = int(round((z1 - z0) * scale))
    xs = np.linspace(x0, x1, W)
    zs = np.linspace(z0, z1, Hh)

    def shade(heights):
        gz, gx = np.gradient(heights, (z1 - z0) / Hh, (x1 - x0) / W)
        # NW light, 45 degrees, 1.6x relief.
        lx, lz, ly = -0.5, -0.5, 0.707
        nx, nz, ny = -gx * 1.6, -gz * 1.6, np.ones_like(gx)
        L = np.sqrt(nx * nx + nz * nz + ny * ny)
        sh = np.clip((nx * lx + nz * lz + ny * ly) / L, 0.0, 1.0)
        land = np.clip(heights / 500.0, 0.0, 1.0)
        rgb = np.empty(heights.shape + (3,))
        base = np.stack([0.55 + 0.25 * land, 0.62 + 0.12 * land, 0.45 + 0.25 * land], axis=-1)
        rgb[:] = base * (0.35 + 0.75 * sh)[..., None]
        sea = heights <= 0.0
        depth = np.clip(-heights / 30.0, 0.0, 1.0)[..., None]
        rgb[sea] = (np.array([0.32, 0.50, 0.62]) * (1 - depth) + np.array([0.12, 0.22, 0.36]) * depth)[sea]
        # Contours every 50 m.
        c = np.floor(heights / 50.0)
        edge = (np.abs(np.diff(c, axis=0, prepend=c[:1])) + np.abs(np.diff(c, axis=1, prepend=c[:, :1]))) > 0
        rgb[edge & ~sea] *= 0.75
        return (np.clip(rgb, 0, 1) * 255).astype(np.uint8)

    X, Z = np.meshgrid(xs, zs)
    hb = T.baked(X.ravel(), Z.ravel()).reshape(X.shape)
    ha = T.h(X.ravel(), Z.ravel()).reshape(X.shape) if not T.patch.is_empty() else hb
    left = Image.fromarray(shade(hb))
    right = Image.fromarray(shade(ha))
    try:
        font = ImageFont.load_default(size=15)
        small = ImageFont.load_default(size=12)
    except TypeError:
        font = small = ImageFont.load_default()

    def P(x, z):
        return ((x - x0) * scale, (z - z0) * scale)

    def draw_plot(d, p, colour, width=1):
        b = Box.of_plot(p, kit)
        d.polygon([P(cx, cz) for cx, cz in b.corners()], outline=colour, width=width)
        if p.get("role") in ("hall", "landmark", "hut", "cairn", "post") or p.get("landmark"):
            cx, cz = P(p["x"], p["z"])
            d.ellipse([cx - 3, cz - 3, cx + 3, cz + 3], fill=colour)

    # Each panel draws on its own image, so footprints past the window are clipped by it.
    dl, dr = ImageDraw.Draw(left), ImageDraw.Draw(right)
    for p in before:
        draw_plot(dl, p, KIND_COLOURS.get(p["kind"], (226, 178, 92)))
    for reason, ps in removed.items():
        for p in ps:
            draw_plot(dr, p, (120, 30, 30))
    for p in after:
        draw_plot(dr, p, ROLE_COLOURS.get(p.get("role", ""), (200, 200, 200)), 2 if p.get("by") == TOOL and p.get("mesh") else 1)
    for p in after:
        if p.get("landmark"):
            cx, cz = P(p["x"], p["z"])
            dr.text((cx + 6, cz - 7), p["landmark"].replace("place_", ""), fill=(255, 255, 255), font=small)
    img = Image.new("RGB", (W * 2 + 12, Hh + 70), (24, 24, 28))
    img.paste(left, (0, 70))
    img.paste(right, (W + 12, 70))
    d = ImageDraw.Draw(img)
    d.text((8, 6), f"Vardvik before: {len(before)} plots (stilt red, square green)", fill=(235, 235, 235), font=font)
    d.text((W + 20, 6), f"after: {len(after)} plots  (dark red: removed)", fill=(235, 235, 235), font=font)
    leg = "  ".join(f"{k}" for k in ROLE_COLOURS)
    d.text((W + 20, 26), leg, fill=(200, 200, 200), font=small)
    x = W + 20
    for k, c in ROLE_COLOURS.items():
        w = d.textlength(k, font=small)
        d.rectangle([x, 44, x + w, 50], fill=c)
        x += w + d.textlength("  ", font=small)
    summary = (f"crown -{report.get('klakkr_crown_removed', 0)}  stilts {report.get('stilts_kept', 0)}/{report.get('stilts_before', 0)}"
               f"  turf +{report.get('turf_added', 0)} (dropped {report.get('turf_dropped', 0)})  walls {report.get('walls_total', 0)}"
               f"  tier {2 if not T.patch.is_empty() else 1}")
    d.text((8, 26), summary, fill=(200, 200, 200), font=small)
    d.text((8, 44), f"hillshade NW, contours 50 m, x {x0:.0f}..{x1:.0f} z {z0:.0f}..{z1:.0f}", fill=(160, 160, 160), font=small)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    return path


# ================================================================================================================

def main(argv):
    ap = argparse.ArgumentParser(description="Varðvík's re-theme (IMPL_M3 §6.4)")
    ap.add_argument("--world", default=os.path.join(DATA_WORLD, "World.json"))
    ap.add_argument("--res", type=int, default=8129)
    ap.add_argument("--heightmap", default=None, help="the r16 to read (default Data/World/Heightmap_<res>.r16)")
    ap.add_argument("--tier2", action="store_true", help="write TerrainPatches.json beside the world file and lay out on it")
    ap.add_argument("--dry-run", action="store_true", help="report only; write nothing (but --preview)")
    ap.add_argument("--preview", action="store_true", help="write the before/after PNG")
    ap.add_argument("--preview-out", default=os.path.join(DATA_WORLD, "SettlementsPreview", "place_vardvik.png"))
    ap.add_argument("--clear-ledges", action="store_true", help="also clear the houses on Klakkr's ledges (h >= 115 within 150 m)")
    a = ap.parse_args(argv)

    world_path = os.path.abspath(a.world)
    world = load_json(world_path)
    patch_path = os.path.join(os.path.dirname(world_path), "TerrainPatches.json")
    kit = Kit()
    T = Terrain(world, a.res, a.heightmap)
    tier2 = a.tier2
    if a.tier2:
        T.patch = tier2_patch(T, kit)
    elif os.path.exists(patch_path):
        T.patch = terrain_patch.load(patch_path)
        tier2 = not T.patch.is_empty()
        print(f"{TOOL}: note: {os.path.relpath(patch_path, ROOT)} exists, so the game patches the terrain: laying out on it "
              f"(Tier 2). Delete it to go back to Tier 1.")

    source, others, note = split_village(world)
    print(f"{TOOL}: {len(source)} Varðvík source plots, {len(others)} other plots; {note}; kit {', '.join(kit.sources) or 'built-in'}")
    L = Layout(world, T, kit, tier2, a.clear_ledges)
    after = L.run(source)
    # New kit plots never stand in a lake the game fills (World.json lakes2: the deep basin east of
    # Klakkr is one); the same test validate_places.py applies (places_lib.Terrain.lake_at).
    import places_lib  # noqa: E402  (beside this script)
    wetT = places_lib.Terrain(world, os.path.dirname(os.path.abspath(a.world)), a.res)
    # (round 1) validate_places.py's own footprint test (the kit box, 3x3 samples), and its slope rule
    # for every new kit building but Austrvarða (a 30 m cone on the 23 m plinth top: its box's corners
    # are off the plinth by design) and posts
    plkit = places_lib.Kit()
    drowned, steep = [], []
    for p in after:
        if not p.get("mesh"):
            continue
        b = places_lib.plot_box(p, plkit)
        xs, zs = places_lib.box_samples(b, 3)
        if np.any(wetT.lake_at(xs, zs) > 0.5):
            drowned.append(p)
            continue
        if p.get("role") in ("post", "boatshed", "landmark", "jetty", "boat") or p.get("stilt"):
            continue
        hs = wetT.height(xs, zs)
        if float(hs.max() - hs.min()) / max(2.0 * max(b[4], b[5]), 1.0) > 0.34:
            steep.append(p)
    for bad, why in ((drowned, "in a lake (lakes2)"), (steep, "slope > 0.34 (validate_places)")):
        if bad:
            ids = {id(p) for p in bad}
            after = [p for p in after if id(p) not in ids]
            L.removed.setdefault(why, []).extend(bad)
    R = L.report
    R["walls_total"] = sum(1 for p in after if p.get("role") == "wall")
    R["before"] = len(source)
    R["after"] = len(after)

    print(f"  before: {len(source)} plots {counts(source, 'kind')}")
    print(f"  after:  {len(after)} plots {counts(after, 'kind')}")
    print(f"          roles {counts(after, 'role')}")
    for k, v in R.items():
        if k not in ("before", "after"):
            print(f"  {k}: {v}")
    for reason, ps in L.removed.items():
        print(f"  removed ({reason}): {len(ps)} {counts(ps, 'kind')}")
    lms = sorted({p['landmark'] for p in after if p.get('landmark')})
    print(f"  landmarks: {', '.join(lms)}")
    for n in L.notes:
        print(f"  NOTE {n}")

    if a.preview:
        out = render_preview(os.path.abspath(a.preview_out), T, source, after, L.removed, R, kit)
        print(f"{TOOL}: preview {out}")
    if a.dry_run:
        print(f"{TOOL}: dry run, nothing written")
        return 0

    pristine = [dict(p) for p in source]
    world["vardvikSource"] = {"tool": TOOL, "note": "the pre-M3 Varðvík plots as the terrain bake laid them; vardvik_layout.py re-lays from these",
                              "plots": pristine}
    world["village"] = after + others
    world["vardvik"] = {"tool": TOOL, "tier": 2 if tier2 else 1, "plots": len(after),
                        "landmarks": lms, "clearLedges": bool(a.clear_ledges)}
    if a.tier2:
        with open(patch_path, "w", encoding="utf-8") as f:
            json.dump(T.patch.to_json(tool=TOOL, note="IMPL_M3 §6.4.2: applied in memory by every heightmap reader"), f, indent=1)
            f.write("\n")
        print(f"{TOOL}: wrote {patch_path} ({len(T.patch.ops)} ops)")
    save_world(world_path, world)
    print(f"{TOOL}: wrote {world_path} ({len(after)} Varðvík plots + {len(others)} others). Re-run settlements.py and places.py next.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

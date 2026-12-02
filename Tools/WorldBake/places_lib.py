#!/usr/bin/env python3
"""places_lib.py - shared helpers for settlements.py, places.py and validate_places.py (IMPL_M3 §6.2, §6.3).

One place for the things all three need, so they agree to the centimetre:

  Terrain        Heightmap_<res>.r16 through np.memmap (never copied, never written), bilinear heights,
                 local windows with slope, the masks (PIL, loaded once), the coast distance, and the
                 Tier 2 terrain patch (Data/World/TerrainPatches.json) applied in memory when present
  islands        World.json islands with stable ids (World.json ids after rename_stage.py; before it,
                 Content/UI/Strings/WorldKeys.csv or Tools/WorldBake/rename.json map the old names)
  kit            footprints (kit_stats.json + kit_norse_stats.json, else built-ins matching IMPL_M3 §6.5)
                 and sockets (kit_norse_sockets.json: fire, smoke, door, ridgeH)
  geometry       oriented footprints and their overlap test, the two yaw conventions
  Places.csv     the display-name table (FDragonIds), for name checks

Conventions (World.json's, DragonPlacesCore.h): web metres, x east, z south (UE Y), h up. Heightmap
vertex i sits at x = -S/2 + i * S / (N - 1), row j at z likewise; masks have pixel centres at
-S/2 + (p + 0.5) * S / M.

Two yaws, both radians in files:
  plot yaw    DragonVillage.cpp turns a plot by UE yaw = -deg(yaw) + 90 (the kit's YawOffsetDeg), and every
              kit mesh has its main door on local +X, so a door facing web direction (dx, dz) needs
              yaw = radians(90 - atan2d(dz, dx)).                              -> plot_yaw_for_door
  place yaw   DragonPlacesCore.h: UE YawDeg = -deg(yaw), no kit offset, so facing (dx, dz) is
              yaw = -atan2(dz, dx).                                               -> place_yaw_for_facing
"""

import csv
import importlib
import json
import math
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA_WORLD = os.path.join(ROOT, "Data", "World")
DATA_VILLAGE = os.path.join(ROOT, "Data", "Village")
STRINGS = os.path.join(ROOT, "Content", "UI", "Strings")

Image.MAX_IMAGE_PIXELS = None   # Coast_8192.png is 67 Mpx: ours, not a decompression bomb


# --- small utilities --------------------------------------------------------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj, compact=False):
    """Writes UTF-8 JSON atomically (a temp file then a rename), so a crash never leaves half a World.json."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        if compact:
            # World.json's own style (every WorldBake stage writes it this way): one line, no spaces, ASCII.
            json.dump(obj, f, separators=(",", ":"))
        else:
            json.dump(obj, f, indent=1, ensure_ascii=False)
            f.write("\n")
    os.replace(tmp, path)


def r1(v):
    """Rounds to 0.1 (positions in the files: the heightmap is 5.5 m, decimetres are plenty)."""
    return float(round(float(v), 1))


def r2(v):
    return float(round(float(v), 2))


def r3(v):
    return float(round(float(v), 3))


def smoothstep01(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def angdiff(a, b):
    """Absolute difference of two angles in radians, in [0, pi]."""
    d = (a - b + math.pi) % (2.0 * math.pi) - math.pi
    return abs(d)


def plot_yaw_for_door(dx, dz):
    """World.json plot yaw (radians) that turns a kit mesh's door (+X) toward web direction (dx, dz)."""
    return math.radians(90.0 - math.degrees(math.atan2(dz, dx)))


def door_dir_of_plot_yaw(yaw):
    """Inverse of plot_yaw_for_door: the unit web direction the door faces."""
    t = math.radians(90.0) - yaw
    return math.cos(t), math.sin(t)


def place_yaw_for_facing(dx, dz):
    """Places.json yaw (radians, web convention) for a place facing web direction (dx, dz)."""
    return -math.atan2(dz, dx)


def bearing_of(dx, dz):
    """Compass bearing (radians, 0 north = -z, clockwise, pi/2 east) of a web direction."""
    return math.atan2(dx, -dz) % (2.0 * math.pi)


def wrap_pi(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


# --- the terrain patch (Tier 2) ---------------------------------------------------------------------

def _patch_apply_own(ops, x, z, h):
    """DragonTerrainPatch.h's ops in numpy, used when Tools/WorldBake/terrain_patch.py is absent.
    lower_disc / lower_capsule: h' = min(h, lerp(to, h, s)); flatten_rect: h' = lerp(to, h, s);
    s = smoothstep(0, 1, (d - r) / blend), d the distance outside the shape (0 inside)."""
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    h = np.array(h, dtype=np.float64, copy=True)
    for op in ops:
        kind = op.get("op")
        blend = max(float(op.get("blend", 10.0)), 1e-6)
        to = float(op.get("to", 0.0))
        if kind == "lower_disc":
            d = np.hypot(x - op["x"], z - op["z"]) - float(op["r"])
            s = smoothstep01(d / blend)
            h = np.minimum(h, to + (h - to) * s)
        elif kind == "lower_capsule":
            ax, az, bx, bz = float(op["ax"]), float(op["az"]), float(op["bx"]), float(op["bz"])
            vx, vz = bx - ax, bz - az
            L2 = max(vx * vx + vz * vz, 1e-12)
            t = np.clip(((x - ax) * vx + (z - az) * vz) / L2, 0.0, 1.0)
            d = np.hypot(x - (ax + t * vx), z - (az + t * vz)) - float(op["r"])
            s = smoothstep01(d / blend)
            h = np.minimum(h, to + (h - to) * s)
        elif kind == "flatten_rect":
            a = float(op.get("yaw", 0.0))
            dx, dz = x - op["x"], z - op["z"]
            lx = dx * math.cos(a) - dz * math.sin(a)
            lz = dx * math.sin(a) + dz * math.cos(a)
            ox = np.maximum(np.abs(lx) - float(op["hx"]), 0.0)
            oz = np.maximum(np.abs(lz) - float(op["hz"]), 0.0)
            d = np.hypot(ox, oz)
            s = smoothstep01(d / blend)
            h = to + (h - to) * s
    return h


class TerrainPatch:
    """Data/World/TerrainPatches.json, applied in memory (IMPL_M3 §6.4.2). Empty when the file is absent."""

    def __init__(self, data_dir):
        self.ops = []
        self.impl = None
        path = os.path.join(data_dir, "TerrainPatches.json")
        if not os.path.exists(path):
            return
        self.ops = list(load_json(path).get("ops", []))
        # Prefer P4's twin when it is there and agrees with the header's formulas on a probe; else ours.
        try:
            sys.path.insert(0, HERE)
            tp = importlib.import_module("terrain_patch")
            fn = getattr(tp, "apply", None)
            if callable(fn) and self.ops:
                px = np.array([self.ops[0].get("x", self.ops[0].get("ax", 0.0)) + d for d in (0.0, 10.0, 60.0)])
                pz = np.array([self.ops[0].get("z", self.ops[0].get("az", 0.0))] * 3)
                ph = np.array([50.0, 50.0, 50.0])
                theirs = np.asarray(fn({"version": 1, "ops": self.ops}, px, pz, ph), dtype=np.float64)
                if theirs.shape == ph.shape and np.allclose(theirs, _patch_apply_own(self.ops, px, pz, ph), atol=1e-3):
                    self.impl = lambda x, z, h: np.asarray(fn({"version": 1, "ops": self.ops}, x, z, h), dtype=np.float64)
        except Exception as e:   # noqa: BLE001 (a tool helper: any failure means "use ours")
            print(f"places_lib: terrain_patch.py not used ({e.__class__.__name__}); applying TerrainPatches.json directly")
        finally:
            if sys.path and sys.path[0] == HERE:
                sys.path.pop(0)

    def bounds(self):
        """(x0, z0, x1, z1) every op can touch, or None."""
        if not self.ops:
            return None
        xs, zs = [], []
        for op in self.ops:
            reach = float(op.get("blend", 10.0)) + float(op.get("r", 0.0)) + math.hypot(float(op.get("hx", 0.0)), float(op.get("hz", 0.0)))
            for kx, kz in (("x", "z"), ("ax", "az"), ("bx", "bz")):
                if kx in op:
                    xs += [op[kx] - reach, op[kx] + reach]
                    zs += [op[kz] - reach, op[kz] + reach]
        return min(xs), min(zs), max(xs), max(zs)

    def apply(self, x, z, h):
        if not self.ops:
            return h
        b = self.bounds()
        x = np.asarray(x, dtype=np.float64)
        z = np.asarray(z, dtype=np.float64)
        inside = (x >= b[0]) & (x <= b[2]) & (z >= b[1]) & (z <= b[3])
        if not np.any(inside):
            return h
        out = np.array(h, dtype=np.float64, copy=True)
        fn = self.impl or (lambda xx, zz, hh: _patch_apply_own(self.ops, xx, zz, hh))
        out[inside] = fn(x[inside], z[inside], out[inside])
        return out


# --- the terrain -----------------------------------------------------------------------------------

class Grid:
    """A local window of the heightmap: h[j, i] at x = x0 + i * step, z = z0 + j * step (metres)."""

    def __init__(self, h, x0, z0, step):
        self.h = h
        self.x0 = x0
        self.z0 = z0
        self.step = step
        self._slope = None

    @property
    def shape(self):
        return self.h.shape

    def xs(self):
        return self.x0 + np.arange(self.h.shape[1]) * self.step

    def zs(self):
        return self.z0 + np.arange(self.h.shape[0]) * self.step

    def coords(self):
        """Meshgrid X, Z of every sample."""
        return np.meshgrid(self.xs(), self.zs())

    def slope(self):
        """Gradient magnitude (rise over run), central differences."""
        if self._slope is None:
            gz, gx = np.gradient(self.h.astype(np.float64), self.step)
            self._slope = np.hypot(gx, gz).astype(np.float32)
        return self._slope

    def _frac(self, x, z):
        fi = (np.asarray(x, dtype=np.float64) - self.x0) / self.step
        fj = (np.asarray(z, dtype=np.float64) - self.z0) / self.step
        return fi, fj

    def sample(self, x, z, arr=None):
        """Bilinear sample of h (or arr, same shape) at web (x, z); edges clamp."""
        a = self.h if arr is None else arr
        fi, fj = self._frac(x, z)
        ny, nx = a.shape
        fi = np.clip(fi, 0.0, nx - 1.000001)
        fj = np.clip(fj, 0.0, ny - 1.000001)
        i0 = np.floor(fi).astype(np.int64)
        j0 = np.floor(fj).astype(np.int64)
        ti, tj = fi - i0, fj - j0
        v00 = a[j0, i0]
        v10 = a[j0, i0 + 1]
        v01 = a[j0 + 1, i0]
        v11 = a[j0 + 1, i0 + 1]
        return (v00 * (1 - ti) + v10 * ti) * (1 - tj) + (v01 * (1 - ti) + v11 * ti) * tj

    def contains(self, x, z, margin=0.0):
        fi, fj = self._frac(x, z)
        ny, nx = self.h.shape
        m = margin / self.step
        return (fi >= m) & (fj >= m) & (fi <= nx - 1 - m) & (fj <= ny - 1 - m)

    def index_of(self, x, z):
        fi, fj = self._frac(x, z)
        return int(round(float(fj))), int(round(float(fi)))


class Terrain:
    """The baked world as the tools read it. Nothing here writes a heightmap or keeps a full copy in RAM."""

    def __init__(self, world, data_dir=DATA_WORLD, res=8129):
        self.world = world
        self.data_dir = data_dir
        self.S = float(world["terrainSize"])
        self.N = int(res)
        self.cell = self.S / (self.N - 1)
        hmj = world.get("heightmap", {})
        self.zscale = float(hmj.get("zScalePercent", 400.0))
        self.zero = float(hmj.get("zeroValue", 32768.0))
        path = os.path.join(data_dir, f"Heightmap_{self.N}.r16")
        if not os.path.exists(path):
            raise SystemExit(f"places_lib: {path} is missing (the bake's heightmap; never regenerated here)")
        # np.memmap: pages are read on touch, so a window costs its own rows, not 126 MB.
        self.hm = np.memmap(path, dtype="<u2", mode="r", shape=(self.N, self.N))
        self.patch = TerrainPatch(data_dir)
        self._masks = {}
        self.sea_level = float(world.get("seaLevel", 0.0))

    # heights
    def _metres(self, raw):
        return (raw.astype(np.float32) - self.zero) * np.float32(self.zscale / 100.0 / 128.0)

    def height(self, x, z):
        """Bilinear terrain height (metres) at web (x, z), arrays welcome; the patch applied."""
        x = np.asarray(x, dtype=np.float64)
        z = np.asarray(z, dtype=np.float64)
        fi = np.clip((x + self.S / 2) / self.cell, 0.0, self.N - 1.000001)
        fj = np.clip((z + self.S / 2) / self.cell, 0.0, self.N - 1.000001)
        i0 = np.floor(fi).astype(np.int64)
        j0 = np.floor(fj).astype(np.int64)
        ti, tj = fi - i0, fj - j0
        hm = self.hm
        v00 = self._metres(hm[j0, i0])
        v10 = self._metres(hm[j0, i0 + 1])
        v01 = self._metres(hm[j0 + 1, i0])
        v11 = self._metres(hm[j0 + 1, i0 + 1])
        h = (v00 * (1 - ti) + v10 * ti) * (1 - tj) + (v01 * (1 - ti) + v11 * ti) * tj
        return self.patch.apply(x, z, h)

    def window(self, x0, z0, x1, z1, stride=1):
        """The heightmap vertices inside [x0, x1] x [z0, z1] (snapped outward), every stride-th, as a Grid."""
        i0 = max(0, int(math.floor((x0 + self.S / 2) / self.cell)))
        j0 = max(0, int(math.floor((z0 + self.S / 2) / self.cell)))
        i1 = min(self.N - 1, int(math.ceil((x1 + self.S / 2) / self.cell)))
        j1 = min(self.N - 1, int(math.ceil((z1 + self.S / 2) / self.cell)))
        raw = np.asarray(self.hm[j0:j1 + 1:stride, i0:i1 + 1:stride])
        h = self._metres(raw)
        gx0 = -self.S / 2 + i0 * self.cell
        gz0 = -self.S / 2 + j0 * self.cell
        g = Grid(h, gx0, gz0, self.cell * stride)
        if self.patch.ops:
            X, Z = g.coords()
            g.h = self.patch.apply(X, Z, g.h).astype(np.float32)
        return g

    def window_around(self, x, z, r, stride=1):
        return self.window(x - r, z - r, x + r, z + r, stride)

    # masks
    def mask(self, name):
        """A mask image as a uint8 array (H, W[, C]), loaded once."""
        if name not in self._masks:
            path = os.path.join(self.data_dir, name)
            if not os.path.exists(path):
                self._masks[name] = None
            else:
                self._masks[name] = np.asarray(Image.open(path))
        return self._masks[name]

    def mask_at(self, name, channel, x, z):
        """A mask channel (0..1) at web (x, z), nearest pixel; 0 when the mask is missing."""
        m = self.mask(name)
        x = np.asarray(x, dtype=np.float64)
        z = np.asarray(z, dtype=np.float64)
        if m is None:
            return np.zeros(np.broadcast(x, z).shape, dtype=np.float32)
        M = m.shape[0]
        p = np.clip(np.floor((x + self.S / 2) / self.S * M).astype(np.int64), 0, M - 1)
        q = np.clip(np.floor((z + self.S / 2) / self.S * M).astype(np.int64), 0, M - 1)
        a = m[q, p] if m.ndim == 2 else m[q, p, channel]
        return a.astype(np.float32) / 255.0

    def lake_at(self, x, z):
        """Lake and river water: Masks_4096 A, or a wet cell of World.json "lakes2" (the lakes the game
        actually fills; Masks A's lake boxes can miss a pit lake such as Ketill's at 86 m), 1 cell grown."""
        a = self.mask_at("Masks_4096.png", 3, x, z)
        x = np.asarray(x, dtype=np.float64)
        z = np.asarray(z, dtype=np.float64)
        wet = np.zeros(np.broadcast(x, z).shape, dtype=bool)
        for (i0, j0, w, h, cell, grid) in self._lakes2():
            i = np.rint((x + self.S / 2) / cell).astype(np.int64) - i0
            j = np.rint((z + self.S / 2) / cell).astype(np.int64) - j0
            inside = (i >= 0) & (i < w) & (j >= 0) & (j < h)
            if not np.any(inside):
                continue
            wet |= inside & grid[np.clip(j, 0, h - 1), np.clip(i, 0, w - 1)]
        return np.maximum(a, wet.astype(np.float32))

    def _lakes2(self):
        """World.json lakes2 decoded once: (i0, j0, w, h, cell, wet grid grown by one cell)."""
        if getattr(self, "_lakes2_cache", None) is None:
            out = []
            for L in self.world.get("lakes2", []) or []:
                w, h = int(L["w"]), int(L["h"])
                flat = np.zeros(w * h, dtype=bool)
                pos, wetrun = 0, False
                for n in L["rle"]:
                    if wetrun:
                        flat[pos:pos + n] = True
                    pos += n
                    wetrun = not wetrun
                g = flat.reshape(h, w)
                grown = g.copy()
                grown[1:, :] |= g[:-1, :]
                grown[:-1, :] |= g[1:, :]
                grown[:, 1:] |= g[:, :-1]
                grown[:, :-1] |= g[:, 1:]
                out.append((int(L["i0"]), int(L["j0"]), w, h, float(L["cell"]), grown))
            self._lakes2_cache = out
        return self._lakes2_cache

    def forest_at(self, x, z):
        return self.mask_at("Masks_4096.png", 0, x, z)

    def ice_at(self, x, z):
        return self.mask_at("Masks_4096.png", 2, x, z)

    def coast_dist(self, x, z):
        """Signed metres from the shore, + at sea, clipped to [-24, 103.5] (Coast_8192.png); from the
        heightmap's sign when the image is absent (0 = unknown)."""
        m = self.mask("Coast_8192.png")
        if m is None:
            return np.where(self.height(x, z) < self.sea_level, 1.0, -1.0)
        return self.mask_at("Coast_8192.png", 0, x, z) * 255.0 / 2.0 - 24.0


# --- islands and names ------------------------------------------------------------------------------

def read_csv_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def places_csv(path=None):
    """Content/UI/Strings/Places.csv (or path) as {id: row}."""
    return {r["id"]: r for r in read_csv_rows(path or os.path.join(STRINGS, "Places.csv")) if r.get("id")}


def rename_table():
    path = os.path.join(HERE, "rename.json")
    return load_json(path) if os.path.exists(path) else None


def island_name_map():
    """Every name an island has had -> its stable id (rename.json 'was' lists, then WorldKeys.csv)."""
    out = {}
    for r in read_csv_rows(os.path.join(STRINGS, "WorldKeys.csv")):
        k, v = r.get("world_key"), r.get("id")
        if k and v:
            out[k] = v
    rt = rename_table()
    if rt:
        for isl in rt.get("islands", []):
            out[isl["id"]] = isl["id"]
            for w in isl.get("was", []):
                out[w] = isl["id"]
    return out


def islands(world):
    """World.json islands as [{'id', 'x', 'z', 'r', 'name'}], ids whether or not rename_stage.py has run."""
    names = island_name_map()
    out = []
    for isl in world.get("islands", []):
        nm = isl.get("name", "")
        iid = isl.get("id") or (nm if nm.startswith("isle_") else names.get(nm, ""))
        if not iid:
            iid = "isle_" + "".join(c.lower() if c.isalnum() else "_" for c in nm).strip("_")
            print(f"places_lib: island '{nm}' has no id in rename.json/WorldKeys.csv; using {iid}")
        out.append({"id": iid, "x": float(isl["x"]), "z": float(isl["z"]), "r": float(isl["r"]), "name": nm})
    return out


def nearest_island(isles, x, z):
    """UDragonWorldSubsystem::NearestIsland's rule: the smallest distance to the island's rough edge
    (centre distance minus radius), so standing on a big island beats being near a small one's centre."""
    best, bd = None, float("inf")
    for isl in isles:
        d = math.hypot(x - isl["x"], z - isl["z"]) - isl["r"]
        if d < bd:
            best, bd = isl, d
    return best


def island_by_id(isles, iid):
    for isl in isles:
        if isl["id"] == iid:
            return isl
    return None


# --- the kit ---------------------------------------------------------------------------------------

# IMPL_M3 §6.5 sizes, used until P3's kit_norse_stats.json exists: half-extents along local X (the door
# axis) and Y, and the height (m). Stats files override them mesh by mesh.
BUILTIN_FOOTPRINTS = {
    "cairn_a": (1.6, 1.6, 2.5),
    "cairn_b": (2.6, 2.6, 5.2),
    "blackhouse_a": (3.6, 6.2, 3.4),
    "blackhouse_b": (3.6, 9.6, 3.4),
    "bothy_a": (2.2, 2.6, 2.6),
    "bothy_b": (3.2, 2.6, 2.6),
    "ropewalk_a": (2.6, 30.5, 3.2),
    "netrack_a": (1.0, 3.2, 2.4),
    "netrack_b": (1.2, 3.6, 2.8),
    "mew_a": (2.2, 2.2, 3.0),
    "mew_b": (12.4, 8.4, 12.0),
    "slingframe_a": (3.0, 2.4, 4.5),
    "stickhall_a": (7.0, 15.4, 7.0),
    "naust_a": (5.0, 2.8, 3.0),
    "naust_b": (6.0, 3.6, 3.4),
    "austrvarda_a": (12.5, 12.5, 41.5),
    "garth_a": (0.6, 4.1, 1.3),
    "garth_b": (0.6, 4.1, 1.5),
    "deedpost_a": (0.4, 0.4, 2.2),
}

# Ridge heights per kind (IMPL_M3 §6.8), for roof perches when no socket says otherwise.
RIDGE_BY_KIND = {"turfhouse": 4.3, "cottage": 4.8, "turf": 3.6, "longhouse": 5.5, "hallhouse": 6.5, "tall": 7.5, "stilt": 9.5,
                 "shed": 3.2, "blackhouse": 3.4, "bothy": 2.6, "stickhall": 7.0, "naust": 3.0}


class Kit:
    """Footprints and sockets of every kit mesh (old village kit + the Norse kit).

    A footprint is the mesh's bounds in UE local axes: X = the door axis, Y = -Blender Y (the glTF round
    trip keeps the model's look from above, which flips the handedness), so a mesh whose bounds are not
    centred on its origin (a porch, a byre on one end) gets an offset box, not an inflated one."""

    def __init__(self):
        # mesh -> (minx, maxx, miny, maxy, height), UE local metres
        self.box = {m: (-hx, hx, -hy, hy, ht) for m, (hx, hy, ht) in BUILTIN_FOOTPRINTS.items()}
        self.sources = {}
        self.sockets = {}
        for name in ("kit_stats.json", "kit_norse_stats.json"):
            path = os.path.join(DATA_VILLAGE, name)
            if not os.path.exists(path):
                continue
            for mesh, st in load_json(path).items():
                if not isinstance(st, dict) or "min" not in st or "max" not in st:
                    continue
                mn, mx = st["min"], st["max"]
                self.box[mesh] = (float(mn[0]), float(mx[0]), -float(mx[1]), -float(mn[1]), float(mx[2]))
                self.sources[mesh] = name
        sp = os.path.join(DATA_VILLAGE, "kit_norse_sockets.json")
        if os.path.exists(sp):
            self.sockets = {k: v for k, v in load_json(sp).items() if isinstance(v, dict)}

    def _bounds(self, mesh, kind=None):
        if mesh and mesh in self.box:
            return self.box[mesh]
        if kind and f"{kind}_a" in self.box:
            return self.box[f"{kind}_a"]
        return (-4.0, 4.0, -4.0, 4.0, 4.0)

    def footprint(self, mesh, kind=None):
        """(hx, hy, height): the half-extents of a mesh's footprint and its height."""
        b = self._bounds(mesh, kind)
        return ((b[1] - b[0]) / 2.0, (b[3] - b[2]) / 2.0, b[4])

    def local_box(self, mesh, kind=None):
        """(ox, oy, hx, hy): the footprint's centre in UE local axes and its half-extents."""
        b = self._bounds(mesh, kind)
        return ((b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0, (b[1] - b[0]) / 2.0, (b[3] - b[2]) / 2.0)

    def door_local(self, mesh, kind=None):
        """The main door in UE local metres: the 'door' socket, else the middle of the +X face."""
        d = self.sockets.get(mesh, {}).get("door")
        if isinstance(d, (list, tuple)) and len(d) == 3:
            return float(d[0]), -float(d[1])
        b = self._bounds(mesh, kind)
        return b[1], 0.0

    def fire_h(self, mesh, default):
        """The fire socket's height above the ground (m) or default (-1 means no fire)."""
        f = self.sockets.get(mesh, {}).get("fire")
        if isinstance(f, (list, tuple)) and len(f) == 3:
            return float(f[2])
        return default

    def ridge_h(self, mesh, kind):
        s = self.sockets.get(mesh, {})
        if isinstance(s.get("ridgeH"), (int, float)):
            return float(s["ridgeH"])
        if mesh in self.box:
            return self.box[mesh][4]
        return RIDGE_BY_KIND.get(kind, 4.0)


def plot_mesh(plot):
    """The mesh a plot shows: its explicit 'mesh', else '<kind>_a' (DragonVillage picks a variant by index)."""
    m = plot.get("mesh")
    if m:
        return m
    return f"{plot.get('kind', '')}_a"


# --- oriented footprints ------------------------------------------------------------------------------

def oriented_box(kit, mesh, kind, x, z, ux, uz, scale=1.0, inflate=0.0):
    """The footprint of mesh placed at (x, z) with its door toward (ux, uz): (cx, cz, ux, uz, hx, hy), the
    centre shifted by the mesh's own offset (local +Y is the door axis turned a quarter clockwise on the
    map, (-uz, ux), as UE turns local X into local Y)."""
    ox, oy, hx, hy = kit.local_box(mesh, kind)
    vx, vz = -uz, ux
    cx = x + (ox * ux + oy * vx) * scale
    cz = z + (ox * uz + oy * vz) * scale
    return (cx, cz, ux, uz, hx * scale + inflate, hy * scale + inflate)


def plot_box(plot, kit, inflate=0.0):
    """A plot's footprint as (cx, cz, ux, uz, hx, hy): centre, the unit door axis, half-extents (scaled)."""
    ux, uz = door_dir_of_plot_yaw(float(plot.get("yaw", 0.0)))
    return oriented_box(kit, plot_mesh(plot), plot.get("kind"), float(plot["x"]), float(plot["z"]), ux, uz,
                        float(plot.get("s", 1.0)), inflate)


def box_corners(b):
    cx, cz, ux, uz, hx, hy = b
    vx, vz = -uz, ux
    return [(cx + sx * hx * ux + sy * hy * vx, cz + sx * hx * uz + sy * hy * vz) for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1))]


def box_samples(b, n=3):
    """n x n points spread over a footprint (corners and centre included)."""
    cx, cz, ux, uz, hx, hy = b
    vx, vz = -uz, ux
    t = np.linspace(-1.0, 1.0, n)
    A, B = np.meshgrid(t, t)
    xs = cx + A * hx * ux + B * hy * vx
    zs = cz + A * hx * uz + B * hy * vz
    return xs.ravel(), zs.ravel()


def boxes_overlap(a, b):
    """Separating-axis test on two oriented rectangles (touching edges do not overlap)."""
    ca, cb = box_corners(a), box_corners(b)
    for (ux, uz) in ((a[2], a[3]), (-a[3], a[2]), (b[2], b[3]), (-b[3], b[2])):
        pa = [x * ux + z * uz for x, z in ca]
        pb = [x * ux + z * uz for x, z in cb]
        if max(pa) <= min(pb) or max(pb) <= min(pa):
            return False
    return True


def box_radius(b):
    return math.hypot(b[4], b[5])


class BoxIndex:
    """Footprints on a coarse hash, for 'does this overlap anything placed?' in O(nearby)."""

    def __init__(self, cell=40.0):
        self.cell = cell
        self.buckets = {}
        self.items = []

    def _keys(self, b):
        r = box_radius(b)
        x0, x1 = int(math.floor((b[0] - r) / self.cell)), int(math.floor((b[0] + r) / self.cell))
        z0, z1 = int(math.floor((b[1] - r) / self.cell)), int(math.floor((b[1] + r) / self.cell))
        return [(i, j) for i in range(x0, x1 + 1) for j in range(z0, z1 + 1)]

    def add(self, b, tag=None):
        k = len(self.items)
        self.items.append((b, tag))
        for key in self._keys(b):
            self.buckets.setdefault(key, []).append(k)
        return k

    def hits(self, b):
        seen = set()
        out = []
        for key in self._keys(b):
            for k in self.buckets.get(key, ()):
                if k in seen:
                    continue
                seen.add(k)
                if boxes_overlap(b, self.items[k][0]):
                    out.append(k)
        return out


# --- Hunt.json (the M2 hunt's ground stays exactly as it is) ------------------------------------------

def hunt_keepouts(data_dir=DATA_WORLD):
    """([(x, z, r)] camp discs of 600 m, [[(x, z), ...]] road polylines) from Hunt.json (UE metres = web x, z)."""
    path = os.path.join(data_dir, "Hunt.json")
    if not os.path.exists(path):
        return [], [], []
    h = load_json(path)
    camps = [(float(c["centre"][0]), float(c["centre"][1]), 600.0) for c in h.get("camps", [])]
    roads = [[(float(p[0]), float(p[1])) for p in r.get("points", [])] for r in h.get("roads", [])]
    return camps, roads, h.get("camps", [])


def dist_to_polyline(x, z, pts):
    """Distance from (x, z) (arrays welcome) to a polyline."""
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    best = np.full(np.broadcast(x, z).shape, np.inf)
    for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
        vx, vz = bx - ax, bz - az
        L2 = max(vx * vx + vz * vz, 1e-12)
        t = np.clip(((x - ax) * vx + (z - az) * vz) / L2, 0.0, 1.0)
        best = np.minimum(best, np.hypot(x - (ax + t * vx), z - (az + t * vz)))
    return best


def in_hunt_keepout(x, z, camps, roads, road_clear=25.0):
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    bad = np.zeros(np.broadcast(x, z).shape, dtype=bool)
    for cx, cz, r in camps:
        bad |= np.hypot(x - cx, z - cz) < r
    for pts in roads:
        if len(pts) >= 2:
            bad |= dist_to_polyline(x, z, pts) < road_clear
    return bad


# --- sight lines ------------------------------------------------------------------------------------

COMPASS8 = [(math.sin(a), -math.cos(a)) for a in (k * math.pi / 4.0 for k in range(8))]   # n, ne, e, ... (web dx, dz)


def seen_from_sea(T, x, z, top_h, reach=4000.0, step=11.0, eye=2.0, dirs=COMPASS8):
    """True when a boat (eye metres above the sea) somewhere along one of the compass rays from (x, z)
    can see a point top_h metres up there: the coarse LOS test of IMPL_M3 §6.2 (the cairn's rule).
    Walking out from the top, the sight line to a sea sample is clear when its elevation angle is at
    least the steepest terrain angle met before it."""
    n = int(reach / step)
    d = (np.arange(1, n + 1) * step).astype(np.float64)
    for dx, dz in dirs:
        hs = T.height(x + dx * d, z + dz * d)
        ang_terrain = (hs - top_h) / d
        blocker = np.maximum.accumulate(ang_terrain)
        sea = hs < T.sea_level
        ang_boat = (T.sea_level + eye - top_h) / d
        # the boat at sample k sees the top if nothing before k rises above the line (k itself is water)
        prev = np.concatenate(([-np.inf], blocker[:-1]))
        if np.any(sea & (ang_boat >= prev)):
            return True
    return False


def visible_cells(T, x, z, eye_h, rays=16, steps=64, reach=8000.0):
    """How many of rays x steps samples on a radial fan are visible from eye_h at (x, z) (horizon test),
    split into (sea, land): the viewpoint score of IMPL_M3 §6.3."""
    d = np.linspace(reach / steps, reach, steps)
    sea = land = 0
    for k in range(rays):
        a = 2.0 * math.pi * k / rays
        dx, dz = math.sin(a), -math.cos(a)
        hs = np.maximum(T.height(x + dx * d, z + dz * d), T.sea_level)
        ang = (hs - eye_h) / d
        prev = np.concatenate(([-np.inf], np.maximum.accumulate(ang)[:-1]))
        vis = ang >= prev
        is_sea = hs <= T.sea_level + 1e-6
        sea += int(np.count_nonzero(vis & is_sea))
        land += int(np.count_nonzero(vis & ~is_sea))
    return sea, land


# --- previews -------------------------------------------------------------------------------------

def hillshade(h, step, alt_deg=45.0, exaggerate=1.5):
    """0..1 hillshade of a height array, lit from the north-west (north is -z, up on the previews)."""
    gz, gx = np.gradient(h.astype(np.float64) * exaggerate, step)
    alt = math.radians(alt_deg)
    lx, lz = -0.70710678, -0.70710678      # toward the light: west (-x) and north (-z)
    nx, nz, ny = -gx, -gz, np.ones_like(gx)
    n = np.sqrt(nx * nx + nz * nz + ny * ny)
    ly = math.tan(alt)
    ln = math.sqrt(lx * lx + lz * lz + ly * ly)
    return np.clip((nx * lx + nz * lz + ny * ly) / (n * ln), 0.0, 1.0)


def terrain_rgb(h, step):
    """A readable top-down base: sea blue by depth, land green-brown by height, hillshaded."""
    hs = hillshade(h, step)
    land = h > 0
    rgb = np.zeros(h.shape + (3,), dtype=np.float32)
    t = np.clip(h / 400.0, 0, 1)[..., None]
    lo = np.array([0.42, 0.52, 0.30], np.float32)
    hi = np.array([0.72, 0.66, 0.55], np.float32)
    landc = lo * (1 - t) + hi * t
    d = np.clip(-h / 60.0, 0, 1)[..., None]
    seac = np.array([0.55, 0.70, 0.78], np.float32) * (1 - d) + np.array([0.18, 0.30, 0.45], np.float32) * d
    rgb[:] = np.where(land[..., None], landc * (0.45 + 0.75 * hs[..., None]), seac)
    return np.clip(rgb, 0, 1)

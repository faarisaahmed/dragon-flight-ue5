#!/usr/bin/env python3
"""terrain_patch.py - the Python twin of Source/DragonFlight/Public/Core/DragonTerrainPatch.h (IMPL_M3 §6.4.2).

Tier 2's terrain edits around Varðvík are a few analytic ops applied IN MEMORY wherever a heightmap is
read (the builder's landscape import, the game's CPU height, these tools), so no heightmap is ever
regenerated or duplicated on disk. Data/World/TerrainPatches.json (written by vardvik_layout.py --tier2):

    { "version": 1,
      "ops": [ { "op": "lower_disc",    "x": -205, "z": -1480, "r": 40, "blend": 25, "to": 3.0 },
               { "op": "lower_capsule", "ax": 330, "az": -2085, "bx": 430, "bz": -2110, "r": 45, "blend": 30, "to": 70.0 },
               { "op": "flatten_rect",  "x": -320, "z": -2790, "hx": 34, "hz": 24, "yaw": 0.0, "blend": 20, "to": 190.0 } ] }

    lower_disc / lower_capsule   h' = min(h, lerp(to, h, s)), s = smoothstep(0, 1, (d - r) / blend)   never raises
    flatten_rect                 h' = lerp(to, h, s), d = the distance outside the yawed rectangle      raises or lowers

Coordinates are World.json's (web x, z metres; h metres); ops apply in order. Every formula here is written
in the same operation order as DragonTerrainPatch.cpp, so the two agree to 1e-6 (Tests/Core/test_terrain_patch.cpp
checks them on the cases --cases writes).

As a module:
    p = terrain_patch.load(path)                    # a Patch (empty when the file is absent)
    terrain_patch.apply(p, x, z, h)                 # scalars or numpy arrays; p may also be the JSON dict
    terrain_patch.apply_to_r16(p, samples, S, zs)   # an N x N uint16 array, patched in place (bounds only)

As a tool:
    python3 Tools/WorldBake/terrain_patch.py --cases      write Data/World/terrain_patch_cases.json
    python3 Tools/WorldBake/terrain_patch.py [--check]    summarise Data/World/TerrainPatches.json
"""

import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA_WORLD = os.path.join(ROOT, "Data", "World")
PATCH_FILE = os.path.join(DATA_WORLD, "TerrainPatches.json")
CASES_FILE = os.path.join(DATA_WORLD, "terrain_patch_cases.json")

KINDS = ("lower_disc", "lower_capsule", "flatten_rect")


class PatchError(ValueError):
    """A malformed TerrainPatches.json (the message names the op, as the C++ reader's does)."""


class Op:
    __slots__ = ("kind", "x", "z", "bx", "bz", "r", "hx", "hz", "yaw", "blend", "to")

    def __init__(self, kind, x=0.0, z=0.0, bx=0.0, bz=0.0, r=0.0, hx=0.0, hz=0.0, yaw=0.0, blend=10.0, to=0.0):
        self.kind, self.x, self.z, self.bx, self.bz = kind, float(x), float(z), float(bx), float(bz)
        self.r, self.hx, self.hz, self.yaw, self.blend, self.to = float(r), float(hx), float(hz), float(yaw), float(blend), float(to)

    def reach(self):
        """How far past its shape the op still changes anything (m)."""
        return self.blend if self.blend > 0.0 else 0.0

    def bounds(self):
        """(min x, min z, max x, max z) of everything the op can touch."""
        e = self.reach()
        if self.kind == "lower_disc":
            return (self.x - self.r - e, self.z - self.r - e, self.x + self.r + e, self.z + self.r + e)
        if self.kind == "lower_capsule":
            return (min(self.x, self.bx) - self.r - e, min(self.z, self.bz) - self.r - e,
                    max(self.x, self.bx) + self.r + e, max(self.z, self.bz) + self.r + e)
        c, s = abs(math.cos(self.yaw)), abs(math.sin(self.yaw))
        ex, ez = c * self.hx + s * self.hz + e, s * self.hx + c * self.hz + e
        return (self.x - ex, self.z - ez, self.x + ex, self.z + ez)

    def to_json(self):
        r = lambda v: round(v, 3)   # noqa: E731 (positions to the millimetre keep the file diffable)
        if self.kind == "lower_disc":
            return {"op": self.kind, "x": r(self.x), "z": r(self.z), "r": r(self.r), "blend": r(self.blend), "to": r(self.to)}
        if self.kind == "lower_capsule":
            return {"op": self.kind, "ax": r(self.x), "az": r(self.z), "bx": r(self.bx), "bz": r(self.bz),
                    "r": r(self.r), "blend": r(self.blend), "to": r(self.to)}
        return {"op": self.kind, "x": r(self.x), "z": r(self.z), "hx": r(self.hx), "hz": r(self.hz),
                "yaw": round(self.yaw, 6), "blend": r(self.blend), "to": r(self.to)}


class Patch:
    def __init__(self, ops=None):
        self.ops = list(ops or [])

    def is_empty(self):
        return not self.ops

    def bounds(self):
        """The union of the ops' boxes, or None for an empty patch (DragonTerrainPatch::Patch::Min/Max)."""
        if not self.ops:
            return None
        bs = [o.bounds() for o in self.ops]
        return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))

    def to_json(self, **extra):
        out = {"version": 1}
        out.update(extra)
        out["ops"] = [o.to_json() for o in self.ops]
        return out


# --- reading (mirrors FromJson) --------------------------------------------------------------------------

def _num(o, key, i, default=None):
    if key not in o:
        if default is None:
            raise PatchError(f"ops[{i}]: '{key}' must be a number")
        return float(default)
    v = o[key]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        raise PatchError(f"ops[{i}]: '{key}' must be a number")
    return float(v)


def from_json(j):
    """A Patch from the parsed JSON (dict); raises PatchError with the C++ reader's wording."""
    if not isinstance(j, dict):
        raise PatchError("terrain patch: the root must be an object")
    ops = j.get("ops")
    if ops is None:
        return Patch()
    if not isinstance(ops, list):
        raise PatchError("terrain patch: 'ops' must be an array")
    out = []
    for i, o in enumerate(ops):
        if not isinstance(o, dict):
            raise PatchError(f"ops[{i}]: must be an object")
        kind = o.get("op") if isinstance(o.get("op"), str) else ""
        blend = _num(o, "blend", i, 10.0)
        to = _num(o, "to", i)
        if kind == "lower_disc":
            op = Op(kind, x=_num(o, "x", i), z=_num(o, "z", i), r=_num(o, "r", i), blend=blend, to=to)
        elif kind == "lower_capsule":
            op = Op(kind, x=_num(o, "ax", i), z=_num(o, "az", i), bx=_num(o, "bx", i), bz=_num(o, "bz", i),
                    r=_num(o, "r", i), blend=blend, to=to)
        elif kind == "flatten_rect":
            op = Op(kind, x=_num(o, "x", i), z=_num(o, "z", i), hx=_num(o, "hx", i), hz=_num(o, "hz", i),
                    yaw=_num(o, "yaw", i, 0.0), blend=blend, to=to)
        else:
            raise PatchError(f"ops[{i}]: " + ("'op' is missing" if not kind else "unknown 'op' (lower_disc | lower_capsule | flatten_rect)"))
        if op.r < 0.0 or op.hx < 0.0 or op.hz < 0.0:
            raise PatchError(f"ops[{i}]: sizes must not be negative")
        if op.blend < 0.0:
            raise PatchError(f"ops[{i}]: 'blend' must not be negative")
        out.append(op)
    return Patch(out)


def load(path=PATCH_FILE):
    """The patch in path, or an empty Patch when the file does not exist."""
    if not path or not os.path.exists(path):
        return Patch()
    with open(path, encoding="utf-8") as f:
        return from_json(json.load(f))


def _as_patch(p):
    if isinstance(p, Patch):
        return p
    if isinstance(p, dict):
        return from_json(p)
    if p is None:
        return Patch()
    raise TypeError("terrain_patch: expected a Patch or the TerrainPatches.json dict")


# --- the ops (mirrors PatchApplyOp) -------------------------------------------------------------------------

def _weight(d, blend):
    """smoothstep(0, 1, d / blend) on d >= 0; a zero blend is a hard edge."""
    if not blend > 0.0:
        return np.where(d > 0.0, 1.0, 0.0)
    t = np.clip(d / blend, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _apply_op(o, x, z, h):
    reach = o.reach()
    if o.kind in ("lower_disc", "lower_capsule"):
        if o.kind == "lower_disc":
            dx, dz = x - o.x, z - o.z
            d = np.sqrt(dx * dx + dz * dz) - o.r
        else:
            vx, vz = o.bx - o.x, o.bz - o.z
            l2 = vx * vx + vz * vz
            if l2 > 1e-12:
                t = np.clip(((x - o.x) * vx + (z - o.z) * vz) / l2, 0.0, 1.0)
            else:
                t = np.zeros_like(x)
            ex, ez = x - (o.x + t * vx), z - (o.z + t * vz)
            d = np.sqrt(ex * ex + ez * ez) - o.r
        untouched = (d >= reach) & ((reach > 0.0) | (d > 0.0))
        s = _weight(np.where(d < 0.0, 0.0, d), o.blend)
        low = o.to + (h - o.to) * s
        new = np.where(low < h, low, h)
        return np.where(untouched | (h <= o.to), h, new)
    dx, dz = x - o.x, z - o.z
    c, s_ = math.cos(o.yaw), math.sin(o.yaw)
    lx = c * dx - s_ * dz
    lz = s_ * dx + c * dz
    ox, oz = np.abs(lx) - o.hx, np.abs(lz) - o.hz
    ex, ez = np.where(ox > 0.0, ox, 0.0), np.where(oz > 0.0, oz, 0.0)
    d = np.sqrt(ex * ex + ez * ez)
    untouched = (d >= reach) & ((reach > 0.0) | (d > 0.0))
    w = _weight(d, o.blend)
    return np.where(untouched, h, o.to + (h - o.to) * w)


def apply(patch, x, z, h):
    """The patched height(s) at web (x, z) given the baked height(s) h. Scalars in, a float out; arrays in, an array out."""
    p = _as_patch(patch)
    scalar = np.ndim(x) == 0 and np.ndim(z) == 0 and np.ndim(h) == 0
    xa = np.asarray(x, dtype=np.float64)
    za = np.asarray(z, dtype=np.float64)
    ha = np.array(h, dtype=np.float64, copy=True)
    xa, za, ha = np.broadcast_arrays(xa, za, ha)
    ha = np.array(ha, dtype=np.float64, copy=True)
    for o in p.ops:
        ha = _apply_op(o, xa, za, ha)
    return float(ha) if scalar else ha


def apply_to_r16(patch, samples, world_size_m, zscale_percent):
    """Patches an N x N uint16 heightmap in place (metres = (v - 32768) / 128 * zs / 100; vertex i at
    x = -S/2 + i * S / (N - 1)). Only the rows and columns inside the patch's bounds are visited, untouched
    samples keep their value exactly, changed ones round half up. Returns the number of samples whose value changed.
    A read-only np.memmap cannot be patched: pass a writable copy of the window you need."""
    p = _as_patch(patch)
    b = p.bounds()
    if b is None:
        return 0
    n = samples.shape[0]
    if samples.ndim != 2 or samples.shape[1] != n or n < 2:
        raise ValueError("apply_to_r16: samples must be N x N")
    half = world_size_m * 0.5
    step = world_size_m / float(n - 1)
    scale = zscale_percent / 100.0
    i0 = max(0, int(math.floor((b[0] + half) / step)))
    i1 = min(n - 1, int(math.ceil((b[2] + half) / step)))
    j0 = max(0, int(math.floor((b[1] + half) / step)))
    j1 = min(n - 1, int(math.ceil((b[3] + half) / step)))
    if i0 > i1 or j0 > j1:
        return 0
    xs = -half + np.arange(i0, i1 + 1, dtype=np.float64) * step
    zs = -half + np.arange(j0, j1 + 1, dtype=np.float64) * step
    X, Z = np.meshgrid(xs, zs)
    win = samples[j0:j1 + 1, i0:i1 + 1]
    m = (win.astype(np.float64) - 32768.0) / 128.0 * scale
    m2 = apply(p, X, Z, m)
    changed = m2 != m
    q = np.floor(m2 / scale * 128.0 + 32768.0 + 0.5)
    q = np.clip(q, 0.0, 65535.0).astype(np.uint16)
    moved = changed & (q != win)
    win[moved] = q[moved]
    return int(np.count_nonzero(moved))


# --- the cases file for Tests/Core/test_terrain_patch.cpp ------------------------------------------------------

def standard_patch():
    """The §6.4.2 ops as vardvik_layout.py --tier2 writes them (the rect's 'to' as an example median)."""
    return Patch([
        Op("lower_disc", x=-205, z=-1480, r=40, blend=25, to=3.0),
        Op("lower_capsule", x=330, z=-2085, bx=430, bz=-2110, r=45, blend=30, to=70.0),
        Op("flatten_rect", x=-320, z=-2790, hx=34, hz=24, yaw=0.0, blend=20, to=190.0),
    ])


def _case_points():
    """40 points: inside, in the blend and outside each op, the overlaps, and a yawed rectangle's corners."""
    pts = []
    # lower_disc at (-205, -1480) r 40 blend 25: centre, inside, the edge, the blend, the reach, beyond.
    for d, a, h in ((0, 0, 18.3), (20, 1.0, 17.5), (40, 2.0, 16.0), (45, 0.5, 14.0), (52.5, 3.0, 12.0),
                    (60, 4.0, 9.0), (64.9, 5.0, 8.0), (65, 1.5, 7.5), (90, 2.5, 6.0), (30, 4.4, 2.0)):
        pts.append((-205 + d * math.cos(a), -1480 + d * math.sin(a), h))
    # lower_capsule (330, -2085) -> (430, -2110) r 45 blend 30 to 70: along it, beside it, past its ends.
    for t, off, h in ((0.0, 0, 95.0), (0.5, 0, 97.0), (1.0, 0, 110.0), (0.5, 30, 101.0), (0.5, 50, 99.0),
                      (0.5, 60, 96.0), (0.5, 74.9, 90.0), (0.5, 80, 85.0), (-0.3, 10, 120.0), (1.4, -20, 140.0),
                      (0.2, -55, 65.0)):
        ax, az, bx, bz = 330, -2085, 430, -2110
        vx, vz = bx - ax, bz - az
        L = math.hypot(vx, vz)
        nx, nz = -vz / L, vx / L
        pts.append((ax + vx * t + nx * off, az + vz * t + nz * off, h))
    # flatten_rect (-320, -2790) hx 34 hz 24 blend 20 to 190: raises and lowers, corners, the blend, beyond.
    for lx, lz, h in ((0, 0, 189.0), (30, 20, 180.0), (-33, -23, 201.0), (40, 0, 175.0), (0, 34, 210.0),
                      (44, 34, 170.0), (-54, 0, 230.0), (0, -45, 160.0), (34, 24, 190.5), (60, 50, 150.0)):
        pts.append((-320 + lx, -2790 + lz, h))
    # Far from everything (bit-identical) and on the patch's box edge.
    pts += [(0.0, 0.0, 42.0), (-1000.0, -5000.0, 300.0), (500.0, -2110.0, 88.0), (-125.0, -1480.0, 20.0),
            (-205.0, -1395.0, 1.0), (-266.0, -2790.0, 150.0), (380.0, -2097.5, 60.0), (-354.0, -2814.0, 120.0),
            (-306.0, -2766.0, 250.0)]
    assert len(pts) == 40, len(pts)
    return pts


def _yawed_patch():
    """A small world's patch for the r16 case: one of each op, the rectangle turned 0.4 rad."""
    return Patch([
        Op("lower_disc", x=-120, z=60, r=50, blend=40, to=-5.0),
        Op("lower_capsule", x=40, z=-150, bx=180, bz=-60, r=25, blend=35, to=12.5),
        Op("flatten_rect", x=90, z=130, hx=60, hz=25, yaw=0.4, blend=30, to=31.0),
    ])


def _r16_grid(n):
    """A deterministic hilly N x N uint16 grid (both test sides build it the same way: an integer formula)."""
    j, i = np.meshgrid(np.arange(n, dtype=np.int64), np.arange(n, dtype=np.int64), indexing="ij")
    v = 32768 + ((i * 523 + j * 311 + i * j * 7) % 9000) + i * 40 + j * 25
    return v.astype(np.uint16)


def write_cases(path=CASES_FILE):
    p = standard_patch()
    cases = []
    for x, z, h in _case_points():
        cases.append({"x": x, "z": z, "h": h, "expected": apply(p, x, z, h)})
    n, size, zs = 41, 800.0, 400.0
    grid = _r16_grid(n)
    before = grid.copy()
    yp = _yawed_patch()
    changed = apply_to_r16(yp, grid, size, zs)
    out = {
        "version": 1,
        "tool": "terrain_patch.py --cases",
        "note": "Tests/Core/test_terrain_patch.cpp: Apply(patch, x, z, h) == expected within 1e-6; ApplyToR16 on the "
                "r16 grid (v[j][i] = 32768 + ((i*523 + j*311 + i*j*7) % 9000) + i*40 + j*25) == after within 1 count.",
        "patch": p.to_json(),
        "cases": cases,
        "r16": {"n": n, "size": size, "zScalePercent": zs, "patch": yp.to_json(), "changed": changed,
                "after": [int(v) for v in grid.ravel()]},
    }
    # The grid formula must stay what the C++ side rebuilds.
    assert int(before[3, 5]) == 32768 + ((5 * 523 + 3 * 311 + 5 * 3 * 7) % 9000) + 5 * 40 + 3 * 25
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    moved = sum(1 for c in cases if c["expected"] != c["h"])
    print(f"terrain_patch: wrote {os.path.relpath(path, ROOT)} ({len(cases)} cases, {moved} changed; r16 {n}x{n}, {changed} samples changed)")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cases", nargs="?", const=CASES_FILE, default=None, help="write the cases JSON (default Data/World/terrain_patch_cases.json)")
    ap.add_argument("--patch", default=PATCH_FILE, help="the TerrainPatches.json to summarise")
    ap.add_argument("--check", action="store_true", help="summarise the patch file (the default without --cases)")
    a = ap.parse_args(argv)
    if a.cases:
        write_cases(a.cases)
        return 0
    if not os.path.exists(a.patch):
        print(f"terrain_patch: {os.path.relpath(a.patch, ROOT)} absent (Tier 1: no terrain edits)")
        return 0
    try:
        p = load(a.patch)
    except PatchError as e:
        print(f"terrain_patch: {a.patch}: {e}")
        return 1
    b = p.bounds()
    print(f"terrain_patch: {len(p.ops)} ops" + (f", bounds x {b[0]:.0f}..{b[2]:.0f} z {b[1]:.0f}..{b[3]:.0f}" if b else ""))
    for o in p.ops:
        print("  " + json.dumps(o.to_json()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""settlements.py - the Brimeyjar's settlements, camps and works (IMPL_M3 §6.2; STORY_BIBLE §4.1, §5.3, §14).

    python3 Tools/WorldBake/settlements.py [--world Data/World/World.json] [--data Data/World] [--out DIR]
                                           [--res 8129] [--seed 7] [--dry-run] [--preview] [--only id,id]

Reads World.json (after rename_stage.py and vardvik_layout.py), Heightmap_<res>.r16 through np.memmap
(never copied, never written), Masks_4096.png (A lake water, R forest), Coast_8192.png, Hunt.json (the M2
camp and its road: their ground is left exactly as it is) and TerrainPatches.json when present (in memory,
places_lib.TerrainPatch). Writes:

  <out>/Settlements.json   the format of Source/DragonFlight/Public/Core/DragonPlacesCore.h
  <world>                  World.json with this tool's plots appended to "village" (each "by": "settlements.py")
  <out>/SettlementsPreview/<id>.png   with --preview: 1024 px top-down, hillshade + footprints + paths

<out> defaults to the folder of --world, so a scratch copy of World.json keeps everything in scratch.

Idempotent: every plot a previous run appended ("by": "settlements.py") is removed before laying out
again, so re-running gives the same file. Varðvík's plots belong to vardvik_layout.py: they are only
collected (World.json plots tagged "settlement": "place_vardvik"). Until that script has run they are
untagged, and this one collects the untagged plots inside Varðvík's bounds instead (with a warning).

Placement rules (IMPL_M3 §6.2): flat (slope < 0.18 over the footprint), >= 8 m above the sea for houses,
nausts at the shore (ground 0.5-3 m, door to the water), no plot in lake water, >= 4 m between footprints,
inside the island's radius, nothing within 600 m of a Hunt.json camp or 25 m of its road; houses face
downslope +-30 deg; the cairn on the highest open ground within 300 m that a boat can see (8 compass
rays); paths door -> byre -> rack -> boat: a minimum spanning tree over the doors plus each door's chain,
sampled every 8 m with heights.
"""

import argparse
import math
import os
import sys
import time
import zlib

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import places_lib as pl  # noqa: E402

TOOL = "settlements.py"

# DragonCore::SettlementIds (DragonRegard.h): the Regard index is the position in this list.
REGARD_IDS = ["place_vardvik", "place_skarfasker", "place_hagey", "place_saetrey", "place_kaupangr",
              "place_inis_chaorainn", "place_inis_ghiuthais", "place_hrimey", "place_hjallnes",
              "place_grasey", "place_lyngey", "place_ketilshofn"]

# Varðvík before vardvik_layout.py has tagged it: every pre-M3 plot lies in this box (IMPL_M3 §6.4),
# widened for the moved hall and Varðfell's summit.
VARDVIK_BOX = (-900.0, -3700.0, 850.0, -1350.0)
NAUST_TORG = (84.0, -2330.0)

# How far the back of a naust may climb into the bank above its front (m): validate_places.py's limit too.
BANK_RISE = 6.5

DOOR_ROLES = {"house", "hall", "hut", "workshop"}

# A role for every kit kind (vardvik_layout.py sets its own; these are ours and the fallback).
ROLE_OF_KIND = {"cottage": "house", "turf": "house", "longhouse": "house", "hallhouse": "house", "tall": "house",
                "stilt": "house", "blackhouse": "house", "turfhouse": "house", "bothy": "hut", "shed": "byre", "naust": "boatshed",
                "netrack": "rack", "garth": "wall", "cairn": "cairn", "square": "square", "ropewalk": "workshop",
                "mew": "mew", "slingframe": "sling", "stickhall": "hall", "deedpost": "post", "austrvarda": "landmark"}

PREVIEW_COLOURS = {"house": (196, 92, 52), "hall": (150, 30, 30), "hut": (170, 120, 60), "byre": (120, 95, 70),
                   "depot": (90, 60, 120), "boatshed": (40, 70, 140), "rack": (230, 210, 120), "wall": (70, 70, 70),
                   "cairn": (250, 250, 250), "square": (220, 200, 160), "workshop": (130, 160, 90), "mew": (160, 110, 40),
                   "sling": (200, 140, 40), "post": (255, 255, 0), "landmark": (255, 60, 200)}


def kind_of(mesh):
    return mesh.rsplit("_", 1)[0]


def stable_rng(seed, key):
    """One generator per settlement, so adding a settlement never reshuffles another."""
    return np.random.default_rng((int(seed) * 1000003) ^ zlib.crc32(key.encode("utf-8")))


# --- the working grid around one settlement ----------------------------------------------------------

class Site:
    """Heights, slope, water, forest and keep-outs on the 5.5 m grid around a settlement, and the
    placement of footprints on it against every plot already in the world."""

    def __init__(self, ctx, isle, cx, cz, radius):
        self.ctx = ctx
        self.T = ctx.T
        self.kit = ctx.kit
        self.isle = isle
        self.g = self.T.window_around(cx, cz, radius + 80.0)
        g = self.g
        self.X, self.Z = g.coords()
        self.h = g.h.astype(np.float64)
        self.slope = g.slope()
        self.lake = self.T.lake_at(self.X, self.Z) > 0.5
        self.forest = self.T.forest_at(self.X, self.Z)
        self.keep = pl.in_hunt_keepout(self.X, self.Z, ctx.camps, ctx.roads)
        own = np.hypot(self.X - isle["x"], self.Z - isle["z"]) <= isle["r"]
        # the island's own ground: nearest island by the edge rule (no plot on a neighbour's shore)
        best = np.full(self.X.shape, np.inf)
        mine = np.zeros(self.X.shape, dtype=bool)
        for o in ctx.isles:
            d = np.hypot(self.X - o["x"], self.Z - o["z"]) - o["r"]
            closer = d < best
            best = np.where(closer, d, best)
            mine = np.where(closer, o["id"] == isle["id"], mine)
        self.own = own & mine
        sea = self.h < self.T.sea_level
        if sea.any():
            self.seadist = ndimage.distance_transform_edt(~sea) * g.step
        else:
            self.seadist = np.full(self.h.shape, 1e4)
        gz, gx = np.gradient(self.h, g.step)
        self.gx, self.gz = gx, gz
        sz, sx = np.gradient(self.seadist, g.step)
        self.sx, self.sz = sx, sz
        self.plots = []          # the plots this settlement laid (dicts, World.json format)

    # directions
    def downslope(self, x, z):
        gx = float(self.g.sample(x, z, self.gx))
        gz = float(self.g.sample(x, z, self.gz))
        n = math.hypot(gx, gz)
        return (-gx / n, -gz / n, n) if n > 1e-9 else (0.0, 0.0, 0.0)

    def to_sea(self, x, z):
        sx = float(self.g.sample(x, z, self.sx))
        sz = float(self.g.sample(x, z, self.sz))
        n = math.hypot(sx, sz)
        return (-sx / n, -sz / n) if n > 1e-9 else (0.0, 0.0)

    def door_dir(self, mode, x, z, rng, jitter_deg=30.0):
        """The door's web direction for a placement mode."""
        if isinstance(mode, tuple) and len(mode) == 2 and isinstance(mode[0], str):
            tag, (tx, tz) = mode
            dx, dz = tx - x, tz - z
            if tag == "away":
                dx, dz = -dx, -dz
            n = math.hypot(dx, dz)
            if n < 1e-6:
                return 1.0, 0.0
            a = math.atan2(dz, dx) + math.radians(rng.uniform(-jitter_deg, jitter_deg) * 0.5)
            return math.cos(a), math.sin(a)
        if isinstance(mode, tuple):
            return mode
        if mode == "sea":
            dx, dz = self.to_sea(x, z)
            if dx == 0.0 and dz == 0.0:
                dx, dz, _ = self.downslope(x, z)
            return (dx, dz) if (dx or dz) else (1.0, 0.0)
        # "downslope": houses face down the hill (+-30 deg); on the flat they face the sea
        dx, dz, n = self.downslope(x, z)
        if n < 0.02:
            dx, dz = self.to_sea(x, z)
            if dx == 0.0 and dz == 0.0:
                dx, dz = 1.0, 0.0
        a = math.atan2(dz, dx) + math.radians(rng.uniform(-jitter_deg, jitter_deg))
        return math.cos(a), math.sin(a)

    # the full test of one footprint
    def test(self, mesh, role, x, z, ux, uz, scale=1.0, flat=0.18, hmin=8.0, hmax=1e9, shore=False,
             gap=4.0, forest_max=0.5):
        box = pl.oriented_box(self.kit, mesh, kind_of(mesh), x, z, ux, uz, scale)
        xs, zs = pl.box_samples(box, 4)
        if not np.all(self.g.contains(xs, zs, margin=self.g.step)):
            return None, "edge"
        hs = self.g.sample(xs, zs)
        lake = self.T.lake_at(xs, zs) > 0.5
        if np.any(lake):
            return None, "lake"
        if np.any(pl.in_hunt_keepout(xs, zs, self.ctx.camps, self.ctx.roads)):
            return None, "hunt"
        if np.any(np.hypot(xs - self.isle["x"], zs - self.isle["z"]) > self.isle["r"]):
            return None, "isle"
        hmean = float(hs.mean())
        if shore:
            # A naust is dug into the bank with its open end at the waterline (the shore here is a steep
            # notch a few metres wide, so no 10 m box lies wholly at 0.5-3 m): the FRONT edge stands on
            # ground in the band, the back rises at most BANK_RISE into the bank, nothing dips into the sea
            # beyond the slipway, the sides are level, and the apron in front of the door is water.
            lo, hi = shore if isinstance(shore, tuple) else (0.5, 3.0)
            vx, vz = -uz, ux
            bx, bz = box[0], box[1]
            hf = float(self.g.sample(bx + ux * box[4], bz + uz * box[4]))
            hb = float(self.g.sample(bx - ux * box[4], bz - uz * box[4]))
            hl = float(self.g.sample(bx + vx * box[5], bz + vz * box[5]))
            hr = float(self.g.sample(bx - vx * box[5], bz - vz * box[5]))
            if not (lo <= hf <= hi) or hs.min() < -1.0 or hb < hf - 0.5 or hb - hf > BANK_RISE or abs(hl - hr) > 2.5:
                return None, "shore"
            dx, dz = bx + ux * (box[4] + 3.0), bz + uz * (box[4] + 3.0)
            if float(self.g.sample(dx, dz, self.seadist)) > 12.0:
                return None, "shore"
            hmean = hf
            flat = 10.0
        else:
            if hs.min() < hmin or hmean > hmax:
                return None, "height"
        diag = 2.0 * max(box[4], box[5])
        rise = float(hs.max() - hs.min()) / max(diag, 1.0)
        sl = self.g.sample(xs, zs, self.slope)
        if rise > flat or float(np.mean(sl)) > flat * 1.25:
            return None, "slope"
        if float(np.mean(self.T.forest_at(xs, zs))) > forest_max:
            return None, "forest"
        # >= gap between footprints (walls of one garth may touch each other)
        probe = (x, z, ux, uz, box[4] + gap, box[5] + gap)
        for k in self.ctx.index.hits(probe):
            other, tag = self.ctx.index.items[k]
            need = gap
            if role == "wall" and tag == "wall":
                continue            # dry-stone walls join and cross: a garth's segments share their corners
            elif role == "wall" or tag == "wall":
                need = 2.0
            if pl.boxes_overlap((x, z, ux, uz, box[4] + need, box[5] + need), other):
                return None, "overlap"
        sink = 0.3 if shore else min(1.5, max(0.35, 0.35 + 0.6 * (hmean - float(hs.min()))))
        return {"box": box, "origin": (x, z), "h": hmean, "sink": sink, "hs": hs}, "ok"

    def commit(self, mesh, role, res, ux, uz, scale=1.0, landmark=None, settlement=None):
        box = res["box"]
        ox, oz = res["origin"]
        plot = {
            "x": pl.r1(ox), "z": pl.r1(oz), "h": pl.r2(res["h"]),
            "yaw": pl.r3(pl.plot_yaw_for_door(ux, uz)),
            "kind": kind_of(mesh), "s": scale, "r": pl.r1(math.hypot(box[4], box[5])), "stilt": False,
            "settlement": settlement or self.ctx.current, "role": role, "mesh": mesh,
        }
        if landmark:
            plot["landmark"] = landmark
        plot["sink"] = pl.r2(res["sink"])
        plot["by"] = TOOL
        self.ctx.index.add(box, "wall" if role == "wall" else role)
        self.plots.append(plot)
        return plot

    def place(self, mesh, role, anchor, r0=0.0, r1=300.0, door="downslope", rng=None, flat=0.18, hmin=8.0,
              hmax=1e9, shore=False, gap=4.0, spread=0.0, forest_max=0.45, cost=None, landmark=None, scale=1.0,
              tries=500, jitter=30.0, exclude=None):
        """Places one footprint as near the anchor as the rules allow (cost adds to the distance; exclude is
        a list of (x, z, r) discs to stay out of); None when nothing fits."""
        ax, az = anchor
        d = np.hypot(self.X - ax, self.Z - az)
        ok = (d >= r0) & (d <= r1) & self.own & ~self.keep & ~self.lake & (self.slope < max(flat * 1.8, 0.3))
        for ex, ez, er in exclude or ():
            ok &= np.hypot(self.X - ex, self.Z - ez) >= er
        if shore:
            lo, hi = shore if isinstance(shore, tuple) else (0.5, 3.0)
            ok &= (self.h >= lo - 1.0) & (self.h <= hi + BANK_RISE * 0.5) & (self.seadist <= 30.0)
        else:
            ok &= (self.h >= hmin) & (self.h <= hmax + 5.0)
        ok &= self.forest <= forest_max + 0.15
        idx = np.flatnonzero(ok.ravel())
        if idx.size == 0:
            return None
        c = d.ravel()[idx] + rng.uniform(0.0, 8.0, idx.size)
        if cost is not None:
            c = c + cost.ravel()[idx]
        order = idx[np.argsort(c)][:tries]
        Xf, Zf = self.X.ravel(), self.Z.ravel()
        for k in order:
            x, z = float(Xf[k]) + rng.uniform(-2.0, 2.0), float(Zf[k]) + rng.uniform(-2.0, 2.0)
            ux, uz = self.door_dir(door, x, z, rng, jitter)
            res, why = self.test(mesh, role, x, z, ux, uz, scale, flat, hmin, hmax, shore, gap + spread, forest_max)
            if res is None:
                continue
            return self.commit(mesh, role, res, ux, uz, scale, landmark)
        return None

    def place_fixed(self, mesh, role, x, z, door=None, landmark=None, scale=1.0, flat=0.25):
        """An authored spot (a pad): the door orientation with the least rise wins; placed even when the
        ground is rough (logged), because the story put it there."""
        best = None
        dirs = [door] if door else [(math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
        for ux, uz in dirs:
            res, why = self.test(mesh, role, x, z, ux, uz, scale, flat=10.0, hmin=-1e9, gap=1.0, forest_max=1.0)
            if res is None:
                continue
            rise = float(res["hs"].max() - res["hs"].min())
            if best is None or rise < best[0]:
                best = (rise, res, ux, uz)
        if best is None:
            ux, uz = dirs[0]
            box = pl.oriented_box(self.kit, mesh, kind_of(mesh), x, z, ux, uz, scale)
            xs, zs = pl.box_samples(box, 4)
            hs = self.g.sample(xs, zs)
            best = (float(hs.max() - hs.min()), {"box": box, "origin": (x, z), "h": float(hs.mean()), "sink": 0.6, "hs": hs}, ux, uz)
            print(f"  {self.ctx.current}: {mesh} at ({x:.0f}, {z:.0f}) forced (overlaps or edges)")
        rise, res, ux, uz = best
        if rise / max(2.0 * max(res["box"][4], res["box"][5]), 1.0) > flat:
            print(f"  {self.ctx.current}: {mesh} at ({x:.0f}, {z:.0f}) on rough ground (rise {rise:.1f} m): sink {res['sink']:.2f}")
        return self.commit(mesh, role, res, ux, uz, scale, landmark)

    def ring(self, centre, nseg, rng, gate_toward=None, mesh="garth_a", gate_mesh="garth_b", min_share=0.6, search=60.0,
             hmin=2.0):
        """A garth: nseg dry-stone wall segments end to end round a field, one with a sheep-gate (turned toward
        gate_toward). The ring moves (up to `search` m) until >= min_share of it fits; failing segments
        are left out (a gap in an old wall). Returns the placed plots."""
        _, hy, _ = self.kit.footprint(mesh, "garth")
        seg = 2.0 * hy + 0.3
        rad = seg / (2.0 * math.sin(math.pi / nseg))
        mid = rad * math.cos(math.pi / nseg)
        cx0, cz0 = centre
        tries = [(0.0, 0.0)] + [(r * math.cos(a), r * math.sin(a)) for r in np.linspace(8.0, search, 6)
                                for a in np.linspace(0, 2 * math.pi, 10, endpoint=False)]
        for ox, oz in tries:
            cx, cz = cx0 + ox, cz0 + oz
            a0 = 0.0
            if gate_toward is not None:
                a0 = math.atan2(gate_toward[1] - cz, gate_toward[0] - cx) - math.pi / nseg
            got = []
            for k in range(nseg):
                a = a0 + (k + 0.5) * 2.0 * math.pi / nseg
                x, z = cx + mid * math.cos(a), cz + mid * math.sin(a)
                m = gate_mesh if k == 0 else mesh
                res, why = self.test(m, "wall", x, z, math.cos(a), math.sin(a), flat=0.3, hmin=hmin, gap=0.0,
                                     forest_max=0.6)
                got.append((m, res, math.cos(a), math.sin(a)))
            ok = [g for g in got if g[1] is not None]
            if len(ok) >= math.ceil(min_share * nseg):
                # re-test in order: segments of this ring must not be judged against each other before commit
                out = []
                for m, res, ux, uz in ok:
                    res2, _ = self.test(m, "wall", res["origin"][0], res["origin"][1], ux, uz, flat=0.3, hmin=hmin, gap=0.0,
                                        forest_max=0.6)
                    if res2 is not None:
                        out.append(self.commit(m, "wall", res2, ux, uz))
                return out, (cx, cz)
        return [], centre

    def cairn(self, mesh, anchor, rng, radius=300.0, fire_h=5.2):
        """IMPL_M3 §6.2: the highest open ground within `radius` of the anchor that a boat can see."""
        ax, az = anchor
        d = np.hypot(self.X - ax, self.Z - az)
        ok = (d <= radius) & self.own & ~self.keep & ~self.lake & (self.slope < 0.25) & (self.forest < 0.3) & (self.h >= 8.0)
        idx = np.flatnonzero(ok.ravel())
        if idx.size == 0:
            return None
        order = idx[np.argsort(-self.h.ravel()[idx])]
        Xf, Zf, Hf = self.X.ravel(), self.Z.ravel(), self.h.ravel()
        tested = 0
        for k in order:
            x, z = float(Xf[k]), float(Zf[k])
            ux, uz = self.door_dir("sea", x, z, rng)
            res, why = self.test(mesh, "cairn", x, z, ux, uz, flat=0.25, hmin=8.0, gap=3.0, forest_max=0.35)
            if res is None:
                continue
            tested += 1
            if pl.seen_from_sea(self.T, x, z, float(Hf[k]) + max(fire_h, 2.5)):
                return self.commit(mesh, "cairn", res, ux, uz)
            if tested > 120:
                break
        # nothing on the high ground is seen from the sea: the open spot nearest the anchor, said aloud
        print(f"  {self.ctx.current}: no cairn spot within {radius:.0f} m is seen from the sea; nearest open ground used")
        return self.place(mesh, "cairn", anchor, 0.0, radius, "sea", rng, flat=0.25, hmin=8.0, forest_max=0.35)


# --- choosing a site on an island --------------------------------------------------------------------

def choose_site(ctx, isle, area_r=120.0, hband=(8.0, 80.0), sea=None, beach_r=None, cliff_r=None, forest=None,
                shelter=False, avoid=None, name=""):
    """The best centre on the island for a settlement that needs flat ground of about area_r around it,
    in a height band, at a distance from the sea, optionally near a beach, a sea-cliff, a wood's edge
    (forest='edge'), in a clearing ('clearing') or on open ground ('open'), or sheltered."""
    T = ctx.T
    g = T.window_around(isle["x"], isle["z"], isle["r"] + 300.0, stride=2)
    X, Z = g.coords()
    h = g.h.astype(np.float64)
    st = g.step
    slope = g.slope()
    own = np.hypot(X - isle["x"], Z - isle["z"]) <= isle["r"] * 0.97
    best = np.full(X.shape, np.inf)
    mine = np.zeros(X.shape, dtype=bool)
    for o in ctx.isles:
        d = np.hypot(X - o["x"], Z - o["z"]) - o["r"]
        closer = d < best
        best = np.where(closer, d, best)
        mine = np.where(closer, o["id"] == isle["id"], mine)
    own &= mine
    lake = T.lake_at(X, Z) > 0.5
    fo = T.forest_at(X, Z)
    keep = pl.in_hunt_keepout(X, Z, [(c[0], c[1], c[2] + 250.0) for c in ctx.camps], ctx.roads, 80.0)
    good = own & ~lake & ~keep & (h >= 8.0) & (slope < 0.15)
    k = max(3, int(2 * area_r / st) | 1)
    # houses are not built in the trees: where the type wants woods round it, only clear ground counts as room
    room = good & (fo < 0.45) if forest in ("edge", "clearing") else good
    flatfrac = ndimage.uniform_filter(room.astype(np.float32), size=k, mode="constant")
    lo, hi = hband
    band = 1.0 - np.clip(np.maximum(lo - h, h - hi) / 60.0, 0.0, 1.0)
    score = 2.5 * flatfrac + 2.0 * band
    seadist = ndimage.distance_transform_edt(h >= T.sea_level) * st
    if sea is not None:
        slo, shi = sea
        score += 1.0 - np.clip(np.maximum(slo - seadist, seadist - shi) / 150.0, 0.0, 1.0)
    if beach_r is not None:
        beach = own & (h >= 0.5) & (h <= 3.0) & (slope < 0.3) & ~lake
        bd = ndimage.distance_transform_edt(~beach) * st
        score += 1.2 * (1.0 - np.clip((bd - beach_r) / 200.0, 0.0, 1.0))
    if cliff_r is not None:
        cliff = (slope > 0.9) & (seadist < 120.0) & (h > 5.0)
        cd = ndimage.distance_transform_edt(~cliff) * st
        score += 1.0 * (1.0 - np.clip((cd - cliff_r) / 200.0, 0.0, 1.0))
    if forest == "edge":
        ringf = ndimage.uniform_filter(fo, size=max(3, int(400 / st) | 1))
        score += 1.5 * (1.0 - np.clip(np.abs(ringf - 0.5) * 2.0, 0.0, 1.0)) * (fo < 0.35)
    elif forest == "clearing":
        ringf = ndimage.uniform_filter(fo, size=max(3, int(500 / st) | 1))
        clear = ndimage.uniform_filter(((fo < 0.4) & good).astype(np.float32), size=max(3, int(200 / st) | 1))
        score += 1.0 * ringf + 3.0 * clear
    elif forest == "open":
        score += 1.0 - ndimage.uniform_filter(fo, size=max(3, int(300 / st) | 1))
    if shelter:
        hmax = ndimage.maximum_filter(h, size=max(3, int(1200 / st) | 1))
        score += np.clip((hmax - h) / 250.0, 0.0, 1.0)
    if avoid:
        for ax, az, ar in avoid:
            score -= 3.0 * (np.hypot(X - ax, Z - az) < ar)
    score = np.where(good, score, -np.inf)
    j, i = np.unravel_index(int(np.argmax(score)), score.shape)
    if not np.isfinite(score[j, i]):
        raise SystemExit(f"settlements.py: no ground for {name} on {isle['id']}")
    return float(X[j, i]), float(Z[j, i])


def find_pit(ctx, isle):
    """The Kettle's pit (IMPL_M3 §6.2 works_ketill): the lowest dry basin inside the island's radius, i.e.
    the gentle dry ground standing deepest below the mean of the land 400 m round it. Heights are smoothed
    (30 m) first: the eroded floor is hummocky at the heightmap's own scale."""
    T = ctx.T
    g = T.window_around(isle["x"], isle["z"], isle["r"], stride=2)
    X, Z = g.coords()
    st = g.step
    hs = ndimage.gaussian_filter(g.h.astype(np.float64), 30.0 / st)
    gz, gx = np.gradient(hs, st)
    slope = np.hypot(gx, gz)
    inside = np.hypot(X - isle["x"], Z - isle["z"]) <= isle["r"] * 0.85
    rim = ndimage.uniform_filter(np.where(hs > 0, hs, 0.0), size=int(800 / st) | 1)
    # dry: well above the harbour shelf and the sea inlets (the floor is ~70-90 m)
    ok = inside & (hs > 40.0) & (slope < 0.12) & (T.lake_at(X, Z) < 0.5)
    score = np.where(ok, rim - hs, -np.inf)
    j, i = np.unravel_index(int(np.argmax(score)), score.shape)
    if not np.isfinite(score[j, i]):
        raise SystemExit("settlements.py: no dry basin on Ketill")
    fx, fz, fh = float(X[j, i]), float(Z[j, i]), float(hs[j, i])
    # the floor's middle: the gentle ground within 8 m of that height, 250 m round it
    floor = inside & (slope < 0.15) & (np.abs(hs - fh) < 8.0) & (np.hypot(X - fx, Z - fz) < 250.0)
    lab, _ = ndimage.label(floor)
    blob = lab == lab[j, i] if lab[j, i] else (np.hypot(X - fx, Z - fz) < 1.0)
    return float(X[blob].mean()), float(Z[blob].mean()), fh


# --- the layouts (IMPL_M3 §6.2's table) --------------------------------------------------------------

def houses(site, rng, anchor, meshes, r1, spread=6.0, r0=0.0, door="downslope", role="house", hmin=8.0, **kw):
    out = []
    for m in meshes:
        p = site.place(m, role, anchor, r0, r1, door, rng, hmin=hmin, spread=spread, **kw)
        if p is None and m.endswith("_b"):
            # the b variants are the bigger ones (a byre on the end, a lean-to): the a fits where it does not
            p = site.place(m[:-2] + "_a", role, anchor, r0, r1, door, rng, hmin=hmin, spread=spread, **kw)
        if p is None:
            print(f"  {site.ctx.current}: no room for {m} ({role}) within {r1:.0f} m")
            continue
        out.append(p)
    return out


def nausts(site, rng, anchor, meshes, r1, band=(0.5, 3.0)):
    out = []
    for m in meshes:
        p = site.place(m, "boatshed", anchor, 0.0, r1, "sea", rng, shore=band, flat=0.3, spread=3.0)
        if p is None and m.endswith("_b"):
            p = site.place(m[:-2] + "_a", "boatshed", anchor, 0.0, r1, "sea", rng, shore=band, flat=0.3, spread=3.0)
        if p is None:
            print(f"  {site.ctx.current}: no shore for {m} within {r1:.0f} m")
            continue
        out.append(p)
    return out


def shore_anchor(site, anchor, min_cells=30):
    """The nearest landing to an anchor: a beach patch (ground 0.5-3 m, gentle) of at least min_cells
    samples (~900 m^2: room for boats and a naust or two), else any beach sample, else the anchor."""
    beach = (site.own & (site.h >= 0.5) & (site.h <= 3.0) & (site.slope < 0.3) & ~site.lake & ~site.keep
             & (site.seadist <= 15.0))      # the sea's edge, not a low marsh inland
    if not beach.any():
        return anchor
    lab, n = ndimage.label(beach)
    sizes = ndimage.sum(beach, lab, range(1, n + 1))
    big = np.isin(lab, 1 + np.flatnonzero(sizes >= min_cells))
    use = big if big.any() else beach
    d = np.where(use, np.hypot(site.X - anchor[0], site.Z - anchor[1]), np.inf)
    j, i = np.unravel_index(int(np.argmin(d)), d.shape)
    return float(site.X[j, i]), float(site.Z[j, i])


def mark_landmark(plots, landmark, key):
    if plots:
        p = min(plots, key=key)
        p["landmark"] = landmark


def lay_skarfasker(site, rng, c):
    # fowlers' crofts on the cliff-top side; the nausts down at the nearest landing
    hs = houses(site, rng, c, ["blackhouse_a", "blackhouse_b", "blackhouse_a", "blackhouse_a", "blackhouse_b", "blackhouse_a"],
                180.0, spread=14.0, forest_max=0.4)
    mark_landmark(hs, "place_toki_house", key=lambda p: p["x"])       # Tóki's house is the westmost
    sa = shore_anchor(site, c)
    nausts(site, rng, sa, ["naust_a", "naust_b", "naust_a"], 600.0)
    houses(site, rng, sa, ["netrack_a", "netrack_b", "netrack_a"], 160.0, spread=1.0, role="rack", door="sea", hmin=2.0, flat=0.22)
    if hs:
        dx, dz, _ = site.downslope(hs[0]["x"], hs[0]["z"])
        site.ring((hs[0]["x"] + dx * 22.0, hs[0]["z"] + dz * 22.0), 4, rng, gate_toward=(hs[0]["x"], hs[0]["z"]))
    # (round 1) the fowlers' cleits: small dry-stone, turf-roofed stores scattered over the slopes above the
    # crofts, where the wind dries the birds and the peat (St Kilda's are the model: bothy_a is the shape)
    houses(site, rng, c, ["bothy_a"] * 9, 300.0, spread=3.0, r0=40.0, role="byre", door="downslope", hmin=25.0, forest_max=0.4)
    site.cairn("cairn_b", c, rng)


def lay_hagey(site, rng, c):
    bay = shore_anchor(site, c)
    farms = []
    for k in range(3):
        # each farm on its own infield, at least 110 m from the others; the first nearest the bay
        bias = np.hypot(site.X - bay[0], site.Z - bay[1]) * (0.3 if k == 0 else 0.0)
        house = site.place("blackhouse_b" if k == 1 else "blackhouse_a", "house", c, 0.0, 480.0, "downslope", rng,
                           spread=6.0, forest_max=0.4, cost=bias, exclude=[(f[0], f[1], 110.0) for f in farms])
        if house is None:
            print(f"  place_hagey: farm {k + 1} found no infield")
            continue
        hp = (house["x"], house["z"])
        farms.append(hp)
        houses(site, rng, hp, ["turfhouse_a" if k % 2 == 0 else "blackhouse_a"], 60.0, spread=4.0, r0=12.0, forest_max=0.45)
        houses(site, rng, hp, ["shed_a" if k != 2 else "shed_b"], 50.0, spread=2.0, r0=10.0, role="byre", forest_max=0.45)
        dx, dz, _ = site.downslope(*hp)
        site.ring((hp[0] + dx * 30.0, hp[1] + dz * 30.0), 6, rng, gate_toward=hp)
    homes = [p for p in site.plots if p["role"] == "house" and p["kind"] == "blackhouse"]
    if homes:
        # Gormlaith's house: the farm nearest the bay (the midwife's door is the first a boat reaches)
        h0 = min(homes, key=lambda p: math.hypot(p["x"] - bay[0], p["z"] - bay[1]))
        h0["landmark"] = "place_gormlaith_house"
    site.cairn("cairn_b", bay, rng)


def lay_saetrey(site, rng, c):
    huts = houses(site, rng, c, ["bothy_a", "bothy_a", "bothy_b", "bothy_a", "bothy_b", "bothy_a"], 200.0, spread=10.0,
                  role="hut", forest_max=0.4)
    for k in range(6):
        hut = huts[k % len(huts)] if huts else None
        base = (hut["x"], hut["z"]) if hut else c
        a = rng.uniform(0, 2 * math.pi)
        site.ring((base[0] + math.cos(a) * 20.0, base[1] + math.sin(a) * 20.0), 4, rng, gate_toward=base, search=45.0)
    site.cairn("cairn_b", c, rng)


def lay_kaupangr(site, rng, c):
    sq = site.place("square_a", "square", c, 0.0, 80.0, "sea", rng, flat=0.12, spread=4.0, forest_max=0.5)
    sc = (sq["x"], sq["z"]) if sq else c
    houses(site, rng, sc, ["turfhouse_b"], 60.0, spread=4.0, role="hall", door=("toward", sc), forest_max=0.5)
    sa = shore_anchor(site, sc)
    nausts(site, rng, sa, ["naust_a", "naust_b", "naust_a", "naust_b", "naust_a", "naust_a"], 300.0)
    # the Tíund depot: four sheds by the landing, flagged so the M6 depot finds them
    houses(site, rng, sa, ["shed_a", "shed_b", "shed_a", "shed_b"], 160.0, spread=2.0, role="depot", door="sea", hmin=4.0)
    houses(site, rng, sa, ["ropewalk_a"], 260.0, spread=3.0, role="workshop", door="sea", hmin=4.0, flat=0.12)
    houses(site, rng, sa, ["netrack_a", "netrack_b", "netrack_a", "netrack_b", "netrack_a", "netrack_a"], 180.0, spread=1.0,
           role="rack", door="sea", hmin=2.0, flat=0.22)
    homes = (["turfhouse_b"] * 5 + ["turfhouse_a", "blackhouse_a"] * 5 + ["blackhouse_a", "blackhouse_b"] * 4)
    rng.shuffle(homes)
    houses(site, rng, sc, homes, 420.0, spread=2.0, forest_max=0.5)
    houses(site, rng, sc, ["shed_a", "shed_b", "shed_a", "shed_b"], 420.0, spread=1.0, r0=30.0, role="byre", forest_max=0.5)
    site.cairn("cairn_b", sc, rng)


def edge_cost(site, want):
    """Cost that favours footprints near the wood (forest 40-120 m away) but not in it."""
    near = ndimage.maximum_filter(site.forest, size=int(80 / site.g.step) | 1)
    return (1.0 - near) * want


def lay_inis_chaorainn(site, rng, c):
    meshes = ["blackhouse_a", "blackhouse_b"] * 4 + ["blackhouse_a"]
    hs = houses(site, rng, c, meshes, 260.0, spread=10.0, forest_max=0.35, cost=edge_cost(site, 80.0))
    if hs:
        dx, dz, _ = site.downslope(hs[0]["x"], hs[0]["z"])
        site.ring((hs[0]["x"] + dx * 30.0, hs[0]["z"] + dz * 30.0), 6, rng, gate_toward=(hs[0]["x"], hs[0]["z"]))
    site.cairn("cairn_a", c, rng, fire_h=2.5)


def lay_inis_ghiuthais(site, rng, c):
    meshes = ["blackhouse_a", "blackhouse_b", "blackhouse_a", "blackhouse_a", "blackhouse_b", "blackhouse_a", "blackhouse_a"]
    houses(site, rng, c, meshes, 300.0, spread=12.0, forest_max=0.45, cost=edge_cost(site, 120.0))
    site.cairn("cairn_a", c, rng, fire_h=2.5)


def lay_hrimey(site, rng, c):
    houses(site, rng, c, ["blackhouse_a", "blackhouse_b", "blackhouse_a", "blackhouse_a", "blackhouse_b"], 200.0, spread=12.0,
           forest_max=0.4)
    houses(site, rng, c, ["bothy_a"], 200.0, spread=6.0, role="hut", forest_max=0.4)
    site.cairn("cairn_b", c, rng)


def lay_hjallnes(site, rng, c):
    hall = houses(site, rng, c, ["turfhouse_b"], 120.0, spread=6.0, role="hall", forest_max=0.45)
    hc = (hall[0]["x"], hall[0]["z"]) if hall else c
    homes = ["turfhouse_b", "turfhouse_a", "blackhouse_a", "turfhouse_a", "blackhouse_a", "turfhouse_a"]
    hs = houses(site, rng, hc, homes, 320.0, spread=10.0, forest_max=0.45)
    houses(site, rng, hc, ["shed_a", "shed_b"], 320.0, spread=2.0, r0=15.0, role="byre", forest_max=0.45)
    for p in (hall + hs)[:2]:
        dx, dz, _ = site.downslope(p["x"], p["z"])
        site.ring((p["x"] + dx * 28.0, p["z"] + dz * 28.0), 5, rng, gate_toward=(p["x"], p["z"]))
    site.cairn("cairn_b", hc, rng)


def lay_grasey(site, rng, c):
    huts = houses(site, rng, c, ["bothy_a", "bothy_b", "bothy_a"], 150.0, spread=10.0, role="hut", forest_max=0.4)
    base = (huts[0]["x"], huts[0]["z"]) if huts else c
    a = rng.uniform(0, 2 * math.pi)
    site.ring((base[0] + math.cos(a) * 24.0, base[1] + math.sin(a) * 24.0), 5, rng, gate_toward=base)
    site.cairn("cairn_a", c, rng, fire_h=2.5)


def lay_lyngey(site, rng, c):
    sq = site.place("square_b", "square", c, 0.0, 80.0, "sea", rng, flat=0.12, spread=4.0, forest_max=0.4)
    sc = (sq["x"], sq["z"]) if sq else c
    # the fair: bothies in a loose ring round the square, doors to it
    houses(site, rng, sc, ["bothy_a", "bothy_b"] * 3 + ["bothy_a"], 90.0, r0=22.0, spread=5.0, role="hut",
           door=("toward", sc), forest_max=0.4)
    site.cairn("cairn_b", sc, rng)


def lay_ketilshofn(site, rng, c):
    # the Tíund's harbour families on the harbour pad and the slope above it
    # the harbour pad is a 7 m shelf walled by deep water: its boathouses stand on the quay edge
    nausts(site, rng, c, ["naust_a", "naust_b", "naust_a", "naust_b", "naust_a"], 420.0, band=(0.5, 8.5))
    hall = houses(site, rng, c, ["turfhouse_b"], 200.0, spread=4.0, role="hall", hmin=6.0, forest_max=0.5)
    hc = (hall[0]["x"], hall[0]["z"]) if hall else c
    homes = ["turfhouse_b"] + ["turfhouse_a", "blackhouse_a"] * 4
    houses(site, rng, hc, homes, 320.0, spread=4.0, hmin=6.0, forest_max=0.5)
    houses(site, rng, c, ["netrack_a", "netrack_b", "netrack_a", "netrack_b"], 200.0, spread=1.0, role="rack", door="sea",
           hmin=2.0, flat=0.22)
    houses(site, rng, hc, ["shed_a", "shed_b"], 320.0, spread=2.0, r0=10.0, role="byre", hmin=6.0, forest_max=0.5)


HALL_PAD = (13130.8, 17631.9)
HARBOUR_PAD = (13124.1, 17710.5)


def lay_works_ketill(site, rng, c, ctx=None):
    # Hettuskáli on the hall knoll, its porch (+X) toward the harbour (STORY_BIBLE §6.5: the stick-wall)
    hx, hz = HALL_PAD
    to = (HARBOUR_PAD[0] - hx, HARBOUR_PAD[1] - hz)
    n = math.hypot(*to)
    site.place_fixed("stickhall_a", "hall", hx, hz, door=(to[0] / n, to[1] / n), landmark="place_hettuskali")
    # the pit floor: the Great Mew under construction in the middle, the small mews, rope-walks and sling frames round it
    gm = site.place("mew_b", "mew", c, 0.0, 120.0, ("toward", HALL_PAD), rng, flat=0.15, hmin=8.0, spread=6.0,
                    forest_max=0.6, landmark="place_great_mew")
    gc = (gm["x"], gm["z"]) if gm else c
    houses(site, rng, gc, ["mew_a"] * 6, 160.0, r0=25.0, spread=3.0, role="mew", door=("toward", gc), forest_max=0.6)
    houses(site, rng, gc, ["ropewalk_a", "ropewalk_a"], 260.0, r0=40.0, spread=4.0, role="workshop", flat=0.12, forest_max=0.6)
    houses(site, rng, gc, ["slingframe_a"] * 3, 200.0, r0=30.0, spread=4.0, role="sling", door=("toward", gc), forest_max=0.6)
    houses(site, rng, gc, ["netrack_a", "netrack_b", "netrack_a", "netrack_b"], 220.0, r0=20.0, spread=1.0, role="rack",
           flat=0.22, forest_max=0.6)


def lay_camp_jadarey(site, rng, c):
    sa = shore_anchor(site, c)
    huts = houses(site, rng, sa, ["bothy_a", "bothy_a"], 120.0, spread=4.0, role="hut", door="sea", forest_max=0.5)
    base = (huts[0]["x"], huts[0]["z"]) if huts else sa
    houses(site, rng, base, ["netrack_a"] * 3, 80.0, spread=1.0, role="rack", door="sea", hmin=2.0, flat=0.22)


def lay_camp_varpa(site, rng, c):
    hut = houses(site, rng, c, ["bothy_b"], 120.0, spread=2.0, role="hut", flat=0.22, forest_max=1.0)
    base = (hut[0]["x"], hut[0]["z"]) if hut else c
    # the relay fire: the picket's cairn on the rock's top, seen from Steðji and the Kettle's approaches
    site.cairn("cairn_b", base, rng, radius=250.0)


# id, isle, type, layout, site parameters (choose_site), window radius
SPECS = [
    ("place_skarfasker", "isle_skarfasker", "hamlet", lay_skarfasker,
     dict(area_r=110.0, hband=(15.0, 90.0), sea=(60.0, 350.0), beach_r=250.0, cliff_r=250.0), 750.0),
    ("place_hagey", "isle_hagey", "farmstead", lay_hagey,
     dict(area_r=200.0, hband=(8.0, 70.0), sea=(80.0, 500.0), beach_r=300.0), 650.0),
    ("place_saetrey", "isle_saetrey", "shieling", lay_saetrey,
     dict(area_r=120.0, hband=(120.0, 300.0), forest="open"), 400.0),
    ("place_kaupangr", "isle_kaupangr", "market", lay_kaupangr,
     dict(area_r=200.0, hband=(8.0, 40.0), sea=(30.0, 250.0), beach_r=150.0), 560.0),
    ("place_inis_chaorainn", "isle_inis_chaorainn", "gaelic", lay_inis_chaorainn,
     dict(area_r=150.0, hband=(8.0, 100.0), sea=(50.0, 900.0), forest="edge"), 450.0),
    ("place_inis_ghiuthais", "isle_inis_ghiuthais", "gaelic", lay_inis_ghiuthais,
     dict(area_r=130.0, hband=(8.0, 150.0), forest="clearing"), 450.0),
    ("place_hrimey", "isle_hrimey", "croft", lay_hrimey,
     dict(area_r=110.0, hband=(8.0, 140.0), sea=(60.0, 900.0), shelter=True), 400.0),
    ("place_hjallnes", "isle_hjallnes", "farmstead", lay_hjallnes,
     dict(area_r=200.0, hband=(30.0, 180.0), sea=(120.0, 1500.0)), 500.0),
    ("place_grasey", "isle_grasey", "shieling", lay_grasey,
     dict(area_r=90.0, hband=(30.0, 150.0), forest="open"), 300.0),
    ("place_lyngey", "isle_lyngey", "shieling", lay_lyngey,
     dict(area_r=120.0, hband=(20.0, 120.0), forest="open"), 300.0),
    ("works_ketill", "isle_ketill", "works", lay_works_ketill, None, 950.0),
    ("place_ketilshofn", "isle_ketill", "hamlet", lay_ketilshofn, None, 450.0),
    ("camp_jadarey", "isle_jadarey", "camp", lay_camp_jadarey,
     dict(area_r=60.0, hband=(8.0, 40.0), sea=(20.0, 200.0), beach_r=120.0), 300.0),
    ("camp_varpa", "isle_varpa", "camp", lay_camp_varpa, "top", 350.0),
]

ORDER = REGARD_IDS + ["camp_lundr", "camp_jadarey", "camp_varpa", "works_ketill"]


# --- paths and boats ---------------------------------------------------------------------------------

def door_point(plot, kit, out=1.5):
    """Just outside the plot's main door (the kit's door socket, else the middle of its +X face)."""
    dx, dy = kit.door_local(pl.plot_mesh(plot), plot.get("kind"))
    ux, uz = pl.door_dir_of_plot_yaw(float(plot["yaw"]))
    vx, vz = -uz, ux
    s = float(plot.get("s", 1.0))
    return (float(plot["x"]) + (dx * ux + dy * vx) * s + ux * out,
            float(plot["z"]) + (dx * uz + dy * vz) * s + uz * out)


def node_tag(role):
    return {"byre": "byre", "depot": "byre", "rack": "rack", "boatshed": "boat", "square": "square", "cairn": "cairn"}.get(
        role, "door" if role in DOOR_ROLES or role in ("mew", "sling", "landmark", "post") else None)


def build_paths(T, kit, plots):
    """The settlement's paths (DragonPlacesCore.h): key nodes at doors, byres, racks, boats, the square, the
    cairn and garth gates; a minimum spanning tree over all of them (so every door reaches its byre, rack
    and boat along the tree: door -> byre -> rack -> boat), plus each door's own short yard links (<= 60 m)
    to its nearest byre, rack and boat; every link then cut into 8 m steps (tag 'path') with the ground
    height. (An MST over the doors alone, with every door wired straight to the nearest boat, fans long
    lines across a village: the tree carries the same routes without them.)"""
    key = []
    for p in plots:
        role = p.get("role", "")
        if role == "wall":
            if p.get("mesh") == "garth_b":
                ux, uz = pl.door_dir_of_plot_yaw(float(p["yaw"]))
                key.append((float(p["x"]) - ux * 2.0, float(p["z"]) - uz * 2.0, "gate"))
            continue
        tag = node_tag(role)
        if tag is None:
            continue
        if tag == "square":
            x, z = float(p["x"]), float(p["z"])
        else:
            x, z = door_point(p, kit, 1.0 if tag in ("cairn", "rack") else 1.5)
        key.append((x, z, tag))
    if not key:
        return [], []
    P = np.array([(k[0], k[1]) for k in key])
    tags = [k[2] for k in key]
    n = len(P)
    links = set()
    if n >= 2:
        # Prim on the complete graph, Euclidean
        D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
        inside = np.zeros(n, dtype=bool)
        inside[0] = True
        best = D[0].copy()
        parent = np.zeros(n, dtype=int)
        for _ in range(n - 1):
            k = int(np.argmin(np.where(inside, np.inf, best)))
            inside[k] = True
            links.add((min(k, int(parent[k])), max(k, int(parent[k]))))
            closer = (D[k] < best) & ~inside
            best = np.where(closer, D[k], best)
            parent = np.where(closer, k, parent)
        for i, t in enumerate(tags):
            if t != "door":
                continue
            for want in ("byre", "rack", "boat"):
                cand = [j for j, tj in enumerate(tags) if tj == want]
                if not cand:
                    continue
                j = min(cand, key=lambda jj: D[i, jj])
                if D[i, j] <= 60.0:
                    links.add((min(i, j), max(i, j)))
    # cut every link into 8 m steps
    nodes = [[pl.r1(P[i][0]), pl.r1(P[i][1]), 0.0, tags[i]] for i in range(n)]
    out_links = []
    for a, b in sorted(links):
        ax, az = P[a]
        bx, bz = P[b]
        L = math.hypot(bx - ax, bz - az)
        steps = max(1, int(math.ceil(L / 8.0)))
        prev = a
        for k in range(1, steps):
            t = k / steps
            nodes.append([pl.r1(ax + (bx - ax) * t), pl.r1(az + (bz - az) * t), 0.0, "path"])
            out_links.append([prev, len(nodes) - 1])
            prev = len(nodes) - 1
        out_links.append([prev, b])
    hs = T.height(np.array([nd[0] for nd in nodes]), np.array([nd[1] for nd in nodes]))
    for nd, hh in zip(nodes, hs):
        nd[2] = pl.r2(max(float(hh), 0.0))
    return nodes, out_links


def build_boats(T, kit, plots):
    """A mooring in front of every naust/boatshed: the first water along the door's line, facing out."""
    boats = []
    for p in plots:
        if p.get("role") != "boatshed":
            continue
        x0, z0 = door_point(p, kit, 2.0)
        ux, uz = pl.door_dir_of_plot_yaw(float(p["yaw"]))
        for d in np.arange(0.0, 80.0, 2.0):
            x, z = x0 + ux * d, z0 + uz * d
            if float(T.height(x, z)) < T.sea_level - 0.3:
                boats.append([pl.r1(x + ux * 4.0), pl.r1(z + uz * 4.0), pl.r3(pl.place_yaw_for_facing(ux, uz))])
                break
    return boats


# --- the run -----------------------------------------------------------------------------------------

class Ctx:
    pass


def settlement_record(ctx, sid, isle_id, stype, centre, plots_idx, plots, cairn_id, nodes, links, boats, min_r=30.0):
    cx, cz = centre
    r = min_r
    for p in plots:
        b = pl.plot_box(p, ctx.kit)
        r = max(r, math.hypot(float(p["x"]) - cx, float(p["z"]) - cz) + pl.box_radius(b) + 10.0)
    return {
        "id": sid, "isle": isle_id, "type": stype,
        "x": pl.r1(cx), "z": pl.r1(cz), "h": pl.r2(max(float(ctx.T.height(cx, cz)), 0.0)),
        "r": pl.r1(r),
        "regard": REGARD_IDS.index(sid) if sid in REGARD_IDS else -1,
        "plots": plots_idx,
        "cairn": cairn_id,
        "boats": boats,
        "paths": {"nodes": nodes, "links": links},
    }


def cairn_id_for(sid):
    return "cairn_" + sid.split("_", 1)[1]


def collect_vardvik(ctx, village):
    """Varðvík's plots: tagged by vardvik_layout.py; untagged pre-M3 plots in its bounds otherwise."""
    tagged = [i for i, p in enumerate(village) if p.get("settlement") == "place_vardvik"]
    if tagged:
        return tagged, False
    x0, z0, x1, z1 = VARDVIK_BOX
    loose = [i for i, p in enumerate(village)
             if not p.get("settlement") and x0 <= float(p["x"]) <= x1 and z0 <= float(p["z"]) <= z1]
    print(f"  place_vardvik: no plot is tagged yet (vardvik_layout.py has not run): collecting {len(loose)} untagged plots")
    return loose, True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--world", default=os.path.join(pl.DATA_WORLD, "World.json"))
    ap.add_argument("--data", default=pl.DATA_WORLD, help="folder with the heightmap, masks, Hunt.json")
    ap.add_argument("--out", default=None, help="folder for Settlements.json and previews (default: --world's folder)")
    ap.add_argument("--res", type=int, default=8129)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--dry-run", action="store_true", help="lay out and report, write nothing")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated settlement ids to preview (all are still laid out)")
    args = ap.parse_args()
    t0 = time.time()
    out_dir = args.out or os.path.dirname(os.path.abspath(args.world))

    world = pl.load_json(args.world)
    village = world.get("village", [])
    before = len(village)
    village = [p for p in village if p.get("by") != TOOL]
    removed = before - len(village)
    world["village"] = village

    ctx = Ctx()
    ctx.T = pl.Terrain(world, args.data, args.res)
    ctx.kit = pl.Kit()
    ctx.isles = pl.islands(world)
    ctx.camps, ctx.roads, hunt_camps = pl.hunt_keepouts(args.data)
    ctx.index = pl.BoxIndex()
    for p in village:
        ctx.index.add(pl.plot_box(p, ctx.kit), "wall" if p.get("role") == "wall" else (p.get("role") or "house"))
    missing_norse = [m for m in pl.BUILTIN_FOOTPRINTS if m not in ctx.kit.sources]
    if missing_norse:
        print(f"settlements.py: {len(missing_norse)} Norse kit meshes have no stats yet (kit_norse_stats.json): built-in footprints")
    print(f"settlements.py: {len(village)} plots kept ({removed} of ours removed), "
          f"heightmap {args.res}{' + TerrainPatches.json' if ctx.T.patch.ops else ''}")

    records = {}
    sites = {}
    # Varðvík: collected, not laid out
    vidx, loose = collect_vardvik(ctx, village)
    vplots = [village[i] for i in vidx]
    vc = None
    for p in vplots:
        if p.get("landmark") == "place_naust_torg":
            vc = (float(p["x"]), float(p["z"]))
    if vc is None:
        squares = [p for p in vplots if p.get("kind") == "square"]
        if squares:
            sq = min(squares, key=lambda p: math.hypot(float(p["x"]) - NAUST_TORG[0], float(p["z"]) - NAUST_TORG[1]))
            vc = (float(sq["x"]), float(sq["z"]))
        else:
            vc = NAUST_TORG
    vpl = []
    for p in vplots:
        q = dict(p)
        q.setdefault("role", ROLE_OF_KIND.get(q.get("kind"), "house"))
        vpl.append(q)
    nodes, links = build_paths(ctx.T, ctx.kit, vpl)
    records["place_vardvik"] = settlement_record(ctx, "place_vardvik", "isle_vardey", "home_port", vc, vidx, vplots,
                                                 "cairn_vardfell", nodes, links, build_boats(ctx.T, ctx.kit, vpl))
    print(f"  place_vardvik: {len(vidx)} plots, {len(nodes)} path nodes")

    # camp_lundr: Hunt.json builds it; we record its centre only
    for hc in hunt_camps:
        if hc.get("id") == "camp_lundr":
            cx, cz = float(hc["centre"][0]), float(hc["centre"][1])
            rec = settlement_record(ctx, "camp_lundr", hc.get("island", "isle_lundr"), "camp", (cx, cz), [], [], "", [], [], [],
                                    min_r=float(hc.get("clearingOuter", 110.0)))
            records["camp_lundr"] = rec
    if "camp_lundr" not in records:
        records["camp_lundr"] = settlement_record(ctx, "camp_lundr", "isle_lundr", "camp", (4230.0, 6962.0), [], [], "", [], [], [],
                                                  min_r=110.0)

    new_plots = []
    taken = []
    for sid, iid, stype, lay, sp, wr in SPECS:
        ctx.current = sid
        isle = pl.island_by_id(ctx.isles, iid)
        if isle is None:
            print(f"settlements.py: island {iid} is not in World.json; {sid} skipped")
            continue
        if sid == "works_ketill":
            px, pz, ph = find_pit(ctx, isle)
            centre = (px, pz)
            print(f"  works_ketill: the pit floor at ({px:.0f}, {pz:.0f}) h {ph:.0f} m")
        elif sid == "place_ketilshofn":
            centre = HARBOUR_PAD
        elif sp == "top":
            g = ctx.T.window_around(isle["x"], isle["z"], isle["r"], stride=1)
            sl = g.slope()
            hh = np.where(sl < 0.25, g.h, -1e9)
            j, i = np.unravel_index(int(np.argmax(hh)), hh.shape)
            centre = (float(g.xs()[i]), float(g.zs()[j]))
        else:
            centre = choose_site(ctx, isle, avoid=taken, name=sid, **sp)
        taken.append((centre[0], centre[1], 1200.0))
        rng = stable_rng(args.seed, sid)
        site = Site(ctx, isle, centre[0], centre[1], wr)
        lay(site, rng, centre)
        # The centre is the settlement's heart (DragonPlacesCore.h: the main square or the camp fire): the
        # square when there is one, the pit and the harbour pad where the story fixed them, else the
        # middle of its buildings (the site search only said where room was).
        squares = [p for p in site.plots if p["role"] == "square"]
        built = [p for p in site.plots if p["role"] not in ("wall", "cairn", "rack", "boatshed")]
        if squares:
            centre = (squares[0]["x"], squares[0]["z"])
        elif sid not in ("works_ketill", "place_ketilshofn") and built:
            mx = sum(p["x"] for p in built) / len(built)
            mz = sum(p["z"] for p in built) / len(built)
            centre = (mx, mz)
        base = len(village) + len(new_plots)
        idx = list(range(base, base + len(site.plots)))
        new_plots.extend(site.plots)
        cairn_plots = [p for p in site.plots if p["role"] == "cairn"]
        cid = cairn_id_for(sid) if cairn_plots else ""
        nodes, links = build_paths(ctx.T, ctx.kit, site.plots)
        boats = build_boats(ctx.T, ctx.kit, site.plots)
        if not boats and stype in ("farmstead", "camp", "croft", "gaelic", "hamlet", "market") and sid != "camp_varpa":
            # a beach for the færing even without a naust (M5 puts boats there)
            bx, bz = shore_anchor(site, centre)
            if float(ctx.T.height(bx, bz)) < 4.0 and math.hypot(bx - centre[0], bz - centre[1]) < 900.0:
                ux, uz = site.to_sea(bx, bz)
                for dd in np.arange(2.0, 60.0, 2.0) if (ux or uz) else ():
                    if float(ctx.T.height(bx + ux * dd, bz + uz * dd)) < ctx.T.sea_level - 0.3:
                        boats.append([pl.r1(bx + ux * (dd + 3.0)), pl.r1(bz + uz * (dd + 3.0)),
                                      pl.r3(pl.place_yaw_for_facing(ux, uz))])
                        break
        records[sid] = settlement_record(ctx, sid, iid, stype, centre, idx, site.plots, cid, nodes, links, boats)
        sites[sid] = site
        roles = {}
        for p in site.plots:
            roles[p["role"]] = roles.get(p["role"], 0) + 1
        print(f"  {sid}: centre ({centre[0]:.0f}, {centre[1]:.0f}) h {records[sid]['h']:.0f}, {len(site.plots)} plots "
              f"{dict(sorted(roles.items()))}, r {records[sid]['r']:.0f} m, {len(nodes)} path nodes, {len(boats)} boats")

    world["village"] = village + new_plots
    doc = {"version": 1, "tool": TOOL, "seed": args.seed,
           "settlements": [records[s] for s in ORDER if s in records]}
    elapsed = time.time() - t0
    print(f"settlements.py: {len(doc['settlements'])} settlements, {len(new_plots)} plots appended "
          f"(village {len(world['village'])}), {elapsed:.1f} s")
    if args.dry_run:
        print("settlements.py: --dry-run, nothing written")
    else:
        os.makedirs(out_dir, exist_ok=True)
        pl.save_json(os.path.join(out_dir, "Settlements.json"), doc)
        pl.save_json(args.world, world, compact=True)
        print(f"settlements.py: wrote {os.path.join(out_dir, 'Settlements.json')} and {args.world}")
    if args.preview:
        only = set(s for s in args.only.split(",") if s)
        pdir = os.path.join(out_dir, "SettlementsPreview")
        os.makedirs(pdir, exist_ok=True)
        for rec in doc["settlements"]:
            if only and rec["id"] not in only:
                continue
            if not rec["plots"] and rec["id"] != "camp_lundr":
                continue
            preview(ctx, world, rec, os.path.join(pdir, rec["id"] + ".png"))
        print(f"settlements.py: previews in {pdir}")


def preview(ctx, world, rec, path, px=1024):
    """Top-down: hillshade, contours every 10 m, footprints by role, paths, boats, cairn, centre and radius."""
    T = ctx.T
    cx, cz = rec["x"], rec["z"]
    half = max(120.0, min(1300.0, rec["r"] + 30.0))
    g = T.window_around(cx, cz, half)
    rgb = pl.terrain_rgb(g.h, g.step)
    c = (np.floor(g.h / 10) != np.floor(np.roll(g.h, 1, 0) / 10)) | (np.floor(g.h / 10) != np.floor(np.roll(g.h, 1, 1) / 10))
    rgb[c] *= 0.75
    fo = T.forest_at(*g.coords())
    rgb = rgb * (1 - 0.35 * fo[..., None]) + np.array([0.1, 0.3, 0.12]) * 0.35 * fo[..., None]
    lake = T.lake_at(*g.coords()) > 0.5
    rgb[lake] = (0.3, 0.5, 0.8)
    im = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).resize((px, px), Image.BILINEAR)
    d = ImageDraw.Draw(im)
    x0, z0 = g.x0, g.z0
    span = g.step * (g.h.shape[1] - 1)
    sc = px / span

    def P(x, z):
        return ((x - x0) * sc, (z - z0) * sc)

    nodes = rec["paths"]["nodes"]
    for a, b in rec["paths"]["links"]:
        d.line([P(nodes[a][0], nodes[a][1]), P(nodes[b][0], nodes[b][1])], fill=(245, 235, 200), width=2)
    for k in rec["plots"]:
        p = world["village"][k]
        b = pl.plot_box(p, ctx.kit)
        col = PREVIEW_COLOURS.get(p.get("role", "house"), (255, 0, 255))
        d.polygon([P(*q) for q in pl.box_corners(b)], fill=col, outline=(0, 0, 0))
        dx, dz = door_point(p, ctx.kit, 0.0)
        d.ellipse([P(dx, dz)[0] - 2, P(dx, dz)[1] - 2, P(dx, dz)[0] + 2, P(dx, dz)[1] + 2], fill=(255, 255, 255))
        if p.get("landmark"):
            q = P(p["x"], p["z"])
            d.ellipse([q[0] - 9, q[1] - 9, q[0] + 9, q[1] + 9], outline=(255, 60, 200), width=3)
            d.text((q[0] + 10, q[1] - 6), p["landmark"], fill=(255, 255, 255))
    for bx, bz, _ in rec["boats"]:
        q = P(bx, bz)
        d.ellipse([q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4], fill=(255, 200, 0), outline=(0, 0, 0))
    q = P(cx, cz)
    d.line([q[0] - 8, q[1], q[0] + 8, q[1]], fill=(255, 0, 0), width=2)
    d.line([q[0], q[1] - 8, q[0], q[1] + 8], fill=(255, 0, 0), width=2)
    r = rec["r"] * sc
    d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], outline=(255, 80, 80))
    # 100 m scale bar
    d.rectangle([20, px - 30, 20 + 100 * sc, px - 24], fill=(255, 255, 255))
    d.text((20, px - 48), f"{rec['id']}  {len(rec['plots'])} plots  100 m", fill=(255, 255, 255))
    im.save(path)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
hunt_sites.py - M6b's hunt sites from the baked world (ROADMAP M6 "Data/World/Hunt.json (the full beacon graph ...) via
Tools/WorldBake/hunt_sites.py"; Docs/Design/IMPL_M6.md §11-§13). Reads the game's heightmap (Heightmap_8129.r16 through
places_lib, never written), Places.json and World.json's village plots, and writes:

  Data/Sites/ketill.json       the Kettle at night (Ch IV): the spiral road coiling from the north rim to the works on the pit
                               floor and its 16 braziers, the rim crag he perches on (NNE), the three marks (the Great Mew, the
                               mews, Bersi's pen), the tar-boilers by the rope-walks and their smoke, the pit's fog, the
                               tribute gyrfalcons on their blocks, the stick-chart in Hettuskáli's porch, the austringers'
                               places, and the camp_ketill crew (watch posts on the road with torches, crew at the Great Mew)
  Data/Sites/hagey_lure.json   the lure (Ch V): the bay on Hagey's south shore the gannets dive into, the seal pup on the strand
                               inside the staked net-ring, the fleyg-frames in the dunes behind it, the herring boats idling in
                               a crescent, the drop-net spars over the boil-sites the wall has logged, the skerry field, and
                               Gormlaith's croft
  Data/World/Hunt.json         + "beacons": the relay posts (Hestr, Steðji, Varpa, Ketill's north rim and the rest of the
                               Tíund's chain) with edges where two pyres see each other (< 12 km, the line clear of the ground)

    python3 Tools/WorldBake/hunt_sites.py [--check]
    python3 Tools/WorldBake/hunt_sites.py --m8 [--check]   M8a: Data/Sites/fuglabjarg.json and myrey.json only (Ch VI)

Positions are UE metres (x east, y south = web z) like every Data/Sites file; heights are the ground (the game snaps).
Deterministic: the same bake gives the same files.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import places_lib as PL  # noqa: E402

ROOT = PL.ROOT
SITES = os.path.join(ROOT, "Data", "Sites")
HUNT = os.path.join(ROOT, "Data", "World", "Hunt.json")


def r1(v):
    return round(float(v), 1)


class World:
    def __init__(self):
        self.w = PL.load_json(os.path.join(PL.DATA_WORLD, "World.json"))
        self.T = PL.Terrain(self.w)
        self.places = {p["id"]: p for p in PL.load_json(os.path.join(PL.DATA_WORLD, "Places.json"))["places"]}

    def h(self, x, y):
        return float(self.T.height(x, y))

    def water(self, x, y):
        return self.h(x, y) < 0.3 or float(self.T.lake_at(x, y)) > 0.5

    def top_near(self, x, y, r=40.0, step=4.0):
        best = (self.h(x, y), x, y)
        for dx in np.arange(-r, r + 0.1, step):
            for dy in np.arange(-r, r + 0.1, step):
                if dx * dx + dy * dy > r * r:
                    continue
                hh = self.h(x + dx, y + dy)
                if hh > best[0]:
                    best = (hh, x + dx, y + dy)
        return best

    def slope(self, x, y, d=4.0):
        gx = (self.h(x + d, y) - self.h(x - d, y)) / (2 * d)
        gy = (self.h(x, y + d) - self.h(x, y - d)) / (2 * d)
        return math.hypot(gx, gy)

    def line_clear(self, a, b, step=40.0):
        """Two pyres see each other: the straight line from fire to fire stays above the ground (+2 m)."""
        L = math.dist(a[:2], b[:2])
        n = max(2, int(L / step))
        for i in range(1, n):
            t = i / n
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            z = a[2] + (b[2] - a[2]) * t
            # the earth's curve over 12 km is ~11 m at the middle: allow for it
            bulge = (L * t) * (L * (1 - t)) / (2 * 6371000.0)
            if self.h(x, y) + bulge + 2.0 > z:
                return False
        return True


# --- Ketill ---------------------------------------------------------------------------------------------------------

def ketill(W):
    pit = (13065.0, 17110.0)
    floor_h = W.h(*pit)
    # the rim crag he perches on: the highest ground on the north-north-east rim (bearing 10-40 deg from the pit centre,
    # 380-560 m out)
    best = None
    for b in np.arange(5.0, 45.0, 2.5):
        a = math.radians(b)
        for r in np.arange(360.0, 580.0, 10.0):
            x, y = pit[0] + math.sin(a) * r, pit[1] - math.cos(a) * r
            hh = W.h(x, y)
            if best is None or hh > best[0]:
                best = (hh, x, y)
    rim = (best[1], best[2])
    # the spiral road: from just inside the rim crag, coiling down round the pit's walls (counter-clockwise from above:
    # east, south, west) at a road's gradient, to the works on the floor. Each point keeps to the slope's contour band
    # the gradient asks for (searched along the ray from the pit's centre).
    road = []
    ang0 = math.atan2(rim[0] - pit[0], -(rim[1] - pit[1]))   # compass bearing of the rim from the pit
    start_h = W.h(*rim) - 12.0
    turns = -125.0 / 360.0  # west round the north wall to the west wall (the bowl is open to the sea at Sundit, south-west;
                            # the pit lake lies south of the works): the road never meets water
    n = 120
    total_drop = start_h - (floor_h + 24.0)
    for i in range(n + 1):
        t = i / n
        bear = ang0 + 2 * math.pi * turns * t
        want = start_h - total_drop * (t ** 0.9)
        # along the ray, inside the rim (the highest ground on the ray within 600 m), the radius whose ground is nearest the
        # wanted height; a ray that meets water before the rim (Sundit, the pit lake) is skipped: the road goes round
        rim_r, rim_h = 0.0, -1e9
        wet = False
        for r in np.arange(40.0, 600.0, 8.0):
            x, y = pit[0] + math.sin(bear) * r, pit[1] - math.cos(bear) * r
            if W.h(x, y) < 3.0:
                wet = True
                break
            hh = W.h(x, y)
            if hh > rim_h:
                rim_h, rim_r = hh, r
        if wet:
            continue
        bestr, bestd = None, 1e9
        for r in np.arange(60.0, rim_r - 15.0, 4.0):
            x, y = pit[0] + math.sin(bear) * r, pit[1] - math.cos(bear) * r
            if W.water(x, y):
                continue
            d = abs(W.h(x, y) - want)
            if d < bestd:
                bestd, bestr = d, r
        if bestr is None:
            continue
        # smooth the radius against the last point (a road does not zigzag)
        if road:
            lr = road[-1][3]
            bestr = 0.6 * bestr + 0.4 * lr
        x, y = pit[0] + math.sin(bear) * bestr, pit[1] - math.cos(bear) * bestr
        road.append((x, y, W.h(x, y), bestr))
    # the last leg across the floor to the works, walked in short steps
    works = (13078.0, 17067.0)
    lx, ly = road[-1][0], road[-1][1]
    for k in range(1, 9):
        t = k / 8.0
        x, y = lx + (works[0] - lx) * t, ly + (works[1] - ly) * t
        road.append((x, y, W.h(x, y), 0.0))
    pts = [(r1(x), r1(y)) for (x, y, h, r) in road]
    # 16 braziers evenly along it (by length), a step off the road's outer edge
    cum = [0.0]
    for i in range(1, len(road)):
        cum.append(cum[-1] + math.dist(road[i - 1][:2], road[i][:2]))
    L = cum[-1]
    braziers = []
    for k in range(16):
        s = L * (k + 0.5) / 16
        j = next(i for i in range(1, len(cum)) if cum[i] >= s)
        f = (s - cum[j - 1]) / max(1e-6, cum[j] - cum[j - 1])
        x = road[j - 1][0] + (road[j][0] - road[j - 1][0]) * f
        y = road[j - 1][1] + (road[j][1] - road[j - 1][1]) * f
        dx, dy = x - pit[0], y - pit[1]
        dl = math.hypot(dx, dy) or 1.0
        braziers.append({"id": "ketill_brazier_%02d" % (k + 1), "x": r1(x + dx / dl * 3.5), "y": r1(y + dy / dl * 3.5)})
    # the marks
    gm = W.places["place_great_mew"]
    marks = {"great_mew": [r1(gm["x"]), r1(gm["z"])], "mews": [13072.0, 17030.0], "bear_pen": [13118.0, 17098.0]}
    # the tar-boilers: beside each rope-walk's far end (plots 422, 423), smoke plumes over the rope-walks
    vil = W.w["village"]
    tar = []
    for i in (422, 423):
        p = vil[i]
        yaw = -p["yaw"]
        ex = p["x"] + math.cos(yaw) * 26.0 + math.sin(yaw) * 6.0
        ey = p["z"] + math.sin(yaw) * 26.0 - math.cos(yaw) * 6.0
        tar.append({"id": "ketill_tar_%d" % (len(tar) + 1), "x": r1(ex), "y": r1(ey), "smokeR": 28.0, "smokeTop": 70.0})
    hall = W.places["place_hettuskali"]
    site = {
        "_note": "Ketill, the Kettle (STORY_BIBLE §6.7, §8 IV; ROADMAP M6 'the Ketill site kit'; IMPL_M6 §11). Written by "
                 "Tools/WorldBake/hunt_sites.py from the bake (do not hand-edit the generated parts; the 'authored' block is copied "
                 "through). UE metres. The works on the pit floor (Hettuskáli at the harbour knoll, the six mews, the Great Mew, the "
                 "rope-walks, the sling frames, the net racks) are World.json's works_ketill plots (M3); this file adds the night's "
                 "pieces: the spiral road from the NNE rim crag to the works with its 16 braziers, the marks, the tar-boilers and "
                 "their smoke, the pit's fog, Bersi's pen, the tribute falcons on blocks, the stick-chart, and camp_ketill's crew.",
        "format": 1,
        "id": "ketill",
        "pit": [r1(pit[0]), r1(pit[1])],
        "pitFloorH": r1(floor_h),
        "rimNne": [r1(rim[0]), r1(rim[1])],
        "rimNneH": r1(best[0]),
        "road": pts,
        "braziers": braziers,
        "marks": marks,
        "tar": tar,
        "fog": {"x": r1(pit[0]), "y": r1(pit[1] - 40.0), "r": 560.0, "top": r1(floor_h + 85.0)},
        "hall": [r1(hall["x"]), r1(hall["z"])],
        "hallYaw": r1(-math.degrees(W.w["village"][414]["yaw"]) + 90.0),
        "hallFloorH": r1(W.w["village"][414]["h"] - W.w["village"][414].get("sink", 0.35)),
    }
    return site


KETILL_AUTHORED = {
    "_authored": "Hand-placed: the pen, the falcons' blocks, the chart, the austringers and the crew (relative to the works).",
    "bearPen": {"x": 13118.0, "y": 17098.0, "yaw": 30.0, "bersi": [13117.0, 17097.0], "bersiYaw": 205.0},
    "blocks": [[13068.0, 17026.0], [13071.5, 17025.0], [13075.0, 17024.0], [13066.0, 17030.5], [13078.0, 17028.0]],
    "chart": {"local": [2.2, -3.5], "_note": "on the porch's set-back wall, in the hall's own frame (x out of the porch, y along it)"},
    "ylva": [13080.0, 17037.0],
    "ragnfridr": [13076.0, 17034.0],
    "crew": [
        {"id": "ketill_watch_1", "role": "watch", "on": "road", "at": 0.18, "torch": True},
        {"id": "ketill_watch_2", "role": "watch", "on": "road", "at": 0.42, "torch": True},
        {"id": "ketill_watch_3", "role": "watch", "on": "road", "at": 0.66, "torch": True},
        {"id": "ketill_horn", "role": "hornman", "on": "road", "at": 0.86, "torch": True},
        {"id": "ketill_wright_1", "role": "crew", "on": "mark", "mark": "great_mew", "dx": -5.0, "dy": 9.0, "torch": True},
        {"id": "ketill_wright_2", "role": "crew", "on": "mark", "mark": "great_mew", "dx": 6.0, "dy": 10.0, "torch": False},
        {"id": "ketill_wright_3", "role": "crew", "on": "mark", "mark": "great_mew", "dx": 9.0, "dy": -4.0, "torch": True},
        {"id": "ketill_keeper", "role": "crew", "on": "mark", "mark": "bear_pen", "dx": -9.0, "dy": -6.0, "torch": True},
        {"id": "ketill_roper", "role": "crew", "on": "tar", "tar": 0, "dx": 3.0, "dy": 2.0, "torch": False},
        {"id": "ketill_leader", "role": "lagleader", "on": "mark", "mark": "mews", "dx": -10.0, "dy": 6.0, "torch": True},
    ],
}


# --- Hagey ----------------------------------------------------------------------------------------------------------

def hagey(W):
    # the bay: Hagey's own landing on its south shore below the crofts (Settlements.json place_hagey's boats; the
    # only low strand the isle has: its other shores are cliff), a strand with rough ground rising behind it. Gormlaith's
    # household watches from the crofts above. Score shore cells by gentleness inland and openness to the sea.
    best = None
    for x in np.arange(-3000.0, -2100.0, 20.0):
        for y in np.arange(10800.0, 11300.0, 20.0):
            hh = W.h(x, y)
            if not (0.4 < hh < 2.5):
                continue
            # the sea within 60 m one way, land rising gently the other
            dirs = [(math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
            sea = [d for d in dirs if W.h(x + d[0] * 60, y + d[1] * 60) < -1.5]
            if len(sea) < 3:
                continue
            sx = sum(d[0] for d in sea) / len(sea)
            sy = sum(d[1] for d in sea) / len(sea)
            sl = math.hypot(sx, sy) or 1.0
            sx, sy = sx / sl, sy / sl
            inland = [W.h(x - sx * k, y - sy * k) for k in (30, 60, 90, 120)]
            if min(inland) < 0.5:
                continue
            grade = (inland[-1] - hh) / 120.0
            if grade > 0.2:
                continue
            # prefer facing the open sea south and a deep approach
            face = sy
            depth = -W.h(x + sx * 200, y + sy * 200)
            score = face * 2.0 + min(depth, 12.0) * 0.1 - grade * 8.0
            if best is None or score > best[0]:
                best = (score, x, y, sx, sy, grade)
    if best is None:
        raise SystemExit("hunt_sites: no gentle bay found on Hagey")
    _, bx, by, sx, sy, grade = best
    px, py = -sy, sx                                  # along the shore
    pup = (bx - sx * 8.0, by - sy * 8.0)              # on the strand, above the wrack
    stake = (pup[0] - sx * 3.5, pup[1] - sy * 3.5)
    # the fleyg-frames in the dunes behind, three along the shore 70-110 m inland, facing the sea
    frames = []
    for k, off in enumerate((-70.0, 0.0, 70.0)):
        fx, fy = bx - sx * (85.0 + 12.0 * (k % 2)) + px * off, by - sy * (85.0 + 12.0 * (k % 2)) + py * off
        yaw = math.degrees(math.atan2(sy, sx))
        frames.append({"id": "hagey_frame_%d" % (k + 1), "x": r1(fx), "y": r1(fy), "yaw": r1(yaw)})
    # the boil the gannets dive on: 140 m out; the boats idle in a crescent 260 m out with no nets out
    boil = (bx + sx * 140.0, by + sy * 140.0)
    boats = []
    for k in range(5):
        a = math.radians(-50 + 25 * k)
        ca, sa = math.cos(a), math.sin(a)
        dx, dy = sx * ca - sy * sa, sx * sa + sy * ca
        boats.append([r1(boil[0] + dx * 150.0), r1(boil[1] + dy * 150.0)])
    # the drop-nets over the boil-sites the wall logged: Síldargrunn (Ch I's shoal) and the Hagey boil's edge
    sild = W.places["place_sildargrunn"]
    drop = [{"id": "drop_sildargrunn_a", "x": r1(sild["x"] - 30.0), "y": r1(sild["z"] + 10.0), "yaw": 20.0},
            {"id": "drop_sildargrunn_b", "x": r1(sild["x"] + 40.0), "y": r1(sild["z"] - 35.0), "yaw": 65.0},
            {"id": "drop_hagey_boil", "x": r1(boil[0] + sx * 40.0), "y": r1(boil[1] + sy * 40.0), "yaw": r1(math.degrees(math.atan2(sy, sx)))}]
    # the skerry field: shallow reefs where the knarrs cannot follow (depth 0.3-2.5 m), searched within 4 km of the bay
    sk = None
    for x in np.arange(bx - 4000.0, bx + 4000.0, 50.0):
        for y in np.arange(by - 4000.0, by + 4000.0, 50.0):
            hh = W.h(x, y)
            if -2.5 < hh < -0.3:
                n = sum(1 for dx in (-60, 0, 60) for dy in (-60, 0, 60) if -2.8 < W.h(x + dx, y + dy) < 0.5)
                d = math.hypot(x - bx, y - by)
                s = n - d / 1500.0
                if n >= 6 and (sk is None or s > sk[0]):
                    sk = (s, x, y)
    croft = W.places["place_gormlaith_house"]
    site = {
        "_note": "The lure on Hagey (STORY_BIBLE §8 V; ROADMAP M6; IMPL_M6 §16). Written by Tools/WorldBake/hunt_sites.py from the "
                 "bake: the gentlest strand on Hagey's south-east shore facing Hestr, the seal pup tethered on it inside a net "
                 "staked under the surface (the ring), three fleyg-frames hidden in the dunes behind, the boil the gannets dive on, "
                 "the herring boats idling in a crescent with no nets out, the drop-nets over the logged boil-sites, the skerry "
                 "field where knarrs cannot follow, Gormlaith's croft. The pup is a lure and is never hurt; the counter is to cut "
                 "its tether from the ring's edge.",
        "format": 1,
        "id": "hagey_lure",
        "bay": [r1(bx), r1(by)],
        "seaDir": [round(sx, 3), round(sy, 3)],
        "strandGrade": round(grade, 3),
        "pup": [r1(pup[0]), r1(pup[1])],
        "pupYaw": r1(math.degrees(math.atan2(sy, sx))),
        "stake": [r1(stake[0]), r1(stake[1])],
        "ring": {"x": r1(pup[0] + sx * 22.0), "y": r1(pup[1] + sy * 22.0), "r": 38.0},
        "frames": frames,
        "boil": [r1(boil[0]), r1(boil[1])],
        "boats": boats,
        "dropNets": drop,
        "skerries": [r1(sk[1]), r1(sk[2])] if sk else [r1(bx + sx * 1500), r1(by + sy * 1500)],
        "croft": [r1(croft["x"]), r1(croft["z"])],
        "witness": [r1(croft["x"] + 14.0), r1(croft["z"] - 12.0)],
    }
    return site


# --- the beacon relay -------------------------------------------------------------------------------------------------

def beacons(W, ket):
    def post(pid, island, x, y, fire_above, owl=False, end=False, top=True):
        if top:
            hh, x, y = W.top_near(x, y, 45.0, 3.0)
        else:
            hh = W.h(x, y)
        return {"id": pid, "island": island, "x": r1(x), "y": r1(y), "z": r1(hh + fire_above), "owl": owl, "end": end}
    P = W.places
    posts = [
        post("beacon_hestr", "isle_hagey", P["stack_hestr"]["x"], P["stack_hestr"]["z"], 5.2),
        post("beacon_stedji", "isle_varpa", P["stack_stedji"]["x"], P["stack_stedji"]["z"], 5.2),
        post("beacon_varpa", "isle_varpa", P["cairn_varpa"]["x"], P["cairn_varpa"]["z"], 5.2, top=False),
        post("beacon_ketill", "isle_ketill", ket["rimNne"][0], ket["rimNne"][1] - 6.0, 5.2, owl=True, end=True),
        post("beacon_lundr", "isle_lundr", 4442.0, 6262.0, 5.2),
        post("beacon_hagey", "isle_hagey", P["cairn_hagey"]["x"], P["cairn_hagey"]["z"], 5.2, top=False),
    ]
    for p in posts:
        p["next"] = []
    for i in range(len(posts)):
        for j in range(i + 1, len(posts)):
            a, b = posts[i], posts[j]
            A, B = (a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"])
            if math.dist(A[:2], B[:2]) <= 12000.0 and W.line_clear(A, B):
                a["next"].append(b["id"])
                b["next"].append(a["id"])
    return posts


# --- M8a: Mýrey and Fuglabjarg (Ch VI) ------------------------------------------------------------------------------

def _face_station(W, y, depth, x0=-5300.0, x1=-3800.0):
    """A rope station on Fuglabjarg's east face at latitude y: the sheer edge (the last high ground before the sea within
    30 m), the anchor at the top of the sheer part (the highest ground within 70 m west of the edge), and the hang point
    `depth` metres under the anchor on the face (1.2 m out from the rock, toward the sea)."""
    edge = None
    for x in np.arange(x0, x1, 2.0):
        if W.h(x, y) > 40 and W.h(x + 30, y) < 0:
            edge = x
    if edge is None:
        return None
    top = max((W.h(edge - d, y), edge - d) for d in np.arange(0.0, 70.0, 2.0))
    ax, ah = top[1], top[0]
    z = ah - depth
    hx = ax
    for x in np.arange(ax, edge + 40.0, 0.5):
        if W.h(x, y) <= z:
            hx = x
            break
    foot = hx
    while W.h(foot, y) > 0.0 and foot < hx + 80:
        foot += 1.0
    return {"anchor": [r1(ax), r1(y), r1(ah)], "hang": [r1(hx + 1.2), r1(y), r1(z)], "foot": [r1(foot), r1(y)]}


def _lip(W, anchor, hang):
    """Where a man's rope comes over the edge: it hangs straight from the top of the sheer face above him, so climb the face
    from the rock behind him (1.2 m west of the hang point) while the ground keeps rising steeply (over 45 degrees), and
    stop where it flattens: the lip (0.25 m proud). The rope runs anchor -> lip over the top, lip -> man down the face."""
    y = hang[1]
    x = hang[0] - 1.2
    steps = 0
    while steps < 400 and W.h(x - 0.5, y) - W.h(x, y) > 0.5 and x > anchor[0]:
        x -= 0.5
        steps += 1
    return [r1(x), r1(y), r1(W.h(x, y) + 0.25)]


def fuglabjarg(W):
    # the fowlers' stretch of the face: the sheer wall where the second kittiwake colony nests (FindSeaCliffs puts
    # colony_fuglabjarg_2's top at (-4982, -17865), looking east). At 150 m up the face runs as one wall from (-4930, -17875)
    # to (-4895, -17850) (a scan of where the ground drops through 146-160 m going east): four ropes 8 m apart on it, Tóki
    # on the second, and one more on the spur 20 m south. Each man braced 1.2 m off the rock; his anchor on the top of the
    # sheer part (the highest ground within 60 m west).
    def face_at(y, z):
        for x in np.arange(-5010.0, -4850.0, 0.5):
            if W.h(x, y) < z and W.h(x - 1.0, y) >= z and W.h(x - 25.0, y) > z + 15.0:
                return x
        return None
    ropes = []
    for i, (y, z) in enumerate([(-17890.0, 150.0), (-17873.0, 158.0), (-17865.0, 152.0), (-17857.0, 146.0), (-17849.0, 160.0)]):
        x = face_at(y, z)
        if x is None:
            continue
        top = max((W.h(x - d, y), x - d) for d in np.arange(0.0, 60.0, 2.0))
        foot = x
        while W.h(foot, y) > 0.0 and foot < x + 120:
            foot += 1.0
        a, h = [r1(top[1]), r1(y), r1(top[0])], [r1(x + 1.2), r1(y), r1(z)]
        ropes.append({"anchor": a, "lip": _lip(W, a, h), "hang": h, "foot": [r1(foot), r1(y)], "id": "rope_%d" % (i + 1)})
    # Kolbeinn leads from a rope further north and low, over the surf (he swings out with the frame-net; the rope frays
    # over the sharp lip and parts): his fall goes 14 m out into the swell beyond the cliff foot
    kol = _face_station(W, -17800.0, 0.0)
    kol_hang_z = 34.0
    k = _face_station(W, -17800.0, kol["anchor"][2] - kol_hang_z)
    k["id"] = "rope_kolbeinn"
    k["lip"] = _lip(W, k["anchor"], k["hang"])
    fall = [r1(k["foot"][0] + 14.0), r1(-17800.0)]
    # the ledge he can be set down on: the nearest low flat shelf over the sea (a storm beach at the face's foot)
    ledge = [-4670.0, -17666.0]
    ledge_h = W.h(*ledge)
    # the run at surf height along the face's foot, north to south (the storm chase), 45 m out, ending under Kolbeinn's rope
    run = []
    for y in np.arange(-16650.0, -17900.0, -150.0):
        edge = None
        for x in np.arange(-5300.0, -3800.0, 2.0):
            if W.h(x, y) > 40 and W.h(x + 30, y) < 0:
                edge = x
        if edge is not None:
            run.append([r1(edge + 45.0), r1(y)])
    # the fleyg-frames on the cliff top, the harpoon færings and Kolbeinn's crew boat below, the capelin run offshore
    tops = [r["anchor"] for r in ropes]
    frames = [[r1(t[0] - 14.0), r1(t[1] + 6.0)] for t in tops[::2]]
    return {
        "_note": "Fuglabjarg (STORY_BIBLE §8 VI beats 1-6; ROADMAP M8; IMPL_M8 §3). Written by Tools/WorldBake/hunt_sites.py --m8 from the "
                 "bake: the fowlers' ropes down the sheer east face (anchor on the top of the sheer part, the man braced on the face at "
                 "'hang', 1.2 m off the rock), Tóki on rope_3 (he will not swing), Kolbeinn's rope further north over the surf and where "
                 "he falls (14 m out past the cliff foot), the low ledge he can be set down on, the surf-height run along the face for "
                 "the storm chase, the fleyg-frames on the top, the crew boat, the capelin run offshore and the net-sinker's ledge. "
                 "Positions are UE metres (x east, y south); z is metres above the sea.",
        "format": 1,
        "id": "fuglabjarg",
        "ropes": ropes,
        "toki": "rope_3",
        "kolbeinn": k,
        "fall": fall,
        "ledge": [r1(ledge[0]), r1(ledge[1]), r1(ledge_h)],
        "sinker": [r1(ledge[0] + 4.0), r1(ledge[1] - 3.0)],
        "boat": [r1(k["foot"][0] + 70.0), r1(-17790.0)],
        "faerings": [[r1(k["foot"][0] + 160.0), -17950.0], [r1(k["foot"][0] + 190.0), -17600.0]],
        "frames": frames,
        "capelin": [r1(k["foot"][0] + 260.0), -17850.0],
        "run": run,
        "stormFrom": [-9000.0, -17850.0],
    }


def myrey(W):
    # the cliff-ledge above Mýrey's peat banks (the best ledge on the isle with a sheer drop on its sea side and gentle
    # ground behind: scored in the M8a pass, (-7000, -11340)), the turf-cutters on the banks behind it with their
    # tar-brands, the heather grid (16 x 16 cells of 64 m) round it with each cell's fuel and wetness from the ground
    # (sea and lakes 0; cliff and scree 0.1; low wet flats by the shore a bog: fuel 0.25 wet 0.85; heather 1.0), and
    # the turf-cutters' huts (the "turf roofs" the fire must not reach) downhill inland
    lx, ly = -7000.0, -11340.0
    lh = W.h(lx, ly)
    # the drop's direction (toward the sea) and inland
    drops = [(lh - W.h(lx + math.cos(a) * 35, ly + math.sin(a) * 35), a) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
    d, a = max(drops)
    sx, sy = math.cos(a), math.sin(a)
    ix, iy = -sx, -sy
    cutters = []
    for k, (fw, side) in enumerate([(34.0, -16.0), (38.0, 3.0), (31.0, 19.0)]):
        cx = lx + ix * fw + (-iy) * side
        cy = ly + iy * fw + ix * side
        cutters.append([r1(cx), r1(cy)])
    # the ring of first fires round him (the tar-brands): three points 16-22 m inland of the ledge
    brands = [[r1(lx + ix * 18 + (-iy) * s), r1(ly + iy * 18 + ix * s)] for s in (-20.0, 0.0, 20.0)]
    cell = 64.0
    n = 16
    ox = r1(lx + ix * 400.0 - n * cell / 2)
    oy = r1(ly + iy * 400.0 - n * cell / 2)
    fuel, wet = [], []
    for j in range(n):
        frow, wrow = [], []
        for i in range(n):
            x = ox + (i + 0.5) * cell
            y = oy + (j + 0.5) * cell
            hh = W.h(x, y)
            sl = W.slope(x, y)
            if W.water(x, y):
                f, w = 0.0, 1.0
            elif sl > 0.9:
                f, w = 0.1, 0.1
            elif hh < 8.0 and sl < 0.12:
                f, w = 0.25, 0.85
            else:
                f, w = 1.0, 0.05
            frow.append(f)
            wrow.append(w)
        fuel.append(frow)
        wet.append(wrow)
    # the huts: the burnable cell furthest inland in the grid that is not bog (the fire runs toward them with the wind
    # the story sets: blowing inland)
    best = None
    for j in range(n):
        for i in range(n):
            if fuel[j][i] < 0.9:
                continue
            x = ox + (i + 0.5) * cell
            y = oy + (j + 0.5) * cell
            along = (x - lx) * ix + (y - ly) * iy
            if 380.0 < along < 560.0:
                sc = -abs((x - lx) * (-iy) + (y - ly) * ix)
                if best is None or sc > best[0]:
                    best = (sc, x, y)
    roofs = [r1(best[1]), r1(best[2])] if best else [r1(lx + ix * 450), r1(ly + iy * 450)]
    return {
        "_note": "Mýrey (STORY_BIBLE §8 VI beat 0, §9 'Put out a heather fire'; ROADMAP M8; IMPL_M8 §2). Written by "
                 "Tools/WorldBake/hunt_sites.py --m8 from the bake: the cliff-ledge he lands on (a sheer drop to the sea on its "
                 "seaward side, 'seaDir'), the turf-cutters on the peat banks behind it, where their tar-brands light the heather, "
                 "the heather grid (DragonCore::Fire, 64 m cells: fuel 1 heather, 0.25 bog (wet 0.85), 0.1 rock, 0 water) and "
                 "the turf-cutters' huts the fire must not reach ('roofs'). Positions are UE metres (x east, y south).",
        "format": 1,
        "id": "myrey",
        "ledge": [r1(lx), r1(ly), r1(lh)],
        "seaDir": [round(sx, 3), round(sy, 3)],
        "drop": r1(d),
        "cutters": cutters,
        "brands": brands,
        "roofs": roofs,
        "grid": {"origin": [ox, oy], "cell": cell, "nx": n, "ny": n, "fuel": fuel, "wet": wet},
        "wind": [round(ix * 7.0, 2), round(iy * 7.0, 2)],
    }


def main():
    W = World()
    if "--m8" in sys.argv:
        # M8a: only the two Ch VI sites (the M6b files above are left as they are)
        fug = fuglabjarg(W)
        myr = myrey(W)
        print("fuglabjarg: %d ropes, kolbeinn hang %s fall %s, ledge %s, run %d points" % (len(fug["ropes"]), fug["kolbeinn"]["hang"], fug["fall"], fug["ledge"], len(fug["run"])))
        g = myr["grid"]
        burn = sum(1 for row in g["fuel"] for f in row if f >= 0.9)
        print("myrey: ledge %s drop %.0f m, roofs %s, grid %dx%d at %s: %d heather cells" % (myr["ledge"], myr["drop"], myr["roofs"], g["nx"], g["ny"], g["origin"], burn))
        if "--check" in sys.argv:
            return
        os.makedirs(SITES, exist_ok=True)
        for name, data in (("fuglabjarg", fug), ("myrey", myr)):
            with open(os.path.join(SITES, name + ".json"), "w") as f:
                json.dump(data, f, indent=1, ensure_ascii=False)
                f.write("\n")
        print("wrote Data/Sites/fuglabjarg.json, Data/Sites/myrey.json")
        return
    ket = ketill(W)
    ket["authored"] = KETILL_AUTHORED
    hag = hagey(W)
    posts = beacons(W, ket)
    chain = ["beacon_hestr", "beacon_stedji", "beacon_varpa", "beacon_ketill"]
    by = {p["id"]: p for p in posts}
    broken = [(a, b) for a, b in zip(chain, chain[1:]) if b not in by[a]["next"]]
    print("ketill: rim NNE %s (%.0f m), road %d points %.0f m drop, 16 braziers, fog top %.0f m" % (
        ket["rimNne"], ket["rimNneH"], len(ket["road"]), ket["rimNneH"] - ket["pitFloorH"], ket["fog"]["top"]))
    print("hagey: bay %s grade %.3f, pup %s, frames %d, skerries %s" % (hag["bay"], hag["strandGrade"], hag["pup"], len(hag["frames"]), hag["skerries"]))
    for p in posts:
        print("beacon %-15s (%7.0f, %7.0f, %5.1f) -> %s" % (p["id"], p["x"], p["y"], p["z"], ", ".join(p["next"])))
    if broken:
        print("WARNING: the story chain is broken at", broken, "(the relay forces those edges)")
        for a, b in broken:
            by[a]["next"].append(b)
            by[b]["next"].append(a)
    if "--check" in sys.argv:
        return
    os.makedirs(SITES, exist_ok=True)
    with open(os.path.join(SITES, "ketill.json"), "w") as f:
        json.dump(ket, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(os.path.join(SITES, "hagey_lure.json"), "w") as f:
        json.dump(hag, f, indent=1, ensure_ascii=False)
        f.write("\n")
    # Hunt.json keeps its hand-tuned layout (IMPL_M2 §3): only the "beacons" block is (re)written, at the end
    with open(HUNT) as f:
        text = f.read()
    cut = text.find(',\n  "beaconsNote"')
    if cut < 0:
        cut = text.rstrip().rfind("}")
    head = text[:cut].rstrip()
    note = ("M6b (IMPL_M6 §13): the Tíund's beacon relay, written by Tools/WorldBake/hunt_sites.py. Each post's z is its "
                           "fire (the cairn's top + 5.2 m); 'next' joins posts whose pyres see each other (< 12 km, the line clear of "
                           "the ground). The story's chain: Hestr -> Steðji -> Varpa -> Ketill. 'owl': the keeper is awake at night; "
                           "'end': lit there, the Tíund knows.")
    rows = ",\n".join("    " + json.dumps(p, ensure_ascii=False) for p in posts)
    with open(HUNT, "w") as f:
        f.write(head + ',\n  "beaconsNote": ' + json.dumps(note, ensure_ascii=False) + ',\n  "beacons": [\n' + rows + "\n  ]\n}\n")
    json.load(open(HUNT))
    print("wrote Data/Sites/ketill.json, Data/Sites/hagey_lure.json, Data/World/Hunt.json (beacons)")


if __name__ == "__main__":
    main()

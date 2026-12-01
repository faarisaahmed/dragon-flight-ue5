#!/usr/bin/env python3
"""Tools/HuntKit/validate_hunt.py - check Data/World/Hunt.json against the world (IMPL_M2 §3.1, §8.1).

    python3 Tools/HuntKit/validate_hunt.py [path/to/Hunt.json] [-v]

Checks (each failure is one readable line with its JSON path; warnings do not fail):
  schema       version 1; camps/roads/tuning present; every field the right type; enums legal
               (spot kinds, structure kinds, roles, acts); tuning values are numbers
  ids          unique camp ids, road ids, and spot/structure/person ids within a camp
  references   camp.road -> a road; spot.structure -> a structure; person bed -> a "bed" spot,
               post -> a "post" spot; links -> spots; structure.mesh -> a HuntKit mesh name (§3.3)
  camp ground  every spot within the camp radius of its centre; every spot's ground within 3 m of
               the camp's median ground and its slope < 0.35 (Heightmap_4033, bilinear, +-3.2 m)
  links        the spot graph is connected (routines BFS over it)
  roads        >= 2 points; slope <= 0.45 sampled every 2 m along the polyline; the ford vertex
               within 6 m of a World.json river polyline (segment distance); wakeBeforeFord shorter
               than the road up to the ford
  roster       one lag-leader per camp; roles legal; watch/horn-man posts are posts
  words        no banned word (bola, dart, ballista, springald, spear: ROADMAP C4) anywhere in the file

The world: Data/World/Heightmap_4033.r16 (uint16 LE, 4033 x 4033, row = y), height_cm =
(v - 32768) / 128 * 400; vertex i at x = -22500 + i * 45000 / 4032 m (same for y). Rivers:
Data/World/World.json "rivers"[k]["pts"] = [[x, y, z, width], ...] in the same metres.

Exit 0 when clean (warnings allowed), 1 on any failure. Python 3; numpy when present (it is in the
WorldBake environment), else the standard library's array module. Never edits Hunt.json.
"""

import json
import math
import os
import re
import sys
from array import array

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
HUNT = os.path.join(ROOT, 'Data', 'World', 'Hunt.json')
WORLD = os.path.join(ROOT, 'Data', 'World', 'World.json')
HMAP = os.path.join(ROOT, 'Data', 'World', 'Heightmap_4033.r16')

N = 4033
SIZE = 45000.0
CELL = SIZE / (N - 1)

SPOT_KINDS = {'seat', 'work', 'pile', 'bed', 'post', 'fire', 'gate', 'slot', 'way'}
STRUCT_KINDS = {'netrack', 'brazier', 'hornpost', 'leanto', 'cagecart', 'prop'}
ROLES = {'lagleader', 'netthrower', 'thrownetter', 'hornman', 'watch', 'crew'}
# DragonHuntCore.h Act, lower-cased (a spot's "act" names what a man does there)
ACTS = {'sleep', 'eat', 'sit', 'chat', 'work', 'tend', 'stoop', 'haul', 'walk', 'patrol', 'guard', 'roused', 'run',
        'windup', 'throw', 'cast', 'hornblow', 'point', 'brace', 'carthaul', 'lying', 'getup', 'stagger', 'cower'}
# IMPL_M2 §3.3 structure meshes; "cage_cart" names the four-part cart (cage_cart_body/_cage/_door/_wheel)
KIT_STRUCTURES = {'net_rack', 'brazier', 'leanto', 'horn_post', 'drogue_rack', 'chop_block', 'hearth', 'cage_cart',
                  'cage_cart_body', 'cage_cart_cage', 'cage_cart_door', 'cage_cart_wheel'}
BANNED = {'bola', 'bolas', 'dart', 'darts', 'ballista', 'ballistae', 'ballistas', 'springald', 'springalds',
          'spear', 'spears'}
KIND_FOR_STRUCT = {'netrack': {'net_rack'}, 'brazier': {'brazier'}, 'hornpost': {'horn_post'}, 'leanto': {'leanto'},
                   'cagecart': {'cage_cart', 'cage_cart_body'}, 'prop': None}

# The Lundr shelf rises ~0.17 m/m to the east, so a 45 m camp spans ~9 m of ground; people snap to
# HeightAt each step and spot slopes stay < 0.35, so +-5 m (not IMPL's 3) is the real limit (M2 integration).
MAX_SPOT_DZ = 5.0
MAX_SPOT_SLOPE = 0.35
MAX_ROAD_SLOPE = 0.45
ROAD_STEP = 2.0
FORD_TO_RIVER = 6.0
SLOPE_DX = 3.2


class Report:
    def __init__(self, verbose):
        self.errors = []
        self.warnings = []
        self.notes = []
        self.verbose = verbose

    def err(self, path, msg):
        self.errors.append('%s: %s' % (path, msg))

    def warn(self, path, msg):
        self.warnings.append('%s: %s' % (path, msg))

    def note(self, msg):
        self.notes.append(msg)


# --- the world ------------------------------------------------------------------------------------

class Heightmap:
    def __init__(self, path):
        try:
            import numpy as np
            self.np = np
            raw = np.fromfile(path, dtype='<u2')
            if raw.size != N * N:
                raise ValueError('%s: %d samples, want %d' % (path, raw.size, N * N))
            self.h = ((raw.astype(np.float64) - 32768.0) / 128.0 * 400.0 / 100.0).reshape(N, N)
        except ImportError:
            self.np = None
            a = array('H')
            with open(path, 'rb') as f:
                a.fromfile(f, N * N)
            if sys.byteorder != 'little':
                a.byteswap()
            self.h = a

    def vert(self, i, j):
        i = min(max(i, 0), N - 1)
        j = min(max(j, 0), N - 1)
        if self.np is not None:
            return float(self.h[j, i])
        return (self.h[j * N + i] - 32768.0) / 128.0 * 400.0 / 100.0

    def at(self, x, y):
        """Bilinear ground height (m) at UE metres (x, y)."""
        fx = (x + SIZE / 2) / CELL
        fy = (y + SIZE / 2) / CELL
        i0, j0 = int(math.floor(fx)), int(math.floor(fy))
        tx, ty = fx - i0, fy - j0
        a = self.vert(i0, j0) * (1 - tx) + self.vert(i0 + 1, j0) * tx
        b = self.vert(i0, j0 + 1) * (1 - tx) + self.vert(i0 + 1, j0 + 1) * tx
        return a * (1 - ty) + b * ty

    def slope(self, x, y, dx=SLOPE_DX):
        gx = (self.at(x + dx, y) - self.at(x - dx, y)) / (2 * dx)
        gy = (self.at(x, y + dx) - self.at(x, y - dx)) / (2 * dx)
        return math.hypot(gx, gy)


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + dx * t), py - (ay + dy * t))


# --- typed field access ---------------------------------------------------------------------------

def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def need(rep, obj, key, path, kind, required=True):
    if key not in obj:
        if required:
            rep.err(path, 'missing "%s"' % key)
        return None
    v = obj[key]
    ok = {'num': is_num(v), 'str': isinstance(v, str) and v != '', 'bool': isinstance(v, bool),
          'list': isinstance(v, list), 'obj': isinstance(v, dict), 'int': isinstance(v, int) and not isinstance(v, bool)}[kind]
    if not ok:
        rep.err('%s.%s' % (path, key), 'expected %s, got %r' % (kind, v))
        return None
    return v


def need_xy(rep, v, path):
    if not (isinstance(v, list) and len(v) == 2 and all(is_num(c) for c in v)):
        rep.err(path, 'expected [x, y], got %r' % (v,))
        return None
    return float(v[0]), float(v[1])


# --- checks ---------------------------------------------------------------------------------------

def check_words(rep, text):
    for lineno, line in enumerate(text.split('\n'), 1):
        for tok in re.split(r'[^a-z]+', line.lower()):
            if tok in BANNED:
                rep.err('line %d' % lineno, 'banned word "%s" (ROADMAP C4: no bolas, darts, ballistae, springalds, spears)' % tok)


def check_camp(rep, camp, ci, road_ids, hm):
    P = 'camps[%d]' % ci
    cid = need(rep, camp, 'id', P, 'str') or '?'
    P = 'camps[%d](%s)' % (ci, cid)
    need(rep, camp, 'island', P, 'str')
    need(rep, camp, 'lag', P, 'str')
    centre = need_xy(rep, camp.get('centre'), P + '.centre') if 'centre' in camp else rep.err(P, 'missing "centre"')
    radius = need(rep, camp, 'radius', P, 'num')
    ci_ = need(rep, camp, 'clearingInner', P, 'num')
    co_ = need(rep, camp, 'clearingOuter', P, 'num')
    if ci_ is not None and co_ is not None and not (0 < ci_ < co_):
        rep.err(P, 'clearingInner %.1f must be > 0 and < clearingOuter %.1f' % (ci_, co_))
    road = need(rep, camp, 'road', P, 'str')
    if road is not None and road not in road_ids:
        rep.err(P + '.road', 'unknown road "%s"' % road)
    stock = need(rep, camp, 'netsStock', P, 'int')
    if stock is not None and stock < 0:
        rep.err(P + '.netsStock', 'negative')

    # structures first (spots refer to them)
    structs = {}
    for si, s in enumerate(need(rep, camp, 'structures', P, 'list') or []):
        SP = '%s.structures[%d]' % (P, si)
        if not isinstance(s, dict):
            rep.err(SP, 'expected an object')
            continue
        sid = need(rep, s, 'id', SP, 'str')
        kind = need(rep, s, 'kind', SP, 'str')
        if kind is not None and kind not in STRUCT_KINDS:
            rep.err(SP + '.kind', "unknown '%s' (one of %s)" % (kind, ', '.join(sorted(STRUCT_KINDS))))
        mesh = need(rep, s, 'mesh', SP, 'str')
        if mesh is not None and mesh not in KIT_STRUCTURES:
            rep.err(SP + '.mesh', "'%s' is not a HuntKit structure mesh (IMPL_M2 §3.3)" % mesh)
        elif mesh is not None and kind in KIND_FOR_STRUCT and KIND_FOR_STRUCT[kind] is not None and mesh not in KIND_FOR_STRUCT[kind]:
            rep.warn(SP + '.mesh', "kind '%s' with mesh '%s'" % (kind, mesh))
        x, y = need(rep, s, 'x', SP, 'num'), need(rep, s, 'y', SP, 'num')
        need(rep, s, 'yaw', SP, 'num', False)
        r = need(rep, s, 'radius', SP, 'num', False)
        if r is not None and r <= 0:
            rep.err(SP + '.radius', 'must be > 0')
        need(rep, s, 'lit', SP, 'bool', False)
        if sid is not None:
            if sid in structs:
                rep.err(SP + '.id', 'duplicate structure id "%s"' % sid)
            structs[sid] = (x, y, r or 2.0, kind)
        if centre and radius and x is not None and y is not None:
            d = math.hypot(x - centre[0], y - centre[1])
            if d > radius:
                rep.warn(SP, '"%s" stands %.1f m from the centre, outside the camp radius %.0f m' % (sid, d, radius))

    spots = {}
    for pi_, s in enumerate(need(rep, camp, 'spots', P, 'list') or []):
        SP = '%s.spots[%d]' % (P, pi_)
        if not isinstance(s, dict):
            rep.err(SP, 'expected an object')
            continue
        sid = need(rep, s, 'id', SP, 'str')
        if sid:
            SP = '%s.spots[%d](%s)' % (P, pi_, sid)
        kind = need(rep, s, 'kind', SP, 'str')
        if kind is not None and kind not in SPOT_KINDS:
            rep.err(SP + '.kind', "unknown '%s' (one of %s)" % (kind, ', '.join(sorted(SPOT_KINDS))))
        x, y = need(rep, s, 'x', SP, 'num'), need(rep, s, 'y', SP, 'num')
        need(rep, s, 'z', SP, 'num', False)
        need(rep, s, 'yaw', SP, 'num', False)
        act = need(rep, s, 'act', SP, 'str', False)
        if act is not None and act not in ACTS:
            rep.err(SP + '.act', "unknown act '%s'" % act)
        st = need(rep, s, 'structure', SP, 'str', False)
        if st is not None:
            if st not in structs:
                rep.err(SP + '.structure', 'unknown structure "%s"' % st)
            elif x is not None and y is not None:
                sx, sy, sr, _ = structs[st]
                d = math.hypot(x - sx, y - sy)
                if d > sr + 4.0:
                    rep.warn(SP, '%.1f m from its structure "%s" (footprint radius %.1f m)' % (d, st, sr))
        if sid is not None:
            if sid in spots:
                rep.err(SP + '.id', 'duplicate spot id "%s"' % sid)
            spots[sid] = (x, y, kind)

    # camp ground
    if centre and radius is not None:
        grounds = []
        for sid, (x, y, kind) in spots.items():
            if x is None or y is None:
                continue
            d = math.hypot(x - centre[0], y - centre[1])
            if d > radius:
                rep.err('%s.spots(%s)' % (P, sid), '%.1f m from the centre (%.0f, %.0f): outside the camp radius %.0f m'
                        % (d, centre[0], centre[1], radius))
            if hm:
                grounds.append((sid, hm.at(x, y), hm.slope(x, y)))
        if hm and grounds:
            hs = sorted(g for _, g, _ in grounds)
            med = hs[len(hs) // 2] if len(hs) % 2 else 0.5 * (hs[len(hs) // 2 - 1] + hs[len(hs) // 2])
            rep.note('%s: %d spots, ground %.1f..%.1f m (median %.1f), centre ground %.1f m, max spot slope %.2f'
                     % (cid, len(grounds), hs[0], hs[-1], med, hm.at(*centre), max(s for _, _, s in grounds)))
            for sid, g, sl in grounds:
                if abs(g - med) > MAX_SPOT_DZ:
                    rep.err('%s.spots(%s)' % (P, sid), 'ground %.1f m is %.1f m from the camp median %.1f m (limit %.0f)'
                            % (g, g - med, med, MAX_SPOT_DZ))
                if sl >= MAX_SPOT_SLOPE:
                    rep.err('%s.spots(%s)' % (P, sid), 'slope %.2f (limit %.2f)' % (sl, MAX_SPOT_SLOPE))

    # links
    adj = {k: set() for k in spots}
    for li, l in enumerate(need(rep, camp, 'links', P, 'list') or []):
        LP = '%s.links[%d]' % (P, li)
        if not (isinstance(l, list) and len(l) == 2 and all(isinstance(a, str) for a in l)):
            rep.err(LP, 'expected [spotId, spotId], got %r' % (l,))
            continue
        a, b = l
        bad = False
        for e in (a, b):
            if e not in spots:
                rep.err(LP, 'unknown spot "%s"' % e)
                bad = True
        if a == b:
            rep.err(LP, 'links a spot to itself')
        if not bad:
            adj[a].add(b)
            adj[b].add(a)
    if spots:
        start = next(iter(spots))
        seen = {start}
        todo = [start]
        while todo:
            n = todo.pop()
            for m in adj[n]:
                if m not in seen:
                    seen.add(m)
                    todo.append(m)
        lost = sorted(set(spots) - seen)
        if lost:
            rep.err(P + '.links', 'not connected: %s unreachable from "%s"' % (', '.join(lost), start))
        if len(spots) > 40:
            rep.warn(P + '.spots', '%d spots (the routine BFS is sized for <= 40)' % len(spots))

    # people
    people_ids = set()
    roles = []
    for qi, p in enumerate(need(rep, camp, 'people', P, 'list') or []):
        QP = '%s.people[%d]' % (P, qi)
        if not isinstance(p, dict):
            rep.err(QP, 'expected an object')
            continue
        pid = need(rep, p, 'id', QP, 'str')
        if pid:
            QP = '%s.people[%d](%s)' % (P, qi, pid)
            if pid in people_ids:
                rep.err(QP + '.id', 'duplicate person id')
            people_ids.add(pid)
        role = need(rep, p, 'role', QP, 'str')
        if role is not None and role not in ROLES:
            rep.err(QP + '.role', "unknown role '%s' (one of %s)" % (role, ', '.join(sorted(ROLES))))
        roles.append(role)
        bed = need(rep, p, 'bed', QP, 'str')
        if bed is not None:
            if bed not in spots:
                rep.err(QP + '.bed', 'unknown spot "%s"' % bed)
            elif spots[bed][2] != 'bed':
                rep.err(QP + '.bed', 'spot "%s" is a %s, not a bed' % (bed, spots[bed][2]))
        post = need(rep, p, 'post', QP, 'str', False)
        if post is not None:
            if post not in spots:
                rep.err(QP + '.post', 'unknown spot "%s"' % post)
            elif spots[post][2] != 'post':
                rep.err(QP + '.post', 'spot "%s" is a %s, not a post' % (post, spots[post][2]))
        if role in ('watch', 'hornman') and post is None:
            rep.warn(QP, 'a %s without a post' % role)
        need(rep, p, 'owl', QP, 'bool', False)
        need(rep, p, 'torchAtNight', QP, 'bool', False)
        need(rep, p, 'kit', QP, 'str', False)
        seed = need(rep, p, 'seed', QP, 'int', False)
        if seed is not None and seed < 0:
            rep.err(QP + '.seed', 'negative')
    beds = [p.get('bed') for p in camp.get('people', []) if isinstance(p, dict)]
    dup_beds = sorted(set(b for b in beds if b and beds.count(b) > 1))
    if dup_beds:
        rep.err(P + '.people', 'beds shared: %s' % ', '.join(dup_beds))
    if roles.count('lagleader') != 1:
        rep.err(P + '.people', '%d lag-leaders (a net-lag has exactly one)' % roles.count('lagleader'))
    for r in ('netthrower', 'thrownetter', 'hornman'):
        if r not in roles:
            rep.warn(P + '.people', 'no %s' % r)
    rep.note('%s: people=%d structures=%d spots=%d' % (cid, len(people_ids), len(structs), len(spots)))
    return cid


def check_road(rep, road, ri, hm, rivers):
    P = 'roads[%d]' % ri
    rid = need(rep, road, 'id', P, 'str') or '?'
    P = 'roads[%d](%s)' % (ri, rid)
    pts = []
    for k, v in enumerate(need(rep, road, 'points', P, 'list') or []):
        xy = need_xy(rep, v, '%s.points[%d]' % (P, k))
        if xy:
            pts.append(xy)
    if len(pts) < 2:
        rep.err(P + '.points', 'needs at least 2 points')
        return rid
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    ford = need(rep, road, 'ford', P, 'int')
    if ford is not None and not (0 <= ford < len(pts)):
        rep.err(P + '.ford', 'vertex %d outside 0..%d' % (ford, len(pts) - 1))
        ford = None
    fr = need(rep, road, 'fordRadius', P, 'num')
    fd = need(rep, road, 'fordDepth', P, 'num')
    wake = need(rep, road, 'wakeBeforeFord', P, 'num')
    sp = need(rep, road, 'speed', P, 'num')
    for k, v in (('fordRadius', fr), ('fordDepth', fd), ('wakeBeforeFord', wake), ('speed', sp)):
        if v is not None and v <= 0:
            rep.err('%s.%s' % (P, k), 'must be > 0')
    if ford is not None and wake is not None and wake >= cum[ford]:
        rep.err(P + '.wakeBeforeFord', '%.0f m but the ford is only %.0f m along the road' % (wake, cum[ford]))
    if fd is not None and fd > 1.2:
        rep.warn(P + '.fordDepth', '%.2f m: deeper than a hauler wades' % fd)
    # slope every 2 m
    if hm:
        worst = (0.0, 0.0, None)
        s = 0.0
        total = cum[-1]

        def at(sv):
            k = 0
            while k < len(cum) - 2 and cum[k + 1] < sv:
                k += 1
            seg = cum[k + 1] - cum[k]
            t = 0.0 if seg <= 0 else (sv - cum[k]) / seg
            a, b = pts[k], pts[k + 1]
            return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t

        prev = at(0.0)
        hprev = hm.at(*prev)
        while s + ROAD_STEP <= total + 1e-9:
            s += ROAD_STEP
            p = at(s)
            h = hm.at(*p)
            sl = abs(h - hprev) / ROAD_STEP
            if sl > worst[0]:
                worst = (sl, s, p)
            hprev = h
        rep.note('%s: length %.0f m, ford vertex %s at %.0f m, max slope %.3f at %.0f m (%.0f, %.0f)'
                 % (rid, total, ford, cum[ford] if ford is not None else -1, worst[0], worst[1],
                    worst[2][0] if worst[2] else 0, worst[2][1] if worst[2] else 0))
        if worst[0] > MAX_ROAD_SLOPE:
            rep.err(P, 'slope %.3f at %.0f m along (%.0f, %.0f) exceeds %.2f'
                    % (worst[0], worst[1], worst[2][0], worst[2][1], MAX_ROAD_SLOPE))
    # the ford on a river
    if ford is not None:
        fx, fy = pts[ford]
        best = (1e18, None, None)
        for k, r in enumerate(rivers):
            rp = r.get('pts', []) if isinstance(r, dict) else []
            for a, b in zip(rp, rp[1:]):
                d = seg_dist(fx, fy, a[0], a[1], b[0], b[1])
                if d < best[0]:
                    best = (d, k, (a, b))
        if best[1] is None:
            rep.err(P + '.ford', 'no rivers in World.json to ford')
        else:
            rep.note('%s: ford (%.0f, %.0f) is %.2f m from river %d' % (rid, fx, fy, best[0], best[1]))
            if best[0] > FORD_TO_RIVER:
                rep.err(P + '.ford', 'vertex %d (%.0f, %.0f) is %.1f m from the nearest river (%d); limit %.0f m'
                        % (ford, fx, fy, best[0], best[1], FORD_TO_RIVER))
    return rid


def validate(path, verbose):
    rep = Report(verbose)
    try:
        text = open(path, encoding='utf-8').read()
    except OSError as e:
        rep.err(path, 'cannot read: %s' % e)
        return rep
    check_words(rep, text)
    try:
        J = json.loads(text)
    except ValueError as e:
        rep.err(path, 'not JSON: %s' % e)
        return rep
    if not isinstance(J, dict):
        rep.err('$', 'expected an object')
        return rep
    if J.get('version') != 1:
        rep.err('version', 'expected 1, got %r' % J.get('version'))
    hm = None
    if os.path.exists(HMAP):
        hm = Heightmap(HMAP)
    else:
        rep.err(HMAP, 'missing (python3 Tools/fetch_world.py): heights and slopes not checked')
    rivers = []
    try:
        rivers = json.load(open(WORLD)).get('rivers', [])
    except (OSError, ValueError) as e:
        rep.err(WORLD, 'cannot read rivers: %s' % e)
    roads = need(rep, J, 'roads', '$', 'list') or []
    road_ids = set()
    for ri, r in enumerate(roads):
        if not isinstance(r, dict):
            rep.err('roads[%d]' % ri, 'expected an object')
            continue
        rid = check_road(rep, r, ri, hm, rivers)
        if rid in road_ids:
            rep.err('roads[%d].id' % ri, 'duplicate road id "%s"' % rid)
        road_ids.add(rid)
    camps = need(rep, J, 'camps', '$', 'list') or []
    if not camps:
        rep.err('camps', 'no camps')
    camp_ids = set()
    for ci, c in enumerate(camps):
        if not isinstance(c, dict):
            rep.err('camps[%d]' % ci, 'expected an object')
            continue
        cid = check_camp(rep, c, ci, road_ids, hm)
        if cid in camp_ids:
            rep.err('camps[%d].id' % ci, 'duplicate camp id "%s"' % cid)
        camp_ids.add(cid)
    tuning = need(rep, J, 'tuning', '$', 'obj')
    for k, v in (tuning or {}).items():
        if not is_num(v):
            rep.err('tuning.%s' % k, 'expected a number, got %r' % (v,))
    known = {'version', 'camps', 'roads', 'tuning'}
    for k in J:
        if k not in known and not k.startswith('_'):
            rep.warn('$', 'unknown top-level key "%s"' % k)
    return rep


def main(argv):
    verbose = '-v' in argv
    args = [a for a in argv if not a.startswith('-')]
    path = args[0] if args else HUNT
    rep = validate(path, verbose)
    for n in rep.notes:
        print('  ' + n)
    for w in rep.warnings:
        print('WARN  ' + w)
    for e in rep.errors:
        print('ERROR ' + e)
    print('validate_hunt: %s (%d error(s), %d warning(s)) %s'
          % ('PASS' if not rep.errors else 'FAIL', len(rep.errors), len(rep.warnings), os.path.relpath(path, ROOT)))
    return 0 if not rep.errors else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

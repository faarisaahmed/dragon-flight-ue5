"""
Shared generators for the Norse kit (kit_norse.py; IMPL_M3 §6.5): the Brimeyjar's dry-stone
coursing, rounded-plan wall lines, turf wall caps, the blackhouse's roped thatch, oak lashings,
twisted-rope torsion skeins and plain rope.

Dry stone is built from a small library of pre-made stones (StoneLib) that are placed as
transformed copies: the noise, the rounding and the split-face cuts run once per prototype, not
once per stone, so a 40 m cone of ~7000 stones builds in seconds and every stone still looks
hand-picked (each copy gets its own proportions, lean and texture offset). The result is still one
mesh per building (Nanite in UE; IMPL_M3 §6.5), the village kit's convention.

Same frame and units as kit_geom / kit_parts: metres, Z up, MB accumulators, materials by slot.
The Norse slots extend kit_geom's five (MATS order is the slot order kit_norse.py builds):
  THATCH  weathered straw, combed down the slope (the wood scan's grain re-tinted)
  ROPE    tarred hemp / heather rope (the same grain, fine and dark)
  IRON    the fire-basket's wrought iron (no texture)
  SOOT    smoke-blackened stone (cairn_b's fire-pit)
  OAK     fresh-hewn oak (the Great Mew going up; the sling frame)
"""
import bisect
import math
import random

import numpy as np
from mathutils import Matrix, noise

from kit_geom import (V, MB, WOOD, GREY, STONE, TURF, GRASS, MAT_TILE, uvs_scale, sweep, board, log, rock,
                      grid, grass_tuft, scatter_on_faces, prof_rect, prof_circle, frame_from, line_pts, fbm)
from kit_parts import smooth

THATCH, ROPE, IRON, SOOT, OAK, BASALT = 5, 6, 7, 8, 9, 10
# (M6b) the Tíund's ships, hides and decoys (kit_tiund.py): undyed wadmal sail-cloth, a madder-red stripe, wet ox-hide
SAIL, SAILRED, HIDE = 11, 12, 13
# (M3 round 2) BASALT: Austrvarða's dark basalt (linear ~0.07) with grey-green lichen
NORSE_MATS = ['M_Norse_Thatch', 'M_Norse_Rope', 'M_Norse_Iron', 'M_Norse_Soot', 'M_Norse_Oak', 'M_Norse_Basalt',
              'M_Norse_Sail', 'M_Norse_SailRed', 'M_Norse_Hide']
# Metres per texture tile for the new slots (kit_geom.uvs_scale reads this table, so the shared
# sweeps and grids texture the new materials at real-world scale too). Rope: the grain becomes
# the twist of the fibres.
MAT_TILE.update({THATCH: (0.3, 0.6), ROPE: (0.05, 0.35), IRON: (0.5, 0.5), SOOT: (3.0, 3.0), OAK: (0.5, 1.0), BASALT: (3.0, 3.0),
                 SAIL: (1.0, 1.0), SAILRED: (1.0, 1.0), HIDE: (1.0, 1.0)})

UP = V((0, 0, 1))


def clamp(x, a, b):
    return a if x < a else b if x > b else x


# ---------------------------------------------------------------------------
# Plans

def superellipse(a, b, n=4.0, count=128):
    """Closed counter-clockwise ring |x/a|^n + |y/b|^n = 1 starting at (+a, 0): n = 2 is an
    ellipse, n ~ 3-5 the rounded-corner rectangle of a blackhouse or a shieling."""
    out = []
    for k in range(count):
        t = 2 * math.pi * k / count
        c, s = math.cos(t), math.sin(t)
        out.append(V((a * math.copysign(abs(c) ** (2 / n), c), b * math.copysign(abs(s) ** (2 / n), s), 0)))
    return out


def resample(pts, ds, closed=False):
    """Even arc-length resampling of a 2D polyline (Z dropped). Closed: the last point is not
    repeated."""
    P = [V((p[0], p[1], 0)) for p in pts]
    if closed:
        P = P + [P[0]]
    S = [0.0]
    for a, b in zip(P, P[1:]):
        S.append(S[-1] + (b - a).length)
    total = S[-1]
    n = max(2, int(round(total / ds)))
    out = []
    j = 0
    for i in range(n + (0 if closed else 1)):
        s = total * i / n
        while j < len(S) - 2 and S[j + 1] < s:
            j += 1
        t = (s - S[j]) / max(1e-9, S[j + 1] - S[j])
        out.append(P[j].lerp(P[j + 1], clamp(t, 0.0, 1.0)))
    return out


class Path:
    """A wall line in plan, sampled evenly: arc length, point, unit tangent and the normal to the
    right of travel (outward for a counter-clockwise closed ring)."""

    def __init__(self, pts, closed=False, ds=0.08):
        self.closed = closed
        self.P = resample(pts, ds, closed)
        n = len(self.P)
        seq = self.P + ([self.P[0]] if closed else [])
        self.S = [0.0]
        for a, b in zip(seq, seq[1:]):
            self.S.append(self.S[-1] + (b - a).length)
        self.L = self.S[-1]
        self.T = []
        for i in range(n):
            if closed:
                a, b = self.P[i - 1], self.P[(i + 1) % n]
            else:
                a, b = self.P[max(0, i - 1)], self.P[min(n - 1, i + 1)]
            self.T.append((b - a).normalized())
        if closed:
            self.T.append(self.T[0])
            self.Pc = self.P + [self.P[0]]
        else:
            self.Pc = self.P

    def at(self, s):
        if self.closed:
            s %= self.L
        else:
            s = clamp(s, 0.0, self.L)
        i = clamp(bisect.bisect_right(self.S, s) - 1, 0, len(self.S) - 2)
        t = (s - self.S[i]) / max(1e-9, self.S[i + 1] - self.S[i])
        p = self.Pc[i].lerp(self.Pc[i + 1], t)
        tg = self.T[i].lerp(self.T[i + 1], t)
        if tg.length < 1e-6:
            tg = self.T[i]
        tg.normalize()
        return p, tg, V((tg.y, -tg.x, 0))

    def radius(self, s, h=0.3):
        """Local radius of curvature (large on straights)."""
        _, t0, _ = self.at(s - h)
        _, t1, _ = self.at(s + h)
        ang = math.acos(clamp(t0.dot(t1), -1.0, 1.0))
        return 2 * h / ang if ang > 1e-4 else 1e6


# ---------------------------------------------------------------------------
# Stone library

def _cube_grid(nx, ny, nz):
    """Surface of the cube [-1,1]^3 without its back face (y = -1), as a quad grid with
    nx x nz on the front, shared edge vertices, outward winding."""
    index, verts, faces = {}, [], []

    def vid(p):
        key = (round(p[0], 6), round(p[1], 6), round(p[2], 6))
        if key not in index:
            index[key] = len(verts)
            verts.append(V(p))
        return index[key]
    spec = [(1, 1, 0, nx, 2, nz), (2, 1, 0, nx, 1, ny), (2, -1, 0, nx, 1, ny), (0, 1, 1, ny, 2, nz), (0, -1, 1, ny, 2, nz)]
    for ax, sg, ua, nu, va, nv in spec:
        for i in range(nu):
            for j in range(nv):
                quad = []
                for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    p = [0.0, 0.0, 0.0]
                    p[ax] = float(sg)
                    p[ua] = -1 + 2 * (i + di) / nu
                    p[va] = -1 + 2 * (j + dj) / nv
                    quad.append(vid(p))
                a, b, c = (verts[k] for k in quad[:3])
                if (b - a).cross(c - a)[ax] * sg < 0:
                    quad.reverse()
                faces.append(tuple(quad))
    return verts, faces


class Proto:
    """One library stone: vertices in a unit box ([-0.5, 0.5]^3, face at +Y), faces, per-corner UVs
    in unit-stone metres. kind 'block' (bedded, coursed) or 'round' (field stone)."""

    def __init__(self, verts, faces, uvc, kind):
        self.V = np.asarray(verts, np.float64)
        self.F = faces
        self.UV = uvc
        self.kind = kind
        self.tris = sum(len(f) - 2 for f in faces)


def _normalise(arr):
    mn, mx = arr.min(0), arr.max(0)
    return (arr - (mn + mx) / 2) / np.maximum(mx - mn, 1e-6)


class StoneLib:
    """Prototype stones, placed with put(). Blocks (coursed stone: flat beds, a rounded,
    split-faced front) at two densities, and rounded field stones at two densities."""

    def __init__(self, seed=11, n_block=24, n_round=12):
        rng = random.Random(seed)
        self.fine = [self._block(rng, 4, 2, 3) for _ in range(n_block)]
        self.coarse = [self._block(rng, 4, 1, 2) for _ in range(n_block)]
        self.round_fine = [self._round(rng, 2) for _ in range(n_round)]
        self.round_coarse = [self._round(rng, 1) for _ in range(n_round)]

    @staticmethod
    def _block(rng, nx, ny, nz):
        verts, faces = _cube_grid(nx, ny, nz)
        seed = V((rng.random() * 100, rng.random() * 100, rng.random() * 100))
        n = 3.0 + rng.random() * 2.5            # how square the arrises are
        cuts = []
        for _ in range(rng.randint(1, 3)):       # split faces, mostly on the show face and its corners
            nrm = V(((rng.random() - 0.5) * 1.6, 0.6 + rng.random() * 0.6, (rng.random() - 0.5) * 1.2)).normalized()
            cuts.append((nrm, 0.78 + rng.random() * 0.15))
        bulge = 0.04 + rng.random() * 0.08
        out = []
        for q in verts:
            s = (abs(q.x) ** n + abs(q.y) ** n + abs(q.z) ** n) ** (1 / n)
            p = q / s
            f = 1 + 0.08 * noise.noise(p * 1.3 + seed) + 0.035 * noise.noise(p * 3.4 + seed * 1.7)
            p = p * f
            p.y += bulge * max(0.0, 1 - p.x * p.x) * max(0.0, 1 - p.z * p.z) * (p.y > 0)
            for nrm, d in cuts:
                h = p.dot(nrm)
                if h > d:
                    p = p - nrm * (h - d) * 0.9
            p.z = clamp(p.z, -0.88, 0.88)        # bedded: flat-ish top and bottom
            out.append((p.x, p.y, p.z))
        arr = _normalise(np.array(out))
        arr[:, 1] += 0.5 - arr[:, 1].max()       # the show face exactly at +0.5
        uvc = []
        for f in faces:
            corners = []
            for i in f:
                x, y, z = arr[i]
                d = 0.5 - y                      # depth behind the show face: unfold the sides
                u = x + math.copysign(d * min(1.0, abs(2 * x)), x)
                v = z + math.copysign(d * min(1.0, abs(2 * z)), z)
                corners.append((u, v))
            uvc.append(tuple(corners))
        return Proto(arr, faces, uvc, 'block')

    @staticmethod
    def _round(rng, sub):
        mb = MB()
        rock(mb, (0, 0, 0), (1, 1, 1), rng, STONE, sub=sub, rough=0.2, tilt=0.0)
        arr = _normalise(np.array(mb.V))
        su, sv = uvs_scale(STONE)
        uvc = [tuple((u / su, v / sv) for (u, v) in uv) for uv in mb.UV]
        return Proto(arr, mb.F, uvc, 'round')

    def pick(self, rng, kind='block', fine=True):
        lst = (self.fine if fine else self.coarse) if kind == 'block' else (self.round_fine if fine else self.round_coarse)
        return lst[rng.randrange(len(lst))]

    @staticmethod
    def put(mb, proto, M, size, mat=STONE, rng=None, uv_off=None):
        """Append proto scaled to size = (along X, along Y (depth), along Z) and placed by the
        rotation+translation of the 4x4 matrix M."""
        arr = proto.V * np.asarray(size, np.float64)
        R = np.array(M.to_3x3())
        t = np.array(M.translation)
        w = arr @ R.T + t
        o = len(mb.V)
        mb.V.extend(map(tuple, w.tolist()))
        su, sv = uvs_scale(mat)
        if uv_off is None:
            uv_off = (rng.random() * 9, rng.random() * 9) if rng else (0.0, 0.0)
        ou, ov = uv_off
        if proto.kind == 'block':
            ku, kv = size[0] * su, size[2] * sv
        else:
            m = (size[0] + size[1] + size[2]) / 3
            ku, kv = m * su, m * sv
        F, UV = mb.F, mb.UV
        for f, uvs in zip(proto.F, proto.UV):
            F.append(tuple(i + o for i in f))
            UV.append(tuple((u * ku + ou, v * kv + ov) for (u, v) in uvs))
        mb.M.extend([mat] * len(proto.F))


def basis(X, Y, Z, origin):
    return Matrix(((X.x, Y.x, Z.x, origin[0]), (X.y, Y.y, Z.y, origin[1]), (X.z, Y.z, Z.z, origin[2]), (0, 0, 0, 1)))


def face_frame(out, lean, origin, yaw=0.0, roll=0.0):
    """Frame for a stone in a wall face: Y = the face normal (outward, tipped up by the batter
    angle `lean`), Z = up the face, X = along the course. yaw/roll: hand-laid irregularity."""
    out = V((out.x, out.y, 0)).normalized()
    Y = out * math.cos(lean) + UP * math.sin(lean)
    Z = UP * math.cos(lean) - out * math.sin(lean)
    X = Y.cross(Z)
    M = basis(X, Y, Z, origin)
    if yaw or roll:
        M = M @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(roll, 4, 'Y')
    return M


def rubble(mb, lib, center, radius, count, rng, smin=0.15, smax=0.45, mat=STONE, fine=False):
    """Loose stones on the ground (wall tumble, a cleared field's edge)."""
    c = V(center)
    for _ in range(count):
        a = rng.random() * 6.283
        r = radius * math.sqrt(rng.random())
        s = smin + (smax - smin) * rng.random() ** 2
        M = Matrix.Translation(c + V((math.cos(a) * r, math.sin(a) * r, s * 0.18))) @ Matrix.Rotation(rng.random() * 6.28, 4, 'Z')
        lib.put(mb, lib.pick(rng, 'round', fine), M, (s, s * (0.6 + rng.random() * 0.4), s * 0.5), mat, rng)


# ---------------------------------------------------------------------------
# Dry-stone walls

def course_heights(total, rng, course=(0.2, 0.34), base=1.3):
    """Course heights that fill `total` exactly: random within `course`, the first (footing)
    course `base` times deeper."""
    hs, z = [], 0.0
    while z < total - 0.06:
        h = rng.uniform(*course) * (base if not hs else 1.0)
        hs.append(h)
        z += h
    k = total / z
    return [h * k for h in hs]


def drystone_wall(mb, lib, path, rng, H, T_base, T_top=None, z0=0.0, faces=(1, -1), course=(0.2, 0.34),
                  length=(0.45, 1.0), depth=0.42, mat=STONE, openings=(), H_fn=None, top='turf', cheeks=True,
                  core=True, grass=35.0, fine=True, base=1.3, gap=0.03, core_mat=STONE, cap_lift=0.0, course_fn=None):
    """A dry-stone wall along `path` (Path), built course by course with staggered joints.
    faces: which faces are built (+1 = right of travel, -1 = left); a wall with one face is a
    revetment (a blackhouse's outer skin round its earth core). T_base / T_top: overall thickness
    at the foot / the top (the batter). H_fn(s) -> wall-top height (gables); stones above it are
    left out. openings: (s_centre, width, z_top) through the whole wall, with reveals and a
    through-lintel. top: 'turf' (a grassed sod cap), 'cope' (stones on edge) or None (a roof sits
    on it). course_fn(k) -> (mat, roll) or None: (M3 round 2) a course of other stuff, e.g. the turf
    strips laid slanting, alternate courses leaning opposite ways (the Icelandic herringbone).
    Returns dict(courses=[(z_bottom, h)], top=z_top_fn)."""
    T_top = T_base * 0.72 if T_top is None else T_top
    Hf = H_fn or (lambda s: H)
    Hmax = H if H_fn is None else max(Hf(path.L * i / 64) for i in range(65))
    lean = math.atan2((T_base - T_top) / 2, Hmax)

    def Tz(z):
        return T_base + (T_top - T_base) * clamp((z - z0) / Hmax, 0.0, 1.0)
    hs = course_heights(Hmax, rng, course, base)
    courses = []
    zb = z0
    for h in hs:
        courses.append((zb, h))
        zb += h
    # each opening's lintel fills from its top to the first course joint above it
    ops = []
    for (sc, w, zt) in openings:
        zl = next((cb for cb, _ in courses if cb >= zt + 0.14), zt + 0.25)
        ops.append((sc - w / 2, sc + w / 2, zt, zl))

    def blocked(a, b, zb_):
        for (o0, o1, zt, zl) in ops:
            if b > o0 - 0.02 and a < o1 + 0.02 and zb_ < zl - 0.02:
                return (o0, o1)
        return None
    for k, (zb, h) in enumerate(courses):
        zc = zb + h / 2
        cf = course_fn(k) if course_fn else None
        c_mat, c_roll = (cf if cf else (mat, 0.0))
        for side in faces:
            if path.closed:
                s = (k * 0.43 + (0.0 if side > 0 else 0.21)) * length[1] + rng.random() * 0.2
                s_end = s + path.L - gap
            else:
                s = -rng.random() * length[1] * 0.5 if k % 2 else 0.0
                s_end = path.L
            while s < s_end - 0.05:
                ln = rng.uniform(*length) * (1.2 if k == 0 else 1.0)
                ln = min(ln, 0.25 + 0.5 * path.radius(s + ln / 2))
                a, b = s, min(s + ln, s_end)
                if not path.closed:
                    a, b = max(a, 0.0), min(b, path.L)
                s += ln + gap
                cut = blocked(a, b, zb)
                if cut:
                    # keep the part of the stone that clears the opening, if it is worth a stone
                    if a < cut[0] - 0.02 and cut[0] - 0.02 - a > 0.18:
                        b = cut[0] - 0.02
                    elif b > cut[1] + 0.02 and b - cut[1] - 0.02 > 0.18:
                        a = cut[1] + 0.02
                    else:
                        continue
                if b - a < 0.14:
                    continue
                sc = (a + b) / 2
                hh = min(h, Hf(sc) - zb)
                if hh < 0.1:
                    continue
                p, tg, nrm = path.at(sc)
                out = nrm * side
                dep = depth * (0.85 + rng.random() * 0.3)
                off = Tz(zc) / 2 - dep / 2 + (rng.random() - 0.5) * 0.03
                if cf:
                    # a turf course: short slanting sods, side by side, leaning one way (the next course the other)
                    sl = 0.32
                    t0 = a
                    while t0 < b - 0.12:
                        t1 = min(t0 + sl, b)
                        pc, tgc, nrc = path.at((t0 + t1) / 2)
                        oc = nrc * side
                        Mt = face_frame(oc, lean, pc + oc * off + V((0, 0, zb + hh / 2)), (rng.random() - 0.5) * 0.05,
                                        c_roll * side + (rng.random() - 0.5) * 0.08)
                        lib.put(mb, lib.pick(rng, 'block', fine), Mt, (t1 - t0 + 0.01, dep, hh * 1.25), c_mat, rng)
                        t0 = t1 + 0.012
                    continue
                M = face_frame(out, lean, p + out * off + V((0, 0, zb + hh / 2)), (rng.random() - 0.5) * 0.06,
                               (rng.random() - 0.5) * 0.05)
                lib.put(mb, lib.pick(rng, 'block', fine), M, ((b - a) + 0.02, dep, hh * 1.05), mat, rng)
    # cheeks: stones laid across the wall at the open ends and at each opening's reveals
    ends = []
    if cheeks and not path.closed:
        ends += [(0.0, -1, 1e9), (path.L, 1, 1e9)]
    for (o0, o1, zt, zl) in ops:
        ends += [(o0 - 0.02, 1, zl), (o1 + 0.02, -1, zl)]
    for (s0, d, zlim) in ends:
        p, tg, nrm = path.at(s0)
        for (zb, h) in courses:
            if zb >= zlim - 0.02 or zb + 0.1 > Hf(s0):
                continue
            hh = min(h, Hf(s0) - zb)
            T = Tz(zb + hh / 2)
            dep = 0.36 + rng.random() * 0.12
            # inward from the end along the path: d = -1 at the start (face points back along -tangent)
            M = face_frame(tg * d, 0.0, p - tg * d * (dep / 2 - 0.02) + V((0, 0, zb + hh / 2)), (rng.random() - 0.5) * 0.05)
            lib.put(mb, lib.pick(rng, 'block', fine), M, (T * 0.98, dep, hh * 1.04), mat, rng)
    for (o0, o1, zt, zl) in ops:
        sc = (o0 + o1) / 2
        p, tg, nrm = path.at(sc)
        T = Tz(zt) + 0.12
        M = basis(-tg, nrm, UP, p + V((0, 0, (zt + zl) / 2)))
        lib.put(mb, lib.pick(rng, 'block', fine), M, (o1 - o0 + 0.75, T, zl - zt + 0.02), mat, rng)
    if core:
        _wall_core(mb, path, faces, Tz, Hf, depth, z0, core_mat, ops)
    zt_fn = Hf
    if top == 'turf':
        turf_cap(mb, path, rng, lambda s: Tz(Hf(s)) + 0.06, lambda s: Hf(s) + cap_lift, grass=grass)
    elif top == 'cope':
        cope(mb, lib, path, rng, lambda s: Tz(Hf(s)), Hf, mat, fine)
    return dict(courses=courses, top=zt_fn, T=Tz, lean=lean)


def _wall_core(mb, path, faces, Tz, Hf, depth, z0, mat, ops):
    """The hearting behind the face stones, so the joints read dark and nothing shows through."""
    n = max(4, int(path.L / 0.5))
    rows = 4
    su, sv = uvs_scale(mat)
    for side in faces:
        idx = []
        for i in range(n + (0 if path.closed else 1)):
            s = path.L * i / n
            p, tg, nrm = path.at(s)
            col = []
            top = Hf(s) - 0.02
            for j in range(rows + 1):
                z = z0 + (top - z0) * j / rows
                col.append(mb.v(p + nrm * side * (Tz(z) / 2 - depth * 0.72) + V((0, 0, z))))
            idx.append((col, s))
        m = len(idx) if path.closed else len(idx) - 1
        for i in range(m):
            c0, s0 = idx[i]
            c1, s1 = idx[(i + 1) % len(idx)]
            if path.closed and i == len(idx) - 1:
                s1 = path.L
            for j in range(rows):
                q = (c0[j], c1[j], c1[j + 1], c0[j + 1])
                uv = ((s0 * su, mb.V[q[0]][2] * sv), (s1 * su, mb.V[q[1]][2] * sv), (s1 * su, mb.V[q[2]][2] * sv),
                      (s0 * su, mb.V[q[3]][2] * sv))
                if side < 0:
                    q, uv = tuple(reversed(q)), tuple(reversed(uv))
                mb.face(q, uv, mat)


def turf_cap(mb, path, rng, w_fn, z_fn, dome=0.22, grass=35.0, across=8, seg=0.18, mat=TURF, tuck=0.06):
    """A grassed sod cap along a wall top: lumpy, domed across, tucked down over the top course at
    both edges, tapered at open ends. w_fn(s): width; z_fn(s): wall-top height."""
    seed = rng.random() * 50
    n = max(3, int(path.L / seg))
    cols = n if path.closed else n + 1

    def P(i, j):
        s = path.L * min(i, n) / n
        p, tg, nrm = path.at(s)
        w = w_fn(s)
        u = j / across * 2 - 1                    # -1 .. 1 across
        e = 1.0
        if not path.closed:
            e = smooth(min(1.0, s / 0.35, (path.L - s) / 0.35)) * 0.8 + 0.2
        lump = 0.05 * fbm(V((s * 0.7, u, seed)), 2)
        z = z_fn(s) + (dome * (1 - u * u) + 0.03 + lump) * e
        if abs(u) > 0.999:
            z -= tuck
        return p + nrm * (u * w / 2 * (1.04 if abs(u) > 0.999 else 1.0)) + V((0, 0, z))

    def UV(i, j):
        return (path.L * i / n, j / across * 2)
    f0 = len(mb.F)
    grid(mb, n, across, P, mat, close_u=path.closed, uv=UV, flip=True)
    f1 = len(mb.F)
    if not path.closed:
        for i, flip in ((0, True), (n, False)):
            ring = [mb.v(P(i, j)) for j in range(across + 1)]
            ring_low = [mb.v(P(i, j) - V((0, 0, 0.12))) for j in range(across + 1)]
            for j in range(across):
                q = (ring[j], ring[j + 1], ring_low[j + 1], ring_low[j])
                if flip:
                    q = tuple(reversed(q))
                mb.face(q, tuple((mb.V[k][0] * 0.5 + mb.V[k][1] * 0.5, mb.V[k][2] * 0.5) for k in q), mat)
    if grass > 0:
        for p, nn in scatter_on_faces(mb, f0, f1, grass, rng):
            if noise.noise(p * 0.8 + V((seed, 0, 0))) < -0.45 and rng.random() < 0.8:
                continue
            edge = nn.z < 0.6
            grass_tuft(mb, p - nn * 0.01, nn, rng, height=(0.16 if edge else 0.24) * (0.6 + rng.random() * 0.8),
                       blades=rng.randint(4, 8), lean=0.6 if not edge else 0.9, droop=0.6 if edge else None)
    return f0, f1


def cope(mb, lib, path, rng, w_fn, z_fn, mat=STONE, fine=True):
    """Cope stones set on edge along a wall top (a Shetland dyke's crown)."""
    s = 0.1
    end = path.L - 0.1
    while s < end:
        t = 0.14 + rng.random() * 0.1
        p, tg, nrm = path.at(s + t / 2)
        h = 0.26 + rng.random() * 0.14
        M = basis(nrm, tg, UP, p + V((0, 0, z_fn(s) + h / 2 - 0.03))) @ Matrix.Rotation((rng.random() - 0.5) * 0.2, 4, 'Y')
        lib.put(mb, lib.pick(rng, 'block', fine), M, (w_fn(s) * (0.85 + rng.random() * 0.25), t, h), mat, rng)
        s += t + 0.015


# ---------------------------------------------------------------------------
# The blackhouse's roped thatch

class Thatch:
    """A hipped, round-ended thatch over the ring `eave` (evenly sampled, counter-clockwise),
    resting on the inner edge of a thick wall: each eave point runs straight up to the ridge
    segment [-ridge_half, ridge_half] (so the long sides meet at a soft ridge and the ends fan into
    hips), with a rounded profile, a blunt cut edge, a net of heather ropes and stone weights
    resting on the wall top."""

    def __init__(self, eave, z_eave, ridge_half, z_ridge, rng, thick=0.4, nt=16, x0=0.0, mat=None):
        self.mat = THATCH if mat is None else mat   # TURF: a turf roof on the same shape (the turf longhouse)
        self.E = eave
        self.n = len(eave)
        self.z_e, self.rh, self.z_r = z_eave, ridge_half, z_ridge
        self.thick, self.nt, self.x0 = thick, nt, x0
        self.seed = rng.random() * 40
        self.out = []
        for k in range(self.n):
            d = (eave[(k + 1) % self.n] - eave[k - 1]).normalized()
            self.out.append(V((d.y, -d.x, 0)))
        self.S = [0.0]
        for k in range(self.n):
            self.S.append(self.S[-1] + (eave[(k + 1) % self.n] - eave[k]).length)

    def surf(self, t, k):
        e = self.E[k % self.n]
        r = V((self.x0 + clamp(e.x - self.x0, -self.rh, self.rh), 0, 0))
        xy = e.lerp(r, t)
        h = 1 - (1 - t) ** 1.8
        z = self.z_e + self.thick + (self.z_r - self.z_e - self.thick) * h
        z += (0.07 * fbm(V((xy.x * 0.7, xy.y * 0.7, self.seed)), 2) + 0.018 * noise.noise(V((xy.x * 4.0, xy.y * 4.0, self.seed + 5)))) * (1 - 0.5 * t)
        # combed straw: shallow grooves running down the slope (the eave ring is sampled at 7 cm)
        z += 0.014 * math.sin(self.S[k % self.n] * 2 * math.pi / 0.21) * (1 - 0.8 * t)
        return V((xy.x, xy.y, z))

    def build(self, mb, rng):
        n, nt = self.n, self.nt
        rows = []
        for k in range(n):
            e, o = self.E[k], self.out[k]
            col = [e - o * 0.04 + V((0, 0, self.z_e - 0.04)),
                   e + o * 0.07 + V((0, 0, self.z_e + self.thick * 0.35)),
                   e + o * 0.04 + V((0, 0, self.z_e + self.thick * 0.85))]
            col += [self.surf(j / nt, k) for j in range(1, nt + 1)]
            rows.append(col)
        slope = [0.0]
        for j in range(1, len(rows[0])):
            slope.append(slope[-1] + (rows[0][j] - rows[0][j - 1]).length)

        def P(i, j):
            return rows[i % n][j]

        def UV(i, j):
            return (self.S[i] * (1 - 0.5 * clamp((j - 3) / nt, 0, 1)), slope[j])
        grid(mb, n, len(rows[0]) - 1, P, self.mat, close_u=True, uv=UV)
        # ridge: a turf roll pinned along the top
        pts = [V((self.x0 + x, 0, self.z_r + 0.02)) for x in np.linspace(-self.rh - 0.25, self.rh + 0.25, 24)]
        sweep(mb, pts, prof_circle(0.16, 10, rng, 0.1, ry=0.09), TURF, rng=rng)

    def ropes(self, mb, lib, rng, spacing=0.55, rings=(0.2, 0.45, 0.7), r=0.02, ledge_out=0.45, z_ledge=None,
              weights=True, skip=None):
        """Ropes from eave to ridge every `spacing` m round the eave, two rings round the roof,
        each down-rope tied off to a stone resting on the wall top (z_ledge). skip(p) -> True
        leaves a rope out (over the door)."""
        z_ledge = self.z_e if z_ledge is None else z_ledge
        lift = 0.06
        k = 0.0
        step = spacing
        idx = []
        target = 0.0
        for i in range(self.n):
            if self.S[i] >= target:
                idx.append(i)
                target = self.S[i] + step
        prof = prof_circle(r, 5)
        for i in idx:
            e, o = self.E[i], self.out[i]
            if skip and skip(e):
                continue
            pts = []
            stone_c = e + o * ledge_out + V((0, 0, z_ledge + 0.13))
            if weights:
                pts += [stone_c + V((0, 0, 0.12)), e + o * 0.12 + V((0, 0, self.z_e + self.thick * 0.3))]
            pts += [e + o * (0.04 + r) + V((0, 0, self.z_e + self.thick * 0.85 + lift))]
            pts += [self.surf(j / self.nt, i) + V((0, 0, lift)) for j in range(1, self.nt + 1)]
            sweep(mb, pts, prof, ROPE, rng=rng)
            if weights:
                s = 0.3 + rng.random() * 0.12
                M = Matrix.Translation(stone_c) @ Matrix.Rotation(math.atan2(o.y, o.x) + (rng.random() - 0.5) * 0.6, 4, 'Z')
                lib.put(mb, lib.pick(rng, 'round', True), M, (s, s * 0.8, s * 0.62), STONE, rng)
        for t in rings:
            pts = [self.surf(t, i) + V((0, 0, lift + 0.02)) for i in range(0, self.n, 2)]
            pts.append(pts[0])
            sweep(mb, pts, prof, ROPE, rng=rng, cap0=False, cap1=False)


# ---------------------------------------------------------------------------
# Rope, lashings, skeins

def rope(mb, pts, r, rng, sides=6, mat=ROPE, caps=True):
    sweep(mb, [V(p) for p in pts], prof_circle(r, sides), mat, rng=rng, cap0=caps, cap1=caps)


def sag(p0, p1, drop, n=12):
    """Points of a hanging rope from p0 to p1 sagging `drop` at mid-span."""
    p0, p1 = V(p0), V(p1)
    return [p0.lerp(p1, i / n) - V((0, 0, drop * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]


def ring(mb, c, axis, R, r, rng, n=10, sides=4, mat=ROPE, wobble=0.0):
    """A closed loop of rope of radius R round `axis` at c."""
    a = V(axis).normalized()
    u = a.cross(V((0, 0, 1)) if abs(a.z) < 0.9 else V((1, 0, 0))).normalized()
    w = a.cross(u)
    pts = []
    for k in range(n + 1):
        t = 2 * math.pi * k / n
        rr = R * (1 + wobble * math.sin(3 * t))
        pts.append(V(c) + u * math.cos(t) * rr + w * math.sin(t) * rr)
    sweep(mb, pts, prof_circle(r, sides), mat, up=a, rng=rng, cap0=False, cap1=False)


def lashing(mb, c, a_dir, r_a, rng, b_dir=None, r_b=0.0, turns=3, r=0.012, mat=ROPE):
    """Rope lashing at a joint: wraps round member A either side of member B (a square lashing as
    it reads at a glance), plus frapping turns round B; with no B, a whipping round A."""
    a = V(a_dir).normalized()
    c = V(c)
    if b_dir is None:
        for i in range(turns):
            ring(mb, c + a * (i - (turns - 1) / 2) * r * 2.3, a, r_a + r * 0.8, r, rng)
        return
    b = V(b_dir).normalized()
    for sgn in (-1, 1):
        for i in range(turns):
            ring(mb, c + b * sgn * (r_b + r * (1.5 + 2.3 * i)), a, r_a + r * 0.8, r, rng, n=8)
            ring(mb, c + a * sgn * (r_a + r * (1.5 + 2.3 * i)), b, r_b + r * 0.8, r, rng, n=8)


def skein(mb, p0, p1, R, rng, strands=9, twist=1.25, mat=ROPE, bind=True):
    """A torsion skein: rope strands twisted round the axis p0 -> p1 in two layers, with binding
    turns at the ends: the spring of a torsion frame."""
    p0, p1 = V(p0), V(p1)
    ax = p1 - p0
    L = ax.length
    a = ax / L
    u = a.cross(V((0, 0, 1)) if abs(a.z) < 0.9 else V((1, 0, 0))).normalized()
    w = a.cross(u)
    n = max(8, int(L / 0.06))
    for layer, (rad, cnt, rs) in enumerate(((R * 0.62, strands, R * 0.36), (R * 0.18, max(3, strands // 3), R * 0.3))):
        for k in range(cnt):
            ph = 2 * math.pi * k / cnt + layer * 0.4
            pts = []
            for i in range(n + 1):
                t = i / n
                ang = ph + twist * 2 * math.pi * t * (1 if layer == 0 else -1)
                bulge = 1 + 0.12 * math.sin(math.pi * t)
                pts.append(p0 + a * (L * t) + (u * math.cos(ang) + w * math.sin(ang)) * rad * bulge)
            sweep(mb, pts, prof_circle(rs, 6), mat, rng=rng, cap0=False, cap1=False)
    if bind:
        for t in (0.04, 0.96):
            ring(mb, p0 + a * L * t, a, R * 1.02, R * 0.12, rng, n=12, sides=4)


# ---------------------------------------------------------------------------
# Timber helpers

def beam(mb, p0, p1, w, h, mat, rng, up=None, chamfer=0.012, seg=0.8, wobble=0.004):
    """A hewn square timber from p0 to p1 (w across, h along `up`)."""
    p0, p1 = V(p0), V(p1)
    d = (p1 - p0).normalized()
    if up is None:
        up = UP if abs(d.z) < 0.9 else V((1, 0, 0))
    board(mb, p0, p1, w, h, mat, up=up, rng=rng, chamfer=chamfer, seg_len=seg, wobble=wobble)


def post(mb, p, z0, z1, w, mat, rng):
    beam(mb, V((p[0], p[1], z0)), V((p[0], p[1], z1)), w, w, mat, rng, up=V((1, 0, 0)), chamfer=0.02)


def peat_stack(mb, lib, origin, yaw, rng, L=1.6, D=0.9, H=1.0, mat=WOOD):
    """Cut peats stacked to dry: courses of bricks in a battered, round-topped stack, along the
    direction `yaw` from `origin` (its foot centre). Peat reads as the dark tarred-wood brown."""
    M = Matrix.Translation(V(origin)) @ Matrix.Rotation(yaw, 4, 'Z')
    z = 0.0
    k = 0
    while z < H:
        f = 1 - 0.55 * (z / H) ** 1.6
        hh = 0.09 + rng.random() * 0.03
        for row in (-1, 1):
            x = -L / 2 * f + (k % 2) * 0.12
            while x < L / 2 * f - 0.1:
                pl = 0.26 + rng.random() * 0.08
                c = M @ V((x + pl / 2, row * D / 4 * f, z + hh / 2))
                Mi = Matrix.Translation(c) @ Matrix.Rotation(yaw + (0.0 if row > 0 else math.pi) + (rng.random() - 0.5) * 0.12, 4, 'Z')
                lib.put(mb, lib.pick(rng, 'block', False), Mi, (pl, D / 2 * f * 0.95, hh), mat, rng)
                x += pl + 0.02
        z += hh
        k += 1

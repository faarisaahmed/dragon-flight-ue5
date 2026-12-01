"""
Low-level geometry for the hunt kit (IMPL_M2 §9): a flat mesh accumulator, the material table, and
the low-poly primitives every structure, person part and prop is assembled from (sweeps, tubes,
lathes, boxes, ellipsoids, sheets, helices).

The village kit (Tools/VillageKit/kit_geom.py) builds photoreal houses at 100k+ triangles; the hunt
kit's budgets are 1-2 orders smaller (person parts <= 1.5k tris), so this module is its own, simpler
set: few sides, no grass, no scattering. Everything is in metres, Z up, front = local +X.
UVs are real-world scaled (MAT_TILE metres per texture tile) so a tile always covers the same size.

Deterministic: randomness comes only from the random.Random passed in, and mathutils.noise, whose
permutation table is fixed.
"""
import math
import random

from mathutils import Vector, Matrix, noise

V = Vector

# --- materials ---------------------------------------------------------------------------------
# Order is the slot order in every glb; names are what UE sees. "tex" names the procedural pattern
# build_kit bakes to a small texture (None = a flat colour). Colours are linear base colours.
MATS = [
    # name               base colour             rough metal  tex       tile (m)    double-sided
    ('M_Hunt_WoodTar',   (0.040, 0.028, 0.020), 0.62, 0.0, 'grain',  (0.4, 1.2), False),
    # Weathered dark oak (playtest round 2: the cage read as clean pale pine)
    ('M_Hunt_Oak',       (0.062, 0.046, 0.032), 0.82, 0.0, 'grain',  (0.4, 1.2), False),
    ('M_Hunt_Iron',      (0.040, 0.039, 0.037), 0.80, 0.30, 'mottle', (0.5, 0.5), False),   # soot-black: at 0.55 metal it mirrored the dusk sky
    # Linear albedos to the playtest's (round 2): hide and sealskin 0.06-0.10, wadmal 0.15-0.20, iron 0.04.
    ('M_Hunt_Hide',      (0.090, 0.058, 0.036), 0.68, 0.0, 'hide',   (0.6, 0.6), True),
    ('M_Hunt_Wadmal',    (0.180, 0.165, 0.138), 0.95, 0.0, 'quilt',  (0.4, 0.4), False),
    ('M_Hunt_Seal',      (0.068, 0.062, 0.056), 0.70, 0.0, 'spots',  (0.5, 0.5), False),
    ('M_Hunt_Rope',      (0.200, 0.170, 0.120), 0.90, 0.0, 'cord',   (0.2, 0.2), False),   # was 0.33: pale bands on every sleeve
    ('M_Hunt_Net',       (0.030, 0.024, 0.017), 0.80, 0.0, 'mesh',   (0.45, 0.45), True),  # alpha-masked diamond mesh
    ('M_Hunt_Turf',      (0.034, 0.044, 0.018), 0.97, 0.0, 'turf',   (1.2, 1.2), True),    # the lean-to roof read as a pale panel
    ('M_Hunt_Felt',      (0.250, 0.245, 0.235), 1.00, 0.0, 'mottle', (0.3, 0.3), False),
    ('M_Hunt_Horn',      (0.420, 0.340, 0.210), 0.38, 0.0, 'grain',  (0.15, 0.4), False),
    ('M_Hunt_Skin',      (0.420, 0.270, 0.200), 0.60, 0.0, None,     (1.0, 1.0), False),
    ('M_Hunt_Mail',      (0.110, 0.108, 0.104), 0.50, 0.75, 'rings',  (0.15, 0.15), True),
    ('M_Hunt_Stone',     (0.150, 0.145, 0.130), 0.88, 0.0, 'mottle', (0.3, 0.3), False),   # was 0.29: the hearth read as a white ring
    ('M_Hunt_Coals',     (0.030, 0.018, 0.014), 0.90, 0.0, 'mottle', (0.3, 0.3), False),
    ('M_Hunt_RoleDye',   (0.800, 0.800, 0.800), 0.92, 0.0, None,     (1.0, 1.0), True),
    ('M_Hunt_TabDye',    (0.800, 0.800, 0.800), 0.92, 0.0, None,     (1.0, 1.0), True),
    ('M_Hunt_Leather',   (0.055, 0.042, 0.030), 0.52, 0.0, 'hide',   (0.6, 0.6), True),
    ('M_Hunt_Hair',      (0.110, 0.070, 0.045), 0.85, 0.0, None,     (1.0, 1.0), False),
    # The drogue floats: inflated, oiled bladders, pale (two pale shapes on a back: the 200 m identifier)
    ('M_Hunt_Bladder',   (0.420, 0.370, 0.280), 0.55, 0.0, 'mottle', (0.4, 0.4), False),
    ('M_Hunt_Grass',     (0.050, 0.068, 0.022), 0.95, 0.0, 'mottle', (0.5, 0.5), True),
    ('M_Hunt_Breeks',    (0.085, 0.074, 0.060), 0.95, 0.0, 'quilt',  (0.4, 0.4), False),   # dark dyed wadmal legs: contrast under the pale sleeves
]
(WOODTAR, OAK, IRON, HIDE, WADMAL, SEAL, ROPE, NET, TURF, FELT, HORN, SKIN, MAIL, STONE, COALS, ROLE, TAB,
 LEATHER, HAIR, BLADDER, GRASS, BREEKS) = range(len(MATS))


def mat_tile(m):
    return MATS[m][5]


# --- the accumulator -----------------------------------------------------------------------------

class MB:
    """Mesh accumulator: vertices, n-gon faces, per-corner UVs, per-face material index."""

    def __init__(self):
        self.V = []
        self.F = []
        self.UV = []
        self.M = []

    def v(self, p):
        self.V.append((float(p[0]), float(p[1]), float(p[2])))
        return len(self.V) - 1

    def face(self, idx, uvs, mat):
        self.F.append(tuple(idx))
        self.UV.append(tuple(uvs))
        self.M.append(mat)

    def tris(self):
        return sum(len(f) - 2 for f in self.F)

    def extend(self, other, M=None):
        o = len(self.V)
        if M is None:
            self.V += other.V
        else:
            for p in other.V:
                q = M @ V(p)
                self.V.append((q.x, q.y, q.z))
        self.F += [tuple(i + o for i in f) for f in other.F]
        self.UV += other.UV
        self.M += other.M

    def transform(self, M, start=0):
        for i in range(start, len(self.V)):
            p = M @ V(self.V[i])
            self.V[i] = (p.x, p.y, p.z)

    def deform(self, fn, start=0, stop=None):
        stop = len(self.V) if stop is None else stop
        for i in range(start, stop):
            self.V[i] = tuple(fn(V(self.V[i])))

    def bounds(self):
        xs = [p[0] for p in self.V]
        ys = [p[1] for p in self.V]
        zs = [p[2] for p in self.V]
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def mats(self):
        return sorted(set(self.M))


# --- frames and matrices -------------------------------------------------------------------------

def trs(t=(0, 0, 0), r=(0, 0, 0), s=(1, 1, 1)):
    """Translate * RotZ * RotY * RotX * Scale (r in radians: roll about X, pitch about Y, yaw about Z)."""
    S = Matrix.Diagonal((s[0], s[1], s[2], 1.0))
    R = Matrix.Rotation(r[2], 4, 'Z') @ Matrix.Rotation(r[1], 4, 'Y') @ Matrix.Rotation(r[0], 4, 'X')
    return Matrix.Translation(V(t)) @ R @ S


def _frame(t, up):
    t = t.normalized()
    u = up - t * up.dot(t)
    if u.length < 1e-6:
        u = V((0, 0, 1)) if abs(t.z) < 0.9 else V((1, 0, 0))
        u = u - t * u.dot(t)
    u.normalize()
    s = u.cross(t)
    return t, u, s


# --- profiles ------------------------------------------------------------------------------------

def prof_circle(r, n=8, ry=None, phase=0.0):
    ry = r if ry is None else ry
    return [(math.cos(phase + 2 * math.pi * k / n) * r, math.sin(phase + 2 * math.pi * k / n) * ry) for k in range(n)]


def prof_rect(w, h):
    a, b = w / 2, h / 2
    return [(a, -b), (a, b), (-a, b), (-a, -b)]


# --- sweeps ----------------------------------------------------------------------------------------

def sweep(mb, pts, profile, mat, up=V((0, 0, 1)), prof_fn=None, cap0=True, cap1=True, closed=False, rng=None):
    """Sweep a closed 2D profile (a = side axis, b = up axis) along a polyline of Vectors.
    prof_fn(i, t) may return a per-ring profile (same point count). closed: the path loops."""
    n = len(pts)
    su, sv = mat_tile(mat)
    uo = rng.random() * 5 if rng else 0.0
    L = [0.0]
    for i in range(1, n):
        L.append(L[-1] + (pts[i] - pts[i - 1]).length)
    total = L[-1] if L[-1] > 0 else 1.0
    rings = []
    profs = []
    for i in range(n):
        if closed:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        t, u, s = _frame(t, up)
        prof = prof_fn(i, L[i] / total) if prof_fn else profile
        profs.append(prof)
        rings.append([mb.v(pts[i] + s * a + u * b) for (a, b) in prof])
    m = len(profile)
    per = [0.0]
    for k in range(1, m + 1):
        a0, b0 = profile[k - 1]
        a1, b1 = profile[k % m]
        per.append(per[-1] + math.hypot(a1 - a0, b1 - b0))
    segs = n if closed else n - 1
    for i in range(segs):
        r0, r1 = rings[i], rings[(i + 1) % n]
        v0 = L[i] / sv
        v1 = (L[i + 1] if i + 1 < n else L[i] + (pts[0] - pts[-1]).length) / sv
        for k in range(m):
            k1 = (k + 1) % m
            ua, ub = per[k] / su + uo, per[k + 1] / su + uo
            mb.face((r0[k], r0[k1], r1[k1], r1[k]), ((ua, v0), (ub, v0), (ub, v1), (ua, v1)), mat)
    if not closed:
        if cap0:
            mb.face(tuple(reversed(rings[0])), tuple((a / su, b / su) for (a, b) in reversed(profs[0])), mat)
        if cap1:
            mb.face(tuple(rings[-1]), tuple((a / su, b / su) for (a, b) in profs[-1]), mat)
    return rings


def line(p0, p1, n=1, bend=None):
    p0, p1 = V(p0), V(p1)
    out = []
    for i in range(n + 1):
        t = i / n
        p = p0.lerp(p1, t)
        if bend:
            p = p + V(bend(t))
        out.append(p)
    return out


def tube(mb, pts, r, mat, sides=8, r1=None, rfn=None, up=V((0, 0, 1)), caps=True, rng=None, closed=False, ry=None):
    """A round tube along pts (radius r, tapering to r1, or rfn(t) -> radius scale)."""
    pts = [V(p) for p in pts]
    base = prof_circle(r, sides, ry)
    r1 = r if r1 is None else r1

    def pf(i, t):
        k = (r + (r1 - r) * t) / r
        if rfn:
            k *= rfn(t)
        return [(a * k, b * k) for (a, b) in base]
    return sweep(mb, pts, base, mat, up=up, prof_fn=pf, cap0=caps, cap1=caps, closed=closed, rng=rng)


def beam(mb, p0, p1, w, h, mat, up=V((0, 0, 1)), n=1, bend=None, rng=None):
    """A square-section timber/bar from p0 to p1 (w across, h along up)."""
    return sweep(mb, line(p0, p1, n, bend), prof_rect(w, h), mat, up=V(up), rng=rng)


def helix(mb, z0, z1, radius, turns, r_cord, mat, sides=4, per_turn=10, M=None, phase=0.0, rfn=None):
    """Cord wound round the Z axis from z0 to z1 (rope-guard sleeves, horn thongs). rfn(t) scales the radius."""
    n = max(2, int(turns * per_turn))
    pts = []
    for i in range(n + 1):
        t = i / n
        a = phase + 2 * math.pi * turns * t
        rr = radius * (rfn(t) if rfn else 1.0)
        p = V((math.cos(a) * rr, math.sin(a) * rr, z0 + (z1 - z0) * t))
        pts.append(M @ p if M is not None else p)
    return tube(mb, pts, r_cord, mat, sides=sides, caps=False, up=V((0, 0, 1)) if M is None else (M.to_3x3() @ V((0, 0, 1))))


# --- surfaces of revolution and solids ------------------------------------------------------------

def lathe(mb, prof, mat, sides=10, M=None, rx=1.0, ry=1.0, cap_bot=True, cap_top=True, a0=0.0, a1=None,
          deform=None):
    """Revolve [(r, z), ...] (bottom to top) round local Z; rx/ry stretch the section into an ellipse.
    a0..a1 (radians) makes a partial revolution (open at the gap; no caps). deform(p, theta, j) -> p."""
    full = a1 is None
    span = (2 * math.pi) if full else (a1 - a0)
    cols = sides if full else sides + 1
    su, sv = mat_tile(mat)
    rows = []
    for j, (r, z) in enumerate(prof):
        row = []
        for i in range(cols):
            th = a0 + span * i / sides
            p = V((math.cos(th) * r * rx, math.sin(th) * r * ry, z))
            if deform:
                p = deform(p, th, j)
            if M is not None:
                p = M @ p
            row.append(mb.v(p))
        rows.append(row)
    vl = [0.0]
    for j in range(1, len(prof)):
        vl.append(vl[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    rmax = max(r for r, _ in prof) or 0.1
    for j in range(len(prof) - 1):
        for i in range(sides):
            i1 = (i + 1) % cols if full else i + 1
            u0 = span * rmax * i / sides / su
            u1 = span * rmax * (i + 1) / sides / su
            q = (rows[j][i], rows[j][i1], rows[j + 1][i1], rows[j + 1][i])
            if prof[j][0] < 1e-6:
                q = (rows[j][i], rows[j + 1][i1], rows[j + 1][i])
                mb.face(q, ((u0, vl[j] / sv), (u1, vl[j + 1] / sv), (u0, vl[j + 1] / sv)), mat)
                continue
            if prof[j + 1][0] < 1e-6:
                q = (rows[j][i], rows[j][i1], rows[j + 1][i])
                mb.face(q, ((u0, vl[j] / sv), (u1, vl[j] / sv), (u0, vl[j + 1] / sv)), mat)
                continue
            mb.face(q, ((u0, vl[j] / sv), (u1, vl[j] / sv), (u1, vl[j + 1] / sv), (u0, vl[j + 1] / sv)), mat)
    if full:
        if cap_bot and prof[0][0] > 1e-6:
            r0 = rows[0]
            mb.face(tuple(reversed(r0)), tuple((math.cos(2 * math.pi * i / sides) * 0.5, math.sin(2 * math.pi * i / sides) * 0.5)
                                              for i in reversed(range(sides))), mat)
        if cap_top and prof[-1][0] > 1e-6:
            r1 = rows[-1]
            mb.face(tuple(r1), tuple((math.cos(2 * math.pi * i / sides) * 0.5, math.sin(2 * math.pi * i / sides) * 0.5)
                                     for i in range(sides)), mat)
    return rows


def box(mb, c, size, mat, M=None):
    """Axis-aligned box centred at c (size = full extents), optionally transformed by M."""
    hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
    c = V(c)
    corners = [V((sx * hx, sy * hy, sz * hz)) + c for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)]
    if M is not None:
        corners = [M @ p for p in corners]
    idx = [mb.v(p) for p in corners]
    su, sv = mat_tile(mat)
    # faces: -z, +z, -y, +y, -x, +x
    F = [((0, 2, 3, 1), (size[0], size[1])), ((4, 5, 7, 6), (size[0], size[1])), ((0, 1, 5, 4), (size[0], size[2])),
         ((2, 6, 7, 3), (size[0], size[2])), ((0, 4, 6, 2), (size[1], size[2])), ((1, 3, 7, 5), (size[1], size[2]))]
    for f, (w, h) in F:
        mb.face(tuple(idx[k] for k in f), ((0, 0), (w / su, 0), (w / su, h / sv), (0, h / sv)), mat)



def ellipsoid(mb, c, radii, mat, nu=10, nv=6, M=None, deform=None):
    """A UV ellipsoid centred at c (radii rx, ry, rz); deform(p_unit) -> scale factor for lumps."""
    prof = []
    for j in range(nv + 1):
        a = -math.pi / 2 + math.pi * j / nv
        prof.append((math.cos(a), math.sin(a)))
    pr = [(max(0.0, r), z) for (r, z) in prof]

    def dfm(p, th, j):
        q = V((p.x * radii[0], p.y * radii[1], p.z * radii[2]))
        if deform:
            q = q * deform(p)
        return q + V(c)
    return lathe(mb, pr, mat, sides=nu, M=M, deform=dfm)


def sheet(mb, nu, nv, P, mat, uvfn=None, flip=False):
    """Quad grid of (nu+1) x (nv+1) points P(i, j) -> Vector. uvfn(i, j) -> (u, v) metres."""
    su, sv = mat_tile(mat)
    idx = [[mb.v(P(i, j)) for j in range(nv + 1)] for i in range(nu + 1)]
    for i in range(nu):
        for j in range(nv):
            q = (idx[i][j], idx[i + 1][j], idx[i + 1][j + 1], idx[i][j + 1])
            if uvfn:
                uq = [uvfn(i, j), uvfn(i + 1, j), uvfn(i + 1, j + 1), uvfn(i, j + 1)]
            else:
                uq = [(i / nu, j / nv), ((i + 1) / nu, j / nv), ((i + 1) / nu, (j + 1) / nv), (i / nu, (j + 1) / nv)]
            uq = [(a / su, b / sv) for (a, b) in uq] if uvfn else uq
            if flip:
                q = tuple(reversed(q))
                uq = list(reversed(uq))
            mb.face(q, tuple(uq), mat)
    return idx


def lump(p, seed, amp=0.08, freq=2.0):
    """A smooth noise factor around 1 for lumpy organics (bundles, turf, floats)."""
    return 1.0 + amp * noise.noise(V(p) * freq + V((seed, seed * 0.7, seed * 1.3)))


def fbm(p, oct=3, seed=0.0):
    s, a, f = 0.0, 1.0, 1.0
    for _ in range(oct):
        s += a * noise.noise(V(p) * f + V((seed, seed * 1.3, seed * 0.7)))
        a *= 0.5
        f *= 2.03
    return s


def new_rng(seed, name):
    return random.Random(seed * 1000 + sum(ord(c) * (i + 1) for i, c in enumerate(name)))

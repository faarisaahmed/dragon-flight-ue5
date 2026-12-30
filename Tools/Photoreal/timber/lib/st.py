"""Core of the stone-and-turf buildings (numpy): a bag of geometry per material, instancing, wood, rope, paths, noise, and the .glb writer.

Metres, Z up; the writer turns it into glTF's Y up. Textures are never embedded: a .glb names the shared files in ../Materials and
../Plants/textures by relative path, so nothing is stored twice.
COLOR_0 is PAINT in every slot (a multiplier 0..1 on the base colour, linear), as plain glTF defines it.
TEXCOORD_1 in the pl_* slots only: x = bend weight 0 root..1 tip, y = phase per blade (for wind; optional).
ST_Earth and ST_Shingle are alpha-tested: base colour alpha x COLOR_0 alpha > 0.5. Their cover 0..1 travels in uv1 until it is written.
Round 2 of ../st.py, which stays as it is because the harbour and timber kits stand on it.
"""
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
PR = os.path.join(ROOT, "Data", "Photoreal")
OUT = os.path.join(PR, "Village")
CACHE = os.path.join(PR, "_cache", "stone_turf")
MATDIR = os.path.join(PR, "Materials")
MAN = json.load(open(os.path.join(MATDIR, "MANIFEST.json")))["sets"]
F = np.float32
os.makedirs(CACHE, exist_ok=True)

# own sets (mats.py) are kept in their own small manifest, so that the shared one is not touched
_own = os.path.join(MATDIR, "MANIFEST_stone_turf.json")
if os.path.exists(_own):
    MAN.update(json.load(open(_own))["sets"])
RES = dict(GneissLichen="", LivingTurf="_2K")          # everything else 2K: at least 13 px/cm on these tiles


def tile(m):
    return MAN[m]["tile_m"]


def norm(v, eps=1e-9):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), eps)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def vnormals(p, t):
    n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    r = np.stack([sum(np.bincount(t[:, k], n[:, c], len(p)) for k in range(3)) for c in range(3)], 1)
    return norm(r)


# ------------------------------------------------------------------------------------------------ noise
class Noise:
    """Smooth 3D value noise, vectorised. n(p, freq, octaves) in about -1..1."""

    def __init__(self, seed):
        self.g = np.random.default_rng(seed).random((64, 64, 64)).astype(F) * 2 - 1

    def _one(self, p):
        i = np.floor(p).astype(np.int64)
        f = p - i
        f = f * f * f * (f * (f * 6 - 15) + 10)
        i &= 63
        j = (i + 1) & 63
        g = self.g
        x0, y0, z0, x1, y1, z1 = i[..., 0], i[..., 1], i[..., 2], j[..., 0], j[..., 1], j[..., 2]
        fx, fy, fz = f[..., 0], f[..., 1], f[..., 2]
        a = g[x0, y0, z0] * (1 - fx) + g[x1, y0, z0] * fx
        b = g[x0, y1, z0] * (1 - fx) + g[x1, y1, z0] * fx
        c = g[x0, y0, z1] * (1 - fx) + g[x1, y0, z1] * fx
        d = g[x0, y1, z1] * (1 - fx) + g[x1, y1, z1] * fx
        return ((a * (1 - fy) + b * fy) * (1 - fz) + (c * (1 - fy) + d * fy) * fz) * 1.6

    def __call__(self, p, freq=1.0, octaves=3, gain=.5):
        p = np.asarray(p, float)
        if p.shape[-1] == 2:
            p = np.concatenate([p, np.zeros(p.shape[:-1] + (1,))], -1)
        o, a, s = 0, 1.0, 0.0
        for k in range(octaves):
            o = o + a * self._one(p * freq * 2 ** k + 17.3 * k)
            s += a
            a *= gain
        return o / s ** .7


# ------------------------------------------------------------------------------------------------ geometry
class Geo:
    def __init__(self):
        self.p = {}
        self.sock = {}

    def add(self, mat, pos, tri, uv, col=1.0, nrm=None, uv1=None):
        pos = np.asarray(pos, float).reshape(-1, 3)
        tri = np.asarray(tri, np.int64).reshape(-1, 3)
        n = len(pos)
        if n == 0 or len(tri) == 0:
            return self
        col = np.asarray(col, float)
        col = np.array(np.broadcast_to(col[..., None] if col.ndim == 1 and len(col) == n and n != 3 else col, (n, 3)))
        if nrm is None:
            nrm = vnormals(pos, tri)
        self.p.setdefault(mat, []).append((pos.astype(F), np.asarray(nrm, F).reshape(-1, 3), np.asarray(uv, F).reshape(-1, 2), col.astype(F),
                                           tri, None if uv1 is None else np.asarray(uv1, F).reshape(-1, 2)))
        return self

    def merged(self, mat):
        ps = self.p[mat]
        if len(ps) > 1:
            off = np.cumsum([0] + [len(q[0]) for q in ps[:-1]])
            u1 = None if all(q[5] is None for q in ps) else np.concatenate([np.zeros((len(q[0]), 2), F) if q[5] is None else q[5] for q in ps])
            self.p[mat] = [tuple(np.concatenate([q[k] for q in ps]) for k in range(4)) + (np.concatenate([q[4] + o for q, o in zip(ps, off)]), u1)]
        return self.p[mat][0]

    def join(self, o):
        for m, ps in o.p.items():
            self.p.setdefault(m, []).extend(ps)
        return self

    def moved(self, M=np.eye(3), T=(0, 0, 0)):
        g, M = Geo(), np.asarray(M, float)
        flip = np.linalg.det(M) < 0
        for m, ps in self.p.items():
            g.p[m] = [((q[0] @ M.T + T).astype(F), norm(q[1] @ np.linalg.inv(M)).astype(F), q[2], q[3], q[4][:, ::-1] if flip else q[4], q[5]) for q in ps]
        return g

    def tris(self, by=False):
        d = {m: sum(len(q[4]) for q in ps) for m, ps in self.p.items()}
        return d if by else sum(d.values())

    def bounds(self):
        a = np.concatenate([q[0] for ps in self.p.values() for q in ps])
        return a.min(0), a.max(0)

    def paint(self, fn, mats=None):
        """col *= fn(pos, nrm) for all or some materials."""
        for m in self.p:
            if mats is None or m in mats or (mats == "PR" and not m.startswith("pl_")):
                self.p[m] = [(q[0], q[1], q[2], (q[3] * fn(q[0], q[1])).astype(F), q[4], q[5]) for q in self.p[m]]


def rotz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def frame(x=None, y=None, z=None):
    """Rotation matrix with columns X, Y, Z from two given axes (the first given is kept exactly)."""
    if x is not None and z is not None:
        x = norm(np.asarray(x, float)); y = norm(np.cross(z, x)); z = np.cross(x, y)
    elif x is not None:
        x = norm(np.asarray(x, float)); z = norm(np.cross(x, y)); y = np.cross(z, x)
    else:
        y = norm(np.asarray(y, float)); x = norm(np.cross(y, z)); z = np.cross(x, y)
    return np.stack([x, y, z], 1)


# ------------------------------------------------------------------------------------------------ the writer
def _mat(name):
    """(relative folder, base, normal, orm, trans, two sided)"""
    if name.startswith("pl_"):
        d = os.path.join(PR, "Plants", "textures")
        f = {x[len(name) + 1:].rsplit("_", 1)[0]: x for x in os.listdir(d) if x.startswith(name + "_")}
        return "../Plants/textures/", f["diff"], f.get("nor_gl"), f.get("arm"), f.get("trans"), not name.startswith("pl_far")
    two = name in ("BirchBark", "HeatherThatch", "HB_DryCod")
    if name in MAN and "_2K" in MAN[name].get("files", {}).get("BaseColor", ""):
        f = MAN[name]["files"]
        return f"../Materials/{name}/", f["BaseColor"], f["Normal"], f["ORM"], None, two
    r = RES.get(name, "_2K")
    if not os.path.exists(os.path.join(MATDIR, name, f"T_{name}_BaseColor{r}.jpg")):
        r = ""
    return f"../Materials/{name}/", f"T_{name}_BaseColor{r}.jpg", f"T_{name}_Normal{r}.jpg", f"T_{name}_ORM{r}.jpg", None, two


ALPHA = ("ST_Earth", "ST_Shingle")
# linear albedo that the visible faces of a slot must have on average (texture mean x paint, by area)
BAND = {"ST_Stockfish": (.13, .30), "ST_Gneiss": (.16, .28), "ST_GneissCrust": (.17, .29), "ST_Basalt": (.085, .14), "ST_BasaltCrust": (.10, .17), "ST_TurfOld": (.09, .16), "ST_TurfRust": (.09, .16),
        "ST_SodMat": (.08, .17), "ST_Thatch": (.13, .24), "ST_PeatDry": (.04, .06), "ST_Earth": (.09, .18), "ST_Shingle": (.10, .19), "ST_Boards": (.14, .28), "pl_grass": (.10, .30)}


def albedo(geo):
    """{slot: area-weighted mean linear albedo}; skips faces that look down or stand in the dark back of a stone (paint < .35)"""
    r = {}
    for m in geo.p:
        p, n, uv, c, t, u1 = geo.merged(m)
        a = np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1)
        k = c[t].mean((1, 2)); a = a * (k > .35) + 1e-12
        base = .20 if m == "pl_grass" else (MAN.get(m) or {}).get("mean_linear_albedo", .1)
        r[m] = float((a * k).sum() / a.sum() * base)
    return r


def slot(name):
    return name if name.startswith("pl_") else "PR_" + name


GLOW = dict(HB_Embers=14.0)                              # slots that shine by themselves: strength on their Emissive picture


def write(path, name, geo, lights=()):
    """lights: (name, position, colour, watts) -> point lights in the file (KHR_lights_punctual)"""
    buf, views, acc, images, textures, gm, prims, ext = bytearray(), [], [], [], [], [], [], set()

    def put(a, target, ctype, typ, mm=False, nz=False):
        while len(buf) % 4:
            buf.append(0)
        b = a.tobytes()
        views.append(dict(buffer=0, byteOffset=len(buf), byteLength=len(b), target=target))
        buf.extend(b)
        d = dict(bufferView=len(views) - 1, componentType=ctype, count=len(a), type=typ)
        if mm:
            d["min"], d["max"] = [float(x) for x in a.min(0)], [float(x) for x in a.max(0)]
        if nz:
            d["normalized"] = True
        acc.append(d)
        return len(acc) - 1

    def tex(uri):
        images.append(dict(uri=uri, name=os.path.splitext(os.path.basename(uri))[0]))
        textures.append(dict(source=len(images) - 1, sampler=0))
        return dict(index=len(images) - 1)
    gl = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(F)  # noqa: E731
    total = 0
    for m in sorted(geo.p):
        p, n, uv, c, t, u1 = geo.merged(m)
        ar = np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1)
        t = t[np.isfinite(ar) & (ar > 4e-10)]
        if not len(t):
            continue
        used = np.unique(t)
        rm = np.zeros(len(p), np.int64)
        rm[used] = np.arange(len(used))
        p, n, uv, c, t = p[used], norm(n[used]), uv[used], c[used], rm[t]
        total += len(t)
        at = dict(POSITION=put(gl(p), 34962, 5126, "VEC3", True), NORMAL=put(gl(n), 34962, 5126, "VEC3"),
                  COLOR_0=put((np.clip(np.concatenate([c, np.ones((len(c), 1)) if m not in ALPHA or u1 is None else 1 / (2 - np.clip(u1[used][:, :1], 0, 1))], 1), 0, 1) * 255 + .5).astype(np.uint8), 34962, 5121, "VEC4", nz=True))
        q = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
        if q.min() >= 0 and q.max() <= 1:                                                         # atlas slots: 16 bit is enough
            at["TEXCOORD_0"] = put((q * 65535 + .5).astype(np.uint16), 34962, 5123, "VEC2", nz=True)
        else:
            at["TEXCOORD_0"] = put(q.astype(F), 34962, 5126, "VEC2")
        if u1 is not None and m not in ALPHA:
            at["TEXCOORD_1"] = put((np.clip(u1[used], 0, 1) * 65535 + .5).astype(np.uint16), 34962, 5123, "VEC2", nz=True)
        ix = put(t.astype(np.uint32).reshape(-1), 34963, 5125, "SCALAR")
        d, b, nor, orm, tr, two = _mat(m)
        g = dict(name=slot(m), doubleSided=two, pbrMetallicRoughness=dict(baseColorTexture=tex(d + b), metallicFactor=0.0 if m.startswith("pl_") else 1.0, roughnessFactor=1.0))
        if m in ALPHA:
            g["alphaMode"], g["alphaCutoff"] = "MASK", .5
        if orm:
            g["pbrMetallicRoughness"]["metallicRoughnessTexture"] = tex(d + orm)
            g["occlusionTexture"] = dict(g["pbrMetallicRoughness"]["metallicRoughnessTexture"])
        if nor:
            g["normalTexture"] = tex(d + nor)
        if m in GLOW:
            g["emissiveFactor"], g["emissiveTexture"] = [1.0, 1.0, 1.0], tex(f"{d}T_{m}_Emissive_2K.jpg")
            g["extensions"] = dict(KHR_materials_emissive_strength=dict(emissiveStrength=GLOW[m]))
            ext.add("KHR_materials_emissive_strength")
        if tr:
            g["extensions"] = dict(KHR_materials_diffuse_transmission=dict(diffuseTransmissionFactor=.45, diffuseTransmissionColorTexture=tex(d + tr)))
            ext.add("KHR_materials_diffuse_transmission")
        gm.append(g)
        prims.append(dict(attributes=at, indices=ix, material=len(gm) - 1))
    while len(buf) % 4:
        buf.append(0)
    doc = dict(asset=dict(version="2.0", generator="stone_turf/st.py"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, name=name)],
               meshes=[dict(name=name, primitives=prims)], materials=gm, textures=textures, images=images,
               samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)], accessors=acc, bufferViews=views, buffers=[dict(byteLength=len(buf))])
    if lights:
        ext.add("KHR_lights_punctual")
        doc["extensions"] = dict(KHR_lights_punctual=dict(lights=[dict(name=n_, type="point", color=[float(x) for x in c_], intensity=round(w_ * 683 / (4 * np.pi), 1), extras=dict(watts=w_)) for n_, _, c_, w_ in lights]))
        for i_, (n_, p_, _, _) in enumerate(lights):
            doc["nodes"].append(dict(name=n_, translation=[float(p_[0]), float(p_[2]), float(-p_[1])], extensions=dict(KHR_lights_punctual=dict(light=i_))))
            doc["scenes"][0]["nodes"].append(i_ + 1)
    if ext:
        doc["extensionsUsed"] = sorted(ext)
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + 8 + len(buf)))
        f.write(struct.pack("<I4s", len(js), b"JSON") + js)
        f.write(struct.pack("<I4s", len(buf), b"BIN\0") + bytes(buf))
    os.replace(path + ".tmp", path)
    return total


# ------------------------------------------------------------------------------------------------ paths
class Path:
    """A line on the ground with arc length; N points to the right of travel... outward for counter-clockwise loops."""

    def __init__(self, pts, closed=False, ds=.03):
        p = np.asarray(pts, float)[:, :2]
        if closed:
            p = np.vstack([p, p[:1]])
        l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
        self.L, self.closed = float(l[-1]), closed
        self.n = max(8, int(self.L / ds))
        s = np.linspace(0, self.L, self.n + 1)
        self.s = s
        self.p = np.stack([np.interp(s, l, p[:, k]) for k in (0, 1)], 1)
        w = 5
        if closed:
            q = np.vstack([self.p[-w - 1:-1], self.p, self.p[1:w + 1]])
        else:
            q = np.vstack([self.p[:1] + (self.p[:1] - self.p[1:2]) * np.arange(w, 0, -1)[:, None], self.p, self.p[-1:] + (self.p[-1:] - self.p[-2:-1]) * np.arange(1, w + 1)[:, None]])
        t = norm(q[2 * w:] - q[:-2 * w])
        self.t = t
        self.nn = np.stack([t[:, 1], -t[:, 0]], 1)

    def at(self, s):
        s = np.asarray(s, float)
        o = 0
        if self.closed:
            s = np.mod(s, self.L)
        else:                       # straight on beyond the ends
            c = np.clip(s, 0, self.L)
            o = (s - c)[..., None]
            s = c
        g = lambda a: np.stack([np.interp(s, self.s, a[:, k]) for k in range(a.shape[1])], -1)  # noqa: E731
        t = norm(g(self.t))
        return g(self.p) + o * t, t, norm(g(self.nn))

    def near(self, q):
        return self.s[np.argmin(((self.p - np.asarray(q)[:2]) ** 2).sum(1))]


def superellipse(a, b, n=3.0, k=400, c=(0, 0)):
    t = np.linspace(0, 2 * np.pi, k, endpoint=False)
    x, y = np.cos(t), np.sin(t)
    return np.stack([c[0] + a * np.sign(x) * np.abs(x) ** (2 / n), c[1] + b * np.sign(y) * np.abs(y) ** (2 / n)], 1)


def rounded(corners, r, closed=False, k=10):
    """Polygon with arcs of radius r (or a list) at the corners."""
    c = [np.asarray(p, float) for p in corners]
    m = len(c)
    R = r if np.ndim(r) else [r] * m
    out = []
    for i, p in enumerate(c):
        if not closed and i in (0, m - 1) or R[i] <= 0:
            out.append(p)
            continue
        a, b = c[i - 1], c[(i + 1) % m]
        u, v = norm(a - p), norm(b - p)
        q0, q1 = p + u * R[i], p + v * R[i]
        for t in np.linspace(0, 1, k):
            out.append((1 - t) ** 2 * q0 + 2 * t * (1 - t) * p + t * t * q1)
    return np.array(out)


# ------------------------------------------------------------------------------------------------ sheets, boxes, tubes
def grid_tris(nu, nv, wrap_u=False):
    """vertex (i, j) = i * nv + j"""
    i, j = np.meshgrid(np.arange(nu if wrap_u else nu - 1), np.arange(nv - 1), indexing="ij")
    i2 = (i + 1) % nu
    a, b, c, d = i * nv + j, i2 * nv + j, i2 * nv + j + 1, i * nv + j + 1
    return np.stack([np.stack([a, b, c], -1), np.stack([a, c, d], -1)], -2).reshape(-1, 3)


def sheet(g, mat, P, uv, col=1.0, flip=False, out=None, away=None):
    """out: a direction (3,) or field (nu, nv, 3) the front must look to; away: a point it must look away from. Either beats flip."""
    nu, nv = P.shape[:2]
    t = grid_tris(nu, nv)
    if out is not None or away is not None:
        q = np.asarray(P, float).reshape(-1, 3)
        n = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]])
        d = q[t].mean(1) - np.asarray(away, float) if away is not None else np.broadcast_to(np.asarray(out, float), P.shape).reshape(-1, 3)[t[:, 0]]
        flip = (n * d).sum() < 0
    if flip:
        t = t[:, ::-1]
    c = np.asarray(col, float)
    c = c.reshape(nu * nv, -1) if c.ndim >= 2 else c
    if c.ndim == 2 and c.shape[1] == 1:
        c = np.repeat(c, 3, 1)
    g.add(mat, P.reshape(-1, 3), t, np.asarray(uv).reshape(-1, 2), c)


def tri_uv(pos, nrm, m, off=(0, 0)):
    """Box projection by the vertex normal, V up; call on meshes whose vertices were split by face()."""
    t = tile(m)
    a = np.abs(nrm).argmax(-1)
    u = np.where(a == 0, pos[..., 1], pos[..., 0])
    v = np.where(a == 2, pos[..., 1], pos[..., 2])
    return np.stack([u / t + off[0], v / t + off[1]], -1)


def split_box(P, N, T, idx=False):
    """Splits a mesh along the borders between box-projection sides (each triangle takes one side). -> P, N, T, side per vertex"""
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    side = np.abs(fn).argmax(1)
    key = T * 3 + side[:, None]
    uq, inv = np.unique(key, return_inverse=True)
    vi = uq // 3
    return (P[vi], N[vi], inv.reshape(-1, 3), uq % 3) + ((vi,) if idx else ())


NZ = Noise(77)


def tube(g, mat, pts, r, sides=8, col=1.0, cap=True, wob=0.0, end=None, uoff=0.0, seed=0, vrep=None, tmat=None, flat=None):
    """A round pole through pts; r scalar or per point. UV: wood runs along V; rope sets: strands."""
    P = np.asarray(pts, float)
    r = np.broadcast_to(np.asarray(r, float), (len(P),))
    d = np.diff(P, axis=0)
    T = norm(np.vstack([d[:1], d[1:] + d[:-1], d[-1:]]))
    a = np.cross(T[0], [0, 0, 1.0] if abs(T[0, 2]) < .9 else [1.0, 0, 0])
    A = [norm(a)]
    for i in range(1, len(P)):
        A.append(norm(A[-1] - T[i] * (A[-1] @ T[i])))
    A = np.array(A)
    B = np.cross(T, A)
    th = np.linspace(0, 2 * np.pi, sides + 1)
    rr = np.repeat(r[:, None], sides + 1, 1)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(d, axis=1))])
    ring = A[:, None] * np.cos(th)[None, :, None] + B[:, None] * np.sin(th)[None, :, None]
    if flat:                         # squashed in the local B direction
        ring = A[:, None] * np.cos(th)[None, :, None] + B[:, None] * np.sin(th)[None, :, None] * flat
    if wob:
        q = P[:, None] + ring * r[:, None, None]
        rr = rr * (1 + wob * NZ(q + seed * 3.7, 3.0, 2))
        rr[:, -1] = rr[:, 0]
    Q = P[:, None] + ring * rr[..., None]
    t = tile(mat)
    rope_ = "Rope" in mat
    if rope_:
        u, v = th / (2 * np.pi), L / (np.pi * 2 * r.mean())
    else:
        k = max(1, round(2 * np.pi * r.mean() / t * 1.0)) if 2 * np.pi * r.mean() > t * .7 else 2 * np.pi * r.mean() / t
        u, v = th / (2 * np.pi) * k + uoff, L / t + uoff * 1.7
    UV = np.stack([np.broadcast_to(u[None], rr.shape), np.broadcast_to(v[:, None], rr.shape)], -1)
    sheet(g, mat, Q, UV, col, flip=True)
    if cap:
        for e, s in ((0, -1), (-1, 1)):
            em = tmat or ("EndGrain" if not rope_ else mat)
            c = np.vstack([Q[e, :-1], P[e] + T[e] * s * r[e] * .06])
            uv = np.vstack([np.stack([.5 + .43 * np.cos(th[:-1]), .5 + .43 * np.sin(th[:-1])], 1), [[.5, .5]]])
            k = np.arange(sides)
            f = np.stack([k, (k + 1) % sides, np.full(sides, sides)], 1)
            if s < 0:
                f = f[:, ::-1]
            cc = np.asarray(col, float)
            g.add(em, c, f, uv, (cc if cc.ndim <= 1 and cc.size in (1, 3) else .8) * (end if end else .8), np.repeat((T[e] * s)[None], len(c), 0))


def pole(g, mat, a, b, r, rng, r1=None, sides=10, bow=.012, col=None, wob=.10, n=None, **k):
    """A branch or driftwood pole from a to b: not quite straight, not quite round, tapering."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a)
    n = n or max(4, int(L / .18))
    t = np.linspace(0, 1, n)[:, None]
    s = np.cross(b - a, rng.normal(size=3))
    P = a + (b - a) * t + norm(s) * np.sin(np.pi * t) * L * bow * rng.normal() + norm(np.cross(b - a, s)) * np.sin(2 * np.pi * t) * L * bow * .5 * rng.normal()
    r1 = r * .82 if r1 is None else r1
    c = np.array(wood_tint(rng)) if col is None else col
    tube(g, mat, P, r + (r1 - r) * t[:, 0], sides, c, wob=wob, uoff=rng.random(), seed=rng.random() * 9, **k)
    return P


def wood_tint(rng, lo=.80, hi=1.0):
    v = rng.uniform(lo, hi)
    w = rng.uniform(-.05, .05)
    return np.clip([v * (1 + w), v, v * (1 - w)], 0, 1)


def board(g, mat, a, b, w, t, up, rng, col=None, nl=None, nw=4, wear=.004, cup=.004, endwear=.02, twist=.0, taper=None, dirt=None):
    """A plank from a to b (centre line of its back... middle), width w along cross(dir, up), thickness t along up. Rounded worn edges,
    cupped, ends worn uneven. Closed shape."""
    a, b, up = (np.asarray(x, float) for x in (a, b, up))
    D = b - a
    L = np.linalg.norm(D)
    M = frame(x=D, y=up)                                  # X along, Y = up (thickness), Z = across
    nl = nl or max(3, int(L / .12) + 1)
    xs = np.linspace(0, L, nl)
    e = min(.006, t * .25, w * .2) * rng.uniform(.7, 1.4)
    # cross-section ring (z across, y thick), with rounded corners, denser on the faces
    zz = np.linspace(-1, 1, nw)
    top = [(z * (w / 2 - e), t / 2) for z in zz]
    bot = [(z * (w / 2 - e), -t / 2) for z in zz[::-1]]
    ring = np.array(top + [(w / 2, t / 2 - e), (w / 2, -t / 2 + e)] + bot + [(-w / 2, -t / 2 + e), (-w / 2, t / 2 - e)])
    k = len(ring)
    per = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([ring, ring[:1]]), axis=0), axis=1))])
    X = np.repeat(xs[:, None], k + 1, 1)
    R = np.vstack([ring, ring[:1]])
    Z, Y = np.repeat(R[None, :, 0], nl, 0), np.repeat(R[None, :, 1], nl, 0)
    sd = rng.random() * 99
    if taper is not None:
        Z = Z * np.interp(xs / L, [0, 1], taper)[:, None]
    q = np.stack([X + sd, Y * 2, Z], -1)
    Y = Y + cup * (Z / (w / 2)) ** 2 * rng.choice([-1, 1]) + wear * NZ(q, 6.0, 3) * np.sign(R[None, :, 1]) + .006 * NZ(np.stack([X * 0 + X, X * 0 + sd, X * 0], -1), .9, 1)
    Z = Z + (wear * 1.2) * NZ(q + 5, 4.0, 3) * np.sign(R[None, :, 0])
    en = endwear * NZ(np.stack([Z * 12 + sd, X * 0, X * 0], -1), 1.0, 2)
    X[0] += np.abs(en[0]) * .6
    X[-1] -= np.abs(en[-1]) * .6
    if twist:
        th = twist * (xs / L - .5)[:, None]
        Y, Z = Y * np.cos(th) - Z * np.sin(th), Y * np.sin(th) + Z * np.cos(th)
    P = a + np.stack([X, Y, Z], -1) @ M.T
    tl = tile(mat)
    o = rng.random(2)
    if mat in ("ST_Boards", "ST_Planks"):                                   # one drawn board per modelled board: face on one, back on the next
        kb = int(rng.integers(14)); mu = rng.choice([-1, 1])
        zz_ = np.clip(R[:, 0] / w * 1.0, -.5, .5) * min(1.0, w / .143) * mu
        us = (kb + .5 + zz_ * .93) / 14
        UV = np.stack([np.repeat(us[None], nl, 0), (X * rng.choice([-1, 1])) / tl * rng.uniform(.8, 1.2) + o[1]], -1)
    else:
        mu, mv, sc = rng.choice([-1, 1]), rng.choice([-1, 1]), rng.uniform(.78, 1.2)
        UV = np.stack([np.repeat(per[None], nl, 0) / tl * mu * sc + o[0], X / tl * mv * sc + o[1]], -1)
    c = wood_tint(rng) if col is None else np.asarray(col, float)
    C = np.repeat(np.repeat(c[None, None], nl, 0), k + 1, 1)
    if dirt is not None:
        q_ = np.asarray(dirt(P)); C = C * (q_ if q_.shape == P.shape else q_[..., None])
    sheet(g, mat, P, UV, C, flip=True)
    for i, s in ((0, -1), (-1, 1)):
        ct = P[i, :k]
        f = np.array([(0, j, j + 1) for j in range(1, k - 1)])
        # rings run so that +X caps face out
        if s < 0:
            f = f[:, ::-1]
        g.add(mat, ct, f, np.stack([(Z[i, :k] / tl * .4 + (o[1] if mat not in ("ST_Boards", "ST_Planks") else UV[i, 0, 0] + .5 / 14)), Y[i, :k] / tl * .3 + o[0]], 1), C[i, :k] * .7, np.repeat((M[:, 0] * s)[None], k, 0))


def beam(g, mat, a, b, w, h, up, rng, **k):
    board(g, mat, a, b, w, h, up, rng, nw=k.pop("nw", 4), wear=k.pop("wear", .008), cup=0, endwear=.03, **k)


def rope(g, pts, d, mat="HempRope", sides=7, col=None, rng=None, step=None):
    P = np.asarray(pts, float)
    tube(g, mat, P, d / 2, sides, np.array([.8, .78, .74]) if col is None else col, cap=False)


def catenary(a, b, sag, n=8):
    t = np.linspace(0, 1, n)[:, None]
    p = np.asarray(a) + (np.asarray(b) - np.asarray(a)) * t
    p[:, 2] -= (4 * sag * t * (1 - t))[:, 0]
    return p

"""Plant modelling core (numpy): vectorised blades, tubes and leaves, instancing, and a small .glb writer.

Everything is metres, Z up; the writer turns it into glTF's Y up. A plant is a Geo: per material, arrays of
position, normal, uv, colour and triangles.
Vertex colour (COLOR_0, linear bytes): R bend weight (0 at the root, 1 = moves the most), G phase (random per blade or leaf),
B tint variation (0.5 = none), A baked occlusion (1 = open, dark deep in the sward).
Textures are shared files in Data/Photoreal/Plants/textures, referenced by the .glb by relative name (never embedded).
"""
import json
import os
import struct

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUT = os.path.join(ROOT, "Data", "Photoreal", "Plants")
TEX = os.path.join(OUT, "textures")
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache")
F = np.float32
WIND_AZ = np.radians(-35.0)   # the way the wind blows in every combed plant (towards +x, a little -y); documented in the manifest


def norm(v, eps=1e-9):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), eps)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


class Geo:
    def __init__(self):
        self.p = {}

    def add(self, mat, pos, nrm, uv, col, tri):
        pos = np.asarray(pos, F).reshape(-1, 3)
        n = len(pos)
        col = np.array(np.broadcast_to(np.asarray(col, F), (n, 4)))
        self.p.setdefault(mat, []).append((pos, np.asarray(nrm, F).reshape(-1, 3), np.asarray(uv, F).reshape(-1, 2), col,
                                           np.asarray(tri, np.int64).reshape(-1, 3)))
        return self

    def merged(self, mat):
        ps = self.p[mat]
        if len(ps) > 1:
            off = np.cumsum([0] + [len(q[0]) for q in ps[:-1]])
            self.p[mat] = [tuple(np.concatenate([q[k] for q in ps]) for k in range(4)) + (np.concatenate([q[4] + o for q, o in zip(ps, off)]),)]
        return self.p[mat][0]

    def join(self, other):
        for m, ps in other.p.items():
            self.p.setdefault(m, []).extend(ps)
        return self

    @property
    def tris(self):
        return sum(len(q[4]) for ps in self.p.values() for q in ps)

    def bounds(self):
        a = np.concatenate([q[0] for ps in self.p.values() for q in ps])
        return a.min(0), a.max(0)

    def moved(self, M=np.eye(3), T=(0, 0, 0)):
        return Geo().stamp(self, np.asarray(M)[None], np.asarray(T, float)[None])

    def stamp(self, tpl, M, T, bend0=0.0, bends=1.0, phase=None, tint=None, ao=None):
        """Copies of tpl at N transforms (M: N,3,3 rotation*scale; T: N,3). bend = bend0 + bends * the template's own bend."""
        N = len(T)
        if N == 0:
            return self
        M, T = np.asarray(M, F), np.asarray(T, F)
        q = norm(np.linalg.inv(M).transpose(0, 2, 1)) if False else M
        b0, bs = np.broadcast_to(np.asarray(bend0, F), (N,)), np.broadcast_to(np.asarray(bends, F), (N,))
        for m in tpl.p:
            p, n, uv, c, t = tpl.merged(m)
            nv = len(p)
            P = np.einsum("nij,vj->nvi", M, p) + T[:, None]
            Nn = norm(np.einsum("nij,vj->nvi", q, n))
            C = np.repeat(c[None], N, 0).copy()
            C[..., 0] = np.clip(b0[:, None] + bs[:, None] * c[None, :, 0], 0, 1)
            if phase is not None:
                C[..., 1] = np.mod(c[None, :, 1] * 0.35 + np.broadcast_to(np.asarray(phase, F), (N,))[:, None], 1.0)
            if tint is not None:
                C[..., 2] = np.clip(c[None, :, 2] + np.broadcast_to(np.asarray(tint, F), (len(C),))[:, None] - 0.5, 0, 1)
            if ao is not None:
                C[..., 3] = c[None, :, 3] * np.broadcast_to(np.asarray(ao, F), (N,))[:, None]
            tri = (t[None] + (np.arange(N) * nv)[:, None, None]).reshape(-1, 3)
            self.add(m, P, Nn, np.repeat(uv[None], N, 0), C.reshape(-1, 4), tri)
        return self

    def save(self, path, name, mats=None):
        write_glb(path, name, self, mats or MATS)
        return self.tris


# ------------------------------------------------------------------------------------------------------------- materials
MATS = {}


def material(slot, alpha=False, trans=0.0, res="2k", rough=1.0, spec=1.0):
    """slot = the texture set's name: <slot>_diff, _nor_gl, _arm (+ _alpha as the diff's own alpha .png, + _trans)."""
    MATS[slot] = dict(slot=slot, alpha=alpha, trans=trans, res=res, rough=rough, spec=spec)
    return slot


def write_glb(path, name, geo, mats):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    buf, views, acc = bytearray(), [], []

    def put(a, target, ctype, typ, mm=False, nrmz=False):
        while len(buf) % 4:
            buf.append(0)
        b = a.tobytes()
        views.append(dict(buffer=0, byteOffset=len(buf), byteLength=len(b), target=target))
        buf.extend(b)
        d = dict(bufferView=len(views) - 1, componentType=ctype, count=len(a), type=typ)
        if mm:
            d["min"], d["max"] = [float(x) for x in a.min(0)], [float(x) for x in a.max(0)]
        if nrmz:
            d["normalized"] = True
        acc.append(d)
        return len(acc) - 1
    images, textures, gm, prims = [], [], [], []

    def tex(file):
        uri = "textures/" + file
        for i, im in enumerate(images):
            if im["uri"] == uri:
                return dict(index=i)
        images.append(dict(uri=uri, name=os.path.splitext(file)[0]))
        textures.append(dict(source=len(images) - 1, sampler=0))
        return dict(index=len(images) - 1)
    ext = set()
    for slot in geo.p:
        p, n, uv, c, t = geo.merged(slot)
        ar = np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1)
        t = t[ar > 4e-12]
        used = np.unique(t)
        rm = np.zeros(len(p), np.int64)
        rm[used] = np.arange(len(used))
        p, n, uv, c, t = p[used], norm(n[used]), uv[used], c[used], rm[t]
        gl = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(F)  # noqa: E731
        at = dict(POSITION=put(gl(p), 34962, 5126, "VEC3", True), NORMAL=put(gl(n), 34962, 5126, "VEC3"),
                  TEXCOORD_0=put(np.stack([uv[:, 0], 1 - uv[:, 1]], 1).astype(F), 34962, 5126, "VEC2"),
                  COLOR_0=put((np.clip(c, 0, 1) * 255 + 0.5).astype(np.uint8), 34962, 5121, "VEC4", nrmz=True))
        ix = put(t.astype(np.uint32).reshape(-1), 34963, 5125, "SCALAR")
        k = mats[slot]
        fs = {f.rsplit("_", 1)[0]: f for f in os.listdir(TEX) if f.startswith(slot + "_")}
        g = dict(name=slot, doubleSided=True, pbrMetallicRoughness=dict(baseColorTexture=tex(fs[slot + "_diff"]), metallicFactor=0.0, roughnessFactor=1.0))
        if slot + "_arm" in fs:
            g["pbrMetallicRoughness"]["metallicRoughnessTexture"] = tex(fs[slot + "_arm"])
            g["occlusionTexture"] = tex(fs[slot + "_arm"])
        if slot + "_nor_gl" in fs:
            g["normalTexture"] = tex(fs[slot + "_nor_gl"])
        if k["alpha"]:
            g["alphaMode"], g["alphaCutoff"] = "MASK", 0.4
        if k["trans"] > 0:
            e = dict(diffuseTransmissionFactor=k["trans"])
            if slot + "_trans" in fs:
                e["diffuseTransmissionColorTexture"] = tex(fs[slot + "_trans"])
            g["extensions"] = dict(KHR_materials_diffuse_transmission=e)
            ext.add("KHR_materials_diffuse_transmission")
        if k["spec"] < 1:       # litter, moss and peat swallow the sheen of a plain surface: without this the floor greys the whole field
            g.setdefault("extensions", {})["KHR_materials_specular"] = dict(specularFactor=k["spec"])
            ext.add("KHR_materials_specular")
        gm.append(g)
        prims.append(dict(attributes=at, indices=ix, material=len(gm) - 1))
    while len(buf) % 4:
        buf.append(0)
    doc = dict(asset=dict(version="2.0", generator="plib.py"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, name=name)],
               meshes=[dict(name=name, primitives=prims)], materials=gm, textures=textures, images=images,
               samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)], accessors=acc, bufferViews=views, buffers=[dict(byteLength=len(buf))])
    if ext:
        doc["extensionsUsed"] = sorted(ext)
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    with open(path + ".tmp", "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + 8 + len(buf)))
        f.write(struct.pack("<I4s", len(js), b"JSON") + js)
        f.write(struct.pack("<I4s", len(buf), b"BIN\0") + bytes(buf))
    os.replace(path + ".tmp", path)      # never a half-written file under a running render


# ---------------------------------------------------------------------------------------------------------------- blades
def grass_width(t):
    return np.minimum(1.0, 0.55 + 2.2 * t) * np.clip(1 - t ** 2.6, 0, 1) ** 0.85


def ribbons(geo, mat, root, az, L, W, pitch0, bend, strip, rng, segs=5, cols=2, power=1.3, daz=None, twist=None, fold=0.35, rnd=0.7,
            width=grass_width, v=(0.0, 1.0), bends=1.0, bend0=0.0, tint=None, ao0=0.35, aoh=0.05, floor=None, up=0.15, kink=None, col_r=None):
    """N blades. root (N,3); az heading; L length; W width; pitch0 lean from vertical at the root and bend = extra lean at the tip (rad);
    strip (N,2) u range in the blade atlas. cols 2 = flat with rounded normals, 3 = folded along the midrib."""
    N = len(root)
    if N == 0:
        return None
    root = np.asarray(root, float)
    A = lambda x, d=0.0: np.broadcast_to(np.asarray(d if x is None else x, float), (N,))[:, None]  # noqa: E731
    t = np.linspace(0, 1, segs + 1)[None]
    tm = (t[:, 1:] + t[:, :-1]) / 2
    pit = A(pitch0) + A(bend) * tm ** power
    if kink is not None:   # (where 0..1, extra angle): a broken blade
        pit = pit + A(kink[1]) * (tm > A(kink[0]))
    azi = A(az) + A(daz) * tm
    d = np.stack([np.sin(pit) * np.cos(azi), np.sin(pit) * np.sin(azi), np.cos(pit)], -1)
    P = np.concatenate([np.zeros((N, 1, 3)), np.cumsum(d * (A(L) / segs)[..., None], 1)], 1) + root[:, None]
    if floor is not None:
        fz = root[:, None, 2] + floor * (0.3 + rng.random((N, 1))) * np.minimum(1, t * 3)
        P[..., 2] = np.where(P[..., 2] < fz, fz + 0.15 * (P[..., 2] - fz) * 0, P[..., 2])
    dn = np.concatenate([d[:, :1], (d[:, 1:] + d[:, :-1]) / 2, d[:, -1:]], 1)
    dn = norm(dn)
    az2 = np.concatenate([azi, azi[:, -1:]], 1)
    side = np.stack([-np.sin(az2), np.cos(az2), 0 * az2], -1)
    nr = np.cross(dn, side)
    nr = norm(np.where((nr[..., 2:] < 0) & (np.abs(nr[..., 2:]) > 1e9), -nr, nr))
    if twist is not None:
        tw = A(twist) * t
        side, nr = side * np.cos(tw)[..., None] + nr * np.sin(tw)[..., None], nr * np.cos(tw)[..., None] - side * np.sin(tw)[..., None]
    w = (A(W) * width(t))[..., None] * 0.5
    u0, u1 = np.asarray(strip)[:, 0][:, None], np.asarray(strip)[:, 1][:, None]
    vv = v[0] + (v[1] - v[0]) * np.broadcast_to(t, (N, segs + 1))
    offs = [-1, 1] if cols == 2 else [-1, 0, 1]
    Ps, Ns, Us = [], [], []
    for o in offs:
        q = P + side * w * o
        n = nr + side * o * rnd
        if cols == 3 and o == 0:
            q = q - nr * w * fold
        if cols == 3 and o:
            n = nr - side * o * fold * 1.2
        n = norm(norm(n) * (1 - up) + np.array([0, 0, up]))
        Ps.append(q); Ns.append(n); Us.append(np.stack([np.broadcast_to((u0 + u1) / 2 + (u1 - u0) / 2 * o * 0.92, vv.shape), vv], -1))
    C = len(offs)
    P3, N3, U3 = np.stack(Ps, 2), np.stack(Ns, 2), np.stack(Us, 2)      # N, S+1, C, k
    ph = rng.random(N)[:, None]
    ti = A(tint, 0.5) + (0 if tint is not None else 0) + (rng.random((N, 1)) - 0.5) * 0.35
    bw = np.clip(A(bend0) + A(bends) * t ** 1.5, 0, 1)
    ao = np.clip(ao0 + (1 - ao0) * smooth(P[..., 2] - root[:, None, 2], 0, aoh), 0, 1)
    col = np.stack(np.broadcast_arrays(bw, ph, np.clip(ti, 0, 1), ao), -1)
    col = np.repeat(col[:, :, None], C, 2)
    n1 = (segs + 1) * C
    ids = np.arange(n1).reshape(segs + 1, C)
    q = []
    for s in range(segs):
        for c in range(C - 1):
            a, b, e, f = ids[s, c], ids[s, c + 1], ids[s + 1, c + 1], ids[s + 1, c]
            if s < segs - 1:
                q += [(a, e, b), (a, f, e)]
            else:
                q += [(a, ids[s + 1, C // 2 if C == 3 else 0], b)]
    q = np.array(q)
    if C == 2:   # the tip vertex sits in the middle
        P3[:, -1, 0] = P[:, -1]; U3[:, -1, 0, 0] = (u0 + u1)[:, 0] / 2
    tri = (q[None] + (np.arange(N) * n1)[:, None, None]).reshape(-1, 3)
    geo.add(mat, P3, N3, U3, col.reshape(-1, 4), tri)
    return P, dn


def diamonds(geo, mat, root, d, up, L, W, strip, mid=.45, fold=.2, bend0=0.0, bends=.2, phase=0.5, tint=0.5, ao=1.0, v=(0.0, 1.0), curl=0.0, rnd=.45):
    """N tiny leaves or petals of two triangles: base, two shoulders (at mid of the length) and tip. d: direction, up: what the face looks at."""
    N = len(root)
    if N == 0:
        return
    B = basis(d, up)
    x, y, z = B[..., 0], B[..., 1], B[..., 2]
    f = lambda a: np.broadcast_to(np.asarray(a, float), (N,))[:, None]  # noqa: E731
    L, W = f(L), f(W)
    p = np.stack([root, root + y * L * mid - x * W / 2 + z * W * fold, root + y * L * mid + x * W / 2 + z * W * fold, root + y * L - z * L * f(curl)], 1)
    n = np.stack([z - y * .2, z - x * rnd, z + x * rnd, z + y * .2], 1)
    u = U(np.broadcast_to(np.asarray(strip), (N,)))
    um = u.mean(1)
    vm = v[0] + (v[1] - v[0]) * mid
    uv = np.stack([np.stack([um, 0 * um + v[0]], -1), np.stack([u[:, 0], 0 * um + vm], -1), np.stack([u[:, 1], 0 * um + vm], -1), np.stack([um, 0 * um + v[1]], -1)], 1)
    b = np.clip(f(bend0) + f(bends) * np.array([[0, mid, mid, 1.0]]), 0, 1)
    c = np.stack(np.broadcast_arrays(b, f(phase), f(tint), f(ao)), -1)
    t = np.array([[0, 2, 1], [1, 2, 3]])[None] + (np.arange(N) * 4)[:, None, None]
    geo.add(mat, p, norm(n), uv, c.reshape(-1, 4), t.reshape(-1, 3))


def needles(geo, mat, root, d, up, L, W, strip, mid=.5, bend0=0.0, bends=.1, phase=0.5, tint=0.5, ao=1.0, v=(0.0, 1.0), thick=.8, curl=0.0):
    """N small thick leaves of six triangles: a three-sided spindle (crowberry, juniper, fleshy scale leaves). The ridge is on the outer side."""
    N = len(root)
    if N == 0:
        return
    B = basis(d, up)
    x, y, z = B[..., 0], B[..., 1], B[..., 2]
    f = lambda a: np.broadcast_to(np.asarray(a, float), (N,))[:, None]  # noqa: E731
    L, W = f(L), f(W)
    m = root + y * L * mid
    tip = root + y * L + z * L * f(curl)
    p = np.stack([root, m - x * W / 2 + z * W * .15, m + x * W / 2 + z * W * .15, m - z * W * thick * .8, tip], 1)
    n = np.stack([-y * .2 + z * .3, z - x * .9, z + x * .9, -z, y + z * .2], 1)
    u = U(np.broadcast_to(np.asarray(strip), (N,)))
    um = u.mean(1)
    vm = v[0] + (v[1] - v[0]) * mid
    o = 0 * um
    uv = np.stack([np.stack([um, o + v[0]], -1), np.stack([u[:, 0], o + vm], -1), np.stack([u[:, 1], o + vm], -1), np.stack([um, o + vm], -1), np.stack([um, o + v[1]], -1)], 1)
    b = np.clip(f(bend0) + f(bends) * np.array([[0, mid, mid, mid, 1.0]]), 0, 1)
    c = np.stack(np.broadcast_arrays(b, f(phase), f(tint), f(ao)), -1)
    t = np.array([[0, 2, 1], [1, 2, 4], [0, 1, 3], [3, 1, 4], [0, 3, 2], [3, 4, 2]])[None] + (np.arange(N) * 5)[:, None, None]
    geo.add(mat, p, norm(n), uv, c.reshape(-1, 4), t.reshape(-1, 3))


def strands(geo, mat, Q, W, strip, up=None, bend=0.0, phase=0.5, tint=0.5, ao=1.0, v=(0.0, 1.0), width=grass_width, rnd=.6, fold=0.0, cols=2):
    """Ribbons along given polylines Q (N,S,3), widths W (N,); up (N,3) or (3,): which way the flat faces."""
    Q = np.asarray(Q, float)
    N, S = Q.shape[:2]
    d = np.diff(Q, axis=1)
    T = norm(np.concatenate([d[:, :1], d[:, 1:] + d[:, :-1], d[:, -1:]], 1))
    up = np.broadcast_to(np.asarray([0, 0, 1.0] if up is None else up, float), (N, 3))[:, None]
    side = norm(np.cross(T, up + 1e-4))
    nr = np.cross(side, T)
    t = np.linspace(0, 1, S)[None]
    w = np.broadcast_to(np.asarray(W, float), (N,))[:, None, None] * width(t)[..., None] / 2
    u = U(np.broadcast_to(np.asarray(strip), (N,))) if np.ndim(strip) < 2 else np.asarray(strip)
    offs = [-1, 1] if cols == 2 else [-1, 0, 1]
    C = len(offs)
    P_ = np.stack([Q + side * w * o + nr * w * fold * (abs(o) if C == 3 else 0) for o in offs], 2)
    Nn = np.stack([norm(nr + side * o * rnd) for o in offs], 2)
    vv = np.broadcast_to(v[0] + (v[1] - v[0]) * t, (N, S))
    UV = np.stack([np.stack([np.broadcast_to((u[:, :1] + u[:, 1:]) / 2 + (u[:, 1:] - u[:, :1]) / 2 * o * .92, (N, S)), vv], -1) for o in offs], 2)
    f = lambda a: np.broadcast_to(np.asarray(a, float) if np.ndim(a) == 2 else np.broadcast_to(np.asarray(a, float), (N,))[:, None], (N, S))  # noqa: E731
    c = np.repeat(np.stack([f(bend), f(phase), f(tint), f(ao)], -1)[:, :, None], C, 2)
    i = np.arange(S * C).reshape(S, C)
    a, b, e, g = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    q = np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, g], 1)])
    geo.add(mat, P_, Nn, UV, c.reshape(-1, 4), (q[None] + (np.arange(N) * S * C)[:, None, None]).reshape(-1, 3))


def U(i):
    """u range of strip i in the 32-strip atlases."""
    return np.stack([np.asarray(i) / 32 + .0012, (np.asarray(i) + 1) / 32 - .0012], -1)


# ----------------------------------------------------------------------------------------------------------------- tubes
def frames(P):
    """Parallel-transported frames along N polylines (N,S,3) -> tangent, a, b."""
    d = np.diff(P, axis=1)
    T = norm(np.concatenate([d[:, :1], d[:, 1:] + d[:, :-1], d[:, -1:]], 1))
    ref = np.where(np.abs(T[:, :1, 2:]) > 0.9, np.array([[[1.0, 0, 0]]]), np.array([[[0, 0, 1.0]]]))
    a = norm(np.cross(T[:, 0], ref[:, 0]))
    As = [a]
    for i in range(1, P.shape[1]):
        a = norm(a - T[:, i] * np.sum(a * T[:, i], -1, keepdims=True))
        As.append(a)
    As = np.stack(As, 1)
    return T, As, np.cross(T, As)


def tubes(geo, mat, P, R, sides=6, urep=1.0, vscale=1.0, u0=0.0, v0=None, bend=0.0, phase=0.0, tint=0.5, ao=1.0, cap=True, wob=None, uspan=None):
    """N tubes through polylines P (N,S,3), radii R (N,S). urep: texture repeats round the tube (or uspan=(ua,ub) an atlas strip); vscale: per metre."""
    P, R = np.asarray(P, float), np.asarray(R, float)
    N, S = P.shape[:2]
    if N == 0:
        return
    T, a, b = frames(P)
    th = np.linspace(0, 2 * np.pi, sides + 1)
    ct, st = np.cos(th), np.sin(th)
    rr = R[..., None] * (1 if wob is None else wob)
    ring = a[:, :, None] * ct[None, None, :, None] + b[:, :, None] * st[None, None, :, None]
    Q = P[:, :, None] + ring * (rr[..., None] if np.ndim(rr) == 3 else rr)
    ln = np.concatenate([np.zeros((N, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=-1), 1)], 1)
    v = ln * vscale + (0 if v0 is None else np.broadcast_to(np.asarray(v0, float), (N,))[:, None])
    if uspan is None:
        u = np.linspace(0, urep, sides + 1) + np.broadcast_to(np.asarray(u0, float), (N,))[:, None]
    else:
        us = np.broadcast_to(np.asarray(uspan, float), (N, 2))
        k = np.abs(np.linspace(-1, 1, sides + 1))
        u = us[:, :1] + (us[:, 1:] - us[:, :1]) * (0.08 + 0.84 * k)
        v = v - np.floor(v) if v0 is None and vscale == 0 else v
    uv = np.stack([np.broadcast_to(u[:, None], (N, S, sides + 1)), np.broadcast_to(v[:, :, None], (N, S, sides + 1))], -1)
    c = np.stack([np.broadcast_to(np.asarray(x, float) if np.ndim(x) == 2 else np.broadcast_to(np.asarray(x, float), (N,))[:, None], (N, S)) for x in (bend, phase, tint, ao)], -1)
    c = np.repeat(c[:, :, None], sides + 1, 2)
    ids = np.arange(S * (sides + 1)).reshape(S, sides + 1)
    A, B, C, D = ids[:-1, :-1].ravel(), ids[:-1, 1:].ravel(), ids[1:, 1:].ravel(), ids[1:, :-1].ravel()
    q = np.concatenate([np.stack([A, B, C], 1), np.stack([A, C, D], 1)])
    if cap:
        e = ids[-1]
        q = np.concatenate([q, np.stack([np.full(sides - 2, e[0]), e[1:sides - 1], e[2:sides]], 1)])
    tri = (q[None] + (np.arange(N) * S * (sides + 1))[:, None, None]).reshape(-1, 3)
    geo.add(mat, Q, ring, uv, c.reshape(-1, 4), tri)


# ---------------------------------------------------------------------------------------------------------------- leaves
def basis(d, up=None, roll=0.0):
    """Rotation matrices whose Y axis is d (leaf runs along +Y, faces +Z). up: what the face should look at."""
    d = norm(np.asarray(d, float))
    up = np.broadcast_to(np.array([0, 0, 1.0]) if up is None else np.asarray(up, float), d.shape)
    x = np.cross(d, up)
    bad = np.linalg.norm(x, axis=-1) < 1e-3
    x = np.where(bad[..., None], np.array([1.0, 0, 0]), x)
    x = norm(x)
    z = np.cross(x, d)
    r = np.broadcast_to(np.asarray(roll, float), d.shape[:-1])[..., None]
    x2 = x * np.cos(r) + z * np.sin(r)
    return np.stack([x2, d, np.cross(x2, d)], -1)


def leaf(mat, outline, uvbox, nl=6, cup=0.12, droop=0.2, wave=0.0, seed=0, thick=0.0):
    """A leaf as a mesh cut to its real outline: outline(t)->(left, right) half widths for t 0..1 along the length (unit length);
    uvbox (u_mid, v_base, u_per_unit, v_per_unit, ...) places it in the atlas. cup: V fold; droop: bends down along the length."""
    g = Geo()
    r = np.random.default_rng(seed)
    t = np.linspace(0, 1, nl + 1)
    lw, rw = outline(t)
    z = -droop * t ** 2 + wave * np.sin(t * 9 + r.random() * 6) * 0.03
    y = t * (1 - 0.35 * droop * droop * t)
    pos, uv = [], []
    um, vb, us, vs = uvbox
    for k in range(nl + 1):
        for s, w in ((-1, lw[k]), (0, 0.0), (1, rw[k])):
            e = wave * 0.12 * np.sin(k * 2.1 + s) * w
            pos.append((s * w * np.cos(cup), y[k], z[k] + w * np.sin(cup) + e))
            uv.append((um + s * w * us, vb + t[k] * vs))
    pos, uv = np.array(pos), np.array(uv)
    tri = []
    for k in range(nl):
        for c in range(2):
            a, b, e, f = 3 * k + c, 3 * k + c + 1, 3 * k + 4 + c, 3 * k + 3 + c
            tri += [(a, b, e), (a, e, f)]
    tri = np.array(tri)
    nr = vnormals(pos, tri)
    col = np.stack([np.repeat(t ** 1.3, 3), np.full(len(pos), 0.5), np.full(len(pos), 0.5), np.ones(len(pos))], 1)
    return g.add(mat, pos, nr, uv, col, tri)


def vnormals(p, t):
    n = np.zeros_like(p, dtype=float)
    f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    for k in range(3):
        np.add.at(n, t[:, k], f)
    return norm(n)


def rot_z(a):
    a = np.asarray(a, float)
    c, s, o, i = np.cos(a), np.sin(a), 0 * a, 0 * a + 1
    return np.stack([np.stack([c, -s, o], -1), np.stack([s, c, o], -1), np.stack([o, o, i], -1)], -2)


# --------------------------------------------------------------------------------------------------------- tiling points
def tile_points(rng, n, size=1.0, clump=0.0, nclump=0, r=0.1):
    """n points in a size x size tile that repeats without a visible seam (toroidal). clump: share gathered round nclump centres."""
    p = rng.random((n, 2)) * size
    if clump > 0 and nclump:
        c = rng.random((nclump, 2)) * size
        k = rng.random(n) < clump
        i = rng.integers(0, nclump, n)
        g = c[i] + rng.normal(0, r, (n, 2))
        p = np.where(k[:, None], np.mod(g, size), p)
    return p


def tile_noise(p, size, seed, cells=4, octaves=3):
    """Smooth periodic value noise 0..1 at points p (N,2)."""
    r = np.random.default_rng(seed)
    out, amp, tot = 0, 1.0, 0
    for o in range(octaves):
        k = cells * 2 ** o
        g = r.random((k, k))
        q = np.mod(p / size, 1.0) * k
        i = np.floor(q).astype(int)
        f = q - i
        f = f * f * (3 - 2 * f)
        i0, i1 = i % k, (i + 1) % k
        out = out + amp * ((g[i0[..., 0], i0[..., 1]] * (1 - f[..., 0]) + g[i1[..., 0], i0[..., 1]] * f[..., 0]) * (1 - f[..., 1])
                           + (g[i0[..., 0], i1[..., 1]] * (1 - f[..., 0]) + g[i1[..., 0], i1[..., 1]] * f[..., 0]) * f[..., 1])
        tot += amp
        amp *= 0.5
    return out / tot


def mat_sheet(geo, mat, size, amp=.012, res=28, z=0.0, uvrep=1.0, seed=None):
    """The mat under the plants (moss, thatch, peat): a tiling sheet with real relief."""
    # one ring more than the patch: a skirt 5 cm wide that dips under the neighbour, so that rigid tiles on round ground show no dark joints
    n = res + 3
    g = np.concatenate([[-.05], np.linspace(0, size, res + 1), [size + .05]])
    X, Y = np.meshgrid(g, g, indexing="ij")
    P = np.stack([X, Y], -1).reshape(-1, 2)
    # near its border every patch of the kit has the same 1 m relief, so that any two meet without a step; inside, each has its own (or the metre repeats from the air)
    def h(q):
        a = tile_noise(q, 1.0, 777, 4, 3)
        if seed is not None:
            w = smooth(np.minimum(q, size - q).min(-1), 0.0, .24)
            a = a * (1 - w) + (.35 * tile_noise(q, size, seed * 31 + 5, max(2, int(2 * size)), 2) + .65 * tile_noise(q, size, seed * 17 + 3, int(4 * size), 3)) * w
        return amp * (a - 0.5) * 2 + z
    e = size / res * 0.5
    zc = h(P)
    nx, ny = (h(P + [e, 0]) - h(P - [e, 0])) / (2 * e), (h(P + [0, e]) - h(P - [0, e])) / (2 * e)
    nr = norm(np.stack([-nx, -ny, np.ones(len(P))], 1))
    zc = zc - .022 * ((P < 0) | (P > size)).any(1)
    ids = np.arange(n * n).reshape(n, n)
    a, b, c, d = ids[:-1, :-1].ravel(), ids[1:, :-1].ravel(), ids[1:, 1:].ravel(), ids[:-1, 1:].ravel()
    geo.add(mat, np.column_stack([P, zc]), nr, P / size * uvrep, (0, 0, 0.5, 0.55), np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]))
    return h


def floor(geo, mat, size, seed, amp=.014, res=28, cover=1.5, skirt=.05):
    """The ground sheet of a tile that may be turned by any quarter and mirrored: along its whole border the height is 0 and the ground level, so every
    side fits every other; inside it has its own relief. The picture (cover metres wide) is turned and shifted by the seed: no two tiles show the same cut.
    A skirt dips under the neighbour, for tiles on round ground."""
    r = np.random.default_rng(seed * 7 + 1)
    n = res + 3
    g = np.concatenate([[-skirt], np.linspace(0, size, res + 1), [size + skirt]])
    X, Y = np.meshgrid(g, g, indexing="ij")
    P = np.stack([X, Y], -1).reshape(-1, 2)

    def h(q):
        w = smooth(np.minimum(q, size - q).min(-1), 0.0, .16)
        a = .4 * tile_noise(q, size, seed * 31 + 5, max(2, int(2 * size)), 2) + .6 * tile_noise(q, size, seed * 17 + 3, int(5 * size), 3)
        return amp * (a - .5) * 2.4 * w
    e = size / res * .5
    nx, ny = (h(P + [e, 0]) - h(P - [e, 0])) / (2 * e), (h(P + [0, e]) - h(P - [0, e])) / (2 * e)
    nr = norm(np.stack([-nx, -ny, np.ones(len(P))], 1))
    z = h(P) - .022 * ((P < 0) | (P > size)).any(1)
    a, o = r.random() * 6.283, r.random(2)
    uv = (P @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])) / cover + o
    i = np.arange(n * n).reshape(n, n)
    a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
    geo.add(mat, np.column_stack([P, z]), nr, uv, (0, 0, .5, .55), np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]))
    return h

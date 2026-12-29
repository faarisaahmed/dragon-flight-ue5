"""Real scans (photogrammetry of museum mounts and fresh fish) in numpy: read, clean, pose, sample, preview. No Blender.

Frame everywhere: metres, +X forward, +Y the bird's left, Z up (Blender's axes). fetch_scans() gets the files; SCANS holds origin and licence.
"""
import gzip
import json
import os
import struct
import urllib.request

import cv2
import numpy as np
from scipy.spatial import cKDTree

np.seterr(all="ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
C = os.path.join(ROOT, "Data", "Photoreal", "_cache", "birds_scans")
W = os.path.join(ROOT, "Data", "Photoreal", "_cache", "birds")
HF = "https://huggingface.co/datasets/allenai/objaverse/resolve/main/"
SCANS = {  # name: (uid in the open Objaverse mirror of Sketchfab, title, maker, licence)
    "gyr": ("3fd30436c22c4abcbc166ab17acfd97c", "Gyrfalcon", "University of Dundee Museums (D'Arcy Thompson Zoology Museum)", "CC BY 4.0"),
    "puffin": ("5eda5bcb62b24d438c6f0961cca437e8", "Atlantic Puffin", "RISD Nature Lab (Edna W. Lawrence Nature Lab)", "CC BY 4.0"),
    "raven_flat": ("da4bf1396118436888fd32bd3ff5730e", "Korppi (Corvus corax)", "Juha M (cosmical)", "CC BY 4.0"),
    "raven": ("ec9c0ac738fd4495af334ea2092e8d89", "Common raven", "Virtual Museums of Malopolska", "CC0"),
    "eider": ("439f390151ee46638d3933af8013449f", "King Eider (the mount is a common eider drake)", "Innovation Studio (cmp_innovation_studio)", "CC BY 4.0"),
    "gull": ("cb1b6006dbb64f5ba321abf27e0f97f9", "Herring Gull", "Innovation Studio (cmp_innovation_studio)", "CC BY 4.0"),
    "murre": ("88175353fb03431a9acfb4f6ca6e63bf", "Common Murre", "Innovation Studio (cmp_innovation_studio)", "CC BY 4.0"),
    "razorbill": ("1fda0b45", "Ruokki (Alca torda)", "Juha M (cosmical)", "CC BY 4.0"),
    "wteagle": ("b3dca99f978149e6a902397cdb30867e", "White-tailed eagle, Merikotka", "NampaWorks", "CC BY 4.0"),
    "goldeagle": ("dd0552b1f93b441cbdd626a5b2abebbf", "Golden eagle", "Virtual Museums of Malopolska", "CC0"),
    "herring": ("00d9af1156df4440acd5d98912f9a6e2", "Herring", "Amy Scott-Murray", "CC BY 4.0"),
    "herring_live": ("e36819a39e5841f5971a01e1af6bf399", "Pacific Herring, Clupea pallasii", "ffish.asia / floraZia.com", "CC0"),
    "nest": ("063b4b0102214272b572be91ea464cad", "Feral-Pigeon Nest", "Thian Qi Zhe", "CC BY 4.0"),
    "cod": ("c5b7542e148c40838d1519bf8a35c57e", "Cod", "Amy Scott-Murray", "CC BY 4.0"),
}


def fetch(name):
    uid = SCANS[name][0]
    p = os.path.join(C, uid[:8] + ".glb")
    if not os.path.exists(p):
        os.makedirs(C, exist_ok=True)
        h = {"User-Agent": "cc0-asset-fetch/1.0"}
        op = json.loads(gzip.decompress(urllib.request.urlopen(urllib.request.Request(HF + "object-paths.json.gz", headers=h), timeout=120).read()))
        full = next(k for k in op if k.startswith(uid))
        with open(p, "wb") as f:
            f.write(urllib.request.urlopen(urllib.request.Request(HF + op[full], headers=h), timeout=600).read())
    return p


def read_glb(path):
    """-> V (n,3) Z up, F (k,3), UV per corner (k,3,2), image index per face, images (RGB uint8)."""
    b = open(path, "rb").read()
    nj = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + nj])
    base = 20 + nj + 8

    def acc(i):
        a = j["accessors"][i]
        v = j["bufferViews"][a["bufferView"]]
        t = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        o, st = base + v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride")
        w = np.dtype(t).itemsize * k
        if st and st != w:
            r = np.frombuffer(b, "u1", st * (a["count"] - 1) + w, o)
            idx = np.arange(a["count"])[:, None] * st + np.arange(w)
            return np.frombuffer(r[idx].tobytes(), t).reshape(-1, k)
        return np.frombuffer(b, t, a["count"] * k, o).reshape(-1, k)
    ims = []
    for i in j.get("images", []):
        v = j["bufferViews"][i["bufferView"]]
        o = base + v.get("byteOffset", 0)
        im = cv2.imdecode(np.frombuffer(b[o:o + v["byteLength"]], "u1"), cv2.IMREAD_COLOR)
        ims.append(im[..., ::-1].copy())
    Vs, Fs, Us, Is, off = [], [], [], [], 0

    def mat(n):
        if "matrix" in n:
            return np.array(n["matrix"], float).reshape(4, 4).T
        T, R, S = np.eye(4), np.eye(4), np.eye(4)
        T[:3, 3] = n.get("translation", (0, 0, 0))
        x, y, z, w = n.get("rotation", (0, 0, 0, 1))
        R[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
        S[:3, :3] = np.diag(n.get("scale", (1, 1, 1)))
        return T @ R @ S

    def walk(k, M):
        nonlocal off
        n = j["nodes"][k]
        M = M @ mat(n)
        if "mesh" in n:
            for p in j["meshes"][n["mesh"]]["primitives"]:
                v = acc(p["attributes"]["POSITION"]).astype(float) @ M[:3, :3].T + M[:3, 3]
                f = acc(p["indices"]).reshape(-1, 3).astype(np.int64)
                uv = acc(p["attributes"]["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in p["attributes"] else np.zeros((len(v), 2))
                m = j["materials"][p["material"]] if "material" in p else {}
                t = m.get("pbrMetallicRoughness", {}).get("baseColorTexture") or m.get("emissiveTexture") or {}
                if not t and "extensions" in m:
                    t = m["extensions"].get("KHR_materials_pbrSpecularGlossiness", {}).get("diffuseTexture", {})
                Vs.append(np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1))
                Fs.append(f + off)
                Us.append(uv[f])
                Is.append(np.full(len(f), j["textures"][t["index"]]["source"] if t else -1))
                off += len(v)
        for c in n.get("children", []):
            walk(c, M)
    for r in j["scenes"][j.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    V, F = np.concatenate(Vs), np.concatenate(Fs)
    d = np.ptp(V, 0).max()
    _, i, inv = np.unique(np.round(V / d * 2e6).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    V, F = V[i], inv.reshape(-1)[F]
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    return V, F[ok], np.concatenate(Us)[ok], np.concatenate(Is)[ok], ims


class Scan:
    """V, F with a colour per face corner. Every edit keeps them in step."""

    def __init__(self, V, F, uv=None, im=None, ims=None, col=None):
        self.V, self.F, self.uv, self.im, self.ims, self.col = V, F, uv, im, ims, col

    @classmethod
    def load(cls, name):
        return cls(*read_glb(fetch(name)))

    def keep(self, fm):
        self.F = self.F[fm]
        if self.uv is not None:
            self.uv, self.im = self.uv[fm], self.im[fm]
        used = np.zeros(len(self.V), bool)
        used[self.F] = True
        m = np.cumsum(used) - 1
        self.V, self.F = self.V[used], m[self.F]
        if getattr(self, "Q", None) is not None:
            self.Q = self.Q[used]
        return self

    def cut(self, vm):
        """Drop every face with a vertex where vm is True."""
        return self.keep(~vm[self.F].any(1))

    def components(self):
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        e = np.concatenate([self.F[:, :2], self.F[:, 1:]])
        return connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(self.V),) * 2), False)[1]

    def largest(self, k=1, least=None):
        l = self.components()
        n = np.bincount(l)
        ok = n >= least if least else n >= np.sort(n)[-k]
        return self.keep(ok[l[self.F[:, 0]]])

    def turn(self, rot, scale=1.0, move=(0, 0, 0)):
        """rot: degrees about x, y, z in that order."""
        self.V = self.V @ euler(*rot).T * scale + np.asarray(move, float)
        return self

    def normals(self):
        a, b, c = (self.V[self.F[:, i]] for i in range(3))
        n = np.cross(b - a, c - a)
        o = np.zeros_like(self.V)
        for i in range(3):
            for k in range(3):
                o[:, k] += np.bincount(self.F[:, i], n[:, k], len(self.V))
        return o / np.maximum(np.linalg.norm(o, axis=1, keepdims=True), 1e-20)

    def cloud(self, n=4_000_000, seed=1):
        """Dense oriented colour samples: P, N, C (sRGB 0..1)."""
        r = np.random.default_rng(seed)
        a, b, c = (self.V[self.F[:, i]] for i in range(3))
        ar = np.linalg.norm(np.cross(b - a, c - a), axis=1)
        k = np.concatenate([np.arange(len(self.F)), r.choice(len(self.F), max(n - len(self.F), 0), p=ar / ar.sum())])
        u, v = r.random(len(k)), r.random(len(k))
        f = u + v > 1
        u, v = np.where(f, 1 - u, u), np.where(f, 1 - v, v)
        w = np.stack([1 - u - v, u, v], 1)
        P = np.einsum("ij,ijk->ik", w, self.V[self.F[k]])
        q0 = getattr(self, "Q", None)
        self.cq = (P if q0 is None else np.einsum("ij,ijk->ik", w, q0[self.F[k]])).astype(np.float32)      # the same points before posing
        N = np.einsum("ij,ijk->ik", w, self.normals()[self.F[k]])
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-20)
        col = np.full((len(k), 3), 0.5, np.float32)
        q = np.einsum("ij,ijk->ik", w, self.uv[k])
        for i, im in enumerate(self.ims):
            m = self.im[k] == i
            if m.any():
                col[m] = tex(im, q[m])
        return P.astype(np.float32), N.astype(np.float32), col


def euler(x, y, z):
    x, y, z = np.radians([x, y, z])
    X = np.array([[1, 0, 0], [0, np.cos(x), -np.sin(x)], [0, np.sin(x), np.cos(x)]])
    Y = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    Z = np.array([[np.cos(z), -np.sin(z), 0], [np.sin(z), np.cos(z), 0], [0, 0, 1]])
    return Z @ Y @ X


def tex(im, uv):
    h, w = im.shape[:2]
    x, y = np.mod(uv[:, 0], 1) * w - 0.5, np.mod(uv[:, 1], 1) * h - 0.5
    out = np.zeros((len(uv), 3), np.float32)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    g = lambda a, b: im[np.clip(b, 0, h - 1), np.clip(a, 0, w - 1)].astype(np.float32) / 255  # noqa: E731
    out[:] = (g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx) * (1 - fy) + (g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx) * fy
    return out


def splat(P, N, C, az, el, size=700, box=None, shade=0.6, r=1, grid=None):
    """Quick orthographic picture of a cloud. az 0 looks along +Y (the bird's right side, facing right), 90 from the front (+X)."""
    A, E = np.radians(az), np.radians(el)
    d = np.array([np.sin(A) * np.cos(E), -np.cos(A) * np.cos(E), np.sin(E)])       # towards the camera
    rt = np.array([np.cos(A), np.sin(A), 0])
    up = np.cross(d, rt)
    x, y, z = P @ rt, P @ up, P @ d
    if box is None:
        c, s = [(x.min() + x.max()) / 2, (y.min() + y.max()) / 2], max(np.ptp(x), np.ptp(y)) * 1.04
    else:
        c, s = [np.dot(box[0], rt), np.dot(box[0], up)], box[1]
    k = N @ d > -0.1
    if box is not None:
        k &= (abs(x - c[0]) < s / 2) & (abs(y - c[1]) < s / 2) & (abs((P - np.asarray(box[0])) @ d) < (box[2] if len(box) > 2 else 9e9))
    px, py = ((x[k] - c[0]) / s * size + size / 2).astype(int), (size / 2 - (y[k] - c[1]) / s * size).astype(int)
    lit = (1 - shade) + shade * np.clip(N[k] @ (d * 0.6 + up * 0.5 + rt * -0.3), 0, 1.2)
    col = np.clip(C[k] * lit[:, None], 0, 1)
    o = np.argsort(z[k])
    im = np.full((size, size, 3), 0.78, np.float32)
    for i in range(-r, r + 1):
        for j in range(-r, r + 1):
            im[np.clip(py[o] + i, 0, size - 1), np.clip(px[o] + j, 0, size - 1)] = col[o]
    im = np.ascontiguousarray((np.clip(im, 0, 1) * 255).astype(np.uint8))
    if grid:                                                     # centimetre rules on the border
        for g in np.arange(np.floor((c[0] - s / 2) / grid) * grid, c[0] + s / 2, grid):
            q = int((g - c[0]) / s * size + size / 2)
            if 0 <= q < size:
                im[-14:, q] = 0
                cv2.putText(im, f"{g:.2f}", (q + 2, size - 3), 0, 0.33, (200, 0, 0), 1)
        for g in np.arange(np.floor((c[1] - s / 2) / grid) * grid, c[1] + s / 2, grid):
            q = int(size / 2 - (g - c[1]) / s * size)
            if 0 <= q < size:
                im[q, :14] = 0
                cv2.putText(im, f"{g:.2f}", (16, q + 3), 0, 0.33, (200, 0, 0), 1)
    return im


def views(cl, path, shots=((0, 0), (90, 0), (180, 0), (270, 0), (0, 89)), size=600, cols=3, **k):
    ims = [splat(*cl, *s[:2], size=size, box=s[2] if len(s) > 2 else None, **k) for s in shots]
    ims += [np.full_like(ims[0], 255)] * (-len(ims) % cols)
    o = np.concatenate([np.concatenate(ims[i:i + cols], 1) for i in range(0, len(ims), cols)])
    cv2.imwrite(path, o[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])


__all__ = ["Scan", "SCANS", "cKDTree", "euler", "tex", "splat", "views", "W", "C", "ROOT", "np", "cv2"]

"""Flood-basalt geology on a voxel grid (torch on the GPU + numpy).

The rock is not noise pushed about: the mass is cut into real blocks by its joints (Voronoi columns in plan, cross joints up
each column, a different set in every lava flow) and erosion takes away whole blocks. It happens twice: big joint-bounded
panels of 4-9 m, then columns and blocks of 0.4-2 m. What is left is rounded a little by the weather, soft red tuff between the
flows is worn back smoothly, and the surface comes out by surface nets. Turf is grown as a second, soft volume on the ledges.
Units metres, z up, the face looks to -y.
"""
import numpy as np
import torch
import torch.nn.functional as F
from scipy import ndimage as ndi

DEV = "mps" if torch.backends.mps.is_available() else "cpu"
_T = 1 << 20


def nz(m):
    """Indices of the true entries. (torch.nonzero on the Mac's GPU returned rubbish when the machine was busy.)"""
    return torch.tensor(np.flatnonzero(m.cpu().numpy()), device=DEV)


_METAL = """
#include <metal_stdlib>
using namespace metal;
constant int T = (1 << 20) - 1;
inline float grad(device const float* g, int3 q, int salt, float3 d) {
    // the same hash as the torch version (64-bit arithmetic)
    long h = (long(salt) * 7919 + 77) & T;
    h = (h * 31 + long(q.x) * 73856093) & T;
    h = ((h ^ (h >> 9)) * 265443 + long(q.y) * 19349663) & T;
    h = ((h ^ (h >> 9)) * 265443 + long(q.z) * 83492791) & T;
    h = ((h ^ (h >> 9)) * 265443) & T;
    return dot(float3(g[h * 3], g[h * 3 + 1], g[h * 3 + 2]), d);
}
inline float perlin(device const float* g, float3 p, int salt) {
    float3 i = floor(p), f = p - i;
    float3 u = f * f * f * (f * (f * 6 - 15) + 10);
    int3 c = int3(i);
    float r = 0;
    for (int k = 0; k < 8; k++) {
        int3 o = int3(k & 1, (k >> 1) & 1, (k >> 2) & 1);
        float3 w = select(1 - u, u, o == 1);
        r += grad(g, c + o, salt, f - float3(o)) * w.x * w.y * w.z;
    }
    return r * 1.6;
}
kernel void fbm(device float* out [[buffer(0)]], device const float* p [[buffer(1)]], device const float* g [[buffer(2)]], constant int& oct [[buffer(3)]],
                constant int& salt [[buffer(4)]], constant float& gain [[buffer(5)]], uint i [[thread_position_in_grid]]) {
    float3 q = float3(p[i * 3], p[i * 3 + 1], p[i * 3 + 2]);
    float a = 1, s = 0, r = 0, m = 1;
    for (int k = 0; k < oct; k++) {
        r += a * perlin(g, q * m + (oct > 1 ? k * 17.31 : 0.), salt + k);
        s += a; a *= gain; m *= 2.03;
    }
    out[i] = r / s;
}
kernel void joints(device float* dist [[buffer(0)]], device float* joint [[buffer(1)]], device int* id [[buffer(2)]], device const float* l [[buffer(3)]],
                   device const float* site [[buffer(4)]], device const uchar* keep [[buffer(5)]], device const int* I [[buffer(6)]], device const float* A [[buffer(7)]], uint t [[thread_position_in_grid]]) {
    int3 i0 = int3(I[0], I[1], I[2]), n = int3(I[3], I[4], I[5]);
    float3 al = float3(A[0], A[1], A[2]), sc = float3(A[3], A[4], A[5]);
    float3 q = float3(l[t * 3], l[t * 3 + 1], l[t * 3 + 2]);
    int3 c = clamp(int3(floor(q)) - i0, int3(1), n - 2);
    float3 m = q * al;
    int ids[27]; float d2[27]; float3 st[27];
    int a = 0; float best = 1e30; int k = 0;
    for (int x = -1; x < 2; x++) for (int y = -1; y < 2; y++) for (int z = -1; z < 2; z++, k++) {
        int j = ((c.x + x) * n.y + c.y + y) * n.z + c.z + z;
        ids[k] = j;
        st[k] = float3(site[j * 3], site[j * 3 + 1], site[j * 3 + 2]);
        float3 v = m - st[k];
        d2[k] = dot(v, v);
        if (d2[k] < best) { best = d2[k]; a = k; }
    }
    bool ka = keep[ids[a]] != 0;
    float ds = 9, jn = 9;
    for (k = 0; k < 27; k++) if (k != a) {
        float3 v = st[k] - st[a];
        float L = max(length(v), 1e-6);
        float d = (d2[k] - best) / (2 * L) / max(length(v / L * sc), 1e-6);
        jn = min(jn, d);
        if ((keep[ids[k]] != 0) != ka) ds = min(ds, d);
    }
    dist[t] = ka ? -ds : ds; joint[t] = jn; id[t] = ids[a];
}
kernel void tex(device float* out [[buffer(0)]], device const float* uv [[buffer(1)]], device const float* a [[buffer(2)]], device const int* I [[buffer(3)]], uint t [[thread_position_in_grid]]) {
    int n = I[0], c = I[1];
    float x = fract(uv[t * 2]) * n - .5, y = fract(-uv[t * 2 + 1]) * n - .5;
    float fx = x - floor(x), fy = y - floor(y);
    int x0 = (int(floor(x)) + n) % n, y0 = (int(floor(y)) + n) % n, x1 = (x0 + 1) % n, y1 = (y0 + 1) % n;
    for (int k = 0; k < c; k++)
        out[t * c + k] = mix(mix(a[(y0 * n + x0) * c + k], a[(y0 * n + x1) * c + k], fx), mix(a[(y1 * n + x0) * c + k], a[(y1 * n + x1) * c + k], fx), fy);
}
kernel void grid3(device float* out [[buffer(0)]], device const float* p [[buffer(1)]], device const float* d [[buffer(2)]], device const int* I [[buffer(3)]],
                  device const float* A [[buffer(4)]], uint t [[thread_position_in_grid]]) {
    int3 n = int3(I[0], I[1], I[2]); float4 oh = float4(A[0], A[1], A[2], A[3]);
    float3 q = clamp((float3(p[t * 3], p[t * 3 + 1], p[t * 3 + 2]) - oh.xyz) / oh.w, float3(0), float3(n) - 1.001);
    int3 i = int3(q); float3 f = q - float3(i);
    float r = 0;
    for (int k = 0; k < 8; k++) {
        int3 o = int3(k & 1, (k >> 1) & 1, (k >> 2) & 1);
        float3 w = select(1 - f, f, o == 1);
        r += w.x * w.y * w.z * d[((i.x + o.x) * n.y + i.y + o.y) * n.z + i.z + o.z];
    }
    out[t] = r;
}
"""
_LIB = torch.mps.compile_shader(_METAL) if DEV == "mps" else None
FAST = _LIB is not None


class Rand:
    """Repeatable random numbers by integer cell."""
    def __init__(self, seed):
        g = np.random.default_rng(seed)
        self.t = torch.tensor(g.random(_T, dtype="f4"), device=DEV)

    def __call__(self, salt, *ij):
        h = torch.full_like(ij[0], (salt * 7919 + 13) & (_T - 1))
        for q, m in zip(ij, (73856093, 19349663, 83492791, 50331653)):
            h = (h * 31 + q * m) & (_T - 1)
            h = (h ^ (h >> 9)) * 265443 & (_T - 1)
        return self.t[h]


class Noise:
    def __init__(self, seed):
        g = np.random.default_rng(seed)
        v = g.normal(size=(_T, 3)).astype("f4")
        self.g = torch.tensor(v / np.linalg.norm(v, axis=1, keepdims=True), device=DEV)

    def __call__(self, p, salt=0):
        """Perlin gradient noise, about -1..1 (std 0.27)."""
        if FAST:
            return self.fbm(p, 1, salt)
        i = torch.floor(p)
        f = p - i
        i = i.long()
        u = f * f * f * (f * (f * 6 - 15) + 10)
        r = 0
        for c in range(8):
            o = torch.tensor([c & 1, c >> 1 & 1, c >> 2 & 1], device=DEV)
            q = i + o
            h = (salt * 7919 + 77) & (_T - 1)
            h = (h * 31 + q[..., 0] * 73856093) & (_T - 1)
            h = ((h ^ (h >> 9)) * 265443 + q[..., 1] * 19349663) & (_T - 1)
            h = ((h ^ (h >> 9)) * 265443 + q[..., 2] * 83492791) & (_T - 1)
            h = ((h ^ (h >> 9)) * 265443) & (_T - 1)
            d = (self.g[h] * (f - o)).sum(-1)
            w = torch.where(o.bool(), u, 1 - u).prod(-1)
            r = r + d * w
        return r * 1.6

    def fbm(self, p, octaves=4, salt=0, gain=0.5, ridged=False):
        if FAST and not ridged:
            q = p.reshape(-1, 3).contiguous()
            o = torch.empty(len(q), device=DEV)
            if len(q):
                _LIB.fbm(o, q, self.g, int(octaves), int(salt), float(gain), threads=len(q))
            return o.view(p.shape[:-1])
        a, s, r = 1.0, 0.0, 0
        for k in range(octaves):
            n = self(p * (2.03 ** k) + k * 17.31, salt + k)
            r = r + a * ((1 - n.abs() * 2) if ridged else n)
            s += a
            a *= gain
        return r / s


def V(*a):
    return torch.stack(torch.broadcast_tensors(*[torch.as_tensor(q, dtype=torch.float32, device=DEV) for q in a]), -1)


def ss(a, b, x):
    t = ((x - a) / (b - a)).clamp(0, 1)
    return t * t * (3 - 2 * t)


class Grid:
    """A scalar volume with trilinear look-up. data: float32 torch (nx, ny, nz)."""
    def __init__(self, lo, h, data):
        self.lo, self.h, self.d = torch.tensor(lo, dtype=torch.float32, device=DEV), float(h), data
        self.n = data.shape
        self._I = torch.tensor([int(k) for k in data.shape], dtype=torch.int32, device=DEV)
        self._A = torch.tensor([*map(float, lo), float(h)], dtype=torch.float32, device=DEV)

    @staticmethod
    def fill(lo, hi, h, fn, chunk=3_000_000):
        n = [int(np.ceil((b - a) / h)) + 1 for a, b in zip(lo, hi)]
        N = n[0] * n[1] * n[2]
        out = torch.empty(N, device=DEV)
        l = torch.tensor(lo, dtype=torch.float32, device=DEV)
        for s in range(0, N, chunk):
            k = torch.arange(s, min(N, s + chunk), device=DEV)
            p = torch.stack([k // (n[1] * n[2]), (k // n[2]) % n[1], k % n[2]], -1).float() * h + l
            out[s:s + chunk] = fn(p)
        return Grid(lo, h, out.view(*n))

    def __call__(self, p):
        if FAST:
            q = p.reshape(-1, 3).contiguous()
            o = torch.empty(len(q), device=DEV)
            if len(q):
                _LIB.grid3(o, q, self.d.contiguous(), self._I, self._A, threads=len(q))
            return o.view(p.shape[:-1])
        q = (p - self.lo) / self.h
        n = self.n
        i, f = [], []
        for a in range(3):
            x = q[..., a].clamp(0, n[a] - 1.001)
            k = torch.floor(x)
            i.append(k.long())
            f.append(x - k)
        d, r = self.d.reshape(-1), 0
        for c in range(8):
            o = (c & 1, c >> 1 & 1, c >> 2 & 1)
            w = 1
            for a in range(3):
                w = w * (f[a] if o[a] else 1 - f[a])
            r = r + w * d[((i[0] + o[0]) * n[1] + i[1] + o[1]) * n[2] + i[2] + o[2]]
        return r


class Joints:
    """One joint pattern: the rock cut into blocks (a Voronoi lattice; col=1 gives true columns with cross joints, col=0
    irregular angular blocks). Which blocks erosion has taken is decided once per block, at its centre."""
    def __init__(self, lo, hi, q, rng):
        q = dict(dict(size=1.5, asp=1., cross=1.6, jit=.9, col=0., rot=.3, lx=0., ly=0., tx=0., ty=0., alpha=.8), **q)
        c, s = np.cos(q["rot"]), np.sin(q["rot"])
        Rz = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1.]])
        ax, ay = q["tx"], q["ty"]
        Rx = np.array([[1, 0, 0], [0, np.cos(ax), np.sin(ax)], [0, -np.sin(ax), np.cos(ax)]])
        Ry = np.array([[np.cos(ay), 0, -np.sin(ay)], [0, 1, 0], [np.sin(ay), 0, np.cos(ay)]])
        Sh = np.array([[1, 0, q["lx"]], [0, 1, q["ly"]], [0, 0, 1.]])
        sc = np.array([1 / q["size"], 1 / (q["size"] * q["asp"]), 1 / q["cross"]])
        M = np.diag(sc) @ Rz @ Rx @ Ry @ Sh
        o = np.array(lo, float)
        cor = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - o
        lc = cor @ M.T
        self.i0 = np.floor(lc.min(0)).astype(int) - 2
        n = np.ceil(lc.max(0)).astype(int) + 3 - self.i0
        ijk = np.stack(np.meshgrid(*[np.arange(k) for k in n], indexing="ij"), -1).reshape(-1, 3)
        u = rng.random((len(ijk), 3)) - .5
        ucol = np.repeat(rng.random((n[0] * n[1], 2)) - .5, n[2], 0)
        j = np.concatenate([u[:, :2] * (1 - q["col"]) + ucol * q["col"], u[:, 2:]], 1) * q["jit"]
        site = ijk + self.i0 + .5 + j
        site[:, 1] += .5 * ((ijk[:, 0] + self.i0[0]) & 1)
        # each column has its own heights
        site[:, 2] += np.repeat(rng.random(n[0] * n[1]) - .5, n[2]) * .9
        self.world = site @ np.linalg.inv(M).T + o
        self.rand, self.rcol = rng.random(len(site)), np.repeat(rng.random(n[0] * n[1]), n[2])
        t = lambda a: torch.tensor(np.asarray(a, "f4"), device=DEV)
        al = np.array([1, 1, q["alpha"]])
        self.site, self.M, self.o, self.al = t(site * al), t(M), t(o), t(al)
        self.g = t(sc * al)
        self._I = torch.tensor([*map(int, self.i0), *map(int, n)], dtype=torch.int32, device=DEV)
        self._A = torch.cat([self.al, self.g]).contiguous()
        self.n, self.q, self.i0t = n, q, torch.tensor(self.i0, device=DEV)
        self.keep = torch.ones(len(site), dtype=torch.bool, device=DEV)
        self.off = [(i, j_, k) for i in (-1, 0, 1) for j_ in (-1, 0, 1) for k in (-1, 0, 1)]

    def at_sites(self, fn, chunk=2_000_000):
        w = torch.tensor(self.world.astype("f4"), device=DEV)
        return torch.cat([fn(q) for q in w.split(chunk)])

    def query(self, p, full=False):
        """-> signed distance to where the rock is gone, distance to the nearest joint, block id."""
        l = (p - self.o) @ self.M.T
        if FAST:
            n = len(l)
            d, j, i = torch.empty(n, device=DEV), torch.empty(n, device=DEV), torch.empty(n, dtype=torch.int32, device=DEV)
            if n:
                _LIB.joints(d, j, i, l.contiguous(), self.site, self.keep.to(torch.uint8).contiguous(), self._I, self._A, threads=n)
            return d, j, i.long()
        c = torch.floor(l).long() - self.i0t
        for a in range(3):
            c[:, a].clamp_(1, int(self.n[a]) - 2)
        m = l * self.al
        ids, d2 = [], []
        for i, j, k in self.off:
            q = ((c[:, 0] + i) * int(self.n[1]) + c[:, 1] + j) * int(self.n[2]) + c[:, 2] + k
            ids.append(q)
            d2.append(((m - self.site[q]) ** 2).sum(-1))
        ids, d2 = torch.stack(ids), torch.stack(d2)
        w, a = d2.min(0)
        ia = ids.gather(0, a[None])[0]
        ca, ka = self.site[ia], self.keep[ia]
        dist, joint = torch.full_like(w, 9.), torch.full_like(w, 9.)
        for t in range(27):
            q = ids[t]
            v = self.site[q] - ca
            L = v.norm(dim=-1)
            own = q == ia
            L = torch.where(own, torch.ones_like(L), L)
            n = v / L[:, None]
            d = (d2[t] - w) / (2 * L) / (n * self.g).norm(dim=-1).clamp(min=1e-6)
            d = torch.where(own, torch.full_like(d, 9.), d)
            joint = torch.minimum(joint, d)
            dist = torch.where(self.keep[q] != ka, torch.minimum(dist, d), dist)
        return torch.where(ka, -dist, dist), joint, ia


class Pile:
    """The lava pile: flows from the bottom up, each with its joints. dip: the flows' tilt; wob: their uneven tops."""
    def __init__(self, lo, hi, flows, N, seed, dip=(0., 0.), wob=.45):
        self.f, self.dip, self.wob, self.N = flows, dip, wob, N
        self.z = torch.tensor([q["z0"] for q in flows], dtype=torch.float32, device=DEV)
        self.tuff = torch.tensor([q.get("kind") == "tuff" for q in flows], device=DEV)
        self.plain = [q.get("kind") == "plain" for q in flows]
        rng = np.random.default_rng(seed)
        self.J = []
        ext = abs(dip[0]) * (hi[0] - lo[0]) / 2 + abs(dip[1]) * (hi[1] - lo[1]) / 2 + 2
        for i, q in enumerate(flows):
            z1 = flows[i + 1]["z0"] if i + 1 < len(flows) else hi[2]
            zl, zh = max(lo[2], q["z0"] - ext), min(hi[2], z1 + ext)
            self.J.append(None if q.get("kind") in ("tuff", "plain") or zh <= zl else Joints((lo[0], lo[1], zl), (hi[0], hi[1], zh), q, rng))

    def zt(self, p):
        """Height in the pile (metres), the flows' dip and unevenness taken out."""
        w = self.N(torch.stack([p[..., 0] * .045, p[..., 1] * .045, p[..., 2] * 0 + .5], -1), 901) * 1.6 + self.N(torch.stack([p[..., 0] * .21, p[..., 1] * .21, p[..., 2] * 0 + .5], -1), 902) * .6
        return p[..., 2] - self.dip[0] * p[..., 0] - self.dip[1] * p[..., 1] - self.wob * w

    def idx(self, zt):
        return (torch.searchsorted(self.z, zt.contiguous(), right=True) - 1).clamp(0, len(self.f) - 1)


def surface_nets(S, lo, h):
    """Naive surface nets. S: numpy float32 (nx, ny, nz), negative inside. Returns verts (m), quads (outward)."""
    nx, ny, nz = S.shape
    sg = S < 0
    c = np.zeros((nx - 1, ny - 1, nz - 1), "u1")
    for i in range(2):
        for j in range(2):
            for k in range(2):
                c += sg[i:nx - 1 + i, j:ny - 1 + j, k:nz - 1 + k]
    act = np.flatnonzero((c > 0) & (c < 8))
    del c
    I = np.stack(np.unravel_index(act, (nx - 1, ny - 1, nz - 1)), 1).astype("i4")
    acc, cnt = np.zeros((len(I), 3), "f4"), np.zeros(len(I), "f4")
    co = [(i, j, k) for i in range(2) for j in range(2) for k in range(2)]
    val = {q: S[I[:, 0] + q[0], I[:, 1] + q[1], I[:, 2] + q[2]] for q in co}
    for q in co:
        for ax in range(3):
            if q[ax]:
                continue
            r = list(q)
            r[ax] = 1
            a, b = val[q], val[tuple(r)]
            m = (a < 0) != (b < 0)
            t = np.where(m, a / np.where(m, a - b, 1), 0)
            pt = np.tile(np.array(q, "f4"), (len(I), 1))
            pt[:, ax] += t
            acc[m] += pt[m]
            cnt[m] += 1
    P = (I + acc / cnt[:, None]) * h + np.array(lo, "f4")
    idx = np.full((nx - 1) * (ny - 1) * (nz - 1), -1, "i4")
    idx[act] = np.arange(len(act), dtype="i4")
    st = ((ny - 1) * (nz - 1), nz - 1, 1)
    quads = []
    for ax in range(3):
        o = [1, 1, 1]
        o[ax] = 0
        sl0 = [slice(1, n - 1) for n in S.shape]
        sl1 = list(sl0)
        sl0[ax] = slice(0, S.shape[ax] - 1)
        sl1[ax] = slice(1, S.shape[ax])
        a, b = sg[tuple(sl0)], sg[tuple(sl1)]
        e = np.argwhere(a != b).astype("i8")
        fl = a[a != b]
        for q in range(3):
            if q != ax:
                e[:, q] += 1
        u, v = [q for q in range(3) if q != ax]
        base = e[:, 0] * st[0] + e[:, 1] * st[1] + e[:, 2] * st[2]
        q = np.stack([idx[base - st[u] - st[v]], idx[base - st[v]], idx[base], idx[base - st[u]]], 1)
        flip = fl if ax != 1 else ~fl
        q[~flip] = q[~flip][:, ::-1]
        quads.append(q)
    Q = np.concatenate(quads)
    return P.astype("f4"), Q[(Q >= 0).all(1)]


def largest(S, keep_solid=1):
    """Fill the closed holes and drop loose crumbs."""
    air, n = ndi.label(S > 0)
    if n > 1:
        # the open air is the component of the box's corner cells
        ids = np.unique(np.concatenate([air[0].ravel(), air[-1].ravel(), air[:, 0].ravel(), air[:, :, -1].ravel()]))
        m = (air > 0) & ~np.isin(air, ids[ids > 0])
        S[m] = -.05
    del air
    sol, n = ndi.label(S <= 0)
    if n > 1:
        z = np.bincount(sol.ravel())
        z[0] = 0
        ok = np.zeros(len(z), bool)
        ok[np.argsort(z)[::-1][:keep_solid]] = True
        ok[0] = True
        S[~ok[sol]] = .05
    return S


class Relief:
    """Metre-scale fracture from the scans: heights sampled from the side the big form faces (box projection, no stretch)."""
    def __init__(self, nrm, layers):
        self.nrm, self.layers = nrm, layers         # [(height tensor, tile m, gain, salt)]

    def __call__(self, p, N, which=None):
        n = torch.stack([g(p) for g in self.nrm], -1)
        w = (n / n.norm(dim=-1, keepdim=True).clamp(min=1e-4)).abs() ** 5
        w = w / w.sum(-1, keepdim=True).clamp(min=1e-12)
        r = 0
        import lib
        for a, tile, gain, salt in self.layers:
            wb = .035 * tile * torch.stack([N(p * (3 / tile), 500 + salt), N(p * (3 / tile), 501 + salt)], -1)
            u = [torch.stack([p[:, 1], p[:, 2]], -1), torch.stack([p[:, 0], p[:, 2]], -1), torch.stack([p[:, 0], p[:, 1]], -1)]
            for k in range(3):
                r = r + gain * w[:, k] * lib.sample(a, (u[k] + wb) / tile + .37 * k + .211 * salt)
        return r


def normals_of(g, sigma):
    d = ndi.gaussian_filter(g.d.cpu().numpy(), sigma / g.h)
    return [Grid(g.lo.tolist(), g.h, torch.tensor(np.gradient(d, axis=a).astype("f4"), device=DEV)) for a in range(3)]


class Rock:
    """The finished recipe: field(p) gives the rock's signed distance; the same object is asked again when it is painted."""
    def __init__(self, lo, hi, macro, flows, panels, seed=1, dip=(0., 0.), wob=.45, tuff_back=.8, loss=.42, facet=.5, layers=(), log=print, relief_gain=1., chips=.4, chip=.72, grid=.4, hidden=None, crown=None, calm=None, firm=None):
        self.lo, self.hi, self.log = lo, hi, log
        self.N = N = Noise(seed + 1)
        rng = np.random.default_rng(seed + 2)
        self.tuff_back, self.loss, self.crown, self.firm = tuff_back, loss, crown, firm
        self.pile = Pile(lo, hi, flows, N, seed + 5, dip, wob)
        back = torch.tensor([float(q.get("back", 0.)) for q in flows], device=DEV)
        lean = torch.tensor([float(q.get("lean", 0.)) for q in flows], device=DEV)

        def form(p):
            zt = self.pile.zt(p)
            f = self.pile.idx(zt)
            return macro(p, N) + back[f] + lean[f] * (zt - self.pile.z[f])
        M = Grid.fill(lo, hi, grid, form) if not all(self.pile.plain) else (lambda p: macro(p, N))
        self.M, self.Jp, self.facet = M, [], facet
        big = M
        for lv, q in enumerate(panels):         # joint-bounded panels, large then middling
            J = Joints(lo, hi, q, rng)
            r = torch.tensor((J.rand - .5).astype("f4"), device=DEV)
            amp = q.get("A", 1.) * 2 * r
            if crown:       # a flat top holds its shape: soil lies on it
                amp = amp * (1 - ss(crown[0], crown[1], torch.tensor(J.world[:, 2].astype("f4"), device=DEV)))
            if firm:        # sound rock: its blocks stay in place
                amp = amp * (1 - firm(torch.tensor(J.world.astype("f4"), device=DEV)))
            J.keep = J.at_sites(big if lv == 0 else self.form) + amp < 0
            self.Jp.append(J)
        big = Grid.fill(lo, hi, grid * .88, self.form, chunk=700_000)
        self.big = big
        for i, J in enumerate(self.pile.J):
            if J is None:
                continue
            q = J.q
            v = J.at_sites(big)
            w = torch.tensor(J.world.astype("f4"), device=DEV)
            # where the face is breaking up: patches, and always more under a flow's top
            pat = N(w * torch.tensor([.11, .11, .16], device=DEV), 640 + i) * 1.1 + (loss - .5) * 1.6
            mix = q.get("col", 0.) * .35 + .42
            rn = torch.tensor(J.rand.astype("f4"), device=DEV) * (1 - mix) + torch.tensor(J.rcol.astype("f4"), device=DEV) * mix
            deep = (-.86 + .72 * rn + 1.15 * pat) * q.get("rag", 1.) + q.get("off", 0.)
            if crown:       # the brow is bound by turf
                deep = deep - .7 * ss(crown[0], crown[1], w[:, 2])
            if firm:
                deep = deep - .8 * firm(w)
            deep = q["size"] * deep.clamp(-.75, 1.4)
            J.keep = v < -deep
            self._prop(J)
        self.nrm = normals_of(big, grid * 2.25)
        self.relief = Relief(self.nrm, layers) if layers else None
        self.rg, self.hidden = relief_gain, hidden
        # the last breaking: hand-to-arm-long chips off the arrises and out of the broken patches
        self.Jc = None
        if chips > 0:
            J = Joints(lo, hi, dict(size=chip, asp=.8, cross=chip * 1.18, jit=1., col=.15, alpha=.9, rot=.5, tx=.25, ty=.2), rng)
            w = torch.tensor(J.world.astype("f4"), device=DEV)
            keep = []
            for q, rn in zip(w.split(700_000), torch.tensor(J.rand.astype("f4"), device=DEV).split(700_000)):
                k = torch.ones(len(q), dtype=torch.bool, device=DEV)
                m = nz(self.big(q).abs() < 3.)
                if len(m):
                    x = q[m]
                    v = self.field(x)
                    pat = N(x * torch.tensor([.23, .23, .30], device=DEV), 690) * 1.3 + N(x * .07, 691) + (chips - .5)
                    if calm:        # where the sea grinds, corners go but no pits are left
                        pat = pat - .8 * (1 - ss(calm[0], calm[1], x[:, 2]))
                    if firm:
                        pat = pat - firm(x)
                    k[m] = v < -chip * (-.62 + .85 * rn[m] + .75 * pat).clamp(-.7, .75)
                k &= self.big(q) < 3.
                keep.append(k)
            J.keep = torch.cat(keep)
            self.Jc = J

    def form(self, p):
        """The macro shape broken along the panels' joints (exact planes, not a grid)."""
        N, s = self.N, self.M(p)
        for lv, J in enumerate(self.Jp):
            sm = self.facet * (1 if lv == 0 else .9)
            d, _, _ = J.query(p + .16 * torch.stack([N(p * .4, 31 + lv), N(p * .4, 32 + lv), N(p * .4, 33 + lv)], -1))
            w = ss(-.13, .13, N(p * .06, 77 + lv) + (sm - .5) * .7)
            if self.crown:
                w = w * (1 - ss(self.crown[0], self.crown[1], p[:, 2]))
            if self.firm:
                w = w * (1 - self.firm(p))
            s = d.clamp(-4, 4) * w + s * (1 - w)
        return s

    @staticmethod
    def _prop(J):
        """Nothing hangs in the air: a block needs rock below it or on two sides."""
        for _ in range(3):
            k = J.keep.view(*[int(q) for q in J.n])
            f = F.pad(k.float()[None, None], (1, 1, 1, 1, 1, 1), value=1.)[0, 0]
            below = f[1:-1, 1:-1, :-2]
            side = f[:-2, 1:-1, 1:-1] + f[2:, 1:-1, 1:-1] + f[1:-1, :-2, 1:-1] + f[1:-1, 2:, 1:-1]
            J.keep = (k & ((below > 0) | (side >= 2.5))).reshape(-1)
        # and no lone block is plucked out of the middle of a sound face
        for _ in range(2):
            k = J.keep.view(*[int(q) for q in J.n])
            f = F.pad(k.float()[None, None], (1, 1, 1, 1, 1, 1), value=0.)[0, 0]
            near = f[:-2, 1:-1, 1:-1] + f[2:, 1:-1, 1:-1] + f[1:-1, :-2, 1:-1] + f[1:-1, 2:, 1:-1] + f[1:-1, 1:-1, :-2] + f[1:-1, 1:-1, 2:]
            J.keep = (k | (near >= 4.5)).reshape(-1)

    def field(self, p, full=False):
        N = self.N
        zt = self.pile.zt(p)
        f = self.pile.idx(zt)
        b = self.form(p)
        pw = p + .05 * torch.stack([N(p * .9, 41), N(p * .9, 42), N(p * .9, 43)], -1)
        out, joint, blk = torch.empty_like(b), torch.full_like(b, 9.), torch.zeros_like(b)
        for i in torch.unique(f).tolist():
            m = nz(f == i)
            q = p[m]
            J = self.pile.J[i]
            if J is None and self.pile.plain[i]:
                out[m] = b[m]
                continue
            if J is None:
                r = N.fbm(q * torch.tensor([.5, .5, 1.5], device=DEV), 4, 55)
                out[m] = b[m] + self.tuff_back + .7 * r + .15 * N(q * 2.3, 60)
                continue
            s, j, ia = J.query(pw[m])
            joint[m] = j
            # gaping joints, a little way in
            gape = .17 * ss(-.02, .30, N(q * .30, 70 + i))
            near = torch.maximum(s, b[m] - J.q.get("clip", .10) * J.q["size"])
            cut = torch.minimum((gape - j) * .9, near + .32)          # a joint opens as a wedge, a forearm deep
            s = torch.where(s < 0, torch.maximum(s, cut), s)
            out[m] = torch.maximum(s.clamp(-3, 3), b[m] - J.q.get("clip", .10) * J.q["size"])
            if full:
                blk[m] = torch.tensor(J.rand.astype("f4"), device=DEV)[ia]
        if self.Jc is not None:
            c, jc, _ = self.Jc.query(pw)
            c = torch.where(self.pile.tuff[f], torch.full_like(c, -9.), c)
            out = torch.where(out < .9, torch.maximum(out, c.clamp(-3, 3)), out)
        if self.hidden is not None:         # what lies in the hill or under the sea floor stays plain
            hd = self.hidden(p)
            out = torch.where(hd, b, out)
        if self.relief is not None:
            h = self.relief(p, N) * self.rg
            out = out - h * torch.where(self.pile.tuff[f], .5, 1.)
        if full:
            return out, joint, blk, f, zt
        return out

    def voxels(self, h, band=2.6, soft=None, after=None):
        lo, hi, log = self.lo, self.hi, self.log
        n = [int(np.ceil((b - a) / h)) + 1 for a, b in zip(lo, hi)]
        B = 8
        nb = [-(-q // B) for q in n]
        bc = torch.stack(torch.meshgrid(*[torch.arange(q, device=DEV) for q in nb], indexing="ij"), -1).reshape(-1, 3)
        l = torch.tensor(lo, dtype=torch.float32, device=DEV)
        vb = torch.cat([self.big((q.float() * B + B / 2) * h + l) for q in bc.split(2_000_000)])
        near = vb.abs() < band + B * h
        # ask the blocks themselves at the bricks' centres, and skip the bricks that lie deep in rock or well out in the air
        idx = nz(near)
        sc = torch.cat([self.field((bc[q].float() * B + B / 2) * h + l) for q in idx.split(600_000)])
        vb[idx] = sc
        sel = bc[idx[nz(sc.abs() < .9 * B * h + .3)]]
        v = vb.cpu().numpy().reshape(nb)
        S = np.clip(np.repeat(np.repeat(np.repeat(v, B, 0), B, 1), B, 2)[:n[0], :n[1], :n[2]], -.6, .6).astype("f4")
        o4 = torch.stack(torch.meshgrid(*[torch.arange(2, device=DEV)] * 3, indexing="ij"), -1).reshape(-1, 3)
        s4 = ((sel[:, None]) * 2 + o4).reshape(-1, 3)
        B = 4
        v4 = torch.cat([self.field((q.float() * B + B / 2) * h + l) for q in s4.split(600_000)])
        far = v4.abs() >= .9 * B * h + .16
        far = far.cpu().numpy()
        s4 = s4.cpu().numpy()
        fi, fv = s4[far], np.sign(v4.cpu().numpy()[far]) * .5
        for i in range(B):
            for j in range(B):
                for k in range(B):
                    q = fi * B + [i, j, k]
                    m = (q < np.array(n)).all(1)
                    S[q[m, 0], q[m, 1], q[m, 2]] = fv[m]
        sel = torch.tensor(s4[~far], device=DEV)
        log("voxels", n, f"{np.prod(n) / 1e6:.0f} M, evaluated {len(sel) * B ** 3 / 1e6:.0f} M")
        off = torch.stack(torch.meshgrid(*[torch.arange(B, device=DEV)] * 3, indexing="ij"), -1).reshape(-1, 3)
        nn = np.array(n)
        for part in sel.split(9600):
            ijk = ((part[:, None]) * B + off).reshape(-1, 3)
            s = self.field(ijk.float() * h + l).clamp(-.6, .6).cpu().numpy()
            ijk = ijk.cpu().numpy()
            m = (ijk < nn).all(1)
            S[ijk[m, 0], ijk[m, 1], ijk[m, 2]] = s[m]
        # the box's own walls are air (closed mesh)
        for a in (S[0], S[-1], S[:, 0], S[:, -1], S[:, :, 0], S[:, :, -1]):
            a[:] = .3
        if after is not None:
            S = after(S)
        log("weather")
        a = ndi.gaussian_filter(S, .45, truncate=3)
        if soft is not None:
            b = ndi.gaussian_filter(S, 2.4, truncate=2.2)
            ax = [np.arange(q, dtype="f4") * h + o for q, o in zip(n, lo)]
            a += (b - a) * soft(ax[0][:, None, None], ax[1][None, :, None], ax[2][None, None]).astype("f4")
        return largest(a)

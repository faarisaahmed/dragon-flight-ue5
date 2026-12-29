"""The rock itself, second method: a pile of lava flows whose outlines are broken along joints into flat facets, in exact form
(no voxel smoothing), with the relief of real scanned cliffs laid along each flow, meshed by dual contouring so edges stay sharp.

Every flow is a closed polygon in plan whose corners shift a little with height. A point's distance to that polygon, its arc
length u round it and its height z give: the depth of the joint-bounded panel it lies in, the scan's relief there, and later the
texture coordinates. Colour, normal map and geometry therefore come from the same place of the same scan.
Metres, z up, 0 = mean sea level, walls look to -y.
"""
import numpy as np
import torch

import geo
import lib
from geo import DEV, V, ss

_SRC = """
#include <metal_stdlib>
using namespace metal;
// q: x y zrel ; pf: flow of the point ; tab: per flow 2 ints (first, count) ; pv: x y sx sy L dummy (6 floats) per corner
kernel void poly(device float* od [[buffer(0)]], device float* ou [[buffer(1)]], device int* os [[buffer(2)]], device const float* q [[buffer(3)]], device const int* pf [[buffer(4)]],
                 device const int* tab [[buffer(5)]], device const float* pv [[buffer(6)]], uint t [[thread_position_in_grid]]) {
    float2 p = float2(q[t * 3], q[t * 3 + 1]); float z = q[t * 3 + 2];
    int f = pf[t], a0 = tab[f * 2], n = tab[f * 2 + 1];
    float best = 1e20, u = 0; int sg = 0; bool in = false;
    for (int i = 0; i < n; i++) {
        int j = i + 1 == n ? 0 : i + 1;
        device const float* A = pv + (a0 + i) * 6; device const float* B = pv + (a0 + j) * 6;
        float2 a = float2(A[0] + A[2] * z, A[1] + A[3] * z), b = float2(B[0] + B[2] * z, B[1] + B[3] * z);
        float2 e = b - a, w = p - a;
        float k = clamp(dot(w, e) / max(dot(e, e), 1e-9f), 0.f, 1.f);
        float2 r = w - e * k; float d = dot(r, r);
        if (d < best) { best = d; u = A[4] + k * A[5]; sg = i; }
        if ((a.y > p.y) != (b.y > p.y) && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x) in = !in;
    }
    od[t] = in ? -sqrt(best) : sqrt(best); ou[t] = u; os[t] = sg;
}
// panels. tab: per flow first column, count, K ; cu: per column boundary u, lean ; cz: per column K x (z, tilt, offset above), then offset at the bottom in slot 0
kernel void panel(device float* o [[buffer(0)]], device int* id [[buffer(1)]], device const float* q [[buffer(2)]], device const int* pf [[buffer(3)]], device const int* tab [[buffer(4)]],
                  device const float* cu [[buffer(5)]], device const float* cz [[buffer(6)]], uint t [[thread_position_in_grid]]) {
    int f = pf[t], a = tab[f * 2], n = tab[f * 2 + 1]; float u = q[t * 2], z = q[t * 2 + 1];
    if (n == 0) { o[t] = 0; id[t] = 0; return; }
    int l = 0, h = n - 1;
    while (l < h) { int m = (l + h + 1) / 2; if (cu[(a + m) * 2] <= u) l = m; else h = m - 1; }
    if (l > 0 && u < cu[(a + l) * 2] + cu[(a + l) * 2 + 1] * z) l--;
    else if (l < n - 1 && u >= cu[(a + l + 1) * 2] + cu[(a + l + 1) * 2 + 1] * z) l++;
    const int K = 12;
    device const float* c = cz + (a + l) * K * 3;
    float r = c[2]; int k = 0; float du = u - cu[(a + l) * 2];
    for (int i = 1; i < K; i++) if (z > c[i * 3] + c[i * 3 + 1] * du) { r = c[i * 3 + 2]; k = i; }
    o[t] = r; id[t] = (a + l) * 16 + k;
}
// height maps of all sets in one buffer. q: u v (in tiles) ; ks: set
kernel void hmap(device float* o [[buffer(0)]], device const float* q [[buffer(1)]], device const int* ks [[buffer(2)]], device const float* a [[buffer(3)]], constant int& n [[buffer(4)]], uint t [[thread_position_in_grid]]) {
    float x = fract(q[t * 2]) * n - .5, y = fract(-q[t * 2 + 1]) * n - .5;
    float fx = x - floor(x), fy = y - floor(y);
    int x0 = (int(floor(x)) + n) % n, y0 = (int(floor(y)) + n) % n, x1 = (x0 + 1) % n, y1 = (y0 + 1) % n;
    int b = ks[t] * n * n;
    o[t] = mix(mix(a[b + y0 * n + x0], a[b + y0 * n + x1], fx), mix(a[b + y1 * n + x0], a[b + y1 * n + x1], fx), fy);
}
// contact heights: nk maps on one (x, y) grid ; hr: extra roughness per flow is already in them. returns the flow
kernel void flows(device int* f [[buffer(0)]], device const float* q [[buffer(1)]], device const float* g [[buffer(2)]], device const int* I [[buffer(3)]], device const float* A [[buffer(4)]], device float* top [[buffer(5)]], uint t [[thread_position_in_grid]]) {
    int nx = I[0], ny = I[1], nk = I[2];
    float x = clamp((q[t * 3] - A[0]) / A[2], 0.f, nx - 1.001f), y = clamp((q[t * 3 + 1] - A[1]) / A[2], 0.f, ny - 1.001f), z = q[t * 3 + 2];
    int i = int(x), j = int(y); float a = x - i, b = y - j;
    int r = 0; float h = 0;
    for (int k = 0; k < nk; k++) {
        device const float* m = g + k * nx * ny;
        h = mix(mix(m[i * ny + j], m[i * ny + j + 1], b), mix(m[(i + 1) * ny + j], m[(i + 1) * ny + j + 1], b), a);
        if (k < nk - 1 && r == k && z > h) r = k + 1;
    }
    f[t] = r; top[t] = h;
}
// columns: sites on a jittered lattice; each cell stands between bot and top. site: x y bot top (4 floats) per lattice cell
kernel void prism(device float* od [[buffer(0)]], device int* oi [[buffer(1)]], device const float* q [[buffer(2)]], device const float* st [[buffer(3)]], device const int* I [[buffer(4)]],
                  device const float* A [[buffer(5)]], uint t [[thread_position_in_grid]]) {
    float3 p = float3(q[t * 3], q[t * 3 + 1], q[t * 3 + 2]);
    int2 n = int2(I[0], I[1]);
    int2 c = clamp(int2(floor((p.xy - float2(A[0], A[1])) / float2(A[2], A[3]))), int2(2), n - 3);
    int ids[25]; float2 s[25]; float d2[25]; int k = 0, a = 0; float best = 1e20;
    for (int x = -2; x < 3; x++) for (int y = -2; y < 3; y++, k++) {
        int j = (c.x + x) * n.y + c.y + y;
        ids[k] = j; s[k] = float2(st[j * 4], st[j * 4 + 1]);
        float2 v = p.xy - s[k]; d2[k] = dot(v, v);
        if (d2[k] < best) { best = d2[k]; a = k; }
    }
    float2 ha = float2(st[ids[a] * 4 + 2], st[ids[a] * 4 + 3]);
    float vs = max(p.z - ha.y, ha.x - p.z);        // < 0 inside the column's height
    float joint = 9, solid = 9, empty = 9; int nb = -1, ns = -1, ne = -1;
    for (k = 0; k < 25; k++) if (k != a) {
        float2 v = s[k] - s[a]; float L = max(length(v), 1e-5f);
        float d = (d2[k] - best) / (2 * L);
        if (d < joint) { joint = d; nb = ids[k]; }
        float2 h = float2(st[ids[k] * 4 + 2], st[ids[k] * 4 + 3]);
        float w = max(p.z - h.y, h.x - p.z);
        if (w < 0) { if (d < solid) { solid = d; ns = ids[k]; } } else if (d < empty) { empty = d; ne = ids[k]; }
    }
    od[t * 3] = vs < 0 ? max(vs, -empty) : min(max(vs, 0.f) + 0.f, solid);
    od[t * 3 + 1] = joint; od[t * 3 + 2] = vs;
    // the neighbour across the face that bounds the solid here (else the nearest joint)
    int fb = vs < 0 ? ne : ns; if (fb >= 0) nb = fb;
    oi[t * 2] = ids[a]; oi[t * 2 + 1] = nb;
}
"""
_L = torch.mps.compile_shader(_SRC)


def T(a, d=torch.float32):
    return a.to(DEV, d) if torch.is_tensor(a) else torch.tensor(np.ascontiguousarray(a), dtype=d, device=DEV)


class Outline:
    """Closed outlines, one per flow. rings: list of (n, 2) arrays, counter-clockwise seen from above; shear: list of (n, 2)."""
    def __init__(self, rings, shear):
        tab, pv = [], []
        self.L = []
        for r, s in zip(rings, shear):
            r, s = np.asarray(r, float), np.asarray(s, float)
            e = np.linalg.norm(np.roll(r, -1, 0) - r, axis=1)
            cum = np.concatenate([[0], np.cumsum(e)[:-1]])
            tab.append((len(pv), len(r)))
            pv += list(np.concatenate([r, s, cum[:, None], e[:, None]], 1))
            self.L.append(e.sum())
        self.tab, self.pv = T(np.array(tab).reshape(-1), torch.int32), T(np.array(pv).reshape(-1))
        self.rings = rings
        self.npv = np.array(pv)
        self.first = np.array([t[0] for t in tab])

    def __call__(self, x, y, z, f):
        q = torch.stack([x, y, z], -1).contiguous()
        n = len(q)
        d, u, s = torch.empty(n, device=DEV), torch.empty(n, device=DEV), torch.empty(n, dtype=torch.int32, device=DEV)
        if n:
            _L.poly(d, u, s, q, f.to(torch.int32).contiguous(), self.tab, self.pv, threads=n)
        return d, u, s


class Panels:
    """Joint-bounded panels along each flow: which way each stands in or out. Irregular upright strips cut by cross joints.
    Rock comes off from the top of a strip or from under it, never as a hole in the middle."""
    K = 12

    def __init__(self, lengths, specs, rng):
        tab, cu, cz = [], [], []
        for L, q in zip(lengths, specs):
            if not q:
                tab.append((len(cu), 0))
                continue
            q = dict(dict(width=(1.2, 4.), tall=(1.5, 7.), depth=.5, quiet=.5, broken=.10, under=.10, tilt=.18, height=14.), **q)
            u, dp, cl = [0.], q["depth"], 0.
            while u[-1] < L:            # joints come in clusters: a few metres of close ones, then a broad quiet slab
                cl = .8 * cl + .6 * rng.normal()
                u.append(u[-1] + max(.45, rng.uniform(*q["width"]) * rng.choice([.35, .8, 1., 1.6], p=[.2, .3, .3, .2]) * np.exp(np.clip(.65 * cl, -1.1, 1.1))))
            n = len(u)
            m = np.arange(0, n + 8, 4)
            slow, busy = np.interp(np.arange(n), m, rng.normal(size=len(m))), np.interp(np.arange(n), m, rng.random(len(m)))
            tab.append((len(cu), n))
            for i in range(n):
                cu.append((u[i], rng.normal() * .04))
                z, o, row = -4., slow[i] * .4 * dp + rng.normal() * dp * .22, []
                o0 = o
                row.append((-99., 0., o))
                calm = busy[i] < q["quiet"]
                br = rng.uniform(.3, .95) * q["height"] if rng.random() < q["broken"] else 1e9
                if rng.random() < q["under"]:
                    row[0] = (-99., 0., o + rng.uniform(.4, 1.1) * dp)
                    z += rng.uniform(4., 4. + .4 * q["height"])
                    row.append((z, rng.normal() * q["tilt"], o))
                while len(row) < self.K:
                    z += rng.uniform(*q["tall"]) * rng.choice([.4, 1., 1.6], p=[.25, .5, .25]) * (1.7 if calm else 1.)
                    if br < z:
                        z, br = br, 1e9
                        o0 = o = o + rng.uniform(1.0, 2.3) * dp
                    else:
                        r = rng.random()
                        if r < (.12 if calm else .4):
                            o += abs(rng.normal()) * dp * .5
                        elif r < (.2 if calm else .75):
                            o = o0 + rng.normal() * dp * .18
                    row.append((z, rng.normal() * q["tilt"], o))
                cz += row
        self.tab, self.cu, self.cz = T(np.array(tab).reshape(-1), torch.int32), T(np.array(cu + [(0, 0)], "f4").reshape(-1)), T(np.array(cz + [(0, 0, 0)], "f4").reshape(-1))

    def __call__(self, u, z, f):
        n = len(u)
        o, i = torch.empty(n, device=DEV), torch.empty(n, dtype=torch.int32, device=DEV)
        if n:
            _L.panel(o, i, torch.stack([u, z], 1).contiguous(), f.to(torch.int32).contiguous(), self.tab, self.cu, self.cz, threads=n)
        return o, i


class Heights:
    """The scans' reliefs in one buffer. sets: (scan, tile metres, gain)."""
    def __init__(self, sets, n=1024):
        self.n = n
        self.a = torch.cat([(lib.get(s, n)["h"] * (size / lib.SIZE[s]) * g).reshape(-1) for s, size, g in sets])
        self.size = T(np.array([q[1] for q in sets]))

    def __call__(self, ks, uv):
        o = torch.empty(len(uv), device=DEV)
        if len(uv):
            _L.hmap(o, (uv / self.size[ks][:, None]).contiguous(), ks.to(torch.int32).contiguous(), self.a, self.n, threads=len(uv))
        return o


class Contacts:
    """Heights of the flows' tops on a fine plan grid (nk, nx, ny)."""
    def __init__(self, lo, step, g):
        self.g, self.I, self.A = g.contiguous().reshape(-1), T(np.array([g.shape[1], g.shape[2], g.shape[0]]), torch.int32), T(np.array([lo[0], lo[1], step], "f4"))

    def __call__(self, q):
        f, h = torch.empty(len(q), dtype=torch.int32, device=DEV), torch.empty(len(q), device=DEV)
        if len(q):
            _L.flows(f, q.contiguous(), self.g, self.I, self.A, h, threads=len(q))
        return f.long(), h


class Prisms:
    """Regular columns: a jittered lattice of sites, each with its own top (and bottom). topfn(x, y, rng) -> bottom, top."""
    def __init__(self, lo, hi, size, jit, rng, topfn):
        dx, dy = size, size * .866
        nx, ny = int((hi[0] - lo[0]) / dx) + 6, int((hi[1] - lo[1]) / dy) + 6
        i, j = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
        x = lo[0] + (i - 2.5 + .5 * (j & 1) + .25) * dx + rng.uniform(-jit, jit, i.shape) * dx * .5
        y = lo[1] + (j - 2.5 + .5) * dy + rng.uniform(-jit, jit, i.shape) * dy * .5
        b, t = topfn(x.ravel(), y.ravel(), rng)
        self.xy = np.stack([x.ravel(), y.ravel()], 1)
        self.top, self.bot = t, b
        self.st = T(np.stack([x.ravel(), y.ravel(), b, t], 1).astype("f4").reshape(-1))
        self.I = T(np.array([nx, ny]), torch.int32)
        self.A = T(np.array([lo[0] - 2.5 * dx, lo[1] - 2.5 * dy, dx, dy], "f4"))
        self.rnd = T(rng.random((nx * ny, 4)))
        self.sites = T(self.xy)

    def __call__(self, x, y, z):
        q = torch.stack([x, y, z], -1).contiguous()
        n = len(q)
        d, i = torch.empty(n * 3, device=DEV), torch.empty(n * 2, dtype=torch.int32, device=DEV)
        if n:
            _L.prism(d, i, q, self.st, self.I, self.A, threads=n)
        return d.view(n, 3), i.view(n, 2).long()


# ------------------------------------------------------------------------------------------------ plan outlines
def ragged(pts, rng, face=(4., 11.), step=(.5, 2.4), jog=.55, keep=None):
    """Break the straight sides of a closed outline into facets: set back and forward at joint-like corners. pts ccw (n, 2)."""
    pts = np.asarray(pts, float)
    out = []
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        e = b - a
        L = np.linalg.norm(e)
        t = e / L
        o = np.array([t[1], -t[0]])        # outwards for ccw
        out.append(a)
        if keep is not None and keep(a, b):
            continue
        s, off = rng.uniform(*face) * .5, 0.
        while s < L - face[0] * .45:
            new = np.clip(rng.normal() * step[1] * .55, -step[1], step[1] * .8)
            if abs(new - off) < step[0]:
                new = off + np.sign(new - off + 1e-9) * step[0]
            run = abs(new - off) * rng.uniform(.05, jog)    # how slanting the return is
            out += [a + t * s + o * off, a + t * (s + run) + o * new]
            off = new
            s += run + rng.uniform(*face)
    return np.array(out)


def clean(r, tol=.12):
    r = [np.asarray(q) for q in r]
    out = []
    for q in r:
        if not out or np.linalg.norm(q - out[-1]) > tol:
            out.append(q)
    return np.array(out)


def opened(r, w=.45):
    """The outline without fins thinner than 2 w (rock that thin has fallen long ago). Shapely is a build tool, kept in the cache."""
    import os
    import sys
    p = os.path.join(lib.ROOT, "Data/Photoreal/_cache/cliffs_py")
    if p not in sys.path:
        sys.path.insert(0, p)
    from shapely.geometry import Polygon
    g = Polygon(r)
    if not g.is_valid:
        g = g.buffer(0)
    q = g.buffer(-w, join_style=2, mitre_limit=4).buffer(w, join_style=2, mitre_limit=4)
    if q.geom_type != "Polygon":
        q = max(q.geoms, key=lambda a: a.area)
    o = np.array(q.exterior.coords)[:-1]
    if q.exterior.is_ccw is False:
        o = o[::-1]
    return o


# ------------------------------------------------------------------------------------------------ what gravity leaves
def supported(S, lo, hi, g, r, chunk=2_000_000):
    """S without the rock that hangs on by less than 2 r: the solid is worn down by r, and only what then still hangs together with the
    main body, or stands on the ground, is grown back. g: voxel size of the test."""
    from scipy import ndimage as ndi
    lo = np.array(lo, float)
    n = np.ceil((np.array(hi) - lo) / g).astype(int) + 1
    N, olo = int(np.prod(n)), T(lo)
    v = np.empty(N, bool)
    for s in range(0, N, chunk):
        k = torch.arange(s, min(N, s + chunk), device=DEV)
        v[s:s + chunk] = (S(torch.stack([k // int(n[1] * n[2]), (k // int(n[2])) % int(n[1]), k % int(n[2])], -1).float() * g + olo) < 0).cpu().numpy()
    v = v.reshape(n)
    v[:, :, 0] = v[:, :, 1]
    core = ndi.distance_transform_edt(np.pad(v, ((0, 0), (0, 0), (3, 0)), mode="edge"))[:, :, 3:] * g > r
    lb, c = ndi.label(core)
    if not c:
        return S, 0
    ar = np.bincount(lb.ravel())
    ar[0] = 0
    ok = np.zeros(c + 1, bool)
    ok[int(np.argmax(ar))] = True
    ok[np.unique(lb[:, :, 2])] = True
    ok[0] = False
    keep = ndi.distance_transform_edt(~ok[lb]) * g <= 1.8 * r + 1.2 * g
    lost = float((v & ~keep).sum()) * g ** 3
    K_ = torch.tensor(keep.reshape(-1), device=DEV)
    n_ = T(n, torch.long)

    def f(p):
        i = torch.minimum(((p - olo) / g + .5).long().clamp(min=0), n_ - 1)
        return torch.where(K_[i[:, 0] * n_[1] * n_[2] + i[:, 1] * n_[2] + i[:, 2]], S(p), .5)
    return f, lost


# ------------------------------------------------------------------------------------------------ dual contouring
def contour(S, lo, hi, h, block=8, grow=1, log=print, chunk=2_000_000):
    """S(p) < 0 is rock; it may jump. Returns verts, quads (outward), numpy."""
    lo = np.array(lo, float)
    nb = np.ceil((np.array(hi) - lo) / (h * block)).astype(int)
    H = h * block

    def ev(p):
        return torch.cat([S(q) for q in p.split(chunk)]) if len(p) else torch.empty(0, device=DEV)
    olo = T(lo)
    # coarse look for blocks near the surface: 2 samples per block side
    m = nb * 2 + 1
    N = int(np.prod(m))
    sg = np.empty(N, bool)
    for s in range(0, N, chunk):
        k = torch.arange(s, min(N, s + chunk), device=DEV)
        p = torch.stack([k // int(m[1] * m[2]), (k // int(m[2])) % int(m[1]), k % int(m[2])], -1).float() * (H / 2) + olo
        sg[s:s + chunk] = (S(p) < 0).cpu().numpy()
    sg = sg.reshape(m)
    from scipy import ndimage as ndi
    a = ndi.maximum_filter(sg, 3, mode="nearest") != ndi.minimum_filter(sg, 3, mode="nearest")
    act = np.zeros(nb, bool)
    for i in range(3):
        for j in range(3):
            for k in range(3):
                act |= a[i:, j:, k:][::2, ::2, ::2][:nb[0], :nb[1], :nb[2]]
    B = np.argwhere(act)
    log(f"  blocks {len(B)} of {act.size}")
    nn = block + 1
    g = np.stack(np.meshgrid(*[np.arange(nn)] * 3, indexing="ij"), -1).reshape(-1, 3)
    G = T(g)
    dims = nb * block + 1
    st = np.array([dims[1] * dims[2], dims[2], 1], "i8")
    es, ax_, fl = [], [], []
    per = max(1, chunk // (nn ** 3))
    for s in range(0, len(B), per):
        b = B[s:s + per]
        p = (T(b * block)[:, None, :] + G[None]).view(-1, 3) * h + olo
        v = (S(p) < 0).view(len(b), nn, nn, nn).cpu().numpy()
        for ax in range(3):
            sl0, sl1 = [slice(None), slice(0, block), slice(0, block), slice(0, block)], [slice(None), slice(0, block), slice(0, block), slice(0, block)]
            sl1[ax + 1] = slice(1, block + 1)
            x, y = v[tuple(sl0)], v[tuple(sl1)]
            i = np.argwhere(x != y)
            if len(i):
                gi = (b[i[:, 0]] * block + i[:, 1:]).astype("i8")
                es.append(gi @ st)
                ax_.append(np.full(len(i), ax, "i1"))
                fl.append(x[tuple(i.T)])
    es, ax_, fl = np.concatenate(es), np.concatenate(ax_), np.concatenate(fl)
    log(f"  edges {len(es) / 1e6:.2f} M")
    ijk = np.stack([es // st[0], (es // st[1]) % dims[1], es % dims[2]], 1)
    n = len(es)
    cp, cn = np.empty((n, 3), "f4"), np.empty((n, 3), "f4")
    for s in range(0, n, chunk):
        q = slice(s, s + chunk)
        a = T(ijk[q]) * h + olo
        b = a.clone()
        axq = T(ax_[q], torch.long)
        b[torch.arange(len(a), device=DEV), axq] += h
        ina = T(fl[q], torch.bool)
        pi, po = torch.where(ina[:, None], a, b), torch.where(ina[:, None], b, a)
        for _ in range(9):
            mid = (pi + po) / 2
            i = S(mid) < 0
            pi, po = torch.where(i[:, None], mid, pi), torch.where(i[:, None], po, mid)
        c = (pi + po) / 2
        e = h * .3
        gr = torch.empty_like(c)
        for k in range(3):
            d = torch.zeros(3, device=DEV)
            d[k] = e
            gr[:, k] = S(c + d) - S(c - d)
        cp[q], cn[q] = c.cpu().numpy(), (gr / gr.norm(dim=1, keepdim=True).clamp(min=1e-9)).cpu().numpy()
    # four cells round each crossed edge
    cd = dims - 1
    cs = np.array([cd[1] * cd[2], cd[2], 1], "i8")
    cells = np.empty((n, 4), "i8")
    ok = np.ones(n, bool)
    for ax in range(3):
        m_ = ax_ == ax
        u, v = [(1, 2), (2, 0), (0, 1)][ax]
        for k, (du, dv) in enumerate([(0, 0), (-1, 0), (-1, -1), (0, -1)]):
            c = ijk[m_].copy()
            c[:, u] += du
            c[:, v] += dv
            ok[m_] &= (c >= 0).all(1) & (c < cd).all(1)
            cells[m_, k] = c @ cs
    cells, fl, cp, cn = cells[ok], fl[ok], cp[ok], cn[ok]
    n = len(cells)
    uq, inv = np.unique(cells.reshape(-1), return_inverse=True)
    inv = inv.reshape(-1)
    e = np.repeat(np.arange(n), 4)
    P, Nn = cp[e].astype("f8"), cn[e].astype("f8")
    K = len(uq)
    cnt = np.bincount(inv, minlength=K).astype("f8")
    acc = lambda w: np.bincount(inv, w, minlength=K)
    ctr = np.stack([acc(P[:, k]) for k in range(3)], 1) / cnt[:, None]
    Q = P - ctr[inv]
    pd = (Q * Nn).sum(1)
    A = np.empty((K, 3, 3))
    for i in range(3):
        for j in range(i, 3):
            A[:, i, j] = A[:, j, i] = acc(Nn[:, i] * Nn[:, j])
    r = np.stack([acc(Nn[:, k] * pd) for k in range(3)], 1)
    A[:, range(3), range(3)] += .08 * cnt[:, None]
    x = np.linalg.solve(A, r[..., None])[..., 0]
    c0 = np.stack([uq // cs[0], (uq // cs[1]) % cd[1], uq % cd[2]], 1) * h + lo
    W = np.clip(ctr + x, c0 - .05 * h, c0 + 1.05 * h)
    F = inv.reshape(-1, 4)
    F = np.where(fl[:, None], F, F[:, ::-1])
    return W.astype("f4"), F.astype("i4")


def tris(P, Q):
    """Split quads along the diagonal that follows the crease."""
    a, b, c, d = [P[Q[:, i]] for i in range(4)]

    def nrm(u, v, w):
        g = np.cross(v - u, w - u)
        return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-12)
    s1 = (nrm(a, b, c) * nrm(a, c, d)).sum(1)
    s2 = (nrm(a, b, d) * nrm(b, c, d)).sum(1)
    k = (s2 > s1)[:, None]
    t1 = np.where(k, Q[:, [0, 1, 3]], Q[:, [0, 1, 2]])
    t2 = np.where(k, Q[:, [1, 2, 3]], Q[:, [0, 2, 3]])
    F = np.concatenate([t1, t2])
    p = P[F]
    ar = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    return F[(ar > 1e-9) & (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]


def biggest(P, F, keep=1, min_frac=None):
    """Drop everything that hangs in the air."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = len(P)
    g = coo_matrix((np.ones(len(F) * 2, "i1"), (np.concatenate([F[:, 0], F[:, 1]]), np.concatenate([F[:, 1], F[:, 2]]))), shape=(n, n))
    k, l = connected_components(g, directed=False)
    c = np.bincount(l)
    ok = np.zeros(k, bool)
    ok[np.argsort(c)[::-1][:keep]] = True
    m = ok[l]
    idx = np.cumsum(m) - 1
    return P[m], idx[F[m[F[:, 0]]]].astype("i4"), k

"""Whole rocks as one mesh, fourth method: ONE continuous mass that is cut into, never put together from blocks. The large form is a signed field (forms.py); the lava pile
dips through it and gives it seams and ledges; clefts run up it; the skin is broken along irregular fracture planes at 10, 3.5, 1.2 and 0.5 m (every cell of a warped, upright
lattice has a plane of its own, so faces are flat, breaks are sharp and no corner is square); one or two flows only are columnar: narrow five and six sided columns packed
without gaps, long, seen as shallow ribs. Same interface as massif.Massif, whose dress(), turf() and build() do the rest. Metres, z up."""
import numpy as np
import torch

import massif as M
import rock as R
import strata as X
from geo import DEV, Noise, ss
from strata import T

_K = torch.mps.compile_shader("""
#include <metal_stdlib>
using namespace metal;
inline uint hs(int3 c, int s) { uint h = uint(c.x) * 73856093u ^ uint(c.y) * 19349663u ^ uint(c.z) * 83492791u ^ uint(s) * 2654435761u; h ^= h >> 15; h *= 2246822519u; h ^= h >> 13; h *= 3266489917u; h ^= h >> 16; return h; }
inline float3 h3(int3 c, int s) { return float3(hs(c, s) & 0xFFFFFF, hs(c, s + 101) & 0xFFFFFF, hs(c, s + 202) & 0xFFFFFF) / 16777216.f; }
// q in cells ; A: jitter ; o: height of the cell's own plane (-1/2..1/2 plus tilt), distance to its border in cells, the cell's number 0..1, a second number
kernel void cells(device float* o [[buffer(0)]], device const float* q [[buffer(1)]], constant int& seed [[buffer(2)]], device const float* A [[buffer(3)]], uint t [[thread_position_in_grid]]) {
    float3 p = float3(q[t * 3], q[t * 3 + 1], q[t * 3 + 2]); int3 c = int3(floor(p)); float best = 1e9, b = 1e9; float3 sa = 0; int3 ca = c;
    for (int i = 0; i < 27; i++) { int3 k = c + int3(i % 3, (i / 3) % 3, i / 9) - 1; float3 s = float3(k) + .5f + A[0] * (h3(k, seed) - .5f); float3 v = p - s; float d = dot(v, v); if (d < best) { best = d; sa = s; ca = k; } }
    for (int i = 0; i < 27; i++) { int3 k = c + int3(i % 3, (i / 3) % 3, i / 9) - 1; if (all(k == ca)) continue; float3 s = float3(k) + .5f + A[0] * (h3(k, seed) - .5f); float3 v = s - sa; float d = (dot(p - s, p - s) - best) / (2 * max(length(v), 1e-4f)); b = min(b, d); }
    float3 r = h3(ca, seed + 7), g = h3(ca, seed + 13) - .5f; o[t * 4] = r.x - .5f + A[1] * dot(p - sa, g) * 2; o[t * 4 + 1] = b; o[t * 4 + 2] = r.y; o[t * 4 + 3] = r.z;
}
// the same cells, but where the middle of p's cell lies (in cells) and three numbers of its own
kernel void sites(device float* o [[buffer(0)]], device const float* q [[buffer(1)]], constant int& seed [[buffer(2)]], device const float* A [[buffer(3)]], uint t [[thread_position_in_grid]]) {
    float3 p = float3(q[t * 3], q[t * 3 + 1], q[t * 3 + 2]); p.x += A[1] * float(int(floor(p.z)) % 7); int3 c = int3(floor(p)); float best = 1e9; float3 sa = 0; int3 ca = c;
    for (int i = 0; i < 27; i++) { int3 k = c + int3(i % 3, (i / 3) % 3, i / 9) - 1; float3 s = float3(k) + .5f + A[0] * (h3(k, seed) - .5f); float3 v = p - s; float d = dot(v, v); if (d < best) { best = d; sa = s; ca = k; } }
    float3 r = h3(ca, seed + 7); sa.x -= A[1] * float(int(floor(p.z)) % 7); o[t * 6] = sa.x; o[t * 6 + 1] = sa.y; o[t * 6 + 2] = sa.z; o[t * 6 + 3] = r.x; o[t * 6 + 4] = r.y; o[t * 6 + 5] = r.z;
}
kernel void cols(device float* o [[buffer(0)]], device const float* q [[buffer(1)]], constant int& seed [[buffer(2)]], device const float* A [[buffer(3)]], uint t [[thread_position_in_grid]]) {
    float2 p = float2(q[t * 3], q[t * 3 + 1]); p.x += .5f * float(int(floor(p.y)) & 1); int2 c = int2(floor(p)); float best = 1e9, b = 1e9; float2 sa = 0; int2 ca = c;
    p = float2(q[t * 3], q[t * 3 + 1]);
    for (int x = -2; x < 3; x++) for (int y = -2; y < 3; y++) { int2 k = c + int2(x, y); float3 h = h3(int3(k, 0), seed); float2 s = float2(k) + .5f - float2(.5f * float(k.y & 1), 0) + A[0] * (h.xy - .5f); float2 v = p - s; float d = dot(v, v); if (d < best) { best = d; sa = s; ca = k; } }
    for (int x = -2; x < 3; x++) for (int y = -2; y < 3; y++) { int2 k = c + int2(x, y); if (all(k == ca)) continue; float3 h = h3(int3(k, 0), seed); float2 s = float2(k) + .5f - float2(.5f * float(k.y & 1), 0) + A[0] * (h.xy - .5f); float2 v = s - sa; b = min(b, (dot(p - s, p - s) - best) / (2 * max(length(v), 1e-4f))); }
    float z = q[t * 3 + 2]; float3 r = h3(int3(ca, 0), seed + 7); float L = .7f + 1.6f * r.x; int sg = int(floor(z / L + r.y)); float3 u = h3(int3(ca, sg), seed + 17);
    o[t * 4] = u.x - .5f; o[t * 4 + 1] = b; o[t * 4 + 2] = r.z; o[t * 4 + 3] = u.y;
}
""")


def _run(k, q, seed, a, b):
    o = torch.empty(len(q) * 4, device=DEV)
    if len(q):
        getattr(_K, k)(o, q.contiguous(), int(seed), T([a, b]), threads=len(q))
    return o.view(-1, 4)


def _sites(p, size, seed, jit):
    """the middle of the cell p lies in, in metres, and three numbers of the cell"""
    c = T(np.array(size)); o = torch.empty(len(p) * 6, device=DEV)
    if len(p):
        _K.sites(o, (p / c).contiguous(), int(seed), T([jit, 0.]), threads=len(p))
    o = o.view(-1, 6); return o[:, :3] * c, o[:, 3:]


KINDS = {  # share of the coarse breaks, of the fine ones, texture set
    "massive": dict(big=1.0, fine=.85, set="Sheet"), "blocky": dict(big=.8, fine=1.35, set="Sheet"), "slabs": dict(big=.6, fine=1.2, set="Sheet"), "columns": dict(big=.55, fine=.30, set="Jointed")}                    # (T_BasaltCrag is a pale, even plaster: at 10 m it gave the rock away)


class Crag:
    """sdf: (array, lo, step), < 0 inside. flows: [(top, kind, tone, mauve, red band m)] bottom up. scale: 1 for a rock of 250 m, less for smaller ones. shelves: [(x, y, z, a, b, turn)]"""
    def __init__(s, sdf, flows, seed, ground=None, shelves=(), dip=(.03, .02), zmin=-4., wob=1.6, scale=1., col=1.15, cleft=1., seam=1., calm=None, facets=False, dev=2.4):
        s.facets, s.dev, s.dip, s.flat = facets, dev, dip, .36
        s.M, s.fl, s.seed, s.ground, s.shelves, s.zmin, s.sc, s.cw, s.cleft, s.seam = M.Field(*sdf), flows, seed, ground, shelves, zmin, scale, col, cleft, seam; s.calm = M.Field(*calm) if calm else None
        s.N = Noise(seed); a, lo, st = sdf; s.lo, s.hi = np.array(lo, float), np.array(lo) + (np.array(a.shape) - 1) * st; rng = np.random.default_rng(seed)
        s.f = [dict(set=KINDS[k]["set"], tone=t, mauve=m) for _, k, t, m, _ in flows]; s.set = T(np.array([R.ORDER.index(q["set"]) for q in s.f]), torch.long); s.nf = len(flows)
        g = .5; C = M.contacts(flows, seed, s.lo, s.hi, dip, wob); s.C = X.Contacts(s.lo[:2], g, T(np.concatenate([C, np.full((1, *C.shape[1:]), 9e3)]))); s.Cm = M.Map(np.concatenate([np.full((1, *C.shape[1:]), -99.), C, np.full((1, *C.shape[1:]), 9e3)]), s.lo[:2], g)
        s.tuff = T(np.array([q[4] for q in flows] + [0.])); q = [KINDS[k[1]] for k in flows + [flows[-1]]]; s.big, s.fine = T(np.array([k["big"] for k in q])), T(np.array([k["fine"] for k in q])); s.iscol = T(np.array([k[1] == "columns" for k in flows + [flows[-1]]], float))
        t = rng.uniform(0, 2 * np.pi, s.nf + 1); r = rng.uniform(.05, .20, s.nf + 1); s.lean = T(np.stack([np.cos(t) * r, np.sin(t) * r], 1)); s.z0 = T(np.array([zmin] + [k[0] for k in flows]))

    def flow(s, p):
        f, top = s.C(p); i, j = s.Cm.i(p[:, 0], p[:, 1]); return f.clamp(max=s.nf), top, s.Cm.a[f, i, j]

    def plates(s, p, c, k):
        return _run("cells", s.warp(p, 6.) / T(np.array(c)), 900 + k, .8, 0.)[:, 2] - .5

    def warp(s, p, w):
        return p + w * .22 * torch.stack([s.N.fbm(p / w * .55 + 5. * i, 2, 300 + i) for i in range(3)], 1) * 2

    def snap(s, n, f, p, how=.8):
        """a normal turned towards the rock's own joints: upright ones at three bearings, which swing slowly from place to place, and the bedding"""
        az = torch.atan2(n[:, 1], n[:, 0]); ph = 1.7 * s.N.fbm(p * T([1 / 90., 1 / 90., 1 / 120.]), 2, 371) + .45 * f; st = np.pi / 3; a2 = torch.round((az - ph) / st) * st + ph + .16 * torch.sin(az * 5. + p[:, 2] * .2); up = ss(.62, .86, n[:, 2].abs())
        h = torch.stack([torch.cos(a2), torch.sin(a2), n[:, 2].clamp(-.25, .42) * .55], 1); b = torch.stack([torch.full_like(az, -s.dip[0]), torch.full_like(az, -s.dip[1]), torch.ones_like(az)], 1) * torch.sign(n[:, 2:3]); t = h * (1 - up)[:, None] + b * up[:, None]; t = t / t.norm(dim=1, keepdim=True)
        r = n + (t - n) * how; return r / r.norm(dim=1, keepdim=True).clamp(min=1e-6)

    def broken(s, p, f):
        """distance to the rock as a pile of flat faces: every cell of a coarse lattice has one plane, laid through the form where the cell lies and turned to the joints; every smaller cell a plane of its own on that one"""
        k = s.sc; a0, a1, a2 = 1.9 * k, .95 * k ** .7, .34; z0, z1, z2 = 8.5 * k, 3.3 * k ** .7, 1.15; big, fine = s.big[f], s.fine[f]; amt = .45 + .75 * ss(-.35, .4, s.N.fbm(p / (24 * k), 2, 372) * 2)
        s2, r2 = _sites(p, (z2, z2, z2 * .8), 611, .95); s1, r1 = _sites(s2, (z1, z1, z1 * .85), 612, .9); s0, r0 = _sites(s1, (z0, z0, z0 * 1.35), 613, .85)
        e = .6 * k; M0 = s.M(s0); g = torch.stack([s.M(s0 + T([e if j == i else 0. for j in range(3)])) - s.M(s0 - T([e if j == i else 0. for j in range(3)])) for i in range(3)], 1); g = g / g.norm(dim=1, keepdim=True).clamp(min=1e-6); m = M0.clamp(-4 * k - 3, 4 * k + 3)
        n0 = s.snap(g + .35 * (r0 - .5), f, s0, .72); n1 = s.snap(n0 + .75 * (r1 - .5), f, s1, .55); n2 = n1 + .85 * (r2 - .5); n2 = n2 / n2.norm(dim=1, keepdim=True)
        v = m + ((s1 - s0) * n0).sum(1) + a0 * amt * big * (r0[:, 0] - .5); v = v + ((s2 - s1) * n1).sum(1) + a1 * amt * (r1[:, 0] - .5) * (.4 + .6 * fine)
        return v + ((p - s2) * n2).sum(1) + a2 * fine * (r2[:, 0] - .5) * amt if s.facets == "fine" else v + ((p - s2) * n1).sum(1)

    def cut(s, p, d0, f, top, bot):
        """metres that have come off the form at p"""
        k = s.sc; n3 = lambda x, o, q: s.N.fbm(x, o, q) * 2                                 # noqa: E731
        big, fine, col = s.big[f], s.fine[f], s.iscol[f]; h = (top - bot).clamp(min=1.); t = ((p[:, 2] - bot) / h).clamp(0, 1)
        # columns only on parts of their flow, dying out sideways and upwards
        cm = col * ss(-.30, .10, n3(p * T([1 / 38., 1 / 38., 1 / 50.]) / k, 2, 310)) * ss(1., .80, t + .10 * n3(p / 9., 2, 311))
        # the seams between flows, hollowed out unevenly; the foot of a flow stands forward
        gap = top - p[:, 2]; w = (s.tuff[f] + .5) * (1 + .7 * n3(p * T([.05, .05, .0]) / k, 2, 312)).clamp(min=.1); un = ss(-.25, .35, n3(p * T([.035, .035, 0]) / k + 3, 2, 313)); e = s.seam * un * (1.5 * ss(1., .15, gap / (1.6 * w)) + .5 * ss(.95, .2, (p[:, 2] - bot) / (.8 * w))) * (.5 + .5 * k)
        # clefts: joint lines that run up the face, not plumb, some of them deep
        q = s.warp(p, 40. * k) * T([1 / 21., 1 / 21., 1 / 150.]) / k; c = s.N.fbm(q, 2, 320).abs() * 2; c2 = s.N.fbm(q * T([2.9, 2.9, 2.6]) + 9, 1, 321).abs() * 2
        e = e + s.cleft * k * (3.4 * ss(.16, .0, c) * ss(-.2, .4, n3(p / 60. / k, 2, 322)) + .9 * ss(.12, .0, c2) * ss(-.25, .3, n3(p / 30. / k, 2, 323)))
        # whole plates gone, then blocks, then chips: flat faces, each with a tilt of its own
        for i, (sz, tall, am, tilt, jit) in enumerate(((.42, .8, .10, .8, .95),) if s.facets == "fine" else ((10. * k, 1.7, 2.3 * k, .60, .85), (3.8 * k ** .7, 1.5, 1.15 * k ** .7, .75, .9), (1.4, 1.35, .40, .85, .95), (.55, 1.2, .11, .8, .95))):
            a = torch.full_like(t, 1.) * am * (fine if s.facets == "fine" else big if i < 1 else (.35 + .65 * big) if i < 2 else fine) * (1 - cm * (.45, .55, .85, .8)[i if s.facets != "fine" else 3])
            u = _run("cells", (s.warp(p, sz * 1.6) if i == 0 and s.facets != "fine" else p + .10 * sz * torch.stack([s.N.fbm(p / sz / 2.2 + 5. * j, 1, 360 + j) for j in range(3)], 1)) / T([sz, sz, sz * tall]), s.seed % 977 + 31 * i, jit, tilt); m = .55 + .75 * ss(-.4, .4, n3(p / (sz * 5), 2, 330 + i))      # more broken here, less there
            e = e + a * m * (u[:, 0] + .5); e = e + (0., .22, .10, .0)[i if s.facets != "fine" else 3] * a / am * ss(.055, .0, u[:, 1] * sz / 3) * (u[:, 2] < .45)                                           # some breaks gape
        # the columns: ribs with a groove between, now and then one broken off
        i = torch.nonzero(cm > .02)[:, 0]
        if len(i):
            z = p[i, 2] - s.z0[f[i]]; fan = torch.stack([s.N.fbm(torch.stack([p[i, 0] / 55., p[i, 1] / 55., f[i] * 2.3 + 9. * j], 1), 2, 340 + j) for j in range(2)], 1) * 2
            xy = p[i, :2] - (s.lean[f[i]] + .30 * fan) * z[:, None] + .25 * s.cw * torch.stack([s.N.fbm(torch.stack([p[i, 0] / 5., p[i, 1] / 5., z / 14.], 1), 2, 345 + j) for j in range(2)], 1) * 2; z_ = z / 11.
            u = _run("cols", torch.cat([xy / s.cw, z_[:, None]], 1), 77, .55, 0.); e[i] = e[i] + cm[i] * s.cw * (.34 * (u[:, 0] + .5) + .30 * ss(.16, .0, u[:, 1]) + .9 * (u[:, 3] < .10))
        return e

    def S0(s, p, info=False):
        f, top, bot = s.flow(p); d = s.M(p); m = torch.nonzero(d.abs() < 12 * max(s.sc, .5))[:, 0]
        if len(m):
            e = s.cut(p[m], d[m], f[m], top[m], bot[m]); e = e - (.5 if s.facets == "fine" else 1.6) * s.sc                       # as much stands out as goes in
            if s.facets:
                q = s.broken(p[m], f[m]) - d[m]; w = s.dev * s.sc + .5; e = e * (1. if s.facets == "fine" else .85) + (1. if s.facets == "fine" else s.flat) * w * torch.tanh(q / w)              # flat faces, but never far from the form
            if s.calm is not None:
                e = e * s.calm(p[m])
            d[m] = d[m] + e
        return (d, f, f, top) if info else d

    def S(s, p):
        d = s.S0(p); d = d + .030 * s.N.fbm(p * 1.9, 3, 90) * 2 * ss(.6, .1, d.abs())
        for x, y, z, a, b, t in s.shelves:
            c, w = np.cos(t), np.sin(t); u, v = (p[:, 0] - x) * c + (p[:, 1] - y) * w, -(p[:, 0] - x) * w + (p[:, 1] - y) * c; e = ((u / a) ** 2 + (v / b) ** 2).sqrt() + .34 * s.N.fbm(p * T([.22, .22, .0]), 3, 98) * 2
            pl = p[:, 2] - z; fill = torch.maximum(torch.maximum(pl, (e - 1.) * min(a, b) - .5 * (-pl).clamp(min=0)), z - 1.6 - p[:, 2]); d = torch.minimum(d, fill); d = torch.where((e < .97) & (pl > 0) & (pl < 9), torch.minimum(pl, (1 - e) * min(a, b)).clamp(min=.01).maximum(d), d)
        return torch.maximum(d, s.zmin - p[:, 2])

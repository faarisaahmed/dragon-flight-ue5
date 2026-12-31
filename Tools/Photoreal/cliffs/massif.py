"""Whole rocks as one mesh, third method: the large form is given (a signed field on a grid), the lava pile cuts it into flows, every flow is jointed into
upright blocks of its own size and lean, and the rock is what is left when the blocks outside the form have fallen: flat joint faces, sharp breaks, ledges
where a flow ends. Splinters of about a metre are off the edges. Turf lies where soil can lie, as a sheet of its own.

    bl.py --cmd python3 massif.py [--h metres] [--tris n] [--look] [--dry] name ...        (names: forms.py)
Uses the kit's writer, colours and texture sets (make.py, skin.py), so slots and tints are the same as on every other piece. Metres, z up, Blender axes."""
import json
import os
import sys
import time
import zlib

import numpy as np
import torch
from scipy import ndimage as ndi

import fast
import geo
import lib
import make
import rock as R
import skin
import strata as X
from geo import DEV, Noise, ss
from strata import T

sys.path.insert(0, os.path.join(lib.ROOT, "Data/Photoreal/_cache/cliffs_py"))
import fast_simplification as fs  # noqa: E402

G = ndi.gaussian_filter
_L = torch.mps.compile_shader("""
#include <metal_stdlib>
using namespace metal;
inline float h1(int a) { uint h = uint(a) * 2654435761u; h ^= h >> 15; h *= 2246822519u; h ^= h >> 13; return float(h & 0xFFFFFF) / 16777216.f; }
inline float edge(device const float* s, int j, int k) { return s[2] + (k + .42f * (h1(j * 64 + k) - .5f)) * s[3]; }
// q: x y z in the flow's leaning frame ; fl: flow ; I per flow: nx ny first ; A per flow: x0 y0 cell ; st per site: x y z0 height first-of-keep count
kernel void blocks(device float* o [[buffer(0)]], device int* id [[buffer(1)]], device const float* q [[buffer(2)]], device const int* fl [[buffer(3)]], device const int* I [[buffer(4)]],
                   device const float* A [[buffer(5)]], device const float* st [[buffer(6)]], device const uchar* keep [[buffer(7)]], device const int* kf [[buffer(8)]], uint t [[thread_position_in_grid]]) {
    int f = fl[t]; int nx = I[f * 3], ny = I[f * 3 + 1], first = I[f * 3 + 2];
    float3 p = float3(q[t * 3], q[t * 3 + 1], q[t * 3 + 2]);
    int2 c = clamp(int2(floor((p.xy - float2(A[f * 3], A[f * 3 + 1])) / A[f * 3 + 2])), int2(2), int2(nx, ny) - 3);
    int ids[25]; float d2[25]; int k = 0, a = 0; float best = 1e20;
    for (int x = -2; x < 3; x++) for (int y = -2; y < 3; y++, k++) {
        int j = first + (c.x + x) * ny + c.y + y; ids[k] = j; device const float* s = st + j * 4;
        float2 v = p.xy - float2(s[0], s[1]); d2[k] = dot(v, v); if (d2[k] < best) { best = d2[k]; a = k; }
    }
    bool in = false; float d = 4, jn = 4; int me = 0; device const float* sa = st + ids[a] * 4;
    for (int pass = 0; pass < 25; pass++) {
        int m = pass == 0 ? a : (pass <= a ? pass - 1 : pass); int j = ids[m]; device const float* s = st + j * 4; int n = kf[j * 2 + 1], o0 = kf[j * 2];
        float bis = 0; if (pass) { float2 v = float2(s[0], s[1]) - float2(sa[0], sa[1]); bis = (d2[m] - best) / (2 * max(length(v), 1e-4f)); if (bis > 4) continue; }
        int ks = int(floor((p.z - s[2]) / s[3])); if (p.z < edge(s, j, ks)) ks--; else if (p.z >= edge(s, j, ks + 1)) ks++;
        for (int e = -1; e < 2; e++) {
            int kk = ks + (pass == 0 ? (e == -1 ? 0 : (e == 0 ? -1 : 1)) : e); bool has = kk >= 0 && kk < n && keep[o0 + kk] != 0; if (kk < 0) has = true;
            float vz = kk == ks ? -1 : (kk < ks ? p.z - edge(s, j, kk + 1) : edge(s, j, kk) - p.z); float w = max(bis, vz);
            if (pass == 0 && kk == ks) { in = has; me = o0 + kk; continue; }
            if (has != in) d = min(d, w); else jn = min(jn, w);
        }
    }
    o[t * 3] = in ? -d : d; o[t * 3 + 1] = jn; o[t * 3 + 2] = best; id[t] = me;
}
kernel void tri3(device float* o [[buffer(0)]], device const float* q [[buffer(1)]], device const float* a [[buffer(2)]], device const int* n [[buffer(3)]], device const float* A [[buffer(4)]], uint t [[thread_position_in_grid]]) {
    float3 p = clamp((float3(q[t * 3], q[t * 3 + 1], q[t * 3 + 2]) - float3(A[0], A[1], A[2])) / A[3], float3(0), float3(n[0], n[1], n[2]) - 1.001f); int3 i = int3(p); float3 f = p - float3(i); float r = 0;
    for (int k = 0; k < 8; k++) { int3 c = int3(k & 1, (k >> 1) & 1, (k >> 2) & 1); float3 w = select(1 - f, f, c == 1); int3 j = i + c; r += w.x * w.y * w.z * a[(j.x * n[1] + j.y) * n[2] + j.z]; }
    o[t] = r;
}
""")


class Field:
    """a grid of values read in between"""
    def __init__(s, a, lo, st):
        s.a, s.n, s.A = T(a.astype("f4")).contiguous().reshape(-1), T(np.array(a.shape), torch.int32), T(np.array([*lo, st], "f4"))

    def __call__(s, p):
        o = torch.empty(len(p), device=DEV)
        if len(p):
            _L.tri3(o, p.contiguous(), s.a, s.n, s.A, threads=len(p))
        return o


class Map:
    """layers of a plan map, nearest cell"""
    def __init__(s, a, lo, st):
        s.a, s.lo, s.st, s.n = T(a.astype("f4")), lo, st, a.shape

    def i(s, x, y):
        return ((x - s.lo[0]) / s.st + .5).long().clamp(0, s.n[-2] - 1), ((y - s.lo[1]) / s.st + .5).long().clamp(0, s.n[-1] - 1)


KINDS = {  # size of the blocks across, their height, how far a flow may lean, texture set
    "columns": dict(rough=0.1, a=(1.7, 2.6), h=(3.0, 8.0), lean=.20, fan=.34, set="Jointed"),
    "massive": dict(rough=0.08, a=(3.6, 5.4), h=(3.5, 8.5), lean=.10, fan=.12, set="Sheet"),
    "blocky": dict(rough=0.34, a=(2.2, 3.4), h=(1.6, 3.6), lean=.08, fan=.16, set="Block"),
    "slabs": dict(rough=0.28, a=(2.6, 4.2), h=(.7, 1.6), lean=.04, fan=.06, set="Ledge")}


def contacts(flows, seed, lo, hi, dip=(.03, .02), wob=1.6, g=.5):
    """height of every flow's top over the plan: gently bent, and broken by a hand or two at joints"""
    N = Noise(seed); n = np.ceil((np.array(hi[:2]) - np.array(lo[:2])) / g).astype(int) + 1; x, y = np.meshgrid(lo[0] + np.arange(n[0]) * g, lo[1] + np.arange(n[1]) * g, indexing="ij"); P = lambda sx, z: T(np.stack([x.ravel() * sx, y.ravel() * sx, np.full(x.size, z)], 1))  # noqa: E731
    C = []
    for k, q in enumerate(flows):
        w = (N.fbm(P(1 / 38., k * 3.7), 3, 70).cpu().numpy() * 2.4 * wob + N.fbm(P(1 / 7., k * 1.7), 2, 71).cpu().numpy() * .8).reshape(x.shape)
        sn = np.random.default_rng(seed + k).random((64, 64)); c = 4.2; j = (((x * .8 + y * .6) / c).astype(int) % 64, ((y * .8 - x * .6) / c).astype(int) % 64); C.append(q[0] + dip[0] * x + dip[1] * y + w + (sn[j] - .5) * 1.3)
    for k in range(1, len(C)):
        C[k] = np.maximum(C[k], C[k - 1] + 1.5)
    return np.stack(C)


class Massif:
    """sdf: (array, lo, step), < 0 inside the form. flows: [(top, kind, tone, mauve, tuff metres)] bottom up. ground(x, y) -> height of the land round it (numpy); shelves: [(x, y, z, a, b, turn)] level spots that must be there."""
    def __init__(s, sdf, flows, seed, ground=None, shelves=(), dip=(.03, .02), chips=.95, zmin=-4., wob=1.6, size=1.):
        s.M, s.fl, s.seed, s.ground, s.shelves, s.zmin = Field(*sdf), flows, seed, ground, shelves, zmin
        s.N = Noise(seed); rng = np.random.default_rng(seed); a, lo, st = sdf; hi = np.array(lo) + (np.array(a.shape) - 1) * st; s.lo, s.hi = np.array(lo, float), hi
        s.f = [dict(set=KINDS[k]["set"], tone=t, mauve=m) for _, k, t, m, _ in flows]; s.set = T(np.array([R.ORDER.index(q["set"]) for q in s.f]), torch.long)
        g = .5; C = contacts(flows, seed, s.lo, hi, dip, wob); s.C = X.Contacts(s.lo[:2], g, T(np.concatenate([C, np.full((1, *C.shape[1:]), 9e3)]))); s.Cm = Map(np.concatenate([np.full((1, *C.shape[1:]), -99.), C, np.full((1, *C.shape[1:]), 9e3)]), s.lo[:2], g); s.nf = len(flows)
        s.tuff = T(np.array([q[4] for q in flows] + [0.])); z0 = np.array([s.zmin] + [q[0] for q in flows]); s.z0 = T(z0)
        # the blocks of every flow
        s.lean, s.fan = [], []; I, A, st_, kf, W, own = [], [], [], [], [], []; first = kn = 0
        for k, q in enumerate(flows + [flows[-1]]):
            K = KINDS[q[1]]; a = rng.uniform(*K["a"]) * size; t = rng.uniform(0, 2 * np.pi); s.lean.append([np.cos(t) * K["lean"] * rng.uniform(.3, 1), np.sin(t) * K["lean"] * rng.uniform(.3, 1)]); s.fan.append(K["fan"])
            m = np.ceil((hi[:2] - s.lo[:2] + 40) / a).astype(int) + 6; i, j = np.meshgrid(np.arange(m[0]), np.arange(m[1]), indexing="ij"); x0, y0 = s.lo[0] - 20 - 3 * a, s.lo[1] - 20 - 3 * a
            sx, sy = x0 + (i + .5 + .5 * (j & 1) * .8 + rng.uniform(-.36, .36, i.shape)) * a, y0 + (j + .5 + rng.uniform(-.36, .36, i.shape)) * a
            h = rng.uniform(*K["h"], i.shape); bot = z0[k] - 17.; top = (q[0] if k < len(flows) else hi[2]) + 17.; nk = np.maximum(np.ceil((top - bot) / h).astype(int) + 1, 1); b0 = bot - h * rng.random(i.shape)
            I.append((*m, first)); A.append((x0, y0, a)); st_.append(np.stack([sx, sy, b0, h], -1).reshape(-1, 4)); off = kn + np.r_[0, np.cumsum(nk.ravel())[:-1]]; kf.append(np.stack([off, nk.ravel()], 1)); N_ = int(nk.sum())
            r = np.repeat(np.arange(i.size), nk.ravel()); kk = np.arange(N_) - np.repeat(off - kn, nk.ravel()); W.append(np.stack([sx.ravel()[r], sy.ravel()[r], b0.ravel()[r] + (kk + .5) * h.ravel()[r]], 1)); own.append(np.stack([np.full(N_, k), kk, np.full(N_, a)], 1))
            first += i.size; kn += N_
        s.lean, s.fan = T(np.array(s.lean)), T(np.array(s.fan)); s.I, s.A, s.st, s.kf = T(np.array(I).reshape(-1), torch.int32), T(np.array(A).reshape(-1)), T(np.concatenate(st_).reshape(-1)), T(np.concatenate(kf).reshape(-1), torch.int32)
        W, own = np.concatenate(W), np.concatenate(own); f = T(own[:, 0], torch.long); q = T(W); w = q.clone(); w[:, :2] += s.bend(q[:, 0], q[:, 1], q[:, 2], f); rnd = T(rng.random(len(W)))
        d = torch.cat([s.M(p) for p in w.split(2_000_000)]); a_ = T(own[:, 2]); ro = T(np.array([KINDS[q[1]]["rough"] for q in flows + [flows[-1]]]))[f]
        # whole slabs have come off together: the face stands forward and back by plates of ten or fifteen metres, each of them plane
        plate = sum(s.plates(w, c, 200 + k) * m for k, (c, m) in enumerate((((19., 19., 24.), 2.4), ((8., 8., 12.), .5)))); keep = d + a_ * (rnd - .5) * ro + plate < 0
        # nothing is held up by air: a block whose own foot is gone hangs on only deep in the rock
        kb = keep.cpu().numpy(); dn, k_, a2 = d.cpu().numpy(), own[:, 1].astype(int), own[:, 2]; under = np.r_[False, kb[:-1]] | (k_ == 0); kb &= under | (dn < -.9 * a2)
        s.keep = T(kb, torch.uint8).contiguous(); print(f"  {len(kb) / 1e6:.2f} M blocks, {kb.mean() * 100:.0f} % stand", flush=True)
        s.chip = None
        if chips:
            s.splinter(chips, rng)

    def plates(s, p, c, k):
        """a value between -1/2 and 1/2, the same all over a cell of a loose lattice"""
        q = p / T(np.array(c)); q = q + .8 * torch.stack([s.N.fbm(q * .45 + 7. * i, 1, k + 31) for i in range(3)], 1) * 2; r = torch.floor(q + torch.stack([torch.floor(q[:, 2]) * .37, torch.floor(q[:, 2]) * .61, q[:, 0] * 0], 1)); return torch.frac(torch.sin((r * T([12.9898, 78.233, 37.719])).sum(1) + k) * 43758.5453).abs() - .5

    def bend(s, x, y, z, f):
        w = torch.stack([s.N.fbm(torch.stack([x / 46., y / 46., f * 2.3 + 9. * k], 1), 2, 80 + k) for k in range(2)], 1) * 2
        return (s.lean[f] + s.fan[f][:, None] * w) * (z - s.z0[f])[:, None]

    def blk(s, p, f):
        q = p.clone(); q[:, :2] -= s.bend(p[:, 0], p[:, 1], p[:, 2], f); o, i = torch.empty(len(p) * 3, device=DEV), torch.empty(len(p), dtype=torch.int32, device=DEV)
        if len(p):
            _L.blocks(o, i, q.contiguous(), f.to(torch.int32).contiguous(), s.I, s.A, s.st, s.keep, s.kf, threads=len(p))
        return o.view(-1, 3), i

    def flow(s, p):
        f, top = s.C(p); i, j = s.Cm.i(p[:, 0], p[:, 1]); return f.clamp(max=s.nf), top, s.Cm.a[f, i, j]

    def S0(s, p, info=False):
        """the blocks alone"""
        f, top, bot = s.flow(p); z = p[:, 2]; o, i = s.blk(p, f); d = o[:, 0]; up = top - z < z - bot
        f2 = torch.where(up, f + 1, f - 1).clamp(0, s.nf); gap = torch.minimum(top - z, z - bot); own = d; d = torch.maximum(d, -gap); m = geo.nz((gap < 4.) & (f2 != f))
        if len(m):                                                                # the flow over or under it: rock goes on through a contact, or stands out as its own ledge
            e = s.blk(p[m], f2[m])[0][:, 0]; k, g = own[m], gap[m].clamp(min=0)
            d[m] = torch.where((k < 0) & (e < 0), torch.maximum(k, -(g * g + e * e).sqrt()), torch.where(k < 0, torch.maximum(k, -g), torch.minimum(k, torch.maximum(e, g))))
        # the joints gape a little on the open face, some more than others; the soft red band at a flow's top is hollowed out
        r = torch.frac(torch.sin(i.float() * 12.9898) * 43758.5453).abs(); d = d + .16 * r ** 2 * torch.exp(-(o[:, 1] / .13) ** 2) * ss(1.2, .2, d.abs())
        tf = s.tuff[f]; t = ss(tf + .4, tf, top - z) * (tf > 0) * ss(-.1, .15, s.N.fbm(p * T([.07, .07, .02]), 2, 78)); d = d + t * (1.1 + 2.2 * s.N.fbm(p * T([.16, .16, .3]), 2, 79)).clamp(0, 2.4)
        return (d, f, i, top) if info else d

    def splinter(s, a, rng):
        """pieces of about `a` metres that have broken off edges and corners"""
        lo, hi = s.lo + 1, s.hi - 1; sc = np.array([a, a, a * 1.5]); n = np.ceil((hi - lo) / sc).astype(int) + 4
        if np.prod(n) > 26e6:
            sc = sc * (np.prod(n) / 26e6) ** (1 / 3); n = np.ceil((hi - lo) / sc).astype(int) + 4
        N_ = int(np.prod(n)); site = torch.empty(N_, 3, device=DEV); off = torch.zeros(N_, dtype=torch.uint8, device=DEV); o0 = T(lo - 1.5 * sc); sc_ = T(sc); rs = np.random.default_rng(s.seed + 9)
        e = T(np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1.1], [0, 0, -1.1]]) * .8 * a)
        for q in range(0, N_, 1_500_000):
            k = torch.arange(q, min(N_, q + 1_500_000), device=DEV); c = torch.stack([k // int(n[1] * n[2]), (k // int(n[2])) % int(n[1]), k % int(n[2])], 1).float()
            c = (c + T(rs.uniform(.12, .88, (len(k), 3)))) * sc_ + o0; site[q:q + len(k)] = c; m = geo.nz((s.M(c) < .8 * a + 4) & (s.M(c) > -.8 * a - 5)); p = c[m]
            d = s.S0(p); m, p, d = [v[geo.nz((d < -.06 * a) & (d > -.75 * a))] for v in (m, p, d)]
            out = sum((s.S0(p + v) > 0).float() for v in e); r = T(rs.random(len(m)))
            off[q + m] = ((out >= 3) & (r < .55) | (out == 2) & (r < .035)).to(torch.uint8)
        s.site, s.off, s.n3, s.o3, s.s3 = site.reshape(-1).contiguous(), off.contiguous(), n, o0, sc_
        s.I3 = T(np.array([0, 0, 0, *n]), torch.int32); s.A3 = T(np.r_[np.ones(3), np.ones(3)]); s.chip = True

    def chipped(s, p):
        l = p - s.o3; q = l / s.s3; n = len(p); d, j, i = torch.empty(n, device=DEV), torch.empty(n, device=DEV), torch.empty(n, dtype=torch.int32, device=DEV)
        # the lattice of geo.py's joint kernel is a unit one: sites are handed over in lattice units with the true size as its scale
        geo._LIB.joints(d, j, i, q.contiguous(), s.sl, s.off, s.I3, s.A3s, threads=n); return d

    def S(s, p):
        d = s.S0(p); m = geo.nz(d < .6)
        if s.chip and len(m):
            if not hasattr(s, "sl"):
                s.sl = (s.site.view(-1, 3) - s.o3).reshape(-1).contiguous(); s.A3s = torch.cat([s.s3, torch.ones(3, device=DEV)])
            c = s.chipped(p[m]); d[m] = torch.maximum(d[m], -c)
        d = d + .035 * s.N.fbm(p * 1.7, 3, 90) * ss(.6, .1, d.abs())
        for x, y, z, a, b, t in s.shelves:
            c, w = np.cos(t), np.sin(t); u, v = (p[:, 0] - x) * c + (p[:, 1] - y) * w, -(p[:, 0] - x) * w + (p[:, 1] - y) * c; e = ((u / a) ** 2 + (v / b) ** 2).sqrt() + .30 * s.N.fbm(p * T([.22, .22, .0]), 3, 98) * 2
            pl = p[:, 2] - z; fill = torch.maximum(torch.maximum(pl, (e - 1. + .18 * s.N.fbm(p * .33, 2, 97)) * min(a, b) - .9 * (-pl).clamp(min=0) + .8), z - 2.2 - p[:, 2]); d = torch.minimum(d, fill); d = torch.where((e < .97) & (pl > 0) & (pl < 9), torch.minimum(pl, (1 - e) * min(a, b)).clamp(min=.01).maximum(d), d)
        return torch.maximum(d, s.zmin - p[:, 2])


# ------------------------------------------------------------------------------------------------ mesh, colour, turf
def corners(P, F, lab):
    """vertices doubled along the borders of the labels"""
    n = int(lab.max()) + 1; u, inv = np.unique(F.reshape(-1).astype("i8") * n + np.repeat(lab, 3), return_inverse=True); return u // n, inv.reshape(-1, 3).astype("i4"), u % n


NAZ = 16


def creased(P, F, lab, lim=.88):
    """corner normals that round what is nearly flat and break where the rock breaks (over 28 degrees), a vertex for every normal and label -> source vertex, faces, label, normal"""
    f = T(F, torch.long); q = T(P)[f]; fn = torch.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0], dim=1); u = fn / fn.norm(dim=1, keepdim=True).clamp(min=1e-12); nv = len(P)
    acc = torch.zeros(nv, 3, device=DEV)
    for k in range(3):
        acc.index_add_(0, f[:, k], fn)
    # two sweeps: a corner first leans to the mean of its vertex only as far as its own face agrees with it, then the faces that agree are averaged by what they lean to
    cor = f.reshape(-1); fid = torch.arange(len(f), device=DEV).repeat_interleave(3); m = acc / acc.norm(dim=1, keepdim=True).clamp(min=1e-12); side = ((m[cor] * u[fid]).sum(1) > lim)
    # faces that do not agree with the mean are grouped by the axis they face
    ax = u[fid].abs().argmax(1) * 2 + (u[fid].gather(1, u[fid].abs().argmax(1, keepdim=True))[:, 0] > 0).long() + 1; g = torch.where(side, torch.zeros_like(ax), ax); key = (cor.cpu() * 7 + g.cpu()) * 512 + torch.as_tensor(np.asarray(lab, 'i8'))[fid.cpu()]; _, inv = torch.unique(key // 512, return_inverse=True); inv = inv.to(DEV); n = torch.zeros(int(inv.max()) + 1, 3, device=DEV); n.index_add_(0, inv, fn[fid]); n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-12)
    uq, iv = torch.unique(key, return_inverse=True); iv = iv.to(DEV); src = (uq // 512 // 7).to(DEV);         # (on the processor: the graphics chip sorts numbers over 2^31 wrongly)
    nn = torch.zeros(len(uq), 3, device=DEV); nn[iv] = n[inv]
    return src, iv.view(-1, 3).to(torch.int32).contiguous(), (uq % 512).cpu().numpy(), nn


def dress(K, b, P, F, look, ground=None):
    """texture by the plane each face lies in, normals smooth inside a plane and sharp at a break, colour from the kit's rules"""
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); ar = np.linalg.norm(n, axis=1) / 2; n /= np.maximum(ar[:, None] * 2, 1e-12)
    vn = fast.vnormals(T(P), T(F, torch.int32).contiguous()); vn = skin.smooth(T(F, torch.int32), vn, 10); vn = (vn / vn.norm(dim=1, keepdim=True).clamp(min=1e-9)).cpu().numpy(); sn = vn[F].mean(1); sn /= np.maximum(np.linalg.norm(sn, axis=1, keepdims=True), 1e-9)
    way = lambda n: np.where(np.abs(n[:, 2]) > .76, NAZ + (n[:, 2] < 0), np.floor((np.arctan2(n[:, 1], n[:, 0]) / (2 * np.pi) + 1) * NAZ + .5).astype(int) % NAZ)  # noqa: E731
    lab = way(sn); az = lab / NAZ * 2 * np.pi; ln = np.where((lab >= NAZ)[:, None], np.stack([az * 0, az * 0, np.where(lab == NAZ, 1., -1.)], 1), np.stack([np.cos(az), np.sin(az), az * 0], 1)); lab = np.where((n * ln).sum(1) < .52, way(n), lab)      # the larger plane's sheet, unless this face would stretch it more than 2 : 1
    ta, tb = skin.adjacency(T(F, torch.int32), len(P)); lab = skin.settle(lab.astype("i8"), ta, tb, ar, .15, rounds=2, smooth_it=2)
    lab = np.asarray(lab.cpu() if hasattr(lab, "cpu") else lab); az = lab / NAZ * 2 * np.pi; ln = np.where((lab >= NAZ)[:, None], np.stack([az * 0, az * 0, np.where(lab == NAZ, 1., -1.)], 1), np.stack([np.cos(az), np.sin(az), az * 0], 1)); lab = np.where(np.abs((n * ln).sum(1)) < .51, way(n), lab)      # settling may have handed a face to a neighbour's sheet that stretches it
    c = T(P[F].mean(1)); f = torch.cat([K.flow(q)[0] for q in c.split(2_000_000)]).clamp(max=K.nf - 1); m = K.set[f].cpu().numpy()
    s, Fn_, lb, N = creased(P, F, lab * 16 + m, getattr(K, "crease", .72)); p = T(P)[s]; l = T(lb // 16, torch.long)
    a = l.float() / NAZ * 2 * np.pi; side = torch.stack([-p[:, 0] * torch.sin(a) + p[:, 1] * torch.cos(a) + 5.3 * a, p[:, 2] + 2.7 * a], 1); uv = torch.where((l >= NAZ)[:, None], p[:, :2], side)
    PT = T(P); d, fv, i, top = [torch.cat(v) for v in zip(*[K.S0(q, True) for q in PT.split(1_500_000)])]
    k = K.f; K.f = K.f + [K.f[-1]]; col, wet, _ = skin.paint(K, PT, T(F, torch.int32).contiguous(), dict(f=fv, u=PT[:, 0] * 0, pid=(torch.cat([K.plates(q, (9., 9., 13.), 231) for q in PT.split(1_500_000)]) * 9999).long(), top=top), look); K.f = k
    # the red band at a flow's top
    tf = K.tuff[fv]; t = ss(tf + .9, tf - .5, top - PT[:, 2] + .8 * K.N.fbm(PT * .35, 3, 94)) * (tf > 0) * ss(-.35, .25, K.N.fbm(PT * T([.045, .045, .0]), 2, 93)); r = T([.112, .066, .050]) * (1 + .5 * K.N.fbm(PT * .9, 3, 95))[:, None]; col = col + (r - col) * (t * .62)[:, None]
    if ground is not None:                                                    # moss and earth where the land comes up to it
        g = PT[:, 2] - T(ground(P[:, 0], P[:, 1])); e = ss(3.6, .2, g + 2.0 * K.N.fbm(PT * .5, 3, 96)) * .65; col = col + (T([.074, .078, .036]) - col) * e[:, None]
    b.parts.append(dict(P=p, N=N, UV=uv, F=Fn_, tint=col[s], wet=wet[s], mat=T(lb % 16, torch.long)[Fn_[:, 0].long()]))
    return ar.sum()


def tops(P, lo, n, g):
    H = np.full(n, -99., "f4"); i = ((P[:, :2] - lo[:2]) / g + .5).astype(int); ok = ((i >= 0) & (i < n)).all(1); np.maximum.at(H, (i[ok, 0], i[ok, 1]), P[ok, 2]); return H


def turf(K, b, P, rng, g=.45, thick=2.0, steep=1.15, cover=.55, ground=None, lean=.80, rough_=.8):
    """soil and turf on the ledges: it lies against the wall behind at 35 to 40 degrees, thins out to a lip, and leaves bare what is too steep or too small"""
    lo = P.min(0) - 2; n = np.ceil((P.max(0)[:2] + 2 - lo[:2]) / g).astype(int) + 1; H = tops(P, lo, n, g); no = H < -50; H = ndi.grey_closing(np.where(no, -99, H), 3)
    x, y = np.meshgrid(lo[0] + np.arange(n[0]) * g, lo[1] + np.arange(n[1]) * g, indexing="ij"); fb = lambda sc, o, k: K.N.fbm(T(np.stack([x.ravel() / sc, y.ravel() / sc, np.full(x.size, k * 1.)], 1)), o, 120 + k).cpu().numpy().reshape(x.shape) * 2  # noqa: E731
    env = H.copy(); r = lean
    for _ in range(int(5.0 / g)):                                               # the slope of loose ground that leans on what stands higher
        for ax in (0, 1):
            for d in (1, -1):
                env = np.maximum(env, np.roll(env, d, ax) - r * g)
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            env = np.maximum(env, np.roll(env, (dx, dy), (0, 1)) - r * g * 1.41)
    floor = G(ndi.grey_opening(H, 5), 1.0); lim = floor + np.clip(thick * (.55 + .7 * fb(9., 3, 1)), 0, None)
    F = np.minimum(env, lim); F = np.maximum(G(F, 1.1), np.minimum(H + .02, F)); rough = H - floor
    s = np.hypot(*np.gradient(G(F, 1.2), g)); w = cover + .38 * fb(14., 3, 2) + .22 * fb(3., 2, 3)
    on = (F > H - .05) & (rough < rough_) & (s < steep) & (w > .28) & (H > -50) & (H > (P[:, 2].min() + 3.5 if ground is None else -50));                  # none on the flat foot of a piece: it would be a sheet in the air where the land falls away
    on = ndi.binary_opening(on, iterations=1); lb, k = ndi.label(on); ar = np.bincount(lb.ravel()) * g * g; on &= ar[lb] > 5.; on = ndi.binary_dilation(on) & (H > -50)
    e = ndi.distance_transform_edt(on) * g; F = F + (.10 + .14 * np.clip(fb(1.6, 2, 4) + .4, 0, 1.4)) * np.clip(e / .8, 0, 1) - .30 * np.clip(1 - e / .7, 0, 1); cap = np.where(on, 1e3, H)
    for _ in range(int(5.0 / g)):                                               # towards its edge the soil runs out onto the rock: no sheet that stands in the air
        for ax in (0, 1):
            for d in (1, -1):
                cap = np.minimum(cap, np.roll(cap, d, ax) + 1.0 * g)
    F = np.maximum(np.minimum(F, cap), H + .04); near_ = ndi.maximum_filter(np.where(on, F, -99.), 3); F = np.where(on, F, np.maximum(H - .35, near_ - .40))      # and past the edge only a short skirt, not a tooth down the face
    if ground is not None:
        on &= F > ground(x, y) - .3
    q = on[:-1, :-1] | on[1:, :-1] | on[:-1, 1:] | on[1:, 1:]; q &= (H[:-1, :-1] > -50) & (H[1:, :-1] > -50) & (H[:-1, 1:] > -50) & (H[1:, 1:] > -50); hh = np.stack([F[:-1, :-1], F[1:, :-1], F[:-1, 1:], F[1:, 1:]]); q &= np.ptp(hh, axis=0) < 1.7
    gap = np.where(on, 0, F - H); q &= np.maximum.reduce([gap[:-1, :-1], gap[1:, :-1], gap[:-1, 1:], gap[1:, 1:]]) < .45                                   # the rim ends on the rock: a skirt over a drop shows its black underside from below
    i, j = np.nonzero(q)
    if not len(i):
        return []
    id_ = lambda a, c: a * n[1] + c  # noqa: E731
    Q = np.concatenate([np.stack([id_(i, j), id_(i + 1, j), id_(i + 1, j + 1)], 1), np.stack([id_(i, j), id_(i + 1, j + 1), id_(i, j + 1)], 1)]); u, inv = np.unique(Q, return_inverse=True); V_ = np.stack([x.ravel()[u], y.ravel()[u], F.ravel()[u]], 1).astype("f4"); Fc = inv.reshape(-1, 3).astype("i4")
    E = np.sort(np.concatenate([Fc[:, [0, 1]], Fc[:, [1, 2]], Fc[:, [2, 0]]]), axis=1); E, ct = np.unique(E, axis=0, return_counts=True); E = E[ct == 1]                # the outline without the steps of the grid
    for _ in range(5):
        S_, n_ = np.zeros_like(V_), np.zeros(len(V_), "f4"); np.add.at(S_, E[:, 0], V_[E[:, 1]]); np.add.at(S_, E[:, 1], V_[E[:, 0]]); np.add.at(n_, E.ravel(), 1); m_ = n_ > 0; V_[m_] += .55 * (S_[m_] / n_[m_, None] - V_[m_])
    if len(E):
        v = V_[m_]; h_ = ndi.map_coordinates(np.where(H > -50, H, v[:, 2].min()), [(v[:, 0] - lo[0]) / g, (v[:, 1] - lo[1]) / g], order=1, mode="nearest"); V_[m_, 2] = np.maximum(np.minimum(v[:, 2], h_ + .12), v[:, 2] - .8)      # and is pressed onto it
    p, f = T(V_), T(Fc, torch.int32).contiguous(); nn = fast.vnormals(p, f); nn = nn + T([0., 0., 1.3]); nn = nn / nn.norm(dim=1, keepdim=True)                       # leaning up: grass blades do, and the land's own material, which lies on this slot, reads its slope from here
    c = T([.082, .092, .030]) * (1 + .5 * K.N.fbm(p * .5, 4, 130) * 2)[:, None]; c = c + (T([.16, .13, .05]) - c) * (ss(.0, .6, K.N.fbm(p * .12, 3, 131) * 2) * .45)[:, None]
    b.parts.append(dict(P=p, N=nn, UV=p[:, :2].clone(), F=f, tint=c, wet=torch.zeros(len(p), device=DEV), mat=torch.full((len(f),), make.NAMES.index("Turf"), device=DEV)))
    # tufts for the importer's plants, as on the other pieces
    N_ = nn.cpu().numpy(); ok = np.nonzero(on.ravel()[u] & (e.ravel()[u] > .5))[0]; pick = rng.choice(ok, min(len(ok), int(len(ok) * g * g * .5)), replace=False) if len(ok) else []
    kinds = ["PL_fescue_clump_a", "PL_fescue_clump_b", "PL_fescue_clump_c", "PL_tussock_dry_a"]
    return [(kinds[rng.integers(4)], *(round(float(v), 2) for v in V_[k_]), int(rng.integers(360)), round(float(rng.uniform(.5, 1.05)), 2), *(round(float(v), 2) for v in N_[k_])) for k_ in pick]


def crumbs(P, F, least=400):
    """without the bits that the cut at the ground has left alone"""
    from scipy.sparse import coo_matrix, csgraph
    n, lb = csgraph.connected_components(coo_matrix((np.ones(len(F) * 2, "i1"), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), (len(P), len(P))), directed=False); c = np.bincount(lb[F[:, 0]], minlength=n); return F[c[lb[F[:, 0]]] >= least]


def build(b, K, h, tris, look, cover=.55, thick=2.0, steep=1.15, ground=None, bury=5., sod=True, **sodk):
    t = time.time(); P, Q = X.contour(K.S, K.lo, K.hi, h, log=print); F = X.tris(P, Q); P, F, nc = X.biggest(P, F, 1); n0 = len(F)
    dense = P

    def hidden(P, F):                                                         # what lies under the ground, and the flat floor of the grid
        o = np.zeros(len(P), bool) if ground is None else P[:, 2] < ground(P[:, 0], P[:, 1]) - bury; return o[F].all(1) | (P[F][:, :, 2] < K.zmin + 2 * h).all(1)
    want = tris / max(1 - hidden(P, F).mean(), .2)                              # simplified while it is still closed: at an open edge the simplifier draws threads across the rock
    if len(F) > want:
        for g in (1, 2, 4, 6, 7):
            if len(F) > 1.04 * want:
                P, F = fs.simplify(P, F, target_reduction=1 - want / len(F), agg=g); P, F = np.asarray(P, "f4"), np.asarray(F, "i4")
        a = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1); F = F[a > 1e-8]; P, F, _ = X.biggest(P, F, 1)
    F = F[~hidden(P, F)]; F = crumbs(P, F, 60); u, inv = np.unique(F, return_inverse=True); P, F = P[u], inv.reshape(-1, 3).astype("i4"); e_ = np.linalg.norm(P[F[:, 1]] - P[F[:, 0]], axis=1); print(f"  longest edge {e_.max():.1f} m", flush=True)
    if (np.cross(P[F[:, 0]].astype("f8"), P[F[:, 1]]) * P[F[:, 2]]).sum() < 0:
        F = F[:, ::-1].copy()
    ar = dress(K, b, P, F, look, ground); print(f"  {b.name}: rock {n0 / 1e6:.2f} M -> {len(F) / 1e6:.2f} M triangles, {ar:.0f} m2, {nc - 1} loose bits dropped, {time.time() - t:.0f} s", flush=True)
    if sod:
        b.plants += turf(K, b, dense, b.rng, cover=cover, thick=thick, steep=steep, ground=ground, **sodk)
    lo_ = P.min(0); hi_ = P.max(0); print("  from", lo_.round(1), "to", hi_.round(1), flush=True)


def look(b, cams, ground, lens=1., sun=(-.55, -.6, .62), over=False, res=(1000, 700)):
    """quick pictures with the land round it (eye and aim in the piece's own metres)"""
    import view
    M_ = b.merged(); g = np.arange(-160, 161) * 5.5; x, y = np.meshgrid(g, g, indexing="ij"); z = ground(x, y) if ground else x * 0; n = len(g); i = (np.arange(n - 1)[:, None] * n + np.arange(n - 1)).ravel(); F = np.concatenate([np.stack([i, i + n, i + n + 1], 1), np.stack([i, i + n + 1, i + 1], 1)])
    P = T(np.stack([x, y, np.maximum(z, 0)], -1).reshape(-1, 3)); N = fast.vnormals(P, T(F, torch.int32).contiguous()); s = N[:, 2:3]; c = T([.075, .088, .028]) + (T([.10, .098, .09]) - T([.075, .088, .028])) * ss(.80, .66, s); c = torch.where(P[:, 2:3] < .05, T([.02, .03, .034]), c); k = len(M_["P"])
    M_.update(P=torch.cat([M_["P"], P]), N=torch.cat([M_["N"], N]), UV=torch.cat([M_["UV"], P[:, :2]]), tint=torch.cat([M_["tint"], c]), wet=torch.cat([M_["wet"], P[:, 0] * 0]), F=torch.cat([M_["F"], T(F + k, torch.int32)]).contiguous(), mat=torch.cat([M_["mat"], torch.full((len(F),), make.NAMES.index("Pool"), device=DEV)]))
    for i, (e, t, l) in enumerate(cams):
        kw = dict(sunc=(0, 0, 0), skyc=(1.7, 1.8, 1.95)) if over else dict(sun=sun)
        fast.render(M_["P"], M_["F"], M_["N"], view.shade(M_, int(os.environ.get("CLIFFS_TEX", "2048"))), e, t, lens=l * lens, res=res, ss=2, exposure=float(os.environ.get('CLIFFS_EXP', '1.35')), **kw).save(os.path.join(make.LOOKDIR, f"L_{b.name}_{i}{'o' if over else ''}.jpg"), quality=88)


def main():
    import forms
    a = sys.argv[1:]

    def opt(k, d):
        if k in a:
            i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
        return d
    h, tris = opt("--h", None), opt("--tris", None)
    for n in [q for q in a if not q.startswith("--")] or list(forms.FORMS):
        t = time.time(); b = make.Build(n, zlib.crc32(n.encode()) % 100000); cams = forms.FORMS[n](b, float(h) if h else None, int(float(tris)) if tris else None)
        if "--dry" not in a:
            b.write()
        if "--look" in a:
            look(b, cams, getattr(b, 'ground', None))
            if '--over' in a:
                look(b, cams[:2], getattr(b, 'ground', None), over=True)
        print(f"{n} done in {time.time() - t:.0f} s", flush=True); torch.mps.empty_cache()


if __name__ == "__main__":
    main()

"""The skin of the land as jointed lava: fifth method. Every flow is parted into beds of 1 to 8 m, every bed is cut by upright joints into blocks, as cooling lava is (one pattern of joints for a whole flow, two
directions, no right angles), and a block is either still there or has fallen: it stands if the land at its middle is higher than its own middle. So faces are flat, upright and as wide as the joints
are apart, ledges lie on the partings, and what is missing is missing by whole blocks. What is left of a block has lost corners, its top is broken off or tilted, its face stands a little in or out, some
joints gape. Nothing small is modelled: that is the normal map's work.
Same interface as crag.Crag, so massif.dress() paints it. Turf is part of the same body (S2), not a sheet laid on it. Metres, z up."""
import numpy as np
import torch

import crag
import massif as M
import rock as R
from geo import DEV, ss
from strata import T

_K = torch.mps.compile_shader("""
#include <metal_stdlib>
using namespace metal;
inline uint hs(int3 c, int s) { uint h = uint(c.x) * 73856093u ^ uint(c.y) * 19349663u ^ uint(c.z) * 83492791u ^ uint(s) * 2654435761u; h ^= h >> 15; h *= 2246822519u; h ^= h >> 13; h *= 3266489917u; h ^= h >> 16; return h; }
inline float h1(int3 c, int s) { return float(hs(c, s) & 0xFFFFFF) / 16777216.f; }
struct G { int nx, ny, K, lx, ly, pad; float x0, y0, st, ls; };
inline float bil(device const float* a, int nx, int ny, float u, float v) { u = clamp(u, 0.f, nx - 1.001f); v = clamp(v, 0.f, ny - 1.001f); int i = int(u), j = int(v); u -= i; v -= j; return mix(mix(a[i * ny + j], a[i * ny + j + 1], v), mix(a[(i + 1) * ny + j], a[(i + 1) * ny + j + 1], v), u); }
inline float lay(device const float* L, thread const G& g, int k, float2 p) { return bil(L + k * g.lx * g.ly, g.lx, g.ly, (p.x - g.x0) / g.ls, (p.y - g.y0) / g.ls); }
inline float land(device const float* H, thread const G& g, float2 p) { return bil(H, g.nx, g.ny, (p.x - g.x0) / g.st, (p.y - g.y0) / g.st); }
// B: 14 numbers a bed: a, b (size of a block along and across), cos, sin, lean x, y, height the lean starts from, seed, jitter, chop, groove, loss, how straight the joints along it run (1: not), how much a face stands in or out
struct Cell { float2 s, q; int2 id; bool on, up; float bot, top; };
inline float2 toq(device const float* b, float2 p) { return float2((p.x * b[2] + p.y * b[3]) / b[0], (-p.x * b[3] + p.y * b[2]) / b[1]); }
inline float2 top_(device const float* b, float2 q) { float2 r = float2(q.x * b[0], q.y * b[1]); return float2(r.x * b[2] - r.y * b[3], r.x * b[3] + r.y * b[2]); }
// one bed looked at from p: fills the cells round it
inline float bed(int k, float3 p, device const float* H, device const float* L, device const float* B, thread const G& g, bool own, thread bool& here) {
    device const float* b = B + k * 14; int seed = int(b[7]); float2 sh = float2(b[4], b[5]) * (p.z - b[6]); float2 q = toq(b, p.xy - sh); int2 c = int2(floor(q)); Cell C[25]; float best = 1e9; int me = 0;
    for (int i = 0; i < 25; i++) { int2 id = c + int2(i % 5 - 2, i / 5 - 2); int3 h = int3(id, 0); float2 s = float2(id) + .5f + b[8] * float2(1.f, b[12]) * (float2(h1(h, seed), h1(h, seed + 1)) - .5f); if (id.y & 1) s.x += .37f; C[i].id = id; C[i].q = s; float2 v = q - s; float d = dot(v, v); if (d < best) { best = d; me = i; } }
    for (int i = 0; i < 25; i++) { float2 sb = top_(b, C[i].q); int3 h = int3(C[i].id, k); C[i].s = sb; float zb = lay(L, g, k, sb), zt = lay(L, g, k + 1, sb), t = land(H, g, sb); C[i].bot = zb; C[i].top = zt; C[i].on = t > mix(zb, zt, .5f + b[11] * (h1(h, 3) - .5f));
        float zu = lay(L, g, min(k + 2, g.K), sb); C[i].up = t > mix(zt, zu, .5f + b[11] * (h1(int3(C[i].id, k + 1), 3) - .5f)); }
    here = C[me].on; float A2 = 1 / (b[0] * b[0]), B2 = 1 / (b[1] * b[1]); float out = 1e9;
    if (own && here) {                                                       // inside a block that stands: how far to the next gap
        float din = 50, near = 1e9; float gr = 0; bool bare = !C[me].up; float ins = b[13] * h1(int3(C[me].id >> 1, k), 11);
        for (int i = 0; i < 25; i++) if (i != me) { float2 v = C[i].q - C[me].q; float d = (.5f * (dot(C[i].q, C[i].q) - dot(C[me].q, C[me].q)) - dot(q, v)) / sqrt(v.x * v.x * A2 + v.y * v.y * B2); if (!C[i].on) { din = min(din, d - ins); bare = true; } else if (d < near) { near = d; int2 u = C[i].id + C[me].id; gr = h1(int3(u, k), 21); } }
        float top = lay(L, g, k + 1, p.xy), bot = lay(L, g, k, p.xy); float3 m = float3(p.xy - sh - C[me].s, p.z - .5f * (bot + top)); float hh = .5f * (top - bot);
        float d = -din; int3 h = int3(C[me].id, k);
        if (!C[me].up) { float r = h1(h, 31); float2 t = (float2(h1(h, 32), h1(h, 33)) - .5f) * .34f; d = max(d, p.z - (top - .62f * r * r * r * 2 * hh) - dot(t, m.xy)); }
        if (bare) for (int j = 0; j < 4; j++) { float an = 6.2832f * h1(h, 40 + j), up = C[me].up ? .5f * (h1(h, 50 + j) - .4f) : .1f + 1.1f * h1(h, 50 + j); float3 n = normalize(float3(cos(an), sin(an), up)); float r = h1(h, 60 + j) * (C[me].up ? .62f : 1.f); float size = .5f * min(b[0], b[1]); float o = length(n.xy) * size * 1.12f + abs(n.z) * hh - b[9] * r * r * 2.f * min(size, 1.3f * hh); d = max(d, dot(m, n) - o); }
        float w = .08f + .22f * gr * gr; if (gr > .55f) d = max(d, min(d + b[10] * gr * smoothstep(w, 0.f, near), d + .6f));
        float gz = h1(int3(C[me].id / 2, k), 71); if (gz > .62f) d += b[10] * gz * .7f * smoothstep(.16f, 0.f, min(p.z - bot, top - p.z));
        return d;
    }
    for (int i = 0; i < 25; i++) { int2 di = C[i].id - c; if (!C[i].on || abs(di.x) > 1 || abs(di.y) > 1) continue;                // outside: the nearest block that stands
        float d = -1e9, ins = b[13] * h1(int3(C[i].id >> 1, k), 11); for (int j = 0; j < 25; j++) if (j != i) { float2 v = C[j].q - C[i].q; float e = (dot(q, v) - .5f * (dot(C[j].q, C[j].q) - dot(C[i].q, C[i].q))) / sqrt(v.x * v.x * A2 + v.y * v.y * B2); if (!C[j].on) e += ins; d = max(d, e); if (d > out) break; }
        if (d > out) continue; float top = lay(L, g, k + 1, p.xy), bot = lay(L, g, k, p.xy); float3 m = float3(p.xy - sh - C[i].s, p.z - .5f * (bot + top)); float hh = .5f * (top - bot); int3 h = int3(C[i].id, k); d = max(d, bot - p.z);
        if (!C[i].up) { float r = h1(h, 31); float2 t = (float2(h1(h, 32), h1(h, 33)) - .5f) * .34f; d = max(d, p.z - (top - .62f * r * r * r * 2 * hh) - dot(t, m.xy)); } else d = max(d, p.z - top);
        for (int j = 0; j < 4; j++) { float an = 6.2832f * h1(h, 40 + j), up = C[i].up ? .5f * (h1(h, 50 + j) - .4f) : .1f + 1.1f * h1(h, 50 + j); float3 n = normalize(float3(cos(an), sin(an), up)); float r = h1(h, 60 + j) * (C[i].up ? .62f : 1.f); float size = .5f * min(b[0], b[1]); float o = length(n.xy) * size * 1.12f + abs(n.z) * hh - b[9] * r * r * 2.f * min(size, 1.3f * hh); d = max(d, dot(m, n) - o); }
        out = min(out, d); }
    return max(out, .002f);
}
kernel void blocks(device float* o [[buffer(0)]], device const float* P [[buffer(1)]], device const float* H [[buffer(2)]], device const float* L [[buffer(3)]], device const float* B [[buffer(4)]], constant int* gi [[buffer(5)]], constant float* gf [[buffer(6)]], uint t [[thread_position_in_grid]]) {
    G g; g.nx = gi[0]; g.ny = gi[1]; g.K = gi[2]; g.lx = gi[3]; g.ly = gi[4]; g.x0 = gf[0]; g.y0 = gf[1]; g.st = gf[2]; g.ls = gf[3]; float3 p = float3(P[t * 3], P[t * 3 + 1], P[t * 3 + 2]); float lim = gf[4];
    float hi = -1e9, lo = 1e9; for (int i = 0; i < 9; i++) { float q = land(H, g, p.xy + lim * float2(i % 3 - 1, i / 3 - 1)); hi = max(hi, q); lo = min(lo, q); }
    if (p.z > hi + lim) { o[t] = p.z - hi - lim * .5f; return; } if (p.z < lo - 2 * lim) { o[t] = p.z - lo + lim; return; }
    int a = 0, b = g.K; while (b - a > 1) { int m = (a + b) / 2; if (lay(L, g, m, p.xy) <= p.z) a = m; else b = m; }
    bool here = false, x; float d = bed(a, p, H, L, B, g, true, here);
    if (!here || d > 0) { float e = 1e9; if (a > 0) e = min(e, bed(a - 1, p, H, L, B, g, false, x)); if (a < g.K - 1) e = min(e, bed(a + 1, p, H, L, B, g, false, x)); d = min(d, max(e, .002f)); if (here) d = max(d, .001f); }
    o[t] = d;
}
""")

KIND = {  # a bed's thickness, a block's length, its width as a share of that, jitter, how straight the long joints are (1: not), lean, how much the corners have lost, how deep joints gape, how uneven the face is
    "massive": dict(t=(3.5, 8.0), a=(4.2, 7.5), b=(.40, .65), jit=.90, along=.45, lean=.10, chop=.30, groove=.26, inset=.16), "blocky": dict(t=(1.2, 2.6), a=(1.6, 3.2), b=(.6, .9), jit=.90, along=.75, lean=.14, chop=.44, groove=.22, inset=.22),
    "slabs": dict(t=(.7, 1.8), a=(2.8, 5.5), b=(.4, .7), jit=.90, along=.6, lean=.08, chop=.34, groove=.16, inset=.20), "columns": dict(t=(5., 10.), a=(1.3, 2.1), b=(.85, 1.), jit=.62, along=1., lean=.07, chop=.20, groove=.30, inset=.10)}


class Beds(crag.Crag):
    """land: height of the skin's form over the plan; E: top of every flow over the plan (bottom up), both on a grid of `st` metres from `lo`; flows as in crag.Crag; size: everything larger by this; roof: nothing stands higher"""
    def __init__(s, land, E, lo, st, flows, ids, seed, z0, size=1., noise=1., loss=.24, roof=None, floor=None):
        n = np.array(land.shape); far = (np.array([lo[0], lo[1], z0]), np.full((2, 2, 2), 1., "f4")); super().__init__((far[1], far[0], 1.), flows, seed, zmin=z0 - 50, scale=.6, col=.85)
        s.C = s.Cm = None; full = np.concatenate([np.full((1, *E.shape[1:]), z0 - 40, "f4"), E.astype("f4")]); ls = 2; sub = lambda a: a[::ls, ::ls]; L, B = [sub(full[0])], []; rng0 = np.random.default_rng(seed)  # noqa: E731
        gx, gy = np.meshgrid(lo[0] + np.arange(n[0])[::ls] * st, lo[1] + np.arange(n[1])[::ls] * st, indexing="ij"); pq = lambda w, o, k: s.N.fbm(T(np.stack([gx.ravel() / w, gy.ravel() / w, np.full(gx.size, k * 3.7)], 1)), o, 700 + k % 61).cpu().numpy().reshape(gx.shape) * 2; s.bedof = []  # noqa: E731
        for f, (top, kind, *_) in enumerate(flows):
            r = np.random.default_rng(77000 + ids[f]); k = KIND[kind]; a, b = sub(full[f]), sub(full[f + 1]); h = float(np.median(b - a)); h = h if f else 30.; t = r.uniform(*k["t"]) * size; m = max(1, int(round(h / t))); cut = np.cumsum(r.uniform(.45, 1.55, m)); cut = cut / cut[-1]; th = r.uniform(0, np.pi); ln = r.uniform(0, 2 * np.pi), r.uniform(.2, 1.) * k["lean"]; base = r.integers(1, 9999); al = r.uniform(*k["a"]) * size; be = al * r.uniform(*k["b"])
            for j in range(m):
                L.append(a + (b - a) * cut[j] + (.16 * min(h / m, 5.) * pq(13., 2, ids[f] * 9 + j) if j < m - 1 else 0)); q = 1.
                B.append([al * q, be * q, np.cos(th), np.sin(th), np.cos(ln[0]) * ln[1], np.sin(ln[0]) * ln[1], float(np.median(a)), base, k["jit"], k["chop"], k["groove"] * size ** .5, loss, k["along"], k["inset"] * size]); s.bedof.append(f)
        for i in range(1, len(L)):
            L[i] = np.maximum(L[i], L[i - 1] + .45)
        L.append(L[-1] + 400.); B.append(B[-1]); s.bedof.append(len(flows) - 1); s.L, s.B = T(np.stack(L)).contiguous().reshape(-1), T(np.array(B, "f4")).contiguous().reshape(-1); s.H = T(land.astype("f4")).contiguous().reshape(-1); s.nl = len(L) - 1
        s.gi, s.gf = T(np.array([*n, s.nl, *L[0].shape, 0]), torch.int32), T(np.array([*lo, st, st * ls, 9. * size], "f4")); s.amp, s.size, s.lo2, s.st = noise, size, np.array(lo), st; s.E = M.Map(full, lo, st); s.roof = M.Map(roof, lo, st) if roof is not None else None; s.floor = M.Map(floor, lo, st) if floor is not None else None; s.sod = None; s.nfl = len(flows)
        for q, (_, kind, *_), i in zip(s.f, flows, ids):                         # the scans by what the flow is: crossed by cracks where it is blocky, drawn upright where it is jointed
            q["set"] = {"columns": "Jointed", "slabs": "Ledge", "blocky": "Block"}.get(kind) or ("Jointed", "Block", "Jointed", "Ledge")[i * 7 % 4]
        s.set = T(np.array([R.ORDER.index(q["set"]) for q in s.f]), torch.long)

    def flow(s, p):
        i, j = s.E.i(p[:, 0], p[:, 1]); f = torch.zeros(len(p), dtype=torch.long, device=DEV)
        for k in range(1, s.nfl):
            f = torch.where(p[:, 2] > s.E.a[k, i, j], torch.full_like(f, k), f)
        return f, s.E.a[f + 1, i, j], s.E.a[f, i, j]

    def raw(s, p):
        o = torch.empty(len(p), device=DEV)
        if len(p):
            w = torch.stack([s.N.fbm(p * T([.16, .16, .05]) + 5. * i, 2, 300 + i) for i in range(2)], 1) * .55 * s.size; v = crag._run("cells", torch.cat([(p[:, :1] * .8 + p[:, 1:2] * .6 + w[:, :1]) / (6.5 * s.size), (p[:, 1:2] * .8 - p[:, :1] * .6 + w[:, 1:]) / (4. * s.size), 0 * p[:, :1] + .5], 1), 431, .9, 0.)[:, 2:3]
            q = torch.cat([p[:, :2] + w, p[:, 2:3] + .5 * w[:, :1] + (v - .5) * 2.4 * s.size], 1).contiguous(); _K.blocks(o, q, s.H, s.L, s.B, s.gi, s.gf, threads=len(p))
        return o

    def S0(s, p, info=False):
        o = s.raw(p); m = torch.nonzero((o > 0) & (o < 5.))[:, 0]
        for up in (1.7, 3.4, 5.1):                                               # nothing stands on air: what has rock close over it is rock too, half a metre further in
            o[m] = torch.minimum(o[m], s.raw(p[m] + T([0., 0., up * s.size])).clamp(min=-1.) + .45 * s.size)
        m = torch.nonzero(o.abs() < 1.4)[:, 0]
        if len(m) and s.amp:
            # the block's own cracks: pieces of 1 to 2 m that stand a hand in or out of its face, some of them parted by an open joint; then the grain of half a metre
            k = s.size ** .5; q = p[m]; w = q + .16 * torch.stack([s.N.fbm(q * .6 + 5. * i, 1, 360 + i) for i in range(3)], 1) * 2; more = ss(-.45, .25, s.N.fbm(q / 9., 2, 92) * 2); c = (1.55 * k, 1.05 * k, 2.3 * k); t = .7 + .5 * s.N.fbm(q / 40., 1, 93)
            u = crag._run("cells", torch.stack([(w[:, 0] * torch.cos(t) + w[:, 1] * torch.sin(t)) / c[0], (w[:, 1] * torch.cos(t) - w[:, 0] * torch.sin(t)) / c[1], w[:, 2] / c[2]], 1), 977, .85, .35); v = crag._run("cells", w / T([.6 * k, .6 * k, .5 * k]), 978, .95, .8)
            o[m] = o[m] + s.amp * ((.04 + .15 * more) * k * (u[:, 0] + .25) + .24 * k * ss(.10, .0, u[:, 1]) * (u[:, 2] < .25 + .35 * more) + .07 * k * (v[:, 0] + .1) * more + .05 * s.N.fbm(q * 2.3, 2, 91) * 2)
        if s.roof is not None:
            i, j = s.roof.i(p[:, 0], p[:, 1]); o = torch.maximum(o, p[:, 2] - s.roof.a[i, j])
        if s.floor is not None:
            i, j = s.floor.i(p[:, 0], p[:, 1]); o = torch.maximum(o, s.floor.a[i, j] - p[:, 2])
        if info:
            f, top, _ = s.flow(p); return o, f, f, top
        return o

    def turfed(s, p):
        """< 0 in the sod: a pad that lies on the ledges, at least a hand thick at its rim, and hangs over the lip in a torn edge"""
        F, e, B, lo, st = s.sod; h = lambda a: a((p[:, :2] - T(lo)) / st); z = h(F); r = h(e) + .32 * s.N.fbm(p * T([1.1, 1.1, .8]), 3, 95) * 2  # noqa: E731
        up = (p[:, 2] - z - .10 * s.N.fbm(p * T([1.4, 1.4, 0.]), 3, 96) * 2) * .8; rim = -r * .9 - .12; dn = h(B) - .20 * (s.N.fbm(p * T([1.7, 1.7, 0.]), 3, 97) * 2).clamp(min=-.6) - p[:, 2]; return torch.maximum(torch.maximum(up, rim), dn)


class Flat:
    """a plan map read between its points"""
    def __init__(s, a):
        s.a, s.n = T(a.astype("f4")), a.shape

    def __call__(s, q):
        u, v = q[:, 0].clamp(0, s.n[0] - 1.001), q[:, 1].clamp(0, s.n[1] - 1.001); i, j = u.long(), v.long(); u, v = u - i, v - j; a = s.a; return (a[i, j] * (1 - v) + a[i, j + 1] * v) * (1 - u) + (a[i + 1, j] * (1 - v) + a[i + 1, j + 1] * v) * u

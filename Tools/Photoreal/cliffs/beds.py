"""The skin of the land as jointed lava: fifth method. Every flow is parted into beds of 1 to 8 m, every bed is cut by upright joints into blocks, as cooling lava is (every bed with its own spacing of .6 to 3 m and its own lean of 5 to 15 degrees; many joints never opened, so blocks are .6 to 9 m wide), and a block is either still there or has
fallen, or is broken off at the height the land has at its middle: nothing stands free like a pillar or a tooth. Between the thick beds lie rubbly crusts that have weathered back. What is left of a block has lost corners, its top is broken off or tilted, its face stands a little in or out, some
joints gape. Nothing small is modelled: that is the normal map's work.
Same interface as crag.Crag, so massif.dress() paints it. Turf is part of the same body (S2), not a sheet laid on it. Metres, z up."""
import numpy as np
import torch

import crag
import massif as M
import rock as R
from geo import DEV, ss
from strata import T

_SRC = """
#include <metal_stdlib>
using namespace metal;
inline uint hs(int3 c, int s) { uint h = uint(c.x) * 73856093u ^ uint(c.y) * 19349663u ^ uint(c.z) * 83492791u ^ uint(s) * 2654435761u; h ^= h >> 15; h *= 2246822519u; h ^= h >> 13; h *= 3266489917u; h ^= h >> 16; return h; }
inline float h1(int3 c, int s) { return float(hs(c, s) & 0xFFFFFF) / 16777216.f; }
struct G { int nx, ny, K, lx, ly, pad; float x0, y0, st, ls; };
inline float bil(device const float* a, int nx, int ny, float u, float v) { u = clamp(u, 0.f, nx - 1.001f); v = clamp(v, 0.f, ny - 1.001f); int i = int(u), j = int(v); u -= i; v -= j; return mix(mix(a[i * ny + j], a[i * ny + j + 1], v), mix(a[(i + 1) * ny + j], a[(i + 1) * ny + j + 1], v), u); }
inline float lay(device const float* L, thread const G& g, int k, float2 p) { return bil(L + k * g.lx * g.ly, g.lx, g.ly, (p.x - g.x0) / g.ls, (p.y - g.y0) / g.ls); }
inline float land(device const float* H, thread const G& g, float2 p) { return bil(H, g.nx, g.ny, (p.x - g.x0) / g.st, (p.y - g.y0) / g.st); }
// B: 16 numbers a bed: a, b (size of a block along and across), cos, sin, lean x, y, -, seed, jitter, chop, groove, loss, how straight the joints along it run (1: not), how much a face stands in or out, share of joints that never opened (3 x 2 blocks are one), how far it has weathered back
struct Cell { float2 s, q, tl, hf; int3 h; bool on, up, act, big; float top, hh, mid, e; };
inline float2 toq(device const float* b, float2 p) { return float2((p.x * b[2] + p.y * b[3]) / b[0], (-p.x * b[3] + p.y * b[2]) / b[1]); }
inline float2 top_(device const float* b, float2 q) { float2 r = float2(q.x * b[0], q.y * b[1]); return float2(r.x * b[2] - r.y * b[3], r.x * b[3] + r.y * b[2]); }
// the corners a block has lost: planes across it
inline float chop(device const float* b, thread const Cell& c, float3 p, float2 sh) {
    float d = -1e9; float3 m = float3(p.xy - sh - c.s, p.z - c.mid); float keep = c.up ? .5f : 1.f;
    for (int j = 0; j < 4; j++) { float an = 6.2832f * h1(c.h, 40 + j), up = c.up ? .5f * (h1(c.h, 50 + j) - .4f) : .15f + 1.3f * h1(c.h, 50 + j); float3 n = normalize(float3(cos(an), sin(an), up)); float u = n.x * b[2] + n.y * b[3], v = -n.x * b[3] + n.y * b[2], sz = length(float2(u * c.hf.x, v * c.hf.y)); float r = h1(c.h, 60 + j) * keep;
        d = max(d, dot(m, n) - (sz * 1.10f + abs(n.z) * c.hh - b[9] * r * r * 2.f * min(min(c.hf.x, c.hf.y), 1.3f * c.hh))); }
    return d;
}
// one bed looked at from p. Each block breaks off at the height the land has at its middle, so nothing stands up out of a slope by more than a block's own step; < 0 inside
inline float bed(int k, float3 p, device const float* H, device const float* L, device const float* B, thread const G& g, bool own) {
    device const float* b = B + k * 16; int seed = int(b[7]); float bot = lay(L, g, k, p.xy), top = lay(L, g, k + 1, p.xy); float2 sh = float2(b[4], b[5]) * (clamp(p.z, bot - 1, top + 1) - .5f * (bot + top)); float2 q = toq(b, p.xy - sh); int2 c = int2(floor(q)); Cell C[25]; float best = 1e9; int me = 0;
    for (int i = 0; i < 25; i++) { int2 id = c + int2(i % 5 - 2, i / 5 - 2); int3 h = int3(id, 0); float2 s = float2(id) + .5f + b[8] * float2(1.f, b[12]) * (float2(h1(h, seed), h1(h, seed + 1)) - .5f); if (id.y & 1) s.x += .37f; C[i].q = s; float2 v = q - s; float d = dot(v, v); if (d < best) { best = d; me = i; }
        int r = id.y >> 1, off = int(h1(int3(r, 7, 0), seed + 5) * 3.f), gx = int(floor((id.x + off) / 3.f)); bool big = h1(int3(gx, r, 5), seed + 6) < b[14] && h1(int3(id, 9), seed + 7) > .16f;
        C[i].big = big; C[i].h = big ? int3(gx, r, k + 500) : int3(id, k); C[i].s = top_(b, big ? float2(gx * 3 + 1.68f - off, r * 2 + 1.f) : s); C[i].hf = big ? float2(1.45f * b[0], .95f * b[1]) : float2(.52f * b[0], .52f * b[1]); }
    for (int i = 0; i < 25; i++) { bool same = false; for (int j = 0; j < i; j++) if (C[i].big && all(C[i].h == C[j].h)) { Cell t = C[j]; C[i].on = t.on; C[i].up = t.up; C[i].top = t.top; C[i].tl = t.tl; C[i].hh = t.hh; C[i].mid = t.mid; same = true; break; }
        if (!same) { float2 sb = C[i].s; int3 h = C[i].h; float zb = lay(L, g, k, sb), zt = lay(L, g, k + 1, sb), zu = lay(L, g, min(k + 2, g.K), sb), th = zt - zb, t = land(H, g, sb) - b[15];
            C[i].on = t > zb + th * (.22f + b[11] * (h1(h, 3) - .5f)); C[i].up = t > zt + .3f * min(zu - zt, 3.f); float r = h1(h, 31); C[i].top = C[i].up ? zt : min(zt, max(t + (1.15f * r - .55f) * min(min(1.5f, .45f * th), 1.3f * min(C[i].hf.x, C[i].hf.y)), zb + .25f)); C[i].tl = (float2(h1(h, 32), h1(h, 33)) - .5f) * (.25f + .55f * h1(h, 34)); C[i].hh = .5f * (C[i].top - zb); C[i].mid = zb + C[i].hh; }
        float2 m = p.xy - sh - C[i].s; C[i].e = C[i].up ? p.z - top : max(p.z - C[i].top - dot(C[i].tl, m), p.z - top); C[i].act = C[i].on && C[i].e < 0; }
    float A2 = 1 / (b[0] * b[0]), B2 = 1 / (b[1] * b[1]), out = 1e9;
    if (own && C[me].act) {                                                  // inside a block that stands: how far to the next gap
        float din = 50, near = 1e9, gr = 0; bool bare = !C[me].up; float ins = b[13] * h1(C[me].h, 11);
        for (int i = 0; i < 25; i++) if (i != me && !(C[me].big && all(C[i].h == C[me].h))) { float2 v = C[i].q - C[me].q; float d = (.5f * (dot(C[i].q, C[i].q) - dot(C[me].q, C[me].q)) - dot(q, v)) / sqrt(v.x * v.x * A2 + v.y * v.y * B2); if (!C[i].act) { din = min(din, d - ins); bare = true; } else if (d < near) { near = d; gr = h1(C[i].h + C[me].h, 21); } }
        float d = max(-din, C[me].e); if (bare) d = max(d, chop(b, C[me], p, sh));
        float w = .06f + .26f * gr * gr; if (gr > .5f) d = max(d, min(d + b[10] * gr * smoothstep(w, 0.f, near), d + .6f));
        float gz = h1(int3(C[me].h.xy >> 1, k), 71); if (gz > .7f) d += b[10] * gz * .6f * smoothstep(.16f, 0.f, min(p.z - bot, top - p.z));
        if (d <= 0) return d; out = d;
    }
    for (int i = 0; i < 25; i++) { if (!C[i].on || i % 5 == 0 || i % 5 == 4 || i < 5 || i > 19) continue;                                // outside: the nearest block that stands
        float d = max(C[i].e, bot - p.z), ins = b[13] * h1(C[i].h, 11); for (int j = 0; j < 25; j++) if (j != i) { float2 v = C[j].q - C[i].q; float e = (dot(q, v) - .5f * (dot(C[j].q, C[j].q) - dot(C[i].q, C[i].q))) / sqrt(v.x * v.x * A2 + v.y * v.y * B2); if (!C[j].act) e += ins; d = max(d, e); if (d > out) break; }
        if (d > out) continue; out = min(out, max(d, chop(b, C[i], p, sh))); }
    return max(out, .002f);
}
kernel void blocks(device float* o [[buffer(0)]], device const float* P [[buffer(1)]], device const float* H [[buffer(2)]], device const float* L [[buffer(3)]], device const float* B [[buffer(4)]], constant int* gi [[buffer(5)]], constant float* gf [[buffer(6)]], uint t [[thread_position_in_grid]]) {
    G g; g.nx = gi[0]; g.ny = gi[1]; g.K = gi[2]; g.lx = gi[3]; g.ly = gi[4]; g.x0 = gf[0]; g.y0 = gf[1]; g.st = gf[2]; g.ls = gf[3]; float3 p = float3(P[t * 3], P[t * 3 + 1], P[t * 3 + 2]); float lim = gf[4];
    float hi = -1e9, lo = 1e9; for (int i = 0; i < 9; i++) { float q = land(H, g, p.xy + lim * float2(i % 3 - 1, i / 3 - 1)); hi = max(hi, q); lo = min(lo, q); }
    if (p.z > hi + lim) { o[t] = p.z - hi - lim * .5f; return; } if (p.z < lo - 2 * lim) { o[t] = p.z - lo + lim; return; }
    int a = 0, b = g.K; while (b - a > 1) { int m = (a + b) / 2; if (lay(L, g, m, p.xy) <= p.z) a = m; else b = m; }
    float d = bed(a, p, H, L, B, g, true);
    if (d > 0) { float e = 1e9; if (a > 0) e = min(e, bed(a - 1, p, H, L, B, g, false)); if (a < g.K - 1) e = min(e, bed(a + 1, p, H, L, B, g, false)); d = min(d, max(e, .002f)); }
    o[t] = d;
}
"""
_K = torch.mps.compile_shader(_SRC)
_TALL = []


def _tall():
    """the same, but more than half of the blocks stand higher than where the land would break them off, each by its own share of the bed (b[6] at the most): tall columns beside small ones. Only for places that ask for it (local.py)"""
    if not _TALL:
        a = "C[i].hf.y)), zb + .25f)"; assert _SRC.count(a) == 1; _TALL.append(torch.mps.compile_shader(_SRC.replace(a, "C[i].hf.y)) + b[6] * th * max(0.f, h1(h, 36) - .42f) * 1.72f, zb + .25f)")))
    return _TALL[0]

KIND = {  # a block's length, its width as a share of that, jitter, how straight the long joints are (1: not), how much the corners have lost, how deep joints gape, how uneven the face is, share of joints that never opened, metres weathered back
    "massive": dict(a=(2.0, 3.6), b=(.55, .95), jit=.95, along=.8, chop=.34, groove=.22, inset=.20, big=.80, back=(0., 0.)), "columns": dict(a=(.95, 1.7), b=(.8, 1.), jit=.66, along=1., chop=.22, groove=.28, inset=.10, big=.38, back=(0., .3)),
    "blocky": dict(a=(1.0, 2.1), b=(.6, .9), jit=.95, along=.85, chop=.50, groove=.22, inset=.24, big=.35, back=(0., .5)), "slabs": dict(a=(1.6, 3.2), b=(.45, .7), jit=.95, along=.7, chop=.36, groove=.16, inset=.22, big=.40, back=(0., .4)),
    "crumbly": dict(a=(.80, 1.35), b=(.7, .95), jit=.95, along=1., chop=.24, groove=.10, inset=.14, big=.22, back=(.5, 1.3))}


def parting(kind, r):
    """a flow's beds from the bottom up, never an even course: [(kind, share of the flow)]. One thick jointed part that carries the face, mostly a rubbly crust on it, now and then thin lenses between"""
    q = r.random()
    if kind in ("massive", "columns"):
        v = [(kind, 1.)] if q < .25 else [(kind, r.uniform(2.5, 5.)), ("crumbly", 1.)] if q < .65 else [("blocky", r.uniform(.5, 1.)), (kind, r.uniform(2., 4.)), ("crumbly", r.uniform(.5, .9))] if q < .85 else [(kind, r.uniform(1., 3.)), ("crumbly", .6), ("massive", r.uniform(1., 3.))]
    else:
        v = [("massive", r.uniform(1.5, 3.)), ("crumbly", .7), (kind, r.uniform(.7, 1.6))] if q < .45 else [(kind, r.uniform(.5, 1.3)), ("massive" if r.random() < .5 else "columns", r.uniform(1.8, 3.5)), ("slabs", r.uniform(.4, .8))] if q < .75 else [(kind, r.uniform(1.6, 3.)), ("crumbly", r.uniform(.5, .9)), ("slabs", r.uniform(.5, 1.5))]
    t = sum(w for _, w in v); return [(k, w / t) for k, w in v]


class Beds(crag.Crag):
    """land: height of the skin's form over the plan; E: top of every flow over the plan (bottom up), both on a grid of `st` metres from `lo`; flows as in crag.Crag; size: everything larger by this; roof: nothing stands higher"""
    def __init__(s, land, E, lo, st, flows, ids, seed, z0, size=1., noise=1., loss=.24, roof=None, floor=None, tall=None):
        n = np.array(land.shape); far = (np.array([lo[0], lo[1], z0]), np.full((2, 2, 2), 1., "f4")); super().__init__((far[1], far[0], 1.), flows, seed, zmin=z0 - 50, scale=.6, col=.85)
        s.C = s.Cm = None; full = np.concatenate([np.full((1, *E.shape[1:]), z0 - 40, "f4"), E.astype("f4")]); ls = 2; sub = lambda a: a[::ls, ::ls]; L, B = [sub(full[0])], []; pq = None  # noqa: E731
        gx, gy = np.meshgrid(lo[0] + np.arange(n[0])[::ls] * st, lo[1] + np.arange(n[1])[::ls] * st, indexing="ij"); pq = lambda w, o, k: s.N.fbm(T(np.stack([gx.ravel() / w, gy.ravel() / w, np.full(gx.size, k * 3.7)], 1)), o, 700 + k % 61).cpu().numpy().reshape(gx.shape) * 2; s.bedof = []  # noqa: E731
        for f, (top, kind, *_) in enumerate(flows):
            r = np.random.default_rng(77000 + ids[f]); a, b = sub(full[f]), sub(full[f + 1]); th = r.uniform(0, np.pi); ln = r.uniform(0, 2 * np.pi); v = parting(kind, r) if f else [(kind, 1.)]; v = [(tall.get("kind", kind), .84), ("crumbly", .16)] if tall and f else v; cut = np.cumsum([w for _, w in v]); h = float(np.median(b - a)) if f else 9.
            for j, (kd, w) in enumerate(v):
                k = KIND[kd]; L.append(a + (b - a) * np.clip(cut[j] + (.10 * pq(38., 2, ids[f] * 9 + j) + .05 * pq(9., 2, ids[f] * 9 + j + 4) if j < len(v) - 1 else 0), .03, 1.)); al = r.uniform(*k["a"]) * size; be = al * r.uniform(*k["b"]); t_ = th + r.normal(0, .35); tn = np.tan(np.radians(r.uniform(5., 15.))); d_ = ln + r.normal(0, .6)
                B.append([al, be, np.cos(t_), np.sin(t_), np.cos(d_) * tn, np.sin(d_) * tn, 0., r.integers(1, 9999), k["jit"], k["chop"], k["groove"] * size ** .5, loss * (.5 if kd == "crumbly" else 1.), k["along"], k["inset"] * size, k["big"], r.uniform(*k["back"])]); s.bedof.append(f)
        s.K_ = _K
        if tall:                                                                 # dict(up: how far a block may stand over the land, in shares of its bed; big: share of joints that never opened; lean: metres east and north on every metre up, much the same for all beds)
            s.K_ = _tall()
            for b in B:
                b[6], b[14] = tall.get("up", .6), tall.get("big", b[14]); b[4], b[5] = (b[4] * .25 + tall["lean"][0], b[5] * .25 + tall["lean"][1]) if "lean" in tall else (b[4], b[5])
        for i in range(1, len(L)):
            L[i] = np.maximum(L[i], L[i - 1] + .45)
        L.append(L[-1] + 400.); B.append(B[-1]); s.bedof.append(len(flows) - 1); s.L, s.B = T(np.stack(L)).contiguous().reshape(-1), T(np.array(B, "f4")).contiguous().reshape(-1); s.H = T(land.astype("f4")).contiguous().reshape(-1); s.nl = len(L) - 1
        s.gi, s.gf = T(np.array([*n, s.nl, *L[0].shape, 0]), torch.int32), T(np.array([*lo, st, st * ls, 9. * size], "f4")); s.amp, s.size, s.lo2, s.st = noise, size, np.array(lo), st; s.E = M.Map(full, lo, st); s.roof = M.Map(roof, lo, st) if roof is not None else None; s.floor = M.Map(floor, lo, st) if floor is not None else None; s.sod = None; s.nfl = len(flows)
        for q, (_, kind, *_), i in zip(s.f, flows, ids):                         # the scans by what the flow is. Mostly the plain weathered one: the cracks are modelled, and a net of drawn ones came back on every block
            q["set"] = {"columns": ("Jointed", "Crag", "Sheet"), "slabs": ("Crag", "Ledge", "Sheet"), "blocky": ("Crag", "Sheet", "Ledge")}.get(kind, ("Sheet", "Crag", "Jointed"))[i * 7 % 3]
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
            q = torch.cat([p[:, :2] + w, p[:, 2:3] + .5 * w[:, :1] + (v - .5) * 2.4 * s.size], 1).contiguous(); s.K_.blocks(o, q, s.H, s.L, s.B, s.gi, s.gf, threads=len(p))
        return o

    def S0(s, p, info=False):
        o = s.raw(p); m = torch.nonzero((o > 0) & (o < 5.))[:, 0]
        for up in (1.7, 3.4, 5.1):                                               # nothing stands on air: what has rock close over it is rock too, half a metre further in
            o[m] = torch.minimum(o[m], s.raw(p[m] + T([0., 0., up * s.size])).clamp(min=-1.) + .45 * s.size)
        m = torch.nonzero(o.abs() < 1.4)[:, 0]
        if len(m) and s.amp:
            # the block's own cracks: pieces of 1 to 4 m that stand a hand in or out of its face, in patches and of two sizes, other parts of the face are whole. Nothing finer: the simplifier made splinters of it, the normal map has it
            k = s.size ** .5; q = p[m]; w = q + .22 * torch.stack([s.N.fbm(q * .5 + 5. * i, 2, 360 + i) for i in range(3)], 1) * 2; more = ss(-.10, .40, s.N.fbm(q / 7., 2, 92) * 2); t = .7 + 1.6 * s.N.fbm(q / 30., 1, 93); tl = .22 * s.N.fbm(q / 22., 1, 94) * 2; zz = w[:, 2] + tl * w[:, 0]; alt = s.N.fbm(q / 11., 2, 99) > 0
            u = [crag._run("cells", torch.stack([(w[:, 0] * torch.cos(t) + w[:, 1] * torch.sin(t)) / c[0], (w[:, 1] * torch.cos(t) - w[:, 0] * torch.sin(t)) / c[1], zz / c[2]], 1), sd, .95, .35) for c, sd in (((1.25 * k, .9 * k, 1.6 * k), 977), ((3.1 * k, 2.2 * k, 4.2 * k), 979))]; u = torch.where(alt[:, None], u[0], u[1])
            o[m] = o[m] + s.amp * ((.02 + .17 * more) * k * (u[:, 0] + .25) + .22 * k * ss(.11, .0, u[:, 1]) * (u[:, 2] < .40 * more) + .035 * s.N.fbm(q * .9, 2, 91) * 2)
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

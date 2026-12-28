"""A quick look at a mesh without queueing for Blender: a small Metal rasteriser with sun shadow and sky occlusion.
Only for iterating on shape and colour; pictures for judging come from review.py (Cycles)."""
import math

import numpy as np
import torch
from PIL import Image

DEV = "mps"
_SRC = """
#include <metal_stdlib>
using namespace metal;
inline float ef(float2 a, float2 b, float2 c) { return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x); }
kernel void depthpass(device atomic_uint* z [[buffer(0)]], device const float* v [[buffer(1)]], device const int* f [[buffer(2)]], constant int2& wh [[buffer(3)]], uint t [[thread_position_in_grid]]) {
    float3 a = float3(v[f[t*3]*3], v[f[t*3]*3+1], v[f[t*3]*3+2]), b = float3(v[f[t*3+1]*3], v[f[t*3+1]*3+1], v[f[t*3+1]*3+2]), c = float3(v[f[t*3+2]*3], v[f[t*3+2]*3+1], v[f[t*3+2]*3+2]);
    if (min(a.z, min(b.z, c.z)) <= 0.) return;
    float A = ef(a.xy, b.xy, c.xy); if (abs(A) < 1e-9) return;
    int x0 = max(0, int(ceil(min(a.x, min(b.x, c.x)) - .5))), x1 = min(wh.x - 1, int(floor(max(a.x, max(b.x, c.x)) - .5)));
    int y0 = max(0, int(ceil(min(a.y, min(b.y, c.y)) - .5))), y1 = min(wh.y - 1, int(floor(max(a.y, max(b.y, c.y)) - .5)));
    if (x1 - x0 > 4000 || y1 - y0 > 4000) return;
    for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
        float2 p = float2(x + .5, y + .5);
        float wa = ef(b.xy, c.xy, p) / A, wb = ef(c.xy, a.xy, p) / A, wc = 1 - wa - wb;
        if (wa < 0 || wb < 0 || wc < 0) continue;
        float d = wa * a.z + wb * b.z + wc * c.z;    // z holds a value linear on the screen
        atomic_fetch_min_explicit(&z[y * wh.x + x], uint(clamp(d, 0.f, 1.f) * 2147483000.f), memory_order_relaxed);
    }
}
kernel void idpass(device atomic_uint* id [[buffer(0)]], device const uint* z [[buffer(1)]], device const float* v [[buffer(2)]], device const int* f [[buffer(3)]], constant int2& wh [[buffer(4)]], uint t [[thread_position_in_grid]]) {
    float3 a = float3(v[f[t*3]*3], v[f[t*3]*3+1], v[f[t*3]*3+2]), b = float3(v[f[t*3+1]*3], v[f[t*3+1]*3+1], v[f[t*3+1]*3+2]), c = float3(v[f[t*3+2]*3], v[f[t*3+2]*3+1], v[f[t*3+2]*3+2]);
    if (min(a.z, min(b.z, c.z)) <= 0.) return;
    float A = ef(a.xy, b.xy, c.xy); if (abs(A) < 1e-9) return;
    int x0 = max(0, int(ceil(min(a.x, min(b.x, c.x)) - .5))), x1 = min(wh.x - 1, int(floor(max(a.x, max(b.x, c.x)) - .5)));
    int y0 = max(0, int(ceil(min(a.y, min(b.y, c.y)) - .5))), y1 = min(wh.y - 1, int(floor(max(a.y, max(b.y, c.y)) - .5)));
    if (x1 - x0 > 4000 || y1 - y0 > 4000) return;
    for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
        float2 p = float2(x + .5, y + .5);
        float wa = ef(b.xy, c.xy, p) / A, wb = ef(c.xy, a.xy, p) / A, wc = 1 - wa - wb;
        if (wa < 0 || wb < 0 || wc < 0) continue;
        float d = wa * a.z + wb * b.z + wc * c.z;
        if (uint(clamp(d, 0.f, 1.f) * 2147483000.f) == z[y * wh.x + x]) atomic_store_explicit(&id[y * wh.x + x], t + 1, memory_order_relaxed);
    }
}
"""
_L = torch.mps.compile_shader(_SRC)


def T(a, d=torch.float32):
    return a.to(DEV, d) if torch.is_tensor(a) else torch.tensor(np.ascontiguousarray(a), dtype=d, device=DEV)


def raster(scr, F, w, h, ids=True):
    z = torch.full((w * h,), 0x7FFFFFFF, dtype=torch.int32, device=DEV)
    wh = torch.tensor([w, h], dtype=torch.int32, device=DEV)
    n = len(F)
    _L.depthpass(z, scr, F, wh, threads=n)
    if not ids:
        return z.float() / 2147483000.
    i = torch.zeros(w * h, dtype=torch.int32, device=DEV)
    _L.idpass(i, z, scr, F, wh, threads=n)
    return z, i


def ortho(P, d, c, r):
    """A frame looking along -d (d points to the light). returns screen coords in [0,1]^3."""
    d = d / np.linalg.norm(d)
    u = np.cross([0, 0, 1.], d) if abs(d[2]) < .99 else np.array([1., 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    M = T(np.stack([u, v, -d]) / (2 * r))
    return (P - T(c)) @ M.T + .5


def render(P, F, N, shade, eye, tgt, lens=35., res=(1280, 800), sun=(-.55, -.6, .62), sunc=(3.3, 3.05, 2.7), skyc=(.85, 1.0, 1.25), nsky=40, sm=4096, exposure=1., bg=(.55, .68, .85), sea=None, ss=1):
    """shade(tri_ids, bary) -> dict(albedo (n,3) linear, normal (n,3), rough). P, F, N tensors."""
    w, h = res[0] * ss, res[1] * ss
    eye, tgt = np.array(eye, float), np.array(tgt, float)
    f = tgt - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 0, 1.])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    q = (P - T(eye)) @ T(np.stack([r, u, f])).T
    k = lens / 36. * w
    near = .3
    zc = q[:, 2]
    iz = torch.where(zc > near, 1 - near / zc.clamp(min=near), torch.full_like(zc, -1.))        # linear on the screen, growing with distance
    scr = torch.stack([q[:, 0] / zc.clamp(min=near) * k + w / 2, -q[:, 1] / zc.clamp(min=near) * k + h / 2, iz], 1).contiguous()
    z, ids = raster(scr, F, w, h)
    px = torch.nonzero(ids.cpu() > 0)[:, 0].to(DEV)
    t = ids[px].long() - 1
    a, b, c = [scr[F[t, i].long()] for i in range(3)]
    p = torch.stack([(px % w).float() + .5, (px // w).float() + .5], 1)
    ef = lambda a, b, c: (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    A = ef(a, b, c)
    B = torch.stack([ef(b, c, p), ef(c, a, p), ef(a, b, p)], 1) / A[:, None]
    B = B * torch.stack([1 - a[:, 2], 1 - b[:, 2], 1 - c[:, 2]], 1)      # perspective-correct (1 - iz = near / z)
    B = B / B.sum(1, keepdim=True)
    pos = sum(P[F[t, i].long()] * B[:, i:i + 1] for i in range(3))
    g = torch.cross(P[F[t, 1].long()] - P[F[t, 0].long()], P[F[t, 2].long()] - P[F[t, 0].long()], dim=1)
    g = g / g.norm(dim=1, keepdim=True).clamp(min=1e-12)
    s = shade(t, B, pos)
    n = s["normal"]
    ctr = ((P.min(0)[0] + P.max(0)[0]) / 2).cpu().numpy()
    rad = float((P - T(ctr)).norm(dim=1).max()) * 1.01

    def vis(d, size, bias):
        S = ortho(P, d, ctr, rad) * torch.tensor([size, size, 1.], device=DEV)
        dm = raster(S.contiguous(), F, size, size, False).view(size, size)
        o = ortho(pos + g * bias * torch.sign((g * T(d)).sum(1, keepdim=True)), d, ctr, rad)
        x, y = o[:, 0] * size - .5, o[:, 1] * size - .5
        v = 0
        for dx in (0, 1):
            for dy in (0, 1):
                xi, yi = (x.floor().long() + dx).clamp(0, size - 1), (y.floor().long() + dy).clamp(0, size - 1)
                v = v + (dm[yi, xi] > o[:, 2] - bias / (2 * rad) * 1.2).float() / 4
        return v
    sun = np.array(sun) / np.linalg.norm(sun)
    tx = 2 * rad / sm
    L = torch.zeros_like(pos)
    nl = (n * T(sun)).sum(1).clamp(min=0) * ((g * T(sun)).sum(1) > 0)
    if max(sunc) > 0:
        L = L + (nl * vis(sun, sm, tx * 1.5))[:, None] * T(sunc)
    amb = torch.zeros(len(pos), device=DEV)
    ga = math.pi * (3 - 5 ** .5)
    tot = 0
    for i in range(nsky):
        zz = 1 - (i + .5) / nsky * 1.02
        rr = math.sqrt(max(0, 1 - zz * zz))
        d = np.array([rr * math.cos(ga * i), rr * math.sin(ga * i), max(zz, .02)])
        wgt = .6 + .4 * d[2]
        amb += (n * T(d)).sum(1).clamp(min=0) * vis(d, 1536, 2 * rad / 1536 * 1.5) * wgt
        tot += wgt * .5
    L = L + (amb / tot)[:, None] * T(skyc) + (.5 - .5 * n[:, 2:3]) * T([.09, .095, .1])
    V = T(eye) - pos
    V = V / V.norm(dim=1, keepdim=True)
    H = V + T(sun)
    H = H / H.norm(dim=1, keepdim=True)
    ro = s.get("rough", .8)
    ro = ro if torch.is_tensor(ro) else torch.full((len(pos),), ro, device=DEV)
    e = (2 / ro.clamp(.15, 1) ** 4 - 2).clamp(min=0)
    spec = .04 * (e + 2) / 8 * (n * H).sum(1).clamp(0, 1) ** e * nl
    col = s["albedo"] * L + spec[:, None] * T(sunc) + (.04 * (1 - ro) * amb / tot)[:, None] * T(skyc) * 2
    im = T(bg).expand(h * w, 3).clone()
    im[px] = col
    im = im.view(h, w, 3)
    if ss > 1:
        im = im.view(h // ss, ss, w // ss, ss, 3).mean((1, 3))
    x = im * exposure
    x = (x * (2.51 * x + .03) / (x * (2.43 * x + .59) + .14)).clamp(0, 1)
    x = torch.where(x <= .0031308, x * 12.92, 1.055 * x.clamp(min=1e-6) ** (1 / 2.4) - .055)
    return Image.fromarray((x.cpu().numpy() * 255 + .5).astype("u1"))


def clay(P, F, N, col=.3):
    def f(t, B, pos):
        n = sum(N[F[t, i].long()] * B[:, i:i + 1] for i in range(3))
        n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-9)
        return dict(albedo=torch.full_like(pos, col), normal=n)
    return f


def vnormals(P, F):
    f = F.long()
    a, b, c = P[f[:, 0]], P[f[:, 1]], P[f[:, 2]]
    g = torch.cross(b - a, c - a, dim=1)
    n = torch.zeros_like(P)
    for i in range(3):
        n.index_add_(0, f[:, i], g)
    return n / n.norm(dim=1, keepdim=True).clamp(min=1e-12)

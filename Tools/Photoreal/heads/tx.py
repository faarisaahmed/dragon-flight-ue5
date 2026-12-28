"""Texture-space helpers on the GPU (torch/MPS): blurs, noises, patch synthesis; and a numba stroke painter for hairs, veins and lines."""
import numpy as np, torch, torch.nn.functional as F
from numba import njit
DEV = "mps" if torch.backends.mps.is_available() else "cpu"
T = lambda a: torch.as_tensor(np.ascontiguousarray(a), dtype=torch.float32, device=DEV)
N = lambda t: t.detach().cpu().numpy()


def _g1(x, s):
    r = max(1, int(3 * s + .5)); k = torch.exp(-.5 * (torch.arange(-r, r + 1, device=x.device, dtype=torch.float32) / s) ** 2); k = k / k.sum()
    x = F.conv2d(F.pad(x, (r, r, 0, 0), mode="replicate"), k[None, None, None]); return F.conv2d(F.pad(x, (0, 0, r, r), mode="replicate"), k[None, None, :, None])


def blur(a, s, w=None):
    """gaussian of any size on (H,W) or (H,W,C) numpy; w = weights (masked blur)"""
    if w is not None:
        k = blur(w.astype("f4"), s); b = blur(a * (w[..., None] if a.ndim == 3 else w), s); return b / np.maximum(k[..., None] if a.ndim == 3 else k, 1e-5)
    x = T(a.astype("f4")); x = x[None, None] if a.ndim == 2 else x.permute(2, 0, 1)[:, None]; H, W = x.shape[-2:]; f = 1
    while s / f > 6 and min(H, W) // (f * 2) >= 16: f *= 2
    if f > 1: x = F.avg_pool2d(x, f); q = max(.3, np.sqrt(max(s * s - f * f / 3., .1)) / f)
    else: q = s
    x = _g1(x, q)
    if f > 1: x = F.interpolate(x, size=(H, W), mode="bicubic", align_corners=False)
    o = N(x[0, 0] if a.ndim == 2 else x[:, 0].permute(1, 2, 0)); return o


def noise(n, px, rng, oct=1, gain=.55, warp=0.):
    """band-limited noise (n,n), feature size px texels, unit variance; warp > 0 bends it by a second noise"""
    o = 0
    for i in range(oct):
        s = max(px / 2.6 / 2 ** i, .45); f = max(1, int(s / 2)); m = n // f + 3; a = torch.randn((1, 1, m, m), generator=torch.Generator().manual_seed(int(rng.integers(1 << 31)))).to(DEV); a = _g1(a, s / f)
        if f > 1: a = F.interpolate(a, size=(m * f, m * f), mode="bicubic", align_corners=False)
        a = a[..., :n, :n]; o = o + a / a.std() * gain ** i
    if warp:
        d = torch.stack([T(noise(n, px * 1.8, rng)), T(noise(n, px * 1.8, rng))], -1) * warp * px / n * 2; g = torch.stack(torch.meshgrid(torch.linspace(-1, 1, n, device=DEV), torch.linspace(-1, 1, n, device=DEV), indexing="xy"), -1); o = F.grid_sample(o, (g + d)[None], mode="bilinear", padding_mode="reflection", align_corners=True)
    o = o[0, 0]; return N(o / o.std())


def worley(n, px, rng, jitter=.95, aniso=None):
    """distance to the first and second nearest of jittered points (in cells); aniso = (stretch, angle in degrees)"""
    y, x = torch.meshgrid(torch.arange(n, device=DEV, dtype=torch.float32), torch.arange(n, device=DEV, dtype=torch.float32), indexing="ij"); x, y = x / px, y / px
    if aniso: t = np.radians(aniso[1]); x, y = (x * np.cos(t) + y * np.sin(t)) / aniso[0], -x * np.sin(t) + y * np.cos(t); x, y = x - x.min(), y - y.min()
    m = int(max(float(x.max()), float(y.max()))) + 4; J = torch.rand((2, m, m), generator=torch.Generator().manual_seed(int(rng.integers(1 << 31)))).to(DEV) * jitter; ix, iy = x.floor().long(), y.floor().long(); d1 = torch.full_like(x, 9.); d2 = d1.clone()
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            cx, cy = (ix + a).clamp(0, m - 1), (iy + b).clamp(0, m - 1); d = torch.hypot(ix + a + J[0][cy, cx] - x, iy + b + J[1][cy, cx] - y); d2 = torch.where(d < d1, d1, torch.minimum(d2, d)); d1 = torch.minimum(d1, d)
    return N(d1), N(d2)


def quilt(src, ok, n, rng, size=150, dens=5.0):
    """texture synthesis for detail layers (zero mean): random patches from where ok is true, blended so that the variance stays. src (H,W[,C])"""
    s3 = src if src.ndim == 3 else src[..., None]; C = s3.shape[2]; k = size; e = np.abs(np.linspace(-1, 1, k)); w1 = np.cos(np.clip((e - .35) / .65, 0, 1) * np.pi / 2) ** 2; w = (w1[:, None] * w1[None]).astype("f4")
    from scipy.ndimage import uniform_filter
    g = uniform_filter(ok[::8, ::8].astype("f4"), size=max(3, int(k * .8) // 8 + 1)) > .96; cy, cx = np.nonzero(g); cy, cx = cy * 8, cx * 8; k2 = k // 2; q = (cy > k2) & (cx > k2) & (cy < ok.shape[0] - k2 - 1) & (cx < ok.shape[1] - k2 - 1); cy, cx = cy[q], cx[q]; assert len(cy) > 20, len(cy)
    m = int(np.sqrt(dens) * n / k); o = np.zeros((n + 2 * k, n + 2 * k, C), "f4"); v = np.zeros((n + 2 * k, n + 2 * k), "f4")
    for i in range(m):
        for j in range(m):
            y, x = int((i + rng.random()) * n / m + k2), int((j + rng.random()) * n / m + k2); r = rng.integers(len(cy)); p = s3[cy[r] - k2:cy[r] - k2 + k, cx[r] - k2:cx[r] - k2 + k]
            if rng.random() < .5: p = p[:, ::-1]
            o[y:y + k, x:x + k] += p * w[..., None]; v[y:y + k, x:x + k] += w * w
    o = o[k:-k, k:-k] / np.sqrt(np.maximum(v[k:-k, k:-k], 1e-3))[..., None]; return o if src.ndim == 3 else o[..., 0]


@njit(cache=True)
def strokes(im, P, W, A):
    """P (n,k,2) texel polylines, W (n,k) width in texels, A (n,k) opacity: coverage painted with max()"""
    H, WW = im.shape
    for s in range(P.shape[0]):
        for i in range(P.shape[1] - 1):
            x0, y0, x1, y1 = P[s, i, 0], P[s, i, 1], P[s, i + 1, 0], P[s, i + 1, 1]; w = max(W[s, i], W[s, i + 1]); r = w / 2 + 1
            if abs(x1 - x0) > 80 or abs(y1 - y0) > 80: continue
            xa, xb, ya, yb = int(max(min(x0, x1) - r, 0)), int(min(max(x0, x1) + r + 1, WW - 1)), int(max(min(y0, y1) - r, 0)), int(min(max(y0, y1) + r + 1, H - 1)); dx, dy = x1 - x0, y1 - y0; l2 = dx * dx + dy * dy + 1e-9
            for y in range(ya, yb + 1):
                for x in range(xa, xb + 1):
                    t = min(1., max(0., ((x - x0) * dx + (y - y0) * dy) / l2)); d = ((x - x0 - t * dx) ** 2 + (y - y0 - t * dy) ** 2) ** .5; hw = (W[s, i] * (1 - t) + W[s, i + 1] * t) / 2
                    c = min(1., max(0., hw + .5 - d)) * min(1., 2 * hw + .25) * (A[s, i] * (1 - t) + A[s, i + 1] * t)
                    if c > im[y, x]: im[y, x] = c


class UVFrame:
    """moves short 3-D paths on the mesh into the texture"""
    def __init__(s, V, T_, uv, size):
        s.V, s.T, s.uv, s.n = V, T_, uv, size; e1, e2 = V[T_[:, 1]] - V[T_[:, 0]], V[T_[:, 2]] - V[T_[:, 0]]; s.o = V[T_[:, 0]]; G = np.stack([np.stack([(e1 * e1).sum(1), (e1 * e2).sum(1)], -1), np.stack([(e1 * e2).sum(1), (e2 * e2).sum(1)], -1)], -2); G += np.eye(2) * 1e-14; s.B = np.linalg.solve(G, np.stack([e1, e2], 1)); s.u1, s.u2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    def paths(s, t, P):
        """P (n,k,3) starting on triangle t (n): flattened with the frame of that triangle -> texel coordinates"""
        b = np.einsum("nij,nkj->nki", s.B[t], P - s.o[t][:, None]); q = s.uv[t][:, :1] + b[..., :1] * s.u1[t][:, None] + b[..., 1:] * s.u2[t][:, None]; return np.stack([q[..., 0] * s.n - .5, (1 - q[..., 1]) * s.n - .5], -1)

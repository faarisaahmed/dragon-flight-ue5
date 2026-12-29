"""Fast preview of arrays without Blender (embree): sheet([(V,F,C or None),...], path, views, box=None, size=(520,420)). Orthographic, sky light with a little sun, optional 5 cm grid lines."""
import numpy as np
from PIL import Image, ImageDraw
from embreex import rtcore_scene as rs, mesh_construction as mc
VW = {'side': ((0, -1, 0), (1, 0, 0)), 'left': ((0, 1, 0), (-1, 0, 0)), 'front': ((1, 0, 0), (0, 1, 0)), 'back': ((-1, 0, 0), (0, -1, 0)), 'top': ((0, 0, 1), (1, 0, 0)), 'under': ((0, 0, -1), (1, 0, 0)), '3q': ((.75, -.6, .28), None), '3qb': ((-.75, -.6, .28), None), 'low': ((.6, -.75, -.25), None)}


def render(V, F, C=None, view='side', box=None, size=(520, 420), grid=0., N=None):
    d, r = VW[view] if isinstance(view, str) else view; d = np.array(d, float); d /= np.linalg.norm(d); r = np.cross((0, 0, 1.), d) if r is None else np.array(r, float); r /= np.linalg.norm(r); u = np.cross(d, r); W, H = size; lo, hi = (V.min(0), V.max(0)) if box is None else (np.array(box[:3], float), np.array(box[3:], float)); c = (lo + hi) / 2; e = (hi - lo) / 2; s = max((np.abs(r) * e).sum() / W, (np.abs(u) * e).sum() / H) * 2.06
    X, Y = np.meshgrid((np.arange(W) - W / 2 + .5) * s, (H / 2 - np.arange(H) - .5) * s); ct = V[F[:, 0]] - c; far = np.abs(ct @ d).max() + 1; O = c + X[..., None] * r + Y[..., None] * u + d * far; O = O.reshape(-1, 3).astype('f4'); D = np.broadcast_to(-d, O.shape).astype('f4').copy(); sc = rs.EmbreeScene(); mc.TriangleMesh(sc, V.astype('f4')[F]); o = sc.run(O, D, output=1); t = o['primID']; h = t >= 0
    if N is None: g = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); N = np.zeros_like(V); [np.add.at(N, F[:, k], g) for k in range(3)]; N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-20)
    b = np.stack([1 - o['u'] - o['v'], o['u'], o['v']], 1)[h]; f = F[t[h]]; n = (N[f] * b[..., None]).sum(1); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); n *= np.sign((n @ d))[:, None]; L = d * .55 + u * .62 + r * -.35; L /= np.linalg.norm(L); sh = .28 + .22 * (n @ u) + .62 * np.maximum(n @ L, 0); col = (np.full((len(f), 3), .55) if C is None else (C[f] * b[..., None]).sum(1)) * sh[:, None] * 1.35; im = np.full((W * H, 3), .02); im[h] = col
    if grid: P = O[h] + D[h] * o['tfar'][h, None]; q = (np.abs((P @ np.stack([r, u], 1)) / grid % 1) < s / grid).any(1); im[np.nonzero(h)[0][q]] *= .55
    im = np.where(im <= .0031308, 12.92 * im, 1.055 * np.clip(im, 0, 1) ** (1 / 2.4) - .055); return (np.clip(im, 0, 1) * 255).astype('u1').reshape(H, W, 3)


def sheet(M, path, views=('side', 'front', '3q', 'top'), box=None, size=(520, 420), grid=0., cols=None):
    R = [[render(*m[:2], m[2] if len(m) > 2 else None, v, box, size, grid) for v in views] for m in M]; R = [x for r in R for x in r]; cols = cols or len(views); R += [np.zeros_like(R[0])] * (-len(R) % cols); Image.fromarray(np.concatenate([np.concatenate(R[i:i + cols], 1) for i in range(0, len(R), cols)], 0)).save(path, quality=90)

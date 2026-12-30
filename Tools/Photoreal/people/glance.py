"""Shaded pictures of sheets in the game's poses in a second, without the render queue (numba raster): for work on the cut and the weights."""
import numpy as np

np.seterr(all="ignore")
from PIL import Image, ImageDraw

from body import lbs, vnormals
from rast import interp, raster


def shot(ms, az, el, cen, span, size=(420, 420), ss=2):
    """ms: [(X, F, colour)]; the inside of a sheet is drawn in magenta-black so that open cloth shows."""
    W, H = size[0] * ss, size[1] * ss; k = H / span; a, e = np.radians(az), np.radians(el); d = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)]); r = np.array([np.cos(a), np.sin(a), 0.0]); u = np.cross(d, r); X = np.vstack([m[0] for m in ms]); o = np.r_[0, np.cumsum([len(m[0]) for m in ms])]; F = np.vstack([m[1] + b for m, b in zip(ms, o)]).astype(np.int64); N = np.vstack([vnormals(m[0], m[1]) for m in ms]); C = np.vstack([np.tile(np.asarray(m[2], float), (len(m[0]), 1)) for m in ms])
    q = X - cen; t, b, _ = raster(np.stack([W / 2 + q @ r * k, H / 2 - q @ u * k, -(q @ d)], 1), F, H, W); n, m = interp(t, b, F, N); c, _ = interp(t, b, F, C); n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6); fn = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]) @ d; back = (fn[np.maximum(t, 0)] < 0) & m
    n = np.where(back[..., None], -n, n); l = -r * 0.5 + d * 0.45 + u * 0.3 + np.array([0, 0, 0.6]); l /= np.linalg.norm(l); s = 0.30 + 0.25 * (n[..., 2] * 0.5 + 0.5) + 0.7 * np.clip((n * l).sum(2), 0, 1); im = np.where(m[..., None], np.where(back[..., None], c * 0.25 + [0.18, 0, 0.12], c) * s[..., None], 0.55)
    return (np.clip(im, 0, 1).reshape(size[1], ss, size[0], ss, 3).mean((1, 3)) ** (1 / 1.5) * 255).astype(np.uint8)


def sheet(B, parts, path, poses, views=((25, 8), (155, 8), (-60, 30)), span=1.9, size=(330, 330), head=None):
    """parts: [(x, F, W, colour)] in the bones' rest pose. One row per view, one column per pose."""
    rows = []
    cols = []
    for clip, f in poses:
        S = B.skinmats(B.clip_loc(clip, f)); ms = [(lbs(S, W, x), F, c) for x, F, W, c in parts]; P = np.einsum("bij,bj->bi", S[:, :3, :3], B.head) + S[:, :3, 3]; p = P[B.bi["pelvis"]]; z = max(P[B.bi["head"]][2] + 0.25, 0.8); ims = []
        for az, el in views:
            g = np.array([[-1.2, -1.2, 0], [1.2, -1.2, 0], [1.2, 1.2, 0], [-1.2, 1.2, 0]]) + [p[0], p[1], 0]; ims.append(shot(ms + [(g, np.array([[0, 1, 2], [0, 2, 3]]), (0.42, 0.45, 0.36))], az, el, np.array([p[0], p[1], z * 0.47]), min(span, z * 1.12), size))
        c = Image.fromarray(np.concatenate(ims, 0)); ImageDraw.Draw(c).text((5, 3), f"{clip} {f}", fill=(255, 255, 0)); cols.append(np.asarray(c))
    Image.fromarray(np.concatenate(cols, 1)).save(path, quality=88)

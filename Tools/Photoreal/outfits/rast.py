"""Numba triangle rasteriser: quick shaded looks without the render queue, and maps in texture space."""
import numpy as np
from numba import njit
from PIL import Image

from body import vnormals


@njit(cache=True, fastmath=True)
def raster(P, F, H, W, eps=1e-9):
    """P (n,3): pixel x, pixel y, depth (smaller = nearer). Returns triangle id and barycentrics per pixel."""
    zb = np.full((H, W), 1e30)
    tid = np.full((H, W), -1, np.int32)
    ba = np.zeros((H, W, 2), np.float32)
    for t in range(len(F)):
        a, b, c = F[t]
        ax, ay, az = P[a]; bx, by, bz = P[b]; cx, cy, cz = P[c]
        x0 = max(0, int(np.floor(min(ax, bx, cx) - 0.5))); x1 = min(W - 1, int(np.ceil(max(ax, bx, cx) - 0.5)))
        y0 = max(0, int(np.floor(min(ay, by, cy) - 0.5))); y1 = min(H - 1, int(np.ceil(max(ay, by, cy) - 0.5)))
        d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(d) < eps:
            continue
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                px, py = x + 0.5, y + 0.5
                u = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / d
                v = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / d
                w = 1 - u - v
                if u < -1e-4 or v < -1e-4 or w < -1e-4:
                    continue
                z = u * az + v * bz + w * cz
                if z < zb[y, x]:
                    zb[y, x] = z; tid[y, x] = t; ba[y, x, 0] = u; ba[y, x, 1] = v
    return tid, ba, zb


def interp(tid, ba, F, A):
    m = tid >= 0
    f = F[tid[m]]
    u, v = ba[m][:, 0:1], ba[m][:, 1:2]
    out = np.zeros(tid.shape + (A.shape[1],), np.float32)
    out[m] = A[f[:, 0]] * u + A[f[:, 1]] * v + A[f[:, 2]] * (1 - u - v)
    return out, m


PAL = np.array([(0.62, 0.48, 0.4), (0.5, 0.45, 0.38), (0.38, 0.42, 0.5), (0.55, 0.3, 0.25), (0.42, 0.5, 0.38), (0.7, 0.62, 0.45), (0.3, 0.3, 0.32), (0.6, 0.55, 0.3), (0.35, 0.5, 0.52)])


def look(meshes, path, views=(-20, 90, 200), cen=(0, -0.03, 0.88), span=1.9, size=(620, 900), cols=None):
    """meshes: list of (x, F) or (x, F, vertex colour). Orthographic, lit from upper left with a soft sky; edges by depth."""
    V, FF, C, off = [], [], [], 0
    for i, m in enumerate(meshes):
        V.append(m[0]); FF.append(m[1] + off); off += len(m[0])
        C.append(m[2] if len(m) > 2 else np.tile(PAL[i % len(PAL)], (len(m[0]), 1)))
    N = np.vstack([vnormals(m[0], m[1]) for m in meshes])
    V, FF, C = np.vstack(V), np.vstack(FF).astype(np.int64), np.vstack(C)
    ims = []
    ss = 2
    W, H = size[0] * ss, size[1] * ss
    k = H / span
    for az in views:
        a = np.radians(az)
        d = np.array([np.sin(a), -np.cos(a), 0.0]); r = np.array([np.cos(a), np.sin(a), 0.0])
        q = V - np.asarray(cen)
        P = np.stack([W / 2 + q @ r * k, H / 2 - q[:, 2] * k, -(q @ d)], 1)
        tid, ba, zb = raster(P, FF, H, W)
        nn, m = interp(tid, ba, FF, N)
        cc, _ = interp(tid, ba, FF, C)
        nn /= np.maximum(np.linalg.norm(nn, axis=2, keepdims=True), 1e-6)
        fl = np.sign((nn * d).sum(2, keepdims=True)); nn = nn * np.where(fl == 0, 1, fl)
        l1 = -r * 0.55 + d * 0.5 + np.array([0, 0, 0.75]); l1 /= np.linalg.norm(l1)
        s = 0.28 + 0.27 * (nn[..., 2] * 0.5 + 0.5) + 0.75 * np.clip((nn * l1).sum(2), 0, 1)
        im = np.where(m[..., None], cc * s[..., None], 0.16)
        ims.append(np.clip(im, 0, 1).reshape(size[1], ss, size[0], ss, 3).mean((1, 3)))
    Image.fromarray((np.concatenate(ims, 1) ** (1 / 1.5) * 255).astype(np.uint8)).save(path)

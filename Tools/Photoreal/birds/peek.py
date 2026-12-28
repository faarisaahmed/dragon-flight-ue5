"""A quick look at a workshop mesh without Blender (numba z-buffer, textures, alpha test, a shadowed key light). For iterating only.

    python3 peek.py <npz> <out.jpg> [--view az,el[,cx,cy,cz,size]] ...
"""
import json
import sys

import cv2
import numba as nb
import numpy as np

np.seterr(all="ignore")


@nb.njit(cache=True, fastmath=True)
def zpass(P, UV, F, H, W, alpha, cut, sc):
    Z = np.full((H, W), -1e9)
    T = np.full((H, W), -1, np.int64)
    B = np.zeros((H, W, 2))
    n = alpha.shape[0]
    for t in range(len(F)):
        a, b, c = P[F[t, 0]], P[F[t, 1]], P[F[t, 2]]
        den = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(den) < 1e-12:
            continue
        x0, x1 = max(int(min(a[0], b[0], c[0])), 0), min(int(max(a[0], b[0], c[0])) + 1, W - 1)
        y0, y1 = max(int(min(a[1], b[1], c[1])), 0), min(int(max(a[1], b[1], c[1])) + 1, H - 1)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                X, Y = x + 0.5, y + 0.5
                u = ((X - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (Y - a[1])) / den
                v = ((b[0] - a[0]) * (Y - a[1]) - (X - a[0]) * (b[1] - a[1])) / den
                w = 1 - u - v
                if u < 0 or v < 0 or w < 0:
                    continue
                z = a[2] * w + b[2] * u + c[2] * v
                if z <= Z[y, x]:
                    continue
                if cut > 0:
                    q = UV[F[t, 0]] * w + UV[F[t, 1]] * u + UV[F[t, 2]] * v
                    i, j = min(max(int(q[0] * n), 0), n - 1), min(max(int((1 - q[1]) * n), 0), n - 1)
                    if alpha[j, i] < cut:
                        continue
                Z[y, x], T[y, x] = z, t
                B[y, x, 0], B[y, x, 1] = u, v
    return Z, T, B


def look(az, el):
    a, e = np.radians(az), np.radians(el)
    f = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])      # towards the camera; az 90 looks from +X, 0 from -Y
    r = np.array([np.cos(a), np.sin(a), 0])
    return np.stack([r, np.cross(f, r), f])


def render(d, tex, view, size=(900, 900), cut=0.4, ss=2, plain=False, light=(-35, 50), bg=(0.42, 0.47, 0.5)):
    W, H = size[0] * ss, size[1] * ss
    v, n, uv, F = d["v"].astype(float), d["n"].astype(float), d["uv"].astype(float), d["f"]
    R = look(view[0], view[1])
    p = v @ R.T
    if len(view) > 2:
        c, sz = R @ np.array(view[2:5]), view[5]
    else:
        lo, hi = p.min(0), p.max(0)
        c, sz = (lo + hi) / 2, max(hi[0] - lo[0], (hi[1] - lo[1]) * W / H) * 1.06
    k = W / sz
    s = np.stack([(p[:, 0] - c[0]) * k + W / 2, H / 2 - (p[:, 1] - c[1]) * k, p[:, 2]], 1)
    A = tex["a"]
    Z, T, B = zpass(s, uv, F, H, W, A, cut, k)
    hit = T >= 0
    t, b = T[hit], B[hit]
    w = np.stack([1 - b.sum(1), b[:, 0], b[:, 1]], 1)
    fi = F[t]
    q = (uv[fi] * w[..., None]).sum(1)
    N = (n[fi] * w[..., None]).sum(1)
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    P = (v[fi] * w[..., None]).sum(1)
    g = np.cross(v[fi[:, 1]] - v[fi[:, 0]], v[fi[:, 2]] - v[fi[:, 0]])
    flip = np.sign((g @ R[2]))
    m = A.shape[0]
    px, py = q[:, 0] * m - 0.5, (1 - q[:, 1]) * m - 0.5

    def samp(im):
        k = -len(px) % 4096
        a, b = (np.pad(x, (0, k), mode="edge").astype(np.float32).reshape(-1, 4096) for x in (px, py))
        return cv2.remap(im, a, b, cv2.INTER_LINEAR).reshape(-1, im.shape[2])[:len(px)]
    # tangent frame from the uvs
    e1, e2 = v[fi[:, 1]] - v[fi[:, 0]], v[fi[:, 2]] - v[fi[:, 0]]
    d1, d2 = uv[fi[:, 1]] - uv[fi[:, 0]], uv[fi[:, 2]] - uv[fi[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    tg = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * np.sign(det)[:, None]
    tg = tg - (tg * N).sum(1, keepdims=True) * N
    tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-12
    bt = np.cross(N, tg) * np.sign(det)[:, None]
    flipN = np.where((N * R[2]).sum(1) < -0.25, -1.0, 1.0)[:, None]
    nm = samp(tex["n"]) * 2 - 1
    M = tg * nm[:, 0:1] + bt * nm[:, 1:2] + N * nm[:, 2:3]
    M = M / np.linalg.norm(M, axis=1, keepdims=True) * flipN
    col = samp(tex["c"]) if not plain else np.full((len(t), 3), 0.7)
    col = np.where(col <= 0.04045, col / 12.92, ((col + 0.055) / 1.055) ** 2.4)
    orm = samp(tex["o"])
    # shadowed key light
    Lr = look(*light)
    lp = v @ Lr.T
    lo, hi = lp.min(0), lp.max(0)
    ls = 1400 / max(hi[0] - lo[0], hi[1] - lo[1])
    sp = np.stack([(lp[:, 0] - lo[0]) * ls, (lp[:, 1] - lo[1]) * ls, lp[:, 2]], 1)
    SZ, _, _ = zpass(sp, uv, F, 1410, 1410, A, cut, ls)
    Pn = P + N * flipN * 0.002
    pl = Pn @ Lr.T
    sx, sy = (pl[:, 0] - lo[0]) * ls, (pl[:, 1] - lo[1]) * ls
    lit = np.zeros(len(t))
    for dx in (-3, -1, 1, 3):
        for dy in (-3, -1, 1, 3):
            lit += SZ[np.clip((sy + dy).astype(int), 0, 1409), np.clip((sx + dx).astype(int), 0, 1409)] < pl[:, 2] + 0.0015
    lit /= 16
    dif = np.clip(M @ Lr[2], 0, 1) * lit
    amb = 0.5 + 0.5 * M[:, 2]
    h = Lr[2] + R[2]
    h /= np.linalg.norm(h)
    ro = np.clip(orm[:, 1], 0.05, 1)
    spc = np.clip(M @ h, 0, 1) ** (2 / ro ** 4) * 0.04 / ro ** 2 * lit
    refl = 0.02 * (1 - ro) * (0.5 + 0.5 * np.sign(M[:, 2] * 2 * (M @ R[2]) - R[2][2]))
    c3 = col * (dif[:, None] * np.array([2.3, 2.2, 2.05]) + amb[:, None] * orm[:, 0:1] * np.array([0.62, 0.68, 0.78])) + (spc + refl)[:, None]
    out = np.zeros((H, W, 3))
    out[:] = np.asarray(bg) ** 2.2
    out[hit] = c3
    out = cv2.resize(out, size, interpolation=cv2.INTER_AREA)
    out = out * 0.62
    out = out * (1 + out / 6) / (1 + out * 0.75)
    return np.clip(out, 0, 1) ** (1 / 2.2)


def load(path):
    z = np.load(path)
    d = {k: z[k] for k in ("v", "n", "uv", "f", "m", "W")}
    meta = json.loads(str(z["meta"]))
    b = meta["tex"][0]
    rd = lambda s: cv2.imread(b + s, cv2.IMREAD_UNCHANGED).astype(np.float32) / 255  # noqa: E731
    c = rd("_BaseColor.png")
    return d, dict(c=c[..., 2::-1].copy(), a=c[..., 3].astype(np.float64).copy(), n=rd("_Normal.png")[..., ::-1].copy(), o=rd("_ORM.png")[..., ::-1].copy()), meta


def sheet(path, out, views, size=(900, 900), cols=3, **k):
    d, tex, _ = load(path)
    im = [render(d, tex, v, size, **k) for v in views]
    while len(im) % cols:
        im.append(np.zeros_like(im[0]))
    o = np.concatenate([np.concatenate(im[i:i + cols], 1) for i in range(0, len(im), cols)], 0)
    cv2.imwrite(out, (o[:, :, ::-1] * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])


if __name__ == "__main__":
    V, a = [], sys.argv[3:]
    while a:
        if a[0] == "--view":
            V.append([float(x) for x in a[1].split(",")])
        a = a[2:]
    sheet(sys.argv[1], sys.argv[2], V or [[90, 5], [0, 5], [45, 15]])

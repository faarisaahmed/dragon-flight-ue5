"""A kittiwake's nest, laid stem by stem: dry grass and seaweed trodden into mud, bleached and whitewashed on the outside, over a matted core."""
import os

import cv2
import numpy as np

from scanbake import noise, smooth, srgb, unit
from scanbirds import PAINT, PREP, W, join

TOP, RIM = 0.150, 0.128                                                          # height of the rim, its radius (m)


def shape(t, a):
    """The mound: t 0 (under it) .. 0.62 (rim) .. 1 (middle of the cup)."""
    T = np.array([0, 0.08, 0.20, 0.34, 0.48, 0.58, 0.64, 0.72, 0.84, 1.0])
    r = np.interp(t, T, [0.0, 0.085, 0.112, 0.128, 0.139, 0.137, 0.122, 0.092, 0.055, 0.0])
    z = np.interp(t, T, [0.004, 0.0, 0.030, 0.070, 0.112, 0.140, 0.150, 0.132, 0.112, 0.106])
    w = 1 + 0.07 * np.sin(2 * a + 0.6) + 0.045 * np.sin(3 * a + 2.1) + 0.03 * np.sin(5 * a)
    z = z + (0.008 * np.sin(2 * a + 1.0) + 0.005 * np.sin(5 * a + 0.4)) * smooth(0.25, 0.5, t) * smooth(0.9, 0.7, t)
    p = np.stack([r * w * np.cos(a) * 1.08, r * w * np.sin(a), z], -1)
    return p


def frame(t, a, e=1e-3):
    p = shape(t, a)
    d1 = unit(shape(np.clip(t + e, 0, 1), a) - shape(np.clip(t - e, 0, 1), a))
    d2 = np.stack([-np.sin(a), np.cos(a), 0 * a], -1)
    n = unit(np.cross(d2, d1))
    return p, d1, d2, n * np.sign((n * (p - [0, 0, 0.06])).sum(-1, keepdims=True) * np.where(t < 0.62, 1, -1)[..., None] + 1e-9)


def textures(base, rng):
    """Left: 128 stems side by side, root at the bottom. Right: the mat of mud and chopped weed between them."""
    S = 2048
    c, h, r = np.zeros((S, S, 3)), np.zeros((S, S)), np.full((S, S), 0.82)
    cols = np.array([(0.50, 0.40, 0.235), (0.60, 0.50, 0.32), (0.42, 0.30, 0.165), (0.30, 0.20, 0.11), (0.66, 0.62, 0.52), (0.72, 0.70, 0.64), (0.23, 0.165, 0.10), (0.35, 0.325, 0.18)])
    share = [0.24, 0.17, 0.17, 0.11, 0.12, 0.07, 0.07, 0.05]
    kind = np.sort(rng.choice(8, 128, p=share))
    v = np.linspace(0, 1, S)[:, None]
    for i in range(128):
        x = np.linspace(-1, 1, 8)[None]
        y = cv2.GaussianBlur(rng.normal(size=(S, 8)), (0, 0), sigmaX=1.0, sigmaY=22) * 14
        y2 = cv2.GaussianBlur(rng.normal(size=(S, 1)), (0, 0), sigmaX=0.01, sigmaY=90)
        y2 = y2 / np.abs(y2).max()
        q = cols[kind[i]] * rng.uniform(0.75, 1.2) * (1 + 0.12 * np.clip(y, -2, 2) + 0.40 * y2)[..., None]
        node = np.exp(-((v - rng.uniform(0.2, 0.8)) / 0.004) ** 2)
        q = q * (1 - 0.45 * node[..., None])
        d = smooth(0.35, 0.75, y2 + 0.5 * rng.uniform(-1, 1))[..., None] * (kind[i] != 6)     # dried droppings on it
        q = q * (1 - 0.7 * d) + np.array([0.70, 0.69, 0.64]) * 0.7 * d
        c[:, i * 8:i * 8 + 8], h[:, i * 8:i * 8 + 8] = q, 0.25 * y + 0.6 * (1 - x ** 2)
        r[:, i * 8:i * 8 + 8] = 0.72 + 0.12 * d[..., 0]
    g = lambda s, k: cv2.GaussianBlur(np.random.default_rng(k).normal(size=(S, S // 2)), (0, 0), s) * s * 3.5  # noqa: E731
    m = np.array([0.135, 0.098, 0.062]) * (1 + 0.25 * g(3, 1) + 0.25 * g(20, 2))[..., None]
    hm = 1.4 * g(6, 3) + 0.7 * g(2, 4)
    for i in range(16000):                                                        # chopped stems trodden in
        a, l = rng.uniform(0, np.pi), rng.uniform(12, 70)
        p = rng.uniform(0, [S // 2, S])
        q = p + np.array([np.cos(a), np.sin(a)]) * l
        k = cols[rng.choice(8, p=share)] * rng.uniform(0.35, 0.95) * (0.35 + 0.65 * i / 16000)
        cv2.line(m, tuple(int(x) for x in p), tuple(int(x) for x in q), tuple(float(x) for x in k), int(rng.integers(2, 5)), cv2.LINE_AA)
        cv2.line(hm, tuple(int(x) for x in p), tuple(int(x) for x in q), float(1 + 2.5 * i / 16000), int(rng.integers(2, 5)), cv2.LINE_AA)
    c[:, S // 2:], h[:, S // 2:] = m, cv2.GaussianBlur(hm, (0, 0), 0.8)
    gx, gy = cv2.Sobel(h, cv2.CV_64F, 1, 0, ksize=3) / 8, cv2.Sobel(h, cv2.CV_64F, 0, 1, ksize=3) / 8
    n = unit(np.stack([-gx * 0.9, gy * 0.9, np.ones_like(gx)], -1)) * 0.5 + 0.5
    ao = np.ones((S, S))
    ao[:, S // 2:] = np.clip(0.55 + 0.2 * h[:, S // 2:], 0.35, 1)
    put = lambda s, im: cv2.imwrite(base + s, (np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8)[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 6])  # noqa: E731
    put("_BaseColor.png", srgb(np.clip(c, 0.03, 0.75))), put("_Normal.png", n), put("_ORM.png", np.stack([ao, r, 0 * r], -1))
    return kind


def nest(name="kittiwake_nest", count=7400):
    rng = np.random.default_rng(12)
    base = os.path.join(W, name)
    kind = textures(base, rng)
    # core
    nt, na = 70, 150
    t, a = np.meshgrid(np.linspace(0, 1, nt), np.linspace(0, 2 * np.pi, na + 1), indexing="ij")
    p, _, _, n = frame(t.ravel(), a.ravel())
    d = noise(p.astype(np.float32), 0.016, 5, 3) - 0.5
    d2 = noise(p.astype(np.float32), 0.045, 6, 2) - 0.5
    p = p + n * (0.010 * d + 0.014 * d2 - 0.003)[:, None]
    q = np.arange(nt * (na + 1)).reshape(nt, na + 1)
    A_, B_, C_, D_ = q[:-1, :-1].ravel(), q[:-1, 1:].ravel(), q[1:, 1:].ravel(), q[1:, :-1].ravel()
    F = np.concatenate([np.stack([A_, B_, C_], 1), np.stack([A_, C_, D_], 1)])
    fn = np.cross(p[F[:, 1]] - p[F[:, 0]], p[F[:, 2]] - p[F[:, 0]])
    if (fn * n[F].mean(1)).sum() < 0:
        F, fn = F[:, ::-1], -fn
    N = np.zeros_like(p)
    for i in range(3):
        np.add.at(N, F[:, i], fn)
    N = N.reshape(nt, na + 1, 3)
    N[:, 0] += N[:, -1]
    N[:, -1] = N[:, 0]
    out = [(p, unit(N.reshape(-1, 3)), np.stack([0.502 + 0.496 * a.ravel() / (2 * np.pi), 0.002 + 0.996 * t.ravel()], -1), F)]
    # stems
    K = 7
    t0 = np.where(rng.random(count) < 0.32, rng.uniform(0.52, 0.72, count), np.where(rng.random(count) < 0.8, rng.uniform(0.05, 0.58, count) ** 0.9, rng.uniform(0.72, 0.99, count)))
    a0 = rng.uniform(0, 2 * np.pi, count)
    layer = np.linspace(0, 1, count)                                             # laid from the inside outwards
    L = rng.gamma(5.0, 0.0165, count).clip(0.03, 0.20) * np.where(t0 > 0.75, 0.6, 1)
    rim = smooth(0.42, 0.60, t0)
    th = np.where(rng.random(count) < 0.35 + 0.5 * rim, rng.normal(0, 0.35, count), rng.normal(-np.pi / 2, 0.55, count))      # round the rim, or hanging down the side
    curl = rng.normal(0, 7.0, count) * (0.6 + 0.8 * rng.random(count))
    r = rng.uniform(0.00035, 0.00085, count) * np.where(rng.random(count) < 0.10, 1.8, 1)
    P, NN = np.zeros((count, K, 3)), np.zeros((count, K, 3))
    tt, aa = t0.copy(), a0.copy()
    ds = L / (K - 1)
    lift = 0.0005 + 0.010 * layer * rng.random(count)
    free = np.where(rng.random(count) < 0.16, rng.uniform(0.010, 0.035, count), rng.uniform(0, 0.005, count))              # loose ends stand off
    drop = np.where((th < -0.8) & (t0 < 0.5) & (rng.random(count) < 0.22), 1.0, 0.0)
    bump = rng.uniform(0, 6.28, (count, 2))
    pos = None
    for k in range(K):
        s = k / (K - 1)
        p, d1, d2, n = frame(tt, aa)
        off = lift + 0.0022 * np.sin(bump[:, 0] + s * 9) + free * s ** 2.2
        q = p + n * off[:, None]
        if pos is not None and drop.any():                                       # hangs free
            w = (drop * smooth(0.35, 0.7, s))[:, None]
            g = pos + unit(np.stack([0.25 * n[:, 0], 0.25 * n[:, 1], -np.ones(count)], -1) + 0.25 * np.sin(bump[:, :1] + s * 5) * d2) * ds[:, None]
            q = q * (1 - w) + g * w
        P[:, k], NN[:, k], pos = q, n, q
        g = th + curl * (s - 0.5) * L * 3
        e = 1e-3
        k1 = np.linalg.norm(shape(np.clip(tt + e, 0, 1), aa) - shape(np.clip(tt - e, 0, 1), aa), axis=1) / (2 * e)
        ra = np.maximum(np.linalg.norm(p[:, :2], axis=1), 0.02)
        tt = np.clip(tt + np.sin(g) * ds / np.maximum(k1, 0.05), 0.02, 0.98)
        aa = aa + np.cos(g) * ds / ra
    P[..., 2] = np.maximum(P[..., 2], np.where(drop[:, None] > 0, -0.05, 0.001))
    T = unit(np.gradient(P, axis=1))
    U = unit(np.cross(T, NN))
    O = np.cross(U, T)
    ph = np.array([np.pi / 2, np.pi / 2 + 2 * np.pi / 3, np.pi / 2 + 4 * np.pi / 3, np.pi / 2 + 2 * np.pi])
    prof = np.interp(np.linspace(0, 1, K), [0, 0.05, 0.6, 1], [0.7, 1, 0.9, 0.25])
    flat = rng.uniform(0.35, 0.9, count)
    ring = U[:, :, None] * np.cos(ph)[None, None, :, None] * 1.35 + O[:, :, None] * (np.sin(ph)[None, None, :] * flat[:, None, None])[..., None]
    V = P[:, :, None] + ring * (r[:, None] * prof)[:, :, None, None]
    Nn = unit(U[:, :, None] * np.cos(ph)[None, None, :, None] + O[:, :, None] * (np.sin(ph)[None, None, :] / flat[:, None, None])[..., None])
    # colour: dark and brown underneath, straw above, bleached and whitewashed on the outer side
    out_ = smooth(0.62, 0.30, t0) * (0.6 + 0.4 * np.sin(3 * a0 + 1))
    pale = np.clip(0.42 * layer + 0.30 * out_ * layer + 0.10 * rng.random(count) - 0.10, 0, 1)
    dark = 0.95 * (1 - layer) ** 0.6
    u_ = rng.random(count)
    grp = np.where(u_ < dark, rng.choice([2, 3, 6, 7], count, p=[0.35, 0.3, 0.25, 0.1]), np.where(rng.random(count) < pale, rng.choice([4, 5, 1], count, p=[0.5, 0.25, 0.25]), rng.choice([0, 1, 2, 7], count, p=[0.45, 0.3, 0.2, 0.05])))
    pool = {g: np.nonzero(kind == g)[0] for g in range(8)}
    sw = np.array([rng.choice(pool[g]) if len(pool[g]) else 0 for g in grp])
    uv = np.zeros((count, K, 4, 2))
    uv[..., 0] = (sw[:, None, None] * 8 + 0.7 + np.linspace(0, 6.6, 4)[None, None]) / 2048
    v0 = rng.uniform(0, 0.6, count)
    uv[..., 1] = (v0[:, None] + np.linspace(0, 0.38, K)[None])[..., None]
    i = np.arange(count * K * 4).reshape(count, K, 4)
    A_, B_, C_, D_ = i[:, :-1, :-1].ravel(), i[:, :-1, 1:].ravel(), i[:, 1:, 1:].ravel(), i[:, 1:, :-1].ravel()
    F = np.concatenate([np.stack([A_, B_, C_], 1), np.stack([A_, C_, D_], 1)])
    V, Nn = V.reshape(-1, 3), Nn.reshape(-1, 3)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    if (fn * Nn[F].mean(1)).sum() < 0:
        F = F[:, ::-1]
    out.append((V, Nn, uv.reshape(-1, 2), F))
    join(base + ".npz", [(*o, name, base) for o in out])


PREP["kittiwake_nest"], PAINT["kittiwake_nest"] = None, nest

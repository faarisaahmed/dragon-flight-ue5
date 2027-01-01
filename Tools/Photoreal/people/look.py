"""Corrections of the look that were found on the finished people (called by tex.py): one place, per map."""
import numpy as np
from scipy import ndimage as ND

_EYE = {}


def _near_eye(P, S):
    """Per texel of the head map: metres to the nearer eyeball's middle, and a cheek patch (row, column) below it."""
    from rast import raster
    b, e = P["body"], P["eyes"]; x = b["x"].astype(float); m = b["mi"] == 0; F, uv = b["F"][m], b["uv"][m]
    n = len(uv); q = np.zeros((n * 3, 3)); q[:, 0] = uv.reshape(-1, 2)[:, 0] * S; q[:, 1] = (1 - uv.reshape(-1, 2)[:, 1]) * S
    t, ba, _ = raster(q, np.arange(n * 3).reshape(-1, 3).astype(np.int64), S, S)
    ba = np.concatenate([ba, 1 - ba.sum(2, keepdims=True)], 2)
    ball = e["x"][np.unique(e["F"][e["mi"] == 0])].astype(float); d = np.full((S, S), 9.0); r = t >= 0
    X = np.einsum("nk,nkj->nj", ba[r], x[F[t[r]]]); D = np.full(len(X), 9.0); at = []
    for sgn in (1, -1):
        g = ball[ball[:, 0] * sgn > 0]; c = np.array([0.5 * (g[:, 0].min() + g[:, 0].max()), g[:, 1].min() + 0.0118, 0.5 * (g[:, 2].min() + g[:, 2].max())]); D = np.minimum(D, np.linalg.norm(X - c, axis=1))
        k = np.argmin(np.linalg.norm(X - (c + [0.012 * sgn, -0.006, -0.042]), axis=1)); at.append((np.nonzero(r)[0][k], np.nonzero(r)[1][k]))
    d[r] = D
    return d, at


def skin(cid, kind, head, body, S, P):
    """Pores and fine lines of the cheek carried on over the smooth skin round the eyes, which was too even; a little shadow and blood in it."""
    if kind == "Scatter":
        return head, body
    if S not in _EYE:
        _EYE.clear(); _EYE[S] = _near_eye(P, S)
    d, at = _EYE[S]; w = np.clip((0.034 - d) / 0.010, 0, 1) * np.clip((d - 0.0128) / 0.003, 0, 1); a = head.astype(np.float32); k = int(S * 0.045)
    ys, xs = np.nonzero(w > 0); y0, y1 = ys.min(), ys.max() + 1
    for i, (r, c) in enumerate(at):
        s_ = slice(max(xs.min(), 0), S // 2) if (c < S // 2) else slice(S // 2, xs.max() + 1); p = a[r - k:r + k, c - k:c + k]
        hp = p - ND.gaussian_filter(p, (S / 420, S / 420, 0)); hp = np.concatenate([hp, hp[::-1]], 0); hp = np.concatenate([hp, hp[:, ::-1]], 1)
        yy, xx = np.arange(y0, y1) % hp.shape[0], np.arange(s_.start, s_.stop) % hp.shape[1]; q = hp[yy][:, xx]; m = w[y0:y1, s_][..., None]
        if kind == "Normal":
            q = q * [1, 1, 0]
        a[y0:y1, s_] += q * m * dict(BaseColor=0.9, Normal=1.15, ORM=0.8)[kind]
    if kind == "BaseColor":
        n = ND.gaussian_filter(np.random.default_rng(3).standard_normal((S // 8, S // 8)), 3); n = ND.zoom(n / n.std(), 8, order=1)[:S, :S]
        a *= 1 - (w * (0.045 + 0.03 * n))[..., None] * np.array([0.7, 1.15, 1.0])
    if kind == "ORM":                                                       # weather and grease: the T of brow, nose and cheekbones a little shinier than the scan
        a[..., 1] *= 0.94
    return np.clip(a, 0, 255).astype(np.uint8), body


IRIS = {"tiund_lagleader": (0.47, 0.50, 0.50), "tiund_netthrower": (0.38, 0.47, 0.54), "tiund_thrownetter": (0.44, 0.34, 0.21), "tiund_hornman": (0.44, 0.46, 0.35), "tiund_smokeman": (0.34, 0.23, 0.15),
        "tiund_watch": (0.42, 0.47, 0.38), "islander_woman": (0.40, 0.49, 0.47), "islander_gaelwoman": (0.43, 0.37, 0.24), "islander_oldman": (0.53, 0.57, 0.58)}          # nine pairs of eyes, not four times the same blue


def eye(cid, a):
    """Whites less white, darker into the corners and up under the lid (v up; the iris is the disc in the middle)."""
    S = a.shape[0]; y, x = np.mgrid[0:S, 0:S] / (S - 1) - 0.5; r = np.hypot(x, y); white = np.clip((r - 0.225) / 0.03, 0, 1)
    k = 1 - white * (0.13 + 0.20 * np.clip((np.abs(x) - 0.27) / 0.2, 0, 1)) - 0.30 * np.clip((-y - 0.06) / 0.16, 0, 1) * (1 - 0.4 * white)
    a = a.astype(np.float32); L = a @ np.array([0.3, 0.55, 0.15], np.float32); t = np.array(IRIS[cid], np.float32); t = t / (t @ np.array([0.3, 0.55, 0.15])); t = 0.45 * t + 0.55; w = (0.88 * np.clip((0.250 - r) / 0.012, 0, 1))[..., None]
    a = a * (1 - w) + (L[..., None] * t) * w
    f = np.clip((r - 0.185) / 0.062, 0, 1); rim = f * f * (3 - 2 * f) * np.clip((0.262 - r) / 0.012, 0, 1); lid = np.clip((-y + 0.02) / 0.20, 0, 1) ** 1.3; a = a * (1 - 0.62 * rim - 0.0 * f)[..., None] * (1 - 0.50 * lid * (1 - white))[..., None] * np.where(r < 0.255, 0.86, 1.0)[..., None]          # dark rim of the iris, and the shadow of the upper lid on its upper third
    return np.clip(a * k[..., None] * (1 - white[..., None] * np.array([0, 0.012, 0.03])), 0, 255).astype(np.uint8)


def hair(cid, k, a):
    """No head has one colour: every strand of the atlas (20 in a row) a little lighter or darker, redder or greyer, the ends bleached by sun and salt."""
    if k not in ("hair", "beard"):
        return a
    h, w = a.shape[:2]; rng = np.random.default_rng(sum(map(ord, cid + k))); n = 160; f = np.repeat(rng.normal(0, 0.11, n), w // n + 1)[:w]; f = ND.gaussian_filter1d(f, w / 1400) + np.repeat(rng.normal(0, 0.09, 20), w // 20 + 1)[:w]; r = ND.gaussian_filter1d(np.repeat(rng.normal(0, 0.035, n), w // n + 1)[:w], w / 1400)
    end = np.linspace(0, 1, h)[:, None] ** 2 * 0.10; q = a.astype(np.float32); q[..., :3] *= ((1 + np.clip(f, -0.24, 0.26))[None] + end)[..., None] * np.stack([1 + r, 1 + 0 * r, 1 - r], 1)[None]; q[..., :3] = np.clip(q[..., :3], 0, 255); return q.round().astype(np.uint8)

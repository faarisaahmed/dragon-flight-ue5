"""Round three: brows of real, thin hairs. geometry(): the strips of the old brow become narrow ones with one or two hairs each (cull.py calls it before the
expression moves the face). texture(): their own small sheet of hairs, 0.07 mm thick and pointed. on_skin(): the short hairs and the shade between them, painted
into the skin where the brow grows, so that the brow stays a soft shape when the strips are too small to be drawn."""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ND
from scipy.spatial import cKDTree

# colour of the hair (sRGB), share of grey hairs, how many of the old strips stay, how dark the skin between them is
WHO = {"tiund_lagleader": ((0.25, 0.19, 0.145), 0.12, 1.0, 0.23), "tiund_netthrower": ((0.47, 0.30, 0.185), 0.0, 0.9, 0.18), "tiund_thrownetter": ((0.215, 0.16, 0.12), 0.0, 1.0, 0.24),
       "tiund_hornman": ((0.36, 0.305, 0.255), 0.25, 1.0, 0.18), "tiund_smokeman": ((0.18, 0.14, 0.115), 0.0, 1.0, 0.24), "tiund_watch": ((0.385, 0.285, 0.19), 0.0, 0.8, 0.16),
       "islander_woman": ((0.43, 0.325, 0.22), 0.0, 0.75, 0.18), "islander_gaelwoman": ((0.255, 0.19, 0.145), 0.03, 0.75, 0.19), "islander_oldman": ((0.60, 0.565, 0.51), 0.6, 1.0, 0.08)}
NC = 8


def geometry(cid, p):
    rng = np.random.default_rng(sum(map(ord, cid)) + 5); n = len(p["x"]) // 8; x = p["x"].reshape(n, 8, 3).astype(float); c = 0.5 * (x[:, 0::2] + x[:, 1::2]); r0 = np.abs(c[:, 0, 0]); keep = np.nonzero(rng.random(n) < WHO[cid][2] * (0.4 + 0.6 * np.clip((r0 - np.percentile(r0, 1)) / 0.012, 0, 1)))[0]
    lone = cKDTree(c[:, 0]).query(c[keep, 0], k=min(6, n))[0][:, -1]; r1 = r0[keep]; keep = keep[(lone < 2.2 * np.median(lone)) & (r1 > np.percentile(r0, 3))]          # no single dark strokes beside the brow
    ax = c[:, 3] - c[:, 0]; L = np.linalg.norm(ax, axis=1, keepdims=True); t = ax / np.maximum(L, 1e-9); w = x[:, 1] - x[:, 0]; w -= (w * t).sum(1, keepdims=True) * t; w /= np.maximum(np.linalg.norm(w, axis=1, keepdims=True), 1e-9)
    X, U, src = [], [], []; most = 430; per = max(1, int(np.ceil(most / max(len(keep), 1)))); per = min(per, 3); keep = keep if len(keep) * per <= most else rng.permutation(keep)[: most // per]
    for k in range(per):
        i = keep; m = len(i); along, side = rng.normal(0, 0.0011 + 0.0010 * (k > 0), (m, 1)), rng.normal(0, 0.0010 + 0.0009 * (k > 0), (m, 1)); q = c[i] + (t[i] * along + w[i] * side)[:, None]; s = rng.uniform(0.62, 1.0, m)[:, None, None]; q = q[:, :1] + (q - q[:, :1]) * s
        a = rng.normal(0, 0.10, m)[:, None, None]; r = np.linspace(0, 1, 4)[None, :, None]; q = q + w[i][:, None] * a * r ** 1.5 * L[i][:, None] * s; h = 0.00055 * np.sign(rng.random(m) - 0.5)[:, None, None]; e = np.stack([q - w[i][:, None] * h, q + w[i][:, None] * h], 2); X.append(e.reshape(m, 8, 3))
        cell = rng.integers(0, NC, m); v = np.repeat(1 - np.linspace(0, 1, 4), 2); u = (cell[:, None] + np.tile([0.03, 0.97], 4)) / NC; U.append(np.stack([u, np.tile(v, (m, 1))], 2)); src.append(i)
    X, U, src = np.concatenate(X), np.concatenate(U), np.concatenate(src); m = len(X); T = np.array([[2 * j + a for a in q] for j in range(3) for q in ((0, 1, 3), (0, 3, 2))]); F = (T[None] + 8 * np.arange(m)[:, None, None]).reshape(-1, 3)
    out = dict(p); own = np.zeros(len(p["x"]), int); f0 = np.zeros(n, int); f0[p["F"][:, 0] // 8] = np.arange(len(p["F"])); old = (src[:, None] * 8 + np.arange(8)).ravel(); nr = np.zeros((len(p["x"]), 3)); u2 = np.zeros((len(p["x"]), 2)); col = np.ones((len(p["x"]), 4))
    for j in range(3):
        nr[p["F"][:, j]] = p["N"][:, j]; u2[p["F"][:, j]] = p["uv2"][:, j]; col[p["F"][:, j]] = p["col"][:, j]
    out.update(x=X.reshape(-1, 3).astype(np.float32), F=F.astype(np.int32), W=p["W"][old], uv=U.reshape(-1, 2)[F].astype(np.float32), N=nr[old][F].astype(np.float32), uv2=u2[old][F].astype(np.float32), col=col[old][F].astype(np.float32), mi=np.full(len(F), p["mi"][0], p["mi"].dtype))
    for k, v in p.items():
        if k not in out or k in ("x", "F", "W", "uv", "N", "uv2", "col", "mi"):
            continue
        if isinstance(v, np.ndarray) and v.ndim and len(v) == len(p["x"]):
            out[k] = v[old]
    return out


def tone(cid, rng):
    c, grey, _, _ = WHO[cid]; c = np.array(c) * rng.uniform(0.80, 1.18) * (1 + rng.normal(0, 0.03, 3)); return np.clip(np.array([0.66, 0.64, 0.60]) * rng.uniform(0.85, 1.1) if rng.random() < grey else c, 0, 1)


def texture(cid, W=1024, H=512):
    rng = np.random.default_rng(sum(map(ord, cid)) + 9); s = 3; w = W // NC; img = Image.new("RGB", (W * s, H * s), tuple(int(255 * v) for v in WHO[cid][0])); al = Image.new("L", (W * s, H * s), 0); dc, da = ImageDraw.Draw(img), ImageDraw.Draw(al)
    for k in range(NC):
        for j in range(1 + (k % 3 == 0)):
            c = tone(cid, rng); x0 = (k + rng.uniform(0.38, 0.62) + 0.2 * j) * w; b1, b2, ph = rng.normal(0, 0.10) * w, rng.normal(0, 0.05) * w, rng.uniform(0, 6); th = rng.uniform(7.5, 10); e = rng.uniform(0.80, 0.97)
            for t in np.linspace(0, 1, 260):
                x = x0 + b1 * t * t + b2 * np.sin(3 * t + ph); y = (0.01 + e * t * 0.97) * H; r = 0.5 * th * (0.75 + 0.35 * np.sin(np.pi * min(t * 1.4, 1))) * (1 - max(t - 0.35, 0) / 0.65) ** 0.8; f = 1.0 - 0.18 * t; q = [(x - r) * s, (y - 2) * s, (x + r) * s, (y + 2) * s]
                da.rectangle(q, fill=255); dc.rectangle([q[0] - 9, q[1], q[2] + 9, q[3]], fill=tuple(int(255 * v * f) for v in c))
    a = np.asarray(al.resize((W, H), Image.BOX)); return np.dstack([np.asarray(img.resize((W, H), Image.BOX)), a])


def on_skin(cid, a, P):
    """a: BaseColor of the head (h, w, 3)."""
    from rast import raster
    S = a.shape[0]; b, p = P["body"], P["brows"]; m = b["mi"] == 0; F, uv = b["F"][m], b["uv"][m].astype(float); x = b["x"].astype(float); vu = np.zeros((len(x), 2)); vu[F.ravel()] = uv.reshape(-1, 2); used = np.unique(F); tr = cKDTree(x[used]); rng = np.random.default_rng(sum(map(ord, cid)))
    cards = p["x"].reshape(-1, 8, 3).astype(float); c = 0.5 * (cards[:, 0::2] + cards[:, 1::2]); c = np.concatenate([c, c + rng.normal(0, 0.0009, (len(c), 1, 3))])
    d, j = tr.query(c.reshape(-1, 3), k=4); near = used[j]; w = 1 / (d + 2e-4) ** 2; w /= w.sum(1, keepdims=True); g = vu[near]; spread = np.abs(g - g[:, :1]).max((1, 2)) < 0.03          # a little linear map from the skin round it: smooth from point to point
    q = (g * w[..., None]).sum(1); dx = c.reshape(-1, 3) - (x[near] * w[..., None]).sum(1); A = x[near] - x[near].mean(1, keepdims=True); Bm = g - g.mean(1, keepdims=True); M = np.linalg.pinv(A, rcond=0.05) @ Bm; q = q + np.einsum("ni,nij->nj", dx, M); q = q.reshape(-1, 4, 2); ok = spread.reshape(-1, 4).all(1) & (np.linalg.norm(q[:, 3] - q[:, 0], axis=1) < 0.06); q = np.column_stack([q[ok][..., :1].reshape(-1, 1) * S, (1 - q[ok][..., 1:].reshape(-1, 1)) * S]).reshape(-1, 4, 2)
    ends = c.reshape(-1, 4, 3)[ok][:, 0, 0]; inner = np.clip((np.abs(ends) - np.percentile(np.abs(ends), 1)) / 0.012, 0, 1)          # it starts thin at the nose
    lo, hi = np.floor(q.min((0, 1)) - 60).astype(int), np.ceil(q.max((0, 1)) + 60).astype(int); lo = np.maximum(lo, 0); hi = np.minimum(hi, S); w_, h_ = hi - lo; s = 4 if S >= 4096 else 6; al = Image.new("L", (w_ * s, h_ * s), 0); im = Image.new("RGB", (w_ * s, h_ * s), tuple(int(255 * v) for v in WHO[cid][0])); da, dc = ImageDraw.Draw(al), ImageDraw.Draw(im); px = np.median(np.linalg.norm(q[:, 3] - q[:, 0], axis=1)) / 6.0          # texels in a millimetre
    for h, z in zip((q - lo) * s, inner):
        t = np.linspace(0, rng.uniform(0.7, 1), 14); y = np.stack([np.interp(t, np.linspace(0, 1, 4), h[:, k]) for k in (0, 1)], 1); f = rng.uniform(0.45, 0.8) * (0.35 + 0.65 * z); col = tuple(int(255 * v) for v in tone(cid, rng) * 0.9)
        for u, v, k in zip(y[:-1], y[1:], t):
            wd = max(int(round(0.085 * px * s * (1 - 0.6 * k))), 1); da.line([*u, *v], fill=int(255 * f), width=wd); dc.line([*u, *v], fill=col, width=wd + 4)
    hair = np.asarray(al.resize((w_, h_), Image.BOX)).astype(float) / 255; col = np.asarray(im.resize((w_, h_), Image.BOX)).astype(float) / 255; sh = ND.gaussian_filter(hair, 0.55 * px); sh = np.clip(sh / max(np.percentile(sh[sh > 0.02], 90), 1e-6), 0, 1) ** 0.8; o = a[lo[1]:hi[1], lo[0]:hi[0], :3].astype(float) / 255; tint = np.array(WHO[cid][0]); tint = 0.6 * tint + 0.4 * o.reshape(-1, 3).mean(0) * 0.6; k = (WHO[cid][3] * sh)[..., None]; o = o * (1 - k) + tint * k; k = hair[..., None] * 0.85; o = o * (1 - k) + col * k
    a = a.copy(); a[lo[1]:hi[1], lo[0]:hi[0], :3] = np.clip(o * 255, 0, 255).astype(np.uint8); print(f"   brow on the skin: {len(q)} hairs, {px:.1f} texels in a millimetre", flush=True); return a

"""Step 1b (numpy, outfits venv): repairs of the clothes on the finished person, between gather and cull.   each.sh mend.py "<id> .."

<id>_g.npz -> <id>_m.npz, all three levels of detail. In the bind pose:
  fur      the square fur cards of hoods and capes go (the hide's own texture and the fringed rim carry them)
  relax    crushed and folded sleeves, armholes and collars are drawn smooth over the skin
  layers   every garment dives under the one above it: hood > cape > sash > jerkin/mail > coat > shift > skin
  collar   under a jerkin or mail nothing of the coat stands out of the neck; the linen shift is laid new on the skin with a clean edge and a slit
  cap      sits 11 mm lower with a leather lining, hair pressed flat under it, rivets are domes, the mail curtain is hung again (cloth with chain slack)
  patch    the badge lies on the sleeve; kerchiefs lie close at the brow
"""
import json
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
from body import Body, lbs, unlbs, vnormals  # noqa: E402

np.seterr(all="ignore")
TRI = ("F", "N", "uv", "uv2", "col", "mi", "part")
VEC = ("x", "W", "sit", "cower", "kneel_tend")
UP = ("hood", "cape", "cloak", "bandolier", "sash", "mask", "mail", "jerkin", "apron", "coat", "kirtle", "tunic", "shift")      # from the outside in


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


class Cloud:
    """A surface as dense points with smooth normals; signed distance and sideways distance of any point."""
    def __init__(s, x, F, step=0.004, ref=None):
        n = vnormals(x, F); P, N = [], []
        e = np.linalg.norm(x[F] - x[np.roll(F, 1, 1)], axis=2).max(1)
        for k in (1, 2, 3, 4, 6, 9, 14):
            m = (np.ceil(e / step) <= k) & (np.ceil(e / step) > (0 if k == 1 else last)) if k < 14 else np.ceil(e / step) > last
            last = k
            if not m.any():
                continue
            b = np.array([(i, j, k - i - j) for i in range(k + 1) for j in range(k + 1 - i)], float) / k
            P.append(np.einsum("bk,fkj->fbj", b, x[F[m]]).reshape(-1, 3)); N.append(np.einsum("bk,fkj->fbj", b, n[F[m]]).reshape(-1, 3))
        s.P, s.N = np.vstack(P), unit(np.vstack(N))
        if ref is not None:                                              # only the side that looks away from the body
            k = (s.N * ref.normal(s.P)).sum(1) > 0.15
            if k.mean() < 0.3:
                s.N = -s.N; k = (s.N * ref.normal(s.P)).sum(1) > 0.15
            s.P, s.N = s.P[k], s.N[k]
        s.t = cKDTree(s.P) if len(s.P) else None

    def normal(s, q):
        return s.N[s.t.query(q)[1]]

    def __call__(s, q, k=4):
        d, i = s.t.query(q, k=k); w = 1 / (d + 1e-4); w /= w.sum(1, keepdims=True)
        n = unit((s.N[i] * w[..., None]).sum(1)); p = (s.P[i] * w[..., None]).sum(1)
        h = ((q - p) * n).sum(1); return h, np.linalg.norm(q - p - n * h[:, None], axis=1), n


def join(c):
    c = [q for q in c if q.t is not None]
    if not c:
        return None
    o = Cloud.__new__(Cloud); o.P = np.vstack([q.P for q in c]); o.N = np.vstack([q.N for q in c]); o.t = cKDTree(o.P); return o


class O:
    """The clothes of one level of detail."""
    def __init__(s, d):
        s.d = d; s.names = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(d["parts"]))]; s.x0 = d["x"].copy()

    def f(s, n):
        return s.d["part"] == s.names.index(n) if n in s.names else np.zeros(len(s.d["F"]), bool)

    def has(s, n):
        return s.f(n).any()

    def v(s, n):
        return np.unique(s.d["F"][s.f(n)])

    def sub(s, n):
        v = s.v(n); m = np.full(len(s.d["x"]), -1); m[v] = np.arange(len(v)); return v, m[s.d["F"][s.f(n)]]

    def cloud(s, n, ref=None, step=0.004):
        v, F = s.sub(n); return Cloud(s.d["x"][v].astype(float), F, step, ref)

    def drop(s, m):
        for q in TRI:
            s.d[q] = s.d[q][~m]

    def add(s, n, x, F, N, uv, W, mi, col, uv2=None):
        d = s.d; o = len(d["x"])
        if n not in s.names:
            s.names.append(n); d["parts"] = np.array(json.dumps(s.names))
        d["x"] = np.vstack([d["x"], x.astype("f4")]); d["W"] = np.vstack([d["W"], W.astype("f4")]); s.x0 = np.vstack([s.x0, x])
        for k in ("sit", "cower", "kneel_tend"):
            if k in d:
                d[k] = np.vstack([d[k], np.zeros_like(x, "f4")])
        d["F"] = np.vstack([d["F"], (F + o).astype(d["F"].dtype)]); d["N"] = np.concatenate([d["N"], N.astype("f4")]); d["uv"] = np.concatenate([d["uv"], uv.astype("f4")])
        d["uv2"] = np.concatenate([d["uv2"], (uv if uv2 is None else uv2).astype("f4")]); d["col"] = np.concatenate([d["col"], np.tile(np.array(col, "f4"), (len(F), 3, 1))])
        d["mi"] = np.r_[d["mi"], np.full(len(F), mi, d["mi"].dtype)]; d["part"] = np.r_[d["part"], np.full(len(F), s.names.index(n), d["part"].dtype)]


def corner_normals(x, F, crease=62):
    fn = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); fu = unit(fn); vn = vnormals(x, F)
    N = vn[F]; bad = (N * fu[:, None]).sum(2) < np.cos(np.radians(crease)); N[bad] = np.repeat(fu[:, None], 3, 1)[bad]
    return N


def edges(F):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); u, c = np.unique(np.sort(e, 1), axis=0, return_counts=True); return u, c


def smooth(x, F, w, floor, lo, hi=None, rounds=60):
    """Laplace smoothing where w > 0, kept lo..hi above the floor cloud; a rim is only smoothed along itself."""
    u, c = edges(F); rim = np.zeros(len(x), bool); rim[u[c == 1]] = True
    k = (rim[u[:, 0]] == rim[u[:, 1]]) & ((c == 1) | ~rim[u[:, 0]]) | ~rim[u[:, 0]] | ~rim[u[:, 1]]
    a, b = u[k].T
    x = x.copy(); m = w > 0
    for r in range(rounds):
        s, n = np.zeros_like(x), np.zeros(len(x))
        for p, q in ((a, b), (b, a)):
            ok = ~rim[p] | rim[q]
            np.add.at(s, p[ok], x[q[ok]]); np.add.at(n, p[ok], 1)
        y = np.where(n[:, None] > 0, s / np.maximum(n, 1)[:, None], x); x[m] += (0.6 * w[m])[:, None] * (y - x)[m]
        if r % 4 == 3 or r > rounds - 3:
            h, l, nn = floor(x[m]); t = np.clip(h, lo, hi(x[m]) if callable(hi) else hi if hi is not None else 9); x[m] += nn * (t - h)[:, None]
    return x


def dilate(F, m, k):
    for _ in range(k):
        f = m[F].any(1); m = m.copy(); m[F[f].ravel()] = True
    return m


def under(x, F, top, gap, reach, sel=None, rounds=3, lat=0.006, slope=0.3):
    """Vertices (and the middles of their triangles) go gap below the cloud above them; beside its rim they come up again gently."""
    x = x.copy()
    for _ in range(rounds):
        h, l, n = top(x); lim = -gap + np.maximum(l - lat, 0) * slope
        m = (h > lim) & (h < reach) & (l < lat + 0.02)
        if sel is not None:
            m &= sel
        x[m] -= n[m] * (h - lim)[m][:, None]
        b = np.array([[1, 1, 1], [2, 2, 0], [0, 2, 2], [2, 0, 2], [4, 1, 1], [1, 4, 1], [1, 1, 4]], float); b /= b.sum(1, keepdims=True)
        q = np.einsum("bk,fkj->fbj", b, x[F]).reshape(-1, 3); h, l, n = top(q); lim = -gap * 0.6 + np.maximum(l - lat, 0) * slope; e = np.where((h < reach) & (l < lat + 0.004), h - lim, -1).reshape(-1, 7); i = e.argmax(1); r = np.arange(len(F))
        m = e[r, i] > 0; h, lim, n = h.reshape(-1, 7)[r, i], lim.reshape(-1, 7)[r, i], n.reshape(-1, 7, 3)[r, i]
        d = np.zeros_like(x)
        for j in range(3):
            i = F[m][:, j]; d[i] = np.where(np.linalg.norm(d[i], axis=1)[:, None] < (h - lim)[m][:, None], -n[m] * (h - lim)[m][:, None], d[i])
        if sel is not None:
            d[~sel] = 0
        x += d
    return x


def follow(o, host, moved, names):
    """Rolls, fringes and laces go with the cloth they sit on."""
    v = o.v(host)
    if not len(v):
        return
    t = cKDTree(o.x0[v]); D = o.d["x"][v] - o.x0[v]
    for n in names:
        if o.has(n):
            w = o.v(n); d, i = t.query(o.x0[w], k=3); q = 1 / (d + 1e-4); q /= q.sum(1, keepdims=True)
            o.d["x"][w] = o.x0[w] + (D[i] * q[..., None]).sum(1) * np.clip(2 - d[:, :1] / 0.012, 0, 1); o.x0[w] = o.d["x"][w]


# ---------------------------------------------------------------- collar

def rays(P, D, X, F, last=False):
    """Where each ray leaves the body (they start inside it): distance, triangle, barycentric weights."""
    a, e1, e2 = X[F[:, 0]], X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]
    T, I, U = np.full(len(P), np.nan), np.zeros(len(P), int), np.zeros((len(P), 2))
    for i, (p, d) in enumerate(zip(P, D)):
        h = np.cross(d, e2); det = (e1 * h).sum(1); s = p - a; u = (s * h).sum(1) / det; q = np.cross(s, e1); v = q @ d / det; t = (e2 * q).sum(1) / det
        ok = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 0) & (np.abs(det) > 1e-14)
        if ok.any():
            k = np.nonzero(ok)[0][(np.argmax if last else np.argmin)(t[ok])]; T[i], I[i], U[i] = t[k], k, (u[k], v[k])
    return T, I, U


def shift(B, P, lod, slit, rect):
    b = P["body"]; X, F, W = b["x"].astype(float), b["F"], b["W"]
    nk = B.H("neck_01"); zt = B.L["neck_z"]; cen = np.array([0, nk[1] + 0.012, zt - 0.165])
    c = X[F].mean(1); k = (np.linalg.norm(c - cen, axis=1) < 0.34) & (np.abs(c[:, 0]) < 0.24); Fk = F[k]
    n, m = ((112, 17), (44, 8), (20, 4))[lod]
    a = np.linspace(-np.pi, np.pi, 4001)                                                    # columns crowd at the slit
    w = np.cumsum(1 + 5 * np.exp(-(a / 0.2) ** 2)); a = np.interp((np.arange(n + 1)) / n, (w - w[0]) / (w[-1] - w[0]), a)
    dirs = lambda ph: np.stack([np.sin(a) * np.cos(ph), -np.cos(a) * np.cos(ph), np.sin(ph)], 1)
    front = np.exp(-(a / 0.85) ** 2); v = np.clip(1 - np.abs(a) / (0.13 if slit else 1), 0, 1) if slit else 0 * a
    zr = zt - 0.014 - 0.030 * front - slit * v ** 0.75
    top = np.full(n + 1, np.radians(60.0)); phs = np.linspace(np.radians(82), np.radians(-5), 60)
    Tm = np.stack([rays(np.tile(cen, (n + 1, 1)), dirs(np.full(n + 1, p)), X, Fk)[0] for p in phs], 1)
    Z = cen[2] + Tm * np.sin(phs)
    for i in range(n + 1):
        j = np.nonzero(Z[i] < zr[i])[0][0]; q = (Z[i, j - 1] - zr[i]) / (Z[i, j - 1] - Z[i, j]) if j else 0; top[i] = phs[j - 1] + (phs[j] - phs[j - 1]) * q if j else phs[0]
    top[0] = top[-1] = 0.5 * (top[0] + top[-1])
    rows, Ws = [], []
    ts = np.r_[0, 0.02, 0.05, 0.10, np.linspace(0.16, 1, m - 4)] if lod == 0 else np.linspace(0, 1, m)
    for s in ts:
        ph = top + (np.radians(2) - top) * s; t, i, u = rays(np.tile(cen, (n + 1, 1)), dirs(ph), X, Fk)
        t = np.where(np.isnan(t), np.nanmedian(t), t)
        g = np.exp(-((s - 0.10) / 0.2) ** 2) * (s > 0.01)
        off = 0.0032 + 0.0016 * (abs(s - 0.02) < 0.031) + g * 0.0011 * np.sin(34 * a + 3 * np.sin(3 * a)) + 0.0012 * np.sin(5 * a + 9 * s) * (s > 0.1) + 0.002 * s
        rows.append(cen + dirs(ph) * (t + off)[:, None]); f = Fk[i]
        Ws.append(W[f[:, 0]] * (1 - u.sum(1))[:, None] + W[f[:, 1]] * u[:, :1] + W[f[:, 2]] * u[:, 1:])
    lip = rows[0] + unit(cen - rows[0]) * 0.0042 + (rows[1] - rows[0]) * 0.25                          # the edge turned in against the skin
    rows, Ws, ts = [lip] + rows, [Ws[0]] + Ws, np.r_[-0.03, ts]
    for r in rows:
        r[0] = r[-1] = 0.5 * (r[0] + r[-1])
    x = np.stack(rows, 1).reshape(-1, 3); W = np.stack(Ws, 1).reshape(-1, W.shape[1]); R = len(rows)
    i, j = np.meshgrid(np.arange(n), np.arange(R - 1), indexing="ij"); q = (i * R + j).ravel()
    F = np.concatenate([np.stack([q, q + 1, q + R], 1), np.stack([q + 1, q + R + 1, q + R], 1)])
    if (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) * (x[F].mean(1) - cen)).sum() < 0:
        F = F[:, ::-1]
    x0, y0, rw, rh = rect; U = np.stack(np.meshgrid(np.linspace(0, 1, n + 1), np.clip(np.interp(ts, [-0.03, 1], [0, 1]), 0, 1), indexing="ij"), -1).reshape(-1, 2)
    uv = np.stack([x0 + rw * (0.02 + 0.96 * U[:, 0]), y0 + rh * (0.97 - 0.94 * U[:, 1])], 1)
    m2 = np.stack([U[:, 0] * 0.46, -U[:, 1] * 0.19], 1)
    # one ring of points at the seam: normals from the closed ring
    wd = np.arange(len(x)); wd[n * R:] = np.arange(R); N = vnormals(x, wd[F])[wd]
    return x, F, N[F], uv[F], W, m2[F]


def clean_box(uv, asp=1.0):
    """The largest box inside the triangles of a part's atlas pieces: plain cloth."""
    from PIL import Image, ImageDraw
    N = 512; im = Image.new("L", (N, N)); dr = ImageDraw.Draw(im)
    for t in uv:
        dr.polygon([(q[0] * N, (1 - q[1]) * N) for q in t], fill=1, outline=1)
    o = np.array(im) == 0; S = np.pad(np.cumsum(np.cumsum(o, 0), 1), ((1, 0), (1, 0)))
    for h in range(200, 4, -1):
        w = max(4, int(h * asp)); q = S[h:, w:] - S[:-h, w:] - S[h:, :-w] + S[:-h, :-w]
        if q.min() == 0:
            y, x = np.unravel_index(np.argmin(q), q.shape); return x / N, 1 - (y + h) / N, w / N, h / N


def sleeves(o, B, X, F, W, skin, over):
    """Where the sleeve was cut away under folds that are now smooth: cloth on the arm in its place."""
    n = vnormals(X, F); c = o.cloud("coat", skin, 0.005); k_ = skin(c.P)[0] > 0.001; c.P, c.N = c.P[k_], c.N[k_]; c.t = cKDTree(c.P); c2 = join([o.cloud(k, skin, 0.005) for k in (over, "cape", "guard_l", "guard_r") if k and o.has(k)])
    t = 0; uvc = o.d["uv"][o.f("coat")]; bx = clean_box(uvc); col = o.d["col"][o.f("coat")][0, 0]; mi = o.d["mi"][o.f("coat")][0]
    e1, e2 = o.d["x"][o.d["F"][o.f("coat")]][:, 1] - o.d["x"][o.d["F"][o.f("coat")]][:, 0], uvc[:, 1] - uvc[:, 0]; dens = np.median(np.linalg.norm(e2, axis=1) / np.maximum(np.linalg.norm(e1, axis=1), 1e-6))
    for s in "lr":
        a, b, h = B.H(f"upperarm_{s}"), B.H(f"lowerarm_{s}"), B.H(f"hand_{s}"); ax = unit(h - a); L = (h - a) @ ax; q = X[F].mean(1); z = (q - a) @ ax; r = np.linalg.norm(q - a - z[:, None] * ax, axis=1)
        m = (z > -0.10) & (z < L - 0.03) & (r < np.where(z < 0.03, 0.125, 0.085)) & (q[:, 2] < B.H("neck_01")[2] - 0.02); i = np.nonzero(m)[0]; p = q[i] + n[F[i]].mean(1) * 0.007
        gone = c.t.query(p)[0] > 0.011
        if c2 is not None:
            gone &= ~(c2.t.query(p)[0] < 0.006)
        f = np.zeros(len(F), bool); f[i[gone]] = True
        if f.sum() < 6:
            continue
        for _ in range(3):                                                  # the cloth reaches in under what is there
            v = np.zeros(len(X), bool); v[F[f].ravel()] = True; f = v[F].any(1) & m
        u, inv = np.unique(F[f], return_inverse=True); T = inv.reshape(-1, 3); y = X[u] + n[u] * 0.0065
        h_, l, nn = c(y); k = l < 0.006; y -= nn * (np.maximum(h_ + 0.0022, 0) * k)[:, None]
        ez = (X[u] - a) @ ax; w = X[u] - a - ez[:, None] * ax; g = unit(np.cross(ax, [0, 0, 1.0])); g2 = np.cross(ax, g); th = np.arctan2(w @ g2, w @ g) * 0.05
        tr = lambda t_, w_: np.abs(((t_ / w_) % 2) - 1)
        U = np.stack([th * dens, ez * dens], 1); U = np.stack([bx[0] + bx[2] * (0.03 + 0.94 * tr(U[:, 0], bx[2])), bx[1] + bx[3] * (0.03 + 0.94 * tr(U[:, 1], bx[3]))], 1)
        o.add("coat", y, T, corner_normals(y, T), U[T], W[u], mi, col, np.stack([th, ez], 1)[T]); t += len(T)
    return t


# ---------------------------------------------------------------- cap

def comps(F, n):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    return connected_components(coo_matrix((np.ones(len(F) * 2), (F[:, [0, 1]].ravel(), F[:, [1, 2]].ravel())), (n, n)), False)[1]


def rivets(o, lod):
    v, F = o.sub("cap_rivets"); x = o.d["x"][v].astype(float); f = np.nonzero(o.f("cap_rivets"))[0]; lab = comps(F, len(v)); cap = o.cloud("cap")
    X, T, N, U, W = [], [], [], [], []; o_ = 0; c = o.d["x"][o.v("cap")].mean(0)
    for l in np.unique(lab):
        q = x[lab == l]; p = q.mean(0); n = cap.normal(p[None])[0]; n = n * np.sign(n @ (p - c)); h, _, _ = cap(p[None]); p = p - n * h[0]
        r = 0.55 * np.linalg.norm((q - q.mean(0)) - ((q - q.mean(0)) @ n)[:, None] * n, axis=1).max() + 0.0013
        t = unit(np.cross(n, [0.3, 0.2, 0.9])); s = np.cross(n, t); k = 8; a = np.arange(k) * 2 * np.pi / k
        ring = lambda e, d=0: p + (np.cos(a + d)[:, None] * t + np.sin(a + d)[:, None] * s) * r * np.cos(e) + n * (r * 0.75 * np.sin(e) - 0.0004)
        nn = lambda e: unit((np.cos(a)[:, None] * t + np.sin(a)[:, None] * s) * np.cos(e) + n * (np.sin(e) + 0.15))
        X.append(np.vstack([ring(-0.1), ring(0.75), p + n * r * 0.75])); nr = np.vstack([nn(0.05), nn(0.75), n])
        i = np.arange(k); j = (i + 1) % k
        t_ = np.vstack([np.stack([i, j, i + k], 1), np.stack([j, j + k, i + k], 1), np.stack([i + k, j + k, np.full(k, 2 * k)], 1)])
        T.append(t_ + o_); N.append(nr[t_]); g = f[lab[F[:, 0]] == l][0]; U.append(np.tile(o.d["uv"][g].mean(0), (len(t_), 3, 1))); W.append(np.tile(o.d["W"][v[lab == l][0]], (2 * k + 1, 1))); o_ += 2 * k + 1
    o.drop(o.f("cap_rivets"))
    if lod == 0:
        T = np.vstack(T); x = np.vstack(X)
        if (np.cross(x[T[0, 1]] - x[T[0, 0]], x[T[0, 2]] - x[T[0, 0]]) * np.concatenate(N)[0].sum(0)).sum() < 0:
            T = T[:, ::-1]; N = [q[:, ::-1] for q in N]
        o.add("cap_rivets", x, T, np.concatenate(N), np.concatenate(U), np.vstack(W), 0, (0, 0, 0, 0))


def liner(o, B, P, lod):
    """A folded leather band between brow and iron."""
    b = P["body"]; X, F = b["x"].astype(float), b["F"]; k = X[F][:, :, 2].max(1) > B.H("head")[2]; Fk = F[k]
    c = o.d["x"][o.v("cap")]; hc = np.array([0, c[:, 1].mean(), 0]); az = np.arctan2(c[:, 0], -(c[:, 1] - hc[1])); n = (72, 36, 0)[lod]
    if not n:
        return
    a = np.linspace(-np.pi, np.pi, n + 1); rim = np.array([c[np.abs((az - t + np.pi) % (2 * np.pi) - np.pi) < 0.12][:, 2].min() for t in a]); rim[0] = rim[-1]
    rim = np.convolve(np.r_[rim[-6:-1], rim, rim[1:6]], np.ones(5) / 5, "same")[5:-5]
    D = np.stack([np.sin(a), -np.cos(a), 0 * a], 1); rows = []
    skin = lambda z: rays(np.stack([0 * a, 0 * a + hc[1], z], 1), D, X, Fk)[0]
    sm = lambda t: np.convolve(np.r_[t[-6:-1], np.nan_to_num(t, nan=np.nanmedian(t)), t[1:6]], np.ones(3) / 3, "same")[5:-5]
    z0 = rim - 0.0065 + 0.0008 * np.sin(7 * a); back = np.clip((np.abs(a) - 1.35) / 0.3, 0, 1); z0 = z0 + back * 0.012              # behind the temples it stays inside
    r = sm(skin(z0)); r1 = sm(skin(z0 + 0.006))
    for dz, dr in ((0.004, 0.0004), (0.0004, 0.0012), (0, 0.0030), (0.0016, 0.0046), (0.006, 0.0056), (0.016, 0.0075)):
        rad = (r if dz < 0.003 else np.maximum(r1, r - 0.004)) + dr; rows.append(np.stack([0 * a, 0 * a + hc[1], z0 + dz], 1) + D * rad[:, None])
    x = np.stack(rows, 1); x[0] = x[-1]; R = x.shape[1]; x = x.reshape(-1, 3)
    i, j = np.meshgrid(np.arange(n), np.arange(R - 1), indexing="ij"); q = (i * R + j).ravel(); F = np.concatenate([np.stack([q, q + R, q + 1], 1), np.stack([q + 1, q + R, q + R + 1], 1)])
    wd = np.arange(len(x)); wd[n * R:] = np.arange(R); N = vnormals(x, wd[F])[wd]
    if (N.reshape(n + 1, R, 3)[:, 3] * D).sum() < 0:
        F = F[:, ::-1]; N = -N
    u = o.d["uv"][o.f("belt")]; lo, hi = u.reshape(-1, 2).min(0), u.reshape(-1, 2).max(0)
    if (hi - lo).min() > 0.05:                                              # the belt is in several pieces: the longest box of one of them
        lab = comps(o.sub("belt")[1], len(o.v("belt")))[o.sub("belt")[1][:, 0]]; from_ = [u[np.linalg.norm(u.mean(1) - u[g].mean(0), axis=1) < 0.03] for g in range(0, len(u), 40)]; q_ = max(from_, key=len).reshape(-1, 2); lo, hi = q_.min(0), q_.max(0)
    la = int(np.argmax(hi - lo)); mid, half = 0.5 * (lo + hi), 0.5 * (hi - lo) * 0.7
    t = np.stack(np.meshgrid(np.abs((np.linspace(0, 6, n + 1) % 2) - 1) * 2 - 1, np.linspace(-1, 1, R), indexing="ij"), -1).reshape(-1, 2)
    uv = np.zeros((len(x), 2)); uv[:, la] = mid[la] + half[la] * t[:, 0]; uv[:, 1 - la] = mid[1 - la] + half[1 - la] * t[:, 1]
    W = np.zeros((len(x), len(B.bones))); W[:, B.bi["head"]] = 1
    o.add("cap_liner", x, F, N[F], uv[F], W, 0, (0, 0, 1, 0), np.stack([np.repeat(a * 0.09, R), np.tile(np.linspace(0, 0.03, R), n + 1)], 1)[F])


def hang(o, floor, cap, dt=1 / 60, rounds=420):
    """The mail curtain as chain: threads can go slack but not stretch, hangs from the rim, lies on neck and shoulders."""
    v, F = o.sub("aventail"); x = o.d["x"][v].astype(float); f = np.nonzero(o.f("aventail"))[0]
    u, c = edges(F); L = np.linalg.norm(x[u[:, 0]] - x[u[:, 1]], axis=1)
    zc = x[:, 2]; dcap, _ = cKDTree(cap.P).query(x); a = np.arctan2(x[:, 0], -(x[:, 1] - x[:, 1].mean()))
    pin = dcap < 0.016; print("     mail curtain:", len(v), "points,", int(pin.sum()), "on the rim")
    # points across each edge keep some distance: a soft fold, no crease
    y = x.copy(); vel = np.zeros_like(x); cx = np.array([0, x[:, 1].mean() * 0.4, 0])
    lo = 0.55 * L
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    G = coo_matrix((np.r_[L, L], (np.r_[u[:, 0], u[:, 1]], np.r_[u[:, 1], u[:, 0]])), (len(x),) * 2).tocsr(); pi = np.nonzero(pin)[0]
    far, _, src = dijkstra(G, indices=pi, min_only=True, return_predecessors=True); far = np.where(np.isfinite(far), far * 0.97, 0); src = np.where(src >= 0, src, 0)
    for it in range(rounds):
        k = 0.985 if it < rounds * 0.7 else 0.9
        vel = vel * k; vel[:, 2] -= 4.0 * dt; r = y - cx; r[:, 2] = 0; vel -= unit(r) * (0.9 * dt)
        y0 = y.copy(); y = y + vel * dt; y[pin] = x[pin]
        for _ in range(14):
            d = y[u[:, 1]] - y[u[:, 0]]; l = np.maximum(np.linalg.norm(d, axis=1), 1e-9); t = np.where(l > L, L, np.where(l < lo, lo, l)); w = np.where(pin, 0.0, 1.0); s = w[u[:, 0]] + w[u[:, 1]]
            q = d * ((l - t) / l / np.maximum(s, 1e-9))[:, None] * (s > 0)[:, None]; D = np.zeros_like(y); n = np.zeros(len(y))
            np.add.at(D, u[:, 0], q * w[u[:, 0]][:, None]); np.add.at(D, u[:, 1], -q * w[u[:, 1]][:, None]); np.add.at(n, u.ravel(), 1); y += D * (1.6 / np.maximum(n, 1))[:, None] * 1.6
        q = y - x[src]; l = np.linalg.norm(q, axis=1); y = np.where((l > far)[:, None] & ~pin[:, None], x[src] + q * (far / np.maximum(l, 1e-9))[:, None], y)
        h, l, nn = floor(y); m = (h < 0.0075) & ~pin; y[m] += nn[m] * (0.0075 - h[m])[:, None]
        s_, n_ = np.zeros_like(y), np.zeros(len(y)); np.add.at(s_, u[:, 0], y[u[:, 1]]); np.add.at(s_, u[:, 1], y[u[:, 0]]); np.add.at(n_, u.ravel(), 1); y[~pin] += 0.12 * (s_ / n_[:, None] - y)[~pin]
        vel = (y - y0) / dt; vel[m] *= 0.6
    o.d["x"][v] = y


def split4(o, n):
    """Every triangle of a part into four (flat): the curtain needs points to fall in folds."""
    f = np.nonzero(o.f(n))[0]; d = o.d; F = d["F"][f]; e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); u, inv = np.unique(e, axis=0, return_inverse=True); inv = inv.ravel(); b = len(d["x"]); m = len(F)
    for k in VEC:
        if k in d:
            d[k] = np.vstack([d[k], 0.5 * (d[k][u[:, 0]] + d[k][u[:, 1]])]).astype("f4")
    o.x0 = np.vstack([o.x0, 0.5 * (o.x0[u[:, 0]] + o.x0[u[:, 1]])]); M = [inv[i * m:(i + 1) * m] + b for i in range(3)]
    A, new = {}, [(F[:, 0], M[0], M[2]), (F[:, 1], M[1], M[0]), (F[:, 2], M[2], M[1]), (M[0], M[1], M[2])]
    for k in ("N", "uv", "uv2", "col"):
        q = d[k][f]; h = [0.5 * (q[:, 0] + q[:, 1]), 0.5 * (q[:, 1] + q[:, 2]), 0.5 * (q[:, 2] + q[:, 0])]
        A[k] = np.concatenate([np.stack(t, 1) for t in ((q[:, 0], h[0], h[2]), (q[:, 1], h[1], h[0]), (q[:, 2], h[2], h[1]), tuple(h))]).astype("f4")
    A["F"] = np.concatenate([np.stack(t, 1) for t in new]).astype(d["F"].dtype); A["mi"], A["part"] = np.tile(d["mi"][f], 4), np.tile(d["part"][f], 4)
    k = np.ones(len(d["F"]), bool); k[f] = False
    for q in TRI:
        d[q] = np.concatenate([d[q][k], A[q]])


def clip(o, n, g):
    """Cuts a part where g (a value for every vertex of the mesh) falls below 0, with a clean edge."""
    d = o.d; f = np.nonzero(o.f(n))[0]; F = d["F"][f]; s = g[F] > 0; k = s.sum(1); keep = np.ones(len(d["F"]), bool); keep[f[k < 3]] = False
    cache = {}; new = {q: [] for q in ("F", "N", "uv", "uv2", "col")}; src = []; add = {q: [] for q in VEC if q in d}; ax = []

    def cut(a, b):
        key = (min(a, b), max(a, b))
        if key not in cache:
            t = g[a] / (g[a] - g[b]); cache[key] = len(d["x"]) + len(ax)
            for q in add:
                add[q].append(d[q][a] + (d[q][b] - d[q][a]) * t)
            ax.append(o.x0[a] + (o.x0[b] - o.x0[a]) * t)
        return cache[key]
    for t in np.nonzero((k == 1) | (k == 2))[0]:
        v = F[t]; m = s[t]; c0 = int(np.argmax(m if k[t] == 1 else ~m)); c = [c0, (c0 + 1) % 3, (c0 + 2) % 3]; q = lambda i, j: g[v[i]] / (g[v[i]] - g[v[j]]); B = np.eye(3); a, b, e = c
        P1, P2 = (cut(v[a], v[b]), B[a] + (B[b] - B[a]) * q(a, b)), (cut(v[a], v[e]), B[a] + (B[e] - B[a]) * q(a, e))
        T = [((v[a], B[a]), P1, P2)] if k[t] == 1 else [(P1, (v[b], B[b]), (v[e], B[e])), (P1, (v[e], B[e]), P2)]
        for tr in T:
            new["F"].append([w[0] for w in tr]); M = np.stack([w[1] for w in tr]); src.append(f[t])
            for z in ("N", "uv", "uv2", "col"):
                new[z].append(M @ d[z][f[t]])
    if ax:
        for q in add:
            d[q] = np.vstack([d[q], np.array(add[q], "f4")])
        o.x0 = np.vstack([o.x0, np.array(ax)])
        for q in ("mi", "part"):
            d[q] = np.r_[d[q][keep], d[q][src]]
        for q in new:
            d[q] = np.concatenate([d[q][keep], np.array(new[q]).astype(d[q].dtype)])
    else:
        o.drop(~keep)


def fill(o, n, most=0.42):
    """Holes cut under a fold that is gone now (or lost in thinning) are closed: a fan with the cloth's own map carried on."""
    d = o.d; f = np.nonzero(o.f(n))[0]; F = d["F"][f]; e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); own = np.tile(np.arange(len(F)), 3); _, inv, c = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True); b = c[inv.ravel()] == 1
    nxt = {}
    for (p, q), t in zip(e[b], own[b]):
        nxt.setdefault(int(p), []).append((int(q), int(t)))
    k = 0
    while nxt:
        a = next(iter(nxt)); loop, ts, v = [a], [], a
        while v in nxt:
            q, t = nxt[v].pop()
            if not nxt[v]:
                del nxt[v]
            ts.append(t); v = q
            if v in loop:
                i = loop.index(v); break
            loop.append(v)
        else:
            continue
        loop, ts = loop[i:], ts[i:]
        P = d["x"][loop].astype(float); L = np.linalg.norm(P - np.roll(P, -1, 0), axis=1).sum()
        if len(loop) < 3 or L > most or L < 0.004:
            continue
        m = P.mean(0); T, U, U2, C_ = [], [], [], []
        for j in range(len(loop)):
            p, q = loop[j], loop[(j + 1) % len(loop)]; t = F[ts[j]]; X = d["x"][t].astype(float); M = np.stack([X[1] - X[0], X[2] - X[0]], 1); at = [int(np.nonzero(t == w)[0][0]) for w in (q, p)]; w = np.linalg.lstsq(M, m - X[0], rcond=None)[0]; w = np.clip(w, -3, 3); T.append((q, p, -1))
            for A, k_ in ((U, "uv"), (U2, "uv2")):
                D = d[k_][f[ts[j]]]; A.append([D[at[0]], D[at[1]], D[0] + w[0] * (D[1] - D[0]) + w[1] * (D[2] - D[0])])
        T = np.array(T); o0 = len(d["x"]); T[T < 0] = o0; j = f[ts[0]]
        for q in VEC:
            if q in d:
                d[q] = np.vstack([d[q], d[q][loop].mean(0)[None].astype(d[q].dtype)])
        o.x0 = np.vstack([o.x0, m]); N = d["N"][f[ts]].mean(1); N = np.repeat(unit(N)[:, None], 3, 1)
        for q, w in (("F", T), ("N", N), ("uv", U), ("uv2", U2), ("col", np.repeat(d["col"][f[ts]][:, :1], 3, 1))):
            d[q] = np.concatenate([d[q], np.asarray(w).astype(d[q].dtype)])
        for q in ("mi", "part"):
            d[q] = np.r_[d[q], np.full(len(T), d[q][j])]
        k += 1
    return k


def cowl(o, B, X, BF, W, lod):
    """The gathered neck of the cape made new: from a clean cut round the shoulders up to the neck in one smooth fall."""
    nk = B.H("neck_01"); C3 = np.array([0, nk[1] + 0.012, nk[2] - 0.140]); v, F = o.sub("cape"); x = o.d["x"][v].astype(float); n = (96, 48, 20)[lod]
    a = np.linspace(-np.pi, np.pi, n + 1); ph0 = np.radians(33 + 5 * np.cos(a)); dirs = lambda p: np.stack([np.sin(a) * np.cos(p), -np.cos(a) * np.cos(p), np.sin(p)], 1); cc = np.tile(C3, (n + 1, 1))
    from scipy.signal import medfilt
    sm = lambda q, k=5: np.convolve(np.r_[q[-k - 1:-1], q, q[1:k + 1]], np.ones(k) / k, "same")[k:-k]; med = lambda q: medfilt(np.r_[q[-8:-1], q, q[1:8]], 7)[7:-7]

    def ring(p):
        t, k, _ = rays(cc, dirs(p), x, F, True); g = ~np.isnan(t) & (t < 0.24); i = np.arange(n + 1)
        if g.sum() < 6:
            return None, None
        return np.interp(i, i[g], t[g]), k[np.nonzero(g)[0][np.abs(i[:, None] - np.nonzero(g)[0]).argmin(1)]]
    r0, tri = ring(ph0); rb, _ = ring(ph0 - 0.09)
    if r0 is None:
        return 0
    rs = sm(med(r0)); rb = np.minimum(sm(med(rb)), rb)
    q = o.d["x"][v].astype(float) - C3; az = np.arctan2(q[:, 0], -q[:, 1]); el = np.arcsin(q[:, 2] / np.linalg.norm(q, axis=1)); g = np.ones(len(o.d["x"])); g[v] = np.radians(33 + 5 * np.cos(az)) - el; clip(o, "cape", g)
    sk = BF[np.linalg.norm(X[BF].mean(1) - C3, axis=1) < 0.36]; pt = np.radians(74 - 6 * np.cos(a)); K = (11, 6, 3)[lod]; rows = [C3 + dirs(ph0 - 0.09) * (rb - 0.0035)[:, None]]; w0 = None
    for t in np.linspace(0, 1, K):
        p = ph0 + (pt - ph0) * t; b = sm(np.nan_to_num(rays(cc, dirs(p), X, sk)[0], nan=0.16)) + 0.012; b = np.minimum(b, 0.19)
        gap = rs - b if t == 0 else gap; fall = (1 - t) ** 1.6; rows.append(C3 + dirs(p) * (b + np.maximum(gap, 0) * fall + np.minimum(gap, 0) * (t == 0) - 0.0006 * (t == 0) + 0.002 * np.sin(11 * a + 2 * np.sin(2 * a)) * np.sin(np.pi * t))[:, None])
    rows.append(rows[-1] - dirs(pt) * 0.008); Y = np.stack(rows, 1); Y[0] = Y[-1] = 0.5 * (Y[0] + Y[-1]); K = Y.shape[1]; y = Y.reshape(-1, 3)
    arc = np.cumsum(np.r_[np.zeros((1, n + 1)), np.linalg.norm(np.diff(Y, axis=1), axis=2).T], 0).T; arc -= arc[:, 1:2]
    t0 = x[F][tri]; e1, e2 = t0[:, 1] - t0[:, 0], t0[:, 2] - t0[:, 0]; fn = unit(np.cross(e1, e2)); hit = C3 + dirs(ph0) * r0[:, None]; up = dirs(ph0 + 0.02) - dirs(ph0); up = unit(up - (up * fn).sum(1)[:, None] * fn)
    def at(j, c, k, D):                                                      # the map of triangle j carried on along the cloth
        q = hit[j] + (hit[c] - hit[j]) + up[j] * arc[c, k] * 0.9 - t0[j, 0]; M = np.stack([e1[j], e2[j]], 1); u = np.linalg.lstsq(M, q, rcond=None)[0]; return D[0] + u[0] * (D[1] - D[0]) + u[1] * (D[2] - D[0])
    size = np.linalg.norm(np.cross(e1, e2), axis=1); T, U, U2 = [], [], []
    for c in range(n):
        j = c if size[c] > size[c + 1] else c + 1; q = tri[j]
        for k in range(K - 1):
            p = [(c, k), (c + 1, k), (c + 1, k + 1), (c, k + 1)]; a_ = [at(j, *w, CAPE["uv"][q]) for w in p]; b_ = [at(j, *w, CAPE["uv2"][q]) for w in p]; i_ = [w[0] * K + w[1] for w in p]
            for z in ((0, 1, 2), (0, 2, 3)):
                T.append([i_[w] for w in z]); U.append([a_[w] for w in z]); U2.append([b_[w] for w in z])
    T, U, U2 = np.array(T), np.array(U), np.array(U2); wd = np.arange(len(y)); wd[n * K:] = np.arange(K); N = vnormals(y, wd[T])[wd]
    if (N * (y - C3)).sum() < 0:
        T, U, U2, N = T[:, ::-1], U[:, ::-1], U2[:, ::-1], -N
    o.add("cape", y, T, N[T], U, W[cKDTree(X).query(y)[1]], CAPE["mi"], CAPE["col"], U2); return len(T)


CAPE = {}


# ---------------------------------------------------------------- all

def badge(o, host, B):
    ns = [n for n in ("hood_patch", "lag_tab") if o.has(n)]
    if not ns or not o.has(host):
        return
    v = np.unique(np.concatenate([o.v(n) for n in ns])); x = o.d["x"][v].astype(float); c = o.cloud(host)
    q = np.unique(o.d["F"][o.f(ns[0])]); y = o.d["x"][q] - o.d["x"][q].mean(0); n = np.linalg.svd(y, full_matrices=False)[2][2]; ax = 0.5 * (B.H("upperarm_l") + B.H("lowerarm_l")); n = n * np.sign(n @ (x.mean(0) - ax))
    t = unit(np.cross(n, [0, 0, 1.0])); b = np.cross(n, t); pr = lambda p: np.stack([p @ t, p @ b], 1); hp, hh = pr(c.P), c.P @ n
    near = np.abs(hh - (x @ n).mean()) < 0.09; near &= (c.N @ n) > 0.2; hp, hh = hp[near], hh[near]; T = cKDTree(hp); g = pr(x)
    base = np.array([np.max(hh[i]) if len(i) else np.nan for i in T.query_ball_point(g, 0.007)]); base = np.where(np.isnan(base), np.nanmedian(base), base)
    G = cKDTree(g); d, i = G.query(g, k=min(48, len(g))); w = np.exp(-(d / 0.028) ** 2); base = np.maximum((base[i] * w).sum(1) / w.sum(1), base - 0.002)
    h = x @ n; low = np.array([h[j].min() for j in G.query_ball_point(g, 0.006)]); o.d["x"][v] = x + n * (base + np.minimum(h - low, 0.006) + 0.0016 - h)[:, None]
    hv = o.v(host); o.d["W"][v] = o.d["W"][hv][cKDTree(o.d["x"][hv]).query(x)[1]]


def layers(o, skin, nk, lod):
    d = o.d; say = []
    tops = []
    gap = 0.0026 if lod == 0 else 0.005
    for n in UP:
        if not o.has(n):
            continue
        v, F = o.sub(n); x = d["x"][v].astype(float); z = x.copy()
        if tops:
            x = under(x, F, join([t for t in tops]), gap * (2 if o.has("cape") else 1), 0.010 if n == "cape" else 0.034 if n == "shift" or o.has("cape") else 0.016, sel=None if n != "cape" or nk is None else np.arcsin(np.clip(unit(x - (nk + [0, 0.012, -0.140]))[:, 2], -1, 1)) < np.radians(38))
        d["x"][v] = x; say.append(f"{n} {int((np.linalg.norm(x - z, axis=1) > 5e-4).sum())}/{len(v)}")
        follow(o, n, None, [q for q in o.names if q in (f"fringe_{n}", f"roll_{n}0", f"roll_{n}1", f"roll_{n}2")])
        for q in [q for q in o.names if q.startswith((f"fringe_{n}", f"roll_{n}")) and o.has(q)] if tops else []:
            w, T = o.sub(q); d["x"][w] = under(d["x"][w].astype(float), T, join(tops), 0.002, 0.03, rounds=2, lat=0.004)
        tops.append(o.cloud(n, skin))
    return ", ".join(say)


def mend(cid, B, P, o, lod, rect):
    b = P["body"]; X, BF = b["x"].astype(float), b["F"]; skin = Cloud(X, BF, 0.012); d = o.d; hd = B.H("head"); nk = B.H("neck_01")
    dom = np.array(B.bones)[d["W"].argmax(1)]
    for n in ("fur_cape", "fur_hood"):
        o.drop(o.f(n))
    out = np.array([n.split("_")[0] in ("clavicle", "upperarm", "lowerarm", "neck") or n in ("spine_03",) for n in dom])
    over = next((n for n in ("mail", "jerkin") if o.has(n)), None); base = next((n for n in ("coat", "kirtle", "tunic") if o.has(n)), None)
    say = []
    # --- crushed and folded cloth
    for n in ("coat", "kirtle", "tunic"):
        if not o.has(n):
            continue
        v, F = o.sub(n); x = d["x"][v].astype(float); h, l, nn = skin(x); fn = unit(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]))
        arm = np.array([k.startswith(("upperarm", "lowerarm")) for k in dom[v]]); z = out[v]
        bad = np.zeros(len(v), bool); under_ = n in ("coat", "kirtle", "tunic"); f = ((fn * nn[F].mean(1)).sum(1) < 0.15) & z[F].all(1) & (n == "coat"); bad[F[f]] = True
        if n in ("coat", "kirtle", "tunic"):
            bad |= z & (h < 0.0025) | arm & (h > 0.034)
        bad = dilate(F, bad, (3 if lod == 0 else 1) if under_ else 1) & z
        w = np.zeros(len(v)); w[bad] = 0.6; w[dilate(F, bad, 1) & z & ~bad] = 0.3
        if bad.any():
            lo = 0.005 if n in ("coat", "kirtle", "tunic") else 0.011
            y = smooth(x, F, w, skin, lo, 0.030 if n in ("coat", "kirtle", "tunic") else 0.05, 90 if lod == 0 else 30); d["x"][v] = y; say.append(f"{n} {int(bad.sum())}")
    say.append("holes closed " + str({n: k for n in ("hood", "cape", "jerkin", "mail", "sash", "cloak", "kirtle", "tunic", "mask") if o.has(n) for k in [fill(o, n)] if k})); dom = np.array(B.bones)[d["W"].argmax(1)]
    if o.has("cape"):                                                       # its gathered neck lies down under the hood
        f = o.f("cape"); CAPE.update(uv=d["uv"][f].copy(), uv2=d["uv2"][f].copy(), mi=d["mi"][f][0], col=d["col"][f][0, 0])
        for n in ("fringe_cape", "roll_cape0", "roll_cape1", "roll_cape2"):
            if o.has(n):
                q = np.nonzero(o.f(n))[0]; y = unit(d["x"][d["F"][q]].mean(1) - (nk + [0, 0.012, -0.140])); m = np.zeros(len(d["F"]), bool); m[q[np.arcsin(y[:, 2]) > np.radians(24)]] = True; o.drop(m)
        say.append(f"cowl {cowl(o, B, X, BF, b['W'], lod)}"); dom = np.array(B.bones)[d["W"].argmax(1)]
    if base == "coat":
        say.append(f"sleeve filler {sleeves(o, B, X, BF, b['W'], skin, over)}"); dom = np.array(B.bones)[d["W"].argmax(1)]
    # --- the coat ends inside the neck of what is worn over it
    if over and base == "coat":
        c = o.cloud(over, skin)
        for n in ("coat", "fringe_coat"):
            if not o.has(n):
                continue
            f = np.nonzero(o.f(n))[0]; q = d["x"][d["F"][f]].mean(1); h, l, nn = c(q)
            up = (q[:, 2] > nk[2] - 0.13) & (np.hypot(q[:, 0], q[:, 1] - nk[1]) < 0.165) & (np.abs(q[:, 0]) < 0.15) & ((l > 0.004) | (h > 0.001) if n == "coat" else (l > -1))
            m = np.zeros(len(d["F"]), bool); m[f[up]] = True; o.drop(m); say.append(f"{n} collar -{int(up.sum())}")
    el_ = lambda: np.degrees(np.arcsin(np.clip(unit(d["x"] - (nk + [0, 0.012, -0.140]))[:, 2], -1, 1))); az_ = lambda: np.arctan2(d["x"][:, 0], -(d["x"][:, 1] - nk[1] - 0.012))
    if over and base == "coat":
        clip(o, "coat", 30 - el_())
    elif o.has("cloak") and base:                                           # ragged where the cloak hid it: a plain round neck instead
        clip(o, base, 40 - 6 * np.cos(az_()) - el_())
        q = f"fringe_{base}"; f = np.nonzero(o.f(q))[0]; m = np.zeros(len(d["F"]), bool); m[f[(el_()[d["F"][f]] > 20).any(1)]] = True; o.drop(m)
    if o.has("apron"):                                                      # the apron ends under the belt
        y = d["x"][o.v("belt")]; a = np.arctan2(y[:, 0], -y[:, 1]); q = az_(); zt = np.array([y[np.abs((a - t + np.pi) % (2 * np.pi) - np.pi) < 0.25][:, 2].max(initial=y[:, 2].min()) for t in np.linspace(-np.pi, np.pi, 41)]); clip(o, "apron", np.interp(np.arctan2(d["x"][:, 0], -d["x"][:, 1]), np.linspace(-np.pi, np.pi, 41), zt) - 0.008 - d["x"][:, 2])
    if o.has("sash") and over:                                              # crumpled where it crosses the shoulder
        v, F = o.sub("sash"); x = d["x"][v].astype(float); w = np.clip((x[:, 2] - nk[2] + 0.11) / 0.04, 0, 1); fl = join([skin, o.cloud(over, skin)]); d["x"][v] = smooth(x, F, w * 0.7, fl, 0.004, 0.022, 50 if lod == 0 else 16)
    # --- linen
    if o.has("shift"):
        o.drop(o.f("shift")); s = shift(B, P, lod, 0.0 if o.has("mask") else 0.062, rect); o.add("shift", s[0], s[1], s[2], s[3], s[4], 1, (0, 1, 0, 0), s[5]); dom = np.array(B.bones)[d["W"].argmax(1)]
    # --- cap
    if o.has("cap"):
        dz = np.array([0, 0.002, -0.011]); w = np.unique(np.concatenate([o.v(n) for n in ("cap", "cap_rivets", "cap_finial", "aventail") if o.has(n)])); d["x"][w] += dz.astype("f4"); o.x0[w] += dz
        rivets(o, lod); liner(o, B, P, lod)
    if o.has("kerchief"):
        v, F = o.sub("kerchief"); x = d["x"][v].astype(float); u, c = edges(F); r = np.unique(u[c == 1]); dr, _ = cKDTree(x[r]).query(x); h, l, nn = skin(x)
        front = np.clip((B.H("head")[1] + 0.03 - x[:, 1]) / 0.03, 0, 1); top = 0.0045 + np.maximum(dr - 0.004, 0) * 0.55; x -= nn * (np.maximum(h - top, 0) * front)[:, None]; d["x"][v] = x
        follow(o, "kerchief", None, [n for n in o.names if "kerchief" in n and n != "kerchief"])
    # --- layers, from the outside in
    if o.has("aventail"):
        if lod < 2:
            split4(o, "aventail")
        fl = join([skin] + [o.cloud(n, skin, 0.006) for n in ("coat", "mail", "jerkin", "sash", "mask", "shift") if o.has(n)]); hang(o, fl, o.cloud("cap"), rounds=420 if lod == 0 else 260)
    say.append(layers(o, skin, nk, lod))
    for clip_, fr in ((("idle", 0), ("idle", 120), ("walk", 14), ("walk", 47)) if lod == 0 else (("idle", 0),)) if o.has("cape") or o.has("cloak") else ():      # under capes again as the arms hang and swing: always further in
        S_ = B.skinmats(B.clip_loc(clip_, fr)); q = d["x"].astype(float); w = d["W"].astype(float); q0 = lbs(S_, w, q); d["x"] = q0.copy(); keep = o.x0; o.x0 = q0.copy()
        sk_ = Cloud(lbs(S_, b["W"].astype(float), X), BF, 0.012); top_ = join([o.cloud(n, sk_) for n in ("cape", "cloak") if o.has(n)])
        for n in [n for n in o.names if o.has(n) and n not in ("hood", "cape", "cloak", "aventail") and not n.startswith(("float", "roll_hood", "fringe_hood", "roll_cape", "fringe_cape", "fringe_cloak", "tuft", "brooch", "cloak", "ker", "horn", "cap"))]:
            w_, T = o.sub(n); y = under(d["x"][w_].astype(float), T, top_, 0.004, 0.022, rounds=2, lat=0.004, slope=0.6); t = y - q0[w_]; l = np.linalg.norm(t, axis=1); d["x"][w_] = q0[w_] + t * np.minimum(1, 0.018 / np.maximum(l, 1e-9))[:, None]
        m = np.linalg.norm(d["x"] - q0, axis=1) > 1e-4; q[m] = unlbs(S_, w[m], d["x"][m].astype(float)); d["x"] = q.astype("f4"); o.x0 = keep
    if o.has("lace0"):                                                    # side laces lie on the jerkin
        c = o.cloud(over, skin) if over else None
        for n in [q for q in o.names if q.startswith("lace") and q[4:5] in "01" and o.has(q)]:
            v = o.v(n); h, l, nn = c(d["x"][v]); m = (h < 0.0022) & (h > -0.03) & (l < 0.012); d["x"][v] += (nn * ((0.0022 - h) * m)[:, None]).astype("f4")
    if o.has("shift"):                                                       # it ends a little way in under the garments
        sf = np.nonzero(o.f("shift"))[0]; v = o.v("shift"); c = join([o.cloud(n, skin) for n in UP if n != "shift" and o.has(n)]); l = np.zeros(len(d["x"])); x = d["x"][v]; h, l_, nn = c(x); op = v[(l_ > 0.006) | (h > 0)]
        far = np.ones(len(d["x"]), bool)
        if len(op):
            far[v] = (cKDTree(d["x"][op]).query(x)[0] > 0.035) | (np.hypot(x[:, 0], x[:, 1] - nk[1]) > 0.165)
        m = np.zeros(len(d["F"]), bool); m[sf] = far[d["F"][sf]].all(1); o.drop(m); say.append(f"shift -{int(m.sum())}")
    badge(o, "mail" if over == "mail" else "coat", B)
    # --- skin at the edges of the cloth
    if lod == 0:
        s = np.array([k.split("_")[0] in ("spine", "clavicle", "upperarm", "lowerarm", "neck", "pelvis", "thigh", "calf", "foot", "hand") for k in np.array(B.bones)[b["W"].argmax(1)]])
        c = join([o.cloud(n, skin) for n in ("coat", "kirtle", "tunic", "shift", "jerkin", "mail", "hose", "breeks", "cape", "cloak", "mask") if o.has(n)])
        x = under(X, BF, c, 0.0022, 0.012, sel=s, rounds=2, lat=0.004, slope=0.4); print("     skin tucked:", int((np.linalg.norm(x - X, axis=1) > 3e-4).sum())); b["x"] = x.astype("f4")
        if "hair" in P and o.has("cap"):
            q = P["hair"]; x = q["x"].astype(float); hat = join([o.cloud(n, None, 0.004) for n in ("cap", "aventail") if o.has(n)]); c0 = np.array([0, hd[1] - 0.01, hd[2] + 0.06]); hat.N *= np.sign((hat.N * (hat.P - c0)).sum(1))[:, None]
            sk = Cloud(X, BF, 0.006); h, l, nn = hat(x); lim = -0.0045 + np.maximum(l - 0.004, 0) * 0.45; hs = sk(x)[0]
            m = (h > lim) & (l < 0.03) & (h < 0.08); x[m] -= nn[m] * (h - lim)[m][:, None]; h2, _, n2 = sk(x); x += n2 * np.maximum(np.minimum(hs, 0.0012) - h2, 0)[:, None]; h, l, nn = hat(x); bad = ((h > -0.0045 + np.maximum(l - 0.004, 0) * 0.45 + 0.002) & (l < 0.035) & (h < 0.12))[q["F"]].any(1); q["x"] = x.astype("f4"); q["N"] = np.where(m[q["F"]].any(1)[:, None, None], corner_normals(x, q["F"], 80), q["N"]).astype("f4")
            for k in ("F", "N", "uv", "uv2", "col", "mi"):
                q[k] = q[k][~bad]
    # --- normals of everything that moved
    mv = np.linalg.norm(d["x"] - o.x0, axis=1) > 3e-4; big = np.unique(d["part"][mv[d["F"]].any(1)])
    for i in big:
        f = d["part"] == i
        if o.names[i] in ("shift", "cap", "cap_rivets", "cap_liner") or o.names[i].startswith("fringe"):
            continue
        N = corner_normals(d["x"].astype(float), d["F"][f], 62); m = dilate(d["F"][f], mv, 1)[d["F"][f]].any(1); a = d["N"][f]; a[m] = N[m]; d["N"][f] = a
    print(f"[mend] {cid} LOD{lod}: moved " + ", ".join(say) + f"; {len(d['F'])} tris", flush=True)


def free_rect(z):
    """An empty box in the clothes' atlas for the new linen (all three levels leave it free)."""
    from PIL import Image, ImageDraw
    from scipy.ndimage import binary_dilation
    N = 512; im = Image.new("L", (N, N)); dr = ImageDraw.Draw(im)
    for l in (0, 1, 2):
        ps = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(z[f"outfit{l}.parts"]))]; k = ~np.isin(z[f"outfit{l}.part"], [i for i, n in enumerate(ps) if n in ("shift", "fur_cape", "fur_hood")])
        for t in z[f"outfit{l}.uv"][k]:
            dr.polygon([(q[0] * N, (1 - q[1]) * N) for q in t], fill=1, outline=1)
    o = binary_dilation(np.array(im) > 0, iterations=2); S = np.pad(np.cumsum(np.cumsum(o, 0), 1), ((1, 0), (1, 0)))
    for h in range(100, 4, -1):
        w = int(h * 1.8); q = S[h:, w:] - S[:-h, w:] - S[h:, :-w] + S[:-h, :-w]
        if q.min() == 0:
            y, x = np.unravel_index(np.argmin(q), q.shape); return x / N, 1 - (y + h) / N, w / N, h / N


def run(cid):
    z = np.load(os.path.join(C.CACHE, cid + "_g.npz")); B = Body(cid); P = {}
    for k in z.files:
        a, _, q = k.partition(".")
        if q:
            P.setdefault(a, {})[q] = z[k].copy()
    rect = free_rect(z); bones = z["bones"]; P0 = {k: {q: v.copy() for q, v in P[k].items()} for k in ("body",)}
    for l in (2, 1, 0):
        o = O(P[f"outfit{l}"]); mend(cid, B, P if l == 0 else P0, o, l, rect)
    out = {f"{a}.{q}": v for a, p in P.items() for q, v in p.items()}
    np.savez_compressed(os.path.join(C.CACHE, cid + "_m.npz"), bones=bones, linen=np.array(rect), **out)


if __name__ == "__main__":
    for c in sys.argv[1].split(","):
        run(c)

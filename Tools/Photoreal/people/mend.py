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

import numba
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
        return s.N[s.t.query(q, workers=6)[1]]

    def __call__(s, q, k=4):
        d, i = s.t.query(q, k=k, workers=6); w = 1 / (d + 1e-4); w /= w.sum(1, keepdims=True)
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
        d = s.d; o = len(d["x"]); near = [k for k in ("coat", "kirtle", "tunic") if s.has(k)] if n != "cape" else ["cape"]
        if n not in s.names:
            s.names.append(n); d["parts"] = np.array(json.dumps(s.names))
        d["x"] = np.vstack([d["x"], x.astype("f4")]); d["W"] = np.vstack([d["W"], W.astype("f4")]); s.x0 = np.vstack([s.x0, x])
        for k in ("sit", "cower", "kneel_tend"):
            if k in d:
                if near:
                    v = s.v(near[0]); t, i = cKDTree(d["x"][v]).query(x, k=4); q = 1 / (t + 0.002); q /= q.sum(1, keepdims=True); z = (d[k][v][i] * q[..., None]).sum(1) * np.clip((0.09 - t[:, :1]) / 0.05, 0, 1)
                else:
                    z = np.zeros_like(x)
                d[k] = np.vstack([d[k], z.astype("f4")])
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


def over_(x, F, floor, least, rounds=4):
    """The middles of the triangles too stay at least so far above a surface."""
    b = np.array([[1, 1, 1], [2, 2, 0], [0, 2, 2], [2, 0, 2], [4, 0, 0], [0, 4, 0], [0, 0, 4]], float); b /= b.sum(1, keepdims=True); x = x.copy()
    for _ in range(rounds):
        q = np.einsum("bk,fkj->fbj", b, x[F]).reshape(-1, 3); h, l, n = floor(q); e = np.where((h > -0.035) & (l < 0.012), least - h, -1).reshape(-1, 7); i = e.argmax(1); r = np.arange(len(F)); m = e[r, i] > 0; k = e[r, i][m][:, None] * n.reshape(-1, 7, 3)[r, i][m]; d = np.zeros_like(x)
        for j in range(3):
            v = F[m][:, j]; big = np.linalg.norm(k, axis=1) > np.linalg.norm(d[v], axis=1); d[v[big]] = k[big]
        x += d * 0.8
        if not m.any():
            break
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

@numba.njit(parallel=True, cache=True, fastmath=False)
def _rays(P, D, a, e1, e2, last):
    n = len(P); T = np.full(n, np.nan); I = np.zeros(n, np.int64); U = np.zeros((n, 2))
    for i in numba.prange(n):
        px, py, pz = P[i]; dx, dy, dz = D[i]; best = -1.0 if last else 1e30
        for f in range(len(a)):
            ax, ay, az = e1[f]; bx, by, bz = e2[f]; hx, hy, hz = dy * bz - dz * by, dz * bx - dx * bz, dx * by - dy * bx; det = ax * hx + ay * hy + az * hz
            if abs(det) < 1e-14:
                continue
            sx, sy, sz = px - a[f, 0], py - a[f, 1], pz - a[f, 2]; u = (sx * hx + sy * hy + sz * hz) / det
            if u < -1e-6 or u > 1 + 1e-6:
                continue
            qx, qy, qz = sy * az - sz * ay, sz * ax - sx * az, sx * ay - sy * ax; v = (qx * dx + qy * dy + qz * dz) / det
            if v < -1e-6 or u + v > 1 + 1e-6:
                continue
            t = (bx * qx + by * qy + bz * qz) / det
            if t > 0 and ((t > best) if last else (t < best)):
                best = t; T[i] = t; I[i] = f; U[i, 0] = u; U[i, 1] = v
    return T, I, U


def rays(P, D, X, F, last=False):
    """Where each ray leaves the body (they start inside it): distance, triangle, barycentric weights."""
    X = np.asarray(X, float); a = X[F[:, 0]]; return _rays(np.ascontiguousarray(P, dtype=float), np.ascontiguousarray(np.broadcast_to(D, np.shape(P)), dtype=float), a, X[F[:, 1]] - a, X[F[:, 2]] - a, last)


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


def sleeves(o, B, X, F, W, skin, over, base="coat"):
    """Where the sleeve was cut away under folds that are now smooth: cloth on the arm in its place."""
    n = vnormals(X, F); c = o.cloud(base, skin, 0.005); k_ = skin(c.P)[0] > 0.001; c.P, c.N = c.P[k_], c.N[k_]; c.t = cKDTree(c.P); c2 = join([o.cloud(k, skin, 0.005) for k in (over, "cape", "guard_l", "guard_r") if k and o.has(k)])
    t = 0; uvc = o.d["uv"][o.f(base)]; bx = clean_box(uvc); col = o.d["col"][o.f(base)][0, 0]; mi = o.d["mi"][o.f(base)][0]
    e1, e2 = o.d["x"][o.d["F"][o.f(base)]][:, 1] - o.d["x"][o.d["F"][o.f(base)]][:, 0], uvc[:, 1] - uvc[:, 0]; dens = np.median(np.linalg.norm(e2, axis=1) / np.maximum(np.linalg.norm(e1, axis=1), 1e-6))
    bn = np.array(B.bones)[W.argmax(1)]
    for s in "lr":
        a, b, h = B.H(f"upperarm_{s}"), B.H(f"lowerarm_{s}"), B.H(f"hand_{s}"); ax = unit(h - a); L = (h - a) @ ax; q = X[F].mean(1); z = (q - a) @ ax; r = np.linalg.norm(q - a - z[:, None] * ax, axis=1)
        m = (z > (-0.10 if base == "coat" else 0.01)) & (z < L - 0.03) & (r < 0.135) & (np.isin(bn, [f"upperarm_{s}", f"lowerarm_{s}"] + [k for k in B.bones if k.startswith(("upperarm_twist", "lowerarm_twist")) and k.endswith(s)])[F].all(1) | (z < 0.03) & (r < 0.125)) & (q[:, 2] < B.H("neck_01")[2] - 0.02); i = np.nonzero(m)[0]; p = q[i] + n[F[i]].mean(1) * 0.007
        ab = np.array([k.startswith(("upperarm", "lowerarm", "hand")) for k in np.array(B.bones)[o.d["W"].argmax(1)]]); w_ = q[i] - a - z[i][:, None] * ax; w_ = unit(w_); cv = np.nonzero(o.f(base) | np.any([o.f(k) for k in (over, "guard_l", "guard_r") if k], axis=0))[0]; T_ = o.d["F"][cv]
        near = np.linalg.norm(o.d["x"][T_].mean(1) - 0.5 * (a + h), axis=1) < 0.42; ta, tb = (rays(q[i] - w_ * 0.004, w_, o.d["x"].astype(float), T_[near & k_])[0] for k_ in (ab[T_].all(1), ~ab[T_].all(1))); gone = ~((ta < 0.05) | (tb < 0.05) & (z[i] < 0.06)) | (c.t.query(p)[0] > 0.011) & ~((c2.t.query(p)[0] < 0.006) if c2 is not None else np.zeros(len(p), bool))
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
        o.add(base, y, T, corner_normals(y, T), U[T], W[u], mi, col, np.stack([th, ez], 1)[T]); t += len(T)
    return t


# ---------------------------------------------------------------- cap

def waist(o, B, X, F, W, n):
    """The dress goes on under the belt where it had been cut away for the apron."""
    y = o.d["x"][o.v("belt")]; zt = float(np.median(y[:, 2])); c = np.array([0, y[:, 1].mean(), 0]); q = X[F].mean(1); d = q - c; d[:, 2] = 0; d = unit(d); dom = np.array([k.split("_")[0] in ("spine", "pelvis") for k in np.array(B.bones)[W.argmax(1)]])
    i = np.nonzero((q[:, 2] > zt - 0.035) & (q[:, 2] < zt + 0.11) & dom[F].all(1) & (d[:, 1] < 0.35))[0]; v, T = o.sub(n); t = rays(q[i] - d[i] * 0.004, d[i], o.d["x"][v].astype(float), T)[0]; f = np.zeros(len(F), bool); f[i[~(t < 0.07)]] = True
    if f.sum() < 4:
        return 0
    t0 = np.nanmedian(t[t < 0.07]); m = np.zeros(len(F), bool); m[i] = True
    for _ in range(2):
        k = np.zeros(len(X), bool); k[F[f].ravel()] = True; f = k[F].any(1) & m
    u, inv = np.unique(F[f], return_inverse=True); T2 = inv.reshape(-1, 3); e = X[u] - c; e[:, 2] = 0; r = np.linalg.norm(e, axis=1); e = unit(e); g = rays(np.stack([0 * u, 0 * u + c[1], X[u][:, 2]], 1), e, o.d["x"][v].astype(float), T)[0]
    out = np.where((g > r) & (g < r + 0.06), g - 0.003, r + min(t0, 0.018)); out = smooth(np.stack([out, out, out], 1), T2, np.full(len(u), 0.7), Flat(), -9, 9, 12)[:, 0]; y = np.stack([e[:, 0] * out, c[1] + e[:, 1] * out, X[u][:, 2]], 1)
    uvc = o.d["uv"][o.f(n)]; xx = o.d["x"][o.d["F"][o.f(n)]]; dens = np.median(np.linalg.norm(uvc[:, 1] - uvc[:, 0], axis=1) / np.maximum(np.linalg.norm(xx[:, 1] - xx[:, 0], axis=1), 1e-6)); bx = clean_box(uvc, 1.5); a = np.arctan2(e[:, 0], -e[:, 1]) * 0.15; tr = lambda t_, w_: np.abs(((t_ / w_) % 2) - 1)
    U = np.stack([bx[0] + bx[2] * (0.03 + 0.94 * tr(a * dens, bx[2])), bx[1] + bx[3] * (0.03 + 0.94 * tr(X[u][:, 2] * dens, bx[3]))], 1); o.add(n, y, T2, corner_normals(y, T2), U[T2], W[u], o.d["mi"][o.f(n)][0], o.d["col"][o.f(n)][0, 0], np.stack([a, X[u][:, 2]], 1)[T2]); return len(T2)


class Flat:
    def __call__(s, q):
        return np.zeros(len(q)), np.zeros(len(q)), np.zeros_like(q)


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


def fill(o, n, most=0.42, wr=()):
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
        if len(loop) < 3 or L > most or L < 0.004 or any(np.linalg.norm(P.mean(0) - w) < 0.09 for w in wr) and L > 0.12:
            continue
        nl = unit(np.cross(d["x"][F[ts]][:, 1] - d["x"][F[ts]][:, 0], d["x"][F[ts]][:, 2] - d["x"][F[ts]][:, 0]).mean(0).astype(float)); a1 = unit(np.cross(nl, [0.3, 0.2, 0.9])); Q = np.stack([P @ a1, P @ np.cross(nl, a1)], 1); ring = list(range(len(loop)))[::-1]; T = []
        cr = lambda a, b, c: (Q[b][0] - Q[a][0]) * (Q[c][1] - Q[a][1]) - (Q[b][1] - Q[a][1]) * (Q[c][0] - Q[a][0])
        while len(ring) > 3:                                                  # ears, the shortest first
            best = None
            for r in range(len(ring)):
                a, b, c = ring[r - 1], ring[r], ring[(r + 1) % len(ring)]; w = cr(a, b, c); inn = any(cr(a, b, t) > 0 and cr(b, c, t) > 0 and cr(c, a, t) > 0 for t in ring if t not in (a, b, c)); z = np.linalg.norm(P[a] - P[c]) + (0 if w > 0 and not inn else 1)
                if best is None or z < best[0]:
                    best = (z, r)
            r = best[1]; T.append((ring[r - 1], ring[r], ring[(r + 1) % len(ring)])); ring.pop(r)
        T = np.array(T + [tuple(ring)]); L_ = np.array(loop); U, U2 = {}, {}
        for A, k_ in ((U, "uv"), (U2, "uv2")):
            C_ = np.array([d[k_][f[ts[j]]][int(np.nonzero(F[ts[j]] == loop[j])[0][0])] for j in range(len(loop))])
            if np.ptp(C_, 0).max() > 4 * L * np.median([np.linalg.norm(d[k_][f[t]][1] - d[k_][f[t]][0]) / max(np.linalg.norm(d["x"][F[t][1]] - d["x"][F[t][0]]), 1e-6) for t in ts]):      # over a seam of the map: one side carried on
                t = max(ts, key=lambda t: np.linalg.norm(np.cross(d["x"][F[t][1]] - d["x"][F[t][0]], d["x"][F[t][2]] - d["x"][F[t][0]]))); X = d["x"][F[t]].astype(float); D = d[k_][f[t]]; w = np.linalg.lstsq(np.stack([X[1] - X[0], X[2] - X[0]], 1), (P - X[0]).T, rcond=None)[0].T; C_ = D[0] + w[:, :1] * (D[1] - D[0]) + w[:, 1:] * (D[2] - D[0])
            A["c"] = C_[T]
        j = f[ts[0]]; N = np.tile(nl, (len(T), 3, 1))
        for q, w in (("F", L_[T]), ("N", N), ("uv", U["c"]), ("uv2", U2["c"]), ("col", np.repeat(d["col"][[j] * len(T)][:, :1], 3, 1))):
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
    r0, tri = ring(ph0); rb, _ = ring(ph0 - 0.15)
    if r0 is None:
        return 0
    rs = sm(med(r0)); rb = np.minimum(sm(med(rb)), rb)
    q = o.d["x"][v].astype(float) - C3; az = np.arctan2(q[:, 0], -q[:, 1]); el = np.arcsin(q[:, 2] / np.linalg.norm(q, axis=1)); g = np.ones(len(o.d["x"])); g[v] = np.radians(33 + 5 * np.cos(az)) - el; clip(o, "cape", g)
    sk = BF[np.linalg.norm(X[BF].mean(1) - C3, axis=1) < 0.36]; pt = np.radians(74 - 6 * np.cos(a)); K = (11, 6, 3)[lod]; rows = [C3 + dirs(ph0 - 0.15) * (rb - 0.0045)[:, None]]; w0 = None
    for t in np.linspace(0, 1, K):
        p = ph0 + (pt - ph0) * t; b = sm(np.nan_to_num(rays(cc, dirs(p), X, sk)[0], nan=0.16)) + 0.012; b = np.minimum(b, 0.19)
        gap = rs - b if t == 0 else gap; fall = (1 - t) ** 1.6; rows.append(C3 + dirs(p) * (b + np.maximum(gap, 0) * fall + np.minimum(gap, 0) * (t == 0) - 0.0006 * (t == 0) + 0.002 * np.sin(11 * a + 2 * np.sin(2 * a)) * np.sin(np.pi * t))[:, None])
    rows.append(rows[-1] - dirs(pt) * 0.008); Y = np.stack(rows, 1); Y[0] = Y[-1] = 0.5 * (Y[0] + Y[-1]); K = Y.shape[1]; y = Y.reshape(-1, 3)
    arc = np.cumsum(np.r_[np.zeros((1, n + 1)), np.linalg.norm(np.diff(Y, axis=1), axis=2).T], 0).T; arc -= arc[:, 1:2]
    t0 = x[F][tri]; e1, e2 = t0[:, 1] - t0[:, 0], t0[:, 2] - t0[:, 0]; fn = unit(np.cross(e1, e2)); hit = C3 + dirs(ph0) * r0[:, None]; up = dirs(ph0 + 0.02) - dirs(ph0); up = unit(up - (up * fn).sum(1)[:, None] * fn)
    def at(j, c, k, D):                                                      # the map of triangle j carried on along the cloth
        q = hit[j] + (hit[c] - hit[j]) - up[j] * np.abs(arc[c, k]) * 0.9 - t0[j, 0]; M = np.stack([e1[j], e2[j]], 1); u = np.linalg.lstsq(M, q, rcond=None)[0]; return D[0] + u[0] * (D[1] - D[0]) + u[1] * (D[2] - D[0])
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
    v = o.v("cape"); dd, i_ = cKDTree(o.d["x"][v]).query(y, k=4); q = 1 / (dd + 0.003); q /= q.sum(1, keepdims=True); f = np.tile(np.r_[1.0, np.clip(1.15 - 1.3 * np.linspace(0, 1, K - 2), 0, 1), 0.0], n + 1)[:, None]      # below it hangs on the cape, above it goes with the neck
    wy = (o.d["W"][v][i_] * q[..., None]).sum(1) * f + W[cKDTree(X).query(y)[1]] * (1 - f); top = np.sort(wy, 1)[:, -4][:, None]; wy = np.where(wy >= top, wy, 0); wy = (wy / wy.sum(1, keepdims=True)).astype(o.d["W"].dtype)
    o.add("cape", y, T, N[T], U, wy, CAPE["mi"], CAPE["col"], U2); return len(T)


CAPE = {}


# ---------------------------------------------------------------- all

def badge(o, host, B):
    """The cut-off patch and its red tab bent round the sleeve: across becomes the way round the arm, the height is the cloth there."""
    ns = [n for n in ("hood_patch", "lag_tab") if o.has(n)]
    if not ns or not o.has(host):
        return
    S = np.asarray(B.skinmats(B.clip_loc("idle", 0))); v = np.unique(np.concatenate([o.v(n) for n in ns])); hv, F = o.sub(host); X = lbs(S, o.d["W"][hv].astype(float), o.d["x"][hv].astype(float)); x0 = o.d["x"][v].astype(float); t, i = cKDTree(o.d["x"][hv]).query(x0, k=1)
    ia, ie = B.bones.index("upperarm_l"), B.bones.index("lowerarm_l"); x = x0 @ S[ia][:3, :3].T + S[ia][:3, 3]; a, e = (S[k][:3, :3] @ B.H(n) + S[k][:3, 3] for k, n in ((ia, "upperarm_l"), (ia, "lowerarm_l")))
    ax = unit(e - a); F = F[np.linalg.norm(X[F].mean(1) - 0.5 * (a + e), axis=1) < 0.24]; z = (x - a) @ ax; w = x - a - z[:, None] * ax; n = unit(w.mean(0)); t = np.cross(ax, n); u = w @ t; h = w @ n
    G = cKDTree(np.stack([u, z], 1)); low = np.array([h[j].min() for j in G.query_ball_point(np.stack([u, z], 1), 0.006)]); h = np.minimum(h - low, 0.005)
    ray = lambda th, z_: rays(a + ax * z_[:, None], n * np.cos(th)[:, None] + t * np.sin(th)[:, None], X, F, True)[0]
    r = ray(np.zeros(9), np.linspace(z.min(), z.max(), 9)); R0 = np.nanmedian(r); th = (u - u.mean()) / R0; r = ray(th, z); r = np.where(np.isnan(r) | (r > R0 + 0.03) | (r < R0 - 0.03), R0, r)
    d, i = G.query(np.stack([u, z], 1), k=min(40, len(u))); q = np.exp(-(d / 0.016) ** 2); r = np.array([r[j].max() for j in G.query_ball_point(np.stack([u, z], 1), 0.013)]); r = np.maximum((r[i] * q).sum(1) / q.sum(1), r - 0.001) + 0.0014
    y = a + ax * z[:, None] + (n * np.cos(th)[:, None] + t * np.sin(th)[:, None]) * (r + h)[:, None]; dd, i = cKDTree(X).query(a + ax * z[:, None] + (y - a - ax * z[:, None]) * ((r - 0.002) / (r + h))[:, None], k=10); q = 1 / (dd + 0.004); q /= q.sum(1, keepdims=True); w = (o.d["W"][hv][i] * q[..., None]).sum(1); top = np.sort(w, 1)[:, -4][:, None]; w = np.where(w >= top, w, 0); w /= w.sum(1, keepdims=True)
    o.d["W"][v] = w.astype(o.d["W"].dtype); o.d["x"][v] = unlbs(S, w, y)


def skirt(o, B, X, W, over, base):
    """The jerkin below the belt, crumpled in the simulation: one even skirt with a clean hem; the coat stays inside it as far as it reaches."""
    from scipy.ndimage import gaussian_filter as gf, gaussian_filter1d as g1
    d = o.d; y = d["x"][o.v("belt")].astype(float); cen = 0.5 * (y.min(0) + y.max(0)); pol = lambda p: (np.arctan2(p[:, 0] - cen[0], -(p[:, 1] - cen[1])), np.hypot(p[:, 0] - cen[0], p[:, 1] - cen[1]))
    nb = np.array(B.bones); torso = lambda w: np.array([k.split("_")[0] in ("pelvis", "spine", "thigh") for k in nb[w.argmax(1)]])
    v = o.v(over); x = d["x"][v].astype(float); a, r = pol(x); zb = float(np.median(y[:, 2])) - 0.012; m = (x[:, 2] < zb) & torso(d["W"][v]); A = 72; bins = lambda t: ((t + np.pi) / (2 * np.pi) * A).astype(int) % A
    c_ = o.cloud(over); p = c_.P[c_.P[:, 2] < zb + 0.004]; pa, pr = pol(p); j_ = cKDTree(x).query(p)[1]; k_ = torso(d["W"][v][j_]); p, pa, pr = p[k_], pa[k_], pr[k_]
    lo = p[:, 2].min(); Z = 12; zi = lambda z_: np.clip((zb - z_) / (zb - lo) * (Z - 1), 0, Z - 1); wrap = lambda g: np.concatenate([g, g, g])
    def grid(a_, r_, z_, fn):
        g = np.full((A, Z), np.nan); c = bins(a_) * Z + np.round(zi(z_)).astype(int)
        for k in np.unique(c):
            g[k // Z, k % Z] = fn(r_[c == k])
        ok = ~np.isnan(g); q = np.argwhere(ok); q3 = np.vstack([q + [k * A, 0] for k in (-1, 0, 1)]); al = np.argwhere(np.ones_like(ok)); return np.tile(g[ok], 3)[cKDTree(q3 * [1.0, 1.5]).query(al * [1.0, 1.5])[1]].reshape(A, Z)
    sk = torso(W) & (X[:, 2] < zb + 0.02) & (X[:, 2] > lo - 0.02); sa, sr = pol(X[sk]); S = grid(sa, sr, X[sk, 2], np.max); J = grid(pa, pr, p[:, 2], np.median)
    J = np.maximum(gf(wrap(J), (2.6, 1.3), mode=("wrap", "nearest"))[A:2 * A], gf(wrap(S), (1.6, 1), mode=("wrap", "nearest"))[A:2 * A] + 0.014)
    from scipy.ndimage import map_coordinates as mc
    at = lambda a_, z_: mc(wrap(J), [(a_ + np.pi) / (2 * np.pi) * A - 0.5 + A, zi(z_)], order=1, mode="nearest")
    raw = np.full(A, np.nan); b = bins(pa)
    for k in np.unique(b):
        raw[k] = p[b == k, 2].min()
    g = ~np.isnan(raw); raw = np.interp(np.arange(-A, 2 * A), np.nonzero(np.tile(g, 3))[0] - A, np.tile(raw[g], 3)); hem = g1(np.minimum(raw, np.median(raw) + 0.02), 5)
    H = lambda a_, q: np.interp((a_ + np.pi) / (2 * np.pi) * A - 0.5, np.arange(-A, 2 * A), q)
    k = np.clip((zb - H(a[m], hem)) / np.maximum(zb - H(a[m], raw), 0.02), 0.5, 3.0); zn = zb - (zb - x[m, 2]) * k; t = np.clip((zb - x[m, 2]) / 0.035, 0, 1); vn = vnormals(x, o.sub(over)[1])[m]; inner = (vn[:, 0] * np.sin(a[m]) - vn[:, 1] * np.cos(a[m])) < -0.1; rn = r[m] + (at(a[m], zn) - 0.0055 * inner - r[m]) * t; zn = zn + 0.0025 * inner * (k > 0)
    if len(x) < 1600:                                                        # few points: the lowest ones go on the hem itself
        low = zn < H(a[m], hem) + 0.012; zn[low & ~inner] = H(a[m], hem)[low & ~inner]
    q = x.copy(); q[m] = np.stack([cen[0] + np.sin(a[m]) * rn, cen[1] - np.cos(a[m]) * rn, zn], 1); keep = o.x0.copy(); o.x0 = d["x"].astype(float).copy(); d["x"][v] = q
    follow(o, over, None, [n for n in o.names if n.startswith(("lace", f"fringe_{over}", f"roll_{over}"))]); mv = keep; o.x0 = mv
    jv, jt = o.v(over), None; jx = d["x"][jv].astype(float); q = jx[:, 2] < zb + 0.02; jv, jx = jv[q], jx[q]; ds, js = cKDTree(X).query(jx, k=12); q = 1 / (ds + 0.012); q /= q.sum(1, keepdims=True); fade = np.clip((zb + 0.02 - jx[:, 2]) / 0.04, 0, 1)[:, None]
    d["W"][jv] = ((1 - fade) * d["W"][jv] + fade * (W[js] * q[..., None]).sum(1)).astype(d["W"].dtype); jt = cKDTree(jx)
    v = o.v(base); x = d["x"][v].astype(float); a, r = pol(x); zh = H(a, hem); fade = (np.clip((zb + 0.02 - x[:, 2]) / 0.04, 0, 1) * np.clip((x[:, 2] - zh + 0.07) / 0.06, 0, 1) * torso(d["W"][v]))[:, None]; dd, jj = jt.query(x, k=3); q = 1 / (dd + 0.004); q /= q.sum(1, keepdims=True); d["W"][v] = ((1 - fade) * d["W"][v] + fade * (d["W"][jv][jj] * q[..., None]).sum(1)).astype(d["W"].dtype); m = torso(d["W"][v]) & (x[:, 2] < zb + 0.004) & (x[:, 2] > zh - 0.07); top = at(a, np.maximum(x[:, 2], zh)) - 0.0035 + np.maximum(zh - x[:, 2], 0) * 1.3; m &= r > top
    x[m] = np.stack([cen[0] + np.sin(a[m]) * top[m], cen[1] - np.cos(a[m]) * top[m], x[m, 2]], 1); d["x"][v] = x
    return int(m.sum())


def unfold(o, n, skin, lod):
    """Little faces that lie turned over in crushed cloth are eased out."""
    v, F = o.sub(n); x = o.d["x"][v].astype(float); u, c = edges(F); rim = np.unique(u[c == 1]); dr = cKDTree(x[rim]).query(x)[0] if len(rim) else np.full(len(x), 9.0); k = 0
    for _ in range(4):
        e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); fn = unit(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]])); key = np.sort(e, 1); q = np.lexsort(key.T); key = key[q]; f = np.tile(np.arange(len(F)), 3)[q]; j = np.nonzero((key[1:] == key[:-1]).all(1))[0]
        a, b = f[j], f[j + 1]; sharp = (fn[a] * fn[b]).sum(1) < -0.1; bad = np.zeros(len(x), bool); bad[F[np.r_[a[sharp], b[sharp]]].ravel()] = True; bad &= dr > 0.03
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        lab = connected_components(coo_matrix((np.ones((~sharp).sum()), (a[~sharp], b[~sharp])), (len(F), len(F))), directed=False)[1]; cnt = np.bincount(lab); isl = np.zeros(len(x), bool); isl[F[(cnt[lab] < 7) & np.isin(np.arange(len(F)), np.r_[a[sharp], b[sharp]])].ravel()] = True; bad |= isl & (dr > 0.003) & (_ < 3)
        if not bad.any():
            break
        k = max(k, int(bad.sum())); w = np.zeros(len(x)); w[bad] = 0.8; big = n in ("cloak", "cape", "kirtle"); bad = dilate(F, bad, 2 if n == "cloak" else 0) & (dr > 0.012); w[bad] = 0.8; w[dilate(F, bad, 4 if big else 1) & ~bad & (dr > 0.02)] = 0.45; x = smooth(x, F, w, Flat() if n == "cloak" else skin, -9 if n == "cloak" else 0.004, None, (36 if big else 14) if lod == 0 else 6)
    o.d["x"][v] = x; return k


def even(o, n, rounds, sel=None):
    """Bone weights change slowly over a cloth: no steps when the arms come down."""
    from scipy.sparse import coo_matrix, diags
    v, F = o.sub(n); W = o.d["W"][v].astype(float); u, _ = edges(F); a, b = u.T; k = len(v); A = coo_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), (k, k)).tocsr(); A = diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A; w = W.copy()
    m = np.ones((k, 1)) if sel is None else sel(v)[:, None] * 1.0
    for _ in range(rounds):
        w += 0.7 * m * (A @ w - w)
    top = np.sort(w, 1)[:, -4][:, None]; w = np.where(w >= top, w, 0); o.d["W"][v] = (w / w.sum(1, keepdims=True)).astype(o.d["W"].dtype)


def reweight(o, n, X, W, skin, sel, hi=0.034):
    """Cloth that lies close moves with the skin under it, so that neither comes through the other."""
    v = o.v(n); x = o.d["x"][v].astype(float); v = v[sel(v)]; x = o.d["x"][v].astype(float); h = np.abs(skin(x)[0]); d, i = cKDTree(X).query(x, k=4); q = 1 / (d + 1e-3); q /= q.sum(1, keepdims=True)
    a = np.clip((hi - h) / 0.014, 0, 1)[:, None]; w = (1 - a) * o.d["W"][v] + a * (W[i] * q[..., None]).sum(1); top = np.sort(w, 1)[:, -4][:, None]; w = np.where(w >= top, w, 0); o.d["W"][v] = (w / w.sum(1, keepdims=True)).astype(o.d["W"].dtype)


def seam(o, B):
    """The two halves of the hood were mapped with a zigzag border over the brow: cut on the middle line, each side with the hide of its own half (mirrored where it runs out)."""
    d = o.d; f = np.nonzero(o.f("hood"))[0]; uv = d["uv"][f]; F = d["F"][f]; key = np.concatenate([F[..., None].astype(float), np.round(uv * 4096)], 2).reshape(-1, 3); _, c = np.unique(key, axis=0, return_inverse=True); c = c.reshape(-1, 3)
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = c.max() + 1; _, lab = connected_components(coo_matrix((np.ones(2 * len(c)), (np.r_[c[:, 0], c[:, 1]], np.r_[c[:, 1], c[:, 2]])), (n, n)), directed=False); lab = lab[c[:, 0]]
    cx = d["x"][F].mean(1); side = {}
    for l in np.unique(lab):
        k = lab == l
        if k.sum() > 60:
            side[l] = np.sign(np.median(cx[k][:, 0]))
    if sorted(side.values()) != [-1.0, 1.0]:
        return f"no two halves ({len(side)})"
    zone = np.abs(cx[:, 0]) < 0.05; zone &= cx[:, 2] > B.H("head")[2] + 0.05
    cross = zone & (d["x"][F][:, :, 0].min(1) < -1e-4) & (d["x"][F][:, :, 0].max(1) > 1e-4); T = [[], [], [], [], []]; new = {}; xs, ws, x0 = [], [], []; vec = [q for q in VEC if q in d]; add = {q: [] for q in vec}
    def cut(a, b):
        k = (min(a, b), max(a, b))
        if k not in new:
            a, b = k; t = d["x"][a, 0] / (d["x"][a, 0] - d["x"][b, 0]); new[k] = len(d["x"]) + len(x0); x0.append(o.x0[a] + (o.x0[b] - o.x0[a]) * t)
            for q in vec:
                add[q].append(d[q][a] + (d[q][b] - d[q][a]) * t)
        return new[k]
    nf, src, bc = [], [], []
    for t in np.nonzero(cross)[0]:
        g = d["x"][F[t], 0]; I = np.eye(3); poly = {1: [], -1: []}
        for i in range(3):
            j = (i + 1) % 3; sg = 1 if g[i] >= 0 else -1; poly[sg].append((F[t][i], I[i]))
            if (g[i] >= 0) != (g[j] >= 0):
                q = g[i] / (g[i] - g[j]); w = (cut(F[t][i], F[t][j]), I[i] + (I[j] - I[i]) * q); poly[1].append(w); poly[-1].append(w)
        for sg in (1, -1):
            for i in range(1, len(poly[sg]) - 1):
                tr = [poly[sg][0], poly[sg][i], poly[sg][i + 1]]; nf.append([w[0] for w in tr]); bc.append(np.stack([w[1] for w in tr])); src.append(t)
    if x0:
        for q in vec:
            d[q] = np.vstack([d[q], np.array(add[q], d[q].dtype)])
        o.x0 = np.vstack([o.x0, np.array(x0)])
    src = np.array(src, int); bc = np.array(bc); gone = np.zeros(len(d["F"]), bool); gone[f[cross]] = True; ins = {q: np.einsum("fij,fjk->fik", bc, d[q][f[src]]) for q in ("N", "uv", "uv2", "col")}; ins["F"] = np.array(nf); mi, pt = d["mi"][f[src]], d["part"][f[src]]
    la = np.r_[lab[~cross], lab[src]]; zo = np.r_[zone[~cross], np.ones(len(src), bool)]; fr = np.r_[f[~cross] - np.cumsum(gone)[f[~cross]], (~gone).sum() + np.arange(len(src))]; o.drop(gone)
    for q in ins:
        d[q] = np.concatenate([d[q], ins[q].astype(d[q].dtype)])
    d["mi"] = np.r_[d["mi"], mi]; d["part"] = np.r_[d["part"], pt]
    X = d["x"].astype(float); c = X[d["F"][fr]].mean(1); sg = np.sign(c[:, 0]); own = np.array([side.get(l, 0) for l in la]); wrong = zo & (own != 0) & (own != sg); k = 0
    for s_ in (1.0, -1.0):
        good = fr[(own == s_) & (sg == s_)]; bad = fr[wrong & (sg == s_)]
        if not len(bad) or not len(good):
            continue
        G = d["F"][good]; bs = np.array([(i, j, 6 - i - j) for i in range(7) for j in range(7 - i)], float) / 6; P = np.einsum("bk,fkj->fbj", bs, X[G]).reshape(-1, 3); t = cKDTree(P)
        for q in ("uv", "uv2"):
            U = np.einsum("bk,fkj->fbj", bs, d[q][good]).reshape(-1, 2); p = X[d["F"][bad]].reshape(-1, 3); i = t.query(p)[1]; j = t.query(2 * P[i] - p)[1]; u = U[j].reshape(-1, 3, 2); d[q][bad] = u
        k += len(bad)
    return f"seam {len(x0)} cut, {k} remapped"


def layers(o, skin, nk, lod):
    d = o.d; say = []
    tops = []
    gap = 0.0026 if lod == 0 else 0.005
    for n in UP:
        if not o.has(n):
            continue
        v, F = o.sub(n); x = d["x"][v].astype(float); z = x.copy()
        if tops:
            x = under(x, F, join([t for t in tops]), gap * (2 if o.has("cape") else 1), 0.010 if n == "cape" else 0.034 if n == "shift" or o.has("cape") or o.has("mail") else 0.016, sel=None if n != "cape" or nk is None else np.arcsin(np.clip(unit(x - (nk + [0, 0.012, -0.140]))[:, 2], -1, 1)) < np.radians(38))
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
        if n == "kirtle":                                                       # steps in the outline of the sleeve
            bad |= arm
        bad = dilate(F, bad, (3 if lod == 0 else 1) if under_ else 1) & z
        w = np.zeros(len(v)); w[bad] = 0.6; w[dilate(F, bad, 1) & z & ~bad] = 0.3
        if bad.any():
            lo = 0.005 if n in ("coat", "kirtle", "tunic") else 0.011
            y = smooth(x, F, w, skin, lo, 0.030 if n in ("coat", "kirtle", "tunic") else 0.05, 90 if lod == 0 else 30); d["x"][v] = y; say.append(f"{n} {int(bad.sum())}")
    say.append("holes closed " + str({n: k for n in ("hood", "cape", "jerkin", "mail", "sash", "cloak", "coat", "kirtle", "tunic", "mask") if o.has(n) for k in [fill(o, n, wr=[B.H("hand_l"), B.H("hand_r")])] if k})); dom = np.array(B.bones)[d["W"].argmax(1)]
    if o.has("cape"):                                                       # its gathered neck lies down under the hood
        f = o.f("cape"); CAPE.update(uv=d["uv"][f].copy(), uv2=d["uv2"][f].copy(), mi=d["mi"][f][0], col=d["col"][f][0, 0])
        for n in ("fringe_cape", "roll_cape0", "roll_cape1", "roll_cape2"):
            if o.has(n):
                q = np.nonzero(o.f(n))[0]; y = unit(d["x"][d["F"][q]].mean(1) - (nk + [0, 0.012, -0.140])); m = np.zeros(len(d["F"]), bool); m[q[np.arcsin(y[:, 2]) > np.radians(24)]] = True; o.drop(m)
        say.append(f"cowl {cowl(o, B, X, BF, b['W'], lod)}"); dom = np.array(B.bones)[d["W"].argmax(1)]
    if base:
        for sd in {"tiund_lagleader": "lr", "islander_gaelwoman": "l"}.get(cid, ""):      # sleeves that hung out of the bracers or lay crushed round the wrist: off, for the filler to make new
            a_, e_, h_ = B.H(f"upperarm_{sd}"), B.H(f"lowerarm_{sd}"), B.H(f"hand_{sd}"); ax = unit(h_ - a_); f = np.nonzero(o.f(base) | (o.f(f"fringe_{base}") if o.has(f"fringe_{base}") else False))[0]; q = d["x"][d["F"][f]].mean(1); z_ = (q - a_) @ ax; r_ = np.linalg.norm(q - a_ - z_[:, None] * ax, axis=1); el_z = (e_ - a_) @ ax; on = np.array([k_.startswith(("upperarm", "lowerarm", "hand")) and k_.endswith(sd) for k_ in np.array(B.bones)[d["W"][d["F"][f]].sum(1).argmax(1)]], bool) & (r_ < 0.30)
            if o.has(f"guard_{sd}"):
                zg = ((d["x"][o.v(f"guard_{sd}")] - a_) @ ax).min(); bad = on & ((z_ > zg + 0.012) | (z_ > el_z - 0.10) & (skin(q)[0] > 0.030))
            else:
                bad = on & (z_ > el_z + 0.35 * ((h_ - a_) @ ax - el_z))
            m = np.zeros(len(d["F"]), bool); m[f[bad]] = True; o.drop(m); say.append(f"sleeve {sd} off -{int(m.sum())}")
        say.append(f"sleeve filler {sleeves(o, B, X, BF, b['W'], skin, over, base)}"); dom = np.array(B.bones)[d["W"].argmax(1)]
        if cid == "islander_gaelwoman":                                     # a clean cuff
            a_, h_ = B.H("upperarm_l"), B.H("hand_l"); ax = unit(h_ - a_); z_ = (d["x"] - a_) @ ax; clip(o, base, np.where(np.array([k_.startswith(("lowerarm", "hand")) and k_.endswith("l") for k_ in np.array(B.bones)[d["W"].argmax(1)]], bool), (h_ - a_) @ ax - 0.024 + 0.10 * (d["x"][:, 1] - h_[1]) - z_, 1.0)); dom = np.array(B.bones)[d["W"].argmax(1)]
    if over and base:
        say.append(f"skirt {skirt(o, B, X, b['W'], over, base)}")
    if o.has("hood"):
        say.append(seam(o, B)); dom = np.array(B.bones)[d["W"].argmax(1)]
    if o.has("apron"):
        say.append(f"waist {waist(o, B, X, BF, b['W'], base)}")
    k = {n: unfold(o, n, skin, lod) for n in ("hood", "cape", "sash", "jerkin", "coat", "kirtle", "tunic", "mask") if o.has(n)}; say.append("unfolded " + str({n: q for n, q in k.items() if q}))
    if base:
        dom = np.array(B.bones)[d["W"].argmax(1)]; arm = np.array([k.startswith(("upperarm", "lowerarm")) for k in dom]); hip = np.array([k.split("_")[0] in ("spine", "pelvis", "clavicle") for k in dom]); hip |= np.array([k.startswith("thigh") for k in dom]) & (d["x"][:, 2] > B.H("thigh_l")[2] - 0.06) & (over is not None)
        reweight(o, base, X, b["W"], skin, lambda v: arm[v] | hip[v])
        even(o, base, (24, 10, 4)[lod], lambda v: arm[v])
        if o.has("apron"):                                                   # it goes with the dress behind it, seated too
            q = o.v(base); av = o.v("apron"); t, i = cKDTree(d["x"][q]).query(d["x"][av], k=6); w = 1 / (t + 0.004); w /= w.sum(1, keepdims=True); y = (d["W"][q][i] * w[..., None]).sum(1); top = np.sort(y, 1)[:, -4][:, None]; y = np.where(y >= top, y, 0); d["W"][av] = (y / y.sum(1, keepdims=True)).astype(d["W"].dtype)
            for k in ("sit", "cower", "kneel_tend"):
                if k in d:
                    d[k][av] = (d[k][q][i] * w[..., None]).sum(1)
            even(o, "apron", (30, 10, 3)[lod])
        if over:
            reweight(o, over, X, b["W"], skin, lambda v: d["x"][v][:, 2] > B.H("pelvis")[2] + 0.06, 0.06)
            for n in ("sash", "bandolier"):
                if o.has(n):
                    q = o.v(over); reweight(o, n, d["x"][q].astype(float), d["W"][q], o.cloud(over, skin), lambda v: v == v, 0.05)
    # --- the coat ends inside the neck of what is worn over it
    if over and base == "coat":
        c = o.cloud(over, skin)
        for n in ("coat", "fringe_coat"):
            if not o.has(n):
                continue
            f = np.nonzero(o.f(n))[0]; q = d["x"][d["F"][f]].mean(1); h, l, nn = c(q)
            up = (q[:, 2] > nk[2] - 0.17) & (np.hypot(q[:, 0], q[:, 1] - nk[1]) < 0.185) & (np.abs(q[:, 0]) < 0.165) & ((l > 0.004) | (h > 0.001) if n == "coat" else (l > -1))
            m = np.zeros(len(d["F"]), bool); m[f[up]] = True; o.drop(m); say.append(f"{n} collar -{int(up.sum())}")
    el_ = lambda: np.degrees(np.arcsin(np.clip(unit(d["x"] - (nk + [0, 0.012, -0.140]))[:, 2], -1, 1))); az_ = lambda: np.arctan2(d["x"][:, 0], -(d["x"][:, 1] - nk[1] - 0.012))
    if over and base == "coat":
        clip(o, "coat", 30 - el_())
    elif o.has("cloak") and base:                                           # ragged where the cloak hid it: a plain round neck instead
        clip(o, base, 40 - 6 * np.cos(az_()) - el_())
        q = f"fringe_{base}"; f = np.nonzero(o.f(q))[0]; m = np.zeros(len(d["F"]), bool); m[f[(el_()[d["F"][f]] > 20).any(1)]] = True; o.drop(m)
    if o.has("apron"):                                                      # the apron ends under the belt
        y = d["x"][o.v("belt")]; a = np.arctan2(y[:, 0], -y[:, 1]); q = az_(); zt = np.array([y[np.abs((a - t + np.pi) % (2 * np.pi) - np.pi) < 0.25][:, 2].max(initial=y[:, 2].min()) for t in np.linspace(-np.pi, np.pi, 41)]); clip(o, "apron", np.interp(np.arctan2(d["x"][:, 0], -d["x"][:, 1]), np.linspace(-np.pi, np.pi, 41), zt) - 0.008 - d["x"][:, 2])
        v, F = o.sub("apron"); x = d["x"][v].astype(float); d["x"][v] = smooth(x, F, np.full(len(v), 0.35), o.cloud(base, skin), 0.003, 0.013, 24 if lod == 0 else 8)
        follow(o, "apron", None, ["fringe_apron"])
    if o.has("mask") and over == "jerkin":                                  # torn neck: a round one
        clip(o, "jerkin", 41 - 9 * np.cos(az_()) - el_())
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
    for clip_, fr in ((("idle", 0), ("idle", 120), ("walk", 14), ("walk", 47)) if lod == 0 else (("idle", 0),)) if o.has("cape") or o.has("cloak") else (("idle", 0),):      # under capes again as the arms hang and swing: always further in
        S_ = B.skinmats(B.clip_loc(clip_, fr)); q = d["x"].astype(float); w = d["W"].astype(float); q0 = lbs(S_, w, q); d["x"] = q0.copy(); keep = o.x0; o.x0 = q0.copy()
        sk_ = Cloud(lbs(S_, b["W"].astype(float), X), BF, 0.012)
        if (clip_, fr) == ("idle", 0):                                        # what only crumples when the arms come down
            k = {}
            for n in ("cloak", "cape", "coat", "kirtle", "tunic"):
                if o.has(n) and not o.has(f"tuft_{n}"):
                    k[n] = unfold(o, n, sk_, lod); follow(o, n, None, [q_ for q_ in o.names if q_.startswith((f"fringe_{n}", f"roll_{n}", f"tuft_{n}"))])
            for n in ("cape", "hood", "jerkin", "sash", "coat", "kirtle", "tunic"):      # linings of hems stay behind the cloth
                if not o.has(n):
                    continue
                v, F = o.sub(n); x = d["x"][v].astype(float); fn = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); q_ = x[F].mean(1); out_ = (unit(fn) * sk_.normal(q_)).sum(1)
                a_ = np.zeros(len(x), bool); a_[F[out_ < -0.15].ravel()] = True; b_ = np.zeros(len(x), bool); b_[F[out_ > 0.15].ravel()] = True; a_ &= ~b_
                if a_.any() and a_.mean() < 0.4:
                    for _ in range(2):
                        c_ = Cloud(x, F[out_ > 0.15], 0.004); h, l, nn = c_(x[a_]); x[a_] -= nn * (np.clip(h + 0.003, 0, 0.02) * (h < 0.02) * (l < 0.012))[:, None]
                    d["x"][v] = x
            for n, least in ():
                if o.has(n):
                    v, F = o.sub(n); x = d["x"][v].astype(float); top_z = float((np.asarray(S_)[B.bones.index("neck_01")] @ np.r_[nk, 1])[2]) - 0.14; F = F[(x[F][:, :, 2] > top_z).all(1)]; d["x"][v] = over_(x, F, sk_, least, 3); follow(o, n, None, [q_ for q_ in o.names if q_.startswith((f"fringe_{n}", f"roll_{n}"))])
            if base:
                v = o.v(base); v = v[np.array([k_.startswith(("upperarm", "lowerarm")) for k_ in np.array(B.bones)[d["W"][v].argmax(1)]])]
                for _ in range(2):
                    h, l, nn = sk_(d["x"][v].astype(float)); m = (h < 0.0045) & (h > -0.03) & (l < 0.02); d["x"][v] += (nn * ((0.0045 - h) * m)[:, None]).astype("f4")
                if over:
                    v, T = o.sub(base); d["x"][v] = under(d["x"][v].astype(float), T, o.cloud(over, sk_), 0.0028, 0.045 if over == "mail" else 0.030, sel=None if over == "mail" else np.array([k_.split("_")[0] in ("pelvis", "spine", "thigh", "calf") for k_ in np.array(B.bones)[d["W"][v].argmax(1)]]), rounds=3, lat=0.005, slope=0.4)
                    h, l, nn = sk_(d["x"][v].astype(float)); m = (h < 0.002) & (h > -0.03) & (l < 0.02); d["x"][v] += (nn * ((0.002 - h) * m)[:, None]).astype("f4")
            say.append("in idle " + str({n: q_ for n, q_ in k.items() if q_}))
        top_ = join([o.cloud(n, sk_) for n in ("cape", "cloak") if o.has(n)])
        for n in [] if top_ is None else [n for n in o.names if o.has(n) and n not in ("hood", "cape", "cloak", "aventail") and not n.startswith(("float", "roll_hood", "fringe_hood", "roll_cape", "fringe_cape", "fringe_cloak", "tuft", "brooch", "cloak", "ker", "horn", "cap"))]:
            w_, T = o.sub(n); y = under(d["x"][w_].astype(float), T, top_, 0.004, 0.022, sel=None if n != "kirtle" else ~np.array([k.startswith("lowerarm") for k in dom[w_]]), rounds=2, lat=0.004, slope=0.6); t = y - q0[w_]; l = np.linalg.norm(t, axis=1); d["x"][w_] = q0[w_] + t * np.minimum(1, 0.018 / np.maximum(l, 1e-9))[:, None]
        m = np.linalg.norm(d["x"] - q0, axis=1) > 1e-4; q[m] = unlbs(S_, w[m], d["x"][m].astype(float)); d["x"] = q.astype("f4"); o.x0 = keep
    if o.has("lace0"):                                                    # side laces lie on the jerkin
        c = o.cloud(over, skin) if over else None
        for n in [q for q in o.names if q.startswith("lace") and q[4:5] in "01" and o.has(q)]:
            v = o.v(n); h, l, nn = c(d["x"][v]); m = (h < 0.0022) & (h > -0.03) & (l < 0.012); d["x"][v] += (nn * ((0.0022 - h) * m)[:, None]).astype("f4")
    if o.has("shift"):                                                       # it ends a little way in under the garments
        sf = np.nonzero(o.f("shift"))[0]; v = o.v("shift"); c = join([o.cloud(n, skin) for n in UP if n != "shift" and o.has(n)]); l = np.zeros(len(d["x"])); x = d["x"][v]; h, l_, nn = c(x); op = v[((l_ > 0.006) | (h > 0)) & (np.hypot(x[:, 0], x[:, 1] - nk[1]) < 0.150) & (x[:, 2] > nk[2] - 0.17)]
        far = np.ones(len(d["x"]), bool)
        if len(op):
            far[v] = (cKDTree(d["x"][op]).query(x)[0] > 0.035) | (np.hypot(x[:, 0], x[:, 1] - nk[1]) > 0.165)
        m = np.zeros(len(d["F"]), bool); m[sf] = far[d["F"][sf]].any(1)
        for clip_, k_ in (("sit", "sit"), ("cower", "cower"), ("run", "")) if base else ():      # nor does it come out when she sits
            S_ = B.skinmats(B.clip_loc(clip_, 60 if k_ else 10)); y = lbs(S_, d["W"].astype(float), d["x"].astype(float) + (d[k_] if k_ in d else 0)); bv, bF = o.sub(base); c = Cloud(y[bv], bF, 0.006, Cloud(lbs(S_, b["W"].astype(float), X), BF, 0.012)); q = d["x"][d["F"][sf]].mean(1); h, l, nn = c(y[d["F"][sf]].mean(1)); m[sf] |= (h > 0.001) & (l < 0.012) & (np.hypot(q[:, 0], q[:, 1] - nk[1]) > 0.135)
        o.drop(m); say.append(f"shift -{int(m.sum())}")
    if cid == "tiund_lagleader":                                            # his sleeves go into the bracers: no cloth hangs off the elbow
        q = o.v(base); y = d["x"][q].astype(float); h, l, nn = skin(y); near = np.zeros(len(q), bool); past = near.copy()
        for sd in "lr":
            a_, e_, h_ = B.H(f"upperarm_{sd}"), B.H(f"lowerarm_{sd}"), B.H(f"hand_{sd}"); ax = unit(h_ - a_); z_ = (y - a_) @ ax; on = np.array([k_.startswith(("upperarm", "lowerarm", "hand")) and k_.endswith(sd) for k_ in np.array(B.bones)[d["W"][q].argmax(1)]], bool); near |= on & (z_ > (e_ - a_) @ ax - 0.09) & (h > 0.011); past |= on & (z_ > ((d["x"][o.v(f"guard_{sd}")] - a_) @ ax).min() + 0.045)
        t, i = cKDTree(X).query(y[near]); sn = vnormals(X, BF)[i]; d["x"][q[near]] = X[i] + sn * 0.009 + (lambda e: e - (e * sn).sum(1, keepdims=True) * sn)(y[near] - X[i]) * 0.25
        m = np.zeros(len(d["x"]), bool); m[q[past]] = True; F_ = d["F"]; m = m[F_].any(1) & (o.f(base) | (o.f(f"fringe_{base}") if o.has(f"fringe_{base}") else False)); o.drop(m); say.append(f"in the bracers {int(near.sum())}, -{int(m.sum())}"); n0 = len(d["F"]); t_ = sleeves(o, B, X, BF, b["W"], skin, over, base); q = np.abs(d["x"][d["F"]].mean(1)[:, 0]); m = (np.arange(len(q)) >= n0) & (q < 0.5 * (B.H("upperarm_l")[0] + B.H("lowerarm_l")[0])); o.drop(m); say.append(f"filler again {t_ - int(m.sum())}")
    if cid.endswith("watch") and o.has("hood"):                            # the crushed end of his hood under the chin is cut off
        q = d["x"].astype(float); g = np.where((q[:, 1] < nk[1]) & (np.abs(q[:, 0] - 0.025) < 0.05), q[:, 2] - (nk[2] + 0.006 - np.maximum(q[:, 0] - 0.015, 0) * 0.9), 1.0); clip(o, "hood", g); q = d["x"].astype(float)
        low = (q[:, 1] < nk[1]) & (np.abs(q[:, 0] - 0.025) < 0.05) & (q[:, 2] < nk[2] + 0.006 - np.maximum(q[:, 0] - 0.015, 0) * 0.9); o.drop(low[d["F"]].any(1) & np.any([o.f(n) for n in o.names if n.startswith(("fringe_hood", "roll_hood"))], 0))
    say.append("late holes " + str({n: k for n in ("hood", "cape", "cloak", "coat", "jerkin", "mail", "sash", "kirtle", "tunic") if o.has(n) for k in [fill(o, n, 0.22, wr=[B.H("hand_l"), B.H("hand_r")])] if k}))
    gone = np.zeros(len(d["F"]), bool); bn_ = np.array(B.bones)      # what always lies under another garment, well inside its edges, goes: it can never come through
    for n, edge, inner, arms in (("cape", 0.075, ("coat", "kirtle", "tunic", "jerkin", "mail", "sash", "bandolier"), True), ("cloak", 0.13, ("kirtle", "tunic"), False), ("sash", 0.035, ("mail", "jerkin", "coat"), False), ("mail", 0.05, ("coat",), True), ("jerkin", 0.05, ("coat",), False)):
        if not o.has(n):
            continue
        c = o.cloud(n, skin); v, F = o.sub(n); u, k = edges(F); x = d["x"][v]; r = np.unique(u[k == 1]); r = x[r][x[r][:, 2] < nk[2] - 0.05] if n in ("cape", "cloak") else x[r]
        if not len(r):
            continue
        r = cKDTree(r)
        for q in inner:
            f = np.nonzero(o.f(q))[0]
            if len(f):
                y = d["x"][d["F"][f]].mean(1); h, l, _ = c(y); arm = np.array([k_.startswith(("upperarm", "lowerarm")) for k_ in bn_[d["W"][d["F"][f][:, 0]].argmax(1)]], bool); gone[f[(h < (0.002 if n in ("cape", "cloak") else 0.022)) & (h > -0.09) & (l < 0.008) & (r.query(y)[0] > edge) & (arms | ~arm)]] = True
    if base and lod == 0:                                                   # breeches that would come through the skirt of the coat
        v, F = o.sub(base); f = np.nonzero(np.any([o.f(n) for n in ("breeks", "hose") if o.has(n)] or [np.zeros(len(d["F"]), bool)], 0))[0]; out = np.zeros(len(f), bool); deep = np.ones(len(f), bool)
        for clip_, fr in (("idle", 0), ("walk", 0), ("walk", 14), ("walk", 34), ("walk", 48), ("run", 0), ("run", 10), ("run", 22), ("run", 33), ("creep", 30), ("creep", 60), ("net_throw", 40)):
            S_ = B.skinmats(B.clip_loc(clip_, fr)); q = lbs(S_, d["W"].astype(float), d["x"].astype(float)); c = Cloud(q[v], F, 0.006, Cloud(lbs(S_, b["W"].astype(float), X), BF, 0.012)); y = q[d["F"][f]].mean(1); h, l, _ = c(y)
            if clip_ == "idle":
                u, k = edges(F); r = np.unique(u[k == 1]); deep = (h < 0.02) & (h > -0.2) & (l < 0.03) & (cKDTree(q[v][r]).query(y)[0] > 0.05)
            out |= deep & (h > -0.002) & (h < 0.06) & (l < 0.010)
        gone[f[out]] = True; say.append(f"breeches through -{int(out.sum())}")
    if o.has("cape") and lod == 0:                                          # nor what would come through the cape in some move (sleeves excepted: they do go under its edge)
        v, F = o.sub("cape"); f = np.nonzero(np.any([o.f(n) for n in o.names if n in ("jerkin", "mail", "sash", "bandolier", "coat") or n.startswith(("fringe_sash", "roll_sash"))], 0) & ~gone)[0]
        arm = np.array([k_.startswith(("upperarm", "lowerarm")) for k_ in bn_[d["W"][d["F"][f]].sum(1).argmax(1)]], bool); f = f[~arm | ~o.f("coat")[f]]; deep = np.ones(len(f), bool); out = np.zeros(len(f), bool)
        for clip_, fr in (("idle", 0), ("walk", 0), ("walk", 17), ("walk", 34), ("walk", 50), ("run", 0), ("run", 11), ("run", 22), ("run", 33), ("creep", 0), ("creep", 25), ("creep", 30), ("creep", 50), ("net_throw", 20), ("net_throw", 40), ("net_throw", 60)):
            S_ = B.skinmats(B.clip_loc(clip_, fr)); q = lbs(S_, d["W"].astype(float), d["x"].astype(float)); c = Cloud(q[v], F, 0.006, Cloud(lbs(S_, b["W"].astype(float), X), BF, 0.012)); y = q[d["F"][f]].mean(1); h, l, _ = c(y)
            if clip_ == "idle":
                u, k = edges(F); r = np.unique(u[k == 1]); z_ = q[v][r]; r = z_[z_[:, 2] < np.quantile(z_[:, 2], 0.6)]; deep = (np.abs(h) < 0.09) & (l < 0.012) & (cKDTree(r).query(y)[0] > 0.022)
            out |= deep & (h > -0.002) & (h < 0.09) & (l < 0.010)
        gone[f[out]] = True; say.append(f"through the cape -{int(out.sum())}")
    o.drop(gone); say.append(f"under others -{int(gone.sum())}")
    if o.has("apron"):                                                       # the dress right behind the apron is never seen, and would come through it when she runs
        c = o.cloud("apron", skin); v = o.v("apron"); q = o.v(base); y = d["x"][q].astype(float); h, l, nn = c(y); near = (np.abs(h) < 0.07) & (l < 0.05) & (y[:, 1] < 0.03) & (y[:, 2] < np.median(d["x"][o.v("belt")][:, 2]) - 0.02)      # that dress moves exactly as the apron does
        q, y, h, l, nn = q[near], y[near], h[near], l[near], nn[near]; t, i = cKDTree(d["x"][v]).query(y, k=5); w = 1 / (t + 0.002); w /= w.sum(1, keepdims=True); f = np.clip(1.2 - l / 0.04, 0, 1)[:, None]; m = d["W"][q] * (1 - f) + (d["W"][v][i] * w[..., None]).sum(1) * f; top = np.sort(m, 1)[:, -4][:, None]; m = np.where(m >= top, m, 0); d["W"][q] = (m / m.sum(1, keepdims=True)).astype(d["W"].dtype)
        for k in ("sit", "cower", "kneel_tend"):
            if k in d:
                d[k][q] = d[k][q] * (1 - f) + (d[k][v][i] * w[..., None]).sum(1) * f
        d["x"][q] = y - nn * (np.clip(h + 0.0045, 0, 0.05) * (l < 0.012))[:, None]
        v, F = o.sub("apron"); u, k = edges(F); r = cKDTree(d["x"][v][np.unique(u[k == 1])]); f = np.nonzero(o.f(base))[0]; y = d["x"][d["F"][f]].mean(1); h, l, _ = c(y); m = np.zeros(len(d["F"]), bool); m[f[(h < 0.004) & (h > -0.10) & (l < 0.012) & (r.query(y)[0] > 0.012) & (y[:, 2] < np.median(d["x"][o.v("belt")][:, 2]) - 0.03)]] = True; deep = m.copy(); deep[f] &= r.query(y)[0] > 0.045; out = np.zeros(len(m), bool)
        for clip_, fr, k_ in (("idle", 0, ""), ("walk", 0, ""), ("walk", 11, ""), ("walk", 22, ""), ("walk", 34, ""), ("walk", 45, ""), ("walk", 56, ""), ("run", 0, ""), ("run", 11, ""), ("run", 22, ""), ("run", 33, ""), ("sit", 60, "sit"), ("cower", 60, "cower"), ("kneel_tend", 20, "kneel_tend")):      # .. in none of her moves
            S_ = B.skinmats(B.clip_loc(clip_, fr)); q = lbs(S_, d["W"].astype(float), d["x"].astype(float) + (d[k_] if k_ in d else 0)); c = Cloud(q[v], F, 0.006, Cloud(lbs(S_, b["W"].astype(float), X), BF, 0.012)); h, l, _ = c(q[d["F"]][m].mean(1)); m[np.nonzero(m)[0][(l > 0.010) | (h < -0.12)]] = False; e = np.nonzero(deep)[0]; h, l, _ = c(q[d["F"][e]].mean(1)); out[e[(h > -0.0015) & (l < 0.008)]] = True
        m |= out
        o.drop(m); say.append(f"behind the apron -{int(m.sum())}")
    if False:
        say.append(f"never seen -{int(m.sum())}")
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
    S_ = B.skinmats(B.clip_loc("idle", 0)); xp = lbs(S_, d["W"].astype(float), d["x"].astype(float)); Mi = np.linalg.inv(np.einsum("vb,bij->vij", d["W"].astype(float), np.asarray(S_)[:, :3, :3]) + 1e-9 * np.eye(3))      # shaded as they hang with the arms down, turned back to the bind pose
    for i in big:
        f = d["part"] == i
        if o.names[i] in ("shift", "cap", "cap_rivets", "cap_liner") or o.names[i].startswith("fringe"):
            continue
        N = corner_normals(xp, d["F"][f], 62); N = unit(np.einsum("fcij,fcj->fci", Mi[d["F"][f]], N)); m = dilate(d["F"][f], mv, 1)[d["F"][f]].any(1); a = d["N"][f]; a[m] = N[m]; d["N"][f] = a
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

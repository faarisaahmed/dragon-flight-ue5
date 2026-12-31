"""Round two, step 2 (numpy, outfits venv): the clothes of wear.py joined with the body and the gear of round one, in a new atlas.

  bl.py --cmd <C.PY> Tools/Photoreal/people/make.py <id>[,<id>] [--nopaint]
      <id>_g.npz (gather.py), <id>_m.npz (mend.py: gear, scarf, hair), <id>_w.npz (wear.py), src/<id>_outfit_*.png (round one's atlas)
      -> <id>_n.npz (pieces, all levels) and People/textures/<id>_outfit_{BaseColor,Normal,ORM}.png

Every sheet is pushed clear of the one under it; cloth that lies covered under another sheet is taken away (nothing can come through that is not there);
hems are turned in, so that an edge has thickness; seams, weave and quilting run with the flat pattern. Gear keeps its painted texels: its pieces
of the old atlas are only moved.
"""
import json
import os
import sys
import time

import numpy as np
from PIL import Image
from scipy import ndimage as ND
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import build as BD  # noqa: E402
import common as C  # noqa: E402
import fitw  # noqa: E402
import mend as MD  # noqa: E402
import remesh as RM  # noqa: E402
from body import Body, lbs, unlbs, vnormals  # noqa: E402
import cloths as M  # noqa: E402
from rast import interp, raster  # noqa: E402

np.seterr(all="ignore")
unit = BD.unit
SRC = os.path.join(C.CACHE, "src")
ORDER = ("breeks", "coat", "tunic", "kirtle", "jerkin", "mail", "apron", "bandolier", "sash", "cape", "hood", "aventail", "cloak", "kerchief")
CLOTH = ORDER                                                                   # made anew; everything else of the old outfit is gear
GAP = dict(jerkin=0.007, mail=0.003, apron=0.003, sash=0.004, bandolier=0.004, cape=0.006, hood=0.004, aventail=0.003, cloak=0.004)
COVER = {"coat": ("jerkin", "mail", "cape"), "tunic": (), "kirtle": ("apron", "cloak"), "jerkin": ("cape", "sash"), "mail": ("sash",), "sash": ("cape",), "bandolier": ("cape",), "cape": ("hood",)}
MARGIN = dict(jerkin=0.050, mail=0.050, apron=0.045, cape=0.040, sash=0.030, hood=0.030, aventail=0.035, cloak=0.060)
BC = np.array([[4, 0, 0], [0, 4, 0], [0, 0, 4], [2, 2, 0], [0, 2, 2], [2, 0, 2], [1.4, 1.3, 1.3]]) / 4.0
KEYS = ()                                                                       # no pose shapes any more: the bones carry the cloth
H1, H2 = 1.75, 3.4                                                              # coarser triangles of LOD 1 and 2


class Cloud:
    """A sheet as points with normals and their distance to its rim."""
    def __init__(s, x, F, rim, step=0.006):
        N = vnormals(x, F); e = np.linalg.norm(x[F] - x[np.roll(F, 1, 1)], axis=2).max(); n = max(2, int(np.ceil(e / step))); n = min(n, 5)
        b = np.array([(i, j, n - i - j) for i in range(n + 1) for j in range(n + 1 - i)], float) / n
        s.P = np.einsum("bk,fkj->fbj", b, x[F]).reshape(-1, 3); s.N = unit(np.einsum("bk,fkj->fbj", b, N[F]).reshape(-1, 3)); s.t = cKDTree(s.P)
        s.d = cKDTree(x[rim]).query(s.P)[0] if len(rim) else np.full(len(s.P), 9.0)

    def __call__(s, q, k=6):
        d, i = s.t.query(q, k=k, workers=6); w = 1 / (d + 1e-4) ** 2; w /= w.sum(1, keepdims=True); n = unit((s.N[i] * w[..., None]).sum(1)); p = (s.P[i] * w[..., None]).sum(1); h = ((q - p) * n).sum(1)
        return h, np.linalg.norm(q - p - n * h[:, None], axis=1), n, (s.d[i] * w).sum(1)


def rim_of(F):
    return np.unique(RM.border(F))


def fair(x, F, rounds):
    """A clean cut edge: every free border made fair along itself (without shrinking), the cloth beside it follows."""
    e = RM.border(F); n = len(x); r = np.zeros(n, bool); r[e.ravel()] = True; k = np.bincount(e.ravel(), minlength=n); y = x.copy(); A = fitw.adj(F, n)
    for i in range(2 * rounds):
        a = np.zeros_like(y); np.add.at(a, e[:, 0], y[e[:, 1]]); np.add.at(a, e[:, 1], y[e[:, 0]]); m = k == 2; d = a[m] / 2 - y[m]; y[m] += (0.5 if i % 2 == 0 else -0.52) * d
    u = y - x; w = u.copy()
    for _ in range(6):
        w = np.where(r[:, None], u, 0.9 * A(w))
    return x + w


def throat(q, neck, mouth_z):
    """The hood's narrow front under the chin had crumpled into a rope of folds: it is cut away, the hood stands open over the cape."""
    x, F = q["xi"], q["F"]; c = x[F].mean(1); k = ~((c[:, 2] < mouth_z) & (c[:, 1] < neck[1] - 0.02) & (np.abs(c[:, 0] - neck[0]) < 0.062))
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    for _ in range(4):                                                          # no scraps, no single triangles hanging by a corner
        f = F[k]; e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1); u, i, c = np.unique(e, axis=0, return_inverse=True, return_counts=True); free = (c[i.ravel()] == 1).reshape(3, -1).sum(0); j = np.nonzero(k)[0]; near = np.abs(x[f].mean(1) - [neck[0], neck[1], mouth_z]).max(1) < 0.16
        k[j[(free >= 2) & near]] = False; f = F[k]; _, l = connected_components(coo_matrix((np.ones(2 * len(f)), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (len(x),) * 2), directed=False); l = l[f[:, 0]]; k[np.nonzero(k)[0][l != np.bincount(l).argmax()]] = False
    for n in ("F", "uv", "pid"):
        q[n] = q[n][k]


def spread(u, A, k=8, f=0.93):
    """A push spreads out over the cloth, never less than asked for."""
    s = u.copy()
    for _ in range(k):
        s = np.maximum(f * A(s), u)
    return s


def simple(loops):
    """Loops that touch themselves in a point are taken apart there."""
    out = []
    for l in loops:
        st, at = [], {}
        for v in l:
            if v in at:
                i = at[v]; sub = st[i:]; out += [sub] if len(sub) > 2 else []
                for u in sub[1:]:
                    at.pop(u, None)
                st = st[:i + 1]
            else:
                at[v] = len(st); st.append(v)
        out += [st] if len(st) > 2 else []
    return out


def close_darts(q, wide=0.016, deep=0.14):
    """An open dart in the edge of a hide (a narrow notch in a neckline) is sewn shut: a hem round it would stand up in two horns."""
    x, F, uv, pid, k = q["xi"], q["F"], q["uv"], q["pid"], 0
    for _ in range(4):                                                                 # border points that all but touch are one point
        b = np.unique(RM.border(F)); d, j = cKDTree(x[b]).query(x[b], k=2); m = np.arange(len(x)); used = set()
        for i in np.argsort(d[:, 1]):
            u, v = int(b[i]), int(b[j[i, 1]])
            if d[i, 1] < 0.006 and u not in used and v not in used:
                used |= {u, v}; m[v] = u; x[u] = (x[u] + x[v]) / 2; q["W"][u] = (q["W"][u] + q["W"][v]) / 2
        G = m[F]; ok = (G[:, 0] != G[:, 1]) & (G[:, 1] != G[:, 2]) & (G[:, 0] != G[:, 2]); F, uv, pid = G[ok], uv[ok], pid[ok]
        _, f = np.unique(np.sort(F, 1), axis=0, return_index=True); f.sort(); F, uv, pid = F[f], uv[f], pid[f]
        if not used:
            break
    say = []
    for _ in range(3):                                                                 # small triangles that lie face down in the seam go, and what stands alone after that
        n = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); c = x[F].mean(1); a = np.linalg.norm(n, axis=1); o = n / np.maximum(a, 1e-12)[:, None]; j = cKDTree(c).query(c, k=24)[1]; ok = (o * BD.unit(n[j].sum(1))).sum(1) > 0.2; say.append(int((~ok).sum()))
        for _ in range(3):
            e = np.sort(np.stack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 1), 2); G = e[ok].reshape(-1, 2); key = lambda z: z[..., 0] * len(x) + z[..., 1]; u, m = np.unique(key(G), return_counts=True); k3 = np.isin(key(e), u[m > 1]).sum(1); ok &= k3 > 0
            ok &= ~((np.isin(key(e), u[m == 1]).sum(1) == 2) & (a < np.median(a) * 0.5))
        F, uv, pid = F[ok], uv[ok], pid[ok]
    print("   triangles face down " + " -> ".join(map(str, say)), flush=True)
    for _ in range(40):
        best = None
        for l in simple(RM.loops(RM.border(F))):
            p = x[l]; m = len(l); s = np.r_[0, np.cumsum(np.linalg.norm(np.roll(p, -1, 0) - p, axis=1))]
            if s[-1] < 0.2:                                                            # a hole in the cloth
                best = 9, l; break
            for a in range(m):
                for h in range(2, min(m // 2, 40)):
                    b = (a + h) % m; arc = (s[b] - s[a]) % s[-1]
                    if arc > deep:
                        break
                    d = np.linalg.norm(p[a] - p[b])
                    if d < wide and arc > 0.024 and arc > 3 * d and (best is None or arc - 3 * d > best[0]):
                        best = arc - 3 * d, [l[(a + i) % m] for i in range(h + 1)]
        if best is None:
            break
        l = best[1]; at = {int(v): (int(pid[f]), uv[f, c]) for f, c in zip(*np.nonzero(np.isin(F, l))) for v in (F[f, c],)}; ps = at[l[len(l) // 2]][0]; g = lambda i: at[i][1] if at[i][0] == ps else at[min((j for j in l if at[j][0] == ps), key=lambda j: np.linalg.norm(x[j] - x[i]))][1]; fs = []; us = []
        while len(l) > 2:
            m = len(l); d = [np.linalg.norm(x[l[i - 1]] - x[l[(i + 1) % m]]) for i in range(m)]; i = int(np.argmin(d)); t = [l[(i + 1) % m], l[i], l[i - 1]]; fs.append(t); us.append([g(j) for j in t]); l.pop(i)
        F, uv, pid = np.vstack([F, fs]), np.concatenate([uv, np.asarray(us, uv.dtype)]), np.r_[pid, np.full(len(fs), ps, pid.dtype)]; k += 1
    if k:
        print(f"   {k} open darts sewn shut", flush=True)
    on = np.zeros(len(x), bool); on[RM.border(F)] = True; e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); e = np.unique(np.concatenate([e, e[:, ::-1]]), axis=0); say = []
    for _ in range(14):                                                                # where the two sides of the seam lapped over each other they are drawn apart
        n = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); c = x[F].mean(1); o = BD.unit(n); down = (o * BD.unit(n[cKDTree(c).query(c, k=30)[1]].sum(1))).sum(1) < 0.3; say.append(int(down.sum()))
        if not down.any():
            break
        t = np.zeros(len(x), bool); t[F[down]] = True; t[F[t[F].any(1)]] = True; t &= ~on; g = np.zeros_like(x); w = np.zeros(len(x)); np.add.at(g, e[:, 0], x[e[:, 1]]); np.add.at(w, e[:, 0], 1); x[t] = 0.4 * x[t] + 0.6 * g[t] / w[t, None]
    for _ in range(3):                                                                 # what is left of it at the edge itself goes
        n = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); c = x[F].mean(1); down = (BD.unit(n) * BD.unit(n[cKDTree(c).query(c, k=30)[1]].sum(1))).sum(1) < 0.3; ok = ~(down & (on[F].sum(1) > 1)); F, uv, pid = F[ok], uv[ok], pid[ok]; on[:] = False; on[RM.border(F)] = True
    b = RM.border(F)
    for _ in range(6):
        g = np.zeros_like(x); w = np.zeros(len(x)); np.add.at(g, b[:, 0], x[b[:, 1]]); np.add.at(g, b[:, 1], x[b[:, 0]]); np.add.at(w, b.ravel(), 1); t = w == 2; x[t] = 0.5 * x[t] + 0.25 * g[t]
    print(f"   lapped seam {say[0]} -> {say[-1]}", flush=True)
    v = np.unique(F); m = np.zeros(len(x), np.int64); m[v] = np.arange(len(v)); n = len(x)
    for key in list(q):
        if key in ("xi", "W", "x"):
            q[key] = (x if key == "xi" else q[key])[v]
    q["sh"] = {c: a[v] for c, a in q["sh"].items()}; q["F"], q["uv"], q["pid"] = m[F], uv, pid; return q


class Man:
    def __init__(s, cid):
        s.cid, s.B = cid, Body(cid); z = np.load(os.path.join(C.CACHE, cid + "_w.npz")); s.S = s.B.skinmats(s.B.clip_loc(str(z["i0"]), 0)); s.w = {}
        for n in z["names"]:
            n = str(n); q = {k: z[f"{n}.{k}"] for k in ("F", "uv", "pid", "W", "x", "idle", "panels", "hi_x", "hi_F", "hi_uv", "hi_pid")}; q["edges"] = json.loads(str(z[f"{n}.edges"])); q["thick"] = float(z[f"{n}.thick"]); q["sh"] = {k: z[f"{n}.sh_{k}"].astype(float) for k in KEYS if f"{n}.sh_{k}" in z.files}
            q["F"] = q["F"].astype(np.int64); q["xi"] = q.pop("idle").astype(float); q["W"] = q["W"].astype(float); q = close_darts(q) if n in ("jerkin", "kerchief", "cloak") else q; q["rim"] = rim_of(q["F"]); s.w[n] = q
        m = np.load(os.path.join(C.CACHE, cid + "_m.npz")); s.m = {}
        for k in m.files:
            a, _, b = k.partition(".")
            if b:
                s.m.setdefault(a, {})[b] = m[k]
        s.linen = m["linen"]; s.bones = m["bones"]; g = np.load(os.path.join(C.CACHE, cid + "_g.npz")); s.g = {}
        for k in g.files:
            a, _, b = k.partition(".")
            if b and a in ("body", "eyes", "mouth", "brows", "lashes"):
                s.g.setdefault(a, {})[b] = g[k]

    # ---------------------------------------------------------------- order of the sheets, in the pose people stand in
        if "kirtle" in s.w:                                                      # the neckline of the gown lies over the linen, not in it
            q = s.w["kirtle"]; x = q["xi"]; b = s.g["body"]; sk = lbs(s.S, b["W"].astype(float), b["x"].astype(float)); f = b["F"][(sk[b["F"]][..., 2] < s.B.L["neck_z"] + 0.08).all(1) & (sk[b["F"]][..., 2] > s.B.L["shoulder_z"] - 0.35).all(1)]; c = MD.Cloud(sk, f, 0.008); A = fitw.adj(q["F"], len(x)); top = x[:, 2] > s.B.L["shoulder_z"] - 0.22
            on = np.zeros(len(x), bool); on[np.unique(RM.border(q["F"]))] = True; on &= top; rd = cKDTree(x[on]).query(x)[0]; g = np.clip((0.075 - rd) / 0.045, 0, 1) * top
            for _ in range(6):
                h, l, n = c(x); u = n * (np.clip(0.0105 - h, 0, 0.02) * (h > -0.03) * g)[:, None]; u = np.where(np.linalg.norm(A(u), axis=1)[:, None] > np.linalg.norm(u, axis=1)[:, None], A(u), u); x = x + u
            q["xi"] = x

    def tight(s, parts, out, gap=0.0015):
        """Cloth runs under a belt, a wrist guard, a winding: it is drawn in there, not cut."""
        for i, n in enumerate([k for k in ORDER if k in s.w and k not in ("cloak", "cape", "hood", "aventail", "kerchief")]):
            q = s.w[n]; A = fitw.adj(q["F"], len(q["xi"])); u = np.zeros((len(q["xi"]), 3)); top = [k for k in ("sash", "apron", "jerkin", "mail", "coat", "tunic", "kirtle") if k in s.w]; g = gap + 0.0014 * (top.index(n) if n in top else 3)
            for P in parts:
                c = P.mean(0); a = np.linalg.svd(P - c, full_matrices=False)[2]; ring = np.ptp(P[:, 2]) < 0.12; ax = np.array([0, 0, 1.0]) if ring else a[0]
                if ring and n == "breeks":
                    continue
                e1 = unit(np.cross(ax, [0.3, 1, 0.2])); e2 = np.cross(ax, e1)
                f = lambda p: ((p - c) @ e1, (p - c) @ e2, (p - c) @ ax)
                gx, gy, gz = f(P); gr = np.hypot(gx, gy); R = np.median(gr); t = cKDTree(np.column_stack([gx / gr * R, gy / gr * R, gz])); vx, vy, vz = f(q["xi"]); r = np.hypot(vx, vy); d, k = t.query(np.column_stack([vx / r * R, vy / r * R, vz]), k=10); rg = gr[k].min(1)
                b = (d[:, 0] < 0.011) & (r < rg + 0.055) & (r > rg - 0.03) & (q["W"][:, [s.B.bi[z] for z in s.B.bones if z.startswith(("lowerarm", "hand"))]].sum(1) > 0.3 if not ring and c[2] > 0.65 else q["W"][:, [s.B.bi[z] for z in s.B.bones if z.startswith(("upperarm", "lowerarm", "hand"))]].sum(1) < 0.2 if ring else True); w = np.where(b, np.maximum(r - (rg - g), 0), 0); w = spread(w[:, None], A, 7, 0.86)
                u -= (e1 * (vx / r)[:, None] + e2 * (vy / r)[:, None]) * w
            q["xi"] = q["xi"] + u; q["belt"] = np.clip(np.linalg.norm(u, axis=1) / 0.001, 0, 1)

    def arm(s, L, n):
        q = L[n]; pn = s.w[n]["panels"]; return np.array([str(p).startswith("sleeve") for p in pn])[q["pid"]]

    def clear(s, L, rounds=5):
        """Each sheet outside the ones under it: the outer one is lifted over the calmed shape of the inner one, then the inner one is laid in under the outer."""
        names = [n for n in ORDER if n in L and n not in ("breeks", "kerchief")]; say = {}; soft = {}
        for n in names:
            x = L[n]["xi"].copy(); A = fitw.adj(L[n]["F"], len(x)); rim = np.zeros(len(x), bool); rim[L[n]["rim"]] = True
            for _ in range(14):
                x = np.where(rim[:, None], x, 0.5 * x + 0.5 * A(x))
            soft[n] = x
        def part(n, u):                                                          # a sleeve beside the trunk is not under what the trunk wears
            return L[u]["F"][~s.arm(L, u)] if n not in ("cape", "cloak", "aventail") and not (n == "mail" and u == "coat") else L[u]["F"]
        for i, n in enumerate(names[1:], 1):
            q = L[n]; A = fitw.adj(q["F"], len(q["xi"])); below = [u for u in names[:i] if not (n == "hood" and u != "cape")]; g = GAP[n]; under = [Cloud(soft[u] if n != "cloak" else L[u]["xi"], part(n, u), L[u]["rim"]) for u in below]; free = 1 - spread(q["belt"][:, None], A, 5, 0.75) if "belt" in q else 1.0; T = q["F"]
            if n == "aventail":                                                  # the mail hangs over the smoke mask, not through it
                d = s.m["outfit0"]; pn = [p["name"] if isinstance(p, dict) else p for p in json.loads(str(d["parts"]))]; mf = d["F"][np.isin(d["part"], [k for k, p in enumerate(pn) if p in ("mask", "mask_tie")])]
                if len(mf):
                    under.append(Cloud(lbs(s.S, d["W"].astype(float), d["x"].astype(float)), mf.astype(np.int64), [], 0.004)); g = 0.005
            if n == "cloak":                                                     # it stands off the back, more the lower
                t = np.clip((s.B.L["shoulder_z"] - 0.06 - q["xi"][:, 2]) / 0.32, 0, 1); g = g + (0.030 if s.cid.endswith("oldman") else 0.006) * t * t * (3 - 2 * t)
                if s.cid.endswith("gaelwoman"):                                  # the shawl's collar stands off the throat, which turns inside it
                    g = g + 0.004; T_ = s.B.tri[(s.B.co[s.B.tri][:, :, 2] > s.B.L["neck_z"] - 0.10).all(1)]; under.append(Cloud(lbs(s.S, s.B.W, s.B.co), T_, []))
            for r in range(rounds):
                x = q["xi"]; tot = np.zeros_like(x)
                for c in under:
                    h, l, nn, rd = c(x); d = nn * np.where((h < g) & (h > -0.045) & (l < 0.012), g - h, 0)[:, None]; m = np.linalg.norm(d, axis=1) > np.linalg.norm(tot, axis=1); tot[m] = d[m]
                for _ in range(5):
                    tot = 0.5 * tot + 0.5 * A(tot)
                q["xi"] = x + tot * 1.15 * free
        for i, n in reversed(list(enumerate(names[:-1]))):
            q = L[n]; A = fitw.adj(q["F"], len(q["xi"])); up = [(o, Cloud(L[o]["xi"], L[o]["F"], L[o]["rim"], 0.005)) for o in names[i + 1:] if o != "hood" or n == "cape"]; arm = np.zeros(len(q["xi"]), bool); arm[q["F"][s.arm(L, n)].ravel()] = True; ln = np.zeros((1, 1))
            for r in range(3):
                x = q["xi"]; tot = np.zeros_like(x)
                for o, c in up:
                    h, l, nn, rd = c(x); ok = (h > -0.003) & (h < (0.04 if o == "cloak" else 0.022)) & (l < (0.012 if o == "cloak" else 0.004)) & (~arm | (o in ("cape", "mail", "aventail", "cloak"))); d = -nn * np.where(ok, h + 0.003, 0)[:, None]; m = np.linalg.norm(d, axis=1) > np.linalg.norm(tot, axis=1); tot[m] = d[m]
                ln = np.linalg.norm(tot, axis=1, keepdims=True); dr = A(tot) + tot; q["xi"] = x + unit(np.where(ln > 0, tot, dr)) * spread(ln, A, 4, 0.7)
            say[n] = f"{100 * float((ln > 0.001).mean()):.0f}%"
        return say

    def covered(s, L, n):
        """Faces of a sheet that lie well inside another one's border."""
        q = L[n]; m = len(q["xi"]); deep = np.full(m, -1.0); arm = np.zeros(m, bool); arm[q["F"][s.arm(L, n)].ravel()] = True; A = fitw.adj(q["F"], m)
        for o in COVER.get(n, ()):
            if o not in L:
                continue
            rm = L[o]["rim"]; rm = rm[L[o]["xi"][rm, 2] < s.B.L["neck_z"] - 0.09] if o == "cape" else rm; c = Cloud(L[o]["xi"], L[o]["F"], rm, 0.008); h, l, _, rd = c(q["xi"]); ok = (h < 0.012) & (~arm | (o in ("cape", "mail", "aventail"))) & (h > -0.07) & (l < 0.012)
            deep = np.maximum(deep, np.where(ok, np.minimum(rd - (np.where(q["xi"][:, 2] < s.B.H("pelvis")[2] + 0.10, 0.018, MARGIN[o]) if o == "jerkin" and n == "coat" else 0.040 if o == "cloak" else MARGIN[o]), 0.05), -0.03))          # a coat's skirt goes on for two centimetres under the jerkin's hem, no more: it moves with it
        if "cape" in L and n in ("coat", "jerkin", "sash", "bandolier"):         # nothing of the lower layers stands up inside the hood
            r = L["cape"]["xi"][L["cape"]["rim"]]; o = lbs(s.S, np.eye(len(s.B.bones))[[s.B.bi["neck_01"]]], s.B.H("neck_01")[None])[0]; k = np.linalg.norm(r[:, :2] - o[:2], axis=1) < 0.14; x = q["xi"]; deep = np.maximum(deep, np.minimum(x[:, 2] - (np.percentile(r[k, 2], 20) - 0.035), 0.16 - np.linalg.norm(x[:, :2] - o[:2], axis=1)).clip(-0.03, 0.05))
        if (deep > 0).sum() < 12:
            return None
        for _ in range(10):
            deep = 0.4 * deep + 0.6 * A(deep[:, None])[:, 0]
        return -deep

    def cut(s, L, n, f):
        """The sheet cut along f = 0 (f > 0 stays): a line, not the triangles' teeth. The cut edge lies out of sight and gets no hem."""
        from drape import clip
        q = L[n]; k = [q["xi"], q["x"], q["W"]]; X, F, uv, _, _, src = clip(np.hstack(k), q["F"], q["uv"], np.zeros((len(f), 2)), np.zeros(len(f), int), f, 0.004); nw = q["W"].shape[1]; g, _, _, _, _, _ = clip(np.column_stack([f, f]), q["F"], q["uv"], np.zeros((len(f), 2)), np.zeros(len(f), int), f, 0.004)
        W = np.maximum(X[:, 6:6 + nw], 0); W = np.maximum(W - np.sort(W, 1)[:, -5][:, None], 0); L[n] = dict(q, xi=X[:, :3], x=X[:, 3:6], W=W / W.sum(1, keepdims=True), F=F, uv=uv, pid=q["pid"][src], sh={}, rim=rim_of(F), cut=np.abs(g[:, 0]) < 1e-6)

    # ---------------------------------------------------------------- the sheets of one level
    def level(s, lod):
        if lod == 0:
            return {n: dict(F=q["F"], uv=q["uv"], pid=q["pid"], xi=q["xi"], x=q["x"].astype(float), W=q["W"], sh=q["sh"], rim=q["rim"]) for n, q in s.w.items()}
        L = {}
        for n, q in s.w.items():
            e = np.linalg.norm(q["xi"][q["F"]] - q["xi"][np.roll(q["F"], 1, 1)], axis=2); h = np.median(e) * (H1, H2)[lod - 1]
            F, uv, pid, A = RM.remesh(q["F"], q["uv"], q["pid"], dict(xi=q["xi"], x=q["x"].astype(float), W=q["W"], **{"sh_" + k: v for k, v in q["sh"].items()}), h)
            W = A["W"]; t = np.sort(W, 1)[:, -4][:, None]; W = np.where(W >= t, W, 0); W /= W.sum(1, keepdims=True); L[n] = dict(F=F, uv=uv, pid=pid, xi=A["xi"], x=A["x"], W=W, sh={k: A["sh_" + k] for k in q["sh"]}, rim=rim_of(F))
        return L

    def hem(s, q, N, n):
        """The turned-in edge: every free border goes round and back inside, so it has thickness from all sides."""
        F, x = q["F"], q["xi"]; e = RM.border(F); t = 0.0022 if n in ("mail", "aventail") else 0.0065 if n in ("cape", "jerkin") else 0.009 if n == "hood" else 0.0042; w = 0.012
        ed = {(int(a), int(b)): f for f, T in enumerate(F) for a, b in ((T[0], T[1]), (T[1], T[2]), (T[2], T[0]))}; fi = np.array([ed[(int(a), int(b))] for a, b in e]); k = ~q["cut"][e].all(1) if "cut" in q else np.ones(len(e), bool); e, fi = e[k], fi[k]
        if not len(e):
            return None
        d = unit(x[e[:, 1]] - x[e[:, 0]]); fn = unit(np.cross(x[F[fi, 1]] - x[F[fi, 0]], x[F[fi, 2]] - x[F[fi, 0]])); inw = np.cross(fn, d); vi, inv = np.unique(e, return_inverse=True); inv = inv.reshape(-1, 2); I, M_ = np.zeros((len(vi), 3)), np.zeros((len(vi), 3))
        for j in (0, 1):
            np.add.at(I, inv[:, j], inw); np.add.at(M_, inv[:, j], fn)
        I = unit(I); M_ = unit(M_ + N[vi])
        for _ in range(4):                                                      # even along the edge: no teeth where a triangle stands askew
            for V in (I, M_):
                a_, c_ = np.zeros_like(V), np.zeros(len(V))
                for j in (0, 1):
                    np.add.at(a_, inv[:, j], V[inv[:, 1 - j]]); np.add.at(c_, inv[:, j], 1)
                V[:] = unit(V + a_)
            I = unit(I - M_ * (I * M_).sum(1, keepdims=True))
        y = np.vstack([x[vi] - I * 0.28 * t - M_ * 0.5 * t, x[vi] + I * w - M_ * t])          # round the edge, then back inside
        c = lambda f, v: np.argmax(F[f] == v[:, None], 1); ua, ub = q["uv"][fi, c(fi, e[:, 0])], q["uv"][fi, c(fi, e[:, 1])]; uc = q["uv"][fi].mean(1); p = np.stack([-(ub - ua)[:, 1], (ub - ua)[:, 0]], 1); p = unit(p); p *= np.sign(((uc - ua) * p).sum(1))[:, None]
        o = len(x); a, b, z = e[:, 0], e[:, 1], len(vi); a1, b1, a2, b2 = o + inv[:, 0], o + inv[:, 1], o + z + inv[:, 0], o + z + inv[:, 1]; T = np.concatenate([np.stack(k, 1) for k in ((b, a, a1), (b, a1, b1), (b1, a1, a2), (b1, a2, b2))]); p1, p2 = p * 0.003, p * w; U = np.concatenate([np.stack(k, 1) for k in ((ub, ua, ua + p1), (ub, ua + p1, ub + p1), (ub + p1, ua + p1, ua + p2), (ub + p1, ua + p2, ub + p2))])
        n0, n1, n2 = unit(0.75 * M_ - 0.65 * I), unit(-I - 0.1 * M_), unit(-M_ - 0.1 * I); g = lambda V, j: V[inv[:, j]]; NN = np.concatenate([np.stack(k, 1) for k in ((g(n0, 1), g(n0, 0), g(n1, 0)), (g(n0, 1), g(n1, 0), g(n1, 1)), (g(n1, 1), g(n1, 0), g(n2, 0)), (g(n1, 1), g(n2, 0), g(n2, 1)))])
        return dict(vi=vi, y=y, F=T, uv=U, N=NN, out=I, pid=np.tile(q["pid"][fi], 4))

    def shift(s, d, lod):
        """The linen at the neck, laid anew over the untouched skin (round one had drawn the skin in under it, which tore the neck)."""
        pn = [p["name"] if isinstance(p, dict) else p for p in json.loads(str(d["parts"]))]
        if "shift" not in pn:
            return {}
        x, F, N, uv, W, m2 = MD.shift(s.B, s.g, lod, 0.0 if "mask" in pn else 0.062, s.linen); xi = lbs(s.S, W, x); b = s.g["body"]; sk = lbs(s.S, b["W"].astype(float), b["x"].astype(float)); dd, j = cKDTree(sk).query(xi, k=8); u = 1 / (dd + 0.004); W = np.einsum("nk,nkb->nb", u / u.sum(1, keepdims=True), b["W"][j].astype(float)); t = np.maximum(np.sort(W, 1)[:, -5][:, None], 0); W = np.maximum(W - t, 0); W /= W.sum(1, keepdims=True)          # thin linen on the skin moves as the skin does
        x = unlbs(s.S, W, xi); A = fitw.adj(F, len(x)); main = next(s.w[n] for n in ("coat", "tunic", "kirtle") if n in s.w); c = Cloud(main["xi"], main["F"], main["rim"], 0.005); sk = lbs(s.S, b["W"].astype(float), b["x"].astype(float)); f = b["F"][(sk[b["F"]][..., 2] < s.B.L["neck_z"] + 0.08).all(1) & (sk[b["F"]][..., 2] > s.B.L["shoulder_z"] - 0.35).all(1)]; k = MD.Cloud(sk, f, 0.008)
        for _ in range(5):
            h, l, n, rd = c(xi); u = -n * np.where((h > -0.003) & (h < 0.03) & (l < 0.008), h + 0.003, 0)[:, None]; u = 0.5 * u + 0.5 * A(u); xi = xi + u; h, l, n = k(xi); xi += n * np.where((h < 0.0022) & (h > -0.03), 0.0022 - h, 0)[:, None]
        x = unlbs(s.S, W, xi); i = pn.index("shift"); keep = d["part"] != i; o = len(d["x"]); m = len(F); r = dict(x=np.vstack([d["x"], x]), W=np.vstack([d["W"], W])); add = dict(F=F + o, N=N, uv=uv, uv2=m2, col=np.tile(np.array([0, 1, 0, 0], "f4"), (m, 3, 1)), mi=np.ones(m, int), part=np.full(m, i))
        for q, v in add.items():
            r[q] = np.concatenate([d[q][keep], v])
        for q in KEYS:
            if q in d:
                r[q] = np.vstack([d[q], np.zeros_like(x)])
        return r

    def gear(s, lod):
        """Round one's fittings, laid on the new cloth."""
        d = dict(s.m[f"outfit{lod}"]); d.update(s.shift(d, lod)); pn = [p["name"] if isinstance(p, dict) else p for p in json.loads(str(d["parts"]))]; new = set(s.w)
        drop = [i for i, n in enumerate(pn) if (n in new) or n.startswith(("fringe", "fur_", "roll_hood"))]              # frayed cards and fur tufts; the turned-in hem takes their place
        k = ~np.isin(d["part"], drop); x, W = d["x"].astype(float), d["W"].astype(float); xi = lbs(s.S, W, x)
        if "hose" in pn and "kirtle" in s.w:                                    # her stockings are a sheet of their own now
            k &= d["part"] != pn.index("hose"); kn = np.isin(d["part"], [i for i, n in enumerate(pn) if n in ("kertail", "kerchief_knot", "kerchief_end0", "kerchief_end1")]); xi = xi.copy(); xi[np.unique(d["F"][kn])] += [0, -0.007, 0.001]          # the knot sits in the drawn cloth
        if "shift" in pn:                                                       # the linen under the clothes ends a little inside their neck
            i = d["part"] == pn.index("shift"); v = np.unique(d["F"][i]); hid = np.zeros(len(x), bool)
            for n in ("coat", "tunic", "kirtle", "jerkin", "mail", "cloak"):
                if n in s.w:
                    h, l, _, rd = Cloud(s.w[n]["xi"], s.w[n]["F"], s.w[n]["rim"], 0.008)(xi[v]); hid[v] |= (h < (0.03 if n == "kirtle" else 0.012)) & (h > -0.06) & (l < 0.012) & (rd > {"kirtle": 0.010, "cloak": 0.05}.get(n, 0.016))
            k &= ~(i & hid[d["F"]].all(1))
        if "nal" in pn:                                                          # the knitted cap: round, without the corners of the turned-up brim
            nv = np.unique(d["F"][np.isin(d["part"], [pn.index("nal"), pn.index("nal_brim")])]); q = xi[nv]; c = q.mean(0); r = np.hypot(*(q[:, :2] - c[:2]).T); th = np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]); low = q[:, 2] < q[:, 2].min() + 0.07; at = np.linspace(-np.pi, np.pi, 73)[:-1]
            top = np.array([np.max(np.where(low & (np.abs(np.angle(np.exp(1j * (th - a)))) < 0.09), r, 0)) for a in at]); f = np.fft.rfft(np.where(top > 0, top, np.median(top[top > 0]))); f[5:] = 0; dr = np.fft.irfft(f, 72) - top
            u = np.clip(np.interp(th, np.r_[at, np.pi], np.r_[dr, dr[0]]), -0.02, 0.012) * np.clip((q[:, 2].min() + 0.10 - q[:, 2]) / 0.04, 0, 1); q[:, :2] += (q[:, :2] - c[:2]) / np.maximum(r, 1e-4)[:, None] * u[:, None]; xi = xi.copy(); xi[nv] = q
        return d, pn, k, xi, W

    def reseat(s, L, lod, d, pn, k, xi, W):
        host = lambda n: "jerkin" if n.startswith("lace") and "jerkin" in L else next(k for k in ("coat", "tunic") if k in L) if n.startswith("sash_end") else "sash" if n.startswith("sash_") else "hood" if n.startswith("roll_hood") else "cape" if n.startswith("roll_cape") else "mail" if n.startswith("mcord") else "cloak" if n.startswith(("brooch", "cloak_t", "tuft_cloak")) else \
            "*" if n.startswith(("line", "sinker", "float", "lag_tab", "hood_patch")) else None
        old = {n: d["F"][d["part"] == i] for i, n in enumerate(pn) if n in L}; say = []; sh = {q: d[q].astype(float).copy() if q in d else np.zeros_like(xi) for q in KEYS}; xi, W = xi.copy(), W.copy()
        # the knife hangs against the cloth and goes with it, not a hand's breadth out in the air
        kn = np.isin(d["part"], [i for i, n in enumerate(pn) if n.startswith(("sheath", "chape", "knife")) and "thong" not in n]); th = np.isin(d["part"], [i for i, n in enumerate(pn) if n.startswith("knife_thong")])
        if kn.any():
            v = np.unique(d["F"][kn]); hs = [n for n in L if n in ("coat", "tunic", "kirtle", "apron", "jerkin", "mail")]; o = np.r_[0, np.cumsum([len(L[n]["xi"]) for n in hs])]; Xn = np.vstack([L[n]["xi"] for n in hs]); Wn = np.vstack([L[n]["W"] for n in hs]); Fn = np.vstack([L[n]["F"][~s.arm(L, n)] + a for n, a in zip(hs, o)]); c = Cloud(Xn, Fn, []); q0 = xi[v].copy(); q = q0.copy()
            for _ in range(8):
                h, l, nn, _r = c(q); m = nn[np.argsort(h)[: max(len(h) // 5, 4)]].mean(0) * [1, 1, 0]; q = q - unit(m) * (h.min() - 0.0035)
            mv = (q - q0).mean(0); on = np.unique(Fn); up = q[q[:, 2] > np.median(q[:, 2])]; j = on[cKDTree(Xn[on]).query(up, k=4)[1]]; w = Wn[j].reshape(-1, Wn.shape[1]).mean(0); t = np.sort(w)[-4]; w = np.where(w >= t, w, 0); w /= w.sum(); xi[v] = q; W[v] = w; say.append(f"knife {1000 * np.linalg.norm(mv):.0f}")
            if th.any():
                v = np.unique(d["F"][th]); a = cKDTree(q0).query(xi[v])[0]; b = cKDTree(xi[np.unique(d["F"][d["part"] == pn.index("belt")])]).query(xi[v])[0]; t = np.clip(b / (a + b + 1e-6), 0, 1)[:, None]; xi[v] += t * mv; W[v] = W[v] * (1 - t) + w * t; r = np.sort(W[v], 1)[:, -4][:, None]; r = np.where(W[v] >= r, W[v], 0); W[v] = r / r.sum(1, keepdims=True)
        groups = {}
        for i, n in enumerate(pn):
            h = host(n)
            if h and (h == "*" or h in L) and (d["part"] == i).any():
                key = n.rstrip("0123456789-").split("_")[0] if not n.startswith(("roll", "lace", "line", "brooch", "sash")) else n if n.startswith(("roll", "lace")) else "sashend" if n.startswith("sash_end") else n.split("_")[0].rstrip("0123456789"); groups.setdefault((h, key), []).append(i)
        for (h, key), ids in groups.items():
            hs = [n for n in L if n not in ("breeks",)] if h == "*" else [h]; hs_ = [n for n in hs if n in old and len(old[n])]
            if not hs_:
                continue
            v = np.unique(d["F"][np.isin(d["part"], ids)]); A = MD.join([MD.Cloud(xi, old[n], 0.006) for n in hs_]); q = xi[v]; ho, lo, no = A(q)
            trunk = lambda n: L[n]["F"][~s.arm(L, n)] if key in ("sashend", "line") else L[n]["F"]
            Xn = np.vstack([L[n]["xi"] for n in hs]); o = np.r_[0, np.cumsum([len(L[n]["xi"]) for n in hs])]; Fn = np.vstack([trunk(n) + a for n, a in zip(hs, o)]); Wn = np.vstack([L[n]["W"] for n in hs]); Bn = MD.Cloud(Xn, Fn, 0.006); hn, ln, nn = Bn(q)
            u = nn * (np.clip(ho, 0.0024 if key in ("lag", "hood") else 0.0004, 0.035) - hn)[:, None]; u *= np.clip(1.6 - ln / 0.02, 0, 1)[:, None]; dd, j = cKDTree(q).query(q, k=min(40, len(q))); g = np.exp(-(dd / 0.018) ** 2); u = (u[j] * g[..., None]).sum(1) / g.sum(1, keepdims=True); q = q + u
            hn, ln, nn = Bn(q); q += nn * np.where((hn < 0.0004) & (hn > -0.02) & (ln < 0.01) & (ho > 0.0005), 0.0006 - hn, 0)[:, None]; xi[v] = q
            on = np.unique(Fn); dd, j = cKDTree(Xn[on]).query(q, k=8); j = on[j]; g = 1 / (dd + 0.004); g /= g.sum(1, keepdims=True); V = np.einsum("nk,nkb->nb", g, Wn[j]); hsh = {z: np.vstack([L[n]["sh"].get(z, np.zeros_like(L[n]["xi"])) for n in hs]) for z in KEYS}
            if key in ("brooch", "cloak", "sinker", "float", "sash", "line"):          # one stiff piece (the coil of line went with the sleeve beside it and was torn apart)
                V[:] = V.mean(0) if key != "brooch" else np.eye(V.shape[1])[s.B.bi["spine_03"]]
            t = np.sort(V, 1)[:, -4][:, None]; V = np.where(V >= t, V, 0); W[v] = V / V.sum(1, keepdims=True)
            for z in KEYS:
                sh[z][v] = np.einsum("nk,nkj->nj", g, hsh[z][j]) if key not in ("sash", "sinker", "float", "line") else 0
            say.append(f"{key} {1000 * np.linalg.norm(u, axis=1).max():.0f}")
        if lod == 0:
            print("   gear laid on the cloth, mm moved: " + ", ".join(say), flush=True)
        return xi, W, sh


# -------------------------------------------------------------------- the atlas
G, SIZE = 1024, 4096


# three men, three beasts: harbour seal, a brown calf, a grey sheep in its winter wool
HIDES = {"tiund_watch": ((0.50, 0.455, 0.375), dict(seed=12, kind="harbour", dark=(0.265, 0.235, 0.20))), "tiund_hornman": ((0.43, 0.285, 0.185), dict(seed=31, kind="calf", dark=(0.25, 0.165, 0.115))),
         "tiund_netthrower": ((0.60, 0.555, 0.485), dict(seed=47, kind="sheep", dark=(0.34, 0.305, 0.27)))}


def spec(cid, n):
    lk = BD.LOOK[cid]; fit = BD.FIT.get(cid, {}); t = dict(weave=lk["weave"], scale=0.62)
    if n in ("coat", "tunic", "kirtle"):
        if n == "coat" and fit.get("quilt"):
            t.update({k: fit[k] for k in ("quilt", "pitch") if fit.get(k)}); t["mud"] = 0.7; return "quilt", lk["tunic"], t, 1.0, (1, 0, 0, 0)
        return "wadmal", lk["tunic"], t, 1.0, (1, 0, 0, 0)
    if n == "breeks":
        return "wadmal", lk.get("breeks", (0.30, 0.262, 0.225)), dict(weave="twill", scale=0.62), 0.62, (1, 0, 0, 0)
    if n == "jerkin":
        return "hide", BD.HIDE, {}, 1.0, (0, 0, 1, 0)
    if n in ("mail", "aventail"):
        return "mail", (0.4,) * 3, dict(under=(np.asarray(M.lin(lk["tunic"])) * 0.22).tolist(), rust=0.6), 1.3, (0, 0, 0, 0)
    if n == "sash":
        return "wadmal", lk["sash"], dict(weave="linen" if cid == "tiund_thrownetter" else "twill", mud=0, grime=0.55, scale=0.62), 0.9, (1, 0, 0, 0)
    if n == "bandolier":
        return "leather", (0.21, 0.14, 0.095), dict(mud=0), 1.0, (0, 0, 1, 0)
    if n in ("hood", "cape"):
        return ("sealfur", *HIDES[cid], 1.1, (0, 0, 0, 0))
    if n == "kerchief":
        return "wadmal", lk["kerchief"], dict(weave="linen", mud=0, scale=0.62, grime=0.7), 1.5, (0, 1, 0, 0)
    if n == "cloak" and cid == "islander_oldman":
        return "fleece", (0.75, 0.69, 0.59), {}, 0.9, (0, 0, 0, 0)
    if n == "cloak":
        return "wadmal", lk["cloak"], dict(weave="herring", scale=0.72, mud=0), 0.9, (1, 0, 0, 0)
    return "apron", lk["apron"], dict(weave="hessian"), 1.0, (0, 1, 0, 0)


def blobs(uvs):
    """The pieces of the old atlas that are still used: a label for every triangle and the label map."""
    m = np.zeros((G, G), bool); T = np.vstack(uvs); P = np.column_stack([T.reshape(-1, 2) * G, np.zeros(3 * len(T))]); m |= raster(P, np.arange(len(P)).reshape(-1, 3), G, G)[0] >= 0
    for a, b in ((0, 1), (1, 2), (2, 0)):
        for t in np.linspace(0, 1, 48):
            q = ((T[:, a] * (1 - t) + T[:, b] * t) * G).astype(int).clip(0, G - 1); m[q[:, 1], q[:, 0]] = True
    lab, n = ND.label(ND.binary_dilation(m, np.ones((3, 3))), np.ones((3, 3))); out = []
    for u in uvs:
        q = (u[:, 0] * G).astype(int).clip(0, G - 1); out.append(lab[q[:, 1], q[:, 0]] - 1)
    return lab, n, out


def cr2(t):
    a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def place(items):
    """items: masks (fixed) or (triangles in metres x density) that share one scale: the largest at which everything fits. Real shapes, big ones first."""
    area = sum(0.5 * np.abs(cr2(q["t"])).sum() for q in items if "t" in q); fixed = sum(q["mask"].sum() for q in items if "t" not in q) / G ** 2; s = np.sqrt(max(0.90 - fixed, 0.05) / area)
    while True:
        occ = np.zeros((G, G), np.float32); ok = True; cand = []
        for q in items:
            if "t" in q:
                r_ = []
                for r in range(4):
                    p = q["t"] * s * G
                    for _ in range(r):
                        p = np.stack([-p[..., 1], p[..., 0]], -1)
                    lo = np.floor(p.reshape(-1, 2).min(0)); w, h = (np.ceil(p.reshape(-1, 2).max(0)) - lo).astype(int) + 4
                    if w >= G or h >= G:
                        continue
                    V = np.column_stack([p.reshape(-1, 2) - lo + 2, np.zeros(3 * len(p))]); mk = ND.binary_dilation(raster(V, np.arange(len(V)).reshape(-1, 3), h, w)[0] >= 0, np.ones((3, 3)), iterations=1); r_.append((r, lo, mk))
                cand.append(r_)
            else:
                cand.append([(0, None, q["mask"])])
        for i in sorted(range(len(items)), key=lambda i: -max([c[2].sum() for c in cand[i]] or [0])):
            best = None
            for r, lo, mk in cand[i]:
                h, w = mk.shape
                if mk.sum() < 900 or mk.mean() > 0.93:
                    I = np.zeros((G + 1, G + 1)); I[1:, 1:] = occ.cumsum(0).cumsum(1); free = (I[h:, w:] - I[:-h, w:] - I[h:, :-w] + I[:-h, :-w]) < 0.5
                else:
                    free = fftconvolve(occ, mk[::-1, ::-1].astype(np.float32), mode="valid") < 0.5
                if free.any():
                    y, x = np.nonzero(free); k = np.argmin(y + 0.5 * h + 0.002 * x)
                    if best is None or y[k] + h < best[0]:
                        best = (y[k] + h, x[k], y[k], r, lo, mk)
            if best is None:
                ok = False; break
            _, x, y, r, lo, mk = best; occ[y:y + mk.shape[0], x:x + mk.shape[1]] += mk; items[i]["at"] = (int(x), int(y), r, lo)
        if ok:
            return s, float((occ > 0).mean())
        s *= 0.975


def old_atlas(cid, linen):
    """Round one's atlas (People/parts/textures) with the neck of the linen shift painted into its free box (where mend.py laid the shift's map): worn
    cloth, a hem with stitches, sweat and dirt at the edge, shade where it goes in under the garment. Kept in _cache/people/src."""
    from tex import im
    os.makedirs(SRC, exist_ok=True)
    if all(os.path.exists(os.path.join(SRC, f"{cid}_outfit_{k}.png")) for k in ("BaseColor", "Normal", "ORM")):
        return
    x0, y0, w, h = linen; g = np.load(os.path.join(C.CACHE, cid + "_g.npz")); ps = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(g["outfit0.parts"]))]; rng = np.random.default_rng(len(cid) * 7)
    od = {k: im(f"OD_Linen_{k}", (512, 512))[..., :3].astype(float) / 255 for k in ("Tone", "Normal")}
    for k in ("BaseColor", "Normal", "ORM"):
        a = im(f"{cid}_outfit_{k}").copy()
        if "shift" in ps:
            q = g["outfit0.uv"][g["outfit0.part"] == ps.index("shift")].reshape(-1, 2); S = a.shape[0]; X, Y, W_, H_ = int(x0 * S), int((1 - y0 - h) * S), int(w * S), int(h * S)
            t = np.clip((np.linspace(0, 1, H_)[:, None] - 0.03) / 0.94, 0, 1) * 0.19; u = np.linspace(0, 1, W_)[None] * 0.46                # metres down from the edge, round the neck
            tu, tv = ((u / 0.1 % 1) * 512).astype(int) % 512, ((t / 0.1 % 1) * 512).astype(int) % 512
            n = lambda s, m: ND.zoom(rng.random((max(2, int(H_ / s)) + 3, max(2, int(W_ / s)) + 3)), (H_ / (int(H_ / s) + 1), W_ / (int(W_ / s) + 1)), order=3)[:H_, :W_] * m
            if k == "BaseColor":
                c = np.median(a[((1 - q[:, 1]) * S).astype(int).clip(0, S - 1), (q[:, 0] * S).astype(int).clip(0, S - 1), :3], 0) / 255.0
                f = 0.90 + n(S / 40, 0.16) + n(S / 130, 0.10) + (od["Tone"][tv, tu].mean(2) - od["Tone"].mean()) * 0.9; e = np.exp(-(t / (0.009 + 0.006 * n(S / 60, 1))) ** 1.6)
                r = c[None, None] * f[..., None]; r = r * (1 - e[..., None] * np.array([0.30, 0.37, 0.48])); r *= (1 - 0.35 * np.clip((t - 0.10) / 0.09, 0, 1))[..., None]
                st = (np.abs(t - 0.0085) < 0.0006) * ((u / 0.0042 % 1) < 0.55); r *= (1 - 0.35 * st - 0.18 * (np.abs(t - 0.0068) < 0.0009))[..., None]; a[Y:Y + H_, X:X + W_, :3] = np.clip(r * 255, 0, 255)
                if a.shape[2] == 4:
                    a[Y:Y + H_, X:X + W_, 3] = 255
            elif k == "Normal":
                r = 0.5 + (od["Normal"][tv, tu] - 0.5) * np.array([0.7, 0.7, 1.0]); r[..., 1] += (np.exp(-((t - 0.0065) / 0.0008) ** 2) - np.exp(-((t - 0.0080) / 0.0008) ** 2)) * 0.12; a[Y:Y + H_, X:X + W_, :3] = np.clip(r * 255, 0, 255)
            else:
                a[Y:Y + H_, X:X + W_, 0] = np.clip(255 * (1 - 0.3 * np.clip((t - 0.08) / 0.08, 0, 1) - 0.2 * (t < 0.001)) + 0 * u, 0, 255); a[Y:Y + H_, X:X + W_, 1] = 228; a[Y:Y + H_, X:X + W_, 2] = 0
        Image.fromarray(a).save(os.path.join(SRC, f"{cid}_outfit_{k}.png"), compress_level=3)


def wrinkles(s, n, P, N):
    """Height (m) of the folds wool gets by being worn, finer than the sheet's triangles: rings round elbow and wrist, pulls from the armpit over breast and
    shoulder blade, gathers over and under the belt. P: the texels' places in idle. Irregular in spacing, depth and length; each fold has a steep and a flat side."""
    B = s.B; at = lambda b: (s.S[B.bi[b]] @ np.r_[B.H(b), 1])[:3]; k0 = sum(map(ord, s.cid)) % 17; H = np.zeros(P.shape[:2]); x, y, z = P[..., 0], P[..., 1], P[..., 2]; ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
    wob = lambda f, k: np.sin(x * f + 1.7 * k + 1.3 * np.sin(z * f * 0.7 + k)) * np.sin(y * f * 0.9 + 0.6 * k + 1.1 * np.sin(x * f * 0.6 + 2 * k)) + 0.6 * np.sin(z * f * 0.8 + 2.3 * k + 1.2 * np.sin(y * f * 0.7))
    def fold(c):                                                                 # c counts folds; height 0..1, crest rounded, one flank steeper
        f = c % 1; r = np.where(f < 0.38, f / 0.38, (1 - f) / 0.62); return ss(r) - 0.42
    for h in "lr":
        a, e, w = at("upperarm_" + h), at("lowerarm_" + h), at("hand_" + h); sg = np.sign(a[0])
        for p0, p1, whole_ in ((a, e, 0), (e, w, 1)):
            L = np.linalg.norm(p1 - p0); u = (p1 - p0) / L; q = P - p0; t = q @ u; r = q - t[..., None] * u; rr = np.linalg.norm(r, axis=-1); on = ss((0.105 - rr) / 0.02) * ss((t + 0.02) / 0.03) * ss((L + 0.02 - t) / 0.03) * ((x * sg) > abs(a[0]) - 0.03)
            f1 = np.cross(u, [0, 1.0, 0]); f1 /= np.linalg.norm(f1); ang = np.arctan2(r @ np.cross(u, f1), r @ f1); el = (L - t) if not whole_ else t; near = np.exp(-(el / 0.085) ** 2); cuff = np.exp(-((L - t) / 0.05) ** 2) if whole_ else 0.0
            c = t / 0.026 + 0.95 * np.sin(ang + 0.8 * k0) + 0.70 * np.sin(2 * ang + k0) + 0.95 * wob(27, k0 + whole_); gate = ss(0.42 + 0.75 * wob(17, k0 + 3 + whole_)); H += on * fold(c) * gate * (0.0036 * near + 0.0013 * cuff + 0.0006)
        ap = a + np.array([-0.035 * sg, 0.0, -0.075]); q = P - ap                                                     # pulls out of the armpit
        for side in (-1, 1):
            m = ss(-side * N[..., 1] * 3 + 0.4) * (np.sign(x) == sg); dx, dz = -q[..., 0] * sg, q[..., 2]; rr = np.hypot(dx, dz) + 1e-6; an = np.arctan2(dz, dx); c = an * 2.6 + 0.35 * wob(16, k0 + side) + 0.25 * k0; H += m * (np.abs(x) < abs(a[0]) + 0.01) * fold(c) * np.minimum(rr / 0.05, 1) * np.exp(-((rr - 0.05) / 0.075) ** 2) * ss(0.35 + 0.65 * wob(14, k0 + 5 + side)) * (0.0009 if side < 0 else 0.0024) * np.clip((np.abs(x) - 0.55 * abs(a[0])) / (0.25 * abs(a[0])), 0, 1)
    v = np.nonzero(np.isin(s.m["outfit0"]["part"], [i for i, q in enumerate(json.loads(str(s.m["outfit0"]["parts"]))) if (q["name"] if isinstance(q, dict) else q) == "belt"]))[0]
    if len(v):
        o = s.m["outfit0"]; v = np.unique(o["F"][v]); b = lbs(s.S, o["W"][v].astype(float), o["x"][v].astype(float)); wz = np.median(b[:, 2]); cy = np.median(b[:, 1]); th = np.arctan2(x, -(y - cy)); trunk = np.abs(x) < abs(at("upperarm_l")[0]) + 0.02; dz = z - wz; c = th * 7.5 + 1.0 * wob(13, k0 + 7) + 0.5 * wob(29, k0 + 8) + 0.35 * np.sin(dz * 35 + 3 * th); g = np.where(dz > 0, ss((dz - 0.004) / 0.012) * np.exp(-(dz / 0.070) ** 2), ss((-dz - 0.004) / 0.012) * np.exp(-(dz / 0.105) ** 2)); H += trunk * fold(c) * g * ss(0.50 + 0.65 * wob(11, k0 + 9)) * 0.0042
        c = dz / 0.036 + 1.3 * np.sin(2 * th + k0) + 1.2 * wob(11, k0 + 11); H += trunk * fold(c) * ss(dz / 0.02) * np.exp(-((dz - 0.045) / 0.045) ** 2) * ss(0.25 + 0.7 * wob(9, k0 + 12)) * 0.0017          # and the wool blouses over it
    return H


def paint(s, ch, scale, blob):
    """BaseColor, normal, ORM: the gear's texels moved, the panels painted anew at twice the size. Rows run with v (turned over when saved)."""
    cid = s.cid; S = SIZE; old_atlas(cid, s.linen); src = {k: np.asarray(Image.open(os.path.join(SRC, f"{cid}_outfit_{k}.png")))[::-1] for k in ("BaseColor", "Normal", "ORM")}; A = np.zeros((S, S, 4), np.uint8); A[..., 3] = 255; NM = np.zeros((S, S, 3), np.uint8); OR = np.zeros((S, S, 3), np.uint8); cov = np.zeros((S, S), bool); c4 = S // G
    for i, q in enumerate(blob):
        x, y, _, _ = q["at"]; y0, x0 = q["box"]; mk = np.kron(q["mask"], np.ones((c4, c4), bool)); h, w = mk.shape; d = (slice(y * c4, y * c4 + h), slice(x * c4, x * c4 + w)); o = (slice(y0 * c4, y0 * c4 + h), slice(x0 * c4, x0 * c4 + w)); b = src["BaseColor"][o]
        A[d][mk, :b.shape[2]] = b[mk]; NM[d][mk] = src["Normal"][o][mk][:, :3]; OR[d][mk] = src["ORM"][o][mk][:, :3]; cov[d] |= mk
    del src
    L = s.B.L; info = dict(waist=L["waist_z"], shoulder=L["shoulder_z"], neck=s.B.H("neck_01") + [0, 0.01, 0.0], mouth=np.array([0, L["nose_y"], L["nose_z"] - 0.045]), ankle_x=abs(s.B.H("foot_l")[0]), ankle_y=float(s.B.H("foot_l")[1]), scale=scale)
    for c in ch:
        q = s.w[c["n"]]; mat, col, opt, dens, _ = spec(cid, c["n"]); f = q["pid"] == c["p"]; F = q["F"][f]; uv = q["uv"][f]; hf = q["hi_pid"] == c["p"]; hF, huv = q["hi_F"][hf], q["hi_uv"][hf]; K = 2; sz = S * K
        to = lambda u: c["to"](u) * sz                                          # metres -> texels
        P = to(np.concatenate(c["uvs"])).reshape(-1, 2); lo = np.maximum((np.floor(P.min(0) / K).astype(int) - 5) * K, 0); hi = np.minimum((np.ceil(P.max(0) / K).astype(int) + 5) * K, sz); w, h = hi - lo
        ras = lambda T: raster(np.column_stack([to(T).reshape(-1, 2) - lo, np.zeros(3 * len(T))]), np.arange(3 * len(T)).reshape(-1, 3), h, w)
        use = raster(np.column_stack([P - lo, np.zeros(len(P))]), np.arange(len(P)).reshape(-1, 3), h, w)[0] >= 0
        x = q["x"].astype(float); N = vnormals(x, q["F"]); e1, e2 = x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]; d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; ar = np.abs(det)[:, None]; det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]
        Tu, Tv = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det, (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / det; tu, tv = np.zeros_like(x), np.zeros_like(x)
        for j in range(3):
            np.add.at(tu, F[:, j], Tu * ar); np.add.at(tv, F[:, j], Tv * ar)
        tu, tv = unit(tu), unit(tv); fl = F.ravel(); FF = np.arange(len(fl)).reshape(-1, 3); tid, ba, _ = ras(uv); att = np.concatenate([uv.reshape(-1, 2), q["xi"][fl], N[fl], tu[fl], q["ao"][fl][:, None], q["cv"][fl][:, None]], 1); I, mk = interp(tid, ba, FF, att)
        ii = ND.distance_transform_edt(~mk, return_distances=False, return_indices=True); I = I[ii[0], ii[1]]; px = 1.0 / (scale * dens * sz); U = I[..., :2].astype(np.float64); ds = dict(d_open=None, s_open=None, d_seam=None, s_seam=None, d_lace=None, s_lace=None); pn = str(q["panels"][c["p"]])
        # true (u, v) also just outside the panel
        inv = c["back"]; yy, xx = np.mgrid[0:h, 0:w]; U = inv((np.stack([xx + lo[0] + 0.5, yy + lo[1] + 0.5], -1)) / sz)
        for kind in ("open", "seam", "lace"):
            pts, ss, off = [], [], 0.0
            for e, (poly, kd) in q["edges"].items():
                if e.split("/")[0] != pn or (kd != kind and not (kind == "open" and kd == "lace")):
                    continue
                poly = np.array(poly)
                if len(poly) < 2:
                    continue
                l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(poly, axis=0), axis=1))]; t = np.linspace(0, l[-1], max(2, int(l[-1] / 0.0012))); pts.append(np.stack([np.interp(t, l, poly[:, 0]), np.interp(t, l, poly[:, 1])], 1)); ss.append(t + off); off += l[-1] + 0.1
            if pts:
                d, j = cKDTree(np.vstack(pts)).query(U.reshape(-1, 2), workers=6, distance_upper_bound=0.06); Z = np.r_[np.concatenate(ss), 0.0]; ds["d_" + kind] = np.minimum(d, 0.06).reshape(h, w).astype(np.float32); ds["s_" + kind] = Z[j].reshape(h, w).astype(np.float32)
        if c["n"] == "hood" and ds["d_seam"] is not None:                       # a fine seam sewn from inside, not a welt
            ds["d_seam"] = ds["d_seam"] * 2.0
        NL = unit(I[..., 5:8]); p = M.Px(uv=U, P=I[..., 2:5].astype(np.float64), N=NL, ao=np.clip(I[..., 11], 0, 1), curv=I[..., 12], px=px, col=col, opt=opt, seed=opt.get("seed", (sum(map(ord, cid)) + len(c["n"]) * 7) % 97), info=info, **ds)
        a, r, me, hh, al = M.MATS[mat](p); r, me, hh = (np.broadcast_to(np.asarray(v, np.float32), (h, w)) for v in (r, me, hh)); hh = hh.astype(np.float64)
        if c["n"] in ("coat", "tunic", "kirtle") and mat == "wadmal":
            wr = wrinkles(s, c["n"], p.P, NL); hh = hh + wr; a = a * (1 + np.clip(wr / 0.004, -0.6, 0.6) * 0.16)[..., None]          # crests a little worn, hollows a little darker
        gy, gx = np.gradient(hh, px)
        R = c["R"]; gu, gv = np.clip(gx * R[0, 0] + gy * R[0, 1], -1.6, 1.6), np.clip(gx * R[1, 0] + gy * R[1, 1], -1.6, 1.6)
        # the folds of the dense drape, seen from the coarse sheet
        hx = q["hi_x"].astype(float); hN = vnormals(hx, q["hi_F"])[hF.ravel()]; t2, b2, _ = ras(huv); HN, m2 = interp(t2, b2, np.arange(3 * len(huv)).reshape(-1, 3), hN); jj = ND.distance_transform_edt(~m2, return_distances=False, return_indices=True); HN = unit(HN[jj[0], jj[1]])
        T = I[..., 8:11]; T = unit(T - NL * (T * NL).sum(-1, keepdims=True)); sg = np.sign((np.cross(tu, tv) * N).sum()) or 1.0; Bt = np.cross(NL, T) * sg; dn = np.stack([(HN * T).sum(-1), (HN * Bt).sum(-1), np.maximum((HN * NL).sum(-1), 0.25)], -1); dn = unit(dn)
        nn = np.stack([dn[..., 0] / dn[..., 2] - gu, dn[..., 1] / dn[..., 2] - gv, np.ones((h, w))], -1); nn = unit(nn); nt = np.stack([nn[..., 0] * R[0, 0] + nn[..., 1] * R[1, 0], nn[..., 0] * R[0, 1] + nn[..., 1] * R[1, 1], nn[..., 2]], -1)
        cav = np.clip((ND.gaussian_filter(hh.astype(np.float32), 0.0035 / px) - hh) / 0.0022, 0, 1); occ = 0.25 + 0.75 * p.ao * (1 - 0.40 * cav)
        dw = lambda v: v.reshape(h // K, K, w // K, K, -1).mean((1, 3)); a, orm, nt = dw(np.clip(a, 0.012, 0.80)), dw(np.stack([occ, np.clip(r, 0.05, 1), np.clip(me, 0, 1)], -1)), unit(dw(nt)); al = dw(al.astype(np.float32))[..., 0] if al is not None else None
        use = ND.binary_dilation(use.reshape(h // K, K, w // K, K).any((1, 3)), np.ones((3, 3)), iterations=6); sl = (slice(lo[1] // K, hi[1] // K), slice(lo[0] // K, hi[0] // K)); use &= ~cov[sl]
        A[sl][use, :3] = (np.clip(M.srgb(a.astype(np.float32)), 0, 1) * 255 + 0.5).astype(np.uint8)[use]; OR[sl][use] = (orm * 255 + 0.5).clip(0, 255).astype(np.uint8)[use]; NM[sl][use] = (nt * 127.5 + 128).clip(0, 255).astype(np.uint8)[use]
        if al is not None:
            A[sl][use, 3] = (al * 255).clip(0, 255).astype(np.uint8)[use]
        core = use.copy(); cov[sl] |= core
    far, ii = ND.distance_transform_edt(~cov, return_indices=True); near = (far > 0) & (far < 10); mean = A[cov].mean(0).astype(np.uint8)
    for V, v in ((A, mean), (NM, (128, 128, 255)), (OR, (255, 205, 0))):
        V[near] = V[ii[0][near], ii[1][near]]; V[far >= 10] = v
    A[far >= 10, 3] = 255
    for k, V in (("BaseColor", A if (A[..., 3] < 250).any() else A[..., :3]), ("Normal", NM), ("ORM", OR)):
        f = os.path.join(C.TEX, f"{cid}_outfit_{k}.png")
        if os.path.exists(f):
            os.remove(f)
        Image.fromarray(V[::-1]).save(f, compress_level=5)
    return mean


def knit(cid, d, names):
    """The old man's cap painted anew: needle-bound rings of 4.5 mm round the head, felted and pilled by wear, madder red gone brown."""
    m = np.isin(d["part"], [names.index("nal"), names.index("nal_brim")]); F, uv, x = d["F"][m], d["uv"][m], d["x"].astype(float); br = d["part"][m] == names.index("nal_brim"); rng = np.random.default_rng(4)
    v = np.unique(F); c = x[v].mean(0); t = x[v][np.argmax(x[v][:, 2])]; P = np.column_stack([uv.reshape(-1, 2) * SIZE, np.zeros(3 * len(uv))]); y0, x0 = np.floor(P[:, [1, 0]].min(0)).astype(int) - 12; y0, x0 = max(y0, 0), max(x0, 0); h, w = np.ceil(P[:, [1, 0]].max(0)).astype(int) + 12 - [y0, x0]; h, w = min(h, SIZE - y0), min(w, SIZE - x0)
    N = vnormals(x, d["F"]); fl = F.ravel(); tid, ba, _ = raster(P - [x0, y0, 0], np.arange(len(P)).reshape(-1, 3), h, w); I, mk = interp(tid, ba, np.arange(len(P)).reshape(-1, 3), np.column_stack([x[fl], N[fl], np.repeat(br, 3)])); ii = ND.distance_transform_edt(~mk, return_distances=False, return_indices=True); own = ND.binary_dilation(mk, np.ones((3, 3)), iterations=8); I = I[ii[0], ii[1]]; X = I[..., :3]
    px = np.sqrt(np.linalg.norm(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]), axis=1).sum() / np.abs(cr2(uv)).sum()) / SIZE
    r = np.hypot(X[..., 0] - c[0], X[..., 1] - c[1]); th = np.arctan2(X[..., 1] - c[1], X[..., 0] - c[0]); dz = t[2] - X[..., 2]; ring = np.where(dz < 0.09, np.hypot(r, dz * 1.25), np.hypot(r, 0.1125) + dz - 0.09)
    nz = lambda mm: (lambda a: (a - a.mean()) / a.std())(ND.gaussian_filter(rng.standard_normal((h, w)), max(mm / 1000 / px, 0.6))); row = (ring + 0.0009 * nz(9)) / 0.0045; i = np.floor(row); R = np.maximum((i + 0.5) * 0.0045, 0.012); n_ = np.round(2 * np.pi * np.minimum(R, 0.098) / 0.0052); s_ = (th / (2 * np.pi) * n_ + 0.5 * (i % 2) + 0.55 * (row - i) + 0.12 * nz(7)) % 1; a, b = (row - i) - 0.5, s_ - 0.5
    loop = np.clip(1 - (a / 0.52) ** 2 - (b / 0.50) ** 2, 0, 1) ** 0.6; felt = np.clip(0.66 + 0.16 * nz(16), 0.35, 0.92); fz = nz(0.35) * 0.5 + nz(0.9) * 0.5; pill = np.clip(nz(1.6) - 2.5, 0, 1); H = 0.0011 * loop * (1 - felt) + 0.00010 * fz + 0.0010 * pill; H = ND.gaussian_filter(H, 0.00025 / px)
    gy, gx = np.gradient(H, px); nn = unit(np.stack([-np.clip(gx, -0.9, 0.9), -np.clip(gy, -0.9, 0.9), np.ones((h, w))], -1)); wear = np.clip(0.5 + 0.25 * nz(28), 0, 1); col = M.lin(np.array([0.42, 0.285, 0.235])) * (1 - wear[..., None]) + M.lin(np.array([0.385, 0.285, 0.225])) * wear[..., None]
    col = col * (0.66 + 0.40 * loop * (1 - 0.6 * felt) + 0.24 * felt + 0.10 * fz + 0.25 * pill)[..., None] * (0.80 + 0.20 * np.clip((X[..., 2] - x[v][:, 2].min()) / 0.03, 0, 1))[..., None]; sl = (slice(y0, y0 + h), slice(x0, x0 + w))
    for k, V in (("BaseColor", np.clip(M.srgb(np.clip(col, 0.012, 0.8).astype(np.float32)), 0, 1) * 255), ("Normal", nn * 127.5 + 128), ("ORM", np.stack([255 * np.clip(0.62 + 0.38 * loop + 0.2 * felt, 0, 1), np.full((h, w), 240.0), np.zeros((h, w))], -1))):
        f = os.path.join(C.TEX, f"{cid}_outfit_{k}.png"); A = np.array(Image.open(f))[::-1].copy(); A[sl][own, :3] = V.clip(0, 255).astype(np.uint8)[own]; Image.fromarray(A[::-1]).save(f, compress_level=5)
    print(f"   cap knitted at {0.01 / px:.0f} px/cm", flush=True)


def run(cid, nopaint=False):
    t0 = time.time(); s = Man(cid); B = s.B; d0, pn0, k0, xi0, W0 = s.gear(0)
    part = lambda *w: [np.unique(d0["F"][d0["part"] == i]) for i, n in enumerate(pn0) if n in w or any(n == z for z in w)]
    tight = [xi0[v] for v in part("belt", "guard_l", "guard_r") if len(v)]
    if "hood" in s.w and "cape" in s.w:
        at = lambda b: (s.S[B.bi[b]] @ np.r_[B.H(b), 1])[:3]; throat(s.w["hood"], at("neck_01"), at("head")[2] + 0.005)
    s.tight(tight, None); say = s.clear({n: q for n, q in s.w.items()}); print(f"[make] {cid} in order; points still wrong {say}", flush=True)
    LV = [s.level(l) for l in (0, 1, 2)]
    for l in (1, 2):
        s.clear(LV[l], 6)
        for n, q in LV[l].items():
            q["xi"] = fair(q["xi"], q["F"], 70 if n == "jerkin" else 24 if n in ("hood", "cape", "cloak") else 18)
    for n, q in LV[0].items():
        q["xi"] = fair(q["xi"], q["F"], 70 if n == "jerkin" else 24 if n in ("hood", "cape", "cloak") else 18)
    out = []; ND_ = []
    for l in (0, 1, 2):
        L = dict(LV[l]); fs = {n: s.covered(L, n) for n in L}; was = {n: len(q["F"]) for n, q in L.items()}
        for n, f in fs.items():
            if f is not None:
                s.cut(L, n, f)
        LV[l] = L; ND_.append({n: (was[n], len(q["F"])) for n, q in L.items()})
    print("   covered cloth taken away: " + ", ".join(f"{n} {a - b}/{a}" for n, (a, b) in ND_[0].items()), flush=True)
    # light: how open to the sky every point of the full sheets is
    gF = d0["F"][k0]; xs = [s.w[n]["xi"] for n in s.w]; Fs = [s.w[n]["F"] for n in s.w]; body = lbs(s.S, B.W, B.co); ao = BD.ambient(xs + [xi0, body], Fs + [gF, B.tri])
    for n, a in zip(s.w, ao):
        s.w[n]["ao"] = a; s.w[n]["cv"] = BD.curvature(s.w[n]["xi"], s.w[n]["F"])
    # hems, normals
    sheets = []
    for l in (0, 1, 2):
        R = {}
        for n, q in LV[l].items():
            N = vnormals(q["xi"], q["F"]); hm = s.hem(q, N, n); x, F, uv, W = q["xi"], q["F"], q["uv"], q["W"]; NN = N[F]; pid = q["pid"]; sh = q["sh"]
            if hm is not None:
                o = np.zeros_like(N); o[hm["vi"]] = hm["out"]; NN = unit(NN - 0.45 * o[F]); x = np.vstack([x, hm["y"]]); W = np.vstack([W, W[hm["vi"]], W[hm["vi"]]]); F = np.vstack([F, hm["F"]]); uv = np.concatenate([uv, hm["uv"]]); NN = np.concatenate([NN, hm["N"]]); pid = np.r_[pid, hm["pid"]]; sh = {k: np.vstack([v, v[hm["vi"]]]) for k, v in sh.items()}
            R[n] = dict(x=x, F=F, uv=uv, N=NN, W=W, pid=pid, sh=sh, nh=0 if hm is None else len(hm["F"]))
        sheets.append(R)
    gears = []
    for l in (0, 1, 2):
        d, pn, k, xi, W = s.gear(l); gears.append((d, pn, k, *s.reseat(LV[0], l, d, pn, k, xi, W)))
    # atlas
    lab, nb, ids = blobs([g[0]["uv"][g[2]] for g in gears]); blob = []
    for i, sl in enumerate(ND.find_objects(lab)):
        blob.append(dict(mask=lab[sl] == i + 1, box=(sl[0].start, sl[1].start)))
    ch = []
    for n in s.w:
        dens = spec(cid, n)[3]
        for p in np.unique(s.w[n]["pid"]):
            u = [R[n]["uv"][R[n]["pid"] == p] for R in sheets if n in R]; u = [v for v in u if len(v)]
            if u:
                ch.append(dict(n=n, p=int(p), dens=dens, uvs=u, t=np.concatenate(u) * dens))
    scale, fill = place(blob + ch)
    for c in ch:
        x, y, r, lo = c["at"]; k = c["dens"] * scale; Q = np.eye(2)
        for _ in range(r):
            Q = np.array([[0, -1], [1, 0]]) @ Q
        off = (np.array([x, y]) + 2 - lo) / G; c["to"] = lambda u, Q=Q, k=k, off=off: (u @ Q.T) * k + off; c["back"] = lambda a, Q=Q, k=k, off=off: ((a - off) / k) @ Q; c["R"] = Q.T
    print(f"   atlas: {len(ch)} panels at {scale * SIZE / 100:.1f} px/cm, {len(blob)} pieces of gear, filled {fill:.2f}", flush=True)
    P = {}
    for k, v in s.g.items():
        P[k] = v
    for k in ("hair", "beard"):
        if k in s.m:
            P[k] = s.m[k]
    if "kerchief" in s.w and "hair" in P:
        import scarf as SC
        P["hair"] = SC.brow_hair(B, P["hair"])
    Si = s.S
    for l in (0, 1, 2):
        d, pn, k, xi, W, sh = gears[l]; o = np.array([[b["at"][0] - b["box"][1], b["at"][1] - b["box"][0]] for b in blob]) / G; names = list(pn); cat = {q: [] for q in ("x", "F", "N", "uv", "uv2", "col", "W", "mi", "part", *KEYS)}
        x = unlbs(Si, W, xi); cat["x"].append(x); cat["F"].append(d["F"][k]); cat["N"].append(d["N"][k]); cat["uv"].append(d["uv"][k] + o[ids[l]][:, None]); cat["uv2"].append(d["uv2"][k]); cat["col"].append(d["col"][k]); cat["W"].append(W); cat["mi"].append(d["mi"][k]); cat["part"].append(d["part"][k]); n0 = len(x)
        for z in KEYS:
            cat[z].append(sh[z])
        for n, q in sheets[l].items():
            if n not in names:
                names.append(n)
            _, _, _, dens, col = spec(cid, n); Mx = np.einsum("nb,bij->nij", q["W"], Si[:, :3, :3]); Nb = unit(np.einsum("fkji,fkj->fki", Mx[q["F"]], q["N"])); uv = np.zeros_like(q["uv"])
            for c in ch:
                if c["n"] == n:
                    m = q["pid"] == c["p"]; uv[m] = c["to"](q["uv"][m])
            cat["x"].append(unlbs(Si, q["W"], q["x"])); cat["F"].append(q["F"] + n0); n0 += len(q["x"]); cat["N"].append(Nb); cat["uv"].append(uv); cat["uv2"].append(q["uv"] * (1.7 if col[0] else 1.0)); cat["col"].append(np.tile(np.array(col, "f4"), (len(uv), 3, 1))); cat["W"].append(q["W"]); cat["part"].append(np.full(len(uv), names.index(n)))
            mi = np.full(len(uv), 1 if col[0] or col[1] else 0)
            if n in ("mail", "aventail"):
                mi[:] = 2 if n == "aventail" and False else 0
            cat["mi"].append(mi)
            for z in KEYS:
                cat[z].append(q["sh"].get(z, np.zeros_like(q["x"])))
        r = {q: np.concatenate(v).astype("i4" if q in ("F", "mi", "part") else "f4") for q, v in cat.items()}; r["parts"] = np.array(json.dumps(names)); P[f"outfit{l}"] = r; print(f"   LOD{l}: clothes and gear {len(r['F'])} tris: " + ", ".join(f"{n} {len(q['F'])}" for n, q in sheets[l].items()), flush=True)
    np.savez_compressed(os.path.join(C.CACHE, cid + "_n.npz"), bones=s.bones, **{f"{a}.{q}": v for a, p in P.items() for q, v in p.items()})
    if not nopaint:
        mean = paint(s, ch, scale, blob); print(f"   painted, mean colour {mean[:3]}", flush=True)
        if "nal" in names:
            knit(cid, P["outfit0"], json.loads(str(P["outfit0"]["parts"])))
    print(f"[make] {cid} done in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    for c_ in sys.argv[1].split(","):
        run(C.full(c_), "--nopaint" in sys.argv)

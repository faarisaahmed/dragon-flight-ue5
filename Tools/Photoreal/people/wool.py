"""Round five, step 2 (numpy, outfits venv): the folds of drop.py laid into the finished person.

  bl.py --cmd <C.PY> Tools/Photoreal/people/wool.py <id>[,<id>] [--nopaint]
      <id>_base.npz (the fourth round's <id>_c.npz, kept once) + <id>_drop.npz -> <id>_c.npz and textures/<id>_outfit_{BaseColor,Normal,ORM}.png (from src5/, the fourth round's maps, kept once)

Mesh: the edges whose middle lies farthest off the straight line are split until the budget is used up, so the triangles sit in the folds; weights, uv and pose shapes go along.
What lies on the garment (apron, belt, gear, braid) moves with it. Normal map: what the fine sheet has more than the game mesh, over the old stitches and weave; the old painted folds go.
Colour: wear.py's dye stays, with the unevenness of use laid over it (paint.py)."""
import json
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
from body import Body, lbs, unlbs, vnormals  # noqa: E402

ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
# main: the sheets that get folds; pose: how the person stands while they form; grow: how much more stuff (sleeve, trunk, skirt or tails); bend: how stiff
WHO = {"islander_woman": dict(main=("kirtle",), pose=("idle_f", 120), grow=(0.20, 0.19, 0.09), bend=1.6, ease=0.011, hang=0.016),
       "islander_gaelwoman": dict(main=("kirtle",), pose=("idle_f", 60), grow=(0.11, 0.08, 0.05), bend=2.0, ease=0.005), "islander_oldman": dict(main=("tunic",), pose=("idle", 200), grow=(0.14, 0.11, 0.06), bend=1.6),
       "tiund_lagleader": dict(main=("coat",), pose=("idle", 100), grow=(0.10, 0.06, 0.03), bend=3.0, keep=55), "tiund_netthrower": dict(main=("coat",), pose=("idle", 100), grow=(0.05, 0.03, 0.02), bend=7.0, keep=55),
       "tiund_thrownetter": dict(main=("coat",), pose=("idle", 30), grow=(0.13, 0.08, 0.05), bend=2.0, keep=55), "tiund_hornman": dict(main=("coat",), pose=("idle", 30), grow=(0.05, 0.035, 0.025), bend=7.0, keep=55),
       "tiund_smokeman": dict(main=("coat",), pose=("idle", 160), grow=(0.12, 0.07, 0.05), bend=2.0, keep=55), "tiund_watch": dict(main=("coat",), pose=("idle", 160), grow=(0.15, 0.10, 0.05), bend=1.8)}
OUTER = ("jerkin", "mail", "cape", "hood", "aventail", "sash", "bandolier", "cloak", "cord", "roll")          # what lies over the garment: the garment is held there


def near(p, q, k=1):
    """nearest k of p for every q (scipy where there is one, Blender's tree in Blender)"""
    try:
        from scipy.spatial import cKDTree
        return cKDTree(p).query(q, k=k)
    except ImportError:
        from mathutils.kdtree import KDTree
        t = KDTree(len(p)); pad = lambda v: (*v, 0.0) if len(v) == 2 else v
        for i, v in enumerate(p):
            t.insert(pad(v), i)
        t.balance()
        if k > 1:
            r = [t.find_n(pad(v), k) for v in q]; return np.array([[a[2] for a in c] for c in r]), np.array([[a[1] for a in c] for c in r])
        r = [t.find(pad(v)) for v in q]; return np.array([a[2] for a in r]), np.array([a[1] for a in r])


def names(p):
    return [q["name"] if isinstance(q, dict) else q for q in json.loads(str(p["parts"]))]


# nine people had one trunk: girth of belly, chest, hips, arms, legs, neck and lower face against the fourth round (share of the distance from the bone; heights and bones stay)
BUILD = {"tiund_hornman": dict(belly=0.20, chest=0.04, hip=0.07, side=0.25, arm=0.07, leg=0.05, neck=0.08, jaw=0.055), "tiund_watch": dict(belly=-0.09, chest=-0.09, hip=-0.04, arm=-0.07, leg=-0.05, neck=-0.05, jaw=-0.035), "tiund_thrownetter": dict(belly=-0.06, chest=-0.03, arm=-0.04, leg=-0.03, jaw=-0.04),
         "tiund_lagleader": dict(belly=0.05, chest=0.05, arm=0.05, neck=0.05, jaw=0.02), "tiund_netthrower": dict(belly=-0.03, chest=0.04, arm=0.05), "tiund_smokeman": dict(belly=0.02, chest=-0.02), "islander_oldman": dict(belly=0.06, chest=-0.05, arm=-0.07, leg=-0.05, neck=-0.06),
         "islander_woman": dict(belly=0.05, chest=-0.03, arm=-0.05, bust=0.50, shoulder=(0.016, 0.013)), "islander_gaelwoman": dict(belly=0.08, hip=0.05, chest=0.04, arm=0.05, neck=0.03, jaw=0.025)}


def girth(B, cid, x, W):
    """where the points go: a field that all layers share, so nothing comes to lie otherwise than before"""
    b = BUILD[cid]; g = lambda k: b.get(k, 0.0); H = B.H; I = lambda *n: [B.bi[q + s] for q in n for s in ("_l", "_r")]; x = x.astype(float); tr = W[:, [B.bi[q] for q in ("pelvis", "spine_01", "spine_02", "spine_03")]].sum(1) + W[:, I("clavicle", "thigh")].sum(1) * 0.5
    z0, z1 = H("pelvis")[2], H("neck_01")[2]; t = (x[:, 2] - z0) / (z1 - z0); sp = np.stack([H(q) for q in ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01")]); ax = np.stack([np.interp(x[:, 2], sp[:, 2], sp[:, i]) for i in (0, 1)], 1); w = lambda m, s_: np.exp(-((t - m) / s_) ** 2)
    r = x[:, :2] - ax; f = g("belly") * w(0.24, 0.30) + g("chest") * w(0.78, 0.26) + g("hip") * w(-0.15, 0.25); d = np.zeros_like(x); d[:, :2] = r * (f * tr)[:, None] * [b.get("side", 1.0), 1];          # side: how much of it goes sideways, where the arms hang
    d[:, 1] += np.minimum(r[:, 1], 0) * g("belly") * 0.5 * w(0.20, 0.24) * tr
    for k, seg in (("arm", (("upperarm", "lowerarm"), ("lowerarm", "hand"))), ("leg", (("thigh", "calf"), ("calf", "foot")))):
        for u, v in seg:
            for s in ("_l", "_r"):
                p, q = H(u + s), H(v + s); a = (q - p) / np.linalg.norm(q - p); c = x - p; c = c - (c @ a)[:, None] * a; c *= np.minimum(1, 0.09 / np.maximum(np.linalg.norm(c, axis=1), 1e-9))[:, None]; taper = 1 - 0.6 * ss((c @ a) * 0 + ((x - p) @ a) / np.linalg.norm(q - p) - 0.2) if u == "lowerarm" else 1.0; d += c * (g(k) * W[:, B.bi[u + s]] * taper)[:, None]
    if g("bust"):                                                                    # a modest front: what stands forward at the height of the breasts goes back a little, in all layers alike
        d[:, 1] -= np.minimum(r[:, 1] + 0.055, 0) * g("bust") * w(0.60, 0.26) * np.exp(-(x[:, 0] / 0.17) ** 4) * np.minimum(tr, 1)
    if "shoulder" in b:                                                              # (in, down), m: the outline runs off from the neck and the arm hangs closer, the joint stays
        for s, k in (("_l", 1), ("_r", -1)):
            p = H("upperarm" + s); q = (x - p) * [1, 1, 1]; near_ = np.exp(-(np.linalg.norm(q * [0.8, 0.8, 1.0], axis=1) / 0.085) ** 4) * (W[:, [B.bi[n + s] for n in ("clavicle", "upperarm")]].sum(1) + 0.5 * W[:, B.bi["spine_03"]]).clip(0, 1); d += near_[:, None] * np.array([-k * b["shoulder"][0], 0, -b["shoulder"][1]]) * ss((k * q[:, 0] + 0.05) / 0.07)[:, None]
    hd = H("head"); c = x - hd; d[:, :2] += (c[:, :2] * (g("neck") * W[:, B.bi["neck_01"]])[:, None]); d[:, 0] += np.clip(c[:, 0], -0.09, 0.09) * g("jaw") * W[:, B.bi["head"]] * ss((0.055 - c[:, 2]) / 0.05); return d


def base(cid):
    """the person as the fourth round left it (kept once, so that this step can be run again), with the build of BUILD"""
    f = os.path.join(C.CACHE, cid + "_base.npz")
    if not os.path.exists(f):
        shutil.copy2(os.path.join(C.CACHE, cid + "_c.npz"), f)
    P = np.load(f, allow_pickle=True)["P"].item(); B = Body(cid)
    for p in P.values():
        if len(p["x"]):
            p["x"] = (p["x"] + girth(B, cid, p["x"], p["W"].astype(float))).astype("f4")
    if cid in ("islander_woman", "islander_gaelwoman"):
        try:
            import face
            import strands
        except ImportError:                                                          # drop.py in Blender, which has no scipy: it does not look at the hair
            return P
        face.enliven(cid, P, B); strands.loose(cid, P, B)
    return P


def split(F):
    """every triangle in four. -> faces, (a, b) of the new points"""
    n = F.max() + 1; e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); u, i = np.unique(e, axis=0, return_inverse=True); i = i.ravel().reshape(3, -1) + n; a, b, c = i
    return np.concatenate([np.stack(t, 1) for t in ((F[:, 0], a, c), (F[:, 1], b, a), (F[:, 2], c, b), (a, b, c))]), u


def sheet(P, main):
    o = P["outfit"]; n = names(o); m = np.isin(o["part"], [i for i, q in enumerate(n) if q in main]); F = o["F"][m]; ids, inv = np.unique(F, return_inverse=True); F = inv.reshape(-1, 3)
    x, W = o["x"][ids].astype(float), o["W"][ids].astype(float); F4, u = split(F); W4 = np.vstack([W, 0.5 * (W[u[:, 0]] + W[u[:, 1]])])
    return dict(m=m, ids=ids, F0=F, x=np.vstack([x, 0.5 * (x[u[:, 0]] + x[u[:, 1]])]), W=W4 / W4.sum(1, keepdims=True), F=F4, u=u)


def eased(B, co, F, W, p):
    """the body as the cloth meets it while it falls: the chest without the hollows between and under the breasts, and some room all round, as over a shift of coarse linen"""
    r = p.get("ease", 0.0); tr = ss(W[:, [B.bi[q] for q in ("spine_02", "spine_03")]].sum(1) * 1.5); x = co.copy(); n = len(x); e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); dg = np.bincount(e.ravel(), minlength=n)[:, None]
    for _ in range(60 if r else 0):
        s_ = np.zeros_like(x); np.add.at(s_, e[:, 0], x[e[:, 1]]); np.add.at(s_, e[:, 1], x[e[:, 0]]); x = x + (s_ / np.maximum(dg, 1) - x) * 0.5 * tr[:, None]
    x = x + vnormals(x, F) * (r * tr)[:, None]
    return bridged(B, x, W, p["hang"], F) if p.get("hang") else x


def bridged(B, x, W, fall, F):
    """what a wide gown hangs on: from the highest line of the chest the front goes straight down to the belt and straight across from side to side, it does not follow the body back in.
    fall: how far the front comes back towards the belt on 10 cm of height"""
    ts = W[:, [B.bi[q] for q in ("pelvis", "spine_01", "spine_02", "spine_03")]].sum(1); tr = ts > 0.55; h = 0.01; c = x[tr]; cx = np.median(c[:, 0]); cy = np.median(c[:, 1]); z0 = np.percentile(c[:, 2], 1); nx, nz = 41, int((c[:, 2].max() - z0) / h) + 2; out = x.copy()
    for sg in (-1, 1):                                                               # front (looks along -y) and, half as much, the hollow of the back
        g = np.full((nz, nx), np.nan); f = (c[:, 1] - cy) * sg > 0; i = np.clip(((c[f, 2] - z0) / h).astype(int), 0, nz - 1); j = np.clip(np.round((c[f, 0] - cx) / h + nx // 2).astype(int), 0, nx - 1); v = sg * (c[f, 1] - cy); o = np.argsort(v); g[i[o], j[o]] = v[o]
        for a in range(nz):                                                          # the upper hull of each height
            k = np.nonzero(np.isfinite(g[a]))[0]
            if len(k) < 4:
                g[a] = -9 if a == 0 else g[a - 1]; continue
            hull = []
            for q in k:
                while len(hull) > 1 and (g[a, hull[-1]] - g[a, hull[-2]]) * (q - hull[-2]) <= (g[a, q] - g[a, hull[-2]]) * (hull[-1] - hull[-2]):
                    hull.pop()
                hull.append(q)
            g[a] = np.interp(np.arange(nx), hull, g[a, hull]); g[a, :k[0]] = -9; g[a, k[-1] + 1:] = -9
        for a in range(nz - 2, -1, -1):
            g[a] = np.maximum(g[a], g[a + 1] - fall / 0.10 * h)
        ker = np.exp(-0.5 * (np.arange(-9, 10) / 3.4) ** 2); ok = (g > -1).astype(float); q = np.where(ok > 0, g, 0)          # no ridge and no points: evened over a hand's breadth
        for _ in (0, 1):
            q, ok = (np.apply_along_axis(np.convolve, 0, v_, ker, "same") for v_ in (q, ok)); q, ok = q.T, ok.T
        g = np.where(g > -1, q / np.maximum(ok, 1e-6), g); k = tr & ((x[:, 1] - cy) * sg > 0); ii = np.clip((x[k, 2] - z0) / h, 0, nz - 1.001); jj = np.clip((x[k, 0] - cx) / h + nx // 2, 0, nx - 1.001); i0, j0 = ii.astype(int), jj.astype(int); u, t = ii - i0, jj - j0; G = np.where(g < -1, np.nan, g)
        val = G[i0, j0] * (1 - u) * (1 - t) + G[i0 + 1, j0] * u * (1 - t) + G[i0, j0 + 1] * (1 - u) * t + G[i0 + 1, j0 + 1] * u * t; now = sg * (x[k, 1] - cy); zt = (x[k, 2] - B.H("spine_01")[2]) / (B.H("neck_01")[2] - B.H("spine_01")[2]); w = ss((zt + 0.05) / 0.25) * (1 if sg < 0 else 0.6); new = now + np.where(np.isfinite(val), np.clip(val - now, -0.035, 0.07), 0) * w * ss((now - 0.03) / 0.06) * ss((ts[k] - 0.58) / 0.35); out[k, 1] = cy + sg * new
    d = out - x; n = len(x); e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); dg = np.maximum(np.bincount(e.ravel(), minlength=n), 1)[:, None]          # towards the armpits it runs out softly
    for _ in range(40):
        s_ = np.zeros_like(d); np.add.at(s_, e[:, 0], d[e[:, 1]]); np.add.at(s_, e[:, 1], d[e[:, 0]]); d = 0.5 * d + 0.5 * s_ / dg
    return x + d


def part(P, S, *w):
    o = P["outfit"]; n = names(o); v = np.unique(o["F"][np.isin(o["part"], [i for i, q in enumerate(n) if q in w])]); return lbs(S, o["W"][v].astype(float), o["x"][v].astype(float)), v


def hold(B, P, G, y, p):
    """pin: 1 held, 0 free. grow: share of more length"""
    S = B.skinmats(B.clip_loc(*p["pose"])); W = G["W"]; A = lambda *b: W[:, [B.bi[q + s] for q in b for s in ("_l", "_r")]].sum(1); arm = A("upperarm", "lowerarm", "hand"); belt = part(P, S, "belt")[0]; zb = belt[:, 2]
    d = y[:, 2] - belt[near(belt[:, :2], y[:, :2])[1], 2]; trunk = 1 - ss(arm * 1.6); e = np.sort(np.concatenate([G["F"][:, [0, 1]], G["F"][:, [1, 2]], G["F"][:, [2, 0]]]), 1); u, c = np.unique(e, axis=0, return_counts=True); rim = np.unique(u[c == 1]); hd = S[B.bi["neck_01"]][:3] @ np.r_[B.H("neck_01"), 1]
    r = rim[np.linalg.norm(y[rim] - hd, axis=1) < 0.24]; dn = near(y[r], y)[0] if len(r) else np.full(len(y), 9.0)
    pin = np.maximum(ss(1 - np.abs(d) / 0.022) * (trunk > 0.5), ss((0.05 - dn) / 0.035)); low = ss((-d - 0.02) / 0.14) * trunk; pin = np.maximum(pin, low * p.get("skirt", 0.03)); c = rim[arm[rim] > 0.6]; dc = near(y[c], y)[0] if len(c) else np.full(len(y), 9.0); pin = np.maximum(pin, ss((0.045 - dc) / 0.02))          # cuffs are tied: the long sleeve is pushed up into folds above them
    gs, gt, gk = p["grow"]; up = ss(d / 0.03); grow = (gs * (1 - trunk) + trunk * (gt * up + gk * (1 - up))) * (1 - ss((0.07 - dn) / 0.06)) * (1 - ss((0.05 - dc) / 0.03)); print("[hold] belt", zb.min().round(3), zb.max().round(3), "pinned", int((pin > 0.5).sum()), "of", len(y), flush=True)
    c, v = part(P, S, *[q for q in names(P["outfit"]) if q.startswith(OUTER)])
    if len(v):                                                                       # held under what is worn over it, free again two fingers from its edge
        d, i = near(c, y); pin = np.maximum(pin, ss((0.032 - d) / 0.014)); grow = grow * (1 - ss((0.045 - d) / 0.014))
    return pin, grow, low




def nz(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


BAR = np.array([[[1, 0, 0], [.5, .5, 0], [.5, 0, .5]], [[0, 1, 0], [0, .5, .5], [.5, .5, 0]], [[0, 0, 1], [.5, 0, .5], [0, .5, .5]], [[.5, .5, 0], [0, .5, .5], [.5, 0, .5]]])          # corners of split()'s four faces in the old one


def refine(o, G, xh, room):
    """o: the outfit piece; the main sheet's triangles are split where the folds need it. xh: place of all points of the fine sheet. -> new piece, {which fine point a new point is}"""
    ids, F0, u, n0 = G["ids"], G["F0"], G["u"], len(G["ids"]); nv = len(o["x"]); mid = 0.5 * (xh[u[:, 0]] + xh[u[:, 1]]); dev = np.linalg.norm(xh[n0:] - mid, axis=1); ln = np.linalg.norm(xh[u[:, 0]] - xh[u[:, 1]], axis=1)
    want = np.argsort(-dev * np.sqrt(ln)); k = min(int(room / 2), int((dev > 0.0007).sum())); on = np.zeros(len(u), bool); on[want[:k]] = True; print(f"   split {k} of {len(u)} edges; farthest left {dev[~on].max()*1000:.1f} mm, 95% {np.percentile(dev[~on], 95)*1000:.1f} mm", flush=True)
    new = np.full(len(u), -1); new[on] = nv + np.arange(k); e = np.sort(np.concatenate([F0[:, [0, 1]], F0[:, [1, 2]], F0[:, [2, 0]]]), 1); key = {tuple(a): i for i, a in enumerate(u.tolist())}; E = np.array([key[tuple(a)] for a in e.tolist()]).reshape(3, -1).T
    full = ids[F0]; main = np.nonzero(G["m"])[0]; faces, src, bar = [], [], []; I = np.eye(3); M = np.array([[0.5, 0.5, 0], [0, 0.5, 0.5], [0.5, 0, 0.5]])
    def put(sel, *cs):
        """cs: three corners, each (kind, which): kind 0 an old corner, 1 the middle of edge which"""
        faces.append(np.stack([full[sel, w] if q == 0 else new[E[sel, w]] for q, w in cs], 1)); src.append(main[sel]); bar.append(np.tile(np.stack([I[w] if q == 0 else M[w] for q, w in cs])[None], (len(sel), 1, 1)))
    s3 = on[E]; c = s3.sum(1); z = np.arange(len(F0)); put(z[c == 0], (0, 0), (0, 1), (0, 2)); a = z[c == 3]; put(a, (0, 0), (1, 0), (1, 2)); put(a, (0, 1), (1, 1), (1, 0)); put(a, (0, 2), (1, 2), (1, 1)); put(a, (1, 0), (1, 1), (1, 2))
    for i in range(3):
        j, h = (i + 1) % 3, (i + 2) % 3; a = z[(c == 1) & s3[:, i]]; put(a, (0, i), (1, i), (0, h)); put(a, (1, i), (0, j), (0, h)); a = z[(c == 2) & ~s3[:, h]]          # edges i and j are split, h is whole
        put(a, (1, i), (0, j), (1, j)); put(a, (0, i), (1, i), (1, j)); put(a, (0, i), (1, j), (0, h))
    F, src, bar = np.concatenate(faces), np.concatenate(src), np.concatenate(bar); rest = ~G["m"]; q = {}
    for name, v in o.items():
        v = np.asarray(v) if not isinstance(v, str) else v
        if name == "F":
            q[name] = np.concatenate([v[rest], F]).astype("i4")
        elif name in ("N", "uv", "uv2", "col"):
            t = np.einsum("fcb,fbk->fck", bar, v[src].astype(float)); t = nz(t) if name == "N" else t; q[name] = np.concatenate([v[rest], t.astype(v.dtype)])
        elif name in ("mi", "part"):
            q[name] = np.concatenate([v[rest], v[src]])
        elif name in ("x", "W", "sit", "cower", "kneel_tend"):
            t = v[ids[u[on]]].astype(float).mean(1); q[name] = np.concatenate([v, t.astype(v.dtype)])
        else:
            q[name] = v
    fine = np.full(len(q["x"]), -1); fine[ids] = np.arange(n0); fine[nv:] = n0 + np.nonzero(on)[0]; return q, fine


def calm(G, D, low):
    """What falling did to the large shape is taken back where the cut and the weights of skirt and tails were made with care (skirt.py): only the folds stay there. And the
    turned-in edge of a hem goes with the cloth over it, or it would stand off like a pipe."""
    from scipy import sparse as SP
    from scipy.spatial import cKDTree
    n = len(D); F = G["F"]; e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); A = SP.coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr(); A.data[:] = 1; A = SP.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A; L = D.copy()
    for _ in range(170):
        L = 0.4 * L + 0.6 * (A @ L)
    D = D - L * low[:, None]; m = np.linalg.norm(D, axis=1); cap = 0.026 * low + 0.055 * (1 - low); D = D / ((1 + (m / cap) ** 4) ** 0.25)[:, None]; es = np.sort(e, 1); u, c = np.unique(es, axis=0, return_counts=True); rim = np.unique(u[c == 1]); x = G["x"]; d = cKDTree(x[rim]).query(x)[0]; w = ss((0.036 - d) / 0.016); i = np.nonzero(w > 0)[0]; dd, j = cKDTree(x).query(x[i], k=40); g = np.exp(-(dd / 0.010) ** 2)
    S = (D[j] * (g / g.sum(1, keepdims=True))[..., None]).sum(1); D[i] += (S - D[i]) * w[i][:, None]
    b = low > 0.95; z0, z1 = np.percentile(x[b][:, 2], 6), x[b][:, 2].max(); hem = b & (x[:, 2] < z0 + 0.01); D[:, 2] -= D[hem, 2].mean() * low * np.clip((z1 - x[:, 2]) / (z1 - z0), 0, 1)          # folds take up length: the hem stays at its height
    return D


def clear(x, F, X, N, gap=0.0035, rounds=4, room=None):
    """a cloth that lies on the garment is lifted off its folds, as a whole cloth is: the lift is taken over two fingers' width and evened, so the edge stays a line. room: 0..1, where it may"""
    from scipy.spatial import cKDTree
    t = cKDTree(X); v = np.unique(F); nb, ib = cKDTree(x[v]).query(x[v], k=min(60, len(v)))
    for _ in range(rounds):
        d, i = t.query(x[v], k=16); h = np.where(d < 0.030, ((X[i] - x[v][:, None]) * N[i]).sum(2), -9.0); side = np.linalg.norm(X[i] - x[v][:, None] - h[..., None] * N[i], axis=2); g = np.where((side < 0.013) & (h > -0.02) & (h < 0.03), h + gap, 0).max(1).clip(0, 0.02); g = np.where(nb < 0.020, g[ib], 0).max(1); w = np.exp(-(nb / 0.014) ** 2); g = (g[ib] * w).sum(1) / w.sum(1); n = (nz(N[i[:, :6]].mean(1))[ib] * w[..., None]).sum(1)
        x = x.copy(); x[v] += nz(n) * (g if room is None else g * room(x[v]))[:, None]
    return x


def pressed(o, x0):
    """1 free, towards 0 where the apron lies on the garment and holds it flat; free again at the apron's edge"""
    n = names(o)
    if "apron" not in n:
        return np.ones(len(x0))
    from scipy.spatial import cKDTree
    F = o["F"][o["part"] == n.index("apron")]; x = o["x"].astype(float); v = np.unique(F); w = np.unique(np.round(x[v], 5), axis=0, return_inverse=True)[1].ravel(); j = np.zeros(len(x), int); j[v] = w; e = np.sort(np.concatenate([j[F][:, [0, 1]], j[F][:, [1, 2]], j[F][:, [2, 0]]]), 1); u, c = np.unique(e, axis=0, return_counts=True); rim = np.isin(w, np.unique(u[c == 1]))
    d = cKDTree(x[v]).query(x0)[0]; r = cKDTree(x[v][rim]).query(x0)[0] if rim.any() else np.full(len(x0), 9.0); return 1 - 0.85 * ss((0.030 - d) / 0.014) * ss((r - 0.004) / 0.035)


SHAPES = ("sit", "cower", "kneel_tend")


def unfold(t, was, zb, B):
    """Seated, crouched or kneeling the skirt and the tails lie as settle.py laid them (cloth over thighs and ground): there the folds of the standing pose go out again."""
    x = t["x"].astype(float); arm = t["W"][:, [B.bi[b + s] for b in ("upperarm", "lowerarm", "hand") for s in ("_l", "_r")]].sum(1); k = ss((zb + 0.02 - was[:, 2]) / 0.05) * (1 - ss(arm * 3))
    for c in SHAPES:
        if c in t:
            t[c] = (t[c] - (x - was) * k[:, None]).astype(t[c].dtype)


def outside(y, F, X, FX, gap=0.004, rounds=3):
    """y, a cloth in the standing pose, is brought out of the body X where it has sunk in; the lift fades over the neighbours. Works in Blender too."""
    N, e, n0 = vnormals(X, FX), np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 0; dg = np.maximum(np.bincount(e.ravel(), minlength=len(y)), 1); y = y.copy()
    for _ in range(rounds):
        d, i = near(X, y, 4); w = 1 / (d + 1e-3) ** 2; w = w / w.sum(1, keepdims=True); n = nz((N[i] * w[..., None]).sum(1)); h = (((X[i] - y[:, None]) * N[i]).sum(2) * w).sum(1); g = np.where((d[:, 0] < 0.035) & (h < 0.032) & ((vnormals(y, F) * n).sum(1) > 0.2), h + gap, 0).clip(0); n0 = max(n0, int((g > gap).sum())); up = g.copy()
        for _ in range(4):
            s_ = np.zeros(len(y)); np.add.at(s_, e[:, 0], g[e[:, 1]]); np.add.at(s_, e[:, 1], g[e[:, 0]]); g = np.maximum(up, 0.85 * s_ / dg)
        y = y + n * g[:, None]
    return y, n0


LIES = {"apron": 0.0035, "hood_patch": 0.0020, "lag_tab": 0.0032}          # sewn or tied on: how far off the garment


def lifted(y, t, n, X, N, room, more):
    for j, w in enumerate(n):
        if w in LIES and (t["part"] == j).any():
            y = clear(y, t["F"][t["part"] == j], X, N, LIES[w] + more, room=room)
    return y


def carry(x, X0, D, reach=0.045, k=24):
    """how a thing near the garment goes along with it"""
    from scipy.spatial import cKDTree
    d, i = cKDTree(X0).query(x, k=k); w = np.exp(-(d / 0.018) ** 2) + 1e-9; return (D[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1) * ss((reach - d[:, 0]) / 0.02)[:, None]


def atlas(F3, uv, S):
    from rast import raster
    n = len(uv); q = np.zeros((n * 3, 3)); q[:, 0] = uv.reshape(-1, 2)[:, 0] * S; q[:, 1] = (1 - uv.reshape(-1, 2)[:, 1]) * S; t, b, _ = raster(q, np.arange(n * 3).reshape(-1, 3).astype(np.int64), S, S); return t, np.concatenate([b, 1 - b.sum(2, keepdims=True)], 2)


def maps(cid):
    from PIL import Image
    d = os.path.join(C.CACHE, "src5"); os.makedirs(d, exist_ok=True); r = {}
    for k in ("BaseColor", "Normal", "ORM"):
        f = os.path.join(d, f"{cid}_outfit_{k}.png")
        if not os.path.exists(f):
            shutil.copy2(os.path.join(C.SHIPPED, "textures", f"{cid}_outfit_{k}.png"), f)
        r[k] = np.asarray(Image.open(f))
    return r


def run(cid, paint=True):
    from PIL import Image
    from scipy import ndimage as ND
    p = WHO[cid]; P = base(cid); bones = np.load(os.path.join(C.CACHE, cid + "_base.npz"), allow_pickle=True)["bones"]; B = Body(cid); o = P["outfit"]; G = sheet(P, p["main"]); z = np.load(os.path.join(C.CACHE, cid + "_drop.npz")); xh, x0 = z["x"].astype(float), z["x0"].astype(float)
    assert np.allclose(x0, G["x"], atol=1e-5), "drop.py has to run again"
    D = calm(G, xh - x0, z["low"].astype(float)); D *= pressed(o, x0)[:, None]; S_ = B.skinmats(B.clip_loc(*p["pose"])); yb, sunk = outside(lbs(S_, G["W"], x0 + D), G["F"], lbs(S_, B.W, B.co + girth(B, cid, B.co, B.W)), B.tri); xh = unlbs(S_, G["W"], yb); D = xh - x0; print(f"   {sunk} points were in the body", flush=True); n = names(o); pn = np.array(n)
    rest = sum(len(P[k]["F"]) for k in P if k not in ("outfit1", "outfit2")); hd = P["body"]; spare = int(0.31 * (np.abs(hd["x"][hd["F"]][..., 0]).max(1) > 0.28).sum()); room = p.get("budget", 89500) - rest + spare; q, fine = refine(o, G, xh, room); was = q["x"].astype(float); main = fine >= 0; x = q["x"].astype(float); x[main] = xh[fine[main]]; lay = np.full(len(x), -1); lay[q["F"].ravel()] = np.repeat(q["part"], 3)
    off = [i for i, w in enumerate(n) if w.startswith(("shoe", "breeks", "wrap", "shift", "nal", "cap", "mask", *p.get("still", ())))]; go = ~main & ~np.isin(lay, off) & (lay >= 0); x[go] += carry(x[go], x0, D)
    vh0, vh = vnormals(x0, G["F"]), vnormals(xh, G["F"]); zb = x[np.isin(lay, [i for i, w in enumerate(n) if w == "belt"])][:, 2].min(); under = lambda v: np.where(v[:, 2] > zb + 0.12, 1, ss((zb - 0.005 - v[:, 2]) / 0.10))          # the apron is tied in under the belt
    for k, w in enumerate(n):
        if w in LIES:
            x = clear(x, q["F"][q["part"] == k], xh, vh, LIES[w], room=under)
    q["x"] = x.astype("f4"); unfold(q, was, zb, B); mf = np.isin(q["part"], [i for i, w in enumerate(n) if w in p["main"]]); Fm = q["F"][mf]; a = q["N"].astype(float); vl = vnormals(x, Fm); v0 = np.zeros_like(x); v0[main] = vh0[fine[main]]; a[mf] = nz(a[mf] + vl[Fm] - v0[Fm]); q["N"] = a.astype("f4"); q["fresh"] = list(p["main"]); P["outfit"] = q
    for k in ("outfit1", "outfit2"):
        t = P[k]; y = t["x"].astype(float); w0 = y.copy(); l = np.full(len(y), -1); l[t["F"].ravel()] = np.repeat(t["part"], 3); g = ~np.isin(l, off); y = y + carry(y, x0, D) * g[:, None]; y = lifted(y, t, n, xh, vh, under, 0.003 if k == "outfit1" else 0.007); t["x"] = y.astype("f4"); unfold(t, w0, zb, B)
    if "hair" in P:
        h = P["hair"]; y = h["x"].astype(float); h["x"] = (y + carry(y, x0, D, 0.035)).astype("f4")
    np.savez_compressed(os.path.join(C.CACHE, cid + "_c.npz"), P=np.array(P, dtype=object), bones=bones); tot = sum(len(P[k]["F"]) for k in P if k not in ("outfit1", "outfit2")); print(f"[wool] {cid} {tot} tris, garment {int(mf.sum())}", flush=True)
    if not paint:
        return
    T = maps(cid); S = T["Normal"].shape[0]; uvh = np.einsum("fcb,fbk->fck", BAR.repeat(len(G["F0"]), 0), np.tile(o["uv"][G["m"]].astype(float), (4, 1, 1)))
    t, b = atlas(None, uvh, S); on = t >= 0; f3 = G["F"][t[on]]; w = b[on]; nc = np.einsum("fcb,fbk->fck", BAR.repeat(len(G["F0"]), 0), np.tile(o["N"][G["m"]].astype(float), (4, 1, 1))); nh = nz(np.einsum("nk,nkj->nj", w, nc[t[on]]) + np.einsum("nk,nkj->nj", w, (vh - vh0)[f3])); pos = np.einsum("nk,nkj->nj", w, x0[f3])
    lo = xh.copy(); A = np.zeros((len(xh), 2)); e = np.concatenate([G["F"][:, [0, 1]], G["F"][:, [1, 2]], G["F"][:, [2, 0]]]); dg = np.bincount(e.ravel(), minlength=len(xh))[:, None]
    for i in range(36):                                                              # how deep a place lies in the folds: against the sheet made smooth over some 1, 3 and 5 cm
        s_ = np.zeros_like(lo); np.add.at(s_, e[:, 0], lo[e[:, 1]]); np.add.at(s_, e[:, 1], lo[e[:, 0]]); lo = 0.5 * lo + 0.5 * s_ / np.maximum(dg, 1)
        if i in (5, 35):
            A[:, int(i == 35)] = ((xh - lo) * vh).sum(1)
    fold = np.einsum("nk,nkj->nj", w, A[f3]); tl, bl = atlas(None, q["uv"][mf].astype(float), S); ol = tl >= 0; both = on & ol; sub = both[on]; Nl = np.zeros((S, S, 3), "f4"); Fq = q["F"][mf]; uq = q["uv"][mf].astype(float); X = x[Fq]; e1, e2, d1, d2 = X[:, 1] - X[:, 0], X[:, 2] - X[:, 0], uq[:, 1] - uq[:, 0], uq[:, 2] - uq[:, 0]; det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]; det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]
    tg = nz((e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det); bt = nz((e2 * d1[:, :1] - e1 * d2[:, :1]) / det); j = tl[both]; nl = nz(np.einsum("nk,nkj->nj", bl[both], q["N"][mf][j].astype(float))); tt = tg[j] - nl * (tg[j] * nl).sum(1, keepdims=True); tt = nz(tt); bb = np.cross(nl, tt); bb *= np.sign((bb * bt[j]).sum(1, keepdims=True)); h = nh[sub]
    d = np.stack([(h * tt).sum(1), (h * bb).sum(1), np.maximum((h * nl).sum(1), 0.25)], 1); d = np.clip(d[:, :2] / d[:, 2:], -1.2, 1.2); I = T["Normal"][..., :3].astype("f4") / 127.5 - 1; g = np.zeros((S, S, 2), "f4"); m = on.astype("f4"); g[on] = I[on][:, :2] / np.maximum(I[on][:, 2:], 0.3); R = p.get("keep", 7) * S / 4096; wd = ND.gaussian_filter(m, R)
    hp = g - np.stack([ND.gaussian_filter(g[..., i] * m, R) / np.maximum(wd, 1e-3) for i in (0, 1)], -1); r = hp * m[..., None]; r[both] += d; Z = np.concatenate([r, np.ones((S, S, 1), "f4")], -1); Z = nz(Z); N8 = T["Normal"][..., :3].copy(); k = ND.binary_dilation(on, iterations=6)
    if k.any():
        ii = ND.distance_transform_edt(~on, return_indices=True)[1]; Zn = np.clip((Z + 1) * 127.5, 0, 255).round().astype(np.uint8); kk = on | (k & ~used_by_others(q, mf, S)); N8[kk] = Zn[ii[0][kk], ii[1][kk]]
    import paint as PT
    bc, orm = PT.cloth(cid, T["BaseColor"].copy(), T["ORM"].copy(), dict(q, x=was), n, on, pos, fold, S, B); out = C.TEX; os.makedirs(out, exist_ok=True)
    for name, v in (("Normal", N8), ("BaseColor", bc), ("ORM", orm)):
        Image.fromarray(v).save(os.path.join(out, f"{cid}_outfit_{name}.png"), compress_level=6)
    if cid in PT.SECOND:
        Image.fromarray(PT.cloth(cid, T["BaseColor"].copy(), T["ORM"].copy(), dict(q, x=was), n, on, pos, fold, S, B, **PT.SECOND[cid])[0]).save(os.path.join(out, f"{cid}_outfit_b_BaseColor.png"), compress_level=6)
    print("[wool] maps", cid, flush=True)


def used_by_others(q, mf, S):
    return atlas(None, q["uv"][~mf].astype(float), S)[0] >= 0


if __name__ == "__main__":
    for c in sys.argv[1].split(","):
        run(C.full(c), "--nopaint" not in sys.argv)

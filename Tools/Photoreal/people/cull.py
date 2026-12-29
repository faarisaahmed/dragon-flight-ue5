"""Step 2 (numpy + numba, in the outfits venv): what of the skin and hair is ever seen, what pushes through the clothes; LOD0 pieces.

  python3 Tools/Photoreal/bl.py --cmd <C.PY> Tools/Photoreal/people/cull.py <id>[,<id>] [--report]     <id>_m.npz -> <id>_c.npz
Everything is drawn (ids and depths) from ten sides in 45 frames of the game's clips, plus closer views of the head and the hands. A skin or hair
face that is never rightly seen goes (a border of two rings stays); the hidden border is drawn in by 3 mm so that it cannot come through.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
from body import Body  # noqa: E402
from rast import raster  # noqa: E402
from seen import pose4, sparse  # noqa: E402

FR = [("idle", 0), ("idle", 120), ("walk", 0), ("walk", 14), ("walk", 28), ("walk", 42), ("walk", 56), ("run", 0), ("run", 7), ("run", 15), ("run", 22), ("run", 30), ("run", 37), ("creep", 5), ("creep", 20), ("creep", 35), ("creep", 55),
      ("net_throw", 5), ("net_throw", 15), ("net_throw", 25), ("net_throw", 35), ("net_throw", 45), ("net_throw", 55), ("fall_back", 10), ("fall_back", 20), ("fall_back", 35), ("guard", 40), ("carry", 10), ("rope_haul", 10), ("rope_haul", 30), ("horn_blow", 40),
      ("sit", 0), ("sit", 60), ("cower", 20), ("cower", 60), ("kneel_tend", 20), ("call_wave", 20), ("walk_old", 20), ("idle_f", 20), ("run_f", 12), ("net_cast", 40)]
np.seterr(all="ignore")
AZ = [(a, e) for a, e in ((0, 0), (60, 0), (120, 0), (180, 0), (240, 0), (300, 0), (30, 38), (150, 38), (210, 38), (330, 38), (0, -30), (180, -30))]


def views(B, clip, f):
    M = B.world(B.clip_loc(clip, f))[:, :3, 3]
    P = lambda b: M[B.bi[b]]
    z1 = P("head")[2] + 0.25
    mid = np.array([P("pelvis")[0], P("pelvis")[1], z1 / 2])
    return [(mid, 2.05, (420, 760), AZ), (P("head") + [0, -0.02, 0.03], 0.46, (460, 460), AZ), (P("hand_l"), 0.36, (240, 240), AZ[::2]), (P("hand_r"), 0.36, (240, 240), AZ[::2])]


def load(cid, lod=0):
    z = np.load(os.path.join(C.CACHE, cid + "_m.npz"))
    P = {}
    for k in z.files:
        a, _, b = k.partition(".")
        if b:
            P.setdefault(a, {})[b] = z[k]
    out = P.pop(f"outfit{lod}")
    for q in ("outfit0", "outfit1", "outfit2"):
        P.pop(q, None)
    P["outfit"] = out
    return P, [str(b) for b in z["bones"]]


def scan(B, P, frames=FR):
    names = list(P)
    x = np.vstack([P[n]["x"] for n in names]).astype(float); W = np.vstack([P[n]["W"] for n in names]).astype(float)
    off = np.r_[0, np.cumsum([len(P[n]["x"]) for n in names])]
    F = np.vstack([P[n]["F"] + o for n, o in zip(names, off)]).astype(np.int64)
    kind = np.concatenate([np.full(len(P[n]["F"]), i) for i, n in enumerate(names)])
    oi = names.index("outfit")
    masked = np.zeros(len(F), bool)
    masked[kind == oi] = np.isin(P["outfit"]["mi"], [2])
    masked[kind == names.index("eyes")] = P["eyes"]["mi"] > 0              # the clear film hides nothing
    solid = np.nonzero(~masked)[0]
    cloth = np.nonzero((kind == oi) & ~masked)[0]
    pn = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(P["outfit"]["parts"]))]
    head = np.zeros(len(F), bool)
    head[kind == oi] = np.isin(P["outfit"]["part"], [i for i, n in enumerate(pn) if n.startswith(("cap", "hood", "nal", "kerchief", "mask")) and n != "cap_liner"])
    hairy = np.isin(kind, [i for i, n in enumerate(names) if n in ("hair", "brows", "lashes", "mouth", "eyes")])     # may lie on clothes, not come through a hat
    beard = kind == (names.index("beard") if "beard" in names else -1)
    dom = np.array(B.bones)[W[F].sum(1).argmax(1)]
    free = (kind == names.index("body")) & np.array([b.split("_")[0] in ("hand", "index", "middle", "ring", "pinky", "thumb", "head", "neck") for b in dom])      # hands and throat lie ON clothes
    idx, w4 = sparse(W)
    seen, poke = np.zeros(len(F), np.int64), np.zeros(len(F), np.int64)
    area = {}
    for clip, f in frames:
        X = x.copy()
        if clip in P["outfit"]:
            X[off[oi]:off[oi + 1]] += P["outfit"][clip]
        X = pose4(B.skinmats(B.clip_loc(clip, f)), idx, w4, X)
        n = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]])
        for vi, (c, span, (Wp, Hp), az) in enumerate(views(B, clip, f)):
            k = Hp / span; tot = 0
            near = np.linalg.norm(X - c, axis=1) < span * 1.2
            sub = solid[near[F[solid]].any(1)] if vi else solid
            csub = cloth[near[F[cloth]].any(1)] if vi else cloth
            for a_, e_ in az:
                a, e = np.radians(a_), np.radians(e_)
                d = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)]); r = np.array([np.cos(a), np.sin(a), 0.0]); u = np.cross(d, r)
                q = X - c
                S = np.stack([Wp / 2 + q @ r * k, Hp / 2 - q @ u * k, -(q @ d)], 1)
                t1, _, z1 = raster(S, F[sub], Hp, Wp)
                t2, _, z2 = raster(S, F[csub], Hp, Wp)
                m = t1 >= 0; i1 = np.where(m, sub[np.maximum(t1, 0)], 0)
                own = m & (kind[i1] != oi)
                h = own & (t2 >= 0)
                i2 = np.where(t2 >= 0, csub[np.maximum(t2, 0)], 0)
                dz = z2 - z1
                bad = h & (dz < 0.022) & (n[i2] @ d > 0) & ((n[i1] @ d > 0) | hairy[i1]) & ~beard[i1] & ~free[i1] & (~hairy[i1] | head[i2])
                ok = m & ~bad                                                    # the clothes count as seen too, for the faces of them that never are
                seen += np.bincount(i1[ok], minlength=len(F)); poke += np.bincount(i1[bad], minlength=len(F))
                if vi == 0:
                    tot += bad.sum()
            if vi == 0:
                area[clip] = max(area.get(clip, 0), round(float(tot / len(az) / (k / 100) ** 2), 2))
    r = {}
    o = 0
    for n_ in names:
        m = len(P[n_]["F"]); r[n_] = (seen[o:o + m], poke[o:o + m]); o += m
    return r, area


def rings(F, n, keep, k):
    v = np.zeros(n, bool); v[F[keep].ravel()] = True
    for _ in range(k):
        f = v[F].any(1); v[F[f].ravel()] = True
    return v[F].all(1)


def take(p, keep):
    q = {k: (v[keep] if len(np.shape(v)) and k in ("F", "N", "uv", "uv2", "col", "mi", "part") else v) for k, v in p.items() if not k.startswith("g.")}
    u, inv = np.unique(q["F"], return_inverse=True)
    q["F"] = inv.reshape(-1, 3).astype(np.int32)
    for k in ("x", "W", "sit", "cower", "kneel_tend"):
        if k in q:
            q[k] = q[k][u]
    return q


def refine(p, names, room, sag=0.0005):
    """Rounder outlines: edges of the named parts whose surface bows more than sag get a point on the curve of their normals."""
    pn = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(p["parts"]))]
    for _ in range(3):
        on = np.isin(p["part"], [i for i, n in enumerate(pn) if n in names]); F = p["F"]; x = p["x"].astype(float); N = p["N"].astype(float)
        e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); m = len(F)
        u, inv = np.unique(np.sort(e, 1), axis=0, return_inverse=True); inv = inv.ravel()
        a, b = np.concatenate([N[:, 0], N[:, 1], N[:, 2]]), np.concatenate([N[:, 1], N[:, 2], N[:, 0]])
        sw = e[:, 0] > e[:, 1]; a, b = np.where(sw[:, None], b, a), np.where(sw[:, None], a, b)
        cnt = np.bincount(inv); na, nb = np.zeros((len(u), 3)), np.zeros((len(u), 3)); np.add.at(na, inv, a); np.add.at(nb, inv, b)
        la, lb = np.linalg.norm(na, axis=1) / cnt, np.linalg.norm(nb, axis=1) / cnt; na /= np.maximum(np.linalg.norm(na, axis=1, keepdims=True), 1e-9); nb /= np.maximum(np.linalg.norm(nb, axis=1, keepdims=True), 1e-9)
        d = x[u[:, 1]] - x[u[:, 0]]; b_ = ((d * na).sum(1)[:, None] * na - (d * nb).sum(1)[:, None] * nb) / 8 * -1            # cubic on the two tangent planes, at the middle
        L = np.linalg.norm(d, axis=1); bow = np.linalg.norm(b_, axis=1); b_ *= np.minimum(1, 0.12 * L / np.maximum(bow, 1e-12))[:, None]
        same = np.ones(len(u), bool); q = np.zeros(len(u), bool); q[inv[np.tile(on, 3)]] = True
        ok = q & (la > 0.95) & (lb > 0.95) & (cnt == 2) & (L > 0.006) & (bow > sag)
        order = np.argsort(-bow * ok)[: max(0, int(room / 2))]; go = np.zeros(len(u), bool); go[order] = ok[order]
        if not go.any():
            break
        new = np.full(len(u), -1); new[go] = len(x) + np.arange(go.sum())
        for k in ("x", "W", "sit", "cower", "kneel_tend"):
            if k in p:
                mid = 0.5 * (p[k][u[go, 0]] + p[k][u[go, 1]]); p[k] = np.vstack([p[k], (mid + b_[go] if k == "x" else mid).astype("f4")])
        M = new[inv].reshape(3, m).T; T, S, B3 = [], [], []                                # per corner: barycentric rows of the old triangle
        I = np.eye(3); H = np.array([[.5, .5, 0], [0, .5, .5], [.5, 0, .5]])
        for pat in range(1, 8):
            f = np.nonzero((M[:, 0] >= 0) * 1 + (M[:, 1] >= 0) * 2 + (M[:, 2] >= 0) * 4 == pat)[0]
            if not len(f):
                continue
            c = {0: (lambda t: F[t, 0]), 1: (lambda t: F[t, 1]), 2: (lambda t: F[t, 2]), 3: (lambda t: M[t, 0]), 4: (lambda t: M[t, 1]), 5: (lambda t: M[t, 2])}; w = np.vstack([I, H])
            for t in {1: ((0, 3, 2), (3, 1, 2)), 2: ((0, 1, 4), (0, 4, 2)), 4: ((0, 1, 5), (5, 1, 2)), 3: ((3, 1, 4), (0, 3, 4), (0, 4, 2)), 6: ((4, 2, 5), (0, 1, 4), (0, 4, 5)), 5: ((0, 3, 5), (3, 1, 2), (3, 2, 5)), 7: ((0, 3, 5), (3, 1, 4), (5, 4, 2), (3, 4, 5))}[pat]:
                T.append(np.stack([c[j](f) for j in t], 1)); S.append(f); B3.append(np.tile(w[list(t)], (len(f), 1, 1)))
        k = (M < 0).all(1); T, S, B3 = np.vstack(T), np.concatenate(S), np.concatenate(B3)
        for q_ in ("N", "uv", "uv2", "col"):
            p[q_] = np.concatenate([p[q_][k], np.einsum("fij,fjk->fik", B3, p[q_][S]).astype("f4")])
        nl = p["N"]; p["N"] = nl / np.maximum(np.linalg.norm(nl, axis=2, keepdims=True), 1e-9)
        for q_ in ("mi", "part"):
            p[q_] = np.concatenate([p[q_][k], p[q_][S]])
        p["F"] = np.concatenate([F[k], T.astype(F.dtype)]); room -= len(p["F"]) - m
    return p


def thin(p, names, drop, cosn=0.985):
    """Fewer triangles where cloth is flat: inner points without a seam in uv, normal or part are pulled into a neighbour, flattest and shortest first."""
    import heapq
    pn = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(p["parts"]))]; on = np.isin(p["part"], [i for i, n in enumerate(pn) if n in names])
    F = p["F"].copy(); x = p["x"].astype(float); alive = np.ones(len(F), bool); C = {k: p[k].copy() for k in ("N", "uv", "uv2", "col")}
    vf = [set() for _ in range(len(x))]
    for f, t in enumerate(F):
        for v in t:
            vf[v].add(f)
    corner = lambda f, v: int(np.nonzero(F[f] == v)[0][0])
    nrm = lambda t: np.cross(x[t[1]] - x[t[0]], x[t[2]] - x[t[0]])
    def cost(v, u):
        A = vf[v]; S = [f for f in A if u in F[f]]
        if len(S) != 2 or not all(on[f] for f in A):
            return None
        q = np.array([C["uv"][f, corner(f, v)] for f in A]); n = np.array([C["N"][f, corner(f, v)] for f in A])
        if np.ptp(q, 0).max() > 1e-5 or (n @ n[0]).min() < 0.995:
            return None
        nb = set(F[list(A)].ravel().tolist()) - {v}
        if len(nb) != len(A) or len(nb & (set(F[list(vf[u])].ravel().tolist()) - {u})) != 2:
            return None                                                         # a border point, or the pull would pinch the sheet
        a, b = (C["uv"][f, corner(f, u)] for f in S)
        if np.abs(a - b).max() > 1e-5 or C["N"][S[0], corner(S[0], u)] @ n[0] < cosn:
            return None
        worst = 0.0
        for f in A:
            if f in S:
                continue
            t = F[f].copy(); o = nrm(t); t[t == v] = u; m = nrm(t); lo, lm = np.linalg.norm(o), np.linalg.norm(m)
            if lm < 1e-9 or o @ m < 0.94 * lo * lm:
                return None
            e = max(np.linalg.norm(x[t[i]] - x[t[i - 1]]) for i in range(3))
            if e > 0.05 or lm < 0.12 * e * e:
                return None
            worst = max(worst, abs((x[v] - x[u]) @ m) / lm)
        return worst + 0.02 * np.linalg.norm(x[u] - x[v])
    H = []
    def push(v):
        nb = {int(w) for f in vf[v] for w in F[f]} - {v}; c = [(k, u) for u in nb for k in [cost(v, u)] if k is not None]
        if c:
            k, u = min(c); heapq.heappush(H, (k, v, u))
    for v in np.unique(F[on]):
        push(int(v))
    gone = 0
    while H and gone < drop:
        k, v, u = heapq.heappop(H)
        if not vf[v] or not vf[u]:
            continue
        k2 = cost(v, u)
        if k2 is None or k2 > k + 1e-7:
            if k2 is not None:
                heapq.heappush(H, (k2, v, u))
            continue
        S = [f for f in vf[v] if u in F[f]]; at = {q: C[q][S[0], corner(S[0], u)].copy() for q in C}; ring = {int(w) for f in vf[v] for w in F[f]} - {v}
        for f in list(vf[v]):
            if f in S:
                alive[f] = False
                for w in F[f]:
                    vf[w].discard(f)
            else:
                c = corner(f, v); F[f, c] = u; vf[u].add(f)
                for q in C:
                    C[q][f, c] = at[q]
        vf[v] = set(); gone += 2
        for w in ring:
            push(w)
    p["F"] = F
    p.update(C)
    print(f"   cloth thinned: {gone} tris")
    return take(p, alive)


def upright(p, B):
    """Shading normals that point away from (or into) their own face, left where cloth was folded or moved, would render as black tears.
    They are taken from the faces round them, in the pose people stand in, and never lean further than 70 degrees."""
    names = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(p["parts"]))]
    F, N, M = p["F"], p["N"].astype(float), np.einsum("vb,bij->vij", p["W"].astype(float), np.asarray(B.skinmats(B.clip_loc("idle", 0)), float)[:, :3])
    x = np.einsum("vij,vj->vi", M[:, :, :3], p["x"].astype(float)) + M[:, :, 3]; A = M[F][:, :, :, :3]
    g = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); a = np.linalg.norm(g, axis=1); g /= np.maximum(a, 1e-12)[:, None]
    n = np.einsum("fkij,fkj->fki", A, N); n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-9); dot = np.einsum("fkj,fj->fk", n, g); bad = (dot < 0.34) & (p["mi"] != 2)[:, None] & (a > 1e-9)[:, None]
    wide = np.isin(np.asarray(p["part"]), [i for i, q in enumerate(names) if q in ("cloak", "cape")]); bad |= wide[:, None] & (a > 1e-9)[:, None]                       # broad smooth cloth: all of it anew
    w = np.unique(np.round(p["x"], 5), axis=0, return_inverse=True)[1].reshape(-1)[F]; f = np.repeat(np.arange(len(F)), 3); order = np.argsort(w.ravel(), kind="stable"); start = np.searchsorted(w.ravel()[order], np.arange(w.max() + 2)); new = n.copy()
    for i, k in np.argwhere(bad):
        v = w[i, k]; q = f[order[start[v]:start[v + 1]]]; q = q[g[q] @ g[i] > 0.2]; m = (g[q] * a[q][:, None]).sum(0); m /= np.linalg.norm(m) + 1e-12; c = m @ g[i]
        if c < 0.34:
            t = m - c * g[i]; m = 0.34 * g[i] + 0.94 * t / (np.linalg.norm(t) + 1e-12)
        new[i, k] = m
    back = np.einsum("fkji,fkj->fki", A, new); back /= np.maximum(np.linalg.norm(back, axis=2, keepdims=True), 1e-9); N[bad] = back[bad]; p["N"] = N.astype("f4"); print(f"   normals set upright: {int(bad.any(1).sum())} faces")
    return p


ROUND = ("cap", "kerchief", "nal", "nal_brim", "hood", "cape", "aventail", "sash", "mask", "shoe_l", "shoe_r", "coat", "tunic", "mail", "jerkin", "kirtle", "breeks", "kertail", "sash_end0", "sash_end1", "sash_knot")


def run(cid, report):
    B = Body(cid)
    P, bones = load(cid)
    assert bones == B.bones
    if report:
        P = {k: v for k, v in np.load(os.path.join(C.CACHE, cid + "_c.npz"), allow_pickle=True)["P"].item().items()}
    if not report:                                                     # first what the clothes were cut for: CONTRACT.md groups, MANIFEST_outfits.json limits
        J = json.load(open(os.path.join(C.PARTS, "MANIFEST_outfits.json")))["people"][cid]
        b = P["body"]; x = b["x"]
        g = np.zeros(len(x), bool)
        for q in J["delete_skin_groups"]:
            if q != "hide_torso":
                g |= b["g." + q]
        t = b["g.hide_torso"] | b["g.hide_collar"]
        g |= b["g.hide_torso"] & (x[:, 2] < J["delete_hide_torso_and_collar_only_below_z"]) | t & (np.abs(x[:, 0]) > J["delete_hide_torso_and_collar_also_beyond_x"])
        keep = ~g[b["F"]].all(1)
        for q in ("F", "N", "uv", "uv2", "col", "mi"):
            b[q] = b[q][keep]
    r, area = scan(B, P)
    print(f"[cull] {cid} {'after' if report else 'before'}: skin or hair through the cloth, cm2 per side view, worst frame of each clip {area}", flush=True)
    if report:
        return area
    out = {}
    for n, p in P.items():
        s, k = r[n]
        F = p["F"]
        if n == "outfit":
            keep = rings(F, len(p["x"]), (s + k > 0) | (p["mi"] == 2), 4); out[n] = take(p, keep); print(f"   outfit never seen: {int((~keep).sum())}"); continue
        good = s > 0.25 * k
        if n == "body":
            # skin: seen faces and two rings; the rest goes. Hidden rest vertices are drawn in.
            hid = np.zeros(len(p["x"]), bool)
            for g in ("hide_torso", "hide_collar", "hide_upperarm", "hide_forearm", "hide_wrist", "hide_thigh", "hide_shin", "hide_foot"):
                hid |= p["g." + g]
            hd = p["W"][:, B.bi["head"]] + p["W"][:, B.bi["neck_01"]] > 0.5
            top = ~hid & hd & (p["x"][:, 2] > B.H("head")[2] + 0.075)           # scalp and brow: only what headgear leaves in sight
            good |= ~hid[F].any(1) & ~top[F].all(1)                       # face, ears, neck, hands always stay
            keep = rings(F, len(p["x"]), good, 3)
            vis = np.ones(len(p["x"]), bool); vis[F.ravel()] = False; vis[F[good].ravel()] = True
            fn = np.cross(p["x"][F[:, 1]] - p["x"][F[:, 0]], p["x"][F[:, 2]] - p["x"][F[:, 0]])
            vn = np.zeros_like(p["x"])
            for j in range(3):
                np.add.at(vn, F[:, j], fn)
            vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
            p["x"] = p["x"] - vn * (0.003 * (~vis))[:, None]
        elif n == "beard":
            keep = rings(F, len(p["x"]), s > 0, 1)
        elif n == "hair":
            keep = good | (k == 0) & rings(F, len(p["x"]), good, 1)
        else:
            keep = np.ones(len(F), bool)
            if n == "mouth":                                              # the lips never open (no jaw bone): only teeth that show
                keep = rings(F, len(p["x"]), s > 0, 2)
            if n == "eyes":                                               # front of the ball and the film over it
                ball = p["mi"] == 0; keep = rings(F, len(p["x"]), ball & (s > 0), 2)
                from scipy.spatial import cKDTree
                d, _ = cKDTree(p["x"][np.unique(F[keep & ball])]).query(p["x"])
                keep = np.where(ball, keep, d[F].max(1) < 0.0035)
        out[n] = take(p, keep)
        print(f"   {n}: {len(F)} -> {int(keep.sum())} tris", flush=True)
    n0 = len(out["outfit"]["F"]); room = 88800 - sum(len(p["F"]) for p in out.values())
    if room < 1500:                                                    # over the limit, or none left for round headgear
        out["outfit"] = thin(out["outfit"], ("kirtle", "apron", "tunic", "coat", "cloak"), 1500 - room); room = 88800 - sum(len(p["F"]) for p in out.values()); n0 = len(out["outfit"]["F"])
    for names, sg, sh in ((ROUND[:5], 0.0002, 0.5), (ROUND, 0.0004, 1)):
        out["outfit"] = refine(out["outfit"], names, (room - (len(out["outfit"]["F"]) - n0)) * sh, sg)
    out["outfit"] = upright(out["outfit"], B)
    print(f"   outfit rounded: {n0} -> {len(out['outfit']['F'])}")
    np.savez_compressed(os.path.join(C.CACHE, cid + "_c.npz"), P=np.array(out, dtype=object), bones=np.array(bones))
    print(f"[cull] {cid} total {sum(len(p['F']) for p in out.values())} tris", flush=True)


if __name__ == "__main__":
    for c in sys.argv[1].split(","):
        run(c, "--report" in sys.argv)

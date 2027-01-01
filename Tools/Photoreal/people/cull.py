"""Step 3 (numpy + numba, in the outfits venv): what of the skin and hair is ever seen, what pushes through the clothes; LOD0 pieces.

  python3 Tools/Photoreal/bl.py --cmd <C.PY> Tools/Photoreal/people/cull.py <id>[,<id>] [--report]     <id>_n.npz -> <id>_c.npz
Everything is drawn (ids and depths) from ten sides in 45 frames of the game's clips, plus closer views of the head and the hands. A skin or hair
face that is never rightly seen goes (a border of two rings stays); the hidden border is drawn in by 3 mm so that it cannot come through.
"""
import json
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
import face as FA  # noqa: E402
from body import Body  # noqa: E402
from rast import raster  # noqa: E402
from seen import pose4, sparse  # noqa: E402

FR = [("idle", 0), ("idle", 120), ("walk", 0), ("walk", 14), ("walk", 28), ("walk", 42), ("walk", 56), ("run", 0), ("run", 7), ("run", 15), ("run", 22), ("run", 30), ("run", 37), ("creep", 5), ("creep", 20), ("creep", 35), ("creep", 55),
      ("net_throw", 5), ("net_throw", 15), ("net_throw", 25), ("net_throw", 35), ("net_throw", 45), ("net_throw", 55), ("fall_back", 10), ("fall_back", 20), ("fall_back", 35), ("guard", 40), ("carry", 10), ("rope_haul", 10), ("rope_haul", 30), ("horn_blow", 40),
      ("sit", 0), ("sit", 60), ("cower", 20), ("cower", 60), ("kneel_tend", 20), ("call_wave", 20), ("walk_old", 20), ("idle_f", 20), ("run_f", 12), ("net_cast", 40), ("walk_f", 0), ("walk_f", 14), ("walk_f", 30)]
np.seterr(all="ignore")
AZ = [(a, e) for a, e in ((0, 0), (60, 0), (120, 0), (180, 0), (240, 0), (300, 0), (30, 38), (150, 38), (210, 38), (330, 38), (0, -30), (180, -30))]


def views(B, clip, f):
    M = B.world(B.clip_loc(clip, f))[:, :3, 3]
    P = lambda b: M[B.bi[b]]
    z1 = P("head")[2] + 0.25
    mid = np.array([P("pelvis")[0], P("pelvis")[1], z1 / 2])
    return [(mid, 2.05, (420, 760), AZ), (P("head") + [0, -0.02, 0.03], 0.46, (460, 460), AZ), (P("hand_l"), 0.36, (240, 240), AZ[::2]), (P("hand_r"), 0.36, (240, 240), AZ[::2])]


def load(cid, lod=0):
    z = np.load(os.path.join(C.CACHE, cid + "_n.npz"))
    P = {}
    for k in z.files:
        a, _, b = k.partition(".")
        if b:
            P.setdefault(a, {})[b] = z[k]
    out = P.pop(f"outfit{lod}")
    P["outfit"] = out
    return P, [str(b) for b in z["bones"]]


def scan(B, P, frames=FR):
    names = [k for k in P if k not in ("outfit0", "outfit1", "outfit2")]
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


RANK = dict(shift=1, breeks=1, hose=1, coat=2, tunic=2, kirtle=2, apron=3, jerkin=4, mail=4, sash=5, aventail=6, cape=6, cloak=6, hood=7)


def layers(B, P, frames=FR):
    """Cloth through cloth: cm2 per side view of a garment that shows although the one worn over it lies, face to us, less than 22 mm behind it.
    A forearm laid on the trunk is not counted. What lies within 15 mm of the upper garment's hem or armhole, where cloth meets cloth, is told apart.
    Worst frame of each clip as (in the open cloth, at an edge), and the worst pairs of garments in the open cloth."""
    o = P["outfit"]; pn = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(o["parts"]))]; rk = np.array([RANK.get(n, 0) for n in pn])[o["part"]]; F = o["F"].astype(np.int64); x, W = o["x"].astype(float), o["W"].astype(float)
    dom = np.array([b.split("_")[0] for b in B.bones])[W[F].sum(1).argmax(1)]; fore = np.isin(dom, ["lowerarm", "hand"]); idx, w4 = sparse(W); per, pairs = {}, {}; ok, ko = np.zeros(len(F), np.int64), np.zeros(len(F), np.int64)
    from scipy.spatial import cKDTree
    edge = np.zeros(len(F), bool)
    for g in set(o["part"][rk > 1]):
        m = np.nonzero(o["part"] == g)[0]; _, w = np.unique(np.round(x[F[m]].reshape(-1, 3), 5), axis=0, return_inverse=True); T = w.reshape(-1, 3); e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); u, k = np.unique(e, axis=0, return_counts=True); r = np.zeros(w.max() + 1, bool); r[u[k == 1].ravel()] = True; q = x[F[m]].reshape(-1, 3)
        if r.any():
            edge[m] = (cKDTree(q[r[w.ravel()]]).query(q)[0] < 0.015).reshape(-1, 3).any(1)
    for clip, f in frames:
        X = pose4(B.skinmats(B.clip_loc(clip, f)), idx, w4, x); n = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]); c, span, (Wp, Hp), az = views(B, clip, f)[0]; k = Hp / span; tot = 0
        for a_, e_ in az:
            a, e = np.radians(a_), np.radians(e_); d = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)]); r = np.array([np.cos(a), np.sin(a), 0.0]); q = X - c; S = np.stack([Wp / 2 + q @ r * k, Hp / 2 - q @ np.cross(d, r) * k, -(q @ d)], 1); front = n @ d > 0
            t1, _, z1 = raster(S, F, Hp, Wp); r1 = np.where(t1 >= 0, rk[np.maximum(t1, 0)], 0); bad = np.zeros(t1.shape, bool); by = np.zeros(t1.shape, int)
            for g in sorted(set(rk[rk > 1])):
                sub = np.nonzero((rk == g) & front)[0]; t2, _, z2 = raster(S, F[sub], Hp, Wp); i2 = sub[np.maximum(t2, 0)]; m = (t2 >= 0) & (r1 > 0) & (r1 < g) & front[np.maximum(t1, 0)] & (z2 - z1 < 0.022) & (z2 >= z1) & ~(fore[np.maximum(t1, 0)] & ~fore[i2]) & ~bad; bad |= m; by[m] = i2[m] + 1
            by0 = by; rim = bad & edge[np.maximum(by - 1, 0)]; bad &= ~rim; tot = tot + np.array([bad.sum(), rim.sum()]); i, j = t1[bad], by[bad] - 1; ko += np.bincount(t1[(bad | rim) & (rk[np.maximum(by0 - 1, 0)] != 3)], minlength=len(F)); ok += np.bincount(t1[(t1 >= 0) & ~bad & ~rim], minlength=len(F))
            for key, cnt in zip(*np.unique(o["part"][i] * 1000 + o["part"][j], return_counts=True)):
                pairs[key] = pairs.get(key, 0) + cnt
        t = tot / len(az) / (k / 100) ** 2; per[clip] = [max(a, round(float(b), 2)) for a, b in zip(per.get(clip, (0, 0)), t)]
    s = 1 / (12 * (380 / 100 / 1.025) ** 2 * len(frames)); return ok, ko, per, {f"{pn[a // 1000]} through {pn[a % 1000]}": round(float(v * s), 2) for a, v in sorted(pairs.items(), key=lambda t: -t[1])[:4]}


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


def run(cid, report):
    B = Body(cid)
    if not report:
        P, bones = load(cid)
        assert bones == B.bones
    if report:
        P = {k: v for k, v in np.load(os.path.join(C.CACHE, cid + "_c.npz"), allow_pickle=True)["P"].item().items()}
    if not report:
        import brow as BW
        P["brows"] = BW.geometry(cid, P["brows"]); FA.express(cid, P); FA.bearing(cid, P, B)                        # everybody's own face and bearing
    if not report:                                                     # first what the clothes were cut for: CONTRACT.md groups, MANIFEST_outfits.json limits
        J = json.load(open(os.path.join(C.PARTS, "MANIFEST_outfits.json")))["people"][cid]
        b = P["body"]; x = b["x"]
        g = np.zeros(len(x), bool)
        for q in J["delete_skin_groups"]:
            if q != "hide_torso":
                g |= b["g." + q]
        t = b["g.hide_torso"] | b["g.hide_collar"]
        g |= b["g.hide_torso"] & (x[:, 2] < J["delete_hide_torso_and_collar_only_below_z"]) | t & (np.abs(x[:, 0]) > J["delete_hide_torso_and_collar_also_beyond_x"])
        if cid in ("islander_woman", "islander_gaelwoman"):               # nothing of the legs is there inside the long skirt
            lg = b["W"][:, [B.bi[k] for k in ("pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r")]].sum(1) > 0.5; g |= lg & (x[:, 2] > 0.20)
        keep = ~g[b["F"]].all(1)
        for q in ("F", "N", "uv", "uv2", "col", "mi"):
            b[q] = b[q][keep]
    r, area = scan(B, P)
    print(f"[cull] {cid} {'after' if report else 'before'}: skin or hair through the cloth, cm2 per side view, worst frame of each clip {area}", flush=True)
    if report:
        _, _, per, pairs = layers(B, P); print(f"[cull] {cid} cloth through cloth, cm2 per side view, worst frame {per}; mean by pair {pairs}", flush=True)
        json.dump(dict(skin_through_cloth_cm2=area, cloth_through_cloth_cm2=per, pairs_mean_cm2=pairs), open(os.path.join(C.CACHE, cid + "_poke.json"), "w")); return area
    out = {}
    for n, p in P.items():
        if n not in r:
            out[n] = p; continue                                         # the coarser levels of the clothes
        s, k = r[n]
        F = p["F"]
        if n == "outfit":
            pn = [q["name"] if isinstance(q, dict) else q for q in json.loads(str(p["parts"]))]; low = np.isin(p["part"], [i for i, q in enumerate(pn) if q in ("kirtle", "coat", "tunic", "apron", "breeks")]) & (p["x"][F][..., 2].max(1) < B.H("pelvis")[2] + 0.10)          # skirt and tails stay whole: how they lie seated or kneeling is only decided afterwards (settle.py)
            keep = rings(F, len(p["x"]), (s + k > 0) | (p["mi"] == 2) | low, 4); out[n] = take(p, keep); print(f"   outfit never seen: {int((~keep).sum())}"); continue
        good = s > 0.25 * k
        if n == "body":
            # skin: seen faces and two rings; the rest goes. Hidden rest vertices are drawn in.
            hid = np.zeros(len(p["x"]), bool)
            for g in ("hide_torso", "hide_collar", "hide_upperarm", "hide_forearm", "hide_wrist", "hide_thigh", "hide_shin", "hide_foot"):
                hid |= p["g." + g]
            hd = p["W"][:, B.bi["head"]] + p["W"][:, B.bi["neck_01"]] > 0.5
            top = ~hid & hd & (p["x"][:, 2] > B.H("head")[2] + 0.075)           # scalp and brow: only what headgear leaves in sight
            good |= ~hid[F].any(1) & ~top[F].all(1)                       # face, ears, neck, hands always stay
            dom = np.array([b.split("_")[0] for b in B.bones])[p["W"][F].sum(1).argmax(1)]; bad = ~np.isin(dom, ["head", "neck", "hand", "thumb", "index", "middle", "ring", "pinky"]) & (k > 0.7 * s)       # shoulders and chest that come through more than they show
            for _ in range(2):
                v = np.zeros(len(p["x"])); c = np.zeros(len(p["x"]))
                for j in range(3):
                    np.add.at(v, F[:, j], bad); np.add.at(c, F[:, j], 1)
                bad = bad | ((v / np.maximum(c, 1))[F].mean(1) > 0.4) & (s < 3 * k + 20)
            good &= ~bad; keep = rings(F, len(p["x"]), good, 2) & ~bad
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
    tot = sum(len(p["F"]) for n, p in out.items() if n not in ("outfit1", "outfit2"))
    import fitw
    bco = np.asarray(B.co, float); bt = cKDTree(bco)
    for k in range(3):                                                 # cloth that comes through what is worn over it is laid in under it there (nothing is cut out: that left teeth)
        ok, ko, per, pairs = layers(B, out); q = out["outfit"]; x = q["x"].astype(float); F = q["F"].astype(np.int64); a = np.zeros(len(x)); c = np.zeros(len(x))
        for j in range(3):
            np.add.at(a, F[:, j], ko / np.maximum(ok + ko, 1)); np.add.at(c, F[:, j], 1)
        _, w = np.unique(np.round(x, 5), axis=0, return_inverse=True); w = w.ravel(); T = w[F]; T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]; m = w.max() + 1; v = np.zeros(m); np.maximum.at(v, w, a / np.maximum(c, 1)); A = fitw.adj(T, m); v = np.clip(v / 0.35, 0, 1)[:, None]; u = v.copy()
        for _ in range(4):
            u = np.maximum(0.85 * A(u), v)
        d, i = bt.query(x); n = (x - bco[i]) / np.maximum(d, 1e-6)[:, None]; far = np.clip((d - 0.003) / 0.006, 0, 1)[:, None]          # towards the skin: both sides of a hem go the same way
        print(f"   cloth through cloth (open, edge) {per}; {pairs}; {int((v > 0.2).sum())} points laid in", flush=True)
        if k == 2:
            break
        out["outfit"]["x"] = (x - n * far * u[w] * 0.006).astype(np.float32)
    tot = sum(len(p["F"]) for n, p in out.items() if n not in ("outfit1", "outfit2"))
    if tot > 89400:                                                    # over the limit: flat cloth gives some back
        out["outfit"] = thin(out["outfit"], ("kirtle", "apron", "tunic", "coat", "cloak", "jerkin", "mail", "sash", "cape", "breeks", "hood", "bandolier"), tot - 89400)
    np.savez_compressed(os.path.join(C.CACHE, cid + "_c.npz"), P=np.array(out, dtype=object), bones=np.array(bones))
    print(f"[cull] {cid} total {sum(len(p['F']) for n, p in out.items() if n not in ('outfit1', 'outfit2'))} tris", flush=True)


if __name__ == "__main__":
    for c in sys.argv[1].split(","):
        run(c, "--report" in sys.argv)

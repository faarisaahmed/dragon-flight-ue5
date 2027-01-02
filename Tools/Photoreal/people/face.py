"""Each person's own rest expression and bearing, laid into the rest shape (called by cull.py). The skeleton and its rest pose stay as they are.

Expression: small moves of the skin (mm) at brows, lids, cheeks and mouth, set in the canonical face frame all nine heads share (heads/masks.py), different left
and right; lashes, brows and beard go with the skin; the eyeballs turn a few degrees. Bearing: small turns of head, neck, shoulders and fingers about their own
joints, laid into every piece with its own bone weights, so clothes and headgear go along and the clips play on top of them.
"""
import os

import numpy as np
from scipy.spatial import cKDTree

import common as C

# lid: upper lid down (+) or up (-), low: lower lid up; brow: inner, middle, outer up; knit: inner ends together; mouth: corner up, corner out; cheek: up;
# press: lips together; every pair is (left, right) in mm. gaze: yaw, pitch in degrees, off: how much the eyes differ. head: nod down, turn left, tilt left;
# neck: forward; shoulder: (left, right) up in mm; curl: fingers in degrees.
WHO = {
    "tiund_lagleader": dict(lid=(0.5, 0.2), low=(0.7, 0.5), brow=((-1.6, -1.2), (-1.0, -0.2), (0.2, 0.8)), knit=(1.4, 1.2), mouth=((-0.6, -1.0), (0, 0)), cheek=(0.4, 0.2), press=0.35, gaze=(2, 1.5), head=(-3, 3, 0), neck=0, shoulder=(4, 3), curl=8),
    "tiund_netthrower": dict(lid=(0.0, -0.3), low=(0.7, 1.0), brow=((0.3, 0.6), (0.6, 1.2), (0.2, 0.5)), knit=(0, 0), mouth=((1.5, 2.5), (0.8, 1.4)), cheek=(1.0, 1.6), press=0.1, gaze=(-3, 0.5), head=(-1, -4, -3), neck=0, shoulder=(-2, 3), curl=4),
    "tiund_thrownetter": dict(lid=(0.9, 0.1), low=(1.2, 0.4), brow=((-1.4, -0.6), (-1.6, 0.9), (-0.8, 1.4)), knit=(1.0, 0.8), mouth=((0.8, -0.8), (0.6, 0)), cheek=(1.3, 0.2), press=0.3, gaze=(4, 0), head=(2, 5, 3), neck=2, shoulder=(5, -3), curl=12),
    "tiund_hornman": dict(lid=(0.3, 0.6), low=(0.5, 0.7), brow=((1.2, 0.8), (1.6, 1.0), (0.2, -0.4)), knit=(0.5, 0.5), mouth=((-1.0, -0.6), (0, 0)), cheek=(0.2, 0.5), press=0.0, gaze=(-2, 2), head=(-4, -2, 2), neck=-1, shoulder=(-5, -4), curl=0),
    "tiund_smokeman": dict(lid=(0.7, 0.9), low=(1.1, 1.2), brow=((-1.8, -2.0), (-1.2, -1.4), (0.3, -0.2)), knit=(1.6, 1.6), mouth=((0, 0), (0, 0)), cheek=(0.8, 0.8), press=0.0, gaze=(0, 2.5), head=(5, 0, -2), neck=3, shoulder=(6, 6), curl=16),
    "tiund_watch": dict(lid=(-0.7, -0.4), low=(-0.2, 0.0), brow=((1.6, 1.3), (1.6, 1.0), (0.8, 0.4)), knit=(0.3, 0.3), mouth=((-0.4, 0.2), (0, 0)), cheek=(0, 0), press=-0.15, gaze=(5, 1), head=(-2, 6, 1), neck=1, shoulder=(5, 4), curl=5),
    "islander_woman": dict(lid=(-0.2, -0.5), low=(0.3, 0.1), brow=((2.0, 1.5), (0.5, 0.3), (-0.8, -0.6)), knit=(1.1, 1.0), mouth=((-0.9, -0.4), (0, 0)), cheek=(0, 0), press=0.4, gaze=(-3, 0), head=(2, -3, -3), neck=1, shoulder=(-1, 2), curl=6),
    "islander_gaelwoman": dict(lid=(0.4, 0.0), low=(0.6, 0.9), brow=((-0.8, 0.0), (-0.4, 1.4), (0.4, 1.6)), knit=(0.4, 0.2), mouth=((0.4, 1.3), (0.2, 0.7)), cheek=(0.4, 1.0), press=0.2, gaze=(3, 1), head=(-3, 4, -2), neck=-1, shoulder=(-4, -2), curl=2),
    "islander_oldman": dict(lid=(0.5, 0.9), low=(1.2, 1.0), brow=((0.8, 1.2), (0.9, 0.3), (-0.8, -1.2)), knit=(0.3, 0.3), mouth=((1.4, 1.0), (0.8, 0.6)), cheek=(1.6, 1.3), press=0.0, gaze=(-1, 2), head=(-2, -2, 3), neck=6, shoulder=(-7, -5), curl=14),
}
# no face is a mirror: nose tip to a side, jaw to a side, one corner of the mouth deeper (mm), the fold of one cheek deeper
SKEW = {"tiund_lagleader": (1.3, -0.9, 0.7), "tiund_netthrower": (-1.0, 1.1, -0.6), "tiund_thrownetter": (1.8, 0.8, 0.9), "tiund_hornman": (-1.7, -1.2, 0.8), "tiund_smokeman": (0.9, 0, 0), "tiund_watch": (-0.9, 0.9, -0.5), "islander_woman": (0.8, -0.9, 0.6), "islander_gaelwoman": (-1.1, 0.8, 0.7), "islander_oldman": (1.5, 1.4, -1.0)}
sm = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
unit = lambda a: a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


def rot(axis, deg):
    a = np.radians(deg); k = np.array(axis, float); K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def vn(x, F):
    n = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); o = np.zeros_like(x)
    for j in range(3):
        np.add.at(o, F[:, j], n)
    return unit(o)


def moves(c, S):
    """Metres each skin point goes, from its place c in the canonical face (left is +x, the face looks along -y)."""
    x, y, z = c.T; u = np.zeros_like(c); front = sm(-0.055, -0.085, y); mm = 1e-3
    for i, s in enumerate((1, -1)):
        G = lambda cx, cz, rx, rz: np.exp(-((x - s * cx) / rx) ** 2 - ((z - cz) / rz) ** 2) * front
        for a, (cx, cz) in zip(S["brow"], ((0.013, 1.674), (0.031, 1.677), (0.050, 1.672))):
            u[:, 2] += a[i] * mm * G(cx, cz, 0.013, 0.011)
        k = S["knit"][i] * mm * G(0.012, 1.675, 0.011, 0.012); u[:, 0] -= s * k; u[:, 1] -= 0.5 * k
        up, out = S["mouth"][0][i] * mm, S["mouth"][1][i] * mm; g = G(0.027, 1.5945, 0.013, 0.010); h = G(0.037, 1.613, 0.016, 0.015)
        u[:, 2] += up * g + 0.5 * max(up, 0) * h; u[:, 0] += s * (out * g + 0.3 * out * h); u[:, 1] += 0.4 * out * g - 0.35 * max(up, 0) * h
        k = S["cheek"][i] * mm * G(0.036, 1.638, 0.019, 0.013); u[:, 2] += k; u[:, 1] -= 0.45 * k
    a, b, t = S["skew"]; u[:, 0] += a * mm * np.exp(-(x / 0.017) ** 2 - ((z - 1.632) / 0.017) ** 2) * front + b * mm * sm(1.612, 1.570, z) * sm(-0.02, -0.07, y); u[:, 2] += t * mm * np.clip(x / 0.026, -1, 1) * np.exp(-((z - 1.5945) / 0.014) ** 2 - (x / 0.045) ** 4) * front
    lip = np.exp(-(x / 0.030) ** 4 - ((z - 1.5945) / 0.011) ** 2) * front
    u[:, 2] -= S["press"] * 0.35 * np.clip(z - 1.5945, -0.008, 0.008) * lip; u[:, 1] += S["press"] * 1.2 * mm * lip
    return u


def express(cid, P, S=None, far=1e-3):
    """Changes P (pieces of cull.py) in place."""
    S = S or dict(WHO[cid], skew=SKEW[cid]); D = np.load(os.path.join(C.ROOT, "Data/Photoreal/_cache/heads/out", cid + ".npz")); b = P["body"]; x0 = b["x"].astype(float); x = x0.copy()
    d, i = cKDTree(D["V"]).query(x0); c = D["C"][i].astype(float); head = (c[:, 2] > 1.55) & (d < far)
    x[head] += moves(c[head], S)
    for e, s in enumerate((1, -1)):                                         # the lids slide on the ball, round its middle
        ec, r = D["eyec"][e], float(D["eyer"][e]); q = x0 - ec; rim = D["P"][D[f"rim{e}"]] - ec; up = D[f"up{e}"]; xs = np.clip(q[:, 0], -0.0142, 0.0142)
        line = lambda m: (lambda a: np.interp(xs, a[:, 0], a[:, 2]))(rim[m][np.argsort(rim[m][:, 0])]); zu, zl = line(up), line(~up); w = np.clip(1 - (q[:, 0] / 0.0150) ** 2, 0, 1) ** 0.6 * (q[:, 1] < 0) * (np.linalg.norm(q, axis=1) < 0.034)
        mid = 0.5 * (zu + zl); hi = q[:, 2] - zu; lo = zl - q[:, 2]; a = np.where(q[:, 2] > mid, -S["lid"][e] * np.exp(-(np.maximum(hi, 0) / 0.0060) ** 2), S["low"][e] * np.exp(-(np.maximum(lo, 0) / 0.0075) ** 2)) * 1e-3 * w
        t = a / np.maximum(np.hypot(q[:, 1], q[:, 2]), 0.006); y, z = q[:, 1], q[:, 2]; n = np.stack([0 * t, y * np.cos(t) + z * np.sin(t) - y, z * np.cos(t) - y * np.sin(t) - z], 1); x += n
        E = P["eyes"]; ex = E["x"].astype(float); own = np.linalg.norm(ex - ec, axis=1) < 0.021; film = np.zeros(len(ex), bool); film[E["F"][E["mi"] == 2].ravel()] = True
        k = own & ~film; v = ex[k] - ec; ang = np.degrees(np.arccos(np.clip(-unit(v)[:, 1], -1, 1))); f = sm(78, 42, ang)[:, None]; R = rot((0, 0, 1), S["gaze"][0] + s * 1.2) @ rot((1, 0, 0), S["gaze"][1] * -1 + s * 0.35); v2 = v @ R.T; ex[k] = ec + v + f * (v2 - v); E["x"] = ex.astype(np.float32)
    u = x - x0; t = cKDTree(x0[head]); uh = u[head]
    n = vn(x, b["F"]) - vn(x0, b["F"]); b["N"] = unit(b["N"] + n[b["F"]]).astype(np.float32); b["x"] = x.astype(np.float32)
    for k in ("brows", "lashes", "beard", "eyes"):
        if k in P:
            p = P[k]; on = np.ones(len(p["x"]), bool)
            if k == "eyes":
                on[:] = False; on[p["F"][p["mi"] == 2].ravel()] = True          # the tear line goes with the lower lid
            q = p["x"][on].astype(float); d, j = t.query(q, k=6); w = 1 / (d + 3e-4) ** 2; y = p["x"].astype(float); y[on] += (uh[j] * (w / w.sum(1, keepdims=True))[..., None]).sum(1); p["x"] = y.astype(np.float32)
    vs = vn(x, b["F"])[head]; t = cKDTree(x[head])
    for k in ("brows", "hair") if cid.startswith("islander_") and "woman" in cid else ("brows",):       # hairs on the skin are lit like the skin, not each strip by its own tilt (that made them blue-black)
        p = P[k]; y = p["x"].astype(float); d, j = t.query(y, k=6); v = unit(vs[j].mean(1)); w = np.clip((0.014 - d[:, 0]) / 0.006, 0, 1) * (0.85 if k == "brows" else 0.75); q = y[p["F"]]; f = ((np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * v[p["F"]].mean(1)).sum(1) < 0) & (w[p["F"]].min(1) > 0.4)
        for c_ in ("F", "N", "uv", "uv2", "col"):                             # and all of them face outwards
            p[c_] = p[c_].copy(); p[c_][f] = p[c_][f][:, ::-1]
        w = w[p["F"]][..., None]; p["N"] = unit(w * v[p["F"]] + (1 - w) * p["N"]).astype(np.float32)


# what wool.base() lays over the kept person later on: the same words as WHO, as a change. She looked sad and at nothing: brows level and not alike, lids at rest, a mouth about to speak, eyes on something
LIFE = {"islander_woman": dict(lid=(0.5, 0.9), low=(0.7, 0.4), brow=((-2.1, -1.2), (0.0, 1.0), (1.0, 1.1)), knit=(-0.7, -0.5), mouth=((2.1, 1.2), (0.9, 0.5)), cheek=(1.1, 0.6), press=-0.3, gaze=(6.0, -1.5), skew=(0.3, -0.5, 0.3))}


def enliven(cid, P, B):
    """LIFE on a person whose bearing is already in the mesh: the head is taken back to where the heads were made, changed, and put where it was"""
    if cid not in LIFE:
        return
    S = WHO[cid]; h, k = B.H("head"), B.H("neck_01"); R1 = rot((1, 0, 0), S["neck"]); nod, yaw, tilt = S["head"]; R2 = rot((0, 0, 1), yaw) @ rot((0, 1, 0), tilt) @ rot((1, 0, 0), nod - 0.8 * S["neck"]); M = np.eye(4); T1, T2 = np.eye(4), np.eye(4); T1[:3, :3] = R1; T1[:3, 3] = k - R1 @ k; T2[:3, :3] = R2; T2[:3, 3] = h - R2 @ h; M = T1 @ T2; I = np.linalg.inv(M)
    for A in (I, M):
        for n in ("body", "eyes", "lashes", "brows", "beard", "hair"):
            if n in P and len(P[n]["x"]):
                P[n]["x"] = (P[n]["x"].astype(float) @ A[:3, :3].T + A[:3, 3]).astype(np.float32); P[n]["N"] = (P[n]["N"].astype(float) @ A[:3, :3].T).astype(np.float32)
        if A is I:
            express(cid, P, LIFE[cid], 6e-3)


def bearing(cid, P, B):
    S = WHO[cid]; n = len(B.bones); O = np.tile(np.eye(4), (n, 1, 1)); own = {}
    def turn(b, R):
        own.setdefault(b, np.eye(3)); own[b] = own[b] @ R
    turn("neck_01", rot((1, 0, 0), S["neck"])); nod, yaw, tilt = S["head"]
    turn("head", rot((0, 0, 1), yaw) @ rot((0, 1, 0), tilt) @ rot((1, 0, 0), nod - 0.8 * S["neck"]))
    for h, sd in (("l", 1), ("r", -1)):
        for k, f in enumerate(("index", "middle", "ring", "pinky")):
            for j in (1, 2, 3):
                b = f"{f}_0{j}_{h}"
                if b in B.bi:
                    a = unit(B.H(f"index_01_{h}") - B.H(f"pinky_01_{h}")); m, e = B.H(f"middle_01_{h}"), B.H(f"middle_02_{h}"); g = rot(a, 10) @ (e - m) + m; th = B.H(f"thumb_03_{h}") if f"thumb_03_{h}" in B.bi else B.H(f"thumb_02_{h}")
                    sgn = 1 if np.linalg.norm(g - th) < np.linalg.norm(rot(a, -10) @ (e - m) + m - th) else -1          # towards the thumb is closing
                    turn(b, rot(a, sgn * S["curl"] * (0.7 + 0.18 * k) * (1.0 if j < 3 else 0.6)))
    for i, b in enumerate(B.bones):                                       # parents come first
        p = B.parent[i]; T = np.eye(4)
        if b in own:
            h = B.H(b); T[:3, :3] = own[b]; T[:3, 3] = h - own[b] @ h
        O[i] = (O[p] if p >= 0 else np.eye(4)) @ T
    for h, mm in zip("lr", S["shoulder"]):                                # the whole arm goes up or down with its shoulder; the collar bone's own part half of it
        q = [f"upperarm_{h}"]; i = 0
        while i < len(q):
            q += [B.bones[c] for c in range(n) if B.parent[c] == B.bi[q[i]]]; i += 1
        for b in q + [f"clavicle_{h}"]:
            O[B.bi[b]][2, 3] += mm * 1e-3 * (0.5 if b.startswith("clavicle") else 1)
    for k, p in P.items():
        W = p["W"].astype(float); W = W / np.maximum(W.sum(1, keepdims=True), 1e-9); M = np.einsum("nb,bij->nij", W, O); x = p["x"].astype(float)
        p["x"] = (np.einsum("nij,nj->ni", M[:, :3, :3], x) + M[:, :3, 3]).astype(np.float32); p["N"] = unit(np.einsum("nqij,nqj->nqi", M[p["F"]][:, :, :3, :3], p["N"].astype(float))).astype(np.float32)
        for s in ("sit", "cower", "kneel_tend"):
            if s in p:
                p[s] = np.einsum("nij,nj->ni", M[:, :3, :3], p[s].astype(float)).astype(np.float32)

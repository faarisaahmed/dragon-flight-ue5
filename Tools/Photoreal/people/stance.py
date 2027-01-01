"""How they stand and walk: the game's own standing clips and the women's walk (Data/People/Anims, motion capture) with the weight brought over the feet.

  <C.PY> Tools/Photoreal/people/stance.py            -> Data/Photoreal/People/Anims/stance.npz (read by outfits/body.py over the game's clips) and the table before -> after
  bl.py --cpu Tools/Photoreal/people/stance_fbx.py   -> Data/Photoreal/People/Anims/A_<clip>.fbx

What was wrong: everybody stood with both knees bent 8-17 degrees, the waiting hunter with his hips 9 cm before his feet and his back leaning to the rear; the women walked leaning
back with locked elbows. What is done, in this order, on every frame:
  feet      stay where the clip has them. In a stand the unloaded one is turned out a little and set a few cm forward, the same in all frames, so nothing can slide
  pelvis    moves over the standing foot, that hip higher, and rises until that knee is nearly straight; the other knee gives
  legs      are solved again to the same feet (two bones, the knee in its old plane)
  spine     bends back against the hips, so that the shoulders tilt the other way, and is brought upright; chest and head turn a little, slowly, and the head stays level
  arms      hang from the new shoulders as they hung before, elbows a little bent and not alike (folded hands go with the chest)
Names, lengths, loops, the 53 bones, root motion, contacts and events are as before."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import body as BO  # noqa: E402

OUT = os.path.join(BO.ROOT, "Data", "Photoreal", "People", "Anims")
unit = lambda v: v / np.linalg.norm(v)

# side: the leg that carries; shift: pelvis towards it, cm; fore: middle of the weight before the middle of the feet, cm; hip, tilt: degrees that hip is higher, that shoulder lower; lean: trunk
# forward; yaw: (pelvis, chest, head) degrees to the left; sway: the slow turn of (chest, head) on top; free: the other foot (cm forward, degrees outward); elbow: (left, right) degrees more bend;
# tip: head to the side; arms "hang" or "chest"; knee: bend of the carrying leg, rest pose = 7.8
STAND = {
    "idle": dict(side="l", shift=3.6, fore=-1.0, hip=3.6, tilt=2.4, lean=1.5, yaw=(4, -2, -7), sway=(2.0, 4), free=(4, 9), elbow=(13, 18), tip=-2, knee=9.5),
    "idle_b": dict(side="r", shift=2.6, fore=-1.0, hip=3.2, tilt=2.2, lean=2.0, yaw=(-4, 1, 0), sway=(1.5, 0), free=(3, 10), elbow=(10, 5), tip=1, knee=9.5),
    "idle_c": dict(off=(6, 4), side="r", shift=4.0, fore=-1.0, hip=4.2, tilt=2.8, lean=0.5, yaw=(-5, 3, 6), sway=(2.0, 5), free=(5, 12), elbow=(19, 11), tip=2, knee=9.0),
    "idle_wait": dict(side="l", shift=3.8, fore=-0.5, hip=3.6, tilt=2.4, lean=2.5, yaw=(4, -1, 0), sway=(1.5, 0), free=(5, 11), elbow=(0, 0), tip=-1, arms="chest", knee=9.5),
    "idle_f": dict(side="l", shift=3.6, fore=-1.0, hip=4.4, tilt=2.8, lean=1.0, yaw=(4, -3, -5), sway=(2.0, 4), free=(4, 8), elbow=(11, 13), off=(3, 6), tip=-3, knee=9.0),
}
WALK = {k: dict(lean=1.5, roll=1.7, yaw=1.35, lift=0.8, chest=1.0, elbow=(12, 10), flex=0.42, head=2.0) for k in ("walk_f",)}


def rot(v, a):
    a = np.radians(a); v = unit(np.asarray(v, float)); K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def between(a, b):
    a, b = unit(a), unit(b); c = np.cross(a, b); s = np.linalg.norm(c); return np.eye(3) if s < 1e-9 else rot(c / s, np.degrees(np.arctan2(s, a @ b)))


class Man:
    """One moment: bone matrices in root space; turning a bone takes its children along."""
    def __init__(s, B, M):
        s.B, s.M, s.bi = B, M.copy(), B.bi
        if not hasattr(B, "kids"):
            B.kids = {i: [j for j in range(len(B.bones)) if i in s.line(j)] for i in range(len(B.bones))}

    def line(s, j):
        r = []
        while j >= 0:
            r.append(j); j = s.B.parent[j]
        return r

    def P(s, b):
        return s.M[s.bi[b]][:3, 3].copy()

    def D(s, b):
        i = s.bi[b]; return s.M[i][:3, :3] @ np.linalg.inv(s.B.rest[i][:3, :3])

    def turn(s, b, R):
        c = s.P(b); k = s.B.kids[s.bi[b]]; A = np.eye(4); A[:3, :3] = R; A[:3, 3] = c - R @ c; s.M[k] = A @ s.M[k]

    def move(s, d):
        s.M[s.B.kids[s.bi["pelvis"]], :3, 3] += d

    def knee(s, q):
        a, k, e = s.P("thigh_" + q), s.P("calf_" + q), s.P("foot_" + q); return 180 - np.degrees(np.arccos(np.clip(unit(a - k) @ unit(e - k), -1, 1)))

    def leg(s, q, foot, side=None):
        """thigh and calf to the ankle matrix `foot`; the knee points to `side` (a direction) or where it pointed"""
        a, k, e = s.P("thigh_" + q), s.P("calf_" + q), s.P("foot_" + q); l1, l2 = np.linalg.norm(k - a), np.linalg.norm(e - k); t = foot[:3, 3]; d = t - a; D = min(np.linalg.norm(d), (l1 + l2) * 0.9985); u = unit(d)
        x = (l1 ** 2 - l2 ** 2 + D * D) / (2 * D); h = np.sqrt(max(l1 ** 2 - x * x, 0)); w = (k - a) if side is None else side; w = w - u * (w @ u); w = unit(w); k2 = a + u * x + w * h
        s.turn("thigh_" + q, between(k - a, k2 - a)); k = s.P("calf_" + q); s.turn("calf_" + q, between(s.P("foot_" + q) - k, a + u * D - k)); s.turn("foot_" + q, foot[:3, :3] @ np.linalg.inv(s.M[s.bi["foot_" + q]][:3, :3]))
        return np.linalg.norm(s.P("foot_" + q) - t)

    def weight(s):
        return sum(w * s.P(b) for b, w in (("head", .08), ("spine_03", .25), ("spine_01", .15), ("pelvis", .14), ("upperarm_l", .03), ("upperarm_r", .03), ("lowerarm_l", .025), ("lowerarm_r", .025), ("calf_l", .06), ("calf_r", .06), ("thigh_l", .075), ("thigh_r", .075)))

    def mid(s, q):
        return 0.5 * (s.P("foot_" + q) + s.P("ball_" + q))


class Ref(BO.Body):
    """the skeleton the clips are made on (its own lengths: a clip's bone moves are used as they are)"""
    def __init__(s):
        super().__init__("tiund_watch"); c = BO.raw(); k = np.linalg.norm(c["ref_pelvis"]) / np.linalg.norm(s.loc[s.bi["pelvis"]][:3, 3]); s.k = k
        for i in range(len(s.loc)):
            s.loc[i][:3, 3] *= k                                                     # only the turns are kept in the end, so the size does not matter
        s.rest = s.world(s.loc); s.restinv = np.linalg.inv(s.rest); s.head = s.rest[:, :3, 3]


def frames(B, A, names):
    out = []
    for f in range(len(A)):
        loc = B.loc.copy()
        for j, n in enumerate(names):
            i = B.bi[n]; loc[i, :3, :3] = A[f, j, :3, :3] / np.linalg.norm(A[f, j, :3, :3], axis=0)
            if n in ("pelvis", "Root"):
                loc[i, :3, 3] = A[f, j, :3, 3]
        out.append(loc)
    return np.array(out)


def smooth(v, s):
    from scipy.ndimage import gaussian_filter1d; return gaussian_filter1d(v, s, axis=0, mode="wrap")


def bend(m, s, deg):
    """the elbow: the hand comes forward and a little inward, seen from the chest"""
    sx = 1 if s == "l" else -1; r = unit(m.P("hand_" + s) - m.P("lowerarm_" + s)); d = m.D("spine_03") @ np.array([-0.3 * sx, -1, 0]); d -= r * (d @ r); m.turn("lowerarm_" + s, rot(np.cross(r, d), deg))


def thumb(m, s):
    """degrees the thumb's side of the hanging hand points outward from straight ahead (from the chest)"""
    sx = 1 if s == "l" else -1; v = m.D("spine_03").T @ (m.P("index_01_" + s) - m.P("pinky_01_" + s)); return np.degrees(np.arctan2(sx * v[0], -v[1]))


def palm(m, s, deg):
    """turn the hand inward about the forearm, half of it in the forearm"""
    sx = 1 if s == "l" else -1; ax = unit(m.P("hand_" + s) - m.P("lowerarm_" + s)); R = rot(ax, sx * deg * 0.5); m.turn("lowerarm_" + s, R); m.turn("hand_" + s, R)


def stand(B, L, p):
    n = len(L); q = p["side"]; o = "r" if q == "l" else "l"; sx = 1 if q == "l" else -1; t = np.arange(n) / n * 2 * np.pi
    ms = [Man(B, B.world(l)) for l in L]; old = [Man(B, m.M) for m in ms]
    tw = {s: float(np.clip(np.mean([thumb(m, s) for m in old]) + 20, -160, 100)) for s in "lr"}     # a hanging hand: thumb ahead and 20 degrees inward
    foot = {s: np.array([m.M[B.bi["foot_" + s]] for m in old]) for s in "lr"}; cw, sw = np.cos(0.6), np.sin(0.6)
    fw, ot = p["free"]; fo = foot[o].copy(); piv = old[0].P("ball_" + o); R = rot((0, 0, 1), -sx * ot)
    for f in range(n):
        fo[f][:3, :3] = R @ fo[f][:3, :3]; fo[f][:3, 3] = R @ (fo[f][:3, 3] - piv) + piv + [0, -fw / 100, 0]
    foot[o] = fo; z = np.zeros(n); lean = np.zeros(n); roll0 = np.array([np.degrees(np.arcsin(m.D("pelvis")[2, 0])) for m in old]); roll0m = roll0.mean()
    slow = np.stack([np.sin(t + 0.7) + 0.35 * np.sin(2 * t + 2.1), np.sin(t + 1.9) + 0.45 * np.sin(2 * t)], 1); drift = np.zeros((n, 2))
    for turn in range(4):                                                            # the height and the place over the feet are found in a few rounds
        for f in range(n):
            m = ms[f]; m.M[:] = old[f].M
            r = sx * p["hip"] + 0.45 * (roll0[f] - roll0m) - roll0[f]                 # half of the sway the clip had stays
            m.turn("pelvis", rot((0, 0, 1), p["yaw"][0]) @ rot((0, 1, 0), -r)); m.move([sx * p["shift"] / 100 * (1 - 0.0), 0, 0] + np.r_[drift[f], z[f]])
            tl = -sx * p["tilt"]; rl = np.degrees(np.arcsin(np.clip(m.D("spine_03")[2, 0], -1, 1))); sp = m.P("neck_01") - m.P("pelvis"); ln = np.degrees(np.arctan2(-sp[1], sp[2])); keep = old[f].P("neck_01") - old[f].P("pelvis"); own = np.degrees(np.arctan2(-keep[1], keep[2])) - OWN["lean"]
            dr, dl = tl - rl, p["lean"] + own * 0.6 - ln; yw = p["yaw"][1] + p["sway"][0] * slow[f, 0]; cy = np.degrees(np.arctan2(m.D("spine_03")[1, 0], m.D("spine_03")[0, 0])); c0 = np.degrees(np.arctan2(old[f].D("spine_03")[1, 0], old[f].D("spine_03")[0, 0])); dy = c0 * 0.6 + yw - cy
            for b, w in (("spine_01", .3), ("spine_02", .4), ("spine_03", .3)):
                m.turn(b, rot((0, 0, 1), dy * w) @ rot((0, 1, 0), -dr * w) @ rot((1, 0, 0), dl * w * 1.25))
            hd = rot((0, 0, 1), p["yaw"][2] + p["sway"][1] * slow[f, 1]) @ rot(old[f].D("head")[:, 1], p["tip"]) @ old[f].D("head"); d = hd @ m.D("head").T
            from scipy.spatial.transform import Rotation as Ro
            m.turn("neck_01", Ro.from_rotvec(Ro.from_matrix(d).as_rotvec() * 0.45).as_matrix()); m.turn("head", hd @ m.D("head").T)
            if p.get("arms", "hang") == "hang":
                for s, e in zip("lr", p["elbow"]):
                    u = old[f].D("upperarm_" + s); yc = rot((0, 0, 1), 0.7 * (dy)); m.turn("upperarm_" + s, rot((0, 1, 0), (-1 if s == "l" else 1) * p.get("off", (3, 3))[s == "r"]) @ yc @ u @ m.D("upperarm_" + s).T); bend(m, s, e); palm(m, s, tw[s])
            a = m.P("thigh_" + q); t_ = foot[q][f][:3, 3]; l1, l2 = np.linalg.norm(m.P("calf_" + q) - a), np.linalg.norm(m.P("foot_" + q) - m.P("calf_" + q)); g = np.radians(180 - p["knee"]); D = np.sqrt(l1 ** 2 + l2 ** 2 - 2 * l1 * l2 * np.cos(g))
            hz = np.hypot(*(a - t_)[:2]); z[f] += t_[2] + np.sqrt(max(D * D - hz * hz, 1e-6)) - a[2]
        mt = np.array([m.weight()[:2] for m in ms]); md = np.array([0.5 * (foot[q][f][:3, 3] + fo[f][:3, 3])[:2] + 0.5 * (old[f].mid(q) - old[f].P("foot_" + q))[:2] for f in range(n)]); ow = np.array([(old[f].weight() - 0.5 * (old[f].mid("l") + old[f].mid("r")))[:2] for f in range(n)])
        e = mt - md; want = np.stack([sx * p["shift"] / 100 * 0.9 + 0.5 * (ow[:, 0] - ow[:, 0].mean()), -p["fore"] / 100 + 0.6 * (ow[:, 1] - ow[:, 1].mean())], 1); drift += want - e
        z[:] = smooth(z, 4) if turn < 3 else z
    bad = 0
    for f in range(n):
        m = ms[f]
        for s in "lr":
            w = old[f].P("calf_" + s) - 0.5 * (old[f].P("thigh_" + s) + old[f].P("foot_" + s)); w = unit([w[0] * 0.3, w[1], 0]) if np.hypot(*w[:2]) > 1e-3 else np.array([0, -1.0, 0])
            bad = max(bad, m.leg(s, foot[s][f], rot((0, 0, 1), (-sx * ot * 0.8 if s == o else 0) + 0.5 * p["yaw"][0]) @ w))
    return ms, bad


def walk(B, L, p):
    n = len(L); ms = [Man(B, B.world(l)) for l in L]; old = [Man(B, m.M) for m in ms]; bad = 0; ang = lambda m, b, i, j: np.degrees(np.arctan2(m.D(b)[i, j], m.D(b)[0, 0]))
    pr = np.array([[ang(m, "pelvis", 2, 0), ang(m, "pelvis", 1, 0)] for m in old]); pm = pr.mean(0); cy = np.array([ang(m, "spine_03", 1, 0) for m in old]); cr = np.array([ang(m, "spine_03", 2, 0) for m in old])
    hy = np.array([ang(m, "head", 1, 0) for m in old]); sw = {s: np.array([(m.P("hand_" + s) - m.P("pelvis"))[1] * -100 for m in old]) for s in "lr"}
    tw = {s: float(np.clip(np.mean([thumb(m, s) for m in old]) + 20, -160, 100)) for s in "lr"}     # a hanging hand: thumb ahead and 20 degrees inward
    up = np.zeros(n)                                                                 # as much higher as the longer leg allows, without a jerk
    for f in range(n):
        m = Man(B, old[f].M); dr, dy = (pr[f] - pm) * [p["roll"] - 1, p["yaw"] - 1] - [pm[0], 0]; m.turn("pelvis", rot((0, 0, 1), dy) @ rot((0, 1, 0), -dr)); r = []
        for s in "lr":
            a, t_ = m.P("thigh_" + s), old[f].P("foot_" + s); D = 0.9965 * (np.linalg.norm(m.P("calf_" + s) - a) + np.linalg.norm(m.P("foot_" + s) - m.P("calf_" + s))); r.append(t_[2] + np.sqrt(D * D - (np.hypot(*(a - t_)[:2])) ** 2) - a[2])
        up[f] = min(min(r), p["lift"] / 100)
    from scipy.ndimage import minimum_filter1d
    up[:-1] = smooth(minimum_filter1d(up[:-1], 5, mode="wrap"), 1.5); up[-1] = up[0]
    for f in range(n):
        m, k = ms[f], old[f]; m.move([0, 0, up[f]]); dr, dy = (pr[f] - pm) * [p["roll"] - 1, p["yaw"] - 1] - [pm[0], 0]
        m.turn("pelvis", rot((0, 0, 1), dy) @ rot((0, 1, 0), -dr)); rl, yn = ang(m, "spine_03", 2, 0), ang(m, "spine_03", 1, 0); sp = m.P("neck_01") - m.P("pelvis"); ln = np.degrees(np.arctan2(-sp[1], sp[2])); k0 = k.P("neck_01") - k.P("pelvis"); own = np.degrees(np.arctan2(-k0[1], k0[2])) - OWN["lean"]
        tr, ty = (cr[f] - cr.mean()) * 0.8 - 0.35 * (pr[f, 0] - pm[0]), (cy[f] - cy.mean()) * p["chest"] + cy.mean() * 0.25; dr, dy, dl = tr - rl, ty - yn, p["lean"] + own - ln
        for b, w in (("spine_01", .3), ("spine_02", .4), ("spine_03", .3)):
            m.turn(b, rot((0, 0, 1), dy * w) @ rot((0, 1, 0), -dr * w) @ rot((1, 0, 0), dl * w * 1.25))
        from scipy.spatial.transform import Rotation as Ro
        hd = rot((0, 0, 1), p["head"] * np.sin(2 * np.pi * f / (n - 1) + 1) - hy.mean() * 0.6 + 0.2 * (ty - cy[f])) @ rot((1, 0, 0), 2.0) @ k.D("head"); d = hd @ m.D("head").T; m.turn("neck_01", Ro.from_rotvec(Ro.from_matrix(d).as_rotvec() * 0.45).as_matrix()); m.turn("head", hd @ m.D("head").T)
        for s, e in zip("lr", p["elbow"]):
            g = (f - 2) % (n - 1); v = sw[s][g] - sw[s].mean(); m.turn("upperarm_" + s, rot((0, 0, 1), 0.5 * (ty - cy[f])) @ rot((1, 0, 0), 2.5) @ k.D("upperarm_" + s) @ m.D("upperarm_" + s).T); bend(m, s, e + p["flex"] * v); palm(m, s, tw[s])
        for s in "lr":
            w = k.P("calf_" + s) - 0.5 * (k.P("thigh_" + s) + k.P("foot_" + s)); bad = max(bad, m.leg(s, k.M[B.bi["foot_" + s]], w if np.linalg.norm(w) > 0.01 else None))
    return ms, bad


def mirror(B, ms, A, names):
    S = np.diag([-1.0, 1, 1]); A = A.copy(); sw = lambda b: b[:-1] + {"l": "r", "r": "l"}[b[-1]] if b.endswith(("_l", "_r")) else b
    for f, m in enumerate(ms):
        W = {n: S @ m.D(sw(n)) @ S @ B.rest[B.bi[n]][:3, :3] for n in names}
        for j, n in enumerate(names):
            q = B.parent[B.bi[n]]; A[f, j, :3, :3] = np.linalg.inv(W[B.bones[q]]) @ W[n] if q >= 0 else W[n]
            if n == "pelvis":
                r = np.linalg.inv(m.M[q]); A[f, j, :3, 3] = (r @ np.r_[S @ m.P(n), 1])[:3]
    return A


OWN = {}


def facts(B, ms):
    r = []
    for m in ms:
        sp = m.P("neck_01") - m.P("pelvis"); md = 0.5 * (m.mid("l") + m.mid("r")); w = m.weight() - md; e = [180 - np.degrees(np.arccos(np.clip(unit(m.P("upperarm_" + s) - m.P("lowerarm_" + s)) @ unit(m.P("hand_" + s) - m.P("lowerarm_" + s)), -1, 1))) for s in "lr"]
        r.append([m.knee("l"), m.knee("r"), -w[1] * 100, w[0] * 100, np.degrees(np.arctan2(-sp[1], sp[2])), np.degrees(np.arcsin(m.D("pelvis")[2, 0])), np.degrees(np.arcsin(m.D("spine_03")[2, 0])), *e, np.degrees(np.arctan2(m.D("spine_03")[1, 0], m.D("spine_03")[0, 0])), np.degrees(np.arctan2(m.D("head")[1, 0], m.D("head")[0, 0]))])
    return np.array(r)


def main():
    c = BO.raw(); names = [str(b) for b in c["bones"]]; B = Ref(); d = dict(bones=c["bones"])
    print("              kneeL kneeR  fore  side  lean   hip shldr elbwL elbwR chest  head   (mean over the clip; degrees and cm)")
    for k, p in {**STAND, **WALK}.items():
        if k not in c:
            print("no", k); continue
        L = frames(B, c[k], names); ms0 = [Man(B, B.world(l)) for l in L]; a = facts(B, ms0); OWN["lean"] = a[:, 4].mean(); ms, bad = (stand if k in STAND else walk)(B, L, p); b = facts(B, ms); A = c[k].astype(float).copy()
        for f, m in enumerate(ms):
            for j, n in enumerate(names):
                i = B.bi[n]; q = B.parent[i]; l = np.linalg.inv(m.M[q]) @ m.M[i] if q >= 0 else m.M[i]; A[f, j, :3, :3] = l[:3, :3]
                if n == "pelvis":
                    A[f, j, :3, 3] = l[:3, 3]
        TH = [tuple(round(float(np.mean([thumb(m, s) for m in q]))) for s in "lr") for q in (ms0, ms)]
        seam = np.abs(A[0, :, :3, :3] - A[-1, :, :3, :3]).max(), np.abs(np.diff(A[:, :, :3, :3], axis=0)).max(), np.abs(np.diff(c[k][:, :, :3, :3], axis=0)).max()
        mv = max(np.ptp([m.M[B.bi[f"{b_}_{s}"]][:3, 3] - o.M[B.bi[f"{b_}_{s}"]][:3, 3] for m, o in zip(ms, ms0)], axis=0).max() for b_ in ("foot", "ball") for s in "lr")
        print(f"{k:13s}", " ".join(f"{v:5.1f}" for v in a.mean(0)), "\n           -> ", " ".join(f"{v:5.1f}" for v in b.mean(0)), f"| thumbs {TH} | feet moved against the clip {mv*1000:.1f} mm, missed {bad*1000:.1f} mm, first to last frame {seam[0]:.3f}, biggest step {seam[1]:.3f} (was {seam[2]:.3f})"); d[k] = A.astype("f4")
        if k == "walk_f":                                                            # the other foot first: its mirror image, as in the game
            d["walk_f_m"] = mirror(B, ms, A, names).astype("f4")
    os.makedirs(OUT, exist_ok=True); np.savez_compressed(os.path.join(OUT, "stance.npz"), **d)


if __name__ == "__main__":
    main()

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
# back: degrees each upper arm hangs behind the trunk's line; curl: how far the fingers of (left, right) hand close, 1 = a hand that hangs loose, None = as the clip has them; loose: (side, elbow) the
# arm of a clip with set hands that hangs all the same
# tip: head to the side; arms "hang" or "chest"; knee: bend of the carrying leg, rest pose = 7.8
STAND = {
    "idle": dict(side="l", shift=3.0, fore=-1.0, hip=2.2, tilt=1.8, lean=1.5, yaw=(4, -2, -14), sway=(2.5, 9), free=(5, 12), elbow=(22, 30), tip=-2, knee=6.0, back=(4, 7), curl=(1.0, 0.75)),
    "idle_b": dict(side="r", shift=2.4, fore=-1.0, hip=2.0, tilt=1.8, lean=2.0, yaw=(-4, 1, 10), sway=(2.0, 7), free=(4, 13), elbow=(19, 12), tip=1, knee=6.0, back=(6, 3), curl=(0.8, 1.05)),
    "idle_c": dict(off=(5, 3), side="r", shift=3.0, fore=-1.0, hip=1.7, tilt=2.2, lean=0.5, yaw=(-5, 3, 16), sway=(2.5, 9), free=(6, 15), elbow=(22, 32), tip=2, knee=6.0, back=(7, 4), curl=(0.8, 1.1)),
    "idle_wait": dict(side="l", shift=3.2, fore=-0.5, hip=2.2, tilt=1.8, lean=2.5, yaw=(4, -1, -3), sway=(1.5, 4), free=(6, 14), elbow=(0, 0), tip=-1, arms="chest", knee=6.0, loose=("l", 24), curl=(1.0, None)),
    # a man warming his hands at a fire before him: legs and back of idle_b (src), elbows at the ribs, forearms raised, palms open to the flames, head bent to them. fire: per arm (upper arm forward, outward; forearm
    # up, inward; hand up from level, palm turned down from facing ahead; finger bend) in degrees. The game has no such clip: a new name beside the others
    "warm_hands": dict(src="idle_b", side="r", shift=3.6, fore=-0.5, hip=2.8, tilt=2.4, lean=5.0, yaw=(-5, 2, 3), sway=(2.0, 3), free=(8, 18), elbow=(0, 0), tip=2, nod=18, arms="fire", knee=6.0, fire=dict(l=(10, 8, 16, 7, 40, 34, 0.75), r=(5, 10, 7, 12, 30, 44, 0.95))),
    "idle_f": dict(side="l", shift=3.0, fore=-1.0, hip=2.2, tilt=2.0, lean=1.0, yaw=(4, -3, -11), sway=(2.5, 7), free=(5, 11), elbow=(16, 21), off=(2, 4), tip=-3, knee=6.0, back=(3, 5), curl=(0.8, 1.0)),
}
WALK = {k: dict(lean=1.5, roll=1.7, yaw=1.5, lift=0.8, chest=1.4, counter=0.5, elbow=(12, 10), flex=0.10, swing=1.0, close=4.5, girdle=0.14, head=3.0, look=5.0, nod=-1.5, curl=(0.75, 0.65)) for k in ("walk_f",)}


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


def warm(m, s, q, sl):
    """one arm held to a fire; q as in STAND["warm_hands"], sl: two slow waves in -1..1. The trunk's heading is ahead; the palm is where the fingers close to"""
    sx = 1 if s == "l" else -1; d = m.D("spine_03") @ np.array([0, -1.0, 0]); C = rot((0, 0, 1), np.degrees(np.arctan2(d[0], -d[1]))); r = np.radians; uf, uo, fu, fi, hu, pd, cu = q; uf, fu, hu = uf + 1.5 * sl[0], fu + 3 * sl[1], hu + 5 * sl[0]
    a = C @ np.array([sx * np.sin(r(uo)), -np.sin(r(uf)), -np.cos(r(uf))]); f = C @ rot((0, 0, 1), -sx * fi) @ np.array([0, -np.cos(r(fu)), np.sin(r(fu))]); h = C @ rot((0, 0, 1), -sx * fi * 0.3) @ np.array([0, -np.cos(r(hu)), np.sin(r(hu))])
    m.turn("upperarm_" + s, between(m.P("lowerarm_" + s) - m.P("upperarm_" + s), a)); m.turn("lowerarm_" + s, between(m.P("hand_" + s) - m.P("lowerarm_" + s), f))
    J = lambda b: m.B.rest[m.B.bi[b]][:3, 3]; ax0 = sum(np.cross(unit(J(f"{x}_02_{s}") - J(f"{x}_01_{s}")), unit(J(f"{x}_03_{s}") - J(f"{x}_02_{s}"))) for x in CURL); sg = np.sign((J("pinky_01_" + s) - J("index_01_" + s)) @ ax0) or 1.0
    def frame():
        u = unit(m.P("middle_01_" + s) - m.P("hand_" + s)); k = sg * (m.P("pinky_01_" + s) - m.P("index_01_" + s)); k = unit(k - u * (k @ u)); return np.stack([u, np.cross(k, u)], 1)          # along the hand, out of the palm
    n = C @ np.array([0, -np.cos(r(pd)), -np.sin(r(pd))]); n = unit(n - h * (n @ h)); g = frame(); R = np.c_[h, n, np.cross(h, n)] @ np.c_[g, np.cross(g[:, 0], g[:, 1])].T
    x = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]); tw = 2 * np.degrees(np.arctan2(x @ f, 1 + np.trace(R)))          # the part of the turn that is about the forearm: two thirds of it are made there, as a real forearm does
    m.turn("lowerarm_" + s, rot(f, 0.65 * tw)); g = frame(); m.turn("hand_" + s, np.c_[h, n, np.cross(h, n)] @ np.c_[g, np.cross(g[:, 0], g[:, 1])].T); fingers(m, s, cu * (1 + 0.15 * sl[1]), 0.0)


# a hanging hand: bend at the three joints of each finger, degrees; the little finger closes most
CURL = {"index": (20, 26, 14), "middle": (27, 32, 18), "ring": (33, 36, 20), "pinky": (37, 36, 20)}


# no two fingers of a hand at rest bend alike: how much more or less than CURL (index to little finger), and degrees by which they part. By clip, (left, right)
REST = {"idle": ((0.55, 0.85, 1.10, 1.25), (1.15, 1.00, 0.80, 0.60)), "idle_b": ((0.70, 1.15, 1.10, 0.75), (0.45, 0.85, 1.10, 1.25)), "idle_c": ((1.10, 0.90, 0.75, 0.90), (0.50, 0.95, 1.20, 1.15)), "idle_wait": ((0.50, 0.90, 1.10, 1.30), (1, 1, 1, 1)),
        "idle_f": ((0.60, 0.95, 1.10, 1.05), (0.50, 0.80, 1.05, 1.30)), "warm_hands": ((0.25, 0.70, 1.10, 1.45), (0.60, 0.45, 0.95, 1.50)), "walk_f": ((0.70, 0.95, 1.10, 1.15), (0.60, 0.90, 1.15, 1.25)), "sit": ((0.55, 0.95, 1.20, 1.10), (1, 1, 1, 1))}
PART = {"index": -5.0, "middle": -1.0, "ring": 1.5, "pinky": 6.0}
NOW = [None]                                                                      # the clip that is being made
SIT = dict(side="l", k=0.95)                                                      # "sit" keeps every other bone of the game's clip: only the fingers of the hand that hangs over the knee let go


def fingers(m, s, k, wrist=0.35):
    """wrist and fingers let go: the hand falls a third of the way to the plumb line, the fingers close from the first to the little one"""
    if k is None:
        return
    d = unit(m.P("middle_01_" + s) - m.P("hand_" + s)); g = between(d, unit(d * (1 - wrist) + np.array([0, 0, -1.0]) * wrist)); m.turn("hand_" + s, g)
    R = m.B.rest; J = lambda b: R[m.B.bi[b]][:3, 3]; ax0 = sum(np.cross(unit(J(f"{f}_02_{s}") - J(f"{f}_01_{s}")), unit(J(f"{f}_03_{s}") - J(f"{f}_02_{s}"))) for f in CURL); kn = J("pinky_01_" + s) - J("index_01_" + s); sg = np.sign(kn @ ax0) or 1.0          # which way round the knuckles a finger closes, read off the rest pose
    own = REST.get(NOW[0], ((1, 1, 1, 1),) * 2)[s == "r"]; side = 1 if s == "l" else -1
    for (f, a), w_ in zip(CURL.items(), own):
        a = (a[0] * w_, a[1] * (0.35 + 0.65 * w_) + (4 if w_ > 1 else 0), a[2] * (0.5 + 0.5 * w_))
        for j in (1, 2, 3):
            b = f"{f}_0{j}_{s}"; up = unit(m.P("middle_01_" + s) - m.P("hand_" + s)) if j == 1 else unit(m.P(b) - m.P(f"{f}_0{j - 1}_{s}")); ax = sg * (m.P("pinky_01_" + s) - m.P("index_01_" + s)); ax = unit(ax - up * (ax @ up))
            if j < 3:
                v = unit(m.P(f"{f}_0{j + 1}_{s}") - m.P(b)); v = unit(v - ax * (v @ ax)); m.turn(b, rot(ax, a[j - 1] * k - np.degrees(np.arctan2(np.cross(up, v) @ ax, up @ v)))); m.turn(b, rot(np.cross(ax, up), -side * PART[f] * (j == 1) * (NOW[0] in REST)))
            else:                                                                    # no bone after the last one: as far on as the joint before it, from the rest pose
                q = m.B.bi[f"{f}_02_{s}"]; i = m.B.bi[b]; m.turn(b, m.M[q][:3, :3] @ np.linalg.inv(R[q][:3, :3]) @ R[i][:3, :3] @ np.linalg.inv(m.M[i][:3, :3])); m.turn(b, rot(ax, a[2] * k * 0.6))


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
    if 'loose' in p:
        have0 = float(np.mean([180 - np.degrees(np.arccos(np.clip(unit(m.P('upperarm_' + p['loose'][0]) - m.P('lowerarm_' + p['loose'][0])) @ unit(m.P('hand_' + p['loose'][0]) - m.P('lowerarm_' + p['loose'][0])), -1, 1))) for m in old]))
    for turn in range(4):                                                            # the height and the place over the feet are found in a few rounds
        for f in range(n):
            m = ms[f]; m.M[:] = old[f].M
            r = sx * p["hip"] + 0.45 * (roll0[f] - roll0m) - roll0[f]                 # half of the sway the clip had stays
            m.turn("pelvis", rot((0, 0, 1), p["yaw"][0]) @ rot((0, 1, 0), -r)); m.move([sx * p["shift"] / 100 * (1 - 0.0), 0, 0] + np.r_[drift[f], z[f]])
            tl = -sx * p["tilt"]; rl = np.degrees(np.arcsin(np.clip(m.D("spine_03")[2, 0], -1, 1))); sp = m.P("neck_01") - m.P("pelvis"); ln = np.degrees(np.arctan2(-sp[1], sp[2])); keep = old[f].P("neck_01") - old[f].P("pelvis"); own = np.degrees(np.arctan2(-keep[1], keep[2])) - OWN["lean"]
            dr, dl = tl - rl, p["lean"] + own * 0.6 - ln; yw = p["yaw"][1] + p["sway"][0] * slow[f, 0]; cy = np.degrees(np.arctan2(m.D("spine_03")[1, 0], m.D("spine_03")[0, 0])); c0 = np.degrees(np.arctan2(old[f].D("spine_03")[1, 0], old[f].D("spine_03")[0, 0])); dy = c0 * 0.6 + yw - cy
            for b, w in (("spine_01", .3), ("spine_02", .4), ("spine_03", .3)):
                m.turn(b, rot((0, 0, 1), dy * w) @ rot((0, 1, 0), -dr * w) @ rot((1, 0, 0), dl * w * 1.25))
            hd = rot((0, 0, 1), p["yaw"][2] + p["sway"][1] * slow[f, 1]) @ rot(old[f].D("head")[:, 1], p["tip"]) @ old[f].D("head"); hd = rot(np.cross(hd @ [0, -1.0, 0], [0, 0, 1.0]), -p.get("nod", 0) * (1 + 0.12 * slow[f, 0])) @ hd; d = hd @ m.D("head").T
            from scipy.spatial.transform import Rotation as Ro
            m.turn("neck_01", Ro.from_rotvec(Ro.from_matrix(d).as_rotvec() * 0.45).as_matrix()); m.turn("head", hd @ m.D("head").T)
            if p.get("arms", "hang") == "hang":
                for s, e in zip("lr", p["elbow"]):
                    u = old[f].D("upperarm_" + s); yc = rot((1, 0, 0), p.get('back', (0, 0))[s == 'r'] * (1 + 0.15 * slow[f, 0])) @ rot((0, 0, 1), 0.7 * (dy)); m.turn("upperarm_" + s, rot((0, 1, 0), (-1 if s == "l" else 1) * p.get("off", (3, 3))[s == "r"]) @ yc @ u @ m.D("upperarm_" + s).T); bend(m, s, e + 1.5 * slow[f, 1]); palm(m, s, tw[s]); fingers(m, s, p['curl'][s == 'r'] * (1 + 0.06 * slow[f, 0]))
            elif p["arms"] == "fire":
                for s in "lr":
                    warm(m, s, p["fire"][s], slow[f] / 1.45 if s == "l" else slow[(f + n // 3) % n] / 1.45)
            elif 'loose' in p:
                s, e = p['loose']; sx_ = 1 if s == 'l' else -1; u = unit(m.P('lowerarm_' + s) - m.P('upperarm_' + s)); m.turn('upperarm_' + s, between(u, unit(u * 0.25 + 0.75 * unit(np.array([0.17 * sx_, 0.06, -1.0])))))
                u, v = unit(m.P('lowerarm_' + s) - m.P('upperarm_' + s)), unit(m.P('hand_' + s) - m.P('lowerarm_' + s)); have = np.degrees(np.arccos(np.clip(u @ v, -1, 1))); c_ = np.cross(u, v); m.turn('lowerarm_' + s, rot(c_, e + 0.25 * (have - have0) - have)); palm(m, s, float(np.clip(thumb(m, s) + 45, -160, 100))); fingers(m, s, p['curl'][s == 'r'])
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
    from scipy.spatial.transform import Rotation as Ro
    AR = {s: Ro.from_matrix(np.array([m.D("upperarm_" + s) for m in old])) for s in "lr"}; AR = {s: (q.mean() * Ro.from_rotvec((q.mean().inv() * q).as_rotvec() * p.get("swing", 1))).as_matrix() for s, q in AR.items()}          # arms swing less wide than they did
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
        tr, ty = (cr[f] - cr.mean()) * 0.8 - p.get("counter", 0.35) * (pr[f, 0] - pm[0]), (cy[f] - cy.mean()) * p["chest"] + cy.mean() * 0.25; dr, dy, dl = tr - rl, ty - yn, p["lean"] + own - ln
        for b, w in (("spine_01", .3), ("spine_02", .4), ("spine_03", .3)):
            m.turn(b, rot((0, 0, 1), dy * w) @ rot((0, 1, 0), -dr * w) @ rot((1, 0, 0), dl * w * 1.25))
        from scipy.spatial.transform import Rotation as Ro
        hd = rot((0, 0, 1), p["head"] * np.sin(2 * np.pi * f / (n - 1) + 1) + p.get("look", 0) - hy.mean() * 0.6 + 0.2 * (ty - cy[f])) @ rot((1, 0, 0), p.get("nod", 2.0)) @ k.D("head"); d = hd @ m.D("head").T; m.turn("neck_01", Ro.from_rotvec(Ro.from_matrix(d).as_rotvec() * 0.45).as_matrix()); m.turn("head", hd @ m.D("head").T)
        for s, e in zip("lr", p["elbow"]):
            g = (f - 2) % (n - 1); v = sw[s][g] - sw[s].mean(); sx = 1 if s == "l" else -1; m.turn("clavicle_" + s, rot((0, 0, 1), -sx * p.get("girdle", 0) * v) @ rot((0, 1, 0), sx * 1.5)); m.turn("upperarm_" + s, rot((0, 1, 0), sx * p.get("close", 0)) @ rot((0, 0, 1), 0.5 * (ty - cy[f])) @ rot((1, 0, 0), 2.5) @ AR[s][f] @ m.D("upperarm_" + s).T); bend(m, s, e + p["flex"] * v); palm(m, s, tw[s]); fingers(m, s, p['curl'][s == 'r'], 0.15)
        for s in "lr":
            w = k.P("calf_" + s) - 0.5 * (k.P("thigh_" + s) + k.P("foot_" + s)); bad = max(bad, m.leg(s, k.M[B.bi["foot_" + s]], w if np.linalg.norm(w) > 0.01 else None))
    return ms, bad


def seated(B, L, p):
    ms = [Man(B, B.world(l)) for l in L]
    for m in ms:
        fingers(m, p["side"], p["k"], 0.0)
    return ms, 0.0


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
    for k, p in {**STAND, **WALK, "sit": SIT}.items():
        src = p.get("src", k); NOW[0] = k
        if src not in c:
            print("no", src); continue
        L = frames(B, c[src], names); ms0 = [Man(B, B.world(l)) for l in L]; a = facts(B, ms0); OWN["lean"] = a[:, 4].mean(); ms, bad = (stand if k in STAND else walk if k in WALK else seated)(B, L, p); b = facts(B, ms); A = c[src].astype(float).copy()
        for f, m in enumerate(ms):
            for j, n in enumerate(names):
                i = B.bi[n]; q = B.parent[i]; l = np.linalg.inv(m.M[q]) @ m.M[i] if q >= 0 else m.M[i]; A[f, j, :3, :3] = l[:3, :3]
                if n == "pelvis":
                    A[f, j, :3, 3] = l[:3, 3]
        TH = [tuple(round(float(np.mean([thumb(m, s) for m in q]))) for s in "lr") for q in (ms0, ms)]
        seam = np.abs(A[0, :, :3, :3] - A[-1, :, :3, :3]).max(), np.abs(np.diff(A[:, :, :3, :3], axis=0)).max(), np.abs(np.diff(c[src][:, :, :3, :3], axis=0)).max()
        mv = max(np.ptp([m.M[B.bi[f"{b_}_{s}"]][:3, 3] - o.M[B.bi[f"{b_}_{s}"]][:3, 3] for m, o in zip(ms, ms0)], axis=0).max() for b_ in ("foot", "ball") for s in "lr")
        print(f"{k:13s}", " ".join(f"{v:5.1f}" for v in a.mean(0)), "\n           -> ", " ".join(f"{v:5.1f}" for v in b.mean(0)), f"| thumbs {TH} | feet moved against the clip {mv*1000:.1f} mm, missed {bad*1000:.1f} mm, first to last frame {seam[0]:.3f}, biggest step {seam[1]:.3f} (was {seam[2]:.3f})"); d[k] = A.astype("f4")
        if k == "walk_f":                                                            # the other foot first: its mirror image, as in the game
            d["walk_f_m"] = mirror(B, ms, A, names).astype("f4")
    f = os.environ.get("PR_STANCE_OUT") or os.path.join(OUT, "stance.npz"); os.makedirs(os.path.dirname(f), exist_ok=True); np.savez_compressed(f, **d)          # PR_STANCE_OUT: a trial


if __name__ == "__main__":
    main()
